"""Tests for UI Automation helpers using mocked control trees."""

from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from computer_use import ui_automation as uia_mod
from computer_use.safety import SafetyError


class _FakeRect:
    def __init__(self, left: int, top: int, right: int, bottom: int) -> None:
        self.left = left
        self.top = top
        self.right = right
        self.bottom = bottom


class _FakeControl:
    def __init__(
        self,
        name: str = "",
        automation_id: str = "",
        control_type_name: str = "",
        class_name: str = "",
        process_id: int = 1234,
        is_password: bool = False,
        rect: _FakeRect | None = None,
        children: list[_FakeControl] | None = None,
        exists: bool = True,
        enabled: bool = True,
        visible: bool = True,
    ) -> None:
        self.Name = name
        self.AutomationId = automation_id
        self.ControlTypeName = control_type_name
        self.ClassName = class_name
        self.ProcessId = process_id
        self.IsPassword = is_password
        self.BoundingRectangle = rect or _FakeRect(0, 0, 100, 20)
        self.Exists = exists
        self.Enabled = enabled
        self.Visible = visible
        self._children = children or []
        self._parent: _FakeControl | None = None
        for child in self._children:
            child._parent = self

    def GetFirstChildControl(self) -> _FakeControl | None:
        return self._children[0] if self._children else None

    def GetNextSiblingControl(self) -> _FakeControl | None:
        if self._parent is None:
            return None
        siblings = self._parent._children
        try:
            idx = siblings.index(self)
        except ValueError:
            return None
        return siblings[idx + 1] if idx + 1 < len(siblings) else None


@pytest.fixture(autouse=True)
def _reset_uia_module():
    """Restore uia module state after each test."""
    original_uia = uia_mod.uia
    yield
    uia_mod.uia = original_uia


@pytest.fixture(autouse=True)
def _stub_win32_enum(monkeypatch):
    """Keep tests hermetic: default to no Win32 windows (forces UIA fallback)."""
    monkeypatch.setattr(uia_mod, "_enum_windows_win32", lambda: [])


def _win32_window(
    hwnd: int = 100,
    title: str = "HiBit Uninstaller",
    pid: int = 4321,
    class_name: str = "HwndWrapper",
    rect: tuple[int, int, int, int] = (10, 10, 310, 210),
) -> uia_mod.Win32WindowInfo:
    return uia_mod.Win32WindowInfo(
        hwnd=hwnd, title=title, pid=pid, class_name=class_name, rect=rect
    )


#: Real EnumWindows implementation, captured before the autouse stub.
_REAL_ENUM_WINDOWS = uia_mod._enum_windows_win32


def _tree() -> _FakeControl:
    return _FakeControl(
        name="Desktop",
        control_type_name="Pane",
        children=[
            _FakeControl(
                name="HiBit Uninstaller",
                control_type_name="Window",
                class_name="HwndWrapper",
                rect=_FakeRect(10, 10, 310, 210),
                children=[
                    _FakeControl(
                        name="Tools",
                        control_type_name="Button",
                        automation_id="toolsBtn",
                        rect=_FakeRect(20, 40, 80, 60),
                    ),
                    _FakeControl(
                        name="Registry Cleaner",
                        control_type_name="MenuItem",
                        rect=_FakeRect(20, 60, 140, 80),
                    ),
                ],
            ),
            _FakeControl(
                name="Settings",
                control_type_name="Window",
                rect=_FakeRect(320, 10, 620, 210),
            ),
        ],
    )


def test_find_control_by_name_contains() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(name="Registry", match="contains")
    assert result["found"] is True
    assert result["name"] == "Registry Cleaner"
    assert result["control_type"] == "MenuItem"
    assert result["center"] == {"x": 80, "y": 70}


def test_find_control_exact_match() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(name="Tools", match="exact")
    assert result["found"] is True
    assert result["name"] == "Tools"


def test_find_control_startswith() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(name="Reg", match="startswith")
    assert result["found"] is True
    assert result["name"] == "Registry Cleaner"


def test_find_control_by_automation_id() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(automation_id="toolsBtn")
    assert result["found"] is True
    assert result["name"] == "Tools"


def test_find_control_by_control_type() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(control_type="Button")
    assert result["found"] is True
    assert result["name"] == "Tools"


def test_find_control_by_class_name() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(class_name="HwndWrapper")
    assert result["found"] is True
    assert result["control_type"] == "Window"
    assert result["class_name"] == "HwndWrapper"


def test_find_control_scope_window() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(
        name="Registry Cleaner", scope="window", window_name="HiBit"
    )
    assert result["found"] is True
    assert result["name"] == "Registry Cleaner"


