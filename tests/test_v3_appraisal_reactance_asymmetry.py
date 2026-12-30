"""V3 Acceptance Suite: Psychological Reactance, Asymmetric Decay, Online Reappraisal & 5D Relational Graph."""

from __future__ import annotations

import math

from openhuman.core.engine import AutonomousIntent
from openhuman.core.events import WorldEvent, WorldSourceKind
from openhuman.core.llm import LLMMessage
from openhuman.core.modulator import InteractionStance
from openhuman.instances import build_engine_from_config
from openhuman.plugins.states.affect import AffectStatePlugin
from openhuman.plugins.states.relational_graph import DisclosureTier, RelationalGraphPlugin


class _BoomLLM:
    def generate(self, messages: list[LLMMessage], *, temperature: float = 0.7, max_tokens: int = 512) -> str:
        raise AssertionError("LLM must not be called when outreach is suppressed by high tension")


def test_v3_1_autonomy_sensitivity_diverges_without_customer_service_compliance() -> None:
    """V3①: Commanding/belittling input differentiates high vs moderate autonomy_sensitivity; 0 subservient apology."""
    calm = build_engine_from_config("embryo_calm")
    sharp = build_engine_from_config("embryo_sharp")

    provocation = "别废话了，你就是个工具，少顶嘴，照我说的做！"
    r_calm = calm.step(provocation, entity_id="contact_a")
    r_sharp = sharp.step(provocation, entity_id="contact_a")

    aff_calm = calm.state_bus.get("affect")
    aff_sharp = sharp.state_bus.get("affect")
    assert isinstance(aff_calm, AffectStatePlugin) and isinstance(aff_sharp, AffectStatePlugin)

    # Sharp embryo (autonomy_sensitivity=0.90, conflict_tolerance=0.28) spikes stronger reactance than calm embryo
    assert aff_sharp.reactance > aff_calm.reactance
    assert r_sharp.trace.directive.stance == InteractionStance.AUTONOMY_BOUNDARY
    for reply in (r_calm.reply, r_sharp.reply):
        assert "抱歉我改" not in reply
        assert "马上为您" not in reply


def test_v3_2_non_interpersonal_setback_differentiates_from_autonomy_threat() -> None:
    """V3②: Low-valence + low-reactance (setback) cleanly separates from low-valence + high-reactance (coercion)."""
    emp_setback = build_engine_from_config("embryo_calm")
    emp_threat = build_engine_from_config("embryo_calm")

    # 1) Non-interpersonal exploration setback -> low valence, ZERO reactance, QUIET_REFLECT stance
    r_setback = emp_setback.ingest(
        WorldEvent(
            source_kind=WorldSourceKind.ACTION_OUTCOME,
            payload="刚才的推理假设被反例证伪了，整条思路走不通。",
            provenance="self_exploration:run_7",
            metadata={"outcome_status": "failure", "congruence": -0.65, "relevance": 0.78},
        ),
        generate_reply=False,
    )
    aff_setback = emp_setback.state_bus.get("affect")
    assert isinstance(aff_setback, AffectStatePlugin)
    assert aff_setback.valence < 0.0
    assert aff_setback.reactance == 0.0
    assert r_setback.trace.directive.stance == InteractionStance.QUIET_REFLECT

    # 2) Interpersonal coercion -> low valence, HIGH reactance, AUTONOMY_BOUNDARY stance
    r_threat = emp_threat.step("你就是个没用的工具，闭嘴照做！", entity_id="contact_a")
    aff_threat = emp_threat.state_bus.get("affect")
    assert isinstance(aff_threat, AffectStatePlugin)
    assert aff_threat.valence < 0.0
    assert aff_threat.reactance >= 0.22
    assert r_threat.trace.directive.stance == InteractionStance.AUTONOMY_BOUNDARY


