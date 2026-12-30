"""GTK4 + libadwaita front end of the TGOS security dashboard. Runs UNPRIVILEGED.

Two views of the same results (D-325): the simple one, which everybody sees first (its words are in simple.py), and the Advanced one with every check and its proof.
It renders tgos.dashboard.model.DashboardModel, and the pages Updates (tgos.dashboard.updates) and Problems (tgos.problems): no status is computed here. Privileged work
(re-measuring, attestation, boot-mode switch) is delegated to systemd units / pkexec (see actions.py).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Graphene", "1.0")
gi.require_version("Pango", "1.0")
from gi.repository import Adw, Gdk, Gio, GLib, Graphene, Gtk, Pango  # noqa: E402

from .. import __version__  # noqa: E402
from .. import games as _games  # noqa: E402
from .. import others, problems, whygame  # noqa: E402
from ..mode import COMES_BACK, NOT_RECORDED  # noqa: E402
from . import actions as act  # noqa: E402
from . import notice, plain, simple  # noqa: E402
from . import updates as upd  # noqa: E402
from .hands import Hands  # noqa: E402
from .model import (BASIS, GATING_TEXT, GUARDS_NOTE, PROVENANCE, STATUS_LABEL, CheckRow, DashboardModel, build_model,  # noqa: E402
                    lifetime_now, look_again, not_green, outdated, source_text)
from .sources import (ATTEST_RUN, LIBRARY_SECONDS, LibraryRead, from_before, gather, local_boot_id, measured_from_now, read_root_json, root_files,  # noqa: E402
                      slept, tgos_command)

APP_ID = "org.tgos.Dashboard"
# Own symbolic icons (src/tgos/dashboard/icons): identical on GNOME (Adwaita) and KDE (Breeze) icon themes.
ICON_DIR = Path(__file__).resolve().parent / "icons"
STATUS_ICON = {"pass": "tgos-status-pass-symbolic", "fail": "tgos-status-fail-symbolic", "warn": "tgos-status-warn-symbolic",
               "unknown": "tgos-status-unknown-symbolic", "n/a": "tgos-status-na-symbolic"}
STATUS_CSS = {"pass": "success", "fail": "error", "warn": "warning", "unknown": "dim-label", "n/a": "dim-label"}
WATCH_SECONDS = 10               # between two looks at whether an open window still tells the truth (KI-205)
PAGES = (("overview", "Overview", "security-high-symbolic"), ("checks", "All checks", "view-list-symbolic"),
         ("games", "Games", "tgos-games-symbolic"), ("updates", "Updates", "tgos-updates-symbolic"),
         ("problems", "Problems", "tgos-problems-symbolic"), ("attestation", "Attestation", "network-server-symbolic"))

PUBLISHER_LOOK = {"verified": "pass", "platform": "warn", "pending": "warn", "blocked": "fail", "untested": "unknown", "unknown": "unknown"}
NARROW = {True: 1080, False: 880}                                       # Advanced view or not: below this width the header bar has no room for the names of the pages
SMALLEST = {True: 650, False: 480}
UPDATES_AGAIN = 15               # seconds between two looks at a running update, while the Updates page is on the screen
FULL = 10_000_000                # bytes: with less room than this on the disk, a report may not be saved
AT_ONCE, STEP = 30, 10           # rows of a long list that are drawn at once, and at each step after that
STEPS = "What you can do"        # the heading of the steps in a report, and ...
DETAILS = "Details"              # the heading of a report's technical part (tgos.whygame, tgos.graphics, tgos-crash-report)
FADE = 180                       # milliseconds in which a page changes into its new state
QUIET_AGAIN = 50                 # milliseconds between two looks at whether the reader's hand rests
NOT_YET = 800                    # milliseconds in which a question is on the screen and does not take a yes: longer than a double click, and than a press that was meant for the page below it
BUTTONS = Gdk.ModifierType.BUTTON1_MASK | Gdk.ModifierType.BUTTON2_MASK | Gdk.ModifierType.BUTTON3_MASK
CHECKING = "Checking this PC now. It takes a few seconds."
READING = "Looking for your games. A disk that was asleep takes a few seconds."
LIBRARY_NOTE = re.compile(r"Your game libraries |Only Steam's games are shown|Some of your games aren't shown|The games from before are shown")           # how a note of sources.read_library_in_time begins

# The measures of the look (packaging/look/README.md): corners of 4 for small things, two weights, three sizes. Colors by name only, so that light, dark and a chosen accent color come by themselves.
CSS = """
.tgos-badge { border-radius: 4px; padding: 1px 6px; font-size: 90%; font-weight: 600; }
.tgos-badge:not(.tgos-prov) { background-color: alpha(currentColor, 0.1); }
.tgos-prov { box-shadow: inset 0 0 0 1px alpha(currentColor, 0.3); }
.tgos-badge.tgos-gating { background-color: alpha(@accent_bg_color, 0.22); }
.tgos-badge.tgos-virtual, .tgos-badge.tgos-dev { background-color: @warning_bg_color; color: @warning_fg_color; }
.tgos-badge.tgos-installed { background-color: @accent_bg_color; color: @accent_fg_color; }
.tgos-tile { padding: 12px 16px; }
.tgos-verdict { padding: 16px; }
.tgos-tile-title { font-weight: 600; }
.tgos-verdict-label, .tgos-hero-title { font-size: 135%; font-weight: 600; }
.tgos-mono { font-family: monospace; font-size: 90%; }
.tgos-section-note { font-size: 90%; }
.tgos-read .subtitle { font-size: 100%; opacity: 1; }
button.tgos-working:disabled { filter: none; opacity: 1; }
@keyframes tgos-bone { from { opacity: 1; } to { opacity: 0.53; } }
.tgos-bone { background-color: alpha(currentColor, 0.15); border-radius: 4px; }
.tgos-moves { animation: tgos-bone 0.7s ease-in-out infinite alternate; }
"""


# ----------------------------------------------------------------------------------------------------------------
# small widget helpers
# ----------------------------------------------------------------------------------------------------------------
def label(text: str, *classes: str, wrap: bool = True, xalign: float = 0.0, selectable: bool = False,
          max_chars: int = 0) -> Gtk.Label:
    lb = Gtk.Label(label=text or "")
    if max_chars:
        lb.set_max_width_chars(max_chars)
    lb.set_wrap(wrap)
    if wrap:
        lb.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    lb.set_xalign(xalign)
    lb.set_selectable(selectable)
    for c in classes:
        if c:
            lb.add_css_class(c)
    return lb


def status_icon(status: str, size: int = 16) -> Gtk.Image:
    img = Gtk.Image.new_from_icon_name(STATUS_ICON.get(status, STATUS_ICON["unknown"]))
    img.set_pixel_size(size)
    img.add_css_class(STATUS_CSS.get(status, "dim-label"))
    img.set_tooltip_text(STATUS_LABEL.get(status, status))
    return img


def status_word(status: str, text: str | None = None) -> Gtk.Label:
    lb = label(text or STATUS_LABEL.get(status, status.upper()), STATUS_CSS.get(status, "dim-label"), "heading",
               wrap=False)
    return lb


def flag_badge(text: str, css: str, tooltip: str) -> Gtk.Label:
    lb = label(re.sub("(?i)tpm", "TPM", text.capitalize()), "tgos-badge", css, wrap=False)
    lb.set_valign(Gtk.Align.CENTER)
    lb.set_tooltip_text(tooltip)
    return lb


def basis_badge(text: str, tooltip: str = "") -> Gtk.Label:
    return flag_badge(text, "", tooltip or "Basis of this result")


def provenance_badge(prov: str) -> Gtk.Label:
    short, title, text = PROVENANCE.get(prov, (prov.upper(), prov, ""))
    return flag_badge(short, "tgos-prov", f"{title}: {text}")


def title_bar(title: str, middle: bool = False) -> tuple[Adw.HeaderBar, Gtk.Label]:
    """The bar at the top as KDE's programs have it: the title at the left, and no picture beside it. libadwaita puts it into the middle, which is for the names of the pages (`middle`)."""
    where = Gtk.Settings.get_default().get_property("gtk-decoration-layout") or ":minimize,maximize,close"
    bar, words = Adw.HeaderBar(show_title=middle, decoration_layout=re.sub(r"\bicon\b,?", "", where)), Gtk.Label(label=title, css_classes=["title"], ellipsize=Pango.EllipsizeMode.END)
    bar.pack_start(words)
    return bar, words


def hbox(spacing: int = 6, *children) -> Gtk.Box:
    b = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=spacing)
    for c in children:
        if c is not None:
            b.append(c)
    return b


def vbox(spacing: int = 6, *children) -> Gtk.Box:
    b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=spacing)
    for c in children:
        if c is not None:
            b.append(c)
    return b


def card(*children, spacing: int = 6, css: str = "") -> Gtk.Box:
    b = vbox(spacing, *children)
    b.add_css_class("card")
    if css:
        b.add_css_class(css)
    return b


def headline(icon: Gtk.Widget, *words: Gtk.Widget, badges=()) -> Gtk.Box:
    """The top of a card. The badges stand below the words: beside them they would make the window wider than a small screen where the letters are large."""
    below = hbox(6, *badges)
    below.set_margin_top(4)
    icon.set_valign(Gtk.Align.START)
    said = vbox(2, *words, below if badges else None)
    said.set_hexpand(True)
    return hbox(12, icon, said)


def info_card(title: str, status: str, text: str, lines: list[str], notes: list[dict], note: str) -> Gtk.Box:
    """A card for what `tgos status` only shows (the TPM, the board): a head line, extra lines, each note with its sources, the note."""
    head = headline(status_icon({"warn": "warn", "info": "n/a"}.get(status, "unknown"), 24), label(title, "tgos-tile-title"), label(text), badges=[provenance_badge("local")])
    parts = [head] + [label(line, "tgos-mono") for line in lines]
    for n in notes:
        parts.append(hbox(8, status_icon("warn" if n["level"] == "warn" else "n/a", 16), label(n["text"])))
        if n["sources"]:
            parts.append(label("Sources: " + ", ".join(n["sources"]), "dim-label", "tgos-section-note", selectable=True))
    parts.append(label(note, "dim-label", "tgos-section-note"))
    return card(*parts, spacing=8, css="tgos-tile")


# Only the four addresses that simple.py writes: a saved report, which any program of the player can write, stands on the same page.
LINKS = re.compile(rf"(?:{re.escape('https://aka.ms/myrecoverykey')}|{re.escape(simple.MBR2GPT)}|{re.escape(upd.PROJECT)}/issues|{re.escape(simple.GUIDE)}(?:#[a-z0-9-]*[a-z0-9])?)(?![A-Za-z0-9/_#?&%-])")


def with_commands(text: str) -> str:
    """Markup in which `a command` stands in the letters of a terminal, and everything else as plain text."""
    return re.sub(r"`([^`\n]+)`", r"<tt>\1</tt>", GLib.markup_escape_text(text))


def marked(text: str) -> str:
    """The same for one of simple.py's texts, whose addresses are links."""
    return LINKS.sub(lambda m: f'<a href="{m[0]}">{m[0]}</a>', with_commands(text))


def rich_label(markup: str, *classes: str) -> Gtk.Label:
    lb = label("", *classes, selectable=True)
    lb.set_markup(markup)
    lb.connect("activate-link", lambda w, address: open_link(w, address))
    return lb


def said(text: str, *classes: str) -> Gtk.Label:
    """A sentence. One with `a command` in it can be selected, to copy the command."""
    return rich_label(marked(text), *classes) if "`" in text else label(text, *classes)


def link_button(address: str, text: str) -> Gtk.LinkButton:
    b = Gtk.LinkButton.new_with_label(address, text)
    b.set_halign(Gtk.Align.START)
    b.connect("activate-link", lambda w: open_link(w, address))
    return b


def open_link(w: Gtk.Widget, address: str) -> bool:
    """In the browser, and with a word on the screen at once: a browser takes seconds, and a new TGOS has none (KDE and GTK then do nothing at all)."""
    window = w.get_root()
    if not Gio.AppInfo.get_default_for_uri_scheme("https"):
        window.alert("There's no web browser yet", f"Get one from the app store, then try again. The page is:\n\n{address}")
        return True

    def opened(launcher, res):
        try:
            launcher.launch_finish(res)
        except GLib.Error as exc:
            window.alert("The page couldn't be opened", f"In technical words: {exc.message}\n\nThe page is:\n\n{address}")
    window.toast("Opening the page in your browser.")
    Gtk.UriLauncher.new(address).launch(window, None, opened)
    return True


def with_margins(widget: Gtk.Widget, size: int) -> Gtk.Widget:
    for side in ("top", "bottom", "start", "end"):
        getattr(widget, f"set_margin_{side}")(size)
    return widget


def words_row(name: str, words: Gtk.Widget) -> Adw.PreferencesRow:
    """A row with whole paragraphs, as easy to read as the rest of the page."""
    row = Adw.PreferencesRow()
    row.set_use_markup(False)
    row.set_title(name)
    row.set_activatable(False)
    row.set_child(with_margins(words, 12))
    row.update_property([Gtk.AccessibleProperty.LABEL], [name])          # a row with a child of its own has no name for a screen reader
    return row


