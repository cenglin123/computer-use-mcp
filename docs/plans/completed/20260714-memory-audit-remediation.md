# 自动复盘记忆审计高风险修复计划

> 状态：已完成 | 创建：2026-07-14 | 完成：2026-07-14

## 目标

修复提交 `600c440` 独立审计发现的三项高风险问题，并纠正原计划中过度勾选的验收状态。

## 问题与方案

1. **相似候选无法合并、缺少人工晋升**
   - 在候选合并中加入本地确定性相似度：文本先转 CJK bigram/ASCII token 集；情境分数为 `(type + title + keywords + preconditions)` token Jaccard，动作分数为 `recommended_action` token Jaccard。
   - `context >= 0.65 && action >= 0.55` 才合并；`context >= 0.65 && action < 0.35` 判为冲突；动作分数 `[0.35, 0.55)` 属模糊区，仅保留独立 candidate，不自动合并、不标冲突。精确 fingerprint 始终合并。
   - 这是对原计划 `(type, title, keywords)` 模糊去重的确定性实现；recommended_action 只用于区分确认、模糊和冲突。
   - 新增 `promote_candidate` 核心入口和 `curator promote <card_id> --yes` CLI。人工晋升将 candidate 标记为 promoted，active 卡记录 `curation_route=manual_approval`、证据 episode IDs，并写 `candidate_promoted_manual` 审计事件（card_id、candidate_id、episode_ids、created_at）。误晋升通过现有 retract 机制撤回。
   - 验证同义措辞可合并、不同动作不误合并、人工单证据可晋升。
2. **自由文本隐私边界不足**
   - 远程 LLM payload 白名单仅含：`schema_version`、`outcome`、`termination_reason`、`suspected_termination_reason`、`evidence_completeness`、`trace_count`、`failed_trace_count`、`error_distribution`、`process_summary.total_steps/retry_steps/tool_sequence`、`closed_segment_count`。不发送 goal、summary、segments、title/content/action、step args/result/error_message。
   - curator export 默认 diff 不包含 active card 的 title、goal pattern、recommended_action、content 或 preconditions，只生成 card ID/type/evidence/confidence 和待人工改写占位符。
   - 用户在 proposal 的 `updated_content` 中写入确认安全的概括，再通过 `export --proposal ... --privacy-reviewed --yes` 双重确认；未传 `--privacy-reviewed` 拒绝写入。源卡 hash 和 MEMORY hash 继续做乐观并发检查。
   - 验证自由文本 secret 不出现在 LLM payload 和默认 export diff。
3. **失败 incident 门槛宽于计划**
   - 门控优先级：`raw/无证据 skip` → `succeeded workflow` → `explicit dead_loop` → `至少一个四字段齐全的 closed segment` → `suspected dead_loop` → `failed 且任一 error_kind count >= 3` → 其余 failed/partial skip。
   - explicit dead_loop 是调用方权威结论，有已完成 trace 但无 closed segment 时仍可生成 incident；普通 cancel/manual 必须有 closed segment 才生成 incident。
   - 异步 trace review 在 `retry_steps >= 3` 或同一 error_kind `count >= 3` 时生成 `suspected_termination_reason=dead_loop`，并维持较低置信度；无该信号不猜测。
   - 统一文档中 explicit dead_loop 与 closed segment 的边界。

## 验收状态纠正

- 原计划的检索 recall/precision 未实际计算：改回未完成。
- 原计划要求的“索引未就绪先 degraded、后台重建”与当前同步重建实现不一致：改回未完成并记录实际取舍。
- 三项高风险修复只有在新增回归测试、全量测试和独立 reviewer 通过后才能标完成。

## 影响文件

- `computer_use/curation/core.py`, `sanitize.py`
- `computer_use/memory.py`
- `scripts/curator.py`
- `tests/test_curation_core.py`, `test_memory.py`, `test_curator.py`
- `docs/api.md`, `docs/deployment.md`, `docs/overview.md`
- `docs/problems/bugfix/`
- `docs/plans/completed/20260713-automatic-retrospective-memory-loop.md`

## 验收命令

- `test_fuzzy_candidate_merge_accepts_paraphrase`：相同情境、动作同义但措辞不同，两个 episode 合并为同一 active。
- `test_fuzzy_candidate_merge_keeps_ambiguous_action_separate`：动作落入模糊区时不合并、不 contested。
- `test_fuzzy_candidate_merge_marks_conflicting_action`：同情境、动作低相似时 contested。
- `test_manual_promote_records_route_evidence_and_audit`：单 episode candidate 经 `--yes` 晋升并保留审计链。
- `test_external_payload_omits_all_free_text`：secret 放入 goal/summary/segment/result 后均不进入 LLM payload。
- `test_export_requires_privacy_review_and_defaults_to_placeholders`：默认 diff 无源卡自由文本，缺少隐私确认拒绝 apply。
- `test_failed_episode_requires_repeated_error`：普通单次失败 skip，count=3 才 incident。
- `test_enrichment_marks_only_repeated_signal_as_suspected_dead_loop`：重复信号生成 suspected，普通失败不生成。
- `pytest tests/test_curation_core.py tests/test_memory.py tests/test_curator.py -v`（三项修复回归）
- `.\.venv\Scripts\python.exe -m pytest tests/ -q`
- `python scripts/audit.py check`
- 独立 reviewer 只读复查

## 验收结果

- 三组定向回归与分发一致性：`52 passed`。
- 全量自动化：`497 passed, 3 skipped`。
- `python scripts/audit.py check`、agent 文档同步检查、LF 行尾检查均通过。
- 原计划中的冷启动 degraded 行为和检索 recall/precision 仍保持未验收，不因本次高风险修复被误勾选。
- 第一轮 OCSR reviewer 给出“修订后通过”，仅发现 retry-only 分支缺测和缺陷文档状态表述两个 P2；修正后第二个全新 OCSR 会话复核结论为“通过”，无新增 P0/P1。
