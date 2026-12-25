#!/usr/bin/python3
"""Says what the look relies on and the image does not have: python3 check.py before|after ROOT   (only Python's own library)

The look names parts of KDE that are nobody's promise: modules of its panels, fonts, a window switcher, and the file that Plasma reads before a login. A new base that has renamed one
would give a desktop with a hole in it, and nothing would say so before somebody logs in. So install.sh asks here before it changes something and at its end, and the build stops.
A folder without Plasma, as in the unit tests, has nothing to be asked for."""
import gettext
import hashlib
import re
import runpy
import sys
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
         "../libexec/kscreen_osd_service": ("org.kde.kscreen.osd", "OsdSelector", "actions", "clicked", "moveRight")}
INSIDE = "org.kde.plasma.keyboard",                  # a module that is in the program that asks for our file, and nowhere on the disk
LANGUAGES = "cs", "da", "de", "es", "fi", "fr", "it", "ja", "ko", "nb", "nl", "pl", "pt", "pt_BR", "ru", "sv", "tr", "uk", "zh_CN", "zh_TW"
OSD, TIPS = f"{MODULES}/org/kde/plasma/workspace/osd", f"{MODULES}/org/kde/plasma/core"
TASKBAR = f"{PACKAGES}/org.kde.plasma.icontasks", f"{APPLETS}/org.tgos.taskbar.so"
GTK = "etc/skel/.config/gtk-4.0"
FILES = Path(__file__).parent / "files"
# the file of Bazzite that plasma-workspace/env/tgos-look.sh exchanges in accounts that have it as it came
GEOMETRY = "37c0fd3a677ab26a28f68c9657120ea4f0ade6607e4fa51df1a84d0d489afe3b"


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


def unknown(root: Path, files: list[Path], beside: list[Path] = ()) -> list[str]:
    """What KDE has renamed or taken out: a file that names it is not loaded at all, and the bar has a hole where the start button was."""
    names, modules = used(files)
    known, code = {"NormalVolume"}, b""                          # a number of PulseAudioQt's that stands in no list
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
    return [f'"{name}", which our QML files use and no module of KDE has' for name in sorted(names - known) if name.encode() not in code and name.encode("utf-16be") not in code]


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
    """What KDE says in English to somebody who reads another of our languages. A text that KDE has changed is English for everybody, and nothing else would show it."""
    gone, texts = [], borrowed(files)
    named = {(context, text) for f in files if f.name == "words.js" for _, context, text in borrowed([f])}        # our own table has these languages
    ours = {lang: set(re.findall(r'"([^"]+)": "', words)) for f in files if f.name == "Say.qml" for lang, words in re.findall(r'(?s)"(\w+)": \{(.*?)\}', f.read_text())}
    for language in LANGUAGES:
        for catalog in sorted({c for c, _, _ in texts}):
            file = root / f"usr/share/locale/{language}/LC_MESSAGES/{catalog}.mo"
            said = gettext.GNUTranslations(file.open("rb"))._catalog if file.is_file() else {}
            for _, context, text in sorted(t for t in texts if t[0] == catalog):
                key = f"{context}\x04{text}" if context else text
                if not (said.get(key) or said.get((key, 0))) and text not in ours.get(language, ()) and (context, text) not in named:
                    gone.append(f'"{text}" of {catalog} in {language}')
    return gone


def before(root: Path) -> list[str]:
    """A part that has another name now would stand in the tray beside the look's own."""
    ours = root / PACKAGES / "org.kde.plasma.volume/metadata.json"
    if ours.is_file() and "TGOS" in ours.read_text():
        return []                                    # the look is there already
    gone = [f"{APPLETS}/org.kde.plasma.{name}.so, which the look replaces" for name in REPLACED if not (root / f"{APPLETS}/org.kde.plasma.{name}.so").is_file()]
    css = root / GTK / "kde_window_geometry.css"
    if not css.is_file() or hashlib.sha256(css.read_bytes()).hexdigest() != GEOMETRY:
        gone.append(f"{GTK}/{css.name} as it was: with another one, add its checksum in tgos-look.sh, or accounts with it keep it")
    return gone


