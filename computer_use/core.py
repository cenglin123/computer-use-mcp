"""Core Computer Use primitives: screenshot, coordinate conversion, mouse/keyboard."""

from __future__ import annotations

import base64
import ctypes
import io
import math
import sys
from pathlib import Path
from typing import NamedTuple

import mss
import pyautogui
from PIL import Image, ImageDraw

from computer_use.safety import SafetyError, validate_coordinate

# Make this process DPI-aware so that pyautogui coordinates and mss screenshots
# use a consistent coordinate system. On Windows this affects how logical vs
# physical pixels are reported.
try:
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:  # pragma: no cover
    pass

# Suppress pyautogui failsafe moving too fast warnings in headless tests.
pyautogui.FAILSAFE = True

#: Process-wide pause (seconds) inserted by pyautogui after every input call.
#: This is a single global switch shared by all input tools; it cannot be
#: tuned per tool. FAILSAFE stays enabled regardless of this value.
DEFAULT_ACTION_PAUSE: float = 0.02

#: Default duration (seconds) for smooth cursor movement in mouse tools.
DEFAULT_MOVE_DURATION: float = 0.1

#: Default interval (seconds) between keystrokes in type_text.
DEFAULT_TYPE_INTERVAL: float = 0.005

pyautogui.PAUSE = DEFAULT_ACTION_PAUSE


def apply_input_settings(
    action_pause: float | None = None,
    move_duration: float | None = None,
    type_interval: float | None = None,
) -> None:
    """Apply configured input timing defaults process-wide.

    ``None`` leaves the current value unchanged. Called once at server
    startup from the loaded configuration. ``action_pause`` maps to the
    global ``pyautogui.PAUSE`` and therefore affects every input tool,
    not just one.
    """
    global DEFAULT_ACTION_PAUSE, DEFAULT_MOVE_DURATION, DEFAULT_TYPE_INTERVAL
    if action_pause is not None:
        DEFAULT_ACTION_PAUSE = action_pause
    if move_duration is not None:
        DEFAULT_MOVE_DURATION = move_duration
    if type_interval is not None:
        DEFAULT_TYPE_INTERVAL = type_interval
    pyautogui.PAUSE = DEFAULT_ACTION_PAUSE

#: Supported mouse buttons for low-level input primitives.
VALID_MOUSE_BUTTONS = {"left", "right", "middle"}


def validate_button(button: str) -> str:
    """Return a normalized mouse button name or raise ValueError."""
    normalized = button.lower()
    if normalized not in VALID_MOUSE_BUTTONS:
        raise ValueError(f"Invalid mouse button: {button!r}. Use left/right/middle.")
    return normalized


class ScreenInfo(NamedTuple):
    width: int
    height: int


class MonitorInfo(NamedTuple):
    index: int
    primary: bool
    left: int
    top: int
    width: int
    height: int


class RECT(ctypes.Structure):  # noqa: N801
    _fields_ = [
        ("left", ctypes.c_long),
        ("top", ctypes.c_long),
        ("right", ctypes.c_long),
        ("bottom", ctypes.c_long),
    ]


