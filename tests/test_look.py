"""TGOS's own look (packaging/look): the drawn files are the drawing programs' output, everything can be read, every name leads to a file, and an old account keeps what its owner arranged."""
import configparser
import functools
import gzip
import hashlib
import importlib.util
import itertools
import json
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import time
import types
import xml.etree.ElementTree as ET
import zlib
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

LOOK = Path(__file__).resolve().parent.parent / "packaging/look"
DRAWN = [p for p in LOOK.rglob("*.qml") if LOOK / "build" not in p.parents]                              # not KDE's own files with our changes, which stand in a compiled part
SHARE = LOOK / "files/usr/share"
LOOKS = SHARE / "plasma/look-and-feel"
NAMES = "org.tgos.dark.desktop", "org.tgos.light.desktop"
ICON = '{http://www.w3.org/2000/svg}'


def program(path):
    sys.dont_write_bytecode = True
    loader = SourceFileLoader(re.sub(r"\W", "_", path.stem), str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


account = program(LOOK / "files/usr/libexec/tgos/look-for-this-account")
check = program(LOOK / "check.py")
taskbar = program(LOOK / "taskbar.py")


def tree(folder):
    """Every file and link below FOLDER, with what is in it. A compressed file is compared by what it holds."""
    out = {}
    for path in sorted(folder.rglob("*")):
        name = str(path.relative_to(folder))
        if path.is_symlink():
            out[name] = f"-> {path.readlink()}"
        elif path.is_file():
            out[name] = gzip.decompress(path.read_bytes()) if path.suffix == ".svgz" else path.read_bytes()
    return out


@pytest.mark.parametrize("draw, out, where", [("colors.py", "usr/share/color-schemes", SHARE / "color-schemes"), ("colors.py", "etc", LOOK / "files/etc/skel/.."), ("style.py", "", SHARE / "plasma/desktoptheme/tgos")])
def test_the_drawn_files_are_what_the_programs_draw(draw, out, where, tmp_path):
    subprocess.run([sys.executable, "-I", LOOK / "draw" / draw, tmp_path], check=True)
    drawn, kept = tree(tmp_path / out), tree(where)
    kept = {n: x for n, x in kept.items() if not n.startswith("xdg/")}
    by_hand = {n for n in kept if n in ("metadata.json", "plasmarc")}
    assert drawn and set(drawn) == set(kept) - (by_hand - set(drawn)), "a file was added, renamed or taken out by hand"
    assert [n for n in drawn if drawn[n] != kept[n]] == [], "changed by hand, or the program was changed and not run again"


def schemes():
    for path in sorted((SHARE / "color-schemes").glob("*.colors")):
        text = configparser.RawConfigParser(strict=True)
        text.optionxform = str
        text.read_string(path.read_text().replace("[Colors:Header][Inactive]", "[Colors:Header/Inactive]"))
        yield path.stem, text


GTK_COLORS = LOOK / "files/etc/skel/.config/gtk-4.0/kde_window_geometry.css"


@pytest.mark.parametrize("kind", ["light", "dark"])
def test_programs_made_with_gtk_have_the_same_colors_and_every_text_can_be_read(kind):
    css = GTK_COLORS.read_text()
    part = re.search(r"(?ms)^@media \(prefers-color-scheme: %s\) \{\n(.*?)^\}" % kind, css)[1]
    named = {k: ",".join(str(int(v[i:i + 2], 16)) for i in (0, 2, 4)) for k, v in re.findall(r"@define-color (\w+) #(\w{6});", part)}
    said = {k: ",".join(str(int(v[i:i + 2], 16)) for i in (0, 2, 4)) for k, v in re.findall(r"--(\w+)-color: #(\w{6});", part)}
    scheme = dict(schemes())[f"TGOS{kind.capitalize()}"]
    assert named["window_bg_color"] == scheme["Colors:Window"]["BackgroundNormal"] and named["view_bg_color"] == scheme["Colors:View"]["BackgroundNormal"]
    grounds = {k: v for k, v in named.items() if k.endswith(("_bg_color", "_backdrop_color"))}
    assert len(grounds) == 12 and set(said) == {"success", "warning", "error", "destructive", "accent"}
    for name, ground in grounds.items():
        for text in (named["window_fg_color"], *said.values()):
            assert contrast(text, ground) >= 4.5, (name, ground, text)
    # a program with an older GTK, as some from Flathub, does not know the query: then its own white letters must not stand on the light ground
    assert not re.search(r"(?m)^@define-color (?!theme_selected_bg_color_breeze|accent_bg_color)", css)


def light_of(color):
    parts = [int(c) / 255 for c in color.split(",")]
    r, g, b = (c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4 for c in parts)
    return .2126 * r + .7152 * g + .0722 * b


def contrast(a, b):
    high, low = sorted((light_of(a), light_of(b)), reverse=True)
    return (high + .05) / (low + .05)


@pytest.mark.parametrize("name, colors", list(schemes()))
def test_every_text_can_be_read_on_every_ground(name, colors):
    weak = []
    for group in (g for g in colors.sections() if g.startswith("Colors:")):
        for ground, text in itertools.product(("BackgroundNormal", "BackgroundAlternate"), (k for k in colors[group] if k.startswith("Foreground"))):
            if group == "Colors:Selection" and ground == "BackgroundAlternate":
                continue                                        # a soft field that no program writes white text on
            if (seen := contrast(colors[group][text], colors[group][ground])) < 4.5:
                weak.append(f"{group} {text} on {ground}: {seen:.2f}")
    assert not weak, f"{name}: {weak}"
    assert contrast(colors["WM"]["activeForeground"], colors["WM"]["activeBackground"]) >= 4.5


def test_the_two_schemes_have_the_same_parts():
    light, dark = ({(s, k) for s in c.sections() for k in c[s]} for _, c in sorted(schemes()))
    assert light == dark


@pytest.fixture(scope="module")
def icons(tmp_path_factory):
    out = tmp_path_factory.mktemp("icons")
    subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/icons.py", out], check=True)
    return out


def test_every_icon_is_a_picture_and_every_link_leads_to_one(icons):
    seen = {}
    for path in icons.rglob("*"):
        if path.is_symlink():
            assert path.exists() and "/" not in str(path.readlink()), f"{path} leads nowhere, or out of its folder"
        elif path.suffix == ".svg":
            root = ET.parse(path).getroot()
            assert root.tag == ICON + "svg" and root.get("viewBox"), path
            assert "None" not in path.read_text() and "nan" not in path.read_text(), path
        if path.suffix == ".svg":
            assert (at := (path.parts[len(icons.parts)], path.stem, path.parent.name == "scalable")) not in seen, f"{path} is also {seen[at]}"
            seen[at] = path
    assert len(seen) > 8000
    for theme in ("TGOS", "TGOS-Dark"):
        index = configparser.RawConfigParser()
        index.read(icons / theme / "index.theme")
        assert all((icons / theme / d).is_dir() and int(index[d]["MinSize"]) <= int(index[d]["Size"]) <= int(index[d]["MaxSize"]) for d in index["Icon Theme"]["Directories"].split(",")), theme


def test_the_light_and_the_dark_icons_differ_only_in_the_color_of_the_lines(icons):
    light, dark = (tree(icons / theme) for theme in ("TGOS", "TGOS-Dark"))
    assert set(light) == set(dark)
    bare = lambda text: re.sub(rb"\{color:#\w{6}\}", b"", text) if isinstance(text, bytes) else text    # noqa: E731
    assert [n for n in light if n != "index.theme" and bare(light[n]) != bare(dark[n])] == []


def test_a_line_drawing_is_filled_and_has_a_class_for_every_program(icons):
    """GTK colors a small icon by filling its shapes, so a stroke would become a blot; KDE puts the desktop's colors in place of the classes."""
    drawings = [p for part in ("lines/22", "types/22", "places/22") for p in (icons / "TGOS" / part).glob("*.svg") if not p.is_symlink() and p.stem != "tgos-start"]
    assert len(drawings) > 350
    for path in drawings:
        text = path.read_text()
        shapes = list(ET.fromstring(text).iter(ICON + "path"))
        assert shapes and "stroke" not in text, path
        for shape in shapes:
            assert shape.get("fill") == "currentColor" and shape.get("d").startswith("M"), path
            name = shape.get("class").split()[0]
            assert re.search(rf"\.{name}\{{color:#\w{{6}}\}}", text), f"{path}: nothing says what {name} is where KDE does not"


@pytest.mark.parametrize("theme, ground", [("TGOS", "247,248,250"), ("TGOS-Dark", "28,30,34")])
def test_a_line_can_be_seen_where_a_program_does_not_color_it(theme, ground, icons):
    colors = {c for p in (icons / theme).rglob("*.svg") if not p.is_symlink() for c in re.findall(r"ColorScheme-\w+\{color:#(\w{6})\}", p.read_text())}
    assert colors and [c for c in colors if contrast(",".join(str(int(c[i:i + 2], 16)) for i in (0, 2, 4)), ground) < 4.5] == []


def test_what_stands_by_the_clock_is_drawn_here(icons):
    """The names that the applets of the status area ask for (their sources, Plasma 6.8.4). One that is missing would come from Breeze, in another hand."""
    levels, signals = range(0, 101, 10), range(0, 101, 20)
    names = {*(f"battery-{n:03}{c}{p}" for n in levels for c in ("", "-charging") for p in ("", "-profile-performance", "-profile-powersave")), "battery-missing", "battery-ups",
             *(f"network-wireless-{n}{x}" for n in signals for x in ("", "-locked", "-limited")), *(f"network-mobile-{n}{x}" for n in signals for x in ("", "-lte", "-5g", "-5g-locked")),
             *(f"network-wired-activated{x}" for x in ("", "-limited", "-locked")), "network-wired", "network-unavailable", "network-wireless-off", "network-wireless-available", "network-flightmode-on",
             "network-wireless-hotspot", "network-vpn", "network-bluetooth", "network-bluetooth-activated", "network-bluetooth-inactive", "audio-volume-muted", "audio-volume-low", "audio-volume-medium",
             "audio-volume-high", "audio-input-microphone", "microphone-sensitivity-muted", "brightness-high", "brightness-low", "redshift-status-on", "redshift-status-off", "notification-inactive",
             "notification-active", "notifications-disabled", "klipper", "device-notifier", "input-keyboard", "input-caps-on", "media-playback-playing", "media-playback-paused", "printer", "update-none",
             "update-low", "update-high", "kdeconnect-tray", "camera-on", "camera-ready", "arrow-up", "arrow-down", "configure", "window-pin"}
    assert sorted(n for n in names for s in ("", "-symbolic") if not (icons / "TGOS/lines/22" / f"{n}{s}.svg").exists()) == []


def ids(path):
    return {e.get("id") for e in ET.fromstring(gzip.decompress(path.read_bytes()) if path.suffix == ".svgz" else path.read_bytes()).iter() if e.get("id")}


def test_the_glass_has_no_strokes_and_no_missing_pieces():
    """Qt counts a stroke into a piece's size, and Plasma leaves a gap at the joint."""
    style = SHARE / "plasma/desktoptheme/tgos"
    files = [p for p in style.rglob("*") if p.suffix in (".svg", ".svgz")]
    assert files
    for path in files:
        root = ET.fromstring(gzip.decompress(path.read_bytes()) if path.suffix == ".svgz" else path.read_bytes())
        for e in root.iter():
            assert not e.get("stroke") and "stroke" not in (e.get("style") or ""), f"{path.name}: a stroke in {e.get('id')}"
        there = ids(path)
        for middle in (i for i in there if i == "center" or i.endswith("-center") and i != "thick-center"):   # "thick" gives margins only
            prefix = middle[:-len("center")]
            missing = [p for p in ("topleft", "top", "topright", "left", "right", "bottomleft", "bottom", "bottomright") if prefix + p not in there]
            assert not missing, f"{path.name}: {prefix or 'the frame'} lacks {missing}"


def test_the_two_pictures_that_a_popup_changes_between_have_one_size():
    """A pop-up is made with widgets/background and then takes dialogs/background. Where KDE's own file was the first, the start menu's upper corners were 37 points high and 3 wide in the lab: 148 / 64 of the 16
    that they have, and 148 / 904, the size of the one picture by that of the other."""
    style = SHARE / "plasma/desktoptheme/tgos"
    size = lambda p: re.search(rb'<svg [^>]*width="(\d+)" height="(\d+)"', gzip.decompress(p.read_bytes())).groups()
    assert len({size(p) for p in [*style.rglob("background.svgz")]}) == 1 and (style / "widgets/background.svgz").exists()


def test_what_is_blurred_ends_inside_the_corner():
    """KWin blurs whole points, so an area as round as the glass itself would show its steps at the corner."""
    style = SHARE / "plasma/desktoptheme/tgos"
    seen = 0
    for path in style.rglob("*.svgz"):
        parts = {e.get("id"): e for e in ET.fromstring(gzip.decompress(path.read_bytes())).iter()}
        for name in (n[len("mask-"):] for n in parts if n and re.fullmatch(r"mask-(top|bottom)(left|right)", n)):
            size = [float(re.search(r"A([\d.]+)", ET.tostring(parts[p + name], "unicode"))[1]) for p in ("", "mask-")]
            seen += 1
            assert size[0] < size[1] <= size[0] + 4, (str(path.relative_to(style)), name, size)
    assert seen >= 12


def pieces(name):
    """Every piece of one file of the Plasma style: its size, and how many shapes in it can be seen."""
    root = ET.fromstring(gzip.decompress((SHARE / f"plasma/desktoptheme/tgos/widgets/{name}.svgz").read_bytes()))
    out = {}
    for piece in root.iter("{http://www.w3.org/2000/svg}g"):
        if piece.get("id"):
            box, *shapes = piece.iter("{http://www.w3.org/2000/svg}rect")
            seen = [x for x in [*shapes, *piece.iter("{http://www.w3.org/2000/svg}path")] if x.get("fill") != "none"]
            out[piece.get("id")] = float(box.get("width")), float(box.get("height")), [x.get("class") for x in seen]
    return out


def test_a_running_program_has_its_mark_at_every_edge_and_with_many_beside_it():
    tasks = pieces("tasks")
    for at, edge, narrow in (("", "bottom", 0), ("north-", "top", 0), ("west-", "left", 1), ("east-", "right", 1)):
        for state in ("normal", "minimized", "focus", "attention"):
            for under_the_pointer in "", "-hover":           # Plasma looks for "focus-hover" and takes "hover" without it: the mark would go
                piece = tasks[f"{at}{state}{under_the_pointer}-{edge}"]
                corner = tasks[f"{at}{state}{under_the_pointer}-{'topleft' if edge != 'bottom' else 'bottomleft'}"]
                assert piece[2] and piece[narrow] + 2 * corner[narrow] == 60, "round in a button of the bar's own size"
                assert corner[narrow] * 2 <= 28, "the corners leave room for the mark in a narrow button"
        assert len(tasks[f"group-expander-{edge}"][2]) == 2, "several windows of one program: a dot on each side of the mark"
        assert not tasks[f"{at}hover-{edge}"][2][1:], "a pinned program under the pointer does not run"


def test_the_place_of_the_keyboard_has_a_line_around_it():
    rows = pieces("viewitem")
    for prefix in "hover", "selected", "selected+hover":
        assert all("ColorScheme-Highlight" in rows[f"{prefix}-{side}"][2] for side in ("top", "bottom", "left", "right", "topleft", "bottomright"))
    text = (PARTS / "Press.qml").read_text()
    assert re.search(r"visible: press\.chosen\n.*\n.*\n\s+border \{ width: 1; color: Kirigami\.Theme\.highlightColor \}", text)


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """The look over a small copy of the base's settings."""
    root = tmp_path_factory.mktemp("root")
    xdg = root / "etc/xdg"
    (xdg / "gtk-3.0").mkdir(parents=True)
    (xdg / "gtk-2.0").mkdir()
    (xdg / "kdeglobals").write_text("[General]\nTerminalApplication=konsole\nfont=Noto Sans,10\n\n[KDE]\nLookAndFeelPackage[$i]=com.valve.vapor.desktop\nSingleClick=false\n")
    (xdg / "gtk-3.0/settings.ini").write_text("[Settings]\ngtk-theme-name=Vapor\ngtk-cursor-theme-name=x\n")
    (xdg / "gtk-2.0/gtkrc").write_text('gtk-theme-name="Vapor"\ngtk-font-name="x"\n')
    (root / GTK_FILE).parent.mkdir(parents=True)
    (root / GTK_FILE).write_bytes(BAZZITES)
    for _ in range(2):                                       # a second run changes nothing more
        subprocess.run(["bash", LOOK / "install.sh", root], check=True, capture_output=True)
    return root


def test_the_system_starts_with_the_look_and_keeps_its_other_settings(installed):
    said = (installed / "etc/xdg/kdeglobals").read_text()
    for line in ("TerminalApplication=konsole", "SingleClick=false", "LookAndFeelPackage=org.tgos.dark.desktop", "DefaultLightLookAndFeel=org.tgos.light.desktop", "DefaultProfile=TGOS.profile"):
        assert said.count(line + "\n") == 1, line
    assert "Noto Sans" not in said and "valve" not in said
    assert (installed / "etc/xdg/gtk-3.0/settings.ini").read_text() == "[Settings]\ngtk-theme-name=Breeze\ngtk-cursor-theme-name=x\n"
    assert (installed / "etc/xdg/gtk-2.0/gtkrc").read_text() == 'gtk-theme-name="Breeze"\ngtk-font-name="x"\n'


def test_every_file_that_a_setting_names_is_there(installed):
    named = re.findall(r"=(/usr/share/(?:wallpapers|icons)/\S+)", "".join(p.read_text() for p in (installed / "etc/xdg").rglob("*") if p.is_file() and p.suffix != ".sh")
                       + "".join(p.read_text() for p in (installed / "usr/lib/plasmalogin").rglob("*.conf")))
    assert len(named) >= 3
    ours = [n for n in named if "org.tgos.Dashboard.svg" not in n]       # that one is the dashboard's own
    assert [n for n in ours if not (installed / n.lstrip("/")).exists()] == []


def test_a_program_that_starts_slowly_is_seen_starting(installed):
    """KDE's five seconds are over before Steam is there, and the bar looks as if nobody had pressed anything."""
    slow = configparser.ConfigParser()
    slow.read(installed / "etc/xdg/klaunchrc")
    assert {name: dict(slow[name]) for name in slow.sections()} == {"TaskbarButtonSettings": {"timeout": "20"}, "FeedbackStyle": {"busycursor": "false"}}


def test_every_picture_is_there_for_a_wide_and_for_an_upright_screen():
    for picture in sorted((SHARE / "wallpapers").iterdir()):
        for light in "images", "images_dark":
            shapes = [tuple(map(int, p.stem.split("x"))) for p in (picture / "contents" / light).glob("*.jxl")]
            assert any(w > h for w, h in shapes) and any(h > w for w, h in shapes), (picture.name, light)


def test_light_and_dark_are_one_look_in_two_colors(installed):
    looks = [installed / "usr/share/plasma/look-and-feel" / n / "contents" for n in NAMES]
    dark, light = (tree(x) for x in looks)
    assert set(dark) == set(light) and {n for n in dark if dark[n] != light[n]} <= {"defaults"} | {n for n in dark if n.startswith("previews/")}
    assert not any(isinstance(x, str) for x in dark.values()), "Plasma does not follow a link out of a look"
    a, b = ((x / "defaults").read_text().splitlines() for x in looks)
    assert [(x, y) for x, y in zip(a, b, strict=True) if x != y] == [("ColorScheme=TGOSDark", "ColorScheme=TGOSLight"), ("Theme=TGOS-Dark", "Theme=TGOS"), (f"Theme={NAMES[0]}", f"Theme={NAMES[1]}")]
    for name, lines in zip(("TGOSDark", "TGOSLight"), (a, b)):
        assert (installed / f"usr/share/color-schemes/{name}.colors").is_file()
    assert (installed / "usr/share/plasma/desktoptheme/tgos/metadata.json").is_file() and (installed / "usr/share/wallpapers/TGOS/metadata.json").is_file()


@pytest.mark.parametrize("file, text", [
    ("kdeglobals", "[KDE][$i]\nLookAndFeelPackage=com.valve.vapor.desktop\n"), ("kdeglobals", "[KDE]\nLookAndFeelPackage=x\n[General]\n[KDE]\nLookAndFeelPackage=y\n"),
    ("gtk-3.0/settings.ini", "[Settings]\n[Settings]\ngtk-theme-name = Vapor\n"), ("gtk-2.0/gtkrc", "gtk-theme-name='Vapor'\n"),
])
def test_a_base_whose_settings_are_written_in_another_way_stops_the_build(file, text, tmp_path):
    (tmp_path / "etc/xdg" / file).parent.mkdir(parents=True)
    (tmp_path / "etc/xdg" / file).write_text(text)
    done = subprocess.run(["bash", LOOK / "install.sh", tmp_path], capture_output=True, text=True)
    assert done.returncode and ("Settings that the look did not get" in done.stderr or "the look did not get into it" in done.stderr)


QMLS_ALL = sorted(LOOK.rglob("*.qml"))


def translated(texts):
    """A catalog in GNU's form that has something to say for each of these."""
    pairs = sorted((f"{context}\x04{text}" if context else text, "?" + text) for context, text in texts)
    pairs = [(b"", b"Content-Type: text/plain; charset=UTF-8\n")] + [(a.encode(), b.encode()) for a, b in pairs]
    at, table, body = 28 + 16 * len(pairs), [], b""
    for side in 0, 1:
        for pair in pairs:
            table += [len(pair[side]), at + len(body)]
            body += pair[side] + b"\0"
    return struct.pack(f"<7I{len(table)}I", 0x950412de, 0, len(pairs), 28, 28 + 8 * len(pairs), 0, 0, *table) + body


@functools.cache
def catalogs():
    found = {}
    for name, context, text in check.borrowed(sorted(DRAWN)):
        found.setdefault(name, []).append((context, text))
    return {name: translated(texts) for name, texts in found.items()}


def compiled(files, folder="qt/qml/plasma/applet/org/kde/plasma/taskmanager", packed=True):
    """What Qt's rcc makes of files: a program with a tree, names and contents in it, and other things around them."""
    tree, names, data, at = [], b"", b"", {}

    def name(word):
        nonlocal names
        if word not in at:
            at[word] = len(names)
            names += struct.pack(">HI", len(word), 0) + word.encode("utf-16-be")
        return at[word]
    path = folder.split("/")
    tree.append((0, 2, 1, 1))
    for i, part in enumerate(path):
        tree.append((name(part), 2, len(files) if i == len(path) - 1 else 1, i + 2))
    for word, text in sorted(files.items()):
        body = text.encode()
        small = packed and len(body) > 60
        tree.append((name(word), 1 if small else 0, 0, len(data)))
        body = struct.pack(">I", len(body)) + zlib.compress(body) if small else body
        data += struct.pack(">I", len(body)) + body
    return b"\x7fELF" + b"\0" * 60 + data + b"between" + names + b"\0\0" + b"".join(struct.pack(">IHIIQ", *entry, 0) for entry in tree) + b"\0" * 90 + b"the end"


def test_a_file_of_kdes_comes_out_of_its_program(tmp_path):
    files = {"Task.qml": "import QtQuick\n" * 40, "main.xml": "<kcfg/>", "words.js": "// \u00e4\n" * 30, "main.qml": "Item {}\n" * 20}
    program = tmp_path / "x.so"
    program.write_bytes(compiled(files))
    assert {Path(p).name: x.decode() for p, x in taskbar.resources(program, "Task.qml").items()} == files
    for broken in (compiled({"Other.qml": "Item {}\n" * 20}), b"", b"Task.qml", compiled(files)[:-700]):
        program.write_bytes(broken)
        with pytest.raises(LookupError):
            taskbar.resources(program, "Task.qml")


def kdes_taskbar():
    """KDE's files as far as they matter here: each has the places that taskbar.py changes."""
    files = {name: "import QtQuick\n" + "".join(f"// {i}\n{old}" for i, (old, _) in enumerate(changes)) for name, changes in taskbar.CHANGES.items()}
    declared = " ".join(f"property var {name}\n" for name in sorted(check.used(sorted((LOOK / "taskbar").glob("*.qml")))[0]))
    return files | {name: declared for name in taskbar.OURS} | {
        "ToolTipWindowMouseArea.qml": declared, "PlayerController.qml": 'Text { text: i18nc("a", "b") + i18n("c") + i18ncp("d", "e", "f", 2) + i18nd("x", "y") }', "config.qml": "ConfigModel {}", "main.xml": "<kcfg/>"}


def with_a_taskbar(root):
    program, about = root / taskbar.PROGRAM, root / taskbar.PACKAGE / "metadata.json"
    for path in program, about:
        path.parent.mkdir(parents=True, exist_ok=True)
    program.write_bytes(compiled(kdes_taskbar()))
    about.write_text('{"KPlugin": {"Id": "org.kde.plasma.icontasks"}, "X-Plasma-RootPath": "org.kde.plasma.taskmanager"}')
    taskbar.package(root)
    return about.parent


def test_the_buttons_of_the_bar_are_kdes_with_our_changes(tmp_path):
    words = tmp_path / "usr/share/plasma/plasmoids/org.kde.plasma.kickoff/contents/ui/words.js"
    words.parent.mkdir(parents=True)
    words.write_text("// words\n")
    for _ in range(2):                                       # a second run finds KDE's program as it was
        package = with_a_taskbar(tmp_path)
    ui = package / "contents/ui"
    about = json.loads((package / "metadata.json").read_text())
    assert about["X-Plasma-RootPath"] == "org.tgos.taskbar" and about["KPlugin"]["Id"] == "org.kde.plasma.icontasks", "an account names its part of the bar by KDE's name"
    link = tmp_path / check.TASKBAR[1]
    assert link.is_symlink() and os.readlink(link) == "org.kde.plasma.taskmanager.so", "Plasma takes KDE's types from it"
    for name, changes in taskbar.CHANGES.items():
        now = (ui / name).read_text()
        assert now.startswith("// Changed for TGOS on 20"), "KDE's licenses ask for it"
        assert all(re.sub("^// Changed.*\n", "", taskbar.changed("", new)) in now for _, new in changes if new), name
    for name in taskbar.OURS:
        assert (ui / name).read_text() == (LOOK / "taskbar" / name).read_text()
    kde = '"plasma_applet_org.kde.plasma.taskmanager"'
    assert (ui / "PlayerController.qml").read_text().split("\n", 1)[1] == f'Text {{ text: i18ndc({kde}, "a", "b") + i18nd({kde}, "c") + i18ndcp({kde}, "d", "e", "f", 2) + i18nd("x", "y") }}'
    assert (package / "contents/config/main.xml").is_file() and (package / "contents/config/config.qml").is_file() and (ui / "words.js").read_text() == words.read_text()


@pytest.mark.parametrize("name", taskbar.CHANGES)
def test_the_build_stops_when_kde_has_changed_a_place_that_we_change(name, tmp_path):
    files = kdes_taskbar()
    old = taskbar.CHANGES[name][-1][0]
    files[name] = files[name].replace(old, old.replace(old.strip()[:3], "???", 1))
    (tmp_path / taskbar.PROGRAM).parent.mkdir(parents=True)
    (tmp_path / taskbar.PROGRAM).write_bytes(compiled(files))
    with pytest.raises(SystemExit, match=re.escape(name)):
        taskbar.package(tmp_path)


PROGRAM = "[Desktop Entry]\nName=x\n" + "".join(f"Name[{language}]=x\nGenericName[{language}]=x\n" for language in check.LANGUAGES)            # it has a name in every language


def with_what_a_notice_opens(root):
    """The pages of Settings and of About This PC, the programs, and the lists of KDE's notices that org/tgos/notices/Ways.qml names, where the base has them."""
    ways = (root / check.MODULES / "org/tgos/notices/Ways.qml").read_text()
    for kind, name in set(re.findall(r'"(settings|about|program) ([\w.-]+)"', ways)):
        folder = {"settings": "usr/lib64/qt6/plugins/plasma/kcms/systemsettings", "about": "usr/lib64/qt6/plugins/plasma/kcms/kinfocenter", "program": "usr/share/applications"}[kind]
        if name != "com.heroicgameslauncher.hgl":                # it comes from Flathub, later
            (root / folder).mkdir(parents=True, exist_ok=True)
            file = root / folder / f"{name}.{'desktop' if kind == 'program' else 'so'}"
            file.touch()
            if kind == "program" and not file.stat().st_size:
                file.write_text(PROGRAM)
    (root / "usr/share/knotifications6").mkdir(parents=True, exist_ok=True)
    for name in {line.split()[2] for line in check.nowhere(root) if line.startswith("the notice ")}:
        part, _, kind = name.partition("/")
        with open(root / f"usr/share/knotifications6/{part}.notifyrc", "a") as file:
            file.write(f"[Event/{kind}]\n")


@pytest.fixture
def base(installed, tmp_path):
    """A base that has all that the look relies on, as empty files."""
    root = tmp_path / "base"
    shutil.copytree(installed, root, symlinks=True, ignore=shutil.ignore_patterns("icons"))
    applets, modules = root / check.APPLETS, root / check.MODULES
    text = "".join(p.read_text() for p in [*DRAWN, NEW_BAR])
    runners = re.findall('"([^"]+)"', re.search(r"(?s)\brunners: \[(.*?)\]", (MENU / "contents/ui/main.qml").read_text())[1])
    for path in [*(root / f"usr/share/krunner/dbusplugins/{x}.desktop" if "-runner-" in x else root / f"usr/lib64/qt6/plugins/kf6/krunner/{x}.so" for x in runners), *(applets / f"{x}.so" for x in set(re.findall(r'addWidget\("([\w.]+)"', text)) | {f"org.kde.plasma.{n}" for n in check.REPLACED}),
                 *(modules / x.replace(".", "/") / "qmldir" for x in re.findall(r"(?m)^import (org\.[\w.]+)", text) if not x.startswith("org.tgos.") and x not in ("org.kde.kwin", *check.INSIDE)),
                 *(root / x for x in check.NEEDED.values()),
                 root / "usr/share/fonts/a/AdwaitaSans-Regular.ttf", root / "usr/share/fonts/fira-code/FiraCode-Regular.ttf", root / "usr/share/icons/breeze_cursors/cursors/x",
                 root / check.LOOKS / "org.kde.breeze.desktop/x", root / "usr/lib64/qt6/plugins/org.kde.kdecoration3/org.tgos.frame.so"]:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    (root / "usr/bin").mkdir(parents=True, exist_ok=True)
    for program, words in check.WORDS.items():
        file = Path(os.path.normpath(root / "usr/bin" / program))
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes("\0".join(words[:2]).encode("utf-16le") + "\0".join(words[2:]).encode())
    asked = r"required property \w+ (\w+)|\bauthenticator\.(\w+)"                  # what our pages take from KDE's programs by its name
    (root / check.GREETER).write_text(" ".join(map("".join, re.findall(asked, (root / check.SIGN_IN / "SignIn.qml").read_text()))))
    (root / "usr/libexec/kscreenlocker_greet").write_text(" ".join(map("".join, re.findall(asked, (root / check.MODULES / "org/tgos/signin/Lock.qml").read_text()))))
    (root / check.USER / "plasma-login.service").write_text(f"[Service]\nExecStart=/{check.GREETER}\n")
    (root / check.PEOPLE).parent.mkdir(parents=True, exist_ok=True)
    (root / check.PEOPLE).write_text('<property name="PasswordMode" type="i" access="read">')
    (root / check.GTKCONFIG).parent.mkdir(parents=True, exist_ok=True)
    (root / check.GTKCONFIG).write_bytes(" ".join(re.findall(r"\w+_breeze", (root / check.GTK3).read_text())).encode())
    (root / "usr/bin/yad").write_text(" ".join(re.findall(r"#(yad-[\w-]+)", (root / check.GTK3).read_text())))
    (root / "usr/share/glib-2.0/schemas").mkdir(parents=True, exist_ok=True)
    (root / "usr/share/glib-2.0/schemas/yad.gschema.xml").write_text('<key type="i" name="border">')
    (root / check.MODULES / "QtQuick").mkdir(exist_ok=True)
    qmls = sorted(p for p in DRAWN if check.KWIN not in str(p))
    ways = [p for p in qmls if any(part in str(p) for part in ("signin", "sign-in", "shells"))]
    (root / check.MODULES / "QtQuick/plugins.qmltypes").write_text("\n".join(set().union(*(check.used(some)[0] for some in (qmls, *([p] for p in qmls), ways, [p for p in qmls if p not in ways])))))
    # KDE's programs behind the look's own items, with the pages that are taken out of them, and what a notice can say of itself
    pages = re.findall(r"qrc:\S+/(\w+\.qml)", "".join(p.read_text() for p in (LOOK / "files").rglob("qmldir")))
    for link in (LOOK / "files" / check.APPLETS).glob("org.tgos.*.so"):
        (applets / link.readlink()).write_bytes(" ".join(pages).encode("utf-16be"))
    said = "".join(p.read_text() for p in (modules / "org/tgos/notices").glob("*.qml")) + (SHARE / "plasma/plasmoids/org.kde.plasma.notifications/contents/ui/Popup.qml").read_text()
    (modules / "org/kde/notificationmanager/x.qmltypes").write_text(" ".join(f'"{n[0].upper()}{n[1:]}Role"' for n in set(re.findall(r"\.(\w+)", said))))
    (modules / "org/kde/kirigami/x.qmltypes").write_text(" ".join(p.read_text() for p in (LOOK / "build/style/qml/programs").glob("*.patch")))
    (root / check.GTK / "gtk.css").write_text("@import 'colors.css';\n@import 'kde_window_geometry.css';\n")
    (root / "etc/xdg/plasma-workspace/env/env.sh").write_text("XDG_CONFIG_DIRS=/etc/xdg:/usr/share/kde-settings/kde-profile/default/xdg\n")
    windows = [p for p in (root / check.KWIN).rglob("*") if p.is_file()]
    (root / check.KWINS).write_text("\n".join(['"kwin/tabbox/" "thumbnail_grid" "kwin/outline/plasma/outline.qml" "kwin/effects/" "contents/code/main.js"', *check.used([p for p in windows if p.suffix == ".qml"])[0], *(p.read_text() for p in windows)]))
    for script in (root / check.KWIN / "effects").glob("*/contents/code/main.js"):
        (script.parents[2] / "metadata.json").write_text(json.dumps({"KPlugin": {"Id": script.parents[2].name, "EnabledByDefault": True}, "X-Plasma-API": "javascript"}))
    for language in check.LANGUAGES:
        for name, said in catalogs().items():
            file = root / f"usr/share/locale/{language}/LC_MESSAGES/{name}.mo"
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(said)
    (root / check.OSD / "plasmashell_osd.qmltypes").write_text('exports: ["org.kde.plasma.workspace.osd/OsdWindow 254.0"]')
    (root / check.TIPS / "corebindingsplugin.qmltypes").write_text('exports: ["org.kde.plasma.core/ToolTipArea 2.0"]')
    with_a_taskbar(root)
    # what the menus of a right click know KDE's entries by, and the programs in the menu of the start button
    for file, names in check.MENUS.items():
        (root / file).parent.mkdir(parents=True, exist_ok=True)
        with (root / file).open("ab") as program:                # the desktop's own program is among them, and other checks read it too
            program.write("".join(f"\0\0{name}\0" for name in names.split()).encode())
    (root / check.KRUNNER).parent.mkdir(parents=True, exist_ok=True)
    (root / check.KRUNNER).write_text("[D-BUS Service]\n")
    for opener in check.OPENERS:
        (root / opener).parent.mkdir(parents=True, exist_ok=True)
        (root / opener).write_text("#!/bin/sh\n")
    (root / check.TASKBAR[0] / "contents/config/main.xml").write_text('<kcfg><entry name="launchers" type="StringList"><default>preferred://browser</default></entry></kcfg>')
    layer = root / check.PACKAGES / "org.kde.desktopcontainment/contents/ui/FolderViewLayer.qml"
    layer.parent.mkdir(parents=True, exist_ok=True)
    layer.write_text("import org.tgos.menus")
    for name in re.findall(r"the program ([\w.-]+), for the menu of the start button", "\n".join(check.right_click(root))):
        (root / f"usr/share/applications/{name}.desktop").write_text(PROGRAM)
    with_what_a_notice_opens(root)
    return root


@pytest.mark.parametrize("file, old, new, said", [
    ("usr/libexec/plasma-login-greeter", "needsPassword", "needsASecret", '"needsPassword" in usr/libexec/plasma-login-greeter, for SignIn.qml'),
    ("usr/libexec/kscreenlocker_greet", "respond", "answers", '"respond" in usr/libexec/kscreenlocker_greet, for Lock.qml'),
    ("usr/lib/systemd/user/plasma-login.service", "-greeter", "-greeter --theme x", "a sign-in page's service that starts /usr/libexec/plasma-login-greeter and nothing more"),
    ("usr/share/plasma/shells/org.kde.plasma.desktop/contents/logout/KDE.qml", "", "    signal hibernateRequested()\n", "the wish hibernateRequested in our page for restarting"),
], ids=["a person without a word", "the lock's answer", "another start", "a new wish"])
def test_the_build_stops_when_kde_renames_what_the_ways_in_need(base, file, old, new, said):
    """The page stands then, and does nothing: no way in, or no way to shut down."""
    text = (base / file).read_text()
    assert old in text
    (base / file).write_text(text.replace(old, new) if old else text + new)
    assert [one for one in check.after(base) if said in one]


def test_the_boxes_of_scripts_are_found_by_the_names_of_their_program(base):
    """yad names its window itself, and the theme finds the main button by it. A base without yad has nothing to look for."""
    assert '"yad-dialog-window" in yad' not in check.after(base)
    (base / "usr/bin/yad").write_text("yad-list-widget")
    (base / "usr/share/glib-2.0/schemas/yad.gschema.xml").write_text("")
    assert {'"yad-dialog-window" in yad', "the setting border of yad"} <= set(check.after(base))
    (base / "usr/bin/yad").unlink()
    assert not [one for one in check.after(base) if "yad" in one]


def test_the_build_stops_when_a_file_cannot_be_copied(tmp_path):
    (tmp_path / "usr/lib64/qt6/qml/org/tgos").mkdir(parents=True)
    (tmp_path / "usr/lib64/qt6/qml/org/tgos/look").write_text("a file where the folder should be")
    assert subprocess.run(["bash", LOOK / "install.sh", tmp_path], capture_output=True).returncode


def test_the_build_stops_when_a_base_lacks_what_the_look_relies_on(base):
    assert check.after(base) == []
    needed = [p for p in base.rglob("*") if p.is_file() and not p.stat().st_size and p.parent != base / check.APPLETS and p.suffix != ".disabled"]
    assert len(needed) > 25
    for path in needed:
        path.unlink()
        assert len(check.after(base)) == 1, path
        path.touch()
    known = (base / check.PEOPLE).read_text()
    (base / check.PEOPLE).write_text(known.replace("PasswordMode", "Password"))
    assert "PasswordMode" in " ".join(check.after(base)), "the sign-in page would no longer know who has no password"
    (base / check.PEOPLE).write_text(known)
    behind = [base / check.APPLETS / p.readlink() for p in (LOOK / "files" / check.APPLETS).glob("org.tgos.*.so")]
    assert len(behind) > 1
    for path in behind:
        path.rename(base / "away")
        assert path.stem in " ".join(check.after(base))
        (base / "away").rename(path)
    for name in "usr/share/color-schemes/TGOSLight.colors", "usr/share/wallpapers/TGOS/metadata.json", "usr/share/plasma/desktoptheme/tgos/metadata.json":
        (base / name).rename(base / "away")
        assert check.after(base), name
        (base / "away").rename(base / name)
    start = (base / "usr/bin/startplasma-wayland").read_bytes()
    (base / "usr/bin/startplasma-wayland").write_bytes(start.replace(b"/package", b"/other"))
    assert len(check.after(base)) == 1
    (base / check.OSD / "qmldir").write_text("prefer :/qt/qml/org/kde/plasma/workspace/osd/\n")
    assert len(check.after(base)) == 2, "KDE's own message would come"
    (base / check.GTK / "gtk.css").write_text("@import 'colors.css';\n")
    assert len(check.after(base)) == 3, "programs made with GTK 4 would keep their own gray"
    done = subprocess.run([sys.executable, "-I", "-B", LOOK / "check.py", "after", base], capture_output=True, text=True)
    assert done.returncode == 1 and '"/package" in startplasma-wayland' in done.stderr


@pytest.mark.parametrize("name", ["RunnerModel", "showPowerSession", "runners", "PreferredDevice", "brightnessMax", "connectionActivationFailed", "canReboot", "ConnectionState"])
def test_the_build_stops_when_kde_has_renamed_something_that_our_files_use(name, base):
    """QML refuses the whole file then: the start button or the status panel would be missing, and nothing else would say so before somebody logs in."""
    types = base / check.MODULES / "QtQuick/plugins.qmltypes"
    types.write_text(re.sub(rf"\b{name}\b", name + "2", types.read_text()))
    if name == "ConnectionState":
        assert check.after(base) == [], "a role of a model: no list says which ones there are"
    else:
        assert check.after(base) == [f'"{name}", which our QML files use and no module of KDE has']


def test_the_build_stops_when_kde_has_no_words_for_a_text_that_we_borrow(base):
    """The desktop would say it in English, whatever language somebody reads, and nothing else would tell."""
    name, language = "plasma_applet_org.kde.plasma.battery", "de"
    file = base / f"usr/share/locale/{language}/LC_MESSAGES/{name}.mo"
    file.write_bytes(file.read_bytes().replace(b"\0Power Management", b"\0Power management"))
    assert check.after(base) == ['"Power Management" of plasma_applet_org.kde.plasma.battery in de']
    file.unlink()
    assert len(check.after(base)) >= 5, "a catalog that has gone"


def test_a_text_that_is_only_compared_may_lack_a_language_and_not_all(base):
    """KDE's "Unknown error type" has no words in Portuguese. Nobody reads ours: it is compared with KDE's own line, which is English there too."""
    name = "plasma_applet_org.kde.plasma.devicenotifier"
    def forget(language):
        file = base / f"usr/share/locale/{language}/LC_MESSAGES/{name}.mo"
        file.write_bytes(file.read_bytes().replace(b"\0Unknown error type", b"\0Unknown error kind"))
    forget("pt")
    assert check.after(base) == []
    for language in check.LANGUAGES:
        forget(language)
    assert check.after(base) == [f'"Unknown error type" of {name} in {language}' for language in check.LANGUAGES], "KDE has changed it, and the comparison finds nothing anymore"


def test_our_own_words_stand_where_kde_has_none(base):
    """Say.it() is around exactly the texts that Say.qml has words for."""
    every = sorted(LOOK.rglob("*.qml"))
    asked = {text for f in every for text in re.findall(r'Say\.it\(i18nd\w?\([^()]*"([^"]+)"\)\)', f.read_text())}
    ours = {lang: set(re.findall(r'"([^"]+)": "', words)) for lang, words in re.findall(r'(?s)"(\w+)": \{(.*?)\}', (PARTS / "Say.qml").read_text())}
    assert set(ours) <= set(check.LANGUAGES) and set.union(*ours.values()) == asked
    everything = {(context, text): name for name, context, text in check.borrowed(every)}
    for lang, texts in ours.items():
        for (context, text), name in everything.items():
            if text in texts:
                file = base / f"usr/share/locale/{lang}/LC_MESSAGES/{name}.mo"
                file.write_bytes(file.read_bytes().replace(text.encode() + b"\0", b"#" * len(text.encode()) + b"\0"))
    assert check.after(base) == []


def test_a_page_of_settings_gets_a_tile_in_the_start_menu_and_a_program_keeps_its_own():
    entry = (LOOK / "files/usr/share/plasma/plasmoids/org.kde.plasma.kickoff/contents/ui/Entry.qml").read_text()
    line = re.compile(re.search(r"property bool line: .*?&& /(.*)/\.test\(", entry)[1])
    spec = importlib.util.spec_from_file_location("icons", LOOK / "draw/icons.py")
    drawn = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(drawn)
    assert not [name for names in (*drawn.APPS.values(), *drawn.FOLDERS.values()) for name in names.split() if line.match(name)]
    assert all(line.match(name) for name in ("preferences-desktop-display-randr", "preferences-system-network", "network-wireless-hotspot", "input-keyboard", "system-log-out"))
    assert not [name for name in ("steam", "waydroid", "org.mozilla.firefox", "application-x-executable") if line.match(name)]
    tile = (PARTS / "Tile.qml").read_text()
    assert tuple(re.findall(r'position: [01]; color: "(#\w{6})"', tile)) == drawn.TILES["settings"][:2], "the same gray as the tile of Settings, in light and dark"


def test_enter_in_the_start_menu_runs_no_command():
    """"display" is a program of ImageMagick's too, and "reboot" would restart the PC without a question."""
    runners = re.search(r"(?s)\brunners: \[(.*?)\]", (MENU / "contents/ui/main.qml").read_text())[1]
    assert "krunner_services" in runners and "krunner_systemsettings" in runners and "shell" not in runners and "kill" not in runners


def test_what_a_second_review_found_in_the_status_panel_stays_repaired():
    """Each of these was seen in a running plasmashell (evidence/the-look): there is no way to run it in the unit tests."""
    panel, look = SHARE / "plasma/plasmoids/org.kde.plasma.volume/contents/ui", LOOK / "files/usr/lib64/qt6/qml/org"
    text = {f.name: f.read_text() for f in [*panel.glob("*.qml"), look / "tgos/look/Slide.qml", look / "kde/plasma/workspace/osd/Osd.qml"]}
    assert not [n for n, x in text.items() if re.search(r"\bListView \{", x)], "it takes the arrow keys, and throws away a line that somebody is typing into"
    assert "onValueChanged: Qt.callLater(heard)" in text["Slide.qml"], "a program that is turned down from above 100% was set to 100%"
    assert int(re.search(r"maximumLineCount: (\d+)", text["Osd.qml"])[1]) > 2, "the brightness comes with a line for each screen"
    assert "root.expanded }" not in text["main.qml"] and "onOpenedChanged: show(opened)" in text["main.qml"], "on the desktop the panel always counts as expanded"


def test_whoever_chooses_other_icons_keeps_the_start_button(installed, base):
    assert "currentColor" in (installed / "usr/share/icons/hicolor/scalable/places/tgos-start.svg").read_text()
    name = "network-bluetooth-inactive-symbolic.svg"
    for theme in "TGOS/lines", "breeze/status":
        (base / "usr/share/icons" / theme / "22").mkdir(parents=True)
        (base / "usr/share/icons" / theme / "22" / name).touch()
    assert check.after(base) == []
    (base / "usr/share/icons/breeze/status/22" / name).unlink()
    assert len(check.after(base)) == 1, "a picture that only TGOS's own icons have leaves a hole in other ones"


def test_the_build_stops_when_a_part_that_the_look_replaces_has_another_name(base, monkeypatch):
    assert check.before(base) == [], "the look is there already, as in a second run"
    shutil.rmtree(base / check.PACKAGES / "org.kde.plasma.volume")
    (base / GTK_FILE).write_bytes(BAZZITES)
    assert len(check.before(base)) == 1, "a file of Bazzite's that accounts would keep"
    monkeypatch.setattr(check, "GEOMETRY", hashlib.sha256(BAZZITES).hexdigest())
    assert check.before(base) == []
    (base / check.APPLETS / "org.kde.plasma.networkmanagement.so").rename(base / check.APPLETS / "org.kde.plasma.networks.so")
    assert len(check.before(base)) == 1
    assert subprocess.run([sys.executable, "-I", "-B", LOOK / "check.py", "before", base], capture_output=True).returncode == 1
    assert subprocess.run([sys.executable, "-I", "-B", LOOK / "check.py", "before", base / "usr"], capture_output=True).returncode == 0, "no Plasma there"


def test_what_the_looks_defaults_say(installed):
    """Plasma writes what a look says into the account and never takes a line back: to leave one out would leave it in every account that has it, so write the base's own value there instead,
    or take it out of the account in tgos-look.sh, as with the frame of windows. It also deletes a person's own choice of each of these at every change between light and dark: the letters, the pointer,
    the frames and their width must not come in (UI-01)."""
    said = configparser.ConfigParser(interpolation=None, delimiters="=", default_section=None)
    said.optionxform = str
    said.read(installed / "usr/share/plasma/look-and-feel" / NAMES[0] / "contents/defaults")
    assert {f"{group} {key}" for group in said.sections() for key in said[group]} == {
        "kdeglobals][KDE widgetStyle", "kdeglobals][General ColorScheme", "kdeglobals][Icons Theme", "plasmarc][Theme name", "Wallpaper Image",
        "kwinrc][DesktopSwitcher LayoutName", "ksplashrc][KSplash Theme"}


def test_nothing_outside_the_folder_needs_the_look():
    """A version without the look is a build without the folder."""
    repo = LOOK.parent.parent
    said = subprocess.run(["grep", "-rlE", r"org\.tgos\.(dark|light)|look-for-this-account|TGOSDark|TGOSLight", "image", "packaging", "src", "data"], cwd=repo, capture_output=True, text=True).stdout.split()
    assert [f for f in said if not f.startswith("packaging/look/") and "__pycache__" not in f] == []


# -- an account from before the look ----------------------------------------------------------------------------------------------------------------------

NEW_BAR = SHARE / "plasma/layout-templates/org.tgos.bar/contents/layout.js"


def test_the_bar_can_be_put_back_by_hand():
    """Add Panel lists the templates of this folder; the look's own arrangement is made of the same one."""
    about = json.loads((NEW_BAR.parent.parent / "metadata.json").read_text())
    assert about["KPlugin"]["Id"] == NEW_BAR.parent.parent.name and about["X-Plasma-ContainmentCategories"] == ["panel"] and about["X-Plasma-Shell"] == "plasmashell"
    for look in NAMES:
        assert f'loadTemplate("{about["KPlugin"]["Id"]}");' in (LOOKS / look / "contents/layouts/org.kde.plasma.desktop-layout.js").read_text()


MENU_KEYS = """[ActionPlugins][0]
MiddleButton;NoModifier=org.kde.paste
RightButton;NoModifier=org.kde.contextmenu

[ActionPlugins][0][RightButton;NoModifier]
_lock_screen=false
_logout=false

"""


def panel(parts, order=None, location=4, number=2):
    text = f"[Containments][{number}]\nformfactor=2\nlocation={location}\nplugin=org.kde.panel\n\n"
    for n, kind in parts.items():
        text += f"[Containments][{number}][Applets][{n}]\nimmutability=1\nplugin=org.kde.plasma.{kind}\n\n"
    if order:
        text += f"[Containments][{number}][General]\nAppletOrder={';'.join(map(str, order))}\n\n"
    return text


BASE = {3: "kickoff", 4: "pager", 5: "icontasks", 6: "marginsseparator", 7: "systemtray", 23: "digitalclock", 24: "showdesktop"}
PINS = "[Containments][2][Applets][5][Configuration][General]\nlaunchers=applications:steam.desktop,preferred://filemanager\n\n"
INSIDE = "[Containments][2][Applets][7][Applets][31]\nplugin=org.kde.plasma.clipboard\n\n"
DESKTOP = "[Containments][1]\nplugin=org.kde.plasma.folder\n\n[Containments][1][Wallpaper][org.kde.image][General]\nImage={}\n\n"
SHELL = "[PlasmaViews][Panel 2][Defaults]\nthickness=46\n"


@pytest.fixture(autouse=True)
def language(monkeypatch):
    for name in ("LC_ALL", "LC_TIME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("LANG", "en_US.UTF-8")


def begin(config):
    """The system's own settings are those of a version with the look."""
    (config / "xdg").mkdir(exist_ok=True)
    (config / "xdg/kdeglobals").write_text("[KDE]\nLookAndFeelPackage=org.tgos.dark.desktop\n")
    return account.main(config, config / "xdg")


def start(tmp_path, text, shell=SHELL, mine=None):
    files = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc", tmp_path / "plasmashellrc"
    files[0].write_text(text)
    if shell is not None:
        files[1].write_text(shell)
    if mine is not None:
        (tmp_path / "kdeglobals").write_text(mine)
    begin(tmp_path)
    return tuple(account.Settings(f.read_text() if f.exists() else "") for f in files)


def bar(desktop, number=2):
    order = desktop.get(f"[Containments][{number}][General]", "AppletOrder").split(";")
    return [desktop.get(f"[Containments][{number}][Applets][{n}]", "plugin").rsplit(".", 1)[-1] for n in order]


def test_the_panel_of_an_old_account_becomes_the_floating_bar(tmp_path):
    desktop, shell = start(tmp_path, DESKTOP.format("/usr/share/wallpapers/convergence.jxl") + panel(BASE) + PINS + INSIDE)
    assert bar(desktop) == ["kickoff", "pager", "panelspacer", "icontasks", "panelspacer", "systemtray", "volume", "digitalclock"]
    assert desktop.get("[Containments][2][Applets][5][Configuration][General]", "launchers") == "applications:steam.desktop,preferred://filemanager"
    assert desktop.get("[Containments][2][Applets][7][Applets][31]", "plugin") == "org.kde.plasma.clipboard"
    assert desktop.get("[Containments][1][Wallpaper][org.kde.image][General]", "Image") == account.NEW_PICTURE and (SHARE / "wallpapers/TGOS").is_dir()
    assert desktop.get("[Containments][2][Applets][23][Configuration][Appearance]", "customDateFormat") == "ddd MMM d"
    assert (shell.get("[PlasmaViews][Panel 2]", "floating"), shell.get("[PlasmaViews][Panel 2][Defaults]", "thickness")) == ("1", "52")
    numbers = re.findall(r"^\[Containments\]\[2\]\[Applets\]\[(\d+)\]$", desktop.text(), re.M)
    assert len(numbers) == len(set(numbers)) and {"32", "33", "34"} <= set(numbers), "a number that is taken inside the tray is not given twice"
    kept = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc.before-tgos-look"
    assert "showdesktop" in kept.read_text() and "showdesktop" not in desktop.text()


def test_the_bar_of_the_old_account_is_the_bar_of_a_new_one(tmp_path):
    """The two are written in two places."""
    script = NEW_BAR.read_text()
    new = [m for m in re.findall(r'bar\.addWidget\("org\.kde\.plasma\.(\w+)"\)', script) if m != "kimpanel"]
    desktop, shell = start(tmp_path, panel(BASE))
    assert bar(desktop) == new
    face = "[Containments][2][Applets][23][Configuration][Appearance]"
    for key, value in re.findall(r'clock\.writeConfig\("(\w+)", ("?[\w ]+"?)\)', script):
        want = {"dateDisplayFormat": "BesideTime"}.get(key, value.strip('"'))
        assert desktop.get(face, key) == want, key
    assert [tuple(x) for x in json.loads(re.search(r"const dates = (.*);", script)[1])] == list(account.DATES)
    for text in script, (LOOK / "files/usr/libexec/tgos/look-for-this-account").read_text():
        assert re.search(r'"fontWeight"(, |: ")400', text), "without it Plasma draws the clock with the thinnest letters"
    assert re.search(r"bar\.height = (\d+);", script)[1] == shell.get("[PlasmaViews][Panel 2][Defaults]", "thickness")


def without(*gone):
    return {n: k for n, k in BASE.items() if k not in gone}


@pytest.mark.parametrize("what, text", [
    ("a panel at the top", panel(BASE, location=3)), ("a panel at the side", panel(BASE, location=5)),
    ("a panel with a spacer", panel({**BASE, 30: "panelspacer"})), ("a spacer from KDE's store", panel(BASE).replace("plasma.marginsseparator", "plasma.x").replace("org.kde.plasma.x", "luisbocanegra.panelspacer.extended")),
    ("no start button", panel(without("kickoff"))), ("no program list", panel(without("icontasks"))), ("the start button at the right", panel(BASE, order=[5, 3, 7, 23])),
    ("two program lists", panel({**BASE, 30: "taskmanager"})),
])
def test_what_a_person_arranged_stays(what, text, tmp_path):
    """The bar gets the status panel beside its tray, because the tray's signs for the network and the sound are not in this version. Nothing else changes."""
    before = account.Settings(text)
    desktop, shell = start(tmp_path, text)
    kinds = bar(desktop)
    assert kinds[kinds.index("systemtray") + 1] == "volume" and kinds.count("volume") == 1
    _, order = account.Panels(before).parts("2")
    assert [k for k in kinds if k != "volume"] == [before.get(f"[Containments][2][Applets][{n}]", "plugin").rsplit(".", 1)[-1] for n in order]
    assert shell.text() == SHELL and not (tmp_path / "plasmashellrc.before-tgos-look").exists()


def test_a_bar_without_a_tray_keeps_a_place_for_the_network(tmp_path):
    """Its owner put KDE's signs for the network and the battery into the bar one by one. Without them and without a tray nothing would be left to choose a network with."""
    parts = {n: k for n, k in BASE.items() if k != "systemtray"}
    desktop, _ = start(tmp_path, panel({**parts, 30: "networkmanagement", 31: "battery", 32: "panelspacer"}, order=[3, 5, 32, 30, 31]))
    kinds = bar(desktop)
    assert kinds.count("volume") == 1 and kinds.index("volume") == 3 and not {"networkmanagement", "battery"} & set(kinds)
    assert not account.without_the_gone(desktop), "once"


@pytest.mark.parametrize("kind", ["networkmanagement", "bluetooth", "battery", "brightness"])
def test_a_part_that_the_status_panel_replaces_leaves_no_empty_square(kind, tmp_path):
    """Inside the tray KDE leaves it out by itself, and takes it back in a version without the look."""
    inside = f"[Containments][60]\nplugin=org.kde.plasma.private.systemtray\n\n[Containments][60][Applets][61]\nplugin=org.kde.plasma.{kind}\n\n"
    lying = f"[Containments][1][Applets][62]\nplugin=org.kde.plasma.{kind}\n\n[Containments][1][Applets][62][Configuration]\nPreloadWeight=0\n\n[Containments][1][Applets][6]\nplugin=org.kde.plasma.notes\n\n"
    text = DESKTOP.format("/x.png") + lying + panel({**BASE, 30: kind, 31: "panelspacer"}, order=[3, 30, 5, 31, 7, 23]) + inside
    desktop, _ = start(tmp_path, text)
    assert bar(desktop) == ["kickoff", "icontasks", "panelspacer", "systemtray", "volume", "digitalclock", "pager", "marginsseparator", "showdesktop"]
    left = [head for head, _ in desktop.groups if desktop.get(head, "plugin") == f"org.kde.plasma.{kind}"]
    assert left == ["[Containments][60][Applets][61]"] and "PreloadWeight" not in desktop.text() and "org.kde.plasma.notes" in desktop.text()
    assert not account.without_the_gone(desktop), "once"


def test_the_parts_that_go_are_the_same_everywhere():
    listed = re.search(r"(?m)^for kde in (.*); do$", (LOOK / "install.sh").read_text())[1].split()
    assert set(listed) == set(check.REPLACED) == {k.rsplit(".", 1)[1] for k in account.GONE} | {"kickoff", "volume"}


def test_every_panel_with_a_tray_gets_the_status_panel(tmp_path):
    desktop, shell = start(tmp_path, panel(BASE) + panel({40: "systemtray", 41: "digitalclock"}, number=39, location=3) + panel({50: "digitalclock"}, number=49, location=3)
                           + panel({60: "systemtray", 61: "volume"}, number=59, location=3))
    assert [bar(desktop, n) for n in (39, 59)] == [["systemtray", "volume", "digitalclock"], [""]] and bar(desktop)[5:7] == ["volume", "digitalclock"] and shell.text() == SHELL
    numbers = re.findall(r"^\[Containments\]\[\d+\]\[Applets\]\[(\d+)\]$", desktop.text(), re.M)
    assert len(numbers) == len(set(numbers))


@pytest.mark.parametrize("what, text", [
    ("no tray", MENU_KEYS + panel(without("systemtray", "icontasks"))), ("no panel", MENU_KEYS + DESKTOP.format("/usr/share/wallpapers/Next/")), ("not a settings file", "\0\1 [ = ]\n[Containments\n=\n"),
    ("a lock on the whole file", "[$i]\n" + panel(BASE)), ("a lock on the panel", panel(BASE).replace("[Containments][2]\n", "[Containments][2][$i]\n")),
    ("a lock on the order", panel(BASE, order=list(BASE)).replace("AppletOrder=", "AppletOrder[$i]=")), ("one group twice", panel(BASE, order=list(BASE)) + "[Containments][2][General]\nAppletOrder=23;3\n"),
])
def test_nothing_is_written_where_nothing_changes_or_nothing_may(what, text, tmp_path):
    start(tmp_path, text)
    assert (tmp_path / "plasma-org.kde.plasma.desktop-appletsrc").read_text() == text and (tmp_path / "plasmashellrc").read_text() == SHELL
    assert sorted(p.name for p in tmp_path.iterdir()) == ["plasma-org.kde.plasma.desktop-appletsrc", "plasmashellrc", "xdg"]


@pytest.mark.parametrize("name", ["plasma-org.kde.plasma.desktop-appletsrc", "plasmashellrc"])
def test_a_file_that_is_read_only_locks_the_arrangement(name, tmp_path, monkeypatch):
    monkeypatch.setattr(account.os, "access", lambda path, how: Path(path).name != name)       # root may write everywhere, and the tests run as root in places
    desktop, _ = start(tmp_path, panel(BASE))
    assert desktop.text() == panel(BASE)


def test_an_account_with_another_look_keeps_its_bar_and_its_picture(tmp_path):
    text = DESKTOP.format("/usr/share/wallpapers/convergence.jxl") + panel(BASE)
    desktop, shell = start(tmp_path, text, mine="[KDE]\nLookAndFeelPackage=org.kde.breezedark.desktop\n")
    assert bar(desktop) == ["kickoff", "pager", "icontasks", "marginsseparator", "systemtray", "volume", "digitalclock", "showdesktop"] and "convergence" in desktop.text() and shell.text() == SHELL


@pytest.mark.parametrize("mine, light, dark", [
    ("LookAndFeelPackage=org.kde.breeze.desktop\nAutomaticLookAndFeel=true", "org.kde.breeze.desktop", "org.kde.breezedark.desktop"),
    ("LookAndFeelPackage=org.kde.breezedark.desktop\nAutomaticLookAndFeel=true\nDefaultLightLookAndFeel=x", "x", "org.kde.breezedark.desktop"),
    ("LookAndFeelPackage=org.kde.breeze.desktop", "", ""), ("AutomaticLookAndFeel=true", "", ""),
])
def test_an_account_that_changes_between_breeze_light_and_dark_goes_on_with_them(mine, light, dark, tmp_path):
    start(tmp_path, panel(BASE), mine=f"[KDE]\n{mine}\n")
    now = account.Settings((tmp_path / "kdeglobals").read_text())
    assert (now.get("[KDE]", "DefaultLightLookAndFeel"), now.get("[KDE]", "DefaultDarkLookAndFeel")) == (light, dark)


def test_settings_of_kwin_that_nobody_can_read_do_not_cost_the_bar(tmp_path, monkeypatch):
    """After a command with root's rights the file can be root's alone."""
    (tmp_path / "kwinrc").write_text("[TabBox]\nShowTabBox=false\n")
    allowed, read = os.access, Path.read_bytes
    monkeypatch.setattr(account.os, "access", lambda f, how: Path(f).name != "kwinrc" and allowed(f, how))

    def denied(self):
        if self.name == "kwinrc":
            raise PermissionError(self)
        return read(self)
    monkeypatch.setattr(Path, "read_bytes", denied)
    desktop, _ = start(tmp_path, panel(BASE))
    assert "panelspacer" in bar(desktop) and (tmp_path / "kwinrc").read_text() == "[TabBox]\nShowTabBox=false\n"


@pytest.mark.parametrize("before, after", [
    ("[TabBox]\nShowTabBox=false\n", "[TabBox]\nShowTabBox=false\nHighlightWindows=true\n"),
    ("[Windows]\nA=1\n\n[TabBoxAlternative]\nShowTabBox=false\nLayoutName=x\n", "[Windows]\nA=1\n\n[TabBoxAlternative]\nShowTabBox=false\nLayoutName=x\nHighlightWindows=true\n"),
    ("[TabBox]\nShowTabBox=false\nHighlightWindows=false\n", None), ("[TabBox]\nShowTabBox=true\n", None), ("[TabBox]\nLayoutName=compact\n", None),
    ("[TabBox]\nShowTabBox[$i]=false\n", None), ("[TabBox]\nShowTabBox=false\n\n[TabBox]\nLayoutName=x\n", None), (None, None)])
def test_alt_tab_without_a_list_still_shows_the_choice(before, after, tmp_path):
    """KWin shows it in the windows unless told otherwise, and the look tells it otherwise, because its own pictures show it."""
    if before is not None:
        (tmp_path / "kwinrc").write_text(before)
    start(tmp_path, panel(BASE))
    kept = tmp_path / "kwinrc.before-tgos-look"
    assert ((tmp_path / "kwinrc").read_text() if before is not None else None) == (after or before) and (kept.read_text() if kept.exists() else None) == (before if after else None)


def test_parts_that_a_person_added_keep_their_side(tmp_path):
    desktop, _ = start(tmp_path, panel({**BASE, 40: "weather", 41: "trash"}, order=[3, 40, 4, 5, 6, 41, 7, 23, 24, 99]))
    assert bar(desktop) == ["kickoff", "weather", "pager", "panelspacer", "icontasks", "panelspacer", "trash", "systemtray", "volume", "digitalclock"]


@pytest.mark.parametrize("order, more, kept", [
    ([3, 24, 4, 5, 6, 7, 23], "", ["kickoff", "showdesktop", "pager", "panelspacer", "icontasks", "panelspacer", "systemtray", "volume", "digitalclock"]),
    ([3, 4, 5, 7, 6, 23, 24], "", ["kickoff", "pager", "panelspacer", "icontasks", "panelspacer", "systemtray", "volume", "marginsseparator", "digitalclock"]),
    ([3, 4, 5, 6, 7, 23, 24], "[Containments][2][Applets][24][Shortcuts]\nglobal=Meta+Y\n", ["kickoff", "pager", "panelspacer", "icontasks", "panelspacer", "systemtray", "volume", "digitalclock", "showdesktop"]),
])
def test_a_part_that_a_person_moved_or_gave_a_shortcut_stays(order, more, kept, tmp_path):
    desktop, _ = start(tmp_path, panel(BASE, order=order) + more)
    assert bar(desktop) == kept and (not more or "Meta+Y" in desktop.text())


@pytest.mark.parametrize("parts, order", [
    ({**BASE, 40: "volume"}, ["kickoff", "volume", "pager", "panelspacer", "icontasks", "panelspacer", "systemtray", "digitalclock"]),
    ({n: k for n, k in BASE.items() if k != "systemtray"}, ["kickoff", "pager", "panelspacer", "icontasks", "panelspacer", "volume", "digitalclock"]),
    ({3: "kickoff", 5: "icontasks"}, ["kickoff", "panelspacer", "icontasks", "panelspacer", "volume"]),
])
def test_there_is_one_status_panel_beside_the_tray_or_the_clock(parts, order, tmp_path):
    desktop, _ = start(tmp_path, panel(parts, order=[3, 40, 4, 5, 6, 7, 23, 24]))
    assert bar(desktop) == order


FLOATS = {"floating": "1", "alignment": "132", "panelLengthMode": "0"}


@pytest.mark.parametrize("points, view, height, now", [
    (None, {}, "", "52"), (None, {}, "46", "52"), (None, {}, "44", "52"), ("10", FLOATS, "46", "52"), ("18", {}, "80", "80"), ("16", {}, "66", "66"), ("8", {}, "36", "52"), ("no size", {}, "46", "52"),
    (None, {}, "80", None), (None, {}, "32", None), (None, {}, "60", None), ("18", {}, "46", None), (None, {}, "x", None), ("18", {}, "\u00b2", None),
    (None, {"floating": "0"}, "46", None), (None, {"alignment": "1"}, "46", None), (None, {"panelLengthMode": "1"}, "46", None), (None, {"panelLengthMode": "2", "minLength": "612", "maxLength": "612"}, "46", None),
])
def test_a_height_a_length_or_a_place_that_was_chosen_stays(points, view, height, now, tmp_path):
    """KDE's own height follows the size of the letters. NOW: the height of the floating bar, or None where the bar isn't touched."""
    text = "[PlasmaViews][Panel 2]\n" + "".join(f"{k}={v}\n" for k, v in view.items()) + "\n[PlasmaViews][Panel 2][Defaults]\n" + (f"thickness={height}\n" if height else "")
    desktop, shell = start(tmp_path, panel(BASE), shell=text, mine=f"[General]\nfont=Noto Sans,{points},-1,5\n" if points else None)
    if now is None:
        assert shell.text() == text and "panelspacer" not in bar(desktop)
    else:
        assert {k: shell.get("[PlasmaViews][Panel 2]", k) for k in FLOATS} == FLOATS and shell.get("[PlasmaViews][Panel 2][Defaults]", "thickness") == now and "panelspacer" in bar(desktop)


def test_somebody_who_reads_large_letters_keeps_a_large_clock(tmp_path):
    face = "[Containments][2][Applets][23][Configuration][Appearance]"
    desktop, _ = start(tmp_path, panel(BASE), shell="", mine="[General]\nfont=Noto Sans,18\n")
    assert (desktop.get(face, "dateDisplayFormat"), desktop.get(face, "customDateFormat"), desktop.get(face, "autoFontAndSize"), desktop.get(face, "fontSize")) == ("BesideTime", "ddd MMM d", "", "")


@pytest.mark.parametrize("image, stays", [
    ("file:///usr/share/wallpapers/convergence.jxl", False), ("/usr/share/backgrounds/default.jxl", False), ("file:///usr/share/backgrounds/default-dark.jxl", False),
    ("/var/home/x/Pictures/convergence.jxl", True), ("/usr/share/wallpapers/Next/", True), ("/usr/share/wallpapers/convergence/mine/a.png", True),
])
def test_only_a_picture_of_the_system_is_replaced(image, stays, tmp_path):
    desktop, _ = start(tmp_path, DESKTOP.format(image))
    assert (desktop.get("[Containments][1][Wallpaper][org.kde.image][General]", "Image") == image) == stays


def test_a_clock_that_a_person_changed_stays(tmp_path):
    mine = "[Containments][2][Applets][23][Configuration][Appearance]\nfontFamily=Mine\n\n"
    desktop, _ = start(tmp_path, panel(BASE) + mine)
    assert bar(desktop)[2] == "panelspacer" and desktop.get(mine.split("\n")[0], "fontFamily") == "Mine" and not desktop.get(mine.split("\n")[0], "dateFormat")


@pytest.mark.parametrize("chosen, system, form", [
    ("", "de_DE.UTF-8", "ddd d MMM"), ("", "en_GB.UTF-8", "ddd d MMM"), ("", "ja_JP.UTF-8", "M月d日(ddd)"), ("", "zh_TW.UTF-8", "M月d日 ddd"), ("", "ko_KR.UTF-8", "M월 d일 (ddd)"), ("", "hu_HU", "MMM d., ddd"),
    ("", "", "ddd d MMM"), ("LANG=de_DE.UTF-8", "en_US.UTF-8", "ddd d MMM"), ("LANG=de_DE.UTF-8\nLC_TIME=en_US.UTF-8", "ja_JP.UTF-8", "ddd MMM d"),
])
def test_the_date_is_written_as_the_language_does_it(chosen, system, form, tmp_path, monkeypatch):
    """CHOSEN: in System Settings, which counts before the system's language."""
    monkeypatch.setenv("LANG", system)
    if chosen:
        (tmp_path / "plasma-localerc").write_text(f"[Formats]\n{chosen}\n")
    desktop, _ = start(tmp_path, panel(BASE))
    assert desktop.get("[Containments][2][Applets][23][Configuration][Appearance]", "customDateFormat") == form


def test_an_account_without_settings_of_the_shell_gets_them(tmp_path):
    _, shell = start(tmp_path, panel(BASE), shell=None)
    assert shell.get("[PlasmaViews][Panel 2]", "floating") == "1" and not (tmp_path / "plasmashellrc.before-tgos-look").exists()


def test_names_that_are_no_text_stay_as_they_are(tmp_path):
    raw = panel(BASE).encode() + b"[Containments][2][Applets][5][Configuration][General]\nlaunchers=file:///a\xff\xfeb.desktop\n"
    (tmp_path / "plasma-org.kde.plasma.desktop-appletsrc").write_bytes(raw)
    begin(tmp_path)
    assert b"launchers=file:///a\xff\xfeb.desktop\n" in (tmp_path / "plasma-org.kde.plasma.desktop-appletsrc").read_bytes()


def test_only_a_line_end_ends_a_line(tmp_path):
    """Python also takes a form feed and the line signs of Unicode for ends of lines; KDE does not."""
    odd = "[Containments][2][Applets][5][Configuration][General]\nlaunchers=file:///a\u2028b\x0cc\x85[d].desktop\n"
    start(tmp_path, panel(BASE) + odd)
    assert "launchers=file:///a\u2028b\x0cc\x85[d].desktop\n" in (tmp_path / "plasma-org.kde.plasma.desktop-appletsrc").read_text(newline="\n")


FILES = "plasma-org.kde.plasma.desktop-appletsrc", "plasmashellrc"


def test_settings_that_are_kept_elsewhere_stay_links(tmp_path):
    away, config = tmp_path / "away", tmp_path / "config"
    away.mkdir(), config.mkdir()
    for name, text in zip(FILES, (panel(BASE), SHELL)):
        (away / name).write_text(text)
        (config / name).symlink_to(away / name)
    begin(config)
    assert all((config / n).is_symlink() for n in FILES) and "panelspacer" in (away / FILES[0]).read_text() and "thickness=52" in (away / FILES[1]).read_text()


# what KDE's own programs left in an account of 0.1.10 after another color scheme, Plasma style and icon set and back to the usual ones (plasma-apply-colorscheme, plasma-apply-desktoptheme, plasma-changeicons)
TRIED = {
    "kdeglobals": "[ColorEffects:Disabled]\nColor=1,2,3\n\n[Colors:Window]\nBackgroundNormal=23,29,37\n\n[Colors:Header][Inactive]\nBackgroundNormal=1,1,1\n\n[General]\nColorScheme=Vapor\nColorSchemeHash=0123\nfont=Noto Sans,10\n\n"
                  "[Icons]\nTheme=breeze-dark\n\n[KDE]\nSingleClick=true\ncontrast=4\nframeContrast=0.2\nwidgetStyle=Breeze\n\n[WM]\nactiveBackground=1,1,1\n",
    "plasmarc": "[Theme]\nname=Vapor\n\n[PlasmaToolTips]\nDelay=3\n", "kwinrc": "[Windows]\nPlacement=Centered\n\n[org.kde.kdecoration2]\nBorderSize=Tiny\nlibrary=org.kde.breeze\ntheme=Breeze\n"}


def test_the_names_of_the_look_before_do_not_stay_as_if_somebody_had_chosen_them(tmp_path):
    for name, text in TRIED.items():
        (tmp_path / name).write_text(text)
    assert "without the names of Bazzite's look" in begin(tmp_path)
    after = {name: (tmp_path / name).read_text() for name in TRIED}
    assert not re.search("Colors:|ColorEffects|ColorScheme|contrast|WM|Vapor|breeze", "".join(after.values()), re.I)
    assert "font=Noto Sans,10" in after["kdeglobals"] and "SingleClick=true" in after["kdeglobals"] and "Delay=3" in after["plasmarc"] and "Placement=Centered" in after["kwinrc"] and "BorderSize=Tiny" in after["kwinrc"]
    assert {name: (tmp_path / (name + ".before-tgos-look")).read_text() for name in TRIED} == TRIED


@pytest.mark.parametrize("name, old, new", [
    ("kdeglobals", "Theme=breeze-dark", "Theme=Papirus"), ("kdeglobals", "ColorScheme=Vapor", "ColorScheme=BreezeLight"), ("kdeglobals", "widgetStyle=Breeze", "widgetStyle=Oxygen"),
    ("kdeglobals", "ColorScheme=Vapor", "AccentColor=9,9,9\nColorScheme=Vapor"), ("plasmarc", "name=Vapor", "name=breeze-light"), ("kwinrc", "library=org.kde.breeze\ntheme=Breeze", "library=org.kde.oxygen\ntheme=Oxygen")])
def test_any_other_name_was_chosen_and_stays(name, old, new, tmp_path):
    (tmp_path / name).write_text(TRIED[name].replace(old, new))
    begin(tmp_path)
    text = (tmp_path / name).read_text()
    assert all(line in text.split("\n") for line in new.split("\n")) and ("[Colors:Window]" in text) == ("ColorScheme" in new)


def test_the_names_of_bazzites_look_stay_with_another_look_and_where_they_are_locked(tmp_path):
    whole = "[KDE]\nLookAndFeelPackage=com.valve.vapor.desktop\n\n" + TRIED["kwinrc"]
    for name, text in {**TRIED, "kdeglobals": whole}.items():
        (tmp_path / name).write_text(text)
    begin(tmp_path)
    assert (tmp_path / "kdeglobals").read_text() == whole and (tmp_path / "plasmarc").read_text() == TRIED["plasmarc"]
    locked = TRIED["plasmarc"].replace("name=", "name[$i]=")
    (tmp_path / "kdeglobals").unlink()
    (tmp_path / "plasmarc").write_text(locked)
    begin(tmp_path)
    assert (tmp_path / "plasmarc").read_text() == locked


@pytest.mark.parametrize("mine, stays", [("distributor-logo-steamdeck", False), ("my-own", True)])
def test_the_start_button_loses_bazzites_logo_and_keeps_a_picture_of_ones_own(mine, stays, tmp_path):
    """The logo's name is the shield in TGOS's icons only."""
    face = "[Containments][2][Applets][3][Configuration][General]"
    desktop, _ = start(tmp_path, panel(BASE) + f"{face}\nfavoritesPortedToKAstats=true\nicon={mine}\n")
    assert desktop.get(face, "icon") == mine * stays and desktop.get(face, "favoritesPortedToKAstats") == "true"


def test_a_step_that_an_account_has_had_is_not_repeated_when_the_marks_number_is_raised(tmp_path):
    """Whoever took the spacers and the status panel out, and Bazzite's picture back, keeps that."""
    (tmp_path / "tgos").mkdir()
    bar = panel(BASE) + DESKTOP.format("/usr/share/wallpapers/convergence.jxl")
    (tmp_path / "kwinrc").write_text(TRIED["kwinrc"])
    (tmp_path / "tgos/look-3").touch()
    assert start(tmp_path, bar)[0].text() == bar and (tmp_path / "kwinrc").read_text() == TRIED["kwinrc"]
    (tmp_path / "tgos/look-3").rename(tmp_path / "tgos/look-2")
    (tmp_path / "tgos/look-3.tries").touch()
    assert start(tmp_path, bar)[0].text() == bar and "Breeze" not in (tmp_path / "kwinrc").read_text(), "a developer build of December brought the first two steps, not the third"
    (tmp_path / "tgos/look-2").rename(tmp_path / "tgos/look-1")
    assert start(tmp_path, bar)[0].text() == bar + MENU_KEYS.rstrip("\n") + "\n", "only what was new in the second step"


@pytest.mark.parametrize("name", FILES)
def test_the_first_kept_copy_stays_and_a_file_keeps_who_may_read_it(name, tmp_path):
    for file, text in zip(FILES, (panel(BASE), SHELL)):
        (tmp_path / file).write_text(text)
        (tmp_path / file).chmod(0o640)
    (tmp_path / (name + ".before-tgos-look")).write_text("the first one")
    begin(tmp_path)
    kept = {n: (tmp_path / (n + ".before-tgos-look")).read_text() for n in FILES}
    assert kept == {**dict(zip(FILES, (panel(BASE), SHELL))), name: "the first one"} and {(tmp_path / n).stat().st_mode & 0o777 for n in FILES} == {0o640}


@pytest.mark.parametrize("cut_at", range(1, 5))
def test_a_change_that_was_cut_off_is_finished_by_the_next_try(cut_at, tmp_path, monkeypatch):
    """The PC goes off after each of the steps; what is on the disk by then was written out before."""
    for name, text in zip(FILES, (panel(BASE), SHELL)):
        (tmp_path / name).write_text(text)
    steps, safe = [], []

    def replace(fresh, file):
        assert os.stat(fresh).st_ino in safe, "a power loss could leave it empty"
        os.replace(fresh, file)
        steps.append(file)
        if len(steps) == cut_at:
            raise KeyboardInterrupt
    with monkeypatch.context() as here:
        here.setattr(account, "os", type("Os", (), {**vars(os), "replace": staticmethod(replace), "fsync": staticmethod(lambda n: safe.append(os.fstat(n).st_ino))}))
        with pytest.raises(KeyboardInterrupt):
            begin(tmp_path)
    begin(tmp_path)
    desktop, shell = (account.Settings((tmp_path / n).read_text()) for n in FILES)
    assert bar(desktop).count("panelspacer") == 2 and shell.get("[PlasmaViews][Panel 2][Defaults]", "thickness") == "52"
    assert [(tmp_path / (n + ".before-tgos-look")).read_text() for n in FILES] == [panel(BASE), SHELL]


@pytest.mark.parametrize("full_at", range(4))
def test_a_disk_that_is_full_leaves_both_files_as_they_were(full_at, tmp_path, monkeypatch):
    """The panel and its settings change together or not at all, and Plasma never finds half a file."""
    for name, text in zip(FILES, (panel(BASE), SHELL)):
        (tmp_path / name).write_text(text)
    writes = []

    def full(path, mode="r", **more):
        if "w" in mode:
            assert Path(path).name not in FILES, "written in its place, so that a power loss leaves half of it"
            writes.append(path)
            if len(writes) > full_at:
                raise OSError(28, "No space left on device")
        return open(path, mode, **more)
    monkeypatch.setattr(account, "open", full, raising=False)
    with pytest.raises(OSError):
        begin(tmp_path)
    assert [(tmp_path / n).read_text() for n in FILES] == [panel(BASE), SHELL] and not [p for p in tmp_path.iterdir() if p.suffix in (".new", ".part", ".before-tgos-look")]


# -- the file that Plasma reads before it starts ----------------------------------------------------------------------------------------------------------

GTK_FILE = "etc/skel/.config/gtk-4.0/kde_window_geometry.css"
BAZZITES = b"window { border-radius: 7px; }\n"
GTK_START = "@import 'colors.css';\n@import 'kde_window_geometry.css';\n"             # the base's


THINGS = "share/icons/TGOS-Dark", "share/plasma/desktoptheme/tgos", "lib64/qt6/plugins/styles/tgos6.so"                # what an account can name by itself


@pytest.fixture
def login(tmp_path):
    """plasma-workspace/env/tgos-look.sh as startplasma reads it, with the system's folders moved to a test folder. Then what Plasma does itself: it copies the look that the account names."""
    system = tmp_path / "system"
    for name in NAMES:
        at = system / "usr/share/plasma/look-and-feel" / name / "contents"
        at.mkdir(parents=True)
        shutil.copy(LOOKS / name / "contents/defaults", at)
    for part in THINGS:
        (system / "usr" / part).mkdir(parents=True)
    old = system / "usr/share/plasma/look-and-feel/com.valve.vapor.desktop/contents"
    old.mkdir(parents=True)
    (old / "defaults").write_text("[kdeglobals][General]\nColorScheme=Vapor\n")
    (system / "usr/libexec/tgos").mkdir(parents=True)
    helper = system / "usr/libexec/tgos/look-for-this-account"
    helper.write_text((LOOK / "files/usr/libexec/tgos/look-for-this-account").read_text().replace('"/etc/xdg"', f'"{system}/etc/xdg"'))
    helper.chmod(0o755)
    (system / "usr/share/tgos").mkdir()
    (system / GTK_FILE).parent.mkdir(parents=True)
    shutil.copy(GTK_COLORS, system / GTK_FILE)
    (system / GTK_FILE).with_name("gtk.css").write_text(GTK_START)
    for name in ("etc/xdg/plasma-workspace/env/tgos-look.sh", "usr/share/tgos/look-is-gone.sh"):
        (system / name).parent.mkdir(parents=True, exist_ok=True)
        (system / name).write_text((LOOK / "files" / name).read_text().replace("/usr/", f"{system}/usr/").replace("/etc/xdg/", f"{system}/etc/xdg/").replace("/etc/skel/", f"{system}/etc/skel/")
                                   .replace("/var/lib/", f"{system}/var/lib/").replace(check.GEOMETRY, hashlib.sha256(BAZZITES).hexdigest()))
    (system / "etc/xdg/kdeglobals").write_text(f"[KDE]\nLookAndFeelPackage={NAMES[0]}\n")
    (system / "bin").mkdir()
    for name, text in {"logger": f'printf "%s\\n" "$*" >> "{system}/log"', "kwriteconfig6": 'printf "\\n[%s]\\n%s=%s\\n" "$4" "$6" "$7" >> "$2"'}.items():
        (system / "bin" / name).write_text(f"#!/bin/sh\n{text}\n")
        (system / "bin" / name).chmod(0o755)
    home = tmp_path / "a home"
    (home / ".config").mkdir(parents=True)
    config = home / ".config"

    def run(**more):
        env = {"HOME": str(home), "PATH": f"{system}/bin:/usr/bin:/bin", "LANG": "C.UTF-8", **more}
        reads = [system / "etc/xdg/plasma-workspace/env/tgos-look.sh"] * run.there + sorted((config / "plasma-workspace/env").glob("*.sh"))
        lines = "; ".join(f'. "{x}"' for x in reads) or ":"
        names = subprocess.run(["sh", "-c", "set"], env=env, capture_output=True, text=True).stdout
        done = subprocess.run(["sh", "-ec", f'{lines}; echo "went on"; set'], env=env, capture_output=True, text=True, timeout=40)
        said, _, left = done.stdout.partition("went on\n")
        assert (said, done.stderr) == ("", "") and _, f"the file says something or stops the start: {done}"
        new = {x.partition("=")[0] for x in left.splitlines()} - {x.partition("=")[0] for x in names.splitlines()}
        assert new <= {"_", "OPTIND", "PIPESTATUS"}, "it leaves names behind"                    # the last one is a variable of bash, which is `sh` on Fedora
        look = re.search(r"(?m)^LookAndFeelPackage=(.*)$", "".join(f.read_text() for f in (config / "kdeglobals", system / "etc/xdg/kdeglobals") if f.is_file()))[1]
        package, defaults = config / "kdedefaults/package", system / "usr/share/plasma/look-and-feel" / look / "contents/defaults"
        run.copied = defaults.is_file() and (not package.is_file() or package.read_text() != look)
        if run.copied:
            package.parent.mkdir(exist_ok=True)
            package.write_text(look)
            (config / "kdedefaults/kdeglobals").write_text("[General]\n" + re.search(r"ColorScheme=.*\n", defaults.read_text())[0])
        return config
    run.system, run.there = system, True
    run.log = lambda: (system / "log").read_text()
    return run


def test_an_old_account_is_changed_once(login):
    config = login()                                             # nothing there yet: a new account
    file = config / "plasma-org.kde.plasma.desktop-appletsrc"
    file.write_text(panel(BASE))
    login()
    assert file.read_text() == panel(BASE), "the account's first start had passed"
    (config / "tgos/look-3").unlink()
    login()
    assert "panelspacer" in file.read_text() and "the floating bar, the desktop's short menu (exit 0)" in login.log()
    file.write_text(panel(BASE))
    login()
    assert file.read_text() == panel(BASE), "a person who goes back to the old panel keeps it"


def test_a_part_of_kdes_that_comes_into_the_bar_later_goes_too(login):
    """With a theme's bar from the store, or with settings that somebody restored. It would be an empty square with an error sign."""
    config = login()
    file = config / "plasma-org.kde.plasma.desktop-appletsrc"
    tray = "[Containments][7]\nplugin=org.kde.plasma.private.systemtray\n\n[Containments][7][Applets][31]\nplugin=org.kde.plasma.battery\n\n"
    own = panel({3: "kickoff", 5: "icontasks", 7: "systemtray"}, [3, 5, 7])
    file.write_text(own + tray)
    login()
    assert file.read_text() == own + tray, "KDE's tray leaves its parts out by itself, and a bar that somebody arranged gets nothing"
    file.write_text(panel({3: "kickoff", 5: "icontasks", 7: "systemtray", 90: "networkmanagement", 91: "bluetooth"}, [3, 90, 5, 7, 91]) + tray)
    login()
    text = file.read_text()
    assert "networkmanagement" not in text and "bluetooth" not in text and "AppletOrder=3;5;7\n" in text and tray in text
    file.write_text(panel({3: "kickoff", 5: "icontasks", 91: "networkmanagement"}, [3, 5, 91]))
    login()
    once = file.read_text()
    assert "plugin=org.kde.plasma.volume" in once and "networkmanagement" not in once, "without a tray, the status panel takes the place"
    login()
    assert file.read_text() == once


def test_the_desktops_menu_neither_locks_nor_shuts_down(tmp_path):
    """Both are in the start menu. Plasma reads the lines of this menu from the account's own file alone, so a new account gets one with them before its first desktop."""
    file = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc"
    assert begin(tmp_path) == "the desktop's short menu" and file.read_text().strip() == MENU_KEYS.strip()
    assert file.stat().st_mode & 0o777 == 0o600 and begin(tmp_path) == "nothing to change"
    old = DESKTOP.format("/x.png")
    assert start(tmp_path, old)[0].text() == old + MENU_KEYS.rstrip("\n") + "\n"


@pytest.mark.parametrize("own", [
    "[ActionPlugins][0]\nRightButton;NoModifier=org.kde.applauncher\n",         # another menu altogether
    "[ActionPlugins][0]\nMiddleButton;NoModifier=org.kde.paste\n",              # none
    "[ActionPlugins][0]\nRightButton;NoModifier=org.kde.contextmenu\n\n[ActionPlugins][0][RightButton;NoModifier]\n_lock_screen=true\n_logout=true\n",
])
def test_whoever_chose_the_lines_of_that_menu_keeps_them(own, tmp_path):
    text = own + "\n" + DESKTOP.format("/x.png")
    assert start(tmp_path, text)[0].text() == text


def changed(login, name, line="\n[x][y]\nz=1\n"):
    defaults = login.system / "usr/share/plasma/look-and-feel" / name / "contents/defaults"
    defaults.write_text(defaults.read_text() + line)


def choose(config, name):
    """What plasma-apply-lookandfeel writes."""
    (config / "kdeglobals").write_text(f"[KDE]\nLookAndFeelPackage={name}\n")
    (config / "kdedefaults/package").write_text(name)


@pytest.mark.parametrize("name", NAMES)
def test_an_update_of_the_look_reaches_an_account(name, login):
    config = login()
    if name != NAMES[0]:
        choose(config, name)
        login()
        assert not login.copied, "somebody has just chosen it, maybe only a part of it, and has it as it is now"
    login()
    assert not login.copied, "nothing changed since"
    changed(login, name)
    login()
    assert login.copied
    login()
    assert not login.copied


KEPT = "[Windows]\nPlacement=Centered\n\n[org.kde.kdecoration2]\nBorderSize=Tiny\n{}\n[org.kde.kdecoration2 of another]\nlibrary=x\ntheme=y\n"


FRAME_OF_ANOTHER = "library=org.kde.breeze\ntheme=Breeze\nNoPlugin=false\nButtonsOnLeft=MSE\nButtonsOnRight=HIAX\n"
PICTURES = "\n[TabBox]\n{}\n[DesktopSwitcher]\nLayoutName=x\n"


@pytest.mark.parametrize("name", [*NAMES, "org.kde.breeze.desktop"])
def test_the_frame_and_the_pictures_of_another_look_do_not_stay_with_tgos(name, login):
    """Plasma has copied them into the account and takes no line back. What a person chose is in ~/.config/kwinrc and is not touched."""
    config = login()
    choose(config, name)
    copied, own = config / "kdedefaults/kwinrc", config / "kwinrc"
    chosen = KEPT.format("library=org.kde.oxygen\nButtonsOnLeft=X\n") + PICTURES.format("LayoutName=compact\n")
    own.write_text(chosen)
    before = KEPT.format(FRAME_OF_ANOTHER) + PICTURES.format("LayoutName=org.kde.breeze.desktop\nShowTabBox=true\n")
    copied.write_text(before)
    login()
    assert own.read_text() == chosen
    assert copied.read_text() == (KEPT.format("") + PICTURES.format("ShowTabBox=true\n") if name in NAMES else before)
    login()
    assert own.read_text() == chosen and copied.read_text() == (KEPT.format("") + PICTURES.format("ShowTabBox=true\n") if name in NAMES else before)


@pytest.mark.parametrize("named, frame", [("", {"library": "org.kde.breeze", "theme": "Breeze"}), ("library=org.kde.oxygen\ntheme=Oxygen\n", {"library": "org.kde.oxygen", "theme": "Oxygen"})])
def test_a_look_of_kde_has_the_buttons_and_the_frame_of_kde(named, frame, login):
    """The system's own settings name TGOS's, and a look of KDE's says nothing of the buttons."""
    config = login()
    choose(config, "org.kde.breeze.desktop")
    copied = config / "kdedefaults/kwinrc"
    copied.write_text(f"[org.kde.kdecoration2]\n{named}")
    login()
    once = copied.read_text()
    login()
    assert copied.read_text() == once and dict(re.findall(r"(?m)^(\w+)=(.*)$", once)) == {**frame, "ButtonsOnLeft": "MSE", "ButtonsOnRight": "HIAX"}
    choose(config, NAMES[0])
    copied.write_text("[org.kde.kdecoration2]\n" + "".join(re.findall(r"(?m)^\w+=.*\n", once)))          # KDE's program writes one group, the test's one for each line
    login()
    assert copied.read_text() == "[org.kde.kdecoration2]\n"


@pytest.mark.parametrize("name", [*NAMES, "org.kde.breeze.desktop"])
def test_the_pointer_and_the_letters_of_another_look_do_not_stay_with_tgos(name, login):
    """TGOS's looks name neither, so Plasma leaves in the copied settings what the look before them named. The person's own are in other files."""
    config = login()
    choose(config, name)
    copied = {"kcminputrc": "[Keyboard]\nNumLock=0\n\n[Mouse]\ncursorTheme=WhiteSur\ncursorSize=32\n", "kdeglobals": "[General]\nColorScheme=X\nfont=Other Sans,14\nfixed=Other Mono,14\nmenuFont=Other Sans,14\n"
              "smallestReadableFont=Other Sans,9\ntoolBarFont=Other Sans,14\n\n[KDE]\nfont=not one of these\n\n[WM]\nactiveFont=Other Sans,14\nactiveBackground=1,2,3\n"}
    for file, text in copied.items():
        (config / "kdedefaults" / file).write_text(text)
        (config / file).write_text((config / file).read_text() + text if (config / file).exists() else text)
    mine = {file: (config / file).read_text() for file in copied}
    login()
    assert {file: (config / file).read_text() for file in copied} == mine
    now = {file: (config / "kdedefaults" / file).read_text() for file in copied}
    assert now == ({"kcminputrc": "[Keyboard]\nNumLock=0\n\n[Mouse]\ncursorSize=32\n", "kdeglobals": "[General]\nColorScheme=X\n\n[KDE]\nfont=not one of these\n\n[WM]\nactiveBackground=1,2,3\n"} if name in NAMES else copied)


@pytest.mark.parametrize("name, own, there", [(NAMES[0], None, True), ("org.kde.breeze.desktop", "library=org.tgos.frame\n", True), ("org.kde.breeze.desktop", "library=org.kde.oxygen\n", False),
                                              ("org.kde.breeze.desktop", "Theme=TGOS-Dark\n", True), ("org.kde.breeze.desktop", "name=tgos\n", True), ("org.kde.breeze.desktop", "widgetStyle=TGOS\n", True), ("org.kde.breeze.desktop", None, False)])
def test_whoever_uses_a_part_of_the_look_can_go_back_to_a_version_without_it(name, own, there, login):
    config = login()
    shutil.rmtree(config / "plasma-workspace/env")
    choose(config, name)
    if own:
        (config / "kwinrc").write_text("[org.kde.kdecoration2]\n" + own)
    login()
    assert (config / "plasma-workspace/env/tgos-look-is-gone.sh").is_file() == there


def test_copied_settings_that_are_kept_elsewhere_stay_there(login, tmp_path):
    config = login()
    copied, elsewhere = config / "kdedefaults/kwinrc", tmp_path / "kwinrc"
    elsewhere.write_text(KEPT.format("library=org.kde.breeze\n"))
    copied.symlink_to(elsewhere)
    login()
    assert copied.is_symlink() and elsewhere.read_text() == KEPT.format("")


def test_an_older_version_does_not_name_the_frame_that_it_does_not_have(login):
    """Somebody has chosen it on the page Window Decorations. KWin would take KDE's, but programs made with GTK would show buttons without a picture."""
    config = login()
    own = config / "kwinrc"
    own.write_text(KEPT.format("library=org.tgos.frame\ntheme=TGOS\n"))
    frame = login.system / "usr/lib64/qt6/plugins/org.kde.kdecoration3/org.tgos.frame.so"
    frame.parent.mkdir(parents=True)
    frame.touch()
    login()
    assert own.read_text() == KEPT.format("library=org.tgos.frame\ntheme=TGOS\n")
    login.there = False
    frame.unlink()
    login()
    assert own.read_text() == KEPT.format("")
    own.write_text(KEPT.format("library=org.kde.oxygen\ntheme=TGOS\n"))
    login()
    assert own.read_text() == KEPT.format("library=org.kde.oxygen\ntheme=TGOS\n")


NAMED = {"kdeglobals": "[KDE]\nLookAndFeelPackage={}\nwidgetStyle=TGOS\n\n[Icons]\nTheme=TGOS-Dark\n", "plasmarc": "[Theme]\nname=tgos\n"}


def values(config):
    """What KDE reads in the account's own files: the last line of a name counts."""
    return {key: value for file in NAMED for key, value in re.findall(r"(?m)^(LookAndFeelPackage|widgetStyle|Theme|name)=(.*)$", (config / file).read_text())}


def without_the_look(login):
    """The same PC in a version without the look, and back."""
    away = login.system.with_name("away")
    login.there = False
    parts = [*(f"share/plasma/look-and-feel/{n}" for n in NAMES), *THINGS]
    for part in parts:
        (away / part).parent.mkdir(parents=True, exist_ok=True)
        (login.system / "usr" / part).rename(away / part)
    (login.system / "etc/xdg/kdeglobals").write_text("[KDE]\nLookAndFeelPackage=com.valve.vapor.desktop\n")

    def back():
        login.there = True
        for part in parts:
            (away / part).rename(login.system / "usr" / part)
        (login.system / "etc/xdg/kdeglobals").write_text(f"[KDE]\nLookAndFeelPackage={NAMES[0]}\n")
    return back


@pytest.mark.parametrize("look", [NAMES[1], "org.kde.breeze.desktop"])
def test_names_that_an_older_version_has_nothing_for_go_and_come_back(look, login):
    """Icons, Plasma style and program style of TGOS that somebody chose by hand left the bar without signs there, and the light look was dark afterward."""
    config = login()
    for file, text in NAMED.items():
        (config / file).write_text(text.format(look))
    login()
    before = values(config)
    assert before == {"LookAndFeelPackage": look, "widgetStyle": "TGOS", "Theme": "TGOS-Dark", "name": "tgos"}
    back = without_the_look(login)
    login()
    login()
    assert values(config) == ({} if look in NAMES else {"LookAndFeelPackage": look})
    back()
    login()
    assert values(config) == before and not (config / "tgos/names").exists()
    login()
    assert values(config) == before


def test_what_somebody_chose_in_the_older_version_stays_in_the_newer_one(login):
    config = login()
    for file, text in NAMED.items():
        (config / file).write_text(text.format(NAMES[1]))
    login()
    back = without_the_look(login)
    login()
    (config / "kdeglobals").write_text("[KDE]\nLookAndFeelPackage=org.kde.breeze.desktop\n\n[Icons]\nTheme=Papirus\n")
    back()
    login()
    assert values(config) == {"LookAndFeelPackage": "org.kde.breeze.desktop", "Theme": "Papirus", "widgetStyle": "TGOS", "name": "tgos"}


def test_the_first_update_after_the_first_login_reaches_an_account(login):
    login()
    changed(login, NAMES[0])
    login()
    assert login.copied


@pytest.mark.parametrize("name", ["org.kde.breeze.desktop", "../../../etc", ""])
def test_another_look_is_left_to_plasma(name, login):
    config = login()
    choose(config, name)
    changed(login, NAMES[0])
    login()
    assert (config / "kdedefaults/package").read_text() == name and sorted(x.name for x in (config / "tgos").glob("*.defaults")) == [f"{n}.defaults" for n in NAMES]


@pytest.mark.parametrize("before", [NAMES[0], "org.kde.breeze.desktop"])
def test_an_update_reaches_an_account_that_chose_its_look_during_the_last_day(before, login):
    config = login()
    choose(config, before)
    login()
    choose(config, NAMES[1])                                    # the switch for the dark mode, or the change in the evening
    changed(login, NAMES[1])
    login()
    assert login.copied
    login()
    assert not login.copied


@pytest.mark.parametrize("before", ["TGOS's look", "the base's look"])
def test_colors_that_a_person_chose_alone_stay(before, login):
    """When the file of these colors has changed, Plasma moves the choice from the account's own settings to the copied ones, and the next copy would write over it."""
    config = login()
    if before == "the base's look":
        shutil.rmtree(config / "kdedefaults")
        (config / "kdedefaults").mkdir()
        (config / "kdedefaults/package").write_text("com.valve.vapor.desktop")
    (config / "kdedefaults/kdeglobals").write_text("[General]\nColorScheme=BreezeLight\n")
    if before == "TGOS's look":
        changed(login, NAMES[0])
    login()
    assert login.copied and "ColorScheme=BreezeLight" in (config / "kdeglobals").read_text()


def test_the_looks_own_colors_are_no_choice(login):
    config = login()
    changed(login, NAMES[0])
    login()
    assert login.copied and not (config / "kdeglobals").exists()


def test_a_version_without_the_look_gets_an_account_that_names_none(login):
    config = login()
    choose(config, NAMES[1])
    (config / "kdeglobals").write_text(f"[KDE]\nLookAndFeelPackage={NAMES[1]}\nSingleClick=false\n")
    login()
    login.there = False
    for name in NAMES:
        shutil.rmtree(login.system / "usr/share/plasma/look-and-feel" / name)
    (login.system / "etc/xdg/kdeglobals").write_text("[KDE]\nLookAndFeelPackage=com.valve.vapor.desktop\n")
    login()
    assert login.copied and (config / "kdedefaults/package").read_text() == "com.valve.vapor.desktop" and (config / "kdeglobals").read_text() == "[KDE]\nSingleClick=false\n"


@pytest.mark.parametrize("before, exchanged", [(BAZZITES, True), (GTK_COLORS.read_bytes().splitlines()[0] + b"\nold colors", True), (b"window { border-radius: 9px; }\n", False), (b"", False), (None, True)])
def test_programs_made_with_gtk_get_the_colors_and_a_file_that_somebody_changed_stays(before, exchanged, login):
    config = login()
    css = config / "gtk-4.0/kde_window_geometry.css"
    if before is not None:
        css.write_bytes(before)
    login()
    assert css.read_bytes() == (GTK_COLORS.read_bytes() if exchanged else before) and sorted(x.name for x in css.parent.iterdir()) == ["gtk.css", css.name]
    # a version without the look has Bazzite's file again, or none
    login.there = False
    (login.system / GTK_FILE).write_bytes(BAZZITES)
    login()
    assert (css.read_bytes() if css.exists() else None) == (BAZZITES if exchanged else before)
    if exchanged:
        css.write_bytes(GTK_COLORS.read_bytes())
        (login.system / GTK_FILE).unlink()
        login()
        assert not css.exists()


@pytest.mark.parametrize("start, exchanged", [
    (None, True), ("@import 'colors.css';", True), ("@import 'window_decorations.css';\n@import 'colors.css';\n", True),
    ("@import 'colors.css';\nwindow { font-size: 14px; }\n", False), ("/* nothing here, please */\n@import 'colors.css';\n", False), ("", False),
], ids=["none", "KDE's line", "KDE's older lines", "own rules", "own words", "empty"])
def test_an_account_without_the_files_for_gtk_4_gets_them(start, exchanged, login):
    """KDE writes one line for its colors into an account that has no gtk.css. Programs made with GTK 4 then show GNOME's own shapes and blue. Whatever a person has written stays."""
    config = login()
    folder = config / "gtk-4.0"
    shutil.rmtree(folder)
    if start is not None:
        folder.mkdir()
        (folder / "gtk.css").write_text(start)
    login()
    assert (folder / "gtk.css").read_text() == (GTK_START if exchanged else start)
    assert {x.name for x in folder.iterdir()} == {"gtk.css", *["kde_window_geometry.css"] * exchanged}, "a file that nothing reads isn't put there"
    if exchanged:
        assert (folder / "kde_window_geometry.css").read_bytes() == GTK_COLORS.read_bytes()
        when = [x.stat().st_mtime_ns for x in folder.iterdir()]
        login()
        assert [x.stat().st_mtime_ns for x in folder.iterdir()] == when, "written once, not at each login"
        (folder / "gtk.css").write_text("@import 'colors.css';")
        login()
        assert (folder / "gtk.css").read_text() == "@import 'colors.css';", "with the other file there, it was a person who took the line out"


def test_a_link_in_place_of_a_file_for_gtk_4_is_never_followed_or_exchanged(login):
    """Collections of themes put a link there, and people keep their settings in a folder of their own. A link that leads nowhere is a link, too."""
    config = login()
    folder, mine = config / "gtk-4.0", config / "mine.css"
    for name, other in ("gtk.css", "kde_window_geometry.css"), ("kde_window_geometry.css", "gtk.css"):
        for text in "@import 'colors.css';", None:
            shutil.rmtree(folder)
            folder.mkdir()
            mine.unlink(missing_ok=True)
            (folder / name).symlink_to(mine)
            if text:
                mine.write_text(text)
            login()
            assert (folder / name).readlink() == mine and (mine.read_text() if mine.exists() else None) == text and not list(folder.glob("*.new"))
    # and one with the name that a copy has until it is whole
    shutil.rmtree(folder)
    folder.mkdir()
    mine.write_text("mine")
    (folder / "gtk.css.new").symlink_to(mine)
    login()
    assert mine.read_text() == "mine" and (folder / "gtk.css").read_text() == GTK_START and not (folder / "gtk.css").is_symlink()


def test_a_home_that_is_full_or_cannot_be_written_keeps_its_files_for_gtk_4(login):
    """A copy counts when it is whole. Until then the old file stays, and nothing half-written is left behind."""
    config = login()
    folder = config / "gtk-4.0"
    (folder / "gtk.css").write_text("@import 'colors.css';")
    (folder / "kde_window_geometry.css").unlink()
    copy = login.system / "bin/cp"
    copy.write_text('#!/bin/sh\nfor to; do :; done\nprintf half > "$to"\nexit 1\n')                # as with "No space left on device"
    copy.chmod(0o755)
    login()
    assert {x.name: x.read_text() for x in folder.iterdir()} == {"gtk.css": "@import 'colors.css';"}
    copy.unlink()
    shutil.rmtree(folder)
    folder.write_text("a file where the folder should be")
    login()
    assert folder.read_text() == "a file where the folder should be"
    folder.unlink()
    login()
    assert (folder / "kde_window_geometry.css").read_bytes() == GTK_COLORS.read_bytes()


def test_the_build_keeps_bazzites_file_for_programs_made_with_gtk_4(installed):
    assert (installed / GTK_FILE).read_bytes() == GTK_COLORS.read_bytes() and (installed / "usr/share/tgos/bazzite-gtk-4.0.css").read_bytes() == BAZZITES


def test_programs_made_with_gtk_4_get_bazzites_file_back_with_another_look(login):
    """It has the corners of windows and no colors. The two files change places as often as the look does."""
    config = login()
    css, theirs = config / "gtk-4.0/kde_window_geometry.css", login.system / "usr/share/tgos/bazzite-gtk-4.0.css"
    choose(config, "org.kde.breezedark.desktop")
    login()
    assert css.read_bytes() == GTK_COLORS.read_bytes(), "a build that did not keep Bazzite's file leaves ours"
    theirs.write_bytes(BAZZITES)
    login()
    assert css.read_bytes() == BAZZITES
    choose(config, NAMES[0])
    login()
    assert css.read_bytes() == GTK_COLORS.read_bytes()
    choose(config, "org.kde.breezedark.desktop")
    css.write_text("window { border-radius: 9px; }\n")
    login()
    assert css.read_text() == "window { border-radius: 9px; }\n", "somebody's own"


def test_the_colors_of_an_account_with_another_look_or_in_a_file_kept_elsewhere_stay(login):
    config = login()
    css = config / "gtk-4.0/kde_window_geometry.css"
    css.write_bytes(BAZZITES)
    choose(config, "org.kde.breeze.desktop")
    login()
    assert css.read_bytes() == BAZZITES
    choose(config, NAMES[0])
    css.rename(config / "mine.css")
    css.symlink_to(config / "mine.css")
    login()
    assert css.is_symlink() and css.read_bytes() == BAZZITES


@pytest.mark.parametrize("look", ["org.kde.breeze.desktop", NAMES[1]])
def test_where_the_look_is_there_nothing_is_taken_back(look, login):
    config = login()
    choose(config, look)
    before = (config / "kdeglobals").read_text()
    login()
    assert (config / "kdeglobals").read_text() == before and (config / "kdedefaults/package").read_text() == look


def test_a_folder_that_cannot_be_written_does_not_stop_the_login(login):
    config = login()
    shutil.rmtree(config / "tgos")
    (config / "tgos").write_text("a file where the folder should be")
    login()
    (config / "tgos").unlink()
    (config / "tgos").mkdir()
    (config / "tgos/look-3.tries").mkdir()                      # as in a folder of root's: the folder is there, and nothing can be written
    (login.system / "log").unlink()
    login()
    assert not (login.system / "log").exists(), "nothing is changed that would be changed again at each login"


def test_a_folder_for_settings_that_is_no_whole_path_counts_as_none(login):
    config = login(XDG_CONFIG_HOME=".cfg")
    assert (config / "tgos/look-3").exists() and not (config.parent / ".cfg").exists() and not Path(".cfg").exists()


def test_a_program_that_fails_or_hangs_does_not_stop_the_login_and_is_tried_three_times(login):
    config = login()
    script = login.system / "etc/xdg/plasma-workspace/env/tgos-look.sh"
    script.write_text(re.sub(r"timeout \d+ ", "timeout 1 ", script.read_text()))
    for line, code in ("echo no room; exit 1", 1), ("exec sleep 60", 124):
        (config / "tgos/look-3").unlink()
        (login.system / "usr/libexec/tgos/look-for-this-account").write_text(f"#!/bin/sh\n{line}\n")
        (login.system / "log").unlink()
        started = time.monotonic()
        there = []
        for _ in range(4):
            login()
            there.append((config / "tgos/look-3").exists())
        assert there == [False, False, True, True] and login.log().count(f"(exit {code})") == 3 and time.monotonic() - started < 30
        assert not (config / "tgos/look-3.tries").exists()


def test_the_login_waits_for_nothing_without_an_end():
    text = (LOOK / "files/etc/xdg/plasma-workspace/env/tgos-look.sh").read_text()
    limits = re.findall(r"timeout (\d+) /usr/libexec/tgos/look-for-this-account ", text)
    assert len(limits) == text.count('look-for-this-account "$config"') == 2 and all(int(x) <= 10 for x in limits)


BROWSER = "[Desktop Entry]\nMimeType=text/html;x-scheme-handler/http;x-scheme-handler/https;\nExec=browser\n"


def launchers(config):
    return re.search(r"(?m)^launchers=(.*)$", (config / "plasma-org.kde.plasma.desktop-appletsrc").read_text())[1]


def new_bar():
    script = NEW_BAR.read_text()
    return re.findall('"([^"]+)"', re.search(r'"launchers", \[(.*?)\]', script, re.S)[1])


@pytest.mark.parametrize("place", ["~/.local/share/applications", "~/.local/share/flatpak/exports/share/applications", "var/lib/flatpak/exports/share/applications", "usr/share/applications"])
def test_the_first_browser_gets_its_place_in_the_bar_once(place, login):
    config = login()
    bar, whole = config / "plasma-org.kde.plasma.desktop-appletsrc", new_bar()
    saved = ",".join(x for x in whole if "browser" not in x)
    bar.write_text(f"[Containments][2][Applets][6][Configuration][General]\nfill=false\nlaunchers={saved}\n")
    login()
    assert launchers(config) == saved, "there is no browser yet"
    folder = config.parent / place[2:] if place[0] == "~" else login.system / place
    folder.mkdir(parents=True)
    (folder / "mail.desktop").write_text(BROWSER.replace("scheme-handler/http", "scheme-handler/mailto"))
    login()
    assert launchers(config) == saved, "a program that opens only mail"
    (folder / "a browser.desktop").write_text(BROWSER)
    login()
    assert launchers(config).split(",") == whole
    bar.write_text(bar.read_text().replace("preferred://browser,", ""))
    login()
    assert launchers(config) == saved, "somebody has taken it out again"


def test_the_browsers_place_comes_back_after_a_login_in_an_older_version_without_a_browser(login):
    """Plasma saves only the places that it finds something for."""
    (login.system / "usr/share/applications").mkdir(parents=True)
    browser = login.system / "usr/share/applications/browser.desktop"
    browser.write_text(BROWSER)
    config = login()
    bar, whole = config / "plasma-org.kde.plasma.desktop-appletsrc", new_bar()
    bar.write_text(f"[Containments][2][Applets][6][Configuration][General]\nlaunchers={','.join(whole)}\n")
    login()
    browser.unlink()
    back = without_the_look(login)
    login()
    bar.write_text(bar.read_text().replace("preferred://browser,", ""))
    login()
    back()
    login()
    browser.write_text(BROWSER)
    login()
    assert launchers(config).split(",") == whole


def test_a_bar_of_the_versions_before_the_look_gets_the_browsers_place_back_too(login):
    """Bazzite's script puts these into a new bar (bazzite-pins.js); an account that never had a browser has lost the first one."""
    config = login()
    before = "applications:steam.desktop,applications:net.lutris.Lutris.desktop,applications:org.kde.konsole.desktop,applications:io.github.kolunmi.Bazaar.desktop,applications:io.github.ublue_os.yafti_gtk.desktop,preferred://filemanager"
    (config / "plasma-org.kde.plasma.desktop-appletsrc").write_text(f"launchers={before}\n")
    (login.system / "usr/share/applications").mkdir(parents=True)
    (login.system / "usr/share/applications/browser.desktop").write_text(BROWSER)
    login()
    assert launchers(config) == "preferred://browser," + before


def test_a_browser_that_was_there_from_the_start_and_was_taken_out_does_not_come_back(login):
    (login.system / "usr/share/applications").mkdir(parents=True)
    (login.system / "usr/share/applications/browser.desktop").write_text(BROWSER)
    config = login()                                            # the first login, when Plasma has not made the bar yet
    mine = ",".join(x for x in new_bar() if "browser" not in x)
    (config / "plasma-org.kde.plasma.desktop-appletsrc").write_text(f"launchers={mine}\n")
    login()
    assert launchers(config) == mine


def test_a_bar_that_a_person_arranged_gets_no_browser(login):
    config = login()
    (login.system / "usr/share/applications").mkdir(parents=True)
    (login.system / "usr/share/applications/browser.desktop").write_text(BROWSER)
    for mine in ("applications:steam.desktop", "applications:firefox.desktop," + ",".join(new_bar()).replace("preferred://browser,", "")):
        (config / "tgos/browser").unlink(missing_ok=True)
        (config / "plasma-org.kde.plasma.desktop-appletsrc").write_text(f"launchers={mine}\n")
        login()
        assert launchers(config) == mine


@pytest.mark.parametrize("before", ["", "file://"])
@pytest.mark.parametrize("name", ["TGOS/", "TGOS-Shield/", "TGOS-Graphite/contents/images/3840x2160.jxl"])
def test_the_picture_goes_and_comes_with_the_look(before, name, login):
    config = login()
    ours, base, bar = login.system / "usr/share/wallpapers/TGOS", login.system / "usr/share/wallpapers/convergence.jxl", config / "plasma-org.kde.plasma.desktop-appletsrc"
    ours.mkdir(parents=True)
    base.touch()
    text = f"[Containments][1][Wallpaper][org.kde.image][General]\nImage={before}{ours.parent}/{name}\n[x]\nImage=/home/me/mine.jpg\n"
    bar.write_text(text)
    login()
    assert bar.read_text() == text
    ours.rename(ours.with_name("away"))                         # the version from before the look, where only the account's own copy of the second file runs
    login.there = False
    login()
    login()
    assert bar.read_text() == text.replace(f"{before}{ours.parent}/{name}", str(base))
    ours.with_name("away").rename(ours)
    login.there = True
    login()
    login()
    assert bar.read_text() == text and not (config / "tgos/picture").exists()


def test_each_screen_gets_its_own_picture_back(login):
    config = login()
    pictures, bar = login.system / "usr/share/wallpapers", config / "plasma-org.kde.plasma.desktop-appletsrc"
    for name in "TGOS", "TGOS-Shield":
        (pictures / name).mkdir(parents=True)
    (pictures / "convergence.jxl").touch()
    text = "".join(f"[Containments][{n}][Wallpaper][org.kde.image][General]\nImage={x}\n" for n, x in ((1, f"file://{pictures}/TGOS-Shield/"), (9, f"{pictures}/TGOS/"), (11, f"{pictures}/convergence.jxl"), (19, "/a/b.jpg")))
    bar.write_text(text)
    login()
    pictures.joinpath("TGOS").rename(pictures / "away")
    login.there = False
    login()
    assert bar.read_text().count("convergence.jxl") == 3
    pictures.joinpath("away").rename(pictures / "TGOS")
    login.there = True
    login()
    assert bar.read_text() == text


# -- the start menu ----------------------------------------------------------------------------------------------------------------------------------------

MENU = SHARE / "plasma/plasmoids/org.kde.plasma.kickoff"


@pytest.fixture
def recent(tmp_path_factory, monkeypatch):
    """recent-games with the repository's readers instead of the installed ones, on a PC that has registered no launcher at all: then every game counts."""
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path_factory.mktemp("no-programs")))
    path = LOOK / "files/usr/libexec/tgos/recent-games"
    module = types.ModuleType("recent_games")
    text = path.read_text()
    assert text.count("/usr/lib/tgos/src") == 1
    exec(compile(text.replace("/usr/lib/tgos/src", str(LOOK.parent.parent / "src")), str(path), "exec"), module.__dict__)
    return module


