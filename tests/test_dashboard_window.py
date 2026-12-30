"""What the buttons of the dashboard's Updates page do (src/tgos/dashboard/app.py, E-310, D-155): which command runs, after which question.

The tests run without GTK (CI has none): app.py is loaded with stand-ins for GTK and libadwaita that only remember what was put together, which
question is open and which handlers belong to the buttons. How the window looks was seen with the real toolkit, not here
(evidence/fixes/updates-page/README.md)."""
from __future__ import annotations

import html
import importlib
import json
import re
import sys
import threading
import time
import types
from pathlib import Path
from xml.etree import ElementTree

import pytest

from tgos.dashboard import __main__ as dash_main
from tgos.dashboard import updates as upd
from tgos.dashboard.actions import CommandResult

REPO = Path(__file__).resolve().parents[1]
BAD, SUM = "sha256:" + "b" * 64, "a" * 64 + ".0"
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
            if name in ("append", "add", "add_row", "add_prefix", "add_suffix", "set_child", "set_content"):
                self.children = [args[0]] if name.startswith("set_") else [*self.children, args[0]]
            elif name == "connect":
                self.handlers[args[0]] = args[1]
            elif name == "set_sensitive":
                self.sensitive = args[0]
            elif name in ("set_label", "set_text"):
                self.props["label"] = args[0]
            elif name == "set_can_target":
                self.props["can_target"] = args[0]
            elif name == "get_can_target":
                return self.props.get("can_target", True)
            elif name.startswith("get_"):
                return False
            elif name.startswith("lookup_"):
                return Thing()
            elif name == "measure":
                return (0, 0, -1, -1)
            return None
        return call

    def reads_markup(self, call):
        """Does GTK read the text of this call as markup? Then a person sees neither its tags nor its &amp; signs; without markup both stand on the page."""
        said = [a[0] for n, a in self.calls if n == "set_use_markup"] or [type(self).__name__ in ("ActionRow", "ExpanderRow", "SwitchRow", "ComboRow")]           # they do unless told otherwise
        return call == "set_markup" or type(self).__name__ == "PreferencesGroup" or said[-1]

    def text(self):
        """What a person reads on the widget and in it, from top to bottom."""
        def read(call, t):
            if self.reads_markup(call):
                ElementTree.fromstring(f"<x>{t}</x>")                              # a text that was not escaped is not shown at all
                return html.unescape(re.sub(r"</?(?:tt|a)\b[^>]*>", "", t))
            return t
        said = [read(n, args[0]) for n, args in self.calls if n in ("set_title", "set_subtitle", "set_description", "set_markup") and args[0]]
        return [t for t in (self.props.get("label"), *said) if t] + [t for c in self.children if isinstance(c, Thing) for t in c.text()]

    def buttons(self):
        mine = [self] if type(self).__name__ == "Button" else []
        return mine + [b for c in self.children if isinstance(c, Thing) for b in c.buttons()]


class Window(Thing):
    open = None                                        # the dialog on the screen
    pictures = None                                    # a list: what the next picture calls (a test that looks at the moments); None: the next picture comes at once

    def get_visible_dialog(self):
        return self.open

    def get_focus(self):
        return None

    def get_settings(self):
        return Thing()

    def add_tick_callback(self, fn):
        if self.pictures is None:
            fn(self, None)
        else:
            self.pictures.append(fn)

    def draws(self):
        """The next picture. GTK calls it again for each one after it as long as it answers with a yes."""
        now, self.pictures[:] = self.pictures[:], []
        self.pictures.extend(fn for fn in now if fn(self, None))

    def hears(self, event):
        """An event on its way to a button, as GTK hands it to the window first. The answer: whether the window kept it."""
        found = [a[0] for n, a in self.calls if n == "add_controller" and "event" in a[0].handlers]
        assert [c.props["propagation_phase"] for c in found] == ["PropagationPhase.CAPTURE"], "the window hears of it before the button does"
        for c in found:
            c.get_current_event = lambda: event
        return [c.handlers["event"](c, event) for c in found]

    def comes_forward(self):
        self.handlers["notify::is-active"](self, None)


class Stack(Thing):
    name = "overview"

    def get_visible_child_name(self):
        return self.name

    def set_visible_child_name(self, name):
        changed, self.name = self.name != name, name
        if changed and "notify::visible-child-name" in self.handlers:
            self.handlers["notify::visible-child-name"]()


    def add_titled_with_icon(self, child, name, title, icon):
        page = Thing()
        self.__dict__.setdefault("pages", {})[name] = page
        return page

    def visible(self):
        """The pages that the switcher offers."""
        return [n for n, p in self.pages.items() if [a for call, a in p.calls if call == "set_visible"][-1:] != [(False,)]]


class Expander(Thing):
    """Adw.ExpanderRow: closed until somebody opens it."""
    expanded = False

    def get_expanded(self):
        return self.expanded

    def set_expanded(self, on):
        self.calls.append(("set_expanded", (on,)))
        changed, self.expanded = self.expanded != on, on
        if changed and "notify::expanded" in self.handlers:
            self.handlers["notify::expanded"](self, None)

    def connect(self, signal, then):
        before = self.handlers.get(signal)
        self.handlers[signal] = (lambda *a: (before(*a), then(*a))) if before else then


class Scrolled(Thing):
    """Gtk.ScrolledWindow, with the place where its reader is."""
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.place, self.view = Place(), Thing()

    def get_vadjustment(self):
        return self.place

    def get_child(self):
        return self.view                               # the Gtk.Viewport that GTK puts around the page


class Place(Thing):
    value = 0.0

    def get_value(self):
        return self.value

    def set_value(self, v):
        self.value = v


class Holder(Thing):
    """Gtk.Stack: shows one of its children."""
    shown = None

    def add_child(self, c):
        self.children.append(c)

    def remove(self, c):
        self.children.remove(c)

    def set_visible_child(self, c):
        self.shown = c

    def get_visible_child(self):
        return self.shown


class Switch(Thing):
    active = False

    def get_active(self):
        return self.active

    def set_active(self, on):
        changed, self.active = self.active != on, on
        if changed and "notify::active" in self.handlers:
            self.handlers["notify::active"]()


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
            "AlertDialog": Meta("AlertDialog", (Dialog,), {}), "Switch": Meta("Switch", (Switch,), {}), "ScrolledWindow": Meta("ScrolledWindow", (Scrolled,), {}),
            "Stack": Meta("Stack", (Holder,), {}), "ExpanderRow": Meta("ExpanderRow", (Expander,), {})}
    names = ("Adw", "Gdk", "Gio", "GLib", "Graphene", "Gtk", "Pango")

    def namespace(name):
        m = types.ModuleType(f"gi.repository.{name}")
        m.__getattr__ = lambda attr: made.setdefault(attr, Meta(attr, (Thing,), {})) if not attr.startswith("__") else None
        return m
    gi, repo = types.ModuleType("gi"), types.ModuleType("gi.repository")
    gi.require_version, gi.repository = (lambda *a: None), repo
    for n in names:
        setattr(repo, n, namespace(n))
    repo.GLib.markup_escape_text = lambda t, *a: html.escape(t)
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
    module.children = lambda w: list(w.children)                                      # the stand-ins have a list, not first and next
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
        monkeypatch.setattr(app.DashboardWindow, "build_later", lambda win: [win.build_page(n) for n in list(win.unbuilt)])          # and not one by one
        monkeypatch.setattr(app, "AT_ONCE", 1000)
        monkeypatch.setattr(app.others, "somebody_else", lambda: False)
        self.win = app.DashboardWindow(Thing(), dash_main.parse_args(["--no-auto-refresh", "--no-library", *(argv or ("--page", "updates"))]))

    def finish(self, rc=0, out=None, err="", doc=None):
        cmd, done = self.running.pop(0)
        if out is None and cmd == upd.STATUS_COMMAND:
            out = json.dumps(doc or self.doc)
        done(CommandResult(cmd, rc, out or "", err))
        return cmd

    def rest(self):
        """The reader's hand rests: what waited for that happens now."""
        self.win.hands.last, self.win.hands.down = None, False
        self.win.go_on()

    def come_back(self, after=61):
        """Somebody comes back to the window, which nobody looked at for so many seconds."""
        self.win.looked_at, self.win.is_active, self.win.open = time.time() - after, lambda: True, None
        self.win.on_return()
        self.rest()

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
def screen(app, monkeypatch, tmp_path, request):
    if "home" not in request.fixturenames:
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "settings"))          # never the choices of the person who runs the tests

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
    assert heading == "Restart now?" and body.startswith("From the next restart on, this PC runs TGOS 0.1.8. Updates skip 0.1.9. If an update loads a newer "
                                                         "version before you restart, that one starts instead. 0.1.8 stays on this PC too")
    assert s.dialog.answers() == {"cancel": "Later", "yes": "Restart now"} and s.ran[2:] == [upd.STATUS_COMMAND]
    s.finish(doc=DOC | {"next": NEXT, "back": BACK | {"done": True}})
    assert "Done already: 0.1.8 starts next" in s.text() and s.button("Go back") is None
    s.dialog.answer("cancel")
    assert REBOOT not in s.ran
    s.click("Restart now")
    heading, body = s.dialog.said()
    assert heading == "Restart the PC?" and body == "The PC restarts right away. Save your work first.\n\nAfter the restart, this PC runs TGOS 0.1.8."
    s.dialog.answer("close")
    assert REBOOT not in s.ran
    s.click("Restart now")
    s.dialog.answer("yes")
    assert s.ran[-1] == REBOOT
    s.finish(1, err="Operation inhibited")
    assert s.dialog.said()[0] == "Not restarted" and not s.win.busy


def restart_questions(s):
    """What each question before a restart says."""
    s.click("Go back to")
    s.dialog.answer("yes")
    s.finish(0)
    said = [s.dialog.said()[1]]
    s.dialog.answer("cancel")
    s.finish(doc=DOC | {"next": NEXT, "back": BACK | {"done": True}})
    s.click("Restart now")
    said.append(s.dialog.said()[1])
    s.dialog.answer("cancel")
    s.win.action_state = lambda _aid: types.SimpleNamespace(enabled=True)
    for advanced in (False, True):
        s.win.advanced = advanced
        for target in ("protected", "general"):
            s.win.on_mode(target)
            said.append(s.dialog.said()[1])
            s.dialog.answer("cancel")
    return said


def test_each_restart_question_says_who_else_loses_work(app, screen, monkeypatch):
    s = screen()
    assert all("Save your work first." in x and "Somebody else" not in x for x in restart_questions(s))
    s = screen()
    monkeypatch.setattr(app.others, "somebody_else", lambda: True)
    said = restart_questions(s)
    assert len(said) == 6 and all(f"Save your work first. {app.others.LOSES}" in x for x in said)


def test_a_question_does_not_wait_for_a_slow_login_service(app, screen, monkeypatch):
    s = screen(next=NEXT, back=None)
    answer = threading.Event()
    monkeypatch.setattr(app.others, "somebody_else", lambda: answer.wait(20) and False)
    s.win.somebody_else = True                          # the last answer
    began = time.monotonic()
    s.win.on_restart()
    took = time.monotonic() - began
    answer.set()
    assert took < 2 and app.others.LOSES in s.dialog.said()[1]


def test_the_question_after_going_back_restarts(screen):
    s = screen()
    s.click("Go back to")
    s.dialog.answer("yes")
    s.finish(0)
    s.dialog.answer("yes")
    assert s.ran[-1] == REBOOT and s.ran.count(REBOOT) == 1


WRONG = "Error executing command as another user: Not authorized\n\nThis incident has been reported."


@pytest.mark.parametrize("rc, out, err, heading, says, exactly", [
    (126, "", "", "Nothing was changed", "You closed the password prompt, so nothing was changed.", "Authorization was canceled."), (127, "", "", "Nothing was changed", "polkit", "polkit"),
    (127, "", WRONG, "Nothing was changed", "It needs the password of an administrator on this PC. Try again.", "Not authorized by polkit"),
    (1, "0.1.8 starts next, but the list of skipped versions couldn't be written.", "", "Going back didn't finish", "0.1.8 starts next, but the list", "0.1.8 starts next, but the list")])
def test_what_went_wrong_is_said_and_no_restart_offered(screen, rc, out, err, heading, says, exactly):
    """The simple view says it as on the page Overview, the Advanced view exactly."""
    for view, words in (("simple", says), ("advanced", exactly)):
        s = screen("--view", view, "--page", "updates")
        s.click("Go back to")
        s.dialog.answer("yes")
        s.finish(rc, out, err)
        assert s.dialog.said()[0] == heading and words in s.dialog.said()[1] and "yes" not in s.dialog.answers()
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
    assert "TGOS 0.1.10 is loaded. It starts after the next normal restart or shutdown." in s.text() and "No newer version" not in s.text()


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
    s.come_back()                                                # an old window that somebody comes back to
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
    assert seconds == 15 and "This page refreshes by itself." in s.text() and s.button("Restart now") is None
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
    """lab/release-all.sh stops at another number: two pictures of each page that lab/dashboard-shots.sh asks for, in the light and in the dark colors, in both views."""
    runs = [dash_main.parse_args(x.replace("~", "").split()) for x in re.findall(r"-- tgos-dashboard (.*?) 2>&1", (REPO / "lab/dashboard-shots.sh").read_text())]
    assert sorted((a.view, a.dark) for a in runs) == [("advanced", False), ("advanced", True), ("simple", False), ("simple", True)] and len({a.screenshot for a in runs}) == 4
    counted = re.findall(r"\(\( n == (\d+) \)\) \|\| die \"dashboard pictures", (REPO / "lab/release-all.sh").read_text())
    assert counted == [str(sum(2 * len(a.pages.split(",")) for a in runs))]


@pytest.mark.parametrize("missing", ["the answer", "the layout", "the games"])
def test_a_picture_waits_until_its_page_is_ready(app, tmp_path, monkeypatch, missing):
    later, taken, size = [], [], {"w": 1}

    def ready(yes):
        win.updates_reading, win.library_waits = missing == "the answer" and not yes, missing == "the games" and not yes
        size["w"] = 0 if missing == "the layout" and not yes else 1
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, f, *a: later.append(f), raising=False)
    monkeypatch.setattr(app.GLib, "idle_add", lambda f, *a: f(*a), raising=False)
    win = types.SimpleNamespace(updates_reading=True, library_waits=False, waiting={}, holders={"updates": types.SimpleNamespace(get_transition_running=lambda: False)}, get_width=lambda: 1, get_height=lambda: 1, get_renderer=lambda: None, stack=Stack(),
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
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, fn, *args: timers.append(fn) if ms == 300 else 1, raising=False)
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
    built, later, reload = [], [], s.win.reload
    place = s.win.pages["updates"].place
    place.value = 120.0
    monkeypatch.setattr(s.win, "reload", lambda: built.append(1) or reload(), raising=False)
    monkeypatch.setattr(s.win, "get_mapped", lambda: True, raising=False)
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *args: later.append((fn, args)), raising=False)
    assert watch() is True and not built                                          # nothing changed: only the ages in the text move on
    monkeypatch.setattr(app, "root_files", lambda: "another snapshot")
    s.win.get_mapped = lambda: False
    assert watch() is True and not built                                          # minimized: `on_return` does it
    s.win.get_mapped = lambda: True
    s.click("Go back to")
    assert watch() is True and not built                                          # not behind an open question
    s.dialog.answer("cancel")
    s.rest()
    assert built == [1]                                                           # but as soon as it is answered
    place.value = 0.0                                                             # GTK goes to the top when the page is short for a moment
    for fn, args in later:
        fn(*args)
    assert place.value == 120.0                                                   # at the place where the reader was


def test_an_open_window_notices_that_the_pc_slept(app, screen, monkeypatch):
    """KI-414: the last check is old from then on, before the next one is written and also if none comes."""
    s = screen()
    (_seconds, watch), = s.watches
    built = []
    monkeypatch.setattr(s.win, "pages", {})
    monkeypatch.setattr(s.win, "reload", lambda: built.append(1), raising=False)
    monkeypatch.setattr(s.win, "get_mapped", lambda: True, raising=False)
    assert watch() is True and not built
    real = time.clock_gettime
    monkeypatch.setattr(time, "clock_gettime", lambda clock: real(clock) + (60 if clock == time.CLOCK_BOOTTIME else 0))
    assert watch() is True and built == [1]


