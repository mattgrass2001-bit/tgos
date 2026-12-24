#!/usr/bin/python3
"""Draws TGOS's wallpapers from the shield of its logo: python3 wallpapers.py OUT_DIR [name ...]   (needs numpy, scipy, Pillow and cjxl)

Three pictures, each in light and dark, 3840x2160 and upright 1440x2960. Each is a few large copies of the logo's shield, one inside the other, lit along the
edge that faces the light. The finished files are in ../files/usr/share/wallpapers; run this only to change them.
"""
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter

SIZES = (3840, 2160, 2), (1440, 2960, 4 / 3)          # with the points of the file for each point below, where everything is given for 1920x1080
W, H, K = SIZES[0]


def bez(p0, p1, p2, p3, n=160):
    t = np.linspace(0, 1, n)[:, None]
    p0, p1, p2, p3 = map(np.array, (p0, p1, p2, p3))
    return (1 - t) ** 3 * p0 + 3 * (1 - t) ** 2 * t * p1 + 3 * (1 - t) * t * t * p2 + t ** 3 * p3


# the shield of packaging/dashboard/org.tgos.Dashboard.svg, on its grid of 128
SHIELD = np.vstack([[[64, 20], [99, 33], [99, 62]], bez((99, 62), (99, 84.5), (84.2, 100.6), (64, 109)),
                    bez((64, 109), (43.8, 100.6), (29, 84.5), (29, 62)), [[29, 33]]])


def rgb(h):
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)]) / 255.


def field(cx, cy, scale, rot):
    """The distance to the shield's edge (inside is positive) and the direction that points inward."""
    a = np.deg2rad(rot)
    q = (SHIELD - np.array([64, 62])) * scale * K
    q = q @ np.array([[np.cos(a), np.sin(a)], [-np.sin(a), np.cos(a)]]) + np.array([cx, cy]) * K
    pad = round(300 * K)
    im = Image.new("L", (W + 2 * pad, H + 2 * pad), 0)
    ImageDraw.Draw(im).polygon([tuple(x + pad) for x in q], fill=255)
    m = np.array(im) > 127
    sd = np.where(m, distance_transform_edt(m) - .5, .5 - distance_transform_edt(~m)).astype("float32")
    sd = gaussian_filter(sd, max(6, scale * 0.5) * K)
    gy, gx = np.gradient(gaussian_filter(sd, 3 * K))
    n = np.hypot(gx, gy) + 1e-6
    c = slice(pad, -pad)
    return sd[c, c] / K, (gx / n)[c, c], (gy / n)[c, c]


def render(bg, folds, grain=.004):
    yy, xx = np.mgrid[0:H, 0:W]
    c0, c1, ang = bg
    t = np.clip((xx / W) * np.cos(ang) + (yy / H) * np.sin(ang), 0, 1)[..., None]
    img = rgb(c0) * (1 - t) + rgb(c1) * t
    for f in folds:
        sd, nx, ny = field(*f["g"])
        lx, ly = np.array(f["light"]) / np.hypot(*f["light"])
        face = np.clip(-(nx * lx + ny * ly), 0, 1) ** 1.6
        inside = np.clip(sd * K + .5, 0, 1)
        d = np.clip(sd, 0, None)
        body = (inside * f["alpha"] * np.exp(-d / f["depth"]))[..., None]
        img = img * (1 - body) + rgb(f["body"]) * body
        s = np.clip((np.exp(-d / f["w"]) * f["k"] + np.exp(-d / 1.6) * f["edge"]) * inside * face, 0, 1)[..., None]
        img = img * (1 - s) + rgb(f["rim"]) * s
        if f.get("occl"):               # what lies outside gets a little darker next to the edge, wide and soft
            o = np.exp(-np.clip(-sd, 0, None) / 160) * (1 - inside) * f["occl"] * (0.35 + 0.65 * face)
            img = img * (1 - o[..., None])
    img = img + np.random.default_rng(3).normal(0, grain, (H, W, 1))       # a little grain, so that no bands show
    return Image.fromarray((np.clip(img, 0, 1) * 255 + .5).astype("uint8"))


def fold(g, light, body, alpha, depth, rim, w, k, edge, occl=0):
    return dict(g=g, light=light, body=body, alpha=alpha, depth=depth, rim=rim, w=w, k=k, edge=edge, occl=occl)


