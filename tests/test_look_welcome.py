"""The first sign-in (packaging/look): who gets the welcome, what it leaves behind, when Steam and Setup Portal open, and the entry for the graphics cards."""
import ast
import configparser
import hashlib
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from importlib.machinery import SourceFileLoader
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
LOOK = REPO / "packaging/look"
FILES = LOOK / "files"
ENV = FILES / "etc/xdg/plasma-workspace/env"
SIGNS = "plasma-org.kde.plasma.desktop-appletsrc", "plasmashellrc", "kwinoutputconfig.json"        # what Plasma and its window manager write at an account's first start


def program(path):
    sys.dont_write_bytecode = True
    loader = SourceFileLoader("first_" + re.sub(r"\W", "_", path.stem), str(path))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


welcome = program(FILES / "usr/libexec/tgos/welcome")
check = program(LOOK / "check.py")
own = program(REPO / "image/build/own-name.py")

PORTAL = """[Desktop Entry]
Name=Bazzite Portal
Name[pl]=Bazzite Portal
Comment=Helps you setup Bazzite
Comment[pl]=Pomaga skonfigurować system Bazzite
Exec=yafti_gtk.py /usr/share/yafti/yafti.yml
Icon=io.github.ublue_os.yafti_gtk
Terminal=false
Type=Application
X-GNOME-Autostart-enabled=true
"""
STEAM = "[Desktop Entry]\nName=Steam\nExec=/usr/bin/bazzite-steam -silent\nType=Application\n"


def entry(path):
    text = configparser.RawConfigParser(strict=True)
    text.optionxform = str
    text.read_string(path.read_text())
    return text["Desktop Entry"] if "Desktop Entry" in text else text


# --- who gets it ----------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def sign_in(tmp_path):
    """plasma-workspace/env/tgos-first-sign-in.sh as startplasma reads it: in a shell that goes on afterward."""
    script, shipped, home = tmp_path / "tgos-first-sign-in.sh", tmp_path / "steam-at-sign-in.desktop", tmp_path / "a home"
    text = (ENV / "tgos-first-sign-in.sh").read_text()
    assert text.count("/usr/share/tgos/steam-at-sign-in.desktop") == 1 and str(welcome.STEAM) == "/usr/share/tgos/steam-at-sign-in.desktop"
    script.write_text(text.replace("/usr/share/tgos/steam-at-sign-in.desktop", str(shipped)))
    shipped.write_text(STEAM)
    home.mkdir()

    def run(**more):
        env = {"HOME": str(home), "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", **more}
        names = subprocess.run(["sh", "-c", "set"], env=env, capture_output=True, text=True).stdout
        done = subprocess.run(["sh", "-ec", f'. "{script}"; echo "went on"; set'], env=env, capture_output=True, text=True, timeout=20)
        said, there, left = done.stdout.partition("went on\n")
        assert (said, done.stderr) == ("", "") and there, f"the file says something or stops the start: {done}"
        assert {x.partition("=")[0] for x in left.splitlines()} - {x.partition("=")[0] for x in names.splitlines()} <= {"_", "OPTIND", "PIPESTATUS"}, "it leaves names behind"      # the last one is a variable of bash, which is `sh` on Fedora
        return welcome.times_shown(welcome.state_file(env))
    run.home, run.config = home, home / ".config"
    return run


def test_a_new_account_gets_the_welcome_and_the_answer_stays(sign_in):
    assert sign_in() == 0
    sign_in.config.mkdir()
    for name in SIGNS:                                           # the desktop has started now
        (sign_in.config / name).touch()
    assert sign_in() == 0, "whoever restarts before the end still gets it"
    (sign_in.home / ".local/state/tgos/welcome").write_text("done\n")
    assert sign_in() is None
    for name in SIGNS:
        (sign_in.config / name).unlink()
    assert sign_in() is None, "somebody who resets the desktop doesn't get it again"


@pytest.mark.parametrize("name", SIGNS)
def test_an_account_that_has_seen_a_desktop_does_not_get_it(sign_in, name):
    sign_in.config.mkdir()
    (sign_in.config / name).touch()
    assert sign_in() is None and (sign_in.home / ".local/state/tgos/welcome").read_text() == "done\n"


