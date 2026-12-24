"""TGOS's look for the installer: every page is one card in the middle of the desktop's wallpaper, and pages fade instead of sliding.

This is no page. Anaconda loads every file in here before it shows its first page, and that is when the look is put on. The colors and sizes are in
pixmaps/tgos/look.css; here is only what a style sheet can't do: where the card sits, where a page's parts sit in it, and the words in capitals.
Nothing in here may stop an installation: whatever fails is written into the installer's log, and that page then looks as Fedora made it.
"""
import functools

from pyanaconda.anaconda_loggers import get_module_logger
from pyanaconda.core.i18n import _

__all__ = []
NOTHING_YET = "We won't touch your disks until you click 'Begin Installation'."        # Anaconda's own sentence, which it has in every language
log = get_module_logger(__name__)
CSS = "/usr/share/anaconda/pixmaps/tgos/look.css"
WIDTH, HEIGHT, EDGE = 1040, 720, 16     # the card, and what stays free around it on a small screen
FADE = 200                              # ms, from page to page
TICK = "tgos-chosen"
SIDE = .15                              # of the window's width: Anaconda keeps it free for Fedora's sidebar


def guarded(what):
    @functools.wraps(what)
    def run(*args):
        try:
            return what(*args)
        except Exception:  # pylint: disable=broad-except
            log.exception("TGOS: a part of the look failed; the installer goes on without it")
            return None
    return run


def walk(widget):
    yield widget
    if isinstance(widget, Gtk.Container):
        inside = []
        widget.forall(inside.append)
        for child in inside:
            yield from walk(child)


def named(window, name):
    return next((w for w in walk(window) if w.get_name() == name), None)


def capitals(text):
    """Whether a heading is in capitals only. Scripts without capitals are not."""
    return text == text.upper() != text.lower()


def sentence(text):
    return text[:1] + text[1:].lower() if capitals(text) else text