def test_find_control_scope_window_missing_parent() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(
        name="Registry Cleaner", scope="window", window_name="MissingWindow"
    )
    assert result["found"] is False
    assert result["reason"] == "parent_window_not_found"


def test_find_control_not_found() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.find_control(name="NotThere")
    assert result["found"] is False
    assert result["reason"] == "not_found"


def test_find_control_requires_at_least_one_criterion() -> None:
    uia_mod.uia = MagicMock()
    with pytest.raises(ValueError):
        uia_mod.find_control()


def test_find_control_uia_not_available() -> None:
    uia_mod.uia = None
    result = uia_mod.find_control(name="Anything")
    assert result["found"] is False
    assert result["uia_available"] is False
    assert result["reason"] == "uia_not_available"


def test_find_control_sensitive_window_blocked(monkeypatch) -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    def fake_check(process_name, class_name, control_type):
        raise SafetyError("blocked")

    monkeypatch.setattr("computer_use.safety.check_target_window", fake_check)
    result = uia_mod.find_control(name="Tools")
    assert result["found"] is False
    assert result["blocked"] is True
    assert result["reason"] == "sensitive_window_blocked"
    assert "blocked" in result["detail"].lower() or "Refusing" in result["detail"]


def test_find_control_sensitive_check_disabled(monkeypatch) -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    calls = []

    def fake_check(process_name, class_name, control_type):
        calls.append((process_name, class_name, control_type))
        raise SafetyError("blocked")

    monkeypatch.setattr("computer_use.safety.check_target_window", fake_check)
    result = uia_mod.find_control(name="Tools", sensitive_check=False)
    assert result["found"] is True
    assert calls == []


def test_wait_for_window_found(monkeypatch) -> None:
    monkeypatch.setattr(uia_mod, "_enum_windows_win32", lambda: [_win32_window()])

    result = uia_mod.wait_for_window(name="HiBit")
    assert result["present"] is True
    assert result["name"] == "HiBit Uninstaller"
    assert result["rect"] == {"left": 10, "top": 10, "right": 310, "bottom": 210}


def test_wait_for_window_not_exists() -> None:
    result = uia_mod.wait_for_window(name="Missing", exists=False, timeout=0.1)
    assert result["present"] is False
    assert result["timeout"] is False


def test_wait_for_window_timeout() -> None:
    result = uia_mod.wait_for_window(name="Missing", timeout=0.1)
    assert result["present"] is False
    assert result["timeout"] is True


def test_wait_for_window_uia_fallback_when_win32_unavailable(monkeypatch) -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    monkeypatch.setattr(uia_mod, "_enum_windows_win32", lambda: None)

    result = uia_mod.wait_for_window(name="HiBit")
    assert result["present"] is True
    assert result["name"] == "HiBit Uninstaller"
    assert result["rect"] == {"left": 10, "top": 10, "right": 310, "bottom": 210}


def test_wait_for_window_unavailable_everywhere(monkeypatch) -> None:
    uia_mod.uia = None
    monkeypatch.setattr(uia_mod, "_enum_windows_win32", lambda: None)

    result = uia_mod.wait_for_window(name="HiBit")
    assert result == {"present": False, "timeout": True, "uia_available": False}


def test_wait_for_control_found(monkeypatch) -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    uia_mod.uia.GetForegroundControl.return_value = root.GetFirstChildControl()

    result = uia_mod.wait_for_control(name="Registry")
    assert result["present"] is True
    assert result["name"] == "Registry Cleaner"
    assert result["control_type"] == "MenuItem"
    assert result["enabled"] is True
    assert result["visible"] is True


def test_wait_for_control_timeout(monkeypatch) -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    uia_mod.uia.GetForegroundControl.return_value = root.GetFirstChildControl()

    result = uia_mod.wait_for_control(name="Missing", timeout=0.1)
    assert result["present"] is False
    assert result["timeout"] is True


def test_wait_for_control_disabled_times_out(monkeypatch) -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    uia_mod.uia.GetForegroundControl.return_value = root.GetFirstChildControl()

    # The control exists but is disabled; wait_for_control should time out.
    target = root.GetFirstChildControl().GetFirstChildControl()  # "Tools"
    target.Enabled = False

    result = uia_mod.wait_for_control(name="Tools", timeout=0.1)
    assert result["present"] is False
    assert result["timeout"] is True


