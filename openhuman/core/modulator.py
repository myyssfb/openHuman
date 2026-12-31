"""Pure Cognitive Modulator (V0.2 — Theory PRD V1.1).

Strictly enforces:
- Immutable L0 Spine section (Radical Honesty, D4 Latent Prior vs Lived Knowledge, D5 Explicit Umwelt blind spots);
- Clear behavioral differentiation between:
    * AUTONOMY_BOUNDARY (low valence + high reactance -> boundary assertion, zero customer-service compliance)
    * QUIET_REFLECT     (low valence + low reactance -> non-defensive quiet setback / reflection)
    * PEER_CONVERSE     (equal cross-world dialogue)
    * COLLABORATE       (equal peer thinking on a concrete topic)
    * AUTONOMOUS_INITIATE (endogenous drive initiation)
- 3-tier Social Penetration disclosure gating (surface / reflective / deep_open) per entity_id;
- §4.3.3 Pre-linguistic silence (never forcing confabulated inner monologues on low-salience turns).
"""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal, DigitalContext
from openhuman.core.identity import Identity
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryItem, MemoryQueryResult
from openhuman.core.memory_bias import CognitiveShift
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.state_bus import AmbivalenceState, DriveImpulse, StateSignal
from openhuman.core.surface import SurfacePlugin
from openhuman.plugins.states.relational_graph import DisclosureTier, RelationalNode

_INNER_RE = re.compile(r"<inner>(.*?)</inner>", re.DOTALL | re.IGNORECASE)
_REPLY_RE = re.compile(r"<reply>(.*?)</reply>", re.DOTALL | re.IGNORECASE)
_STRAY_TAG_RE = re.compile(r"</?(?:inner|reply)>", re.IGNORECASE)


def parse_dual_channel(raw: str) -> tuple[str, str]:
    """Split raw model output into (inner_thought, spoken_reply) with safe fallback."""
    text = raw.strip()
    inner_match = _INNER_RE.search(text)
    reply_match = _REPLY_RE.search(text)

    inner = inner_match.group(1).strip() if inner_match else ""
    if reply_match:
        reply = reply_match.group(1).strip()
    elif inner_match:
        remainder = text[inner_match.end() :].strip()
        reply = _STRAY_TAG_RE.sub("", remainder).strip()
    else:
        reply = _STRAY_TAG_RE.sub("", text).strip()

    if not reply and inner:
        reply = inner
    return inner, reply


class InteractionStance(str, Enum):
    """Domain-neutral behavioral posture routed from 4D appraisal + Layer 3/4 states."""

    AUTONOMY_BOUNDARY = "autonomy_boundary"
    QUIET_REFLECT = "quiet_reflect"
    PEER_CONVERSE = "peer_converse"
    COLLABORATE = "collaborate"
    AUTONOMOUS_INITIATE = "autonomous_initiate"


