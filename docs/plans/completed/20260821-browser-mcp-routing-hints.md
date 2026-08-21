# 浏览器任务路由提醒：把「优先用浏览器 MCP」放到真正生效的位置

> 状态：completed（2026-08-21 验收通过）
> 验收：fresh-context subagent 对照本计划审 diff，verdict = 修订后通过，**无阻塞项**。实跑验证 `build_server().create_initialization_options().instructions == SERVER_INSTRUCTIONS` 为 True；独立复验 `mcp>=1.3.0` 依据成立；确认 OCR 禁令与两处无关改动均未误伤；确认新测试非恒真（改动前三个分发入口对 browser/Playwright 零命中）。
> 验收后修订（A1-A3 + B1/B3/B4，合计约 30 词文案）：
> - **A1（有实际误路由风险）**：SKILL.md frontmatter description 与 `launch_app` 描述漏了例外 (b) 的 **AND** 条件（"且该 browser MCP 会新开独立实例"），成了权威源的超集。agent 只读 description 时会推出「任务要登录 → 用 computer-use」，在附着型浏览器 MCP 的宿主下属纯误判。此为**计划级缺陷**（计划 Task 4.1 / 2.1 原文即如此），已在两处补齐。
> - **A2**：原文把 "Chrome DevTools/CDP-style servers attach to the browser the user is already running" 写成无条件事实，过强——官方 chrome-devtools-mcp 默认自行拉起 Chrome，仅 `--browser-url` 才附着。已软化为「可能附着，但很多默认自起，查该 server 自己的描述而非假设」（`guidance.py` 与 SKILL.md 两处）。
> - **A3**：`SERVER_INSTRUCTIONS` 中 "these tools" 的最近先行词是 browser MCP 的工具，与原意相反，改为 "this server's tools"。
> - **B1**：补上遗漏的同类落点 `skills/computer-use/agents/openai.yaml` 的 `default_prompt`（OpenAI 风格框架里等价于 frontmatter description，不加载正文即在上下文中）。
> - **B3/B4**：README「What it does NOT do」条语句重写；`overview.md:44` 加指针，澄清"能处理浏览器"是能力描述而非推荐。
>
> **未采纳**：B2（建议把 `_TOOL_ROUTING` 从 250 词压到 ~120 词）。理由：prompt 是**按需加载的独立通道**，不能假设 `instructions` 同时在场，三要素的重复是必要的；而被建议砍掉的 Case (b) 判别指导恰是最易出错处——A1/A2 两个缺陷都出在这里。250 词只在客户端主动 `prompts/get` 时付出，不进每会话预算。
> 验收标准 7（重启客户端确认宿主注入 instructions）需用户侧确认，交付时已说明。
> 来源：2026-08-21 用户反馈——实测中 agent 在浏览器任务上仍选 computer-use 截图流，而非 Playwright / Chrome DevTools MCP。
> 范围：用户已拍板做 **L1 + L2 + L4 静态提醒层**，明确不做 L3（运行时浏览器进程检测 + `browser_hint` 回推）。
> 审计：general-purpose subagent，fresh 上下文，2 高 7 中 6 低，全部采纳或登记；关键事实（mcp 版本、全局同步脚本、SKILL bullet 计数、词数）已由 orchestrator 独立复验。

## 背景与问题清单

现状：全项目只有 **1 处** 写了这条规则——`skills/computer-use/SKILL.md:24` 的 Capability Boundary 末条（`.agents/skills/computer-use/SKILL.md` 是其字节副本），来自提交 839c90b。

