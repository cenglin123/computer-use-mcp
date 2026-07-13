"""Interfaces for optional LLM-assisted curation.

No network client is constructed here.  Applications opt in by injecting an
implementation of :class:`EpisodeEvaluator`.
"""

from __future__ import annotations

import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Protocol


class EpisodeEvaluator(Protocol):
    """Evaluate a sanitized episode and return a structured recommendation."""

    def evaluate(self, episode: Mapping[str, Any]) -> Mapping[str, Any]:
        """Return a verdict and, for ``promote``, a ``suggested_card``."""


@dataclass(frozen=True)
class OpenAICompatibleEpisodeEvaluator:
    """Opt-in evaluator for an explicitly configured OpenAI-compatible endpoint."""

    base_url: str
    model: str
    api_key: str = ""
    timeout_seconds: float = 60.0
    max_input_chars: int = 16000
    max_output_tokens: int = 1024
    max_cost_usd: float = 0.10
    input_cost_per_million: float = 3.0
    output_cost_per_million: float = 15.0

    def evaluate(self, episode: Mapping[str, Any]) -> Mapping[str, Any]:
        import httpx

        episode_json = json.dumps(episode, ensure_ascii=False)
        if len(episode_json) > self.max_input_chars:
            return {"verdict": "need_review", "reason": "input_budget_exceeded"}
        estimated_input_tokens = max(1, len(episode_json) // 4)
        estimated_cost = (
            estimated_input_tokens * self.input_cost_per_million
            + self.max_output_tokens * self.output_cost_per_million
        ) / 1_000_000
        if estimated_cost > self.max_cost_usd:
            return {"verdict": "need_review", "reason": "cost_budget_exceeded"}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        response = httpx.post(
            f"{self.base_url.rstrip('/')}/v1/chat/completions",
            headers=headers,
            json={
                "model": self.model,
                "temperature": 0.1,
                "max_tokens": self.max_output_tokens,
                "response_format": {"type": "json_object"},
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Evaluate this sanitized task episode for reusable memory. "
                            "Return JSON with verdict promote/reject/need_review and, for "
                            "promote, suggested_card containing type, title, keywords, "
                            "recommended_action, content, and confidence."
                        ),
                    },
                    {
                        "role": "user",
                        "content": episode_json,
                    },
                ],
            },
            timeout=self.timeout_seconds,
        )
        response.raise_for_status()
        payload = response.json()
        return json.loads(payload["choices"][0]["message"]["content"])


def evaluator_from_environment() -> EpisodeEvaluator | None:
    """Create an evaluator only when an endpoint was explicitly configured."""
    base_url = os.environ.get("LLM_API_BASE")
    if not base_url:
        return None
    return OpenAICompatibleEpisodeEvaluator(
        base_url=base_url,
        model=os.environ.get("CURATOR_MODEL", "deepseek-v4-flash"),
        api_key=os.environ.get("LLM_API_KEY", ""),
        max_cost_usd=float(os.environ.get("CURATOR_MAX_COST_USD", "0.10")),
        input_cost_per_million=float(
            os.environ.get("CURATOR_INPUT_COST_PER_MILLION", "3.0")
        ),
        output_cost_per_million=float(
            os.environ.get("CURATOR_OUTPUT_COST_PER_MILLION", "15.0")
        ),
    )


def run_evaluator(
    evaluator: EpisodeEvaluator,
    sanitized_episode: Mapping[str, Any],
) -> dict[str, Any]:
    """Invoke an injected evaluator and validate its minimal response shape."""

    result = dict(evaluator.evaluate(sanitized_episode))
    verdict = result.get("verdict")
    if verdict not in {"promote", "reject", "need_review"}:
        raise ValueError("LLM evaluator returned an invalid verdict")
    if verdict == "promote" and not isinstance(result.get("suggested_card"), Mapping):
        raise ValueError("LLM promote verdict requires suggested_card")
    return result
