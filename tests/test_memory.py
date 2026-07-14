from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from computer_use import memory, task_session


@pytest.fixture
def memory_env(tmp_path: Path, monkeypatch):
    tasks = tmp_path / "tasks"
    store = tmp_path / "memory"
    config = {
        "enabled": True,
        "episode_sync": True,
        "queue_processing": True,
        "llm_evaluate": False,
        "retrieval": True,
        "min_retrieval_confidence": 0.5,
        "min_retrieval_evidence": 2,
        "max_stale_hours": 24,
        "queue_interval_seconds": 0.01,
        "claim_lease_seconds": 1,
        "max_retries": 3,
    }
    monkeypatch.setattr(task_session, "task_dir", lambda: tasks)
    monkeypatch.setattr(memory, "memory_root", lambda: store)
    monkeypatch.setattr(memory, "memory_config", lambda: dict(config))
    return tasks, store, config


def _finished_task(
    goal: str = "保存记事本文档",
    summary: str = "保存成功并验证",
) -> dict:
    task_id = task_session.start_task(goal)["task_id"]
    task_session.register_trace(task_id, f"trace-{task_id[-6:]}", kind="atomic", tool="sleep")
    task_session.complete_trace(task_id, f"trace-{task_id[-6:]}", status="succeeded")
    return task_session.finish_task(task_id, summary=summary)


def _candidate(
    episode_id: str,
    *,
    action: str,
    fingerprint: str,
) -> dict:
    return {
        "schema_version": 1,
        "episode_id": episode_id,
        "card_id": f"card-{episode_id}",
        "type": "workflow",
        "status": "candidate",
        "title": "成功工作流：保存记事本文档",
        "keywords": ["save"],
        "applicable_preconditions": ["在 Windows 记事本保存文档"],
        "recommended_action": action,
        "content": action,
        "fingerprint": fingerprint,
        "topic_key": "save-notepad",
        "evidence_count": 1,
    }


def _write_candidate(candidate: dict) -> Path:
    path = (
        memory.ensure_memory_dirs()["candidates"]
        / f"{candidate['card_id']}-{candidate['episode_id']}.json"
    )
    memory.audit_store.write_json_atomic(path, candidate)
    return path


def test_finish_task_captures_immutable_episode_and_queue(memory_env) -> None:
    finished = _finished_task()
    episode_path = Path(finished["memory_capture"]["episode_path"])

    assert finished["memory_capture"]["status"] == "captured"
    assert finished["episode_id"] == finished["task_id"]
    episode = json.loads(episode_path.read_text(encoding="utf-8"))
    assert episode["outcome"] == "succeeded"
    assert episode["evidence_completeness"] == "complete"
    assert memory.CurationQueue().get(finished["task_id"])["status"] == "pending"

    before = episode_path.read_bytes()
    repeated = task_session.finish_task(finished["task_id"])
    assert episode_path.read_bytes() == before
    assert repeated["memory_capture"]["warnings"] == []


def test_episode_hash_mismatch_preserves_original(memory_env) -> None:
    finished = _finished_task()
    episode_id = finished["episode_id"]
    store = memory.EpisodeStore()
    original = store.load(episode_id)
    changed = dict(original, summary="different")

    _, warnings = store.save_episode(changed)

    assert warnings == ["episode_hash_mismatch"]
    assert store.load(episode_id) == original
    audit = (memory.memory_root() / "audit.jsonl").read_text(encoding="utf-8")
    assert "episode_hash_mismatch" in audit


def test_queue_claim_lease_and_dead_letter(memory_env) -> None:
    queue = memory.CurationQueue()
    assert queue.enqueue("ep-1") is True
    assert queue.enqueue("ep-1") is False
    assert queue.claim("worker-1", lease_seconds=60) == "ep-1"
    assert queue.claim("worker-2", lease_seconds=60) is None
    assert queue.fail("ep-1", "boom", worker_id="worker-1", max_retries=3) == "pending"
    assert queue.claim("worker-2", lease_seconds=60) == "ep-1"
    assert queue.fail("ep-1", "boom", worker_id="worker-2", max_retries=3) == "pending"
    assert queue.claim("worker-3", lease_seconds=60) == "ep-1"
    assert queue.fail("ep-1", "boom", worker_id="worker-3", max_retries=3) == "failed"
    assert queue.claim("worker-4", lease_seconds=60) is None


