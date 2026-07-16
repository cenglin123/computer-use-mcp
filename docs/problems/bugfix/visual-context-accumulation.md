---
id: bugfix-visual-context-accumulation
type: bugfix
title: 长时 GUI 会话中的视觉上下文累积
status: fixed
severity: high
scope:
  - mcp
  - agent-context
modules:
  - screenshot
  - task-session
  - review
tags:
  - screenshot
  - context-budget
  - latency
  - regression
symptoms:
  - 长时执行中截图越多，后续对话越慢
  - 全量 task 复盘可能返回数万 token
related_files:
  - computer_use/task_session.py
  - computer_use/mcp_server.py
  - computer_use/review.py
  - tests/test_task_session.py
  - tests/test_mcp_server.py
  - tests/test_review.py
verification:
  level: automated
  kind: regression-test
  path: tests/test_task_session.py
  command: python -m pytest tests/ -v
created_at: 2026-07-17
updated_at: 2026-07-17
---

# 长时 GUI 会话中的视觉上下文累积

## 现在的行为

修复前，显式 task 可以无限次通过 `screenshot(include_image=true)` 向宿主对话返回图片；长任务复盘若调用 `review_task_session(detail=true)`，还会一次展开所有 trace 的全部步骤。已观察到一个 56 条 trace、171 个步骤的任务复盘产生约 5 万 token，且随着截图累积，宿主对话的响应延迟持续升高。

## 预期的行为

MCP 自身应限制一个显式 task 能返回的内联图片数量，同时不妨碍截图落盘、sidecar 和 trace 证据生成。长任务复盘应能只返回汇总数据。系统还必须如实声明：MCP 无法删除宿主已经保留的历史图片，也无法限制宿主直接读取本地图片。

## 复现方式

1. 创建显式 task。
2. 连续四次调用 `screenshot(include_image=true, task_id=...)`。
3. 修复前四次都会返回 `ImageContent`；随后继续执行并重复读取截图，宿主上下文持续增长。
4. 对包含大量 trace 的 task 调用 `review_task_session(detail=true)`，会展开全部步骤。

## 原因是什么

截图路径只有单张图片的编码大小门控，没有跨调用、跨进程持久化的 task 级计数。复盘 API 也只有“是否展开每条 trace 的步骤”这一开关，没有“完全省略逐 trace 数据”的聚合模式。更上层的宿主对话历史不归 MCP 管理，因此不能通过服务器端删除旧图片解决。

## 怎么修复的

- 为显式 task 在 task 目录内快照内联图片上限，默认 3 张。
- 图片编码和大小检查成功后，通过排他创建 slot 文件原子预留名额；并发调用和多进程不能突破上限。编码失败或载荷过大不消耗名额。
- 超限时截图仍成功落盘，文本结果稳定返回 `context_budget_exhausted` 和数字化 `visual_context` 状态。
- 独立调用保持原行为；旧显式 task 升级后按当前配置惰性创建预算，从零计数。
- 新增 `review_task_session(summary_only=true)`，省略 `traces`，保留计数、耗时和复盘失败分布。
- 更新分发 schema 与 Skill，使长任务先取聚合复盘，只对少数关键 trace 展开详情。

## 验证结果

自动化覆盖默认值与非法配置回退、第四张图片降级、编码失败和超大载荷不占名额、并发原子性、跨读取持久化、task 间隔离、旧 task 迁移、独立调用兼容，以及 summary-only 的空任务、缺失或损坏 trace、`detail=true` 优先级和 MCP 分发。最终验证命令为 `python -m pytest tests/ -v`，结果为 518 passed、3 skipped。

## 风险和后续

该修复只约束 MCP 返回的 `ImageContent`。宿主直接使用 `view_image` / `ReadMediaFile` 读取截图仍会绕过预算，已经进入宿主历史的图片也不会被释放。真正按内容相关性回收历史图片需要宿主客户端提供上下文压缩或媒体引用生命周期 API；在此之前，应通过路径索引、裁剪和新会话控制累积。
