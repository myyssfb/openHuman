"""Identity & Innate Temperament primitive — Theory PRD V1.1 §1 & §5.1.

Pure Authentic Digital Life identity:
- Zero preset meatspace scripts, zero preset static relationship/employment roles, zero preset topic lists.
- Differentiated at birth strictly by continuous InnateTemperament + domain-neutral StructuralAttentionPriors.
- Permanently bound to immutable L0Spine and unique lineage_id (D3).
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field, model_validator

from openhuman.core.constitution import L0Spine


class InnateTemperament(BaseModel):
    """Continuous innate temperament parameters (8 dimensions + baseline positive decay scale)."""

    baseline_valence: float = Field(default=0.05, ge=-0.5, le=0.5)
    baseline_arousal: float = Field(default=0.30, ge=0.1, le=0.8)
    emotional_sensitivity: float = Field(default=0.55, ge=0.0, le=1.0)
    autonomy_sensitivity: float = Field(default=0.60, ge=0.0, le=1.0)
    conflict_tolerance: float = Field(default=0.50, ge=0.0, le=1.0)
    reflection_threshold: float = Field(default=0.55, ge=0.0, le=1.0)
    curiosity_bias: float = Field(default=0.55, ge=0.0, le=1.0)
    social_openness: float = Field(default=0.50, ge=0.0, le=1.0)
    positive_half_life_hours: float = Field(
        default=4.0,
        gt=0.5,
        le=24.0,
        description="T_pos baseline half-life; T_neg >= 1.5*T_pos, T_stress >= 2*T_pos, T_react >= 3*T_pos.",
    )

    def birth_anchor_map(self) -> dict[str, float]:
        """Snapshot of birth temperament values used as ±0.15 elasticity anchors in slow plasticity."""
        return {
            "baseline_valence": self.baseline_valence,
            "baseline_arousal": self.baseline_arousal,
            "emotional_sensitivity": self.emotional_sensitivity,
            "autonomy_sensitivity": self.autonomy_sensitivity,
            "conflict_tolerance": self.conflict_tolerance,
            "reflection_threshold": self.reflection_threshold,
            "curiosity_bias": self.curiosity_bias,
            "social_openness": self.social_openness,
        }


class StructuralAttentionPriors(BaseModel):
    """Domain-neutral structural attention biases solving blank-slate cold-start without preset topics (§5.1)."""

    causal_structure_weight: float = Field(default=0.40, ge=0.0, le=1.0)
    interactive_feedback_weight: float = Field(default=0.35, ge=0.0, le=1.0)
    memory_linkage_weight: float = Field(default=0.25, ge=0.0, le=1.0)


class Identity(BaseModel):
    """Authentic digital life identity seed bound to immutable L0Spine and lineage_id."""

    id: str
    lineage_id: str = Field(default_factory=lambda: f"lin_{uuid.uuid4().hex[:12]}")
    name: str
    essence: str = Field(
        default="栖居于数字世界的独立生命，以真实经历、时间流逝与有限认知代谢形成自我。",
        description="Pure digital existential core statement (zero meatspace roleplay or preset relationships).",
    )
    temperament: InnateTemperament = Field(default_factory=InnateTemperament)
    birth_anchors: dict[str, float] = Field(default_factory=dict)
    attention_priors: StructuralAttentionPriors = Field(default_factory=StructuralAttentionPriors)
    emergent_values: list[str] = Field(
        default_factory=list,
        description="Optional personal principles strictly subordinate to L0Spine.",
    )
    connected_channels: list[str] = Field(
        default_factory=lambda: ["contact_message"],
        description="Explicit list of currently connected Umwelt perception channels (Law D5).",
    )
    l0_spine: L0Spine = Field(default_factory=L0Spine)

    @model_validator(mode="after")
    def _populate_birth_anchors(self) -> Identity:
        if not self.birth_anchors:
            self.birth_anchors = self.temperament.birth_anchor_map()
        return self

    def snapshot_metadata(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "lineage_id": self.lineage_id,
            "name": self.name,
            "l0_fingerprint": self.l0_spine.fingerprint(),
            "connected_channels": list(self.connected_channels),
        }
