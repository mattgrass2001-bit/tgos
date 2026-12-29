"""TGOS's look for the installer: every page is one card in the middle of the desktop's wallpaper, and pages fade instead of sliding.

gui/spokes/look.py loads this before Anaconda shows its first page, and that is when the look is put on. The colors and sizes are in
pixmaps/tgos/look.css; here is only what a style sheet can't do: where the card sits, where a page's parts sit in it, and the words in capitals.
Nothing in here may stop an installation or take a word of it away: whatever fails is written into the installer's log, and that page then looks as Fedora made it.
With tgos.plain among the kernel's start words there is no look at all.
"""
import functools
import math
import os
import re
import weakref

from pyanaconda.anaconda_loggers import get_module_logger
from pyanaconda.core.i18n import C_, _
from pyanaconda.core.product import get_product_name, get_product_version

__all__ = []
NOTHING_YET = "We won't touch your disks until you click 'Begin Installation'."        # Anaconda's own sentence, which it has in every language
log = get_module_logger(__name__)
OURS = "/usr/share/anaconda/pixmaps/tgos/"
WIDTH, HEIGHT, EDGE = 1040, 760, 16     # the card, and what stays free around it
SMALL = 1000, 700                       # on a smaller screen than this the card is the whole screen, and everything is closer together
FADE = 200                              # ms, from page to page
DISK = 200                              # the width of a disk's card
DELETE = "confirmDeleteDialog", "confirm_delete_dialog"      # the questions, Anaconda's and blivet-gui's, whose main button deletes
LONG = 80                               # letters: the longest line in a question
NO_NOUNS = "bei der einen erkennen erstellen festlegen für hinzufügen konfigurieren mit neuen und zum".split()
TOLD = " Nothing is written to it until you press Install TGOS."       # words.txt: without the look this is the only place on the page that says so
SIDE = .15                              # of the window's width: Anaconda keeps it free for Fedora's sidebar
FIXED = re.compile(r"""\s*(?:fgcolor|foreground|color|size)=(['"])(black|white|(?:dark )?gr[ae]y|red|green|blue|large)\1""")
MEANT = {"red": "bad", "green": "good", "blue": "link"}      # every gray is ours, all other names are plain text


def guarded(what):
    failed = []         # some parts run with every picture: the log gets each fault once

    @functools.wraps(what)
    def run(*args):
        try:
            return what(*args)
        except Exception as e:  # pylint: disable=broad-except
            if repr(e) not in failed:
                failed.append(repr(e))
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


def parts_of(window):
    """The page's parts under the names that Anaconda's own files give them."""
    return {Gtk.Buildable.get_name(w): w for w in walk(window)}


def looks(widget, name, on=True):
    style = widget.get_style_context()
    if style.has_class(name) != on:
        (style.add_class if on else style.remove_class)(name)


def color(widget, name):
    found, rgba = widget.get_style_context().lookup_color(name)
    if not found:
        raise LookupError(name)
    return rgba


def recolored(widget, markup):
    """Fedora's own colors in a text, in ours."""
    def ours(found):
        if not (name := MEANT.get(found[2]) or found[2].endswith("y") and "mute"):
            return ""
        c = color(widget, name)
        return " foreground='#%02x%02x%02x'" % tuple(round(x * 255) for x in (c.red, c.green, c.blue))
    return FIXED.sub(ours, markup)


def pictures(widget):
    return (w for w in walk(widget) if isinstance(w, Gtk.Image))


def gone(widget):
    """Hidden for good: also when the page shows everything in it."""
    widget.set_no_show_all(True)
    widget.hide()


def capitals(text):
    """Whether a heading is in capitals only. Scripts without capitals are not, and neither is "0 B"."""
    return text == text.upper() != text.lower() and sum(c.isalpha() for c in text) > 3 and not any(c.isdigit() for c in text)


def sentence(text):
    """A heading in capitals only, as a sentence. German writes every noun with a capital: there each word keeps its own, but for the few in Anaconda's headings that are none."""
    if not capitals(text):
        return text
    language = os.environ.get("LANG", "")[:2]
    if language == "el":            # its capitals have lost the accents that small letters need
        return text
    if language in ("de", "lb"):
        text = re.sub(r"[^\W\d]+", lambda word: word[0].lower() if word[0].lower() in NO_NOUNS else word[0].capitalize(), text)
    else:
        text = text[:1] + (text[1:].replace("İ", "i").replace("I", "ı") if language in ("tr", "az") else text[1:]).lower()
    return re.sub("tgos", "TGOS", text[:1].upper() + text[1:], flags=re.IGNORECASE)


def unnumbered(text):
    """TGOS 45 is TGOS: the installer names the version of Fedora that it comes from."""
    return re.sub(rf"\b({re.escape(get_product_name())})[ -]{re.escape(get_product_version())}\b", r"\1", text)