def test_an_account_with_its_folders_elsewhere_counts_the_same(sign_in, tmp_path):
    elsewhere = {"XDG_CONFIG_HOME": str(tmp_path / "c"), "XDG_STATE_HOME": str(tmp_path / "s")}
    (tmp_path / "c").mkdir()
    (tmp_path / "c/plasmashellrc").touch()
    assert sign_in(**elsewhere) is None and (tmp_path / "s/tgos/welcome").read_text() == "done\n"
    assert not (sign_in.home / ".local").exists()
    assert sign_in(XDG_CONFIG_HOME="not/a/whole/path") == 0


def test_a_home_that_cannot_be_written_stops_nothing(sign_in):
    (sign_in.home / ".local").write_text("a file")
    assert sign_in() is None


def test_the_welcome_is_decided_before_the_look_writes_the_new_accounts_settings(sign_in):
    """startplasma reads the folder in the order of the names. tgos-look.sh writes the bar's settings into a new account, and with them it looks like one that has been used."""
    order = sorted((x.name for x in ENV.glob("*.sh")), key=str.lower)
    assert order.index("tgos-first-sign-in.sh") < order.index("tgos-look.sh")
    sign_in.config.mkdir()
    (sign_in.config / "kdeglobals").write_text("[KDE]\nLookAndFeelPackage=org.tgos.dark.desktop\n")           # as /etc/xdg says it on a PC
    done = subprocess.run([sys.executable, "-I", "-B", FILES / "usr/libexec/tgos/look-for-this-account", sign_in.config], capture_output=True, text=True, timeout=20)
    assert done.returncode == 0 and (sign_in.config / "plasma-org.kde.plasma.desktop-appletsrc").exists() and sign_in() is None, "why the order matters"


def test_a_button_is_called_by_its_whole_name():
    """GTK takes a button's own word, "Open" three times, before the name that a program gives it, unless the button is told that the word is not its label."""
    text = (FILES / "usr/libexec/tgos/welcome").read_text()
    calls = []
    button = type("Button", (), {"reset_relation": lambda self, what: calls.append(what), "update_property": lambda self, what, value: calls.append((*what, *value))})()
    ns = {"Gtk": type("Gtk", (), {"AccessibleRelation": type("R", (), {"LABELLED_BY": "labeled by"}), "AccessibleProperty": type("P", (), {"LABEL": "label"})})}
    exec(compile(ast.Module([x for x in ast.parse(text).body if getattr(x, "name", "") == "named"], []), "welcome", "exec"), ns)
    ns["named"](button, "Open the Store")
    assert calls == ["labeled by", ("label", "Open the Store")] and 'named(button, f"Open {what}")' in text and 'named(self.install, "Install Heroic")' in text


def test_steam_waits_for_the_welcome_and_an_old_account_keeps_its_own(sign_in):
    mine = sign_in.config / "autostart/steam.desktop"
    mine.parent.mkdir(parents=True)
    mine.write_text(STEAM)
    sign_in()
    assert not mine.exists(), "a new account from a version without the welcome: Steam would open beside it"
    shutil.rmtree(sign_in.home / ".local")
    mine.write_text(STEAM.replace("-silent", "-bigpicture"))
    sign_in()
    assert mine.exists(), "somebody has written it"
    shutil.rmtree(sign_in.home / ".local")
    mine.write_text(STEAM)
    (sign_in.config / "plasmashellrc").touch()
    sign_in()
    assert mine.read_text() == STEAM


def test_setup_portal_opens_by_itself_only_for_who_switched_it_on(sign_in):
    """The two files that new accounts got: Bazzite's, and the same with TGOS's name in it. Setup Portal's own switch writes a third one."""
    tgos = PORTAL
    for name, old, new, *_ in own.EDITS:
        if name == own.AUTOSTART:
            tgos = tgos.replace(old, new)
    assert tgos != PORTAL
    file = sign_in.config / "autostart/bazzite-portal.desktop"
    file.parent.mkdir(parents=True)
    (sign_in.config / "plasmashellrc").touch()
    for text in PORTAL, tgos:
        assert hashlib.sha256(text.encode()).hexdigest() in (ENV / "tgos-first-sign-in.sh").read_text()
        file.write_text(text)
        sign_in()
        assert not file.exists()
    file.write_text(PORTAL.replace("Terminal=false\n", ""))
    sign_in()
    assert file.exists()


