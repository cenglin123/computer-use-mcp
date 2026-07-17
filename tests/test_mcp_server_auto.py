from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import computer_use.mcp_server_auto as auto

logger = logging.getLogger("computer_use.mcp_server_auto")


def _make_repo_root(tmp_path: Path):
    """Return a repo root at tmp_path and create .git there."""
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
            with patch("computer_use.mcp_server_auto._commits_behind", return_value=[]) as mock_behind:
                assert auto._should_update() is False


def test_should_update_true_when_behind(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", return_value=["def"]):
                assert auto._should_update() is True


def test_should_update_false_when_ahead(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", return_value=[]) as mock_behind:
                assert auto._should_update() is False


def test_should_update_false_when_fetch_fails(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="network failed")
            assert auto._should_update() is False


def test_should_update_false_when_no_upstream_tracking(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", side_effect=RuntimeError("no upstream")):
                assert auto._should_update() is False


def test_main_starts_server_even_on_update_failure():
    with patch("computer_use.mcp_server_auto._should_update", side_effect=RuntimeError("git broken")):
        with patch("computer_use.mcp_server_auto._start_server") as mock_start:
            auto.main()
            mock_start.assert_called_once()


def test_update_repo_runs_sync_when_script_exists(tmp_path):
    repo = _make_repo_root(tmp_path)
    scripts_dir = repo / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "sync_global_skill.py").write_text("print('synced')", encoding="utf-8")

    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stderr="")
            auto._update_repo()
            assert mock_run.call_count == 3
            # Verify cwd is passed to subprocess calls
            for call in mock_run.call_args_list:
                assert call.kwargs.get("cwd") == repo


def test_update_repo_skips_sync_when_script_missing(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stderr="")
            auto._update_repo()
            assert mock_run.call_count == 2


def test_update_repo_raises_on_pull_failure(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stderr="pull failed")
            try:
                auto._update_repo()
            except RuntimeError as exc:
                assert "pull" in str(exc).lower()


def test_update_repo_raises_on_pip_failure(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            def side_effect(cmd, **kwargs):
                if cmd[0] == "git":
                    return MagicMock(returncode=0, stderr="")
                return MagicMock(returncode=1, stderr="pip failed")
            mock_run.side_effect = side_effect
            try:
                auto._update_repo()
            except RuntimeError as exc:
                assert "pip" in str(exc).lower()


def test_update_repo_warns_on_sync_failure(tmp_path):
    repo = _make_repo_root(tmp_path)
    scripts_dir = repo / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "sync_global_skill.py").write_text("print('synced')", encoding="utf-8")

    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            def side_effect(cmd, **kwargs):
                if "sync_global_skill.py" in cmd[-1]:
                    return MagicMock(returncode=1, stderr="sync failed")
                return MagicMock(returncode=0, stderr="")
            mock_run.side_effect = side_effect
            auto._update_repo()  # should not raise


def test_commits_behind_parses_rev_list_output(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="abc\ndef\n", stderr="")
            assert auto._commits_behind() == ["abc", "def"]
            mock_run.assert_called_once()
            assert mock_run.call_args.kwargs.get("timeout") == auto.GIT_TIMEOUT


def test_commits_behind_empty_when_up_to_date(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            assert auto._commits_behind() == []


def test_repo_root_derived_from_module_file():
    """Smoke test that _repo_root resolves to the expected parent directory."""
    root = auto._repo_root()
    assert (root / "computer_use" / "mcp_server_auto.py").exists()
    assert (root / "pyproject.toml").exists()


def test_configure_logging_does_not_add_multiple_handlers():
    """Ensure repeated calls do not accumulate stderr handlers."""
    original_handlers = list(logger.handlers)
    # Clear any existing stream handlers so we can count freshly added ones.
    logger.handlers[:] = [h for h in logger.handlers if not isinstance(h, logging.StreamHandler)]
    auto._configure_logging()
    auto._configure_logging()
    stream_handlers = [h for h in logger.handlers if isinstance(h, logging.StreamHandler)]
    assert len(stream_handlers) == 1
    # Restore original handlers for cleanliness
    logger.handlers[:] = original_handlers


def test_update_repo_uses_timeouts_for_pip_and_sync(tmp_path):
    """Verify pip install and sync script calls receive timeouts."""
    repo = _make_repo_root(tmp_path)
    scripts_dir = repo / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "sync_global_skill.py").write_text("print('synced')", encoding="utf-8")

    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stderr="")
            auto._update_repo()
            assert mock_run.call_count == 3
            # First call: git pull (GIT_TIMEOUT)
            assert mock_run.call_args_list[0].kwargs.get("timeout") == auto.GIT_TIMEOUT
            # Second call: pip install (PIP_TIMEOUT)
            assert mock_run.call_args_list[1].kwargs.get("timeout") == auto.PIP_TIMEOUT
            # Third call: sync script (PIP_TIMEOUT)
            assert mock_run.call_args_list[2].kwargs.get("timeout") == auto.PIP_TIMEOUT
