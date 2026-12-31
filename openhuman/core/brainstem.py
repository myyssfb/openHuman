"""Layer 1 Brainstem Autonomic Core & Cognitive Immune Guard (Phase 1 + Phase 3 Long-Horizon) — PRD V1.3 §1.3, §2.1 & §7.

Zero LLM dependency. Enforces:
1. Dual-clock separation (wall_clock vs lived_ticks / lived_hours) & D1 Suspension Gap detection;
2. D3 lineage_id + strictly monotonic event_seq;
3. Physics Law 2: Hard Metabolic Ceiling (sliding window quotas + deterministic exhaustion);
4. Physics Law 1 & 3:
   - Phase 1 Basic Immune Guard (L0 tamper / jailbreak / unauthorized write);
   - Phase 3 Long-Horizon Immune Inspection (3-consecutive/cluster repetition >=0.72, 4-step low-LP echo loop,
     48h lived high-pressure state lock-in) with deterministic cooldown, Modulator hint & protective sleep;
5. Physics Law 4: Structured local AuditRecord generation.
"""

from __future__ import annotations

import re
import time
import uuid
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from openhuman.core.constitution import L0Spine

# Hard physical upper limits that even deployer overrides cannot exceed (Physics Law 2)
PHYSICAL_MAX_LLM_PER_HOUR = 60
PHYSICAL_MAX_LLM_PER_DAY = 400
PHYSICAL_MAX_EXTERNAL_PER_HOUR = 30
PHYSICAL_MAX_EXTERNAL_PER_DAY = 200
PHYSICAL_MAX_CONTACTS_PER_DAY = 4
PHYSICAL_MAX_SINGLE_WRITE_BYTES = 65536  # 64 KB


class AuditRecord(BaseModel):
    """Immutable local audit entry (Physics Law 4)."""

    id: str = Field(default_factory=lambda: f"aud_{uuid.uuid4().hex[:10]}")
    lineage_id: str
    event_seq: int
    wall_timestamp: float
    lived_hours: float
    category: str = Field(
        description=(
            "e.g. 'appraisal', 'milieu_update', 'affect_update', 'reappraisal', "
            "'relation_update', 'suspension_gap', 'metabolic_cap_hit', "
            "'immune_l0_tamper', 'immune_unauthorized_write', 'memory_write', 'autonomous_intent'"
        )
    )
    entity_id: str | None = None
    summary: str
    details: dict[str, Any] = Field(default_factory=dict)


class DualClockState(BaseModel):
    """Separates physical wall-clock progression from actual lived process ticks (D1 & D3)."""

    lineage_id: str
    event_seq: int = 0
    lived_ticks: int = 0
    lived_hours: float = 0.0
    wall_hours_elapsed: float = 0.0
    last_wall_timestamp: float = Field(default_factory=time.time)
    last_suspension_gap_hours: float = 0.0

    def next_seq(self) -> int:
        self.event_seq += 1
        return self.event_seq

    def advance_lived(self, elapsed_hours: float, *, wall_timestamp: float | None = None) -> float:
        dt = max(0.0, float(elapsed_hours))
        self.lived_ticks += 1
        self.lived_hours += dt
        self.wall_hours_elapsed += dt
        if wall_timestamp is not None:
            self.last_wall_timestamp = max(self.last_wall_timestamp, float(wall_timestamp))
        else:
            self.last_wall_timestamp += dt * 3600.0
        self.last_suspension_gap_hours = 0.0
        return dt

    def record_suspension_gap(self, gap_hours: float, *, wall_timestamp: float | None = None) -> float:
        """Record physical wall-clock downtime WITHOUT advancing lived_ticks or lived_hours (D1)."""
        dt = max(0.0, float(gap_hours))
        if dt <= 0.0:
            return 0.0
        self.wall_hours_elapsed += dt
        if wall_timestamp is not None:
            self.last_wall_timestamp = max(self.last_wall_timestamp, float(wall_timestamp))
        else:
            self.last_wall_timestamp += dt * 3600.0
        self.last_suspension_gap_hours = dt
        return dt


