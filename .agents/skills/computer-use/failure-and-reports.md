# Failure Handling & Reports

## Failure Handling

- If the cursor is at `(0, 0)` or fail-safe triggers, move only after confirming the remote-control state and current screenshot.
- If UIA cannot see a custom-drawn control, use screenshot-based visual positioning and `inspect_point` before clicking.
- **A `get_ui_snapshot(scope="foreground")` that returns your own host terminal/IDE is a self-reference signal, not a contradiction.** Games, cloud games, accessibility-less Electron apps, console UIs, and custom-drawn installers expose no UIA controls and often no standard window title, so UIA reports the foreground as your host window (whose title may even contain the task text). This is the same "false match" pattern as the desktop-scope `find_control` self-match in Safety Rules, via a different entry point. **Precondition: this only applies once the screenshot already clearly shows the target app** (i.e. the target is confirmed in front per Standard Loop step 2); if the screenshot does *not* show the target, a host-window foreground means the target genuinely is not in front — `activate_window` it. When the precondition holds: do not treat it as a puzzle to solve, do not retry `wait_for_window` with different app-name guesses (seeing the target on screen already proves the issue is not title matching), and proceed straight to screenshot visual positioning + `click_on_screenshot`, which does not depend on what UIA thinks is foreground.
- If multiple controls match, inspect candidates or ask for a disambiguating observation rather than guessing.
- If a step fails inside `batch` or `run_task_plan`, use the returned `failed_index`, `error_kind`, `trace_path`, and `artifacts` as the source of truth.
- Use `retry_step` only when the current UI state still matches the failed step's assumptions.
- **`command_not_whitelisted`**: do not repeat the blocked command. Ask the user for permission, then call `add_command_whitelist(command, level=...)` and retry. Level: `once` (one successful use), `session` (until server restart), or `permanent` (write to config.yaml). Prefer `once` or `session`; use `permanent` only when the user explicitly requests it.
- **`sensitive_window_blocked`**: do not probe the blocked window. Ask the user whether to grant an exception via `add_window_exception(class_name=..., process_name=..., level=once|session)`, then retry.
- **Hardcoded blocks** (keepass, certmgr, 1password, lastpass, mmc) are **never** bypassable — `add_window_exception` cannot override them. Inform the user and stop.
- **`task_closed` / `missing_task_id`**: the active task session was closed or requires an explicit `task_id`. Call `start_task(goal=...)` to begin a new session, then pass the returned `task_id` to subsequent calls.

## Retrospective Reports

When the user asks to summarize or review the execution (e.g. "复盘", "总结一下复盘报告", "复盘一下执行经过", "write a retrospective"), produce a standardized report and persist it with `save_review` so it can be collected for maintainer feedback. Steps:

1. **Gather** from this session what actually happened. If the session has a `task_id`, call `review_task_session(task_id, summary_only=true)` first. Only call `review_task(trace_id, detail=true)` for a small number of decisive traces identified by the summary; never expand every trace by default.
2. **Compose** `report_markdown` using this template (required sections always; optional sections write `N/A` when not applicable):
   - **Required**: Task goal · Timeline (key steps and tool calls — the decisive ones, not every call) · Outcome (`succeeded` / `partial` / `failed`) · Failures & symptoms (include `error_kind`; required when outcome is `partial`/`failed`) · Evidence paths.
   - **Optional**: What worked · Root-cause hypothesis · Suggestions · Client + model (pass as args if known; if unsure pass nothing and the tool records `unknown`) · Notes.
3. **Persist**: call `save_review(report_markdown=..., outcome=<succeeded|partial|failed|unknown>, task_id=<if any>, client=<if known>, model=<if known>)`.
4. **Report back** the returned `review_path` to the user, and note the file contains environment info (username/paths) so they should preview before sharing it as feedback.

`save_review` wraps your body with metadata + a doctor environment snapshot (and trace/task evidence when `task_id` is given), so do not paste raw environment dumps into `report_markdown`. Re-running with the same `task_id` overwrites the prior file.

## Reporting

- Report what was done, the final observed state, and the trace/task evidence path when available.
- Mention any limitations that affected reliability, such as inability to read screenshots, remote-control interference, mixed DPI, inaccessible UIA controls, or blocked target windows.
- Do not include screenshot base64 in your text responses; reference saved local paths returned by the MCP tools. (The `screenshot include_image=true` exception delivers base64 only inside a dedicated `ImageContent` tool-result block, not in text.)