# --- the program without its window ---------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, times", [("waiting", 0), ("waiting\n", 0), ("waiting 2\n", 2), ("done\n", None), ("", None), ("waiting 1 2", None), ("waiting -1", None), ("waiting ünsinn", None), (None, None)])
def test_only_an_account_that_waits_is_shown_anything(tmp_path, text, times):
    if text is not None:
        (tmp_path / "x").write_text(text)
    assert welcome.times_shown(tmp_path / "x") == times


def test_the_state_is_written_whole_or_not_at_all(tmp_path, capsys):
    assert welcome.write(tmp_path / "a/b", "done\n") and (tmp_path / "a/b").read_text() == "done\n" and [p.name for p in (tmp_path / "a").iterdir()] == ["b"]
    (tmp_path / "file").touch()
    assert not welcome.write(tmp_path / "file/b", "done\n") and "welcome:" in capsys.readouterr().err


@pytest.mark.parametrize("env, line, stick, uid, there", [
    ({}, "quiet root=UUID=1 ostree=/x", False, 1000, True),
    ({"XDG_CURRENT_DESKTOP": "gamescope"}, "quiet", False, 1000, False),
    ({"XDG_CURRENT_DESKTOP": ""}, "quiet", False, 1000, False),
    ({"GAMESCOPE_WAYLAND_DISPLAY": "gamescope-0"}, "quiet", False, 1000, False),
    ({}, "quiet rd.live.image", False, 1000, False), ({}, "root=live:CDLABEL=TGOS", False, 1000, False), ({}, "inst.stage2=hd:LABEL=TGOS", False, 1000, False), ({}, "quiet", True, 1000, False),
    ({}, "quiet", False, 967, False),
], ids=["the desktop", "console mode", "nothing", "inside console mode", "live", "live from a disc", "the installer", "a stick", "the sign-in screen"])
def test_it_opens_on_the_desktop_of_an_ordinary_account_only(tmp_path, monkeypatch, env, line, stick, uid, there):
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/cmdline").write_text(line + "\n")
    if stick:
        (tmp_path / "run/initramfs/live").mkdir(parents=True)
    monkeypatch.setattr(os, "getuid", lambda: uid)
    assert welcome.on_the_desktop({"XDG_CURRENT_DESKTOP": "KDE", **env}, tmp_path) is there


@pytest.mark.parametrize("first, unit, waits", [(True, "inactive", True), (False, "active", True), (False, "activating", True), (False, "inactive", False), (False, "failed", False), (False, None, False)])
def test_it_waits_while_console_mode_is_on_the_screen(tmp_path, monkeypatch, first, unit, waits):
    """It needs a mouse, and it lay over console mode after a sign-in that opens it."""
    if first:
        (tmp_path / "tgos-console-first").touch()

    def answer(command, **how):
        assert command == ["systemctl", "--user", "is-active", "tgos-console-mode.service"]
        if unit is None:
            raise subprocess.TimeoutExpired(command, 5)
        return subprocess.CompletedProcess(command, 0, unit + "\n", "")
    monkeypatch.setattr(subprocess, "run", answer)
    assert welcome.console_mode({"HOME": str(tmp_path / "home"), "XDG_RUNTIME_DIR": str(tmp_path)}) is waits


def test_an_account_that_does_not_wait_needs_no_toolkit(tmp_path):
    """Nearly every sign-in: it ends at once, without a display and without the toolkit."""
    done = subprocess.run([sys.executable, "-I", "-B", FILES / "usr/libexec/tgos/welcome"], env={"HOME": str(tmp_path), "XDG_CURRENT_DESKTOP": "KDE"}, capture_output=True, text=True, timeout=20)
    assert (done.returncode, done.stdout, done.stderr) == (0, "", "") and not list(tmp_path.iterdir())


def test_the_switch_for_steam_puts_the_systems_own_file_there(tmp_path):
    env, shipped = {"HOME": str(tmp_path)}, tmp_path / "shipped"
    file = tmp_path / ".config/autostart/steam.desktop"
    shipped.write_text(STEAM)
    assert welcome.steam_at_sign_in(env, True, shipped) and file.read_text() == STEAM
    file.write_text("mine")
    assert welcome.steam_at_sign_in(env, True, shipped) and file.read_text() == "mine"
    assert not welcome.steam_at_sign_in(env, False, shipped) and not file.exists()
    assert not welcome.steam_at_sign_in(env, False, shipped)
    assert not welcome.steam_at_sign_in(env, True, tmp_path / "missing"), "nothing to start"


