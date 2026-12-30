"""Built-in pluggable Layer 4 state & drive modules (V0.2 — Theory PRD V1.1)."""

from openhuman.plugins.states.affect import AffectStatePlugin, ConflictRecord, ReappraisalEvent
from openhuman.plugins.states.relational_graph import DisclosureTier, RelationalGraphPlugin, RelationalNode
from openhuman.plugins.states.vitality_drive import VitalityDrivePlugin

STATE_PLUGIN_REGISTRY: dict[str, type] = {
    "affect": AffectStatePlugin,
    "relational_graph": RelationalGraphPlugin,
    "vitality_drive": VitalityDrivePlugin,
}

__all__ = [
    "AffectStatePlugin",
    "ConflictRecord",
    "DisclosureTier",
    "ReappraisalEvent",
    "RelationalGraphPlugin",
    "RelationalNode",
    "STATE_PLUGIN_REGISTRY",
    "VitalityDrivePlugin",
]
