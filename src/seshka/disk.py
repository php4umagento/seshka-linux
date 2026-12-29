from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from . import scanner

HOME = str(Path.home())
SCRATCH_ROOT = f"/tmp/claude-{os.getuid()}"
SMALLEST_CACHE = 100 * 1024 * 1024

# Caches a tool refills on its own: clearing one never leaves anything broken.
CACHES = [
    ("Gradle caches", [".gradle/caches"], "Gradle downloads its dependencies again on the next build."),
    ("pnpm store", [".local/share/pnpm/store", ".cache/pnpm"], "pnpm downloads packages again on the next install."),
    ("Yarn cache", [".yarn/berry/cache", ".cache/yarn"], "Yarn downloads packages again on the next install."),
    ("npm cache", [".npm/_cacache"], "npm downloads packages again on the next install."),
    ("Bun cache", [".bun/install/cache"], "Bun downloads packages again on the next install."),
    ("Homebrew downloads", [".cache/Homebrew"], "Installed packages stay. Only the downloaded installers go."),
    ("pip cache", [".cache/pip"], "pip downloads packages again on the next install."),
    ("uv cache", [".cache/uv"], "uv downloads packages again on the next install."),
    ("Cargo registry", [".cargo/registry"], "Cargo downloads crates again on the next build."),
    ("Go build cache", [".cache/go-build"], "Go compiles everything again on the next build."),
    ("Electron downloads", [".cache/electron"], "Electron is downloaded again when a project installs it."),
]


@dataclass
class DiskItem:
    id: str
    kind: str  # worktree | scratch | cache
    title: str
    detail: str
    paths: list[str]
    state: str = "removable"  # removable | busy | uncommitted
    bytes: int | None = None
    note: str | None = None
    repository: str | None = None


@dataclass
class Context:
    folders: list[str] = field(default_factory=list)
    sessions: set[str] = field(default_factory=set)
    projects: set[str] = field(default_factory=set)

    def uses(self, path: str) -> bool:
        return any(f == path or f.startswith(path + "/") for f in self.folders)


def context() -> Context:
    procs = scanner.scan()
    sessions = scanner.sessions(procs=procs)
    ctx = Context()
    ctx.folders = [p.cwd for p in procs if p.cwd] + [s.process.cwd for s in sessions if s.process.cwd]
    ctx.sessions = {p.session_id for p in procs if p.session_id} | {
        s.session_id for s in sessions if s.session_id
    }
    unread = [s.process.cwd for s in sessions if not s.session_id and s.process.cwd]
    for folder in unread:
        ctx.folders.append(folder)
        ctx.projects.add(Path(folder).name)
    return ctx


def _repositories(extra: list[str]) -> list[str]:
    """Repositories any known project folder belongs to, found by walking up for a `.git`."""
    found: set[str] = set()
    for folder in set(extra):
        at = folder
        while len(at) > 1:
            if os.path.exists(os.path.join(at, ".git")):
                found.add(at)
                break
            parent = os.path.dirname(at)
            if parent == at:
                break
            at = parent
    return sorted(found)


def worktrees(ctx: Context) -> list[DiskItem]:
    items: list[DiskItem] = []
    for repo in _repositories(ctx.folders):
        root = os.path.join(repo, ".claude", "worktrees")
        if not os.path.isdir(root):
            continue
        for name in sorted(os.listdir(root)):
            if name.startswith("."):
                continue
            path = os.path.join(root, name)
            if not os.path.isdir(path):
                continue
            items.append(_worktree(path, repo, ctx))
    return items


