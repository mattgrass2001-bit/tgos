"""The windows of TGOS's look: their frame (packaging/look/build/frame), and that a person's own choices stay."""
import importlib.util
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

LOOK = Path(__file__).resolve().parent.parent / "packaging/look"
FRAME = LOOK / "build/frame"
SOURCE = (FRAME / "frame.cpp").read_text()
CODE = re.sub(r"//[^\n]*", "", SOURCE)
KEY = "org.kde.kdecoration2"
check = importlib.util.module_from_spec(spec := importlib.util.spec_from_file_location("look_check", LOOK / "check.py"))
spec.loader.exec_module(check)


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
        "KConfigGroup", "DecoratedWindow", "Decoration", "DecorationButton", "DecorationSettings", "DecorationShadow", "DecorationThemeProvider", "ScaleHelpers", "KPluginFactory", "KSharedConfig",
        "QFontInfo", "QFontMetricsF", "QGuiApplication", "QPainter", "QPainterPath", "QTimer", "QVariantAnimation", "array", "cmath"}
    assert not re.search(r"\b(QFile|QProcess|QLibrary|QDBus\w*|QNetwork\w*|QThread|getenv|qgetenv|system|dlopen|dlsym|writeEntry|setenv)\b", CODE)
    libraries = re.search(r"(?m)^LIBS=\(([^)]*)\)", (FRAME / "build.sh").read_text())[1].split()
    assert libraries == ["kdecorations3", "KF6CoreAddons", "KF6ConfigCore", "Qt6Gui", "Qt6Core"], "nothing of KWin's own insides"


def test_every_movement_of_the_frame_is_gone_when_motion_is_turned_off():
    """KWin does not do this for a frame by itself: with a duration of 0 the end has to be there at once."""
    assert re.search(r"readEntry\(\"AnimationDurationFactor\", 1\.0\)", CODE)
    for name, given in re.findall(r"(\w+)\.setDuration\((\w+)\)", CODE):
        assert re.search(rf"const int {given} = [^;]*animated\(ShortDuration\);", CODE), name
    assert len(re.findall(r"duration <= 0", CODE)) == len(re.findall(r"\.setDuration\(", CODE)) == 2


def test_a_shadow_turns_around_on_its_way():
    """Started again while it runs, it jumps to one of its ends first: the shadow of a window that is without the keyboard for a moment blinked."""
    active = CODE[CODE.index("DecoratedWindow::activeChanged, this, [this](bool active)"):]
    active = active[:active.index("});")]
    parts = re.search(r"const bool rests = m_shadow\.state\(\) != QAbstractAnimation::Running;\s*if \(rests\) \{([^}]*)\}([^{}]*)if \(rests\) \{([^}]*)\}", active)
    assert parts, "at rest and on the way are two cases"
    assert [re.findall(r"m_shadow\.(\w+)", part) for part in parts.groups()] == [["setDuration"], ["setDirection"], ["start"]], "a new length moves the time: after the new direction it would show the other shadow"
    assert active.count("m_shadow.stop()") == 1 and re.search(r"duration <= 0\) \{\s*m_shadow\.stop\(\);", active), "it stops only when motion is turned off"


def test_a_window_takes_little_of_the_one_beside_it():
    """A frame's edge reaches out of the window, so that it can be taken without aiming. Beside another window that is the other one's scroll bar, and at the edge of the screen the next screen."""
    assert number("TiledReach") == 4 and number("ResizeReach") == 8
    assert re.search(r"reach = snap\(edges \? TiledReach : ResizeReach\);", CODE)
    assert re.search(r"outside = \[&\]\(Qt::Edge edge, bool filled, qreal border\) \{ return filled \|\| edges & edge \|\| border > 0 \? 0 : reach; \};", CODE)
    assert re.findall(r"outside\(Qt::(\w+)Edge", CODE) == ["Left", "Top", "Right", "Bottom"]


