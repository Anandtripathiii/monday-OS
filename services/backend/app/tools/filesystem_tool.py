from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.tools.registry import ExecutionContext, ToolDefinition


CATEGORY_MAP = {
    ".xlsx": "Spreadsheets",
    ".xls": "Spreadsheets",
    ".csv": "Spreadsheets",
    ".docx": "Documents",
    ".doc": "Documents",
    ".pdf": "PDFs",
    ".pptx": "Presentations",
    ".txt": "Text",
    ".md": "Text",
    ".png": "Images",
    ".jpg": "Images",
    ".jpeg": "Images",
    ".webp": "Images",
    ".zip": "Archives",
    ".7z": "Archives",
    ".py": "Code",
    ".ts": "Code",
    ".js": "Code",
}


def _target_folder(params: dict[str, Any], ctx: ExecutionContext) -> Path:
    raw = params.get("folder") or params.get("path") or ctx.workspace_root
    p = Path(raw)
    if not p.is_absolute():
        p = Path(ctx.workspace_root) / p
    return p.resolve()


async def search_files(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    folder = _target_folder(params, ctx)
    query = str(params.get("query", "")).lower().strip()
    if not folder.exists():
        return {"folder": str(folder), "matches": [], "count": 0}

    await ctx.progress(1, 1, f"Searching files in {folder.name}")
    matches: list[dict[str, Any]] = []
    for item in folder.rglob("*"):
        if item.is_file():
            if not query or query in item.name.lower():
                matches.append({
                    "name": item.name,
                    "path": str(item),
                    "size_bytes": item.stat().st_size,
                    "extension": item.suffix.lower(),
                })
        if len(matches) >= 200:
            break
    return {"folder": str(folder), "query": query, "matches": matches, "count": len(matches)}


async def verify_search(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    return {"verified": isinstance(result.get("matches"), list), "count": result.get("count", 0)}


async def organize_folder(params: dict[str, Any], ctx: ExecutionContext) -> dict[str, Any]:
    folder = _target_folder(params, ctx)
    if not folder.exists() or not folder.is_dir():
        raise FileNotFoundError(f"Folder not found: {folder}")

    files = [f for f in folder.iterdir() if f.is_file()]
    if not files:
        return {"folder": str(folder), "moved": [], "backup_manifest": None, "count": 0}

    await ctx.progress(1, 3, f"Creating recoverable backup manifest for {len(files)} files")
    backup_dir = Path(ctx.backup_root) / f"org_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}"
    backup_dir.mkdir(parents=True, exist_ok=True)
    manifest: list[dict[str, str]] = []

    await ctx.progress(2, 3, f"Organizing {len(files)} files by category")
    moved: list[dict[str, str]] = []
    for f in files:
        await ctx.task_manager.check_pause_or_cancel(ctx.task_id)
        category = CATEGORY_MAP.get(f.suffix.lower(), "Other")
        dest_dir = folder / category
        dest_dir.mkdir(exist_ok=True)
        dest_file = dest_dir / f.name
        if dest_file.exists():
            dest_file = dest_dir / f"{f.stem}_{ctx.task_id[:6]}{f.suffix}"
        shutil.copy2(f, backup_dir / f.name)
        shutil.move(str(f), str(dest_file))
        entry = {"from": str(f), "to": str(dest_file), "category": category, "backup": str(backup_dir / f.name)}
        moved.append(entry)
        manifest.append(entry)

    manifest_path = backup_dir / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    await ctx.progress(3, 3, f"Organized {len(moved)} files cleanly")
    return {
        "folder": str(folder),
        "moved": moved,
        "count": len(moved),
        "backup_manifest": str(manifest_path),
    }


async def verify_organize(params: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    moved = result.get("moved", [])
    missing = [m["to"] for m in moved if not Path(m["to"]).exists()]
    return {
        "verified": len(missing) == 0,
        "moved_count": len(moved),
        "missing": missing,
        "backup_manifest": result.get("backup_manifest"),
    }


def build_filesystem_tools() -> list[ToolDefinition]:
    return [
        ToolDefinition(
            name="filesystem.search",
            description="Search for files inside an authorized folder.",
            input_schema={"type": "object", "properties": {"folder": {"type": "string"}, "query": {"type": "string"}}},
            output_schema={"type": "object", "properties": {"matches": {"type": "array"}, "count": {"type": "integer"}}},
            required_permissions=[{"capability": "files.read", "access_level": "read", "path_scoped": "true", "reason": "Search files within your selected folder"}],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="low",
            timeout_sec=30,
            cancellation_behavior="safe_abort",
            verification_method="Confirm match list structure",
            retry_policy={"max_retries": 1},
            handler=search_files,
            verifier=verify_search,
            scope_resolver=lambda p, c: str(_target_folder(p, c)),
        ),
        ToolDefinition(
            name="filesystem.organize",
            description="Organize files inside an authorized folder into category subfolders with automatic backup.",
            input_schema={"type": "object", "properties": {"folder": {"type": "string"}}},
            output_schema={"type": "object", "properties": {"count": {"type": "integer"}, "backup_manifest": {"type": "string"}}},
            required_permissions=[{"capability": "files.write", "access_level": "write", "path_scoped": "true", "reason": "Organize files into subfolders and save a recoverable backup"}],
            supported_platforms=["windows", "macos", "linux"],
            risk_level="high",
            timeout_sec=90,
            cancellation_behavior="safe_abort_per_file",
            verification_method="Verify every moved destination file exists on disk",
            retry_policy={"max_retries": 0},
            handler=organize_folder,
            verifier=verify_organize,
            scope_resolver=lambda p, c: str(_target_folder(p, c)),
        ),
    ]
