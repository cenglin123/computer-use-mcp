# 文档审计日志

## 2026-07-13

- 运行 `python scripts/audit.py check`：STRUCTURE.md 索引已补齐（新增 bugfix 归档与 refs 论文参考）；AGENTS.md 字数 423（上限 400），为历史既有警告，未在本次任务引入；memory 检查因 `audit.py` 内部路径写为 `.agent` 而 SKIP（非本次任务引入）。
- 运行 bugfix-doc 校验脚本（`verify_bugfix_doc`）：新归档的 `docs/problems/bugfix/install-config-env-vs-environment.md` 结构、front matter、必填章节、自动化验证命令均通过，错误数 0，警告数 0。
- 完整测试套件：432 passed，3 deselected（manual 测试）。
- 相关变更：README.md OpenCode 示例 `"env"` → `"environment"`；postmortem 归档为标准化 bugfix 文档；新增回归测试 `test_opencode_config_example_uses_environment_not_env`。

## 2026-06-14

- 运行 `python scripts/audit.py check`：仅 AGENTS.md 行数/字数接近上限（131/436），内容已精简，暂不下沉。
- 运行 `python scripts/agent_links.py check`：同步一致（copy 模式）。
- 新增/更新模块文档已反映在 `docs/api.md`、`docs/overview.md`、`docs/pitfalls.md`、`docs/audit-checklist.md`。
- CHANGELOG 已追加当天修复条目。
