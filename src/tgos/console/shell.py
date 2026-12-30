"""Console mode in the desktop's place. Plasma's shell (the desktop, its bar, the start menu and the small notices) ends once console mode has opened, and starts again before console mode closes.
KWin and everything that is open stay as they are.

One of the two is always there. Console mode asks for `take` when its own picture is on the screen, and for `give` while it is still there: when the desktop doesn't come, console mode stays and
says so. A crash and a hang are systemd's: whatever way tgos-console-mode.service ends, it runs `after`. After the first crash that opens console mode again, and after everything else it brings the desktop back.
"""
from __future__ import annotations

import fcntl
import os
import subprocess
import sys
import time
from pathlib import Path

UNIT, DESKTOP, SESSION = "tgos-console-mode.service", "plasma-plasmashell.service", "graphical-session.target"
AGAIN = "tgos-console-again.service"
SPLASH = "plasma-ksplash.service"
NOTICES = "org.freedesktop.Notifications"
SESSION_ENDS = 3            # how console mode ends when the PC turns off, restarts or somebody signs out (Main.qml)
REFUSES = 4                 # and how when it won't open: another program has the name of its service (app.py). A second try would find the same
ONCE = 600.0                # console mode opens again by itself once in so many seconds
COMES = 30.0                # seconds for the desktop to come up
LOADS = 8.0                 # and for its bar, after which it is worth looking at
QUIET = ("/.cache/", "/.config/", "/.local/share/", "/.local/state/")       # where Plasma writes for itself


def run(argv: list[str], seconds: float = 10, keeps: tuple = ()) -> tuple[int, str]:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=seconds, stdin=subprocess.DEVNULL, pass_fds=keeps)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, f"{argv[0]}: {e}"
    return p.returncode, (p.stdout if p.returncode == 0 else p.stderr or p.stdout).strip()


def systemctl(*words: str, seconds: float = 10, keeps: tuple = ()) -> tuple[int, str]:
    return run(["systemctl", "--user", *words], seconds, keeps)


def state(unit: str) -> str:
    return systemctl("show", "-P", "ActiveState", unit)[1]


