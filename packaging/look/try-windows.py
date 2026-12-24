#!/usr/bin/python3
"""Opens windows in an image's own KWin, on a virtual screen, and does with them what a person does: python3 try-windows.py   (in a throwaway container of the image)

    podman run --rm --network=none -v ./packaging/look/try-windows.py:/try.py:ro IMAGE python3 -I /try.py

A frame that KWin cannot use ends it with the first window, and a person is back at the login screen, each time. An effect or an Alt+Tab with one wrong name does nothing. Neither
can be seen in the files. So the build does this with every image before anybody gets it. It takes about 20 seconds and needs no graphics card."""
import os
import re
import socket
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path

FRAME, MOTIONS = "org.tgos.frame", ("scale", "squash", "maximize", "fullscreen", "fadingpopups")
WINDOWS = """import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
for name in "One", "Two", "Three":
    w = Gtk.Window(title=name); w.set_default_size(500, 260); w.add(Gtk.Label(label=name)); w.show_all()
Gtk.main()"""
SAID = re.compile(r"(?i)unavailable|is not (a|installed|defined)|TypeError|ReferenceError|SyntaxError|cannot (load|read|assign)|unable to assign|failed to load|error loading|binding loop|symbol lookup|broken")
TAB, ALT, BUTTON = 15, 56, 0x110
SHIM = os.environ.get("KWIN_PRELOAD", "")       # for a machine without /dev/udmabuf (evidence/edge-case-rounds/plasma-without-a-vm/shim.c answers for it)


class Hand:
    """A pointer and a keyboard, through the interface that KWin has for tests (org_kde_kwin_fake_input, spoken here without a library)."""

    def __init__(self, path):
        self.line, seen, buffer = socket.socket(socket.AF_UNIX), {}, b""
        self.line.connect(path)
        self.say(1, 1, struct.pack("<I", 2))
        self.say(1, 0, struct.pack("<I", 3))
        while 3 not in seen:
            buffer += self.line.recv(65536)
            while len(buffer) >= 8 and len(buffer) >= (size := struct.unpack("<IHH", buffer[:8])[2]):
                (thing, _, _), body, buffer = struct.unpack("<IHH", buffer[:8]), buffer[8:size], buffer[size:]
                if thing == 2:
                    number, length = struct.unpack("<II", body[:8])
                    seen[body[8:7 + length].decode()] = number
                seen.setdefault(thing, True)
        name = "org_kde_kwin_fake_input"
        self.say(2, 0, struct.pack("<I", seen[name]) + self.text(name) + struct.pack("<II", 4, 4))
        self.say(4, 0, self.text("try") + self.text("try"))

    def say(self, thing, what, body=b""):
        self.line.sendall(struct.pack("<IHH", thing, what, 8 + len(body)) + body)

    @staticmethod
    def text(x):
        x = x.encode() + b"\0"
        return struct.pack("<I", len(x)) + x + b"\0" * (-len(x) % 4)

    def move(self, x, y):
        self.say(4, 9, struct.pack("<ii", int(x * 256), int(y * 256)))

    def button(self, down):
        self.say(4, 2, struct.pack("<II", BUTTON, down))

    def key(self, code, down):
        self.say(4, 10, struct.pack("<II", code, down))


def ask(*command):
    return subprocess.run(command, capture_output=True, text=True, timeout=20).stdout.strip()


