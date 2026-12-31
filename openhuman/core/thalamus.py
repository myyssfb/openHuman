"""Layer 2 Thalamic Reticular Nucleus (TRN) Sensory Gating — Theory PRD V1.2.1 §2.2.

Zero-LLM deterministic salience gate positioned before Layer 4/5 cortical broadcast:
- Hard priority bypass: contact_message & immune alerts ALWAYS pass to BROADCAST;
- Brainstem bypass: suspension_gap & temporal_tick go straight to Layer 1 clock;
- Non-contact digital_observation & action_outcome are scored deterministically:
    * Near-duplicate suppression (similarity >= 0.85) clamps S_gate <= 0.10 (< min(theta_buffer)=0.15 -> DROP);
    * S_gate = clamp(0.45*structural_signal + 0.35*raw_novelty + 0.20*urgency_hint + top_down_bonus, 0, 1);
    * theta_broadcast = clamp(0.42 + 0.20*stress_load + 0.18*max(0, 0.55 - cognitive_energy) + 0.15*memory_pressure, 0.35, 0.85);
    * theta_buffer = clamp(theta_broadcast - 0.20, 0.15, 0.65);
    * S_gate < theta_buffer -> DROP (0 LLM, no memory)
    * theta_buffer <= S_gate < theta_broadcast -> BUFFER (0 LLM, update PatchTracker + low-weight ring buffer)
    * S_gate >= theta_broadcast -> BROADCAST (enter 4D appraisal & Global Workspace)
"""

from __future__ import annotations

import re
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.events import WorldEvent, WorldSourceKind
from openhuman.core.identity import StructuralAttentionPriors
from openhuman.core.milieu import NeuromodulatoryField

_ASCII_WORD_RE = re.compile(r"[a-z0-9_]{2,}", re.IGNORECASE)
_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")
_MIXED_ALNUM_NOISE_RE = re.compile(r"\b(?=[a-z0-9]*[a-z])(?=[a-z0-9]*[0-9])[a-z0-9]{5,}\b", re.IGNORECASE)
_REPEATED_CHAR_RE = re.compile(r"(.)\1{4,}")

_CAUSAL_STRUCTURAL_CUES = (
    "因为", "所以", "导致", "原因", "机制", "结构", "规律", "模型", "实验", "发现",
    "假设", "证伪", "反馈", "系统", "变化", "关系", "边界", "记忆", "学习", "笔记",
    "推导", "收敛", "误差", "原则", "结论", "观察", "分析",
    "because", "therefore", "causes", "mechanism", "structure", "pattern", "model",
    "experiment", "hypothesis", "feedback", "system", "memory", "learning", "evidence",
)
_URGENCY_CUES = (
    "失败", "报错", "异常", "证伪", "突破", "关键", "告警", "超限", "完成", "更新",
    "error", "failed", "failure", "alert", "critical", "breakthrough", "refuted", "completed",
)


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def tokenize_for_gating(text: str) -> set[str]:
    """Deterministic zero-dep tokenizer producing English words + CJK bigrams."""
    cleaned = text.strip().lower()
    if not cleaned:
        return set()
    tokens: set[str] = set(_ASCII_WORD_RE.findall(cleaned))
    for run in _CJK_RUN_RE.findall(cleaned):
        if len(run) == 1:
            tokens.add(run)
        else:
            for i in range(len(run) - 1):
                tokens.add(run[i : i + 2])
    return tokens


def jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def estimate_structural_signal(text: str, metadata: dict[str, Any] | None = None) -> float:
    """Zero-LLM deterministic estimate of structural/causal informativeness in [0, 1]."""
    meta = metadata or {}
    if "structural_signal" in meta:
        try:
            return round(_clamp(float(meta["structural_signal"]), 0.0, 1.0), 4)
        except (TypeError, ValueError):
            pass
    if meta.get("is_noise") or meta.get("outcome_status") == "noise":
        return 0.08

    cleaned = text.strip()
    if not cleaned:
        return 0.0
    if _REPEATED_CHAR_RE.search(cleaned):
        return 0.08

    non_space = [ch for ch in cleaned if not ch.isspace()]
    if not non_space:
        return 0.0

    # Ratio of meaningful linguistic characters (CJK or ASCII letters)
    ling_chars = sum(1 for ch in non_space if ("\u4e00" <= ch <= "\u9fff") or ("a" <= ch.lower() <= "z"))
    ling_ratio = ling_chars / len(non_space)

    # Penalize random mixed alphanumeric tokens (UUID/hash/random noise strings)
    raw_words = re.findall(r"[A-Za-z0-9_]+", cleaned)
    mixed_noise = len(_MIXED_ALNUM_NOISE_RE.findall(cleaned))
    no_vowel_gibberish = sum(
        1
        for w in raw_words
        if len(w) >= 5 and w.isalpha() and not any(v in w.lower() for v in "aeiouy")
    )
    if raw_words and (mixed_noise + no_vowel_gibberish) / len(raw_words) >= 0.45:
        return 0.10

    lowered = cleaned.lower()
    cue_hits = sum(1 for cue in _CAUSAL_STRUCTURAL_CUES if cue in lowered)
    has_sentence_punct = any(p in cleaned for p in ("，", "。", "；", "：", "！", "？", ",", ".", ";", ":"))
    length_factor = _clamp(len(cleaned) / 48.0, 0.15, 1.0)

    score = 0.25 * ling_ratio + 0.25 * length_factor + 0.12 * min(3, cue_hits) + (0.12 if has_sentence_punct else 0.0)
    if ling_ratio < 0.45:
        score *= 0.35
    return round(_clamp(score, 0.05, 0.95), 4)


class GateDecision(str, Enum):
    """Layer 2 TRN sensory routing outcome (§2.2)."""

    DROP = "drop"
    BUFFER = "buffer"
    BROADCAST = "broadcast"
    BRAINSTEM_BYPASS = "brainstem_bypass"


class GateTrace(BaseModel):
    """Full auditable record of a Layer 2 TRN gating decision."""

    decision: GateDecision
    score: float = Field(default=0.0, ge=0.0, le=1.0)
    theta_buffer: float = Field(default=0.22, ge=0.15, le=0.65)
    theta_broadcast: float = Field(default=0.42, ge=0.35, le=0.85)
    structural_signal: float = Field(default=0.0, ge=0.0, le=1.0)
    raw_novelty: float = Field(default=0.0, ge=0.0, le=1.0)
    urgency_hint: float = Field(default=0.0, ge=0.0, le=1.0)
    top_down_bonus: float = Field(default=0.0, ge=0.0, le=0.25)
    near_duplicate: bool = False
    similarity: float = Field(default=0.0, ge=0.0, le=1.0)
    bypass_reason: str = ""
    patch_id: str | None = None


class BufferedObservation(BaseModel):
    """Low-weight background entry retained on BUFFER decision (0 LLM calls)."""

    event_id: str
    source_kind: str
    patch_id: str | None = None
    provenance: str = ""
    summary: str = ""
    score: float = 0.0
    lived_hour: float = 0.0


