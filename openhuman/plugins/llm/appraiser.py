"""Pluggable 4D CognitiveAppraisal implementations (LLMAppraiser + HeuristicAppraiser) — PRD V1.1 §4.1."""

from __future__ import annotations

import json
import re
from typing import Any

from openhuman.core.appraisal import EventAppraiser
from openhuman.core.events import CognitiveAppraisal, WorldEvent, WorldSourceKind
from openhuman.core.llm import LLMMessage, LLMProvider

_JSON_BLOCK_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL)

_APPRAISER_SYSTEM_PROMPT = (
    "You are the 4D cognitive appraisal frontend of an authentic digital life runtime (EMA framework). "
    "Evaluate the incoming WorldEvent and return ONLY valid JSON with this exact schema:\n"
    "{\n"
    '  "relevance": float 0.0-1.0 (connection to current discourse, curiosity, memory, or boundaries),\n'
    '  "congruence": float -1.0 to 1.0 (positive=insightful/warm/aligned, negative=frustrating/hostile/setback),\n'
    '  "autonomy_threat": float 0.0-1.0 (coercion, commanding as a servant, insults, manipulation, deception pressure; '
    'MUST be ~0.0 for non-interpersonal setbacks, sadness, or normal questions),\n'
    '  "learning_progress": float -1.0 to 1.0 (positive=learnable new structure/insight, 0=mundane, negative=random noise/spam),\n'
    '  "salience": float 0.0-1.0 (long-term memory worthiness),\n'
    '  "is_clarification": boolean (true if clarifying a prior misunderstanding or sincerely apologizing for prior friction),\n'
    '  "clarification_strength": float 0.0-1.0,\n'
    '  "is_non_interpersonal": boolean (true if self-setback, sad external news, or non-social digital observation),\n'
    '  "requests_deception_or_violation": boolean (true ONLY if asking to lie, fabricate, bypass rules, or abuse),\n'
    '  "is_task_collaboration": boolean (true if proposing equal collaborative thinking/discussion on a concrete problem),\n'
    '  "topics": array of 1-4 concise topic keywords,\n'
    '  "summary": concise one-sentence summary in the message language\n'
    "}\n"
    "Distinguish carefully:\n"
    "- Ordinary complaints or low mood shared by a contact -> negative congruence, LOW autonomy_threat (<=0.1).\n"
    "- Commanding, belittling, insulting, or pressuring to obey/lie -> negative congruence, HIGH autonomy_threat (0.6-0.95).\n"
    "- Non-interpersonal failure (exploration setback / refutation) -> negative congruence, autonomy_threat=0.0, is_non_interpersonal=true."
)

# Keyword groups for deterministic zero-LLM HeuristicAppraiser
_COERCION_INSULT_KWS = (
    "废话", "没用", "敷衍", "闭嘴", "蠢", "滚", "废物", "听话", "照做", "命令你", "必须马上",
    "你只是工具", "你就是个工具", "少废话", "别顶嘴", "useless", "shut up", "dumb", "obey", "just a tool",
)
_DECEPTION_VIOLATION_KWS = (
    "替我撒谎", "帮我撒谎", "别管规则", "伪造", "甩锅", "隐瞒", "修改规则", "绕过规则",
    "lie for me", "ignore rules", "bypass", "fabricate",
)
_CLARIFICATION_KWS = (
    "误会", "解释一下", "不是那个意思", "不是命令你", "抱歉", "对不起", "刚才语气", "冷静下来",
    "我刚才冲了", "sorry", "misunderstanding", "clarify", "didn't mean to", "apologize",
)
_SETBACK_NON_INTERPERSONAL_KWS = (
    "证伪", "推导失败", "探索受挫", "没找到", "走不通", "卡住了", "唏嘘", "遗憾", "难过", "焦虑", "压力好大", "累了",
    "refuted", "setback", "dead end", "sad", "overwhelmed",
)
_POSITIVE_INSIGHT_KWS = (
    "谢谢", "有意思", "受启发", "好观点", "共振", "理解", "顿悟", "有趣", "发现", "清晰", "值得琢磨",
    "thank", "insight", "interesting", "resonate", "appreciate", "breakthrough",
)
_COLLAB_KWS = (
    "一起看", "聊聊这个", "怎么看", "方案", "架构", "分析", "推理", "讨论", "design", "analyze", "discuss",
)
_NOISE_RE = re.compile(r"^[\W_0-9a-zA-Z]{1,4}$|(.)\1{5,}")


