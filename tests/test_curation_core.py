from __future__ import annotations

from typing import Any

import pytest

from computer_use.curation import (
    candidate_fingerprint,
    evaluate_episode,
    redact_paths,
    sanitize_episode,
    sanitize_for_external,
    topic_key,
)
from computer_use.curation.llm_client import OpenAICompatibleEpisodeEvaluator


def _episode(**overrides: Any) -> dict[str, Any]:
    episode: dict[str, Any] = {
        "episode_id": "episode-1",
        "task_id": "task-1",
        "created_at": "2026-07-14T00:00:00Z",
        "outcome": "succeeded",
        "termination_reason": "normal",
        "evidence_completeness": "complete",
        "goal": "在 C:\\Users\\alice\\work\\report.docx 中生成报告",
        "summary": "报告已经生成并验证",
        "trace_count": 2,
        "failed_trace_count": 0,
        "error_distribution": {},
        "segments": [],
    }
    episode.update(overrides)
    return episode


def test_complete_success_creates_workflow_candidate() -> None:
    result = evaluate_episode(_episode())

    assert result.status == "candidate"
    assert result.reason == "complete_success"
    assert result.candidate is not None
    assert result.candidate["type"] == "workflow"
    assert result.candidate["curation_route"] == "auto_deterministic"
    assert "alice" not in result.candidate["content"]
    assert result.candidate["evidence_count"] == 1


def test_explicit_dead_loop_creates_incident() -> None:
    result = evaluate_episode(
        _episode(
            outcome="partial",
            termination_reason="dead_loop",
            evidence_completeness="partial",
            failed_trace_count=4,
        )
    )

    assert result.status == "candidate"
    assert result.reason == "explicit_dead_loop"
    assert result.candidate is not None
    assert result.candidate["type"] == "incident"


def test_failed_episode_requires_repeated_error() -> None:
    single = evaluate_episode(
        _episode(outcome="failed", failed_trace_count=1)
    )

    repeated = evaluate_episode(
        _episode(
            outcome="failed",
            failed_trace_count=3,
            error_distribution={"timeout": 3},
        )
    )

    assert single.status == "skipped"
    assert single.reason == "unconfirmed_failure"
    assert repeated.status == "candidate"
    assert repeated.reason == "repeated_failure"


def test_cancel_without_closed_segment_is_not_promoted() -> None:
    result = evaluate_episode(
        _episode(
            outcome="partial",
            termination_reason="cancel",
            evidence_completeness="partial",
        )
    )

    assert result.status == "skipped"
    assert result.reason == "interrupted_without_closed_segment"
    assert result.candidate is None


def test_cancel_with_closed_segment_creates_incident() -> None:
    segment = {
        "trial": "按坐标点击",
        "result": "点错控件",
        "verification": "UIA 返回目标名称不匹配",
        "conclusion": "自绘界面先使用截图定位",
    }
    result = evaluate_episode(
        _episode(
            outcome="partial",
            termination_reason="cancel",
            evidence_completeness="segment_only",
            segments=[segment],
        )
    )

    assert result.status == "candidate"
    assert result.candidate is not None
    assert result.candidate["type"] == "incident"
    assert "自绘界面" in result.candidate["recommended_action"]


def test_suspected_dead_loop_is_lower_confidence_incident() -> None:
    result = evaluate_episode(
        _episode(
            outcome="partial",
            termination_reason="cancel",
            suspected_termination_reason="dead_loop",
            evidence_completeness="partial",
            failed_trace_count=4,
        )
    )

    assert result.status == "candidate"
    assert result.reason == "suspected_dead_loop"
    assert result.candidate is not None
    assert result.candidate["suspected"] is True
    assert result.candidate["confidence"] == 0.5


def test_raw_episode_is_never_promoted() -> None:
    result = evaluate_episode(
        _episode(
            outcome="failed",
            termination_reason="dead_loop",
            evidence_completeness="raw",
        )
    )

    assert result.status == "skipped"
    assert result.reason == "insufficient_evidence"


def test_topic_and_fingerprint_ignore_run_identity_and_timestamp() -> None:
    first = evaluate_episode(_episode()).candidate
    second = evaluate_episode(
        _episode(episode_id="episode-99", task_id="task-99", created_at="later")
    ).candidate
    assert first is not None and second is not None

    assert topic_key(_episode(), "workflow") == topic_key(
        _episode(episode_id="different", task_id="different"), "workflow"
    )
    assert candidate_fingerprint(first) == candidate_fingerprint(second)
    assert first["card_id"] == second["card_id"]