class CoordinateSystem:
    """Coordinate system for multi-monitor virtual screen.

    All public tool-facing coordinates are **physical virtual screen pixels**
    (mss coordinates). The origin is the top-left of the virtual desktop and
    coordinates map 1:1 with screenshot pixels. This class validates that
    coordinates fall within an actual monitor and routes them to the containing
    monitor when needed.
    """

    _TOLERANCE = 0.05

    def __init__(self) -> None:
        with mss.MSS() as sct:
            # Virtual screen physical bounds (monitors[0] in mss).
            virtual = sct.monitors[0]
            self.virtual_left = virtual["left"]
            self.virtual_top = virtual["top"]
            self.virtual_width = virtual["width"]
            self.virtual_height = virtual["height"]

            # Per-monitor physical bounds. mss uses 1-based indexing where 1 is
            # the primary monitor.
            self.monitors: list[dict[str, int]] = list(sct.monitors[1:])

            # Primary monitor physical bounds.
            primary = sct.monitors[1]
            self.primary_left = primary["left"]
            self.primary_top = primary["top"]
            self.primary_width_phys = primary["width"]
            self.primary_height_phys = primary["height"]

        # Logical size from pyautogui (Windows scaled logical pixels of the
        # primary monitor). Used only for uniform scaling detection.
        self.logical_width, self.logical_height = pyautogui.size()

        # Detect mixed scaling: if any monitor has a different physical/logical
        # ratio than the primary, refuse to operate. This is an MVP limitation
        # documented in the README.
        self._validate_uniform_scaling()

    def _get_monitor_logical_sizes(self) -> list[dict[str, int]]:
        """Return logical (system-DPI) bounds for all monitors.

        Uses EnumDisplayMonitors which returns system-DPI-aware logical
        coordinates after SetProcessDPIAware has been called.
        """
        monitors: list[dict[str, int]] = []

        try:
            user32 = ctypes.windll.user32
        except Exception:  # pragma: no cover
            return monitors

        def callback(hMonitor, hdcMonitor, lprcMonitor, dwData):  # noqa: N803, ARG001
            rect = ctypes.cast(lprcMonitor, ctypes.POINTER(RECT)).contents
            monitors.append(
                {
                    "left": rect.left,
                    "top": rect.top,
                    "width": rect.right - rect.left,
                    "height": rect.bottom - rect.top,
                }
            )
            return 1

        MONITORENUMPROC = ctypes.WINFUNCTYPE(  # noqa: N806
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.POINTER(RECT),
            ctypes.c_long,
        )

        try:
            user32.EnumDisplayMonitors(None, None, MONITORENUMPROC(callback), 0)
        except Exception:  # pragma: no cover
            return []

        return monitors

    def _validate_uniform_scaling(self) -> None:
        """Raise RuntimeError if monitors have mismatched physical/logical ratios."""
        if self.logical_width == 0 or self.logical_height == 0:
            return

        primary_ratio_w = self.primary_width_phys / self.logical_width
        primary_ratio_h = self.primary_height_phys / self.logical_height

        logical_sizes = self._get_monitor_logical_sizes()

        for i, mon in enumerate(self.monitors, start=1):
            if i - 1 >= len(logical_sizes):
                continue
            logical = logical_sizes[i - 1]
            if logical["width"] == 0 or logical["height"] == 0:
                continue

            ratio_w = mon["width"] / logical["width"]
            ratio_h = mon["height"] / logical["height"]

            if (
                abs(ratio_w - primary_ratio_w) > self._TOLERANCE
                or abs(ratio_h - primary_ratio_h) > self._TOLERANCE
            ):
                raise RuntimeError(
                    f"Mixed-DPI multi-monitor setup detected: monitor {i} "
                    f"scale {ratio_w:.3f}x{ratio_h:.3f} differs from primary "
                    f"{primary_ratio_w:.3f}x{primary_ratio_h:.3f}. "
                    "Computer Use MVP does not support mixed-DPI setups."
                )

    def to_physical(self, x: int, y: int) -> tuple[int, int]:
        """Validate coordinates and route them to the containing monitor.

        Coordinates are already in physical virtual screen pixels, so this
        method only verifies that they fall within an actual monitor (not a gap
        in the virtual screen) and returns them unchanged.
        """
        if x < self.virtual_left or y < self.virtual_top:
            raise SafetyError(
                f"Coordinate ({x}, {y}) is outside virtual screen bounds "
                f"({self.virtual_width}x{self.virtual_height})."
            )
        if (
            x >= self.virtual_left + self.virtual_width
            or y >= self.virtual_top + self.virtual_height
        ):
            raise SafetyError(
                f"Coordinate ({x}, {y}) is outside virtual screen bounds "
                f"({self.virtual_width}x{self.virtual_height})."
            )

        for mon in self.monitors:
            if (
                mon["left"] <= x < mon["left"] + mon["width"]
                and mon["top"] <= y < mon["top"] + mon["height"]
            ):
                return x, y

        raise SafetyError(
            f"Coordinate ({x}, {y}) falls in a virtual screen gap and is not on any monitor."
        )

    def get_screen_size(self) -> ScreenInfo:
        """Return the physical virtual screen size."""
        return ScreenInfo(width=self.virtual_width, height=self.virtual_height)

    def get_monitors(self) -> list[MonitorInfo]:
        """Return metadata for all connected monitors."""
        result: list[MonitorInfo] = []
        for i, mon in enumerate(self.monitors, start=1):
            result.append(
                MonitorInfo(
                    index=i,
                    primary=(mon["left"] == self.primary_left and mon["top"] == self.primary_top),
                    left=mon["left"],
                    top=mon["top"],
                    width=mon["width"],
                    height=mon["height"],
                )
            )
        return result


