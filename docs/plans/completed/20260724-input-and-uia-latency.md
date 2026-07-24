# 第一梯队性能优化：输入延迟下调 + UIA 枚举提速与容错

> 状态：completed（2026-07-24 全部验收通过）
> 来源：2026-07-24 性能瓶颈分析（1159 个 trace 实测 + 微基准）。结论已沉淀于 `.agents/memory/MEMORY.md` 第 23 条与 `docs/pitfalls.md`「UIA 全桌面枚举被无响应应用挂起或崩溃」。
> 审计：ocsr 对抗评审（deepseek-v4-pro，fresh reviewer）verdict=需重新设计，4 高 6 中 5 低，已全部采纳修正；报告存 `.converge/tmp/perf-plan-review/reviewer-r1-report.md`。

## 背景与问题清单

端到端墙钟的大头（~97%）是 agent 回合制，不在本计划范围。本计划只做**服务器内部第一梯队**优化，目标是把"纯工具时间"压缩 50%+，并消除一个稳定性炸弹：

| # | 问题 | 实测证据 | 根因（代码位置） |
|---|------|---------|-----------------|
| P1 | UIA 全桌面枚举慢且脆弱：`activate_window` 中位 5.2s；`find_control` p90 4.2s；`wait_for_window` 每 0.2s 轮询一次全桌面 FindAll；基准实测 `get_top_level_windows_in_rect` 被无响应应用挂起 60.5s，`_find_window_by_name` 抛 COMError 整体失败 | trace `duration_ms`；2026-07-24 微基准 | `computer_use/ui_automation.py`：`_find_window_by_name`（:254）、`wait_for_window`（:402）、`_collect_descendants`（:94）；窗口标题匹配不需要 UIA 树 |
| P2 | 输入动作人为延迟：`click` 中位 368ms、`move_to` 511ms；每次点击固定 ~0.4–0.5s | trace；`pyautogui.PAUSE` 实测 0.1（未覆盖） | `computer_use/core.py:30` `DEFAULT_MOVE_DURATION=0.2`；pyautogui 默认 PAUSE=0.1 且被 click 内部多次调用放大；`type_text` interval=0.01（core.py:469） |
| P3 | `screenshot` 中位 882ms，但原始抓取+PIL+PNG 编码仅 ~50ms | trace；本机微基准（mss 21.6ms / PIL 2ms / PNG 26ms） | 敏感窗口检查每次枚举顶层 UIA 窗口 + 逐窗口 `psutil.Process(pid).name()`（`ui_automation.py:185-234`，调用点 `mcp_server.py:558-581`）；叠加任务簿记 fsync |
| P4 | `find_control` MCP 默认 `scope="desktop"`（mcp_server.py:829），与 composite 工具全部显式传 `foreground` 的设计认知矛盾（已核实 composite.py:64,157,217,274） | 代码事实 | `mcp_server.py:829` 调度层默认值 + `tools/schemas.py:325` schema 默认值 |

明确**不做**（后续计划）：agent 回合数压缩（UIA-first 工作流引导）、簿记 IO 异步化、`type` 剪贴板粘贴模式、单事件循环并发改造、`open_menu` 的 0.3s interval 配置化（mcp_server.py:928，评审 L5）。

## 影响文件

| 文件 | 改动 |
|------|------|
| `computer_use/ui_automation.py` | Win32 窗口枚举快速路径 + UIA 桥接；UIA 遍历单元素 COM 容错；pid→进程名缓存（带锁） |
| `computer_use/snapshot.py` | 遍历时复用进程名缓存；单元素容错并标记 truncated |
| `computer_use/core.py` | 显式设置 `pyautogui.PAUSE`；`DEFAULT_MOVE_DURATION`、`type_text` interval 默认值下调并接入配置 |
| `computer_use/cli.py` | 独立的 `DEFAULT_MOVE_DURATION`（:17）改为从 core 导入（评审 H1） |
| `computer_use/composite.py` | `duration=0.2`（:195）、`type_interval=0.01`（:196）硬编码改为引用 core 统一常量（评审 M1/M2） |
| `computer_use/tools/schemas.py` | `find_control` scope schema 默认值（:325）同步改 foreground（评审 H2）；`type_interval` schema 默认值（:471）同步（评审 M1） |
| `computer_use/mcp_server.py` | `find_control` 默认 scope 改 `foreground`（:829）；`fill_form` 的 `type_interval` 硬编码（:939）改引用统一常量；敏感检查调用点适配新实现 |
| `computer_use/config.py` | 新增 `input.*` 配置键（pause / move_duration / type_interval），加载时钳制范围（评审 M3） |
| `config.example.yaml` | 新配置键示例与注释 |
| `docs/api.md`、`docs/deployment.md` | find_control 默认行为变更、新配置键 |
| `tests/test_ui_automation.py`、`tests/test_config.py`、`tests/test_core.py`、`tests/test_mcp_server.py`、`tests/test_safety.py` | 新增/更新（评审 L4：不只 ui_automation 与 config） |