def session(folder: Path) -> list[str]:
    log, bad = folder / "kwin.log", []
    kwin = subprocess.Popen(["kwin_wayland", "--virtual", "--width", "1280", "--height", "720", "--no-lockscreen", "--socket", "try"],
                            env=os.environ | ({"LD_PRELOAD": SHIM} if SHIM else {}), stdout=log.open("w"), stderr=subprocess.STDOUT)
    path = Path(os.environ["XDG_RUNTIME_DIR"]) / "try"

    def script(code, pause=0.4):
        """Lines of JavaScript inside KWin, and what they print."""
        script.number += 1
        file = folder / f"{script.number}.js"
        file.write_text(f"print('BEGIN{script.number}|');{code}")
        number = ask("qdbus-qt6", "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting.loadScript", str(file), file.stem)
        ask("qdbus-qt6", "org.kde.KWin", f"/Scripting/Script{number}", "org.kde.kwin.Script.run")
        time.sleep(pause)
        return re.findall(r"SAY\|(.*)", log.read_text(errors="replace").rpartition(f"BEGIN{script.number}|")[2])
    script.number = 0

    def alive(after):
        if kwin.poll() is not None:
            raise RuntimeError(f"KWin has ended after this: {after}")

    try:
        for _ in range(150):
            if path.exists() and ask("qdbus-qt6", "org.kde.KWin", "/KWin", "org.kde.KWin.supportInformation"):
                break
            alive("the start")
            time.sleep(0.2)
        time.sleep(1)
        windows = subprocess.Popen([sys.executable, "-I", "-c", WINDOWS], env=os.environ | {"WAYLAND_DISPLAY": "try", "GDK_BACKEND": "wayland"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(50):
            alive("the first window")
            if len(names := script("for (const w of workspace.stackingOrder) if (w.normalWindow) print('SAY|' + w.caption);")) == 3:
                break
        if len(names) != 3:
            return [f"three windows were opened, KWin shows {names}"]
        about = ask("qdbus-qt6", "org.kde.KWin", "/KWin", "org.kde.KWin.supportInformation")
        if f"Plugin: {FRAME}" not in about:
            bad.append("KWin does not take the look's frame, but this: " + (re.findall(r"(?m)^Plugin: (.*)$", about) or ["none"])[0])
        loaded = ask("qdbus-qt6", "org.kde.KWin", "/Effects", "org.kde.kwin.Effects.loadedEffects").split()
        bad += [f"KWin has not loaded the motion {name}" for name in MOTIONS if name not in loaded]

        one = "const w = workspace.stackingOrder.find(w => w.caption === 'One'); workspace.activeWindow = w; "
        for what in ("w.setMaximize(true, true)", "w.setMaximize(false, false)", "w.minimized = true", "w.minimized = false", "w.fullScreen = true", "w.fullScreen = false", "w.frameGeometry = {x: 100, y: 90, width: 500, height: 300}"):
            script(f"{one}{what};")
            alive(what)
        hand = Hand(str(path))
        hand.key(ALT, 1)
        hand.key(TAB, 1)
        hand.key(TAB, 0)
        time.sleep(2)
        for x in 600, 620, 640:                 # on the picture in the middle, which gets a cross then
            hand.move(x, 350)
            time.sleep(0.2)
        time.sleep(0.5)
        alive("Alt+Tab")
        hand.key(ALT, 0)
        time.sleep(0.5)
        if script("print('SAY|' + workspace.activeWindow.caption);") in ([], ["One"]):
            bad.append("Alt+Tab goes to no other window")
        script(one)
        hand.move(300, 110)
        hand.button(1)
        for i in range(20):
            hand.move(300 - 15.7 * i, 110 + 10 * i)
            time.sleep(0.03)
        hand.move(0, 300)
        time.sleep(0.8)
        alive("a window at the edge")
        hand.button(0)
        time.sleep(0.5)
        size = script(f"{one}print('SAY|' + w.frameGeometry.x + ' ' + w.frameGeometry.width);")
        if size != ["0 640"]:
            bad.append(f"a window that is dragged to the left edge does not take the left half: {size}")
        windows.terminate()
        time.sleep(1)
        alive("windows that closed")
        text = log.read_text(errors="replace")
        bad += [f"KWin says: {line[:300]}" for line in dict.fromkeys(text.splitlines()) if SAID.search(line)]
    except (RuntimeError, OSError, KeyError, subprocess.TimeoutExpired) as problem:
        bad += [str(problem), *log.read_text(errors="replace").splitlines()[-15:]]
    finally:
        kwin.kill()
    return bad


def main() -> int:
    if "--inside" in sys.argv:
        bad = session(Path(os.environ["HOME"]))
        print("\n".join(["The windows of the look do not work in this image:", *(f"  {x}" for x in bad)]) if bad else "windows: the image's own KWin opens, moves and closes them as designed")
        return bool(bad)
    if not SHIM and not os.path.exists("/dev/udmabuf"):
        print("windows: not tried, because this machine has no /dev/udmabuf, and KWin cannot draw without a graphics card then", file=sys.stderr)
        return 3
    with tempfile.TemporaryDirectory() as home:
        run, settings = Path(home) / "run", Path(home) / ".config"
        run.mkdir(mode=0o700)
        settings.mkdir()
        # what an account gets from the look at its first login
        said = Path("/usr/share/plasma/look-and-feel/org.tgos.dark.desktop/contents/defaults").read_text()
        (settings / "kwinrc").write_text("[org.kde.kdecoration2]\nlibrary=" + re.search(r"(?m)^library=(.*)$", said)[1] + "\n[Wayland]\nInputMethod=\n")
        env = {"PATH": "/usr/bin:/usr/sbin", "HOME": home, "XDG_RUNTIME_DIR": str(run), "XDG_CURRENT_DESKTOP": "KDE", "XDG_SESSION_TYPE": "wayland", "LANG": "C.UTF-8", "XDG_CONFIG_DIRS": "/etc/xdg",
               "LIBGL_ALWAYS_SOFTWARE": "1", "KWIN_COMPOSE": "O2", "KWIN_EFFECTS_FORCE_ANIMATIONS": "1", "KWIN_WAYLAND_NO_PERMISSION_CHECKS": "1", "QT_FORCE_STDERR_LOGGING": "1",
               "QT_LOGGING_RULES": "kwin_scripting.debug=true;js.debug=true", "GIO_USE_VFS": "local", "NO_AT_BRIDGE": "1", "KWIN_PRELOAD": SHIM}
        with (Path(home) / "errors.log").open("w+") as errors:          # the bus starts programs that nobody needs here, and each says why it cannot run
            done = subprocess.run(["dbus-run-session", sys.executable, "-I", __file__, "--inside"], env=env, timeout=150, stderr=errors).returncode
            if done > 1:
                errors.seek(0)
                print(errors.read()[-2000:], file=sys.stderr)
        return done


if __name__ == "__main__":
    sys.exit(main())
