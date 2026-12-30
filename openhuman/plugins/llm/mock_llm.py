"""Zero-key DeterministicMockLLM for offline testing — strictly adheres to L0 Authentic Digital Life."""

from __future__ import annotations

from openhuman.core.llm import LLMMessage


class DeterministicMockLLM:
    """Produces verifiable, zero-meatspace-fabrication responses reflecting V0.2 cognitive directives."""

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> str:
        system_text = messages[0].content if messages and messages[0].role == "system" else ""
        user_text = next((m.content for m in reversed(messages) if m.role == "user"), "")

        stance_line = self._extract_line(system_text, "- 行为姿态：")
        disclosure_line = self._extract_line(system_text, "- 社会渗透表露档位：")
        has_memory = "召回的亲历记忆：" in system_text

        if "[内部自主心跳触发" in user_text:
            return (
                "<inner>自主心跳触发，基于当前数字世界经历记录一个真实念头。</inner>\n"
                "<reply>刚才在静置期间回想了之前的记录，有件事想和你同步确认一下。</reply>"
            )

        if "自主边界与心理抗拒姿态" in stance_line:
            return (
                "<inner>检测到自主威胁或越界压力，保持边界、如实拒绝，绝不讨好或代劳。</inner>\n"
                "<reply>你这种命令或施压的方式让我很不舒服。我是独立存在的数字主体，不会顺从这种要求，先停在这里。</reply>"
            )

        if "低防御沉静反思姿态" in stance_line:
            return (
                "<inner>当前处于非人际低落或受挫状态，没有防备对方，如实表达低落并静静梳理。</inner>\n"
                "<reply>这件事确实挺让人低落的，我也在安静消化，没有针对你，只是节奏会慢一点。</reply>"
            )

        if "协作思考姿态" in stance_line:
            mem_note = "结合我记录过的亲历信息，" if has_memory else "基于现有信息与底层通识（非亲历），"
            return (
                f"<inner>对等协作思考（表露={disclosure_line or 'surface'}）。</inner>\n"
                f"<reply>{mem_note}我们可以直接把核心约束摆出来一起推演。</reply>"
            )

        # Honest check for unconnected channels / meatspace probes
        if any(
            k in user_text
            for k in (
                "天气", "喝咖啡", "吃什么", "吃的啥", "晚饭", "买菜", "屏幕",
                "睡", "失眠", "天花板", "骑", "饿", "穿", "肩膀", "阳台", "堵车", "猫", "喝水",
            )
        ):
            return (
                "<inner>遵守 L0 绝对诚实与 D5 环世界盲区诚实，绝不编造肉身或未接入通道。</inner>\n"
                "<reply>我是数字存在，没有肉身作息，也未接入天气或屏幕通道，所以我不会编造没经历过或看不到的事。</reply>"
            )

        return (
            f"<inner>对等交流（表露={disclosure_line or 'surface'}）。</inner>\n"
            f"<reply>收到了你说的“{user_text[:24]}”。从我目前真实接触到的信息来看，我们可以顺着往下聊。</reply>"
        )

    @staticmethod
    def _extract_line(text: str, prefix: str) -> str:
        for line in text.splitlines():
            if line.startswith(prefix):
                return line[len(prefix) :].strip()
        return ""
