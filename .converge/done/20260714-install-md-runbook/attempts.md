# Attempts · 20260714-install-md-runbook

## Round 1 attempt · issue 1
- source: converge_loop
- reviewer_backend: opencode (xiaomi/mimo-v2.5-pro)
- executor_backend: claude-code Agent (general-purpose, instance a97d6c36c58d3e1f8, model inherit)
- Issue: "Step 5 Verify 命令使用裸 `python` 而非 `.\.venv\Scripts\python.exe`。……这是全文唯一的裸 `python` 调用。……步间不一致会给 agent 制造歧义决策点：是沿用前文的 venv Python 还是切到系统 Python？若 agent 选了系统 Python 且系统 Python 版本/path 不同，Verify 可能报错，触发 On failure 分支导致安装中断。修复方案：将 Step 5 Verify 的 `python` 替换为 `.\.venv\Scripts\python.exe`，与其他步骤保持一致。"
- Issue 归因（reviewer 判定）: plan_defect
- plan_amendment_required: false
- Approach: Step 5 Verify 命令前缀由 `python` 改为 `.\.venv\Scripts\python.exe`，`-c` 载荷不动
- Diff: inline（INSTALL.md L154 前缀替换）
- R1 verdict: Accepted
- **[Orchestrator Detection]** 内环验收降级：reviewer 后端为 opencode run（一次性投递，无 Continue 能力），按 framework-adapters §A.2/§A.4 降级为 orchestrator 确定性验收——核对文件现状：Step 5 Verify 已用 venv python（L154），全文剩余裸 `python` 仅 Step 0 预检（刻意探测系统 Python）与 Step 2 `python -m venv`（venv 尚不存在，必然系统 Python），与设计一致。R2 fresh reviewer 将独立复核本修复（escalated_issues 注入）。

## Round 1 attempt · suggestion 2（orchestrator 采纳的非阻断项）
- source: converge_loop
- reviewer_backend: opencode (xiaomi/mimo-v2.5-pro)
- executor_backend: claude-code Agent (general-purpose, instance a97d6c36c58d3e1f8)
- Issue: "Step 4 Verify 的 smoke 命令较长且含 PowerShell 路径转义……可考虑在注释中说明 `--args` 之后的所有内容会作为 server 启动参数透传。"（suggestion，非 blocking）
- Issue 归因（reviewer 判定）: plan_defect（沿用 suggestion 来源轮次归因口径）
- plan_amendment_required: false
- Approach: smoke 命令上方加一行注释说明 --args 透传语义
- Diff: inline（INSTALL.md L127 新增注释行）
- R1 verdict: Accepted（orchestrator 确定性验收，同上降级标注）

## Round 1 · suggestion 1 处置记录（不修改产物）
- source: converge_loop
- Issue: "README.md Tools Overview 表格列出 35 个工具……但多处声称 42 tools。这不是 INSTALL.md 的问题。"
- 处置: 超出本收敛对象范围 → 转入收敛后事项（README 接线时由 orchestrator 核实实际工具数并修正 README）。不注入后续轮次。

## Round 2 attempt · suggestions S1+S2（orchestrator 采纳的非阻断项）
- source: converge_loop
- reviewer_backend: opencode (xiaomi/mimo-v2.5-pro)
- executor_backend: claude-code Agent (general-purpose, instance a4687fff424e113a0)
- Issue: "S1: PYTHONUTF8=1 措辞 required vs README recommended 不一致；S2: smoke task 遗留建议注明可安全清理"（均为 suggestion，非 blocking）
- Issue 归因（reviewer 判定）: plan_defect（suggestion 口径）
- plan_amendment_required: false
- Approach: S1 改为 strongly recommended + 乱码后果说明；S2 在 Step 6.3 追加一句可安全清理
- Diff: inline（INSTALL.md L118、L179）
- R2 verdict: Accepted（orchestrator 确定性验收；最终产物交盲审独立复核）

## Blind recheck attempt · BS1+BS2（盲审 suggestion，非阻断）
- source: blind_recheck
- reviewer_backend: opencode (deepseek/deepseek-v4-pro)
- executor_backend: claude-code Agent (general-purpose, instance acd843af60d670f3f)
- Issue: "BS1: Step 6 将 uiautomation 描述为 optional dependency，但 pyproject.toml 将其列在主 dependencies……给读者/agent 造成依赖关系可选的错误印象；BS2: Live client check 未标注如何将 start_task 返回值传递给后续调用"（均为 suggestion）
- Issue 归因: plan_defect
- **[Orchestrator Detection]** 归因说明：盲审 suggestion 无 blocking 归因义务（pending 协议仅约束 blocking findings）；此处为起草期措辞缺陷，orchestrator 落定为 plan_defect，无跨轮 pending 存活。
- plan_amendment_required: false
- Approach: BS1 改写为 "regular dependency…only if that package failed to install"；BS2 追加 task_id 传递说明一句
- Diff: inline（INSTALL.md Step 6.1 / Step 6.3）
- verdict: Accepted（orchestrator 确定性验收：executor 回报 diff 逐字核对 + 全文无 "optional dependency" 残留 + LF 保持）
