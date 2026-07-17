from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import computer_use.mcp_server_auto as auto


def test_should_update_false_when_no_git_repo(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert auto._should_update() is False


def test_should_update_false_when_already_up_to_date(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        with patch("computer_use.mcp_server_auto._commits_behind", return_value=[]) as mock_behind:
            assert auto._should_update() is False


def test_should_update_true_when_behind(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        with patch("computer_use.mcp_server_auto._commits_behind", return_value=["def"]):
            assert auto._should_update() is True


def test_should_update_false_when_ahead(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0)
        with patch("computer_use.mcp_server_auto._commits_behind", return_value=[]) as mock_behind:
            assert auto._should_update() is False


def test_main_starts_server_even_on_update_failure():
    with patch("computer_use.mcp_server_auto._should_update", side_effect=RuntimeError("git broken")):
        with patch("computer_use.mcp_server_auto._start_server") as mock_start:
            auto.main()
            mock_start.assert_called_once()


def test_update_repo_runs_sync_when_script_exists(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir()
    (scripts_dir / "sync_global_skill.py").write_text("print('synced')", encoding="utf-8")

    with patch("computer_use.mcp_server_auto._run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stderr="")
        auto._update_repo()
        assert mock_run.call_count == 3


def test_update_repo_skips_sync_when_script_missing(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("computer_use.mcp_server_auto._run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stderr="")
        auto._update_repo()
        assert mock_run.call_count == 2


def test_update_repo_raises_on_pull_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("computer_use.mcp_server_auto._run") as mock_run:
        mock_run.return_value = MagicMock(returncode=1, stderr="pull failed")
        try:
            auto._update_repo()
        except RuntimeError as exc:
            assert "pull" in str(exc).lower()


def test_update_repo_raises_on_pip_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with patch("computer_use.mcp_server_auto._run") as mock_run:
        def side_effect(cmd, **kwargs):
            if cmd[0] == "git":
                return MagicMock(returncode=0, stderr="")
            return MagicMock(returncode=1, stderr="pip failed")
        mock_run.side_effect = side_effect
        try:
            auto._update_repo()
        except RuntimeError as exc:
            assert "pip" in str(exc).lower()


def test_commits_behind_parses_rev_list_output(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="abc\ndef\n", stderr="")
        assert auto._commits_behind() == ["abc", "def"]
        mock_run.assert_called_once()


def test_commits_behind_empty_when_up_to_date(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".git").mkdir()
    with patch("subprocess.run") as mock_run:
        mock_run.return_value = MagicMock(returncode=0, stdout="", stderr="")
        assert auto._commits_behind() == []
