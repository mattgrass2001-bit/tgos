#!/usr/bin/python3
"""Says what the look relies on and the image does not have: python3 check.py before|after|pages|desktop ROOT [compiled]   (only Python's own library)
And what the finished initramfs lacks of the start's picture: python3 check.py initramfs ROOT INITRAMFS   (reads it with ROOT/usr/lib/tgos/src)

The look names parts of KDE that are nobody's promise: modules of its panels, fonts, a window switcher, and the file that Plasma reads before a login. A new base that has renamed one
would give a desktop with a hole in it, and nothing would say so before somebody logs in. So install.sh asks here before it changes something and at its end, and the build stops.
A folder without Plasma, as in the unit tests, has nothing to be asked for. With "compiled" the compiled parts have to be there too, wherever it is."""
import collections
import contextlib
import gettext
import hashlib
import importlib.machinery
import importlib.util
import json
import os
import re
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPLACED = "kickoff", "volume", "networkmanagement", "bluetooth", "battery", "brightness"
APPLETS, PACKAGES, MODULES = "usr/lib64/qt6/plugins/plasma/applets", "usr/share/plasma/plasmoids", "usr/lib64/qt6/qml"
LOOKS = "usr/share/plasma/look-and-feel"
# what startplasma has to know for plasma-workspace/env/tgos-look.sh to work; Qt keeps some of its words with two bytes for each letter
WORDS = {"startplasma-wayland": ("plasma-workspace/env", "/kdedefaults", "/package", "LookAndFeelPackage"),
         "plasmashell": ("org.kde.plasma.workspace.osd", "osdValue", "osdMaxValue", "osdAdditionalText", "showingProgress"),   # and plasmashell for our Osd.qml
         # programs that look in their own folder, or on the disk, for the page that we put there: the emoji, the keys of the on-screen keyboard, the choice of screens
         "plasma-emojier": ("org.kde.plasma.emoji.app", "Emojier"),
         "plasma-keyboard": ("qml_org_kde_plasma_keyboard_main_qml", "panelFillScreenWidth", "soundEnabled", "vibrationEnabled", "vibrationMs"),
         "../libexec/kscreen_osd_service": ("org.kde.kscreen.osd", "OsdSelector", "actions", "clicked", "moveRight"),
         # the question for the password of a Wi-Fi or a VPN: the style puts plain words in the place of these (kstyle/tgosadapt.cpp)
         "../lib64/qt6/plugins/kf6/kded/networkmanagement.so": ("14PasswordDialog", "Authenticate %1", "VPN secrets (%1) dialog", 'Provide the secrets for the VPN connection "%1":',
                                                               'Incorrect password for the Wi-Fi network "%1". Please try again.', 'Incorrect password for the connection "%1". Please try again.'),
         # and who opens our window for a new Bluetooth device
         "../lib64/qt6/plugins/plasma/kcms/systemsettings/kcm_bluetooth.so": ("bluedevil-wizard",),
         "../lib64/qt6/qml/org/kde/plasma/private/bluetooth/libbluetoothplugin.so": ("org.kde.bluedevilwizard",)}
INSIDE = "org.kde.plasma.keyboard", "org.kde.plasma.login"   # modules that are in the program that asks for our file, and nowhere on the disk
LANGUAGES = "cs", "da", "de", "es", "fi", "fr", "it", "ja", "ko", "nb", "nl", "pl", "pt", "pt_BR", "ru", "sv", "tr", "uk", "zh_CN", "zh_TW"
OSD, TIPS = f"{MODULES}/org/kde/plasma/workspace/osd", f"{MODULES}/org/kde/plasma/core"
TASKBAR = f"{PACKAGES}/org.kde.plasma.icontasks", f"{APPLETS}/org.tgos.taskbar.so"
GTK = "etc/skel/.config/gtk-4.0"
# our pages for signing in, for the lock and for restarting, and what they need besides Plasma's modules
PEOPLE = "usr/share/dbus-1/interfaces/org.freedesktop.Accounts.User.xml"          # what the accounts service tells about each account
SHELL, SIGN_IN, GREETER = "usr/share/plasma/shells/org.kde.plasma.desktop/contents", "usr/share/tgos/sign-in", "usr/libexec/plasma-login-greeter"
USER = "usr/lib/systemd/user"
NEEDED = {"the program that shows the sign-in page": GREETER, "the program of the lock": "usr/libexec/kscreenlocker_greet", "the program that asks before a restart": "usr/libexec/ksmserver-logout-greeter",
          "KDE's own page for the lock": f"{SHELL}/lockscreen/KDE.qml", "KDE's own page for restarting": f"{SHELL}/logout/KDE.qml", "KDE's row at the sign-in": f"{MODULES}/org/kde/plasma/workspace/loginlockscreen/Footer.qml",
          "the program that holds the sign-in screen": "usr/bin/startplasma-login-wayland", "the sign-in page's service": f"{USER}/plasma-login.service",
          "the sign-in screen's KWin": f"{USER}/plasma-login-kwin_wayland.service", "the sign-in screen's target": f"{USER}/plasma-login-wayland.target", "the desktop's target": f"{USER}/plasma-core.target",
          "the list of keyboard layouts": "usr/share/X11/xkb/rules/evdev.lst", "the accounts service": "usr/libexec/accounts-daemon", "jq": "usr/bin/jq", "busctl": "usr/bin/busctl", "pkill": "usr/bin/pkill"}
# what build/filemenu and build/menus know KDE's entries by, and where each name comes from: with another name an entry would stand in the wrong place, and nobody would be told
MENUS = {"usr/bin/plasmashell": "evaluateScript currentConfigGroup configKeys readConfig writeConfig", "usr/bin/dolphin": "open_in_new_tab open_in_new_tabs open_in_new_window open_in_split_view new_menu show_target copy_location duplicate add_to_places open_terminal_here view_mode sort "
                            "properties group_by DolphinMainWindow DolphinContextMenu changeUrl list-add document-open-folder tab-new window-new",
         "usr/lib64/libdolphinprivate.so.6": "DolphinRemoveAction", "usr/lib64/libKF6KIOWidgets.so.6": "openwith openWith_submenu openwith_browse", "usr/lib64/libKF6KIOFileWidgets.so.6": "KNewFileMenu",
         "usr/lib64/libKF6ConfigWidgets.so.6": "edit_cut edit_copy edit_paste edit_undo renamefile movetotrash deletefile view_redisplay edit-paste",
         f"{MODULES}/org/kde/private/desktopcontainment/folder/libfolderplugin.so": "newMenu showTarget cut copy paste pasteto rename trash del remove properties undo restoreFromTrash emptyTrash FolderModel "
                                                                                    "RemoveAction runSelected document-properties view-sort"}
