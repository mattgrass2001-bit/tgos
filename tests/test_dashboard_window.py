"""What the buttons of the dashboard's Updates page do (src/tgos/dashboard/app.py, E-310, D-155): which command runs, after which question.

The tests run without GTK (CI has none): app.py is loaded with stand-ins for GTK and libadwaita that only remember what was put together, which
question is open and which handlers belong to the buttons. How the window looks was seen with the real toolkit, not here
(evidence/fixes/updates-page/README.md)."""
from __future__ import annotations

import importlib
import json
import re
import sys
import types
from pathlib import Path

import pytest

from tgos.dashboard import __main__ as dash_main
from tgos.dashboard import updates as upd
from tgos.dashboard.actions import CommandResult

REPO = Path(__file__).resolve().parents[1]
BAD, SUM = "sha256:" + "b" * 64, "a" * 64
BACK = {"possible": True, "leave": "0.1.9", "keep": "0.1.8", "restart": True, "drop": False, "done": False, "failed": False, "digest": BAD,
        "checksum": SUM}
DOC = {"format": upd.STATUS_FORMAT, "source_error": "", "error": "", "running": "TGOS 0.1.9", "follows": "the tested versions of the desktop image",
       "loaded": None, "next": None, "updating": False, "skipped_list": "read", "skipped": [], "daily": "Daily update: on.", "back": BACK}
NEXT = {"version": "TGOS 0.1.8", "same": False, "follows": "x"}
LOADED = {"version": "TGOS 0.1.10", "same": False, "follows": "x"}
BACK_NOW = ["/usr/bin/pkexec", "/usr/libexec/tgos/tgos-failed-updates", "back-now", BAD, SUM]
REBOOT = ["/usr/bin/systemctl", "reboot"]


class Meta(type):
    """Class attributes nobody defined: `new...` builds one, anything else is a constant or a function that does nothing."""
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name.startswith("new"):
            return lambda *a, **k: cls(*a, **k)
        return Constant(f"{cls.__name__}.{name}")


class Constant(str):
    def __call__(self, *a, **k):
        return Thing()

    def __or__(self, other):
        return self


class Thing(metaclass=Meta):
    """Any widget or object: it keeps its children, handlers and calls."""
    def __init__(self, *args, **props):
        self.args, self.props, self.children, self.handlers, self.calls, self.sensitive = args, props, [], {}, [], True

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def call(*args):
            self.calls.append((name, args))
            if name in ("append", "add", "add_row", "set_child", "set_content"):
                self.children = [args[0]] if name.startswith("set_") else [*self.children, args[0]]
            elif name == "connect":
                self.handlers[args[0]] = args[1]
            elif name == "set_sensitive":
                self.sensitive = args[0]
            elif name.startswith("get_"):
                return False
            elif name.startswith("lookup_"):
                return Thing()
            return None
        return call

    def text(self):
        said = [a for n, args in self.calls if n in ("set_title", "set_subtitle", "set_description") for a in args]
        return [t for t in (self.props.get("label"), *said) if t] + [t for c in self.children if isinstance(c, Thing) for t in c.text()]

    def buttons(self):
        mine = [self] if type(self).__name__ == "Button" else []
        return mine + [b for c in self.children if isinstance(c, Thing) for b in c.buttons()]


class Window(Thing):
    open = None                                        # the dialog on the screen

    def get_visible_dialog(self):
        return self.open


class Stack(Thing):
    name = "overview"

    def get_visible_child_name(self):
        return self.name

    def set_visible_child_name(self, name):
        changed, self.name = self.name != name, name
        if changed and "notify::visible-child-name" in self.handlers:
            self.handlers["notify::visible-child-name"]()


class Dialog(Thing):
    """Adw.AlertDialog.new(heading, body)."""
    def present(self, window):
        self.window, window.open = window, self

    def said(self):
        return self.args

    def answers(self):
        return {args[0]: args[1] for n, args in self.calls if n == "add_response"}

    def answer(self, response):
        """A press of the button, or Escape ("close": the dialog's close response)."""
        if response == "close":
            response = next((args[0] for n, args in self.calls if n == "set_close_response"), "close")
        self.window.open = None
        if "response" in self.handlers:
            self.handlers["response"](self, response)


