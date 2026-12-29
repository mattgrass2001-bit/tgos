#!/usr/bin/python3
"""Draws the signs of PDF Viewer's quick tools (a marker, a pen, notes, letters): python3 pdf_tools.py DESTDIR   (install.sh runs it)

Okular doesn't ask the icon theme for them. It lays pictures of its own on each other, a sheet of paper with a yellow marker on it, and gives some of them the color of the tool. These files have
the names and the sizes of Okular's, and show our line signs: what has the tool's color is white here, because Okular multiplies it with that color.

A file for a marker or a pen has three pictures one below the other: with the color, as it is, and with the color again.
"""
import json
import sys
from pathlib import Path

LOOK = Path(__file__).resolve().parent.parent / "look/draw"
sys.path.insert(0, str(LOOK))
from boot import box, coverage, moved, over, png, polygons  # noqa: E402

PICTURES = Path("usr/share/okular/pics")
SIDE = 32                                               # the size of one picture, and twice that in the files whose name ends with @2x
GRAY = (125, 133, 144)                                  # the lines: the picture is the same in light and in dark, and this gray can be seen on both
WHITE = (255, 255, 255)
DARKER = (130, 130, 130)                               # half of the tool's color
CLEAR = (0, 0, 0, 0.)


def lines(name, side, dx=0., dy=0.):
    """One of the line signs, and what its second line goes around: how much of each point both cover."""
    drawing, = json.loads((LOOK / "lines.json").read_text())["drawings"][name]
    shapes = moved(polygons(drawing[2]), side / 24, dx * 24 / SIDE, dy * 24 / SIDE)
    return coverage([shapes], side, side), coverage([shapes[1:2]], side, side)


def pen(name, side):
    """A line sign that is filled with the color."""
    line, tip = lines(name, side)

    def pixel(x, y):
        if y < side:
            return (*WHITE, min(1., tip[y][x]))
        return (*GRAY, min(1., line[y - side][x])) if y < 2 * side else CLEAR
    return side, 3 * side, pixel


def letter(side):
    line, _ = lines("type", side, 2, -2)                # Okular draws this one 2 to the left and 2 down
    return side, side, lambda x, y: (*WHITE, min(1., line[y][x]))


def note(side, left, top, width, height, words):
    """A sheet in the tool's color, with darker lines: the edge, and each of WORDS (left, top, length)."""
    k = side / SIDE

    def pixel(x, y):
        def part(*measures):
            return box(x, y, *(m * k for m in measures))
        whole, within = part(left, top, width, height, 4), part(left + 2, top + 2, width - 4, height - 4, 2)
        dark = max(part(a, b, long, 2, 1) for a, b, long in words)
        return over((*DARKER, dark * within), over((*WHITE, within), (*DARKER, whole)))
    return side, side, pixel


def pictures(side):
    return {"tool-base-okular": (side, side, lambda x, y: CLEAR),
            "tool-highlighter-okular-colorizable": pen("highlighter", side),
            "tool-ink-okular-colorizable": pen("pencil", side),
            "tool-note-inline-okular-colorizable": note(side, 2, 8, 28, 16, [(8, 15, 16)]),
            "tool-note-okular-colorizable": note(side, 4, 4, 24, 24, [(10, 11, 12), (10, 16, 12), (10, 21, 7)]),
            "tool-typewriter-okular-colorizable": letter(side)}


def draw(out):
    for ending, side in ("", SIDE), ("@2x", 2 * SIDE):
        for name, (width, height, pixel) in pictures(side).items():
            path = out / f"{name}{ending}.png"
            if not path.is_file():
                sys.exit(f"packaging/apps: Okular has no {path.name} anymore. Look at its PageViewAnnotator::makeToolPixmap for the new names")
            path.unlink()                               # the file can be a link to one that others have too
            png(path, width, height, pixel)
            path.chmod(0o644)


if __name__ == "__main__":
    draw(Path(sys.argv[1]) / PICTURES)
