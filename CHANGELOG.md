# CHANGELOG

<!--
- 日期节倒序排列，最新在前；同一天多次修改合并到同一个日期节，用 `###` 区分主题。
- 写入前不要读全文，用 `python scripts/changelog.py titles/show/add/recent` 操作。
- 当前工作状态写在 docs/CURRENT.md；CHANGELOG 只记录历史变更。
-->

## 2026-09-09

### computer-use MCP 可靠性治理

#### 变更内容
- 修复 UIA 控件可用性与遍历预算，避免等待误判；簿记 flush 超时保留队列并在 trace manifest 暴露证据完整性；MCP 错误返回 isError，GUI 执行保持串行并支持批量步骤边界取消；关闭中的簿记实例拒绝新提交，取消结果会保留失败/部分证据。

---

## 2026-09-08

### computer-use MCP 治理改进

#### 变更内容
- 增加 inline 截图的像素中心坐标元数据与映射说明、短期 snapshot_id 的所有权和 live identity 校验、batch 最终 ImageContent 与 reservation 回滚；将真实桌面 smoke 隔离到 tests/manual 并同步 Agent 指导。文档审计中唯一 ORPHAN 为 STRUCTURE 明确允许且被 .gitignore 忽略的本地 recipe，已确认非回归。

### release: v0.3.0

#### 变更内容
- 发布 v0.3.0：新增 inline 截图坐标元数据与像素中心映射、短期 snapshot_id 句柄及 live identity 校验、batch 最终 ImageContent 和预算回滚；真实桌面 smoke 测试改为显式 manual 套件，Agent 指导与全局 skill 副本同步更新。升级后建议重启 MCP server，使新的 initialize instructions 和工具契约生效。


---

## 2026-08-21

### feat: 把浏览器任务路由规则前移到会先进上下文的位置

#### 变更内容
- 实测中 agent 在网页任务上仍选 computer-use 截图流而非 Playwright/Chrome DevTools MCP。原因是这条规则此前只写在 skills/computer-use/SKILL.md 的 Capability Boundary 末条——Skill 是可选加载，且加载时机晚于"用哪个 MCP"的决策。
- 改为按落点进入上下文的时机分层布置：新增 guidance.SERVER_INSTRUCTIONS 并通过 MCP initialize 的 instructions 字段下发（此前该字段为空，是唯一早于工具选择进上下文的通道）；launch_app / activate_window 的工具描述加分流句；SKILL.md 的 frontmatter description 内联路由结论（不加载正文即生效），正文新增 Tool Routing 节作为规则权威源并删除原重复条款；README、docs/agent-usage.md、.agents/examples/clients/agent-prompt.md 三个分发提示词入口补齐规则。
- 规则本身补了两条此前缺失的判据：任务依赖用户已登录会话或已装扩展、而浏览器 MCP 会新开独立实例时，仍走 computer-use；网页文件上传与 JS 对话框有浏览器 MCP 的一等公民 API，不要因为看起来像原生对话框就切回截图流。
- serve() 中的 server 构造提取为 build_server()，使 initialize 选项可在不启动 stdio、不污染进程全局状态的前提下被断言。

#### 迁移影响
- 依赖下限从 mcp>=1.0.0 提到 mcp>=1.3.0（instructions 参数自 1.3.0 引入，1.2.1 的 Server.__init__ 仅接受 name/version）。修改 SERVER_INSTRUCTIONS 后需重启 MCP server 才生效，因为 instructions 只在握手时下发一次。编辑 skills/computer-use/ 后除同步 .agents/ 副本外，还须运行 python scripts/sync_global_skill.py 同步全局副本，否则框架按全局 description 自动发现时读到的仍是旧版。

### release: v0.2.0

#### 变更内容
- 发布 v0.2.0：浏览器任务路由规则前移到会先进上下文的位置（MCP initialize 的 instructions 字段、工具描述、Skill description、分发提示词入口），agent 在网页任务上会路由到 Playwright / Chrome DevTools MCP，而非 computer-use 的截图流；浏览器自身 UI（原生菜单、扩展弹窗、系统另存为对话框）仍由 computer-use 承担。同批含 auto-update 的 git 超时与重试预算收紧、MCP SDK 每请求 INFO 日志静默。

#### 迁移影响
- 依赖下限从 mcp>=1.0.0 提到 mcp>=1.3.0,<2.0.0（instructions 参数自 1.3.0 引入）。升级后需重启 MCP 客户端，instructions 只在握手时下发一次。编辑 skills/computer-use/ 后除同步 .agents/ 副本外，还须运行 python scripts/sync_global_skill.py。


---

## 2026-08-18

### chore: 静默 MCP SDK 每请求 INFO 日志

#### 变更内容
- 在 _setup_logging 中将 mcp.server logger 层级提升至 WARNING，消除 dsh web 等宿主启动时每条请求的 \Processing request of type ...\ INFO 噪音；computer_use 自身 INFO 追踪仍写入日志文件。行为变化：宿主控制台启动输出更干净，日志文件内容不变。

---

## 2026-08-04

### docs: SKILL.md 按主题拆分为入口索引 + 6 个引用文件

#### 变更内容
- 主 SKILL.md 从 298 行精简为 37 行（入口+索引），细节按主题拆为 tool-reference/examples/workflows/safety/context-budget/failure-and-reports 六个同级引用文件，agent 按需加载以降低初始上下文开销。sync_global_skill.py 与 deployment.md 安装步骤改为整目录复制，保证全局安装后相对链接可跳转；test_skill_copies_are_identical 扩展为全目录漂移检测，新增 test_skill_index_links_resolve 校验索引链接。迁移影响：安装/同步 SKILL 时必须复制整个 skills/computer-use/ 目录而非单文件。

### release: v0.1.1

#### 变更内容
- 发布 v0.1.1：涵盖 v0.1.0 以来的自动更新 MCP 包装器（mcp_server_auto + get_auto_update_status）、两轮性能优化（输入延迟、UIA Win32 化、簿记异步化、UIA-first 引导）、SKILL.md 主题拆分（入口索引 + 6 个引用文件，整目录分发）及文档体系对齐。


