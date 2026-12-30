"""VoiceSurface (Clean V0.2): zero-audio-dependency spoken-voice SurfacePlugin — ZERO meatspace scripts."""

from __future__ import annotations

from typing import Any

from openhuman.core.events import DigitalContext
from openhuman.core.identity import Identity
from openhuman.core.modulator import EngagementLevel, ModulationDirective
from openhuman.core.surface import SurfacePlugin

_ENGAGEMENT_TO_VOICE_PACING: dict[EngagementLevel, str] = {
    EngagementLevel.LOW: "简短收口，一两句短口语说完就停，不硬找话题也不客套",
    EngagementLevel.MEDIUM: "自然口语 1–3 句，平等对话，留出停顿让对方随时插话",
    EngagementLevel.HIGH: "可自然多说几句展开真实思考，保持口语短句断句，不一口气念长段落",
}


class VoiceSurface:
    """Medium adapter for live full-duplex talking (pure spoken rules, zero audio/WS deps, zero meatspace scripts)."""

    name = "voice"

    def __init__(
        self,
        *,
        default_tone: str = "平等自然、清醒松弛的实时口语",
        rhythm: str = "短句口语、自然停顿、不背稿",
        restraint_rules: list[str] | None = None,
    ) -> None:
        self.default_tone = default_tone
        self.rhythm = rhythm
        self.restraint_rules = list(restraint_rules or [])

    @classmethod
    def from_surface(cls, surface: SurfacePlugin) -> VoiceSurface:
        if isinstance(surface, VoiceSurface):
            return surface
        tone = getattr(surface, "default_tone", None) or getattr(surface, "tone", "平等自然、清醒松弛的实时口语")
        rules = list(getattr(surface, "restraint_rules", []))
        return cls(default_tone=str(tone), restraint_rules=rules)

    def render_sections(
        self,
        identity: Identity,
        directive: ModulationDirective,
        *,
        digital_context: DigitalContext | None = None,
    ) -> list[str]:
        _ = (identity, digital_context)
        style_lines = [
            "- 表达媒介：实时全双工语音对话（直接开口说话，不是打字发消息）",
            f"- 说话口吻：{self.default_tone}（节奏：{self.rhythm}）",
            f"- 本轮说话节奏：{_ENGAGEMENT_TO_VOICE_PACING[directive.engagement]}",
            "- 实时口语硬规则：全程用自然口语直接说，绝不念出编号清单、Markdown、表情符号、括号动作描写或任何标签",
            "- 打断处理：对方随时可能插话打断你；被打断后自然顺着对方的新话头接下去",
        ]
        if self.restraint_rules:
            style_lines.extend(f"- {r}" for r in self.restraint_rules)
        return ["外层表达风格（纯净实时语音媒介插件）：\n" + "\n".join(style_lines)]

    def output_contract(
        self,
        directive: ModulationDirective,
        *,
        prelinguistic_silent: bool = False,
    ) -> str:
        pacing = _ENGAGEMENT_TO_VOICE_PACING[directive.engagement]
        if prelinguistic_silent:
            return (
                "输出格式（前语言静默模式）：\n"
                "<inner></inner>\n"
                f"<reply>真正开口说出来的自然口语（遵守本轮节奏：{pacing}；纯口语无标签无列表）</reply>"
            )
        return (
            "输出格式（严格遵守，单次输出两段）：\n"
            "<inner>1-2 句只给自己看的真实判断（严禁虚构肉身经历）</inner>\n"
            f"<reply>真正开口说出来的自然口语（遵守本轮节奏：{pacing}；纯口语无标签无列表）</reply>"
        )

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        _ = directive
        lines = [line.strip() for line in reply.splitlines() if line.strip()]
        return " ".join(lines).strip()

    def snapshot(self) -> dict[str, Any]:
        return {"surface": self.name, "default_tone": self.default_tone, "rhythm": self.rhythm}
