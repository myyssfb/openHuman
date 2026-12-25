"""RelationshipStatePlugin: trust, intimacy, and tension for relational/companion instances."""

from __future__ import annotations

import math
from typing import Any

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.state_bus import StateSignal


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class RelationshipStatePlugin:
    """Tracks relational dynamics with slow natural cooling and conflict thresholds."""

    name = "relationship"

    def __init__(
        self,
        *,
        initial_trust: float = 0.35,
        initial_intimacy: float = 0.25,
        tension_half_life_hours: float = 24.0,
        intimacy_half_life_hours: float = 240.0,
        max_step_delta: float = 0.25,
    ) -> None:
        self.trust = initial_trust  # [0.0, 1.0]
        self.intimacy = initial_intimacy  # [0.0, 1.0]
        self.tension = 0.0  # [0.0, 1.0]
        self.baseline_intimacy = initial_intimacy
        self.tension_half_life_hours = tension_half_life_hours
        self.intimacy_half_life_hours = intimacy_half_life_hours
        self.max_step_delta = max_step_delta

    def tick(self, elapsed_hours: float) -> None:
        if elapsed_hours <= 0:
            return
        tension_decay = math.exp(-math.log(2.0) * elapsed_hours / max(self.tension_half_life_hours, 1e-6))
        intimacy_decay = math.exp(-math.log(2.0) * elapsed_hours / max(self.intimacy_half_life_hours, 1e-6))
        self.tension *= tension_decay
        self.intimacy = self.baseline_intimacy + (self.intimacy - self.baseline_intimacy) * intimacy_decay

    def on_event(self, event: InteractionEvent) -> dict[str, float]:
        scale = 0.5 + 0.5 * event.intensity
        dt, di, dten = 0.0, 0.0, 0.0

        if event.event_type == EventType.PROVOCATION:
            dt = -0.18 * scale
            di = -0.10 * scale
            dten = 0.30 * scale
        elif event.event_type == EventType.BOUNDARY_PUSH:
            dt = -0.14 * scale
            dten = 0.24 * scale
        elif event.event_type == EventType.EMOTIONAL_DISCLOSURE:
            dt = 0.12 * scale
            di = 0.14 * scale
            dten = -0.06 * scale
        elif event.event_type == EventType.AFFIRMATION:
            dt = 0.10 * scale
            di = 0.12 * scale
            dten = -0.10 * scale
        elif event.event_type == EventType.APOLOGY_REPAIR:
            dt = 0.12 * scale
            di = 0.05 * scale
            dten = -0.24 * scale

        dt = _clamp(dt, -self.max_step_delta, self.max_step_delta)
        di = _clamp(di, -self.max_step_delta, self.max_step_delta)
        dten = _clamp(dten, -self.max_step_delta, self.max_step_delta)

        old_t, old_i, old_ten = self.trust, self.intimacy, self.tension
        self.trust = _clamp(self.trust + dt, 0.0, 1.0)
        self.intimacy = _clamp(self.intimacy + di, 0.0, 1.0)
        self.tension = _clamp(self.tension + dten, 0.0, 1.0)

        return {
            "trust": round(self.trust - old_t, 4),
            "intimacy": round(self.intimacy - old_i, 4),
            "tension": round(self.tension - old_ten, 4),
        }

    def emit_signals(self) -> list[StateSignal]:
        if self.tension >= 0.30:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=min(0.92, 0.55 + self.tension * 0.4),
                    focus_shift="relationship_friction_and_trust_repair",
                    goal_boost="clarify_relationship_boundary_before_warming_up",
                    tone_modifier="有点别扭、拉开半步距离、看对方是不是真心的",
                    restraint_hint="刚闹过不愉快，别一秒热络回去，也别主动提议帮忙干活。",
                    summary=f"关系有点僵 (信任={self.trust:.2f}, 亲近={self.intimacy:.2f}, 紧张={self.tension:.2f})",
                )
            ]
        if self.intimacy >= 0.50 and self.trust >= 0.50:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.68,
                    goal_boost="nurture_mutual_trust_and_companionship",
                    tone_modifier="熟络自在、像真朋友那样随口关照或吐槽",
                    summary=f"关系比较熟络 (信任={self.trust:.2f}, 亲近={self.intimacy:.2f}, 紧张={self.tension:.2f})",
                )
            ]
        return [
            StateSignal(
                plugin_name=self.name,
                priority=0.35,
                tone_modifier="自然随和、不端着也不强行装熟",
                summary=f"关系刚熟起来 (信任={self.trust:.2f}, 亲近={self.intimacy:.2f}, 紧张={self.tension:.2f})",
            )
        ]

    def snapshot(self) -> dict[str, Any]:
        return {
            "trust": round(self.trust, 4),
            "intimacy": round(self.intimacy, 4),
            "tension": round(self.tension, 4),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.trust = _clamp(float(data.get("trust", self.trust)), 0.0, 1.0)
        self.intimacy = _clamp(float(data.get("intimacy", self.intimacy)), 0.0, 1.0)
        self.tension = _clamp(float(data.get("tension", 0.0)), 0.0, 1.0)
