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
from .. import problems, whygame  # noqa: E402
from . import actions as act  # noqa: E402
from . import plain, simple  # noqa: E402
from . import updates as upd  # noqa: E402
from .model import (BASIS, GATING_TEXT, PROVENANCE, STATUS_LABEL, CheckRow, DashboardModel, build_model,  # noqa: E402
                    lifetime_now, look_again, not_green, outdated, source_text)
from .sources import ATTEST_RUN, gather, local_boot_id, measured_from_now, read_root_json, root_files, slept, tgos_command  # noqa: E402

APP_ID = "org.tgos.Dashboard"
# Own symbolic icons (src/tgos/dashboard/icons): identical on GNOME (Adwaita) and KDE (Breeze) icon themes.
ICON_DIR = Path(__file__).resolve().parent / "icons"
STATUS_ICON = {"pass": "tgos-status-pass-symbolic", "fail": "tgos-status-fail-symbolic", "warn": "tgos-status-warn-symbolic",
               "unknown": "tgos-status-unknown-symbolic", "n/a": "tgos-status-na-symbolic"}
STATUS_CSS = {"pass": "success", "fail": "error", "warn": "warning", "unknown": "dim-label", "n/a": "dim-label"}
WATCH_SECONDS = 10               # between two looks at whether an open window still tells the truth (KI-205)
PAGES = (("overview", "Overview", "security-high-symbolic"), ("checks", "All checks", "view-list-symbolic"),
         ("games", "Games", "input-gaming-symbolic"), ("updates", "Updates", "tgos-updates-symbolic"),
         ("problems", "Problems", "tgos-problems-symbolic"), ("attestation", "Attestation", "network-server-symbolic"))

NARROW = {True: "max-width: 1080sp", False: "max-width: 880sp"}          # Advanced view or not: below this width the header bar has no room for the names of the pages
SMALLEST = {True: 650, False: 480}
UPDATES_AGAIN = 15               # seconds between two looks at a running update, while the Updates page is on the screen
FULL = 10_000_000                # bytes: with less room than this on the disk, a report may not be saved
STEPS = "What you can do"        # the heading of the steps in a report, and ...
DETAILS = "Details"              # the heading of a report's technical part (tgos.whygame, tgos.graphics, tgos-crash-report)
LIBRARY_NOTE = re.compile(r"Your game libraries |Only Steam's games are shown")           # how a note of sources.read_library_in_time begins

