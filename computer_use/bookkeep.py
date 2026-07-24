"""Background bookkeeping IO for trace/task persistence.

Offloads synchronous fsync-heavy writes from the asyncio event loop to a
single daemon thread.  All disk writes remain atomic (tmp+rename+fsync);
they simply happen in a background thread.
"""

from __future__ import annotations

import logging
import queue
import threading
from typing import Any


logger = logging.getLogger(__name__)


class Bookkeeper:
    """Queues bookkeeping writes to a background daemon thread.

    Three submit methods mirror the synchronous trace/task_session calls:

    * ``submit_record_step``   —  ``trace.record_step(...)``
    * ``submit_complete_trace`` — ``task_session.complete_trace(...)``
    * ``submit_finish_task``   —  ``task_session.finish_task(...)``

    All three return immediately; the actual I/O happens sequentially in a
    single consumer thread (same-task ordering is guaranteed).  Write
    failures are logged and never propagated to the caller.
    """

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(
            target=_consumer_loop,
            args=(self._queue,),
            daemon=True,
            name="bookkeep",
        )
        self._thread.start()

    # ------------------------------------------------------------------
    # Public submit API
    # ------------------------------------------------------------------

    def submit_record_step(
        self,
        trace_id: str,
        step_index: int | str,
        tool: str,
        args: dict[str, Any],
        result: dict[str, Any] | str | None = None,
        duration_ms: int = 0,
        screenshot_path: str | None = None,
        ui_snapshot_path: str | None = None,
        error_kind: str | None = None,
        error_message: str | None = None,
        start_time: str | None = None,
    ) -> None:
        from computer_use import trace as trace_module

        self._queue.put((
            trace_module.record_step,
            (trace_id, step_index, tool, args),
            {
                "result": result,
                "duration_ms": duration_ms,
                "screenshot_path": screenshot_path,
                "ui_snapshot_path": ui_snapshot_path,
                "error_kind": error_kind,
                "error_message": error_message,
                "start_time": start_time,
            },
        ))

    def submit_complete_trace(
        self,
        task_id: str,
        trace_id: str,
        *,
        status: str,
    ) -> None:
        from computer_use import task_session

        self._queue.put((
            task_session.complete_trace,
            (task_id, trace_id),
            {"status": status},
        ))

    def submit_finish_task(
        self,
        task_id: str,
        *,
        summary: str | None = None,
        cancel: bool = False,
        termination_reason: str | None = None,
        evidence_completeness: str | None = None,
        segments: list[dict[str, str]] | None = None,
    ) -> None:
        from computer_use import task_session

        self._queue.put((
            task_session.finish_task,
            (task_id,),
            {
                "summary": summary,
                "cancel": cancel,
                "termination_reason": termination_reason,
                "evidence_completeness": evidence_completeness,
                "segments": segments,
            },
        ))

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    def flush(self, timeout: float = 2.0) -> None:
        """Wait for all currently queued items to finish processing.

        The background thread stays alive for future submissions.
        """
        barrier = threading.Event()
        self._queue.put(barrier)
        if not barrier.wait(timeout=timeout):
            discarded = self._drain()
            logger.warning(
                "bookkeep flush timeout (%.1f s) — discarded %d unprocessed items",
                timeout,
                discarded,
            )

    def shutdown(self, timeout: float = 2.0) -> None:
        """Flush remaining work and stop the background thread.

        After shutdown the instance must not be reused — create a new
        ``Bookkeeper`` instead.
        """
        self.flush(timeout=timeout)
        self._queue.put(None)
        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            discarded = self._drain()
            logger.warning(
                "bookkeep shutdown timeout (%.1f s) — discarded %d remaining items",
                timeout,
                discarded,
            )

    def _drain(self) -> int:
        discarded = 0
        while True:
            try:
                item = self._queue.get_nowait()
                self._queue.task_done()
                discarded += 1
                if isinstance(item, threading.Event):
                    item.set()
            except queue.Empty:
                break
        return discarded


def _consumer_loop(q: queue.Queue) -> None:
    """Background thread: pull jobs from the queue and execute them in order."""
    while True:
        item = q.get()
        if item is None:
            q.task_done()
            break
        if isinstance(item, threading.Event):
            item.set()
            q.task_done()
            continue
        func, args, kwargs = item
        try:
            func(*args, **kwargs)
        except Exception:
            logger.exception("bookkeeping job failed: %s%s", func.__name__, args)
        finally:
            q.task_done()


# ------------------------------------------------------------------
# Module-level singleton (convenience for the MCP server)
# ------------------------------------------------------------------

_bookkeeper: Bookkeeper | None = None


def _get_bookkeeper() -> Bookkeeper:
    global _bookkeeper
    if _bookkeeper is None:
        _bookkeeper = Bookkeeper()
    return _bookkeeper


def submit_record_step(
    trace_id: str,
    step_index: int | str,
    tool: str,
    args: dict[str, Any],
    result: dict[str, Any] | str | None = None,
    duration_ms: int = 0,
    screenshot_path: str | None = None,
    ui_snapshot_path: str | None = None,
    error_kind: str | None = None,
    error_message: str | None = None,
    start_time: str | None = None,
) -> None:
    _get_bookkeeper().submit_record_step(
        trace_id=trace_id,
        step_index=step_index,
        tool=tool,
        args=args,
        result=result,
        duration_ms=duration_ms,
        screenshot_path=screenshot_path,
        ui_snapshot_path=ui_snapshot_path,
        error_kind=error_kind,
        error_message=error_message,
        start_time=start_time,
    )


def submit_complete_trace(
    task_id: str,
    trace_id: str,
    *,
    status: str,
) -> None:
    _get_bookkeeper().submit_complete_trace(
        task_id=task_id,
        trace_id=trace_id,
        status=status,
    )


def submit_finish_task(
    task_id: str,
    *,
    summary: str | None = None,
    cancel: bool = False,
    termination_reason: str | None = None,
    evidence_completeness: str | None = None,
    segments: list[dict[str, str]] | None = None,
) -> None:
    _get_bookkeeper().submit_finish_task(
        task_id=task_id,
        summary=summary,
        cancel=cancel,
        termination_reason=termination_reason,
        evidence_completeness=evidence_completeness,
        segments=segments,
    )


def flush_pending(timeout: float = 2.0) -> None:
    """Flush all pending bookkeeping writes; the background thread stays alive.

    Use before synchronous reads that must observe just-submitted records
    (e.g. manifest attach, review_task, retry_step).
    """
    _get_bookkeeper().flush(timeout=timeout)


def flush_bookkeeping(timeout: float = 2.0) -> None:
    """Flush all pending bookkeeping writes and stop the background thread.

    Called at server shutdown.  Puts a sentinel, joins with timeout, and
    discards any remaining items if the thread is still alive.
    """
    global _bookkeeper
    if _bookkeeper is not None:
        _bookkeeper.shutdown(timeout=timeout)
        _bookkeeper = None


def _reset_for_testing() -> None:
    """Reset the module-level singleton for test isolation."""
    flush_bookkeeping()
