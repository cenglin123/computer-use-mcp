---
type: retrospective
object_slug: 20260908-computer-use-codex-governance
generated_at: 2026-09-08T09:35:00+08:00
---

# Retrospective · 20260908-computer-use-codex-governance

## 1. 结束模式

收敛（终止-a 语义：Round 9 fresh reviewer verdict = 可执行、零阻断；第三次盲审亦为可执行）。外层预算扩展 1 轮由用户原话“追加吧”授权，关联 BLOCK decision `8d491c85fb39`；扩展只把 outer ceiling 从 8 提升到 9。

terminal decision 由 `finish` 依据最后一个 reviewer terminal 生成并回填；终局值为 `可执行`。

## 2. 阻断轨迹

R1=4 → R2=1 → R3=0 → Blind-1=4 → R4=2 → R5=1 → R6=0 → Blind-2=5 → R7=3 → R8=1 → Blind-3=0 → R9=0，整体非单调但每次修订后归零。

## 3. Antipattern 巡查

| Round | 类型 | 对象 | 触发结果 |
|-------|------|------|---------|
| R1–R9 | orchestrator_self_review | Round 4 reservation 在 reviewer 完成后延迟登记，导致终局排序短暂异常 | 已补齐 register/terminal 证据；追加一轮 fresh reviewer 修复终局 owner，影响如实保留 |
| Blind 1–3 | none_detected | — | — |

## 4. Executor 路径依赖评估

计划阶段未由 Orchestrator 直接修改产品代码；所有计划修订由当前编排器完成并由独立 fresh/blank-slate reviewer 复核。落地阶段由 fresh-context Plan-Execution executor 执行，执行者按收敛计划改动并运行验收命令；设计审查提出的三个文案/入口对齐项随后由独立 alignment executor 补齐。

## 5. Reviewer 间 Verdict 分歧分布

| 轮次 | Verdict | 阻断数 | 归因分布 |
|------|---------|--------|---------|
| R1 | 阻断需修复 | 4 | plan_defect ×4 |
| R2 | 阻断需修复 | 1 | plan_defect ×1 |
| R3 | 可执行 | 0 | — |
| Blind 1 | 阻断需修复 | 4 | plan_defect ×4 |
| R4 | 阻断需修复 | 2 | plan_defect ×2 |
| R5 | 阻断需修复 | 1 | plan_defect ×1 |
| R6 | 可执行 | 0 | — |
| Blind 2 | 阻断需修复 | 5 | plan_defect ×5 |
| R7 | 阻断需修复 | 3 | plan_defect ×3 |
| R8 | 阻断需修复 | 1 | plan_defect ×1 |
| Blind 3 | 可执行 | 0 | — |
| R9 | 可执行 | 0 | — |

没有 reviewer 对已确认事实提出 overturn；阻断主要集中在契约边界、所有权传播、回滚语义和测试收集隔离。

## 6. 降级影响评估

本轮 reviewer 使用 Codex auditable-only 通道，没有可阻断的宿主 hook；预算约束由 `orchest.py` 和人工 gate 记录承担。一次延迟 register 属于编排证据时序错误，已通过补登记、用户授权的扩展和终局 fresh reviewer 补偿；不把该过程误报为产品验证。

## 7. 经验教训

1. Computer-use 的高价值改进必须同时覆盖返回内容、Agent-facing skill、运行时安全链和测试入口；只改 MCP schema 会留下旧工作流诱导。
2. `snapshot_id` 的安全性来自 owner、TTL、有界容量和 live identity 匹配的组合，单个 UID 或句柄字段不足以形成可审计保证。
3. inline 图像预算是事务：编码、大小检查、reserve、响应组装和 token rollback 必须有明确顺序。
4. 真实桌面测试必须在 collection-time 隔离，运行时 skip 不能阻止默认 `--collect-only` 看到这些测试。
5. gate reservation 应在 reviewer 返回后立即登记；延迟登记会改变事件序并干扰终局 owner 选择。

## 8. 后续建议

