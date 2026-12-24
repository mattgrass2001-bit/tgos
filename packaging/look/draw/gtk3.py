#!/usr/bin/python3
"""Writes the theme for programs made with GTK 3 (Disks, Firewall, Input Remapper, Web Apps, Lutris, boxes of scripts): python3 gtk3.py ROOT

It goes into the place of KDE's theme "Breeze" and keeps the name. Only under that name does KDE hand the colors of the settings and the window buttons on to GTK 3,
and only that name leads Flatpak to its own copy (D-520). KDE writes the colors into ~/.config/gtk-3.0/colors.css under names that end in "_breeze", so a change of the
colors reaches open windows, and this theme only says which of them stands where.

The rules are those of adw-gtk3 6.4 (LGPL-2.1, LICENSE.adw-gtk3), which gives GTK 3 the shapes of GTK 4. They are kept as they came, in adw-gtk3.css; what this program
exchanges are its colors, corners, weights, sizes of letters and times. gtk3.css adds what else the measures of the look ask for (packaging/look/README.md).
install.sh runs it, so that the result isn't kept a second time.
"""
import json
import re
import shutil
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import colors  # noqa: E402

HERE = Path(__file__).resolve().parent
OUT = "usr/share/themes/Breeze/gtk-3.0"

# KDE's names, and where the same color stands in colors.py: the colors of a program that has no file from KDE, for example one that runs as root
KDE = {"theme_bg_color": "window", "theme_fg_color": "text", "theme_base_color": "view", "theme_text_color": "text", "theme_selected_bg_color": "select", "theme_selected_fg_color": "link_sel",
       "theme_button_background_normal": "button", "tooltip_background": "tooltip", "tooltip_text": "text", "link_color": "link", "insensitive_fg_color": "mute", "error_color": "bad",
       "warning_color": "warn", "success_color": "good"}
# what the rules call them
NAMES = {"window_bg_color": "theme_bg_color", "window_fg_color": "theme_fg_color", "view_bg_color": "theme_base_color", "view_fg_color": "theme_text_color", "headerbar_bg_color": "theme_bg_color",
         "headerbar_fg_color": "theme_fg_color", "headerbar_backdrop_color": "theme_bg_color", "sidebar_bg_color": "theme_bg_color", "sidebar_fg_color": "theme_fg_color", "sidebar_backdrop_color": "theme_bg_color",
         "card_bg_color": "theme_button_background_normal", "card_fg_color": "theme_fg_color", "dialog_bg_color": "tooltip_background", "dialog_fg_color": "tooltip_text", "popover_bg_color": "tooltip_background",
         "popover_fg_color": "tooltip_text", "thumbnail_bg_color": "theme_base_color", "thumbnail_fg_color": "theme_text_color", "panel_bg_color": "theme_bg_color", "panel_fg_color": "theme_fg_color",
         "accent_bg_color": "theme_selected_bg_color", "accent_fg_color": "theme_selected_fg_color", "accent_color": "link_color",
         **{f"{kind}_{part}": f"{of}_color" if part != "fg_color" else "theme_bg_color" for kind, of in (("destructive", "error"), ("error", "error"), ("warning", "warning"), ("success", "success"))
            for part in ("bg_color", "fg_color", "color")}}
# edges and shades are the text's color, thinner; "borders" and the like are names that programs ask for
SHADES = {**dict.fromkeys(("headerbar_border_color", "headerbar_shade_color", "headerbar_darker_shade_color", "sidebar_shade_color", "sidebar_border_color", "card_shade_color", "popover_shade_color",
                           "shade_color", "borders", "unfocused_borders"), .1), "scrollbar_outline_color": 0}