---

## 2026-07-25

### perf: 第二梯队——簿记 IO 异步化 + UIA-first 工作流引导 + duration 硬编码统一

#### 变更内容
- 簿记异步化：record_step/complete_trace/finish_task 经新增 bookkeep 模块（单后台线程+保序队列）移出事件循环热路径，每次工具调用省 ~20ms；establish 保持同步（崩溃归属证据）；manifest/review/retry 读取前 flush_pending（非停止版，验收审计 #P1 修复）。UIA-first：SKILL.md 新增 UIA-First Loop 节（文本树观察+uid 动作为首选，截图为兜底/验收），Standard Loop/Fast Path 改为反向引用。composite/snapshot 4 处 duration=0.2 硬编码统一为 None 透传。全程 ocsr 执行（3 flash worker + 2 判断档评审），验收：576 pytest 全绿 + 验收审计修订后通过 + 真实桌面演示。计划：docs/plans/completed/20260724-uia-first-and-async-bookkeep.md。

### docs: 采用 ocsr_dispatch.py 派发驱动器

#### 变更内容
- ocsr 派发驱动器已落地为 ocsr skill 权威实现（~/.agents/skills/ocsr/scripts/ocsr_dispatch.py，自 vault 迁移并去耦合）；vault 侧同名脚本瘦身为适配层。今后 ocsr 派发一律走驱动器 dispatch --watch，不手写 launcher/观察器。记忆第 25 条与 AGENTS.md 内联摘要同步。


---

## 2026-07-24

### docs: 按 init-agent-docs 最新版优化文档体系

#### 变更内容
- 差距补齐（保留现有定制布局）：新增 scripts/maintain.py 维护管线（适配 .agents/memory/ 路径），MEMORY.md 增加脚本维护的索引标记段，新增 .agents/memory/user/role.md 用户画像；AGENTS.md 新增「任务前记忆检索」与「docs/ 文件的治理规则」两段，「更新 MCP 服务器」细节下沉至 docs/deployment.md 只留指针；audit.py 行/词预算经用户确认校准为 200 行/600 词（空白分词口径对中文失准）；docs/superpowers/ 两个计划/设计文件迁入 docs/plans/completed/ 消除 ORPHAN。迁移影响：定期审计入口从 audit.py 改为 maintain.py；无代码变更。

### docs: 沉淀 computer-use 性能瓶颈分析

#### 变更内容
- trace 实测（1159 个 trace）+ 微基准确认：性能主瓶颈是 agent 回合制（97% agent gap），服务器侧瓶颈为输入人为延迟、UIA 全桌面枚举（可被无响应应用挂起 ~60s 或 COMError 崩溃，系 screenshot max 61s 离群点根因）、截图敏感检查附加开销。陷阱与修复方向写入 docs/pitfalls.md，教训写入 MEMORY.md。

### perf: 第一梯队优化——输入延迟下调 + UIA 枚举 Win32 化与容错

#### 变更内容
- 输入提速：pyautogui.PAUSE 0.1→0.02、move_duration 0.2→0.1、type_interval 0.01→0.005，新增 input.* 配置键（加载时钳制，可调回旧值）。UIA 提速与稳定性：窗口标题查找/敏感窗口检查改走 Win32 EnumWindows（wait_for_window 命中 1804ms→0.7ms，敏感检查 ~800ms→0.31ms），_find_window_by_name 保持 UIA 对象返回但经 ControlFromHandle 桥接，UIA 遍历单元素 COMError 容错并标记 truncated。行为变更：find_control MCP 默认 scope 改 foreground（显式 desktop 不变）。迁移影响：目标应用丢键时按 config.yaml input.* 旧值回退；中文 IME 激活时输入会被组合截获（环境因素）。验收：569 pytest 全绿 + ocsr 独立验收审计通过 + 真实桌面手动验证。计划：docs/plans/completed/20260724-input-and-uia-latency.md。



---

## 2026-07-23

### feat: auto-update retry and failure status

#### 变更内容
- mcp_server_auto now retries the whole update check up to 5 times with exponential backoff (1s..8s) and records each outcome (result, attempts, error, timestamp) to ~/.computer-use/auto_update.json for later inspection. Fetch failures now trigger retries instead of being silently treated as up-to-date. Docs updated in AGENTS.md and INSTALL.md.

### feat: get_auto_update_status MCP tool

#### 变更内容
- New meta tool get_auto_update_status reads the last auto-update outcome recorded by mcp_server_auto (~/.computer-use/auto_update.json): result/attempts/error/timestamp; returns unknown when no status recorded. Excluded from task_id guard and nested batch/task-plan steps. Also fixed latent NameError (undefined logger) in mcp_server memory-init path and cleared all pyright errors in mcp_server.py and test_mcp_server.py.


---

## 2026-07-17

### feat: auto-update MCP server wrapper

#### 变更内容
- Add computer_use.mcp_server_auto; checks GitHub on startup, pulls/reinstalls/syncs SKILL, falls back to current version on failure. Documented in AGENTS.md and INSTALL.md.

### fix: 限制长任务视觉上下文累积

#### 变更内容
- 为显式 task 增加持久化、并发安全的内联截图预算，超限后保留落盘证据并退化为路径；新增 summary-only 任务复盘，避免展开全部 trace。同步更新配置示例、MCP schema、Skill、API/陷阱说明与回归测试。迁移影响：旧显式 task 首次读取时按当前配置从零建立预算；standalone 行为不变。

---

## 2026-07-15

### GitHub 分发体系第一阶段：INSTALL.md + MIT LICENSE + v0.1.0

