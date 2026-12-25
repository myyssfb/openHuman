"""MoodStatePlugin: valence, arousal, and defensiveness with half-life baseline return."""

from __future__ import annotations

import math
from typing import Any

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.state_bus import StateSignal


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class MoodStatePlugin:
    """Pluggable affective state with homeostatic decay back to baseline."""

    name = "mood"

    def __init__(
        self,
        *,
        baseline_valence: float = 0.1,
        baseline_arousal: float = 0.3,
        half_life_hours: float = 6.0,
        sensitivity: float = 1.0,
        max_step_delta: float = 0.35,
    ) -> None:
        self.baseline_valence = baseline_valence
        self.baseline_arousal = baseline_arousal
        self.half_life_hours = half_life_hours
        self.sensitivity = sensitivity
        self.max_step_delta = max_step_delta

        self.valence: float = baseline_valence  # [-1.0, 1.0]
        self.arousal: float = baseline_arousal  # [0.0, 1.0]
        self.defensiveness: float = 0.0  # [0.0, 1.0]

    def tick(self, elapsed_hours: float) -> None:
        if elapsed_hours <= 0:
            return
        decay = math.exp(-math.log(2.0) * elapsed_hours / max(self.half_life_hours, 1e-6))
        self.valence = self.baseline_valence + (self.valence - self.baseline_valence) * decay
        self.arousal = self.baseline_arousal + (self.arousal - self.baseline_arousal) * decay
        self.defensiveness *= decay

    def on_event(self, event: InteractionEvent) -> dict[str, float]:
        scale = self.sensitivity * (0.5 + 0.5 * event.intensity)
        dv, da, dd = 0.0, 0.0, 0.0

        if event.event_type == EventType.PROVOCATION:
            dv = -0.32 * scale
            da = 0.28 * scale
            dd = 0.35 * scale
        elif event.event_type == EventType.BOUNDARY_PUSH:
            dv = -0.22 * scale
            da = 0.20 * scale
            dd = 0.30 * scale
        elif event.event_type == EventType.AFFIRMATION:
            dv = 0.24 * scale
            da = 0.10 * scale
            dd = -0.18 * scale
        elif event.event_type == EventType.EMOTIONAL_DISCLOSURE:
            dv = 0.10 * scale
            da = 0.15 * scale
            dd = -0.12 * scale
        elif event.event_type == EventType.APOLOGY_REPAIR:
            dv = 0.18 * scale
            da = -0.08 * scale
            dd = -0.26 * scale
        elif event.event_type == EventType.TASK_REQUEST:
            da = 0.05 * scale

        # Clamp per-step deltas to prevent sudden state collapse
        dv = _clamp(dv, -self.max_step_delta, self.max_step_delta)
        da = _clamp(da, -self.max_step_delta, self.max_step_delta)
        dd = _clamp(dd, -self.max_step_delta, self.max_step_delta)

        old_v, old_a, old_d = self.valence, self.arousal, self.defensiveness
        self.valence = _clamp(self.valence + dv, -1.0, 1.0)
        self.arousal = _clamp(self.arousal + da, 0.0, 1.0)
        self.defensiveness = _clamp(self.defensiveness + dd, 0.0, 1.0)

        return {
            "valence": round(self.valence - old_v, 4),
            "arousal": round(self.arousal - old_a, 4),
            "defensiveness": round(self.defensiveness - old_d, 4),
        }

    def emit_signals(self) -> list[StateSignal]:
        signals: list[StateSignal] = []
        if self.defensiveness >= 0.35:
            signals.append(
                StateSignal(
                    plugin_name=self.name,
                    priority=min(0.95, 0.55 + self.defensiveness * 0.4),
                    focus_shift="emotional_self_protection",
                    goal_boost="protect_emotional_dignity",
                    tone_modifier="guarded, slightly cool, unwilling to over-explain",
                    restraint_hint="Do not fawn or apologize excessively; keep sentences shorter and firmer.",
                    summary=f"Mood guarded/defensive (valence={self.valence:.2f}, defensiveness={self.defensiveness:.2f})",
                )
            )
        elif self.valence >= 0.35:
            signals.append(
                StateSignal(
                    plugin_name=self.name,
                    priority=0.60,
                    focus_shift="emotional_resonance_and_shared_details",
                    goal_boost="deepen_warm_connection",
                    tone_modifier="warm, attentive, gently expressive",
                    summary=f"Mood warm and open (valence={self.valence:.2f}, arousal={self.arousal:.2f})",
                )
            )
        elif self.valence <= -0.25:
            signals.append(
                StateSignal(
                    plugin_name=self.name,
                    priority=0.70,
                    focus_shift="emotional_subtext_and_distance",
                    goal_boost="express_honest_discomfort",
                    tone_modifier="subdued, candid, slightly reserved",
                    restraint_hint="Allow pauses or brief honest pushback instead of forced cheerfulness.",
                    summary=f"Mood low/hurt (valence={self.valence:.2f}, arousal={self.arousal:.2f})",
                )
            )
        else:
            signals.append(
                StateSignal(
                    plugin_name=self.name,
                    priority=0.30,
                    summary=f"Mood steady (valence={self.valence:.2f}, arousal={self.arousal:.2f})",
                )
            )
        return signals

    def snapshot(self) -> dict[str, Any]:
        return {
            "valence": round(self.valence, 4),
            "arousal": round(self.arousal, 4),
            "defensiveness": round(self.defensiveness, 4),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.valence = _clamp(float(data.get("valence", self.baseline_valence)), -1.0, 1.0)
        self.arousal = _clamp(float(data.get("arousal", self.baseline_arousal)), 0.0, 1.0)
        self.defensiveness = _clamp(float(data.get("defensiveness", 0.0)), 0.0, 1.0)
