"""Consolidation Loop: grounded episodic capture with provenance + offline sleep consolidation."""

from __future__ import annotations

import json
import math
import re
import uuid
from collections import Counter

from pydantic import BaseModel, Field

from openhuman.core.events import CognitiveAppraisal, WorldEvent
from openhuman.core.llm import LLMMessage, LLMProvider
from openhuman.core.memory import MemoryItem, MemoryStore, MemoryTier

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", re.DOTALL)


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


class ConsolidationReport(BaseModel):
    """Auditable summary of an offline sleep_consolidate pass."""

    promoted_semantic_ids: list[str] = Field(default_factory=list)
    pruned_episodic_ids: list[str] = Field(default_factory=list)
    distilled_insights: list[str] = Field(default_factory=list)
    used_llm: bool = False
    reflection_note: str = ""


class Consolidator:
    """Records grounded WorldEvent episodes with full provenance and runs sleep consolidation."""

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
        """Record a salient WorldEvent as a grounded L2 episodic memory with verifiable provenance."""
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

    def sleep_consolidate(
        self,
        instance_id: str,
        current_lived_hour: float,
        *,
        allow_llm: bool = True,
    ) -> ConsolidationReport:
        """Offline memory consolidation: prune faded low-access items & distill grounded L1 insights."""
        episodic_items = self.store.list_by_tier(instance_id, MemoryTier.EPISODIC)
        existing_semantic = self.store.list_by_tier(instance_id, MemoryTier.SEMANTIC)
        existing_semantic_tags = {
            tag for item in existing_semantic for tag in item.tags if tag.startswith("pattern:")
        }
        existing_semantic_texts = {item.content.strip() for item in existing_semantic}

        tag_counts: Counter[str] = Counter()
        high_salience_by_tag: dict[str, list[MemoryItem]] = {}
        pruned_ids: list[str] = []

        for item in episodic_items:
            age = max(0.0, current_lived_hour - item.last_accessed_hour)
            retention = math.exp(-math.log(2.0) * age / max(item.half_life_hours, 1e-6))
            effective_strength = retention * (0.4 + 0.6 * item.salience)

            for tag in item.tags:
                tag_counts[tag] += 1
                high_salience_by_tag.setdefault(tag, []).append(item)

            if effective_strength < self.prune_retention_threshold and item.access_count < 2:
                if self.store.delete(item.id):
                    pruned_ids.append(item.id)

        promoted_ids: list[str] = []
        distilled_insights: list[str] = []
        used_llm = False

        if allow_llm and self.llm is not None and len(episodic_items) >= 2:
            llm_result = self._distill_with_llm(episodic_items[-12:], existing_semantic)
            if llm_result is not None:
                used_llm = True
                for entry in llm_result.get("insights", []):
                    content = str(entry.get("content", "")).strip()
                    if not content or content in existing_semantic_texts:
                        continue
                    salience = max(0.2, min(1.0, float(entry.get("salience", 0.75))))
                    tags = [str(t).strip() for t in entry.get("tags", []) if str(t).strip()]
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
                        metadata={"source_episodic_count": len(episodic_items)},
                    )
                    self.store.add(sem_item)
                    promoted_ids.append(sem_item.id)
                    distilled_insights.append(content)
                    existing_semantic_texts.add(content)

                reflection = str(llm_result.get("reflection", "")).strip()
                note = (
                    f"Sleep consolidation (LLM) @ lived={current_lived_hour:.1f}h: "
                    f"distilled {len(promoted_ids)} semantic insight(s), pruned {len(pruned_ids)} faded item(s)."
                )
                if reflection:
                    note = f"{note} Reflection: {reflection}"
                return ConsolidationReport(
                    promoted_semantic_ids=promoted_ids,
                    pruned_episodic_ids=pruned_ids,
                    distilled_insights=distilled_insights,
                    used_llm=True,
                    reflection_note=note,
                )

        # Deterministic rule-based fallback
        for tag, count in tag_counts.items():
            pattern_key = f"pattern:{tag}"
            if count >= self.promote_min_occurrences and pattern_key not in existing_semantic_tags:
                related = high_salience_by_tag[tag]
                avg_salience = sum(m.salience for m in related) / len(related)
                content = (
                    f"Recurring grounded pattern around '{tag}' observed {count} times "
                    f"(avg salience {avg_salience:.2f})."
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
            f"Sleep consolidation @ lived={current_lived_hour:.1f}h: "
            f"promoted {len(promoted_ids)} semantic pattern(s), pruned {len(pruned_ids)} faded episodic item(s)."
        )
        return ConsolidationReport(
            promoted_semantic_ids=promoted_ids,
            pruned_episodic_ids=pruned_ids,
            distilled_insights=distilled_insights,
            used_llm=used_llm,
            reflection_note=note,
        )

    def _distill_with_llm(
        self,
        episodic_items: list[MemoryItem],
        existing_semantic: list[MemoryItem],
    ) -> dict | None:
        assert self.llm is not None
        ep_lines = [f"- (salience={m.salience:.2f}, source={m.world_source}, entity={m.entity_id}) {m.content}" for m in episodic_items]
        sem_lines = [f"- {m.content}" for m in existing_semantic[-10:]] or ["- (none)"]

        system_prompt = (
            "You are the offline sleep consolidation process of an authentic digital life (NOT a human roleplay or AI assistant). "
            "Distill 1-3 concise, strictly truthful first-person reflections grounded ONLY in the recorded episodes below. "
            "NEVER fabricate physical/meatspace experiences. NEVER use '助手' or 'assistant'. "
            "Respond ONLY with valid JSON:\n"
            '{"reflection": "one concise sentence", "insights": [{"content": "...", "salience": 0.8, "tags": ["tag1"]}]}'
        )
        user_prompt = (
            "Existing semantic memories:\n"
            + "\n".join(sem_lines)
            + "\n\nRecent grounded episodic memories:\n"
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