def test_wait_for_control_invisible_times_out(monkeypatch) -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    uia_mod.uia.GetForegroundControl.return_value = root.GetFirstChildControl()

    target = root.GetFirstChildControl().GetFirstChildControl()  # "Tools"
    target.Visible = False

    result = uia_mod.wait_for_control(name="Tools", timeout=0.1)
    assert result["present"] is False
    assert result["timeout"] is True


def test_wait_for_control_exists_false_ignores_unavailable_state() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    uia_mod.uia.GetForegroundControl.return_value = root.GetFirstChildControl()

    target = root.GetFirstChildControl().GetFirstChildControl()  # "Tools"
    target.Enabled = False

    result = uia_mod.wait_for_control(name="Tools", exists=False, timeout=0.05)
    assert result["timeout"] is True


def test_is_control_available_reads_real_uia_state_shape() -> None:
    class RealShape:
        def Exists(self, **_kwargs) -> bool:
            return True

        IsEnabled = True
        IsOffscreen = False

    assert uia_mod._is_control_available(RealShape()) is True

    class Missing:
        def Exists(self, **_kwargs) -> bool:
            raise RuntimeError("dead COM element")

    assert uia_mod._is_control_available(Missing()) is False


def test_wait_for_control_rejects_negative_timing() -> None:
    with pytest.raises(ValueError, match="timeout"):
        uia_mod.wait_for_control(name="Target", timeout=-1)
    with pytest.raises(ValueError, match="poll_interval"):
        uia_mod.wait_for_control(name="Target", poll_interval=-1)


def test_collect_descendants_reports_node_budget() -> None:
    root = _tree()
    result = uia_mod._collect_descendants(root, max_nodes=1)
    assert result.truncated is True
    assert result.timed_out is False
    assert len(result) == 1


def test_inspect_point() -> None:
    target = _FakeControl(
        name="Target",
        control_type_name="Button",
        class_name="ButtonClass",
        rect=_FakeRect(10, 20, 30, 40),
    )
    fake_uia = MagicMock()
    fake_uia.ControlFromPoint.return_value = target
    uia_mod.uia = fake_uia

    with patch.object(uia_mod, "get_coordinate_system") as mock_cs:
        mock_cs.return_value.to_physical.return_value = (20, 30)
        info = uia_mod.inspect_point(20, 30)

    assert info.name == "Target"
    assert info.control_type == "Button"
    assert info.class_name == "ButtonClass"
    assert info.rect == (10, 20, 30, 40)
    assert info.center == (20, 30)


def test_inspect_point_uia_unavailable() -> None:
    uia_mod.uia = None
    info = uia_mod.inspect_point(0, 0)
    assert info.name is None
    assert info.control_type is None


def test_get_top_level_windows_in_rect_filters_intersection(monkeypatch) -> None:
    monkeypatch.setattr(
        uia_mod,
        "_enum_windows_win32",
        lambda: [
            _win32_window(hwnd=1, title="Inside", rect=(10, 10, 100, 100)),
            _win32_window(hwnd=2, title="Outside", rect=(500, 500, 600, 600)),
            _win32_window(hwnd=3, title="", class_name="#32770", rect=(20, 20, 80, 80)),
        ],
    )
    monkeypatch.setattr(uia_mod, "_get_process_name_by_pid", lambda _pid: "app.exe")

    windows = uia_mod.get_top_level_windows_in_rect((0, 0, 200, 200))

    assert windows is not None
    inside, untitled = windows
    assert inside.name == "Inside"
    assert inside.control_type == "Window"
    assert inside.class_name == "HwndWrapper"
    assert inside.process_name == "app.exe"
    assert inside.rect == (10, 10, 100, 100)
    assert inside.center == (55, 55)
    # Untitled windows are still reported: sensitive-class checks need them.
    assert untitled.name is None
    assert untitled.class_name == "#32770"


def test_get_top_level_windows_in_rect_returns_none_when_win32_unavailable(
    monkeypatch,
) -> None:
    monkeypatch.setattr(uia_mod, "_enum_windows_win32", lambda: None)

    assert uia_mod.get_top_level_windows_in_rect((0, 0, 200, 200)) is None


def _window_tree(window_name: str = "Genshin Impact") -> tuple[_FakeControl, _FakeControl]:
    """Build a desktop tree with one activatable window; return (root, window)."""
    window = _FakeControl(
        name=window_name,
        control_type_name="Window",
        class_name="UnityWndClass",
        rect=_FakeRect(0, 0, 1920, 1080),
    )
    window.SetActive = MagicMock()
    window.GetWindowPattern = MagicMock(return_value=MagicMock())
    root = _FakeControl(name="Desktop", control_type_name="Pane", children=[window])
    return root, window