@pytest.mark.parametrize("then", ["root checks again", "a day goes by", "the password comes late"])
def test_a_result_from_pkexec_does_not_stay_for_ever(app, screen, monkeypatch, tmp_path, then):
    """Refresh has asked `pkexec tgos status --json` (the units are not installed), and the PC was fine. Then root's file says that a check fails, or nothing is checked for a day."""
    import test_dashboard_simple as T
    from tgos.dashboard import sources
    for name in ("STATUS_SNAPSHOT", "ATTESTATION_LATEST", "ATTEST_RUN", "ATTESTATION_CONF"):
        monkeypatch.setattr(sources, name, tmp_path / name)
    monkeypatch.setattr(sources, "_not_root_only", lambda st: None)                                         # these files belong to whoever runs the tests
    monkeypatch.setattr(app.act, "unit_installed", lambda *a: False)
    s = screen("--page", "overview", "--view", "simple")
    monkeypatch.setattr(s.win, "get_mapped", lambda: True, raising=False)
    for sw in s.win.pages.values():
        sw.get_vadjustment = lambda: types.SimpleNamespace(get_value=lambda: 0.0, set_value=lambda v: None)
    s.win.on_refresh()
    asked = [app.act.PKEXEC, app.tgos_command(), "status", "--json"]
    assert asked in s.ran
    now = time.time()
    if then == "the password comes late":                           # nobody can say when in the 20 minutes the check was made
        monkeypatch.setattr(time, "time", lambda: now + 1200)
    while s.running:
        s.finish(out=json.dumps(T.MADE["met"]) if s.running[0][0] == asked else None)
    good = "This PC meets the security requirements"
    if then == "the password comes late":
        assert good not in page(s) and "The last security check is old." in page(s)
        return
    assert good in page(s)
    s.win.watch()
    assert good in page(s)
    now = time.time()
    if then == "root checks again":
        (tmp_path / "STATUS_SNAPSHOT").write_text(json.dumps(T.MADE["Secure Boot is off"] | {"meta": {"generated_at": int(now) + 60, "boot_id": sources.local_boot_id()}}))
        now += 61
    else:
        now += 86400
    monkeypatch.setattr(time, "time", lambda: now)
    s.win.watch()
    assert good not in page(s) and ("Secure Boot" if then == "root checks again" else "The last security check is old.") in page(s)


def test_a_second_start_hands_its_page_to_the_open_window(app, screen, monkeypatch):
    s = screen("--page", "games")
    a = app.DashboardApp(s.win.args)
    a.win = s.win
    page, view = [args[0] for name, args in a.calls if name == "add_action"]
    assert (page.args[0], view.args[0]) == ("page", "view")
    page.handlers["activate"](page, types.SimpleNamespace(get_string=lambda: "updates"))
    assert s.ran == [upd.STATUS_COMMAND]
    for name in ("advanced", "advanced", "simple"):
        view.handlers["activate"](view, types.SimpleNamespace(get_string=lambda name=name: name))
        assert s.win.advanced == (name == "advanced") == app.DashboardWindow(Thing(), dash_main.parse_args(["--no-library", "--view", name])).advanced
    assert not app.simple.advanced_on(Path.home())                                                          # asked for this once: the saved choice stays
    sent = []
    monkeypatch.setattr(app.DashboardApp, "register", lambda self, _c: True, raising=False)
    monkeypatch.setattr(app.DashboardApp, "get_is_remote", lambda self: True, raising=False)
    monkeypatch.setattr(app.DashboardApp, "activate_action", lambda self, name, v: sent.append((name, *v.args)), raising=False)
    monkeypatch.setattr(app.DashboardApp, "run", lambda self, argv: 0, raising=False)
    assert app.run(dash_main.parse_args(["--page", "updates"])) == 0 and sent == [("page", "s", "updates")]
    assert app.run(dash_main.parse_args([])) == 0 and len(sent) == 1
    assert app.run(dash_main.parse_args(["--page", "checks", "--view", "advanced"])) == 0 and sent[1:] == [("view", "s", "advanced"), ("page", "s", "checks")]