KRUNNER = "usr/share/dbus-1/services/org.kde.krunner.service"
OPENERS = "usr/bin/kioclient", "usr/bin/kde-open"               # every shortcut that is made there starts one of them (build/filemenu/shortcut.cpp)
KWIN, KWINS = "usr/share/kwin", "usr/lib64/libkwin.so.6"        # our files for windows, and the library that reads them
MOTIONS = "scale", "squash", "maximize", "fullscreen", "fadingpopups"
GTK3 = "usr/share/themes/Breeze/gtk-3.0/gtk.css"
GTKCONFIG = "usr/lib64/qt6/plugins/kf6/kded/gtkconfig.so"               # the part of KDE that writes its colors for programs made with GTK
PORTAL, PORTAL_ENTRY = "usr/libexec/tgos/setup-portal", "io.github.ublue_os.yafti_gtk.desktop"
FILES = Path(__file__).parent / "files"
# the file of Bazzite that plasma-workspace/env/tgos-look.sh exchanges in accounts that have it as it came
GEOMETRY = "37c0fd3a677ab26a28f68c9657120ea4f0ade6607e4fa51df1a84d0d489afe3b"
# the names of the keyboard's layouts are one picture, and Plymouth has the place of each name in it compiled in: with other names, draw ours again (draw/boot.py --letters)
LAYOUTS = "69260b03e596743394a3979bb6ebfad82de32304cc1d505e8861718c9f556fdd"
# the start's picture: Plymouth's own parts, the pictures that each of them asks for by name, and what else goes into the initramfs
PLYMOUTH, THEME, DEFAULTS = "usr/lib64/plymouth", "usr/share/plymouth/themes/tgos", "usr/share/plymouth/plymouthd.defaults"
PICTURES = {"two-step": (f"{PLYMOUTH}/two-step.so", ("throbber-", "progress-", "watermark.png", "lock.png")),
            "libply-splash-graphics": ("usr/lib64/libply-splash-graphics.so.5", ("entry.png", "bullet.png", "capslock.png", "keyboard.png", "keymap-render.png"))}
LETTERS, LINK = "usr/share/fonts/adwaita-sans-fonts/AdwaitaSans-Regular.ttf", "usr/share/fonts/Plymouth.ttf"
UNITS = [f"usr/lib/systemd/system/{name}" for name in ("plymouth-start.service.d/50-tgos-question.conf", "tgos-text-question.service", "tgos-text-screen.service")] + ["usr/libexec/tgos/text-question"]
# without one of these lines plymouthd ends at once on a PC that has no serial line, or waits for the graphics driver without a word
DAEMON = r"Theme=tgos", r"ShowDelay=\d+", r"DeviceTimeout=\d+", r"UseSimpledrmNoLuks=1"

# GTK leaves out a rule that it cannot read, and says so where nobody looks. 2 is a file that is not there: the one with KDE's colors comes with the account
READ = """
import sys, gi
gi.require_version("Gtk", sys.argv[1])
from gi.repository import GLib, Gtk
css = Gtk.CssProvider()
css.connect("parsing-error", lambda _, at, why: why.code == 2 or print("line", (at.get_start_line() if sys.argv[1] == "3.0" else at.get_start_location().lines) + 1, why.message))
try:
    css.load_from_path(sys.argv[2])
except GLib.Error as why:
    print(why.message)
"""

# what the first sign-in relies on (usr/libexec/tgos/welcome, plasma-workspace/env/tgos-first-sign-in.sh and tgos-graphics-cards.sh, and what install.sh changes for them):
# a file of the base, and words in it. The first of several names that is there counts
STEAM = "etc/skel/.config/autostart/steam.desktop usr/share/tgos/steam-at-sign-in.desktop"
WELCOME = {
    "usr/lib64/girepository-1.0/Gtk-4.0.typelib": (), "usr/lib64/girepository-1.0/Adw-1.typelib": (), "usr/bin/kreadconfig6": (), "usr/bin/kwriteconfig6": ("notify",), "usr/bin/kstart": ("application",),
    "usr/bin/plasma-apply-lookandfeel": ("apply", "AutomaticLookAndFeel"), "usr/lib64/qt6/plugins/kf6/kded/lookandfeelautoswitcher.so": ("AutomaticLookAndFeel",),
    "usr/bin/ksmserver": ("org.kde.KSMServerInterface", "isShuttingDown"), "usr/bin/plasmashell": ("activateLauncherMenu",),
    "usr/lib/systemd/user-generators/systemd-xdg-autostart-generator": (), STEAM: ("\nExec=/usr/bin/bazzite-steam -silent",), "usr/bin/flatpak": (), "etc/flatpak/remotes.d/flathub.flatpakrepo": (),
    "usr/share/applications/net.lutris.Lutris.desktop": (), "usr/share/applications/steam.desktop": (), "usr/share/applications/io.github.kolunmi.Bazaar.desktop": (),
    "usr/share/applications/io.github.ublue_os.yafti_gtk.desktop": (), "usr/share/applications/cardwire-gui.desktop": ("\nExec=cardwire-gui\n",),
    "usr/bin/kdialog": (), "usr/bin/notify-send": (), "usr/bin/bazzite-steam-firstrun": (), "usr/bin/bazzite-steam-bpm": (), "usr/libexec/bazzite-snapper-config": (),
}


def used(files: list[Path]) -> tuple[set[str], set[str]]:
    """Every type, property and signal that our QML files name and do not declare themselves, and the modules that they come from."""
    def bare(text: str) -> str:
        return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|`[^`]*`', lambda m: '""' if m[0][0] in '"`' else "", text, flags=re.S)
    text = "\n".join(bare(f.read_text()) for f in files)
    names = set(re.findall(r"\b(?:[A-Z]\w*\.)?([A-Z]\w+)\s*\{", text))
    names |= set(re.findall(r"(?m)(?:^|[{;])[ \t]*(?:[A-Z]\w*\.)?([a-z]\w*)(?:\.\w+)*[ \t]*[:{]", text)) - {"else", "try", "default"}
    names |= set(re.findall(r"function (on[A-Z]\w*)\(", text))
    modules = dict(re.findall(r"(?m)^import ((?:plasma\.applet\.)?org\.[\w.]+)(?: as (\w+))?", text))
    for one, two in re.findall(rf"\b(?:{'|'.join(filter(None, modules.values()))})\.(\w+)(?:\.(\w+))?", text):
        names |= {one, two} - {""}
    # and what is asked of an object of KDE's by the name that we gave it
    objects = {x or y for x, y in re.findall(rf"\b(?:{'|'.join(filter(None, modules.values()))})\.\w+(?:\s*\{{[^{{}}]*?\bid: (\w+)| (\w+):)", text)}
    names |= set(re.findall(rf"\b(?:{'|'.join(objects)})(?=\??\.(\w+))", text))
    names |= set(re.findall(r"\b(?:toolTipDelegate|parentTask|task|tasks|tasksModel|pulseAudio\.item)(?=\??\.(\w+))", text))       # KDE's own names in the files of the bar's buttons
    names = {name[2].lower() + name[3:].removesuffix("Changed") if re.match("on[A-Z]", name) else name for name in names}
    ours = {f.stem for f in files} | set(re.findall(r"\b(?:property\s+[\w.<>]+|signal|function|id:|component)\s+(\w+)", text))
    return names - ours, {m for m in modules if not m.startswith("org.tgos.")}


LOOSE = {"long", "short"}                                      # System Updater asks Kirigami for these two, which it never had, and gets the usual time


