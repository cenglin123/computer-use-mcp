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
        self._state_lock = threading.Lock()
        self._closed = False
        self._failure_count = 0
        self._last_flush_status: dict[str, Any] = {
            "flushed": True,
            "pending": 0,
            "failure_count": 0,
            "flush_failure_count": 0,
        }
        self._thread = threading.Thread(
            target=_consumer_loop,
            args=(self,),
            daemon=True,
            name="bookkeep",
        )
        self._thread.start()

    # ------------------------------------------------------------------
    # Public submit API
    # ------------------------------------------------------------------

    @property
    def closed(self) -> bool:
        with self._state_lock:
            return self._closed

    def _ensure_open(self) -> None:
        with self._state_lock:
            if self._closed:
                raise RuntimeError("bookkeeper is shut down")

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
        self._ensure_open()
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
        self._ensure_open()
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
        self._ensure_open()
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

    def flush(self, timeout: float = 2.0) -> dict[str, Any]:
        """Wait for all currently queued items to finish processing.

        The background thread stays alive for future submissions.
        """
        if timeout < 0:
            raise ValueError("timeout must be non-negative")
        with self._state_lock:
            failures_before = self._failure_count
        barrier = threading.Event()
        self._queue.put(barrier)
        flushed = barrier.wait(timeout=timeout)
        # Never drain on timeout: queued trace/task records are evidence and
        # must remain available for the consumer thread to process.
        pending = 0 if flushed else max(0, self._queue.unfinished_tasks - 1)
        with self._state_lock:
            status = {
                "flushed": flushed,
                "pending": pending,
                "failure_count": self._failure_count,
                "flush_failure_count": max(0, self._failure_count - failures_before),
            }
            self._last_flush_status = status
        if not flushed:
            logger.warning(
                "bookkeep flush timeout (%.1f s) — preserving %d pending items",
                timeout,
                pending,
            )
        return status

    def status(self) -> dict[str, Any]:
        """Return the latest flush status and cumulative write failures."""
        with self._state_lock:
            status = dict(self._last_flush_status)
            status["failure_count"] = self._failure_count
        status["pending"] = max(0, self._queue.unfinished_tasks)
        return status

    def shutdown(self, timeout: float = 2.0) -> None:
        """Flush remaining work and stop the background thread.

        After shutdown the instance must not be reused — create a new
        ``Bookkeeper`` instead.
        """
        with self._state_lock:
            if self._closed:
                return
            # Reject new submissions before placing the sentinel.  Otherwise a
            # caller racing shutdown could enqueue work behind the sentinel,
            # leaving it permanently unprocessed when the thread exits.
            self._closed = True
        self.flush(timeout=timeout)
        self._queue.put(None)
        self._thread.join(timeout=timeout)
        if self._thread.is_alive():
            logger.warning(
                "bookkeep shutdown timeout (%.1f s) — preserving queued items",
                timeout,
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


def _consumer_loop(bookkeeper: Bookkeeper) -> None:
    """Background thread: pull jobs from the queue and execute them in order."""
    q = bookkeeper._queue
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
            # The queue continues after an individual write failure, but the
            # failure is exposed to manifest/review callers instead of being
            # mistaken for complete evidence.
            with bookkeeper._state_lock:
                bookkeeper._failure_count += 1
            logger.exception("bookkeeping job failed: %s%s", func.__name__, args)
        finally:
            q.task_done()


# ------------------------------------------------------------------
# Module-level singleton (convenience for the MCP server)
# ------------------------------------------------------------------

_bookkeeper: Bookkeeper | None = None
_bookkeeper_lock = threading.Lock()


def _get_bookkeeper() -> Bookkeeper:
    global _bookkeeper
    with _bookkeeper_lock:
        if _bookkeeper is None or _bookkeeper.closed:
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


def flush_pending(timeout: float = 2.0) -> dict[str, Any]:
    """Flush all pending bookkeeping writes; the background thread stays alive.

    Use before synchronous reads that must observe just-submitted records
    (e.g. manifest attach, review_task, retry_step).
    """
    return _get_bookkeeper().flush(timeout=timeout)


def bookkeeping_status() -> dict[str, Any]:
    """Return pending and failed bookkeeping state without changing the queue."""
    return _get_bookkeeper().status()


def flush_bookkeeping(timeout: float = 2.0) -> None:
    """Flush all pending bookkeeping writes and stop the background thread.

    Called at server shutdown.  Puts a sentinel and joins with timeout.  If
    the timeout expires, queued records remain available to the still-running
    consumer instead of being discarded.
    """
    global _bookkeeper
    with _bookkeeper_lock:
        current = _bookkeeper
    if current is not None:
        current.shutdown(timeout=timeout)
        # The instance is closed even if its daemon is still draining.  A
        # subsequent module-level submission must use a fresh consumer rather
        # than queue work behind the old sentinel.
        with _bookkeeper_lock:
            if _bookkeeper is current:
                _bookkeeper = None


def _reset_for_testing() -> None:
    """Reset the module-level singleton for test isolation."""
    flush_bookkeeping()
