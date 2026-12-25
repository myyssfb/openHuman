"""Built-in pluggable Surface (expression & medium adapter) modules."""

from openhuman.plugins.surfaces.im_bubble import IMBubbleSurface, PersonalLife, VoiceSample
from openhuman.plugins.surfaces.neutral import NeutralSurface

SURFACE_PLUGIN_REGISTRY: dict[str, type] = {
    "neutral": NeutralSurface,
    "im_bubble": IMBubbleSurface,
}

__all__ = [
    "IMBubbleSurface",
    "NeutralSurface",
    "PersonalLife",
    "SURFACE_PLUGIN_REGISTRY",
    "VoiceSample",
]
