from __future__ import annotations

import sys
import time
from dataclasses import dataclass, field

from . import __version__, act, config, ended_marks, scanner
from .format import format_limit, human_age
from .keepawake import Inhibitor
from .models import Proc, SessionGroup

# Long enough for whatever a session left running to have shown up in a scan.
ENDED_GRACE_S = 120


class LeftWatch:
    """How long each leftover process has been one, as far as this run has seen. A process's age
    says when it started, not when its session closed, so the count starts when it is first seen
    as leftover. After the service restarts it starts again, which errs towards leaving things alone."""

    def __init__(self) -> None:
        self._seen: dict[int, tuple[str, float]] = {}

    def due(
        self, groups: list[SessionGroup], *, after_minutes: int, settings: config.Settings, now: float | None = None
    ) -> list[tuple[SessionGroup, list[Proc]]]:
        now = now if now is not None else time.time()
        current: dict[int, tuple[str, float]] = {}
        due: list[tuple[SessionGroup, list[Proc]]] = []
        for group in groups:
            ready: list[Proc] = []
            for proc in group.procs:
                prev = self._seen.get(proc.pid)
                since = prev[1] if prev and prev[0] == proc.command else now
                current[proc.pid] = (proc.command, since)
                if now - since >= after_minutes * 60 and not config.is_protected(proc.command, settings):
                    ready.append(proc)
            if ready:
                due.append((group, ready))
        self._seen = current
        return due


@dataclass
class WatchOptions:
    left_limit: int | None = None
    idle_limit: int | None = None
    clean_ended: bool = False
    every: float = 5.0

    @classmethod
    def parse(cls, arguments: list[str]) -> "WatchOptions":
        opts = cls()
        rest = list(arguments)
        i = 0

        def minutes_after(option: str) -> int:
            nonlocal i
            i += 1
            if i >= len(rest):
                refuse(f"{option} needs a number of minutes after it")
            word = rest[i]
            if not word.lstrip("-").isdigit() or int(word) < 0:
                refuse(f"{option} needs a number of minutes after it")
            return int(word)

        while i < len(rest):
            word = rest[i]
            if word == "--clean-leftovers":
                opts.left_limit = minutes_after(word)
            elif word == "--end-idle":
                opts.idle_limit = minutes_after(word)
            elif word == "--clean-ended":
                opts.clean_ended = True
            elif word == "--every":
                i += 1
                try:
                    opts.every = max(1.0, float(rest[i]))
                except (IndexError, ValueError):
                    refuse("--every needs a number of seconds after it")
            else:
                refuse(f"no such option: {word}")
            i += 1
        return opts

    @property
    def in_words(self) -> str:
        parts = []
        if self.clean_ended:
            parts.append(" Cleans up when a session ends.")
        if self.left_limit is not None:
            when = "" if self.left_limit == 0 else f" for more than {format_limit(self.left_limit)}"
            parts.append(f" Kills what closed sessions left running{when}.")
        if self.idle_limit is not None:
            parts.append(f" Ends sessions idle for more than {format_limit(self.idle_limit)}.")
        return "".join(parts)


def refuse(complaint: str) -> None:
    sys.stderr.write(f"seshka watch: {complaint}\n")
    raise SystemExit(2)


def run(arguments: list[str]) -> None:
    options = WatchOptions.parse(arguments)
    print(f"seshka {__version__} is watching, every {int(options.every)} s.{options.in_words}", flush=True)
    waiting = LeftWatch()
    inhibitor = Inhibitor()
    try:
        while True:
            _look(options, waiting, inhibitor)
            time.sleep(options.every)
    finally:
        inhibitor.stop()


def _look(options: WatchOptions, waiting: LeftWatch, inhibitor: Inhibitor | None = None) -> None:
    settings = config.load_settings()
    procs = scanner.scan()
    sessions = scanner.sessions(procs=procs)
    if inhibitor is not None:
        if settings.keeps_awake:
            inhibitor.update(any(s.status == "busy" for s in sessions))
        else:
            inhibitor.stop()
    left = scanner.group([p for p in procs if not p.session_alive])

    for session_id, announced_at in ended_marks.pending():
        if not options.clean_ended or time.time() - announced_at > ENDED_GRACE_S:
            ended_marks.settle(session_id)
            continue
        targets = [
            p
            for group in left
            if group.session_id == session_id
            for p in group.procs
            if not config.is_protected(p.command, settings)
        ]
        if not targets:
            continue
        place = next((g.title or g.project for g in left if g.session_id == session_id), "a session")
        gone = act.kill(targets, reason="session_ended", place=place)
        if gone:
            print(f"{place} ended: killed {_count(gone)} it left running.", flush=True)
            gone_pids = {p.pid for p in gone}
            for group in left:
                group.procs = [p for p in group.procs if p.pid not in gone_pids]

    if options.left_limit is not None:
        for group, due in waiting.due(left, after_minutes=options.left_limit, settings=settings):
            place = group.title or group.project
            gone = act.kill(
                due,
                reason="left_automatic",
                place=place,
                detail=None if options.left_limit == 0 else format_limit(options.left_limit),
            )
            if gone:
                print(f"{place} is closed: killed {_count(gone)} it left running.", flush=True)

    if options.idle_limit is None:
        return
    for session in sessions:
        idle = session.idle_seconds()
        if not session.resumes or idle is None or idle < options.idle_limit * 60:
            continue
        ended = act.end(session, procs, reason="idle_automatic", settings=settings)
        if ended is None:
            continue
        freed, back = ended
        msg = f"Ended {session.name}, idle for {human_age(idle)}."
        if back is not None:
            msg += f" Resume it: {back.command}"
        print(msg, flush=True)


def _count(procs: list[Proc]) -> str:
    return f"{len(procs)} process{'es' if len(procs) != 1 else ''}"