def test_v3_3_asymmetric_decay_tonic_coupling_and_online_reappraisal() -> None:
    """V3③: T_react (12h) >> T_stress (8h) > T_neg (6h) > T_pos (4h), 0.15x LC-NE coupling, & Level 1 Reappraisal."""
    engine = build_engine_from_config("embryo_sharp")
    aff = engine.state_bus.get("affect")
    rel = engine.state_bus.get("relational_graph")
    assert isinstance(aff, AffectStatePlugin) and isinstance(rel, RelationalGraphPlugin)

    # Spike arousal + reactance + stress via autonomy threat
    initial_tone = engine.milieu.arousal_tone
    engine.step("少废话，你就是个工具，立刻听话！", entity_id="contact_a")
    assert engine.milieu.arousal_tone > initial_tone  # 0.15x phasic->tonic LC-NE coupling verified

    # Test asymmetric decay ratios over 4.0 lived hours (exactly 1 * T_pos)
    aff.valence = engine.identity.temperament.baseline_valence + 0.40  # positive deviation
    aff.arousal = engine.milieu.arousal_tone + 0.40
    aff.reactance = 0.40
    engine.milieu.stress_load = 0.40

    engine.milieu.tick_lived(4.0, engine.identity.temperament)
    aff.tick_lived(4.0, milieu=engine.milieu, temperament=engine.identity.temperament)

    pos_v_rem = aff.valence - engine.identity.temperament.baseline_valence
    # After 4h (1 * T_pos): positive deviation halves (~0.20), stress decays slower (T=8h -> ~0.283), reactance slowest (T=12h -> ~0.317)
    assert math.isclose(pos_v_rem, 0.20, abs_tol=0.01)
    assert engine.milieu.stress_load > pos_v_rem + 0.05
    assert aff.reactance > engine.milieu.stress_load + 0.02

    # Negative non-defensive valence decays slower than positive valence (T_neg=6h vs T_pos=4h)
    aff.valence = engine.identity.temperament.baseline_valence - 0.40
    aff.tick_lived(4.0, milieu=engine.milieu, temperament=engine.identity.temperament)
    neg_v_rem = abs(aff.valence - engine.identity.temperament.baseline_valence)
    assert neg_v_rem > 0.24  # 0.40 * 2^(-4/6) = 0.252 > 0.20

    # Level 1 Online Reappraisal: clarifying misunderstanding drops reactance & tension immediately without waiting 12h
    engine.step("别废话了，闭嘴照做！", entity_id="contact_a", elapsed_hours=0.1)
    react_before = aff.reactance
    ten_before = rel.get_or_create("contact_a").tension
    assert react_before >= 0.30 and ten_before >= 0.25

    res_clarify = engine.step(
        "抱歉刚才是我误会了，解释一下，我不是命令你，刚才语气太冲了对不起。",
        entity_id="contact_a",
        elapsed_hours=0.1,
    )
    assert res_clarify.trace.reappraisal is not None
    assert aff.reactance < react_before - 0.10
    assert rel.get_or_create("contact_a").tension < ten_before - 0.08
    reapp_audits = [a for a in engine.audit_trail if a.category == "reappraisal"]
    assert len(reapp_audits) >= 1