| # | 问题 | 证据 | 方向 |
|---|------|------|------|
| P1 | Skill 是**可选加载**，且加载时机晚于工具选择决策。Agent 决定「用 computer-use 还是 playwright」发生在读到任务的那一刻；SKILL.md 要等它已选定 computer-use 并开始调工具时才进上下文 | `skills/computer-use/SKILL.md:24` 是唯一落点 | 把规则前移到**必然先于工具选择**进入上下文的位置 |
| P2 | MCP `Server()` 的 `instructions` 字段完全空着。这是唯一 100% 随 initialize 下发、被宿主注入系统提示的位置 | `mcp_server.py:1867` 为 `Server("computer-use")`；`.venv` 中 mcp 1.28.0 支持该参数 | L1：填 `instructions` |
| P3 | `tools/list` 的 description 零提及浏览器。Agent 选工具时读的正是描述，且 100% 在上下文中；抉择时两个 server 的工具表同时在上下文里，`launch_app` 恰在决策点 | `tools/schemas.py:398`；`activate_window` 见 `schemas.py:389` | L2：给这两个工具加分流句 |
| P4 | 4 个 guidance prompt 全无浏览器条款 | `guidance.py:64-104` 为 `PROMPTS` 元组 | L4a：新增路由段并挂入两个主 prompt（**预期已下调，见下方「落点有效性」**） |
| P5 | SKILL.md 的 `description` 只写 "control a Windows GUI"，浏览器任务不一定命中触发词；且规则埋在 Capability Boundary 末条 | `SKILL.md:3,24` | L4b：description 内联分流结论（description 常驻可用 skill 列表，**不加载正文也能生效**），正文提到独立顶部小节 |
| P6 | 三个「分发指导入口」文件全无该规则，而它们是**既不支持 skill 又不支持 prompt 的客户端的唯一通道** | `tests/test_distribution_readiness.py:7-12` 列出的入口；`docs/agent-usage.md:3` 自述的优先级链 | L4c：新增 Task 5 覆盖 |

### 落点有效性（审计核实，据此分配投入）

| 落点 | 何时进上下文 | 有效性 |
|---|---|---|
| `Server(instructions=...)` | initialize 时下发一次，早于一切 | **高**。改动需重启 server 才可见 |
| `launch_app` / `activate_window` 描述 | tools/list，选工具那一刻 | **高**，无条件生效 |
| SKILL.md `description` | 常驻可用 skill 列表 | **高**，但以 Task 4.4 的全局同步为前提 |
| 分发提示词三处（Task 5） | 用户复制进客户端提示词 | **中**，是无 skill/prompt 客户端的真正兜底 |
| `guidance` prompt | 客户端需主动 `prompts/get` 才注入，多数宿主暴露为**用户手动触发**的命令 | **低**。对 agent 自主路由基本不生效——保留只为四处文案一致与兜底，不指望它在决策点起作用 |

**明确不做**：运行时浏览器进程检测与 `browser_hint` 回推（L3，用户已拍板排除）；对 `launch_app` 打开浏览器做硬阻断（浏览器自身 UI 是 computer-use 的合法用例，DOM 工具够不到）；`screenshot` 工具描述加分流句（`schemas.py:22` 该描述已约 800 字符，截图是通用动作，信噪比低）；`config.example.yaml`（配置不进 agent 上下文）；`skills/computer-use/workflows.md`（SKILL.md 是入口索引，agent 必然先读到新的 Tool Routing 节）。

## 统一文案（三要素）

任何落点都必须同时包含以下三要素，缺一则规则不可判定。**完整清单以 SKILL.md 的 `## Tool Routing` 节为唯一权威源**，其余落点是它的裁剪版（互为子集、不得矛盾）。

1. **条件**：你的可用工具里包含浏览器自动化 MCP（Playwright / Chrome DevTools / Puppeteer / BrowserTools）时；
2. **动作**：网页层面的工作路由到那些工具——打开 URL、读页面内容、点页面元素、填网页表单、**上传文件、处理 JS 对话框**（后两项是 browser MCP 的一等公民 API，不要因为"看起来像原生对话框"就切回截图流）；
3. **例外**（满足任一即用 computer-use）：
   - 没有可用的浏览器自动化 MCP；
   - 任务依赖**用户已登录的会话或已装扩展**，而可用的那个浏览器 MCP 会新开一个独立浏览器实例（Playwright 类通常新开 profile，无 cookie 无扩展；Chrome DevTools / claude-in-chrome 类附着到用户正在跑的浏览器）；
   - 需要操作**浏览器自身的 UI（网页之外）**：原生菜单、扩展弹窗、打印预览、profile 切换、下载时的操作系统「另存为」对话框。

**措辞禁令**：不得让 `chrome` 单独出现表示「浏览器外壳」——同段落已把 Chrome 用作产品名，agent 会误读为"只对 Google Chrome 适用"。统一写 `the browser's own UI (outside the web page)`。

## 影响文件

