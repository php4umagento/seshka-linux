from __future__ import annotations

import json
import os
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone

from . import config
from .models import Proc

DAYS_KEPT = 14
MOST = 300

AUTOMATIC_REASONS = {"idle_automatic", "session_ended", "left_automatic"}

WHY = {
    "click": "You killed it",
    "session": "You killed what a closed session left",
    "all": "You clicked Kill all",
    "ended": "You ended the session",
    "idle": "You ended the idle sessions",
    "idle_automatic": "Idle for over {detail}, ended automatically",
    "session_ended": "Its session ended, killed automatically",
    "left_automatic": "Left running for over {detail}, killed automatically",
    "command": "Killed from the command line",
}


@dataclass
class CleanupItem:
    pid: int
    name: str
    ports: list[str]
    memory: int
    place: str
    session: bool = False

    @classmethod
    def from_proc(cls, proc: Proc, place: str, session: bool = False) -> CleanupItem:
        name = f"{_harness_name(proc.harness)} session" if session else proc.short_command[:120]
        return cls(pid=proc.pid, name=name, ports=list(proc.ports), memory=proc.memory, place=place, session=session)

    def to_dict(self) -> dict:
        return {
            "pid": self.pid,
            "name": self.name,
            "ports": self.ports,
            "memory": self.memory,
            "place": self.place,
            "session": self.session,
        }

    @classmethod
    def from_dict(cls, data: dict) -> CleanupItem:
        return cls(
            pid=int(data["pid"]),
            name=data.get("name", ""),
            ports=list(data.get("ports", [])),
            memory=int(data.get("memory", 0)),
            place=data.get("place", ""),
            session=bool(data.get("session", False)),
        )


def _harness_name(harness: str) -> str:
    return "Codex" if harness == "codex" else "Claude Code"


@dataclass
class Cleanup:
    reason: str
    items: list[CleanupItem]
    detail: str | None = None
    date: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @property
    def automatic(self) -> bool:
        return self.reason in AUTOMATIC_REASONS

    @property
    def memory(self) -> int:
        return sum(i.memory for i in self.items)

    @property
    def sessions(self) -> int:
        return sum(1 for i in self.items if i.session)

    @property
    def processes(self) -> int:
        return len(self.items) - self.sessions

    @property
    def why(self) -> str:
        template = WHY.get(self.reason, self.reason)
        return template.format(detail=self.detail or "the limit")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "date": self.date.isoformat(),
            "reason": self.reason,
            "detail": self.detail,
            "items": [i.to_dict() for i in self.items],
        }

    @classmethod
    def from_dict(cls, data: dict) -> Cleanup:
        return cls(
            id=data.get("id", str(uuid.uuid4())),
            date=datetime.fromisoformat(data["date"]) if data.get("date") else datetime.now(timezone.utc),
            reason=data.get("reason", "command"),
            detail=data.get("detail"),
            items=[CleanupItem.from_dict(i) for i in data.get("items", [])],
        )


def _file():
    return config.data_dir() / "cleanups.json"


def load_entries() -> list[Cleanup]:
    try:
        data = json.loads(_file().read_text())
    except (OSError, json.JSONDecodeError):
        return []
    return [Cleanup.from_dict(d) for d in data.get("entries", [])]


def _save_entries(entries: list[Cleanup]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {"entries": [e.to_dict() for e in entries]}
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def note(cleanup: Cleanup) -> None:
    """Writes one clean-up down: command lines and sessions it belonged to, kept for 14 days."""
    if not cleanup.items:
        return
    entries = load_entries()
    entries.insert(0, cleanup)
    oldest = datetime.now(timezone.utc).timestamp() - DAYS_KEPT * 86400
    entries = [e for e in entries if e.date.timestamp() >= oldest][:MOST]
    _save_entries(entries)
