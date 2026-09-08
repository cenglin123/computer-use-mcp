"""Tests for business task session lifecycle."""

from __future__ import annotations

import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from computer_use import memory, task_session


@pytest.fixture(autouse=True)
def _patch_task_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(task_session, "task_dir", lambda: tmp_path)


def test_generate_task_id_format() -> None:
    assert re.fullmatch(
        r"task-\d{8}-\d{6}-[a-z0-9]{6}",
        task_session.generate_task_id(),
    )


def test_start_task_creates_explicit_task() -> None:
    task = task_session.start_task("audit traces")

    assert task["goal"] == "audit traces"
    assert task["mode"] == "explicit"
    assert task["status"] == "active"
    assert Path(task["task_path"]).is_dir()
    assert task["visual_context"] == {
        "enforced": True,
        "limit": 3,
        "used": 0,
        "remaining": 3,
    }


def test_inline_image_budget_is_persisted_and_hard_limited() -> None:
    task_id = task_session.start_task("visual budget")["task_id"]

    reservations = [
        task_session.reserve_inline_image(task_id, f"shot-{index}.png")
        for index in range(4)
    ]

    assert [item["allowed"] for item in reservations] == [True, True, True, False]
    assert task_session.visual_context_state(task_id) == {
        "enforced": True,
        "limit": 3,
        "used": 3,
        "remaining": 0,
    }


def test_inline_image_budget_is_atomic_under_concurrency() -> None:
    task_id = task_session.start_task("concurrent visual budget")["task_id"]

    with ThreadPoolExecutor(max_workers=8) as pool:
        reservations = list(
            pool.map(
                lambda index: task_session.reserve_inline_image(
                    task_id, f"shot-{index}.png"
                ),
                range(8),
            )
        )

    assert sum(item["allowed"] for item in reservations) == 3
    assert task_session.visual_context_state(task_id)["used"] == 3


def test_inline_reservation_token_release_is_exact() -> None:
    task_id = task_session.start_task("reservation token")["task_id"]
    first = task_session.reserve_inline_image(task_id, "first.png")
    second = task_session.reserve_inline_image(task_id, "second.png")

    assert first["allowed"] is True
    assert first["token"]
    assert second["token"] != first["token"]
    assert task_session.release_inline_image(task_id, "wrong-token") is False
    assert task_session.visual_context_state(task_id)["used"] == 2
    assert task_session.release_inline_image(task_id, first["token"]) is True
    assert task_session.visual_context_state(task_id)["used"] == 1

    replacement = task_session.reserve_inline_image(task_id, "replacement.png")
    assert replacement["allowed"] is True
    assert replacement["token"] != first["token"]
    assert task_session.release_inline_image(task_id, first["token"]) is False
    assert task_session.visual_context_state(task_id)["used"] == 2


def test_inline_image_budget_is_independent_per_task() -> None:
    first = task_session.start_task("first visual budget")["task_id"]
    second = task_session.start_task("second visual budget")["task_id"]

    task_session.reserve_inline_image(first, "first.png")

    assert task_session.visual_context_state(first)["used"] == 1
    assert task_session.visual_context_state(second)["used"] == 0


def test_inline_image_budget_snapshots_limit_at_task_start(monkeypatch) -> None:
    monkeypatch.setattr(task_session, "_configured_inline_limit", lambda: 5)
    task_id = task_session.start_task("snapshotted visual budget")["task_id"]
    monkeypatch.setattr(task_session, "_configured_inline_limit", lambda: 2)

    assert task_session.visual_context_state(task_id)["limit"] == 5


def test_old_explicit_task_lazily_adopts_budget() -> None:
    task = task_session.start_task("old explicit task")
    shutil.rmtree(Path(task["task_path"]) / "visual-context")

    state = task_session.visual_context_state(task["task_id"])

    assert state == {"enforced": True, "limit": 3, "used": 0, "remaining": 3}


def test_old_closed_task_does_not_create_budget_on_read() -> None:
    task = task_session.start_task("old closed task")
    task_session.finish_task(task["task_id"], cancel=True)
    context_dir = Path(task["task_path"]) / "visual-context"
    shutil.rmtree(context_dir)

    state = task_session.visual_context_state(task["task_id"])

    assert state["enforced"] is False
    assert not context_dir.exists()


def test_standalone_task_does_not_enforce_inline_budget() -> None:
    task_id = task_session.start_standalone_task()["task_id"]

    reservations = [
        task_session.reserve_inline_image(task_id, f"shot-{index}.png")
        for index in range(5)
    ]

    assert all(item["allowed"] for item in reservations)
    assert task_session.visual_context_state(task_id) == {
        "enforced": False,
        "limit": None,
        "used": 0,
        "remaining": None,
    }