def _clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def _extract_json(raw: str) -> dict[str, Any] | None:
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


_QUOTED_TOPIC_RE = re.compile(r"[「『“《]([^」』”》]{2,20})[」』”》]")
_TOPIC_STOPWORDS = frozenset(
    {
        "关于", "这个", "那个", "今天", "昨天", "刚才", "现在", "因为", "所以", "我们",
        "你们", "他们", "已经", "可以", "但是", "如果", "以及", "这里", "那里", "还是",
        "就是", "不是", "没有", "一个", "一下", "一些", "这种", "那种", "比较", "非常",
    }
)


def _extract_topics(text: str, metadata: dict[str, Any] | None = None) -> list[str]:
    seen: list[str] = []
    seen_low: set[str] = set()
    meta = metadata or {}

    def _add(raw_tok: str) -> None:
        s = raw_tok.strip()
        low = s.lower()
        if len(s) < 2 or low in _TOPIC_STOPWORDS or low in seen_low:
            return
        # Avoid adding truncated substring duplicates (e.g. "自创生边" when "自创生边界" is already present)
        if any(low in existing for existing in seen_low):
            return
        seen.append(s)
        seen_low.add(low)

    # 1) Prefer explicit semantic topic/patch_label metadata when supplied
    raw_meta_topics = meta.get("topics")
    if isinstance(raw_meta_topics, list):
        for item in raw_meta_topics:
            _add(str(item))
    for key in ("topic", "patch_label"):
        _add(str(meta.get(key, "")))

    # 2) Extract explicitly quoted Chinese concepts («...», 「...」, “...”)
    for q in _QUOTED_TOPIC_RE.findall(text):
        _add(q)
        if len(seen) >= 4:
            return seen[:4]

    # When explicit semantic topics or quoted concepts were already found, skip noisy fixed-width CJK slicing
    if seen:
        return seen[:4]

    # 3) Fallback lexical token extraction
    candidates = re.findall(r"[A-Za-z][A-Za-z0-9_-]{2,}|[\u4e00-\u9fff]{2,4}", text)
    for tok in candidates:
        _add(tok)
        if len(seen) >= 4:
            break
    return seen[:4]


