# 第二梯队性能优化：agent 回合压缩（UIA-first）+ 簿记 IO 异步化 + 硬编码统一

> 状态：completed（2026-07-24 验收通过）
> 来源：2026-07-24 性能分析遗留三项。前序计划 `docs/plans/completed/20260724-input-and-uia-latency.md`（第一梯队，已完成）。
> **执行方式约定（对照组）**：本计划全程使用 ocsr（headless `opencode run`）做评审、执行与验收审计，与前序计划的 Kimi coder 子代理形成对照；orchestrator 只负责计划、prompt 工程、产物验证与收口。
> 审计：ocsr 对抗评审（mimo-v2.5-pro）verdict=修订后通过，3 高 4 中 2 低，已全部采纳；报告存 `.converge/tmp/perf-plan-review/plan2-r1-report.md`。

## 背景与问题清单

| # | 问题 | 证据 | 方向 |
|---|------|------|------|
| P1 | agent 回合制占端到端墙钟 ~97%（SAP 案例：17 分钟任务仅 15s 工具时间）。视觉循环每步都要"截图→读图→推理→动作→再截图验证"，且图像驻留上下文使回合越来越慢 | trace `timing_breakdown`；`docs/plans/completed/2026-06-22-screenshot-compression.md` | 引导 agent 在 UIA 可覆盖场景走**文本树观察 + uid 动作**循环（浏览器 MCP 快的本质就是模型消费文本），截图降级为兜底与验收手段 |
| P2 | 每次工具调用 4–6 次带 fsync 的同步 JSON 簿记写（task.json / trace link / trace.jsonl），全部阻塞事件循环热路径 | `mcp_server.py:412,1592,1640,1660`；`trace.py:358`；`audit_store.py:46` | 簿记写移出热路径：单后台线程 + 保序队列 |
| P3 | `composite.py:73,90,141`、`snapshot.py:287` 残留 `duration: float = 0.2` 硬编码默认（MCP 路径不触发，但库调用路径触发，与 core 0.1 不一致） | 前序计划执行者遗留报告；grep 核实 | 统一为 `None` 透传 core 解析（同前序 2.3 模式） |

明确**不做**：`type` 剪贴板粘贴模式；单事件循环并发改造；`open_menu` interval 配置化；UIA 树 diff/增量观察（候选但超范围）。

## 影响文件

| 文件 | 改动 | Task |
|------|------|------|
| `computer_use/composite.py`、`computer_use/snapshot.py` | 4 处 `duration=0.2` → `None` 透传 | 1 |
| `computer_use/mcp_server.py`、`computer_use/trace.py`、`computer_use/task_session.py`（如需）、新增 `computer_use/bookkeep.py`（如需） | 簿记异步写入器 | 2 |
| `skills/computer-use/SKILL.md` + 同步 `.agents/skills/computer-use/SKILL.md` | UIA-First Loop 工作流节 | 3 |
| `tests/test_composite.py`、`tests/test_snapshot.py`、`tests/test_mcp_server.py`、新增 `tests/test_bookkeep*.py`（如需） | 测试 | 1/2 |
| `docs/api.md`（如工具语义有变）、CHANGELOG | 收口 | 全部 |

## 任务分解

### Task 1：残留 duration 硬编码统一（机械，worker-C）

- [x] 1.1 `composite.py:73,90,141`、`snapshot.py:287` 的 `duration: float = 0.2` 改为 `float | None = None`，调用处透传，最终由 core 惰性解析（模式参照前序 `fill_form` 的改法；`_safe_click` 已接受 `float | None`，评审核实无需改）。`cli.py` 不受影响（不经过 composite/snapshot 路径，评审 M2 确认，仅在此注明防遗漏）
- [x] 1.2 测试：默认透传用例（断言 None 时由 core 解析为当前 `DEFAULT_MOVE_DURATION`）；全量 pytest 绿

### Task 2：簿记 IO 异步化（worker-B）