@pytest.fixture(scope="module")
def app():
    made = {"ApplicationWindow": Meta("ApplicationWindow", (Window,), {}), "ViewStack": Meta("ViewStack", (Stack,), {}),
            "AlertDialog": Meta("AlertDialog", (Dialog,), {})}
    names = ("Adw", "Gdk", "Gio", "GLib", "Graphene", "Gtk", "Pango")

    def namespace(name):
        m = types.ModuleType(f"gi.repository.{name}")
        m.__getattr__ = lambda attr: made.setdefault(attr, Meta(attr, (Thing,), {})) if not attr.startswith("__") else None
        return m
    gi, repo = types.ModuleType("gi"), types.ModuleType("gi.repository")
    gi.require_version, gi.repository = (lambda *a: None), repo
    for n in names:
        setattr(repo, n, namespace(n))
    repo.GLib.markup_escape_text = lambda t, *a: t
    repo.GLib.Error = type("Error", (Exception,), {"message": "x"})
    saved = {k: sys.modules.get(k) for k in ("gi", "gi.repository", "tgos.dashboard.app")}
    sys.modules.update({"gi": gi, "gi.repository": repo})
    sys.modules.pop("tgos.dashboard.app", None)
    try:
        module = importlib.import_module("tgos.dashboard.app")
    finally:
        for k, old in saved.items():
            sys.modules.pop(k, None)
            if old is not None:
                sys.modules[k] = old
    package = sys.modules["tgos.dashboard"]
    if saved["tgos.dashboard.app"] is None and hasattr(package, "app"):
        del package.app
    return module


class Screen:
    """The window on a page, and the commands it started: each waits until `finish` says how it ended."""
    def __init__(self, app, monkeypatch, *argv, doc=DOC):
        self.doc, self.running, self.ran, self.timers, self.watches, self.toasts = doc, [], [], [], [], []
        screen = self

        def run_command(_win, cmd, done):
            screen.ran.append(cmd)
            screen.running.append((cmd, done))
        monkeypatch.setattr(app.DashboardWindow, "run_command", run_command)
        monkeypatch.setattr(app.DashboardWindow, "toast", lambda _win, text: screen.toasts.append(text))
        monkeypatch.setattr(app.GLib, "timeout_add_seconds",
                            lambda s, fn: (screen.watches if s == app.WATCH_SECONDS else screen.timers).append((s, fn)) or 1, raising=False)
        self.win = app.DashboardWindow(Thing(), dash_main.parse_args(["--no-auto-refresh", "--no-library", *(argv or ("--page", "updates"))]))

    def finish(self, rc=0, out=None, err="", doc=None):
        cmd, done = self.running.pop(0)
        if out is None and cmd == upd.STATUS_COMMAND:
            out = json.dumps(doc or self.doc)
        done(CommandResult(cmd, rc, out or "", err))
        return cmd

    def text(self):
        return " | ".join(self.win.page_content["updates"].text())

    def button(self, start):
        found = [b for b in self.win.page_content["updates"].buttons() if b.props["label"].startswith(start)]
        return found[0] if found else None

    def click(self, start):
        b = self.button(start)
        assert b is not None and b.sensitive, start
        b.handlers["clicked"](b)

    @property
    def dialog(self):
        return self.win.open


@pytest.fixture
def screen(app, monkeypatch):
    def make(*argv, **doc):
        s = Screen(app, monkeypatch, *argv, doc=DOC | doc)
        if s.running:
            assert s.finish() == upd.STATUS_COMMAND
        return s
    return make


def test_going_back_asks_first_and_then_runs_the_one_command(screen):
    s = screen()
    assert s.ran == [upd.STATUS_COMMAND] and "This PC can go back to TGOS 0.1.8" in s.text() and s.button("Restart now") is None
    s.click("Go back to TGOS 0.1.8")
    assert s.dialog.said() == upd.question(s.win.updates)[:2] and s.dialog.answers() == {"cancel": "Cancel", "yes": "Go back"}
    calls = dict(s.dialog.calls)
    assert calls["set_default_response"] == ("cancel",) and calls["set_close_response"] == ("cancel",)       # Return and Escape do nothing
    for no in ("cancel", "close"):
        s.dialog.answer(no)
        assert s.dialog is None and s.ran == [upd.STATUS_COMMAND] and not s.win.busy
        s.click("Go back to TGOS 0.1.8")
    s.dialog.answer("yes")
    assert s.ran[1:] == [BACK_NOW] and s.win.busy and not s.button("Go back to TGOS 0.1.8").sensitive         # no second press meanwhile


