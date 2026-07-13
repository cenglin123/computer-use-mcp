from __future__ import annotations

import json
from pathlib import Path

import pytest

from computer_use import memory
from scripts import curator


@pytest.fixture
def export_env(tmp_path: Path, monkeypatch):
    memory_root = tmp_path / "local-memory"
    memory_path = tmp_path / "MEMORY.md"
    memory_path.write_text("# 项目记忆\n\n## 已验证的重要教训\n\n1. 现有经验。\n", encoding="utf-8")
    monkeypatch.setattr(memory, "memory_root", lambda: memory_root)
    monkeypatch.setattr(
        memory,
        "memory_config",
        lambda: {"enabled": True, "retrieval": True},
    )
    card = {
        "schema_version": 1,
        "card_id": "mem-export",
        "type": "incident",
        "status": "active",
        "title": "死循环识别",
        "recommended_action": "停止重复点击并检查 C:\\Users\\alice\\secret\\state.json",
        "applicable_preconditions": ["界面状态连续不变"],
        "fingerprint": "export-fingerprint",
        "topic_key": "dead-loop",
        "evidence_count": 2,
        "confidence": 0.8,
        "contested": False,
    }
    memory.write_active_card(card)
    return memory_path


def _reviewed_proposal(memory_path: Path) -> dict:
    proposal = curator.propose_card_export("mem-export", memory_path)
    proposal["updated_content"] = proposal["updated_content"].replace(
        curator.EXPORT_REWRITE_PLACEHOLDER,
        "重复操作无进展时停止，并检查当前界面状态。",
    )
    return proposal


def test_propose_is_redacted_and_does_not_write(export_env: Path) -> None:
    before = export_env.read_text(encoding="utf-8")

    proposal = curator.propose_card_export("mem-export", export_env)

    assert export_env.read_text(encoding="utf-8") == before
    assert curator.EXPORT_REWRITE_PLACEHOLDER in proposal["diff"]
    assert "alice" not in proposal["diff"]
    assert "停止重复点击" not in proposal["diff"]
    assert proposal["entry_id"].startswith("entry-")


def test_export_is_anchored_idempotent_and_marks_card(export_env: Path) -> None:
    proposal = _reviewed_proposal(export_env)

    entry_id = curator.apply_card_export(proposal, privacy_reviewed=True)

    content = export_env.read_text(encoding="utf-8")
    assert content.count(f"memory-export:{entry_id}:start") == 1
    card = json.loads(
        (memory.ensure_memory_dirs()["active"] / "mem-export.json").read_text(
            encoding="utf-8"
        )
    )
    assert card["exported"] is True
    second = curator.propose_card_export("mem-export", export_env)
    assert second["diff"] == ""
    second["updated_content"] = second["updated_content"].replace(
        curator.EXPORT_REWRITE_PLACEHOLDER,
        "重复操作无进展时停止，并检查当前界面状态。",
    )
    assert curator.apply_card_export(second, privacy_reviewed=True) == entry_id
    assert export_env.read_text(encoding="utf-8").count(
        f"memory-export:{entry_id}:start"
    ) == 1


def test_export_refuses_concurrent_memory_change(export_env: Path) -> None:
    proposal = _reviewed_proposal(export_env)
    export_env.write_text(
        export_env.read_text(encoding="utf-8") + "\n外部修改\n",
        encoding="utf-8",
    )

    with pytest.raises(RuntimeError, match="changed after proposal"):
        curator.apply_card_export(proposal, privacy_reviewed=True)


def test_export_refuses_concurrent_source_card_change(export_env: Path) -> None:
    proposal = _reviewed_proposal(export_env)
    card_path = memory.ensure_memory_dirs()["active"] / "mem-export.json"
    card = json.loads(card_path.read_text(encoding="utf-8"))
    card["contested"] = True
    memory.write_active_card(card)

    with pytest.raises(RuntimeError, match="source memory card changed"):
        curator.apply_card_export(proposal, privacy_reviewed=True)


def test_revert_removes_only_requested_anchor(export_env: Path) -> None:
    entry_id = curator.apply_card_export(
        _reviewed_proposal(export_env), privacy_reviewed=True
    )

    assert curator.revert_card_export(entry_id, export_env) is True
    assert f"memory-export:{entry_id}" not in export_env.read_text(encoding="utf-8")
    card = json.loads(
        (memory.ensure_memory_dirs()["active"] / "mem-export.json").read_text(
            encoding="utf-8"
        )
    )
    assert card["exported"] is False
    assert card["export_entry_id"] is None
    assert curator.revert_card_export(entry_id, export_env) is False


def test_export_cli_binds_confirmation_to_saved_proposal(tmp_path: Path) -> None:
    proposal_path = tmp_path / "proposal.json"
    propose_args = curator.build_parser().parse_args(
        ["propose", "mem-card", "--output", str(proposal_path)]
    )
    export_args = curator.build_parser().parse_args(
        [
            "export", "mem-card", "--proposal", str(proposal_path), "--yes",
            "--privacy-reviewed",
        ]
    )

    assert propose_args.output == proposal_path
    assert export_args.proposal == proposal_path
    assert export_args.yes is True
    assert export_args.privacy_reviewed is True


def test_revert_repairs_card_state_when_anchor_was_already_removed(
    export_env: Path,
) -> None:
    entry_id = curator.apply_card_export(
        _reviewed_proposal(export_env), privacy_reviewed=True
    )
    content = export_env.read_text(encoding="utf-8")
    content = curator.re.sub(
        rf"\n?<!-- memory-export:{entry_id}:start -->.*?"
        rf"<!-- memory-export:{entry_id}:end -->\n?",
        "\n",
        content,
        flags=curator.re.DOTALL,
    )
    export_env.write_text(content, encoding="utf-8")

    assert curator.revert_card_export(entry_id, export_env) is True
    card = json.loads(
        (memory.ensure_memory_dirs()["active"] / "mem-export.json").read_text(
            encoding="utf-8"
        )
    )
    assert card["exported"] is False


def test_export_requires_privacy_review_and_defaults_to_placeholders(
    export_env: Path,
) -> None:
    proposal = curator.propose_card_export("mem-export", export_env)

    with pytest.raises(RuntimeError, match="privacy review"):
        curator.apply_card_export(proposal)
    with pytest.raises(RuntimeError, match="placeholder"):
        curator.apply_card_export(proposal, privacy_reviewed=True)
