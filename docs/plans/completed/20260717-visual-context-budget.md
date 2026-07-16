# Visual context budget hardening

## Problem

Long Computer Use sessions can accumulate many full-screen images in the host
conversation. The MCP server cannot delete historical `ImageContent` owned by
the host, but it can bound images emitted through its own inline screenshot
path and keep oversized review output out of the conversation.

Observed evidence from task `task-20260716-143514-xvpvr6`:

- 56 traces / 171 steps;
- repeated 1920×1080 screenshot reads;
- `review_task_session(detail=true)` produced about 50K tokens;
- wall-clock time was dominated by agent gaps rather than GUI tool execution.

## Scope

1. Add a per-explicit-task hard budget for `screenshot(include_image=true)`.
   The default permits three inline images per task. Further screenshots still
   save successfully but return path-only with a stable structured warning:
   `inline_image=false`, `inline_image_skipped=context_budget_exhausted`, and
   numeric `visual_context={limit, used, remaining}`.
2. Snapshot the configured limit when a new explicit task starts. Reserve an
   inline slot only after encoding and payload-size checks succeed. Use
   exclusive slot-file creation under the task directory so concurrent calls
   and multiple server processes cannot emit more images than the limit.
   Path-only calls, encoding failures, and oversized payloads consume no slot.
   Old active tasks lazily adopt the current default and start counting from
   zero after upgrade because historical inline reads were not recorded.
3. Expose derived numeric visual-budget state through `get_task` / `list_tasks`;
   do not copy image bytes into task metadata. Only records whose persisted
   `mode` is `explicit` are limited; standalone calls retain existing behavior.
4. Add `review_task_session(summary_only=true)` so retrospective gathering can
   return aggregate statistics without embedding every trace and step.
   `summary_only` takes precedence over `detail`, omits `traces`, and adds
   aggregate review-failure counts so missing/malformed traces remain visible.
   The default remains backward compatible for `review_report.py`.
5. Update tool schemas and the distributed Computer Use skill to route visual
   reads through tracked inline screenshots, use crops after orientation, and
   state the boundary precisely: exhaustion requires path-only operation, or a
   new host conversation **and** a new explicit task to regain inline budget.
   The budget cannot govern host-side `view_image`/ReadMediaFile calls or remove
   images already in host history.
6. Change retrospective guidance to request `summary_only=true` first and use
   `review_task(detail=true)` only for a small set of decisive traces.
7. Add regression tests and a bugfix document.

## Non-goals

- The MCP server will not claim it can remove images already stored in a host
  conversation; true rolling-history compaction requires client support.
- This version does not provide a budget reset for an existing task; reset
  would hide the fact that old images remain in the same host conversation.
- Do not block path-only screenshots, trace evidence capture, or crop creation.
- Do not delete old screenshot files automatically.

## Expected files

- `computer_use/task_session.py`
- `computer_use/config.py`
- `computer_use/mcp_server.py`
- `computer_use/review.py`
- `computer_use/tools/schemas.py`
- `tests/test_task_session.py`
- `tests/test_mcp_server.py`
- `tests/test_review.py`
- `skills/computer-use/SKILL.md`
- `.agents/skills/computer-use/SKILL.md`
- `config.example.yaml`
- `docs/api.md` or `docs/pitfalls.md`
- `docs/problems/bugfix/visual-context-accumulation.md`

## Verification

1. Fourth inline screenshot in one explicit task degrades to path-only with
   `context_budget_exhausted`; the first three still return `ImageContent`.
2. The fourth screenshot file, sidecar, and trace still exist. Path-only
   screenshots remain unlimited and do not consume budget; encoding failure
   and oversized inline payloads also consume no budget.
3. Concurrent inline calls cannot reserve more than three slots. Counts survive
   server restart; two explicit tasks have independent budgets.
4. Standalone screenshots, including an explicitly referenced standalone task,
   retain existing behavior. Old/missing/closed tasks and old task JSON remain
   safe and backward compatible. Invalid configuration falls back to 3.
5. `summary_only=true` omits the `traces` array while retaining counts, errors,
   and timing breakdown.
6. Summary tests cover zero traces, missing/malformed trace review, and
   `detail=true + summary_only=true`; schema and dispatch tests pass.
7. Relevant tests and then `pytest tests/ -v` pass.
8. Skill copies remain identical; CRLF check passes.

## Completion

- Implemented on 2026-07-17.
- Full suite: `python -m pytest tests/ -v` → 518 passed, 3 skipped.
- Independent execution review initially found YAML, malformed-trace, closed-task
  compatibility, and conflicting Skill guidance issues; all were corrected.
- Final independent verdict: passed.