def test_a_narrow_window_keeps_its_cross():
    """The buttons grow with the letters. The one that closes takes the room that is left; the others go when they have none."""
    place = CODE[CODE.index("const auto place = "):]
    assert re.search(r"if \(b->type\(\) == DecorationButtonType::Close && room < here \+ gap && room >= snap\(NarrowButton\) \+ gap\) \{\s*here = snap\(room - gap\);", place)
    assert number("NarrowButton") == 10 and re.search(r"if \(room < -0\.5\) \{\s*b->leaveOut\(\);", place), "what rounding to pixels leaves is no lack of room"


def test_the_build_makes_the_file_that_the_settings_name(tmp_path):
    """In the folder that no sign-in screen reads, and not in the looks: Plasma would delete a person's own choice of a frame at each change between light and dark."""
    made = (FRAME / "makes.txt").read_text().split()
    script = (FRAME / "build.sh").read_text()
    assert len(made) == 1 and made[0].endswith("/org.kde.kdecoration3/org.tgos.frame.so") and script.count("org.kde.kdecoration3") == 1
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    assert (tmp_path / "usr/share/kde-settings/kde-profile/default/xdg/kwinrc").read_text().split() == [
        f"[{KEY}]", "library=" + Path(made[0]).stem, "theme=" + json.loads((FRAME / "frame.json").read_text())["KPlugin"]["Name"]], "the settings know a frame by its file and its name"
    assert [p for p in (tmp_path / "etc").rglob("*") if p.is_file() and "library=" + Path(made[0]).stem in p.read_text(errors="replace")] == []
    for look in "dark", "light":
        assert KEY not in (LOOK / f"files/usr/share/plasma/look-and-feel/org.tgos.{look}.desktop/contents/defaults").read_text()


def test_the_buttons_stand_at_the_end_and_stay_where_a_person_puts_them(tmp_path):
    """/etc/xdg is what an account starts from; what somebody chooses in the settings is in the account and wins."""
    (tmp_path / "etc/xdg").mkdir(parents=True)
    (tmp_path / "etc/xdg/kwinrc").write_text(f"[Wayland]\nVirtualKeyboardEnabled=true\n\n[{KEY}]\nButtonsOnLeft=MS\nBorderSize=Tiny\n")
    subprocess.run(["bash", LOOK / "install.sh", tmp_path], check=True, capture_output=True)
    text = (tmp_path / "etc/xdg/kwinrc").read_text()
    assert text == (f"[Wayland]\nVirtualKeyboardEnabled=true\n\n[{KEY}]\nButtonsOnLeft=\nBorderSize=Tiny\nButtonsOnRight=EHIAX\n\n[TabBox]\nHighlightWindows=false\n\n[TabBoxAlternative]\n"
                    "HighlightWindows=false\n\n[Plugins]\nshakecursorEnabled=false\n\n[Effect-slidingpopups]\nSlideOutTime=100\n")


def test_the_buttons_of_other_programs_have_the_same_signs():
    """GTK programs take window-maximize and window-restore from the icons: Lucide's square is half as large again as its cross."""
    lines = json.loads((LOOK / "draw/lines.json").read_text())
    sizes = {}
    for name in "window-maximize", "window-restore", "window-close", "window-minimize":
        drawing, = [d for d, names in lines["names"].items() if name in names]
        numbers = [float(x) for x in re.findall(r"-?\d*\.?\d+", lines["drawings"][drawing][0][2])]
        sizes[name] = round(max(numbers) - min(numbers), 2)
    assert max(sizes.values()) - min(sizes.values()) <= 2, sizes


KWIN = LOOK / "files/usr/share/kwin"
SCRIPTS = {p.parents[2].name: re.sub(r"//[^\n]*", "", p.read_text()) for p in (KWIN / "effects").glob("*/contents/code/main.js")}


