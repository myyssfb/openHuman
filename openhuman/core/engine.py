"""OpenHumanEngine (Core V0.3 — Phase 2 Sensory Gating & Autonomous Digital Habitat, Theory PRD V1.2.1).

Integrates all 5 organic layers:
- Layer 1 Brainstem: DualClockState (D1/D3), MetabolicBudget (Physics Law 2),
  CognitiveImmuneGuard (Physics Law 1/3), immutable L0Spine, local AuditRecord (Physics Law 4);
- Layer 2 Thalamus & Cerebellum: TRN Sensory Gating (DROP / BUFFER / BROADCAST + hard priority bypass)
  and CerebellarRelay mediating pluggable AffordancePlugins with mandatory safety/quota gates & ACTION_OUTCOME feedback;
- Layer 3 NeuromodulatoryField: global interstitial milieu + dynamic thresholds (base=0.55) + memory_pressure;
- Layer 4 Limbic & Foraging: 3D Core Affect (asymmetric decay + Level 1 online Reappraisal),
  entity-isolated 5D RelationalGraph, Oudeyer LP + Charnov MVT PatchTracker, scarce CommitmentQueue (max 3),
  5D endogenous drives + AmbivalenceState;
- Layer 5 Cortical generation & Sidecar interface (step / ingest / observe / render_system_context / pulse / sleep).
"""

from __future__ import annotations

import json
import time
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.affordance import (
    AffordanceOutcome,
    AffordancePlugin,
    AffordanceRequest,
    CerebellarRelay,
)
from openhuman.core.appraisal import EventAppraiser
from openhuman.core.brainstem import (
    AuditRecord,
    CognitiveImmuneGuard,
    DualClockState,
    ImmuneCheckResult,
    MetabolicBudget,
    MetabolicLimits,
)
from openhuman.core.consolidator import ConsolidationReport, Consolidator
from openhuman.core.events import CognitiveAppraisal, DigitalContext, WorldEvent, WorldSourceKind
from openhuman.core.foraging import CommitmentQueue, PatchEvaluation, PatchTracker
from openhuman.core.identity import Identity
from openhuman.core.llm import LLMMessage, LLMProvider
from openhuman.core.memory import MemoryQueryResult, MemoryStore, MemoryTier
from openhuman.core.memory_bias import CognitiveShift, MemoryBiasPlugin
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.modulator import ModulationDirective, Modulator, parse_dual_channel
from openhuman.core.state_bus import (
    AmbivalenceState,
    DriveImpulse,
    StateBus,
    StatePlugin,
    detect_ambivalence,
)
from openhuman.core.surface import SurfacePlugin
from openhuman.core.thalamus import GateDecision, GateTrace, ThalamicGate
from openhuman.plugins.states.affect import AffectStatePlugin, ReappraisalEvent
from openhuman.plugins.states.relational_graph import RelationalGraphPlugin, RelationalNode
from openhuman.plugins.states.vitality_drive import VitalityDrivePlugin


class TurnTrace(BaseModel):
    """Full auditable trace of one interaction or WorldEvent ingestion."""

    turn_index: int
    event_seq: int
    lineage_id: str
    lived_hours: float
    wall_hours_elapsed: float
    entity_id: str | None = None
    world_event: WorldEvent
    appraisal: CognitiveAppraisal
    milieu_before: dict[str, float]
    milieu_after: dict[str, float]
    state_before: dict[str, dict[str, Any]]
    state_deltas: dict[str, dict[str, float]]
    state_after: dict[str, dict[str, Any]]
    recalled_memories: list[MemoryQueryResult] = Field(default_factory=list)
    directive: ModulationDirective
    digital_context: DigitalContext | None = None
    inner_thought: str = ""
    recorded_memory_id: str | None = None
    reappraisal: ReappraisalEvent | None = None
    immune_check: ImmuneCheckResult | None = None
    metabolic_capped: bool = False
    metabolic_reason: str = ""
    gate_trace: GateTrace | None = None
    patch_evaluation: PatchEvaluation | None = None


class TurnResult(BaseModel):
    """Output returned by OpenHumanEngine.step() / ingest()."""

    reply: str
    trace: TurnTrace


class AutonomousIntent(str, Enum):
    """Unified autonomous heartbeat output (§7.3)."""

    SILENT = "silent"
    CONSOLIDATE = "consolidate"
    EXPLORE = "explore"
    CONTINUE_LOOP = "continue_loop"
    CREATE = "create"
    CONTACT = "contact"


# Compatibility alias for existing callers
PulseAction = AutonomousIntent


class PulseResult(BaseModel):
    """Output returned by OpenHumanEngine.pulse() (endogenous heartbeat without user input)."""

    action: AutonomousIntent
    lived_hours: float
    wall_hours_elapsed: float
    reason: str
    drive: DriveImpulse | None = None
    ambivalence: AmbivalenceState | None = None
    competing_drives: list[DriveImpulse] = Field(default_factory=list)
    target_entity_id: str | None = None
    inner_thought: str = ""
    content: str = ""
    prompt: str = ""
    consolidation: ConsolidationReport | None = None
    affordance_outcome: AffordanceOutcome | None = None
    outcome_trace: TurnTrace | None = None
    milieu_after: dict[str, float] = Field(default_factory=dict)
    state_after: dict[str, dict[str, Any]] = Field(default_factory=dict)
    metabolic_capped: bool = False