# --- the page Problems (tgos.problems; E-530, D-255) -------------------------------------------------------------------------------------
@pytest.fixture
def home(tmp_path, monkeypatch, app):
    from tgos import problems
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: fn(*a), raising=False)
    for name in ("XDG_STATE_HOME", "XDG_CONFIG_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(problems.read_all, "__defaults__", ({}, tmp_path / "root", __import__("os").geteuid()))
    monkeypatch.setattr(problems, "SYSTEM_DIR", tmp_path / "root")
    return tmp_path


def save(home, n=0, title="X closed", summary="Why.", kind="game_quit", boot="", **sections) -> str:
    """A saved report, `n` seconds after the first one. `sections`: heading=lines, with "_" for a blank."""
    from tgos import problems
    p = problems.Problem(kind, problems.make_id("game/x" if kind == "game_quit" else "graphics", 1797397424 + n), problems.utc(1797397424 + n), title, summary,
                         [problems.Section(k.replace("_", " "), v) for k, v in sections.items()], boot)
    problems.save(p, problems.user_dir(home, {}))
    return p.id


def problems_text(s):
    return " | ".join(s.win.page_content["problems"].text())


def test_the_page_problems_shows_the_reports_newest_first(screen, home):
    from tgos import problems
    s = screen("--page", "problems")
    assert "TGOS hasn't saved any reports" in problems_text(s)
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
    assert "1 saved report is damaged and can't be shown. That can happen when the PC goes off while one is being saved. There's nothing for you to do." in problems_text(s)
    text = problems_text(screen("--page", "problems", "--view", "advanced"))
    assert "Couldn't be read | game-2026" in text and "is damaged" not in text                                     # which one, and why, for somebody who wants to know


def test_the_page_problems_says_if_steam_names_its_games_in_a_new_way(screen, home):
    from tgos import whygame
    assert whygame.NEW_NAMES not in problems_text(screen("--page", "problems"))
    mark = whygame.names_mark(home)
    mark.parent.mkdir(parents=True, exist_ok=True)
    mark.touch()
    assert whygame.NEW_NAMES in problems_text(screen("--page", "problems"))


def test_damaged_reports_alone_are_not_nothing(screen, home):
    from tgos import problems
    folder = problems.user_dir(home, {})
    folder.mkdir(parents=True)
    for n, data in enumerate((b"", b"\xff\xfe", b'{"format": "tgos-pro')):
        (folder / f"game-20261224T06000{n}Z-x.json").write_bytes(data)
    text = problems_text(screen("--page", "problems"))
    assert "3 saved reports are damaged and can't be shown." in text and "Nothing here" not in text and not re.search(r"codec|column|char 0|\.json", text)


def test_a_folder_that_cannot_be_opened_and_a_full_disk_are_said_with_the_step(app, screen, home, monkeypatch):
    save(home)
    folder = home / ".local/state/tgos/problems"
    folder.chmod(0o777)
    text = problems_text(screen("--page", "problems"))
    assert text.startswith("TGOS can't open the folder with your reports. In Terminal, run mv ~/.local/state/tgos ~/.local/state/tgos-old. TGOS then starts a new folder.")
    assert "Nothing here" not in text and "X closed" not in text and "damaged" not in text and app.simple.TERMINAL_HELP[1] in text
    folder.chmod(0o700)
    (home / "root").mkdir()
    (home / "root").chmod(0o777)
    text = problems_text(screen("--page", "problems"))
    assert text.startswith("TGOS can't open the folder with the system's reports. Report it to TGOS. | X closed") and app.simple.REPORT_HELP[1] in text and "mv " not in text
    (home / "root").rmdir()
    (folder / next(p.name for p in folder.iterdir() if p.suffix == ".json")).unlink()
    monkeypatch.setattr(app.shutil, "disk_usage", lambda path: types.SimpleNamespace(free=4096 if path == home else 10**12))
    text = problems_text(screen("--page", "problems"))
    assert text.startswith("The disk is full, so TGOS can't save new reports. Free some space") and "Nothing here" not in text


def test_a_stop_of_the_graphics_card_before_the_last_restart_is_over(app, screen, home, monkeypatch):
    """The report was written while the game ran, and says "restart the PC". Days later that is done."""
    now, before = "11111111-2222-3333-4444-555555555555", "99999999-2222-3333-4444-555555555555"
    monkeypatch.setattr(app, "local_boot_id", lambda: now)
    over = "This is over: the PC has been restarted since then"
    for n, (kind, boot, said) in enumerate((("graphics", now, False), ("graphics", before, True), ("graphics", "", False), ("game_quit", before, False))):       # "": a report of a version that did not store it
        save(home, n, "It stopped", "Save what you can, and restart the PC.", kind, boot)
        text = problems_text(screen("--page", "problems")).partition("Earlier")[0]
        assert (over in text) is said, (kind, boot)
        assert not said or text.index("December 16, 2026") < text.index(over) < text.index("Save what you can")


def test_what_the_first_report_asks_for_is_explained_below_it(app, screen, home):
    """The same words as on the Overview, and only what this report needs."""
    from tgos.policy.checks import REMEDIATION
    help_ = [h[1] for h in (app.simple.TERMINAL_HELP, app.simple.BLUE_HELP, app.simple.BIOS_HELP, app.simple.REPORT_HELP)]
    save(home, 0, What_you_can_do=[f"Secure Boot is off: {REMEDIATION['secureboot']}"])
    text = problems_text(screen("--page", "problems"))
    assert [h in text for h in help_] == [True, True, True, False]
    assert not any(h in problems_text(screen("--page", "problems", "--view", "advanced")) for h in help_)
    save(home, 1, What_you_can_do=["Start it again.", "If this comes back, report it to TGOS."], Details=["What it says in Terminal."])         # nobody has to follow the closed part
    s = screen("--page", "problems")
    text = problems_text(s)
    assert [h in text for h in help_] == [False, False, False, True] and text.index(help_[3]) < text.index("Earlier")
    assert any(f'<a href="{app.upd.PROJECT}/issues">' in str(a) for w in labels(s.win.page_content["problems"]) for _n, a in w.calls)


def test_a_report_is_copied_and_nothing_else_happens(screen, home):
    """D-255: nothing in a report is opened or run."""
    from tgos import problems
    save(home, 0, "Old closed")
    save(home, 1, "New closed", "Why <this>.", What_you_can_do=["Do & that."], Details=["12:00 a line"])
    s = screen("--page", "problems")
    got, ran = [], list(s.ran)
    s.win.get_clipboard = lambda: types.SimpleNamespace(set=got.append)
    copies = [b for b in s.win.page_content["problems"].buttons() if b.props["label"] == "Copy this report"]
    for b in copies:
        b.handlers["clicked"](b)
    found = problems.read_all(home)[0]
    assert got == [problems.as_text(p) for p in found] and "Why <this>." in got[0] and "12:00 a line" in got[0] and "Old closed" in got[1]
    assert s.toasts == ["Copied."] * 2 and s.ran == ran and s.dialog is None
    assert problems_text(s).count("Read it before you post it.") == 2


def test_the_technical_part_is_closed_and_the_steps_are_easy_to_read(screen, home):
    from tgos import problems
    for n in (0, 1):
        save(home, n, What_you_can_do=["Do this."], Details=["Driver line."], Something_else=["More."])
    box = screen("--page", "problems").win.page_content["problems"]
    details = [w for w in labels(box) if type(w).__name__ == "Expander"]
    assert [w.text() for w in details] == [["Details", "Driver line."]] * 2 and all(("set_expanded", (False,)) in w.calls for w in details)
    for text in ("Do this.", "More."):
        found = [w for w in labels(box) if type(w).__name__ == "Label" and w.text() == [text]]                       # a paragraph of its own, not the small gray line of a row, in both reports
        assert len(found) == 2 and not [a for w in found for n, a in w.calls if n == "add_css_class"]
    for p in (problems.user_dir(home, {})).glob("*.txt"):
        p.unlink()
    text = problems_text(screen("--page", "problems"))
    assert "Saved in your own folder." in text and "is gone" not in text and "As text" not in text


def in_view(app, s, monkeypatch):
    """The window is on the screen, and its pages can be scrolled."""
    monkeypatch.setattr(s.win, "get_mapped", lambda: True, raising=False)
    for sw in s.win.pages.values():
        sw.get_vadjustment = lambda: types.SimpleNamespace(get_value=lambda: 0.0, set_value=lambda v: None)


def test_what_the_reader_opened_stays_open_when_the_page_is_built_again(app, screen, home, monkeypatch):
    for n in range(3):
        save(home, n, f"Game {n} closed", Details=["x"])
    s = screen("--page", "problems")

    def open_rows() -> list[bool]:
        return [[a for n, a in w.calls if n == "set_expanded"][-1][0] for w in labels(s.win.page_content["problems"]) if type(w).__name__ in ("Expander", "ExpanderRow")]
    assert open_rows() == [False] * 5                               # the technical part of the first, and two older ones with theirs
    row = next(w for w in labels(s.win.page_content["problems"]) if type(w).__name__ == "ExpanderRow" and w.text()[0] == "Game 0 closed")
    for is_open in (True, False):
        row.get_expanded = lambda is_open=is_open: is_open
        row.handlers["notify::expanded"](row, None)
        s.win.reload()                                              # back after a minute, or a new check
        assert open_rows() == [False, False, False, is_open, False]


def test_a_new_report_comes_onto_the_open_page(app, screen, home, monkeypatch):
    s = screen("--page", "problems")
    in_view(app, s, monkeypatch)
    (_seconds, watch), = s.watches
    assert "Nothing here" in problems_text(s)
    save(home, 1, "Game 1 closed")
    assert watch() is True and "Game 1 closed" in problems_text(s) and "Nothing here" not in problems_text(s)
    drawn = []
    render = s.win.render_page
    monkeypatch.setattr(s.win, "render_page", lambda name: drawn.append(name) or render(name))
    watch()
    assert drawn == []                                              # nothing new: the keyboard keeps its place
    save(home, 2, "Game 2 closed")
    s.come_back(after=5)
    assert drawn == ["problems"] and "Game 2 closed" in problems_text(s)
    s.win.show_page("overview")
    save(home, 3, "Game 3 closed")
    watch()
    assert drawn == ["problems"]                                    # it is read when the page comes into view


def test_a_new_report_leaves_the_one_that_is_read_open(screen, home, app, monkeypatch):
    """Somebody follows the steps of the report on top and tries the game again: the next report pushes it down, but doesn't close it."""
    save(home, 1, "Game 1 closed")
    save(home, 2, "Game 2 closed")
    s = screen("--page", "problems")
    in_view(app, s, monkeypatch)
    top = set(s.win.opened)
    assert len(top) == 1
    seen, keep = [], s.win.keep_open
    monkeypatch.setattr(s.win, "keep_open", lambda row, key: seen.append(key) or keep(row, key))
    save(home, 3, "Game 3 closed")
    s.watches[0][1]()
    assert top < s.win.opened and top <= set(seen)                  # it is a row now, and an open one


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
        assert ("The notices are off, also the ones about the graphics card." in problems_text(s)) is on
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
    assert "The saved reports couldn't be shown. The other pages still work." in problems_text(s) and "surprise" in capsys.readouterr().err
    monkeypatch.setattr(s.win, "build_overview", broken)
    monkeypatch.setattr(s.win, "build_simple_overview", broken)
    for advanced in (False, True):
        s.win.advanced = advanced
        with pytest.raises(RuntimeError):                          # any other page says so aloud: a security page that is missing must not look calm
            s.win.render_page("overview")


def test_the_page_problems_reads_nothing_beside_test_data(screen, home, tmp_path):
    s = screen("--page", "problems", "--status-file", str(tmp_path / "status.json"))
    assert "Showing a status file, not this machine" in problems_text(s) and s.win.page_content["problems"].buttons() == []


# --- the simple view and the switch "Advanced" (D-325) ------------------------------------------------------------------------------------------

SIMPLE, ALL = ["overview", "games", "updates", "problems"], ["overview", "checks", "games", "updates", "problems", "attestation"]


@pytest.fixture
def measured(app, monkeypatch):
    """The window shows this PC in the state `measured.now`, one of the states of test_dashboard_simple.py."""
    import test_dashboard_simple as T
    from tgos.dashboard.sources import load_games
    games = load_games(str(REPO / "data/games/games.yaml"))[0]
    state = types.SimpleNamespace(now="met", age=20)
    monkeypatch.setattr(app, "build_model", lambda inp: T.model(T.MADE[state.now] if state.now else None, "helper" if state.now else "none", age=state.age, games=games, games_path="games.yaml"))
    return state


def page(s, name="overview"):
    return " | ".join(s.win.page_content[name].text())


def test_the_window_opens_in_the_simple_view(screen, measured):
    s = screen("--page", "overview")
    assert s.win.stack.visible() == SIMPLE and not s.win.view_switch.get_active() and sorted(s.win.page_content) == sorted(SIMPLE)
    assert "This PC meets the security requirements" in page(s) and "PCR" not in page(s) and "How to read the badges" not in page(s)
    menus = [a[0] for n, a in s.win.menu_btn.calls if n == "set_menu_model"]
    assert [a[0] for n, a in menus[-1].calls if n == "append"] == ["Restart into Protected Gaming Mode", "Restart into General mode", "About"]


def test_the_switch_shows_everything_and_is_remembered(app, screen, measured):
    s = screen("--page", "overview")
    s.win.view_switch.set_active(True)                               # a click on it
    assert s.win.stack.visible() == ALL and sorted(s.win.page_content) == sorted(ALL) and "MET" in page(s) and "How to read the badges" in page(s) and "PCR" in page(s, "checks")
    again = screen("--page", "overview")
    assert again.win.view_switch.get_active() and again.win.stack.visible() == ALL                      # the next start
    again.win.show_page("checks")
    again.win.view_switch.set_active(False)
    assert again.win.stack.get_visible_child_name() == "overview" and again.win.stack.visible() == SIMPLE and sorted(again.win.page_content) == sorted(SIMPLE)
    assert screen("--page", "overview").win.stack.visible() == SIMPLE


def test_a_choice_that_cannot_be_saved_still_counts_for_this_window(app, screen, measured, monkeypatch):
    def full(*a, **k):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(app.simple, "set_advanced", full)
    s = screen("--page", "overview")
    s.win.view_switch.set_active(True)
    assert s.win.stack.visible() == ALL and s.toasts == ["The choice couldn't be saved for next time: No space left on device"]


@pytest.mark.parametrize("name", ["checks", "attestation"])
def test_a_page_that_only_the_advanced_view_has_opens_it_for_this_window(screen, measured, name):
    s = screen("--page", name)
    assert s.win.stack.get_visible_child_name() == name and s.win.view_switch.get_active() and s.win.stack.visible() == ALL
    s = screen("--page", "games")
    assert s.win.stack.visible() == SIMPLE                           # the choice was not saved
    s.win.show_page(name)                                            # a second start hands its page over
    assert s.win.stack.get_visible_child_name() == name and s.win.stack.visible() == ALL
    assert screen("--page", "games").win.stack.visible() == SIMPLE


def test_the_view_can_be_named_at_the_start(app, screen, measured, monkeypatch):
    assert screen("--view", "advanced", "--page", "overview").win.stack.visible() == ALL
    s = screen("--page", "overview")
    assert s.win.stack.visible() == SIMPLE
    s.win.view_switch.set_active(True)
    s = screen("--view", "simple", "--page", "overview")
    assert s.win.stack.visible() == SIMPLE and screen("--page", "overview").win.stack.visible() == ALL
    assert dash_main.parse_args(["--screenshot", "x"]).view == "advanced" and dash_main.parse_args([]).view is None                 # the pictures of a release stay comparable
    assert dash_main.parse_args(["--screenshot", "x", "--view", "simple", "--pages", "overview,games"]).view == "simple" and dash_main.SIMPLE_PAGES == app.simple.PAGES
    for wrong in (["--view", "simple", "--page", "checks"], ["--view", "simple", "--screenshot", "x"], ["--view", "other"]):
        with pytest.raises(SystemExit):
            dash_main.parse_args(wrong)


def test_what_is_wrong_and_what_to_do_stand_on_the_simple_page(screen, measured):
    measured.now = "Secure Boot and the IOMMU are off"
    s = screen("--page", "overview")
    text = page(s)
    assert "This PC doesn't meet the security requirements" in text and "Secure Boot is off or not set up" in text and "Good to know" in text
    said = " ".join(a[0] for w in labels(s.win.page_content["overview"]) for n, a in w.calls if n == "set_markup")
    assert "<tt>ujust enroll-secure-boot-key</tt>" in said and "BitLocker recovery key" in said and "`" not in said
    again, = s.win.page_content["overview"].buttons()
    assert again.props["label"] == "Check now"
    again.handlers["clicked"](again)
    assert len(s.ran) == 1 and s.win.busy and not s.win.page_content["overview"].buttons()[0].sensitive
    s.finish(1, err="broken")
    assert s.dialog.said()[0] == "This PC couldn't be checked" and "broken" in s.dialog.said()[1]
    s.dialog.answer("close")
    s.win.page_content["overview"].buttons()[0].handlers["clicked"](None)
    measured.now = "met"
    s.finish(0, out=json.dumps({"checks": [], "verdict": {"state": "met"}, "meta": {}}))
    assert s.toasts == ["This PC was checked again."] and "This PC meets the security requirements" in page(s) and not s.win.page_content["overview"].buttons()


def labels(w):
    return [w] + [x for c in w.children if isinstance(c, Thing) for x in labels(c)]


def with_open_rows(s, name):
    """What a page says when every line on it is open."""
    for w in labels(s.win.page_content[name]):
        if type(w).__name__ == "ExpanderRow":
            w.set_expanded(True)
    return page(s, name)


def test_general_mode_offers_the_way_back(app, screen, measured):
    measured.now = "General mode"
    s = screen("--page", "overview")
    b, = s.win.page_content["overview"].buttons()
    assert b.props["label"] == "Restart into Protected Gaming Mode..." and "This PC is in General mode" in page(s)
    b.handlers["clicked"](b)
    heading, body = s.dialog.said()
    assert heading == "Restart into Protected Gaming Mode?" and "restarts right away" in body and "one-shot" not in body and s.ran == []
    s.dialog.answer("cancel")
    assert s.ran == []
    b.handlers["clicked"](b)
    s.dialog.answer("restart")
    assert len(s.ran) == 1 and "protected" in s.ran[0]
    measured.now = "met"
    s = screen("--page", "overview")
    s.win.on_mode("general")
    assert s.dialog.said()[0] == "Restart into General mode?" and "It only lasts until the next restart" in s.dialog.said()[1]


def test_without_an_answer_from_the_chip_the_question_says_that_the_pc_comes_back(app, screen, measured):
    """KI-535: the start in Protected Gaming Mode ends with a restart into General mode there."""
    measured.now = "the security chip gives no answer"
    s = screen("--page", "overview")
    s.win.on_mode("protected")
    assert s.dialog.said()[1].endswith("If the security chip (TPM) still isn't answering, the PC says so and goes back by itself: to General mode, or to the version before an update.")
    s.dialog.answer("cancel")
    for advanced in (False, True):                                        # and it stays in General mode then (review of D-460)
        s.win.advanced = advanced
        s.win.on_mode("general")
        said = s.dialog.said()[1]
        assert said.endswith("TGOS stays in it until the security chip (TPM) answers.") and "return" not in said and "until the next restart" not in said
        s.dialog.answer("cancel")
    measured.now = "General mode, because the chip didn't record the start"
    s = screen("--page", "overview")
    s.win.on_mode("protected")
    assert s.dialog.said()[1].endswith("If that happens again, the PC says so and restarts in General mode.") and "isn't answering" not in s.dialog.said()[1]
    s.dialog.answer("cancel")
    measured.now = "General mode"
    s = screen("--page", "overview")
    s.win.on_mode("protected")
    assert "isn't answering" not in s.dialog.said()[1] and "happens again" not in s.dialog.said()[1]


def test_one_question_about_the_mode_at_a_time(screen, measured):
    """A double click, or another program of the person: GTK offers the window's action "mode-general" to all of them on the session bus. A second question would lie over the first."""
    s = screen("--page", "overview")
    s.win.on_mode("general")
    first = s.dialog
    s.win.on_mode("general")
    assert s.dialog is first and first.said()[0] == "Restart into General mode?"
    first.answer("restart")
    assert [cmd[-2:] for cmd in s.ran] == [["general", "--reboot"]]


def test_an_answer_about_the_mode_while_root_is_busy_starts_nothing_more(screen, measured):
    """As for the way back (review UP-8): a measurement began behind the question."""
    s = screen("--page", "overview")
    s.win.on_mode("general")
    question = s.dialog
    s.win.set_busy(True)
    question.answer("restart")
    assert s.ran == [] and s.dialog.said() == ("Not now", upd.BUSY)
    s.dialog.answer("ok")
    s.win.set_busy(False)
    s.win.on_mode("general")
    s.dialog.answer("restart")
    assert [cmd[-2:] for cmd in s.ran] == [["general", "--reboot"]]


def test_a_try_that_never_started_is_not_explained_with_the_reason_of_an_earlier_one(app, screen, monkeypatch):
    """After several tries systemd refuses the next one at once, and the record of the last try is still the one that found no network."""
    away = {"ok": False, "error": "verifier unreachable", "started_at": 1}
    record = {"now": away}
    monkeypatch.setattr(app, "read_root_json", lambda path: (record["now"], "", None))
    s = screen("--page", "overview")
    monkeypatch.setattr(s.win, "action_state", lambda _id: types.SimpleNamespace(enabled=True, reason="", command=[app.act.PKEXEC, app.act.TRIGGER, "attest"]), raising=False)
    s.win.on_attest()
    s.finish(rc=1, err="Job for tgos-attest.service failed because start of the service was attempted too often.")
    assert "attempted too often" in s.dialog.said()[1] and "unreachable" not in s.dialog.said()[1]
    s.dialog.answer("ok")
    s.win.on_attest()
    record["now"] = away | {"started_at": 2}
    s.finish(rc=1, err="Job for tgos-attest.service failed.")
    assert "Attestation failed: verifier unreachable" in s.dialog.said()[1]


@pytest.mark.parametrize("name", ["checks", "overview"])
def test_an_old_check_has_no_green_row(app, screen, measured, monkeypatch, name):
    import test_dashboard_simple as T
    s = screen("--page", name, "--view", "advanced")
    noted = {"SB-5", "K-11", "K-12", "K-13"}                       # they do not count, and the page tells them in plain words
    monkeypatch.setitem(T.MADE, "met", T.MADE["met"] | {"checks": [c | ({"status": "pass"} if c["id"] in noted else {}) for c in T.MADE["met"]["checks"]]})
    for measured.age, green in ((20, True), (4000, False)):
        s.win.reload()
        signs = {title: sign(app, r) for title, r in rows(s.win.page_content[name]).items()}
        assert ("pass" in signs.values()) is green, signs
        assert name == "overview" or [signs[t] for t in signs if any(f"({i})" in t for i in noted)] == ["pass" if green else "warn"] * 4, signs


def test_an_expired_attestation_has_no_green_check(app, screen, monkeypatch):
    """The page Attestation shows it as history. That the signature is good stays so."""
    import test_dashboard_model as D
    st = types.SimpleNamespace(ago=60)
    monkeypatch.setattr(app, "build_model", lambda inp: D.make(D.with_lifetime(D.status("dash-fc45-protected-attested"), issued_ago=st.ago), source="helper", meta={"generated_at": D.NOW - 10}, cfg=D.pinned_test_key()))
    s = screen("--page", "attestation", "--view", "advanced")
    for st.ago, green in ((60, True), (4000, False)):
        s.win.reload()
        found = {t: sign(app, r) for t, r in rows(s.win.page_content["attestation"]).items()}
        checks = [look for t, look in found.items() if re.match(r"[A-Z]+-?[0-9]+  ", t)]
        assert len(checks) > 10 and ("pass" in checks) is green and found["Signature"] == "pass", found


def test_the_age_goes_on_in_both_views(app, screen, measured, monkeypatch):
    """Pages that this view does not have are not there: the watch must not look for them (KI-205)."""
    monkeypatch.setattr(app, "outdated", lambda *a: False)
    s = screen("--page", "overview")
    s.win.get_mapped = lambda: True
    (_seconds, watch), = s.watches
    for advanced, start in ((False, "Last checked "), (True, "Source: "), (False, "Last checked ")):
        s.win.view_switch.set_active(advanced)
        assert watch() is True and [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1].startswith(start)
        assert (s.win.lifetime_row is None) or advanced


def test_the_lines_above_the_page_in_a_virtual_machine_and_with_an_old_result(screen, measured):
    def shown(banner):
        last = {n: a[0] for n, a in banner.calls if n in ("set_title", "set_revealed")}
        return last["set_title"] if last["set_revealed"] else ""
    measured.now, measured.age = "a virtual machine", 4000
    s = screen("--page", "overview")
    assert shown(s.win.virtual_banner).startswith("This is a virtual machine.") and shown(s.win.stale_banner) == ""            # the page says it itself, with the same button
    assert "The last security check is old." in page(s) and "66 min" not in page(s).split("Last checked")[0] and [b.props["label"] for b in s.win.page_content["overview"].buttons()] == ["Check now"]
    for name in ("games", "updates", "problems"):
        s.win.show_page(name)
        assert shown(s.win.stale_banner) == "The last security check is old."                            # true on every page: Updates and Problems were read just now
    said = [a for n, a in s.win.stale_banner.calls if n == "set_button_label"]
    assert said[-1] == ("Check now",)
    s.win.show_page("overview")
    assert shown(s.win.stale_banner) == ""
    assert s.win.virtual_banner.props == s.win.stale_banner.props == {"use_markup": False}             # a quotation mark is not to stand there as &quot;
    s.win.view_switch.set_active(True)
    assert shown(s.win.virtual_banner).startswith("VIRTUAL MACHINE") and shown(s.win.stale_banner).startswith("The snapshot is")
    assert [a for n, a in s.win.stale_banner.calls if n == "set_button_label"][-1] == ("Refresh",)
    measured.now = None
    s = screen("--page", "overview")
    assert shown(s.win.stale_banner) == "No platform status yet: measure this machine with Refresh."             # the choice of before: advanced
    s.win.view_switch.set_active(False)
    assert "This PC hasn't been checked yet" in page(s) and shown(s.win.stale_banner) == "" and shown(s.win.virtual_banner) == ""
    s.win.show_page("games")
    assert shown(s.win.stale_banner) == "This PC hasn't been checked yet."


def sign(app, w) -> str:
    """The look of the first icon on a widget."""
    icon = next((x.args[0] for x in labels(w) if type(x).__name__ == "Image"), None)
    return next(look for look, name in app.STATUS_ICON.items() if name == icon) if icon else ""


def rows(w) -> dict[str, Thing]:
    """The rows on a page, by their title."""
    return {[t for t in Thing.text(x) if t][0]: x for x in labels(w) if type(x).__name__ in ("ActionRow", "PreferencesRow", "ExpanderRow")}


def test_the_simple_page_shows_all_that_simple_py_says(app, screen, measured, monkeypatch):
    """Each line with its sign, its words and what to do: nothing that simple.py found gets lost on the way to the screen."""
    import test_dashboard_simple as T
    s = screen("--page", "overview")
    monkeypatch.setattr(s.win, "build_simple_games", lambda _box: None)                                           # the longest page, and not the one that is read here
    about = app.simple.about_notes
    monkeypatch.setattr(app.simple, "about_notes", lambda found: f"{about(found)} {[x.title for x in found]}")    # said about the notes of this page, and not about none
    for name, age in [(n, 20) for n in [*T.CASES, None]] + [("met", 4000), ("General mode", 4000)]:
        measured.now, measured.age = name, age
        s.win.reload()
        v, box = app.simple.build(s.win.model), s.win.page_content["overview"]
        said, there = box.text(), rows(box)
        assert v.title in said and v.text in said, name
        shield = [x for x in labels(box) if x.args == (app.APP_ID,)]                                              # TGOS's shield stands only where all is fine, and there instead of a sign
        assert len(shield) == (v.look == "pass") and (shield or sign(app, box) == ("unknown" if v.look not in app.STATUS_ICON else v.look)), name
        assert not v.notes or f"None of this changes the result above. If there's something for you to do, the note says so. {[x.title for x in v.notes]}" in said
        assert "Turn on Advanced at the top right" in said[-1]
        lines = [*v.attention, *v.parts, *v.notes]
        for x in lines:
            row = there[x.title]
            told = row.text()
            assert sign(app, row) == x.look and (x.said.replace("`", "") in "\n".join(told)) and (not x.code or x.code in told), (name, x, told)
            read = any(n == "add_css_class" and a == ("tgos-read",) for n, a in row.calls) or type(row).__name__ == "PreferencesRow"
            assert read or "What to do" not in x.said, x.title                                                    # as easy to read as the rest
        for what, how in v.help:
            assert how in there[what].text()
        assert len(there) == len({x.title for x in lines}) + len(v.help)
        assert [b.props["label"] for b in box.buttons()] == {"": [], "refresh": ["Check now"], "protected": ["Restart into Protected Gaming Mode..."]}[v.button]
        for x in v.attention:                                                                                     # a screen reader finds the line by its title
            (_props, value), = [a for n, a in there[x.title].calls if n == "update_property"]
            assert value == [x.title]


def test_the_simple_page_games_lists_every_game_once(app, screen, measured):
    for measured.now, measured.age in (("met", 20), ("General mode", 20), ("Secure Boot is off", 4000)):
        s = screen("--page", "games")
        assert "Fortnite" not in page(s, "games")                                     # 124 lines are made when somebody opens them (E-981)
        text = with_open_rows(s, "games")
        assert "All games on TGOS's list" in text and "Fortnite" in text and "ujust" not in text and "Requirement profile" not in text
        there = rows(s.win.page_content["games"])
        for head, those in app.simple.all_games(s.win.model.games.items, app.simple.build(s.win.model)):
            assert sign(app, there[head.title]) == head.look and head.text in there[head.title].text()
            assert all(x.text in there[x.title].text() and there[x.title] in labels(there[head.title]) for x in those)
        assert len(there) == len(s.win.model.games.items) + 6


def test_your_own_games_on_the_simple_page(app, screen, measured, monkeypatch):
    """Everything that the page says about a library in the Advanced view is here too: how a game is installed, what is not known, and what could not be read."""
    build, untrusted = app.build_model, []

    def with_a_library(inp):
        m = build(inp)
        g = m.games
        g.library = type(g.library)(read=True, message="2 of your games are on the list.", not_listed=["My Game"], unsure=["Half Name"], problems=["the file x is broken"])
        g.untrusted = untrusted[0] if untrusted else ""
        first, second = (next(x for x in g.items if x.advice_headline == app._games.HEADLINE[k]) for k in ("verified", "pending"))
        first.on_this_pc, first.installed_as, first.whole = True, "Heroic", False
        second.on_this_pc, second.played_through = True, "Other Game"
        third = next(x for x in g.items if x.advice_headline == app._games.OFFLINE_ONLY)
        third.on_this_pc, third.installed_as = True, "Twice"
        return m
    monkeypatch.setattr(app, "build_model", with_a_library)
    s = screen("--page", "games")
    there = rows(s.win.page_content["games"])
    mine = {t: x for t, x in there.items() if "(" in t and ": " in t and any(h in t for h in app.simple.HEADLINES.values())}
    (a, first), (b, second) = [(t, x) for t, x in mine.items() if "Heroic" in t or "Other Game" in t]
    assert "Heroic" in a and app._games.NOT_WHOLE in a and a.endswith("Played on TGOS") and sign(app, first) == "pass" and "played through Other Game" in b and sign(app, second) == "fail"
    part, = [x for t, x in mine.items() if "Twice" in t] or [x for t, x in there.items() if "Twice" in t]
    assert sign(app, part) == "unknown"                                  # its story mode runs: the group with this name further down has no red cross either
    assert '"Half Name"' in there[app._games.UNSURE].text() and app._games.NOT_LISTED_HELP in there["Not on TGOS's list"].text()[-1] and '"My Game"' in there["Not on TGOS's list"].text()[-1] and "the file x is broken" in there["Couldn't read"].text()
    whole = rows(screen("--view", "advanced", "--page", "games").win.page_content["games"])                    # the same lists in the Advanced view
    assert '"Half Name"' in whole[app._games.UNSURE].text() and '"My Game"' in whole["Not on TGOS's list"].text()[-1]
    untrusted.append("--games")
    text = page(screen("--page", "games"), "games")
    assert "This isn't TGOS's own list of games: it was chosen with --games. Don't rely on this page." in text and "All games on this list" in text


def test_what_is_wrong_with_the_list_of_games_is_said(app, screen, measured, monkeypatch):
    """A list that the user chose (KI-106, INV-18), one that is missing, and one with mistakes in it: from what was read to the page."""
    import test_dashboard_simple as T
    games = T.load_games(str(REPO / "data/games/games.yaml"))[0]

    def shown(**inputs):
        monkeypatch.setattr(app, "build_model", lambda _inp: T.model(T.MADE["met"], **inputs))
        return with_open_rows(screen("--page", "games"), "games")
    whole = shown(games=games, games_path="games.yaml")
    assert "isn't TGOS's own" not in whole and "Game list problem" not in whole and "Fortnite" in whole
    assert "This isn't TGOS's own list of games: it was chosen with --games. Don't rely on this page." in shown(games=games, games_path="x.yaml", games_untrusted="--games")
    assert shown(games=None, games_error="Game list not installed.").endswith("Game list not installed.")
    assert "Game list problem: Game entry #1 has no id/title; ignored." in shown(games={**games, "games": [{"id": "x"}, *games["games"]]}, games_path="games.yaml")


@pytest.mark.parametrize("steam", [False, True])
def test_games_on_a_disk_that_sleeps_are_told_on_the_page_games(app, screen, monkeypatch, tmp_path, steam):
    """Not between the security results, and with a button that reads them again. The notes are the real ones of read_library_in_time."""
    import threading

    import test_dashboard_simple as T
    from tgos import games as G
    from tgos.dashboard import sources
    games, wake, case = T.load_games(str(REPO / "data/games/games.yaml"))[0], threading.Event(), "late"

    def slow(home, steam_read, **kw):
        if steam:
            steam_read(G.Library(folders=["~/.steam"]))
        if case == "broken":
            raise PermissionError(13, "Permission denied")
        wake.wait(5)

    def with_the_note(_inp):
        library, note = sources.read_library_in_time(str(tmp_path), seconds=0.05)
        return T.model(T.MADE["met"], games=games, games_path="games.yaml", library=library, source_notes=[note])
    monkeypatch.setattr(sources._games, "read_library", slow)
    monkeypatch.setattr(app, "build_model", with_the_note)
    for case, says in (("late", " couldn't be read in time. Their disk was probably asleep, or it isn't connected."), ("broken", " couldn't be read. In technical words: ")):
        s = screen("--page", "games")
        text = page(s, "games")
        assert ("Only Steam's games are shown. The games of the other launchers" if steam else "Your games") + says in text and ("Your games on this PC" in text) is steam
        assert not re.search("game libraries|Steam's games|launchers", page(s)), page(s)
        again, = [b for b in s.win.page_content["games"].buttons() if b.props["label"] == "Try again"]
        s.win.args.no_library = False
        monkeypatch.setattr(app, "LibraryRead", lambda _home, _ended: types.SimpleNamespace(running=lambda: True, answer=lambda _s: (None, "")))
        with monkeypatch.context() as now:
            now.setattr(app.os, "geteuid", lambda: 1000)
            again.handlers["clicked"](again)
        assert s.win.library_waits
        assert ("took longer than 0.05 s" if case == "late" else "PermissionError") in page(screen("--view", "advanced"))                       # there the whole note stays
    wake.set()


def test_while_a_check_runs_the_page_says_so(app, screen, measured, monkeypatch):
    """"Press "Check now"" beside a gray button is a step that nobody can take."""
    for name, age, before in ((None, 20, 'Press "Check now". It takes a few seconds.'), ("met", 4000, "Check now to see where it stands.")):
        measured.now, measured.age = name, age
        s = screen("--page", "overview")
        assert before in page(s) and "Checking this PC now" not in page(s)
        s.win.on_refresh(interactive=False)
        assert "Checking this PC now. It takes a few seconds." in page(s) and before not in page(s)
        s.finish(1)
        assert before in page(s) and "Checking this PC now" not in page(s)
        s.win.set_busy(True)                                        # with something else
        assert before in page(s)


def test_an_error_at_the_start_opens_a_window_that_says_so(app, screen, monkeypatch, capsys):
    """Without it a click on the icon did nothing at all, and the program ended with 0."""
    made, program = [], app.DashboardApp
    monkeypatch.setattr(app.DashboardWindow, "build_simple_overview", lambda *_a: 1 / 0)
    monkeypatch.setattr(app.Adw, "ApplicationWindow", lambda **k: made.append(Thing(**k)) or made[-1], raising=False)
    for argv, opens in (([], 1), (["--screenshot", "x", "--view", "simple", "--pages", "overview"], 0)):
        made.clear()
        a = program(dash_main.parse_args(["--no-library", "--no-auto-refresh", *argv]))
        unfinished = Thing()
        monkeypatch.setattr(a, "get_windows", lambda: [unfinished], raising=False)
        a.on_activate(a)
        assert "ZeroDivisionError" in capsys.readouterr().err and a.win is None and ("destroy", ()) in unfinished.calls and len(made) == opens
        assert (("quit", ()) in a.calls) is not bool(opens)         # nobody closes a window while pictures are taken
        for w in made:
            text = " | ".join(w.text())
            assert text.startswith("The dashboard couldn't open | Restart the PC. If this comes back, report it to TGOS.") and f"{app.upd.PROJECT}/issues" in text
            assert text.endswith("In technical words: ZeroDivisionError: division by zero") and ("present", ()) in w.calls
        monkeypatch.setattr(app, "DashboardApp", lambda _args, a=a: a)
        monkeypatch.setattr(a, "run", lambda _argv: 0, raising=False)
        assert app.run(dash_main.parse_args([])) == 1


def test_who_is_asked_to_report_something_is_told_where(app, screen, measured):
    s = screen("--page", "overview")
    s.win.on_refresh()
    s.finish(1, err="x")
    assert app.simple.REPORT in s.dialog.said()[1] and s.dialog.said()[1].endswith(app.simple.REPORT_HELP[1])
    s.dialog.answer("ok")
    s.win.on_refresh()
    s.finish(126)
    assert "issues" not in s.dialog.said()[1]


def test_a_check_that_did_not_finish_leaves_the_right_age_and_says_what_to_do(app, screen, measured, monkeypatch):
    s = screen("--page", "overview")
    at = s.win.model.source.generated_at
    monkeypatch.setattr(app.time, "time", lambda: at + 720)
    s.win.on_refresh()
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)                                               # as on TGOS: the check runs through the trigger
    s.finish(126)
    s.dialog.answer("ok")
    s.win.on_refresh()
    for rc, err, first in ((1, "Job for tgos-status.service failed", app.simple.DID_NOT_WORK["check"]), (127, "Not authorized", app.simple.WHY_NOT["not here"]), (126, "", app.simple.WHY_NOT["cancelled"])):
        assert [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1] == "Last checked 12 min ago."          # the page is drawn again for the button, and not read again
        s.finish(rc, err=err)
        heading, body = s.dialog.said()
        assert heading == "This PC couldn't be checked" and body.startswith(first) and ("In technical words: " in body) == (rc != 126)
        assert [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1] == "Last checked 12 min ago."
        s.dialog.answer("ok")
        s.win.on_refresh()
    s.finish(1, err="x")
    s.dialog.answer("ok")
    s.win.on_refresh(interactive=False)
    s.finish(127, err="Not authorized")
    assert s.dialog is None                                                                                          # nobody asked for that check
    s.win.view_switch.set_active(True)
    s.win.on_refresh()
    s.finish(1, err="broken")
    assert s.dialog.said()[0] == "Refresh failed" and "technical words" not in s.dialog.said()[1]
    measured.age = 4000                                                                                              # an old result has its age too
    s = screen("--page", "overview", "--view", "simple")
    monkeypatch.setattr(app.time, "time", lambda: s.win.model.source.generated_at + 7200)
    s.win.set_busy(True)
    assert [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1] == "Last checked 2 h 0 min ago."


