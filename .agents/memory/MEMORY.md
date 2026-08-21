# 项目记忆

> 跨会话沉淀的关键上下文。只保留**通用**、**可复用**的经验；单次任务的具体坐标、截图路径、时间线等应留在反馈日志中，不进入长期记忆。

## 记忆索引

<!-- memory-index:start -->
> 本段由 `python scripts/maintain.py` 自动重建，禁止手工编辑。
> 最近重建：2026-07-24 20:53

### user
- [role.md](user/role.md) — 用户画像 · 更新于 2026-07-24
<!-- memory-index:end -->

## 用户偏好

- 语言：中文。
- 决策风格：重要任务先规划，倾向用 converge 评审后再执行。
- 关注重点：工具执行效率、安全性、可验证性。

## 项目关键上下文

- **用途**：本地 MCP 服务器 + 调试 CLI，用于 Windows GUI 自动化。
- **核心定位**：MCP 只保留最简键鼠宏 + 屏幕观察能力（点击、移动、拖拽、按键、滚动、截图、控件查找、启动应用、固定等待）；复杂多步任务由上层 Agent 通过 ReAct 边截图边规划执行，能用 Bash 更方便完成的则不塞进 MCP。
- **上下文保护硬约束**：`screenshot` 工具永远把 PNG 保存到本地，只返回文件路径引用，**绝不返回 base64 图像**；`batch.final_screenshot` 也默认关闭。
- **默认本地状态根目录**：新安装默认使用 `~/.computer-use/` 保存配置、日志、截图、trace 和业务 task；旧 `~/.kimi-code/mcp/computer-use/config.yaml` 仅作为兼容 fallback。
- **自动复盘记忆（默认关闭）**：显式 task 可冻结不可变 episode，后台经 L1 candidate、双 episode 证据晋升到 L2 active，并在相似任务执行前检索；仓库 MEMORY.md 只能显式预览/确认导出。
- **核心依赖**：`pyautogui`（输入控制）、可选 `uiautomation`（UIA 控件）、`mss`（截图）。
- **文档维护管线**：`python scripts/maintain.py`（重建记忆索引 + audit/同步检查 + 活性报告）。两个易踩点：`audit.py` 死链检查按**链接所在文件自身目录**解析相对路径（如 MEMORY.md 里须写 `../../docs/x.md`）；AGENTS.md 词数预算经用户确认校准为 200 行/600 词（空白分词口径对中文失准，理由见 `scripts/audit.py` line_budget 注释），不要按上游 400 词"修回去"。
- **运行测试**：`.venv/Scripts/pytest tests/ -v`。
- **运行 CLI**：`.venv/Scripts/python -m computer_use`。

## 已验证的重要教训

