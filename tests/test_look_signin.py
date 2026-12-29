"""The look's pages for signing in, for the lock and for restarting: with a mistake in one of them KDE's own page comes, and nobody is locked out.
What a running program shows is seen in the image build (check.py pages) and in the lab, not here."""
import configparser
import errno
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
    for part in "built", "width > 0", "Login.UserModel", "Login.SessionModel", "Authenticator.login", "handleLoginRequest", "typed || !!person?.name":
        assert part in works, part
    assert re.findall(r"Loader\.Error.*", shim) == ["Loader.Error) { console.info(\"tgos-sign-in: KDE's own page\") }"], "a page that is still loading is no page either"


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


@pytest.mark.parametrize("file, page, wait", [(HOLDER, LOCK, 5000), (FRAME, PARTS / "Power.qml", 2000)], ids=["lock", "power"])
def test_a_page_that_is_there_and_does_not_work_goes_too(file, page, wait):
    """A Loader notices a mistake in the file, and not that something the page needs is missing in KDE's program."""
    timer = re.search(r'Timer \{ interval: (\d+); running: page\.item\?\.works === false; onTriggered: \{ console\.info\("tgos-\w+: something that the page needs is missing"\); page\.source = "KDE\.qml" \} \}', file.read_text())
    assert timer and int(timer[1]) <= wait and re.search(r"(?m)^    readonly property bool works: .*(?:typeof |!!)", page.read_text())


def test_escape_takes_a_restart_back_whatever_the_page_does():
    assert re.search(r"(?m)^    Keys\.onEscapePressed: root\.cancelRequested\(\)$", bare(FRAME))


def test_the_list_for_ctrl_alt_del_marks_what_enter_would_press():
    """The mark is given once the window has the keyboard: before that Qt takes it and shows nothing."""
    text = (PARTS / "Power.qml").read_text()
    assert re.search(r"Window\.onActiveChanged: \{\n        if \(Window\.active && list\) \{[^}]*forceActiveFocus\(Qt\.TabFocusReason\)", text) and "Component.onCompleted: if (index === 0)" not in text