NOW = time.time()
JPEG = b"\xff\xd8\xff\xe0 a picture\xff\xd9"
EPIC_BEGAN = "%s  INFO launcher::games: Spawning game process exe=x app_id=fn:i:%s proton=1"


def steam_game(home, appid, name, played=NOW - 60, flags=4, picture=None, root=".local/share/Steam"):
    apps = home / root / "steamapps"
    apps.mkdir(parents=True, exist_ok=True)
    (apps / f"appmanifest_{appid}.acf").write_text(f'"AppState"\n{{\n\t"appid"\t"{appid}"\n\t"name"\t"{name}"\n\t"StateFlags"\t"{flags}"\n\t"LastPlayed"\t"{played if isinstance(played, str) else int(played)}"\n}}\n')
    if picture:
        file = home / root / "appcache/librarycache" / picture
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(JPEG)


def heroic_game(home, app, title, played, store="legendary", **more):
    base = home / ".config/heroic"
    file, key = {"legendary": ("store_cache/legendary_library.json", "library"), "gog": ("store_cache/gog_library.json", "games"), "sideload": ("sideload_apps/library.json", "games")}[store]
    for name in ("store", "store_cache", "sideload_apps", "images-cache"):
        (base / name).mkdir(parents=True, exist_ok=True)
    times = json.loads((base / "store/timestamp.json").read_text()) if (base / "store/timestamp.json").exists() else {}
    (base / "store/timestamp.json").write_text(json.dumps({**times, app: {"firstPlayed": played, "lastPlayed": played, "totalPlayed": 3}}))
    games = json.loads((base / file).read_text())[key] if (base / file).exists() else []
    (base / file).write_text(json.dumps({key: [*games, {"app_name": app, "title": title, "is_installed": store != "gog", **more}]}))
    if store == "gog":                                           # Heroic says there for each of GOG's games that it is not installed, and in this file which ones are
        (base / "gog_store").mkdir(exist_ok=True)
        listed = base / "gog_store/installed.json"
        now = json.loads(listed.read_text())["installed"] if listed.exists() else []
        listed.write_text(json.dumps({"installed": [*now, {"appName": app, "platform": "windows", "is_dlc": False}]}))
    return base