def test_a_change_of_the_mode_that_did_not_work(app, screen, measured):
    s = screen("--page", "overview")
    for advanced, target, rc, heading, first in ((False, "general", 1, "The mode wasn't changed", app.simple.DID_NOT_WORK["general"]), (False, "protected", 126, "The mode wasn't changed", app.simple.WHY_NOT["cancelled"]),
                                                 (False, "protected", 1, "The mode wasn't changed", app.simple.DID_NOT_WORK["protected"]),
                                                 (True, "general", 1, "Boot mode not changed", "Switching to General")):
        s.win.view_switch.set_active(advanced)
        s.win._run_mode(target)
        s.finish(rc, err="grubenv is read-only")
        assert s.dialog.said()[0] == heading and s.dialog.said()[1].startswith(first), s.dialog.said()
        s.dialog.answer("ok")
    s.win.view_switch.set_active(False)
    s.win._run_mode("general")
    s.finish(0)
    assert s.toasts == ["Restarting now..."]


def test_after_the_switch_the_pages_start_at_their_top_and_the_age_is_todays(app, screen, measured, monkeypatch):
    moved = []
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *args: moved.append((fn, args)), raising=False)
    s = screen("--page", "overview")
    s.win.built_at = 0.0                                                                                          # an old window
    for n in ("overview", "games", "updates"):
        s.win.pages[n].place.value = 300.0
    monkeypatch.setattr(app.time, "time", lambda: s.win.model.source.generated_at + 3000)
    s.win.view_switch.set_active(True)
    assert "50 min ago" in [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1]
    for fn, args in moved:
        fn(*args)
    assert [s.win.pages[n].place.value for n in ("overview", "games", "updates")] == [0.0, 0.0, 300.0]


@pytest.mark.parametrize("view, words", [("simple", "Last checked 10 min ago."), ("advanced", "(10 min ago)")])
def test_the_age_moves_on_in_a_window_that_stays_open(app, screen, measured, monkeypatch, view, words):
    s = screen("--page", "overview", "--view", view)
    monkeypatch.setattr(s.win, "get_mapped", lambda: True)
    monkeypatch.setattr(app, "outdated", lambda *_a: False)
    monkeypatch.setattr(app.time, "time", lambda: s.win.model.source.generated_at + 600)
    assert s.win.watch() is True
    assert words in [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1]


def test_the_remaining_time_of_an_attestation_moves_on(app, screen, measured, monkeypatch):
    """The row of the page Attestation counts down while the window stands open, and says so when the result has expired."""
    s = screen("--page", "attestation")
    said = []
    a = s.win.model.attestation
    a.lifetime, a.issued_at, a.expires_at = "valid", 100, 400
    monkeypatch.setattr(s.win, "lifetime_row", types.SimpleNamespace(set_subtitle=said.append))
    for now in (200.0, 500.0):
        s.win.tell_ages(now)
    assert said == [app.lifetime_now(a, now) for now in (200.0, 500.0)] and "EXPIRED" in said[1] and "EXPIRED" not in said[0]


def test_the_page_attestation_names_what_keeps_the_verdict_from_being_met(app, screen, measured, monkeypatch):
    import test_dashboard_model as T
    st = T.with_lifetime(T.status("dash-fc45-protected-attested"))
    st["last_attestation"]["result"]["verdicts"]["eac_linux_v2_platform_requirements"].update(state="not_met", failing=["K-6"], unverified=["IO-1"], not_evaluated=[])
    m = T.make(T.with_lifetime(st), source="helper", cfg=T.pinned_test_key())
    monkeypatch.setattr(app, "build_model", lambda inp: m)
    s = screen("--page", "attestation")
    assert "NOT MET - failing K-6; not proven IO-1" in Thing.text(rows(s.win.page_content["attestation"])["EAC Linux v2 verdict (verifier)"])


