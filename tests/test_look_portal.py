"""Setup Portal (packaging/look/files/usr/libexec/tgos/setup-portal): what it makes of Bazzite's list of scripts, what the terminal tells it, and what the build asks for.

The list itself is the base's and not in the repository. The entries here have its shapes. The window needs GTK and a screen, so no test opens it (packaging/look/README.md says how it is tried).
"""
import ast
import itertools
import os
import re
import signal
import subprocess
import sys
import threading
import time

import pytest
import yaml

from test_look import LOOK, base, check, installed, program  # noqa: F401  (base and installed are fixtures)
from test_own_name import own

FILE = LOOK / "files/usr/libexec/tgos/setup-portal"
portal = program(FILE)
TAIL = '; status=$?; echo; echo "Press Enter to close..."; read -r _; exit $status'
TIP = 'yad --info --title="Tip" --image=dialog-information --text "It stands in the menu.\n\nReally." --button="Got it"!gtk-ok! && '
ASK = 'yad --question --title="HDR" --image=dialog-warning --text="Enable it?" --button="Cancel:1" --button="Enable:0" && '


def options(*ids, script="ujust it {}"):
    return [{"id": i, "label": f"{i.capitalize()} it", "script": script.format(i)} for i in ids]


def entry(title="Enable the lamp", known=frozenset(), **raw):
    return portal.thing({"id": "x", "title": title, "description": "It shines. It needs a restart.", **raw}, known)


# ---- what an entry becomes
@pytest.mark.parametrize("raw,kind,name", [
    ({"options": options("enable", "disable"), "status_script": "ujust it status"}, "switch", "The lamp"),
    ({"options": options("enable", "disable")}, "page", "The lamp"),                                    # nobody could say how the switch stands
    ({"options": options("enable", "disable", "status"), "status_script": "ujust it status"}, "page", "The lamp"),
    ({"options": options("performance", "quiet"), "status_script": "ujust it status"}, "page", "The lamp"),
    ({"options": options("install", "uninstall"), "status_script": "ujust it status", "title": "Decky Loader"}, "install", "Decky Loader"),
    ({"options": options("enable"), "status_script": "ujust it status"}, "run", "Enable the lamp"),
    ({"script": "ujust it"}, "run", "Enable the lamp"),
])
def test_an_entry_gets_the_control_that_fits(raw, kind, name):
    made = entry(**raw)
    assert (made.kind, made.name) == (kind, name)
    assert (made.line, made.rest) == ("It shines", "It needs a restart.")


def test_a_switch_whose_name_says_disable_is_on_when_the_thing_is_off():
    raw = {"options": options("enable", "disable"), "status_script": "s"}
    usual, turned = entry(**raw), entry("Disable watchdog recovery", **raw)
    assert (usual.on.id, usual.off.id) == ("enable", "disable")
    assert (turned.on.id, turned.off.id, turned.name) == ("disable", "enable", "Disable watchdog recovery")
    turned.token = "disabled"
    assert portal.current(turned) is turned.on


@pytest.mark.parametrize("token,ids,current", [
    ("enabled", ("enable", "disable"), "enable"), ("inactive", ("enable", "disable"), "disable"), ("not-installed", ("install", "uninstall"), "uninstall"),
    ("uninstall", ("install", "Uninstall Resilio Sync"), "Uninstall Resilio Sync"), ("quiet", ("performance", "quiet"), "quiet"), ("unsupported", ("enable", "disable"), None), ("", ("enable", "disable"), None),
    (None, ("enable", "disable"), None),
])
def test_the_answer_of_a_status_script_names_a_choice(token, ids, current):
    made = entry(options=options(*ids), status_script="s")
    made.token = token
    assert (portal.current(made).id if current else portal.current(made)) == current


@pytest.mark.parametrize("code,output,said", [
    (0, b"\n Enabled \nmore\n", "enabled"), (1, b"enabled\n", ""), (-9, b"", ""), (0, b"", ""), (0, b"error: Justfile does not contain recipe `it`\n", ""), (0, b"x" * 41, ""), (0, b"\xff\xfe\n", ""),
])
def test_only_a_short_answer_without_an_error_counts(code, output, said):
    assert portal.answer(code, output) == said


