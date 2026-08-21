# 当前任务状态

> 只记录"此刻在做什么、做到哪了、下一步是什么"，不做历史累积。
> 任务完成后清空或覆盖。复杂任务请指向 `docs/plans/active/` 中的详细计划。

## 当前任务

无。浏览器任务路由提醒已完成并归档（[docs/plans/completed/20260821-browser-mcp-routing-hints.md](plans/completed/20260821-browser-mcp-routing-hints.md)），已在 opencode 实测生效：`instructions` 进入系统提示、浏览器任务路由到 playwright、浏览器原生 UI 任务正确落回 computer-use。

同批收口的既有改动：auto-update 超时与重试预算收紧（适配 MCP 客户端握手超时），配套把 `test_mcp_server_auto` 的两条用例按常量参数化。

**第二阶段 backlog**（未开始，按用户反馈数据决定优先级）：

1. PyPI 发布：包名 `computer-use-mcp`、`[project.scripts]` 入口、pyproject 元数据补全
2. `install-skill` / `init-config` CLI 子命令（SKILL.md 作为 package data，脱离仓库可装）
3. GitHub Actions：`ci.yml`（windows pytest）+ `release.yml`（tag → build → PyPI Trusted Publishing → Release）
4. MCP Registry / Smithery 等目录站登记
5. `doctor` 加 opt-in 版本落后提醒（对比 GitHub Releases latest）
