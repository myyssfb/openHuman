"""Instance loader: instantiate distinct personas purely via JSON seed + plugin mount list."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.engine import OpenHumanEngine
from openhuman.core.identity import Identity
from openhuman.core.llm import EventClassifier, LLMProvider
from openhuman.core.memory import Embedder, MemoryItem, MemoryStore, MemoryTier
from openhuman.core.state_bus import StateBus, StatePlugin
from openhuman.plugins.llm import DeterministicMockLLM, HeuristicEventClassifier
from openhuman.plugins.memory import SQLiteMemoryStore
from openhuman.plugins.states import STATE_PLUGIN_REGISTRY

INSTANCES_DIR = Path(__file__).parent


class StatePluginSpec(BaseModel):
    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class InstanceConfig(BaseModel):
    identity: Identity
    state_plugins: list[StatePluginSpec] = Field(default_factory=list)
    seed_core_memories: list[str] = Field(default_factory=list)
    max_tokens: int = 1024
    temperature: float = 0.7


def load_instance_config(name_or_path: str | Path) -> InstanceConfig:
    path = Path(name_or_path)
    if not path.exists():
        candidate = INSTANCES_DIR / f"{name_or_path}.json"
        if candidate.exists():
            path = candidate
        else:
            raise FileNotFoundError(f"Instance config not found: {name_or_path}")
    raw = json.loads(path.read_text(encoding="utf-8"))
    return InstanceConfig.model_validate(raw)


def build_engine_from_config(
    name_or_path: str | Path,
    *,
    llm: LLMProvider | None = None,
    classifier: EventClassifier | None = None,
    memory_store: MemoryStore | None = None,
    embedder: Embedder | None = None,
    consolidation_llm: LLMProvider | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    extra_plugin_registry: dict[str, type] | None = None,
) -> OpenHumanEngine:
    """Build a complete OpenHumanEngine purely from config without changing kernel code."""
    cfg = load_instance_config(name_or_path)
    registry = {**STATE_PLUGIN_REGISTRY, **(extra_plugin_registry or {})}

    mounted_plugins: list[StatePlugin] = []
    for spec in cfg.state_plugins:
        plugin_cls = registry.get(spec.name)
        if plugin_cls is None:
            raise KeyError(f"Unknown state plugin '{spec.name}'. Registered: {sorted(registry)}")
        mounted_plugins.append(plugin_cls(**spec.params))

    store = memory_store or SQLiteMemoryStore(":memory:", embedder=embedder)
    existing_core = {m.content for m in store.get_core(cfg.identity.id)}
    for mem_text in cfg.seed_core_memories:
        if mem_text not in existing_core:
            store.add(
                MemoryItem(
                    id=f"core_{uuid.uuid4().hex[:8]}",
                    instance_id=cfg.identity.id,
                    tier=MemoryTier.CORE,
                    content=mem_text,
                    salience=1.0,
                    half_life_hours=87600.0,
                )
            )

    return OpenHumanEngine(
        identity=cfg.identity,
        state_bus=StateBus(mounted_plugins),
        memory_store=store,
        llm=llm or DeterministicMockLLM(),
        classifier=classifier or HeuristicEventClassifier(),
        consolidation_llm=consolidation_llm,
        max_tokens=max_tokens if max_tokens is not None else cfg.max_tokens,
        temperature=temperature if temperature is not None else cfg.temperature,
    )
