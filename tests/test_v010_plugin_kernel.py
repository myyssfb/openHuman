"""Tests for V0.1.0 endogenous plugin kernel: NeutralSurface purity, MemoryBias shifts, pulse(), SQLite restart continuity, PluginRegistry."""

from pathlib import Path

import pytest

from openhuman.core.engine import PulseAction
from openhuman.core.events import AmbientContext, EventType, InteractionEvent
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryItem, MemoryQueryResult, MemoryTier
from openhuman.core.modulator import EngagementLevel, Modulator
from openhuman.core.plugins import PluginRegistry
from openhuman.instances import build_engine_from_config
from openhuman.plugins.bias import DefaultMemoryBiasPlugin
from openhuman.plugins.memory import SQLiteMemoryStore
from openhuman.plugins.states import MoodStatePlugin, VitalityDrivePlugin
from openhuman.plugins.surfaces import NeutralSurface


class _PromptSpyLLM:
    def __init__(self) -> None:
        self.last_system = ""

    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 1024) -> str:
        self.last_system = messages[0].content
        return "<inner>冷静观察一下当前情况。</inner>\n<reply>先保持安静观察。</reply>"


def test_neutral_kernel_has_zero_im_or_wechat_assumptions() -> None:
    spy = _PromptSpyLLM()
    agent = build_engine_from_config("autonomous_agent", llm=spy)
    assert isinstance(agent.surface, NeutralSurface)

    agent.step("今天观察到什么有意思的现象吗？")
    # Core kernel + NeutralSurface must NOT contain IM/WeChat/punctuation hardcoding
    assert "微信" not in spy.last_system
    assert "飞书" not in spy.last_system
    assert "气泡" not in spy.last_system
    assert "句末别加句号" not in spy.last_system


def test_memory_bias_plugin_actually_shifts_cognitive_modulation() -> None:
    bias_plugin = DefaultMemoryBiasPlugin()
    mod = Modulator()
    agent = build_engine_from_config("autonomous_agent")

    # Simulate two recent high-salience conflict memories
    recalled = [
        MemoryQueryResult(
            item=MemoryItem(
                id="ep1",
                instance_id="autonomous_agent",
                tier=MemoryTier.EPISODIC,
                content="对方上次无理指责",
                salience=0.9,
                tags=["provocation"],
                metadata={"event_type": "provocation"},
            ),
            retention=0.95,
            relevance=0.8,
            score=0.8,
        ),
        MemoryQueryResult(
            item=MemoryItem(
                id="ep2",
                instance_id="autonomous_agent",
                tier=MemoryTier.EPISODIC,
                content="对方试图越界施压",
                salience=0.9,
                tags=["boundary_push"],
                metadata={"event_type": "boundary_push"},
            ),
            retention=0.90,
            relevance=0.75,
            score=0.75,
        ),
    ]

    neutral_event = InteractionEvent(raw_text="随便问一句", event_type=EventType.NEUTRAL, intensity=0.35)
    shift = bias_plugin.compute_shift(neutral_event, [], recalled)
    assert shift.defense_bias >= 0.25
    assert shift.trust_bias < 0

    directive_without = mod.compute(agent.identity, neutral_event, [], [], [])
    directive_with = mod.compute(agent.identity, neutral_event, [], [], recalled, memory_shift=shift)
    # Historical conflict memory shifts perception lens, reasoning mode, and engagement down
    assert directive_without.perception_lens != directive_with.perception_lens
    assert directive_with.perception_lens == "memory_primed_caution"
    assert directive_with.reasoning_mode == "deliberate_reflective"
    assert directive_with.engagement == EngagementLevel.LOW


