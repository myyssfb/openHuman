"""Normalized interaction event produced by perception before state & memory updates."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class EventType(str, Enum):
    """Domain-neutral interaction event classes."""

    NEUTRAL = "neutral"
    TASK_REQUEST = "task_request"
    EMOTIONAL_DISCLOSURE = "emotional_disclosure"
    AFFIRMATION = "affirmation"
    BOUNDARY_PUSH = "boundary_push"
    PROVOCATION = "provocation"
    APOLOGY_REPAIR = "apology_repair"
    FACT_STATEMENT = "fact_statement"


class InteractionEvent(BaseModel):
    """Structured reading of a single incoming message (supports multi-intent via secondary_events)."""

    raw_text: str
    event_type: EventType = EventType.NEUTRAL
    secondary_events: list[EventType] = Field(default_factory=list)
    intensity: float = Field(default=0.4, ge=0.0, le=1.0)
    salience: float = Field(default=0.4, ge=0.0, le=1.0)
    topics: list[str] = Field(default_factory=list)
    is_boundary_violation: bool = False
    summary: str = ""
