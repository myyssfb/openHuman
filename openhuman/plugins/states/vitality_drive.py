"""EndogenousDrivePlugin (Core V0.3 · Theory PRD V1.2.1 §3.2.3): Full 5D Drives, Cooldowns & Hard Suppression.

Implements exact V1.2.1 §3.2.3 normalized 5-drive competition:
1. allostasis_rest     -> CONSOLIDATE   (energy <= 0.35 or memory_pressure >= 0.65 or stress_load >= 0.70)
2. epistemic_curiosity -> EXPLORE       (requires uncooled explorable patch; modulated by ep_sens, scent, curiosity_drift, explore_cool)
3. open_loop_tension   -> CONTINUE_LOOP (requires uncooled active commitment; Zeigarnik decay + inertia_bonus)
4. creative_expression -> CREATE        (requires unexpressed_material >= 0.35; material-dominant, modulated by create_cool)
5. peer_connection     -> CONTACT       (per entity_id; hard-suppressed if tension >= 0.35 or unanswered >= 2 or quota exhausted)

All helper variables (unexpressed_material, shareable_salience, explore_cool, create_cool,
lived_idle_explore_hours, lived_idle_contact_hours) strictly freeze during Law D1 suspension gaps.
"""

from __future__ import annotations

import math
from typing import Any