def in_two_lines(text):
    """Broken at the space that is nearest to its middle."""
    spaces = [at for at, c in enumerate(text) if c == " "]
    if not spaces or "\n" in text:
        return text
    at = min(spaces, key=lambda at: abs(at - len(text) // 2))
    return text[:at] + "\n" + text[at + 1:]


def small(w, h):
    return w < SMALL[0] or h < SMALL[1]


def rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    for cx, cy, quarter in (x + w - r, y + r, -1), (x + w - r, y + h - r, 0), (x + r, y + h - r, 1), (x + r, y + r, 2):
        cr.arc(cx, cy, r, quarter * math.pi / 2, (quarter + 1) * math.pi / 2)
    cr.close_path()


class Ground:
    """What all pages lie on: the wallpaper with the card. It is drawn once for each size of the screen and then only copied, so that a page can fade in on a slow PC too."""
    across_the_room = False     # read from there, so the card grows with the screen

    def __init__(self, stack):
        self.stack, self.picture, self.size = stack, None, None
        self.wallpaper = GdkPixbuf.Pixbuf.new_from_file(OURS + "ground.jpg")
        self.card = Gtk.Box(name="tgos-card")
        stack.connect("draw", self.draw)

    @staticmethod
    def larger(w, h):
        return max(1, min(w / 1280, h / 800)) if Ground.across_the_room else 1

    @staticmethod
    def place(w, h):
        """The card: left, top, width, height."""
        if small(w, h):
            return 0, 0, w, h
        k = Ground.larger(w, h)
        x, y = max(EDGE, (w - int(WIDTH * k)) // 2), max(EDGE, (h - int(HEIGHT * k)) // 2)
        return x, y, w - 2 * x, h - 2 * y

    @guarded
    def draw(self, stack, cr):
        size = stack.get_allocated_width(), stack.get_allocated_height(), stack.get_scale_factor()
        if (*size, self.across_the_room) != self.size:
            self.size, self.picture = (*size, self.across_the_room), self.paint(*size)
        cr.set_source_surface(self.picture, 0, 0)
        cr.paint()

    def paint(self, w, h, scale):
        whole = cairo.ImageSurface(cairo.FORMAT_RGB24, w * scale, h * scale)
        cr = cairo.Context(whole)
        pw, ph = self.wallpaper.get_width(), self.wallpaper.get_height()
        k = max(w * scale / pw, h * scale / ph)
        fit = self.wallpaper.scale_simple(round(pw * k), round(ph * k), GdkPixbuf.InterpType.BILINEAR)
        Gdk.cairo_set_source_pixbuf(cr, fit, (w * scale - fit.get_width()) // 2, (h * scale - fit.get_height()) // 2)
        cr.paint()
        cr.scale(scale, scale)
        for part in Gtk.render_background, Gtk.render_frame:
            part(self.card.get_style_context(), cr, *self.place(w, h))
        # as the screen wants it, so that copying is cheap
        ready = self.stack.get_window().create_similar_image_surface(cairo.FORMAT_RGB24, w * scale, h * scale, scale)
        whole.set_device_scale(scale, scale)
        cr = cairo.Context(ready)
        cr.set_source_surface(whole, 0, 0)
        cr.paint()
        return ready


class Look:
    begun = False           # the installation

    def __init__(self, main):
        self.main, self.margins, self.size, self.seen = main, None, None, weakref.WeakSet()
        self.stack = next(w for w in walk(main) if isinstance(w, Gtk.Stack))
        # the style sheet first: with a fault in it, or without the wallpaper, everything stays as Fedora made it
        css = self.sheet(lambda css: css.load_from_path(OURS + "look.css"))
        self.ground = Ground(self.stack)
        settings = Gtk.Settings.get_default()
        settings.set_property("gtk-entry-select-on-focus", False)
        settings.set_property("gtk-application-prefer-dark-theme", open(OURS + "look.css", encoding="utf-8").readline().strip("/* \n") == "dark")
        self.put_on(css)
        self.icons(settings)
        settings.connect("notify::gtk-icon-theme-name", self.icons)
        self.stack.set_transition_duration(FADE)
        self.stack.connect("notify::transition-type", self.fade)
        self.stack.connect("add", self.arrive)
        self.stack.connect("notify::visible-child", self.arrive)
        main.connect("size-allocate", self.place)
        main.connect("notify::focus-visible", self.keys)
        main.connect("button-press-event", self.pointer)
        self.keys(main)
        self.questions()
        GObject.add_emission_hook(Gtk.Widget, "map", self.later)

    # ---- the whole window

    @staticmethod
    def sheet(load):
        css = Gtk.CssProvider()
        load(css)
        return css

    @staticmethod
    def put_on(css):
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_USER + 50)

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
        self.edges(main, size)

    def edges(self, main, size):
        if size[0] > main.get_display().get_monitor(0).get_geometry().width and (page := self.stack.get_visible_child()):      # what a page got after it came
            GLib.idle_add(guarded(self.fit), page)
        self.size, (w, h) = size, size
        looks(main, "tgos-small", small(w, h))
        looks(main, "tgos-low", h < 800)
        looks(main, "tgos-lower", SMALL[1] <= h < 740)
        x, y, _w, _h = Ground.place(w, h)
        side, k = int(w * SIDE), Ground.larger(w, h)
        old, self.margins = self.margins, self.sheet(lambda css: css.load_from_data((
            f"AnacondaStandaloneWindow > box.background, AnacondaHubWindow > box.background {{ margin: {y}px {x}px {y}px {x - side}px; }}\n"
            f"AnacondaStandaloneWindow > box.background:dir(rtl), AnacondaHubWindow > box.background:dir(rtl) {{ margin: {y}px {x - side}px {y}px {x}px; }}\n"
            f"AnacondaSpokeWindow > box.background {{ margin: {y}px {x}px; }}\n"
            + (f"#anaconda-name-label {{ font-size: {13.5 * k}pt; }} AnacondaStandaloneWindow buttonbox button {{ font-size: {10 * k}pt; min-height: {36 * k}px; padding: 0 {10 * k}px; }}" if k > 1 else "")).encode()))
        self.put_on(self.margins)
        if old:
            Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), old)

    def across_the_room(self):
        """For a page that is read from a chair in front of a television: the card, and with it all later ones, takes as much of the screen as it does on one of 1280x800. Returns what the page has for itself."""
        Ground.across_the_room = True
        self.edges(self.main, self.size)
        self.stack.queue_draw()
        return self.get_size()

    def get_size(self):
        """What a page has for itself in the card."""
        return tuple(side - (16 if small(*self.size) else 64) for side in Ground.place(*self.size)[2:])

    @staticmethod
    @guarded
    def keys(main, *_):
        """The ring around what the keyboard is on shows only while somebody uses the keyboard."""
        looks(main, "tgos-keys", main.get_property("focus-visible"))

    @staticmethod
    @guarded
    def pointer(main, _):
        main.set_property("focus-visible", False)

    def questions(self):
        """Every question in a window of its own goes through here before it is shown: Anaconda's, blivet-gui's and the one after an error in the installer."""
        theirs, run, error = self.main.enlightbox, Gtk.Dialog.run, MainExceptionWindow.run

        def enlightbox(dialog):
            self.question(dialog)
            return theirs(dialog)

        def asked(dialog, *args):
            self.question(dialog)
            return run(dialog, *args)

        def failed(window, *args, **kw):
            self.question(window.main_window)
            return error(window, *args, **kw)
        self.main.enlightbox, Gtk.Dialog.run, MainExceptionWindow.run = enlightbox, asked, failed

    @guarded
    def question(self, dialog):
        if dialog.get_style_context().has_class("tgos-question"):
            return
        if not dialog.get_realized() and (round_corners := dialog.get_screen().get_rgba_visual()):
            dialog.set_visual(round_corners)
        dialog.set_decorated(False)
        if isinstance(dialog, Gtk.Dialog) and (title := dialog.get_title()) and title not in (w.get_text() for w in walk(dialog) if isinstance(w, Gtk.Label)):
            head = Gtk.Label(label=sentence(title), xalign=0, visible=True, margin_bottom=8)        # it stood in the window's frame
            looks(head, "tgos-head")
            dialog.get_content_area().pack_start(head, False, False, 0)
            dialog.get_content_area().reorder_child(head, 0)
        looks(dialog, "tgos-question")
        self.letters(dialog)
        for widget in walk(dialog):
            if isinstance(widget, Gtk.Label):
                if widget.get_name() == "anaconda-layout-label":
                    self.layout(widget)
                if widget.get_style_context().has_class("tgos-head"):
                    widget.set_text(sentence(widget.get_text()))
                if len(widget.get_text()) > LONG and not 0 < widget.get_max_width_chars() <= LONG:      # one line of it would be wider than a small screen
                    widget.set_properties(wrap=True, max_width_chars=LONG, xalign=0)
            elif isinstance(widget, Gtk.LevelBar):
                widget.set_valign(Gtk.Align.CENTER)
            elif isinstance(widget, Gtk.Box) and widget.get_children() and all(isinstance(w, Gtk.Button) for w in widget.get_children()) and isinstance(widget.get_parent(), Gtk.Box):
                widget.set_properties(spacing=8, margin_bottom=max(8, widget.get_margin_bottom()))      # a row of buttons below a table, and not one that belongs to a field
            elif isinstance(widget, Gtk.ScrolledWindow) and isinstance(widget.get_child(), Gtk.TextView) and isinstance(dialog, Gtk.Dialog):      # as high as its text
                for box in (dialog, widget):
                    box.set_size_request(-1, -1)
                widget.set_properties(propagate_natural_height=True, min_content_width=440, min_content_height=56, max_content_height=max(300, self.main.get_allocated_height() // 2),
                                      overlay_scrolling=False)
                widget.get_vadjustment().connect("changed", self.all_lines, widget)
            elif isinstance(widget, Gtk.ScrolledWindow):        # as wide as its table, where the screen has the room
                wide, high = self.main.get_allocated_width() - 56, self.main.get_allocated_height() - 340
                widget.set_properties(propagate_natural_width=True, max_content_width=max(widget.get_min_content_width(), wide), overlay_scrolling=False)
                if isinstance(table := widget.get_child(), Gtk.TreeView):
                    widget.get_hadjustment().connect("changed", self.all_columns, table)
                    if Gtk.Buildable.get_name(table) == "diskView":     # what is to be deleted: as many rows as the screen has room for
                        widget.set_properties(propagate_natural_height=True, max_content_height=max(200, high))
        if isinstance(dialog, Gtk.Dialog) and (answers := [w for w in walk(dialog.get_action_area()) if isinstance(w, Gtk.Button) and w.get_visible()]):
            looks(answers[-1], "destructive-action" if Gtk.Buildable.get_name(dialog) in DELETE else "suggested-action")
            parts = dialog.get_content_area()
            parts.set_spacing(max(parts.get_spacing(), 10))
            for box in {w.get_parent() for w in answers if isinstance(w.get_parent(), Gtk.ButtonBox)}:
                for button in box.get_children():
                    box.set_child_secondary(button, False)          # Quit stands beside the main button, not at the other end

    @staticmethod
    @guarded
    def all_lines(lines, box):
        """How high a text is shows only when its lines have found their ends. What the box can't hold then has a scroll bar that stays."""
        need = min(math.ceil(lines.get_upper()), box.get_max_content_height())
        if lines.get_upper() > lines.get_page_size() + 1 and need > box.get_min_content_height():
            GLib.idle_add(lambda: box.set_min_content_height(need))

    @staticmethod
    @guarded
    def all_columns(columns, table):
        """No column may lie outside the box: the last one says what happens to a partition. Where there is no room for all, the widest one gives way, and its words end in dots.
        First the box grows as far as the screen has room, a little later than its table."""
        if (box := table.get_ancestor(Gtk.ScrolledWindow)).get_allocated_width() < box.get_max_content_width():
            return
        over = math.ceil(columns.get_upper() - columns.get_page_size())
        shown = [c for c in table.get_columns() if c.get_visible() and any(isinstance(cell, Gtk.CellRendererText) for cell in c.get_cells())]
        if over < 1 or not shown:
            return
        widest = max(shown, key=lambda c: c.get_width())
        width = max(80, widest.get_width() - over)
        if width < widest.get_width():
            GLib.idle_add(Look.narrow, widest, width)

    @staticmethod
    @guarded
    def narrow(column, width):
        for cell in (c for c in column.get_cells() if isinstance(c, Gtk.CellRendererText)):
            cell.set_property("ellipsize", Pango.EllipsizeMode.END)
        column.set_min_width(width)
        column.set_max_width(width)

    @guarded
    def arrive(self, stack, what):
        window = what if isinstance(what, Gtk.Widget) else stack.get_visible_child()
        if not window:
            return
        for part in (self.letters, self.top, self.hub, self.button, self.name, self.line, self.disks, self.by_hand, self.advanced, self.search, self.account, self.clock, self.progress, self.fit):
            guarded(part)(window)
        guarded(self.arrows)(self.main.current_action)
        self.seen.add(window)
        if window is stack.get_visible_child() and hasattr(window, "tgos_done"):
            window.tgos_done.grab_focus()       # as in Fedora's look, where it is the first part of the page: Enter goes back, and chooses no disk. A page with a field of its own for the keyboard takes it a moment later

    @staticmethod
    def later(widget):
        """Some pages make parts of themselves only when they need them."""
        if isinstance(widget, Gtk.Label):
            guarded(Look.label)(widget)
        elif isinstance(widget, AnacondaWidgets.DiskOverview):      # new ones at every visit and after "Refresh..."
            Look.disk(widget)
        return True         # and the next one too

    def fit(self, window):
        """In some languages the words make a page wider than a small screen, and the window grows with it, on every later page too. First what asks for a width gives way. Then words go on in a second line,
        the longest ones first and no more of them than it takes."""
        too_wide = lambda: window.get_preferred_width()[0] > self.main.get_display().get_monitor(0).get_geometry().width            # noqa: E731
        if not too_wide():
            return
        for wide in (w for w in walk(window) if isinstance(w, (Gtk.Entry, Gtk.Label)) and w.get_width_chars() > 14):
            wide.set_width_chars(14)
        words = [w for w in walk(window) if isinstance(w, Gtk.Label) and w.get_ellipsize() == Pango.EllipsizeMode.NONE and not w.get_line_wrap() and not w.get_ancestor(Gtk.TreeView)]
        for label in sorted(words, key=lambda w: -w.get_preferred_width()[0]):
            if not too_wide():
                break
            if label.get_use_markup() or not label.get_ancestor(Gtk.Button):
                label.set_line_wrap(True)
            else:       # a button asks for the height of one line, however many it wraps into
                label.set_label(in_two_lines(label.get_label()))

    # ---- the parts of a page

    @staticmethod
    def letters(window):
        """Fedora's font, sizes and colors are written into single labels, where a style sheet doesn't reach. A bold one gets a class instead."""
        for widget in walk(window):
            if isinstance(widget, Gtk.TreeView):
                for column in widget.get_columns():
                    for cell in (c for c in column.get_cells() if isinstance(c, Gtk.CellRendererText)):
                        Look.cell(widget, column, cell)
                first = next((c.get_cells()[0] for c in widget.get_columns() if c.get_visible() and c.get_cells()), None)
                if first and not widget.get_headers_visible():
                    first.set_property("xpad", 12)
                if not hasattr(widget, "tgos_rows"):
                    widget.tgos_rows = widget.connect("draw", Look.rows)
            elif isinstance(widget, Gtk.Label):
                Look.label(widget)

    @staticmethod
    def rows(table, cr):
        """A chosen row, and the one under the pointer, is a field with round corners and a little air at its sides. GTK can only fill a row cell by cell, from edge to edge:
        the style sheet switches that off in a table with the class tgos-rows, which a table has as long as this can draw its rows."""
        looks(table, "tgos-rows", Look.chosen_rows(table, cr) or False)

    @staticmethod
    @guarded
    def chosen_rows(table, cr):
        window, wide = table.get_bin_window(), table.get_allocated_width()
        if not window or not Gtk.cairo_should_draw_window(cr, window):
            return True
        Gdk.cairo_set_source_rgba(cr, color(table, "view"))
        cr.paint()
        _, x, y, _ = window.get_device_position(table.get_display().get_default_seat().get_pointer())
        under = table.get_path_at_pos(x, y) if table.get_state_flags() & Gtk.StateFlags.PRELIGHT and 0 <= x < window.get_width() and y >= 0 else None
        chosen = table.get_selection().get_selected_rows()[1]
        for path, name, strength in [(p, "select2", 1) for p in chosen] + ([(under[0], "text", .05)] if under and under[0] not in chosen else []):
            row = table.get_background_area(path, None)
            c, top = color(table, name), table.convert_bin_window_to_widget_coords(0, row.y)[1]
            rounded(cr, 4, top + 1, wide - 8, row.height - 2, 8)
            cr.set_source_rgba(c.red, c.green, c.blue, c.alpha * strength)
            cr.fill()
        return True

    @staticmethod
    def cell(table, column, cell):
        cell.set_properties(font="Adwaita Sans 10", scale=1, ypad=max(6, cell.get_property("ypad")))
        if cell.get_property("foreground-set"):
            cell.set_property("foreground-rgba", color(table, "mute"))
        if (at := column.get_area().attribute_get_column(cell, "markup")) >= 0:
            column.set_cell_data_func(cell, guarded(lambda _column, cell, rows, row, _: cell.set_property("markup", recolored(table, rows[row][at] or ""))))

    @staticmethod
    def label(label):
        if label.get_use_markup() and FIXED.search(label.get_label()):
            text = label.get_text()
            label.set_label(recolored(label, label.get_label()).replace(text, sentence(text)))
        if (text := unnumbered(label.get_label())) != label.get_label():
            label.set_label(text)
        if not (attributes := label.get_attributes()):
            return
        keep, other = Pango.AttrList(), False
        for a in attributes.get_attributes():
            kind = a.klass.type
            if kind == Pango.AttrType.FONT_DESC:
                font = a.as_font_desc().desc
                if font.get_weight() >= Pango.Weight.BOLD:
                    looks(label, "tgos-page" if font.get_size() >= 14 * Pango.SCALE else "tgos-head")
            elif kind == Pango.AttrType.WEIGHT:
                if a.as_int().value >= Pango.Weight.BOLD:
                    looks(label, "tgos-head")
            elif kind == Pango.AttrType.FOREGROUND and a.start_index:       # only a part of it: account() did that
                keep.insert(a.copy())
                continue
            elif kind == Pango.AttrType.FOREGROUND:
                shade = a.as_color().color
                looks(label, "tgos-bad" if shade.red > 2 * max(shade.green, shade.blue) else "dim-label")       # red is an error
            elif kind not in (Pango.AttrType.STYLE, Pango.AttrType.SCALE, Pango.AttrType.UNDERLINE, Pango.AttrType.SIZE, Pango.AttrType.FAMILY):
                keep.insert(a.copy())
                continue
            other = True
        if other:
            label.set_attributes(keep)
        if isinstance(label.get_mnemonic_widget(), (Gtk.Entry, Gtk.ComboBox)):      # the word before a field is no heading
            looks(label, "tgos-head", False)

    def top(self, window):
        """The page's name with one quiet line below it; the keyboard's layout at the right. Every page's parts begin and end at the same two edges."""
        bar = named(window, "nav-box")
        if not bar:
            return
        named(bar, "anaconda-distro-label").hide()
        if window in self.seen:
            return
        grid, layout, box = bar.get_child(), named(bar, "layout-indicator"), window.get_children()[0]
        for part in (grid, layout, *(w for w in box.get_children() if isinstance(w, Gtk.ButtonBox))):
            part.set_properties(margin_start=0, margin_end=0, margin_top=0, margin_bottom=0)
        for part in box.get_children():
            if isinstance(part, Gtk.Alignment):
                part.set_padding(0, 0, 0, 0)
                part.set_property("xalign", 0)
                for area in part.get_children():
                    for whole in (area, *area.get_children()):
                        whole.set_properties(margin_start=0, margin_end=0, margin_top=0)
                        if whole.get_halign() == Gtk.Align.CENTER:
                            whole.set_halign(Gtk.Align.START)
                        rows = whole.get_children() if isinstance(whole, Gtk.Box) else []
                        inset = min((row.get_margin_start() for row in rows), default=0)
                        for row in rows:
                            row.set_margin_start(row.get_margin_start() - inset)
            elif isinstance(part, Gtk.ButtonBox):
                part.set_spacing(6)
            elif isinstance(part, Gtk.Revealer):       # what is missing or wrong: above the buttons
                box.child_set_property(part, "pack-type", Gtk.PackType.START)
                box.reorder_child(part, 2)
        layout.set_properties(halign=Gtk.Align.END, valign=Gtk.Align.CENTER)
        if window not in self.seen:
            self.layout(named(layout, "anaconda-layout-label"))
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
            words[0].connect("notify::label", self.welcome, window)         # another language was chosen
            self.welcome(words[0], None, window)
            gone(words[0])
            question, *rest = words[0].get_parent().get_children()[1:]
            question.set_properties(margin_start=0, margin_end=0, margin_bottom=8)
            looks(question, "tgos-head")
            for part in rest:
                part.set_properties(margin_start=0, margin_end=0)

    @staticmethod
    def layout(label):
        """The keyboard's layout has the name that the main page gives it: English (US), not us."""
        label.set_properties(width_chars=-1, max_width_chars=-1, ellipsize=Pango.EllipsizeMode.NONE)
        label.connect("notify::label", Look.layout_name)
        Look.layout_name(label)

    @staticmethod
    @guarded
    def layout_name(label, *_):
        from pyanaconda.ui.gui.xkl_wrapper import XklWrapper
        try:
            name = XklWrapper.get_instance().get_layout_variant_description(label.get_text())
        except KeyError:            # it has its name already
            return
        if name != label.get_text():
            label.set_text(name)

    @staticmethod
    @guarded
    def welcome(words, _, window):
        """In capitals in most languages."""
        window.set_property("window-name", sentence(unnumbered(words.get_text()).rstrip(".")))
        Look.line(window)

    @staticmethod
    def arrows(action):
        """The arrow beside the chosen language is a white picture, which can't be seen on a light page."""
        for page in action, *getattr(action, "_spokes", {}).values():
            if getattr(page, "_right_arrow", None):
                page._right_arrow, page._left_arrow = (Gtk.IconTheme.get_default().load_icon(name, 16, 0) for name in ("go-next-symbolic", "go-previous-symbolic"))

    @staticmethod
    def line(window):
        """Every page before the installation says that nothing is lost yet."""
        if not Look.begun and not (isinstance(window, AnacondaWidgets.StandaloneWindow) and not window.get_quit_button().get_visible()):
            window.tgos_line.set_text(_(NOTHING_YET))
            window.tgos_line.show()

    def name(self, window):
        """A page is called what the main page calls it, and never in capitals only."""
        name = window.get_property("window-name")
        if not capitals(name):
            return
        for spoke in getattr(getattr(self.main, "current_action", None), "_spokes", {}).values():
            if getattr(spoke, "window", None) is window and (selector := getattr(spoke, "selector", None)):
                name = selector.get_property("title").replace("_", "")
        window.set_property("window-name", sentence(name))

    @staticmethod
    def button(window):
        """"Done" stands where every other page has its button: at the bottom right."""
        if not isinstance(window, AnacondaWidgets.SpokeWindow) or hasattr(window, "tgos_buttons"):
            return
        grid, box = named(window, "nav-box").get_child(), window.get_children()[0]
        done = next(w for w in grid.get_children() if isinstance(w, Gtk.Button))
        row = Gtk.Box(name="tgos-buttons")
        row.show()
        box.pack_end(row, False, False, 0)
        box.reorder_child(row, 1)
        done.set_properties(margin_start=0, margin_end=0, margin_top=0, margin_bottom=0)
        window.tgos_buttons, window.tgos_done = row, done
        grid.remove(done)
        row.pack_end(done, False, False, 0)

    # ---- single pages

    def hub(self, window):
        first = next((w for w in walk(window) if isinstance(w, AnacondaWidgets.SpokeSelector)), None)
        if not isinstance(window, AnacondaWidgets.HubWindow) or not first:
            return
        grid = first.get_parent()
        grid.get_parent().set_shadow_type(Gtk.ShadowType.NONE)
        grid.set_properties(halign=Gtk.Align.FILL, valign=Gtk.Align.START, column_homogeneous=True, column_spacing=16, row_spacing=8, margin_start=0, margin_end=0)
        for child in grid.get_children():
            if isinstance(child, Gtk.Label):
                child.set_text(sentence(child.get_text()))
                looks(child, "tgos-head")
            elif window not in self.seen:
                child.set_hexpand(True)
                status = named(child, "anaconda-spoke-selector-status")
                status.set_properties(max_width_chars=-1, hexpand=True, xalign=0, halign=Gtk.Align.FILL)
                status.connect("size-allocate", self.two_lines, child)
                child.tgos_needed = Gtk.Image(icon_name="dialog-warning-symbolic", pixel_size=16, valign=Gtk.Align.CENTER, visible=True, opacity=0)
                looks(child.tgos_needed, "tgos-needed")
                status.get_parent().attach(child.tgos_needed, 3, 0, 1, 2)
        if window not in self.seen:
            grid.connect("draw", self.needed)
        self.no_root(self.main.current_action)
        if time := self.main.current_action._spokes.get("DatetimeSpoke"):
            if window not in self.seen:
                time.selector.connect("notify::status", self.city)
            self.city(time.selector)
        box = window.get_children()[0]
        for child in box.get_children():
            if isinstance(child, Gtk.Label):            # "nothing is written yet" stands below the page's name, on every page
                child.hide()
            elif isinstance(child, Gtk.ButtonBox):
                child.set_homogeneous(False)

    @staticmethod
    @guarded
    def two_lines(status, space, entry):
        """An entry has room for two lines about its state. One alone stands in the middle. What is longer ends in dots, and all of it stands in the tooltip.
        GTK is laying out the page when this is called: a change of the look right here lets it begin again in the middle of it, which ended Anaconda on a screen of 800x600."""
        now = status.get_text(), space.width
        if getattr(entry, "tgos_words", None) != now:
            entry.tgos_words = now
            GLib.idle_add(Look.counted, status, entry)

    @staticmethod
    @guarded
    def counted(status, entry):
        words = status.get_layout()
        looks(entry, "tgos-two", words.get_line_count() > 1)
        entry.set_tooltip_text(status.get_text() if words.is_ellipsized() else None)

    @staticmethod
    @guarded
    def needed(grid, _):
        """What the installer still waits for has the warning's sign at its end. Anaconda draws its own over the entry's picture and does so again at every change, so this looks before the page is drawn.
        The room for the sign is always there: nothing moves when it comes or goes."""
        for entry in grid.get_children():
            if isinstance(entry, AnacondaWidgets.SpokeSelector) and hasattr(entry, "tgos_needed"):
                for image in pictures(entry):
                    if image.get_storage_type() != Gtk.ImageType.ICON_NAME:
                        image.set_from_icon_name(entry.get_property("icon"), Gtk.IconSize.DND)
                entry.tgos_needed.set_opacity(entry.get_incomplete())

    @staticmethod
    @guarded
    def city(selector, *_):
        """America/New York is New York."""
        status = selector.get_property("status")
        if "/" in status:
            selector.set_property("status", status.rpartition("/")[2])

    @staticmethod
    def no_root(hub):
        """Anaconda wants an administrator and does not care which: it marks the root account as missing until a person's own account is there. Only the own one is needed, so only that one is marked.
        With an own account that is no administrator, both are marked: a change on either of the two pages is enough."""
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
            if root and own and root.mandatory and not root.completed:
                root.selector.set_incomplete(own.completed)
                own.selector.set_incomplete(True)
        hub._updateCompleteness = update
        unmark()

    def disks(self, window):
        """The page about the disks: each disk is a card, and what the page says twice stands there once, so that all of it fits without scrolling."""
        parts = parts_of(window)
        cards = parts.get("local_disks_box")
        if not cards or window in self.seen:
            return
        for part in parts["storageMainBox"].get_children():
            part.set_properties(margin_start=0, margin_end=0)
        # the page's name says the first, the words of the check box the second, and the third stands below this PC's disks too
        for twice in ("label8", "label11", "special_untouched_label_revealer"):
            gone(parts[twice])
        looks(parts["local_untouched_label"], "dim-label")
        parts["local_untouched_label"].set_properties(xalign=0, margin_start=0, margin_end=0, halign=Gtk.Align.START)
        parts["localScrolledWindow"].set_margin_top(4)

        for box in (cards, parts["specialized_disks_box"]):
            box.set_spacing(8)
            box.set_properties(margin_start=0, margin_end=0, margin_top=0, margin_bottom=0)
            box.get_parent().set_shadow_type(Gtk.ShadowType.NONE)
            box.get_ancestor(Gtk.ScrolledWindow).set_shadow_type(Gtk.ShadowType.NONE)
            box.connect("draw", self.chosen)
            for card in box.get_children():
                self.disk(card)
        parts["specializedLabel"].set_margin_top(8)
        parts["other_options_grid"].set_properties(row_spacing=8, margin_top=8)
        parts["storageScrolledWindow"].set_overlay_scrolling(False)         # a message on a low screen: then "Encrypt my data" may lie below the edge
        # these two rows made the window wider than a screen of 800
        parts["partitioningTypeBox"].set_properties(homogeneous=False, spacing=24)
        said = parts["summary_label"]
        said.set_ellipsize(Pango.EllipsizeMode.END)
        said.connect("notify::label", guarded(lambda *_: said.set_tooltip_text(said.get_text())))
        # the page has said it one line above
        pick = next((w for w in walk(parts["storageMainBox"]) if isinstance(w, Gtk.Label) and w.get_text().endswith(TOLD)), None)
        if pick:
            pick.set_text(pick.get_text().removesuffix(TOLD))
        parts["refresh_button_revealer"].set_margin_start(6)
        parts["summary_button_revealer"].set_margin_start(0)
        add = parts["addSpecializedButton"]
        gone(next(pictures(add)))
        word = next(w for w in walk(add) if isinstance(w, Gtk.Label))
        looks(word, "tgos-head", False)
        word.get_parent().set_valign(Gtk.Align.CENTER)

    @staticmethod
    @guarded
    def disk(card):
        """Every disk's card has the same width. A long name goes on in a second line and then ends in dots; all of it stands in the tooltip, above the serial number."""
        if not isinstance(card, AnacondaWidgets.DiskOverview):
            return
        GLib.idle_add(Look.in_view, card, priority=GLib.PRIORITY_LOW)
        card.set_size_request(DISK, -1)
        card.set_properties(hexpand=False, valign=Gtk.Align.FILL)
        name = named(card, "anaconda-disk-description")
        name.set_properties(wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=2, ellipsize=Pango.EllipsizeMode.END, max_width_chars=1, hexpand=True, justify=Gtk.Justification.CENTER)
        if name.get_text() not in (serial := card.get_tooltip_text() or ""):
            card.set_tooltip_text("\n".join(filter(None, (name.get_text(), serial))))

    @staticmethod
    @guarded
    def in_view(card):
        """More disks than the page is wide: the first one that is chosen can be seen. The keyboard is on that one then, and not on one out of view."""
        box = card.get_parent()
        first = next((c for c in box.get_children() if isinstance(c, AnacondaWidgets.DiskOverview) and c.get_chosen()), None) if box else None
        if first == card:
            at = card.get_allocation()
            box.get_ancestor(Gtk.ScrolledWindow).get_hadjustment().clamp_page(at.x, at.x + at.width)
            if card.get_toplevel().get_focus() in box.get_children():
                card.grab_focus()

    @staticmethod
    @guarded
    def chosen(box, _):
        """A chosen disk has a blue edge and a blue tick. The entry doesn't tell a style sheet that it is chosen, so its box looks before it is drawn."""
        for card in box.get_children():
            if not isinstance(card, AnacondaWidgets.DiskOverview):
                continue
            looks(card, "tgos-chosen", card.get_chosen())
            for image in pictures(card):                # Anaconda draws its own tick over the picture, and does so again at every change
                sign = image.get_property("gicon")
                if isinstance(sign, Gio.EmblemedIcon) and any("anaconda-selected-icon" in (e.get_icon().to_string() or "") for e in sign.get_emblems()):
                    image.set_from_gicon(Gio.EmblemedIcon.new(sign.get_icon(), Gio.Emblem.new(Gio.ThemedIcon.new("tgos-chosen"))), image.get_property("icon-size"))

    def account(self, window):
        """How strong a password is, in the quiet gray. And a check box whose words have a second line: the first is what it is, the second, in the quiet gray, what it means."""
        if strength := parts_of(window).get("password_label"):
            looks(strength, "tgos-head", False)
            looks(strength, "dim-label")
        for box in (w for w in walk(window) if isinstance(w, Gtk.CheckButton) and window not in self.seen):
            for label in (w for w in walk(box) if isinstance(w, Gtk.Label) and "\n" in w.get_text()):
                gray = color(label, "mute")
                quiet = Pango.attr_foreground_new(*(round(c * 65535) for c in (gray.red, gray.green, gray.blue)))
                quiet.start_index = len(label.get_text().partition("\n")[0].encode()) + 1
                words = Pango.AttrList()
                words.insert(quiet)
                label.set_attributes(words)
                looks(box, "tgos-two")

    def by_hand(self, window):
        """Dividing the disk by hand: closer together, so that all of a partition can be seen without scrolling."""
        parts = parts_of(window)
        if "partitionsNotebook" not in parts or window in self.seen:
            return
        parts["grid4"].set_row_spacing(8)
        parts["applyButton"].set_margin_top(6)
        parts["partitionsNotebookViewport"].set_margin_end(0)
        if small(*self.size):       # in German and French the page was wider than a screen of 800
            parts["partitionsScrolledWindow"].set_min_content_width(230)
        gone(parts["label4"])           # what every page says below its name
        parts["partitionsViewport"].get_child().set_border_width(8)
        parts["pageLabel"].connect("notify::label", self.anew)          # how many mount points the button with the minus removes
        for name in "availableSpace", "totalSpace":
            parts[name + "Viewport"].set_shadow_type(Gtk.ShadowType.NONE)
            for label in (w for w in walk(parts[name + "Viewport"]) if isinstance(w, Gtk.Label)):
                label.set_text(sentence(label.get_text()))

    def advanced(self, window):
        """How many changes wait stands in a button, as a link in a fixed blue, and is written anew with every change. The page about the disks has a label with the same name."""
        parts = parts_of(window)
        if "undoLastActionButton" in parts and window not in self.seen:
            parts["summary_label"].connect("notify::label", self.anew)

    @staticmethod
    @guarded
    def anew(label, _):
        """A text that Anaconda writes again while it can be seen, each time in its own colors."""
        if FIXED.search(label.get_label()):
            Look.label(label)

    def search(self, window):
        """The search for network disks: two fields that made the window wider than a screen of 800, and in Polish and Arabic one row that has to become two. It has the name of the button that leads to it,
        not the one of the page about all disks."""
        parts = parts_of(window)
        for name in "searchTargetEntry", "searchLUNEntry":
            if name in parts:
                parts[name].set_width_chars(14)
                window.set_property("window-name", re.sub(r"\(_.\)|_|\.\.\.|…", "", C_("GUI|Storage", "_Add a disk...")).strip())
        if (row := parts.get("searchParameterBox")) and row.get_preferred_width()[0] > self.get_size()[0] - 14:
            row.set_orientation(Gtk.Orientation.VERTICAL)

    @staticmethod
    def clock(window):
        """The button for the time servers has a sign that says nothing."""
        if button := parts_of(window).get("ntpConfigButton"):
            button.set_always_show_image(False)

    def progress(self, window):
        """The page while it installs, in the middle of the card: TGOS's sign, the line, what is done, and what it does now. At the end everything stays where it is; only the line is gone."""
        parts = parts_of(window)
        bar, book, step = (parts.get(name) for name in ("progressBar", "progressNotebook", "progressLabel"))
        if not bar or not book or not step or window in self.seen:
            return
        Look.begun = True
        ring, row, column = parts["progressSpinner"], step.get_parent(), bar.get_parent()
        title = Gtk.Label(label=sentence(window.get_property("window-name")), justify=Gtk.Justification.CENTER, wrap=True, max_width_chars=60, visible=True)
        looks(title, "tgos-page")
        sign = GdkPixbuf.Pixbuf.new_from_file_at_scale(OURS + "sign.svg", 96 * window.get_scale_factor(), 96 * window.get_scale_factor(), True)
        sign = Gtk.Image.new_from_surface(Gdk.cairo_surface_create_from_pixbuf(sign, window.get_scale_factor(), None))
        sign.show()
        for part in sign, title:
            column.pack_start(part, False, False, 0)
        for place, (part, below) in enumerate(((sign, 32), (bar, 16), (title, 6), (row, 0))):
            column.reorder_child(part, place)
            part.set_properties(margin_bottom=below, halign=Gtk.Align.CENTER)
        column.set_spacing(0)
        bar.set_size_request(320, 4)
        row.set_spacing(8)
        step.set_properties(wrap=True, max_width_chars=60, justify=Gtk.Justification.CENTER)
        looks(step, "dim-label")
        ring.set_valign(Gtk.Align.CENTER)
        gone(named(window, "nav-box"))
        gone(book)
        bar.set_name("tgos-progress")

        @guarded
        def done(_book, _page, number):
            if number:
                said, _, then = parts["rebootLabel"].get_text().partition("\n")
                title.set_text(said)
                step.set_text(then)
                bar.set_opacity(0)
        book.connect("switch-page", done)


@guarded
def main():
    with open("/proc/cmdline", encoding="utf-8") as words:
        if "tgos.plain" in words.read().split():
            log.info("TGOS: the look is off")
            return
    window = next((w for w in Gtk.Window.list_toplevels() if type(w).__name__ == "MainWindow"), None)
    if window:
        window.tgos_look = Look(window)
        os.environ["XDG_CONFIG_HOME"] = OURS        # for the programs that Anaconda starts from here on: gtk-3.0 in there
        log.info("TGOS: the look is on")


try:
    import cairo
    import gi
    for part, version in (("Gdk", "3.0"), ("Gtk", "3.0"), ("AnacondaWidgets", "3.4"), ("Pango", "1.0")):
        gi.require_version(part, version)
    from gi.repository import AnacondaWidgets, Gdk, GdkPixbuf, Gio, GLib, GObject, Gtk, Pango
    from meh.ui.gui import MainExceptionWindow
except (ImportError, ValueError):
    log.exception("TGOS: the installer has other windows than the look was made for; it goes on without the look")
else:
    main()