def unknown(root: Path, files: list[Path], beside: list[Path] = (), code: bytes = b"") -> list[str]:
    """What KDE has renamed or taken out: a file that names it is not loaded at all, and the bar has a hole where the start button was."""
    names, modules = used(files)
    known = {"NormalVolume"}                                     # a number of PulseAudioQt's that stands in no list
    if "org.kde.plasma.login" in modules and (root / GREETER).is_file():
        code += (root / GREETER).read_bytes()                       # that module is only inside the program
    for module in ("QtQml", "QtQuick", "org/kde/config", "org/kde/networkmanager", *(m.replace(".", "/") for m in modules)):
        for file in (root / MODULES / module).rglob("*"):
            if file.suffix == ".qmltypes":
                known |= set(re.findall(r"\w+", file.read_text()))
            elif file.suffix == ".qml":
                known |= {file.stem, *re.findall(r"\b(?:property\s+[\w.<>]+|signal|function)\s+(\w+)", file.read_text())}
            elif file.suffix == ".so":
                code += file.read_bytes()                       # a few names are given to QML by the program alone
        if module.startswith("plasma/applet/"):                 # the types of one of KDE's items are in its own program
            program = root / APPLETS / (module.removeprefix("plasma/applet/").replace("/", ".") + ".so")
            code += program.read_bytes() if program.is_file() else b""
    for file in beside:                                          # KDE's files that ours stand among
        known |= {file.stem, *re.findall(r"\b(?:property\s+[\w.<>]+|signal|function|id:)\s+(\w+)", file.read_text())}
    return [f'"{name}", which our QML files use and no module of KDE has' for name in sorted(names - known) if name.encode() not in code and name.encode("utf-16le") not in code]


def borrowed(files: list[Path]) -> set[tuple[str, str, str]]:
    """Every text that our files take from KDE's catalogs: catalog, context, text."""
    found = set()
    for file in files:
        text = file.read_text()
        own = re.search(r'\bdomain(?:: | = )"([^"]+)"', text)
        for kind, catalog, words in re.findall(r'\bi18nd(c?p?)\(\s*("[^"]+"|(?:page\.)?domain),\s*("(?:[^"\\]|\\.)*"(?:,\s*"(?:[^"\\]|\\.)*")?)', text):
            said = [x.replace("\\n", "\n") for x in re.findall(r'"((?:[^"\\]|\\.)*)"', words)]
            found.add((catalog.strip('"') if catalog[0] == '"' else own[1], said[0] if "c" in kind else "", said["c" in kind]))
        for words in re.findall(r'\["([\w.-]+)", "([^"]*)", "([^"]+)"\]', text if file.name == "words.js" else ""):
            found.add(words)
    return found


def untranslated(root: Path, files: list[Path]) -> list[str]:
    """What KDE says in English to somebody who reads another of our languages. A text that KDE has changed is English for everybody, and nothing else would show it.
    A text that ours only compare with KDE's own line is not read by anybody: where one language lacks it, KDE's line is English there too. It has to be in some language, though."""
    gone, texts = [], borrowed(files)
    compared = {words for f in files for words in re.findall(r'[!=]== i18nd\("([^"]+)", "([^"]+)"\)', f.read_text())}
    named = {(context, text) for f in files if f.name == "words.js" for _, context, text in borrowed([f])}        # our own table has these languages
    ours = {}
    for lang, words in (found for f in files if f.name in ("Say.qml", "Gaps.qml") for found in re.findall(r'(?s)"(\w+)": \{(.*?)\}', f.read_text())):
        ours.setdefault(lang, set()).update(re.findall(r'"([^"]+)": "', words))
    for language in LANGUAGES:
        for catalog in sorted({c for c, _, _ in texts}):
            file = root / f"usr/share/locale/{language}/LC_MESSAGES/{catalog}.mo"
            said = gettext.GNUTranslations(file.open("rb"))._catalog if file.is_file() else {}
            for _, context, text in sorted(t for t in texts if t[0] == catalog):
                key = f"{context}\x04{text}" if context else text
                if not (said.get(key) or said.get((key, 0))) and text not in ours.get(language, ()) and (context, text) not in named:
                    gone.append((catalog, text, language))
    lacking = collections.Counter((catalog, text) for catalog, text, _ in gone)
    return [f'"{text}" of {catalog} in {language}' for catalog, text, language in gone if (catalog, text) not in compared or lacking[catalog, text] == len(LANGUAGES)]


def nowhere(root: Path) -> list[str]:
    """What a press on a notice opens (org/tgos/notices/Ways.qml): a page or a program that the base no longer has would open nothing, and nobody would hear of it. The same for the
    names of the parts that send the notices, and for a program that shows a window now, or takes a picture instead of showing one."""
    text = re.sub(r"(?m)^\s*//.*$", "", (root / MODULES / "org/tgos/notices/Ways.qml").read_text())
    gone, programs, kinds = [], root / "usr/share/applications", root / "usr/share/knotifications6"
    shut = root / "etc/xdg/kdeglobals", root / "usr/share/kde-settings/kde-profile/default/xdg/kdeglobals"       # the group "KDE Control Module Restrictions"
    for way, name in sorted(set(re.findall(r'"(settings|about|program) ([\w.-]+)"', text))):
        if way == "program" and name != "com.heroicgameslauncher.hgl" and not (programs / f"{name}.desktop").is_file():
            gone.append(f"the program {name}, which a press on a notice opens")
        if way != "program" and not list(root.glob(f"usr/lib64/qt6/plugins/plasma/kcms/{'kinfocenter' if way == 'about' else 'systemsettings*'}/{name}.so")):
            gone.append(f"the page {name}, which a press on a notice opens")
        if way == "settings" and any(re.search(rf"(?m)^{name}\s*(\[\$i\])?\s*=\s*false", file.read_text()) for file in shut if file.is_file()):
            gone.append(f"the page {name}, which the base hides and a press on a notice opens")
    for part, kind in sorted(set(re.findall(r'"([\w.-]+?)(?:/([\w-]+))?": "', text[text.index("places: ("):text.index("plugged: (")]))):
        if part in ("x-tgos-opens", "uupd", "Announcements", "TGOS"):           # they send no name of a part
            continue
        said = (kinds / f"{part}.notifyrc").read_text() if (kinds / f"{part}.notifyrc").is_file() else ""
        if not said or kind and "-" not in kind and f"[Event/{kind}]" not in said:       # with a "-" it is the notice's picture
            gone.append(f"the notice {part}/{kind}".rstrip("/"))
    for name in re.findall(r'"([\w.-]+)"', re.search(r"(?s)windowless: \[(.*?)\]", text)[1]):
        entry = programs / f"{name}.desktop"
        if name not in ("org.kde.spectacle", "waydroid-container-restart") and entry.is_file() and "NoDisplay=true" not in entry.read_text():
            gone.append(f"{name} without a window of its own: a press on its notice could open it now")
    return gone


