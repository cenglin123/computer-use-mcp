"""Business task session lifecycle and trace ownership."""

from __future__ import annotations

import json
import logging
import os
import re
import secrets
import string
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from computer_use import audit_store
from computer_use.config import load_config


_ALPHANUM = string.ascii_lowercase + string.digits
_TASK_ID_PATTERN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}\Z")
_WINDOWS_DEVICE_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{index}" for index in range(1, 10)),
    *(f"LPT{index}" for index in range(1, 10)),
}
_TERMINATION_REASONS = {"normal", "cancel", "dead_loop", "crash", "stale", "manual"}
_EVIDENCE_COMPLETENESS = {"complete", "segment_only", "partial", "raw"}
logger = logging.getLogger(__name__)
_inline_budget_lock = threading.RLock()


class TaskSessionError(Exception):
    """Base error for task session operations."""


class TaskNotFoundError(TaskSessionError):
    def __init__(self, task_id: str):
        self.task_id = task_id
        super().__init__(f"task not found: {task_id}")


class TaskClosedError(TaskSessionError):
    def __init__(self, task_id: str):
        self.task_id = task_id
        super().__init__(f"task is closed: {task_id}")


class TraceTaskConflictError(TaskSessionError):
    def __init__(self, trace_id: str, task_id: str, existing_task_id: str):
        self.trace_id = trace_id
        self.task_id = task_id
        self.existing_task_id = existing_task_id
        super().__init__(
            f"trace {trace_id} already belongs to task {existing_task_id}"
        )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def task_dir() -> Path:
    """Return configured task session directory."""
    config = load_config()
    path = config.get("task_dir", Path.home() / ".computer-use" / "tasks")
    path = Path(path)
    path.mkdir(parents=True, exist_ok=True)
    return path


def validate_task_id(task_id: str) -> str:
    """Reject unsafe task IDs as a single Windows path component."""
    if not isinstance(task_id, str) or not _TASK_ID_PATTERN.fullmatch(task_id):
        raise ValueError("Invalid task_id")
    if task_id.endswith("."):
        raise ValueError("Invalid task_id")
    if task_id.split(".", 1)[0].upper() in _WINDOWS_DEVICE_NAMES:
        raise ValueError("Invalid task_id")
    return task_id


def generate_task_id() -> str:
    now = datetime.now(timezone.utc)
    slug = "".join(secrets.choice(_ALPHANUM) for _ in range(6))
    return f"task-{now.strftime('%Y%m%d-%H%M%S')}-{slug}"


def _task_root(task_id: str) -> Path | None:
    validate_task_id(task_id)
    return audit_store.resolve_location(task_dir(), task_id)


def _require_task_root(task_id: str) -> Path:
    root = _task_root(task_id)
    if root is None:
        raise TaskNotFoundError(task_id)
    return root


def _read_task_json(root: Path) -> dict[str, Any]:
    return json.loads((root / "task.json").read_text(encoding="utf-8"))


def _write_task_json(root: Path, data: dict[str, Any]) -> None:
    data["updated_at"] = _now()
    audit_store.write_json_atomic(root / "task.json", data)


def _trace_file(root: Path, trace_id: str) -> Path:
    return root / "traces" / f"{trace_id}.json"


def _visual_context_dir(root: Path) -> Path:
    return root / "visual-context"


def _configured_inline_limit() -> int:
    return int(load_config()["image"]["inline"]["max_images_per_task"])


