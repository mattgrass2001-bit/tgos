#!/usr/bin/python3
"""Takes out of sight what a player has no use for: python3 tidy.py DESTDIR   (install.sh runs it)

Nothing goes away (D-534). A hidden program still starts by its command, from another program or from a file, an account that uses one of the hidden looks
gets a copy of its own (apps-for-this-account), and a page of Settings comes back with one line in the account's own kdeglobals.
"""
import json
import re
import sys
from pathlib import Path

# a second program for the same thing, or a tool that explains itself only to people who write software. packaging/look/names.py hides KDE's own developer tools
PROGRAMS = {
    "org.kde.kate": "a second text editor; KWrite is the same editor with fewer buttons, and it opens the files",
    "bbrew": "a page of text for Homebrew in a terminal; who uses Homebrew has the command",
    "org.kde.kdeconnect.sms": "a part of KDE Connect, which opens it",
}
# pages of Settings
PAGES = {
    "kcm_kamera": "cameras from before they showed up as a drive", "kcm_audiocd": "copying audio CDs", "kcm_cddb": "where the titles of an audio CD come from",
    "kcm_activities": "a second kind of virtual desktops; apps-for-this-account brings it back where somebody uses them", "kcm_debugsettings": "what KDE's programs write into the log",
}
# looks of other makers. KDE's Breeze stays, light and dark: the look of TGOS is built on it. The third one of it mixes a dark bar with light windows
LOOKS = ("com.valve.vapor.desktop", "com.valve.vgui.desktop", "org.fedoraproject.fedora.desktop", "org.fedoraproject.fedoradark.desktop", "org.fedoraproject.fedoralight.desktop",
         "org.kde.air", "org.kde.oxygen", "org.kde.oxygenlight", "org.kde.breezetwilight.desktop")
PLASMA_STYLES = "Vapor", "air", "oxygen"
COLORS = "BreezeClassic", "Oxygen", "OxygenCold", "OxygenDark", "VGUI", "Vapor"
ICONS = "oxygen", "Oxygen_Black", "Oxygen_Blue", "Oxygen_White", "Oxygen_Yellow", "Oxygen_Zion", "KDE_Classic"                 # icons and pointers
STYLES = "oxygen", "qtwindows"                                       # the second is "MS Windows 9x", which Qt has built in
RESTRICTIONS = "KDE Control Module Restrictions"
# the everyday programs are in the system, so the Store does not offer them a second time. Bazzite keeps a list of such programs, and KDE's file manager is the first in the part for KDE
HERE = "org.kde.koko", "org.kde.haruna", "org.kde.elisa", "org.kde.okular", "org.kde.kalk"


def with_line(text: str, group: str, line: str) -> str:
    """LINE as the first of a group, in the place of one with the same key."""
    key = line.partition("=")[0]
    head, found, rest = text.partition(f"[{group}]\n")
    if not found:
        return f"{text}{'' if not text or text.endswith(chr(10)) else chr(10)}\n[{group}]\n{line}\n".lstrip("\n")
    body, again, others = rest.partition("\n[")
    return head + found + line + "\n" + re.sub(rf"(?m)^{re.escape(key)}\s*=.*\n?", "", body) + again + others


def programs(root: Path) -> list[str]:
    missing = []
    for name in PROGRAMS:
        file = root / f"usr/share/applications/{name}.desktop"
        if file.is_file():
            file.write_text(with_line(file.read_text(), "Desktop Entry", "NoDisplay=true"))
        else:
            missing.append(file.name)
    return missing