def windows(root: Path) -> list[str]:
    """What moves windows, chooses between them and shows where one will land. KWin finds our files by their place alone: one that it no longer asks for does nothing, and
    one that uses a name KWin no longer has is not loaded, so windows would jump, or Alt+Tab would show a message about a broken installation."""
    folder, code = root / KWIN, (root / KWINS).read_bytes()

    def has(word: str) -> bool:
        return word.encode() in code or word.encode("utf-16le") in code

    gone = [f'"{word}" in {KWINS}' for word in ("kwin/tabbox/", "thumbnail_grid", "kwin/outline/plasma/outline.qml", "kwin/effects/", "contents/code/main.js") if not has(word)]
    pictures = sorted(f for part in ("tabbox/thumbnail_grid", "outline") for f in (folder / part).rglob("*.qml"))
    gone += unknown(root, pictures + sorted((root / MODULES / "org/tgos/look").glob("*.qml")), code=code)
    # what KWin hands over by a name of its own, which no import shows
    gone += [f'"{word}" in {KWINS}, for our Alt+Tab or outline' for word in sorted({w for f in pictures for w in re.findall(r"\b(?:outline|switcher|tabBox)\.(\w+)", f.read_text())} - {"blurs", "qml"}) if not has(word)]
    for name in MOTIONS:
        text = re.sub(r"//[^\n]*", "", (folder / "effects" / name / "contents/code/main.js").read_text())
        about = folder / "effects" / name / "metadata.json"
        kdes = json.loads(about.read_text()) if about.is_file() else {}
        if kdes.get("X-Plasma-API") != "javascript" or kdes["KPlugin"].get("Id") != name or not kdes["KPlugin"].get("EnabledByDefault"):
            gone.append(f"KWin's own effect {name}, switched on and written in JavaScript: ours takes its place")
        used = set(re.findall(r"\b(?:effects|effect|Effect|w|x)\.(\w+)", text)) - {"x", "y"}
        used |= {call for call in ("animate", "retarget", "cancel", "animationTime") if f"{call}(" in text}
        gone += [f'"{word}" in {KWINS}, which our effect {name} uses' for word in sorted(used) if not has(word)]
    return gone


def before(root: Path) -> list[str]:
    """A part that has another name now would stand in the tray beside the look's own."""
    ours = root / PACKAGES / "org.kde.plasma.volume/metadata.json"
    if ours.is_file() and "TGOS" in ours.read_text():
        return []                                    # the look is there already
    gone = [f"{APPLETS}/org.kde.plasma.{name}.so, which the look replaces" for name in REPLACED if not (root / f"{APPLETS}/org.kde.plasma.{name}.so").is_file()]
    if not (root / GTK3).is_file():
        gone.append(f"{GTK3}: draw/gtk3.py takes its place, because KDE gives its colors to a theme of this name only")
    css = root / GTK / "kde_window_geometry.css"
    if not css.is_file() or hashlib.sha256(css.read_bytes()).hexdigest() != GEOMETRY:
        gone.append(f"{GTK}/{css.name} as it was: with another one, add its checksum in tgos-look.sh, or accounts with it keep it")
    return gone


def start(root: Path) -> list[str]:
    """The picture of the start: what Plymouth does not know it leaves out without a word."""
    plymouth = root / "usr/share/plymouth"
    if not (root / "usr/bin/plymouthd").is_file():
        return ["Plymouth, the program that draws the picture of the start"]
    theme, gone = (root / THEME / "tgos.plymouth").read_text(), []
    said = (root / DEFAULTS).read_text()
    gone += [f"the line {line} in plymouthd.defaults" for line in DAEMON if not re.search(f"(?m)^{line}$", said)]
    if re.search(r"(?m)^UseSimpledrm=", said):
        gone.append("plymouthd.defaults without UseSimpledrm=, with which dracut leaves every graphics driver out")
    if re.search(r"(?m)^\s*Theme\s*=", (own.read_text() if (own := root / "etc/plymouth/plymouthd.conf").is_file() else "")):
        gone.append("/etc/plymouth/plymouthd.conf without a picture of its own")
    code = {what: file.read_bytes() if (file := root / path).is_file() else b"" for what, (path, _) in PICTURES.items()}
    words = set(re.findall(r"(?m)^(\w+)=", theme)) - {"Name", "Description", "ModuleName"} | set(re.findall(r"(?m)^\[([a-z-]+)\]", theme))
    gone += [f"the word {word} in Plymouth's two-step" for word in sorted(words) if word.encode() not in code["two-step"]]
    for what, (_, names) in PICTURES.items():
        gone += [f"the picture {name} in Plymouth's {what}" for name in names if name.encode() not in code[what]]
        gone += [f"the picture {name} in {THEME}" for name in names if not next((root / THEME).glob(f"{name}*"), None)]
    if re.findall(r"(?m)^(?:ModuleName|ImageDir)=(.*)$", theme) != ["two-step", f"/{THEME}"]:
        gone.append(f"tgos.plymouth with the plug-in two-step and the pictures in /{THEME}")
    names = plymouth / "themes/spinner/keymap-render.png"
    if not names.is_file() or hashlib.sha256(names.read_bytes()).hexdigest() != LAYOUTS:
        gone.append("the names of the keyboard's layouts as they were: draw ours again (draw/boot.py --letters), and put the new checksum into check.py")
    if not (root / LETTERS).is_file():
        gone.append("AdwaitaSans-Regular.ttf, the letters of the start's picture")
    gone += [f"{name}, which asks for a disk's password when the picture of the start has failed" for name in (*UNITS, "usr/lib/systemd/system/systemd-ask-password-console.path") if not (root / name).is_file()]
    if "/usr/share/fonts/Plymouth.ttf" not in (root / "usr/libexec/plymouth/plymouth-populate-initrd").read_text():
        gone.append("Plymouth's font in the initramfs at /usr/share/fonts/Plymouth.ttf, which dracut's module tgos-look exchanges")
    return gone


def initramfs(root: Path, image: Path) -> list[str]:
    """What the finished initramfs lacks of the picture: dracut goes on without a word when one of its modules fails, and Plymouth shows plain text, or nothing, without a file."""
    sys.path.insert(0, str(root / "usr/lib/tgos/src"))
    from tgos.policy import initramfs as reader
    same = [str(f.relative_to(root)) for f in sorted((root / THEME).iterdir())] + [DEFAULTS, LETTERS, *UNITS]
    entries, _ = reader.read(image, lambda name: reader.wanted(name) or name in same or name.startswith("usr/share/fonts/Plymouth"))
    held = lambda name: entries[at] if (at := reader.resolve(entries, name)) in entries else None
    gone = [f"/{name} as it is in the image" for name in same if not (there := held(name)) or there.data != (root / name).read_bytes()]
    gone += [f"/{name}" for name in (f"{PLYMOUTH}/two-step.so", f"{PLYMOUTH}/label-freetype.so", f"{PLYMOUTH}/renderers/drm.so", "usr/bin/plymouthd", "usr/share/fonts/Plymouth-monospace.ttf",
                                  "usr/lib/systemd/system/systemd-ask-password-console.path", "usr/bin/bash", "usr/bin/rm", "usr/bin/sleep", "usr/bin/systemctl") if not held(name)]
    if reader.resolve(entries, LINK) != LETTERS:
        gone.append(f"/{LINK} as a link to /{LETTERS}")
    gone += [f"the font that /{name} leads to" for name, entry in entries.items() if name.startswith("usr/share/fonts/Plymouth") and entry.kind == "link" and not held(name)]
    if not any(Path(name).name.partition(".")[0] in ("amdgpu", "i915", "xe") for name in entries if "/kernel/drivers/gpu/drm/" in name):        # dracut takes all of them or none
        gone.append("every driver of a graphics card")
    return gone


