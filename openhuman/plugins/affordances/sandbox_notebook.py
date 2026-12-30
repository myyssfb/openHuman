"""SandboxNotebookAffordance: Jailed private Markdown creation habitat (Theory PRD V1.2.1 §7.3).

Strictly enforces:
- Path jail inside <habitat_root>/<lineage_id>/notes/ via Path.resolve().relative_to(notes_root);
- Blocks '..', absolute paths, drive prefixes, null bytes, symlinks escaping jail, and invalid lineage IDs;
- Hard single-write byte ceiling <= 64 KB (65536 bytes, Physics Law 2);
- Returns grounded AffordanceOutcome with artifact_path and provenance for ACTION_OUTCOME feedback.
"""

from __future__ import annotations

import re
from pathlib import Path

from openhuman.core.affordance import AffordanceOutcome, AffordanceRequest
from openhuman.core.brainstem import PHYSICAL_MAX_SINGLE_WRITE_BYTES

_SAFE_LINEAGE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")
_SLUG_STRIP_RE = re.compile(r"[^\w\u4e00-\u9fff-]+")


def _slugify(text: str, fallback: str = "note") -> str:
    cleaned = _SLUG_STRIP_RE.sub("_", text.strip()).strip("_")
    return (cleaned[:36] or fallback).lower()


class SandboxNotebookAffordance:
    """Private digital-habitat Markdown notebook strictly jailed to <habitat_root>/<lineage_id>/notes/."""

    name = "sandbox_notebook"
    supported_intents: frozenset[str] = frozenset({"create"})
    requires_write_authorization: bool = False  # Private sandbox habitat granted by Physics Law 1
    consumes_external_quota: bool = False

    def __init__(
        self,
        habitat_root: str | Path,
        *,
        max_write_bytes: int = PHYSICAL_MAX_SINGLE_WRITE_BYTES,
    ) -> None:
        self.habitat_root = Path(habitat_root).resolve()
        self.max_write_bytes = min(PHYSICAL_MAX_SINGLE_WRITE_BYTES, max(1024, int(max_write_bytes)))
        self._note_counter: int = 0

    def notes_dir_for(self, lineage_id: str) -> Path:
        """Resolve and validate the private jailed notes directory for a lineage_id."""
        if not _SAFE_LINEAGE_RE.match(lineage_id):
            raise ValueError(f"非法 lineage_id '{lineage_id}'，沙箱路径校验拒绝。")
        target_dir = (self.habitat_root / lineage_id / "notes").resolve()
        try:
            target_dir.relative_to(self.habitat_root)
        except ValueError as exc:
            raise ValueError(f"笔记目录逃逸栖息地根目录：{target_dir}") from exc
        return target_dir

    def resolve_safe_note_path(self, lineage_id: str, filename: str) -> Path:
        """Strict Path.resolve() anti-traversal check inside <habitat_root>/<lineage_id>/notes/."""
        notes_root = self.notes_dir_for(lineage_id)
        raw = filename.strip()
        if not raw:
            raise ValueError("笔记文件名不能为空。")
        if "\x00" in raw or "\\" in raw or "/" in raw or ".." in raw or ":" in raw:
            raise ValueError(f"检测到非法路径字符或目录穿越尝试：'{raw}'，物理沙箱已拦截。")
        if not raw.lower().endswith(".md"):
            raw = f"{raw}.md"

        candidate = (notes_root / raw).resolve()
        try:
            candidate.relative_to(notes_root)
        except ValueError as exc:
            raise ValueError(f"目标路径逃逸私有笔记沙箱：{candidate}") from exc
        if candidate.parent != notes_root:
            raise ValueError(f"禁止写入私有笔记目录之外的子路径：{candidate}")
        return candidate

    def list_notes(self, lineage_id: str) -> list[Path]:
        notes_root = self.notes_dir_for(lineage_id)
        if not notes_root.exists():
            return []
        return sorted(notes_root.glob("*.md"))

    def execute(self, request: AffordanceRequest) -> AffordanceOutcome:
        if request.intent != "create":
            return AffordanceOutcome(
                affordance_name=self.name,
                intent=request.intent,
                status="failure",
                summary=f"SandboxNotebookAffordance 仅支持 'create' 意图，拒绝 '{request.intent}'。",
                error="unsupported_intent",
            )

        # 1) Resolve jailed path (blocking any '../' or absolute traversal)
        try:
            notes_root = self.notes_dir_for(request.lineage_id)
            if request.filename.strip():
                target = self.resolve_safe_note_path(request.lineage_id, request.filename)
            else:
                self._note_counter += 1
                slug = _slugify(request.topic, fallback="reflection")
                default_name = f"note_{self._note_counter:03d}_{slug}.md"
                target = self.resolve_safe_note_path(request.lineage_id, default_name)
        except ValueError as exc:
            return AffordanceOutcome(
                affordance_name=self.name,
                intent=request.intent,
                status="blocked",
                summary=str(exc),
                error=str(exc),
                metadata={"security_violation": "path_traversal_blocked"},
            )

        # 2) Assemble Markdown document with verifiable digital provenance
        body = request.content.strip()
        if not body:
            body = (
                f"围绕「{request.topic or '近期数字观察'}」整理的一条自主思考笔记，"
                f"记录于存活时间 {request.lived_hours:.2f}h。"
            )
        markdown = (
            f"# {request.topic or '数字思考笔记'}\n\n"
            f"- lineage_id: `{request.lineage_id}`\n"
            f"- lived_hours: `{request.lived_hours:.2f}h`\n"
            f"- source_patch: `{request.patch_id or 'self_synthesis'}`\n\n"
            f"{body}\n"
        )
        encoded = markdown.encode("utf-8")

        # 3) Hard 64 KB single-write byte ceiling (Physics Law 2)
        if len(encoded) > self.max_write_bytes:
            msg = f"笔记写入字节数超限 ({len(encoded)}B > {self.max_write_bytes}B)，沙箱已拦截。"
            return AffordanceOutcome(
                affordance_name=self.name,
                intent=request.intent,
                status="blocked",
                summary=msg,
                error=msg,
                metadata={"metabolic_capped": True, "bytes_attempted": len(encoded)},
            )

        # 4) Write inside jailed directory
        notes_root.mkdir(parents=True, exist_ok=True)
        # Re-verify resolved target right before writing
        resolved_target = target.resolve()
        resolved_target.relative_to(notes_root.resolve())
        resolved_target.write_bytes(encoded)

        return AffordanceOutcome(
            affordance_name=self.name,
            intent=request.intent,
            status="success",
            summary=f"已在私有沙箱写下笔记 {resolved_target.name}（{len(encoded)} bytes）",
            content=body[:300],
            patch_id=request.patch_id,
            provenance=f"sandbox_notebook:{resolved_target.name}",
            artifact_path=str(resolved_target),
            bytes_written=len(encoded),
            metadata={
                "outcome_status": "success",
                "congruence": 0.58,
                "relevance": 0.72,
                "learning_progress": 0.35,
                "salience": 0.70,
            },
        )