def iso(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(seconds))


def test_the_games_that_were_played_last_come_first(recent, tmp_path):
    steam_game(tmp_path, 10, "Old", NOW - 9000)
    steam_game(tmp_path, 11, "Newest", NOW - 10, picture=f"11/{'a' * 40}/library_header.jpg")
    steam_game(tmp_path, 12, "Never played", 0)
    steam_game(tmp_path, 13, "Half loaded", NOW - 5, flags=1026)
    steam_game(tmp_path, 14, "Proton 9.0", NOW - 5)
    steam_game(tmp_path, 15, "Tomorrow's", NOW + 9e6)
    cover = "https://cdn.example.org/a.jpg"
    base = heroic_game(tmp_path, "Quail", "An Epic game", iso(NOW - 20), art_cover=cover)
    (base / "images-cache" / hashlib.sha256(cover.encode()).hexdigest()).write_bytes(JPEG)
    heroic_game(tmp_path, "1207658924", "A GOG game", iso(NOW - 30), store="gog")
    found = recent.recent(tmp_path)
    assert [(g["name"], g["open"]) for g in found][:3] == [("Newest", "steam://rungameid/11"), ("An Epic game", "heroic://launch?appName=Quail&runner=legendary"), ("A GOG game", "heroic://launch?appName=1207658924&runner=gog")]
    assert [g["picture"].startswith("file:///") and Path(g["picture"][7:]).read_bytes() == JPEG for g in found[:2]] == [True, True] and found[2]["picture"] == ""


