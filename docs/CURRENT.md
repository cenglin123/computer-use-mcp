# 当前任务状态

> 只记录"此刻在做什么、做到哪了、下一步是什么"，不做历史累积。
> 任务完成后清空或覆盖。复杂任务请指向 `docs/plans/active/` 中的详细计划。

## 当前任务

**MCP 自动更新 · 已完成**（2026-07-17）：

- 新增 `computer_use/mcp_server_auto.py`：每次启动时检查 GitHub 是否有新 commit，自动拉取、重装并同步 SKILL；失败时回退到当前已安装 server 版本。
- `AGENTS.md` / `INSTALL.md` 已增加手动更新与自动更新两种模式的说明，后续 agent 接手时无需反复询问用户。
- 全量测试通过（508 passed，3 skipped）。

**第二阶段 backlog**（未开始，按用户反馈数据决定优先级）：

1. PyPI 发布：包名 `computer-use-mcp`、`[project.scripts]` 入口、pyproject 元数据补全
2. `install-skill` / `init-config` CLI 子命令（SKILL.md 作为 package data，脱离仓库可装）
3. GitHub Actions：`ci.yml`（windows pytest）+ `release.yml`（tag → build → PyPI Trusted Publishing → Release）
4. MCP Registry / Smithery 等目录站登记
5. `doctor` 加 opt-in 版本落后提醒（对比 GitHub Releases latest）