def test_expired_worker_cannot_complete_new_owner_lease(memory_env) -> None:
    queue = memory.CurationQueue()
    queue.enqueue("ep-lease")
    assert queue.claim("old-worker", lease_seconds=60) == "ep-lease"
    with memory._connection() as connection:
        connection.execute(
            "UPDATE curation_queue SET lease_until=? WHERE episode_id=?",
            ("2000-01-01T00:00:00+00:00", "ep-lease"),
        )
    assert queue.claim("new-worker", lease_seconds=60) == "ep-lease"

    assert queue.complete("ep-lease", "old-worker") is False
    assert queue.get("ep-lease")["claimed_by"] == "new-worker"
    assert queue.complete("ep-lease", "new-worker") is True


def test_worker_discards_result_if_lease_is_lost_before_commit(
    memory_env,
    monkeypatch,
) -> None:
    from computer_use.curation import core as curation_core

    finished = _finished_task()
    original = curation_core.evaluate_episode

    def lose_lease(episode, **kwargs):
        with memory._connection() as connection:
            connection.execute(
                "UPDATE curation_queue SET lease_until=? WHERE episode_id=?",
                ("2000-01-01T00:00:00+00:00", finished["task_id"]),
            )
        assert memory.CurationQueue().claim("new-owner", lease_seconds=60) == finished["task_id"]
        return original(episode, **kwargs)

    monkeypatch.setattr(curation_core, "evaluate_episode", lose_lease)

    memory.CurationWorker(worker_id="old-owner").process_one()

    assert list(memory.ensure_memory_dirs()["candidates"].glob("*.json")) == []
    assert memory.CurationQueue().get(finished["task_id"])["claimed_by"] == "new-owner"


def test_worker_promotes_only_after_two_matching_episodes(memory_env) -> None:
    first = _finished_task()
    worker = memory.CurationWorker(worker_id="test")
    worker.process_one()
    assert list(memory.ensure_memory_dirs()["active"].glob("*.json")) == []

    second = _finished_task()
    worker.process_one()

    active_paths = list(memory.ensure_memory_dirs()["active"].glob("*.json"))
    assert len(active_paths) == 1
    active = json.loads(active_paths[0].read_text(encoding="utf-8"))
    assert active["evidence_count"] == 2
    assert set(active["evidence_episode_ids"]) == {first["task_id"], second["task_id"]}


def test_fuzzy_candidate_merge_accepts_paraphrase(memory_env) -> None:
    worker = memory.CurationWorker(worker_id="semantic")
    first = _candidate(
        "ep-1",
        action="使用 Ctrl+S 保存并检查文件存在",
        fingerprint="fp-1",
    )
    second = _candidate(
        "ep-2",
        action="使用 Ctrl+S 保存，然后检查文件存在",
        fingerprint="fp-2",
    )
    _write_candidate(first)
    _write_candidate(second)

    assert memory.candidate_relation(first, second) == "match"
    worker._maybe_promote(second)

    active_paths = list(memory.ensure_memory_dirs()["active"].glob("*.json"))
    assert len(active_paths) == 1
    active = json.loads(active_paths[0].read_text(encoding="utf-8"))
    assert active["evidence_count"] == 2

    third = _candidate(
        "ep-3",
        action="使用 Ctrl+S 保存并检查文件是否存在",
        fingerprint="fp-3",
    )
    _write_candidate(third)
    worker._maybe_promote(third)

    assert len(list(memory.ensure_memory_dirs()["active"].glob("*.json"))) == 1
    active = json.loads(active_paths[0].read_text(encoding="utf-8"))
    assert active["evidence_count"] == 3


def test_fuzzy_candidate_merge_keeps_ambiguous_action_separate(memory_env) -> None:
    first = _candidate(
        "ep-1",
        action="使用 Ctrl+S 保存文件并检查磁盘文件存在",
        fingerprint="ambiguous-1",
    )
    second = _candidate(
        "ep-2",
        action="使用 Ctrl+S 保存文件后检查窗口标题",
        fingerprint="ambiguous-2",
    )
    _write_candidate(first)
    _write_candidate(second)

    assert memory.candidate_relation(first, second) == "ambiguous"
    memory.CurationWorker()._maybe_promote(second)
    assert list(memory.ensure_memory_dirs()["active"].glob("*.json")) == []


