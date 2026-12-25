#!/usr/bin/python3
"""Draws the two pictures of the first sign-in, "Light" and "Dark": python3 welcome.py ROOT   (ROOT is packaging/look/files; only Python's own library)

Each is TGOS's wallpaper with a window and the bar on it, so that a choice looks like what comes. The shields and their colors are those of wallpapers.py, the window's those
of colors.py. A picture is lines and gradients without a filter: every program draws it alike, and it is sharp on every screen.
"""
import ast
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from colors import DARK, LIGHT  # noqa: E402

WIDE, HIGH, FULL = 390, 195, 1920                       # the picture in points; what the wallpaper's own numbers are given for
SHIELD = "M64 20L99 33V62C99 84.5 84.2 100.6 64 109C43.8 100.6 29 84.5 29 62V33Z"      # packaging/dashboard/org.tgos.Dashboard.svg
RINGS = 30                                              # so many lines make one soft edge


def wallpapers() -> dict:
    """The wallpapers' own table. Their program needs numpy to run, and this one does not."""
    tree = ast.parse((Path(__file__).parent / "wallpapers.py").read_text())
    wanted = [x for x in tree.body if getattr(x, "name", "") == "fold" or isinstance(x, ast.Assign) and getattr(x.targets[0], "id", "") == "PICTURES"]
    names: dict = {}
    exec(compile(ast.Module(wanted, []), "wallpapers.py", "exec"), names)
    return names["PICTURES"]


def rings(id_: str, strength: float, width: float, color: str, where: str) -> str:
    """Light or shadow along the edge that fades as exp(-distance / width): lines over each other, the widest first."""
    out, before = [], 0.0
    for i in range(RINGS, 0, -1):
        far = 3 * width * i / RINGS
        now = strength * math.exp(-far / width)
        out.append(f'<use href="#{id_}" stroke-width="{2 * far:.2f}" stroke-opacity="{(now - before) / (1 - before):.4f}"/>')
        before = now
    return f'<g {where} fill="none" stroke="{color}">{"".join(out)}</g>'


def shield(n: int, f: dict) -> str:
    cx, cy, scale, turn = f["g"]
    # the light comes from the left: it lies on the edge from the top to the tip, and ends at the line from the tip to the middle
    parts = [f'<clipPath id="in{n}"><path d="{SHIELD}"/></clipPath><path id="edge{n}" d="{SHIELD}"/>',
             f'<linearGradient id="deep{n}" gradientUnits="userSpaceOnUse" x1="29" y1="80" x2="{29 + f["depth"] / scale:.2f}" y2="{80 - .55 * f["depth"] / scale:.2f}">'
             + "".join(f'<stop offset="{x}" stop-color="{f["body"]}" stop-opacity="{f["alpha"] * math.exp(-x):.3f}"/>' for x in (0, .25, .5, .75, 1)) + "</linearGradient>",
             f'<linearGradient id="lit{n}" gradientUnits="userSpaceOnUse" x1="29" y1="0" x2="66" y2="0"><stop offset=".78" stop-color="#fff"/><stop offset="1" stop-color="#000"/></linearGradient>',
             f'<mask id="face{n}" maskUnits="userSpaceOnUse" x="-60" y="-60" width="250" height="250"><path d="M-60-60H190V190H-60z" fill="url(#lit{n})"/></mask>']
    out = f'<defs>{"".join(parts)}</defs>'
    if f["occl"]:
        out += f'<g mask="url(#face{n})">{rings(f"edge{n}", f["occl"], 160 / scale, "#000", "")}</g>'
    out += f'<use href="#edge{n}" fill="url(#deep{n})"/><g mask="url(#face{n})">'
    out += rings(f"edge{n}", f["k"], f["w"] / scale, f["rim"], f'clip-path="url(#in{n})"')
    out += f'<use href="#edge{n}" clip-path="url(#in{n})" fill="none" stroke="{f["rim"]}" stroke-opacity="{f["edge"]}" stroke-width="{9 / scale:.3f}"/></g>'
    return f'<g transform="translate({cx} {cy}) rotate({turn}) scale({scale}) translate(-64 -62)">{out}</g>'


def picture(ground: tuple, folds: list, c: dict, glass: float) -> str:
    c0, c1, angle = ground
    window, dark = (48, 34, 194, 98), c is DARK
    x, y, w, h = window
    shadow = "".join(f'<rect x="{x - r}" y="{y - r + 5}" width="{w + 2 * r}" height="{h + 2 * r}" rx="{6 + r}" fill="#000" fill-opacity="{(.036 if dark else .018) * (1 - r / 18):.4f}"/>' for r in range(17, 0, -1))
    line = f'stroke="#{c["text"]}" stroke-opacity=".1"'
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{2 * WIDE}" height="{2 * HIGH}" viewBox="0 0 {WIDE} {HIGH}">\n'
            f'<!-- Written by packaging/look/draw/welcome.py -->\n'
            f'<linearGradient id="ground" x1="0" y1="0" x2="{math.cos(angle):.3f}" y2="{math.sin(angle):.3f}"><stop stop-color="{c0}"/><stop offset="1" stop-color="{c1}"/></linearGradient>\n'
            f'<path d="M0 0H{WIDE}V{HIGH}H0z" fill="url(#ground)"/>\n<g transform="scale({WIDE / FULL:.6f})">' + "\n".join(shield(n, f) for n, f in enumerate(folds)) + "</g>\n"
            f'{shadow}\n<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#{c["view"]}"/><rect x="{x + .5}" y="{y + .5}" width="{w - 1}" height="{h - 1}" rx="5.500" fill="none" {line}/>\n'
            f'<rect x="16" y="163" width="{WIDE - 32}" height="20" rx="6" fill="#{c["view"]}" fill-opacity="{glass}"/><rect x="16.500" y="163.500" width="{WIDE - 33}" height="19" rx="5.500" fill="none" {line}/>\n'
            "</svg>\n")


def main(root: Path) -> None:
    out, pictures = root / "usr/share/tgos/welcome", wallpapers()
    out.mkdir(parents=True, exist_ok=True)
    (out / "light.svg").write_text(picture(*pictures["TGOS/images"], LIGHT, .72))
    (out / "dark.svg").write_text(picture(*pictures["TGOS/images_dark"], DARK, .72))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