def test_a_game_of_lutris(recent, tmp_path):
    data = tmp_path / ".local/share/lutris"
    (data / "banners").mkdir(parents=True)
    (data / "banners/a-game.jpg").write_bytes(JPEG)
    with sqlite3.connect(data / "pga.db") as con:
        con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, slug TEXT, runner TEXT, installed INTEGER, lastplayed INTEGER)")
        con.executemany("INSERT INTO games VALUES (?, ?, ?, ?, ?, ?)", [(7, "A game", "a-game", "wine", 1, NOW - 5), (8, "Gone", "gone", "wine", 0, NOW), (9, "Steam's", "s", "steam", 1, NOW), (3, "../x", "../../x", "linux", 1, NOW - 50)])
    con.close()
    assert [(g["name"], g["open"], bool(g["picture"])) for g in recent.recent(tmp_path)] == [("A game", "lutris:rungameid/7", True), ("../x", "lutris:rungameid/3", False)]
    assert sorted(p.name for p in data.iterdir()) == ["banners", "pga.db"], "nothing is written beside Lutris's own files"


@pytest.mark.parametrize("app", ["a&runner=x", "a b", "../../x", "%2e", "a\nb", "", "x" * 101, "é"])
def test_only_an_id_of_the_launchers_form_becomes_an_address(app, recent, tmp_path):
    heroic_game(tmp_path, app, "A game", iso(NOW - 5))
    assert recent.recent(tmp_path) == []


