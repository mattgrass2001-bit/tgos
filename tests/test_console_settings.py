"""The page "Console Mode" in Settings (packaging/console/settings) and the two switches that it shares with console mode's own settings (tgos.console.facts).
The page itself needs a compiler and KDE: evidence/console-mode has it in a whole session of the base."""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_console import CONSOLE, base, install  # noqa: F401 - base: a made-up base to install into
from test_console_shell import unit
from tgos.console import facts as F, shell

REPO = Path(__file__).resolve().parents[1]
PAGE = CONSOLE / "settings"
CPP, QML, META = (PAGE / "page.cpp").read_text(), (PAGE / "main.qml").read_text(), json.loads((PAGE / "page.json").read_text())
SO = (PAGE / "makes.txt").read_text().strip()


class Units:
    """The person's systemd, as far as one unit goes. `deaf`: the verb that fails."""

    def __init__(self, load="loaded", active="active", deaf=""):
        self.load, self.active, self.deaf, self.ran = load, active, deaf, []

    def __call__(self, argv, seconds=10, keeps=()):
        assert argv[:2] == ["systemctl", "--user"] and argv[-1] == "tgos-console-button.service"
        verb = argv[2]
        self.ran.append(" ".join(argv[2:-1]))
        if verb == self.deaf:
            return 1, "Access denied"
        if verb == "show":
            assert argv[3:5] == ["-P", "LoadState"]
            return 0, self.load
        if verb == "mask":
            self.load, self.active = "masked", "inactive" if "--now" in argv else self.active
        elif verb == "unmask":
            self.load = "loaded"
        elif verb == "start":
            if self.load != "loaded" or self.active == "failed":
                return 1, "it can't start"
            self.active = "active"
        elif verb == "reset-failed":
            self.active = "inactive" if self.active == "failed" else self.active
        return 0, ""


@pytest.fixture
def systemd(monkeypatch, tmp_path):
    monkeypatch.setattr(F, "autostart", lambda: tmp_path / "autostart/org.tgos.Console.desktop")

    def put(*args, **kw):
        units = Units(*args, **kw)
        monkeypatch.setattr(shell, "run", units)
        return units
    return put


# --- the switch for the center button ----------------------------------------------------------------------------------------------------------------------------------------

def test_the_switch_counts_at_once_and_off_leaves_nothing_running(systemd):
    units = systemd()
    assert F.answer("button", {}) == {"on": True} and units.ran == ["show -P LoadState"], "a question changes nothing"
    assert F.answer("button", {"on": False}) == {"on": False} and (units.load, units.active) == ("masked", "inactive")
    assert F.answer("button", {}) == {"on": False}
    assert F.answer("button", {"on": True}) == {"on": True} and (units.load, units.active) == ("loaded", "active")


def test_the_switch_brings_back_a_program_that_has_crashed_too_often(systemd):
    units = systemd(active="failed")
    assert F.answer("button", {"on": True}) == {"on": True} and units.active == "active"


@pytest.mark.parametrize("value", [{"on": "no"}, {"on": None}, {"on": 0}])
def test_only_a_clear_word_changes_it(systemd, value):
    units = systemd()
    assert F.answer("button", value) == {"on": True} and units.ran == ["show -P LoadState"]


@pytest.mark.parametrize("deaf, value", [("mask", {"on": False}), ("unmask", {"on": True}), ("start", {"on": True}), ("show", {})])
def test_a_change_that_fails_is_told(systemd, deaf, value):
    systemd(deaf=deaf)
    assert "Access denied" in F.answer("button", value)["error"]


def test_a_version_without_the_unit_has_it_off(systemd):
    systemd(load="not-found")
    assert F.answer("button", {}) == {"on": False}


# --- the program between the page and the two switches --------------------------------------------------------------------------------------------------------------------

