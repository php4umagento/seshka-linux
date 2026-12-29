from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from seshka import config, updater


@pytest.fixture(autouse=True)
def _data_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(config, "data_dir", lambda: tmp_path)


def _seed_cache(latest: str, checked_at: float | None = None) -> None:
    path = updater._file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"checked_at": checked_at or time.time(), "latest": latest}))


def test_is_newer():
    assert updater.is_newer("v0.3.0", current="0.2.0")
    assert not updater.is_newer("v0.2.0", current="0.2.0")
    assert not updater.is_newer("v0.1.0", current="0.2.0")


def test_cache_hit_still_checks_against_current_version():
    # Regression: a cached tag written while running an older local build must not be
    # reported as "newer" once the installed version has caught up past it.
    _seed_cache("v0.1.0")
    assert updater.check(current="0.2.0") is None


def test_cache_hit_reports_genuinely_newer_tag():
    _seed_cache("v9.9.9")
    assert updater.check(current="0.2.0") == "v9.9.9"