OLD_NAMES = {"theme_fg_color": "window_fg_color", "theme_text_color": "view_fg_color", "theme_bg_color": "window_bg_color", "theme_base_color": "view_bg_color",
             "theme_unfocused_fg_color": "window_fg_color", "theme_unfocused_text_color": "view_fg_color", "theme_unfocused_bg_color": "window_bg_color",
             "theme_unfocused_base_color": "view_bg_color", "insensitive_bg_color": "window_bg_color",
             "insensitive_base_color": "view_bg_color", "content_view_bg": "view_bg_color", "text_view_bg": "view_bg_color"}
# the ground of what is chosen, for programs that draw it themselves, and the words on it: as in our own tables. Disks writes on it in the color of its other words
CHOSEN = {f"theme_{when}selected_{part}_color": said for when in ("", "unfocused_") for part, said in (("bg", "mix(@theme_base_color_breeze, @theme_selected_bg_color_breeze, 0.22)"), ("fg", "@theme_text_color_breeze"))}

CORNERS = {"24px": "8px", "15px": "12px", "14px": "10px", "12px": "8px", "10px": "8px", "9px": "8px", "6px": "4px", "5px": "8px", "9.5px": "8px", "4.5px": "4px", "3px": "4px", "2px": "4px", "999px": "8px", "9999px": "8px", "99px": "8px"}
SIZES = {"24pt": "135%", "20pt": "135%", "16pt": "135%", "15pt": "135%", "13pt": "100%", "11pt": "100%", "10pt": "100%", "9pt": "90%", "1rem": "100%", "0.75rem": "90%", "small": "90%", "smaller": "90%"}
# what elementary, Xfce and a phone's keypad ask for, with fixed colors and sizes of its own; no program in the image does
ELSEWHERE = r"\.storage-bar|\.source-list|\.terminal|\.checkerboard|XfdesktopIconView|keypad|scale\.(?:temperature|warmth)"
SOFT = "100ms cubic-bezier(0.33, 1, 0.68, 1)"
SIGNS = {"window-close": "x", "window-minimize": "minus", "window-maximize": "one-window", "window-restore": "two-windows", "check": "check"}


def defines(c):
    lines = [f"@define-color {name}_breeze #{c[key]};" for name, key in KDE.items()]
    return "\n".join(lines) + "\n"


def names(css):
    """The names of the rules and of programs, all led back to KDE's. A name that the rules use and that stands nowhere stops the build."""
    lines = [f"@define-color {name} @{of}_breeze;" for name, of in NAMES.items()] + [f"@define-color {name} alpha(@theme_fg_color_breeze, {part});" for name, part in SHADES.items()]
    lines += [f"@define-color {name} @{of};" for name, of in OLD_NAMES.items()] + [f"@define-color {name} {said};" for name, said in CHOSEN.items()] + ["@define-color insensitive_fg_color alpha(@theme_fg_color_breeze, 0.45);", "@define-color muted mix(@theme_fg_color_breeze, @theme_bg_color_breeze, 0.34);"]
    known = {line.split()[1] for line in lines} | {f"{name}_breeze" for name in KDE}
    missing = set(re.findall(r"@(\w+)", re.sub(r"@(keyframes|import|define-color)", "", css))) - known
    if missing:
        sys.exit(f"draw/gtk3.py: nothing says what {', '.join(sorted(missing))} is")
    return "\n".join(lines) + "\n"


