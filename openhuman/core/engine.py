"""OpenHumanEngine: thin endogenous cognitive runtime with step(), pulse(), hot-plugging, and persistence."""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.consolidator import ConsolidationReport, Consolidator
from openhuman.core.events import AmbientContext, EventType, InteractionEvent
from openhuman.core.identity import Identity
from openhuman.core.llm import EventClassifier, LLMMessage, LLMProvider
from openhuman.core.memory import MemoryQueryResult, MemoryStore, MemoryTier
from openhuman.core.memory_bias import CognitiveShift, MemoryBiasPlugin
from openhuman.core.modulator import ModulationDirective, Modulator, parse_dual_channel
from openhuman.core.state_bus import DriveImpulse, StateBus, StatePlugin
from openhuman.core.surface import SurfacePlugin


class TurnTrace(BaseModel):
    """Full inspectable trace of one reactive interaction turn."""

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


class PulseAction(str, Enum):
    """Autonomous decision produced during an idle heartbeat pulse()."""

    SILENT = "silent"      # Resting / no drive strong enough -> zero LLM call
    REFLECT = "reflect"    # Triggered offline sleep consolidation
    INITIATE = "initiate"  # Endogenous drive crossed threshold -> proactive thought/utterance


class PulseResult(BaseModel):
    """Output returned by OpenHumanEngine.pulse() (endogenous heartbeat without user input)."""

    action: PulseAction
    clock_hour: float
    reason: str
    drive: DriveImpulse | None = None
    inner_thought: str = ""
    content: str = ""
    prompt: str = ""
    consolidation: ConsolidationReport | None = None
    state_after: dict[str, dict[str, Any]] = Field(default_factory=dict)


