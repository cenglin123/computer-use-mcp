"""Explicit real-desktop MCP screenshot smoke coverage."""

from __future__ import annotations

import json
from pathlib import Path

import pytest


@pytest.mark.manual
def test_manual_real_screenshot_capture(notepad_session) -> None:
    import computer_use.mcp_server as server

    data = json.loads(server._call_tool("screenshot", {"monitor": 1}))
    assert data["screenshot_taken"] is True
    assert Path(data["saved_path"]).is_file()
