"""tgos-devices-while-locked.service with a real systemd, the real program and a made-up /sys, in namespaces of their own: what happens when the program fails again and again while the PC is locked (D-371).
usage: with_systemd.py REPO REVISION [shutdown | slow | pause]    REVISION: a commit, or "" for the files as they are. "shutdown": only a shutdown of the locked PC. "slow": only a new start at the locked PC whose first look
takes longer than systemd waits for a start (5 seconds here, 90 as a rule). "pause": only a stop by an administrator while systemd waits before the next start.
LAB_BASE=FOLDER in the environment: with systemd, Python and all other programs of a base unpacked by tools/unpack-base.py, instead of this PC's (E-608).
It needs root, unshare, nsenter and a cgroup2 mount. Nothing outside the namespaces is changed."""
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

repo, revision, only = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
usr = os.path.join(os.environ.get("LAB_BASE", "/"), "usr")
PATH = "PATH=/run/lab/stands:/usr/bin:/usr/sbin"                                    # the stand-ins first
FILES = {"program": "usr/libexec/tgos/tgos-devices-while-locked", "screen": "usr/libexec/tgos/tgos-screen-open", "unit": "usr/lib/systemd/system/tgos-devices-while-locked.service", "release": "usr/lib/systemd/system/tgos-devices-release.service"}


def of(name: str) -> str:
    path = "image/files/" + FILES[name]
    done = subprocess.run(["git", "-C", repo, "show", f"{revision}:{path}"], capture_output=True, text=True) if revision else None
    return done.stdout if done else (repo / path).read_text() if (repo / path).exists() else ""


BOOT = r"""set -eu
mount --make-rprivate /
mkdir -p "$1/new"; mount -t tmpfs new "$1/new"; mkdir "$1/new/up" "$1/new/wk"
mount -t overlay o -o "lowerdir=$2,upperdir=$1/new/up,workdir=$1/new/wk" /usr
mkdir -p /usr/libexec/tgos; cp "$1"/program /usr/libexec/tgos/tgos-devices-while-locked; cp "$1"/screen /usr/libexec/tgos/tgos-screen-open; chmod 755 /usr/libexec/tgos/tgos-devices-while-locked /usr/libexec/tgos/tgos-screen-open
umount -l /sys/fs/cgroup 2>/dev/null || true; mount -t cgroup2 cgroup2 /sys/fs/cgroup
for d in bus module block; do mkdir -p "$1/sys/$d"; mount --bind "$1/sys/$d" /sys/$d; done
mkdir -p "$1/keep"; mount --bind "$1" "$1/keep"
mount -t tmpfs run /run; mkdir -p /run/systemd/system /run/lock /run/units /run/lab /run/none; mount --bind "$1/keep" /run/lab; cp -a /run/lab/units/. /run/units/
export container=lab SYSTEMD_UNIT_PATH=/run/units SYSTEMD_GENERATOR_PATH=/run/none SYSTEMD_ENVIRONMENT_GENERATOR_PATH=/run/none PATH=/run/lab/stands:/usr/bin:/usr/sbin
exec /usr/lib/systemd/systemd --system --unit=default.target --log-target=console --show-status=no
"""
base = Path(tempfile.mkdtemp(prefix="devices-"))
for name, text in {"program": of("program"), "screen": of("screen")}.items():
    (base / name).write_text(text)
lines = (base / "program").read_text().replace('    def look(self) -> None:\n        """Something came or went while the PC is locked."""\n', '    def look(self) -> None:\n        """Something came or went while the PC is locked."""\n        Path("/run/lab/breaks").exists() and 1 / 0\n        Path("/run/lab/slow").exists() and time.sleep(20)\n')
assert "/run/lab/breaks" in lines
(base / "program").write_text(lines)
(base / "stands").mkdir()
(base / "stands/loginctl").write_text("#!/bin/bash\n[[ $1 == show-seat ]] && { echo 2; exit; }\nprintf 'Class=user\\nState=active\\nLockedHint=%s\\nUser=1000\\n' \"$([[ -e /run/lab/locked ]] && echo yes || echo no)\"\n")
(base / "stands/gdbus").write_text("#!/bin/bash\nwhile :; do echo news; sleep 0.5; done\n")
for one in (base / "stands").iterdir():
    one.chmod(0o755)
