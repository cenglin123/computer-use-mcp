---
round: 5
reviewer_backend: codex
generated_at: 2026-09-08T08:22:55.787537+00:00
invocation_id: cc54a293-7901-453e-9d98-68364f5241a7
reservation_id: 4c0d517fd1f6
reviewer_instance_id: /root/plan_reviewer_r5
verdict: 阻断需修复
---
# (skeleton)

## Reviewer 完整输出

```yaml
round: 5
verdict: 阻断需修复
deterministic_check: skipped
deterministic_check_skip_reason: "当前轮审查的是尚未实施的计划；运行现有 pytest 只能验证基线代码，不能验证本计划契约"
blocking_issues:
  - id: 1
    description: "计划的验收标准要求拒绝“全字段相同替换”，但句柄记录仅包含 snapshot、owner_task_id、scope、时间字段，以及 native_handle、process_id、runtime_id 和语义字段；当替换控件的这些可观察字段全部相同时，live snapshot 无法区分原控件与替换控件，当前匹配算法会接受它并可能执行点击。必须新增可验证的控件实例代际或底层提供者身份锚点并定义其生命周期与匹配方式，或者明确将不可观测的全字段相同替换排除在保证范围之外并修改对应验收测试。"
    attribution: plan_defect
    severity: architectural
    plan_amendment_required: true
    location: "computer_use/snapshot.py 的句柄身份与 live snapshot 匹配；验收标准中的“全字段相同替换”"
    rubric_gap: false
suggestion_issues:
  - description: "同一进程的多个 UIA 控件可能共享 native_handle；计划虽然固定了 native_handle+process_id 到 RuntimeId 的顺序，但没有规定重复 native_handle 时如何形成候选集、如何用 RuntimeId 消歧，以及多候选时是否统一返回 stale_uid。应补充该确定性规则和测试。"
  - description: "计划应明确 owner_task_id/is_standalone 如何从 mcp_server 传入 snapshot 模块，并覆盖 composite.py、batch 内部 capture_snapshot 等直接调用路径，避免显式任务创建的快照意外登记为 unbound。"
antipattern_observations: []
contract_amendment_required: false
```

## Orchestrator 处理记录

- **[Orchestrator Detection]** Round 5 发现“全字段相同替换”属于不可观测状态，计划必须收窄保证范围并补充重复 handle、owner 传播细节。
