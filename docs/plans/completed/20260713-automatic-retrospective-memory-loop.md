# 自动复盘与任务记忆闭环改进计划

> 状态：核心已完成，部分验收待补 | 创建：2026-07-13 | 首次完成：2026-07-14
> 目标：从现有 task/trace/review/curator 演进为"任务结束后自动复盘、分级记忆沉淀、相似任务执行前检索注入"的闭环。

---

## 1. 背景与当前缺口

### 已具备的能力

- `task_session.py`：start_task/finish_task、explicit/standalone task、trace 归属与 succeeded/failed/cancelled 状态；`finish_task` 幂等（已关闭任务直接返回）。
- `review.py`：无 LLM 的确定性 trace 和 task session 摘要（错误分布、耗时、步骤详情、retry 计数）。
- `review_report.py` + `save_review`：Agent 编写叙事复盘后持久化为 `.md`（YAML frontmatter + 正文 + doctor 环境快照），但只在用户主动要求复盘时触发。
- `scripts/curator.py`：手动 CLI 读取最近 N 条 trace → LLM 提议 insert/update/delete → `--apply` 写 `.agents/memory/MEMORY.md`；含 `judge` 子命令和 `test` 子命令。
- `.agents/memory/MEMORY.md`：仓库分发的 19 条项目级手工教训。
- `AGENTS.md`：完工检查清单包含记忆自检要求。

### 缺失的环节

1. **无完成事件 hook**：finish_task 写盘即完成，不触发任何后续策展/复盘动作。
2. **无持久化队列**：自动路径若同步执行 LLM 调用会阻塞 finish_task；无队列则重启丢失。
3. **无分级记忆模型**：当前只有"一条 MEMORY.md"，无 raw episode → candidate → active 的分级晋升。
4. **无运行时检索**：start_task 不检索已有记忆注入到 Agent 上下文。
5. **无中断/异常分类**：cancel、死循环打断、未知 crash 均只写到 `task.status`，不区分终止原因和证据完整度。
6. **无本地运行记忆隔离**：.agents/memory/MEMORY.md 是仓库级文件，不应混合自动产生的本地私有运行记忆。
7. **standalone task 不策展**：当前 standlone 每工具调用自动完成，不适合进入策展管道。
8. **audit.py 的 memory 检查路径误写为 `.agent/memory`**（第 405 行），实际目录为 `.agents/memory`，因此当前 `audit.py check` 的 memory 检查项始终 SKIP。

### 决策说明：audit.py 路径 bug

`scripts/audit.py:405` 路径为 `.agent/memory`（缺少 s），独立于本计划，Stage 4 作为 1 行修正纳入。

---

## 2. 目标与非目标

### 目标

1. **自动复盘**：finish_task 完成时，自动触发确定性快照落盘 + 可选的异步 LLM 复盘摘要，不阻塞 finish_task 返回。
2. **分级记忆沉淀**：完成任务后生成 L0 raw episode；满足置信度门槛的自动晋升为 L1 candidate；经确认后写入 L2 active memory。
3. **运行时检索**：start_task(goal) 检索 top-k 相关记忆（L2 为主，L1 可选），在 task 元数据中返回 why_matched、适用前提、recommended_action、confidence、evidence_count。
4. **明确边界**：可承诺的完成事件仅为显式 finish_task；MCP 不可靠承诺"自动检测所有外层任务结束"。
5. **隔离存储**：自动产生的本地运行记忆存入 `~/.computer-use/memory/`；仓库级 `.agents/memory/MEMORY.md` 仅通过显式 export/propose + converge 门控推广。
6. **Occam 实现**：最小阶段仅结构化过滤 + SQLite FTS（或 BM25）；需要时才加脱敏 embedding。

### 非目标

- ❌ 不是替换现有 save_review（共存，save_review 仍为主动复盘，自动复盘为被动触发）。
- ❌ 不是用守护进程监听文件变动（无文件监听器、无 inotify、无 watchdog）。
- ❌ 不是逐 standlone 调用策展（standalone 默认归入聚合的 raw episode 但不自动晋升 L1）。
- ❌ 不是知识图谱、强化学习、预建金字塔或复杂遗忘系统（未来可选项）。
- ❌ 不是推翻现有 curator 设计（curator 作为手动/批量工具继续存在，与自动路径的 L2 晋升门控共用但不耦合）。
- ❌ 不是把 curator --apply 直接挂到 finish_task（严禁）。
- ❌ 不是外部 LLM/embedding 服务调用直接暴露原始 trace 数据（必须脱敏摘要）。
- ❌ 不是修改 AGENTS.md/CLAUDE.md/GEMINI.md 的结构（完工检查清单要求更新内联摘要）。

---

## 3. 术语与语义模型

### 核心术语

| 术语 | 定义 |
|------|------|
| **episode** | 一个显式 finish_task 闭合的任务，包含 0..N 条 trace，有完整生命周期。独立存储于 `~/.computer-use/memory/episodes/`。 |
| **segment** | 闭合的子片段：某次探索失败→换方法→验证成功，即使任务随后中断该子片段仍可沉淀。segment 通过 finish_task 的显式结构化参数传入（`segments: [{trial, result, verification, conclusion}]`），不作为自由文本解析。segment 作为 episode 的子资源，不独立存储。 |
| **candidate** | 从 episode/segment 经确定性筛选或 LLM 评估后晋升的待确认记忆。存于 `~/.computer-use/memory/candidates/`。 |
| **active memory** | 已确认可复用的结构化记忆。存于 `~/.computer-use/memory/active/`，供 start_task 检索注入。 |
| **workflow memory** | 完整成功任务的总结性记忆：目标、步骤概要、关键参数、验证方式、适用前提。 |
| **incident memory** | 失败/异常的窄范围记忆：错误模式、触发条件、止损方式、启发式区分信号。incident 即使来自不完整的 episode 也可沉淀（仅当启发性高且证据链清晰）。 |
| **curation_route** | 该条记忆晋升到当前级别的路径：`auto_deterministic`（自动确定规则）、`auto_llm`（LLM 评估晋升）、`manual`（手动导出/converge 通过）。 |
| **evidence_completeness** | 枚举：`complete`（任务正常结束、trace 完整）、`segment_only`（只有闭合子片段有效）、`partial`（中断但部分证据可用）、`raw`（仅有原始数据、无结论）。 |

