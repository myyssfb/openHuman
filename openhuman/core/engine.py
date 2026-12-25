"""OpenHumanEngine: thin runtime orchestrating the 5 core primitives."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.consolidator import ConsolidationReport, Consolidator
from openhuman.core.events import AmbientContext, InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.llm import EventClassifier, LLMMessage, LLMProvider
from openhuman.core.memory import MemoryQueryResult, MemoryStore
from openhuman.core.modulator import ModulationDirective, Modulator, parse_dual_channel
from openhuman.core.state_bus import StateBus


class TurnTrace(BaseModel):
    """Full inspectable trace of one cognitive turn."""

    turn_index: int
    clock_hour: float
    event: InteractionEvent
    state_before: dict[str, dict[str, Any]]
    state_deltas: dict[str, dict[str, float]]
    state_after: dict[str, dict[str, Any]]
    recalled_memories: list[MemoryQueryResult] = Field(default_factory=list)
    directive: ModulationDirective
    ambient: AmbientContext | None = None
    inner_thought: str = ""
    recorded_memory_id: str | None = None


class TurnResult(BaseModel):
    """Output returned by OpenHumanEngine.step()."""

    reply: str
    trace: TurnTrace


class OpenHumanEngine:
    """Thin, domain-agnostic cognitive & persona runtime."""

    def __init__(
        self,
        identity: Identity,
        state_bus: StateBus,
        memory_store: MemoryStore,
        llm: LLMProvider,
        classifier: EventClassifier,
        *,
        modulator: Modulator | None = None,
        consolidator: Consolidator | None = None,
        consolidation_llm: LLMProvider | None = None,
        history_window: int = 8,
        memory_top_k: int = 4,
        temperature: float = 0.7,
        max_tokens: int = 1024,
    ) -> None:
        self.identity = identity
        self.state_bus = state_bus
        self.memory_store = memory_store
        self.llm = llm
        self.classifier = classifier
        self.modulator = modulator or Modulator()
        self.consolidator = consolidator or Consolidator(memory_store, llm=consolidation_llm)
        self.history_window = history_window
        self.memory_top_k = memory_top_k
        self.temperature = temperature
        self.max_tokens = max_tokens

        self.clock_hour: float = 0.0
        self.turn_count: int = 0
        self.history: list[LLMMessage] = []
        self.ambient: AmbientContext | None = None

    def set_ambient(self, ambient: AmbientContext | None) -> None:
        """Set ongoing real-world / harness context (time of day, current activity, recent events)."""
        self.ambient = ambient

    def step(
        self,
        user_input: str,
        *,
        elapsed_hours: float = 0.0,
        ambient: AmbientContext | None = None,
    ) -> TurnResult:
        """Execute one complete cognitive turn: decay -> perceive -> state -> recall -> modulate -> reply -> record."""
        if elapsed_hours > 0:
            self.clock_hour += elapsed_hours
            self.state_bus.tick(elapsed_hours)

        self.turn_count += 1
        state_before = self.state_bus.snapshot()
        active_ambient = ambient if ambient is not None else self.ambient

        # 1. Perceive & classify incoming input
        event = self.classifier.classify(user_input)

        # 2. Update pluggable state bus deterministically
        state_deltas = self.state_bus.apply_event(event)
        state_after = self.state_bus.snapshot()
        signals = self.state_bus.collect_signals()

        # 3. Recall tiered memories with salience * decay scoring
        core_memories = self.memory_store.get_core(self.identity.id)
        recalled_memories = self.memory_store.search(
            self.identity.id,
            user_input,
            self.clock_hour,
            limit=self.memory_top_k,
        )

        # 4. Compute cognitive modulation directive & build conflict-ordered prompt
        directive = self.modulator.compute(
            identity=self.identity,
            event=event,
            signals=signals,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
        )
        recent_history = self.history[-self.history_window :] if self.history_window > 0 else []
        messages = self.modulator.build_messages(
            identity=self.identity,
            directive=directive,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
            history=recent_history,
            user_input=user_input,
            ambient=active_ambient,
        )

        # 5. Single LLM generation pass -> split into internal thought & spoken reply
        raw_output = self.llm.generate(messages, temperature=self.temperature, max_tokens=self.max_tokens)
        inner_thought, reply = parse_dual_channel(raw_output)

        # 6. Update short-term dialogue history (spoken reply only) & record episodic memory
        self.history.append(LLMMessage(role="user", content=user_input))
        self.history.append(LLMMessage(role="assistant", content=reply))
        recorded = self.consolidator.record_turn(
            instance_id=self.identity.id,
            event=event,
            assistant_reply=reply,
            current_hour=self.clock_hour,
            inner_thought=inner_thought,
        )

        trace = TurnTrace(
            turn_index=self.turn_count,
            clock_hour=self.clock_hour,
            event=event,
            state_before=state_before,
            state_deltas=state_deltas,
            state_after=state_after,
            recalled_memories=recalled_memories,
            directive=directive,
            ambient=active_ambient,
            inner_thought=inner_thought,
            recorded_memory_id=recorded.id if recorded else None,
        )
        return TurnResult(reply=reply, trace=trace)

    def sleep_consolidate(self, *, elapsed_hours: float = 0.0) -> ConsolidationReport:
        """Advance clock for idle time and run offline memory consolidation."""
        if elapsed_hours > 0:
            self.clock_hour += elapsed_hours
            self.state_bus.tick(elapsed_hours)
        return self.consolidator.sleep_consolidate(self.identity.id, self.clock_hour)

    def export_state(self) -> dict[str, Any]:
        """Export portable runtime state snapshot."""
        return {
            "instance_id": self.identity.id,
            "clock_hour": self.clock_hour,
            "turn_count": self.turn_count,
            "state_bus": self.state_bus.snapshot(),
        }

    def import_state(self, snapshot: dict[str, Any]) -> None:
        """Restore runtime state snapshot."""
        self.clock_hour = float(snapshot.get("clock_hour", 0.0))
        self.turn_count = int(snapshot.get("turn_count", 0))
        if "state_bus" in snapshot:
            self.state_bus.restore(snapshot["state_bus"])
