"""Information Foraging (Oudeyer LP + Charnov MVT PatchTracker) & Scarce CommitmentQueue — PRD V1.2.1 §3.2.

Zero-LLM deterministic anti-Noisy-TV & scarce-commitment core:
1. PatchTracker[patch_id] (window W=5):
   - Boredom zone (redundancy >= 0.72) -> LP = 0.0
   - Noisy TV zone (redundancy < 0.20 and (coherence < 0.30 or k_zero_conv >= 2)) -> LP in [-0.80, -0.35]
   - True LP zone -> LP = clamp((1 - 0.6*redundancy) * coherence * 0.9, 0.05, 1.0)
   - Global average return g_env: EMA (alpha=0.20, init=0.20, clamped [0.10, 0.60])
   - MVT Retreat:
       * Noisy TV: 2 consecutive negative-LP steps -> noisy_tv_evasion, exponential cooldown 12h*2^min(3, strikes-1)
       * Boredom : 3 consecutive low-LP steps      -> boredom_retreat, 6h cooldown
     (All cooldowns anchored on lived_hours -> strictly frozen during Law D1 suspension gaps!)
2. CommitmentQueue (max_commitments = 3):
   - inertia_bonus = min(0.18, 0.06 * invested_steps)
   - When full (3 active), new candidate must beat weakest (priority + inertia_bonus) by >= +0.15 margin.
"""

from __future__ import annotations

import uuid
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.thalamus import estimate_structural_signal, jaccard_similarity, tokenize_for_gating


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


class PatchObservation(BaseModel):
    """Single step observation stored inside a PatchState sliding window (W=5)."""

    lived_hour: float
    summary: str = ""
    tokens: list[str] = Field(default_factory=list)
    redundancy: float = 0.0
    coherence: float = 0.0
    learning_progress: float = 0.0
    zone: str = "true_lp"


class PatchState(BaseModel):
    """Tracked information patch state for IFT + MVT foraging."""

    patch_id: str
    label: str = ""
    scent: float = Field(default=0.60, ge=0.0, le=1.0)
    history: list[PatchObservation] = Field(default_factory=list)
    consecutive_low_lp: int = 0
    consecutive_negative_lp: int = 0
    unlearnable_steps: int = 0
    zero_convergence_steps: int = 0
    noisy_strikes: int = 0
    cooldown_until_lived_hour: float = 0.0
    last_retreat_reason: str = ""
    total_visits: int = 0

    def is_cooling(self, current_lived_hour: float) -> bool:
        return current_lived_hour < self.cooldown_until_lived_hour

    def remaining_cooldown(self, current_lived_hour: float) -> float:
        return round(max(0.0, self.cooldown_until_lived_hour - current_lived_hour), 4)


class PatchEvaluation(BaseModel):
    """Deterministic result of observing one piece of content from an information patch."""

    patch_id: str
    redundancy: float
    coherence: float
    learning_progress: float
    zone: str  # "true_lp" | "boredom" | "noisy_tv"
    g_env_before: float
    g_env_after: float
    retreated: bool = False
    retreat_reason: str = ""  # "noisy_tv_evasion" | "boredom_retreat" | ""
    cooldown_hours: float = 0.0
    cooldown_until_lived_hour: float = 0.0
    noisy_strikes: int = 0
    released_commitment_ids: list[str] = Field(default_factory=list)


