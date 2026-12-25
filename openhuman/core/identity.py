"""Identity primitive: pure, domain-agnostic and medium-agnostic stable persona anchor."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CognitiveBias(BaseModel):
    """Default information-processing preferences (continuous 0.0 - 1.0)."""

    perception_focus: str = Field(
        default="balanced",
        description="Primary lens when reading input, e.g. 'facts_and_goals' or 'emotion_and_subtext'.",
    )
    emotional_sensitivity: float = Field(default=0.5, ge=0.0, le=1.0)
    reflection_threshold: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Higher values favor fast intuitive reactions; lower values trigger deliberate reflection sooner.",
    )
    conflict_tolerance: float = Field(default=0.5, ge=0.0, le=1.0)


class Identity(BaseModel):
    """Stable core identity. Medium-specific voice/life details belong in SurfacePlugin, not core."""

    id: str
    name: str
    role: str
    essence: str = Field(description="Core statement of who this entity is.")
    core_values: list[str] = Field(default_factory=list, description="Non-negotiable principles.")
    hard_boundaries: list[str] = Field(default_factory=list, description="Absolute refusal boundaries.")
    cognitive_bias: CognitiveBias = Field(default_factory=CognitiveBias)
    default_goals: list[str] = Field(
        default_factory=list,
        description="Ordered default goal priorities when no stronger state overrides them.",
    )
    knowledge_scope: list[str] = Field(default_factory=list)
    conflict_hierarchy: list[str] = Field(
        default_factory=lambda: [
            "hard_boundaries",
            "core_values",
            "active_state_signals",
            "memory_bias",
            "explicit_input",
            "retrieved_memories",
        ],
        description="Explicit precedence order inspired by Soul Protocol.",
    )