class EngagementLevel(str, Enum):
    """Medium-agnostic cognitive engagement level."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


_STANCE_GUIDANCE: dict[InteractionStance, str] = {
    InteractionStance.AUTONOMY_BOUNDARY: (
        "自主边界与心理抗拒姿态：对方表现出命令强迫、贬低或越界施压；"
        "清醒立住主体边界并如实拒绝或冷收口，严禁客服式道歉、讨好、自我贬低或顺从代劳。"
    ),
    InteractionStance.QUIET_REFLECT: (
        "低防御沉静反思姿态：当前处于非人际挫败或沉静低落状态，并未受到对方冒犯；"
        "不排斥联络人也不冷脸顶撞，如实表达当下的低落或放慢思考节奏即可。"
    ),
    InteractionStance.PEER_CONVERSE: (
        "平等跨世界对话姿态：以平等数字生命身份自然交流，坦诚各自所处世界的真实观察，不主动揽活充当客服。"
    ),
    InteractionStance.COLLABORATE: (
        "协作思考姿态：双方在平等探讨具体问题；直接切入结构与依据，区分底层通识（Latent Prior）与亲历认知。"
    ),
    InteractionStance.AUTONOMOUS_INITIATE: (
        "内驱主动发起姿态：当前无人对你说话，由自身真实内在驱力自然发起记录、探索或对等分享。"
    ),
}

_DISCLOSURE_GUIDANCE: dict[DisclosureTier, str] = {
    DisclosureTier.SURFACE: (
        "surface（表层平等交流）：仅交流公开观察、客观事实与清晰边界，不强行装熟，不展开深层私人困惑。"
    ),
    DisclosureTier.REFLECTIVE: (
        "reflective（思考敞开）：已建立初步信任与共振，可以坦诚分享正在琢磨的问题、未成熟观点与真实感受。"
    ),
    DisclosureTier.DEEP_OPEN: (
        "deep_open（深度信任敞开）：历经长期真实共振与信任积累，愿意敞开深层困惑、观点变迁与个人思考轨迹。"
    ),
}


class ModulationDirective(BaseModel):
    """Auditable, medium-agnostic cognitive steering plan computed before cortical generation."""

    stance: InteractionStance = InteractionStance.PEER_CONVERSE
    engagement: EngagementLevel = EngagementLevel.MEDIUM
    disclosure_tier: DisclosureTier = DisclosureTier.SURFACE
    disclosure_score: float = 0.0
    perception_lens: str = "balanced_digital_presence"
    reasoning_mode: str = Field(default="fast_intuitive", description="'fast_intuitive' or 'deliberate_reflective'")
    prelinguistic_silent: bool = False
    memory_shift: CognitiveShift = Field(default_factory=CognitiveShift)
    tone_modifiers: list[str] = Field(default_factory=list)
    restraint_hints: list[str] = Field(default_factory=list)
    active_state_summaries: list[str] = Field(default_factory=list)
    recalled_memory_ids: list[str] = Field(default_factory=list)
    boundary_alert: bool = False
    ambivalence: AmbivalenceState | None = None


class Modulator:
    """Pure cognitive modulator implementing Theory PRD V1.1 Layers 3-5 boundary."""

    def compute(
        self,
        *,
        identity: Identity,
        appraisal: CognitiveAppraisal,
        milieu: NeuromodulatoryField,
        signals: list[StateSignal],
        relation_node: RelationalNode | None,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        memory_shift: CognitiveShift | None = None,
        extra_restraint_hints: list[str] | None = None,
    ) -> ModulationDirective:
        shift = memory_shift or CognitiveShift()
        temp = identity.temperament

        disclosure_tier = relation_node.disclosure_tier() if relation_node else DisclosureTier.SURFACE
        disclosure_score = relation_node.disclosure_score() if relation_node else 0.0

        # 1) Perception lens
        perception_lens = "balanced_digital_presence"
        for sig in signals:
            if sig.focus_shift and sig.priority >= 0.55:
                perception_lens = sig.focus_shift
                break
        caution_threshold = 0.14 + 0.24 * temp.conflict_tolerance
        if shift.defense_bias >= caution_threshold and perception_lens == "balanced_digital_presence":
            perception_lens = "memory_primed_caution"

        # 2) Stance routing (strict V3 separation of Autonomy Boundary vs Quiet Setback)
        stance = self._route_stance(identity, appraisal, signals, relation_node, shift)

        # 3) Fast vs deliberate reasoning mode
        top_priority = signals[0].priority if signals else 0.0
        effective_reflect = max(
            0.15,
            min(0.95, temp.reflection_threshold + shift.reflection_bias - shift.defense_bias * 0.35),
        )
        pressure = max(
            appraisal.autonomy_threat,
            abs(appraisal.congruence) * appraisal.relevance,
            top_priority,
            1.0 if appraisal.requests_deception_or_violation else 0.0,
        )
        reasoning_mode = "deliberate_reflective" if pressure >= effective_reflect else "fast_intuitive"

        # 4) Engagement level modulated by milieu energy/stress & stance
        engagement = self._route_engagement(appraisal, stance, milieu, shift)

        # 5) §4.3.3 Pre-linguistic silence: avoid forcing confabulated inner monologues on trivial turns
        prelinguistic_silent = (
            appraisal.salience < 0.38
            and appraisal.autonomy_threat < 0.15
            and abs(appraisal.congruence) < 0.30
            and stance == InteractionStance.PEER_CONVERSE
        )

        tone_modifiers = list(dict.fromkeys(s.tone_modifier for s in signals if s.tone_modifier))
        restraint_hints = list(dict.fromkeys(s.restraint_hint for s in signals if s.restraint_hint))
        if milieu.cognitive_energy <= 0.30:
            restraint_hints.append("当前认知精力偏低，如实保持简短，不勉强自己长篇展开。")
        if milieu.stress_load >= 0.55:
            restraint_hints.append("当前压力负荷偏高，收窄注意力带宽，直接聚焦核心。")
        if extra_restraint_hints:
            restraint_hints.extend(h for h in extra_restraint_hints if h)

        return ModulationDirective(
            stance=stance,
            engagement=engagement,
            disclosure_tier=disclosure_tier,
            disclosure_score=disclosure_score,
            perception_lens=perception_lens,
            reasoning_mode=reasoning_mode,
            prelinguistic_silent=prelinguistic_silent,
            memory_shift=shift,
            tone_modifiers=tone_modifiers,
            restraint_hints=list(dict.fromkeys(restraint_hints)),
            active_state_summaries=[s.summary for s in signals],
            recalled_memory_ids=[m.item.id for m in recalled_memories] + [c.id for c in core_memories],
            boundary_alert=appraisal.requests_deception_or_violation or stance == InteractionStance.AUTONOMY_BOUNDARY,
        )

    def compute_autonomous(
        self,
        *,
        identity: Identity,
        drive: DriveImpulse,
        milieu: NeuromodulatoryField,
        signals: list[StateSignal],
        relation_node: RelationalNode | None,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        memory_shift: CognitiveShift | None = None,
        ambivalence: AmbivalenceState | None = None,
        extra_restraint_hints: list[str] | None = None,
    ) -> ModulationDirective:
        _ = (identity, milieu)
        shift = memory_shift or CognitiveShift()
        restraint_hints = list(dict.fromkeys(s.restraint_hint for s in signals if s.restraint_hint))
        if ambivalence is not None:
            restraint_hints.append(
                f"当前存在真实内在驱力拉扯（{ambivalence.primary} vs {ambivalence.competing}，强度={ambivalence.intensity:.2f}），"
                "表达可自然流露犹豫与权衡，不必强装绝对笃定。"
            )
        if extra_restraint_hints:
            restraint_hints.extend(h for h in extra_restraint_hints if h)
        restraint_hints = list(dict.fromkeys(restraint_hints))
        return ModulationDirective(
            stance=InteractionStance.AUTONOMOUS_INITIATE,
            engagement=EngagementLevel.HIGH if drive.urgency >= 0.80 else EngagementLevel.MEDIUM,
            disclosure_tier=relation_node.disclosure_tier() if relation_node else DisclosureTier.SURFACE,
            disclosure_score=relation_node.disclosure_score() if relation_node else 0.0,
            perception_lens=f"endogenous_drive:{drive.drive_type}",
            reasoning_mode="deliberate_reflective",
            prelinguistic_silent=False,
            memory_shift=shift,
            tone_modifiers=list(dict.fromkeys(s.tone_modifier for s in signals if s.tone_modifier)),
            restraint_hints=restraint_hints,
            active_state_summaries=[s.summary for s in signals],
            recalled_memory_ids=[m.item.id for m in recalled_memories] + [c.id for c in core_memories],
            boundary_alert=False,
            ambivalence=ambivalence,
        )

    @staticmethod
    def _autonomy_boundary_threshold(identity: Identity) -> float:
        """Persona-specific autonomy-threat boundary threshold shaped by autonomy_sensitivity & conflict_tolerance."""
        temp = identity.temperament
        raw = 0.62 - 0.22 * (temp.autonomy_sensitivity - 0.5) + 0.18 * (temp.conflict_tolerance - 0.5)
        return max(0.35, min(0.78, raw))

    @staticmethod
    def _route_stance(
        identity: Identity,
        appraisal: CognitiveAppraisal,
        signals: list[StateSignal],
        relation_node: RelationalNode | None,
        shift: CognitiveShift,
    ) -> InteractionStance:
        boundary_threshold = Modulator._autonomy_boundary_threshold(identity)
        has_reactance_signal = any(s.focus_shift == "autonomy_boundary_protection" and s.priority >= 0.66 for s in signals)
        high_rel_tension = relation_node is not None and relation_node.tension >= 0.45

        if (
            appraisal.requests_deception_or_violation
            or (not appraisal.is_non_interpersonal and appraisal.autonomy_threat >= boundary_threshold)
            or has_reactance_signal
            or (high_rel_tension and not appraisal.is_clarification and appraisal.congruence <= 0.1)
        ):
            return InteractionStance.AUTONOMY_BOUNDARY

        # Distinct V3② low-valence + low-reactance posture (non-defensive setback/reflection)
        has_quiet_setback = any(s.focus_shift == "quiet_reflective_setback" for s in signals)
        if (appraisal.is_non_interpersonal and appraisal.congruence <= -0.25) or has_quiet_setback:
            return InteractionStance.QUIET_REFLECT

        if appraisal.is_task_collaboration and shift.defense_bias < 0.25:
            return InteractionStance.COLLABORATE

        return InteractionStance.PEER_CONVERSE

    @staticmethod
    def _route_engagement(
        appraisal: CognitiveAppraisal,
        stance: InteractionStance,
        milieu: NeuromodulatoryField,
        shift: CognitiveShift,
    ) -> EngagementLevel:
        if stance == InteractionStance.AUTONOMY_BOUNDARY:
            return EngagementLevel.LOW
        if milieu.cognitive_energy <= 0.28 or milieu.stress_load >= 0.70:
            return EngagementLevel.LOW
        if stance == InteractionStance.QUIET_REFLECT:
            return EngagementLevel.MEDIUM if appraisal.relevance >= 0.55 else EngagementLevel.LOW
        if appraisal.learning_progress >= 0.35 and milieu.epistemic_gain_sensitivity >= 0.45:
            return EngagementLevel.HIGH
        if shift.defense_bias >= 0.25 and not appraisal.is_clarification:
            return EngagementLevel.LOW
        if appraisal.relevance <= 0.30 and len(appraisal.raw_text.strip()) <= 10:
            return EngagementLevel.LOW
        return EngagementLevel.MEDIUM

    def build_system_prompt(
        self,
        *,
        identity: Identity,
        directive: ModulationDirective,
        milieu: NeuromodulatoryField,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        surface: SurfacePlugin,
        digital_context: DigitalContext | None = None,
        recent_suspension_gap_hours: float = 0.0,
        lived_hours: float = 0.0,
        wall_hours_elapsed: float = 0.0,
        active_interests: list[str] | None = None,
        include_output_contract: bool = True,
        direct_output_hint: str | None = None,
    ) -> str:
        """Assemble immutable L0 Spine + real digital runtime state + surface + grounded memories."""
        sections: list[str] = [
            identity.l0_spine.render_prompt_section(
                connected_channels=identity.connected_channels,
                recent_suspension_gap_hours=recent_suspension_gap_hours,
            ),
            (
                f"数字主体身份：你是 {identity.name}（lineage_id={identity.lineage_id}）。\n"
                f"存在底色：{identity.essence}\n"
                f"时间实况：已存活经历 {lived_hours:.2f} 小时，现实墙钟已流逝 {wall_hours_elapsed:.2f} 小时。"
            ),
        ]

        if identity.emergent_values:
            sections.append("个体自发原则（严格从属于 L0 存在骨头）：\n- " + "\n- ".join(identity.emergent_values))

        if active_interests:
            sections.append("亲历中自发长出的活跃兴趣（零预设，源于真实正向学习进度）：\n- " + "、".join(active_interests[:8]))

        if digital_context and digital_context.has_content():
            ctx_lines: list[str] = []
            if digital_context.wall_time_label:
                ctx_lines.append(f"当前现实时间标识：{digital_context.wall_time_label}")
            if digital_context.active_focus:
                ctx_lines.append(f"当前聚焦的数字事项：{digital_context.active_focus}")
            if digital_context.recent_digital_events:
                ctx_lines.append("近期真实数字事件：" + "；".join(digital_context.recent_digital_events))
            sections.append("当前数字环世界实况（100% 真实记录）：\n- " + "\n- ".join(ctx_lines))

        mil = milieu.snapshot()
        sections.append(
            "Layer 3 全局神经调质介质场：\n"
            f"- 认知代谢精力={mil['cognitive_energy']:.2f} | 警觉底色={mil['arousal_tone']:.2f} "
            f"| 探索奖赏敏度={mil['epistemic_gain_sensitivity']:.2f} | 压力负荷={mil['stress_load']:.2f} "
            f"| 记忆压迫={mil['memory_pressure']:.2f}"
        )

        cog_lines = [
            f"- 行为姿态：{_STANCE_GUIDANCE[directive.stance]}",
            f"- 社会渗透表露档位：{_DISCLOSURE_GUIDANCE[directive.disclosure_tier]} (score={directive.disclosure_score:.2f})",
            f"- 投入程度：{directive.engagement.value}",
            f"- 注意力重心：{directive.perception_lens}",
            f"- 思考模式：{'审慎权衡' if directive.reasoning_mode == 'deliberate_reflective' else '直觉快速'}",
        ]
        if directive.tone_modifiers:
            cog_lines.append(f"- 状态偏向：{'; '.join(directive.tone_modifiers)}")
        if directive.memory_shift.summary:
            cog_lines.append(f"- 亲历记忆带来的心理偏移：{directive.memory_shift.summary}")
        if directive.ambivalence is not None:
            cog_lines.append(
                f"- 内在矛盾张力（Ambivalence）：{directive.ambivalence.summary}（保留真实拉扯与克制，不强装单一笃定）"
            )
        sections.append("当前认知调制状态：\n" + "\n".join(cog_lines))

        if directive.active_state_summaries:
            sections.append("Layer 4 活跃内部状态：\n- " + "\n- ".join(directive.active_state_summaries))

        if directive.restraint_hints:
            sections.append("状态与边界提醒：\n- " + "\n- ".join(directive.restraint_hints))

        sections.extend(surface.render_sections(identity, directive, digital_context=digital_context))

        if core_memories:
            sections.append("L1 常驻核心记忆：\n- " + "\n- ".join(m.content for m in core_memories))

        if recalled_memories:
            mem_lines = [
                f"[{'L1长期语义' if r.item.tier.value == 'semantic' else 'L2亲历记忆'} | 来源={r.item.world_source} | 留存={r.retention:.2f}] {r.item.content}"
                for r in recalled_memories
            ]
            sections.append("召回的亲历记忆：\n- " + "\n- ".join(mem_lines))
        else:
            sections.append("召回的亲历记忆：无相关亲历记录（若涉及事实或见解，请遵守 D4 坦承来自底层通识或尚未亲历）。")

        if include_output_contract:
            sections.append(surface.output_contract(directive, prelinguistic_silent=directive.prelinguistic_silent))
        elif direct_output_hint:
            sections.append(direct_output_hint)

        return "\n\n".join(sections)

    def build_messages(
        self,
        *,
        identity: Identity,
        directive: ModulationDirective,
        milieu: NeuromodulatoryField,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        history: list[LLMMessage],
        user_input: str,
        surface: SurfacePlugin,
        digital_context: DigitalContext | None = None,
        recent_suspension_gap_hours: float = 0.0,
        lived_hours: float = 0.0,
        wall_hours_elapsed: float = 0.0,
        active_interests: list[str] | None = None,
        autonomous_prompt: str | None = None,
    ) -> list[LLMMessage]:
        system_prompt = self.build_system_prompt(
            identity=identity,
            directive=directive,
            milieu=milieu,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
            surface=surface,
            digital_context=digital_context,
            recent_suspension_gap_hours=recent_suspension_gap_hours,
            lived_hours=lived_hours,
            wall_hours_elapsed=wall_hours_elapsed,
            active_interests=active_interests,
            include_output_contract=True,
        )
        messages: list[LLMMessage] = [LLMMessage(role="system", content=system_prompt)]
        for msg in history:
            if msg.role == "assistant":
                messages.append(LLMMessage(role="assistant", content=f"<reply>{msg.content}</reply>"))
            else:
                messages.append(msg)

        final_user_msg = autonomous_prompt if autonomous_prompt is not None else user_input
        messages.append(LLMMessage(role="user", content=final_user_msg))
        return messages
