"""The screens of console mode (packaging/console/qml) with a real Qt, on a PC that is made up: lab/console/screens.py runs console mode's own program, and lab/console/screens.qml has the cases.

Qt is the one of the package PySide6-Essentials, in the version that the base has, or the PC's own. Nothing of the PC is asked or changed: no session bus, no screen, no KDE.
"""
import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
QML = ROOT / "packaging/console/qml"
SPEC = importlib.util.spec_from_file_location("console_screens", ROOT / "lab/console/screens.py")
screens = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(screens)


@pytest.fixture(scope="module")
def qt():
    if found := importlib.util.find_spec("PySide6"):
        return Path(found.submodule_search_locations[0]) / "Qt"
    if not all(Path("/usr/lib64/qt6/qml/QtQuick", part, "qmldir").is_file() for part in ("Effects", "Shapes", "Window")):
        pytest.skip("PySide6-Essentials is not installed")
    return None


def test_what_the_buttons_do_on_every_screen(qt):
    code, said = screens.run(qt=qt)
    assert code == 0, said


@pytest.mark.parametrize("file, old, new, word", [
    ("Windows.qml", "return fresh.length ? fresh : found }", "return of(w => w.name !== mine) }", "quitting a game"),
    ("Notices.qml", "held.ways[on ? 1 : 0]", "held.ways[on ? 0 : 1]", "turns off"),
    ("Main.qml", "function back(): void {", "function back(): void { nothing.like.that();", "leads home")],
    ids=["quitting closes every program", "'Go back' turns the PC off", "an error in a function"])
def test_a_screen_that_does_the_wrong_thing_is_noticed(qt, tmp_path, file, old, new, word):
    """Otherwise the test above could be green because it sees nothing."""
    shutil.copytree(QML, tmp_path / "qml")
    text = (QML / file).read_text()
    assert text.count(old) == 1
    (tmp_path / "qml" / file).write_text(text.replace(old, new))
    code, said = screens.run([word], tmp_path / "qml", qt)
    assert code and "BAD" in said, said


def test_screens_that_cannot_be_shown_end_the_program(qt, tmp_path):
    """Without a window nobody could close it, and it would keep the lock: console mode would never open again until somebody signs out."""
    shutil.copytree(QML, tmp_path / "qml")
    (tmp_path / "qml/Main.qml").write_text("import QtQuick\n\nWindow { nothing: }\n")
    code, said = screens.run(["leads home"], tmp_path / "qml", qt, seconds=20)
    assert code == 1 and "can't be shown" in said and "did not end" not in said, said
