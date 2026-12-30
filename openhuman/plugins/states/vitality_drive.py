"""EndogenousDrivePlugin (Phase 1 foundation): reads Layer 3 milieu to emit rest/curiosity/contact drives."""

from __future__ import annotations

import math
from typing import Any

from openhuman.core.events import CognitiveAppraisal, WorldEvent
from openhuman.core.identity import InnateTemperament
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.state_bus import DriveImpulse, StateSignal


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class VitalityDrivePlugin:
    """Layer 4 endogenous drive tracker cooperating with Layer 3 NeuromodulatoryField (single source of energy)."""

    name = "vitality_drive"

    def __init__(
        self,
        *,
        initial_curiosity: float = 0.25,
        initial_peer_urge: float = 0.15,
        curiosity_growth_per_hour: float = 0.05,
        peer_growth_per_hour: float = 0.04,
    ) -> None:
        self.curiosity_drive = _clamp(initial_curiosity, 0.0, 1.0)
        self.peer_urge = _clamp(initial_peer_urge, 0.0, 1.0)
        self.curiosity_growth_per_hour = curiosity_growth_per_hour
        self.peer_growth_per_hour = peer_growth_per_hour
        self.lived_idle_hours: float = 0.0
        self.recent_positive_lp: float = 0.0

    def tick_lived(
        self,
        elapsed_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        if elapsed_hours <= 0.0:
            return
        self.lived_idle_hours += elapsed_hours
        # Modulated by temperament & epistemic sensitivity (NOT a blind linear timer)
        c_rate = self.curiosity_growth_per_hour * (0.6 + 0.8 * temperament.curiosity_bias) * (
            0.5 + 0.5 * milieu.epistemic_gain_sensitivity
        )
        p_rate = self.peer_growth_per_hour * (0.4 + 0.9 * temperament.social_openness)

        self.curiosity_drive = _clamp(
            self.curiosity_drive + (1.0 - self.curiosity_drive) * (1.0 - math.exp(-c_rate * elapsed_hours)),
            0.0,
            1.0,
        )
        self.peer_urge = _clamp(
            self.peer_urge + (1.0 - self.peer_urge) * (1.0 - math.exp(-p_rate * elapsed_hours)),
            0.0,
            1.0,
        )

    def on_suspension_gap(
        self,
        gap_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Law D1: Process downtime is dreamless suspension; idle drives do NOT grow while powered off."""
        _ = (gap_hours, milieu, temperament)
        return None

    def on_appraisal(
        self,
        event: WorldEvent,
        appraisal: CognitiveAppraisal,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
        event_seq: int = 0,
    ) -> dict[str, float]:
        _ = (event, milieu, temperament, event_seq)
        old_c, old_p = self.curiosity_drive, self.peer_urge
        self.lived_idle_hours = 0.0

        # Real contact satisfies peer urge; hostility suppresses it sharply
        if appraisal.autonomy_threat > 0.25:
            self.peer_urge = _clamp(self.peer_urge - 0.28, 0.0, 1.0)
        elif not appraisal.is_non_interpersonal:
            self.peer_urge = _clamp(self.peer_urge - 0.18, 0.0, 1.0)

        # Learning progress reinforces genuine curiosity; negative LP (noise) dampens it
        if appraisal.learning_progress > 0.15:
            self.curiosity_drive = _clamp(self.curiosity_drive + 0.12 * appraisal.learning_progress, 0.0, 1.0)
            self.recent_positive_lp = round(appraisal.learning_progress, 4)
        elif appraisal.learning_progress < -0.15:
            self.curiosity_drive = _clamp(self.curiosity_drive + 0.20 * appraisal.learning_progress, 0.0, 1.0)
            self.recent_positive_lp = 0.0

        return {
            "curiosity_drive": round(self.curiosity_drive - old_c, 4),
            "peer_urge": round(self.peer_urge - old_p, 4),
        }

    def emit_signals(
        self,
        *,
        entity_id: str | None = None,
        milieu: NeuromodulatoryField | None = None,
    ) -> list[StateSignal]:
        _ = entity_id
        energy = milieu.cognitive_energy if milieu else 0.75
        mem_p = milieu.memory_pressure if milieu else 0.0
        if energy <= 0.28 or mem_p >= 0.78:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.72,
                    tone_modifier="认知代谢精力偏低或记忆压迫偏高，表达简洁、不硬撑展开",
                    restraint_hint="如实表达当前认知负荷偏高或精力有限，简短回应即可。",
                    summary=f"认知代谢需休整 (精力={energy:.2f}, 记忆压迫={mem_p:.2f}, 好奇={self.curiosity_drive:.2f})",
                )
            ]
        return [
            StateSignal(
                plugin_name=self.name,
                priority=0.25,
                summary=f"内驱平稳 (精力={energy:.2f}, 好奇={self.curiosity_drive:.2f}, 连接冲动={self.peer_urge:.2f})",
            )
        ]

    def emit_drives(
        self,
        *,
        milieu: NeuromodulatoryField | None = None,
        active_entities: list[str] | None = None,
    ) -> list[DriveImpulse]:
        energy = milieu.cognitive_energy if milieu else 0.75
        mem_p = milieu.memory_pressure if milieu else 0.0
        impulses: list[DriveImpulse] = []

        if energy <= 0.28 or mem_p >= 0.78:
            urgency = round(_clamp(max(0.75 + (0.28 - energy), mem_p), 0.0, 0.96), 4)
            impulses.append(
                DriveImpulse(
                    plugin_name=self.name,
                    drive_type="allostasis_rest",
                    urgency=urgency,
                    action_hint="consolidate",
                    reason=f"认知精力 ({energy:.2f}) 偏低或工作空间压迫 ({mem_p:.2f}) 较高，进入休整与记忆巩固",
                )
            )
            return impulses

        if self.curiosity_drive >= 0.50:
            impulses.append(
                DriveImpulse(
                    plugin_name=self.name,
                    drive_type="epistemic_curiosity",
                    urgency=round(self.curiosity_drive * (0.5 + 0.5 * energy), 4),
                    action_hint="explore",
                    reason="在真实经历与学习进度积累下产生探索/梳理念头",
                    topic_hint="未想透的数字世界观察或问题",
                )
            )

        if self.peer_urge >= 0.50 and active_entities:
            impulses.append(
                DriveImpulse(
                    plugin_name=self.name,
                    drive_type="peer_connection",
                    urgency=round(self.peer_urge * (0.5 + 0.5 * energy), 4),
                    action_hint="contact",
                    reason=f"经过 {self.lived_idle_hours:.1f} 小时存活静置，产生对等分享近况或想法的冲动",
                    topic_hint="真实数字经历或未完议题",
                    target_entity_id=active_entities[0],
                )
            )
        return impulses

    def on_autonomous_action(self, action_type: str, drive: DriveImpulse | None = None) -> None:
        if action_type == "consolidate":
            return
        if action_type in ("explore", "contact", "create", "continue_loop"):
            if drive and drive.drive_type == "peer_connection":
                self.peer_urge = _clamp(self.peer_urge - 0.55, 0.0, 1.0)
                self.curiosity_drive = _clamp(self.curiosity_drive - 0.25, 0.0, 1.0)
            else:
                self.curiosity_drive = _clamp(self.curiosity_drive - 0.55, 0.0, 1.0)
                self.peer_urge = _clamp(self.peer_urge - 0.25, 0.0, 1.0)
            self.lived_idle_hours = 0.0

    def snapshot(self) -> dict[str, Any]:
        return {
            "curiosity_drive": round(self.curiosity_drive, 4),
            "peer_urge": round(self.peer_urge, 4),
            "lived_idle_hours": round(self.lived_idle_hours, 4),
            "recent_positive_lp": round(self.recent_positive_lp, 4),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.curiosity_drive = _clamp(float(data.get("curiosity_drive", self.curiosity_drive)), 0.0, 1.0)
        self.peer_urge = _clamp(float(data.get("peer_urge", self.peer_urge)), 0.0, 1.0)
        self.lived_idle_hours = max(0.0, float(data.get("lived_idle_hours", 0.0)))
        self.recent_positive_lp = float(data.get("recent_positive_lp", 0.0))
