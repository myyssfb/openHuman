"""VoiceSurface: zero-audio-dependency spoken-voice SurfacePlugin for real-time voice hosts."""

from __future__ import annotations

from typing import Any

from openhuman.core.events import AmbientContext, InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.modulator import EngagementLevel, InteractionStance, ModulationDirective
from openhuman.core.surface import SurfacePlugin
from openhuman.plugins.surfaces.im_bubble import IMBubbleSurface, PersonalLife, VoiceSample

_ENGAGEMENT_TO_VOICE_PACING: dict[EngagementLevel, str] = {
    EngagementLevel.LOW: "简短收口，一两句短口语说完就停，不硬找话题也不客套",
    EngagementLevel.MEDIUM: "自然口语 1–3 句，像熟人面对面随口接话，留出呼吸感让对方随时能插话",
    EngagementLevel.HIGH: "聊到兴头上可自然多说几句，带出自己的经历或联想，但保持口语短句断句，别一口气念长段落",
}


class VoiceSurface:
    """Medium adapter for live full-duplex talking (pure prompt/text rules, zero audio/WS deps)."""

    name = "voice"

    def __init__(
        self,
        *,
        default_tone: str = "熟人面对面实时说话的松弛口吻",
        rhythm: str = "短句口语、自然停顿、不背稿",
        warmth: float = 0.55,
        speech_particles: list[str] | None = None,
        voice_samples: list[dict[str, str] | VoiceSample] | None = None,
        personal_life: dict[str, Any] | PersonalLife | None = None,
        restraint_rules: list[str] | None = None,
    ) -> None:
        self.default_tone = default_tone
        self.rhythm = rhythm
        self.warmth = max(0.0, min(1.0, float(warmth)))
        self.speech_particles = list(speech_particles or [])
        self.voice_samples = [
            s if isinstance(s, VoiceSample) else VoiceSample.model_validate(s)
            for s in (voice_samples or [])
        ]
        if isinstance(personal_life, PersonalLife):
            self.personal_life = personal_life
        elif isinstance(personal_life, dict):
            self.personal_life = PersonalLife.model_validate(personal_life)
        else:
            self.personal_life = PersonalLife()
        self.restraint_rules = list(restraint_rules or [])

    @classmethod
    def from_surface(cls, surface: SurfacePlugin) -> VoiceSurface:
        """Adapt an existing IMBubbleSurface or NeutralSurface into VoiceSurface while keeping persona life."""
        if isinstance(surface, VoiceSurface):
            return surface
        if isinstance(surface, IMBubbleSurface):
            tone = surface.default_tone.replace("回微信", "语音聊天").replace("微信", "口头")
            return cls(
                default_tone=tone,
                rhythm="短句口语、自然停顿、随时可被打断",
                warmth=surface.warmth,
                speech_particles=list(surface.speech_particles),
                voice_samples=list(surface.voice_samples),
                personal_life=surface.personal_life.model_copy(deep=True),
                restraint_rules=list(surface.restraint_rules),
            )
        tone = getattr(surface, "tone", "自然、克制、清晰直接的口语")
        return cls(default_tone=str(tone))

    def evaluate_interest(self, event: InteractionEvent | None) -> list[str]:
        if event is None or not self.personal_life.interests:
            return []
        haystack = (event.raw_text + " " + " ".join(event.topics)).lower()
        hits: list[str] = []
        for interest in self.personal_life.interests:
            key = interest.strip().lower()
            if not key:
                continue
            if key in haystack or any(len(tok) >= 2 and tok in key for tok in event.topics):
                hits.append(interest)
        return hits

    def render_sections(
        self,
        identity: Identity,
        directive: ModulationDirective,
        *,
        ambient: AmbientContext | None = None,
    ) -> list[str]:
        sections: list[str] = []

        life = self.personal_life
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
            sections.append("个人生活底色（聊到相关处自然带出，别硬塞）：\n- " + "\n- ".join(life_lines))

        style_lines = [
            "- 表达媒介：实时全双工语音对话（直接开口说话，不是打字发消息）",
            f"- 说话口吻：{self.default_tone}（节奏：{self.rhythm}）",
            f"- 本轮说话节奏：{_ENGAGEMENT_TO_VOICE_PACING[directive.engagement]}",
            "- 实时口语硬规则：全程用自然口语直接说，绝不念出编号清单、Markdown、表情符号、括号动作描写（如“笑”“叹气”）或任何标签",
            "- 打断处理：对方随时可能插话打断你；被打断后自然顺着对方的新话头接下去，不要执着于把刚才被打断的话念完",
        ]
        if self.speech_particles and directive.stance != InteractionStance.STOP_HERE:
            style_lines.append(f"- 常用松弛口头语（按当下心情偶尔带一点）：{' / '.join(self.speech_particles)}")
        if self.restraint_rules:
            style_lines.extend(f"- {r}" for r in self.restraint_rules)
        sections.append("外层表达风格（实时语音媒介插件）：\n" + "\n".join(style_lines))

        if self.voice_samples:
            sample_blocks = []
            for s in self.voice_samples:
                spoken = "，".join(part.strip() for part in s.reply.splitlines() if part.strip())
                sample_blocks.append(f"- 场景：{s.situation}\n  当下想法：{s.inner}\n  开口说：{spoken}")
            sections.append("平时的口语分寸参考（只学节奏与态度，不要照搬原话）：\n" + "\n".join(sample_blocks))

        return sections

    def output_contract(self, directive: ModulationDirective) -> str:
        pacing = _ENGAGEMENT_TO_VOICE_PACING[directive.engagement]
        return (
            "输出格式（严格遵守，单次输出两段）：\n"
            "<inner>1-2 句只给自己看的内部判断、情绪或权衡</inner>\n"
            f"<reply>真正开口说出来的自然口语（遵守本轮节奏：{pacing}；纯口语，无标签无列表无动作描写）</reply>"
        )

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        lines = [line.strip() for line in reply.splitlines() if line.strip()]
        return " ".join(lines).strip()

    def snapshot(self) -> dict[str, Any]:
        return {"surface": self.name, "warmth": self.warmth, "interests": self.personal_life.interests}
