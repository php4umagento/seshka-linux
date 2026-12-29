from __future__ import annotations

from pathlib import Path

import cairo

from ..format import format_bytes
from ..history import Tally

WIDTH, HEIGHT = 720, 480
BACKGROUND = (0.08, 0.09, 0.11)
FOREGROUND = (0.95, 0.96, 0.97)
ACCENT = (0.98, 0.45, 0.33)
MUTED = (0.55, 0.57, 0.62)


def render(tally: Tally, period: str, path: Path) -> Path:
    """Draws a shareable card of the week's numbers -- memory freed, processes killed,
    sessions ended, disk cleaned -- and saves it as a PNG at `path`. Only the numbers are
    on it; no command lines, projects or session names."""
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIDTH, HEIGHT)
    ctx = cairo.Context(surface)

    ctx.set_source_rgb(*BACKGROUND)
    ctx.paint()

    ctx.set_source_rgb(*MUTED)
    ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
    ctx.set_font_size(18)
    ctx.move_to(48, 56)
    ctx.show_text(f"seshka, {period}")

    rows = [
        (format_bytes(tally.memory), "memory freed") if tally.memory else None,
        (str(tally.processes), f"process{'es' if tally.processes != 1 else ''} killed") if tally.processes else None,
        (str(tally.sessions), f"session{'s' if tally.sessions != 1 else ''} ended") if tally.sessions else None,
        (format_bytes(tally.disk), "disk cleaned") if tally.disk else None,
    ]
    rows = [r for r in rows if r]
    if not rows:
        rows = [("0", "cleaned up this week")]

    y = 160
    step = (HEIGHT - 200) // max(1, len(rows))
    for amount, label in rows:
        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        ctx.set_font_size(52)
        extents = ctx.text_extents(amount)
        ctx.set_source_rgb(*ACCENT)
        ctx.move_to(48, y)
        ctx.show_text(amount)

        ctx.select_font_face("sans-serif", cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_NORMAL)
        ctx.set_font_size(20)
        ctx.set_source_rgb(*FOREGROUND)
        ctx.move_to(48 + extents.x_advance + 16, y - 14)
        ctx.show_text(label)
        y += step

    ctx.set_source_rgb(*MUTED)
    ctx.set_font_size(14)
    ctx.move_to(48, HEIGHT - 32)
    ctx.show_text("seshka-linux · github.com/php4umagento/seshka-linux")

    path.parent.mkdir(parents=True, exist_ok=True)
    surface.write_to_png(str(path))
    return path
