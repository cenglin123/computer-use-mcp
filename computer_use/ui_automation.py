"""Windows UI Automation helpers for control inspection and fallback locating.

This module is optional at runtime; failures are logged and fall back to
coordinate-based operations.
"""

from __future__ import annotations

import ctypes
import logging
import math
import threading
import time
from ctypes import wintypes
from typing import Any, NamedTuple

from computer_use.core import get_coordinate_system

try:
    import uiautomation as uia
except ImportError:  # pragma: no cover
    uia = None  # type: ignore


logger = logging.getLogger(__name__)


class ControlInfo(NamedTuple):
    name: str | None
    control_type: str | None
    class_name: str | None
    process_name: str | None
    is_password: bool
    rect: tuple[int, int, int, int] | None
    center: tuple[int, int] | None


class Win32WindowInfo(NamedTuple):
    hwnd: int
    title: str
    pid: int
    class_name: str
    rect: tuple[int, int, int, int]


try:
    _user32 = ctypes.windll.user32
    _WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
except Exception:  # pragma: no cover - non-Windows platforms
    _user32 = None
    _WNDENUMPROC = None


def _uia_available() -> bool:
    return uia is not None


def _enum_windows_win32() -> list[Win32WindowInfo] | None:
    """Enumerate visible top-level windows via Win32 (fast, UIA-free).

    Returns ``None`` when Win32 enumeration is unavailable or fails so
    callers can fall back to the UIA-based path. Unlike a UIA desktop
    traversal, ``EnumWindows`` cannot be stalled by a hung application.
    """
    if _user32 is None or _WNDENUMPROC is None:
        return None

    windows: list[Win32WindowInfo] = []

    def _callback(hwnd: int, _lparam: int) -> bool:
        try:
            if not _user32.IsWindowVisible(hwnd):
                return True
            rect = wintypes.RECT()
            if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                return True
            title = ""
            length = _user32.GetWindowTextLengthW(hwnd)
            if length > 0:
                buf = ctypes.create_unicode_buffer(length + 1)
                _user32.GetWindowTextW(hwnd, buf, length + 1)
                title = buf.value
            pid = wintypes.DWORD()
            _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            class_buf = ctypes.create_unicode_buffer(256)
            _user32.GetClassNameW(hwnd, class_buf, len(class_buf))
            windows.append(
                Win32WindowInfo(
                    hwnd=hwnd,
                    title=title,
                    pid=pid.value,
                    class_name=class_buf.value,
                    rect=(rect.left, rect.top, rect.right, rect.bottom),
                )
            )
        except Exception:  # pragma: no cover - defensive: never abort enumeration
            logger.debug("EnumWindows callback failed for hwnd=%s", hwnd)
        return True

    try:
        if not _user32.EnumWindows(_WNDENUMPROC(_callback), 0):
            logger.debug("EnumWindows returned failure")
            return None
    except Exception as exc:  # pragma: no cover
        logger.debug("EnumWindows failed: %s", exc)
        return None
    return windows


def _find_window_info_by_name(name: str) -> Win32WindowInfo | None:
    """Return the first visible top-level window whose title contains ``name``."""
    windows = _enum_windows_win32()
    if not windows:
        return None
    needle = name.lower()
    for window in windows:
        if needle in window.title.lower():
            return window
    return None


#: Process-wide pid -> process-name cache shared with ``snapshot``. Stale
#: entries (pid reuse, process exit) are tolerated by design. Writes are
#: serialized because asyncio.to_thread and background tasks hit this
#: concurrently (see _get_process_name_by_pid).
_PROCESS_NAME_CACHE: dict[int, str | None] = {}
_PROCESS_NAME_LOCK = threading.Lock()
_CACHE_MISS = object()


def _get_process_name_by_pid(proc_id: int) -> str | None:
    """Resolve ``proc_id`` to a process name, caching the result process-wide."""
    cached = _PROCESS_NAME_CACHE.get(proc_id, _CACHE_MISS)
    if cached is not _CACHE_MISS:
        return cached  # type: ignore[return-value]
    name: str | None = None
    try:
        import psutil

        name = psutil.Process(proc_id).name()
    except Exception:
        name = None
    with _PROCESS_NAME_LOCK:
        _PROCESS_NAME_CACHE[proc_id] = name
    return name