def test_a_sign_in_page_that_goes_gives_the_keyboard_to_kdes():
    text = bare(SHIM)
    assert re.search(r"enabled: stands\b", text) and re.search(r"if \(!stands\) \{ Qt\.callLater\(footer\.typing\) \}", text)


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
    done = subprocess.run(["sh", START, "--test"], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": str(runtime), "TGOS_GREETER": str(program), "TGOS_SIGN_IN": str(SIGN_IN), **(env or {})})
    assert done.returncode == 7, "what the program says at its end is lost, and nothing starts it again"
    return done.stdout.splitlines()


def test_after_an_error_the_sign_in_program_starts_as_kde_made_it(tmp_path):
    assert run_start(tmp_path)[0] == f"path={SIGN_IN}"
    assert run_start(tmp_path, note=True) == ["path=", "--test"]


def test_without_our_page_the_sign_in_program_starts_as_kde_made_it(tmp_path):
    assert run_start(tmp_path, env={"TGOS_SIGN_IN": str(tmp_path / "gone")}) == ["path=", "--test"]
    line = re.findall(r"^ExecStart=(/bin/sh -c .*)$", (UNITS / "plasma-login.service.d/50-tgos-look.conf").read_text(), re.M)
    assert len(line) == 1
    text = re.fullmatch(r"/bin/sh -c '(.*)'", line[0])[1]
    ours, kdes = tmp_path / "ours", tmp_path / "kdes"
    kdes.write_text("#!/bin/sh\necho kde\n")
    kdes.chmod(0o755)
    text = text.replace("/usr/libexec/tgos/sign-in", str(ours)).replace("/usr/libexec/plasma-login-greeter", str(kdes))
    assert subprocess.run(["sh", "-c", text], capture_output=True, text=True).stdout == "kde\n", "the script is missing"
    ours.write_text("#!/bin/sh\necho ours\n")
    ours.chmod(0o755)
    assert subprocess.run(["sh", "-c", text], capture_output=True, text=True).stdout == "ours\n"


def unit(name):
    text = configparser.RawConfigParser(strict=False)
    text.optionxform = str
    text.read_string((UNITS / name).read_text())
    return text


def test_an_error_in_the_sign_in_program_or_in_its_kwin_never_leaves_a_black_screen():
    page = unit("plasma-login.service.d/50-tgos-look.conf")
    assert page["Service"]["Restart"] == "on-failure" and "tgos-sign-in-failed" in page["Service"]["ExecStopPost"] and page["Unit"]["OnFailure"] == "tgos-sign-in-again.service"
    assert 2 <= int(page["Unit"]["StartLimitBurst"]) <= 5, "KDE's own page has to get its turn, and the end has to come"
    assert "ExecStart=\nExecStart=/bin/sh -c " in (UNITS / "plasma-login.service.d/50-tgos-look.conf").read_text(), "without the empty line systemd would take neither"
    kwin = unit("plasma-login-kwin_wayland.service.d/50-tgos-look.conf")
    assert kwin["Unit"]["OnFailure"] == "tgos-sign-in-again.service"
    assert re.match(r"-/usr/bin/timeout \d /usr/libexec/tgos/letters collect %t/tgos-letters$", kwin["Service"]["ExecStartPre"]), "it may neither fail the start nor hold it up"
    assert kwin["Service"]["EnvironmentFile"] == "-%t/tgos-letters" and "ExecStart" not in kwin["Service"], "KDE's line starts KWin"
    again = unit("tgos-sign-in-again.service")
    assert again["Unit"]["ConditionUser"] == "plasmalogin", "somebody's own desktop would end"
    assert again["Unit"]["StartLimitIntervalSec"] == "0", "the sixth new screen in ten seconds would not come"
    assert again["Service"]["ExecStart"] == "/usr/libexec/tgos/sign-in-again" and "TimeoutStartSec" not in again["Service"], "it may have to wait for a desktop"


AGAIN = FILES / "usr/libexec/tgos/sign-in-again"


def a_seat(tmp_path, *fronts, holder="4711"):
    """The programs that the script asks. FRONTS: who has the screen at each question, the last one from then on; "gone" is the daemon that has taken the old screen away."""
    (tmp_path / "fronts").write_text("\n".join(fronts) + "\n")
    for name, does in {"loginctl": f'''case $1 in show-seat) echo 7 ;; *) head -n 1 {tmp_path}/fronts; [ $(wc -l <{tmp_path}/fronts) = 1 ] || sed -i 1d {tmp_path}/fronts ;; esac''',
                       "pgrep": f"echo {holder}", "timeout": 'shift; "$@"', "sleep": f'echo "sleep $*" >>{tmp_path}/did', "systemctl": f'echo "systemctl $2 $(echo $* | wc -w)" >>{tmp_path}/did'}.items():
        (tmp_path / name).write_text("#!/bin/sh\n" + does + "\n")
        (tmp_path / name).chmod(0o755)
    text = AGAIN.read_text().replace("kill -", f"{tmp_path}/kill -")                 # the shell has a kill of its own
    (tmp_path / "kill").write_text(f'#!/bin/sh\n[ "$1" != -0 ] || exec grep -qv gone {tmp_path}/fronts\necho "kill $*" >>{tmp_path}/did\n')
    (tmp_path / "kill").chmod(0o755)
    env = {"PATH": f"{tmp_path}:{os.environ['PATH']}"}
    return lambda *a: subprocess.run(["sh", "-c", text, "sign-in-again", *a], env=env, capture_output=True, text=True, timeout=20), tmp_path / "did"


GREETER, DESKTOP, CONSOLE = "Type=wayland Class=greeter", "Type=wayland Class=user", "Type=tty Class=user"
ANEW = ["systemctl stop 5", "systemctl reset-failed 4", "sleep 1", "kill -INT 4711"]


@pytest.mark.parametrize("fronts, did", [
    ((GREETER,), ANEW), (("",), ANEW), ((CONSOLE,), ANEW),
    ((DESKTOP, DESKTOP, "gone"), ["sleep 2"] * 2),                                   # five seconds after the sign-in the daemon has taken the old screen away
    ((DESKTOP, GREETER), ["sleep 2", *ANEW]),                                        # somebody else wants to sign in, and this is the screen they get
    ((GREETER, DESKTOP, "gone"), [*ANEW[:3], "sleep 2"]),                            # the desktop came while the old screen was being cleared
])
def test_a_new_sign_in_screen_never_takes_a_desktop_away(tmp_path, fronts, did):
    """KDE's daemon ends the desktop with the sign-in screen that opened it, when that one goes with an error in the first five seconds."""
    run, log = a_seat(tmp_path, *fronts)
    assert run().returncode == 0
    assert log.read_text().splitlines() == did


def test_without_a_sign_in_screen_there_is_nothing_to_start_anew(tmp_path):
    run, log = a_seat(tmp_path, GREETER, holder="")
    assert run().returncode == 0 and not log.exists()


@pytest.mark.parametrize("front, desktop", [(GREETER, False), (DESKTOP, True), ("Type=x11 Class=user", True), (CONSOLE, False), ("", False)])
def test_the_note_asks_whether_a_desktop_has_the_screen(tmp_path, front, desktop):
    run, log = a_seat(tmp_path, front)
    assert (run("desktop").returncode == 0) == desktop and not log.exists()


@pytest.mark.parametrize("result, note", [("success", False), ("exit-code", True), ("core-dump", True), ("signal", True)])
def test_the_note_that_brings_kdes_page_is_left_after_an_error_and_only_then(tmp_path, result, note):
    page = unit("plasma-login.service.d/50-tgos-look.conf")
    line = re.fullmatch(r"/bin/sh -c '(.*)'", page["Service"]["ExecStopPost"])[1]
    assert "/usr/libexec/tgos/sign-in-again desktop || " in line
    subprocess.run(["sh", "-c", line], env={"PATH": os.environ["PATH"], "XDG_RUNTIME_DIR": str(tmp_path), "SERVICE_RESULT": result}, check=True)
    assert [one.name for one in tmp_path.iterdir()] == ["tgos-sign-in-failed"] * note and "/tgos-sign-in-failed" in START.read_text()
    assert int(page["Unit"]["StartLimitIntervalSec"]) > 0, "0 means that it is started again forever"


def test_the_reason_stays_when_the_daemon_says_twice_that_it_failed():
    page = (SIGN_IN / "SignIn.qml").read_text()
    assert re.findall(r"(.*)said = \[\]", page) == ["            "] and page.index("onSent:") < page.index("said = []") < page.index("handleLoginRequest(who"), "only a new try forgets it"


def test_a_name_that_is_being_typed_does_not_change_the_letters():
    page, front = (SIGN_IN / "SignIn.qml").read_text(), (PARTS / "Front.qml").read_text()
    assert '(typed ? naming ? "" : typedName : person?.name)' in page and "readonly property bool naming: who.activeFocus" in front


@pytest.mark.skipif(not shutil.which("node"), reason="needs node, as GitHub's machines have it")
@pytest.mark.parametrize("what, shows", [
    ("typed = false, person = {name: 'ana', needsPassword: true}, refused = '', bus = {item: {open: {ben: 'no'}}}", "field"),
    ("typed = false, person = {name: 'ana', needsPassword: true}, refused = '', bus = {item: {open: {ben: 'yes', ana: 'no'}}}", "button"),
    ("typed = false, person = {name: 'ana', needsPassword: true}, refused = '', bus = {item: {open: {ana: 'yes'}}}", "both"),
    ("typed = false, person = {name: 'ana', needsPassword: false}, refused = '', bus = {item: {open: {ana: ''}}}", "both"),
    ("typed = false, person = {name: 'ana', needsPassword: false}, refused = '', bus = {item: null}", "button"),
    ("typed = false, person = {name: 'ana', needsPassword: true}, refused = '', bus = {item: null}", "field"),
    ("typed = false, person = {name: 'ana', needsPassword: false}, refused = 'ana', bus = {item: {open: {ana: 'no'}}}", "field"),
    ("typed = false, person = {name: 'ana', needsPassword: true}, refused = 'ana', bus = {item: {open: {ana: 'yes'}}}", "field"),
    ("typed = false, person = {name: 'ana', needsPassword: true}, refused = 'ben', bus = {item: {open: {ana: 'no'}}}", "button"),
    ("typed = true, person = {name: 'ana', needsPassword: false}, refused = '', bus = {item: {open: {ana: 'yes'}}}", "field"),
    ("typed = false, person = null, refused = '', bus = {item: {open: {}}}", "field"),
], ids=["a password", "a password that was taken away", "none, and a wallet", "none, and nobody has said whether there is a wallet", "never had one", "the system says nothing", "the button opened nothing",
        "the button beside the field opened nothing", "somebody else's button opened nothing", "a typed name", "nobody"])
def test_without_a_password_there_is_a_button_and_a_field_when_it_is_of_use(what, shows):
    """An empty field does not say that Return is enough. But a button for somebody who has a password would leave no place to type it, and what is typed opens the wallet of an account without one."""
    page = (SIGN_IN / "SignIn.qml").read_text()
    wallet, optional, asks = (re.search(rf"(?m)^    (?:readonly property var )?{name}: (.*)$", page)[1] for name in ("wallet", "optional", "asksSecret"))
    done = subprocess.run([shutil.which("node"), "-e", f"const {what}; const wallet = {wallet}; const optional = {optional}; const asks = {asks}; console.log(optional && asks ? 'both' : optional ? 'wrong' : asks ? 'field' : 'button')"],
                          capture_output=True, text=True, timeout=30)
    assert done.stdout == f"{shows}\n", done.stderr
    front = (PARTS / "Front.qml").read_text()
    assert "visible: (!front.asksSecret || front.optional) && front.buttonText" in front and "visible: front.asksSecret\n" in front
    failed = re.search(r"(?s)function onLoginFailed\(\) \{(.*?)\n        \}", page)[1]
    assert failed.index("page.refused = page.person?.name") < failed.index("typing"), "the field comes, and with it the keyboard"
    assert 'refused = "";' in re.search(r"function choose\(.*", page)[0], "somebody else, or the same person once more, gets the button again"
    says = re.search(r"page\.message = (page\.said\.length .*);", failed)[1]
    for said, gave, text in ("[]", "true", "wrong password"), ("[]", "false", "failed"), ("['locked']", "false", "locked"):
        done = subprocess.run([shutil.which("node"), "-e", f"const page = {{said: {said}, gave: {gave}, words: {{wrong: 'wrong password'}}, failed: 'failed'}}; console.log({says})"], capture_output=True, text=True, timeout=30)
        assert done.stdout == f"{text}\n", "nobody hears of a wrong password who typed none"
    gave = re.search(r"\bgave = (.*);", page)
    assert gave.start() < page.index("state.handleLoginRequest(")
    for asks, optional, secret, answer in ("true", "false", "", "true"), ("true", "true", "", "false"), ("true", "true", "x", "true"), ("false", "false", "", "false"):
        done = subprocess.run([shutil.which("node"), "-e", f"const asksSecret = {asks}, optional = {optional}, secret = '{secret}'; console.log({gave[1]})"], capture_output=True, text=True, timeout=30)
        assert done.stdout == f"{answer}\n", done.stderr


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
@pytest.mark.parametrize("words, says", [({}, "Login Failed"), ({"Login Failed": "Anmeldung fehlgeschlagen"}, "Anmeldung fehlgeschlagen"), ({"Authentication failure": "Fehler"}, "Fehler")])
def test_a_button_that_opens_nothing_says_so_in_plain_words(words, says):
    """KDE's words, the system's where KDE has none in this language, and never the system's in English."""
    failed = re.search(r"(?m)^ +failed: (.*)", (SIGN_IN / "SignIn.qml").read_text())[1]
    done = subprocess.run([shutil.which("node"), "-e", f"const has = {json.dumps(words)}, i18nd = (where, text) => has[text] ?? text, Gaps = {{other: (text, english, also) => text === english ? also : text}}; console.log({failed})"],
                          capture_output=True, text=True, check=True)
    assert done.stdout.strip() == says


def test_a_lock_that_one_press_opens_does_not_ask_for_a_finger():
    """The check for fingers is ended with the other one, and without an answer from it kscreenlocker says after two seconds that there is a reader."""
    hint = re.search(r"(?s)\n        hint: (.*?)\n\n", LOCK.read_text())[1]
    known = "const access = {slowKeysEnabled: false}, authenticator = {authenticatorTypes: 1}, ScreenLocker = {Authenticator: {Fingerprint: 1}}, words = {finger: 'finger'}"
    for is_open, text in ("true", ""), ("false", "finger"):
        done = subprocess.run([shutil.which("node"), "-e", f"{known}, root = {{open: {is_open}}}; console.log({hint})"], capture_output=True, text=True, timeout=30)
        assert done.stdout == f"{text}\n", done.stderr


def test_the_sign_in_asks_the_accounts_service_who_has_no_password():
    """KDE's list looks only into /etc/passwd, and a password that was taken away is empty in /etc/shadow, which the page can't read and must not."""
    text = (SIGN_IN / "Bus.qml").read_text()
    assert 'member: "ListCachedUsers"' in text and "Number(person.PasswordMode) === 2" in text and "[String(person.UserName)]: wallet" in text
    assert re.search(r'"org\.tgos\.SignIn", own => add\(String\(own\.Wallet\)\), \(\) => add\(""\)\)', text), "an account that has never told of a wallet still gets the button"
    assert "shadow" not in "".join(f.read_text() for f in (SIGN_IN / "SignIn.qml", START, LETTERS))


def test_a_password_check_that_never_answers_gets_words_and_an_end():
    page = (SIGN_IN / "SignIn.qml").read_text()
    waits = [(int(ms), what) for ms, what in re.findall(r"Timer \{ interval: (\d+); running: page\.busy && !page\.gone; onTriggered: (.*)", page)]
    assert [what for ms, what in waits if ms <= 15000 and "page.words.slow" in what] and [what for ms, what in waits if ms <= 90000 and ".again()" in what]


# --- what the lock decides

NODE = shutil.which("node")


@pytest.mark.skipif(not NODE, reason="needs node, as GitHub's machines have it")
@pytest.mark.parametrize("case, wanted", [
    ("the right password, sent before the check asks", {"open": True, "got": ["right"]}),
    ("a wrong one, and the right one at once", {"open": True, "got": ["wrong", "right"]}),
    ("nothing typed", {"open": False, "got": [], "awake": True, "waiting": False}),
    ("a code after the password", {"open": True, "got": ["right", "123"], "early": False, "field": "", "says": "Code: "}),
    ("a check that does not ask at first", {"open": True, "got": ["right"]}),
    ("a check that never decides", {"open": True, "got": ["right", "right"], "says": "SLOW", "field": ""}),
    ("a screen that comes while the check waits", {"open": True, "got": ["right"]}),
    ("Return twice", {"open": True, "got": ["wrong", "right"]}),
    ("somebody hammers on the keys", {"open": True, "got": ["right"]}),
    ("the pointer goes to another screen after Return", {"open": False, "got": ["right"], "checked": True, "awake": True, "after": False}),
    ("Return on a page that sleeps", {"open": False, "got": [], "awake": True, "field": ""}),
    ("no password is set", {"open": True, "got": [], "button": True, "early": False}),
    ("no password is set, and something was sent at once", {"open": True, "got": []}),
    ("a finger", {"open": True, "got": []}),
    ("letters typed on another screen", {"open": False, "got": [], "awake": [True, False], "field": "ri"}),
], ids=lambda x: x if isinstance(x, str) else "")
def test_the_lock_opens_with_the_right_password_and_only_then(case, wanted):
    done = subprocess.run([NODE, Path(__file__).with_name("look_signin_logic.js"), LOCK, case], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout) == {**wanted, "lost": 0}


def test_what_belongs_to_a_check_goes_with_it_and_not_with_a_screen():
    """All screens share one check. A screen that comes while it runs must not forget where it stands: the password would then not be sent."""
    text = LOCK.read_text()
    assert "Shared.asked = Shared.sent" in re.search(r"function onAuthenticatorChanged\(\) \{.*", text)[0]
    assert "Shared" not in re.search(r"function take\(\): void \{.*?\n {20}\}", text, re.S)[0]
    assert "Shared.held = false" not in (PARTS / "Power.qml").read_text(), "a second screen would start the countdown again that somebody stopped"


# --- with the keyboard alone


def test_the_menu_starts_at_its_first_line_and_tab_stays_in_it():
    """The second opening stood on "Restart" where the first one stood on "Sleep"."""
    text = (PARTS / "Drop.qml").read_text()
    assert "(byKeys && lines.count ? lines.itemAt(0) : nobody).forceActiveFocus(Qt.TabFocusReason)" in text
    line = re.search(r"(?s)\n            Line \{.*?\n            \}", text)[0]
    assert "Keys.onTabPressed: drop.step(1)" in line and "Keys.onBacktabPressed: drop.step(-1)" in line


def test_escape_in_the_locks_menu_forgets_the_password():
    """kscreenlocker turns the screen off when this key comes up. The letters stayed in the field, and the next Return opened the PC."""
    assert "drop.close(); drop.escaped()" in (PARTS / "Drop.qml").read_text() and "onEscaped: corner.escaped()" in (PARTS / "Corner.qml").read_text()
    assert "corner.onEscaped: { root.forget(); root.sleep() }" in LOCK.read_text()


def test_tab_wakes_the_lock_and_nothing_hidden_is_chosen():
    front, lock = (PARTS / "Front.qml").read_text(), LOCK.read_text()
    assert front.count("Keys.onTabPressed: event => front.next(event)") == front.count("Keys.onBacktabPressed: event => front.next(event)") == 3
    assert front.count("enabled: front.awake\n") == 2, "the corner and the people"
    assert "front.typing()" in re.search(r"(?s)function sleep\(\).*?\n    \}", lock)[0], "letters typed at the resting page went to a hidden button"
    assert re.search(r"onActiveFocusItemChanged\(\) \{ if \(root\.awake\) \{ rest\.restart\(\)", lock), "the page fell asleep under somebody who goes through it with Tab"


def test_a_key_that_is_held_is_one_press():
    for name in "Person", "Entry":
        assert "event.isAutoRepeat" in (PARTS / f"{name}.qml").read_text(), name


def test_the_arrows_go_between_the_people_and_the_buttons():
    for file in SIGN_IN / "SignIn.qml", PARTS / "Corner.qml":
        text = file.read_text()
        assert "Qt.Key_Right) - (event.key === Qt.Key_Left)" in text and "Qt.RightToLeft ? -" in text, file.name


def test_who_hears_the_screen_is_told_what_changes():
    """A name that changes is not read out: only an announcement is."""
    front = (PARTS / "Front.qml").read_text()
    assert "onTextChanged: front.tell(told.text)" in front and "onNameChanged: tell(name)" in front and "onTold: text => front.tell(text)" in front
    assert "Accessible.announce(" in front and "Accessible.announce(" in (PARTS / "Power.qml").read_text() and "Accessible.announce(" in (PARTS / "Drop.qml").read_text()


@pytest.mark.skipif(not NODE, reason="needs node, as GitHub's machines have it")
def test_the_day_reads_well_in_every_order():
    forms = {"dddd, MMMM d, yyyy": "dddd, MMMM d", "dddd, d. MMMM yyyy": "dddd, d. MMMM", "yyyy年M月d日dddd": "M月d日dddd", "dddd, y. 'gada' d. MMMM": "dddd, d. MMMM",
             "y թ. MMMM d, dddd": "MMMM d, dddd", "y('e')'ko' MMMM'ren' d('a'), dddd": "y('e')'ko' MMMM'ren' d('a'), dddd"}
    code = (PARTS / "day.js").read_text().replace(".pragma library", "") + f"\nconsole.log(JSON.stringify({json.dumps(list(forms))}.map(withoutYear)))"
    done = subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30)
    assert json.loads(done.stdout) == list(forms.values())


