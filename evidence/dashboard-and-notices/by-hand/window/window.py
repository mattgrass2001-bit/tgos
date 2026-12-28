"""The dashboard's real window with made-up results, and real clicks and keys (XTest). One case for each run:

    sudo OUT=/tmp/pictures bash tools/base-window.sh /srv/base evidence/dashboard-and-notices/by-hand/window/window.py CASE [WORDS]

    click SECONDS                 another window lies in front; the first click on "Restart now" on a page that was made SECONDS ago (DB-07)
    games simple|advanced         a row is opened while the window's own check still runs (UI-18)
    problems                      "Turn these notices off" at the end of a long page Problems (DB-32)
    about                         root writes a new result while a question is open (DB-12)
    letters SIZE WIDTH VIEW       what is cut or doesn't fit with such letters (UI-52, DB-25)
    login VIEW met|not            the switch "Tell me at login" (DB-02)
"""
import ctypes
import json
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO / "src"))
import gi  # noqa: E402

for name, version in (("Gtk", "4.0"), ("Adw", "1"), ("GdkX11", "4.0")):
    gi.require_version(name, version)
from gi.repository import Adw, GdkX11, Gio, GLib, Gtk  # noqa: E402, F401

from tgos import problems  # noqa: E402
from tgos.dashboard import __main__ as program  # noqa: E402
from tgos.dashboard import app as A  # noqa: E402
from tgos.dashboard import sources, updates  # noqa: E402
from tgos.dashboard.actions import CommandResult  # noqa: E402

BEGAN = time.monotonic()
UPDATES = {"format": updates.STATUS_FORMAT, "source_error": "", "error": "", "running": "TGOS 0.9.0", "follows": "the tested versions of the desktop image",
           "loaded": {"version": "TGOS 0.9.1", "same": False, "follows": "x"}, "next": None, "updating": False, "skipped_list": "read", "skipped": [], "daily": "Daily update: on.",
           "back": {"possible": False, "why": "TGOS 0.9.1 is loaded for the next start."}}


def say(*words):
    print(f"[{time.monotonic() - BEGAN:6.2f}]", *words, flush=True)


# ---- the mouse ---------------------------------------------------------------------------------------------------------------------------------------
X, XT = ctypes.CDLL("libX11.so.6"), ctypes.CDLL("libXtst.so.6")
X.XOpenDisplay.restype = ctypes.c_void_p
X.XDefaultRootWindow.argtypes, X.XDefaultRootWindow.restype = [ctypes.c_void_p], ctypes.c_ulong
X.XTranslateCoordinates.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_int, ctypes.c_int] + [ctypes.c_void_p] * 3
X.XFlush.argtypes = [ctypes.c_void_p]
XT.XTestFakeButtonEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]
XT.XTestFakeMotionEvent.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_ulong]
SCREEN = X.XOpenDisplay(None)


def later(seconds, what, *args):
    GLib.timeout_add(int(seconds * 1000), lambda: (what(*args), False)[1])


def button(down):
    XT.XTestFakeButtonEvent(SCREEN, 1, down, 0)
    X.XFlush(SCREEN)


def press(widget):
    XT.XTestFakeMotionEvent(SCREEN, -1, *middle(widget), 0)
    X.XFlush(SCREEN)
    later(0.05, button, 1)
    later(0.14, button, 0)


def middle(w):
    win = w.get_root()
    _ok, r = w.compute_bounds(win)
    dx, dy = win.get_surface_transform()
    x, y, child = ctypes.c_int(), ctypes.c_int(), ctypes.c_ulong()
    X.XTranslateCoordinates(SCREEN, win.get_surface().get_xid(), X.XDefaultRootWindow(SCREEN), int(r.get_x() + r.get_width() / 2 + dx), int(r.get_y() + r.get_height() / 2 + dy),
                            ctypes.byref(x), ctypes.byref(y), ctypes.byref(child))
    return x.value, y.value


# ---- what is in the window ---------------------------------------------------------------------------------------------------------------------------
def inside(w):
    c = w.get_first_child()
    while c:
        yield c
        yield from inside(c)
        c = c.get_next_sibling()


def words(w):
    return " ".join(x.get_text() for x in inside(w) if isinstance(x, Gtk.Label))


def find(root, start):
    return next((w for w in inside(root) if isinstance(w, Gtk.Button) and w.get_mapped() and (w.get_label() or words(w)).startswith(start)), None)


def focus(win):
    f = win.get_focus()
    return f"{type(f).__name__} {(words(f) or (f.get_label() if isinstance(f, Gtk.Button) else ''))[:40]!r}" if f else None


# ---- made-up results ---------------------------------------------------------------------------------------------------------------------------------
class Made:
    age, results, startable = 5, 0, False
    status = json.loads((REPO / "tests/fixtures/status-dash-fc45-protected-attested.json").read_text())


def gather(*a, **k):
    k.pop("status_override", None)
    inp = REAL(None, *a[1:], **k)
    inp.status = dict(Made.status, meta={**(Made.status.get("meta") or {}), "format": "tgos-status-snapshot/1", "generated_at": time.time() - Made.age, "boot_id": sources.local_boot_id()})
    inp.status_source, inp.status_path, inp.status_error = "helper", "/run/tgos/status.json", ""
    return inp


def run_command(_win, argv, done):
    say("command:", " ".join(map(str, argv))[:90])

    def end():
        if argv == updates.STATUS_COMMAND:
            done(CommandResult(argv, 0, json.dumps(UPDATES), ""))
            return
        if argv[-1].endswith("status"):
            Made.age = 0
            Made.results += 1
        done(CommandResult(argv, 0, "", ""))
    later(0.15 if argv == updates.STATUS_COMMAND else 3, end)


