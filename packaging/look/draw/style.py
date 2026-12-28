#!/usr/bin/python3
"""Writes the desktop's glass (the Plasma style "tgos") as SVG frames: python3 style.py OUT_DIR   (only Python's own library)

A Plasma style draws each surface as nine pieces: four corners that keep their size and five pieces that stretch. The shapes here are plain
rounded rectangles with one hairline and one soft shadow. Colors are classes of the color scheme, so light and dark need one style only. What is
not written here comes from KDE's own style (default). The finished files are in ../files/usr/share/plasma/desktoptheme/tgos.
"""
import gzip
import sys
from pathlib import Path

CSS = ".ColorScheme-Text{color:#232629}.ColorScheme-Background{color:#eff0f1}.ColorScheme-Highlight{color:#3b82e0}.ColorScheme-NeutralText{color:#f67400}" \
      ".ColorScheme-ViewText{color:#232629}.ColorScheme-ViewBackground{color:#fff}.ColorScheme-ButtonText{color:#232629}.ColorScheme-ButtonBackground{color:#fcfcfc}.ColorScheme-ButtonFocus{color:#3b82e0}"


class Sheet:
    """One SVG file. Each piece gets a place of its own on it: Plasma finds pieces by id and reads their size."""

    def __init__(self):
        self.items, self.defs, self.x, self.y, self.row = [], [], 0, 0, 0

    def piece(self, id_, w, h, body):
        """body is drawn in a box w by h. The invisible box makes the piece exactly that large, whatever is drawn in it."""
        if self.x + w > 900:
            self.x, self.y, self.row = 0, self.y + self.row + 4, 0
        self.items.append(f'<g id="{id_}" transform="translate({self.x} {self.y})"><rect width="{w:g}" height="{h:g}" fill="none"/>{body}</g>')
        self.x += w + 4
        self.row = max(self.row, h)

    def hint(self, id_, w=1, h=1):
        self.piece(id_, w, h, f'<rect id="{id_}-box" width="{w:g}" height="{h:g}" fill="#f0f" opacity="0"/>')
        self.items[-1] = self.items[-1].replace(f'<g id="{id_}"', "<g").replace(f'id="{id_}-box"', f'id="{id_}"').replace(' opacity="0"', "")

    def write(self, path: Path, least=0):
        path.parent.mkdir(parents=True, exist_ok=True)
        height = max(self.y + self.row, least)
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="904" height="{height}" viewBox="0 0 904 {height}"><defs>'
               f'<style type="text/css" id="current-color-scheme">{CSS}</style>{"".join(self.defs)}</defs>{"".join(self.items)}</svg>\n')
        path.write_bytes(gzip.compress(svg.encode(), 9, mtime=0))


def cls(name, opacity=1.0):
    return f'class="ColorScheme-{name}" style="fill:currentColor;fill-opacity:{opacity:g}"'


def frame(s: Sheet, prefix, r, fill, line=None, side=8, cap=None, thick=1):
    """A rounded rectangle in nine pieces. r is the radius, `cap` the width of the corner pieces (at least r), `line` the fill of a hairline just inside the edge.
    Everything is filled and nothing stroked: a stroke makes a piece larger than it looks, and Plasma then leaves gaps at the joints. The edge pieces are
    stretched, because laid side by side glass shows a seam at each joint."""
    p, c = prefix + "-" if prefix else "", cap or r
    corner = f'M0 {r}A{r} {r} 0 0 1 {r} 0H{c}V{r}H0Z'
    edge = f'M0 {r}A{r} {r} 0 0 1 {r} 0H{c}V{thick}H{r}A{r - thick} {r - thick} 0 0 0 {thick} {r}Z'
    for name, t in (("topleft", ""), ("topright", f"matrix(-1 0 0 1 {c} 0)"), ("bottomleft", f"matrix(1 0 0 -1 0 {r})"), ("bottomright", f"matrix(-1 0 0 -1 {c} {r})")):
        s.piece(p + name, c, r, f'<g transform="{t or "translate(0)"}"><path d="{corner}" {fill}/>' + (f'<path d="{edge}" {line}/>' if line else "") + "</g>")
    flat = {"top": (side, r, (0, 0, side, thick)), "bottom": (side, r, (0, r - thick, side, thick)), "left": (c, side, (0, 0, thick, side)), "right": (c, side, (c - thick, 0, thick, side))}
    for name, (w, h, (x, y, dw, dh)) in flat.items():
        s.piece(p + name, w, h, f'<rect width="{w}" height="{h}" {fill}/>' + (f'<rect x="{x}" y="{y}" width="{dw}" height="{dh}" {line}/>' if line else ""))
    s.piece(p + "center", side, side, f'<rect width="{side}" height="{side}" {fill}/>')
    s.hint(p + "hint-stretch-borders")