- 落地后运行受影响测试、完整默认测试和显式 manual 套件；将桌面截图失败与代码回归分开报告。
- 设计审查重点关注 snapshot 注册表的并发淘汰、任务生命周期结束时的清理策略，以及全局 skill 副本的可观测校验。
- 如果后续出现跨进程或多 worker 需求，再单独评估持久化句柄协议；本轮不扩大到跨进程信任。

## 9. Round 0 合同谈判评估

| 维度 | 评估 |
|------|------|
| 是否启用 | 否（计划已包含逐文件契约、错误码和验收条件；本轮直接进入多轮独立审查） |
| contract 是否减少预期错位 | N/A |
| contract_amendment 触发次数 | 0 |
| contract 与 plan 的同步性 | N/A |

## 10. Rubrics 评估

使用 Correctness、Completeness、Consistency、Maintainability 四个代码/计划交集维度；所有阻断均归 plan_defect，未触发 rubric_gap。

## 11. 盲审复核

```yaml
blind_recheck:
  status: pass
  traces_reported: 0
  rounds_used: 3
  findings_count: 0
  escalated_to_main_loop: false
```

第三次盲审在最终计划修订后通过；前两次盲审的阻断均已回流主循环并由后续 reviewer 验证。

## 12. Suggestion 处置总表

| 来源 | 内容 | 处置 |
|------|------|---------|
| Blind 3 | 增加 runner final_state owner 回归测试并固定 snapshot_id 位置 | 采纳：写入 runner/test/API 计划契约 |
| Blind 3 | 增加外层/嵌套 batch ImageContent 断言与响应示例 | 采纳：写入 mcp/test/api 计划契约 |
| R9 | 全局 skill 副本增加内容或哈希核对 | 采纳：写入验收标准与同步步骤 |

## 13. 追踪机制执行成本评估

rule_frequency 等治理记录每轮约需一次状态核对；本轮追踪了边界、审查、预算和盲审等规则，成本相对于发现 schema/ownership 漏洞可接受，继续保留。

## 预算数据

| 阶段 | 轮数/额度 | agent 数 | 关键产出 |
|------|-----------|----------|---------|
| 外层 reviewer | 9 / ceiling 9 | 9 | 5 次通过、4 次阻断修订 |
| 盲审 reviewer | 3 / ceiling 3 | 3 | 第三次通过，前两次发现阻断 |
| 预算扩展 | outer 8→9 | 用户授权 1 次 | 关联 BLOCK `8d491c85fb39` |

## 落地执行

- status: completed
- executor_instance_id: /root/plan_executor
- executor_changed_paths: 23 个计划内文件级条目；报告与实际改动清单一致。
- validation: 受影响测试 312 passed；默认测试 619 passed；随后加入对齐回归后完整默认测试 620 passed，显式 manual 套件在无环境开关时 4 skipped。

## 对齐执行

- status: completed
- executor_instance_id: /root/alignment_executor
- executor_changed_paths: `computer_use/guidance.py`、`docs/agent-usage.md`、`.agents/examples/clients/agent-prompt.md`、`computer_use/mcp_server.py`、`tests/test_batch_snapshot_handle.py`、`tests/manual/test_mcp_server_smoke.py`、`docs/audit-checklist.md`。
- validation: 对齐项专项测试 16 passed；技能仓库副本、项目 `.agents` 副本和全局副本 SHA-256 一致；文案统一采用像素中心映射公式。

## 14. 设计审查与用户处置

设计审查 reviewer `/root/design_reviewer` 发现三类非阻断长期风险：注册表缺少字节预算和 in-flight lease 语义；nullable owner 可能掩盖新入口的传播遗漏；inline reservation 对进程崩溃/取消后的恢复与幂等未定义。另发现 guidance.py、fallback 文档和 pytest 配置权威源需要后续统一。

用户已授权“追加吧”并要求执行当前计划；本次落地严格按已收敛契约推进，上述设计审查建议记录为后续演进项，不在本轮扩大范围。

design_review:
  status: completed
  reviewer_instance_id: /root/design_reviewer
  report: design-review.md
  user_disposition: proceed_with_current_plan; defer_long_term_items
terminal_decision_event_id: cbe103d6-0baa-4fe5-8a80-ca4971be9434
terminal_decision_value: 可执行
