"""Layer 3 Global Interstitial Fluid / Neuromodulatory Field — Theory PRD V1.1 §2 & §4.2-4.3.

Shared low-frequency milieu modulating Layer 2 gating, Layer 4 thresholds/defense, and Layer 5 depth:
- cognitive_energy            in [0, 1]  (ATP / cognitive body budget)
- arousal_tone                in [0, 1]  (LC-NE Tonic baseline for Layer 4 phasic arousal)
- epistemic_gain_sensitivity  in [0, 1]  (Learning Progress reward sensitivity)
- stress_load                 in [0, 1]  (Allostatic cortisol-like cognitive stress)
- memory_pressure             in [0, 1]  (Deterministic working-space saturation indicator)
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal
from openhuman.core.identity import InnateTemperament


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class NeuromodulatoryField(BaseModel):
    """Layer 3 globally diffused neuromodulatory milieu."""

    cognitive_energy: float = Field(default=0.80, ge=0.0, le=1.0)
    arousal_tone: float = Field(default=0.30, ge=0.0, le=1.0)
    epistemic_gain_sensitivity: float = Field(default=0.55, ge=0.0, le=1.0)
    stress_load: float = Field(default=0.0, ge=0.0, le=1.0)
    memory_pressure: float = Field(default=0.0, ge=0.0, le=1.0)

    # Configuration constants aligned with Theory PRD V1.1 §2 & §4.3
    c_work: int = Field(default=24, ge=4)
    c_hist: int = Field(default=16, ge=4)
    tonic_coupling_weight: float = Field(default=0.15, ge=0.0, le=0.5)
    energy_floor_per_turn: float = Field(default=0.22, ge=0.0, le=0.5)
    max_step_delta: float = Field(default=0.35, gt=0.0, le=0.5)

    @classmethod
    def from_temperament(cls, temperament: InnateTemperament) -> NeuromodulatoryField:
        return cls(
            cognitive_energy=0.80,
            arousal_tone=temperament.baseline_arousal,
            epistemic_gain_sensitivity=temperament.curiosity_bias,
            stress_load=0.0,
            memory_pressure=0.0,
        )

    def update_memory_pressure(
        self,
        unconsolidated_episodic_count: int,
        active_history_len: int,
    ) -> float:
        """Deterministic Phase 1 memory_pressure formula (PRD V1.1 §2):
        memory_pressure = clamp(0.65 * (N_ep / C_work) + 0.35 * (L_hist / C_hist), 0, 1).
        """
        raw = 0.65 * (max(0, unconsolidated_episodic_count) / self.c_work) + 0.35 * (
            max(0, active_history_len) / self.c_hist
        )
        self.memory_pressure = round(_clamp(raw, 0.0, 1.0), 4)
        return self.memory_pressure

    def tick_lived(self, elapsed_hours: float, temperament: InnateTemperament) -> None:
        """Advance milieu strictly over lived process hours (T_stress >= 2 * T_pos)."""
        if elapsed_hours <= 0.0:
            return
        t_stress = max(2.0 * temperament.positive_half_life_hours, 8.0)
        stress_decay = math.exp(-math.log(2.0) * elapsed_hours / max(t_stress, 1e-6))

        self.stress_load = _clamp(self.stress_load * stress_decay, 0.0, 1.0)
        self.arousal_tone = _clamp(
            temperament.baseline_arousal + (self.arousal_tone - temperament.baseline_arousal) * stress_decay,
            0.0,
            1.0,
        )
        # Lived idle time gradually replenishes cognitive energy & drifts epistemic sensitivity to curiosity_bias
        self.cognitive_energy = _clamp(
            self.cognitive_energy + (1.0 - self.cognitive_energy) * (1.0 - math.exp(-0.08 * elapsed_hours)),
            0.0,
            1.0,
        )
        ep_decay = math.exp(-math.log(2.0) * elapsed_hours / 12.0)
        self.epistemic_gain_sensitivity = _clamp(
            temperament.curiosity_bias + (self.epistemic_gain_sensitivity - temperament.curiosity_bias) * ep_decay,
            0.0,
            1.0,
        )

    def on_suspension_gap(self, gap_hours: float) -> None:
        """Law D1 §2.1: During process downtime, all metabolic milieu fields are STRICTLY FROZEN (0 change)."""
        _ = gap_hours
        return None

    def apply_appraisal(
        self,
        appraisal: CognitiveAppraisal,
        *,
        phasic_arousal_delta: float,
        temperament: InnateTemperament,
    ) -> dict[str, float]:
        """Update global milieu from 4D appraisal + LC-NE phasic-to-tonic coupling (0.15x)."""
        old = self.snapshot()

        # 1) Tonic arousal slowly tracks sustained phasic arousal surges (0.15x coupling, soft saturation)
        if phasic_arousal_delta > 0.0:
            d_tone = (
                self.tonic_coupling_weight
                * phasic_arousal_delta
                * math.sqrt(max(0.0, 1.0 - self.arousal_tone))
            )
            self.arousal_tone = _clamp(self.arousal_tone + _clamp(d_tone, 0.0, self.max_step_delta), 0.0, 1.0)

        # 2) Stress load rises on autonomy threat or painful incongruence; softens on clarification
        threat_load = appraisal.autonomy_threat * (0.65 + 0.55 * temperament.autonomy_sensitivity)
        neg_load = max(0.0, -appraisal.congruence) * appraisal.relevance * 0.25
        raw_stress_up = (0.28 * threat_load + neg_load) * math.sqrt(max(0.0, 1.0 - self.stress_load))
        raw_stress_down = 0.16 * appraisal.clarification_strength if appraisal.is_clarification else 0.0
        d_stress = _clamp(raw_stress_up - raw_stress_down, -self.max_step_delta, self.max_step_delta)
        self.stress_load = _clamp(self.stress_load + d_stress, 0.0, 1.0)

        # 3) Cognitive energy spends authentic processing load (heavier under threat/stress)
        base_cost = 0.025 + 0.03 * appraisal.relevance + 0.06 * appraisal.autonomy_threat + 0.02 * self.stress_load
        positive_lift = 0.025 * max(0.0, appraisal.learning_progress) * max(0.0, appraisal.congruence)
        d_energy = _clamp(positive_lift - base_cost, -self.max_step_delta, self.max_step_delta)
        old_energy = self.cognitive_energy
        self.cognitive_energy = _clamp(self.cognitive_energy + d_energy, 0.0, 1.0)
        if d_energy < 0.0:
            self.cognitive_energy = max(self.cognitive_energy, min(old_energy, self.energy_floor_per_turn))

        # 4) Epistemic reward sensitivity responds to real learning progress (Oudeyer LP)
        if appraisal.learning_progress > 0.05:
            d_ep = 0.08 * appraisal.learning_progress * math.sqrt(max(0.0, 1.0 - self.epistemic_gain_sensitivity))
        elif appraisal.learning_progress < -0.10:
            d_ep = 0.07 * appraisal.learning_progress
        else:
            d_ep = 0.0
        self.epistemic_gain_sensitivity = _clamp(
            self.epistemic_gain_sensitivity + _clamp(d_ep, -self.max_step_delta, self.max_step_delta),
            0.0,
            1.0,
        )

        new = self.snapshot()
        return {k: round(new[k] - old[k], 4) for k in new}

    def apply_consolidation_recovery(self) -> dict[str, float]:
        """Offline sleep consolidation replenishes cognitive energy and eases stress/memory pressure."""
        old = self.snapshot()
        self.cognitive_energy = _clamp(self.cognitive_energy + 0.35 * (1.0 - self.cognitive_energy) + 0.15, 0.0, 1.0)
        self.stress_load = _clamp(self.stress_load * 0.55, 0.0, 1.0)
        self.memory_pressure = _clamp(self.memory_pressure * 0.40, 0.0, 1.0)
        new = self.snapshot()
        return {k: round(new[k] - old[k], 4) for k in new}

    # --- Global lubrication helpers consumed by Layers 2, 4, 5 ---

    def energy_gate(self) -> float:
        """Exact PRD V1.2.1 §3.2.3 energy modulation factor for outward drives: 0.40 + 0.60 * energy."""
        return round(0.40 + 0.60 * self.cognitive_energy, 4)

    def dynamic_action_threshold(self, base_threshold: float = 0.55) -> float:
        """Lower cognitive_energy or higher stress_load raises action threshold (stronger silence bias; §3.2.3)."""
        energy_penalty = max(0.0, 0.55 - self.cognitive_energy) * 0.30
        stress_penalty = self.stress_load * 0.22
        return _clamp(base_threshold + energy_penalty + stress_penalty, 0.45, 0.90)

    def defense_gain(self) -> float:
        """High stress or low energy slightly sharpens autonomy threat sensitivity."""
        return round(1.0 + 0.25 * self.stress_load + max(0.0, 0.35 - self.cognitive_energy) * 0.25, 4)

    def snapshot(self) -> dict[str, float]:
        return {
            "cognitive_energy": round(self.cognitive_energy, 4),
            "arousal_tone": round(self.arousal_tone, 4),
            "epistemic_gain_sensitivity": round(self.epistemic_gain_sensitivity, 4),
            "stress_load": round(self.stress_load, 4),
            "memory_pressure": round(self.memory_pressure, 4),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.cognitive_energy = _clamp(float(data.get("cognitive_energy", self.cognitive_energy)), 0.0, 1.0)
        self.arousal_tone = _clamp(float(data.get("arousal_tone", self.arousal_tone)), 0.0, 1.0)
        self.epistemic_gain_sensitivity = _clamp(
            float(data.get("epistemic_gain_sensitivity", self.epistemic_gain_sensitivity)),
            0.0,
            1.0,
        )
        self.stress_load = _clamp(float(data.get("stress_load", self.stress_load)), 0.0, 1.0)
        self.memory_pressure = _clamp(float(data.get("memory_pressure", self.memory_pressure)), 0.0, 1.0)