def _get_foreground_control() -> object | None:
    if uia is None:
        return None
    try:
        return uia.GetForegroundControl()
    except Exception as exc:  # pragma: no cover
        logger.debug("uiautomation foreground control failed: %s", exc)
        return None


def _get_root_control() -> object | None:
    if uia is None:
        return None
    try:
        return uia.GetRootControl()
    except Exception as exc:  # pragma: no cover
        logger.debug("uiautomation root control failed: %s", exc)
        return None


def _control_matches(
    control: object,
    name: str | None,
    automation_id: str | None,
    control_type: str | None,
    class_name: str | None,
    match: str,
) -> bool:
    """Return True if a control matches all provided criteria."""
    if name is not None:
        control_name = getattr(control, "Name", "") or ""
        if match == "exact":
            if control_name.lower() != name.lower():
                return False
        elif match == "startswith":
            if not control_name.lower().startswith(name.lower()):
                return False
        else:  # contains
            if name.lower() not in control_name.lower():
                return False

    if automation_id is not None:
        if (getattr(control, "AutomationId", "") or "").lower() != automation_id.lower():
            return False

    if control_type is not None:
        if (getattr(control, "ControlTypeName", "") or "").lower() != control_type.lower():
            return False

    if class_name is not None:
        if (getattr(control, "ClassName", "") or "").lower() != class_name.lower():
            return False

    return True


class _TraversalResult(list[object]):
    """List-compatible traversal result carrying completeness metadata."""

    def __init__(self, values: list[object], *, truncated: bool = False, timed_out: bool = False) -> None:
        super().__init__(values)
        self.truncated = truncated
        self.timed_out = timed_out


def _collect_descendants(
    control: object,
    *,
    max_nodes: int | None = None,
    deadline: float | None = None,
) -> _TraversalResult:
    """Return all descendants of ``control`` in depth-first pre-order.

    Prefer ``GetDescendantControls`` when available; otherwise recurse via
    ``GetFirstChildControl`` and ``GetNextSiblingControl``.
    """
    if control is None:
        return _TraversalResult([])

    # The bulk UIA call is efficient, but it cannot be bounded reliably. Use
    # the explicit walk whenever a caller supplied a budget.
    if max_nodes is None and deadline is None and hasattr(control, "GetDescendantControls"):
        try:
            return _TraversalResult(list(control.GetDescendantControls()))
        except Exception as exc:  # pragma: no cover
            logger.debug("GetDescendantControls failed, falling back: %s", exc)

    result: list[object] = []
    stack = [control]
    truncated = False
    timed_out = False
    while stack:
        if deadline is not None and time.monotonic() >= deadline:
            timed_out = True
            truncated = True
            break
        if max_nodes is not None and len(result) >= max_nodes:
            truncated = True
            break
        current = stack.pop()
        if current is not control:
            result.append(current)
        try:
            child = getattr(current, "GetFirstChildControl", lambda: None)()
        except Exception as exc:
            # A single hung/dead element (COMError) must not abort the walk;
            # skip its subtree and keep collecting.
            logger.debug("skipping element after COM failure: %s", exc)
            continue
        siblings = []
        sibling = child
        while sibling is not None:
            siblings.append(sibling)
            try:
                sibling = getattr(sibling, "GetNextSiblingControl", lambda: None)()
            except Exception as exc:
                # Keep the siblings collected so far; drop only the rest.
                logger.debug("skipping remaining siblings after COM failure: %s", exc)
                sibling = None
        # Pre-order: push siblings in reverse so the first child is popped first.
        stack.extend(reversed(siblings))
    return _TraversalResult(result, truncated=truncated, timed_out=timed_out)


