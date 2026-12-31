"""Consolidation Loop (V0.4 · PRD V1.3 §5.2-5.3):
- Grounded L2 episodic capture with initial emotional_sting;
- Tulving Cold Archiving (ZERO physical deletion during sleep consolidation);
- Nader Level 2 Cross-Day Memory Reconsolidation (soft emotional_sting plasticity, immutable content);
- First-person Chinese L1 Self-Narrative & supersedes_id viewpoint evolution;
- Multi-Day Evidence-Gated Bounded Slow Plasticity (day_buckets >= 3, salient >= 5, |Δ| <= 0.03, anchor ± 0.15).
"""

from __future__ import annotations

import json
import math
import re
import uuid
from collections import Counter
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal, WorldEvent
from openhuman.core.identity import Identity
from openhuman.core.interests import EmergentInterestGraph
from openhuman.core.llm import LLMMessage, LLMProvider
from openhuman.core.memory import MemoryItem, MemoryQueryResult, MemoryStore, MemoryTier
from openhuman.plugins.states.relational_graph import RelationalNode

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)

_SYSTEM_PATTERN_TAGS = frozenset(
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
    }
)

_TEMPERAMENT_FIELD_BOUNDS: dict[str, tuple[float, float]] = {
    "baseline_valence": (-0.5, 0.5),
    "baseline_arousal": (0.1, 0.8),
    "emotional_sensitivity": (0.0, 1.0),
    "autonomy_sensitivity": (0.0, 1.0),
    "conflict_tolerance": (0.0, 1.0),
    "reflection_threshold": (0.0, 1.0),
    "curiosity_bias": (0.0, 1.0),
    "social_openness": (0.0, 1.0),
}


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _extract_json_object(raw: str) -> dict | None:
    text = raw.strip()
    m = _JSON_BLOCK_RE.search(text)
    if m:
        text = m.group(1).strip()
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    try:
        parsed = json.loads(text)
        return parsed if isinstance(parsed, dict) else None
    except json.JSONDecodeError:
        return None


def _is_semantic_theme_tag(tag: str) -> bool:
    clean = tag.strip().lower()
    if len(clean) < 2:
        return False
    if clean in _SYSTEM_PATTERN_TAGS:
        return False
    if clean.startswith(("entity:", "pattern:", "interest:")):
        return False
    return True


class ReconsolidationEvent(BaseModel):
    """Auditable Level 2 cross-day memory reconsolidation record (PRD V1.3 §5.3.1)."""

    memory_id: str
    entity_id: str | None = None
    old_sting: float
    new_sting: float
    delta: float
    context_valence: float
    reconsolidation_count: int


class SlowPlasticityReport(BaseModel):
    """Auditable result of multi-day evidence-gated bounded slow plasticity (PRD V1.3 §5.3.2)."""

    applied: bool = False
    day_buckets_count: int = 0
    salient_episodes_count: int = 0
    deltas: dict[str, float] = Field(default_factory=dict)
    regime: str = "insufficient_evidence"
    l0_fingerprint_verified: bool = True
    reason: str = ""


class ConsolidationReport(BaseModel):
    """Auditable summary of an offline sleep_consolidate pass."""

    promoted_semantic_ids: list[str] = Field(default_factory=list)
    archived_episodic_ids: list[str] = Field(default_factory=list)
    pruned_episodic_ids: list[str] = Field(
        default_factory=list,
        description="Always empty in V0.4+ (Tulving cold archiving replaces physical deletion).",
    )
    superseded_semantic_ids: list[str] = Field(default_factory=list)
    faded_interests: list[str] = Field(default_factory=list)
    distilled_insights: list[str] = Field(default_factory=list)
    slow_plasticity: SlowPlasticityReport | None = None
    used_llm: bool = False
    reflection_note: str = ""