@pytest.mark.parametrize("broken", ["", "{", "[]", "null", '{"library": 5}', '{"library": [5, null, {"app_name": [], "title": {}}]}', "\0\xff", "[" * 100000])
def test_a_broken_file_of_one_launcher_leaves_the_others(broken, recent, tmp_path):
    steam_game(tmp_path, 11, "Fine")
    base = heroic_game(tmp_path, "Quail", "x", iso(NOW - 5))
    for file in ("store/timestamp.json", "store_cache/legendary_library.json"):
        before = (base / file).read_text()
        (base / file).write_text(broken)
        assert [g["name"] for g in recent.recent(tmp_path)] == ["Fine"]
        (base / file).write_text(before)
    (tmp_path / ".local/share/Steam/steamapps/appmanifest_12.acf").write_text(broken)
    (tmp_path / ".local/share/lutris").mkdir(parents=True)
    (tmp_path / ".local/share/lutris/pga.db").write_text(broken)
    assert [g["name"] for g in recent.recent(tmp_path)] == ["Fine", "x"] or [g["name"] for g in recent.recent(tmp_path)] == ["x", "Fine"]


def test_a_name_cannot_break_the_menu(recent, tmp_path):
    steam_game(tmp_path, 1, "<b>Bold</b> \x1b[31m" + "long " * 60, NOW - 1)
    steam_game(tmp_path, 2, "Same", NOW - 2)
    steam_game(tmp_path, 3, "same", NOW - 3)
    names = [g["name"] for g in recent.recent(tmp_path)]
    assert len(names) == 2 and len(names[0]) <= 83 and "\x1b" not in names[0]
    for file in MENU.rglob("*.qml"):                             # a name is text, never a page with pictures from somewhere
        text = file.read_text()
        assert "StyledText" not in text and "RichText" not in text
        for block in re.findall(r"\bText \{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}", text):
            assert "textFormat: Text.PlainText" in block or not re.search(r"\.name\b|modelData|section\b|\bwho\b|fullName", block), f"{file.name}: {block}"