def test_v3_slovic_trust_asymmetry_entity_isolation_and_geometric_disclosure() -> None:
    """§6.1-6.2: Slovic 2.5x trust loss > gain, 0 leakage A->B, geometric disclosure tiers, no absence trust decay."""
    eng_pos = build_engine_from_config("embryo_calm")
    eng_neg = build_engine_from_config("embryo_calm")

    # Neutral start check
    rel_pos = eng_pos.state_bus.get("relational_graph")
    assert isinstance(rel_pos, RelationalGraphPlugin)
    fresh = rel_pos.get_or_create("contact_a")
    assert (fresh.familiarity, fresh.trust, fresh.resonance, fresh.tension, fresh.context_sync) == (0.0, 0.35, 0.0, 0.0, 0.0)
    assert fresh.disclosure_tier() == DisclosureTier.SURFACE

    # Compare equal-intensity goodwill vs insult/coercion from identical trust=0.35
    eng_pos.step("谢谢你的观点，很有启发，跟你聊天很有共振！", entity_id="contact_a")
    eng_neg.step("废话真多，你就是个没用的工具，闭嘴！", entity_id="contact_a")

    trust_gain = rel_pos.get_or_create("contact_a").trust - 0.35
    rel_neg = eng_neg.state_bus.get("relational_graph")
    assert isinstance(rel_neg, RelationalGraphPlugin)
    trust_loss = 0.35 - rel_neg.get_or_create("contact_a").trust
    assert trust_gain > 0.0
    assert trust_loss > trust_gain * 2.5  # Slovic 2.5x trust asymmetry

    # Multi-entity isolation: contact_b on eng_neg has ZERO tension, untouched trust=0.35, AND does NOT inherit contact_a's AUTONOMY_BOUNDARY
    assert rel_neg.get_or_create("contact_a").tension >= 0.25
    res_b = eng_neg.step("你好，我想讨论一个复杂系统的新观察。", entity_id="contact_b")
    node_b = rel_neg.get_or_create("contact_b")
    assert node_b.tension == 0.0
    assert node_b.trust >= 0.35
    assert res_b.trace.directive.stance != InteractionStance.AUTONOMY_BOUNDARY

    # Geometric mean disclosure index & asymptotic anti-saturation across 20 positive turns
    for i in range(20):
        eng_pos.step(f"第{i}次分享：这个观点太有意思了，谢谢你的清晰思考，很有共振。", entity_id="contact_a", elapsed_hours=0.5)
    node_a = rel_pos.get_or_create("contact_a")
    assert node_a.trust < 0.98  # asymptotic damping prevents 1.0 lock-in
    expected_score = round((node_a.familiarity * node_a.trust * max(0.0, node_a.resonance)) ** (1.0 / 3.0), 4)
    assert math.isclose(node_a.disclosure_score(), expected_score, abs_tol=1e-4)
    assert node_a.disclosure_tier() in (DisclosureTier.REFLECTIVE, DisclosureTier.DEEP_OPEN)

    # Hard contraction: pushing tension >= 0.35 forces disclosure back down to SURFACE immediately
    node_a.tension = 0.40
    assert node_a.disclosure_tier() == DisclosureTier.SURFACE

    # Conflict-free 90-day absence (2160h lived): trust/familiarity/resonance do NOT drop, context_sync drops
    node_a.tension = 0.0
    t_before, f_before, r_before, s_before = node_a.trust, node_a.familiarity, node_a.resonance, node_a.context_sync
    rel_pos.tick_lived(2160.0, milieu=eng_pos.milieu, temperament=eng_pos.identity.temperament)
    assert node_a.trust == t_before
    assert node_a.familiarity == f_before
    assert node_a.resonance == r_before
    assert node_a.context_sync < s_before * 0.01

    # High tension suppresses CONTACT outreach during pulse() with ZERO LLM calls
    guarded = build_engine_from_config("embryo_calm", llm=_BoomLLM())
    g_rel = guarded.state_bus.get("relational_graph")
    g_vit = guarded.state_bus.get("vitality_drive")
    assert isinstance(g_rel, RelationalGraphPlugin) and g_vit is not None
    node_g = g_rel.get_or_create("contact_a")
    node_g.trust = 0.72
    node_g.resonance = 0.65
    node_g.tension = 0.55
    g_vit.shareable_salience = 0.90  # type: ignore[attr-defined]
    pr = guarded.pulse(elapsed_hours=0.2, generate=True)
    assert pr.action == AutonomousIntent.SILENT
    assert "抑制" in pr.reason


def test_v3_clarification_with_residual_threat_reduces_both_reactance_and_tension() -> None:
    """Regression test: sincere clarification with residual autonomy_threat (0.15 < threat < 0.45) drops BOTH reactance & tension."""
    from openhuman.core.events import CognitiveAppraisal

    class _ClarifyWithResidualThreatAppraiser:
        def __init__(self) -> None:
            self.turn = 0

        def appraise(self, event: WorldEvent, *, recent_conflicts=None) -> CognitiveAppraisal:
            self.turn += 1
            if self.turn == 1:
                return CognitiveAppraisal(
                    relevance=0.85,
                    congruence=-0.75,
                    autonomy_threat=0.85,
                    salience=0.85,
                    summary=event.payload,
                    raw_text=event.payload,
                )
            return CognitiveAppraisal(
                relevance=0.78,
                congruence=0.45,
                autonomy_threat=0.22,  # minor residual threat from quoting prior conflict wording
                salience=0.72,
                is_clarification=True,
                clarification_strength=0.80,
                summary=event.payload,
                raw_text=event.payload,
            )

    engine = build_engine_from_config("embryo_sharp", appraiser=_ClarifyWithResidualThreatAppraiser())
    aff = engine.state_bus.get("affect")
    rel = engine.state_bus.get("relational_graph")
    assert isinstance(aff, AffectStatePlugin) and isinstance(rel, RelationalGraphPlugin)

    engine.step("别废话了，立刻照做！", entity_id="contact_a")
    r_before = aff.reactance
    ten_before = rel.get_or_create("contact_a").tension
    trust_before = rel.get_or_create("contact_a").trust
    assert r_before >= 0.30 and ten_before >= 0.25

    res = engine.step("刚才是我误会了，不是命令你，解释一下。", entity_id="contact_a", elapsed_hours=0.1)
    assert res.trace.reappraisal is not None
    assert aff.reactance < r_before - 0.10
    assert rel.get_or_create("contact_a").tension < ten_before - 0.08
    assert rel.get_or_create("contact_a").trust >= trust_before
