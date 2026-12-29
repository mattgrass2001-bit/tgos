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
    return "none: still the main page" if isinstance(page(), AnacondaWidgets.HubWindow) else "entered"


def pick(*names):
    """Chooses exactly these disks on the page about disks, as a click on each does."""
    s = spoke("StorageSpoke")
    for card in s.local_overviews + s.advanced_overviews:
        card.set_chosen(card.get_property("name") in names)
    s._update_disk_list()
    s._update_summary()
    for card in (c for c in s.local_overviews if c.get_chosen()):       # nobody can click on what is out of view
        at = card.get_allocation()
        card.get_ancestor(Gtk.ScrolledWindow).get_hadjustment().clamp_page(at.x, at.x + at.width)
    return s._selected_disks


def pick_partition(name, too=False):
    """Chooses one that is on the disk already, on the page for dividing it by hand. TOO: with Ctrl, in addition to the one before."""
    one = next(x for x in walk(page()) if type(x).__name__ == "MountPointSelector" and x.device_name == name)
    click = Gdk.Event.new(Gdk.EventType.BUTTON_PRESS)
    click.button.button = 1
    click.button.state = Gdk.ModifierType.CONTROL_MASK if too else 0
    one.emit("button-press-event", click)
    return one.device_name


def part(name):
    """By the name in Anaconda's own files: first in a question, then on the page that is shown."""
    return next(x for w in sorted(tops(), key=lambda w: w is main()) for x in walk(w if w is not main() else page()) if Gtk.Buildable.get_name(x) == name)


def texts():
    """All that can be read on the page and in the question before it, as JSON."""
    return json.dumps([x.get_text() for w in tops() for x in walk(w if w is not main() else page()) if isinstance(x, Gtk.Label) and x.get_mapped() and x.get_text().strip()])


print("ready")


def soon(what):
    """Runs what takes a moment, without waiting for it: a question has its own loop inside and comes back only when it is closed."""
    global SOON
    SOON = "none: it has not come back"

    def now():
        global SOON
        SOON = what()
    GLib.idle_add(now)


def ask(what):
    """Runs what opens a question."""
    soon(what)


def asked():
    """Whether the question of the last ask() is there. The one after an error in the installer is a window of its own kind."""
    return "a question" if any(w is not main() for w in tops()) else f"none: no question, {SOON}"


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


def disk_errors():
    """The question behind "See why" with four of Anaconda's own errors at once: their lines wrap."""
    from pyanaconda.ui.gui.spokes.lib.detailederror import DetailedErrorDialog
    from pyanaconda.core.i18n import _
    d = DetailedErrorDialog(None, buttons=["_Quit", "_Cancel", _("_Change It")], label=_("The following errors were encountered when checking your storage configuration.  You can modify your storage layout or quit the installer."))
    errors = ["You have not defined a root partition (/), which is required for installation of TGOS to continue.",
              "No valid boot loader target device found. See below for details.",
              "For a UEFI installation, you must include an EFI System Partition on a GPT-formatted disk, mounted at /boot/efi.",
              "Your / partition must be on one of the file systems that TGOS supports, and it may not be on a device that another system uses."]
    with main().enlightbox(d.window):
        d.refresh("\n".join(errors))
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


def hidden(box):
    """What lies outside a part that scrolls, and must not: lines of an error, a column of a table in a question, a check box."""
    down, across, inside = box.get_vadjustment(), box.get_hadjustment(), box.get_child()
    name = Gtk.Buildable.get_name(box)
    if isinstance(inside, Gtk.TextView) and name != "tracebackScrolledWindow" and not inside.get_editable() and down.get_upper() > down.get_page_size() + 1:
        yield f"LINES HIDDEN in {name}: {down.get_page_size():.0f} of {down.get_upper():.0f}"
    if isinstance(inside, Gtk.TreeView) and box.get_toplevel() is not main() and across.get_upper() > across.get_page_size() + 1:
        yield f"COLUMN HIDDEN in {name}: {across.get_page_size():.0f} of {across.get_upper():.0f}"
    for x in walk(box):
        if main().get_allocated_height() > 700 and isinstance(x, Gtk.CheckButton) and not isinstance(x, Gtk.RadioButton) and x.get_mapped() and x.get_ancestor(Gtk.ScrolledWindow) is box:
            at = x.translate_coordinates(box, 0, 0)
            if at and at[1] + x.get_allocated_height() > box.get_allocated_height() + 1:
                yield f"HIDDEN {plain(x.get_label())!r} at {at[1]}+{x.get_allocated_height()} of {box.get_allocated_height()}"
    cards = [x for x in walk(box) if isinstance(x, AnacondaWidgets.DiskOverview) and x.get_mapped() and x.get_ancestor(Gtk.ScrolledWindow) is box]
    if any(x.get_chosen() for x in cards) and not any(x.get_chosen() and 0 <= x.translate_coordinates(box, 0, 0)[0] <= box.get_allocated_width() - x.get_allocated_width() for x in cards):
        yield "NO CHOSEN DISK in view"
    if any(x.get_allocated_width() > 280 for x in cards):       # 200, or more for the last line in another language: 259 in French
        yield f"DISKS too wide: {[x.get_allocated_width() for x in cards]}"


SMALL_WORDS = set("a an and as at but by for from in into of on or the to with".split())


def titled(words):
    """Whether the words of a button begin with capital letters, as everywhere in TGOS."""
    return all(w[0].isupper() or not w[0].isalpha() or i and w in SMALL_WORDS or w == "iSCSI" for i, w in enumerate(words.split()))


