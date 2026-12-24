"""TGOS's own look (packaging/look): the drawn files are the drawing programs' output, everything can be read, every name leads to a file, and an old account keeps what its owner arranged."""
import configparser
import gzip
import hashlib
import importlib.util
import itertools
import json
import re
import shutil
import sqlite3
import subprocess
import sys
import time
import types
import xml.etree.ElementTree as ET
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

LOOK = Path(__file__).resolve().parent.parent / "packaging/look"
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


@pytest.mark.parametrize("draw, where", [("colors.py", "color-schemes"), ("style.py", "plasma/desktoptheme/tgos")])
def test_the_drawn_files_are_what_the_programs_draw(draw, where, tmp_path):
    subprocess.run([sys.executable, "-I", LOOK / "draw" / draw, tmp_path], check=True)
    drawn, kept = tree(tmp_path), tree(SHARE / where)
    by_hand = {n for n in kept if n in ("metadata.json", "plasmarc")}
    assert drawn and set(drawn) == set(kept) - (by_hand - set(drawn)), "a file was added, renamed or taken out by hand"
    assert [n for n in drawn if drawn[n] != kept[n]] == [], "changed by hand, or the program was changed and not run again"


def schemes():
    for path in sorted((SHARE / "color-schemes").glob("*.colors")):
        text = configparser.RawConfigParser(strict=True)
        text.optionxform = str
        text.read_string(path.read_text().replace("[Colors:Header][Inactive]", "[Colors:Header/Inactive]"))
        yield path.stem, text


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


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    """The look over a small copy of the base's settings."""
    root = tmp_path_factory.mktemp("root")
    xdg = root / "etc/xdg"
    (xdg / "gtk-3.0").mkdir(parents=True)
    (xdg / "gtk-2.0").mkdir()
    (xdg / "kdeglobals").write_text("[General]\nTerminalApplication=konsole\nfont=Noto Sans,10\n\n[KDE]\nLookAndFeelPackage=com.valve.vapor.desktop\nSingleClick=false\n")
    (xdg / "gtk-3.0/settings.ini").write_text("[Settings]\ngtk-theme-name=Vapor\ngtk-cursor-theme-name=x\n")
    (xdg / "gtk-2.0/gtkrc").write_text('gtk-theme-name="Vapor"\ngtk-font-name="x"\n')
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
    named = re.findall(r"=(/usr/share/(?:wallpapers|icons)/\S+)", "".join(p.read_text() for p in (installed / "etc/xdg").rglob("*") if p.is_file())
                       + "".join(p.read_text() for p in (installed / "usr/lib/plasmalogin").rglob("*.conf")))
    assert len(named) >= 3
    ours = [n for n in named if "org.tgos.Dashboard.svg" not in n]       # that one is the dashboard's own
    assert [n for n in ours if not (installed / n.lstrip("/")).exists()] == []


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


def test_nothing_outside_the_folder_needs_the_look():
    """A version without the look is a build without the folder."""
    repo = LOOK.parent.parent
    said = subprocess.run(["grep", "-rlE", r"org\.tgos\.(dark|light)|look-for-this-account|TGOSDark|TGOSLight", "image", "packaging", "src", "data"], cwd=repo, capture_output=True, text=True).stdout.split()
    assert [f for f in said if not f.startswith("packaging/look/") and "__pycache__" not in f] == []


# -- an account from before the look ----------------------------------------------------------------------------------------------------------------------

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
SHELL = "[PlasmaViews][Panel 2]\nfloating=0\n\n[PlasmaViews][Panel 2][Defaults]\nthickness=46\n"


def start(tmp_path, text, shell=SHELL, locale="en_US.UTF-8"):
    files = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc", tmp_path / "plasmashellrc"
    files[0].write_text(text)
    if shell is not None:
        files[1].write_text(shell)
    account.main(tmp_path, locale)
    return tuple(account.Settings(f.read_text() if f.exists() else "") for f in files)


def bar(desktop, number=2):
    order = desktop.get(f"[Containments][{number}][General]", "AppletOrder").split(";")
    return [desktop.get(f"[Containments][{number}][Applets][{n}]", "plugin").rsplit(".", 1)[-1] for n in order]