#### 变更内容
- 新增 INSTALL.md（面向 agent 的安装/更新 runbook，每步含机械可验证的 Verify；经 converge 收敛：R1 1 项阻断修复后 R2 零阻断，deepseek 异构盲审通过，归档 .converge/done/20260714-install-md-runbook）。新增 MIT LICENSE。README 接线：顶部加 agent 安装指引指向 INSTALL.md；工具数修正为实测 40（原文 42、表格合计 35 均不准，表格补齐 click_by_text/click_by_uid/key_down/key_up/retry_step/get_task/list_tasks）；PYTHONUTF8 措辞统一为 strongly recommended；Verify 段补充中文 Windows 下 smoke 客户端需 PYTHONUTF8=1 否则 GBK 解码失败（实测复现）。deployment.md 修正 uiautomation 为主依赖而非可选依赖的表述。打 v0.1.0 tag 并发布首个 GitHub Release。

#### 迁移影响
- 分发入口变化：新用户可让其 agent 按 INSTALL.md 自动安装；第二阶段（PyPI/uvx、CI、Registry）见 docs/CURRENT.md backlog。

---

## 2026-07-14

### feat: 自动复盘、分级记忆与执行前检索闭环

#### 变更内容
- 显式 task 结束时可选冻结不可变 episode，由带租约的后台 worker 读取脱敏 trace 复盘、生成候选，并以双 episode 一致证据晋升本地 active 记忆；新增中文 bigram/FTS5 检索、冲突/衰减/撤回、损坏索引重建和 stale recovery。功能默认关闭，standalone 不沉淀，finish 同步路径不调用 LLM。curator 新增绑定 proposal 的显式导出与可恢复撤销；同时修复记忆审计目录及 SQLite 标准库误报。启用方需配置 memory.enabled，检索另开 memory.retrieval；仓库 MEMORY.md 不会被自动写入。

### fix: 收紧自动复盘记忆的语义、隐私与失败门控

#### 变更内容
- 候选改用本地可解释相似度区分同义、模糊和冲突，新增带审计链的人工晋升并阻止撤回卡被同义证据复活；远程 evaluator 改为固定统计白名单，仓库导出改为人工改写占位符并要求隐私确认；普通失败仅在明确 dead loop、闭合片段或重复错误证据下形成 incident。同步纠正原计划中未实测的冷启动 degraded 与检索质量验收状态。

#### 迁移影响
- 仓库记忆导出命令新增 --privacy-reviewed；旧脚本需先改写 proposal.updated_content，再带 --privacy-reviewed --yes。


---

## 2026-07-13

### fix: OpenCode MCP 配置示例字段 env → environment

#### 变更内容
- README.md 中 OpenCode 配置示例使用 "env" 传递环境变量，但 OpenCode McpLocalConfig schema 要求字段名为 "environment" 且 additionalProperties 为 false，导致整条配置被静默忽略。已改为 "environment"，并在 postmortem-install.md 补充修复说明。

---

## 2026-06-22

### docs: SAP fast-path recipe, skill update, and smoke test checklist

#### 变更内容
- Added docs/recipes/sap-logon-fast-path.md (local-only, not git-tracked). Added Fast Path After Validation section to computer-use SKILL.md. Created tests/manual/manual_test_checklist.md with SAP fast path performance smoke test section.

### feat: 运行时权限白名单系统（once/session/permanent 三层）

#### 变更内容
- 新增 runtime_permissions 模块管理内存级权限；safety.py 集成运行时检查，硬编码敏感进程（keepass/certmgr）不可绕过；新增 add_command_whitelist 和 add_window_exception MCP 工具；config.py 内置 11 个默认系统命令（use_builtin_defaults 可关闭）；结构化错误响应（command_not_whitelisted / sensitive_window_blocked）；mcp_server.py 使用 SensitiveProcessError/SensitiveWindowError 子类替代正则解析。

### feat: crop_screenshot 区域标注（red L-bracket + 坐标标签）

#### 变更内容
- snapshot.py 新增 annotate_region() 函数；crop_screenshot 默认在源截图上绘制红色 L 形角标，返回 annotated_source_path；新增 annotate/annotate_style 参数（可关闭）；标注失败不中断裁剪（best-effort）；SKILL.md 新增验证流程和上下文预算提示。

### feat: 统一视觉标注（cursor 元数据 + annotation_layers）

#### 变更内容
- 截图 sidecar 新增 cursor 字段（screen/image 坐标+style）；crop_screenshot 响应新增 annotation_layers（cursor + crop_region 结构化数据）；annotated_source_path 同时包含光标十字和裁剪 L 角标；annotate_region 回归测试保证不破坏已有光标标记。

### screenshot: inline JPEG compression for context budget

#### 变更内容
- screenshot 的 include_image=true 路径现在将内联图像压缩为 JPEG（默认最大宽度 1600px，质量 75），显著减少上下文中的图像体积。落盘文件保持全分辨率 PNG 不变。新增 image.inline.max_width / image.inline.jpeg_quality 配置项。





---

## 2026-06-21

### feat: 强制 task_id 守卫、拦截高成本快照与内联输出预算

#### 变更内容
- Task 1-4 硬化：start_task 之后缺失 task_id 的可执行工具返回 missing_task_id；get_ui_snapshot(scope=desktop, include_screenshot=true) 直接被拦截返回 high_cost_snapshot_blocked；新增 MAX_INLINE_SNAPSHOT_CHARS=200_000 序列化后预算，超额返回 snapshot_output_too_large；guidance、SKILL.md 和 schema 描述同步加强 task_id / 桌面快照 / PNG 重读 三条规则。

#### 迁移影响
- 无破坏性迁移：旧调用方未传 task_id 且无 active task 时仍创建 standalone task；schema 描述增强不影响字段。

### feat: 新增 click_on_screenshot/crop_screenshot 与截图坐标绑定 metadata

#### 变更内容
- screenshot 返回 coordinate_space/capture_left/capture_top/metadata_path 并写入 sidecar JSON。click_on_screenshot 读取 sidecar 将图像像素映射为屏幕坐标，走完整安全链（validate_coordinate/inspect_point/check_target_window）。crop_screenshot 继承源截图偏移量，裁剪后 click_on_screenshot 仍能映射回原屏幕坐标。更新 schemas/guidance/skill/docs 描述截图点击流程。