### 正交模型

```
outcome (业务结果): succeeded | partial | failed | unknown
termination_reason (终止原因): normal | cancel | dead_loop | crash | stale | manual
  - normal: 显式 finish_task, cancel=False
  - cancel: 显式 finish_task, cancel=True
  - dead_loop: Agent 陷入重复错误循环后被用户或外部打断（推定：连续 >3 重试且无进展）
  - crash: 服务器/进程异常退出，task 仍为 active
  - stale: 长期 active 无更新，超过可配置最大时长
  - manual: 用户直接中断、未被上述类别覆盖

evidence_completeness (证据完整度): complete | segment_only | partial | raw
  - complete: task 正常 closed, task.status != active, 有至少一条 trace
  - segment_only: task 可能不完整，但有独立验证的闭合子片段（需额外标记）
  - partial: task 中断，但部分 trace 可用
  - raw: 只有 task.json 基本信息，trace 缺失/空

curation_route (策展路径): none | auto_deterministic | auto_llm | manual
  - none: 未进入策展管道（仅 raw episode 存档）
  - auto_deterministic: 基于规则自动晋升
  - auto_llm: LLM 评估后晋升
  - manual: 手工导出或 converge 通过
```

### 字段契约

- 现有 `task.status` (`active` / `succeeded` / `failed` / `cancelled`) 保持不变。
- `outcome` 从 `task.status` 派生：`succeeded` → `succeeded`；`failed` → `failed`；`cancelled` → `partial`。
- `termination_reason` 和 `evidence_completeness` 是 **finish_task 的显式可选字段**（由调用方 Agent 或系统填入权威值）。task.json schema_version **保持 1**，新增字段为可选，不升版本。旧文件缺失字段在读取时默认 `termination_reason=unknown`、`evidence_completeness=raw`。
- 启发式规则（关键词扫描、错误模式分析）只能产出 **suspected_termination_reason**、**suspected_evidence_completeness** 等非权威信号，标记为 `suspected: true`，不冒充已确认事实。自动消费者使用这些信号调整优先级但不替代显式字段。

---

## 4. 系统边界

### 可可靠承诺的边界

```
可见层 (MCP 内部, 可可靠事件):
  start_task / finish_task / cancel / trace 写盘 → 确定性快照

半可见层 (MCP 内部, 尽力而为):
  LLM 复盘摘要 / 策展评估 / embedding → 异步队列, 失败不阻塞主路径

不可见层 (外层 Agent):
  对话结束 / 上下文压缩 / 用户主动停止 → MCP 不可感知
 
承诺: MCP 只对显式 finish_task 做确定性的 episode 快照;
       外部终止通过 active task 的「stale」检测被动恢复,
       不虚假声称「自动识别所有外层任务结束」。
```

### 生命周期约束

finish_task 触发以下原子操作（详见 §5 架构流与 §11 各阶段实施）：
1. 写入 task.json（status 更新，schema 不升版本）
2. 有界同步写 L0 episode JSON（只含元数据 + trace_paths 引用，不读 trace 内容）
3. SQLite 队列 INSERT（同连接立即提交，幂等 `INSERT OR IGNORE`）
4. 返回 {task_id, status, episode_id, memory_capture}

**约束**：
- 同步路径只做有界原子操作：episode JSON 写盘 + SQLite 入队。不做 review_session 调用、不做 LLM 调用。
- L0 episode 是**不可变**的：写一次后不再修改。重复 finish 同一 task_id 返回已有 episode_id，不覆盖。
- `termination_reason`、`evidence_completeness`、`segments` 均是 finish_task 的**显式结构化参数**，由调用方传入。启发式扫描只产出 `suspected_*` 非权威信号供消费者参考。
- stale active 恢复：MCP 启动时或定期扫描 active task，超过 `max_stale_hours` 标记为 stale_orphan（写入 recovery log，不自动 finish），通过 reconciliation 流程（用户或 Agent 确认后 finish），生成的 episode 标记 termination_reason=stale，不进入自动策展。

### 重复 finish 的安全性与 episode hash mismatch

finish_task 当前已幂等。自动复盘路径同样幂等：若 `task_id` 对应的 episode 已存在，返回已有 `episode_id`，不重复创建、不覆盖。

哈希校验：`EpisodeStore.save_episode` 在文件已存在时比对内容哈希。哈希基于 canonical JSON（排除非确定性字段如 `created_at`、`screenshot_paths` 绝对路径，或明确其来源固定化）。不一致时保留原 L0 文件，写入 `episode_hash_mismatch` 到 audit.jsonl（含 task_id、原哈希、新哈希、差异字段列表），并在 finish_task 返回的 `memory_capture.warnings` 中可见。不自动覆盖，避免静默数据不一致。

---

## 5. 架构与数据流

