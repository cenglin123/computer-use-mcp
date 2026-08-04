# Safety & Click Verification

## Safety Rules

- Check monitor bounds with `get_monitors` when coordinates are uncertain.
- Use only main-screen input coordinates unless the tool explicitly supports otherwise.
- Re-observe before clicking if the window moved, focus changed, animation occurred, or a previous action failed.
- Stop and re-plan on `safety_block`, `fail_safe`, `timeout`, `ui_not_found`, or `invalid_tool`; do not repeat blind clicks.
- Use `wait_for_window` and `wait_for_control` before fixed `sleep`. Use `sleep` only for animations or apps that UIA cannot observe.
- Never infer trace or task state by scanning global directories. Use returned `trace_path`, `artifact_root`, `artifacts`, `task_id`, and review tools.
- **Verify window ownership before acting on a desktop-scope UIA match.** A `scope="desktop"` `find_control` / `click_by_text` search can latch onto your own host window — the terminal or IDE running this agent often has the task text in its title bar. Before clicking, check the match's `process_name`: if it belongs to the process hosting this session rather than the target app, it is a false match — re-scope to the target window or `launch_app`/`activate_window` the real app first. `activate_window` enforces this for you and returns `self_activation_blocked` if the match is your own host.
- **Close out tasks you abandon.** If a task is blocked or you stop early, call `finish_task(task_id, cancel=true)` with the reason instead of leaving the session dangling.

## Verify Clicks with the Screenshot Cursor Marker

- Every `screenshot` draws a red crosshair and center dot at the **current cursor position** before saving the PNG.
- After a coordinate-based action that needs visual proof, use a budgeted inline `screenshot(include_image=true, task_id=...)` or inspect a small crop from the latest saved frame. Do not repeatedly load full saved PNGs after the inline budget is exhausted.
- If the marker is not on the intended target, the previous coordinates were wrong; re-measure from the new screenshot or use UIA tools instead of repeating the same click.
- Do not assume a click succeeded just because the tool returned without error. The red cursor marker is the authoritative evidence of where input actually occurred.

## Pre-Click Verification: Coordinate Three-Step Pattern

The post-click verification above confirms *where* input landed. Use this **pre-click** pattern before sending any coordinate-based click, so the click is aimed correctly in the first place:

1. `move_to(x, y, task_id=...)` to the estimated target position.
2. `screenshot(monitor=1, include_image=true, task_id=...)` and check that the red cursor marker lands on the target center (not just near it). If the task budget is exhausted, crop and inspect the latest saved frame instead of loading another full PNG.
3. Only after confirming, execute `click(x, y, task_id=...)`.

**Failure stop-loss rule**: if a click at a coordinate does not change the GUI state, allow at most one re-measurement from a fresh screenshot. Do NOT micro-adjust within 3-5 pixels of the same wrong coordinate - re-observe and re-estimate the target from scratch.

**Custom-drawn interfaces**: when UIA can only locate the window (not the specific button), prefer a `foreground` snapshot or screenshot for positioning. Do not use `click_by_uid` to click the window center as if it were the business button.

**Rows of similar adjacent controls (toolbars, icon strips)**: when the target is one of several similar controls packed along a single axis (e.g. a horizontal row of top-left icons), almost all aiming error concentrates on the axis that separates them — in a horizontal row the shared height makes `y` trivially right while `x` carries every chance of error (wrong icon *or* wrong horizontal center). Do not trust "the marker is in the row" as confirmation. Instead:

1. Identify the target by its **function**, not its position in the row, and crop **tight around the single candidate** — never estimate one icon's center from a wide crop that spans several icons.
2. Always run the `move_to` → `screenshot` pre-click check above and confirm the red marker sits on that specific icon along the discriminative axis. `click_on_screenshot` only maps your estimated pixel faithfully; a faithful map of a wrong estimate still misses.
3. If adjacent icons are low-contrast (e.g. white glyphs over a bright background), `crop_screenshot` to enlarge and disambiguate boundaries before estimating the center.

## Screenshot-Based Click Flow (Preferred for Visual Targets)

For visual GUI targets, do not estimate raw `click(x, y)` from a scaled chat preview. Instead use the screenshot-based click flow, which binds image pixels to screen coordinates via metadata:

1. Within an explicit task, call `screenshot(monitor=1, include_image=true, task_id=...)`. The response includes one budgeted inline image plus `saved_path`, `coordinate_space`, `capture_left`, `capture_top`, and `metadata_path`; do not read the same full PNG again.
2. If the target is small or unclear, call `crop_screenshot(screenshot_path, x, y, width, height, task_id=...)` to zoom in, then read only the small crop if needed. The crop preserves coordinate metadata so clicks still map back to the original screen.
3. Determine the target's image pixel coordinates `(image_x, image_y)` from the screenshot or crop.
4. `click_on_screenshot(screenshot_path, image_x, image_y, task_id=...)` - the tool reads the capture metadata, maps image pixels to screen coordinates, and runs the full safety chain (`validate_coordinate`, `inspect_point`, `check_target_window`).
5. If visual verification is necessary, use another budgeted `screenshot(monitor=1, include_image=true, task_id=...)`; otherwise verify with UIA or task evidence. After budget exhaustion, use paths and small crops.

**Why this matters**: chat clients scale screenshot previews to fit the conversation, so pixel coordinates estimated from the preview are often wrong. `click_on_screenshot` uses the saved PNG's capture metadata (sidecar `.json`) to map image pixels accurately to screen coordinates, then enforces the same primary-screen input safety boundary as raw `click(x, y)`.
