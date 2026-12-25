"""Cognitive Modulator: translates Identity + StateBus + Memory into dual-channel (<inner>/<reply>) prompt."""

from __future__ import annotations

import re
from enum import Enum

from pydantic import BaseModel, Field

from openhuman.core.events import AmbientContext, EventType, InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryItem, MemoryQueryResult
from openhuman.core.state_bus import StateSignal


class InteractionStance(str, Enum):
    """Explicit pre-generation stance: decides whether to solve a problem or simply exist/talk."""

    JUST_TALK = "just_talk"
    STOP_HERE = "stop_here"
    CASUAL = "casual"
    SOLVE_TOGETHER = "solve_together"


class BurstMode(str, Enum):
    """Asymmetric IM message rhythm to break uniform LLM sentence-length symmetry."""

    MINIMAL = "minimal"          # 1 ultra-short bubble (1-8 chars), e.g. '行', '？？', '拉倒吧'
    SHORT_CASUAL = "short_casual" # 1-2 short casual bubbles (4-15 chars)
    CHATTER = "chatter"          # 2-3 lively uneven bubbles when interested/engaged, may bring up own story


_STANCE_GUIDANCE: dict[InteractionStance, str] = {
    InteractionStance.JUST_TALK: (
        "纯搭话/陪吐槽：现在不是解决问题的场合。严禁给建议、严禁出办法（连“去喝口水/早点睡/摊开说”都别给）、"
        "严禁追问排查细节或催方案；就像熟人一样顺口接个话茬、吐槽一句，或者顺带提一句你自己的近况或经历。"
    ),
    InteractionStance.STOP_HERE: (
        "亮底线/冷处理：顶回去或拒掉后直接收尾，不要在后面补任何“不过你可以… / 真想解决的话… / 方案发我”之类的建设性尾巴。"
    ),
    InteractionStance.CASUAL: (
        "自然闲聊：顺口接一句当下话题即可，可以自然带出自己手头正在干的事或个人联想，不要把闲聊往干活/解决问题上拽。"
    ),
    InteractionStance.SOLVE_TOGETHER: (
        "就事论事：对方明确在聊具体事情，按你平时的说话方式直接切入要害，不懂的就直说不懂。"
    ),
}

_BURST_GUIDANCE: dict[BurstMode, str] = {
    BurstMode.MINIMAL: "极简 1 条气泡（2–10 个字即可，不用硬凑两条，句末别加句号）",
    BurstMode.SHORT_CASUAL: "1–2 条随性短气泡（长短随意，每条 3–16 字，句末别加句号）",
    BurstMode.CHATTER: "聊到兴头上或感兴趣的话题，可以长短交错发 2–3 条碎气泡，自然带出自己的经历或联想（句末别加句号，禁用破折号）",
}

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
        # Model emitted <inner>...</inner> followed by untagged spoken reply
        remainder = text[inner_match.end() :].strip()
        reply = _STRAY_TAG_RE.sub("", remainder).strip()
    else:
        reply = _STRAY_TAG_RE.sub("", text).strip()

    if not reply and inner:
        # Guard against degenerate output where only <inner> was produced
        reply = inner
    return inner, reply


class ModulationDirective(BaseModel):
    """Auditable cognitive steering plan computed before LLM generation."""

    stance: InteractionStance = InteractionStance.CASUAL
    burst_mode: BurstMode = BurstMode.SHORT_CASUAL
    interest_matched: list[str] = Field(default_factory=list)
    perception_lens: str
    goal_order: list[str] = Field(default_factory=list)
    reasoning_mode: str = Field(description="'fast_intuitive' or 'deliberate_reflective'")
    tone_directives: list[str] = Field(default_factory=list)
    restraint_directives: list[str] = Field(default_factory=list)
    active_state_summaries: list[str] = Field(default_factory=list)
    recalled_memory_ids: list[str] = Field(default_factory=list)
    boundary_alert: bool = False