1. **GUI 启动优先用 Shell**：`Shell.Application.InvokeVerb` / `WScript.Shell` 解析 `.lnk` 比坐标/点击更稳定。
2. **视觉理解优先于结构化识别**：模型本身的多模态能力足以理解大多数截图；需要精确定位时优先用 UIA 或 Windows API，不要依赖 OCR。
3. **输入设备安全是硬约束**：`core.py` 的 `click` / `move_to` 必须走 `safety.py` 的坐标与目标窗口检查，禁止绕过。
4. **dynamic workflow 在 Kimi Code 中的边界**：Kimi Code 的 `Agent` 工具无法被外部脚本调用，因此 `scheduler.py` / `executor.py` 不适用；推荐 TodoList + 顺序 Agent + pytest 门控 + converge 验收。
5. **长上下文会严重拖慢回合制交互**：上下文膨胀后，每个截图→分析→执行的循环可能耗时数分钟；应把多个动作通过 MCP 原生的 `batch` 工具一次性调用，减少 ReadMediaFile 次数，仅在关键节点验证。
6. **优先使用 MCP 原生工具调用，不要用 Bash 写 Python 再调 `_call_tool`**：支持 MCP 的客户端通常会直接暴露 `computer-use` 工具，模型应直接传 JSON 参数调用；Bash 里写 `python -c "import sys..."` 会浪费上下文、增加出错面，只在需要 Windows API（如读 `SysListView32`）时才用 Bash。
7. **等待策略**：优先使用 `wait_for_window` / `wait_for_control` 等事件驱动等待；只有目标无法被 UIA/窗口标题探测时才回退到 `sleep` 固定等待。
8. **自定义绘制界面常无法 UIA 定位**：部分应用（如 HiBit Uninstaller 的标题栏按钮/下拉菜单）是自定义绘制，UIA 不暴露对应控件，必须回退到视觉定位或项目记忆中的相对位置策略。
9. **产品边界：MCP 只做最简键鼠宏 + 观察**：复杂多步 GUI 任务应让上层 Agent 用 ReAct 边截图边规划，MCP 只提供可靠原语；踩坑后及时反思并记录，能走 Bash 的复杂任务不塞进 MCP。
10. **GUI 操作标准化闭环**：接到 GUI 任务后先分解为 `n` 步；每步循环：截图确认元素位置 → 基于沉淀经验和 UIA/视觉信息确定参数 → 调用 MCP 原生工具模块（`screenshot`/`click`/`move_to`/`type`/`key_combo`/`find_control`/`sleep` 等）执行 → 截图验证效果再推导下一步。把基本操作固化为带参数的模块调用，避免每轮重新猜测参数；若多模态识别有偏差，用偏移量修正而非换策略。
11. **桌面图标坐标应读 `SysListView32`，不要目测**：Windows 桌面图标列表的精确位置可通过 `LVM_GETITEMPOSITION` 获取；目测 3840×1089 截图极易点错。一旦坐标点击后目标未出现，应立刻用 OS API 验证位置，而不是重复点击。
12. **每个工具响应都带 `timestamp`**：便于复盘时精确计算各步骤间隔，区分系统响应时间与 Agent 思考时间。
13. **截图坐标绑定优先于裸坐标点击**：`screenshot` 写入 sidecar JSON（`<saved_path>.json`）记录 `capture_left`/`capture_top`/`coordinate_space`；Agent 应优先使用 `click_on_screenshot(screenshot_path, image_x, image_y)` 而非从缩放聊天预览估算裸 `click(x, y)`。小目标先用 `crop_screenshot` 裁剪放大（裁剪图继承坐标偏移）。映射后仍走完整安全链，副屏坐标被 `SafetyError` 拒绝。
14. **SKILL 文案不要让 agent 自判模态**：SKILL/guidance 中反复出现 "text-only models should..." 会导致多模态模型自我怀疑、拒绝读图。正确做法是直接告诉 agent "读 saved_path 文件看界面"，仅在读取失败时才回退 UIA。不要让 agent 自问"我是不是 text-only"。
15. **运行时权限白名单三层模型**：once（本次）/ session（本会话）/ permanent（写入 config.yaml）。Agent 遇到白名单拦截时自动询问用户，不硬编码白名单。硬编码敏感进程（keepass/certmgr）永远不可绕过。
16. **隐私保护硬约束**：config.yaml 和 docs/recipes/ 目录加入 .gitignore，绝不推送到 GitHub。计划文档和代码中的公司名、真实路径、内部系统名（如中铝PRD）必须占位化。
17. **Ultraverge 并行 Reviewer 策略**：安全/治理关键计划用 3 并行 Reviewer + 设计审查；非关键计划用单 Reviewer 评议。交叉命中（3/3 Reviewer 发现同一问题）是最强信号。
18. **Fast-path batch 模式**：已验证的稳定桌面布局下，用 batch 一次性执行确定性操作（click+wait+type），reduce 视觉往返。仅用一次定向截图 + 一次最终验证截图。
19. **裁剪标注比 whole-screenshot 更高效**：annotated_source_path 同时展示光标位置和裁剪区域，一次读图回答"鼠标在哪"和"裁了什么"两个问题。上下文开销远小于重截全屏。
20. **中断按证据闭合度裁决**：用户为逃离死循环而中断时，只有已形成 `trial/result/verification/conclusion` 闭环的局部片段适合成为失败经验。裸中断和 standalone 不进入长期记忆；候选至少由两个不同 episode 的一致证据晋升，冲突证据先标记 contested 并停止注入。
21. **记忆外发用白名单重建，不靠自由文本脱敏**：路径和敏感 key 的递归脱敏不能证明 goal/summary/segment 安全；远程评估只从空对象构造固定统计字段，仓库导出默认只给占位符，人工改写并显式确认隐私后才能落盘。候选去重需区分同义、模糊和矛盾，且保留人工晋升与撤回审计链。
22. **Git 自动更新检测应判断本地是否严格落后**：比较 `HEAD` 与 `@{u}` 是否相等不够，会误判本地领先为需要更新。正确做法是用 `git rev-list HEAD..@{u}` 检查上游是否有本地没有的 commit；只有上游严格领先时才执行 `git pull` + `pip install -e .`，避免覆盖未推送的本地提交。
23. **性能瓶颈在 agent 回合而非工具执行**：SAP 案例实测 17 分钟任务中工具执行仅 ~15s（97% 是 agent gap）。两个梯队已于 2026-07-24 落地：第一梯队（`docs/plans/completed/20260724-input-and-uia-latency.md`）输入延迟下调 + UIA Win32 化（wait_for_window 命中 1804ms→0.7ms）；第二梯队（`docs/plans/completed/20260724-uia-first-and-async-bookkeep.md`）簿记异步化（热路径省 ~20ms/调用）+ SKILL UIA-First Loop 引导。验证输入类改动时注意：中文 IME 激活会截获按键造成"丢键"假象，须切英文模式再测。
24. **ocsr 全程执行可行但复验环节不能省**（对照组结论）：3 个 flash 执行档 worker 均一次交付，但出现测试视野盲区（只跑自己模块的测试，漏掉 test_runner 回归）与契约回归（trace_path 因异步化变 None）；orchestrator 复跑全量测试 + 独立验收审计两轮捕获全部问题。另一个教训：flush 类工具函数要区分"flush 并继续"与"flush 并停止"两种语义并分别命名（本项目中误用 shutdown 版导致线程反复销毁重建，被验收审计抓出）。
25. **ocsr 派发一律走 `ocsr_dispatch.py` 驱动器，不要手写 launcher/观察器**：权威实现在 ocsr skill 仓库 `~/.agents/skills/ocsr/scripts/ocsr_dispatch.py`（dispatch/selftest/telemetry/summary，含 --watch 看门狗、产物快照比对、--meta 遥测归因；vault 侧同名脚本仅为适配层）。一条 `dispatch --worker <prompt|model|label> --output-dir <dir> --output-pattern <name> --watch` 命令替代三段手写 bash；多 worker 用多个 --worker 自动错峰。账本仅在显式 --ledger-dir 时写入。

