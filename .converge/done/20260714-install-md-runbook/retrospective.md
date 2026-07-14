---
type: retrospective
object_slug: 20260714-install-md-runbook
generated_at: 2026-07-15T01:10:00+08:00
---

# Retrospective · 20260714-install-md-runbook

## 1. 结束模式

收敛（终止-a 语义：R2 fresh reviewer verdict = 可执行、零阻断，盲审复核 pass）。
terminal decision：event id 41fafab0-bb96-422a-93aa-3a06a5e54d5d（reviewer-verdict, blank-slate recertification, verdict=可执行；supersedes 1ef923b2-3bca-4419-a150-a71331a9d646 = R2 fresh reviewer verdict=可执行）。
- terminal_decision_event_id: 41fafab0-bb96-422a-93aa-3a06a5e54d5d
- terminal_decision_value: 可执行

用户原始指令含执行意图（"收敛通过后剩下四项继续"），收敛后自主推进落地批次。

## 2. 阻断轨迹

R1=1 → R2=0，单调下降。盲审=0。

## 3. Antipattern 巡查

| Round | 类型 | 对象 | 触发结果 |
|-------|------|------|---------|
| 1 | iterative_sediment | INSTALL.md Step 5 Verify 步内不一致 | 观察保留但不计 confirmed——证据实为单次起草的不一致，产物 R1 前无修订轮次，不构成"多轮沉积" |
| 2 | （无，"none_detected" 空声明） | — | — |
| blind | （无） | — | — |

## 4. Executor 路径依赖评估

三次 Executor spawn（R1 blocking、R2 suggestions、盲审 suggestions）均为全新上下文 Claude Code Agent，
修复精准定位、无 minimum_patch / over_compromise / solution_anchoring 触发（R2 reviewer 对照 attempts.md 确认）。

## 5. Reviewer 间 Verdict 分歧分布

| 轮次 | Verdict | 阻断数 | 归因分布 |
|------|---------|--------|---------|
| R1 (mimo-v2.5-pro) | 阻断需修复 | 1 | plan_defect ×1 |
| R2 (mimo-v2.5-pro) | 可执行 | 0 | — |
| blind (deepseek-v4-pro) | 可执行 | 0 | — |

无分歧、无 overturn、无 Type O/R/F/S。

## 6. 降级影响评估

- **内环验收降级**：reviewer 后端 opencode run 为一次性投递、无 Continue 能力，内环验收按
  framework-adapters §A.2/§A.4 降级为 orchestrator 确定性验收。补偿：R2 fresh reviewer 对 R1 修复做了
  escalated 三态复查（resolved），盲审对最终产物做了独立复核——修复的独立验证链完整，对结论可靠性影响可忽略。
- **盲审后措辞修复**：BS1/BS2 两处单行措辞变更发生在盲审通过之后（盲审 suggestion 的处置），
  未再触发新一轮评审。理由：措辞级、机械可核验（executor diff 逐字核对 + 关键词全文扫描）。
  残余风险极低，但归档产物与盲审所见存在两行措辞差异——此处如实声明。

## 7. 经验教训

**机制层（OCSR × 本 harness，重要）**：
1. 本 harness（Claude Code 背景会话）的后台任务通道会 kill `opencode run` 进程（指纹：日志 0 字节 + 无产物），
   与 OCSR SKILL 陷阱清单记载一致；且前台工具调用有 10 分钟上限，而 MiMo reviewer 单轮实际耗时 ~20 分钟。
   **可靠派发模式 = `Start-Process` 完全脱离 harness 生命周期 + bash 文件观察器等产物落盘**。
2. 模型端静默停滞是真实故障模式（尝试 1：进程存活 40+ 分钟、零输出、无子进程）——观察器应同时监视
   产物文件与进程存活，超时阈值按模型实测耗时设定（MiMo ≈ 20-25 min/轮）。
3. 禁跑外部命令 + 纯读源文件核验的 reviewer prompt（尝试 3 起）既降低挂起面又不损失事实核验质量——
   本次全部三轮的事实核验都靠读源码完成，未运行任何仓库命令。