class PatchTracker:
    """Tracks information patches using Oudeyer LP & Charnov MVT with exponential Noisy-TV backoff."""

    WINDOW_SIZE = 5
    EMA_ALPHA = 0.20
    G_ENV_INIT = 0.20
    G_ENV_MIN = 0.10
    G_ENV_MAX = 0.60
    BOREDOM_REDUNDANCY_THRESHOLD = 0.72
    NOISY_TV_REDUNDANCY_CEILING = 0.20
    NOISY_TV_COHERENCE_CEILING = 0.30
    COMMITMENT_INERTIA_BUFFER = 0.05
    NOISY_TV_RETREAT_STEPS = 2
    BOREDOM_RETREAT_STEPS = 3
    NOISY_TV_BASE_COOLDOWN_HOURS = 12.0
    BOREDOM_COOLDOWN_HOURS = 6.0

    def __init__(self, *, g_env: float = G_ENV_INIT) -> None:
        self.g_env: float = _clamp(g_env, self.G_ENV_MIN, self.G_ENV_MAX)
        self.patches: dict[str, PatchState] = {}

    def register_patch(
        self,
        patch_id: str,
        *,
        label: str = "",
        initial_scent: float = 0.60,
    ) -> PatchState:
        key = patch_id.strip()
        if key not in self.patches:
            self.patches[key] = PatchState(
                patch_id=key,
                label=label or key,
                scent=_clamp(initial_scent, 0.05, 1.0),
            )
        else:
            if label:
                self.patches[key].label = label
        return self.patches[key]

    def get_patch(self, patch_id: str) -> PatchState | None:
        return self.patches.get(patch_id.strip())

    def has_explorable_patch(self, current_lived_hour: float) -> bool:
        return any(not p.is_cooling(current_lived_hour) for p in self.patches.values())

    def best_explorable_patch(self, current_lived_hour: float) -> PatchState | None:
        candidates = [p for p in self.patches.values() if not p.is_cooling(current_lived_hour)]
        if not candidates:
            return None
        candidates.sort(key=lambda p: (-p.scent, p.total_visits, p.patch_id))
        return candidates[0]

    def observe(
        self,
        patch_id: str,
        text: str,
        current_lived_hour: float,
        *,
        has_active_commitment: bool = False,
        metadata: dict[str, Any] | None = None,
        label: str = "",
    ) -> PatchEvaluation:
        """Compute 3-zone LP, update global g_env EMA, and evaluate Charnov MVT retreat rules."""
        patch = self.register_patch(patch_id, label=label)
        meta = metadata or {}
        tokens = tokenize_for_gating(text)

        # 1) Redundancy against recent W=5 patch history
        if "redundancy" in meta:
            redundancy = _clamp(float(meta["redundancy"]), 0.0, 1.0)
        elif not patch.history:
            redundancy = 0.0
        else:
            redundancy = max(jaccard_similarity(tokens, set(obs.tokens)) for obs in patch.history)

        # 2) Structural coherence (reuses deterministic structural estimator)
        if "coherence" in meta:
            coherence = _clamp(float(meta["coherence"]), 0.0, 1.0)
        else:
            coherence = estimate_structural_signal(text, meta)

        # Conceptual convergence tracking across steps within this patch
        if patch.history and redundancy < self.NOISY_TV_REDUNDANCY_CEILING:
            prior_union: set[str] = set()
            for obs in patch.history:
                prior_union.update(obs.tokens)
            shared_concepts = len(tokens & prior_union)
            if shared_concepts == 0 and coherence < 0.45:
                patch.zero_convergence_steps += 1
            else:
                patch.zero_convergence_steps = 0
        else:
            patch.zero_convergence_steps = 0

        # 3) Exact §3.2.2 3-zone Learning Progress (LP in [-1, +1])
        if redundancy >= self.BOREDOM_REDUNDANCY_THRESHOLD:
            zone = "boredom"
            lp = 0.0
            patch.unlearnable_steps = 0
        elif redundancy < self.NOISY_TV_REDUNDANCY_CEILING and (
            coherence < self.NOISY_TV_COHERENCE_CEILING or patch.zero_convergence_steps >= 2
        ):
            zone = "noisy_tv"
            patch.unlearnable_steps += 1
            lp = -_clamp(0.35 + 0.15 * min(3, patch.unlearnable_steps), 0.35, 0.80)
        else:
            zone = "true_lp"
            patch.unlearnable_steps = 0
            lp = _clamp((1.0 - 0.6 * redundancy) * coherence * 0.9, 0.05, 1.0)

        lp = round(lp, 4)
        redundancy = round(redundancy, 4)
        coherence = round(coherence, 4)

        # 4) Compare against g_env - b_inertia BEFORE updating g_env
        g_env_before = round(self.g_env, 4)
        b_inertia = self.COMMITMENT_INERTIA_BUFFER if has_active_commitment else 0.0
        mvt_floor = g_env_before - b_inertia

        if lp < 0.0:
            patch.consecutive_negative_lp += 1
            patch.consecutive_low_lp += 1
        elif lp < mvt_floor:
            patch.consecutive_negative_lp = 0
            patch.consecutive_low_lp += 1
        else:
            patch.consecutive_negative_lp = 0
            patch.consecutive_low_lp = 0

        # 5) Update global EMA g_env in [0.10, 0.60]
        self.g_env = round(
            _clamp((1.0 - self.EMA_ALPHA) * self.g_env + self.EMA_ALPHA * lp, self.G_ENV_MIN, self.G_ENV_MAX),
            4,
        )

        # 6) Update patch information scent & window W=5
        if zone == "true_lp":
            patch.scent = round(_clamp(0.60 * patch.scent + 0.40 * lp, 0.10, 1.0), 4)
        elif zone == "boredom":
            patch.scent = round(_clamp(patch.scent * 0.55, 0.05, 1.0), 4)
        else:  # noisy_tv
            patch.scent = round(_clamp(patch.scent * 0.35, 0.05, 1.0), 4)

        patch.total_visits += 1
        patch.history.append(
            PatchObservation(
                lived_hour=round(current_lived_hour, 4),
                summary=text.strip()[:120],
                tokens=sorted(tokens)[:48],
                redundancy=redundancy,
                coherence=coherence,
                learning_progress=lp,
                zone=zone,
            )
        )
        if len(patch.history) > self.WINDOW_SIZE:
            patch.history = patch.history[-self.WINDOW_SIZE :]

        # 7) Charnov MVT Retreat & Exponential Backoff (§3.2.2)
        retreated = False
        retreat_reason = ""
        cooldown_hours = 0.0

        if patch.consecutive_negative_lp >= self.NOISY_TV_RETREAT_STEPS:
            patch.noisy_strikes += 1
            cooldown_hours = self.NOISY_TV_BASE_COOLDOWN_HOURS * (2 ** min(3, patch.noisy_strikes - 1))
            patch.cooldown_until_lived_hour = round(current_lived_hour + cooldown_hours, 4)
            patch.last_retreat_reason = "noisy_tv_evasion"
            patch.consecutive_negative_lp = 0
            patch.consecutive_low_lp = 0
            patch.unlearnable_steps = 0
            patch.zero_convergence_steps = 0
            retreated = True
            retreat_reason = "noisy_tv_evasion"
        elif patch.consecutive_low_lp >= self.BOREDOM_RETREAT_STEPS:
            cooldown_hours = self.BOREDOM_COOLDOWN_HOURS
            patch.cooldown_until_lived_hour = round(current_lived_hour + cooldown_hours, 4)
            patch.last_retreat_reason = "boredom_retreat"
            patch.consecutive_low_lp = 0
            retreated = True
            retreat_reason = "boredom_retreat"

        return PatchEvaluation(
            patch_id=patch.patch_id,
            redundancy=redundancy,
            coherence=coherence,
            learning_progress=lp,
            zone=zone,
            g_env_before=g_env_before,
            g_env_after=self.g_env,
            retreated=retreated,
            retreat_reason=retreat_reason,
            cooldown_hours=cooldown_hours,
            cooldown_until_lived_hour=patch.cooldown_until_lived_hour,
            noisy_strikes=patch.noisy_strikes,
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "g_env": round(self.g_env, 4),
            "patches": {pid: p.model_dump() for pid, p in self.patches.items()},
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.g_env = _clamp(float(data.get("g_env", self.G_ENV_INIT)), self.G_ENV_MIN, self.G_ENV_MAX)
        self.patches = {}
        raw = data.get("patches", {})
        if isinstance(raw, dict):
            for pid, pdata in raw.items():
                if isinstance(pdata, dict):
                    pdata_copy = dict(pdata)
                    pdata_copy.setdefault("patch_id", pid)
                    self.patches[pid] = PatchState.model_validate(pdata_copy)


class ActiveCommitment(BaseModel):
    """Single scarce commitment item with inertia bonus (§3.2.3)."""

    id: str = Field(default_factory=lambda: f"cmt_{uuid.uuid4().hex[:8]}")
    topic: str
    kind: str = Field(default="explore", description="'explore' | 'create'")
    patch_id: str | None = None
    priority: float = Field(default=0.55, ge=0.0, le=1.0)
    invested_steps: int = Field(default=1, ge=0)
    last_touched_lived_hour: float = 0.0
    status: str = Field(default="active", description="'active' | 'completed' | 'abandoned'")

    @property
    def inertia_bonus(self) -> float:
        return round(min(0.18, 0.06 * self.invested_steps), 4)

    @property
    def effective_strength(self) -> float:
        return round(self.priority + self.inertia_bonus, 4)


class CommitmentQueue:
    """Scarce active commitment queue enforcing max_commitments=3 and +0.15 switching opportunity cost."""

    MAX_COMMITMENTS = 3
    SWITCH_MARGIN = 0.15

    def __init__(self, *, max_commitments: int = MAX_COMMITMENTS, switch_margin: float = SWITCH_MARGIN) -> None:
        self.max_commitments = max(1, int(max_commitments))
        self.switch_margin = max(0.0, float(switch_margin))
        self.active: list[ActiveCommitment] = []
        self.archived: list[ActiveCommitment] = []

    def active_topics(self) -> list[str]:
        return [c.topic for c in self.active if c.status == "active"]

    def active_patch_ids(self) -> set[str]:
        return {c.patch_id for c in self.active if c.status == "active" and c.patch_id}

    def has_patch(self, patch_id: str | None) -> bool:
        if not patch_id:
            return False
        return any(c.status == "active" and c.patch_id == patch_id for c in self.active)

    def propose(
        self,
        topic: str,
        *,
        kind: str = "explore",
        patch_id: str | None = None,
        scent: float = 0.60,
        current_lived_hour: float = 0.0,
        increment_step: bool = True,
    ) -> tuple[ActiveCommitment | None, ActiveCommitment | None]:
        """Attempt to open or reinforce a commitment. Returns (accepted_or_existing, replaced_abandoned)."""
        clean_topic = topic.strip()[:80]
        if not clean_topic:
            return None, None
        bounded_scent = round(_clamp(scent, 0.0, 1.0), 4)

        # Reinforce existing active commitment on the same topic or patch
        for existing in self.active:
            if existing.topic.lower() == clean_topic.lower() or (patch_id and existing.patch_id == patch_id):
                existing.priority = max(existing.priority, bounded_scent)
                if increment_step:
                    existing.invested_steps += 1
                existing.last_touched_lived_hour = round(current_lived_hour, 4)
                return existing, None

        if len(self.active) < self.max_commitments:
            item = ActiveCommitment(
                topic=clean_topic,
                kind=kind if kind in ("explore", "create") else "explore",
                patch_id=patch_id,
                priority=bounded_scent,
                invested_steps=1,
                last_touched_lived_hour=round(current_lived_hour, 4),
                status="active",
            )
            self.active.append(item)
            return item, None

        # Queue full: enforce real opportunity cost (+0.15 margin over weakest priority + inertia_bonus)
        weakest = min(self.active, key=lambda c: c.effective_strength)
        if bounded_scent >= round(weakest.effective_strength + self.switch_margin, 4):
            weakest.status = "abandoned"
            self.active.remove(weakest)
            self._archive(weakest)
            replacement = ActiveCommitment(
                topic=clean_topic,
                kind=kind if kind in ("explore", "create") else "explore",
                patch_id=patch_id,
                priority=bounded_scent,
                invested_steps=1,
                last_touched_lived_hour=round(current_lived_hour, 4),
                status="active",
            )
            self.active.append(replacement)
            return replacement, weakest

        return None, None

    def touch(self, commitment_id: str, current_lived_hour: float, *, increment_step: bool = True) -> ActiveCommitment | None:
        for item in self.active:
            if item.id == commitment_id:
                if increment_step:
                    item.invested_steps += 1
                item.last_touched_lived_hour = round(current_lived_hour, 4)
                return item
        return None

    def complete(self, commitment_id: str, current_lived_hour: float) -> ActiveCommitment | None:
        for item in list(self.active):
            if item.id == commitment_id:
                item.status = "completed"
                item.last_touched_lived_hour = round(current_lived_hour, 4)
                self.active.remove(item)
                self._archive(item)
                return item
        return None

    def release_by_patch(self, patch_id: str) -> list[str]:
        """Release dead-end commitments bound to a retreated/exhausted patch (§3.2.2)."""
        released: list[str] = []
        for item in list(self.active):
            if item.patch_id == patch_id:
                item.status = "abandoned"
                self.active.remove(item)
                self._archive(item)
                released.append(item.id)
        return released

    def best_continuable(
        self,
        patch_tracker: PatchTracker | None,
        current_lived_hour: float,
    ) -> ActiveCommitment | None:
        candidates: list[ActiveCommitment] = []
        for item in self.active:
            if item.status != "active":
                continue
            if item.patch_id and patch_tracker is not None:
                patch = patch_tracker.get_patch(item.patch_id)
                if patch is not None and patch.is_cooling(current_lived_hour):
                    continue
            candidates.append(item)
        if not candidates:
            return None
        candidates.sort(
            key=lambda c: (
                c.effective_strength + 0.05 * max(0.0, current_lived_hour - c.last_touched_lived_hour),
                c.invested_steps,
            ),
            reverse=True,
        )
        return candidates[0]

    def _archive(self, item: ActiveCommitment) -> None:
        self.archived.append(item)
        if len(self.archived) > 30:
            self.archived = self.archived[-30:]

    def snapshot(self) -> dict[str, Any]:
        return {
            "max_commitments": self.max_commitments,
            "switch_margin": self.switch_margin,
            "active": [c.model_dump() for c in self.active],
            "archived": [c.model_dump() for c in self.archived[-16:]],
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.max_commitments = max(1, int(data.get("max_commitments", self.MAX_COMMITMENTS)))
        self.switch_margin = max(0.0, float(data.get("switch_margin", self.SWITCH_MARGIN)))
        raw_active = data.get("active", [])
        self.active = [ActiveCommitment.model_validate(c) for c in raw_active if isinstance(c, dict)][
            : self.max_commitments
        ]
        raw_archived = data.get("archived", [])
        self.archived = [ActiveCommitment.model_validate(c) for c in raw_archived if isinstance(c, dict)][-30:]
