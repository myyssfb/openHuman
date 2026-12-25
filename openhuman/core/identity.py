"""Identity primitive: stable persona anchor with graduated mutability."""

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
        description="Higher values favor slower, deliberate reasoning over fast intuitive replies.",
    )
    conflict_tolerance: float = Field(default=0.5, ge=0.0, le=1.0)


class VoiceSample(BaseModel):
    """Positive expression schema anchor: how this person thinks internally vs what actually leaves their mouth."""

    situation: str
    inner: str
    reply: str


class PersonalLife(BaseModel):
    """Concrete lived background so the persona has its own ongoing life rather than existing in a vacuum."""

    daily_habits: list[str] = Field(default_factory=list)
    interests: list[str] = Field(default_factory=list)
    quirks: list[str] = Field(default_factory=list)
    recent_anecdotes: list[str] = Field(default_factory=list)


class ExpressionStyle(BaseModel):
    """Linguistic inertia, positive voice samples, speech warmth/particles, and defense mechanisms."""

    default_tone: str = Field(default="natural and clear")
    rhythm: str = Field(default="concise")
    warmth: float = Field(default=0.5, ge=0.0, le=1.0)
    speech_particles: list[str] = Field(default_factory=list)
    voice_samples: list[VoiceSample] = Field(default_factory=list)
    defense_mechanisms: list[str] = Field(default_factory=list)
    restraint_rules: list[str] = Field(default_factory=list)
    anti_patterns: list[str] = Field(default_factory=list)


class Identity(BaseModel):
    """Stable core identity. Changes only via explicit operator intent (graduated mutability)."""

    id: str
    name: str
    role: str
    essence: str = Field(description="Core statement of who this entity is.")
    core_values: list[str] = Field(default_factory=list, description="Non-negotiable principles.")
    hard_boundaries: list[str] = Field(default_factory=list, description="Absolute refusal boundaries.")
    cognitive_bias: CognitiveBias = Field(default_factory=CognitiveBias)
    expression_style: ExpressionStyle = Field(default_factory=ExpressionStyle)
    personal_life: PersonalLife = Field(default_factory=PersonalLife)
    default_goals: list[str] = Field(
        default_factory=list,
        description="Ordered default goal priorities when no stronger state overrides them.",
    )
    knowledge_scope: list[str] = Field(default_factory=list)
    conflict_hierarchy: list[str] = Field(
        default_factory=lambda: [
            "hard_boundaries",
            "core_values",
            "explicit_user_request",
            "active_state_signals",
            "expression_style",
            "retrieved_memories",
        ],
        description="Explicit precedence order inspired by Soul Protocol.",
    )