### refactor: 统一 .agents 目录结构，充实 SKILL，纳入文档治理

#### 变更内容
- - 合并 .agent/memory/ 和 examples/ 到 .agents/ 下（.agents/memory/、.agents/examples/clients/）
- - SKILL.md 新增 Tool Quick Reference 表（30+ 工具速查）和 Minimal Examples 节（视觉点击流程、裁剪+点击、batch 示例）
- - 新增 test_skill_copies_are_identical 测试，防止 skills/ 和 .agents/skills/ 副本漂移
- - 更新 AGENTS.md 文档维护原则纳入 SKILL 同步规则
- - 更新 STRUCTURE.md、docs/agent-usage.md、docs/audit-checklist.md、docs/deployment.md、docs/pitfalls.md、scripts/audit.py 中的路径引用
- - agent_links.py 同步 AGENTS/CLAUDE/GEMINI 三件套

### fix: 翻转 SKILL/guidance 默认行为，防止多模态模型误判为 text-only

#### 变更内容
- 问题：多模态模型读取 SKILL 后反复看到'text-only models should...'文案，开始自我怀疑并拒绝读图，导致视觉 GUI 任务失败。
- 修复：将所有文案从'先自判是否 text-only'翻转为'直接读截图文件'：
- - SKILL.md: 新增 How to See the Screen 节，明确指引 read saved_path
- - guidance.py _CORE_BOUNDARY: 从'requires multimodal model'改为'read saved file'
- - guidance.py _STANDARD_LOOP step 2: 明确'read the returned saved_path file'
- - guidance.py text_only_limits prompt: 从'you are text-only'改为'if reading yields no content'
- - schemas.py screenshot description: 删除'requires multimodal model'，改为'read the returned saved_path'
- - docs/agent-usage.md, docs/api.md, docs/pitfalls.md: 同步翻转措辞
- - 更新 3 个测试断言匹配新关键词

### feat: 新增 activate_window 工具并加固 SKILL 防误用指引

#### 变更内容
- - 新增 `activate_window` MCP 工具：按标题把后台/最小化窗口置前台，消除模型用 shell/Win32 切窗的越界诱因。内建自指污染防御（`self_activation_blocked`）、敏感进程拦截（`blocked`）、不可激活窗口区分（`not_activatable`）、COM/UIPI 异常捕获（`activate_failed`）及前台后验（跨虚拟桌面静默失败返回 `activation_unconfirmed`）。已接入 batch/task 白名单。
- - SKILL/`.agents` 同步加固：截图后必先读图（视觉步骤）、禁用 OCR 与 shell 探测桌面状态、desktop 域 UIA 命中先核对 `process_name` 归属以防误点 Agent 宿主窗口、放弃任务用 `finish_task(cancel=true)` 收尾。
- - 迁移影响：无破坏性变更，纯新增工具 + 指引；客户端可直接调用 `activate_window`。

### docs: SKILL 补充成排相邻控件的瞄准纪律

#### 变更内容
- - 针对工具栏/图标行这类"沿单轴密排的相似控件"场景,在 SKILL Pre-Click Verification 增补规则:按功能而非位置识别目标、裁剪收紧到单个候选、在判别轴上用 move_to + 红十字预验证后再点。源于一次原神左上角图标行执行中 x 方向反复选偏(横排布局下 y 退化为无信息轴,误差全部集中到 x)的复盘。已同步 .agents 副本。

### feat: screenshot 支持可选内联返图 (include_image)

#### 变更内容
- - `screenshot` 新增 `include_image`(默认 false):为会渲染图像工具结果的多模态客户端,把全分辨率截图作为独立 `ImageContent` 块随结果内联返回,省去"截图→读盘"的读盘往返。base64 只在 ImageContent 块,绝不进 JSON 文本。
- - 安全退化:解析失败/缺文件/错误结果/读编码失败均退回纯路径;base64 超 3MB(典型 monitor=0)静默退化并加 `inline_image_skipped`;成功加 `inline_image: true`。读图+base64 走 `asyncio.to_thread` 不阻塞事件循环;`include_image` 在 dispatch 层 pop,不入 trace。
- - 仅顶层单次 screenshot 内联,batch/run_task_plan 内不内联;仅 stdio 传输适用。
- - 迁移影响:无破坏性,默认行为(纯路径)与 text-only 客户端不变。开启前提:客户端须支持渲染 ImageContent(已验证 OpenCode+Kimi 支持)。文档:SKILL/api/deployment 已调和原"绝不返回 base64"的绝对表述为带 opt-in 例外。

### docs: SKILL 补充截图已确认即不复核窗口、UIA 前台=宿主自指信号

#### 变更内容
- - Standard Loop 第 2 步收紧:截图若已清楚显示目标 App,即视为在前台的确认,直接进视觉定位,不再用 get_ui_snapshot/wait_for_window/find_control 复核窗口;仅截图不清晰或不可读图时才用 UIA 辅助。
- - Failure Handling 新增一条:get_ui_snapshot(foreground) 返回自己的宿主终端/IDE 是自指信号(与 desktop-scope find_control 自命中同类),不是矛盾;前置条件为截图已确认目标在前台,满足时不要反复换 App 名重试 wait_for_window,直接走 click_on_screenshot。
- - 源于一轮 MiniMax-M3 原神测试:截图已显示游戏却仍 UIA 复核命中宿主终端、3 次 wait_for_window 失败、并自我总结出错误教训。纯文档纪律,已同步 .agents 副本;Get-Date 类无谓 shell 调用按评议 skip 不单列规则。

### docs: 部署文档补充把 SKILL 安装到用户全局 .agents/skills 供框架默认加载

