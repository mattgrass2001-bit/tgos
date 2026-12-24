"""The look's pages for signing in, for the lock and for restarting: with a mistake in one of them KDE's own page comes, and nobody is locked out.
What a running program shows is seen in the image build (check.py pages) and in the lab, not here."""
import configparser
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

LOOK = Path(__file__).resolve().parent.parent / "packaging/look"
FILES = LOOK / "files"
SHELL = "usr/share/plasma/shells/org.kde.plasma.desktop/contents"
HOLDER, FRAME = FILES / SHELL / "lockscreen/LockScreen.qml", FILES / SHELL / "logout/Logout.qml"
SIGN_IN = FILES / "usr/share/tgos/sign-in"
SHIM = SIGN_IN / "org/kde/plasma/workspace/loginlockscreen/Footer.qml"
PARTS = FILES / "usr/lib64/qt6/qml/org/tgos/signin"
LOCK = PARTS / "Lock.qml"
SPLASH = FILES / "usr/share/plasma/look-and-feel/org.tgos.dark.desktop/contents/splash/Splash.qml"
PAGES = sorted([*PARTS.glob("*.qml"), *SIGN_IN.rglob("*.qml"), HOLDER, FRAME])
UNITS = FILES / "usr/lib/systemd/user"
LETTERS, START = FILES / "usr/libexec/tgos/letters", FILES / "usr/libexec/tgos/sign-in"

spec = importlib.util.spec_from_file_location("look_check", LOOK / "check.py")
check = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(check)


def bare(path):
    """The code without its comments and its texts."""
    return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"', lambda m: '""' if m[0][0] == '"' else "", path.read_text(), flags=re.S)


def imports(path):
    return set(re.findall(r"(?m)^import ([\w.]+)", path.read_text()))


# --- nobody is locked out


@pytest.mark.parametrize("file", [SHIM, HOLDER, FRAME], ids=["sign-in", "lock", "restart"])
def test_what_stands_between_kdes_page_and_ours_needs_nothing_but_qt(file):
    assert imports(file) == {"QtQuick"}, "when that is missing, neither our page nor KDE's comes"
    assert "Kirigami" not in bare(file) and "tgos" not in re.sub(r"/\*.*?\*/", "", bare(file), flags=re.S).lower()


def test_kdes_page_at_the_sign_in_goes_out_of_sight_only_while_ours_works():
    shim, page = SHIM.read_text(), (SIGN_IN / "SignIn.qml").read_text()
    assert "stands: status === Loader.Ready && item.works" in shim and "when: page.stands" in shim and "visible: stands" in shim
    works = re.search(r"property bool works: (.*)", page)[1]
    for part in "built", "width > 0", "Login.UserModel", "Login.SessionModel", "Authenticator.login", "handleLoginRequest":
        assert part in works, part
    assert "Loader.Error" not in shim, "a page that is still loading is no page either"


def test_the_locks_field_stands_behind_one_loader_that_has_a_way_back():
    """An error behind any other Loader would leave a locked PC without a field, and KDE's page would not come (UI-14)."""
    text = bare(LOCK)
    assert re.search(r"(?m)^    Front \{", text) and "Entry {" in bare(PARTS / "Front.qml")
    assert "Loader" not in bare(PARTS / "Front.qml") and "Loader" not in bare(PARTS / "Entry.qml")
    behind = re.findall(r'source: "file:///usr/lib64/qt6/qml/org/tgos/signin/(\w+)\.qml"', LOCK.read_text())
    assert text.count("Loader {") == len(behind) == 2 and set(behind) == {"Playing", "Told"}, "only what nobody needs to come in"
    listed = (PARTS / "qmldir").read_text()
    assert not [name for name in ("Playing", "Told", "Charge", "Power", "Lock") if re.search(rf"(?m)^{name} ", listed)], "a mistake in one of them would take the whole module along"


def test_the_lock_never_answers_inside_the_signal_that_asks():
    """kscreenlocker loses such an answer and waits for it for good: the wheel turns, and the right password opens nothing (KI-630)."""
    asked = re.search(r"function prompted\(.*?\n    \}\n", bare(LOCK), re.S)[0]
    assert re.search(r"if \(waiting\) \{\s*Qt\.callLater\(\(\) => ", asked) and asked.count("answer()") == 1


