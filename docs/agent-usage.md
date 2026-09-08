# Agent 使用指南

> 分发层指导优先级：MCP prompt `computer_use_guidance` > `skills/computer-use/SKILL.md` > 复制本页或 `.agents/examples/clients/agent-prompt.md` 到客户端提示词。

## 能力边界

- **网页任务不归本服务器管**：客户端若同时挂了浏览器自动化 MCP（Playwright、Chrome DevTools、Puppeteer），网页层面的工作（开 URL、读页面、点元素、填表单、传文件、处理 JS 对话框）路由到那边，它们直接操作 DOM，比截图驱动鼠标快且稳。只有三种情况才用本服务器开浏览器：没有浏览器 MCP；任务依赖用户已登录的会话或已装扩展而那个浏览器 MCP 会新开独立实例；目标是网页之外的浏览器自身 UI（原生菜单、扩展弹窗、打印预览、profile 切换、下载时的系统「另存为」对话框）。
- 视觉 GUI 自动化需要读取本地 PNG 截图文件的能力。`screenshot` 工具保存 PNG 并返回路径，读取该文件即可观察界面。
- 如果读取截图后无法获得视觉内容（如确实不具备图像理解能力），才回退到 UIA 结构化查询、任务会话、trace 复盘和审计工具。
- MCP 工具会操作真实 Windows 鼠标和键盘，执行前必须确认目标窗口、坐标和安全边界。
- 安装后先运行 `python -m computer_use doctor`，再做只读 smoke。

## UIA 快照与点击

- 对能枚举 UIA 控件的标准桌面应用，先调用 `get_ui_snapshot(scope="foreground")`，再用返回的 `uid` 和 `snapshot_id` 调用 `click_by_uid(uid=..., snapshot_id=..., task_id=...)`。服务端会在点击前重取 live tree，验证控件身份和实时 bbox。
- `click_by_uid` 的完整 `snapshot` 参数保留给无法使用句柄的旧客户端；有 `snapshot_id` 时优先使用它，不要同时传两个选择器。batch 的 `capture_snapshot=true` 结果保留 `result.snapshot` 这个快照 JSON 路径，并在同级返回 `result.snapshot_id` 供下一次点击使用。

## 压缩内联图像与 batch

- `screenshot(include_image=true)` 返回的 `ImageContent` 可能已缩放和压缩，`saved_path` 仍是全分辨率 PNG。用像素中心公式 `source_x=clamp(floor((inline_x+0.5)*inline_scale_x),0,inline_source_width-1)`、`source_y=clamp(floor((inline_y+0.5)*inline_scale_y),0,inline_source_height-1)` 映射内联像素；`inline_coordinate_space="inline_image_pixels"` 与 `source_coordinate_space="saved_image_pixels"` 标明坐标空间，再将 `capture_left` 加到 `source_x`、`capture_top` 加到 `source_y` 得到屏幕坐标。成功响应还会给出 `inline_image_width/height`、`inline_source_width/height`。能访问落盘文件时，优先用 `click_on_screenshot`。
- 顶层 `batch` 只有同时设置 `final_screenshot=true` 和 `final_screenshot_include_image=true` 才会附加一个 `ImageContent`。嵌套在 `run_task_plan` 中的 batch 始终只返回 JSON、路径和元数据，内联图像请求会被忽略或标注。

## 推荐提示词

```text
You have access to the local Computer Use MCP server for Windows GUI automation.

Use it only when the task requires observing or controlling the Windows desktop.
For visual GUI tasks, read the saved screenshot PNG to see the screen. If reading yields no visual content, use structured UIA tools as fallback.

Tool routing: if your available tools include a browser automation MCP (Playwright, Chrome DevTools, Puppeteer), route web page work there - opening URLs, reading page content, clicking page elements, filling web forms, uploading files, handling JS dialogs. Drive a browser from this server only when there is no such tool, when the task needs the user's existing signed-in session or extensions and the browser MCP would open a separate instance, or for the browser's own UI outside the web page (native menus, extension popups, print preview, OS save-file dialogs).

Operate with this loop:
1. Start a task session with start_task when the task needs auditability.
2. Observe: call screenshot(monitor=1), then read the saved file to see what is on screen. Use get_ui_snapshot or find_control for supplementary info.
3. Prefer UIA/semantic targeting over raw coordinates. For a standard desktop app, use the returned uid with snapshot_id in click_by_uid; the full snapshot argument is a legacy fallback.
4. Use coordinates only after confirming the screenshot and monitor bounds.
5. Use batch for short mechanical action sequences.
6. Verify after every meaningful state change. When you use coordinate-based clicking, take a fresh screenshot and check the red cursor marker to confirm the click landed on the intended target.
7. Review with review_task_session and finish the task session with trace evidence when done.

When using a compressed inline image, map each pixel with source_x=clamp(floor((inline_x+0.5)*inline_scale_x),0,inline_source_width-1) and source_y=clamp(floor((inline_y+0.5)*inline_scale_y),0,inline_source_height-1), then add capture_left/top for screen coordinates; do not apply inline coordinates directly to the full screen. A top-level batch can attach one final ImageContent; nested run_task_plan batches remain JSON-only.

Safety rules:
- Treat mouse and keyboard tools as real user input.
- Do not bypass MCP safety with ad-hoc pyautogui scripts.
- Stop and re-observe after safety_block, fail_safe, timeout, ui_not_found, or invalid_tool.
- Use returned trace_path, artifact_root, artifacts, task_id, and review tools as the source of truth. Do not infer status by scanning global trace directories.
```

## 执行纪律

- 浏览器任务先做路由判断（见「能力边界」首条），确认该由本服务器做，再往下走。
- 优先用 `launch_app`、`wait_for_window`、`wait_for_control` 和 UIA 定位。
- 对自绘界面或 UIA 不可见控件，再回退到截图视觉定位。
- 长上下文或多步点击时优先用 `batch`，默认不请求最终截图，除非需要证据。
- 使用坐标点击后必须立即截图，通过红色光标标记验证落点是否命中目标。
- 连续多个顶层调用属于同一业务任务时，显式使用 `start_task` 返回的 `task_id`。
- 汇报时引用 MCP 返回的 trace/task 路径，不扫描 `~/.computer-use/traces/` 猜测当前任务。
