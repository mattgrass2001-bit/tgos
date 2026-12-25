#!/usr/bin/python3
"""Says what the look relies on and the image does not have: python3 check.py before|after ROOT   (only Python's own library)
And what the finished initramfs lacks of the start's picture: python3 check.py initramfs ROOT INITRAMFS   (reads it with ROOT/usr/lib/tgos/src)

The look names parts of KDE that are nobody's promise: modules of its panels, fonts, a window switcher, and the file that Plasma reads before a login. A new base that has renamed one
would give a desktop with a hole in it, and nothing would say so before somebody logs in. So install.sh asks here before it changes something and at its end, and the build stops.
A folder without Plasma, as in the unit tests, has nothing to be asked for."""
import hashlib
import re
import sys
from pathlib import Path

REPLACED = "kickoff", "volume", "networkmanagement", "bluetooth", "battery", "brightness"
APPLETS, PACKAGES, MODULES = "usr/lib64/qt6/plugins/plasma/applets", "usr/share/plasma/plasmoids", "usr/lib64/qt6/qml"
LOOKS = "usr/share/plasma/look-and-feel"
# what startplasma has to know for plasma-workspace/env/tgos-look.sh to work; Qt keeps some of its words with two bytes for each letter
WORDS = {"startplasma-wayland": ("plasma-workspace/env", "/kdedefaults", "/package", "LookAndFeelPackage"),
         "plasmashell": ("org.kde.plasma.workspace.osd", "osdValue", "osdMaxValue", "osdAdditionalText", "showingProgress")}   # and plasmashell for our Osd.qml
OSD = f"{MODULES}/org/kde/plasma/workspace/osd"
GTK = "etc/skel/.config/gtk-4.0"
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


def used(files: list[Path]) -> tuple[set[str], set[str]]:
    """Every type, property and signal that our QML files name and do not declare themselves, and the modules that they come from."""
    def bare(text: str) -> str:
        return re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\\n])*"|`[^`]*`', lambda m: '""' if m[0][0] in '"`' else "", text, flags=re.S)
    text = "\n".join(bare(f.read_text()) for f in files)
    names = set(re.findall(r"\b(?:[A-Z]\w*\.)?([A-Z]\w+)\s*\{", text))
    names |= set(re.findall(r"(?m)(?:^|[{;])[ \t]*(?:[A-Z]\w*\.)?([a-z]\w*)(?:\.\w+)*[ \t]*[:{]", text)) - {"else", "try", "default"}
    names |= set(re.findall(r"function (on[A-Z]\w*)\(", text))
    modules = dict(re.findall(r"(?m)^import (org\.[\w.]+)(?: as (\w+))?", text))
    for one, two in re.findall(rf"\b(?:{'|'.join(filter(None, modules.values()))})\.(\w+)(?:\.(\w+))?", text):
        names |= {one, two} - {""}
    # and what is asked of an object of KDE's by the name that we gave it
    objects = {x or y for x, y in re.findall(rf"\b(?:{'|'.join(filter(None, modules.values()))})\.\w+(?:\s*\{{[^{{}}]*?\bid: (\w+)| (\w+):)", text)}
    names |= set(re.findall(rf"\b(?:{'|'.join(objects)})(?=\??\.(\w+))", text))
    names = {name[2].lower() + name[3:].removesuffix("Changed") if re.match("on[A-Z]", name) else name for name in names}
    ours = {f.stem for f in files} | set(re.findall(r"\b(?:property\s+[\w.<>]+|signal|function|id:|component)\s+(\w+)", text))
    return names - ours, {m for m in modules if not m.startswith("org.tgos.")}


def unknown(root: Path, files: list[Path]) -> list[str]:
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
    return [f'"{name}", which our QML files use and no module of KDE has' for name in sorted(names - known) if name.encode() not in code]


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


def after(root: Path) -> list[str]:
    gone = []

    def need(what: str, *places: str) -> None:
        if not any(next(root.glob(place), None) for place in places):
            gone.append(what)

    for program, words in WORDS.items():
        code = (root / "usr/bin" / program).read_bytes()
        gone += [f'"{word}" in {program}' for word in words if word.encode() not in code and word.encode("utf-16le") not in code]
    types, own = ("".join(f.read_text() for f in (root / OSD).glob(name)) for name in ("*.qmltypes", "qmldir"))
    if "/OsdWindow " not in types or re.search(r"(?m)^prefer ", own):
        gone.append(f"the window for short messages in {OSD}, open for a file of our own")

    ours = [root / OSD / "Osd.qml"] + [f for name in ("kickoff", "volume") for f in (root / PACKAGES / f"org.kde.plasma.{name}").rglob("*.qml")] + list((root / MODULES / "org/tgos/look").glob("*.qml"))
    for module in sorted({m for f in ours for m in re.findall(r"(?m)^import (org\.[\w.]+)", f.read_text())}):
        need(f"the QML module {module}", f"{MODULES}/{module.replace('.', '/')}/qmldir")

    gone += unknown(root, ours)
    menu = (root / PACKAGES / "org.kde.plasma.kickoff/contents/ui/main.qml").read_text()
    for part in re.findall(r'"([^"]+)"', re.search(r"(?s)\brunners: \[(.*?)\]", menu)[1]):
        need(f"the part {part} of the search", f"usr/lib64/qt6/plugins/kf6/krunner/{part}.so", f"usr/share/krunner/dbusplugins/{part}.desktop")

    # whoever chooses another icon theme sees Breeze's pictures, or those of hicolor, where every theme ends
    for name in sorted({n for f in ours for n in re.findall(r'"([a-z0-9]+(?:-[a-z0-9]+)+)"', f.read_text())}):
        if any((root / f"usr/share/icons/TGOS/{part}/{name}.svg").exists() for part in ("lines/22", "places/22", "places/scalable", "apps/scalable", "types/22")):
            need(f"the icon {name} outside TGOS's own icons", *(f"usr/share/icons/{theme}/**/{name}.*" for theme in ("breeze", "hicolor")))

    if "@import 'kde_window_geometry.css';" not in (root / GTK / "gtk.css").read_text():
        gone.append(f"the line in {GTK}/gtk.css that reads the colors for programs made with GTK 4")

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
    if when == "initramfs":
        if gone := initramfs(root, Path(sys.argv[3])):
            sys.exit("The initramfs lacks what the picture of the start needs:\n  " + "\n  ".join(gone))
        print("The initramfs has the picture of the start, its letters, and the way back to a question as text")
        sys.exit()
    if (root / "usr/bin/startplasma-wayland").is_file() and (gone := {"before": before, "after": lambda x: start(x) + after(x)}[when](root)):
        sys.exit("The look needs what this base does not have:\n  " + "\n  ".join(gone))
