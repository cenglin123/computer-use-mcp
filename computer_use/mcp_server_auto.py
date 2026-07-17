"""Auto-update wrapper for the Computer Use MCP server.

This module is a drop-in replacement for ``computer_use.mcp_server``. When the
MCP client starts this module instead of the real server, the wrapper checks
GitHub for updates, pulls/reinstalls/syncs the SKILL if needed, and only then
delegates to the real server. Any update failure is logged and the wrapper falls
back to the currently installed server version so that the MCP client does not
break.

Usage::

    python -m computer_use.mcp_server_auto

The manual entry point ``python -m computer_use.mcp_server`` remains unchanged.
"""

from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def _run(cmd: list[str], **kwargs) -> subprocess.CompletedProcess[str]:
    """Run a subprocess command and return its result."""
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        **kwargs,
    )


def _is_git_repo() -> bool:
    return Path(".git").is_dir()


def _head_commit() -> str:
    result = _run(["git", "rev-parse", "HEAD"])
    if result.returncode != 0:
        raise RuntimeError(f"git rev-parse HEAD failed: {result.stderr}")
    return result.stdout.strip()


def _upstream_commit() -> str:
    result = _run(["git", "rev-parse", "@{u}"])
    if result.returncode != 0:
        raise RuntimeError(f"git rev-parse @{{u}} failed: {result.stderr}")
    return result.stdout.strip()


def _should_update() -> bool:
    """Return True if the local HEAD is behind the upstream tracking branch."""
    if not _is_git_repo():
        logger.warning("Not a git repository; skipping auto-update.")
        return False

    fetch_result = _run(["git", "fetch", "--quiet"])
    if fetch_result.returncode != 0:
        logger.warning("git fetch failed: %s", fetch_result.stderr.strip())
        return False

    try:
        head = _head_commit()
        upstream = _upstream_commit()
    except RuntimeError as exc:
        logger.warning("Could not determine git commits: %s", exc)
        return False

    if head == upstream:
        return False

    return True


def _update_repo() -> None:
    """Pull latest code, reinstall package, and sync global SKILL."""
    pull = _run(["git", "pull", "--ff-only"])
    if pull.returncode != 0:
        raise RuntimeError(f"git pull --ff-only failed: {pull.stderr}")

    pip = _run([sys.executable, "-m", "pip", "install", "-e", ".", "--upgrade"])
    if pip.returncode != 0:
        raise RuntimeError(f"pip install failed: {pip.stderr}")

    sync_script = Path("scripts") / "sync_global_skill.py"
    if sync_script.exists():
        sync = _run([sys.executable, str(sync_script)])
        if sync.returncode != 0:
            logger.warning("sync_global_skill.py failed: %s", sync.stderr)
    else:
        logger.warning("sync_global_skill.py not found; skipping SKILL sync.")


def _start_server() -> None:
    """Run the underlying MCP server module with the same arguments."""
    from computer_use import mcp_server

    mcp_server.main()


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )

    try:
        if _should_update():
            logger.info("Update available; pulling and reinstalling.")
            _update_repo()
            logger.info("Update completed.")
    except Exception as exc:
        logger.warning("Auto-update failed: %s. Starting existing server.", exc)

    _start_server()


if __name__ == "__main__":
    main()