from openhuman.core.events import CognitiveAppraisal, WorldEvent, WorldSourceKind
from openhuman.core.foraging import CommitmentQueue, PatchTracker
from openhuman.core.identity import InnateTemperament
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.state_bus import DriveImpulse, StateSignal
from openhuman.plugins.states.relational_graph import RelationalNode


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class VitalityDrivePlugin:
    """Layer 4 five-dimensional endogenous drive engine aligned with Theory PRD V1.2.1 §3.2.3."""

    name = "vitality_drive"

    SHAREABLE_HALF_LIFE_HOURS = 12.0
    COOLDOWN_HALF_LIFE_HOURS = 2.0
    ACTION_COOLDOWN_RESET = 0.80
    CREATE_MATERIAL_MIN = 0.35
    CREATE_MATERIAL_DROP = 0.60
    UNANSWERED_CONTACT_CAP = 2

    def __init__(
        self,
        *,
        unexpressed_material: float = 0.0,
        shareable_salience: float = 0.0,
        explore_cool: float = 0.0,
        create_cool: float = 0.0,
        # Accepted gracefully for backward compatibility with V0.2 instance JSON configs
        initial_curiosity: float | None = None,
        initial_peer_urge: float | None = None,
        curiosity_growth_per_hour: float | None = None,
        peer_growth_per_hour: float | None = None,
    ) -> None:
        _ = (initial_curiosity, initial_peer_urge, curiosity_growth_per_hour, peer_growth_per_hour)
        self.unexpressed_material: float = _clamp(unexpressed_material, 0.0, 1.0)
        self.shareable_salience: float = _clamp(shareable_salience, 0.0, 1.0)
        self.shareable_topic: str = ""
        self.last_shareable_summary: str = ""
        self.explore_cool: float = _clamp(explore_cool, 0.0, 1.0)
        self.create_cool: float = _clamp(create_cool, 0.0, 1.0)
        self.lived_idle_explore_hours: float = 0.0
        self.lived_idle_contact_hours: float = 0.0
        self.recent_positive_lp: float = 0.0
        self.last_suppressed_contacts: dict[str, str] = {}

    @property
    def curiosity_drift(self) -> float:
        """Exact §3.2.3 asymptotic idle curiosity drift over lived hours (frozen on D1 gap)."""
        return round(_clamp(1.0 - math.exp(-0.06 * self.lived_idle_explore_hours), 0.0, 1.0), 4)

    @property
    def gentle_drift(self) -> float:
        """Exact §3.2.3 asymptotic gentle reconnect drift over lived hours (frozen on D1 gap)."""
        return round(_clamp(1.0 - math.exp(-0.05 * self.lived_idle_contact_hours), 0.0, 1.0), 4)

    def tick_lived(
        self,
        elapsed_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Advance lived idle drift & exponential cooldown/shareable decay over lived process hours."""
        _ = (milieu, temperament)
        if elapsed_hours <= 0.0:
            return
        self.lived_idle_explore_hours += elapsed_hours
        self.lived_idle_contact_hours += elapsed_hours

        cool_decay = math.exp(-math.log(2.0) * elapsed_hours / self.COOLDOWN_HALF_LIFE_HOURS)
        self.explore_cool = round(_clamp(self.explore_cool * cool_decay, 0.0, 1.0), 4)
        self.create_cool = round(_clamp(self.create_cool * cool_decay, 0.0, 1.0), 4)

        share_decay = math.exp(-math.log(2.0) * elapsed_hours / self.SHAREABLE_HALF_LIFE_HOURS)
        self.shareable_salience = round(_clamp(self.shareable_salience * share_decay, 0.0, 1.0), 4)
        if self.shareable_salience < 0.05:
            self.shareable_topic = ""
            self.last_shareable_summary = ""

    def on_suspension_gap(
        self,
        gap_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Law D1 & V1.2.1 §3.2.3: ALL helper drive states, cooldowns & drifts STRICTLY FREEZE during downtime."""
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
        _ = (milieu, temperament, event_seq)
        old_mat = self.unexpressed_material
        old_share = self.shareable_salience
        meta = event.metadata or {}

        # Contact resets contact idle clock; hostile pressure softens urge to share
        if event.source_kind == WorldSourceKind.CONTACT_MESSAGE:
            self.lived_idle_contact_hours = 0.0
            if appraisal.autonomy_threat > 0.25:
                self.shareable_salience = round(_clamp(self.shareable_salience * 0.65, 0.0, 1.0), 4)

        # Positive learning progress accumulates genuine unexpressed creative material (§3.2.3),
        # except for CREATE/CONTACT's own ACTION_OUTCOME delivery echo.
        if appraisal.learning_progress > 0.05 and meta.get("intent") not in ("create", "contact"):
            gain = 0.30 * appraisal.learning_progress * appraisal.relevance
            self.unexpressed_material = round(_clamp(self.unexpressed_material + gain, 0.0, 1.0), 4)
            self.recent_positive_lp = round(appraisal.learning_progress, 4)
        elif appraisal.learning_progress < -0.15:
            self.recent_positive_lp = 0.0

        # Non-social exploration / creation discovery raises shareable_salience (§3.2.3);
        # never re-inflate shareable_salience from CONTACT's own delivery echo.
        is_non_social_discovery = (
            event.source_kind in (WorldSourceKind.DIGITAL_OBSERVATION, WorldSourceKind.ACTION_OUTCOME)
            or appraisal.is_non_interpersonal
        ) and meta.get("intent") != "contact"
        if is_non_social_discovery:
            if event.source_kind == WorldSourceKind.DIGITAL_OBSERVATION or meta.get("intent") in (
                "explore",
                "continue_loop",
            ):
                self.lived_idle_explore_hours = 0.0
            if meta.get("outcome_status") != "failure" and (
                appraisal.learning_progress >= 0.30 or appraisal.salience >= 0.60
            ):
                candidate = round(_clamp(0.85 * appraisal.salience, 0.0, 1.0), 4)
                if candidate >= self.shareable_salience:
                    self.shareable_salience = candidate
                    self.shareable_topic = (
                        str(meta.get("patch_label", "")).strip()
                        or (appraisal.topics[0] if appraisal.topics else (appraisal.summary[:40] or "数字世界新观察"))
                    )
                    self.last_shareable_summary = appraisal.summary[:120]

        return {
            "unexpressed_material": round(self.unexpressed_material - old_mat, 4),
            "shareable_salience": round(self.shareable_salience - old_share, 4),
        }

    def emit_signals(
        self,
        *,
        entity_id: str | None = None,
        milieu: NeuromodulatoryField | None = None,
    ) -> list[StateSignal]:
        _ = entity_id
        energy = milieu.cognitive_energy if milieu else 0.80
        mem_p = milieu.memory_pressure if milieu else 0.0
        stress = milieu.stress_load if milieu else 0.0
        if energy <= 0.35 or mem_p >= 0.65 or stress >= 0.70:
            return [
                StateSignal(
                    plugin_name=self.name,
                    priority=0.72,
                    tone_modifier="认知代谢精力偏低、记忆压迫或压力偏高，表达简洁、不硬撑展开",
                    restraint_hint="如实表达当前认知负荷偏高或精力有限，简短回应即可。",
                    summary=(
                        f"认知代谢需休整 (精力={energy:.2f}, 记忆压迫={mem_p:.2f}, 压力={stress:.2f}, "
                        f"待表达素材={self.unexpressed_material:.2f})"
                    ),
                )
            ]
        return [
            StateSignal(
                plugin_name=self.name,
                priority=0.25,
                summary=(
                    f"内驱平稳 (精力={energy:.2f}, 待表达素材={self.unexpressed_material:.2f}, "
                    f"分享显著度={self.shareable_salience:.2f}, 探索冷却={self.explore_cool:.2f}, 创作冷却={self.create_cool:.2f})"
                ),
            )
        ]

    def emit_drives(
        self,
        *,
        milieu: NeuromodulatoryField | None = None,
        active_entities: list[str] | None = None,
        drive_context: dict[str, Any] | None = None,
    ) -> list[DriveImpulse]:
        """Compute all 5 V1.2.1 §3.2.3 drives deterministically (no early return -> enables AmbivalenceState)."""
        ctx = drive_context or {}
        energy = milieu.cognitive_energy if milieu else 0.80
        mem_p = milieu.memory_pressure if milieu else 0.0
        stress = milieu.stress_load if milieu else 0.0
        ep_sens = milieu.epistemic_gain_sensitivity if milieu else 0.55
        energy_gate = milieu.energy_gate() if milieu else (0.40 + 0.60 * energy)

        temperament: InnateTemperament | None = ctx.get("temperament")
        curiosity_bias = temperament.curiosity_bias if temperament else 0.55
        social_openness = temperament.social_openness if temperament else 0.50
        current_lived_hour = float(ctx.get("current_lived_hour", 0.0))
        valence = float(ctx.get("valence", 0.0))
        patch_tracker: PatchTracker | None = ctx.get("patch_tracker")
        commitment_queue: CommitmentQueue | None = ctx.get("commitment_queue")
        relational_nodes: dict[str, RelationalNode] = ctx.get("relational_nodes", {})
        unanswered_contacts: dict[str, int] = ctx.get("unanswered_contacts", {})
        contact_quota_available = bool(ctx.get("contact_quota_available", True))

        impulses: list[DriveImpulse] = []
        self.last_suppressed_contacts = {}

        # 1) allostasis_rest -> CONSOLIDATE
        if energy <= 0.35 or mem_p >= 0.65 or stress >= 0.70:
            u_rest = _clamp(max(1.0 - energy, 0.85 * mem_p, 0.75 * stress), 0.0, 1.0)
            if u_rest > 0.0:
                impulses.append(
                    DriveImpulse(
                        plugin_name=self.name,
                        drive_type="allostasis_rest",
                        urgency=round(u_rest, 4),
                        action_hint="consolidate",
                        reason=(
                            f"认知代谢需休整与整理 (energy={energy:.2f}, "
                            f"memory_pressure={mem_p:.2f}, stress={stress:.2f})"
                        ),
                    )
                )

        # 2) epistemic_curiosity -> EXPLORE (strictly 0.0 if no uncooled explorable patches exist!)
        best_patch = patch_tracker.best_explorable_patch(current_lived_hour) if patch_tracker else None
        if best_patch is not None:
            raw_exp = 0.40 * ep_sens + 0.35 * best_patch.scent + 0.25 * self.curiosity_drift
            u_explore = _clamp(raw_exp * energy_gate * (1.0 - self.explore_cool), 0.0, 1.0)
            if u_explore > 0.0:
                impulses.append(
                    DriveImpulse(
                        plugin_name=self.name,
                        drive_type="epistemic_curiosity",
                        urgency=round(u_explore, 4),
                        action_hint="explore",
                        reason=(
                            f"信息斑块[{best_patch.patch_id}]具备有效信息气味 ({best_patch.scent:.2f})，"
                            f"驱动自主探索"
                        ),
                        topic_hint=best_patch.label or best_patch.patch_id,
                        patch_id=best_patch.patch_id,
                    )
                )

        # 3) open_loop_tension -> CONTINUE_LOOP (strictly 0.0 if no uncooled active commitment)
        best_cmt = (
            commitment_queue.best_continuable(patch_tracker, current_lived_hour)
            if commitment_queue
            else None
        )
        if best_cmt is not None:
            dt_untouched = max(0.0, current_lived_hour - best_cmt.last_touched_lived_hour)
            u_loop = _clamp(
                (0.35 + 0.25 * (1.0 - math.exp(-0.15 * dt_untouched)) + best_cmt.inertia_bonus) * energy_gate,
                0.0,
                1.0,
            )
            if u_loop > 0.0:
                impulses.append(
                    DriveImpulse(
                        plugin_name=self.name,
                        drive_type="open_loop_tension",
                        urgency=round(u_loop, 4),
                        action_hint="continue_loop",
                        reason=(
                            f"未闭合承诺[{best_cmt.topic}]持续牵挂 "
                            f"(已投入 {best_cmt.invested_steps} 步, 惯性={best_cmt.inertia_bonus:.2f})"
                        ),
                        topic_hint=best_cmt.topic,
                        patch_id=best_cmt.patch_id,
                        commitment_id=best_cmt.id,
                    )
                )

        # 4) creative_expression -> CREATE (strictly 0.0 if unexpressed_material < 0.35)
        if self.unexpressed_material >= self.CREATE_MATERIAL_MIN:
            raw_create = 0.60 * self.unexpressed_material + 0.25 * curiosity_bias + 0.15 * max(0.0, valence)
            u_create = _clamp(raw_create * energy_gate * (1.0 - self.create_cool), 0.0, 1.0)
            if u_create > 0.0:
                impulses.append(
                    DriveImpulse(
                        plugin_name=self.name,
                        drive_type="creative_expression",
                        urgency=round(u_create, 4),
                        action_hint="create",
                        reason=(
                            f"真实探索已沉淀待表达素材 ({self.unexpressed_material:.2f})，"
                            "产生自主记录与创作冲动"
                        ),
                        topic_hint=self.shareable_topic or "阶段性数字思考笔记",
                    )
                )

        # 5) peer_connection -> CONTACT (independent per entity_id with 3 hard suppression gates)
        entities = list(active_entities or [])
        best_contact_u = 0.0
        best_contact_eid: str | None = None
        for eid in entities:
            node = relational_nodes.get(eid)
            tension = node.tension if node is not None else 0.0
            trust = node.trust if node is not None else 0.35
            resonance = node.resonance if node is not None else 0.0
            unanswered = unanswered_contacts.get(eid, 0)

            if tension >= 0.35:
                self.last_suppressed_contacts[eid] = f"tension={tension:.2f}>=0.35"
                continue
            if unanswered >= self.UNANSWERED_CONTACT_CAP:
                self.last_suppressed_contacts[eid] = f"unanswered_contacts={unanswered}>=2"
                continue
            if not contact_quota_available:
                self.last_suppressed_contacts[eid] = "daily_contact_quota_exhausted"
                continue

            res_factor = _clamp(resonance + 0.45, 0.15, 1.0)
            raw_contact = (
                0.80 * self.shareable_salience * res_factor
                + 0.30 * self.gentle_drift * social_openness * trust
            )
            u_contact = _clamp(raw_contact * energy_gate, 0.0, 1.0)
            if u_contact > best_contact_u:
                best_contact_u = u_contact
                best_contact_eid = eid

        if best_contact_eid is not None and best_contact_u > 0.0:
            impulses.append(
                DriveImpulse(
                    plugin_name=self.name,
                    drive_type="peer_connection",
                    urgency=round(best_contact_u, 4),
                    action_hint="contact",
                    reason=(
                        f"存在真实可分享发现 (salience={self.shareable_salience:.2f}) "
                        f"且与主体[{best_contact_eid}]无张力阻断"
                    ),
                    topic_hint=self.shareable_topic or "数字世界近期观察",
                    target_entity_id=best_contact_eid,
                )
            )

        impulses.sort(key=lambda d: d.urgency, reverse=True)
        return impulses

    def on_autonomous_action(self, action_type: str, drive: DriveImpulse | None = None) -> None:
        _ = drive
        if action_type == "consolidate":
            return
        if action_type in ("explore", "continue_loop"):
            self.explore_cool = self.ACTION_COOLDOWN_RESET
            self.lived_idle_explore_hours = 0.0
        elif action_type == "create":
            self.unexpressed_material = round(
                _clamp(self.unexpressed_material - self.CREATE_MATERIAL_DROP, 0.0, 1.0),
                4,
            )
            self.create_cool = self.ACTION_COOLDOWN_RESET
        elif action_type == "contact":
            self.shareable_salience = 0.0
            self.shareable_topic = ""
            self.last_shareable_summary = ""
            self.lived_idle_contact_hours = 0.0

    def snapshot(self) -> dict[str, Any]:
        return {
            "unexpressed_material": round(self.unexpressed_material, 4),
            "shareable_salience": round(self.shareable_salience, 4),
            "shareable_topic": self.shareable_topic,
            "last_shareable_summary": self.last_shareable_summary,
            "explore_cool": round(self.explore_cool, 4),
            "create_cool": round(self.create_cool, 4),
            "lived_idle_explore_hours": round(self.lived_idle_explore_hours, 4),
            "lived_idle_contact_hours": round(self.lived_idle_contact_hours, 4),
            "curiosity_drift": self.curiosity_drift,
            "gentle_drift": self.gentle_drift,
            "recent_positive_lp": round(self.recent_positive_lp, 4),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.unexpressed_material = _clamp(float(data.get("unexpressed_material", 0.0)), 0.0, 1.0)
        self.shareable_salience = _clamp(float(data.get("shareable_salience", 0.0)), 0.0, 1.0)
        self.shareable_topic = str(data.get("shareable_topic", ""))
        self.last_shareable_summary = str(data.get("last_shareable_summary", ""))
        self.explore_cool = _clamp(float(data.get("explore_cool", 0.0)), 0.0, 1.0)
        self.create_cool = _clamp(float(data.get("create_cool", 0.0)), 0.0, 1.0)
        self.lived_idle_explore_hours = max(0.0, float(data.get("lived_idle_explore_hours", 0.0)))
        self.lived_idle_contact_hours = max(0.0, float(data.get("lived_idle_contact_hours", 0.0)))
        self.recent_positive_lp = float(data.get("recent_positive_lp", 0.0))
