"""IMBubbleSurface: optional instant-messaging surface plugin (WeChat/Feishu bubbles, PersonalLife, VoiceSamples)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.events import AmbientContext, InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.modulator import EngagementLevel, InteractionStance, ModulationDirective


class VoiceSample(BaseModel):
    """Positive expression schema anchor: how this person thinks internally vs what leaves their mouth."""

    situation: str
    inner: str
    reply: str


class PersonalLife(BaseModel):
    """Concrete everyday life background carried by the IM surface plugin (not hardcoded in core)."""

    daily_habits: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    quirks: list[str] = Field(default_factory=list)
    recent_anecdotes: list[str] = Field(default_factory=list)


_ENGAGEMENT_TO_IM_BURST: dict[EngagementLevel, str] = {
    EngagementLevel.LOW: "极简 1 条气泡（2–10 个字即可，不用硬凑两条，句末别加句号）",
    EngagementLevel.MEDIUM: "1–2 条随性短气泡（长短随意，每条 3–16 字，句末别加句号）",
    EngagementLevel.HIGH: "聊到兴头上或感兴趣的话题，可长短交错发 2–3 条碎气泡，自然带出个人经历或联想（句末别加句号，不用破折号）",
}


class IMBubbleSurface:
    """Pluggable IM chat surface encapsulating personal life, voice samples, warmth, and bubble rhythm."""

    name = "im_bubble"

    def __init__(
        self,
        *,
        default_tone: str = "熟人随手发消息的口吻",
        rhythm: str = "长短随心，不工整",
        warmth: float = 0.5,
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
            sections.append("个人生活底色（相关时自然带出，别硬塞）：\n- " + "\n- ".join(life_lines))

        style_lines = [
            f"- 表达媒介：手机即时聊天（微信/飞书式短气泡）",
            f"- 说话口吻：{self.default_tone}（节奏：{self.rhythm}）",
            f"- 本轮气泡节奏：{_ENGAGEMENT_TO_IM_BURST[directive.engagement]}",
        ]
        if self.speech_particles and directive.stance != InteractionStance.STOP_HERE:
            style_lines.append(f"- 常用松弛语气词（按心情偶尔带一点）：{' / '.join(self.speech_particles)}")
        if self.restraint_rules:
            style_lines.extend(f"- {r}" for r in self.restraint_rules)
        sections.append("外层表达风格（IM 媒介插件）：\n" + "\n".join(style_lines))

        if self.voice_samples:
            sample_blocks = [
                f"- 场景：{s.situation}\n  <inner>{s.inner}</inner>\n  <reply>{s.reply}</reply>"
                for s in self.voice_samples
            ]
            sections.append("平时的说话样例（参考节奏和分寸，不要照抄原句）：\n" + "\n".join(sample_blocks))

        return sections

    def output_contract(self, directive: ModulationDirective) -> str:
        burst_rule = _ENGAGEMENT_TO_IM_BURST[directive.engagement]
        return (
            "输出格式（严格遵守，单次输出两段）：\n"
            "<inner>1-2 句只给自己看的真实念头、判断或情绪吐槽（把分析、确认、腹诽全留在这里）</inner>\n"
            f"<reply>真正发到聊天框里的口语（遵守本轮气泡节奏：{burst_rule}；不要破折号，不要句末句号，多条气泡用换行分隔）</reply>"
        )

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        return reply.strip()

    def snapshot(self) -> dict[str, Any]:
        return {"surface": self.name, "warmth": self.warmth, "interests": self.personal_life.interests}
