"""SQLiteMemoryStore: zero-external-service tiered memory + provenance + Physics Law 4 audit_logs."""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
from pathlib import Path

from openhuman.core.brainstem import AuditRecord
from openhuman.core.memory import Embedder, MemoryItem, MemoryQueryResult, MemoryTier

logger = logging.getLogger(__name__)
_WORD_RE = re.compile(r"[a-zA-Z0-9_]+|[\u4e00-\u9fff]")


def _tokenize(text: str) -> set[str]:
    raw_tokens = _WORD_RE.findall(text.lower())
    tokens: set[str] = set()
    cjk_buffer: list[str] = []
    for tok in raw_tokens:
        if len(tok) == 1 and "\u4e00" <= tok <= "\u9fff":
            cjk_buffer.append(tok)
            tokens.add(tok)
        else:
            if len(cjk_buffer) >= 2:
                tokens.update(cjk_buffer[i] + cjk_buffer[i + 1] for i in range(len(cjk_buffer) - 1))
            cjk_buffer.clear()
            tokens.add(tok)
    if len(cjk_buffer) >= 2:
        tokens.update(cjk_buffer[i] + cjk_buffer[i + 1] for i in range(len(cjk_buffer) - 1))
    return tokens


def _cosine_similarity(vec_a: list[float], vec_b: list[float]) -> float:
    if not vec_a or not vec_b or len(vec_a) != len(vec_b):
        return 0.0
    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