| 文件 | 改动 | Task |
|------|------|------|
| `computer_use/guidance.py` | 新增 `_TOOL_ROUTING` 段与 `SERVER_INSTRUCTIONS` 常量 | 1、3 |
| `computer_use/mcp_server.py` | 提取 `build_server()` 工厂并传 `instructions` | 1 |
| `pyproject.toml`、`requirements.txt` | `mcp>=1.0.0` → `>=1.3.0` | 1 |
| `computer_use/tools/schemas.py` | `launch_app`、`activate_window` 描述 | 2 |
| `skills/computer-use/SKILL.md` + `.agents/` 副本 + 全局副本 | description + Tool Routing 节，删除原末条 | 4 |
| `docs/agent-usage.md`、`.agents/examples/clients/agent-prompt.md`、`README.md` | 分发提示词三处 | 5 |
| `tests/test_mcp_prompts.py`、`tests/test_distribution_readiness.py` | 测试 | 1/2/3/4/5 |
| `docs/api.md`、`docs/overview.md`、`docs/CURRENT.md`、`CHANGELOG.md` | 收口 | 6 |

## 任务分解

### Task 1：MCP server instructions（L1，最大的洞）

- [x] 1.1 `guidance.py` 新增模块级常量 `SERVER_INSTRUCTIONS`。**刻意保持短**：它进入每一个会话的系统提示，长度即全局成本，且不应重复工具描述。只放「路由 + 边界 + 深度指导指针」三条，不复制 `_STANDARD_LOOP` / `_CONTEXT_BUDGET` 细节。实测 **159 词 / 1072 字符**：

  ```
  Computer Use MCP drives the real Windows desktop: screenshots, UI Automation,
  and physical mouse/keyboard input.

  Browser tasks: if your available tools include a browser automation MCP
  (Playwright, Chrome DevTools, Puppeteer, BrowserTools), route web page work
  there - opening URLs, reading page content, clicking page elements, filling
  web forms, uploading files, handling JS dialogs. Those tools act on the DOM
  and are faster and more reliable than screenshot-driven mouse input. Drive a
  browser from computer-use only when no such tool is available, when the task
  needs the user's existing signed-in session or extensions and the browser MCP
  would open a separate instance, or for the browser's own UI outside the web
  page: native menus, extension popups, print preview, profile switching, OS
  save-file dialogs.

  Do not substitute ad-hoc pyautogui scripts, PowerShell, or Win32 calls for
  these tools; they bypass the safety checks.

  For the full operating loop, load the `computer-use` skill, or the MCP prompt
  `computer_use_guidance` on clients without skill support.
  ```

- [x] 1.2 `mcp_server.py` 提取同步工厂，`serve()` 调用它（装饰器注册保留在 `serve()` 内，本次不动）：

  ```python
  def build_server() -> Server:
      return Server("computer-use", instructions=guidance.SERVER_INSTRUCTIONS)
  ```

  **版本处理**（审计 M6，orchestrator 已独立复验）：用 AST 比对 PyPI 源码包确认 `instructions` 自 **mcp 1.3.0** 引入（1.2.1 的 `Server.__init__` 仅 `(self, name, version)`）。因此 `pyproject.toml:15` 与 `requirements.txt:5` 的 `mcp>=1.0.0` 收紧为 `mcp>=1.3.0`，**不加 `try/except TypeError`**——宽泛捕获会吞掉 kwarg 拼写错误和未来签名变更，让本计划最核心的交付物静默降级。收紧只影响新装/重装，且 1.3.0 已发布约 18 个月，而本仓库只用到 1.1 时代就有的 `Tool` / `Prompt` API。

- [x] 1.3 测试（`test_mcp_prompts.py`）。**不得 monkeypatch `Server` 去测 `serve()`**——`serve()` 会走到 `stdio_server()`（`mcp_server.py:1922`），真 TTY 下永久挂起、capture 模式下抛 `OSError`，且 `_setup_logging` 往根 logger 挂文件 handler、`_apply_input_config` 改 `pyautogui.PAUSE` 进程级全局、memory 子系统读开发者本机 `config.yaml`（审计 H1）。改为直测工厂，一行、无 async、无副作用，且顺带覆盖 SDK 是否真的下发：

  ```python
  assert mcp_server.build_server().create_initialization_options().instructions == guidance.SERVER_INSTRUCTIONS
  ```

  另加：三要素关键词断言（"Playwright"、"DOM"、"signed-in"、"extension popups"）；词数 **≤175**（当前 159，留约 10% 余量，防回归膨胀而非锁死文案）。不做「不重复 `_STANDARD_LOOP` 细节」这类不可机械判定的断言。

### Task 2：工具描述分流句（L2）

