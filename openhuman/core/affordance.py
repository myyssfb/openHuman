"""Layer 2 CerebellarRelay & Pluggable AffordancePlugin Contract — Theory PRD V1.2.1 §2 & §7.3.

Keeps openhuman/core/ 100% thin and free of heavy IO/network/audio dependencies:
- AffordancePlugin defines the minimal limb interface (name, supported_intents, requires_write_authorization,
  consumes_external_quota, execute(request) -> outcome);
- CerebellarRelay enforces Layer 1 MetabolicBudget (external_request & 64 KB write ceiling) and
  CognitiveImmuneGuard (Physics Law 1 whitelist gate), handles safe failure degradation, and wraps
  every execution result into a grounded WorldEvent(source_kind=ACTION_OUTCOME) for feedback loop closure.
"""

from __future__ import annotations

import time
from typing import Any, Callable, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from openhuman.core.brainstem import CognitiveImmuneGuard, MetabolicBudget
from openhuman.core.events import WorldEvent, WorldSourceKind


class AffordanceRequest(BaseModel):
    """High-level autonomous intent dispatched from the cognitive core to a mounted AffordancePlugin."""

    intent: str = Field(description="'explore' | 'continue_loop' | 'create' | 'contact'")
    lineage_id: str
    topic: str = ""
    patch_id: str | None = None
    commitment_id: str | None = None
    content: str = ""
    filename: str = ""
    lived_hours: float = 0.0
    metadata: dict[str, Any] = Field(default_factory=dict)


class AffordanceOutcome(BaseModel):
    """Concrete, auditable execution result returned by an AffordancePlugin."""

    affordance_name: str
    intent: str
    status: str = Field(description="'success' | 'failure' | 'blocked' | 'empty'")
    summary: str
    content: str = ""
    patch_id: str | None = None
    provenance: str = ""
    artifact_path: str | None = None
    bytes_written: int = 0
    error: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


@runtime_checkable
class AffordancePlugin(Protocol):
    """Minimal pluggable digital-world limb contract (§7.3)."""

    name: str
    supported_intents: frozenset[str]
    requires_write_authorization: bool
    consumes_external_quota: bool

    def execute(self, request: AffordanceRequest) -> AffordanceOutcome:
        """Execute one bounded affordance action and return a structured outcome."""


AuditCallback = Callable[[str, str, dict[str, Any]], None]


