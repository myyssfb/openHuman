"""SurfacePlugin primitive: completely decouples output medium, style, and persona life from the core kernel."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from openhuman.core.events import AmbientContext, InteractionEvent
    from openhuman.core.identity import Identity
    from openhuman.core.modulator import ModulationDirective


@runtime_checkable
class SurfacePlugin(Protocol):
    """Renders medium-specific expression rules, personal life context, and output formatting."""

    name: str

    def evaluate_interest(self, event: InteractionEvent | None) -> list[str]:
        """Optional hook: return matched personal interest topics to modulate engagement level."""

    def render_sections(
        self,
        identity: Identity,
        directive: ModulationDirective,
        *,
        ambient: AmbientContext | None = None,
    ) -> list[str]:
        """Return medium/style prompt sections (personal life, voice samples, formatting rules)."""

    def output_contract(self, directive: ModulationDirective) -> str:
        """Return the <inner>/<reply> output format instructions tailored to this medium."""

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        """Optional post-generation filter/formatting hook for the spoken output."""

    def snapshot(self) -> dict[str, Any]:
        """Optional metadata snapshot."""