def test_a_narrow_window_shows_the_pages_at_its_lower_edge(app, screen, measured, monkeypatch):
    monkeypatch.setattr(app.Adw, "BreakpointCondition", types.SimpleNamespace(parse=lambda text: text), raising=False)
    s = screen("--page", "overview")
    assert [a for n, a in s.win.narrow.calls if n == "set_condition"][-1] == ("max-width: 880px",)
    setters = [a for n, a in s.win.narrow.calls if n == "add_setter"]
    assert [(what, on) for _w, what, on in setters] == [("show-title", False), ("reveal", True)] and any(a == (s.win.narrow,) for n, a in s.win.calls if n == "add_breakpoint")
    for advanced in (True, False):
        s.win.view_switch.set_active(advanced)
        assert [a for n, a in s.win.calls if n == "set_size_request"][-1] == (app.SMALLEST[advanced], 360)
        assert [a for n, a in s.win.narrow.calls if n == "set_condition"][-1] == (f"max-width: {1080 if advanced else 880}px",)
    # Large letters need more room, for the names and for the window: KDE's font size changes no `sp`.
    for w, wide in ((s.win.name_label, 120), (s.win.switcher, 700), (s.win.view_box, 300)):
        w.measure = lambda *_a, wide=wide: (wide, wide, -1, -1)
    s.win.fit()
    assert [a for n, a in s.win.narrow.calls if n == "set_condition"][-1] == ("max-width: 1300px",) and [a for n, a in s.win.calls if n == "set_size_request"][-1] == (480, 360)


def test_a_saved_report_on_the_page_problems_is_in_plain_words_in_the_simple_view(screen, home):
    from tgos import problems
    from tgos.policy.checks import REMEDIATION
    odd = "12:00 a line of a log (x) with `backticks` & <b>signs</b>"
    for n in (0, 1):                                                 # the newest stands open, the other one below "Earlier"
        problems.save(problems.Problem("game_quit", problems.make_id("game/x", 1797397424 + n), problems.utc(1797397424 + n), f"X{n} closed", "In short.",
                                       [problems.Section("What you can do <now>", [f"Memory: {REMEDIATION['iommu_fw']}", f"Keys: {REMEDIATION['secureboot']}", odd])]), problems.user_dir(home, {}))
    s = screen("--page", "problems")
    text = problems_text(s)
    assert "Turn on the memory protection in the BIOS settings" in text and REMEDIATION["iommu_fw"] not in text and text.count(odd) == 2
    assert text.count("Memory: ") == text.count("Keys: ") == 2                                                       # which check it is about
    lines = [w for w in labels(s.win.page_content["problems"]) if any(n == "set_markup" for n, _a in w.calls)]
    assert len(lines) == 8 and all(("set_selectable", (True,)) in w.calls for w in lines)                             # what happened and three lines, in both
    memory = [a[0] for w in lines for n, a in w.calls if n == "set_markup" and "Memory: " in a[0]]
    assert len(memory) == 2 and all('<a href="https://aka.ms/myrecoverykey">' in x for x in memory)
    assert text.count("In Terminal, run ujust enroll-secure-boot-key. Restart") == 2 and text.count("`") == 4 and text.count("What you can do <now>") == 2     # a command is marked, not in `...`: it is copied
    s = screen("--page", "problems", "--view", "advanced")
    assert problems_text(s).count(REMEDIATION["iommu_fw"]) == 2 and problems_text(s).count(odd) == 2


def test_a_command_in_the_steps_of_a_report_is_marked(screen, home):
    """Without that, `` `ujust enroll-secure-boot-key` `` stood on the page with its marks. A log that is quoted under Details stays as it was written."""
    from tgos import problems
    said = "In Terminal, run `ujust something`. See https://aka.ms/myrecoverykey"
    problems.save(problems.Problem("game_quit", problems.make_id("game/x", 1797397424), problems.utc(1797397424), "X closed", "In short.",
                                   [problems.Section("What you can do", [said]), problems.Section("Details", [said])]), problems.user_dir(home, {}))
    s = screen("--page", "problems")
    lines = [a[0] for w in labels(s.win.page_content["problems"]) for n, a in w.calls if n == "set_markup" and "ujust something" in a[0]]
    assert sorted(lines) == sorted([said, said.replace("`ujust something`", "<tt>ujust something</tt>")])


def test_a_command_in_a_text_is_marked_and_the_rest_is_plain_text(app):
    assert app.marked("run `a --b=<c>` & `x`, not `\n`") == "run <tt>a --b=&lt;c&gt;</tt> &amp; <tt>x</tt>, not `\n`"
    for there in ("https://aka.ms/myrecoverykey", app.simple.MBR2GPT, f"{app.simple.GUIDE}#73-removing", f"{app.upd.PROJECT}/issues"):                              # a link ends before the sentence does
        assert app.marked(f"(at {there}).") == f'(at <a href="{there}">{there}</a>).'
    # a saved report can hold any address, also behind a sentence that TGOS knows
    for other in ("https://example.com/x", "https://aka.ms.example.com/x", "https://aka.ms/other", "https://aka.ms/myrecoverykey/../other", "https://aka.ms/myrecoverykey?x", f"{app.simple.GUIDE}/../../x",
                  f"{app.simple.MBR2GPT}/../x", f"{app.simple.GUIDE}#a/../x", f"{app.upd.PROJECT}/../../evil/x", app.upd.PROJECT, f"{app.upd.PROJECT}/issues/new?body=x", f"{app.upd.PROJECT}/issues/../../../evil"):
        assert "<a" not in app.marked(f"see {other} now"), other


def test_signs_in_a_title_are_text(app, screen, measured):
    s = screen("--page", "overview")
    for made in (s.win.item_row, s.win.finding_row):
        assert made(app.simple.Item("warn", "A < B & C", "`x` & <y>")).text()[:2] == ["A < B & C", "A < B & C" if made == s.win.finding_row else "x & <y>"]


# ---- an answer to every press, and a window that never stands still ----------------------------------------------------------------------------
def working(s, page_name="overview"):
    """The buttons of a page that say that their work runs."""
    return [b.props["label"] for b in s.win.page_content[page_name].buttons() if [c for n, a in b.calls if n in ("add_css_class", "remove_css_class") and a == ("tgos-working",) for c in [n]][-1:] == ["add_css_class"]]


def test_the_pressed_button_says_that_its_work_runs_and_the_page_stays_as_it_is(app, screen, measured):
    measured.now = "Secure Boot is off"
    s = screen("--page", "overview")
    before = {n: s.win.page_content[n] for n in SIMPLE}
    check, = [b for b in s.win.page_content["overview"].buttons() if b.props["label"] == "Check now"]
    check.has_css_class = lambda _c: "tgos-working" in [a[0] for n, a in check.calls if n == "add_css_class"]
    check.handlers["clicked"](check)
    assert s.win.busy and working(s) == ["Check now"] and not check.sensitive and not s.win.refresh_btn.sensitive
    assert {n: s.win.page_content[n] for n in SIMPLE} == before                                  # nothing is built anew under the hand of its reader (UI-18)
    s.finish(1)
    assert not s.win.busy and working(s) == [] and check.sensitive and s.win.refresh_btn.sensitive and {n: s.win.page_content[n] for n in SIMPLE} == before


def test_only_the_button_that_was_pressed_says_so(screen, measured):
    s = screen("--page", "overview", "--view", "advanced")
    general, = [b for b in s.win.page_content["overview"].buttons() if "General" in b.props["label"]]
    general.handlers["clicked"](general)
    assert working(s) == []                                                                       # the question comes first
    s.dialog.answer("restart")
    assert working(s) == [general.props["label"]] and s.win.doing == "mode-general"


def test_a_game_opened_on_the_page_stays_open_after_a_check(app, screen, measured):
    for view, start in (("simple", "Open to Linux"), ("advanced", "Fortnite")):
        s = screen("--page", "games", "--view", view)

        def row():
            return next(w for w in labels(s.win.page_content["games"]) if type(w).__name__ == "ExpanderRow" and any(t.startswith(start) for t in w.text()))
        assert not row().get_expanded()
        row().set_expanded(True)
        s.win.reload()
        assert row().get_expanded() and len(row().text()) > 6
        row().set_expanded(False)
        s.win.reload()
        assert not row().get_expanded()


def test_a_game_in_the_advanced_list_is_filled_when_it_is_opened(app, screen, measured, monkeypatch):
    s = screen("--page", "games", "--view", "advanced")
    games = [w for w in labels(s.win.page_content["games"]) if type(w).__name__ == "ExpanderRow"]
    assert len(games) == len(s.win.model.games.items) > 100 and "Platform readiness on this machine" not in page(s, "games")
    for g in games:
        g.set_expanded(True)
        g.set_expanded(False)
        g.set_expanded(True)
        assert g.text().count("Platform readiness on this machine") == 1 and any(t.startswith("Last reviewed") for t in g.text())


def test_never_checked_shows_the_shape_of_the_result_while_the_check_runs(app, screen, measured, monkeypatch):
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    measured.now = None
    s = screen("--page", "overview")
    assert "Checking this PC." not in page(s)
    s.win.on_refresh(interactive=False)
    assert "What was checked | Checking this PC." in page(s)
    measured.now = "met"
    s.finish(0)
    assert "Checking this PC." not in page(s) and "This PC meets the security requirements" in page(s)


@pytest.fixture
def slow_disk(app, monkeypatch, tmp_path):
    """The player's games lie on a disk that answers when `wake` is set. What the window does later stands in `later`."""
    import threading

    import test_dashboard_simple as T
    from tgos import games as G
    from tgos.dashboard import sources
    state = types.SimpleNamespace(wake=threading.Event(), asleep=threading.Event(), later=[], after=[], reads=0, steam=False)
    games = T.load_games(str(REPO / "data/games/games.yaml"))[0]

    def read_in_time(_home, *_seconds):
        state.reads += 1
        found = G.Library(folders=["~/.steam"])
        return (found, False, "") if state.wake.is_set() else (found if state.steam else None, True, "")

    def nothing_left(_seconds):                                      # the process that was left behind waits for the disk
        state.asleep.set()
        return state.wake.wait(20)
    monkeypatch.setattr(sources._games, "read_in_time", read_in_time)
    monkeypatch.setattr(sources._games, "nothing_left", nothing_left)
    monkeypatch.setattr(app.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(app, "build_model", lambda inp: T.model(T.MADE["met"], games=games, games_path="games.yaml", library=inp.library, source_notes=list(inp.source_notes)))
    monkeypatch.setattr(app.GLib, "idle_add", lambda f, *a: state.later.append((f, a)), raising=False)
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, f, *a: state.after.append((ms, f)) or len(state.after), raising=False)
    monkeypatch.setattr(app.GLib, "source_remove", lambda n: state.after.__setitem__(n - 1, None), raising=False)
    state.threads = lambda: [t for t in threading.enumerate() if t.name == "tgos-games-library"]
    yield state
    state.wake.set()
    for t in state.threads():
        t.join(5)


def test_the_window_does_not_wait_for_a_disk(app, screen, slow_disk):
    """UI-06: opening it, a check, coming back and "Try again" each stood still for three seconds, and left one more thread behind."""
    t0 = time.monotonic()
    s = screen("--page", "games")
    s.win.args.no_library = False
    s.win.reload()
    s.win.reload()
    s.win.reload()
    assert time.monotonic() - t0 < 2.5 and slow_disk.reads == 1 and len(slow_disk.threads()) == 1
    assert "Your games on this PC | Looking for your games." in page(s, "games") and "couldn't be read" not in page(s, "games")
    assert slow_disk.asleep.wait(5)
    late, = [f for ms, f in filter(None, slow_disk.after) if ms == 3000]
    assert late() is False
    assert "Your games couldn't be read in time." in page(s, "games") and "Looking for your games." not in page(s, "games")
    again, = [b for b in s.win.page_content["games"].buttons() if b.props["label"] == "Try again"]
    again.handlers["clicked"](again)
    assert "Looking for your games." in page(s, "games") and "Try again" not in page(s, "games") and slow_disk.reads == 1 and len(slow_disk.threads()) == 1
    slow_disk.wake.set()
    for t in slow_disk.threads():
        t.join(5)
    for f, args in list(slow_disk.later):
        f(*args)
    assert "No games are installed yet." in page(s, "games") and "Looking for" not in page(s, "games") and not s.win.library_waits
    assert not [ms for ms, _f in filter(None, slow_disk.after) if ms == 3000][1:]                     # nothing says "too late" afterward


def test_games_that_come_late_come_onto_the_page_by_themselves(screen, slow_disk):
    slow_disk.steam = True
    s = screen("--page", "games")
    s.win.args.no_library = False
    s.win.reload()
    assert slow_disk.asleep.wait(5)
    next(f for ms, f in filter(None, slow_disk.after) if ms == 3000)()
    assert "Only Steam's games are shown." in page(s, "games")
    slow_disk.wake.set()
    for t in slow_disk.threads():
        t.join(5)
    for f, args in list(slow_disk.later):
        f(*args)
    assert "Only Steam's games" not in page(s, "games")


def test_games_that_were_shown_stay_while_their_disk_is_read_again(app, screen, slow_disk, monkeypatch):
    """They went away after three seconds, and came back when the disk was awake. If it doesn't answer at all, they stay, and the page says so: it blamed the lists of the other launchers."""
    from tgos import games as G
    from tgos.dashboard import sources
    three = G.Library(folders=["~/.steam"], apps=[G.SteamApp(i, name, True, "~/disk") for i, name in ((730, "Counter-Strike 2"), (1172470, "Apex Legends"), (1245620, "ELDEN RING"))])
    one = G.Library(folders=["~/.steam"], apps=three.apps[:1], slow=["~/disk"])
    answers = [(three, False, ""), (one, False, ""), (None, True, "")]
    monkeypatch.setattr(sources._games, "read_in_time", lambda _home, *_seconds: answers.pop(0))
    s = screen("--page", "games")
    s.win.args.no_library = False

    def ended():
        while slow_disk.later:
            f, args = slow_disk.later.pop(0)
            f(*args)
    shown = lambda: [n for n in ("Counter-Strike 2 (Valve matchmaking): ", "Apex Legends: ", "ELDEN RING: ") if n in page(s, "games")]          # noqa: E731
    s.win.reload()
    s.win.library_read.thread.join(5)
    ended()
    assert len(shown()) == 3 and "couldn't be read" not in page(s, "games")
    s.win.reload()
    assert slow_disk.asleep.wait(5)
    ended()
    [f for ms, f in filter(None, slow_disk.after) if ms == 3000][-1]()
    assert len(shown()) == 3 and "couldn't be read" not in page(s, "games") and not s.win.library_waits
    slow_disk.wake.set()                                             # what was left behind has ended, and the second look finds nothing in time either
    s.win.library_read.thread.join(5)
    ended()
    assert len(shown()) == 3 and "Your games couldn't be read again in time. Their disk was probably asleep, or it isn't connected. These are the games from before." in page(s, "games")
    assert "other launchers" not in page(s, "games") and "Try again" in page(s, "games")
    answers.append((None, False, "KeyError: 'x'"))
    s.win.on_library_again()
    s.win.library_read.thread.join(5)
    ended()
    assert len(shown()) == 3 and "Your games couldn't be read again. In technical words: The games from before are shown: reading them again failed. Your game libraries couldn't be read: KeyError: 'x'" in page(s, "games")
    answers.append((G.Library(folders=["~/.steam"], apps=one.apps), False, ""))
    s.win.on_library_again()
    s.win.library_read.thread.join(5)
    ended()
    assert len(shown()) == 1 and "couldn't be read" not in page(s, "games")                             # two were removed


