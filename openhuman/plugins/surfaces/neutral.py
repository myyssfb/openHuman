"""NeutralSurface: clean, medium-agnostic default surface plugin with zero IM/WeChat assumptions."""

from __future__ import annotations

from typing import Any

from openhuman.core.events import AmbientContext, InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.modulator import EngagementLevel, ModulationDirective


class NeutralSurface:
    """Medium-agnostic surface adapter suitable for general agents, memos, or custom harnesses."""

    name = "neutral"

    def __init__(self, *, tone: str = "自然、克制、清晰直接") -> None:
        self.tone = tone

    def evaluate_interest(self, event: InteractionEvent | None) -> list[str]:
        return []

    def render_sections(
        self,
        identity: Identity,
        directive: ModulationDirective,
        *,
        ambient: AmbientContext | None = None,
    ) -> list[str]:
        length_hint = {
            EngagementLevel.LOW: "保持极简直接，不展开多余解释",
            EngagementLevel.MEDIUM: "篇幅适中，自然直接表达核心态度",
            EngagementLevel.HIGH: "可充分展开自身思考、依据或个人观察",
        }[directive.engagement]
        return [f"表达媒介（中立默认）：\n- 基础语气：{self.tone}\n- 展开程度：{length_hint}"]

    def output_contract(self, directive: ModulationDirective) -> str:
        return (
            "输出格式（严格遵守，单次输出两段）：\n"
            "<inner>1-2 句只给自己看的内部判断、情绪或权衡</inner>\n"
            "<reply>对外实际发出的自然回复（不含任何标签）</reply>"
        )

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        return reply.strip()

    def snapshot(self) -> dict[str, Any]:
        return {"surface": self.name, "tone": self.tone}