## 任务分解

### Task 1：UIA 枚举容错 + Win32 窗口查找回退（修稳定性，最高优先）

- [x] 1.1 新增基于 ctypes `EnumWindows` + `GetWindowText` 的窗口标题枚举与匹配函数（返回 hwnd/title/pid/rect）。`_find_window_by_name` **保持返回 UIA 对象**（评审 H3）：内部快速路径改为 Win32 找到 hwnd 后用 `uiautomation.ControlFromHandle(hwnd)` 桥接回 UIA 对象，桥接失败时回退现有全桌面 UIA 遍历；先做 `ControlFromHandle` 延迟微基准确认收益不被抵消
- [x] 1.2 `wait_for_window` 轮询改走纯 Win32 存在性检查（只需"窗口是否存在/标题是否匹配"，不桥接 UIA，目标单轮 <100ms）；`activate_window` 的窗口定位走 1.1 桥接路径，`GetWindowPattern`/`SetActive` 激活逻辑不变
- [x] 1.3 `_collect_descendants` 与 `snapshot._traverse_controls` 对单元素 COMError 容错跳过（记 debug 日志）；snapshot 跳过时将结果标记 `truncated: true`，告知调用方快照不完整（评审 M4）
- [x] 1.4 `get_top_level_windows_in_rect` 改走 Win32 `EnumWindows` 拿矩形 + pid；进程名经 1.5 的缓存解析；保留现有"失败时回退 inspect_point"的 fail-safe 语义
- [x] 1.5 新增模块级 pid→进程名缓存（`ui_automation._control_to_info` 与 `snapshot` 共用，进程内字典即可，进程退出容忍旧值），写入用 `threading.Lock` 保护（评审 M5：存在 `asyncio.to_thread` 与后台 task 并发访问路径）
- [x] 1.6 测试：COMError 注入容错用例（含 truncated 标记断言）；Win32 路径命中/未命中用例；`find_control(scope="window")` 经 Win32 查找的用例（评审 H4）；缓存复用与并发用例

### Task 2：输入人为延迟下调

- [x] 2.1 `core.py` 显式设置 `pyautogui.PAUSE`，默认 0.02（FAILSAFE 保持开启）。注意 PAUSE 是进程级全局开关，无法按工具粒度回退——文档中明确标注（评审 L2）
- [x] 2.2 `DEFAULT_MOVE_DURATION` 0.2 → 0.1；`type_text` interval 0.01 → 0.005；`cli.py:17` 的独立常量改为 `from computer_use.core import DEFAULT_MOVE_DURATION`（评审 H1）
- [x] 2.3 `composite.py:195-196`、`mcp_server.py:939`、`tools/schemas.py:471` 的硬编码 `duration=0.2` / `type_interval=0.01` 统一改为引用 core 的配置驱动常量（评审 M1/M2）
- [x] 2.4 `config.py` 新增 `input.action_pause`（钳制 0–0.1）、`input.move_duration`（钳制 0–1.0）、`input.type_interval`（钳制 0–0.1），加载时钳制而非依赖 validate_duration（评审 M3）；启动时应用到 core；`config.example.yaml` 同步并注明"丢键/hover 菜单异常时调大回退"
- [x] 2.5 测试：配置加载与钳制用例；检查 `test_core.py` 等现有测试对旧默认值的硬编码断言并更新；注明 `mouse_down`/`mouse_up`/`drag` 第一步的 moveTo 不传 duration、不受 DEFAULT_MOVE_DURATION 管控（评审 L1，仅文档注释，不改行为）

### Task 3：截图敏感检查提速 + find_control 默认范围

