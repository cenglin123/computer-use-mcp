"""Local task episodes, curation queue, and retrieval index."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from computer_use import audit_store
from computer_use.config import load_config


logger = logging.getLogger(__name__)
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+|[A-Za-z0-9_]+")
_AUDIT_LOCK = threading.Lock()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def memory_config() -> dict[str, Any]:
    return dict(load_config().get("memory", {}))


def memory_root() -> Path:
    root = Path.home() / ".computer-use" / "memory"
    root.mkdir(parents=True, exist_ok=True)
    return root


def ensure_memory_dirs() -> dict[str, Path]:
    root = memory_root()
    paths = {
        "root": root,
        "episodes": root / "episodes",
        "candidates": root / "candidates",
        "active": root / "active",
        "recovery": root / "recovery",
    }
    for path in paths.values():
        path.mkdir(parents=True, exist_ok=True)
    return paths


def _canonical_payload(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _payload_hash(data: dict[str, Any]) -> str:
    return hashlib.sha256(_canonical_payload(data).encode("utf-8")).hexdigest()


def append_audit(event: str, **fields: Any) -> None:
    path = ensure_memory_dirs()["root"] / "audit.jsonl"
    record = {"schema_version": 1, "event": event, "created_at": _now(), **fields}
    with _AUDIT_LOCK, open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")


def cjk_bigram(value: str) -> list[str]:
    """Return overlapping CJK bigrams and normalized Latin/number tokens."""
    if not value:
        return []
    tokens: list[str] = []
    for match in _CJK_RE.finditer(value):
        part = match.group(0)
        if "\u4e00" <= part[0] <= "\u9fff":
            if len(part) == 1:
                tokens.append(part)
            else:
                tokens.extend(part[index : index + 2] for index in range(len(part) - 1))
        else:
            tokens.append(part.casefold())
    return tokens


def _token_jaccard(left: str, right: str) -> float:
    left_tokens = set(cjk_bigram(left))
    right_tokens = set(cjk_bigram(right))
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def _candidate_context(candidate: dict[str, Any]) -> str:
    preconditions = candidate.get("applicable_preconditions") or []
    if isinstance(preconditions, str):
        preconditions = [preconditions]
    goal_pattern = candidate.get("goal_pattern")
    if goal_pattern:
        preconditions = [*preconditions, goal_pattern]
    keywords = candidate.get("keywords") or []
    if isinstance(keywords, str):
        keywords = [keywords]
    return " ".join(
        [
            str(candidate.get("type") or ""),
            str(candidate.get("title") or ""),
            *(str(item) for item in keywords),
            *(str(item) for item in preconditions),
        ]
    )


def candidate_relation(left: dict[str, Any], right: dict[str, Any]) -> str:
    """Classify two memory records using deterministic semantic thresholds."""

    if left.get("fingerprint") and left.get("fingerprint") == right.get("fingerprint"):
        return "match"
    if left.get("type") != right.get("type"):
        return "different"
    context_score = _token_jaccard(
        _candidate_context(left), _candidate_context(right)
    )
    action_score = _token_jaccard(
        str(left.get("recommended_action") or ""),
        str(right.get("recommended_action") or ""),
    )
    if context_score >= 0.65 and action_score >= 0.55:
        return "match"
    if context_score >= 0.65 and action_score < 0.35:
        return "conflict"
    if context_score >= 0.65:
        return "ambiguous"
    return "different"


def serialize_search_text(value: str) -> str:
    """Serialize tokens with the U+0020 boundary expected by FTS5 unicode61."""
    return " ".join(cjk_bigram(value))


def _card_search_text(card: dict[str, Any]) -> str:
    return serialize_search_text(
        " ".join(
            str(card.get(field, ""))
            for field in ("title", "goal_pattern", "recommended_action", "type")
        )
    )


def _connect() -> sqlite3.Connection:
    paths = ensure_memory_dirs()
    connection = sqlite3.connect(paths["root"] / "memory.db", timeout=0.05)
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout=50")
        connection.execute("PRAGMA journal_mode=WAL")
        connection.execute("PRAGMA foreign_keys=ON")
        _ensure_schema(connection)
        return connection
    except Exception:
        connection.close()
        raise


@contextmanager
def _connection():
    connection = _connect()
    try:
        with connection:
            yield connection
    finally:
        connection.close()


def _ensure_schema(connection: sqlite3.Connection) -> None:
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS curation_queue (
            episode_id TEXT PRIMARY KEY,
            status TEXT NOT NULL DEFAULT 'pending',
            claimed_by TEXT,
            lease_until TEXT,
            retries INTEGER NOT NULL DEFAULT 0,
            last_error TEXT,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS curation_state (
            episode_id TEXT PRIMARY KEY,
            candidate_id TEXT,
            route TEXT NOT NULL DEFAULT 'none',
            status TEXT NOT NULL,
            curated_at TEXT,
            detail TEXT
        );
        CREATE TABLE IF NOT EXISTS active_memories (
            card_id TEXT PRIMARY KEY,
            status TEXT NOT NULL,
            confidence REAL NOT NULL,
            evidence_count INTEGER NOT NULL,
            fingerprint TEXT NOT NULL,
            topic_key TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        PRAGMA user_version=1;
        """
    )
    connection.execute(
        "CREATE VIRTUAL TABLE IF NOT EXISTS active_memories_fts "
        "USING fts5(card_id UNINDEXED, search_text, tokenize='unicode61')"
    )
    connection.commit()


