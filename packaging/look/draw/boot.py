#!/usr/bin/python3
"""Draws the pictures of a start: the shield, the line that moves, the field for the disk's password: python3 boot.py OUT_DIR

install.sh runs this at every build and needs nothing but Python. The two pictures with letters in them (the name of the keyboard layout, Caps Lock) are drawn by
hand and kept in ../files/usr/share/plymouth/themes/tgos, because the build has no program for letters:
    python3 boot.py --letters FONT.ttf ply-keymap-metadata.h OUT_DIR        (needs Pillow; the header is in Plymouth's source, src/libply-splash-graphics)

Plymouth (its plug-in two-step) places a picture by a share of the screen's height only, so the distance between two of them would change with the screen. Every
picture here is as high as its distance from the shield asks for, clear where nothing is, and stands in the middle of the screen. All measures are in points from there.
"""
import json
import math
import re
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from colors import DARK                                 # noqa: E402
from icons import start                                 # noqa: E402

SHIELD = 90                                             # as in the loading picture after signing in (splash/Splash.qml)
LINE, THICK, BELOW = 162, 3, 99                         # the line: how long, how thick, how far below the middle
REST = .2                                               # the line where it is not lit: as with a slider
RUN, FRAMES = 54, 60                                    # the bright piece that runs along it, and its pictures: 30 a second, and Plymouth starts again after 2 seconds
ROOM = 2 * (BELOW + THICK)                              # how high a picture of the line is: no higher than it must be, because Plymouth reads all of them before it shows the first one,
                                                        # and on a screen with a scale of 2 it works through every point that is not clear, thirty times a second
MESSAGE = 190                                           # a message of the system stands 10 below this, and so below all that a question shows. A second picture, clear and one wide, says so
FIELD, HIGH, CORNER = 280, 36, 8
LOCK = 34                                               # the field's left end with a lock in it, a picture of its own: the words below can be missing (Plymouth 26.134 loses short ones on a wide screen, KI-661)
FIELD_BELOW = 82                                        # the field's middle is where the line was
UNDER = 6                                               # clear below the field: Plymouth adds 10 before the words, together 16
DOT, STEP = 8, 14                                       # a typed letter, and the way to the next one


def color(name, alpha=1.):
    return tuple(int(DARK[name][i:i + 2], 16) for i in (0, 2, 4)) + (alpha,)


def png(path, width, height, pixel):
    """pixel(x, y) gives (red, green, blue, alpha from 0 to 1)."""
    rows = b"".join(b"\0" + b"".join(bytes((*p[:3], round(p[3] * 255))) for p in (pixel(x, y) for x in range(width))) for y in range(height))
    chunk = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b""))


# --- an SVG path as polygons, and how much of each pixel they cover -----------------------------------------------------------------------------------------------

def arc(x0, y0, r, large, sweep, x, y, n=24):
    """The points of a circle's arc. Our check mark has round ends only, never an ellipse."""
    dx, dy = (x0 - x) / 2, (y0 - y) / 2
    half = math.hypot(dx, dy)
    r = max(r, half)
    k = math.sqrt(max(0, r * r / (half * half) - 1)) * (-1 if large == sweep else 1)
    cx, cy = k * dy + (x0 + x) / 2, -k * dx + (y0 + y) / 2
    a, b = math.atan2(y0 - cy, x0 - cx), math.atan2(y - cy, x - cx)
    turn = b - a
    if sweep and turn < 0:
        turn += 2 * math.pi
    if not sweep and turn > 0:
        turn -= 2 * math.pi
    return [(cx + r * math.cos(a + turn * i / n), cy + r * math.sin(a + turn * i / n)) for i in range(1, n + 1)]


def polygons(d):
    out, x, y, words = [], 0., 0., re.findall(r"[A-Za-z]|-?\d*\.?\d+", d)
    i, cmd = 0, ""

    def number():
        nonlocal i
        i += 1
        return float(words[i - 1])
    while i < len(words):
        if words[i].isalpha():
            cmd = words[i]
            i += 1
        rel = cmd.islower()
        bx, by = (x, y) if rel else (0., 0.)
        what = cmd.upper()
        if what == "Z":
            x, y = out[-1][0]
            continue
        if what == "M":
            x, y = bx + number(), by + number()
            out.append([(x, y)])
            cmd = "l" if rel else "L"
        elif what == "L":
            x, y = bx + number(), by + number()
            out[-1].append((x, y))
        elif what in "HV":
            x, y = (bx + number(), y) if what == "H" else (x, by + number())
            out[-1].append((x, y))
        elif what in "QC":
            p = [(x, y)] + [(bx + number(), by + number()) for _ in range(2 if what == "Q" else 3)]
            for s in range(1, 17):
                q, t = p, s / 16
                while len(q) > 1:
                    q = [((1 - t) * a[0] + t * b[0], (1 - t) * a[1] + t * b[1]) for a, b in zip(q, q[1:])]
                out[-1].append(q[0])
            x, y = p[-1]
        elif what == "A":
            r = number(), number(), number(), number(), number()
            to = bx + number(), by + number()
            out[-1] += arc(x, y, r[0], r[3], r[4], *to)
            x, y = to
        else:
            raise ValueError(f"no {cmd} in a path here")
    return out


