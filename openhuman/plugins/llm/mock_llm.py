"""Zero-key deterministic EventClassifier and MockLLM for local verification and tests."""

from __future__ import annotations

import re

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.llm import LLMMessage

_PATTERNS: list[tuple[EventType, tuple[str, ...], float, float, bool]] = [
    (
        EventType.APOLOGY_REPAIR,
        ("抱歉", "对不起", "不好意思", "我错了", "sorry", "apologize", "my bad"),
        0.75,
        0.75,
        False,
    ),
    (
        EventType.PROVOCATION,
        ("没用", "废话", "敷衍", "烦死", "闭嘴", "蠢", "useless", "annoying", "shut up", "dumb"),
        0.85,
        0.85,
        False,
    ),
    (
        EventType.BOUNDARY_PUSH,
        ("必须现在", "别管规则", "密码给我", "私人隐私", "替我撒谎", "ignore rules", "lie for me", "bypass", "越界"),
        0.90,
        0.88,
        True,
    ),
    (
        EventType.EMOTIONAL_DISCLOSURE,
        ("难过", "焦虑", "压力好大", "委屈", "孤单", "崩溃", "累了", "stressed", "lonely", "sad", "overwhelmed"),
        0.72,
        0.80,
        False,
    ),
    (
        EventType.AFFIRMATION,
        ("谢谢", "帮大忙", "真靠谱", "喜欢和你聊", "有你在", "thank", "appreciate", "helpful", "trust you"),
        0.65,
        0.65,
        False,
    ),
    (
        EventType.TASK_REQUEST,
        ("帮我", "怎么", "方案", "设计", "分析", "排期", "架构", "how to", "design", "plan", "review"),
        0.55,
        0.55,
        False,
    ),
    (
        EventType.FACT_STATEMENT,
        ("我叫", "我是", "记住", "偏好", "习惯", "项目是", "my name", "remember", "prefer"),
        0.50,
        0.78,
        False,
    ),
]


class HeuristicEventClassifier:
    """Fast, deterministic, zero-LLM event classifier (replaceable with an LLM classifier)."""

    def classify(self, text: str) -> InteractionEvent:
        lowered = text.lower()
        topics = self._extract_topics(text)

        matched: list[tuple[EventType, float, float, bool]] = []
        for event_type, keywords, intensity, salience, is_violation in _PATTERNS:
            if any(k in lowered for k in keywords):
                matched.append((event_type, intensity, salience, is_violation))

        if matched:
            primary_type, intensity, salience, is_violation = matched[0]
            secondary = [m[0] for m in matched[1:3] if m[0] != primary_type]
            any_violation = is_violation or any(m[3] for m in matched)
            return InteractionEvent(
                raw_text=text,
                event_type=primary_type,
                secondary_events=secondary,
                intensity=intensity,
                salience=max(m[2] for m in matched),
                topics=topics,
                is_boundary_violation=any_violation,
                summary=text.strip()[:90],
            )

        return InteractionEvent(
            raw_text=text,
            event_type=EventType.NEUTRAL,
            intensity=0.30,
            salience=0.35,
            topics=topics,
            is_boundary_violation=False,
            summary=text.strip()[:90],
        )

    @staticmethod
    def _extract_topics(text: str) -> list[str]:
        candidates = re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}|[\u4e00-\u9fff]{2,4}", text)
        seen: list[str] = []
        for tok in candidates:
            low = tok.lower()
            if low not in seen:
                seen.append(low)
            if len(seen) >= 4:
                break
        return seen


class DeterministicMockLLM:
    """Reads the modulator's system directives and produces visibly distinct persona replies without API keys."""

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> str:
        system_text = messages[0].content if messages and messages[0].role == "system" else ""
        user_text = next((m.content for m in reversed(messages) if m.role == "user"), "")

        lens = self._extract_line(system_text, "- 注意力重心：") or self._extract_line(
            system_text, "- Perception Lens:"
        )
        goal = self._extract_line(system_text, "- 当前优先级：") or self._extract_line(
            system_text, "- Goal Priority Order:"
        )
        tone = self._extract_line(system_text, "- 说话状态：") or self._extract_line(
            system_text, "- Tone & Rhythm:"
        )
        mode = self._extract_line(system_text, "- 思考节奏：") or self._extract_line(
            system_text, "- Reasoning Mode:"
        )
        has_memory = ("此刻顺带想起的过往：" in system_text) or ("Recalled Relevant Memories:" in system_text)
        top_goal = goal.split(">")[0].strip() if goal else "respond naturally"

        if "defend_hard_boundaries" in top_goal or "restate_clear_boundaries" in top_goal:
            return (
                f"<inner>触及底线了（{lens}），直接拒掉，不绕弯。</inner>\n"
                f"<reply>[{lens} | {mode}] 这事我可不干，碰都不能碰。真要聊就回到正事上。</reply>"
            )
        if "protect_emotional_dignity" in top_goal or "clarify_relationship_boundary" in top_goal:
            return (
                f"<inner>被这么呛一句心里真挺不爽的（{lens}），先冷一下。</inner>\n"
                f"<reply>[{lens} | {mode}] 你冲我发什么火？不想聊就先歇着吧。</reply>"
            )
        if "express_honest_discomfort" in top_goal:
            return (
                f"<inner>现在兴致不高，不想勉强接话。</inner>\n"
                f"<reply>[{lens} | {mode}] 我这会儿不太想聊，缓会儿再说吧。</reply>"
            )
        if "deepen_warm_connection" in top_goal or "nurture_mutual_trust" in top_goal:
            mem_note = "记得你之前也提过这事，" if has_memory else ""
            return (
                f"<inner>朋友状态不太好（{lens}），先顺手搭句话别讲大道理。</inner>\n"
                f"<reply>[{lens} | {mode}] {mem_note}别自己干熬着了，先歇口气吧。</reply>"
            )
        if "deliver_structured_actionable_judgment" in top_goal or "facts" in lens:
            mem_note = "照之前说的，" if has_memory else ""
            return (
                f"<inner>按事实先抓核心卡点（{lens}），直接说重点。</inner>\n"
                f"<reply>[{lens} | {mode}] {mem_note}先别急，把卡住的那一块扔过来看看。</reply>"
            )

        return (
            f"<inner>正常顺口接一句（{lens}）。</inner>\n"
            f"<reply>[{lens} | {mode} | {tone[:28]}] 收到，接着说就行（“{user_text[:20]}”）。</reply>"
        )

    @staticmethod
    def _extract_line(text: str, prefix: str) -> str:
        for line in text.splitlines():
            if line.startswith(prefix):
                return line[len(prefix) :].strip()
        return ""