PICTURES = {
    "TGOS/images_dark": (("#05070b", "#0b1322", .9), [
        fold((1560, -150, 27, 8), (-1, .55), "#0c1a33", .75, 900, "#2b62ad", 210, .42, .45),
        fold((1640, -120, 19, 8), (-1, .65), "#10264a", .8, 700, "#4a8de8", 170, .55, .6, .35),
        fold((1720, -90, 11.5, 8), (-1, .75), "#15376b", .85, 500, "#9cc4ff", 120, .55, .7, .35)]),
    "TGOS/images": (("#f3f5f8", "#dfe5ee", .9), [
        fold((1560, -150, 27, 8), (-1, .55), "#d3deed", .9, 700, "#ffffff", 150, .85, .6, .07),
        fold((1640, -120, 19, 8), (-1, .65), "#a9c5ea", .9, 620, "#f2f7ff", 130, .85, .6, .10),
        fold((1720, -90, 11.5, 8), (-1, .75), "#5a94e2", .95, 600, "#cfe2ff", 100, .8, .6, .13)]),
    "TGOS-Graphite/images_dark": (("#08090b", "#101216", 1.0), [
        fold((330, -160, 27, -10), (1, .7), "#14171c", .8, 900, "#4c5562", 200, .40, .4),
        fold((260, -130, 19, -10), (1, .7), "#1b1f26", .85, 700, "#7e8a9b", 150, .45, .5, .35),
        fold((190, -100, 11.5, -10), (1, .7), "#242a33", .9, 500, "#cfd8e4", 100, .45, .6, .35)]),
    "TGOS-Graphite/images": (("#f6f7f8", "#e6e8ec", 1.0), [
        fold((330, -160, 27, -10), (1, .7), "#dde1e6", .95, 800, "#ffffff", 150, .9, .6, .06),
        fold((260, -130, 19, -10), (1, .7), "#c6ccd5", .95, 700, "#ffffff", 120, .85, .6, .09),
        fold((190, -100, 11.5, -10), (1, .7), "#a4adba", .95, 600, "#f4f7fb", 100, .8, .6, .12)]),
    "TGOS-Shield/images_dark": (("#04070d", "#0a1526", 1.57), [
        fold((960, -40, 22, 0), (-.35, 1), "#0b1a30", .8, 900, "#28599b", 200, .45, .45),
        fold((960, -120, 16, 0), (-.35, 1), "#0f2748", .85, 700, "#4687dd", 160, .5, .55, .35),
        fold((960, -170, 10.5, 0), (-.35, 1), "#153a6b", .9, 500, "#a5caff", 120, .5, .65, .35)]),
    "TGOS-Shield/images": (("#dfe6ef", "#f5f7fa", 1.57), [
        fold((960, -40, 22, 0), (-.35, 1), "#cddbec", .95, 700, "#ffffff", 140, .85, .6, .06),
        fold((960, -120, 16, 0), (-.35, 1), "#a3c1e8", .95, 650, "#f4f8ff", 120, .85, .6, .09),
        fold((960, -170, 10.5, 0), (-.35, 1), "#5c95e0", .95, 600, "#d4e5ff", 100, .8, .6, .12)]),
}


def upright(folds):
    """The same shield in the middle and larger: of a wide picture an upright screen shows only a third, which has arcs and no shield."""
    middle = folds[-1]["g"][0]
    return [{**f, "g": (540 + (f["g"][0] - middle) * .6, f["g"][1], f["g"][2] * 1.35, f["g"][3])} for f in folds]


def main(out: Path, names: list[str]) -> None:
    for name in names or PICTURES:
        for size in SIZES:
            draw(out, name, size)


def draw(out: Path, name: str, size) -> None:
    global W, H, K
    W, H, K = size
    pack, folder = name.split("/")
    target = out / pack / "contents" / folder / f"{W}x{H}.jxl"
    target.parent.mkdir(parents=True, exist_ok=True)
    ground, folds = PICTURES[name]
    im = render(ground, folds if W > H else upright(folds))
    png = target.with_suffix(".png")
    im.save(png)
    subprocess.run(["cjxl", "--quiet", "-d", "0.6", "-e", "7", png, target], check=True)
    png.unlink()
    if folder == "images_dark" and W > H:     # the small picture in Settings
        im.resize((960, 540), Image.LANCZOS).save(out / pack / "contents" / "screenshot.jpg", quality=90)
    print(target, target.stat().st_size)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2:])
