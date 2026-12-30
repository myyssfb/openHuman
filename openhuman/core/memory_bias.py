"""MemoryBias primitive: translates recalled lived memories into cognitive parameter shifts."""

from __future__ import annotations

from typing import Protocol, runtime_checkable

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal
from openhuman.core.memory import MemoryItem, MemoryQueryResult


class CognitiveShift(BaseModel):
    """Structured parameter offsets produced by historical lived memories."""

    defense_bias: float = Field(default=0.0, ge=-0.5, le=0.5, description="Shifts autonomy boundary sensitivity.")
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
        appraisal: CognitiveAppraisal | None,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
    ) -> CognitiveShift:
        """Derive parameter shifts from grounded lived memory history."""