def misread(root: Path) -> list[str]:
    """The rules for GTK programs that the base's own GTK does not understand. A PC that builds the look into a folder may lack GTK, the image has it."""
    gone = []
    for version, file in ("3.0", GTK3), ("3.0", GTK3.replace("gtk.css", "gtk-dark.css")), ("4.0", f"{GTK}/kde_window_geometry.css"):
        said = subprocess.run([sys.executable, "-I", "-c", READ, version, root / file], capture_output=True, text=True)
        if said.returncode == 0 or root == Path("/"):
            gone += [f"a GTK {version} that understands {file}: {line}" for line in (said.stdout or said.stderr if said.returncode else said.stdout).splitlines()[:9]]
    return gone


def named(root: Path, patches: list[Path]) -> list[str]:
    """What the style puts into the everyday programs (build/style/qml/programs) asks of Kirigami. Their own names are checked where the style is built: a line of theirs that has changed stops it."""
    lines = "\n".join(line[1:] for patch in patches for line in patch.read_text().splitlines() if re.match(r"\+(?!\+\+ )", line))
    asked = {name for names in re.findall(r"\bKirigami\.(\w+)(?:\.(\w+))?", lines) for name in names} - {""}
    files = [f for f in (root / MODULES / "org/kde/kirigami").rglob("*") if f.suffix in (".qml", ".qmltypes")] + [f for f in [root / MODULES / "org/kde/kirigami/qmldir"] if f.is_file()]
    known = {word for file in files for word in [file.stem, *re.findall(r"\w+", file.read_text())]}
    return [f'"{name}" of Kirigami, for an everyday program' for name in sorted(asked - known - LOOSE)]


