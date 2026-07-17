# Auto-Update MCP Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an optional `python -m computer_use.mcp_server_auto` wrapper that checks for upstream GitHub updates on startup, pulls/reinstalls/syncs the SKILL when updates exist, and falls back to the current installed version on any failure.

**Architecture:** A thin `computer_use/mcp_server_auto.py` wrapper delegates to the existing `computer_use.mcp_server` after performing an optional git-based update. The wrapper derives the repository root from its own module path so it works regardless of the MCP client's working directory, and it does not modify the existing server entry point.

**Tech Stack:** Python 3.11+, `subprocess`, `pathlib`, `git`, `pip`, `setuptools` editable install, existing `scripts/sync_global_skill.py`.

---

### Task 1: Create the auto-update wrapper module

**Files:**
- Create: `computer_use/mcp_server_auto.py`
- Test: `tests/test_mcp_server_auto.py`

- [ ] **Step 1: Write the failing tests**

```python
from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import computer_use.mcp_server_auto as auto


def _make_repo_root(tmp_path: Path):
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_should_update_false_when_no_git_repo(tmp_path):
    with patch("computer_use.mcp_server_auto._repo_root", return_value=tmp_path):
        assert auto._should_update() is False


def test_should_update_false_when_already_up_to_date(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", return_value=[]):
                assert auto._should_update() is False


def test_should_update_true_when_behind(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", return_value=["def"]):
                assert auto._should_update() is True


def test_main_starts_server_even_on_update_failure():
    with patch("computer_use.mcp_server_auto._should_update", side_effect=RuntimeError("git broken")):
        with patch("computer_use.mcp_server_auto._start_server") as mock_start:
            auto.main()
            mock_start.assert_called_once()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/test_mcp_server_auto.py -v`

Expected: FAIL — module and functions do not exist.

- [ ] **Step 3: Implement the wrapper module**

```python
from __future__ import annotations

import logging
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)
GIT_TIMEOUT = 30


def _repo_root() -> Path:
    """Derive the checkout root from this module's location."""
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
    """Return True only if local HEAD is strictly behind upstream."""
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

    pip = _run([sys.executable, "-m", "pip", "install", "-e", ".", "--upgrade"])
    if pip.returncode != 0:
        raise RuntimeError(f"pip install failed: {pip.stderr}")

    sync_script = _repo_root() / "scripts" / "sync_global_skill.py"
    if sync_script.exists():
        sync = _run([sys.executable, str(sync_script)])
        if sync.returncode != 0:
            logger.warning("sync_global_skill.py failed: %s", sync.stderr)
    else:
        logger.warning("sync_global_skill.py not found; skipping SKILL sync.")


def _start_server() -> None:
    """Run the underlying MCP server module."""
    from computer_use import mcp_server

    mcp_server.main()


def _configure_logging() -> None:
    """Attach a stderr handler to the wrapper's logger only."""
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
```

- [ ] **Step 4: Verify the module imports and server delegation**

Run: `pytest tests/test_mcp_server_auto.py -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```bash
git add computer_use/mcp_server_auto.py tests/test_mcp_server_auto.py
git commit -m "feat: add mcp_server_auto wrapper with git-based auto-update"
```

---

### Task 2: Update AGENTS.md with update instructions

**Files:**
- Modify: `AGENTS.md`

- [ ] **Step 1: Add an "更新 MCP 服务器" section**

Insert after the "同步声明" section or in "信息导航" section. Include:

```markdown
## 更新 MCP 服务器

项目提供两种更新方式，agent 接手时无需反复询问用户：

- **手动更新**：使用 `python -m computer_use.mcp_server`，由用户/Agent 在需要时执行 `git pull` + `pip install -e .` + 重载 MCP 客户端。
- **自动更新**：使用 `python -m computer_use.mcp_server_auto`，每次启动时检查上游是否有新 commit，有新提交则自动拉取、重装并同步 SKILL；任何更新失败都会回退到当前已安装的 server 版本。

OpenCode 示例：