def test_activate_window_success(monkeypatch) -> None:
    root, window = _window_tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    monkeypatch.setattr(uia_mod, "_get_process_name", lambda _c: "game.exe")
    monkeypatch.setattr(uia_mod, "_host_process_names", lambda: set())
    monkeypatch.setattr(uia_mod, "_foreground_matches", lambda _pn: True)

    result = uia_mod.activate_window(name="Genshin")
    assert result["activated"] is True
    assert result["name"] == "Genshin Impact"
    assert result["process_name"] == "game.exe"
    assert result["rect"] == {"left": 0, "top": 0, "right": 1920, "bottom": 1080}
    window.SetActive.assert_called_once()


def test_activate_window_not_found(monkeypatch) -> None:
    root, _ = _window_tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    result = uia_mod.activate_window(name="DoesNotExist")
    assert result == {"activated": False, "reason": "not_found"}


def test_activate_window_uia_unavailable() -> None:
    uia_mod.uia = None

    result = uia_mod.activate_window(name="Genshin")
    assert result["activated"] is False
    assert result["uia_available"] is False
    assert result["reason"] == "uia_unavailable"


def test_activate_window_self_blocked(monkeypatch) -> None:
    root, window = _window_tree(window_name="OC | computer-use test")
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    monkeypatch.setattr(uia_mod, "_get_process_name", lambda _c: "WindowsTerminal.exe")
    monkeypatch.setattr(uia_mod, "_host_process_names", lambda: {"windowsterminal.exe"})

    result = uia_mod.activate_window(name="computer-use test")
    assert result["activated"] is False
    assert result["reason"] == "self_activation_blocked"
    window.SetActive.assert_not_called()


def test_activate_window_sensitive_blocked(monkeypatch) -> None:
    root, window = _window_tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    monkeypatch.setattr(uia_mod, "_get_process_name", lambda _c: "game.exe")
    monkeypatch.setattr(uia_mod, "_host_process_names", lambda: set())

    def fake_check(*_args, **_kwargs):
        raise SafetyError("sensitive window")

    monkeypatch.setattr("computer_use.safety.check_target_window", fake_check)

    result = uia_mod.activate_window(name="Genshin")
    assert result["activated"] is False
    assert result["reason"] == "blocked"
    window.SetActive.assert_not_called()


def test_activate_window_not_activatable(monkeypatch) -> None:
    root, window = _window_tree()
    window.GetWindowPattern = MagicMock(return_value=None)
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    monkeypatch.setattr(uia_mod, "_get_process_name", lambda _c: "game.exe")
    monkeypatch.setattr(uia_mod, "_host_process_names", lambda: set())

    result = uia_mod.activate_window(name="Genshin")
    assert result["activated"] is False
    assert result["reason"] == "not_activatable"
    window.SetActive.assert_not_called()


def test_activate_window_activate_failed(monkeypatch) -> None:
    root, window = _window_tree()
    window.SetActive = MagicMock(side_effect=RuntimeError("UIPI blocked"))
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    monkeypatch.setattr(uia_mod, "_get_process_name", lambda _c: "game.exe")
    monkeypatch.setattr(uia_mod, "_host_process_names", lambda: set())

    result = uia_mod.activate_window(name="Genshin")
    assert result["activated"] is False
    assert result["reason"] == "activate_failed"
    assert "UIPI blocked" in result["detail"]


def test_activate_window_unconfirmed(monkeypatch) -> None:
    root, window = _window_tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root
    monkeypatch.setattr(uia_mod, "_get_process_name", lambda _c: "game.exe")
    monkeypatch.setattr(uia_mod, "_host_process_names", lambda: set())
    monkeypatch.setattr(uia_mod, "_foreground_matches", lambda _pn: False)

    result = uia_mod.activate_window(name="Genshin")
    assert result["activated"] is False
    assert result["reason"] == "activation_unconfirmed"
    window.SetActive.assert_called_once()


def test_find_window_by_name_win32_bridge_hit(monkeypatch) -> None:
    sentinel = object()
    fake_uia = MagicMock()
    fake_uia.ControlFromHandle.return_value = sentinel
    uia_mod.uia = fake_uia
    monkeypatch.setattr(
        uia_mod, "_enum_windows_win32", lambda: [_win32_window(hwnd=777)]
    )

    assert uia_mod._find_window_by_name("HiBit") is sentinel
    fake_uia.ControlFromHandle.assert_called_once_with(777)