#### 变更内容
- - deployment.md 新增「安装 SKILL 供框架默认加载」小节:说明把 skills/computer-use/SKILL.md 复制或符号链接到 ~/.agents/skills/computer-use/SKILL.md,使支持 .agents/skills 约定的框架(codex、opencode 等)按 frontmatter description 自动加载,装好 MCP 的 agent 在任意工作目录都能拿到正确使用纪律。
- - 给出 Windows 复制与符号链接两种命令、链接 vs 复制权衡、必须保留 frontmatter 的提醒,以及 Claude Code 用户的 ~/.claude/skills 等价路径。面向执行 MCP 安装的 agent,作为分发安装的关键步骤。

### feat: 新增 save_review 工具与规范化复盘报告

#### 变更内容
- - 新增 save_review MCP 工具:用户在执行窗口说"复盘/总结复盘报告"时,agent 整理叙述,工具把规范化报告(单 .md,YAML frontmatter + 正文)写入 review_dir(默认 ~/.computer-use/reviews/),便于分发后统一收集反馈。自动附元数据(created_at/mcp_version/outcome/client/model)、doctor 环境快照(标注 captured_at)、有 task_id 时附 review_task_session 摘要与 trace artifact 路径。
- - 约束:outcome 受控枚举(succeeded/partial/failed/unknown,非法回退 unknown);report_markdown 上限 500KB;富集失败安全降级仍落盘;有 task_id 文件名确定二次调用覆盖;报告末尾带隐私提示,不写密钥/环境变量/config。
- - 实现独立模块 review_report.py(与只读 review.py 分层);属元操作,不受 task_id 守卫约束、不进 batch/task 嵌套白名单;config 新增 review_dir。SKILL 新增 Retrospective Reports 模板与触发流程并同步 .agents;docs api/deployment 同步。
- - 迁移影响:纯新增,无破坏性。

### docs: 全局 SKILL 同步改用复制+脚本(弃用符号链接)

#### 变更内容
- - 纠正部署文档:不要用符号链接安装全局 SKILL。agent 框架"先删后写"会把 symlink 替换为普通文件、断开链接,导致全局副本不再跟随仓库;对会被 agent 改写的文件 symlink 不可靠。改为复制 + 再同步脚本。
- - 新增 scripts/sync_global_skill.py:把仓库 skills/computer-use/SKILL.md 复制到 ~/.agents/skills/computer-use/SKILL.md;仅当 ~/.claude/skills/computer-use/SKILL.md 已存在时一并更新(不新建,避免擅自在 Claude Code 全局启用该 skill)。SKILL 变更后跑一次即可。
- - deployment.md 更新安装/再同步说明,并指明全局副本不受 test_skill_copies_are_identical 约束。

### chore: 整理根目录散落脚本

#### 变更内容
- - test_task.py 移到 tools/manual_smoke_task.py(与 smoke_mcp_client.py 同列;改名去掉 test_ 前缀,避免 pytest 误收集这个 main() 脚本)。
- - 删除 write_summary.py:名不副实的一次性 demo 残留(docstring 称"截图并总结",实则写死一段 B站视频总结),无复用价值。
- - 删除 stray 日志 node_mcp_test.log(已被 .gitignore 忽略)。
- - 更新 tests/manual_test_checklist.md:10.2 改指向新路径,移除引用已删脚本的 10.3。根目录不再有散落脚本。

### docs: 新增"文件落位"硬约束防止脚本散落

#### 变更内容
- - AGENTS.md 硬约束新增「文件落位」:新增文件按用途归位(维护脚本→scripts/、可执行调试/烟雾脚本→tools/、测试→tests/(手动→tests/manual/)、文档→docs/),一次性/临时脚本用完即删或放仓库外不提交,根目录只留约定俗成的工程文件。已用 agent_links repair --force 同步到 CLAUDE.md/GEMINI.md。
- - 动因:此前根目录散落 test_task.py/write_summary.py 等;无规则时 agent 会乱放,故立为硬约束。









---

## 2026-06-20

### refactor: 提取 MCP tool schemas 到 computer_use/tools/schemas.py

#### 变更内容
- 将 mcp_server.py 中静态的 TOOLS 列表及 schema 相关常量迁移到独立模块，保持 _call_tool、_dispatch_tool、_handle_tool_call、_batch_tool 及 composite 运行时不变；新增测试防止 schema tool name 与 dispatch handler 漂移。

### feat: 优化 launch_app 白名单首次使用体验

#### 变更内容
- 在 computer_use/launcher.py 中区分白名单为空、白名单未命中与敏感进程拦截三种错误消息；白名单相关错误指向 config.example.yaml；新增 config.example.yaml 示例。

### test: 新增真实 GUI 集成测试骨架

#### 变更内容
- 创建 tests/manual/conftest.py 与 tests/manual/test_notepad_smoke.py；manual 测试默认被 marker 跳过，需设置 COMPUTER_USE_RUN_MANUAL=1；pyproject.toml dev 依赖新增 pytest-timeout 与 pywin32。

### docs: 补充 deployment、pitfalls、overview、README

#### 变更内容
- 说明 doctor 的 UIA 检查、截图 redaction 现状、allowed_commands 配置、混合 DPI fail-fast、UIA 不可用时视觉回退、集成测试副作用与测试分层策略。

### fix: 收敛验收发现的测试与文档整理问题

#### 变更内容
- 修复 tests/test_mcp_server.py 中 test_key_down_up_and_press 缩进错误导致的未收集问题；修正已归档计划 frontmatter 为 status: completed；清理 docs/pitfalls.md 重复段落；在 pytest.ini 注册 timeout marker。

### docs: 在 guidance、agent-usage、agent-prompt 同步光标标记验证纪律

#### 变更内容
- 把截图红十字标记用于验证坐标点击落点的使用纪律，从 SKILL.md 同步到 computer_use.guidance、docs/agent-usage.md 和 examples/clients/agent-prompt.md，确保所有 Agent 入口都能读到该规则。

### docs: MCP 调用准确度与性能改进计划

#### 变更内容
- 记录 2026-06-20 原神任务中点击偏差、截图占上下文、未读取 SKILL、trace 缺少上下文等问题，改进方案已归档至 docs/plans/completed/mcp-accuracy-performance-improvement.md。

