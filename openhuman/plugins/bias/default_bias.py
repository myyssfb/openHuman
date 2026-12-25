"""DefaultMemoryBiasPlugin: converts recalled historical memories into cognitive parameter shifts."""

from __future__ import annotations

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.memory import MemoryItem, MemoryQueryResult
from openhuman.core.memory_bias import CognitiveShift


def _clamp_bias(value: float) -> float:
    return max(-0.5, min(0.5, round(value, 4)))


class DefaultMemoryBiasPlugin:
    """Translates recent conflict/trust history & unresolved threads into real cognitive shifts."""

    name = "default_memory_bias"

    def compute_shift(
        self,
        event: InteractionEvent | None,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
    ) -> CognitiveShift:
        defense = 0.0
        trust = 0.0
        reflection = 0.0
        open_loops: list[str] = []

        for res in recalled_memories:
            item = res.item
            weight = res.retention * (0.55 * res.relevance + 0.45 * item.salience)
            ev_type = str(item.metadata.get("event_type", ""))
            tags = set(item.tags)

            if ev_type in (EventType.PROVOCATION.value, EventType.BOUNDARY_PUSH.value) or tags & {
                EventType.PROVOCATION.value,
                EventType.BOUNDARY_PUSH.value,
            }:
                defense += 0.18 * weight
                trust -= 0.10 * weight
                reflection -= 0.08 * weight
            elif ev_type in (EventType.AFFIRMATION.value, EventType.APOLOGY_REPAIR.value) or tags & {
                EventType.AFFIRMATION.value,
                EventType.APOLOGY_REPAIR.value,
            }:
                trust += 0.12 * weight
                defense -= 0.06 * weight
            elif ev_type == EventType.EMOTIONAL_DISCLOSURE.value:
                trust += 0.06 * weight
                if len(open_loops) < 3:
                    open_loops.append(item.content[:70])

            if ev_type == EventType.TASK_REQUEST.value and len(open_loops) < 3:
                open_loops.append(item.content[:70])

        defense = _clamp_bias(defense)
        trust = _clamp_bias(trust)
        reflection = _clamp_bias(reflection)

        parts: list[str] = []
        if defense >= 0.15:
            parts.append(f"过往摩擦使当前警觉/防备偏高 (+{defense:.2f})")
        if trust >= 0.12:
            parts.append(f"过往正向相处积累了信任缓冲 (+{trust:.2f})")
        elif trust <= -0.12:
            parts.append(f"过往失信/冲突压低了当前信任 ({trust:.2f})")
        if open_loops:
            parts.append(f"记忆中存在 {len(open_loops)} 条可延续的未闭合线索")

        return CognitiveShift(
            defense_bias=defense,
            trust_bias=trust,
            reflection_bias=reflection,
            open_loops=open_loops,
            summary="；".join(parts),
        )