def test_a_link_says_that_the_browser_opens_and_a_pc_without_one_gets_the_address(app, monkeypatch):
    said, opened = [], []
    window = types.SimpleNamespace(alert=lambda *a: said.append(a), toast=said.append)
    w = types.SimpleNamespace(get_root=lambda: window)
    monkeypatch.setattr(app.Gio, "AppInfo", types.SimpleNamespace(get_default_for_uri_scheme=lambda _s: None), raising=False)
    assert app.open_link(w, "https://example.org/x") is True and said[0][0] == "There's no web browser yet" and "https://example.org/x" in said[0][1]
    app.Gio.AppInfo.get_default_for_uri_scheme = lambda _s: "a browser"
    monkeypatch.setattr(app.Gtk, "UriLauncher", types.SimpleNamespace(new=lambda a: types.SimpleNamespace(launch=lambda win, _c, _done: opened.append((a, win)))), raising=False)
    assert app.open_link(w, "https://example.org/x") is True and said[1:] == ["Opening the page in your browser."] and opened == [("https://example.org/x", window)]


def test_every_icon_of_the_window_is_there_without_a_theme(app):
    """KDE's Breeze has no `input-gaming-symbolic`: the page Games had the sign for a missing picture (UI-71)."""
    ours = [i for _n, _t, i in app.PAGES if i.startswith("tgos-")] + list(app.STATUS_ICON.values())
    assert {f"{i}.svg" for i in ours} == {p.name for p in app.ICON_DIR.glob("*.svg")} and {i for _n, _t, i in app.PAGES} - set(ours) == {"security-high-symbolic", "view-list-symbolic", "network-server-symbolic"}
    assert (app.ICON_DIR / "LICENSE.lucide").is_file()


# ---- nothing changes under the reader's hand (D-490) --------------------------------------------------------------------------------------------
def test_when_a_hand_is_at_work():
    from tgos.dashboard.hands import LONGEST, REST, Hands
    h = Hands()
    assert not h.at_work(100.0)                                      # nobody has touched anything yet
    h.seen(100.0, True)                                              # pressed, and held
    assert h.at_work(100.0) and h.at_work(100.0 + LONGEST - 1) and not h.at_work(100.0 + LONGEST)
    h.seen(103.0, False)
    assert h.at_work(103.0 + REST - 0.01) and not h.at_work(103.0 + REST)
    h.seen(110.0, True)
    h.seen(111.0)                                                    # a key while the mouse button is down says nothing about the button
    assert h.at_work(120.0)
    h.seen(139.0)                                                    # ... and doesn't begin its half minute again: the release went to the desktop, which moved the window
    assert h.at_work(139.1) and h.at_work(139.99) and not h.at_work(110.0 + LONGEST)
    assert h.rested_since(139.0) and not h.rested_since(138.9) and Hands().rested_since(0.0)
    assert not h.at_work(1.0)                                        # a clock that began again
    assert REST > 0.25                                               # GTK's button answers the keyboard after a quarter of a second


class Event:
    def __init__(self, app, kind, held=False):
        self.kind, self.held = getattr(app.Gdk.EventType, kind), held

    def get_event_type(self):
        return self.kind

    def get_modifier_state(self):
        return Mask(self.held)


class Mask:
    def __init__(self, held):
        self.held = held

    def __and__(self, _buttons):
        return self.held


@pytest.fixture
def clock(app, monkeypatch):
    """The window's clock, which stands still until a test moves it on; and what GLib would call later."""
    c = types.SimpleNamespace(now=1000.0, later=[])
    monkeypatch.setattr(app.time, "monotonic", lambda: c.now)
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, fn, *a: c.later.append((ms, fn)) or 7, raising=False)

    def after(seconds):
        c.now += seconds
        todo, c.later = c.later, []
        for ms, fn in todo:
            if ms == app.QUIET_AGAIN and fn():
                c.later.append((ms, fn))
    c.after = after
    return c


def test_the_first_click_into_a_window_that_waited_counts(app, screen, clock):
    """DB-07: it brought the window forward, all pages were built again between the press and the release, and the button that was pressed no longer existed."""
    s = screen()
    s.win.is_active = lambda: True
    b, page_before = s.button("Go back to"), s.win.page_content["updates"]
    for old in (61, 100000):                                         # also when the PC's result is old, and a check starts by itself
        s.win.built_at = s.win.looked_at = time.time() - old
        s.win.comes_forward()
        assert s.win.hears(Event(app, "BUTTON_PRESS")) == [False]
        clock.after(5)                                               # a slow hand
        assert s.win.page_content["updates"] is page_before and b.sensitive
        assert s.win.hears(Event(app, "BUTTON_RELEASE")) == [False]
        b.handlers["clicked"](b)
        clock.after(0.05)
        assert s.dialog is not None and s.win.page_content["updates"] is page_before
        s.dialog.answer("cancel")
    clock.after(1)
    assert s.ran.count(upd.STATUS_COMMAND) == 2 and not s.win.waiting and s.win.looked_at > time.time() - 5      # and then the page is made true


def test_a_window_that_comes_back_waits_for_the_press_that_brought_it(app, screen, clock):
    """The press can arrive a moment after the window came forward."""
    s = screen()
    s.win.is_active, s.win.looked_at = lambda: True, 0.0
    s.win.on_return()
    clock.after(0.1)
    assert s.win.waiting and s.ran == [upd.STATUS_COMMAND]
    s.win.on_event(Event(app, "BUTTON_PRESS"))
    clock.after(1)
    assert s.win.waiting
    s.win.on_event(Event(app, "BUTTON_RELEASE"))
    clock.after(1)
    assert not s.win.waiting and s.ran == [upd.STATUS_COMMAND] * 2


def test_coming_back_builds_the_pages_again_only_when_something_changed(app, screen, monkeypatch):
    s = screen()
    before = dict(s.win.page_content)
    s.come_back()
    assert s.win.page_content == before and s.ran == [upd.STATUS_COMMAND] * 2                            # but it asks whether an update came
    s.finish()
    assert s.win.page_content == before
    monkeypatch.setattr(app, "root_files", lambda: ("another snapshot",))
    s.come_back()
    assert not any(s.win.page_content[n] is before[n] for n in before)


@pytest.mark.parametrize("kinds, waits", [(["BUTTON_PRESS"], True), (["BUTTON_PRESS", "BUTTON_RELEASE"], False), (["TOUCH_BEGIN"], True), (["TOUCH_BEGIN", "TOUCH_UPDATE"], True), (["TOUCH_BEGIN", "TOUCH_END"], False),
                                          (["TOUCH_BEGIN", "TOUCH_CANCEL"], False), (["KEY_PRESS"], False), (["SCROLL"], False), (["BUTTON_PRESS", "MOTION_NOTIFY"], True)])
def test_what_waits_for_a_hand(app, screen, clock, kinds, waits):
    s, done = screen(), []
    for k in kinds:
        assert s.win.on_event(Event(app, k, held=True)) is False                                          # every event goes on to its button
    s.win.when_quiet("x", lambda: done.append(1))
    assert done == []
    clock.after(0.5)
    assert done == ([] if waits else [1])
    s.win.on_event(Event(app, "MOTION_NOTIFY"))                                                            # the window was moved with the mouse: the desktop got the release
    clock.after(0.5)
    assert done == [1] and not s.win.looking


def test_a_finger_that_scrolls_for_a_minute_is_a_hand_at_work(app, screen, clock):
    s, done = screen(), []
    s.win.hears(Event(app, "TOUCH_BEGIN"))
    s.win.when_quiet("x", lambda: done.append(1))
    for _ in range(3):
        clock.after(25)
        s.win.hears(Event(app, "TOUCH_UPDATE"))
    assert done == []
    clock.after(31)                                                                                        # no word of it anymore
    assert done == [1]


def test_a_mouse_that_only_moves_keeps_nothing_waiting(app, screen, clock):
    s, done = screen(), []
    s.win.on_event(Event(app, "MOTION_NOTIFY"))
    s.win.on_event(Event(app, "ENTER_NOTIFY"))
    s.win.when_quiet("x", lambda: done.append(1))
    assert done == [1] and not clock.later


def test_what_waits_is_done_once_in_its_order_and_an_error_stops_nothing(app, screen, clock):
    s, done = screen(), []

    def broken():
        raise RuntimeError("surprise")
    s.win.on_event(Event(app, "KEY_PRESS"))
    s.win.when_quiet("a", lambda: done.append("old a"))
    s.win.when_quiet("b", broken)
    s.win.when_quiet("c", lambda: done.append("c"))
    s.win.when_quiet("a", lambda: done.append("a"))
    assert len(clock.later) == 1                                                                           # one look for all of them
    with pytest.raises(RuntimeError):
        clock.after(1)
    s.win.when_quiet("d", lambda: done.append("d"))
    assert done == ["a"] and len(clock.later) == 1                                                          # the error went its way, and the next look comes all the same
    clock.after(1)
    assert done == ["a", "c", "d"] and not s.win.waiting and not clock.later


def test_what_waits_happens_once_right_before_a_picture(app, screen, clock, monkeypatch):
    """Between two pictures the old page is still on the screen, and a press goes to it. A window that shows none, because it is minimized, waits for none."""
    s, done = screen(), []
    monkeypatch.setattr(s.win, "get_mapped", lambda: True)
    s.win.pictures = []
    s.win.when_quiet("x", lambda: done.append(1))
    assert done == [] and len(s.win.pictures) == 1
    s.win.draws()
    assert done == [1] and s.win.pictures == []
    monkeypatch.setattr(s.win, "get_mapped", lambda: False)
    s.win.when_quiet("x", lambda: done.append(2))
    assert done == [1, 2] and s.win.pictures == []


@pytest.mark.parametrize("what, begin, alone", [
    ("updates", lambda s: s.finish(doc=DOC | {"updating": True}), False), ("library", lambda s: s.win.library_known(), False), ("return", lambda s: s.win.on_return(), True), ("watch", lambda s: s.win.watch(), True),
    ("attest", lambda s: s.finish(0), False), ("check", lambda s: s.finish(0), False), ("check", lambda s: s.finish(1), True)],
    ids=["what updates do", "the games", "coming back", "a page that is no longer true", "an attestation", "a check", "a check that didn't work"])
def test_each_thing_that_changes_a_page_waits_for_the_hand(app, screen, clock, monkeypatch, what, begin, alone, request):
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    s = screen()
    monkeypatch.setattr(s.win, "get_mapped", lambda: True)
    case = request.node.callspec.id
    if case == "what updates do":
        s.win.read_updates()
    elif case == "the games":
        s.win.library_read = types.SimpleNamespace(answer=lambda _s: (None, "a note"), running=lambda: False)
    elif case == "an attestation":
        monkeypatch.setattr(s.win, "action_state", lambda _aid: types.SimpleNamespace(enabled=True, command=["x"], reason=""))
        s.win.on_attest()
    elif what == "check":
        s.win.on_refresh()
        s.running.pop(0)                                                                                   # it also asks what updates do
    before = s.win.page_content["updates"]
    s.win.hears(Event(app, "BUTTON_PRESS"))
    begin(s)
    clock.after(1)
    assert list(s.win.waiting) == [what] and s.win.waiting[what][1] is alone and s.win.page_content["updates"] is before and s.dialog is None
    s.win.hears(Event(app, "BUTTON_RELEASE"))
    clock.after(1)
    assert not s.win.waiting


def test_the_buttons_on_the_page_updates_work_with_the_answer_that_stands_there(app, screen, clock):
    """An update began while "Go back" was pressed: the press did nothing and said nothing."""
    s = screen()
    b = s.button("Go back to")
    s.win.read_updates()
    s.win.hears(Event(app, "BUTTON_PRESS"))
    s.finish(doc=DOC | {"updating": True, "back": BACK | {"possible": False, "why": "An update is running right now."}})
    s.win.hears(Event(app, "BUTTON_RELEASE"))
    b.handlers["clicked"](b)
    assert s.dialog is not None and s.dialog.said()[0].startswith("Go back")
    s.dialog.answer("cancel")
    clock.after(1)
    assert "An update is running right now." in s.text() and s.button("Go back to") is None


def test_buttons_work_again_also_when_the_new_result_cannot_be_read(app, screen, measured, monkeypatch):
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    measured.now = "met"
    s = screen("--page", "overview")
    s.win.on_refresh()
    assert not s.win.refresh_btn.sensitive
    monkeypatch.setattr(app, "gather", lambda *_a, **_k: (_ for _ in ()).throw(OSError(24, "Too many open files")))
    with pytest.raises(OSError):
        s.finish(0)
    assert s.win.refresh_btn.sensitive and not s.win.checking


def test_an_hour_behind_a_game_counts_as_an_hour(app, screen, clock, monkeypatch):
    """The window looks after itself every ten seconds, also behind a game. That is not somebody coming back: then the updates and the games are read again, once."""
    s, now, games = screen(), [time.time()], []
    monkeypatch.setattr(app.time, "time", lambda: now[0])
    monkeypatch.setattr(s.win, "get_mapped", lambda: True)
    monkeypatch.setattr(s.win, "read_library", lambda: games.append(1))
    s.win.is_active = lambda: False
    for _ in range(360):
        now[0] += 10
        clock.after(10)
        s.win.watch()
    assert s.ran == [upd.STATUS_COMMAND] and not games
    s.win.is_active = lambda: True
    s.win.comes_forward()
    clock.after(1)
    assert s.ran == [upd.STATUS_COMMAND] * 2 and games == [1]
    s.finish()
    s.win.comes_forward()
    clock.after(1)
    assert s.ran == [upd.STATUS_COMMAND] * 2 and games == [1]                                              # just looked


def test_who_comes_back_during_a_check_gets_the_updates_too(app, screen, clock, monkeypatch):
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    s, games = screen(), []
    monkeypatch.setattr(s.win, "read_library", lambda: games.append(1))
    s.win.on_refresh()
    s.finish()                                                                                             # what updates do; the check goes on
    s.win.is_active, s.win.looked_at = lambda: True, time.time() - 61
    ran = s.ran.count(upd.STATUS_COMMAND)
    s.win.comes_forward()
    clock.after(1)
    assert s.win.checking and s.ran.count(upd.STATUS_COMMAND) == ran + 1 and games == [1]


def test_only_a_page_in_view_moves(app):
    """The waiting shape of a page that nobody has opened kept the window drawing 60 times a second, for hours, also behind a game."""
    b = app.bone(20, 20)
    classes = lambda: [(n, a[0]) for n, a in b.calls if n.endswith("css_class")]                           # noqa: E731
    assert classes() == [("add_css_class", "tgos-bone")]
    b.handlers["map"](b)
    b.handlers["unmap"](b)
    assert classes()[1:] == [("add_css_class", "tgos-moves"), ("remove_css_class", "tgos-moves")]
    rules = dict(re.findall(r"^(\S+) \{(.*)\}$", app.CSS, re.M))
    assert "animation" in rules[".tgos-moves"] and [k for k, v in rules.items() if "infinite" in v] == [".tgos-moves"]


def test_a_scroll_right_after_a_new_page_is_not_taken_back(app, screen, clock):
    s = screen()
    place = s.win.pages["updates"].get_vadjustment()
    place.value = 340.0
    s.win.hands.last = None
    s.win.go_back_to({"updates": 300.0}, clock.now)
    assert place.value == 300.0
    place.value = 340.0
    clock.now += 0.02
    s.win.hears(Event(app, "SCROLL"))
    s.win.go_back_to({"updates": 300.0}, clock.now - 0.02)
    assert place.value == 340.0


def test_an_open_question_holds_back_only_what_could_ask_too(app, screen, clock):
    s, done = screen(), []
    s.click("Go back to")
    s.win.when_quiet("x", lambda: done.append("alone"), alone=True)
    s.win.when_quiet("y", lambda: done.append("page"))
    clock.after(60)
    assert done == ["page"]
    s.dialog.answer("cancel")
    clock.after(0.05)
    assert done == ["page", "alone"]