def test_the_page_reads_and_changes_what_console_mode_reads_and_changes(systemd, capsys):
    units = systemd()

    def says(*words, code=0):
        assert F.main(list(words)) == code
        return json.loads(capsys.readouterr().out)
    assert says() == {"start": False, "button": True}
    assert says("start", "on") == {"start": True, "button": True} and F.answer("start", {}) == {"on": True}
    assert says("button", "off") == {"start": True, "button": False} and F.answer("button", {}) == {"on": False}
    F.answer("start", {"on": False})
    F.answer("button", {"on": True})
    assert says() == {"start": False, "button": True}
    units.deaf = "mask"
    assert says("button", "off", code=1) == {"start": False, "button": True}, "it says how things are, also when a change fails"
    units.deaf = "show"
    assert says(code=1) == {"start": False, "button": None}


@pytest.mark.parametrize("words", [["start"], ["start", "maybe"], ["games", "on"], ["button", "on", "now"]])
def test_it_takes_nothing_else(systemd, words, capsys):
    units = systemd()
    assert F.main(words) == 2 and "usage" in capsys.readouterr().err and not units.ran


# --- the page ---------------------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_page_is_found_by_the_words_people_know():
    words = [w.strip().lower() for w in META["X-KDE-Keywords"].split(",")] + [META["KPlugin"]["Name"].lower()]
    for typed in ("console", "controller", "tv", "couch", "big picture", "start", "gamepad", "home button"):
        assert any(typed in word for word in words), typed
    assert META["KPlugin"]["Name"] == "Console Mode" and META["X-KDE-System-Settings-Parent-Category"] == "rootcategory", "a line of its own at the top of the list"


def test_settings_finds_the_page_under_the_names_it_has():
    name = Path(SO).stem
    build, entry = (PAGE / "build.sh").read_text(), (PAGE / f"{name}.desktop").read_text()
    assert SO == f"usr/lib64/qt6/plugins/plasma/kcms/systemsettings/{name}.so" and f"compile_plugin {SO} " in build and f'prefix="/kcm/{name}"' in build
    assert f"\nExec=systemsettings {name}\n" in entry and "\nNoDisplay=true\n" in entry, "the start menu has console mode itself already"
    icons = {META["KPlugin"]["Icon"], *re.findall(r"^Icon=(.*)$", entry, re.M), *(x.removesuffix("-symbolic") for x in re.findall(r'icon\.name: "(.*)"', QML))}
    assert icons == {"input-gamepad"} and re.search(r"(?m)^gamepad-2: .*\binput-gamepad\b", (REPO / "packaging/look/draw/lines.py").read_text()), "a line drawing, as beside every page of the list"


def test_everything_the_page_asks_for_is_there():
    has = set(re.findall(r"Q_PROPERTY\(bool (\w+) READ \1 NOTIFY changed\)", CPP)) | set(re.findall(r"Q_INVOKABLE void (\w+)\(", CPP))
    assert set(re.findall(r"\bkcm\.(\w+)", QML)) == has and {"open", "set", "known"} <= has
    assert set(re.findall(r'kcm\.set\("(\w+)", checked\)', QML)) == {"start", "button"} <= set(F.ANSWERS)
    assert "setButtons(NoAdditionalButton)" in CPP, "there is nothing to apply"


def test_it_looks_where_the_two_switches_are_written(tmp_path):
    """Otherwise the page would go on showing what somebody has changed in console mode."""
    folders = re.findall(r'settings \+ "(/[\w/]+)"_L1', CPP)
    assert F.autostart({"XDG_CONFIG_HOME": str(tmp_path)}).parent == tmp_path / "autostart" and folders == ["/autostart", "/systemd/user"]