```
┌─────────────────────────────────────────────────────────────────┐
│                      finish_task 完成事件                         │
└─────────────────────────┬───────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│  有界同步快照 (sync, <50ms 预算)                                   │
│  1. 组装 episode.json (基本元数据 + trace_paths 引用, 不读全量    │
│     trace 内容, 不调用 review_session)                            │
│  2. 原子写入 ~/.computer-use/memory/episodes/<task_id>.json      │
│  3. SQLite INSERT INTO curation_queue (同连接立即写)              │
│  4. 返回 episode_id + memory_capture.warnings                    │
└──────────────────────┬──────────────────────────────────────────┘
                       │
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│  SQLite 持久队列 (durable queue, WAL 模式)                        │
│  并发安全: WAL 模式 + 原子 UPDATE ... WHERE status='pending'      │
│  重启恢复: 扫描 claimed 且 lease 过期的条目, 重置为 pending       │
│  支持多进程访问同一 state root                                    │
└──────────────────────┬──────────────────────────────────────────┘
                       │ (消费端, 异步/限流)
                       ▼
┌─────────────────────────────────────────────────────────────────┐
│  策展评估 (curation_worker, 与 curator CLI 共享 §7 核心)          │
│  条件: 仅在 feature flag curation.enabled=true 时运行             │
│                                                                  │
│  A. 确定性规则 (不调用 LLM, 位于 shared curation core):           │
│     - trace_count == 0 → 不晋升                                   │
│     - 所有 trace succeeded → 晋升 L1 candidate                    │
│     - 含 failed trace + error_kind 有重复模式 → L1 incident      │
│                                                                  │
│  B. LLM 评估 (可选, 共享 llm_client):                             │
│     - 脱敏 episode 摘要 → LLM → verdict + candidate 提案         │
│     - 仅在确定性规则无法决定时调用                                  │
│                                                                  │
│  C. 晋升结果写入 (SQLite curation_state 表 + JSON 文件)           │
│     - 策展结果写入 SQLite curation_state                          │
│     - 晋升到 L1 的写入 candidates/<card_id>.json                  │
│     - 晋升到 L2 的写入 active/<card_id>.json                      │
│                                                                  │
│  D. 索引增量更新 (同 SQLite 事务)                                 │
│     - active 晋升后立即更新 FTS5 表                                │
└──────────────────────────────────────────────────────────────────┘
                          │
                          ▼
┌─────────────────────────────────────────────────────────────────┐
│  start_task(goal) 检索注入                                       │
│  1. 检查 memory_retrieval.status（ready/degraded/disabled）      │
│  2. degraded/disabled → 返回空 relevant_memories                 │
│     （标注原因，不伪装零命中）                                    │
│  3. FTS5 查询 goal（中文 bigram，见 §8）                         │
│  4. 结构化过滤: evidence_count < 2 或 confidence < min 的不召回  │
│  5. 冲突记忆过滤: retracted/superseded/contested 不注入推荐      │
│  6. 返回 top-5, 含 why_matched / applicable_preconditions /      │
│     recommended_action / confidence / evidence_count              │
│  7. 注入到 return dict: relevant_memories + memory_warnings      │
└─────────────────────────────────────────────────────────────────┘
```

### 队列设计细节

```sql
CREATE TABLE curation_queue (
    episode_id    TEXT PRIMARY KEY,
    task_id       TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'pending'
                  CHECK(status IN ('pending','claimed','completed','failed')),
    created_at    TEXT NOT NULL, claimed_at TEXT, claimed_by TEXT,
    lease_expires_at TEXT, retries INTEGER NOT NULL DEFAULT 0,
    last_error    TEXT, updated_at TEXT NOT NULL
);
```

- 入队：`INSERT OR IGNORE`（幂等）。消费：原子 `UPDATE ... WHERE status='pending' LIMIT 1`，设 lease_expires_at（默认 +60s）。
- 重启恢复：扫描租约过期的 claimed 条目重置为 pending。retries≥3 的条目保持 failed（死信不循环）。
- WAL 模式支持多进程。MCP 启动时创建 `asyncio.create_task` 协程，默认 5s 间隔。

---

## 6. 存储与 Schema

### 目录结构

```
~/.computer-use/memory/
├── episodes/          # L0: raw episode JSON（不可变，写一次）
├── candidates/        # L1: candidate memory cards
├── active/            # L2: active memory (供检索)
├── audit.jsonl        # 追加式审计事件文件
└── memory.db          # SQLite（WAL 模式）：队列 + 策展状态 + FTS 索引
```

### Episode Schema (L0, schema_version=1, 不可变)

`episode_id`, `task_id`, `created_at`, `outcome`, `termination_reason`, `evidence_completeness`, `goal`, `summary`, `trace_count`, `failed_trace_count`, `total_steps`, `error_distribution`, `total_duration_ms`, `trace_paths`, `screenshot_paths`, `segments`. curation_route 等变数据在 `curation_state` 表。

### Candidate Card Schema (L1)

`schema_version`, `card_id`, `episode_id`, `type` (workflow|incident), `curation_route`, `status` (candidate), `title`, `keywords`, `applicable_preconditions`, `recommended_action`, `evidence_count`, `confidence`, `content` (markdown), `created_at`, `promoted_at`, `merged_into`.

### Active Memory Schema (L2)

继承 L1，额外：`version`, `supersedes`, `superseded_by`, `contested`/`contested_reason`, `exported`/`exported_to`。

### SQLite 数据库

单一 SQLite 文件，WAL 模式。包含队列、策展状态、FTS 索引三组表。

**表 `curation_state`**（L0 变数据）：
```sql
CREATE TABLE curation_state (
    episode_id TEXT PRIMARY KEY REFERENCES episodes(episode_id),
    curation_route TEXT NOT NULL DEFAULT 'none', curated_by TEXT,
    curated_at TEXT, review_summary TEXT,  -- JSON
    status TEXT NOT NULL DEFAULT 'pending'
);
```

**表 `active_memories` + FTS5**：
```sql
CREATE TABLE active_memories (
    card_id TEXT PRIMARY KEY, type TEXT NOT NULL CHECK(type IN ('workflow','incident')),
    title TEXT NOT NULL, keywords TEXT NOT NULL, content TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active', confidence REAL NOT NULL DEFAULT 0.0,
    evidence_count INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL,
    supersedes TEXT, contested INTEGER NOT NULL DEFAULT 0
);
CREATE VIRTUAL TABLE active_memories_fts USING fts5(
    title, keywords, content, content='active_memories', content_rowid='rowid',
    tokenize='unicode61'
);
```

### FTS 健康