def first(env=os.environ) -> Path:
    """There from the sign-in on, until console mode has opened: Plasma's shell doesn't start as long as it is (packaging/console/first.conf)."""
    return Path(env.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "tgos-console-first"


def again(env=os.environ) -> Path:
    """There from a crash on, until the next console mode has opened: Plasma's shell doesn't start as long as it is, as after signing in. In it stands what was in front: "game", or "home"."""
    return first(env).with_name("tgos-console-again")


def place(env=os.environ) -> Path:
    """What the person sees while console mode runs: "game" when another program is in front, "desktop" on the way there, nothing on its own pages."""
    return first(env).with_name("tgos-console-place")


def turn(seconds: float, clock=time.monotonic, wait=time.sleep, env=os.environ) -> int:
    """Only one at a time ends the desktop or brings it back: console mode may crash in the moment in which the desktop ends for it. The file that is locked until it is closed; also when somebody
    else still has it after so many seconds."""
    fd = os.open(first(env).with_name("tgos-console-desktop.lock"), os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600)
    until = clock() + seconds
    while True:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return fd
        except OSError:
            if clock() >= until:
                return fd
        wait(0.1)


def failed(env=os.environ) -> Path:
    """Console mode has ended by itself, and none has opened since. The next sign-in leads to the desktop then, once (packaging/console/sign-in.sh)."""
    return Path(env.get("XDG_STATE_HOME") or Path.home() / ".local/state") / "tgos/console-failed"


# --- is the desktop at work? --------------------------------------------------------------------------------------------------------------------------------------------

def writes(pid: int, proc: Path = Path("/proc")) -> bool:
    """Whether this process has a file of the person open for writing. Files that somebody copies on the desktop itself are copied by Plasma's shell, and it would end in the middle of one."""
    try:
        open_ = list((proc / str(pid) / "fd").iterdir())
    except OSError:
        return False
    for fd in open_:
        try:
            file, flags = os.readlink(fd), (proc / str(pid) / "fdinfo" / fd.name).read_text().split("flags:", 1)[1].split(None, 1)[0]
        except (OSError, IndexError):
            continue
        if int(flags, 8) & 3 and file.startswith(("/home/", "/var/home/", "/mnt/", "/run/media/", "/run/mount/", "/media/", "/var/mnt/")) and not any(q in file for q in QUIET):
            return True
    return False


def busy(times: int = 5, wait=time.sleep, groups: Path = Path("/sys/fs/cgroup")) -> bool:
    """From another PC on the network it is a helper of the shell that copies, in the same unit."""
    group = systemctl("show", "-P", "ControlGroup", DESKTOP)[1].strip("/")
    for i in range(times):                          # between two small files none is open
        try:
            pids = (groups / group / "cgroup.procs").read_text().split() if group else []
        except OSError:
            return False
        if any(writes(int(pid)) for pid in pids):
            return True
        if i + 1 < times:
            wait(0.1)
    return False


# --- one takes the other's place ------------------------------------------------------------------------------------------------------------------------------------------

def take() -> dict:
    """Console mode is on the screen: the desktop behind it ends. {alone}, or {busy} when it still copies something, and then somebody asks again."""
    if state(DESKTOP) not in ("inactive", "failed") and busy():
        return {"alone": False, "busy": True}
    fd = turn(20)
    try:
        if state(UNIT) not in ("active", "activating"):
            return {"alone": False}                 # it has just ended, or somebody has started it by hand, in a window: nobody would bring the desktop back
        if state(DESKTOP) not in ("inactive", "failed"):
            code, said = systemctl("stop", DESKTOP, seconds=50, keeps=(fd,))        # the lock lasts until that is done, even if this process ends meanwhile
            if code:
                return {"error": said}
        for file in (first(), again(), failed()):           # `after` writes them only when it has the lock
            file.unlink(missing_ok=True)
    finally:
        os.close(fd)
    if run(["busctl", "--user", "--auto-start=no", "--timeout=2", "call", "org.kde.KSplash", "/KSplash", "org.kde.KSplash", "setStage", "s", "desktop"])[0]:      # at the sign-in: the picture before it can go
        systemctl("stop", SPLASH)               # it isn't there, or not yet: it would come later and lie over console mode for half a minute
    return {"alone": True}


def owner(name: str) -> str:
    return run(["busctl", "--user", "--timeout=2", "call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetNameOwner", "s", name])[1]


def comes(clock, wait) -> bool:
    """Whether the desktop is there to stay: its bar takes the notices as one of its last parts. One that crashes before that is tried again by systemd, which gives up after the third time."""
    until = clock() + LOADS
    while clock() < until:
        if state(DESKTOP) in ("failed", "inactive"):
            return False
        if owner("org.kde.plasmashell") == owner(NOTICES) != "":
            break
        wait(0.2)
    return state(DESKTOP) == "active"


def stands(value: dict) -> dict:
    """Console mode says what the person sees, each time that changes, so that it is the same after a crash."""
    if value.get("in") == "game":
        place().write_text("game")
    else:
        place().unlink(missing_ok=True)
    return {}


def leave() -> dict:
    """Somebody has chosen the desktop. A crash on the way there doesn't open console mode again."""
    try:
        place().write_text("desktop")
    except OSError as e:
        print(e, file=sys.stderr, flush=True)
    said = give()
    if not said["desktop"]:
        place().unlink(missing_ok=True)
    return said


def give(clock=time.monotonic, wait=time.sleep) -> dict:
    """The desktop comes back, behind whatever is on the screen. {desktop: whether it is there}"""
    for file in (first(), again()):
        file.unlink(missing_ok=True)
    if state(DESKTOP) != "active":
        systemctl("reset-failed", DESKTOP)          # systemd counts the starts of a minute, and refuses the fourth
        systemctl("start", DESKTOP, seconds=COMES)
    if comes(clock, wait):
        return {"desktop": True}
    systemctl("stop", DESKTOP, seconds=50)          # not one that comes up later, over console mode
    systemctl("reset-failed", DESKTOP)
    print("the desktop doesn't come up: journalctl --user -u plasma-plasmashell", file=sys.stderr, flush=True)
    return {"desktop": False}


def lasts() -> bool:
    """Whether the session goes on, or is just beginning, and nobody has stopped console mode."""
    code, jobs = systemctl("list-jobs", "--no-legend", "--plain", SESSION, UNIT)
    kinds = {line.split()[1]: line.split()[2] for line in jobs.splitlines() if len(line.split()) > 2}
    return not code and not {"stop", "restart"} & set(kinds.values()) and (state(SESSION) == "active" or kinds.get(SESSION) == "start")


def returns(env, now: float) -> bool:
    """After a crash: console mode opens again, once in ten minutes, and the desktop doesn't start meanwhile. False: the desktop's turn, also when anything here fails.
    A unit of its own starts it: this one hasn't ended yet, and when it was still starting, a start of it would be taken for the one that has just failed."""
    file = first(env).with_name("tgos-console-crashed")
    try:
        was = place(env).read_text() if place(env).exists() else ""
        last = float(file.read_text()) if file.exists() else now - ONCE
        file.write_text(str(now))                       # by a clock that nobody can set. The file goes when the PC restarts
        if not now - last >= ONCE or was == "desktop" or env.get("EXIT_STATUS") == str(REFUSES) or not lasts():
            return False
        again(env).write_text(was or "home")
        code, said = systemctl("start", "--no-block", AGAIN)
    except (OSError, ValueError) as e:
        code, said = 1, str(e)
    if code:
        again(env).unlink(missing_ok=True)
        print(f"console mode doesn't open again: {said}", file=sys.stderr, flush=True)
    return not code


def give_back() -> None:
    """The center button of every controller is everybody's again (own.py). The program that has taken it does that too, unless it has crashed."""
    try:
        from .own import back
        if done := back():
            print(f"the center button of {done} controllers was given back", file=sys.stderr, flush=True)
    except Exception as e:  # noqa: BLE001 - whatever is wrong with a controller, the desktop comes
        print(f"the controllers: {type(e).__name__}: {e}", file=sys.stderr, flush=True)


def after(env=os.environ, clock=time.monotonic, wait=time.sleep) -> int:
    """tgos-console-mode.service has ended, in whatever way (ExecStopPost). $SERVICE_RESULT and $EXIT_STATUS say how."""
    give_back()
    own = env.get("SERVICE_RESULT", "success") != "success"
    if own:
        failed(env).parent.mkdir(parents=True, exist_ok=True)
        failed(env).touch()             # also when it opens again: if the PC is turned off before that has its picture, the next sign-in leads to the desktop
    until = clock() + (20 if env.get("EXIT_STATUS") == str(SESSION_ENDS) else 0)
    while state(SESSION) == "active" and clock() < until:       # KWin has closed all windows. The session itself ends a moment later, or somebody has called it off
        wait(0.5)
    if own:
        fd = turn(2, clock, wait, env)          # the desktop may still be ending, which can take long. The next console mode waits for that behind its own picture
        try:
            if returns(env, clock()):
                return 0
        finally:
            os.close(fd)
    fd = turn(30, clock, wait, env)
    try:
        if state(SESSION) != "active":
            # it ends, or it isn't complete yet: right after signing in. Somebody who went to the desktop that early gets it from OnFailure= of the unit, which starts nothing while a session ends
            return int(env.get("EXIT_STATUS") == "0")
        there = give()["desktop"]
    finally:
        os.close(fd)
    if there and own:
        # in a unit of its own: it stays until the notice is gone, and until then nobody could open console mode again
        run(["systemd-run", "--user", "--quiet", "--collect", "/usr/libexec/tgos/tgos-show-notice", "--icon=org.tgos.Console", "Console mode closed by itself", "What was open is still open."])
    if there:
        return 0
    # neither of the two: KDE's own screen for signing out, restarting and turning off needs none of them
    run(["busctl", "--user", "call", "org.kde.LogoutPrompt", "/LogoutPrompt", "org.kde.LogoutPrompt", "promptAll"], 30)
    return 1


def main(argv: list[str] | None = None) -> int:
    what = (sys.argv[1:] if argv is None else argv)[:1]
    if what == ["after"]:
        return after()
    print("usage: tgos-console-shell after", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
