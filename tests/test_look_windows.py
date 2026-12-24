"""The windows of TGOS's look: their frame (packaging/look/build/frame), and that a person's own choices stay."""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

LOOK = Path(__file__).resolve().parent.parent / "packaging/look"
FRAME = LOOK / "build/frame"
SOURCE = (FRAME / "frame.cpp").read_text()
CODE = re.sub(r"//[^\n]*", "", SOURCE)
KEY = "org.kde.kdecoration2"


def number(name):
    return eval(re.search(rf"\bconstexpr (?:qreal|int) {name} = ([\d. */]+);", CODE)[1])


def constant(file, name):
    return eval(re.search(rf"(?m)^{name} = ([\d.]+)", (LOOK / "draw" / file).read_text())[1])


def test_the_frame_has_the_measures_of_the_rest_of_the_look():
    """The frame is a program of its own and can read none of the look's other files, so the same numbers stand there twice."""
    assert number("Corner") == 12
    assert number("ButtonCorner") == number("Corner") - number("ButtonPadding"), "the inner corner is the outer one minus the gap"
    assert number("ButtonSize") + 2 * number("ButtonPadding") == 40, "the height of a title bar"
    assert number("Line") == pytest.approx(constant("lines.py", "WEIGHT") * 16 / 24), "the signs have the line of all icons"
    press = (LOOK / "files/usr/lib64/qt6/qml/org/tgos/look/Press.qml").read_text()
    strengths = re.search(r"press\.pressed \? ([\d.]+) : press\.chosen \? ([\d.]+) : press\.hovered \? ([\d.]+)", press).groups()
    assert [number(f"Ground{x}") for x in ("Pressed", "Checked", "Hovered")] == [float(x) for x in strengths], "a window's button answers as every other one does"


def test_the_frame_only_draws():
    """It runs inside the program that shows every window and every game: it opens no file but KDE's settings, starts nothing and talks to nobody."""
    assert set(re.findall(r"#include <(?:KDecoration3/)?(\w+)>", SOURCE)) == {
        "KConfigGroup", "DecoratedWindow", "Decoration", "DecorationButton", "DecorationSettings", "DecorationShadow", "ScaleHelpers", "KPluginFactory", "KSharedConfig",
        "QFontInfo", "QFontMetricsF", "QGuiApplication", "QPainter", "QPainterPath", "QTimer", "QVariantAnimation", "array", "cmath"}
    assert not re.search(r"\b(QFile|QProcess|QLibrary|QDBus\w*|QNetwork\w*|QThread|getenv|qgetenv|system|dlopen|dlsym|writeEntry|setenv)\b", CODE)
    libraries = re.search(r"/lib\{([^}]*)\}", (FRAME / "build.sh").read_text())[1].split(",")
    assert libraries == ["kdecorations3.so.6", "KF6CoreAddons.so.6", "KF6ConfigCore.so.6", "Qt6Gui.so.6", "Qt6Core.so.6"], "nothing of KWin's own insides"


def test_every_movement_of_the_frame_is_gone_when_motion_is_turned_off():
    """KWin does not do this for a frame by itself: with a duration of 0 the end has to be there at once."""
    assert re.search(r"readEntry\(\"AnimationDurationFactor\", 1\.0\)", CODE)
    for name, given in re.findall(r"(\w+)\.setDuration\((\w+)\)", CODE):
        assert re.search(rf"const int {given} = [^;]*animated\(ShortDuration\);", CODE), name
    assert len(re.findall(r"duration <= 0", CODE)) == len(re.findall(r"\.setDuration\(", CODE)) == 2


def test_the_build_makes_the_file_that_the_looks_name():
    made = (FRAME / "makes.txt").read_text().split()
    script = (FRAME / "build.sh").read_text()
    assert len(made) == 1 and made[0].endswith("/org.kde.kdecoration3/org.tgos.frame.so") and script.count("org.kde.kdecoration3") == 1
    for look in "dark", "light":
        text = (LOOK / f"files/usr/share/plasma/look-and-feel/org.tgos.{look}.desktop/contents/defaults").read_text()
        group = re.search(rf"(?ms)^\[kwinrc\]\[{KEY}\]\n(.*?)(?:^\[|\Z)", text)[1].split()
        assert group == ["library=" + Path(made[0]).stem, "theme="], "Plasma deletes a person's own choice of everything else that stands here"


def test_the_buttons_stand_at_the_end_and_stay_where_a_person_puts_them(tmp_path):
    """/etc/xdg is what an account starts from; what somebody chooses in the settings is in the account and wins."""
    (tmp_path / "etc/xdg").mkdir(parents=True)
    (tmp_path / "etc/xdg/kwinrc").write_text(f"[Wayland]\nVirtualKeyboardEnabled=true\n\n[{KEY}]\nButtonsOnLeft=MS\nBorderSize=Tiny\n")
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    text = (tmp_path / "etc/xdg/kwinrc").read_text()
    assert text == f"[Wayland]\nVirtualKeyboardEnabled=true\n\n[{KEY}]\nButtonsOnLeft=\nBorderSize=Tiny\nButtonsOnRight=EHIAX\n"


def test_the_buttons_of_other_programs_have_the_same_signs():
    """GTK programs take window-maximize and window-restore from the icons: Lucide's square is half as large again as its cross."""
    lines = json.loads((LOOK / "draw/lines.json").read_text())
    sizes = {}
    for name in "window-maximize", "window-restore", "window-close", "window-minimize":
        drawing, = [d for d, names in lines["names"].items() if name in names]
        numbers = [float(x) for x in re.findall(r"-?\d*\.?\d+", lines["drawings"][drawing][0][2])]
        sizes[name] = round(max(numbers) - min(numbers), 2)
    assert max(sizes.values()) - min(sizes.values()) <= 2, sizes


@pytest.mark.skipif(not Path("/usr/include/KDecoration3").is_dir() or sys.platform != "linux", reason="needs the packages for building KDE programs")
def test_the_frame_compiles(tmp_path):
    (tmp_path / "work").mkdir()
    subprocess.run(["bash", FRAME / "build.sh"], cwd=tmp_path / "work", env={"PATH": "/usr/bin", "DESTDIR": str(tmp_path / "out")}, check=True)
    assert [str(p.relative_to(tmp_path / "out")) for p in (tmp_path / "out").rglob("*") if p.is_file()] == (FRAME / "makes.txt").read_text().split()