# ---- what a script is
@pytest.mark.parametrize("script,how,command", [
    ("xdg-open https://docs.bazzite.gg/", "link", "https://docs.bazzite.gg/"),
    ("xdg-open https://x.org/$(id)", "terminal", None), ("xdg-open https://x.org; reboot", "terminal", None), ("xdg-open file:///etc/passwd", "terminal", None),
    ("nohup setsid gtk4-launch io.github.kolunmi.Bazaar >&/dev/null", "open", None), ("nohup setsid a >&/dev/null; ujust b", "terminal", None),
    ("ujust get-protonplus >&/dev/null", "quiet", None), ("systemctl reboot --firmware-setup", "restart", None),
    ("ujust it" + TAIL, "terminal", "ujust it"),
])
def test_how_a_script_runs(script, how, command):
    assert portal.steps(script)[:2] == (how, command or script)
    assert portal.steps(script)[2] == ("always" if script.endswith(TAIL) else "error"), "the list decides whether the terminal stays open"


def test_a_box_of_yads_becomes_a_question_of_the_window():
    assert portal.steps(TIP + "ujust it" + TAIL) == ("terminal", "ujust it", "always", ("It stands in the menu.\n\nReally.", "", "Cancel"))
    assert portal.steps(ASK + "ujust it") == ("terminal", "ujust it", "error", ("Enable it?", "Enable", "Cancel"))
    real = ASK.replace("Enable it?", "Enable it?\n\nIt has a model to us on")                         # YAML has made line breaks of \n
    assert portal.steps(real + "ujust it")[3][0] == "Enable it?\n\nIt has a model to use on"


@pytest.mark.parametrize("old,new", [("--info", "--entry"), (" && ", " || "), (" && ", "; "), ("It stands", "$(id)"), ("It stands", "`id`"), ('"Got it"!gtk-ok!', '"Got it:3" --button="No:4"'), ("--title", "--timeout=3 --title")])
def test_a_box_in_another_shape_stays_in_the_script(old, new):
    script = TIP.replace(old, new) + "ujust it"
    assert portal.steps(script)[1] == script and not portal.steps(script)[3]
    assert portal.unknown({"screens": [{"title": "Troubleshoot", "actions": [{"id": "a", "title": "A", "script": script}]}]}) == ["an entry with a box of yad's in another shape: a"]


def test_the_second_try_of_a_script_that_says_nothing_shows_what_it_says():
    assert portal.aloud("ujust get-protonplus >&/dev/null") == "ujust get-protonplus"
    assert portal.aloud("nohup setsid gtk4-launch a.b > /dev/null 2>&1") == "gtk4-launch a.b"
    assert portal.aloud("ujust it > file") == "ujust it > file"


def test_what_a_button_says():
    made = entry(options=options("install", "uninstall"), status_script="s")
    assert [portal.verb(made, c) for c in made.choices] == ["Install", "Remove"]
    for script, word in {"ujust it": "Run", "brew install --cask x": "Install", "ujust get-media-app netflix": "Add", "xdg-open https://x.org": "Open", "systemctl reboot": "Restart"}.items():
        made = entry(script=script)
        assert portal.verb(made, made.choices[0]) == word


def test_what_can_lose_something_asks_first():
    app = entry("Decky", options=options("install", "uninstall"), status_script="s")
    assert portal.question(app, app.on) is None and portal.question(app, app.off)[0] == "Remove Decky?"
    lamp = entry(options=options("enable", "disable"), status_script="s")
    assert portal.question(lamp, lamp.on)[1] == "It needs a restart." and portal.question(lamp, lamp.off) is None, "what else there is to know is said before it is on"
    snapshots = entry(options=options("enable", "disable", "wipe"), status_script="s")
    assert portal.question(snapshots, snapshots.choices[2])[0] == "Wipe it?" and portal.question(snapshots, snapshots.choices[0]) is None
    steam = entry("Reset Steam", script="ujust fix-reset-steam")
    assert portal.question(steam, steam.choices[0])[:2] == ("Reset Steam?", "It shines. It needs a restart."), "what it takes away stands in the list"
    droid = entry("Waydroid", options=options("init") + [{"id": "reset", "label": "Reset", "script": "ujust it"}])
    assert portal.question(droid, droid.choices[1])[0] == "Reset Waydroid?"
    restart = entry(script="systemctl reboot --firmware-setup")
    assert portal.question(restart, restart.choices[0])[2] == "Restart"
    assert portal.question(tip := entry(script=TIP + "ujust it"), tip.choices[0])[2:] == ("Run", "Cancel")


