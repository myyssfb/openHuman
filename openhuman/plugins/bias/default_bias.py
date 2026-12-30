"""DefaultMemoryBiasPlugin: converts recalled 4D-appraised lived memories into cognitive parameter shifts."""

from __future__ import annotations

from openhuman.core.events import CognitiveAppraisal
from openhuman.core.memory import MemoryItem, MemoryQueryResult
from openhuman.core.memory_bias import CognitiveShift


def _clamp_bias(value: float) -> float:
    return max(-0.5, min(0.5, round(value, 4)))


class DefaultMemoryBiasPlugin:
    """Translates historical autonomy threats, trust moments & open threads into real cognitive shifts."""

    name = "default_memory_bias"

    def compute_shift(
        self,
        appraisal: CognitiveAppraisal | None,
        core_memories: list[MemoryItem],
        recalled_memories: list[MemoryQueryResult],
    ) -> CognitiveShift:
        _ = (appraisal, core_memories)
        defense = 0.0
        trust = 0.0
        reflection = 0.0
        open_loops: list[str] = []

        for res in recalled_memories:
            item = res.item
            weight = res.retention * (0.55 * res.relevance + 0.45 * item.salience)
            app_meta = item.metadata.get("appraisal", {})
            threat = float(app_meta.get("autonomy_threat", 0.0)) if isinstance(app_meta, dict) else 0.0
            cong = float(app_meta.get("congruence", 0.0)) if isinstance(app_meta, dict) else 0.0
            lp = float(app_meta.get("learning_progress", 0.0)) if isinstance(app_meta, dict) else 0.0

            if threat >= 0.35:
                defense += 0.22 * threat * weight
                trust -= 0.12 * threat * weight
                reflection -= 0.08 * weight
            elif cong >= 0.25:
                trust += 0.12 * cong * weight
                defense -= 0.05 * weight

            if lp >= 0.25 and len(open_loops) < 3:
                open_loops.append(item.content[:72])

        defense = _clamp_bias(defense)
        trust = _clamp_bias(trust)
        reflection = _clamp_bias(reflection)

        parts: list[str] = []
        if defense >= 0.15:
            parts.append(f"过往越界/冲突经历使当前警觉偏高 (+{defense:.2f})")
        if trust >= 0.12:
            parts.append(f"过往正向经历形成信任缓冲 (+{trust:.2f})")
        elif trust <= -0.12:
            parts.append(f"过往失信经历拉低当前开放度 ({trust:.2f})")
        if open_loops:
            parts.append(f"亲历记忆中保留 {len(open_loops)} 条可继续探讨的线索")

        return CognitiveShift(
            defense_bias=defense,
            trust_bias=trust,
            reflection_bias=reflection,
            open_loops=open_loops,
            summary="；".join(parts),
        )
