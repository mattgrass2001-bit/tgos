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
for program in ("kscreen-doctor", "kstart", "systemd-run", "systemctl", "busctl", "pkexec", "qsb-qt6"):
    if not (root / "usr/bin" / program).is_file():
        wrong.append(f"the base has no {program}")
kwin = root / "usr/lib64/libkwin.so.6"
if not kwin.is_file() or not all(x in kwin.read_bytes() for x in (b"cancellogout", b"closeWaylandWindows")):
    wrong.append("KWin no longer asks what to do when a program does not close as the PC turns off, or asks in another way (Notices.qml, Main.qml)")
if not kwin.is_file() or not all(x in kwin.read_bytes() for x in (b"getWindowInfo", b"clientMachine")):
    wrong.append("KWin no longer says which windows are X11 ones, or says it in another way (which() in Windows.qml)")
units = root / "usr/lib/systemd/user"
for unit, needed in {"plasma-plasmashell.service": ("Type=dbus", "BusName=org.kde.plasmashell"), "plasma-core.target": ("Wants=plasma-plasmashell.service",), "plasma-ksmserver.service": (), "plasma-kwin_wayland.service": (), "plasma-ksplash.service": ()}.items():
    if not (units / unit).is_file() or not all(line in (units / unit).read_text().splitlines() for line in needed):
        wrong.append(f"Plasma starts its desktop in another way: {unit} (src/tgos/console/shell.py takes its place and brings it back)")
if not (root / "usr/share/dbus-1/services/org.kde.LogoutPrompt.service").is_file():
    wrong.append("KDE's screen for signing out has another name (the last way out in src/tgos/console/shell.py)")
if not any(b"libglib-2.0.so.0" in file.read_bytes() for file in (root / "usr/lib64").glob("libQt6Core.so.6*")):
    wrong.append("Qt's loop is no longer GLib's (beat() in src/tgos/console/app.py)")
if root == Path("/"):               # inside the image: Qt can be asked itself
    sys.path.insert(0, str(src))
    from tgos.console import app
    try:
        app.functions()
    except (OSError, AttributeError) as e:
        wrong.append(f"Qt has changed: {e}")
if wrong:
    sys.exit("console mode: " + "\nconsole mode: ".join(wrong))