class OpenHumanEngine:
    """Thin, domain-agnostic and medium-agnostic endogenous cognitive runtime."""

    def __init__(
        self,
        identity: Identity,
        state_bus: StateBus,
        memory_store: MemoryStore,
        llm: LLMProvider,
        classifier: EventClassifier,
        *,
        surface: SurfacePlugin | None = None,
        memory_bias: MemoryBiasPlugin | None = None,
        modulator: Modulator | None = None,
        consolidator: Consolidator | None = None,
        consolidation_llm: LLMProvider | None = None,
        history_window: int = 8,
        memory_top_k: int = 4,
        temperature: float = 0.7,
        max_tokens: int = 1024,
        auto_persist: bool = False,
        initiate_urgency_threshold: float = 0.65,
    ) -> None:
        from openhuman.plugins.bias import DefaultMemoryBiasPlugin
        from openhuman.plugins.surfaces import NeutralSurface

        self.identity = identity
        self.state_bus = state_bus
        self.memory_store = memory_store
        self.llm = llm
        self.classifier = classifier
        self.surface: SurfacePlugin = surface or NeutralSurface()
        self.memory_bias: MemoryBiasPlugin = memory_bias or DefaultMemoryBiasPlugin()
        self.modulator = modulator or Modulator()
        self.consolidator = consolidator or Consolidator(memory_store, llm=consolidation_llm)
        self.history_window = history_window
        self.memory_top_k = memory_top_k
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.auto_persist = auto_persist
        self.initiate_urgency_threshold = initiate_urgency_threshold

        self.clock_hour: float = 0.0
        self.turn_count: int = 0
        self.history: list[LLMMessage] = []
        self.ambient: AmbientContext | None = None
        self._last_consolidation_hour: float = 0.0
        self._last_event: InteractionEvent | None = None

    # --- Runtime hot-plugging (DSH-style plugin ergonomics) ---

    def use(self, plugin: Any) -> None:
        """Hot-plug a StatePlugin, SurfacePlugin, or MemoryBiasPlugin at runtime."""
        if isinstance(plugin, StatePlugin):
            self.state_bus.register(plugin)
        elif isinstance(plugin, SurfacePlugin):
            self.surface = plugin
        elif isinstance(plugin, MemoryBiasPlugin):
            self.memory_bias = plugin
        else:
            raise TypeError(f"Unsupported plugin type: {type(plugin).__name__}")

    def unplug(self, state_plugin_name: str) -> StatePlugin | None:
        """Detach a mounted StatePlugin by name."""
        return self.state_bus.unregister(state_plugin_name)

    def set_ambient(self, ambient: AmbientContext | None) -> None:
        """Set ongoing real-world / host-harness context (time of day, activity, recent events)."""
        self.ambient = ambient

    # --- Loop 1: Reactive interaction step ---

    def step(
        self,
        user_input: str,
        *,
        elapsed_hours: float = 0.0,
        ambient: AmbientContext | None = None,
    ) -> TurnResult:
        """Execute one reactive cognitive turn."""
        if elapsed_hours > 0:
            self.clock_hour += elapsed_hours
            self.state_bus.tick(elapsed_hours)

        self.turn_count += 1
        state_before = self.state_bus.snapshot()
        active_ambient = ambient if ambient is not None else self.ambient

        # 1. Perceive & classify incoming input
        event = self.classifier.classify(user_input)
        self._last_event = event

        # 2. Update pluggable state bus deterministically
        state_deltas = self.state_bus.apply_event(event)
        state_after = self.state_bus.snapshot()
        signals = self.state_bus.collect_signals()

        # 3. Recall tiered memories + compute structured Memory -> Cognitive Bias shifts
        core_memories = self.memory_store.get_core(self.identity.id)
        recalled_memories = self.memory_store.search(
            self.identity.id,
            user_input,
            self.clock_hour,
            limit=self.memory_top_k,
        )
        memory_shift: CognitiveShift = self.memory_bias.compute_shift(event, core_memories, recalled_memories)
        interest_matched = self.surface.evaluate_interest(event)

        # 4. Compute pure cognitive directive & assemble prompt via SurfacePlugin
        directive = self.modulator.compute(
            identity=self.identity,
            event=event,
            signals=signals,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
            memory_shift=memory_shift,
            interest_matched=interest_matched,
        )
        recent_history = self.history[-self.history_window :] if self.history_window > 0 else []
        messages = self.modulator.build_messages(
            identity=self.identity,
            directive=directive,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
            history=recent_history,
            user_input=user_input,
            surface=self.surface,
            ambient=active_ambient,
        )

        # 5. Single LLM generation pass -> split internal thought & spoken reply -> surface postprocess
        raw_output = self.llm.generate(messages, temperature=self.temperature, max_tokens=self.max_tokens)
        inner_thought, reply = parse_dual_channel(raw_output)
        reply = self.surface.postprocess_reply(reply, directive)

        # 6. Update short-term history & record episodic memory
        self.history.append(LLMMessage(role="user", content=user_input))
        self.history.append(LLMMessage(role="assistant", content=reply))
        recorded = self.consolidator.record_turn(
            instance_id=self.identity.id,
            event=event,
            assistant_reply=reply,
            current_hour=self.clock_hour,
            inner_thought=inner_thought,
        )

        if self.auto_persist:
            self.save()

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

    # --- Loop 1B: Sidecar mode (for external real-time voice / game / multimodal hosts) ---

    def observe(
        self,
        user_input: str,
        assistant_reply: str = "",
        *,
        elapsed_hours: float = 0.0,
        ambient: AmbientContext | None = None,
        inner_thought: str = "",
    ) -> TurnTrace:
        """Ingest an externally generated interaction turn without invoking the generation LLM.

        Designed for real-time voice / multimodal / game hosts where an external hot-path model
        speaks directly while openHuman runs as an asynchronous endogenous mind sidecar.
        """
        if elapsed_hours > 0:
            self.clock_hour += elapsed_hours
            self.state_bus.tick(elapsed_hours)

        self.turn_count += 1
        state_before = self.state_bus.snapshot()
        active_ambient = ambient if ambient is not None else self.ambient

        event = self.classifier.classify(user_input)
        self._last_event = event

        state_deltas = self.state_bus.apply_event(event)
        state_after = self.state_bus.snapshot()
        signals = self.state_bus.collect_signals()

        core_memories = self.memory_store.get_core(self.identity.id)
        recalled_memories = self.memory_store.search(
            self.identity.id,
            user_input,
            self.clock_hour,
            limit=self.memory_top_k,
        )
        memory_shift: CognitiveShift = self.memory_bias.compute_shift(event, core_memories, recalled_memories)
        interest_matched = self.surface.evaluate_interest(event)
        directive = self.modulator.compute(
            identity=self.identity,
            event=event,
            signals=signals,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
            memory_shift=memory_shift,
            interest_matched=interest_matched,
        )

        cleaned_user = user_input.strip()
        cleaned_reply = assistant_reply.strip()
        if cleaned_user:
            self.history.append(LLMMessage(role="user", content=cleaned_user))
        if cleaned_reply:
            self.history.append(LLMMessage(role="assistant", content=cleaned_reply))

        recorded = self.consolidator.record_turn(
            instance_id=self.identity.id,
            event=event,
            assistant_reply=cleaned_reply,
            current_hour=self.clock_hour,
            inner_thought=inner_thought,
        )

        if self.auto_persist:
            self.save()

        return TurnTrace(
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

    def render_system_context(
        self,
        *,
        query: str = "",
        ambient: AmbientContext | None = None,
        include_output_contract: bool = False,
    ) -> str:
        """Render current cognitive state, memories, and mounted surface as a live system prompt.

        External hosts (e.g., Qwen-Omni-Realtime, OpenAI Realtime, game engines) can push this
        string into session instructions on startup and after each observe() / pulse() update.
        """
        active_ambient = ambient if ambient is not None else self.ambient
        signals = self.state_bus.collect_signals()
        core_memories = self.memory_store.get_core(self.identity.id)

        effective_query = query.strip()
        if not effective_query:
            for msg in reversed(self.history):
                if msg.role == "user" and msg.content.strip():
                    effective_query = msg.content.strip()
                    break

        recalled_memories: list[MemoryQueryResult]
        if effective_query:
            recalled_memories = self.memory_store.search(
                self.identity.id,
                effective_query,
                self.clock_hour,
                limit=self.memory_top_k,
            )
        else:
            semantic_tail = self.memory_store.list_by_tier(self.identity.id, MemoryTier.SEMANTIC)[-self.memory_top_k :]
            recalled_memories = [
                MemoryQueryResult(item=m, score=m.salience, retention=1.0, relevance=0.5)
                for m in semantic_tail
            ]

        active_event = (
            self._last_event
            if (self._last_event is not None and not query.strip())
            else InteractionEvent(
                event_type=EventType.NEUTRAL,
                raw_text=effective_query,
                intensity=0.2,
                salience=0.2,
            )
        )
        memory_shift: CognitiveShift = self.memory_bias.compute_shift(active_event, core_memories, recalled_memories)
        interest_matched = self.surface.evaluate_interest(active_event)
        directive = self.modulator.compute(
            identity=self.identity,
            event=active_event,
            signals=signals,
            core_memories=core_memories,
            recalled_memories=recalled_memories,
            memory_shift=memory_shift,
            interest_matched=interest_matched,
        )

        direct_hint = (
            None
            if include_output_contract
            else "输出要求：直接自然表达对外回复，不要输出或念出任何 <inner>、<reply> 标签或内心旁白标记。"
        )
        return self.modulator.build_system_prompt(
            self.identity,
            directive,
            core_memories,
            recalled_memories,
            surface=self.surface,
            ambient=active_ambient,
            include_output_contract=include_output_contract,
            direct_output_hint=direct_hint,
        )

    # --- Loop 2: Endogenous autonomous heartbeat ---

    def pulse(
        self,
        elapsed_hours: float = 1.0,
        *,
        ambient: AmbientContext | None = None,
        generate: bool = True,
    ) -> PulseResult:
        """Advance internal clock without user input; decide SILENT, REFLECT, or INITIATE autonomously.

        Set ``generate=False`` in Sidecar mode so an external real-time voice/agent host can speak
        the initiation cue (``result.prompt``) directly without invoking a separate text LLM.
        """
        if elapsed_hours > 0:
            self.clock_hour += elapsed_hours
            self.state_bus.tick(elapsed_hours)
            if elapsed_hours >= 0.5:
                self._last_event = None

        active_ambient = ambient if ambient is not None else self.ambient
        drives = self.state_bus.collect_drives()
        top_drive = drives[0] if drives else None

        # Check if reflection/consolidation drive dominates (or long idle with unconsolidated episodes)
        episodic_count = len(self.memory_store.list_by_tier(self.identity.id, MemoryTier.EPISODIC))
        hours_since_reflect = self.clock_hour - self._last_consolidation_hour
        if (
            (top_drive and top_drive.action_hint == "reflect" and top_drive.urgency >= self.initiate_urgency_threshold)
            or (hours_since_reflect >= 18.0 and episodic_count >= 3 and (not top_drive or top_drive.urgency < 0.80))
        ):
            report = self.consolidator.sleep_consolidate(self.identity.id, self.clock_hour)
            self._last_consolidation_hour = self.clock_hour
            self.state_bus.notify_autonomous_action("reflect", top_drive)
            if self.auto_persist:
                self.save()
            return PulseResult(
                action=PulseAction.REFLECT,
                clock_hour=self.clock_hour,
                reason=top_drive.reason if top_drive and top_drive.action_hint == "reflect" else "Idle memory consolidation window reached.",
                drive=top_drive,
                consolidation=report,
                state_after=self.state_bus.snapshot(),
            )

        # Check if an endogenous drive crosses the autonomous initiation threshold
        if top_drive and top_drive.action_hint == "initiate" and top_drive.urgency >= self.initiate_urgency_threshold:
            signals = self.state_bus.collect_signals()
            core_memories = self.memory_store.get_core(self.identity.id)
            query = top_drive.topic_hint or top_drive.reason
            recalled = self.memory_store.search(
                self.identity.id,
                query,
                self.clock_hour,
                limit=self.memory_top_k,
            )
            memory_shift = self.memory_bias.compute_shift(None, core_memories, recalled)
            directive = self.modulator.compute_autonomous(
                identity=self.identity,
                drive=top_drive,
                signals=signals,
                core_memories=core_memories,
                recalled_memories=recalled,
                memory_shift=memory_shift,
            )
            open_loop_hint = (
                f" 你心里还记挂着未聊完的事：{'; '.join(memory_shift.open_loops[:2])}。"
                if memory_shift.open_loops
                else ""
            )
            auto_prompt = (
                f"[内部自主心跳触发 | 驱力={top_drive.drive_type} | 紧迫度={top_drive.urgency:.2f}] "
                f"原因：{top_drive.reason}。{open_loop_hint}"
                "现在没人对你说话，请你基于自己的内在驱力和当前状态，自然地主动发出一条消息或行动念头。"
            )
            if not generate:
                self.state_bus.notify_autonomous_action("initiate", top_drive)
                if self.auto_persist:
                    self.save()
                return PulseResult(
                    action=PulseAction.INITIATE,
                    clock_hour=self.clock_hour,
                    reason=top_drive.reason,
                    drive=top_drive,
                    prompt=auto_prompt,
                    state_after=self.state_bus.snapshot(),
                )
            recent_history = self.history[-self.history_window :] if self.history_window > 0 else []
            messages = self.modulator.build_messages(
                identity=self.identity,
                directive=directive,
                core_memories=core_memories,
                recalled_memories=recalled,
                history=recent_history,
                user_input="",
                surface=self.surface,
                ambient=active_ambient,
                autonomous_prompt=auto_prompt,
            )
            raw_output = self.llm.generate(messages, temperature=self.temperature, max_tokens=self.max_tokens)
            inner_thought, content = parse_dual_channel(raw_output)
            content = self.surface.postprocess_reply(content, directive)

            self.history.append(LLMMessage(role="assistant", content=content))
            self.state_bus.notify_autonomous_action("initiate", top_drive)
            if self.auto_persist:
                self.save()
            return PulseResult(
                action=PulseAction.INITIATE,
                clock_hour=self.clock_hour,
                reason=top_drive.reason,
                drive=top_drive,
                inner_thought=inner_thought,
                content=content,
                prompt=auto_prompt,
                state_after=self.state_bus.snapshot(),
            )

        # Otherwise remain genuinely silent (zero LLM call!)
        if self.auto_persist:
            self.save()
        return PulseResult(
            action=PulseAction.SILENT,
            clock_hour=self.clock_hour,
            reason=top_drive.reason if top_drive else "No drive crossed action threshold; staying quiet.",
            drive=top_drive,
            state_after=self.state_bus.snapshot(),
        )

    def sleep_consolidate(self, *, elapsed_hours: float = 0.0) -> ConsolidationReport:
        """Advance clock for idle time and run offline memory consolidation."""
        if elapsed_hours > 0:
            self.clock_hour += elapsed_hours
            self.state_bus.tick(elapsed_hours)
        report = self.consolidator.sleep_consolidate(self.identity.id, self.clock_hour)
        self._last_consolidation_hour = self.clock_hour
        if self.auto_persist:
            self.save()
        return report

    # --- Full state & history persistence ---

    def export_state(self) -> dict[str, Any]:
        """Export full portable runtime snapshot (clock, turns, state bus, ambient, dialogue history)."""
        return {
            "instance_id": self.identity.id,
            "clock_hour": self.clock_hour,
            "turn_count": self.turn_count,
            "last_consolidation_hour": self._last_consolidation_hour,
            "state_bus": self.state_bus.snapshot(),
            "ambient": self.ambient.model_dump() if self.ambient else None,
            "history": [m.model_dump() for m in self.history[-max(20, self.history_window * 2) :]],
        }

    def import_state(self, snapshot: dict[str, Any]) -> None:
        """Restore full runtime snapshot."""
        self.clock_hour = float(snapshot.get("clock_hour", 0.0))
        self.turn_count = int(snapshot.get("turn_count", 0))
        self._last_consolidation_hour = float(snapshot.get("last_consolidation_hour", 0.0))
        if "state_bus" in snapshot:
            self.state_bus.restore(snapshot["state_bus"])
        raw_ambient = snapshot.get("ambient")
        self.ambient = AmbientContext.model_validate(raw_ambient) if isinstance(raw_ambient, dict) else None
        raw_history = snapshot.get("history")
        if isinstance(raw_history, list):
            self.history = [LLMMessage.model_validate(m) for m in raw_history]

    def save(self) -> bool:
        """Persist full runtime state into memory_store if it supports runtime snapshots."""
        save_fn = getattr(self.memory_store, "save_runtime_state", None)
        if callable(save_fn):
            save_fn(self.identity.id, self.export_state())
            return True
        return False

    def load(self) -> bool:
        """Restore runtime state from memory_store if previously persisted."""
        load_fn = getattr(self.memory_store, "load_runtime_state", None)
        if callable(load_fn):
            snap = load_fn(self.identity.id)
            if snap:
                self.import_state(snap)
                return True
        return False
