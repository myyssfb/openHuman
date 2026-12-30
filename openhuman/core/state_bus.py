"""Pluggable Layer 4 State & Drive Bus + Ambivalence Tension — Theory PRD V1.2.1 §2, §3.2, §4 & §6."""

from __future__ import annotations

import inspect
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal, WorldEvent
from openhuman.core.identity import InnateTemperament
from openhuman.core.milieu import NeuromodulatoryField


class StateSignal(BaseModel):
    """Actionable cognitive/behavioral hint emitted by a Layer 4 state plugin to the Modulator."""

    plugin_name: str
    priority: float = Field(default=0.5, ge=0.0, le=1.0)
    focus_shift: str | None = None
    goal_boost: str | None = None
    tone_modifier: str | None = None
    restraint_hint: str | None = None
    summary: str


class DriveImpulse(BaseModel):
    """Endogenous motivation signal emitted during idle pulse() ticks (no user input required)."""

    plugin_name: str
    drive_type: str = Field(
        description="e.g. 'allostasis_rest', 'epistemic_curiosity', 'open_loop_tension', 'creative_expression', 'peer_connection'"
    )
    urgency: float = Field(default=0.0, ge=0.0, le=1.0)
    action_hint: str = Field(
        default="silent",
        description="'consolidate', 'explore', 'continue_loop', 'create', 'contact', or 'silent'",
    )
    reason: str
    topic_hint: str = ""
    target_entity_id: str | None = None
    patch_id: str | None = None
    commitment_id: str | None = None


class AmbivalenceState(BaseModel):
    """Quantified bidirectional drive conflict (Cacioppo & Berntson; Theory PRD V1.2.1 §3.2.3).

    Activated when top drive u1 >= theta_act, competing distinct-intent drive u2 >= 0.75 * u1,
    and (u1 - u2) <= 0.15 -> intensity = round(1 - (u1 - u2) / 0.15, 4).
    """

    primary: str
    primary_action: str
    competing: str
    competing_action: str
    primary_urgency: float = Field(ge=0.0, le=1.0)
    competing_urgency: float = Field(ge=0.0, le=1.0)
    intensity: float = Field(ge=0.0, le=1.0)
    summary: str = ""


def detect_ambivalence(drives: list[DriveImpulse], threshold: float) -> AmbivalenceState | None:
    """Detect competing drive ambivalence per exact PRD V1.2.1 §3.2.3 formula."""
    if len(drives) < 2:
        return None
    ordered = sorted(drives, key=lambda d: d.urgency, reverse=True)
    primary = ordered[0]
    u1 = primary.urgency
    if u1 < threshold:
        return None

    competing: DriveImpulse | None = None
    for cand in ordered[1:]:
        if cand.action_hint != primary.action_hint and cand.urgency > 0.0:
            competing = cand
            break
    if competing is None:
        return None

    u2 = competing.urgency
    gap = u1 - u2
    if u2 >= 0.75 * u1 and gap <= 0.15 + 1e-9:
        intensity = round(max(0.0, min(1.0, 1.0 - max(0.0, gap) / 0.15)), 4)
        return AmbivalenceState(
            primary=primary.drive_type,
            primary_action=primary.action_hint,
            competing=competing.drive_type,
            competing_action=competing.action_hint,
            primary_urgency=round(u1, 4),
            competing_urgency=round(u2, 4),
            intensity=intensity,
            summary=(
                f"驱力拉扯：{primary.drive_type}({u1:.2f}→{primary.action_hint}) "
                f"vs {competing.drive_type}({u2:.2f}→{competing.action_hint}) [张力={intensity:.2f}]"
            ),
        )
    return None