def test_find_window_by_name_win32_miss_falls_back_to_uia() -> None:
    root = _tree()
    uia_mod.uia = MagicMock()
    uia_mod.uia.GetRootControl.return_value = root

    window = uia_mod._find_window_by_name("HiBit")
    assert window is not None
    assert window.Name == "HiBit Uninstaller"


def test_find_window_by_name_bridge_failure_falls_back_to_uia(monkeypatch) -> None:
    root = _tree()
    fake_uia = MagicMock()
    fake_uia.ControlFromHandle.side_effect = RuntimeError("bridge failed")
    fake_uia.GetRootControl.return_value = root
    uia_mod.uia = fake_uia
    monkeypatch.setattr(
        uia_mod, "_enum_windows_win32", lambda: [_win32_window(hwnd=777)]
    )

    window = uia_mod._find_window_by_name("HiBit")
    assert window is not None
    assert window.Name == "HiBit Uninstaller"


def test_find_control_scope_window_via_win32_bridge(monkeypatch) -> None:
    window = _FakeControl(
        name="HiBit Uninstaller",
        control_type_name="Window",
        class_name="HwndWrapper",
        rect=_FakeRect(10, 10, 310, 210),
        children=[
            _FakeControl(
                name="Registry Cleaner",
                control_type_name="MenuItem",
                rect=_FakeRect(20, 60, 140, 80),
            ),
        ],
    )
    fake_uia = MagicMock()
    fake_uia.ControlFromHandle.return_value = window
    uia_mod.uia = fake_uia
    monkeypatch.setattr(
        uia_mod, "_enum_windows_win32", lambda: [_win32_window(hwnd=777)]
    )

    result = uia_mod.find_control(
        name="Registry Cleaner", scope="window", window_name="HiBit"
    )
    assert result["found"] is True
    assert result["name"] == "Registry Cleaner"
    fake_uia.ControlFromHandle.assert_called_once_with(777)


def test_collect_descendants_skips_element_raising_com_error() -> None:
    bad_child = _FakeControl(name="BadChild", control_type_name="Pane")
    bad_child.GetFirstChildControl = MagicMock(
        side_effect=RuntimeError("COMError: hung application")
    )
    bad_child._children = [
        _FakeControl(name="Grandchild", control_type_name="Text")
    ]
    good_child = _FakeControl(name="GoodChild", control_type_name="Button")
    root = _FakeControl(
        name="Root",
        control_type_name="Window",
        children=[bad_child, good_child],
    )

    names = [control.Name for control in uia_mod._collect_descendants(root)]
    assert "BadChild" in names
    assert "GoodChild" in names
    # The subtree below the failing element is skipped, not fatal.
    assert "Grandchild" not in names


def test_collect_descendants_skips_remaining_siblings_on_com_error() -> None:
    first = _FakeControl(name="First", control_type_name="Button")
    second = _FakeControl(name="Second", control_type_name="Button")
    root = _FakeControl(
        name="Root", control_type_name="Window", children=[first, second]
    )
    first.GetNextSiblingControl = MagicMock(
        side_effect=RuntimeError("COMError: hung application")
    )

    names = [control.Name for control in uia_mod._collect_descendants(root)]
    assert "First" in names
    # The sibling walk aborts after the failure instead of killing the walk.
    assert "Second" not in names


@pytest.fixture
def _clear_process_cache():
    uia_mod._PROCESS_NAME_CACHE.clear()
    yield
    uia_mod._PROCESS_NAME_CACHE.clear()


def test_process_name_cache_avoids_repeat_lookup(
    monkeypatch, _clear_process_cache
) -> None:
    import psutil

    calls: list[int] = []

    class _FakeProc:
        def __init__(self, pid: int) -> None:
            calls.append(pid)

        def name(self) -> str:
            return "cached.exe"

    monkeypatch.setattr(psutil, "Process", _FakeProc)

    assert uia_mod._get_process_name_by_pid(9999) == "cached.exe"
    assert uia_mod._get_process_name_by_pid(9999) == "cached.exe"
    assert calls == [9999]


def test_process_name_cache_concurrent_access(
    monkeypatch, _clear_process_cache
) -> None:
    import threading

    import psutil

    class _FakeProc:
        def __init__(self, pid: int) -> None:
            pass

        def name(self) -> str:
            return "concurrent.exe"

    monkeypatch.setattr(psutil, "Process", _FakeProc)

    results: list[str | None] = []

    def worker() -> None:
        results.append(uia_mod._get_process_name_by_pid(8888))

    threads = [threading.Thread(target=worker) for _ in range(16)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert results == ["concurrent.exe"] * 16
    assert uia_mod._PROCESS_NAME_CACHE[8888] == "concurrent.exe"