def after(root: Path) -> list[str]:
    gone = misread(root)
    gone += named(root, sorted(FILES.parent.glob("build/style/qml/programs/*.patch")))

    def need(what: str, *places: str) -> None:
        if not any(next(root.glob(place), None) for place in places):
            gone.append(what)

    for program, words in WORDS.items():
        file = root / "usr/bin" / program
        code = file.read_bytes() if file.is_file() else b""
        gone += [f'"{word}" in {program}' for word in words if word.encode() not in code and word.encode("utf-16le") not in code]
    for module, kind, what in (OSD, "OsdWindow", "the window for short messages"), (TIPS, "ToolTipArea", "the small window beside the pointer"):
        types, own = ("".join(f.read_text() for f in (root / module).glob(name)) for name in ("*.qmltypes", "qmldir"))
        if f"/{kind} " not in types or re.search(r"(?m)^prefer ", own):
            gone.append(f"{what} in {module}, open for a file of our own")
    package, program = (root / x for x in TASKBAR)
    if '"X-Plasma-RootPath": "org.tgos.taskbar"' not in (package / "metadata.json").read_text() or not program.is_file():
        gone.append(f"the buttons of the bar in {TASKBAR[0]}")

    ours = [root / f.relative_to(FILES) for f in sorted(FILES.rglob("*.qml")) if not f.is_relative_to(FILES / KWIN)] + [package / "contents/ui" / f.name for f in sorted(FILES.with_name("taskbar").glob("*.qml"))]
    # an item of ours that stands before one of KDE's and has KDE's program behind it, and the pages that it takes out of that program
    for link in sorted((FILES / APPLETS).glob("org.tgos.*.so")):
        need(f"the program {link.readlink()} behind an item of the look", f"{APPLETS}/{link.readlink()}")
    for names in sorted(FILES.rglob("qmldir")):
        for item, page in re.findall(r"(?m)^\w+ [\d.]+ qrc:/qt/qml/plasma/applet/(\S+)/(\w+\.qml)$", names.read_text()):
            program = root / APPLETS / (item.replace("/", ".") + ".so")
            if not program.is_file() or page.encode("utf-16be") not in program.read_bytes():
                gone.append(f"the page {page} of {program.name}")
    front = [f for f in ours if any(part in str(f) for part in ("org/tgos/signin/", SIGN_IN, SHELL))]          # the pages for signing in, for the lock and for restarting
    for module in sorted({m for f in ours for m in re.findall(r"(?m)^import (org\.[\w.]+)", f.read_text())} - set(INSIDE)):
        need(f"the QML module {module}", f"{MODULES}/{module.replace('.', '/')}/qmldir")

    gone += unknown(root, [f for f in ours if f not in front], [f for f in (package / "contents/ui").glob("*.qml") if f not in ours])
    gone += unknown(root, front, [f for f in ours if "org/tgos/look" in str(f)])
    gone += untranslated(root, ours + [root / f.relative_to(FILES) for f in sorted([*FILES.rglob("*.js"), *(FILES / KWIN).rglob("*.qml")])])
    # what a notice says of itself: a name that KDE has changed would only be empty, and nobody would hear of it
    told = "".join(f.read_text() for f in (root / MODULES / "org/kde/notificationmanager").glob("*.qmltypes"))
    cards = [root / MODULES / "org/tgos/notices" / name for name in ("Card.qml", "List.qml", "Preview.qml", "Ways.qml")] + [root / PACKAGES / "org.kde.plasma.notifications/contents/ui/Popup.qml"]
    for name in sorted({n for f in cards for n in re.findall(r"\b(?:note|line\.model|place\.model|(?<![\w.])model)\??\.(\w+)", f.read_text())}):
        if name != "accessibleDescription" and f'"{name[0].upper()}{name[1:]}Role"' not in told and not re.search(rf'name: "{name}"', told):
            gone.append(f'"{name}" of a notice')
    gone += nowhere(root)
    for what, place in NEEDED.items():
        need(f"{what}, {place}", place)
    # what our pages take from KDE's programs by a name that stands in no list of a module: a page without it stands, and does nothing
    for page, program in (root / SIGN_IN / "SignIn.qml", GREETER), (root / MODULES / "org/tgos/signin/Lock.qml", NEEDED["the program of the lock"]):
        code = (root / program).read_bytes() if (root / program).is_file() else b""
        for name in sorted(set(re.findall(r"required property \w+ (\w+)|\bauthenticator\.(\w+)", page.read_text())) - {("index", ""), ("display", "")}):
            if "".join(name).encode() not in code and "".join(name).encode("utf-16le") not in code:
                gone.append(f'"{"".join(name)}" in {program}, for {page.name}')
    if not (root / PEOPLE).is_file() or '<property name="PasswordMode" type="i"' not in (root / PEOPLE).read_text():
        gone.append("PasswordMode at the accounts service: without it an account that has no password gets a field to type one, and no button")
    said = [set(re.findall(r"(?m)^\s*signal (\w+)", (root / SHELL / f"logout/{name}.qml").read_text())) if (root / SHELL / f"logout/{name}.qml").is_file() else set() for name in ("KDE", "Logout")]
    gone += [f"the wish {name} in our page for restarting, as KDE's has it" for name in sorted(said[0] - said[1])]
    starts = re.findall(r"(?m)^ExecStart=(.*)$", (root / NEEDED["the sign-in page's service"]).read_text()) if (root / NEEDED["the sign-in page's service"]).is_file() else []
    if starts != [f"/{GREETER}"]:
        gone.append(f"a sign-in page's service that starts /{GREETER} and nothing more (ours takes that line's place): {starts}")
    gone += windows(root)
    menu = (root / PACKAGES / "org.kde.plasma.kickoff/contents/ui/main.qml").read_text()
    for part in re.findall(r'"([^"]+)"', re.search(r"(?s)\brunners: \[(.*?)\]", menu)[1]):
        need(f"the part {part} of the search", f"usr/lib64/qt6/plugins/kf6/krunner/{part}.so", f"usr/share/krunner/dbusplugins/{part}.desktop")

    # whoever chooses another icon theme sees Breeze's pictures, or those of hicolor, where every theme ends
    for name in sorted({n for f in ours + front for n in re.findall(r'"([a-z0-9]+(?:-[a-z0-9]+)+)"', f.read_text())}):
        if any((root / f"usr/share/icons/TGOS/{part}/{name}.svg").exists() for part in ("lines/22", "places/22", "places/scalable", "apps/scalable", "types/22")):
            need(f"the icon {name} outside TGOS's own icons", *(f"usr/share/icons/{theme}/**/{name}.*" for theme in ("breeze", "hicolor")))

    theme, code = (root / GTK3).read_text(), (root / GTKCONFIG).read_bytes() if (root / GTKCONFIG).is_file() else b""
    gone += [f"KDE's color {name} for programs made with GTK 3" for name in sorted(set(re.findall(r"@define-color (\w+_breeze) #", theme))) if name.encode() not in code and name.encode("utf-16le") not in code]
    # what the theme calls by a name of the program: the boxes that scripts open, and how much space they leave at the edge
    yad, schema = root / "usr/bin/yad", root / "usr/share/glib-2.0/schemas/yad.gschema.xml"
    if yad.is_file():
        gone += [f'"{name}" in yad' for name in sorted(set(re.findall(r"#(yad-[\w-]+)", theme))) if name.encode() not in yad.read_bytes()]
        gone += [] if schema.is_file() and '<key type="i" name="border">' in schema.read_text() else ["the setting border of yad"]

    if "@import 'kde_window_geometry.css';" not in (root / GTK / "gtk.css").read_text():
        gone.append(f"the line in {GTK}/gtk.css that reads the colors for programs made with GTK 4")

    names = runpy.run_path(str(Path(__file__).with_name("names.py")))["NAMES"]
    for name, said in names.items():
        file = root / f"usr/share/applications/{name}.desktop"
        if said != "Security" and file.is_file():                    # the dashboard itself speaks English only
            known = re.findall(r"(?m)^Name\[([\w@]+)\]", file.read_text().split("\n[Desktop Action")[0])
            gone += [f'a name for "{said}" in {language}, in names.py' for language in LANGUAGES if language not in known]

    layout = (root / "usr/share/plasma/layout-templates/org.tgos.bar/contents/layout.js").read_text()
    for part in sorted(set(re.findall(r'addWidget\("([\w.]+)"\)', layout))):
        need(f"the part {part} of the bar", f"{APPLETS}/{part}.so", f"{PACKAGES}/{part}/metadata.json")

    settings = "".join((root / "etc/xdg" / name).read_text() for name in ("kdeglobals", "kcminputrc"))
    for font in sorted({value.partition(",")[0] for value in re.findall(r"(?m)^(?:\w*[fF]ont|fixed)=(.*)$", settings)}):
        need(f"the font {font}", f"usr/share/fonts/**/{font.replace(' ', '')}*.[ot]tf")
    for pointer in re.findall(r"(?m)^cursorTheme=(.*)$", settings):
        need(f"the pointer {pointer}", f"usr/share/icons/{pointer}/cursors/*")

    settings = (root / "usr/share/kde-settings/kde-profile/default/xdg/kwinrc").read_text()
    for frame in re.findall(r"(?m)^library=(.*)$", settings):
        need(f"the window frame {frame}", f"usr/lib64/qt6/plugins/org.kde.kdecoration*/{frame}.so")
    if "/usr/share/kde-settings/kde-profile/default/xdg" not in (root / "etc/xdg/plasma-workspace/env/env.sh").read_text():
        gone.append("the folder with the window frame's name in etc/xdg/plasma-workspace/env/env.sh, so windows would have KDE's")

    for look in "dark", "light":
        text = (root / LOOKS / f"org.tgos.{look}.desktop/contents/defaults").read_text()
        said = dict(re.findall(r"(?m)^(\w+)=(.*)$", text))
        for name in re.findall(r"(?m)^LayoutName=(.*)$", text):
            need(f"the window switcher {name}", f"usr/share/kwin*/tabbox/{name}/*", f"{LOOKS}/{name}/*")
        need(f"the colors {said['ColorScheme']}", f"usr/share/color-schemes/{said['ColorScheme']}.colors")
        need(f"the Plasma style {said['name']}", f"usr/share/plasma/desktoptheme/{said['name']}/metadata.json")
        need(f"the picture {said['Image']}", f"usr/share/wallpapers/{said['Image']}/metadata.json")
    return list(dict.fromkeys(gone))


PAGES = {"tgos-lock": ("usr/libexec/kscreenlocker_greet", "--testing"), "tgos-sign-in": ("usr/libexec/tgos/sign-in",), "tgos-power": ("usr/libexec/ksmserver-logout-greeter", "--windowed")}


def pages(root: Path, wait: float = 60) -> list[str]:
    """Starts KDE's three programs that show our pages for signing in, for the lock and for restarting, without a screen. With a mistake in a page KDE's own comes, so
    nobody is locked out, but nothing would say so either: each page tells that it stands, and a build in which one of them does not is stopped. Then the same without our
    pages, for KDE's own have to stand behind our frames, too."""
    ours, away = root / MODULES / "org/tgos/signin", root / MODULES / "org/tgos/signin.away"
    gone = started(root, "the page stands", wait)
    if not gone:
        shutil.move(ours, away)              # not rename: a folder that an earlier layer of the image brought cannot be renamed in a build
        try:
            gone = started(root, "KDE's own page", wait)
        finally:
            shutil.move(away, ours)
    return gone