def test_every_motion_of_a_window_has_the_same_measures():
    """200 ms to come and 100 to go, with one curve, and nothing at all when a person has turned animations off."""
    assert set(SCRIPTS) == set(check.MOTIONS)
    for name, code in SCRIPTS.items():
        assert "effects.animationTimeFactor === 0" in code and "still()" in code, name
        assert set(re.findall(r"QEasingCurve\.(\w+)", code)) == {"OutCubic"}, name
        times = set(re.findall(r"animationTime\(([^()]*(?:\([^()]*\)[^()]*)*)\)", code))
        assert times <= {"200", "100", "back || button ? 200 : 100", 'effect.readConfig("Duration", 0) || 200', 'Math.round((effect.readConfig("Duration", 0) || 200) / 2)'}, name
        assert re.findall(r"duration: (\d+)", code) == (["500"] if name == "maximize" else []), "the one that waits for a program's answer, and moves nothing"
        assert "redirect(" not in code, "KWin's own way to turn a motion around leaves it running for good at its third turn"
        assert re.search(r"screenLockingChanged\.connect\(.*stop\(w\)", code), f"{name}: nothing is painted behind the lock screen, so a motion would never end there"
    asked = dict(re.findall(r'<entry name="(\w+)" type="\w+"><default>([\d.]+)</default>', (KWIN / "effects/scale/contents/config/main.xml").read_text()))
    assert asked == {"Duration": "0", "InScale": "0.96", "OutScale": "1"} and '"InScale", 0.96)' in SCRIPTS["scale"] and '"OutScale", 1)' in SCRIPTS["scale"]


