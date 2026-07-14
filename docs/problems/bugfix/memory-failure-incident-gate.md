---
id: bugfix-memory-failure-incident-gate
type: bugfix
title: 普通失败被过度沉淀为 incident
status: fixed
severity: high
scope: [memory, curation]
modules: [computer_use.curation.core, computer_use.memory]
tags: [incident, dead-loop, evidence, interruption]
symptoms:
  - 任意 outcome=failed 都会形成 incident candidate
error_signatures: [failed outcome bypasses evidence gate]
related_files: [computer_use/curation/core.py, computer_use/memory.py, tests/test_curation_core.py, tests/test_memory.py]
verification:
  level: automated
  kind: regression-test
  path: tests/test_curation_core.py
  command: .\.venv\Scripts\python.exe -m pytest tests/test_curation_core.py tests/test_memory.py -v
created_at: 2026-07-14
updated_at: 2026-07-14
---

# 普通失败被过度沉淀为 incident

## 现在的行为

原始或无 trace 证据先跳过；完整成功优先形成 workflow。incident 只接受调用方明确且有证据的 dead loop、四字段齐全的闭合片段、异步复盘识别的 suspected dead loop，或同一错误类型至少出现三次。普通单次 failed、cancel 和 manual 均不沉淀。

## 原因是什么

门控条件把 `outcome == failed` 与 dead loop、闭合片段并列，导致一次偶发失败也绕过证据质量要求。

## 怎么修复的

把门控改为有优先级的互斥分支，并由异步 trace review 只在重试数或同类错误数达到三次时补充 suspected dead loop；suspected 候选保持较低置信度。

## 验证结果

回归验证单次失败跳过、三次同类错误形成 incident、明确 dead loop 生效、闭合片段生效，以及普通 enrichment 不猜测 dead loop；全量结果为 `497 passed, 3 skipped`。

## 风险和后续

三次是保守的确定性基线。不同工具的失败密度可能不同，后续应以真实 trace 分布评估漏报与误报，而不是仅凭主观调整。

本文 `status: fixed` 仅表示本项缺陷已修复；原总计划仍未验收的冷启动 degraded 与检索质量量化见[自动复盘与任务记忆闭环计划](../../plans/completed/20260713-automatic-retrospective-memory-loop.md)。
