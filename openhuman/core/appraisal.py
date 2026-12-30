"""EventAppraiser protocol: maps any WorldEvent to a continuous 4D CognitiveAppraisal (§4.1)."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from openhuman.core.events import CognitiveAppraisal, WorldEvent


@runtime_checkable
class EventAppraiser(Protocol):
    """Perceptual appraisal interface replacing legacy discrete event tables."""

    def appraise(
        self,
        event: WorldEvent,
        *,
        recent_conflicts: list[dict[str, Any]] | None = None,
    ) -> CognitiveAppraisal:
        """Map a WorldEvent into continuous (relevance, congruence, autonomy_threat, learning_progress)."""