- [x] 3.1 敏感窗口检查接入 Task 1.4 的 Win32 实现（目标：screenshot 中位 <300ms）
- [x] 3.2 `find_control` 的 MCP 默认 `scope` 改为 `foreground`（mcp_server.py:829），**同步** `tools/schemas.py:325` 的 schema 默认值（评审 H2）；`docs/api.md` 更新行为说明（desktop 仍可显式指定）
- [x] 3.3 验证：优化前后各跑一次相同 fast-path 流程，用 `review_task_session` 的 `timing_breakdown` 对比工具耗时

### Task 4：验收与收口

- [x] 4.1 `pytest tests/ -q` 全绿（含 test_core.py / test_mcp_server.py / test_safety.py 的回归确认）
- [x] 4.2 安全环境手动验证：screenshot / click / type / wait_for_window / activate_window 各一次真实桌面操作
- [x] 4.3 微基准对比（优化前后）：screenshot、click、wait_for_window 命中、activate_window
- [x] 4.4 文档：docs/api.md（find_control 默认值）、docs/deployment.md（新配置键）、CHANGELOG；本计划移至 completed/

## 验收标准

1. `pytest tests/ -q` 全绿；无 safety 语义弱化（敏感进程拦截、坐标校验、白名单行为不变——现有安全测试必须原样通过）
2. 本机微基准：`wait_for_window` 命中轮询 <100ms；`screenshot` 中位 <300ms（构成：原始链 ~50ms + Win32 敏感检查 ~20ms + sidecar/簿记 IO ~50–100ms，余量为簿记未异步化的已知开销，评审 L3）；`click` 默认耗时 <200ms
3. UIA 容错：单元素 COMError 不再导致 `get_ui_snapshot` / `find_control` 整体失败（有注入测试证明），且快照带 truncated 标记
4. `find_control` 默认 foreground（调度层与 schema 一致）；显式 desktop 行为不变
5. 手动 GUI 验证通过（4.2）

## 风险与回退

- **输入提速后个别应用丢键/丢点击**：`move_duration` / `type_interval` 可经 `config.yaml` 调回旧值；`action_pause` 是全局开关，回调会连带所有输入工具（评审 L2，文档需明示）
- **Win32 枚举与 UIA 顶层窗口集合的覆盖差异**：两者都枚举顶层可见窗口，等价性由 1.6 测试验证；敏感进程拦截名单不变；UWP/WPF 窗口表现差异需实测确认（评审核验记录）
- **hover 菜单场景**：工具描述已建议 hover 场景显式传大 duration；默认值下调后在 SKILL.md 保留该提示

## 审计记录

- [x] ocsr 对抗评审（模式 B，deepseek-v4-pro fresh reviewer，2026-07-24）：verdict=需重新设计；H1–H4 / M1–M6 / L1–L5 全部采纳并落入上述修订。偏差说明：reviewer 读取了输入清单外的 cli.py / composite.py / tools/schemas.py（属源码核验必需），其断言已由 orchestrator 独立 grep 复核属实，verdict 予以采纳
- [x] 用户拍板：2026-07-24 批准（coder 子代理执行，ocsr 验收审计）
- [x] ocsr 验收审计（mimo-v2.5-pro fresh reviewer，2026-07-24）：verdict=通过；无高危问题；M1（find_control 函数签名默认值与 MCP 层不一致）按评审建议以注释说明而非改默认值（改默认值导致 8 个既有测试失败，且评审标注不阻塞通过）；L1/L2 记录不处理。报告存 `.converge/tmp/perf-plan-review/acceptance-r1-report.md`

## 验收结果（2026-07-24）

- pytest：569 passed / 3 skipped（orchestrator 独立复跑确认，非执行者自报）
- 微基准（本机新代码实测）：`wait_for_window` 命中 0.7ms（旧 UIA 轮询 ~1804ms/轮）；`_find_window_by_name` 命中含 UIA 桥接 0.87ms；敏感窗口检查 0.31ms（旧贡献 ~800ms/截图）；`activate_window` 实测 577ms（trace 旧中位 5156ms）
- 手动 GUI 验证（记事本）：click 聚焦 + type 输入英文模式实测 `hello perf` 完整落键（interval=0.005 与 0.01 均准确）；screenshot CLI 正常。注意：中文 IME 激活时按键会被输入法组合截获（表现为丢键/乱码），属环境因素非回归
- 遗留项（后续计划候选）：`composite.py:73/90/141`、`snapshot.py:287` 的 `duration=0.2` 硬编码默认（MCP 路径不触发，未统一）；簿记 IO 异步化；agent 回合数压缩（UIA-first 引导）