def test_after_going_back_the_page_is_read_again_and_a_restart_offered(screen):
    s = screen()
    s.click("Go back to")
    s.dialog.answer("yes")
    s.finish(0)
    heading, body = s.dialog.said()
    assert heading == "Restart now?" and body.startswith("TGOS 0.1.8 starts from the next restart on. Updates skip 0.1.9. If an update loads a newer "
                                                         "version before you restart, that one starts instead; 0.1.8 normally stays on this PC")
    assert s.dialog.answers() == {"cancel": "Later", "yes": "Restart now"} and s.ran[2:] == [upd.STATUS_COMMAND]
    s.finish(doc=DOC | {"next": NEXT, "back": BACK | {"done": True}})
    assert "Done already: 0.1.8 starts next" in s.text() and s.button("Go back") is None
    s.dialog.answer("cancel")
    assert REBOOT not in s.ran
    s.click("Restart now")
    heading, body = s.dialog.said()
    assert heading == "Restart the PC?" and body == "TGOS 0.1.8 starts then. The PC restarts right away: save your work first."
    s.dialog.answer("close")
    assert REBOOT not in s.ran
    s.click("Restart now")
    s.dialog.answer("yes")
    assert s.ran[-1] == REBOOT
    s.finish(1, err="Operation inhibited")
    assert s.dialog.said()[0] == "Not restarted" and not s.win.busy


def test_the_question_after_going_back_restarts(screen):
    s = screen()
    s.click("Go back to")
    s.dialog.answer("yes")
    s.finish(0)
    s.dialog.answer("yes")
    assert s.ran[-1] == REBOOT and s.ran.count(REBOOT) == 1


@pytest.mark.parametrize("rc, out, heading, says", [
    (126, "", "Nothing was changed", "cancelled"), (127, "", "Nothing was changed", "polkit"),
    (1, "0.1.8 starts next, but the list of skipped versions could not be written.", "Going back did not finish", "0.1.8 starts next, but the list")])
def test_what_went_wrong_is_said_and_no_restart_offered(screen, rc, out, heading, says):
    s = screen()
    s.click("Go back to")
    s.dialog.answer("yes")
    s.finish(rc, out)
    assert s.dialog.said()[0] == heading and says in s.dialog.said()[1] and "yes" not in s.dialog.answers()
    assert s.ran[2:] == [upd.STATUS_COMMAND] and not s.win.busy and not s.toasts                   # the page shows what is true now


def test_keeping_the_older_version_needs_no_restart_and_offers_none(screen):
    s = screen(running="TGOS 0.1.8", next={"version": "TGOS 0.1.9", "same": False}, back=BACK | {"restart": False})
    assert "The next start runs TGOS 0.1.9" in s.text() and s.button("Restart now") is None        # it would start the version just left (UP-1)
    s.click("Keep TGOS 0.1.8")
    assert s.dialog.answers()["yes"] == "Keep it"
    s.dialog.answer("yes")
    s.finish(0)
    assert s.ran[1] == BACK_NOW and s.dialog is None and s.toasts == ["TGOS 0.1.8 stays. Updates skip 0.1.9. No restart is needed."]


def test_a_loaded_update_offers_only_the_restart(screen):
    s = screen(loaded=LOADED, back={"possible": False, "why": "TGOS 0.1.10 is loaded for the next start."})
    assert [b.props["label"] for b in s.win.page_content["updates"].buttons()] == ["Restart now..."]
    assert "TGOS 0.1.10 is loaded. It is used after the next normal restart or shutdown." in s.text() and "No newer version" not in s.text()


def test_one_question_at_a_time(screen):
    """A double click (review UP-10)."""
    s = screen()
    s.click("Go back to")
    first = s.dialog
    s.click("Go back to")
    assert s.dialog is first
    first.answer("cancel")
    assert s.dialog is None


