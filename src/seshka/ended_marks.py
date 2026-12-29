from __future__ import annotations

import json
import time

from . import config

"""Sessions the Claude Code plugin has told seshka ended, and when. `seshka watch
--clean-ended` reads this to kill what a session left running soon after it closes,
without having to wait for `--clean-leftovers`'s age limit. Written by
plugin/hooks/session_end.py; read and cleared by watch.py."""


def _file():
    return config.data_dir() / "ended-sessions.json"


def _load() -> dict[str, float]:
    try:
        return json.loads(_file().read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _save(marks: dict[str, float]) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(marks))


def mark(session_id: str, *, at: float | None = None) -> None:
    """Called by the plugin's SessionEnd hook."""
    if not session_id:
        return
    marks = _load()
    marks[session_id] = at if at is not None else time.time()
    _save(marks)


def pending() -> list[tuple[str, float]]:
    """(session_id, announced_at) for every session marked ended and not yet settled."""
    return list(_load().items())


def settle(session_id: str) -> None:
    """Drops a session once watch has acted on it (killed its leftovers, or given up
    waiting for them to show up)."""
    marks = _load()
    if session_id in marks:
        del marks[session_id]
        _save(marks)
