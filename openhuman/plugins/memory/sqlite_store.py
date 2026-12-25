"""Zero-dependency SQLite MemoryStore with optional hybrid semantic embedding + half-life decay."""

from __future__ import annotations

import json
import logging
import math
import re
import sqlite3
from pathlib import Path

from openhuman.core.memory import Embedder, MemoryItem, MemoryQueryResult, MemoryTier

logger = logging.getLogger(__name__)

_ASCII_WORD_RE = re.compile(r"[a-z0-9_]+")
_CJK_SEQ_RE = re.compile(r"[\u4e00-\u9fff]+")


def _tokenize(text: str) -> set[str]:
    """Hybrid tokenizer supporting English words and Chinese character bigrams/unigrams."""
    lowered = text.lower()
    tokens: set[str] = set(_ASCII_WORD_RE.findall(lowered))
    for seq in _CJK_SEQ_RE.findall(lowered):
        if len(seq) == 1:
            tokens.add(seq)
        else:
            for i in range(len(seq) - 1):
                tokens.add(seq[i : i + 2])
            for ch in seq:
                tokens.add(ch)
    return tokens


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    # Clamp negative cosine to 0 for relevance scoring
    return max(0.0, min(1.0, dot / (norm_a * norm_b)))


class SQLiteMemoryStore:
    """Local, zero-telemetry SQLite memory backend with optional pluggable Embedder."""

    def __init__(
        self,
        db_path: str | Path = ":memory:",
        *,
        embedder: Embedder | None = None,
        semantic_weight: float = 0.65,
    ) -> None:
        self.db_path = str(db_path)
        self.embedder = embedder
        self.semantic_weight = max(0.0, min(1.0, semantic_weight))
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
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
                    tags_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    embedding_json TEXT
                )
                """
            )
            # Auto-migrate V0.0.1 tables lacking embedding_json
            cols = {row["name"] for row in self._conn.execute("PRAGMA table_info(memories)").fetchall()}
            if "embedding_json" not in cols:
                self._conn.execute("ALTER TABLE memories ADD COLUMN embedding_json TEXT")
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_memories_instance_tier ON memories(instance_id, tier)"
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

    def save_runtime_state(self, instance_id: str, snapshot: dict) -> None:
        """Persist full engine runtime snapshot (clock, state_bus, ambient, dialogue history)."""
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO runtime_state (instance_id, snapshot_json, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                """,
                (instance_id, json.dumps(snapshot, ensure_ascii=False)),
            )

    def load_runtime_state(self, instance_id: str) -> dict | None:
        """Load persisted engine runtime snapshot if present."""
        row = self._conn.execute(
            "SELECT snapshot_json FROM runtime_state WHERE instance_id = ?",
            (instance_id,),
        ).fetchone()
        if row is None:
            return None
        return json.loads(row["snapshot_json"])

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
                    tags_json, metadata_json, embedding_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
    ) -> list[MemoryQueryResult]:
        target_tiers = tiers or [MemoryTier.EPISODIC, MemoryTier.SEMANTIC]
        placeholders = ",".join("?" for _ in target_tiers)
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
