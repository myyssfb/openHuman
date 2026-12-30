"""SurfacePlugin primitive: pure medium-expression adapter (zero meatspace scripts, zero preset relationships)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Protocol, runtime_checkable

if TYPE_CHECKING:
    from openhuman.core.events import DigitalContext
    from openhuman.core.identity import Identity
    from openhuman.core.modulator import ModulationDirective


@runtime_checkable
class SurfacePlugin(Protocol):
    """Renders medium-specific formatting & rhythm rules without injecting fictional personal scripts."""

    name: str

    def render_sections(
        self,
        identity: Identity,
        directive: ModulationDirective,
        *,
        digital_context: DigitalContext | None = None,
    ) -> list[str]:
        """Return medium-specific formatting/pacing sections (pure expression medium only)."""

    def output_contract(
        self,
        directive: ModulationDirective,
        *,
        prelinguistic_silent: bool = False,
    ) -> str:
        """Return the output format instructions (respects §4.3.3 pre-linguistic silence)."""

    def postprocess_reply(self, reply: str, directive: ModulationDirective) -> str:
        """Optional post-generation formatting hook."""

    def snapshot(self) -> dict[str, Any]:
        """Serializable metadata snapshot."""