_coordinate_system_instance: CoordinateSystem | None = None


def get_coordinate_system() -> CoordinateSystem:
    """Return the cached CoordinateSystem singleton."""
    global _coordinate_system_instance
    if _coordinate_system_instance is None:
        _coordinate_system_instance = CoordinateSystem()
    return _coordinate_system_instance


def get_monitors() -> list[MonitorInfo]:
    """Return metadata for all connected monitors."""
    return get_coordinate_system().get_monitors()


def _draw_cursor_marker(pil_img: Image.Image, cursor_x: int, cursor_y: int) -> None:
    """Draw a red cross-hair marker at the given image coordinates."""
    draw = ImageDraw.Draw(pil_img)
    width, height = pil_img.size
    if not (0 <= cursor_x < width and 0 <= cursor_y < height):
        return

    cross_len = 20
    color = (255, 0, 0)
    draw.line(
        [(max(0, cursor_x - cross_len), cursor_y), (min(width - 1, cursor_x + cross_len), cursor_y)],
        fill=color,
        width=2,
    )
    draw.line(
        [(cursor_x, max(0, cursor_y - cross_len)), (cursor_x, min(height - 1, cursor_y + cross_len))],
        fill=color,
        width=2,
    )
    draw.ellipse(
        [(cursor_x - 3, cursor_y - 3), (cursor_x + 3, cursor_y + 3)],
        fill=color,
    )


def screenshot(monitor: int = 0) -> str:
    """Take a screenshot and return a base64 PNG.

    A red cross-hair marker is drawn at the current cursor position.

    Args:
        monitor: 0 for the entire virtual desktop, or a 1-based mss monitor
            index (1 = primary, 2 = secondary, etc.).
    """
    with mss.MSS() as sct:
        if monitor < 0 or monitor >= len(sct.monitors):
            raise ValueError(f"Invalid monitor index: {monitor}")
        mon = sct.monitors[monitor]
        img = sct.grab(mon)
    pil_img = Image.frombytes("RGB", img.size, img.rgb)
    cursor_x, cursor_y = pyautogui.position()
    _draw_cursor_marker(pil_img, cursor_x - mon["left"], cursor_y - mon["top"])
    buffer = io.BytesIO()
    pil_img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def save_screenshot(path: str | Path, monitor: int = 0) -> Path:
    """Take a screenshot and save it as a PNG file.

    A red cross-hair marker is drawn at the current cursor position to make
    debugging click coordinates easier.

    Args:
        path: Destination file path. Parent directory must exist.
        monitor: 0 for the entire virtual desktop, or a 1-based mss monitor
            index (1 = primary, 2 = secondary, etc.).

    Returns:
        The resolved Path of the saved file.
    """
    dest = Path(path).resolve()
    if not dest.parent.is_dir():
        raise ValueError(f"Directory does not exist: {dest.parent}")

    with mss.MSS() as sct:
        if monitor < 0 or monitor >= len(sct.monitors):
            raise ValueError(f"Invalid monitor index: {monitor}")
        mon = sct.monitors[monitor]
        img = sct.grab(mon)
    pil_img = Image.frombytes("RGB", img.size, img.rgb)
    cursor_x, cursor_y = pyautogui.position()
    _draw_cursor_marker(pil_img, cursor_x - mon["left"], cursor_y - mon["top"])
    pil_img.save(dest, format="PNG")
    return dest