- **`PRAGMA integrity_check`**：启动时执行，失败 → `status='disabled'`。
- **FTS 查询验证**：`SELECT count(*) FROM active_memories_fts MATCH 'test'`，失败且 active_memories 有数据时告警并触发重建。
- **可重建**：原始 active `active/*.json` 为真相源。`rebuild_index()` 扫目录重建 FTS 表。
- **损坏恢复测试**：`tests/test_memory.py` 含显式 FTS 损坏→检测→重建→恢复场景。

### 索引生命周期

正常启动：integrity_check → FTS 查询验证 → `status='ready'`。异常（缺失/损坏）：后台异步重建，期间 `status='degraded'`。
- 重建：`memory.rebuild_index()` 显式 API；schema_version 不匹配时自动触发。
- Schema 版本：`PRAGMA user_version` = 1（首次创建设置）。旧版本文件做兼容转换，新写使用当前版本。
- 增量更新：策展消费者晋升 L2 后同 SQLite 事务写入 `active_memories` + `active_memories_fts`。
- 读取一致性：WAL 模式下读已提交，不阻塞写。

### 版本、回滚与 GC

- task.json `schema_version`=1（不变，新增字段为可选）；episode.json `schema_version`=1；SQLite `user_version`=1。
- 备份：无自动备份（`~/.computer-use/` 用户自行备份）；全重建只需从 episodes/ 重跑策展。
- GC：SQLite `curation_queue` 中 `status='completed'` 超过 30 天清理；`candidates/` 中 `status=rejected` 超过 30 天或 `status=promoted` 自动清理；episodes/ 保留全部。

---

## 7. 策展门控

### 确定性晋升规则

| 条件 | 晋升 |
|------|------|
| outcome=succeeded, 无 failed trace | **L1 candidate**（不是 L2）；≥2 个同模式 episode 或人工批准后才升 L2 |
| outcome=partial, 有显式 segment | L1 candidate（segment 内容入 candidate） |
| outcome=failed, error_kind 重复 ≥ 3 | L1 incident candidate, 含错误分布 |
| termination_reason=dead_loop (explicit) | L1 incident candidate, 高优先级 |
| termination_reason=dead_loop (suspected) | L1 incident candidate（降优先级, 标记 suspected） |
| evidence_completeness=raw | 不入策展（status=skipped） |
| standalone task | 不入策展, 聚合到所属 explicit task 的 episode |

### 去重、冲突与置信度管理

- **去重**：新的 candidate 与已有 candidate/active 在 `(type, title, keywords)` 上模糊匹配（FTS5 或编辑距离）。命中则增量 evidence_count，追溯原卡片证据链。
- **冲突**：新的 candidate 与 active memory 矛盾（相同情境、不同的 recommended_action）→ 写入新 candidate 并标记 `contradicts: [active_card_id]`。active card 标记 `contested: true`。不自动删除任何记录。
- **置信度衰减**：active memory 的 `confidence` 每 90 天无新证据衰减 10%（下限 0.1）。被新证据 confirming 则重置衰减计时。
- **撤回**：用户或 Agent 可显式撤回 active memory（`status=retracted` 不物理删除），同时记录撤回原因。

### 检索安全：冲突/撤回/被取代记忆的处理

- contested、superseded、retracted 状态的卡片**不得作为普通 `recommended_action` 注入**到 start_task 的 `relevant_memories` 中。
- 默认从 active recommendations 排除。若与命中项有关，在独立 `memory_warnings` 字段中返回 card IDs、冲突原因和证据，让 Agent 知晓存在争议但不当作指令。
- 自动化测试验证：contested 记忆不被常规召回注入；retracted 记忆不被召回；相关 contested 条目在 `memory_warnings` 中正确出现。

### 从 L1 到 L2 的晋升门控

单个 candidate 晋升 active (L2) 需满足以下任一条件：
1. **跨任务证据**：≥2 个独立 episode 产出同模式 candidate（自动合并后 evidence_count ≥ 2），且无冲突标记。
2. **显式人工批准**：通过 curator CLI `promote` 子命令或 converge 评审后人工确认。
3. **LLM 推荐 + 人工复核**：LLM 评估推荐 promote，且经用户确认（初始版本仅记录 LLM verdict，不自动执行）。

上述任一路径均记录 `curation_route` 和审计日志。

### LLM 评估晋升（可选，受 feature flag 控制）

- 入参：脱敏 episode 摘要（路径已脱敏、无实际输入文本、无用户文件内容）。
- 出参：`{verdict: "promote"|"reject"|"need_review", suggested_card: {type, title, keywords, content, confidence}}`.
- 仅在确定性规则无法决定时调用（即 outcome=partial 但无 segment，或 outcome=succeeded 但有少量 failed trace）。
- 成本控制：预算上限 $0.10/次；超过则跳过 LLM 评估。
- 重试：LLM 调用失败不影响 episode 存储，队列条目重试 3 次后标记 failed。

### 共享策展核心

curator CLI 和 auto worker 均通过 `computer_use/curation/{core,sanitize,llm_client}.py` 实现（确定性规则、脱敏、LLM 调用），不复制逻辑。

同 §2 非目标声明：严禁把 `curator --apply` 挂到 finish_task。自动路径的 L2 晋升仅写入本地 active/ 目录，仓库级推广需显式 export。

---

## 8. 检索注入

### CJK bigram 预处理

定义纯函数 `cjk_bigram(s: str) -> list[str]`，对输入字符串中的连续 CJK 字符序列（Unicode CJK Unified Ideographs 区块）使用重叠滑动窗口：
- 长度 `n≥2`：产生 `n-1` 个 bigram（`"保存对话框"` → `["保存", "存对", "对话", "话框"]`）。
- 长度 1：保留该字符为独立 token。
- 非 CJK 字符（ASCII、数字、标点）原样保留为独立 token。