26. **给 agent 的规则要按"进入上下文的时机"布置，不是按文档归属**：浏览器路由规则原本只写在 SKILL.md 正文，实测无效——Skill 是可选加载，而"用 computer-use 还是 playwright"的决策发生在读到任务的那一刻，等 SKILL.md 进上下文时路已走错。有效性排序（2026-08-21 实测）：① MCP `initialize` 的 `instructions` 字段（`Server(instructions=...)`，需 `mcp>=1.3.0`，被宿主注入系统提示，早于一切，但改后须重启 server）；② `tools/list` 的工具描述（选工具那一刻，无条件生效，且抉择时两个 server 的工具表同时在场）；③ Skill frontmatter `description`（常驻可用 skill 列表，**不加载正文即生效**）；④ 分发提示词文件（无 skill/prompt 客户端的唯一通道）；⑤ MCP prompt——需客户端主动 `prompts/get`，多数宿主暴露为用户手动触发的命令，**对 agent 自主决策基本不生效**，保留只为文案一致。推论：凡"该用哪个工具"类规则，必须落在 ①②③，落在 ⑤ 等于没写。
27. **分流规则必须写全例外分支，否则会被读成禁令**：写"浏览器任务用 browser MCP"时，漏掉"没有 browser MCP 时就用 computer-use"这一支，agent 会读成"禁止用 computer-use 做浏览器任务"。同理，复合条件的 **AND** 不能在裁剪版里退化成 OR——本次 SKILL description 把"需要登录态 **且** 对方会新开独立实例"砍成"需要登录态"，在附着型浏览器 MCP 的宿主下会导致纯误判（验收审计 A1 抓出，属计划级缺陷）。多落点表述同一规则时定一个权威源（本例是 SKILL.md 的 `## Tool Routing`），其余为其**子集**，并用测试锁定关键词。
28. **编辑 `skills/computer-use/` 后有两级同步，漏第二级等于改动白做**：`.agents/skills/computer-use/`（`test_skill_copies_are_identical` 会检测漂移）**和** `python scripts/sync_global_skill.py` → `~/.agents/skills/computer-use/`。后者才是框架按 frontmatter description 自动发现的那一份，而仓库内测试**检测不到它漂移**。`agents/openai.yaml` 的 `default_prompt` 是同类落点（OpenAI 风格框架里等价于 description），且不被 `*.md` 同步脚本覆盖。

## 参考文件

- 系统设计：[docs/overview.md](../../docs/overview.md)
- 工具约定：[docs/api.md](../../docs/api.md)
- 环境陷阱：[docs/pitfalls.md](../../docs/pitfalls.md)

## 参考文献

- **SkillOS: Learning Skill Curation for Self-Evolving Agents** — Siru Ouyang, Jun Yan, Yanfei Chen, et al. arXiv:2605.06614v1, May 2026. https://arxiv.org/abs/2605.06614
    - RL 训练的 8B curator 模型管理 Markdown 技能仓库（insert/update/delete），通过任务分组 + 复合奖励学习长期策展策略。本项目的技能策展闭环（plan active/20260630-skill-curation-loop）以此为主要参考。