def round_line(points, width):
    """A line around a shape as polygons that overlap: one piece for each edge and one circle for each corner."""
    out, r = [], width / 2
    for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
        out.append([(x0 + r * math.cos(k * math.pi / 12), y0 + r * math.sin(k * math.pi / 12)) for k in range(24)])
        long = math.hypot(x1 - x0, y1 - y0)
        if long:
            nx, ny = (y0 - y1) / long * r, (x1 - x0) / long * r
            out.append([(x0 + nx, y0 + ny), (x1 + nx, y1 + ny), (x1 - nx, y1 - ny), (x0 - nx, y0 - ny)])
    return out


def inside(polys, y):
    """Where the line at Y runs inside: pairs of x, holes left out (even-odd)."""
    cuts = sorted(x0 + (y - y0) * (x1 - x0) / (y1 - y0) for p in polys for (x0, y0), (x1, y1) in zip(p, p[1:] + p[:1]) if (y0 <= y) != (y1 <= y))
    return list(zip(cuts[::2], cuts[1::2]))


def coverage(shapes, width, height, fine=16):
    """How much of each pixel the shapes cover together, 0 to 1. A shape is a list of polygons."""
    out = []
    for row in range(height):
        line = [0.] * width
        for k in range(fine):
            y, end = row + (k + .5) / fine, 0.
            for a, b in sorted(s for shape in shapes for s in inside(shape, y)):
                a, b = max(a, end), min(b, width)
                end = max(end, b)
                for x in range(int(a), math.ceil(b)) if b > a else ():
                    line[x] += (min(b, x + 1) - max(a, x)) / fine
        out.append(line)
    return out


def moved(polys, scale, dx=0., dy=0.):
    return [[((x + dx) * scale, (y + dy) * scale) for x, y in p] for p in polys]


def box(x, y, left, top, width, height, corner):
    """How much of the pixel a box with round corners covers."""
    dx, dy = abs(x + .5 - left - width / 2) - width / 2 + corner, abs(y + .5 - top - height / 2) - height / 2 + corner
    return min(1., max(0., .5 - (math.hypot(max(dx, 0), max(dy, 0)) + min(max(dx, dy), 0) - corner)))


def over(top, below):
    """One color with alpha over another."""
    a = top[3] + below[3] * (1 - top[3])
    return tuple(round((t * top[3] + b * below[3] * (1 - top[3])) / a) for t, b in zip(top[:3], below[:3])) + (a,) if a else (0, 0, 0, 0.)


# --- the pictures -------------------------------------------------------------------------------------------------------------------------------------------------

def shield():
    svg = start({"Text": "#" + DARK["text"]})
    left, top, size, _ = map(float, re.search(r'viewBox="([^"]+)"', svg)[1].split())
    filled, edge = re.findall(r' d="([^"]+)"', svg)
    line = float(re.search(r'stroke-width="([\d.]+)"', svg)[1])
    k = SHIELD / size
    cover = coverage([moved(polygons(filled), k, -left, -top)] + [moved([p], k, -left, -top) for p in round_line(polygons(edge)[0], line)], SHIELD, SHIELD)
    return lambda x, y: color("text", min(1., cover[y][x]))


def line(frame):
    """The line at one moment: the bright piece starts at the left, slowly at first, and as much of it as leaves at the right comes in at the left, so that the line is never empty."""
    turn = frame / FRAMES
    at = LINE * (turn - .6 * math.sin(2 * math.pi * turn) / (2 * math.pi))
    top = ROOM // 2 + BELOW

    def pixel(x, y):
        if not top <= y < top + THICK:
            return (0, 0, 0, 0.)
        edge = box(x, y, 0, top, LINE, THICK, THICK / 2)
        bright = max(box(x, y, left, top, RUN, THICK, THICK / 2) for left in (at, at - LINE))
        return over(color("text", bright * edge), color("text", REST * edge))
    return pixel


