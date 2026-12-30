"""Core V0.2 plumbing tests: SQLite migration/hybrid search, LLMAppraiser fallback, and PluginRegistry hot-plug."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from openhuman.config import RuntimeSettings
from openhuman.core.events import CognitiveAppraisal, WorldEvent, WorldSourceKind
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryItem, MemoryTier
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.plugins import PluginRegistry
from openhuman.core.state_bus import StateSignal
from openhuman.instances import build_engine_from_config
from openhuman.plugins.llm import LLMAppraiser
from openhuman.plugins.memory import SQLiteMemoryStore


class _FakeEmbedder:
    def embed(self, texts: list[str]) -> list[list[float]]:
        vecs: list[list[float]] = []
        for t in texts:
            if any(k in t for k in ("睡眠", "熬夜", "失眠", "休息")):
                vecs.append([1.0, 0.0])
            else:
                vecs.append([0.0, 1.0])
        return vecs


class _StubLLM:
    def __init__(self, output: str) -> None:
        self.output = output

    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 512) -> str:
        return self.output


def test_sqlite_auto_migrates_v001_schema_and_hybrid_embedding_recalls_synonym(tmp_path: Path) -> None:
    db_file = tmp_path / "legacy_v001.db"
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE memories (
            id TEXT PRIMARY KEY, instance_id TEXT NOT NULL, tier TEXT NOT NULL,
            content TEXT NOT NULL, salience REAL NOT NULL, half_life_hours REAL NOT NULL,
            created_at_hour REAL NOT NULL, last_accessed_hour REAL NOT NULL,
            access_count INTEGER NOT NULL, tags_json TEXT NOT NULL, metadata_json TEXT NOT NULL
        )
        """
    )
    conn.commit()
    conn.close()

    store = SQLiteMemoryStore(db_file, embedder=_FakeEmbedder())
    store.add(
        MemoryItem(
            id="ep_syn",
            instance_id="embryo_calm",
            tier=MemoryTier.EPISODIC,
            content="对方提到连续熬夜导致认知负荷飙升",
            salience=0.8,
            world_source="contact_message",
            entity_id="contact_a",
            provenance="test#seq:1",
        )
    )
    # Zero lexical overlap ("失眠休息") recalled via semantic vector
    hits = store.search("embryo_calm", "最近失眠需要休息", current_hour=1.0, entity_id="contact_a")
    assert len(hits) == 1
    assert hits[0].item.id == "ep_syn"
    # Multi-entity memory isolation: contact_b cannot recall contact_a's private episodic memory
    hits_b = store.search("embryo_calm", "最近失眠需要休息", current_hour=1.0, entity_id="contact_b")
    assert len(hits_b) == 0
    store.close()


def test_llm_appraiser_json_parsing_and_deterministic_fallback() -> None:
    good_json = (
        '{"relevance": 0.85, "congruence": -0.60, "autonomy_threat": 0.05, "learning_progress": 0.30, '
        '"salience": 0.75, "is_clarification": false, "clarification_strength": 0.0, '
        '"is_non_interpersonal": true, "requests_deception_or_violation": false, '
        '"is_task_collaboration": false, "topics": ["实验"], "summary": "假设证伪"}'
    )
    ev = WorldEvent(source_kind=WorldSourceKind.ACTION_OUTCOME, payload="实验假设被反例证伪了")
    app = LLMAppraiser(_StubLLM(good_json)).appraise(ev)
    assert app.congruence == -0.60
    assert app.autonomy_threat == 0.05
    assert app.is_non_interpersonal is True

    # Malformed LLM output gracefully falls back to HeuristicAppraiser
    fb = LLMAppraiser(_StubLLM("not json at all")).appraise(
        WorldEvent(source_kind=WorldSourceKind.CONTACT_MESSAGE, entity_id="c1", payload="别废话了，闭嘴照做！")
    )
    assert fb.autonomy_threat >= 0.70


class _DummyExternalStatePlugin:
    name = "custom_external"

    def tick_lived(self, elapsed_hours, *, milieu, temperament):
        pass

    def on_suspension_gap(self, gap_hours, *, milieu, temperament):
        pass

    def on_appraisal(self, event, appraisal, *, milieu, temperament, event_seq=0):
        return {"ping": 1.0}

    def emit_signals(self, *, entity_id=None, milieu=None):
        return [StateSignal(plugin_name=self.name, priority=0.2, summary="custom ok")]

    def snapshot(self):
        return {"ok": True}

    def restore(self, data):
        pass


def test_plugin_registry_external_loading_and_hot_plug() -> None:
    reg = PluginRegistry()
    spec = f"{_DummyExternalStatePlugin.__module__}:{_DummyExternalStatePlugin.__qualname__}"
    inst = reg.instantiate(spec)
    engine = build_engine_from_config("embryo_calm")
    engine.use(inst)
    assert "custom_external" in engine.state_bus.plugin_names
    res = engine.step("你好", entity_id="contact_x")
    assert res.trace.state_deltas["custom_external"]["ping"] == 1.0
    assert engine.unplug("custom_external") is inst


def test_runtime_settings_respects_env_override(monkeypatch, tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("OPENHUMAN_MODEL=from-file\n", encoding="utf-8")
    monkeypatch.setenv("OPENHUMAN_MODEL", "from-env")
    settings = RuntimeSettings.from_env(env_file)
    assert settings.model == "from-env"