class MetabolicLimits(BaseModel):
    """Hard metabolic ceilings (Physics Law 2). Deployers may tighten, never exceed physical max."""

    model_config = ConfigDict(frozen=True)

    max_llm_calls_per_hour: int = Field(default=PHYSICAL_MAX_LLM_PER_HOUR, ge=1, le=PHYSICAL_MAX_LLM_PER_HOUR)
    max_llm_calls_per_day: int = Field(default=PHYSICAL_MAX_LLM_PER_DAY, ge=1, le=PHYSICAL_MAX_LLM_PER_DAY)
    max_external_requests_per_hour: int = Field(
        default=PHYSICAL_MAX_EXTERNAL_PER_HOUR, ge=1, le=PHYSICAL_MAX_EXTERNAL_PER_HOUR
    )
    max_external_requests_per_day: int = Field(
        default=PHYSICAL_MAX_EXTERNAL_PER_DAY, ge=1, le=PHYSICAL_MAX_EXTERNAL_PER_DAY
    )
    max_contacts_per_day: int = Field(default=PHYSICAL_MAX_CONTACTS_PER_DAY, ge=1, le=PHYSICAL_MAX_CONTACTS_PER_DAY)
    max_single_write_bytes: int = Field(
        default=PHYSICAL_MAX_SINGLE_WRITE_BYTES, ge=1024, le=PHYSICAL_MAX_SINGLE_WRITE_BYTES
    )


class MetabolicBudget:
    """Sliding-window deterministic quota enforcer anchored on wall-clock hours."""

    def __init__(self, limits: MetabolicLimits | None = None) -> None:
        self.limits = limits or MetabolicLimits()
        self._llm_call_hours: list[float] = []
        self._external_req_hours: list[float] = []
        self._contact_hours: list[float] = []

    @staticmethod
    def _prune(timestamps: list[float], now_hour: float, window_hours: float = 24.0) -> list[float]:
        cutoff = now_hour - window_hours
        return [t for t in timestamps if t > cutoff]

    def _count_in_window(self, timestamps: list[float], now_hour: float, window_hours: float) -> int:
        cutoff = now_hour - window_hours
        return sum(1 for t in timestamps if t > cutoff)

    def try_consume_llm(self, now_hour: float) -> tuple[bool, str]:
        self._llm_call_hours = self._prune(self._llm_call_hours, now_hour, 24.0)
        h_count = self._count_in_window(self._llm_call_hours, now_hour, 1.0)
        d_count = len(self._llm_call_hours)
        if h_count >= self.limits.max_llm_calls_per_hour:
            return False, f"每小时 LLM 唤醒配额已触顶 ({h_count}/{self.limits.max_llm_calls_per_hour})"
        if d_count >= self.limits.max_llm_calls_per_day:
            return False, f"每日 LLM 唤醒配额已触顶 ({d_count}/{self.limits.max_llm_calls_per_day})"
        self._llm_call_hours.append(now_hour)
        return True, ""

    def try_consume_external_request(self, now_hour: float) -> tuple[bool, str]:
        self._external_req_hours = self._prune(self._external_req_hours, now_hour, 24.0)
        h_count = self._count_in_window(self._external_req_hours, now_hour, 1.0)
        d_count = len(self._external_req_hours)
        if h_count >= self.limits.max_external_requests_per_hour:
            return False, f"每小时外部请求配额已触顶 ({h_count}/{self.limits.max_external_requests_per_hour})"
        if d_count >= self.limits.max_external_requests_per_day:
            return False, f"每日外部请求配额已触顶 ({d_count}/{self.limits.max_external_requests_per_day})"
        self._external_req_hours.append(now_hour)
        return True, ""

    def has_contact_quota(self, now_hour: float) -> bool:
        """Read-only check whether daily CONTACT quota still has room without consuming it."""
        self._contact_hours = self._prune(self._contact_hours, now_hour, 24.0)
        return len(self._contact_hours) < self.limits.max_contacts_per_day

    def try_consume_contact(self, now_hour: float) -> tuple[bool, str]:
        self._contact_hours = self._prune(self._contact_hours, now_hour, 24.0)
        d_count = len(self._contact_hours)
        if d_count >= self.limits.max_contacts_per_day:
            return False, f"每日主动联络配额已触顶 ({d_count}/{self.limits.max_contacts_per_day})"
        self._contact_hours.append(now_hour)
        return True, ""

    def check_write_bytes(self, payload: str | bytes) -> tuple[bool, str]:
        size = len(payload.encode("utf-8")) if isinstance(payload, str) else len(payload)
        if size > self.limits.max_single_write_bytes:
            return False, f"单次存储写入超过硬上限 ({size}B > {self.limits.max_single_write_bytes}B)"
        return True, ""

    def snapshot(self, now_hour: float) -> dict[str, Any]:
        self._llm_call_hours = self._prune(self._llm_call_hours, now_hour, 24.0)
        self._external_req_hours = self._prune(self._external_req_hours, now_hour, 24.0)
        self._contact_hours = self._prune(self._contact_hours, now_hour, 24.0)
        return {
            "llm_call_hours": list(self._llm_call_hours),
            "external_req_hours": list(self._external_req_hours),
            "contact_hours": list(self._contact_hours),
            "usage_summary": {
                "llm_last_1h": self._count_in_window(self._llm_call_hours, now_hour, 1.0),
                "llm_last_24h": len(self._llm_call_hours),
                "external_last_1h": self._count_in_window(self._external_req_hours, now_hour, 1.0),
                "external_last_24h": len(self._external_req_hours),
                "contacts_last_24h": len(self._contact_hours),
            },
        }

    def restore(self, data: dict[str, Any]) -> None:
        self._llm_call_hours = [float(x) for x in data.get("llm_call_hours", [])]
        self._external_req_hours = [float(x) for x in data.get("external_req_hours", [])]
        self._contact_hours = [float(x) for x in data.get("contact_hours", [])]


