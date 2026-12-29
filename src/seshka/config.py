from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

CONFIG_DIR = Path.home() / ".config" / "seshka"
CONFIG_PATH = CONFIG_DIR / "config.json"


def data_dir() -> Path:
    """Where seshka keeps what it writes down: history, cleanup log, ended sessions."""
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base and base.startswith("/") else Path.home() / ".local" / "share"
    return root / "seshka"

MINIMUM_IDLE_LIMIT = 30
DEFAULT_IDLE_LIMIT = 120
DEFAULT_INTERVAL = 30
DEFAULT_PROTECTED = ["limactl"]


@dataclass
class Settings:
    protected_patterns: list[str] = field(default_factory=lambda: list(DEFAULT_PROTECTED))
    refresh_interval: int = DEFAULT_INTERVAL
    idle_limit_minutes: int = DEFAULT_IDLE_LIMIT
    ends_idle_sessions: bool = False
    keeps_awake: bool = False
    tour_shown: bool = False
    update_check: bool = True
    dismissed_version: str = ""

    def clamp(self) -> None:
        if self.idle_limit_minutes < MINIMUM_IDLE_LIMIT:
            self.idle_limit_minutes = MINIMUM_IDLE_LIMIT
        if self.refresh_interval < 5:
            self.refresh_interval = 5


def load_settings(path: Path | None = None) -> Settings:
    cfg_path = path or CONFIG_PATH
    if not cfg_path.exists():
        return Settings()
    try:
        data = json.loads(cfg_path.read_text())
    except (OSError, json.JSONDecodeError):
        return Settings()
    settings = Settings(
        protected_patterns=list(data.get("protected_patterns", DEFAULT_PROTECTED)),
        refresh_interval=int(data.get("refresh_interval", DEFAULT_INTERVAL)),
        idle_limit_minutes=int(data.get("idle_limit_minutes", DEFAULT_IDLE_LIMIT)),
        ends_idle_sessions=bool(data.get("ends_idle_sessions", False)),
        keeps_awake=bool(data.get("keeps_awake", False)),
        tour_shown=bool(data.get("tour_shown", False)),
        update_check=bool(data.get("update_check", True)),
        dismissed_version=str(data.get("dismissed_version", "")),
    )
    settings.clamp()
    return settings


def save_settings(settings: Settings, path: Path | None = None) -> None:
    cfg_path = path or CONFIG_PATH
    settings.clamp()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    cfg_path.write_text(json.dumps(asdict(settings), indent=2) + "\n")


def is_protected(command: str, settings: Settings) -> bool:
    """Never killed in bulk: a process whose command contains one of these words."""
    lowered = command.lower()
    return any(p and p.lower() in lowered for p in settings.protected_patterns)


def add_protected(word: str, settings: Settings | None = None) -> Settings:
    settings = settings or load_settings()
    if word and word not in settings.protected_patterns:
        settings.protected_patterns.append(word)
        save_settings(settings)
    return settings


def remove_protected(word: str, settings: Settings | None = None) -> Settings:
    settings = settings or load_settings()
    settings.protected_patterns = [p for p in settings.protected_patterns if p != word]
    save_settings(settings)
    return settings
