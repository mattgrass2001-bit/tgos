#!/usr/bin/python3
"""Draws the wide picture on the front page of the Store, for light and for dark: python3 store.py OUT_DIR   (only Python's own library)

The shield of the wallpaper, seen from close by: three large copies, one inside the other, lit along the edge that faces the light, and in front of them the
bag of the Store's tile, as glass. The front page shows the picture 220 points high and as wide as the window; a narrow window cuts off left and right, so the
bag stands in the middle. The finished files are in ../files/usr/share/tgos/store.
"""
import sys
from pathlib import Path

W, H = 1500, 220                      # points on the page. The files are twice as large, for screens with small dots
ALL = f'width="{W}" height="{H}"'
WHOLE = f'maskUnits="userSpaceOnUse" x="0" y="0" {ALL}'
SHIELD = "M0-42L35-29V0C35 22.500 20.200 38.600 0 47C-20.200 38.600-35 22.500-35 0V-29Z"        # of packaging/dashboard/org.tgos.Dashboard.svg, around 0
# a bag like the one on the tile "store" in icons.py, taller: its body, its handle and the line on it
BAG = "M-8.800-7H8.800C10-7 10.900-6.100 11-4.900L12.100 10.500C12.200 12.200 11 13.500 9.300 13.500H-9.300C-11 13.500-12.200 12.200-12.100 10.500L-11-4.900C-10.900-6.100-10-7-8.800-7Z"
HANDLE, LINE = "M-5-7V-8.500A5 5 0 0 1 5-8.500V-7", "M-5-1.900A5 5 0 0 0 5-1.900"

# the ground from left to right, and the color of every shadow;
# for each shield: its place, its size, its color, the color of its lit edge, how bright that is, how dark it makes what lies around it;
# the bag: its color above and below with how much of it, its edge, its shadow, the line on it
PICTURES = {
    "front-light.svg": ("#f3f5f8", "#dfe5ee", "#1b3a68", (
        (1130, -190, 21, "#d3deed", "#ffffff", .85, .07), (1200, -170, 15, "#a9c5ea", "#f4f8ff", .75, .10), (1270, -150, 9.4, "#5a94e2", "#d3e4ff", .7, .14)),
        ("#ffffff", .96, "#f1f6fd", .72, "#ffffff", .22, "#2f6fc4")),
    "front-dark.svg": ("#070a10", "#0c1424", "#000000", (
        (1130, -190, 21, "#0d1c37", "#3a72bd", .38, .30), (1200, -170, 15, "#122c57", "#5a97ec", .42, .42), (1270, -150, 9.4, "#1b4587", "#a6caff", .45, .50)),
        ("#8fbcfb", .62, "#4d86d8", .30, "#dbeaff", .5, "#f2f7ff")),
}


def number(x):
    return f"{x:.3f}".rstrip("0").rstrip(".")


def fade(name, where, *stops):
    return f'<linearGradient id="{name}" {where}>' + "".join(f'<stop offset="{number(at)}" stop-color="{color}" stop-opacity="{number(much)}"/>' for at, color, much in stops) + "</linearGradient>"


def soft(name, place, color, size, reach, much):
    """Light or shade that gets less with the distance from an edge. A blur would end at the border of the picture, so it is a mask of many strokes, each a little brighter."""
    steps = 40
    greys = (round(255 * much * (n / steps) ** 2) for n in range(1, steps + 1))
    strokes = "".join(f'<path {place} stroke="#{grey:02x}{grey:02x}{grey:02x}" stroke-width="{number(2 * reach * (1 - (n - 1) / steps) / size)}"/>' for n, grey in enumerate(greys, 1))
    return f'<mask id="{name}" {WHOLE} color-interpolation="sRGB"><g fill="none">{strokes}</g></mask><rect {ALL} fill="{color}" mask="url(#{name})"/>'


def shield(n, x, y, size, color, rim, bright, dark, shadow):
    place = f'd="{SHIELD}" transform="translate({x} {y}) rotate(12) scale({size})"'
    left = x - 35 * size                # the light comes from the left: full on that edge, gone behind the middle
    return (f'<clipPath id="c{n}"><path {place}/></clipPath>' + fade(f"b{n}", 'x1="0" y1="1" x2=".75" y2="0"', (0, color, .95), (1, color, .5))
            + fade(f"l{n}", f'gradientUnits="userSpaceOnUse" x1="{number(left)}" y1="0" x2="{number(x + 4 * size)}" y2="0"', (0, "#fff", 1), (.6, "#fff", .75), (1, "#fff", 0))
            + f'<mask id="m{n}" {WHOLE}><rect {ALL} fill="url(#l{n})"/></mask>{soft(f"s{n}", place, shadow, size, 110, dark)}<path {place} fill="url(#b{n})"/>'
            f'<g clip-path="url(#c{n})" mask="url(#m{n})">{soft(f"r{n}", place, rim, size, 170, bright)}<path {place} fill="none" stroke="{rim}" stroke-width="{number(2.5 / size)}"/></g>')


def bag(above, much, below, less, edge, dark, line, shadow):
    place = f'transform="translate({W // 2} 110) scale(6)"'
    return (fade("bag", 'x1="0" y1="0" x2="0" y2="1"', (0, above, much), (1, below, less)) + fade("edge", 'x1="0" y1="1" x2="1" y2="0"', (0, edge, 1), (1, edge, .3))
            + f'<g {place}><path d="{BAG}" transform="translate(0 2)" fill="{shadow}" fill-opacity="{dark}" filter="url(#n)"/>'
            f'<path d="{HANDLE}" fill="none" stroke="{above}" stroke-opacity="{much}" stroke-width="1.700"/><path d="{BAG}" fill="url(#bag)"/><path d="{BAG}" fill="none" stroke="url(#edge)" stroke-width=".25"/>'
            f'<path d="{LINE}" fill="none" stroke="{line}" stroke-width="1.700" stroke-linecap="round"/></g>')


def picture(left, right, shadow, shields, parts):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{W * 2}" height="{H * 2}" viewBox="0 0 {W} {H}">'
            '<filter id="n" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="2"/></filter>'
            f'{fade("g", "", (0, left, 1), (1, right, 1))}<rect {ALL} fill="url(#g)"/>{"".join(shield(n, *s, shadow) for n, s in enumerate(shields))}{bag(*parts, shadow)}</svg>\n')


def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for name, parts in PICTURES.items():
        (out / name).write_text(picture(*parts))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