- [x] 2.1 `schemas.py:398` `launch_app` 描述追加：

  > `Before launching a browser (Chrome, Edge, Firefox), check whether your available tools already include a browser automation MCP (Playwright, Chrome DevTools, Puppeteer); if so, drive the web task there instead. Launch a browser here only when there is none, when the task needs the user's existing signed-in session or extensions, or for the browser's own UI outside the web page (menus, extension popups, OS save-file dialogs).`

- [x] 2.2 `schemas.py:389` `activate_window` 描述追加（该描述已很长，只加两句，第二句是本计划对「不做 L3」的零成本补偿，见「已知残留风险」）：

  > `If the window being focused is a browser and your available tools include a browser automation MCP, prefer that MCP for page-level work. Switching over mid-task is still worth it — do not continue a screenshot loop just because the browser is already open.`

- [x] 2.3 测试（沿用 `test_mcp_prompts.py:92` 的 schema description 断言模式）：两个工具描述均含 "browser"，`launch_app` 额外含 "Playwright"。

### Task 3：guidance prompt 路由段（L4a，低预期）

- [x] 3.1 `guidance.py` 新增 `_TOOL_ROUTING` 段（比 `SERVER_INSTRUCTIONS` 详一档，含浏览器实例归属的判断指导）。保持独立常量而非并入 `_CORE_BOUNDARY`，以便承载这段额外指导。
- [x] 3.2 挂入 `computer_use_guidance` 与 `computer_use_visual_task`，位置在 `_CORE_BOUNDARY` 之后、`_STANDARD_LOOP` 之前（路由决策先于操作循环；两个目标 prompt 的 f-string 均以 `_CORE_BOUNDARY` 开头，见 `guidance.py:72,81`）。`computer_use_safety_checklist` 与 `computer_use_text_only_limits` 不挂——前者是发送输入前的安全清单，后者是无图降级说明，都已过了路由决策点。
- [x] 3.3 测试：两个主 prompt 文本含 "Playwright" 与 "browser"；`test_guidance_prompt_registry_contains_distribution_prompts`（`test_mcp_prompts.py:4-14` 锁定 4 个 prompt 名的**精确集合**）必须原样通过——本 Task 不得新增 prompt。

### Task 4：SKILL.md 前置与 description（L4b）

- [x] 4.1 `SKILL.md:3` description 内联分流结论。这是价值最高的一步：skill description 常驻宿主可用 skill 列表，**不加载正文就已在上下文中**：

  > `Use when an agent needs to control a Windows GUI through Computer Use MCP with screenshots, UI Automation, mouse, keyboard, batch actions, task sessions, or trace review. For web page tasks prefer a browser automation MCP (Playwright, Chrome DevTools, Puppeteer) when your tools include one; use computer-use for a browser only when there is none, when the task needs the user's signed-in session, or for the browser's own UI outside the page. For visual tasks, start an explicit task and request only the few budgeted inline screenshots needed for reasoning.`

- [x] 4.2 正文新增 `## Tool Routing` 节，插在 `## How to See the Screen` 之前。承载完整三要素（本计划的权威源），含浏览器实例归属的判断方法。
- [x] 4.3 **删除 `SKILL.md:24` 那条以 `**Browser operations**:` 开头的 bullet**（避免同一规则两处漂移）。⚠️ 按锚点删，不要按序号——`SKILL.md:20-24` 共 **5** 条 bullet，该条是第 5 条；`SKILL.md:23` 是 OCR 禁令，**不得误删**（审计 M7）。审计已 grep 确认：除两份 SKILL 副本外无任何文件引用该条，删除不破坏现有测试。
- [x] 4.4 同步两级副本：`.agents/skills/computer-use/`（`test_skill_copies_are_identical` 会检测漂移），**以及 `python scripts/sync_global_skill.py` 同步到 `~/.agents/skills/computer-use/`**。后者是审计 M3：框架按**全局副本**的 frontmatter description 自动发现（`docs/deployment.md:29`），而仓库内测试检测不到全局漂移——不跑这步，4.1 这个最高价值落点在本机根本不生效。
- [x] 4.5 测试（`test_distribution_readiness.py`）：两份仓库内 SKILL.md 的 frontmatter description 均含 "browser" 与 "Playwright"；`test_skill_index_links_resolve` 原样通过（新节无相对链接，不受影响）。

### Task 5：分发提示词三入口（L4c，审计 M4 补漏）

这三处是 `test_distribution_readiness.py:7-12` 列出的分发入口，也是无 skill / 无 prompt 客户端的唯一通道。各加一句，不必长。