@pytest.mark.parametrize("kind", ["missing", "folder", "empty", "too large", "link away", "cut off"])
def test_a_picture_that_is_none_is_left_out(kind, recent, tmp_path):
    steam_game(tmp_path, 11, "Game")
    at = tmp_path / ".local/share/Steam/appcache/librarycache/11/header.jpg"
    at.parent.mkdir(parents=True)
    if kind == "folder":
        at.mkdir()
    elif kind == "empty":
        at.touch()
    elif kind == "too large":
        with at.open("wb") as f:
            f.truncate(recent.LARGEST + 1)
    elif kind == "cut off":
        at.write_bytes(JPEG[:-2] + b"x" * 9000)
    elif kind == "link away":
        at.symlink_to(tmp_path / "nowhere")
    assert [g["picture"] for g in recent.recent(tmp_path)] == [""]


@pytest.mark.parametrize("where", ["config/cloudstorage/cloud-storage-namespace-1.json", "config/localconfig.vdf"])
def test_a_game_that_was_hidden_in_steam_is_not_in_the_menu(where, recent, tmp_path):
    """The two files are made up in the form that other programs describe; no file of a real Steam was looked at."""
    for appid, name in (11, "Hidden"), (12, "Also hidden"), (13, "Favorite"), (1, "One"):
        steam_game(tmp_path, appid, name)
    at = tmp_path / ".local/share/Steam/userdata/123" / where
    at.parent.mkdir(parents=True)
    lists = [{"id": "favorite", "name": "Favorites", "added": [13], "removed": []}, {"id": "hidden", "name": "Hidden", "added": [11, 12], "removed": [1]}]
    if where.endswith("json"):
        at.write_text(json.dumps([[f"user-collections.{x['id']}", {"key": f"user-collections.{x['id']}", "timestamp": 1, "value": json.dumps(x)}] for x in lists]))
    else:
        at.write_text('"UserLocalConfigStore"\n{\n\t"WebStorage"\n\t{\n\t\t"user-collections"\t\t"%s"\n\t}\n}\n' % json.dumps({x["id"]: x for x in lists}).replace('"', '\\"'))
    assert sorted(g["name"] for g in recent.recent(tmp_path)) == ["Favorite", "One"]
    at.write_bytes(at.read_bytes()[:150] + b"\xff\xfe")
    assert len(recent.recent(tmp_path)) >= 2, "a damaged list hides nothing"


