# 当前任务状态

> 只记录"此刻在做什么、做到哪了、下一步是什么"，不做历史累积。
> 任务完成后清空或覆盖。复杂任务请指向 `docs/plans/active/` 中的详细计划。

## 当前任务

无。

**第二阶段 backlog**（未开始，按用户反馈数据决定优先级）：

1. PyPI 发布：包名 `computer-use-mcp`、`[project.scripts]` 入口、pyproject 元数据补全
2. `install-skill` / `init-config` CLI 子命令（SKILL.md 作为 package data，脱离仓库可装）
3. GitHub Actions：`ci.yml`（windows pytest）+ `release.yml`（tag → build → PyPI Trusted Publishing → Release）
4. MCP Registry / Smithery 等目录站登记
5. `doctor` 加 opt-in 版本落后提醒（对比 GitHub Releases latest）