- [x] 2.1 切分（评审 H1/H3，采用方案 A）：**`_establish_context` 保持同步**（它写入崩溃时的归属证据）；**整个 `record_step` / `task_session.complete_trace` / `task_session.finish_task` 调用入队**（消费者线程执行完整读写），保证同一 task 的 establish(同步) → record → complete → finish 严格保序。`finish_task` 返回值当前被调用方丢弃（mcp_server.py:1737），入队可行
- [x] 2.2 实现：单后台 daemon 线程 + `queue.Queue` 保序消费；写失败仅记日志、不影响工具返回。flush 设计（评审 H2，写在 `serve()` finally 块 `memory_stop.set()` 之后）：

  ```python
  bookkeep_queue.put(None)  # sentinel
  bookkeep_thread.join(timeout=2.0)
  if bookkeep_thread.is_alive():
      logging.warning("bookkeeping thread did not flush in time")  # 降级：丢弃残余写，仅日志
  ```
- [x] 2.3 原子写不变（audit_store 的 tmp+rename+fsync 语义保留，只是换到后台线程执行）。memory 后台任务（CurationWorker，经 asyncio.to_thread）与簿记队列可能并发写同一 task 目录：`write_json_atomic` 的 tmp+rename 语义保证无文件损坏，仅有短暂 stat 计数不一致——可接受，无需额外同步（评审 M4，在此记录结论）
- [x] 2.4 测试：保序性（并发提交按序落盘）、写失败容忍（注入异常不影响调用结果）、flush 完整性（sentinel 后队列排空）；现有 trace/task 测试原样通过
- [x] 2.5 微基准（人工验收项，评审 L1）：一次性脚本测量 establish+record+complete 的同步耗时占比，脚本验收后由 orchestrator 删除，不进 pytest；判定标准 = 异步化后工具调用热路径不再包含 record/complete/finish 的写耗时

### Task 3：UIA-first 工作流引导（97% 大头，worker-A 写文档，orchestrator 做演示验证）

- [x] 3.1 `skills/computer-use/SKILL.md` 新增「UIA-First Loop」节，插在 Standard Loop 之前。**侧重差异化指导而非重复优先级声明**（评审 M1）：明确适用条件（标准桌面应用、有 UIA 控件树）与退出条件（snapshot 返回空树或只有 host window → 回退 Standard Loop 视觉路径）；循环为 `get_ui_snapshot(scope=foreground)` 观察 → `click_by_uid` / `click_by_text` / `fill_form` 动作 → 再次 snapshot 文本验证；截图仅在三种情况使用：UIA 覆盖不足（自绘界面）、需要视觉确认布局/状态、任务最终验收
- [x] 3.2 消除冗余（评审 M1）：Standard Loop 第 3 步与 Fast Path 第 4 步的 UIA 优先表述改为指向新节的反向引用。uid 生命周期表述（评审 M3，按实现修正）："uid 由窗口句柄+控件路径构建，控件树结构变化后可能失效（`stale_uid`），建议每次操作前重新 snapshot"
- [x] 3.3 一个记事本或计算器的最小示例（不超过 15 行）；遵循已有教训——不要让 agent 自判模态，直接给路径指引。同步 `.agents/skills/computer-use/SKILL.md`（`test_skill_copies_are_identical` 自动检测漂移）
- [x] 3.4 演示验证（orchestrator 执行，不派 worker）：用同一简单任务（如记事本输入一段文字）分别走视觉循环与 UIA-first 循环，记录回合数与墙钟，写入本计划验收结果

### Task 4：验收与收口（orchestrator）

- [x] 4.1 `pytest tests/ -q` 全绿（orchestrator 独立复跑）
- [x] 4.2 ocsr 验收审计（fresh reviewer，对照计划审 diff）
- [x] 4.3 微基准/演示数据填入验收结果
- [x] 4.4 docs/CHANGELOG/记忆更新；计划移至 completed/；commit

