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

#: How long to wait for network-bound git operations before giving up.
GIT_TIMEOUT = 30

#: How long to wait for pip install before giving up (can be slow on slow networks).
PIP_TIMEOUT = 120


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


def _should_update() -> bool:
    """Return True only if the local HEAD is strictly behind the upstream tracking branch."""
    if not _is_git_repo():
        logger.warning("Not a git repository; skipping auto-update.")
        return False

    fetch_result = _run(["git", "fetch", "--quiet"], timeout=GIT_TIMEOUT)
    if fetch_result.returncode != 0:
        logger.warning("git fetch failed: %s", fetch_result.stderr.strip())
        return False

    try:
        behind = _commits_behind()
    except RuntimeError as exc:
        logger.warning("Could not determine git commits: %s", exc)
        return False

    return bool(behind)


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
