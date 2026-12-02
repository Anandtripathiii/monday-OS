from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[4]


def _load_brand_config(brand_path: Path) -> dict[str, Any]:
    if brand_path.exists():
        with brand_path.open("r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "projectName": "MONDAY",
        "assistantName": "Monday",
        "defaultWakeWord": "Hey Monday",
        "alternativeWakeWords": ["Monday"],
        "primaryTagline": "Just ask. Consider it done.",
        "secondaryTagline": "Your voice. Your devices. Your work, automated.",
    }


@dataclass
class Settings:
    repo_root: Path = field(default_factory=lambda: REPO_ROOT)
    host: str = field(default_factory=lambda: os.getenv("MONDAY_HOST", "127.0.0.1"))
    port: int = field(default_factory=lambda: int(os.getenv("MONDAY_PORT", "8765")))
    db_path: Path = field(default_factory=lambda: Path(
        os.getenv("MONDAY_DB_PATH", str(REPO_ROOT / "services" / "backend" / "data" / "monday.db"))
    ))
    workspace_root: Path = field(default_factory=lambda: Path(
        os.getenv("MONDAY_SANDBOX_ROOT", str(REPO_ROOT / "workspace"))
    ))
    backup_root: Path = field(default_factory=lambda: REPO_ROOT / "services" / "backend" / "data" / "backups")
    brand_config_path: Path = field(default_factory=lambda: Path(
        os.getenv("MONDAY_BRAND_CONFIG", str(REPO_ROOT / "packages" / "design-system" / "brand.json"))
    ))
    ai_provider: str = field(default_factory=lambda: os.getenv("MONDAY_AI_PROVIDER", "local"))
    ai_model: str = field(default_factory=lambda: os.getenv("MONDAY_AI_MODEL", "gemini-2.5-flash"))
    brand: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.db_path = Path(self.db_path).resolve()
        self.workspace_root = Path(self.workspace_root).resolve()
        self.backup_root = Path(self.backup_root).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        self.backup_root.mkdir(parents=True, exist_ok=True)
        if not self.brand:
            self.brand = _load_brand_config(Path(self.brand_config_path))

    @property
    def assistant_name(self) -> str:
        return str(self.brand.get("assistantName", "Monday"))

    @property
    def project_name(self) -> str:
        return str(self.brand.get("projectName", "MONDAY"))

    @property
    def default_wake_word(self) -> str:
        return str(self.brand.get("defaultWakeWord", "Hey Monday"))


def get_settings() -> Settings:
    return Settings()
