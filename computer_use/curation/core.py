"""Shared deterministic curation rules for task episodes."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .llm_client import EpisodeEvaluator, run_evaluator
from .sanitize import sanitize_episode, sanitize_for_external


_WHITESPACE = re.compile(r"\s+")


@dataclass(frozen=True)
class CurationResult:
    """Outcome of evaluating one immutable episode."""

    status: str
    reason: str
    candidate: dict[str, Any] | None = None
    evaluator_verdict: str | None = None


def _normalized_text(value: Any) -> str:
    text = str(sanitize_for_external(value or "")).strip().lower()
    return _WHITESPACE.sub(" ", text)


def _digest(payload: Mapping[str, Any]) -> str:
    encoded = json.dumps(
        payload,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _closed_segments(episode: Mapping[str, Any]) -> list[dict[str, Any]]:
    segments = episode.get("segments")
    if not isinstance(segments, Sequence) or isinstance(segments, (str, bytes)):
        return []
    closed: list[dict[str, Any]] = []
    required = ("trial", "result", "verification", "conclusion")
    for segment in segments:
        if not isinstance(segment, Mapping):
            continue
        if all(_normalized_text(segment.get(key)) for key in required):
            cleaned = sanitize_for_external(segment)
            assert isinstance(cleaned, dict)
            closed.append(cleaned)
    return closed


def topic_key(episode: Mapping[str, Any], candidate_type: str) -> str:
    """Return a stable topic identity that excludes run IDs and timestamps."""

    error_distribution = episode.get("error_distribution")
    if not isinstance(error_distribution, Mapping):
        error_distribution = {}
    topic = {
        "type": candidate_type,
        "goal": _normalized_text(episode.get("goal")),
        "error_kinds": sorted(_normalized_text(key) for key in error_distribution),
    }
    return f"{candidate_type}:{_digest(topic)[:24]}"


def candidate_fingerprint(candidate: Mapping[str, Any]) -> str:
    """Fingerprint reusable candidate semantics, excluding volatile metadata."""

    stable = {
        "type": candidate.get("type"),
        "topic_key": candidate.get("topic_key"),
        "title": _normalized_text(candidate.get("title")),
        "keywords": sorted(
            _normalized_text(item) for item in candidate.get("keywords", [])
        ),
        "recommended_action": _normalized_text(candidate.get("recommended_action")),
        "content": _normalized_text(candidate.get("content")),
    }
    return _digest(stable)


def _candidate_text(
    episode: Mapping[str, Any],
    candidate_type: str,
    segments: list[dict[str, Any]],
) -> tuple[str, str, str]:
    goal = str(sanitize_for_external(episode.get("goal") or "未命名任务"))
    summary = str(sanitize_for_external(episode.get("summary") or "")).strip()
    if candidate_type == "workflow":
        title = f"成功工作流：{goal}"
        process = episode.get("process_summary")
        tools = process.get("tool_sequence", []) if isinstance(process, Mapping) else []
        errors = episode.get("error_distribution") or {}
        fallback = (
            f"复用已验证工具序列：{' → '.join(str(tool) for tool in tools)}，并保留完成验证。"
            if tools
            else "复用该任务已验证的执行路径，并保留相同的完成验证。"
        )
        action = summary or fallback
        recovery = f"\n\n恢复过的错误：{', '.join(str(key) for key in errors)}" if errors else ""
        content = f"目标：{goal}\n\n已验证做法：{action}{recovery}"
        return title, action, content

    error_distribution = episode.get("error_distribution")
    error_kinds = (
        sorted(str(key) for key in error_distribution)
        if isinstance(error_distribution, Mapping)
        else []
    )
    conclusions = [str(segment["conclusion"]) for segment in segments]
    signal = ", ".join(error_kinds) or str(episode.get("termination_reason") or "failed")
    action = (
        "; ".join(conclusions)
        or summary
        or "遇到该失败模式时停止重复尝试并重新评估执行路径。"
    )
    title = f"失败事件：{goal}（{signal}）"
    content = f"触发信号：{signal}\n\n建议动作：{action}"
    return title, action, content


def build_candidate(
    episode: Mapping[str, Any],
    candidate_type: str,
    *,
    route: str = "auto_deterministic",
    suggested_card: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Build a stable, JSON-serializable L1 candidate card."""

    if candidate_type not in {"workflow", "incident"}:
        raise ValueError("candidate_type must be workflow or incident")
    segments = _closed_segments(episode)
    title, action, content = _candidate_text(episode, candidate_type, segments)
    if suggested_card:
        sanitized = sanitize_for_external(suggested_card)
        assert isinstance(sanitized, dict)
        title = str(sanitized.get("title") or title)
        action = str(sanitized.get("recommended_action") or action)
        content = str(sanitized.get("content") or content)

    key = topic_key(episode, candidate_type)
    candidate: dict[str, Any] = {
        "schema_version": 1,
        "episode_id": str(episode.get("episode_id") or episode.get("task_id") or ""),
        "type": candidate_type,
        "topic_key": key,
        "curation_route": route,
        "status": "candidate",
        "title": title,
        "keywords": (
            sorted(str(key) for key in (episode.get("error_distribution") or {}))
            if isinstance(episode.get("error_distribution"), Mapping)
            else []
        ),
        "applicable_preconditions": [
            str(sanitize_for_external(episode.get("goal") or ""))
        ],
        "recommended_action": action,
        "evidence_count": 1,
        "confidence": 0.8 if candidate_type == "workflow" else 0.7,
        "content": content,
        "created_at": episode.get("created_at"),
        "promoted_at": None,
        "merged_into": None,
    }
    suspected_reason = str(episode.get("suspected_termination_reason") or "")
    if suspected_reason == "dead_loop" and str(episode.get("termination_reason")) != "dead_loop":
        candidate["suspected"] = True
        candidate["confidence"] = min(float(candidate["confidence"]), 0.5)
    if suggested_card:
        raw_confidence = suggested_card.get("confidence")
        if isinstance(raw_confidence, (int, float)):
            candidate["confidence"] = min(1.0, max(0.0, float(raw_confidence)))
        raw_keywords = suggested_card.get("keywords")
        if isinstance(raw_keywords, Sequence) and not isinstance(raw_keywords, (str, bytes)):
            candidate["keywords"] = sorted(
                str(sanitize_for_external(item)) for item in raw_keywords
            )
    fingerprint = candidate_fingerprint(candidate)
    candidate["fingerprint"] = fingerprint
    candidate["card_id"] = f"card_{fingerprint[:24]}"
    return candidate