(base / "units").mkdir()
for name in ("sysinit.target", "basic.target", "shutdown.target", "local-fs.target", "sockets.target", "timers.target", "paths.target", "slices.target", "poweroff.target", "systemd-poweroff.service", "umount.target", "final.target"):
    (base / "units" / name).write_text(Path(usr, "lib/systemd/system", name).read_text())
(base / "units/default.target").write_text("[Unit]\nRequires=basic.target\nAfter=basic.target\nWants=tgos-devices-while-locked.service\n")
(base / "units/tgos-devices-while-locked.service").write_text(of("unit") + f"\n[Service]\nEnvironment={PATH}\n" + "\nTimeoutStartSec=5\n" * (only == ["slow"]))
if of("release"):
    (base / "units/tgos-devices-release.service").write_text(of("release"))


def put(path: str, text: str) -> None:
    (base / "sys" / path).parent.mkdir(parents=True, exist_ok=True)
    (base / "sys" / path).write_text(text + "\n")


def plug(name: str, kind: str) -> None:
    put(f"bus/usb/devices/{name}/idVendor", "1234")
    os.symlink("../../drivers/usb", base / f"sys/bus/usb/devices/{name}/driver")
    part = base / f"sys/bus/usb/devices/{name}:1.0"
    put(f"bus/usb/devices/{name}:1.0/bInterfaceClass", kind)
    (part / "authorized").write_text(get("bus/usb/devices/usb1/interface_authorized_default") + "\n")
    if kind == "03":                                                            # no kernel is here to bind it
        os.symlink("../../drivers/usbhid", part / "driver")


def get(path: str) -> str:
    return (base / "sys" / path).read_text().strip()


for bus in ("usb", "hid", "pci", "thunderbolt"):
    for d in ("devices", "drivers"):
        (base / "sys/bus" / bus / d).mkdir(parents=True)
    put(f"bus/{bus}/drivers_autoprobe", "1")
    put(f"bus/{bus}/drivers_probe", "")
put("bus/usb/devices/usb1/interface_authorized_default", "1")
put("module/hid/parameters/ignore_special_drivers", "0")
put("block/none", "")
switches = lambda: get("bus/usb/devices/usb1/interface_authorized_default") + get("bus/pci/drivers_autoprobe") + get("bus/thunderbolt/drivers_autoprobe")
mounts = [line.split() for line in Path("/proc/mounts").read_text().splitlines()]
cg = Path(next(m[1] for m in mounts if m[2] == "cgroup2" and "rw" in m[3].split(","))) / f"devices-{os.getpid()}"
cg.mkdir()
console = (base / "console").open("w")
pc = subprocess.Popen(["unshare", "-m", "-p", "-u", "-i", "-C", "-n", "-f", "--mount-proc", "--kill-child", "bash", "-c", BOOT, "boot", base, usr], stdout=console, stderr=console, stdin=subprocess.DEVNULL, start_new_session=True,
                      preexec_fn=lambda: (cg / "cgroup.procs").write_text(str(os.getpid())))


def run(*argv) -> str:
    kids = Path(f"/proc/{pc.pid}/task/{pc.pid}/children").read_text().split()
    return subprocess.run(["nsenter", "-t", kids[0], "-m", "-p", "-u", "-i", "-n", "-C", "--", "/usr/bin/env", PATH, *argv], capture_output=True, text=True, timeout=60).stdout.strip() if kids else ""


unit = "tgos-devices-while-locked.service"
state = lambda: dict(line.split("=", 1) for line in run("systemctl", "show", unit, "-p", "ActiveState,SubState,NRestarts").splitlines())


def until(what, seconds: float, step: float = 0.05) -> float:
    begin = time.monotonic()
    while not what():
        if time.monotonic() - begin > seconds:
            return -1
        time.sleep(step)
    return round(time.monotonic() - begin, 1)


def says(text: str) -> None:
    print(text, "| switches (USB, PCI, Thunderbolt):", switches(), "|", state(), flush=True)


def screen(locked: bool) -> None:
    (base / "locked").touch() if locked else (base / "locked").unlink()
    assert until(lambda: switches() == ("000" if locked else "111"), 40) >= 0