### feat: 实现 review_task detail 参数与 MCP 分发统一

#### 变更内容
- review_task/review_task_session 新增 detail: bool=False 参数，detail=True 时返回 steps 数组（step_index/tool/args/result/duration_ms/screenshot_path 等）。
- 删除 _review_task_session_result 平行实现，MCP 分发统一委托 review.review_task_session。
- tools/schemas.py 为 review_task/review_task_session 增加 detail 参数 schema。
- review_task 顶层调用保持只读，不创建额外 task/trace；detail 输出对历史/raw trace 再做防御性脱敏。
- 新增/更新测试覆盖 detail 行为、MCP 等价性、只读复盘和脱敏。

### docs: 坐标点击门控、上下文预算与执行示例

#### 变更内容
- guidance.py/SKILL.md: 坐标点击三段式（move_to -> screenshot -> click）pre-click 验证 + 失败止损规则。
- guidance.py/SKILL.md: 上下文预算门控（禁用 CLI base64、默认 foreground、60s 响应止损）。
- cli.py: screenshot help 标注 base64 风险。
- docs/api.md: clicked=true 语义说明、自绘 GUI 点击安全示例、batch 观察验证警告、scope=desktop 成本提示。
- docs/pitfalls.md: 长上下文 GUI 任务响应退化陷阱。





---

## 2026-06-17

### feat: 提升 MCP 分发开箱可用性

#### 变更内容
- 新增 MCP prompts、安装 doctor、只读 smoke、通用客户端示例和分发就绪测试，让用户注册 MCP 后可直接发现正确使用路径；强化工具描述和错误 next_action，降低纯文本模型误用与盲点操作风险。

### docs: README 增加中文 MCP 使用说明

#### 变更内容
- 在 README 中补充中文端到端使用流程，覆盖 doctor 自检、客户端注册、guidance/Skill 加载、只读 smoke、真实 GUI 任务闭环和多模态模型限制。


---

## 2026-06-16

### fix: 完成 MCP 安全边界 Converge 验收

#### 变更内容
- 将主屏坐标约束下沉至最终输入原语，补齐拖拽起点与快照实时目标检查，修正 timeout 报告语义和密码输入边界，并增加多屏环境确定性回归测试。无迁移操作；输入仍仅限主屏非负坐标，只读感知继续支持多屏。

### docs: 校准 MCP 安全与多屏说明

#### 变更内容
- 更新系统设计、部署和环境陷阱文档，明确跨屏感知、主屏输入、分层安全检查及显示器拓扑刷新约束；压缩 Agent 常驻摘要并同步 AGENTS.md、CLAUDE.md、GEMINI.md。无接口迁移。

### feat: 截图显示当前光标标记

#### 变更内容
- 截图保存前叠加红色十字与中心圆点，单显示器截图按显示器偏移换算；补充像素级回归测试和设计/API 说明。归档 20260614 项目验收状态，并清理会话导出、HiBit 临时脚本和本地 PaddleOCR 源码副本。无接口迁移。

### docs: 规划 MCP 契约与产物诊断演进

#### 变更内容
- 新增 nested 工具名规范化、invalid_tool 分类、trace artifact manifest、惰性目录和权威执行摘要的实施计划；将已完成的 smart-executor-and-trace 计划从 active 归档到 completed。无运行时变更。

### docs: 规划业务任务会话审计

#### 变更内容
- 新增独立实施计划，定义 task_id 业务任务边界、日期分区 trace、可重建定位索引、standalone 兼容和任务级审计流程；与正在审计的 MCP 契约计划串行实施。

### fix: 强化 batch 契约与 trace 产物报告

#### 变更内容
- 统一 nested 工具 canonical 名称与 invalid_tool 分类，新增 trace artifact manifest 和响应证据字段，自动截图/快照绑定 trace，避免执行侧混淆目录用途或误报产物。

### feat: 增加业务任务会话审计

#### 变更内容
- 新增 task_id 生命周期、日期分区 trace、任务级复盘与旧布局兼容，解决同日多任务 trace 难以归属和审计的问题。

### fix: 加载 task_dir 配置

#### 变更内容
- 修复 config.yaml 中 task_dir 未进入运行时配置的问题，避免业务 task 写入默认用户目录；补充配置测试与 bugfix 复盘文档。

### fix: 收口计划验收反馈

#### 变更内容
- 补齐 run_task_plan 嵌套工具 Schema enum，延迟 CLI inspect_point 导入避免只读审计加载 pyautogui，并关闭 trace 归属冲突时创建的 standalone task。

### feat: 通用化 MCP 客户端支持

#### 变更内容
- 将运行时默认配置、日志和截图目录迁移到 ~/.computer-use，保留旧 Kimi 配置路径兼容回退；更新 README、部署和 API 文档，明确该服务可由任意 stdio MCP 客户端注册使用。

### docs: 说明多模态模型要求

#### 变更内容
- 补充 Computer Use MCP 的能力边界：视觉 GUI 操作需要可读取本地 PNG 截图的多模态模型；纯文本模型只能可靠使用结构化查询、审计和维护类工具。

### docs: 增加 Computer Use MCP agent 使用指南

#### 变更内容
- 新增配套 Skill 与通用 agent prompt，明确多模态能力边界、GUI 操作闭环、安全纪律、batch/task/trace 使用方式，便于非 Kimi 客户端正确接入。












---

## 2026-06-15

### fix: 加固 MCP 安全边界与任务 trace 语义

#### 变更内容
- 修复配置覆盖和命令白名单路径匹配；限制截图与 trace 写入路径；补齐滚动和敏感截图检查；统一 timeout/fail-safe、任务递归预算和单 trace；对日志与 trace 输入正文脱敏并禁止重放脱敏步骤。

---

## 2026-06-14

### feat: 添加 batch MCP 工具

#### 变更内容
- 新增 batch 工具，允许一次调用顺序执行多个 MCP 工具并返回聚合结果与最终截图，减少多步 GUI 任务的往返次数；补充 4 个单元测试。

