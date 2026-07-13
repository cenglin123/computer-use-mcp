# Computer-Use MCP 安装失败复盘

## 根因

OpenCode 的 `McpLocalConfig` schema 中 `additionalProperties: false`，而配置文件中使用了 `"env"` 字段（应为 `"environment"`），导致整条 `computer-use` MCP 配置被静默忽略。

## 配置差异

| 字段 | README 示例 | 实际写入 | 是否合规 |
|------|------------|---------|---------|
| `type` | `"local"` | `"local"` | 是 |
| `command` | `["python", "-m", "computer_use.mcp_server"]` | 同上 | 是 |
| `env` | 不存在 | `"env": { "PYTHONUTF8": "1" }` | **否** —— schema 中为 `environment` |

- OpenCode schema 定义：`McpLocalConfig.properties.environment`
- 写入时误用了 `env`，被 `additionalProperties: false` 拒绝

## 关键时间线

1. 配置文件已就绪，但使用了 `"env"` 而非 `"environment"`
2. `doctor` 自检通过、smoke 测试 42 工具全部响应正常
3. OpenCode 日志持续报 `Ignoring MCP config entry without type`（因字段不匹配，解析后的 config 缺少 `type`）
4. 多次切换 command 格式（数组/字符串、arg 独立/合并、斜杠方向）均无效
5. 查阅 schema 后发现 `additionalProperties: false`，确认字段名错误

## 修复

- 将 `README.md` 中 OpenCode 配置示例的 `"env"` 改为 `"environment"`。
- 修改后示例：
  ```json
  {
    "mcp": {
      "computer-use": {
        "command": ["D:\\path\\to\\.venv\\Scripts\\python.exe", "-m", "computer_use.mcp_server"],
        "environment": { "PYTHONUTF8": "1" },
        "enabled": true,
        "type": "local"
      }
    }
  }
  ```

## 教训

- 配置 schema 有 `additionalProperties: false` 时应严格对照 schema 核对字段名
- README 示例未必覆盖所有场景（示例中无 `env`/`environment`），需查阅 schema 确认
- 纯验证性质的 smoke 测试无法发现配置层面问题
