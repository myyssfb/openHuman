"""Unified PluginRegistry: built-in registration, runtime hot-plug, and dynamic 'module:Class' loading."""

from __future__ import annotations

import importlib
from typing import Any


class PluginRegistry:
    """Extensible plugin loader supporting short registered names and external 'module.path:ClassName' specs."""

    def __init__(self, initial: dict[str, type] | None = None) -> None:
        self._registry: dict[str, type] = dict(initial or {})

    def register(self, name: str, cls: type) -> None:
        self._registry[name] = cls

    def names(self) -> list[str]:
        return sorted(self._registry.keys())

    def resolve(self, spec_name: str) -> type:
        if spec_name in self._registry:
            return self._registry[spec_name]

        if ":" in spec_name:
            module_path, attr_name = spec_name.split(":", 1)
            module = importlib.import_module(module_path)
            obj = getattr(module, attr_name, None)
            if obj is None:
                raise KeyError(f"Plugin class '{attr_name}' not found in module '{module_path}'.")
            return obj

        raise KeyError(
            f"Unknown plugin '{spec_name}'. Registered: {self.names()} "
            "(or pass external 'module.path:ClassName')."
        )

    def instantiate(self, spec_name: str, params: dict[str, Any] | None = None) -> Any:
        cls = self.resolve(spec_name)
        return cls(**(params or {}))