def test_an_answer_that_comes_while_the_window_is_busy_is_not_lost_in_silence(screen):
    """A measurement began behind the question (review UP-8)."""
    s = screen(next=NEXT, back=BACK | {"done": True})
    s.click("Restart now")
    s.win.busy = True
    s.dialog.answer("yes")
    assert s.dialog.said() == ("Not now", upd.BUSY) and s.ran == [upd.STATUS_COMMAND]
    s = screen()
    s.click("Go back to")
    s.win.busy = True
    s.dialog.answer("yes")
    assert s.dialog.said() == ("Not now", upd.BUSY) and s.ran == [upd.STATUS_COMMAND]


def test_the_page_is_read_when_it_comes_into_view_and_on_a_refresh(screen):
    s = screen("--page", "games")
    assert s.ran == []
    s.win.show_page("updates")
    assert s.ran == [upd.STATUS_COMMAND]
    s.finish()
    s.win.show_page("updates")                                   # a click on a notice, with the page on the screen (review UP-6)
    assert s.ran == [upd.STATUS_COMMAND] * 2
    s.finish()
    s.win.show_page("none-such")
    s.win.show_page(None)
    assert len(s.ran) == 2 and s.win.stack.get_visible_child_name() == "updates"
    s.win.on_refresh()
    assert s.ran[2] == upd.STATUS_COMMAND and s.ran[3] != upd.STATUS_COMMAND and len(s.ran) == 4
    s.finish()
    s.finish(1)
    s.win.built_at = 0                                           # an old window that somebody comes back to
    s.win.is_active = lambda: True
    s.win.open = None
    s.win.on_return()
    assert s.ran[4:] == [upd.STATUS_COMMAND]


def test_an_answer_from_before_the_change_is_not_shown(screen):
    """A read was open while the versions changed: its answer is dropped and the page read once more (review UP-9)."""
    s = screen()
    s.win.read_updates()
    s.win.read_updates()                                         # asked again while the first runs
    assert len(s.running) == 1
    s.finish(doc=DOC | {"running": "TGOS 7.7.7"})
    assert "7.7.7" not in s.text() and len(s.running) == 1
    s.finish(doc=DOC | {"running": "TGOS 0.1.8"})
    assert "TGOS 0.1.8" in s.text() and s.running == []


def test_a_running_update_is_looked_at_again_until_it_ends(screen):
    s = screen(updating=True, back={"possible": False, "why": "An update is running right now."})
    (seconds, again), = s.timers
    assert seconds == 15 and "This page looks again by itself." in s.text() and s.button("Restart now") is None
    assert again() is False                                      # not a repeating timer: the next one follows the next answer
    s.finish()
    assert len(s.timers) == 2
    s.timers[1][1]()
    s.finish(doc=DOC | {"loaded": LOADED})
    assert len(s.timers) == 2 and "TGOS 0.1.10 is loaded." in s.text()
    s = screen(updating=True)
    s.win.show_page("games")
    s.timers[0][1]()
    assert s.running == []                                       # not while another page is on the screen


def test_the_same_answer_leaves_the_page_as_it_is(screen):
    s = screen()
    before = s.win.page_content["updates"]
    s.win.read_updates()
    s.finish()
    assert s.win.page_content["updates"] is before


def test_a_status_file_is_not_this_machine(screen, tmp_path):
    s = screen("--page", "updates", "--status-file", str(tmp_path / "status.json"))
    assert s.ran == [] and "Showing a status file, not this machine" in s.text() and s.win.page_content["updates"].buttons() == []


def test_the_release_run_gets_the_number_of_pictures_it_counts():
    """lab/release-all.sh stops at another number: two pictures of each page, in the light and in the dark colours."""
    counted = re.findall(r"\(\( n == (\d+) \)\) \|\| die \"dashboard pictures", (REPO / "lab/release-all.sh").read_text())
    assert counted == [str(4 * len(dash_main.parse_args([]).pages.split(",")))]


