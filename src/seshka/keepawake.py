from __future__ import annotations

import shutil
import subprocess


class Inhibitor:
    """Keeps the machine from sleeping while something seshka cares about is working, via
    `systemd-inhibit`. Idempotent: start()/stop() may be called repeatedly; only the first
    start and the eventual stop do anything."""

    def __init__(self, why: str = "A Claude Code or Codex session is working") -> None:
        self._why = why
        self._proc: subprocess.Popen | None = None

    @property
    def active(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def start(self) -> None:
        if self.active or shutil.which("systemd-inhibit") is None:
            return
        self._proc = subprocess.Popen(
            [
                "systemd-inhibit",
                "--what=sleep:idle",
                "--who=seshka",
                f"--why={self._why}",
                "--mode=block",
                "sleep",
                "infinity",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self) -> None:
        if self._proc is None:
            return
        try:
            self._proc.terminate()
            self._proc.wait(timeout=2)
        except Exception:
            try:
                self._proc.kill()
            except Exception:
                pass
        self._proc = None

    def update(self, should_be_awake: bool) -> None:
        if should_be_awake:
            self.start()
        else:
            self.stop()
