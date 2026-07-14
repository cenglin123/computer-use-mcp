"""Sanitization helpers for data leaving the local trace store."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from computer_use.tool_contract import TASK_STEP_TOOL_NAMES


_REDACTED = "<redacted>"
_REDACTED_PATH = "<USER_DIR>"
_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "cookie",
    "keys",
    "password",
    "secret",
    "session",
    "text",
    "token",
    "value",
}
_ERROR_KINDS = {
    "safety_block",
    "ui_not_found",
    "stale_uid",
    "timeout",
    "fail_safe",
    "invalid_tool",
    "unknown",
}

# Match absolute Windows, UNC, and common absolute POSIX paths.  The trailing
# character class intentionally stops at prose punctuation and JSON delimiters.
_PATH_PATTERN = re.compile(
    r"(?:[A-Za-z]:[\\/]|\\\\[^\\/\s]+[\\/][^\\/\s]+[\\/]|/(?:home|Users|tmp|var|opt|usr|etc)/)"
    r"[^\s\"'<>|,;:!?\]\[(){}]*",
    re.IGNORECASE,
)


def redact_paths(text: str) -> str:
    """Replace user-specific absolute paths in *text* with a stable marker."""

    return _PATH_PATTERN.sub(_REDACTED_PATH, text)


def sanitize_for_external(value: Any) -> Any:
    """Recursively remove sensitive values and redact paths.

    This function is suitable for LLM request payloads.  It deliberately does
    not inspect file contents and preserves only a redaction marker for fields
    whose names conventionally carry user input or credentials.
    """

    if isinstance(value, Mapping):
        cleaned: dict[str, Any] = {}
        for raw_key, child in value.items():
            key = str(raw_key)
            if key.lower() in _SENSITIVE_KEYS:
                cleaned[key] = _REDACTED
            else:
                cleaned[key] = sanitize_for_external(child)
        return cleaned
    if isinstance(value, (list, tuple)):
        return [sanitize_for_external(child) for child in value]
    if isinstance(value, str):
        return redact_paths(value)
    return value


def sanitize_episode(episode: Mapping[str, Any]) -> dict[str, Any]:
    """Build the strict statistics-only payload allowed to leave the machine."""

    process = episode.get("process_summary")
    if not isinstance(process, Mapping):
        process = {}
    errors = episode.get("error_distribution")
    if not isinstance(errors, Mapping):
        errors = {}
    segments = episode.get("segments")
    if not isinstance(segments, (list, tuple)):
        segments = []
    required = ("trial", "result", "verification", "conclusion")
    closed_segment_count = sum(
        1
        for segment in segments
        if isinstance(segment, Mapping)
        and all(str(segment.get(field) or "").strip() for field in required)
    )
    tools = process.get("tool_sequence")
    if not isinstance(tools, (list, tuple)):
        tools = []
    return {
        "schema_version": int(episode.get("schema_version") or 1),
        "outcome": str(episode.get("outcome") or "unknown"),
        "termination_reason": str(
            episode.get("termination_reason") or "unknown"
        ),
        "suspected_termination_reason": str(
            episode.get("suspected_termination_reason") or ""
        ),
        "evidence_completeness": str(
            episode.get("evidence_completeness") or "raw"
        ),
        "trace_count": int(episode.get("trace_count") or 0),
        "failed_trace_count": int(episode.get("failed_trace_count") or 0),
        "error_distribution": {
            str(key): int(value)
            for key, value in errors.items()
            if str(key) in _ERROR_KINDS and isinstance(value, (int, float))
        },
        "process_summary": {
            "total_steps": int(process.get("total_steps") or 0),
            "retry_steps": int(process.get("retry_steps") or 0),
            "tool_sequence": [
                str(tool) if str(tool) in TASK_STEP_TOOL_NAMES else "unknown"
                for tool in tools[-12:]
            ],
        },
        "closed_segment_count": closed_segment_count,
    }