def goes_down() -> None:
    run("systemctl", "poweroff", "--no-block")
    down = until(lambda: pc.poll() is not None, 60)
    print("the PC is shut down while it is locked | switches (USB, PCI, Thunderbolt):", switches(), "| down after", down, "s", flush=True)


def fails_again_and_again() -> None:
    (base / "breaks").touch()
    run("systemctl", "kill", "-s", "SEGV", "--kill-whom=main", unit)
    seen, starts, begin = set(), [], time.monotonic()
    while time.monotonic() < begin + 80:
        seen.add(switches())
        if (n := state().get("NRestarts")) and (not starts or starts[-1][0] != n):
            starts.append((n, round(time.monotonic() - begin, 1)))
        time.sleep(0.05)
    says(f"80 seconds in which every start fails: new starts at the seconds {[at for _, at in starts]}; the switches were {sorted(seen)}")


def starts_slowly() -> None:
    (base / "slow").touch()
    run("systemctl", "kill", "-s", "SEGV", "--kill-whom=main", unit)
    seen, begin = set(), time.monotonic()
    while time.monotonic() < begin + 15:
        seen.add(switches())
        time.sleep(0.05)
    says(f"a new start whose first look takes longer than systemd waits for a start: the switches were {sorted(seen)}")


def stops_in_the_pause() -> None:
    (base / "breaks").touch()
    plug("1-2", "08")
    disk = lambda: get("bus/usb/devices/1-2:1.0/authorized")
    run("systemctl", "kill", "-s", "SEGV", "--kill-whom=main", unit)
    until(lambda: (s := state()).get("SubState") == "auto-restart" and int(s["NRestarts"]) > 6, 60)
    run("systemctl", "stop", unit)
    says(f"an administrator stops it in the pause between two starts; disk: {disk()}")
    (base / "locked").unlink()
    time.sleep(40)
    says(f"40 seconds after the unlocking; disk: {disk()}")
    run("/usr/libexec/tgos/tgos-devices-while-locked", "release")
    says(f"`release` by hand, with the screen open; disk: {disk()}")


def works_again() -> None:
    (base / "breaks").unlink()
    plug("1-1", "03"), plug("1-2", "08")
    took = until(lambda: get("bus/usb/devices/1-1:1.0/authorized") == "1", 40)
    says(f"the reason is gone: it works again after {took} s; keyboard let in: {get('bus/usb/devices/1-1:1.0/authorized')}, disk: {get('bus/usb/devices/1-2:1.0/authorized')}")
    (base / "breaks").touch()
    run("systemctl", "kill", "-s", "SEGV", "--kill-whom=main", unit)
    time.sleep(2)
    says("every start fails again")
    begin = time.monotonic()
    screen(locked=False)
    says(f"the screen is unlocked: everything is let in after {time.monotonic() - begin:.1f} s; disk: {get('bus/usb/devices/1-2:1.0/authorized')}")
    (base / "breaks").unlink()
    until(lambda: state().get("ActiveState") == "active", 40)
    screen(locked=True)
    says("it works, and the screen is locked again")
    begin = time.monotonic()
    run("systemctl", "stop", unit)
    says(f"an administrator stops it, which takes {time.monotonic() - begin:.1f} s")
    run("systemctl", "start", unit)
    (base / "locked").unlink()
    time.sleep(2)
    screen(locked=True)
    says("it is started again, and the screen is opened and locked")


try:
    until(lambda: state().get("ActiveState") == "active", 30, 0.3)
    time.sleep(2)                                                               # it has seen the open screen, so the first minute after the start is over
    says("the screen is open") if not only else None
    print(run("systemctl", "--version").splitlines()[0], flush=True)
    screen(locked=True)
    says("the screen is locked") if not only else None
    if not only:
        fails_again_and_again()
    if only in (["slow"], ["pause"]):
        starts_slowly() if only == ["slow"] else stops_in_the_pause()
    elif switches() == "000":
        works_again() if not only else None
        goes_down()
finally:
    if pc.poll() is None:
        for one in Path(f"/proc/{pc.pid}/task/{pc.pid}/children").read_text().split():
            os.kill(int(one), signal.SIGKILL)
        pc.kill()
    pc.wait()
    console.close()
    time.sleep(0.5)
    shutil.rmtree(base)
    for d, _, _ in os.walk(cg, topdown=False):
        os.rmdir(d)