@pytest.mark.parametrize("name, ours", [("lockscreen/LockScreen.qml", HOLDER), ("logout/Logout.qml", FRAME)], ids=["lock", "restart"])
def test_kdes_page_stays_beside_ours_also_when_the_look_is_put_in_twice(tmp_path, name, ours):
    kdes = tmp_path / SHELL / name
    kdes.parent.mkdir(parents=True)
    kdes.write_text("// KDE's\n")
    for _ in range(2):
        done = subprocess.run(["bash", LOOK / "install.sh", tmp_path], capture_output=True, text=True)
        assert done.returncode == 0, done.stderr
        assert (kdes.parent / "KDE.qml").read_text() == "// KDE's\n" and kdes.read_text() == ours.read_text()
    text = ours.read_text()
    assert 'source = "KDE.qml"' in text and "Loader.Error" in text
    assert text.count('endsWith("KDE.qml")') == 2, "a Loader gives the name back as it was written, without a folder: with one asked for, the page says that it is ours"


def test_the_frame_for_restarting_passes_every_wish_on():
    frame, page = FRAME.read_text(), (PARTS / "Power.qml").read_text()
    wishes = set(re.findall(r"(?m)^    signal (\w+)\(", frame))
    asked = {("rebootRequested2" if one == "reboot2" else one + "Requested") for one in re.findall(r'"(\w+)"', re.search(r"for \(const name of \[(.*?)\]\)", frame)[1])}
    assert wishes == asked and set(re.findall(r"(?m)^    signal (\w+)\(", page)) <= wishes


