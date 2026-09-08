# Computer-use MCP 治理闭环：执行计划（2026-09-09）

## 目标

依据近期 Codex 使用审计，将已经复现且会影响 GUI 操作可靠性的边界问题修复并纳入自动验收。范围限定为 UIA 可用性判断、异步簿记完整性、MCP 错误契约，以及与这些行为直接相关的测试和文档；不改变输入安全边界，不执行真实桌面输入。

## 已确认问题

1. `wait_for_control` 通过 `_is_control_available` 判断 UIA 控件时，把 `Exists` 等方法或不匹配的属性当作布尔值，可能把不存在、禁用或离屏控件判为可用。
2. `Bookkeeper.flush` 超时会直接 drain 并丢弃尚未处理的记录，造成 trace/task 证据缺口，调用方也无法区分完整与不完整。
3. MCP `call_tool` 将含 `error` 字段的结果作为普通 `TextContent` 返回，未设置协议层 `isError`，宿主需要自行解析 JSON。
4. MCP async handler 直接执行同步 GUI 代码，UIA/等待/批量动作会占满事件循环，取消通知无法及时到达；原语不可被操作系统安全地强行中断，因此取消必须定义为“当前原子操作完成后，在下一步骤边界停止”。
5. UIA 后代遍历没有单次节点数和截止时间预算，`wait_for_control` 的 timeout 不能限制一次卡住的 COM 遍历。
6. 同步 handler 虽然阻塞事件循环，却天然把真实 GUI 输入串行化；直接为每请求创建线程会引入并发鼠标/键盘操作和前台窗口竞态。

## 实施范围

- `computer_use/ui_automation.py`：兼容真实 UIA 方法和现有测试 double，正确读取 Exists、IsEnabled/Enabled、IsOffscreen/Visible；读取异常按不可用处理。
- `computer_use/bookkeep.py`：flush 超时不丢弃队列；提供可观测的 flush 状态/失败计数，保持已有提交顺序和关闭语义。
- `computer_use/mcp_server.py`：统一将结构化错误映射为 `CallToolResult(isError=True)`，成功结果契约保持不变；截图 ImageContent 仍按现有专用路径返回。
- `computer_use/mcp_server.py` / `computer_use/runner.py`：把同步执行移出 asyncio 事件循环，但通过共享 GUI 串行执行器保持所有真实 GUI 调用（观察、安全检查、输入和 batch）单通道；等待执行器期间可取消，已开始的原子操作不可中断。区分传输层取消（handler 被取消，完成/失败证据仍需 flush）与 batch/任务计划在线程中观察取消事件后返回的 `cancelled` 结果；后者不得开始新的输入步骤。
- `computer_use/ui_automation.py`：为一次遍历增加节点数/截止时间预算，并把剩余预算传给 `Exists`/UIA 调用（或使用零搜索时间），返回可区分的截断/超时状态；`wait_for_control` 校验非负 timeout/poll_interval。
- 测试：覆盖真实 UIA 属性形状、flush 超时保留、协议错误标志与截图成功/失败分支；覆盖取消边界和遍历预算。
- 文档：更新 `docs/api.md` 与 CHANGELOG；若接口语义发生变化，同步相关 schema/说明。

## 验收标准

- `pytest tests/test_ui_automation.py tests/test_bookkeep.py tests/test_mcp_server.py tests/test_runner.py -v` 全部通过。
- `pytest tests/ -v --basetemp <workspace writable temp>` 全部通过；不收集真实桌面 manual 测试。
- 协议测试断言：结构化错误返回 `isError=True` 且保留原 JSON；成功 screenshot/batch 的 ImageContent 数量与文本元数据不变。
- `python scripts/agent_links.py check` 通过，`git diff --check` 通过，且工作区无生成物或临时文件。
- 不改变坐标、敏感窗口、fail-safe 和任务归属安全链。

## 风险与边界

- flush 超时若继续保留队列，读取方必须能看见未完成状态；不得用静默丢弃伪造“已完成”证据。
- MCP 错误标志仅对工具层结构化错误生效，不能把业务结果中名为 `error` 的正常字段误判为失败；错误分类沿用现有 `error_kind`/错误枚举。
- 取消只能在步骤边界生效，不能声称能中断已经进入 pyautogui/UIA/COM 的单个调用；取消后不得开始新的输入步骤。
- 遍历预算触发时必须返回不完整证据状态，不能把截断树报告成完整树。
- 移出 asyncio 事件循环不得削弱 GUI 全局串行性；观察与输入必须在同一执行通道中保持顺序，避免安全检查后前台窗口被并发请求切换。
- 传输层取消不保证再发送结果，但必须保证后台执行收尾并留下可见的 trace/task 状态；协作取消结果必须明确 `cancelled=true`、停止索引和已执行数量。
- 真实桌面 smoke 仅保留显式 manual 命令，本轮不触碰用户鼠标键盘。

## 收敛后设计审查处置

- 采纳：簿记 shutdown 生命周期、取消与 dispatch 的边界、取消结果持久化，以及 runner 首次 flush 失败被后续 flush 掩盖的问题；均已落地并通过回归测试。
- 延后：单个 UIA/COM 调用的硬 watchdog/隔离执行，以及 `wait_for_window` 与嵌套错误分类的统一契约；这两项需要单独的跨工具架构设计，不纳入本轮变更。
