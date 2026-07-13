design_review:
  dimensions:
    - name: consistency
      status: concerns_found
      findings:
        - finding: >
            §3 定义 `curation_route` 包含 `auto_llm`（LLM 评估晋升），但 §7 明确"初始版本仅记录 LLM verdict，不自动执行"。
            L2 晋升门控（§7）三条路径均不含 `auto_llm` 独立晋升——LLM 推荐仍需人工复核。
            `auto_llm` 作为 curation_route 值在初始版本中永远不会被写入，命名暗示"自动"但实际是半自动。
          location: §3 术语表 `curation_route` + §7 LLM 评估晋升
          impact: 低。schema 兼容（枚举值预留），但文档读者可能误判初始版本的自动化程度。
        - finding: >
            `outcome` 从 `task.status` 派生：`cancelled → partial`。但 §7 确定性晋升规则中
            `outcome=partial, 有显式 segment → L1 candidate`——这意味着 cancel + segment 会晋升，
            而 cancel 无 segment 则不策展。此逻辑正确但隐含，§3 字段契约只说"cancelled → partial"，
            未提醒读者 outcome=partial 实际覆盖了两种语义不同的终止场景。
          location: §3 字段契约 + §7 确定性晋升规则
          impact: 低。实现者需注意 partial 的双重语义。

    - name: completeness
      status: concerns_found
      findings:
        - finding: >
            MCP 服务器关闭时，curation_worker 协程的 in-flight claimed 条目如何处置未定义。
            计划提到"重启恢复：扫描租约过期的 claimed 条目重置为 pending"，但租约默认 60s，
            意味着优雅关闭后最多 60s 内条目处于悬挂状态。未指定 shutdown hook 或 signal handler。
          location: §5 队列设计细节 + §11 Stage 2
          impact: 中。单用户场景下 60s 延迟可接受，但设计应显式声明此为已知行为而非遗漏。
        - finding: >
            `stale_orphan` 的 reconciliation 流程只说"用户或 Agent 确认后 finish"，未定义具体交互路径。
            是 MCP 工具暴露 reconcile 操作？还是 CLI？还是审计报告后人工处理？
          location: §4 生命周期约束 stale active 恢复
          impact: 中。reconciliation 是从 stale 到 episode 的唯一路径，缺失定义意味着
            stale 任务的证据可能永远无法进入记忆闭环。
        - finding: >
            `card_id` 生成格式未定义。episode_id = task_id（已知），但 candidate/active 的 card_id
            是 UUID、timestamp-slug、还是从 episode_id 派生？去重逻辑（§7 模糊匹配）依赖 card_id
            作为 key，生成策略影响碰撞概率。
          location: §6 Candidate Card Schema
          impact: 低。可实现时决定，但计划层应指定以避免实现者自行选择不一致的策略。
        - finding: >
            `audit.jsonl` 事件格式未定义 schema。§14 列出 11 种事件名，但每种事件的字段结构
            （必选/可选、类型）未指定。追加写入的 JSONL 缺乏 schema 版本，后续扩展可能产生
            不可解析的旧格式记录。
          location: §9 审计字段 + §14 可观测指标
          impact: 低。JSONL 的灵活性是优势也是风险；建议至少定义顶层 envelope schema。

    - name: maintainability
      status: concerns_found
      findings:
        - finding: >
            `memory.py` 承担 5 项职责：目录创建、episode 快照、SQLite 队列、FTS 索引、
            curation worker 主循环。加上 `curation/` 子包，记忆子系统横跨 5+ 新文件。
            700 行计划本身的维护成本也需考虑——后续修改需在 16 个章节间保持一致性。
          location: §11 Stage 0 影响文件 + §12 文件改动清单
          impact: 中。memory.py 可能在实现阶段自然拆分（episode_store.py, queue.py, index.py），
            但计划层未预设拆分点，实现者可能倾向单文件实现以匹配计划描述。
        - finding: >
            §7 共享策展核心声明 curator CLI 和 auto worker 均通过 `curation/{core,sanitize,llm_client}.py`
            实现，但现有 `scripts/curator.py` 是 1526 行的单文件。Stage 4 将其重构为"薄 CLI 包装"，
            这意味着 4 个 Stage 的增量交付中，Stage 0-3 的 curation/core.py 需要同时适配
            尚未重构的 curator.py（它不导入 curation/core.py）和新的 auto worker。
          location: §7 共享策展核心 + §11 Stage 0/4
          impact: 中。Stage 0-3 期间存在两套策展逻辑并行的窗口，直到 Stage 4 重构 curator.py。
            共享核心的实际收益在 Stage 4 才兑现。

    - name: boundary_clarity
      status: concerns_found
      findings:
        - finding: >
            `segment` 作为 `finish_task` 的显式结构化参数，由"调用方 Agent 或系统填入"。
            但谁是 segment 的权威决策者？Agent 在执行过程中自行判断"探索失败→换方法→验证成功"
            并在 finish_task 时传入 segments？还是由外部审查者事后标记？
            计划说"不作为自由文本解析"，但未说明 Agent 如何在执行过程中识别 segment 边界。
          location: §3 segment 定义 + §4 生命周期约束
          impact: 中。segment 是 episode 的子资源、candidate 的输入源，
            但其产生机制依赖 Agent 的自主判断能力，质量不可控。
        - finding: >
            `review.py`（确定性 trace/task summary）与新 episode snapshot 的关系：
            §10 说"review_task_session 异步策展复用（不在同步快照）"，但 review_task_session
            和 episode snapshot 都从 task metadata + trace paths 生成摘要。
            两者的输出结构不同（review 有 steps/error_distribution，episode 有 segments/termination_reason），
            但输入重叠。未定义何时用哪个。
          location: §10 兼容与迁移 + §11 Stage 1
          impact: 低。两者时态不同（sync vs async），但消费者（Agent/curator）可能混淆。

    - name: residue_and_redundancy
      status: concerns_found
      findings:
        - finding: >
            `save_review`（review_report.py）生成的 `.md` 报告与 L0 episode JSON 共存。
            两者都是任务完成后的持久化产物，但格式不同（markdown vs JSON）、触发不同
            （主动 vs 自动）、存储不同（review_dir vs memory/episodes/）。
            计划声明"共存不修改"，但未说明消费者如何选择：Agent 复盘时看 save_review 的 .md
            还是 episode JSON？curator 的输入源是哪个？
          location: §2 非目标 + §10 兼容与迁移
          impact: 低。两种产物服务不同目的（叙事复盘 vs 结构化记忆），
            但命名和目录分离可能让用户困惑。
        - finding: >
            §7 定义了 `confidence` 衰减机制（每 90 天无新证据衰减 10%），
            但衰减的触发时机未指定。是 start_task 检索时惰性计算？
            还是 curation_worker 定期扫描？还是 GC 时顺便处理？
            如果是惰性计算，confidence 值在 JSON 文件中可能与实际不符（文件存储的是写入时的值）。
          location: §7 去重、冲突与置信度管理
          impact: 低。实现细节，但计划应指定是 eager 还是 lazy 衰减。

    - name: portability
      status: concerns_found
      findings:
        - finding: >
            所有本地状态根目录为 `~/.computer-use/memory/`，遵循项目已有的 `~/.computer-use/` 约定。
            Windows 上 `Path.home()` 正确解析为 `C:\Users\<user>`。
            但 SQLite WAL 模式在 Windows 上的 `PRAGMA journal_mode=WAL` 行为与 Unix 不同——
            WAL 文件与数据库文件同目录，NTFS 的文件锁语义与 POSIX 不同。
            多进程并发场景（如 MCP server + CLI 同时访问 memory.db）在 Windows 上的
            文件锁竞争比 Unix 更严格。
          location: §5 队列设计细节 + §6 SQLite 数据库
          impact: 低。WAL 模式在 Windows 上可用，但计划未验证 Windows 下的多进程
            并发行为。单用户单进程场景下无影响。
        - finding: >
            CJK bigram 方案仅覆盖 CJK Unified Ideographs 区块（\u4E00-\u9FFF）。
            日文平假名/片假名（\u3040-\u30FF）、韩文音节（\uAC00-\uD7AF）
            不在 bigram 范围内，将退化为 `unicode61` 默认分词。
            计划标题为"CJK"但实际只处理 C。
          location: §8 CJK bigram 预处理
          impact: 低。当前项目以中文为主，日韩支持可后续扩展，
            但"CJK bigram"命名暗示覆盖范围大于实际。

    - name: scalability
      status: concerns_found
      findings:
        - finding: >
            stale active 检测依赖"定期扫描"——§4 提到"MCP 启动时或定期扫描 active task"。
            但扫描频率、触发机制（定时器 vs 惰性检查 vs 显式 API）未定义。
            如果仅在启动时扫描，长期运行的 MCP server 可能永远不会检测到 stale task。
          location: §4 生命周期约束
          impact: 低。单用户场景下，MCP server 通常随 Agent session 启停，
            但长驻 server 场景下需要显式定期扫描。
        - finding: >
            离线检索质量阈值（recall@5 ≥ 0.6, precision@5 ≥ 0.4）是硬编码的。
            bigram + unicode61 的检索质量取决于语料库规模和领域分布。
            计划提到"不达标再评估 jieba/embedding"，但未定义"不达标"的判断时机——
            是每次检索后统计？还是定期人工评估？
          location: §8 start_task 集成 + 附录决策记录
          impact: 低。阈值作为测试断言存在，但运行时无自动降级/升级机制。

  highlights:
    - finding: >
        双真相源（JSON 文件 vs SQLite）的恢复路径存在微妙不对称。
        计划声明 `active/*.json` 是真相源，SQLite FTS 可从 JSON 重建——
        但 `curation_state` 表（L0 变数据：curation_route, curated_by, curated_at）
        没有 JSON 对应物。如果 SQLite 损坏，curation_state 的历史记录无法从 JSON 重建。
        而 `curation_queue` 的 completed 条目 30 天后 GC，进一步缩短了恢复窗口。
      why_it_matters: >
        SQLite 作为队列+索引+状态的单一文件，其损坏影响面大于计划中"可删除重建"的轻描淡写。
        curation_state 是审计 trail 的一部分，不可重建意味着丢失策展历史。
      suggested_direction: >
        明确 curation_state 是否需要与 episode JSON 同步持久化（如 episode JSON 中嵌入
        curation_route 等只读快照），或接受 SQLite 损坏 = 丢失策展历史的 tradeoff。
        两种选择都可接受，但应显式决策而非默认。
    - finding: >
        MCP server 缺乏优雅关闭路径。curation_worker 通过 `asyncio.create_task` 启动，
        但 MCP server 的 stdio_server 生命周期未提供 shutdown signal。
        计划未定义 worker 的取消策略（cancel immediately vs drain queue vs wait for lease）。
      why_it_matters: >
        现有 mcp_server.py 使用 `stdio_server` 上下文管理器，退出时未显式清理后台任务。
        curation_worker 如果在处理中途被强杀，claimed 条目需等待 60s 租约过期才能恢复。
        这不是 bug（租约机制兜底），但应在设计层显式声明。
      suggested_direction: >
        在 §5 队列设计细节中补充 shutdown 语义：worker 收到取消信号时，
        当前条目完成还是放弃？租约过期时间是否足够覆盖正常关闭周期？
        建议至少在 mcp_server.py 添加 `atexit` 或 context manager cleanup。
    - finding: >
        计划 700 行横跨 16 个章节，Stage 0-4 涉及 10+ 新文件和 12+ 修改文件。
        维护成本不仅在于代码，还在于计划本身的演化——每次修改需在架构图、
        数据流、schema 定义、测试矩阵、文件清单、验收标准之间保持同步。
      why_it_matters: >
        计划的详细度是其优势（减少实现歧义），但也意味着每次设计变更的成本
        与章节数成正比。如果 Stage 0 实践后发现需要调整架构，后续章节的连锁更新
        可能引入不一致。
      suggested_direction: >
        接受计划作为一次性蓝图（执行后归档），不追求长期维护。
        或者，在 Stage 0 完成后冻结计划前 6 章（架构+schema），后续变更只追加
        实施笔记而不回溯修改——类似 ADR 的 append-only 模式。
    - finding: >
        `memory.py` 的职责密度（episode + queue + index + worker）与项目现有模块
        （task_session.py 302 行, trace.py 486 行, review.py 195 行）的粒度不匹配。
        一个承担 5 项核心职责的模块在首次实现时容易成为"上帝模块"。
      why_it_matters: >
        可维护性风险。项目现有代码倾向于单文件单职责（core.py 除外），
        memory.py 的大杂烩风格与现有风格不一致。
      suggested_direction: >
        在 Stage 0 实现时主动拆分为 episode_store.py（快照+读取）、
        queue.py（SQLite 队列+worker）、index.py（FTS+检索），
        memory.py 作为 facade 重新导出。计划层可标注建议拆分点但不强制。

  files_read:
    - docs/plans/active/20260713-automatic-retrospective-memory-loop.md
    - computer_use/task_session.py (前 80 行)
    - computer_use/config.py (前 80 行)
    - computer_use/mcp_server.py (前 80 行)
    - computer_use/review.py (前 50 行)
    - computer_use/review_report.py (前 40 行)
    - computer_use/trace.py (前 50 行)
    - scripts/curator.py (前 50 行)
    - scripts/audit.py (400-419 行，验证 .agent/memory 路径 bug)
    - C:/Users/chenr/.agents/skills/converge/SKILL.md

  unverified_assumptions:
    - >
      SQLite FTS5 在项目目标 Python 版本的 Windows 预编译 wheel 中是否默认启用
      （计划通过 self-test 检测，但未验证 CI 环境的 FTS5 可用性）。
    - >
      `std server 的 stdio_server` 上下文管理器退出时是否等待所有 asyncio Task 完成
      （计划未引用 mcp 库的 shutdown 语义文档）。
    - >
      现有 `finish_task` 的幂等实现（已关闭任务直接返回）是否足够支持
      计划中"重复 finish → 返回已有 episode_id"的语义
      （计划假设 task_session.py 的幂等逻辑无需修改，仅在末尾追加快照调用）。
    - >
      `unicode61` tokenizer 在 SQLite FTS5 中对连续 CJK bigram（无空格分隔时）
      的实际分词行为（计划通过 fts5vocab 测试验证，但假设 bigram serializer
      输出的空格分隔 token 会被 unicode61 正确切分）。