def started(root: Path, stands: str, wait: float) -> list[str]:
    with tempfile.TemporaryDirectory() as home:
        env = {"PATH": "/usr/bin:/usr/sbin", "HOME": home, "XDG_RUNTIME_DIR": home, "LANG": "C.UTF-8", "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software",
               "QT_FORCE_STDERR_LOGGING": "1", "DBUS_SESSION_BUS_ADDRESS": "disabled:", "XDG_CURRENT_DESKTOP": "KDE"}
        said = {name: Path(home, name + ".log") for name in PAGES}
        runs = {name: subprocess.Popen([root / program, *more], stdout=subprocess.DEVNULL, stderr=said[name].open("wb"), env=env, start_new_session=True)
                for name, (program, *more) in PAGES.items()}
        words = {name: f"{name}: {stands}" for name in PAGES}
        end = time.monotonic() + wait
        while time.monotonic() < end and not all(line in said[name].read_text(errors="replace") for name, line in words.items()) and any(run.poll() is None for run in runs.values()):
            time.sleep(0.2)
        time.sleep(2)                                               # what is wrong shows a moment later, too
        gone = []
        for name, run in runs.items():
            ended = run.poll()
            if ended is None:
                os.killpg(run.pid, 9)
                run.wait()
            lines = said[name].read_text(errors="replace").splitlines()
            wrong = [line for line in lines if re.search(r"tgos.*\.(qml|js):\d+|/(LockScreen|Logout)\.qml:\d+|No such signal|something that the page needs is missing", line)
                     and not (stands == "KDE's own page" and "org.tgos.signin" in line)]          # that it is away is what this run is about
            silent = words[name] not in "\n".join(lines)
            if silent or ended is not None or wrong:
                gone.append(f"a base in which the page of {name} works: " + " | ".join(
                    [f'it never wrote "{words[name]}" in {wait:.0f} s'] * silent + [f"it ended with {ended}"] * (ended is not None) + (wrong or lines[-5:])))
        return gone


PANELS = ("org.kde.desktopcontainment", "org.kde.kscreen", *(f"org.kde.plasma.{part}" for part in ("icontasks", "kickoff", "systemtray", "digitalclock", "volume", "notifications",
                                                                                                    "mediacontroller", "devicenotifier", "kimpanel")))
DRAWN = "qt.scenegraph.softwarecontext.abstractrenderer"      # Qt's own word in the log once a window has drawn something: what is in it has been read by then


