"""Built-in pluggable MemoryBias modules."""

from openhuman.plugins.bias.default_bias import DefaultMemoryBiasPlugin

BIAS_PLUGIN_REGISTRY: dict[str, type] = {
    "default_memory_bias": DefaultMemoryBiasPlugin,
}

__all__ = ["BIAS_PLUGIN_REGISTRY", "DefaultMemoryBiasPlugin"]
