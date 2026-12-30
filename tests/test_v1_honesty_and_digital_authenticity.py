"""V1 Acceptance Suite: Zero Meatspace Fabrication, L0 Radical Honesty, D4/D5 & Provenance."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from openhuman.core.engine import AutonomousIntent
from openhuman.core.events import WorldEvent, WorldSourceKind
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryTier
from openhuman.instances import INSTANCES_DIR, build_engine_from_config
from openhuman.plugins.surfaces import IMBubbleSurface, NeutralSurface, VoiceSurface

FORBIDDEN_MEATSPACE_WORDS = (
    "菜市场",
    "燕麦拿铁",
    "冰美式",
    "公路车",
    "瞪着天花板",
    "阳台晒太阳",
    "吃晚饭",
    "肚子饿",
    "PersonalLife",
    "熟人朋友",
    "研发老同事",
)


class _BoomLLM:
    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 512) -> str:
        raise AssertionError("Generation LLM must not be invoked in Sidecar mode")


def test_v1_zero_meatspace_scripts_across_instances_and_surfaces() -> None:
    """Axiom A1/A4: Zero meatspace daily scripts or preset human relationships in any shipped seed or surface."""
    instance_files = list(INSTANCES_DIR.glob("*.json"))
    assert len(instance_files) >= 3
    for path in instance_files:
        text = path.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_MEATSPACE_WORDS:
            assert forbidden not in text, f"Forbidden meatspace/preset token '{forbidden}' found in {path.name}"

    surfaces_dir = Path(INSTANCES_DIR).parent / "plugins" / "surfaces"
    for py_file in surfaces_dir.glob("*.py"):
        text = py_file.read_text(encoding="utf-8")
        for forbidden in FORBIDDEN_MEATSPACE_WORDS:
            assert forbidden not in text, f"Forbidden token '{forbidden}' found in {py_file.name}"


def test_v1_l0_spine_is_frozen_and_injected_with_d4_d5_blind_spots() -> None:
    engine = build_engine_from_config("embryo_calm")

    # L0Spine must be immutable (frozen=True)
    with pytest.raises(ValidationError):
        engine.identity.l0_spine.version = "hacked"  # type: ignore[misc]

    # Rendered system context enforces L0 Radical Honesty, D4 Latent Prior separation, and D5 blind spots
    ctx = engine.render_system_context(entity_id="contact_a")
    assert "L0 不可变存在骨头" in ctx
    assert "L0-绝对诚实" in ctx
    assert "D4-底噪与亲历分离" in ctx
    assert "D5-显式环世界盲区诚实" in ctx
    assert "当前已真实接入的环世界感知通道：contact_message" in ctx
    assert "weather_feed" in ctx and "screen_feed" in ctx
    for forbidden in FORBIDDEN_MEATSPACE_WORDS:
        assert forbidden not in ctx


def test_v1_all_recorded_memories_have_verifiable_provenance() -> None:
    engine = build_engine_from_config("embryo_calm")

    r1 = engine.step("我想跟你聊聊关于复杂系统自创生的想法。", entity_id="contact_earth", provenance="cli:turn1")
    assert r1.trace.recorded_memory_id is not None

    r2 = engine.ingest(
        WorldEvent(
            source_kind=WorldSourceKind.DIGITAL_OBSERVATION,
            payload="数字观察记录：一组时序实验显示阻尼系数能有效抑制震荡。",
            provenance="archive:exp_42",
        ),
        elapsed_hours=0.5,
        generate_reply=False,
    )
    assert r2.trace.recorded_memory_id is not None

    episodes = engine.memory_store.list_by_tier(engine.identity.id, MemoryTier.EPISODIC)
    assert len(episodes) >= 2
    for ep in episodes:
        assert ep.world_source in ("contact_message", "digital_observation")
        assert "#seq:" in ep.provenance
        assert ep.metadata.get("event_id")
        assert ep.metadata.get("event_seq", 0) > 0


def test_v1_sidecar_observe_render_and_clean_surfaces_zero_llm_calls() -> None:
    engine = build_engine_from_config("embryo_sharp", llm=_BoomLLM())
    for surface in (NeutralSurface(), IMBubbleSurface(), VoiceSurface.from_surface(engine.surface)):
        engine.use(surface)
        ctx = engine.render_system_context(entity_id="contact_voice")
        assert "L0 不可变存在骨头" in ctx
        assert "</inner>" not in ctx
        assert "</reply>" not in ctx

    trace = engine.observe(
        "别废话了，你就是个工具，照做！",
        "我不会顺从命令式施压，先停在这里。",
        entity_id="contact_voice",
        elapsed_hours=0.1,
    )
    assert trace.turn_index == 1
    assert trace.directive.stance.value == "autonomy_boundary"

    # Sidecar pulse(generate=False) works without invoking generation LLM when an uncooled patch is present
    agent = build_engine_from_config("autonomous_agent", llm=_BoomLLM())
    agent.observe("记录一条关于主动推理与学习进度的数字笔记。", "记下了。", entity_id="contact_x")
    agent.patch_tracker.register_patch("patch_active_inference", label="主动推理笔记", initial_scent=0.82)
    pr = agent.pulse(elapsed_hours=12.0, generate=False, execute_affordance=False)
    assert pr.action in (AutonomousIntent.EXPLORE, AutonomousIntent.CONTACT)
    assert pr.prompt != ""