# ---- the whole list
def the_list(title="Manage Bazzite"):
    return {"title": "Setup Portal", "screens": [
        {"title": "Welcome!", "description": "Hello", "hidden": True, "actions": [{"id": "docs", "title": "Docs", "script": "xdg-open https://docs.bazzite.gg/"}, {"id": "ours", "title": "Ours", "script": f"xdg-open {own.HELP}"},
                                                                                   {"id": "shop", "title": "Shop", "script": "nohup setsid shop >&/dev/null"}]},
        {"title": "Install Applications", "actions": [{"id": "decky", "title": "Decky", "description": "Plugins", "default": False, "options": options("install", "uninstall"), "status_script": "ujust decky status"}]},
        {"title": title, "actions": [{"id": "deck-only", "title": "Another edition's", "script": "ujust deck-only"}, {"id": "here", "title": "Here", "script": "ujust it here"}]}]}


def test_the_pages_have_short_names_and_the_greeting_becomes_help():
    assert portal.unknown(the_list()) == []
    pages = portal.sections(the_list(), {"it", "decky"})
    assert [(p.name, [t.id for t in p.things()]) for p in pages] == [("Apps", ["decky"]), ("System", ["here"]), ("Help", ["ours", "docs"])]
    assert [heading for heading, _ in pages[-1].groups] == ["TGOS", "Bazzite, which TGOS is built on"], "it says whose help it is"
    assert portal.matches(pages[0].things()[0], pages[0], "apps PLUG") and not portal.matches(pages[0].things()[0], pages[0], "plug x")


def test_the_words_that_the_build_gives_the_list_are_known_here():
    """image/build/own-name.py runs after check.py has asked, so only this test sees that both still fit."""
    said = {old: new for name, old, new, *_ in own.EDITS if name == own.PORTAL}
    renamed = [said[old] for title in portal.SECTIONS if (old := f'title: "{title}"\n') in said]
    assert len(renamed) == 1 and yaml.safe_load(renamed[0])["title"] in portal.SECTIONS
    assert [p.name for p in portal.sections(the_list("Manage your system"))][1] == "System"
    assert portal.OURS == own.PROJECT and portal.NAME == own.APP and own.MENU.endswith(f"/{portal.APP}.desktop") and own.LOOKS_PORTAL.endswith("/setup-portal")


WRONG = None, 5, 1.5, True, "text", "", [], [None], [[]], {}, {"a": 1}, {5: 5}, [{"id": 5, "title": ["x"]}], "ujust"


def test_no_shape_of_the_list_stops_the_program():
    """An update of the base can bring any."""
    places = [("screens",), ("screens", 1), ("screens", 1, "title"), ("screens", 1, "hidden"), ("screens", 1, "actions"), ("screens", 1, "actions", 0), *(("screens", 1, "actions", 0, key) for key in sorted(portal.KEYS["an entry"])),
              ("screens", 1, "actions", 0, "options", 1), *(("screens", 1, "actions", 0, "options", 1, key) for key in ("id", "label", "script")), ("screens", 0, "actions", 0, "script")]
    for wrong in WRONG:
        assert portal.sections(wrong) == [] or isinstance(wrong, dict)
        portal.unknown(wrong)
    for place, wrong in itertools.product(places, WRONG):
        data = the_list()
        inner = data
        for key in place[:-1]:
            inner = inner[key]
        inner[place[-1]] = wrong
        portal.unknown(data)
        for page in portal.sections(data):
            assert page.name and page.sign and page.things(), (place, wrong)
            for t in page.things():
                assert t.name and all(isinstance(x, str) for x in (t.name, t.line, t.rest, t.id)), (place, wrong)
                for choice, token in itertools.product(t.choices, (None, "", "install", "enabled")):
                    t.token = token
                    portal.current(t), portal.verb(t, choice), portal.question(t, choice)
                    assert choice.label and choice.script, (place, wrong)