def evaluate_episode(
    episode: Mapping[str, Any],
    *,
    llm_evaluator: EpisodeEvaluator | None = None,
) -> CurationResult:
    """Apply deterministic gates, then optionally ask an injected evaluator."""

    evidence = str(episode.get("evidence_completeness") or "raw")
    outcome = str(episode.get("outcome") or "unknown")
    termination = str(episode.get("termination_reason") or "unknown")
    suspected_termination = str(episode.get("suspected_termination_reason") or "")
    trace_count = int(episode.get("trace_count") or 0)
    segments = _closed_segments(episode)
    errors = episode.get("error_distribution")
    if not isinstance(errors, Mapping):
        errors = {}
    repeated_error = max(
        (
            int(count)
            for count in errors.values()
            if isinstance(count, (int, float))
        ),
        default=0,
    ) >= 3

    if evidence == "raw" or (trace_count <= 0 and not segments):
        return CurationResult("skipped", "insufficient_evidence")

    if outcome == "succeeded" and evidence == "complete":
        return CurationResult(
            "candidate",
            "complete_success",
            build_candidate(episode, "workflow"),
        )

    if termination == "dead_loop":
        return CurationResult(
            "candidate",
            "explicit_dead_loop",
            build_candidate(episode, "incident"),
        )

    if segments:
        return CurationResult(
            "candidate",
            "closed_incident_evidence",
            build_candidate(episode, "incident"),
        )

    if suspected_termination == "dead_loop":
        return CurationResult(
            "candidate",
            "suspected_dead_loop",
            build_candidate(episode, "incident"),
        )

    if outcome == "failed" and repeated_error:
        return CurationResult(
            "candidate",
            "repeated_failure",
            build_candidate(episode, "incident"),
        )

    if outcome == "failed":
        return CurationResult("skipped", "unconfirmed_failure")

    if outcome == "partial" or termination in {"cancel", "manual"}:
        return CurationResult("skipped", "interrupted_without_closed_segment")

    if llm_evaluator is None:
        return CurationResult("skipped", "no_deterministic_rule")

    evaluation = run_evaluator(llm_evaluator, sanitize_episode(episode))
    verdict = str(evaluation["verdict"])
    if verdict != "promote":
        return CurationResult("skipped", f"llm_{verdict}", evaluator_verdict=verdict)
    suggested = evaluation["suggested_card"]
    assert isinstance(suggested, Mapping)
    candidate_type = str(suggested.get("type") or "incident")
    if candidate_type not in {"workflow", "incident"}:
        raise ValueError("LLM suggested_card.type must be workflow or incident")
    return CurationResult(
        "candidate",
        "llm_promote",
        build_candidate(
            episode,
            candidate_type,
            route="auto_llm",
            suggested_card=suggested,
        ),
        evaluator_verdict=verdict,
    )