@pytest.mark.skipif(not NODE, reason="needs node, as GitHub's machines have it")
def test_hong_kong_reads_the_signs_it_uses():
    code = (PARTS / "words.js").read_text().replace(".pragma library", "") + '\nconsole.log(JSON.stringify(["zh_HK", "zh_TW", "zh_SG", "nn_NO", "C", "el_GR"].map(one => [of(one).wrong, of(one).own])))'
    said = json.loads(subprocess.run([NODE, "-e", code], capture_output=True, text=True, timeout=30).stdout)
    assert said[0] == said[1] != said[2] and said[3][1] and said[4][1] and not said[5][1]


# --- the words that KDE lacks


def gaps(run, language="da_DK"):
    text = (PARTS / "Gaps.qml").read_text()
    table = re.search(r"readonly property var gaps: (\(\{.*?\n    \}\))\n", text, re.S)[1]
    own = re.search(r"readonly property var own: (.*)", text)[1].replace("Qt.locale().name", json.dumps(language))
    said = [re.sub(r": (?:string|var)\b", "", one) for one in re.findall(r"(?s)    (function \w+\([^)]*\): string \{.*?\}(?=\n))", text)]
    assert len(said) == 3
    done = subprocess.run([NODE, "-e", f"const gaps = {table}, own = {own};\n" + "\n".join(said) + f"\nconsole.log(JSON.stringify({run}))"], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@pytest.mark.skipif(not NODE, reason="needs node, as GitHub's machines have it")
def test_a_word_that_kde_lacks_comes_from_our_own_table():
    assert gaps('[it("Restarting in 1 second", 1), it("Restarting in 30 seconds", 30), word("&Restart Now"), word("Annuller"), it("Password")]') == \
        ["Genstarter om 1 sekund", "Genstarter om 30 sekunder", "Genstart nu", "Annuller", "Password"]
    assert gaps('[it("Restarting in 30 seconds", 30), word("&Restart Now"), word("再起動(&R)")]', "ja_JP") == ["Restarting in 30 seconds", "Restart Now", "再起動"]
    assert gaps('[word("&Cancel"), it("%1 is not a number", 1)]', "nn_NO") == ["Avbryt", "%1 is not a number"]
    assert gaps('[word("&Cancel")]', "C") == ["Cancel"]
    assert gaps('[other("Password", "Password", "Κωδικός"), other("Passwort", "Password", "Password")]', "el_GR") == ["Κωδικός", "Passwort"]
    for language, words in gaps("gaps").items():
        for text, own in words.items():
            assert own and ("%1" in text) == ("%1" in own) and "&" not in own, (language, text)


def test_the_words_for_a_wrong_password_are_kdes_where_we_have_none():
    front, words = (PARTS / "Front.qml").read_text(), (PARTS / "words.js").read_text()
    assert re.search(r"return ours\.own \? ours : Object\.assign\(ours, \{ wrong: failed", front) and re.search(r"\bown\b", words)
    for page in LOCK, SIGN_IN / "SignIn.qml":
        assert re.search(r"(?m)^ +failed: (?:Gaps\.other\()*i18nd", page.read_text()), page.name


# --- who may be told apart, and reached


def test_two_accounts_of_one_name_show_the_name_of_the_account_too():
    text = (SIGN_IN / "SignIn.qml").read_text()
    assert "page.twice.includes(realName) ? `${realName} (${name})`" in text
    assert not re.search(r"\bone\??\.realName|person\??\.realName", text), "every place shows the name that can be told apart"


def test_every_account_can_be_reached_and_there_is_a_way_back_from_typing_a_name():
    text = (SIGN_IN / "SignIn.qml").read_text()
    limit = int(re.search(r"model: people\.count < (\d+) \? people\.count : 0", text)[1])
    assert "visible: page.typed || index !== page.state.userListIndex" in text and f"visible: page.typed && people.count >= {limit}" in text
    assert "if (people.count === 0) { state.loginState = 1 }" in text, "an account from elsewhere is in no list"
    scroll = re.search(r"(?m)^    Flickable \{.*?^    \}", text, re.S)[0]
    assert "page.roomForMore" in scroll and "onAtChanged" in scroll and "Repeater" in scroll, "on a small screen the last ones are below its edge"
    assert "width: Math.max(parent.width, list.width)" in scroll, "it cuts off what is wider than itself"


def test_enter_that_wakes_a_black_screen_sends_nothing():
    assert re.search(r"onSent: \{\n        if \(night\.opacity > 0\.5\) \{ return \}", bare(SIGN_IN / "SignIn.qml"))


def test_the_eye_closes_by_itself_and_where_the_administrator_says_so_there_is_none():
    text = (PARTS / "Entry.qml").read_text()
    assert int(re.search(r"Timer \{ id: hide; interval: (\d+); running: field\.shown; onTriggered: field\.shown = false \}", text)[1]) <= 30000
    assert 'KAuthorized.authorize("lineedit_reveal_password")' in re.search(r"visible: field\.secret && .*", text)[0]


def test_the_field_reads_from_the_right_side():
    """Qt turns margins round for Arabic, and paddings not: what stands in the empty field was then 20 pixels off."""
    text = (PARTS / "Entry.qml").read_text()
    assert "horizontalAlignment: TextInput.AlignLeft" in text and "leftMargin: field.mirroredNow ? field.rightPadding : field.leftPadding" in text


# --- the keyboard's letters at the sign-in

LIST = "! model\n  pc105 Generic\n\n! layout\n  us              English (US)\n  de              German\n  gr              Greek\n  fr              French\n  it              Italian\n\n! variant\n  nodeadkeys      de: German (no dead keys)\n"
ACCOUNTS = """#!/bin/bash
case "$*" in
*FindUserById*) echo '{"data":["/u/me"]}' ;;
*ListCachedUsers*) jq -n --slurpfile u "$USERS" '{data: [[$u[0] | keys_unsorted[] | "/u/" + .]]}' ;;
*get-property*) for one in "$@"; do case $one in /u/*) who=${one#/u/} ;; esac; done
  case "$*" in *UserName*) echo "{\\"data\\":\\"$who\\"}" ;; *Wallet*) printf '{"data":"%s"}' "$(cat "$USERS.wallet" 2>/dev/null)" ;; *) jq --arg who "$who" '{data: ($u[0][$who] // "")}' --slurpfile u "$USERS" -n ;; esac ;;
*Wallet*) printf '%s' "${@: -1}" >"$USERS.wallet"; echo told >>"$USERS.told" ;;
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


def test_the_desktop_tells_whether_there_is_a_wallet_and_only_when_that_is_new(letters):
    """What is typed at the sign-in opens the wallet, also for an account without a password (D-514)."""
    said, told = letters.folder / "users.json.wallet", letters.folder / "users.json.told"
    letters("tell")
    assert said.read_text() == "no"
    letters("tell")
    (letters.folder / ".local/share/kwalletd").mkdir(parents=True)
    (letters.folder / ".local/share/kwalletd/kdewallet.salt").touch()
    letters("tell")
    assert said.read_text() == "no" and told.read_text() == "told\n"
    (letters.folder / ".local/share/kwalletd/kdewallet.kwl").touch()
    letters("tell")
    letters("tell")
    assert said.read_text() == "yes" and told.read_text() == "told\n" * 2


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
    """A base whose three programs only say what they are told to, and that they show KDE's page where ours is away."""
    ours = tmp_path / check.MODULES / "org/tgos/signin"
    ours.mkdir(parents=True)
    for name, (path, *_) in check.PAGES.items():
        path = tmp_path / path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(program.get(name.removeprefix("tgos-").replace("-", "_"), f"#!/bin/sh\n[ -d {ours} ] && echo '{name}: the page stands' >&2 || echo \"{name}: KDE's own page\" >&2\nexec sleep 30\n"))
        path.chmod(0o755)
    monkeypatch.setattr(check.time, "sleep", lambda s, real=check.time.sleep: real(min(s, 0.3)))
    gone = check.pages(tmp_path, wait=3)
    assert ours.is_dir(), "our pages are away for good"
    return gone


def test_a_build_in_which_every_page_stands_goes_on(tmp_path, monkeypatch):
    assert pages(tmp_path, monkeypatch) == []


def test_the_pages_can_be_put_away_when_an_earlier_layer_of_the_image_brought_them(tmp_path, monkeypatch):
    """The lab puts a checkout over a finished build, and there the kernel answers a rename of such a folder with "Invalid cross-device link"."""
    def refuses(old, new, **more):
        raise OSError(errno.EXDEV, "Invalid cross-device link", str(old))
    monkeypatch.setattr(os, "rename", refuses)
    assert pages(tmp_path, monkeypatch) == []


def test_a_build_in_which_kdes_page_does_not_come_when_ours_is_away_stops(tmp_path, monkeypatch):
    gone = pages(tmp_path, monkeypatch, lock="#!/bin/sh\necho 'tgos-lock: the page stands' >&2\nexec sleep 30\n")
    assert len(gone) == 1 and "it never wrote \"tgos-lock: KDE's own page\"" in gone[0]


def test_the_build_asks_for_what_the_pages_take_by_name(tmp_path):
    """A page without it stands and does nothing: the right password opens nothing, or Shut Down does nothing."""
    text = (LOOK / "check.py").read_text()
    names = {"".join(one) for page in (LOCK, SIGN_IN / "SignIn.qml") for one in re.findall(r"required property \w+ (\w+)|\bauthenticator\.(\w+)", page.read_text())}
    assert {"respond", "startAuthenticating", "needsPassword", "realName"} <= names and r"required property \w+ (\w+)|\bauthenticator\.(\w+)" in text
    assert "|No such signal|" in text, "KDE's program connects these by their names, and only writes that one is not there"


@pytest.mark.parametrize("name, program", [
    ("lock", "#!/bin/sh\nexec sleep 30\n"),
    ("sign_in", "#!/bin/sh\necho \"tgos-sign-in: KDE's own page\" >&2\nexec sleep 30\n"),
    ("power", "#!/bin/sh\necho 'tgos-power: the page stands' >&2\nexit 1\n"),
    ("lock", "#!/bin/sh\necho 'tgos-lock: the page stands' >&2\necho 'file:///usr/lib64/qt6/qml/org/tgos/signin/Playing.qml:78:1: Unexpected token' >&2\nexec sleep 30\n"),
    ("power", "#!/bin/sh\necho 'tgos-power: the page stands' >&2\necho 'qt.core.qobject.connect: QObject::connect: No such signal Logout_QMLTYPE_45::stopRequested()' >&2\nexec sleep 30\n"),
], ids=["silent", "KDE's page", "ended", "a part with a mistake", "a wish that nobody hears"])
def test_a_page_that_does_not_stand_stops_the_build(tmp_path, monkeypatch, name, program):
    gone = pages(tmp_path, monkeypatch, **{name: program})
    assert len(gone) == 1 and "tgos-" + name.replace("_", "-") in gone[0]


def test_every_page_says_that_it_stands_and_the_image_build_asks_for_it():
    text = {"tgos-lock": HOLDER, "tgos-sign-in": SHIM, "tgos-power": FRAME}
    assert set(text) == set(check.PAGES) and all(f'"{name}: the page stands"' in file.read_text() for name, file in text.items())
    assert re.search(r'(?m)^\[ -n "\$DESTDIR" \] \|\| python3 -I -B "\$HERE/check\.py" pages /$', (LOOK / "install.sh").read_text())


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
    used = {key for file in PAGES for key in re.findall(r"\bwords\.(\w+)", file.read_text()) if key not in ("js", "own")}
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


# --- the desktop is loaded once in the build -------------------------------------------------------------------------------------------------------------

SHOWS = """#!/usr/bin/python3
import os, sys, time
from pathlib import Path
name, kind = sys.argv[-1], Path(__file__).with_name("kind").read_text().split()
part = Path(os.environ["XDG_DATA_HOME"], "plasma/plasmoids", name, "contents/ui/main.qml")
if part.exists() and "nothing: 1" in part.read_text() and "blind" not in kind:
    print('kf.plasma.quick: error when loading applet "org.tgos.mistake"', file=sys.stderr, flush=True)
if name.endswith("." + kind[-1]):
    if "ends" in kind:
        sys.exit(3)
    if "error" in kind:
        print(f"file:///usr/share/plasma/plasmoids/{name}/contents/ui/main.qml:7: TypeError: x is null", file=sys.stderr, flush=True)
    if "dark" in kind:
        time.sleep(60)
print("qt.scenegraph.softwarecontext.abstractrenderer: drew", file=sys.stderr, flush=True)
time.sleep(60)
"""


@pytest.mark.parametrize("kind, said", [("good none", []), ("error icontasks", ["org.kde.plasma.icontasks", "TypeError: x is null"]), ("ends kickoff", ["org.kde.plasma.kickoff", "ended with 3"]),
                                        ("dark systemtray", ["org.kde.plasma.systemtray", "drew nothing"]), ("blind none", ["with a mistake says so"])])
def test_the_build_stops_when_a_part_of_the_bar_cannot_be_loaded(tmp_path, monkeypatch, kind, said):
    """KI-475: with one name too many the bar showed a sign for an error in the place of all program buttons, and the build passed."""
    monkeypatch.setattr(check.time, "sleep", lambda s, real=check.time.sleep: real(min(s, 0.3)))
    programs = tmp_path / "usr/bin"
    programs.mkdir(parents=True)
    (programs / "kind").write_text(kind)
    (programs / "plasmawindowed").write_text(SHOWS)
    (programs / "dbus-run-session").write_text('#!/bin/sh\n[ -s "${1#--config-file=}" ] && [ "$2" = -- ] || exit 9\nshift 2\nexec "$@"\n')
    for file in programs.iterdir():
        file.chmod(0o755)
    for name in "icontasks", "kickoff", "systemtray":
        (tmp_path / f"usr/share/plasma/plasmoids/org.kde.plasma.{name}").mkdir(parents=True)
    gone = check.desktop(tmp_path, wait=4)
    assert len(gone) == bool(said) and all(word in gone[0] for word in said), gone


def test_the_build_loads_the_desktop_at_its_end():
    text = (LOOK / "install.sh").read_text()
    assert re.search(r'(?m)^\[ -n "\$DESTDIR" \] \|\| python3 -I -B "\$HERE/check\.py" desktop /$', text)
    ours = {p.name for p in (LOOK / "files/usr/share/plasma/plasmoids").iterdir()}
    assert ours - {"org.kde.plasma.clipboard"} <= set(check.PANELS), "a part of ours that the build doesn't load"