def create_redacted_image(width: int, height: int) -> str:
    """Return a fully-redacted red image as a base64 PNG."""
    pil_img = Image.new("RGB", (width, height), color=(255, 0, 0))
    buffer = io.BytesIO()
    pil_img.save(buffer, format="PNG")
    return base64.b64encode(buffer.getvalue()).decode("utf-8")


def save_redacted_image(path: str | Path, width: int, height: int) -> Path:
    """Save a fully-redacted red image as a PNG file."""
    dest = Path(path).resolve()
    if not dest.parent.is_dir():
        raise ValueError(f"Directory does not exist: {dest.parent}")
    pil_img = Image.new("RGB", (width, height), color=(255, 0, 0))
    pil_img.save(dest, format="PNG")
    return dest


def compress_for_inline(
    pil_img: Image.Image,
    *,
    max_width: int = 1600,
    jpeg_quality: int = 75,
) -> tuple[bytes, str]:
    """Compress a screenshot for inline transmission to the MCP client.

    Resizes proportionally if wider than *max_width*, then encodes as JPEG.
    Returns ``(raw_bytes, mime_type)``.  The caller is responsible for
    base64-encoding the returned bytes and wrapping them in an
    ``ImageContent`` block.

    The on-disk saved file is *never* compressed — this function is only for
    the inline variant that accompanies ``include_image=true``.
    """
    img = pil_img.copy()
    if img.mode not in ("RGB", "L"):
        img = img.convert("RGB")
    inline_width, inline_height = inline_image_dimensions(
        img.width, img.height, max_width
    )
    if (inline_width, inline_height) != img.size:
        img = img.resize((inline_width, inline_height), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)
    return buf.getvalue(), "image/jpeg"


def inline_image_dimensions(
    source_width: int,
    source_height: int,
    max_width: int,
) -> tuple[int, int]:
    """Return the pixel dimensions used for an inline screenshot."""
    if source_width <= 0 or source_height <= 0:
        raise ValueError("source image dimensions must be positive")
    if max_width <= 0 or source_width <= max_width:
        return source_width, source_height
    ratio = max_width / source_width
    return max_width, max(int(source_height * ratio), 1)


def map_inline_pixel_to_source(
    inline_x: int,
    inline_y: int,
    *,
    inline_width: int,
    inline_height: int,
    source_width: int,
    source_height: int,
) -> tuple[int, int]:
    """Map an inline pixel centre to a clamped saved-image pixel."""
    if inline_width <= 0 or inline_height <= 0:
        raise ValueError("inline image dimensions must be positive")
    if source_width <= 0 or source_height <= 0:
        raise ValueError("source image dimensions must be positive")
    source_x = math.floor((inline_x + 0.5) * source_width / inline_width)
    source_y = math.floor((inline_y + 0.5) * source_height / inline_height)
    return (
        min(max(source_x, 0), source_width - 1),
        min(max(source_y, 0), source_height - 1),
    )


get_inline_image_dimensions = inline_image_dimensions
inline_pixel_to_source_pixel = map_inline_pixel_to_source


def validate_duration(duration: float) -> float:
    """Validate that *duration* is a non-negative finite number.

    Args:
        duration: Desired movement duration in seconds.

    Returns:
        The validated duration.

    Raises:
        ValueError: If *duration* is negative, NaN, or not finite.
    """
    if duration != duration:  # NaN is the only value that does not equal itself.
        raise ValueError(f"duration must be a real number, got NaN")
    if duration < 0:
        raise ValueError(f"duration must be non-negative, got {duration}")
    if duration == float("inf"):
        raise ValueError(f"duration must be finite, got {duration}")
    return duration


def _validate_input_coordinate(
    cs: CoordinateSystem,
    x: int,
    y: int,
) -> tuple[int, int]:
    """Validate a final input coordinate and return its physical position."""
    size = cs.get_screen_size()
    validate_coordinate(x, y, size.width, size.height, monitors=cs.monitors)
    return cs.to_physical(x, y)