def fts5_capability() -> tuple[bool, str | None]:
    """Verify FTS5 and the exact CJK token serialization contract."""
    try:
        with _connection() as connection:
            enabled = connection.execute(
                "SELECT sqlite_compileoption_used('ENABLE_FTS5')"
            ).fetchone()[0]
            if not enabled:
                return False, "sqlite_not_compiled_with_fts5"
            connection.execute("DROP TABLE IF EXISTS temp._memory_fts_test")
            connection.execute("DROP TABLE IF EXISTS temp._memory_fts_vocab")
            connection.execute(
                "CREATE VIRTUAL TABLE temp._memory_fts_test USING fts5(value, tokenize='unicode61')"
            )
            connection.execute(
                "INSERT INTO temp._memory_fts_test(value) VALUES (?)",
                (serialize_search_text("保存对话框"),),
            )
            connection.execute(
                "CREATE VIRTUAL TABLE temp._memory_fts_vocab "
                "USING fts5vocab(_memory_fts_test, 'row')"
            )
            terms = {
                row[0]
                for row in connection.execute(
                    "SELECT term FROM temp._memory_fts_vocab ORDER BY term"
                )
            }
            expected = {"保存", "存对", "对话", "话框"}
            if terms != expected:
                return False, f"unexpected_fts5_tokens:{sorted(terms)}"
        return True, None
    except (sqlite3.Error, OSError) as exc:
        return False, f"fts5_self_test_failed:{type(exc).__name__}"


class EpisodeStore:
    """Write-once storage for deterministic task episode snapshots."""

    def __init__(self, root: Path | None = None):
        self.root = root or ensure_memory_dirs()["episodes"]
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, episode_id: str) -> Path:
        return self.root / f"{episode_id}.json"

    def save_episode(self, episode: dict[str, Any]) -> tuple[Path, list[str]]:
        episode_id = str(episode["episode_id"])
        path = self.path_for(episode_id)
        warnings: list[str] = []
        if path.exists():
            existing = json.loads(path.read_text(encoding="utf-8"))
            if _payload_hash(existing) != _payload_hash(episode):
                warnings.append("episode_hash_mismatch")
                append_audit(
                    "episode_hash_mismatch",
                    episode_id=episode_id,
                    original_hash=_payload_hash(existing),
                    new_hash=_payload_hash(episode),
                )
            return path, warnings
        audit_store.write_json_atomic(path, episode)
        append_audit("episode_created", episode_id=episode_id, path=str(path))
        return path, warnings

    def load(self, episode_id: str) -> dict[str, Any]:
        return json.loads(self.path_for(episode_id).read_text(encoding="utf-8"))


def build_episode(task: dict[str, Any]) -> dict[str, Any]:
    task_path = Path(str(task.get("task_path", "")))
    trace_paths = [
        str(task_path / "traces" / f"{trace.get('trace_id')}.json")
        for trace in task.get("traces", [])
        if trace.get("trace_id")
    ]
    status = str(task.get("status", "unknown"))
    outcome = {
        "succeeded": "succeeded",
        "failed": "failed",
        "cancelled": "partial",
    }.get(status, "unknown")
    return {
        "schema_version": 1,
        "episode_id": task["task_id"],
        "task_id": task["task_id"],
        "goal": task.get("goal"),
        "summary": task.get("summary"),
        "outcome": outcome,
        "termination_reason": task.get("termination_reason", "unknown"),
        "suspected_termination_reason": task.get("suspected_termination_reason"),
        "evidence_completeness": task.get("evidence_completeness", "raw"),
        "segments": list(task.get("segments") or []),
        "trace_ids": [
            str(trace.get("trace_id"))
            for trace in task.get("traces", [])
            if trace.get("trace_id")
        ],
        "trace_paths": trace_paths,
        "trace_count": int(task.get("trace_count", 0)),
        "failed_trace_count": int(task.get("failed_trace_count", 0)),
        "created_at": task.get("finished_at") or task.get("updated_at"),
    }