def test_the_panel_of_an_old_account_becomes_the_floating_bar(tmp_path):
    desktop, shell = start(tmp_path, DESKTOP.format("/usr/share/wallpapers/convergence.jxl") + panel(BASE) + PINS + INSIDE)
    assert bar(desktop) == ["kickoff", "pager", "panelspacer", "icontasks", "panelspacer", "systemtray", "digitalclock"]
    assert desktop.get("[Containments][2][Applets][5][Configuration][General]", "launchers") == "applications:steam.desktop,preferred://filemanager"
    assert desktop.get("[Containments][2][Applets][7][Applets][31]", "plugin") == "org.kde.plasma.clipboard"
    assert desktop.get("[Containments][1][Wallpaper][org.kde.image][General]", "Image") == account.NEW_PICTURE and (SHARE / "wallpapers/TGOS").is_dir()
    assert desktop.get("[Containments][2][Applets][23][Configuration][Appearance]", "customDateFormat") == "ddd MMM d"
    assert (shell.get("[PlasmaViews][Panel 2]", "floating"), shell.get("[PlasmaViews][Panel 2][Defaults]", "thickness")) == ("1", "52")
    numbers = re.findall(r"^\[Containments\]\[2\]\[Applets\]\[(\d+)\]$", desktop.text(), re.M)
    assert len(numbers) == len(set(numbers)) and {"32", "33"} <= set(numbers), "a number that is taken inside the tray is not given twice"
    kept = tmp_path / "plasma-org.kde.plasma.desktop-appletsrc.before-tgos-look"
    assert "showdesktop" in kept.read_text() and "showdesktop" not in desktop.text()


def test_the_bar_of_the_old_account_is_the_bar_of_a_new_one(tmp_path):
    """The two are written in two places."""
    script = (LOOKS / NAMES[0] / "contents/layouts/org.kde.plasma.desktop-layout.js").read_text()
    new = [m for m in re.findall(r'bar\.addWidget\("org\.kde\.plasma\.(\w+)"\)', script) if m != "kimpanel"]
    desktop, shell = start(tmp_path, panel(BASE))
    assert bar(desktop) == new
    face = "[Containments][2][Applets][23][Configuration][Appearance]"
    for key, value in re.findall(r'clock\.writeConfig\("(\w+)", ("?[\w ]+"?)\)', script):
        want = {"dateDisplayFormat": "BesideTime"}.get(key, value.strip('"'))
        assert desktop.get(face, key) == want, key
    assert re.search(r"bar\.height = (\d+);", script)[1] == shell.get("[PlasmaViews][Panel 2][Defaults]", "thickness")


@pytest.mark.parametrize("what, text", [
    ("two panels", panel(BASE) + panel({40: "digitalclock"}, number=39, location=3)), ("a panel at the top", panel(BASE, location=3)), ("a panel at the side", panel(BASE, location=5)),
    ("a panel with a spacer", panel({**BASE, 30: "panelspacer"})), ("no start button", panel({n: k for n, k in BASE.items() if k != "kickoff"})),
    ("no program list", panel({n: k for n, k in BASE.items() if k != "icontasks"})), ("the start button at the right", panel(BASE, order=[5, 3, 7, 23])),
    ("two program lists", panel({**BASE, 30: "taskmanager"})), ("no panel", DESKTOP.format("/usr/share/wallpapers/Next/")), ("an empty file", ""), ("not a settings file", "\0\1 [ = ]\n[Containments\n=\n"),
])
def test_what_a_person_arranged_stays(what, text, tmp_path):
    start(tmp_path, text)
    assert (tmp_path / "plasma-org.kde.plasma.desktop-appletsrc").read_text() == text and (tmp_path / "plasmashellrc").read_text() == SHELL
    assert not list(tmp_path.glob("*.before-tgos-look")) and not list(tmp_path.glob("*.new"))


def test_parts_that_a_person_added_keep_their_side(tmp_path):
    desktop, _ = start(tmp_path, panel({**BASE, 40: "weather", 41: "trash"}, order=[3, 40, 5, 6, 41, 7, 23, 24, 99]))
    assert bar(desktop) == ["kickoff", "weather", "panelspacer", "icontasks", "panelspacer", "trash", "systemtray", "digitalclock", "pager"]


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


@pytest.mark.parametrize("locale, order", [("de_DE.UTF-8", "ddd d MMM"), ("en_GB.UTF-8", "ddd d MMM"), ("ja_JP.UTF-8", "ddd MMM d"), ("", "ddd d MMM")])
def test_the_date_is_in_the_order_of_the_language(locale, order, tmp_path):
    desktop, _ = start(tmp_path, panel(BASE), locale=locale)
    assert desktop.get("[Containments][2][Applets][23][Configuration][Appearance]", "customDateFormat") == order