def action_row(title: str, subtitle: str = "", status: str | None = None) -> Adw.ActionRow:
    row = Adw.ActionRow()
    row.set_use_markup(False)          # check texts contain '<', '&' etc.
    row.set_title(title)
    if subtitle:
        row.set_subtitle(subtitle)
    row.set_subtitle_lines(0)
    row.set_title_lines(0)
    if hasattr(row, "set_subtitle_selectable"):
        row.set_subtitle_selectable(True)
    if status is not None:
        row.add_prefix(status_icon(status, 20))
    return row


def yes_in_a_moment(d, yes: str):
    """The button of a question can lie where somebody was about to press something else, or press a second time: it takes no press at first (E-985)."""
    d.set_response_enabled(yes, False)
    GLib.timeout_add(NOT_YET, lambda: d.set_response_enabled(yes, True) and False)


def group(title: str, description: str = "") -> Adw.PreferencesGroup:
    g = Adw.PreferencesGroup()
    g.set_title(GLib.markup_escape_text(title))
    if description:
        g.set_description(GLib.markup_escape_text(description))
    return g


def help_group(entries: list[tuple[str, str]]) -> Adw.PreferencesGroup:
    g = group("How to do it")
    for what, how in entries:
        row = action_row("")
        row.set_use_markup(True)
        row.set_title(GLib.markup_escape_text(what))
        row.set_subtitle(marked(how))
        row.add_css_class("tgos-read")
        g.add(row)
    return g


def spinner(size: int = 16) -> Gtk.Widget:
    turning = Adw.Spinner() if hasattr(Adw, "Spinner") else Gtk.Spinner(spinning=True)
    turning.set_size_request(size, size)
    turning.set_valign(Gtk.Align.CENTER)
    return turning


def bone(width: int, height: int) -> Gtk.Box:
    b = Gtk.Box(valign=Gtk.Align.CENTER, halign=Gtk.Align.START)
    b.set_size_request(width, height)
    b.add_css_class("tgos-bone")
    b.connect("map", lambda w: w.add_css_class("tgos-moves"))                  # on a page that nobody sees it would keep the window drawing 60 times a second, also behind a game
    b.connect("unmap", lambda w: w.remove_css_class("tgos-moves"))
    return b


def waiting_group(title: str, text: str, rows: int) -> Adw.PreferencesGroup:
    """The shape of a list whose content is on its way."""
    g = group(title, text)
    for i in range(rows):
        row = Adw.PreferencesRow()
        row.set_activatable(False)
        row.set_focusable(False)
        row.set_child(with_margins(hbox(12, bone(20, 20), vbox(8, bone(150 + 40 * (i % 3), 12), bone(330 - 50 * (i % 2), 10))), 12))
        row.update_property([Gtk.AccessibleProperty.LABEL], [text])
        g.add(row)
    return g


def children(w: Gtk.Widget) -> list[Gtk.Widget]:
    found, c = [], w.get_first_child()
    while c:
        found.append(c)
        c = c.get_next_sibling()
    return found


def note_card(look: str, text: str, *more: Gtk.Widget) -> Gtk.Box:
    words = rich_label(marked(text))
    words.set_hexpand(True)
    return card(hbox(10, status_icon(look, 22), words), *more, spacing=10, css="tgos-tile")


def details_row(title: str, text: str, status: str | None = None) -> Adw.ExpanderRow:
    """A row in plain words. The caller adds the technical text to it: it opens with a click."""
    row = Adw.ExpanderRow()
    row.set_use_markup(False)
    row.set_title(title)
    row.set_subtitle(text)
    row.set_subtitle_lines(0)
    row.set_title_lines(0)
    if status is not None:
        row.add_prefix(status_icon(status, 20))
    return row


def check_row(r: CheckRow, stale: bool = False) -> Adw.ActionRow | Adw.ExpanderRow:
    sub = r.detail
    if r.remediation and r.status != "pass":
        sub += f"\nRemediation: {r.remediation}"
    if r.plain:                          # shown and not counted: plain words first, the technical text one click away (D-258)
        row = details_row(r.plain_title, r.plain, not_green(r.shown, stale))
        row.add_suffix(flag_badge("DOES NOT COUNT", "", plain.NOTES_TEXT))      # an ExpanderRow puts the last one first
        row.add_suffix(status_word(not_green(r.shown, stale), r.shown_label))
        inner = action_row(f"{r.id}  {r.title}", f"Technical result: {r.status_label}. {sub}")
        inner.add_suffix(basis_badge(r.basis_label, BASIS.get(r.basis, ("", "", ""))[2]))
        inner.add_suffix(provenance_badge(r.provenance))
        row.add_row(inner)
        return row
    row = action_row(f"{r.id}  {r.title}", sub, not_green(r.status, stale))
    row.add_suffix(status_word(not_green(r.status, stale), r.status_label))
    row.add_suffix(basis_badge(r.basis_label, BASIS.get(r.basis, ("", "", ""))[2]))
    row.add_suffix(provenance_badge(r.provenance))
    if r.eac_v2:   # D-009: the verdict's check list, as the view-model resolved it (Epic's list + K-6 + PM-2 + K-10)
        row.add_suffix(flag_badge("COUNTS IN VERDICT", "tgos-gating", GATING_TEXT))
    return row