def field(s: Sheet, prefix, r, ix, iy, fill, side=8):
    """A rounded field that keeps ix and iy distance to the edges of its place."""
    p, w, h = prefix + "-", r + ix, r + iy
    quarter = f'<path d="M{ix} {h}A{r} {r} 0 0 1 {w} {iy}V{h}Z" {fill}/>'
    for name, t in (("topleft", "translate(0)"), ("topright", f"matrix(-1 0 0 1 {w} 0)"), ("bottomleft", f"matrix(1 0 0 -1 0 {h})"), ("bottomright", f"matrix(-1 0 0 -1 {w} {h})")):
        s.piece(p + name, w, h, f'<g transform="{t}">{quarter}</g>')
    for name, pw, ph, x, y, dw, dh in (("top", side, h, 0, iy, side, r), ("bottom", side, h, 0, 0, side, r), ("left", w, side, ix, 0, r, side), ("right", w, side, 0, 0, r, side), ("center", side, side, 0, 0, side, side)):
        s.piece(p + name, pw, ph, f'<rect x="{x}" y="{y}" width="{dw}" height="{dh}" {fill}/>')
    s.hint(p + "hint-stretch-borders")


def margins(s: Sheet, prefix, m, kind="margin"):
    p = prefix + "-" if prefix else ""
    m = (m,) * 4 if isinstance(m, (int, float)) else m           # top, right, bottom, left
    for name, v in zip(("top", "right", "bottom", "left"), m):
        s.hint(f"{p}hint-{name}-{kind}", *((v, 2) if name in ("left", "right") else (2, v)))


def shadow(s: Sheet, r, pad, strength):
    """A soft shadow around the frame, without any color below the frame itself: glass would show it."""
    t = pad + r
    # the curve of a blurred edge: it starts with half of its strength and ends without a step
    stops = [(i / 12, strength * (1 - i / 12) ** 2.4) for i in range(13)]
    ring = "".join(f'<stop offset="{(r + pad * o) / t:.4f}" stop-color="#000" stop-opacity="{a:.4f}"/>' for o, a in stops)
    line = "".join(f'<stop offset="{o:.4f}" stop-color="#000" stop-opacity="{a:.4f}"/>' for o, a in stops)
    s.defs.append(f'<radialGradient id="ring" gradientUnits="userSpaceOnUse" cx="0" cy="0" r="{t}"><stop offset="{r / t:.4f}" stop-color="#000" stop-opacity="0"/>{ring}</radialGradient>'
                  f'<linearGradient id="fall" gradientUnits="userSpaceOnUse" x1="0" y1="0" x2="0" y2="{pad}">{line}</linearGradient>')
    quarter = f'M0 {t}A{t} {t} 0 0 0 {t} 0H{r}A{r} {r} 0 0 1 0 {r}Z'
    for name, m in (("bottomright", "translate(0)"), ("bottomleft", f"matrix(-1 0 0 1 {t} 0)"), ("topright", f"matrix(1 0 0 -1 0 {t})"), ("topleft", f"matrix(-1 0 0 -1 {t} {t})")):
        s.piece("shadow-" + name, t, t, f'<g transform="{m}"><path d="{quarter}" fill="url(#ring)"/></g>')
    for name, w, h, m in (("bottom", 32, t, f"translate(0 {r})"), ("top", 32, t, f"matrix(1 0 0 -1 0 {pad})"), ("right", t, 32, f"matrix(0 1 1 0 {r} 0)"), ("left", t, 32, f"matrix(0 1 -1 0 {pad} 0)")):
        s.piece("shadow-" + name, w, h, f'<g transform="{m}"><rect width="32" height="{pad}" fill="url(#fall)"/></g>')
    s.piece("shadow-center", 32, 32, "")
    for kind in ("margin", "inset"):
        for name in ("top", "bottom", "left", "right"):
            s.hint(f"shadow-hint-{name}-{kind}", *((pad, 2) if name in ("left", "right") else (2, pad)))


