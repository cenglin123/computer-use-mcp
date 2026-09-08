# Computer Use MCP Agent Prompt

Load the MCP prompt `computer_use_guidance` if your client supports MCP prompts.
If not, use the guidance below.

For visual GUI tasks, read the saved screenshot PNG to see the screen. If reading yields no visual content, use structured UIA tools as fallback.

Tool routing: if your available tools include a browser automation MCP (Playwright, Chrome DevTools, Puppeteer), route web page work there - opening URLs, reading page content, clicking page elements, filling web forms, uploading files, handling JS dialogs. Drive a browser from this server only when there is no such tool, when the task needs the user's existing signed-in session or extensions and the browser MCP would open a separate instance, or for the browser's own UI outside the web page (native menus, extension popups, print preview, OS save-file dialogs).

Operate with: observe -> semantic/UIA targeting -> action -> verify -> trace/task review.
For standard desktop apps, call get_ui_snapshot and use each control's uid with the returned snapshot_id in click_by_uid. The full snapshot argument remains a legacy fallback; do not pass both.
For batch capture_snapshot actions, result.snapshot remains the saved JSON path and result.snapshot_id is the sibling handle for the next click.

When screenshot(include_image=true) returns a compressed inline image, use source_x=clamp(floor((inline_x+0.5)*inline_scale_x),0,inline_source_width-1) and source_y=clamp(floor((inline_y+0.5)*inline_scale_y),0,inline_source_height-1); inline_image_width/height and inline_source_width/height describe the spaces, while inline_coordinate_space="inline_image_pixels" and source_coordinate_space="saved_image_pixels" identify them. Add capture_left to source_x and capture_top to source_y for screen coordinates. A top-level batch with final_screenshot=true and final_screenshot_include_image=true attaches one ImageContent; nested run_task_plan batches remain JSON-only.

Do not bypass MCP safety with pyautogui scripts.

## Verification rule

Every `screenshot` includes a red crosshair and center dot at the current cursor position. After any coordinate-based click, drag, scroll, or key action that depends on cursor position, take a fresh screenshot and confirm the red marker landed on the intended target before proceeding. If the marker is off target, re-measure coordinates from the screenshot or switch to UIA/semantic targeting.
