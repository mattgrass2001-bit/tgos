#!/usr/bin/python3
"""Tries the KWin script org.tgos.steamrests in a KWin without a screen, with windows that only call themselves Steam and a game: python3 -I try-steam-rests.py SCRIPT-FOLDER [without]

It starts its own message bus, its own KWin and its own Xwayland in an empty home folder, draws with the processor, and touches nothing of the desktop that runs. `without` leaves the script off, to
see what KWin does by itself. It takes about a minute. Exit status 1: something was not as expected."""
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

WINDOW = """import gi, sys
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, Gdk, GLib
name, kind, draws = sys.argv[1:4]
Gdk.set_program_class(kind)
w = Gtk.Window(title=name); w.set_default_size(700, 400); n = [0]
def draw(area, c):
    n[0] += 1; c.set_source_rgb(n[0] % 2, .5, .5); c.paint()
area = Gtk.DrawingArea(); area.connect("draw", draw); w.add(area)
if draws == "draws": GLib.timeout_add(16, lambda: area.queue_draw() or True)
if "full" in sys.argv: w.fullscreen()
if "bare" in sys.argv: w.set_decorated(False); w.move(0, 0); w.resize(1280, 720)
w.connect("destroy", Gtk.main_quit); w.show_all(); Gtk.main()"""


def ask(*command):
    return subprocess.run(command, capture_output=True, text=True, timeout=20).stdout.strip()


def inside(source: Path, without: bool) -> int:
    folder, bad, count = Path(os.environ["HOME"]), 0, 0
    log = folder / "kwin.log"
    (folder / "tell").write_text('#!/bin/sh\necho "$DISPLAY $XAUTHORITY" > "$HOME/display"\n')          # KWin starts this and tells it the number of its Xwayland
    (folder / "tell").chmod(0o755)
    kwin = subprocess.Popen(["kwin_wayland", "--virtual", "--width", "1280", "--height", "720", "--xwayland", "--no-lockscreen", "--socket", "try", f"{folder}/tell"], cwd=folder, stdout=log.open("a"), stderr=subprocess.STDOUT)
    programs = {}

    def script(code, pause=.3):
        nonlocal count
        count += 1
        (file := folder / f"{count}.js").write_text(f"print('BEGIN{count}|');{code}")
        number = ask("qdbus-qt6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.loadScript", str(file), file.stem)
        ask("qdbus-qt6", "org.kde.KWin", f"/Scripting/Script{number}", "org.kde.kwin.Script.run")
        time.sleep(pause)
        return re.findall(r"SAY\|(.*)", log.read_text(errors="replace").rpartition(f"BEGIN{count}|")[2])

    def named(name): return f"workspace.windowList().find(w => w.caption === '{name}')"

    def opens(name, kind, *how):
        programs[name] = subprocess.Popen([sys.executable, "-I", "-c", WINDOW, name, kind, *(how or ("rests",))], env=os.environ | {"GDK_BACKEND": "x11", "DISPLAY": display, "XAUTHORITY": key}, stdout=log.open("a"), stderr=subprocess.STDOUT)
        for _ in range(40):
            if script(f"if ({named(name)}) print('SAY|yes');", .2):
                return
        raise SystemExit(f"the window {name} does not open. KWin says:\n" + log.read_text(errors="replace")[:3000])

    def closes(name):
        programs.pop(name).terminate()

    def now():
        """The windows from the back to the front, `-` before a minimized one and `*` after the one with the focus."""
        return " ".join(script("print('SAY|' + workspace.stackingOrder.filter(w => w.normalWindow).map(w => (w.minimized ? '-' : '') + w.caption + (w === workspace.activeWindow ? '*' : '')).join(' '));"))

    def check(what, wanted, wait=2.0):
        nonlocal bad
        time.sleep(wait)
        have = now()
        bad += have != wanted
        print(f"{'ok  ' if have == wanted else 'BAD '} {what}: {have}" + ("" if have == wanted else f"   (expected: {wanted})"), flush=True)

    def drawings(seconds=4):
        # KWin writes the lines of this file in pieces, so the times in it count and not its length
        def lines(): return [int(x.split(",")[1]) for f in folder.glob("kwin perf statistics*.csv") for x in f.read_text().splitlines()[1:] if x.count(",") == 8]
        start = time.monotonic_ns()
        time.sleep(seconds)
        end = time.monotonic_ns()
        return start, end, lines

    try:
        for _ in range(100):
            if ask("qdbus-qt6", "org.kde.KWin", "/KWin", "org.kde.KWin.supportInformation"):
                break
            time.sleep(.2)
        for _ in range(50):
            if (folder / "display").exists() and (told := (folder / "display").read_text()).endswith("\n"):
                break
            time.sleep(.2)
        display, _, key = told.strip().partition(" ")
        print(f"KWin {ask('kwin_wayland', '--version').split()[-1]}, the script is {'on' if ask('qdbus-qt6', 'org.kde.KWin', '/Scripting', 'org.kde.kwin.Scripting.isScriptLoaded', 'org.tgos.steamrests') == 'true' else 'off'}")
        opens("Editor", "editor")
        opens("Steam", "steam", "draws")
        check("Steam in front of another window", "Editor Steam*")
        opens("Game", "game", "rests", "full")
        check("a game in full screen", "Editor -Steam Game*")
        closes("Game")
        check("the game ends: Steam is back and has the focus, as without the script", "Editor Steam*", 1)
        opens("Game", "game", "rests", "bare")
        check("a game without a frame that has the size of the screen", "Editor -Steam Game*")
        script(f"workspace.activeWindow = {named('Editor')};")
        check("Alt+Tab to another window: Steam is back at its place, without the focus", "Steam Game Editor*", 1)
        script(f"workspace.activeWindow = {named('Game')};")
        check("and back to the game", "-Steam Editor Game*")
        script(f"workspace.activeWindow = {named('Steam')};")
        check("Steam from the taskbar during the game", "Editor Game Steam*")
        script(f"workspace.activeWindow = {named('Game')};")
        check("and back to the game", "Editor -Steam Game*")
        closes("Game")
        check("the game ends", "Editor Steam*", 1)
        script(f"{named('Steam')}.minimized = true;")
        opens("Game", "game", "rests", "full")
        time.sleep(1.5)
        closes("Game")
        check("somebody minimized Steam before the game: it stays so", "Editor* -Steam", 1)
        script(f"workspace.activeWindow = {named('Steam')};")
        opens("Console", "org.tgos.console", "rests", "full")
        check("console mode", "Editor -Steam Console*")
        opens("Game", "game", "rests", "full")
        check("a game from console mode", "Editor -Steam Console Game*")
        closes("Game")
        check("that game ends: console mode is in front and Steam away", "Editor -Steam Console*", 1.5)
        closes("Console")
        check("console mode ends", "Editor Steam*", 1)
        script(f"{named('Steam')}.fullScreen = true;")
        opens("Game", "game", "rests", "full")
        check("Big Picture is left alone", "Editor Steam Game*")
        closes("Game")
        time.sleep(1)
        script(f"{named('Steam')}.fullScreen = false; {named('Steam')}.frameGeometry = {{x: 900, y: 100, width: 700, height: 400}};")
        opens("Window", "game")
        script(f"{named('Window')}.frameGeometry = {{x: 0, y: 0, width: 1280, height: 719}};")
        check("a window that leaves a line of the screen free is no game", "Editor Steam Window*")
        script(f"{named('Window')}.setMaximize(true, true);")
        check("a maximized window is no game", "Editor Steam Window*")
        closes("Window")
        time.sleep(1)
        # how often KWin draws behind a game that stands still
        opens("Game", "game", "rests", "full")
        time.sleep(3)
        start, end, lines = drawings()
        closes("Game")                                                # what moves now fills the file up
        time.sleep(6)
        n = sum(start <= t < end for t in lines())
        print(f"KWin drew {n / 4:.1f} times a second behind a game that stood still, with a Steam window that draws 60 times a second")
        bad += (n > 8) != without
        for line in log.read_text(errors="replace").splitlines():
            if re.search(r"steamrests|TypeError|ReferenceError|SyntaxError", line):
                print("KWin says:", line[:300])
                bad += 1
    finally:
        for p in programs.values():
            p.kill()
        kwin.terminate()
        kwin.wait(20)
    return bool(bad)