CSS = """
.tgos-badge { border-radius: 999px; padding: 1px 8px; font-size: 0.78em; font-weight: 800; letter-spacing: 0.04em; }
.tgos-basis-measured { background-color: rgba(53,132,228,0.18); color: #1a5fb4; }
.tgos-basis-runtime { background-color: rgba(246,211,45,0.35); color: #7a5600; }
.tgos-basis-tpm { background-color: rgba(145,65,172,0.18); color: #613583; }
.tgos-basis-mixed { background-color: rgba(38,162,105,0.18); color: #1d6b48; }
.tgos-basis-attester { background-color: rgba(230,97,0,0.18); color: #8f3b00; }
.tgos-basis-mixed-attester { background-color: rgba(38,162,105,0.12); color: #8f3b00; border: 1px dashed #c64600; }
.tgos-gating { background-color: rgba(28,113,216,0.12); color: #1c3f6e; border: 1px solid #1c71d8; }
.tgos-basis-reference, .tgos-basis-other { background-color: rgba(119,118,123,0.20); color: #3d3846; }
.tgos-prov { border-radius: 4px; padding: 0px 6px; font-size: 0.78em; font-weight: 800; border-width: 1px; border-style: solid; }
.tgos-prov-local { border-color: #5e5c64; color: #3d3846; }
.tgos-prov-verifier { border-color: #613583; color: #613583; background-color: rgba(145,65,172,0.08); }
.tgos-virtual { background-color: #c64600; color: #ffffff; }
.tgos-dev { background-color: #1c1c1c; color: #f6d32d; }
.tgos-installed { background-color: #1a5fb4; color: #ffffff; }
.tgos-tile { padding: 12px 14px; }
.tgos-tile-title { font-weight: 700; }
.tgos-verdict { padding: 16px 18px; }
.tgos-verdict-label { font-size: 1.6em; font-weight: 900; }
.tgos-mono { font-family: monospace; font-size: 0.9em; }
.tgos-section-note { font-size: 0.92em; }
.tgos-hero-title { font-size: 1.45em; font-weight: 800; }
.tgos-read .subtitle { font-size: 1em; opacity: 1; }
.tgos-dark .tgos-basis-measured { color: #99c1f1; }
.tgos-dark .tgos-basis-runtime { color: #f8e45c; }
.tgos-dark .tgos-basis-tpm { color: #dc8add; }
.tgos-dark .tgos-basis-mixed { color: #8ff0a4; }
.tgos-dark .tgos-basis-attester, .tgos-dark .tgos-basis-mixed-attester { color: #ffbe6f; }
.tgos-dark .tgos-gating { color: #99c1f1; }
.tgos-dark .tgos-basis-reference, .tgos-dark .tgos-basis-other { color: #deddda; }
.tgos-dark .tgos-prov-local { border-color: #c0bfbc; color: #deddda; }
.tgos-dark .tgos-prov-verifier { border-color: #dc8add; color: #dc8add; }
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


def basis_badge(kind: str, text: str, tooltip: str = "") -> Gtk.Label:
    lb = label(text, "tgos-badge", f"tgos-basis-{kind}", wrap=False)
    lb.set_valign(Gtk.Align.CENTER)
    lb.set_tooltip_text(tooltip or "Basis of this result")
    return lb


def provenance_badge(prov: str) -> Gtk.Label:
    short, title, text = PROVENANCE.get(prov, (prov.upper(), prov, ""))
    lb = label(short, "tgos-prov", f"tgos-prov-{prov}", wrap=False)
    lb.set_valign(Gtk.Align.CENTER)
    lb.set_tooltip_text(f"{title}: {text}")
    return lb


def flag_badge(text: str, css: str, tooltip: str) -> Gtk.Label:
    lb = label(text, "tgos-badge", css, wrap=False)
    lb.set_valign(Gtk.Align.CENTER)
    lb.set_tooltip_text(tooltip)
    return lb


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


def info_card(title: str, status: str, text: str, lines: list[str], notes: list[dict], note: str) -> Gtk.Box:
    """A card for what `tgos status` only shows (the TPM, the board): a head line, extra lines, each note with its sources, the note."""
    head = hbox(10, status_icon({"warn": "warn", "info": "n/a"}.get(status, "unknown"), 24),
                vbox(2, label(title, "tgos-tile-title"), label(text)))
    head.append(Gtk.Box(hexpand=True))
    head.append(provenance_badge("local"))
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


def rich_label(markup: str) -> Gtk.Label:
    lb = label("", selectable=True)
    lb.set_markup(markup)
    return with_links(lb)


# A TGOS from its own ISO has no web browser until somebody installs one. KDE then asks which program should open the address, and offers none that can (IN-06). The app store is Bazaar, which is in the image.
FIREFOX_PAGE = "appstream://org.mozilla.firefox"
NO_BROWSER = ("This PC has no web browser yet", "You need one to open this page. To get Firefox, press \"Get Firefox\", then Install in the app store.\n\nYou can also open the page on your phone. This is its address:")
NO_STORE = ("The app store didn't open", "Open Bazaar from the app menu, search for Firefox and install it.")


def with_links(widget: Gtk.Widget) -> Gtk.Widget:
    """`widget`, whose links and those of everything in it now go through open_link(). A row keeps the label of its subtitle inside."""
    if isinstance(widget, (Gtk.Label, Gtk.LinkButton)):
        widget.connect("activate-link", open_link)
    child = widget.get_first_child()
    while child is not None:
        with_links(child)
        child = child.get_next_sibling()
    return widget


def open_link(widget: Gtk.Label | Gtk.LinkButton, uri: str = "") -> bool:
    """A link was pressed. False: a program for it is there, and GTK opens it. True: there is none, and a question says so. Nothing is downloaded: the button opens Firefox's page in the store."""
    uri = uri or widget.get_uri()                                    # a button's signal doesn't bring the address
    if Gio.AppInfo.get_default_for_uri_scheme(uri.partition(":")[0]) is not None:
        return False

    def answered(_dialog, response):
        if response != "get":
            return
        try:
            Gio.AppInfo.launch_default_for_uri(FIREFOX_PAGE, Gdk.Display.get_default().get_app_launch_context())
        except GLib.Error as exc:
            print(f"[dashboard] {FIREFOX_PAGE}: {exc.message}", file=sys.stderr, flush=True)
            sorry = Adw.AlertDialog.new(*NO_STORE)
            sorry.add_response("ok", "OK")
            sorry.present(window)
    window, d = widget.get_root(), Adw.AlertDialog.new(*NO_BROWSER)
    address = label(uri, "tgos-mono", xalign=0.5)                    # not selectable: it would get the keyboard first, and be marked from end to end
    address.set_justify(Gtk.Justification.CENTER)
    d.set_extra_child(address)
    d.add_response("close", "Not now")
    d.add_response("get", "Get Firefox")
    d.set_response_appearance("get", Adw.ResponseAppearance.SUGGESTED)
    d.connect("response", answered)
    d.present(window)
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
        g.add(with_links(row))
    return g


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
        row.add_suffix(flag_badge("DOES NOT COUNT", "tgos-basis-other", plain.NOTES_TEXT))      # an ExpanderRow puts the last one first
        row.add_suffix(status_word(not_green(r.shown, stale), r.shown_label))
        inner = action_row(f"{r.id}  {r.title}", f"Technical result: {r.status_label}. {sub}")
        inner.add_suffix(basis_badge(r.basis_kind, r.basis_label, BASIS.get(r.basis, ("", "", ""))[2]))
        inner.add_suffix(provenance_badge(r.provenance))
        row.add_row(inner)
        return row
    row = action_row(f"{r.id}  {r.title}", sub, not_green(r.status, stale))
    row.add_suffix(status_word(not_green(r.status, stale), r.status_label))
    row.add_suffix(basis_badge(r.basis_kind, r.basis_label, BASIS.get(r.basis, ("", "", ""))[2]))
    row.add_suffix(provenance_badge(r.provenance))
    if r.eac_v2:   # D-009: the verdict's check list, as the view-model resolved it (Epic's list + K-6 + PM-2 + K-10)
        row.add_suffix(flag_badge("COUNTS IN VERDICT", "tgos-gating", GATING_TEXT))
    return row


