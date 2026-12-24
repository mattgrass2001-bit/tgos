# Sent once to every installer that run.py starts: what its other commands use.
import json
import time

from gi.repository import AnacondaWidgets, Gdk, GLib, Gtk


def walk(w):
    yield w
    if isinstance(w, Gtk.Container):
        inside = []
        w.forall(inside.append)
        for x in inside:
            yield from walk(x)


def tops():
    return [w for w in Gtk.Window.list_toplevels() if w.get_visible() and w.get_mapped()]


def main():
    return next(w for w in Gtk.Window.list_toplevels() if type(w).__name__ == "MainWindow")


def page():
    return next(x for x in walk(main()) if isinstance(x, Gtk.Stack)).get_visible_child()


def plain(text):
    return (text or "").replace("_", "")


def press(*names):
    """Presses the button of that name in the window at the front."""
    windows = sorted(tops(), key=lambda w: type(w).__name__ == "MainWindow")
    for w in windows:
        for x in walk(w if w is not main() else page()):
            if isinstance(x, (Gtk.Button, Gtk.ToolButton)) and x.get_mapped() and (plain(x.get_label()) in names or Gtk.Buildable.get_name(x) in names):
                if not x.get_sensitive():
                    return "off"
                x.emit("clicked")
                return "pressed"
    return "none"


def spoke(name):
    return main().current_action._spokes[name]


def enter(name):
    s = spoke(name).selector
    if not s.get_sensitive():
        return "off"
    s.grab_focus()
    s.emit("button-press-event", Gdk.Event.new(Gdk.EventType.BUTTON_PRESS))
    return "entered"


def pick(*names):
    """Chooses exactly these disks on the page about disks, as a click on each does."""
    s = spoke("StorageSpoke")
    for card in s.local_overviews + s.advanced_overviews:
        card.set_chosen(card.get_property("name") in names)
    s._update_disk_list()
    s._update_summary()
    return s._selected_disks


def part(name):
    """By the name in Anaconda's own files: first in a question, then on the page that is shown."""
    return next(x for w in sorted(tops(), key=lambda w: w is main()) for x in walk(w if w is not main() else page()) if Gtk.Buildable.get_name(x) == name)


def texts(everything=False):
    """All that can be read in the windows, or with everything=True also what is hidden."""
    return [x.get_text() for w in tops() for x in walk(w if type(w).__name__ != "MainWindow" else page()) if isinstance(x, Gtk.Label) and (everything or x.get_mapped()) and x.get_text().strip()]


print("ready")


def ask(what):
    """Runs what opens a question. A question has its own loop inside and comes back only when it is closed, so this doesn't wait for it."""
    GLib.idle_add(lambda: (what(), False)[1])


def close():
    """Closes the question at the front, as Escape does."""
    for w in tops():
        if isinstance(w, Gtk.Dialog):
            w.response(Gtk.ResponseType.CANCEL)
            return "closed"
    return "no question"


def leave():
    """Done, until the main page is there. A page with a warning wants it twice."""
    for _ in range(3):
        if isinstance(page(), AnacondaWidgets.HubWindow):
            return "main page"
        press("Done")
        settle(.35)
    return "still " + type(page()).__name__


def settle(seconds):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        Gtk.main_iteration_do(False)
        time.sleep(.002)


def wait_for_hub():
    for _ in range(40):
        settle(.1)
        if isinstance(page(), AnacondaWidgets.HubWindow):
            return


def fill(**fields):
    for name, text in fields.items():
        part(name).set_text(text)
        settle(.05)


def main_error(text):
    from pyanaconda.ui.gui import ErrorDialog
    d = ErrorDialog(None)
    d.refresh(text)
    with main().enlightbox(d.window):
        d.run()
    d.window.destroy()


def to_progress(fraction, words):
    """The page of the installation, without one."""
    from pyanaconda.ui.gui.spokes.installation_progress import ProgressSpoke
    hub = main().current_action
    globals()["INSTALLING"] = p = ProgressSpoke(hub.data, hub.storage, hub.payload)
    p.initialize()
    main().setCurrentAction(p)
    p._progressBar.set_fraction(fraction)
    p._progressLabel.set_text(words)


def finished():
    p = INSTALLING
    p._spinner.stop()
    p._spinner.hide()
    p._progressNotebook.set_current_page(1)
    p.window.set_may_continue(True)
    p.window.get_quit_button().hide()


def check():
    """What is wrong on the page that can be seen without eyes: words that are cut or lie outside their window."""
    out = []
    for w in tops():
        ow, oh = w.get_allocated_width(), w.get_allocated_height()
        for x in walk(w if type(w).__name__ != "MainWindow" else page()):
            if not (x.get_mapped() and isinstance(x, (Gtk.Label, Gtk.Button, Gtk.Entry))):
                continue
            a = x.get_allocation()
            at = x.translate_coordinates(w, 0, 0)
            what = f"{type(x).__name__} {Gtk.Buildable.get_name(x) or x.get_name()} {(x.get_text() if not isinstance(x, Gtk.Button) else plain(x.get_label()) or '')[:50]!r}"
            if at and (at[0] < 0 or at[1] < 0 or at[0] + a.width > ow or at[1] + a.height > oh):
                out.append(f"OUTSIDE {what} {at} {a.width}x{a.height}")
            if isinstance(x, Gtk.Label) and x.get_text().strip():
                if x.get_layout().is_ellipsized():
                    out.append(f"CUT {what}")
                need = x.get_layout().get_pixel_size()
                if need[0] > a.width + 1 or need[1] > a.height + 1:
                    out.append(f"NO ROOM {what} needs {need[0]}x{need[1]}, has {a.width}x{a.height}")
    return out
