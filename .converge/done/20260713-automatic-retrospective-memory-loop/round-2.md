# Round 2

## Invocation

- role: fresh outer reviewer
- requested model: `xiaomi/mimo-v2.5-pro`
- backend: `opencode run`
- evidence tier: `auditable-only`
- output SHA-256: `f0100f8bf5107e6f8d1fc56d8c93949c4b7d74a28d415adf420dcfc9ccb98d1e`
- output size: 10,906 bytes

## Verdict

`阻断需修复`（3 major, 1 minor）。

## Blockers

- B-001: `unicode61 tokenchars` 不是有效的中文分词策略，且 warning-only 质量测试不能证明中文类似任务可检索。
- B-002: contested/contradictory 记忆没有安全注入规则，可能把互斥建议同时当作普通推荐返回。
- B-003: 本地卡片到 `.agents/memory/MEMORY.md` 的 export/propose 缺少触发、脱敏、人工批准和输出格式契约。
- B-004: 正常冷启动时首个 `start_task` 可能静默返回空记忆，破坏“新上下文执行前可见”的核心承诺。

## Orchestrator normalization

Reviewer 提议“小于 100 条时同步构建且小于 10ms”没有证据，不作为指定解法。修订应保证：正常重启直接打开持久索引，缺失/损坏重建有明确 readiness 状态；`start_task` 不静默把未就绪冒充零命中。

Reviewer 对 CJK 被 `unicode61` 拆成单字的描述不够严谨。修订应选择可确定性测试的 CJK 规范化/tokenization 策略（例如应用层字符 bigram 后写 FTS），并以中文正例和负例的 precision/recall 验收，而不是依赖该描述。

## Auditable-only degradation

本轮为新的 reviewer 实例，未伪造同实例 Continue。原始报告以 invocation metadata 哈希和字节数留证。
