"""The page between "Reboot System" and the restart: the question of the blue screen, and the answers (see org_tgos_kernel_key/kernel_key.py).

The installation is finished and good when this page comes, so nothing here may spoil it: no request, no page; a fault in here, no page; nobody there, the PC restarts after a while.
With Secure Boot off no request is queued; then the page says instead how to turn Secure Boot on without locking TGOS out (E-137).
Anaconda 45.30 cannot skip the last page of its list (it looks for one more), so the page is always made and leaves by itself when there is nothing to say."""
import gi

try:
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
except ValueError as exc:   # an Anaconda without GTK 3: Anaconda catches only ImportError here, and then loses only this page (KI-52)
    raise ImportError(f"TGOS's kernel-key page needs GTK 3: {exc}") from exc

from gi.repository import Gdk, GLib, Gtk  # noqa: E402

from org_tgos_kernel_key import kernel_key as facts  # noqa: E402
from pyanaconda.anaconda_loggers import get_module_logger  # noqa: E402
from pyanaconda.flags import flags  # noqa: E402
from pyanaconda.ui.gui.hubs.summary import SummaryHub  # noqa: E402
from pyanaconda.ui.gui.spokes import StandaloneSpoke  # noqa: E402
from pyanaconda.ui.gui.utils import really_hide  # noqa: E402

__all__ = ["KernelKeySpoke"]
log = get_module_logger(__name__)

MINUTES = 30        # then the PC restarts by itself
SECONDS = 5         # so long the button is off: it is where "Reboot System" was, and a double click there would jump over this page

CSS = """
#tgos-kernel-key label {{ font-size: {px}px; }}
#tgos-kernel-key .big {{ font-size: {big}px; font-weight: bold; }}
#tgos-kernel-key .blue {{ background: #000098; border-radius: 6px; padding: {px}px; }}
#tgos-kernel-key .blue label {{ color: white; }}
#tgos-kernel-key .blue .head {{ color: #b8c4ff; }}
#tgos-kernel-key .answer {{ font-family: monospace; font-size: {big}px; font-weight: bold; }}
#tgos-kernel-key .blue .password {{ color: #ffe066; }}
#tgos-kernel-key .small {{ font-size: {small}px; }}
"""


