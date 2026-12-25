"""Pluggable State Bus: manages dynamic state dimensions without hardcoding domain logic."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from openhuman.core.events import InteractionEvent


class StateSignal(BaseModel):
    """Actionable cognitive/behavioral hint emitted by a state plugin to the Modulator."""

    plugin_name: str
    priority: float = Field(default=0.5, ge=0.0, le=1.0)
    focus_shift: str | None = None
    goal_boost: str | None = None
    tone_modifier: str | None = None
    restraint_hint: str | None = None
    summary: str


@runtime_checkable
class StatePlugin(Protocol):
    """Contract for any pluggable dynamic state dimension (mood, relationship, energy, etc.)."""

    name: str

    def tick(self, elapsed_hours: float) -> None:
        """Apply natural time decay / homeostatic drift over elapsed_hours."""

    def on_event(self, event: InteractionEvent) -> dict[str, float]:
        """Deterministically update internal values from an InteractionEvent and return deltas."""

    def emit_signals(self) -> list[StateSignal]:
        """Translate current internal values into readable signals for the Modulator."""

    def snapshot(self) -> dict[str, Any]:
        """Serialize current internal state."""

    def restore(self, data: dict[str, Any]) -> None:
        """Restore internal state from a previous snapshot."""


class StateBus:
    """Domain-agnostic registry and coordinator for pluggable StatePlugin instances."""

    def __init__(self, plugins: list[StatePlugin] | None = None) -> None:
        self._plugins: dict[str, StatePlugin] = {}
        for plugin in plugins or []:
            self.register(plugin)

    def register(self, plugin: StatePlugin) -> None:
        if plugin.name in self._plugins:
            raise ValueError(f"State plugin '{plugin.name}' is already registered.")
        self._plugins[plugin.name] = plugin

    def unregister(self, name: str) -> StatePlugin | None:
        return self._plugins.pop(name, None)

    def get(self, name: str) -> StatePlugin | None:
        return self._plugins.get(name)

    @property
    def plugin_names(self) -> list[str]:
        return list(self._plugins.keys())

    def tick(self, elapsed_hours: float) -> None:
        if elapsed_hours <= 0:
            return
        for plugin in self._plugins.values():
            plugin.tick(elapsed_hours)

    def apply_event(self, event: InteractionEvent) -> dict[str, dict[str, float]]:
        deltas: dict[str, dict[str, float]] = {}
        # Build primary + discounted secondary events so multi-intent utterances update all relevant plugins
        events_to_apply: list[InteractionEvent] = [event]
        for sec_type in event.secondary_events:
            if sec_type != event.event_type:
                events_to_apply.append(
                    InteractionEvent(
                        raw_text=event.raw_text,
                        event_type=sec_type,
                        intensity=round(event.intensity * 0.55, 4),
                        salience=event.salience,
                        topics=event.topics,
                        is_boundary_violation=False,
                        summary=event.summary,
                    )
                )

        for ev in events_to_apply:
            for name, plugin in self._plugins.items():
                plugin_delta = plugin.on_event(ev)
                if not plugin_delta:
                    continue
                bucket = deltas.setdefault(name, {})
                for k, v in plugin_delta.items():
                    bucket[k] = round(bucket.get(k, 0.0) + v, 4)
        return deltas

    def collect_signals(self) -> list[StateSignal]:
        signals: list[StateSignal] = []
        for plugin in self._plugins.values():
            signals.extend(plugin.emit_signals())
        signals.sort(key=lambda s: s.priority, reverse=True)
        return signals

    def snapshot(self) -> dict[str, dict[str, Any]]:
        return {name: plugin.snapshot() for name, plugin in self._plugins.items()}

    def restore(self, state_map: dict[str, dict[str, Any]]) -> None:
        for name, data in state_map.items():
            plugin = self._plugins.get(name)
            if plugin is not None:
                plugin.restore(data)