def test_register_complete_and_finish_task() -> None:
    task = task_session.start_task("demo")
    task_id = task["task_id"]

    task_session.register_trace(task_id, "trace-001", kind="atomic", tool="sleep")
    task_session.complete_trace(task_id, "trace-001", status="succeeded")
    finished = task_session.finish_task(task_id, summary="done")

    assert finished["status"] == "succeeded"
    assert finished["summary"] == "done"
    details = task_session.get_task(task_id)
    assert details["trace_count"] == 1
    assert details["failed_trace_count"] == 0
    assert details["active_trace_count"] == 0


def test_trace_can_belong_to_only_one_task() -> None:
    first = task_session.start_task("first")["task_id"]
    second = task_session.start_task("second")["task_id"]
    task_session.register_trace(first, "trace-001", kind="atomic", tool="sleep")

    with pytest.raises(task_session.TraceTaskConflictError):
        task_session.register_trace(second, "trace-001", kind="atomic", tool="sleep")


def test_register_trace_rejects_closed_task() -> None:
    task_id = task_session.start_task("closed")["task_id"]
    task_session.finish_task(task_id, cancel=True)

    with pytest.raises(task_session.TaskClosedError):
        task_session.register_trace(task_id, "trace-001", kind="atomic", tool="sleep")


def test_finish_task_derives_failed_status() -> None:
    task_id = task_session.start_task("failure")["task_id"]
    task_session.register_trace(task_id, "trace-001", kind="atomic", tool="sleep")
    task_session.complete_trace(task_id, "trace-001", status="failed")

    assert task_session.finish_task(task_id)["status"] == "failed"


def test_finish_uses_trace_sequence_when_timestamps_tie(monkeypatch) -> None:
    monkeypatch.setattr(task_session, "_now", lambda: "2026-07-14T00:00:00.000+00:00")
    task_id = task_session.start_task("recover in same millisecond")["task_id"]
    task_session.register_trace(task_id, "z-failed", kind="atomic", tool="click")
    task_session.complete_trace(task_id, "z-failed", status="failed")
    task_session.register_trace(task_id, "a-success", kind="atomic", tool="click")
    task_session.complete_trace(task_id, "a-success", status="succeeded")

    assert task_session.finish_task(task_id)["status"] == "succeeded"


def test_finish_task_records_structured_interruption_evidence() -> None:
    task_id = task_session.start_task("escape a dead loop")["task_id"]
    segment = {
        "trial": "clicked the same disabled button three times",
        "result": "the window did not change",
        "verification": "three screenshots had the same window state",
        "conclusion": "stop retrying and inspect UIA state",
    }

    finished = task_session.finish_task(
        task_id,
        cancel=True,
        termination_reason="dead_loop",
        evidence_completeness="partial",
        segments=[segment],
    )

    assert finished["termination_reason"] == "dead_loop"
    assert finished["evidence_completeness"] == "partial"
    assert finished["segments"] == [segment]


def test_finish_task_rejects_invalid_memory_metadata() -> None:
    task_id = task_session.start_task("invalid metadata")["task_id"]

    with pytest.raises(ValueError, match="invalid termination_reason"):
        task_session.finish_task(task_id, termination_reason="surprise")


def test_standalone_task_never_captures_episode(monkeypatch) -> None:
    called = False

    def _capture(_task):
        nonlocal called
        called = True
        return {"status": "captured"}

    monkeypatch.setattr(memory, "capture_finished_task", _capture)
    task_id = task_session.start_standalone_task()["task_id"]

    finished = task_session.finish_task(task_id, cancel=True)

    assert called is False
    assert finished["memory_capture"] == {
        "status": "skipped",
        "reason": "standalone_task",
    }


def test_list_tasks_filters_by_status() -> None:
    succeeded = task_session.start_task("succeeded")["task_id"]
    failed = task_session.start_task("failed")["task_id"]
    task_session.register_trace(succeeded, "trace-ok", kind="atomic", tool="sleep")
    task_session.complete_trace(succeeded, "trace-ok", status="succeeded")
    task_session.finish_task(succeeded)
    task_session.register_trace(failed, "trace-fail", kind="atomic", tool="sleep")
    task_session.complete_trace(failed, "trace-fail", status="failed")
    task_session.finish_task(failed)

    tasks = task_session.list_tasks(status="failed")

    assert [task["task_id"] for task in tasks] == [failed]
