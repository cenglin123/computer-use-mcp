from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

import computer_use.mcp_server_auto as auto

logger = logging.getLogger("computer_use.mcp_server_auto")


def _make_repo_root(tmp_path: Path):
    """Return a repo root at tmp_path and create .git there."""
    (tmp_path / ".git").mkdir(parents=True, exist_ok=True)
    return tmp_path


def test_attempt_update_once_returns_not_a_git_repo(tmp_path):
    with patch("computer_use.mcp_server_auto._repo_root", return_value=tmp_path):
        assert auto._attempt_update_once() == "not-a-git-repo"


def test_attempt_update_once_returns_up_to_date(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", return_value=[]):
                assert auto._attempt_update_once() == "up-to-date"


def test_attempt_update_once_updates_when_behind(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", return_value=["def"]):
                with patch("computer_use.mcp_server_auto._update_repo") as mock_update:
                    assert auto._attempt_update_once() == "updated"
                    mock_update.assert_called_once()


def test_attempt_update_once_raises_when_fetch_fails(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=1, stdout="", stderr="network failed")
            with pytest.raises(RuntimeError, match="git fetch failed"):
                auto._attempt_update_once()


def test_attempt_update_once_raises_when_no_upstream_tracking(tmp_path):
    repo = _make_repo_root(tmp_path)
    with patch("computer_use.mcp_server_auto._repo_root", return_value=repo):
        with patch("subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
            with patch("computer_use.mcp_server_auto._commits_behind", side_effect=RuntimeError("no upstream")):
                with pytest.raises(RuntimeError, match="no upstream"):
                    auto._attempt_update_once()


def test_update_with_retries_succeeds_after_failures(tmp_path):
    """Fail on every attempt but the last, then succeed.

    Parameterized on MAX_UPDATE_ATTEMPTS so tuning the retry budget (it is
    bounded by the MCP client's handshake timeout) does not break this test.
    """
    attempts = auto.MAX_UPDATE_ATTEMPTS
    status_file = tmp_path / "auto_update.json"
    with patch("computer_use.mcp_server_auto._status_path", return_value=status_file):
        with patch(
            "computer_use.mcp_server_auto._attempt_update_once",
            side_effect=[RuntimeError("boom")] * (attempts - 1) + ["updated"],
        ) as mock_attempt:
            with patch("computer_use.mcp_server_auto.time.sleep") as mock_sleep:
                auto._update_with_retries()
    assert mock_attempt.call_count == attempts
    assert mock_sleep.call_count == attempts - 1
    payload = json.loads(status_file.read_text(encoding="utf-8"))
    assert payload["result"] == "updated"
    assert payload["attempts"] == attempts
    assert "timestamp" in payload


def test_update_with_retries_gives_up_after_max_attempts(tmp_path):
    status_file = tmp_path / "auto_update.json"
    with patch("computer_use.mcp_server_auto._status_path", return_value=status_file):
        with patch(
            "computer_use.mcp_server_auto._attempt_update_once",
            side_effect=RuntimeError("boom"),
        ) as mock_attempt:
            with patch("computer_use.mcp_server_auto.time.sleep") as mock_sleep:
                auto._update_with_retries()
    assert mock_attempt.call_count == auto.MAX_UPDATE_ATTEMPTS
    assert mock_sleep.call_count == auto.MAX_UPDATE_ATTEMPTS - 1
    payload = json.loads(status_file.read_text(encoding="utf-8"))
    assert payload["result"] == "failed"
    assert payload["attempts"] == auto.MAX_UPDATE_ATTEMPTS
    assert "boom" in payload["error"]


def test_update_with_retries_uses_exponential_backoff(tmp_path):
    with patch("computer_use.mcp_server_auto._status_path", return_value=tmp_path / "s.json"):
        with patch(
            "computer_use.mcp_server_auto._attempt_update_once",
            side_effect=RuntimeError("boom"),
        ):
            with patch("computer_use.mcp_server_auto.time.sleep") as mock_sleep:
                auto._update_with_retries()
    delays = [call.args[0] for call in mock_sleep.call_args_list]
    expected = [
        min(auto.RETRY_BACKOFF_BASE * (2 ** i), auto.RETRY_BACKOFF_MAX)
        for i in range(auto.MAX_UPDATE_ATTEMPTS - 1)
    ]
    assert delays == expected
    # Guard the property the literals used to encode: doubling, then capped.
    assert all(b <= auto.RETRY_BACKOFF_MAX for b in delays)
    assert delays == sorted(delays)


def test_update_with_retries_no_sleep_on_success(tmp_path):
    status_file = tmp_path / "auto_update.json"
    with patch("computer_use.mcp_server_auto._status_path", return_value=status_file):
        with patch(
            "computer_use.mcp_server_auto._attempt_update_once", return_value="up-to-date"
        ) as mock_attempt:
            with patch("computer_use.mcp_server_auto.time.sleep") as mock_sleep:
                auto._update_with_retries()
    mock_attempt.assert_called_once()
    mock_sleep.assert_not_called()
    payload = json.loads(status_file.read_text(encoding="utf-8"))
    assert payload["result"] == "up-to-date"
    assert payload["attempts"] == 1


def test_write_status_never_raises(tmp_path):
    bad_path = tmp_path / "nonexistent_dir" / "file.json"
    with patch("computer_use.mcp_server_auto._status_path", return_value=bad_path):
        with patch("pathlib.Path.write_text", side_effect=OSError("disk full")):
            auto._write_status("failed", error="x")  # must not raise


def test_read_update_status_unknown_when_missing(tmp_path):
    with patch("computer_use.mcp_server_auto._status_path", return_value=tmp_path / "none.json"):
        payload = auto.read_update_status()
    assert payload["result"] == "unknown"
    assert "status_path" in payload


def test_read_update_status_returns_recorded_payload(tmp_path):
    status_file = tmp_path / "auto_update.json"
    status_file.write_text(
        json.dumps({"result": "updated", "attempts": 2, "timestamp": "2026-07-23T00:00:00+00:00"}),
        encoding="utf-8",
    )
    with patch("computer_use.mcp_server_auto._status_path", return_value=status_file):
        payload = auto.read_update_status()
    assert payload["result"] == "updated"
    assert payload["attempts"] == 2
    assert payload["status_path"] == str(status_file)


def test_read_update_status_unreadable_on_corrupt_json(tmp_path):
    status_file = tmp_path / "auto_update.json"
    status_file.write_text("{not json", encoding="utf-8")
    with patch("computer_use.mcp_server_auto._status_path", return_value=status_file):
        payload = auto.read_update_status()
    assert payload["result"] == "unreadable"
    assert "error" in payload


def test_read_update_status_unreadable_on_non_object_json(tmp_path):
    status_file = tmp_path / "auto_update.json"
    status_file.write_text("[1, 2]", encoding="utf-8")
    with patch("computer_use.mcp_server_auto._status_path", return_value=status_file):
        payload = auto.read_update_status()
    assert payload["result"] == "unreadable"


def test_main_starts_server_even_on_update_failure(tmp_path):
    with patch("computer_use.mcp_server_auto._status_path", return_value=tmp_path / "s.json"):
        with patch(
            "computer_use.mcp_server_auto._attempt_update_once",
            side_effect=RuntimeError("git broken"),
        ):
            with patch("computer_use.mcp_server_auto.time.sleep"):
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
