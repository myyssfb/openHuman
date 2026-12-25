"""LLM provider and event classifier protocols."""

from __future__ import annotations

from typing import Literal, Protocol, runtime_checkable

from pydantic import BaseModel

from openhuman.core.events import InteractionEvent


class LLMMessage(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str


@runtime_checkable
class LLMProvider(Protocol):
    """Minimal provider-agnostic chat completion contract."""

    def generate(
        self,
        messages: list[LLMMessage],
        *,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> str:
        """Generate assistant response text from structured messages."""


@runtime_checkable
class EventClassifier(Protocol):
    """Perceptual frontend that classifies raw user text into a normalized InteractionEvent."""

    def classify(self, text: str) -> InteractionEvent:
        """Parse incoming text into a domain-neutral InteractionEvent."""