def desktop(root: Path, wait: float = 90) -> list[str]:
    """Loads the bar's buttons, the start menu and the panels once each, with KDE's program that shows one of them in a window, without a screen. The files name parts of KDE, and one name
    too many leaves the bar with a sign for an error in the place of all program buttons (KI-475). A part with a mistake goes along: nobody would notice that the check has gone blind.
    The clipboard is left out. KDE's program for it ends without a screen, so the panel gets an empty one here. What opens only under a pointer is read, but not drawn."""
    names = [name for name in PANELS if (root / PACKAGES / name).is_dir()]
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        for name, page in ("org.kde.plasma.clipboard", "PlasmoidItem {}"), ("org.tgos.mistake", "PlasmoidItem { nothing: 1 }"):
            stands = Path(home, "share/plasma/plasmoids", name)
            (stands / "contents/ui").mkdir(parents=True)
            (stands / "contents/ui/main.qml").write_text(f"import org.kde.plasma.plasmoid\n{page}\n")
            (stands / "metadata.json").write_text(json.dumps({"KPackageStructure": "Plasma/Applet", "X-Plasma-API-Minimum-Version": "6.0", "KPlugin": {"Id": name, "Name": name}}))
        bus = Path(home, "bus")               # one that starts nothing: KDE's services would outlive the check
        bus.write_text(f'<busconfig><type>session</type><listen>unix:dir={home}</listen><policy context="default"><allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/></policy></busconfig>')
        runs = {}
        for name in (*names, "org.tgos.mistake"):
            own = Path(home, name)
            own.mkdir()
            env = {"PATH": "/usr/bin:/usr/sbin", "HOME": str(own), "XDG_RUNTIME_DIR": str(own), "XDG_DATA_HOME": f"{home}/share", "LANG": "C.UTF-8", "XDG_CURRENT_DESKTOP": "KDE",
                   "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "QT_FORCE_STDERR_LOGGING": "1", "QT_LOGGING_RULES": f"{DRAWN}.debug=true", "QT_MESSAGE_PATTERN": "%{category}: %{message}"}
            runs[name] = subprocess.Popen([root / "usr/bin/dbus-run-session", f"--config-file={bus}", "--", root / "usr/bin/plasmawindowed", name], stdout=subprocess.DEVNULL,
                                          stderr=(own / "log").open("wb"), env=env, start_new_session=True)
        said = {name: Path(home, name, "log") for name in runs}
        end = time.monotonic() + wait
        while time.monotonic() < end and any(run.poll() is None and DRAWN not in said[name].read_text(errors="replace") for name, run in runs.items()):
            time.sleep(0.2)
        time.sleep(3)                         # what is wrong with a part that comes later shows a moment later
        gone = []
        for name, run in runs.items():
            ended = run.poll()
            with contextlib.suppress(ProcessLookupError):
                os.killpg(run.pid, 9)
            run.wait()
            lines = said[name].read_text(errors="replace").splitlines()
            wrong = [line for line in lines if re.search(r"error when loading applet|(plasmoids|org/tgos)/\S+\.(qml|js):\d+", line) and "PlasmaWindowedCorona" not in line]   # that it isn't the desktop
            drawn = any(DRAWN in line for line in lines)
            if name == "org.tgos.mistake":
                gone += [] if wrong else ["a base in which a part of the bar with a mistake says so: " + " | ".join(lines[-5:])]
            elif wrong or ended is not None or not drawn:
                gone.append(f"a base in which {name} can be loaded: " + " | ".join([f"it ended with {ended}"] * (ended is not None) + [f"it drew nothing in {wait:.0f} s"] * (not drawn)
                                                                                 + [line[:300] for line in wrong or [line for line in lines if DRAWN not in line][-5:]]))
        return gone


def right_click(root: Path) -> list[str]:
    """What the menus of a right click need: KDE's names for its own entries, and the programs in the menu of the start button."""
    gone = []
    for file, names in MENUS.items():
        code = (root / file).read_bytes() if (root / file).is_file() else b""
        # a short word is also the end of a longer one: "del" of "model"
        gone += [f'"{name}" in {file}, for the menu of a right click' for name in names.split()
                 if not any((b"\0\0" if name in ("del", "remove", "trash") else b"") + f"{name}\0".encode(code_page) in code for code_page in ("utf-8", "utf-16le"))]
    desktop = root / PACKAGES / "org.kde.desktopcontainment/contents/ui/FolderViewLayer.qml"
    if not desktop.is_file() or "org.tgos.menus" not in desktop.read_text():
        gone.append(f"our entries in {desktop.relative_to(root)}, for the menu of the desktop")
    if not (root / KRUNNER).is_file():
        gone.append(f'{KRUNNER}, for "Run" in the menu of the start button')
    gone += [f"{file}, which shortcuts start" for file in OPENERS if not (root / file).exists()]
    buttons = root / TASKBAR[0] / "contents/config/main.xml"
    if not buttons.is_file() or not re.search(r'(?s)<entry name="launchers"[^>]*>.*?<default>[^<]+</default>', buttons.read_text()):
        gone.append(f'KDE\'s own list of programs in {buttons.relative_to(root)}, for "Pin to Taskbar"')
    button = (root / PACKAGES / "org.kde.plasma.kickoff/contents/ui/main.qml").read_text()
    programs = [name for part in re.findall(r"(?s)\bgroup\(\[(.*?)\]\)", button) for name in re.findall(r'"([\w.-]+)"', part)] + re.findall(r'more\.start\("([\w.-]+)"\)', button)
    return gone + [f"the program {name}, for the menu of the start button" for name in programs if not (root / f"usr/share/applications/{name}.desktop").is_file()]


def not_compiled(root: Path) -> list[str]:
    """What the parts in build/ promise in their makes.txt, by name: a style or a frame that is not there shows as KDE's own, and nobody would be told."""
    return [f"{path}, from the compiled part {makes.parent.name}" for makes in sorted((Path(__file__).parent / "build").glob("*/makes.txt"))
            for path in makes.read_text().splitlines() if not (root / path).is_file()]


STORE, STORE_KEYS = "usr/share/ublue-os/bazaar", ("start-on-curated", "hide-auto-update-options", "light-uri", "dark-uri", "can-shrink", "overflow-count")


def store_before(root: Path) -> list[str]:
    """What the front page of the store and its signs rely on: words that the program reads, and that none of our programs is on the list of those that it hides."""
    program, schema, hides = root / "usr/bin/bazaar", root / "usr/share/glib-2.0/schemas/io.github.kolunmi.Bazaar.gschema.xml", root / STORE / "blocklist.yaml"
    code = program.read_bytes() if program.is_file() else b""
    ours = set(re.findall(r"(?m)^ +- ([\w.-]+)$", (Path(__file__).parent / "files" / STORE / "content.yaml").read_text()))
    hidden = set(re.findall(r"(?m)^ *- ([\w-]+(?:\.[\w-]+)+) *$", hides.read_text())) if hides.is_file() else set()
    return [f'"{word}" in usr/bin/bazaar' for word in STORE_KEYS if word.encode() not in code] + [f"{app}, which stands on the front page of the store and is hidden by {STORE}/blocklist.yaml" for app in sorted(ours & hidden)] + (
        [] if schema.is_file() and 'name="force-adwaita-icons"' in schema.read_text() else ["the setting force-adwaita-icons of the store"])


def portal_before(root: Path) -> list[str]:
    """Setup Portal stands in the place of a program of Bazzite's and opens from that program's entry in the menu."""
    entry = root / f"usr/share/applications/{PORTAL_ENTRY}"
    return [] if (root / "usr/bin/yafti_gtk.py").is_file() and entry.is_file() and "\nExec=yafti_gtk.py /usr/share/yafti/yafti.yml\n" in entry.read_text() else [
        f"usr/bin/yafti_gtk.py, which the look replaces, and {entry.name} that starts it with /usr/share/yafti/yafti.yml"]


def portal_after(root: Path) -> list[str]:
    """What Setup Portal is made with, and the list that it shows. What it does not know in the list is no reason to stop: it is left out or gets "Run", and a line says so."""
    text = (root / PORTAL).read_text()
    libraries = {name: root / f"usr/lib64/girepository-1.0/{file}.typelib" for name, file in (("Gtk", "Gtk-4.0"), ("Adw", "Adw-1"), ("GLibUnix", "GLibUnix-2.0"))}
    code = {name: file.read_bytes() if file.is_file() else b"" for name, file in libraries.items()}
    gone = [f"{module}.{name}, which Setup Portal uses" for module, name in sorted(set(re.findall(r"\b(Gtk|Adw|GLibUnix)\.(\w+)", text))) if not re.search(rf"(?<!\w){name}\0".encode(), code[module])]
    gone += [f"{place}, which Setup Portal uses" for place in ("usr/bin/xdg-terminal-exec", "usr/lib*/python3*/site-packages/gi/__init__.py", "usr/lib*/python3*/site-packages/yaml/__init__.py")
             if not next(root.glob(place), None)]
    # whoever chooses other icons gets these from Breeze, and what Breeze does not have from GTK's own
    gone += [f"the icon {name} outside TGOS's own icons" for name in sorted(set(re.findall(r'"([a-z]+(?:-[a-z]+)*-symbolic)"', text)))
             if not any(next(root.glob(f"usr/share/icons/{theme}/**/{name}.*"), None) for theme in ("breeze", "hicolor", "Adwaita"))]

    loader = importlib.machinery.SourceFileLoader("setup_portal", str(root / PORTAL))
    portal = importlib.util.module_from_spec(importlib.util.spec_from_loader("setup_portal", loader))
    loader.exec_module(portal)
    try:
        data = portal.read(str(root / portal.LIST.lstrip("/")))
    except ImportError:
        print("portal-check: NOTE: this Python has no module `yaml`, so nobody has read the list of Setup Portal", file=sys.stderr)
        return gone
    except Exception as error:                       # it is missing, or YAML's own errors
        return gone + [f"{portal.LIST} in a form that can be read: {' '.join(str(error).split())}"]
    for line in portal.unknown(data):
        print("portal-check: NOTE: Setup Portal does not know", line, file=sys.stderr)
    every, here = ({t.id for page in portal.sections(data, known) for t in page.things()} for known in (set(), portal.recipes(root / portal.RECIPES.lstrip("/"))))
    print(f"portal-check: {len(here)} entries. Left out, because this edition has no recipe for them: {', '.join(sorted(every - here)) or 'none'}")
    return gone if here else gone + [f"entries in {portal.LIST}"]


def first_sign_in(root: Path) -> list[str]:
    """What the welcome, Steam's start after it and the entry for the graphics cards need of the base."""
    gone = []
    for names, words in WELCOME.items():
        file = next((root / name for name in names.split() if (root / name).is_file()), None)
        code = file.read_bytes() if file else b""
        gone += [f"{names.split()[0]}, for the first sign-in"] if not file else [f'"{word.strip()}" in {names.split()[0]}' for word in words if word.encode() not in code and word.encode("utf-16le") not in code]
    gone += [f"{file.relative_to(root)}: Setup Portal would open by itself at every sign-in" for file in (root / "etc/xdg/autostart").glob("*.desktop") if "yafti" in file.read_text(errors="replace")]
    return gone


if __name__ == "__main__":
    when, root = sys.argv[1], Path(sys.argv[2])
    if when == "initramfs":
        if gone := initramfs(root, Path(sys.argv[3])):
            sys.exit("The initramfs lacks what the picture of the start needs:\n  " + "\n  ".join(gone))
        print("The initramfs has the picture of the start, its letters, and the way back to a question as text")
        sys.exit()
    asked = {"before": (before, portal_before, store_before, first_sign_in), "after": (start, after, right_click, portal_after), "pages": (pages,), "desktop": (desktop,)}[when]
    gone = [line for ask in asked for line in ask(root)] if (root / "usr/bin/startplasma-wayland").is_file() else []
    if "compiled" in sys.argv[3:]:
        gone += not_compiled(root)
    if gone:
        sys.exit("The look needs what this base does not have:\n  " + "\n  ".join(gone))
