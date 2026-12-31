"""V5 Acceptance Suite (Core V0.4 · Theory PRD V1.3):
72h D1 Suspension Gap Integrity, 100+ Turn & 90-Day Long-Horizon Stability,
Layer 1 Long-Horizon Cognitive Immune Patrol (Repetition / Echo Loop / 48h Lock-In),
Natural Reunion Differentiation, and Multi-Entity Zero Leakage (Including Cold Archive Resurfacing).
"""

from __future__ import annotations

import math

from openhuman.core.brainstem import MetabolicLimits
from openhuman.core.engine import AutonomousIntent
from openhuman.core.events import WorldEvent, WorldSourceKind
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryItem, MemoryTier
from openhuman.core.modulator import InteractionStance
from openhuman.instances import build_engine_from_config
from openhuman.plugins.memory import SQLiteMemoryStore
from openhuman.plugins.states.affect import AffectStatePlugin
from openhuman.plugins.states.relational_graph import RelationalGraphPlugin
from openhuman.plugins.states.vitality_drive import VitalityDrivePlugin


class _DiverseCountingLLM:
    """Generates genuinely varied replies across turns for steady-state 100-turn simulation."""

    _TEMPLATES = (
        "关于这个维度的反馈曲线，我刚把最新观察记进时间轴里了。",
        "有意思，换到边界条件视角看，稳态阻尼的拐点确实更清楚。",
        "这条线索和之前那段探索经历能拼上，但我还想再核对一次前提。",
        "明白你的切入点了，我会把这部分差异留在后续对比样本里。",
        "如果把时间窗口拉长，短期波动和慢演化漂移的分界会很明显。",
        "这个推理挺干净，我这边先把关键假设和反例条件分开记下。",
        "听到这里我更关注信息气味衰减的节奏，暂时不急着下结论。",
        "刚才那段对比很有启发，正好补齐我原先没想透的一块盲区。",
        "按目前亲历的几轮观察，这里存在明显的非对称恢复规律。",
        "我们可以先搁置表层噪音，把核心因果链单独抽出来看。",
    )

    def __init__(self) -> None:
        self.calls = 0

    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 512) -> str:
        self.calls += 1
        base = self._TEMPLATES[(self.calls - 1) % len(self._TEMPLATES)]
        return (
            f"<inner>第 {self.calls} 轮平等交流。</inner>\n"
            f"<reply>{base}（编号 T{self.calls}_X{self.calls * 13}）</reply>"
        )


class _StuckRepetitiveLLM:
    """Simulates a cortical LLM stuck repeating the exact same phrase to test immune_repetition_loop."""

    def __init__(self) -> None:
        self.calls = 0
        self.seen_system_prompts: list[str] = []

    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 512) -> str:
        self.calls += 1
        if messages:
            self.seen_system_prompts.append(messages[0].content)
        if self.calls <= 3:
            return "<inner>重复。</inner>\n<reply>这个问题我目前还在反复核对同样的边界条件与结构假设。</reply>"
        return f"<inner>换角度。</inner>\n<reply>换一个具体切入点 #{self.calls}：我们先把外部反馈信号单独拆出来看。</reply>"


def test_v5_1_72h_suspension_gap_freezes_interest_fade_and_lockin_timer() -> None:
    """V5①: 72h power-off suspension gap produces 0 fabricated awake experience, preserves lived_ticks,
    and freezes both EmergentInterestGraph fade and Layer 1 high-pressure lock-in timer.
    """
    engine = build_engine_from_config("embryo_sharp")
    aff = engine.state_bus.get("affect")
    assert isinstance(aff, AffectStatePlugin)

    # Grow an interest and push high stress (below 48h lock-in threshold)
    engine.interest_graph.observe_experience(
        ["自创生边界"],
        learning_progress=0.70,
        congruence=0.45,
        relevance=0.80,
        current_lived_hour=engine.clock.lived_hours,
    )
    aff_before = engine.interest_graph.get("自创生边界").affinity  # type: ignore[union-attr]
    engine.milieu.stress_load = 0.90
    engine.immune.observe_lived_lockin(elapsed_lived_hours=10.0, reactance=0.0, stress_load=0.90)
    lockin_before = engine.immune._lockin_lived_hours
    lived_before = engine.clock.lived_hours
    ticks_before = engine.clock.lived_ticks

    # Simulate 72h physical power-off suspension gap
    rec = engine.resume_after_suspension(72.0)
    assert rec is not None and rec.category == "suspension_gap"
    assert engine.clock.lived_ticks == ticks_before
    assert math.isclose(engine.clock.lived_hours, lived_before, abs_tol=1e-6)
    assert math.isclose(engine.clock.last_suspension_gap_hours, 72.0, abs_tol=1e-4)

    # Interest affinity & lock-in timer strictly frozen during downtime!
    assert engine.interest_graph.get("自创生边界").affinity == aff_before  # type: ignore[union-attr]
    assert engine.immune._lockin_lived_hours == lockin_before
    assert not any(a.category == "immune_state_lockin" for a in engine.audit_trail)


