"""Built-in Phase 2 local sandbox AffordancePlugin implementations (Theory PRD V1.2.1 §7.3)."""

from openhuman.plugins.affordances.readonly_feed import FeedItem, ReadOnlyFeedAffordance
from openhuman.plugins.affordances.sandbox_notebook import SandboxNotebookAffordance

AFFORDANCE_PLUGIN_REGISTRY: dict[str, type] = {
    "readonly_feed": ReadOnlyFeedAffordance,
    "sandbox_notebook": SandboxNotebookAffordance,
}

__all__ = [
    "AFFORDANCE_PLUGIN_REGISTRY",
    "FeedItem",
    "ReadOnlyFeedAffordance",
    "SandboxNotebookAffordance",
]
