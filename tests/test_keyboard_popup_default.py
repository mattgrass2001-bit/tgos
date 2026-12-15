"""Everyday annoyance 1 of docs/linux-annoyances.md: in Plasma 6.7 and later, holding a letter key opens a pop-up of accented characters, which
interrupts a game. TGOS ships the setting off as a system-wide default. UNIT: the file that goes into the image is read; nothing was started."""
from __future__ import annotations

import configparser
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
RC = FILES / "etc" / "xdg" / "plasmakeyboardrc"


def read_kconfig(path: Path) -> configparser.ConfigParser:
    """KConfig files are INI files with case-sensitive keys and '#' comments."""
    cp = configparser.ConfigParser(interpolation=None, delimiters=("=",), comment_prefixes=("#",), strict=True)
    cp.optionxform = str  # keys are case-sensitive in KConfig
    cp.read_string(path.read_text(encoding="utf-8"))
    return cp


def test_the_popup_is_off_by_default():
    cp = read_kconfig(RC)
    assert cp.sections() == ["General"]
    assert cp["General"]["diacriticsPopupEnabled"] == "false"


def test_nothing_else_is_decided_for_the_person():
    """Only the one key: the hold time and everything else stay with KDE's defaults."""
    cp = read_kconfig(RC)
    assert list(cp["General"]) == ["diacriticsPopupEnabled"]


def test_the_key_is_not_locked_so_the_person_can_turn_it_back_on():
    """KConfig's "[$i]" suffix marks an entry immutable: the setting page would no longer be able to change it."""
    text = RC.read_text(encoding="utf-8")
    assert "$i" not in text
    for line in text.splitlines():
        assert not re.match(r"^\s*\[.*\$.*\]", line), line


def test_the_file_is_where_kconfig_looks_for_system_defaults():
    """/etc/xdg is the system directory of KDE's configuration; the name is the rc file of Plasma Keyboard."""
    assert RC.is_file()
    assert RC.relative_to(FILES).as_posix() == "etc/xdg/plasmakeyboardrc"
    assert RC.read_text(encoding="utf-8").endswith("\n")


def test_the_build_installs_etc_files_as_plain_files():
    """build.sh gives every file of image/files that is not under usr/bin or usr/libexec the mode 0644."""
    build = (REPO / "image" / "build" / "build.sh").read_text()
    assert "./usr/bin/*|./usr/libexec/*) mode=0755" in build and "*) mode=0644" in build
    assert RC.is_file() and not os.access(RC, os.X_OK)
