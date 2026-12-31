"""Memory primitive: grounded lived memory models with provenance, cold archive & reconsolidation — PRD V1.3 §5.2-5.3."""

from __future__ import annotations

from enum import Enum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class MemoryTier(str, Enum):
    """Layered memory structure (L0 lives in frozen L0Spine; L1/L2 live in MemoryStore)."""

    CORE = "core"          # L1 Core / distilled enduring anchors
    EPISODIC = "episodic"  # L2 Grounded lived events with provenance & cold archive support
    SEMANTIC = "semantic"  # L1 Consolidated first-person self-narrative & viewpoint evolution


class MemoryItem(BaseModel):
    """Single traceable memory entry (100% grounded in WorldEvent / lived experience — Law A1/D4)."""

    id: str
    instance_id: str
    tier: MemoryTier = MemoryTier.EPISODIC
    content: str
    salience: float = Field(default=0.5, ge=0.0, le=1.0)
    half_life_hours: float = Field(default=72.0, gt=0.0)
    created_at_hour: float = 0.0
    last_accessed_hour: float = 0.0
    access_count: int = 0
    world_source: str = Field(default="contact_message", description="Origin WorldSourceKind.")
    entity_id: str | None = Field(default=None, description="Associated external entity_id if applicable.")
    provenance: str = Field(default="direct_contact", description="Verifiable event/source lineage.")
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    # Phase 3 (PRD V1.3 §5.2-5.3): Tulving Cold Archive, Nader Level 2 Reconsolidation & L1 Viewpoint Lineage
    emotional_sting: float = Field(
        default=0.0,
        ge=-1.0,
        le=1.0,
        description="Plastic affective sting weight updated via Level 2 reconsolidation without altering content.",
    )
    archived: bool = Field(
        default=False,
        description="True when moved to Tulving cold archive (physically retained, excluded from routine recall).",
    )
    archived_at_hour: float | None = Field(default=None, description="Lived hour when moved into cold archive.")
    reconsolidation_count: int = Field(default=0, ge=0)
    supersedes_id: str | None = Field(
        default=None,
        description="For L1 SEMANTIC self-narrative: ID of earlier belief/insight revised by this entry.",
    )


class MemoryQueryResult(BaseModel):
    """Memory item paired with its effective retrieval score and cold-archive resurfacing flag."""

    item: MemoryItem
    retention: float = Field(ge=0.0, le=1.0)
    relevance: float = Field(ge=0.0, le=1.0)
    score: float = Field(ge=0.0)
    resurfaced: bool = Field(
        default=False,
        description="True if this result was cue-dependently resurfaced from the Tulving cold archive.",
    )


@runtime_checkable
class Embedder(Protocol):
    """Optional pluggable embedding provider for hybrid semantic + lexical memory retrieval."""

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Encode a batch of texts into dense float vectors."""


@runtime_checkable
class MemoryStore(Protocol):
    """Pluggable storage & retrieval contract."""

    def add(self, item: MemoryItem) -> MemoryItem:
        """Persist a new memory item."""

    def get_core(self, instance_id: str) -> list[MemoryItem]:
        """Return always-loaded core memories for an instance."""

    def search(
        self,
        instance_id: str,
        query: str,
        current_hour: float,
        *,
        limit: int = 5,
        tiers: list[MemoryTier] | None = None,
        touch: bool = True,
        entity_id: str | None = None,
        allow_resurface: bool = True,
    ) -> list[MemoryQueryResult]:
        """Retrieve relevant active memories, with optional cue-dependent cold-archive resurfacing."""

    def list_by_tier(
        self,
        instance_id: str,
        tier: MemoryTier,
        *,
        include_archived: bool = False,
    ) -> list[MemoryItem]:
        """List memories in a specific tier (excluding cold-archived items by default)."""

    def delete(self, memory_id: str) -> bool:
        """Delete a memory by ID (sleep consolidation uses cold archiving instead of deletion)."""

    def update(self, item: MemoryItem) -> MemoryItem:
        """Update an existing memory item."""