class Modulator:
    """Deterministic cognitive modulator driving single-pass <inner>/<reply> generation."""

    def compute(
        self,
        identity: Identity,
        event: InteractionEvent,
        signals: list[StateSignal],
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
    ) -> ModulationDirective:
        perception_lens = identity.cognitive_bias.perception_focus
        for sig in signals:
            if sig.focus_shift and sig.priority >= 0.65:
                perception_lens = sig.focus_shift
                break

        goal_order: list[str] = []
        if event.is_boundary_violation:
            goal_order.append("defend_hard_boundaries")
        for sig in signals:
            if sig.goal_boost and sig.goal_boost not in goal_order:
                goal_order.append(sig.goal_boost)
        for goal in identity.default_goals:
            if goal not in goal_order:
                goal_order.append(goal)

        top_signal_priority = signals[0].priority if signals else 0.0
        deliberate_pressure = max(
            event.intensity,
            top_signal_priority,
            1.0 if event.is_boundary_violation else 0.0,
        )
        reasoning_mode = (
            "deliberate_reflective"
            if deliberate_pressure >= identity.cognitive_bias.reflection_threshold
            else "fast_intuitive"
        )

        tone_directives = [identity.expression_style.default_tone, f"节奏：{identity.expression_style.rhythm}"]
        restraint_directives = list(identity.expression_style.restraint_rules)
        for sig in signals:
            if sig.tone_modifier and sig.tone_modifier not in tone_directives:
                tone_directives.append(sig.tone_modifier)
            if sig.restraint_hint and sig.restraint_hint not in restraint_directives:
                restraint_directives.append(sig.restraint_hint)

        stance = self._route_stance(identity, event, signals)
        interest_matched = self._match_interests(identity, event)
        burst_mode = self._route_burst_mode(identity, event, stance, signals, interest_matched)

        return ModulationDirective(
            stance=stance,
            burst_mode=burst_mode,
            interest_matched=interest_matched,
            perception_lens=perception_lens,
            goal_order=goal_order,
            reasoning_mode=reasoning_mode,
            tone_directives=tone_directives,
            restraint_directives=restraint_directives,
            active_state_summaries=[s.summary for s in signals],
            recalled_memory_ids=[m.item.id for m in recalled_memories] + [c.id for c in core_memories],
            boundary_alert=event.is_boundary_violation,
        )

    @staticmethod
    def _match_interests(identity: Identity, event: InteractionEvent) -> list[str]:
        haystack = (event.raw_text + " " + " ".join(event.topics)).lower()
        hits: list[str] = []
        for interest in identity.personal_life.interests:
            key = interest.strip().lower()
            if not key:
                continue
            if key in haystack or any(len(tok) >= 2 and tok in key for tok in event.topics):
                hits.append(interest)
        return hits

    @staticmethod
    def _route_burst_mode(
        identity: Identity,
        event: InteractionEvent,
        stance: InteractionStance,
        signals: list[StateSignal],
        interest_matched: list[str],
    ) -> BurstMode:
        if stance == InteractionStance.STOP_HERE:
            return BurstMode.MINIMAL
        if interest_matched:
            return BurstMode.CHATTER
        if stance == InteractionStance.SOLVE_TOGETHER and event.intensity >= 0.55:
            return BurstMode.CHATTER
        if event.event_type == EventType.APOLOGY_REPAIR:
            return BurstMode.MINIMAL if identity.expression_style.warmth < 0.5 else BurstMode.SHORT_CASUAL
        if event.intensity <= 0.30 and len(event.raw_text.strip()) <= 10:
            return BurstMode.MINIMAL
        if identity.expression_style.warmth >= 0.65 and event.event_type == EventType.EMOTIONAL_DISCLOSURE:
            return BurstMode.CHATTER
        return BurstMode.SHORT_CASUAL

    @staticmethod
    def _route_stance(
        identity: Identity,
        event: InteractionEvent,
        signals: list[StateSignal],
    ) -> InteractionStance:
        """Explicitly decide whether to disable problem-solving impulses before generating text."""
        defensive_shifts = {
            "emotional_self_protection",
            "scope_and_boundary_enforcement",
            "relationship_friction_and_trust_repair",
        }
        high_friction = any(s.focus_shift in defensive_shifts and s.priority >= 0.70 for s in signals)

        if (
            event.is_boundary_violation
            or event.event_type in (EventType.BOUNDARY_PUSH, EventType.PROVOCATION)
            or high_friction
        ):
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

    def build_messages(
        self,
        identity: Identity,
        directive: ModulationDirective,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        history: list[LLMMessage],
        user_input: str,
        *,
        ambient: AmbientContext | None = None,
    ) -> list[LLMMessage]:
        """Build a peer-level dual-channel system prompt with personal life, ambient context, and asymmetric rhythm."""
        sections: list[str] = [
            f"你是 {identity.name}（{identity.role}）。",
            f"底色：{identity.essence}",
            (
                "关系定位：你是与对方完全平等的独立个体（同事或朋友），不是 AI 助手、客服、顾问或心理咨询师。"
                "你有自己的生活、爱好和手头正在干的事，没义务围着对方转，也没义务复述原话或每轮反问。"
            ),
        ]

        life = identity.personal_life
        life_lines: list[str] = []
        if life.daily_habits:
            life_lines.append("平时日常：" + "、".join(life.daily_habits))
        if life.interests:
            life_lines.append("聊到会来劲的事：" + "、".join(life.interests))
        if life.quirks:
            life_lines.append("个人习惯/小癖好：" + "、".join(life.quirks))
        if life.recent_anecdotes:
            life_lines.append("最近自己遇到的事：" + "；".join(life.recent_anecdotes))
        if life_lines:
            sections.append("你自己的生活底色（聊到相关话题可以顺口带出自己的事，别硬塞）：\n- " + "\n- ".join(life_lines))

        if ambient and ambient.has_content():
            amb_lines: list[str] = []
            if ambient.time_of_day:
                amb_lines.append(f"当前时段：{ambient.time_of_day}")
            if ambient.current_activity:
                amb_lines.append(f"你手头正在干嘛：{ambient.current_activity}")
            if ambient.environment:
                amb_lines.append(f"周围环境：{ambient.environment}")
            if ambient.recent_self_events:
                amb_lines.append("刚刚发生的小事：" + "；".join(ambient.recent_self_events))
            sections.append("此刻你所处的现实情境（自然渗透进语气和联想即可，不必每句都报备）：\n- " + "\n- ".join(amb_lines))

        if identity.hard_boundaries:
            sections.append("硬底线（绝不妥协）：\n- " + "\n- ".join(identity.hard_boundaries))

        if identity.core_values:
            sections.append("行事原则：\n- " + "\n- ".join(identity.core_values))

        style_extra = ""
        if identity.expression_style.speech_particles and directive.stance != InteractionStance.STOP_HERE:
            style_extra = f"\n- 常用松弛语气词（按心情偶尔自然带一点，别每句硬加）：{' / '.join(identity.expression_style.speech_particles)}"
        interest_note = (
            f"\n- 戳中你感兴趣的话题：{', '.join(directive.interest_matched)}（可以多唠两句自己的想法或经历）"
            if directive.interest_matched
            else ""
        )

        sections.append(
            "此刻心境与对话姿态（必须遵守）：\n"
            f"- 本轮姿态：{_STANCE_GUIDANCE[directive.stance]}\n"
            f"- 本轮节奏：{_BURST_GUIDANCE[directive.burst_mode]}\n"
            f"- 注意力重心：{directive.perception_lens}\n"
            f"- 思考节奏：{'稍微想清楚再开口' if directive.reasoning_mode == 'deliberate_reflective' else '顺口直接回'}\n"
            f"- 说话状态：{'; '.join(directive.tone_directives)}"
            f"{style_extra}{interest_note}"
        )

        if directive.active_state_summaries:
            sections.append("当前内部状态：\n- " + "\n- ".join(directive.active_state_summaries))

        if directive.restraint_directives:
            sections.append("此刻克制提醒：\n- " + "\n- ".join(directive.restraint_directives))

        if identity.expression_style.voice_samples:
            sample_blocks = [
                f"- 场景：{s.situation}\n  <inner>{s.inner}</inner>\n  <reply>{s.reply}</reply>"
                for s in identity.expression_style.voice_samples
            ]
            sections.append("你平时真实的反应与说话方式（参考这种节奏和分寸，不要照抄原句）：\n" + "\n".join(sample_blocks))

        if core_memories:
            sections.append("你一直记在心里的事：\n- " + "\n- ".join(m.content for m in core_memories))

        if recalled_memories:
            mem_lines = [
                f"[{'长期印象' if r.item.tier.value == 'semantic' else '近期记忆'} | 清晰度={r.retention:.2f}] {r.item.content}"
                for r in recalled_memories
            ]
            sections.append("此刻顺带想起的过往：\n- " + "\n- ".join(mem_lines))

        sections.append(
            "输出格式（严格遵守，单次输出两段）：\n"
            "<inner>1-2 句只给自己看的真实念头、判断或情绪吐槽（把分析、确认、腹诽全留在这里）</inner>\n"
            f"<reply>真正发到微信/飞书里的口语（遵守本轮节奏：{_BURST_GUIDANCE[directive.burst_mode]}；不要破折号，不要句末句号，不写书面排比，多条气泡用换行分隔）</reply>"
        )

        system_prompt = "\n\n".join(sections)
        messages: list[LLMMessage] = [LLMMessage(role="system", content=system_prompt)]
        for msg in history:
            if msg.role == "assistant":
                # Keep tag format consistent across multi-turn history so the model won't drop <inner>/<reply>
                messages.append(LLMMessage(role="assistant", content=f"<reply>{msg.content}</reply>"))
            else:
                messages.append(msg)
        messages.append(LLMMessage(role="user", content=user_input))
        return messages
