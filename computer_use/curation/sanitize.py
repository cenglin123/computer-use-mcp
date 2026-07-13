"""Sanitization helpers for data leaving the local trace store."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any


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
    """Return an external-service-safe copy of an episode summary."""

    sanitized = sanitize_for_external(episode)
    assert isinstance(sanitized, dict)
    sanitized.pop("screenshot_paths", None)
    sanitized.pop("trace_paths", None)
    return sanitized
