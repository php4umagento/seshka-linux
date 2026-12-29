from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__, act, config, disk, resumable, scanner, service, watch
from .format import format_bytes, human_age
from .history import load_history
from .store import Store


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="seshka",
        description="Kill what Claude Code and Codex left behind (Linux).",
    )
    parser.add_argument("--version", action="version", version=f"seshka-linux {__version__}")
    sub = parser.add_subparsers(dest="command")

    list_p = sub.add_parser("list", help="List leftover and open-session processes")
    list_p.add_argument("--all", action="store_true", help="Include processes from open sessions")
    list_p.add_argument("--json", action="store_true", help="Machine-readable output")
    list_p.set_defaults(func=cmd_list)

    kill_p = sub.add_parser("kill", help="Terminate leftover processes")
    kill_p.add_argument("--pid", type=int, nargs="+", help="Kill specific PID(s)")
    kill_p.add_argument("--session", help="Kill leftovers matching session id prefix")
    kill_p.add_argument("--all", action="store_true", help="Kill every leftover")
    kill_p.add_argument(
        "--force-alive",
        action="store_true",
        help="With --session, also kill processes from open sessions",
    )
    kill_p.add_argument("-n", "--dry-run", action="store_true", help="Show targets only")
    kill_p.set_defaults(func=cmd_kill)

    end_p = sub.add_parser("end-session", help="End an open Claude Code session by its claude PID")
    end_p.add_argument("pid", type=int, help="PID of the claude process")
    end_p.add_argument("-n", "--dry-run", action="store_true")
    end_p.set_defaults(func=cmd_end_session)

    gui_p = sub.add_parser("gui", help="Open the system-tray GUI")
    gui_p.set_defaults(func=cmd_gui)

    clean_p = sub.add_parser("clean", help="Kill everything left running, except protected processes")
    clean_p.add_argument("--here", action="store_true", help="Only what was left in this folder")
    clean_p.add_argument("-n", "--dry-run", action="store_true")
    clean_p.set_defaults(func=cmd_clean)

    recap_p = sub.add_parser("recap", help="What seshka cleaned up in the last week")
    recap_p.set_defaults(func=cmd_recap)

    disk_p = sub.add_parser("disk", help="What sessions left on disk: worktrees, scratch files, caches")
    disk_p.set_defaults(func=cmd_disk)

    remove_p = sub.add_parser("remove", help="Remove a worktree or scratch item that `seshka disk` listed")
    remove_p.add_argument("id", help="The id shown by `seshka disk`")
    remove_p.set_defaults(func=cmd_remove)

    ended_p = sub.add_parser("ended", help="Sessions seshka ended, and how to resume each")
    ended_p.set_defaults(func=cmd_ended)

    protect_p = sub.add_parser("protect", help="Never kill in bulk a process whose command has this word")
    protect_p.add_argument("word", nargs="?")
    protect_p.set_defaults(func=cmd_protect)

    unprotect_p = sub.add_parser("unprotect", help="Remove a protected word")
    unprotect_p.add_argument("word")
    unprotect_p.set_defaults(func=cmd_unprotect)

    # `watch` and `service` take their own free-form options (e.g. `--clean-leftovers 10`) and are
    # dispatched directly in main() before argparse sees them, rather than as subparsers: argparse's
    # REMAINDER does not reliably capture leading `--` options.
    sub.add_parser("watch", help="Keep watching as a foreground service")
    sub.add_parser("service", help="Run `seshka watch` in the background via systemd --user")

    # Compatibility with original macOS binary flags
    parser.add_argument("--list", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--kill", metavar="PID", type=int, help=argparse.SUPPRESS)
    parser.add_argument("--kill-session", metavar="PID", type=int, help=argparse.SUPPRESS)

    return parser


def cmd_list(args: argparse.Namespace) -> int:
    store = Store()
    store.refresh_sync()
    orphans = store.orphans
    live = store.live if args.all else []
    leftover_procs = [p for g in orphans for p in g.procs]
    alive_procs = scanner.scan()
    alive_count = sum(1 for p in alive_procs if p.session_alive)

    if args.json:
        def dump_groups(groups):
            return [
                {
                    "session_id": g.session_id,
                    "project": g.project,
                    "title": g.title,
                    "memory": g.memory,
                    "procs": [
                        {
                            "pid": p.pid,
                            "command": p.command,
                            "age_s": p.age_s,
                            "memory": p.memory,
                            "ports": p.ports,
                            "helpers": len(p.helpers),
                            "session_alive": p.session_alive,
                        }
                        for p in g.procs
                    ],
                }
                for g in groups
            ]

        print(
            json.dumps(
                {
                    "leftovers": len(leftover_procs),
                    "alive_tagged": alive_count,
                    "orphans": dump_groups(orphans),
                    "live": dump_groups(store.live),
                    "sessions": [
                        {
                            "pid": s.pid,
                            "session_id": s.session_id,
                            "project": s.project,
                            "title": s.title,
                            "status": s.status,
                            "idle_s": s.idle_seconds(),
                            "memory": s.memory,
                            "bg": len(s.procs),
                        }
                        for s in store.sessions
                    ],
                },
                indent=2,
            )
        )
        return 0

    print(
        f"Found {len(leftover_procs)} leftover process(es), "
        f"{alive_count} still tied to open sessions."
    )
    _print_groups(orphans, empty="No leftover processes.")
    if args.all:
        print("Live (open-session background, unmatched):")
        _print_groups(live, empty="  (none)")
        print()
        print("All open-session tagged processes:")
        _print_groups(scanner.group([p for p in alive_procs if p.session_alive]), empty="  (none)")

    if store.sessions:
        print("Open Claude Code sessions:")
        for s in store.sessions:
            sid = (s.session_id or "?")[:8]
            idle = s.idle_seconds()
            state = s.status
            if s.status == "idle" and idle is not None:
                state = f"idle {human_age(idle)}"
            title = s.title or s.project
            print(
                f"  pid {s.pid}  {sid}  {state:12}  "
                f"{human_age(s.process.age_s):>4}  {format_bytes(s.memory):>7}  "
                f"{title}  (+{len(s.procs)} bg)"
            )
    else:
        print("No open Claude Code sessions.")
    return 0


def _print_groups(groups, empty: str) -> None:
    if not groups:
        print(empty)
        return
    print()
    for group in groups:
        title = f" — {group.title}" if group.title else ""
        print(f"session {group.short_id}  {group.project}{title}  ({format_bytes(group.memory)})")
        for proc in group.procs:
            ports = f" :{','.join(proc.ports)}" if proc.ports else ""
            helpers = f" (+{len(proc.helpers)} helpers)" if proc.helpers else ""
            print(
                f"  {proc.pid:>7}  {human_age(proc.age_s):>4}  "
                f"{format_bytes(proc.memory):>7}{ports:>10}  {proc.short_command}{helpers}"
            )
        print()


def cmd_kill(args: argparse.Namespace) -> int:
    store = Store()
    store.refresh_sync()
    all_procs = scanner.scan()
    leftovers = [p for p in all_procs if not p.session_alive]

    if args.pid:
        wanted = set(args.pid)
        targets = [p for p in all_procs if p.pid in wanted]
        missing = wanted - {p.pid for p in targets}
        if missing:
            print(
                f"PID(s) not Claude-tagged (or gone): {', '.join(map(str, sorted(missing)))}",
                file=sys.stderr,
            )
    elif args.session:
        pool = all_procs if args.force_alive else leftovers
        targets = [p for p in pool if p.session_id.startswith(args.session)]
        if not targets:
            print(f"No matching processes for session prefix {args.session!r}", file=sys.stderr)
            return 1
    elif args.all:
        targets = [p for p in leftovers if not store.is_protected(p)]
        if not targets:
            print("Nothing leftover to kill.")
            return 0
    else:
        print("Specify --pid, --session, or --all", file=sys.stderr)
        return 2

    targets = [p for p in targets if not store.is_protected(p)]
    total = sum(p.memory for p in targets)
    print(f"Killing {len(targets)} process(es) holding ~{format_bytes(total)}:")
    for proc in targets:
        print(f"  {proc.pid}  {proc.short_command}")
    if args.dry_run:
        print("Dry run — no signals sent.")
        return 0
    gone = act.kill(targets, reason="command", place="the command line")
    still_running = len(targets) - len(gone)
    print(f"Done. Exited: {len(gone)}. Still running: {still_running}. Freed ~{format_bytes(total)}.")
    return 0


def cmd_end_session(args: argparse.Namespace) -> int:
    store = Store()
    store.refresh_sync()
    session = next((s for s in store.sessions if s.pid == args.pid), None)
    if not session:
        print(f"not an open Claude Code session: {args.pid}", file=sys.stderr)
        return 1
    targets = [session.process] + [p for p in session.procs if not store.is_protected(p)]
    total = sum(p.memory for p in targets)
    print(f"Ending session {args.pid} ({session.project}) — {len(targets)} process(es), {format_bytes(total)}")
    for p in targets:
        print(f"  {p.pid}  {p.short_command}")
    if args.dry_run:
        print("Dry run — no signals sent.")
        return 0
    ended = act.end(session, scanner.scan(), reason="ended", settings=store.settings)
    if ended is None:
        print(f"session {args.pid}: STILL RUNNING")
        return 1
    freed, back = ended
    print(f"session {args.pid}: ended, freed {format_bytes(freed)}")
    if back is not None:
        print(f"Resume it: {back.command}")
    return 0


def cmd_gui(_args: argparse.Namespace) -> int:
    from .gui.app import main as gui_main

    return gui_main()


def cmd_clean(args: argparse.Namespace) -> int:
    store = Store()
    store.refresh_sync()
    targets = store.killable_orphans()
    if args.here:
        here = os.getcwd()
        targets = [p for p in targets if p.cwd == here or p.cwd.startswith(here + "/")]
    if not targets:
        print("Nothing leftover to kill.")
        return 0
    total = sum(p.memory for p in targets)
    print(f"Killing {len(targets)} process(es) holding ~{format_bytes(total)}:")
    for proc in targets:
        print(f"  {proc.pid}  {proc.short_command}")
    if args.dry_run:
        print("Dry run — no signals sent.")
        return 0
    gone = act.kill(targets, reason="command", place="the command line")
    print(f"Done. Exited: {len(gone)}. Freed ~{format_bytes(total)}.")
    return 0


def cmd_recap(_args: argparse.Namespace) -> int:
    history = load_history()
    if history.total.is_empty:
        print("seshka has cleaned up nothing yet. `seshka list` shows what there is to clean.")
        return 0
    week = history.week()
    if week.is_empty:
        print("seshka cleaned up nothing in the last 7 days.")
    else:
        print(f"seshka, {history.period()}:")
        for amount, what in _tally_lines(week):
            print(f"  {amount:>9}  {what}")
    if history.total != week:
        print()
        parts = [f"{amount} {what}" for amount, what in _tally_lines(history.total)]
        print("Since the beginning: " + ", ".join(parts) + ".")
    return 0


def _tally_lines(tally) -> list[tuple[str, str]]:
    lines: list[tuple[str, str]] = []
    if tally.memory > 0:
        lines.append((format_bytes(tally.memory), "of memory freed"))
    if tally.processes > 0:
        lines.append((str(tally.processes), f"process{'es' if tally.processes != 1 else ''} killed"))
    if tally.sessions > 0:
        auto = f" ({tally.automatic} automatically)" if tally.automatic > 0 else ""
        lines.append((str(tally.sessions), f"session{'s' if tally.sessions != 1 else ''} ended{auto}"))
    if tally.disk > 0:
        lines.append((format_bytes(tally.disk), "of disk cleaned"))
    return lines


def cmd_disk(_args: argparse.Namespace) -> int:
    ctx = disk.context()
    items = disk.worktrees(ctx) + disk.scratch(ctx) + disk.caches_found()
    if not items:
        print("Nothing on disk to offer back.")
        return 0
    disk.measure([i for i in items if i.bytes is None])
    for item in items:
        size = format_bytes(item.bytes or 0)
        state = "" if item.state == "removable" else f"  ({item.state})"
        print(f"{item.id:<28}  {item.kind:<8}  {size:>8}  {item.title}  —  {item.detail}{state}")
    print("  Remove one: seshka remove <id>")
    return 0


def cmd_remove(args: argparse.Namespace) -> int:
    ctx = disk.context()
    items = {i.id: i for i in disk.worktrees(ctx) + disk.scratch(ctx) + disk.caches_found()}
    item = items.get(args.id)
    if not item:
        print(f"No such disk item: {args.id}. `seshka disk` lists them.", file=sys.stderr)
        return 1
    disk.measure([item])
    error = disk.remove(item, ctx)
    if error:
        print(f"Not removed: {error}", file=sys.stderr)
        return 1
    history = load_history()
    from .history import Tally

    history.add(Tally(disk=item.bytes or 0))
    history.save()
    print(f"Removed {item.title}, {format_bytes(item.bytes or 0)} back.")
    return 0


def cmd_ended(_args: argparse.Namespace) -> int:
    sessions = resumable.load()
    if not sessions:
        print("seshka has ended no session lately.")
        return 0
    import time

    for s in sessions:
        ago = human_age(max(0, int(time.time() - s.ended.timestamp())))
        print(f"{s.title}  ({s.harness}, ended {ago} ago)")
        print(f"    {s.command}")
    return 0


def cmd_protect(args: argparse.Namespace) -> int:
    settings = config.load_settings()
    if args.word:
        settings = config.add_protected(args.word, settings)
    _print_protected(settings)
    return 0


def cmd_unprotect(args: argparse.Namespace) -> int:
    settings = config.remove_protected(args.word)
    _print_protected(settings)
    return 0


def _print_protected(settings: config.Settings) -> None:
    words = settings.protected_patterns
    if not words:
        print("No process is protected.")
        return
    quoted = ", ".join(f'"{w}"' for w in words)
    print(f"Never killed in bulk: a process whose command has {quoted}")


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)

    # `watch` and `service` own everything after their name, including `--` options argparse
    # would otherwise try to validate against the top-level parser.
    if argv[:1] == ["watch"]:
        watch.run(argv[1:])
        return 0
    if argv[:1] == ["service"]:
        return service.run(argv[1:])

    parser = build_parser()
    args = parser.parse_args(argv)

    # macOS-compatible top-level flags
    if getattr(args, "list", False):
        return cmd_list(argparse.Namespace(all=True, json=False))
    if getattr(args, "kill", None) is not None:
        return cmd_kill(
            argparse.Namespace(pid=[args.kill], session=None, all=False, force_alive=False, dry_run=False)
        )
    if getattr(args, "kill_session", None) is not None:
        return cmd_end_session(argparse.Namespace(pid=args.kill_session, dry_run=False))

    if not args.command:
        parser.print_help()
        return 2
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
