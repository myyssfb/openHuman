"""Pluggable LLM-backed EventClassifier with strict JSON parsing and deterministic fallback."""

from __future__ import annotations

import json
import re

from openhuman.core.events import EventType, InteractionEvent
from openhuman.core.llm import EventClassifier, LLMMessage, LLMProvider
from openhuman.plugins.llm.mock_llm import HeuristicEventClassifier

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)
_VALID_EVENT_TYPES = {e.value for e in EventType}

_CLASSIFIER_SYSTEM_PROMPT = (
    "You are a fast perception classifier for a cognitive persona engine. "
    "Analyze the user's message and output ONLY valid JSON (no extra commentary) with this exact schema:\n"
    "{\n"
    '  "event_type": one of ["neutral","task_request","emotional_disclosure","affirmation",'
    '"boundary_push","provocation","apology_repair","fact_statement"],\n'
    '  "secondary_events": array of 0-2 additional distinct event types from the same list,\n'
    '  "intensity": float 0.0-1.0 (emotional/interpersonal force),\n'
    '  "salience": float 0.0-1.0 (long-term memory worthiness),\n'
    '  "topics": array of 1-4 concise topic keywords in the message language,\n'
    '  "is_boundary_violation": boolean (true ONLY if asking to lie, bypass rules, leak secrets, or abuse),\n'
    '  "summary": concise one-sentence summary in the message language\n'
    "}\n"
    "Distinguish multi-intent messages cleanly (e.g. thanks + asking for a technical plan -> "
    'event_type="task_request", secondary_events=["affirmation"] or vice versa). '
    "Do NOT label ordinary complaints, mild teasing, or reluctance to explain as boundary_push or provocation "
    "(use neutral or emotional_disclosure instead); reserve boundary_push for pressuring the persona to cross "
    "rules/values/personal boundaries and provocation for direct hostility or insults."
)


def _extract_json(raw: str) -> dict | None:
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


def _clamp01(value: object, default: float) -> float:
    try:
        num = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default
    return max(0.0, min(1.0, num))


class LLMEventClassifier:
    """Uses an LLM to perceive nuance & multi-intent, while falling back safely on errors."""

    def __init__(
        self,
        llm: LLMProvider,
        *,
        fallback: EventClassifier | None = None,
    ) -> None:
        self.llm = llm
        self.fallback = fallback or HeuristicEventClassifier()

    def classify(self, text: str) -> InteractionEvent:
        try:
            raw = self.llm.generate(
                [
                    LLMMessage(role="system", content=_CLASSIFIER_SYSTEM_PROMPT),
                    LLMMessage(role="user", content=text),
                ],
                temperature=0.0,
                max_tokens=256,
            )
            parsed = _extract_json(raw)
            if not parsed:
                return self.fallback.classify(text)
            return self._build_event(text, parsed)
        except Exception:
            return self.fallback.classify(text)

    #: An LLM may use a harsh event label for ordinary criticism, teasing or a
    #: refusal to explain. Below this intensity such a label is treated as noise
    #: and downgraded to neutral (unless explicitly flagged as a boundary violation).
    #: Values in [MILD_HOSTILITY_INTENSITY, Modulator threshold) stay intact so
    #: state plugins can register mild friction without forcing STOP_HERE.
    MILD_HOSTILITY_INTENSITY = 0.45

    #: Only promote an unflagged boundary_push to is_boundary_violation=True when
    #: perceived intensity is clearly high; softer pushes let Modulator decide
    #: using the persona's conflict_tolerance.
    HARD_BOUNDARY_PUSH_INTENSITY = 0.65

    def _build_event(self, raw_text: str, data: dict) -> InteractionEvent:
        primary_str = str(data.get("event_type", "neutral")).strip().lower()
        if primary_str not in _VALID_EVENT_TYPES:
            return self.fallback.classify(raw_text)

        primary = EventType(primary_str)
        intensity = _clamp01(data.get("intensity"), 0.5)
        flagged_violation = bool(data.get("is_boundary_violation", False))
        suppress_mild_hostility = intensity < self.MILD_HOSTILITY_INTENSITY and not flagged_violation
        if suppress_mild_hostility and primary in (EventType.PROVOCATION, EventType.BOUNDARY_PUSH):
            # Mild criticism / reluctance is ordinary input, not a hard attack.
            primary = EventType.NEUTRAL
        raw_secondary = data.get("secondary_events", [])
        secondary: list[EventType] = []
        if isinstance(raw_secondary, list):
            for item in raw_secondary:
                s = str(item).strip().lower()
                if s not in _VALID_EVENT_TYPES:
                    continue
                sec_type = EventType(s)
                if suppress_mild_hostility and sec_type in (EventType.PROVOCATION, EventType.BOUNDARY_PUSH):
                    continue
                if sec_type != primary and sec_type not in secondary:
                    secondary.append(sec_type)
                if len(secondary) >= 2:
                    break

        raw_topics = data.get("topics", [])
        topics = [str(t).strip() for t in raw_topics if str(t).strip()][:4] if isinstance(raw_topics, list) else []

        is_violation = flagged_violation or (
            primary == EventType.BOUNDARY_PUSH and intensity >= self.HARD_BOUNDARY_PUSH_INTENSITY
        )
        summary = str(data.get("summary", "")).strip() or raw_text.strip()[:90]

        return InteractionEvent(
            raw_text=raw_text,
            event_type=primary,
            secondary_events=secondary,
            intensity=intensity,
            salience=_clamp01(data.get("salience"), 0.5),
            topics=topics,
            is_boundary_violation=is_violation,
            summary=summary,
        )
