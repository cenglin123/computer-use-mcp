# computer-use — STRUCTURE

> 本文件只做架构文档索引。协作规则和完工检查统一以 [AGENTS.md](AGENTS.md) 为准。

| 需要了解 | 文件 |
|---------|------|
| 安装/更新（agent 向 runbook） | [INSTALL.md](INSTALL.md) |
| 系统主线、设计决策 | [docs/overview.md](docs/overview.md) |
| MCP 工具约定 | [docs/api.md](docs/api.md) |
| 部署与配置 | [docs/deployment.md](docs/deployment.md) |
| Agent 使用指南 | [docs/agent-usage.md](docs/agent-usage.md) |
| Computer Use Skill | [skills/computer-use/](skills/computer-use/SKILL.md)（主 `SKILL.md` 入口索引 + 6 个主题引用文件；`.agents/skills/computer-use/` 是分发副本，整目录同步，测试保证不漂移）|
| 客户端配置示例 | [.agents/examples/clients/agent-prompt.md](.agents/examples/clients/agent-prompt.md) |
| 已知环境陷阱 | [docs/pitfalls.md](docs/pitfalls.md) |
| 运行时权限白名单设计 | [docs/plans/completed/runtime-permission-whitelist.md](docs/plans/completed/runtime-permission-whitelist.md) |
| 裁剪区域标注设计 | [docs/plans/completed/crop-region-annotation.md](docs/plans/completed/crop-region-annotation.md) |
| 统一视觉标注设计 | [docs/plans/completed/unified-visual-annotation.md](docs/plans/completed/unified-visual-annotation.md) |
| 自动复盘与任务记忆闭环 | [docs/plans/completed/20260713-automatic-retrospective-memory-loop.md](docs/plans/completed/20260713-automatic-retrospective-memory-loop.md) |
| 自动复盘记忆审计高风险修复 | [docs/plans/completed/20260714-memory-audit-remediation.md](docs/plans/completed/20260714-memory-audit-remediation.md) |
| SAP 快速路径设计 | [docs/plans/completed/cu-sap-fast-path-performance.md](docs/plans/completed/cu-sap-fast-path-performance.md) |
| 收敛记录 | `.converge/done/`（各计划评议-收敛-审查完整链路）|
| 本地配方（不追踪） | `docs/recipes/*.md`（`.gitignore` 排除，环境特定）|
| 配置与命令白名单修复 | [docs/problems/bugfix/config-command-allowlist.md](docs/problems/bugfix/config-command-allowlist.md) |
| 受控路径边界修复 | [docs/problems/bugfix/controlled-path-boundaries.md](docs/problems/bugfix/controlled-path-boundaries.md) |
| 输入与截图安全修复 | [docs/problems/bugfix/input-screenshot-safety.md](docs/problems/bugfix/input-screenshot-safety.md) |
| 任务调度与 trace 修复 | [docs/problems/bugfix/task-dispatch-trace-semantics.md](docs/problems/bugfix/task-dispatch-trace-semantics.md) |
| trace 脱敏与 fail-safe 修复 | [docs/problems/bugfix/trace-redaction-failsafe.md](docs/problems/bugfix/trace-redaction-failsafe.md) |
| batch 工具名与 trace 产物报告修复 | [docs/problems/bugfix/batch-tool-contract-and-artifact-reporting.md](docs/problems/bugfix/batch-tool-contract-and-artifact-reporting.md) |
| task_dir 配置加载修复 | [docs/problems/bugfix/task-dir-config-not-loaded.md](docs/problems/bugfix/task-dir-config-not-loaded.md) |
| 记忆审计目录拼写修复 | [docs/problems/bugfix/audit-memory-directory-typo.md](docs/problems/bugfix/audit-memory-directory-typo.md) |
| 记忆候选语义合并与人工晋升 | [docs/problems/bugfix/memory-candidate-semantic-merge.md](docs/problems/bugfix/memory-candidate-semantic-merge.md) |
| 记忆外发自由文本边界 | [docs/problems/bugfix/memory-free-text-privacy-boundary.md](docs/problems/bugfix/memory-free-text-privacy-boundary.md) |
| 失败事件沉淀门槛 | [docs/problems/bugfix/memory-failure-incident-gate.md](docs/problems/bugfix/memory-failure-incident-gate.md) |
| OpenCode MCP 环境字段修复 | [docs/problems/bugfix/install-config-env-vs-environment.md](docs/problems/bugfix/install-config-env-vs-environment.md) |
| 计划验收收口修复 | [docs/problems/bugfix/review-acceptance-hardening.md](docs/problems/bugfix/review-acceptance-hardening.md) |
| 长时视觉上下文累积修复 | [docs/problems/bugfix/visual-context-accumulation.md](docs/problems/bugfix/visual-context-accumulation.md) |
| 技能库论文参考 | [docs/refs/skillos-notes.md](docs/refs/skillos-notes.md) |
| 文档一致性审计 | [docs/audit-checklist.md](docs/audit-checklist.md) |
| 审计日志 | [docs/audit-log.md](docs/audit-log.md) |
| 当前任务状态 | [docs/CURRENT.md](docs/CURRENT.md) |
| 项目记忆索引 | [.agents/memory/MEMORY.md](.agents/memory/MEMORY.md) |
| 变更记录 | [CHANGELOG.md](CHANGELOG.md) |
