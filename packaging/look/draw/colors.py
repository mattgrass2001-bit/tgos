#!/usr/bin/python3
"""Writes the color schemes TGOSLight and TGOSDark: python3 colors.py OUT_DIR   (OUT_DIR is .../usr/share/color-schemes)

One quiet gray scale, one blue, and green, amber and red only where they mean something. A window's title bar has the color of its content, so that both
read as one surface; lists at the side and pop-ups stand on the second gray. tests/test_look.py checks every text on every ground it stands on.
"""
import sys
from pathlib import Path

LIGHT = {
    "name": "TGOS light", "text": "15181d", "mute": "59616d", "view": "ffffff", "view2": "f7f8fa", "window": "f3f5f8", "window2": "e9ecf1", "button": "ffffff", "button2": "e3edfa",
    "tooltip": "ffffff", "tooltip2": "f3f5f8", "select": "2468c8", "select2": "d6e5fa", "focus": "2468c8", "link": "1f5fba", "visited": "7447b0", "active": "1f5fba",
    "good": "1b7440", "warn": "96560a", "bad": "c02a36", "good_sel": "d0f5dd", "warn_sel": "ffe8bf", "bad_sel": "ffe7e7", "link_sel": "ffffff",
}
DARK = {
    "name": "TGOS dark", "text": "f0f2f5", "mute": "a2a9b5", "view": "1a1c21", "view2": "1f2227", "window": "20232a", "window2": "2a2e37", "button": "2b2f38", "button2": "22395c",
    "tooltip": "262a32", "tooltip2": "20232a", "select": "2468c8", "select2": "22395c", "focus": "4a90e8", "link": "79b0f7", "visited": "c3a2f2", "active": "79b0f7",
    "good": "5cc792", "warn": "f0b35c", "bad": "ff8a8a", "good_sel": "d0f5dd", "warn_sel": "ffe8bf", "bad_sel": "ffe7e7", "link_sel": "ffffff",
}


def rgb(hex_):
    return ",".join(str(int(hex_[i:i + 2], 16)) for i in (0, 2, 4))


def group(name, c, ground, other, text="text", mute="mute", sel=""):
    pairs = [("BackgroundAlternate", c[other]), ("BackgroundNormal", c[ground]), ("DecorationFocus", c["focus"]), ("DecorationHover", c["focus"]),
             ("ForegroundActive", c["active"] if not sel else "ffffff"), ("ForegroundInactive", c[mute] if not sel else "e6eefb"), ("ForegroundLink", c["link" + sel]), ("ForegroundNegative", c["bad" + sel]),
             ("ForegroundNeutral", c["warn" + sel]), ("ForegroundNormal", c[text] if not sel else "ffffff"), ("ForegroundPositive", c["good" + sel]),
             ("ForegroundVisited", c["visited"] if not sel else "ffffff")]
    return f"[{name}]\n" + "".join(f"{k}={rgb(v)}\n" for k, v in pairs) + "\n"


def scheme(id_, c):
    return ("# Written by packaging/look/draw/colors.py\n[ColorEffects:Disabled]\nColor=56,56,56\nColorAmount=0\nColorEffect=0\nContrastAmount=0.55\nContrastEffect=1\nIntensityAmount=0\nIntensityEffect=0\n\n"
            "[ColorEffects:Inactive]\nChangeSelectionColor=false\nColor=112,111,110\nColorAmount=0\nColorEffect=0\nContrastAmount=0\nContrastEffect=0\nEnable=false\nIntensityAmount=0\nIntensityEffect=0\n\n"
            + group("Colors:Button", c, "button", "button2")
            # behind the login and lock screens, which are dark in both schemes
            + group("Colors:Complementary", DARK, "window", "window2")
            + group("Colors:Header", c, "view", "window")
            + group("Colors:Header][Inactive", c, "view", "window")
            + group("Colors:Selection", c, "select", "select2", sel="_sel")
            + group("Colors:Tooltip", c, "tooltip", "tooltip2")
            + group("Colors:View", c, "view", "view2")
            + group("Colors:Window", c, "window", "window2")
            + f"[General]\nColorScheme={id_}\nName={c['name']}\nshadeSortColumn=true\n\n[KDE]\ncontrast=3\n\n"
            f"[WM]\nactiveBackground={rgb(c['view'])}\nactiveBlend={rgb(c['text'])}\nactiveForeground={rgb(c['text'])}\n"
            f"inactiveBackground={rgb(c['view'])}\ninactiveBlend={rgb(c['mute'])}\ninactiveForeground={rgb(c['mute'])}\n")


def main(out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for id_, c in (("TGOSLight", LIGHT), ("TGOSDark", DARK)):
        (out / f"{id_}.colors").write_text(scheme(id_, c))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