@runtime_checkable
class StatePlugin(Protocol):
    """Contract for any pluggable Layer 4 state/drive plugin."""

    name: str

    def tick_lived(
        self,
        elapsed_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Advance dynamics over actual lived process hours."""

    def on_suspension_gap(
        self,
        gap_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        """Apply Law D1 §2.1 suspension-gap rules (freeze core states / gamma_gap=0.50 phasic damping / wall-clock context_sync)."""

    def on_appraisal(
        self,
        event: WorldEvent,
        appraisal: CognitiveAppraisal,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
        event_seq: int = 0,
    ) -> dict[str, float]:
        """Update internal state deterministically from 4D CognitiveAppraisal and return numeric deltas."""

    def emit_signals(
        self,
        *,
        entity_id: str | None = None,
        milieu: NeuromodulatoryField | None = None,
    ) -> list[StateSignal]:
        """Translate current internal values into readable signals for the Modulator."""

    def snapshot(self) -> dict[str, Any]:
        """Serialize current internal state."""

    def restore(self, data: dict[str, Any]) -> None:
        """Restore internal state from a previous snapshot."""


class StateBus:
    """Domain-agnostic registry and coordinator for pluggable Layer 4 StatePlugin instances."""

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

    def tick_lived(
        self,
        elapsed_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        if elapsed_hours <= 0.0:
            return
        for plugin in self._plugins.values():
            plugin.tick_lived(elapsed_hours, milieu=milieu, temperament=temperament)

    def on_suspension_gap(
        self,
        gap_hours: float,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
    ) -> None:
        if gap_hours <= 0.0:
            return
        for plugin in self._plugins.values():
            plugin.on_suspension_gap(gap_hours, milieu=milieu, temperament=temperament)

    def apply_appraisal(
        self,
        event: WorldEvent,
        appraisal: CognitiveAppraisal,
        *,
        milieu: NeuromodulatoryField,
        temperament: InnateTemperament,
        event_seq: int = 0,
    ) -> dict[str, dict[str, float]]:
        deltas: dict[str, dict[str, float]] = {}
        for name, plugin in self._plugins.items():
            plugin_delta = plugin.on_appraisal(
                event,
                appraisal,
                milieu=milieu,
                temperament=temperament,
                event_seq=event_seq,
            )
            if plugin_delta:
                deltas[name] = {k: round(float(v), 4) for k, v in plugin_delta.items()}
        return deltas

    def collect_signals(
        self,
        *,
        entity_id: str | None = None,
        milieu: NeuromodulatoryField | None = None,
    ) -> list[StateSignal]:
        signals: list[StateSignal] = []
        for plugin in self._plugins.values():
            signals.extend(plugin.emit_signals(entity_id=entity_id, milieu=milieu))
        signals.sort(key=lambda s: s.priority, reverse=True)
        return signals

    def collect_drives(
        self,
        *,
        milieu: NeuromodulatoryField | None = None,
        active_entities: list[str] | None = None,
        drive_context: dict[str, Any] | None = None,
    ) -> list[DriveImpulse]:
        drives: list[DriveImpulse] = []
        for plugin in self._plugins.values():
            emit_fn = getattr(plugin, "emit_drives", None)
            if callable(emit_fn):
                sig = inspect.signature(emit_fn)
                if "drive_context" in sig.parameters:
                    drives.extend(
                        emit_fn(
                            milieu=milieu,
                            active_entities=active_entities,
                            drive_context=drive_context,
                        )
                    )
                else:
                    drives.extend(emit_fn(milieu=milieu, active_entities=active_entities))
        drives.sort(key=lambda d: d.urgency, reverse=True)
        return drives

    def notify_autonomous_action(self, action_type: str, drive: DriveImpulse | None = None) -> None:
        for plugin in self._plugins.values():
            hook = getattr(plugin, "on_autonomous_action", None)
            if callable(hook):
                hook(action_type, drive)

    def snapshot(self) -> dict[str, dict[str, Any]]:
        return {name: plugin.snapshot() for name, plugin in self._plugins.items()}

    def restore(self, state_map: dict[str, dict[str, Any]]) -> None:
        for name, data in state_map.items():
            plugin = self._plugins.get(name)
            if plugin is not None:
                plugin.restore(data)
