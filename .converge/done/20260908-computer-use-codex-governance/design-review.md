---
type: design-review
object_slug: 20260908-computer-use-codex-governance
generated_at: 2026-09-08T09:42:00+08:00
reviewer_instance_id: /root/design_reviewer
---

```yaml
design_review:
  dimensions:
    - name: consistency
      status: concerns_found
      findings:
        - finding: 计划更新 workflows/tool-reference，却遗漏 computer_use/guidance.py、docs/agent-usage.md 和 .agents/examples/clients/agent-prompt.md fallback 入口；它们仍描述完整 snapshot、旧 UID 生命周期。
          location: computer_use/guidance.py；docs/agent-usage.md；.agents/examples/clients/agent-prompt.md
          impact: 不同客户端会收到相互矛盾的使用契约。
    - name: completeness
      status: concerns_found
      findings:
        - finding: reservation token 未定义进程崩溃、传输取消、半写入 slot 或重复请求的恢复与幂等语义。
          location: task_session reservation；mcp_server inline 出口
          impact: 未完成响应可能永久减少预算，重试可能重复计费。
        - finding: 全局 skill 校验未固定目标路径、命令和失败判定。
          location: skills/computer-use；scripts/sync_global_skill.py
          impact: 无法稳定证明实际加载的全局副本已更新。
        - finding: manual 测试未规定隔离 fixture 和目录级 marker 约束。
          location: tests/manual/conftest.py；manual screenshot smoke
          impact: 显式命令可能直接截取用户当前桌面。
    - name: maintainability
      status: concerns_found
      findings:
        - finding: owner_task_id=null 同时表示明确 unbound 和遗漏 owner 传播，新增入口容易静默降级。
          location: computer_use/snapshot.py owner 模型
          impact: 任务隔离依赖维护者遵守隐式约定。
        - finding: 仓库 skill、.agents 副本、全局副本没有单一可重复同步流程。
          location: skills/computer-use；.agents/skills/computer-use；scripts/sync_global_skill.py
          impact: 后续编辑可能造成长期行为漂移。
    - name: boundary_clarity
      status: concerns_found
      findings:
        - finding: 未定义 finish_task 后句柄是否立即失效、任务关闭与并发 live refresh 的交互。
          location: snapshot registry 生命周期
          impact: 关闭任务的句柄仍可能在 TTL 内可用。
        - finding: batch capture_snapshot 是否暴露 snapshot_id、嵌套 batch 的最终图像由谁请求尚未在当前实现中验证。
          location: _batch_tool；run_task_plan
          impact: 句柄和图像职责边界可能依赖实现选择。
    - name: residue_and_redundancy
      status: concerns_found
      findings:
        - finding: guidance.py 和 fallback 使用文档仍可能保留旧 UID 语义。
          location: computer_use/guidance.py；docs/agent-usage.md
          impact: 不支持 Skill 的客户端会继续使用过时流程。
    - name: portability
      status: concerns_found
      findings:
        - finding: pytest 配置同时存在 pytest.ini 和 pyproject.toml，计划未声明权威来源。
          location: pytest.ini；pyproject.toml
          impact: 不同 checkout 的 manual 隔离可能不一致。
    - name: scalability
      status: concerns_found
      findings:
        - finding: 64 条限制没有字节预算，且全局 LRU 可能驱逐其他 active task。
          location: computer_use/snapshot.py registry
          impact: 大快照占用内存，多任务下 stale_uid 可用性不可预测。
        - finding: lookup、TTL、LRU 和 live refresh 的原子边界未定义。
          location: snapshot registry threading.Lock
          impact: 慢 UIA 刷新可能阻塞注册或在刷新期间发生淘汰。
  highlights:
    - finding: registry 尚未定义 in-flight lease/原子刷新，也没有字节上限。
      why_it_matters: 多任务或慢 UIA 刷新会带来偶发 stale_uid 或吞吐下降。
      suggested_direction: 后续考虑明确事务边界、in-use pin/lease、公平配额和字节预算。
    - finding: nullable owner_task_id 把 unbound 与遗漏传播合并，且没有任务关闭失效语义。
      why_it_matters: 新入口遗漏一次参数就可能削弱隔离。
      suggested_direction: 后续考虑显式 caller scope/owner sentinel 与任务代际。
    - finding: inline budget token 只覆盖进程存活时的回滚。
      why_it_matters: 崩溃、取消或重试可能永久占用 slot。
      suggested_direction: 后续考虑 pending/committed/recovery 状态或可恢复租约。
```
