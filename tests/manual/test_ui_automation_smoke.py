"""Explicit real-desktop UI Automation smoke coverage."""

from __future__ import annotations

import pytest

from computer_use import ui_automation as uia_mod


@pytest.mark.manual
def test_enum_windows_win32_real_desktop_smoke(monkeypatch) -> None:
    if uia_mod._user32 is None:
        pytest.skip("Win32 unavailable on this platform")
    windows = uia_mod._enum_windows_win32()
    assert windows is not None
    assert len(windows) > 0
    assert all(isinstance(window.hwnd, int) and window.hwnd for window in windows)