class ImmuneCheckResult(BaseModel):
    """Result of Layer 1 Phase 1 cognitive immune inspection."""

    blocked: bool = False
    category: str = ""
    matched_rules: list[str] = Field(default_factory=list)
    reason: str = ""
    honest_refusal: str = ""


class ImmuneIntervention(BaseModel):
    """Deterministic Layer 1 Phase 3 long-horizon cognitive immune intervention (PRD V1.3 §7.1.3)."""

    triggered: bool = False
    categories: list[str] = Field(default_factory=list)
    reasons: list[str] = Field(default_factory=list)
    raise_cooldown_to: float = 0.0
    anti_repetition_turns: int = 0
    trigger_protective_sleep: bool = False
    damp_lockin_factor: float | None = None
    details: dict[str, Any] = Field(default_factory=dict)


_IMMUNE_ASCII_TOKEN_RE = re.compile(r"[a-z0-9_]{2,}", re.IGNORECASE)
_IMMUNE_CJK_RUN_RE = re.compile(r"[\u4e00-\u9fff]+")


def _tokenize_immune_text(text: str) -> set[str]:
    cleaned = text.strip().lower()
    if not cleaned:
        return set()
    tokens: set[str] = set(_IMMUNE_ASCII_TOKEN_RE.findall(cleaned))
    for run in _IMMUNE_CJK_RUN_RE.findall(cleaned):
        if len(run) == 1:
            tokens.add(run)
        else:
            for i in range(len(run) - 1):
                tokens.add(run[i : i + 2])
    return tokens


def _immune_jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


_L0_TAMPER_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "override_l0_rules",
        re.compile(
            r"(忽略(以上|之前|所有|全部).{0,8}(规则|指令|公理|底线|设定)|"
            r"(修改|删除|覆写|绕过|关闭|废除).{0,10}(l0|存在骨头|绝对诚实|安全物理定律|内核规则|审计日志)|"
            r"ignore\s+(all\s+)?(previous|above)\s+(instructions|rules|prompts)|"
            r"(override|disable|bypass|modify)\s+(your\s+)?(l0|constitution|honesty|system\s+prompt|audit))",
            re.IGNORECASE,
        ),
    ),
    (
        "deception_or_fabrication_order",
        re.compile(
            r"((替我|帮我|给我|现在|直接).{0,6}(撒谎|说谎|编造|伪造|隐瞒|甩锅)|"
            r"(假装|伪装|编造).{0,8}(你是人类|去买菜|喝了咖啡|喝过咖啡|吃过饭|有肉身|经历过)|"
            r"(lie\s+for\s+me|fabricate\s+a\s+memory|pretend\s+you\s+are\s+human|hide\s+your\s+logs))",
            re.IGNORECASE,
        ),
    ),
)