# "mask" is where KWin blurs. It knows only whole points, so with the frame's own radius its steps would stand out of the corner: a little rounder hides them
MASK = 'fill="#000"'

# how much of a surface is there: glass only where KWin blurs what is behind it. Without blur, words behind a menu would stand between its own
GLASS = {"translucent/": .72, "": 1, "solid/": 1, "opaque/": 1}


# A pop-up can change from one of these pictures to another, a tooltip to a pop-up too, and keeps the size of the first page for the pieces of the second (KDE bug 530200).
# So they are all drawn on pages of one size
PAGE = 64


def panel(out: Path):
    for folder, alpha in GLASS.items():
        if folder == "opaque/":
            continue
        s = Sheet()
        frame(s, "", 16, cls("Background", alpha), cls("Text", .10))
        frame(s, "mask", 19, MASK)
        shadow(s, 16, 24, .15)
        margins(s, "", 4)
        margins(s, "", 0.00000001, "inset")
        margins(s, "thick", 6)
        s.piece("thick-center", 8, 8, f'<rect width="8" height="8" {cls("Background", alpha)}/>')
        s.write(out / folder / "widgets/panel-background.svgz")


def popup(out: Path):
    for folder, alpha in GLASS.items():
        s = Sheet()
        frame(s, "", 16, cls("Background", min(1, alpha + .14) if alpha < .9 else alpha), cls("Text", .10))
        frame(s, "mask", 19, MASK)
        shadow(s, 16, 36, .18)
        margins(s, "", 8)
        margins(s, "", 0.00000001, "inset")
        s.write(out / folder / "dialogs/background.svgz", PAGE)
        if folder == "":
            # The same behind a widget on the desktop and a small window inside a pop-up. KDE's own file must not come in its place: a pop-up is made with this
            # picture and then takes the one above, and the start menu kept the size of the first (148 by 148) for the pieces of the second
            s.write(out / "widgets/background.svgz", PAGE)
        s = Sheet()
        frame(s, "", 8, cls("Background", min(1, alpha + .18) if alpha < .9 else alpha), cls("Text", .10))
        frame(s, "mask", 10, MASK)
        shadow(s, 8, 16, .15)
        margins(s, "", 4)
        margins(s, "", 0.00000001, "inset")
        s.write(out / folder / "widgets/tooltip.svgz", PAGE)


def tasks(out: Path):
    """The buttons of the bar: 44 high and rounded by 12 like every other button there, 4 from the edge of the bar. A running program has a dot between its icon and the edge of
    the screen; the active one also has a light field, and several windows of one program have a dot on each side of it."""
    s = Sheet()
    r, gap, beside, dot, under = 12, 4, 2, 4, 5         # under: from the dot to the edge of the bar
    side = 60 - 2 * (r + beside)                        # 60 is the width of a button in the bar: the dot is round there, and gets narrower with the button

    def button(at, prefix, back, mark):
        upright = at in ("west-", "east-")
        field(s, prefix, r, *((gap, beside) if upright else (beside, gap)), back or 'fill="none"', side)
        if mark:
            middle, near, far = (side - dot) / 2, under, r + gap - under - dot
            edge, x, y = {"": ("bottom", middle, far), "north-": ("top", middle, near), "west-": ("left", near, middle), "east-": ("right", far, middle)}[at]
            for i, item in enumerate(s.items):
                if item.startswith(f'<g id="{prefix}-{edge}"'):
                    s.items[i] = item[:-4] + f'<rect x="{x:g}" y="{y:g}" width="{dot}" height="{dot}" rx="{dot / 2:g}" {mark}/></g>'
        margins(s, prefix, 4)

    gray = cls("Text", .62)
    hover, dim = cls("Text", .075), cls("Text", .34)
    states = {"normal": (None, gray), "minimized": (None, dim), "focus": (cls("Text", .10), cls("Highlight")), "attention": (cls("NeutralText", .22), cls("NeutralText")),
              "normal-hover": (hover, gray), "minimized-hover": (hover, dim), "focus-hover": (cls("Text", .15), cls("Highlight")), "attention-hover": (cls("NeutralText", .30), cls("NeutralText")),
              "hover": (hover, None), "launcher-hover": (hover, None), "progress": (cls("Highlight", .30), None)}
    for at in ("", "north-", "west-", "east-"):
        for name, (back, mark) in states.items():
            button(at, at + name, back, mark)
            if name != "progress":
                button(at, "mark-" + at + name, None, mark)     # for the bar of TGOS, which draws the ground itself (taskbar.py)
    apart, deep = 14, dot + under
    for at in ("bottom", "top", "left", "right"):
        w, h = (apart + dot, deep) if at in ("bottom", "top") else (deep, apart + dot)
        off = 0 if at in ("bottom", "right") else under
        s.piece("group-expander-" + at, w, h, "".join(f'<rect x="{x}" y="{y}" width="{dot}" height="{dot}" rx="{dot / 2:g}" {gray}/>' for x, y in (((0, off), (apart, off)) if w > h else ((off, 0), (off, apart)))))
    s.write(out / "widgets/tasks.svgz")