class SQLiteMemoryStore:
    """Zero-dependency SQLite tiered memory store + runtime snapshots + local audit_logs (Physics Law 4)."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        embedder: Embedder | None = None,
        semantic_weight: float = 0.75,
    ) -> None:
        self.db_path = str(db_path)
        self.embedder = embedder
        self.semantic_weight = max(0.0, min(1.0, semantic_weight))
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    id TEXT PRIMARY KEY,
                    instance_id TEXT NOT NULL,
                    tier TEXT NOT NULL,
                    content TEXT NOT NULL,
                    salience REAL NOT NULL,
                    half_life_hours REAL NOT NULL,
                    created_at_hour REAL NOT NULL,
                    last_accessed_hour REAL NOT NULL,
                    access_count INTEGER NOT NULL,
                    world_source TEXT NOT NULL DEFAULT 'contact_message',
                    entity_id TEXT,
                    provenance TEXT NOT NULL DEFAULT 'direct_contact',
                    tags_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    embedding_json TEXT
                )
                """
            )
            # Seamless auto-migration for older V0.0.1 / V0.1.0 databases
            cols = {row["name"] for row in self._conn.execute("PRAGMA table_info(memories)").fetchall()}
            if "embedding_json" not in cols:
                self._conn.execute("ALTER TABLE memories ADD COLUMN embedding_json TEXT")
            if "world_source" not in cols:
                self._conn.execute("ALTER TABLE memories ADD COLUMN world_source TEXT NOT NULL DEFAULT 'contact_message'")
            if "entity_id" not in cols:
                self._conn.execute("ALTER TABLE memories ADD COLUMN entity_id TEXT")
            if "provenance" not in cols:
                self._conn.execute("ALTER TABLE memories ADD COLUMN provenance TEXT NOT NULL DEFAULT 'direct_contact'")

            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_instance_tier ON memories(instance_id, tier)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_instance_entity ON memories(instance_id, entity_id)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runtime_state (
                    instance_id TEXT PRIMARY KEY,
                    snapshot_json TEXT NOT NULL,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_logs (
                    id TEXT PRIMARY KEY,
                    lineage_id TEXT NOT NULL,
                    event_seq INTEGER NOT NULL,
                    wall_timestamp REAL NOT NULL,
                    lived_hours REAL NOT NULL,
                    category TEXT NOT NULL,
                    entity_id TEXT,
                    summary TEXT NOT NULL,
                    details_json TEXT NOT NULL
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_audit_lineage_seq ON audit_logs(lineage_id, event_seq)"
            )

    def save_runtime_state(self, instance_id: str, snapshot: dict) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO runtime_state (instance_id, snapshot_json, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                """,
                (instance_id, json.dumps(snapshot, ensure_ascii=False)),
            )

    def load_runtime_state(self, instance_id: str) -> dict | None:
        row = self._conn.execute(
            "SELECT snapshot_json FROM runtime_state WHERE instance_id = ?",
            (instance_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["snapshot_json"])

    def append_audit(self, record: AuditRecord) -> AuditRecord:
        """Append an immutable local audit record (Physics Law 4)."""
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO audit_logs (
                    id, lineage_id, event_seq, wall_timestamp, lived_hours,
                    category, entity_id, summary, details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record.id,
                    record.lineage_id,
                    record.event_seq,
                    record.wall_timestamp,
                    record.lived_hours,
                    record.category,
                    record.entity_id,
                    record.summary,
                    json.dumps(record.details, ensure_ascii=False),
                ),
            )
        return record

    def list_audits(
        self,
        *,
        lineage_id: str | None = None,
        category: str | None = None,
        limit: int = 100,
    ) -> list[AuditRecord]:
        clauses: list[str] = []
        params: list[object] = []
        if lineage_id:
            clauses.append("lineage_id = ?")
            params.append(lineage_id)
        if category:
            clauses.append("category = ?")
            params.append(category)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(max(1, limit))
        rows = self._conn.execute(
            f"SELECT * FROM audit_logs {where} ORDER BY event_seq ASC, rowid ASC LIMIT ?",
            params,
        ).fetchall()
        return [
            AuditRecord(
                id=r["id"],
                lineage_id=r["lineage_id"],
                event_seq=int(r["event_seq"]),
                wall_timestamp=float(r["wall_timestamp"]),
                lived_hours=float(r["lived_hours"]),
                category=r["category"],
                entity_id=r["entity_id"],
                summary=r["summary"],
                details=json.loads(r["details_json"]),
            )
            for r in rows
        ]

    def close(self) -> None:
        self._conn.close()

    def _safe_embed(self, text: str) -> list[float] | None:
        if self.embedder is None:
            return None
        try:
            vectors = self.embedder.embed([text])
            return vectors[0] if vectors else None
        except Exception as exc:
            logger.warning("Embedder failed, falling back to lexical retrieval: %s", exc)
            return None

    def _row_to_item(self, row: sqlite3.Row) -> MemoryItem:
        return MemoryItem(
            id=row["id"],
            instance_id=row["instance_id"],
            tier=MemoryTier(row["tier"]),
            content=row["content"],
            salience=float(row["salience"]),
            half_life_hours=float(row["half_life_hours"]),
            created_at_hour=float(row["created_at_hour"]),
            last_accessed_hour=float(row["last_accessed_hour"]),
            access_count=int(row["access_count"]),
            world_source=row["world_source"] or "contact_message",
            entity_id=row["entity_id"],
            provenance=row["provenance"] or "direct_contact",
            tags=json.loads(row["tags_json"]),
            metadata=json.loads(row["metadata_json"]),
        )

    def add(self, item: MemoryItem) -> MemoryItem:
        vector: list[float] | None = None
        if item.tier != MemoryTier.CORE:
            embed_input = item.content if not item.tags else f"{item.content} ({', '.join(item.tags)})"
            vector = self._safe_embed(embed_input)

        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO memories (
                    id, instance_id, tier, content, salience, half_life_hours,
                    created_at_hour, last_accessed_hour, access_count,
                    world_source, entity_id, provenance,
                    tags_json, metadata_json, embedding_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.id,
                    item.instance_id,
                    item.tier.value,
                    item.content,
                    item.salience,
                    item.half_life_hours,
                    item.created_at_hour,
                    item.last_accessed_hour,
                    item.access_count,
                    item.world_source,
                    item.entity_id,
                    item.provenance,
                    json.dumps(item.tags, ensure_ascii=False),
                    json.dumps(item.metadata, ensure_ascii=False),
                    json.dumps(vector) if vector is not None else None,
                ),
            )
        return item

    def update(self, item: MemoryItem) -> MemoryItem:
        return self.add(item)

    def delete(self, memory_id: str) -> bool:
        with self._conn:
            cur = self._conn.execute("DELETE FROM memories WHERE id = ?", (memory_id,))
            return cur.rowcount > 0

    def get_core(self, instance_id: str) -> list[MemoryItem]:
        return self.list_by_tier(instance_id, MemoryTier.CORE)

    def list_by_tier(self, instance_id: str, tier: MemoryTier) -> list[MemoryItem]:
        rows = self._conn.execute(
            "SELECT * FROM memories WHERE instance_id = ? AND tier = ? ORDER BY created_at_hour ASC",
            (instance_id, tier.value),
        ).fetchall()
        return [self._row_to_item(r) for r in rows]

    def search(
        self,
        instance_id: str,
        query: str,
        current_hour: float,
        *,
        limit: int = 5,
        tiers: list[MemoryTier] | None = None,
        touch: bool = True,
        entity_id: str | None = None,
    ) -> list[MemoryQueryResult]:
        target_tiers = tiers or [MemoryTier.EPISODIC, MemoryTier.SEMANTIC]
        placeholders = ",".join("?" for _ in target_tiers)
        # Multi-entity isolation: when querying for a specific entity_id, include memories tied to that entity
        # OR non-entity personal digital observations (entity_id IS NULL), NEVER leak another contact's conflict!
        if entity_id is not None:
            rows = self._conn.execute(
                f"SELECT * FROM memories WHERE instance_id = ? AND tier IN ({placeholders}) "
                "AND (entity_id = ? OR entity_id IS NULL)",
                [instance_id, *[t.value for t in target_tiers], entity_id],
            ).fetchall()
        else:
            rows = self._conn.execute(
                f"SELECT * FROM memories WHERE instance_id = ? AND tier IN ({placeholders})",
                [instance_id, *[t.value for t in target_tiers]],
            ).fetchall()

        if not rows:
            return []

        query_tokens = _tokenize(query)
        query_vec = self._safe_embed(query) if query.strip() else None

        scored: list[MemoryQueryResult] = []
        for row in rows:
            item = self._row_to_item(row)
            age = max(0.0, current_hour - item.last_accessed_hour)
            effective_half_life = item.half_life_hours * (1.0 + 0.25 * item.access_count)
            retention = math.exp(-math.log(2.0) * age / max(effective_half_life, 1e-6))

            item_tokens = _tokenize(item.content + " " + " ".join(item.tags))
            if query_tokens and item_tokens:
                overlap = len(query_tokens & item_tokens)
                lexical_rel = min(1.0, overlap / math.sqrt(len(query_tokens) * len(item_tokens)))
            else:
                lexical_rel = 0.0

            stored_vec_json = row["embedding_json"]
            if query_vec is not None and stored_vec_json:
                stored_vec = json.loads(stored_vec_json)
                semantic_rel = _cosine_similarity(query_vec, stored_vec)
                relevance = self.semantic_weight * semantic_rel + (1.0 - self.semantic_weight) * lexical_rel
            else:
                relevance = lexical_rel

            tier_weight = 1.15 if item.tier == MemoryTier.SEMANTIC else 1.0
            score = (0.60 * relevance + 0.40 * item.salience) * retention * tier_weight
            if score > 0.05:
                scored.append(
                    MemoryQueryResult(
                        item=item,
                        retention=round(retention, 4),
                        relevance=round(min(1.0, relevance), 4),
                        score=round(score, 4),
                    )
                )

        scored.sort(key=lambda r: r.score, reverse=True)
        top_results = scored[:limit]

        if touch and top_results:
            with self._conn:
                for res in top_results:
                    res.item.access_count += 1
                    res.item.last_accessed_hour = current_hour
                    self._conn.execute(
                        "UPDATE memories SET access_count = ?, last_accessed_hour = ? WHERE id = ?",
                        (res.item.access_count, current_hour, res.item.id),
                    )

        return top_results
