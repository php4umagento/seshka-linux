from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

NAME = "seshka.service"


def _unit_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base and base.startswith("/") else Path.home() / ".config"
    return root / "systemd" / "user" / NAME


def _program() -> list[str]:
    """The command that runs this program again: an installed `seshka` on PATH if there is one,
    otherwise the interpreter plus this package's CLI module."""
    found = shutil.which("seshka")
    if found:
        return [found]
    return [sys.executable, "-m", "seshka"]


def _systemctl(arguments: list[str], *, want_output: bool = False) -> str:
    try:
        result = subprocess.run(
            ["systemctl", "--user", *arguments], capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        return ""
    return (result.stdout if want_output else result.stderr).strip()


def run(arguments: list[str]) -> int:
    action = arguments[0] if arguments else None
    if action == "install":
        return _install(arguments[1:])
    if action == "remove":
        _systemctl(["disable", "--now", NAME])
        try:
            _unit_path().unlink()
        except OSError:
            pass
        _systemctl(["daemon-reload"])
        print("The seshka service is removed.")
        return 0
    if action in ("status", None):
        state = _systemctl(["is-active", NAME], want_output=True)
        if _unit_path().exists():
            print(f"The seshka service is {state or 'not known to systemd'}. Its log: journalctl --user -u seshka")
        else:
            print("The seshka service is not installed. Install it: seshka service install [--clean-leftovers <min>] [--end-idle <min>]")
        return 0
    sys.stderr.write("seshka service: install, remove or status\n")
    return 2


def _install(options: list[str]) -> int:
    command = " ".join(
        f'"{part}"' if " " in part else part for part in [*_program(), "watch", *options]
    )
    unit = f"""[Unit]
Description=seshka: finds what closed Claude Code and Codex sessions left running

[Service]
ExecStart={command}
Restart=on-failure

[Install]
WantedBy=default.target
"""
    path = _unit_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(unit)
    except OSError as exc:
        sys.stderr.write(f"seshka service: {exc}\n")
        return 1

    _systemctl(["daemon-reload"])
    complaint = _systemctl(["enable", "--now", NAME])
    state = _systemctl(["is-active", NAME], want_output=True)
    if state == "active":
        print(f"The seshka service is running: {command}")
        print("Its log: journalctl --user -u seshka      Remove it: seshka service remove")
    else:
        suffix = f": {complaint}" if complaint else ""
        print(f"The service is written to {path}, but systemd did not start it{suffix}.")
        print(f"Without systemd, run it yourself: nohup {command} >/dev/null 2>&1 &")
    return 0