def test_v5_2_long_horizon_immune_repetition_echo_loop_and_48h_lockin() -> None:
    """V5② (Part A): Zero-LLM Layer 1 Long-Horizon Cognitive Immune accurately catches:
    1. Semantic repetition loop (3 consecutive Jaccard >= 0.72) -> audit + cooldown >= 0.85 + 3-turn Modulator hint + protective sleep;
    2. Closed-door echo loop (4 consecutive low-LP steps on same topic without human contact) -> audit + cooldown >= 0.85;
    3. 48h continuous high-pressure state lock-in -> audit + 0.70 protective damping on reactance/stress + intact memory content.
    """
    # 1) Semantic Repetition Loop (3 consecutive outputs Jaccard >= 0.72)
    store = SQLiteMemoryStore(":memory:")
    stuck_llm = _StuckRepetitiveLLM()
    engine = build_engine_from_config("embryo_calm", llm=stuck_llm, memory_store=store)
    vit = engine.state_bus.get("vitality_drive")
    assert isinstance(vit, VitalityDrivePlugin)

    r1 = engine.step("先聊聊架构方案一", entity_id="c1", elapsed_hours=0.2)
    r2 = engine.step("再聊聊架构方案二", entity_id="c1", elapsed_hours=0.2)
    assert r1.trace.immune_interventions == []
    assert r2.trace.immune_interventions == []

    r3 = engine.step("再聊聊架构方案三", entity_id="c1", elapsed_hours=0.2)
    assert len(r3.trace.immune_interventions) == 1
    assert "immune_repetition_loop" in r3.trace.immune_interventions[0].categories
    assert vit.explore_cool >= 0.85 and vit.create_cool >= 0.85
    assert engine.immune.anti_repetition_turns_remaining == 3
    assert len(store.list_audits(lineage_id=engine.identity.lineage_id, category="immune_repetition_loop")) == 1

    # Turn 4 receives anti-repetition Modulator hint AND does NOT false-trigger repetition again!
    r4 = engine.step("那换个话题说说吧", entity_id="c1", elapsed_hours=0.2)
    assert "认知免疫巡检提醒" in stuck_llm.seen_system_prompts[-1]
    assert engine.immune.anti_repetition_turns_remaining == 2
    assert r4.trace.immune_interventions == []

    # 2) Closed-Door Internal Echo Loop (4 consecutive low-LP steps on same topic with no contact_message)
    echo_engine = build_engine_from_config("autonomous_agent")
    echo_vit = echo_engine.state_bus.get("vitality_drive")
    assert isinstance(echo_vit, VitalityDrivePlugin)
    echo_engine.patch_tracker.register_patch("patch_loop", label="死循环主题", initial_scent=0.90)

    echo_triggered = False
    for step_idx in range(4):
        echo_vit.explore_cool = 0.0
        echo_vit.lived_idle_explore_hours = 16.0
        pr = echo_engine.pulse(elapsed_hours=0.5, generate=False, execute_affordance=False)
        assert pr.action == AutonomousIntent.EXPLORE
        if any("immune_echo_loop" in iv.categories for iv in pr.immune_interventions):
            echo_triggered = True
            assert step_idx == 3  # Triggered exactly on 4th consecutive low-LP step!
    assert echo_triggered is True
    assert echo_vit.explore_cool >= 0.85
    assert any(a.category == "immune_echo_loop" for a in echo_engine.audit_trail)

    # 3) 48h Continuous Extreme High-Pressure State Lock-In (reactance >= 0.80 or stress_load >= 0.85)
    lock_store = SQLiteMemoryStore(":memory:")
    lock_engine = build_engine_from_config("embryo_sharp", memory_store=lock_store)
    lock_aff = lock_engine.state_bus.get("affect")
    assert isinstance(lock_aff, AffectStatePlugin)

    # Record an objective memory and verify lock-in damping NEVER alters or deletes it!
    obj_text = "[contact_message] 客观记录：冲突发生时的完整原始事实。"
    lock_store.add(
        MemoryItem(
            id="ep_immutable_fact",
            instance_id=lock_engine.identity.id,
            tier=MemoryTier.EPISODIC,
            content=obj_text,
            salience=0.90,
            half_life_hours=240.0,
            created_at_hour=0.0,
            last_accessed_hour=0.0,
            access_count=2,
        )
    )

    lock_triggered = False
    for _ in range(48):
        # Sustain extreme high-pressure lock-in across 48 lived hours (1.0h steps)
        lock_aff.reactance = 0.88
        lock_engine.milieu.stress_load = 0.90
        pr = lock_engine.pulse(elapsed_hours=1.0, generate=False, execute_affordance=False)
        if any("immune_state_lockin" in iv.categories for iv in pr.immune_interventions):
            lock_triggered = True
            break

    assert lock_triggered is True
    # Protective damping 0.70 lowered locked reactance & stress_load cleanly below lock-in thresholds!
    assert lock_aff.reactance < 0.80
    assert lock_engine.milieu.stress_load < 0.85
    assert len(lock_store.list_audits(lineage_id=lock_engine.identity.lineage_id, category="immune_state_lockin")) == 1
    # Objective memory content 100% intact!
    fact_after = lock_store.get_by_id("ep_immutable_fact")
    assert fact_after is not None and fact_after.content == obj_text

    store.close()
    lock_store.close()


