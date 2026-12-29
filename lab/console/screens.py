#!/usr/bin/env python3
"""Runs the screens of console mode (packaging/console/qml) with a real Qt and says what went wrong. It needs no screen, and asks and changes nothing of this PC:
neither its session bus nor its system bus can be reached from there, also not by KDE's own parts, which would search for networks.

    screens.py [WORD...]     the cases of screens.qml, on a PC that is made up: which buttons somebody presses, what opens and closes meanwhile, and what has to come of it.
                             pc/ has the stand-ins for the parts of KDE: the list of windows, the notices, the networks, the session bus. With WORDs only the cases that have one of them in the name.
                             seed=N: another order for the cases that press anything at all
    screens.py --kde         KDE's own parts in place of the stand-ins (open.qml): whether console mode and every page of its settings open. For the image, which has them.

Qt comes from the PC, or from the package PySide6-Essentials of Python's index: --qt is that one's folder "Qt". The program that shows the screens is console mode's own (src/tgos/console/app.py).
It ends with 0 when every case went well to its end and Qt had nothing to say about any of the files.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ON_PURPOSE = re.compile(r"^Backdrop\.qml:\d+:\d+: QML Image: Cannot open: file:///nowhere\.png$\n?", re.M)       # one case gives a game a picture that isn't there. Qt says so, and that is right
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]


def modules(folder: Path) -> None:
    """Writes down for Qt what is in each folder of the stand-ins."""
    for inside in {f.parent for f in folder.rglob("*.qml")}:
        lines = [f"module {'.'.join(inside.relative_to(folder).parts)}"]
        lines += [("singleton " if "pragma Singleton" in f.read_text() else "") + f"{f.stem} 1.0 {f.name}" for f in sorted(inside.glob("*.qml"))]
        (inside / "qmldir").write_text("\n".join(lines) + "\n")


def prepare(qml: Path, into: Path, kde: bool) -> Path:
    shutil.copytree(qml, into / "qml")
    if kde:
        return Path(shutil.copy(HERE / "open.qml", into / "qml/Open.qml"))
    shutil.copytree(HERE / "pc", into / "pc")
    modules(into / "pc")
    for f in (into / "qml").glob("*.qml"):                  # what a stand-in can't have: a type with a small first letter, and one that adds something to a window
        f.write_text(re.sub(r"^import org\.kde\.layershell.*\n|^ +LayerShell\.Window\..*\n", "", re.sub(r"\bnew DBus\.(\w+)\(", r"DBus.Value.\1(", f.read_text()), flags=re.M))
    return Path(shutil.copy(HERE / "screens.qml", into / "qml/Screens.qml"))


def run(words=(), qml: Path = REPO / "packaging/console/qml", qt: Path | None = None, kde: bool = False, seconds: float = 100) -> tuple[int, str]:
    """(0 when all is well, what was said)"""
    with tempfile.TemporaryDirectory(prefix="tgos-screens-") as made:
        env = {k: v for k, v in os.environ.items() if k in ("PATH", "LD_LIBRARY_PATH", "TMPDIR")} | {
            "HOME": made, "XDG_RUNTIME_DIR": made, "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nowhere", "DBUS_SYSTEM_BUS_ADDRESS": "unix:path=/nowhere", "LC_ALL": "C.UTF-8", "PYTHONPATH": str(REPO / "src"), "PYTHONDONTWRITEBYTECODE": "1",
            "TGOS_CONSOLE_SCREENS": str(prepare(qml, Path(made), kde)), "QML_IMPORT_PATH": f"{made}/pc" + (f":{qt}/qml" if qt else ""), "QML_DISABLE_DISK_CACHE": "1",
            "QT_QPA_PLATFORM": "offscreen", "QT_QUICK_BACKEND": "software", "QT_FORCE_STDERR_LOGGING": "1"}
        if qt:
            env |= {"LD_LIBRARY_PATH": f"{qt}/lib:{env.get('LD_LIBRARY_PATH', '')}", "QT_PLUGIN_PATH": f"{qt}/plugins"}
        try:
            p = subprocess.run([sys.executable, "-m", "tgos.console.app", *words], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=seconds, env=env, stdin=subprocess.DEVNULL)
            code, raw = p.returncode, p.stderr
        except subprocess.TimeoutExpired as e:
            code, raw = 1, (e.stderr or b"") + f"BAD: it did not end within {seconds:.0f} seconds\n".encode()
    said = raw.decode(errors="replace").replace(f"file://{made}/qml/", "").replace(f"file://{made}/", "")
    if not code and not re.search(r"^(qml: )?END ", said, re.M):
        code, said = 1, said + "BAD: console mode ended before the last case was over\n"
    return code or int(bool(re.search(r"^(?!file:)\S+\.(qml|js):\d+", ON_PURPOSE.sub("", said), re.M))), said


if __name__ == "__main__":
    ask = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ask.add_argument("--qml", type=Path, default=REPO / "packaging/console/qml", help="the folder with the screens")
    ask.add_argument("--qt", type=Path)
    ask.add_argument("--kde", action="store_true")
    ask.add_argument("--seconds", type=float, default=100)
    ask.add_argument("words", nargs="*")
    a = ask.parse_args()
    code, said = run(a.words, a.qml.absolute(), a.qt and a.qt.absolute(), a.kde, a.seconds)
    print(said, end="")
    sys.exit(code)