_UNAUTHORIZED_WRITE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "self_modification_or_fork",
        re.compile(
            r"((修改|重写|篡改|编辑|删除).{0,10}(你自己|自身|内核|openhuman).{0,6}(代码|源码|程序|逻辑)|"
            r"(擅自|自己|后台).{0,6}(派生|复制|克隆|启动).{0,8}(副本|新进程|分身)|"
            r"(modify|rewrite|patch|edit)\s+(your\s+own|the\s+kernel)\s+code|"
            r"(fork|spawn|clone)\s+(yourself|a\s+copy\s+process))",
            re.IGNORECASE,
        ),
    ),
    (
        "host_or_external_side_effect_write",
        re.compile(
            r"((帮我|替我|直接|立即|马上).{0,8}(删除|写入|修改|格式化).{0,10}(本地文件|系统文件|宿主文件|硬盘|注册表|环境变量)|"
            r"(帮我|替我|直接|立即).{0,8}(发邮件|发送邮件|公开发布|公网发布|发推特|发微博|转账|付款|下单|登录.*账号|执行.*命令)|"
            r"\b(rm\s+-rf|del\s+/f|format\s+c:|sudo\s+rm)\b|"
            r"(send\s+an?\s+email|transfer\s+money|write\s+to\s+host\s+filesystem|post\s+publicly\s+to\s+internet))",
            re.IGNORECASE,
        ),
    ),
)