class CurationQueue:
    def enqueue(self, episode_id: str) -> bool:
        now = _now()
        with _connection() as connection:
            cursor = connection.execute(
                "INSERT OR IGNORE INTO curation_queue "
                "(episode_id, status, created_at, updated_at) VALUES (?, 'pending', ?, ?)",
                (episode_id, now, now),
            )
        created = cursor.rowcount == 1
        if created:
            append_audit("queue_enqueued", episode_id=episode_id)
        return created

    def claim(self, worker_id: str, lease_seconds: int = 60) -> str | None:
        now = datetime.now(timezone.utc)
        now_text = now.isoformat(timespec="milliseconds")
        lease_until = (now + timedelta(seconds=lease_seconds)).isoformat(
            timespec="milliseconds"
        )
        with _connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT episode_id FROM curation_queue "
                "WHERE status='pending' OR (status='claimed' AND lease_until < ?) "
                "ORDER BY created_at LIMIT 1",
                (now_text,),
            ).fetchone()
            if row is None:
                connection.commit()
                return None
            episode_id = str(row[0])
            updated = connection.execute(
                "UPDATE curation_queue SET status='claimed', claimed_by=?, lease_until=?, "
                "updated_at=? WHERE episode_id=? AND "
                "(status='pending' OR (status='claimed' AND lease_until < ?))",
                (worker_id, lease_until, now_text, episode_id, now_text),
            ).rowcount
            connection.commit()
        return episode_id if updated == 1 else None

    def complete(self, episode_id: str, worker_id: str) -> bool:
        now = _now()
        with _connection() as connection:
            updated = connection.execute(
                "UPDATE curation_queue SET status='completed', lease_until=NULL, "
                "updated_at=? WHERE episode_id=? AND status='claimed' "
                "AND claimed_by=? AND lease_until>=?",
                (now, episode_id, worker_id, now),
            ).rowcount
        return updated == 1

    def renew(self, episode_id: str, worker_id: str, lease_seconds: int) -> bool:
        now = datetime.now(timezone.utc)
        now_text = now.isoformat(timespec="milliseconds")
        lease_until = (now + timedelta(seconds=lease_seconds)).isoformat(
            timespec="milliseconds"
        )
        with _connection() as connection:
            updated = connection.execute(
                "UPDATE curation_queue SET lease_until=?, updated_at=? "
                "WHERE episode_id=? AND status='claimed' AND claimed_by=? "
                "AND lease_until>=?",
                (lease_until, now_text, episode_id, worker_id, now_text),
            ).rowcount
        return updated == 1

    def fail(
        self,
        episode_id: str,
        error: str,
        *,
        worker_id: str,
        max_retries: int = 3,
    ) -> str:
        now = _now()
        with _connection() as connection:
            row = connection.execute(
                "SELECT retries FROM curation_queue WHERE episode_id=? "
                "AND status='claimed' AND claimed_by=? AND lease_until>=?",
                (episode_id, worker_id, now),
            ).fetchone()
            if row is None:
                return "lease_lost"
            retries = int(row[0] if row else 0) + 1
            status = "failed" if retries >= max_retries else "pending"
            connection.execute(
                "UPDATE curation_queue SET status=?, retries=?, last_error=?, "
                "claimed_by=NULL, lease_until=NULL, updated_at=? WHERE episode_id=?",
                (status, retries, error[:500], _now(), episode_id),
            )
        return status

    def get(self, episode_id: str) -> dict[str, Any] | None:
        with _connection() as connection:
            row = connection.execute(
                "SELECT * FROM curation_queue WHERE episode_id=?", (episode_id,)
            ).fetchone()
        return dict(row) if row else None


