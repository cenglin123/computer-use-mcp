from __future__ import annotations

from pathlib import Path

from scripts import audit


def test_memory_audit_reads_agents_directory(tmp_path: Path, monkeypatch) -> None:
    memory_dir = tmp_path / ".agents" / "memory"
    memory_dir.mkdir(parents=True)
    (memory_dir / "MEMORY.md").write_text("# 项目记忆\n", encoding="utf-8")
    (tmp_path / "AGENTS.md").write_text(
        "## 项目记忆\n\n[详细记忆](.agents/memory/MEMORY.md)\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(audit, "ROOT", tmp_path)

    assert audit._check_memory() == [
        {
            "kind": "memory",
            "status": "ok",
            "detail": ".agents/memory/ structure healthy",
        }
    ]


def test_drift_accepts_sqlite_from_python_standard_library(
    tmp_path: Path,
    monkeypatch,
) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "computer_use").mkdir()
    (tmp_path / "pyproject.toml").write_text("[project]\nname='demo'\n", encoding="utf-8")
    (tmp_path / "docs" / "overview.md").write_text("Uses SQLite.\n", encoding="utf-8")
    (tmp_path / "computer_use" / "memory.py").write_text(
        "import sqlite3\n",
        encoding="utf-8",
    )
    monkeypatch.setattr(audit, "ROOT", tmp_path)

    sqlite_result = next(
        result for result in audit._drift_check() if result.get("tech") == "SQLite"
    )
    assert sqlite_result["status"] == "ok"
