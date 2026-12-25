"""MemoryBias primitive: translates recalled memories into real cognitive parameter shifts."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from openhuman.core.events import InteractionEvent
from openhuman.core.memory import MemoryItem, MemoryQueryResult


class CognitiveShift(BaseModel):
    """Structured parameter offsets produced by historical memories (not just raw text stuffing)."""

    defense_bias: float = Field(default=0.0, ge=-0.5, le=0.5, description="Shifts guard/boundary sensitivity.")
    trust_bias: float = Field(default=0.0, ge=-0.5, le=0.5, description="Shifts relational openness.")
    reflection_bias: float = Field(default=0.0, ge=-0.5, le=0.5, description="Negative lowers threshold -> reflects sooner.")
    open_loops: list[str] = Field(default_factory=list, description="Unresolved threads worth revisiting.")
    summary: str = ""


@runtime_checkable
class MemoryBiasPlugin(Protocol):
    """Computes structured cognitive offsets from recalled episodic/semantic memories."""

    name: str

    def compute_shift(
        self,
        event: InteractionEvent | None,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
    ) -> CognitiveShift:
        """Derive parameter shifts from memory history."""
