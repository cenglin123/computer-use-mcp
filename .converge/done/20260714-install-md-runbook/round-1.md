---
round: 1
reviewer_backend: opencode
reviewer_instance_id: opencode:install-md-r1c
generated_at: 2026-07-15T00:40:00+08:00
---

# Round 1 · 20260714-install-md-runbook

## Reviewer 完整输出
# Round 1 Review Report — INSTALL.md

```yaml
round: 1
verdict: 阻断需修复
deterministic_check: skipped
deterministic_check_skip_reason: "orchestrator 禁止本轮运行外部命令（上轮挂起残差）"
blocking_issues:
  - id: 1
    description: |
      Step 5 Verify 命令使用裸 `python` 而非 `.\.venv\Scripts\python.exe`。
      产物中 Step 0/1/2/3/4/5（主命令）/6/7 所有涉及 Python 的命令均显式使用
      `.\.venv\Scripts\python.exe`，唯独 Step 5 Verify 写成 `python -c "import hashlib,..."`。
      这是全文唯一的裸 `python` 调用。agent 执行安装是概率性生成过程（brief 原话），
      步间不一致会给 agent 制造歧义决策点：是沿用前文的 venv Python 还是切到系统 Python？
      若 agent 选了系统 Python 且系统 Python 版本/path 不同，Verify 可能报错，
      触发 On failure 分支导致安装中断。修复方案：将 Step 5 Verify 的 `python` 替换为
      `.\.venv\Scripts\python.exe`，与其他步骤保持一致。
    attribution: plan_defect
    severity: implementation
    plan_amendment_required: false
    location: "Step 5 — Install the SKILL globally → Verify 命令（第 153 行）"
suggestion_issues:
  - description: |
      README.md Tools Overview 表格列出 35 个工具（5+2+8+3+2+5+3+2+2），
      但多处声称 "42 deterministic tools" / "42 tools"。
      缺失的 7 个工具可能是 batch/run_task_plan 内嵌套调用的 canonical 名称，
      或是未列入表格的维护类工具。这不是 INSTALL.md 的问题，但 INSTALL.md Step 6
      引用了 README 作为锚点，agent 若交叉核对工具数可能产生困惑。
    location: "README.md Tools Overview 表格（非 INSTALL.md 本体）"
  - description: |
      Step 4 Verify 的 smoke 命令较长且含 PowerShell 路径转义，
      对不熟悉 argparse REMAINDER 行为的 agent 可能产生解析困惑。
      可考虑在注释中说明 `--args` 之后的所有内容会作为 server 启动参数透传。
    location: "Step 4 — Register with the user's MCP client → Verify（第 127 行）"
antipattern_observations:
  - type: iterative_sediment
    evidence: |
      Step 5 Verify 与 Step 5 主命令使用不同的 Python 引用约定。
      主命令用 `.\.venv\Scripts\python.exe scripts\sync_global_skill.py`，
      紧接的 Verify 却用 `python -c "import hashlib,..."`。
      这种步内不一致是典型的多轮修订残渣：主命令从早期版本沿袭了完整路径，
      Verify 可能在后续轮次被简化时漏掉了统一。
```

## 执行证据

### 实际读取的文件清单

| 序号 | 文件路径 | 读取目的 |
|------|----------|----------|
| 1 | `C:\Project\computer-use-mcp\INSTALL.md` | 被审产物 |
| 2 | `C:\Project\computer-use-mcp\.converge\tmp\install-md-brief.md` | 设计意图简报 |
| 3 | `C:\Project\computer-use-mcp\README.md` | 核验文档锚点与 MCP 客户端配置示例 |
| 4 | `C:\Project\computer-use-mcp\docs\deployment.md` | 核验安装流程既有描述 |
| 5 | `C:\Project\computer-use-mcp\pyproject.toml` | 核验 Python 版本要求、依赖、入口 |
| 6 | `C:\Project\computer-use-mcp\scripts\sync_global_skill.py` | 核验 Step 5 脚本行为（目标目录、复制逻辑） |
| 7 | `C:\Project\computer-use-mcp\tools\smoke_mcp_client.py` | 核验 Step 4 smoke 测试行为 |
| 8 | `C:\Project\computer-use-mcp\config.example.yaml` | 核验 Step 3 配置模板 |
| 9 | `C:\Project\computer-use-mcp\docs\pitfalls.md` | 核验 Step 4 Known trap 引用 |
| 10 | `C:\Project\computer-use-mcp\computer_use\doctor.py` | 核验 Step 6 doctor 输出结构与 warning 行为 |