@pytest.mark.parametrize("missing", ["the answer", "the layout"])
def test_a_picture_waits_until_its_page_is_ready(app, tmp_path, monkeypatch, missing):
    later, taken, size = [], [], {"w": 1}

    def ready(yes):
        win.updates_reading = missing == "the answer" and not yes
        size["w"] = 0 if missing == "the layout" and not yes else 1
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, f, *a: later.append(f), raising=False)
    monkeypatch.setattr(app.GLib, "idle_add", lambda f, *a: f(*a), raising=False)
    win = types.SimpleNamespace(updates_reading=True, get_width=lambda: 1, get_height=lambda: 1, get_renderer=lambda: None, stack=Stack(),
                                page_content={"updates": types.SimpleNamespace(get_width=lambda: size["w"], get_height=lambda: 1)},
                                capture=lambda w, path: taken.append(path.name) or True)
    dash = types.SimpleNamespace(args=types.SimpleNamespace(screenshot=str(tmp_path), pages="updates"), win=win, quit=lambda: taken.append("quit"))
    monkeypatch.setattr(app, "json", types.SimpleNamespace(dumps=lambda *a, **k: "{}"))
    ready(False)
    app.DashboardApp.take_screenshots(dash)
    shoot = later.pop()
    assert shoot() is True and shoot() is True and not taken                      # GLib calls it again
    ready(True)
    assert shoot() is False and taken == ["updates-window.png", "updates-full.png", "quit"]
    taken.clear()
    ready(False)                                                                  # it never comes: a picture all the same
    app.DashboardApp.take_screenshots(dash)
    shoot = later.pop()
    assert [shoot() for _ in range(61)] == [True] * 60 + [False] and taken[-1] == "quit"


def test_only_the_page_on_the_screen_is_laid_out(screen):
    """Otherwise the Games page is laid out at each refresh and button press: 4.9 s in a container, 0.2 s without it (E-312)."""
    calls = screen().win.stack.calls
    assert ("set_hhomogeneous", (False,)) in calls and ("set_vhomogeneous", (False,)) in calls


def test_no_measurement_starts_behind_an_open_question(app, screen, monkeypatch):
    s = screen()
    a = app.DashboardApp(s.win.args)
    a.win, timers = s.win, []
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, fn, *args: timers.append(fn), raising=False)
    monkeypatch.setattr(app.DashboardWindow, "auto_refresh_wanted", lambda self: True)
    s.win.is_active = lambda: False
    s.click("Go back to")
    a.on_activate(a)
    assert timers == []
    s.dialog.answer("cancel")
    a.on_activate(a)
    assert timers == [a.auto_refresh]


def test_an_open_window_does_not_go_on_showing_what_is_no_longer_true(app, screen, monkeypatch):
    """KI-205: a window that stays in view was built once and never looked at root's files or the clock again."""
    s = screen()
    (seconds, watch), = s.watches
    assert seconds == 10
    built, later, at = [], [], {"updates": 120.0}

    class Place:
        get_value = lambda self: at["updates"]
        set_value = lambda self, v: at.update(updates=v)
    page = types.SimpleNamespace(get_vadjustment=Place)
    monkeypatch.setattr(s.win, "pages", {"updates": page})
    monkeypatch.setattr(s.win, "reload", lambda: built.append(1) or at.update(updates=0.0), raising=False)
    monkeypatch.setattr(s.win, "get_mapped", lambda: True, raising=False)
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *args: later.append((fn, args)), raising=False)
    assert watch() is True and not built                                          # nothing changed: only the ages in the text move on
    monkeypatch.setattr(app, "root_files", lambda: "another snapshot")
    s.win.get_mapped = lambda: False
    assert watch() is True and not built                                          # minimised: `on_return` does it
    s.win.get_mapped = lambda: True
    s.click("Go back to")
    assert watch() is True and not built                                          # not behind an open question
    s.dialog.answer("cancel")
    assert watch() is True and built == [1]
    (fn, args), = later
    assert fn(*args) is False and at["updates"] == 120.0                          # at the place where the reader was


