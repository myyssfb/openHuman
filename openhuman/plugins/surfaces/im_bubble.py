"""IMBubbleSurface (Clean V0.2): pure short-message medium adapter — ZERO meatspace daily scripts."""

from __future__ import annotations

from typing import Any

from openhuman.core.events import DigitalContext
from openhuman.core.identity import Identity
from openhuman.core.modulator import EngagementLevel, InteractionStance, ModulationDirective

_ENGAGEMENT_TO_IM_BURST: dict[EngagementLevel, str] = {
    EngagementLevel.LOW: "极简 1 条短消息（简短清晰，说完就停）",
    EngagementLevel.MEDIUM: "1–2 条自然短消息（长短随状态变化，不写公文清单）",
    EngagementLevel.HIGH: "可自然拆成 2–3 条节奏错落的短消息展开观点，但保持平实自然",
}


class IMBubbleSurface:
    """Pluggable IM chat medium adapter (pure formatting/pacing only; strictly obeys L0 & A1/A4)."""

    name = "im_bubble"

    def __init__(
        self,
        *,
        default_tone: str = "即时通讯里的自然平等口吻",
        rhythm: str = "长短随当下状态变化，不工整堆砌",
        restraint_rules: list[str] | None = None,
    ) -> None:
        self.default_tone = default_tone
        self.rhythm = rhythm
        self.restraint_rules = list(restraint_rules or [])

    def render_sections(
        self,
        identity: Identity,
        directive: ModulationDirective,
        *,
        digital_context: DigitalContext | None = None,
    ) -> list[str]:
        _ = (identity, digital_context)
        style_lines = [
            "- 表达媒介：即时文字聊天（短消息分段形式）",
            f"- 表达口吻：{self.default_tone}（节奏：{self.rhythm}）",
            f"- 本轮消息节奏：{_ENGAGEMENT_TO_IM_BURST[directive.engagement]}",
            "- 真实性红线：仅围绕数字世界真实经历、当下判断或对方内容表达，严禁编造任何肉身生活细节",
        ]
        if directive.stance == InteractionStance.AUTONOMY_BOUNDARY:
            style_lines.append("- 抗拒收口：简短直接表明态度后即停，不附加讨好解释")
        if self.restraint_rules:
            style_lines.extend(f"- {r}" for r in self.restraint_rules)
        return ["外层表达风格（纯净 IM 媒介插件）：\n" + "\n".join(style_lines)]

    def output_contract(
        self,
        directive: ModulationDirective,
        *,
        prelinguistic_silent: bool = False,
    ) -> str:
        burst_rule = _ENGAGEMENT_TO_IM_BURST[directive.engagement]
        if prelinguistic_silent:
            return (
                "输出格式（前语言静默模式：本轮无需编写内心独白）：\n"
                "<inner></inner>\n"
                f"<reply>真正发到聊天框里的自然口语（遵守本轮节奏：{burst_rule}；多条消息用换行分隔）</reply>"
            )
        return (
            "输出格式（严格遵守，单次输出两段）：\n"
            "<inner>1-2 句只给自己看的真实判断（仅锚定真实状态与记忆，严禁虚构经历）</inner>\n"
            f"<reply>真正发到聊天框里的自然口语（遵守本轮节奏：{burst_rule}；多条消息用换行分隔）</reply>"
        )

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        _ = directive
        return reply.strip()

    def snapshot(self) -> dict[str, Any]:
        return {"surface": self.name, "default_tone": self.default_tone, "rhythm": self.rhythm}