class Look:
    def __init__(self, main):
        self.main, self.card, self.size = main, None, None
        self.icons(Gtk.Settings.get_default())
        Gtk.Settings.get_default().connect("notify::gtk-icon-theme-name", self.icons)
        self.style(lambda css: css.load_from_path(CSS))
        self.stack = next(w for w in walk(main) if isinstance(w, Gtk.Stack))
        self.stack.set_transition_duration(FADE)
        self.stack.connect("notify::transition-type", self.fade)
        self.stack.connect("add", self.arrive)
        self.stack.connect("notify::visible-child", self.arrive)
        main.connect("size-allocate", self.place)
        # dialogs: every one is its own window
        GObject.add_emission_hook(Gtk.Window, "map", self.dialog)

    @staticmethod
    def style(load):
        css = Gtk.CssProvider()
        load(css)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 50)
        return css

    @staticmethod
    @guarded
    def icons(settings, *_):
        """Anaconda sets its own a little later. Ours ends in that one for what it lacks."""
        if settings.get_property("gtk-icon-theme-name") != "TGOS":
            settings.set_property("gtk-icon-theme-name", "TGOS")

    @guarded
    def fade(self, stack, _):
        if stack.get_transition_type() != Gtk.StackTransitionType.CROSSFADE:
            stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)

    @guarded
    def place(self, main, *_):
        size = main.get_allocated_width(), main.get_allocated_height()
        if size == self.size or min(size) < 2:
            return
        self.size, (w, h) = size, size
        x, y, side = max(EDGE, (w - WIDTH) // 2), max(EDGE, (h - HEIGHT) // 2), int(w * SIDE)
        old, self.card = self.card, self.style(lambda css: css.load_from_data((
            f"AnacondaStandaloneWindow > box.background, AnacondaHubWindow > box.background {{ margin: {y}px {x}px {y}px {x - side}px; }}\n"
            f"AnacondaSpokeWindow > box.background {{ margin: {y}px {x}px; }}").encode()))
        if old:
            Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), old)

    @guarded
    def arrive(self, stack, what):
        window = what if isinstance(what, Gtk.Widget) else stack.get_visible_child()
        if not window:
            return
        for part in (self.letters, self.top, self.hub, self.button, self.name, self.line, self.disks, self.progress):
            guarded(part)(window)

    @guarded
    def dialog(self, window, *_):
        if window is not self.main:
            self.letters(window)
        return True

    @staticmethod
    def letters(window):
        """Fedora's font and sizes are written into single labels, where a style sheet doesn't reach. A bold one gets a class instead."""
        for label in walk(window):
            if isinstance(label, Gtk.TreeView):
                for cell in (c for column in label.get_columns() for c in column.get_cells() if isinstance(c, Gtk.CellRendererText)):
                    cell.set_properties(font="Adwaita Sans 10", ypad=max(6, cell.get_property("ypad")))
            if not isinstance(label, Gtk.Label) or not (attributes := label.get_attributes()):
                continue
            keep, other = Pango.AttrList(), False
            for a in attributes.get_attributes():
                if a.klass.type == Pango.AttrType.FONT_DESC:
                    font = a.as_font_desc().desc
                    if font.get_weight() >= Pango.Weight.BOLD:
                        label.get_style_context().add_class("tgos-page" if font.get_size() >= 14 * Pango.SCALE else "tgos-head")
                elif a.klass.type == Pango.AttrType.FOREGROUND:
                    label.get_style_context().add_class("dim-label")
                elif a.klass.type not in (Pango.AttrType.STYLE, Pango.AttrType.SCALE, Pango.AttrType.UNDERLINE):
                    keep.insert(a.copy())
                    continue
                other = True
            if other:
                label.set_attributes(keep)

    @staticmethod
    def top(window):
        """The page's name with one quiet line below it; the keyboard's layout at the right. Every page's parts begin and end at the same two edges."""
        bar = named(window, "nav-box")
        if not bar:
            return
        named(bar, "anaconda-distro-label").hide()
        if hasattr(window, "tgos_line"):
            return
        grid, layout, box = bar.get_child(), named(bar, "layout-indicator"), window.get_children()[0]
        for part in (grid, layout, *(w for w in box.get_children() if isinstance(w, Gtk.ButtonBox))):
            part.set_properties(margin_start=0, margin_end=0, margin_top=0, margin_bottom=0)
        for part in box.get_children():
            if isinstance(part, Gtk.Alignment):
                part.set_padding(0, 0, 0, 0)
        bar.set_margin_bottom(24)
        layout.set_properties(halign=Gtk.Align.END, valign=Gtk.Align.CENTER)
        named(layout, "anaconda-layout-label").set_width_chars(-1)
        grid.child_set(layout, top_attach=0, height=2)
        name = named(bar, "anaconda-name-label")
        name.set_vexpand(True)
        bar.set_vexpand(False)
        window.tgos_line = line = Gtk.Label(xalign=0, name="tgos-line", wrap=True, no_show_all=True, vexpand=True, valign=Gtk.Align.START)
        line.connect("notify::visible", lambda *_: name.set_valign(Gtk.Align.END if line.get_visible() else Gtk.Align.CENTER))
        name.set_valign(Gtk.Align.CENTER)
        grid.attach(line, 0, 1, 1, 1)
        # the first page has its name in the middle of the page
        words = [w for w in walk(window) if isinstance(w, Gtk.Label) and w.get_style_context().has_class("tgos-page")]
        if words and not window.get_property("window-name").strip():
            words[0].bind_property("label", window, "window-name", GObject.BindingFlags.SYNC_CREATE)
            words[0].connect("notify::label", lambda *_: Look.line(window))     # another language was chosen
            words[0].set_no_show_all(True)
            words[0].hide()
            question, *rest = words[0].get_parent().get_children()[1:]
            question.set_properties(margin_start=0, margin_end=0, margin_bottom=8)
            question.get_style_context().add_class("tgos-head")
            for part in rest:
                part.set_properties(margin_start=0, margin_end=0)

    @staticmethod
    def line(window):
        """Every page before the installation says that nothing is lost yet."""
        if isinstance(window, (AnacondaWidgets.HubWindow, AnacondaWidgets.SpokeWindow)) or window.get_quit_button().get_visible() and not named(window, "tgos-progress"):
            window.tgos_line.set_text(_(NOTHING_YET))
            window.tgos_line.show()

    @staticmethod
    def disks(window):
        """The page about the disks: each disk is a card, and what the page says twice stands there once, so that all of it fits without scrolling."""
        parts = {Gtk.Buildable.get_name(w): w for w in walk(window)}
        cards = parts.get("local_disks_box")
        if not cards or hasattr(cards, "tgos_cards"):
            return
        cards.tgos_cards = True
        for part in parts["storageMainBox"].get_children():
            part.set_properties(margin_start=0, margin_end=0)
        for twice in ("label8", "local_untouched_label_revealer", "special_untouched_label_revealer"):      # label7 says it for the whole page
            parts[twice].set_no_show_all(True)
            parts[twice].hide()

        for box in (cards, parts["specialized_disks_box"]):
            box.set_spacing(12)
            box.set_properties(margin_start=0, margin_end=0, margin_top=0, margin_bottom=0)
            box.get_parent().set_shadow_type(Gtk.ShadowType.NONE)
            box.get_ancestor(Gtk.ScrolledWindow).set_shadow_type(Gtk.ShadowType.NONE)
            box.connect("draw", Look.chosen)
        parts["other_options_grid"].set_row_spacing(8)
        for few in ("refresh_button_revealer", "summary_button_revealer"):
            parts[few].set_margin_start(12)
        sign = next(w for w in walk(parts["addSpecializedButton"]) if isinstance(w, Gtk.Image))
        sign.set_no_show_all(True)
        sign.hide()
        sign.get_parent().set_valign(Gtk.Align.CENTER)

    @staticmethod
    @guarded
    def chosen(box, _):
        """A chosen disk has a blue edge and a blue tick. The entry doesn't tell a style sheet that it is chosen, so its box looks before it is drawn."""
        for card in box.get_children():
            if not isinstance(card, AnacondaWidgets.DiskOverview):
                continue
            style = card.get_style_context()
            if style.has_class("tgos-chosen") != card.get_chosen():
                (style.add_class if card.get_chosen() else style.remove_class)("tgos-chosen")
            for image in (w for w in walk(card) if isinstance(w, Gtk.Image)):
                sign = image.get_property("gicon")
                if isinstance(sign, Gio.EmblemedIcon) and not any(e.get_icon().to_string() == TICK for e in sign.get_emblems()):
                    image.set_from_gicon(Gio.EmblemedIcon.new(sign.get_icon(), Gio.Emblem.new(Gio.ThemedIcon.new(TICK))), Gtk.IconSize.DIALOG)

    @staticmethod
    def progress(window):
        """The page while it installs: what it does now, and the line. At the end the page's name says that it is done."""
        bar = next((w for w in walk(window) if isinstance(w, Gtk.ProgressBar)), None)
        book = next((w for w in walk(window) if isinstance(w, Gtk.Notebook)), None)
        if not bar or not book or bar.get_name() == "tgos-progress":
            return
        bar.set_name("tgos-progress")
        window.tgos_line.hide()
        said = next(w for w in walk(book) if isinstance(w, Gtk.Label))

        @guarded
        def done(_book, _page, number):
            if number:
                name, _, then = said.get_text().partition("\n")
                window.set_property("window-name", name)
                window.tgos_line.set_text(then)
                window.tgos_line.show()
                book.hide()
        book.connect("switch-page", done)

    def hub(self, window):
        first = next((w for w in walk(window) if isinstance(w, AnacondaWidgets.SpokeSelector)), None)
        if not isinstance(window, AnacondaWidgets.HubWindow) or not first:
            return
        grid = first.get_parent()
        grid.get_parent().set_shadow_type(Gtk.ShadowType.NONE)
        grid.set_properties(halign=Gtk.Align.FILL, valign=Gtk.Align.START, column_homogeneous=True, column_spacing=16, row_spacing=12, margin_start=0, margin_end=0)
        for child in grid.get_children():
            if isinstance(child, Gtk.Label):
                child.set_text(sentence(child.get_text()))
                child.get_style_context().add_class("tgos-head")
            else:
                child.set_hexpand(True)
        self.no_root(self.main.current_action)
        box = window.get_children()[0]
        for child in box.get_children():
            if isinstance(child, Gtk.Label):            # "nothing is written yet" stands below the page's name, on every page
                child.hide()
            elif isinstance(child, Gtk.Revealer):       # what is missing: above the buttons
                box.child_set_property(child, "pack-type", Gtk.PackType.START)
                box.reorder_child(child, 2)

    @staticmethod
    def no_root(hub):
        """Anaconda wants an administrator and does not care which: it marks the root account as missing until a person's own account is there. Only the own one is needed, so only that one is marked.
        Whoever makes an own account without the administrator's rights still sees the mark at the root account."""
        if hasattr(hub, "tgos_marks") or "_updateCompleteness" in vars(hub):
            return
        hub.tgos_marks = hub._updateCompleteness

        def update(spoke, *args, **kw):
            hub.tgos_marks(spoke, *args, **kw)
            unmark()

        @guarded
        def unmark():
            pages = {type(s).__name__: s for s in hub._spokes.values()}
            root, own = pages.get("PasswordSpoke"), pages.get("UserSpoke")
            if root and own and not own.completed and not root.completed:
                root.selector.set_incomplete(False)
        hub._updateCompleteness = update
        unmark()

    @staticmethod
    def button(window):
        """"Done" stands where every other page has its button: at the bottom right."""
        if not isinstance(window, AnacondaWidgets.SpokeWindow) or hasattr(window, "tgos_buttons"):
            return
        grid, box = named(window, "nav-box").get_child(), window.get_children()[0]
        done = next(w for w in grid.get_children() if isinstance(w, Gtk.Button))
        window.tgos_buttons = Gtk.Box(name="tgos-buttons")
        grid.remove(done)
        done.set_properties(margin_start=0, margin_end=0, margin_top=0, margin_bottom=0)
        window.tgos_buttons.pack_end(done, False, False, 0)
        box.pack_end(window.tgos_buttons, False, False, 0)
        box.reorder_child(window.tgos_buttons, 1)
        window.tgos_buttons.show_all()

    def name(self, window):
        """A page is called what the main page calls it, and never in capitals only."""
        name = window.get_property("window-name")
        if not capitals(name):
            return
        for spoke in getattr(getattr(self.main, "current_action", None), "_spokes", {}).values():
            if getattr(spoke, "window", None) is window and (selector := getattr(spoke, "selector", None)):
                name = selector.get_property("title").replace("_", "")
        window.set_property("window-name", sentence(name))


@guarded
def main():
    window = next((w for w in Gtk.Window.list_toplevels() if type(w).__name__ == "MainWindow"), None)
    if window:
        window.tgos_look = Look(window)
        log.info("TGOS: the look is on")


try:
    import gi
    for part, version in (("Gdk", "3.0"), ("Gtk", "3.0"), ("AnacondaWidgets", "3.4"), ("Pango", "1.0")):
        gi.require_version(part, version)
    from gi.repository import AnacondaWidgets, Gdk, Gio, GObject, Gtk, Pango
except (ImportError, ValueError):
    log.exception("TGOS: the installer has other windows than the look was made for; it goes on without the look")
else:
    main()
