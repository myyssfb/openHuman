"""NeutralSurface: clean, medium-agnostic default surface plugin for authentic digital life."""

from __future__ import annotations

from typing import Any

from openhuman.core.events import DigitalContext
from openhuman.core.identity import Identity
from openhuman.core.modulator import EngagementLevel, ModulationDirective


class NeutralSurface:
    """Medium-agnostic surface adapter suitable for digital life runtimes, memos, or CLI hosts."""

    name = "neutral"

    def __init__(self, *, tone: str = "自然、清醒、平实直接") -> None:
        self.tone = tone

    def render_sections(
        self,
        identity: Identity,
        directive: ModulationDirective,
        *,
        digital_context: DigitalContext | None = None,
    ) -> list[str]:
        _ = (identity, digital_context)
        length_hint = {
            EngagementLevel.LOW: "保持简短直接，不展开多余解释",
            EngagementLevel.MEDIUM: "篇幅适中，平实自然表达真实判断",
            EngagementLevel.HIGH: "可充分展开自身思考、依据或基于亲历记忆的观察",
        }[directive.engagement]
        return [f"表达媒介（中立默认）：\n- 基础表达风格：{self.tone}\n- 展开程度：{length_hint}"]

    def output_contract(
        self,
        directive: ModulationDirective,
        *,
        prelinguistic_silent: bool = False,
    ) -> str:
        _ = directive
        if prelinguistic_silent:
            return (
                "输出格式（前语言静默模式：本轮为低显著日常交流，无需强行撰写长段内心独白）：\n"
                "<inner></inner>\n"
                "<reply>对外实际发出的自然回复（不含任何标签）</reply>"
            )
        return (
            "输出格式（严格遵守，单次输出两段）：\n"
            "<inner>1-2 句只给自己看的真实判断或权衡（仅记录真实状态，严禁编造经历）</inner>\n"
            "<reply>对外实际发出的自然回复（不含任何标签）</reply>"
        )

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        _ = directive
        return reply.strip()

    def snapshot(self) -> dict[str, Any]:
        return {"surface": self.name, "tone": self.tone}