**对象层**：
4. 安装 runbook 的高价值审查维度被实证为"步间一致性"（R1 唯一 blocking 是裸 python vs venv python）
   和"文档措辞 vs 构建元数据事实"（盲审 BS1：optional dependency vs pyproject 主依赖）——
   两类都是机械可核验的一致性问题，适合列入未来同类文档的审查 checklist。
5. 异构 family 盲审有增量价值：deepseek 盲审发现了 mimo 两轮都未提出的 BS1（依赖语义误标）。

## 8. 后续建议

- 收敛后批次（已授权执行）：MIT LICENSE、README 接线（含工具计数 42 vs 35 核实修正、PYTHONUTF8 措辞对齐）、
  docs/deployment.md "可选依赖" 措辞修正（BS1 牵出）、v0.1.0 tag + GitHub Release、CHANGELOG、提交。
- OCSR SKILL 可考虑补充"harness 前台超时上限 < 单轮耗时"场景的 Start-Process 派发模式（本次实证）。

## 9. Round 0 合同谈判评估

| 维度 | 评估 |
|------|------|
| 是否启用 | 否（跳过理由：单文档 runbook，验收标准内建于文档结构且事实主张可机械核验） |
| contract 是否减少预期错位 | N/A |
| contract_amendment 触发次数 | 0 |
| contract 与 plan 的同步性 | N/A |

## 10. Rubrics 评估

未启用（无 contract）。rubric_gap 触发 0 次。

## 成本数据（估算）

| 阶段 | tokens | 时间 | agent 数 | 关键产出 |
|------|--------|------|----------|---------|
| R1 Reviewer (opencode/mimo, 3 次尝试) | ≈120K | ≈70min（含 2 次失败尝试等待） | 1（+2 失败） | 1 blocking + 2 suggestions |
| R1 Executor (claude Agent) | 36K | 1min | 1 | blocking 修复 |
| R2 Reviewer (opencode/mimo) | ≈100K | ≈25min | 1 | 可执行 + E1 resolved |
| R2 Executor (claude Agent) | 34K | 1min | 1 | S1/S2 落地 |
| Blind (opencode/deepseek-v4-pro) | ≈90K | ≈30min | 1 | pass + 2 suggestions |
| Blind Executor (claude Agent) | 35K | 1min | 1 | BS1/BS2 落地 |
| **总计** | **≈415K** | **≈130min** | **6（+2 失败尝试）** | INSTALL.md 收敛 |

## 盲审复核

```yaml
blind_recheck:
  status: pass
  traces_reported: 0
  rounds_used: 1
  findings_count: 0        # blocking findings；另有 2 条 suggestion 已处置
  escalated_to_main_loop: false
```

## 设计审查触发评估

E-18 触发条件逐项：≥3 独立模块（否，单文档）；新目录/命名约定/跨组件接口（否）；新系统边界（否）；
评议 Q4/Q5 blocking（否）；用户显式请求（否）→ **不触发设计审查**。

## Suggestion 处置总表

| 来源 | 内容 | 处置 |
|------|------|------|
| R1-S1 | README 工具计数 42 vs 表格 35 | 延后 → 收敛后 README 接线批次核实修正 |
| R1-S2 | smoke 命令 --args 透传注释 | 采纳（R1 executor 落地） |
| R2-S1 | PYTHONUTF8 required vs recommended | 采纳（INSTALL.md 已改 strongly recommended；README 对齐延后至接线批次） |
| R2-S2 | smoke task 可安全清理注明 | 采纳（R2 executor 落地） |
| BS1 | uiautomation 误称 optional dependency | 采纳（blind executor 落地；deployment.md 同类措辞延后至接线批次） |
| BS2 | task_id 传递说明 | 采纳（blind executor 落地） |

## 追踪机制执行成本评估

rule_frequency 六键逐轮更新成本约每轮 1 次状态文件编辑，可忽略；被追踪规则数 6 ≥ 2，机制保留。

## Rule Activity

| rule | triggered | zero_streak | status |
|------|-----------|-------------|--------|
| boundary_guard | false | 1 | active |
| reviewer_boundary_audit | false | 1 | active |
| intent_drift_check | false | 1 | active |
| gate_l1 | false | 1 | active |
| design_review_trigger | false | 1 | active |
| blind_recheck | true | 0 | active |
| budget_gate | false | 1 | active |
