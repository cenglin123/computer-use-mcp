from __future__ import annotations

import json
from pathlib import Path

import pytest

from computer_use import memory


@pytest.fixture
def retrieval_env(tmp_path: Path, monkeypatch):
    config = {
        "enabled": True,
        "retrieval": True,
        "min_retrieval_confidence": 0.5,
        "min_retrieval_evidence": 2,
    }
    monkeypatch.setattr(memory, "memory_root", lambda: tmp_path)
    monkeypatch.setattr(memory, "memory_config", lambda: dict(config))
    cards = [
        ("notepad", "记事本保存文本", "保存文本文档", "使用 Ctrl+S 保存并检查文件"),
        ("dialog", "保存对话框定位", "文件保存对话框", "先用 UIA 定位保存按钮"),
        ("desktop", "桌面图标定位", "Windows 桌面图标", "读取 SysListView32 坐标"),
        ("loop", "重复失败止损", "任务进入死循环", "停止重复操作并重新截图"),
    ]
    for card_id, title, goal, action in cards:
        memory.write_active_card(
            {
                "schema_version": 1,
                "card_id": card_id,
                "type": "incident" if card_id == "loop" else "workflow",
                "status": "active",
                "title": title,
                "goal_pattern": goal,
                "recommended_action": action,
                "applicable_preconditions": [],
                "fingerprint": card_id,
                "topic_key": card_id,
                "evidence_count": 2,
                "confidence": 0.8,
                "contested": False,
            }
        )
    return tmp_path


@pytest.mark.parametrize(
    ("goal", "expected"),
    [
        ("用记事本保存文本", "notepad"),
        ("保存对话框找不到按钮", "dialog"),
        ("定位 Windows 桌面图标", "desktop"),
        ("任务一直重复失败像死循环", "loop"),
        ("记事本另存为文档", "notepad"),
        ("桌面快捷方式在哪里", "desktop"),
    ],
)
def test_positive_retrieval_cases(retrieval_env, goal: str, expected: str) -> None:
    result = memory.retrieve_for_task(goal)
    found = {item["card_id"] for item in result["memories"]}
    assert expected in found


@pytest.mark.parametrize("goal", ["打开计算器", "查询明天天气"])
def test_chinese_negative_cases_suppress_false_positives(retrieval_env, goal: str) -> None:
    result = memory.retrieve_for_task(goal)
    assert result["memories"] == []