def _create_budget_file(path: Path, limit: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "schema_version": 1,
        "inline_image_limit": limit,
        "created_at": _now(),
    }
    try:
        with open(path, "x", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
    except FileExistsError:
        return


def _inline_budget(root: Path, task: dict[str, Any]) -> tuple[Path | None, int | None]:
    if task.get("mode") != "explicit":
        return None, None
    budget_path = _visual_context_dir(root) / "budget.json"
    if not budget_path.exists():
        if task.get("status") != "active":
            return None, None
        _create_budget_file(budget_path, _configured_inline_limit())
    data = None
    for attempt in range(5):
        try:
            data = json.loads(budget_path.read_text(encoding="utf-8"))
            break
        except (FileNotFoundError, json.JSONDecodeError):
            if attempt == 4:
                raise
            time.sleep(0.01)
    assert data is not None
    limit = data.get("inline_image_limit")
    if not isinstance(limit, int) or limit <= 0:
        raise ValueError("invalid visual context budget")
    return budget_path, limit


def visual_context_state(task_id: str) -> dict[str, Any]:
    with _inline_budget_lock:
        root = _require_task_root(task_id)
        task = _read_task_json(root)
        _, limit = _inline_budget(root, task)
        if limit is None:
            return {
                "enforced": False,
                "limit": None,
                "used": 0,
                "remaining": None,
            }
        used = len(list(_visual_context_dir(root).glob("inline-*.json")))
        return {
            "enforced": True,
            "limit": limit,
            "used": used,
            "remaining": max(0, limit - used),
        }


def reserve_inline_image(task_id: str, screenshot_path: str) -> dict[str, Any]:
    """Atomically reserve one persisted inline-image slot for an explicit task."""
    with _inline_budget_lock:
        root = _require_task_root(task_id)
        task = _read_task_json(root)
        _, limit = _inline_budget(root, task)
        if limit is None:
            return {"allowed": True, "token": None, **visual_context_state(task_id)}

        context_dir = _visual_context_dir(root)
        for index in range(1, limit + 1):
            slot = context_dir / f"inline-{index:04d}.json"
            try:
                token = secrets.token_urlsafe(24)
                with open(slot, "x", encoding="utf-8") as handle:
                    json.dump(
                        {
                            "schema_version": 1,
                            "sequence": index,
                            "token": token,
                            "screenshot_path": screenshot_path,
                            "created_at": _now(),
                        },
                        handle,
                        ensure_ascii=False,
                        indent=2,
                        sort_keys=True,
                    )
                    handle.write("\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                return {"allowed": True, "token": token, **visual_context_state(task_id)}
            except FileExistsError:
                continue
            except Exception:
                # A partially written slot must never consume a budget slot.
                try:
                    slot.unlink()
                except FileNotFoundError:
                    pass
                raise
        return {"allowed": False, "token": None, **visual_context_state(task_id)}


def release_inline_image(task_id: str, token: str) -> bool:
    """Release exactly the reservation identified by ``token``."""
    if not isinstance(token, str) or not token:
        return False
    with _inline_budget_lock:
        root = _require_task_root(task_id)
        context_dir = _visual_context_dir(root)
        for slot in sorted(context_dir.glob("inline-*.json")):
            try:
                data = json.loads(slot.read_text(encoding="utf-8"))
            except (FileNotFoundError, json.JSONDecodeError):
                continue
            if data.get("token") != token:
                continue
            try:
                slot.unlink()
            except FileNotFoundError:
                return False
            return True
    return False


def _read_trace_links(root: Path) -> list[dict[str, Any]]:
    trace_dir_path = root / "traces"
    if not trace_dir_path.is_dir():
        return []
    links: list[dict[str, Any]] = []
    for path in sorted(trace_dir_path.glob("*.json")):
        try:
            links.append(json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            links.append({"trace_id": path.stem, "status": "missing_trace"})
    return links


def _stats(links: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "trace_count": len(links),
        "failed_trace_count": sum(1 for link in links if link.get("status") == "failed"),
        "active_trace_count": sum(1 for link in links if link.get("status") == "active"),
    }


def _find_trace_owner(trace_id: str) -> str | None:
    root = task_dir()
    for task_root in audit_store._partition_dirs(root):  # noqa: SLF001 - shared internal scanner
        for path in (task_root / "traces").glob(f"{trace_id}.json"):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                task_id = data.get("task_id")
                if isinstance(task_id, str):
                    return task_id
            except Exception:
                return task_root.name
    return None


def start_task(goal: str, *, mode: str = "explicit") -> dict[str, Any]:
    if mode not in {"explicit", "standalone"}:
        raise ValueError("mode must be explicit or standalone")
    task_id = generate_task_id()
    root = task_dir() / audit_store.partition_for(datetime.now().astimezone()) / task_id
    root.mkdir(parents=True, exist_ok=True)
    (root / "traces").mkdir(exist_ok=True)
    audit_store.register_location(task_dir(), task_id, root)
    created_at = _now()
    data: dict[str, Any] = {
        "schema_version": 1,
        "task_id": task_id,
        "goal": goal,
        "mode": mode,
        "status": "active",
        "created_at": created_at,
        "updated_at": created_at,
        "finished_at": None,
        "summary": None,
        "trace_count": 0,
        "failed_trace_count": 0,
        "active_trace_count": 0,
    }
    audit_store.write_json_atomic(root / "task.json", data)
    if mode == "explicit":
        _create_budget_file(
            _visual_context_dir(root) / "budget.json",
            _configured_inline_limit(),
        )
    result = get_task(task_id)
    try:
        from computer_use import memory

        retrieval = memory.retrieve_for_task(goal, mode=mode)
        result["memory_retrieval"] = retrieval["memory_retrieval"]
        result["relevant_memories"] = retrieval["memories"]
        result["memory_warnings"] = retrieval["warnings"]
    except Exception as exc:
        logger.exception("Memory retrieval failed for task %s", task_id)
        result["memory_retrieval"] = {
            "status": "degraded",
            "reason": f"{type(exc).__name__}",
        }
        result["relevant_memories"] = []
        result["memory_warnings"] = []
    return result


def start_standalone_task(goal: str = "standalone tool call") -> dict[str, Any]:
    return start_task(goal, mode="standalone")


def register_trace(
    task_id: str,
    trace_id: str,
    *,
    kind: str,
    tool: str,
) -> dict[str, Any]:
    root = _require_task_root(task_id)
    task = _read_task_json(root)
    if task.get("status") != "active":
        raise TaskClosedError(task_id)

    existing_owner = _find_trace_owner(trace_id)
    if existing_owner is not None and existing_owner != task_id:
        raise TraceTaskConflictError(trace_id, task_id, existing_owner)

    path = _trace_file(root, trace_id)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))

    data = {
        "schema_version": 1,
        "task_id": task_id,
        "trace_id": trace_id,
        "kind": kind,
        "tool": tool,
        "sequence": _stats(_read_trace_links(root))["trace_count"] + 1,
        "started_at": _now(),
        "finished_at": None,
        "status": "active",
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with open(path, "x", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
    except FileExistsError:
        return json.loads(path.read_text(encoding="utf-8"))

    task.update(_stats(_read_trace_links(root)))
    _write_task_json(root, task)
    return data


def complete_trace(
    task_id: str,
    trace_id: str,
    *,
    status: str,
) -> dict[str, Any]:
    if status not in {"succeeded", "failed"}:
        raise ValueError("status must be succeeded or failed")
    root = _require_task_root(task_id)
    path = _trace_file(root, trace_id)
    if not path.exists():
        raise FileNotFoundError(f"trace link not found: {trace_id}")
    data = json.loads(path.read_text(encoding="utf-8"))
    data["status"] = status
    data["finished_at"] = _now()
    audit_store.write_json_atomic(path, data)

    task = _read_task_json(root)
    task.update(_stats(_read_trace_links(root)))
    _write_task_json(root, task)
    return data


def get_task(task_id: str) -> dict[str, Any]:
    root = _require_task_root(task_id)
    data = _read_task_json(root)
    traces = _read_trace_links(root)
    data.update(_stats(traces))
    data["task_path"] = str(root)
    data["traces"] = traces
    data["visual_context"] = visual_context_state(task_id)
    return data


def finish_task(
    task_id: str,
    *,
    summary: str | None = None,
    cancel: bool = False,
    termination_reason: str | None = None,
    evidence_completeness: str | None = None,
    segments: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    root = _require_task_root(task_id)
    task = _read_task_json(root)
    if task.get("status") != "active":
        return _capture_task_memory(get_task(task_id))

    if termination_reason is not None and termination_reason not in _TERMINATION_REASONS:
        raise ValueError("invalid termination_reason")
    if (
        evidence_completeness is not None
        and evidence_completeness not in _EVIDENCE_COMPLETENESS
    ):
        raise ValueError("invalid evidence_completeness")
    normalized_segments = _validate_segments(segments or [])

    traces = _read_trace_links(root)
    stats = _stats(traces)
    closed_traces = [trace for trace in traces if trace.get("status") != "active"]
    latest_trace = max(
        closed_traces,
        key=lambda trace: (
            str(trace.get("finished_at") or trace.get("started_at") or ""),
            int(trace.get("sequence", 0)),
        ),
        default=None,
    )
    if cancel:
        status = "cancelled"
    elif (
        stats["trace_count"] == 0
        or stats["active_trace_count"]
        or latest_trace is None
        or latest_trace.get("status") != "succeeded"
    ):
        status = "failed"
    else:
        status = "succeeded"
    task.update(stats)
    task["status"] = status
    task["summary"] = summary
    task["finished_at"] = _now()
    task["termination_reason"] = termination_reason or (
        "cancel" if cancel else "normal"
    )
    task["evidence_completeness"] = evidence_completeness or (
        "complete"
        if not cancel
        and stats["trace_count"] > 0
        and stats["active_trace_count"] == 0
        else "partial"
        if cancel
        else "raw"
    )
    task["segments"] = normalized_segments
    _write_task_json(root, task)
    return _capture_task_memory(get_task(task_id))


def _validate_segments(segments: list[dict[str, str]]) -> list[dict[str, str]]:
    normalized: list[dict[str, str]] = []
    allowed = {"trial", "result", "verification", "conclusion"}
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError("segments must contain objects")
        unknown = set(segment) - allowed
        if unknown:
            raise ValueError(f"unsupported segment fields: {sorted(unknown)}")
        item: dict[str, str] = {}
        for key, value in segment.items():
            if not isinstance(value, str):
                raise ValueError("segment fields must be strings")
            item[key] = value
        if item:
            normalized.append(item)
    return normalized


def _capture_task_memory(task: dict[str, Any]) -> dict[str, Any]:
    result = dict(task)
    if result.get("mode") == "standalone":
        result["memory_capture"] = {
            "status": "skipped",
            "reason": "standalone_task",
        }
        return result
    try:
        from computer_use import memory

        capture = memory.capture_finished_task(result)
    except Exception as exc:
        logger.exception("Memory capture failed for task %s", task.get("task_id"))
        capture = {
            "status": "failed",
            "reason": type(exc).__name__,
            "warnings": ["memory_capture_failed"],
        }
    result["memory_capture"] = capture
    if capture.get("episode_id"):
        result["episode_id"] = capture["episode_id"]
    return result


def list_tasks(
    *,
    date: str | None = None,
    status: str | None = None,
    limit: int | None = None,
) -> list[dict[str, Any]]:
    roots = audit_store._partition_dirs(task_dir())  # noqa: SLF001 - shared internal scanner
    tasks = [get_task(path.name) for path in roots if (path / "task.json").is_file()]
    if date is not None:
        tasks = [task for task in tasks if str(task.get("created_at", "")).startswith(date)]
    if status is not None:
        tasks = [task for task in tasks if task.get("status") == status]
    tasks.sort(key=lambda item: str(item.get("created_at", "")), reverse=True)
    if limit is not None:
        tasks = tasks[:limit]
    return tasks


def list_active_explicit_tasks(limit: int = 10) -> list[dict[str, Any]]:
    return [
        task
        for task in list_tasks(status="active", limit=limit)
        if task.get("mode") == "explicit"
    ]