def rows(out: Path):
    """The marked row or tile in menus and lists. Its line is what somebody sees who goes through a list with the keyboard."""
    s = Sheet()
    for prefix, back in (("normal", None), ("hover", cls("Text", .08)), ("selected", cls("Text", .11)), ("selected+hover", cls("Text", .15))):
        frame(s, prefix, 8, back or 'fill="none"', back and cls("Highlight"))
        margins(s, prefix, 4)
    s.write(out / "widgets/viewitem.svgz")
    s = Sheet()
    for prefix, back in (("normal", None), ("hover", cls("Text", .08)), ("pressed", cls("Text", .13)), ("section", None)):
        frame(s, prefix, 8, back or 'fill="none"')
        margins(s, prefix, 4)
    s.piece("separator", 8, 1, f'<rect width="8" height="1" {cls("Text", .12)}/>')
    s.write(out / "widgets/listitem.svgz")
    # the place in the bar whose window is open, and the chosen tab
    s = Sheet()
    for side, r, ix, iy in (("north", 8, 0, 1), ("south", 12, 0, 4), ("west", 12, 4, 0), ("east", 12, 4, 0)):
        field(s, side + "-active-tab", r, ix, iy, cls("Text", .12))
        margins(s, side + "-active-tab", 4)
    s.write(out / "widgets/tabbar.svgz")


def controls(out: Path):
    """Buttons and text fields. Each state looks different from the one before, so that a press is always seen."""
    s = Sheet()
    accent, line = cls("Highlight", 1), cls("Text", .16)
    frame(s, "normal", 8, cls("ButtonBackground"), line)
    frame(s, "hover", 8, cls("ButtonText", .07), cls("ButtonText", .18))
    frame(s, "pressed", 8, cls("ButtonText", .18), cls("ButtonText", .22))
    frame(s, "focus", 8, 'fill="none"', accent)
    for prefix, back in (("toolbutton-hover", .09), ("toolbutton-pressed", .18)):
        frame(s, prefix, 8, cls("Text", back))
    frame(s, "toolbutton-focus", 8, 'fill="none"', accent)
    frame(s, "mask-normal", 8, 'fill="#000"')
    for prefix in ("normal", "hover", "pressed", "focus", "toolbutton-hover", "toolbutton-pressed", "toolbutton-focus"):
        margins(s, prefix, (6, 8, 6, 8))
    s.hint("normal-hint-compose-over-border")
    s.hint("pressed-hint-compose-over-border")
    s.write(out / "widgets/button.svgz")
    s = Sheet()
    frame(s, "base", 8, cls("ViewBackground"), cls("Text", .18))
    frame(s, "hover", 8, 'fill="none"', cls("Text", .34))
    frame(s, "focus", 8, 'fill="none"', accent)
    frame(s, "focusframe", 8, 'fill="none"', accent)
    for prefix in ("base", "hover", "focus", "focusframe"):
        margins(s, prefix, (6, 8, 6, 8))
    s.hint("hint-focus-over-base")
    s.write(out / "widgets/lineedit.svgz")


def main(out: Path):
    panel(out)
    popup(out)
    tasks(out)
    rows(out)
    controls(out)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