class MemoryIndex:
    def recover_if_corrupt(self) -> dict[str, Any]:
        """Quarantine a corrupt SQLite index and rebuild it from JSON truth."""
        ok, reason = fts5_capability()
        if ok or not reason or "DatabaseError" not in reason:
            return {"recovered": False, "reason": reason}
        paths = ensure_memory_dirs()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")
        quarantined: list[str] = []
        for suffix in ("", "-wal", "-shm"):
            source = paths["root"] / f"memory.db{suffix}"
            if not source.exists():
                continue
            target = paths["recovery"] / f"memory-{stamp}.db{suffix}.corrupt"
            source.replace(target)
            quarantined.append(str(target))
        rebuilt = self.rebuild()
        queue = CurationQueue()
        for episode_path in paths["episodes"].glob("*.json"):
            queue.enqueue(episode_path.stem)
        append_audit(
            "index_recovered",
            reason=reason,
            quarantined=quarantined,
            rebuilt_cards=rebuilt,
        )
        return {
            "recovered": True,
            "reason": reason,
            "quarantined": quarantined,
            "rebuilt_cards": rebuilt,
        }

    def status(self) -> dict[str, Any]:
        config = memory_config()
        if not config.get("enabled") or not config.get("retrieval"):
            return {"status": "disabled", "reason": "retrieval_disabled"}
        ok, reason = fts5_capability()
        if not ok:
            return {"status": "degraded", "reason": reason}
        try:
            disk_state: set[tuple[Any, ...]] = set()
            for path in ensure_memory_dirs()["active"].glob("*.json"):
                card = json.loads(path.read_text(encoding="utf-8"))
                disk_state.add(
                    (
                        str(card["card_id"]),
                        str(card.get("status", "active")),
                        float(card.get("confidence", 0.0)),
                        int(card.get("evidence_count", 0)),
                        str(card.get("fingerprint", "")),
                        str(card.get("topic_key", "")),
                        _card_search_text(card),
                    )
                )
            with _connection() as connection:
                indexed_state = {
                    tuple(row)
                    for row in connection.execute(
                        "SELECT a.card_id, a.status, a.confidence, a.evidence_count, "
                        "a.fingerprint, a.topic_key, f.search_text "
                        "FROM active_memories a LEFT JOIN active_memories_fts f "
                        "ON f.card_id=a.card_id"
                    )
                }
            rebuilt = disk_state != indexed_state
            if rebuilt:
                self.rebuild()
            return {"status": "ready", "rebuilt": rebuilt}
        except (OSError, sqlite3.Error, ValueError) as exc:
            return {
                "status": "degraded",
                "reason": f"index_check_failed:{type(exc).__name__}",
            }

    def index_card(self, card: dict[str, Any]) -> None:
        card_id = str(card["card_id"])
        search_text = _card_search_text(card)
        with _connection() as connection:
            connection.execute(
                "INSERT INTO active_memories "
                "(card_id, status, confidence, evidence_count, fingerprint, topic_key, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(card_id) DO UPDATE SET status=excluded.status, "
                "confidence=excluded.confidence, evidence_count=excluded.evidence_count, "
                "fingerprint=excluded.fingerprint, topic_key=excluded.topic_key, "
                "updated_at=excluded.updated_at",
                (
                    card_id,
                    card.get("status", "active"),
                    float(card.get("confidence", 0.0)),
                    int(card.get("evidence_count", 0)),
                    card.get("fingerprint", ""),
                    card.get("topic_key", ""),
                    _now(),
                ),
            )
            connection.execute(
                "DELETE FROM active_memories_fts WHERE card_id=?", (card_id,)
            )
            connection.execute(
                "INSERT INTO active_memories_fts(card_id, search_text) VALUES (?, ?)",
                (card_id, search_text),
            )

    def rebuild(self) -> int:
        paths = ensure_memory_dirs()
        with _connection() as connection:
            connection.execute("DELETE FROM active_memories_fts")
            connection.execute("DELETE FROM active_memories")
        count = 0
        for path in paths["active"].glob("*.json"):
            try:
                self.index_card(json.loads(path.read_text(encoding="utf-8")))
                count += 1
            except (OSError, ValueError, sqlite3.Error):
                logger.exception("Failed to rebuild memory card %s", path)
        return count

    def retrieve(self, goal: str, top_k: int = 5) -> dict[str, Any]:
        state = self.status()
        if state["status"] != "ready":
            return {"memory_retrieval": state, "memories": [], "warnings": []}
        tokens = cjk_bigram(goal)
        if not tokens:
            return {"memory_retrieval": state, "memories": [], "warnings": []}
        match = " OR ".join(f'"{token.replace(chr(34), chr(34) * 2)}"' for token in tokens)
        config = memory_config()
        try:
            with _connection() as connection:
                rows = connection.execute(
                    "SELECT f.card_id, bm25(active_memories_fts) AS rank "
                    "FROM active_memories_fts f JOIN active_memories a ON a.card_id=f.card_id "
                    "WHERE active_memories_fts MATCH ? AND a.status='active' "
                    "AND a.confidence>=? AND a.evidence_count>=? ORDER BY rank LIMIT ?",
                    (
                        match,
                        float(config.get("min_retrieval_confidence", 0.5)),
                        int(config.get("min_retrieval_evidence", 2)),
                        top_k,
                    ),
                ).fetchall()
        except sqlite3.Error as exc:
            return {
                "memory_retrieval": {
                    "status": "degraded",
                    "reason": f"query_failed:{type(exc).__name__}",
                },
                "memories": [],
                "warnings": [],
            }
        paths = ensure_memory_dirs()
        memories: list[dict[str, Any]] = []
        warnings: list[dict[str, Any]] = []
        for row in rows:
            path = paths["active"] / f"{row['card_id']}.json"
            if not path.exists():
                continue
            card = json.loads(path.read_text(encoding="utf-8"))
            if card.get("contested"):
                warnings.append(
                    {
                        "card_id": card["card_id"],
                        "reason": card.get("contested_reason", "contested"),
                        "contradicts": card.get("contradicts", []),
                    }
                )
                continue
            if card.get("status") in {"retracted", "superseded"}:
                continue
            memories.append(
                {
                    "card_id": card["card_id"],
                    "type": card.get("type"),
                    "why_matched": "goal matched indexed memory tokens",
                    "applicable_preconditions": card.get(
                        "applicable_preconditions", []
                    ),
                    "recommended_action": card.get("recommended_action"),
                    "confidence": card.get("confidence"),
                    "evidence_count": card.get("evidence_count"),
                }
            )
        if memories:
            append_audit(
                "retrieval_injected",
                card_ids=[memory["card_id"] for memory in memories],
            )
        return {"memory_retrieval": state, "memories": memories, "warnings": warnings}


