"""EmergentInterestGraph (Phase 3 · Theory PRD V1.3 §5.2.2): Blank-Slate Interest Formation & Slow Fading.

Zero preset interests at birth:
- Topics grow strictly from real lived experiences with positive Learning Progress (LP >= 0.15) or
  high resonant congruence (congruence >= 0.25, relevance >= 0.45, LP >= 0.0):
    delta_a = clamp((0.14 * max(0, LP) + 0.09 * max(0, congruence)) * (1 - a)^0.7, 0, 0.18)
- Noisy TV immunity: LP < 0.0 produces STRICTLY 0 affinity growth;
- Promotion: affinity >= 0.30 and exposure_count >= 2 -> status = "active"
  (feeds back +0.10 top-down disinhibition into Layer 2 TRN ThalamicGate and L1 self-narrative);
- Sleep fading: untouched interests decay slowly over lived hours (half-life = 240h, strictly frozen on D1 gap),
  transitioning to status = "faded" when affinity < 0.15.
"""

from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, Field

_SYSTEM_INTEREST_TAGS = frozenset(
    {
        "contact_message",
        "digital_observation",
        "action_outcome",
        "temporal_tick",
        "suspension_gap",
        "autonomy_threat",
        "non_interpersonal_setback",
        "llm_distilled",
        "sleep_consolidation",
        "seed_constitution",
        "noise",
        "error",
    }
)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _is_valid_interest_topic(raw: str) -> bool:
    clean = raw.strip()
    if len(clean) < 2 or len(clean) > 48:
        return False
    low = clean.lower()
    if low in _SYSTEM_INTEREST_TAGS:
        return False
    if low.startswith(("entity:", "pattern:", "interest:", "patch_noise", "noise_")):
        return False
    # Reject pure digits or punctuation
    if all(not (ch.isalpha() or ("\u4e00" <= ch <= "\u9fff")) for ch in clean):
        return False
    return True


class InterestNode(BaseModel):
    """Single emergent interest node grown purely from lived digital experience."""

    topic: str
    affinity: float = Field(default=0.0, ge=0.0, le=1.0)
    total_positive_lp: float = Field(default=0.0, ge=0.0)
    exposure_count: int = Field(default=0, ge=0)
    first_seen_lived_hour: float = 0.0
    last_engaged_lived_hour: float = 0.0
    last_decay_lived_hour: float = 0.0
    status: str = Field(default="nascent", description="'nascent' | 'active' | 'faded'")


class EmergentInterestGraph:
    """Blank-slate emergent interest cluster graph (PRD V1.3 §5.2.2)."""

    ACTIVE_AFFINITY_THRESHOLD = 0.30
    ACTIVE_MIN_EXPOSURE = 2
    FADED_AFFINITY_THRESHOLD = 0.15
    FADE_HALF_LIFE_HOURS = 240.0
    MAX_STEP_GAIN = 0.18
    MAX_NODES = 64

    def __init__(self) -> None:
        self.nodes: dict[str, InterestNode] = {}

    def observe_experience(
        self,
        topics: list[str],
        *,
        learning_progress: float,
        congruence: float,
        relevance: float,
        current_lived_hour: float,
    ) -> list[InterestNode]:
        """Grow emergent interests from real lived experiences; strictly 0 growth on Noisy TV (LP < 0)."""
        # Noisy TV immunity: negative LP NEVER grows interest affinity
        if learning_progress < 0.0:
            return []

        qualifies = (learning_progress >= 0.15) or (
            congruence >= 0.25 and relevance >= 0.45 and learning_progress >= 0.0
        )
        if not qualifies:
            return []

        updated: list[InterestNode] = []
        seen_keys: set[str] = set()
        for raw_topic in topics:
            if not _is_valid_interest_topic(raw_topic):
                continue
            clean = raw_topic.strip()
            key = clean.lower()
            if key in seen_keys:
                continue
            seen_keys.add(key)

            node = self.nodes.get(key)
            if node is None:
                node = InterestNode(
                    topic=clean,
                    affinity=0.0,
                    total_positive_lp=0.0,
                    exposure_count=0,
                    first_seen_lived_hour=round(current_lived_hour, 4),
                    last_engaged_lived_hour=round(current_lived_hour, 4),
                    last_decay_lived_hour=round(current_lived_hour, 4),
                    status="nascent",
                )
                self.nodes[key] = node

            raw_gain = (0.14 * max(0.0, learning_progress) + 0.09 * max(0.0, congruence)) * (
                (1.0 - node.affinity) ** 0.7
            )
            delta_a = _clamp(raw_gain, 0.0, self.MAX_STEP_GAIN)
            node.affinity = round(_clamp(node.affinity + delta_a, 0.0, 1.0), 4)
            node.total_positive_lp = round(node.total_positive_lp + max(0.0, learning_progress), 4)
            node.exposure_count += 1
            node.last_engaged_lived_hour = round(current_lived_hour, 4)
            node.last_decay_lived_hour = round(current_lived_hour, 4)

            if node.affinity >= self.ACTIVE_AFFINITY_THRESHOLD and node.exposure_count >= self.ACTIVE_MIN_EXPOSURE:
                node.status = "active"
            elif node.status == "faded" and node.affinity >= self.FADED_AFFINITY_THRESHOLD:
                node.status = "nascent"

            updated.append(node)

        # Keep graph bounded cleanly without touching active interests
        if len(self.nodes) > self.MAX_NODES:
            ranked = sorted(
                self.nodes.items(),
                key=lambda kv: (kv[1].status == "active", kv[1].affinity, kv[1].last_engaged_lived_hour),
                reverse=True,
            )
            self.nodes = dict(ranked[: self.MAX_NODES])

        return updated

    def fade_during_sleep(self, current_lived_hour: float) -> list[str]:
        """Slowly fade untouched interests during offline sleep consolidation (T_fade=240h lived hours).
        Anchored strictly on lived_hours -> 100% frozen during Law D1 suspension gaps.
        """
        newly_faded: list[str] = []
        for node in self.nodes.values():
            anchor_hour = max(node.last_engaged_lived_hour, node.last_decay_lived_hour)
            dt = max(0.0, current_lived_hour - anchor_hour)
            if dt <= 0.0:
                continue
            decay = math.exp(-math.log(2.0) * dt / self.FADE_HALF_LIFE_HOURS)
            node.affinity = round(_clamp(node.affinity * decay, 0.0, 1.0), 4)
            node.last_decay_lived_hour = round(current_lived_hour, 4)
            if node.affinity < self.FADED_AFFINITY_THRESHOLD and node.status != "faded":
                node.status = "faded"
                newly_faded.append(node.topic)
        return newly_faded

    def active_nodes(self) -> list[InterestNode]:
        items = [n for n in self.nodes.values() if n.status == "active"]
        items.sort(key=lambda n: (n.affinity, n.exposure_count, n.topic), reverse=True)
        return items

    def active_topics(self) -> list[str]:
        return [n.topic for n in self.active_nodes()]

    def get(self, topic: str) -> InterestNode | None:
        return self.nodes.get(topic.strip().lower())

    def snapshot(self) -> dict[str, Any]:
        return {
            "nodes": {key: node.model_dump() for key, node in self.nodes.items()},
            "active_topics": self.active_topics(),
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.nodes = {}
        raw = data.get("nodes", {})
        if isinstance(raw, dict):
            for key, nd in raw.items():
                if isinstance(nd, dict):
                    node = InterestNode.model_validate(nd)
                    self.nodes[key.strip().lower()] = node
