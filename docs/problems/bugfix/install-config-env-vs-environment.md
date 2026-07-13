---
id: bugfix-install-config-env-vs-environment
type: bugfix
title: OpenCode MCP 配置示例误用 env 导致配置被静默忽略
status: fixed
severity: high
scope:
  - docs
  - distribution
modules:
  - README.md
  - docs/postmortem-install.md
tags:
  - mcp
  - opencode
  - config
  - schema
  - env
  - environment
  - additionalProperties
  - silent-ignore
symptoms:
  - OpenCode 日志持续报 Ignoring MCP config entry without type
  - doctor 自检通过但 MCP 客户端无法调用 computer-use 工具
  - 修改 command 格式多次仍无法生效
error_signatures:
  - Ignoring MCP config entry without type
  - additionalProperties: false
related_files:
  - README.md
  - docs/problems/bugfix/install-config-env-vs-environment.md
  - tests/test_distribution_readiness.py
verification:
  level: automated
  kind: regression-test
  path: tests/test_distribution_readiness.py
  command: .\.venv\Scripts\python.exe -m pytest tests/test_distribution_readiness.py -v
created_at: 2026-07-13
updated_at: 2026-07-13
---

# OpenCode MCP 配置示例误用 env 导致配置被静默忽略

## 现在的行为

README.md 中 OpenCode 配置示例使用 `"env"` 字段传递环境变量：

```json
{
  "mcp": {
    "computer-use": {
      "command": ["D:\\path\\to\\.venv\\Scripts\\python.exe", "-m", "computer_use.mcp_server"],
      "env": { "PYTHONUTF8": "1" },
      "enabled": true,
      "type": "local"
    }
  }
}
```

OpenCode 的 `McpLocalConfig` schema 要求环境变量字段名为 `"environment"`，且 `additionalProperties: false`。由于 `"env"` 不是合法字段，整条 `computer-use` MCP 配置被静默忽略，OpenCode 日志持续报 `Ignoring MCP config entry without type`。

doctor 自检和 smoke 测试均无法发现该问题：它们只验证 server 本身，不验证 MCP 客户端是否成功加载配置。

## 预期的行为

README.md 示例应与 OpenCode schema 严格一致，使用 `"environment"` 字段，确保用户复制粘贴后 MCP 客户端能正确加载并启用 computer-use server。

## 复现方式

1. 按 README.md 中 OpenCode 示例在 `~/.config/opencode/opencode.json` 写入配置。
2. 启动 OpenCode，加载 MCP 配置。
3. 查看 OpenCode 日志，发现 `Ignoring MCP config entry without type`。
4. 尝试调用任意 computer-use 工具，客户端提示无该工具。

该问题可稳定复现；根因是配置字段名与 schema 不匹配。

## 原因是什么

OpenCode `McpLocalConfig` schema 定义如下关键约束：

- `properties` 中包含 `environment`，而不包含 `env`。
- `additionalProperties: false` 拒绝任何未声明字段。

当 JSON 对象中存在 `"env"` 时，schema 校验失败，解析后的配置对象丢失 `type` 字段（连带整个 entry 被忽略），因此日志显示 `Ignoring MCP config entry without type`。同时，`doctor` 和 smoke 测试只验证 server 进程，不验证客户端配置，导致问题被掩盖。

## 怎么修复的

- 将 `README.md` 中 OpenCode 示例的 `"env"` 改为 `"environment"`。
- 将原 `docs/postmortem-install.md` 归档为 `docs/problems/bugfix/install-config-env-vs-environment.md`，按 bugfix 文档规范补充 front matter 与七个固定章节。
- 在 `tests/test_distribution_readiness.py` 新增回归测试，确保 README.md 中 OpenCode 配置示例不出现 `"env"` 且包含正确的 `"environment"` 字段。
- 更新 `STRUCTURE.md` 索引，指向新的 bugfix 文档。

## 验证结果

已执行以下自动化验证：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_distribution_readiness.py -v
```

结果：包含新增回归测试在内的相关测试全部通过。

同时执行完整测试套件：

```powershell
.\.venv\Scripts\python.exe -m pytest tests/ -v -m "not manual"
```

结果：431 passed，3 deselected。

## 风险和后续

- 其他 MCP 客户端（如 Codex、Claude Code）的配置字段名与 OpenCode 不同；README 已分别给出示例，无需统一。
- 后续新增客户端配置示例时，需先确认目标客户端 schema 的合法字段名，避免再次误用。
- 当前回归测试仅覆盖 OpenCode 示例；若未来增加其他客户端的 JSON 示例，可扩展同一测试文件。