class ThalamicGate:
    """Layer 2 TRN Sensory Gating controller implementing Theory PRD V1.2.1 §2.2."""

    NEAR_DUPLICATE_SIMILARITY = 0.85
    NEAR_DUPLICATE_SCORE_CAP = 0.10  # Strictly < min(theta_buffer) = 0.15
    MAX_TOP_DOWN_BONUS = 0.25
    ACTIVE_INTEREST_BONUS = 0.10  # PRD V1.3 §2.2 emergent active interest disinhibition

    def __init__(
        self,
        *,
        max_recent_fingerprints: int = 64,
        max_buffer_items: int = 32,
    ) -> None:
        self.max_recent_fingerprints = max(8, int(max_recent_fingerprints))
        self.max_buffer_items = max(8, int(max_buffer_items))
        self._recent_fingerprints: list[dict[str, Any]] = []
        self.buffered_observations: list[BufferedObservation] = []
        self.dropped_count: int = 0
        self.buffered_count: int = 0
        self.broadcast_count: int = 0

    @staticmethod
    def compute_thresholds(milieu: NeuromodulatoryField) -> tuple[float, float]:
        """Exact §2.2 TRN milieu-modulated gating thresholds:
        theta_broadcast = clamp(0.42 + 0.20*stress + 0.18*max(0, 0.55 - energy) + 0.15*memory_pressure, 0.35, 0.85)
        theta_buffer    = clamp(theta_broadcast - 0.20, 0.15, 0.65)
        """
        theta_broadcast = _clamp(
            0.42
            + 0.20 * milieu.stress_load
            + 0.18 * max(0.0, 0.55 - milieu.cognitive_energy)
            + 0.15 * milieu.memory_pressure,
            0.35,
            0.85,
        )
        theta_buffer = _clamp(theta_broadcast - 0.20, 0.15, 0.65)
        return round(theta_buffer, 4), round(theta_broadcast, 4)

    def evaluate(
        self,
        event: WorldEvent,
        *,
        milieu: NeuromodulatoryField,
        active_commitment_topics: list[str] | None = None,
        active_commitment_patches: set[str] | None = None,
        active_interest_topics: list[str] | None = None,
        attention_priors: StructuralAttentionPriors | None = None,
        immune_alert: bool = False,
        lived_hour: float = 0.0,
    ) -> GateTrace:
        """Deterministically route an incoming WorldEvent without calling any LLM."""
        theta_buffer, theta_broadcast = self.compute_thresholds(milieu)
        meta = event.metadata or {}
        patch_id = str(meta.get("patch_id")).strip() if meta.get("patch_id") else None

        # 1) Brainstem-only temporal events bypass sensory content gating
        if event.source_kind in (WorldSourceKind.SUSPENSION_GAP, WorldSourceKind.TEMPORAL_TICK):
            return GateTrace(
                decision=GateDecision.BRAINSTEM_BYPASS,
                score=0.0,
                theta_buffer=theta_buffer,
                theta_broadcast=theta_broadcast,
                bypass_reason=f"{event.source_kind.value} handled directly by Layer 1 brainstem clock",
                patch_id=patch_id,
            )

        # 2) Hard priority channels: direct human contact or Layer 1 immune alert ALWAYS broadcast
        if event.source_kind == WorldSourceKind.CONTACT_MESSAGE or immune_alert:
            self.broadcast_count += 1
            reason = (
                "immune_alert_hard_priority_bypass"
                if immune_alert
                else "contact_message_hard_priority_bypass"
            )
            return GateTrace(
                decision=GateDecision.BROADCAST,
                score=1.0,
                theta_buffer=theta_buffer,
                theta_broadcast=theta_broadcast,
                structural_signal=1.0,
                raw_novelty=1.0,
                urgency_hint=1.0,
                top_down_bonus=self.MAX_TOP_DOWN_BONUS,
                bypass_reason=reason,
                patch_id=patch_id,
            )

        # 3) Score digital_observation / action_outcome (zero LLM)
        norm_text = " ".join(event.payload.strip().lower().split())
        tokens = tokenize_for_gating(norm_text)

        # Near-duplicate detection against recent processed non-contact fingerprints
        # Note: self-generated ACTION_OUTCOME events carry distinct provenance/seq and should not be
        # dropped as passive feed duplicates unless identical payload & provenance repeats verbatim.
        max_sim = 0.0
        for fp in self._recent_fingerprints:
            if norm_text and fp["norm_text"] == norm_text:
                if event.source_kind == WorldSourceKind.ACTION_OUTCOME and fp.get("provenance") != event.provenance:
                    max_sim = max(max_sim, 0.70)
                else:
                    max_sim = 1.0
                    break
            sim = jaccard_similarity(tokens, set(fp["tokens"]))
            if sim > max_sim:
                max_sim = sim

        near_duplicate = (
            event.source_kind != WorldSourceKind.ACTION_OUTCOME
            and max_sim >= self.NEAR_DUPLICATE_SIMILARITY
        )

        structural_signal = estimate_structural_signal(event.payload, meta)

        if "raw_novelty" in meta:
            try:
                raw_novelty = _clamp(float(meta["raw_novelty"]), 0.0, 1.0)
            except (TypeError, ValueError):
                raw_novelty = _clamp(1.0 - max_sim, 0.0, 1.0)
        elif not self._recent_fingerprints:
            raw_novelty = 0.70 if structural_signal >= 0.35 else 0.50
        else:
            raw_novelty = _clamp(1.0 - max_sim, 0.0, 1.0)

        if "urgency_hint" in meta:
            try:
                urgency_hint = _clamp(float(meta["urgency_hint"]), 0.0, 1.0)
            except (TypeError, ValueError):
                urgency_hint = 0.10
        elif event.source_kind == WorldSourceKind.ACTION_OUTCOME:
            urgency_hint = 0.65 if meta.get("outcome_status") in ("failure", "success") else 0.35
        else:
            lowered = norm_text
            urgency_hint = 0.45 if any(cue in lowered for cue in _URGENCY_CUES) else 0.10

        # Top-down disinhibition bonus (capped at +0.25)
        top_down_bonus = 0.0
        if event.source_kind == WorldSourceKind.ACTION_OUTCOME:
            top_down_bonus += 0.20
        if active_commitment_patches and patch_id and patch_id in active_commitment_patches:
            top_down_bonus += 0.15
        elif active_commitment_topics:
            for topic in active_commitment_topics:
                t_low = topic.strip().lower()
                if t_low and (t_low in norm_text or bool(tokens & tokenize_for_gating(t_low))):
                    top_down_bonus += 0.14
                    break
        if active_interest_topics:
            for interest in active_interest_topics:
                i_low = interest.strip().lower()
                if i_low and (i_low in norm_text or bool(tokens & tokenize_for_gating(i_low))):
                    top_down_bonus += self.ACTIVE_INTEREST_BONUS
                    break
        if attention_priors is not None and structural_signal >= 0.55:
            prior_boost = 0.06 * (
                attention_priors.causal_structure_weight
                + attention_priors.interactive_feedback_weight
                + attention_priors.memory_linkage_weight
            )
            top_down_bonus += prior_boost
        top_down_bonus = _clamp(top_down_bonus, 0.0, self.MAX_TOP_DOWN_BONUS)

        raw_score = _clamp(
            0.45 * structural_signal + 0.35 * raw_novelty + 0.20 * urgency_hint + top_down_bonus,
            0.0,
            1.0,
        )
        if near_duplicate:
            score = min(raw_score, self.NEAR_DUPLICATE_SCORE_CAP)
        else:
            score = raw_score
        score = round(score, 4)

        # Record fingerprint for non-duplicate events so subsequent duplicates are suppressed
        if not near_duplicate and norm_text:
            self._recent_fingerprints.append(
                {
                    "norm_text": norm_text[:240],
                    "tokens": sorted(tokens)[:48],
                    "provenance": event.provenance,
                }
            )
            if len(self._recent_fingerprints) > self.max_recent_fingerprints:
                self._recent_fingerprints = self._recent_fingerprints[-self.max_recent_fingerprints :]

        if score < theta_buffer:
            decision = GateDecision.DROP
            self.dropped_count += 1
        elif score < theta_broadcast:
            decision = GateDecision.BUFFER
            self.buffered_count += 1
            self.buffered_observations.append(
                BufferedObservation(
                    event_id=event.id,
                    source_kind=event.source_kind.value,
                    patch_id=patch_id,
                    provenance=event.provenance,
                    summary=event.payload.strip()[:120],
                    score=score,
                    lived_hour=round(lived_hour, 4),
                )
            )
            if len(self.buffered_observations) > self.max_buffer_items:
                self.buffered_observations = self.buffered_observations[-self.max_buffer_items :]
        else:
            decision = GateDecision.BROADCAST
            self.broadcast_count += 1

        return GateTrace(
            decision=decision,
            score=score,
            theta_buffer=theta_buffer,
            theta_broadcast=theta_broadcast,
            structural_signal=round(structural_signal, 4),
            raw_novelty=round(raw_novelty, 4),
            urgency_hint=round(urgency_hint, 4),
            top_down_bonus=round(top_down_bonus, 4),
            near_duplicate=near_duplicate,
            similarity=round(max_sim, 4),
            patch_id=patch_id,
        )

    def snapshot(self) -> dict[str, Any]:
        return {
            "dropped_count": self.dropped_count,
            "buffered_count": self.buffered_count,
            "broadcast_count": self.broadcast_count,
            "recent_fingerprints": list(self._recent_fingerprints[-32:]),
            "buffered_observations": [b.model_dump() for b in self.buffered_observations[-16:]],
        }

    def restore(self, data: dict[str, Any]) -> None:
        self.dropped_count = max(0, int(data.get("dropped_count", 0)))
        self.buffered_count = max(0, int(data.get("buffered_count", 0)))
        self.broadcast_count = max(0, int(data.get("broadcast_count", 0)))
        raw_fp = data.get("recent_fingerprints", [])
        if isinstance(raw_fp, list):
            self._recent_fingerprints = [fp for fp in raw_fp if isinstance(fp, dict)][-self.max_recent_fingerprints :]
        raw_buf = data.get("buffered_observations", [])
        if isinstance(raw_buf, list):
            self.buffered_observations = [BufferedObservation.model_validate(b) for b in raw_buf][
                -self.max_buffer_items :
            ]