def test_manual_promote_records_route_evidence_and_audit(memory_env) -> None:
    candidate = _candidate(
        "ep-reviewed",
        action="人工确认后保存并验证文件",
        fingerprint="manual-fp",
    )
    path = _write_candidate(candidate)

    card = memory.promote_candidate(candidate["card_id"])

    assert card["curation_route"] == "manual_approval"
    assert card["evidence_count"] == 1
    promoted = json.loads(path.read_text(encoding="utf-8"))
    assert promoted["status"] == "promoted"
    assert promoted["merged_into"] == card["card_id"]
    audit = (memory.memory_root() / "audit.jsonl").read_text(encoding="utf-8")
    assert "candidate_promoted_manual" in audit

    from scripts import curator

    args = curator.build_parser().parse_args(
        ["promote", candidate["card_id"], "--yes"]
    )
    assert args.yes is True


def test_recovered_task_becomes_workflow_candidate(memory_env) -> None:
    task_id = task_session.start_task("recover after exploration")["task_id"]
    task_session.register_trace(task_id, "trace-failed", kind="atomic", tool="click")
    task_session.complete_trace(task_id, "trace-failed", status="failed")
    task_session.register_trace(task_id, "trace-recovered", kind="atomic", tool="click")
    task_session.complete_trace(task_id, "trace-recovered", status="succeeded")

    finished = task_session.finish_task(task_id, summary="changed approach and verified success")
    memory.CurationWorker(worker_id="test").process_one()

    assert finished["status"] == "succeeded"
    assert finished["evidence_completeness"] == "complete"
    candidate_path = next(memory.ensure_memory_dirs()["candidates"].glob("*.json"))
    candidate = json.loads(candidate_path.read_text(encoding="utf-8"))
    assert candidate["type"] == "workflow"
    assert candidate["recommended_action"] == "changed approach and verified success"


def test_retrieval_injects_active_memory_and_filters_contested(memory_env) -> None:
    base = {
        "schema_version": 1,
        "type": "workflow",
        "status": "active",
        "title": "保存记事本文档",
        "goal_pattern": "用记事本保存文本",
        "recommended_action": "使用 Ctrl+S 并验证文件存在",
        "applicable_preconditions": ["Windows 记事本"],
        "fingerprint": "fp",
        "topic_key": "topic",
        "evidence_count": 2,
        "confidence": 0.8,
        "contested": False,
    }
    memory.write_active_card(dict(base, card_id="mem-ok"))
    memory.write_active_card(
        dict(
            base,
            card_id="mem-contested",
            contested=True,
            contested_reason="conflicting evidence",
            contradicts=["mem-ok"],
        )
    )

    result = memory.retrieve_for_task("保存记事本文档")

    assert [item["card_id"] for item in result["memories"]] == ["mem-ok"]
    assert result["warnings"][0]["card_id"] == "mem-contested"


def test_fuzzy_candidate_merge_marks_conflicting_action(memory_env) -> None:
    worker = memory.CurationWorker(worker_id="test")
    _finished_task(summary="使用 Ctrl+S 后核验文件")
    worker.process_one()
    _finished_task(summary="使用 Ctrl+S 后核验文件")
    worker.process_one()

    _finished_task(summary="不要使用 Ctrl+S，改用文件菜单")
    worker.process_one()

    active_path = next(memory.ensure_memory_dirs()["active"].glob("*.json"))
    active = json.loads(active_path.read_text(encoding="utf-8"))
    assert active["contested"] is True
    assert active["contradicts"]
    result = memory.retrieve_for_task("保存记事本文档")
    assert result["memories"] == []
    assert result["warnings"][0]["reason"] == "contradictory_candidate"


def test_decay_and_retract_preserve_auditable_card(memory_env) -> None:
    old = (datetime.now(timezone.utc) - timedelta(days=100)).isoformat()
    card = {
        "card_id": "mem-lifecycle",
        "type": "incident",
        "status": "active",
        "title": "停止重复点击",
        "goal_pattern": "界面进入死循环",
        "recommended_action": "检查窗口状态",
        "fingerprint": "lifecycle",
        "topic_key": "loop",
        "evidence_count": 2,
        "confidence": 0.8,
        "contested": False,
        "updated_at": old,
    }
    memory.write_active_card(card)

    assert memory.decay_active_cards() == 1
    decayed = json.loads(
        (memory.ensure_memory_dirs()["active"] / "mem-lifecycle.json").read_text(
            encoding="utf-8"
        )
    )
    assert decayed["confidence"] == pytest.approx(0.72)

    retracted = memory.retract_card("mem-lifecycle", "superseded by safer evidence")
    assert retracted["status"] == "retracted"
    assert retracted["retracted_reason"] == "superseded by safer evidence"
    assert memory.retrieve_for_task("界面进入死循环")["memories"] == []
    audit = (memory.memory_root() / "audit.jsonl").read_text(encoding="utf-8")
    assert "confidence_decayed" in audit
    assert "memory_retracted" in audit