def test_an_account_without_settings_of_the_shell_gets_them(tmp_path):
    _, shell = start(tmp_path, panel(BASE), shell=None)
    assert shell.get("[PlasmaViews][Panel 2]", "floating") == "1" and not (tmp_path / "plasmashellrc.before-tgos-look").exists()


def test_names_that_are_no_text_stay_as_they_are(tmp_path):
    raw = panel(BASE).encode() + b"[Containments][2][Applets][5][Configuration][General]\nlaunchers=file:///a\xff\xfeb.desktop\n"
    (tmp_path / "plasma-org.kde.plasma.desktop-appletsrc").write_bytes(raw)
    account.main(tmp_path, "en_US")
    assert b"launchers=file:///a\xff\xfeb.desktop\n" in (tmp_path / "plasma-org.kde.plasma.desktop-appletsrc").read_bytes()


# -- the file that Plasma reads before it starts ----------------------------------------------------------------------------------------------------------

@pytest.fixture
def login(tmp_path):
    """plasma-workspace/env/tgos-look.sh as startplasma reads it, with the system's folders moved to a test folder."""
    system = tmp_path / "system"
    for name in NAMES:
        at = system / "usr/share/plasma/look-and-feel" / name / "contents"
        at.mkdir(parents=True)
        shutil.copy(LOOKS / name / "contents/defaults", at)
    (system / "usr/libexec/tgos").mkdir(parents=True)
    shutil.copy2(LOOK / "files/usr/libexec/tgos/look-for-this-account", system / "usr/libexec/tgos")
    (system / "usr/libexec/tgos/look-for-this-account").chmod(0o755)
    script = system / "tgos-look.sh"
    script.write_text((LOOK / "files/etc/xdg/plasma-workspace/env/tgos-look.sh").read_text().replace("/usr/", f"{system}/usr/"))
    home = tmp_path / "a home"
    (home / ".config").mkdir(parents=True)

    def run():
        done = subprocess.run(["sh", "-c", f'. "{script}"; echo "went on"; set | grep ^tgos_ || :'], env={"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8"}, capture_output=True, text=True, timeout=30)
        assert (done.stdout, done.stderr) == ("went on\n", ""), "the file says something, stops the start or leaves names behind"
        return home / ".config"
    run.system = system
    return run


def test_an_old_account_is_changed_once(login):
    config = login()                                             # nothing there yet: a new account
    file = config / "plasma-org.kde.plasma.desktop-appletsrc"
    file.write_text(panel(BASE))
    login()
    assert file.read_text() == panel(BASE), "the account's first start had passed"
    (config / "tgos/look-1").unlink()
    login()
    assert "panelspacer" in file.read_text()
    file.write_text(panel(BASE))
    login()
    assert file.read_text() == panel(BASE), "a person who goes back to the old panel keeps it"


@pytest.mark.parametrize("name, again", [(NAMES[0], True), (NAMES[1], True), ("org.kde.breeze.desktop", False), ("../../../etc", False), ("", False)])
def test_an_update_of_the_look_reaches_an_account(name, again, login):
    config = login()
    (config / "kdedefaults").mkdir()
    package = config / "kdedefaults/package"
    package.write_text(name + "\n")
    login()
    assert package.exists() != again
    package.write_text(name + "\n")
    login()
    assert package.exists(), "nothing changed since"
    if again:
        defaults = login.system / "usr/share/plasma/look-and-feel" / name / "contents/defaults"
        defaults.write_text(defaults.read_text() + "\n[x][y]\nz=1\n")
        login()
        assert not package.exists()


