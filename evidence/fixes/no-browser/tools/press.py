"""Opens the dashboard's real window in the unpacked base, and presses a link with the mouse. A stand-in answers for tgos-failed-updates.
   press.py READY-FILE PAGE [options of the dashboard]     ROW=1: the first link in the subtitle of a row, not the first one on the page"""
import json, os, subprocess, sys
sys.path.insert(0, "/src")
import gi
gi.require_version("Gtk", "4.0"); gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, GLib, Gtk, Pango
from tgos.dashboard import app, updates as upd, __main__ as main
from tgos.dashboard.actions import CommandResult
ready, page = sys.argv[1:3]
DOC = {"format": upd.STATUS_FORMAT, "source_error": "", "error": "", "running": "TGOS 0.1.10", "follows": "the tested versions of the desktop image", "loaded": None, "next": None, "updating": False, "skipped_list": "read",
       "skipped": [], "daily": "Daily update: on.", "back": {"possible": False, "why": "This is the only version on this PC."}}
app.DashboardWindow.run_command = lambda win, argv, done: done(CommandResult(argv, 0, json.dumps(DOC), "")) if argv == upd.STATUS_COMMAND else None
say = lambda *a: print(*a, flush=True)
who = lambda scheme: getattr(Gio.AppInfo.get_default_for_uri_scheme(scheme), "get_id", lambda: None)()
say(f"GTK 4.{Gtk.get_minor_version()}, libadwaita 1.{Adw.get_minor_version()}; https opens with {who('https')}, appstream with {who('appstream')}")
a = app.DashboardApp(main.parse_args(["--no-auto-refresh", "--no-library", "--view", "simple", "--page", page, "--size", "900x800", *sys.argv[3:]]))
def walk(w):
    yield w
    c = w.get_first_child()
    while c is not None:
        yield from walk(c); c = c.get_next_sibling()
def link(win):
    return next(w for w in walk(win.page_content[page]) if w.get_mapped() and (isinstance(w, Gtk.LinkButton) if page == "updates" else isinstance(w, Gtk.Label) and "<a href" in w.get_label() and (not os.environ.get("ROW") or w.get_ancestor(Adw.ActionRow))))
def click():
    win = a.win; w = link(win); _ok, r = w.compute_bounds(win); x, y = r.get_x() + r.get_width() / 2, r.get_y() + r.get_height() / 2
    if isinstance(w, Gtk.Label):
        lay = w.get_layout(); t = lay.get_text(); p = lay.index_to_pos(len(t[:t.index("https://") + 12].encode())); lx, ly = w.get_layout_offsets()
        x, y = r.get_x() + lx + p.x / Pango.SCALE, r.get_y() + ly + (p.y + p.height / 2) / Pango.SCALE
    k = win.get_scale_factor(); g = subprocess.run(["xdotool", "search", "--name", "TGOS Security Dashboard", "getwindowgeometry", "--shell"], capture_output=True, text=True).stdout
    pos = dict(l.split("=") for l in g.split() if "=" in l); sx, sy = win.get_surface_transform()
    subprocess.run(["xdotool", "mousemove", str(int(int(pos["X"]) + (x + sx) * k)), str(int(int(pos["Y"]) + (y + sy) * k)), "click", "1"])
    say("pressed with the mouse:", type(w).__name__, *(["in the row", repr(row.get_title())] if (row := w.get_ancestor(Adw.ActionRow)) else []), w.get_uri() if page == "updates" else t[t.index("https://"):].split(")")[0].split()[0])
    return False
def seen():
    d = a.win.get_visible_dialog(); say("the window says:", d and [d.get_heading(), d.get_body(), d.get_extra_child().get_text()])
    say("other windows:", [n for n in subprocess.run("xdotool search --onlyvisible --name . getwindowname %@ | sort -u", shell=True, capture_output=True, text=True).stdout.splitlines() if not n.startswith(("TGOS Security", "Qt Selection", "xdg-desktop-portal"))]); open(ready, "w").close()
    if d: GLib.timeout_add(1500, press, d)
    GLib.timeout_add(int(os.environ.get("STAY") or 3500), a.quit); return False
def press(d):
    b = next(w for w in walk(d) if isinstance(w, Gtk.Button) and w.get_label() == "Get Firefox"); b.emit("clicked"); GLib.timeout_add(1200, after); return False
def after():
    d = a.win.get_visible_dialog(); say("after 'Get Firefox':", d and [d.get_heading(), d.get_body()], "| the program was started:", subprocess.run("pgrep -a bazaar; cat /tmp/browser.txt 2>/dev/null", shell=True, capture_output=True, text=True).stdout.strip()); return False
def scroll():
    win = a.win; _ok, r = link(win).compute_bounds(win.page_content[page]); win.pages[page].get_vadjustment().set_value(max(0, r.get_y() - 200)); GLib.timeout_add(800, click); GLib.timeout_add(int(os.environ.get("SEEN") or 2600), seen); return False
GLib.timeout_add(4000, scroll)
a.run([])
say("a browser was started with:", open("/tmp/browser.txt").read().strip() if os.path.exists("/tmp/browser.txt") else None)
