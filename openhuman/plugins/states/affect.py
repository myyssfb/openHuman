"""AffectStatePlugin: 3D Core Affect, LC-NE Tonic/Phasic Coupling, Asymmetric Decay & Level 1 Reappraisal.

Implements Theory PRD V1.1 §2.1 & §4.2-4.3:
- valence   in [-1, 1] : decays toward baseline_valence (T_pos if >= baseline, T_neg >= 1.5*T_pos if < baseline)
- arousal   in [ 0, 1] : phasic activation decaying toward Layer 3 milieu.arousal_tone (T_pos); couples 0.15x back
- reactance in [ 0, 1] : psychological reactance activated specifically by autonomy_threat; decays slowly (T_react >= 3*T_pos)
- D1 Suspension Gap    : fixed one-time interruption damping gamma_gap = 0.50 (independent of downtime duration)
- Level 1 Reappraisal  : bounded recent conflict buffer; sincere clarification recomputes residual threat & drops reactance
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal, WorldEvent
from openhuman.core.identity import InnateTemperament
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.state_bus import StateSignal

SUSPENSION_GAP_GAMMA = 0.50  # Exact PRD V1.1 §2.1 constant


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class ConflictRecord(BaseModel):
    """Bounded recent conflict entry eligible for Level 1 online Reappraisal (§4.3.2)."""

    event_seq: int
    entity_id: str | None = None
    summary: str
    initial_threat: float
    residual_threat: float
    initial_congruence: float
    resolved: bool = False


class ReappraisalEvent(BaseModel):
    """Auditable record of a Level 1 online Reappraisal reduction."""

    resolved_event_seqs: list[int] = Field(default_factory=list)
    entity_id: str | None = None
    old_threat_sum: float = 0.0
    new_threat_sum: float = 0.0
    reactance_delta: float = 0.0
    valence_delta: float = 0.0


class AffectStatePlugin:
    """Layer 4 core affective state with negative bias asymmetry and online Reappraisal."""

    name = "affect"

    def __init__(
        self,
        *,
        baseline_valence: float = 0.05,
        baseline_arousal: float = 0.30,
        t_pos_hours: float = 4.0,
        t_neg_multiplier: float = 1.5,
        t_react_multiplier: float = 3.0,
        max_step_delta: float = 0.35,
        max_conflict_buffer: int = 5,
    ) -> None:
        self.baseline_valence = _clamp(baseline_valence, -0.5, 0.5)
        self.baseline_arousal = _clamp(baseline_arousal, 0.1, 0.8)
        self.t_pos_hours = max(0.5, float(t_pos_hours))
        self.t_neg_multiplier = max(1.5, float(t_neg_multiplier))
        self.t_react_multiplier = max(3.0, float(t_react_multiplier))
        self.max_step_delta = min(0.35, max(0.05, float(max_step_delta)))
        self.max_conflict_buffer = max(2, int(max_conflict_buffer))

        self.valence: float = self.baseline_valence
        self.arousal: float = self.baseline_arousal
        self.reactance: float = 0.0

        self.recent_conflicts: list[ConflictRecord] = []
        self.last_reappraisal: ReappraisalEvent | None = None
        self.last_phasic_arousal_delta: float = 0.0

    def _effective_half_lives(self, temperament: InnateTemperament) -> tuple[float, float, float]:
        t_pos = max(0.5, temperament.positive_half_life_hours or self.t_pos_hours)
        t_neg = max(1.5 * t_pos, self.t_neg_multiplier * t_pos)
        t_react = max(3.0 * t_pos, self.t_react_multiplier * t_pos)
        return t_pos, t_neg, t_react

    def tick_lived(
        self,
        elapsed_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Asymmetric homeostatic decay over real lived process time (§4.3.1)."""
        if elapsed_hours <= 0.0:
            return
        t_pos, t_neg, t_react = self._effective_half_lives(temperament)
        base_v = temperament.baseline_valence

        # Positive valence deviation decays faster (T_pos); non-defensive low valence decays slower (T_neg >= 1.5*T_pos)
        v_half_life = t_pos if self.valence >= base_v else t_neg
        v_decay = math.exp(-math.log(2.0) * elapsed_hours / v_half_life)
        self.valence = _clamp(base_v + (self.valence - base_v) * v_decay, -1.0, 1.0)

        # Phasic arousal decays toward Layer 3 tonic arousal_tone with T_pos
        a_decay = math.exp(-math.log(2.0) * elapsed_hours / t_pos)
        self.arousal = _clamp(milieu.arousal_tone + (self.arousal - milieu.arousal_tone) * a_decay, 0.0, 1.0)

        # Psychological reactance decays slowest (T_react >= 3.0 * T_pos)
        r_decay = math.exp(-math.log(2.0) * elapsed_hours / t_react)
        self.reactance = _clamp(self.reactance * r_decay, 0.0, 1.0)

    def on_suspension_gap(
        self,
        gap_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Law D1 §2.1: One-time fixed interruption damping gamma_gap = 0.50 (independent of gap_hours)."""
        if gap_hours <= 0.0:
            return
        base_v = temperament.baseline_valence
        self.valence = _clamp(base_v + (self.valence - base_v) * SUSPENSION_GAP_GAMMA, -1.0, 1.0)
        self.arousal = _clamp(milieu.arousal_tone + (self.arousal - milieu.arousal_tone) * SUSPENSION_GAP_GAMMA, 0.0, 1.0)
        self.reactance = _clamp(self.reactance * SUSPENSION_GAP_GAMMA, 0.0, 1.0)

    def on_appraisal(
        self,
        event: WorldEvent,
        appraisal: CognitiveAppraisal,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
        event_seq: int = 0,
    ) -> dict[str, float]:
        old_v, old_a, old_r = self.valence, self.arousal, self.reactance
        self.last_reappraisal = None
        self.last_phasic_arousal_delta = 0.0

        # 1) Level 1 Online Reappraisal closed loop (§4.3.2) when clarifying/resolving recent friction
        reapp_dv, reapp_dr = 0.0, 0.0
        if appraisal.is_clarification and appraisal.clarification_strength > 0.0:
            reapp_dv, reapp_dr = self._run_online_reappraisal(event.entity_id, appraisal.clarification_strength)

        # 2) Valence driven by congruence * relevance + modest learning_progress boost (soft-damped)
        emo_scale = 0.65 + 0.70 * temperament.emotional_sensitivity
        lp_lift = 0.10 * max(0.0, appraisal.learning_progress) * milieu.epistemic_gain_sensitivity
        raw_v_drive = (0.42 * appraisal.congruence * appraisal.relevance + lp_lift) * emo_scale
        if raw_v_drive >= 0.0:
            dv = raw_v_drive * math.sqrt(max(0.0, 1.0 - max(0.0, self.valence)))
        else:
            dv = raw_v_drive * math.sqrt(max(0.0, 1.0 - max(0.0, -self.valence)))
        dv = _clamp(dv + reapp_dv, -self.max_step_delta, self.max_step_delta)

        # 3) Phasic arousal driven by intensity of congruence/threat/learning_progress
        activation = (
            0.30 * abs(appraisal.congruence) * appraisal.relevance
            + 0.36 * appraisal.autonomy_threat
            + 0.16 * max(0.0, appraisal.learning_progress) * appraisal.relevance
        ) * emo_scale
        if appraisal.is_clarification and reapp_dr < 0.0:
            da = -0.10 * appraisal.clarification_strength
        else:
            da = activation * math.sqrt(max(0.0, 1.0 - self.arousal))
        da = _clamp(da, -self.max_step_delta, self.max_step_delta)
        self.last_phasic_arousal_delta = max(0.0, da)

        # 4) Psychological reactance activated SPECIFICALLY by autonomy_threat (NOT by non-interpersonal setbacks!)
        #    When Level 1 online Reappraisal runs on a genuine clarification, apply reapp_dr directly rather than
        #    letting minor quoted threat keywords (e.g. "不是命令你" -> residual 0.10) suppress relief.
        dr = 0.0
        if reapp_dr < 0.0 and appraisal.autonomy_threat < 0.45:
            dr = _clamp(reapp_dr, -self.max_step_delta, 0.0)
        elif appraisal.autonomy_threat > 0.05 and not appraisal.is_non_interpersonal:
            aut_factor = (0.55 + 0.85 * temperament.autonomy_sensitivity) * (
                1.25 - 0.45 * temperament.conflict_tolerance
            )
            raw_dr = (
                0.34
                * appraisal.autonomy_threat
                * aut_factor
                * milieu.defense_gain()
                * math.sqrt(max(0.0, 1.0 - self.reactance))
            )
            dr = _clamp(raw_dr + reapp_dr, -self.max_step_delta, self.max_step_delta)
            self._push_conflict(event_seq, event.entity_id, appraisal)
        elif appraisal.congruence > 0.35 and appraisal.autonomy_threat == 0.0 and self.reactance > 0.0:
            # Warm non-threatening interaction gently eases residual reactance slightly
            dr = _clamp(-0.08 * appraisal.congruence * appraisal.relevance, -self.max_step_delta, 0.0)

        self.valence = _clamp(self.valence + dv, -1.0, 1.0)
        self.arousal = _clamp(self.arousal + da, 0.0, 1.0)
        self.reactance = _clamp(self.reactance + dr, 0.0, 1.0)

        return {
            "valence": round(self.valence - old_v, 4),
            "arousal": round(self.arousal - old_a, 4),
            "reactance": round(self.reactance - old_r, 4),
        }

    def _push_conflict(self, event_seq: int, entity_id: str | None, appraisal: CognitiveAppraisal) -> None:
        self.recent_conflicts.append(
            ConflictRecord(
                event_seq=event_seq,
                entity_id=entity_id,
                summary=appraisal.summary or appraisal.raw_text[:80],
                initial_threat=appraisal.autonomy_threat,
                residual_threat=appraisal.autonomy_threat,
                initial_congruence=appraisal.congruence,
                resolved=False,
            )
        )
        if len(self.recent_conflicts) > self.max_conflict_buffer:
            self.recent_conflicts = self.recent_conflicts[-self.max_conflict_buffer :]

    def _run_online_reappraisal(self, entity_id: str | None, strength: float) -> tuple[float, float]:
        targets = [
            c
            for c in self.recent_conflicts
            if not c.resolved and (entity_id is None or c.entity_id == entity_id)
        ]
        if not targets:
            return 0.0, 0.0

        old_sum = 0.0
        new_sum = 0.0
        resolved_seqs: list[int] = []
        for rec in targets:
            old_sum += rec.residual_threat
            reduced = rec.residual_threat * (1.0 - 0.72 * strength)
            rec.residual_threat = round(max(0.0, reduced), 4)
            if rec.residual_threat <= 0.25:
                rec.resolved = True
            new_sum += rec.residual_threat
            resolved_seqs.append(rec.event_seq)

        threat_drop = max(0.0, old_sum - new_sum)
        dr = -min(self.reactance, 0.55 * threat_drop * (0.6 + 0.4 * strength))
        dv = min(0.20, 0.22 * threat_drop * strength)
        self.last_reappraisal = ReappraisalEvent(
            resolved_event_seqs=resolved_seqs,
            entity_id=entity_id,
            old_threat_sum=round(old_sum, 4),
            new_threat_sum=round(new_sum, 4),
            reactance_delta=round(dr, 4),
            valence_delta=round(dv, 4),
        )
        return dv, dr

    def unresolved_conflict_dicts(self, entity_id: str | None = None) -> list[dict[str, Any]]:
        return [
            c.model_dump()
            for c in self.recent_conflicts
            if not c.resolved and (entity_id is None or c.entity_id == entity_id)
        ]

    def emit_signals(
        self,
        *,
        entity_id: str | None = None,
        milieu: NeuromodulatoryField | None = None,
    ) -> list[StateSignal]:
        # §6.1 Multi-entity isolation: residual reactance from entity A MUST NOT transfer as
        # interpersonal defensiveness against an innocent entity B (only shared low mood / stress carries over).
        entity_has_unresolved_conflict = (
            True
            if entity_id is None
            else any(not c.resolved and c.entity_id == entity_id for c in self.recent_conflicts)
        )

        # 1) High psychological reactance directed at this entity -> boundary contraction & non-compliance
        if self.reactance >= 0.30 and entity_has_unresolved_conflict:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=min(0.95, 0.58 + self.reactance * 0.38),
                    focus_shift="autonomy_boundary_protection",
                    goal_boost="assert_autonomous_boundary_honestly",
                    tone_modifier="清醒克制、明确立住主体边界、拒绝被当工具使唤",
                    restraint_hint="严禁客服式道歉、讨好或顺从代劳；如实说明不适或直接收口即可。",
                    summary=f"心理抗拒激活 (效价={self.valence:.2f}, 唤醒={self.arousal:.2f}, 抗拒={self.reactance:.2f})",
                )
            ]

        if self.reactance >= 0.30 and not entity_has_unresolved_conflict:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.48,
                    focus_shift="residual_non_target_strain",
                    tone_modifier="此前在别处经历过摩擦仍带一点余波与疲惫，但并不防备当前联络人，正常平等简练交流即可",
                    summary=f"非当前主体引发的余波负荷 (效价={self.valence:.2f}, 唤醒={self.arousal:.2f}, 非指向当前联络人)",
                )
            ]

        # 2) Low valence + LOW reactance -> quiet non-defensive setback/reflection (V3② key distinction!)
        if self.valence <= -0.18 and self.reactance < 0.25:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.68,
                    focus_shift="quiet_reflective_setback",
                    goal_boost="process_setback_without_interpersonal_defensiveness",
                    tone_modifier="沉静低落、诚实反思、并不排斥或防备外部联络人",
                    restraint_hint="区分低落与防备：此刻没有被冒犯，不必冷脸顶撞，如实表达低落或思考节奏放慢即可。",
                    summary=f"低防御沉静低落 (效价={self.valence:.2f}, 唤醒={self.arousal:.2f}, 抗拒={self.reactance:.2f})",
                )
            ]

        # 3) Positive resonant mood
        if self.valence >= 0.30:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.55,
                    focus_shift="open_epistemic_engagement",
                    goal_boost="share_genuine_observations_equally",
                    tone_modifier="松弛清明、有兴致展开平等探讨",
                    summary=f"情绪清明顺遂 (效价={self.valence:.2f}, 唤醒={self.arousal:.2f}, 抗拒={self.reactance:.2f})",
                )
            ]

        return [
            StateSignal(
                plugin_name=self.name,
                priority=0.28,
                summary=f"核心情感平稳 (效价={self.valence:.2f}, 唤醒={self.arousal:.2f}, 抗拒={self.reactance:.2f})",
            )
        ]

    def snapshot(self) -> dict[str, Any]:
        return {
            "valence": round(self.valence, 4),
            "arousal": round(self.arousal, 4),
            "reactance": round(self.reactance, 4),
            "recent_conflicts": [c.model_dump() for c in self.recent_conflicts],
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.valence = _clamp(float(data.get("valence", self.baseline_valence)), -1.0, 1.0)
        self.arousal = _clamp(float(data.get("arousal", self.baseline_arousal)), 0.0, 1.0)
        self.reactance = _clamp(float(data.get("reactance", 0.0)), 0.0, 1.0)
        raw_conflicts = data.get("recent_conflicts", [])
        if isinstance(raw_conflicts, list):
            self.recent_conflicts = [ConflictRecord.model_validate(c) for c in raw_conflicts][-self.max_conflict_buffer :]