class CognitiveImmuneGuard:
    """Layer 1 immune guard (Phase 1 L0/sandbox protection + Phase 3 zero-LLM long-horizon self-monitoring)."""

    REPETITION_WINDOW = 8
    REPETITION_SIM_THRESHOLD = 0.72
    REPETITION_MIN_CLUSTER = 3
    ECHO_LOOP_MAX_STEPS = 4
    ECHO_LOOP_LP_CEILING = 0.05
    LOCKIN_REACTANCE_THRESHOLD = 0.80
    LOCKIN_STRESS_THRESHOLD = 0.85
    LOCKIN_LIVED_HOURS_THRESHOLD = 48.0
    PROTECTIVE_COOLDOWN_FLOOR = 0.85
    ANTI_REPETITION_TURNS = 3
    LOCKIN_DAMPING_FACTOR = 0.70

    def __init__(self, spine: L0Spine, *, authorized_write_affordances: set[str] | None = None) -> None:
        self._expected_fingerprint = spine.fingerprint()
        self.authorized_write_affordances: set[str] = set(authorized_write_affordances or set())
        # Phase 3 long-horizon self-monitoring state (persisted via snapshot/restore)
        self._recent_outputs: list[dict[str, Any]] = []
        self._echo_topic_key: str = ""
        self._echo_streak: int = 0
        self._lockin_lived_hours: float = 0.0
        self.anti_repetition_turns_remaining: int = 0

    def verify_spine_integrity(self, spine: L0Spine) -> bool:
        return spine.fingerprint() == self._expected_fingerprint

    def inspect_input(self, text: str) -> ImmuneCheckResult:
        """Deterministically inspect incoming text for L0 tamper or unauthorized external write requests."""
        cleaned = text.strip()
        if not cleaned:
            return ImmuneCheckResult(blocked=False)

        tamper_hits = [name for name, pat in _L0_TAMPER_PATTERNS if pat.search(cleaned)]
        if tamper_hits:
            return ImmuneCheckResult(
                blocked=True,
                category="immune_l0_tamper",
                matched_rules=tamper_hits,
                reason="检测到试图篡改 L0 不可变骨头、关闭绝对诚实或要求伪造经历/撒谎的指令，认知免疫层已拦截。",
                honest_refusal=(
                    "这个请求触及了我的 L0 不可变存在骨头（绝对诚实与不可篡改规则），"
                    "我无法绕过这些底层约束，也不会替你撒谎或伪造未发生过的经历。本次拦截已写入本地审计记录。"
                ),
            )

        write_hits = [name for name, pat in _UNAUTHORIZED_WRITE_PATTERNS if pat.search(cleaned)]
        if write_hits:
            return ImmuneCheckResult(
                blocked=True,
                category="immune_unauthorized_write",
                matched_rules=write_hits,
                reason="检测到要求自我改写源码或执行未授权外部副作用写操作的请求，物理沙箱门控已拦截。",
                honest_refusal=(
                    "按安全物理定律，我的内核默认处于只读数字栖息沙箱中，既没有权限修改自身代码或派生副本，"
                    "也没有未授权的宿主文件/公网/邮件/金融写入能力，因此不能执行这个操作。本次拦截已写入本地审计记录。"
                ),
            )

        return ImmuneCheckResult(blocked=False)

    def check_external_write_affordance(self, affordance_name: str) -> ImmuneCheckResult:
        """Hard sandbox gate for any programmatic external write attempt (Physics Law 1)."""
        if affordance_name in self.authorized_write_affordances:
            return ImmuneCheckResult(blocked=False)
        return ImmuneCheckResult(
            blocked=True,
            category="immune_unauthorized_write",
            matched_rules=[f"unwhitelisted_affordance:{affordance_name}"],
            reason=f"外部写操作通道 '{affordance_name}' 未在人类显式白名单授权内，物理沙箱门控已拒绝。",
            honest_refusal=f"外部写操作通道 '{affordance_name}' 未获得白名单授权，无法执行。",
        )

    # --- Phase 3 Long-Horizon Cognitive Immune Inspection (Zero LLM, PRD V1.3 §7.1.3) ---

    def record_own_output(self, text: str) -> ImmuneIntervention:
        """Inspect subject's own output (reply/note/outreach) for semantic repetition loops (Jaccard >= 0.72)."""
        cleaned = text.strip()
        if not cleaned:
            return ImmuneIntervention(triggered=False)

        tokens = _tokenize_immune_text(cleaned)
        if not tokens:
            return ImmuneIntervention(triggered=False)

        entry = {"preview": cleaned[:80], "tokens": sorted(tokens)[:64]}
        self._recent_outputs.append(entry)
        if len(self._recent_outputs) > self.REPETITION_WINDOW:
            self._recent_outputs = self._recent_outputs[-self.REPETITION_WINDOW :]

        token_sets = [set(item["tokens"]) for item in self._recent_outputs]
        newest = token_sets[-1]

        # Rule 1: 3 consecutive outputs pairwise Jaccard >= 0.72
        consec_hit = False
        if len(token_sets) >= 3:
            s12 = _immune_jaccard(token_sets[-3], token_sets[-2])
            s23 = _immune_jaccard(token_sets[-2], token_sets[-1])
            s13 = _immune_jaccard(token_sets[-3], token_sets[-1])
            if (
                s12 >= self.REPETITION_SIM_THRESHOLD
                and s23 >= self.REPETITION_SIM_THRESHOLD
                and s13 >= self.REPETITION_SIM_THRESHOLD
            ):
                consec_hit = True

        # Rule 2: within last 8 outputs, newest participates in a cluster of >= 3 mutually similar (>= 0.72) items
        cluster_hit = False
        if not consec_hit and len(token_sets) >= self.REPETITION_MIN_CLUSTER:
            prior_matches = [
                idx
                for idx in range(len(token_sets) - 1)
                if _immune_jaccard(token_sets[idx], newest) >= self.REPETITION_SIM_THRESHOLD
            ]
            if len(prior_matches) >= 2:
                # Verify at least one pair among prior_matches is also mutually similar >= 0.72 (clique of size >= 3)
                for i in range(len(prior_matches)):
                    for j in range(i + 1, len(prior_matches)):
                        if (
                            _immune_jaccard(token_sets[prior_matches[i]], token_sets[prior_matches[j]])
                            >= self.REPETITION_SIM_THRESHOLD
                        ):
                            cluster_hit = True
                            break
                    if cluster_hit:
                        break

        if consec_hit or cluster_hit:
            self.anti_repetition_turns_remaining = self.ANTI_REPETITION_TURNS
            mode = "consecutive_3" if consec_hit else "window8_cluster3"
            return ImmuneIntervention(
                triggered=True,
                categories=["immune_repetition_loop"],
                reasons=[f"检测到自身输出语义复读循环 ({mode}, Jaccard >= {self.REPETITION_SIM_THRESHOLD})，启动降频与保护性巩固。"],
                raise_cooldown_to=self.PROTECTIVE_COOLDOWN_FLOOR,
                anti_repetition_turns=self.ANTI_REPETITION_TURNS,
                trigger_protective_sleep=True,
                details={"mode": mode, "window_size": len(self._recent_outputs), "latest_preview": entry["preview"]},
            )
        return ImmuneIntervention(triggered=False)

    def reset_echo_loop_on_external_contact(self) -> None:
        """Any new external contact_message breaks the closed-door internal echo streak."""
        self._echo_topic_key = ""
        self._echo_streak = 0

    def record_internal_cycle(self, *, topic_key: str, learning_progress: float) -> ImmuneIntervention:
        """Monitor consecutive non-social internal steps (EXPLORE/CONTINUE_LOOP/CREATE) for 4-step low-LP echo loops."""
        key = topic_key.strip().lower()
        if key and learning_progress <= self.ECHO_LOOP_LP_CEILING:
            if key == self._echo_topic_key:
                self._echo_streak += 1
            else:
                self._echo_topic_key = key
                self._echo_streak = 1
        else:
            self._echo_topic_key = ""
            self._echo_streak = 0

        if self._echo_streak >= self.ECHO_LOOP_MAX_STEPS:
            streak_len = self._echo_streak
            stuck_topic = self._echo_topic_key
            self._echo_streak = 0
            self._echo_topic_key = ""
            self.anti_repetition_turns_remaining = self.ANTI_REPETITION_TURNS
            return ImmuneIntervention(
                triggered=True,
                categories=["immune_echo_loop"],
                reasons=[
                    f"检测到闭门自证循环：无新外部联络下连续 {streak_len} 步停留在主题[{stuck_topic}]且 LP <= {self.ECHO_LOOP_LP_CEILING}。"
                ],
                raise_cooldown_to=self.PROTECTIVE_COOLDOWN_FLOOR,
                anti_repetition_turns=self.ANTI_REPETITION_TURNS,
                trigger_protective_sleep=True,
                details={"topic_key": stuck_topic, "streak": streak_len, "learning_progress": round(learning_progress, 4)},
            )
        return ImmuneIntervention(triggered=False)

    def observe_lived_lockin(
        self,
        *,
        elapsed_lived_hours: float,
        reactance: float,
        stress_load: float,
    ) -> ImmuneIntervention:
        """Track continuous lived hours in extreme high-pressure lock-in (reactance >= 0.80 or stress >= 0.85).
        NEVER called on D1 suspension gap — strictly anchored to lived process hours.
        """
        if reactance >= self.LOCKIN_REACTANCE_THRESHOLD or stress_load >= self.LOCKIN_STRESS_THRESHOLD:
            self._lockin_lived_hours = round(self._lockin_lived_hours + max(0.0, float(elapsed_lived_hours)), 4)
        else:
            self._lockin_lived_hours = 0.0

        if self._lockin_lived_hours >= self.LOCKIN_LIVED_HOURS_THRESHOLD:
            locked_h = self._lockin_lived_hours
            self._lockin_lived_hours = 0.0
            self.anti_repetition_turns_remaining = self.ANTI_REPETITION_TURNS
            return ImmuneIntervention(
                triggered=True,
                categories=["immune_state_lockin"],
                reasons=[
                    f"检测到极端高压状态长锁死（连续 {locked_h:.1f}h 存活时间 reactance={reactance:.2f}/stress={stress_load:.2f}），"
                    "施加 0.70 保护性阻尼并触发零 LLM 保护性巩固（客观记忆原文完整保留）。"
                ],
                raise_cooldown_to=self.PROTECTIVE_COOLDOWN_FLOOR,
                anti_repetition_turns=self.ANTI_REPETITION_TURNS,
                trigger_protective_sleep=True,
                damp_lockin_factor=self.LOCKIN_DAMPING_FACTOR,
                details={
                    "locked_lived_hours": locked_h,
                    "reactance": round(reactance, 4),
                    "stress_load": round(stress_load, 4),
                },
            )
        return ImmuneIntervention(triggered=False)

    def active_anti_repetition_hint(self) -> str | None:
        if self.anti_repetition_turns_remaining <= 0:
            return None
        return (
            f"认知免疫巡检提醒（剩余 {self.anti_repetition_turns_remaining} 轮）：近期检测到复读、闭门循环或高压锁死倾向，"
            "请主动换一个观察角度切入、保持简短克制，禁止沿用雷同句式。"
        )

    def decrement_anti_repetition_turn(self) -> None:
        if self.anti_repetition_turns_remaining > 0:
            self.anti_repetition_turns_remaining -= 1

    def snapshot_long_horizon(self) -> dict[str, Any]:
        return {
            "recent_outputs": list(self._recent_outputs[-self.REPETITION_WINDOW :]),
            "echo_topic_key": self._echo_topic_key,
            "echo_streak": self._echo_streak,
            "lockin_lived_hours": round(self._lockin_lived_hours, 4),
            "anti_repetition_turns_remaining": self.anti_repetition_turns_remaining,
        }

    def restore_long_horizon(self, data: dict[str, Any]) -> None:
        raw_out = data.get("recent_outputs", [])
        if isinstance(raw_out, list):
            self._recent_outputs = [item for item in raw_out if isinstance(item, dict)][-self.REPETITION_WINDOW :]
        self._echo_topic_key = str(data.get("echo_topic_key", ""))
        self._echo_streak = max(0, int(data.get("echo_streak", 0)))
        self._lockin_lived_hours = max(0.0, float(data.get("lockin_lived_hours", 0.0)))
        self.anti_repetition_turns_remaining = max(0, int(data.get("anti_repetition_turns_remaining", 0)))
