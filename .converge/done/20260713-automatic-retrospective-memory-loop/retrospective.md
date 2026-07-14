# Retrospective

terminal_decision_event_id: 91a96f7b-140f-4b22-8673-31a85c9ffbf3
terminal_decision_value: executable

## Outcome

The implementation plan converged after five outer review rounds, five executor revisions, one blank-slate blind recheck, and one advisory design review. The final blind reviewer reported `可执行`, zero blockers, and `history_isolation: passed`.

## Material changes

- Replaced mutable JSONL queue semantics with SQLite WAL claim/lease/dead-letter state.
- Kept L0 episodes immutable and moved curation state/audit outside raw evidence.
- Replaced free-text interruption keywords with structured termination/evidence/segment fields.
- Prevented one successful task from immediately becoming active workflow memory.
- Made stale tasks orphan/reconciliation records instead of fabricated finishes.
- Defined stable `start_task` retrieval output for a fresh-context agent, including ready/degraded status and conflict-safe warnings.
- Defined deterministic CJK overlapping-bigram serialization, runtime FTS5 vocabulary self-test, and Chinese positive/negative quality gates.
- Added explicit, redacted, user-approved export from local cards to repository memory.

## Interrupted-task lesson retained

Top-level interruption is not a reason to discard all evidence. A closed incident segment—especially a dead-loop trigger, detection signal, and stop condition—may become an incident candidate, while it cannot be promoted as a successful workflow without stronger evidence.

## Degradations and evidence

- OCSR `opencode run` cannot provide reliable same-instance Continue, so convergence ran in `auditable-only` mode with fresh invocations.
- Requested model/provider came from CLI configuration; the backend did not expose a model receipt. Provenance is recorded as configured, not host-observed identity.
- One fifth-round reviewer read a prior report contrary to its prompt and was disqualified from the blind-recheck role.
- The blank-slate reviewer preserved isolation and independently reproduced FTS5 tokenizer behavior. Its first temporary experiment failed, then was corrected; temporary scripts stayed outside the repository.

## Advisory design review

The design review did not reopen convergence. User disposition is pending for four implementation directions:

1. Decide whether `curation_state` must survive SQLite corruption independently of active-card JSON, or explicitly accept losing that history.
2. Specify worker shutdown semantics; lease expiry is recovery fallback, not graceful-close behavior.
3. Treat the 700-line plan as an execution blueprint to archive, not a permanently synchronized specification.
4. Prefer splitting episode store, queue/worker, and index behind a small memory facade.