def after(root: Path) -> list[str]:
    gone = []

    def need(what: str, *places: str) -> None:
        if not any(next(root.glob(place), None) for place in places):
            gone.append(what)

    for program, words in WORDS.items():
        code = (root / "usr/bin" / program).read_bytes()
        gone += [f'"{word}" in {program}' for word in words if word.encode() not in code and word.encode("utf-16le") not in code]
    for module, kind, what in (OSD, "OsdWindow", "the window for short messages"), (TIPS, "ToolTipArea", "the small window beside the pointer"):
        types, own = ("".join(f.read_text() for f in (root / module).glob(name)) for name in ("*.qmltypes", "qmldir"))
        if f"/{kind} " not in types or re.search(r"(?m)^prefer ", own):
            gone.append(f"{what} in {module}, open for a file of our own")
    package, program = (root / x for x in TASKBAR)
    if '"X-Plasma-RootPath": "org.tgos.taskbar"' not in (package / "metadata.json").read_text() or not program.is_file():
        gone.append(f"the buttons of the bar in {TASKBAR[0]}")

    ours = [root / f.relative_to(FILES) for f in sorted(FILES.rglob("*.qml"))] + [package / "contents/ui" / f.name for f in sorted(FILES.with_name("taskbar").glob("*.qml"))]
    # an item of ours that stands before one of KDE's and has KDE's program behind it, and the pages that it takes out of that program
    for link in sorted((FILES / APPLETS).glob("org.tgos.*.so")):
        need(f"the program {link.readlink()} behind an item of the look", f"{APPLETS}/{link.readlink()}")
    for names in sorted(FILES.rglob("qmldir")):
        for item, page in re.findall(r"(?m)^\w+ [\d.]+ qrc:/qt/qml/plasma/applet/(\S+)/(\w+\.qml)$", names.read_text()):
            program = root / APPLETS / (item.replace("/", ".") + ".so")
            if not program.is_file() or page.encode("utf-16be") not in program.read_bytes():
                gone.append(f"the page {page} of {program.name}")
    for module in sorted({m for f in ours for m in re.findall(r"(?m)^import (org\.[\w.]+)", f.read_text())} - set(INSIDE)):
        need(f"the QML module {module}", f"{MODULES}/{module.replace('.', '/')}/qmldir")

    gone += unknown(root, ours, [f for f in (package / "contents/ui").glob("*.qml") if f not in ours])
    gone += untranslated(root, ours + [root / f.relative_to(FILES) for f in sorted(FILES.rglob("*.js"))])
    # what a notice says of itself: a name that KDE has changed would only be empty, and nobody would hear of it
    told = "".join(f.read_text() for f in (root / MODULES / "org/kde/notificationmanager").glob("*.qmltypes"))
    cards = [root / MODULES / "org/tgos/notices" / name for name in ("Card.qml", "List.qml", "Preview.qml")] + [root / PACKAGES / "org.kde.plasma.notifications/contents/ui/Popup.qml"]
    for name in sorted({n for f in cards for n in re.findall(r"\b(?:note|line\.model|place\.model|(?<![\w.])model)\??\.(\w+)", f.read_text())}):
        if name != "accessibleDescription" and f'"{name[0].upper()}{name[1:]}Role"' not in told and not re.search(rf'name: "{name}"', told):
            gone.append(f'"{name}" of a notice')
    menu = (root / PACKAGES / "org.kde.plasma.kickoff/contents/ui/main.qml").read_text()
    for part in re.findall(r'"([^"]+)"', re.search(r"(?s)\brunners: \[(.*?)\]", menu)[1]):
        need(f"the part {part} of the search", f"usr/lib64/qt6/plugins/kf6/krunner/{part}.so", f"usr/share/krunner/dbusplugins/{part}.desktop")

    # whoever chooses another icon theme sees Breeze's pictures, or those of hicolor, where every theme ends
    for name in sorted({n for f in ours for n in re.findall(r'"([a-z0-9]+(?:-[a-z0-9]+)+)"', f.read_text())}):
        if any((root / f"usr/share/icons/TGOS/{part}/{name}.svg").exists() for part in ("lines/22", "places/22", "places/scalable", "apps/scalable", "types/22")):
            need(f"the icon {name} outside TGOS's own icons", *(f"usr/share/icons/{theme}/**/{name}.*" for theme in ("breeze", "hicolor")))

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

    for look in "dark", "light":
        text = (root / LOOKS / f"org.tgos.{look}.desktop/contents/defaults").read_text()
        said = dict(re.findall(r"(?m)^(\w+)=(.*)$", text))
        for name in re.findall(r"(?m)^LayoutName=(.*)$", text):
            need(f"the window switcher {name}", f"usr/share/kwin*/tabbox/{name}/*", f"{LOOKS}/{name}/*")
        need(f"the window frame {said['library']}", f"usr/lib64/qt6/plugins/org.kde.kdecoration*/{said['library']}.so")
        need(f"the colors {said['ColorScheme']}", f"usr/share/color-schemes/{said['ColorScheme']}.colors")
        need(f"the Plasma style {said['name']}", f"usr/share/plasma/desktoptheme/{said['name']}/metadata.json")
        need(f"the picture {said['Image']}", f"usr/share/wallpapers/{said['Image']}/metadata.json")
    return list(dict.fromkeys(gone))


if __name__ == "__main__":
    when, root = sys.argv[1], Path(sys.argv[2])
    if (root / "usr/bin/startplasma-wayland").is_file() and (gone := {"before": before, "after": after}[when](root)):
        sys.exit("The look needs what this base does not have:\n  " + "\n  ".join(gone))