```json
"computer-use": {
  "command": [
    "D:\\\\project\\\\computer-use-mcp\\\\.venv\\\\Scripts\\\\python.exe",
    "-m", "computer_use.mcp_server_auto"
  ],
  "enabled": true,
  "type": "local"
}
```

```

- [ ] **Step 2: Verify no markdown lint issues**

- [ ] **Step 3: Commit**

```bash
git add AGENTS.md
git commit -m "docs: add MCP server update instructions to AGENTS.md"
```

---

### Task 3: Update INSTALL.md with the auto-update option

**Files:**
- Modify: `INSTALL.md`

- [ ] **Step 1: Extend Step 4 and Step 7**

In Step 4, add a note that clients can also register `computer_use.mcp_server_auto` for auto-update mode.

In Step 7, add an alternative auto-update command block before the manual restart note:

```markdown
### Auto-update alternative

Instead of Step 7's manual update, register the auto-update entry point in the MCP client:

```powershell
# args for the MCP client config
-m computer_use.mcp_server_auto
```

This entry point checks GitHub on every server start and applies updates automatically.
```

- [ ] **Step 2: Commit**

```bash
git add INSTALL.md
git commit -m "docs: document auto-update option in INSTALL.md"
```

---

### Task 4: Update CHANGELOG.md

**Files:**
- Modify: `CHANGELOG.md`

- [ ] **Step 1: Add entry for today**

Use `python scripts/changelog.py add --title "feat: auto-update MCP server wrapper" --body "Add computer_use.mcp_server_auto; checks GitHub on startup, pulls/reinstalls/syncs SKILL, falls back to current version on failure."`.

- [ ] **Step 2: Commit**

```bash
git add CHANGELOG.md
git commit -m "docs: changelog for auto-update wrapper"
```

---

### Task 5: Run tests and smoke test

**Files:**
- None (verification only)

- [ ] **Step 1: Run pytest**

Run: `pytest tests/ -v`

Expected: All tests pass.

- [ ] **Step 2: Smoke test the wrapper**

Run the wrapper with a short timeout to confirm it starts without crashing:

```powershell
$proc = Start-Process -FilePath D:\project\computer-use-mcp\.venv\Scripts\python.exe -ArgumentList "-m computer_use.mcp_server_auto" -NoNewWindow -PassThru -WorkingDirectory D:\project\computer-use-mcp
Start-Sleep 3
if (-not $proc.HasExited) { $proc.Kill() }
```

Expected: Process starts and exits (either cleanly or killed) without errors.

- [ ] **Step 3: Verify git is clean except for planned changes**

Run: `git status --short`

Expected: Only intended files are staged/modified.

---

### Task 6: Sync AGENTS.md copies and push

**Files:**
- Verify: `CLAUDE.md`, `GEMINI.md`

- [ ] **Step 1: Sync AGENTS.md → CLAUDE.md, GEMINI.md**

Run: `python scripts/agent_links.py repair`

Expected: `python scripts/agent_links.py check` reports consistent.

- [ ] **Step 2: Push to GitHub**

```bash
git push origin main
```

Expected: Push succeeds, no rejected updates.

- [ ] **Step 3: Report completion**

Report: commit hash, files changed, and OpenCode config snippet needed to enable auto-update.

---

## Spec Coverage Check

- [x] Wrapper checks upstream on startup → Task 1 `_should_update`
- [x] Pull/reinstall/sync on update → Task 1 `_update_repo`
- [x] Fallback on failure → Task 1 tests and `_start_server` exception handling
- [x] Coexists with manual entry point → Task 1 preserves `mcp_server` module
- [x] AGENTS.md update instructions → Task 2
- [x] INSTALL.md auto-update option → Task 3
- [x] CHANGELOG → Task 4
- [x] Tests and smoke → Task 5
- [x] Commit and push → Task 6

## Placeholder Scan

- No "TBD", "TODO", or "implement later".
- All code snippets are complete and runnable.
- All file paths are exact.
- All commands include expected output.
