"""Tests for SQLiteMemoryStore: tiers, CJK/English retrieval, half-life decay, and sleep consolidation."""

from pathlib import Path

from openhuman.core.consolidator import Consolidator
from openhuman.core.events import CognitiveAppraisal, WorldEvent, WorldSourceKind
from openhuman.core.memory import MemoryItem, MemoryTier
from openhuman.plugins.memory import SQLiteMemoryStore


def test_sqlite_memory_decay_and_reinforcement(tmp_path: Path) -> None:
    db_file = tmp_path / "mem.db"
    store = SQLiteMemoryStore(db_file)
    try:
        fresh = MemoryItem(
            id="m_fresh",
            instance_id="inst1",
            tier=MemoryTier.EPISODIC,
            content="联络人提到采用 Python 3.12 和 SQLite 做本地记忆存储",
            salience=0.8,
            half_life_hours=24.0,
            created_at_hour=90.0,
            last_accessed_hour=90.0,
            tags=["python", "sqlite"],
        )
        older = MemoryItem(
            id="m_older",
            instance_id="inst1",
            tier=MemoryTier.EPISODIC,
            content="联络人提到采用 Python 3.12 和 SQLite 做本地记忆存储",
            salience=0.8,
            half_life_hours=24.0,
            created_at_hour=55.0,
            last_accessed_hour=55.0,
            tags=["python", "sqlite"],
        )
        expired = MemoryItem(
            id="m_expired",
            instance_id="inst1",
            tier=MemoryTier.EPISODIC,
            content="联络人提到采用 Python 3.12 和 SQLite 做本地记忆存储",
            salience=0.8,
            half_life_hours=24.0,
            created_at_hour=0.0,
            last_accessed_hour=0.0,
            tags=["python", "sqlite"],
        )
        store.add(fresh)
        store.add(older)
        store.add(expired)

        results = store.search("inst1", "SQLite 记忆存储", current_hour=100.0, limit=3)
        assert [r.item.id for r in results] == ["m_fresh", "m_older"]
        assert results[0].retention > results[1].retention
        assert results[0].item.access_count == 1
    finally:
        store.close()


def test_sleep_consolidation_promotes_patterns_and_prunes_faded_noise() -> None:
    store = SQLiteMemoryStore(":memory:")
    consolidator = Consolidator(
        store,
        episodic_half_life_hours=12.0,
        prune_retention_threshold=0.2,
        promote_min_occurrences=2,
    )
    try:
        ev1 = WorldEvent(source_kind=WorldSourceKind.CONTACT_MESSAGE, entity_id="c1", payload="架构方案需要明确边界")
        app1 = CognitiveAppraisal(relevance=0.7, congruence=0.2, salience=0.7, topics=["架构方案"], summary=ev1.payload)
        ev2 = WorldEvent(source_kind=WorldSourceKind.CONTACT_MESSAGE, entity_id="c1", payload="继续细化架构方案的插件接口")
        app2 = CognitiveAppraisal(relevance=0.75, congruence=0.25, salience=0.75, topics=["架构方案"], summary=ev2.payload)
        ev3 = WorldEvent(source_kind=WorldSourceKind.CONTACT_MESSAGE, entity_id="c1", payload="随便打个招呼")
        app3 = CognitiveAppraisal(relevance=0.3, congruence=0.0, salience=0.3, topics=["招呼"], summary=ev3.payload)

        consolidator.record_event("inst1", ev1, app1, "先看边界", current_lived_hour=0.0, event_seq=1)
        consolidator.record_event("inst1", ev2, app2, "定义协议", current_lived_hour=1.0, event_seq=2)
        consolidator.record_event("inst1", ev3, app3, "收到", current_lived_hour=0.0, event_seq=3)

        report = consolidator.sleep_consolidate("inst1", current_lived_hour=120.0)
        assert len(report.promoted_semantic_ids) >= 1
        assert len(report.archived_episodic_ids) >= 1
        assert report.pruned_episodic_ids == []  # Tulving cold archiving: NEVER physically delete

        # Cold-archived memory still exists physically in DB with archived=True
        archived_item = store.get_by_id(report.archived_episodic_ids[0])
        assert archived_item is not None and archived_item.archived is True
        # Active-only listing excludes cold-archived item
        active_eps = store.list_by_tier("inst1", MemoryTier.EPISODIC, include_archived=False)
        assert all(m.id != archived_item.id for m in active_eps)

        semantics = store.list_by_tier("inst1", MemoryTier.SEMANTIC)
        assert any("架构方案" in m.content for m in semantics)
    finally:
        store.close()
