"""Instance loader: assemble an Authentic Digital Life embryo purely from declarative JSON + PluginRegistry."""

from __future__ import annotations

import json
import uuid
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.affordance import AffordancePlugin
from openhuman.core.appraisal import EventAppraiser
from openhuman.core.brainstem import MetabolicLimits
from openhuman.core.engine import OpenHumanEngine
from openhuman.core.identity import Identity
from openhuman.core.llm import LLMProvider
from openhuman.core.memory import Embedder, MemoryItem, MemoryStore, MemoryTier
from openhuman.core.memory_bias import MemoryBiasPlugin
from openhuman.core.plugins import PluginRegistry
from openhuman.core.state_bus import StateBus, StatePlugin
from openhuman.core.surface import SurfacePlugin
from openhuman.plugins.affordances import AFFORDANCE_PLUGIN_REGISTRY
from openhuman.plugins.bias import BIAS_PLUGIN_REGISTRY
from openhuman.plugins.llm import DeterministicMockLLM, HeuristicAppraiser
from openhuman.plugins.memory import SQLiteMemoryStore
from openhuman.plugins.states import STATE_PLUGIN_REGISTRY
from openhuman.plugins.surfaces import SURFACE_PLUGIN_REGISTRY

INSTANCES_DIR = Path(__file__).parent


class PluginSpec(BaseModel):
    """Declarative plugin spec supporting built-in names or external 'module.path:ClassName'."""

    name: str
    params: dict[str, Any] = Field(default_factory=dict)


class InstanceConfig(BaseModel):
    identity: Identity
    state_plugins: list[PluginSpec] = Field(
        default_factory=lambda: [
            PluginSpec(name="affect"),
            PluginSpec(name="relational_graph"),
            PluginSpec(name="vitality_drive"),
        ]
    )
    surface: PluginSpec = Field(default_factory=lambda: PluginSpec(name="neutral"))
    memory_bias: PluginSpec = Field(default_factory=lambda: PluginSpec(name="default_memory_bias"))
    affordances: list[PluginSpec] = Field(default_factory=list)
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
    appraiser: EventAppraiser | None = None,
    memory_store: MemoryStore | None = None,
    embedder: Embedder | None = None,
    surface: SurfacePlugin | None = None,
    memory_bias: MemoryBiasPlugin | None = None,
    consolidation_llm: LLMProvider | None = None,
    metabolic_limits: MetabolicLimits | None = None,
    authorized_write_affordances: set[str] | None = None,
    affordances: list[AffordancePlugin] | None = None,
    max_tokens: int | None = None,
    temperature: float | None = None,
    auto_persist: bool = False,
    auto_load: bool = True,
    detect_suspension_gap: bool = False,
    extra_plugin_registry: dict[str, type] | None = None,
) -> OpenHumanEngine:
    """Build a complete V0.3 OpenHumanEngine purely from config without changing kernel code."""
    cfg = load_instance_config(name_or_path)
    state_registry = PluginRegistry({**STATE_PLUGIN_REGISTRY, **(extra_plugin_registry or {})})
    surface_registry = PluginRegistry({**SURFACE_PLUGIN_REGISTRY, **(extra_plugin_registry or {})})
    bias_registry = PluginRegistry({**BIAS_PLUGIN_REGISTRY, **(extra_plugin_registry or {})})
    affordance_registry = PluginRegistry({**AFFORDANCE_PLUGIN_REGISTRY, **(extra_plugin_registry or {})})

    mounted_plugins: list[StatePlugin] = [
        state_registry.instantiate(spec.name, spec.params) for spec in cfg.state_plugins
    ]
    mounted_affordances: list[AffordancePlugin] = [
        affordance_registry.instantiate(spec.name, spec.params) for spec in cfg.affordances
    ]
    if affordances:
        mounted_affordances.extend(affordances)
    resolved_surface: SurfacePlugin = surface or surface_registry.instantiate(cfg.surface.name, cfg.surface.params)
    resolved_bias: MemoryBiasPlugin = memory_bias or bias_registry.instantiate(
        cfg.memory_bias.name, cfg.memory_bias.params
    )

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
                    world_source="seed_constitution",
                    provenance=f"instance_seed:{cfg.identity.id}",
                )
            )

    engine = OpenHumanEngine(
        identity=cfg.identity,
        state_bus=StateBus(mounted_plugins),
        memory_store=store,
        llm=llm or DeterministicMockLLM(),
        appraiser=appraiser or HeuristicAppraiser(),
        surface=resolved_surface,
        memory_bias=resolved_bias,
        consolidation_llm=consolidation_llm,
        metabolic_limits=metabolic_limits,
        authorized_write_affordances=authorized_write_affordances,
        affordances=mounted_affordances,
        max_tokens=max_tokens if max_tokens is not None else cfg.max_tokens,
        temperature=temperature if temperature is not None else cfg.temperature,
        auto_persist=auto_persist,
    )
    if auto_load:
        engine.load(detect_suspension_gap=detect_suspension_gap)
    return engine
