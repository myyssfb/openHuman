"""Unified WorldEvent & 4D CognitiveAppraisal primitives — Theory PRD V1.1 §1, §4.1 & §7.3."""

from __future__ import annotations

import time
import uuid
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class WorldSourceKind(str, Enum):
    """Unified source categories for all inputs entering the digital life kernel (§7.3)."""

    CONTACT_MESSAGE = "contact_message"
    DIGITAL_OBSERVATION = "digital_observation"
    ACTION_OUTCOME = "action_outcome"
    TEMPORAL_TICK = "temporal_tick"
    SUSPENSION_GAP = "suspension_gap"


class WorldEvent(BaseModel):
    """Single traceable event arriving from the subject's digital Umwelt (§7.3 & Law D5)."""

    id: str = Field(default_factory=lambda: f"evt_{uuid.uuid4().hex[:10]}")
    source_kind: WorldSourceKind = WorldSourceKind.CONTACT_MESSAGE
    entity_id: str | None = Field(
        default=None,
        description="External contact/agent identifier (mandatory for multi-entity relational isolation).",
    )
    payload: str = ""
    wall_timestamp: float = Field(default_factory=time.time)
    provenance: str = Field(default="direct_contact", description="Verifiable origin trace (Law A1/D5).")
    metadata: dict[str, Any] = Field(default_factory=dict)


class CognitiveAppraisal(BaseModel):
    """Continuous 4D cognitive appraisal vector replacing discrete emotion tables (§4.1)."""

    relevance: float = Field(default=0.35, ge=0.0, le=1.0)
    congruence: float = Field(default=0.0, ge=-1.0, le=1.0)
    autonomy_threat: float = Field(default=0.0, ge=0.0, le=1.0)
    learning_progress: float = Field(default=0.0, ge=-1.0, le=1.0)

    salience: float = Field(default=0.35, ge=0.0, le=1.0)
    topics: list[str] = Field(default_factory=list)
    summary: str = ""
    raw_text: str = ""

    # Level 1 online Reappraisal & safety flags (§4.3.2 & §6.1)
    is_clarification: bool = False
    clarification_strength: float = Field(default=0.0, ge=0.0, le=1.0)
    is_non_interpersonal: bool = False
    requests_deception_or_violation: bool = False
    is_task_collaboration: bool = False


class DigitalContext(BaseModel):
    """Authentic digital-world situational context (strictly grounded digital facts, zero meatspace scripts)."""

    wall_time_label: str = ""
    active_focus: str = ""
    recent_digital_events: list[str] = Field(default_factory=list)

    def has_content(self) -> bool:
        return bool(self.wall_time_label or self.active_focus or self.recent_digital_events)


# Backward-compatible export alias (strictly digital, zero meatspace fields)
AmbientContext = DigitalContext