def main() -> int:
    source, without = Path(sys.argv[1]).resolve(), "without" in sys.argv
    if "--inside" in sys.argv:
        return inside(source, without)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as home:
        for name in "run", "share/kwin/scripts", "config", "cache":
            (Path(home) / name).mkdir(parents=True, mode=0o700)
        (Path(home) / "share/kwin/scripts/org.tgos.steamrests").symlink_to(source)
        if without:
            (Path(home) / "config/kwinrc").write_text("[Plugins]\norg.tgos.steamrestsEnabled=false\n")
        env = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "HOME": home, "XDG_RUNTIME_DIR": f"{home}/run", "XDG_DATA_HOME": f"{home}/share", "XDG_CONFIG_HOME": f"{home}/config", "XDG_CACHE_HOME": f"{home}/cache",
               "XDG_SESSION_TYPE": "wayland", "KWIN_COMPOSE": "O2", "KWIN_RENDER_NODES": "", "LIBGL_ALWAYS_SOFTWARE": "1", "KWIN_LOG_PERFORMANCE_DATA": "1", "QT_LOGGING_RULES": "kwin_scripting.debug=true;js.debug=true", "GIO_USE_VFS": "local", "NO_AT_BRIDGE": "1", "QT_FORCE_STDERR_LOGGING": "1"}
        return subprocess.run(["dbus-run-session", sys.executable, "-I", __file__, str(source), *(["without"] if without else []), "--inside"], env=env, timeout=400).returncode


if __name__ == "__main__":
    raise SystemExit(main())