def test_what_is_new_in_the_list_is_named():
    data = the_list()
    data["screens"][1]["actions"][0].update(icon="x", options=[{"id": "a", "label": "A", "script": "a", "color": 1}])
    data["screens"].append({"title": "Fun", "actions": [{"id": "empty", "title": "Empty"}, 5]})
    assert portal.unknown(data) == ["an entry with 'icon': decky", "a choice with 'color': decky", "a page with a new name: 'Fun'", "an entry with nothing to press: empty",
                                    "an entry that is no list of names and values: '5'"]
    assert portal.unknown({"title": "x"}) == ["no pages"]


def test_an_entry_for_another_edition_is_left_out(tmp_path):
    (tmp_path / "just").mkdir()
    (tmp_path / "justfile").write_text("set x := 'y'\nimport 'just/a.just'\n")
    (tmp_path / "just/a.just").write_text("# text: no\nname := 'z'\nalias short := long-one\n[private]\n_hidden:\n@long-one ACTION=\"\":\n    #!/usr/bin/bash\n    inside: no\nwith-need: long-one\n")
    known = portal.recipes(tmp_path)
    assert known == {"short", "_hidden", "long-one", "with-need"}
    assert entry(script="ujust short", known=known) and not entry(script="ujust other", known=known) and entry(script="ujust other"), "without any recipe to read nothing is left out"
    some = entry(options=options("enable") + options("disable", script="ujust other"), status_script="ujust other status", known=known | {"it"})
    assert [c.id for c in some.choices] == ["enable"] and some.status == ""


# ---- the program as a file
def test_it_stands_where_bazzites_own_program_was():
    link = LOOK / "files/usr/bin/yafti_gtk.py"
    assert link.is_symlink() and link.resolve() == FILE and os.access(FILE, os.X_OK)
    assert FILE.read_text().startswith("#!/usr/bin/python3 -I\n")
    assert portal.APP in (LOOK / "draw/icons.py").read_text(), "the menu's picture"


def test_no_text_reaches_a_shell_by_accident_and_the_look_is_that_of_the_theme():
    text = FILE.read_text()
    calls = [n for n in ast.walk(ast.parse(text)) if isinstance(n, ast.Call) and ast.unparse(n.func) in ("subprocess.Popen", "subprocess.run")]
    assert len(calls) == 3 and all(isinstance(c.args[0], ast.List) and not any(k.arg == "shell" for k in c.keywords) for c in calls)
    assert "os.system" not in text
    assert not re.search(r"#[0-9a-fA-F]{3,8}\b|rgba?\(", portal.CSS), "no color of its own"
    assert set(re.findall(r"border-radius: (\w+)", portal.CSS)) <= {"8px", "10px", "12px"}


def test_what_a_person_reads_is_calm():
    """The window's own words. What the list says is Bazzite's, and own-name.py puts TGOS's name into it."""
    window = [n for c in ast.parse(FILE.read_text()).body if isinstance(c, ast.ClassDef) for n in ast.walk(c)]
    docs = {n.body[0].value for n in window if isinstance(n, (ast.ClassDef, ast.FunctionDef)) and ast.get_docstring(n)}
    shown = [n.value for n in window if isinstance(n, ast.Constant) and isinstance(n.value, str) and n not in docs]
    assert "No terminal opened" in shown and "Stopped before it was done" in shown
    assert not [s for s in shown if re.search(r"!|\b(?:cannot|do not|does not|did not|please|sorry|Bazzite)\b", s, re.I)]