def test_nothing_that_the_page_starts_holds_it_up_or_is_console_mode(base, tmp_path):  # noqa: F811
    """tgos-console asks the person's systemd for console mode (test_console_shell.py) and ends."""
    programs = re.findall(r'run\(u"(/usr/[^"]+)"_s', CPP)
    assert programs == ["/usr/bin/tgos-console", "/usr/libexec/tgos/tgos-console-settings"] and "waitFor" not in CPP and "execute(" not in CPP
    assert install(base).returncode == 0
    for program in programs:
        assert os.access(base / program[1:], os.X_OK), program
    assert "from tgos.console.facts import main" in (base / programs[1][1:]).read_text()


def compiled(folder, page=True):
    for path in ("usr/lib64/qt6/plugins/styles/tgos6.so", *([SO] if page else [])):
        (folder / path).parent.mkdir(parents=True, exist_ok=True)
        (folder / path).write_text("a plugin")
    return folder


def test_the_compiled_page_reaches_the_image(base, tmp_path_factory, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COMPILED", str(compiled(tmp_path_factory.mktemp("compiled"))))
    done = install(base)
    assert done.returncode == 0, done.stderr
    assert (base / SO).read_text() == "a plugin" and (base / SO).stat().st_mode & 0o777 == 0o755
    assert (base / "usr/share/applications/kcm_tgos_console.desktop").is_file() and not (base / "usr/lib64/qt6/plugins/styles").exists(), "the look brings its own"


def test_an_image_whose_page_was_not_compiled_is_not_built(base, tmp_path_factory, monkeypatch):  # noqa: F811
    monkeypatch.setenv("COMPILED", str(compiled(tmp_path_factory.mktemp("compiled"), page=False)))
    done = install(base)
    assert done.returncode and f"has no {SO}" in done.stderr


@pytest.mark.parametrize("gone", ["usr/lib64/qt6/plugins/plasma/kcms/systemsettings/kcm_landingpage.so", "usr/share/systemsettings/categories/settings-root-category.desktop"])
def test_a_base_whose_settings_look_elsewhere_stops_the_build(base, gone):  # noqa: F811
    """The page would lie there, and nobody would see it."""
    (base / gone).unlink()
    done = install(base)
    assert done.returncode and "Settings has its pages in another place" in done.stderr


def test_where_nothing_was_compiled_the_page_is_left_out(base, tmp_path_factory, monkeypatch):  # noqa: F811
    """The unit tests have no compiler, and a version without the look has no step that compiles. An entry without its page would open an empty window."""
    monkeypatch.setenv("COMPILED", str(tmp_path_factory.mktemp("compiled")))
    done = install(base)
    assert done.returncode == 0 and "left out" in done.stdout and not (base / SO).exists() and not (base / "usr/share/applications/kcm_tgos_console.desktop").exists()


def test_a_version_without_console_mode_has_no_page(tmp_path):
    """One folder leaves it out. Then nothing compiles the page and nothing asks for it."""
    shutil.copytree(REPO / "packaging/look/build", tmp_path / "packaging/look/build")
    says = 'HERE=$1; shopt -s nullglob; source "$HERE/parts.sh"; printf "%s\\n" "${parts[@]}" "${lists[@]}"'
    show = lambda: subprocess.run(["bash", "-euc", says, "_", tmp_path / "packaging/look/build"], capture_output=True, text=True, check=True).stdout  # noqa: E731
    without = show()
    shutil.copytree(PAGE, tmp_path / "packaging/console/settings")
    assert "packaging/console" not in without and set(show().split()) - set(without.split()) == {f"{tmp_path}/packaging/console/settings/{f}" for f in ("build.sh", "packages.txt")}
    for file in (p for p in (REPO / "packaging").rglob("*") if p.is_file() and "console" not in p.relative_to(REPO / "packaging").parts[:1] and p.suffix in (".sh", ".py", ".qml", ".service")):
        assert "kcm_tgos_console" not in file.read_text(errors="replace"), file


def test_the_unit_is_the_one_the_switch_masks():
    assert F.BUTTON == "tgos-console-button.service" and unit(F.BUTTON)["ExecStart"]
