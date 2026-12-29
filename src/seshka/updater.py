from __future__ import annotations

import json
import time
import urllib.error
import urllib.request

from . import __version__, config

REPO = "php4umagento/seshka-linux"
API_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
CHECK_EVERY = 20 * 3600  # about once a day


def _file():
    return config.data_dir() / "update.json"


def _cached() -> dict:
    try:
        return json.loads(_file().read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def _save(data: dict) -> None:
    path = _file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def _parse_version(tag: str) -> tuple[int, ...]:
    cleaned = tag.lstrip("v")
    parts = []
    for p in cleaned.split("."):
        digits = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def is_newer(latest: str, current: str = __version__) -> bool:
    return _parse_version(latest) > _parse_version(current)


def check(force: bool = False, timeout: float = 3.0, current: str = __version__) -> str | None:
    """The latest released version, if it is newer than this one. Cached for about a day;
    never raises — offline or rate-limited just means no answer this time."""
    cached = _cached()
    now = time.time()
    if not force and now - cached.get("checked_at", 0) < CHECK_EVERY:
        latest = cached.get("latest")
        return latest if latest and is_newer(latest, current) else None

    latest: str | None = None
    try:
        request = urllib.request.Request(API_URL, headers={"Accept": "application/vnd.github+json"})
        with urllib.request.urlopen(request, timeout=timeout) as response:
            data = json.loads(response.read().decode("utf-8", errors="replace"))
        tag = data.get("tag_name")
        if isinstance(tag, str) and tag:
            latest = tag
    except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError, ValueError):
        latest = cached.get("latest")

    _save({"checked_at": now, "latest": latest})
    return latest if latest and is_newer(latest, current) else None