def _validate_current_input_coordinate() -> tuple[int, int]:
    """Validate and return the current cursor position for coordinate-free input."""
    x, y = pyautogui.position()
    cs = get_coordinate_system()
    _validate_input_coordinate(cs, x, y)
    return x, y


def click(x: int, y: int, duration: float | None = None, button: str = "left") -> None:
    """Click at physical virtual screen coordinates (x, y).

    Args:
        duration: Seconds to spend moving the cursor to the target before
            clicking. ``None`` (default) resolves to ``DEFAULT_MOVE_DURATION``
            at call time, so startup configuration applies. A small positive
            value keeps hover-activated menus open.
        button: Mouse button to click. One of ``left`` (default), ``right``,
            or ``middle``.
    """
    if duration is None:
        duration = DEFAULT_MOVE_DURATION
    validate_duration(duration)
    button = validate_button(button)
    cs = get_coordinate_system()
    phys_x, phys_y = _validate_input_coordinate(cs, x, y)
    pyautogui.click(phys_x, phys_y, duration=duration, button=button)


def double_click(x: int, y: int, duration: float | None = None, button: str = "left") -> None:
    """Double-click at physical virtual screen coordinates (x, y).

    Args:
        duration: Seconds to spend moving the cursor to the target before
            double-clicking. ``None`` (default) resolves to
            ``DEFAULT_MOVE_DURATION`` at call time.
        button: Mouse button to double-click. One of ``left`` (default),
            ``right``, or ``middle``.
    """
    if duration is None:
        duration = DEFAULT_MOVE_DURATION
    validate_duration(duration)
    button = validate_button(button)
    cs = get_coordinate_system()
    phys_x, phys_y = _validate_input_coordinate(cs, x, y)
    pyautogui.doubleClick(phys_x, phys_y, duration=duration, button=button)


def move_to(x: int, y: int, duration: float | None = None) -> None:
    """Move the cursor to physical virtual screen coordinates (x, y).

    Args:
        duration: Seconds to spend moving the cursor. ``None`` (default)
            resolves to ``DEFAULT_MOVE_DURATION`` at call time. A small
            positive value keeps hover-activated menus open.
    """
    if duration is None:
        duration = DEFAULT_MOVE_DURATION
    validate_duration(duration)
    cs = get_coordinate_system()
    phys_x, phys_y = _validate_input_coordinate(cs, x, y)
    pyautogui.moveTo(phys_x, phys_y, duration=duration)


def scroll(amount: int, x: int | None = None, y: int | None = None) -> None:
    """Scroll the mouse wheel by amount, optionally at physical virtual screen coordinates."""
    if x is not None and y is not None:
        cs = get_coordinate_system()
        phys_x, phys_y = _validate_input_coordinate(cs, x, y)
        pyautogui.scroll(amount, phys_x, phys_y)
    else:
        _validate_current_input_coordinate()
        pyautogui.scroll(amount)


def type_text(text: str, interval: float | None = None) -> None:
    """Type *text* keystroke by keystroke.

    Args:
        interval: Seconds between keystrokes. ``None`` (default) resolves to
            ``DEFAULT_TYPE_INTERVAL`` at call time, so startup configuration
            applies.
    """
    if interval is None:
        interval = DEFAULT_TYPE_INTERVAL
    _validate_current_input_coordinate()
    pyautogui.typewrite(text, interval=interval)


def key_combo(*keys: str) -> None:
    _validate_current_input_coordinate()
    pyautogui.hotkey(*keys)


def mouse_down(x: int, y: int, button: str = "left") -> None:
    """Press a mouse button at physical virtual screen coordinates (x, y)."""
    button = validate_button(button)
    cs = get_coordinate_system()
    phys_x, phys_y = _validate_input_coordinate(cs, x, y)
    # The initial moveTo intentionally passes no duration (instant jump); it
    # is not governed by DEFAULT_MOVE_DURATION.
    pyautogui.moveTo(phys_x, phys_y)
    pyautogui.mouseDown(button=button)