# KWin with one window, as far as the motion "maximize" asks for it. The size that KWin asks for comes later, as from a real program
A_WINDOW = r"""
const signal = () => { const all = []; return {connect: f => all.push(f), emit: (...x) => all.forEach(f => f(...x))}; };
const running = new Map(), log = [];
let next = 1;
globalThis.Effect = {Translation: "way", Size: "size", CrossFadePrevious: "picture"};
globalThis.QEasingCurve = {OutCubic: 1};
globalThis.animationTime = x => x;
globalThis.animate = x => x.animations.map(a => { running.set(next, {what: a.type, to: a.to}); return next++; });
globalThis.retarget = (id, to) => running.has(id) && (running.get(id).to = to, true);
globalThis.cancel = id => running.delete(id);
globalThis.effect = {animationEnded: signal()};
const w = {geometry: SMALL, screen: {geometry: {x: 0, y: 0, width: 1920, height: 1080}}, visible: true, hasDecoration: FRAME, setData() {}, windowMaximizedStateAboutToChange: signal(),
           windowFrameGeometryChanged: signal(), windowMaximizedStateChanged: signal(), windowFullScreenChanged: signal()};
globalThis.effects = {animationTimeFactor: 1, stackingOrder: [w], windowAdded: signal(), windowDeleted: signal(), screenLockingChanged: signal()};
SCRIPT
const seen = () => [...running.values()].map(x => x.what === "picture" ? `picture ${x.to}` : x.what).sort().join(" ");
const press = to => { w.windowMaximizedStateAboutToChange.emit(w); log.push(seen()); const before = w.geometry; w.geometry = to; w.windowFrameGeometryChanged.emit(w, before); w.windowMaximizedStateChanged.emit(w); log.push(seen()); };
const rest = () => { running.clear(); effect.animationEnded.emit(w); };
press(LARGE); rest(); press(SMALL); rest(); press(LARGE); press(SMALL);
console.log(JSON.stringify(log));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
@pytest.mark.parametrize("frame", [True, False])
def test_a_window_that_gets_smaller_is_seen_once(frame):
    """KWin stretches the picture of before over the shadow, which a program with a frame of its own has only while it is not maximized: a see-through second window stood around it."""
    code = (KWIN / "effects/maximize/contents/code/main.js").read_text().replace('"use strict";', "")
    for name, value in {"SCRIPT": code, "FRAME": json.dumps(frame), "SMALL": "{x: 900, y: 500, width: 720, height: 430}", "LARGE": "{x: 0, y: 0, width: 1920, height: 1028}"}.items():
        script = (A_WINDOW if name == "SCRIPT" else script).replace(name, value)
    r = subprocess.run(["node", "-e", script], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    grown = "picture 1 size way" if frame else "size way"
    held = "picture 0"                              # until the program answers, what it showed before stays
    assert json.loads(r.stdout) == [held, grown, held, "size way", held, grown, grown, "size way way"]


# KWin with the list of Alt+Tab, as src/tabbox/tabbox.cpp of 6.8.4 changes it when a window closes: the number of the chosen one stays, or is 0 when there is none with it
ALT_TAB = r"""
const later = [], Qt = {callLater: f => later.includes(f) || later.push(f)};
let list = ["a", "b", "c", "d", "e"], at = 0, chosen = 0, listed = [];
const windows = {itemAt: i => i < list.length ? {windowId: list[i]} : null};
const switcher = {get currentIndex() { return at; }, set currentIndex(i) { if (i !== at) { at = i; onCurrentChanged(); } }};
const grid = {get keepChoice() { return keepChoice; }};
Object.defineProperties(globalThis, {count: {get: () => list.length}, current: {get: () => at}});
CODE
const close = (...ids) => {
    for (const id of ids) {                                             // the chosen one closes: KWin goes on to the next before the list changes
        if (list[at] === id) switcher.currentIndex = (at + 1) % list.length;
        list = list.filter(x => x !== id);
        onCountChanged();
        if (at >= list.length) switcher.currentIndex = 0;
    }
    later.splice(0).forEach(f => f());
};
const result = [];
for (const [press, ...closed] of [[3, "b"], [2, "c"], [1, "e"], [4, "b"], [4, "e"], [0, "a"], [1, "b", "c"], [2, "a", "c", "d"], [4, "e", "a"]]) {
    list = ["a", "b", "c", "d", "e"]; at = 1;
    onCompleted();
    switcher.currentIndex = press;
    close(...closed);
    result.push(list[at]);
}
list = ["a", "b", "c"]; at = 1; onCompleted(); list = ["new", "a", "b", "c"]; onCountChanged(); later.splice(0).forEach(f => f()); result.push(list[at]);
console.log(result.join(""));
"""


@pytest.mark.skipif(not shutil.which("node"), reason="node is not installed")
def test_the_choice_in_alt_tab_stays_when_a_window_closes():
    """Alt+Tab to the fourth window, a press on the cross of the second, Alt let go: the fourth opened no more, but the fifth."""
    page = (KWIN / "tabbox/thumbnail_grid/contents/ui/Pictures.qml").read_text()
    functions = re.findall(r"(?ms)^    (function (?:choose|remember|keepChoice)\(.*?^    \})", page)
    says = {name: found[1] if (found := re.search(rf"(?m)^ *{event}: (.*)$", page)) else "" for name, event in (("onCurrentChanged", "onCurrentChanged"), ("onCountChanged", "onCountChanged"), ("onCompleted", "Component.onCompleted"))}
    code = "\n".join([*functions, *(f"function {name}() {{ {what} }}" for name, what in says.items())])
    r = subprocess.run(["node", "-e", ALT_TAB.replace("CODE", code)], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "ddbeabdebb"


def test_a_window_of_a_few_points_has_its_icon_in_alt_tab():
    code = re.sub(r"//[^\n]*", "", (KWIN / "tabbox/thumbnail_grid/contents/ui/Card.qml").read_text())
    assert "visible: card.minimized || picture.tiny" in code and "visible: !tiny" in code
    assert re.search(r"tiny: thumbnail\.implicitWidth > 0 && Math\.min\(width, height\) < 24\b", code), "and before KWin has a picture nothing else is shown"


def test_the_windows_files_stand_in_the_place_of_kdes():
    """So a version without the look has KDE's own again, and what a person has set for one of them counts. KWin's own list says what kind of effect each is."""
    assert not list(KWIN.glob("effects/*/metadata.json"))
    assert json.loads((KWIN / "tabbox/thumbnail_grid/metadata.json").read_text())["KPlugin"]["Id"] == "thumbnail_grid"
    for look in "dark", "light":
        defaults = (LOOK / f"files/usr/share/plasma/look-and-feel/org.tgos.{look}.desktop/contents/defaults").read_text()
        assert "WindowSwitcher" not in defaults and "Effect" not in defaults, "Plasma would delete a person's own choice of it at each change between light and dark"
    settings = (LOOK / "install.sh").read_text()
    assert not re.search(r"Outline|QmlPath|LayoutName", settings), "KWin has no second choice when a file that a setting names is missing"


def test_alt_tab_and_the_outline_have_colors_and_times_of_the_system():
    for file in [*KWIN.glob("tabbox/**/*.qml"), *KWIN.glob("outline/**/*.qml")]:
        code = re.sub(r"//[^\n]*", "", file.read_text())
        assert not re.search(r"""["']#[0-9a-fA-F]{3,8}["']|Qt\.rgba|duration: \d|Animator\b|OutBack|\bimport QtQuick\.Controls""", code), file.name
        assert not re.search(r"\bText \{(?:(?!textFormat)[^}])*\}", code), f"{file.name}: a window's name could bring a picture or a link with it"
    # KWin's module has a Window too: without a name of its own it hides Qt's, and the outline is not loaded
    assert "import org.kde.kwin as KWin" in (KWIN / "outline/plasma/outline.qml").read_text()
    # KWin ends when a picture of its own meets a graphics card that starts again and nobody listens
    for file in KWIN / "tabbox/thumbnail_grid/contents/ui/main.qml", KWIN / "outline/plasma/outline.qml":
        assert "onSceneGraphError:" in file.read_text(), file.name


def base_with_kwin(folder):
    """What check.py asks KWin for, and nothing else."""
    shutil.copytree(KWIN, folder / check.KWIN)
    shutil.copytree(LOOK / "files" / check.MODULES, folder / check.MODULES)
    files = [p for p in (folder / "usr").rglob("*") if p.is_file()]
    (folder / check.KWINS).write_text("\n".join(['"kwin/tabbox/" "thumbnail_grid" "kwin/outline/plasma/outline.qml" "kwin/effects/" "contents/code/main.js"', *check.used([p for p in files if p.suffix == ".qml"])[0],
                                                  *(p.read_text() for p in files if p.suffix in (".qml", ".js"))]))
    for name in SCRIPTS:
        (folder / check.KWIN / "effects" / name / "metadata.json").write_text(json.dumps({"KPlugin": {"Id": name, "EnabledByDefault": True}, "X-Plasma-API": "javascript"}))
    return folder


@pytest.mark.parametrize("name", ["TabBoxSwitcher", "WindowThumbnail", "visualParentGeometry", "windowMaximizedStateAboutToChange", "iconGeometry", "WindowClosedGrabRole", "retarget", "thumbnail_grid", "kwin/outline/plasma/outline.qml"])
def test_the_build_stops_when_kwin_has_renamed_something_that_our_files_use(name, tmp_path):
    root = base_with_kwin(tmp_path)
    assert check.windows(root) == []
    library = root / check.KWINS
    library.write_text(library.read_text().replace(name, "gone"))
    assert check.windows(root) and all(f'"{name}"' in line for line in check.windows(root))


@pytest.mark.parametrize("change", [{"X-Plasma-API": "cpp"}, {"KPlugin": {"Id": "squash", "EnabledByDefault": False}}, {"KPlugin": {"Id": "squash2", "EnabledByDefault": True}}, None])
def test_the_build_stops_when_kwin_has_no_effect_whose_place_ours_takes(change, tmp_path):
    about = base_with_kwin(tmp_path) / check.KWIN / "effects/squash/metadata.json"
    if change:
        about.write_text(json.dumps(json.loads(about.read_text()) | change))
    else:
        about.unlink()
    assert len(check.windows(tmp_path)) == 1 and "effect squash" in check.windows(tmp_path)[0]


@pytest.mark.skipif(not Path("/usr/include/KDecoration3").is_dir() or sys.platform != "linux", reason="needs the packages for building KDE programs")
def test_the_frame_compiles(tmp_path):
    (tmp_path / "work").mkdir()
    subprocess.run(["bash", FRAME / "build.sh"], cwd=tmp_path / "work", env={"PATH": "/usr/bin", "DESTDIR": str(tmp_path / "out"), "JOBS": "1", "CXXFLAGS": "-std=gnu++20 -O0 -fPIC -fvisibility=hidden", "LDFLAGS": "-Wl,--no-undefined"},
                   check=True)
    assert [str(p.relative_to(tmp_path / "out")) for p in (tmp_path / "out").rglob("*") if p.is_file()] == (FRAME / "makes.txt").read_text().split()