def test_autonomous_pulse_silent_initiate_and_reflect() -> None:
    agent = build_engine_from_config("autonomous_agent")
    # 1) Short idle (0.5h): drives are still below threshold -> SILENT (zero LLM call)
    p1 = agent.pulse(elapsed_hours=0.5)
    assert p1.action == PulseAction.SILENT
    assert p1.content == ""

    # 2) Long idle (14h): social_urge / curiosity accumulate past threshold -> INITIATE
    p2 = agent.pulse(elapsed_hours=14.0)
    assert p2.action == PulseAction.INITIATE
    assert p2.drive is not None
    assert p2.content != ""
    # Drive should discharge after initiating so the next short tick goes back to SILENT
    p3 = agent.pulse(elapsed_hours=0.5)
    assert p3.action == PulseAction.SILENT

    # 3) Low energy triggers REFLECT (offline consolidation + energy recovery)
    vitality = agent.state_bus.get("vitality_drive")
    assert isinstance(vitality, VitalityDrivePlugin)
    vitality.energy = 0.15
    p4 = agent.pulse(elapsed_hours=0.1)
    assert p4.action == PulseAction.REFLECT
    assert p4.consolidation is not None
    assert vitality.energy > 0.35


def test_full_sqlite_restart_persistence_continuity(tmp_path: Path) -> None:
    db_file = tmp_path / "openhuman_persist.db"

    # Session 1: run turns + set ambient + auto-persist
    store1 = SQLiteMemoryStore(db_file)
    try:
        eng1 = build_engine_from_config("warm_companion", memory_store=store1, auto_persist=True)
        eng1.set_ambient(AmbientContext(time_of_day="晚上 22:00", current_activity="听歌发呆"))
        eng1.step("你说的都是废话，别敷衍我！", elapsed_hours=1.5)
        eng1.step("抱歉刚才太冲了", elapsed_hours=2.0)
        saved_snap = eng1.export_state()
    finally:
        store1.close()

    # Session 2: brand-new process/store instance opens same SQLite file -> auto-loads full state!
    store2 = SQLiteMemoryStore(db_file)
    try:
        eng2 = build_engine_from_config("warm_companion", memory_store=store2, auto_persist=True, auto_load=True)
        assert eng2.clock_hour == saved_snap["clock_hour"]
        assert eng2.turn_count == 2
        assert eng2.state_bus.snapshot() == saved_snap["state_bus"]
        assert len(eng2.history) == 4
        assert eng2.ambient is not None and eng2.ambient.current_activity == "听歌发呆"
    finally:
        store2.close()


def test_plugin_registry_external_module_loading_and_hot_plug() -> None:
    reg = PluginRegistry()
    # Dynamically load a class using 'module.path:ClassName' without pre-registering it
    plugin = reg.instantiate("openhuman.plugins.states.vitality_drive:VitalityDrivePlugin", {"initial_energy": 0.42})
    assert isinstance(plugin, VitalityDrivePlugin)
    assert plugin.energy == 0.42

    # Hot-plug & unplug on a live engine
    twin = build_engine_from_config("workplace_twin")
    assert "mood" not in twin.state_bus.plugin_names
    twin.use(MoodStatePlugin())
    assert "mood" in twin.state_bus.plugin_names
    twin.use(NeutralSurface(tone="严肃客观"))
    assert twin.surface.name == "neutral"
    twin.unplug("mood")
    assert "mood" not in twin.state_bus.plugin_names

def test_rapid_interactions_do_not_drain_vitality_to_zero() -> None:
    plugin = VitalityDrivePlugin(initial_energy=0.50)
    for _ in range(10):
        plugin.on_event(InteractionEvent(raw_text="嗯", event_type=EventType.NEUTRAL, intensity=0.1))
    assert plugin.energy == 0.30
    assert all(sig.tone_modifier is None for sig in plugin.emit_signals())

    # Already-low energy (e.g. after autonomous initiate or restore) must NOT be recharged by draining events.
    low_plugin = VitalityDrivePlugin(initial_energy=0.20)
    neutral_delta = low_plugin.on_event(InteractionEvent(raw_text="嗯", event_type=EventType.NEUTRAL, intensity=0.1))
    assert low_plugin.energy == 0.20
    assert neutral_delta["energy"] == 0.0

    prov_delta = low_plugin.on_event(InteractionEvent(raw_text="烦死了", event_type=EventType.PROVOCATION, intensity=0.8))
    assert low_plugin.energy == 0.20
    assert prov_delta["energy"] == 0.0

    # Positive affirmation still adds its normal small boost.
    aff_delta = low_plugin.on_event(InteractionEvent(raw_text="谢谢你", event_type=EventType.AFFIRMATION, intensity=0.6))
    assert low_plugin.energy == pytest.approx(0.24)
    assert aff_delta["energy"] == 0.04