# ---- the terminal
class Terminal:
    """Runs RUNNER as the terminal does, and reads the pipe as the window does."""

    def __init__(self, folder, command, ends="error"):
        self.pipe = folder / "pipe"
        self.started = False
        os.mkfifo(self.pipe)
        self.fd = os.open(self.pipe, os.O_RDONLY | os.O_NONBLOCK)
        self.process = subprocess.Popen(["bash", "--noprofile", "--norc", "-c", portal.RUNNER, "name", command, ends, self.pipe, "The <lamp> $(id)"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        stderr=subprocess.STDOUT, text=True, start_new_session=True, env={**os.environ, "HOME": str(folder)})

    def said(self, lines, seconds=10):
        """What came through the pipe, when it has LINES lines or is closed."""
        got, closed, end = b"", False, time.monotonic() + seconds
        while time.monotonic() < end and got.count(b"\n") < lines and not closed:
            try:
                got += (some := os.read(self.fd, 200))
                self.started = self.started or bool(some)
                closed = self.started and not some
            except BlockingIOError:
                pass
            time.sleep(0.01)
        return got.decode()

    def close(self):
        os.close(self.fd)
        if self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGKILL)
        self.process.communicate()


@pytest.fixture
def terminal(tmp_path):
    opened = []

    def run(command, ends="error"):
        (folder := tmp_path / str(len(opened))).mkdir()
        opened.append(Terminal(folder, command, ends))
        return opened[-1]
    yield run
    for one in opened:
        one.close()


@pytest.mark.parametrize("command,ends,code,waits,last", [
    ("echo 'a  b'", "error", 0, False, "a  b"), ("true", "always", 0, True, "Done. Press Enter to close this window."), ("exit 7", "error", 7, True, "It didn't work (error 7). Press Enter to close this window."),
    ("exit 1", "never", 1, False, ""), ("exit 130", "error", 130, False, ""), ("echo 5 >&9", "never", 1, False, None),
])
def test_the_window_learns_how_a_script_ended_and_the_terminal_waits_only_when_there_is_something_to_read(terminal, command, ends, code, waits, last):
    one = terminal(command, ends)
    assert one.said(2) == f"started\n{code}\n", "and the script itself cannot say something to the window"
    try:
        one.process.wait(0.3 if waits else 10)
    except subprocess.TimeoutExpired:
        assert waits
    assert (one.process.poll() is None) is waits
    out, _ = one.process.communicate("\n", 10)
    assert out.startswith("The <lamp> $(id)\n\n"), "whose terminal this is, and nothing in the name runs"
    if last is not None:
        assert out.rstrip().rpartition("\n")[2] == (last or "The <lamp> $(id)")


def test_a_closed_terminal_and_ctrl_c_are_seen(terminal):
    closed = terminal("sleep 100")
    assert closed.said(1) == "started\n"
    threading.Timer(0.3, os.killpg, (closed.process.pid, signal.SIGKILL)).start()
    assert closed.said(1) == "" and closed.process.wait(10) < 0, "the pipe ends without a number"
    stopped = terminal("sleep 100")
    assert stopped.said(1) == "started\n"
    time.sleep(0.3)
    os.killpg(stopped.process.pid, signal.SIGINT)
    assert stopped.said(1) == "130\n" and stopped.process.wait(10) == 0, "Ctrl+C reaches both, and the terminal closes"


# ---- what the build asks for
def needed(root):
    """Puts what Setup Portal needs below ROOT."""
    text = FILE.read_text()
    for name, data in {
        check.PORTAL: text, "usr/bin/yafti_gtk.py": "", "usr/bin/startplasma-wayland": "", f"usr/share/applications/{check.PORTAL_ENTRY}": "[Desktop Entry]\nName=x\nExec=yafti_gtk.py /usr/share/yafti/yafti.yml\nIcon=x\n",
        "usr/bin/xdg-terminal-exec": "", "usr/lib64/python3.15/site-packages/gi/__init__.py": "", "usr/lib64/python3.15/site-packages/yaml/__init__.py": "",
        "usr/share/ublue-os/just/a.just": "it:\ndecky:\n", portal.LIST[1:]: yaml.safe_dump(the_list()),
        **{f"usr/lib64/girepository-1.0/{file}.typelib": "\0".join(["", *re.findall(rf"\b{name}\.(\w+)", text), ""]) for name, file in (("Gtk", "Gtk-4.0"), ("Adw", "Adw-1"), ("GLibUnix", "GLibUnix-2.0"))},
        **{f"usr/share/icons/breeze/actions/22/{name}.svg": "" for name in re.findall(r'"([a-z-]+-symbolic)"', text)},
    }.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).exists() or (root / name).write_text(data)
    return root


