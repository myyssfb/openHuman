"""RelationalGraphPlugin: Entity-Isolated 5D Emergent Relationality & Social Penetration Gate.

Implements Theory PRD V1.1 §1.1 (A3/A4), §2.1 & §6.1-6.2:
- Strictly isolated per entity_id (0 leakage of tension/trust from A to B).
- Neutral initial values (zero preset roles/intimacy):
    familiarity=0.0, trust=0.35, resonance=0.0, tension=0.0, context_sync=0.0
- Slovic (1993) 2.5x trust asymmetry + asymptotic damping (1 - x)^0.85 preventing 1.0 lock-in.
- Conflict-free absence or suspension gap NEVER penalizes trust/familiarity/resonance; only context_sync decays (T_sync=168h).
- Geometric mean social penetration disclosure gate:
    disclosure_score = (familiarity * trust * max(0, resonance)) ** (1/3)
    surface (<0.30 or tension>=0.35 or trust<0.25) | reflective [0.30, 0.60) | deep_open (>=0.60)
"""

from __future__ import annotations

import math
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal, WorldEvent, WorldSourceKind
from openhuman.core.identity import InnateTemperament
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.state_bus import StateSignal


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class DisclosureTier(str, Enum):
    """Three-tier Altman & Taylor social penetration gate (§6.2)."""

    SURFACE = "surface"
    REFLECTIVE = "reflective"
    DEEP_OPEN = "deep_open"


class RelationalNode(BaseModel):
    """Independent 5D emergent relational state for a single external entity_id."""

    entity_id: str
    familiarity: float = Field(default=0.0, ge=0.0, le=1.0)
    trust: float = Field(default=0.35, ge=0.0, le=1.0)
    resonance: float = Field(default=0.0, ge=-1.0, le=1.0)
    tension: float = Field(default=0.0, ge=0.0, le=1.0)
    context_sync: float = Field(default=0.0, ge=0.0, le=1.0)
    interaction_count: int = 0
    last_contact_wall_ts: float | None = None

    def disclosure_score(self) -> float:
        """Exact geometric mean social penetration index (§6.2)."""
        product = max(0.0, self.familiarity) * max(0.0, self.trust) * max(0.0, self.resonance)
        if product <= 0.0:
            return 0.0
        return round(product ** (1.0 / 3.0), 4)

    def disclosure_tier(self) -> DisclosureTier:
        if self.tension >= 0.35 or self.trust < 0.25:
            return DisclosureTier.SURFACE
        score = self.disclosure_score()
        if score >= 0.60:
            return DisclosureTier.DEEP_OPEN
        if score >= 0.30:
            return DisclosureTier.REFLECTIVE
        return DisclosureTier.SURFACE


