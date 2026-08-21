"""Auto-update wrapper for the Computer Use MCP server.

This module is a drop-in replacement for ``computer_use.mcp_server``. When the
MCP client starts this module instead of the real server, the wrapper checks
GitHub for updates, pulls/reinstalls/syncs the SKILL if needed, and only then
delegates to the real server. The update is retried up to ``MAX_UPDATE_ATTEMPTS``
times with exponential backoff; any failure is logged and recorded in
``~/.computer-use/auto_update.json`` so that later sessions can inspect the
outcome, and the wrapper falls back to the currently installed server version
so that the MCP client does not break.

Usage::

    python -m computer_use.mcp_server_auto

The manual entry point ``python -m computer_use.mcp_server`` remains unchanged.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

#: How long to wait for network-bound git operations before giving up.
#: NOTE: MCP clients typically enforce a startup handshake timeout (opencode
#: defaults to 30s). GIT_TIMEOUT * MAX_UPDATE_ATTEMPTS + backoff must stay
#: well below that, otherwise a stalled fetch kills the whole server startup.
GIT_TIMEOUT = 10

#: How long to wait for pip install before giving up (can be slow on slow networks).
PIP_TIMEOUT = 120

#: How many times the whole update check is attempted before giving up.
#: Kept low on purpose: the update check blocks the MCP initialize handshake,
#: so failing fast and starting the existing server is always preferable.
MAX_UPDATE_ATTEMPTS = 2

#: Backoff between attempts: base * 2**(attempt-1), capped at RETRY_BACKOFF_MAX.
RETRY_BACKOFF_BASE = 1.0
RETRY_BACKOFF_MAX = 8.0


def _repo_root() -> Path:
    """Return the repository root inferred from this module's location.

    In an editable install this points to the checkout root. In a non-editable
    install it points to the site-packages directory, which is unlikely to be a
    git repo and will cause the wrapper to fall back to the installed server.
    """
    return Path(__file__).resolve().parent.parent


def _run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command in the repo root and return its result."""
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=_repo_root(),
        **kwargs,
    )


def _is_git_repo() -> bool:
    return (_repo_root() / ".git").is_dir()


def _commits_behind() -> list[str]:
    """Return commits that exist upstream but not in the current HEAD."""
    result = _run(["git", "rev-list", "HEAD..@{u}"], timeout=GIT_TIMEOUT)
    if result.returncode != 0:
        raise RuntimeError(f"git rev-list HEAD..@{{u}} failed: {result.stderr}")
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]


def _status_path() -> Path:
    """Return the JSON file recording the last auto-update outcome."""
    return Path.home() / ".computer-use" / "auto_update.json"


def _write_status(result: str, **fields: object) -> None:
    """Best-effort persistence of the last auto-update outcome.

    Never raises: status reporting must not break server startup.
    """
    try:
        path = _status_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "result": result,
            **fields,
        }
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except Exception as exc:
        logger.warning("Could not write auto-update status file: %s", exc)


def read_update_status() -> dict:
    """Return the last recorded auto-update outcome for inspection.

    Always returns a dict with at least a ``result`` key: the recorded payload
    when the status file exists, ``"unknown"`` when no status has been recorded
    yet, or ``"unreadable"`` when the file cannot be parsed.
    """
    path = _status_path()
    if not path.exists():
        return {
            "result": "unknown",
            "status_path": str(path),
            "message": "No auto-update status recorded yet.",
        }
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"result": "unreadable", "status_path": str(path), "error": str(exc)}
    if not isinstance(payload, dict):
        return {
            "result": "unreadable",
            "status_path": str(path),
            "error": "status file is not a JSON object",
        }
    payload.setdefault("status_path", str(path))
    return payload


def _attempt_update_once() -> str:
    """Run a single update attempt and return the outcome.

    Returns ``"updated"``, ``"up-to-date"``, or ``"not-a-git-repo"``.
    Raises on any failure so the caller can retry.
    """
    if not _is_git_repo():
        logger.warning("Not a git repository; skipping auto-update.")
        return "not-a-git-repo"

    fetch_result = _run(["git", "fetch", "--quiet"], timeout=GIT_TIMEOUT)
    if fetch_result.returncode != 0:
        raise RuntimeError(f"git fetch failed: {fetch_result.stderr.strip()}")

    if not _commits_behind():
        return "up-to-date"

    logger.info("Update available; pulling and reinstalling.")
    _update_repo()
    return "updated"


def _update_repo() -> None:
    """Pull latest code, reinstall package, and sync global SKILL."""
    pull = _run(["git", "pull", "--ff-only"], timeout=GIT_TIMEOUT)
    if pull.returncode != 0:
        raise RuntimeError(f"git pull --ff-only failed: {pull.stderr}")

    pip = _run([sys.executable, "-m", "pip", "install", "-e", ".", "--upgrade"], timeout=PIP_TIMEOUT)
    if pip.returncode != 0:
        raise RuntimeError(f"pip install failed: {pip.stderr}")

    sync_script = _repo_root() / "scripts" / "sync_global_skill.py"
    if sync_script.exists():
        sync = _run([sys.executable, str(sync_script)], timeout=PIP_TIMEOUT)
        if sync.returncode != 0:
            logger.warning("sync_global_skill.py failed: %s", sync.stderr)
    else:
        logger.warning("sync_global_skill.py not found; skipping SKILL sync.")


def _update_with_retries() -> None:
    """Attempt the auto-update with retries and record the final outcome.

    Never raises: on persistent failure the existing server version is used.
    """
    last_error: Exception | None = None
    for attempt in range(1, MAX_UPDATE_ATTEMPTS + 1):
        try:
            outcome = _attempt_update_once()
        except Exception as exc:
            last_error = exc
            if attempt < MAX_UPDATE_ATTEMPTS:
                delay = min(RETRY_BACKOFF_BASE * (2 ** (attempt - 1)), RETRY_BACKOFF_MAX)
                logger.warning(
                    "Auto-update attempt %d/%d failed: %s. Retrying in %.0fs.",
                    attempt,
                    MAX_UPDATE_ATTEMPTS,
                    exc,
                    delay,
                )
                time.sleep(delay)
            continue

        if outcome == "updated":
            logger.info("Update completed.")
        _write_status(outcome, attempts=attempt)
        return

    logger.warning(
        "Auto-update failed after %d attempts: %s. Starting existing server.",
        MAX_UPDATE_ATTEMPTS,
        last_error,
    )
    _write_status("failed", attempts=MAX_UPDATE_ATTEMPTS, error=str(last_error))


def _start_server() -> None:
    """Run the underlying MCP server module with the same arguments."""
    from computer_use import mcp_server

    mcp_server.main()


def _configure_logging() -> None:
    """Attach a stderr handler to the wrapper's logger only.

    Avoids reconfiguring the root logger so that the underlying server's file
    logging remains intact. Safe to call multiple times.
    """
    if logger.handlers:
        return

    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)


def main() -> None:
    _configure_logging()
    _update_with_retries()
    _start_server()


if __name__ == "__main__":
    main()