# ----------------------------------------------------------------------------------------------------------------
# window
# ----------------------------------------------------------------------------------------------------------------
class DashboardWindow(Adw.ApplicationWindow):
    def __init__(self, app: Adw.Application, args):
        super().__init__(application=app, title="TGOS Security Dashboard")
        self.args = args
        self.model: DashboardModel | None = None
        self.status_override: dict | None = None
        self.busy = self.checking = False               # checking: ... with a check of this PC
        self.built_at: float | None = None
        self.files: tuple = ()                          # what root's files looked like when the pages were built
        self.slept = 0.0                                # ... and how long the PC had slept
        self.asked_for: tuple | None = None             # the snapshot that this window has already asked root to replace by itself
        self.reports: list | None = None                # what the saved reports looked like when the page Problems was built
        self.opened: set[str] = set()                   # ... and what its reader opened there
        self.updates = upd.UpdatesView()
        self.updates_reading = self.updates_again = False
        self.updates_timer = 0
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

        header = Adw.HeaderBar()
        self.header = header
        self.stack = Adw.ViewStack()
        # Lay out the page on the screen only. By default the stack takes every page's size, and the Games page, far longer than all
        # others together, then froze the window at each refresh, button and return to it (E-312).
        self.stack.set_hhomogeneous(False)
        self.stack.set_vhomogeneous(False)
        switcher = Adw.ViewSwitcher()
        switcher.set_stack(self.stack)
        switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)
        header.set_title_widget(switcher)
        self.refresh_btn = Gtk.Button.new_from_icon_name("view-refresh-symbolic")
        self.refresh_btn.connect("clicked", lambda *_: self.on_refresh())
        header.pack_start(self.refresh_btn)
        self.spinner = Gtk.Spinner()
        header.pack_start(self.spinner)
        self.menu_btn = Gtk.MenuButton(icon_name="open-menu-symbolic")
        self.menu_btn.set_tooltip_text("Actions")
        header.pack_end(self.menu_btn)
        self.view_switch = Gtk.Switch()
        self.view_switch.set_valign(Gtk.Align.CENTER)
        self.view_switch.set_active(self.advanced)
        self.view_switch.set_tooltip_text("Show every check with its technical details")
        word = Gtk.Label.new_with_mnemonic("_Advanced")
        word.set_mnemonic_widget(self.view_switch)                   # its name for a screen reader, and Alt+A
        header.pack_end(hbox(8, word, self.view_switch))
        self.view_switch.connect("notify::active", lambda *_: self.on_view(self.view_switch.get_active()))
        self.toolbar.add_top_bar(header)

        self.virtual_banner = Adw.Banner(use_markup=False)          # plain text: escaped quotation marks would stand there as "&quot;"
        self.stale_banner = Adw.Banner(use_markup=False)
        self.stale_banner.connect("button-clicked", lambda *_: self.on_refresh())
        self.toolbar.add_top_bar(self.virtual_banner)
        self.toolbar.add_top_bar(self.stale_banner)

        self.pages: dict[str, Gtk.ScrolledWindow] = {}
        self.stack_pages: dict[str, Adw.ViewStackPage] = {}
        for name, title, icon in PAGES:
            sw = Gtk.ScrolledWindow()
            sw.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            self.pages[name] = sw
            self.stack_pages[name] = self.stack.add_titled_with_icon(sw, name, title, icon)
        self.toolbar.set_content(self.stack)
        bottom = Adw.ViewSwitcherBar()
        bottom.set_stack(self.stack)
        self.toolbar.add_bottom_bar(bottom)
        # A window too narrow for the pages' names beside the switch shows them at its lower edge.
        self.narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse(NARROW[self.advanced]))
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
        sm.connect("notify::dark", lambda *_: self._apply_dark())
        self._apply_dark()
        self.apply_view()
        self.reload()
        self.connect("notify::is-active", lambda *_: self.on_return())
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
        self.stale_banner.set_button_label("Refresh" if self.advanced else simple.AGAIN)
        menu = Gio.Menu()
        if self.advanced:
            menu.append("Run attestation", "win.attest")
        menu.append("Restart into Protected Gaming Mode", "win.mode-protected")
        menu.append("Restart into General (developer) mode" if self.advanced else "Restart into General mode", "win.mode-general")
        menu.append("About", "win.about")
        self.menu_btn.set_menu_model(menu)
        self.narrow.set_condition(Adw.BreakpointCondition.parse(NARROW[self.advanced]))
        self.set_size_request(SMALLEST[self.advanced], 360)          # with a breakpoint the window no longer asks its content for the smallest width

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

    # ---- data ---------------------------------------------------------------------------------------------------
    def _apply_dark(self):
        if Adw.StyleManager.get_default().get_dark():
            self.add_css_class("tgos-dark")
        else:
            self.remove_css_class("tgos-dark")

    def reload(self, status_override: dict | None = None):
        a, files = self.args, root_files()
        if status_override is not None or files[:1] != self.files[:1]:        # what pkexec said counts until root's own snapshot is replaced
            self.status_override = status_override
        self.files, self.slept = files, slept()
        inp = gather(a.status_file, a.games, a.attestation_file, a.attestation_conf,
                     status_override=self.status_override if not a.status_file else None,
                     env_run_dir=getattr(a, "testing_env_run_dir", False), library_home=getattr(a, "library_home", None),
                     read_library=not getattr(a, "no_library", False))
        if a.now is not None:
            inp.now = a.now
        self.model = build_model(inp)
        self.built_at = time.time()
        self.render()

    def auto_refresh_wanted(self) -> bool:
        """Measure again without being asked? Only this machine's own snapshot, if it is missing or stale and the service is there."""
        a, m = self.args, self.model
        return (not a.status_file and not getattr(a, "testing_env_run_dir", False) and not a.no_auto_refresh and m is not None
                and (m.source.kind == "none" or m.source.stale) and act.unit_startable(act.STATUS_UNIT))

    def on_return(self):
        """Somebody came back to this window: show the current state, not the one of the time when it was opened. Not behind an open question
        ('Restart into ...?'): the measurement would end the busy state while the confirmed restart still waits for the password."""
        if self.args.screenshot or self.args.now is not None or self.dialog_open():
            return
        if not look_again(self.is_active(), self.busy, self.built_at, time.time()):
            self.look_for_reports()
            return
        self.reload()
        self.read_updates()
        if self.auto_refresh_wanted():
            self.on_refresh(interactive=False)

    def watch(self) -> bool:
        """Every WATCH_SECONDS, for a window that stays open and in view (KI-205): nothing on it may go on reading as current when it is not.
        A result that expires, an old snapshot, a new one from root after the PC slept: the pages are built again, each at the place where the
        reader was. Otherwise only the ages in the text move on. Nothing happens behind an open question, as in on_return."""
        a, m = self.args, self.model
        if a.screenshot or a.now is not None or a.status_file or m is None or self.busy or self.dialog_open() or not self.get_mapped():
            return True
        now = time.time()
        if outdated(m, self.built_at, now, root_files() != self.files or slept() - self.slept > 1):
            places = {name: sw.get_vadjustment().get_value() for name, sw in self.pages.items()}
            self.reload()
            GLib.idle_add(self.go_back_to, places)
            # Once for each snapshot: where polkit says no (another user's session is in front), asking again changes nothing.
            if self.auto_refresh_wanted() and self.asked_for != self.files:
                self.asked_for = self.files
                self.on_refresh(interactive=False)
        else:
            self.tell_ages(now)
            self.look_for_reports()
        return True

    def look_for_reports(self):
        """A report that was saved while the page Problems is in view, for example about the game that somebody tries once more, comes onto it."""
        if self.stack.get_visible_child_name() == "problems" and self.reports is not None and problems.files(Path.home()) != self.reports:
            place = self.pages["problems"].get_vadjustment().get_value()
            self.render_page("problems")
            GLib.idle_add(self.go_back_to, {"problems": place})

    def tell_ages(self, now: float):
        m = self.model
        if self.source_label is not None:
            self.source_label.set_text(source_text(m.source, now) if self.advanced else simple.checked_text(m.source, now))
        if self.lifetime_row is not None:
            self.lifetime_row.set_subtitle(lifetime_now(m.attestation, now))

    def go_back_to(self, places: dict[str, float]) -> bool:
        for name, value in places.items():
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
            self.read_problems()
        self.stack.set_visible_child_name(name)

    def page_changed(self):
        self.show_old_banner()
        self.read_updates()
        GLib.idle_add(self.read_problems)          # not inside the stack's own signal: the bar above would go on marking the page before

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
            if new != self.updates:                # the same answer again: keep the keyboard's place on the page
                self.updates = new
                self.render_page("updates")
            if new.updating and not self.updates_timer:
                self.updates_timer = GLib.timeout_add_seconds(UPDATES_AGAIN, look_again_soon)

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
        self.stale_banner.set_title(old)
        self.show_old_banner()
        for aid, name in (("attest", "attest"), ("mode_protected", "mode-protected"), ("mode_general", "mode-general")):
            st = self.action_state(aid)
            self.lookup_action(name).set_enabled(bool(st and st.enabled) and not self.busy)
        self.refresh_btn.set_sensitive(not self.busy)
        self.source_label = self.lifetime_row = None
        for name in self.pages:
            if name in self.shown():
                self.render_page(name)
            else:                                  # nobody can open it: do not build it, and keep nothing on it that is getting old
                self.pages[name].set_child(None)
                self.page_content.pop(name, None)
        if self.args.now is None and not self.args.status_file:
            self.tell_ages(time.time())            # the pages are built again without reading again too: after a check that failed, for the other view
        self.refresh_btn.grab_focus()

    def show_old_banner(self):
        """The line above the pages that says that the result is old or missing. The simple Overview says it itself, with the same button."""
        s = self.model.source if self.model else None
        said = not self.advanced and self.stack.get_visible_child_name() == "overview"
        self.stale_banner.set_revealed(s is not None and (s.stale or s.kind == "none") and s.kind != "file" and not said)

    def render_page(self, name: str):
        content = vbox(18)
        content.set_margin_top(18)
        content.set_margin_bottom(24)
        content.set_margin_start(12)
        content.set_margin_end(12)
        build = {"overview": self.build_overview, "checks": self.build_checks, "games": self.build_games,
                 "updates": self.build_updates, "problems": self.build_problems, "attestation": self.build_attestation}[name]
        if not self.advanced:
            build = {"overview": self.build_simple_overview, "games": self.build_simple_games}.get(name, build)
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
        self.pages[name].set_child(clamp)
        self.page_content[name] = clamp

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
        if "What to do" in x.said:                                   # something to follow: as easy to read as the rest, not small and grey
            row.add_css_class("tgos-read")
        if x.code:
            row.add_suffix(self.code_label(x))
        return with_links(row)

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
        title = label(s.title, "tgos-hero-title", STATUS_CSS.get(s.look, "") if s.look in ("pass", "fail") else "")
        text = s.text if not self.checking else re.sub(f'Press "{simple.AGAIN}"\\. It takes a few seconds\\.|Check now to see where it stands\\.', "Checking this PC now. It takes a few seconds.", s.text)
        parts = [hbox(14, status_icon(s.look, 40), title), label(text)]
        b = None
        if s.button == "protected" and (st := self.action_state("mode_protected")) and st.enabled:
            b = Gtk.Button(label=simple.TO_PROTECTED)
            b.connect("clicked", lambda *_: self.on_mode("protected"))
        elif s.button:
            b = Gtk.Button(label=simple.AGAIN)
            b.connect("clicked", lambda *_: self.on_refresh())
        if b is not None:
            b.add_css_class("suggested-action")
            b.set_halign(Gtk.Align.START)
            b.set_sensitive(not self.busy)
            parts.append(b)
        if when := simple.checked_text(self.model.source, self.built_at):
            self.source_label = label(when, "dim-label", "tgos-section-note")
            parts.append(self.source_label)
        box.append(card(*parts, spacing=12, css="tgos-verdict"))
        attention = [x for x in s.attention if not LIBRARY_NOTE.match(x.title)]             # it stands on the page Games
        if attention:
            g = group("What needs your attention")
            for x in attention:
                g.add(self.finding_row(x))
            box.append(g)
        if s.help:
            box.append(help_group(s.help))
        if s.parts:
            g = group("What was checked")
            for x in s.parts:
                g.add(self.item_row(x))
            box.append(g)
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
        if lib.read:
            yours = group("Your games on this PC", lib.message)
            for gm in (x for x in gv.items if x.on_this_pc):
                how = "".join(f" ({x})" for x in (f"played through {gm.played_through}" if gm.played_through else "", gm.installed_as, "" if gm.whole else _games.NOT_WHOLE) if x)
                yours.add(action_row(f"{gm.title}{how}: {simple.game_headline(gm)}", simple.game_text(gm, self.simple), simple.KIND_LOOK.get(gm.advice_kind, "unknown")))
            if lib.unsure:
                yours.add(action_row(_games.UNSURE, _games.in_quotes(lib.unsure), "unknown"))
            if lib.not_listed:
                yours.add(action_row("Not on TGOS's list", _games.in_quotes(lib.not_listed)))
            for p in lib.problems:
                yours.add(action_row("Couldn't read", p, "unknown"))
            box.append(yours)
        for note in (n.text for n in self.model.notices if LIBRARY_NOTE.match(n.text)):
            what = "Only Steam's games are shown. The games of the other launchers" if lib.read else "Your games"
            why = " in time. Their disk was probably asleep, or it isn't connected." if "took longer" in note else f". In technical words: {note}"
            b = Gtk.Button(label="Try again")
            b.connect("clicked", lambda *_: self.reload())
            b.set_halign(Gtk.Align.START)
            box.append(note_card("unknown", f"{what} couldn't be read{why}", b))
        g = group("All games on this list" if gv.untrusted else "All games on TGOS's list", "Click a line to see the games.")
        for head, games in simple.all_games(gv.items, self.simple):
            row = details_row(head.title, head.text, head.look)
            for x in games:
                row.add_row(action_row(x.title, x.text))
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
        head = hbox(10, status_icon(v.status, 32),
                    vbox(2, label("Easy Anti-Cheat Linux v2 platform requirements", "tgos-tile-title"),
                         label(v.label, "tgos-verdict-label", STATUS_CSS.get(v.status, ""))))
        head.append(Gtk.Box(hexpand=True))
        head.append(provenance_badge("local"))
        if v.virtual:
            head.append(flag_badge("VIRTUAL MACHINE", "tgos-virtual", m.platform.banner))
        parts = [head]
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
        mode_head = hbox(10, status_icon(md.status, 24),
                         vbox(2, label("Current boot mode", "tgos-tile-title"), label(md.label, "title-3")))
        mode_head.append(Gtk.Box(hexpand=True))
        mode_head.append(basis_badge("measured", "MEASURED", BASIS["measured"][2]))
        mode_head.append(provenance_badge("local"))
        btns = hbox(8)
        reasons = []
        for target in ("protected", "general"):
            st = self.action_state(f"mode_{target}")
            b = Gtk.Button(label=st.label if st else target)
            b.set_sensitive(bool(st and st.enabled) and not self.busy)
            b.set_tooltip_text(st.reason if st else "")
            if target == "protected" and st and st.enabled:
                b.add_css_class("suggested-action")
            b.connect("clicked", lambda _b, t=target: self.on_mode(t))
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
                badges.append(basis_badge(b.kind, b.label, b.tooltip))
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
            row = check_row(r)
            if r.status != "pass" and not r.remediation:
                row.set_subtitle(r.detail + "\nRemediation: none needed (informational).")
            g.add(row)
        box.append(g)
        if notes:
            g = group(plain.NOTES_TITLE, plain.NOTES_TEXT)
            for r in notes:
                g.add(check_row(r))
            box.append(g)
        self.add_legend(box)

    def add_legend(self, box: Gtk.Box):
        lg = self.model.legend
        g = group("How to read the badges", "Basis = where a result comes from. Provenance = who evaluated it.")
        for b in lg["basis"]:
            row = action_row(b["label"], b["text"])
            row.add_prefix(basis_badge(b["kind"], b["label"]))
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
                g.add(check_row(r, m.source.stale))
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
        if lib.read:
            # the same colours as the review status below: only a recorded whole match is green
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
                yours.add(action_row("Not on TGOS's list", _games.in_quotes(lib.not_listed)))
            for p in lib.problems:
                yours.add(action_row("Couldn't read", p, "unknown"))
            box.append(yours)
        pub_status = {"verified": "pass", "platform": "warn", "pending": "warn", "blocked": "fail", "untested": "unknown",
                      "unknown": "unknown"}
        for gm in gv.items:
            ac = ", ".join(gm.anti_cheat_names) or "no anti-cheat listed"
            g = group(gm.title, f"{gm.publisher} - anti-cheat: {ac}")
            if gm.on_this_pc and gm.played_through:
                g.set_header_suffix(flag_badge("PLAYED THROUGH A GAME ON THIS PC", "tgos-installed",
                                               f"Played through {gm.played_through}, which is in your Steam library. It has no "
                                               "entry of its own there."))
            elif gm.on_this_pc:
                g.set_header_suffix(flag_badge("ON THIS PC", "tgos-installed", "Found in your game library"))
            pr = action_row("Platform readiness on this machine", gm.platform.label, gm.platform.status)
            pr.add_suffix(provenance_badge("local"))
            if gm.virtual_platform and gm.platform.state in ("satisfied", "not_satisfied", "not_evaluated"):
                pr.add_suffix(flag_badge("VIRTUAL MACHINE", "tgos-virtual", self.model.platform.banner))
            g.add(pr)
            if gm.attested is not None:
                ar = action_row("Platform readiness (remote attestation)", gm.attested.label, gm.attested.status)
                ar.add_suffix(provenance_badge("verifier"))
                g.add(ar)
            pub = action_row("Publisher authorization / review status", gm.publisher_status_label,
                             pub_status.get(gm.publisher_status_kind, "unknown"))
            pub.add_suffix(label(gm.publisher_status, "dim-label", "tgos-mono", wrap=False))
            g.add(pub)
            if gm.blocker:
                g.add(action_row("Why", gm.blocker))
            for t in gm.trust:          # D-096: the publisher's words from the game list, then what tgos status measured here
                g.add(action_row(f"Publisher on {', '.join(t.signal_names)}: {t.label}",
                                 f"{t.by}, {t.date}: {t.said} Source: {t.source}"))
                tr = action_row(f"This PC, for {', '.join(t.signal_names)}", f"{t.this_pc} {t.meaning}", t.this_pc_status)
                tr.add_suffix(provenance_badge("local"))
                g.add(tr)
            if not gm.profile:
                prof = "none"
            elif gm.profile_title and gm.profile_title != gm.profile:
                prof = f"{gm.profile_title} ({gm.profile})"
            else:
                prof = gm.profile
            req = ", ".join(gm.platform.required)
            g.add(action_row("Requirement profile", prof + (f": {req}" if req else "")))
            meta = f"Last reviewed {gm.last_reviewed}" + (("; sources: " + " ".join(gm.sources)) if gm.sources else "")
            g.add(action_row("Review", meta))
            box.append(g)

    def build_updates(self, box: Gtk.Box):
        u = self.updates
        help_link = with_links(Gtk.LinkButton.new_with_label(upd.HELP_URL, "Help page: when something goes wrong"))
        help_link.set_halign(Gtk.Align.START)
        if u.state != "ok":
            box.append(card(hbox(10, status_icon("unknown", 22), label(u.message)), css="tgos-tile"))
            box.append(help_link)
            return

        def restart_button() -> Gtk.Button:
            b = Gtk.Button(label="Restart now...")
            b.set_sensitive(not self.busy)
            b.connect("clicked", lambda *_: self.on_restart())
            b.set_halign(Gtk.Align.START)
            return b

        parts = [vbox(2, label("This PC runs", "tgos-tile-title"), label(u.running, "tgos-verdict-label"))]
        for text in (u.follows, u.updating_text):
            if text:
                parts.append(label(text, "dim-label" if text == u.follows else "heading"))
        for text in u.news():
            parts.append(label(text, "heading") if text in (u.check, u.not_written, u.trouble, u.ready, u.next_start) else label(text))
        if u.restart:
            parts.append(restart_button())
        if u.daily:
            parts.append(label(u.daily, "dim-label", "tgos-section-note"))
        if u.release_url:
            news = with_links(Gtk.LinkButton.new_with_label(u.release_url, "What's new in this version"))
            news.set_halign(Gtk.Align.START)
            parts.append(news)
        box.append(card(*parts, spacing=8, css="tgos-verdict"))

        parts = [label("Did something stop working after an update?", "title-4"), label(u.back_text)]
        if u.back == "possible":
            b = Gtk.Button(label=f"Go back to TGOS {u.keep}..." if u.back_restart else f"Keep TGOS {u.keep}...")
            b.set_sensitive(not self.busy)
            b.connect("clicked", lambda *_: self.on_back())
            b.set_halign(Gtk.Align.START)
            parts += [label(upd.KEPT.format(keep=u.keep), "dim-label"), b]
        box.append(card(*parts, spacing=8, css="tgos-tile"))

        box.append(card(label("If the PC doesn't reach the desktop after an update", "title-4"), label(upd.NOT_STARTING), help_link,
                        spacing=8, css="tgos-tile"))
        g = group("Versions that updates skip on this PC", "Versions that failed to start here, that you left, or that are older than the one that ran. Newer versions aren't skipped.")
        for text in u.skipped:
            g.add(action_row(text))
        if u.skipped_note or not u.skipped:
            g.add(action_row(u.skipped_note or "None"))
        if u.skipped_do:
            g.add(action_row(u.skipped_do))
        box.append(g)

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
            todo.append("The disk is full, so TGOS can't save new reports. Make some room, for example by uninstalling a game you don't play.")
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
        if not self.advanced and (entries := simple.help_for(" ".join(todo))):
            box.append(help_group(entries))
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
        on = whygame.notices_on(home)
        b = Gtk.Button(label="Turn these notices off" if on else "Turn these notices on")
        b.connect("clicked", lambda *_: self.on_game_notices(not on))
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
        b.connect("clicked", lambda *_: self.on_copy(p))
        copy = hbox(10, b, label("Read it before you post it.", "dim-label", wrap=False))
        copy.set_margin_top(8)
        return [*parts, copy,
                label(f"{problems.written_by(p)} {problems.where(p, home)}".strip(), "dim-label", "tgos-section-note", selectable=True)]

    def keep_open(self, row: Gtk.Widget, key: str):
        """The page is built again while somebody reads it, for a new report or a new check: what the reader opened stays open."""
        row.set_expanded(key in self.opened)
        row.connect("notify::expanded", lambda *_: (self.opened.add if row.get_expanded() else self.opened.discard)(key))

    def on_copy(self, p: problems.Problem):
        """For a forum or a friend. Nothing in a report is opened or run (D-255)."""
        self.get_clipboard().set(problems.as_text(p))
        self.toast("Copied. You can paste it into a message or a post now.")

    def on_game_notices(self, on: bool):
        try:
            whygame.set_notices(Path.home(), on)
        except OSError as exc:
            self.toast(f"Couldn't save the setting: {exc.strerror or exc}")
            return
        self.render_page("problems")

    def build_attestation(self, box: Gtk.Box):
        m = self.model
        a = m.attestation
        head = hbox(10, status_icon(a.status, 32),
                    vbox(2, label("Remote attestation" if a.not_set_up else "Last remote attestation", "tgos-tile-title"), label(a.headline, "title-3", STATUS_CSS.get(a.status, ""))))
        head.append(Gtk.Box(hexpand=True))
        if not a.not_set_up:
            head.append(provenance_badge("verifier"))
        if a.verifier_mode:
            head.append(flag_badge(a.verifier_mode.upper(), "tgos-dev", "Verifier mode reported in the signed result"))
        if a.tpm_virtual:
            head.append(flag_badge("VIRTUAL TPM", "tgos-virtual", a.tpm_label))
        elif a.platform_virtual:
            head.append(flag_badge("VIRTUAL MACHINE", "tgos-virtual", a.virtualization_text))
        parts = [head]
        if a.explanation:
            parts.append(label(a.explanation))
        st = self.action_state("attest")
        btn = Gtk.Button(label="Run attestation")
        btn.set_sensitive(bool(st and st.enabled) and not self.busy)
        btn.set_tooltip_text(st.reason if st else "")
        btn.connect("clicked", lambda *_: self.on_attest())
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
                g.add(check_row(r, not a.current))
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
        g.add(row)
        return g

    # ---- actions ----------------------------------------------------------------------------------------------
    def set_busy(self, busy: bool):
        self.busy = busy
        if busy:
            self.spinner.start()
        else:
            self.spinner.stop()
        if self.model:
            self.render()

    def toast(self, text: str):
        t = Adw.Toast.new(GLib.markup_escape_text(text))
        t.set_timeout(8)
        self.toasts.add_toast(t)

    def alert(self, heading: str, body: str):
        if simple.REPORT in body:
            body += f"\n\n{simple.REPORT_HELP[1]}"
        if hasattr(Adw, "AlertDialog"):
            d = Adw.AlertDialog.new(heading, body)
            d.add_response("ok", "OK")
            d.present(self)
        else:
            d = Adw.MessageDialog.new(self, heading, body)
            d.add_response("ok", "OK")
            d.present()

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
        if self.busy:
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
        self.checking = True
        self.set_busy(True)

        def done(res):
            out = act.interpret_refresh(res)
            self.checking = False
            self.set_busy(False)
            print(f"[dashboard] refresh: {'ok' if out.ok else 'failed'}: {out.message}", file=sys.stderr, flush=True)
            if out.ok:
                self.reload(out.status and {**out.status, "meta": asked})
                self.toast(out.message if self.advanced else "This PC was checked again.")
            elif interactive:
                self.alert(*(("Refresh failed", out.message) if self.advanced else ("This PC couldn't be checked", simple.did_not_work("check", out.why, out.message))))
            if then:
                GLib.timeout_add(800, then)
        self.run_command(argv, done)

    def on_attest(self):
        st = self.action_state("attest")
        if self.busy or not st or not st.enabled:
            return
        argv = list(st.command)          # model: pkexec of the trigger (tgos-attest.service), or the pkexec fallback
        if not argv:
            self.alert("Attestation not configured", st.reason)
            return
        self.set_busy(True)
        before, _, _ = read_root_json(ATTEST_RUN)

        def done(res):
            record, _, _ = read_root_json(ATTEST_RUN)    # only a root-written run record (PROTO-3)
            out = act.interpret_attest(res, record if record != before else None)      # systemd refuses a start after many: then the record is of an earlier try
            self.set_busy(False)
            self.reload()
            if out.ok:
                self.toast(out.message)
            else:
                self.alert("Attestation failed", out.message)
        self.run_command(argv, done)

    def on_mode(self, target: str):
        st = self.action_state(f"mode_{target}")
        if self.busy or self.dialog_open() or not st or not st.enabled:
            return
        name = "Protected Gaming Mode" if target == "protected" else "General (developer) mode"
        body = "The PC restarts right away. Save your work first.\n\n"
        if not self.advanced:
            name = simple.MODE_NAMES[target]
            body += simple.MODE_WORDS[target]
        elif target == "general":
            body += ("The next boot uses the General (developer) entry ONCE: no protected kernel parameters, so games "
                     "that require the protected platform will not run. Later boots return to Protected Gaming Mode.")
        else:
            body += ("Any pending one-shot selection is cleared and the default entry, Protected Gaming Mode, boots. "
                     "After the restart the dashboard shows the mode that was actually measured.")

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
            d.present(self)
        else:
            d = Adw.MessageDialog.new(self, f"Restart into {name}?", body)
            d.add_response("cancel", "Cancel")
            d.add_response("restart", "Restart now")
            d.set_response_appearance("restart", Adw.ResponseAppearance.DESTRUCTIVE)
            d.connect("response", respond)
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
            self.set_busy(True)

            def done(res):
                out = upd.interpret_back(u, res)
                self.set_busy(False)
                self.read_updates()
                if not out.ok:
                    self.alert("Nothing was changed" if res.returncode in (126, 127) else "Going back didn't finish", out.message if self.advanced else simple.WHY_NOT.get(out.why, out.message))
                elif u.back_restart:
                    self.ask("Restart now?", f"{out.message} {upd.SOON.format(keep=u.keep)}\n\nSave your work first.", "Restart now",
                             self._restart, no="Later")
                else:
                    self.toast(out.message)
            self.run_command(upd.back_command(u), done)
        self.ask(heading, body, yes, go)

    def on_restart(self):
        if not self.busy:
            self.ask("Restart the PC?", f"The PC restarts right away. Save your work first.\n\n{self.updates.restart}", "Restart now",
                     self._restart)

    def _restart(self):
        if self.busy:
            self.alert("Not now", upd.BUSY)
            return
        self.set_busy(True)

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
        self.set_busy(True)

        def done(res):
            out = act.interpret_mode(target, res)
            self.set_busy(False)
            if out.ok:
                self.toast(out.message if self.advanced else simple.RESTARTS)
            else:
                self.alert(*(("Boot mode not changed", out.message) if self.advanced else ("The mode wasn't changed", simple.did_not_work(target, out.why, out.message))))
        self.run_command(argv, done)

    def on_about(self):
        text = (f"TGOS Security Dashboard {__version__}\n\nShows the platform-integrity state measured by the TGOS "
                "policy engine (run as root) and the last remote attestation. Whether a game lets you play is up "
                "to its publisher and its anti-cheat.")
        if not self.advanced:
            text = f"TGOS Security Dashboard {__version__}\n\n{simple.ABOUT}"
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
        view.add_top_bar(Adw.HeaderBar())
        view.set_content(words)
        w = Adw.ApplicationWindow(application=self, title="TGOS Security Dashboard")
        w.set_default_size(620, 320)
        w.set_content(view)
        w.present()

    def auto_refresh(self, then=None):
        self.win.on_refresh(interactive=False, then=then)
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
                unready = self.win.page_content[name].get_width() <= 0 or (name == "updates" and self.win.updates_reading)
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
