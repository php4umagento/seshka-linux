#!/usr/bin/env python3
"""Claude Code SessionEnd hook: marks the session ended for `seshka watch --clean-ended`.

Self-contained on purpose -- it must run even when seshka itself is not on this
Python's import path, so it duplicates the handful of lines that locate seshka's
data folder and the ended-sessions marker file (seshka.ended_marks.mark/pending/settle).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path


def data_dir() -> Path:
    base = os.environ.get("XDG_DATA_HOME")
    root = Path(base) if base and base.startswith("/") else Path.home() / ".local" / "share"
    return root / "seshka"


def main() -> int:
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, OSError):
        return 0
    session_id = payload.get("session_id")
    if not isinstance(session_id, str) or not session_id:
        return 0

    path = data_dir() / "ended-sessions.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        marks = json.loads(path.read_text())
    except (OSError, json.JSONDecodeError):
        marks = {}
    marks[session_id] = time.time()
    path.write_text(json.dumps(marks))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
