"""Tests for configuration loading."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from computer_use import config


def test_load_config_defaults(tmp_path: Path) -> None:
    config.reset_config_cache()
    cfg = config.load_config(tmp_path / "nonexistent.yaml")
    assert cfg["log_dir"] == Path.home() / ".computer-use" / "logs"
    assert cfg["screenshot_dir"] == Path.home() / ".computer-use" / "screenshots"
    assert cfg["trace_dir"] == Path.home() / ".computer-use" / "traces"
    assert cfg["task_dir"] == Path.home() / ".computer-use" / "tasks"
    assert cfg["safety"]["sensitive_processes"] == []
    assert cfg["safety"]["sensitive_window_classes"] == []
    assert cfg["safety"]["screenshot_sensitive_window_check"] is True
    assert cfg["display"]["default_monitor"] == 1
    assert cfg["input"]["action_pause"] == 0.02
    assert cfg["input"]["move_duration"] == 0.1
    assert cfg["input"]["type_interval"] == 0.005
    assert cfg["image"]["inline"]["max_images_per_task"] == 3
    assert cfg["memory"]["enabled"] is False
    assert cfg["memory"]["retrieval"] is False


def test_load_config_override(tmp_path: Path) -> None:
    config.reset_config_cache()
    path = tmp_path / "config.yaml"
    path.write_text(
        """
log_dir: ~/custom-logs
screenshot_dir: ~/custom-shots
trace_dir: ~/custom-traces
task_dir: ~/custom-tasks
safety:
  sensitive_processes: ["myapp"]
  sensitive_window_classes: ["MyClass"]
  screenshot_sensitive_window_check: false
display:
  default_monitor: 2
memory:
  enabled: true
  retrieval: true
  min_retrieval_evidence: 3
image:
  inline:
    max_images_per_task: 5
""",
        encoding="utf-8",
    )
    cfg = config.load_config(path)
    assert cfg["log_dir"] == Path.home() / "custom-logs"
    assert cfg["screenshot_dir"] == Path.home() / "custom-shots"
    assert cfg["trace_dir"] == Path.home() / "custom-traces"
    assert cfg["task_dir"] == Path.home() / "custom-tasks"
    assert cfg["safety"]["sensitive_processes"] == ["myapp"]
    assert cfg["safety"]["sensitive_window_classes"] == ["MyClass"]
    assert cfg["safety"]["screenshot_sensitive_window_check"] is False
    assert cfg["display"]["default_monitor"] == 2
    assert cfg["memory"]["enabled"] is True
    assert cfg["memory"]["retrieval"] is True
    assert cfg["memory"]["min_retrieval_evidence"] == 3
    assert cfg["image"]["inline"]["max_images_per_task"] == 5


@pytest.mark.parametrize("value", [0, -1, "invalid", True, 3.5])
def test_inline_image_budget_invalid_value_falls_back(
    tmp_path: Path, value: object
) -> None:
    config.reset_config_cache()
    path = tmp_path / "config.yaml"
    path.write_text(
        f"image:\n  inline:\n    max_images_per_task: {value}\n",
        encoding="utf-8",
    )

    cfg = config.load_config(path)

    assert cfg["image"]["inline"]["max_images_per_task"] == 3


def test_example_config_is_valid_yaml() -> None:
    path = Path(__file__).parents[1] / "config.example.yaml"

    cfg = yaml.safe_load(path.read_text(encoding="utf-8"))

    assert cfg["image"]["inline"]["max_images_per_task"] == 3


def test_load_config_uses_environment_override(tmp_path: Path, monkeypatch) -> None:
    path = tmp_path / "env-config.yaml"
    path.write_text(
        """
trace_dir: ~/env-traces
task_dir: ~/env-tasks
display:
  default_monitor: 2
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("COMPUTER_USE_CONFIG", str(path))
    config.reset_config_cache()

    cfg = config.load_config()

    assert cfg["trace_dir"] == Path.home() / "env-traces"
    assert cfg["task_dir"] == Path.home() / "env-tasks"
    assert cfg["display"]["default_monitor"] == 2


def test_load_config_falls_back_to_legacy_default_path(
    tmp_path: Path,
    monkeypatch,
) -> None:
    new_path = tmp_path / "new" / "config.yaml"
    legacy_path = tmp_path / "legacy" / "config.yaml"
    legacy_path.parent.mkdir(parents=True)
    legacy_path.write_text("log_dir: ~/legacy-logs\n", encoding="utf-8")
    monkeypatch.setattr(config, "DEFAULT_CONFIG_PATH", new_path)
    monkeypatch.setattr(config, "LEGACY_CONFIG_PATH", legacy_path)
    monkeypatch.delenv("COMPUTER_USE_CONFIG", raising=False)
    config.reset_config_cache()

    cfg = config.load_config()

    assert cfg["log_dir"] == Path.home() / "legacy-logs"


def test_explicit_config_path_wins_over_environment(
    tmp_path: Path, monkeypatch
) -> None:
    env_path = tmp_path / "env-config.yaml"
    explicit_path = tmp_path / "explicit-config.yaml"
    env_path.write_text("display:\n  default_monitor: 2\n", encoding="utf-8")
    explicit_path.write_text("display:\n  default_monitor: 1\n", encoding="utf-8")
    monkeypatch.setenv("COMPUTER_USE_CONFIG", str(env_path))
    config.reset_config_cache()

    cfg = config.load_config(explicit_path)

    assert cfg["display"]["default_monitor"] == 1


def test_load_config_input_override(tmp_path: Path) -> None:
    config.reset_config_cache()
    path = tmp_path / "config.yaml"
    path.write_text(
        """
input:
  action_pause: 0.05
  move_duration: 0.2
  type_interval: 0.01
""",
        encoding="utf-8",
    )

    cfg = config.load_config(path)

    assert cfg["input"]["action_pause"] == 0.05
    assert cfg["input"]["move_duration"] == 0.2
    assert cfg["input"]["type_interval"] == 0.01


def test_load_config_input_values_are_clamped(tmp_path: Path) -> None:
    config.reset_config_cache()
    path = tmp_path / "config.yaml"
    path.write_text(
        """
input:
  action_pause: 5
  move_duration: -1
  type_interval: 0.5
""",
        encoding="utf-8",
    )

    cfg = config.load_config(path)

    assert cfg["input"]["action_pause"] == 0.1
    assert cfg["input"]["move_duration"] == 0.0
    assert cfg["input"]["type_interval"] == 0.1


@pytest.mark.parametrize("value", ["fast", None, True, float("nan")])
def test_load_config_input_invalid_value_falls_back(
    tmp_path: Path, value: object
) -> None:
    config.reset_config_cache()
    path = tmp_path / "config.yaml"
    path.write_text(
        yaml.safe_dump({"input": {"move_duration": value}}),
        encoding="utf-8",
    )

    cfg = config.load_config(path)

    assert cfg["input"]["move_duration"] == 0.1