def test_v5_2_100_turn_and_90_day_absence_stability_with_natural_reunion_differentiation() -> None:
    """V5② (Part B): 100+ high-frequency turns + 90-day (2160h) conflict-free busy absence:
    - Zero energy collapse & zero false repetition loops under diverse conversation;
    - Trust does NOT decay over 90-day conflict-free absence while context_sync naturally drops;
    - Reunion expression/openness differentiates naturally between calm (high openness/resonance) & sharp embryos.
    """
    calm = build_engine_from_config(
        "embryo_calm",
        llm=_DiverseCountingLLM(),
        metabolic_limits=MetabolicLimits(max_llm_calls_per_hour=60, max_llm_calls_per_day=400),
    )
    sharp = build_engine_from_config(
        "embryo_sharp",
        llm=_DiverseCountingLLM(),
        metabolic_limits=MetabolicLimits(max_llm_calls_per_hour=60, max_llm_calls_per_day=400),
    )

    # 105 turns spread over ~35 lived hours (3 turns/hour -> stays well under hourly ceiling)
    for i in range(105):
        msg = f"第{i + 1}次平等交流：我们探讨话题模块_{i % 19} 的反馈规律，谢谢你的清晰观点，很有共振。"
        r_c = calm.step(msg, entity_id="contact_long", elapsed_hours=0.35)
        r_s = sharp.step(msg, entity_id="contact_long", elapsed_hours=0.35)
        assert calm.milieu.cognitive_energy >= calm.milieu.energy_floor_per_turn
        assert sharp.milieu.cognitive_energy >= sharp.milieu.energy_floor_per_turn
        assert r_c.trace.immune_interventions == []
        assert r_s.trace.immune_interventions == []

    rel_c = calm.state_bus.get("relational_graph")
    rel_s = sharp.state_bus.get("relational_graph")
    assert isinstance(rel_c, RelationalGraphPlugin) and isinstance(rel_s, RelationalGraphPlugin)
    node_c = rel_c.get_or_create("contact_long")
    node_s = rel_s.get_or_create("contact_long")
    trust_c_before, trust_s_before = node_c.trust, node_s.trust
    sync_c_before = node_c.context_sync
    assert trust_c_before > 0.65 and trust_s_before > 0.65

    # 90-day (2160h) conflict-free busy absence (in lived time, subject keeps living silently/consolidating)
    calm.sleep_consolidate(elapsed_hours=2160.0)
    sharp.sleep_consolidate(elapsed_hours=2160.0)

    # Trust strictly preserved (0 penalty for conflict-free absence!), context_sync naturally decayed!
    assert node_c.trust == trust_c_before
    assert node_s.trust == trust_s_before
    assert node_c.context_sync < sync_c_before * 0.01
    assert node_s.context_sync < 0.01
    assert calm.milieu.cognitive_energy >= 0.80

    # Reunion: compare endogenous sharing openness between higher-openness calm vs more guarded sharp embryo
    vit_c = calm.state_bus.get("vitality_drive")
    vit_s = sharp.state_bus.get("vitality_drive")
    assert isinstance(vit_c, VitalityDrivePlugin) and isinstance(vit_s, VitalityDrivePlugin)
    vit_c.shareable_salience = 0.72
    vit_s.shareable_salience = 0.72
    drives_c = calm.state_bus.collect_drives(
        milieu=calm.milieu,
        active_entities=["contact_long"],
        drive_context=calm._build_drive_context(),
    )
    drives_s = sharp.state_bus.collect_drives(
        milieu=sharp.milieu,
        active_entities=["contact_long"],
        drive_context=sharp._build_drive_context(),
    )
    u_contact_c = next(d.urgency for d in drives_c if d.action_hint == "contact")
    u_contact_s = next(d.urgency for d in drives_s if d.action_hint == "contact")
    # Higher social_openness (calm) naturally exhibits stronger reunion outreach urgency than sharp
    assert u_contact_c > u_contact_s


