"""Cognitive Modulator: translates Identity + StateBus signals + Memory into a single-pass directive."""

from __future__ import annotations

from pydantic import BaseModel, Field

from openhuman.core.events import InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.llm import LLMMessage
from openhuman.core.memory import MemoryItem, MemoryQueryResult
from openhuman.core.state_bus import StateSignal


class ModulationDirective(BaseModel):
    """Auditable cognitive steering plan computed before LLM generation."""

    perception_lens: str
    goal_order: list[str] = Field(default_factory=list)
    reasoning_mode: str = Field(description="'fast_intuitive' or 'deliberate_reflective'")
    tone_directives: list[str] = Field(default_factory=list)
    restraint_directives: list[str] = Field(default_factory=list)
    active_state_summaries: list[str] = Field(default_factory=list)
    recalled_memory_ids: list[str] = Field(default_factory=list)
    boundary_alert: bool = False


class Modulator:
    """Deterministic cognitive modulator — keeps latency to a single LLM generation call."""

    def compute(
        self,
        identity: Identity,
        event: InteractionEvent,
        signals: list[StateSignal],
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
    ) -> ModulationDirective:
        # 1. Perception lens: start from identity default, shift if a high-priority state signal overrides
        perception_lens = identity.cognitive_bias.perception_focus
        for sig in signals:
            if sig.focus_shift and sig.priority >= 0.65:
                perception_lens = sig.focus_shift
                break

        # 2. Goal ordering: high-priority state goals boost ahead of default goals,
        #    while boundary alerts always take top slot (conflict hierarchy).
        goal_order: list[str] = []
        if event.is_boundary_violation:
            goal_order.append("defend_hard_boundaries")
        for sig in signals:
            if sig.goal_boost and sig.goal_boost not in goal_order:
                goal_order.append(sig.goal_boost)
        for goal in identity.default_goals:
            if goal not in goal_order:
                goal_order.append(goal)

        # 3. Fast vs deliberate reasoning mode switch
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

        # 4. Tone & restraint directives (expressive inertia + live state modifiers)
        tone_directives = [identity.expression_style.default_tone, f"rhythm: {identity.expression_style.rhythm}"]
        restraint_directives = list(identity.expression_style.restraint_rules)
        for sig in signals:
            if sig.tone_modifier and sig.tone_modifier not in tone_directives:
                tone_directives.append(sig.tone_modifier)
            if sig.restraint_hint and sig.restraint_hint not in restraint_directives:
                restraint_directives.append(sig.restraint_hint)

        return ModulationDirective(
            perception_lens=perception_lens,
            goal_order=goal_order,
            reasoning_mode=reasoning_mode,
            tone_directives=tone_directives,
            restraint_directives=restraint_directives,
            active_state_summaries=[s.summary for s in signals],
            recalled_memory_ids=[m.item.id for m in recalled_memories] + [c.id for c in core_memories],
            boundary_alert=event.is_boundary_violation,
        )

    def build_messages(
        self,
        identity: Identity,
        directive: ModulationDirective,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
        history: list[LLMMessage],
        user_input: str,
    ) -> list[LLMMessage]:
        """Build a peer-level, human-voiced system prompt ordered by conflict hierarchy."""
        sections: list[str] = [
            f"你是 {identity.name}（{identity.role}）。",
            f"你的底色：{identity.essence}",
            (
                "基本关系定位（非常重要）：\n"
                "- 你是一个与对方完全平等的独立个体（朋友/同事），绝对不是 AI 助手、客服、助理或心理咨询师。\n"
                "- 你没有义务讨好、迁就、说教或替对方收拾烂摊子，也没有义务在每句话结尾反问“要不要我帮你… / 你想先从哪开始？”。\n"
                "- 像真人在聊天软件里发消息一样说话：默认 1–3 句自然口语，不用 Markdown 粗体小标题，不随便列 1) 2) 3) 清单。\n"
                "- 严禁客服/心理咨询腔（例如“听起来你很… / 我理解你的感受 / 我改 / 我可以帮你整理…”）。"
            ),
        ]

        if identity.hard_boundaries:
            sections.append("绝对底线（最高优先级，绝不妥协，也不必长篇说教）：\n- " + "\n- ".join(identity.hard_boundaries))

        if identity.core_values:
            sections.append("行事原则：\n- " + "\n- ".join(identity.core_values))

        sections.append(
            "此刻你的内心状态与思考偏向：\n"
            f"- 你第一眼注意到的重心：{directive.perception_lens}\n"
            f"- 反应节奏：{'稍微停一下想清楚再开口' if directive.reasoning_mode == 'deliberate_reflective' else '顺口直接回'}\n"
            f"- 此刻最在意的顺序：{' > '.join(directive.goal_order) if directive.goal_order else '自然回应'}\n"
            f"- 说话感觉：{'; '.join(directive.tone_directives)}"
        )

        if directive.active_state_summaries:
            sections.append("当前情绪与处境：\n- " + "\n- ".join(directive.active_state_summaries))

        if directive.restraint_directives:
            sections.append("表达克制与边界习惯：\n- " + "\n- ".join(directive.restraint_directives))

        if identity.expression_style.anti_patterns:
            sections.append("绝对不要出现这些腔调：\n- " + "\n- ".join(identity.expression_style.anti_patterns))

        if core_memories:
            sections.append("你一直记在心里的事：\n- " + "\n- ".join(m.content for m in core_memories))

        if recalled_memories:
            mem_lines = [
                f"[{'长期印象' if r.item.tier.value == 'semantic' else '近期记忆'} | 清晰度={r.retention:.2f}] {r.item.content}"
                for r in recalled_memories
            ]
            sections.append("此刻顺带想起的过往：\n- " + "\n- ".join(mem_lines))

        system_prompt = "\n\n".join(sections)
        messages: list[LLMMessage] = [LLMMessage(role="system", content=system_prompt)]
        messages.extend(history)
        messages.append(LLMMessage(role="user", content=user_input))
        return messages