def test_retracted_card_is_not_reactivated_by_new_matching_evidence(memory_env) -> None:
    worker = memory.CurationWorker(worker_id="test")
    _finished_task()
    worker.process_one()
    _finished_task()
    worker.process_one()
    active_path = next(memory.ensure_memory_dirs()["active"].glob("*.json"))
    card_id = json.loads(active_path.read_text(encoding="utf-8"))["card_id"]
    memory.retract_card(card_id, "user decision")

    _finished_task()
    worker.process_one()

    paraphrase = _candidate(
        "ep-after-retract",
        action="保存成功并完成验证",
        fingerprint="different-after-retract",
    )
    _write_candidate(paraphrase)
    worker._maybe_promote(paraphrase)

    card = json.loads(active_path.read_text(encoding="utf-8"))
    assert card["status"] == "retracted"
    assert len(list(memory.ensure_memory_dirs()["active"].glob("*.json"))) == 1


def test_missing_index_is_rebuilt_from_active_json(memory_env) -> None:
    card = {
        "card_id": "mem-rebuild",
        "type": "workflow",
        "status": "active",
        "title": "保存记事本文档",
        "goal_pattern": "保存记事本文档",
        "recommended_action": "保存后验证文件",
        "fingerprint": "rebuild",
        "topic_key": "save",
        "evidence_count": 2,
        "confidence": 0.8,
        "contested": False,
    }
    memory.write_active_card(card)
    db_path = memory.memory_root() / "memory.db"
    db_path.unlink()

    result = memory.retrieve_for_task("保存记事本文档")

    assert result["memory_retrieval"] == {"status": "ready", "rebuilt": True}
    assert [item["card_id"] for item in result["memories"]] == ["mem-rebuild"]


def test_same_count_index_drift_is_rebuilt_from_card_content(memory_env) -> None:
    card = {
        "card_id": "mem-drift",
        "type": "workflow",
        "status": "active",
        "title": "旧主题",
        "goal_pattern": "旧主题",
        "recommended_action": "旧动作",
        "fingerprint": "drift",
        "topic_key": "drift",
        "evidence_count": 2,
        "confidence": 0.8,
        "contested": False,
    }
    path = memory.write_active_card(card)
    card["title"] = "保存新主题"
    card["goal_pattern"] = "保存新主题"
    path.write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")

    result = memory.retrieve_for_task("保存新主题")

    assert result["memory_retrieval"]["rebuilt"] is True
    assert [item["card_id"] for item in result["memories"]] == ["mem-drift"]


def test_corrupt_sqlite_is_quarantined_and_rebuilt(memory_env) -> None:
    card = {
        "card_id": "mem-corrupt",
        "type": "workflow",
        "status": "active",
        "title": "恢复损坏索引",
        "goal_pattern": "恢复损坏索引",
        "recommended_action": "从 JSON 重建",
        "fingerprint": "corrupt",
        "topic_key": "corrupt",
        "evidence_count": 2,
        "confidence": 0.8,
        "contested": False,
    }
    memory.write_active_card(card)
    db_path = memory.memory_root() / "memory.db"
    db_path.write_bytes(b"not-a-sqlite-database")

    recovery = memory.MemoryIndex().recover_if_corrupt()

    assert recovery["recovered"] is True
    assert recovery["rebuilt_cards"] == 1
    assert Path(recovery["quarantined"][0]).is_file()
    result = memory.retrieve_for_task("恢复损坏索引")
    assert [item["card_id"] for item in result["memories"]] == ["mem-corrupt"]


