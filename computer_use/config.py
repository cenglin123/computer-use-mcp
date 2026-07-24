"""Runtime configuration loader for the Computer Use MCP Server."""

from __future__ import annotations

import os
from copy import deepcopy
from pathlib import Path
from typing import Any

import yaml


DEFAULT_CONFIG_PATH = Path.home() / ".computer-use" / "config.yaml"
LEGACY_CONFIG_PATH = (
    Path.home() / ".kimi-code" / "mcp" / "computer-use" / "config.yaml"
)


_BUILTIN_COMMANDS: list[str] = [
    "notepad.exe",
    "calc.exe",
    "explorer.exe",
    "cmd.exe",
    "powershell.exe",
    "mspaint.exe",
    "write.exe",
    "taskmgr.exe",
    "control.exe",
    "charmap.exe",
    "snippingtool.exe",
]

_DEFAULTS: dict[str, Any] = {
    "log_dir": Path.home() / ".computer-use" / "logs",
    "screenshot_dir": Path.home() / ".computer-use" / "screenshots",
    "trace_dir": Path.home() / ".computer-use" / "traces",
    "task_dir": Path.home() / ".computer-use" / "tasks",
    "review_dir": Path.home() / ".computer-use" / "reviews",
    "safety": {
        "sensitive_processes": [],
        "sensitive_window_classes": [],
        "screenshot_sensitive_window_check": True,
        "allowed_commands": [],
        "use_builtin_defaults": True,
    },
    "display": {
        "default_monitor": 1,
    },
    "input": {
        "action_pause": 0.02,
        "move_duration": 0.1,
        "type_interval": 0.005,
    },
    "image": {
        "inline": {
            "max_width": 1600,
            "jpeg_quality": 75,
            "max_images_per_task": 3,
        },
    },
    "memory": {
        "enabled": False,
        "episode_sync": True,
        "queue_processing": True,
        "llm_evaluate": False,
        "retrieval": False,
        "min_retrieval_confidence": 0.5,
        "min_retrieval_evidence": 2,
        "max_stale_hours": 24,
        "queue_interval_seconds": 5.0,
        "decay_interval_seconds": 86400.0,
        "claim_lease_seconds": 60,
        "max_retries": 3,
    },
}


def _expand_user(value: Any) -> Any:
    if isinstance(value, str) and value.startswith("~/"):
        return Path(os.path.expanduser(value))
    return value


def _positive_int(value: Any, default: int) -> int:
    if isinstance(value, (bool, float)):
        return default
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def _clamped_float(value: Any, default: float, minimum: float, maximum: float) -> float:
    """Parse *value* as a float clamped into [minimum, maximum]."""
    if isinstance(value, bool):
        return default
    try:
        parsed = float(value)
    except (TypeError, ValueError):
        return default
    if parsed != parsed:  # NaN
        return default
    return max(minimum, min(maximum, parsed))


