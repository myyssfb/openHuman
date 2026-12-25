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
        stance_line = self._extract_line(system_text, "- 行为姿态：")
        has_memory = ("召回的相关记忆：" in system_text) or ("Recalled Relevant Memories:" in system_text)

        if "[内部自主心跳触发" in user_text:
            return (
                f"<inner>自主心跳触发（{lens}），想主动冒个泡。</inner>\n"
                "<reply>突然想到刚才那件事，顺手来问一句你那边怎么样了</reply>"
            )

        if "边界与收敛姿态" in stance_line:
            return (
                f"<inner>触及底线或情绪边界（{lens}），直接收尾。</inner>\n"
                f"<reply>[{lens}] 这事我可不干，先这样吧</reply>"
            )
        if "非解题陪伴姿态" in stance_line:
            mem_note = "记得之前提过，" if has_memory else ""
            return (
                f"<inner>非解题陪伴（{lens}），顺口搭句话。</inner>\n"
                f"<reply>[{lens}] {mem_note}确实挺折腾人的</reply>"
            )
        if "协作讨论姿态" in stance_line or "facts" in lens:
            mem_note = "照之前说的，" if has_memory else ""
            return (
                f"<inner>进入协作讨论（{lens}），直接看核心卡点。</inner>\n"
                f"<reply>[{lens}] {mem_note}先说说具体卡在哪一块</reply>"
            )

        return (
            f"<inner>平等闲聊（{lens}）。</inner>\n"
            f"<reply>[{lens}] 收到，接着说就行（“{user_text[:18]}”）</reply>"
        )

    @staticmethod
    def _extract_line(text: str, prefix: str) -> str:
        for line in text.splitlines():
            if line.startswith(prefix):
                return line[len(prefix) :].strip()
        return ""