def foreign(x):
    """A picture with colors of its own that is not the look's: Anaconda's are drawn for a white page. One that ends in -symbolic takes the color of the text."""
    names = [x.get_icon_name(at) for at in (Gtk.EntryIconPosition.PRIMARY, Gtk.EntryIconPosition.SECONDARY)] if isinstance(x, Gtk.Entry) else [x.get_property("icon-name")]
    for name in filter(None, names):
        found = Gtk.IconTheme.get_default().lookup_icon(name, 16, 0)
        if not found or not re.search("/TGOS/|-symbolic[.]", found.get_filename() or ""):
            yield f"NOT OUR SIGN {name} {found.get_filename() if found else 'nowhere'}"


def seen(x):
    """Whether it can really be seen: neither hidden nor made invisible by a style sheet."""
    return x.get_mapped() and x.get_opacity() > .5 and all(w.get_style_context().get_property("opacity", w.get_state_flags()) > .4 for w in (x, x.get_parent()) if w)


def untrue():
    """Where the look shows something else than what the installer knows: which disk is chosen, which entry is missing, which button goes on, that nothing is written yet."""
    p, marked = page(), []
    for x in walk(p):
        if isinstance(x, AnacondaWidgets.DiskOverview) and x.get_mapped() and x.get_style_context().has_class("tgos-chosen") != x.get_chosen():
            yield f"WRONG DISK: {x.get_property('name')} is {'' if x.get_chosen() else 'not '}chosen"
        if isinstance(x, AnacondaWidgets.SpokeSelector):
            marked += [x] if seen(x.tgos_needed) else []
            if seen(x.tgos_needed) != x.get_incomplete():
                yield f"WRONG SIGN at {x.get_property('title')}"
        if isinstance(x, Gtk.InfoBar) and x.get_ancestor(Gtk.Revealer).get_reveal_child() and not (seen(x) and any(seen(y) and y.get_text() for y in walk(x) if isinstance(y, Gtk.Label))):
            yield "MESSAGE HIDDEN"
    if isinstance(p, AnacondaWidgets.HubWindow) and bool(marked) != bool(main().current_action._incompleteSpokes):
        yield f"WRONG SIGNS: {len(marked)} of {[type(s).__name__ for s in main().current_action._incompleteSpokes]}"
    if hasattr(p, "tgos_line") and "INSTALLING" not in globals() and not (seen(p.tgos_line) and p.tgos_line.get_text()):
        yield "NOT SAID that nothing is written yet"
    if "INSTALLING" not in globals() and hasattr(p, "get_quit_button") and not seen(p.get_quit_button()):
        yield "NO WAY OUT"
    names = {Gtk.Buildable.get_name(x): x for x in walk(p)}
    if (here := names.get("local_untouched_label")) and spoke("StorageSpoke")._selected_disks and not seen(here):          # Anaconda says it from the first chosen one on
        yield "NOT SAID that other disks stay as they are"
    if here and any("MADEUP" not in (x.get_tooltip_text() or "") for x in walk(p) if isinstance(x, AnacondaWidgets.DiskOverview)):         # how inside.py names them
        yield "NO SERIAL NUMBER in a disk's tooltip"
    for w in (w for w in tops() if isinstance(w, Gtk.Dialog)):
        answers = [x for x in walk(w.get_action_area()) if isinstance(x, Gtk.Button) and x.get_visible()]
        main_ones = [x for x in walk(w) if isinstance(x, Gtk.Button) and any(x.get_style_context().has_class(c) for c in ("suggested-action", "destructive-action"))]
        if answers and main_ones != answers[-1:]:
            yield f"WRONG MAIN BUTTON: {[plain(x.get_label()) for x in main_ones]}"
        if (first := w.get_default_widget()) in answers and main_ones and first is not main_ones[0] and not main_ones[0].get_style_context().has_class("destructive-action"):
            yield f"ENTER PRESSES {plain(first.get_label())}, and another button is blue"
        for x in main_ones:
            word = plain(english(x.get_label() or "")).rpartition("\x04")[2]
            deletes = word.startswith("Delete") or Gtk.Buildable.get_name(w) == "confirm_delete_dialog"        # blivet-gui's, where it is called OK
            if "Cancel" in word or deletes != x.get_style_context().has_class("destructive-action"):
                yield f"WRONG COLOR of the button {word}"


def check():
    """What is wrong on the page that can be seen without eyes: words that are cut or lie outside their window, letters that no font has, and with the look what it shows wrongly, a button in small letters or
    a picture of another theme."""
    out = list(untrue()) if hasattr(main(), "tgos_look") else []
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
        for x in walk(w if w is not main() else page()) if hasattr(main(), "tgos_look") else ():
            if isinstance(x, Gtk.ScrolledWindow) and x.get_mapped():
                out += hidden(x)
            if isinstance(x, (Gtk.Image, Gtk.Entry)) and x.get_mapped():
                out += foreign(x)
            if isinstance(x, Gtk.Label) and x.get_mapped() and re.search(r"(color|foreground)=['\"](black|(dark )?gr[ae]y|red|green|blue)", x.get_label()):
                out.append(f"FEDORA'S COLOR in {x.get_text()!r}")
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
                if x.get_layout().is_ellipsized() and not any(x.get_text() in (y.get_tooltip_text() or "") for y in (x, x.get_ancestor(AnacondaWidgets.DiskOverview), x.get_ancestor(AnacondaWidgets.SpokeSelector)) if y):
                    out.append(f"CUT {what}")
                need = x.get_layout().get_pixel_size()
                if need[0] > a.width + 1 or need[1] > a.height + 1:
                    out.append(f"NO ROOM {what} needs {need[0]}x{need[1]}, has {a.width}x{a.height}")
    return out