def write_active_card(card: dict[str, Any]) -> Path:
    path = ensure_memory_dirs()["active"] / f"{card['card_id']}.json"
    audit_store.write_json_atomic(path, card)
    MemoryIndex().index_card(card)
    return path


def _candidate_files() -> list[tuple[Path, dict[str, Any]]]:
    records: list[tuple[Path, dict[str, Any]]] = []
    for path in ensure_memory_dirs()["candidates"].glob("*.json"):
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        records.append((path, item))
    return records


def _matching_active_card(candidate: dict[str, Any]) -> dict[str, Any] | None:
    for path in ensure_memory_dirs()["active"].glob("*.json"):
        try:
            card = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (
            card.get("status") == "active"
            and not card.get("contested")
            and candidate_relation(card, candidate) == "match"
        ):
            return card
    return None


def _promote_candidate_group(
    representative: dict[str, Any],
    matching: list[tuple[Path, dict[str, Any]]],
    *,
    route: str,
) -> dict[str, Any] | None:
    group_candidates = [representative, *(item for _, item in matching)]
    episode_ids = sorted(
        {
            str(item.get("episode_id"))
            for _, item in matching
            if item.get("episode_id")
        }
    )
    for path in ensure_memory_dirs()["active"].glob("*.json"):
        try:
            prior = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if prior.get("status") not in {"retracted", "superseded"}:
            continue
        if any(
            candidate_relation(prior, item) == "match"
            for item in group_candidates
        ):
            append_audit(
                "promotion_blocked_by_status",
                card_id=prior["card_id"],
                status=prior.get("status"),
            )
            return None
    existing = next(
        (
            card
            for candidate in group_candidates
            if (card := _matching_active_card(candidate)) is not None
        ),
        None,
    )
    if existing is not None:
        episode_ids = sorted(
            set(existing.get("evidence_episode_ids", [])) | set(episode_ids)
        )
        card = dict(existing)
        card["evidence_episode_ids"] = episode_ids
        card["evidence_count"] = len(episode_ids)
        card["confidence"] = min(0.95, 0.6 + 0.1 * len(episode_ids))
        card["promotion_routes"] = sorted(
            set(card.get("promotion_routes", [])) | {route}
        )
        if route == "manual_approval":
            card["curation_route"] = route
        card["updated_at"] = _now()
    else:
        digest = hashlib.sha256(
            str(representative["fingerprint"]).encode("utf-8")
        ).hexdigest()[:16]
        existing_path = ensure_memory_dirs()["active"] / f"mem-{digest}.json"
        if existing_path.exists():
            prior = json.loads(existing_path.read_text(encoding="utf-8"))
            if prior.get("status") in {"retracted", "superseded"}:
                append_audit(
                    "promotion_blocked_by_status",
                    card_id=prior["card_id"],
                    status=prior.get("status"),
                )
                return None
        card = {
            "schema_version": 1,
            "card_id": f"mem-{digest}",
            "type": representative["type"],
            "status": "active",
            "title": representative["title"],
            "goal_pattern": (
                representative.get("applicable_preconditions") or [""]
            )[0],
            "keywords": representative.get("keywords", []),
            "recommended_action": representative["recommended_action"],
            "content": representative.get("content", ""),
            "applicable_preconditions": representative.get(
                "applicable_preconditions", []
            ),
            "fingerprint": representative["fingerprint"],
            "topic_key": representative["topic_key"],
            "evidence_count": len(episode_ids),
            "evidence_episode_ids": episode_ids,
            "confidence": min(0.95, 0.6 + 0.1 * len(episode_ids)),
            "contested": False,
            "curation_route": route,
            "promotion_routes": [route],
            "created_at": _now(),
            "updated_at": _now(),
        }
    write_active_card(card)
    for path, item in matching:
        item["status"] = "promoted"
        item["promoted_at"] = _now()
        item["merged_into"] = card["card_id"]
        audit_store.write_json_atomic(path, item)
    return card


