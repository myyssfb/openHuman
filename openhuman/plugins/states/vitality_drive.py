"""VitalityDrivePlugin: endogenous energy, social connection urge, and curiosity for autonomous pulse()."""

from __future__ import annotations

import math
from typing import Any

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.state_bus import DriveImpulse, StateSignal


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class VitalityDrivePlugin:
    """Tracks endogenous drives that accumulate during idle time and discharge on interaction/action."""

    name = "vitality_drive"

    def __init__(
        self,
        *,
        initial_energy: float = 0.75,
        initial_social_urge: float = 0.20,
        initial_curiosity: float = 0.30,
        social_growth_per_hour: float = 0.08,
        curiosity_growth_per_hour: float = 0.06,
        energy_recovery_per_hour: float = 0.05,
        max_step_delta: float = 0.35,
        energy_floor_after_event: float = 0.30,
    ) -> None:
        self.energy = initial_energy          # [0.0, 1.0]
        self.social_urge = initial_social_urge # [0.0, 1.0]
        self.curiosity = initial_curiosity     # [0.0, 1.0]
        self.social_growth_per_hour = social_growth_per_hour
        self.curiosity_growth_per_hour = curiosity_growth_per_hour
        self.energy_recovery_per_hour = energy_recovery_per_hour
        self.max_step_delta = max_step_delta
        # Rapid back-to-back messages can otherwise drain energy to zero forever
        # (recovery is per real idle hour), locking the persona into the <= 0.25
        # low-energy signal ("too tired to talk"). Keep a post-event drain floor
        # above 0.25 by default so ordinary chat stays responsive, while never
        # recharging an already-low energy state (e.g. after autonomous initiate
        # or a restored low-energy snapshot).
        self.energy_floor_after_event = _clamp(float(energy_floor_after_event), 0.0, 1.0)
        self.idle_hours: float = 0.0

    def tick(self, elapsed_hours: float) -> None:
        if elapsed_hours <= 0:
            return
        self.idle_hours += elapsed_hours
        # Asymptotic saturation toward 1.0 so drives build naturally without overflowing
        self.energy = _clamp(self.energy + (1.0 - self.energy) * (1.0 - math.exp(-self.energy_recovery_per_hour * elapsed_hours)), 0.0, 1.0)
        self.social_urge = _clamp(
            self.social_urge + (1.0 - self.social_urge) * (1.0 - math.exp(-self.social_growth_per_hour * elapsed_hours)),
            0.0,
            1.0,
        )
        self.curiosity = _clamp(
            self.curiosity + (1.0 - self.curiosity) * (1.0 - math.exp(-self.curiosity_growth_per_hour * elapsed_hours)),
            0.0,
            1.0,
        )

    def on_event(self, event: InteractionEvent) -> dict[str, float]:
        self.idle_hours = 0.0
        old_e, old_s, old_c = self.energy, self.social_urge, self.curiosity
        de, ds, dc = -0.04, -0.18, -0.06

        if event.event_type in (EventType.PROVOCATION, EventType.BOUNDARY_PUSH):
            de = -0.14
            ds = -0.25
        elif event.event_type == EventType.AFFIRMATION:
            de = 0.04
            ds = -0.12
        elif event.event_type == EventType.TASK_REQUEST:
            de = -0.07
            dc = 0.08

        self.energy = _clamp(self.energy + _clamp(de, -self.max_step_delta, self.max_step_delta), 0.0, 1.0)
        self.social_urge = _clamp(self.social_urge + _clamp(ds, -self.max_step_delta, self.max_step_delta), 0.0, 1.0)
        self.curiosity = _clamp(self.curiosity + _clamp(dc, -self.max_step_delta, self.max_step_delta), 0.0, 1.0)
        if de < 0:
            # Cap downward drain at the floor, without recharging an already-low energy state.
            self.energy = max(self.energy, min(old_e, self.energy_floor_after_event))
        return {
            "energy": round(self.energy - old_e, 4),
            "social_urge": round(self.social_urge - old_s, 4),
            "curiosity": round(self.curiosity - old_c, 4),
        }

    def emit_signals(self) -> list[StateSignal]:
        if self.energy <= 0.25:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.72,
                    tone_modifier="精力偏低、有点困或懒得长篇展开",
                    restraint_hint="精力不足时回答更简短，不必硬撑热情。",
                    summary=f"精力偏低 (精力={self.energy:.2f}, 连接欲={self.social_urge:.2f}, 好奇={self.curiosity:.2f})",
                )
            ]
        return [
            StateSignal(
                plugin_name=self.name,
                priority=0.28,
                summary=f"活力正常 (精力={self.energy:.2f}, 连接欲={self.social_urge:.2f}, 好奇={self.curiosity:.2f})",
            )
        ]

    def emit_drives(self) -> list[DriveImpulse]:
        impulses: list[DriveImpulse] = []
        if self.energy <= 0.25:
            impulses.append(
                DriveImpulse(
                    plugin_name=self.name,
                    drive_type="rest_reflect",
                    urgency=round(min(0.95, 0.70 + (0.25 - self.energy)), 4),
                    action_hint="reflect",
                    reason=f"精力偏低（{self.energy:.2f}），适合安静休整并整理近期记忆",
                )
            )
            return impulses

        if self.social_urge >= 0.45:
            impulses.append(
                DriveImpulse(
                    plugin_name=self.name,
                    drive_type="social_connection",
                    urgency=round(self.social_urge * (0.5 + 0.5 * self.energy), 4),
                    action_hint="initiate",
                    reason=f"已经安静了 {self.idle_hours:.1f} 小时，心里泛起想找人搭句话或分享近况的冲动",
                    topic_hint="最近聊过的事或近况",
                )
            )

        if self.curiosity >= 0.50:
            impulses.append(
                DriveImpulse(
                    plugin_name=self.name,
                    drive_type="curiosity_explore",
                    urgency=round(self.curiosity * (0.5 + 0.5 * self.energy), 4),
                    action_hint="initiate",
                    reason="好奇心累积到一定程度，想主动琢磨一个念头或翻看感兴趣的话题",
                    topic_hint="感兴趣的新鲜事或未想透的问题",
                )
            )
        return impulses

    def on_autonomous_action(self, action_type: str, drive: DriveImpulse | None = None) -> None:
        if action_type == "reflect":
            self.energy = _clamp(self.energy + 0.35, 0.0, 1.0)
        elif action_type == "initiate":
            self.energy = _clamp(self.energy - 0.12, 0.0, 1.0)
            if drive and drive.drive_type == "social_connection":
                self.social_urge = _clamp(self.social_urge - 0.60, 0.0, 1.0)
                self.curiosity = _clamp(self.curiosity - 0.35, 0.0, 1.0)
            elif drive and drive.drive_type == "curiosity_explore":
                self.curiosity = _clamp(self.curiosity - 0.60, 0.0, 1.0)
                self.social_urge = _clamp(self.social_urge - 0.35, 0.0, 1.0)
            else:
                self.social_urge = _clamp(self.social_urge - 0.45, 0.0, 1.0)
                self.curiosity = _clamp(self.curiosity - 0.45, 0.0, 1.0)
            self.idle_hours = 0.0

    def snapshot(self) -> dict[str, Any]:
        return {
            "energy": round(self.energy, 4),
            "social_urge": round(self.social_urge, 4),
            "curiosity": round(self.curiosity, 4),
            "idle_hours": round(self.idle_hours, 4),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.energy = _clamp(float(data.get("energy", self.energy)), 0.0, 1.0)
        self.social_urge = _clamp(float(data.get("social_urge", self.social_urge)), 0.0, 1.0)
        self.curiosity = _clamp(float(data.get("curiosity", self.curiosity)), 0.0, 1.0)
        self.idle_hours = max(0.0, float(data.get("idle_hours", 0.0)))