class KernelKeySpoke(StandaloneSpoke):
    builderObjects = ["kernelKeyWindow"]
    mainWidgetName = "kernelKeyWindow"
    uiFile = "kernel_key.glade"
    focusWidgetName = "kernelKey-scroll"        # a page that is longer than its place scrolls, also with Page Down, and the button stays in sight
    # An installation with a kickstart file of one's own has nobody who reads: there the page is not in Anaconda's list at all. Anaconda
    # catches only ImportError while it loads the pages, so a flag that a later Anaconda renames must not stop it: then no page (KI-52).
    postForHub = None if getattr(flags, "automatedInstall", True) else SummaryHub
    priority = 100                              # after Anaconda's page with the progress bar and "Reboot System" (0)

    @staticmethod
    def get_screen_id():
        return "tgos-kernel-key"

    def apply(self):
        """Nothing to save."""

    def refresh(self):
        super().refresh()
        shown = None
        try:
            if facts.key_is_queued():
                self._fill()
                shown = "the question"
            elif facts.secure_boot_off():
                self._fill_off()
                shown = "Secure Boot is off"
        except Exception:  # pylint: disable=broad-except
            log.exception("TGOS: the page about the kernel key has a fault; going on without it")
            shown = None
        log.info("TGOS: page about the kernel key: %s", shown or "nothing to say")
        if shown:
            GLib.timeout_add_seconds(SECONDS, self._button_on)
            GLib.timeout_add_seconds(MINUTES * 60, self._leave)
        else:
            GLib.idle_add(self._leave)          # not from here: Anaconda takes the click only from the page that it shows

    def _button_on(self):
        self.window.set_may_continue(True)
        return GLib.SOURCE_REMOVE

    def _leave(self):
        self.window.set_may_continue(True)
        self.window.emit("continue-clicked")
        return GLib.SOURCE_REMOVE

    def _size(self):
        """How much of the screen the page has: with TGOS's look a card, else all of it. A fault in the look must not cost the page: without its password nobody gets past the blue screen."""
        try:
            return self.main_window.tgos_look.across_the_room()
        except Exception:  # pylint: disable=broad-except
            return self.main_window.get_size()

    def _start(self, title, size):
        """The page's frame: the one button, the title, and words large enough to read from a chair on every screen. SIZE: the letters' pixels on a screen of 1280x800. The page with more
        words has smaller ones, so that all of it is on the screen at once (KI-690). On a small screen it scrolls."""
        really_hide(self.window.get_quit_button())
        self.window.get_continue_button().set_label("_Restart Now")
        self.window.set_may_continue(False)
        self.window.set_property("window-name", title)
        width, height = self._size()
        px = max(13, round(size * min(width / 1280, height / 800)))
        style = Gtk.CssProvider()
        style.load_from_data(CSS.format(px=px, big=round(px * 1.35), small=round(px * 0.8)).encode())
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), style, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        page = self.builder.get_object("kernelKey-page")
        page.set_spacing(px)
        # Anaconda's window gives the page the whole width for a moment, before the bar at the left gets its place. The page is shorter then, and GTK would scroll back
        # from the last lines each time: so the page keeps the height that it has when somebody scrolls.
        self.builder.get_object("kernelKey-scroll").get_vadjustment().connect("value-changed", lambda *_: page.set_size_request(-1, page.get_allocated_height()))
        return page, px

    def _fill(self):
        page, px = self._start("One question after the restart", 22)
        page.pack_start(self._label("TGOS is installed. When the PC restarts, a blue screen asks whether it may trust the key that signs the TGOS kernel. "
                                    "TGOS starts only after these answers:"), False, False, 0)
        self._answers(page, px)
        page.pack_start(self._label("Write this down now, or take a photo of this screen.", "big"), False, False, 0)
        page.pack_end(self._label(f"If nobody presses the button, the PC restarts by itself after {MINUTES} minutes.", "small"), False, False, 0)
        page.show_all()

    def _fill_off(self):
        page, px = self._start(facts.OFF_TITLE, 16)
        page.pack_start(self._label("TGOS is installed. " + facts.OFF_INTRO), False, False, 0)
        for number, step in enumerate(facts.OFF_STEPS, 1):
            page.pack_start(self._label(f"{number}. {step}", "big" if number == 1 else ""), False, False, 0)
        self._answers(page, px)
        page.pack_start(self._label(facts.OFF_BITLOCKER), False, False, 0)
        page.pack_start(self._label("Write all of this down now, or take photos of the whole page.", "big"), False, False, 0)
        page.pack_end(self._label(f"If nobody presses the button, the PC restarts by itself after {MINUTES} minutes.", "small"), False, False, 0)
        page.show_all()

    def _answers(self, page, px):
        """The blue screen's questions and the answers, on blue."""
        steps = Gtk.Grid(column_spacing=px * 2, row_spacing=round(px * 0.6))
        steps.get_style_context().add_class("blue")
        steps.attach(self._label("The blue screen says", "head"), 1, 0, 1, 1)
        steps.attach(self._label("Your answer", "head"), 2, 0, 1, 1)
        for number, (says, answer) in enumerate(facts.STEPS, 1):
            steps.attach(self._label(str(number)), 0, number, 1, 1)
            steps.attach(self._label(says), 1, number, 1, 1)
            steps.attach(self._label(answer, "answer", "password" if answer == facts.PASSWORD else "answer"), 2, number, 1, 1)
        steps.foreach(lambda label: label.set_valign(Gtk.Align.BASELINE))
        page.pack_start(steps, False, False, 0)
        page.pack_start(self._label(facts.HOW), False, False, 0)

    @staticmethod
    def _label(text, *styles):
        label = Gtk.Label(label=text, xalign=0, wrap=True)
        for style in filter(None, styles):
            label.get_style_context().add_class(style)
        return label