def test_an_installed_program_is_found_for_everybody_and_for_this_account(tmp_path):
    env, system = {"HOME": str(tmp_path / "home")}, tmp_path / "flatpak"
    assert not welcome.is_installed(welcome.HEROIC, env, system)
    for place in system, tmp_path / "home/.local/share/flatpak":
        (place / "app" / welcome.HEROIC / "current/active").mkdir(parents=True)
        assert welcome.is_installed(welcome.HEROIC, env, system)
        shutil.rmtree(place)


def test_it_runs_fixed_commands_only():
    """Nothing from the network, a file or the person gets into a command, and the installation is a unit of its own, so it outlives the window."""
    text = (FILES / "usr/libexec/tgos/welcome").read_text()
    assert "shell=True" not in text and "os.system" not in text and text.startswith("#!/usr/bin/python3 -I\n")
    unit = (FILES / "usr/lib/systemd/user" / welcome.HEROIC_UNIT).read_text()
    assert re.findall(r"(?m)^Exec.*", unit) == [f"ExecStart=/usr/bin/flatpak install --system --assumeyes --or-update flathub {welcome.HEROIC}"]
    assert re.search(r"(?m)^TimeoutStartSec=", unit), "an answer that never comes ends some day"


def test_what_a_person_reads():
    """Short sentences without a shout, and no other system's name for what is TGOS."""
    tree = ast.parse((FILES / "usr/libexec/tgos/welcome").read_text())
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(node):
            node.body[0].value.value = ""
    texts = [node.value for node in ast.walk(tree) if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.match(r"[A-Z][a-z']+ ", node.value)]
    assert {"Pick your look", "Where do you play?", "Setup is done"} <= set(texts)
    assert [x for x in texts if "Bazzite" in x or "!" in x or len(x) > 60 or re.search(r"\b(is|are|do|does|was|can)(n't| not)\b.*\bsorry\b|please", x, re.I)] == []


# --- what the window does, without a window --------------------------------------------------------------------------------------------------------------------

class Toolkit:
    """In place of GLib: a value is what it was made of, and what is to happen later happens when the test says so."""
    later = []

    @staticmethod
    def Variant(_kind, value):
        return value

    @classmethod
    def timeout_add(cls, _time, then):
        cls.later.append(then)
        return 1
    timeout_add_seconds = timeout_add


@pytest.fixture
def asked(monkeypatch):
    """Every question to the account's systemd, with the place for its answer."""
    said = []
    Toolkit.later = []
    monkeypatch.setattr(welcome, "GLib", Toolkit, raising=False)
    monkeypatch.setattr(welcome, "ask", lambda _name, _path, _interface, method, values, then=None: said.append((method, values, then)))
    return said


def test_somebody_presses_faster_than_the_desktop_changes(monkeypatch):
    """One command after the other, the last press wins, and what was pressed in between is left out."""
    runs = []
    monkeypatch.setattr(welcome, "run", lambda command, _seconds, then: runs.append((command, then)))
    look = object.__new__(welcome.Look)
    look.waiting, look.busy, look.idle, look.name, look.evening, look.changed, look.seen = [], False, None, "dark", False, lambda: None, lambda: None
    for name in "light", "dark", "light", "dark":
        look.choose(name)
    look.change_in_the_evening(True)
    assert look.evening and [c[-1] for c, _ in runs] == ["org.tgos.light.desktop"], "the second waits for the first"
    runs[0][1](True)
    runs[1][1](True)
    assert [c[-1] for c, _ in runs] == ["org.tgos.light.desktop", "org.tgos.dark.desktop", "true"] and look.busy
    ended = []
    look.idle = lambda: ended.append(1)
    runs[2][1](True)
    assert not look.busy and ended == [1], "the program ends after the last command, not before"
    look.choose("light")
    assert not look.evening, "Plasma's program ends the change in the evening"


