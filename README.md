# seshka-linux

**Kill what Claude Code and Codex left behind.**

Claude Code and Codex sessions end. The dev servers, watchers, and browsers they started often don’t.
seshka-linux finds those processes on Ubuntu/Linux and lets you kill them — from a system tray app or the CLI.

Maintained by [PHP4U](https://github.com/php4umagento).  
Inspired by the macOS app [seshka](https://github.com/jigjoy-ai/seshka) by [JigJoy](https://jigjoy.ai).

<p align="center">
  <img src="docs/linux-gui-leftover.png" alt="seshka-linux leftover tab" width="340" />
  <img src="docs/linux-gui-clean.png" alt="seshka-linux clean state" width="340" />
  <img src="docs/linux-gui-sessions.png" alt="seshka-linux sessions tab" width="340" />
  <img src="docs/linux-gui-disk.png" alt="seshka-linux disk tab" width="340" />
  <img src="docs/linux-gui-history.png" alt="seshka-linux history tab" width="340" />
  <img src="docs/linux-gui-settings.png" alt="seshka-linux settings tab" width="340" />
</p>

## Features

- Finds every process stamped by a Claude Code session (`CLAUDECODE=1`) or a Codex thread (`CODEX_THREAD_ID`)
- Groups leftovers by session (ports, memory, age)
- Folds Chromium/Electron helpers into one row
- Shows open Claude Code and Codex sessions (busy/idle) and can end them
- A session seshka ends is kept for a few days so it can be resumed (`seshka ended`)
- Optional auto-end for sessions idle longer than your limit (off by default; minimum 30 minutes)
- A standalone background service (`seshka watch` / `seshka service install`) that cleans up on its own, no GUI required
- History of what was killed and why, and a weekly recap (`seshka recap`)
- Finds worktrees, scratch files and stale caches sessions left on disk (`seshka disk`)
- GUI Disk and History tabs for the two above; a "Share this week" image of the recap numbers
- Groups leftovers by git worktree when a session worked in more than one
- Protected command patterns (never killed by “kill all”)
- Optionally keeps the machine awake while a session is busy (`systemd-inhibit`)
- Checks GitHub for newer releases in the background; a short first-run tour
- System tray icon: open nest while leftovers exist, closed when clean
- CLI for scripting and SSH

Nothing is uploaded. seshka only reads `/proc` (and a few of its own files under
`~/.local/share/seshka`) and signals your own processes.

## Compatibility

| Piece | Works on |
|-------|----------|
| **CLI** (`seshka list/kill`) | Any Linux with Python **3.10+** and `/proc` (Ubuntu, Debian, Fedora, Arch, openSUSE, …) |
| **GUI** (`seshka-gui`) | Desktops with **GTK 3** + AppIndicator tray (GNOME+extension, XFCE, KDE often OK) |

CLI has no GTK dependency — fine on headless servers.

GUI system packages:

```bash
# Ubuntu / Debian
sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-ayatanaappindicator3-0.1

# Fedora
sudo dnf install python3-gobject python3-cairo gtk3 libappindicator-gtk3

# Arch
sudo pacman -S python-gobject python-cairo gtk3 libayatana-appindicator
```

(`python3-cairo`/`python-cairo` is only needed for the History tab's "Share this week" image.)

## Install

### From a `.deb` (Ubuntu/Debian)

```bash
./scripts/build-deb.sh
sudo apt install ./dist/seshka-linux_*_amd64.deb
```

### From a wheel / pip

```bash
./scripts/build-wheel.sh
pip install dist/seshka_linux-*.whl
# or from a clone:
pip install .
```

### From source (dev)

```bash
git clone git@github.com:php4umagento/seshka-linux.git
cd seshka-linux
pip install -e ".[dev]"
```

Optional desktop menu entry (pip/source installs):

```bash
mkdir -p ~/.local/share/applications
cp packaging/seshka.desktop ~/.local/share/applications/
```

## Usage

### CLI

```bash
seshka list
seshka list --all
seshka list --json

seshka kill --all -n              # dry-run leftovers
seshka kill --all
seshka kill --pid 1234
seshka kill --session 529d2a31

seshka clean                      # same as kill --all, plus the history log
seshka clean --here                # only what was left in this folder

seshka end-session 1026071 -n     # end an open Claude or Codex session
seshka ended                      # sessions seshka ended, and how to resume each

seshka recap                      # what seshka cleaned up this week, and in total
seshka disk                       # worktrees, scratch files and caches sessions left behind
seshka remove <id>                # remove one of the items `seshka disk` listed

seshka protect <word>             # never kill in bulk a process whose command has this word
seshka protect                    # list protected words
seshka unprotect <word>

seshka gui                        # tray + window
```

### Watching in the background

There is no menu bar on a server, so `seshka watch` does what the GUI does while it sits in
the tray — as a foreground loop you can also run as a `systemd --user` service:

```bash
seshka watch --clean-leftovers 10 --end-idle 120   # foreground; Ctrl-C to stop

seshka service install --clean-leftovers 10 --end-idle 120
seshka service status
seshka service remove
```

Each switch is off unless you name it:

- `--clean-leftovers <minutes>` kills whatever closed sessions left running, once it has been
  left that long (`0` for at once).
- `--end-idle <minutes>` ends sessions that have waited that long. `seshka ended` says how to
  resume each one.
- `--clean-ended` kills what a session left running the moment it ends, instead of waiting for
  `--clean-leftovers`'s age limit. Needs the Claude Code plugin below.
- `--every <seconds>` how often to look (5 unless said).

Protected words (`seshka protect`) are never killed by any of them. The service is your own
(`systemctl --user`), needs no root, and logs to `journalctl --user -u seshka`.

### The Claude Code plugin

A small plugin, in this repo's `plugin/` directory, tells seshka the moment a session ends by
writing to a marker it reads under `~/.local/share/seshka`. It is what `--clean-ended` needs;
everything else works without it. From a Claude Code session:

```
/plugin marketplace add php4umagento/seshka-linux
/plugin install seshka@seshka-linux
```

Compatible shortcuts (like the macOS binary):

```bash
seshka --list
seshka --kill 1234
seshka --kill-session 1026071
```

### GUI

```bash
seshka-gui
# or
seshka gui
```

Tabs: **Leftover**, **Sessions**, **Disk**, **History**, **Settings**, **About**.
Tray menu: open window, refresh, kill all leftovers, end idle sessions, quit.

- **Disk** lists worktrees, scratch files and stale caches, with a Remove button per item.
- **History** lists the last 14 days of clean-ups, tagged `AUTO` when seshka acted on its own,
  with a "Share this week" button that saves a numbers-only PNG (no names or commands) to
  `~/Pictures`.
- **Settings** also has a "keep the machine awake while a session is working" switch
  (`systemd-inhibit`) and a release-check toggle.

A short tour shows once, the first time the window opens.

Settings are stored in `~/.config/seshka/config.json`.

## How it works

Claude Code sets `CLAUDECODE=1` (plus session and parent PID) on everything it starts; Codex
puts `CODEX_THREAD_ID` on everything it runs. A process is a **leftover** once that parent
session is gone. Processes that hide their environment (some browsers) are still attributed
if an ancestor was marked.

Session titles/projects are read from `~/.claude/projects` and `~/.claude/sessions` for Claude
Code, and from `~/.codex/sessions` and `~/.codex/session_index.jsonl` for Codex.

seshka's own bookkeeping — history, the 14-day cleanup log, and sessions kept for resuming —
lives under `~/.local/share/seshka`, never leaves the machine, and the cleanup log (the only
place command lines are kept) is written `0600`.

## Development

```bash
pip install -e ".[dev]"
pytest
./scripts/build-wheel.sh
./scripts/build-deb.sh
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## Packaging

| Artifact | Command | Install |
|----------|---------|---------|
| Wheel / sdist | `./scripts/build-wheel.sh` | `pip install dist/seshka_linux-*.whl` |
| Debian package | `./scripts/build-deb.sh` | `sudo apt install ./dist/seshka-linux_*.deb` |

CI builds these on every push (see `.github/workflows/ci.yml`).

## License

MIT © PHP4U — see [LICENSE](LICENSE).

Third-party / upstream attribution (including reused matryoshka icons from JigJoy’s seshka):  
[NOTICE](NOTICE) and [THIRD_PARTY.md](THIRD_PARTY.md).

Upstream macOS app: [jigjoy-ai/seshka](https://github.com/jigjoy-ai/seshka) (MIT).
