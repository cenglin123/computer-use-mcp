# Orchestrator State

- artifact: `docs/plans/active/20260713-automatic-retrospective-memory-loop.md`
- mode: standard
- evidence_tier: auditable-only
- reason_for_degradation: `opencode run` does not expose a reliable same-instance Continue mechanism
- phase: complete
- current_round: 5
- max_outer_rounds: 5
- round_0: skipped; the draft already contains explicit goals, non-goals, stages, risks, and acceptance criteria
- reviewer_family: MiMo
- executor_family: DeepSeek
- latest_verdict: 可执行

## Round 2 blockers

- B-001 (major): the FTS Chinese tokenizer syntax/behavior and quality gate are incorrect or too weak.
- B-002 (major): contested/contradictory memories can be injected as ordinary recommendations.
- B-003 (major): the explicit, redacted, human-gated export/propose path to repository memory is not specified.
- B-004 (minor): normal cold start can silently miss retrieval for the first explicit task.

## Round 2 execution result

The plan now specifies deterministic CJK bigram indexing, conflict-safe retrieval, a human-gated repository export workflow, persistent-index cold-start readiness, observable degradation, and stronger retrieval tests. Round 3 must independently validate both closure and residual contradictions.

## Round 3 blockers

- B-001 (normalized major): the plan incorrectly uses `agent_links.py check` as SKILL-copy validation.
- B-002 (normalized minor): the CJK sliding-bigram example omits the final `话框` bigram and leaves edge rules ambiguous.

Reviewer YAML used invalid severity values (`location`); the orchestrator normalized them from consequence and scope. The reviewer's proposed trailing-singleton rule is not accepted: standard overlapping bigrams for five characters produce four bigrams and no singleton.

## Round 3 execution result

The plan was reduced from 907 to 700 lines and now includes correct skill-copy validation, overlapping CJK bigrams, explicit curator CLI implementation/tests, separate database/FTS health checks, hash mismatch diagnostics, and cold-start fixtures.

## Round 4 result

The reviewer reported zero blockers but emitted the contradictory verdict `修改后可执行`. The convergence is not terminated. Two concrete minor omissions will be fixed before the fifth and final outer review:

- add `audit.jsonl` to the runtime memory directory tree;
- specify that `cold_start_ready` is a new-process, first-task test over prior-process persisted memory and index.

## Round 4 execution result

Both omissions were fixed without design expansion. Candidate plan is 699 lines / 45,222 bytes.

## Round 5 result

The reviewer raised one major uncertainty about CJK bigrams and `unicode61`, but admitted it did not verify tokenizer behavior and proposed an invalid `tokenchars` remedy. A local deterministic FTS5 vocabulary experiment on SQLite 3.41.2 (`ENABLE_FTS5=1`) established:

- a contiguous CJK string is retained as one `unicode61` token;
- the ASCII-space-joined string `保存 存对 对话 话框` becomes four distinct bigram tokens;
- therefore the plan architecture is viable, but serialization and runtime capability checks must be explicit.

Protocol deviation: the reviewer read a prior round report despite the prompt's no-history instruction. Its fact checks are retained, but it cannot serve as the required blind recheck.

## Round 5 execution result

The plan now specifies ASCII-space token serialization, an FTS5 vocabulary self-test, degraded fallback, and exact integration assertions. Outer-loop budget is exhausted at five rounds. A single allowed blind recheck will now decide whether the candidate is executable; no further artifact edits are allowed unless convergence terminates non-successfully.

## Blind recheck result

- verdict: 可执行
- blockers: 0
- history isolation: passed
- artifact changes after review: none
- convergence status: achieved; advisory design review completed
- blind_recheck_required: true
- design_review_required: true
- terminal_decision: executable (blank-slate blind recheck)

## Design review result

Single-round advisory review completed. No verdict was emitted and the plan was not modified. Four highlights are recorded in `design-review.md`: recoverability of `curation_state`, worker shutdown semantics, plan-as-blueprint maintenance cost, and the risk of a monolithic `memory.py`.

## Round 1 blockers

- B-001 (major): synchronous episode snapshot semantics and the `<50ms` acceptance target are contradictory/unsubstantiated.
- B-002 (major): FTS index initial build, incremental update, staleness recovery, and query consistency lifecycle are unspecified.

## Round 1 execution result

DeepSeek rewrote the plan to use structured interruption fields, immutable episodes, SQLite WAL queue/index state, conservative promotion, orphan reconciliation, and a single default-off configuration. Round 2 must verify the result independently; no blocker is considered closed merely because the executor claimed it was fixed.

## Mechanically verified consistency defects for the executor

- Task schema version is said to rise to 2 in §3 but remain 1 in §10.
- L0 is called immutable, while §4 says its episode file is overwritten.
- Memory defaults alternate between `enabled: true` and `enabled: false`.
- JSONL examples model mutable `pending/processing` status without defining append-only state events or safe multi-process claiming.
- The plan derives interruption semantics and closed segments from free-text keywords/markers despite the repository preference for structured signals.
- A single success is promoted directly to active L2 memory without a cross-task evidence threshold.
- Stale active tasks are automatically finished, which conflates orphan reconciliation with a known task termination.
- The change list mentions `config.yaml` but omits the public `config.example.yaml`; it also lists `pyproject.toml` as unchanged.
- The plan duplicates curator LLM logic instead of specifying a reusable shared curation core.

## Artifact contract

The artifact is an implementation plan, not an implementation. It must be executable after user approval and must cover:

1. Lifecycle-triggered retrospective for normally finished tasks.
2. Evidence-aware salvage of interrupted tasks, especially dead-loop incidents, without treating all interruptions as reusable workflows.
3. Conservative promotion from raw evidence to reusable memory.
4. Retrieval and pre-execution injection visible to a fresh-context agent.
5. Privacy, concurrency, failure isolation, observability, migration, rollback, and testable acceptance criteria.
6. A staged, file-grounded change list that follows this repository's documentation and safety rules.

## Parking decisions to verify

- No graph database in the initial implementation.
- No always-on external daemon in the initial implementation.
- No mandatory embeddings or remote vector service in the initial implementation.
- No automatic publication of raw local traces into repository-shared memory.
- No attempt to retrofit pre-action retrieval into standalone calls that do not participate in a task session.
