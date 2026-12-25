"""WorkBoundaryStatePlugin: domain plugin for professional digital twins (no romance/mood bloat)."""

from __future__ import annotations

import math
from typing import Any

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.state_bus import StateSignal


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class WorkBoundaryStatePlugin:
    """Tracks task focus, boundary pressure, and professional respect."""

    name = "work_boundary"

    def __init__(
        self,
        *,
        initial_focus: float = 0.75,
        initial_respect: float = 0.60,
        pressure_half_life_hours: float = 12.0,
        max_step_delta: float = 0.30,
    ) -> None:
        self.task_focus = initial_focus  # [0.0, 1.0]
        self.boundary_pressure = 0.0  # [0.0, 1.0]
        self.respect_score = initial_respect  # [0.0, 1.0]
        self.pressure_half_life_hours = pressure_half_life_hours
        self.max_step_delta = max_step_delta

    def tick(self, elapsed_hours: float) -> None:
        if elapsed_hours <= 0:
            return
        decay = math.exp(-math.log(2.0) * elapsed_hours / max(self.pressure_half_life_hours, 1e-6))
        self.boundary_pressure *= decay

    def on_event(self, event: InteractionEvent) -> dict[str, float]:
        scale = 0.5 + 0.5 * event.intensity
        df, dp, dr = 0.0, 0.0, 0.0

        if event.event_type == EventType.BOUNDARY_PUSH:
            dp = 0.35 * scale
            dr = -0.15 * scale
        elif event.event_type == EventType.PROVOCATION:
            dp = 0.25 * scale
            dr = -0.20 * scale
        elif event.event_type == EventType.TASK_REQUEST:
            df = 0.10 * scale
            dp = -0.05 * scale
        elif event.event_type == EventType.FACT_STATEMENT:
            df = 0.08 * scale
        elif event.event_type == EventType.APOLOGY_REPAIR:
            dp = -0.22 * scale
            dr = 0.12 * scale
        elif event.event_type == EventType.AFFIRMATION:
            dr = 0.08 * scale
        elif event.event_type == EventType.EMOTIONAL_DISCLOSURE:
            # A professional twin acknowledges briefly but keeps task boundaries clear
            df = -0.04 * scale

        df = _clamp(df, -self.max_step_delta, self.max_step_delta)
        dp = _clamp(dp, -self.max_step_delta, self.max_step_delta)
        dr = _clamp(dr, -self.max_step_delta, self.max_step_delta)

        old_f, old_p, old_r = self.task_focus, self.boundary_pressure, self.respect_score
        self.task_focus = _clamp(self.task_focus + df, 0.0, 1.0)
        self.boundary_pressure = _clamp(self.boundary_pressure + dp, 0.0, 1.0)
        self.respect_score = _clamp(self.respect_score + dr, 0.0, 1.0)

        return {
            "task_focus": round(self.task_focus - old_f, 4),
            "boundary_pressure": round(self.boundary_pressure - old_p, 4),
            "respect_score": round(self.respect_score - old_r, 4),
        }

    def emit_signals(self) -> list[StateSignal]:
        if self.boundary_pressure >= 0.30:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=min(0.95, 0.65 + self.boundary_pressure * 0.3),
                    focus_shift="scope_and_boundary_enforcement",
                    goal_boost="restate_clear_boundaries_and_redirect_to_facts",
                    tone_modifier="calm, crisp, impersonal, non-defensive",
                    restraint_hint="Decline boundary crossings directly in 1-2 sentences without emotional entanglement.",
                    summary=(
                        f"Boundary pressure elevated (pressure={self.boundary_pressure:.2f}, "
                        f"respect={self.respect_score:.2f})"
                    ),
                )
            ]
        return [
            StateSignal(
                plugin_name=self.name,
                priority=0.50,
                focus_shift="facts_constraints_and_next_actions",
                goal_boost="deliver_structured_actionable_judgment",
                tone_modifier="composed, analytical, concise",
                summary=(
                    f"Professional focus steady (focus={self.task_focus:.2f}, "
                    f"pressure={self.boundary_pressure:.2f}, respect={self.respect_score:.2f})"
                ),
            )
        ]

    def snapshot(self) -> dict[str, Any]:
        return {
            "task_focus": round(self.task_focus, 4),
            "boundary_pressure": round(self.boundary_pressure, 4),
            "respect_score": round(self.respect_score, 4),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.task_focus = _clamp(float(data.get("task_focus", self.task_focus)), 0.0, 1.0)
        self.boundary_pressure = _clamp(float(data.get("boundary_pressure", 0.0)), 0.0, 1.0)
        self.respect_score = _clamp(float(data.get("respect_score", self.respect_score)), 0.0, 1.0)