### feat: 扩展键鼠宏原语

#### 变更内容
- 为 MCP 增加低层输入工具：click 支持 button（left/right/middle），新增 mouse_down、mouse_up、drag、scroll 方向模式、key_down、key_up、press_key；同步更新 core.py、tests、docs/api.md。

### docs: 明确 MCP 最小键鼠宏 + ReAct 边界

#### 变更内容
- 在 docs/overview.md 和 .agent/memory/MEMORY.md 中记录：MCP 只保留键鼠宏原语与屏幕观察，复杂多步 GUI 任务由上层 Agent 通过 ReAct 边截图边规划，复杂命令行任务交给 Bash。

### refactor: 移除 run MCP 工具

#### 变更内容
- 删除 run 工具及其测试/文档；命令行任务由上层框架通过 Bash 完成，MCP 只聚焦 GUI 键鼠宏与屏幕观察。

### refactor: 进一步压缩 MCP 工具集

#### 变更内容
- 移除 ocr、get_screen_size、get_cursor_position 工具，删除 computer_use/ocr.py、ocr_subprocess.py 及相关测试/脚本；更新 config.yaml、docs/api.md 和项目记忆。MCP 现在只保留 19 个核心工具，聚焦键鼠宏 + 屏幕观察 + UIA 辅助。

### fix: screenshot 与 batch 默认不再返回 base64 图像，防止上下文爆炸

#### 变更内容
- `screenshot` 工具新增 `include_image` 参数，默认 `false`；默认仅返回 `{screenshot_taken, monitor, width, height, note}` 元数据。
- `batch` 工具的 `final_screenshot` 默认改为 `false`；显式开启后才会附带最终截图。
- 更新 `docs/api.md`、`tests/manual_test_checklist.md`、`.agent/memory/MEMORY.md` 与 `AGENTS.md` 以反映新的上下文保护约束。
- 相关 MCP server 测试已同步更新。

### MCP 工具增强：screenshot save_path 与 click double_click

#### 变更内容
- - screenshot 新增 save_path 参数，可把 PNG 写入磁盘并返回文件路径，避免 base64 涌入上下文；可与 include_image=true 同时使用。\n- click 新增 double_click 参数，支持原生双击，兼容 target_name 与坐标模式以及 button 参数。\n- 新增 save_screenshot / save_redacted_image / double_click 原子函数。\n- 补充 tests/test_mcp_server.py 相关测试用例。

### feat: screenshot 改为仅返回本地路径引用，默认主屏并带时间戳

- 待补充

### docs: 更新 api.md 与 manual_test_checklist.md 以匹配 screenshot 新行为

- 待补充

### refactor: batch 工具增加 outputSchema 并显式声明直接调用，避免模型写 Python 包装

- 待补充

### fix: 移除 batch/screenshot 的 outputSchema，避免 MCP 客户端因未返回结构化输出而拒绝

- 待补充

### feat: 所有 MCP 工具响应统一注入 timestamp，便于精确计算每步时间间隔

- 待补充

### feat: 新增 sleep MCP 工具，支持 batch 工作流中固定等待；单位为秒，最大 60 秒

- 待补充

### docs: 整理项目记忆文档，保留通用经验，删除具体任务日志，同步 AGENTS.md/CLAUDE.md/GEMINI.md

- 待补充

### Phase 1: trace system + structured UI snapshot

#### 变更内容
- - Added computer_use/trace.py for structured trace records, reports, and reads; default trace dir ~/.computer-use/traces/.\n- Added computer_use/snapshot.py and get_ui_snapshot MCP tool returning a snapshot-scoped UIA tree with self-contained UIDs.\n- Extended atch with per-action capture_snapshot, shared 	race_id, and sub-step trace recording.\n- Expanded tool registry to 20+ tools including click/move_to by UIA name, low-level mouse/keyboard, drag,
- ind_control, wait_for_*, launch_app, sleep, etc.\n- Updated docs/api.md, docs/overview.md, docs/pitfalls.md, docs/audit-checklist.md to remove OCR references and document snapshot/trace semantics.\n- Added 	race_dir default to config.yaml.

#### 迁移影响
- Optional: add 	race_dir: ~/.computer-use/traces to config.yaml to override the default trace location.

### Phase 2/3: composite tools, task runner, retry and review

#### 变更内容
- - Added computer_use/composite.py with click_by_uid, click_by_text, open_menu,
- ill_form, scroll_until.\n- Added computer_use/runner.py with
- un_task_plan and
- etry_step (single/from_step modes, string retry step_index).\n- Added computer_use/review.py with deterministic
- eview_task summary.\n- Registered 8 new MCP tools in mcp_server.py.\n- Updated 	race.py to support int | str step_index.\n- Added tests: 	ests/test_composite.py, 	ests/test_runner.py, 	ests/test_review.py.\n- Updated docs/api.md and docs/overview.md to document composite, task-level, retry, and review tools.

### fix: 修复 ultraverge 验收发现的 trace、composite 与 batch 问题

#### 变更内容
- run_task_plan 截图不再产生重复 step_index；composite 与 snapshot.click_by_uid 增加 safety.py 校验；结构化错误（ui_not_found/stale_uid 等）写入 trace error_kind；batch 子步骤在 run_task_plan 下使用命名空间避免 step_index 冲突；batch final_screenshot 默认 monitor 改为 1；review_task 从 trace meta 读取 goal；report.md 包含 final_state_path。

### docs: 维护文档体系，补充审计日志

#### 变更内容
- 运行 scripts/audit.py check 与 agent_links.py check；AGENTS.md 行数/字数接近上限但内容精简合理，暂不下沉；新增 docs/audit-log.md 记录审计结果。



















---

## 2026-06-13

### click/move_to 支持平滑移动

#### 变更内容
- 为 click 和 move_to 增加 duration 参数（默认 0.2 秒），通过 pyautogui 的 duration 实现平滑移动，避免光标瞬移导致悬停菜单/下拉框关闭。MCP 工具 Schema、本地 CLI 和 core API 均支持自定义 duration。新增对应单元测试。