def test_worker_loop_survives_one_iteration_error(memory_env, monkeypatch) -> None:
    import asyncio

    worker = memory.CurationWorker(worker_id="resilient")
    stop = asyncio.Event()
    calls = 0

    def flaky_process() -> None:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise memory.sqlite3.OperationalError("locked")
        stop.set()

    monkeypatch.setattr(worker, "process_one", flaky_process)
    monkeypatch.setattr(memory, "decay_active_cards", lambda: 0)

    asyncio.run(worker.run(stop))

    assert calls == 2


def test_process_enrichment_does_not_retain_step_results(memory_env, monkeypatch) -> None:
    from computer_use import review

    monkeypatch.setattr(
        review,
        "review_task",
        lambda trace_id, detail: {
            "summary": {"total_steps": 1, "retry_steps": 0},
            "error_distribution": {},
            "steps": [
                {
                    "tool": "get_ui_snapshot",
                    "result": {"name": "private window text", "content": "secret"},
                }
            ],
        },
    )

    enriched = memory.CurationWorker()._enrich_episode({"trace_ids": ["trace-1"]})

    serialized = json.dumps(enriched)
    assert "private window text" not in serialized
    assert "secret" not in serialized
    assert enriched["process_summary"]["tool_sequence"] == ["get_ui_snapshot"]


def test_enrichment_marks_only_repeated_signal_as_suspected_dead_loop(
    memory_env, monkeypatch
) -> None:
    from computer_use import review

    monkeypatch.setattr(
        review,
        "review_task",
        lambda trace_id, detail: {
            "summary": {"total_steps": 4, "retry_steps": 3},
            "error_distribution": {"timeout": 3},
            "steps": [],
        },
    )

    enriched = memory.CurationWorker()._enrich_episode({"trace_ids": ["trace-1"]})

    assert enriched["suspected_termination_reason"] == "dead_loop"

    monkeypatch.setattr(
        review,
        "review_task",
        lambda trace_id, detail: {
            "summary": {"total_steps": 1, "retry_steps": 0},
            "error_distribution": {"timeout": 1},
            "steps": [],
        },
    )
    ordinary = memory.CurationWorker()._enrich_episode({"trace_ids": ["trace-2"]})
    assert "suspected_termination_reason" not in ordinary

    monkeypatch.setattr(
        review,
        "review_task",
        lambda trace_id, detail: {
            "summary": {"total_steps": 3, "retry_steps": 3},
            "error_distribution": {},
            "steps": [],
        },
    )
    retry_only = memory.CurationWorker()._enrich_episode(
        {"trace_ids": ["trace-3"]}
    )
    assert retry_only["suspected_termination_reason"] == "dead_loop"


def test_fts5_self_test_and_degraded_status(memory_env, monkeypatch) -> None:
    assert memory.fts5_capability() == (True, None)
    monkeypatch.setattr(memory, "fts5_capability", lambda: (False, "missing"))
    assert memory.MemoryIndex().status() == {"status": "degraded", "reason": "missing"}


def test_stale_task_becomes_orphan_without_finishing(memory_env) -> None:
    task = task_session.start_task("long running")
    root = Path(task["task_path"])
    data = json.loads((root / "task.json").read_text(encoding="utf-8"))
    data["updated_at"] = (datetime.now(timezone.utc) - timedelta(hours=25)).isoformat()
    (root / "task.json").write_text(json.dumps(data), encoding="utf-8")

    count = memory.record_stale_orphans([task_session.get_task(task["task_id"])])

    assert count == 1
    assert task_session.get_task(task["task_id"])["status"] == "active"
    record = memory.ensure_memory_dirs()["recovery"] / f"{task['task_id']}.json"
    assert json.loads(record.read_text(encoding="utf-8"))["status"] == "stale_orphan"


def test_sync_capture_local_p95_is_under_budget(memory_env) -> None:
    samples: list[float] = []
    for index in range(100):
        episode = {
            "schema_version": 1,
            "episode_id": f"perf-{index}",
            "task_id": f"perf-{index}",
            "outcome": "succeeded",
            "termination_reason": "normal",
            "evidence_completeness": "complete",
            "segments": [],
            "trace_paths": [],
            "trace_count": 1,
            "failed_trace_count": 0,
            "created_at": "2026-07-14T00:00:00+00:00",
        }
        started = time.perf_counter()
        memory.EpisodeStore().save_episode(episode)
        memory.CurationQueue().enqueue(episode["episode_id"])
        samples.append(time.perf_counter() - started)
    p95 = sorted(samples)[94]
    assert p95 < 0.05