def test_a_second_start_hands_its_page_to_the_open_window(app, screen, monkeypatch):
    s = screen("--page", "games")
    a = app.DashboardApp(s.win.args)
    a.win = s.win
    (action,), = [args for name, args in a.calls if name == "add_action"]
    action.handlers["activate"](action, types.SimpleNamespace(get_string=lambda: "updates"))
    assert s.ran == [upd.STATUS_COMMAND]
    sent = []
    monkeypatch.setattr(app.DashboardApp, "register", lambda self, _c: True, raising=False)
    monkeypatch.setattr(app.DashboardApp, "get_is_remote", lambda self: True, raising=False)
    monkeypatch.setattr(app.DashboardApp, "activate_action", lambda self, name, v: sent.append((name, *v.args)), raising=False)
    monkeypatch.setattr(app.DashboardApp, "run", lambda self, argv: 0, raising=False)
    assert app.run(dash_main.parse_args(["--page", "updates"])) == 0 and sent == [("page", "s", "updates")]
    assert app.run(dash_main.parse_args([])) == 0 and len(sent) == 1


# --- the page Problems (tgos.problems; E-530, D-255) -------------------------------------------------------------------------------------
@pytest.fixture
def home(tmp_path, monkeypatch, app):
    from tgos import problems
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: fn(*a), raising=False)
    for name in ("XDG_STATE_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(problems.read_all, "__defaults__", ({}, tmp_path / "root", __import__("os").geteuid()))
    return tmp_path


def problems_text(s):
    return " | ".join(s.win.page_content["problems"].text())


def test_the_page_problems_shows_the_reports_newest_first(screen, home):
    from tgos import problems
    s = screen("--page", "problems")
    assert "TGOS has saved no report" in problems_text(s)
    mine = problems.user_dir(home, {})
    for n, title in enumerate(("Apex Legends closed after 9 seconds", "Call of Duty closed after 14 seconds")):
        problems.save(problems.Problem("game_quit", problems.make_id("game/x", 1797397424 + n), problems.utc(1797397424 + n), title, "Most likely <b>reason</b>.",
                                       [problems.Section("Security checks of this PC", ["Passed: Secure Boot is on (SB-1)"])]), mine)
    s.win.show_page("problems")                                    # a click on the notice, with the page on the screen already
    text = problems_text(s)
    assert text.index("Call of Duty closed") < text.index("Earlier") < text.index("Apex Legends closed")
    assert "Passed: Secure Boot is on (SB-1)" in text and "Most likely <b>reason</b>." in text and str(home) not in text
    s.win.show_page("overview")
    (mine / next(p.name for p in mine.iterdir() if p.suffix == ".json")).write_text("{")
    s.win.show_page("problems")
    assert "Could not be read" in problems_text(s)


def test_the_page_is_not_redrawn_inside_the_stacks_own_signal(screen, home, app, monkeypatch):
    """Seen with real GTK 4.14: the bar went on marking the page before (E-530)."""
    later, drawn = [], []
    s = screen("--page", "updates")
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: later.append(fn), raising=False)
    monkeypatch.setattr(s.win, "render_page", drawn.append)
    s.win.show_page("problems")
    assert drawn == [] and [fn() for fn in later] == [False] and drawn == ["problems"]


def test_the_notices_about_games_can_be_switched_off_on_the_page(screen, home):
    from tgos import whygame
    s = screen("--page", "problems")
    for on in (False, True):
        (b,) = s.win.page_content["problems"].buttons()
        assert b.props["label"] == ("Turn these notices on" if on else "Turn these notices off")
        b.handlers["clicked"](b)
        assert whygame.notices_on(home, {}) is on


def test_a_page_problems_that_fails_leaves_the_other_pages_open(screen, home, monkeypatch, capsys):
    """Every program of the player can write into that folder: what it leaves there never keeps the security pages from opening."""
    from tgos import problems
    s = screen("--page", "problems")

    def broken(*a, **k):
        raise RuntimeError("surprise")
    monkeypatch.setattr(problems, "read_all", broken)
    s.win.show_page("problems")
    assert "The saved reports could not be shown. The other pages are not affected." in problems_text(s) and "surprise" in capsys.readouterr().err
    monkeypatch.setattr(s.win, "build_overview", broken)
    with pytest.raises(RuntimeError):                              # any other page says so aloud: a security page that is missing must not look calm
        s.win.render_page("overview")


def test_the_page_problems_reads_nothing_beside_test_data(screen, home, tmp_path):
    s = screen("--page", "problems", "--status-file", str(tmp_path / "status.json"))
    assert "Showing a status file, not this machine" in problems_text(s) and s.win.page_content["problems"].buttons() == []
