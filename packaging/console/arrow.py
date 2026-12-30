#!/usr/bin/python3
"""Draws the mouse's arrow of console mode: a slim arrowhead with its wings swept back, folded along the middle. arrow.py FILE writes it as a cursor for each size that Qt may ask for (the format of Xcursor).

Why it is not in the theme of the system: KWin draws every program's arrow from one theme, so the desktop's would change too. Console mode's own program gets this one alone (tgos.console.app).
The size: at KDE's usual one, 24, the picture is 32 points large. Graphics cards show an arrow of up to 64 dots by themselves, so it moves smoothly while a game keeps the card busy. That holds up to a scale of
200 %; above that KWin draws it, as it does with every other arrow from a certain scale on.
"""
from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

SIZES = (24, 28, 32, 36, 40, 48, 56, 64, 72, 96, 120, 144)
WIDE = 32 / 24                          # the side of the picture for a size of 1
UNIT = 21                               # the size at which a length below is a dot long
TIP = 1.9                               # from the picture's corner to the tip, both ways: the tip is where the arrow points
TURN = math.radians(-36)                # its middle, from straight up
LONG, HALF, NOTCH = 22.6, 8.7, 16.0     # from the tip to the ends of the wings, from the middle to them, and from the tip to the notch between them
SIDE, BACK = (3.55, 11.9), (4.3, 17.7)  # what the outer and the rear edge of a wing bend toward
ROUND, EDGE = 0.55, 1.05                # its corners, and the dark line around it
LIGHT, SHADE, DARK = (255, 255, 255), (192, 204, 224), (16, 19, 25)


def bend(a: tuple[float, float], to: tuple[float, float], b: tuple[float, float], parts: int = 10) -> list[tuple[float, float]]:
    """A curve from A to B without its last point."""
    return [tuple((1 - t) ** 2 * p + 2 * t * (1 - t) * q + t * t * r for p, q, r in zip(a, to, b)) for t in (i / parts for i in range(parts))]


WING = [*bend((0, 0), SIDE, (HALF, LONG)), *bend((HALF, LONG), BACK, (0, NOTCH))]
SHAPE = [*WING, (0, NOTCH), *((-x, y) for x, y in WING[:0:-1])]


def away(x: float, y: float) -> float:
    """How far a point is from the shape: below 0 inside of it."""
    near, inside = math.inf, False
    for (ax, ay), (bx, by) in zip(SHAPE, SHAPE[1:] + SHAPE[:1]):
        ex, ey, px, py = bx - ax, by - ay, x - ax, y - ay
        t = max(0.0, min(1.0, (px * ex + py * ey) / (ex * ex + ey * ey)))
        near = min(near, math.hypot(px - t * ex, py - t * ey))
        if (ay > y) != (by > y) and x < ax + (y - ay) * ex / ey:
            inside = not inside
    return (-near if inside else near) - ROUND


def picture(size: int) -> tuple[int, int, bytes]:
    """The side in dots, where the tip is, and the dots: blue, green, red, alpha, with the colors multiplied by the last."""
    dots = size / UNIT
    side = math.ceil(size * WIDE / (12 if size >= 72 else 4)) * (12 if size >= 72 else 4)          # Wayland takes only pictures that can be divided by the scale
    cos, sin = math.cos(-TURN), math.sin(-TURN)
    out = bytearray()

    def cover(distance: float) -> float:
        return max(0.0, min(1.0, 0.5 - distance * dots))
    for j in range(side):
        for i in range(side):
            px, py = (i + 0.5) / dots - TIP, (j + 0.5) / dots - TIP
            x, y = px * cos - py * sin, px * sin + py * cos
            d = away(x, y)
            shadow = 0.34 * max(0.0, 1 - max(0.0, away(x - 0.5, y - 1.0) - 0.3) / 2.2) ** 2 if d < 5 else 0.0
            edge, face, fold = cover(d - EDGE), cover(d), max(0.0, min(1.0, 0.5 + x * dots))
            alpha = shadow * (1 - 0.92 * edge) + 0.92 * edge
            color = [c * 0.92 * edge for c in DARK]
            lit = [a * (1 - fold) + b * fold for a, b in zip(LIGHT, SHADE)]
            alpha = alpha * (1 - face) + face
            r, g, b = (c * (1 - face) + n * face for c, n in zip(color, lit))
            out += bytes(min(255, round(v)) for v in (b, g, r, alpha * 255))
    return side, round(TIP * dots), bytes(out)


def cursor() -> bytes:
    head, body, at = b"", b"", 16 + 12 * len(SIZES)
    for size in SIZES:
        side, tip, dots = picture(size)
        chunk = struct.pack("<9I", 36, 0xFFFD0002, size, 1, side, side, tip, tip, 0) + dots
        head += struct.pack("<3I", 0xFFFD0002, size, at + len(body))
        body += chunk
    return b"Xcur" + struct.pack("<3I", 16, 0x10000, len(SIZES)) + head + body


if __name__ == "__main__":
    file = Path(sys.argv[1])
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(cursor())