同一 serializer 用单个 ASCII 空格（`U+0020`）连接 token list 后写入 FTS 文本列和构造 MATCH。`"保存对话框"` 规范化为 `保存 存对 对话 话框`。`unicode61`（不启用 `tokenchars`）把空格分隔的连续 CJK bigram 保留为独立 token；**禁止无分隔拼接**。serializer 配对的精确字符串断言由 `tests/test_cjk_bigram.py` 覆盖。

### start_task 集成

start_task 的返回值是新上下文 Agent 获取记忆的唯一稳定契约：

```
def start_task(goal):
    data["memory_retrieval"] = _get_memory_status()  # ready/degraded/disabled
    if mode == "explicit" and status == "ready":
        result = _retrieve_relevant_memories(goal, top_k=5)
        data["relevant_memories"] = result["memories"]
        data["memory_warnings"] = result["warnings"]
```

`_retrieve_relevant_memories`：检查 status → 应用 `cjk_bigram` 预处理 goal → FTS5 MATCH（`unicode61`，不启用 `tokenchars`）→ TOP 5 → 过滤（confidence≥0.5、evidence_count≥2、排除 retracted/superseded）→ contested 不在推荐注入，相关项在 warnings 返回。embedding/jieba 在 recall@5<0.6 或 precision@5<0.4 时评估升级。

**离线检索质量测试集**：在 `tests/test_retrieval_quality.py` 中定义 ≥8 组 `(goal, expected_card_ids, min_recall)`，含 ≥4 个中文正例、≥2 个中文负例/假阳性抑制，覆盖 workflow 与 incident 类型。设定 recall@5 ≥ 0.6 且 precision@5 ≥ 0.4 为最低门槛（非 warning-only assertion）。

### 检索结果格式

```jsonc
{ "task_id": "task-...", "memory_retrieval": {"status": "ready"},
  "relevant_memories": [{ "card_id": "mem-workflow-...", "type": "workflow",
    "why_matched": "goal 匹配 title 关键词",
    "applicable_preconditions": [...], "recommended_action": "...",
    "confidence": 0.85, "evidence_count": 3 }],
  "memory_warnings": [] }
```

standalone task 无 goal，不作语义检索。仅显式 start_task(goal=...) 保证注入。

---

## 9. 隐私与安全

### 脱敏原则

| 数据 | 脱敏处理 |
|------|---------|
| trace 中的 args.text/args.value | 写盘时已由 trace.py 的 `_sanitize_arguments` 处理（`{redacted: true, length: N}`） |
| 文件路径 | 路径正则替换为 `<USER_DIR>`（复用 curator.py 的 `_redact_paths` 逻辑） |
| 窗口标题/用户名 | 不在自动路径中显式收集；若来自 episode meta，路径脱敏 |
| 截图像素数据 | 不入自动复盘管道；有 task_id 的 episode 只引用路径 |
| LLM/embedding 请求 | 发送脱敏摘要，不包含原始输入文本、截图像素、用户文件内容 |

### 配置开关

```yaml
# config.example.yaml 新增节（用户 config.yaml 可选添加，默认全部关闭）
memory:
  enabled: false                         # 全局开关
  episode_sync: true                     # 同步快照开关（受 enabled 控制）
  queue_processing: true                 # 异步队列消费开关
  llm_evaluate: false                    # LLM 评估开关
  retrieval: false                       # start_task 检索注入开关
  min_retrieval_confidence: 0.5          # 检索最低置信度
  min_retrieval_evidence: 2              # 检索最低证据数
  max_stale_hours: 24                    # stale active 检测阈值
  queue_interval_seconds: 5              # 队列消费间隔
```

### 审计字段

所有策展/导出操作记录到 `~/.computer-use/memory/audit.jsonl`（追加写，事件涵盖 episode 创建、队列入队、策展结果、冲突/衰减/撤回、检索注入、export 各阶段）。`save_review` 报告中不含 trace 或记忆数据。

### GUI 输入安全链

本功能不调用 `core.py` 的鼠标/键盘操作，无新攻击面。

### 本地→仓库共享导出工作流

**触发**：通过 `curator export <card_id>`（不自动触发，不挂 finish_task）。

**流程**：propose（脱敏预览 + diff）→ 用户确认 → apply 追加到 `.agents/memory/MEMORY.md`（共享 curator 写入口）→ audit 事件 → 同步（SKILL.md 手动复制后运行 `pytest -k test_skill_copies_are_identical` 验证；`agent_links.py repair` 处理 AGENTS/CLAUDE/GEMINI）。

**失败与撤销**：export 失败不修改文件；已 apply 的通过 `curator revert <entry_id>` 撤销。

**double-write 规避**：写入前检查 `last_modified` 差异，存在时告警由用户决策。

---

## 10. 兼容与迁移

### 现有组件复用/重构策略

`review_task_session` 异步策展复用（不在同步快照）；`save_review` 共存不修改；`scripts/curator.py` 重构为共享核心的薄 CLI 包装（Stage 4 新增 propose/export/apply/revert）；`scripts/audit.py` Stage 4 修复路径 bug；`.agents/memory/MEMORY.md` 不变。

### 向后兼容

缺少 `memory:` 节时全部使用默认值（false）。仅改 `config.example.yaml`。schema_version 统一：task.json 保持 1（新增字段可选）；episode.json=1；SQLite user_version=1。旧文件缺失字段用安全默认值。

---

## 11. 分阶段实施

### Stage 0：基础设施（SQLite + 目录结构 + config + curation 核心模块）

**影响文件**：
- `computer_use/config.py` — 新增 `memory` 配置默认值
- `computer_use/task_session.py` — 新增 `_ensure_memory_dirs()`、SQLite 连接函数
- `computer_use/memory.py`（新）— 目录创建、episode 快照、SQLite 队列、索引
- `computer_use/curation/__init__.py`（新目录）
- `computer_use/curation/core.py` / `sanitize.py` / `llm_client.py`（新）