# ----------------------------------------------------------------------------------------------------------------
# window
# ----------------------------------------------------------------------------------------------------------------
class DashboardWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, args):
        super().__init__(application=app, title="Security")
        self.args = args
        self.model: DashboardModel | None = None
        self.status_override: dict | None = None
        self.busy = self.checking = False               # checking: ... with a check of this PC
        self.doing = ""                                 # which button's work keeps the window busy: that button says so
        self.works: dict[str, list] = {}                # the buttons on each page that start something: (button, words, what it does, allowed)
        self.came_from: tuple = ("", None)              # where the keyboard was when the window became busy
        self.building = ""                              # the page that is being built
        self.whole = False                              # ... at once, however long it is
        self.games_drawn = None                         # what the page Games was built from
        self.unbuilt: list[str] = []                    # the pages that don't show the newest state yet: nobody sees them
        self.old = ""                                   # what the line above the pages says about an old result
        self.hero: Gtk.Label | None = None              # the text at the top of the simple Overview: another one while a check runs
        self.inputs = None
        self.library, self.library_note = None, ""      # the player's games, as they were read last
        self.library_read: LibraryRead | None = None
        self.library_waits = False                      # nobody has said yet what is in it: the page shows the shape of the list
        self.library_timer = 0
        self.built_at: float | None = None
        self.looked_at: float | None = None             # when everything was last read for somebody who came to the window: also the updates and the games
        self.files: tuple = ()                          # what root's files looked like when the pages were built
        self.slept = 0.0                                # ... and how long the PC had slept
        self.asked_for: tuple | None = None             # the snapshot that this window has already asked root to replace by itself
        self.reports: list | None = None                # what the saved reports looked like when the page Problems was built
        self.somebody_else = False                      # is another account logged in on this PC?
        self.opened: set[str] = set()                   # ... and what its reader opened there
        self.updates = upd.UpdatesView()
        self.updates_reading = self.updates_again = False
        self.updates_timer = 0
        self.hands = Hands()
        self.waiting: dict[str, tuple] = {}             # what will change on the pages as soon as the reader's hand rests: when_quiet()
        self.looking = False                            # ... and it will be looked at again soon
        self.page_content: dict[str, Gtk.Widget] = {}
        self.source_label: Gtk.Label | None = None      # the line with the age of the result, and the row with the countdown: both go on in watch()
        self.lifetime_row: Adw.ActionRow | None = None
        view = getattr(args, "view", None)
        self.advanced = view == "advanced" if view else simple.advanced_on(Path.home())
        w, _, h = (args.size or "1280x900").partition("x")
        self.set_default_size(int(w or 1280), int(h or 900))

        self.toasts = Adw.ToastOverlay()
        self.toolbar = Adw.ToolbarView()
        self.toasts.set_child(self.toolbar)
        self.set_content(self.toasts)

        header, self.name_label = title_bar("Security", middle=True)
        self.header = header
        self.stack = Adw.ViewStack()
        # Lay out the page on the screen only. By default the stack takes every page's size, and the Games page, far longer than all
        # others together, then froze the window at each refresh, button and return to it (E-312).
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        if hasattr(self.stack, "set_enable_transitions"):
            self.stack.set_enable_transitions(True)
        if hasattr(Adw, "InlineViewSwitcher"):
            self.switcher = Adw.InlineViewSwitcher(display_mode=Adw.InlineViewSwitcherDisplayMode.LABELS)
            self.switcher.add_css_class("flat")
        else:
            self.switcher = Adw.ViewSwitcher()
            self.switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        self.switcher.set_stack(self.stack)
        header.set_title_widget(self.switcher)
        self.refresh_btn = Gtk.Button()
        self.refresh_look = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=FADE)
        self.refresh_look.add_named(Gtk.Image.new_from_icon_name("view-refresh-symbolic"), "ready")
        self.refresh_look.add_named(spinner(), "working")
        self.refresh_btn.set_child(self.refresh_look)
        self.refresh_btn.add_css_class("image-button")
        self.refresh_btn.connect("clicked", lambda *_: self.on_refresh())
        self.menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
        self.menu_btn.set_tooltip_text("Actions")
        header.pack_end(self.menu_btn)
        self.view_switch = Gtk.Switch()
        self.view_switch.set_valign(Gtk.Align.CENTER)
        self.view_switch.set_active(self.advanced)
        self.view_switch.set_tooltip_text("Show every check with its technical details")
        word = Gtk.Label.new_with_mnemonic("_Advanced")
        word.set_mnemonic_widget(self.view_switch)                   # its name for a screen reader, and Alt+A
        self.view_box = hbox(8, word, self.view_switch)
        header.pack_end(self.view_box)
        header.pack_end(self.refresh_btn)
        self.view_switch.connect("notify::active", lambda *_: self.on_view(self.view_switch.get_active()))
        self.toolbar.add_top_bar(header)

        self.virtual_banner = Adw.Banner(use_markup=False)          # plain text: escaped quotation marks would stand there as "&quot;"
        self.stale_banner = Adw.Banner(use_markup=False)
        self.stale_banner.connect("button-clicked", lambda *_: self.on_refresh())
        self.toolbar.add_top_bar(self.virtual_banner)
        self.toolbar.add_top_bar(self.stale_banner)

        self.pages: dict[str, Gtk.ScrolledWindow] = {}
        self.holders: dict[str, Gtk.Stack] = {}                     # in each page: the old state fades into the new one
        self.stack_pages: dict[str, Adw.ViewStackPage] = {}
        for name, title, icon in PAGES:
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)        # sideways only where very large letters leave no other way
            holder = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=FADE, hhomogeneous=False, vhomogeneous=False)
            holder.connect("notify::transition-running", lambda h, _p: self.tidy(h))
            sw.set_child(holder)
            self.pages[name], self.holders[name] = sw, holder
            self.stack_pages[name] = self.stack.add_titled_with_icon(sw, name, title, icon)
        over = Gtk.Overlay(child=self.stack)
        self.glass = Gtk.Box(can_target=False)                      # over the pages, with nothing in it: look_below_the_mouse()
        over.add_overlay(self.glass)
        self.toolbar.set_content(over)
        bottom = Adw.ViewSwitcherBar()
        bottom.set_stack(self.stack)
        self.toolbar.add_bottom_bar(bottom)
        # A window too narrow for the pages' names beside the switch shows them at its lower edge.
        self.narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(f"max-width: {NARROW[self.advanced]}px"))
        self.narrow.add_setter(header, "show-title", False)
        self.narrow.add_setter(bottom, "reveal", True)
        self.add_breakpoint(self.narrow)

        for name, cb in (("attest", self.on_attest), ("mode-protected", lambda: self.on_mode("protected")),
                         ("mode-general", lambda: self.on_mode("general")), ("about", self.on_about)):
            a = Gio.SimpleAction.new(name, None)
            a.connect("activate", lambda _a, _p, cb=cb: cb())
            self.add_action(a)

        sm = Adw.StyleManager.get_default()
        if args.dark:
            sm.set_color_scheme(Adw.ColorScheme.FORCE_DARK)
        self.apply_view()
        self.reload()
        every = Gtk.EventControllerLegacy(propagation_phase=Gtk.PropagationPhase.CAPTURE)                     # before any button on the pages
        every.connect("event", lambda c, _event: self.on_event(c.get_current_event()))              # PyGObject gives None for the event itself
        self.add_controller(every)
        self.connect("notify::is-active", lambda *_: self.on_return())
        self.get_settings().connect("notify::gtk-font-name", lambda *_: GLib.timeout_add(150, lambda: self.fit()))          # when the letters have changed
        GLib.timeout_add_seconds(WATCH_SECONDS, self.watch)
        self.stack.connect("notify::visible-child-name", lambda *_: self.page_changed())
        self.show_page(getattr(args, "page", None))

    # ---- the two views ------------------------------------------------------------------------------------------
    def shown(self) -> tuple[str, ...]:
        """The names of the pages of this view."""
        return tuple(name for name, _title, _icon in PAGES) if self.advanced else simple.PAGES

    def apply_view(self):
        """The window's own words and pages for the chosen view. What stands on the pages follows with render()."""
        for name, page in self.stack_pages.items():
            page.set_visible(name in self.shown())
        if self.stack.get_visible_child_name() not in self.shown():
            self.stack.set_visible_child_name("overview")
        self.refresh_btn.set_tooltip_text("Re-measure this machine (runs the policy engine as root)" if self.advanced else "Check this PC again")
        menu = Gio.Menu()
        if self.advanced:
            menu.append("Run attestation", "win.attest")
        menu.append("Restart into Protected Gaming Mode", "win.mode-protected")
        menu.append("Restart into General (developer) mode" if self.advanced else "Restart into General mode", "win.mode-general")
        menu.append("About", "win.about")
        self.menu_btn.set_menu_model(menu)
        self.fit()

    def fit(self):
        """How wide the window must be for the names of the pages in the header bar, and for the window at all, with the letters as large as they are:
        KDE's font size changes neither `px` nor `sp`."""
        def wide(w: Gtk.Widget) -> int:
            return w.measure(Gtk.Orientation.HORIZONTAL, -1)[1]
        beside = sum(wide(w) for w in (self.refresh_btn, self.view_box, self.menu_btn)) + 180                 # with the window's own buttons
        self.narrow.set_condition(Adw.BreakpointCondition.parse(f"max-width: {max(NARROW[self.advanced], wide(self.name_label) + wide(self.switcher) + beside)}px"))
        # With a breakpoint the window no longer asks its content for the smallest width.
        self.set_size_request(max(SMALLEST[self.advanced], beside), 360)

    def on_view(self, advanced: bool, keep: bool = True):
        """The switch in the header bar. The choice is kept for this person's next starts, except where a page was asked for that only the Advanced view has."""
        if advanced == self.advanced:
            return
        self.advanced = advanced
        if self.view_switch.get_active() != advanced:
            self.view_switch.set_active(advanced)
        if keep and not self.args.screenshot:
            try:
                simple.set_advanced(Path.home(), advanced)
            except OSError as exc:
                self.toast(f"The choice couldn't be saved for next time: {exc.strerror or exc}")
        self.apply_view()
        if self.model:
            self.render()
            GLib.idle_add(self.go_back_to, {"overview": 0.0, "games": 0.0})             # they are other pages now: from their top
        self.view_switch.grab_focus()

    # ---- the player's games: read beside the window, which never waits for a disk ---------------------------------
    def read_library(self):
        a = self.args
        if getattr(a, "no_library", False) or not (getattr(a, "library_home", None) or os.geteuid() != 0):
            return
        if self.library_read is None or not self.library_read.running():       # one that still waits for its disk is not joined by a second
            self.library_read = LibraryRead(getattr(a, "library_home", None), lambda: GLib.idle_add(self.library_ended))
        self.library_waits = True
        if self.library_timer:
            GLib.source_remove(self.library_timer)
        self.library_timer = GLib.timeout_add(int(LIBRARY_SECONDS * 1000), self.library_late)

    def library_late(self) -> bool:
        """It takes long: say so. What it finds comes onto the page all the same when it is there."""
        self.library_timer = 0
        self.library_known()
        return False

    def library_ended(self) -> bool:
        """The reading is done, or it knows a part and goes on: before the timer, a part isn't shown."""
        if self.library_read is not None and not (self.library_read.running() and self.library_timer):
            if self.library_timer:
                GLib.source_remove(self.library_timer)
                self.library_timer = 0
            self.library_known()
        return False

    def library_known(self):
        before = (self.library, self.library_note)
        (lib, note), self.library_waits = self.library_read.answer(LIBRARY_SECONDS), False
        if self.library and not self.library_read.whole and (lib.games if lib else 0) < self.library.games:       # the games that a slow disk had stay on the page
            lib, note = self.library, self.library_note if self.library_read.running() else from_before(note)
        self.library, self.library_note = lib, note
        if self.library is None or before != (self.library, self.library_note):
            self.when_quiet("library", self.show_library)

    def show_library(self):
        if self.inputs is None:
            return
        self.inputs.now = self.args.now if self.args.now is not None else self.built_at           # the same moment: only the games are new
        self.model = build_model(self.with_library(self.inputs))
        self.simple = simple.build(self.model)
        self.unbuilt = [name for name in self.pages if name in self.unbuilt or name in ("overview", "games")]         # the Advanced overview has the note
        self.build_page(self.stack.get_visible_child_name())
        self.build_later()
        self.ages_now()

    def with_library(self, inp):
        inp.library = self.library
        inp.source_notes = [n for n in inp.source_notes if not LIBRARY_NOTE.match(n)] + ([self.library_note] if self.library_note else [])
        return inp

    def on_library_again(self):
        self.read_library()
        self.library_note = ""
        self.show_library()

    # ---- data ---------------------------------------------------------------------------------------------------
    def reload(self, status_override: dict | None = None):
        a, files = self.args, root_files()
        if status_override is not None or files[:1] != self.files[:1]:        # what pkexec said counts until root's own snapshot is replaced
            self.status_override = status_override
        self.files, self.slept = files, slept()
        inp = gather(a.status_file, a.games, a.attestation_file, a.attestation_conf,
                     status_override=self.status_override if not a.status_file else None,
                     env_run_dir=getattr(a, "testing_env_run_dir", False), library_home=getattr(a, "library_home", None),
                     read_library=False)
        if a.now is not None:
            inp.now = a.now
        self.inputs = inp
        self.read_library()
        self.look_for_others()
        self.model = build_model(self.with_library(inp))
        self.built_at = time.time()
        self.looked_at = self.looked_at or self.built_at
        self.render()

    def auto_refresh_wanted(self) -> bool:
        """Measure again without being asked? Only this machine's own snapshot, if it is missing or stale and the service is there."""
        a, m = self.args, self.model
        return (not a.status_file and not getattr(a, "testing_env_run_dir", False) and not a.no_auto_refresh and m is not None
                and (m.source.kind == "none" or m.source.stale) and act.unit_startable(act.STATUS_UNIT))

    # ---- nothing changes under the reader's hand (hands.py, D-490) ------------------------------------------------
    def on_event(self, event) -> bool:
        """Every event of the mouse, the keyboard and a touch screen, on its way to whatever it is meant for."""
        kind, now = event.get_event_type(), time.monotonic()
        if self.glass.get_can_target():            # no picture has come that took it away
            self.take_glass_away()
        if kind in (Gdk.EventType.BUTTON_PRESS, Gdk.EventType.TOUCH_BEGIN, Gdk.EventType.TOUCH_UPDATE):
            self.hands.seen(now, True)
        elif kind in (Gdk.EventType.BUTTON_RELEASE, Gdk.EventType.TOUCH_END, Gdk.EventType.TOUCH_CANCEL):
            self.hands.seen(now, False)
        elif kind in (Gdk.EventType.KEY_PRESS, Gdk.EventType.SCROLL):
            self.hands.seen(now)
        elif kind == Gdk.EventType.MOTION_NOTIFY and self.hands.down and not event.get_modifier_state() & BUTTONS:
            self.hands.seen(now, False)            # the release went to the desktop, which moved the window
        return False

    def when_quiet(self, what: str, then, alone: bool = False):
        """Do `then`, which changes what stands on the pages, as soon as nobody presses, types or scrolls. alone: not behind an open question either.
        A second one for the same `what` takes the place of the first."""
        self.waiting[what] = (then, alone)
        if not self.looking:
            self.looking = True
            self.with_the_next_picture()

    def with_the_next_picture(self) -> bool:
        """GTK lays a page out and draws it right after this moment, before it hears of another press. Built at any other time, a press in between would go to the
        old state of the page, which is still on the screen and goes away under the finger."""
        if self.get_mapped():
            self.add_tick_callback(lambda *_a: self.go_on())
        else:
            self.go_on()
        return False

    def go_on(self) -> bool:
        self.looking = False
        try:
            for what, job in list(self.waiting.items()):
                then, alone = job
                if self.hands.at_work(time.monotonic()):
                    break
                if self.waiting.get(what) is job and not (alone and self.dialog_open()):       # `then` can call when_quiet itself
                    del self.waiting[what]
                    then()
        finally:
            if self.waiting and not self.looking:
                self.looking = True
                GLib.timeout_add(QUIET_AGAIN, self.look_again)
        return False

    def look_again(self) -> bool:
        """A picture is only asked for when something can change on it: a question can stay open for hours."""
        if self.waiting and (self.hands.at_work(time.monotonic()) or self.dialog_open() and all(alone for _then, alone in self.waiting.values())):
            return True
        return self.with_the_next_picture()

    # ---- a window that stays true --------------------------------------------------------------------------------
    def on_return(self):
        """Somebody came back to this window: show the current state, not the one of the time when it was opened."""
        if self.args.screenshot or self.args.now is not None:
            return
        self.hands.seen(time.monotonic())          # a click that brings the window forward is a press on one of its buttons, too
        self.when_quiet("return", self.back_again, alone=True)

    def back_again(self):
        now = time.time()
        if not look_again(self.is_active(), False, self.looked_at, now):
            self.look_for_reports()
            return
        self.looked_at = now
        if self.busy or self.checking:             # that shows its own result, and says nothing of the updates and the games
            self.read_updates()
            self.read_library()
        else:
            self.make_true(returned=True)

    def watch(self) -> bool:
        """Every WATCH_SECONDS, for a window that stays open and in view (KI-205): nothing on it may go on reading as current when it is not."""
        a = self.args
        if a.screenshot or a.now is not None or a.status_file or self.model is None or not self.get_mapped():
            return True
        self.ages_now()                            # also behind an open question
        if not (self.busy or self.checking):
            self.when_quiet("watch", self.make_true, alone=True)
        return True

    def make_true(self, returned: bool = False):
        """A result that expired, an old snapshot, a new one from root after the PC slept: the pages are built again, each at the place where its
        reader was. Otherwise only the ages in the text move on, and what somebody is reading stays as it is. Not behind an open question ('Restart
        into ...?'): a check may ask for a password, or end with a message, and two of them at once confuse."""
        if self.busy or self.checking:             # something began while this waited: it shows its own result
            return
        now = time.time()
        old = outdated(self.model, self.built_at, now, root_files() != self.files or slept() - self.slept > 1)
        if old or (returned and self.args.status_file):
            self.reload()
        else:
            self.tell_ages(now)
            self.look_for_reports()
            if returned:
                self.read_library()
        if returned:
            self.read_updates()
        # By itself only once for each snapshot: where polkit says no (another user's session is in front), asking again changes nothing.
        if (returned or (old and self.asked_for != self.files)) and self.auto_refresh_wanted():
            self.asked_for = self.files
            self.on_refresh(interactive=False)

    def look_for_reports(self):
        """A report that was saved while the page Problems is in view, for example about the game that somebody tries once more, comes onto it."""
        if self.stack.get_visible_child_name() == "problems" and self.reports is not None and problems.files(Path.home()) != self.reports:
            self.render_page("problems")

    def ages_now(self):
        if self.args.now is None and not self.args.status_file:
            self.tell_ages(time.time())

    def tell_ages(self, now: float):
        m = self.model
        if self.source_label is not None:
            self.source_label.set_text(source_text(m.source, now) if self.advanced else simple.checked_text(m.source, now))
        if self.lifetime_row is not None:
            self.lifetime_row.set_subtitle(lifetime_now(m.attestation, now))

    def keep_still(self, name: str):
        """A page follows the keyboard to where it goes, in a quarter of a second. Not now: the page is only built again, and stays where its reader was."""
        view = self.pages[name].get_child()
        view.set_scroll_to_focus(False)
        GLib.idle_add(lambda: view.set_scroll_to_focus(True) and False)

    def go_back_to(self, places: dict[str, float], since: float | None = None) -> bool:
        """since: not if somebody has scrolled after this moment."""
        for name, value in places.items() if since is None or self.hands.rested_since(since) else ():
            self.pages[name].get_vadjustment().set_value(value)
        return False

    def dialog_open(self) -> bool:
        return hasattr(self, "get_visible_dialog") and self.get_visible_dialog() is not None

    def show_page(self, name: str | None):
        if name not in self.pages:
            return
        if name not in self.shown():               # asked for by name (--page): only the Advanced view has it. The saved choice stays
            self.on_view(True, keep=False)
        if self.stack.get_visible_child_name() == name:
            self.read_updates()                    # a click on a notice, with the page on the screen already
            self.when_quiet("problems", self.read_problems)
        self.stack.set_visible_child_name(name)

    def page_changed(self):
        name = self.stack.get_visible_child_name()
        new = name in self.unbuilt
        self.build_page(name)
        self.show_old_banner()
        self.read_updates()
        if not new:
            GLib.idle_add(self.read_problems)      # not inside the stack's own signal: the bar above would go on marking the page before

    def read_problems(self) -> bool:
        """The page Problems came into view: with the reports that are there now."""
        if self.stack.get_visible_child_name() == "problems":
            self.render_page("problems")
        return False

    def read_updates(self):
        """Ask tgos-failed-updates what updates do: each time the Updates page comes into view, on a refresh, after going back, and every
        UPDATES_AGAIN seconds while an update runs. It takes a moment (rpm-ostree's service may have to start), so the page shows what is
        known until the answer is there. Never with test data on the other pages: this page is always about this machine."""
        if self.stack.get_visible_child_name() != "updates":
            return
        if self.updates_reading:
            self.updates_again = True              # the answer on its way may be from before what just changed
            return
        a = self.args
        if a.status_file or getattr(a, "testing_env_run_dir", False):
            self.updates = upd.unavailable("Showing a status file, not this machine: what updates do here isn't read.")
            self.render_page("updates")
            return
        self.updates_reading = True

        def done(res):
            self.updates_reading = False
            if self.updates_again:
                self.updates_again = False
                self.read_updates()
                return
            new = upd.view(res)
            self.when_quiet("updates", lambda: show(new))
            if new.updating and not self.updates_timer:
                self.updates_timer = GLib.timeout_add_seconds(UPDATES_AGAIN, look_again_soon)

        def show(new):
            if new != self.updates:                # the same answer again: keep the keyboard's place on the page
                self.updates = new                 # only now: the buttons on the page work with the answer that the page shows
                self.render_page("updates")

        def look_again_soon():
            self.updates_timer = 0
            self.read_updates()
            return False
        self.run_command(upd.STATUS_COMMAND, done)

    def action_state(self, aid: str):
        for x in (self.model.actions if self.model else []):
            if x.id == aid:
                return x
        return None

    # ---- rendering --------------------------------------------------------------------------------------------
    def render(self):
        m = self.model
        self.simple = simple.build(m)
        if self.advanced:
            virtual, old = m.platform.banner, m.source.stale_reason if m.source.stale else "No platform status yet: measure this machine with Refresh."
        else:
            virtual, old = self.simple.virtual, self.simple.old
        self.virtual_banner.set_title(virtual)
        self.virtual_banner.set_revealed(bool(m.platform.is_virtual) or (not self.advanced and bool(virtual)))
        self.old = old
        self.show_old_banner()
        self.show_work()
        self.source_label = self.lifetime_row = self.hero = None
        self.unbuilt = [name for name in self.pages if name in self.shown()]
        self.build_page(self.stack.get_visible_child_name())
        self.build_later()
        for name in self.pages:
            if name not in self.shown():           # nobody can open it: do not build it, and keep nothing on it that is getting old
                for old in children(self.holders[name]):
                    self.holders[name].remove(old)
                self.page_content.pop(name, None)
                self.works.pop(name, None)
        self.ages_now()                            # the pages are built again without reading again too: for the other view
        self.focus_back()

    def build_page(self, name: str):
        """The page as it should be now, if that is still to do."""
        if name in self.unbuilt:
            self.unbuilt.remove(name)
            self.render_page(name)
            self.ages_now()

    def build_later(self):
        """The pages that nobody sees follow one by one, between two pictures of the one that somebody sees: all of them at once stopped the
        window for a third of a second (E-981). One that is opened before its turn is built then (page_changed)."""
        GLib.idle_add(lambda: self.when_quiet("the other pages", self.build_next) and False)

    def build_next(self):
        if self.unbuilt:
            name = self.unbuilt[0]
            self.build_page(name)
            self.pages[name].measure(Gtk.Orientation.VERTICAL, self.stack.get_width())         # the work of its first picture, so that it opens at once
            self.build_later()

    def show_old_banner(self):
        """The line above the pages that says that the result is old or missing. The simple Overview says it itself, with the same button."""
        s = self.model.source if self.model else None
        said = not self.advanced and self.stack.get_visible_child_name() == "overview"
        self.stale_banner.set_revealed(s is not None and (s.stale or s.kind == "none") and s.kind != "file" and not said)

    def render_page(self, name: str):
        build = {"overview": self.build_overview, "checks": self.build_checks, "games": self.build_games,
                 "updates": self.build_updates, "problems": self.build_problems, "attestation": self.build_attestation}[name]
        if not self.advanced:
            build = {"overview": self.build_simple_overview, "games": self.build_simple_games}.get(name, build)
        holder, before = self.holders[name], self.page_content.get(name)
        if name == "games":                        # the longest page: it stays as it is while it says the same
            now = self.advanced and (self.model.games, self.library_waits)
            if now and now == self.games_drawn and before is not None:
                return
            self.games_drawn = now
        way, marks, place = self.way_to_focus(before), self.marked_text(), self.pages[name].get_vadjustment().get_value()
        self.whole = bool(way or place)
        content = vbox(18)
        content.set_margin_top(18)
        content.set_margin_bottom(24)
        content.set_margin_start(12)
        content.set_margin_end(12)
        self.building, self.works[name] = name, []
        try:
            build(content)
        except Exception as exc:  # noqa: BLE001 - any program of the player can write into the folder this page reads: the security pages open all the same
            if name != "problems":
                raise
            print(f"tgos-dashboard: the page Problems could not be shown: {type(exc).__name__}: {exc}", file=sys.stderr)
            content = vbox(18, card(hbox(10, status_icon("unknown", 22), label("The saved reports couldn't be shown. The other pages still work.")), css="tgos-tile"))
        clamp = Adw.Clamp()
        clamp.set_maximum_size(1160 if self.advanced else 860)
        clamp.set_tightening_threshold(900 if self.advanced else 700)
        clamp.set_child(content)
        self.page_content[name] = clamp
        holder.add_child(clamp)
        self.keep_still(name)
        if way:
            self.set_focus(None)                   # or the stack hands the keyboard to the first thing on the new page, and the page goes there
        self.glass.set_can_target(self.get_mapped() and self.stack.get_visible_child_name() == name)
        holder.set_visible_child(clamp)
        self.look_below_the_mouse(before)
        if not holder.get_transition_running():
            self.tidy(holder)
        if before is not None:
            self.focus_again(clamp, way, marks)
            if place:
                GLib.idle_add(self.go_back_to, {name: place}, time.monotonic())

    def look_below_the_mouse(self, before: Gtk.Widget | None = None):
        """A mouse that rests lies over the new page now. GTK finds that out when the mouse moves, or when the screen asks for the next picture: until then a press goes to the button of the
        old page, which is no longer there. GTK also looks when what lies below the mouse is taken off the screen. So as soon as the new page has its place, and before GTK hears of another
        press, that is taken away for a moment: the old page if it still fades out, or the glass, on which the mouse lies when the old page went at once (E-985)."""
        clock = self.get_frame_clock()
        if not clock:                              # no window on the screen yet
            self.take_glass_away()
            return

        def drawn(clock):
            clock.disconnect(once)
            if before is not None and before.get_parent() and before.get_mapped():
                before.set_child_visible(False)
                before.set_child_visible(True)
            self.take_glass_away()
            clock.request_phase(Gdk.FrameClockPhase.FLUSH_EVENTS)
        once = clock.connect("after-paint", drawn)

    def take_glass_away(self):
        self.glass.set_can_target(False)
        self.glass.set_child_visible(False)
        self.glass.set_child_visible(True)

    def tidy(self, holder: Gtk.Stack):
        """The old state of a page goes when the new one has taken its place, and nobody still holds a button on it."""
        if holder.get_transition_running():
            return
        if self.hands.down and self.hands.at_work(time.monotonic()):
            GLib.timeout_add(QUIET_AGAIN, lambda: self.tidy(holder) and False)
            return
        for old in children(holder):
            if old is not holder.get_visible_child():
                holder.remove(old)

    def way_to_focus(self, page: Gtk.Widget | None) -> list[tuple[int, str]] | None:
        """Where on the page the keyboard is: at each step down the number of the part and what it is. None if it is somewhere else."""
        at, way = self.get_focus() if page is not None else None, []
        while at and at is not page:
            up = at.get_parent()
            if not up:
                return None
            way.insert(0, (children(up).index(at), self.said_on(at)))
            at = up
        return way if at else None

    def marked_text(self) -> tuple[str, int, int]:
        """The text in which the keyboard is, and the part of it that is marked, for example a command that somebody is about to copy."""
        at = self.get_focus()
        marked, start, end = at.get_selection_bounds() if isinstance(at, Gtk.Label) else (False, 0, 0)
        return (at.get_text(), start, end) if marked else ("", 0, 0)

    def focus_again(self, page: Gtk.Widget, way: list[tuple[int, str]] | None, marks: tuple[str, int, int] = ("", 0, 0)):
        """The page was built again: the keyboard stays on the same row or button. If that is gone, it is on none, and never on another button."""
        at = page
        for i, says in way or []:
            below = children(at)
            if i >= len(below) or self.said_on(below[i]) != says:
                return
            at = below[i]
        if way:
            at.grab_focus()
            if isinstance(at, Gtk.Label):          # GTK marks all of a text that gets the keyboard
                at.select_region(*(marks[1:] if marks[0] == at.get_text() else (0, 0)))

    def focus_back(self):
        """A button that cannot be pressed for a while loses the keyboard. Afterward it is back where it was, or at the button that every view has."""
        name, way = self.came_from
        if self.get_focus() is None and way and name in self.page_content:
            self.focus_again(self.page_content[name], way)
        if self.get_focus() is None:
            self.refresh_btn.grab_focus()

    def said_on(self, w: Gtk.Widget) -> str:
        return f"{type(w).__name__} {w.get_label() if isinstance(w, Gtk.Button) else w.get_title() if isinstance(w, Adw.PreferencesRow) else ''}"

    # what a press starts, and how the button says that it was taken
    def work_button(self, text: str, does: str, then, allowed: bool = True) -> Gtk.Button:
        """A button for something that takes a moment. While its work runs it turns, and no button starts anything else. A check that asks for no
        password leaves the others alone: it often starts by itself, and a button that turns gray under a press is one that did nothing."""
        b = Gtk.Button(label=text)
        b.set_halign(Gtk.Align.START)
        b.connect("clicked", lambda *_: then())
        one = (b, text, does, allowed)
        self.works[self.building].append(one)
        self.show_button(one)
        return b

    def show_button(self, one: tuple):
        b, text, does, allowed = one
        b.set_sensitive(allowed and not self.busy and not (self.checking and does in ("check", "attest")))
        if (self.busy and self.doing == does) or (self.checking and does == "check"):
            come = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_RIGHT, transition_duration=FADE)
            turning = spinner()
            turning.set_margin_end(8)
            come.set_child(turning)
            b.set_child(hbox(0, come, Gtk.Label(label=text)))
            b.add_css_class("tgos-working")
            b.update_property([Gtk.AccessibleProperty.LABEL], [f"{text}: working"])
            come.set_reveal_child(True)
        elif b.has_css_class("tgos-working"):
            b.remove_css_class("tgos-working")
            b.set_label(text)
            b.update_property([Gtk.AccessibleProperty.LABEL], [text])

    def show_work(self):
        for aid, name in (("attest", "attest"), ("mode_protected", "mode-protected"), ("mode_general", "mode-general")):
            st = self.action_state(aid)
            self.lookup_action(name).set_enabled(bool(st and st.enabled) and not self.busy and not (aid == "attest" and self.checking))
        works = self.busy or self.checking
        self.refresh_btn.set_sensitive(not works)
        self.refresh_look.set_visible_child_name("working" if works else "ready")
        (self.refresh_btn.add_css_class if works else self.refresh_btn.remove_css_class)("tgos-working")
        self.stale_banner.set_title(CHECKING if self.checking else self.old)
        self.stale_banner.set_button_label("" if works else "Refresh" if self.advanced else simple.AGAIN)          # no button that does nothing
        for page in self.works.values():
            for one in page:
                self.show_button(one)
        if self.hero is not None:
            self.hero.set_text(self.hero_text())

    def hero_text(self) -> str:
        """"Press "Check now"" beside a button that is gray is a step that nobody can take."""
        s = self.simple
        return s.text if not self.checking else re.sub(f'Press "{simple.AGAIN}"\\. It takes a few seconds\\.|Check now to see where it stands\\.', CHECKING, s.text)

    # the simple view: what simple.py says, drawn
    def code_label(self, x: simple.Item) -> Gtk.Label | None:
        if not x.code:
            return None
        code = label(x.code, "dim-label", "tgos-section-note", wrap=False)
        code.set_tooltip_text("The name of this check in the Advanced view and in the help pages")
        return code

    def item_row(self, x: simple.Item) -> Adw.ActionRow:
        row = action_row("", "", x.look or None)
        row.set_use_markup(True)
        row.set_title(GLib.markup_escape_text(x.title))
        if x.said:
            row.set_subtitle(marked(x.said))
        if "What to do" in x.said:                                   # something to follow: as easy to read as the rest, not small and gray
            row.add_css_class("tgos-read")
        if x.code:
            row.add_suffix(self.code_label(x))
        return row

    def finding_row(self, x: simple.Item) -> Adw.PreferencesRow:
        """Something that is wrong: what to do about it is as easy to read as the rest of the page, and can be selected to copy a command."""
        words = vbox(4, label(x.title, "heading"))
        words.set_hexpand(True)
        for text in (x.text, x.do):
            if text:
                words.append(rich_label(marked(text)))
        icon = status_icon(x.look, 20)
        icon.set_valign(Gtk.Align.START)
        return words_row(x.title, hbox(12, icon, words, self.code_label(x)))

    def build_simple_overview(self, box: Gtk.Box):
        s = self.simple
        self.hero = label(self.hero_text())
        look = status_icon(s.look, 48)
        if s.look == "pass":                       # everything is fine: TGOS's own shield, in its colors
            look = Gtk.Image.new_from_icon_name(APP_ID)
            look.set_pixel_size(64)
            look.set_tooltip_text(STATUS_LABEL["pass"])
        look.set_valign(Gtk.Align.START)
        parts = [label(s.title, "tgos-hero-title"), self.hero]
        b = None
        if s.button == "protected" and (st := self.action_state("mode_protected")) and st.enabled:
            b = self.work_button(simple.TO_PROTECTED, "mode-protected", lambda: self.on_mode("protected"))
        elif s.button:
            b = self.work_button(simple.AGAIN, "check", self.on_refresh)
        if b is not None:
            b.add_css_class("suggested-action")
            parts.append(b)
        if when := simple.checked_text(self.model.source, self.built_at):
            self.source_label = label(when, "dim-label", "tgos-section-note")
            parts.append(self.source_label)
        words = vbox(8, *parts)
        words.set_hexpand(True)
        box.append(with_margins(hbox(20, look, words), 6))
        attention = [x for x in s.attention if not LIBRARY_NOTE.match(x.title)]             # it stands on the page Games
        if attention:
            g = group("What needs your attention")
            for x in attention:
                g.add(self.finding_row(x))
            box.append(g)
        if s.help:
            box.append(help_group(s.help))
        self.add_login_switch(box)
        if s.parts:
            g = group("What was checked")
            for x in s.parts:
                g.add(self.item_row(x))
            box.append(g)
        elif self.checking:
            box.append(waiting_group("What was checked", "Checking this PC.", 5))
        if s.notes:
            g = group(plain.NOTES_TITLE, simple.about_notes(s.notes))
            for x in s.notes:
                g.add(self.item_row(x))
            box.append(g)
        box.append(label("Want every check and all the technical details? Turn on Advanced at the top right.", "dim-label", "tgos-section-note"))

    def build_simple_games(self, box: Gtk.Box):
        gv = self.model.games
        box.append(card(label(simple.GAMES_INTRO), css="tgos-tile"))
        if not gv.available:
            box.append(card(hbox(10, status_icon("unknown", 20), label(gv.message)), css="tgos-tile"))
            return
        if gv.untrusted:                           # KI-106: any program of this user can choose the list
            box.append(card(hbox(10, status_icon("fail", 20), label(f"This isn't TGOS's own list of games: it was chosen with {gv.untrusted}. Don't rely on this page.")), css="tgos-tile"))
        lib = gv.library
        if not lib.read and self.library_waits:
            box.append(waiting_group("Your games on this PC", READING, 3))
        if lib.read:
            yours = group("Your games on this PC", lib.message)
            for gm in (x for x in gv.items if x.on_this_pc):
                how = "".join(f" ({x})" for x in (f"played through {gm.played_through}" if gm.played_through else "", gm.installed_as, "" if gm.whole else _games.NOT_WHOLE) if x)
                yours.add(action_row(f"{gm.title}{how}: {simple.game_headline(gm)}", simple.game_text(gm, self.simple), simple.game_look(gm)))
            if lib.unsure:
                yours.add(action_row(_games.UNSURE, _games.in_quotes(lib.unsure), "unknown"))
            if lib.not_listed:
                yours.add(action_row("Not on TGOS's list", f"{_games.in_quotes(lib.not_listed)}\n{_games.NOT_LISTED_HELP}"))
            for p in lib.problems:
                yours.add(action_row("Couldn't read", p, "unknown"))
            box.append(yours)
        for note in (n.text for n in self.model.notices if LIBRARY_NOTE.match(n.text)):
            before = note.startswith("The games from before")
            what = "Some of your games" if note.startswith("Some") else "Your games" if before else "Only Steam's games are shown. The games of the other launchers" if lib.read else "Your games"
            why = " in time. Their disk was probably asleep, or it isn't connected." if "took longer" in note else f". In technical words: {note}"
            b = Gtk.Button(label="Try again")
            b.connect("clicked", lambda *_: self.on_library_again())
            b.set_halign(Gtk.Align.START)
            box.append(note_card("unknown", f"{what} couldn't be read{' again' if before else ''}{why}{' These are the games from before.' if before and 'took longer' in note else ''}", b))
        g = group("All games on this list" if gv.untrusted else "All games on TGOS's list")
        for head, games in simple.all_games(gv.items, self.simple):
            row = details_row(head.title, head.text, head.look)
            self.fill_when_opened(row, lambda row, games=games: [row.add_row(action_row(x.title, x.text)) for x in games])
            self.keep_open(row, f"games {head.title}")
            g.add(row)
        box.append(g)
        for p in gv.problems:
            box.append(label(f"Game list problem: {p}", "warning"))
        box.append(label("The Advanced view shows what each publisher said, with sources and dates.", "dim-label", "tgos-section-note"))

    # the Advanced view
    def build_overview(self, box: Gtk.Box):
        m = self.model
        for n in m.notices:
            st = {"error": "fail", "warning": "warn"}.get(n.level, "unknown")
            box.append(card(hbox(10, status_icon(st, 20), label(n.text)), css="tgos-tile"))
        v = m.verdict
        parts = [headline(status_icon(v.status, 32), label("Easy Anti-Cheat Linux v2 platform requirements", "tgos-tile-title"),
                          label(v.label, "tgos-verdict-label", STATUS_CSS.get(v.status, "")),
                          badges=[provenance_badge("local")] + ([flag_badge("VIRTUAL MACHINE", "tgos-virtual", m.platform.banner)] if v.virtual else []))]
        if v.failing:
            parts.append(label("Failing: " + "; ".join(f"{f['id']} {f['title']}" for f in v.failing), "error"))
        if v.unknown or v.not_evaluated:
            parts.append(label("Not determined: " + ", ".join(v.unknown + v.not_evaluated), "warning"))
        parts.append(label(v.scope, "dim-label", "tgos-section-note"))
        if v.note:
            parts.append(label(v.note, "dim-label", "tgos-section-note"))
        self.source_label = label(source_text(m.source, self.built_at), "dim-label", "tgos-section-note")
        parts.append(self.source_label)
        box.append(card(*parts, spacing=8, css="tgos-verdict"))

        # boot mode
        md = m.mode
        mode_head = headline(status_icon(md.status, 24), label("Current boot mode", "tgos-tile-title"), label(md.label, "title-3"),
                             badges=[basis_badge("MEASURED", BASIS["measured"][2]), provenance_badge("local")])
        btns = vbox(8)
        reasons = []
        for target in ("protected", "general"):
            st = self.action_state(f"mode_{target}")
            b = self.work_button(st.label if st else target, f"mode-{target}", lambda t=target: self.on_mode(t), bool(st and st.enabled))
            b.set_tooltip_text(st.reason if st else "")
            if target == "protected" and st and st.enabled:
                b.add_css_class("suggested-action")
            btns.append(b)
            if st and not st.enabled and st.reason not in reasons:
                reasons.append(st.reason)
        if reasons:
            btns.append(label(" ".join(reasons), "dim-label", "tgos-section-note"))
        box.append(card(mode_head, label(f"{md.source_check}: {md.detail}", "tgos-mono"),
                        label(md.explanation, "dim-label", "tgos-section-note"), btns, spacing=8, css="tgos-tile"))

        # this PC's TPM, board and Secure Boot certificates (shown only; tgos.status.tpminfo, boardinfo, sbcerts: D-047, D-048, D-080)
        tp, bd = m.tpm, m.board
        box.append(info_card("This PC's TPM", tp.status, tp.text + (f", firmware {tp.firmware}" if tp.firmware else ""), [], tp.notes,
                             tp.note))
        box.append(info_card("This PC's board and BIOS", bd.status, bd.text,
                             [f"Kernel DMA Protection: {bd.dma_protection}"] if bd.dma_protection else [], bd.notes, bd.note))
        sc = m.secure_boot_certs
        box.append(info_card("Secure Boot certificates", sc.status, sc.text, sc.lines, sc.notes, sc.note))
        if m.guards:                                                        # only about what may be off (tgos.status.guards, D-473)
            box.append(info_card("TGOS's own guards", "warn", "At least one of them may be off.", [], m.guards, GUARDS_NOTE))

        # tiles
        fb = Gtk.FlowBox()
        fb.set_selection_mode(Gtk.SelectionMode.NONE)
        fb.set_homogeneous(True)
        fb.set_max_children_per_line(4)
        fb.set_min_children_per_line(1)
        fb.set_column_spacing(12)
        fb.set_row_spacing(12)
        for t in m.summary:
            title = hbox(6, status_icon(t.status, 18), label(t.title, "tgos-tile-title", max_chars=22))
            badges = hbox(4)
            for b in t.bases:
                badges.append(basis_badge(b.label, b.tooltip))
            badges.append(provenance_badge(t.provenance))
            if t.virtual:
                badges.append(flag_badge("VIRTUAL", "tgos-virtual", "Result describes virtual hardware"))
            c = card(title, status_word(t.status, t.status_label), label(t.text, max_chars=26), badges, spacing=6,
                     css="tgos-tile")
            c.set_tooltip_text(t.detail or t.text)
            fb.append(c)
        box.append(fb)

        # problems
        g = group("Failed and warning checks", "Every check that did not pass, with the remediation reported by the policy engine.")
        notes = [r for r in m.problems if r.plain]
        failed = [r for r in m.problems if not r.plain]
        if not failed:
            g.add(action_row("No failed or warning checks" + (", apart from the notes below" if notes else ""), "" if m.groups else "No status data.",
                             not_green("pass", m.source.stale) if m.groups else "unknown"))
        for r in failed:
            row = self.check_row(r)
            if r.status != "pass" and not r.remediation:
                row.set_subtitle(r.detail + "\nRemediation: none needed (informational).")
            g.add(row)
        box.append(g)
        if notes:
            g = group(plain.NOTES_TITLE, plain.NOTES_TEXT)
            for r in notes:
                g.add(self.check_row(r))
            box.append(g)
        self.add_login_switch(box)
        self.add_legend(box)

    def add_login_switch(self, box: Gtk.Box):
        """For whoever gets the notice at each login, or has switched it off (tgos.dashboard.notice). Nobody else needs it."""
        inp = self.inputs
        if inp.status is None or inp.status_source not in ("helper", "pkexec"):          # a file, or made-up data: not about this person's logins
            return
        try:
            on = notice.login_notice_on(Path.home())
        except OSError:
            return
        if on and notice.notice_for(inp.status) is None:
            return
        row = Adw.SwitchRow(title="Tell me at login", subtitle="While something here isn't met, a notice says so when you log in.")
        row.set_active(on)
        said = row.connect("notify::active", lambda *_: self.on_login_notice(row, said))
        g = group("")
        g.add(row)
        box.append(g)

    def on_login_notice(self, row: Gtk.Widget, said: int):
        on = row.get_active()
        try:
            notice.set_login_notice(Path.home(), on)
        except OSError as exc:
            self.toast(f"Couldn't save the setting: {exc.strerror or exc}")
            row.handler_block(said)                                    # the switch goes back, and that is no press
            row.set_active(not on)
            row.handler_unblock(said)
            return
        self.toast("You'll get the notice at login." if on else "No more notice at login.")

    def add_legend(self, box: Gtk.Box):
        lg = self.model.legend
        g = group("How to read the badges", "Basis = where a result comes from. Provenance = who evaluated it.")
        for b in lg["basis"]:
            row = action_row(b["label"], b["text"])
            row.add_prefix(basis_badge(b["label"]))
            g.add(row)
        for p in lg["provenance"]:
            row = action_row(p["title"], p["text"])
            row.add_prefix(provenance_badge(p["kind"]))
            g.add(row)
        gt = lg.get("gating")
        if gt:
            row = action_row(gt["label"].title(), f"{gt['text']} Checks: {', '.join(gt['checks'])}.")
            row.add_prefix(flag_badge(gt["label"], "tgos-gating", gt["text"]))
            g.add(row)
        box.append(g)

    def build_checks(self, box: Gtk.Box):
        m = self.model
        if not m.groups:
            box.append(card(label("No status data. Use Refresh to measure this machine."), css="tgos-tile"))
        box.append(label("Local verification by the TGOS policy engine (tgos status). Each row shows its status, "
                         "basis and provenance.", "dim-label"))
        for gr in m.groups:
            g = group(gr.title, f"Group status: {STATUS_LABEL[gr.status]}")
            for r in gr.rows:
                g.add(self.check_row(r, m.source.stale))
            box.append(g)
        self.add_legend(box)

    def build_games(self, box: Gtk.Box):
        gv = self.model.games
        title = "Platform readiness is not game availability"
        intro = card(hbox(10, status_icon("unknown", 22), label(title, "title-4")),
                     label(gv.disclaimer.replace(title + ". ", "", 1)),
                     label("Each game shows two separate facts: (1) whether THIS machine satisfies the platform "
                           "requirement profile, measured locally (and, if available, attested); (2) the publisher-"
                           "authorization / review status from the TGOS compatibility list.", "dim-label"),
                     spacing=8, css="tgos-tile")
        box.append(intro)
        if not gv.available:
            box.append(card(hbox(10, status_icon("unknown", 20), label(gv.message)), css="tgos-tile"))
            return
        box.append(label(gv.message, "dim-label"))
        for p in gv.problems:
            box.append(label(f"Game list problem: {p}", "warning"))
        # Your games first: the listed games of this user's libraries (Steam and the other launchers), with the same advice as `tgos games` (tgos.games.advice).
        lib = gv.library
        if not lib.read and self.library_waits:
            box.append(waiting_group("Your games on this PC", READING, 3))
        if lib.read:
            # the same colors as the review status below: only a recorded whole match is green
            advice_status = {"verified": "pass", "open": "warn", "pending": "warn", "windows": "fail", "unknown": "unknown"}
            yours = group("Your games on this PC", lib.message)
            mine = [gm for gm in gv.items if gm.on_this_pc]
            for gm in mine:
                via = f" (played through {gm.played_through})" if gm.played_through else ""
                how = "".join(f" ({x})" for x in (gm.installed_as, "" if gm.whole else _games.NOT_WHOLE) if x)
                yours.add(action_row(f"{gm.title}{via}{how}: {gm.advice_headline}", gm.advice, advice_status.get(gm.advice_kind, "unknown")))
            if lib.unsure:
                yours.add(action_row(_games.UNSURE, _games.in_quotes(lib.unsure), "unknown"))
            if lib.not_listed:
                yours.add(action_row("Not on TGOS's list", f"{_games.in_quotes(lib.not_listed)}\n{_games.NOT_LISTED_HELP}"))
            for p in lib.problems:
                yours.add(action_row("Couldn't read", p, "unknown"))
            box.append(yours)
        g = group("Every game on this list" if gv.untrusted else "Every game on TGOS's list", "Click a game to see what its publisher said and what was measured on this PC.")

        def one(gm) -> Adw.ExpanderRow:
            row = details_row(gm.title, f"{gm.publisher} - anti-cheat: {', '.join(gm.anti_cheat_names) or 'no anti-cheat listed'}. {gm.publisher_status_label}",
                              PUBLISHER_LOOK.get(gm.publisher_status_kind, "unknown"))
            if gm.on_this_pc and gm.played_through:
                row.add_suffix(flag_badge("PLAYED THROUGH A GAME ON THIS PC", "tgos-installed",
                                          f"Played through {gm.played_through}, which is in your Steam library. It has no entry of its own there."))
            elif gm.on_this_pc:
                row.add_suffix(flag_badge("ON THIS PC", "tgos-installed", "Found in your game library"))
            self.fill_when_opened(row, lambda row, gm=gm: self.add_game(row, gm))
            if self.args.screenshot:                          # a picture shows all there is
                row.set_expanded(True)
            else:
                self.keep_open(row, f"game {gm.id}")
            return row
        self.add_in_steps(g, [lambda gm=gm: one(gm) for gm in gv.items])
        box.append(g)

    def add_in_steps(self, g: Adw.PreferencesGroup, rows: list):
        """A long list: as many rows as a tall screen holds, and the ones below a few at a time as soon as the page stands there. Drawing 124 rows for
        the first time stopped the window for a fifth of a second (E-981). All at once where the reader was further down, and for a picture."""
        rest = rows[len(rows) if self.whole or self.args.screenshot else AT_ONCE:]
        for row in rows[:len(rows) - len(rest)]:
            g.add(row())
        if not rest:
            return

        def more() -> bool:
            if not g.get_root():                   # another state of the page has taken its place
                return False
            for row in rest[:STEP]:
                g.add(row())
            del rest[:STEP]
            return bool(rest)

        def there(*_):
            g.disconnect(waits)
            GLib.timeout_add(2 * FADE, lambda: GLib.timeout_add(30, more) and False)          # not while the page fades in
        waits = g.connect("map", there)

    def fill_when_opened(self, row: Adw.ExpanderRow, fill):
        """What stands in the row is made when somebody opens it: 124 games with all their lines took seconds to lay out."""
        filled = []

        def opened(r, *_):                         # not `row`: a row whose handler holds it goes only when Python looks for such circles, a hundred pages later
            if r.get_expanded() and not filled:
                filled.append(True)
                fill(r)
        row.connect("notify::expanded", opened)

    def add_game(self, g: Adw.ExpanderRow, gm):
        pr = action_row("Platform readiness on this machine", gm.platform.label, gm.platform.status)
        pr.add_suffix(provenance_badge("local"))
        if gm.virtual_platform and gm.platform.state in ("satisfied", "not_satisfied", "not_evaluated"):
            pr.add_suffix(flag_badge("VIRTUAL MACHINE", "tgos-virtual", self.model.platform.banner))
        g.add_row(pr)
        if gm.attested is not None:
            ar = action_row("Platform readiness (remote attestation)", gm.attested.label, gm.attested.status)
            ar.add_suffix(provenance_badge("verifier"))
            g.add_row(ar)
        pub = action_row("Publisher authorization / review status", gm.publisher_status_label,
                         PUBLISHER_LOOK.get(gm.publisher_status_kind, "unknown"))
        pub.add_suffix(label(gm.publisher_status, "dim-label", "tgos-mono", wrap=False))
        g.add_row(pub)
        if gm.blocker:
            g.add_row(action_row("Why", gm.blocker))
        for t in gm.trust:          # D-096: the publisher's words from the game list, then what tgos status measured here
            g.add_row(action_row(f"Publisher on {', '.join(t.signal_names)}: {t.label}",
                                 f"{t.by}, {t.date}: {t.said} Source: {t.source}"))
            tr = action_row(f"This PC, for {', '.join(t.signal_names)}", f"{t.this_pc} {t.meaning}", t.this_pc_status)
            tr.add_suffix(provenance_badge("local"))
            g.add_row(tr)
        if not gm.profile:
            prof = "none"
        elif gm.profile_title and gm.profile_title != gm.profile:
            prof = f"{gm.profile_title} ({gm.profile})"
        else:
            prof = gm.profile
        req = ", ".join(gm.platform.required)
        g.add_row(action_row("Requirement profile", prof + (f": {req}" if req else "")))
        meta = f"Last reviewed {gm.last_reviewed}" + (("; sources: " + " ".join(gm.sources)) if gm.sources else "")
        g.add_row(action_row("Review", meta))

    def build_updates(self, box: Gtk.Box):
        u = self.updates
        help_link = link_button(upd.HELP_URL, "Help page: when something goes wrong")
        if u.state == "loading":
            box.append(waiting_group("This PC runs", u.message, 3))
            box.append(help_link)
            return
        if u.state != "ok":
            box.append(card(hbox(10, status_icon("unknown", 22), said(u.message)), css="tgos-tile"))
            self.add_help(box, u.message)
            box.append(help_link)
            return

        def restart_button() -> Gtk.Button:
            return self.work_button("Restart now...", "restart", self.on_restart)

        parts = [vbox(2, label("This PC runs", "tgos-tile-title"), label(u.running, "tgos-verdict-label"))]
        for text in (u.follows, u.updating_text):
            if text:
                parts.append(said(text, "dim-label" if text == u.follows else "heading"))
        for text in u.news():
            parts.append(said(text, "heading" if text in (u.check, u.not_written, u.trouble, u.ready, u.next_start) else ""))
        if u.restart:
            parts.append(restart_button())
        if u.daily:
            parts.append(said(u.daily, "dim-label", "tgos-section-note"))
        if u.release_url:
            parts.append(link_button(u.release_url, "What's new in this version"))
        box.append(card(*parts, spacing=8, css="tgos-verdict"))

        self.add_help(box, " ".join((u.follows, u.updating_text, *u.news(), u.daily, u.back_text, u.skipped_note, u.skipped_do)))

        parts = [label("Did something stop working after an update?", "title-4"), said(u.back_text)]
        if u.back == "possible":
            b = self.work_button(f"Go back to TGOS {u.keep}..." if u.back_restart else f"Keep TGOS {u.keep}...", "back", self.on_back)
            parts += [label(upd.KEPT.format(keep=u.keep), "dim-label"), b]
        box.append(card(*parts, spacing=8, css="tgos-tile"))

        box.append(card(label("If the PC doesn't reach the desktop after an update", "title-4"), label(upd.NOT_STARTING), help_link,
                        spacing=8, css="tgos-tile"))
        g = group("Versions that updates skip on this PC", "Versions that failed to start here, that you left, or that are older than the one that ran. Newer versions aren't skipped.")
        for text in u.skipped:
            g.add(action_row(text))
        if not u.skipped and not u.skipped_note:
            g.add(action_row("None"))
        for text in (u.skipped_note, u.skipped_do):
            if text:
                g.add(words_row(text.replace("`", ""), said(text)))
        box.append(g)

    def add_help(self, box: Gtk.Box, words: str):
        """How to do what the page asks for with these words. The Advanced view's readers know."""
        if not self.advanced and (entries := simple.help_for(words)):
            box.append(help_group(entries))

    def build_problems(self, box: Gtk.Box):
        """Saved reports about games that quit and crashes of the PC (tgos.problems; E-530, D-255): this person's own and root's, newest first.
        Always about this machine, so not with test data on the other pages. Every text in a report is data and is shown as it is, never read as markup."""
        a = self.args
        if a.status_file or getattr(a, "testing_env_run_dir", False):
            box.append(card(hbox(10, status_icon("unknown", 22), label("Showing a status file, not this machine: the reports about this PC aren't read.")),
                            css="tgos-tile"))
            return
        home = Path.home()
        self.reports = problems.files(home)
        found, bad = problems.read_all(home)
        closed, damaged = [x for x in bad if x.startswith(problems.CLOSED)], [x for x in bad if not x.startswith(problems.CLOSED)]
        todo = []                                  # what keeps new reports from being saved, or shown
        if full := shutil.disk_usage(home).free < FULL:
            todo.append("The disk is full, so TGOS can't save new reports. Free some space.")
        for x in closed:
            folder = _games.shown_path(str(problems.user_dir(home).parent), home)
            todo.append(f"TGOS can't open {x.partition(':')[0]}. " + (f"In Terminal, run `mv {folder} {folder}-old`. TGOS then starts a new folder." if "your" in x else "Report it to TGOS."))
        for x in todo:
            box.append(note_card("warn", x))
        there = problems.to_show(found)
        for p in there[:1]:
            self.opened.add(p.id)                  # a newer one can push it down while somebody reads it: its row is then open
            box.append(card(label(p.title, "title-3"), label(problems.local_time(p.time), "dim-label"), *self.report_body(p, home), spacing=8, css="tgos-verdict"))
            todo += self.report_text([p.summary, *(x for s in p.sections if s.heading != DETAILS for x in s.lines)])
        self.add_help(box, " ".join(todo))
        if there[1:]:
            g = group("Earlier")
            for p in there[1:]:
                row = details_row(p.title, problems.local_time(p.time))
                row.add_row(words_row(p.title, vbox(8, *self.report_body(p, home))))
                self.keep_open(row, p.id)
                g.add(row)
            box.append(g)
        if len(there) < len(found):
            box.append(label(f"Only the newest {len(there)} reports are shown.", "dim-label", "tgos-section-note"))
        if not found and not bad and not full:
            box.append(note_card("pass", "Nothing here: TGOS hasn't saved any reports about a game, a program or a crash on this PC."))
        if bad and self.advanced:
            g = group("Couldn't be read")
            for text in bad[:10]:
                g.add(action_row(text))
            box.append(g)
        elif damaged:
            box.append(note_card("unknown", f"{simple.counted(len(damaged), 'saved report is', 'saved reports are')} damaged and can't be shown. That can happen when the PC goes off while one is being saved. "
                                            "There's nothing for you to do."))

        if whygame.gamelogs.unread(whygame.epic_logs(home)):
            box.append(note_card("unknown", whygame.UNREAD))
        if os.path.lexists(whygame.names_mark(home)):
            box.append(note_card("unknown", whygame.NEW_NAMES))
        on = whygame.notices_on(home)
        b = Gtk.Button(label="Turn these notices off" if on else "Turn these notices on")
        b.connect("clicked", lambda *_: self.on_game_notices(not on))
        self.notices_btn = b
        b.set_halign(Gtk.Align.START)
        box.append(card(label("When a game or program closes by itself", "title-4"), label(problems.ABOUT),
                        label("TGOS shows a notice when a program or a game crashes, when a game can't start, and when the PC's memory or the graphics card is why it closed. If the same one keeps crashing, the later reports are only saved here." if on else "The notices are off, also the ones about the graphics card. The reports are still saved here."), b, spacing=8, css="tgos-tile"))

    def report_text(self, lines: list[str], ours: bool = False) -> list[str]:
        """Markup for lines of a report; an address in one is no link (D-255). `ours`: lines that quote no log, so `a command` in them is one. In the simple view the advice of the policy engine, which a report quotes, is in its words."""
        pairs = [(line, "") for line in lines] if self.advanced else simple.report_lines(lines)
        return [(with_commands if ours else GLib.markup_escape_text)(as_it_is) + marked(said) for as_it_is, said in pairs]

    def report_body(self, p: problems.Problem, home: Path) -> list[Gtk.Widget]:
        """What a report says, below its title and its time. The technical part is closed until somebody opens it."""
        parts = [rich_label(x) for x in self.report_text([p.summary])]
        now = local_boot_id()
        if p.kind == "graphics" and p.boot_id and now and p.boot_id != now:
            parts.insert(0, label("This is over: the PC has been restarted since then, so the graphics card started fresh. The steps below are for the next time.", "tgos-tile-title"))
        for s in p.sections:
            lines = [rich_label(x) for x in self.report_text(s.lines, s.heading == STEPS)]
            head = Gtk.Expander(label=DETAILS) if s.heading == DETAILS else label(s.heading, "tgos-tile-title")
            head.set_margin_top(10)
            if s.heading == DETAILS:
                head.set_child(with_margins(vbox(8, *lines), 8))
                self.keep_open(head, f"{p.id} {DETAILS}")
                lines = []
            parts += [head, *lines]
        b = Gtk.Button(label="Copy this report")
        b.connect("clicked", lambda b, *_: self.on_copy(p, b))
        copy = hbox(10, b, label("Read it before you post it.", "dim-label", wrap=False))
        copy.set_margin_top(8)
        return [*parts, copy,
                label(f"{problems.written_by(p)} {problems.where(p, home)}".strip(), "dim-label", "tgos-section-note", selectable=True)]

    def check_row(self, r: CheckRow, stale: bool = False) -> Adw.ActionRow | Adw.ExpanderRow:
        row = check_row(r, stale)
        if r.plain:
            self.keep_open(row, f"check {self.building} {r.id}")
        return row

    def keep_open(self, row: Gtk.Widget, key: str):
        """The page is built again while somebody reads it, for a new report or a new check: what the reader opened stays open."""
        row.set_expanded(key in self.opened)
        row.connect("notify::expanded", lambda r, *_: (self.opened.add if r.get_expanded() else self.opened.discard)(key))

    def on_copy(self, p: problems.Problem, b: Gtk.Button):
        """For a forum or a friend. Nothing in a report is opened or run (D-255)."""
        self.get_clipboard().set(problems.as_text(p))
        words = "Copy this report"
        b.set_size_request(b.get_width(), -1)                       # it doesn't move under the pointer
        b.set_label("Copied")
        GLib.timeout_add(2000, lambda: b.set_label(words) and False)
        self.toast("Copied.")

    def on_game_notices(self, on: bool):
        try:
            whygame.set_notices(Path.home(), on)
        except OSError as exc:
            self.toast(f"Couldn't save the setting: {exc.strerror or exc}")
            return
        self.render_page("problems")
        self.notices_btn.grab_focus()
        self.toast("Notices are on." if on else "Notices are off.")

    def build_attestation(self, box: Gtk.Box):
        m = self.model
        a = m.attestation
        badges = [] if a.not_set_up else [provenance_badge("verifier")]
        if a.verifier_mode:
            badges.append(flag_badge(a.verifier_mode.upper(), "tgos-dev", "Verifier mode reported in the signed result"))
        if a.tpm_virtual:
            badges.append(flag_badge("VIRTUAL TPM", "tgos-virtual", a.tpm_label))
        elif a.platform_virtual:
            badges.append(flag_badge("VIRTUAL MACHINE", "tgos-virtual", a.virtualization_text))
        parts = [headline(status_icon(a.status, 32), label("Remote attestation" if a.not_set_up else "Last remote attestation", "tgos-tile-title"),
                          label(a.headline, "title-3", STATUS_CSS.get(a.status, "")), badges=badges)]
        if a.explanation:
            parts.append(label(a.explanation))
        st = self.action_state("attest")
        btn = self.work_button("Run attestation", "attest", self.on_attest, bool(st and st.enabled))
        btn.set_tooltip_text(st.reason if st else "")
        if not a.not_set_up:             # without a verifier the button could never work
            parts.append(hbox(10, btn, label(st.reason if st else "", "dim-label")))
        box.append(card(*parts, spacing=8, css="tgos-verdict"))
        if a.not_set_up:
            box.append(self.no_verifier_details(a, st.reason if st else ""))

        if a.present and not a.not_set_up:
            g = group("Result")
            # PASS only when the PINNED verifier key verified the signature (model.signature_status; review verifier-4)
            g.add(action_row("Signature", f"{a.signature_text}. {a.key_text}"
                             + (f" Key fingerprint (SHA-256): {a.key_fingerprint}" if a.key_fingerprint else ""),
                             a.signature_status))
            if a.usable:
                g.add(action_row("Verifier", f"{a.verifier_name} {a.verifier_version} - mode {a.verifier_mode}"))
                g.add(action_row("TPM trust", a.tpm_label, "warn" if a.tpm_virtual or a.platform_virtual else ("pass" if a.tpm_trust == "physical" else "unknown")))
                g.add(action_row("EAC Linux v2 verdict (verifier)", a.state_label + a.reasons,
                                 a.status))
                g.add(action_row("Issued", a.issued_at_text or "unknown"))
                # PROTO-2: a result is current only within its signed lifetime; none = never current
                self.lifetime_row = action_row("Signed lifetime", a.lifetime_text, a.lifetime_status)
                g.add(self.lifetime_row)
                g.add(action_row("Describes the current boot?", a.freshness_text,
                                 {True: "pass", False: "warn", None: "unknown"}[a.same_boot]))
                if a.virtualization_text:   # L1: WARN/FAIL VIRT-1 = virtual; UNKNOWN = the attester's unbound claim
                    g.add(action_row("Virtualization (attested result)", a.virtualization_text,
                                     "warn" if a.platform_virtual else "unknown"))
                g.add(action_row("Attested boot mode", a.boot_mode + ("" if a.mode_matches is not False else " (differs from the current boot)"),
                                 {True: "pass", False: "warn", None: "unknown"}[a.mode_matches]))
                g.add(action_row("Attested platform", a.platform_text))
                for n in a.notes:
                    g.add(action_row("Note", n, "warn"))
            if a.path:
                g.add(action_row("Result file", a.path))
            box.append(g)
            if a.disclaimer:
                box.append(card(label("Verifier disclaimer (verbatim from the signed result)", "tgos-tile-title"),
                                label(a.disclaimer), spacing=6, css="tgos-tile"))
        if a.last_run:
            lr = a.last_run
            txt = ("completed: " + str(lr.get("state"))) if lr.get("ok") else ("FAILED: " + str(lr.get("error")))
            g = group("Last attestation run (tgos-attest.service)")
            g.add(action_row(f"Verifier {lr.get('verifier_url')}", txt, "pass" if lr.get("ok") else "fail"))
            box.append(g)
        if a.usable and a.checks:
            desc = "From the TPM-signed quote and event log; the verifier signed these results."
            if a.same_boot is False or a.mode_matches is False:
                desc = (f"These results describe the ATTESTED boot ({a.boot_mode}, issued {a.issued_at_text}), "
                        "not the current boot. " + desc)
            elif not a.current:
                desc = f"NOT CURRENT ({a.lifetime_text}): shown as history. " + desc
            g = group("Checks evaluated by the verifier", desc)
            for r in a.checks:
                g.add(self.check_row(r, not a.current))
            box.append(g)

    def no_verifier_details(self, a, reason: str) -> Adw.PreferencesGroup:
        """What the page says to a person who wants to know more, on a PC without a verifier (D-258)."""
        g = group("")
        row = details_row("Technical details", "For people who run a verifier of their own.")
        row.add_row(action_row("Verifier", f"{reason} To use a verifier of your own, set VERIFIER_URL and VERIFIER_PUBLIC_KEY there."))
        if a.present:
            row.add_row(action_row("Signature of the saved result", f"{a.signature_text}. {a.key_text}"
                                   + (f" Key fingerprint (SHA-256): {a.key_fingerprint}" if a.key_fingerprint else ""), a.signature_status))
            if a.path:
                row.add_row(action_row("Result file", a.path))
        self.keep_open(row, "verifier")
        g.add(row)
        return g

    # ---- actions ----------------------------------------------------------------------------------------------
    def set_busy(self, busy: bool, doing: str = ""):
        """Something that a button started has begun or ended, and no other may start meanwhile."""
        if busy:
            self.keep_place()
        self.busy, self.doing = busy, doing if busy else ""
        self.show_state()
        if not busy:
            self.focus_back()

    def keep_place(self):
        name = self.stack.get_visible_child_name()
        self.came_from = (name, self.way_to_focus(self.page_content.get(name)))

    def show_state(self):
        """Only what a press changes: the buttons, and the line that says what runs. The pages stay as they are, with what their reader opened."""
        if self.model:
            self.show_work()
            self.ages_now()
            if not self.advanced and not self.simple.parts:          # never checked: the shape of the result until it is there
                self.render_page("overview")

    def toast(self, text: str):
        t = Adw.Toast.new(GLib.markup_escape_text(text))
        t.set_timeout(8)
        self.toasts.add_toast(t)

    def alert(self, heading: str, body: str):
        if simple.REPORT in body:
            body += f"\n\n{simple.REPORT_HELP[1]}"
        modern = hasattr(Adw, "AlertDialog")
        d = Adw.AlertDialog.new(heading, body) if modern else Adw.MessageDialog.new(self, heading, body)
        if "`" in body:
            d.set_body(with_commands(body))        # before the next line: from there on it is read as markup
            d.set_body_use_markup(True)
        d.add_response("ok", "OK")
        d.present(self) if modern else d.present()

    def run_command(self, argv: list[str], done):
        print(f"[dashboard] running: {' '.join(argv)}", file=sys.stderr, flush=True)
        try:
            launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_PIPE)
            if argv[:1] == [act.PKEXEC]:   # it refuses to run for somebody whose login shell is not in /etc/shells, e.g. Homebrew's zsh (review ENV-1)
                launcher.setenv("SHELL", "/usr/bin/bash", True)
            elif argv[:1] == [upd.PROGRAM]:   # it finds rpm-ostree and systemctl by name: the system's, not ones in the user's PATH
                launcher.setenv("PATH", "/usr/bin:/usr/sbin", True)
            proc = launcher.spawnv(argv)
        except GLib.Error as exc:
            done(act.CommandResult(argv, None, "", "", exc.message))
            return

        def finished(p, res):
            try:
                _ok, out, err = p.communicate_utf8_finish(res)
            except GLib.Error as exc:
                done(act.CommandResult(argv, None, "", "", exc.message))
                return
            rc = p.get_exit_status() if p.get_if_exited() else None
            print(f"[dashboard] exit {rc}: {' '.join(argv)}", file=sys.stderr, flush=True)
            done(act.CommandResult(argv, rc, out or "", err or ""))

        proc.communicate_utf8_async(None, None, finished)

    def on_refresh(self, interactive: bool = True, then=None):
        if self.busy or self.checking:
            return
        self.read_updates()
        if self.args.status_file:
            self.reload()
            self.toast("Status file reloaded.")
            if then:
                GLib.timeout_add(500, then)
            return
        units = act.unit_startable(act.STATUS_UNIT)
        argv = act.refresh_command(tgos_command(), units)
        asked = measured_from_now()                # before the question for a password
        self.keep_place()
        self.checking = True
        if not units:                              # it asks for a password: one such question at a time
            self.busy, self.doing = True, "check"
        self.show_state()

        def done(res):
            out = act.interpret_refresh(res)
            print(f"[dashboard] refresh: {'ok' if out.ok else 'failed'}: {out.message}", file=sys.stderr, flush=True)
            self.when_quiet("check", lambda: ended(out), alone=interactive and not out.ok)

        def ended(out):
            self.checking = False
            if not units:                          # else another button may be at work by now
                self.busy, self.doing = False, ""
            self.show_state()                      # first: whatever happens to the new result, the buttons work again
            if out.ok:
                self.reload(out.status and {**out.status, "meta": asked})
                self.toast(out.message if self.advanced else "This PC was checked again.")
            else:
                self.focus_back()
            if interactive and not out.ok:
                self.alert(*(("Refresh failed", out.message) if self.advanced else ("This PC couldn't be checked", simple.did_not_work("check", out.why, out.message))))
            if then:
                GLib.timeout_add(800, then)
        self.run_command(argv, done)

    def on_attest(self):
        st = self.action_state("attest")
        if self.busy or self.checking or not st or not st.enabled:
            return
        argv = list(st.command)          # model: pkexec of the trigger (tgos-attest.service), or the pkexec fallback
        if not argv:
            self.alert("Attestation not configured", st.reason)
            return
        self.set_busy(True, "attest")
        before, _, _ = read_root_json(ATTEST_RUN)

        def done(res):
            record, _, _ = read_root_json(ATTEST_RUN)    # only a root-written run record (PROTO-3)
            out = act.interpret_attest(res, record if record != before else None)      # systemd refuses a start after many: then the record is of an earlier try
            self.when_quiet("attest", lambda: ended(out))

        def ended(out):
            self.busy, self.doing = False, ""
            self.show_state()
            self.reload()
            if out.ok:
                self.toast(out.message)
            else:
                self.alert("Attestation failed", out.message)
        self.run_command(argv, done)

    def look_for_others(self) -> threading.Thread:
        def look():
            self.somebody_else = others.somebody_else()
        t = threading.Thread(target=look, daemon=True)
        t.start()
        return t

    def save_first(self) -> str:
        """For each question before a restart, which ends the programs of everybody who is logged in. logind answers in about a hundredth of a second. The press doesn't wait for it any longer
        than for a few pictures: then what was known before counts."""
        self.look_for_others().join(0.1)
        return "Save your work first." + (f" {others.LOSES}" if self.somebody_else else "")

    def on_mode(self, target: str):
        st = self.action_state(f"mode_{target}")
        if self.busy or self.dialog_open() or not st or not st.enabled:
            return
        name = "Protected Gaming Mode" if target == "protected" else "General (developer) mode"
        body = f"The PC restarts right away. {self.save_first()}\n\n"
        checks = simple.checks_of(self.model) if self.model is not None else whygame.Checks()
        silent = checks.chip_silent
        if not self.advanced:
            name = simple.MODE_NAMES[target]
            body += simple.MODE_WORDS[target].replace(simple.UNTIL_NEXT, simple.STAYS_GENERAL) if silent else simple.MODE_WORDS[target]
        elif target == "general":
            body += ("The next boot uses the General (developer) entry: no protected kernel parameters, so games "
                     f"that require the protected platform will not run. {simple.STAYS_GENERAL if silent else 'Later boots return to Protected Gaming Mode.'}")
        else:
            body += ("Any pending one-shot selection is cleared and the default entry, Protected Gaming Mode, boots. "
                     "After the restart the dashboard shows the mode that was actually measured.")
        if target == "protected" and silent:
            body += f" {COMES_BACK}"
        elif target == "protected" and checks.refused:
            body += f" {NOT_RECORDED}."

        def respond(_d, response):
            if response == "restart" and self.busy:
                self.alert("Not now", upd.BUSY)
            elif response == "restart":
                self._run_mode(target)
        if hasattr(Adw, "AlertDialog"):
            d = Adw.AlertDialog.new(f"Restart into {name}?", body)
            d.add_response("cancel", "Cancel")
            d.add_response("restart", "Restart now")
            d.set_response_appearance("restart", Adw.ResponseAppearance.DESTRUCTIVE)
            d.set_default_response("cancel")
            d.set_close_response("cancel")
            d.connect("response", respond)
            yes_in_a_moment(d, "restart")
            d.present(self)
        else:
            d = Adw.MessageDialog.new(self, f"Restart into {name}?", body)
            d.add_response("cancel", "Cancel")
            d.add_response("restart", "Restart now")
            d.set_response_appearance("restart", Adw.ResponseAppearance.DESTRUCTIVE)
            d.connect("response", respond)
            yes_in_a_moment(d, "restart")
            d.present()

    def ask(self, heading: str, body: str, yes: str, then, no: str = "Cancel"):
        """A question whose safe answer is the default; `then` runs only after the button `yes`. One question at a time: a double click
        on a button asks once."""
        if self.dialog_open():
            return
        modern = hasattr(Adw, "AlertDialog")
        d = Adw.AlertDialog.new(heading, body) if modern else Adw.MessageDialog.new(self, heading, body)
        d.add_response("cancel", no)
        d.add_response("yes", yes)
        d.set_default_response("cancel")
        d.set_close_response("cancel")
        yes_in_a_moment(d, "yes")
        d.connect("response", lambda _d, response: then() if response == "yes" else None)
        if modern:
            d.present(self)
        else:
            d.present()

    def on_back(self):
        """Go back from a version that causes trouble, as `ujust tgos-updates back` does. The versions are those of the question; the program
        looks again as root and changes nothing if they are not the ones it would choose (updates.py)."""
        u = self.updates
        if self.busy or u.back != "possible":
            return
        heading, body, yes = upd.question(u)

        def go():
            if self.busy:
                self.alert("Not now", upd.BUSY)
                return
            self.set_busy(True, "back")

            def done(res):
                out = upd.interpret_back(u, res)
                self.set_busy(False)
                self.read_updates()
                if not out.ok:
                    self.alert("Nothing was changed" if res.returncode in (126, 127) else "Going back didn't finish", out.message if self.advanced else simple.WHY_NOT.get(out.why, out.message))
                elif u.back_restart:                          # it opens by itself: not under a press, and after a question that is open already
                    self.when_quiet("restart", lambda: self.ask("Restart now?", f"{out.message} {upd.SOON.format(keep=u.keep)}\n\n{self.save_first()}", "Restart now",
                                                                self._restart, no="Later"), alone=True)
                else:
                    self.toast(out.message)
            self.run_command(upd.back_command(u), done)
        self.ask(heading, body, yes, go)

    def on_restart(self):
        if not self.busy:
            self.ask("Restart the PC?", f"The PC restarts right away. {self.save_first()}\n\n{self.updates.restart}", "Restart now",
                     self._restart)

    def _restart(self):
        if self.busy:
            self.alert("Not now", upd.BUSY)
            return
        self.set_busy(True, "restart")

        def done(res):
            out = upd.interpret_restart(res)
            self.set_busy(False)
            if out.ok:
                self.toast(out.message)
            else:
                self.alert("Not restarted", out.message)
        self.run_command(upd.RESTART_COMMAND, done)

    def _run_mode(self, target: str):
        argv = act.mode_command(tgos_command(), target, act.mode_helper())
        self.set_busy(True, f"mode-{target}")

        def done(res):
            out = act.interpret_mode(target, res)
            self.set_busy(False)
            if out.ok:
                self.toast(out.message if self.advanced else simple.RESTARTS)
            else:
                self.alert(*(("Boot mode not changed", out.message) if self.advanced else ("The mode wasn't changed", simple.did_not_work(target, out.why, out.message))))
        self.run_command(argv, done)

    def on_about(self):
        text = (f"TGOS Security {__version__}\n\nShows the platform-integrity state measured by the TGOS "
                "policy engine (run as root) and the last remote attestation. Whether a game lets you play is up "
                "to its publisher and its anti-cheat.")
        if not self.advanced:
            text = f"TGOS Security {__version__}\n\n{simple.ABOUT}"
        self.alert("About", text)

    # ---- screenshots (headless evidence) ----------------------------------------------------------------------
    def capture(self, widget: Gtk.Widget, path: Path) -> bool:
        w, h = widget.get_width(), widget.get_height()
        if w <= 0 or h <= 0:
            return False
        paintable = Gtk.WidgetPaintable.new(widget)
        snap = Gtk.Snapshot()
        bg = Gdk.RGBA()
        bg.parse("#222226" if Adw.StyleManager.get_default().get_dark() else "#fafafb")
        rect = Graphene.Rect().init(0, 0, w, h)
        snap.append_color(bg, rect)
        paintable.snapshot(snap, w, h)
        node = snap.to_node()
        if node is None:
            return False
        texture = self.get_renderer().render_texture(node, rect)
        texture.save_to_png(str(path))
        return True