def mouse_up(x: int | None = None, y: int | None = None, button: str = "left") -> None:
    """Release a mouse button, optionally after moving to (x, y)."""
    button = validate_button(button)
    if x is not None and y is not None:
        cs = get_coordinate_system()
        phys_x, phys_y = _validate_input_coordinate(cs, x, y)
        # The initial moveTo intentionally passes no duration (instant jump);
        # it is not governed by DEFAULT_MOVE_DURATION.
        pyautogui.moveTo(phys_x, phys_y)
    else:
        _validate_current_input_coordinate()
    pyautogui.mouseUp(button=button)


def drag(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    duration: float | None = None,
    button: str = "left",
) -> None:
    """Drag the mouse from (start_x, start_y) to (end_x, end_y).

    Args:
        duration: Seconds to spend moving the cursor from the start point to
            the end point while the button is held. ``None`` (default)
            resolves to ``DEFAULT_MOVE_DURATION`` at call time.
        button: Mouse button to hold during the drag. Defaults to ``left``.
    """
    if duration is None:
        duration = DEFAULT_MOVE_DURATION
    validate_duration(duration)
    button = validate_button(button)
    cs = get_coordinate_system()
    phys_start_x, phys_start_y = _validate_input_coordinate(cs, start_x, start_y)
    phys_end_x, phys_end_y = _validate_input_coordinate(cs, end_x, end_y)
    # The initial moveTo to the start point intentionally passes no duration
    # (instant jump); it is not governed by DEFAULT_MOVE_DURATION.
    pyautogui.moveTo(phys_start_x, phys_start_y)
    pyautogui.mouseDown(button=button)
    pyautogui.moveTo(phys_end_x, phys_end_y, duration=duration)
    pyautogui.mouseUp(button=button)


def scroll(
    amount: int | None = None,
    x: int | None = None,
    y: int | None = None,
    direction: str | None = None,
    clicks: int = 3,
) -> None:
    """Scroll the mouse wheel by amount, optionally at physical virtual screen coordinates.

    Args:
        amount: Number of scroll units. Positive scrolls up, negative down.
            If omitted, ``direction`` and ``clicks`` are used.
        direction: ``up`` or ``down``. Mutually exclusive with ``amount``.
        clicks: Number of clicks when ``direction`` is provided. Defaults to 3.
    """
    if amount is not None and direction is not None:
        raise ValueError("Specify either amount or direction, not both.")

    if direction is not None:
        normalized = direction.lower()
        if normalized == "up":
            amount = abs(clicks)
        elif normalized == "down":
            amount = -abs(clicks)
        else:
            raise ValueError(f"Invalid scroll direction: {direction!r}. Use up/down.")

    if amount is None:
        amount = 0

    if x is not None and y is not None:
        cs = get_coordinate_system()
        phys_x, phys_y = _validate_input_coordinate(cs, x, y)
        pyautogui.scroll(amount, phys_x, phys_y)
    else:
        _validate_current_input_coordinate()
        pyautogui.scroll(amount)


def key_down(key: str) -> None:
    """Hold a keyboard key down (press without release)."""
    _validate_current_input_coordinate()
    pyautogui.keyDown(key)


def key_up(key: str) -> None:
    """Release a keyboard key held with ``key_down``."""
    _validate_current_input_coordinate()
    pyautogui.keyUp(key)


def press_key(key: str) -> None:
    """Press and release a single keyboard key."""
    _validate_current_input_coordinate()
    pyautogui.press(key)


if __name__ == "__main__":  # pragma: no cover
    # Simple debug harness.
    cmd = sys.argv[1] if len(sys.argv) > 1 else "screenshot"
    if cmd == "screenshot":
        print(screenshot())
    elif cmd == "size":
        info = get_coordinate_system().get_screen_size()
        print(f"{info.width}x{info.height}")
    else:
        raise SystemExit(f"Unknown command: {cmd}")