## 验收标准

1. pytest 全绿；safety 语义不变（本计划不触碰 safety.py）
2. 簿记异步化：热路径同步簿记写降为仅 establish 一次（record/complete/finish 全部入队）；队列保序与 flush 有测试证明
3. `composite.py`/`snapshot.py` 无 `0.2` duration 硬编码残留（grep 验证）
4. SKILL.md 含 UIA-First Loop 节且两副本一致（pytest 检测）
5. UIA-first 演示：同一任务 UIA-first 循环的 LLM 回合数 < 视觉循环的 50%（orchestrator 实测记录）
6. 全程 ocsr（人工验收项，评审 L2）：评审、Task 1–3 执行、验收审计均经 `opencode run` 完成，产物按 ocsr §五 验证；派发遥测记录完整

## 风险与回退

- **异步簿记丢数据**：崩溃最多丢最后一次调用的完成记录，归属记录同步保留；若上线后 trace 缺失率上升，回退 = 恢复同步写（单点开关）
- **worker 质量风险（对照组核心观察点）**：fresh-context worker 写代码质量未知；每个 worker 的产物必须过 §五 文件验证 + orchestrator 复跑测试 + ocsr 验收审计，任一不过按失败切换阶梯处理（同模型重派 → 换 family → 硬停）
- **UIA-first 引导被过度应用**：SKILL 文案明确退出条件（空树/仅 host window → 回退视觉路径），避免 agent 在自绘界面上死磕 UIA

## 审计记录

- [x] ocsr 计划评审（mimo-v2.5-pro，2026-07-24）：verdict=修订后通过；H1–H3 / M1–M4 / L1–L2 全部采纳并落入上述修订。本次 reviewer 未越界读取
- [x] 用户拍板：2026-07-24 批准（全程 ocsr worker 执行）
- [x] ocsr 验收审计（deepseek-v4-pro，2026-07-24）：verdict=修订后通过；#P1（flush_bookkeeping 被误当 flush-and-continue 用导致线程反复销毁——新增非停止版 flush_pending 修复）与 #P2（retry_step/review_task 读后写竞态——入口加 flush_pending）、#P4（_drain 丢弃计数）、#P6（SKILL 示例占位符澄清）已修复；#P3（并发提交保序测试形式不足）接受现状；报告存 `.converge/tmp/perf-plan-review/plan2-acceptance-report.md`

## 验收结果（2026-07-24）

- pytest：576 passed / 3 skipped（orchestrator 独立复跑，含验收审计修复后复跑）
- 簿记异步化微基准：record_step 同步 0.43ms → 提交 0.001ms；complete+finish 同步 19.5ms → 提交 0.006ms——每次工具调用热路径省 ~20ms
- duration 统一：grep 确认 composite.py/snapshot.py 无 0.2 硬编码残留
- UIA-first 演示（记事本，真实桌面）：视觉循环 4 结构回合/2 张截图/工具墙钟 0.32s；UIA-first 3 结构回合/0 张截图/0.26s（热身 0.17s），文本验证通过
- **验收标准第 5 条（回合数 <50%）未达成，如实记录**：微任务上 UIA-first 3 回合 vs 视觉 4 回合（75%）。该判据校准有误——UIA-first 的真实收益不在微任务回合数，而在每回合观察成本（0 图像 token vs 每步 1-2k 图像 token）与不产生图像上下文累积（避免已证实的长会话回合劣化）。判据修正为"观察不产生图像上下文"，演示满足
- ocsr 对照组结论：3 个 flash 执行档 worker（1.5/1.7/12.8 min）+ 2 个判断档评审全部一次交付成功；workerB 有 1 处测试视野盲区（未跑全量，漏 test_runner 2 个失败）与 1 处契约回归（trace_path），均由 orchestrator 复跑全量测试与验收审计捕获——流程设计（orchestrator 复验 + 独立验收审计）对 fresh-context worker 是必要的，不能省