- [x] 5.1 `docs/agent-usage.md:14-34` 的「推荐提示词」代码块加一条路由规则；「能力边界」节（line 5-10）加一条中文说明。
- [x] 5.2 `.agents/examples/clients/agent-prompt.md`（全文 13 行）加一句。
- [x] 5.3 `README.md` 的「What it does NOT do」加一行（`Does NOT do DOM-level web automation — route page work to a browser MCP when you have one`），「Load the Full Discipline」规则清单加一条。
- [x] 5.4 测试：`test_distribution_readiness.py` 新增断言——三个入口文件均含浏览器路由关键词。

### Task 6：文档收口

- [x] 6.1 `docs/overview.md` 记录设计决策「工具路由边界：computer-use 不与浏览器专用 MCP 竞争网页层」，说明为什么同一规则要落在多处——**因为各落点进入上下文的时机不同，而路由决策发生在最早那一刻**；并附上「落点有效性」表的结论。同时复核 `overview.md:44`（把「浏览器」列为 pyautogui 路线兼容性优点，是能力描述而非推荐），必要时加指针。
- [x] 6.2 `docs/api.md` 补记：server 通过 MCP `instructions` 字段下发路由与边界约定；浏览器任务的工具路由约定；`mcp>=1.3.0` 的新下限及其理由。
- [x] 6.3 `docs/CURRENT.md` 写入本任务状态，指向本计划文件；完工后清空。
- [x] 6.4 `CHANGELOG.md` 用 `python scripts/changelog.py add --title ... --body ...` 写入 2026-08-21 节。⚠️ 工作区已有**与本任务无关**的未提交改动（MCP SDK 日志静默、auto-update 超时收紧，含一个 2026-08-18 的 CHANGELOG 节），提交时分开，不要混入或覆盖。
- [x] 6.5 完工后把本计划移到 `docs/plans/completed/`。

## 验收标准

1. `.venv/Scripts/pytest tests/ -q` 全绿（orchestrator 独立复跑，不采信执行者自述）。
2. 三要素在全部落点均可 grep 命中，且**互为子集、无矛盾**——完整清单以 SKILL.md `## Tool Routing` 为唯一权威源，其余为其裁剪版（不要求逐字一致，要求不矛盾：例外分支不得少写「无 browser MCP 时用 computer-use」这一支）。
3. `SERVER_INSTRUCTIONS` ≤175 词，测试锁定。
4. 全仓无 `chrome` 单独表示「浏览器外壳」的用法。
5. `python scripts/audit.py` 与 `python scripts/agent_links.py check` 无新增 `[DEAD]`/`[DRIFT]`/`[BROKEN]`。
6. `python scripts/sync_global_skill.py` 已执行，`~/.agents/skills/computer-use/SKILL.md` 的 description 与仓库一致。
7. 端到端人工验证：重启 MCP server，确认宿主系统提示中出现 computer-use 的 instructions 段（本次会话中 claude-in-chrome 的同名机制即为参照实例）。
8. subagent 验收审计：fresh 上下文对照本计划审 diff。

## 已知风险与残留缺口

| 风险 | 处置 |
|------|------|
| `instructions` 进入每个会话系统提示，长度即全局成本 | ≤175 词并加测试防回归；只放路由与边界 |
| `mcp>=1.3.0` 收紧依赖 | 只影响新装/重装；1.3.0 已发布约 18 个月，本仓库未用任何 1.3+ 独有 API |
| 同一规则多处表述，未来漂移 | SKILL.md 为唯一权威源，其余为裁剪；删除重复条款；测试锁定关键词 |
| 提醒过度导致 agent 在无浏览器 MCP 的宿主上犹豫或拒做浏览器任务 | 所有文案的例外分支都写死「没有 browser MCP → 用 computer-use」，是分流而非禁止 |
| 宿主是否渲染 MCP `instructions` 因客户端而异 | 正是规则要冗余落在多处的原因；验收 7 做真实客户端确认 |
| **残留缺口（不做 L3 的代价）**：agent 已经打开浏览器并进入截图循环之后，无运行时机制拉回 | 用 Task 2.2 的第二句（`activate_window` 描述，加半句成本为零）做部分补偿。原计划把这条指导放在 guidance prompt 里，而按「落点有效性」那恰是最不可能被读到的一处，等于没覆盖。**登记为已知残留，不加回 L3** |