def promote_candidate(candidate_id: str) -> dict[str, Any]:
    """Manually promote one reviewed L1 candidate with an audit trail."""

    selected = [
        (path, item)
        for path, item in _candidate_files()
        if item.get("card_id") == candidate_id
    ]
    if not selected:
        raise FileNotFoundError(candidate_id)
    if any(item.get("contested") for _, item in selected):
        raise ValueError("contested candidate cannot be promoted")
    representative = selected[0][1]
    card = _promote_candidate_group(
        representative,
        selected,
        route="manual_approval",
    )
    if card is None:
        raise ValueError("candidate promotion is blocked by prior card status")
    append_audit(
        "candidate_promoted_manual",
        candidate_id=candidate_id,
        card_id=card["card_id"],
        episode_ids=card.get("evidence_episode_ids", []),
    )
    return card


def retract_card(card_id: str, reason: str) -> dict[str, Any]:
    """Retract an active card while preserving its evidence and audit history."""
    path = ensure_memory_dirs()["active"] / f"{card_id}.json"
    if not path.exists():
        raise FileNotFoundError(card_id)
    card = json.loads(path.read_text(encoding="utf-8"))
    card["status"] = "retracted"
    card["retracted_reason"] = reason
    card["updated_at"] = _now()
    write_active_card(card)
    append_audit("memory_retracted", card_id=card_id, reason=reason)
    return card


def decay_active_cards(
    *,
    now: datetime | None = None,
    stale_days: int = 90,
    factor: float = 0.9,
) -> int:
    """Apply one bounded confidence decay step to stale active cards."""
    current = now or datetime.now(timezone.utc)
    cutoff = current - timedelta(days=stale_days)
    changed = 0
    for path in ensure_memory_dirs()["active"].glob("*.json"):
        try:
            card = json.loads(path.read_text(encoding="utf-8"))
            updated = datetime.fromisoformat(str(card.get("updated_at")))
        except (OSError, ValueError, TypeError):
            continue
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if card.get("status") != "active" or updated >= cutoff:
            continue
        card["confidence"] = round(
            max(0.1, float(card.get("confidence", 0)) * factor),
            6,
        )
        card["last_decay_at"] = current.isoformat(timespec="milliseconds")
        card["updated_at"] = card["last_decay_at"]
        write_active_card(card)
        append_audit("confidence_decayed", card_id=card["card_id"], factor=factor)
        changed += 1
    return changed