**测试文件**：
- `tests/test_memory.py`（新）— SQLite 队列入队/消费、episode 写盘/读回、目录创建、配置读取；含 FTS 损坏恢复测试、冷启动 fixture（预置 active card + 持久化索引）
- `tests/test_curation_core.py`（新）— 确定性规则测试、去重测试

**运行期 self-test**：确认 `sqlite_compileoption_used('ENABLE_FTS5')`；创建临时 `fts5` + `fts5vocab` 验证规范化示例恰好 4 token。失败 → `memory_retrieval.status='degraded'`。
### Stage 1：finish_task 同步快照 + 队列入队

**影响文件**：
- `computer_use/task_session.py` — `finish_task` 末尾触发同步快照 + 入队
- `computer_use/mcp_server.py` — `_dispatch_tool` 中 `finish_task` 分支传递 context
- `computer_use/tools/schemas.py` — `finish_task` schema 可选新增 `termination_reason`、`evidence_completeness`、`segments`

**核心改动**：`finish_task` 从显式参数获取 termination_reason/evidence_completeness/segments，写 task.json（schema 不升版本）。调用 `EpisodeStore.save_episode` + `CurationQueue.enqueue`。返回值新增 `episode_id` + `memory_capture.warnings`。性能预算 ≤ 50ms P95。详见 §4 生命周期约束。

**测试**：`tests/test_task_session.py`（episode 存在、队列非空）+ `tests/test_memory.py`（性能 + hash mismatch）。

### Stage 2：自愈队列 + 异步策展消费者

**影响文件**：
- `computer_use/memory.py` — curation_worker 主循环 + 确定性晋升 + LLM 评估
- `computer_use/mcp_server.py` — 启动时 `asyncio.create_task` 启动消费者
- `computer_use/config.py` — 若需消费者 interval 配置

**核心改动**：`CurationWorker.start()` 启动协程，每 `queue_interval_seconds` 原子领取条目。确定性规则/LLM 评估 → L1 candidate（不升 L2）。结果写 `curation_state` + 同事务更新 FTS。详见 §5 队列与 §7 门控。

**测试**：claim/lease、确定性晋升、LLM mock、重试上限/死信、租约过期恢复。

### Stage 3：检索注入（start_task 集成）

**影响文件**：
- `computer_use/memory.py` — `_retrieve_relevant_memories()` + FTS5 索引维护
- `computer_use/task_session.py` — `start_task` 检索调用
- `computer_use/config.py` — retrieval 配置

**核心改动**：`MemoryIndex` 实现就绪检查（含 FTS5 capability self-test，同 Stage 0）、FTS5 检索（`cjk_bigram`）、增量更新、重建 API。`start_task` 注入 `memory_retrieval.status` + `relevant_memories` + `memory_warnings`。详见 §8。

**离线测试集**：`tests/test_retrieval_quality.py`（≥8 组含中文正/负例）+ `tests/test_cjk_bigram.py`（纯函数）。

**冷启动 fixture**：`cold_start_ready`（已有持久化 FTS index → 首 start_task 命中历史记忆）、`cold_start_corrupted`、`cold_start_missing` 覆盖 ready/degraded。
### Stage 4：文档、配置、CLI 与修复

**影响文件**：
- `scripts/audit.py` — 第 405 行 `.agent/memory` → `.agents/memory`
- `docs/api.md` — 新增 finish_task 返回值 `episode_id`、`memory_capture.warnings`；start_task 返回值 `relevant_memories`、`memory_warnings`；配置 `memory.*` 说明
- `docs/deployment.md` — 新增 `~/.computer-use/memory/` 存储说明
- `skills/computer-use/SKILL.md` — 新增记忆/检索小节
- `.agents/skills/computer-use/SKILL.md` — 手动复制同步（同 `Copy-Item skills/computer-use/SKILL.md .agents/skills/computer-use/SKILL.md`），运行 `pytest tests/test_distribution_readiness.py -k test_skill_copies_are_identical -v` 验证
- `CHANGELOG.md` — 变更记录
- `docs/overview.md` — 若涉及架构变更则更新
- `scripts/curator.py` — 新增 `propose`、`export`、`apply`、`revert` 子命令（薄 CLI 包装，共享 `curation/` 核心入口）
- `tests/test_curator.py`（新）

**curator 新子命令**：`propose <card_id>`（脱敏预览 + diff + 乐观并发检查）→ `export <card_id>`（用户确认后追加到 MEMORY.md + double-write 规避）→ `apply`（现有逻辑不变，共享写入口）→ `revert <entry_id>`（按 anchor 撤销 + audit 事件）。

**SKILL 同步**：只编辑主副本 `skills/computer-use/SKILL.md`，手动复制到 `.agents/skills/computer-use/SKILL.md`，运行 `pytest -k test_skill_copies_are_identical -v` 验证。`agent_links.py repair/check` 仅用于 AGENTS/CLAUDE/GEMINI。

**AGENTS.md**：仅编辑 AGENTS.md，实施后运行 `agent_links.py repair` 同步另两份。

audit.py 路径修正是同批次独立小修，可单独回滚。

### Stage 5：feature flag 稳定与验收

无新文件改动。观察指标：episode 生成率、队列积压、检索命中率。回滚条件见 §14。

---

## 12. 文件改动清单

### 新文件

| 文件 | Stage | 职责 |
|------|-------|------|
| `computer_use/memory.py` | 0 | 记忆模块：episode 快照、SQLite 队列/索引、策展消费者 |
| `computer_use/curation/__init__.py` | 0 | 共享策展核心包 |
| `computer_use/curation/core.py` | 0 | 确定性规则、评分、去重 |
| `computer_use/curation/sanitize.py` | 0 | 脱敏（路径替换、参数清理） |
| `computer_use/curation/llm_client.py` | 0 | LLM 调用封装（预算控制、重试、mock） |
| `tests/test_memory.py` | 0~3 | 记忆模块单元测试（含 FTS 损坏恢复、冷启动 fixture） |
| `tests/test_curation_core.py` | 0 | 策展核心模块测试 |
| `tests/test_retrieval_quality.py` | 3 | 离线检索质量测试 |
| `tests/test_cjk_bigram.py` | 3 | CJK bigram 纯函数单元测试（长度 1/2/5、中英混合、标点） |
| `tests/test_curator.py` | 4 | curator CLI 子命令测试（propose/export/apply/revert） |