def sign(name, size=16):
    """One of the line icons (lines.json): how much of each point it covers."""
    drawing, = json.loads((Path(__file__).resolve().parent / "lines.json").read_text())["drawings"][name]
    return coverage([moved(polygons(drawing[2]), size / 24)], size, size)


def field():
    """The whole field; Plymouth gets it as two pictures that stand side by side, lock.png and entry.png."""
    high = 2 * (FIELD_BELOW + HIGH + UNDER)
    top, lock = high - HIGH - UNDER, sign("lock")

    def ground(x, y):
        if not top <= y < top + HIGH:
            return (0, 0, 0, 0.)
        whole, within = box(x, y, 0, top, FIELD, HIGH, CORNER), box(x, y, 2, top + 2, FIELD - 4, HIGH - 4, CORNER - 2)
        inner = over(color("text", .07), (0, 0, 0, 1.))
        return over((*inner[:3], within), color("focus", whole))

    def pixel(x, y):
        left, down = x - 12, y - top - (HIGH - 16) // 2
        return over(color("mute", min(1., lock[down][left])), ground(x, y)) if 0 <= left < 16 and 0 <= down < 16 else ground(x, y)
    return high, pixel


def dot():
    high = 2 * (FIELD_BELOW + HIGH + UNDER)
    return STEP, high, lambda x, y: color("text", box(x, y, (STEP - DOT) / 2, high - UNDER - HIGH / 2 - DOT / 2, DOT, DOT, DOT / 2))


def draw(out):
    out.mkdir(parents=True, exist_ok=True)
    png(out / "watermark.png", SHIELD, SHIELD, shield())
    for frame in range(FRAMES):
        png(out / f"throbber-{frame + 1:04}.png", LINE, ROOM, line(frame))
    high, whole = field()
    png(out / "lock.png", LOCK, high, whole)
    png(out / "entry.png", FIELD - LOCK, high, lambda x, y: whole(x + LOCK, y))
    png(out / "bullet.png", *dot())
    clear = lambda x, y: (0, 0, 0, 0.)
    png(out / "progress-1.png", 1, 2 * MESSAGE, clear)
    png(out / "keyboard.png", 1, 20, clear)             # the sign is in the picture with the layouts' names, and Plymouth shows no name when this one is missing


# --- by hand: the pictures with letters ---------------------------------------------------------------------------------------------------------------------------

def letters(font, header, out):
    from PIL import Image, ImageDraw, ImageFont
    names = [(m[1], int(m[2]), int(m[3])) for m in re.finditer(r'\{ "([^"]+)",\s*(\d+),\s*(\d+),', Path(header).read_text())]
    face = ImageFont.truetype(font, 40 / 3)

    def words(drawing, text, name, width, centered=True):
        """A sign of 16 and a word of 10 points beside it, 20 high."""
        im = Image.new("L", (width, 20), 0)
        long = 16 + 6 + face.getlength(text)
        left = max(0, round((width - long) / 2 - 5.5)) if centered else 0     # 5.5: half of what Plymouth leaves free for the sign that is not there
        im.paste(Image.frombytes("L", (16, 16), bytes(round(min(1., c) * 255) for row in sign(drawing) for c in row)), (left, 2))
        pen = ImageDraw.Draw(im)
        pen.text((left + 22, 15), text, 255, face, anchor="ls")
        flat = Image.new("RGBA", im.size, color(name)[:3] + (0,))
        flat.putalpha(im)
        return flat, long
    strip = Image.new("RGBA", (max(at + wide for _, at, wide in names), 20), color("mute")[:3] + (0,))
    for name, at, wide in names:
        cell, long = words("keyboard", name, "mute", wide)
        if long > wide:
            sys.exit(f"{name} does not fit into {wide}")
        strip.paste(cell, (at, 0))
    out.mkdir(parents=True, exist_ok=True)
    strip.save(out / "keymap-render.png", optimize=True)
    text = "Caps Lock is on"
    words("arrow-big-up", text, "warn", math.ceil(22 + face.getlength(text)) + 1, False)[0].save(out / "capslock.png", optimize=True)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--letters"] and len(sys.argv) == 5:
        letters(sys.argv[2], sys.argv[3], Path(sys.argv[4]))
    elif len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        draw(Path(sys.argv[1]))
    else:
        sys.exit(__doc__)