### 初始化 agent-first 文档体系

#### 变更内容
- 将项目复制到 C:/Project/computer-use 并初始化 git。建立 AGENTS.md / CLAUDE.md / GEMINI.md 同步体系，创建 STRUCTURE.md、docs/ 专题文档、CHANGELOG 和 plans 目录。迁移 README.md 并添加 AI Agent 协作指针。配置 pre-commit hook。详见 docs/plans/completed/initialization.md。

### 集成 PaddleOCR 图像识别

#### 变更内容
- 新增 ocr MCP 工具，调用项目内置 tools/PADDLEOCR 的 PaddleOCR Python API 对图片进行文字识别。支持 image（base64 PNG）和 image_path 两种输入，返回 texts 与 full_text。PaddleOCR 路径可通过 config.yaml 的 ocr.paddleocr_path 配置。新增 computer_use/ocr.py、tests/test_ocr.py，并更新 mcp_server、config、docs/api.md、config.yaml 与测试。

### ocr 工具支持系统 Python 的 PaddleOCR

#### 变更内容
- 当项目虚拟环境未安装 PaddleOCR 时，ocr 工具自动 fallback 到能导入 paddleocr 的系统 Python（如 anaconda3）执行 OCR。新增 ocr_subprocess.py 辅助脚本，新增 ocr.python_executable 配置项用于显式指定解释器，并补充对应测试与文档。

### 修复 PaddleOCR 环境依赖，完成 OCR 端到端验证

#### 变更内容
- 卸载系统 Python 中的 paddlepaddle-gpu，安装 CPU 版 paddlepaddle 3.2.1，解决 cudnn_cnn64_9.dll 加载失败。调整 ocr_subprocess.py 将 JSON 结果写入临时文件并通过路径返回，避免 PaddleOCR 的 C++/oneDNN 日志污染 stdout。在 .venv 中调用 ocr 工具可成功经系统 Python 完成真实 OCR 识别。

### feat: Phase 1 control-tool foundation

#### 变更内容
- - Add find_control, wait_for_window, wait_for_control, and inspect_point UI Automation helpers.\n- Add is_allowed_command and contains_shell_metacharacters safety helpers.\n- Register find_control, inspect_point, wait_for_window, wait_for_control as MCP tools.\n- Add config safety.allowed_commands default and config.yaml example.\n- Add unit tests with mocked UIA control trees.

### feat: Phase 2 launch and run tools

#### 变更内容
- - 新增 computer_use/launcher.py，通过 Shell.Application + WScript.Shell 按名称启动开始菜单/桌面快捷方式，支持精确匹配、子串回退、多匹配歧义提示、allowed_commands 白名单与敏感进程检查。\n- 在 mcp_server.py 注册 launch_app 与 run MCP 工具。\n- run 工具使用 subprocess.run([executable, *args]) 列表形式执行，先拦截 shell 元字符，再通过 shutil.which / Path.resolve 解析命令并校验白名单。\n- 新增 tests/test_launcher.py 与 tests/test_mcp_server.py 中 run/launch_app 工具分发测试，全部采用 mock，不依赖真实 Windows Shell。

### feat: Phase 3 semantic click/move_to

#### 变更内容
- 为 click 和 move_to 增加 target_name 与 match 参数，优先通过 UIA 控件定位并执行控件级安全检查，未命中时回退到坐标模式。\n更新 click/move_to 的 MCP 工具 JSON schema，使用 oneOf 表达必须提供 target_name 或 (x, y)。\n返回结果增加 mode（uia/coordinate）、target_name 与 control 信息。\n新增 tests/test_mcp_server.py 单元测试，覆盖 UIA 命中、未命中、坐标回退、敏感进程拦截及缺少参数校验。

### docs: Phase 4 visual understanding guidance and API docs

#### 变更内容
- 更新 `computer_use/mcp_server.py` 中 `screenshot` 与 `ocr` 的工具描述：强调 `screenshot` 返回 base64 PNG 供多模态模型直接读图，`ocr` 仅用于大量文字提取场景。
- 重写 `docs/api.md`：新增“视觉理解工作流”章节，推荐 `screenshot` → 模型读图 → `find_control`/`wait_for_window` → 必要时 `ocr` 的调用模式。
- 在 `docs/api.md` 中补充 `find_control`、`inspect_point`、`wait_for_window`、`wait_for_control`、`launch_app`、`run` 的约定说明及典型调用流程示例。
- 未改动工具 schema 与行为；全量测试保持通过。

### feat: Phase 5 OCR preheat and benchmark

#### 变更内容
- 在 computer_use/ocr.py 中增加可选的 PaddleOCR 后台预热（ocr.preheat，默认 false），模块导入时非阻塞启动后台线程初始化引擎，首次调用可复用已预热实例，未预热完成则降级为按需初始化，预热失败仅记录日志。\n新增 ocr.preheat 默认配置与 config.yaml 示例。\n新增 pytest.ini 并注册 manual marker。\n新增 scripts/benchmark_hibit.py 手动基准脚本，用于测量“启动 HiBit → 工具 → 注册表清理程序”冷/热启动耗时。\n补充 ocr/config 相关单元测试，全量测试通过。

### 升级文档体系到新版 init-agent-docs

#### 变更内容
- 重写 AGENTS.md：新增 Compact 恢复、项目记忆内联摘要、复杂任务闭环升级触发、记忆自检；创建 .agent/memory/MEMORY.md；更新 docs/CURRENT.md、docs/audit-checklist.md、STRUCTURE.md；升级 scripts/audit.py 并移除 WebSocket 关键词 'ws' 以避免误报；agent_links check、audit.py check、pre-commit hook 均通过。

### docs: 在 pitfalls.md 补充自定义绘制标题栏陷阱

#### 变更内容
- 记录 HiBit Uninstaller 等 Delphi/VCL 程序中，文字标签与真实可点击控件（TrkGlassButton）位置不一致导致的坐标点击失效问题。
