from __future__ import annotations

from . import cleanup_log, config, killer
from .cleanup_log import Cleanup, CleanupItem
from .history import Tally, load_history
from .models import Proc, RunningSession
from .resumable import Resumable, load as load_resumable, save as save_resumable


def kill(
    procs: list[Proc],
    *,
    reason: str,
    place: str,
    detail: str | None = None,
    session_pid: int | None = None,
) -> list[Proc]:
    """Kills, and writes the bookkeeping the Mac app does around it: what went is counted and
    logged with the reason, so it is never a mystery where a process went."""
    killer.terminate(procs)
    gone = [p for p in procs if not killer.is_running(p.pid)]
    if not gone:
        return []
    ended = sum(1 for p in gone if p.pid == session_pid)
    history = load_history()
    history.add(
        Tally(
            processes=len(gone) - ended,
            sessions=ended,
            automatic=ended if reason in cleanup_log.AUTOMATIC_REASONS else 0,
            memory=sum(p.memory for p in gone),
        )
    )
    history.save()
    cleanup_log.note(
        Cleanup(
            reason=reason,
            detail=detail,
            items=[CleanupItem.from_proc(p, place=place, session=p.pid == session_pid) for p in gone],
        )
    )
    return gone


def end(
    session: RunningSession,
    among: list[Proc],
    *,
    reason: str,
    settings: config.Settings,
) -> tuple[int, Resumable | None] | None:
    """Ends an open session: its own process and what it has running, except protected processes.
    None when the agent's process would not go."""
    back = Resumable.from_session(session)
    known = {p.pid for p in session.procs}
    recent = [
        p
        for p in among
        if p.session_alive
        and p.harness == session.harness
        and p.session_id == session.session_id
        and p.pid not in known
    ]
    candidates = [session.process] + session.procs + recent
    targets = [p for p in candidates if not config.is_protected(p.command, settings)]
    gone = kill(targets, reason=reason, place=session.name, session_pid=session.process.pid)
    if not any(p.pid == session.process.pid for p in gone):
        return None
    if back is not None:
        save_resumable([back] + load_resumable())
    return sum(p.memory for p in gone), back