def test_a_look_that_was_refused_is_not_shown_as_chosen(monkeypatch):
    monkeypatch.setattr(welcome, "run", lambda _command, _seconds, then: then(False))
    look = object.__new__(welcome.Look)
    look.waiting, look.busy, look.idle, look.name, look.evening, look.timer, shown = [], False, None, "dark", False, 0, []
    look.read = lambda: setattr(look, "name", "dark")
    look.changed = lambda: shown.append(look.name)
    look.choose("light")
    assert shown and shown[-1] == "dark"


@pytest.mark.parametrize("states, there, end", [(["activating", "activating", "inactive"], True, "there"), (["activating", "failed"], False, "failed"), ([None], False, "failed"), (["inactive"], False, "failed")],
                         ids=["it is installed", "it is not", "no answer", "it ended at once"])
def test_the_installation_shows_how_it_went(monkeypatch, asked, states, there, end):
    monkeypatch.setattr(welcome, "is_installed", lambda *_: there and len(shown) > 0)
    shown = []
    heroic = welcome.Heroic(lambda: shown.append(heroic.state))
    assert asked[0][:2] == ("LoadUnit", (welcome.HEROIC_UNIT,)) and heroic.state == "absent"
    heroic.install()
    assert shown == ["busy"] and asked[1][:2] == ("StartUnit", (welcome.HEROIC_UNIT, "replace"))
    asked[1][2](("/job",))
    asked[2][2](("/unit",))
    for n, state in enumerate(states):
        method, values, then = asked[3 + n]
        assert (method, values[1]) == ("Get", "ActiveState")
        then(state and (state,))
        while Toolkit.later:
            Toolkit.later.pop()()
    assert shown == ["busy", end] and len(asked) == 3 + len(states), "and then it asks no more"


@pytest.mark.parametrize("refused", [1, 2])
def test_a_systemd_that_does_not_answer_ends_the_waiting(monkeypatch, asked, refused):
    monkeypatch.setattr(welcome, "is_installed", lambda *_: False)
    heroic = welcome.Heroic(lambda: None)
    heroic.install()
    if refused == 2:
        asked[1][2](("/job",))
    asked[refused][2](None)
    assert heroic.state == "failed"


class App:
    ended = False

    def quit(self):
        self.ended = True


@pytest.mark.parametrize("answer, on, steam, word", [((True,), True, False, "waiting 1\n"), ((False,), True, True, "done\n"), (None, True, True, "done\n"), ((False,), False, False, "done\n")],
                         ids=["somebody signs out", "closed", "closed, and nobody answers", "closed, without Steam"])
def test_the_end_of_the_welcome(monkeypatch, asked, tmp_path, answer, on, steam, word):
    """Closing counts as done, and then Steam starts as at every later sign-in. Signing out closes every window too, and that is no answer."""
    shipped, state, mine = tmp_path / "shipped", tmp_path / ".local/state/tgos/welcome", tmp_path / ".config/autostart/steam.desktop"
    shipped.write_text(STEAM)
    monkeypatch.setattr(welcome.steam_at_sign_in, "__defaults__", (shipped,))
    monkeypatch.setattr(os, "environ", {"HOME": str(tmp_path)})
    welcome.write(state, "waiting 1\n")
    window = object.__new__(welcome.Welcome)
    window.app, window.over = App(), True
    window.looks = type("", (), {"busy": False, "idle": None})()
    window.heroic, window.steam = type("", (), {"state": "absent"})(), type("", (), {"get_active": lambda self: on})()
    window.closed(answer)
    assert state.read_text() == word and mine.exists() == steam
    if steam:
        assert asked[0][0] == "Reload" and not window.app.ended
        asked[0][2](None)
        method, values, then = asked[1]
        assert (method, values) == ("StartUnit", ("app-steam@autostart.service", "replace"))
        then(None)
    assert window.app.ended and len(asked) == 2 * steam


def test_an_installation_goes_on_without_the_window():
    window = object.__new__(welcome.Welcome)
    window.app, window.looks, window.heroic = App(), type("", (), {"busy": False})(), type("", (), {"state": "busy"})()
    window.end()
    assert not window.app.ended
    window.heroic.state = "there"
    window.end()
    assert window.app.ended


# --- what the image gets ----------------------------------------------------------------------------------------------------------------------------------

