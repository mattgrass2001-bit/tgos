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
for program in ("kscreen-doctor", "kstart", "systemd-run", "systemctl", "busctl", "pkexec"):
    if not (root / "usr/bin" / program).is_file():
        wrong.append(f"the base has no {program}")
kwin = root / "usr/lib64/libkwin.so.6"
if not kwin.is_file() or not all(x in kwin.read_bytes() for x in (b"cancellogout", b"closeWaylandWindows")):
    wrong.append("KWin no longer asks what to do when a program does not close as the PC turns off, or asks in another way (Notices.qml, Main.qml)")
if not kwin.is_file() or not all(x in kwin.read_bytes() for x in (b"getWindowInfo", b"clientMachine")):
    wrong.append("KWin no longer says which windows are X11 ones, or says it in another way (which() in Windows.qml)")
if root == Path("/"):               # inside the image: Qt can be asked itself
    sys.path.insert(0, str(src))
    from tgos.console import app
    try:
        app.functions()
    except (OSError, AttributeError) as e:
        wrong.append(f"Qt has changed: {e}")
if wrong:
    sys.exit("console mode: " + "\nconsole mode: ".join(wrong))
