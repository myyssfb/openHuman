"""Pure Cognitive Modulator: medium-agnostic stance, engagement, memory-bias modulation, and prompt assembly."""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from openhuman.core.events import AmbientContext, EventType, InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryItem, MemoryQueryResult
from openhuman.core.memory_bias import CognitiveShift
from openhuman.core.state_bus import DriveImpulse, StateSignal
from openhuman.core.surface import SurfacePlugin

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


#: Baseline perceived intensity for provocation/boundary_push to force STOP_HERE
#: at neutral conflict_tolerance (0.50). Actual per-persona threshold is modulated
#: by ``identity.cognitive_bias.conflict_tolerance``; softer events still update
#: state and get a normal stance, while an explicit ``is_boundary_violation``
#: always stops regardless of intensity.
PROVOCATION_STOP_INTENSITY = 0.60


class InteractionStance(str, Enum):
    """Domain-neutral behavioral gate: decides whether to engage in problem-solving or simply react/withdraw."""

    JUST_TALK = "just_talk"
    STOP_HERE = "stop_here"
    CASUAL = "casual"
    SOLVE_TOGETHER = "solve_together"
    AUTONOMOUS_INITIATE = "autonomous_initiate"


class EngagementLevel(str, Enum):
    """Medium-agnostic cognitive engagement level (SurfacePlugins map this to length/rhythm)."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


_STANCE_CORE_GUIDANCE: dict[InteractionStance, str] = {
    InteractionStance.JUST_TALK: (
        "非解题陪伴姿态：此刻不是处理任务或提供建议的场合；不给解决办法、不追问排查细节，只做平等、自然的当下回应。"
    ),
    InteractionStance.STOP_HERE: (
        "边界与收敛姿态：明确表达拒绝或冷处理后直接收尾，不在末尾附加建设性替代方案或讨好解释。"
    ),
    InteractionStance.CASUAL: (
        "平等闲聊姿态：顺着当下话题或自身情境自然交流，不刻意将话题转向任务处理。"
    ),
    InteractionStance.SOLVE_TOGETHER: (
        "协作讨论姿态：对方明确在探讨具体问题，结合自身知识边界直接切入核心，不懂的坦诚说明。"
    ),
    InteractionStance.AUTONOMOUS_INITIATE: (
        "内驱主动发起姿态：当前无人对你说话，由你自身的内在驱力或记挂的事项主动开口或记录想法。"
    ),
}


class ModulationDirective(BaseModel):
    """Auditable, medium-agnostic cognitive steering plan computed before generation."""

    stance: InteractionStance = InteractionStance.CASUAL
    engagement: EngagementLevel = EngagementLevel.MEDIUM
    interest_matched: list[str] = Field(default_factory=list)
    perception_lens: str
    goal_order: list[str] = Field(default_factory=list)
    reasoning_mode: str = Field(description="'fast_intuitive' or 'deliberate_reflective'")
    memory_shift: CognitiveShift = Field(default_factory=CognitiveShift)
    tone_modifiers: list[str] = Field(default_factory=list)
    restraint_hints: list[str] = Field(default_factory=list)
    active_state_summaries: list[str] = Field(default_factory=list)
    recalled_memory_ids: list[str] = Field(default_factory=list)
    boundary_alert: bool = False


class Modulator:
    """Pure cognitive modulator — contains zero IM/WeChat/punctuation hardcoding."""

    def compute(
        self,
        identity: Identity,
        event: InteractionEvent,
        signals: list[StateSignal],
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        *,
        memory_shift: CognitiveShift | None = None,
        interest_matched: list[str] | None = None,
    ) -> ModulationDirective:
        shift = memory_shift or CognitiveShift()
        interests = list(interest_matched or [])

        # 1. Perception lens (identity default -> state override -> memory defense shift scaled by conflict tolerance)
        perception_lens = identity.cognitive_bias.perception_focus
        for sig in signals:
            if sig.focus_shift and sig.priority >= 0.65:
                perception_lens = sig.focus_shift
                break
        caution_threshold = 0.12 + 0.24 * identity.cognitive_bias.conflict_tolerance
        if shift.defense_bias >= caution_threshold and perception_lens == identity.cognitive_bias.perception_focus:
            perception_lens = "memory_primed_caution"

        # 2. Goal ordering (hard boundaries > active state goals > default goals)
        goal_order: list[str] = []
        if event.is_boundary_violation:
            goal_order.append("defend_hard_boundaries")
        for sig in signals:
            if sig.goal_boost and sig.goal_boost not in goal_order:
                goal_order.append(sig.goal_boost)
        for goal in identity.default_goals:
            if goal not in goal_order:
                goal_order.append(goal)

        # 3. Fast vs deliberate reasoning mode (modulated by BOTH state AND memory_shift!)
        top_signal_priority = signals[0].priority if signals else 0.0
        effective_threshold = max(
            0.1,
            min(0.95, identity.cognitive_bias.reflection_threshold + shift.reflection_bias - shift.defense_bias * 0.4),
        )
        deliberate_pressure = max(
            event.intensity + max(0.0, shift.defense_bias * 0.4),
            top_signal_priority,
            1.0 if event.is_boundary_violation else 0.0,
        )
        reasoning_mode = (
            "deliberate_reflective" if deliberate_pressure >= effective_threshold else "fast_intuitive"
        )

        # 4. Stance & medium-agnostic engagement level
        stance = self._route_stance(identity, event, signals, shift)
        engagement = self._route_engagement(event, stance, interests, shift)

        tone_modifiers = [s.tone_modifier for s in signals if s.tone_modifier]
        restraint_hints = [s.restraint_hint for s in signals if s.restraint_hint]

        return ModulationDirective(
            stance=stance,
            engagement=engagement,
            interest_matched=interests,
            perception_lens=perception_lens,
            goal_order=goal_order,
            reasoning_mode=reasoning_mode,
            memory_shift=shift,
            tone_modifiers=list(dict.fromkeys(tone_modifiers)),
            restraint_hints=list(dict.fromkeys(restraint_hints)),
            active_state_summaries=[s.summary for s in signals],
            recalled_memory_ids=[m.item.id for m in recalled_memories] + [c.id for c in core_memories],
            boundary_alert=event.is_boundary_violation,
        )

    def compute_autonomous(
        self,
        identity: Identity,
        drive: DriveImpulse,
        signals: list[StateSignal],
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        *,
        memory_shift: CognitiveShift | None = None,
    ) -> ModulationDirective:
        shift = memory_shift or CognitiveShift()
        return ModulationDirective(
            stance=InteractionStance.AUTONOMOUS_INITIATE,
            engagement=EngagementLevel.HIGH if drive.urgency >= 0.8 else EngagementLevel.MEDIUM,
            perception_lens=f"endogenous_drive:{drive.drive_type}",
            goal_order=[f"express_{drive.drive_type}", *identity.default_goals],
            reasoning_mode="deliberate_reflective",
            memory_shift=shift,
            tone_modifiers=[s.tone_modifier for s in signals if s.tone_modifier],
            restraint_hints=[s.restraint_hint for s in signals if s.restraint_hint],
            active_state_summaries=[s.summary for s in signals],
            recalled_memory_ids=[m.item.id for m in recalled_memories] + [c.id for c in core_memories],
            boundary_alert=False,
        )

    @staticmethod
    def _hostility_stop_threshold(identity: Identity) -> float:
        """Compute persona-specific STOP_HERE intensity threshold from conflict_tolerance."""
        # conflict_tolerance in [0.0, 1.0] shifts baseline 0.60 across [0.475, 0.725]:
        # low-tolerance personas cool off earlier; high-tolerance personas shrug off blunt jabs.
        offset = (identity.cognitive_bias.conflict_tolerance - 0.5) * 0.25
        return max(0.45, min(0.80, PROVOCATION_STOP_INTENSITY + offset))

    @staticmethod
    def _route_stance(
        identity: Identity,
        event: InteractionEvent,
        signals: list[StateSignal],
        shift: CognitiveShift,
    ) -> InteractionStance:
        defensive_shifts = {
            "emotional_self_protection",
            "scope_and_boundary_enforcement",
            "relationship_friction_and_trust_repair",
        }
        # Memory defense bias lowers the priority needed to trigger STOP_HERE
        trigger_priority = max(0.50, 0.70 - max(0.0, shift.defense_bias) * 0.4)
        high_friction = any(s.focus_shift in defensive_shifts and s.priority >= trigger_priority for s in signals)

        # A noisy perception label must not turn mild criticism/teasing into a hard
        # STOP_HERE. Explicit boundary violations (is_boundary_violation) still win.
        stop_threshold = Modulator._hostility_stop_threshold(identity)
        hard_hostility = (
            event.event_type in (EventType.BOUNDARY_PUSH, EventType.PROVOCATION)
            and event.intensity >= stop_threshold
        )
        if event.is_boundary_violation or hard_hostility or high_friction:
            return InteractionStance.STOP_HERE

        if event.event_type == EventType.TASK_REQUEST:
            if (
                identity.cognitive_bias.emotional_sensitivity >= 0.65
                and EventType.EMOTIONAL_DISCLOSURE in event.secondary_events
            ):
                return InteractionStance.JUST_TALK
            return InteractionStance.SOLVE_TOGETHER

        if event.event_type == EventType.EMOTIONAL_DISCLOSURE:
            if (
                identity.cognitive_bias.emotional_sensitivity < 0.50
                and EventType.TASK_REQUEST in event.secondary_events
            ):
                return InteractionStance.SOLVE_TOGETHER
            return InteractionStance.JUST_TALK

        if EventType.TASK_REQUEST in event.secondary_events and identity.cognitive_bias.emotional_sensitivity < 0.50:
            return InteractionStance.SOLVE_TOGETHER

        return InteractionStance.CASUAL

    @staticmethod
    def _route_engagement(
        event: InteractionEvent,
        stance: InteractionStance,
        interests: list[str],
        shift: CognitiveShift,
    ) -> EngagementLevel:
        if stance == InteractionStance.STOP_HERE:
            return EngagementLevel.LOW
        if interests:
            return EngagementLevel.HIGH
        if stance == InteractionStance.SOLVE_TOGETHER and event.intensity >= 0.55:
            return EngagementLevel.HIGH
        if shift.defense_bias >= 0.25 and event.event_type != EventType.APOLOGY_REPAIR:
            return EngagementLevel.LOW
        if event.intensity <= 0.30 and len(event.raw_text.strip()) <= 10:
            return EngagementLevel.LOW
        return EngagementLevel.MEDIUM

    def build_system_prompt(
        self,
        identity: Identity,
        directive: ModulationDirective,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        *,
        surface: SurfacePlugin,
        ambient: AmbientContext | None = None,
        include_output_contract: bool = True,
        direct_output_hint: str | None = None,
    ) -> str:
        """Assemble clean cognitive kernel sections + pluggable SurfacePlugin rendering into a system prompt."""
        sections: list[str] = [
            f"你是 {identity.name}（{identity.role}）。",
            f"核心底色：{identity.essence}",
            (
                "主体定位：你是一个与外部世界平等的独立主体，不是默认讨好或替人代劳的工具型客服。"
                "你的反应由自身底色、当前内部状态、历史记忆与当下情境共同决定。"
            ),
        ]

        if identity.hard_boundaries:
            sections.append("硬底线（最高优先级，绝不妥协）：\n- " + "\n- ".join(identity.hard_boundaries))

        if identity.core_values:
            sections.append("核心原则：\n- " + "\n- ".join(identity.core_values))

        if ambient and ambient.has_content():
            amb_lines: list[str] = []
            if ambient.time_of_day:
                amb_lines.append(f"当前时段：{ambient.time_of_day}")
            if ambient.current_activity:
                amb_lines.append(f"当前正在进行：{ambient.current_activity}")
            if ambient.environment:
                amb_lines.append(f"周围环境：{ambient.environment}")
            if ambient.recent_self_events:
                amb_lines.append("近期自身经历：" + "；".join(ambient.recent_self_events))
            sections.append("当前现实情境（自然融入判断，不必刻意报备）：\n- " + "\n- ".join(amb_lines))

        cog_lines = [
            f"- 行为姿态：{_STANCE_CORE_GUIDANCE[directive.stance]}",
            f"- 投入程度：{directive.engagement.value}",
            f"- 注意力重心：{directive.perception_lens}",
            f"- 思考模式：{'审慎权衡' if directive.reasoning_mode == 'deliberate_reflective' else '直觉快速'}",
        ]
        if directive.tone_modifiers:
            cog_lines.append(f"- 状态情绪偏向：{'; '.join(directive.tone_modifiers)}")
        if directive.memory_shift.summary:
            cog_lines.append(f"- 过往记忆对当下的心理偏移：{directive.memory_shift.summary}")
        if directive.interest_matched:
            cog_lines.append(f"- 命中个人兴趣：{', '.join(directive.interest_matched)}")
        sections.append("当前认知调制状态：\n" + "\n".join(cog_lines))

        if directive.active_state_summaries:
            sections.append("活跃内部状态：\n- " + "\n- ".join(directive.active_state_summaries))

        if directive.restraint_hints:
            sections.append("状态边界提醒：\n- " + "\n- ".join(directive.restraint_hints))

        # Delegate ALL medium/voice/personal-life expression rendering to the mounted SurfacePlugin
        sections.extend(surface.render_sections(identity, directive, ambient=ambient))

        if core_memories:
            sections.append("常驻信念记忆：\n- " + "\n- ".join(m.content for m in core_memories))

        if recalled_memories:
            mem_lines = [
                f"[{'长期印象' if r.item.tier.value == 'semantic' else '近期经历'} | 留存={r.retention:.2f}] {r.item.content}"
                for r in recalled_memories
            ]
            sections.append("召回的相关记忆：\n- " + "\n- ".join(mem_lines))

        if include_output_contract:
            sections.append(surface.output_contract(directive))
        elif direct_output_hint:
            sections.append(direct_output_hint)

        return "\n\n".join(sections)

    def build_messages(
        self,
        identity: Identity,
        directive: ModulationDirective,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        history: list[LLMMessage],
        user_input: str,
        *,
        surface: SurfacePlugin,
        ambient: AmbientContext | None = None,
        autonomous_prompt: str | None = None,
    ) -> list[LLMMessage]:
        """Assemble clean cognitive kernel sections + pluggable SurfacePlugin rendering."""
        system_prompt = self.build_system_prompt(
            identity,
            directive,
            core_memories,
            recalled_memories,
            surface=surface,
            ambient=ambient,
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
