"""Memory primitive: grounded lived memory models with provenance & MemoryStore protocol — PRD V1.1 §5.2."""

from __future__ import annotations

from enum import Enum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class MemoryTier(str, Enum):
    """Layered memory structure (L0 lives in frozen L0Spine; L1/L2 live in MemoryStore)."""

    CORE = "core"          # L1 Core / distilled enduring anchors
    EPISODIC = "episodic"  # L2 Grounded lived events with provenance
    SEMANTIC = "semantic"  # L1 Consolidated self-narrative & semantic insights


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


class MemoryQueryResult(BaseModel):
    """Memory item paired with its effective retrieval score."""

    item: MemoryItem
    retention: float = Field(ge=0.0, le=1.0)
    relevance: float = Field(ge=0.0, le=1.0)
    score: float = Field(ge=0.0)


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
    ) -> list[MemoryQueryResult]:
        """Retrieve relevant memories scored by relevance * salience * time-decay retention."""

    def list_by_tier(self, instance_id: str, tier: MemoryTier) -> list[MemoryItem]:
        """List all memories in a specific tier."""

    def delete(self, memory_id: str) -> bool:
        """Delete a memory by ID."""

    def update(self, item: MemoryItem) -> MemoryItem:
        """Update an existing memory item."""
