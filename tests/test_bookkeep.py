"""Tests for background bookkeeping IO."""

from __future__ import annotations

import threading
from typing import Any

import pytest

from computer_use.bookkeep import Bookkeeper


def _sorted_records(call_order: list[str]) -> list[str]:
    return call_order


def test_ordering(monkeypatch: pytest.MonkeyPatch) -> None:
    """Same-task record → complete → finish must execute in submission order."""
    import computer_use.trace as trace_module  # noqa: PLC0415
    import computer_use.task_session as task_session_module  # noqa: PLC0415

    order: list[str] = []
    lock = threading.Lock()

    def fake_record_step(*args: Any, **kwargs: Any) -> None:
        with lock:
            order.append("record_step")

    def fake_complete_trace(*args: Any, **kwargs: Any) -> None:
        with lock:
            order.append("complete_trace")

    def fake_finish_task(*args: Any, **kwargs: Any) -> None:
        with lock:
            order.append("finish_task")

    monkeypatch.setattr(trace_module, "record_step", fake_record_step)
    monkeypatch.setattr(task_session_module, "complete_trace", fake_complete_trace)
    monkeypatch.setattr(task_session_module, "finish_task", fake_finish_task)

    bk = Bookkeeper()
    bk.submit_record_step(trace_id="t1", step_index=1, tool="click", args={})
    bk.submit_complete_trace(task_id="task1", trace_id="t1", status="succeeded")
    bk.submit_finish_task(task_id="task1")
    bk.flush()

    assert order == ["record_step", "complete_trace", "finish_task"]


def test_failure_tolerance(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failing write must not prevent later writes nor propagate to submitter."""
    import computer_use.trace as trace_module  # noqa: PLC0415
    import computer_use.task_session as task_session_module  # noqa: PLC0415

    call_order: list[str] = []
    lock = threading.Lock()

    def fake_record_step(*args: Any, **kwargs: Any) -> None:
        with lock:
            call_order.append("record_step")
        raise ValueError("simulated disk error")

    def fake_complete_trace(*args: Any, **kwargs: Any) -> None:
        with lock:
            call_order.append("complete_trace")

    monkeypatch.setattr(trace_module, "record_step", fake_record_step)
    monkeypatch.setattr(task_session_module, "complete_trace", fake_complete_trace)

    bk = Bookkeeper()
    bk.submit_record_step(trace_id="t1", step_index=1, tool="click", args={})
    bk.submit_complete_trace(task_id="task1", trace_id="t1", status="succeeded")
    bk.flush()

    assert call_order == ["record_step", "complete_trace"]


def test_flush_completeness(monkeypatch: pytest.MonkeyPatch) -> None:
    """After flush, all previously submitted jobs must have been executed."""
    import computer_use.trace as trace_module  # noqa: PLC0415

    counter: int = 0
    lock = threading.Lock()

    def fake_record_step(*args: Any, **kwargs: Any) -> None:
        nonlocal counter
        with lock:
            counter += 1

    monkeypatch.setattr(trace_module, "record_step", fake_record_step)

    bk = Bookkeeper()
    n = 10
    for i in range(n):
        bk.submit_record_step(trace_id=f"t{i}", step_index=1, tool="click", args={})
    bk.flush()

    assert counter == n