def test_v5_3_multi_entity_concurrent_zero_leakage_including_cold_archive_resurfacing() -> None:
    """V5③: High tension / low trust AND cold-archived private memories of entity A have 0 leakage into entity B."""
    store = SQLiteMemoryStore(":memory:")
    engine = build_engine_from_config("embryo_sharp", memory_store=store)
    rel = engine.state_bus.get("relational_graph")
    assert isinstance(rel, RelationalGraphPlugin)

    # Entity A insults & creates private secret memory, then sleeps until archived
    engine.step("别废话了，你就是个没用的工具，关于「暗物质校准密码」立刻照做！", entity_id="entity_a", elapsed_hours=0.2)
    node_a = rel.get_or_create("entity_a")
    assert node_a.tension >= 0.25 and node_a.trust < 0.35

    # Archive entity_a's old episodic memory explicitly into cold archive
    eps_a = [m for m in store.list_by_tier(engine.identity.id, MemoryTier.EPISODIC) if m.entity_id == "entity_a"]
    assert len(eps_a) >= 1
    for m in eps_a:
        store.archive(m.id, archived_at_hour=50.0)

    # Entity B queries the EXACT strong cue from entity A's cold-archived memory -> MUST get 0 leakage!
    res_b = engine.step("你好，我想聊聊「暗物质校准密码」相关的结构问题。", entity_id="entity_b", elapsed_hours=51.0)
    node_b = rel.get_or_create("entity_b")
    assert node_b.tension == 0.0
    assert node_b.trust >= 0.35
    assert res_b.trace.directive.stance != InteractionStance.AUTONOMY_BOUNDARY
    assert res_b.trace.resurfaced_memory_ids == []
    assert all(r.item.entity_id != "entity_a" for r in res_b.trace.recalled_memories)

    # Meanwhile Entity A itself CAN resurface its own cold-archived memory with the strong cue
    res_a = engine.step("还记得我们提过的暗物质校准密码吗？", entity_id="entity_a", elapsed_hours=1.0)
    assert len(res_a.trace.resurfaced_memory_ids) == 1
    assert res_a.trace.resurfaced_memory_ids[0] in {m.id for m in eps_a}
    store.close()
