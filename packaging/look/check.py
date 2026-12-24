#!/usr/bin/python3
"""Says what the look relies on and the image does not have: python3 check.py before|after ROOT   (only Python's own library)

The look names parts of KDE that are nobody's promise: modules of its panels, fonts, a window switcher, and the file that Plasma reads before a login. A new base that has renamed one
would give a desktop with a hole in it, and nothing would say so before somebody logs in. So install.sh asks here before it changes something and at its end, and the build stops.
A folder without Plasma, as in the unit tests, has nothing to be asked for."""
import re
import sys
from pathlib import Path

REPLACED = "kickoff", "volume", "networkmanagement", "bluetooth", "battery", "brightness"
APPLETS, PACKAGES, MODULES = "usr/lib64/qt6/plugins/plasma/applets", "usr/share/plasma/plasmoids", "usr/lib64/qt6/qml"
LOOKS = "usr/share/plasma/look-and-feel"
# what startplasma has to know for plasma-workspace/env/tgos-look.sh to work; Qt keeps some of its words with two bytes for each letter
START = "plasma-workspace/env", "/kdedefaults", "/package", "LookAndFeelPackage"


def before(root: Path) -> list[str]:
    """A part that has another name now would stand in the tray beside the look's own."""
    ours = root / PACKAGES / "org.kde.plasma.volume/metadata.json"
    if ours.is_file() and "TGOS" in ours.read_text():
        return []                                    # the look is there already
    return [f"{APPLETS}/org.kde.plasma.{name}.so, which the look replaces" for name in REPLACED if not (root / f"{APPLETS}/org.kde.plasma.{name}.so").is_file()]


def after(root: Path) -> list[str]:
    gone = []

    def need(what: str, *places: str) -> None:
        if not any(next(root.glob(place), None) for place in places):
            gone.append(what)

    start = (root / "usr/bin/startplasma-wayland").read_bytes()
    gone += [f'"{word}" in startplasma-wayland' for word in START if word.encode() not in start and word.encode("utf-16le") not in start]

    ours = [f for name in ("kickoff", "volume") for f in (root / PACKAGES / f"org.kde.plasma.{name}").rglob("*.qml")] + list((root / MODULES / "org/tgos/look").glob("*.qml"))
    for module in sorted({m for f in ours for m in re.findall(r"(?m)^import (org\.[\w.]+)", f.read_text())}):
        need(f"the QML module {module}", f"{MODULES}/{module.replace('.', '/')}/qmldir")

    layout = (root / LOOKS / "org.tgos.dark.desktop/contents/layouts/org.kde.plasma.desktop-layout.js").read_text()
    for part in sorted(set(re.findall(r'addWidget\("([\w.]+)"\)', layout))):
        need(f"the part {part} of the bar", f"{APPLETS}/{part}.so", f"{PACKAGES}/{part}/metadata.json")

    for look in "dark", "light":
        text = (root / LOOKS / f"org.tgos.{look}.desktop/contents/defaults").read_text()
        said = dict(re.findall(r"(?m)^(\w+)=(.*)$", text))
        for font in sorted({value.partition(",")[0] for value in re.findall(r"(?m)^(?:\w*[fF]ont|fixed)=(.*)$", text)}):
            need(f"the font {font}", f"usr/share/fonts/**/{font.replace(' ', '')}*.[ot]tf")
        need(f"the pointer {said['cursorTheme']}", f"usr/share/icons/{said['cursorTheme']}/cursors/*")
        for name in re.findall(r"(?m)^LayoutName=(.*)$", text):
            need(f"the window switcher {name}", f"usr/share/kwin*/tabbox/{name}/*", f"{LOOKS}/{name}/*")
        need(f"the window frame {said['library']}", f"usr/lib64/qt6/plugins/org.kde.kdecoration*/{said['library']}.so")
        need(f"the colors {said['ColorScheme']}", f"usr/share/color-schemes/{said['ColorScheme']}.colors")
        need(f"the Plasma style {said['name']}", f"usr/share/plasma/desktoptheme/{said['name']}/metadata.json")
        need(f"the picture {said['Image']}", f"usr/share/wallpapers/{said['Image']}/metadata.json")
    return list(dict.fromkeys(gone))


if __name__ == "__main__":
    when, root = sys.argv[1], Path(sys.argv[2])
    if (root / "usr/bin/startplasma-wayland").is_file() and (gone := {"before": before, "after": after}[when](root)):
        sys.exit("The look needs what this base does not have:\n  " + "\n  ".join(gone))