@pytest.fixture
def system(tmp_path):
    return needed(tmp_path)


def test_the_installed_look_asks_for_it(base):
    """base: the look as install.sh puts it into a system, with what the rest of it needs."""
    needed(base)
    ask = [sys.executable, "-I", "-B", LOOK / "check.py", "after", base]
    lacks = lambda: subprocess.run(ask, capture_output=True, text=True).stderr.splitlines()[1:]
    assert (base / "usr/bin/yafti_gtk.py").resolve() == base / check.PORTAL
    assert (plymouth := lacks()) == ["  Plymouth, the program that draws the picture of the start"], "this system has none (tests/test_look_boot.py has one)"
    (base / "usr/bin/xdg-terminal-exec").unlink()
    done = subprocess.run(ask, capture_output=True, text=True)
    assert done.returncode == 1 and lacks() == plymouth + ["  usr/bin/xdg-terminal-exec, which Setup Portal uses"]


def test_the_build_goes_on_with_a_base_that_has_everything_and_says_what_is_left_out(system, capsys):
    assert check.portal_before(system) == check.portal_after(system) == []
    out, err = capsys.readouterr()
    assert out == "portal-check: 4 entries. Left out, because this edition has no recipe for them: deck-only\n" and not err


@pytest.mark.parametrize("gone", ["usr/bin/xdg-terminal-exec", "usr/lib64/python3.15/site-packages/yaml/__init__.py", "usr/lib64/girepository-1.0/GLibUnix-2.0.typelib", "usr/share/icons/breeze/actions/22/configure-symbolic.svg",
                                  "usr/share/yafti/yafti.yml"])
def test_the_build_stops_without_a_part_of_it(system, gone):
    (system / gone).unlink()
    assert len(check.portal_after(system)) == 1


def test_the_build_stops_when_gtk_or_the_list_has_changed(system):
    library = system / "usr/lib64/girepository-1.0/Adw-1.typelib"
    library.write_bytes(library.read_bytes().replace(b"\0Sidebar\0", b"\0Sidebars\0").replace(b"\0Spinner\0", b"\0OldSpinner\0"))
    assert check.portal_after(system) == ["Adw.Sidebar, which Setup Portal uses", "Adw.Spinner, which Setup Portal uses"]
    (system / portal.LIST[1:]).write_text('title: "x\n')
    assert "in a form that can be read" in check.portal_after(system)[-1]
    (system / portal.LIST[1:]).write_text("title: x\n")
    assert check.portal_after(system)[-1] == f"entries in {portal.LIST}"
    entry_ = system / f"usr/share/applications/{check.PORTAL_ENTRY}"
    entry_.write_text(entry_.read_text().replace("yafti.yml", "portal.yml"))
    done = subprocess.run([sys.executable, "-I", "-B", LOOK / "check.py", "before", system], capture_output=True, text=True)
    assert done.returncode == 1 and check.PORTAL_ENTRY in done.stderr


def test_the_build_names_what_the_program_does_not_know_and_goes_on(system, capsys):
    data = the_list()
    data["screens"][1]["actions"][0]["icon"] = "x"
    (system / portal.LIST[1:]).write_text(yaml.safe_dump(data))
    assert check.portal_after(system) == []
    assert capsys.readouterr().err == "portal-check: NOTE: Setup Portal does not know an entry with 'icon': decky\n"


def test_the_installer_behind_a_program_is_not_named():
    assert portal.told("AI-powered IDE from Google — installed using Brew.") == "AI-powered IDE from Google"
    assert portal.told("A tool (installed via Distrobox)") == "A tool"
    for kept in "Decky Plugin — Bazzite Buddy", "Installed using Brew", "Apps installed using Flatpak are kept":
        assert portal.told(kept) == kept