def _worktree(path: str, repository: str, ctx: Context) -> DiskItem:
    name = os.path.basename(path)
    state = "removable"
    if ctx.uses(path):
        state = "busy"
    elif shutil.which("git") is None:
        state = "uncommitted"
    else:
        result = subprocess.run(
            ["git", "--no-optional-locks", "-C", path, "status", "--porcelain"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0 or result.stdout.strip():
            state = "uncommitted"
    detail = os.path.basename(repository)
    try:
        touched = max(os.path.getmtime(path), 0)
        import time

        age = int(time.time() - touched)
        detail += f"  ·  untouched for {_human_age(age)}"
    except OSError:
        pass
    return DiskItem(id=path, kind="worktree", title=name, detail=detail, paths=[path], state=state, repository=repository)


def scratch(ctx: Context) -> list[DiskItem]:
    if not os.path.isdir(SCRATCH_ROOT):
        return []
    by_project: dict[str, list[str]] = {}
    for project in os.listdir(SCRATCH_ROOT):
        if project in ctx.projects:
            continue
        project_dir = os.path.join(SCRATCH_ROOT, project)
        if not os.path.isdir(project_dir):
            continue
        for session in os.listdir(project_dir):
            session_dir = os.path.join(project_dir, session)
            if session in ctx.sessions or not os.path.isdir(session_dir):
                continue
            if not _is_stale(session_dir):
                continue
            by_project.setdefault(project, []).append(session_dir)

    items: list[DiskItem] = []
    rest_paths: list[str] = []
    rest_bytes = 0
    rest_projects = 0
    for project, paths in by_project.items():
        size = sum(_du(p) for p in paths)
        if size < 20 * 1024 * 1024:
            rest_paths += paths
            rest_bytes += size
            rest_projects += 1
            continue
        items.append(
            DiskItem(
                id=f"scratch:{project}",
                kind="scratch",
                title=project,
                detail=f"{len(paths)} closed session{'s' if len(paths) != 1 else ''}",
                paths=paths,
                bytes=size,
            )
        )
    items.sort(key=lambda i: i.bytes or 0, reverse=True)
    if rest_bytes > 0:
        title = "All projects" if not items else f"{rest_projects} other project{'s' if rest_projects != 1 else ''}"
        items.append(
            DiskItem(
                id="scratch:rest",
                kind="scratch",
                title=title,
                detail=f"{len(rest_paths)} closed session{'s' if len(rest_paths) != 1 else ''}",
                paths=rest_paths,
                bytes=rest_bytes,
            )
        )
    return items


def _is_stale(path: str, minimum_age_s: int = 3600) -> bool:
    candidates = [path, os.path.join(path, "tasks"), os.path.join(path, "scratchpad")]
    newest = 0.0
    for c in candidates:
        try:
            newest = max(newest, os.path.getmtime(c))
        except OSError:
            continue
    if newest == 0.0:
        return False
    import time

    return time.time() - newest > minimum_age_s


def caches_found() -> list[DiskItem]:
    items: list[DiskItem] = []
    for name, rel_paths, note in CACHES:
        found = [os.path.join(HOME, p) for p in rel_paths if os.path.exists(os.path.join(HOME, p))]
        if not found:
            continue
        items.append(
            DiskItem(
                id=f"cache:{name}",
                kind="cache",
                title=name,
                detail=", ".join(_abbreviate(p) for p in found),
                paths=found,
                note=note,
            )
        )
    return items


def measure(items: list[DiskItem]) -> None:
    for item in items:
        item.bytes = sum(_du(p) for p in item.paths)


def remove(item: DiskItem, ctx: Context) -> str | None:
    if item.kind == "worktree":
        path = item.paths[0]
        now = _worktree(path, item.repository or "", ctx)
        if now.state != item.state:
            return "It changed since the list was made. Nothing was removed."
        if now.state == "busy":
            return "A session or a process is running in it"
        if now.state == "removable" and shutil.which("git"):
            result = subprocess.run(
                ["git", "-C", item.repository or "", "worktree", "remove", path],
                capture_output=True,
                text=True,
                check=False,
            )
            return None if result.returncode == 0 else result.stderr.strip() or "git refused to remove it"
        return _delete(item.paths)
    return _delete(item.paths)


def _delete(paths: list[str]) -> str | None:
    error: str | None = None
    for path in paths:
        if not (path.startswith(HOME + "/") or path.startswith(SCRATCH_ROOT + "/")):
            continue
        try:
            if os.path.isdir(path) and not os.path.islink(path):
                shutil.rmtree(path)
            else:
                os.remove(path)
        except OSError as exc:
            error = error or str(exc)
    return error


def _du(path: str) -> int:
    try:
        result = subprocess.run(["du", "-sk", path], capture_output=True, text=True, check=False)
        return int(result.stdout.split()[0]) * 1024
    except (OSError, ValueError, IndexError):
        return 0


def _abbreviate(path: str) -> str:
    return "~" + path[len(HOME):] if path.startswith(HOME) else path


def _human_age(seconds: int) -> str:
    from .format import human_age

    return human_age(seconds)
