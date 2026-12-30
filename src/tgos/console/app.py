"""Shows the console mode's screens. The base has Qt and its QML engine but no program that shows a file of ours, and the image is built without a compiler.
So this calls the few functions of Qt that such a program consists of. They belong to Qt's public interface, which stays the same for all of Qt 6.

`tgos-console` has systemd start it in the desktop's place (tgos-console-mode.service, tgos.console.shell). One console mode runs at a time: a second start brings the first one to the front.
"""
from __future__ import annotations

import ctypes
import fcntl
import os
import re
import signal
import socket
import subprocess
import sys
import threading
from pathlib import Path

from .shell import REFUSES, UNIT, again, place

APP = "org.tgos.Console"
SCREENS = Path("/usr/share/tgos/console/Main.qml")
SHOW_NOTICE = "/usr/libexec/tgos/tgos-show-notice"
BEATS = 5000            # milliseconds between two signs of life for systemd (WatchdogSec in tgos-console-mode.service)
MOVES = 100             # what Intro.qml ends Qt's loop with: its ring is there and moves by itself, so the program may be busy with the screens
ROOM = 512              # bytes for one object of Qt: each holds two pointers, and what else it needs lies elsewhere


class QString(ctypes.Structure):
    _fields_ = [("d", ctypes.c_void_p), ("text", ctypes.c_void_p), ("length", ctypes.c_ssize_t)]


def string(text: str) -> tuple[QString, ctypes.Array]:
    """A string that Qt only reads. Its text belongs to us, so both have to be kept."""
    raw = text.encode("utf-16-le")
    kept = ctypes.create_string_buffer(raw + b"\0\0")
    return QString(None, ctypes.addressof(kept), len(raw) // 2), kept


def functions() -> dict:
    """What a program that shows QML consists of. AttributeError or OSError: this Qt has it no more (packaging/console/check.py asks at every build)."""
    gui, qml, quick = (ctypes.CDLL(f"libQt6{part}.so.6", mode=ctypes.RTLD_GLOBAL) for part in ("Gui", "Qml", "Quick"))
    a_string, anything = ctypes.POINTER(QString), ctypes.c_void_p
    out = {
        "desktop file": (gui._ZN15QGuiApplication18setDesktopFileNameERK7QString, None, [a_string]),
        "application": (gui._ZN15QGuiApplicationC1ERiPPci, None, [anything, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_char_p), ctypes.c_int]),
        "engine": (qml._ZN21QQmlApplicationEngineC1ERK7QStringP7QObject, None, [anything, a_string, anything]),
        "load": (qml._ZN21QQmlApplicationEngine4loadERK7QString, None, [anything, a_string]),
        "shown": (qml._ZNK21QQmlApplicationEngine11rootObjectsEv, None, [ctypes.POINTER(QString), anything]),       # a list comes back like a string: pointer, pointer, length
        "exec": (gui._ZN15QGuiApplication4execEv, ctypes.c_int, []),
    }
    for function, result, takes in out.values():
        function.restype, function.argtypes = result, takes
    return {name: function for name, (function, _result, _takes) in out.items()}


def tell_systemd(text: str, address: str) -> None:
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM | socket.SOCK_CLOEXEC) as s:
        s.sendto(text.encode(), "\0" + address[1:] if address.startswith("@") else address)


def beat(tell, loop=None) -> tuple:
    """Tells systemd that console mode is there, and from then on that it still answers: from the loop in which Qt also takes the presses, so it stops when that one hangs."""
    loop = loop or ctypes.CDLL("libglib-2.0.so.0")
    call = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)

    def one(_):
        try:
            tell("READY=1\nWATCHDOG=1")
        except OSError as e:
            print(f"tgos-console: systemd doesn't hear us: {e}", file=sys.stderr, flush=True)
        return 1

    def first(_):
        one(None)
        return 0
    kept = call(one), call(first)
    loop.g_timeout_add.argtypes = [ctypes.c_uint, call, ctypes.c_void_p]
    loop.g_timeout_add(0, kept[1], None)
    loop.g_timeout_add(BEATS, kept[0], None)
    return kept


def moving(home: Path, etc: str | None) -> bool:
    """False: the person has turned animations off in KDE's settings."""
    for folder in [home, *(Path(p) for p in (etc or "/etc/xdg").split(":") if p)]:
        try:
            text = (folder / "kdeglobals").read_text(errors="replace")
        except OSError:
            continue
        if found := re.search(r"^\[KDE\]\n(?:(?!\[).*\n)*?AnimationDurationFactor=([\d.]+)", text, re.M):
            return float(found[1] or 1) > 0
    return True


def pointer(folder: Path) -> None:
    """The mouse gets the arrow of console mode (packaging/console/arrow.py), in this program alone. Otherwise Qt has KWin draw the arrow, from the theme that all programs share. Wayland's library knows no
    theme in this folder but the one it falls back on."""
    if (folder / "default/cursors/left_ptr").is_file():
        os.environ["XCURSOR_PATH"] = str(folder)
        os.environ["QT_WAYLAND_DISABLED_INTERFACES"] = "wp_cursor_shape_manager_v1"