def test_a_drive_that_is_listed_twice_is_read_once(recent, tmp_path, monkeypatch):
    steam_game(tmp_path, 11, "Game")
    (tmp_path / "link").symlink_to(tmp_path / ".local/share/Steam")
    monkeypatch.setattr(recent.G, "library_folders", lambda root, notes, home: [root, tmp_path / "link", root])
    read, before = [], recent.G.read_vdf
    monkeypatch.setattr(recent.G, "read_vdf", lambda file: read.append(file) or before(file))
    assert [g["name"] for g in recent.recent(tmp_path)] == ["Game"] and len([f for f in read if f.name.startswith("appmanifest")]) == 1


def test_a_library_that_is_too_slow_gives_what_it_gave_until_then(recent, tmp_path, monkeypatch):
    for n in range(1, 31):
        steam_game(tmp_path, n, f"Game {n}", NOW - n * 60)
        os.utime(tmp_path / f".local/share/Steam/steamapps/appmanifest_{n}.acf", (NOW - n * 60,) * 2)
    heroic_game(tmp_path, "Quail", "Heroic's", iso(NOW - 5000))
    before, read = recent.G.read_vdf, []

    def slow(file):
        read.append(file)
        time.sleep(0.05)
        return before(file)
    monkeypatch.setattr(recent.G, "read_vdf", slow)
    started = time.monotonic()
    found = [g["name"] for g in recent.recent(tmp_path, 0.3)]
    assert time.monotonic() - started < 1 and len(read) < 12
    assert (steams := found[:-1]) == [f"Game {n}" for n in range(1, len(found))] and 3 <= len(steams) < 12, "the files that were changed last are read first"
    assert [g["name"] for g in recent.recent(tmp_path, 0)] == ["Heroic's"], "the short lists are read before the long one"


def test_one_broken_lutris_leaves_the_other_one(recent, tmp_path):
    broken, fine = (tmp_path / rel for rel in recent.L.LUTRIS_DATA[:2])
    broken.mkdir(parents=True), fine.mkdir(parents=True)
    (broken / "pga.db").write_text("no database")
    with sqlite3.connect(fine / "pga.db") as con:
        con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, slug TEXT, runner TEXT, installed INTEGER, lastplayed INTEGER)")
        con.execute("INSERT INTO games VALUES (7, 'A game', 'a-game', 'wine', 1, ?)", (NOW - 5,))
    con.close()
    assert [g["name"] for g in recent.recent(tmp_path)] == ["A game"]


def test_a_picture_that_cannot_be_looked_for_costs_only_itself(recent, tmp_path):
    steam_game(tmp_path, 11, "Game")
    heroic_game(tmp_path, "Quail", "Heroic's", iso(NOW - 5), art_cover="/a\udcffpicture\0.jpg")
    assert {g["name"] for g in recent.recent(tmp_path)} == {"Game", "Heroic's"}


def lutris_database(at, *games, hidden=()):
    """(id, name, folder) for each game, in the tables of Lutris 0.5."""
    at.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(at / "pga.db") as con:
        con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, slug TEXT, runner TEXT, installed INTEGER, lastplayed INTEGER, directory TEXT)")
        con.execute("CREATE TABLE categories (id INTEGER PRIMARY KEY, name TEXT)")
        con.execute("CREATE TABLE games_categories (game_id INTEGER, category_id INTEGER)")
        con.execute("INSERT INTO categories VALUES (1, 'favorite'), (2, '.hidden')")
        con.executemany("INSERT INTO games VALUES (?, ?, 'x', 'wine', 1, ?, ?)", [(n, name, NOW - 100 * n, folder) for n, name, folder in games])
        con.executemany("INSERT INTO games_categories VALUES (?, 2)", [(n,) for n in hidden])
    con.close()


def names(recent, home):
    return [g["name"] for g in recent.recent(home)]


def desktop_file(folder, name, *schemes):
    (folder / "applications").mkdir(parents=True, exist_ok=True)
    (folder / f"applications/{name}.desktop").write_text("[Desktop Entry]\nName=x\nMimeType=" + "".join(f"x-scheme-handler/{x};" for x in schemes) + "\n")


@pytest.mark.parametrize("entry", ["tgos-epic-games-launcher", "com.epicgames.launcher", None])
def test_fortnite_from_epics_own_launcher_is_in_the_row(entry, recent, tmp_path):
    steam_game(tmp_path, 11, "Older", NOW - 9000)
    base, place = tmp_path / recent.L.EPIC_LINUX[0], tmp_path / "Games/Fortnite"
    (base / "logs").mkdir(parents=True), place.mkdir(parents=True)
    installed = [{"installationId": n, "artifactId": n, "namespace": "fn", "itemId": "i", "dir": str(place if n != "Gone" else place / "gone"), "complete": True, "version": "1"} for n in ("Fortnite", "Gone", "Never")]
    (base / "installations.jsonl").write_text("".join(json.dumps(x) + "\n" for x in ({"version": 1}, *installed)))
    began = time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - 3600))
    (base / "logs/EpicGamesLauncher_2026-12-24_10-00-00.log").write_text("".join(f"{EPIC_BEGAN % (began, n)}\n" for n in ("Fortnite", "Gone")))
    if entry:
        desktop_file(tmp_path / ".local/share", entry)
    found = recent.recent(tmp_path)
    assert found[:-1] == ([{"name": "Fortnite", "open": f"app:{entry}", "picture": "", "folder": "", "through": "Epic Games Launcher"}] if entry else []) and found[-1]["name"] == "Older"


def test_what_heroic_says_about_each_store(recent, tmp_path):
    base = heroic_game(tmp_path, "14571", "A GOG game", iso(NOW - 1), store="gog")
    heroic_game(tmp_path, "14572", "Taken away again", iso(NOW - 1), store="gog")
    listed = base / "gog_store/installed.json"
    listed.write_text(json.dumps({"installed": json.loads(listed.read_text())["installed"][:1] + [{"appName": "14572", "is_dlc": True}]}))
    amazons = "amzn1.adg.product.0b1c-22"
    (base / "store_cache/nile_library.json").write_text(json.dumps({"library": [{"app_name": amazons, "title": "Amazon's", "is_installed": True}]}))
    times = json.loads((base / "store/timestamp.json").read_text())
    times["amzn1"] = {"adg": {"product": {"0b1c-22": {"lastPlayed": iso(NOW - 2)}}}}
    (base / "store/timestamp.json").write_text(json.dumps(times))
    heroic_game(tmp_path, "Hidden", "Hidden", iso(NOW - 3))
    (base / "store/config.json").write_text(json.dumps({"games": {"hidden": [{"appName": "Hidden", "title": "Hidden"}]}}))
    heroic_game(tmp_path, "Away", "On a drive that is not there", iso(NOW - 3), install={"install_path": str(tmp_path / "gone")})
    heroic_game(tmp_path, "Here", "Here", iso(NOW - 4), install={"install_path": str(tmp_path)})
    heroic_game(tmp_path, "Never", "Not installed", iso(NOW - 4), is_installed=False)
    assert [(g["name"], g["open"].split("runner=")[1]) for g in recent.recent(tmp_path)] == [("A GOG game", "gog"), ("Amazon's", "nile"), ("Here", "legendary")]
    file = base / "store_cache/legendary_library.json"
    file.write_text(json.dumps({"library": json.loads(file.read_text())["library"] + [{"app_name": "x", "dlcList": ["add-on " * 900000]}]}))
    assert file.stat().st_size > 5e6 and "Here" in names(recent, tmp_path), "a large library with many add-ons"


@pytest.mark.parametrize("value", [None, 5, [], {"a": 5}, {"a": {"b": []}}, {"a": {"b": {"c": 1}}}])
def test_a_time_of_heroic_that_is_none(value, recent):
    assert recent.note_of({"a.b": value, "a": value}, "a.b") in ({}, value) and recent.note_of({"a": value}, "a.b.c.d") == {}


def test_what_somebody_hid_or_lost_in_lutris(recent, tmp_path):
    lutris_database(tmp_path / ".local/share/lutris", (1, "Hidden", ""), (2, "Here", str(tmp_path)), (3, "Away", str(tmp_path / "gone")), (4, "No folder known", None), hidden=[1])
    assert names(recent, tmp_path) == ["Here", "No folder known"]


@pytest.mark.parametrize("registered,expected", [((), "both"), (("system",), "The system's"), (("flathub",), "Flathub's"), (("system", "flathub"), "The system's"), (("other",), "none")])
def test_a_game_opens_in_the_copy_of_lutris_that_it_is_from(registered, expected, recent, tmp_path, monkeypatch):
    """Each copy counts its games by itself: number 7 of the one is another game than number 7 of the other."""
    lutris_database(tmp_path / ".local/share/lutris", (7, "The system's", None))
    lutris_database(tmp_path / ".var/app/net.lutris.Lutris/data/lutris", (7, "Flathub's", None))
    folders = {"system": tmp_path / "usr/share", "flathub": tmp_path / "flatpak/exports/share", "other": tmp_path / "other"}
    for name in registered:
        desktop_file(folders[name], "net.lutris.Lutris" if name != "other" else "browser", "lutris" if name != "other" else "https")
    monkeypatch.setenv("XDG_DATA_DIRS", ":".join(map(str, folders.values())))
    assert names(recent, tmp_path) == {"both": ["The system's", "Flathub's"], "none": []}.get(expected, [expected])


def test_a_launcher_that_was_removed_takes_its_games_along(recent, tmp_path, monkeypatch):
    heroic_game(tmp_path, "Quail", "Heroic's", iso(NOW - 5))
    steam_game(tmp_path, 11, "Steam's")
    desktop_file(tmp_path / "usr/share", "steam", "steam", "steamlink")
    monkeypatch.setenv("XDG_DATA_DIRS", str(tmp_path / "usr/share"))
    assert names(recent, tmp_path) == ["Steam's"]
    desktop_file(tmp_path / ".local/share", "heroic", "heroic")
    assert names(recent, tmp_path) == ["Heroic's", "Steam's"]


def test_what_is_no_game_does_not_take_a_place(recent, tmp_path):
    for appid, name in (431960, "Wallpaper Engine"), (993090, "Lossless Scaling"), (1, "Proton Pulse"), (2, "Protonium"), (3, "Proton 9.0 (Beta)"), (4, "Proton Experimental"), (5, "Proton - Experimental"), \
            (6, "Proton Hotfix"), (7, "Proton EasyAntiCheat Runtime"), (8, "Steam Linux Runtime 3.0 (sniper)"), (9, "SteamVR"), (10, "Steamworks Common Redistributables"), (12, "Proton BattlEye Runtime"):
        steam_game(tmp_path, appid, name)
    assert sorted(names(recent, tmp_path)) == ["Proton Pulse", "Protonium"]


def steam_people(home, now, **played):
    root, first = home / ".local/share/Steam", 76561197960265728
    (root / "config").mkdir(parents=True, exist_ok=True)
    (root / "config/loginusers.vdf").write_text('"users"\n{\n' + "".join(f'"{first + int(n[1:])}" {{ "AccountName" "x" "MostRecent" "{int(n == now)}" }}\n' for n in played) + "}\n")
    for n, games in played.items():
        at = root / f"userdata/{n[1:]}/config"
        at.mkdir(parents=True, exist_ok=True)
        (at / "localconfig.vdf").write_text('"UserLocalConfigStore" { "Software" { "Valve" { "Steam" { "apps" {' + "".join(f'"{app}" {{ "LastPlayed" "{int(when)}" }}\n' for app, when in games.items()) + "} } } } }")


def test_two_people_with_one_steam_see_their_own_games(recent, tmp_path):
    steam_game(tmp_path, 11, "Anna's", NOW - 5)
    steam_game(tmp_path, 12, "Ben's", NOW - 50)
    steam_game(tmp_path, 13, "Both", NOW - 5)
    steam_people(tmp_path, "p22", p21={11: NOW - 5, 13: NOW - 5}, p22={12: NOW - 50, 13: NOW - 900})
    assert names(recent, tmp_path) == ["Ben's", "Both"]
    steam_people(tmp_path, "p21", p21={11: NOW - 5, 13: NOW - 5}, p22={12: NOW - 50, 13: NOW - 900})
    assert sorted(names(recent, tmp_path)) == ["Anna's", "Both"]
    steam_people(tmp_path, "p21", p21={})
    assert len(names(recent, tmp_path)) == 3, "one person alone: a game's own file is newer than Steam's settings"
    (tmp_path / ".local/share/Steam/config/loginusers.vdf").write_text('"users" { "-5" { "MostRecent" "1" } "x" { } ')
    assert len(names(recent, tmp_path)) == 3


def test_a_game_that_was_added_to_steam_by_hand(recent, tmp_path):
    steam_game(tmp_path, 11, "Steam's", NOW - 900)
    text = lambda k, v: b"\1" + k.encode() + b"\0" + v.encode() + b"\0"  # noqa: E731
    number = lambda k, v: b"\2" + k.encode() + b"\0" + int(v).to_bytes(4, "little")  # noqa: E731
    entries = [(3000000001, "By hand", 60, 0), (3000000002, "Hidden", 60, 1), (3000000003, "Never", 0, 0), (3000000004, "Epic Games Launcher", 60, 0)]
    at = tmp_path / ".local/share/Steam/userdata/123/config"
    (at / "grid").mkdir(parents=True)
    (at / "grid/3000000001_hero.png").write_bytes(b"\x89PNG")
    (at / "shortcuts.vdf").write_bytes(b"\0shortcuts\0" + b"".join(b"\0" + str(i).encode() + b"\0" + number("appid", n) + text("AppName", name) + number("IsHidden", away)
                                       + number("LastPlayTime", NOW - ago if ago else 0) + b"\x08" for i, (n, name, ago, away) in enumerate(entries)) + b"\x08\x08")
    found = recent.recent(tmp_path)
    assert [g["name"] for g in found] == ["By hand", "Steam's"] and found[0]["open"] == f"steam://rungameid/{3000000001 * 2 ** 32 + 0x02000000}" and found[0]["picture"].endswith("_hero.png")
    (at / "shortcuts.vdf").write_bytes(b"\0shortcuts\0\0" + b"\xff" * 50)
    assert names(recent, tmp_path) == ["Steam's"]


def test_a_drive_that_does_not_answer_costs_only_its_own_games(tmp_path):
    """The whole program, as the menu starts it: the look into Steam's folders never comes back."""
    heroic_game(tmp_path, "Quail", "Heroic's", iso(NOW - 5))
    steam_game(tmp_path, 11, "Steam's")
    (tmp_path / "stuck.py").write_text(f"""import runpy, sys, time
sys.path.insert(0, {str(LOOK.parent.parent / 'src')!r})
from tgos import games
games.steam_roots = lambda home: time.sleep(600)
sys.argv = ["recent-games"]
runpy.run_path({str(LOOK / 'files/usr/libexec/tgos/recent-games')!r}, run_name="__main__")
""")
    started = time.monotonic()
    done = subprocess.run([sys.executable, tmp_path / "stuck.py"], env={"HOME": str(tmp_path), "XDG_DATA_DIRS": str(tmp_path / "none"), "PATH": os.environ["PATH"]}, capture_output=True, text=True, timeout=30)
    assert [g["name"] for g in json.loads(done.stdout)] == ["Heroic's"] and done.returncode == 0 and time.monotonic() - started < 6


def test_a_drive_that_does_not_answer_when_asked_for_a_games_folder_costs_no_game(recent, tmp_path, monkeypatch):
    for app, name in (11, "Quail"), (12, "Heron"):
        steam_game(tmp_path, app, name)
        (tmp_path / ".local/share/Steam/steamapps/common" / name).mkdir(parents=True)
        listed = tmp_path / f".local/share/Steam/steamapps/appmanifest_{app}.acf"
        listed.write_text(listed.read_text().replace('"StateFlags"', f'"installdir"\t"{name}"\n\t"StateFlags"'))
    asked = os.path.realpath
    monkeypatch.setattr(os.path, "realpath", lambda path, **more: time.sleep(8) if str(path).endswith("common/Quail") else asked(path, **more))
    started = time.monotonic()
    assert {g["name"]: Path(g["folder"]).name for g in recent.recent(tmp_path)} == {"Quail": "", "Heron": "Heron"} and time.monotonic() - started < 4


def test_an_account_without_games(recent, tmp_path, capsys):
    assert recent.recent(tmp_path) == [] and list(tmp_path.iterdir()) == []


STATUS = SHARE / "plasma/plasmoids/org.kde.plasma.volume"
PARTS = LOOK / "files/usr/lib64/qt6/qml/org/tgos/look"


