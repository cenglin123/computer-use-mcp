---
id: bugfix-audit-memory-directory-typo
type: bugfix
title: 记忆审计误读 .agent 路径导致检查被静默跳过
status: fixed
severity: medium
scope:
  - audit
  - memory
modules:
  - scripts.audit
tags:
  - audit
  - memory
  - path
symptoms:
  - 项目已有 .agents/memory/MEMORY.md，但 audit memory 仍报告未启用并跳过
  - 使用 Python 标准库 sqlite3 时，文档审计误报缺少 SQLite 清单依赖
error_signatures:
  - No .agents/memory/ directory (small project or not enabled)
related_files:
  - scripts/audit.py
  - tests/test_audit_memory.py
verification:
  level: automated
  kind: unit-test
  path: tests/test_audit_memory.py
  command: pytest tests/test_audit_memory.py -v
created_at: 2026-07-14
updated_at: 2026-07-14
---

# 记忆审计误读 .agent 路径导致检查被静默跳过

## 现在的行为

仓库已经存在 `.agents/memory/MEMORY.md`，但记忆专项审计仍把该项目识别成“未启用记忆的小项目”，因此 MEMORY 文件缺失、空文件、死链接和 AGENTS 指针漂移都不会被检查。

## 预期的行为

审计应读取项目约定的 `.agents/memory/` 目录。目录存在时必须实际检查 MEMORY.md 及其入口链接；只有该目录确实不存在时才允许跳过。

## 复现方式

1. 创建 `.agents/memory/MEMORY.md` 和指向它的 `AGENTS.md`。
2. 运行 `python scripts/audit.py memory`。
3. 修复前观察到审计报告目录不存在并跳过。

## 原因是什么

`_check_memory()` 的实现使用了单数路径 `.agent/memory`，而日志文案、项目规范和实际目录都使用复数 `.agents/memory`。因为不存在目录被定义为合法跳过条件，这个拼写错误没有抛异常，而是形成静默漏检。

## 怎么修复的

- 将审计根路径修正为 `.agents/memory`。
- 增加最小仓库 fixture，断言存在有效记忆结构时返回 `ok`，防止路径再次漂移。
- SQLite 漂移检查允许以源码中的 `import sqlite3` 作为标准库实现证据，不要求在依赖清单中声明标准库。

## 验证结果

自动化验证命令：

```powershell
pytest tests/test_audit_memory.py -v
```

## 风险和后续

修复只改变此前被错误跳过的审计分支，不修改记忆内容。已有 MEMORY 问题可能在下一次审计时首次显现，这是恢复检查能力后的预期结果。
