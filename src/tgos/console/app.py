"""Shows the console mode's screens. The base has Qt and its QML engine but no program that shows a file of ours, and the image is built without a compiler.
So this calls the four functions of Qt that such a program consists of. They belong to Qt's public interface, which stays the same for all of Qt 6.

One console mode runs at a time: a second start brings the first one to the front.
"""
from __future__ import annotations

import ctypes
import fcntl
import os
import signal
import sys
from pathlib import Path

APP = "org.tgos.Console"
SCREENS = Path("/usr/share/tgos/console/Main.qml")
ROOM = 512          # bytes for one object of Qt: each holds two pointers, and what else it needs lies elsewhere


class QString(ctypes.Structure):
    _fields_ = [("d", ctypes.c_void_p), ("text", ctypes.c_void_p), ("length", ctypes.c_ssize_t)]


def string(text: str) -> tuple[QString, ctypes.Array]:
    """A string that Qt only reads. Its text belongs to us, so both have to be kept."""
    raw = text.encode("utf-16-le")
    kept = ctypes.create_string_buffer(raw + b"\0\0")
    return QString(None, ctypes.addressof(kept), len(raw) // 2), kept


def show(file: Path, arguments: list[str]) -> None:
    gui, qml = ctypes.CDLL("libQt6Gui.so.6", mode=ctypes.RTLD_GLOBAL), ctypes.CDLL("libQt6Qml.so.6", mode=ctypes.RTLD_GLOBAL)
    call = {
        "desktop file": (gui._ZN15QGuiApplication18setDesktopFileNameERK7QString, None, [ctypes.POINTER(QString)]),
        "application": (gui._ZN15QGuiApplicationC1ERiPPci, None, [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_char_p), ctypes.c_int]),
        "engine": (qml._ZN21QQmlApplicationEngineC1ERK7QStringP7QObject, None, [ctypes.c_void_p, ctypes.POINTER(QString), ctypes.c_void_p]),
        "exec": (gui._ZN15QGuiApplication4execEv, ctypes.c_int, []),
    }
    for function, result, takes in call.values():
        function.restype, function.argtypes = result, takes
    words = [str(a).encode() for a in (APP, *arguments)]
    argc, argv = ctypes.c_int(len(words)), (ctypes.c_char_p * (len(words) + 1))(*words, None)
    app, engine = ctypes.create_string_buffer(ROOM), ctypes.create_string_buffer(ROOM)
    name, _kept = string(APP)
    path, _kept_too = string(str(file))
    call["desktop file"][0](ctypes.byref(name))
    call["application"][0](app, ctypes.byref(argc), argv, 0x060000)
    call["engine"][0](engine, ctypes.byref(path), None)
    signal.signal(signal.SIGINT, signal.SIG_DFL)            # Python's own answer to it would wait until Qt is done
    os._exit(call["exec"][0]() & 0xFF)                      # without taking Qt apart by hand: the windows are closed and nothing is left to write


def only_one(folder: str | None) -> int | None:
    """The file that is locked while this console mode runs; None: another one has it."""
    if not folder:
        return -1
    fd = os.open(os.path.join(folder, "tgos-console.lock"), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        return None
    return fd


def bring_forward() -> int:
    from gi.repository import Gio, GLib

    from .service import FACE, NAME, PATH
    try:
        Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(NAME, PATH, FACE, "Show", None, None, Gio.DBusCallFlags.NONE, 5000, None)
    except GLib.Error as e:
        print(f"tgos-console: console mode is running, and it couldn't be brought to the front: {e.message}", file=sys.stderr)
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments and arguments[0] in ("-h", "--help"):
        print("tgos-console: opens console mode, the interface for a TV and a controller.")
        return 0
    lock = only_one(os.environ.get("XDG_RUNTIME_DIR"))
    if lock is None:
        return bring_forward()
    screens = Path(os.environ.get("TGOS_CONSOLE_SCREENS") or SCREENS)
    if not screens.is_file():
        print(f"tgos-console: {screens} is missing", file=sys.stderr)
        return 1
    show(screens, arguments)
    return 1


if __name__ == "__main__":
    sys.exit(main())
