"""openHuman V0.4.0 — Authentic Digital Life endogenous cognitive runtime kernel (Theory PRD V1.3 Phase 3)."""

from openhuman.config import RuntimeSettings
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
    ImmuneIntervention,
    MetabolicBudget,
    MetabolicLimits,
)
from openhuman.core.consolidator import ConsolidationReport, Consolidator, ReconsolidationEvent, SlowPlasticityReport
from openhuman.core.constitution import L0Spine
from openhuman.core.engine import AutonomousIntent, OpenHumanEngine, PulseAction, PulseResult, TurnResult, TurnTrace
from openhuman.core.events import AmbientContext, CognitiveAppraisal, DigitalContext, WorldEvent, WorldSourceKind
from openhuman.core.foraging import ActiveCommitment, CommitmentQueue, PatchEvaluation, PatchState, PatchTracker
from openhuman.core.identity import Identity, InnateTemperament, StructuralAttentionPriors
from openhuman.core.interests import EmergentInterestGraph, InterestNode
from openhuman.core.memory_bias import CognitiveShift, MemoryBiasPlugin
from openhuman.core.milieu import NeuromodulatoryField
from openhuman.core.plugins import PluginRegistry
from openhuman.core.state_bus import AmbivalenceState, DriveImpulse, StateBus, StatePlugin, detect_ambivalence
from openhuman.core.surface import SurfacePlugin
from openhuman.core.thalamus import BufferedObservation, GateDecision, GateTrace, ThalamicGate

__all__ = [
    "ActiveCommitment",
    "AffordanceOutcome",
    "AffordancePlugin",
    "AffordanceRequest",
    "AmbientContext",
    "AmbivalenceState",
    "AuditRecord",
    "AutonomousIntent",
    "BufferedObservation",
    "CerebellarRelay",
    "CognitiveAppraisal",
    "CognitiveImmuneGuard",
    "CognitiveShift",
    "CommitmentQueue",
    "ConsolidationReport",
    "Consolidator",
    "DigitalContext",
    "DriveImpulse",
    "DualClockState",
    "EmergentInterestGraph",
    "EventAppraiser",
    "GateDecision",
    "GateTrace",
    "Identity",
    "ImmuneCheckResult",
    "ImmuneIntervention",
    "InnateTemperament",
    "InterestNode",
    "L0Spine",
    "MemoryBiasPlugin",
    "MetabolicBudget",
    "MetabolicLimits",
    "NeuromodulatoryField",
    "OpenHumanEngine",
    "PatchEvaluation",
    "PatchState",
    "PatchTracker",
    "PluginRegistry",
    "PulseAction",
    "PulseResult",
    "ReconsolidationEvent",
    "RuntimeSettings",
    "SlowPlasticityReport",
    "StateBus",
    "StatePlugin",
    "StructuralAttentionPriors",
    "SurfacePlugin",
    "ThalamicGate",
    "TurnResult",
    "TurnTrace",
    "WorldEvent",
    "WorldSourceKind",
    "detect_ambivalence",
]
__version__ = "0.4.0"