def test_our_menu_and_our_status_panel_stand_in_the_place_of_kdes(tmp_path):
    """Plasma takes the compiled part as long as it is there; with it gone, the package of the same name. The tray leaves out what is not there."""
    for package, does in (MENU, "org.kde.plasma.launchermenu"), (STATUS, "org.kde.plasma.volumecontrol"):
        about = json.loads((package / "metadata.json").read_text())
        assert about["KPlugin"]["Id"] == package.name and (package / "contents/ui/main.qml").is_file()
        assert does == "org.kde.plasma.volumecontrol" or about["X-Plasma-Provides"] == [does], "the key with the logo finds the menu by this"
        assert f'bar.addWidget("{package.name}")' in NEW_BAR.read_text()
    applets = tmp_path / "usr/lib64/qt6/plugins/plasma/applets"
    applets.mkdir(parents=True)
    ours = "kickoff", "volume", "networkmanagement", "bluetooth", "battery", "brightness"
    for name in (*ours, "kicker", "systemtray", "clipboard"):
        (applets / f"org.kde.plasma.{name}.so").touch()
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert sorted(p.name for p in applets.iterdir() if not p.name.startswith("org.tgos.")) == [f"org.kde.plasma.{n}.so" for n in ("clipboard", "kicker", "systemtray")]
    assert not list(tmp_path.rglob("__pycache__")) and (tmp_path / "usr/libexec/tgos/recent-games").stat().st_mode & 0o777 == 0o755
    assert "Lucide" in (tmp_path / "usr/share/licenses/tgos/LICENSE.lucide").read_text(), "the icons' makers ask for their notice"
    pinned = configparser.ConfigParser(interpolation=None)
    pinned.optionxform = str
    pinned.read(tmp_path / "usr/share/kde-settings/kde-profile/default/xdg/kicker-extra-favoritesrc")
    assert pinned["General"]["IgnoreDefaults"] == "true", "without it KDE's own list comes behind ours"
    menu = pinned["General"]["Prepend"].strip(";").split(";")
    assert len(menu) == len(set(menu)) == 12 and menu == re.search(r"<default>(preferred:[^<]*)<", (MENU / "contents/config/main.xml").read_text())[1].split(","), "two full rows, and one list"
    assert menu[0] == new_bar()[0] == "preferred://browser", "the browser has one place, the first, whichever it is"


@pytest.mark.parametrize("package, named", [(MENU, 3), (STATUS, None)])
def test_every_language_has_every_word(package, named):
    text = (package / "contents/ui/words.js").read_text()
    keys = re.findall(r'"(\w+)"', text.split("const KEYS")[1].split("]")[0])
    lists = re.findall(r"^    (\w+): (\[.*\]),$", text.split("const KEYS")[0], re.M)
    assert len(lists) >= 20 and len(dict(lists)) == len(lists)
    for language, words in lists:
        words = json.loads(words)
        assert len(words) == len(keys) and all(words), language
        assert [i for i, w in enumerate(words) if "%1" in w] == ([] if named is None else [named]), language
    used = "".join(p.read_text() for p in package.rglob("*.qml")) + (LOOK / "taskbar.py").read_text() * (package == MENU)          # the bar's menu shares two words with the start menu
    assert [k for k in keys if not re.search(rf"\bwords\.{k}\b", used)] == [], "a word that nobody shows"
    assert set(re.findall(r"\bwords\.(\w+)", used.replace("words.js", ""))) - set(keys) <= {"quiet"}, "a word that is in no list"


QMLS = sorted([*MENU.rglob("*.qml"), *STATUS.rglob("*.qml"), *PARTS.glob("*.qml"), *LOOKS.rglob("*.qml"), *(LOOK / "taskbar").glob("*.qml"), *(LOOK / "files/usr/lib64/qt6/qml/org/kde").rglob("*.qml")])


# The measures that every screen shares, whoever draws it. A new one belongs in packaging/look/README.md first, for all of them.
MEASURES = {
    "radius": ({0, 4, 8, 12, 16}, {"height / 2", "width / 2"}),                        # small things, what is pressed, windows and the bar's buttons, what floats; and switches and sliders
    "spacing": ({0, 1, 2, 4, 6, 8, 10, 12, 16, 24, 32, 48}, set()),
    "iconSize": ({16, 22}, set()),
    "weight": ({400, 600}, {"Font.DemiBold", "Font.Normal"}),
    "duration": ({0}, {"Kirigami.Units.shortDuration", "Kirigami.Units.shortDuration / 2", "Kirigami.Units.longDuration", "Kirigami.Units.longDuration / 2", "Kirigami.Units.veryLongDuration"}),
    r"easing\.type": (set(), {"Easing.OutCubic"}),
    "pixelSize": (set(), set()),
    "pointSize": (set(), {"Application.font.pointSize", "Application.font.pointSize * 0.9", "Application.font.pointSize * 1.35", "Application.font.pointSize * 0.77"}),        # in Fonts.qml, which everybody else asks
}
# what turns or breathes while something is awaited has times of its own, the time of day on a locked screen is read from across the room, and the picture between start and sign-in keeps the pace of the start
# The corner of a tile is the one of the drawn tiles (draw/icons.py), which are as large as the program shows them
OTHER_TIMES = {"Tile.qml": {"radius": {"tile.width * 0.225"}}, "Busy.qml": {"duration": {"1000"}}, "Skeleton.qml": {"duration": {"700"}, r"easing\.type": {"Easing.InOutSine"}}, "Clock.qml": {"pointSize": {"Application.font.pointSize * 6.4"}}, "Splash.qml": {"duration": {"700", "420", "250", "root.still", "root.stage >= 5"}}}


@pytest.mark.parametrize("file", QMLS + [f for f in QMLS_ALL if any(part in str(f) for part in ("signin", "sign-in", "/shells/"))], ids=lambda f: f"{f.parent.parent.parent.name}-{f.stem}")
def test_a_file_keeps_to_the_measures_that_all_screens_share(file):
    """Seven pieces of work are one design only while nobody picks a corner, a time or a size of letters of their own."""
    text = re.sub(r"//[^\n]*", "", file.read_text())
    assert "Kirigami.Theme.smallFont" not in text, "in the bar and its pop-ups KDE makes it smaller than anywhere else: Fonts.small"
    for name, (numbers, words) in MEASURES.items():
        words = words | OTHER_TIMES.get(file.name, {}).get(name, set())
        for value in re.findall(rf"(?<![\w.]){name}: ([^;,\n}}]+)", text):
            for choice in re.split(r" \? | : ", value.strip()):
                fits = float(choice) in numbers if re.fullmatch(r"[\d.]+", choice) else choice in words or re.fullmatch(r"!?[a-z]\w*(\.\w+)*", choice) and "Theme" not in choice
                assert fits or choice in words, f"{name}: {value.strip()}"


def test_nothing_turns_behind_a_game():
    """KWin makes a picture for everything that moves, also behind a full-screen window (KI-724): what has no end asks whether its screen is covered."""
    endless = [f for f in LOOK.rglob("*.qml") if "Animation.Infinite" in f.read_text()]
    assert {f.name for f in endless} >= {"Busy.qml", "Skeleton.qml", "Endless.qml"}
    for file in endless:
        for runs in re.findall(r"running: ([^\n]*)\n\s*loops: Animation\.Infinite", text := file.read_text()):
            assert re.search(r"!Standing\.covered\((\w+)\.Screen\)", runs) and "Window.visibility !== Window.Hidden" in runs, f"{file.name}: {runs}"
        assert len(re.findall(r"running: [^\n]*\n\s*loops: Animation\.Infinite", text)) == text.count("Animation.Infinite"), file.name
    assert any("BusyIndicator { running: !Standing.covered(Screen) }" in new for _, new in taskbar.CHANGES["main.qml"]), "the ring of a program that starts"
    status = SHARE / "plasma/plasmoids/org.kde.plasma.volume/contents/ui"
    assert re.search(r"(?m)^    Games \{\}$", (status / "main.qml").read_text()) and "Standing.games = found" in (status / "Games.qml").read_text(), "somebody writes down which screens are covered"
    for file in [*LOOK.rglob("org/tgos/signin/*.qml"), *LOOK.rglob("org/tgos/look/*.qml")]:
        assert "org.kde.taskmanager" not in file.read_text(), "the sign-in and the lock use these files too, and have no windows to ask for"


def test_the_pictures_of_a_pop_up_have_one_size_of_page():
    """A pop-up that changes from one picture to another keeps the first one's page for the pieces of the second (KDE bug 530200): with two sizes, its edge stands in the wrong place."""
    style = LOOK / "files/usr/share/plasma/desktoptheme/tgos"
    pages = {re.search(r'viewBox="([^"]+)"', gzip.open(p, "rt").read())[1] for p in style.rglob("*.svgz") if p.name in ("tooltip.svgz", "background.svgz")}
    assert len(pages) == 1
    bars = {re.search(r'viewBox="([^"]+)"', gzip.open(p, "rt").read())[1] for p in style.rglob("panel-background.svgz")}
    assert len(bars) == 1


def without_words(text):
    """The file without its remarks and with every piece of text empty, so that only the program is left."""
    return re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'|`[^`]*`|//[^\n]*|/\*.*?\*/', lambda m: "" if m[0].startswith("/") else '""', text, flags=re.S)


@pytest.mark.parametrize("file", QMLS, ids=lambda f: f"{f.parent.parent.parent.name}-{f.stem}")
def test_a_file_of_the_bar_is_whole(file):
    """A bracket too many leaves an empty place in the bar. The lab starts the real thing; this finds the simplest slip in a second."""
    open_, pairs = [], {")": "(", "]": "[", "}": "{"}
    text = without_words(file.read_text())
    assert not re.search(r'(?<!")"(?!")', text.replace('""', "")), "a text without its end"
    for number, line in enumerate(text.split("\n"), 1):
        for sign in re.findall(r"[(){}\[\]]", line):
            if sign in "([{":
                open_.append(sign)
            else:
                assert open_ and open_.pop() == pairs[sign], f"line {number}: {sign} closes nothing"
    assert not open_, "something stays open"
    ids = re.findall(r"\bid: (\w+)", text)
    assert len(ids) == len(set(ids)), "two things have one name"


def test_the_bars_files_name_only_what_is_there():
    named = {m[0]: m[1] for m in re.findall(r"^(?:singleton )?(\w+) 1\.0 (\w+\.qml)$", (PARTS / "qmldir").read_text(), re.M)}
    assert named == {p.stem: p.name for p in PARTS.glob("*.qml")} and (PARTS / "qmldir").read_text().startswith("module org.tgos.look\n")
    for package in MENU, STATUS:
        ui = package / "contents/ui"
        assert {p.suffix for p in ui.iterdir()} == {".qml", ".js"}
        here, used = {p.stem for p in ui.glob("*.qml")}, set()
        for file in ui.glob("*.qml"):
            types_ = set(re.findall(r"(?<![\w.])([A-Z]\w+) \{", without_words(file.read_text())))
            used |= types_
            if types_ & set(named):
                assert "import org.tgos.look" in file.read_text(), file.name
        assert here - used == {"main"}, "a file that nobody uses"
    files = [*MENU.rglob("*.qml"), *STATUS.rglob("*.qml"), *PARTS.glob("*.qml")]
    knobs = "Knob.qml", "Slide.qml"                              # the knob of a switch and of a slider is white in light and dark
    colors = [(p.name, c) for p in files for c in re.findall(r'color: "(?!transparent)[^"]*"|#[0-9a-fA-F]{6}', p.read_text()) if p.name != "Tile.qml" and (p.name not in knobs or c != 'color: "white"')]
    assert not colors, "colors come from the scheme, or the menu can't be read in the other one"
    # these run on the clock of the first screen (too fast on the second one) or never end when a value changes at each picture; the last is the first screen's scale
    loose = "Animator", "SpringAnimation", "SmoothedAnimation", "velocity:", "Screen.devicePixelRatio"
    assert [(p.name, w) for p in QMLS for w in loose if w in without_words(p.read_text())] == []
    shell = LOOK / "files/usr/share/plasma/shells/org.kde.plasma.desktop/contents"
    assert {p.name for p in shell.iterdir()} == {"lockscreen", "logout"}, "a copy of a file of KDE's shell that no longer fits the base leaves the PC without a bar (these two have a way back)"
    fixed = [(p.name, d) for p in files for d in re.findall(r"duration: \d+", p.read_text()) if p.name not in ("Skeleton.qml", "Busy.qml")]
    assert not fixed, "movements follow the system's speed, and stop where a person turned them off"


def test_what_is_pressed_answers():
    """A person never wonders whether a press did anything."""
    for file in [*MENU.rglob("*.qml"), *STATUS.rglob("*.qml")]:
        text = without_words(file.read_text())
        text = re.sub(r"MouseArea \{ anchors\.fill: parent; visible: settling\.running;[^}]*\}", "", text)         # it only keeps presses away
        assert not re.search(r"\bMouseArea \{|\bTapHandler \{", text) or re.search(r"\bPress \{|\bpressed\b", text), f"{file.name}: a place that can be pressed and shows nothing"


DOLPHIN = """# a comment
[Desktop Entry]
Name=Dolphin
Name[de]=Dolphin
Name[en_GB]=Dolphin
Exec=dolphin %u
GenericName=File Manager
GenericName[de]=Dateiverwaltung
GenericName[en_GB]=File Manager
Actions=new;

[Desktop Action new]
Name=New Window
Name[de]=Neues Fenster
"""


def test_a_program_of_the_system_is_named_after_what_it_does():
    names = program(LOOK / "names.py")
    text = names.named(DOLPHIN, "Files")
    entry, action = text.split("\n[Desktop Action new]\n")
    assert entry == "# a comment\n[Desktop Entry]\nName=Files\nName[de]=Dateiverwaltung\nGenericName=Dolphin\nX-TGOS-ProgramName=Dolphin\nExec=dolphin %u\nActions=new;\n"
    assert action == DOLPHIN.split("\n[Desktop Action new]\n")[1], "the menu of its icon was changed too"
    assert names.named(text, "Files") == text, "a second run loses the other languages"
    assert names.hidden(names.hidden(DOLPHIN)).count("NoDisplay=true") == 1
    assert len(set(names.NAMES.values())) == len(names.NAMES), "two programs have one name"


def test_no_language_gets_a_sentence_for_a_name():
    names = program(LOOK / "names.py")
    spoken = set(re.findall(r"^    (\w+): \[", (MENU / "contents/ui/words.js").read_text(), re.M)) - {"en"}
    assert set(names.SHORT) < set(names.NAMES.values()) and all(set(said) <= spoken and max(map(len, said.values())) <= 27 for said in names.SHORT.values())
    entry = "[Desktop Entry]\nName=Spectacle\nGenericName=Screenshot Tool\nGenericName[de]=Dienstprogramm für Bildschirmfotos\nGenericName[el]=Στιγμιότυπα\n"
    said = names.named(entry, "Screenshot")
    assert "Name[de]=Bildschirmfoto\n" in said and "Name[el]=Στιγμιότυπα\n" in said and "Dienstprogramm" not in said


@pytest.mark.parametrize("language", ["", "hu", *check.LANGUAGES])
def test_what_windows_calls_a_program_finds_it_in_every_language(language):
    """KDE's search reads the keywords of one language only, splits at blanks what was typed, and wants for each part a keyword that begins with it (servicerunner.cpp of Plasma 6.8.4)."""
    names = program(LOOK / "names.py")
    text = "# a comment\n[Desktop Entry]\nName=System Monitor\nKeywords=task;manager;cpu;\nKeywords[de]=prozess;speicher;\nKeywords[fr]=tâche ; gestionnaire ;\nKeywords[hu]=feladat;kezelő\nExec=x\n\n[Desktop Action a]\nName=Open\n"
    for name, words in names.SEARCHED.items():
        assert set(words) == {"en", *check.LANGUAGES} and name in names.NAMES
        said = names.searched(text, words)
        assert names.searched(said, words) == said and [x for x in said.split("\n") if not x.startswith("Keywords")] == [x for x in text.split("\n") if not x.startswith("Keywords")]
        entry = said.split("\n[Desktop Action")[0]
        keywords = dict(re.findall(r"(?m)^Keywords(?:\[(\w+)\])?=(.*);$", entry))
        found = keywords[language].split(";")
        assert "" not in found and found == [x.strip() for x in found] and len(found) == len(set(found))
        for typed in (words["en"], words.get(language, "")):
            assert all(any(x.lower().startswith(part.lower()) for x in found) for part in typed.split()), typed
    assert "speicher" in keywords["de"] and "gestionnaire" in keywords["fr"] and "cpu" in keywords["nb"], "KDE's own words stay"


@pytest.mark.parametrize("before, after", [
    ("Name=x\n", "Keywords=task;manager;\nName=x\n"), ("Keywords=\nExec=foo;bar\n", "Keywords=task;manager;\nExec=foo;bar\n"), ("Name=x\nKeywords=a;task", "Keywords=a;task;manager;\nName=x\n"),
    ("Name=x\n\n[Desktop Action a]\nKeywords=b;\n", "Keywords=task;manager;\nName=x\n\n[Desktop Action a]\nKeywords=b;\n")], ids=["none", "empty", "last line", "of an action"])
def test_words_for_the_search_touch_nothing_else(before, after):
    assert program(LOOK / "names.py").searched("[Desktop Entry]\n" + before, {"en": "Task Manager"}) == "[Desktop Entry]\n" + after


def test_the_build_stops_when_a_language_has_no_name_for_a_program(base):
    file = base / "usr/share/applications/io.github.kolunmi.Bazaar.desktop"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("[Desktop Entry]\nName=Bazaar\nGenericName=App Store\n\n[Desktop Action new]\nName=New\nName[de]=Neu\n")
    assert len(check.after(base)) == len(check.LANGUAGES)
    program(LOOK / "names.py").main(base)
    assert check.after(base) == []


def test_a_language_keeps_the_name_that_only_its_own_name_says():
    """RL-45: Spanish has a name for Bazaar and no word for what it is. The English one in its place would be worse than before."""
    names = program(LOOK / "names.py")
    entry = "[Desktop Entry]\nName=Bazaar\nName[es]=Bazar\nName[ar]=بازار\nName[de]=Basar\nName[fr]=Bazaar\nName[en_GB]=Bazar\nGenericName=App Store\nGenericName[de]=Programmverwaltung\n"
    said = names.named(entry, "Code Editor")                    # a name for which TGOS has no words of its own
    assert dict(re.findall(r"^Name\[(\w+)\]=(.*)$", said, re.M)) == {"es": "Bazar", "ar": "بازار", "de": "Programmverwaltung"}, "French says the English name and gets the new one"
    assert "Name[sa]" not in names.named("[Desktop Entry]\nName=KWalletManager\nName[sa]=KWalletManager इति\n", "Passwords"), "a name with the English one in it says no more than that"
    assert "केआरएफबी" not in names.named("[Desktop Entry]\nName=Krfb\nName[nds]=KRfb\nName[hi]=केआरएफबी\n", "Desktop Sharing"), "K-R-F-B in other letters is no name"
    assert "Name[es]=Captura de pantalla\n" in names.named("[Desktop Entry]\nName=Spectacle\nName[es]=Espectáculo\n", "Screenshot"), "TGOS's own word goes first"


def test_the_names_are_written_where_a_base_has_the_program_and_nowhere_else(tmp_path):
    names, apps = program(LOOK / "names.py"), tmp_path / "usr/share/applications"
    apps.mkdir(parents=True)
    (apps / "org.kde.dolphin.desktop").write_text(DOLPHIN)
    (apps / "org.kde.kmenuedit.desktop").write_text(DOLPHIN)
    names.main(tmp_path)
    assert sorted(p.name for p in apps.iterdir()) == ["org.kde.dolphin.desktop", "org.kde.kmenuedit.desktop"]
    assert "Name=Files\n" in (apps / "org.kde.dolphin.desktop").read_text() and "NoDisplay=true\n" in (apps / "org.kde.kmenuedit.desktop").read_text()


def test_the_bar_draws_the_ground_of_its_buttons_and_the_picture_has_the_dots():
    """At 175 % on a real PC the edge of the picture's ground looked coarse. Without a piece of its own a state would fall back on KDE's names, with the ground of the picture under ours."""
    drawn = gzip.decompress((SHARE / "plasma/desktoptheme/tgos/widgets/tasks.svgz").read_bytes()).decode()
    piece = {name: rest for name, rest in re.findall(r'<g id="([^"]+)"[^>]*>(.*?)</g>', drawn, re.S)}
    for at in ("", "north-", "west-", "east-"):
        for state in ("normal", "minimized", "focus", "attention", "normal-hover", "minimized-hover", "focus-hover", "attention-hover", "hover", "launcher-hover"):
            for part in ("center", "top", "bottom", "left", "right", "topleft", "topright", "bottomleft", "bottomright"):
                mark = piece[f"mark-{at}{state}-{part}"]
                assert not re.search(r'<(?:rect|path)(?![^>]*(?:fill="none"|rx=))', mark), "no ground"
            assert sum(piece[f"mark-{at}{state}-{part}"].count("rx=") for part in ("top", "bottom", "left", "right")) == (not state.endswith("hover") or "-" in state and state != "launcher-hover")
    task = "".join(new for _, new in taskbar.CHANGES["Task.qml"])
    assert 'names.map(name => "mark-" + name), ...names]' in task and "enabled: !icon.pressed" in task, "a press shows at once"


def test_the_dot_comes_with_the_window_and_not_with_the_loading_circle():
    """The circle turns where the dot is, and a dot says that a window is open. A program that starts has the place of a pinned one until then."""
    when = next(new for old, new in taskbar.CHANGES["Task.qml"] if "when:" in old)
    assert "IsLauncher || task.model.IsStartup" in when
    task = "".join(new for _, new in taskbar.CHANGES["Task.qml"])
    assert "onMarkedChanged: if (marked) { comes.restart() }" in task and task.count("to: 1; duration: Kirigami.Units.longDuration") == 2, "whole at its end, and at once for those who have turned movement off"
