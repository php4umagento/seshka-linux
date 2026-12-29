from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from . import config

DAYS_KEPT = 90


@dataclass
class Tally:
    """Processes killed, sessions ended, memory freed, disk cleaned — numbers only, no names."""

    processes: int = 0
    sessions: int = 0
    automatic: int = 0
    memory: int = 0
    disk: int = 0

    @property
    def is_empty(self) -> bool:
        return self == Tally()

    def __add__(self, other: Tally) -> Tally:
        return Tally(
            processes=self.processes + other.processes,
            sessions=self.sessions + other.sessions,
            automatic=self.automatic + other.automatic,
            memory=self.memory + other.memory,
            disk=self.disk + other.disk,
        )

    def to_dict(self) -> dict:
        return {
            "processes": self.processes,
            "sessions": self.sessions,
            "automatic": self.automatic,
            "memory": self.memory,
            "disk": self.disk,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Tally:
        return cls(
            processes=int(data.get("processes", 0)),
            sessions=int(data.get("sessions", 0)),
            automatic=int(data.get("automatic", 0)),
            memory=int(data.get("memory", 0)),
            disk=int(data.get("disk", 0)),
        )


@dataclass
class History:
    days: dict[str, Tally] = field(default_factory=dict)
    total: Tally = field(default_factory=Tally)
    first: str | None = None

    def add(self, tally: Tally, on: datetime | None = None) -> None:
        if tally.is_empty:
            return
        when = on or datetime.now(timezone.utc)
        day = _key(when)
        self.days[day] = self.days.get(day, Tally()) + tally
        self.total = self.total + tally
        self.first = self.first or day
        oldest = _key(when, back=DAYS_KEPT)
        self.days = {k: v for k, v in self.days.items() if k >= oldest}

    def week(self, today: datetime | None = None) -> Tally:
        now = today or datetime.now(timezone.utc)
        total = Tally()
        for back in range(7):
            total = total + self.days.get(_key(now, back=back), Tally())
        return total

    def period(self, today: datetime | None = None) -> str:
        now = today or datetime.now(timezone.utc)
        if not self.first or self.first <= _key(now, back=6):
            return "in the last 7 days"
        if self.first == _key(now):
            return "today"
        start = datetime.strptime(self.first, "%Y-%m-%d").replace(tzinfo=timezone.utc)
        return "since " + start.strftime("%A")

    def save(self) -> None:
        save_history(self)


def _key(when: datetime, back: int = 0) -> str:
    return (when - timedelta(days=back)).strftime("%Y-%m-%d")


def _file():
    return config.data_dir() / "history.json"


def load_history() -> History:
    path = _file()
    try:
        data = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        return History()
    days = {k: Tally.from_dict(v) for k, v in data.get("days", {}).items()}
    total = Tally.from_dict(data.get("total", {}))
    return History(days=days, total=total, first=data.get("first"))


def save_history(history: History) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {
        "days": {k: v.to_dict() for k, v in history.days.items()},
        "total": history.total.to_dict(),
        "first": history.first,
    }
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")