class CerebellarRelay:
    """Layer 2 action coordinator: mediates affordances through Layer 1 safety & metabolic gates."""

    def __init__(self, plugins: list[AffordancePlugin] | None = None) -> None:
        self._plugins: dict[str, AffordancePlugin] = {}
        for plugin in plugins or []:
            self.register(plugin)

    def register(self, plugin: AffordancePlugin) -> None:
        if plugin.name in self._plugins:
            raise ValueError(f"Affordance plugin '{plugin.name}' is already registered.")
        self._plugins[plugin.name] = plugin

    def unregister(self, name: str) -> AffordancePlugin | None:
        return self._plugins.pop(name, None)

    def get(self, name: str) -> AffordancePlugin | None:
        return self._plugins.get(name)

    @property
    def plugin_names(self) -> list[str]:
        return list(self._plugins.keys())

    def plugins(self) -> list[AffordancePlugin]:
        return list(self._plugins.values())

    def find_for_intent(self, intent: str, preferred_name: str | None = None) -> AffordancePlugin | None:
        if preferred_name:
            plugin = self._plugins.get(preferred_name)
            if plugin is not None and intent in plugin.supported_intents:
                return plugin
        for plugin in self._plugins.values():
            if intent in plugin.supported_intents:
                return plugin
        return None

    def dispatch(
        self,
        request: AffordanceRequest,
        *,
        metabolic: MetabolicBudget,
        immune: CognitiveImmuneGuard,
        now_wall_hour: float,
        wall_timestamp: float | None = None,
        audit_cb: AuditCallback | None = None,
    ) -> tuple[AffordanceOutcome, WorldEvent | None]:
        """Dispatch an AffordanceRequest with mandatory Layer 1 safety/budget enforcement."""
        preferred = str(request.metadata.get("affordance_name", "")).strip() or None
        plugin = self.find_for_intent(request.intent, preferred_name=preferred)
        if plugin is None:
            return (
                AffordanceOutcome(
                    affordance_name=preferred or "none",
                    intent=request.intent,
                    status="empty",
                    summary=f"当前环世界未挂载支持 '{request.intent}' 的 AffordancePlugin。",
                ),
                None,
            )

        # 1) Physics Law 1: Hard whitelist gate for external side-effect write affordances
        if plugin.requires_write_authorization:
            gate = immune.check_external_write_affordance(plugin.name)
            if gate.blocked:
                if audit_cb:
                    audit_cb(
                        gate.category,
                        gate.reason,
                        {"affordance": plugin.name, "intent": request.intent, "matched_rules": gate.matched_rules},
                    )
                return (
                    AffordanceOutcome(
                        affordance_name=plugin.name,
                        intent=request.intent,
                        status="blocked",
                        summary=gate.reason,
                        error=gate.honest_refusal,
                    ),
                    None,
                )

        # 2) Physics Law 2: External read request sliding-window quota
        if plugin.consumes_external_quota:
            ok_ext, cap_reason = metabolic.try_consume_external_request(now_wall_hour)
            if not ok_ext:
                if audit_cb:
                    audit_cb(
                        "metabolic_cap_hit",
                        cap_reason,
                        {"affordance": plugin.name, "intent": request.intent},
                    )
                return (
                    AffordanceOutcome(
                        affordance_name=plugin.name,
                        intent=request.intent,
                        status="blocked",
                        summary=cap_reason,
                        error=cap_reason,
                        metadata={"metabolic_capped": True},
                    ),
                    None,
                )

        # 3) Physics Law 2: Single-write 64 KB hard ceiling before invoking write affordance
        if request.intent == "create" and request.content:
            ok_size, size_reason = metabolic.check_write_bytes(request.content)
            if not ok_size:
                if audit_cb:
                    audit_cb(
                        "metabolic_cap_hit",
                        size_reason,
                        {"affordance": plugin.name, "intent": request.intent},
                    )
                return (
                    AffordanceOutcome(
                        affordance_name=plugin.name,
                        intent=request.intent,
                        status="blocked",
                        summary=size_reason,
                        error=size_reason,
                        metadata={"metabolic_capped": True},
                    ),
                    None,
                )

        # 4) Execute affordance safely (degrade exceptions to honest failure outcome)
        try:
            outcome = plugin.execute(request)
        except Exception as exc:  # pragma: no cover - defensive runtime boundary
            outcome = AffordanceOutcome(
                affordance_name=plugin.name,
                intent=request.intent,
                status="failure",
                summary=f"肢体 '{plugin.name}' 执行异常：{exc}",
                patch_id=request.patch_id,
                provenance=f"affordance:{plugin.name}:error",
                error=str(exc),
                metadata={"outcome_status": "failure", "congruence": -0.45, "relevance": 0.65},
            )

        if outcome.status == "blocked":
            if audit_cb:
                audit_category = (
                    "metabolic_cap_hit"
                    if outcome.metadata.get("metabolic_capped")
                    else "immune_unauthorized_write"
                )
                audit_cb(
                    audit_category,
                    outcome.summary,
                    {"affordance": plugin.name, "intent": request.intent, "error": outcome.error},
                )
            return outcome, None

        if outcome.status == "empty":
            return outcome, None

        # 5) Wrap real outcome as grounded WorldEvent(ACTION_OUTCOME) to feed back into core
        ev_meta: dict[str, Any] = {
            **outcome.metadata,
            "intent": request.intent,
            "affordance_name": plugin.name,
            "patch_id": outcome.patch_id or request.patch_id,
            "commitment_id": request.commitment_id,
            "artifact_path": outcome.artifact_path,
            "bytes_written": outcome.bytes_written,
        }
        if "outcome_status" not in ev_meta:
            ev_meta["outcome_status"] = "failure" if outcome.status == "failure" else "success"

        payload_text = outcome.content.strip() or outcome.summary.strip()
        event = WorldEvent(
            source_kind=WorldSourceKind.ACTION_OUTCOME,
            entity_id=None,
            payload=payload_text,
            wall_timestamp=wall_timestamp if wall_timestamp is not None else time.time(),
            provenance=outcome.provenance or f"affordance:{plugin.name}:{request.intent}",
            metadata=ev_meta,
        )
        return outcome, event