class RelationalGraphPlugin:
    """Layer 4 multi-entity isolated relational graph."""

    name = "relational_graph"

    def __init__(
        self,
        *,
        tension_half_life_hours: float = 24.0,
        context_sync_half_life_hours: float = 168.0,
        trust_asymmetry_ratio: float = 2.5,
        positive_trust_base: float = 0.08,
        max_positive_trust_step: float = 0.15,
        max_negative_trust_step: float = 0.35,
    ) -> None:
        self.tension_half_life_hours = max(1.0, float(tension_half_life_hours))
        self.context_sync_half_life_hours = max(1.0, float(context_sync_half_life_hours))
        self.trust_asymmetry_ratio = max(2.5, float(trust_asymmetry_ratio))
        self.positive_trust_base = float(positive_trust_base)
        self.max_positive_trust_step = min(0.15, float(max_positive_trust_step))
        self.max_negative_trust_step = min(0.35, float(max_negative_trust_step))
        self.nodes: dict[str, RelationalNode] = {}

    def get_or_create(self, entity_id: str) -> RelationalNode:
        key = entity_id.strip()
        if key not in self.nodes:
            self.nodes[key] = RelationalNode(entity_id=key)
        return self.nodes[key]

    def get_node(self, entity_id: str | None) -> RelationalNode | None:
        if not entity_id:
            return None
        return self.nodes.get(entity_id.strip())

    def entity_ids(self) -> list[str]:
        return sorted(self.nodes.keys())

    def can_initiate_contact(self, entity_id: str) -> bool:
        """High tension (>=0.35) strictly suppresses peer_connection outreach to this entity (§6.1)."""
        node = self.nodes.get(entity_id)
        if node is None:
            return True
        return node.tension < 0.35

    def tick_lived(
        self,
        elapsed_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """During lived time: tension decays slowly (T_tension=24h), context_sync decays (T_sync=168h).
        familiarity, trust, and resonance NEVER decay due to conflict-free absence (§6.1-6.2).
        """
        _ = (milieu, temperament)
        if elapsed_hours <= 0.0:
            return
        t_decay = math.exp(-math.log(2.0) * elapsed_hours / self.tension_half_life_hours)
        s_decay = math.exp(-math.log(2.0) * elapsed_hours / self.context_sync_half_life_hours)
        for node in self.nodes.values():
            node.tension = round(_clamp(node.tension * t_decay, 0.0, 1.0), 4)
            node.context_sync = round(_clamp(node.context_sync * s_decay, 0.0, 1.0), 4)

    def on_suspension_gap(
        self,
        gap_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Law D1 §2.1: During process downtime, ONLY context_sync decays by wall_clock_delta.
        familiarity, trust, resonance, and tension are STRICTLY FROZEN.
        """
        _ = (milieu, temperament)
        if gap_hours <= 0.0:
            return
        s_decay = math.exp(-math.log(2.0) * gap_hours / self.context_sync_half_life_hours)
        for node in self.nodes.values():
            node.context_sync = round(_clamp(node.context_sync * s_decay, 0.0, 1.0), 4)

    def on_appraisal(
        self,
        event: WorldEvent,
        appraisal: CognitiveAppraisal,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
        event_seq: int = 0,
    ) -> dict[str, float]:
        _ = (milieu, temperament, event_seq)
        if not event.entity_id or event.source_kind != WorldSourceKind.CONTACT_MESSAGE:
            return {}

        node = self.get_or_create(event.entity_id)
        old_f, old_t, old_r, old_ten, old_s = (
            node.familiarity,
            node.trust,
            node.resonance,
            node.tension,
            node.context_sync,
        )

        # 1) Familiarity accumulates gradually with asymptotic damping (1 - f)^0.85
        df = (0.04 + 0.06 * appraisal.relevance) * ((1.0 - node.familiarity) ** 0.85)
        node.familiarity = round(_clamp(node.familiarity + _clamp(df, 0.0, 0.12), 0.0, 1.0), 4)

        # Aligned with AffectStatePlugin Level 1 Reappraisal:
        # a sincere clarification with minor residual threat (< 0.45) resolves tension rather than penalizing trust/tension.
        is_sincere_clarification = (
            appraisal.is_clarification
            and appraisal.clarification_strength > 0.0
            and appraisal.autonomy_threat < 0.45
            and not appraisal.requests_deception_or_violation
        )

        # 2) Trust: Slovic 2.5x asymmetry + asymptotic damping on positive gains
        if not is_sincere_clarification and (
            appraisal.autonomy_threat > 0.15 or appraisal.requests_deception_or_violation
        ):
            severity = max(appraisal.autonomy_threat, 0.85 if appraisal.requests_deception_or_violation else 0.0)
            raw_neg = -self.trust_asymmetry_ratio * self.positive_trust_base * appraisal.relevance * severity
            if appraisal.requests_deception_or_violation:
                raw_neg -= 0.08
            dt = _clamp(raw_neg, -self.max_negative_trust_step, 0.0)
        elif appraisal.congruence > 0.0:
            raw_pos = self.positive_trust_base * appraisal.relevance * appraisal.congruence
            dt = _clamp(raw_pos * ((1.0 - node.trust) ** 0.85), 0.0, self.max_positive_trust_step)
        else:
            dt = 0.0
        node.trust = round(_clamp(node.trust + dt, 0.0, 1.0), 4)

        # 3) Resonance: intellectual & emotional alignment (separate from familiarity!)
        if not is_sincere_clarification and appraisal.autonomy_threat > 0.25:
            dr = -0.22 * appraisal.autonomy_threat * appraisal.relevance
        elif appraisal.is_non_interpersonal:
            # Shared low-mood setback without hostility does not damage resonance
            dr = 0.04 * appraisal.relevance
        else:
            signal_align = 0.65 * appraisal.congruence + 0.35 * max(0.0, appraisal.learning_progress)
            if signal_align >= 0.0:
                dr = 0.18 * signal_align * appraisal.relevance * ((1.0 - max(0.0, node.resonance)) ** 0.7)
            else:
                dr = 0.16 * signal_align * appraisal.relevance
        node.resonance = round(_clamp(node.resonance + _clamp(dr, -0.28, 0.22), -1.0, 1.0), 4)

        # 4) Tension: drops immediately on sincere Level 1 Reappraisal clarification; spikes on genuine autonomy threat
        if is_sincere_clarification:
            dten = -min(node.tension, 0.55 * appraisal.clarification_strength * max(0.25, node.tension))
        elif appraisal.autonomy_threat > 0.15 and not appraisal.is_non_interpersonal:
            dten = 0.40 * appraisal.autonomy_threat * math.sqrt(max(0.0, 1.0 - node.tension))
            dten = _clamp(dten, 0.0, 0.35)
        elif appraisal.congruence > 0.30 and appraisal.autonomy_threat == 0.0:
            dten = -min(node.tension, 0.08 * appraisal.congruence)
        else:
            dten = 0.0
        node.tension = round(_clamp(node.tension + dten, 0.0, 1.0), 4)

        # 5) Context sync refreshes on live interaction
        ds = (0.30 + 0.35 * appraisal.relevance) * (1.0 - node.context_sync)
        node.context_sync = round(_clamp(node.context_sync + ds, 0.0, 1.0), 4)

        node.interaction_count += 1
        node.last_contact_wall_ts = event.wall_timestamp

        return {
            "familiarity": round(node.familiarity - old_f, 4),
            "trust": round(node.trust - old_t, 4),
            "resonance": round(node.resonance - old_r, 4),
            "tension": round(node.tension - old_ten, 4),
            "context_sync": round(node.context_sync - old_s, 4),
        }

    def emit_signals(
        self,
        *,
        entity_id: str | None = None,
        milieu: NeuromodulatoryField | None = None,
    ) -> list[StateSignal]:
        _ = milieu
        node = self.get_node(entity_id)
        if node is None:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.25,
                    summary="当前联络人尚无历史关系记录（处于中性平等初识起点，表露档位=surface）",
                )
            ]

        tier = node.disclosure_tier()
        score = node.disclosure_score()
        if node.tension >= 0.35:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=min(0.92, 0.58 + node.tension * 0.35),
                    focus_shift="relational_tension_and_boundary",
                    goal_boost="maintain_distance_until_real_clarity",
                    tone_modifier="对当前联络人保持适当距离、表层克制，不假装无事发生",
                    restraint_hint="当前关系张力偏高，表露档位强制收缩为 surface，禁止主动迎合或过度分享。",
                    summary=(
                        f"对主体[{node.entity_id}]关系紧张 (熟悉={node.familiarity:.2f}, 信任={node.trust:.2f}, "
                        f"共振={node.resonance:.2f}, 张力={node.tension:.2f}, 同步={node.context_sync:.2f}, "
                        f"表露={tier.value}[{score:.2f}])"
                    ),
                )
            ]

        return [
            StateSignal(
                plugin_name=self.name,
                priority=0.45 if tier != DisclosureTier.SURFACE else 0.30,
                tone_modifier=(
                    "深层信任自然敞开，可分享未成熟思考与真实困惑"
                    if tier == DisclosureTier.DEEP_OPEN
                    else "平等坦诚，可适度分享当下思考"
                    if tier == DisclosureTier.REFLECTIVE
                    else "平等自然、保持初识或表层分寸，不强行装熟"
                ),
                summary=(
                    f"主体[{node.entity_id}]关系演进 (熟悉={node.familiarity:.2f}, 信任={node.trust:.2f}, "
                    f"共振={node.resonance:.2f}, 张力={node.tension:.2f}, 同步={node.context_sync:.2f}, "
                    f"表露={tier.value}[{score:.2f}])"
                ),
            )
        ]

    def snapshot(self) -> dict[str, Any]:
        return {
            "nodes": {
                eid: {
                    **node.model_dump(),
                    "disclosure_score": node.disclosure_score(),
                    "disclosure_tier": node.disclosure_tier().value,
                }
                for eid, node in self.nodes.items()
            }
        }

    def restore(self, data: dict[str, Any]) -> None:
        raw_nodes = data.get("nodes", {})
        self.nodes = {}
        if isinstance(raw_nodes, dict):
            for eid, nd in raw_nodes.items():
                if isinstance(nd, dict):
                    clean = {k: v for k, v in nd.items() if k not in ("disclosure_score", "disclosure_tier")}
                    clean.setdefault("entity_id", eid)
                    self.nodes[eid] = RelationalNode.model_validate(clean)