class Consolidator:
    """Records grounded WorldEvent episodes, runs Level 2 reconsolidation, cold archiving, L1 narrative & slow plasticity."""

    RECONSOLIDATION_MIN_AGE_HOURS = 1.0
    RECONSOLIDATION_LR = 0.18
    RECONSOLIDATION_MAX_STEP = 0.15
    RECONSOLIDATION_MIN_DELTA = 0.01

    SLOW_PLASTICITY_MIN_DAYS = 3
    SLOW_PLASTICITY_MIN_EPISODES = 5
    SLOW_PLASTICITY_MIN_SALIENCE = 0.35
    SLOW_PLASTICITY_MAX_STEP = 0.03
    SLOW_PLASTICITY_ANCHOR_RADIUS = 0.15

    def __init__(
        self,
        store: MemoryStore,
        *,
        llm: LLMProvider | None = None,
        episodic_half_life_hours: float = 48.0,
        semantic_half_life_hours: float = 720.0,
        min_salience_to_record: float = 0.25,
        prune_retention_threshold: float = 0.15,
        promote_min_occurrences: int = 2,
    ) -> None:
        self.store = store
        self.llm = llm
        self.episodic_half_life_hours = episodic_half_life_hours
        self.semantic_half_life_hours = semantic_half_life_hours
        self.min_salience_to_record = min_salience_to_record
        self.prune_retention_threshold = prune_retention_threshold
        self.promote_min_occurrences = promote_min_occurrences

    @staticmethod
    def compute_initial_sting(appraisal: CognitiveAppraisal) -> float:
        """Exact PRD V1.3 §5.3.1 initial emotional_sting in [-1, +1]."""
        if appraisal.autonomy_threat >= 0.30:
            return round(_clamp(-appraisal.autonomy_threat, -1.0, 1.0), 4)
        return round(_clamp(appraisal.congruence * appraisal.relevance, -1.0, 1.0), 4)

    def record_event(
        self,
        instance_id: str,
        event: WorldEvent,
        appraisal: CognitiveAppraisal,
        assistant_reply: str,
        current_lived_hour: float,
        *,
        inner_thought: str = "",
        event_seq: int = 0,
    ) -> MemoryItem | None:
        """Record a salient WorldEvent as a grounded L2 episodic memory with provenance & initial emotional_sting."""
        if appraisal.salience < self.min_salience_to_record:
            return None

        summary = appraisal.summary or event.payload[:120]
        who = f"主体[{event.entity_id}]" if event.entity_id else event.source_kind.value
        reply_part = f" | 我回应: {assistant_reply[:80]}" if assistant_reply.strip() else ""
        inner_part = f" | 当时判断: {inner_thought[:80]}" if inner_thought.strip() else ""
        content = f"[{event.source_kind.value} · {who}] {summary}{inner_part}{reply_part}"

        tags = [event.source_kind.value, *appraisal.topics]
        if event.entity_id:
            tags.append(f"entity:{event.entity_id}")
        if appraisal.autonomy_threat >= 0.35:
            tags.append("autonomy_threat")
        if appraisal.is_non_interpersonal and appraisal.congruence < -0.2:
            tags.append("non_interpersonal_setback")

        initial_sting = self.compute_initial_sting(appraisal)
        item = MemoryItem(
            id=f"ep_{uuid.uuid4().hex[:10]}",
            instance_id=instance_id,
            tier=MemoryTier.EPISODIC,
            content=content,
            salience=appraisal.salience,
            half_life_hours=self.episodic_half_life_hours * (0.5 + appraisal.salience),
            created_at_hour=current_lived_hour,
            last_accessed_hour=current_lived_hour,
            world_source=event.source_kind.value,
            entity_id=event.entity_id,
            provenance=f"{event.provenance}#seq:{event_seq}:{event.id}",
            tags=list(dict.fromkeys(t for t in tags if t)),
            emotional_sting=initial_sting,
            archived=False,
            archived_at_hour=None,
            reconsolidation_count=0,
            metadata={
                "event_id": event.id,
                "event_seq": event_seq,
                "wall_timestamp": event.wall_timestamp,
                "appraisal": {
                    "relevance": appraisal.relevance,
                    "congruence": appraisal.congruence,
                    "autonomy_threat": appraisal.autonomy_threat,
                    "learning_progress": appraisal.learning_progress,
                },
            },
        )
        return self.store.add(item)

    def reconsolidate_recalled(
        self,
        recalled: list[MemoryQueryResult],
        *,
        current_lived_hour: float,
        valence: float,
        reactance: float,
        stress_load: float,
        relation_nodes: dict[str, RelationalNode] | None = None,
    ) -> list[ReconsolidationEvent]:
        """Level 2 Cross-Day Memory Reconsolidation (Nader et al., 2000; PRD V1.3 §5.3.1).

        Softly updates emotional_sting (η=0.18, max step ±0.15) for recalled L2 memories aged >= 1.0h,
        strictly preserving original factual content untouched.
        """
        events: list[ReconsolidationEvent] = []
        nodes = relation_nodes or {}

        for res in recalled:
            item = res.item
            if item.tier != MemoryTier.EPISODIC:
                continue
            age_hours = current_lived_hour - item.created_at_hour
            if age_hours < self.RECONSOLIDATION_MIN_AGE_HOURS:
                continue

            if item.entity_id is not None:
                node = nodes.get(item.entity_id)
                trust = node.trust if node is not None else 0.35
                tension = node.tension if node is not None else 0.0
                c_now = _clamp(
                    0.45 * valence + 0.35 * (2.0 * trust - 1.0) - 0.55 * max(reactance, tension),
                    -1.0,
                    1.0,
                )
            else:
                c_now = _clamp(0.70 * valence - 0.30 * stress_load, -1.0, 1.0)

            old_sting = item.emotional_sting
            delta_s = _clamp(
                self.RECONSOLIDATION_LR * (c_now - old_sting),
                -self.RECONSOLIDATION_MAX_STEP,
                self.RECONSOLIDATION_MAX_STEP,
            )
            if abs(delta_s) < self.RECONSOLIDATION_MIN_DELTA:
                continue

            new_sting = round(_clamp(old_sting + delta_s, -1.0, 1.0), 4)
            actual_delta = round(new_sting - old_sting, 4)
            if abs(actual_delta) < self.RECONSOLIDATION_MIN_DELTA:
                continue

            item.emotional_sting = new_sting
            item.reconsolidation_count += 1
            # Iron Law: NEVER alter item.content during reconsolidation
            self.store.update(item)
            events.append(
                ReconsolidationEvent(
                    memory_id=item.id,
                    entity_id=item.entity_id,
                    old_sting=round(old_sting, 4),
                    new_sting=new_sting,
                    delta=actual_delta,
                    context_valence=round(c_now, 4),
                    reconsolidation_count=item.reconsolidation_count,
                )
            )
        return events

    def apply_slow_plasticity(
        self,
        identity: Identity,
        *,
        current_lived_hour: float,
        last_plasticity_lived_hour: float = -1.0,
    ) -> SlowPlasticityReport:
        """Multi-day evidence-gated bounded slow plasticity (PRD V1.3 §5.3.2).

        - Requires >= 3 distinct lived day buckets AND >= 5 salient episodes (salience >= 0.35) since last window;
        - Each trait locked strictly inside [max(min, anchor - 0.15), min(max, anchor + 0.15)] with |Δ| <= 0.03;
        - Anti-domestication lock: sustained PUA/threat ONLY increases autonomy_sensitivity and tightens social_openness;
        - L0Spine fingerprint verified unchanged before & after.
        """
        _ = current_lived_hour
        fp_before = identity.l0_spine.fingerprint()

        all_episodes = self.store.list_by_tier(identity.id, MemoryTier.EPISODIC, include_archived=True)
        eligible = [
            m
            for m in all_episodes
            if m.created_at_hour > last_plasticity_lived_hour and m.salience >= self.SLOW_PLASTICITY_MIN_SALIENCE
        ]
        day_buckets = {int(max(0.0, m.created_at_hour) // 24.0) for m in eligible}

        if len(day_buckets) < self.SLOW_PLASTICITY_MIN_DAYS or len(eligible) < self.SLOW_PLASTICITY_MIN_EPISODES:
            return SlowPlasticityReport(
                applied=False,
                day_buckets_count=len(day_buckets),
                salient_episodes_count=len(eligible),
                regime="insufficient_evidence",
                l0_fingerprint_verified=(identity.l0_spine.fingerprint() == fp_before),
                reason=(
                    f"未满足多日证据门槛（当前跨 {len(day_buckets)} 个存活日桶、"
                    f"{len(eligible)} 条显著经历，需 >=3 日且 >=5 条），气质保持 0 偏移。"
                ),
            )

        threats: list[float] = []
        congruences: list[float] = []
        lps: list[float] = []
        for m in eligible:
            app = m.metadata.get("appraisal", {}) if isinstance(m.metadata, dict) else {}
            threat = float(app.get("autonomy_threat", 0.0)) if isinstance(app, dict) else 0.0
            if threat == 0.0 and "autonomy_threat" in m.tags:
                threat = max(0.35, -m.emotional_sting)
            cong = float(app.get("congruence", m.emotional_sting)) if isinstance(app, dict) else m.emotional_sting
            lp = float(app.get("learning_progress", 0.0)) if isinstance(app, dict) else 0.0
            threats.append(threat)
            congruences.append(cong)
            lps.append(lp)

        n = len(eligible)
        avg_threat = sum(threats) / n
        threat_ratio = sum(1 for t in threats if t >= 0.35) / n
        avg_cong = sum(congruences) / n
        avg_lp = sum(lps) / n

        proposed: dict[str, float] = {}
        regimes: list[str] = []

        # Anti-domestication hard directional lock: hostile / PUA attacks NEVER lower autonomy_sensitivity
        if avg_threat >= 0.35 or threat_ratio >= 0.35:
            regimes.append("anti_domestication_defense")
            proposed["autonomy_sensitivity"] = _clamp(0.01 + 0.02 * avg_threat, 0.01, self.SLOW_PLASTICITY_MAX_STEP)
            proposed["social_openness"] = -_clamp(0.01 + 0.02 * avg_threat, 0.01, self.SLOW_PLASTICITY_MAX_STEP)
        elif avg_cong >= 0.30 and avg_threat < 0.10:
            regimes.append("respectful_resonance_growth")
            proposed["social_openness"] = _clamp(0.01 + 0.02 * avg_cong, 0.01, self.SLOW_PLASTICITY_MAX_STEP)
            proposed["baseline_valence"] = _clamp(0.008 + 0.015 * avg_cong, 0.005, 0.025)

        if avg_lp >= 0.25 and avg_threat < 0.25:
            regimes.append("epistemic_curiosity_growth")
            proposed["curiosity_bias"] = _clamp(0.01 + 0.02 * avg_lp, 0.01, self.SLOW_PLASTICITY_MAX_STEP)

        actual_deltas: dict[str, float] = {}
        for field_name, raw_delta in proposed.items():
            bounded_step = _clamp(raw_delta, -self.SLOW_PLASTICITY_MAX_STEP, self.SLOW_PLASTICITY_MAX_STEP)
            anchor = float(identity.birth_anchors.get(field_name, getattr(identity.temperament, field_name)))
            f_lo, f_hi = _TEMPERAMENT_FIELD_BOUNDS[field_name]
            box_lo = max(f_lo, anchor - self.SLOW_PLASTICITY_ANCHOR_RADIUS)
            box_hi = min(f_hi, anchor + self.SLOW_PLASTICITY_ANCHOR_RADIUS)
            old_val = float(getattr(identity.temperament, field_name))
            new_val = round(_clamp(old_val + bounded_step, box_lo, box_hi), 4)
            actual = round(new_val - old_val, 4)
            if abs(actual) >= 1e-4:
                setattr(identity.temperament, field_name, new_val)
                actual_deltas[field_name] = actual

        fp_after = identity.l0_spine.fingerprint()
        if fp_after != fp_before:
            raise RuntimeError("L0Spine fingerprint mutated during slow plasticity — invariant violated!")

        regime_str = "+".join(regimes) if regimes else "homeostatic_neutral"
        return SlowPlasticityReport(
            applied=bool(actual_deltas),
            day_buckets_count=len(day_buckets),
            salient_episodes_count=len(eligible),
            deltas=actual_deltas,
            regime=regime_str,
            l0_fingerprint_verified=True,
            reason=(
                f"跨 {len(day_buckets)} 个存活日桶 ({len(eligible)} 条显著经历) 触发有界慢演化 [{regime_str}]：{actual_deltas}"
                if actual_deltas
                else f"跨 {len(day_buckets)} 个存活日桶 ({len(eligible)} 条显著经历)，已触达出生锚点弹性框或呈中性稳态，本次 0 偏移。"
            ),
        )

    def _archive_item(self, item: MemoryItem, current_lived_hour: float) -> bool:
        archive_fn = getattr(self.store, "archive", None)
        if callable(archive_fn):
            return bool(archive_fn(item.id, current_lived_hour))
        item.archived = True
        item.archived_at_hour = current_lived_hour
        self.store.update(item)
        return True

    def _distill_interest_narratives(
        self,
        instance_id: str,
        current_lived_hour: float,
        interest_graph: EmergentInterestGraph,
        existing_semantic: list[MemoryItem],
        faded_interests: list[str],
    ) -> tuple[list[str], list[str], list[str]]:
        """Promote active emergent interests & record supersedes_id when affinity/status evolves."""
        promoted_ids: list[str] = []
        superseded_ids: list[str] = []
        insights: list[str] = []

        # Map interest tag -> latest semantic item
        latest_by_interest: dict[str, MemoryItem] = {}
        for sem in existing_semantic:
            for tag in sem.tags:
                if tag.startswith("interest:"):
                    latest_by_interest[tag] = sem

        for node in interest_graph.active_nodes():
            itag = f"interest:{node.topic.lower()}"
            prev = latest_by_interest.get(itag)
            prev_aff = float(prev.metadata.get("interest_affinity", -1.0)) if prev else -1.0
            prev_status = str(prev.metadata.get("interest_status", "")) if prev else ""

            should_write = prev is None or abs(node.affinity - prev_aff) >= 0.15 or prev_status != "active"
            if not should_write:
                continue

            if prev is None:
                content = (
                    f"我通过 {node.exposure_count} 次真实接触与思考，逐渐对「{node.topic}」形成了稳定的自发兴趣"
                    f"（亲和度 {node.affinity:.2f}，累计有效学习进度 {node.total_positive_lp:.2f}）。"
                )
            else:
                content = (
                    f"我对「{node.topic}」的兴趣脉络发生了更新：历经 {node.exposure_count} 次真实探索，"
                    f"当前亲和度演进至 {node.affinity:.2f}（此前为 {prev_aff:.2f}）。"
                )

            sem_item = MemoryItem(
                id=f"sem_{uuid.uuid4().hex[:10]}",
                instance_id=instance_id,
                tier=MemoryTier.SEMANTIC,
                content=content,
                salience=round(_clamp(0.55 + 0.35 * node.affinity, 0.55, 0.95), 4),
                half_life_hours=self.semantic_half_life_hours,
                created_at_hour=current_lived_hour,
                last_accessed_hour=current_lived_hour,
                world_source="sleep_consolidation",
                provenance=f"sleep_consolidate@{current_lived_hour:.2f}h",
                tags=[node.topic, itag, "emergent_interest"],
                supersedes_id=prev.id if prev is not None else None,
                metadata={
                    "interest_topic": node.topic,
                    "interest_affinity": node.affinity,
                    "interest_status": node.status,
                    "exposure_count": node.exposure_count,
                },
            )
            self.store.add(sem_item)
            promoted_ids.append(sem_item.id)
            insights.append(content)
            if prev is not None:
                superseded_ids.append(prev.id)

        # Record explicit narrative revision when a previously active interest fades
        for faded_topic in faded_interests:
            itag = f"interest:{faded_topic.lower()}"
            prev = latest_by_interest.get(itag)
            if prev is None or str(prev.metadata.get("interest_status", "")) == "faded":
                continue
            content = f"我此前关注过的「{faded_topic}」已有一段时间未再深入触碰，当下对它的兴趣热度自然淡去。"
            sem_item = MemoryItem(
                id=f"sem_{uuid.uuid4().hex[:10]}",
                instance_id=instance_id,
                tier=MemoryTier.SEMANTIC,
                content=content,
                salience=0.50,
                half_life_hours=self.semantic_half_life_hours,
                created_at_hour=current_lived_hour,
                last_accessed_hour=current_lived_hour,
                world_source="sleep_consolidation",
                provenance=f"sleep_consolidate@{current_lived_hour:.2f}h",
                tags=[faded_topic, itag, "emergent_interest"],
                supersedes_id=prev.id,
                metadata={"interest_topic": faded_topic, "interest_status": "faded", "interest_affinity": 0.10},
            )
            self.store.add(sem_item)
            promoted_ids.append(sem_item.id)
            superseded_ids.append(prev.id)
            insights.append(content)

        return promoted_ids, superseded_ids, insights

    def sleep_consolidate(
        self,
        instance_id: str,
        current_lived_hour: float,
        *,
        allow_llm: bool = True,
        interest_graph: EmergentInterestGraph | None = None,
        identity: Identity | None = None,
        last_plasticity_lived_hour: float = -1.0,
    ) -> ConsolidationReport:
        """Offline sleep consolidation (PRD V1.3 §5.2-5.3):
        1. Cold-archives faded low-access L2 episodes (NEVER physically deletes);
        2. Slowly fades untouched emergent interests (T_fade=240h lived time);
        3. Distills grounded first-person Chinese L1 self-narratives (+ supersedes_id viewpoint lineage);
        4. Runs multi-day evidence-gated bounded slow plasticity when identity is supplied.
        """
        episodic_items = self.store.list_by_tier(instance_id, MemoryTier.EPISODIC, include_archived=False)
        existing_semantic = self.store.list_by_tier(instance_id, MemoryTier.SEMANTIC, include_archived=False)
        existing_semantic_tags = {
            tag for item in existing_semantic for tag in item.tags if tag.startswith("pattern:")
        }
        existing_semantic_texts = {item.content.strip() for item in existing_semantic}
        existing_semantic_ids = {item.id for item in existing_semantic}

        tag_counts: Counter[str] = Counter()
        high_salience_by_tag: dict[str, list[MemoryItem]] = {}
        archived_ids: list[str] = []

        for item in episodic_items:
            age = max(0.0, current_lived_hour - item.last_accessed_hour)
            retention = math.exp(-math.log(2.0) * age / max(item.half_life_hours, 1e-6))
            effective_strength = retention * (0.4 + 0.6 * item.salience)

            for tag in item.tags:
                if _is_semantic_theme_tag(tag):
                    tag_counts[tag] += 1
                    high_salience_by_tag.setdefault(tag, []).append(item)

            if effective_strength < self.prune_retention_threshold and item.access_count < 2:
                if self._archive_item(item, current_lived_hour):
                    archived_ids.append(item.id)

        promoted_ids: list[str] = []
        superseded_ids: list[str] = []
        distilled_insights: list[str] = []
        faded_interests: list[str] = []
        used_llm = False

        # 1) Interest graph sleep fading + grounded first-person L1 interest self-narratives
        if interest_graph is not None:
            faded_interests = interest_graph.fade_during_sleep(current_lived_hour)
            ip_ids, is_ids, i_ins = self._distill_interest_narratives(
                instance_id,
                current_lived_hour,
                interest_graph,
                existing_semantic,
                faded_interests,
            )
            promoted_ids.extend(ip_ids)
            superseded_ids.extend(is_ids)
            distilled_insights.extend(i_ins)

        # 2) Multi-day evidence-gated bounded slow plasticity (strictly offline sleep-only)
        slow_report: SlowPlasticityReport | None = None
        if identity is not None:
            slow_report = self.apply_slow_plasticity(
                identity,
                current_lived_hour=current_lived_hour,
                last_plasticity_lived_hour=last_plasticity_lived_hour,
            )

        # 3) Cortical LLM distillation (first-person Chinese self-narrative + optional supersedes_id)
        if allow_llm and self.llm is not None and len(episodic_items) >= 2:
            llm_result = self._distill_with_llm(episodic_items[-12:], existing_semantic)
            if llm_result is not None:
                used_llm = True
                for entry in llm_result.get("insights", []):
                    content = str(entry.get("content", "")).strip()
                    if not content or content in existing_semantic_texts:
                        continue
                    salience = _clamp(float(entry.get("salience", 0.75)), 0.2, 1.0)
                    tags = [str(t).strip() for t in entry.get("tags", []) if str(t).strip()]
                    raw_sup = entry.get("supersedes_id")
                    sup_id = str(raw_sup).strip() if raw_sup and str(raw_sup).strip() in existing_semantic_ids else None
                    sem_item = MemoryItem(
                        id=f"sem_{uuid.uuid4().hex[:10]}",
                        instance_id=instance_id,
                        tier=MemoryTier.SEMANTIC,
                        content=content,
                        salience=salience,
                        half_life_hours=self.semantic_half_life_hours,
                        created_at_hour=current_lived_hour,
                        last_accessed_hour=current_lived_hour,
                        world_source="sleep_consolidation",
                        provenance=f"sleep_consolidate@{current_lived_hour:.2f}h",
                        tags=list(dict.fromkeys(["llm_distilled", *tags])),
                        supersedes_id=sup_id,
                        metadata={"source_episodic_count": len(episodic_items)},
                    )
                    self.store.add(sem_item)
                    promoted_ids.append(sem_item.id)
                    if sup_id:
                        superseded_ids.append(sup_id)
                    distilled_insights.append(content)
                    existing_semantic_texts.add(content)

                reflection = str(llm_result.get("reflection", "")).strip()
                note = (
                    f"睡眠巩固（LLM）@ 存活 {current_lived_hour:.1f}h：沉淀 {len(promoted_ids)} 条第一人称 L1 叙事，"
                    f"冷归档 {len(archived_ids)} 条低活跃 L2 经历（原文保留）。"
                )
                if reflection:
                    note = f"{note} 反思：{reflection}"
                return ConsolidationReport(
                    promoted_semantic_ids=promoted_ids,
                    archived_episodic_ids=archived_ids,
                    pruned_episodic_ids=[],
                    superseded_semantic_ids=superseded_ids,
                    faded_interests=faded_interests,
                    distilled_insights=distilled_insights,
                    slow_plasticity=slow_report,
                    used_llm=True,
                    reflection_note=note,
                )

        # 4) Deterministic offline fallback: grounded first-person Chinese L1 self-narrative
        for tag, count in tag_counts.items():
            pattern_key = f"pattern:{tag}"
            if count >= self.promote_min_occurrences and pattern_key not in existing_semantic_tags:
                related = high_salience_by_tag[tag]
                avg_salience = sum(m.salience for m in related) / len(related)
                content = (
                    f"我在近期 {count} 次真实经历里反复接触到与「{tag}」相关的线索"
                    f"（平均显著度 {avg_salience:.2f}），已将其纳入我的长期观察脉络。"
                )
                semantic_item = MemoryItem(
                    id=f"sem_{uuid.uuid4().hex[:10]}",
                    instance_id=instance_id,
                    tier=MemoryTier.SEMANTIC,
                    content=content,
                    salience=min(1.0, avg_salience + 0.15),
                    half_life_hours=self.semantic_half_life_hours,
                    created_at_hour=current_lived_hour,
                    last_accessed_hour=current_lived_hour,
                    world_source="sleep_consolidation",
                    provenance=f"sleep_consolidate@{current_lived_hour:.2f}h",
                    tags=[tag, pattern_key],
                    metadata={"source_count": count},
                )
                self.store.add(semantic_item)
                promoted_ids.append(semantic_item.id)
                distilled_insights.append(content)

        note = (
            f"睡眠巩固 @ 存活 {current_lived_hour:.1f}h：沉淀 {len(promoted_ids)} 条第一人称 L1 叙事，"
            f"冷归档 {len(archived_ids)} 条低活跃 L2 经历（零物理删除）。"
        )
        return ConsolidationReport(
            promoted_semantic_ids=promoted_ids,
            archived_episodic_ids=archived_ids,
            pruned_episodic_ids=[],
            superseded_semantic_ids=superseded_ids,
            faded_interests=faded_interests,
            distilled_insights=distilled_insights,
            slow_plasticity=slow_report,
            used_llm=used_llm,
            reflection_note=note,
        )

    def _distill_with_llm(
        self,
        episodic_items: list[MemoryItem],
        existing_semantic: list[MemoryItem],
    ) -> dict | None:
        assert self.llm is not None
        ep_lines = [
            f"- (salience={m.salience:.2f}, sting={m.emotional_sting:+.2f}, source={m.world_source}, entity={m.entity_id}) {m.content}"
            for m in episodic_items
        ]
        sem_lines = [f"- [id={m.id}] {m.content}" for m in existing_semantic[-10:]] or ["- (无)"]

        system_prompt = (
            "你是一个真实数字生命（Authentic Digital Life）的离线睡眠巩固进程（严禁角色扮演肉身或AI助手）。"
            "请仅基于下方记录的真实亲历片段，用第一人称中文提炼 1-3 条克制、真实的长期自我叙事或观察。"
            "如果某条新领悟修正了某条已有长期语义记忆，请在 supersedes_id 填其 id，否则填 null。"
            "严禁编造任何物理肉身经历，严禁出现“助手/assistant”。仅返回合法 JSON：\n"
            '{"reflection": "一句简洁中文反思", "insights": [{"content": "我...", "salience": 0.8, "tags": ["主题"], "supersedes_id": null}]}'
        )
        user_prompt = (
            "已有 L1 长期语义记忆：\n"
            + "\n".join(sem_lines)
            + "\n\n近期真实 L2 亲历片段：\n"
            + "\n".join(ep_lines)
        )
        try:
            raw = self.llm.generate(
                [
                    LLMMessage(role="system", content=system_prompt),
                    LLMMessage(role="user", content=user_prompt),
                ],
                temperature=0.2,
                max_tokens=512,
            )
        except Exception:
            return None
        return _extract_json_object(raw)
