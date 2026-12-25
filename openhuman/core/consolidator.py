"""Consolidation Loop: post-turn episodic capture + offline sleep consolidation (rule or LLM)."""

from __future__ import annotations

import json
import math
import re
import uuid
from collections import Counter

from pydantic import BaseModel, Field

from openhuman.core.events import InteractionEvent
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
    """Handles lightweight turn recording and decoupled sleep-time memory consolidation."""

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

    def record_turn(
        self,
        instance_id: str,
        event: InteractionEvent,
        assistant_reply: str,
        current_hour: float,
        *,
        inner_thought: str = "",
    ) -> MemoryItem | None:
        """Record salient turn events as episodic memory (hot path, zero LLM calls)."""
        if event.salience < self.min_salience_to_record:
            return None

        summary = event.summary or event.raw_text[:120]
        inner_part = f" | 我当时想: {inner_thought[:80]}" if inner_thought else ""
        content = f"[{event.event_type.value}] 对方: {summary}{inner_part} | 我回: {assistant_reply[:80]}"
        all_tags = [event.event_type.value, *(e.value for e in event.secondary_events), *event.topics]
        item = MemoryItem(
            id=f"ep_{uuid.uuid4().hex[:10]}",
            instance_id=instance_id,
            tier=MemoryTier.EPISODIC,
            content=content,
            salience=event.salience,
            half_life_hours=self.episodic_half_life_hours * (0.5 + event.salience),
            created_at_hour=current_hour,
            last_accessed_hour=current_hour,
            tags=list(dict.fromkeys(all_tags)),
            metadata={
                "event_type": event.event_type.value,
                "secondary_events": [e.value for e in event.secondary_events],
                "intensity": event.intensity,
                "inner_thought": inner_thought[:160],
            },
        )
        return self.store.add(item)

    def sleep_consolidate(self, instance_id: str, current_hour: float) -> ConsolidationReport:
        """Offline consolidation (Letta sleep-time compute idea): prune faded noise & distill semantic insights."""
        episodic_items = self.store.list_by_tier(instance_id, MemoryTier.EPISODIC)
        existing_semantic = self.store.list_by_tier(instance_id, MemoryTier.SEMANTIC)
        existing_semantic_tags = {
            tag for item in existing_semantic for tag in item.tags if tag.startswith("pattern:")
        }
        existing_semantic_texts = {item.content.strip() for item in existing_semantic}

        tag_counts: Counter[str] = Counter()
        high_salience_by_tag: dict[str, list[MemoryItem]] = {}
        pruned_ids: list[str] = []
        surviving_episodic: list[MemoryItem] = []

        for item in episodic_items:
            age = max(0.0, current_hour - item.last_accessed_hour)
            retention = math.exp(-math.log(2.0) * age / max(item.half_life_hours, 1e-6))
            effective_strength = retention * (0.4 + 0.6 * item.salience)

            for tag in item.tags:
                tag_counts[tag] += 1
                high_salience_by_tag.setdefault(tag, []).append(item)

            if effective_strength < self.prune_retention_threshold and item.access_count < 2:
                if self.store.delete(item.id):
                    pruned_ids.append(item.id)
            else:
                surviving_episodic.append(item)

        promoted_ids: list[str] = []
        distilled_insights: list[str] = []
        used_llm = False

        # Prefer LLM offline synthesis when configured and there are enough recent episodes
        if self.llm is not None and len(episodic_items) >= 2:
            llm_result = self._distill_with_llm(episodic_items[-12:], existing_semantic)
            if llm_result is not None:
                used_llm = True
                for entry in llm_result.get("insights", []):
                    content = str(entry.get("content", "")).strip()
                    if not content or content in existing_semantic_texts:
                        continue
                    salience = float(entry.get("salience", 0.75))
                    salience = max(0.2, min(1.0, salience))
                    tags = [str(t).strip() for t in entry.get("tags", []) if str(t).strip()]
                    sem_item = MemoryItem(
                        id=f"sem_{uuid.uuid4().hex[:10]}",
                        instance_id=instance_id,
                        tier=MemoryTier.SEMANTIC,
                        content=content,
                        salience=salience,
                        half_life_hours=self.semantic_half_life_hours,
                        created_at_hour=current_hour,
                        last_accessed_hour=current_hour,
                        tags=list(dict.fromkeys(["llm_distilled", *tags])),
                        metadata={"source_episodic_count": len(episodic_items)},
                    )
                    self.store.add(sem_item)
                    promoted_ids.append(sem_item.id)
                    distilled_insights.append(content)
                    existing_semantic_texts.add(content)

                reflection = str(llm_result.get("reflection", "")).strip()
                note = (
                    f"Sleep consolidation (LLM) @ {current_hour:.1f}h: "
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

        # Deterministic rule-based fallback when no LLM is configured or LLM call fails
        for tag, count in tag_counts.items():
            pattern_key = f"pattern:{tag}"
            if count >= self.promote_min_occurrences and pattern_key not in existing_semantic_tags:
                related = high_salience_by_tag[tag]
                avg_salience = sum(m.salience for m in related) / len(related)
                content = (
                    f"Recurring interaction pattern around '{tag}' observed {count} times "
                    f"(avg salience {avg_salience:.2f})."
                )
                semantic_item = MemoryItem(
                    id=f"sem_{uuid.uuid4().hex[:10]}",
                    instance_id=instance_id,
                    tier=MemoryTier.SEMANTIC,
                    content=content,
                    salience=min(1.0, avg_salience + 0.15),
                    half_life_hours=self.semantic_half_life_hours,
                    created_at_hour=current_hour,
                    last_accessed_hour=current_hour,
                    tags=[tag, pattern_key],
                    metadata={"source_count": count},
                )
                self.store.add(semantic_item)
                promoted_ids.append(semantic_item.id)
                distilled_insights.append(content)

        note = (
            f"Sleep consolidation @ {current_hour:.1f}h: "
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
        ep_lines = [f"- (salience={m.salience:.2f}, tags={m.tags}) {m.content}" for m in episodic_items]
        sem_lines = [f"- {m.content}" for m in existing_semantic[-10:]] or ["- (none)"]

        system_prompt = (
            "You are the offline memory reflection process of an equal human-like persona (a friend or colleague, NEVER an AI assistant). "
            "Write 1-3 concise, natural first-person/peer long-term impressions from recent interactions "
            "(the other person's habits, stressors, boundaries, and how we get along) without repeating existing ones. "
            "NEVER use words like '助手', '用户', or 'assistant' — refer to them as '对方' and yourself as '我'. "
            "Write in the same language as the episodes. "
            "Respond ONLY with valid JSON matching this schema:\n"
            '{"reflection": "one concise sentence", "insights": [{"content": "...", "salience": 0.8, "tags": ["tag1"]}]}'
        )
        user_prompt = (
            "Existing semantic memories:\n"
            + "\n".join(sem_lines)
            + "\n\nRecent episodic memories:\n"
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
