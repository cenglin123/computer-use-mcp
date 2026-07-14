---
id: bugfix-memory-candidate-semantic-merge
type: bugfix
title: 记忆候选语义合并与人工晋升缺失
status: fixed
severity: high
scope: [memory, curation]
modules: [computer_use.memory, scripts.curator]
tags: [memory, semantic-merge, promotion, audit]
symptoms:
  - 同义措辞因指纹不同生成平行 active 卡
  - 单条高价值候选没有人工晋升入口
error_signatures: [fingerprint-only merge, no manual promotion route]
related_files: [computer_use/memory.py, scripts/curator.py, tests/test_memory.py]
verification:
  level: automated
  kind: regression-test
  path: tests/test_memory.py
  command: .\.venv\Scripts\python.exe -m pytest tests/test_memory.py -v
created_at: 2026-07-14
updated_at: 2026-07-14
---

# 记忆候选语义合并与人工晋升缺失

## 现在的行为

候选先按精确指纹匹配，再用 CJK bigram/ASCII token Jaccard 分别比较情境和建议动作。同情境且动作相似才合并；动作处于模糊区时保持独立，明显矛盾时标记 active 为 contested。人工审阅可通过 `curator promote <candidate_id> --yes` 晋升单条候选，候选状态、证据 episode、晋升路线和审计事件完整保留。

## 原因是什么

原实现把包含生成文案的完整 fingerprint 当作唯一合并键。同一方法的轻微措辞变化会改变 fingerprint；同时自动双证据晋升是唯一入口，人工无法处理单条但高价值的证据。

## 怎么修复的

增加固定阈值的确定性关系分类和 active 复用逻辑；新增核心人工晋升函数与确认型 CLI。撤回或 superseded 卡仍阻止自动复活。

## 验证结果

回归覆盖同义合并、模糊隔离、矛盾 contested、撤回不复活和人工晋升审计链；全量结果为 `497 passed, 3 skipped`。

## 风险和后续

固定阈值是可解释的基线，不等价于通用语义模型；后续应以真实候选集测量误合并率再调整。

本文 `status: fixed` 仅表示本项缺陷已修复；原总计划仍未验收的冷启动 degraded 与检索质量量化见[自动复盘与任务记忆闭环计划](../../plans/completed/20260713-automatic-retrospective-memory-loop.md)。