REAL, A.gather = A.gather, gather
A.root_files = lambda: (Made.results, None, None, None)
A.act.unit_startable = lambda *a: Made.startable
A.DashboardWindow.run_command = run_command


def use(argv, then, size=(1000, 800), end=30):
    app = A.DashboardApp(program.parse_args(["--size", f"{size[0]}x{size[1]}", "--no-library", *argv]))
    app.connect_after("activate", lambda *_: later(1.2, then, app.win, app))
    later(end, app.quit)
    app.run([])


# ---- the cases ---------------------------------------------------------------------------------------------------------------------------------------
def click(seconds):
    def go(win, app):
        b = find(win.page_content["updates"], "Restart now")
        front = Gtk.Window(application=app, title="another program", default_width=400, default_height=300, child=Gtk.Label(label="another program"))
        front.present()

        def first():
            win.built_at -= int(seconds)
            win.looked_at = win.built_at
            Made.age += int(seconds)
            say("in front before the click:", win.is_active(), "| the page is", seconds, "s old")
            press(b)

        def look():
            d = win.get_visible_dialog()
            say("the question that the click opened:", d.get_heading() if d else None)
        later(1, first)
        later(2.2, look)
        later(3, app.quit)
    use(["--page", "updates"], go)


def games(view):
    Made.age, Made.startable = 90000, True                     # old, so the window has it checked by itself

    def go(win, app):
        rows = [r for r in inside(win.page_content["games"]) if isinstance(r, Adw.ExpanderRow) and r.get_mapped()]
        press(rows[3 if win.advanced else 0])

        def look(when):
            opened = [r.get_title() for r in inside(win.page_content["games"]) if isinstance(r, Adw.ExpanderRow) and r.get_expanded()]
            say(when, "| checking:", win.checking, "| open rows:", opened, "| the keyboard is on", focus(win))
        later(1, look, "pressed")
        later(5, look, "later")
        later(6, app.quit)
    use(["--page", "games", "--view", view], go)


def reports():
    for i in range(14):
        when = time.time() - 3600 * i - 60
        problems.save(problems.Problem(id=problems.make_id("game", when), kind="game_quit", time=problems.utc(when), title=f"Game {i} crashed", summary="It closed by itself. " * 6), problems.user_dir(Path.home()))

    def go(win, app):
        place, moved = win.pages["problems"].get_vadjustment(), []
        place.connect("value-changed", lambda *_: moved.append(round(place.get_value())))

        def look(when):
            say(when, "| scrolled to", round(place.get_value()), "| on the way:", moved, "| the button is at", middle(win.notices_btn), win.notices_btn.get_label(), "| the keyboard is on", focus(win))
            moved.clear()
        win.notices_btn.grab_focus()                           # scrolls to it
        for at in (1, 2.5):
            later(at - 0.3, look, "before")
            later(at, lambda: press(win.notices_btn))
            later(at + 0.8, look, "pressed")
        later(4, app.quit)
    use(["--page", "problems"], go)


def about():
    def go(win, app):
        def look(when):
            say(when, "| a question is open:", win.dialog_open(), "|", win.source_label.get_text(), "| the page was made", round(time.time() - win.built_at), "s ago")

        def newer():
            Made.age, Made.results = 0, Made.results + 1
            say("root wrote a new result")
        win.on_about()
        look("opened")
        later(2, newer)
        later(11, look, "still open")
        later(12, lambda: win.get_visible_dialog().close())
        later(13, look, "closed")
        later(14, app.quit)
    use(["--page", "overview"], go)


def letters(size, width, view):
    Gtk.init()
    Gtk.Settings.get_default().set_property("gtk-font-name", f"Noto Sans {size}")

    def go(win, app):
        def one(names):
            if not names:
                app.quit()
                return
            win.show_page(names[0])

            def look():
                h = win.pages[names[0]].get_hadjustment()
                cut = [x.get_text() for x in inside(win) if isinstance(x, Gtk.Label) and x.get_mapped() and x.get_layout().is_ellipsized()]
                say(names[0], "| the window:", win.get_width(), "needs at least:", win.measure(Gtk.Orientation.HORIZONTAL, -1)[0], "| to scroll sideways:", round(h.get_upper() - h.get_page_size()),
                    "| the pages' names:", "at the top" if win.header.get_show_title() else "below", "| cut:", cut)
                one(names[1:])
            later(0.5, look)
        one(win.shown())
    use(["--view", view], go, size=(int(width), 700))


def login(view, state):
    if state == "not":
        check = next(c for c in Made.status["checks"] if c["id"].startswith("SB-1"))
        check["status"], Made.status["verdict"]["state"], Made.status["verdict"]["failing"] = "fail", "not_met", [check["id"]]

    def go(win, app):
        folder = Path.home() / ".config/autostart"
        row = next((x for x in inside(win.page_content["overview"]) if isinstance(x, Adw.SwitchRow)), None)

        def look(when):
            say(when, "| on:", row.get_active(), "| files:", {p.name: p.read_text() for p in folder.glob("*")} if folder.exists() else {})
            win.capture(win, Path(f"/out/login-{view}-{when}.png"))
        if row is None:
            say("no switch")
            app.quit()
            return
        look("opened")
        row.grab_focus()
        later(0.7, press, row)
        later(1.5, look, "off")
        later(2, press, row)
        later(2.8, look, "on")
        later(3, app.quit)
    use(["--page", "overview", "--view", view], go)


CASES = {"click": click, "games": games, "problems": reports, "about": about, "letters": letters, "login": login}
if __name__ == "__main__":
    if sys.argv[1:2] == [] or sys.argv[1] not in CASES:
        sys.exit(__doc__)
    CASES[sys.argv[1]](*sys.argv[2:])