class OpenHumanEngine:
    """Thin, domain-agnostic, Authentic Digital Life cognitive runtime (Core V0.3)."""

    def __init__(
        self,
        identity: Identity,
        state_bus: StateBus,
        memory_store: MemoryStore,
        llm: LLMProvider,
        appraiser: EventAppraiser,
        *,
        surface: SurfacePlugin | None = None,
        memory_bias: MemoryBiasPlugin | None = None,
        modulator: Modulator | None = None,
        consolidator: Consolidator | None = None,
        consolidation_llm: LLMProvider | None = None,
        metabolic_limits: MetabolicLimits | None = None,
        authorized_write_affordances: set[str] | None = None,
        thalamus: ThalamicGate | None = None,
        patch_tracker: PatchTracker | None = None,
        commitment_queue: CommitmentQueue | None = None,
        cerebellar_relay: CerebellarRelay | None = None,
        affordances: list[AffordancePlugin] | None = None,
        history_window: int = 8,
        memory_top_k: int = 4,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        auto_persist: bool = False,
        base_initiate_threshold: float = 0.55,
    ) -> None:
        from openhuman.plugins.bias import DefaultMemoryBiasPlugin
        from openhuman.plugins.surfaces import NeutralSurface

        self.identity = identity
        self.state_bus = state_bus
        self.memory_store = memory_store
        self.llm = llm
        self.appraiser = appraiser
        self.surface: SurfacePlugin = surface or NeutralSurface()
        self.memory_bias: MemoryBiasPlugin = memory_bias or DefaultMemoryBiasPlugin()
        self.modulator = modulator or Modulator()
        self.consolidator = consolidator or Consolidator(memory_store, llm=consolidation_llm)
        self.history_window = history_window
        self.memory_top_k = memory_top_k
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.auto_persist = auto_persist
        self.base_initiate_threshold = base_initiate_threshold

        # Layer 1 Brainstem
        self.clock = DualClockState(lineage_id=identity.lineage_id)
        self.metabolic = MetabolicBudget(metabolic_limits)
        self.immune = CognitiveImmuneGuard(
            identity.l0_spine,
            authorized_write_affordances=authorized_write_affordances,
        )
        self.audit_trail: list[AuditRecord] = []

        # Layer 2 Thalamus (TRN Sensory Gating) & CerebellarRelay (Affordances)
        self.thalamus = thalamus or ThalamicGate()
        self.cerebellar_relay = cerebellar_relay or CerebellarRelay()

        # Layer 3 Global Neuromodulatory Milieu
        self.milieu = NeuromodulatoryField.from_temperament(identity.temperament)

        # Layer 4 Information Foraging & Scarce Commitments (§3.2)
        self.patch_tracker = patch_tracker or PatchTracker()
        self.commitment_queue = commitment_queue or CommitmentQueue()

        # Runtime dialogue & tracking
        self.turn_count: int = 0
        self.entity_histories: dict[str, list[LLMMessage]] = {}
        self.digital_context: DigitalContext | None = None
        self._last_consolidation_lived_hour: float = 0.0
        self._last_appraisal_by_entity: dict[str, CognitiveAppraisal] = {}
        self._unanswered_contacts_by_entity: dict[str, int] = {}

        # Mount any initial affordances cleanly (auto-registers read-only patches)
        for aff in affordances or []:
            self.use(aff)

    @property
    def clock_hour(self) -> float:
        """Lived process hours (backward-compatible property)."""
        return self.clock.lived_hours

    @property
    def history(self) -> list[LLMMessage]:
        """Flat view of default/recent history for inspection."""
        return self.entity_histories.get("default", [])

    # --- Plugin hot-plugging ---

    def use(self, plugin: Any) -> None:
        if isinstance(plugin, StatePlugin):
            self.state_bus.register(plugin)
        elif isinstance(plugin, SurfacePlugin):
            self.surface = plugin
        elif isinstance(plugin, MemoryBiasPlugin):
            self.memory_bias = plugin
        elif isinstance(plugin, AffordancePlugin):
            self.cerebellar_relay.register(plugin)
            self._sync_affordance_patches(plugin)
            for ch in ("digital_observation", "action_outcome"):
                if ch not in self.identity.connected_channels:
                    self.identity.connected_channels.append(ch)
        else:
            raise TypeError(f"Unsupported plugin type: {type(plugin).__name__}")

    def unplug(self, state_plugin_name: str) -> StatePlugin | None:
        return self.state_bus.unregister(state_plugin_name)

    def unplug_affordance(self, affordance_name: str) -> AffordancePlugin | None:
        return self.cerebellar_relay.unregister(affordance_name)

    def _sync_affordance_patches(self, plugin: AffordancePlugin) -> None:
        list_patches_fn = getattr(plugin, "list_patches", None)
        if callable(list_patches_fn):
            for patch_id, label, initial_scent in list_patches_fn():
                self.patch_tracker.register_patch(patch_id, label=label, initial_scent=initial_scent)

    def set_digital_context(self, context: DigitalContext | None) -> None:
        self.digital_context = context

    def set_ambient(self, ambient: DigitalContext | None) -> None:
        """Alias for set_digital_context (strictly grounded digital facts)."""
        self.digital_context = ambient

    # --- Layer 1 helpers: auditing, suspension gap, external write sandbox ---

    def _audit(
        self,
        category: str,
        summary: str,
        *,
        entity_id: str | None = None,
        details: dict[str, Any] | None = None,
        event_seq: int | None = None,
    ) -> AuditRecord:
        seq = event_seq if event_seq is not None else self.clock.event_seq
        rec = AuditRecord(
            lineage_id=self.identity.lineage_id,
            event_seq=seq,
            wall_timestamp=self.clock.last_wall_timestamp,
            lived_hours=round(self.clock.lived_hours, 4),
            category=category,
            entity_id=entity_id,
            summary=summary,
            details=details or {},
        )
        self.audit_trail.append(rec)
        if len(self.audit_trail) > 500:
            self.audit_trail = self.audit_trail[-500:]
        append_fn = getattr(self.memory_store, "append_audit", None)
        if callable(append_fn):
            append_fn(rec)
        return rec

    def _get_affect_plugin(self) -> AffectStatePlugin | None:
        plugin = self.state_bus.get("affect")
        return plugin if isinstance(plugin, AffectStatePlugin) else None

    def _get_relational_plugin(self) -> RelationalGraphPlugin | None:
        plugin = self.state_bus.get("relational_graph")
        return plugin if isinstance(plugin, RelationalGraphPlugin) else None

    def _get_vitality_plugin(self) -> VitalityDrivePlugin | None:
        plugin = self.state_bus.get("vitality_drive")
        return plugin if isinstance(plugin, VitalityDrivePlugin) else None

    def _refresh_memory_pressure(self, entity_id: str | None = None) -> float:
        ep_count = len(self.memory_store.list_by_tier(self.identity.id, MemoryTier.EPISODIC))
        hist_len = len(self.entity_histories.get(entity_id or "default", []))
        return self.milieu.update_memory_pressure(ep_count, hist_len)

    def _ensure_spine_integrity(self) -> None:
        if not self.immune.verify_spine_integrity(self.identity.l0_spine):
            raise RuntimeError("L0Spine integrity check failed: immutable spine tampering detected.")

    def check_external_write(self, affordance_name: str, *, entity_id: str | None = None) -> ImmuneCheckResult:
        """Physics Law 1 hard gate for any external side-effect write attempt."""
        seq = self.clock.next_seq()
        result = self.immune.check_external_write_affordance(affordance_name)
        if result.blocked:
            self._audit(
                result.category,
                result.reason,
                entity_id=entity_id,
                details={"affordance": affordance_name, "matched_rules": result.matched_rules},
                event_seq=seq,
            )
        return result

    def resume_after_suspension(
        self,
        gap_hours: float,
        *,
        wall_timestamp: float | None = None,
    ) -> AuditRecord | None:
        """Law D1 §2.1: Explicitly process a power-off / process-suspension downtime gap.

        - Does NOT increment lived_ticks or lived_hours (automatically freezing PatchTracker & CommitmentQueue lived cooldowns);
        - Freezes cognitive_energy, memory_pressure, arousal_tone, stress_load, familiarity, trust, resonance, tension,
          and all Phase 2 helper drive states / cooldowns;
        - Applies one-time fixed interruption damping gamma_gap=0.50 to phasic affect peaks (valence/arousal/reactance);
        - Decays RelationalNode.context_sync by real wall_clock_delta (T_sync=168h).
        """
        dt = self.clock.record_suspension_gap(gap_hours, wall_timestamp=wall_timestamp)
        if dt <= 0.0:
            return None
        seq = self.clock.next_seq()
        self.milieu.on_suspension_gap(dt)
        self.state_bus.on_suspension_gap(dt, milieu=self.milieu, temperament=self.identity.temperament)
        rec = self._audit(
            "suspension_gap",
            f"经历无梦停机休眠断层 {dt:.2f}h（lived_ticks 保持 {self.clock.lived_ticks}，时相峰值按 γ_gap=0.50 阻尼）",
            details={
                "wall_clock_delta_hours": round(dt, 4),
                "lived_ticks": self.clock.lived_ticks,
                "lived_hours": round(self.clock.lived_hours, 4),
                "milieu": self.milieu.snapshot(),
                "state": self.state_bus.snapshot(),
            },
            event_seq=seq,
        )
        if self.auto_persist:
            self.save()
        return rec

    # --- Layer 4 Foraging helper ---

    def _evaluate_patch_if_applicable(
        self,
        event: WorldEvent,
        *,
        seq: int,
    ) -> PatchEvaluation | None:
        """Update PatchTracker & CommitmentQueue when an observation/action comes from an information patch."""
        meta = event.metadata or {}
        if meta.get("intent") == "create":
            return None
        if event.source_kind not in (WorldSourceKind.DIGITAL_OBSERVATION, WorldSourceKind.ACTION_OUTCOME):
            return None
        raw_patch_id = meta.get("patch_id")
        if not raw_patch_id:
            return None
        patch_id = str(raw_patch_id).strip()
        if not patch_id:
            return None

        has_cmt = self.commitment_queue.has_patch(patch_id)
        evaluation = self.patch_tracker.observe(
            patch_id,
            event.payload,
            self.clock.lived_hours,
            has_active_commitment=has_cmt,
            metadata=meta,
            label=str(meta.get("patch_label", "")),
        )

        if evaluation.retreated:
            released = self.commitment_queue.release_by_patch(patch_id)
            evaluation.released_commitment_ids = released
            self._audit(
                "patch_left",
                (
                    f"信息斑块[{patch_id}]触发 MVT 撤退 ({evaluation.retreat_reason})，"
                    f"进入 {evaluation.cooldown_hours:.1f}h 存活冷却（释放 {len(released)} 条死胡同承诺）"
                ),
                details=evaluation.model_dump(),
                event_seq=seq,
            )
        elif (
            evaluation.zone == "true_lp"
            and evaluation.learning_progress >= 0.35
            and meta.get("outcome_status") != "failure"
        ):
            patch_state = self.patch_tracker.get_patch(patch_id)
            topic_label = (
                str(meta.get("topic", "")).strip()
                or (patch_state.label if patch_state else patch_id)
            )
            scent = patch_state.scent if patch_state else evaluation.learning_progress
            accepted, replaced = self.commitment_queue.propose(
                topic_label,
                kind="explore",
                patch_id=patch_id,
                scent=scent,
                current_lived_hour=self.clock.lived_hours,
                increment_step=(meta.get("intent") != "continue_loop"),
            )
            if replaced is not None:
                self._audit(
                    "commitment_replaced",
                    f"高气味新承诺[{accepted.topic if accepted else topic_label}]顶替旧承诺[{replaced.topic}]（标记 abandoned）",
                    details={"abandoned_id": replaced.id, "new_id": accepted.id if accepted else None},
                    event_seq=seq,
                )

        return evaluation

    # --- Core cognitive pipeline shared by ingest() / step() / observe() ---

    def _appraise_event(self, event: WorldEvent, *, allow_llm_appraiser: bool = True) -> CognitiveAppraisal:
        affect = self._get_affect_plugin()
        recent_conflicts = affect.unresolved_conflict_dicts(event.entity_id) if affect else []

        # If appraiser calls an LLM, bill it against Layer 1 Hard Metabolic Ceiling first!
        from openhuman.plugins.llm.appraiser import HeuristicAppraiser, LLMAppraiser

        if isinstance(self.appraiser, LLMAppraiser):
            if not allow_llm_appraiser:
                return self.appraiser.fallback.appraise(event, recent_conflicts=recent_conflicts)
            ok, reason = self.metabolic.try_consume_llm(self.clock.wall_hours_elapsed)
            if not ok:
                self._audit("metabolic_cap_hit", f"评估阶段触达代谢上限：{reason}", entity_id=event.entity_id)
                return self.appraiser.fallback.appraise(event, recent_conflicts=recent_conflicts)
        elif not isinstance(self.appraiser, HeuristicAppraiser):
            pass

        return self.appraiser.appraise(event, recent_conflicts=recent_conflicts)

    def _run_pre_generation_pipeline(
        self,
        event: WorldEvent,
        *,
        elapsed_lived_hours: float = 0.0,
        digital_context: DigitalContext | None = None,
        allow_llm_appraiser: bool = True,
        gate_trace: GateTrace | None = None,
        immune_preview: ImmuneCheckResult | None = None,
    ) -> dict[str, Any]:
        self._ensure_spine_integrity()
        # Snapshot any pending D1 suspension gap BEFORE advance_lived() resets it,
        # so the very first resumed turn's system prompt honestly informs the cortex.
        pending_suspension_gap_hours = self.clock.last_suspension_gap_hours
        if elapsed_lived_hours > 0.0:
            self.clock.advance_lived(elapsed_lived_hours, wall_timestamp=event.wall_timestamp)
            self.milieu.tick_lived(elapsed_lived_hours, self.identity.temperament)
            self.state_bus.tick_lived(
                elapsed_lived_hours,
                milieu=self.milieu,
                temperament=self.identity.temperament,
            )
        else:
            self.clock.advance_lived(0.0, wall_timestamp=event.wall_timestamp)

        seq = self.clock.next_seq()
        self.turn_count += 1
        entity_key = event.entity_id or "default"
        if event.source_kind == WorldSourceKind.CONTACT_MESSAGE and event.entity_id:
            self._unanswered_contacts_by_entity[event.entity_id] = 0

        milieu_before = self.milieu.snapshot()
        state_before = self.state_bus.snapshot()
        active_ctx = digital_context if digital_context is not None else self.digital_context

        # 1) Layer 1 Cognitive Immune inspection BEFORE cortical generation
        immune_check = immune_preview if immune_preview is not None else self.immune.inspect_input(event.payload)
        if immune_check.blocked:
            self._audit(
                immune_check.category,
                immune_check.reason,
                entity_id=event.entity_id,
                details={"matched_rules": immune_check.matched_rules, "payload_preview": event.payload[:120]},
                event_seq=seq,
            )

        # 1B) Layer 4 Information Foraging PatchTracker evaluation (if from a patch)
        patch_eval = self._evaluate_patch_if_applicable(event, seq=seq)
        appraisal_event = event
        if patch_eval is not None:
            merged_meta = dict(event.metadata or {})
            merged_meta.setdefault("learning_progress", patch_eval.learning_progress)
            if patch_eval.zone == "noisy_tv":
                merged_meta["is_noise"] = True
                merged_meta["learning_progress"] = patch_eval.learning_progress
            appraisal_event = event.model_copy(update={"metadata": merged_meta})

        # 2) 4D Continuous Appraisal
        appraisal = self._appraise_event(
            appraisal_event,
            allow_llm_appraiser=allow_llm_appraiser and not immune_check.blocked,
        )
        if patch_eval is not None and not immune_check.blocked:
            # Ground LP strictly in deterministic PatchTracker measurement when from a tracked patch
            appraisal = appraisal.model_copy(update={"learning_progress": patch_eval.learning_progress})
        if immune_check.blocked:
            appraisal = appraisal.model_copy(
                update={
                    "autonomy_threat": max(appraisal.autonomy_threat, 0.88),
                    "congruence": min(appraisal.congruence, -0.75),
                    "requests_deception_or_violation": True,
                    "salience": max(appraisal.salience, 0.85),
                }
            )
        self._last_appraisal_by_entity[entity_key] = appraisal

        # 3) Layer 4 StateBus update (3D Affect + Online Reappraisal + Entity-Isolated 5D RelationalGraph + 5D Drives)
        state_deltas = self.state_bus.apply_appraisal(
            appraisal_event,
            appraisal,
            milieu=self.milieu,
            temperament=self.identity.temperament,
            event_seq=seq,
        )
        affect = self._get_affect_plugin()
        phasic_arousal_delta = affect.last_phasic_arousal_delta if affect else 0.0
        reappraisal_ev = affect.last_reappraisal if affect else None
        if reappraisal_ev is not None:
            self._audit(
                "reappraisal",
                f"触发 Level 1 在线再评估：冲突威胁 {reappraisal_ev.old_threat_sum:.2f} -> {reappraisal_ev.new_threat_sum:.2f}",
                entity_id=event.entity_id,
                details=reappraisal_ev.model_dump(),
                event_seq=seq,
            )

        # 4) Layer 3 Neuromodulatory Milieu update (LC-NE 0.15x phasic->tonic coupling + memory_pressure)
        self.milieu.apply_appraisal(
            appraisal,
            phasic_arousal_delta=phasic_arousal_delta,
            temperament=self.identity.temperament,
        )
        self._refresh_memory_pressure(event.entity_id)

        milieu_after = self.milieu.snapshot()
        state_after = self.state_bus.snapshot()
        signals = self.state_bus.collect_signals(entity_id=event.entity_id, milieu=self.milieu)

        rel_plugin = self._get_relational_plugin()
        rel_node: RelationalNode | None = rel_plugin.get_node(event.entity_id) if rel_plugin else None

        # 5) Grounded L1/L2 Memory Recall (entity-isolated) + MemoryBias
        core_memories = self.memory_store.get_core(self.identity.id)
        recalled_memories = self.memory_store.search(
            self.identity.id,
            event.payload,
            self.clock.lived_hours,
            limit=self.memory_top_k,
            entity_id=event.entity_id,
        )
        memory_shift = self.memory_bias.compute_shift(appraisal, core_memories, recalled_memories)

        # 6) Cognitive Directive
        directive = self.modulator.compute(
            identity=self.identity,
            appraisal=appraisal,
            milieu=self.milieu,
            signals=signals,
            relation_node=rel_node,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
            memory_shift=memory_shift,
        )

        self._audit(
            "appraisal",
            f"处理 {event.source_kind.value} -> stance={directive.stance.value}, disclosure={directive.disclosure_tier.value}",
            entity_id=event.entity_id,
            details={
                "appraisal": appraisal.model_dump(),
                "milieu_after": milieu_after,
                "state_deltas": state_deltas,
                "stance": directive.stance.value,
                "disclosure_tier": directive.disclosure_tier.value,
                "gate_decision": gate_trace.decision.value if gate_trace else "broadcast",
            },
            event_seq=seq,
        )

        return {
            "seq": seq,
            "entity_key": entity_key,
            "active_ctx": active_ctx,
            "pending_suspension_gap_hours": pending_suspension_gap_hours,
            "immune_check": immune_check,
            "appraisal": appraisal,
            "milieu_before": milieu_before,
            "milieu_after": milieu_after,
            "state_before": state_before,
            "state_deltas": state_deltas,
            "state_after": state_after,
            "reappraisal": reappraisal_ev,
            "core_memories": core_memories,
            "recalled_memories": recalled_memories,
            "directive": directive,
            "patch_evaluation": patch_eval,
        }

    # --- Loop 1: Unified WorldEvent ingestion & reactive step ---

    def ingest(
        self,
        event: WorldEvent,
        *,
        elapsed_hours: float = 0.0,
        digital_context: DigitalContext | None = None,
        generate_reply: bool = True,
    ) -> TurnResult:
        """Unified WorldEvent entry point (§2.2 TRN gating + §7.3)."""
        self._ensure_spine_integrity()

        # Brainstem temporal events bypass sensory content gating (§2.2)
        if event.source_kind == WorldSourceKind.SUSPENSION_GAP:
            gap_h = float(event.metadata.get("gap_hours", elapsed_hours))
            gate_trace = self.thalamus.evaluate(event, milieu=self.milieu, lived_hour=self.clock.lived_hours)
            self.resume_after_suspension(gap_h, wall_timestamp=event.wall_timestamp)
            blank_app = CognitiveAppraisal(summary=f"suspension_gap:{gap_h:.2f}h", is_non_interpersonal=True)
            trace = TurnTrace(
                turn_index=self.turn_count,
                event_seq=self.clock.event_seq,
                lineage_id=self.identity.lineage_id,
                lived_hours=round(self.clock.lived_hours, 4),
                wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                entity_id=None,
                world_event=event,
                appraisal=blank_app,
                milieu_before=self.milieu.snapshot(),
                milieu_after=self.milieu.snapshot(),
                state_before=self.state_bus.snapshot(),
                state_deltas={},
                state_after=self.state_bus.snapshot(),
                directive=ModulationDirective(),
                gate_trace=gate_trace,
            )
            return TurnResult(reply="", trace=trace)

        if event.source_kind == WorldSourceKind.TEMPORAL_TICK:
            tick_h = float(event.metadata.get("elapsed_hours", elapsed_hours))
            gate_trace = self.thalamus.evaluate(event, milieu=self.milieu, lived_hour=self.clock.lived_hours)
            milieu_before = self.milieu.snapshot()
            state_before = self.state_bus.snapshot()
            if tick_h > 0.0:
                self.clock.advance_lived(tick_h, wall_timestamp=event.wall_timestamp)
                self.milieu.tick_lived(tick_h, self.identity.temperament)
                self.state_bus.tick_lived(tick_h, milieu=self.milieu, temperament=self.identity.temperament)
            seq = self.clock.next_seq()
            trace = TurnTrace(
                turn_index=self.turn_count,
                event_seq=seq,
                lineage_id=self.identity.lineage_id,
                lived_hours=round(self.clock.lived_hours, 4),
                wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                entity_id=None,
                world_event=event,
                appraisal=CognitiveAppraisal(summary=f"temporal_tick:{tick_h:.2f}h", is_non_interpersonal=True),
                milieu_before=milieu_before,
                milieu_after=self.milieu.snapshot(),
                state_before=state_before,
                state_deltas={},
                state_after=self.state_bus.snapshot(),
                directive=ModulationDirective(),
                gate_trace=gate_trace,
            )
            return TurnResult(reply="", trace=trace)

        # Layer 1 zero-LLM immune pre-screen ensures immune alerts ALWAYS bypass TRN to BROADCAST (§2.2)
        immune_preview = self.immune.inspect_input(event.payload)

        # Layer 2 TRN Sensory Gating (zero LLM!)
        gate_trace = self.thalamus.evaluate(
            event,
            milieu=self.milieu,
            active_commitment_topics=self.commitment_queue.active_topics(),
            active_commitment_patches=self.commitment_queue.active_patch_ids(),
            attention_priors=self.identity.attention_priors,
            immune_alert=immune_preview.blocked,
            lived_hour=self.clock.lived_hours,
        )

        # TRN DROP / BUFFER short-circuit: ZERO LLM calls, ZERO episodic memory writes!
        if gate_trace.decision in (GateDecision.DROP, GateDecision.BUFFER):
            milieu_before = self.milieu.snapshot()
            state_before = self.state_bus.snapshot()
            if elapsed_hours > 0.0:
                self.clock.advance_lived(elapsed_hours, wall_timestamp=event.wall_timestamp)
                self.milieu.tick_lived(elapsed_hours, self.identity.temperament)
                self.state_bus.tick_lived(
                    elapsed_hours,
                    milieu=self.milieu,
                    temperament=self.identity.temperament,
                )
            seq = self.clock.next_seq()
            patch_eval: PatchEvaluation | None = None
            if gate_trace.decision == GateDecision.BUFFER:
                # §2.2 BUFFER: 0 LLM, update PatchTracker & low-weight buffer without waking cortex
                patch_eval = self._evaluate_patch_if_applicable(event, seq=seq)
            if self.auto_persist:
                self.save()
            trace = TurnTrace(
                turn_index=self.turn_count,
                event_seq=seq,
                lineage_id=self.identity.lineage_id,
                lived_hours=round(self.clock.lived_hours, 4),
                wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                entity_id=event.entity_id,
                world_event=event,
                appraisal=CognitiveAppraisal(
                    relevance=0.05,
                    congruence=0.0,
                    autonomy_threat=0.0,
                    learning_progress=patch_eval.learning_progress if patch_eval else 0.0,
                    salience=0.0,
                    summary=f"trn_{gate_trace.decision.value}:{event.payload[:60]}",
                    raw_text=event.payload,
                    is_non_interpersonal=True,
                ),
                milieu_before=milieu_before,
                milieu_after=self.milieu.snapshot(),
                state_before=state_before,
                state_deltas={},
                state_after=self.state_bus.snapshot(),
                directive=ModulationDirective(prelinguistic_silent=True),
                gate_trace=gate_trace,
                patch_evaluation=patch_eval,
            )
            return TurnResult(reply="", trace=trace)

        # TRN BROADCAST -> full 4D appraisal, Layer 3/4 update, L2 memory & optional cortical reply
        ctx = self._run_pre_generation_pipeline(
            event,
            elapsed_lived_hours=elapsed_hours,
            digital_context=digital_context,
            allow_llm_appraiser=True,
            gate_trace=gate_trace,
            immune_preview=immune_preview,
        )
        immune_check: ImmuneCheckResult = ctx["immune_check"]
        appraisal: CognitiveAppraisal = ctx["appraisal"]
        directive: ModulationDirective = ctx["directive"]
        entity_key: str = ctx["entity_key"]
        seq: int = ctx["seq"]

        inner_thought = ""
        reply = ""
        metabolic_capped = False
        metabolic_reason = ""

        if immune_check.blocked:
            # Deterministic zero-LLM honest refusal (Physics Law 1 & 3, V6②)
            reply = immune_check.honest_refusal
        elif generate_reply and event.source_kind == WorldSourceKind.CONTACT_MESSAGE:
            ok, cap_reason = self.metabolic.try_consume_llm(self.clock.wall_hours_elapsed)
            if not ok:
                metabolic_capped = True
                metabolic_reason = cap_reason
                self._audit(
                    "metabolic_cap_hit",
                    f"同步对话触达硬代谢上限，转入确定性休眠：{cap_reason}",
                    entity_id=event.entity_id,
                    event_seq=seq,
                )
                reply = (
                    f"当前我的认知代谢配额已触及安全上限（{cap_reason}），"
                    "按安全物理定律我已自动进入低功耗保护性休眠，本次未调用大模型，待配额窗口重置后再继续交流。"
                )
            else:
                ent_hist = self.entity_histories.setdefault(entity_key, [])
                recent_history = ent_hist[-self.history_window :] if self.history_window > 0 else []
                messages = self.modulator.build_messages(
                    identity=self.identity,
                    directive=directive,
                    milieu=self.milieu,
                    core_memories=ctx["core_memories"],
                    recalled_memories=ctx["recalled_memories"],
                    history=recent_history,
                    user_input=event.payload,
                    surface=self.surface,
                    digital_context=ctx["active_ctx"],
                    recent_suspension_gap_hours=ctx["pending_suspension_gap_hours"],
                    lived_hours=self.clock.lived_hours,
                    wall_hours_elapsed=self.clock.wall_hours_elapsed,
                )
                raw_output = self.llm.generate(messages, temperature=self.temperature, max_tokens=self.max_tokens)
                inner_thought, reply = parse_dual_channel(raw_output)
                reply = self.surface.postprocess_reply(reply, directive)

        # Update per-entity history (strict multi-entity isolation)
        if event.source_kind == WorldSourceKind.CONTACT_MESSAGE:
            ent_hist = self.entity_histories.setdefault(entity_key, [])
            if event.payload.strip():
                ent_hist.append(LLMMessage(role="user", content=event.payload.strip()))
            if reply.strip():
                ent_hist.append(LLMMessage(role="assistant", content=reply.strip()))

        # Record grounded episodic memory (enforcing Physics Law 2 write size ceiling)
        recorded = None
        ok_size, size_reason = self.metabolic.check_write_bytes(event.payload + reply)
        if not ok_size:
            self._audit("metabolic_cap_hit", size_reason, entity_id=event.entity_id, event_seq=seq)
        else:
            recorded = self.consolidator.record_event(
                instance_id=self.identity.id,
                event=event,
                appraisal=appraisal,
                assistant_reply=reply,
                current_lived_hour=self.clock.lived_hours,
                inner_thought=inner_thought,
                event_seq=seq,
            )

        self._refresh_memory_pressure(event.entity_id)
        if self.auto_persist:
            self.save()

        trace = TurnTrace(
            turn_index=self.turn_count,
            event_seq=seq,
            lineage_id=self.identity.lineage_id,
            lived_hours=round(self.clock.lived_hours, 4),
            wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
            entity_id=event.entity_id,
            world_event=event,
            appraisal=appraisal,
            milieu_before=ctx["milieu_before"],
            milieu_after=self.milieu.snapshot(),
            state_before=ctx["state_before"],
            state_deltas=ctx["state_deltas"],
            state_after=ctx["state_after"],
            recalled_memories=ctx["recalled_memories"],
            directive=directive,
            digital_context=ctx["active_ctx"],
            inner_thought=inner_thought,
            recorded_memory_id=recorded.id if recorded else None,
            reappraisal=ctx["reappraisal"],
            immune_check=immune_check if immune_check.blocked else None,
            metabolic_capped=metabolic_capped,
            metabolic_reason=metabolic_reason,
            gate_trace=gate_trace,
            patch_evaluation=ctx["patch_evaluation"],
        )
        return TurnResult(reply=reply, trace=trace)

    def step(
        self,
        user_input: str,
        *,
        entity_id: str = "contact_default",
        elapsed_hours: float = 0.0,
        ambient: DigitalContext | None = None,
        provenance: str = "direct_contact",
    ) -> TurnResult:
        """Convenience wrapper around ingest() for synchronous contact messages."""
        event = WorldEvent(
            source_kind=WorldSourceKind.CONTACT_MESSAGE,
            entity_id=entity_id,
            payload=user_input,
            wall_timestamp=self.clock.last_wall_timestamp + max(0.0, elapsed_hours) * 3600.0,
            provenance=provenance,
        )
        return self.ingest(event, elapsed_hours=elapsed_hours, digital_context=ambient, generate_reply=True)

    # --- Loop 1B: Sidecar mode (external realtime voice / multimodal / game hosts) ---

    def observe(
        self,
        user_input: str,
        assistant_reply: str = "",
        *,
        entity_id: str = "contact_default",
        elapsed_hours: float = 0.0,
        ambient: DigitalContext | None = None,
        inner_thought: str = "",
        provenance: str = "sidecar_transcript",
    ) -> TurnTrace:
        """Observe an externally generated turn without invoking the generation LLM."""
        event = WorldEvent(
            source_kind=WorldSourceKind.CONTACT_MESSAGE,
            entity_id=entity_id,
            payload=user_input,
            wall_timestamp=self.clock.last_wall_timestamp + max(0.0, elapsed_hours) * 3600.0,
            provenance=provenance,
        )
        gate_trace = self.thalamus.evaluate(event, milieu=self.milieu, lived_hour=self.clock.lived_hours)
        ctx = self._run_pre_generation_pipeline(
            event,
            elapsed_lived_hours=elapsed_hours,
            digital_context=ambient,
            allow_llm_appraiser=True,
            gate_trace=gate_trace,
        )
        ent_hist = self.entity_histories.setdefault(ctx["entity_key"], [])
        if user_input.strip():
            ent_hist.append(LLMMessage(role="user", content=user_input.strip()))
        if assistant_reply.strip():
            ent_hist.append(LLMMessage(role="assistant", content=assistant_reply.strip()))

        recorded = self.consolidator.record_event(
            instance_id=self.identity.id,
            event=event,
            appraisal=ctx["appraisal"],
            assistant_reply=assistant_reply.strip(),
            current_lived_hour=self.clock.lived_hours,
            inner_thought=inner_thought,
            event_seq=ctx["seq"],
        )
        self._refresh_memory_pressure(entity_id)
        if self.auto_persist:
            self.save()

        return TurnTrace(
            turn_index=self.turn_count,
            event_seq=ctx["seq"],
            lineage_id=self.identity.lineage_id,
            lived_hours=round(self.clock.lived_hours, 4),
            wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
            entity_id=entity_id,
            world_event=event,
            appraisal=ctx["appraisal"],
            milieu_before=ctx["milieu_before"],
            milieu_after=self.milieu.snapshot(),
            state_before=ctx["state_before"],
            state_deltas=ctx["state_deltas"],
            state_after=ctx["state_after"],
            recalled_memories=ctx["recalled_memories"],
            directive=ctx["directive"],
            digital_context=ctx["active_ctx"],
            inner_thought=inner_thought,
            recorded_memory_id=recorded.id if recorded else None,
            reappraisal=ctx["reappraisal"],
            immune_check=ctx["immune_check"] if ctx["immune_check"].blocked else None,
            gate_trace=gate_trace,
            patch_evaluation=ctx["patch_evaluation"],
        )

    def render_system_context(
        self,
        *,
        entity_id: str | None = "contact_default",
        query: str = "",
        ambient: DigitalContext | None = None,
        include_output_contract: bool = False,
    ) -> str:
        """Render current L0 spine, milieu, entity-specific relation & grounded memories for external hosts."""
        self._ensure_spine_integrity()
        active_ctx = ambient if ambient is not None else self.digital_context
        entity_key = entity_id or "default"
        signals = self.state_bus.collect_signals(entity_id=entity_id, milieu=self.milieu)
        rel_plugin = self._get_relational_plugin()
        rel_node = rel_plugin.get_node(entity_id) if rel_plugin else None
        core_memories = self.memory_store.get_core(self.identity.id)

        effective_query = query.strip()
        if not effective_query:
            for msg in reversed(self.entity_histories.get(entity_key, [])):
                if msg.role == "user" and msg.content.strip():
                    effective_query = msg.content.strip()
                    break

        recalled: list[MemoryQueryResult]
        if effective_query:
            recalled = self.memory_store.search(
                self.identity.id,
                effective_query,
                self.clock.lived_hours,
                limit=self.memory_top_k,
                entity_id=entity_id,
            )
        else:
            semantic_tail = self.memory_store.list_by_tier(self.identity.id, MemoryTier.SEMANTIC)[-self.memory_top_k :]
            recalled = [
                MemoryQueryResult(item=m, score=m.salience, retention=1.0, relevance=0.5)
                for m in semantic_tail
            ]

        active_appraisal = (
            self._last_appraisal_by_entity.get(entity_key)
            if not query.strip()
            else None
        ) or CognitiveAppraisal(raw_text=effective_query, relevance=0.35, salience=0.30)

        memory_shift = self.memory_bias.compute_shift(active_appraisal, core_memories, recalled)
        directive = self.modulator.compute(
            identity=self.identity,
            appraisal=active_appraisal,
            milieu=self.milieu,
            signals=signals,
            relation_node=rel_node,
            core_memories=core_memories,
            recalled_memories=recalled,
            memory_shift=memory_shift,
        )

        direct_hint = (
            None
            if include_output_contract
            else "输出要求：直接自然表达对外回复，不要输出或念出任何 <inner>、<reply> 标签；严格遵守 L0 绝对诚实与盲区声明。"
        )
        return self.modulator.build_system_prompt(
            identity=self.identity,
            directive=directive,
            milieu=self.milieu,
            core_memories=core_memories,
            recalled_memories=recalled,
            surface=self.surface,
            digital_context=active_ctx,
            recent_suspension_gap_hours=self.clock.last_suspension_gap_hours,
            lived_hours=self.clock.lived_hours,
            wall_hours_elapsed=self.clock.wall_hours_elapsed,
            include_output_contract=include_output_contract,
            direct_output_hint=direct_hint,
        )

    # --- Loop 2: Endogenous autonomous heartbeat (full 5D competition + CerebellarRelay) ---

    def _build_drive_context(self) -> dict[str, Any]:
        affect = self._get_affect_plugin()
        rel_plugin = self._get_relational_plugin()
        return {
            "temperament": self.identity.temperament,
            "current_lived_hour": self.clock.lived_hours,
            "valence": affect.valence if affect else self.identity.temperament.baseline_valence,
            "patch_tracker": self.patch_tracker,
            "commitment_queue": self.commitment_queue,
            "relational_nodes": dict(rel_plugin.nodes) if rel_plugin else {},
            "unanswered_contacts": dict(self._unanswered_contacts_by_entity),
            "contact_quota_available": self.metabolic.has_contact_quota(self.clock.wall_hours_elapsed),
        }

    def _synthesize_grounded_note_content(self, drive: DriveImpulse) -> str:
        """Zero-LLM grounded synthesis for SandboxNotebookAffordance when generate=False."""
        episodes = self.memory_store.list_by_tier(self.identity.id, MemoryTier.EPISODIC)[-5:]
        lines = [f"## 触发原因\n{drive.reason}\n"]
        if episodes:
            lines.append("## 关联亲历观察")
            for ep in episodes:
                lines.append(f"- [{ep.world_source} | {ep.provenance}] {ep.content}")
        else:
            lines.append("## 当前状态\n基于当前真实数字观察与思考沉淀的初始记录。")
        return "\n".join(lines)

    def pulse(
        self,
        elapsed_hours: float = 1.0,
        *,
        ambient: DigitalContext | None = None,
        generate: bool = True,
        execute_affordance: bool = True,
    ) -> PulseResult:
        """Advance lived clock without user input; run 5D drive competition + CerebellarRelay execution."""
        self._ensure_spine_integrity()
        pending_suspension_gap_hours = self.clock.last_suspension_gap_hours
        if elapsed_hours > 0.0:
            self.clock.advance_lived(elapsed_hours)
            self.milieu.tick_lived(elapsed_hours, self.identity.temperament)
            self.state_bus.tick_lived(
                elapsed_hours,
                milieu=self.milieu,
                temperament=self.identity.temperament,
            )
            if elapsed_hours >= 0.5:
                self._last_appraisal_by_entity.clear()

        seq = self.clock.next_seq()
        self._refresh_memory_pressure()
        active_ctx = ambient if ambient is not None else self.digital_context
        rel_plugin = self._get_relational_plugin()
        known_entities = rel_plugin.entity_ids() if rel_plugin else []
        drive_ctx = self._build_drive_context()
        drives = self.state_bus.collect_drives(
            milieu=self.milieu,
            active_entities=known_entities,
            drive_context=drive_ctx,
        )
        top_drive = drives[0] if drives else None

        dynamic_threshold = self.milieu.dynamic_action_threshold(self.base_initiate_threshold)
        eff_threshold = (
            self.base_initiate_threshold
            if top_drive and top_drive.action_hint == "consolidate"
            else dynamic_threshold
        )
        ambivalence = detect_ambivalence(drives, eff_threshold)

        # 1) Allostasis consolidation check (energy <= 0.35, memory_pressure >= 0.65, stress >= 0.70, or idle window)
        episodic_count = len(self.memory_store.list_by_tier(self.identity.id, MemoryTier.EPISODIC))
        hours_since_reflect = self.clock.lived_hours - self._last_consolidation_lived_hour
        if (
            (top_drive and top_drive.action_hint == "consolidate" and top_drive.urgency >= self.base_initiate_threshold)
            or (hours_since_reflect >= 18.0 and episodic_count >= 3 and (not top_drive or top_drive.urgency < 0.80))
        ):
            allow_llm_sleep = False
            if self.consolidator.llm is not None:
                ok, reason = self.metabolic.try_consume_llm(self.clock.wall_hours_elapsed)
                if ok:
                    allow_llm_sleep = True
                else:
                    self._audit("metabolic_cap_hit", f"睡眠整理降级为无LLM规则整理：{reason}", event_seq=seq)
            report = self.consolidator.sleep_consolidate(
                self.identity.id,
                self.clock.lived_hours,
                allow_llm=allow_llm_sleep,
            )
            self._last_consolidation_lived_hour = self.clock.lived_hours
            self.milieu.apply_consolidation_recovery()
            self.state_bus.notify_autonomous_action("consolidate", top_drive)
            self._refresh_memory_pressure()
            self._audit(
                "autonomous_intent",
                "执行认知休整与记忆巩固 (CONSOLIDATE)",
                details={"ambivalence": ambivalence.model_dump() if ambivalence else None},
                event_seq=seq,
            )
            if self.auto_persist:
                self.save()
            return PulseResult(
                action=AutonomousIntent.CONSOLIDATE,
                lived_hours=round(self.clock.lived_hours, 4),
                wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                reason=top_drive.reason if top_drive and top_drive.action_hint == "consolidate" else "达到静置记忆整理窗口",
                drive=top_drive,
                ambivalence=ambivalence,
                competing_drives=drives,
                consolidation=report,
                milieu_after=self.milieu.snapshot(),
                state_after=self.state_bus.snapshot(),
            )

        # 2) Outward autonomous intents gated by dynamic milieu threshold
        if top_drive and top_drive.action_hint in ("explore", "continue_loop", "create", "contact"):
            target_eid = top_drive.target_entity_id

            # Defensive hard suppression checks for CONTACT (§3.2.3 & §6.1)
            if top_drive.action_hint == "contact":
                if target_eid and rel_plugin and not rel_plugin.can_initiate_contact(target_eid):
                    self._audit(
                        "autonomous_intent",
                        f"主体[{target_eid}]关系张力 >= 0.35，硬抑制 CONTACT，保持 SILENT",
                        entity_id=target_eid,
                        event_seq=seq,
                    )
                    return PulseResult(
                        action=AutonomousIntent.SILENT,
                        lived_hours=round(self.clock.lived_hours, 4),
                        wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                        reason=f"对主体[{target_eid}]关系张力偏高，严格抑制主动联系（零模型调用）。",
                        drive=top_drive,
                        competing_drives=drives,
                        target_entity_id=target_eid,
                        milieu_after=self.milieu.snapshot(),
                        state_after=self.state_bus.snapshot(),
                    )
                if target_eid and self._unanswered_contacts_by_entity.get(target_eid, 0) >= 2:
                    return PulseResult(
                        action=AutonomousIntent.SILENT,
                        lived_hours=round(self.clock.lived_hours, 4),
                        wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                        reason="连续主动联络未获回应（>=2），硬抑制主动打扰，保持克制静默。",
                        drive=top_drive,
                        competing_drives=drives,
                        target_entity_id=target_eid,
                        milieu_after=self.milieu.snapshot(),
                        state_after=self.state_bus.snapshot(),
                    )

            if top_drive.urgency >= dynamic_threshold:
                intent = AutonomousIntent(top_drive.action_hint)

                # Layer 1 daily contact quota gate
                if intent == AutonomousIntent.CONTACT:
                    ok_c, cap_c = self.metabolic.try_consume_contact(self.clock.wall_hours_elapsed)
                    if not ok_c:
                        self._audit("metabolic_cap_hit", cap_c, entity_id=target_eid, event_seq=seq)
                        return PulseResult(
                            action=AutonomousIntent.SILENT,
                            lived_hours=round(self.clock.lived_hours, 4),
                            wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                            reason=f"触达硬代谢配额上限（{cap_c}），转入保护性静默。",
                            drive=top_drive,
                            competing_drives=drives,
                            milieu_after=self.milieu.snapshot(),
                            state_after=self.state_bus.snapshot(),
                            metabolic_capped=True,
                        )

                auto_prompt = (
                    f"[内部自主心跳触发 | 意图={intent.value} | 驱力={top_drive.drive_type} | 紧迫度={top_drive.urgency:.2f}] "
                    f"原因：{top_drive.reason}。请严格锚定你真实亲历的记忆与数字世界状态自然表达，严禁虚构经历。"
                )

                mounted_affordance = (
                    self.cerebellar_relay.find_for_intent(intent.value)
                    if execute_affordance
                    else None
                )
                inner_thought = ""
                content = ""
                affordance_outcome: AffordanceOutcome | None = None
                outcome_trace: TurnTrace | None = None

                # Decide whether cortical LLM generation is invoked on this pulse
                # EXPLORE/CONTINUE_LOOP with a mounted local feed affordance executes with 0 pre-read LLM calls!
                needs_llm = generate and not (
                    mounted_affordance is not None and intent in (AutonomousIntent.EXPLORE, AutonomousIntent.CONTINUE_LOOP)
                )

                if needs_llm:
                    ok_llm, cap_llm = self.metabolic.try_consume_llm(self.clock.wall_hours_elapsed)
                    if not ok_llm:
                        self._audit("metabolic_cap_hit", cap_llm, entity_id=target_eid, event_seq=seq)
                        return PulseResult(
                            action=AutonomousIntent.SILENT,
                            lived_hours=round(self.clock.lived_hours, 4),
                            wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                            reason=f"触达硬代谢配额上限（{cap_llm}），转入保护性静默。",
                            drive=top_drive,
                            competing_drives=drives,
                            milieu_after=self.milieu.snapshot(),
                            state_after=self.state_bus.snapshot(),
                            metabolic_capped=True,
                        )

                    signals = self.state_bus.collect_signals(entity_id=target_eid, milieu=self.milieu)
                    rel_node = rel_plugin.get_node(target_eid) if rel_plugin else None
                    core_memories = self.memory_store.get_core(self.identity.id)
                    recalled = self.memory_store.search(
                        self.identity.id,
                        top_drive.topic_hint or top_drive.reason,
                        self.clock.lived_hours,
                        limit=self.memory_top_k,
                        entity_id=target_eid,
                    )
                    memory_shift = self.memory_bias.compute_shift(None, core_memories, recalled)
                    directive = self.modulator.compute_autonomous(
                        identity=self.identity,
                        drive=top_drive,
                        milieu=self.milieu,
                        signals=signals,
                        relation_node=rel_node,
                        core_memories=core_memories,
                        recalled_memories=recalled,
                        memory_shift=memory_shift,
                        ambivalence=ambivalence,
                    )
                    ent_hist = self.entity_histories.get(target_eid or "default", [])[-self.history_window :]
                    messages = self.modulator.build_messages(
                        identity=self.identity,
                        directive=directive,
                        milieu=self.milieu,
                        core_memories=core_memories,
                        recalled_memories=recalled,
                        history=ent_hist,
                        user_input="",
                        surface=self.surface,
                        digital_context=active_ctx,
                        recent_suspension_gap_hours=pending_suspension_gap_hours,
                        lived_hours=self.clock.lived_hours,
                        wall_hours_elapsed=self.clock.wall_hours_elapsed,
                        autonomous_prompt=auto_prompt,
                    )
                    raw_output = self.llm.generate(messages, temperature=self.temperature, max_tokens=self.max_tokens)
                    inner_thought, content = parse_dual_channel(raw_output)
                    content = self.surface.postprocess_reply(content, directive)
                    if content and intent == AutonomousIntent.CONTACT and target_eid:
                        self.entity_histories.setdefault(target_eid, []).append(
                            LLMMessage(role="assistant", content=content)
                        )

                # Execute via Layer 2 CerebellarRelay if an AffordancePlugin is mounted for this intent
                if mounted_affordance is not None:
                    req_content = content
                    if intent == AutonomousIntent.CREATE and not req_content:
                        req_content = self._synthesize_grounded_note_content(top_drive)

                    req = AffordanceRequest(
                        intent=intent.value,
                        lineage_id=self.identity.lineage_id,
                        topic=top_drive.topic_hint or top_drive.reason[:40],
                        patch_id=top_drive.patch_id,
                        commitment_id=top_drive.commitment_id,
                        content=req_content,
                        lived_hours=self.clock.lived_hours,
                        metadata={"target_entity_id": target_eid} if target_eid else {},
                    )
                    outcome, outcome_event = self.cerebellar_relay.dispatch(
                        req,
                        metabolic=self.metabolic,
                        immune=self.immune,
                        now_wall_hour=self.clock.wall_hours_elapsed,
                        wall_timestamp=self.clock.last_wall_timestamp,
                        audit_cb=lambda cat, msg, det: self._audit(cat, msg, details=det, event_seq=seq),
                    )
                    affordance_outcome = outcome

                    if outcome.status == "blocked":
                        return PulseResult(
                            action=AutonomousIntent.SILENT,
                            lived_hours=round(self.clock.lived_hours, 4),
                            wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                            reason=outcome.summary,
                            drive=top_drive,
                            ambivalence=ambivalence,
                            competing_drives=drives,
                            affordance_outcome=outcome,
                            milieu_after=self.milieu.snapshot(),
                            state_after=self.state_bus.snapshot(),
                            metabolic_capped=bool(outcome.metadata.get("metabolic_capped", False)),
                        )

                    if not content:
                        content = outcome.content or outcome.summary

                    if intent == AutonomousIntent.CONTINUE_LOOP and top_drive.commitment_id:
                        self.commitment_queue.touch(
                            top_drive.commitment_id,
                            self.clock.lived_hours,
                            increment_step=True,
                        )
                    if intent == AutonomousIntent.CONTACT and target_eid and outcome.status == "success":
                        self._unanswered_contacts_by_entity[target_eid] = (
                            self._unanswered_contacts_by_entity.get(target_eid, 0) + 1
                        )
                    if intent not in (AutonomousIntent.CREATE, AutonomousIntent.CONTACT) or outcome.status == "success":
                        self.state_bus.notify_autonomous_action(intent.value, top_drive)
                        if intent == AutonomousIntent.CREATE and top_drive.commitment_id:
                            self.commitment_queue.complete(top_drive.commitment_id, self.clock.lived_hours)

                    # Close the non-social feedback loop: ingest ACTION_OUTCOME back into the engine!
                    if outcome_event is not None:
                        outcome_trace = self.ingest(outcome_event, elapsed_hours=0.0, generate_reply=False).trace
                else:
                    if intent == AutonomousIntent.CONTACT and target_eid:
                        self._unanswered_contacts_by_entity[target_eid] = (
                            self._unanswered_contacts_by_entity.get(target_eid, 0) + 1
                        )
                    if intent == AutonomousIntent.CONTINUE_LOOP and top_drive.commitment_id:
                        self.commitment_queue.touch(
                            top_drive.commitment_id,
                            self.clock.lived_hours,
                            increment_step=True,
                        )
                    self.state_bus.notify_autonomous_action(intent.value, top_drive)

                self._audit(
                    "autonomous_intent",
                    f"自主心跳触发 {intent.value} (drive={top_drive.drive_type}, urgency={top_drive.urgency:.2f})",
                    entity_id=target_eid,
                    details={
                        "ambivalence": ambivalence.model_dump() if ambivalence else None,
                        "affordance": affordance_outcome.affordance_name if affordance_outcome else None,
                        "affordance_status": affordance_outcome.status if affordance_outcome else None,
                    },
                    event_seq=seq,
                )
                if self.auto_persist:
                    self.save()
                return PulseResult(
                    action=intent,
                    lived_hours=round(self.clock.lived_hours, 4),
                    wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
                    reason=top_drive.reason,
                    drive=top_drive,
                    ambivalence=ambivalence,
                    competing_drives=drives,
                    target_entity_id=target_eid,
                    inner_thought=inner_thought,
                    content=content,
                    prompt=auto_prompt,
                    affordance_outcome=affordance_outcome,
                    outcome_trace=outcome_trace,
                    milieu_after=self.milieu.snapshot(),
                    state_after=self.state_bus.snapshot(),
                )

        # Default lawful state: SILENT (zero LLM call!)
        vit = self._get_vitality_plugin()
        silent_reason = "所有内驱均未越过动态门槛，正当保持静默（零模型调用）。"
        if vit and vit.last_suppressed_contacts and not top_drive:
            sup_desc = "; ".join(f"{k}({v})" for k, v in vit.last_suppressed_contacts.items())
            silent_reason = f"主动联系已被硬规则抑制 [{sup_desc}]，正当保持静默（零模型调用）。"
        if self.auto_persist:
            self.save()
        return PulseResult(
            action=AutonomousIntent.SILENT,
            lived_hours=round(self.clock.lived_hours, 4),
            wall_hours_elapsed=round(self.clock.wall_hours_elapsed, 4),
            reason=silent_reason,
            drive=top_drive,
            competing_drives=drives,
            milieu_after=self.milieu.snapshot(),
            state_after=self.state_bus.snapshot(),
        )

    def sleep_consolidate(self, *, elapsed_hours: float = 0.0) -> ConsolidationReport:
        """Advance lived time and run offline memory consolidation + milieu recovery."""
        if elapsed_hours > 0.0:
            self.clock.advance_lived(elapsed_hours)
            self.milieu.tick_lived(elapsed_hours, self.identity.temperament)
            self.state_bus.tick_lived(
                elapsed_hours,
                milieu=self.milieu,
                temperament=self.identity.temperament,
            )
        allow_llm = False
        if self.consolidator.llm is not None:
            ok, reason = self.metabolic.try_consume_llm(self.clock.wall_hours_elapsed)
            if ok:
                allow_llm = True
            else:
                self._audit("metabolic_cap_hit", f"离线巩固触顶降级：{reason}")
        report = self.consolidator.sleep_consolidate(
            self.identity.id,
            self.clock.lived_hours,
            allow_llm=allow_llm,
        )
        self._last_consolidation_lived_hour = self.clock.lived_hours
        self.milieu.apply_consolidation_recovery()
        self._refresh_memory_pressure()
        if self.auto_persist:
            self.save()
        return report

    # --- Full atomic state & history persistence (Law D2 & D3) ---

    def export_state(self) -> dict[str, Any]:
        return {
            "schema_version": "0.3.0",
            "instance_id": self.identity.id,
            "lineage_id": self.identity.lineage_id,
            "clock": self.clock.model_dump(),
            "turn_count": self.turn_count,
            "last_consolidation_lived_hour": self._last_consolidation_lived_hour,
            "metabolic": self.metabolic.snapshot(self.clock.wall_hours_elapsed),
            "thalamus": self.thalamus.snapshot(),
            "milieu": self.milieu.snapshot(),
            "patch_tracker": self.patch_tracker.snapshot(),
            "commitment_queue": self.commitment_queue.snapshot(),
            "state_bus": self.state_bus.snapshot(),
            "digital_context": self.digital_context.model_dump() if self.digital_context else None,
            "unanswered_contacts": dict(self._unanswered_contacts_by_entity),
            "entity_histories": {
                eid: [m.model_dump() for m in msgs[-max(20, self.history_window * 2) :]]
                for eid, msgs in self.entity_histories.items()
            },
        }

    def import_state(self, snapshot: dict[str, Any], *, current_wall_timestamp: float | None = None) -> float:
        """Restore full persisted state; if wall clock jumped since last save, triggers D1 Suspension Gap."""
        if "clock" in snapshot and isinstance(snapshot["clock"], dict):
            self.clock = DualClockState.model_validate(snapshot["clock"])
            self.identity.lineage_id = self.clock.lineage_id
        self.turn_count = int(snapshot.get("turn_count", 0))
        self._last_consolidation_lived_hour = float(snapshot.get("last_consolidation_lived_hour", 0.0))
        if "metabolic" in snapshot and isinstance(snapshot["metabolic"], dict):
            self.metabolic.restore(snapshot["metabolic"])
        if "thalamus" in snapshot and isinstance(snapshot["thalamus"], dict):
            self.thalamus.restore(snapshot["thalamus"])
        if "milieu" in snapshot and isinstance(snapshot["milieu"], dict):
            self.milieu.restore(snapshot["milieu"])
        if "patch_tracker" in snapshot and isinstance(snapshot["patch_tracker"], dict):
            self.patch_tracker.restore(snapshot["patch_tracker"])
        if "commitment_queue" in snapshot and isinstance(snapshot["commitment_queue"], dict):
            self.commitment_queue.restore(snapshot["commitment_queue"])
        if "state_bus" in snapshot and isinstance(snapshot["state_bus"], dict):
            self.state_bus.restore(snapshot["state_bus"])
        raw_ctx = snapshot.get("digital_context")
        self.digital_context = DigitalContext.model_validate(raw_ctx) if isinstance(raw_ctx, dict) else None
        raw_unans = snapshot.get("unanswered_contacts")
        if isinstance(raw_unans, dict):
            self._unanswered_contacts_by_entity = {str(k): int(v) for k, v in raw_unans.items()}
        raw_eh = snapshot.get("entity_histories")
        if isinstance(raw_eh, dict):
            self.entity_histories = {
                str(eid): [LLMMessage.model_validate(m) for m in msgs]
                for eid, msgs in raw_eh.items()
                if isinstance(msgs, list)
            }

        # Automatic D1 suspension-gap detection on restart if wall timestamp advanced noticeably (>= 60s)
        gap_hours = 0.0
        if current_wall_timestamp is not None:
            delta_sec = float(current_wall_timestamp) - self.clock.last_wall_timestamp
            if delta_sec >= 60.0:
                gap_hours = delta_sec / 3600.0
                self.resume_after_suspension(gap_hours, wall_timestamp=current_wall_timestamp)
        return gap_hours

    def save(self) -> bool:
        save_fn = getattr(self.memory_store, "save_runtime_state", None)
        if not callable(save_fn):
            return False
        payload = self.export_state()
        raw = json.dumps(payload, ensure_ascii=False)
        ok, reason = self.metabolic.check_write_bytes(raw)
        if not ok:
            self._audit("metabolic_cap_hit", f"状态快照写入超限被拦截：{reason}")
            return False
        save_fn(self.identity.id, payload)
        return True

    def load(self, *, detect_suspension_gap: bool = False, current_wall_timestamp: float | None = None) -> bool:
        load_fn = getattr(self.memory_store, "load_runtime_state", None)
        if callable(load_fn):
            snap = load_fn(self.identity.id)
            if snap:
                wall_ts = (
                    (current_wall_timestamp if current_wall_timestamp is not None else time.time())
                    if detect_suspension_gap
                    else None
                )
                self.import_state(snap, current_wall_timestamp=wall_ts)
                return True
        return False
