"""Built-in pluggable Surface (pure expression medium) modules — V0.2 (zero meatspace scripts)."""

from openhuman.plugins.surfaces.im_bubble import IMBubbleSurface
from openhuman.plugins.surfaces.neutral import NeutralSurface
from openhuman.plugins.surfaces.voice import VoiceSurface

SURFACE_PLUGIN_REGISTRY: dict[str, type] = {
    "neutral": NeutralSurface,
    "im_bubble": IMBubbleSurface,
    "voice": VoiceSurface,
}

__all__ = [
    "IMBubbleSurface",
    "NeutralSurface",
    "SURFACE_PLUGIN_REGISTRY",
    "VoiceSurface",
]