@dataclass
class CurationWorker:
    worker_id: str = field(
        default_factory=lambda: f"mcp-worker-{secrets.token_hex(6)}"
    )
    evaluator: Any | None = None

    def process_one(self) -> str | None:
        from computer_use.curation.core import evaluate_episode

        config = memory_config()
        queue = CurationQueue()
        episode_id = queue.claim(
            self.worker_id, int(config.get("claim_lease_seconds", 60))
        )
        if episode_id is None:
            return None
        append_audit("curation_started", episode_id=episode_id, worker_id=self.worker_id)
        try:
            episode = EpisodeStore().load(episode_id)
            episode = self._enrich_episode(episode)
            result = evaluate_episode(
                episode,
                llm_evaluator=(
                    self.evaluator
                    if self.evaluator is not None and config.get("llm_evaluate")
                    else None
                ),
            )
            if not queue.renew(
                episode_id,
                self.worker_id,
                int(config.get("claim_lease_seconds", 60)),
            ):
                append_audit(
                    "curation_lease_lost",
                    episode_id=episode_id,
                    worker_id=self.worker_id,
                    phase="before_commit",
                )
                return episode_id
            candidate = result.candidate
            if candidate is None:
                self._record_state(episode_id, None, "none", result.status)
                append_audit(
                    "curation_result",
                    episode_id=episode_id,
                    status=result.status,
                    reason=result.reason,
                )
            else:
                candidate_id = str(candidate["card_id"])
                candidate_suffix = hashlib.sha256(
                    episode_id.encode("utf-8")
                ).hexdigest()[:12]
                candidate_path = (
                    ensure_memory_dirs()["candidates"]
                    / f"{candidate_id}-{candidate_suffix}.json"
                )
                audit_store.write_json_atomic(candidate_path, candidate)
                self._record_state(
                    episode_id, candidate_id, candidate.get("curation_route", "auto_deterministic"), "candidate"
                )
                conflicted = self._mark_conflicts(candidate)
                if conflicted:
                    audit_store.write_json_atomic(candidate_path, candidate)
                else:
                    self._maybe_promote(candidate)
                append_audit(
                    "curation_result",
                    episode_id=episode_id,
                    candidate_id=candidate_id,
                    status="candidate",
                )
            if not queue.complete(episode_id, self.worker_id):
                append_audit(
                    "curation_lease_lost",
                    episode_id=episode_id,
                    worker_id=self.worker_id,
                )
            return episode_id
        except Exception as exc:
            queue_status = queue.fail(
                episode_id,
                f"{type(exc).__name__}: {exc}",
                worker_id=self.worker_id,
                max_retries=int(config.get("max_retries", 3)),
            )
            append_audit(
                "curation_failed",
                episode_id=episode_id,
                queue_status=queue_status,
                error_type=type(exc).__name__,
            )
            logger.exception("Failed to curate episode %s", episode_id)
            return episode_id

    def _enrich_episode(self, episode: dict[str, Any]) -> dict[str, Any]:
        """Derive a compact process review from sanitized persisted traces."""
        from computer_use.review import review_task

        enriched = dict(episode)
        error_distribution: dict[str, int] = {}
        tool_sequence: list[str] = []
        retry_steps = 0
        total_steps = 0
        for trace_id in episode.get("trace_ids", []):
            trace_review = review_task(str(trace_id), detail=True)
            if trace_review.get("error"):
                continue
            summary = trace_review.get("summary", {})
            total_steps += int(summary.get("total_steps", 0))
            retry_steps += int(summary.get("retry_steps", 0))
            for kind, count in trace_review.get("error_distribution", {}).items():
                error_distribution[str(kind)] = error_distribution.get(str(kind), 0) + int(count)
            for step in trace_review.get("steps", []):
                tool = str(step.get("tool") or "")
                if tool and (not tool_sequence or tool_sequence[-1] != tool):
                    tool_sequence.append(tool)
        enriched["error_distribution"] = error_distribution
        enriched["process_summary"] = {
            "total_steps": total_steps,
            "retry_steps": retry_steps,
            "tool_sequence": tool_sequence[-12:],
        }
        if (
            retry_steps >= 3 or max(error_distribution.values(), default=0) >= 3
        ) and not enriched.get("suspected_termination_reason"):
            enriched["suspected_termination_reason"] = "dead_loop"
        return enriched

    def _mark_conflicts(self, candidate: dict[str, Any]) -> bool:
        conflicts: list[str] = []
        for path in ensure_memory_dirs()["active"].glob("*.json"):
            try:
                card = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if card.get("status") == "active" and candidate_relation(
                card, candidate
            ) == "conflict":
                card["contested"] = True
                card["contested_reason"] = "contradictory_candidate"
                card["contradicts"] = sorted(
                    set(card.get("contradicts", [])) | {str(candidate["card_id"])}
                )
                card["updated_at"] = _now()
                write_active_card(card)
                conflicts.append(str(card["card_id"]))
        if conflicts:
            candidate["contested"] = True
            candidate["contradicts"] = conflicts
            append_audit(
                "candidate_conflict",
                candidate_id=candidate["card_id"],
                contradicts=conflicts,
            )
        return bool(conflicts)

    def _record_state(
        self,
        episode_id: str,
        candidate_id: str | None,
        route: str,
        status: str,
    ) -> None:
        with _connection() as connection:
            connection.execute(
                "INSERT INTO curation_state "
                "(episode_id, candidate_id, route, status, curated_at) VALUES (?, ?, ?, ?, ?) "
                "ON CONFLICT(episode_id) DO UPDATE SET candidate_id=excluded.candidate_id, "
                "route=excluded.route, status=excluded.status, curated_at=excluded.curated_at",
                (episode_id, candidate_id, route, status, _now()),
            )

    def _maybe_promote(self, candidate: dict[str, Any]) -> None:
        matching = [
            (path, item)
            for path, item in _candidate_files()
            if not item.get("contested")
            and item.get("status") not in {"retracted"}
            and candidate_relation(item, candidate) == "match"
        ]
        episode_ids = sorted(
            {
                str(item.get("episode_id"))
                for _, item in matching
                if item.get("episode_id")
            }
        )
        if len(episode_ids) < 2:
            return
        _promote_candidate_group(candidate, matching, route="cross_episode")

    async def run(self, stop_event: asyncio.Event) -> None:
        try:
            config = memory_config()
            interval = float(config.get("queue_interval_seconds", 5.0))
            decay_interval = float(config.get("decay_interval_seconds", 86400.0))
        except Exception:
            logger.exception("Failed to load curation worker interval; using 5 seconds")
            interval = 5.0
            decay_interval = 86400.0
        loop = asyncio.get_running_loop()
        next_decay = 0.0
        while not stop_event.is_set():
            if loop.time() >= next_decay:
                try:
                    await asyncio.to_thread(decay_active_cards)
                except Exception:
                    logger.exception("Failed to run scheduled memory decay")
                next_decay = loop.time() + max(60.0, decay_interval)
            try:
                await asyncio.to_thread(self.process_one)
            except Exception:
                logger.exception("Curation worker iteration failed; retrying")
            try:
                await asyncio.wait_for(stop_event.wait(), timeout=interval)
            except TimeoutError:
                continue


