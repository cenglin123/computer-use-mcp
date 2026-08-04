# Context Budget & Efficient Tool Use

## Efficient Tool Use

- Use `launch_app` before desktop-icon clicking when the application can be found by shell shortcut.
- Use `get_ui_snapshot(scope="foreground")` for interactable controls in the active window; use `scope="desktop"` only when necessary.
- Use `capture_snapshot` inside `batch` for steps that need later audit evidence.
- Use `run_task_plan` for structured multi-step plans; use `batch` for compact mechanical sequences.
- Preserve `requested_tool` and `tool` distinctions in reports when a prefixed tool name was normalized.

## Context Budget

Large screenshots, UIA JSON, and base64 image data accumulate in context and degrade response latency for context-sensitive models. Follow these rules to keep context lean:

- **Do not use** `get_ui_snapshot(scope="desktop", include_screenshot=true)`. It is blocked because it can create huge tool output. Use `scope="foreground"` instead, or `scope="desktop"` without `include_screenshot`. If a desktop snapshot still exceeds the inline budget, the server returns `snapshot_output_too_large`; switch to `find_control` with narrow criteria.
- **Never call the CLI** `python -m computer_use screenshot` for visual understanding. It outputs base64 PNG to stdout, which enters tool output and context as raw image data.
- **Use the MCP** `screenshot` **tool** instead; by default it returns only `saved_path`. On clients that render image tool results, prefer the tracked `screenshot(include_image=true, task_id=...)` path for the few frames that need visual reasoning, then use path-only screenshots and crops.
- **`include_image=true` has a hard task budget**: the server emits at most three compressed `ImageContent` blocks per explicit task by default. It always preserves the full-resolution `saved_path`. When the response says `inline_image_skipped=context_budget_exhausted`, continue with paths, crops, and structured queries. To regain inline images, both start a new host conversation and create a new explicit task; neither action alone solves both retained host history and persisted task budget.
- **Know the boundary**: the MCP cannot delete images already present in host conversation history and cannot meter host-side `view_image` / `ReadMediaFile` calls. Do not separately read a screenshot that was already returned inline. If an older frame becomes necessary, use its recorded path and prefer a crop over the full image.
- **Default** `get_ui_snapshot(scope="foreground", include_screenshot=false)`. Use `scope="desktop"` only when cross-window positioning is needed - desktop JSON can reach hundreds of KB.
- **Do not read complete tool-output JSON**; use precise filtering or small summaries.
- **Long-context budget rule**: when a single tool response takes more than 60 seconds, or when consecutive tool outputs are cumulatively large (multiple PNG reads, truncated desktop JSON), stop visual iteration, summarize current state, and start a new session or ask the user to confirm continuing.

### Long-Session Performance Discipline

Each full-screen screenshot (whether read via the file tool or returned with `include_image=true`) is ~2-4 MB of image data that **stays in the conversation for the rest of the session**. Per-turn latency scales with the accumulated image payload, so a long task gets progressively slower. Keep the running total small:

- **Crop after orienting.** Take at most one full-screen screenshot to locate the target; for every subsequent observation use `crop_screenshot` (or screenshot then crop) and reason about the small region. A 300x120 crop is a tiny fraction of a 1920x1080 frame in context — this is the single biggest lever you control.
- **Crop annotated source on disambiguation.** When a cropped image is ambiguous or appears empty, re-read the `annotated_source_path` to confirm the crop region was correct before trying alternative coordinates. This is far cheaper than re-screenshotting the whole screen.
- **One observation per state change.** Do not re-screenshot when nothing changed. Verify with the cursor marker on a crop, not a fresh full frame, when possible.
- **One task per session.** Old screenshots from a finished task keep costing tokens on every later turn. Start a fresh session for a new task instead of piling tasks into one long conversation.
- **Keep turns flowing.** Prompt caching expires after a few minutes idle; a long pause forces the next turn to reprocess the whole accumulated context (including every retained image) as fresh, expensive input. The slow turns in a long session are usually these cache misses, not any single tool call.
- **`include_image` only when needed now.** Do not inline a full frame when a crop suffices, and never both inline and separately read the same screenshot.
