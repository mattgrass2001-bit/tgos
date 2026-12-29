# Sent once to every installer that run.py starts: what its other commands use.
import json
import os
import re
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


def english(text):
    """The words of Anaconda's source behind a translated text."""
    import gettext
    try:
        words = gettext.translation("anaconda", languages=[os.environ.get("LANGUAGE") or os.environ["LANG"]])
    except (OSError, KeyError):
        return text
    return next((k if isinstance(k, str) else k[0] for k, v in words._catalog.items() if v == text), text)


def press(*names):
    """Presses the button of that name in the window at the front."""
    windows = sorted(tops(), key=lambda w: type(w).__name__ == "MainWindow")
    for w in windows:
        for x in walk(w if w is not main() else page()):
            if isinstance(x, (Gtk.Button, Gtk.ToolButton)) and x.get_mapped() and (plain(x.get_label()) in names or plain(english(x.get_label())).rpartition("\x04")[2] in names or Gtk.Buildable.get_name(x) in names):
                if not x.get_sensitive():
                    return "off"
                x.emit("clicked")
                return "pressed"
    return "none"


def spoke(name):
    return main().current_action._spokes[name]


def enter(name):
    s = spoke(name).selector
    for _ in range(100):            # after the page about the disks the installer looks at them for a moment
        if s.get_sensitive():
            break
        settle(.1)
    else:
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


def texts():
    """All that can be read on the page and in the question before it, as JSON."""
    return json.dumps([x.get_text() for w in tops() for x in walk(w if w is not main() else page()) if isinstance(x, Gtk.Label) and x.get_mapped() and x.get_text().strip()])


print("ready")


def ask(what):
    """Runs what opens a question. A question has its own loop inside and comes back only when it is closed, so this doesn't wait for it."""
    GLib.idle_add(lambda: (what(), False)[1])


def question():
    """The one at the front."""
    grab = Gtk.grab_get_current()
    asked = [w for w in tops() if isinstance(w, Gtk.Dialog)]
    return next((w for w in asked if grab and grab.get_toplevel() is w), asked[0] if asked else None)


def close():
    """Closes the question at the front, as Cancel or Escape does. It goes only when the command that called this is over, and may lead back to the one before: tour.py asks until none is left."""
    if not (w := question()):
        return "none left"
    cancel = [x for x in walk(w) if isinstance(x, Gtk.Button) and x.get_mapped() and "Cancel" in (plain(x.get_label()), plain(english(x.get_label())).rpartition("\x04")[2])]
    cancel[0].clicked() if cancel else w.response(Gtk.ResponseType.CANCEL)
    return "closed"


def answer(which):
    """Gives the question at the front this response."""
    question().response(which)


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


def kernel_key(off=False):
    """TGOS's page after the installation, without one: about the blue screen, or with Secure Boot off about how to turn it on."""
    import sys
    spokes = next(m for m in list(sys.modules.values()) if hasattr(m, "KernelKeySpoke"))
    spokes.facts.key_is_queued, spokes.facts.secure_boot_off = lambda: not off, lambda: off
    hub = main().current_action
    globals()["KEY"] = p = spokes.KernelKeySpoke(hub.data, hub.storage, hub.payload)
    p.initialize()
    p.refresh()
    main().setCurrentAction(p)


def time_servers():
    from pyanaconda.modules.common.structures.timezone import TimeSourceData
    from pyanaconda.ui.gui.spokes.lib.ntp_dialog import NTPConfigDialog
    from pyanaconda.ntp import NTPServerStatusCache
    server = TimeSourceData()
    server.hostname = "2.fedora.pool.ntp.org"
    d = NTPConfigDialog(None, [server], NTPServerStatusCache())
    d.refresh()
    with main().enlightbox(d.window):
        d.run()
    d.window.destroy()


def keyboard():
    """A keyboard of the screen's own (mutter), so that a key takes the way that a real one takes."""
    from gi.repository import Gio
    bus = Gio.bus_get_sync(Gio.BusType.SESSION)
    name = "org.gnome.Mutter.RemoteDesktop"
    path = bus.call_sync(name, "/org/gnome/Mutter/RemoteDesktop", name, "CreateSession", None, None, 0, 3000, None).unpack()[0]
    bus.call_sync(name, path, name + ".Session", "Start", None, None, 0, 3000, None)
    return bus, path