def test_a_full_disk_or_a_locked_folder_does_not_stop_the_login(login):
    config = login()
    shutil.rmtree(config / "tgos")
    (config / "tgos").write_text("a file where the folder should be")
    done = subprocess.run(["sh", "-ec", f'. "{login.system}/tgos-look.sh"; echo "went on"'], env={"HOME": str(config.parent), "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=30)
    assert done.stdout == "went on\n", done.stderr


# -- the start menu ----------------------------------------------------------------------------------------------------------------------------------------

MENU = SHARE / "plasma/plasmoids/org.kde.plasma.kickoff"


@pytest.fixture(scope="module")
def recent():
    """recent-games with the repository's readers instead of the installed ones."""
    path = LOOK / "files/usr/libexec/tgos/recent-games"
    module = types.ModuleType("recent_games")
    text = path.read_text()
    assert text.count("/usr/lib/tgos/src") == 1
    exec(compile(text.replace("/usr/lib/tgos/src", str(LOOK.parent.parent / "src")), str(path), "exec"), module.__dict__)
    return module


NOW = time.time()
JPEG = b"\xff\xd8\xff\xe0 a picture"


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
    (base / file).write_text(json.dumps({key: [*games, {"app_name": app, "title": title, "is_installed": True, **more}]}))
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
    assert [(g["name"], g["open"]) for g in found] == [("Newest", "steam://rungameid/11"), ("An Epic game", "heroic://launch?appName=Quail&runner=legendary"), ("A GOG game", "heroic://launch?appName=1207658924&runner=gog")]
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


@pytest.mark.parametrize("kind", ["missing", "folder", "empty", "too large", "link away"])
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
    elif kind == "link away":
        at.symlink_to(tmp_path / "nowhere")
    assert [g["picture"] for g in recent.recent(tmp_path)] == [""]


def test_an_account_without_games(recent, tmp_path, capsys):
    assert recent.recent(tmp_path) == [] and list(tmp_path.iterdir()) == []


def test_the_start_menu_stands_in_the_place_of_kdes(installed, tmp_path):
    """Plasma takes the compiled menu as long as it is there; with it gone, the package of the same name."""
    about = json.loads((MENU / "metadata.json").read_text())
    assert about["KPlugin"]["Id"] == MENU.name and about["X-Plasma-Provides"] == ["org.kde.plasma.launchermenu"], "the key with the logo finds the menu by this"
    compiled = tmp_path / "usr/lib64/qt6/plugins/plasma/applets/org.kde.plasma.kickoff.so"
    compiled.parent.mkdir(parents=True)
    compiled.touch()
    compiled.with_name("org.kde.plasma.kicker.so").touch()
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert [p.name for p in compiled.parent.iterdir()] == ["org.kde.plasma.kicker.so"]
    assert not list(tmp_path.rglob("__pycache__")) and (tmp_path / "usr/libexec/tgos/recent-games").stat().st_mode & 0o777 == 0o755
    assert "bar.addWidget(\"org.kde.plasma.kickoff\")" in (LOOKS / NAMES[0] / "contents/layouts/org.kde.plasma.desktop-layout.js").read_text()


def test_every_language_has_every_word():
    text = (MENU / "contents/ui/words.js").read_text()
    keys = len(re.findall(r'"', text.split("const KEYS")[1].split("]")[0])) // 2
    lists = re.findall(r"^    (\w+): (\[.*\]),$", text, re.M)
    assert len(lists) >= 20
    for language, words in lists:
        words = json.loads(words)
        assert len(words) == keys and all(words) and "%1" in words[3], language


def test_the_menus_files_name_only_what_is_there():
    ui = MENU / "contents/ui"
    here = {p.stem for p in ui.glob("*.qml")}
    assert {"main", "Menu", "Entry", "Game", "Press", "Skeleton", "Actions"} == here
    colors = [(p.name, c) for p in ui.glob("*.qml") for c in re.findall(r'color: "(?!transparent)[^"]*"|#[0-9a-fA-F]{6}', p.read_text())]
    assert not colors, "colors come from the scheme, or the menu can't be read in the other one"
    fixed = [(p.name, d) for p in ui.glob("*.qml") for d in re.findall(r"duration: \d+", p.read_text()) if p.name != "Skeleton.qml"]
    assert not fixed, "movements follow the system's speed, and stop where a person turned them off"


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
    assert entry == "# a comment\n[Desktop Entry]\nName=Files\nName[de]=Dateiverwaltung\nGenericName=Dolphin\nExec=dolphin %u\nActions=new;\n"
    assert action == DOLPHIN.split("\n[Desktop Action new]\n")[1], "the menu of its icon was changed too"
    assert names.named(text, "Files") == text, "a second run loses the other languages"
    assert names.hidden(names.hidden(DOLPHIN)).count("NoDisplay=true") == 1
    assert len(set(names.NAMES.values())) == len(names.NAMES), "two programs have one name"


def test_the_names_are_written_where_a_base_has_the_program_and_nowhere_else(tmp_path):
    names, apps = program(LOOK / "names.py"), tmp_path / "usr/share/applications"
    apps.mkdir(parents=True)
    (apps / "org.kde.dolphin.desktop").write_text(DOLPHIN)
    (apps / "org.kde.kmenuedit.desktop").write_text(DOLPHIN)
    names.main(tmp_path)
    assert sorted(p.name for p in apps.iterdir()) == ["org.kde.dolphin.desktop", "org.kde.kmenuedit.desktop"]
    assert "Name=Files\n" in (apps / "org.kde.dolphin.desktop").read_text() and "NoDisplay=true\n" in (apps / "org.kde.kmenuedit.desktop").read_text()
