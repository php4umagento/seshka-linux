from __future__ import annotations

import json
import shlex
from dataclasses import dataclass
from datetime import datetime, timezone

from . import config
from .models import HARNESS_RESUME, RunningSession

KEPT_SECONDS = 3 * 86400
MOST = 8


@dataclass
class Resumable:
    id: str
    harness: str
    title: str
    project: str
    folder: str
    ended: datetime

    @classmethod
    def from_session(cls, session: RunningSession) -> Resumable | None:
        if not session.resumes or not session.session_id:
            return None
        return cls(
            id=session.session_id,
            harness=session.harness,
            title=session.name,
            project=session.project,
            folder=session.process.cwd,
            ended=datetime.now(timezone.utc),
        )

    @property
    def command(self) -> str:
        resume = HARNESS_RESUME.get(self.harness, "claude --resume")
        return f"cd {shlex.quote(self.folder)} && {resume} {self.id}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "harness": self.harness,
            "title": self.title,
            "project": self.project,
            "folder": self.folder,
            "ended": self.ended.isoformat(),
        }

    @classmethod
    def from_dict(cls, data: dict) -> Resumable:
        return cls(
            id=data["id"],
            harness=data.get("harness", "claude"),
            title=data.get("title", ""),
            project=data.get("project", ""),
            folder=data.get("folder", ""),
            ended=datetime.fromisoformat(data["ended"]),
        )


def _file():
    return config.data_dir() / "ended.json"


def load() -> list[Resumable]:
    try:
        data = json.loads(_file().read_text())
    except (OSError, json.JSONDecodeError):
        return []
    return _trimmed([Resumable.from_dict(d) for d in data.get("sessions", [])])


def save(sessions: list[Resumable]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    trimmed = _trimmed(sessions)
    path.write_text(json.dumps({"sessions": [s.to_dict() for s in trimmed]}, indent=2) + "\n")


def _trimmed(sessions: list[Resumable]) -> list[Resumable]:
    now = datetime.now(timezone.utc)
    seen: set[str] = set()
    out: list[Resumable] = []
    for s in sorted(sessions, key=lambda s: s.ended, reverse=True):
        if (now - s.ended).total_seconds() >= KEPT_SECONDS or s.id in seen:
            continue
        seen.add(s.id)
        out.append(s)
        if len(out) >= MOST:
            break
    return out


def remember(session: RunningSession) -> Resumable | None:
    """Keeps an ended session's resume info, so it can be brought back later."""
    resumable = Resumable.from_session(session)
    if resumable is None:
        return None
    save([resumable] + load())
    return resumable