### 报告写入路径

`C:\Project\computer-use-mcp\.converge\tmp\r1-report.md`

## 核验摘要（事实核验通过的关键主张）

| 产物主张 | 核验源 | 结果 |
|----------|--------|------|
| Python ≥ 3.11 | `pyproject.toml:9` → `requires-python = ">=3.11"` | ✓ |
| 启动方式 `-m computer_use.mcp_server` | `pyproject.toml` 无 `[project.scripts]`；README 一致 | ✓ |
| `sync_global_skill.py` 总是复制到 `~/.agents/skills/`，仅在已存在时更新 `~/.claude/skills/` | `sync_global_skill.py:27-33` | ✓ |
| 复制而非符号链接 | `sync_global_skill.py:42` → `shutil.copyfile` | ✓ |
| `smoke_mcp_client.py` 只读协议 smoke（tools/list、prompts/list、get_monitors） | `smoke_mcp_client.py:108-123` | ✓ |
| doctor 输出 JSON，顶层 `status` 为 `ok\|failed` | `doctor.py:79-81` | ✓ |
| `model_capability` 恒为 warning | `doctor.py:71-77` | ✓ |
| `uiautomation` 缺依赖时为 warning | `doctor.py:37-43`（`warning=True`） | ✓ |
| OpenCode 配置字段为 `environment` 非 `env` | README:29 | ✓ |
| 不覆盖已有 `config.yaml` | INSTALL.md:99 | ✓ |
| 文档锚点 `README.md → "Register with an MCP Client"` 存在 | README:22 `## Register with an MCP Client` | ✓ |
| `CHANGELOG.md` 存在 | glob 确认 | ✓ |
| `docs/pitfalls.md` 存在 | 已读取 | ✓ |
| Step 6 live check 五步序列与 deployment.md 一致 | deployment.md:94-100 | ✓ |
| Uninstall 覆盖四个清理目标 | INSTALL.md:206-210 | ✓ |

## Orchestrator 处理记录

- **[Orchestrator Detection]** M-6 信息源核对：blocking #1 事实前提（Step 5 Verify 为全文唯一裸 `python` 调用）与产物原文一致，无信息源不忠实，接受。
- **[Orchestrator Detection]** Spawn 真实性：R1 经历 3 次尝试——尝试 1（PowerShell 被 harness 转后台）模型端静默停滞 >40min 无产物，终止并 settle failed；尝试 2（显式后台）被 harness 后台通道 kill（OCSR 已知陷阱），settle failed；尝试 3（Bash 前台）成功。reviewer_backend 如实记录为 opencode，非 orchestrator_self。
- **[Orchestrator Detection]** suggestion #1（README 工具计数 42 vs 表格 35）超出本收敛对象（INSTALL.md）范围，转入收敛后事项：README 接线时由 orchestrator 核实工具数并修正 README。不注入下轮。
- **[Orchestrator Detection]** suggestion #2（Step 4 smoke 命令 --args 透传语义注释）采纳，随 blocking #1 一并交 Executor。
- **[Orchestrator Detection]** antipattern_observations: iterative_sediment 证据实为单次起草的步内不一致而非多轮沉积（本产物 R1 前无修订轮次），观察保留但不计 confirmed。
- 决策：verdict=阻断需修复，severity=implementation → 评议模式内 Executor 修复，修复后 fresh reviewer 再走一轮。