def _load_config(path: Path | None = None) -> dict[str, Any]:
    path = path or DEFAULT_CONFIG_PATH
    config = {
        "log_dir": _expand_user(_DEFAULTS["log_dir"]),
        "screenshot_dir": _expand_user(_DEFAULTS["screenshot_dir"]),
        "trace_dir": _expand_user(_DEFAULTS["trace_dir"]),
        "task_dir": _expand_user(_DEFAULTS["task_dir"]),
        "review_dir": _expand_user(_DEFAULTS["review_dir"]),
        "safety": dict(_DEFAULTS["safety"]),
        "display": dict(_DEFAULTS["display"]),
        "input": dict(_DEFAULTS["input"]),
        "image": deepcopy(_DEFAULTS["image"]),
        "memory": deepcopy(_DEFAULTS["memory"]),
    }

    if not path.exists():
        return config

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:  # pragma: no cover
        return config

    if "log_dir" in data:
        config["log_dir"] = Path(_expand_user(data["log_dir"]))

    if "screenshot_dir" in data:
        config["screenshot_dir"] = Path(_expand_user(data["screenshot_dir"]))

    if "trace_dir" in data:
        config["trace_dir"] = Path(_expand_user(data["trace_dir"]))

    if "task_dir" in data:
        config["task_dir"] = Path(_expand_user(data["task_dir"]))

    if "review_dir" in data:
        config["review_dir"] = Path(_expand_user(data["review_dir"]))

    safety = data.get("safety", {})
    config["safety"]["sensitive_processes"] = list(
        safety.get("sensitive_processes", [])
    )
    config["safety"]["sensitive_window_classes"] = list(
        safety.get("sensitive_window_classes", [])
    )
    config["safety"]["screenshot_sensitive_window_check"] = bool(
        safety.get("screenshot_sensitive_window_check", True)
    )
    config["safety"]["allowed_commands"] = list(
        safety.get("allowed_commands", [])
    )

    display = data.get("display", {})
    config["display"]["default_monitor"] = int(
        display.get("default_monitor", _DEFAULTS["display"]["default_monitor"])
    )

    input_cfg = data.get("input", {})
    config["input"] = {
        "action_pause": _clamped_float(
            input_cfg.get("action_pause", _DEFAULTS["input"]["action_pause"]),
            _DEFAULTS["input"]["action_pause"],
            0.0,
            0.1,
        ),
        "move_duration": _clamped_float(
            input_cfg.get("move_duration", _DEFAULTS["input"]["move_duration"]),
            _DEFAULTS["input"]["move_duration"],
            0.0,
            1.0,
        ),
        "type_interval": _clamped_float(
            input_cfg.get("type_interval", _DEFAULTS["input"]["type_interval"]),
            _DEFAULTS["input"]["type_interval"],
            0.0,
            0.1,
        ),
    }

    image = data.get("image", {})
    inline_cfg = image.get("inline", {})
    config["image"]["inline"] = {
        "max_width": int(
            inline_cfg.get("max_width", _DEFAULTS["image"]["inline"]["max_width"])
        ),
        "jpeg_quality": int(
            inline_cfg.get("jpeg_quality", _DEFAULTS["image"]["inline"]["jpeg_quality"])
        ),
        "max_images_per_task": _positive_int(
            inline_cfg.get(
                "max_images_per_task",
                _DEFAULTS["image"]["inline"]["max_images_per_task"],
            ),
            _DEFAULTS["image"]["inline"]["max_images_per_task"],
        ),
    }

    memory = data.get("memory", {})
    config["memory"] = {
        "enabled": bool(memory.get("enabled", _DEFAULTS["memory"]["enabled"])),
        "episode_sync": bool(
            memory.get("episode_sync", _DEFAULTS["memory"]["episode_sync"])
        ),
        "queue_processing": bool(
            memory.get("queue_processing", _DEFAULTS["memory"]["queue_processing"])
        ),
        "llm_evaluate": bool(
            memory.get("llm_evaluate", _DEFAULTS["memory"]["llm_evaluate"])
        ),
        "retrieval": bool(memory.get("retrieval", _DEFAULTS["memory"]["retrieval"])),
        "min_retrieval_confidence": float(
            memory.get(
                "min_retrieval_confidence",
                _DEFAULTS["memory"]["min_retrieval_confidence"],
            )
        ),
        "min_retrieval_evidence": int(
            memory.get(
                "min_retrieval_evidence",
                _DEFAULTS["memory"]["min_retrieval_evidence"],
            )
        ),
        "max_stale_hours": float(
            memory.get("max_stale_hours", _DEFAULTS["memory"]["max_stale_hours"])
        ),
        "queue_interval_seconds": float(
            memory.get(
                "queue_interval_seconds",
                _DEFAULTS["memory"]["queue_interval_seconds"],
            )
        ),
        "decay_interval_seconds": float(
            memory.get(
                "decay_interval_seconds",
                _DEFAULTS["memory"]["decay_interval_seconds"],
            )
        ),
        "claim_lease_seconds": int(
            memory.get(
                "claim_lease_seconds", _DEFAULTS["memory"]["claim_lease_seconds"]
            )
        ),
        "max_retries": int(memory.get("max_retries", _DEFAULTS["memory"]["max_retries"])),
    }

    return config


def _default_config_path() -> Path:
    if DEFAULT_CONFIG_PATH.exists() or not LEGACY_CONFIG_PATH.exists():
        return DEFAULT_CONFIG_PATH
    return LEGACY_CONFIG_PATH


_config_cache: dict[str, Any] | None = None


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load and cache the server configuration.

    An explicit path takes precedence over ``COMPUTER_USE_CONFIG``, followed by
    the default user configuration path. The result is cached for the lifetime
    of the process.
    """
    global _config_cache
    if _config_cache is None:
        selected_path = path
        if selected_path is None:
            configured = os.environ.get("COMPUTER_USE_CONFIG")
            selected_path = Path(configured) if configured else _default_config_path()
        _config_cache = _load_config(selected_path)
    return _config_cache


def reset_config_cache() -> None:
    """Clear the cached configuration. Used primarily by tests."""
    global _config_cache
    _config_cache = None
