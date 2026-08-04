---
name: computer-use
description: Use when an agent needs to control a Windows GUI through Computer Use MCP with screenshots, UI Automation, mouse, keyboard, batch actions, task sessions, or trace review. For visual tasks, start an explicit task and request only the few budgeted inline screenshots needed for reasoning.
---

# Computer Use MCP

Use this skill to operate Windows desktop applications through the `computer-use` MCP server safely and efficiently.

If the MCP client supports prompts, also load `computer_use_guidance`; it is the protocol-level guidance entrypoint for clients that do not support Skills.

## How to See the Screen

For a visual task, first call `start_task`, then call `screenshot(include_image=true, task_id=...)`. This returns a compressed image for immediate reasoning while preserving the full-resolution PNG and coordinate metadata at `saved_path`. Do not read the same PNG again. After orientation, prefer UIA or small `crop_screenshot` outputs; when the inline budget is exhausted, continue from saved paths and crops rather than repeatedly loading full frames.

If reading the screenshot file yields no visual content, fall back to structured tools: `get_ui_snapshot`, `find_control`, `click_by_text`. Do not give up on a visual task just because UIA cannot see the target — most game and custom-drawn UIs are invisible to UIA but clearly visible in screenshots.

## Capability Boundary

- Treat mouse and keyboard tools as real user input. They affect the active Windows desktop.
- Do not bypass the MCP tools with ad-hoc `pyautogui` scripts or direct calls into private implementation modules.
- Do not use shell/PowerShell or Win32 calls to probe or change desktop state. To check whether an app is running or in the foreground use `find_control` / `get_ui_snapshot(scope="foreground")` / `wait_for_window`; to foreground it use `activate_window`. Reaching for `Get-Process`, `SetForegroundWindow`, or `Add-Type` means the right MCP tool was not used.
- The inline screenshot or a deliberately selected saved crop is the vision step. This project has no OCR and needs none — do not install or call OCR (pytesseract, easyocr, etc.) and do not request a different model to "read the image" before using the available image result.
- **Browser operations**: If the host has other browser-specific MCP tools (e.g. Playwright, Chrome DevTools, Puppeteer, BrowserTools), prefer those for browser automation over computer-use's mouse/keyboard/screenshot tools. Browser MCPs provide direct DOM access, faster navigation, and reliable element selection. Use computer-use for browser tasks only as a fallback when no browser MCP is available or when the task requires interacting with the browser's native UI (menus, extensions, devtools panels) that DOM-level tools cannot reach.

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