BOXES = {
    "usr/bin/bazzite-steam-firstrun": '#!/usr/bin/bash\ninfo_text=("Wait.")\nif [ ! -f x ] && ( curl --http1.1 -Ls https://store.steampowered.com/about | grep \'<html\' > /dev/null ); then\n'
                                      '        kdialog --title=Steam --icon=steam --msgbox="$info_text"\nfi\n',
    "usr/bin/bazzite-steam-bpm": '#!/usr/bin/bash\nechoerr() {\n        zenity --error --icon=bazzite-logo --text="$*"\n}\nechoerr "$@"\n',
    "usr/libexec/bazzite-snapper-config": '#!/bin/bash\n        zenity --info --text="Please change it in btrfs-assistant."\n',
}


def small_base(root):
    skel = root / "etc/skel/.config/autostart"
    skel.mkdir(parents=True)
    (skel / "steam.desktop").write_text(STEAM)
    (skel / "bazzite-portal.desktop").write_text(PORTAL)
    for name, text in {"etc/xdg/kdeglobals": "[KDE]\nLookAndFeelPackage=x\n", **BOXES,
                       "usr/share/applications/cardwire-gui.desktop": "[Desktop Entry]\nName=Cardwire\nComment=GPU Management GUI for Cardwire\nExec=cardwire-gui\nIcon=preferences-system\nType=Application\n"}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
        (root / name).chmod(0o755)
    return root


def install(root):
    return subprocess.run(["bash", LOOK / "install.sh", root], capture_output=True, text=True)


@pytest.fixture(scope="module")
def installed(tmp_path_factory):
    root = small_base(tmp_path_factory.mktemp("root"))
    for _ in range(2):                                           # a second run changes nothing more
        done = install(root)
        assert done.returncode == 0, done.stderr
    return root


def test_a_new_account_starts_with_the_welcome_alone(installed):
    assert not list((installed / "etc/skel/.config/autostart").iterdir())
    assert (installed / "usr/share/tgos/steam-at-sign-in.desktop").read_text() == STEAM
    start = entry(installed / "etc/xdg/autostart/org.tgos.Welcome.desktop")
    assert start["OnlyShowIn"] == "KDE;" and os.access(installed / start["Exec"].lstrip("/"), os.X_OK)
    assert entry(installed / "usr/share/applications/org.tgos.Welcome.desktop")["NoDisplay"] == "true", "the menu doesn't list it"


@pytest.mark.parametrize("name, tool, waits", [("usr/bin/bazzite-steam-firstrun", "notify-send", False), ("usr/bin/bazzite-steam-bpm", "kdialog", True), ("usr/libexec/bazzite-snapper-config", "kdialog", True)])
def test_the_boxes_of_the_base(installed, tmp_path, name, tool, waits):
    """Each script still runs, says the same words, with one box for all. Steam's says it in a notice and does not wait."""
    text = (installed / name).read_text()
    assert "zenity" not in text and text.count("# Changed by The TGOS Authors") == 1 and text.startswith("#!") and os.access(installed / name, os.X_OK)
    for tool_, does in {"curl": "echo '<html'", "zenity": "exit 9", "kdialog": f'printf "%s|" kdialog "$@" >>"{tmp_path}/said"', "notify-send": f'sleep 0.3; printf "%s|" notify-send "$@" >>"{tmp_path}/said"'}.items():
        (tmp_path / tool_).write_text(f"#!/bin/sh\n{does}\n")
        (tmp_path / tool_).chmod(0o755)
    done = subprocess.run(["bash", "-c", f'bash "{installed / name}" "It went wrong"; [ -e "{tmp_path}/said" ] && echo waited; wait; sleep 0.8'], env={"PATH": f"{tmp_path}:{os.environ['PATH']}"},
                          capture_output=True, text=True, timeout=20)
    said = (tmp_path / "said").read_text().split("|")
    assert said[0] == tool and any(x in said for x in ("Wait.", "It went wrong", "Please change it in btrfs-assistant.")), said
    assert ("waited" in done.stdout) == waits and done.stderr == ""


@pytest.mark.parametrize("name", BOXES)
def test_a_base_with_another_box_stops_the_build(tmp_path, name):
    root = small_base(tmp_path)
    (root / name).write_text("#!/bin/bash\nxmessage hello\n")
    done = install(root)
    assert done.returncode == 1 and f"{name} has no line for" in done.stderr