def _control_to_info(control: object) -> ControlInfo:
    rect = getattr(control, "BoundingRectangle", None)
    if rect is not None:
        rect_tuple = (rect.left, rect.top, rect.right, rect.bottom)
        center = ((rect.left + rect.right) // 2, (rect.top + rect.bottom) // 2)
    else:
        rect_tuple = None
        center = None
    return ControlInfo(
        name=getattr(control, "Name", None) or None,
        control_type=getattr(control, "ControlTypeName", None) or None,
        class_name=getattr(control, "ClassName", None) or None,
        process_name=_get_process_name(control),
        is_password=bool(getattr(control, "IsPassword", False)),
        rect=rect_tuple,
        center=center,
    )


def inspect_point(x: int, y: int) -> ControlInfo:
    """Inspect the control at the given physical virtual screen coordinates.

    The input is in physical virtual screen pixels (mss coordinates), which map
    1:1 with screenshot pixels. ``ControlFromPoint`` on Windows expects physical
    screen coordinates, so the value is validated and routed through the
    coordinate system but passed through unchanged.
    """
    if uia is None:
        return ControlInfo(
            name=None,
            control_type=None,
            class_name=None,
            process_name=None,
            is_password=False,
            rect=None,
            center=None,
        )

    try:
        cs = get_coordinate_system()
        phys_x, phys_y = cs.to_physical(x, y)
        control = uia.ControlFromPoint(phys_x, phys_y)
        if control is None:
            raise RuntimeError("No control at point")
        return _control_to_info(control)
    except Exception as exc:  # pragma: no cover
        logger.debug("inspect_point failed: %s", exc)
        return ControlInfo(
            name=None,
            control_type=None,
            class_name=None,
            process_name=None,
            is_password=False,
            rect=None,
            center=None,
        )


def get_top_level_windows_in_rect(
    bounds: tuple[int, int, int, int],
) -> list[ControlInfo] | None:
    """Return visible top-level windows intersecting ``bounds``.

    Uses Win32 ``EnumWindows`` instead of a UIA desktop traversal: a hung
    application can stall UIA enumeration for ~60s, while the Win32 path
    stays in the millisecond range. Process names resolve through the shared
    pid cache. ``None`` indicates that enumeration was unavailable or failed,
    allowing callers to choose a conservative fallback (fail-safe preserved).
    """
    windows = _enum_windows_win32()
    if windows is None:
        return None

    left, top, right, bottom = bounds
    result: list[ControlInfo] = []
    for window in windows:
        w_left, w_top, w_right, w_bottom = window.rect
        intersects = (
            w_right > left
            and w_left < right
            and w_bottom > top
            and w_top < bottom
        )
        if not intersects:
            continue
        result.append(
            ControlInfo(
                name=window.title or None,
                control_type="Window",
                class_name=window.class_name or None,
                process_name=_get_process_name_by_pid(window.pid),
                is_password=False,
                rect=window.rect,
                center=((w_left + w_right) // 2, (w_top + w_bottom) // 2),
            )
        )
    return result


def _get_process_name(control: object) -> str | None:
    try:
        proc_id = getattr(control, "ProcessId", None)
        if proc_id is None:
            return None
        return _get_process_name_by_pid(int(proc_id))
    except Exception:  # pragma: no cover
        return None


def find_control_by_name(name: str) -> ControlInfo | None:
    """Find a control by its automation name and return its center."""
    if uia is None:
        return None
    try:
        root = uia.GetRootControl()
        control = root.GetFirstChildControl(
            lambda ctrl, _target=name: ctrl.Name == _target
        )
        if control is None:
            return None
        return _control_to_info(control)
    except Exception as exc:  # pragma: no cover
        logger.debug("find_control_by_name failed: %s", exc)
        return None


def _find_window_by_name(name: str) -> object | None:
    """Return the first UIA window whose title contains ``name`` (case-insensitive).

    Fast path: Win32 ``EnumWindows`` locates the hwnd by title, then
    ``uiautomation.ControlFromHandle`` bridges it back to a UIA object. When
    the Win32 path misses or the bridge fails, fall back to the full UIA
    desktop traversal.
    """
    info = _find_window_info_by_name(name)
    if info is not None and uia is not None:
        try:
            control = uia.ControlFromHandle(info.hwnd)
            if control is not None:
                return control
        except Exception as exc:
            logger.debug(
                "ControlFromHandle bridge failed for hwnd=%s: %s", info.hwnd, exc
            )

    root = _get_root_control()
    if root is None:
        return None
    for descendant in _collect_descendants(root):
        control_type = (getattr(descendant, "ControlTypeName", "") or "").lower()
        if control_type != "window":
            continue
        window_name = getattr(descendant, "Name", "") or ""
        if name.lower() in window_name.lower():
            return descendant
    return None


def _info_to_result(info: ControlInfo) -> dict[str, Any]:
    return {
        "found": True,
        "name": info.name,
        "control_type": info.control_type,
        "class_name": info.class_name,
        "rect": (
            {
                "left": info.rect[0],
                "top": info.rect[1],
                "right": info.rect[2],
                "bottom": info.rect[3],
            }
            if info.rect is not None
            else None
        ),
        "center": (
            {"x": info.center[0], "y": info.center[1]}
            if info.center is not None
            else None
        ),
        "process_name": info.process_name,
    }


def _find_control_object(
    name: str | None = None,
    automation_id: str | None = None,
    control_type: str | None = None,
    class_name: str | None = None,
    scope: str = "desktop",
    window_name: str | None = None,
    match: str = "contains",
    max_nodes: int | None = None,
    deadline: float | None = None,
    return_status: bool = False,
) -> object | tuple[object | None, _TraversalResult] | None:
    """Return the first matching UIA control object, or None."""
    if not _uia_available():
        return (None, _TraversalResult([])) if return_status else None

    if scope not in {"desktop", "foreground", "window"}:
        raise ValueError(f"Invalid scope: {scope}. Must be one of desktop, foreground, window.")

    if scope == "window" and not window_name:
        raise ValueError("window_name is required when scope='window'.")

    if scope == "desktop":
        root = _get_root_control()
    elif scope == "foreground":
        root = _get_foreground_control()
    else:  # scope == "window"
        root = _find_window_by_name(window_name)
        if root is None:
            return (None, _TraversalResult([])) if return_status else None

    if root is None:
        return (None, _TraversalResult([])) if return_status else None

    descendants = _collect_descendants(root, max_nodes=max_nodes, deadline=deadline)
    for descendant in descendants:
        if _control_matches(descendant, name, automation_id, control_type, class_name, match):
            return (descendant, descendants) if return_status else descendant
    return (None, descendants) if return_status else None


def _read_control_state(control: object, name: str, *, default: bool = True, max_search_seconds: float | None = None) -> bool:
    """Read a UIA state member whether a test double exposes a value or a method."""
    marker = object()
    value: Any = getattr(control, name, marker)
    if value is marker:
        return default
    if callable(value):
        try:
            if name == "Exists" and max_search_seconds is not None:
                value = value(maxSearchSeconds=max(0.0, max_search_seconds), searchIntervalSeconds=0)
            else:
                value = value()
        except TypeError:
            value = value()
    return bool(value)


def _is_control_available(control: object, *, max_search_seconds: float | None = None) -> bool:
    """Return True if a control exists, is enabled, and is visible."""
    if control is None:
        return False
    try:
        exists = _read_control_state(control, "Exists", max_search_seconds=max_search_seconds)
        if not exists:
            return False
        enabled = _read_control_state(
            control,
            "IsEnabled" if hasattr(control, "IsEnabled") else "Enabled",
            max_search_seconds=max_search_seconds,
        )
        if not enabled:
            return False
        if hasattr(control, "IsOffscreen"):
            return not _read_control_state(control, "IsOffscreen", default=False, max_search_seconds=max_search_seconds)
        return _read_control_state(control, "Visible", max_search_seconds=max_search_seconds)
    except Exception:
        # A dead or hung UIA element is not safe to use as a readiness signal.
        return False


def find_control(
    name: str | None = None,
    automation_id: str | None = None,
    control_type: str | None = None,
    class_name: str | None = None,
    # Note: the MCP layer overrides this default to "foreground"
    # (mcp_server dispatch + tools/schemas.py); direct library callers keep desktop.
    scope: str = "desktop",
    window_name: str | None = None,
    match: str = "contains",
    sensitive_check: bool = True,
) -> dict[str, Any]:
    """Find a control by name/automation id/control type/class name.

    Returns a structured dict so callers can distinguish UIA availability,
    misses, parent-window misses, and safety blocks.
    """
    from computer_use.safety import SafetyError, check_target_window

    if not _uia_available():
        return {"found": False, "uia_available": False, "blocked": False, "reason": "uia_not_available"}

    if not any(param is not None for param in (name, automation_id, control_type, class_name)):
        raise ValueError("At least one of name, automation_id, control_type, or class_name is required.")

    try:
        deadline = time.monotonic() + 2.0
        control, traversal = _find_control_object(
            name=name,
            automation_id=automation_id,
            control_type=control_type,
            class_name=class_name,
            scope=scope,
            window_name=window_name,
            match=match,
            max_nodes=2000,
            deadline=deadline,
            return_status=True,
        )
        if control is None:
            if traversal.truncated:
                return {
                    "found": False,
                    "uia_available": True,
                    "blocked": False,
                    "reason": "traversal_budget_exhausted",
                    "truncated": True,
                    "timeout": traversal.timed_out,
                }
            if scope == "window" and not _find_window_by_name(window_name):
                return {
                    "found": False,
                    "uia_available": True,
                    "blocked": False,
                    "reason": "parent_window_not_found",
                }
            return {"found": False, "uia_available": True, "blocked": False, "reason": "not_found"}

        info = _control_to_info(control)
        if sensitive_check:
            try:
                check_target_window(info.process_name, info.class_name, info.control_type)
            except SafetyError as exc:
                return {
                    "found": False,
                    "uia_available": True,
                    "blocked": True,
                    "reason": "sensitive_window_blocked",
                    "detail": str(exc),
                }
        result = _info_to_result(info)
        if traversal.truncated:
            result["truncated"] = True
            result["traversal_timeout"] = traversal.timed_out
        return result
    except Exception as exc:  # pragma: no cover
        logger.debug("find_control failed: %s", exc)
        return {"found": False, "uia_available": True, "blocked": False, "reason": "not_found"}


def wait_for_window(
    name: str,
    exists: bool = True,
    timeout: float = 10,
    poll_interval: float = 0.2,
) -> dict[str, Any]:
    """Poll until a window with a matching title appears or disappears.

    Polling uses a pure Win32 existence check (title match + rect, no UIA
    bridging) so each poll stays in the millisecond range and cannot be
    stalled by a hung application's UIA tree. UIA is only used as a fallback
    when Win32 enumeration is unavailable.
    """
    win32_ok = _enum_windows_win32() is not None
    if not win32_ok and not _uia_available():
        return {"present": False, "timeout": True, "uia_available": False}

    deadline = time.time() + timeout
    while time.time() < deadline:
        if win32_ok:
            info = _find_window_info_by_name(name)
            if exists and info is not None:
                left, top, right, bottom = info.rect
                return {
                    "present": True,
                    "name": info.title,
                    "rect": {"left": left, "top": top, "right": right, "bottom": bottom},
                }
            if not exists and info is None:
                return {"present": False, "timeout": False}
        else:
            window = _find_window_by_name(name)
            if exists and window is not None:
                rect = getattr(window, "BoundingRectangle", None)
                return {
                    "present": True,
                    "name": getattr(window, "Name", None) or None,
                    "rect": (
                        {"left": rect.left, "top": rect.top, "right": rect.right, "bottom": rect.bottom}
                        if rect is not None
                        else None
                    ),
                }
            if not exists and window is None:
                return {"present": False, "timeout": False}
        time.sleep(poll_interval)

    return {"present": not exists, "timeout": True}


def wait_for_control(
    name: str | None = None,
    automation_id: str | None = None,
    control_type: str | None = None,
    exists: bool = True,
    timeout: float = 10,
    poll_interval: float = 0.2,
) -> dict[str, Any]:
    """Poll until a control becomes available (Exists, Enabled, Visible).

    Searches the foreground window by default and matches controls using the
    same rules as ``find_control``.
    """
    if not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout < 0:
        raise ValueError("timeout must be a non-negative finite number")
    if not isinstance(poll_interval, (int, float)) or not math.isfinite(poll_interval) or poll_interval < 0:
        raise ValueError("poll_interval must be a non-negative finite number")
    if not _uia_available():
        return {"present": False, "timeout": True, "uia_available": False}

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            control, traversal = _find_control_object(
                name=name,
                automation_id=automation_id,
                control_type=control_type,
                scope="foreground",
                match="contains",
                max_nodes=2000,
                deadline=deadline,
                return_status=True,
            )
        except Exception as exc:  # pragma: no cover
            logger.debug("wait_for_control poll failed: %s", exc)
            time.sleep(poll_interval)
            continue

        remaining = max(0.0, deadline - time.monotonic())
        # ``exists=False`` must only report disappearance when the UIA
        # ``Exists`` state is explicitly false.  A disabled, off-screen, or
        # temporarily unreadable control is still present and should keep
        # polling instead of being mistaken for disappearance.
        if control is not None:
            exists_now = _read_control_state(
                control, "Exists", default=True, max_search_seconds=remaining
            )
            if exists_now is False:
                return {"present": False, "timeout": False}
        else:
            exists_now = False
        available = _is_control_available(control, max_search_seconds=remaining)
        info = _control_to_info(control) if control is not None else None

        if exists and available:
            result = {
                "present": True,
                "name": info.name if info is not None else None,
                "control_type": info.control_type if info is not None else None,
                "enabled": True,
                "visible": True,
            }
            if traversal.truncated:
                result["truncated"] = True
                result["traversal_timeout"] = traversal.timed_out
            return result
        if traversal.truncated:
            return {"present": False, "timeout": True, "truncated": True, "traversal_timeout": traversal.timed_out}

        if not exists and control is None and not traversal.truncated:
            return {"present": False, "timeout": False}

        time.sleep(poll_interval)

    return {"present": not exists, "timeout": True}


def _host_process_names() -> set[str]:
    """Return lower-cased process names in the MCP host's parent chain.

    Used by ``activate_window`` to refuse self-activation: the agent's own
    terminal/IDE host window must never be brought to the foreground.
    """
    names: set[str] = set()
    try:
        import os

        import psutil

        proc: Any | None = psutil.Process(os.getpid())
        for _ in range(6):  # bounded ancestor walk
            if proc is None:
                break
            try:
                name = (proc.name() or "").lower()
                if name:
                    names.add(name)
            except Exception:  # pragma: no cover
                pass
            try:
                proc = proc.parent()
            except Exception:  # pragma: no cover
                break
    except Exception:  # pragma: no cover
        pass
    return names


def _foreground_matches(process_name: str | None) -> bool:
    """Return True if the current foreground control belongs to ``process_name``."""
    if not process_name:
        return False
    fg = _get_foreground_control()
    if fg is None:
        return False
    try:
        fg_process = _get_process_name(fg)
    except Exception:  # pragma: no cover
        return False
    return bool(fg_process) and fg_process.lower() == process_name.lower()


def activate_window(name: str) -> dict[str, Any]:
    """Bring a window whose title contains ``name`` to the foreground.

    One-shot lookup + activate; does not poll. Call ``wait_for_window`` first if
    the window may not exist yet. The implementation:

    - refuses to activate the MCP host's own window (``self_activation_blocked``),
    - blocks sensitive processes via ``check_target_window`` (``blocked``),
    - distinguishes windows that do not support activation (``not_activatable``),
    - captures COM/UIPI failures (``activate_failed``),
    - post-verifies the foreground window and flags silent cross-desktop
      failures (``activation_unconfirmed``).
    """
    from computer_use.safety import SafetyError, check_target_window

    if not _uia_available():
        return {"activated": False, "uia_available": False, "reason": "uia_unavailable"}

    window = _find_window_by_name(name)
    if window is None:
        return {"activated": False, "reason": "not_found"}

    info = _control_to_info(window)
    proc_name = (info.process_name or "").lower()

    # Self-activation guard: never foreground our own host window.
    if proc_name and proc_name in _host_process_names():
        return {
            "activated": False,
            "reason": "self_activation_blocked",
            "process_name": info.process_name,
            "detail": "refusing to activate own host window",
        }

    # Sensitive-process guard (same mechanism as find_control).
    try:
        check_target_window(info.process_name, info.class_name, info.control_type)
    except SafetyError as exc:
        return {
            "activated": False,
            "reason": "blocked",
            "process_name": info.process_name,
            "detail": str(exc),
        }

    # Capability check: a window without the Window pattern cannot be activated;
    # report it distinctly so callers do not retry as if it were transient.
    if hasattr(window, "GetWindowPattern"):
        try:
            pattern = window.GetWindowPattern()
        except Exception:  # pragma: no cover
            pattern = None
        if pattern is None:
            return {
                "activated": False,
                "reason": "not_activatable",
                "process_name": info.process_name,
                "detail": "window does not support the Window pattern",
            }

    try:
        window.SetActive()
    except Exception as exc:
        return {
            "activated": False,
            "reason": "activate_failed",
            "process_name": info.process_name,
            "detail": str(exc),
        }

    rect = (
        {"left": info.rect[0], "top": info.rect[1], "right": info.rect[2], "bottom": info.rect[3]}
        if info.rect is not None
        else None
    )
    # SetActive may return without error yet not actually foreground (e.g. the
    # window lives on another virtual desktop). Confirm via the foreground control.
    confirmed = _foreground_matches(info.process_name)
    result: dict[str, Any] = {
        "activated": confirmed,
        "name": info.name,
        "process_name": info.process_name,
        "rect": rect,
    }
    if not confirmed:
        result["reason"] = "activation_unconfirmed"
        result["detail"] = "SetActive returned but target is not the foreground window"
    return result