def test_a_check_that_asks_for_no_password_leaves_the_other_buttons_alone(app, screen, measured, monkeypatch):
    """It starts by itself when somebody comes back: every other button turned gray under the press."""
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    measured.now = "General mode"
    s = screen("--page", "overview")
    protected, = [b for b in s.win.page_content["overview"].buttons() if "Protected" in b.props["label"]]
    s.win.on_refresh(interactive=False)
    assert s.win.checking and not s.win.busy and protected.sensitive and not s.win.refresh_btn.sensitive
    s.win.on_refresh()
    s.win.on_attest()
    assert len(s.running) == 1                                                                             # one check at a time, and no attestation beside it
    protected.handlers["clicked"](protected)
    s.dialog.answer("restart")
    assert s.win.busy and s.win.doing == "mode-protected" and len(s.running) == 2
    s.finish(0)                                                                                            # the check ends first
    assert not s.win.checking and s.win.busy and s.win.doing == "mode-protected"                           # ... and the other work goes on
    s.finish(1)
    assert not s.win.busy


def test_a_check_with_a_question_for_the_password_is_alone(app, screen, measured, monkeypatch):
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: False)
    measured.now = "General mode"
    s = screen("--page", "overview")
    protected, = [b for b in s.win.page_content["overview"].buttons() if "Protected" in b.props["label"]]
    s.win.on_refresh()
    assert s.win.checking and s.win.busy and not protected.sensitive
    s.finish(1)
    assert not s.win.checking and not s.win.busy and protected.sensitive


def test_the_result_of_a_check_waits_for_a_press(app, screen, measured, clock, monkeypatch):
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    measured.now = "Secure Boot is off"
    s = screen("--page", "overview")
    before = s.win.page_content["overview"]
    s.win.on_refresh()
    s.win.on_event(Event(app, "BUTTON_PRESS"))
    measured.now = "met"
    s.finish(0)
    clock.after(2)
    assert s.win.checking and s.win.page_content["overview"] is before and not s.toasts
    s.win.on_event(Event(app, "BUTTON_RELEASE"))
    clock.after(0.5)
    assert not s.win.checking and "This PC meets the security requirements" in page(s) and s.toasts == ["This PC was checked again."]


def test_the_line_about_an_old_result_has_no_button_that_does_nothing(app, screen, measured, monkeypatch):
    """DB-36: "Check now" stood there while another action ran, and a press had no effect and no answer."""
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    measured.now, measured.age = "met", 4000

    def line(s):
        return [next(a[0] for n, a in reversed(s.win.stale_banner.calls) if n == call) for call in ("set_title", "set_button_label")]
    s = screen("--page", "updates")
    old = line(s)
    assert old[1] == "Check now" and "old" in old[0]
    s.win.set_busy(True, "back")
    assert line(s) == [old[0], ""]
    s.win.set_busy(False)
    assert line(s) == old
    s.win.on_refresh()
    assert line(s) == ["Checking this PC now. It takes a few seconds.", ""]


def test_the_age_goes_on_behind_an_open_question(app, screen, measured, monkeypatch):
    """DB-12: "Last checked 0 s ago" for as long as the question stood there."""
    measured.now = "General mode"
    s = screen("--page", "overview")
    monkeypatch.setattr(s.win, "get_mapped", lambda: True)
    b, = s.win.page_content["overview"].buttons()
    b.handlers["clicked"](b)
    monkeypatch.setattr(app.time, "time", lambda: s.win.model.source.generated_at + 600)
    s.win.watch()
    assert s.dialog is not None and [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1] == "Last checked 10 min ago."


def test_games_that_come_later_leave_the_age_as_it_is(app, screen, measured, monkeypatch):
    s = screen("--page", "overview")
    monkeypatch.setattr(app.time, "time", lambda: s.win.model.source.generated_at + 600)
    s.win.show_library()
    assert [a[0] for n, a in s.win.source_label.calls if n == "set_text"][-1] == "Last checked 10 min ago."


def test_switching_the_notices_says_so(screen, home):
    """DB-32"""
    s = screen("--page", "problems")
    for _ in range(2):
        b, = s.win.page_content["problems"].buttons()
        b.handlers["clicked"](b)
    assert s.toasts == ["Notices are off.", "Notices are on."]


# ---- commands on the page Updates and in messages (DB-05) -----------------------------------------------------------------------------------------
TOLD = {"trouble": "The last update didn't work, because a package that you added doesn't fit it. In Terminal, remove it with `sudo rpm-ostree uninstall NAME`, then run `ujust update`."}


def test_a_command_on_the_page_updates_can_be_copied_and_is_explained(app, screen):
    held = "the tested versions of the desktop image, on hold"
    for doc in (TOLD, {"skipped": ["0.9.1 (failed to start)"], "skipped_list": "damaged", "take": "sudo bootc upgrade"}, {"skipped_list": "unreadable"}, {"follows": held}):
        for view in ("simple", "advanced"):
            s = screen("--page", "updates", "--view", view, **doc)
            text = with_open_rows(s, "updates")
            assert "`" not in text, text
            shown = [a[0] for w in labels(s.win.page_content["updates"]) for n, a in w.calls if n == "set_markup"]
            assert not re.search(r"(?:ujust|sudo) ", text) or any("<tt>" in t for t in shown), text
            assert ("How to do it" in text) is (view == "simple" and "Terminal" in " ".join(shown)), text


def test_a_command_in_a_message_stands_there_without_its_marks(app, screen):
    s = screen()
    s.win.alert("Not restarted", "It didn't restart (`systemd-inhibit --list` shows <why> & more).")
    calls = [(n, a[0]) for n, a in s.dialog.calls if n.startswith("set_body")]
    assert calls == [("set_body", "It didn&#x27;t restart (<tt>systemd-inhibit --list</tt> shows &lt;why&gt; &amp; more)."), ("set_body_use_markup", True)]
    s.dialog.answer("ok")
    s.win.alert("Not restarted", "a < b")
    assert not [n for n, _a in s.dialog.calls if n.startswith("set_body")]                                  # plain text as it is


# ---- pages that are drawn without a stop (E-981) ----------------------------------------------------------------------------------------------------
@pytest.fixture
def one_by_one(app, monkeypatch, measured):
    """A window as it is, without Screen's shortcuts; `idle` holds what GLib would do next."""
    idle = []
    monkeypatch.setattr(app.DashboardWindow, "run_command", lambda *a: None)
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: idle.append(lambda: fn(*a)), raising=False)
    monkeypatch.setattr(app.GLib, "timeout_add_seconds", lambda *a: 1, raising=False)

    def make(*argv):
        win = app.DashboardWindow(Thing(), dash_main.parse_args(["--no-auto-refresh", "--no-library", *argv]))
        return win, idle
    return make


def test_the_page_in_view_comes_first_and_the_others_one_by_one(app, one_by_one):
    win, idle = one_by_one("--view", "advanced")
    assert list(win.page_content) == ["overview"] and win.unbuilt == ["checks", "games", "updates", "problems", "attestation"]
    steps = 0
    while idle:
        idle.pop(0)()
        steps += 1
        assert len(win.page_content) <= 1 + steps
    assert not win.unbuilt and len(win.page_content) == 6
    win.reload()
    assert win.unbuilt[0] == "checks"
    before = win.page_content["attestation"]
    win.stack.set_visible_child_name("attestation")                                                        # opened before its turn: never an old state
    assert win.page_content["attestation"] is not before and "attestation" not in win.unbuilt


def test_games_that_come_late_stop_the_window_no_longer_than_one_page_does(app, one_by_one):
    win, idle = one_by_one("--view", "advanced")
    while idle:
        idle.pop(0)()
    before = dict(win.page_content)
    win.games_drawn = None
    win.show_library()
    assert [n for n in before if win.page_content[n] is not before[n]] == ["overview"] and win.unbuilt == ["games"]
    while idle:
        idle.pop(0)()
    assert [n for n in before if win.page_content[n] is not before[n]] == ["overview", "games"]
    other = next(n for n in before if n not in ("overview", "games"))
    win.unbuilt = [other]                                             # a page whose turn had not come yet when the games came
    win.show_library()
    assert sorted(win.unbuilt) == sorted((other, "games"))


def test_the_long_list_of_games_comes_in_steps(app, one_by_one, monkeypatch):
    later = []
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, fn, *a: later.append(fn) or 1, raising=False)
    win, _idle = one_by_one("--view", "advanced", "--page", "games")

    def count():
        return sum(type(w).__name__ == "ExpanderRow" for w in labels(win.page_content["games"]))
    all_games = len(win.model.games.items)
    assert count() == app.AT_ONCE < all_games
    g, = [w for w in labels(win.page_content["games"]) if "map" in w.handlers]
    g.get_root = lambda: win
    later.clear()
    g.handlers["map"](g)
    assert later.pop()() is False
    step = later.pop()
    while step():
        pass
    assert count() == all_games
    win.pages["games"].place.value = 900.0                                                                 # somebody reads further down: no list that grows under them
    win.games_drawn = None
    win.render_page("games")
    assert count() == all_games


def test_a_list_that_was_replaced_grows_no_more(app, one_by_one, monkeypatch):
    later = []
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, fn, *a: later.append(fn) or 1, raising=False)
    win, _idle = one_by_one("--view", "advanced", "--page", "games")
    g, = [w for w in labels(win.page_content["games"]) if "map" in w.handlers]
    later.clear()
    g.handlers["map"](g)
    later.pop()()
    n = len(g.children)
    assert later.pop()() is False and len(g.children) == n                                                 # the stand-in's get_root says: nowhere


def test_the_page_games_stays_as_it_is_while_it_says_the_same(app, screen, measured):
    s = screen("--page", "games", "--view", "advanced")
    before = s.win.page_content["games"]
    s.win.reload()
    assert s.win.page_content["games"] is before
    measured.now = "Secure Boot is off"
    s.win.reload()
    assert s.win.page_content["games"] is not before and page(s, "games") == page(screen("--page", "games", "--view", "advanced"), "games")
    for on in (False, True):
        s.win.view_switch.set_active(on)
        assert page(s, "games") == page(screen("--page", "games", "--view", "advanced" if on else "simple"), "games")


# --- the switch for the notice at the login (DB-02) ---------------------------------------------------------------------------------------
@pytest.fixture
def logins(app, screen, home, monkeypatch):
    """The window with root's result `found` about this PC (or a file's), and its switch for the notice at the login."""
    real = app.gather

    def make(found="fail", source="helper", view="simple"):
        def gather(*a, **k):
            inp = real(*a, **k)
            inp.status, inp.status_source = {"verdict": {"state": "met" if found == "met" else "not_met", "failing": ["SB-1"]}, "checks": []}, source
            return inp
        monkeypatch.setattr(app, "gather", gather)
        s = screen("--page", "overview", "--view", view)
        rows = [w for w in labels(s.win.page_content["overview"]) if type(w).__name__ == "SwitchRow"]
        return s, rows[0] if rows else None
    return make


def pressed(row, on):
    row.get_active = lambda: on
    row.handlers["notify::active"]()


def is_on(row):
    return [a[0] for n, a in row.calls if n == "set_active"][-1]


@pytest.mark.parametrize("view", ["simple", "advanced"])
def test_the_notice_at_the_login_has_a_switch_where_its_reason_stands(app, logins, home, view):
    s, row = logins(view=view)
    entry = home / ".config/autostart/org.tgos.LoginNotice.desktop"
    assert is_on(row) and row.props["title"] == "Tell me at login" and not entry.exists()
    pressed(row, False)
    assert "Hidden=true" in entry.read_text() and s.toasts == ["No more notice at login."]
    s, row = logins("met", view=view)                                     # it stays for whoever has switched it off
    assert not is_on(row)
    pressed(row, True)
    assert not entry.exists() and s.toasts == ["You'll get the notice at login."]


def test_who_gets_no_notice_at_the_login_sees_no_switch(logins):
    assert logins("met")[1] is None and logins(source="file")[1] is None and logins(source="testing")[1] is None and logins()[1] is not None


def test_a_switch_that_could_not_be_saved_goes_back_and_says_so(app, logins, home, monkeypatch):
    s, row = logins()

    def full(*_a):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(app.notice, "set_login_notice", full)
    row.calls.clear()
    pressed(row, False)
    assert s.toasts == ["Couldn't save the setting: No space left on device"] and is_on(row) is True
    assert [n for n, _a in row.calls if n != "get_active"] == ["handler_block", "set_active", "handler_unblock"]                 # GTK tells of this change too: without the block it went round for good


def test_a_page_that_is_built_again_does_not_run_after_the_keyboard(app, screen, measured, monkeypatch):
    """GTK's stack hands the keyboard to the first thing on the new page, and GTK's scrolled page follows the keyboard: it went to its top and came back, for everybody to see (E-981)."""
    s = screen("--page", "overview")
    happens, idle = [], []
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: idle.append(lambda: fn(*a)), raising=False)
    s.win.pages["overview"].get_child().set_scroll_to_focus = lambda on: happens.append(f"follows: {on}")
    s.win.set_focus = lambda w: happens.append(f"the keyboard: {w}")
    s.win.holders["overview"].set_visible_child = lambda _c: happens.append("the new page")
    s.win.focus_again = lambda _page, _way, _marks: happens.append("the keyboard is back")
    s.win.way_to_focus = lambda _page: [(0, "Button Check now")]
    s.win.render_page("overview")
    assert happens == ["follows: False", "the keyboard: None", "the new page", "the keyboard is back"]
    [f() for f in idle]
    assert happens[4:] == ["follows: True"]
    s.win.way_to_focus = lambda _page: None                        # the keyboard is somewhere else, on the search for a program's name for example: it stays there
    s.win.render_page("overview")
    assert "the keyboard: None" not in happens[5:]


# --- what a second review found (E-985) -----------------------------------------------------------------------------------------------------

class Part(Thing):
    """A widget that knows where it is, and takes the keyboard."""
    def __init__(self, kind, says="", *parts):
        super().__init__(label=says)
        self.kind, self.says, self.parent, self.children, self.took = kind, says, None, list(parts), []
        for p in parts:
            p.parent = self

    def get_parent(self):
        return self.parent

    def get_text(self):
        return self.says

    def get_selection_bounds(self):
        return (True, 3, 9)

    def grab_focus(self):
        self.took.append("keyboard")

    def select_region(self, *marks):
        self.took.append(marks)


def test_the_keyboard_comes_back_to_the_same_thing_or_to_none(app, screen, monkeypatch):
    """A new line above, and Enter pressed another button than the one that somebody had chosen."""
    s = screen()
    monkeypatch.setattr(s.win, "said_on", lambda w: f"{w.kind} {w.says}")

    def made(*rows):
        return Part("Box", "", Part("Box", "", *[Part("Button", r) for r in rows]))
    old, same, other, shorter = made("Copy", "Restart now"), made("New", "Restart now"), made("Restart now", "Go back"), made("Copy")
    chosen = old.children[0].children[1]
    monkeypatch.setattr(s.win, "get_focus", lambda: chosen)
    way = s.win.way_to_focus(old)
    assert way == [(0, "Box "), (1, "Button Restart now")] and s.win.way_to_focus(same) is None                      # the keyboard is not on that page
    for p in (same, other, shorter):
        s.win.focus_again(p, way)
    assert [b.took for p in (same, other, shorter) for b in p.children[0].children] == [[], ["keyboard"], [], [], []]


def test_marked_words_stay_marked(app, screen, monkeypatch):
    """Somebody marks a command to copy it, and a new result takes the mark away."""
    s = screen()
    label = type("Label", (Part,), {})
    monkeypatch.setattr(app.Gtk, "Label", label)
    monkeypatch.setattr(s.win, "said_on", lambda w: w.kind)
    old, same, other = (Part("Box", "", label("Label", t)) for t in ("ujust tgos-status", "ujust tgos-status", "ujust update"))
    monkeypatch.setattr(s.win, "get_focus", lambda: old.children[0])
    way, marks = s.win.way_to_focus(old), s.win.marked_text()
    assert marks == ("ujust tgos-status", 3, 9)
    for p in (same, other):
        s.win.focus_again(p, way, marks)
    assert same.children[0].took == ["keyboard", (3, 9)] and other.children[0].took == ["keyboard", (0, 0)]          # GTK marks all of a text that gets the keyboard