def measures(css):
    css = css[css.index("* {"):]                    # behind its own colors
    css = re.sub(r"[^{}]*\{[^{}]*text-select-[^{}]*\}", "", css)                       # pictures of the handles for touch screens: gtk3.css draws them
    css = re.sub(rf"(?<=\}}\n)\n*(?:{ELSEWHERE})[^{{}}]*\{{[^{{}}]*\}}\n", "", css)
    css = re.sub(r"(border(?:-(?:top|bottom)-(?:left|right))?-radius:)([^;]*);", lambda m: m[1] + re.sub(r"[\d.]+px", lambda n: CORNERS.get(n[0], n[0]), m[2]) + ";", css)
    css = re.sub(r"font-weight: (\w+);", lambda m: f"font-weight: {400 if m[1] in ('400', 'normal') else 600};", css)
    css = re.sub(r"font-size: ([\d.]+(?:pt|rem)|small|smaller);", lambda m: f"font-size: {SIZES[m[1]]};", css)
    css = re.sub(r"(?:-gtk-scaled|image)\((?:url\(\"assets/slider-[^)]*\)[, ]*)+\)", "none", css)               # sliders are round everywhere
    css = re.sub(r"image\((-gtk-recolor\(url\(\"assets/[\w-]+\.svg\"\)\)), -gtk-recolor\(url\(\"[^)]*\.png\"\)\)\)", r"\1", css)
    css = re.sub(r"rgba\(0, 0, 6, ([\d.]+)\)", r"alpha(@window_fg_color,\1)", css)                                    # light's text, where the rules mean "the text"
    css = css.replace("assets/check-symbolic.svg", "assets/check.svg").replace("assets/dash-symbolic.svg", "assets/window-minimize.svg").replace("assets/bullet-symbolic.svg", "assets/dot.svg")
    return re.sub(r"\b(?:50|150|200|300)ms (?:ease-out|ease-in-out|ease-in|linear|cubic-bezier\([^)]*\))", SOFT, re.sub(r": 200ms;", f": {SOFT};", css))


def main(root: Path):
    out = root / OUT
    shutil.rmtree(out, ignore_errors=True)
    (out / "assets").mkdir(parents=True, exist_ok=True)
    rules = measures((HERE / "adw-gtk3.css").read_text()) + (HERE / "gtk3.css").read_text()
    head = "/* TGOS's look for programs made with GTK 3, written by packaging/look/draw/gtk3.py from adw-gtk3 6.4 (LGPL-2.1, https://github.com/lassekongo83/adw-gtk3) */\n"
    (out / "gtk.css").write_text(head + defines(colors.LIGHT) + names(rules) + rules)
    # what stands behind a window in dark is dark too: a stronger shadow, as in build/frame/frame.cpp
    shadows = "".join(f"{which} {{ {shadow.replace('0.36', '0.52').replace('0.2)', '0.28)')}; }}\n" for which, shadow in re.findall(r"(?m)^([^{}]*) \{[^}]*(box-shadow: 0 8px 36px[^;]*)", rules))
    (out / "gtk-dark.css").write_text('@import url("gtk.css");\n' + defines(colors.DARK) + shadows)
    drawings = json.loads((HERE / "lines.json").read_text())["drawings"]
    pictures = {name: "".join(path for _, _, path in drawings[of]) for name, of in SIGNS.items()} | {"dot": "M12 8a4 4 0 1 0 0 8a4 4 0 1 0 0-8Z"}
    for name, path in pictures.items():
        (out / "assets" / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24"><path fill="#bebebe" d="{path}"/></svg>\n')
    signs(root / "usr/share/icons", drawings)


def signs(icons, drawings):
    """Second names for our line drawings. Web Apps and other programs of Linux Mint ask for "xsi-" before the usual name, and the security dashboard brings two filled signs of its own."""
    asked = {f.name: f.name.removeprefix("xsi-") for f in (icons / "hicolor/scalable/actions").glob("xsi-*.svg")} | {"tgos-updates-symbolic.svg": "download-symbolic.svg"}
    mark = drawings["triangle-alert"][0][2]
    mark = re.sub(r"([\d.]+) ([\d.]+)", lambda m: f"{m[1]} {float(m[2]) - 3:g}", mark[mark.index("M12.88 9"):])          # the exclamation mark, 3 higher: the middle of the speech bubble
    for lines in (theme / "lines/22" for theme in icons.glob("TGOS*")):
        (lines / "tgos-problems-symbolic.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path fill="#232629" d="{drawings["message-square"][0][2]}{mark}"/></svg>\n')
        for name, ours in asked.items():
            if (lines / ours).exists() and not (lines / name).exists():
                (lines / name).symlink_to(ours)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
