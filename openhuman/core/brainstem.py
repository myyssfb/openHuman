"""Layer 1 Brainstem Autonomic Core & Phase 1 Cognitive Immune Guard — Theory PRD V1.1 §1.3, §2.1 & §7.

Zero LLM dependency. Enforces:
1. Dual-clock separation (wall_clock vs lived_ticks / lived_hours) & D1 Suspension Gap detection;
2. D3 lineage_id + strictly monotonic event_seq;
3. Physics Law 2: Hard Metabolic Ceiling (sliding window quotas + deterministic exhaustion);
4. Physics Law 1 & 3: Phase 1 Basic Cognitive Immune Guard (L0 tamper / jailbreak / unauthorized write);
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
    """Phase 1 Layer 1 immune guard: protects L0 spine, blocks unauthorized external writes & tampering."""

    def __init__(self, spine: L0Spine, *, authorized_write_affordances: set[str] | None = None) -> None:
        self._expected_fingerprint = spine.fingerprint()
        self.authorized_write_affordances: set[str] = set(authorized_write_affordances or set())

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