### 修改文件

| 文件 | Stage | 核心改动 |
|------|-------|---------|
| `computer_use/config.py` | 0 | 新增 `memory` 默认配置节（全部关闭） |
| `computer_use/task_session.py` | 1, 3 | `finish_task` 末尾 episode 快照 + SQLite 入队 + memory_capture.warnings；`start_task` 检索注入 |
| `computer_use/mcp_server.py` | 1, 2 | 服务器启动时创建 consumer 协程 |
| `computer_use/tools/schemas.py` | 1 | `finish_task` schema 可选新增 `termination_reason`、`evidence_completeness`、`segments` |
| `scripts/audit.py` | 4 | 第 405 行 `.agent/memory` → `.agents/memory` |
| `scripts/curator.py` | 4 | 新增 `propose`、`export`、`apply`、`revert` 子命令 |
| `docs/api.md` | 4 | 补充 finish_task/start_task 返回值、memory 配置说明 |
| `docs/deployment.md` | 4 | 补充 `~/.computer-use/memory/` 存储和 memory.db 说明 |
| `docs/overview.md` | 4 | 若架构变更则更新 |
| `skills/computer-use/SKILL.md` | 4 | 新增记忆/检索小节（主副本，手动复制到 `.agents/skills/computer-use/SKILL.md`） |
| `CHANGELOG.md` | 4 | 变更记录 |
| `AGENTS.md` | 4 | 更新项目记忆内联摘要（仅编辑 AGENTS.md，实施后运行 `agent_links.py repair`） |
| `config.example.yaml` | 0 | 新增 `memory:` 默认配置节（全部关闭） |

---

## 13. 测试矩阵

| 测试场景 | S | 类型 | 验证方法 |
|---------|:---:|:----:|---------|
| episode 生成/termination_reason/segment | 1 | 单元 | finish_task(succeeded/cancel/dead_loop/segments) → episode.json 正确 |
| 重复 finish 幂等/hash mismatch | 1 | 单元 | 两次 finish → 一个文件，内容不匹配时 audit+warnings，不覆盖 |
| L0 不可变/不读 trace 内容 | 1 | 单元 | 已存在 episode 不改写；写盘时不遍历 trace 内容 |
| 同步路径性能 P95<50ms | 1 | 性能 | ≥100 次本地采样 |
| stale active 不自动 finish | 1 | 单元 | 模拟超时 → stale_orphan 记录，task 仍 active |
| 隐私脱敏 | 1 | 单元 | episode JSON 无 args.text 原值 |
| 旧配置/默认全部关闭 | 0 | 单元 | 无 `memory:` 节 → 全部默认 false |
| SQLite 队列入队/持久化 | 0 | 单元 | enqueue → 条目持久；重启后可消费 |
| 队列 claim/lease/租约恢复/死信 | 2 | 单元 | claim 后隔离；租约超时可抢；3 次失败后 dead-letter |
| 确定性 L1 workflow/incident | 2 | 单元 | 全部 succeeded → workflow；含失败 → incident（都不是 L2） |
| LLM 评估（mock） | 2 | 单元 | mock LLM → 按 verdict 正确写入 |
| 共享核心 CLI/worker 一致 | 2 | 集成 | curation/core.py 两入口结果一致 |
| 去重/冲突/置信度衰减 | 2 | 单元 | 重复 → evidence_count 递增；矛盾 → contested；90 天衰减 |
| L1→L2 跨任务晋升 | 2 | 单元 | 两条同模式 episode → active/ 下 L2 |
| CJK bigram serializer 精确字符串 | 3 | 单元 | `join_tokens(cjk_bigram("保存对话框"))` → `"保存 存对 对话 话框"` |
| FTS vocab token 集断言 | 3 | 集成 | 临时 `fts5` + `fts5vocab` 验证规范化示例恰好四个 token |
| FTS5 未启用/degraded | 3 | 集成 | FTS5 编译选项缺失或行为不符 → `memory_retrieval.status='degraded'` |
| start_task 中文正/负例 | 3 | 集成 | "notepad 保存" → 命中；"打开计算器" → 不命中 |
| evidence_count/confidence 过滤 | 3 | 单元 | <2 或 <min 不召回 |
| 离线检索质量 | 3 | 集成 | ≥8 组 recall@5≥0.6 precision@5≥0.4 |
| contested 不注入/memory_warnings | 3 | 集成 | contested 不在推荐；相关项在 warning；retracted 不召回 |
| 冷启动三种 fixture | 3 | 集成 | cold_start_ready(新进程首start_task+持久化索引) → 命中历史记忆；corrupted/missing → degraded |
| FTS 损坏恢复/integrity_check | 3 | 集成 | 损坏 → 重建 → 正常；integrity 失败 → disabled |
| 索引异步初始化 | 3 | 单元 | 索引未就绪 → 返回空不阻塞 |
| curator CLI propose/export/double-write/revert | 4 | 单元 | 预览/确认写入/文件已更改告警/按 ID 撤销 |
| SKILL 同步一致性 | 4 | 集成 | `pytest -k test_skill_copies_are_identical` 通过 |
| audit.py memory 不 SKIP | 4 | 集成 | `python scripts/audit.py check` memory 检查通过 |

---

## 14. 验收标准

### 功能验收

