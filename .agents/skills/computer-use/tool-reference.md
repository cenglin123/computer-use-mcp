# Tool Quick Reference

| Category | Tool | Key params | Purpose |
|----------|------|-----------|---------|
| **Observe** | `screenshot` | `monitor=1`, `include_image?`, `task_id?` | Save full PNG; use budgeted inline image for the few frames needed now |
| | `get_ui_snapshot` | `scope=foreground`, `include_screenshot=false` | UIA tree of controls (avoid `desktop`+`screenshot`) |
| | `get_monitors` | — | Physical bounds of all displays |
| | `find_control` | `name`, `scope`, `control_type?` | Locate a UI element, return center coords |
| | `inspect_point` | `x`, `y` | What control is under this screen coordinate? |
| **Click (visual)** | `click_on_screenshot` | `screenshot_path`, `image_x`, `image_y` | Map image pixels → screen coords, full safety chain |
| | `crop_screenshot` | `screenshot_path`, `x`, `y`, `width`, `height`, `annotate?`, `annotate_style?` | Zoom into small target, preserves coordinate mapping. Returns `annotated_source_path` (canonical annotated image with cursor crosshair + crop brackets) and `annotation_layers` (structured `cursor` and `crop_region` objects). |
| **Click (raw)** | `click` | `x`, `y`, `button?`, `double_click?` | Primary-screen physical coordinates only |
| | `move_to` | `x`, `y` | Move cursor without clicking |
| | `click_by_uid` | `uid`, `snapshot_id` (preferred) or legacy `snapshot` | Click a snapshot-identified control with live identity and bbox validation |
| | `click_by_text` | `text` | Find and click by displayed text |
| **Input** | `type` | `text` | Type text at current cursor |
| | `key_combo` | `keys=["ctrl","c"]` | Press key combination |
| | `press_key` | `key` | Single key press |
| | `scroll` | `amount` or `direction`+`clicks` | Mouse wheel scroll |
| | `drag` | `start_x`, `start_y`, `end_x`, `end_y` | Drag operation |
| **Composite** | `open_menu` | `path=["菜单","项"]` | Click through menu items by name |
| | `fill_form` | `fields=[{name,value}]` | Batch fill input fields |
| | `scroll_until` | `target_text`, `direction` | Scroll until text appears in UIA |
| **Batch** | `batch` | `actions=[{tool,args}]`, `stop_on_error?`, `final_screenshot_include_image?` | Execute multiple tools; optionally attach one final ImageContent |
| | `run_task_plan` | `steps=[{tool,args}]`, `goal?` | Structured multi-step plan with report; nested batch ImageContent is ignored |
| **Task** | `start_task` | `goal` | Begin auditable task, returns `task_id` |
| | `finish_task` | `task_id`, `summary?`, `cancel?`, structured evidence? | End task and optionally freeze retrospective evidence |
| | `review_task` | `trace_id`, `detail?` | Trace summary (+ step detail if `detail=true`) |
| | `review_task_session` | `task_id`, `detail?`, `summary_only?` | Aggregate task review; use `summary_only=true` first for long tasks |
| | `save_review` | `report_markdown`, `outcome?`, `task_id?` | Persist a standardized retrospective report to `~/.computer-use/reviews/` |
| **Wait** | `wait_for_window` | `name` | Wait for window to appear/disappear |
| | `wait_for_control` | `name` | Wait for control to exist/enable/vanish |
| | `sleep` | `duration` (max 60s) | Fixed pause (prefer event-driven waits) |
| **Launch** | `launch_app` | `name` | Start app by Start Menu / Desktop shortcut |
| | `activate_window` | `name` | Bring an existing/backgrounded/minimized window to the foreground |
| **Security** | `add_command_whitelist` | `command`, `level=once\|session\|permanent` | Grant runtime permission for a command blocked by whitelist |
| | `add_window_exception` | `class_name?`, `process_name?`, `level=once\|session` | Grant runtime exception for a blocked sensitive window/process |

> All executable tools accept optional `task_id`. After `start_task`, omitting `task_id` while an explicit task is active returns `missing_task_id`.
