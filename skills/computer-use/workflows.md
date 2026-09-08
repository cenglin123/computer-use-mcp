# Workflows

## UIA-First Loop

For standard desktop applications that expose an enumerable UIA control tree, use this text-tree-first workflow instead of screenshot-oriented iteration. The bottleneck is agent round-trips (~97% of end-to-end time), and screenshots accumulate ~2-4 MB per frame into context, making each turn slower. UIA text snapshots are dramatically cheaper and leave no image residue in context.

### When to use
- The target application is a standard desktop app (Notepad, File Explorer, Settings, Office, Control Panel, etc.)
- UIA can enumerate the window's controls

### The loop
1. `get_ui_snapshot(scope="foreground")` — returns the UIA control tree as structured text. Read the control names and uids directly.
2. Act via `click_by_uid(uid, snapshot_id=...)` / `click_by_text(text)` / `fill_form(fields=[...])`. `snapshot_id` is the preferred short-lived handle; the full `snapshot` argument remains a legacy fallback. These target controls semantically; no pixel estimation needed.
3. Verify by calling `get_ui_snapshot(scope="foreground")` again and checking for expected control names in the new tree. Text comparison is instant and adds zero image data to context.

Screenshots enter this loop only in three scenarios:
- UIA coverage is insufficient (the tree is empty or only shows the host window)
- Visual layout or state confirmation is required (e.g. verifying a dialog appeared at the expected position)
- Task final acceptance evidence for the user

### UID lifecycle
`get_ui_snapshot` returns a short-lived `snapshot_id` and per-control identity fields. Before a `snapshot_id` click, the server re-takes the original scope, matches native handle + process id and RuntimeId, verifies name/control type/class/process, and uses the live bbox. A moved control can therefore be clicked safely; missing or changed identity, ambiguous handles, expiry, and task ownership mismatch return `stale_uid` before input. The complete `snapshot` argument remains a legacy path with the original real-time safety checks.

### Notepad example
```json
1. {"tool": "start_task", "args": {"goal": "Type in Notepad"}}
2. {"tool": "launch_app", "args": {"name": "Notepad", "task_id": "<id>"}}
3. {"tool": "get_ui_snapshot", "args": {"scope": "foreground", "task_id": "<id>"}}
4. {"tool": "click_by_uid", "args": {"uid": "<uid>", "snapshot_id": "<snapshot_id>", "task_id": "<id>"}}
5. {"tool": "type", "args": {"text": "Hello!", "task_id": "<id>"}}
6. {"tool": "get_ui_snapshot", "args": {"scope": "foreground", "task_id": "<id>"}}
7. {"tool": "finish_task", "args": {"task_id": "<id>", "summary": "Done"}}
```

Use the returned `snapshot_id` for the next click. Keep the full response only when a legacy client requires the `snapshot` argument.

### Exit condition
If `get_ui_snapshot(scope="foreground")` returns an empty tree or only the host window, the target is a custom-drawn / non-UIA surface. Fall back to the Standard Loop's visual path.

## Standard Loop

1. Establish task context with `start_task(goal=...)` when the user task may span multiple tool calls or needs auditability.
2. Observe: call `screenshot(monitor=1, include_image=true, task_id=...)` and reason from the returned image; **do not read `saved_path` again**. Inline images are compressed views. Use `inline_image_width/height`, `inline_source_width/height`, and `inline_scale_x/y` (source pixels / inline pixels) to map an inline pixel centre to the saved PNG, then add the sidecar `capture_left/top` for screen coordinates. If the target app is backgrounded or minimized, use `activate_window(name=..., task_id=...)`, then spend another inline frame only if visual confirmation is needed. If the image clearly shows the target app, proceed directly to visual positioning. When it is blurry, partial, or ambiguous, prefer a small crop or `get_ui_snapshot(scope="foreground")` / `find_control`; do not load another full saved PNG by default.
3. Prefer the UIA-First Loop (see above) when the target exposes a UIA tree. If UIA cannot see the target (common for games and custom-drawn UIs), use the screenshot-based click flow below.
4. Fall back to coordinates only after visually confirming the screenshot and monitor bounds.
5. Execute short sequences with `batch` to reduce round trips; keep `final_screenshot=false` unless final visual evidence is needed. For a final inline image, set both `final_screenshot=true` and `final_screenshot_include_image=true`; this consumes one inline budget slot. A batch nested inside `run_task_plan` remains JSON-only even when that flag is present.
6. Verify after action with a second budgeted inline screenshot only when visual proof is necessary; otherwise use a UI snapshot, control query, small crop, or task review.
7. Finish auditable tasks with `review_task_session(task_id, summary_only=true)` and `finish_task(task_id, summary=...)`.

After `start_task`, every subsequent executable computer-use tool call must include the returned `task_id`. If an explicit task is active, tools without `task_id` are rejected with `missing_task_id`.

When memory retrieval is enabled, inspect `relevant_memories` and `memory_warnings` returned by `start_task` before acting. Apply a memory only when its preconditions still hold; it never overrides the current screen or safety checks.

For an interrupted task, call `finish_task` with an honest `termination_reason` and `evidence_completeness`. Use `termination_reason=dead_loop` only when the repeated loop is established by trace evidence; otherwise include only genuinely closed segments containing `trial`, `result`, `verification`, and `conclusion`. Raw interruption data, ordinary one-off failures, and standalone calls are intentionally not curated.

## Fast Path After Validation

Once a workflow has been successfully validated on a stable desktop layout, do not repeat the full exploratory loop on every run. Use this faster pattern:

1. Take one orientation screenshot.
2. If known preconditions are still true, run deterministic actions in `batch`.
3. Use event waits (`wait_for_window`, `wait_for_control`) instead of fixed `sleep` where possible.
4. Take one final screenshot, crop, or UI snapshot for verification (see UIA-First Loop).
5. Fall back to the standard loop only if a wait times out, a final screenshot does not match expected state, or coordinates no longer hit the target.

For validated desktop workflows, see `docs/recipes/*.md` (local files — not in GitHub repo; created by the user during setup).