def pages(root: Path) -> list[str]:
    """Settings leaves out what this group names. The base locks the whole group, so no account could take a page back; now it locks only its own two lines."""
    file = root / "etc/xdg/kdeglobals"
    lines, locked = [], False
    for line in (file.read_text() if file.is_file() else "").splitlines():
        if line.startswith("["):
            locked = line.strip() == f"[{RESTRICTIONS}][$i]"
            line = f"[{RESTRICTIONS}]" if locked else line
        elif locked and re.match(r"\w+\s*=", line):
            line = re.sub(r"^(\w+)\s*=", r"\1[$i]=", line)
        lines.append(line)
    text = "\n".join(lines) + "\n"
    if f"[{RESTRICTIONS}]" not in lines:
        text += f"\n[{RESTRICTIONS}]\n"
    at = text.index(f"[{RESTRICTIONS}]\n") + len(f"[{RESTRICTIONS}]\n")
    text = text[:at] + "".join(f"{page}=false\n" for page in PAGES if not re.search(rf"(?m)^{page}\s*(\[\$i\])?\s*=", text)) + text[at:]
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text)
    plugins = root / "usr/lib64/qt6/plugins/plasma/kcms"
    return [page for page in PAGES if not list(plugins.glob(f"*/{page}.so"))]


def looks(root: Path) -> list[str]:
    missing = []
    share = root / "usr/share"
    for name in LOOKS:                                               # KDE lists and applies the looks that have this file
        folder = share / "plasma/look-and-feel" / name
        if (folder / "metadata.json").is_file():
            (folder / "metadata.json").rename(folder / "metadata.hidden.json")
        elif not (folder / "metadata.hidden.json").is_file():
            missing.append(f"look {name}")
    for name in PLASMA_STYLES:                                       # a style is listed unless its metadata has the older form and says so
        folder = share / "plasma/desktoptheme" / name
        if (folder / "metadata.json").is_file():
            said = json.loads((folder / "metadata.json").read_text())
            (folder / "metadata.desktop").write_text(f"[Desktop Entry]\nName={said['KPlugin']['Name']}\nNoDisplay=true\n" + "".join(f"{k}={v}\n" for k, v in said.items() if isinstance(v, str)))
            (folder / "metadata.json").rename(folder / "metadata.hidden.json")
        elif not (folder / "metadata.hidden.json").is_file():
            missing.append(f"style {name}")
    for name in COLORS:                                              # KDE lists the files with this ending. The colors in use stand in the account's own settings
        file = share / "color-schemes" / f"{name}.colors"
        if file.is_file():
            file.rename(file.with_suffix(".hidden"))
        elif not file.with_suffix(".hidden").is_file():
            missing.append(f"colors {name}")
    for file, group in [(share / "icons" / name / "index.theme", "Icon Theme") for name in ICONS] + [(share / "sounds/oxygen/index.theme", "Sound Theme"), *((share / f"kstyle/themes/{name}.themerc", "Desktop Entry") for name in STYLES)]:
        if file.is_file():
            file.write_text(with_line(file.read_text(), group, "Hidden=true"))
        else:
            missing.append(str(file.relative_to(root)))
    return missing


def requests(root: Path) -> None:
    """KDE asks every account for a donation in December. The credit to KDE, with the way to its site, stands in About This PC."""
    file = root / "usr/share/kde-settings/kde-profile/default/xdg/kded5rc"                            # KDE 6 has kept the name
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(with_line(file.read_text() if file.is_file() else "", "Module-donationmessage", "autoload=false"))


def store(root: Path) -> None:
    """check.py stops the build when they are not in the list afterward."""
    file = root / "usr/share/ublue-os/bazaar/blocklist.yaml"
    if file.is_file():
        text = file.read_text()
        new = "".join(f"\\1{name}\n" for name in HERE if not re.search(rf"(?m)^\s*- {re.escape(name)}$", text))
        file.write_text(re.sub(r"(?m)^(\s*- )org\.kde\.dolphin\n", rf"\g<0>{new}", text, count=1))


def main(root: Path) -> None:
    missing = programs(root) + pages(root) + looks(root)
    requests(root)
    store(root)
    for one in missing:
        print(f"packaging/apps/tidy.py: NOTE: this base has no {one}: its entry here can go")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
