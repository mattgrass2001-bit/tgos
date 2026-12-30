#!/usr/bin/python3
"""Stops the build when the base lacks something that console mode needs: check.py ROOT QML SRC

Without this a new base would give a console mode that shows nothing, and nobody would know before it was opened.
"""
import re
import sys
from pathlib import Path

root, qml, src = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
wrong = []

for module in sorted({m for f in qml.glob("*.qml") for m in re.findall(r"^import ([a-zA-Z][\w.]*)", f.read_text(), re.M)}):
    if not (root / "usr/lib64/qt6/qml" / module.replace(".", "/") / "qmldir").is_file():
        wrong.append(f"the base has no QML module {module}")
names = root / "usr/lib64/qt6/qml/org/kde/layershell/LayerShellQtQml.qmltypes"
asked = {name for file in qml.glob("*.qml") for name in re.findall(r"LayerShell\.Window\.(\w+)", file.read_text())}
if not names.is_file() or not all(f'"{name}"' in names.read_text() for name in asked):          # then neither a message nor the menu would lie over a game, and nothing would say so
    wrong.append("KDE's part for windows over all others has changed: LayerShellQtQml.qmltypes (Above.qml, Over.qml, Meter.qml)")
if not any(b"StackingOrder" in file.read_bytes() for file in (root / "usr/lib64").glob("libtaskmanager.so.*")):
    wrong.append("KDE's list of windows no longer says which one lies in front of which (bare() in Windows.qml)")
for program in ("kscreen-doctor", "kstart", "systemd-run", "systemctl", "busctl", "pkexec", "qsb-qt6"):
    if not (root / "usr/bin" / program).is_file():
        wrong.append(f"the base has no {program}")
kwin = root / "usr/lib64/libkwin.so.6"
if not kwin.is_file() or not all(x in kwin.read_bytes() for x in (b"cancellogout", b"closeWaylandWindows")):
    wrong.append("KWin no longer asks what to do when a program does not close as the PC turns off, or asks in another way (Notices.qml, Main.qml)")
if not kwin.is_file() or not all(x in kwin.read_bytes() for x in (b"getWindowInfo", b"clientMachine")):
    wrong.append("KWin no longer says which windows are X11 ones, or says it in another way (which() in Windows.qml)")
if not kwin.is_file() or not all(x in kwin.read_bytes() for x in (b"loadScript", b"unloadScript", b"callDBus", b"windowActivated", b"damaged")):
    wrong.append("KWin no longer tells a script about a window's pictures, or loads one in another way (pictures.js, src/tgos/console/pictures.py)")
for part, asked in {"gpu": ("totalVram", "usedVram", "usage", "temperature"), "cpu": ("usage", "averageTemperature"), "memory": ("physical", "used", "total")}.items():
    file = root / f"usr/lib64/qt6/plugins/ksystemstats/ksystemstats_plugin_{part}.so"
    if not file.is_file() or not all(any(x.encode(code) in file.read_bytes() for code in ("utf-8", "utf-16-le")) for x in asked):          # then a line of the performance overlay would be missing, as on a PC that has no such part
        wrong.append(f"KDE's sensors have other names: {file.name} (Sensors.qml)")
units = root / "usr/lib/systemd/user"
for unit, needed in {"plasma-plasmashell.service": ("Type=dbus", "BusName=org.kde.plasmashell"), "plasma-core.target": ("Wants=plasma-plasmashell.service",), "plasma-ksmserver.service": (), "plasma-kwin_wayland.service": (), "plasma-ksplash.service": ()}.items():
    if not (units / unit).is_file() or not all(line in (units / unit).read_text().splitlines() for line in needed):
        wrong.append(f"Plasma starts its desktop in another way: {unit} (src/tgos/console/shell.py takes its place and brings it back)")
if not (root / "usr/share/dbus-1/services/org.kde.LogoutPrompt.service").is_file():
    wrong.append("KDE's screen for signing out has another name (the last way out in src/tgos/console/shell.py)")
if not any(b"libglib-2.0.so.0" in file.read_bytes() for file in (root / "usr/lib64").glob("libQt6Core.so.6*")):
    wrong.append("Qt's loop is no longer GLib's (beat() in src/tgos/console/app.py)")
systemd = root / "usr/lib64/libsystemd.so.0"
if not systemd.is_file() or not all(name.encode() + b"\0" in systemd.read_bytes() for name in sorted(set(re.findall(r"\.(sd_\w+)\(", (src / "tgos/console/button.py").read_text())))):
    wrong.append("libsystemd.so.0 lacks a function that src/tgos/console/button.py calls")
if not (root / "usr/bin/ksmserver").is_file() or b"isShuttingDown" not in (root / "usr/bin/ksmserver").read_bytes() or not (units / "graphical-session.target").is_file():
    wrong.append("Plasma's ksmserver no longer says whether the session ends, or says it in another way (why_not() in src/tgos/console/button.py, Session.qml)")
page = root / Path(__file__).with_name("settings").joinpath("makes.txt").read_text().strip()
top = root / "usr/share/systemsettings/categories/settings-root-category.desktop"
if not (page.parent / "kcm_landingpage.so").is_file() or not top.is_file() or "X-KDE-System-Settings-Category=rootcategory" not in top.read_text().splitlines():
    wrong.append("Settings has its pages in another place, or no top of the list anymore (settings/page.json, settings/makes.txt)")
if root == Path("/"):               # inside the image: Qt can be asked itself
    sys.path.insert(0, str(src))
    from tgos.console import app
    try:
        app.functions()
    except (OSError, AttributeError) as e:
        wrong.append(f"Qt has changed: {e}")
if wrong:
    sys.exit("console mode: " + "\nconsole mode: ".join(wrong))
