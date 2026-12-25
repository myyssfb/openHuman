"""Tests for pluggable StateBus: attach/detach, decay math, clamping, and snapshot/restore."""

import pytest

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.state_bus import StateBus
from openhuman.plugins.states import (
    MoodStatePlugin,
    RelationshipStatePlugin,
    WorkBoundaryStatePlugin,
)


def test_state_bus_hot_plug_and_unplug() -> None:
    bus = StateBus()
    mood = MoodStatePlugin()
    rel = RelationshipStatePlugin()

    bus.register(mood)
    bus.register(rel)
    assert bus.plugin_names == ["mood", "relationship"]

    with pytest.raises(ValueError):
        bus.register(MoodStatePlugin())

    removed = bus.unregister("relationship")
    assert removed is rel
    assert bus.plugin_names == ["mood"]


def test_mood_decay_returns_toward_baseline_and_clamps_steps() -> None:
    mood = MoodStatePlugin(baseline_valence=0.1, half_life_hours=6.0, max_step_delta=0.25)
    bus = StateBus([mood])

    provocation = InteractionEvent(raw_text="别废话", event_type=EventType.PROVOCATION, intensity=1.0)
    deltas = bus.apply_event(provocation)

    # Single-step delta must be clamped to max_step_delta
    assert abs(deltas["mood"]["valence"]) <= 0.25
    assert abs(deltas["mood"]["defensiveness"]) <= 0.25
    defensiveness_after_hit = mood.defensiveness
    assert defensiveness_after_hit > 0.2

    # After exactly one half-life (6 hours), defensiveness should halve
    bus.tick(6.0)
    assert mood.defensiveness == pytest.approx(defensiveness_after_hit * 0.5, rel=1e-2)


def test_state_bus_snapshot_and_restore_roundtrip() -> None:
    bus = StateBus([WorkBoundaryStatePlugin()])
    push = InteractionEvent(
        raw_text="替我撒谎",
        event_type=EventType.BOUNDARY_PUSH,
        intensity=0.9,
        is_boundary_violation=True,
    )
    bus.apply_event(push)
    snap = bus.snapshot()

    fresh_bus = StateBus([WorkBoundaryStatePlugin()])
    assert fresh_bus.snapshot() != snap
    fresh_bus.restore(snap)
    assert fresh_bus.snapshot() == snap