def show(file: Path, arguments: list[str]) -> int:
    address = os.environ.pop("NOTIFY_SOCKET", "")           # for this process alone, and not for the programs it asks
    os.environ.pop("QT_NO_GLIB", None)
    pointer(file.with_name("pointer"))
    call = functions()
    words = [str(a).encode() for a in (APP, *arguments)]
    argc, argv = ctypes.c_int(len(words)), (ctypes.c_char_p * (len(words) + 1))(*words, None)
    app, engine, windows = ctypes.create_string_buffer(ROOM), ctypes.create_string_buffer(ROOM), QString()
    name, _kept = string(APP)
    path, _kept_too = string(str(file))
    call["desktop file"](ctypes.byref(name))
    call["application"](app, ctypes.byref(argc), argv, 0x060000)
    first, _kept_first = string(str(file.with_name("Intro.qml")))
    before = 0
    if not any(a.startswith("again=") for a in arguments) and file.with_name("dial.frag.qsb").is_file() and moving(Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config"), os.environ.get("XDG_CONFIG_DIRS")):
        call["engine"](engine, ctypes.byref(first), None)
        call["shown"](ctypes.byref(windows), engine)
        before = windows.length
        if before and (code := call["exec"]()) != MOVES:
            os._exit(code & 0xFF)                           # somebody has ended it before it began
        call["load"](engine, ctypes.byref(path))
    else:
        call["engine"](engine, ctypes.byref(path), None)
    windows = QString()
    call["shown"](ctypes.byref(windows), engine)
    threading.Thread(target=beware, daemon=True).start()    # Qt's part runs outside of Python's lock, so this holds no frame up
    signal.signal(signal.SIGINT, signal.SIG_DFL)            # Python's own answer to it would wait until Qt is done
    sys.stderr.flush()
    if windows.length <= before:
        print(f"tgos-console: {file} can't be shown", file=sys.stderr, flush=True)
        os._exit(1)
    _beats = beat(lambda text: tell_systemd(text, address)) if address else None
    os._exit(call["exec"]() & 0xFF)                         # without taking Qt apart by hand: the windows are closed and nothing is left to write


def stranger(run=subprocess.run) -> str:
    """Who answers the screens in place of tgos-console.service; "" when it is that service itself, or nobody can say. A name on the session bus belongs to whoever takes it first, and a program that
    waits there could tell the page Security that all is well."""
    from .service import NAME
    bus = ["busctl", "--user", "--timeout=30", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus"]

    def ask(argv):
        try:
            p = run(argv, capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired):
            return ""
        return p.stdout.strip() if p.returncode == 0 else ""

    ask([*bus, "StartServiceByName", "su", NAME, "0"])
    owner = ask([*bus, "GetConnectionUnixProcessID", "s", NAME]).removeprefix("u ")
    main = ask(["systemctl", "--user", "show", "-P", "MainPID", "tgos-console.service"])
    file = ask(["systemctl", "--user", "show", "-P", "FragmentPath", "tgos-console.service"])
    if not owner or not main or owner == main and file.startswith("/usr/lib/systemd/user/"):
        return ""
    return f"process {owner} has the name {NAME}, and tgos-console.service is process {main} from {file or 'nowhere'}"


def beware(run=subprocess.run, end=os._exit) -> None:
    if who := stranger():
        print(f"tgos-console: {who}", file=sys.stderr, flush=True)
        try:
            run([SHOW_NOTICE, "--urgency=critical", "--icon=org.tgos.Console", "Console mode can’t open", "Another program stands in its way. Restart your PC and try again."], timeout=40)
        except (OSError, subprocess.TimeoutExpired):
            pass
        end(REFUSES)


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


def start(run=subprocess.run) -> int:
    """Through systemd, which brings the desktop back however console mode ends."""
    if run(["systemctl", "--user", "--quiet", "is-active", UNIT]).returncode == 0:
        return bring_forward()
    code = run(["systemctl", "--user", "start", UNIT]).returncode
    if code and again().exists():
        return 0                                # it has crashed at its start, and opens once more by itself
    if code:
        run([SHOW_NOTICE, "--icon=org.tgos.Console", "Console mode didn’t open", "Try again. If it stays like this, restart your PC."])
    return code


def came_back() -> list[str]:
    """For the screens: whether this console mode opens after a crash of the last one, and what was in front then (tgos.console.shell). What that one said of itself no longer counts."""
    place().unlink(missing_ok=True)
    try:
        return ["again=" + again().read_text()]
    except OSError:
        return []


def main(argv: list[str] | None = None) -> int:
    arguments = sys.argv[1:] if argv is None else argv
    if arguments and arguments[0] in ("-h", "--help"):
        print("tgos-console: opens console mode, the interface for a TV and a controller.")
        return 0
    if not arguments and not os.environ.get("TGOS_CONSOLE_SCREENS"):
        return start()
    lock = only_one(os.environ.get("XDG_RUNTIME_DIR"))
    if lock is None:
        return bring_forward()
    screens = Path(os.environ.get("TGOS_CONSOLE_SCREENS") or SCREENS)
    if not screens.is_file():
        print(f"tgos-console: {screens} is missing", file=sys.stderr)
        return 1
    return show(screens, arguments + (came_back() if arguments[:1] == ["--in-its-place"] else []))


if __name__ == "__main__":
    sys.exit(main())