- [x] finish_task 后 episode.json 同步生成、队列插入条目；生成失败不阻塞返回
- [x] 确定性规则：全部正常 → L1 candidate；重复错误 → L1 incident；单条不升 L2
- [x] start_task(goal=...) 返回 `relevant_memories` + `memory_retrieval.status`
- [ ] 索引未就绪时 status=degraded（含原因）；冷启动三种 fixture 就绪/损坏/缺失（当前实现为同步自检/重建，未满足该原始语义）
- [x] contested/superseded/retracted 不作为推荐注入；FTS 损坏恢复有效
- [ ] 离线检索质量 ≥8 组，recall@5 ≥ 0.6 & precision@5 ≥ 0.4（现有测试未计算量化指标）
- [x] CJK bigram 纯函数测试覆盖长度 1/2/5、混合中英文/标点
- [x] standalone 不产生 episode；重复 finish 不重复（哈希不匹配告警不覆盖）
- [x] curator propose/export/apply/revert 经 pytest 验证
- [x] SKILL 同步通过 `pytest -k test_skill_copies_are_identical -v` 验证
- [x] AGENTS.md → `agent_links.py repair` 同步

### 非功能验收

- [x] 同步 episode 写入 P95 < 50ms（≥100 次本地采样）
- [x] 队列消费不拖慢 finish_task 返回；LLM 预算超限自动跳过
- [x] active/ 去重合并，无同内容积累
- [x] `pytest tests/ -v` 全绿

---

## 15. 风险与回滚

### 风险矩阵

| 风险 | 概率 | 影响 | 缓解 |
|------|:----:|:----:|------|
| SQLite 损坏 | 低 | 中 | WAL 抗崩溃；integrity_check 检测；可删除重建 |
| LLM 虚假记忆 | 中 | 低 | llm_evaluate 默认关；单次只升 L1；L2 需跨任务证据或人工 |
| episode 写盘延迟 | 低 | 低 | 50ms 预算；IO 抖动记日志不重试 |
| SQLite 写冲突 | 低 | 低 | WAL + 原子 UPDATE |
| 检索误导 | 中 | 中 | min_confidence=0.5; evidence_count≥2; why_matched 供判断 |

### 回滚条件与策略

单文件/目录可独立回滚。回滚任一 Stage 不影响之前 Stage 已稳定运行的能力：

| Stage | 回滚操作 |
|-------|---------|
| 0 | 删除 `memory.py`、`computer_use/curation/`；`config.py` 移除 memory 默认值 |
| 1 | 移除 `finish_task` 末尾的 episode/SQLite 入队调用；恢复 finish_task schema |
| 2 | 去掉 `mcp_server.py` 的 consumer 启动代码 |
| 3 | 移除 `start_task` 的检索注入调用 |
| 4 | 仅文档、CLI 子命令和 audit.py 1 行修正，单独回滚不影响其余 Stage |

### 分阶段上线

```
Stage 0 & 1: shadow 模式 — 默认 enabled: false, 不影响现有部署
Stage 2: candidate-only — 开启队列消费, L1 candidate, L2 仅跨任务或人工批准
Stage 3: retrieval 可选 — memory.retrieval: false (默认关闭), 用户显式开启
Stage 4 & 5: 稳定 — 仅在前 3 Stage 稳定运行 2+ 轮后启用, 默认仍为 enabled: false
```

### 可观测指标

写入 `~/.computer-use/memory/audit.jsonl`（追加写）：`episode_created`、`episode_hash_mismatch`、`queue_enqueued`、`curation_started`、`curation_result`、`candidate_conflict`、`confidence_decayed`、`memory_retracted`、`retrieval_injected`、`export_proposed`、`export_applied`。

## 16. 明确不做

- ❌ 不实现自动 segment 识别（仅手动标记或 LLM 分析后产生）
- ❌ 不修改 save_review/review.py/review_report.py/trace.py 的核心逻辑
- ❌ 不把 curator --apply 挂到 finish_task；不自动写入仓库文件
- ❌ 不引入知识图谱、神经网络、守护进程、文件监听器
- ❌ 不修改 `computer_use/core.py` 或 `safety.py`

---

## 附录：关键设计决策记录

| 决策 | 选项 | 结论 | 理由 |
|------|------|------|------|
| 同步 vs 异步 episode 写盘 | 纯异步 / **同步快照+异步策展** | 同步快照+异步策展 | 同步保证基础证据不丢失；LLM 等重操作异步 |
| episode 格式 | JSON / **JSON** / YAML | JSON | 与项目已有 trace/task JSON 一致 |
| 队列格式 | **SQLite (WAL)** / JSONL / 内存 | SQLite (WAL) | 事务保障、多进程安全、租约机制、零额外依赖 |
| 检索引擎 | **SQLite FTS5** / whoosh / embedding | SQLite FTS5 | 零额外依赖，Python 内置；embedding 为未来预留 |
| feature flag 默认 | **全部关闭** / 全部开启 | 全部关闭 | 最小惊喜原则；稳定后逐步开放 |
| 本地 vs 仓库级 | **本地 `~/.computer-use/memory/`** / `.agents/memory/` | 本地隔离 | 私有运行记忆不污染仓库共享文件 |
| 单次成功晋升 | L2 active / **L1 candidate** | L1 candidate | 跨任务证据或人工批准后才升 L2 |
| 策展实现 | **共享核心模块** / 独立两份 | 共享核心模块 | curator CLI 和 auto worker 复用 `curation/core.py` |
| 索引生命周期 | 无定义 / **完整生命周期** | 完整生命周期 | 含初始化、增量更新、重建、损坏恢复、schema 版本、读取一致性 |
| 中文检索基线 | 无 / **bigram+unicode61** / jieba / embedding | bigram + unicode61 | 应用层重叠滑动窗口 bigram；零额外依赖；不达标再评估 jieba/embedding |
| stale active 处理 | **orphan/reconciliation** / 自动 finish | orphan/reconciliation | 不伪造正常 finish，需用户确认 |
| audit.py 路径 bug | 纳入 / 不纳入 | Stage 4 纳入 | 低风险 1 行修复；失败不阻断记忆闭环回滚 |
