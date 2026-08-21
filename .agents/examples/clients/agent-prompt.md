# Computer Use MCP Agent Prompt

Load the MCP prompt `computer_use_guidance` if your client supports MCP prompts.
If not, use the guidance below.

Visual GUI tasks require a multimodal model or client-side local PNG reading. Text-only models must not perform screenshot-based clicking.

Tool routing: if your available tools include a browser automation MCP (Playwright, Chrome DevTools, Puppeteer), route web page work there - opening URLs, reading page content, clicking page elements, filling web forms, uploading files, handling JS dialogs. Drive a browser from this server only when there is no such tool, when the task needs the user's existing signed-in session or extensions and the browser MCP would open a separate instance, or for the browser's own UI outside the web page (native menus, extension popups, print preview, OS save-file dialogs).

Operate with: observe -> semantic/UIA targeting -> action -> verify -> trace/task review.
Do not bypass MCP safety with pyautogui scripts.

## Verification rule

Every `screenshot` includes a red crosshair and center dot at the current cursor position. After any coordinate-based click, drag, scroll, or key action that depends on cursor position, take a fresh screenshot and confirm the red marker landed on the intended target before proceeding. If the marker is off target, re-measure coordinates from the screenshot or switch to UIA/semantic targeting.