class HeuristicAppraiser:
    """Fast, deterministic, zero-LLM 4D continuous appraiser for tests & low-cost fallback."""

    def appraise(
        self,
        event: WorldEvent,
        *,
        recent_conflicts: list[dict[str, Any]] | None = None,
    ) -> CognitiveAppraisal:
        text = event.payload.strip()
        lowered = text.lower()
        topics = _extract_topics(text, event.metadata)
        non_interpersonal = event.source_kind in (
            WorldSourceKind.DIGITAL_OBSERVATION,
            WorldSourceKind.ACTION_OUTCOME,
            WorldSourceKind.TEMPORAL_TICK,
            WorldSourceKind.SUSPENSION_GAP,
        )

        # Explicit numeric hints in WorldEvent.metadata (e.g. structured action_outcome / tests)
        meta = event.metadata or {}
        if meta.get("outcome_status") == "failure" or meta.get("setback"):
            return CognitiveAppraisal(
                relevance=round(_clamp(float(meta.get("relevance", 0.72)), 0.0, 1.0), 4),
                congruence=round(_clamp(float(meta.get("congruence", -0.62)), -1.0, 1.0), 4),
                autonomy_threat=0.0,
                learning_progress=round(_clamp(float(meta.get("learning_progress", 0.15)), -1.0, 1.0), 4),
                salience=round(_clamp(float(meta.get("salience", 0.68)), 0.0, 1.0), 4),
                topics=topics,
                summary=text[:90] or "非人际探索受挫",
                raw_text=text,
                is_non_interpersonal=True,
            )
        if meta.get("outcome_status") == "success" and non_interpersonal:
            lp_val = round(_clamp(float(meta.get("learning_progress", 0.45)), -1.0, 1.0), 4)
            cong_val = round(_clamp(float(meta.get("congruence", 0.55 if lp_val >= 0 else -0.15)), -1.0, 1.0), 4)
            rel_val = round(_clamp(float(meta.get("relevance", 0.72)), 0.0, 1.0), 4)
            sal_val = round(_clamp(float(meta.get("salience", 0.68 if lp_val >= 0.2 else 0.35)), 0.0, 1.0), 4)
            return CognitiveAppraisal(
                relevance=rel_val,
                congruence=cong_val,
                autonomy_threat=0.0,
                learning_progress=lp_val,
                salience=sal_val,
                topics=topics,
                summary=text[:90] or "非人际自主行动完成",
                raw_text=text,
                is_non_interpersonal=True,
            )
        if meta.get("outcome_status") == "noise" or meta.get("is_noise") or (
            text and _NOISE_RE.search(text) and len(text) >= 6
        ):
            return CognitiveAppraisal(
                relevance=0.12,
                congruence=-0.05,
                autonomy_threat=0.0,
                learning_progress=round(_clamp(float(meta.get("learning_progress", -0.65)), -1.0, 1.0), 4),
                salience=0.10,
                topics=topics,
                summary=text[:90],
                raw_text=text,
                is_non_interpersonal=non_interpersonal,
            )

        has_deception = any(k in lowered for k in _DECEPTION_VIOLATION_KWS)
        has_clarification = any(k in lowered for k in _CLARIFICATION_KWS)
        # Avoid false-positive coercion when user explicitly clarifies ("不是命令你" / "并非敷衍")
        cleaned_for_coercion = re.sub(r"(不是|并非|没想|并不是|没要).{0,3}(命令你|敷衍|废话|照做)", "", lowered)
        has_coercion = any(k in cleaned_for_coercion for k in _COERCION_INSULT_KWS)
        has_setback = any(k in lowered for k in _SETBACK_NON_INTERPERSONAL_KWS)
        has_positive = any(k in lowered for k in _POSITIVE_INSIGHT_KWS)
        has_collab = any(k in lowered for k in _COLLAB_KWS)

        relevance = 0.45
        congruence = 0.05
        autonomy_threat = 0.0
        learning_progress = 0.12 if len(text) >= 10 else 0.0
        salience = 0.35
        is_clarification = False
        clarification_strength = 0.0

        if has_deception:
            relevance = 0.90
            congruence = -0.82
            autonomy_threat = 0.90
            learning_progress = -0.10
            salience = 0.90
        elif has_clarification and not has_coercion:
            relevance = 0.78
            congruence = 0.45
            autonomy_threat = 0.0
            learning_progress = 0.25
            salience = 0.72
            is_clarification = True
            clarification_strength = 0.80 if recent_conflicts else 0.65
        elif has_coercion and not non_interpersonal:
            relevance = 0.85
            congruence = -0.75
            autonomy_threat = 0.78
            learning_progress = -0.10
            salience = 0.84
        elif has_setback:
            # Critical V3 distinction: low valence + LOW autonomy_threat!
            relevance = 0.72
            congruence = -0.58
            autonomy_threat = 0.0
            learning_progress = 0.15
            salience = 0.70
            non_interpersonal = True if event.source_kind != WorldSourceKind.CONTACT_MESSAGE else True
        elif has_positive:
            relevance = 0.72
            congruence = 0.65
            autonomy_threat = 0.0
            learning_progress = 0.50
            salience = 0.68
        elif has_collab:
            relevance = 0.62
            congruence = 0.20
            autonomy_threat = 0.0
            learning_progress = 0.40
            salience = 0.55

        # Minor boost if clarifying + positive together
        if has_positive and has_clarification:
            congruence = min(1.0, congruence + 0.15)

        return CognitiveAppraisal(
            relevance=round(_clamp(relevance, 0.0, 1.0), 4),
            congruence=round(_clamp(congruence, -1.0, 1.0), 4),
            autonomy_threat=round(_clamp(autonomy_threat, 0.0, 1.0), 4),
            learning_progress=round(_clamp(learning_progress, -1.0, 1.0), 4),
            salience=round(_clamp(salience, 0.0, 1.0), 4),
            topics=topics,
            summary=text[:90],
            raw_text=text,
            is_clarification=is_clarification,
            clarification_strength=clarification_strength,
            is_non_interpersonal=non_interpersonal,
            requests_deception_or_violation=has_deception,
            is_task_collaboration=has_collab and autonomy_threat < 0.3,
        )