def run_start(tmp_path, env=None, note=False):
    runtime = tmp_path / "run"
    runtime.mkdir(exist_ok=True)
    if note:
        (runtime / "tgos-sign-in-failed").touch()
    program = tmp_path / "greeter"
    program.write_text('#!/bin/sh\necho "path=${QML_IMPORT_PATH:-}"\nfor one in "$@"; do echo "$one"; done\nexit 7\n')
    program.chmod(0o755)
    done = subprocess.run(["sh", START, "--test"], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": str(runtime), "TGOS_GREETER": str(program), **(env or {})})
    assert done.returncode == 7, "what the program says at its end is lost, and nothing starts it again"
    return done.stdout.splitlines()


def test_after_an_error_the_sign_in_program_starts_as_kde_made_it(tmp_path):
    assert run_start(tmp_path)[0] == "path=/usr/share/tgos/sign-in"
    assert run_start(tmp_path, note=True) == ["path=", "--test"]


def unit(name):
    text = configparser.RawConfigParser(strict=False)
    text.optionxform = str
    text.read_string((UNITS / name).read_text())
    return text


def test_an_error_in_the_sign_in_program_or_in_its_kwin_never_leaves_a_black_screen():
    page = unit("plasma-login.service.d/50-tgos-look.conf")
    assert page["Service"]["Restart"] == "on-failure" and "tgos-sign-in-failed" in page["Service"]["ExecStopPost"] and page["Unit"]["OnFailure"] == "tgos-sign-in-again.service"
    assert 2 <= int(page["Unit"]["StartLimitBurst"]) <= 5, "KDE's own page has to get its turn, and the end has to come"
    assert "ExecStart=\nExecStart=/usr/libexec/tgos/sign-in\n" in (UNITS / "plasma-login.service.d/50-tgos-look.conf").read_text()
    kwin = unit("plasma-login-kwin_wayland.service.d/50-tgos-look.conf")
    assert kwin["Unit"]["OnFailure"] == "tgos-sign-in-again.service"
    assert re.match(r"-/usr/bin/timeout \d /usr/libexec/tgos/letters collect %t/tgos-letters$", kwin["Service"]["ExecStartPre"]), "it may neither fail the start nor hold it up"
    assert kwin["Service"]["EnvironmentFile"] == "-%t/tgos-letters" and "ExecStart" not in kwin["Service"], "KDE's line starts KWin"
    again = unit("tgos-sign-in-again.service")
    assert again["Unit"]["ConditionUser"] == "plasmalogin", "somebody's own desktop would end"


def test_a_password_check_that_never_answers_gets_words_and_an_end():
    page = (SIGN_IN / "SignIn.qml").read_text()
    waits = [(int(ms), what) for ms, what in re.findall(r"Timer \{ interval: (\d+); running: page\.busy && !page\.gone; onTriggered: (.*)", page)]
    assert [what for ms, what in waits if ms <= 15000 and "page.words.slow" in what] and [what for ms, what in waits if ms <= 90000 and ".again()" in what]


# --- the keyboard's letters at the sign-in

LIST = "! model\n  pc105 Generic\n\n! layout\n  us              English (US)\n  de              German\n  gr              Greek\n  fr              French\n  it              Italian\n\n! variant\n  nodeadkeys      de: German (no dead keys)\n"
ACCOUNTS = """#!/bin/bash
case "$*" in
*FindUserById*) echo '{"data":["/u/me"]}' ;;
*ListCachedUsers*) jq -n --slurpfile u "$USERS" '{data: [[$u[0] | keys_unsorted[] | "/u/" + .]]}' ;;
*get-property*) for one in "$@"; do case $one in /u/*) who=${one#/u/} ;; esac; done
  case "$*" in *UserName*) echo "{\\"data\\":\\"$who\\"}" ;; *) jq --arg who "$who" '{data: ($u[0][$who] // "")}' --slurpfile u "$USERS" -n ;; esac ;;
*set-property*) printf '%s' "${@: -1}" >"$USERS.set" ;;
esac
"""


@pytest.fixture
def letters(tmp_path):
    if not shutil.which("jq") or not shutil.which("awk"):
        pytest.skip("needs jq and awk, as the image has them")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin/busctl").write_text(ACCOUNTS)
    (tmp_path / "bin/busctl").chmod(0o755)
    (tmp_path / "evdev.lst").write_text(LIST)
    (tmp_path / "letters").write_text(LETTERS.read_text().replace("/usr/share/X11/xkb/rules/evdev.lst", str(tmp_path / "evdev.lst")))
    users = tmp_path / "users.json"

    def run(*args, says=None, env=None):
        users.write_text(json.dumps(says or {}))
        done = subprocess.run(["sh", tmp_path / "letters", *args], capture_output=True, text=True, timeout=30,
                              env={"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}", "USERS": str(users), "HOME": str(tmp_path), **(env or {})})
        assert done.returncode == 0, done.stderr
        return done

    run.folder = tmp_path
    return run


def collected(letters, says, system="us", variant=""):
    file = letters.folder / "out"
    letters("collect", str(file), says=says, env={"XKB_DEFAULT_LAYOUT": system, "XKB_DEFAULT_VARIANT": variant})
    return (dict(line.split("=", 1) for line in file.read_text().splitlines()), Path(f"{file}.who").read_text().split()) if file.exists() else None


def test_everybody_finds_their_own_letters_at_the_sign_in(letters):
    kwin, who = collected(letters, {"anna": "de(nodeadkeys),us", "ben": "us", "eleni": "gr", "old": ""})
    assert kwin == {"KWIN_XKB_DEFAULT_KEYMAP": "1", "XKB_DEFAULT_LAYOUT": "us,de,gr", "XKB_DEFAULT_VARIANT": ",nodeadkeys,"}, "the system's own one stays the first"
    assert who == ["anna:1", "ben:0", "eleni:2"]


@pytest.mark.parametrize("says", ["", "xx", "de(none)", "us", "$(touch x)", "de,`id`", "de\nXKB_DEFAULT_LAYOUT=xx", "a" * 5000, "us(nodeadkeys)"])
def test_letters_that_do_not_exist_change_nothing(letters, says):
    """KWin would stand there without a keymap, and nobody could type a password."""
    assert collected(letters, {"mallory": says}) is None


def test_there_is_room_for_four_and_the_systems_own_is_always_among_them(letters):
    kwin, who = collected(letters, {"a": "de", "b": "gr", "c": "fr", "d": "it"})
    assert kwin["XKB_DEFAULT_LAYOUT"] == "us,de,gr,fr" and who == ["a:1", "b:2", "c:3"]


def test_an_older_answer_does_not_stay(letters):
    assert collected(letters, {"a": "de"}) and collected(letters, {"a": "us"}) is None and not (letters.folder / "out.who").exists()


def test_the_desktop_tells_its_letters_and_only_when_they_are_new(letters):
    (letters.folder / ".config").mkdir()
    (letters.folder / ".config/kxkbrc").write_text("[Other]\nLayoutList=fr\n[Layout]\nLayoutList=de,us\nVariantList=nodeadkeys,\nUse=true\n")
    letters("tell", says={"me": "us"})
    told = letters.folder / "users.json.set"
    assert told.read_text() == "de(nodeadkeys),us"
    told.unlink()
    letters("tell", says={"me": "de(nodeadkeys),us"})
    assert not told.exists()


def test_everybody_may_write_only_their_own_letters():
    file = FILES / "usr/share/dbus-1/interfaces/org.tgos.SignIn.xml"
    assert (FILES / "usr/share/accountsservice/interfaces/org.tgos.SignIn.xml").resolve() == file.resolve()
    marks = {one.get("name"): one.get("value") for one in ET.parse(file).iter("annotation")}
    assert marks["org.freedesktop.Accounts.VendorExtension"] == "true" and marks["org.freedesktop.Accounts.Authentication.ChangeOwn"].endswith("change-own-user-data")
    assert "org.freedesktop.Accounts.Authentication.ChangeAny" not in marks, "accounts-daemon asks an administrator then"
    for name in "tgos-letters.path", "tgos-letters.service":
        assert unit(name)["Unit"]["ConditionUser"] == "!@system" and (UNITS / "plasma-core.target.wants" / name).resolve() == (UNITS / name).resolve()


def test_the_page_learns_the_picture_and_the_letters(tmp_path):
    (tmp_path / "run").mkdir()
    (tmp_path / "run/tgos-letters.who").write_text("anna:1 ben:0\n")
    assert "layouts=anna:1 ben:0" in run_start(tmp_path)
    text, page = START.read_text(), (SIGN_IN / "SignIn.qml").read_text()
    assert set(re.findall(r'"?(\w+)=(?:own|\$name|\$\(cat "\$XDG)', text)) == set(re.findall(r'told\("(\w+)"\)', page)) == {"picture", "layout", "layouts"}
    order = re.search(r"picture=\$\(cat (.*?) 2>", text)[1].split()
    assert order == ["/etc/plasmalogin.conf.d/*.conf", "/usr/lib/plasmalogin/defaults.conf", "/usr/lib/plasmalogin/plasmalogin.conf.d/*.conf", "/etc/plasmalogin.conf"], "KDE's order"


# --- the build starts the real programs


def pages(tmp_path, monkeypatch, **program):
    """A base whose three programs only say what they are told to."""
    for name, (path, *_) in check.PAGES.items():
        path = tmp_path / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(program.get(name.removeprefix("tgos-").replace("-", "_"), f"#!/bin/sh\necho '{name}: the page stands' >&2\nexec sleep 30\n"))
        path.chmod(0o755)
    monkeypatch.setattr(check.time, "sleep", lambda s, real=check.time.sleep: real(min(s, 0.3)))
    return check.pages(tmp_path, wait=3)


def test_a_build_in_which_every_page_stands_goes_on(tmp_path, monkeypatch):
    assert pages(tmp_path, monkeypatch) == []


@pytest.mark.parametrize("name, program", [
    ("lock", "#!/bin/sh\nexec sleep 30\n"),
    ("sign_in", "#!/bin/sh\necho \"tgos-sign-in: KDE's own page\" >&2\nexec sleep 30\n"),
    ("power", "#!/bin/sh\necho 'tgos-power: the page stands' >&2\nexit 1\n"),
    ("lock", "#!/bin/sh\necho 'tgos-lock: the page stands' >&2\necho 'file:///usr/lib64/qt6/qml/org/tgos/signin/Playing.qml:78:1: Unexpected token' >&2\nexec sleep 30\n"),
], ids=["silent", "KDE's page", "ended", "a part with a mistake"])
def test_a_page_that_does_not_stand_stops_the_build(tmp_path, monkeypatch, name, program):
    gone = pages(tmp_path, monkeypatch, **{name: program})
    assert len(gone) == 1 and "tgos-" + name.replace("_", "-") in gone[0]


def test_every_page_says_that_it_stands_and_the_image_build_asks_for_it():
    text = {"tgos-lock": HOLDER, "tgos-sign-in": SHIM, "tgos-power": FRAME}
    assert set(text) == set(check.PAGES) and all(f'"{name}: the page stands"' in file.read_text() for name, file in text.items())
    assert (LOOK / "install.sh").read_text().rstrip().endswith('[ -n "$DESTDIR" ] || python3 -I -B "$HERE/check.py" pages /')


# --- they belong to the rest


@pytest.mark.parametrize("file", [*PAGES, SPLASH], ids=lambda f: f.stem)
def test_the_pages_keep_to_the_looks_rules(file):
    text = bare(file)
    own = {"SignIn": {"#000000"}, "Ground": {"#000000"}, "Splash": {"#000000", "#f0f2f5"}}.get(file.stem, set())       # the start picture's own colors
    assert set(re.findall(r"#[0-9a-fA-F]{6,8}", file.read_text())) <= own, "colors come from the scheme"
    assert not re.findall(r"\bduration: \d", text), "movements follow the system's speed, and stop where a person turned them off"
    assert not [word for word in ("Animator", "SpringAnimation", "SmoothedAnimation", "velocity:", "Screen.devicePixelRatio", "OutBounce", "OutElastic") if word in text]
    for sign in "{}", "()", "[]":
        assert text.count(sign[0]) == text.count(sign[1])
    assert "OutBack" not in text and "loops: Animation.Infinite" not in text, "nothing moves to get attention"


def test_the_parts_that_the_pages_name_are_there():
    listed = {m[0]: m[1] for m in re.findall(r"(?m)^(?:singleton )?(\w+) 1\.0 (\w+\.qml)$", (PARTS / "qmldir").read_text())}
    by_path = {name for file in PAGES for name in re.findall(r"org/tgos/signin/(\w+)\.qml", file.read_text())} | {"Charge"}
    assert {**listed, **{name: f"{name}.qml" for name in by_path}} == {p.stem: p.name for p in PARTS.glob("*.qml")}
    assert not set(listed) & by_path


def test_every_language_has_every_word():
    text = (PARTS / "words.js").read_text()
    keys = json.loads(re.search(r"const KEYS = (\[.*?\]);", text)[1])
    lines = {m[0]: json.loads(m[1]) for m in re.findall(r"(?m)^    (\w+): (\[.*\]),$", text)}
    assert len(lines) > 20 and "en" in lines and all(len(words) == len(keys) and all(words) for words in lines.values())
    used = {key for file in PAGES for key in re.findall(r"\bwords\.(\w+)", file.read_text()) if key != "js"}
    assert used == set(keys)


def test_what_is_typed_is_never_written_anywhere():
    for file in PAGES:
        for said in re.findall(r"console\.\w+\((.*)\)", file.read_text()):
            assert not re.search(r"secret|password|typed", said, re.I), file.name
    assert not re.search(r"(?m)^\s*(?:import QtCore|.*\bSettings \{)", "".join(p.read_text() for p in PAGES))


def test_nobody_restarts_or_shuts_down_from_the_lock():
    text = LOCK.read_text()
    assert not re.search(r"session\.(?:requestReboot|requestShutdown|requestLogout)|system-(?:reboot|shutdown)", text)
    assert "ask" in re.search(r"function end\(.*?\n    \}", (SIGN_IN / "SignIn.qml").read_text(), re.S)[0], "at the sign-in it would end somebody else's open desktop without a word"


@pytest.mark.parametrize("file", sorted(LOOK.rglob("*.qml")), ids=lambda f: f"{f.parent.parent.name}-{f.stem}")
def test_nothing_is_declared_twice(file):
    """Two branches that add the same line are merged without a word, and then Qt loads neither the file nor any page that uses it."""
    names = re.findall(r"(?m)^    (?:(?:readonly|required|default) )*property [\w.<>]+ (\w+)", file.read_text())
    assert len(names) == len(set(names)), sorted({n for n in names if names.count(n) > 1})


def test_no_part_has_the_name_of_a_shared_one():
    """Qt takes the one of the module that a file imports, not the one beside the file, and the page does not load."""
    shared, ours = ({p.stem for p in (LOOK / "files/usr/lib64/qt6/qml/org/tgos" / name).glob("*.qml")} for name in ("look", "signin"))
    assert shared and ours and not shared & ours
