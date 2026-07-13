from __future__ import annotations

from computer_use.memory import cjk_bigram, serialize_search_text


def test_cjk_bigram_boundaries() -> None:
    assert cjk_bigram("") == []
    assert cjk_bigram("保") == ["保"]
    assert cjk_bigram("保存") == ["保存"]
    assert cjk_bigram("保存对话框") == ["保存", "存对", "对话", "话框"]


def test_cjk_bigram_mixed_text_uses_ascii_space_serializer() -> None:
    assert cjk_bigram("Notepad 保存-42") == ["notepad", "保存", "42"]
    assert serialize_search_text("保存对话框") == "保存 存对 对话 话框"
