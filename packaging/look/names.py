#!/usr/bin/python3
"""Gives the system's own programs the name of what they do: python3 names.py DESTDIR   (the image build runs it)

"Files" and not "Dolphin": somebody who opens the start menu for the first time has to find things. Other languages get the words that KDE's translators already
wrote for the same thing (GenericName), so no language is worse off than before. The program's own name becomes the line below it, and search finds both. Programs
that people know by name (Steam, Lutris, KDE Connect, whose other half on the phone has the same name) keep it.
"""
import re
import sys
from pathlib import Path

NAMES = {
    "org.kde.dolphin": "Files", "org.kde.konsole": "Terminal", "systemsettings": "Settings", "io.github.kolunmi.Bazaar": "Store", "org.kde.spectacle": "Screenshot", "org.kde.kwrite": "Text Editor",
    "org.kde.kate": "Code Editor", "org.kde.ark": "Archives", "org.kde.filelight": "Disk Usage", "org.kde.kfind": "Find Files", "org.kde.kinfocenter": "About This PC", "org.kde.khelpcenter": "Help",
    "org.kde.kwalletmanager": "Passwords", "org.kde.krdc": "Remote Desktop", "org.kde.krfb": "Desktop Sharing", "org.kde.plasma.emojier": "Emoji", "org.tgos.Dashboard": "Security",
}
# tools for the people who write KDE, and a helper that has no window. They still start by their command
HIDDEN = "org.kde.kdebugsettings", "org.kde.kjournaldbrowser", "org.kde.kmenuedit", "com.gerbilsoft.rom-properties.rp-config", "waydroid-container-restart"


def named(text: str, name: str) -> str:
    """The desktop file with NAME for English, and with the words of GenericName for every other language that has some."""
    head, entry, rest = re.match(r"(?s)(.*?\[Desktop Entry\]\n)(.*?)((?:\n\[.*)?)$", text).groups()
    old = re.search(r"(?m)^Name\s*=\s*(.*)$", entry)[1]
    if old == name:
        return text                                             # done before
    words = {lang: said for lang, said in re.findall(r"(?m)^GenericName\[([^\]]+)\]\s*=\s*(.*)$", entry) if not lang.startswith("en")}
    lines = [line for line in entry.split("\n") if not re.match(r"(Name|GenericName)(\[[^\]]+\])?\s*=", line)]
    return head + "\n".join([f"Name={name}", *(f"Name[{lang}]={said}" for lang, said in words.items()), f"GenericName={old}", *lines]) + rest


def hidden(text: str) -> str:
    return re.sub(r"(?m)^NoDisplay\s*=.*\n", "", text).replace("[Desktop Entry]\n", "[Desktop Entry]\nNoDisplay=true\n", 1)


def main(root: Path) -> None:
    for name, change in [(n, lambda t, n=n: named(t, NAMES[n])) for n in NAMES] + [(n, hidden) for n in HIDDEN]:
        path = root / f"usr/share/applications/{name}.desktop"
        if path.is_file():
            path.write_text(change(path.read_text()))
        else:
            print(f"packaging/look/names.py: this base has no {path.name}")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
