from __future__ import annotations

import json
from pathlib import Path


def test_batch_capture_snapshot_keeps_path_and_exposes_handle(monkeypatch, tmp_path) -> None:
    import computer_use.mcp_server as server
    import computer_use.snapshot as snapshot_module
    import computer_use.trace as trace_module

    monkeypatch.setattr(trace_module, "trace_dir", lambda: tmp_path)
    monkeypatch.setattr(server.time, "sleep", lambda _duration: None)

    def fake_get_ui_snapshot(scope, include_screenshot, trace_id=None):
        return {
            "scope": scope,
            "include_screenshot": include_screenshot,
            "controls": [],
            "snapshot_id": "sid-batch",
        }

    monkeypatch.setattr(snapshot_module, "get_ui_snapshot", fake_get_ui_snapshot)

    result = json.loads(
        server._call_tool(
            "batch",
            {
                "actions": [
                    {"tool": "sleep", "args": {"duration": 0}, "capture_snapshot": True},
                ],
            },
        )
    )

    step_result = result["results"][0]["result"]
    snapshot_path = step_result["snapshot"]
    assert isinstance(snapshot_path, str)
    assert Path(snapshot_path).is_file()
    assert step_result["snapshot_id"] == "sid-batch"
    saved_snapshot = json.loads(Path(snapshot_path).read_text(encoding="utf-8"))
    assert saved_snapshot["snapshot_id"] == "sid-batch"
