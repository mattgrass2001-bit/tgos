#!/usr/bin/python3
"""Writes the color schemes TGOSLight and TGOSDark, and the same colors for programs made with GTK 4: python3 colors.py ROOT   (ROOT is packaging/look/files)

One quiet gray scale, one blue, and green, amber and red only where they mean something. A window's title bar has the color of its content, so that both
read as one surface, and goes gray with the window while another one has the keyboard; lists at the side and pop-ups stand on the second gray. tests/test_look.py checks every text on every ground it stands on.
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
            "[ColorEffects:Inactive]\nChangeSelectionColor=true\nColor=112,111,110\nColorAmount=0\nColorEffect=0\nContrastAmount=0\nContrastEffect=0\nEnable=false\nIntensityAmount=0\nIntensityEffect=0\n\n"
            + group("Colors:Button", c, "button", "button2")
            # behind the login and lock screens, which are dark in both schemes
            + group("Colors:Complementary", DARK, "window", "window2")
            + group("Colors:Header", c, "view", "window")
            # without the keyboard: Plasma writes the window's colors here at every change between light and dark, whatever stands in this file (colorsapplicator.cpp,
            # KDE bug 516396). With others a new account would look different from the same one after its first change
            + group("Colors:Header][Inactive", c, "window", "window2")
            + group("Colors:Selection", c, "select", "select2", sel="_sel")
            + group("Colors:Tooltip", c, "tooltip", "tooltip2")
            + group("Colors:View", c, "view", "view2")
            + group("Colors:Window", c, "window", "window2")
            + f"[General]\nColorScheme={id_}\nName={c['name']}\nshadeSortColumn=true\n\n[KDE]\ncontrast=3\n\n"
            f"[WM]\nactiveBackground={rgb(c['view'])}\nactiveBlend={rgb(c['text'])}\nactiveForeground={rgb(c['text'])}\n"
            f"inactiveBackground={rgb(c['window'])}\ninactiveBlend={rgb(c['mute'])}\ninactiveForeground={rgb(c['mute'])}\n")


def gtk(c, side, card, popup):
    """libadwaita's names for the same grounds and texts."""
    grounds = {"window": "window", "view": "view", "headerbar": "window", "sidebar": side, "secondary_sidebar": "window", "card": card, "dialog": popup, "popover": popup, "thumbnail": card}
    colors = [f"@define-color {name}_{part}_color #{c[key]};" for name, ground in grounds.items() for part, key in (("bg", ground), ("fg", "text"))]
    colors += [f"@define-color {name}_backdrop_color #{c[grounds[name]]};" for name in ("headerbar", "sidebar", "secondary_sidebar")]
    words = {"success": "good", "warning": "warn", "error": "bad", "destructive": "bad", "accent": "link"}
    return "\n".join("  " + x for x in colors + [":root { " + " ".join(f"--{name}-color: #{c[key]};" for name, key in words.items()) + " }"])


GTK = """/* TGOS's look for programs made with GTK 4 (the store, the security dashboard). TGOS writes this file again when its look changes: put rules of your own into gtk.css,
   below the lines that are there. Written by packaging/look/draw/colors.py */
@define-color theme_selected_bg_color_breeze #%(select)s;
/* the accent color that is chosen in the settings, which KDE writes there */
@import 'colors.css';
@define-color accent_bg_color @theme_selected_bg_color_breeze;

/* Both sets stand in a query: a program with an older GTK, which knows no such query, keeps its own colors for light and for dark */
@media (prefers-color-scheme: light) {
%(light)s
}
@media (prefers-color-scheme: dark) {
%(dark)s
}

:root { --window-radius: %(corner)dpx; }
window.csd { border-radius: %(corner)dpx; }
window.csd.maximized, window.csd.fullscreen, window.csd.tiled, window.csd.tiled-top, window.csd.tiled-left, window.csd.tiled-right, window.csd.tiled-bottom { border-radius: 0; }

/* the three buttons of a window are plain signs until the pointer is on them, like those of every other window */
windowcontrols > button > image { background: none; box-shadow: none; }
windowcontrols > button:hover > image { background: alpha(currentColor, 0.12); }
windowcontrols > button:active > image { background: alpha(currentColor, 0.24); }
windowcontrols > button.close:hover > image { background: var(--error-color); color: var(--window-bg-color); }
windowcontrols > button.close:active > image { background: alpha(var(--error-color), 0.75); color: var(--window-bg-color); }
"""
CORNER = 5                      # of a window's frame: KDE's Breeze draws the frames and has this one size


def main(root: Path):
    out = root / "usr/share/color-schemes"
    out.mkdir(parents=True, exist_ok=True)
    for id_, c in (("TGOSLight", LIGHT), ("TGOSDark", DARK)):
        (out / f"{id_}.colors").write_text(scheme(id_, c))
    # the name is that of Bazzite's file, which the gtk.css of every account reads already
    css = root / "etc/skel/.config/gtk-4.0/kde_window_geometry.css"
    css.parent.mkdir(parents=True, exist_ok=True)
    css.write_text(GTK % {"light": gtk(LIGHT, "window2", "view", "tooltip"), "dark": gtk(DARK, "view", "window2", "tooltip"), "corner": CORNER, "select": LIGHT["select"]})


if __name__ == "__main__":
    main(Path(sys.argv[1]))
