---
id: bugfix-memory-free-text-privacy-boundary
type: bugfix
title: 远程评估与仓库导出仍可能携带自由文本
status: fixed
severity: high
scope: [memory, privacy]
modules: [computer_use.curation.sanitize, scripts.curator]
tags: [privacy, llm, export, allowlist]
symptoms:
  - 路径脱敏后 goal 和 summary 仍会发送给远程 evaluator
  - 默认导出 diff 会复制 active 卡正文
error_signatures: [free text in evaluator payload, source card text in export diff]
related_files: [computer_use/curation/sanitize.py, scripts/curator.py, tests/test_curation_core.py, tests/test_curator.py]
verification:
  level: automated
  kind: regression-test
  path: tests/test_curation_core.py
  command: .\.venv\Scripts\python.exe -m pytest tests/test_curation_core.py tests/test_curator.py -v
created_at: 2026-07-14
updated_at: 2026-07-14
---

# 远程评估与仓库导出仍可能携带自由文本

## 现在的行为

远程 evaluator 只接收固定统计白名单；目标、摘要、闭合片段和步骤正文不会进入 payload。导出 proposal 默认只含卡 ID、类型、证据数、置信度和改写占位符，用户必须人工写入安全概括，并同时提供 `--privacy-reviewed --yes` 才能落盘。

## 原因是什么

递归 key/path 脱敏只能处理已知敏感字段和路径，不能证明普通字符串不含客户名、窗口文本或业务内容；导出侧也错误地把本地卡正文视为可直接进入仓库的安全文本。

## 怎么修复的

外发结构改为从空对象按字段白名单构建；仓库导出改为无源文本模板，并增加占位符替换和显式隐私确认两道门槛。原有 MEMORY 与源卡 hash 并发保护保持不变。

## 验证结果

回归把同一 secret 放入 goal、summary、segment、错误类型和未授权 process 字段，验证 payload 与默认 diff 均不包含该文本；缺少隐私确认或未替换占位符时拒绝写入。全量结果为 `497 passed, 3 skipped`。

## 风险和后续

错误类型和工具名属于受控结构化标识；若未来允许插件自定义这些值，应继续收紧为注册表 ID，不能退回任意错误消息。

本文 `status: fixed` 仅表示本项缺陷已修复；原总计划仍未验收的冷启动 degraded 与检索质量量化见[自动复盘与任务记忆闭环计划](../../plans/completed/20260713-automatic-retrospective-memory-loop.md)。
