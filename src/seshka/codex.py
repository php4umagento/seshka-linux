from __future__ import annotations

import json
import os
import re
from pathlib import Path

# Overridable for tests.
CODEX_HOME = Path.home() / ".codex"


def set_codex_home(path: Path | str) -> None:
    global CODEX_HOME
    CODEX_HOME = Path(path)


_THREAD_ENV_RE = re.compile(r"\bCODEX_THREAD_ID=([0-9a-fA-F-]{36})\b")


def is_server(command: str) -> bool:
    """The background server a Codex terminal window, app or editor talks to."""
    return "codex app-server" in command


def is_session(command: str) -> bool:
    """Whether a `codex` process with this command line is a session of its own,
    rather than the background server or a tool run by another agent."""
    return not is_server(command) and "codex mcp-server" not in command


def thread_id(environ: dict[str, str] | None) -> str | None:
    """The thread (session) ID Codex puts in every command it runs."""
    if not environ:
        return None
    raw = environ.get("CODEX_THREAD_ID")
    if raw and re.match(r"^[0-9a-fA-F-]{36}$", raw):
        return raw
    return None


def _session_files() -> dict[str, str]:
    """thread id -> path of its conversation file, by walking ~/.codex/sessions."""
    root = CODEX_HOME / "sessions"
    found: dict[str, str] = {}
    if not root.is_dir():
        return found
    for path in root.rglob("rollout-*.jsonl"):
        name = path.name
        if not name.endswith(".jsonl") or len(name) < 36 + 6:
            continue
        thread = name[: -len(".jsonl")][-36:]
        found[thread] = str(path)
    return found


def folder_of(thread: str) -> str | None:
    """The folder a thread was started in, from the first line of its conversation."""
    path = _session_files().get(thread)
    if not path:
        return None
    try:
        with open(path, "rb") as fh:
            line = fh.readline(8 * 1024 * 1024)
    except OSError:
        return None
    try:
        data = json.loads(line)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return None
    payload = data.get("payload") if isinstance(data, dict) else None
    cwd = payload.get("cwd") if isinstance(payload, dict) else None
    return cwd if isinstance(cwd, str) and cwd else None


def title_of(thread: str) -> str | None:
    """The name Codex gave the thread, from session_index.jsonl (last entry wins)."""
    path = CODEX_HOME / "session_index.jsonl"
    try:
        text = path.read_text(errors="replace")
    except OSError:
        return None
    for line in reversed(text.splitlines()):
        if thread not in line:
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if data.get("id") == thread and data.get("thread_name"):
            return str(data["thread_name"])
    return None


def info(thread: str) -> tuple[str, str | None]:
    """Project name and title of a thread."""
    folder = folder_of(thread)
    if not folder:
        return "unknown project", None
    project = Path(folder).name
    return project, title_of(thread)


def taken_at(thread: str) -> float | None:
    """When a thread was last taken up: the writer-lock file's mtime."""
    lock = CODEX_HOME / "thread-writer-locks" / f"{thread}.lock"
    try:
        return lock.stat().st_mtime
    except OSError:
        return None


def status_of(thread: str) -> tuple[str, float | None]:
    """Whether a thread is working or waiting, and since when (epoch seconds)."""
    path = _session_files().get(thread)
    if not path:
        return "unknown", None
    try:
        size = os.path.getsize(path)
        with open(path, "rb") as fh:
            chunk = 1024 * 1024
            if size > chunk:
                fh.seek(size - chunk)
            text = fh.read().decode(errors="replace")
    except OSError:
        return "unknown", None
    for line in reversed(text.splitlines()):
        if not any(k in line for k in ("task_started", "task_complete", "turn_aborted")):
            continue
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            continue
        if data.get("type") != "event_msg":
            continue
        payload = data.get("payload") or {}
        event = payload.get("type")
        if event == "task_started":
            status = "busy"
        elif event in ("task_complete", "turn_aborted"):
            status = "idle"
        else:
            continue
        since = _parse_iso(data.get("timestamp"))
        return status, since
    return "unknown", None


def _parse_iso(text: object) -> float | None:
    if not isinstance(text, str):
        return None
    import datetime

    try:
        return datetime.datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None
