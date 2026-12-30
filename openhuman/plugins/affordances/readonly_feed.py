"""ReadOnlyFeedAffordance: Zero-write local read-only directory & structured patch source (PRD V1.2.1 §7.3)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from openhuman.core.affordance import AffordanceOutcome, AffordanceRequest


class FeedItem(BaseModel):
    """Single immutable read-only observation inside an information patch."""

    patch_id: str
    title: str = ""
    content: str
    source_ref: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class ReadOnlyFeedAffordance:
    """Whitelisted read-only digital information habitat (zero write capability, zero network dependency).

    Supports:
    - Structured in-memory patch feeds (for deterministic simulation, testing, or local curated streams);
    - Whitelisted read-only local directory of .md / .txt documents (strictly Path.resolve() jailed).
    """

    name = "readonly_feed"
    supported_intents: frozenset[str] = frozenset({"explore", "continue_loop"})
    requires_write_authorization: bool = False
    consumes_external_quota: bool = True

    MAX_FILE_READ_BYTES = 16384

    def __init__(
        self,
        *,
        root_dir: str | Path | None = None,
        patches: dict[str, list[FeedItem]] | None = None,
        patch_labels: dict[str, str] | None = None,
        patch_scents: dict[str, float] | None = None,
    ) -> None:
        self._root_dir: Path | None = Path(root_dir).resolve() if root_dir is not None else None
        self._patches: dict[str, list[FeedItem]] = {}
        self._labels: dict[str, str] = dict(patch_labels or {})
        self._scents: dict[str, float] = dict(patch_scents or {})
        self._cursors: dict[str, int] = {}

        if patches:
            for pid, items in patches.items():
                self.add_patch_items(
                    pid,
                    items,
                    label=self._labels.get(pid, pid),
                    initial_scent=self._scents.get(pid, 0.65),
                )
        if self._root_dir is not None and self._root_dir.exists() and self._root_dir.is_dir():
            self._load_directory_patches(self._root_dir)

    def _load_directory_patches(self, root: Path) -> None:
        """Read-only scan of .md / .txt files strictly inside root.resolve()."""
        for path in sorted(root.rglob("*")):
            if not path.is_file() or path.suffix.lower() not in (".md", ".txt"):
                continue
            resolved = path.resolve()
            try:
                rel = resolved.relative_to(root)
            except ValueError:
                continue  # Ignore symlink escaping root_dir
            raw_bytes = resolved.read_bytes()[: self.MAX_FILE_READ_BYTES]
            text = raw_bytes.decode("utf-8", errors="replace").strip()
            if not text:
                continue
            patch_id = rel.parts[0] if len(rel.parts) > 1 else rel.stem
            item = FeedItem(
                patch_id=patch_id,
                title=rel.stem,
                content=text,
                source_ref=f"readonly_dir:{rel.as_posix()}",
            )
            self._patches.setdefault(patch_id, []).append(item)
            self._labels.setdefault(patch_id, patch_id)
            self._scents.setdefault(patch_id, 0.68)

    def add_patch_items(
        self,
        patch_id: str,
        items: list[FeedItem | str],
        *,
        label: str = "",
        initial_scent: float = 0.65,
    ) -> None:
        key = patch_id.strip()
        bucket = self._patches.setdefault(key, [])
        for entry in items:
            if isinstance(entry, str):
                next_num = len(bucket) + 1
                bucket.append(
                    FeedItem(
                        patch_id=key,
                        title=f"{key}_{next_num}",
                        content=entry,
                        source_ref=f"readonly_feed:{key}#{next_num}",
                    )
                )
            else:
                bucket.append(entry.model_copy(update={"patch_id": key}))
        self._labels[key] = label or self._labels.get(key, key)
        self._scents[key] = max(0.05, min(1.0, float(initial_scent)))

    def list_patches(self) -> list[tuple[str, str, float]]:
        """Return (patch_id, label, initial_scent) descriptors for automatic PatchTracker registration."""
        return [(pid, self._labels.get(pid, pid), self._scents.get(pid, 0.65)) for pid in self._patches]

    def execute(self, request: AffordanceRequest) -> AffordanceOutcome:
        if request.intent not in self.supported_intents:
            return AffordanceOutcome(
                affordance_name=self.name,
                intent=request.intent,
                status="failure",
                summary=f"ReadOnlyFeedAffordance 不支持意图 '{request.intent}'。",
                error="unsupported_intent",
            )

        patch_id = request.patch_id
        if not patch_id or patch_id not in self._patches:
            # Pick first available patch if unspecified
            patch_id = next(iter(self._patches.keys()), None)

        if not patch_id or not self._patches.get(patch_id):
            return AffordanceOutcome(
                affordance_name=self.name,
                intent=request.intent,
                status="failure",
                summary=f"信息斑块 '{request.patch_id or 'unknown'}' 当前无可读取条目，探索暂时受阻。",
                patch_id=request.patch_id,
                provenance=f"readonly_feed:{request.patch_id or 'missing'}:empty",
                error="patch_not_found_or_empty",
                metadata={"outcome_status": "failure", "congruence": -0.42, "relevance": 0.65},
            )

        items = self._patches[patch_id]
        cursor = self._cursors.get(patch_id, 0)
        # When reaching the end of a finite patch, re-serving the final item naturally induces boredom LP=0
        idx = min(cursor, len(items) - 1)
        item = items[idx]
        self._cursors[patch_id] = cursor + 1

        # Allow explicit simulated failure items (for testing authentic non-interpersonal setbacks!)
        meta = dict(item.metadata)
        if meta.get("simulate_failure") or meta.get("outcome_status") == "failure":
            return AffordanceOutcome(
                affordance_name=self.name,
                intent=request.intent,
                status="failure",
                summary=f"在斑块[{patch_id}]探索受挫：{item.content[:100]}",
                content=item.content,
                patch_id=patch_id,
                provenance=item.source_ref or f"readonly_feed:{patch_id}#{idx + 1}",
                error=str(meta.get("error", "exploration_refuted")),
                metadata={"outcome_status": "failure", **meta},
            )

        return AffordanceOutcome(
            affordance_name=self.name,
            intent=request.intent,
            status="success",
            summary=f"从只读斑块[{patch_id}]读取条目 #{idx + 1}: {item.title or item.content[:48]}",
            content=item.content,
            patch_id=patch_id,
            provenance=item.source_ref or f"readonly_feed:{patch_id}#{idx + 1}",
            metadata={
                "outcome_status": "success",
                "item_index": idx,
                "patch_cursor": cursor + 1,
                "patch_label": self._labels.get(patch_id, patch_id),
                **meta,
            },
        )
