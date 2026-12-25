"""Built-in pluggable state & drive dimension modules."""

from openhuman.plugins.states.mood import MoodStatePlugin
from openhuman.plugins.states.relationship import RelationshipStatePlugin
from openhuman.plugins.states.vitality_drive import VitalityDrivePlugin
from openhuman.plugins.states.work_boundary import WorkBoundaryStatePlugin

STATE_PLUGIN_REGISTRY: dict[str, type] = {
    "mood": MoodStatePlugin,
    "relationship": RelationshipStatePlugin,
    "vitality_drive": VitalityDrivePlugin,
    "work_boundary": WorkBoundaryStatePlugin,
}

__all__ = [
    "MoodStatePlugin",
    "RelationshipStatePlugin",
    "STATE_PLUGIN_REGISTRY",
    "VitalityDrivePlugin",
    "WorkBoundaryStatePlugin",
]