def keys(*names, wait=.25):
    """Presses these keys one after the other, as a keyboard does. "Shift+Tab" is one name. Returns what has the focus then."""
    if "KB" not in globals():
        globals()["KB"] = keyboard()
    for one in names:
        syms = [Gdk.keyval_from_name(n) for n in one.split("+")]
        for sym, down in [(s, True) for s in syms] + [(s, False) for s in reversed(syms)]:
            KB[0].call_sync("org.gnome.Mutter.RemoteDesktop", KB[1], "org.gnome.Mutter.RemoteDesktop.Session", "NotifyKeyboardKeysym", GLib.Variant("(ub)", (sym, down)), None, 0, 3000, None)
            settle(.03)
        settle(wait)
    f = main().get_focus() if main().is_active() else next((w.get_focus() for w in tops() if w.is_active()), None)
    return type(f).__name__, Gtk.Buildable.get_name(f) if f else None, (plain(f.get_label()) if isinstance(f, Gtk.Button) else f.get_property("title") if isinstance(f, AnacondaWidgets.SpokeSelector) else "")


def until(label, key="Tab", most=30):
    """Presses the key until this has the focus."""
    for _ in range(most):
        now = keys(key, wait=.35)
        if label in now:
            return now
    return "never", now


SMALL_WORDS = set("a an and as at but by for from in into of on or the to with".split())


def titled(words):
    """Whether the words of a button begin with capital letters, as everywhere in TGOS."""
    return all(w[0].isupper() or not w[0].isalpha() or i and w in SMALL_WORDS or w == "iSCSI" for i, w in enumerate(words.split()))


def check():
    """What is wrong on the page that can be seen without eyes: words that are cut or lie outside their window, letters that no font has, and with the look a button in small letters."""
    out = []
    look = hasattr(main(), "tgos_look") and os.environ.get("LANG", "").startswith("en")
    for table in (x for w in tops() for x in walk(w if w is not main() else page()) if isinstance(x, Gtk.TreeView) and x.get_mapped() and x.get_model()):
        for text in {re.sub("<[^>]*>", "", v) for row in table.get_model() for v in row if isinstance(v, str)}:
            if table.create_pango_layout(text).get_unknown_glyphs_count():
                out.append(f"NO LETTERS for {text!r}")
    for w in tops():
        ow, oh = w.get_allocated_width(), w.get_allocated_height()
        screen = w.get_display().get_monitor(0).get_geometry()
        if w is main():         # it grows with its page, and a moment later
            ow, oh = max(ow, page().get_preferred_width()[0]), max(oh, page().get_preferred_height_for_width(screen.width)[0])
        if ow > screen.width or oh > screen.height:
            out.append(f"TOO LARGE {type(w).__name__} {ow}x{oh} on {screen.width}x{screen.height}")
        for x in walk(w if w is not main() else page()):
            if not (x.get_mapped() and isinstance(x, (Gtk.Label, Gtk.Button, Gtk.Entry))):
                continue
            a = x.get_allocation()
            if a.x < 0 and a.width == a.height == 1 or x.get_ancestor(Gtk.TreeView):       # in a part that is folded up, or the head of a table that scrolls
                continue
            at = x.translate_coordinates(w, 0, 0)
            what = f"{type(x).__name__} {Gtk.Buildable.get_name(x) or x.get_name()} {(x.get_text() if not isinstance(x, Gtk.Button) else plain(x.get_label()) or '')[:50]!r}"
            if at and not x.get_ancestor(Gtk.ScrolledWindow) and (at[0] < 0 or at[1] < 0 or at[0] + a.width > ow or at[1] + a.height > oh):
                out.append(f"OUTSIDE {what} {at} {a.width}x{a.height}")
            if look and type(x) is Gtk.Button and x.get_label() and not x.get_use_stock() and not isinstance(x.get_parent(), Gtk.ComboBox) and not x.get_style_context().has_class("link") and not titled(plain(x.get_label())):
                out.append(f"SMALL LETTERS {what}")
            if isinstance(x, Gtk.Label) and x.get_text().strip():
                if x.get_layout().get_unknown_glyphs_count():
                    out.append(f"NO LETTERS for {what}")
                if x.get_layout().is_ellipsized():
                    out.append(f"CUT {what}")
                need = x.get_layout().get_pixel_size()
                if need[0] > a.width + 1 or need[1] > a.height + 1:
                    out.append(f"NO ROOM {what} needs {need[0]}x{need[1]}, has {a.width}x{a.height}")
    return out
