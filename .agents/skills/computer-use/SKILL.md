---
name: computer-use
description: Use when an agent needs to control a Windows GUI through Computer Use MCP with screenshots, UI Automation, mouse, keyboard, batch actions, task sessions, or trace review. For web page tasks prefer a browser automation MCP (Playwright, Chrome DevTools, Puppeteer) when your tools include one; use computer-use for a browser only when there is none, when the task needs the user's signed-in session and the browser MCP would open a separate instance, or for the browser's own UI outside the page. For visual tasks, start an explicit task and request only the few budgeted inline screenshots needed for reasoning.
---

# Computer Use MCP

Use this skill to operate Windows desktop applications through the `computer-use` MCP server safely and efficiently.

If the MCP client supports prompts, also load `computer_use_guidance`; it is the protocol-level guidance entrypoint for clients that do not support Skills.

## Tool Routing

Decide this before opening or driving a browser — it is the one choice you cannot fix later by looking harder at a screenshot.

**Route web page work to a browser automation MCP** (Playwright, Chrome DevTools, Puppeteer, BrowserTools) whenever your available tools include one: opening URLs, reading page content, clicking page elements, filling web forms, uploading files, handling JS dialogs. Those tools act on the DOM, so they are faster and more reliable than screenshot-driven mouse input. File inputs and JS `alert`/`confirm`/`prompt` have first-class APIs there — do not fall back to screenshots just because they look like native dialogs.

**Drive a browser from computer-use only when one of these holds:**

1. No browser automation MCP is available.
2. The task needs the user's existing signed-in session or installed extensions, **and** the available browser MCP would open a separate browser instance. Both halves matter: if your browser MCP attaches to the browser the user is already running, it has the session too, and you should still use it. Playwright-style servers usually launch a fresh profile (no cookies, no extensions); CDP-style servers can attach to a running browser, but many also launch their own by default — check the server's own description rather than assuming. When the task depends on being logged in, prefer an attaching server and fall back here only if none is available.
3. The target is the browser's own UI outside the web page: native menus, extension popups, print preview, profile switching, or the operating system's save-file dialog on download.

Switching over mid-task is still worth it. If you already opened a browser through `launch_app` and then notice a browser MCP is available, switch instead of continuing a screenshot loop.

## How to See the Screen

For a visual task, first call `start_task`, then call `screenshot(include_image=true, task_id=...)`. This returns a compressed image for immediate reasoning while preserving the full-resolution PNG and coordinate metadata at `saved_path`. Do not read the same PNG again. After orientation, prefer UIA or small `crop_screenshot` outputs; when the inline budget is exhausted, continue from saved paths and crops rather than repeatedly loading full frames.

If reading the screenshot file yields no visual content, fall back to structured tools: `get_ui_snapshot`, `find_control`, `click_by_text`. Do not give up on a visual task just because UIA cannot see the target — most game and custom-drawn UIs are invisible to UIA but clearly visible in screenshots.

## Capability Boundary

- Treat mouse and keyboard tools as real user input. They affect the active Windows desktop.
- Do not bypass the MCP tools with ad-hoc `pyautogui` scripts or direct calls into private implementation modules.
- Do not use shell/PowerShell or Win32 calls to probe or change desktop state. To check whether an app is running or in the foreground use `find_control` / `get_ui_snapshot(scope="foreground")` / `wait_for_window`; to foreground it use `activate_window`. Reaching for `Get-Process`, `SetForegroundWindow`, or `Add-Type` means the right MCP tool was not used.
- The inline screenshot or a deliberately selected saved crop is the vision step. This project has no OCR and needs none — do not install or call OCR (pytesseract, easyocr, etc.) and do not request a different model to "read the image" before using the available image result.
- Browser tasks route to a browser automation MCP when one is available; see [Tool Routing](#tool-routing) above for the full rule.

## Reference Index

Details are split into topic files. Read only the ones relevant to your current task:

| Topic | File | When to read |
|-------|------|-------------|
| Tool quick reference | [tool-reference.md](tool-reference.md) | Need to look up tool names, params, or categories |
| Minimal examples | [examples.md](examples.md) | First time using visual click flow, crop, or batch |
| Workflows (UIA / Standard / Fast Path) | [workflows.md](workflows.md) | Choosing a loop or need the UIA-first pattern |
| Safety & click verification | [safety.md](safety.md) | Before coordinate clicks, or after a safety block |
| Context budget & performance | [context-budget.md](context-budget.md) | Long sessions, context growing, or performance issues |
| Failure handling & reports | [failure-and-reports.md](failure-and-reports.md) | Errors, whitelists, blocked windows, or retrospective reports |