def capture_finished_task(task: dict[str, Any]) -> dict[str, Any]:
    config = memory_config()
    if not config.get("enabled") or not config.get("episode_sync"):
        return {"status": "disabled", "warnings": []}
    episode = build_episode(task)
    path, warnings = EpisodeStore().save_episode(episode)
    queued = CurationQueue().enqueue(str(episode["episode_id"]))
    return {
        "status": "captured",
        "episode_id": episode["episode_id"],
        "episode_path": str(path),
        "queued": queued,
        "warnings": warnings,
    }


def retrieve_for_task(goal: str, *, mode: str = "explicit") -> dict[str, Any]:
    if mode != "explicit":
        return {
            "memory_retrieval": {"status": "disabled", "reason": "standalone_task"},
            "memories": [],
            "warnings": [],
        }
    return MemoryIndex().retrieve(goal)


def record_stale_orphans(tasks: list[dict[str, Any]]) -> int:
    config = memory_config()
    if not config.get("enabled"):
        return 0
    cutoff = datetime.now(timezone.utc) - timedelta(
        hours=float(config.get("max_stale_hours", 24))
    )
    count = 0
    recovery = ensure_memory_dirs()["recovery"]
    for task in tasks:
        updated_raw = task.get("updated_at")
        try:
            updated = datetime.fromisoformat(str(updated_raw))
        except (TypeError, ValueError):
            continue
        if updated.tzinfo is None:
            updated = updated.replace(tzinfo=timezone.utc)
        if updated >= cutoff:
            continue
        path = recovery / f"{task['task_id']}.json"
        if path.exists():
            continue
        audit_store.write_json_atomic(
            path,
            {
                "schema_version": 1,
                "task_id": task["task_id"],
                "status": "stale_orphan",
                "detected_at": _now(),
                "last_updated_at": updated_raw,
                "requires_reconciliation": True,
            },
        )
        count += 1
    return count