def test_a_page_that_is_built_again_asks_for_the_mark_and_the_place(app, screen, clock, monkeypatch):
    s = screen()
    idle, back = [], []
    monkeypatch.setattr(app.GLib, "idle_add", lambda fn, *a: idle.append((fn, a)), raising=False)
    monkeypatch.setattr(s.win, "marked_text", lambda: ("a", 1, 2))
    monkeypatch.setattr(s.win, "focus_again", lambda *a: back.append(a[2]))
    place = s.win.pages["updates"].get_vadjustment()
    place.value = 300.0
    s.win.render_page("updates")
    assert back == [("a", 1, 2)]
    clock.now += 0.01
    place.value = 340.0
    s.win.hears(Event(app, "SCROLL"))                                                                      # between the new page and its first picture
    for fn, a in idle:
        fn(*a)
    assert place.value == 340.0


def test_after_work_that_failed_the_keyboard_is_at_the_button_that_began_it(app, screen, measured, monkeypatch):
    """The button was gray meanwhile, and a gray button loses the keyboard."""
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    measured.now = "Secure Boot is off"
    s = screen("--page", "overview")
    way, back, header = [(0, "Button Check now")], [], []
    monkeypatch.setattr(s.win, "way_to_focus", lambda page: way if page is s.win.page_content["overview"] else None)
    monkeypatch.setattr(s.win, "focus_again", lambda page, where, *_: back.append((page, where)))
    monkeypatch.setattr(s.win.refresh_btn, "grab_focus", lambda: header.append(1), raising=False)
    s.win.on_refresh()
    s.finish(1)
    assert back == [(s.win.page_content["overview"], way)] and header == [1]                               # the stand-in's keyboard is nowhere, so the button above gets it
    s.dialog.answer("close")
    s.win.set_busy(True, "back")
    s.win.set_busy(False)
    assert len(back) == 2 and header == [1, 1]


def test_the_old_page_goes_when_the_new_one_stands_and_no_button_on_it_is_held(app, screen, clock, monkeypatch):
    s = screen()
    holder = s.win.holders["updates"]
    s.win.render_page("updates")
    assert holder.children == [s.win.page_content["updates"]]                                              # "Animation speed: Instant": at once
    moving = [True]
    holder.get_transition_running = lambda: moving[0]
    s.win.render_page("updates")
    s.win.tidy(holder)
    assert len(holder.children) == 2
    s.win.hears(Event(app, "BUTTON_PRESS"))
    moving[0] = False
    s.win.tidy(holder)
    clock.after(5)
    assert len(holder.children) == 2
    s.win.hears(Event(app, "BUTTON_RELEASE"))
    clock.after(1)
    assert holder.children == [s.win.page_content["updates"]]


def test_the_mouse_that_rests_finds_the_new_page_after_its_first_picture(app, screen, monkeypatch):
    """GTK looks below the mouse only when the screen asks for a picture, and on a page that stands still nothing asks: the next press went to the old page."""
    s, asked = screen(), []
    c = types.SimpleNamespace(connect=lambda name, fn: asked.append(name) or setattr(c, "fn", fn) or 7, disconnect=lambda n: asked.append(n), request_phase=lambda p: asked.append(str(p)))
    monkeypatch.setattr(s.win, "get_frame_clock", lambda: c, raising=False)
    s.win.render_page("updates")
    assert asked == ["after-paint"]
    c.fn(c)
    assert asked == ["after-paint", 7, "FrameClockPhase.FLUSH_EVENTS"]


def test_a_press_in_the_moment_in_which_the_page_is_built_again_reaches_the_new_page(app, screen, monkeypatch):
    """GTK goes on sending presses to the old page, until what lies below the mouse is taken off the screen."""
    s = screen()
    c = types.SimpleNamespace(connect=lambda name, fn: setattr(c, "fn", fn) or 7, disconnect=lambda n: None, request_phase=lambda p: None)
    monkeypatch.setattr(s.win, "get_frame_clock", lambda: c, raising=False)
    monkeypatch.setattr(s.win, "get_mapped", lambda: True, raising=False)
    old, glass = s.win.page_content["updates"], s.win.glass
    old.get_parent = old.get_mapped = lambda: True                                                         # it fades out
    s.win.render_page("checks")
    assert not glass.get_can_target()                                                                      # another page: what lies below the mouse stays
    c.fn(c)
    glass.calls.clear()
    s.win.render_page("updates")
    assert glass.get_can_target() and old.calls.count(("set_child_visible", (False,))) == 0                # the new page has no place yet
    c.fn(c)
    for w in (old, glass):
        assert [a for n, a in w.calls if n == "set_child_visible"] == [(False,), (True,)]
    assert not glass.get_can_target()
    s.win.render_page("updates")
    assert glass.get_can_target()
    s.win.hears(Event(app, "MOTION_NOTIFY"))                                                               # no picture came: nothing may lie over the page for longer
    assert not glass.get_can_target()


def test_an_open_question_asks_for_no_pictures(app, screen, clock, monkeypatch):
    """It can stay open for hours. What waits for its end asked for twenty pictures in each second."""
    s, asked, done = screen(), [], []
    monkeypatch.setattr(s.win, "get_mapped", lambda: True)
    picture = s.win.add_tick_callback
    monkeypatch.setattr(s.win, "add_tick_callback", lambda fn: asked.append(1) or picture(fn))
    s.win.alert("Something", "is open")
    s.win.when_quiet("another question", lambda: done.append("question"), alone=True)
    asked.clear()
    for _ in range(100):
        clock.after(0.05)
    assert not asked and not done
    s.win.when_quiet("new", lambda: done.append("page"))                                                   # that can change behind the question
    clock.after(0.05)
    assert done == ["page"]
    s.win.hears(Event(app, "BUTTON_PRESS"))
    asked.clear()
    s.dialog.answer("close")
    for _ in range(100):
        clock.after(0.05)
    assert not asked and done == ["page"]                                                                  # nor a hand that holds a button
    s.win.hears(Event(app, "BUTTON_RELEASE"))
    clock.after(1)
    clock.after(1)
    assert done == ["page", "question"] and not s.win.looking and not [1 for ms, _fn in clock.later if ms == app.QUIET_AGAIN]


def test_the_window_stops_looking_when_nothing_waits_any_more(app, screen, clock):
    """Behind an open question it went on looking for its end, twenty times a second, for something that was gone."""
    s = screen()
    s.win.alert("Something", "is open")
    s.win.when_quiet("another question", lambda: None, alone=True)
    s.win.waiting.clear()
    clock.after(0.05)
    assert not s.win.looking and not [1 for ms, _fn in clock.later if ms == app.QUIET_AGAIN]


@pytest.mark.parametrize("name", ["overview", "checks"])
def test_a_check_that_was_opened_stays_open_when_a_new_result_comes(app, screen, measured, name):
    s = screen("--page", name, "--view", "advanced")

    def rows():
        return [w for w in labels(s.win.page_content[name]) if type(w).__name__ == "ExpanderRow" and "Technical result: " in " ".join(w.text())]
    assert len(rows()) > 1 and not any(w.expanded for w in rows())
    rows()[1].set_expanded(True)
    s.win.reload()
    assert [w.expanded for w in rows()] == [n == 1 for n in range(len(rows()))]
    other = "checks" if name == "overview" else "overview"
    assert not any(w.expanded for w in labels(s.win.page_content[other]) if type(w).__name__ == "ExpanderRow")


def test_the_page_problems_is_built_once_when_it_comes_into_view(app, one_by_one, monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path))
    win, idle = one_by_one("--view", "advanced")
    drawn, render = [], win.render_page
    monkeypatch.setattr(win, "render_page", lambda n, *a: drawn.append(n) or render(n, *a))
    idle.clear()
    win.show_page("problems")
    while idle:
        idle.pop(0)()
    assert drawn == ["problems"]
    win.show_page("overview")
    while idle:
        idle.pop(0)()
    win.show_page("problems")                                                                              # it is there already, and is read again
    while idle:
        idle.pop(0)()
    assert drawn == ["problems", "problems"]


def test_a_click_on_a_notice_draws_no_page_under_a_press(app, screen, home, clock):
    save(home, 1, "Game 1 closed")
    s = screen("--page", "problems")
    save(home, 2, "Game 2 closed")
    s.win.hears(Event(app, "BUTTON_PRESS"))
    s.win.show_page("problems")
    assert "Game 2 closed" not in problems_text(s)
    s.win.hears(Event(app, "BUTTON_RELEASE"))
    clock.after(1)
    assert "Game 2 closed" in problems_text(s)


@pytest.mark.parametrize("view", ["simple", "advanced"])
def test_games_that_come_late_come_onto_both_pages(app, screen, measured, view):
    s = screen("--page", "overview", "--view", view)
    before = dict(s.win.page_content)
    s.win.games_drawn = None
    s.win.show_library()
    assert [n for n in before if s.win.page_content[n] is not before[n]] == ["overview", "games"]


def test_what_a_check_says_is_text_and_no_markup(app, monkeypatch):
    for row in (app.action_row("a <b> & c", "d <e>"), app.details_row("a <b> & c", "d <e>")):
        assert row.text() == ["a <b> & c", "d <e>"]
    shown = []
    monkeypatch.setattr(app.Adw.Toast, "new", lambda t: shown.append(t) or Thing(), raising=False)
    app.DashboardWindow.toast(types.SimpleNamespace(toasts=Thing()), "No room for <x> & y")
    assert shown == ["No room for &lt;x&gt; &amp; y"]


def test_the_pages_nobody_sees_wait_for_the_hand_and_have_the_age_of_now(app, one_by_one, clock, monkeypatch):
    win, idle = one_by_one("--view", "advanced")
    ages = []
    monkeypatch.setattr(win, "ages_now", lambda: ages.append(len(win.page_content)))
    win.hears(Event(app, "BUTTON_PRESS"))
    while idle:
        idle.pop(0)()
    assert list(win.page_content) == ["overview"] and list(win.waiting) == ["the other pages"]
    win.hears(Event(app, "BUTTON_RELEASE"))
    clock.after(1)
    assert list(win.page_content) == ["overview", "checks"] and ages == [2]


def test_of_two_new_states_only_the_later_one_is_drawn(app, screen, clock):
    """The first thing that waited can ask for the second one again, with something newer."""
    s, done = screen(), []
    s.win.hears(Event(app, "KEY_PRESS"))

    def first():
        done.append("first")
        s.win.when_quiet("b", lambda: done.append("newer b"))
    s.win.when_quiet("a", first)
    s.win.when_quiet("b", lambda: done.append("old b"))
    clock.after(1)
    clock.after(1)
    assert done == ["first", "newer b"]


def test_a_look_that_waited_does_nothing_while_a_check_runs(app, screen, measured, clock, monkeypatch):
    monkeypatch.setattr(app.act, "unit_startable", lambda _unit: True)
    s = screen("--page", "overview")
    monkeypatch.setattr(app, "root_files", lambda: ("another snapshot",))
    monkeypatch.setattr(s.win, "get_mapped", lambda: True)
    before = s.win.page_content["overview"]
    s.win.hears(Event(app, "BUTTON_PRESS"))
    s.win.watch()
    s.win.on_refresh()                                                                                     # the press was on "Check now"
    s.win.hears(Event(app, "BUTTON_RELEASE"))
    clock.after(1)
    assert not s.win.waiting and s.win.checking and s.win.page_content["overview"] is before
    s.finish(0)
    clock.after(1)
    assert not s.win.checking and s.win.page_content["overview"] is not before


def test_a_page_that_changed_by_itself_is_no_look_of_a_person(app, screen, monkeypatch):
    """A new result behind a game, and whoever came back a second later saw no word of the update that had come."""
    s = screen()
    s.win.looked_at = then = time.time() - 4000
    monkeypatch.setattr(app, "root_files", lambda: ("another snapshot",))
    before = s.win.page_content["updates"]
    s.win.make_true()
    assert s.win.page_content["updates"] is not before and s.win.looked_at == then


def test_buttons_work_again_also_when_the_result_of_an_attestation_cannot_be_read(app, screen, measured, monkeypatch):
    s = screen("--page", "overview", "--view", "advanced")
    monkeypatch.setattr(s.win, "action_state", lambda _aid: types.SimpleNamespace(enabled=True, command=["x"], reason=""))
    s.win.on_attest()
    assert not s.win.refresh_btn.sensitive
    monkeypatch.setattr(app, "gather", lambda *_a, **_k: (_ for _ in ()).throw(OSError(24, "Too many open files")))
    with pytest.raises(OSError):
        s.finish(0)
    assert s.win.refresh_btn.sensitive and not s.win.busy


def test_a_row_that_is_gone_leaves_the_memory(app, screen):
    """A row whose own handler held it stayed until Python looked for such circles, with 124 games in it."""
    import gc
    import weakref
    s = screen()
    filled = []
    gc.collect()
    gc.disable()
    try:
        row = app.Adw.ExpanderRow()
        s.win.keep_open(row, "game")
        s.win.fill_when_opened(row, lambda r: filled.append(type(r).__name__))
        row.set_expanded(True)
        assert filled == ["ExpanderRow"] and "game" in s.win.opened
        gone = weakref.ref(row)
        del row
        assert gone() is None
    finally:
        gc.enable()


@pytest.mark.parametrize("state", ["met", "Secure Boot is off", "General mode", None])
@pytest.mark.parametrize("view", ["simple", "advanced"])
def test_no_page_shows_the_marks_of_a_command(app, screen, measured, state, view):
    measured.now = state
    s = screen("--page", "overview", "--view", view)
    assert [t for n in s.win.page_content for t in with_open_rows(s, n).split(" | ") if "`" in t and not t.startswith("Technical result: ")] == []          # those are the words of `tgos status`


def test_a_question_takes_a_yes_only_after_a_moment(app, screen, clock, monkeypatch):
    """"Restart now?" opens by itself when the way back is done. Its button lay where somebody was about to press something else, and the PC restarted with unsaved work open."""
    s = screen()
    s.click("Go back to")

    def takes_a_yes():
        return [args[1] for n, args in s.dialog.calls if n == "set_response_enabled" and args[0] == "yes"][-1]
    assert not takes_a_yes()
    wait, = [(ms, fn) for ms, fn in clock.later if ms != app.QUIET_AGAIN]
    assert wait[0] >= 500 and not wait[1]() and takes_a_yes()                                          # once, and longer than a double click
    s.dialog.answer("yes")
    s.win.hears(Event(app, "BUTTON_PRESS"))
    s.finish(0)
    assert s.dialog is None                                                                                # not under a press
    s.win.hears(Event(app, "BUTTON_RELEASE"))
    s.win.alert("Something else", "is open")
    clock.after(1)
    assert s.dialog.said()[0] == "Something else"
    s.dialog.answer("close")
    clock.after(1)
    assert s.dialog.said()[0] == "Restart now?" and not takes_a_yes()


@pytest.mark.parametrize("modern", [True, False])
def test_the_question_about_the_mode_takes_a_yes_only_after_a_moment(app, screen, measured, monkeypatch, modern):
    later = []
    monkeypatch.setattr(app.GLib, "timeout_add", lambda ms, fn, *a: later.append((ms, fn)) or 7, raising=False)
    measured.now = "General mode"
    s = screen("--page", "overview")
    if not modern:
        monkeypatch.setattr(app, "Adw", types.SimpleNamespace(MessageDialog=types.SimpleNamespace(new=lambda window, *said: setattr(window, "open", app.Adw.made) or app.Adw.made), made=Thing(), ResponseAppearance=app.Adw.ResponseAppearance))
    later.clear()
    s.win.on_mode("protected")
    (ms, fn), = later
    assert [a for n, a in s.dialog.calls if n == "set_response_enabled"] == [("restart", False)] and ms == app.NOT_YET
    fn()
    assert [a for n, a in s.dialog.calls if n == "set_response_enabled"][-1] == ("restart", True)


@pytest.mark.parametrize("problems, says", [((), "No games are installed yet."), (("/run/media/anna/Games: the library is named by Steam but not there",), "not everything could be read")])
def test_no_games_is_said_only_when_everything_was_read(problems, says):
    from tgos import games
    from tgos.dashboard import model
    lib = games.Library(roots=["~/.local/share/Steam"], folders=["~/.local/share/Steam"], problems=list(problems))
    view, _ = model.build_library(types.SimpleNamespace(library=lib), [], "protected")
    assert says in view.message and (says == view.message) is not bool(problems)
