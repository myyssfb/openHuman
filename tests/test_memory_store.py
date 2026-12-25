"""Tests for SQLiteMemoryStore: tiers, CJK/English retrieval, half-life decay, and sleep consolidation."""

from pathlib import Path

from openhuman.core.consolidator import Consolidator
from openhuman.core.events import EventType, InteractionEvent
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
            content="用户偏好使用 Python 3.12 和 SQLite 做本地记忆存储",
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
            content="用户偏好使用 Python 3.12 和 SQLite 做本地记忆存储",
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
            content="用户偏好使用 Python 3.12 和 SQLite 做本地记忆存储",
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
        ev1 = InteractionEvent(
            raw_text="架构方案需要明确边界",
            event_type=EventType.TASK_REQUEST,
            intensity=0.6,
            salience=0.7,
            topics=["架构方案"],
        )
        ev2 = InteractionEvent(
            raw_text="继续细化架构方案的插件接口",
            event_type=EventType.TASK_REQUEST,
            intensity=0.6,
            salience=0.75,
            topics=["架构方案"],
        )
        noise = InteractionEvent(
            raw_text="随便聊聊天气",
            event_type=EventType.NEUTRAL,
            intensity=0.3,
            salience=0.3,
            topics=["天气"],
        )

        consolidator.record_turn("inst1", ev1, "先看边界", current_hour=0.0)
        consolidator.record_turn("inst1", ev2, "定义协议", current_hour=1.0)
        consolidator.record_turn("inst1", noise, "今天多云", current_hour=0.0)

        # Jump 120 hours forward and run offline sleep consolidation
        report = consolidator.sleep_consolidate("inst1", current_hour=120.0)
        assert len(report.promoted_semantic_ids) >= 1
        assert len(report.pruned_episodic_ids) >= 1

        semantics = store.list_by_tier("inst1", MemoryTier.SEMANTIC)
        assert any("架构方案" in m.content or "task_request" in m.content for m in semantics)
    finally:
        store.close()