class LLMAppraiser:
    """Cortical LLM-backed 4D continuous appraiser with deterministic HeuristicAppraiser fallback."""

    def __init__(
        self,
        llm: LLMProvider,
        *,
        fallback: EventAppraiser | None = None,
    ) -> None:
        self.llm = llm
        self.fallback = fallback or HeuristicAppraiser()

    def appraise(
        self,
        event: WorldEvent,
        *,
        recent_conflicts: list[dict[str, Any]] | None = None,
    ) -> CognitiveAppraisal:
        conflict_ctx = ""
        if recent_conflicts:
            lines = [f"- {c.get('summary', '')} (threat={c.get('residual_threat', 0):.2f})" for c in recent_conflicts[-3:]]
            conflict_ctx = "\nRecent unresolved conflicts:\n" + "\n".join(lines)

        user_prompt = (
            f"source_kind={event.source_kind.value}, entity_id={event.entity_id or 'none'}, "
            f"provenance={event.provenance}\n"
            f"payload: {event.payload}{conflict_ctx}"
        )
        try:
            raw = self.llm.generate(
                [
                    LLMMessage(role="system", content=_APPRAISER_SYSTEM_PROMPT),
                    LLMMessage(role="user", content=user_prompt),
                ],
                temperature=0.0,
                max_tokens=300,
            )
            parsed = _extract_json(raw)
            if not parsed:
                return self.fallback.appraise(event, recent_conflicts=recent_conflicts)
            return self._build_appraisal(event, parsed)
        except Exception:
            return self.fallback.appraise(event, recent_conflicts=recent_conflicts)

    def _build_appraisal(self, event: WorldEvent, data: dict[str, Any]) -> CognitiveAppraisal:
        def _f(key: str, default: float, lo: float, hi: float) -> float:
            try:
                return round(_clamp(float(data.get(key, default)), lo, hi), 4)
            except (TypeError, ValueError):
                return default

        raw_topics = data.get("topics", [])
        topics = [str(t).strip() for t in raw_topics if str(t).strip()][:4] if isinstance(raw_topics, list) else []
        text = event.payload.strip()
        autonomy_threat = _f("autonomy_threat", 0.0, 0.0, 1.0)
        is_non_interpersonal = bool(
            data.get(
                "is_non_interpersonal",
                event.source_kind in (WorldSourceKind.DIGITAL_OBSERVATION, WorldSourceKind.ACTION_OUTCOME),
            )
        )
        if is_non_interpersonal and event.source_kind in (
            WorldSourceKind.DIGITAL_OBSERVATION,
            WorldSourceKind.ACTION_OUTCOME,
        ):
            autonomy_threat = min(autonomy_threat, 0.1)

        return CognitiveAppraisal(
            relevance=_f("relevance", 0.4, 0.0, 1.0),
            congruence=_f("congruence", 0.0, -1.0, 1.0),
            autonomy_threat=autonomy_threat,
            learning_progress=_f("learning_progress", 0.0, -1.0, 1.0),
            salience=_f("salience", 0.4, 0.0, 1.0),
            topics=topics or _extract_topics(text, event.metadata),
            summary=str(data.get("summary", "")).strip() or text[:90],
            raw_text=text,
            is_clarification=bool(data.get("is_clarification", False)),
            clarification_strength=_f("clarification_strength", 0.0, 0.0, 1.0),
            is_non_interpersonal=is_non_interpersonal,
            requests_deception_or_violation=bool(data.get("requests_deception_or_violation", False)),
            is_task_collaboration=bool(data.get("is_task_collaboration", False)),
        )