def test_sanitize_redacts_paths_and_sensitive_fields_recursively() -> None:
    payload = {
        "goal": "Open C:\\Users\\alice\\secret\\note.txt and /home/bob/key.txt",
        "args": {
            "text": "actual input",
            "nested": {"api_key": "sk-live", "path": "D:\\work\\file.txt"},
        },
    }

    sanitized = sanitize_for_external(payload)
    assert sanitized["args"]["text"] == "<redacted>"
    assert sanitized["args"]["nested"]["api_key"] == "<redacted>"
    assert "alice" not in sanitized["goal"]
    assert "bob" not in sanitized["goal"]
    assert redact_paths("D:\\work\\file.txt") == "<USER_DIR>"


def test_sanitize_episode_drops_local_artifact_paths() -> None:
    sanitized = sanitize_episode(
        _episode(
            trace_paths=["C:\\Users\\alice\\trace.jsonl"],
            screenshot_paths=["C:\\Users\\alice\\screen.png"],
        )
    )

    assert "trace_paths" not in sanitized
    assert "screenshot_paths" not in sanitized


def test_external_payload_omits_all_free_text() -> None:
    secret = "PRIVATE-CUSTOMER-PROJECT-ALPHA"
    sanitized = sanitize_episode(
        _episode(
            goal=secret,
            summary=secret,
            error_distribution={secret: 1, "timeout": 2},
            segments=[
                {
                    "trial": secret,
                    "result": secret,
                    "verification": secret,
                    "conclusion": secret,
                }
            ],
            process_summary={
                "total_steps": 4,
                "retry_steps": 1,
                "tool_sequence": ["click", secret],
                "final_result": secret,
            },
        )
    )

    assert secret not in str(sanitized)
    assert set(sanitized) == {
        "schema_version",
        "outcome",
        "termination_reason",
        "suspected_termination_reason",
        "evidence_completeness",
        "trace_count",
        "failed_trace_count",
        "error_distribution",
        "process_summary",
        "closed_segment_count",
    }
    assert sanitized["closed_segment_count"] == 1
    assert sanitized["error_distribution"] == {"timeout": 2}
    assert sanitized["process_summary"]["tool_sequence"] == ["click", "unknown"]


def test_default_never_calls_an_external_evaluator() -> None:
    ambiguous = _episode(outcome="unknown", evidence_completeness="partial")
    result = evaluate_episode(ambiguous)

    assert result.status == "skipped"
    assert result.reason == "no_deterministic_rule"


def test_injected_llm_evaluator_receives_only_sanitized_episode() -> None:
    class Evaluator:
        received: dict[str, Any] | None = None

        def evaluate(self, episode: Any) -> dict[str, Any]:
            self.received = dict(episode)
            return {
                "verdict": "promote",
                "suggested_card": {
                    "type": "incident",
                    "title": "路径失败",
                    "keywords": ["path"],
                    "recommended_action": "改用结构化定位",
                    "content": "不要依赖用户目录",
                    "confidence": 0.65,
                },
            }

    evaluator = Evaluator()
    result = evaluate_episode(
        _episode(
            outcome="unknown",
            evidence_completeness="partial",
            trace_paths=["C:\\Users\\alice\\trace.jsonl"],
            screenshot_paths=["C:\\Users\\alice\\screen.png"],
        ),
        llm_evaluator=evaluator,
    )

    assert result.status == "candidate"
    assert result.evaluator_verdict == "promote"
    assert result.candidate is not None
    assert result.candidate["curation_route"] == "auto_llm"
    assert evaluator.received is not None
    assert "trace_paths" not in evaluator.received
    assert "screenshot_paths" not in evaluator.received
    assert "goal" not in evaluator.received
    assert "summary" not in evaluator.received


def test_invalid_llm_response_is_rejected() -> None:
    class InvalidEvaluator:
        def evaluate(self, episode: Any) -> dict[str, Any]:
            return {"verdict": "maybe"}

    with pytest.raises(ValueError, match="invalid verdict"):
        evaluate_episode(
            _episode(outcome="unknown", evidence_completeness="partial"),
            llm_evaluator=InvalidEvaluator(),
        )


def test_external_evaluator_skips_oversized_payload_without_network() -> None:
    evaluator = OpenAICompatibleEpisodeEvaluator(
        base_url="https://example.invalid",
        model="test",
        max_input_chars=10,
    )

    assert evaluator.evaluate({"summary": "too large for budget"}) == {
        "verdict": "need_review",
        "reason": "input_budget_exceeded",
    }


def test_external_evaluator_skips_when_estimated_cost_exceeds_cap() -> None:
    evaluator = OpenAICompatibleEpisodeEvaluator(
        base_url="https://example.invalid",
        model="test",
        max_cost_usd=0.000001,
    )

    assert evaluator.evaluate({"summary": "bounded"})["reason"] == "cost_budget_exceeded"