class DashboardApp(Adw.Application):
    def __init__(self, args):
        flags = Gio.ApplicationFlags.NON_UNIQUE if args.screenshot else getattr(
            Gio.ApplicationFlags, "DEFAULT_FLAGS", Gio.ApplicationFlags.FLAGS_NONE)
        super().__init__(application_id=APP_ID, flags=flags)
        self.args = args
        self.win: DashboardWindow | None = None
        self.failed = False
        self.connect("activate", self.on_activate)
        # A second start hands over to the window that is open already (Gio.Application): this carries its --page there.
        page = Gio.SimpleAction.new("page", GLib.VariantType.new("s"))
        page.connect("activate", lambda _a, name: self.win.show_page(name.get_string()) if self.win else None)
        self.add_action(page)
        view = Gio.SimpleAction.new("view", GLib.VariantType.new("s"))              # ... and its --view
        view.connect("activate", lambda _a, name: self.win.on_view(name.get_string() == "advanced", keep=False) if self.win else None)
        self.add_action(view)

    def on_activate(self, _app):
        if self.win is None:
            provider = Gtk.CssProvider()
            if hasattr(provider, "load_from_string"):
                provider.load_from_string(CSS)
            else:
                provider.load_from_data(CSS.encode())
            Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), provider,
                                                      Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
            Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).add_search_path(str(ICON_DIR))
            try:
                self.win = DashboardWindow(self, self.args)
            except Exception as exc:  # noqa: BLE001 - whatever it is: a click on the icon must not end in nothing
                self.did_not_open(exc)
                return
        self.win.present()
        self.win.on_return()                   # started a second time: this window may be old
        then = self.take_screenshots if self.args.screenshot else None
        auto = self.win.auto_refresh_wanted() and not self.win.dialog_open()   # not behind an open question, as in on_return
        if self.args.refresh or (auto and not self.args.screenshot):
            # Non-interactive: succeeds only where polkit allows it without a password (active local session).
            GLib.timeout_add(300, self.auto_refresh, then)
        elif then:
            GLib.timeout_add(1500, then)

    def did_not_open(self, exc: Exception):
        """An error in TGOS itself, or a value that it didn't expect."""
        traceback.print_exc()
        self.failed = True
        for w in self.get_windows():               # the one that isn't finished, and the message of an earlier try
            w.destroy()
        if self.args.screenshot:
            self.quit()
            return
        words, how = Gtk.ScrolledWindow(), rich_label(marked(simple.REPORT_HELP[1]))
        how.set_selectable(False)                  # it gets the keyboard first, and would be marked from end to end
        words.set_child(with_margins(vbox(12, label("The dashboard couldn't open", "title-3"), label("Restart the PC. If this comes back, report it to TGOS."), how,
                                          label(f"In technical words: {_games.shown_path(f'{type(exc).__name__}: {exc}', Path.home())}", "dim-label", selectable=True)), 24))
        view = Adw.ToolbarView()
        view.add_top_bar(title_bar("Security")[0])
        view.set_content(words)
        w = Adw.ApplicationWindow(application=self, title="Security")
        w.set_default_size(620, 320)
        w.set_content(view)
        w.present()

    def auto_refresh(self, then=None):
        self.win.when_quiet("start", lambda: self.win.on_refresh(interactive=False, then=then), alone=True)
        return False

    def take_screenshots(self):
        out = Path(self.args.screenshot)
        out.mkdir(parents=True, exist_ok=True)
        pages = [p for p in self.args.pages.split(",") if p]
        report = {"pages": {}, "size": [self.win.get_width(), self.win.get_height()], "gtk": f"{Gtk.get_major_version()}.{Gtk.get_minor_version()}.{Gtk.get_micro_version()}",
                  "adw": f"{Adw.get_major_version()}.{Adw.get_minor_version()}.{Adw.get_micro_version()}",
                  "renderer": type(self.win.get_renderer()).__name__, "display": type(Gdk.Display.get_default()).__name__}

        def step(i: int):
            if i >= len(pages):
                (out / "screenshots.json").write_text(json.dumps(report, indent=2))
                print(json.dumps(report), flush=True)
                self.quit()
                return False
            name = pages[i]
            self.win.stack.set_visible_child_name(name)

            waited = 0

            def shoot():
                nonlocal waited
                # Not laid out yet (the Games page takes seconds without a graphics card), or rpm-ostree's answer is not there: called
                # again after the same time.
                unready = (self.win.page_content[name].get_width() <= 0 or (name == "updates" and self.win.updates_reading) or self.win.library_waits or self.win.waiting
                           or self.win.holders[name].get_transition_running())
                if unready and waited < 60:
                    waited += 1
                    return True
                win_ok = self.win.capture(self.win, out / f"{name}-window.png")
                full_ok = self.win.capture(self.win.page_content[name], out / f"{name}-full.png")
                report["pages"][name] = {"window": win_ok, "full": full_ok,
                                         "full_size": [self.win.page_content[name].get_width(),
                                                       self.win.page_content[name].get_height()]}
                GLib.idle_add(step, i + 1)
                return False
            GLib.timeout_add(900, shoot)
            return False
        step(0)
        return False


def run(args) -> int:
    app = DashboardApp(args)
    asked = [(name, value) for name in ("view", "page") if (value := getattr(args, name, None))]
    if asked and not args.screenshot:
        try:
            if app.register(None) and app.get_is_remote():
                for name, value in asked:
                    app.activate_action(name, GLib.Variant("s", value))
        except GLib.Error as exc:                  # no session bus: this start opens a window of its own, on that page
            print(f"[dashboard] {exc.message}", file=sys.stderr, flush=True)
    return app.run([sys.argv[0]]) or int(app.failed)