def test_the_check_names_everything_that_the_first_sign_in_needs(tmp_path):
    assert len(check.first_sign_in(tmp_path)) == len(check.WELCOME)
    for names, words in check.WELCOME.items():
        file = tmp_path / names.split()[-1]
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text("\n" + "\n".join(words) + "\n")
    assert check.first_sign_in(tmp_path) == []
    (tmp_path / "usr/bin/plasmashell").write_text("another")
    (tmp_path / "etc/xdg/autostart").mkdir(parents=True)
    (tmp_path / "etc/xdg/autostart/portal.desktop").write_text(PORTAL)
    assert check.first_sign_in(tmp_path) == ['"activateLauncherMenu" in usr/bin/plasmashell', "etc/xdg/autostart/portal.desktop: Setup Portal would open by itself at every sign-in"]


def test_the_build_asks_that_check(tmp_path):
    (tmp_path / "usr/bin").mkdir(parents=True)
    (tmp_path / "usr/bin/startplasma-wayland").touch()
    done = subprocess.run([sys.executable, "-I", "-B", LOOK / "check.py", "before", tmp_path], capture_output=True, text=True)
    assert done.returncode == 1 and "usr/bin/flatpak, for the first sign-in" in done.stderr


# --- the two pictures ----------------------------------------------------------------------------------------------------------------------------------------

def test_the_pictures_are_what_the_program_draws(tmp_path):
    subprocess.run([sys.executable, "-I", "-B", LOOK / "draw/welcome.py", tmp_path], check=True)
    for name in welcome.LOOKS:
        drawn, kept = (root / f"usr/share/tgos/welcome/{name}.svg" for root in (tmp_path, FILES))
        assert drawn.read_text() == kept.read_text(), "changed by hand, or the program was changed and not run again"
        assert "<image" not in kept.read_text() and len(kept.read_text()) < 20000
    assert str(welcome.PICTURES) == "/usr/share/tgos/welcome"
    for look in welcome.LOOKS.values():
        assert (FILES / "usr/share/plasma/look-and-feel" / look).is_dir()


# --- the graphics cards -----------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("classes, shown", [((), False), (("0x030000", "0x020000"), False), (("0x030000", "0x030200"), True), (("0x038000", "0x030000", "0x0c0330"), True)],
                         ids=["none", "one", "two", "a laptop's two"])
def test_the_menu_offers_the_choice_of_a_graphics_card_when_there_is_one(tmp_path, installed, classes, shown):
    for n, kind in enumerate(classes):
        (tmp_path / f"0000:0{n}:00.0").mkdir()
        (tmp_path / f"0000:0{n}:00.0/class").write_text(kind + "\n")
    text = (ENV / "tgos-graphics-cards.sh").read_text()
    assert text.count("/sys/bus/pci/devices/") == 1
    (tmp_path / "x.sh").write_text(text.replace("/sys/bus/pci/devices/", f"{tmp_path}/"))
    folder = "/usr/share/tgos/graphics-cards"
    for before, after in (None, "/usr/local/share:/usr/share"), ("/a:/usr/share", "/a:/usr/share"), (f"{folder}:/usr/share", None):
        env = {"PATH": "/usr/bin:/bin"} | ({"XDG_DATA_DIRS": before} if before else {})
        done = subprocess.run(["sh", "-ec", f'. "{tmp_path}/x.sh"; echo "$XDG_DATA_DIRS"; set | grep -c "^tgos_" || :'], env=env, capture_output=True, text=True)
        assert (done.stdout, done.stderr) == ((before if after is None else f"{folder}:{after}" if shown else after) + "\n0\n", "")
    hidden, visible = entry(installed / "usr/share/applications/cardwire-gui.desktop"), entry(installed / f"{folder[1:]}/applications/cardwire-gui.desktop")
    assert hidden["NoDisplay"] == "true" and "NoDisplay" not in visible and visible["Name"] == "Graphics Cards" and visible["Exec"] == "cardwire-gui"
    assert (installed / f"usr/share/icons/TGOS/apps/scalable/{visible['Icon']}.svg").exists() or list((installed / "usr/share/icons/TGOS").rglob(f"{visible['Icon']}.svg"))
