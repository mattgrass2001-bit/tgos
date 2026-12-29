#!/usr/bin/python3
"""Writes what the installer's look needs into the folder of the installer's own files: python3 installer.py OUT_DIR [dark|light] [FONT.ttf...]   (only Python's own library)

lab/iso-interactive-finish.sh runs this. It copies ../installer/product, puts the names of the colors above ../installer/look.css, and turns ../installer/words.txt
into the message file from which Anaconda takes its English words. The other languages keep Anaconda's own words. The desktop starts dark, so the installer is dark
unless the second word says otherwise. FONT is the desktop's letters (Adwaita Sans) and those of languages that the installer offers without having a letter of them;
without the first the installer keeps its own, Noto Sans.
"""
import itertools
import shutil
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from colors import DARK, LIGHT                          # noqa: E402
from icons import DRAWN, line                           # noqa: E402

HERE = Path(__file__).resolve().parent.parent / "installer"
# an open ring that turns, 2 wide with round ends (Lucide's loader-circle), as an outline: GTK fills every path of a sign
BUSY = "M22 12A10 10 0 1 1 15.09 2.489A1 1 0 0 1 14.472 4.391A8 8 0 1 0 20 12A1 1 0 0 1 22 12Z"

# Anaconda's names for its signs that stand for no drawing on the desktop, and the ones that mean something else here
SIGNS = {"avatar-default": "user", "network-transmit-receive": "globe", "accessories-character-map": "languages", "object-select": "check", "drive-removable-media": "usb", "drive-harddisk": "hard-drive", "view-conceal": "eye-off", "view-reveal": "eye",
         "system-run": "pencil"}
ALSO = """application-exit dialog-error dialog-information dialog-password dialog-question dialog-warning document-edit edit-clear go-down go-up go-next go-previous input-keyboard list-add list-remove
 media-optical network-vpn network-wired network-wired-disconnected network-wireless network-wireless-signal-excellent network-wireless-signal-good network-wireless-signal-ok network-wireless-signal-weak
 network-wireless-signal-none preferences-system-network preferences-system-time view-refresh system-search edit-delete edit-undo edit-paste media-eject open-menu"""
THEME = """[Icon Theme]
Name=TGOS
Inherits=Adwaita,hicolor
Directories=small,entry

[small]
Size=16
MinSize=8
MaxSize=24
Type=Scalable

[entry]
Size=32
MinSize=25
MaxSize=512
Type=Scalable
"""


def signs(out, c):
    """The desktop's line drawings under the names that Anaconda asks for. On an entry of the main page a sign has a field of 32 and is 22 in it."""
    for_name = {name: drawing for drawing, names in DRAWN["names"].items() for name in names}
    for folder, box in ("small", "0 0 24 24"), ("entry", "-5.455 -5.455 34.91 34.91"):
        (out / folder).mkdir(parents=True, exist_ok=True)
        for name in [*ALSO.split(), *SIGNS]:
            if drawing := SIGNS.get(name) or for_name.get(name):
                (out / folder / f"{name}-symbolic.svg").write_text(line(drawing, {"Text": "#" + c["text"]}).replace('viewBox="0 0 24 24"', f'width="16" height="16" viewBox="{box}"'))
        for disk in "drive-harddisk", "drive-removable-media":
            (out / folder / f"{disk}.svg").write_text((out / folder / f"{disk}-symbolic.svg").read_text())
    for eye, drawing in ("on", "eye"), ("off", "eye-off"):          # in a password's field. Anaconda's own are dark gray pictures
        (out / "small" / f"anaconda-password-show-{eye}.svg").write_text(line(drawing, {"Text": "#" + c["mute"]}).replace('viewBox="0 0 24 24"', 'width="16" height="16" viewBox="0 0 24 24"'))
    (out / "small" / "process-working-symbolic.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 24 24"><path fill="#{c["text"]}" d="{BUSY}"/></svg>\n')
    (out / "entry" / "tgos-chosen.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 16 16"><circle cx="8" cy="8" r="7" fill="#{c["select"]}"/>'
                                                   '<path d="M5 8.2 7.2 10.4 11.2 5.9" fill="none" stroke="#fff" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"/></svg>\n')
    (out / "index.theme").write_text(THEME)


def words(text):
    """One line for each: [where <tab>] Anaconda's words <tab> ours. A line with # is a remark."""
    out = {}
    for line in text.splitlines():
        if line and not line.startswith("#"):
            *where, old, new = line.split("\t")
            out[(where[0] + "\x04" if where else "") + old.replace("\\n", "\n")] = new.replace("\\n", "\n")
    return out


def message_file(pairs):
    """gettext's .mo format."""
    pairs = {"": "Content-Type: text/plain; charset=UTF-8\nPlural-Forms: nplurals=2; plural=(n != 1);\n", **pairs}
    rows = sorted((k.encode(), v.encode()) for k, v in pairs.items())
    first = 28
    at = first + 16 * len(rows)
    tables = [b"", b""]
    texts = b""
    for i in (0, 1):
        for row in rows:
            tables[i] += struct.pack("<2I", len(row[i]), at + len(texts))
            texts += row[i] + b"\0"
    return struct.pack("<7I", 0x950412DE, 0, len(rows), first, first + 8 * len(rows), 0, at) + tables[0] + tables[1] + texts


def main(out: Path, mode="dark", *fonts):
    c = {"dark": DARK, "light": LIGHT}[mode]
    shutil.copytree(HERE / "product", out, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__"))
    ours = out / "usr/share/anaconda/pixmaps/tgos"
    shutil.copyfile(HERE / "grounds" / f"{mode}.jpg", ours / "ground.jpg")
    # a card on the page is lighter than the page in both; what floats throws a stronger shadow in dark
    names = {"delete": "#" + LIGHT["bad"], **{k: "#" + v for k, v in c.items() if k != "name"}, "card": "#" + c["window2" if mode == "dark" else "view"], "shade": "rgba(0,0,0,%s)" % (".26" if mode == "dark" else ".18")}
    (ours / "look.css").write_text(f"/* {mode} */\n" + "".join(f"@define-color {name} {value};\n" for name, value in names.items()) + (HERE / "look.css").read_text())
    signs(out / "usr/share/icons/TGOS", c)
    # what the programs that Anaconda starts beside itself (the settings of a network connection, the report of an error) read as a person's own style
    (ours / "gtk-3.0").mkdir(exist_ok=True)
    (ours / "gtk-3.0/gtk.css").write_text('@import url("../look.css");\n')
    (ours / "gtk-3.0/settings.ini").write_text(f"[Settings]\ngtk-application-prefer-dark-theme={mode == 'dark':d}\ngtk-icon-theme-name=TGOS\n")
    for font in fonts:
        (out / "usr/share/fonts/tgos").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(font, out / "usr/share/fonts/tgos" / Path(font).name)
    # British English has its own message file, which would win. blivet-gui is the page for the advanced partitioning
    for language, program in itertools.product(("en", "en_GB"), ("anaconda", "blivet-gui")):
        mo = out / "usr/share/locale" / language / f"LC_MESSAGES/{program}.mo"
        mo.parent.mkdir(parents=True, exist_ok=True)
        mo.write_bytes(message_file(words((HERE / "words.txt").read_text())))


if __name__ == "__main__":
    main(Path(sys.argv[1]), *sys.argv[2:])
