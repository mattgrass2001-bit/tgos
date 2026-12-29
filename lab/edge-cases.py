#!/usr/bin/env python3
"""The edge cases for 0.9 that need a VM (docs/release-criteria-0.9.md). [UNTESTED]: written without a lab, not run yet.

  lab/edge-cases.py list
  lab/edge-cases.py run --from SNAPSHOT [--image IMAGE [--before IMAGE] | --installed] [--rounds N] [--hours H] [--seed N] CASE... | p0 | all

IMAGE (default localhost/tgos:dev, from lab/image-build.sh) must have D-176. Images are made from it, LAB ONLY, and served signed with the
lab's key at registry.tgos.lab:5000/tgos:edge-cases: "older" (IMAGE itself), "good" and "kernel" (newer numbers, "kernel" with other boot
files), "hang" (each start stops in the emergency shell), "no-driver" (its kernel does not use the TPM, and its initramfs is another one), "big" (1 GB more) and "clash" (it has a file of the package cowsay). The VM tgos-dev is reverted to SNAPSHOT (for example
m6-protected-0.1.8), follows that address with its daily timer off, and gets the snapshot `edge-base`, from which each case begins and
which is deleted at the end. One VM runs at a time, with the memory that vm-start.sh gives it; nothing but tgos-dev and new files under
its folder is changed. `cut` ends QEMU at once, as a power loss does: what the guest had not written to its disk is lost.

--before IMAGE: SNAPSHOT runs this one, an older version or the other edition, and stays with it: the PC of the cases that are marked so in `list`,
and of them alone. It is served as "before", and once more with a newer number as "before-next".

--installed: SNAPSHOT runs the version under test already, as a disk of lab/cloud/install-disk.sh does. No image is made or served, and a case that
loads an update fails at that point.

LAB_SLOWER=10 in the environment makes every wait, time limit and moment ten times as long, for a VM without KVM.

Output: evidence/edge-cases-1.0/vm/CASE.txt, each ending in RESULT: PASS or FAIL. A case that fails does not stop the others.
"""
from __future__ import annotations

import argparse
import base64
import calendar
import collections
import contextlib
import functools
import gzip
import hashlib
import http.server
import importlib.util
import io
import json
import os
import random
import re
import shlex
import shutil
import socket
import statistics
import struct
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
import zlib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LAB = Path(os.environ.get("LAB_ROOT", "/srv/tgos-lab"))
OUT = REPO / "evidence/edge-cases-1.0/vm"
REGISTRY = "registry.tgos.lab:5000"
ADDRESS = f"{REGISTRY}/tgos:edge-cases"
PROGRAM = "/usr/libexec/tgos/tgos-failed-updates"
SLOWER = float(os.environ.get("LAB_SLOWER", "1"))
EMERGENCY, LOGIN = "You are in emergency mode", "login: "
ENDS = LOGIN.strip(), EMERGENCY, "Kernel panic", "Freezing execution"      # `console` keeps no blanks at the end of a line
BOOT_ID = "cat /proc/sys/kernel/random/boot_id"
# systemd's own example of the rule that lets root ignore a program's lock. UPower gave that right to all of root until 1.91.5; since 1.91.6 (the base of
# 0.1.10) only to itself, and polkit then asks for a password that nobody can type here.
ROOT_MAY = ("sudo ln -s /usr/share/polkit-1/rules.d/10-systemd-logind-root-ignore-inhibitors.rules.example /etc/polkit-1/rules.d/10-tgos-lab-root-may.rules; "
            "for i in $(seq 20); do sudo sh -c 'pkcheck -a org.freedesktop.login1.suspend-ignore-inhibit -p $$' >/dev/null 2>&1 && break; sleep 1; done; ")
# The kernel writes everything to the console, answers Alt+SysRq, and names a task that waits for more than 20 seconds.
TELL_THE_CONSOLE = "sudo sysctl -w kernel.sysrq=1 kernel.hung_task_timeout_secs=20 kernel.hung_task_warnings=-1; sudo dmesg -n 8"
# QEMU's stand-in for the chipset's watchdog runs from the start of the VM on (Linux finds it running and pings it), and resets a PC whose kernel has crashed or hangs
# for a minute. With this the VM stops there instead, and what the kernel said last is not lost (KI-284).
KEEP_A_CRASH = "-action watchdog=pause -trace tco_timer_expired -trace watchdog_perform_action"
LAST_LINES = "sudo journalctl -b -1 -o short-monotonic --no-hostname --no-pager | grep -v 'audit\\[' | tail -150 | cut -c1-300"
MET_IN_A_VM = 3                                            # `tgos status`: met_on_virtual_tpm
WRITABLE = "ro=$(findmnt -no OPTIONS {0} | grep -cE '^ro(,|$)'); [ \"$ro\" != 1 ] || sudo mount -o remount,rw {0}"
# Services that systemd started again more than twice, or that wait for another try. systemd prints the properties in its own order.
# uupd waits a minute for another try after each failure, as upstream means it (at most three): only more than two tries count for it.
AGAIN = ("systemctl show '*.service' -p Id -p NRestarts -p SubState | awk -v RS= -F'\\n' '{id = n = s = \"\"; for (i = 1; i <= NF; i++) {"
         "if ($i ~ /^Id=/) id = substr($i, 4); if ($i ~ /^NRestarts=/) n = substr($i, 11) + 0; if ($i ~ /^SubState=/) s = substr($i, 10)} "
         "if (n > 2 || (s ~ /^auto-restart/ && id != \"uupd.service\")) printf \"%s (%s times) \", id, n}'")
DO_NOT_ASK = "UnsetEnvironment=UUPD_BOOTC_BINARY UUPD_RPMOSTREE_BINARY"      # uupd starts bootc and rpm-ostree itself, without TGOS's question before an upgrade (D-305)
AS_BEFORE = "[ \"$ro\" != 1 ] || sudo mount -o remount,bind,ro {0}"
CASES: dict[str, tuple] = {}                               # name: (function, numbers in the list, P0?, about how long, needs --before?)

# Cases of the list that need a VM and are neither here nor in lab/install-cases.py or lab/key-cases.py, and why. The page says the same (tests/test_edge_cases_lab.py compares the two).
BY_HAND = {
    "1.2": "hours of waiting; evidence/edge-cases-1.0/tools/password_prompt.py HOURS does it",
    "1.6": "the way back needs MokManager's screen: lab/cloud/key-screen.py",
    "1.8": "MokManager's screen again and again: lab/cloud/key-screen.py",
    "5.1": "as 1.2", "5.5": "needs a desktop",
    "5.9": "needs a desktop",
    "9.9": "lab/github-scripts-test.sh", "9.10": "as 9.9",
    "11.9": "back to Bazzite: lab/image-leave-test.sh",
}


@contextlib.contextmanager
def a_web_server(handler):
    """A web server on this machine for as long as the block lasts. Closing its socket is not enough: its thread would then ask the closed socket for new visitors
    without a pause until the program ends, and a few dozen of them made the unit tests take half an hour."""
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield server
        finally:
            server.shutdown()


class Failed(Exception):
    """The case cannot go on."""


def case(numbers: str, minutes: int, p0: bool = False, before: bool = False):
    def add(f):
        CASES[f.__name__.replace("_", "-")] = (f, numbers.split(), p0, minutes, before)
        return f
    return add


def run(*cmd, timeout: float = 1800, **kw) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout, **kw)


def wait(seconds: float) -> None:
    time.sleep(seconds * SLOWER)


class Report:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.file, self.good, self.bad = path.open("w"), 0, 0

    def say(self, text: str) -> None:
        for out in (self.file, sys.stdout):
            print(text, file=out, flush=True)

    def check(self, ok: bool, what: str) -> bool:
        self.good, self.bad = self.good + ok, self.bad + (not ok)
        self.say(("+++ ok: " if ok else "+++ FAILED: ") + what)
        return ok


class Vm:
    """tgos-dev, through the lab's own scripts."""
    name, said = "tgos-dev", ""                            # SAID: what the last restart at a chosen moment said of it

    def __init__(self, report: Report):
        self.r, self.dir, self.console_from = report, LAB / "vms" / self.name, 0

    # --- the machine
    def lab(self, script: str, *args, timeout: float = 1800, **env) -> str:
        p = run(REPO / "lab" / script, *args, timeout=timeout * SLOWER, env={**os.environ, **env})
        if p.returncode:
            raise Failed(f"{script} {' '.join(map(str, args))}: {p.stdout[-600:]}")
        return p.stdout

    def start(self, extra: str = "", wait: bool = True, sb: str = "on", tpm: str = "on", **env) -> None:
        # A start the old BIOS way tests nothing that needs the IOMMU. LAB_IOMMU=off: without it everywhere, for software emulation (LAB_ACCEL=tcg), where QEMU 8.2.2 with it sometimes ends with a segmentation fault.
        iommu = "off" if env.get("LAB_FIRMWARE") == "bios" else os.environ.get("LAB_IOMMU", "on")
        self.lab("vm-start.sh", self.name, "--sb", sb, "--tpm", tpm, "--iommu", iommu, *(["--extra", extra] if extra else []), **env)
        if wait:
            self.up()

    def cut(self) -> None:
        self.lab("vm-stop.sh", self.name, "--force")

    def off(self) -> None:
        self.lab("vm-stop.sh", self.name)

    def revert(self, snapshot: str) -> None:
        self.cut()
        self.lab("vm-snapshot.sh", self.name, "revert", snapshot)

    def running(self) -> bool:
        try:
            os.kill(int((self.dir / "run/qemu.pid").read_text()), 0)
        except (OSError, ValueError):
            return False
        return True

    def qmp(self, command: str, **arguments) -> dict:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(str(self.dir / "run/qmp.sock"))
            f = s.makefile("rw")
            f.readline()
            for c in ({"execute": "qmp_capabilities"}, {"execute": command, "arguments": arguments}):
                f.write(json.dumps(c) + "\n")
                f.flush()
                answer = json.loads(f.readline())
                while "event" in answer:
                    answer = json.loads(f.readline())
        if "error" in answer:
            raise Failed(f"{command}: {answer['error']}")
        return answer

    def picture(self, name: str) -> None:
        folder = OUT / "pictures"
        folder.mkdir(parents=True, exist_ok=True)
        p = run(REPO / "lab/vm-display.py", self.name, "shot", folder / f"{name}.png", env={**os.environ, "LAB_ROOT": str(LAB)})
        self.r.say(f"picture: {name}.png" if p.returncode == 0 else f"no picture: {p.stdout[-300:]}")

    def screen(self) -> tuple[int, int, bytes]:
        """What the screen shows: how wide and how high it is, and three bytes for each point."""
        shot = self.dir / "logs/screen.ppm"
        self.qmp("screendump", filename=str(shot))
        data = shot.read_bytes()
        shot.unlink()
        head = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", data)
        if not head:
            raise Failed("no picture of the screen")
        return int(head[1]), int(head[2]), data[head.end():]

    def message(self, before: tuple[int, int, bytes]) -> int:
        """How many points high the ordinary messages are that came on the screen since the picture BEFORE. It counts the lines of the right half in which an eighth
        of the screen's width has changed; Plasma shows messages there, above its bar, which has a clock and doesn't count."""
        wide, high, data = self.screen()
        if (wide, high) != before[:2]:
            raise Failed(f"the screen had {before[0]}x{before[1]} points and has {wide}x{high} now")
        lines = 0
        for y in range(high * 9 // 10):
            old, new = (x[3 * (wide * y + wide // 2):3 * wide * (y + 1)] for x in (before[2], data))
            lines += old != new and sum(old[n:n + 3] != new[n:n + 3] for n in range(0, len(new), 3)) >= wide // 8
        return lines

    def click(self, x: int, y: int) -> None:
        """With the mouse, at a point of the picture. The VM needs a pointer for it: start(MOUSE)."""
        run(REPO / "lab/vm-display.py", self.name, "click", f"{x},{y}", env={**os.environ, "LAB_ROOT": str(LAB)})

    # --- its system
    def ssh(self, command: str, timeout: float = 900) -> tuple[int, str]:
        # `timeout N` and `for i in $(seq N); do [`: the limits inside the VM
        command = re.sub(r"(?<=\btimeout )\d+|(?<=\$\(seq )\d+(?=\); do \[)", lambda m: str(int(int(m[0]) * SLOWER)), command)
        try:
            p = run(REPO / "lab/vm-ssh.sh", self.name, command, timeout=timeout * SLOWER)
        except subprocess.TimeoutExpired:
            return 124, ""
        return p.returncode, p.stdout.strip()

    def out(self, command: str, timeout: float = 900) -> str:
        return self.ssh(command, timeout)[1]

    def answer(self, command: str, timeout: float = 900) -> str:
        """As `out`, for a question to which no words are a good answer: a lost connection and a time limit are none (KI-411)."""
        code, said = self.ssh(command, timeout)
        if code in (124, 255):
            raise Failed(f"no answer (exit {code}): {command[:200]}")
        return said

    def yes(self, command: str, timeout: float = 900) -> bool:
        """What the command's exit code says. A lost connection says nothing, so it is no "no" (KI-411)."""
        code = self.ssh(command, timeout)[0]
        if code in (124, 255):
            raise Failed(f"no answer (exit {code}): {command[:200]}")
        return code == 0

    def up(self, limit: float = 600) -> str:
        """Until this start has ended: ssh answers, systemd is done, and greenboot's check and what follows it have run."""
        end = time.time() + limit * SLOWER
        while self.ssh("true", 15)[0]:
            if time.time() > end or not self.running():
                raise Failed(f"no ssh within {limit * SLOWER:.0f} s, QEMU {'runs' if self.running() else 'has ended'}")
            time.sleep(3)
        return self.out("timeout 300 systemctl is-system-running --wait; for u in greenboot-healthcheck tgos-count-after-check; do "
                        "for i in $(seq 60); do [ \"$(systemctl show -P ActiveState $u)\" = activating ] || break; sleep 2; done; done")

    def restart(self) -> None:
        old = self.out(BOOT_ID)
        self.console_from = self.console_length()
        self.ssh("sudo systemctl reboot", 60)
        self.another_start(old)

    def restart_and_look(self, old: str, how: str = "sudo systemctl reboot") -> tuple[float, str]:
        """A restart from the start OLD by HOW, which may wait for its moment first: the seconds until the kernel ended it, and "" or what went wrong. While it takes longer than 25 s, Alt+SysRq+W is pressed now and then: the
        kernel names the tasks that wait. Where the watchdog stopped the VM (KEEP_A_CRASH) the processors' registers are kept, and the VM is reset as the watchdog would have done."""
        self.console_from, since, shown, wrong = self.console_length(), time.time(), 0, "the kernel did not end it"
        if how == "sudo systemctl reboot":
            self.ssh(how, 60)
        else:
            self.said = self.ssh(how, 300)[1]              # what it says of the moment is the caller's to judge
            self.r.say(self.said)
            since = time.time()
        while time.time() - since < 700 * SLOWER:
            said = self.console(100000)
            if "reboot: Restarting" in said:
                wrong = ""
                break
            if "BdsDxe:" in said or "Booting `" in said:
                wrong = "the PC was reset in the middle of it"
                break
            if self.qmp("query-status")["return"]["status"] == "watchdog":
                wrong = "the kernel did not answer anymore, and the watchdog ran out"
                self.r.say("--- the processors when the watchdog ran out:\n" + self.qmp("human-monitor-command", **{"command-line": "info registers -a"})["return"][:20000])
                self.qmp("system_reset")
                self.qmp("cont")
                break
            if time.time() - since > (25 + 20 * shown) * SLOWER and shown < 5:
                self.qmp("send-key", keys=[{"type": "qcode", "data": k} for k in ("alt", "sysrq", "w")])
                shown += 1
            time.sleep(1)
        took = time.time() - since
        self.another_start(old)
        return took, wrong

    def another_start(self, old: str, limit: float = 360) -> None:
        """Until a start other than OLD has ended. The console cannot tell: its login prompt comes again whenever an address of the PC changes."""
        if not old:
            raise Failed("the PC did not say which start it is in, so a new one cannot be told from it")
        for _ in range(int(limit / 3)):
            wait(3)
            rc, new = self.ssh(BOOT_ID, 15)
            if rc == 0 and new and new != old:
                break
        else:
            for _ in range(200):                           # it may come after a limit of systemd's, and then its journal says what it waited for
                if self.ssh("true", 15)[0] == 0:
                    self.failed_units("a start that took too long")
                    break
                wait(3)
            raise Failed(f"no new start within {limit * SLOWER:.0f} s")
        self.up()

    def starts(self, most: int, repeats: bool = False) -> list[str]:
        """The console since the last `restart` or `restart_and_watch`, one text for each start, MOST lines of each at most."""
        said = self.console(100000, repeats)
        return ["\n".join(x.splitlines()[-most:]) for x in said.split("BdsDxe: starting" if "BdsDxe: starting" in said else "Booting `")[1:]]

    def restart_and_watch(self, seconds: float) -> str:
        """A restart that may not come to its end, watched on the console: how long until a login prompt or the end of the watch, at which start (a PC that fails may restart by itself), and how
        long systemd waited for which device at most."""
        self.console_from = self.console_length()
        self.ssh("sudo systemctl reboot", 60)
        begun, since, came, waited, starts = None, time.time(), "", {}, []
        while time.time() - since < (seconds + 120) * SLOWER and not came:
            time.sleep(1)
            if not (starts := self.starts(100000, repeats=True)):
                continue
            begun = begun or time.time()
            for start in starts:
                came, now = what_a_start_says(start)
                waited |= {device: max(s, waited.get(device, 0)) for device, s in now.items()}
            if time.time() - begun > seconds * SLOWER:
                break
        return (f"{came or 'neither login nor emergency shell'} after {time.time() - (begun or since):.0f} s" + ("" if begun else ", and no new start")
                + (f", at start {len(starts)}" if len(starts) > 1 else "") + "; waited for: " + (", ".join(f"{d} {s} s" for d, s in waited.items()) or "no device"))

    def until_login(self, most: int = 9, limit: float = 600, choose_at: int | None = None, up: bool = True, down: int = 1) -> list[str]:
        """From now on: each start that stops in the emergency shell is reset, as a person presses the reset button. Ends at the first start
        that reaches the login, and with UP once that start is done. CHOOSE_AT: at the menu after so many stopped starts the second entry is chosen, or the one that is DOWN lines below the first."""
        log = (self.dir / "logs/serial.log").open(errors="replace")
        log.seek(0, 2)
        seen, text, chosen = [], "", False
        while len(seen) <= most:
            end, hit = time.time() + limit * SLOWER, None
            while hit is None and time.time() < end:
                text += log.read()
                if choose_at == len(seen) and not chosen and "GRUB" in text:
                    self.type("\x1b[B" * down + "\r")
                    chosen = True
                    seen.append(("second", "third")[down - 1] + " entry chosen")
                hit = next((w for w in (EMERGENCY, LOGIN) if w in text), None)
                time.sleep(0.3)
            if hit is None:
                raise Failed(f"neither the login nor the emergency shell within {limit * SLOWER:.0f} s, after: {seen}")
            if hit == LOGIN:
                if up:
                    self.up()
                return [*seen, "login"]
            seen.append("stopped")
            time.sleep(3)
            self.qmp("system_reset")
            time.sleep(0.5)
            text = ""
            log.seek(0, 2)
        raise Failed(f"more than {most} starts stopped")

    def start_ends_in(self, limit: float = 420) -> str:
        """Where the start that is under way ends: "system" (and it stays for 90 s), "restarted", or "firmware page"."""
        log = (self.dir / "logs/serial.log").open(errors="replace")
        log.seek(0, 2)
        text, end, since, boot = "", time.time() + limit * SLOWER, None, ""
        while time.time() < end:
            text = (text + log.read())[-20000:]
            if "Device Manager" in text and "Boot Manager" in text:
                return "firmware page"
            rc, now = self.ssh("cat /proc/sys/kernel/random/boot_id", 10)
            if rc == 0 and now:
                if boot and now != boot:
                    return "restarted"
                boot, since = now, since or time.time()
                if time.time() - since > 90 * SLOWER:
                    return "system"
            time.sleep(2)
        return "nothing seen"

    def type(self, keys: str) -> None:
        with socket.socket(socket.AF_UNIX) as s:
            s.connect(str(self.dir / "run/serial.sock"))
            for part in re.findall(r"\x1b\[.|.", keys, re.S):
                s.sendall(part.encode())
                time.sleep(0.3)

    def menu(self) -> list[dict]:
        """The entries in the order of the boot menu: number (0.1.N), digest, booted, staged."""
        try:
            deployments = json.loads(self.out("rpm-ostree status --json"))["deployments"]
        except (ValueError, KeyError) as exc:
            raise Failed(f"rpm-ostree status cannot be read: {exc}") from exc
        return [{"version": str(d.get("version")).split("-tgos.")[-1], "digest": d.get("container-image-reference-digest"),
                 "booted": bool(d.get("booted")), "staged": bool(d.get("staged"))} for d in deployments]

    def image(self) -> str:
        """Which image this PC runs, for the output: two builds can have the same version number, and so can the two editions."""
        return f"the PC runs {next((e['digest'] for e in self.menu() if e['booted']), None)}: " + self.out("grep -E '^(VARIANT_ID|BUILD_ID)=' /etc/os-release | xargs")

    def console_length(self) -> int:
        log = self.dir / "logs/serial.log"
        return log.stat().st_size if log.exists() else 0

    def console(self, most: int = 150, repeats: bool = False) -> str:
        """What came on the serial console since the last `restart`, without colors, and without the lines that systemd repeats while it waits (unless REPEATS)."""
        if not self.console_length():
            return ""
        with (self.dir / "logs/serial.log").open("rb") as f:
            f.seek(min(self.console_from, self.console_length()))
            text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()=>78][0-9A-Z]?", "\n", f.read().decode(errors="replace"))
        lines, last = [], ""
        for x in (x.strip() for x in re.split(r"[\r\n]+", text)):
            alike = re.sub(r"\d+|^[\[\] *]+", "", x)
            if len(x) > 3 and (repeats or alike != last):
                lines.append(x[:300])
                last = alike
        return "\n".join(lines[-most:])

    def verdict(self, want: int = MET_IN_A_VM) -> None:
        rc, text = self.ssh("sudo tgos status")
        self.r.check(rc == want, f"tgos status: exit {rc}" + ("" if rc == want else "\n" + text[-1500:]))

    def failed_units(self, what: str) -> None:
        """No check, for a VM lacks things that some units want: which ones failed, and what the journal says of them and of devices that did not come."""
        if failed := self.out("systemctl --failed --plain --no-legend | cut -d' ' -f1 | xargs"):
            self.r.say(f"{what}: failed units: {failed}\n" + self.out(
                f"for u in {failed}; do journalctl -b -o short-monotonic --no-hostname --no-pager -u $u | tail -12; done; "
                "journalctl -b -o short-monotonic --no-hostname --no-pager | grep -iE 'zram|udev|modprobe|timed out|Dependency failed' | head -40"))


def what_a_start_says(console: str) -> tuple[str, dict[str, int]]:
    """How the start of whose console this is ended ("" while it has not), and for each device the seconds that systemd says it has waited. A short wait is part of a start that is well."""
    waited: dict[str, int] = {}
    for device, minutes, seconds in re.findall(r"Job (\S+\.device)/start running \((?:(\d+)min ?)?(?:(\d+)s ?)?/ ", console):
        waited[device] = max(waited.get(device, 0), 60 * int(minutes or 0) + int(seconds or 0))
    return next((w.strip(":") for w in ENDS if w in console), ""), waited


class Edge(Vm):
    """What the cases have in common."""

    def __init__(self, report: Report, images: dict[str, str], rounds: int, hours: float, rng: random.Random):
        super().__init__(report)
        self.images, self.rounds, self.hours, self.rng = images, rounds, hours, rng

    def second(self, name: str) -> Edge:
        """Another PC of the same kind, with a firmware and a TPM of its own and a copy of this one's disk. This one is off."""
        pc = Edge(self.r, self.images, self.rounds, self.hours, self.rng)
        pc.name, pc.dir = name, LAB / "vms" / name
        self.lab("vm-create.sh", name, "--size", "44G")
        run("cp", "--reflink=auto", self.dir / "disk.qcow2", pc.dir / "disk.qcow2", check=True)
        return pc

    def serve(self, name: str, address: str = ADDRESS) -> str:
        """The address leads to image NAME from now on."""
        if name not in self.images:
            raise Failed(f"this case loads the update \"{name}\", which --installed does not make")
        run("skopeo", "copy", "--quiet", "--src-tls-verify=false", "--dest-tls-verify=false", "--preserve-digests",
            f"docker://{REGISTRY}/tgos:edge-{name}", f"docker://{address}", check=True)
        return self.images[name]

    def names(self) -> str:
        by = {d: n for n, d in self.images.items()}
        return " | ".join(("*" if e["booted"] else "") + ("+" if e["staged"] else "") + by.get(e["digest"], e["version"]) for e in self.menu())

    def runs(self, name: str, what: str) -> bool:
        """NAME runs, is the next start too, and its start passed greenboot's check."""
        m = self.names()
        ok = m.split(" | ")[0] == "*" + name
        env = self.out("sudo grub2-editenv - list | tr '\\n' ' '")
        rc = self.ssh("systemctl is-active -q greenboot-success.target")[0]
        code, again = self.ssh(AGAIN)                      # `systemctl --failed` does not list a service that systemd starts again and again (KI-228)
        self.r.check(code == 0 and not again, f"{what}: no service is started again and again" + (f", but {again or f'no answer came: exit {code}'}" if code or again else ""))
        self.failed_units(what)
        # No check, because some cases damage a file themselves: only the kernels 7.2 to 7.3.7 say it of files that are fine (KI-279).
        self.r.say(f"{what}: each start's kernel, its lines FILE CORRUPTED, its read errors: " + self.out(
            "for b in $(sudo journalctl --list-boots --no-pager | awk '$1 ~ /^-?[0-9]+$/ {print $1}' | tail -12); do sudo journalctl -k -b $b -o cat --no-pager >/tmp/lab-k; "
            "echo \"$(grep -om1 'Linux version [^ ]*' /tmp/lab-k | cut -d' ' -f3) $(grep -c 'FILE CORRUPTED' /tmp/lab-k) $(grep -cE 'I/O error|csum failed|read error' /tmp/lab-k);\"; done | xargs"))
        if not self.r.check(ok and rc == 0, f"{what} (boot menu: {m}; check passed: {rc == 0}; grubenv: {env})"):
            self.earlier_starts()
        return ok and rc == 0

    def earlier_starts(self) -> None:
        """What greenboot and TGOS said in this start and the two before it, and the console since the last restart: a start may end before it has a journal."""
        for b in (-2, -1, 0):
            self.r.say(f"--- start {b}:\n" + self.out(
                f"sudo journalctl -b {b} -o short-monotonic --no-hostname --no-pager -u 'greenboot*' -u 'tgos-*' -u ostree-finalize-staged.service | tail -45"))
        # Of a start that stopped before it had a journal, the console is all there is: first what went wrong in each, then how it ended.
        wrong = [x for x in self.console(100000).split("\n") if re.search(r"error:|[Pp]anic|FAILED|[Ff]ailed to|emergency|cannot|reboot: |Booting |unpinned", x)]
        self.r.say("--- what went wrong on the console since the last restart:\n" + "\n".join(wrong[:150]))
        self.r.say("--- the console since the last restart:\n" + self.console())

    def update(self, name: str, arrives: bool = True, ends_well: bool = False) -> None:
        """ENDS_WELL where the loaded version says nothing about whether the update ran: when nothing new may come, or when it is loaded already."""
        self.serve(name)
        self.r.say("uupd.service: " + (said := self.out("sudo systemctl reset-failed uupd.service; sudo timeout 1800 systemctl start uupd.service; echo exit $?", 2000)))
        if ends_well:
            self.r.check(said.strip() == "exit 0", f"the daily update ran to its end: {said.strip()}")
        loaded = any(e["staged"] and e["digest"] == self.images[name] for e in self.menu())
        self.r.check(loaded == arrives, f"the update \"{name}\" is {'loaded' if arrives else 'not loaded'} ({self.names()})")

    def fill(self, folder: str, leave: int) -> None:
        """All of FOLDER's file system but LEAVE bytes is taken. `/boot` is mounted read-only (E-207)."""
        # btrfs does not give all that df says in one piece (seen with an update loaded): what is refused is tried again in halves.
        self.out(f"{WRITABLE.format(folder)}; free=$(df --output=avail -B1 {folder} | tail -1); left=$((free - {leave})); step=$left; n=0; "
                 f"while [ $step -gt 1048576 ]; do f={folder}/tgos-lab-full$n; if sudo fallocate -l $step $f; then left=$((left - step)); "
                 "n=$((n + 1)); [ $step -le $left ] || step=$left; else sudo rm -f $f; step=$((step / 2)); fi; done; "
                 f"sync; {AS_BEFORE.format(folder)}")
        free = self.out(f"df --output=avail -B1 {folder} | tail -1")
        self.r.check(free.isdigit() and int(free) <= leave + (64 << 20), f"{folder} is full but for {free} bytes")

    def fill_to_the_last_block(self, before: str = "greenboot-healthcheck.service") -> None:
        """Not one block of /var is free, in this start and in the next ones. A restart gives a few MB back, so a unit takes them again before
        greenboot's check, or an earlier unit, for as long as `empty` has not run."""
        early = () if before.startswith("greenboot") else ("DefaultDependencies=no", "RequiresMountsFor=/var")
        unit = "\n".join(("[Unit]", "ConditionPathExists=/var/tgos-lab-full-last", f"Before={before}", *early, "[Service]", "Type=oneshot",
                          "ExecStart=/bin/bash /etc/tgos-lab-full.sh"))
        self.out("printf 'for n in 1 2 3; do dd if=/dev/urandom bs=4k status=none >>/var/tgos-lab-full-last; sync; done\\nif echo x >/var/tgos-lab-full-line; then echo room; else echo no room for one line; fi >/run/tgos-lab-full-said\\n' | sudo tee /etc/tgos-lab-full.sh; "
                 f"printf '{unit}\\n' | sudo tee /etc/systemd/system/tgos-lab-full.service; sudo systemctl daemon-reload; "
                 f"sudo systemctl add-wants {before} tgos-lab-full.service")
        self.fill("/var", 0)
        self.out("sudo touch /var/tgos-lab-full-last; sudo systemctl start tgos-lab-full.service")

    def empty(self, folder: str) -> None:
        self.out(f"{WRITABLE.format(folder)}; sudo rm -f {folder}/tgos-lab-full*; sync; {AS_BEFORE.format(folder)}")

    def sleep(self, seconds: int, whatever_objects: bool = False, meanwhile=lambda: None) -> bool:
        """To sleep as the menu's "Sleep" does it (logind and systemd; suspend-to-idle, for the VM's firmware has no other), and back by a key. Whether the
        kernel says that it slept. WHATEVER_OBJECTS: also against a program's lock, as an administrator can. MEANWHILE is done while it sleeps. The clock chip does not wake this VM (seen once), so somebody has to press a key whatever happens."""
        before = self.out("cat /sys/power/suspend_stats/success")
        # A unit of its own, and two seconds for the answer to get here: `systemctl suspend` may answer only after the sleep.
        self.out((ROOT_MAY if whatever_objects else "") + "sudo systemctl stop lab-sleep.service 2>/dev/null; sudo systemctl reset-failed lab-sleep.service 2>/dev/null; "
                 "sudo systemd-run --quiet --unit=lab-sleep --property=RemainAfterExit=yes bash -c 'sleep 2; exec systemctl suspend"
                 + (" --check-inhibitors=no'" if whatever_objects else "'"))
        end = time.time() + (seconds + 120) * SLOWER
        while self.ssh("true", 5)[0] == 0 and time.time() < end:                             # until it answers no more
            if self.ssh("systemctl is-failed -q lab-sleep.service", 10)[0] == 0:
                self.r.say("the sleep was refused: " + self.out(
                    "journalctl -b -o cat --no-pager -u lab-sleep.service | tail -4; systemd-inhibit --list --no-pager; echo; echo '--- logind, polkit and SELinux in the last minute:'; "
                    "sudo journalctl -b -S -1min -o short-monotonic --no-hostname --no-pager | grep -E 'logind|polkit|avc: |PM: |systemd-sleep' | tail -12 | cut -c1-300"))
                return False
            time.sleep(1)
        time.sleep(seconds)
        meanwhile()
        return self.wakes(before, end)

    def wakes(self, before: str, end: float) -> bool:
        """A key wakes the PC. Whether its kernel has slept once more than BEFORE."""
        after = ""
        while time.time() < end:
            self.qmp("send-key", keys=[{"type": "qcode", "data": "shift"}])
            after = self.ssh("cat /sys/power/suspend_stats/success", 10)[1]
            if before.isdigit() and after.isdigit() and int(after) > int(before):
                return True
            time.sleep(2)
        self.r.say(f"it did not sleep (successes before: {before}, after: {after}):\n" + self.out(
            "grep -H . /sys/power/suspend_stats/{success,fail,last_failed_*}; journalctl -b -o short-monotonic --no-hostname --no-pager | grep -iE 'PM: |suspend|freez|sleep' | tail -25"))
        return False

    def falls_asleep(self, minutes: float) -> float | None:
        """After how many minutes the PC goes to sleep by itself, within MINUTES; None: it stays awake. Nobody touches it until then, and a key wakes it."""
        count = "cat /sys/power/suspend_stats/success"
        before, start = self.answer(count), time.time()
        while (now := time.time()) < start + minutes * 60 * SLOWER:
            if self.ssh("true", 5)[0] != 0:
                time.sleep(10)
                if self.wakes(before, time.time() + 120 * SLOWER):
                    return round((now - start) / 60, 1)
            time.sleep(5)
        return None if self.answer(count) == before else minutes

    def tuned_first(self, what: str) -> None:
        """TuneD was up before greenboot's check began: both need ostree's lock, and greenboot's way back holds it for long (KI-281, D-234)."""
        times = self.out("systemctl show -P ActiveEnterTimestampMonotonic tuned.service; systemctl show -P InactiveExitTimestampMonotonic greenboot-healthcheck.service; "
                         "systemctl show -P ActiveEnterTimestampMonotonic greenboot-healthcheck.service; systemctl show -P ActiveEnterTimestampMonotonic systemd-user-sessions.service")
        tuned, begun, ended, login = (int(t) / 1e6 for t in times.split())
        self.r.check(0 < tuned <= begun, f"{what}: TuneD was up before greenboot's check began (TuneD {tuned:.1f}, the check {begun:.1f} to {ended:.1f}, logins allowed "
                                         f"{login:.1f}, in seconds after the kernel's start; 0: it did not come up)")

    def random_cuts(self, most: int = 3) -> str:
        """The restart into a loaded update, with up to MOST power losses at random moments."""
        cuts = [round(self.rng.uniform(0.5, 45), 1) for _ in range(self.rng.randint(1, most))]
        self.ssh("sudo systemctl reboot --no-block", 30)
        for t in cuts:
            wait(t)
            self.cut()
            self.start(wait=False)
        return f"power losses after {', '.join(f'{t * SLOWER:g}' for t in cuts)} s"


# --- 1: starts and recovery ---------------------------------------------------------------------------------------------------------

@case("1.1 1.7", 60, p0=True)
def cuts_with_a_broken_update(v: Edge):
    """Power losses at random moments of the shutdown and the starts, with an update that never starts: the version before always comes back."""
    for n in range(v.rounds):
        v.revert("edge-base")
        v.start()
        v.update("hang")
        when = v.random_cuts()
        starts = v.until_login()
        v.runs("older", f"round {n + 1}, {when}: {starts}")
        v.tuned_first(f"round {n + 1}, the start that made the way back permanent")
        v.restart()
        v.runs("older", f"round {n + 1}, the next start")


@case("1.1 1.3", 60)
def switched_off_at_the_login_after_the_way_back(v: Edge):
    """KI-281: the login comes while greenboot's way back still writes. Whoever switches the PC off there gets the version before again, not the one that hangs for good."""
    went_back = 0
    for n in range(v.rounds):
        v.revert("edge-base")
        v.start()
        v.update("hang")
        v.ssh("sudo systemctl reboot --no-block", 30)
        first, second = round(v.rng.uniform(12, 18), 1), (0, 2, 5, 10, 20)[n % 5]
        wait(first)                                        # a cut at the end of the shutdown leaves ostree more to clean up, so the way back takes longer (E-501)
        v.cut()
        v.start(wait=False)
        starts = v.until_login(up=False)
        wait(second)
        v.cut()
        v.start(wait=False)
        again = v.until_login()
        went_back += "stopped" in starts
        what = f"round {n + 1}, power losses {first * SLOWER:g} s after the restart ({starts}) and {second * SLOWER:g} s after that login ({again})"
        v.runs("older", what)
        v.restart()
        v.runs("older", f"round {n + 1}, the next start")
    v.r.check(went_back > 0, f"GRUB went back in {went_back} of {v.rounds} rounds")


@case("1.1 1.7", 60, p0=True)
def cuts_with_a_good_update(v: Edge):
    """The same with an update that works: one of the two versions runs, and stays."""
    for n in range(v.rounds):
        v.revert("edge-base")
        v.start()
        v.update("good")
        when = v.random_cuts()
        starts = v.until_login()
        now = v.names().split(" | ")[0].strip("*+")
        v.r.check(now in ("older", "good"), f"round {n + 1}, {when}: {starts}, {now} runs")
        v.runs(now, f"round {n + 1}")
        v.restart()
        v.runs(now, f"round {n + 1}, the next start")


@case("1.3", 25, p0=True)
def neither_version_passes(v: Edge):
    """The update does not start and the version before fails its check: the PC comes to rest in the one that can be used."""
    v.out("sudo mkdir -p /etc/greenboot/check/required.d; printf '#!/bin/bash\\n# LAB ONLY\\nexit 1\\n' | sudo tee "
          "/etc/greenboot/check/required.d/50-lab-fails.sh; sudo chmod 755 /etc/greenboot/check/required.d/50-lab-fails.sh; sync")
    v.update("hang")
    v.ssh("sudo systemctl reboot --no-block", 30)
    starts = v.until_login()
    v.r.check(starts.count("stopped") == 4, f"the update stopped at each of its four starts ({starts})")
    for _ in range(8):                                     # greenboot restarts the PC after each failed check, as long as it counts
        wait(45)
        v.up()
        if v.out("systemctl show -P ActiveState greenboot-healthcheck.service") == "failed" and int(v.out("cut -d. -f1 /proc/uptime") or 0) > 90 * SLOWER:
            v.r.check(True, "greenboot restarts the PC no more")
            break
    else:
        v.r.check(False, "greenboot still restarts the PC, or its check did not fail")
    m = v.names()
    v.r.check(m.split(" | ")[0] == "*older", f"the PC rests in the version that starts ({m}; {v.out('sudo grub2-editenv - list | tr -s "\\n" " "')})")
    v.out("sudo rm /etc/greenboot/check/required.d/50-lab-fails.sh; sync")
    v.restart()
    v.runs("older", "once its check passes again, it is an ordinary start")


@case("1.3", 15, p0=True)
def a_single_version_that_fails_its_check(v: Edge):
    """KI-227, as after an installation: one version, and a required check that always fails. The PC has to stay with that version instead of opening the firmware's page."""
    if len(v.menu()) != 1:
        raise Failed("this PC has more than one version")
    v.out("sudo mkdir -p /etc/greenboot/check/required.d; printf '#!/bin/bash\\n# LAB ONLY\\nexit 1\\n' | sudo tee "
          "/etc/greenboot/check/required.d/50-lab-fails.sh; sudo chmod 755 /etc/greenboot/check/required.d/50-lab-fails.sh; sync")
    v.ssh("sudo systemctl reboot --no-block", 30)
    seen = []
    for _ in range(8):                                     # greenboot may restart the PC a few times by itself
        seen.append(v.start_ends_in())
        if seen[-1] != "restarted":
            break
    v.r.check(seen[-1] == "system", f"the starts that greenboot made: {seen}")
    for n in range(3):
        v.cut()
        v.start(wait=False)
        end = v.start_ends_in()
        v.r.check(end == "system", f"start {n + 1} by hand: {end}")
        if end == "system":
            v.r.say(v.out("sudo grub2-editenv - list | tr '\\n' ' '; systemctl show -P ActiveState greenboot-healthcheck.service"))


@case("1.4 7.9", 15, p0=True)
def general_right_after_the_update(v: Edge):
    """The first start of an update is General mode; Protected Gaming Mode comes after it. Then General is chosen and taken back."""
    v.update("good")
    v.r.say(v.out("sudo tgos mode general"))
    v.restart()
    v.r.check("Current boot: general" in v.out("tgos mode status"), "the first start of the update is General mode")
    v.runs("good", "the update runs")
    v.restart()
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "the start after it is protected")
    v.runs("good", "and healthy")
    v.verdict()
    v.r.say(v.out("sudo tgos mode general; sudo tgos mode protected"))
    v.restart()
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "General chosen and taken back: the start is protected")
    v.verdict()


@case("1.5", 15, p0=True)
def older_version_chosen_while_the_way_back_is_pending(v: Edge):
    v.update("hang")
    v.ssh("sudo systemctl reboot --no-block", 30)
    starts = v.until_login(choose_at=2)
    v.r.check(starts == ["stopped", "stopped", "second entry chosen", "login"], f"the older version was chosen after two stopped starts ({starts})")
    v.runs("older", "after two stopped starts the older version was chosen")
    v.restart()
    v.runs("older", "and stays")


STAMP = "/var/lib/systemd/timers/stamp-uupd.timer"


@case("1.10 11.1 11.5", 30)
def wrong_clocks(v: Edge):
    """A start in 2001 and one in 2035, without anything that sets the clock, then the right time again. The daily update leaves the time of its last run on the disk: a run in
    2035 must not keep it away until then."""
    v.out("sudo systemctl disable --now chronyd.service; sync")
    for year in ("2001", "2035"):
        v.off()
        v.start(f"-rtc base={year}-01-01T00:00:00")
        chip = v.out("cat /sys/class/rtc/rtc0/date")
        v.r.check(chip.startswith(year), f"the clock chip says {chip}, the system {v.out('date -u')}")
        v.runs("older", f"clock chip {year}")
        v.verdict()
    v.out("sudo systemctl enable chronyd.service; sync")
    v.off()
    v.start()
    v.runs("older", "the right time again")
    v.verdict()
    left = v.out("systemctl list-timers --all --no-legend --no-pager uupd.timer tgos-verity-migrate.timer; systemctl --failed --no-legend")
    v.r.say(left)
    v.update("good")
    v.out(f"sudo touch -d 2035-01-01 {STAMP}; sudo systemctl start uupd.timer")
    due = v.out("systemctl show -P NextElapseUSecRealtime uupd.timer; systemctl show -P ActiveState uupd.service; date -u +%s; date -u -d \"$(systemctl show -P NextElapseUSecRealtime "
                "uupd.timer)\" +%s; sudo journalctl -b --no-pager -o cat -u uupd.timer | tail -3; sudo systemctl stop uupd.timer")
    numbers = [int(x) for x in due.splitlines() if x.isdigit()]
    v.r.check(len(numbers) == 2 and 0 <= numbers[1] - numbers[0] < 2 * 86400, f"the daily update that ran last in 2035 is due within two days: {due}")


@case("1.12", 30)
def power_button_at_every_stage(v: Edge):
    """The power button (ACPI) at nine moments of a start, each followed by an ordinary start."""
    for t in (0.5, 2, 4, 8, 12, 16, 20, 25, 30):
        v.off()
        v.start(wait=False)
        wait(t)
        v.qmp("system_powerdown")
        end = time.time() + 90 * SLOWER
        while v.running() and time.time() < end:
            time.sleep(1)
        how = "went off by itself" if not v.running() else f"still ran after {90 * SLOWER:g} s and was switched off"
        v.cut()
        v.start()
        v.runs("older", f"the button after {t * SLOWER:g} s: the PC {how}; the next start")


# --- 2: updates -----------------------------------------------------------------------------------------------------------------------

@case("2.1", 20, p0=True)
def network_goes_at_99_percent(v: Edge):
    v.serve("big")
    manifest = json.loads(run("skopeo", "inspect", "--tls-verify=false", "--raw", f"docker://{ADDRESS}", check=True).stdout)
    size = max(x["size"] for x in manifest["layers"][-3:])                     # the 1 GB of random data
    old = v.out(BOOT_ID)
    v.out(f"""sudo systemd-run --unit=lab-cut bash -c 'c=$(ip -o route show default | sed -E "s/.* dev ([^ ]+).*/\\1/"); f=/sys/class/net/$c/statistics/rx_bytes
a=$(cat $f); while [ $(( $(cat $f) - a )) -lt {size * 99 // 100} ]; do sleep 0.01; done; ip link set $c down; echo cut at $(( $(cat $f) - a )) bytes; sleep 5; systemctl reboot'
sudo systemctl start --no-block uupd.service""")
    v.another_start(old, 1800)
    v.r.say(f"--- the layer that is new has {size} bytes")
    v.r.say("--- " + v.out("sudo journalctl -b -1 -u lab-cut -o cat --no-pager | grep cut"))
    v.runs("older", "the network went at 99 % of the download, then a restart")
    v.r.check(len(v.menu()) <= 2 and "big" not in v.names(), "nothing of the update is in the boot menu")
    v.update("big")
    v.restart()
    v.runs("big", "the update arrives at the next try")


# For each deployment: whether its composefs image has fs-verity and tgos-verity-migrate's mark, and how many of its files have no fs-verity. Those do not
# open in a start that requires it (KI-254).
FS_VERITY = r"""
import collections, ctypes, fcntl, os, re, struct
def verity(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.ioctl(fd, 0xc0046686, bytearray(struct.pack("HH", 0, 64) + bytes(64)), True)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)
top, without = "/sysroot/ostree/repo/objects", set()
objects = [e for d in os.scandir(top) for e in os.scandir(d.path) if e.name.endswith(".file") and e.is_file(follow_symlinks=False)]
without = {e.inode() for e in objects if not verity(e.path)}
print(f"{len(without)} of {len(objects)} files of the repository have no fs-verity; ostree's setting:", os.popen("ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity 2>&1").read().strip())
for base, dirs, _ in os.walk("/sysroot/ostree/deploy/default/deploy"):
    for d in sorted(x for x in dirs if re.fullmatch(r"[0-9a-f]{64}[.][0-9]+", x)):
        cfs = f"{base}/{d}/.ostree.cfs"
        found = [os.path.join(b, f)[len(base) + len(d) + 2:] for b, _, fs in os.walk(f"{base}/{d}/usr") for f in fs if os.lstat(os.path.join(b, f)).st_ino in without]
        print(f"{d[:12]}{d[64:]}: the image has fs-verity: {verity(cfs)}, the mark: {bool(os.stat(cfs).st_mode & 0o1000)}, files of it without fs-verity: {len(found)} {found[:4]}")
    break
"""


def fs_verity(v: Edge) -> str:
    said = v.answer(f"base64 -d <<<{base64.b64encode(FS_VERITY.encode()).decode()} | sudo python3 -I -")
    v.r.say("--- " + said)
    return said


@case("2.2 1.1", 20, p0=True)
def an_update_while_the_files_get_fs_verity(v: Edge):
    """After an update from a version without D-115, tgos-verity-migrate gives every file fs-verity. A restart stops it halfway, and in the next session an update that works is
    loaded before it runs again, by an ostree that still has the setting of 0.1.9 and 0.1.10. The update has to start at once, and to be pinned once the rest is done (KI-254). The next update is looked at while it waits for its restart, so its
    first start is pinned (D-214)."""
    # The PC of the cases is ready before a case begins: its versions have the mark by then, and the program would find nothing to do.
    v.out("sudo unshare -m sh -c 'mount -o remount,rw /sysroot && chmod -t /sysroot/ostree/deploy/default/deploy/*/.ostree.cfs'")
    v.r.check("mark: True" not in fs_verity(v), "no version has the mark when the walk begins")
    v.out("sudo systemctl start --no-block tgos-verity-migrate.service; for i in $(seq 600); do systemctl is-active -q tgos-verity-migrate.service && break; sleep 0.1; done; sleep 1; "
          "sudo systemctl stop tgos-verity-migrate.service")                # as a restart does; SIGKILL could end the btrfs too (KI-284)
    v.r.check("setting: no" in fs_verity(v), "it has begun, and ostree switches fs-verity on for nothing")
    said = v.out("sudo journalctl -b -o cat --no-pager -u tgos-verity-migrate.service")
    v.r.check("the next start does the rest" in said, f"it ended between two files, before all were done:\n{said}")
    v.restart()
    v.out("sudo systemctl stop tgos-verity-migrate.timer tgos-verity-migrate.path 2>&1")
    # 0.1.9 and 0.1.10 told ostree to give fs-verity to what it writes. The start sets that right (D-320), so it is set wrong by hand here.
    v.serve("good")
    v.r.say("bootc upgrade: " + v.out("sudo ostree config --repo=/sysroot/ostree/repo set ex-integrity.fsverity maybe && sudo bootc upgrade 2>&1 | tail -1", 1800))
    v.r.check("+good" in v.names(), f"the update is loaded ({v.names()})")
    fs_verity(v)
    v.restart()
    v.runs("good", "the update that was loaded meanwhile")
    fs_verity(v)
    v.r.say("--- " + v.out("sudo systemctl start tgos-verity-migrate.service; while systemctl is-active -q tgos-verity-migrate.service; do sleep 1; done; "
                           "sudo journalctl -b -o cat --no-pager -u tgos-verity-migrate.service", 1800))
    fs_verity(v)
    v.restart()
    v.runs("good", "the start after the rest is done")
    pinned(v)
    # The first start after 0.1.10, or after a way back to it: the start sets ostree right before anything can load an update (D-320).
    copy_lab_stop(v)
    v.out("sudo ostree config --repo=/sysroot/ostree/repo set ex-integrity.fsverity maybe")
    v.restart()
    said = v.out("sudo journalctl -b -o short-monotonic --no-hostname --no-pager -u tgos-ostree-setting.service")
    v.r.check("ex-integrity.fsverity = no (was maybe)" in said and "setting: no" in fs_verity(v), f"the start set ostree right:\n{said}")
    v.r.say(v.out("sudo systemctl stop tgos-verity-migrate.timer tgos-verity-migrate.path tgos-verity-migrate.service 2>&1"))
    v.r.say(lab_stop(v, "listen"))
    v.update("big")
    who = last_line(lab_stop(v, "who"))
    v.r.check(not who, f"the daily update switched fs-verity on for no file (files by program: {who})")
    v.out("sudo systemctl start tgos-verity-migrate.path tgos-verity-migrate.timer; sudo systemctl start --no-block tgos-verity-migrate.service")
    until_every_version_has_its_mark(v)
    v.r.check("mark: False" not in fs_verity(v), "the next update has its mark before the restart")
    v.restart()
    v.runs("big", "the first start of the next update")
    fs_verity(v)
    pinned(v)
    # its path unit sees at the shutdown that ostree takes the file away again: that must start nothing
    v.r.say("--- the shutdown before\n" + v.out("sudo journalctl -b -1 -o short-monotonic --no-pager -u tgos-verity-migrate.path -u tgos-verity-migrate.service -u ostree-finalize-staged.service"))
    denied = [x for x in (refused_by_selinux(v) + "\n" + v.answer('sudo journalctl -o short-monotonic --no-pager --grep "avc:  denied"')).splitlines() if "ostree.cfs" in x or "verity" in x]
    v.r.check(not denied, f"SELinux refused the mark nowhere: {denied}")


@case("1.7 12.5", 60)
def an_ordinary_restart_right_after_the_first_update(v: Edge):
    """--rounds times from the state right after the installation: the first update is loaded while tgos-verity-migrate goes through the files, and the PC is restarted as a person does
    it. In every other round the update is loaded at once, so that the restart comes in the first minute or two of that walk, as in the start that lost it; otherwise near its end. The update runs then, a file that was written before the restart is there, and the journal of the shutdown is whole (KI-284). The kernel tells the console everything, and names the
    tasks that wait when the shutdown takes long."""
    for n in range(1, v.rounds + 1):
        v.revert("installed")
        v.start(KEEP_A_CRASH)
        v.lab("image-update-test.sh", "guest-trust", VM=v.name)
        v.serve("older")
        v.out(f"sudo systemctl disable --now uupd.timer; {TELL_THE_CONSOLE}" + ("" if n % 2 else
              "; for i in $(seq 300); do systemctl is-active -q tgos-verity-migrate.service && break; sleep 1; done"))
        v.r.say(v.out(f"sudo bootc switch --enforce-container-sigpolicy {ADDRESS} 2>&1 | tail -1; cut -d' ' -f1 /proc/uptime; systemctl is-active tgos-verity-migrate.service", 1800))
        old = v.out(f"echo kept >~/tgos-lab-kept; {BOOT_ID}")
        loaded = v.names()
        v.r.say("before the restart: " + loaded + "\n" + v.out(
            "sudo journalctl -b -o short-monotonic --no-hostname --no-pager -u tgos-verity-migrate.service | tail -5; grep -E 'Dirty|Writeback:' /proc/meminfo; findmnt -no FSTYPE,OPTIONS /sysroot; "
            "sudo journalctl -k -b -o short-monotonic --no-hostname --no-pager -p 4 | tail -5"))
        for again in (False, True):
            if again:                                      # the update's own first start, when its walk has begun
                v.out("for i in $(seq 300); do [ \"$(systemctl show -P ExecMainStartTimestampMonotonic tgos-verity-migrate.service)\" = 0 ] || break; sleep 1; done; " + TELL_THE_CONSOLE)
                old = v.out(BOOT_ID)
            what = f"round {n}, {'the restart after that' if again else 'the restart'}"
            took, wrong = v.restart_and_look(old)
            now = v.names()
            ended = v.out(f"sudo journalctl _BOOT_ID={old.replace('-', '')} -o cat --no-hostname --no-pager | grep -oE 'Stopped ostree-finalize-staged.service|Stopped target basic.target' | sort -u | wc -l")
            kept = v.out("cat ~/tgos-lab-kept")
            broken = [x for x in v.console(100000).splitlines() if re.search(r"rollback_verity|forced readonly|BTRFS (error|critical)", x)]
            wrong = "; ".join(filter(None, [wrong, *broken[:3]]))
            v.r.say("the walk in the start that ended: " + v.out(f"sudo journalctl _BOOT_ID={old.replace('-', '')} -o short-monotonic --no-hostname --no-pager -u tgos-verity-migrate.service "
                    "| grep -v 'synced its filesystem' | tail -3 | cut -c1-230"))
            if not v.r.check(now.startswith("*older") and kept == "kept" and ended == ("1" if again else "2") and not wrong,
                             f"{what} took {took:.0f} s{', ' + wrong if wrong else ''}; the update runs ({now}), the file from before is there ({kept or 'gone'}), the shutdown's journal is "
                             f"whole ({ended} of {1 if again else 2})"):
                v.r.say("--- the end of the journal of the start before:\n" + v.out(LAST_LINES))
                v.r.say("--- the console since the restart:\n" + v.console(20000))
                v.r.say("--- the watchdog, as this start found it, and what ostree says of the shutdown before:\n" + v.out(
                    "sudo journalctl -b -o short-monotonic --no-hostname --no-pager | grep -E 'Timeleft|failed on previous boot|trigger|BTRFS' | head -40"))
                v.r.say("--- QEMU:\n" + (v.dir / "logs/qemu.log").read_text()[-3000:] if (v.dir / "logs/qemu.log").exists() else "--- QEMU said nothing")
            elif took > 40 * SLOWER:
                v.r.say("--- a slow shutdown, the console:\n" + v.console(1500))


def by_itself(v: Edge) -> str:
    """tgos-verity-migrate until it has ended, and what it said."""
    return v.out("sudo systemctl start tgos-verity-migrate.service; while systemctl is-active -q tgos-verity-migrate.service; do sleep 1; done; "
                 "sudo journalctl -b -o short-monotonic --no-hostname --no-pager -u tgos-verity-migrate.service", 1800)


def lab_stop(v: Edge, *words: object, timeout: float = 900) -> str:
    """What lab/stop-an-update.py says, as root in the PC."""
    return v.out(f"sudo python3 -I /var/tmp/lab-stop.py {' '.join(map(str, words))}", timeout)


def copy_lab_stop(v: Edge) -> None:
    v.out(f"echo {base64.b64encode((REPO / 'lab/stop-an-update.py').read_bytes()).decode()} | base64 -d > /var/tmp/lab-stop.py")


def last_line(said: str) -> dict:
    try:
        return json.loads(said.splitlines()[-1])
    except (ValueError, IndexError):
        raise Failed(f"the program in the PC gave no numbers: {said[-600:]}") from None


def until_every_version_has_its_mark(v: Edge) -> None:
    v.out("for i in $(seq 120); do sudo find /sysroot/ostree/deploy/default/deploy -maxdepth 2 -name .ostree.cfs ! -perm -1000 | grep -q . || break; sleep 5; done")


@case("12.5 KI-285", 75, p0=True)
def an_update_is_stopped_while_it_is_loaded(v: Edge):
    """A restart, the end of uupd.service or rpm-ostreed.service, or Ctrl+C in `bootc upgrade`, at the worst moment of the loading: when the kernel would switch fs-verity on for the update's
    biggest file. A program that is killed there can make the whole btrfs read-only, when its metadata has little room (lab/stop-an-update.py). The disk was full once, small files took most of
    what was left for the metadata, and three other programs write more of them. --rounds times a restart, and four times as many stops without one. The moment "written": all of the big file has
    just been written, and nobody asked for fs-verity. "switch": the kernel is in the middle of it. Then the update arrives, and TGOS's own program is stopped in the middle of the same file,
    which it finishes first (KI-285, D-320); the small files are gone by then, because the new version needs room.
    On a version from before D-320 the case fails: there an updater asks for the switch, and is killed in the middle of it. That is the check that tells the versions apart. Whether such a stop
    also makes the file system read-only is partly chance, so "it stayed writable" alone would say little."""
    copy_lab_stop(v)
    v.out("sudo systemctl stop uupd.timer tgos-update-retry.timer 2>&1")
    v.r.say(by_itself(v))
    v.r.say(lab_stop(v, "listen"))
    v.update("good")
    until_every_version_has_its_mark(v)
    who = last_line(lab_stop(v, "who"))
    v.r.check(set(who) == {"tgos-verity-mig"}, f"only TGOS's own program, which ends between two files, switches fs-verity on (files by program: {who})")
    v.r.say("seconds from the loaded update to its mark: " + v.out("sudo sh -c 'echo $(stat -c %.Z /sysroot/ostree/deploy/default/deploy/*/.ostree.cfs | sort -n | tail -1) - $(stat -c %.Y "
                                                                   "/run/ostree/staged-deployment)' | bc"))
    v.r.say(v.out("sudo journalctl -b -o short-monotonic --no-hostname --no-pager -u tgos-verity-migrate.service | tail -5"))
    v.restart()
    v.runs("good", "an update that nobody stopped")
    pinned(v)
    v.serve("big")
    said = lab_stop(v, "tight")
    v.r.say(said)
    v.r.check(last_line(said)["room"] <= 80, f"the disk's metadata has little room: {last_line(said)['room']} MB")
    many, kinds = (4 * v.rounds + 2) // 3, ("uupd", "bootc", "rpm-ostree")
    for kind in kinds:
        said = lab_stop(v, "rounds", many, kind, timeout=300 * many + 600)
        v.r.say(said)
        did = last_line(said)
        v.r.check(not did["read-only"] and did["room"] <= 120, f"{kind}: no stop made the file system read-only, with {did['room']} MB of room for its metadata")
        v.r.check(did["written"] >= many - many // 4 and not did["switch"] + did["switched"], f"{kind} did not ask for the switch, and most stops came when the big file had just been written: {did}")
        if did["read-only"]:
            v.restart()
    for n in range(1, v.rounds + 1):
        kind = kinds[n % 3]
        old = v.out(f"{TELL_THE_CONSOLE} >/dev/null; {BOOT_ID}")
        took, wrong = v.restart_and_look(old, f"sudo python3 -I /var/tmp/lab-stop.py restart {n} {kind}")
        kept, now, when = v.out("sudo cat /var/lab-just-before 2>/dev/null || echo gone"), v.names(), (re.findall("^(switch|written|ended|too late)$", v.said, re.M) or ["it said nothing"])[-1]
        broken = [x for x in v.console(100000).splitlines() if re.search(r"lab-stop:|building Merkle tree|rollback_verity|forced readonly|BTRFS (error|critical)", x)]
        wrong = "; ".join(filter(None, [wrong, *broken[:4]]))
        v.r.check(when == "written" and now.startswith("*good") and kept == f"kept-{n}" and not wrong, f"restart {n}, while {kind} loads the update, at the moment \"{when}\", took {took:.0f} s"
                  f"{', ' + wrong if wrong else ''}; the version that runs: {now}; what was saved right before the restart: {kept}")
        if took > 10:
            v.r.say("--- a slow shutdown, the end of its journal:\n" + v.out("sudo journalctl -b -1 -o short-monotonic --no-hostname --no-pager | tail -60 | cut -c1-220"))
    v.out("sudo rm -rf /var/lab-fill/small-*")             # this update arrives whole, and its new version needs room for metadata
    v.out("sudo systemctl stop tgos-verity-migrate.timer; sudo systemd-run --unit=lab-walk --collect sh -c 'exec python3 -I /var/tmp/lab-stop.py walk >/var/tmp/lab-walk.json'")
    v.update("big")
    v.out("for i in $(seq 300); do systemctl is-active -q lab-walk.service || break; sleep 2; done")
    did = last_line(v.out("cat /var/tmp/lab-walk.json"))
    v.r.check(did["when"] == "switch" and did["finished"] and not did["read-only"], f"TGOS's own program was stopped in the middle of the big file, and finished it first: {did}")
    v.r.say(v.out("sudo journalctl -b -o short-monotonic --no-hostname --no-pager -u tgos-verity-migrate.service | tail -5"))
    v.restart()
    v.runs("big", "the update after all these stops")
    v.r.say(by_itself(v))
    v.r.check("mark: False" not in fs_verity(v), "every version has its mark")
    v.restart()
    v.runs("big", "the start after that")
    pinned(v)



def pinned(v: Edge):
    how = v.out("sudo journalctl -b -o cat --no-pager -u tgos-measure-deployment.service -u tgos-pin-config.service")
    v.r.check("tgos-deployment:composefs-verity:" in how, f"this start is pinned: {how}")


# D-270: for each filter that a program puts on its own socket (kmscon with libudev's) the kernel asks whether it has the right CAP_BPF, to write the machine code in the plainer way. A no refuses nothing.
A_FILTER_OF_ITS_OWN = re.compile(r'\{ bpf \} for .* comm="(?!tgos-).* tclass=capability2')


def refused_by_selinux(v: Edge) -> str:
    """The denials of this start, from auditd's log and from the journal. Through ssh ausearch reads its input, which is empty, unless it is told to read the logs. On a full
    disk auditd may write nothing, so how much each of the two holds is said too. When both are empty or SELinux is off, no denial proves nothing."""
    held = v.out("sudo getenforce; echo \"audit records of this start: $(sudo ausearch --input-logs -ts boot </dev/null 2>/dev/null | grep -c '^type=') in auditd's log, "
                  "$(sudo journalctl -b --no-pager -o cat _TRANSPORT=audit | wc -l) in the journal\"")
    v.r.check("Enforcing" in held and re.search(r"\b[1-9]\d* in ", held) is not None, f"SELinux is on, and what it refuses is written down: {held}")
    return v.answer("{ sudo ausearch --input-logs -m avc,user_avc -ts boot </dev/null 2>/dev/null; sudo journalctl -b --no-pager -o cat; } | grep -E 'avc: +denied' | sort -u")


def line_for_the_login(v: Edge):
    """greenboot's line is in memory (KI-252), and SELinux refused no program the link or the line."""
    said = v.out("sudo getenforce; ls -lZ /etc/motd.d/boot-status; sudo ls -lLZ /etc/motd.d/boot-status; sudo cat /run/motd.d/boot-status")
    v.r.check("-> /run/motd.d/boot-status" in said and "healthcheck" in said, f"greenboot's line for the login is in memory: {said}")
    refused = refused_by_selinux(v)                        # auditd starts late: what was refused before it is in the journal alone. Every line is shown.
    v.r.check(not re.search(r"motd|boot-status", refused), f"SELinux refused neither the link nor the line; what it refused in this start:\n{refused or 'nothing'}")


@case("2.2 5.8", 30, p0=True)
def full_disk(v: Edge):
    """1 GB of update with 700 MB, 50 MB and not one block free."""
    for leave in (700 << 20, 50 << 20, 0):
        if leave:
            v.fill("/var", leave)
        else:
            v.fill_to_the_last_block()                     # greenboot's check cannot write a line then (KI-252)
        v.update("big", arrives=False)
        v.restart()
        if not leave:
            # when greenboot's check began; a few KB come back later in the start
            said = v.out("cat /run/tgos-lab-full-said")        # not in the journal: on this disk it loses lines (seen in E-424)
            v.r.check("no room for one line" in said, f"a file of one line had no room when greenboot's check began: {said}")
        v.runs("older", f"with {leave >> 20} MB free")
        v.verdict()
        if not leave:
            line_for_the_login(v)
        v.empty("/var")
    v.update("big")
    # A download that ended for want of room must not leave half a file that the next one takes for a whole one.
    said = v.out("sudo ostree fsck --quiet 2>&1 | tail -5; echo fsck exit ${PIPESTATUS[0]}", 1800)
    v.r.check(said.endswith("fsck exit 0"), f"every file of every version is whole: {said}")
    v.restart()
    v.runs("big", "with room again the update arrives")


@case("2.3", 20, p0=True)
def full_boot_partition(v: Edge):
    """`/boot` is full, and the update brings other boot files."""
    v.fill("/boot", 0)
    v.serve("kernel")
    v.r.say(v.out("sudo timeout 1800 systemctl start uupd.service; echo uupd exit $?", 2000))
    v.restart()
    v.runs("older", "the update could not be written into the boot menu")
    why = v.out("sudo journalctl -b -1 -u ostree-finalize-staged.service -u uupd.service -o cat --no-pager | grep -iE 'space|ENOSPC' | tail -4")
    v.r.check(bool(why), f"and the full partition was the reason: {why}")
    v.empty("/boot")
    v.update("kernel")
    v.restart()
    v.runs("kernel", "with room again the update arrives")


# The line that the installer's ISO writes and `bootc install` does not: from the next start on the EFI partition is mounted.
EFI_MOUNTED = ("p=$(lsblk -rnpo PATH,PARTTYPE | awk '$2 == \"c12a7328-f81f-11d2-ba4b-00a0c93ec93b\" {print $1; exit}'); mountpoint -q /boot/efi || "
               "echo \"UUID=$(lsblk -no UUID $p) /boot/efi vfat umask=0077,shortname=winnt 0 2\" | sudo tee -a /etc/fstab")
OLDER_BOOT_LOADER = """
import json
p = "/boot/bootupd-state.json"
state = json.load(open(p))
efi = state["installed"]["EFI"]
new = efi["meta"]["version"]
efi["meta"].update(timestamp="2025-01-01T00:00:00Z", version="grub2-1:2.12-1.fc45,shim-16.1-1", versions=[{"name": "grub2", "rpm_evr": "1:2.12-1.fc45"}, {"name": "shim", "rpm_evr": "16.1-1"}])
for name, f in efi["filetree"]["children"].items():
    if "grubx64" in name:
        f["sha512"] = f["sha512"][:-1] + ("0" if f["sha512"][-1] != "0" else "1")
json.dump(state, open(p, "w"))
print("bootupd now thinks that", efi["meta"]["version"], "is installed, not", new)
"""


@case("3.2", 15, p0=True)
def a_new_boot_loader_on_a_full_efi_partition(v: Edge):
    """KI-230: an update brings a new boot loader, and the EFI partition, which Windows shares on some PCs, has no room for a second copy. bootupd's note of what
    is installed is made older for it; no boot file is changed by hand."""
    room, unit = "usr/libexec/tgos/tgos-boot-loader-room", "bootloader-update.service"
    v.r.say(v.out(EFI_MOUNTED))
    if v.ssh(f"test -x /{room}")[0]:                       # an image from before the fix: the same two files, in /etc
        files = Path(__file__).resolve().parents[1] / "image/files"
        script = base64.b64encode((files / room).read_bytes()).decode()
        conf = (files / f"usr/lib/systemd/system/{unit}.d/20-tgos-room.conf").read_text().replace(f"/{room}", "/etc/tgos-lab-room")
        v.out(f"echo {script} | base64 -d | sudo tee /etc/tgos-lab-room >/dev/null; sudo chmod 755 /etc/tgos-lab-room; sudo chcon -t bin_t /etc/tgos-lab-room; "
              f"sudo mkdir -p /etc/systemd/system/{unit}.d; echo {base64.b64encode(conf.encode()).decode()} | base64 -d | sudo tee /etc/systemd/system/{unit}.d/20-tgos-room.conf")
        v.r.say("the image has no tgos-boot-loader-room yet: this checkout's was put into /etc")
    v.restart()
    v.r.check(v.ssh("mountpoint -q /boot/efi")[0] == 0, "the EFI partition is mounted, as after an installation from the ISO")
    older = base64.b64encode(OLDER_BOOT_LOADER.encode()).decode()
    v.r.say(v.out(f"{WRITABLE.format('/boot')}; echo {older} | base64 -d | sudo python3 -; sync; {AS_BEFORE.format('/boot')}; sudo bootupctl status --print-if-available"))
    look = "df --output=avail -B1M /boot/efi | tail -1 | tr -d ' '; sudo ls -A /boot/efi/EFI | xargs"
    v.out("f=$(df --output=avail -B1 /boot/efi | tail -1); sudo head -c $((f - (5 << 20))) /dev/zero | sudo tee /boot/efi/lab-full.bin >/dev/null; sync")
    before = v.out(look)
    v.r.check(before.split("\n")[0] in ("4", "5") and ".btmp" not in before, f"MB free on the EFI partition, and its folders: {before!r}")
    # what a version without the check does
    v.r.say("bootupd alone: " + v.out("sudo bootupctl update 2>&1 | tail -3") + "\nfree and folders after it: " + repr(v.out(look)))
    v.restart()
    v.r.say(v.out(f"journalctl -b -o cat --no-pager -u {unit}"))
    v.r.check(v.out(f"systemctl show -P Result {unit}") == "exec-condition", "the boot loader's update was put off, and is no failed unit")
    v.r.check((after := v.out(look)) == before, f"the EFI partition is as before, without the half copy: {after!r}")
    v.runs("older", "a start without room for the new boot loader")
    v.out("sudo rm -f /boot/efi/lab-full.bin; sync")
    v.restart()
    v.r.say(v.out(f"journalctl -b -o cat --no-pager -u {unit}"))
    v.r.check(not re.search(r"available:.*EFI", v.answer("sudo bootupctl status --print-if-available")) and v.out(f"systemctl show -P Result {unit}") == "success", "with room the next start updates it")
    v.restart()
    v.runs("older", "and the PC starts with it")
    v.verdict()


@case("2.4", 10, p0=True)
def three_updaters_at_once(v: Edge):
    v.serve("good")
    v.r.say(v.out("sudo systemctl start --no-block uupd.service; sudo bootc upgrade 2>&1 | tail -2 & sudo rpm-ostree upgrade 2>&1 | tail -2 & wait; "
                  "for i in $(seq 200); do [ \"$(systemctl show -P ActiveState uupd.service)\" = activating ] || break; sleep 3; done", 2000))
    v.r.check(v.names().count("good") == 1, f"the update is there once ({v.names()})")
    v.restart()
    v.runs("good", "and runs")
    v.verdict()


@case("2.8 5.12", 20)
def a_month_without_the_internet(v: Edge):
    """Only the lab's own network is left, without a way out, a name server or the registry, and the clock goes on by 31 days."""
    c = "$(nmcli -g NAME con show --active | head -1)"
    v.out("sudo sed -i 's/^10.0.2.2 /10.0.2.99 /' /etc/hosts; "
          f"sudo nmcli con mod \"{c}\" ipv4.never-default yes ipv4.ignore-auto-dns yes ipv6.method disabled; sudo systemctl disable chronyd; sync")
    v.off()
    v.start(time.strftime("-rtc base=%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + 31 * 86400)))
    now = v.out("date +%s")
    v.r.check(now.isdigit() and int(now) > time.time() + 30 * 86400, f"the clock is a month ahead: {v.out('date -u')}")
    v.r.check(v.ssh("timeout 10 bash -c '</dev/tcp/registry.tgos.lab/5000'")[0] in (1, 124), "the registry cannot be reached")
    v.runs("older", "a start after a month without the internet")
    v.verdict()
    v.r.say("uupd.service: " + v.out("sudo timeout 1800 systemctl start uupd.service; echo exit $?", 2000))
    v.restart()
    v.runs("older", "and one after an update that could not be asked for")
    v.out("sudo sed -i 's/^10.0.2.99 /10.0.2.2 /' /etc/hosts; "
          f"sudo nmcli con mod \"{c}\" ipv4.never-default no ipv4.ignore-auto-dns no ipv6.method auto; sudo systemctl enable chronyd; sync")
    v.off()
    v.start()
    v.update("good")
    v.restart()
    v.runs("good", "the internet is back: the update arrives")


@case("2.5", 20, p0=True)
def an_extra_package_does_not_fit(v: Edge):
    """The package cowsay, from Fedora, and an update that brings one of its files itself: the two cannot be put together."""
    v.r.say(v.out("sudo rpm-ostree install cowsay 2>&1 | tail -3", 1800))
    v.restart()
    v.r.check(v.ssh("rpm -q cowsay")[0] == 0, "the package is there")
    v.runs("older", "with the package")
    for day in (1, 2):
        v.update("clash", arrives=False)
        said = v.out("/usr/libexec/tgos/tgos-failed-updates status")
        v.r.check("with an error" in said or "its last run failed" in said, f"day {day}: `ujust tgos-updates status` says that the last update failed: {said}")
        v.restart()
        v.r.check(v.ssh("rpm -q cowsay")[0] == 0, "the package is still there")
        v.runs("older", f"day {day}, after the refused update")
    v.r.say(v.out("sudo rpm-ostree uninstall cowsay 2>&1 | tail -3", 1800))
    v.update("clash")
    v.restart()
    v.runs("clash", "without the package the update arrives")


AN_UPDATER_THAT_STAYS = (f"printf '[Service]\\nExecStart=\\nExecStart=/bin/sh -c \"/usr/bin/uupd --hw-check=false --log-level=debug --json; exec /usr/bin/sleep 1500\"\\n{DO_NOT_ASK}\\n' "
                         "| sudo tee /etc/tgos-lab-uupd.conf")


def loaded_again(v: Edge, name: str, n: int) -> bool:
    """The daily update loads NAME, which TGOS has on its list, and AN_UPDATER_THAT_STAYS is still at work afterward."""
    v.out("sudo mkdir -p /run/systemd/system/uupd.service.d; sudo cp /etc/tgos-lab-uupd.conf /run/systemd/system/uupd.service.d/90-lab.conf; sudo systemctl daemon-reload; "
          "sudo systemctl reset-failed uupd.service; sudo systemctl start --no-block uupd.service")
    until = time.time() + 900 * SLOWER
    while not any(e["staged"] for e in v.menu()) and time.time() < until:
        time.sleep(5)
    there = v.names()
    if v.r.check(there.startswith("+" + name), f"round {n}: the update is loaded again, and the updater still runs ({there}, {v.out('systemctl is-active uupd.service')})"):
        return True
    v.r.say(v.out("sudo journalctl -b -o cat --no-pager -u uupd.service | tail -30 | cut -c1-400"))
    return False


@case("2.5", 90)
def a_failed_version_comes_again_at_the_shutdown(v: Edge):
    """A PC with an extra package takes its updates through rpm-ostree. A version that never finished a start is loaded again by the daily update, and the PC is restarted while the updater
    still runs, --rounds times: TGOS removes it at the shutdown (D-036), and no start of it follows. The rounds differ in turn. First `bootc status` runs over and over during the shutdown: it
    holds ostree's lock while it reads, and rpm-ostree does not wait for that lock (KI-283); how often it was refused is counted in the journal of its service. Then the restart comes only when
    that service has ended itself, so that ostree has to say what is loaded (KI-55). Then nothing special. What a shutdown that did not remove the version wrote into the journal is kept."""
    v.r.say(v.out("sudo rpm-ostree install cowsay 2>&1 | tail -3", 1800))
    v.restart()
    v.runs("older", "with the package")
    v.update("hang")
    v.ssh("sudo systemctl reboot --no-block", 60)
    seen = v.until_login()
    v.runs("older", f"the version that hangs was tried {seen.count('stopped')} times")
    v.update("hang", arrives=False)
    # The updater stays "at work" after its own command, so that what TGOS does after it happens at the shutdown. It loads the version, as when the registry named another one before.
    v.out(AN_UPDATER_THAT_STAYS + "; printf 'for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20; do bootc status --json >/dev/null; done\\n' | sudo tee /etc/tgos-lab-asks.sh")
    refused = locked = 0
    for n in range(1, v.rounds + 1):
        if not loaded_again(v, "hang", n):
            break
        if n % 3 == 1:
            how = "bootc asked all the time (" + v.out("sudo systemd-run --quiet --unit=lab-asks --property=Type=oneshot --property=RemainAfterExit=yes "
                                                       "--property='ExecStop=/bin/bash /etc/tgos-lab-asks.sh' true; systemctl is-active lab-asks.service") + ")"
        elif n % 3 == 2:
            how = "rpm-ostree's service had ended before (" + v.out(
                "for i in $(seq 90); do [ \"$(systemctl is-active rpm-ostreed.service)\" = active ] || break; sleep 5; done; systemctl is-active rpm-ostreed.service") + ")"
        else:
            how = "an ordinary restart"
        old, at = v.out(BOOT_ID), v.out("date +%s")
        v.ssh("sudo systemctl reboot --no-block", 60)
        seen = v.until_login()
        journal = f"sudo journalctl _BOOT_ID={old.replace('-', '')} -S @{at} -o short-monotonic --no-hostname --no-pager"
        said = v.out(f"{journal} | grep -c 'It was removed again'"), v.out(f"{journal} | grep -c 'It does not start: the PC shuts down'")
        locked += said[1] == "1"
        named = v.out(f"{journal} | grep -c 'Setting rollback trigger for deployment'")
        # its service says "Loaded sysroot" right before it tries to get the lock, and "Locked sysroot" when it has it (rpmostreed-transaction.cxx)
        tries = [int(x) if x.isdigit() else 0 for x in v.out(f"{journal} -t rpm-ostree >/tmp/lab-tries; grep -c 'Loaded sysroot' /tmp/lab-tries; grep -c 'Locked sysroot' /tmp/lab-tries").split()]
        busy = tries[0] - tries[1] if len(tries) == 2 else 0
        refused += busy
        if not v.r.check(seen == ["login"] and sorted(said) == ["0", "1"], f"round {n}, {how}: TGOS {'removed it' if said[0] == '1' else 'told ostree not to write it into the boot menu' if said[1] == '1' else 'did not keep it from starting'} (greenboot had {'' if named != '0' else 'not '}named it as the next start; rpm-ostree was "
                                                             f"refused ostree's lock {busy} time(s)), and the next start was the version that works ({seen})"):
            v.r.say("--- TGOS, rpm-ostree and greenboot at that shutdown:\n" + v.out(f"{journal} | grep -E 'tgos-failed-updates|rpm-ostree|greenboot|uupd|lab-asks|finalize' | cut -c1-500 | tail -150"))
            v.r.say("--- the end of its journal:\n" + v.out(f"{journal} | cut -c1-300 | grep -v 'audit\\[' | tail -400"))
        v.runs("older", f"round {n}")
    v.r.check(refused > 0, f"rpm-ostree was refused ostree's lock at least once in these rounds ({refused} times), so they tried what KI-283 is about")
    v.r.check(locked > 0 or v.rounds < 2, f"in {locked} round(s) rpm-ostree's service was gone and ostree itself kept the version out of the boot menu")


@case("2.5 KI-116", 75)
def a_version_that_was_left_comes_again_at_the_shutdown(v: Edge):
    """Case 7 of lab/updates-back-test.sh, --rounds times, on a PC without added packages. A newer version was left with `ujust tgos-updates back`, the daily update loads it again, rpm-ostree's service has ended,
    and the PC is restarted while the updater still runs. TGOS tells ostree not to write that version into the boot menu (D-086), and greenboot must not take the next start for GRUB's way back (KI-116). In
    0.9.0's first release run all of that held, but the journal had no word about greenboot's trigger. So what was said at each shutdown is kept, and what GRUB's memory holds after it."""
    v.update("good")
    v.restart()
    v.runs("good", "the newer version")
    v.r.say(v.out("printf 'y\\ny\\n' | sudo timeout 300 ujust tgos-updates back 2>&1 | tail -4"))
    v.restart()
    v.runs("older", "after the way back")
    v.out(AN_UPDATER_THAT_STAYS)
    silent = []
    for n in range(1, v.rounds + 1):
        if not loaded_again(v, "good", n):
            break
        v.out("sudo systemctl stop rpm-ostreed.service")
        old, at = v.out(BOOT_ID), v.out("date +%s")
        v.ssh("sudo systemctl reboot --no-block", 60)
        seen = v.until_login()
        journal = f"sudo journalctl _BOOT_ID={old.replace('-', '')} -S @{at} -o short-monotonic --no-hostname --no-pager"
        locked = v.out(f"{journal} | grep -c 'It does not start: the PC shuts down'")
        shutdown = v.out(f"{journal} -u greenboot-set-rollback-trigger.service | cut -c1-400 | tail -20")
        start = v.out("sudo journalctl -b -u greenboot-healthcheck.service -o cat --no-pager | grep -E 'trigger|into the boot menu|GRUB kernel fallback' | cut -c1-400")
        v.r.check(seen == ["login"] and locked == "1" and "GRUB kernel fallback" not in start, f"round {n}: ostree was told not to write it into the boot menu ({locked}), and the next start was the "
                                                                                             f"version that works, which greenboot did not take for a way back ({seen})")
        if not ("is locked and will not be written into the boot menu" in shutdown or "was not written into the boot menu" in start):
            silent.append(n)
            v.r.say(f"--- round {n}, the whole end of that shutdown:\n" + v.out(f"{journal} | grep -E 'greenboot|tgos-failed-updates|uupd|finalize|journald|rpm-ostree' | cut -c1-300 | tail -80"))
        v.r.say(f"--- round {n}, greenboot's unit at the shutdown:\n{shutdown}\n--- greenboot's check at the next start:\n{start}")
        if not v.runs("older", f"round {n}"):
            break
    v.restart()
    v.runs("older", "after one more restart")
    v.r.check(not silent, f"in every round TGOS said what it did with greenboot's trigger (not in {silent})")


WHAT_THE_UPDATE_NOTICE_SAYS = """
import json, sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.dashboard import notice
said = notice.update_notice_for(json.load(open("/run/tgos/update-notice.json")))
print(said.body if said else "no notice")
"""


@case("13.1 KI-92 KI-351 KI-416", 50)
def a_failed_update_and_packages_of_ones_own(v: Edge):
    """The package cowsay, from Fedora, is added and is there after the restart. A second one, hello, still waits for the restart when an update comes that never finishes a start: after four tries the PC comes back by
    itself, with cowsay. hello was only in the version that was left, so TGOS names it, and the command that adds it again. The next daily update leaves the failed version out, and what waits alone. Then that version comes
    past TGOS's question, twice, and the PC is restarted while the updater still runs: TGOS removes it at the shutdown (D-036). In the first round it had taken the place of hello, which TGOS names again (KI-92); in the
    second nothing waited, so nothing is gone and nothing is named. After every round the version is on the list of those that updates skip, once. At last a good version comes, with both packages.
    What is there is asked of rpm, for what runs, and of rpm-ostree, for that and for what starts next."""
    both, listed = {"cowsay", "hello"}, "/var/lib/tgos/failed-updates.json"

    def entries() -> list[tuple[str, str]]:
        """rpm-ostree's list, what starts next first: + for one that waits for the restart, * for the one that runs, its version, the packages added to it; and ostree's own name of it."""
        by = {digest: name for name, digest in v.images.items()}
        try:
            return [(("+" if d["staged"] else "*" if d["booted"] else "") + " ".join([by.get(d.get("container-image-reference-digest"), str(d.get("version"))), *sorted({*d["requested-packages"]} & {*d["packages"]})]), d["id"])
                    for d in json.loads(v.answer("rpm-ostree status --json"))["deployments"]]
        except (ValueError, KeyError, TypeError) as exc:
            raise Failed(f"rpm-ostree's list cannot be read: {exc!r}") from exc

    def there() -> tuple[str, str, str]:
        """What starts next and what runs, by rpm-ostree, and which of the two packages rpm finds in what runs."""
        found, rpm = [x for x, _ in entries()], v.answer("rpm -q cowsay hello; echo end").split("\n")
        has, lacks = {p for p in both if any(re.fullmatch(rf"{p}-\d\S+", x) for x in rpm)}, {p for p in both if f"package {p} is not installed" in rpm}
        running = [x for x in found if x.startswith("*")]
        if len(running) != 1 or has | lacks != both:
            raise Failed(f"it cannot be told what runs, or which packages it has: {found}, {rpm}")
        return found[0], running[0], " ".join(sorted(has))

    def skipped() -> list[str]:
        """The versions on TGOS's list, each as often as it stands there."""
        said, by = v.answer(f"if sudo test -e {listed}; then sudo cat {listed}; else echo '{{}}'; fi"), {digest: name for name, digest in v.images.items()}
        try:
            return [by.get(e["digest"], e["digest"]) for key in ("entries", "offered") for e in json.loads(said).get(key, [])]
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise Failed(f"TGOS's list of versions to skip cannot be read ({exc!r}): {said[-600:]}") from exc

    def add(package: str) -> None:
        v.r.say(v.answer(f"sudo rpm-ostree install {package} 2>&1 | tail -3", 1800))

    def after_the_way_back(says: str, had: set[str], journal: str, *words: str) -> None:
        """HAD ran before and is all there, now and at the next start. Of the two packages TGOS names those that are not, each beside the command, and no other. It says one of WORDS of the version, and has it on its list once."""
        wrong = v.r.bad
        v.runs("older", says)
        starts, running, rpm = there()
        v.r.check(starts == f"*older {rpm}" and had <= {*rpm.split()}, f"{says}: what ran before has kept its packages ({', '.join(sorted(had))}): next {starts}; runs {running}; rpm finds {rpm or 'none'}")
        lines = v.answer(f"sudo journalctl {journal} -o cat --no-pager | grep -E 'did not finish starting on this PC|sudo rpm-ostree install NAME'").split("\n")
        of_it = [x for x in lines if v.images["hang"][:19] in x and "did not finish starting on this PC" in x]
        v.r.check(bool(of_it) and all(any(w in x for w in words) for x in of_it), f"{says}: TGOS says what it did with the version that failed: {of_it}")
        named, gone = {p for x in lines for p in re.findall(r"\bpackage ([\w.+-]+)(?=[:,])", x)}, both - {*rpm.split()}
        v.r.check(named == gone, f"{says}: gone: {', '.join(sorted(gone)) or 'nothing'}; TGOS names, with the command that adds it again: {', '.join(sorted(named)) or 'nothing'}" + "".join(f"\n    {x}" for x in lines if x not in of_it))
        v.r.check((skips := skipped()) == ["hang"], f"{says}: the version that failed is on the list of those that updates skip, once: {skips}")
        if v.r.bad > wrong:
            v.r.say("--- the list, rpm-ostree's status, and what TGOS, rpm-ostree and greenboot said:\n" + v.out(f"sudo cat {listed}; rpm-ostree status; sudo journalctl {journal} -o short-monotonic --no-hostname --no-pager "
                                                                                                                "| grep -E 'tgos-failed-updates|rpm-ostree|greenboot|uupd' | cut -c1-600 | tail -120"))

    def comes_again(says: str) -> str:
        """The daily update loads the failed version without TGOS's question before, and the PC is restarted while the updater is still at work. Returns where the journal tells of that shutdown."""
        v.out("sudo mkdir -p /run/systemd/system/uupd.service.d; printf '[Service]\\nExecStart=\\nExecStart=/bin/sh -c \"/usr/bin/uupd --hw-check=false --log-level=debug --json; exec /usr/bin/sleep 1500\"\\n"
              f"{DO_NOT_ASK}\\n' | sudo tee /run/systemd/system/uupd.service.d/90-lab.conf; sudo systemctl daemon-reload; sudo systemctl reset-failed uupd.service; sudo systemctl start --no-block uupd.service")
        for _ in range(180):
            if (loaded := entries()[0][0]).startswith("+hang"):
                break
            wait(5)
        state = v.answer("systemctl is-active uupd.service")
        if not v.r.check(loaded == "+hang cowsay hello" and state == "activating", f"{says}: the version that failed is loaded once more, with both packages, and the updater is still at work: {loaded}, {state}"):
            v.r.say(v.out("sudo journalctl -b -o cat --no-pager -u uupd.service | tail -40 | cut -c1-400"))
            raise Failed("without that version the round shows nothing")
        old, at = v.answer(BOOT_ID), v.answer("date +%s")
        v.ssh("sudo systemctl reboot --no-block", 60)
        seen = v.until_login()
        v.another_start(old)                               # the console can show its prompt again while the PC still shuts down
        v.r.check(seen == ["login"], f"{says}: the first start after it reaches the login: {seen}")
        return f"_BOOT_ID={old.replace('-', '')} -S @{at}"

    now, skips = there(), skipped()
    v.r.check(now == ("*older", "*older", "") and not skips, f"at first neither package is there, and updates skip nothing: {now}, {skips}")
    add("cowsay")
    v.restart()
    v.runs("older", "with a package")
    v.r.check((now := there()) == ("*older cowsay", "*older cowsay", "cowsay"), f"a package is added, and it is there after the restart: {now}")

    add("hello")
    v.r.check((now := there()) == ("+older cowsay hello", "*older cowsay", "cowsay"), f"a second one waits for the restart: {now}")
    v.update("hang")
    v.r.check((now := there()) == ("+hang cowsay hello", "*older cowsay", "cowsay"), f"the update is loaded in its place, and has both packages: {now}")
    v.ssh("sudo systemctl reboot --no-block", 60)
    seen = v.until_login()
    v.r.check(seen == ["stopped"] * 4 + ["login"], f"it stops at each of its four starts, and then the PC comes back by itself: {seen}")
    after_the_way_back("after the failed update", {"cowsay"}, "-b", "Updates will not load it again")
    said = v.answer(f"base64 -d <<<{base64.b64encode(WHAT_THE_UPDATE_NOTICE_SAYS.encode()).decode()} | python3 -I -")
    v.r.check("package hello" in said and "Make the change again" in said and "cowsay" not in said, f"the notice at the login names it too, and says what to do: {said}")

    add("hello")
    waits, now = entries()[0], there()
    v.r.check(now == ("+older cowsay hello", "*older cowsay", "cowsay"), f"added again with that command, it waits for the restart: {now}")
    v.update("hang", arrives=False, ends_well=True)
    said = v.out(LAST_ABOUT_AN_UPDATE)
    v.r.check(v.images["hang"][:19] in said and "did not finish starting on this PC" in said and "It was not loaded" in said, f"TGOS asked first, and left the version that failed out: {said}")
    v.r.check((still := entries()[0]) == waits, f"what waits for the restart is the very same as before the update: {waits}, {still}")
    v.r.check((skips := skipped()) == ["hang"], f"the version is on the list once: {skips}")

    removed = "It was removed again;", "It does not start: the PC shuts down"
    after_the_way_back("round 1", {"cowsay"}, comes_again("round 1"), *removed)
    add("hello")
    v.restart()
    v.runs("older", "with both packages")
    v.r.check((now := there()) == ("*older cowsay hello", "*older cowsay hello", "cowsay hello"), f"added once more and restarted at once, it is there: {now}")
    after_the_way_back("round 2", both, comes_again("round 2"), *removed)

    v.update("good")
    v.r.check((now := there()) == ("+good cowsay hello", "*older cowsay hello", "cowsay hello"), f"a good version is loaded, with both packages: {now}")
    for says in ("the good version starts", "and it stays"):
        v.restart()
        v.runs("good", says)
        v.r.check((now := there()) == ("*good cowsay hello", "*good cowsay hello", "cowsay hello"), f"{says}: both packages are in it: {now}")
    v.r.check((skips := skipped()) == ["hang"], f"updates still skip the version that failed, and no other: {skips}")
    v.verdict()


@case("2.6 11.1", 30, p0=True, before=True)
def an_old_version_takes_the_newest(v: Edge):
    """A PC with an old version whose clock says 2001 takes the newest one directly, with its own programs. Then an update that never starts, and one that works."""
    v.out("sudo systemctl disable --now chronyd.service; sync")
    v.off()
    v.start("-rtc base=2001-01-01T00:00:00")
    chip = v.out("cat /sys/class/rtc/rtc0/date")
    v.r.check(chip.startswith("2001"), f"the clock chip says {chip}, the system {v.out('date -u')}; {v.out('cat /usr/share/tgos/image-info.json')}")
    v.update("older")
    v.restart()
    v.runs("older", "straight to the newest, with the clock in 2001")
    v.out("sudo systemctl enable chronyd.service; sync")
    v.off()
    v.start()
    v.runs("older", "the right time again")
    v.verdict()
    v.r.say(v.out("systemctl --failed --no-legend; ls -la /var/lib/tgos; sudo ostree admin status"))
    v.update("hang")
    v.ssh("sudo systemctl reboot --no-block", 30)
    starts = v.until_login()
    v.r.check(starts.count("stopped") == 4, f"the next update stopped at each of its four starts ({starts})")
    v.runs("older", "after an update that never starts")
    v.update("good")
    v.restart()
    v.runs("good", "and the one after it")


@case("2.6 1.1", 20, p0=True, before=True)
def an_old_version_loads_one_that_hangs(v: Edge):
    """Up to 0.1.8 nothing counts starts that stop before greenboot's check (KI-10): the update starts again and again, until a person chooses the older version in the
    boot menu. Since 0.1.9 the PC goes back by itself after four such starts. The older version has to stay, and to take the next version."""
    version = v.out("grep ^OSTREE_VERSION= /usr/lib/os-release").strip()
    # not by the number: a developer build of the days before 0.1.9 calls itself 0.1.8 and counts
    counts = v.yes("test -e /usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf")
    v.update("hang")
    v.ssh("sudo systemctl reboot --no-block", 30)
    starts = v.until_login(choose_at=None if counts else 5)
    if counts:
        v.r.check(starts == ["stopped"] * 4 + ["login"], f"{version}: the update stops at each of its four starts, then the older version starts by itself ({starts})")
    else:
        v.r.check(starts == ["stopped"] * 5 + ["second entry chosen", "login"], f"{version}: the update starts five times in a row, then the older version is chosen ({starts})")
    v.runs("before", "back in the older version")
    v.restart()
    v.runs("before", "and it stays")
    v.update("older")
    v.restart()
    v.runs("older", "the next version arrives")
    v.verdict()


@case("2.9", 25)
def another_network_card_in_the_middle(v: Edge):
    """Two cards at one router, as a cable and Wi-Fi at home. The one in use goes at a third of the download, and does not come back."""
    conf = v.dir / "vm.conf"
    was = conf.read_text()
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    v.off()
    v.start(f"-netdev user,id=n1,net=10.0.2.0/24,host=10.0.2.2,dhcpstart=10.0.2.60,hostfwd=tcp:127.0.0.1:{port}-:22 "
            "-device virtio-net-pci,disable-legacy=on,iommu_platform=on,ats=on,netdev=n1")
    v.r.say("--- " + v.out("ip -br a; ip route"))
    v.serve("big")
    v.out("""sudo tee /run/lab-cut.sh >/dev/null <<'EOF'
c=$(ip -o route show default | head -1 | sed -E 's/.* dev ([^ ]+).*/\\1/'); f=/sys/class/net/$c/statistics/rx_bytes
a=$(cat $f); while [ $(( $(cat $f) - a )) -lt 350000000 ]; do sleep 0.01; done; nmcli dev disconnect $c; echo cut: $c after $(( $(cat $f) - a )) bytes
EOF
sudo systemd-run --unit=lab-cut bash /run/lab-cut.sh; sudo systemctl start --no-block uupd.service""")
    try:
        for _ in range(100):
            wait(3)
            if v.ssh("true", 15)[0]:
                break
        else:
            raise Failed("the first card never went")
        v.qmp("set_link", name="n0", up=False)
        begin = time.time()
        conf.write_text(re.sub(r"(?m)^SSH_PORT=.*$", f"SSH_PORT={port}", was))
        v.r.say("--- " + v.out("journalctl -b -u lab-cut -o cat --no-pager | grep cut:; ip -br a; ip route"))
        v.out("for i in $(seq 900); do case $(systemctl show -P ActiveState uupd.service) in activating|deactivating) sleep 2;; *) break;; esac; done", 2400)
        v.r.say(f"--- the update went on or ended {time.time() - begin:.0f} s after the change: {v.names()}; "
                + v.out("journalctl -b -u uupd.service --no-pager -o cat | grep -iE 'error|fail' | tail -3"))
        if "+big" not in v.names():
            v.update("big")
        v.restart()
        v.runs("big", "the update arrived over the other card")
    finally:
        v.cut()
        conf.write_text(was)


@case("2.10", 25, before=True)
def to_the_other_edition_with_an_update_pending(v: Edge):
    """The PC runs the NVIDIA edition, its next update is loaded, and `ujust tgos-updates desktop` asks for the desktop edition."""
    source, desktop = "/usr/lib/tgos/data/update-source.json", f"{REGISTRY}/tgos:edge-desktop"
    v.update("before-next")
    v.serve("older", desktop)
    v.r.say(v.out(f"""sudo jq '.desktop = "{REGISTRY}/tgos" | .tag = "edge-desktop"' {source} | sudo tee /run/lab-source.json >/dev/null
sudo chcon --reference={source} /run/lab-source.json; sudo mount --bind /run/lab-source.json {source}; printf 'y\\ny\\n' | sudo ujust tgos-updates desktop 2>&1 | tail -12""", 2000))
    v.restart()
    v.runs("older", "the desktop edition")
    m = v.names()
    v.r.check("before" in m.split(" | ") and "before-next" not in m, f"with the NVIDIA edition that ran to go back to ({m})")
    v.verdict()
    v.serve("good", desktop)
    v.r.say(v.out("sudo systemctl reset-failed uupd.service; sudo timeout 1800 systemctl start uupd.service; echo exit $?", 2000))
    v.restart()
    v.runs("good", "and its updates arrive")


@case("2.11 11.6", 30, p0=True)
def zombie_update(v: Edge):
    """An update, General mode, a package, the package goes again, the older version, and the update once more."""
    v.update("good")
    v.r.say(v.out("sudo tgos mode general; sudo rpm-ostree install cowsay 2>&1 | tail -1; sudo rpm-ostree uninstall cowsay 2>&1 | tail -1; "
                  "sudo rpm-ostree install cowsay 2>&1 | tail -1; sudo rpm-ostree cleanup -p 2>&1 | tail -1", 1800))
    v.restart()
    v.r.say(f"--- {v.names()}")
    now = v.names().split(" | ")[0].strip("*+")
    v.runs(now, "after the changes of mind")
    if now != "good":
        v.update("good")
        v.restart()
    v.runs("good", "the update runs")
    v.r.say(v.out("printf 'y\\ny\\n' | sudo timeout 300 ujust tgos-updates back 2>&1 | tail -4"))
    v.restart()
    v.runs("older", "taken back by hand")
    v.r.say(v.out("sudo bootc upgrade 2>&1 | tail -2", 1800))
    v.restart()
    v.runs("good", "loaded once more by hand")
    v.verdict()


@case("2.12", 15)
def sleep_with_a_loaded_update(v: Edge):
    v.update("good")
    for n in range(3):
        v.r.check(v.sleep(60), f"sleep {n + 1}: the kernel says that it slept")
    v.r.check("+good" in v.names(), f"after three sleeps the update is still loaded ({v.names()})")
    v.restart()
    v.runs("good", "and starts")


TRIGGER = "pkexec /usr/libexec/tgos/tgos-dashboard-trigger"          # what the dashboard's two buttons start
LAST_ABOUT_AN_UPDATE = "sudo journalctl -b -u uupd.service -o cat --no-pager | grep -E 'names version|the update loaded version' | tail -1 | cut -c1-700"      # what TGOS said when it looked at what the registry names


@case("13.2 KI-414 KI-415 D-373", 20)
def a_check_beside_a_loaded_update_and_a_sleep(v: Edge):
    """An update is loaded. The person at the screen has the PC checked, the next check is broken off in the middle, and one more is under way when the PC goes to sleep. The loaded update, GRUB's memory,
    the accounts and what runs stay as they were, and what the dashboard shows after the sleep was measured after it: neither the check from before the sleep nor the one that the sleep held up."""
    unit, shows = "tgos-status.service", "/run/tgos/status.json"
    # The hash of the file with which ostree keeps the loaded update, of those with the accounts, and what ostree and GRUB say
    state = "sudo sha256sum /run/ostree/staged-deployment /etc/passwd /etc/group /etc/shadow /etc/gshadow; sudo ostree admin status; sudo grub2-editenv - list; " + BOOT_ID

    def measured() -> int:
        """When the check began that the dashboard shows. One that failed leaves a new file too, without a verdict."""
        said = v.answer(f"jq -c '[.meta.generated_at, .meta.error, .verdict != null]' {shows}")
        if not (found := re.fullmatch(r'\[(\d+),"",true\]', said)):
            raise Failed(f"there is no check to show: {said}")
        return int(found[1])

    def clicks(what: str) -> None:
        """The dashboard's button "Check again"."""
        since = v.answer("date +%s")
        said = v.answer(program_of("tgos", f"{TRIGGER} status; echo ended-$?"))
        v.r.check("ended-0" in said.split() and since.isdigit() and measured() >= int(since), f"{what}, a check that the person at the screen asks for runs: {said}")

    def held() -> str:
        """The person asks for a check, and it stands still in its middle: a whole one can take a quarter of a second, so it is stopped as soon as it has the lock under which it measures. systemd's name of
        this one run."""
        said = v.answer(program_of("tgos", f"{TRIGGER} status", "--collect --unit=lab-asks") + f"; sudo bash -c 'while [ $SECONDS -lt 60 ]; do read -r p </sys/fs/cgroup/system.slice/{unit}/cgroup.procs && for f in /proc/$p/fd/*; do "
                        f"[ $f -ef /run/tgos/.status.json.lock ] && kill -STOP $p && sleep 0.5 && exec ps -o stat= -p $p; done; done' 2>/dev/null; systemctl show -P InvocationID {unit}").split()
        if len(said) != 2 or said[0][0] != "T" or not re.fullmatch("[0-9a-f]{32}", said[1]):
            raise Failed(f"no check stands still: {said}")
        return said[1]

    opens_by_itself(v, "tgos")
    v.restart()
    desktop_is_open(v)
    v.update("good")
    v.out("for i in $(seq 60); do case $(systemctl show -P ActiveState uupd.service) in inactive|failed) break;; *) sleep 1;; esac; done")
    before = v.answer(state)
    v.r.check(len(re.findall(r"^[0-9a-f]{64}  /", before, re.M)) == 5 and "(staged)" in before and bool(re.search(r"^boot_success=", before, re.M)) and bool(re.fullmatch(r"[0-9a-f-]{36}", before.split("\n")[-1])),
              "the loaded update, GRUB's memory and the accounts can be read" + f":\n{before}")
    clicks("beside the loaded update")
    v.r.check(v.answer(state) == before, "and changes nothing of the update, GRUB's memory and the accounts")

    was = v.answer(f"sha256sum {shows}")
    held()
    # pkexec runs as root, so the person's own systemd cannot end it and would wait for it
    now = v.answer(f"systemctl --user --no-block stop lab-asks.service; sleep 1; systemctl show -P ActiveState {unit}; sudo systemctl stop {unit}; systemctl show -P ActiveState {unit}").split()
    v.r.check(now in (["activating", "failed"], ["activating", "inactive"]) and v.answer(f"sha256sum {shows}") == was and v.answer(state) == before, f"one that is broken off in the middle leaves the check before it, and all of that: {now}")

    was = held()
    v.r.check(v.sleep(20), "the PC slept while a check was under way")
    woke = v.answer("sudo journalctl -k -b -o short-unix --no-pager | grep 'PM: suspend exit' | tail -1 | cut -d. -f1")
    now = v.answer(f"for i in $(seq 60); do [ \"$(systemctl show -P InvocationID {unit})\" != {was} ] && [ \"$(systemctl show -P ActiveState {unit})\" = inactive ] && break; sleep 2; done; "
                   f"systemctl show -P InvocationID {unit}; systemctl show -P ActiveState {unit}; systemctl show -P Result {unit}").split()
    v.r.check(len(now) == 3 and bool(re.fullmatch("[0-9a-f]{32}", now[0])) and now[0] != was and now[1:] == ["inactive", "success"], f"after it another check ran to its end, not the one that was held up: {now}, {was}")
    v.r.check(woke.isdigit() and (when := measured()) >= int(woke), f"and the dashboard shows one that began after the PC woke up: {when - int(woke) if woke.isdigit() else woke} s")
    v.r.check((now := v.answer(state)) == before, "the loaded update, GRUB's memory, the accounts and what runs are as before" + ("" if now == before else f":\n{before}\n---\n{now}"))
    clicks("after the sleep")
    v.restart()
    v.runs("good", "the update starts")
    v.verdict()


@case("2.13", 20)
def a_release_during_a_download(v: Edge):
    v.serve("big")
    v.out("sudo systemctl start --no-block uupd.service; sleep 6")
    v.serve("good")
    v.out("for i in $(seq 300); do [ \"$(systemctl show -P ActiveState uupd.service)\" = activating ] || break; sleep 3; done", 1000)
    v.r.say(f"--- a newer image came during the download: {v.names()}")
    v.update("good")
    v.restart()
    v.runs("good", "the newest release runs")


# As when somebody picks the entry of this number in the boot menu, for one start (lab/updates-back-test.sh, menu_once).
ONCE = """import glob, os, sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos import mode
name, = (os.path.basename(f)[:-5] for f in glob.glob("/boot/loader/entries/*.conf") if any(x.startswith("title ") and x.rstrip().endswith("(ostree:%s)" % sys.argv[1]) for x in open(f)))
where = mode.grubenv_path()
mode.write_grubenv(where, {**mode.read_grubenv(where), "next_entry": name})
print("for one start:", name)
"""


@case("13.1 KI-416 D-376", 30)
def two_installations_of_one_version(v: Edge):
    """One version is twice in the boot menu: as it was installed, and with a kernel parameter. A newer one comes first, and somebody has picked the older one as it was installed, for one start.
    While the question whether to keep it is on the screen, a package is loaded: the yes to that question changes nothing. The next question names the package, and the yes to it puts exactly the
    installation that runs first. ostree's list and the kernel's command line say which one that is. 0.1.10 took the other one, which comes before it in the menu.
    Before that, while the newer version runs, the two installations of the older one change places behind the question: that yes changes nothing either (E-737)."""
    def menu() -> list[str]:
        """ostree's own names of the installations, CHECKSUM.SERIAL, in the order of the boot menu. A loaded one comes first."""
        found = v.answer("sudo ostree admin status --json | jq -r '.deployments[] | \"\\(.checksum).\\(.serial)\"'").split()
        if len(found) < 2 or not all(re.fullmatch(r"[0-9a-f]{64}\.\d+", x) for x in found):
            raise Failed(f"ostree's list of the installations cannot be read: {found}")
        return found

    def runs() -> list[str]:
        """The installation that the kernel was started with, and whether with the lab's parameter."""
        return v.answer("sudo readlink -f /sysroot$(grep -o 'ostree=[^ ]*' /proc/cmdline | cut -d= -f2) | xargs basename; grep -o 'lab.way=1' /proc/cmdline || echo as-installed").split()

    def question() -> tuple[list[str], str]:
        """What the dashboard hands to root after a yes to the question of now, and what the question says is lost by it."""
        said = v.answer(f"{PROGRAM} status --json")
        back = json.loads(said).get("back", {}) if said.startswith("{") else {}
        if not back.get("possible"):
            raise Failed(f"there is no question to say yes to: {said[-600:]}")
        return [back[k] for k in ("digest", "checksum", "drop_checksum") if back.get(k)], back["missing"]

    def yes(to: list[str]) -> tuple[int, str]:
        return v.ssh(f"sudo {PROGRAM} back-now {' '.join(to)}")

    kept = "sudo cat /var/lib/tgos/failed-updates.json 2>&1; sudo grub2-editenv - list"
    v.r.say(v.out("sudo rpm-ostree kargs --append=lab.way=1 2>&1 | tail -1", 1800))
    v.restart()
    changed, plain = menu()[:2]
    v.r.check(changed != plain and changed[:64] == plain[:64] and runs() == [changed, "lab.way=1"], f"one version is there twice, and the one with the parameter runs: {changed}, {plain}")
    v.r.say(v.out("sudo ostree admin pin 1"))
    v.update("good")
    v.restart()
    v.runs("good", "a newer version")
    newer = menu()[0]

    old, _ = question()
    v.r.check(old[1:] == [changed], f"the question is about the one of the two that comes first: {old}")
    v.r.say(v.out("sudo ostree admin set-default 2 2>&1 && sudo ostree admin set-default 1 2>&1"))
    v.r.check(menu() == [newer, plain, changed], f"the two installations of the older version have changed places while the question is on the screen: {v.names()}")
    before = v.answer(kept)
    code, said = yes(old)
    v.r.check(code == 1 and "changed since the question" in said and menu() == [newer, plain, changed] and v.answer(kept) == before, f"the yes to that question starts neither of them: exit {code}, {said}")
    v.r.say(v.out("sudo ostree admin set-default 2 2>&1 && sudo ostree admin set-default 1 2>&1"))
    v.r.check(menu() == [newer, changed, plain] and question()[0] == old, f"they are back in their places, and the question is the same as at first: {v.names()}")

    v.r.say(v.out(f"echo {base64.b64encode(ONCE.encode()).decode()} | base64 -d | sudo python3 -I - 2"))
    v.restart()
    v.r.check(menu()[:3] == [newer, changed, plain] and runs() == [plain, "as-installed"], f"the older version as it was installed runs, and in the menu its other installation comes before it: {v.names()}")

    old, _ = question()
    v.r.say(v.out("sudo rpm-ostree install cowsay 2>&1 | tail -3", 1800))
    loaded, before = menu(), v.answer(kept)
    v.r.check(loaded[1:4] == [newer, changed, plain] and "+" in v.names(), f"a package is loaded while the question is on the screen: {v.names()}")
    code, said = yes(old)
    v.r.check(code == 1 and "changed since the question" in said and menu() == loaded and v.answer(kept) == before, f"the yes to that question changes neither the menu nor the list of versions to skip: exit {code}, {said}")
    new, missing = question()
    v.r.check(new != old and "package cowsay" in missing, f"the next question names the package: {missing}")
    code, said = yes(new)
    v.r.check(code == 0 and menu()[:3] == [plain, newer, changed], f"the yes to it puts the installation that runs first, and what was loaded is gone: exit {code}, {v.names()}, {said}")
    v.restart()
    v.r.check(menu()[0] == plain and runs() == [plain, "as-installed"], f"exactly that one starts from then on: {runs()}")
    v.runs("older", "after the restart")
    v.update("good", arrives=False, ends_well=True)
    said = v.out(LAST_ABOUT_AN_UPDATE)
    v.r.check("which was left with `ujust tgos-updates back`" in said and "It was not loaded" in said, f"because it was left, and TGOS says so: {said}")
    v.verdict()


@case("KI-286", 10)
def a_restart_past_a_lock(v: Edge):
    """What the restart tests on a real PC (lab/suite/physical_restarts.py) do when a program holds a lock against restarts: root may not ignore the lock anymore (UPower 1.91.6),
    so they ask systemd for the restart itself."""
    old = v.out(BOOT_ID)
    v.out("sudo systemd-run --quiet --unit=lab-lock --property=RemainAfterExit=yes systemd-inhibit --what=shutdown --mode=block --who=lab --why='the case' sleep 3600; sleep 2")
    v.r.check("lab" in v.out("systemd-inhibit --list --no-pager | grep shutdown"), "a program holds a lock against restarts")
    # As a service without a terminal, like the tests: nobody can be asked for a password there.
    asks = "sudo systemd-run --quiet --wait --pipe --collect --setenv=SYSTEMCTL_SKIP_AUTO_SOFT_REBOOT=1 --setenv=SYSTEMCTL_SKIP_AUTO_KEXEC=1 {} 2>&1"
    for command, words in (("systemctl reboot", "inhibit"), ("systemctl reboot --check-inhibitors=no", "polkit")):
        rc, said = v.ssh(asks.format(command), 60)
        if not v.r.check(rc != 0 and words in said and v.out("sleep 5; " + BOOT_ID) == old, f"`{command}` as root is refused ({rc}): {said[-300:]}"):
            return                                             # that restart may be under way, and what follows would not say which one it saw
    v.console_from = v.console_length()
    rc, said = v.ssh(asks.format("systemctl start --no-block --job-mode=replace-irreversibly reboot.target"), 60)
    v.r.say(f"--- `systemctl start reboot.target` ended with {rc}: {said[-300:]}")
    v.another_start(old)
    v.r.check(v.out(BOOT_ID) != old, "`systemctl start --job-mode=replace-irreversibly reboot.target` restarts the PC all the same")
    v.r.check("reboot: Restarting system" in v.console(200000), "it was a full restart, by the kernel")


# --- 3: hardware ----------------------------------------------------------------------------------------------------------------------

def disk(v: Edge, name: str, size: str) -> Path:
    path = v.dir / f"edge-{name}.qcow2"
    path.unlink(missing_ok=True)
    run("qemu-img", "create", "-q", "-f", "qcow2", path, size, check=True)
    return path


@case("3.4", 15, p0=True)
def the_game_drive_goes(v: Edge):
    v.off()
    d = disk(v, "games", "2G")
    port = (f"-device pcie-root-port,id=rp1,chassis=9,slot=9 -drive file={d},if=none,id=games,format=qcow2 "
            "-device virtio-blk-pci,drive=games,id=gdev,bus=rp1,serial=labgames")
    v.start(port)
    v.r.say(v.out("d=/dev/disk/by-id/virtio-labgames; sudo mkfs.ext4 -q $d; sudo mkdir -p /var/mnt/games; "
                  "echo \"LABEL=games /var/mnt/games ext4 nofail,x-systemd.device-timeout=10 0 0\" | sudo tee -a /etc/fstab; sudo e2label $d games; "
                  "sudo mount /var/mnt/games; sudo systemd-run --unit=lab-use bash -c 'while :; do date >>/var/mnt/games/x; sync; sleep 0.2; done'; sleep 3"))
    v.qmp("device_del", id="gdev")
    wait(20)
    v.r.check(v.ssh("timeout 20 ls / >/dev/null && systemctl is-active -q tgos-protected-hardening.service", 60)[0] == 0, "the system goes on without the drive")
    v.verdict()
    v.off()
    v.start()
    v.runs("older", "a start without the drive")
    v.verdict()
    d.unlink()


@case("3.6", 25)
def the_cloned_disk_is_connected_too(v: Edge):
    """Both disks have the same UUIDs everywhere, so nothing in the system can tell them apart: shown is which one each part comes from (KI-231)."""
    def parts(what: str) -> list[str]:
        disks = v.out("for d in /sysroot /boot; do lsblk -no PKNAME $(findmnt -no SOURCE $d | cut -d[ -f1) | head -1; done").split()
        v.r.say(f"{what}: the system is on {disks[0]}, /boot on {disks[1]}" if len(disks) == 2 else f"{what}: lsblk names {disks}")
        return disks

    v.off()
    clone = v.dir / "edge-clone.qcow2"
    shutil.copyfile(v.dir / "disk.qcow2", clone)
    v.start(f"-drive file={clone},if=none,id=clone,format=qcow2 -device virtio-blk-pci,drive=clone,bootindex=9")
    v.r.say(v.out("lsblk -o NAME,SIZE,MOUNTPOINTS"))
    parts("start 1")
    v.runs("older", "a start with both disks")
    for n in range(2, 7):
        v.restart()
        parts(f"start {n}")
    v.update("good")
    v.restart()
    parts("the start after the update")
    v.runs("good", "an update with both disks")
    v.off()
    clone.unlink()
    v.start()
    v.runs("good", "and without the clone")


def new_tpm(v: Edge) -> None:
    run("swtpm_setup", "--tpm2", "--tpmstate", v.dir / "tpm", "--config", LAB / "swtpm-ca/swtpm_setup.conf", "--create-ek-cert", "--create-platform-cert",
        "--lock-nvram", "--pcr-banks", "sha1,sha256", "--overwrite", check=True)


@case("3.7 6.3", 10)
def another_tpm(v: Edge):
    """As after a new board: the TPM is another one."""
    before = v.out("sudo tgos status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)[\"verdict\"][\"state\"])'")
    v.off()
    new_tpm(v)
    v.start()
    v.r.say(f"--- before: {before}")
    v.runs("older", "a start with another TPM")
    v.verdict()


@case("3.8 3.11", 25)
def the_memory_changes(v: Edge):
    """An update is loaded with the usual memory and started with 3 GB, without swap."""
    v.update("good")
    conf = v.dir / "vm.conf"
    was = conf.read_text()
    v.off()
    try:
        conf.write_text(re.sub(r"(?m)^MEM=.*$", "MEM=3072", was))
        v.start()
        v.runs("good", "the update starts with 3 GB")
        v.r.say(v.out("sudo swapoff -a; free -m | head -2"))
        v.verdict()
        v.update("big")
        v.restart()
        v.runs("big", "and loads the next one without swap")
        v.off()
    finally:
        conf.write_text(was)
    v.start()
    v.runs("big", "the old memory again")


@case("3.9", 20)
def a_disk_with_read_errors(v: Edge):
    """4,000 sectors of the system's own partition cannot be read once each, spread by chance: a read that is tried again succeeds."""
    v.off()
    bad = v.dir / "edge-errors.conf"
    sectors = sorted(v.rng.sample(range(3 << 21, 40 << 21), 4000))              # behind the EFI partition and /boot
    bad.write_text("".join(f'[inject-error]\nevent = "none"\niotype = "read"\nerrno = "5"\nonce = "on"\nsector = "{n}"\n\n' for n in sectors))
    v.start(wait=False, LAB_DISK_ERRORS=str(bad))
    try:
        v.up()
    except Failed as exc:
        v.r.say(f"--- {exc}")
    errors = v.out("sudo journalctl -k -b --no-pager | grep -c 'I/O error, dev'")
    v.r.check(errors.isdigit() and int(errors) > 0, f"the kernel saw read errors: {errors or 'the PC did not start'}")
    rc, text = v.ssh("sudo tgos status")
    v.r.check(rc == MET_IN_A_VM, f"tgos status with a disk that fails: exit {rc}" + ("" if rc == MET_IN_A_VM else f"\n{text[-1500:]}"))
    # Nobody has logged in at the screen, so the last step to the desktop is a stand-in.
    said = v.out("d=$(mktemp -d); printf '#!/bin/bash\nprintf \"%%s\\n\" \"$@\" >>%s/sent\n' $d >$d/notify-send; chmod +x $d/notify-send; PATH=$d:$PATH /usr/libexec/tgos/tgos-disk-health errors; tail -n 2 $d/sent; rm -r $d")
    v.r.check(bool(re.search(r"^The disk .*couldn't read some of its data$", said, re.M)), f"the person is told of the disk (KI-425):\n{said}")
    v.r.say(v.out("sudo btrfs device stats /sysroot; sudo btrfs scrub start -B /var 2>&1 | tail -9; "
                  "for u in $(systemctl --failed --no-legend --plain | cut -d' ' -f1); do echo \"--- $u\"; sudo journalctl -b -u $u -o cat --no-pager | tail -20; done"))
    v.cut()
    bad.unlink()
    v.start()
    v.runs("older", "the next start, without errors")
    v.verdict()


@case("3.10", 10)
def a_usb_hub_goes(v: Edge):
    """Keyboard, mouse, sound and a stick behind one USB hub, which goes while the stick is written to."""
    v.off()
    stick = disk(v, "stick", "256M")
    v.start("-device qemu-xhci,id=xhci -device usb-hub,id=hub,bus=xhci.0,port=1 -device usb-kbd,bus=xhci.0,port=1.1 -device usb-mouse,bus=xhci.0,port=1.2 "
            "-audiodev none,id=snd -device usb-audio,audiodev=snd,bus=xhci.0,port=1.3 "
            f"-drive file={stick},if=none,id=stick,format=qcow2 -device usb-storage,drive=stick,bus=xhci.0,port=1.4")
    count = "ls /sys/bus/usb/devices | grep -c '^[0-9]*-1[.][1-4]$'"
    v.r.check(v.out(count) == "4", "keyboard, mouse, sound and a stick are there")
    v.r.say(v.out("d=$(ls /dev/disk/by-id/usb-*0:0 | head -1); sudo mkfs.vfat $d; sudo mkdir -p /var/mnt/stick; sudo mount $d /var/mnt/stick; "
                  "sudo systemd-run --unit=lab-use bash -c 'while :; do date >>/var/mnt/stick/x; sync; sleep 0.2; done'; sleep 3; cat /proc/asound/cards"))
    v.qmp("device_del", id="hub")
    wait(20)
    v.r.check(v.out(count) == "0", "all four are gone")
    v.r.check(v.ssh("timeout 20 ls / >/dev/null && systemctl is-active -q tgos-protected-hardening.service", 60)[0] == 0, "the system goes on without them")
    v.r.say(v.out("systemctl --failed --no-legend"))
    v.verdict()
    v.off()
    v.start()
    v.runs("older", "a start without the hub")
    stick.unlink()


@case("3.12", 10)
def twelve_more_disks(v: Edge):
    v.off()
    disks = [disk(v, f"more-{n}", "64M") for n in range(12)]
    v.start(" ".join(f"-drive file={d},if=none,id=m{n},format=qcow2 -device virtio-blk-pci,drive=m{n}" for n, d in enumerate(disks)))
    v.r.say(f"--- {v.out('lsblk -dno NAME | wc -l')} disks")
    v.runs("older", "a start with twelve more disks")
    v.verdict()
    v.off()
    for d in disks:
        d.unlink()


# --- 5: the desktop, as far as it needs no screen ------------------------------------------------------------------------------------

@case("5.4", 20)
def another_language(v: Edge):
    """German writes numbers with a comma, and Turkish has two letters i, which programs that change the case of a text trip over."""
    for lang in ("de_DE.UTF-8", "tr_TR.UTF-8"):
        v.out(f"sudo localectl set-locale LANG={lang}")
        v.restart()
        now = v.out("sudo systemctl show-environment | grep ^LANG=")
        v.r.check(now == f"LANG={lang}", f"the system's language: {now}")
        v.runs("older", f"a start in {lang}")
        v.verdict()
        v.r.say(v.out(f"LANG={lang} tgos --version; LANG={lang} {PROGRAM} status --json | head -c 300; systemctl --failed --no-legend"))


PADS = """import fcntl, os, struct, time
def pad():
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    for bit, codes in ((0x40045564, (1, 3)), (0x40045565, (304, 305, 307, 308, 315)), (0x40045567, (0, 1))):
        for c in codes: fcntl.ioctl(fd, bit, c)
    for axis in (0, 1): fcntl.ioctl(fd, 0x401c5504, struct.pack("<Hxx6i", axis, 0, -32768, 32767, 16, 128, 0))
    fcntl.ioctl(fd, 0x405c5503, struct.pack("<4H80sI", 3, 0x45e, 0x28e, 0x114, b"Lab twin pad", 0))
    fcntl.ioctl(fd, 0x5501)
    return fd
pads = [pad(), pad()]
while True:
    for value in (1, 0):
        os.write(pads[0], struct.pack("<qqHHi", 0, 0, 1, 304, value) + struct.pack("<qqHHi", 0, 0, 0, 0, 0))
        time.sleep(0.5)
"""


OPENS = ("for i in $(seq 180); do [ -n \"$(pgrep -u {0} -f {1})\" ] && break; sleep 1; done; sleep 20; "
         "[ -n \"$(pgrep -u {0} -f '^/usr/bin/kwin_wayland')\" ] && [ -n \"$(pgrep -u {0} -f {1})\" ]")


FLUSHED = "/run/systemd/journal/flushed"                    # systemd's own note that the journal of this start has moved to the disk


def nothing_free_at_the_login(v: Edge) -> None:
    """The next start has a full disk, and the login screen comes up when not one block is free. Says what took long: most of these starts are up in 25 seconds, a few needed two minutes more."""
    rest = "for n in 1 2 3; do sudo dd if=/dev/urandom of=/var/tgos-lab-full-{0}$n bs=4k status=none; sync; done"
    v.fill("/var", 0)
    v.out(rest.format("a"))
    began = time.time()
    v.restart()                                            # which gives a few MB back
    up = time.time()
    v.out("sudo systemctl stop plasmalogin.service; d=/var/lib/systemd/coredump; mountpoint -q $d || "       # a core needs room too
          "sudo mount -t tmpfs -o size=1g,mode=0755,rootcontext=$(stat -c %C $d) tmpfs $d")
    stopped = time.time()
    v.out(f"sleep 5; {rest.format('b')}; sudo systemctl start plasmalogin.service")
    free = v.out("df --output=avail -B1 /var | tail -1")
    v.r.check(free.isdigit() and int(free) < 1 << 20, f"free on /var while the screen comes up: {free} bytes")
    v.r.say(f"the restart took {up - began:.0f} s, the end of the first login screen {stopped - up:.0f} s, filling the disk and the start of the second {time.time() - stopped:.0f} s")
    v.r.check(v.ssh(f"test -e {FLUSHED}")[0] == 1 and "stays in memory" in v.out("journalctl -b -o cat -u systemd-journal-flush.service"),
              "the journal of this start stays in memory, and it says so (KI-235)")
    if time.time() - began > 90 * SLOWER:
        v.r.say(v.out("systemd-analyze; systemd-analyze blame --no-pager | head -12; systemctl --failed --no-legend --plain; systemctl list-jobs --no-pager; "
                      "echo '--- what waited or gave up'; sudo journalctl -b -o short-monotonic --no-hostname --no-pager | "
                      "grep -iE 'timed out|timeout|SIGKILL|SIGABRT|watchdog|no space|failed|dumped' | grep -vE 'resolve group|parse ACL|insert module|clocksource' | head -60; "
                      "echo '--- the journal service, every three seconds'; sudo cat /run/lab-journald.txt"))


# Where a program was ended for a mapped file that had no room: which file, and where in it. From the notes of its core: NT_SIGINFO has the address, NT_FILE the files.
MAPPED_FILE = r"""
import glob, os, struct
from compression import zstd
for path in sorted(glob.glob("/var/lib/systemd/coredump/core.*"), key=os.path.getmtime)[:6]:
    core = (zstd.open if path.endswith(".zst") else open)(path, "rb").read()
    at, size, count = *struct.unpack_from("<Q", core, 32), *struct.unpack_from("<HH", core, 54)
    notes = {}
    for n in range(count):
        kind, _, start, _, _, length = struct.unpack_from("<IIQQQQ", core, at + n * size)
        end = start + length
        while kind == 4 and start < end:
            name, desc, note = struct.unpack_from("<III", core, start)
            start += 12 + (name + 3 & ~3)
            notes.setdefault(note, core[start:start + desc])
            start += desc + 3 & ~3
    signal, _, code = struct.unpack_from("<iii", notes[0x53494749])
    address, = struct.unpack_from("<Q", notes[0x53494749], 16)
    files, page = struct.unpack_from("<QQ", notes[0x46494C45])
    names = notes[0x46494C45][16 + 24 * files:].split(b"\0")
    for n in range(files):
        low, high, offset = struct.unpack_from("<QQQ", notes[0x46494C45], 16 + 24 * n)
        if low <= address < high:
            print(os.path.basename(path), "signal", signal, "code", code, "in", names[n].decode(), "at byte", offset * page + address - low)
            break
    else:
        print(os.path.basename(path), "signal", signal, "code", code, "address", hex(address), "in no mapped file")
"""


def why_no_login_screen(v: Edge) -> None:
    v.r.say("--- the files that had no room\n" + v.out(f"echo {base64.b64encode(MAPPED_FILE.encode()).decode()} | base64 -d | sudo python3 -I - 2>&1 | tail -12; "
                                                       "sudo coredumpctl info --no-pager COREDUMP_COMM=plasma-login-gr 2>&1 | grep -v '^ *Module ' | cut -c1-220 | tail -75"))
    v.r.say(v.out("systemctl status plasmalogin.service --no-pager -l | head -40; echo '--- what waits in the kernel'; ps -eo pid,etimes,stat,wchan:30,args | awk '$3 ~ /^D/'; "
                  "for p in $(pidof systemd-journald) $(ps -eo pid,stat | awk '$2 ~ /^D/ {print $1}'); do echo \"$p $(cat /proc/$p/comm)\"; sudo cat /proc/$p/stack; done; ps -o pid,etimes,stat,wchan:30,args -u plasmalogin; coredumpctl --no-pager --no-legend 2>&1 | tail -8; "
                  "sudo ls -la /var/lib/plasmalogin /var/lib/plasmalogin/.cache; sudo lsattr /var/lib/plasmalogin/.cache; "
                  "echo '--- its journal'; sudo journalctl -b -o short-monotonic --no-hostname --no-pager _UID=$(id -u plasmalogin) + _SYSTEMD_UNIT=plasmalogin.service | tail -90"))


# In some starts with a full disk systemd-journal-flush.service waits for its whole limit of 90 seconds (E-424): what the journal service does in that time.
JOURNALD_BOX = r"""
for n in $(seq 45); do
  p=$(pidof systemd-journald)
  {
    echo "== at $(cut -d' ' -f1 /proc/uptime) s: journald $p, $(awk '{print "state " $3 ", " $14 " ticks user, " $15 " kernel"}' /proc/$p/stat), flush: $(systemctl show -P ActiveState systemd-journal-flush), free: $(df --output=avail -B1 /var | tail -1)"
    cat /proc/$p/stack
    ls -l /proc/$p/fd | grep -o '/[^ ]*journal.*'
    for q in $(ps -eo pid,stat | awk '$2 ~ /^D/ {print $1}'); do [ "$q" = "$p" ] || { echo "also waits: $q $(cat /proc/$q/comm)"; cat /proc/$q/stack; }; done
  } >>/run/lab-journald.txt 2>&1
  sleep 3
done
"""


@case("5.8 KI-229", 25)
def the_login_screen_on_a_full_disk(v: Edge):
    """KI-229 again and again: --rounds full disks before the login screen, each after a start with room. The audit records go to the journal too in every other round."""
    screen = OPENS.format("plasmalogin", "plasma-login-greeter")
    v.out("sudo systemctl unmask plasmalogin.service")
    unit = ("[Unit]\nDefaultDependencies=no\nAfter=systemd-journald.service\n[Service]\nExecStart=/usr/bin/bash /etc/lab-journald-box.sh\n[Install]\nWantedBy=sysinit.target\n")
    for name, text in (("/etc/lab-journald-box.sh", JOURNALD_BOX), ("/etc/systemd/system/lab-journald-box.service", unit)):
        v.out(f"echo {base64.b64encode(text.encode()).decode()} | base64 -d | sudo tee {name} >/dev/null")
    v.out("sudo restorecon -R /etc/lab-journald-box.sh /etc/systemd; sudo systemctl daemon-reload; sudo systemctl enable lab-journald-box.service")
    for n in range(1, v.rounds + 1):
        v.out(f"sudo systemctl {'enable' if n % 2 else 'disable'} systemd-journald-audit.socket")
        v.restart()
        v.r.check(v.ssh(f"test -e {FLUSHED}")[0] == 0, f"round {n}: with room the journal goes to the disk")
        v.r.check(v.ssh(screen)[0] == 0, f"round {n}: with room the login screen opens")
        nothing_free_at_the_login(v)
        v.r.check(opened := v.ssh(screen)[0] == 0, f"round {n}: with no free block the login screen opens")
        if not opened:
            why_no_login_screen(v)
        v.empty("/var")
    v.r.check(v.ssh(f"sudo systemctl start systemd-journal-flush.service && test -e {FLUSHED} && sudo journalctl -D /var/log/journal -b -k -o cat | grep -q 'Linux version'")[0] == 0,
              "with room again, the command that the journal names brings the log of this whole start to the disk")


@case("5.8", 15)
def the_desktop_on_a_full_disk(v: Edge):
    """KI-229 on a whole PC, with SELinux: not one block is free when it starts. First its login screen, then the desktop of a person who is
    logged in by plasmalogin itself. (lab/cloud/install-disk.sh switches plasmalogin off.)"""
    screen, desktop = OPENS.format("plasmalogin", "plasma-login-greeter"), OPENS.format("tgos", "/usr/bin/plasmashell")

    def none_refused(what: str) -> None:
        refused = refused_by_selinux(v)
        v.r.check(not re.search(r'comm="(chattr|lsattr|tgos-desktop[^"]*)"|plasmalogin/\.cache', refused), f"SELinux refused none of {what}; what it refused in this start:\n{refused or 'nothing'}")

    v.out("sudo systemctl enable systemd-journald-audit.socket")       # the journal keeps the audit records too, in memory when the disk is full
    v.out("sudo systemctl unmask plasmalogin.service")
    v.restart()
    v.r.check(v.ssh(screen)[0] == 0, "with room the login screen opens")
    nothing_free_at_the_login(v)
    v.r.check(opened := v.ssh(screen)[0] == 0, "with no free block the login screen opens")
    if not opened:
        why_no_login_screen(v)
    v.r.say(v.out("sudo getenforce; sudo lsattr -d /var/lib/plasmalogin/.cache"))
    none_refused("the login screen's steps")
    v.empty("/var")
    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh(desktop)[0] == 0, "with room the desktop opens")
    nothing_free_at_the_login(v)
    v.r.check(v.ssh(desktop)[0] == 0, "with no free block the desktop opens")
    v.r.say(v.out("lsattr -d ~/.cache; coredumpctl --no-pager --no-legend 2>&1 | tail -5"))
    none_refused("the desktop's steps")
    v.empty("/var")
    v.restart()
    v.runs("older", "with room again")
    v.verdict()


class Slowly(http.server.SimpleHTTPRequestHandler):
    """A folder, at a megabyte a second for all its readers together."""
    turn = threading.Lock()

    def copyfile(self, source, outputfile):
        while part := source.read(65536):
            with self.turn:
                time.sleep(len(part) / (1 << 20))
            outputfile.write(part)

    def log_message(self, *args):
        pass


@case("5.7", 15)
def sleep_while_a_flatpak_is_installed(v: Edge):
    """A Flatpak of 40 MB made here, from a slow repository on this machine; the PC sleeps after a few seconds of the download."""
    v.out("mkdir -p /var/tmp/lab-fp/pak/files /var/tmp/lab-fp/pak/usr && cd /var/tmp/lab-fp && printf '[Runtime]\nname=org.example.Slow\n' >pak/metadata && "
          "for i in $(seq 40); do head -c 1M /dev/urandom >pak/usr/$i; done; (cd pak/usr && sha256sum [0-9]* >sums); "
          "flatpak build-export --runtime --disable-sandbox repo pak master && flatpak build-update-repo repo", 300)
    packed = base64.b64decode(v.out("tar -C /var/tmp/lab-fp/repo -c . | base64 -w0", 300))
    ref, there = "runtime/org.example.Slow/$(uname -m)/master", "flatpak info org.example.Slow//master >/dev/null"
    whole = "cd \"$(flatpak info --show-location org.example.Slow//master)/files\" && sha256sum -c --quiet sums"
    with tempfile.TemporaryDirectory() as folder:
        with tarfile.open(fileobj=io.BytesIO(packed)) as t:
            t.extractall(folder, filter="data")
        with a_web_server(functools.partial(Slowly, directory=folder)) as shop:
            v.out(f"sudo flatpak remote-add --system --no-gpg-verify lab http://10.0.2.2:{shop.server_port}")
            v.out(f"sudo systemd-run --unit=lab-flatpak --property=RemainAfterExit=yes flatpak install --system -y --noninteractive lab {ref}")
            wait(8)
            v.r.check(v.out("systemctl show -P SubState lab-flatpak") == "running", "the download runs when the PC goes to sleep")
            v.r.check(v.sleep(30), "the PC slept while the Flatpak came")
            v.r.say(v.out("for i in $(seq 600); do [ \"$(systemctl show -P SubState lab-flatpak)\" = running ] || break; sleep 1; done; "
                          "systemctl show -P Result lab-flatpak; journalctl -b -u lab-flatpak -o cat --no-pager | tail -4", 900))
            came = v.ssh(there)[0] == 0
            v.r.check(not came or v.ssh(whole)[0] == 0, f"after the sleep the Flatpak is {'there with every file' if came else 'not there at all'}")
            if not came:
                v.r.say(v.out(f"sudo flatpak install --system -y --noninteractive lab {ref} 2>&1 | tail -2", 900))
                v.r.check(v.ssh(whole)[0] == 0, "the next try brings it with every file")
            v.r.check(v.ssh("sudo flatpak repair --system --dry-run")[0] == 0, "Flatpak finds nothing to repair")
            shop.shutdown()
    v.restart()
    v.runs("older", "an ordinary start after it")
    v.verdict()


@case("5.11", 5)
def two_controllers_with_the_same_ids(v: Edge):
    """Made-up controllers with the same name and numbers, without a serial number. The first one's button is pressed again and again."""
    v.out(f"sudo modprobe uinput; echo {base64.b64encode(PADS.encode()).decode()} | base64 -d | sudo tee /var/lab-pads.py >/dev/null; "
          "sudo systemd-run --unit=lab-pads python3 /var/lab-pads.py; sleep 5")
    nodes = v.out("grep -l 'Lab twin pad' /sys/class/input/event*/device/name | cut -d/ -f5").split()
    v.r.check(len(nodes) == 2, f"two controllers: {' '.join(nodes)}")
    pressed = []
    for n in nodes:
        info = v.out(f"udevadm info /dev/input/{n}")
        v.r.check("ID_INPUT_JOYSTICK=1" in info and ":uaccess:" in info, f"{n} is a controller that the person at the screen may read")
        pressed.append(v.out(f"sudo timeout 5 head -c 24 /dev/input/{n} | wc -c"))
    v.r.check(sorted(pressed) == ["0", "24"], f"only one of the two reports the button ({' and '.join(pressed)} bytes)")
    v.verdict()


# Made-up devices for KI-570 to KI-572: a name, the bus (3 is USB, 5 Bluetooth), the maker's and the model's number, the keys and buttons, and the sticks, wheels or pedals.
KEYS = list(range(1, 84))
TYPING = {"Lab Elite 2": (5, 0x45e, 0xb22, [*KEYS, 304, 305, 307, 308, 310, 311, 314, 315, 316, 317, 318], [0, 1, 2, 5, 9, 10, 16, 17], True),
          "Lab pedals": (3, 0x1209, 0x7a57, [], [0, 1, 2], True), "Lab handbrake": (3, 0x1209, 0x7a58, [], [0], True),
          "Lab Elite 2 without buttons": (5, 0x45e, 0xb22, KEYS, [], False), "Lab keyboard": (3, 0x1209, 0x7a59, KEYS, [], False),
          "Lab keyboard with a knob": (3, 0x1209, 0x7a5a, KEYS, [32], False)}
TYPING_DEVICES = """import fcntl, os, struct, time
def comes(name, bus, maker, model, keys, axes):
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    for kind, codes, bit in ((1, keys, 0x40045565), (3, axes, 0x40045567)):
        if codes: fcntl.ioctl(fd, 0x40045564, kind)
        for c in codes: fcntl.ioctl(fd, bit, c)
    for axis in axes: fcntl.ioctl(fd, 0x401c5504, struct.pack("<Hxx6i", axis, 0, 0, 1023, 0, 0, 0))
    fcntl.ioctl(fd, 0x405c5503, struct.pack("<4H80sI", bus, maker, model, 0x522, name.encode(), 0))
    fcntl.ioctl(fd, 0x5501)
    return fd
held = [comes(name, *what[:5]) for name, what in DEVICES.items()]
time.sleep(100000)
"""


@case("KI-570", 8)
def controllers_that_also_type(v: Edge):
    """Made-up devices with the numbers and buttons of an Xbox Elite Series 2, of pedals and of a handbrake without a button: a program of the person at the screen may read them, as every game has to. It may read no
    keyboard, also none that gives itself the controller's number. Then `gamemoderun` with a setting in front of the game, as Steam's launch options have it."""
    made = base64.b64encode(f"DEVICES = {TYPING!r}\n{TYPING_DEVICES}".encode()).decode()
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")
    v.out(f"sudo modprobe uinput; echo {made} | base64 -d | sudo tee /var/lab-typing.py >/dev/null; sudo systemd-run --unit=lab-typing python3 /var/lab-typing.py; sleep 5; sudo udevadm settle")
    asks = """import glob
for path in glob.glob("/sys/class/input/event*/device/name"):
    if (name := open(path).read().strip()).startswith("Lab "):
        try: open("/dev/input/" + path.split("/")[4], "r+b", 0).close(); print(name + ": opened")
        except PermissionError: print(name + ": refused")
"""
    said = v.out(f"echo {base64.b64encode(asks.encode()).decode()} | base64 -d >lab-reads.py; systemd-run --user --pipe --wait -q python3 -I $PWD/lab-reads.py 2>&1")
    got = dict(line.split(": ", 1) for line in said.splitlines() if ": " in line)
    for name, (*_what, may) in TYPING.items():
        v.r.check(got.get(name) == ("opened" if may else "refused"), f"{name}: a program {'may read it' if may else 'may not read it'} ({got.get(name, said[-200:])})")
    v.r.say(v.out("for n in $(grep -l '^Lab ' /sys/class/input/event*/device/name | cut -d/ -f5); do cat /sys/class/input/$n/device/name; udevadm info /dev/input/$n | grep -E 'ID_INPUT|CURRENT_TAGS'; done"))
    said = v.out("systemd-run --user --pipe --wait -q --expand-environment=no gamemoderun LAB_SETTING='two words' sh -c 'echo \"$LAB_SETTING, $0\"' 'the game' 2>&1 | tail -1")
    v.r.check(said == "two words, the game", f"a setting between gamemoderun and the game reaches the game: {said}")
    v.verdict()


# A made-up controller that does what /run/lab-pad.do says: "gone", "rest" or "play". Its sticks go from 0 to 255 and rest at 128, as those of many real ones, and Linux says 0 of them until the first report. It reports nothing
# until TGOS's program has opened it, as a real one on a cable, and from then on its sticks tremble, by less than the program counts (D-057). When it goes in the middle of play, its button is held down.
# /run/lab-pad.txt says what happened when, in seconds since the start of the PC, as /proc/uptime and the journal count them.
LAB_PAD = """import fcntl, glob, os, struct, time
def now(): return time.clock_gettime(time.CLOCK_BOOTTIME)
def says(what):
    with open("/run/lab-pad.txt", "a") as f: print(f"{now():.1f} {what}", file=f)
def tells(*events): os.write(fd, b"".join(struct.pack("<qqHHi", 0, 0, *e) for e in (*events, (0, 0, 0))))
def comes():
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    for bit, codes in ((0x40045564, (1, 3)), (0x40045565, (304, 305, 307, 308, 315)), (0x40045567, (0, 1))):
        for c in codes: fcntl.ioctl(fd, bit, c)
    for axis in (0, 1): fcntl.ioctl(fd, 0x401c5504, struct.pack("<Hxx6i", axis, 0, 0, 255, 0, 0, 0))
    fcntl.ioctl(fd, 0x405c5503, struct.pack("<4H80sI", 3, 0x45e, 0x28e, 0x114, b"Lab pad", 0))
    fcntl.ioctl(fd, 0x5501)
    says("it comes")
    return fd
def opened():
    nodes = [n.replace("/sys/class/", "/dev/")[:-12] for n in glob.glob("/sys/class/input/event*/device/name") if open(n).read() == "Lab pad\\n"]
    for p in glob.glob("/proc/[0-9]*"):
        try:
            if b"/tgos-controller-activity" in open(p + "/cmdline", "rb").read() and any(os.readlink(f) in nodes for f in glob.glob(p + "/fd/*")): return True
        except OSError: pass
fd, word, pressed, beat = None, "", 0, 0
while True:
    wants = open("/run/lab-pad.do").read().strip() or word
    if wants == "gone" and fd is not None:
        if word == "play":
            says("a press")
            tells((1, 304, 1))
            time.sleep(0.3)
        os.close(fd)
        fd = None
        says("it goes")
    if wants != "gone" and fd is None:
        fd = comes()
        until = now() + 15
        while not (heard := opened()) and now() < until: time.sleep(0.25)
        says("the program has opened it" if heard else "nobody has opened it")
        time.sleep(0.25)
    if wants != word:
        word = wants
        with open("/run/lab-pad.now", "w") as f: f.write(word)
    if fd is not None:
        beat += 1
        tells((3, 0, 128 + (0, 3, -2, 4)[beat % 4]), (3, 1, 127 + (2, -3, 0)[beat % 3]))
        if word == "play" and now() - pressed >= 4:
            pressed = now()
            says("a press")
            tells((1, 304, 1))
            time.sleep(0.1)
            tells((1, 304, 0))
    time.sleep(0.25)
"""


@case("13.7 D-057", 20)
def a_controller_holds_the_lock_off_and_leaves(v: Edge):
    """Plasma locks the screen after a minute without input. A person who plays with a controller only keeps it open. The controller that lies there with trembling sticks does not, nor one that is pulled out in the middle
    of play, nor one that comes back by itself; its next press counts again. A screen that was locked by a command stays locked, whatever the controller does. With TGOS's program stopped the same presses keep nothing
    open, so it is that program which does it. logind and Plasma's lock itself are asked once a second whether the screen is locked, and only both together count. The program holds no inhibitor, it only tells the desktop that
    somebody is there (D-057): the session's bus says how often it did, and whether it goes on after the controller has left."""
    unit, is_open, is_locked, uptime = "tgos-controller-activity.service", "no b false", "yes b true", "cut -d' ' -f1 /proc/uptime"
    session = "$(loginctl show-seat seat0 -P ActiveSession)"

    def looks(seconds: int, wanted: str = "") -> tuple[list[tuple[float, str]], int, float]:
        """For so many seconds, or until both say WANTED: each change with its time (logind's LockedHint, then the lock's own GetActive), how often they were asked, and when it ended."""
        said = v.answer(f"s={session}; last=; n=0; end=$(($(cut -d. -f1 /proc/uptime) + {seconds})); while :; do t=$({uptime}); n=$((n + 1)); now=\"$(loginctl show-session \"$s\" -P LockedHint 2>&1) $(busctl --user --timeout=5 "
                        "call org.freedesktop.ScreenSaver /org/freedesktop/ScreenSaver org.freedesktop.ScreenSaver GetActive 2>&1 | tail -1)\"; [ \"$now\" = \"$last\" ] || echo \"$t $now\"; last=$now; "
                        f"[ \"$now\" != '{wanted}' ] && [ ${{t%.*}} -lt $end ] || break; sleep 1; done; echo \"until $t, $n looks\"")
        if not (end := re.search(r"^until ([\d.]+), (\d+) looks$", said, re.M)):
            raise Failed(f"nobody has looked at the lock: {said}")
        return [(float(t), how) for t, how in re.findall(r"^([\d.]+) (.*)$", said, re.M)], int(end[2]), float(end[1])

    def opens() -> float:
        """Unlocked by logind's command, and then somebody touches a key of the keyboard: when that was. The minute counts from there, for an unlocking by a command is no input."""
        key = [{"type": "qcode", "data": "shift"}]
        v.qmp("send-key", keys=key)
        v.answer(f"sudo loginctl unlock-session {session} 2>&1")
        if (found := looks(30, is_open)[0])[-1][1] != is_open:
            raise Failed(f"the screen does not open: {found}")
        v.qmp("send-key", keys=key)
        return float(v.answer(uptime))

    def controller(word: str, after: int = 0) -> None:
        said = v.answer(f"sleep {after}; echo {word} | sudo tee /run/lab-pad.do >/dev/null; for i in $(seq 60); do [ \"$(cat /run/lab-pad.now 2>/dev/null)\" = {word} ] && break; sleep 0.5; done; cat /run/lab-pad.now; echo; systemctl is-active lab-pad.service")
        if said.split() != [word, "active"]:
            raise Failed(f"the made-up controller does not do as it is told ({word}): {said}")

    def happened(what: str, since: float = 0, until: float = 1e9) -> list[float]:
        """When, as the controller wrote it down."""
        return [t for t in map(float, re.findall(rf"^([\d.]+) {what}$", v.answer("cat /run/lab-pad.txt"), re.M)) if since <= t <= until]

    def told(since: float, until: float = 1e9) -> int:
        """How often the desktop was told in that time that somebody is there."""
        said = v.answer("systemctl --user is-active lab-calls.service; journalctl --user -b -u lab-calls.service -o short-monotonic --no-hostname --no-pager | grep member=SimulateUserActivity; true")
        if said.split("\n")[0] != "active":
            raise Failed(f"nobody counts what the desktop is told: {said[-300:]}")
        return sum(since <= float(t) <= until for t in re.findall(r"^\[ *([\d.]+)\]", said, re.M))

    def program() -> str:
        """TGOS's program and its process, how many input devices it has open, and whether the kernel has the controller."""
        return v.answer(f"p=$(systemctl --user show -P MainPID {unit}); echo \"$(systemctl --user show -P ActiveState {unit}) $p, $(sudo ls -l /proc/$p/fd | awk '/ -> \\/dev\\/input\\// {{i++}} / -> / {{n++}} END {{print i + 0 \" of its \" n + 0}}') files, "
                        "$(cat /sys/class/input/event*/device/name | grep -cx 'Lab pad') of $(ls -d /sys/class/input/event* | wc -l) devices\"")

    def is_well(said: str, controllers: int) -> bool:
        """The same process as at the start still runs, and has as many input devices open as there are controllers."""
        return bool(re.fullmatch(rf"active {pid}, {controllers} of its ([3-9]|\d\d+) files, {controllers} of [1-9]\d* devices", said))

    def locks(since: float, what: str) -> float:
        """About a minute after SINCE, the last input: the program may tell the desktop of it up to 5 s later, and the lock needs its time to come up. When that was, or when nobody waited for it any longer."""
        found, _, at = looks(130, is_locked)
        v.r.check(found[-1][1] == is_locked and 55 <= at - since <= 60 + 35 * SLOWER, f"{what}: {at - since:.0f} s after the last input logind and the lock say {found[-1][1]} (since {since:.0f}: {found})")
        return at

    def stays(seconds: int, how: str, what: str) -> None:
        """The same answer all the time, while the button is pressed and the desktop is told of it."""
        since = float(v.answer(uptime))
        found, n, until = looks(seconds)
        calls = told(since, until)
        v.r.check([x for _, x in found] == [how] and n >= seconds / 4 and calls >= seconds / 12, f"{what}: in {until - since:.0f} s {n} looks, {found}, with {len(happened('a press', since, until))} presses, and the desktop was told {calls} times")

    opens_by_itself(v, "tgos")
    v.answer("mkdir -p ~/.config; printf '[Daemon]\nAutolock=true\nTimeout=1\nLockGrace=0\n' >~/.config/kscreenlockerrc")
    v.restart()
    desktop_is_open(v)
    try:
        v.answer(f"sudo modprobe uinput; echo {base64.b64encode(LAB_PAD.encode()).decode()} | base64 -d | sudo tee /var/lab-pad.py >/dev/null; echo gone | sudo tee /run/lab-pad.do >/dev/null; sudo systemd-run --quiet --unit=lab-pad python3 /var/lab-pad.py; "
                 "systemd-run --user --quiet --unit=lab-calls dbus-monitor --session \"type='method_call',interface='org.freedesktop.ScreenSaver',member='SimulateUserActivity'\"")
        controller("gone")
        pid = v.answer(f"systemctl --user show -P MainPID {unit}")
        v.r.check(is_well(now := program(), 0), f"TGOS's program runs, and there is no controller: {now}")

        locks(opens(), "without any input the screen locks after a minute")

        opens()
        controller("play")
        stays(160, is_open, "a button is pressed every four seconds, and for more than two and a half minutes the screen stays open")

        controller("rest")
        at = locks(last := happened("a press")[-1], "the controller lies there, and the screen locks")
        trembles = v.answer("sudo timeout 5 head -c 24 /dev/input/$(grep -lx 'Lab pad' /sys/class/input/event*/device/name | cut -d/ -f5) | wc -c")
        calls = told(last + 8, at)
        v.r.check(is_well(now := program(), 1) and trembles == "24" and calls == 0, f"its sticks tremble ({trembles} bytes of it), the program has it open, and the desktop was told {calls} times: {now}")

        since = opens()
        controller("play")
        v.answer("sleep 15")
        controller("gone")
        last, gone = happened("a press")[-1], happened("it goes")[-1]
        calls = told(since, gone)
        v.r.check(calls >= 2 and gone - last < 2, f"it is pulled out in the middle of play, {gone - last:.1f} s after its last press, with the button held down; until then the desktop was told {calls} times")
        at = locks(last, "it is gone, and the screen locks")
        calls = told(last + 8, at)
        v.r.check(is_well(now := program(), 0) and calls == 0, f"the program still runs and has no input device open, and the desktop was told {calls} times: {now}")

        since = opens()
        controller("rest", after=40)
        at = locks(since, "it comes back by itself, and the screen locks as if it had not")
        back, calls = happened("the program has opened it", since, at), told(since, at)
        v.r.check(is_well(now := program(), 1) and len(back) == 1 and at - back[0] > 5 and calls == 0,
                  f"the program had it open {[round(at - t) for t in back]} s before that, so its first reports did not start the minute again, and the desktop was told {calls} times: {now}")
        opens()
        controller("play")
        stays(90, is_open, "its presses count again, and the screen stays open")

        said = v.answer(f"sudo loginctl lock-session {session} 2>&1")
        v.r.check((found := looks(30, is_locked)[0])[-1][1] == is_locked, f"in the middle of play the screen is locked by a command: {found} {said}")
        stays(30, is_locked, "and it stays locked while the button is pressed")
        v.picture("a-controller-at-a-locked-screen")

        said = v.answer(f"systemctl --user stop {unit}; systemctl --user show -P ActiveState {unit}")
        at = locks(since := opens(), "without TGOS's program the same presses do not keep the screen open")
        presses, calls = len(happened("a press", since, at)), told(since, at)
        v.r.check(said == "inactive" and presses >= 8 and calls == 0, f"the program was stopped ({said}); the button was pressed {presses} times in that minute, and the desktop was told {calls} times")
        v.answer(f"systemctl --user start {unit}")
        opens()
        stays(90, is_open, "with the program started again they do")
    finally:
        v.r.say("--- the settings of the lock, the controller, the program, who holds a lock against idling or sleep, and KWin's own plugin for controllers (off by default, D-057):\n" + v.out(
            f"cat ~/.config/kscreenlockerrc; grep -v 'a press' /run/lab-pad.txt; journalctl -b -u lab-pad.service -o cat --no-pager | tail -8; journalctl --user -b -u {unit} -o short-monotonic --no-hostname --no-pager | tail -20; systemd-inhibit --list --no-pager; "
            "busctl --user get-property org.kde.KWin /Plugins org.kde.KWin.Plugins LoadedPlugins 2>&1 | grep -oE '[a-z]*gamecontroller[a-z]*|Failed.*' || echo 'KWin has loaded no gamecontroller plugin'"))
    v.verdict()


# A made-up controller with a report every millisecond, as the fast ones send them, for argv[2] seconds: "lies there" with trembling sticks, or "is played" with a stick that goes in circles. It says what TGOS's program and the
# programs that it starts have used of a processor core in that time, and how often it woke.
FAST_PAD = """import fcntl, glob, os, struct, sys, time
what, seconds = sys.argv[1], float(sys.argv[2])
fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
for bit, codes in ((0x40045564, (1, 3)), (0x40045565, (304, 305)), (0x40045567, (0, 1))):
    for c in codes: fcntl.ioctl(fd, bit, c)
for axis in (0, 1): fcntl.ioctl(fd, 0x401c5504, struct.pack("<Hxx6i", axis, 0, -32768, 32767, 0, 0, 0))
fcntl.ioctl(fd, 0x405c5503, struct.pack("<4H80sI", 3, 0x45e, 0x28e, 0x114, b"Lab fast pad", 0))
fcntl.ioctl(fd, 0x5501)
def watcher():
    nodes = [n.replace("/sys/class/", "/dev/")[:-12] for n in glob.glob("/sys/class/input/event*/device/name") if open(n).read() == "Lab fast pad\\n"]
    for p in glob.glob("/proc/[0-9]*"):
        try:
            if b"/tgos-controller-activity" in open(p + "/cmdline", "rb").read() and any(os.readlink(f) in nodes for f in glob.glob(p + "/fd/*")): return p
        except OSError: pass
def used(p):
    ticks = sum(map(int, open(p + "/stat").read().rpartition(")")[2].split()[11:15]))
    return ticks / os.sysconf("SC_CLK_TCK"), int(open(p + "/status").read().partition("\\nvoluntary_ctxt_switches:")[2].split()[0])
def report(n):
    at = (40 * (n % 1600) - 32000, 32000 - 40 * (n % 1600)) if what == "is played" else (700 + 90 * (n % 7), 80 * (n % 5) - 300)
    os.write(fd, b"".join(struct.pack("<qqHHi", 0, 0, *e) for e in ((3, 0, at[0]), (3, 1, at[1]), (0, 0, 0))))
until = time.monotonic() + 30
while not (p := watcher()):
    if time.monotonic() > until: sys.exit("the program has not opened it")
    time.sleep(0.5)
n, start, (cpu, wakes) = 0, time.monotonic(), used(p)
while (now := time.monotonic()) < start + seconds:
    report(n := n + 1)
    time.sleep(max(0, start + n / 1000 - time.monotonic()))
took, (cpu_now, wakes_now) = now - start, used(p)
print(f"it {what}: {n / took:.0f} reports a second, {100 * (cpu_now - cpu) / took:.2f} % of a processor core, {(wakes_now - wakes) / took:.1f} wakes a second")
"""


@case("KI-579", 8)
def a_controller_with_a_thousand_reports_a_second(v: Edge):
    """A stick that moves, or only trembles, makes some controllers send a report every millisecond. TGOS's program that keeps the screen on (D-057) must not wake for each of them: it runs beside every game that is played with
    a controller. It still tells the desktop of the play, and says nothing while the controller lies there."""
    opens_by_itself(v, "tgos")
    v.restart()
    desktop_is_open(v)
    v.answer(f"sudo modprobe uinput; echo {base64.b64encode(FAST_PAD.encode()).decode()} | base64 -d | sudo tee /var/lab-fast-pad.py >/dev/null; "
             "systemd-run --user --quiet --unit=lab-calls dbus-monitor --session \"type='method_call',interface='org.freedesktop.ScreenSaver',member='SimulateUserActivity'\"")
    told = 0
    for what, calls in (("lies there", range(1)), ("is played", range(4, 9))):
        said = v.answer(f"sudo python3 -I /var/lab-fast-pad.py '{what}' 30 2>&1 | tail -1")
        found = re.fullmatch(rf"it {what}: (\d+) reports a second, ([\d.]+) % of a processor core, ([\d.]+) wakes a second", said)
        v.r.check(bool(found) and int(found[1]) >= 300 and float(found[2]) <= SLOWER and float(found[3]) <= 20, f"{said} (at least 300 reports, at most {SLOWER:g} % and 20 wakes)")
        now = v.answer("systemctl --user is-active lab-calls.service; journalctl --user -b -u lab-calls.service -o cat --no-pager | grep -c member=SimulateUserActivity; true").split()
        v.r.check(len(now) == 2 and now[0] == "active" and int(now[1]) - told in calls, f"in these 30 seconds the desktop was told {int(now[1]) - told if len(now) == 2 else now} times that somebody is there")
        told = int(now[1]) if len(now) == 2 else 0
    v.verdict()


@case("5.15", 20)
def a_network_folder_that_is_not_there(v: Edge):
    """As people write it into /etc/fstab, without `nofail`: an NFS and a Windows share on an address where nothing answers."""
    v.out("sudo mkdir -p /var/mnt/nas /var/mnt/share; printf '10.0.2.77:/games /var/mnt/nas nfs defaults 0 0\\n"
          "//10.0.2.77/games /var/mnt/share cifs guest 0 0\\n' | sudo tee -a /etc/fstab")
    v.restart()
    v.r.say(v.out("systemd-analyze; systemd-analyze blame | head -4; systemctl --failed --no-legend"))
    v.r.check(v.ssh("findmnt /var/mnt/nas || findmnt /var/mnt/share")[0] == 1, "the folders are not there")
    v.runs("older", "a start without the network folders")
    v.verdict()


# --- 7: Protected Gaming Mode while it runs ----------------------------------------------------------------------------------------

@case("7.2 7.4 7.14", 15, p0=True)
def services_go_and_come(v: Edge):
    """The journal ends, and the protections' services run again without it."""
    v.out("sudo systemctl stop systemd-journald.socket systemd-journald-dev-log.socket systemd-journald-audit.socket systemd-journald.service")
    v.ssh("sudo systemctl restart tgos-protected-hardening.service tgos-protected-sysctl.service")
    v.r.check(v.answer("systemctl show -P ActiveState systemd-journald.service") != "active", "the journal has ended")
    for unit in ("tgos-protected-hardening", "tgos-protected-sysctl"):               # `is-active A B` is content with one of the two
        v.r.check(v.ssh(f"systemctl is-active -q {unit}.service")[0] == 0, f"{unit}.service runs again without a journal")
    v.verdict()
    v.out("sudo systemctl start systemd-journald.service")
    v.verdict()
    v.out("sudo sysctl -w kernel.kptr_restrict=0")
    rc, text = v.ssh("sudo tgos status")
    v.r.say(f"--- one setting undone: tgos status exit {rc}")
    v.restart()
    v.verdict()


@case("7.1", 10, p0=True)
def the_dashboard_ends(v: Edge):
    """The dashboard, in a compositor without a screen, is killed. It only reads: nothing that protects may go with it."""
    units = "systemctl list-units --state=active --plain --no-legend 'tgos-*' | cut -d' ' -f1 | grep -v dashboard"
    before = v.out(units)
    v.out("sudo loginctl enable-linger $(id -un); sleep 5; export XDG_RUNTIME_DIR=/run/user/$(id -u); systemd-run --user --unit=lab-window -E WLR_BACKENDS=headless "
          "-E WLR_RENDERER=pixman -E WLR_LIBINPUT_NO_DEVICES=1 -E GSK_RENDERER=cairo cage -- tgos-dashboard")
    wait(20)
    v.r.check(v.ssh("pgrep -f bin/tgos-dashboard")[0] == 0, "the dashboard runs")
    v.verdict()
    v.out("pkill -9 -f bin/tgos-dashboard; sleep 5")
    v.r.check(v.ssh("pgrep -f bin/tgos-dashboard")[0] == 1, "the dashboard has ended")
    after = v.out(units)
    v.r.check(bool(before) and after == before, f"the same units of TGOS are active as before: {' '.join(after.split())}")
    v.verdict()


@case("7.3", 90, p0=True)
def fifty_sleeps(v: Edge):
    """50 times to sleep and back (suspend-to-idle)."""
    for n in range(1, max(v.rounds, 50) + 1):
        slept = v.sleep(15)
        wait(8)
        age = v.out("echo $(( $(date +%s) - $(stat -c %Y /run/tgos/status.json) ))")
        rc = v.ssh("sudo tgos status >/dev/null")[0]
        good = slept and rc == MET_IN_A_VM and age.isdigit() and int(age) <= 60 * SLOWER
        if not good or n % 10 == 0:
            v.r.check(good, f"sleep {n}: {'slept' if slept else 'did not sleep'}, tgos status exit {rc}, the last check is {age} s old")
    v.restart()
    v.runs("older", "an ordinary start after them")


# Runs beside the start. When a device has not come 35 s after the kernel: what systemd, udev and the kernel each know of it, and what makes it come.
BLACK_BOX = r"""#!/usr/bin/bash
waits() { systemctl list-jobs --no-legend --no-pager | awk '$3 == "start" && $2 ~ /\.device$/ {print $2}'; }
for ((i = 0; i < 60; i++)); do
  read -r up _ </proc/uptime
  if [ "${up%.*}" -ge 35 ] && [ -n "$(waits)" ]; then
    echo "LAB-BLACK-BOX at $up s, waiting for: $(waits | xargs)"
    systemctl list-jobs --no-pager
    for d in $(waits); do
      name=$(systemd-escape -u "${d%.device}"); name=${name#dev/}
      systemctl show "$d" -p ActiveState -p SubState -p SysFSPath -p Following -p Job
      ls -l "/dev/$name" "/sys/class/block/$name"; cat "/sys/class/block/$name/uevent"
      echo "--- udev's data"; udevadm info "/sys/class/block/$name"; ls -l /run/udev/data | grep "b$(cat "/sys/class/block/$name/dev")\$"
      echo "--- another event (change)"; udevadm trigger --action=change "/sys/class/block/$name"; udevadm settle -t 5; sleep 2
      udevadm info "/sys/class/block/$name"; systemctl show "$d" -p ActiveState -p SubState; echo "still waiting for: $(waits | xargs)"
      [ -n "$(waits)" ] || break
      echo "--- another event (add)"; udevadm trigger --action=add "/sys/class/block/$name"; udevadm settle -t 5; sleep 2
      systemctl show "$d" -p ActiveState -p SubState; echo "still waiting for: $(waits | xargs)"
      [ -n "$(waits)" ] || break
      echo "--- systemd reads all devices anew (daemon-reload)"; systemctl daemon-reload; sleep 2; echo "still waiting for: $(waits | xargs)"
    done
    journalctl -b -o short-monotonic --no-hostname --no-pager | head -1500 >/var/lib/lab-black-box.journal
    echo "LAB-BLACK-BOX end"; exit
  fi
  sleep 1
done
"""


ASK_FOR_MODULES = (REPO / "lab/ask-for-modules.py").read_text()
# What whoever needs network tools in a user namespace does (D-264), and back. An image from before the guards has no such service.
OPEN_NETWORK_TOOLS = "sudo mkdir -p /etc/tgos; sudo touch /etc/tgos/programs-may-use-network-tools; sudo systemctl restart tgos-kernel-guards.service"
CLOSE_NETWORK_TOOLS = "sudo rm /etc/tgos/programs-may-use-network-tools; sudo systemctl restart tgos-kernel-guards.service"
VIRTUAL_DRIVE = (REPO / "lab/virtual-drive.py").read_text()


@case("KI-261", 20)
def what_a_program_can_make_the_kernel_load(v: Edge):
    """A program without root asks for what the kernel's own list says a program may ask for: sockets, network devices, queues, filters, firewall helpers, file systems. None of the
    modules that the image closes may come; with empty files in place of the image's they do, so they were worth closing. Nobody uses a flaw here: the case looks at which modules
    are loaded. The kernel guards (D-264) stop part of the questions before a module is looked for; so the case asks with them, and then without the one for network tools, as on a PC whose
    owner opened it. The few closed modules that lab/ask-for-modules.py cannot ask for are named. Never run lab/ask-for-modules.py on a PC that somebody uses: it leaves every module that it brought in the kernel, also those that TGOS refuses to a protected start."""
    def loaded() -> set[str]:
        return set(v.answer("cut -d' ' -f1 /proc/modules").split())

    def came(what: str, root: bool = False, guarded: bool = False) -> set[str]:
        said = v.out(f"base64 -d <<<{base64.b64encode(ASK_FOR_MODULES.encode()).decode()} | {'sudo ' if root else ''}python3 -I -")
        v.r.say(f"--- {what}:\n{said}")
        asked = re.search("^asked ([0-9]+) aliases; came in all:(.*)$", said, re.M)
        v.r.check(asked is not None and int(asked[1]) > 150 and re.search("^user 0 " if root else "^user [1-9]", said) is not None and {"wireguard", "vxlan", *(() if guarded else ("sch_htb",))} <= loaded(),
                  f"{what}: a program {'with' if root else 'without'} root asked {asked[1] if asked else 0} times, and modules that are not closed came")
        cannot.update(re.search("^cannot ask for:(.*)$", said, re.M)[1].split() if asked else ())
        return set(asked[2].split()) if asked else set()

    files = v.out("ls /usr/lib/modprobe.d/ | grep ^tgos-closed-").split()
    closed = set(re.findall(r"^blacklist (\S+)$", v.out("cat /usr/lib/modprobe.d/tgos-closed-*.conf"), re.M))
    v.r.check(bool(closed), f"the image closes {len(closed)} modules, in {', '.join(files)}")
    cannot = closed - {name.replace("-", "_") for name in v.answer("sed -n 's/^alias .* //p' /usr/lib/modules/$(uname -r)/modules.alias | sort -u").split()}      # no alias at all
    v.r.check(not (at_start := loaded() & closed), f"the start itself loads none of them{': ' + ', '.join(sorted(at_start)) if at_start else ''}")
    for guarded, what in ((True, "the image as it is"), (False, "with network tools opened to every program")):
        if not guarded:
            v.r.check("sch_htb" not in loaded(), "a program does not get a queue for a network of its own, not one that is not closed either: the guard in the kernel says no before")
            v.out(OPEN_NETWORK_TOOLS)
        for root in (False, True):
            new = came(f"{what}, {'with' if root else 'without'} root", root, guarded)
            v.r.check(not new & closed, f"none of the closed modules came, and {len(new - closed)} others did{': ' + ', '.join(sorted(new & closed)) if new & closed else ''}")
    ldisc = v.out("cat /proc/sys/dev/tty/ldisc_autoload").strip()
    v.r.check(ldisc == "0", f"a program without root cannot have a line discipline loaded either (dev.tty.ldisc_autoload = {ldisc})")
    ring = "python3 -I -c 'import ctypes; c = ctypes.CDLL(None, use_errno=True); print(\"ring\" if c.syscall(425, 1, ctypes.create_string_buffer(120)) >= 0 else ctypes.get_errno())'"
    def settings() -> tuple[str, str, str]:
        return v.out(ring).strip(), v.out(f"sudo {ring}").strip(), v.out("sudo cat /proc/sys/vm/mmap_rnd_bits").strip()

    is_set = "without root io_uring says {}, with root {} (1 = not permitted); a 64-bit program's memory starts at one of 2^{} places"
    v.r.check((now := settings()) == ("1", "ring", "32"), is_set.format(*now))
    v.verdict()
    v.r.check(v.ssh("sudo modprobe sctp && sudo modprobe sch_hfsc")[0] == 0 and {"sctp", "sch_hfsc"} <= loaded(), "root still loads closed modules by their names")
    v.r.check(v.ssh("sudo ip link add lab-bond type bond")[0] in range(1, 124) and "bonding" not in loaded(), "a network bond is refused, for root too")
    ways_back = {"60-tgos-io-uring.conf": "kernel.io_uring_disabled = 0", "60-tgos-address-layout.conf": "vm.mmap_rnd_bits = 28"}
    for name, line in ways_back.items():                   # the initrd has set the image's values by then, so a file without a line would change nothing
        v.out(f"echo '{line}' | sudo tee /etc/sysctl.d/{name} >/dev/null")
    v.restart()
    v.r.check((now := settings()) == ("ring", "ring", "28"), "with the kernel's own values in /etc/sysctl.d: " + is_set.format(*now))
    v.out("cd /etc/sysctl.d && sudo rm " + " ".join(ways_back))
    protocols, sctp = "/etc/modprobe.d/tgos-closed-protocols.conf", "python3 -c 'import socket; socket.socket(2, 1, 132)'"
    v.r.check(v.ssh(sctp)[0] == 1 and not loaded() & {"sctp", "rds"}, "a program gets no SCTP socket")
    v.out(f"sed '/^blacklist sctp$/d' /usr/lib/modprobe.d/tgos-closed-protocols.conf | sudo tee {protocols} >/dev/null")
    v.r.check(v.ssh(sctp)[0] == 0 and "sctp" in loaded(), "with a copy of the file in /etc without its line, it does")
    v.r.check(v.ssh("python3 -c 'import socket; socket.socket(21, 5, 0)'")[0] == 1 and "rds" not in loaded(), "and the other lines of the copy still hold")
    v.out(f"sudo rm {protocols}")
    v.out("cd /etc/modprobe.d && sudo touch " + " ".join(files))
    came("the same image with empty files of the same names")
    old = loaded()
    unknown = closed & cannot - old
    v.r.check(closed <= old | cannot | NOT_IN_THIS_VM and unknown <= UNASKED,
              f"the way back works, and {len(old & closed)} of the {len(closed)} came. No request is known for {', '.join(sorted(unknown)) or 'none'}"
              + (f"; asked for and not here: {', '.join(sorted(left))}" if (left := closed - old - cannot - NOT_IN_THIS_VM) else ""))
    v.r.check(v.ssh("sudo ip link add lab-bond type bond && sudo ip link delete lab-bond")[0] == 0, "and so does a network bond")
    v.out("cd /etc/modprobe.d && sudo rm " + " ".join(files))
    v.restart()
    new = came("after a restart without those files")
    v.r.check(not new & closed, f"closed again{': ' + ', '.join(sorted(new & closed)) if new & closed else ''}")
    v.r.check((now := settings()) == ("1", "ring", "32"), "and so are the settings: " + is_set.format(*now))
    v.out(CLOSE_NETWORK_TOOLS)
    v.verdict()


SCREEN = "WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 LIBGL_ALWAYS_SOFTWARE=1"      # cage, the image's own small compositor, without a screen


def steam_asks_for_an_account(v: Edge, windows) -> None:
    """Steam as far as it goes without an account, as the service lab-steam. WINDOWS names the windows on the X server that it uses."""
    shown: list[str] = []
    for _ in range(60):                                    # it fetches its own newest version first
        wait(10)
        shown = windows()
        if any(re.search("[Ss]ign in|[Ll]og ?in", w) for w in shown):
            break
    helpers = int(v.out("pgrep -c steamwebhelper") or 0)
    if not v.r.check(any(re.search("[Ss]ign in|[Ll]og ?in", w) for w in shown) and helpers > 2, f"Steam asks for an account: windows {sorted(set(shown))}, {helpers} processes of its browser"):
        v.r.say(v.out("journalctl --user -u lab-steam --no-pager -o cat | tail -60; tail -n 25 ~/.local/share/Steam/logs/{bootstrap_log,webhelper,console-linux,stderr}*.txt"))
    wait(60)
    v.r.check(v.ssh("systemctl --user is-active -q lab-steam && pgrep -x steam")[0] == 0, "and it still runs a minute later")


@case("12.8 KI-261", 40)
def steam_and_a_windows_program_start(v: Edge):
    """What closed modules, a closed io_uring and long addresses (D-221, D-222) do to the programs that this PC is for. Steam starts as far as it goes without an account. Two Windows
    programs run with the Proton that the image's umu-run fetches without one. A container of Podman runs. The kernel says who asked for io_uring and what it answered. Needs the internet."""
    def windows() -> list[str]:
        return re.findall('"([^"]+)"', v.out("export DISPLAY=$(pgrep -u $(id -u) -a Xwayland | grep -oE ':[0-9]+' | head -1); xwininfo -root -tree 2>/dev/null | grep -v 'has no name'"))

    tracer = "/sys/kernel/tracing/events/syscalls/sys_"
    v.r.check(v.ssh(f"sudo sh -c 'echo 1 >{tracer}enter_io_uring_setup/enable && echo 1 >{tracer}exit_io_uring_setup/enable'")[0] == 0, "the kernel writes down who asks for io_uring")
    v.r.say(v.out("sysctl kernel.io_uring_disabled dev.tty.ldisc_autoload; sudo sysctl vm.mmap_rnd_bits; df -h --output=avail /var | tail -1; free -m | sed -n 2p"))

    v.out("sudo loginctl enable-linger $USER")                 # or the person's services end ten seconds after each command
    v.out(f"systemd-run --user --unit=lab-steam env {SCREEN} cage -- /usr/bin/steam")
    steam_asks_for_an_account(v, windows)
    v.out("systemctl --user stop lab-steam")

    prefix = "$HOME/lab-prefix"
    umu = f"cd ~ && env WINEPREFIX={prefix} GAMEID=umu-default {SCREEN} timeout 1500 cage -- umu-run"
    said = v.out(f"{umu} cmd.exe /c ver 2>&1 | tail -40", 1700)
    v.r.check(v.ssh(f"test -f {prefix}/drive_c/windows/system32/ntdll.dll")[0] == 0, "umu-run fetched a Proton and made it a Windows folder")
    batch = "copy /b C:\\in.bin C:\\out.bin\r\nver > C:\\said.txt\r\nset PROCESSOR_ARCHITECTURE >> C:\\said.txt\r\n"
    v.out(f"head -c 200000000 /dev/urandom > {prefix}/drive_c/in.bin; echo {base64.b64encode(batch.encode()).decode()} | base64 -d > {prefix}/drive_c/lab.bat")
    for bits, shell in ((64, r"C:\windows\system32\cmd.exe"), (32, r"C:\windows\syswow64\cmd.exe")):
        said += v.out(f"rm -f {prefix}/drive_c/out.bin {prefix}/drive_c/said.txt; {umu} '{shell}' /c 'C:\\lab.bat' 2>&1 | tail -40", 1700)
        ran = v.ssh(f"cmp {prefix}/drive_c/in.bin {prefix}/drive_c/out.bin")[0] == 0
        words = " ".join(v.out(f"cat {prefix}/drive_c/said.txt").split())
        v.r.check(ran and "Windows" in words, f"a {bits}-bit Windows program copied 200 MB with it, and the copy is the same: {words}")
    if v.r.bad:
        v.r.say(said[-6000:])
    proton = v.out("cd ~/.local/share/Steam/compatibilitytools.d && ls -d */ && grep -rlaE 'io[_-]uring' . | head -20; cd ~/.local/share/umu && grep -rlaE 'io[_-]uring' . | head -20")
    v.r.say(f"--- Proton, and the files in it and in its runtime that name io_uring:\n{proton}")

    v.r.check("Hello" in (words := v.out("podman run --rm quay.io/podman/hello 2>&1 | tail -20", 600)), f"a container of Podman runs: {words.splitlines()[:1]}")
    asked = v.answer("sudo grep -oE '^ *.{1,16}-[0-9]+ .*sys_io_uring_setup(\\(entries: [0-9a-f]+| -> 0x[0-9a-f]+)' /sys/kernel/tracing/trace | sed -E 's/-[0-9]+ .*sys_io_uring_setup/: /; s/^ *//' | sort | uniq -c")
    v.r.say(f"--- who asked for io_uring, and the kernel's answers (0xffffffffffffffff is \"not permitted\"):\n{asked or 'nobody'}")
    here = set(v.answer("cut -d' ' -f1 /proc/modules").split()) & set(re.findall(r"^blacklist (\S+)$", v.answer("cat /usr/lib/modprobe.d/tgos-closed-*.conf"), re.M))
    v.r.check(not here, f"and none of the closed modules was loaded{': ' + ', '.join(sorted(here)) if here else ''}")
    v.r.say("--- programs that the kernel ended:\n" + (v.out("sudo journalctl -k -b --no-pager -o cat | grep -E 'segfault|general protection|traps:' | tail -10; coredumpctl --no-pager list 2>/dev/null | tail -10") or "none"))
    v.verdict()


def new_points(before: tuple[int, int, bytes], now: tuple[int, int, bytes]) -> int:
    """In how many points two pictures of the screen differ."""
    if before[:2] != now[:2]:
        raise Failed(f"the screen had {before[0]}x{before[1]} points and has {now[0]}x{now[1]} now")
    return sum(a != b for a, b in zip(*(zip(x[2][::3], x[2][1::3], x[2][2::3]) for x in (before, now))))


@case("KI-735", 40)
def x11_programs_and_steam_on_the_desktop(v: Edge):
    """Steam, nearly every game under Proton and every other X11 program draw through Xwayland. TGOS exchanges the base's, a test version with known flaws, for a repaired one (D-585). On a person's desktop: the server that
    runs is the one of the package, a window opens and takes what the keyboard types, OpenGL and Vulkan are to be seen in a window and over the whole screen, Steam starts as far as it goes without an account, and Xwayland
    neither ends nor crashes meanwhile. The VM has no graphics card, so Xwayland offers no DRI3 here, and this shows nothing of explicit sync, adaptive sync, tearing or HDR. Needs the internet."""
    desk = lambda command: v.answer(program_of("tgos", command))
    windows = lambda: re.findall('"([^"]+)"', desk("xwininfo -root -tree | grep -v 'has no name'"))
    servers = lambda: v.answer("pgrep -u tgos -x Xwayland | xargs")

    opens_by_itself(v, "tgos")
    v.out(f"{WELCOMED}; mkdir -p ~/.config; printf '[Daemon]\\nAutolock=false\\n' >~/.config/kscreenlockerrc")        # Steam can take longer than the lock waits; the welcome would take what is typed
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")

    package, version, release = v.answer("rpm -qf --qf '%{NAME} %{VERSION} %{RELEASE}' /usr/bin/Xwayland").split()
    said = desk("xdpyinfo")
    number = re.search(r"vendor release number: +(\d+)", said)
    first, second, third = [*map(int, re.findall(r"\d+", re.split("[~^+]", version)[0])), 0, 0][:3]
    v.r.check(bool(number) and int(number[1]) == 10000000 + first * 100000 + second * 1000 + third, f"the X server that runs is {version}, of {package} {version}-{release}: it calls itself {number and number[1]}")
    v.r.check(v.answer("[ \"$(sudo sha256sum /proc/$(pgrep -u tgos -x Xwayland | head -1)/exe | cut -d' ' -f1)\" = \"$(rpm -qf --dump /usr/bin/Xwayland | awk '$1 == \"/usr/bin/Xwayland\" {print $4}')\" ] && echo the same") == "the same",
              "and its program is the package's, byte for byte")
    v.r.check(run("bash", "-c", '. "$1"; repaired "$2"', "_", REPO / "packaging/xwayland/repaired.sh", version).returncode == 0, "which has the repairs of the last advisory")
    lacks = [x for x in ("Composite", "GLX", "MIT-SHM", "Present", "RANDR", "RENDER", "SYNC", "XFIXES", "XInputExtension", "XTEST", "XWAYLAND") if x not in said.split()]
    v.r.check(not lacks, f"and has what programs ask for{': not ' + ', '.join(lacks) if lacks else ''}")
    before = servers()
    v.r.say(f"its process: {before}; DRI3, which needs a graphics card: {'offered' if 'DRI3' in said.split() else 'not offered'}\n{desk('xrandr --query | head -30')}")

    v.out(program_of("tgos", "QT_QPA_PLATFORM=xcb kdialog --title lab-x11 --inputbox lab >~/lab-typed", "--unit=lab-x11"))
    for _ in range(30):
        wait(2)
        if "lab-x11" in windows():
            break
    v.r.check("lab-x11" in windows(), "a program that knows X11 only opens a window")
    wait(5)
    v.lab("vm-display.py", v.name, "type", "harbor", "wait", "2")
    v.picture("x11-programs-1-a-window")
    v.lab("vm-display.py", v.name, "key", "ret")
    wait(5)
    v.r.check((typed := v.answer("cat ~/lab-typed")) == "harbor", f"which takes what the keyboard types: {typed!r}")

    whole = v.screen()
    for n, (what, command, good, size) in enumerate((("OpenGL in a window", "timeout 27 glxgears", r"[1-9]\d* frames in 5", 300 * 300), ("OpenGL over the whole screen", "timeout 27 glxgears -fullscreen", r"[1-9]\d* frames in 5", whole[0] * whole[1]),
                                                     ("Vulkan in a window", "timeout 27 vkcube --wsi xcb", r"^ended 124$", 500 * 500),
                                                     ("Vulkan without waiting for the screen", "timeout 27 vkcube --wsi xcb --present_mode 0", r"^ended 124$", 500 * 500)), 2):
        wait(3)                                                 # the window before it is gone
        bare, seen = v.screen(), 0
        v.out(program_of("tgos", f"({command}; echo ended $?) >~/lab-draws 2>&1", "--collect --unit=lab-draws"))
        for _ in range(20):
            wait(1)
            if (seen := new_points(bare, v.screen())) >= size // 2:
                break
        v.picture(f"x11-programs-{n}-{what.lower().replace(' ', '-')}")
        said = desk("for i in $(seq 150); do systemctl --user -q is-active lab-draws || break; sleep 1; done; tail -n 4 ~/lab-draws")
        v.r.check(seen >= size // 2 and bool(re.search(good, said, re.M)), f"{what}: {seen} points of the screen are new, its window has {size}; {' / '.join(said.splitlines())[-300:]}")

    v.out(program_of("tgos", "/usr/bin/steam", "--unit=lab-steam", 1800))
    steam_asks_for_an_account(v, windows)
    v.lab("vm-display.py", v.name, "key", "shift")               # the screen may have gone dark
    wait(3)
    v.picture("x11-programs-6-steam")
    v.out("systemctl --user stop lab-steam")

    v.r.check(bool(before) and servers() == before, f"Xwayland is the process that it was at the start: {servers()}")
    crashed = v.answer("coredumpctl list --no-pager --no-legend 2>&1 | grep -E 'Xwayland|kwin_wayland'; journalctl --user -b --no-pager -o cat -t kwin_wayland_wrapper -t kwin_wayland | grep -A2 'Fatal server error'; true")
    v.r.check(not crashed, f"and nothing of it has crashed since the start{': ' + crashed if crashed else ''}")
    v.r.say("--- what KWin and Xwayland wrote:\n" + v.out("journalctl --user -b --no-pager -o cat -t kwin_wayland_wrapper -t kwin_wayland | grep -iE 'xwayland|\\(EE\\)|\\(WW\\)' | sort | uniq -c | sort -rn | head -20"))


# Rules of the firewall as people's programs set them: Docker and Podman (address translation), VPN programs (marks, locks for one program), Android in Waydroid, libvirt, ufw, fail2ban.
RULES = {
    "iptables and ip6tables": """for t in iptables ip6tables; do
        $t -t nat -A POSTROUTING -m comment --comment lab -j MASQUERADE
        $t -t nat -A PREROUTING -p tcp -m addrtype --dst-type LOCAL -m multiport --dports 80,443 -j REDIRECT --to-ports 8080
        $t -t mangle -A FORWARD -p tcp --tcp-flags SYN,RST SYN -j TCPMSS --clamp-mss-to-pmtu
        $t -t mangle -A OUTPUT -m owner --uid-owner 1000 -j MARK --set-mark 7
        $t -t mangle -A OUTPUT -m mark --mark 7 -j CONNMARK --save-mark
        $t -t mangle -A PREROUTING -m connmark --mark 7 -j CONNMARK --restore-mark
        $t -t mangle -A POSTROUTING -p udp --dport 68 -j CHECKSUM --checksum-fill
        $t -A OUTPUT -m cgroup --path user.slice -j ACCEPT
        $t -A INPUT -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
        $t -A INPUT -m limit --limit 3/min -j LOG --log-prefix lab
        $t -A INPUT -p tcp -m recent --name lab --set -m hashlimit --hashlimit-above 5/sec --hashlimit-name lab -j DROP
        $t -A FORWARD -m physdev --physdev-is-bridged -j ACCEPT
        $t -A OUTPUT -p udp -m policy --dir out --pol ipsec -j ACCEPT
        $t -A OUTPUT -p udp -m u32 --u32 0x0=0x0 -j NFQUEUE --queue-num 1
        $t -t raw -A PREROUTING -m rpfilter --loose -j ACCEPT
        $t -t raw -A OUTPUT -o lo -j CT --notrack
        $t -t mangle -A PREROUTING -p tcp -m socket --transparent -j ACCEPT
        $t -A OUTPUT -m quota --quota 1000000 -m state --state NEW -j NFLOG --nflog-group 1
        $t -A OUTPUT -m bpf --bytecode '1,6 0 0 1,' -j ACCEPT
        $t -A INPUT -j REJECT
        done; ipset create lab hash:ip; iptables -A INPUT -m set --match-set lab src -j DROP""",
    "ebtables, by the name of a card": "ebtables -A FORWARD -i lab0 -p IPv4 --ip-proto udp -j DROP",
    "nftables": """nft -f - <<'END'
        table inet lab {
            flowtable fast { hook ingress priority 0; devices = { lo }; }
            chain in { type filter hook input priority 0; ct state established,related accept; fib daddr type local tcp dport 22 limit rate 5/minute log accept; socket transparent 1 accept; meta l4proto udp queue num 1; reject; }
            chain out { type route hook output priority 0; meta skuid 1000 ct mark set 7; quota over 10 mbytes drop; }
            chain pass { type filter hook forward priority 0; meta l4proto tcp flow add @fast; }
            chain nat { type nat hook postrouting priority 100; masquerade; }
            chain way { type nat hook prerouting priority -100; tcp dport 80 redirect to :8080; }
            chain tp { type filter hook prerouting priority -150; meta l4proto tcp tproxy to :9040; }
        }
        table bridge lab {
            chain f { type filter hook forward priority 0; iifname "lab0" meta mark set 1; ether type ip accept; }
        }
END""",
}


# Closed, asked for, and still not to be seen when the lab's VM opens the files again: hv_sock is for a virtual machine of Hyper-V, ryzen_smu for the management unit in an AMD
# processor, and the two of vsock come only when the kernel has no socket of that kind yet (in a VM systemd has loaded one; `what-programs-get-of-virtual-machines` looks at these).
NOT_IN_THIS_VM = {"hv_sock", "ryzen_smu", "vsock_loopback", "vmw_vsock_vmci_transport"}
# Closed modules that no request of this case brings: no alias, or only a rule, a call or a tunnel that it does not make
UNASKED = {"act_meta_mark", "act_meta_skbprio", "act_meta_skbtcindex", "l2tp_eth", "tipc", "tipc_diag", "dlm", "vhba", "nf_nat_sip", "nf_nat_amanda", "nf_nat_h323"}
DRIVES = {"ext4": "ext4", "btrfs": "btrfs", "xfs": "xfs", "f2fs": "f2fs", "vfat": "vfat", "exfat": "exfat", "ntfs": "fuseblk", "hfsplus": "hfsplus", "jfs": "jfs", "udf": "udf"}


@case("KI-263", 20)
def disks_that_a_person_or_a_program_brings(v: Edge):
    """The driver for CDEmu's virtual drives is closed, systemd's image mounter answers root only, and rare file systems are closed (D-235, D-236). All usual drives still open with the
    desktop's disk service. With the owner's empty files everything is back: then a program without root shows a disk, which is mounted without a password. The image mounter lets it in too; there SELinux is
    the wall behind the socket, and with SELinux's walls taken down in this VM the kernel reads the partition table in the program's file."""
    loaded = lambda: set(v.answer("cut -d' ' -f1 /proc/modules").split())
    files = ("/etc/modprobe.d/tgos-closed-virtual-drives.conf", "/etc/modprobe.d/tgos-closed-file-systems.conf", "/etc/systemd/system/systemd-mountfsd.socket.d/50-tgos-root-only.conf")

    def disk(kind: str, how: str = "") -> str:
        """A new file system in a file, as a loop device: its name."""
        said = v.out(f"cd /var/tmp && truncate -s 512M lab-{kind} && d=$(sudo losetup -f --show lab-{kind}) && sudo mkfs.{kind} {how} $d >lab-mkfs 2>&1 && sudo udevadm settle && echo $d || tail -5 lab-mkfs")
        if not re.fullmatch(r"/dev/loop\S+", said.strip()):       # it becomes part of a command
            raise Failed(f"no disk with {kind}: {said}")
        return said.strip()

    def desktop() -> None:
        v.restart()
        v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")

    def opens(kind: str, how: str = "") -> None:
        d = disk(kind, "-F" if kind == "ntfs" else "-q" if kind == "jfs" else "")
        said = v.out(f"sudo udisksctl mount --no-user-interaction -b {d} 2>&1; findmnt -no FSTYPE {d}; sudo udisksctl unmount -b {d} 2>&1; sudo losetup -d {d}")
        good = DRIVES[kind] in said.splitlines()
        v.r.check(good, f"a drive with {kind} opens{how}" + ("" if good else f": {said[-500:]}"))

    def image() -> tuple[str, bool]:
        """A program of the person at the screen asks systemd to mount a file with a partition table: what it is told, and whether the kernel read that table (it writes ` loop0: p1`)."""
        said = v.out("cd /var/tmp && truncate -s 64M lab-parts && printf 'label: gpt\n,,linux-root-x86-64\n' | sfdisk -q lab-parts && systemd-run --user --pipe --wait -q "
                     "timeout 60 varlinkctl --no-ask-password --push-fd=/var/tmp/lab-parts call /run/systemd/io.systemd.MountFileSystem io.systemd.MountFileSystem.MountImage "
                     "'{\"imageFileDescriptor\":0}' 2>&1 | tail -3")
        return said.strip(), bool(v.answer("journalctl -k -b --no-pager -o cat | grep -E '^ ?loop[0-9]+: p1'"))

    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    desktop()
    v.r.check(v.ssh("test -e /etc/modules-load.d/vhba.conf && ! test -e /dev/vhba_ctl")[0] == 0 and "vhba" not in loaded(),
              "Bazzite's line asks for the driver of virtual drives at the start, and it is not loaded")
    v.r.say(v.out("systemctl is-active systemd-modules-load; journalctl -b --no-pager -o cat -u systemd-modules-load | grep -i vhba"))
    said, read = image()
    v.r.check(not read and "Failed to connect" in said, f"a program asks systemd to mount an image file and is not let in, and the kernel does not read the file's partition table: {said}")
    for kind in DRIVES:
        opens(kind)
    for kind in ("nilfs2", "minix"):
        d = disk(kind)
        code, said = v.ssh(f"sudo udisksctl mount --no-user-interaction -b {d} 2>&1")
        v.r.check("Error mounting" in said and kind not in loaded(), f"one with {kind} does not: {said.strip()[-300:]}")
        v.r.check(v.ssh(f"sudo modprobe {kind} && sudo mount {d} /mnt && sudo umount /mnt && sudo losetup -d {d}")[0] == 0, f"until root loads {kind} by its name")
    v.verdict()

    v.out(f"sudo mkdir -p {files[2].rsplit('/', 1)[0]}; sudo touch {' '.join(files)}")
    desktop()
    v.r.check("vhba" in loaded(), "with the owner's empty files the driver of virtual drives is loaded at the start")
    said, read = image()
    v.r.check(not read and "Failed to connect" not in said, f"systemd's image mounter lets the program in, and SELinux keeps the kernel from its file: {said}")
    v.r.say(v.out("sudo journalctl -b --no-pager -o cat | grep 'avc:  denied' | grep -E 'mountfsd|mountwork' | sort -u | tail -5"))
    v.out("sudo setenforce 0")
    said, read = image()
    v.r.check(read, f"without SELinux the kernel reads the partition table in the program's file: {said}")
    v.out("sudo setenforce 1")
    opens("ntfs", ", also where the kernel's second driver for Windows disks is open")
    v.r.check("ntfs" not in loaded(), "and that driver was not used")
    v.out(f"cd /var/tmp && truncate -s 64M lab-shown && mkfs.ext4 -q -L lab-shown lab-shown && echo {base64.b64encode(VIRTUAL_DRIVE.encode()).decode()} | base64 -d > lab-virtual-drive.py")
    said = v.out("cd /var/tmp && (python3 -I lab-virtual-drive.py lab-shown 40 >lab-name 2>&1 &) ; sleep 10; d=$(head -1 lab-name); ls -l $d; "
                 "systemd-run --user --pipe --wait -q udisksctl mount --no-user-interaction -b $d 2>&1; findmnt -no SOURCE,FSTYPE,OPTIONS $d; systemd-run --user --pipe --wait -q udisksctl unmount -b $d 2>&1; cat lab-name")
    v.r.check(re.search(r"^Mounted /dev/\S+ at /run/media/\S+/lab-shown", said, re.M) is not None, f"a program without root shows a disk, and the disk service mounts it without a password:\n{said}")
    v.out(f"sudo rm {' '.join(files)}")
    desktop()
    v.r.check(v.ssh("! test -e /dev/vhba_ctl")[0] == 0 and "vhba" not in loaded() and "Failed to connect" in image()[0], "without the files both are closed again")
    v.verdict()


@case("KI-265", 10)
def the_mainboards_bus(v: Edge):
    """The bus of the memory modules and board controllers belongs to root, until the owner opens it or has OpenRGB (D-237). The lab's PC has such a bus (q35's SMBus). A program only opens it
    here, and nothing is ever sent over it."""
    opens = 'import os, sys; os.close(os.open(sys.argv[1], os.O_RDWR)); print("opened")'

    def desktop() -> None:
        v.restart()
        v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")

    def program() -> str:
        """What a program of the person at the screen is told when it opens the bus."""
        name = v.out("basename $(dirname $(grep -l '^SMBus I801' /sys/class/i2c-dev/*/name | head -1))").strip()
        if not re.fullmatch(r"i2c-\d+", name):
            raise Failed(f"this PC shows no SMBus: {name}")
        return v.out(f"systemd-run --user --pipe --wait -q python3 -I -c '{opens}' /dev/{name} 2>&1 | tail -1; getfacl -cp /dev/{name} | tr '\\n' ' '")

    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    desktop()
    said = program()
    v.r.check("PermissionError" in said, f"a program may not open the memory modules' bus: {said}")
    v.r.say(v.out("ujust tgos-mainboard-bus; ls -l /var/lib/tgos/mainboard-bus-asked; systemctl show -p Result,ConditionResult tgos-mainboard-bus.service"))
    v.out("sudo /usr/libexec/tgos/tgos-mainboard-bus on && sudo udevadm settle")
    said = program()
    v.r.check(said.startswith("opened"), f"once the owner has opened it, a program may, without a restart: {said}")
    v.out("sudo /usr/libexec/tgos/tgos-mainboard-bus off && sudo udevadm settle")
    said = program()
    v.r.check("PermissionError" in said, f"after `off` it may not, without a restart: {said}")
    desktop()
    said = program()
    v.r.check("PermissionError" in said, f"nor after a restart: {said}")
    v.out("mkdir -p ~/Applications && touch ~/Applications/OpenRGB_1.0_x86_64.AppImage && sudo rm /var/lib/tgos/mainboard-bus-asked")
    desktop()
    said = program()
    v.r.check(said.startswith("opened"), f"on a PC with OpenRGB the first start with this rule leaves it open: {said}")
    v.verdict()


ASKED = {"org.spice-space.lowlevelusbaccess": 2, "org.fedoraproject.FirewallD1.all": 2, "org.fedoraproject.FirewallD1.config": 2, "org.fedoraproject.FirewallD1.direct": 2, "org.fedoraproject.FirewallD1.policies": 2,
         "org.freedesktop.fwupd.update-internal": 2, "org.freedesktop.machine1.register-machine": 2, "org.freedesktop.login1.set-reboot-to-boot-loader-entry": 2,
         "org.freedesktop.login1.reboot": 0, "org.fedoraproject.FirewallD1.config.info": 0, "org.projectatomic.rpmostree1.client-management": 0, "org.freedesktop.fwupd.update-internal-trusted": 0}


@case("KI-266", 12)
def what_root_does_without_a_password(v: Edge):
    """A program of the logged-in administrator asks root for things that need the password now (D-239): polkit is asked for each, and five are tried for real, all of which 0.1.8 gives. The start of an
    update, and what root itself does, need none. The keyboard is one that the lab plugs in; a program only asks for its node here and reads nothing from it."""
    def program(command: str) -> str:
        return v.out(f"echo {base64.b64encode(command.encode()).decode()} | base64 -d > lab-asks.sh; systemd-run --user --pipe --wait -q timeout 90 bash $PWD/lab-asks.sh 2>&1")

    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf; sudo mkdir -p /etc/systemd/system/uupd-manual.service.d; "
          "printf '[Service]\nExecStart=\nExecStart=/usr/bin/echo lab-update\n' | sudo tee /etc/systemd/system/uupd-manual.service.d/99-lab.conf")
    v.off()
    v.start("-device qemu-xhci,id=xhci -device usb-kbd,bus=xhci.0,port=1")
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")

    said = program(f"for a in {' '.join(ASKED)}; do pkcheck --action-id $a --process $$ >/dev/null 2>&1; echo \"$a $?\"; done")
    got = dict(line.split() for line in said.splitlines() if re.fullmatch(r"\S+ \d+", line))
    for action, want in ASKED.items():
        v.r.check(got.get(action) == str(want), f"polkit {'wants the password' if want else 'says yes'}: {action} ({got.get(action, said[-200:])})")

    where = v.out("cd /sys/bus/usb/devices; for d in *; do grep -qs Keyboard $d/product && printf '%s %s ' $(cat $d/busnum $d/devnum); done").strip()
    if not re.fullmatch(r"\d+ \d+", where):
        raise Failed(f"this PC shows no USB keyboard: {where}")
    node = "/dev/bus/usb/{:03d}/{:03d}".format(*map(int, where.split()))
    said = v.out(f"getfacl -cp {node}")
    v.r.check("group::" in said and not re.search(r"^user:\w+:", said, re.M), f"the keyboard's USB node belongs to root: {' '.join(said.split())}")
    helper = "/usr/libexec/spice-gtk-x86_64/spice-client-glib-usb-acl-helper"
    said = program(f"test -x {helper} && echo there; (echo '{where}'; sleep 6) | timeout 8 {helper} & sleep 4; getfacl -cp {node}; wait")
    v.r.check("there" in said.split() and "group::" in said and not re.search(r"^user:\w+:", said, re.M), f"and the USB helper does not give it to a program: {' '.join(said.split())}")

    # Straight to firewalld: firewall-cmd asks polkit for "all" before it changes something, and the base always wanted a password for that
    bus = "busctl --system --timeout=10 call -- org.fedoraproject.FirewallD1 /org/fedoraproject/FirewallD1 org.fedoraproject.FirewallD1"
    # firewalld answers nobody while it waits for a password, up to 60 s
    port = "for i in $(seq 9); do said=$(sudo firewall-cmd --query-port=4/tcp 2>&1); case $said in yes|no) break;; esac; sleep 10; done; echo $said"
    said = program(f"{bus}.zone addPort sssi '' 4 tcp 0")
    open_now = v.out(port, 200)
    root = v.out(f"sudo {bus}.zone addPort sssi '' 4 tcp 0 2>&1; {port}; sudo firewall-cmd --remove-port=4/tcp")       # the same call works for who may make it
    v.r.check(open_now == "no" and root.split()[-2:] == ["yes", "success"], f"a program does not open a port in the firewall, and root does: {open_now}, {said[-200:]}; root: {root[-200:]}")
    said = program(f"{bus}.direct passthrough sas ipv4 2 -S INPUT")
    answers = v.out(port, 200)
    root = v.out(f"sudo {bus}.direct passthrough sas ipv4 2 -S INPUT 2>&1")
    v.r.check("-P INPUT" not in said and answers in ("yes", "no") and "-P INPUT" in root, f"nor does firewalld run iptables for it, but for root: {said[-200:]}; root: {root[-200:]}")
    said = program("systemctl --no-ask-password stop uupd.service && echo stopped; systemctl --no-ask-password set-property --runtime uupd.service IPAddressDeny=any && echo cut-off")
    deny = v.answer("systemctl show -P IPAddressDeny uupd.service")
    v.r.check(deny == "" and not {"stopped", "cut-off"} & set(said.split()) and said.count("nteractive authentication") >= 2, f"a program does not stop the daily update, and does not cut it off from the network: {deny!r}, {said[-400:]}")

    unit = "busctl --system --allow-interactive-authorization=no call org.freedesktop.systemd1 /org/freedesktop/systemd1/unit/uupd_2dmanual_2eservice org.freedesktop.systemd1.Unit"
    said = program(f"{unit} Ref && echo free; {unit} Stop s replace && echo stopped")
    v.r.check("free" in said.split() and "stopped" not in said.split(), f"systemd remembers the update by hand for a program that waits for its end, without a question, and does not stop it: {said}")
    said = program("/usr/libexec/uupd-update; echo ended-$?")
    v.r.check("lab-update" in said.split() and "ended-0" in said.split(), f"the updater app's program starts an update and sees its end: {said[-300:]}")
    said = v.out("sudo firewall-cmd --add-port=4/tcp; sudo firewall-cmd --query-port=4/tcp; sudo firewall-cmd --remove-port=4/tcp")
    v.r.check(said.split() == ["success", "yes", "success"], f"root changes the firewall as before: {said}")
    answer = base64.b64encode(b"pkcheck --action-id org.fedoraproject.FirewallD1.config --process $$ -u --enable-internal-agent; echo answer-$?").decode()
    said = v.out(f"echo \"$USER:lab-word\" | sudo chpasswd; echo {answer} | base64 -d > lab-answer.sh; (sleep 5; echo lab-word; sleep 5) | timeout 60 python3 -I -c 'import pty; pty.spawn([\"bash\", \"lab-answer.sh\"])'")
    v.r.check("answer-0" in said, f"with the administrator's password polkit says yes: {said[-400:]}")
    said = v.answer("journalctl -b -o cat --no-pager -u polkit.service | grep -iE 'error|exception'")
    v.r.check(said == "", f"polkit complains about no rules file: {said}")
    v.verdict()


@case("12.8 KI-261", 15)
def networks_that_people_use(v: Edge):
    """Closed modules (D-220 to D-224) must not stop the networks of containers, VPN programs, Waydroid and common firewall scripts. Needs the internet for one small container. In Protected Gaming Mode
    the kernel guards (D-264) refuse a container without root a network that podman made, until whoever needs it opens the part."""
    closed = set(re.findall(r"^blacklist (\S+)$", v.answer("cat /usr/lib/modprobe.d/tgos-closed-*.conf"), re.M))
    loaded = lambda: closed & set(v.answer("cut -d' ' -f1 /proc/modules").split())
    v.r.check(v.out("sudo firewall-cmd --state && sudo firewall-cmd --reload").split() == ["running", "success"], "firewalld runs, and reads its rules again")
    code, said = v.ssh("podman network create lab && podman run --rm --network lab quay.io/prometheus/busybox:latest true 2>&1; e=$?; podman network rm -f lab; exit $e", 600)
    v.r.check(code != 0 and "Operation not permitted" in said, "Protected Gaming Mode: a container of the user gets no network of its own" + ("" if code else ", but it did"))
    v.out(OPEN_NETWORK_TOOLS)
    for who, sudo, port in (("root", "sudo ", 8081), ("the user", "", 8082)):
        v.out(f"{sudo}podman network create lab; {sudo}podman run -d --name lab --network lab -p {port}:80 quay.io/prometheus/busybox:latest sh -c 'echo lab-page >/tmp/index.html; httpd -f -p 80 -h /tmp'", 600)
        wait(5)
        page = v.out(f"curl -s -m 20 http://127.0.0.1:{port}/index.html")
        name = v.out(f"{sudo}podman run --rm --network lab quay.io/prometheus/busybox:latest wget -T 20 -qO- http://lab/index.html", 300)
        v.r.check((page, name) == ("lab-page", "lab-page"), f"a container of {who} in a network of its own answers on the PC's port, and by its name: {(page, name)}")
        v.out(f"{sudo}podman rm -f lab; {sudo}podman network rm lab")
    v.out(CLOSE_NETWORK_TOOLS)
    v.out("sudo ip netns add lab; sudo ip netns exec lab ip link set lo up")
    for what, rules in RULES.items():
        code, said = v.ssh(f"echo {base64.b64encode(('set -e' + chr(10) + rules).encode()).decode()} | base64 -d | sudo ip netns exec lab bash -x 2>&1")
        v.r.check(code == 0, f"rules of {what} can be set" + ("" if code == 0 else f": {said[-800:]}"))
    tee = "sudo ip netns exec lab iptables -t mangle -A PREROUTING -j TEE --gateway 192.0.2.1"
    v.r.check(v.ssh(tee)[0] in range(1, 124) and v.ssh(f"sudo modprobe xt_TEE && {tee} && sudo ip netns exec lab iptables -t mangle -F && sudo rmmod xt_TEE")[0] == 0,
              "and a rule with a closed part (TEE) is refused, for root too, until root loads the part by its name")
    v.out("sudo nmcli con add type dummy ifname lab1 con-name lab1 ipv4.method shared ipv4.addresses 10.77.0.1/24 ipv6.method disabled")
    code, said = v.ssh("sudo nmcli con up lab1 2>&1 && sleep 2 && sudo nft list ruleset | grep -A9 nm-shared-lab1")
    v.r.check(code == 0 and "masquerade" in said, "NetworkManager shares the internet with another device, as a hotspot does" + ("" if code == 0 else f": {said[-800:]}"))
    v.out("sudo nmcli con delete lab1")
    wire = "[Interface]\nPrivateKey = KEY\nAddress = 10.9.0.2/24\n[Peer]\nPublicKey = PEER\nAllowedIPs = 0.0.0.0/0\nEndpoint = 192.0.2.1:51820\n"
    v.out(f"printf '{wire}' | sed \"s|KEY|$(wg genkey)|; s|PEER|$(wg genkey | wg pubkey)|\" | sudo install -m 600 /dev/stdin /etc/wireguard/lab.conf")
    code, said = v.ssh("sudo ip netns exec lab wg-quick up lab 2>&1")
    v.r.check(code == 0, "WireGuard takes the whole traffic, with its firewall rules" + ("" if code == 0 else f": {said[-800:]}"))
    v.out("sudo ip netns exec lab wg-quick down lab; sudo ip netns del lab; sudo rm /etc/wireguard/lab.conf")
    code, said = v.ssh("sudo bash -x /usr/lib/waydroid/data/scripts/waydroid-net.sh start 2>&1")
    v.r.check(code == 0 and "waydroid0" in v.out("ip -br link"), "Waydroid's network starts" + ("" if code == 0 else f": {said[-800:]}"))
    v.out("sudo bash /usr/lib/waydroid/data/scripts/waydroid-net.sh stop")
    v.r.check(v.ssh("bwrap --ro-bind / / --unshare-net ip -br address show lo | grep 127.0.0.1")[0] == 0, "a sandbox without network (as Flatpak makes them) starts")
    v.r.check(not (here := loaded()), f"and none of the {len(closed)} closed modules was loaded{': ' + ', '.join(sorted(here)) if here else ''}")
    v.verdict()


def black_box(v: Edge, watches: bool = True) -> None:
    """At each start from the next one on, and a PC's limit for a device. Without WATCHES only the limit: the box sends the event of a device that has not come again, and so ends a wait."""
    unit = ("[Unit]\nDefaultDependencies=no\nBefore=shutdown.target\nConflicts=shutdown.target\n[Service]\nExecStart=/usr/bin/bash /etc/lab-black-box.sh\n"
            "[Install]\nWantedBy=sysinit.target\n")
    for name, text in (*((("/etc/lab-black-box.sh", BLACK_BOX), ("/etc/systemd/system/lab-black-box.service", unit)) if watches else ()),
                       ("/etc/systemd/system.conf.d/99-lab-device.conf", f"[Manager]\nDefaultDeviceTimeoutSec={90 * SLOWER:.0f}s\n")):      # as on a PC; the lab's 15 minutes hide what follows
        v.out(f"sudo mkdir -p {name.rsplit('/', 1)[0]}; echo {base64.b64encode(text.encode()).decode()} | base64 -d | sudo tee {name} >/dev/null")
    v.out("sudo restorecon -R /etc/systemd; sudo systemctl daemon-reload")
    if watches:
        v.out("sudo restorecon /etc/lab-black-box.sh; sudo systemctl enable lab-black-box.service")


@case("KI-232", 0)
def starts_until_one_waits(v: Edge):
    """Starts of one version for --hours, and a black box in the first that waits for a device. It was made for KI-232, whose wait needs the first start of an update (E-590), so it cannot show that
    one; it stays for devices that are missed in another way."""
    black_box(v)
    end, times, box = time.time() + v.hours * 3600, [], ""
    for _ in range(int(v.hours * 120)):                    # a start takes more than half a minute
        if time.time() > end or box:
            break
        v.restart()
        times.append(float(v.out("systemctl show -P UserspaceTimestampMonotonic") or 0) / 1e6)
        times[-1] = float(v.out("systemctl show -P FinishTimestampMonotonic") or 0) / 1e6 - times[-1]
        if len(times) == 1:
            v.r.check(v.out("systemctl show -P ActiveEnterTimestampMonotonic lab-black-box") not in ("", "0"), "the black box runs at each start")
        box = v.out("journalctl -b -o cat --no-pager -u lab-black-box.service | sed -n '/^LAB-BLACK-BOX at/,/^LAB-BLACK-BOX end/p' | grep .")
        box = box if "BLACK-BOX at" in box else ""
    times.sort()
    v.r.say(f"{len(times)} starts; from systemd's beginning to the end: {times[0]:.0f} s at least, {times[len(times) // 2]:.0f} s in the middle, {times[-1]:.0f} s at most")
    if box:
        v.r.say(box + "\n--- the journal of this start\n" + v.out("sudo cat /var/lib/lab-black-box.journal"))
    v.r.check(not box, "no start waited for a device")


# Gives the update that is loaded the state that a stopped walk of tgos-verity-migrate leaves: its image requires fs-verity, and of the repository's files only those have it whose names are
# below UPTO (the walk of that time went by name, and names are hashes). A FILE is then given fs-verity too ("with"), or it is the only thing that is changed: it loses its own ("without").
# "marked": the mark (D-214) is set by hand, because without it a start requires nothing. fs-verity cannot be taken from a file, so "without" puts a copy in its place.
# "pause" SHARE MARK SECONDS changes nothing: within SECONDS it stops the walk itself where that SHARE of the files has fs-verity, as if the PC restarted there. "as-it-is" only says how things are.
# What it says of the image and of the walk is looked up, not repeated from the words that it was given. T is the kernel's letter for a process that was stopped, and - is no process.
AS_A_STOPPED_WALK_LEFT_IT = r"""
import bisect, importlib.machinery, importlib.util, os, subprocess, sys, time
upto, how, mark, *files = sys.argv[1:]
loader = importlib.machinery.SourceFileLoader("walk", "/usr/libexec/tgos/tgos-verity-migrate")
walk = importlib.util.module_from_spec(importlib.util.spec_from_loader("walk", loader))
loader.exec_module(walk)
if why_not := walk.writable_sysroot(walk.run):
    raise SystemExit(why_not)
top, deployments = "/sysroot/ostree/repo/objects", "/sysroot/ostree/deploy/default/deploy"
images = [f"{deployments}/{d}/.ostree.cfs" for d in os.listdir(deployments) if os.path.exists(f"{deployments}/{d}/.ostree.cfs")]
image = max(images, key=lambda p: os.stat(p).st_ctime)
objects = sorted((d + e.name, e.inode()) for d in os.listdir(top) for e in os.scandir(f"{top}/{d}") if e.name.endswith(".file") and e.is_file(follow_symlinks=False))
def at(name):
    return f"{top}/{name[:2]}/{name[2:]}"
def give(name):
    fd = os.open(f"{top}/{name[:2]}", os.O_RDONLY | os.O_DIRECTORY)
    try:
        return walk.enable_verity(fd, name[2:])
    finally:
        os.close(fd)
def has(name):
    return walk.verity_state(at(name)) == "enabled"
def named(path):
    inode = os.stat(image.removesuffix(".ostree.cfs") + path).st_ino
    return next(n for n, i in objects if i == inode)
def the_walk():
    pid = subprocess.run(["systemctl", "show", "-P", "MainPID", "tgos-verity-migrate.service"], check=True, capture_output=True, text=True).stdout.strip()
    try:
        with open(f"/proc/{pid}/stat") as f:
            return f.read().rpartition(")")[2].split()[0]
    except FileNotFoundError:
        return "-"
looks = upto in ("pause", "as-it-is")
if upto == "pause":                          # it looks at 400 files at most, because the walk goes on meanwhile
    some, end = [n for n, _ in objects[::len(objects) // 400 + 1]], time.monotonic() + float(files.pop())
    while sum(map(has, some)) < float(how) * len(some):
        if time.monotonic() > end:
            raise SystemExit(f"the walk does not come to {how} of the files")
        time.sleep(0.1)
    subprocess.run(["systemctl", "kill", "--signal=SIGSTOP", "tgos-verity-migrate.service"], check=True)
    while the_walk() not in "T-" and time.monotonic() < end:
        time.sleep(0.1)
said = {give(name) for name, _ in objects if name < upto} - {"enabled", "had"} if not looks else set()
for name in map(named, files):
    if how == "with":
        said |= {give(name)} - {"enabled", "had"}
    else:
        subprocess.run(["cp", "--preserve=all", at(name), at(name) + ".lab"], check=True)
        os.rename(at(name) + ".lab", at(name))
if mark == "marked":
    os.chmod(image, os.stat(image).st_mode | 0o1000)
print("; ".join(f"{path} is {named(path)[:8]}, {'has fs-verity' if has(named(path)) else 'has none'}" for path in ("/usr/lib64/libgcc_s.so.1", "/usr/lib/systemd/system-generators/zram-generator", "/usr/lib64/libblkid.so.1", "/usr/lib/systemd/system/emergency.service", "/usr/lib/udev/rules.d/99-systemd.rules", "/usr/lib/systemd/systemd-pcrextend")))
without = [n for n, _ in objects if not has(n)]
print(f"without fs-verity: {len(without)} of {len(objects)} files, the first {min(without, default='-')[:8]}; the newest image: {walk.verity_state(image)}, {'marked' if os.stat(image).st_mode & 0o1000 else 'not marked'}; the walk: {the_walk()}; not possible: {sorted(said)}")
if not looks:
    subprocess.run(["sync"])
"""
# A start gets as far as the unit for /dev/zram0 with the first two of those files: PID 1 needs libgcc_s, and zram-generator makes the unit. Then udev has to tell systemd of the device. systemd-udevd
# is not even started without libblkid, because systemd needs libmount for its mount namespace, and libmount needs libblkid. Without libblkid nothing is mounted either, and the start ends in emergency
# mode before anybody waits for long, unless emergency.service cannot be read too. Udev's own rules say which devices systemd is told of. And without systemd-pcrextend no phase of the start can be
# measured into the TPM, and systemd's units for that restart the PC when they fail (FailureAction=reboot-force): after four such starts the version before is started.
FOR_UDEVD, FOR_EMERGENCY, FOR_SYSTEMD, FOR_THE_TPM = "/usr/lib64/libblkid.so.1", "/usr/lib/systemd/system/emergency.service", "/usr/lib/udev/rules.d/99-systemd.rules", "/usr/lib/systemd/systemd-pcrextend"
# How the update's start goes on when it requires fs-verity, in the build of E-413 (`how_it_ended`), and whether it waits for /dev/zram0; what the walk had reached; and the files that are given or
# taken fs-verity. The names of the six files are b524..., a8cf..., ed24..., ec42..., c5f1... and f265... there. At b8 each start takes as long as at c0, but the console names no wait.
# At fe, with the last 1,319 files left, a start does not go the same way each time: a login without a working rpm-ostree, or none at all. So it is not in the list.
UPDATE_RUNS, OLDER_RUNS, NO_END = "the update runs", "the version before runs", "neither login nor emergency shell"
STOPPED_WALKS = ((OLDER_RUNS, True, "c0", "with"), (OLDER_RUNS, False, "b8", "with"), (OLDER_RUNS, False, "f0", "with"), (OLDER_RUNS, True, "e0", "with"), (OLDER_RUNS, True, "d0", "with"),
                 ("Kernel panic", False, "b0", "with"), (OLDER_RUNS, True, "c0", "with", FOR_SYSTEMD), (OLDER_RUNS, False, "80", "with"))
SINGLE_FILES = ((NO_END, True, "g", "without", FOR_UDEVD, FOR_EMERGENCY), (EMERGENCY, True, "g", "without", FOR_SYSTEMD), (EMERGENCY, False, "g", "without", FOR_UDEVD),
                (OLDER_RUNS, False, "g", "without", FOR_THE_TPM), (UPDATE_RUNS, False, "g", "with"))
PAUSED_WALKS = 0.75, 0.4, 0.72, 0.9, 0.76, 0.6


def in_the_pc(v: Edge, *words: str) -> str:
    return v.out(f"base64 -d <<<{base64.b64encode(AS_A_STOPPED_WALK_LEFT_IT.encode()).decode()} | sudo python3 -I - {' '.join(words)}", 1800)


def waits(said: str) -> bool:
    """For the compressed memory, and long: systemd gives a device 90 s, and names one on the console after a few."""
    return any("zram0" in device and int(seconds) >= 60 * SLOWER for device, seconds in re.findall(r"(\S+) (\d+) s(?:,|$)", said.partition("waited for: ")[2]))


def how_it_ended(v: Edge, said: str) -> str:
    """A PC whose update cannot start goes back to the version before after a few starts, and that comes to a login too: so it is asked which one runs."""
    if not said.startswith("login"):
        return said.partition(" after ")[0]
    v.up()
    now = v.names().split(" | ")[0]
    return UPDATE_RUNS if now == "*good" and ", at start" not in said else OLDER_RUNS if now.startswith("*") and now != "*good" and ", at start" in said else f"a login{', not at the first start,' if ', at start' in said else ','} but {now}"


def the_walk_is_held(said: str) -> bool:
    """From what in_the_pc says: the walk stands still, and it has left files without fs-verity."""
    return re.search(r"without fs-verity: [1-9]\d* of \d+ files.*; the walk: T;", said) is not None


def lacks(files: str) -> list[bool]:
    """From what in_the_pc says of the six files: which of them have no fs-verity."""
    found = re.findall(r" is [0-9a-f]{8}, (has fs-verity|has none)", files)
    if len(found) != 6:
        raise Failed(f"no answer about the six files: {files[-600:]}")
    return [x == "has none" for x in found]


def before_any_walk(v: Edge) -> None:
    """The PC right after its installation, as in E-413: only there have the files no fs-verity. `edge-base` is no such state when the walk was quick or the first update slow."""
    v.revert("installed")
    v.start()
    v.lab("image-update-test.sh", "guest-trust", VM=v.name)
    v.serve("good")
    v.out("sudo systemctl disable --now uupd.timer")
    black_box(v, watches=False)


def loaded(v: Edge) -> None:
    v.r.say(v.out(f"sudo bootc switch --enforce-container-sigpolicy {ADDRESS} 2>&1 | tail -1", 1800))
    if not v.r.check(any(e["staged"] and e["digest"] == v.images["good"] for e in v.menu()), f"the first update is loaded ({v.names()})"):
        raise Failed("without the update there is nothing to start")


def stopped_walk(v: Edge, upto: str, how: str, mark: str, files: list[str], seconds: float = 330) -> tuple[str, str, list[bool]]:
    """The first update is loaded with its files in the state of AS_A_STOPPED_WALK_LEFT_IT, and started: the state's name, what the console said of the start, and which of the six files had none."""
    before_any_walk(v)
    # one by one: asked for several units, systemd 262's systemctl stops none when it does not know one, and the older builds have no path unit
    said = v.out("for u in timer path service; do sudo systemctl stop tgos-verity-migrate.$u; done 2>&1; systemctl is-active tgos-verity-migrate.timer tgos-verity-migrate.service; "
                 "sudo ostree config --repo=/sysroot/ostree/repo set ex-integrity.fsverity maybe")
    v.r.check([x in ("inactive", "failed") for x in said.split()[-2:]] == [True, True], f"no walk goes on beside the case: {' '.join(said.split())[:300]}")
    loaded(v)
    what = f"the walk stopped at {upto}" + (f", {how} {' '.join(files)}" if files else "")
    state = in_the_pc(v, upto, how, mark, *files)
    v.r.say(f"=== {what}\n{state}")
    said = v.restart_and_watch(seconds)
    what_the_console_says_of_it(v, 60)
    return what, said, lacks(state)


def what_the_console_says_of_it(v: Edge, most: int) -> None:
    for n, start in enumerate(v.starts(most), 1):
        v.r.say(f"--- the console, the end of start {n}:\n{start}")


def what_the_pc_says_of_it(v: Edge) -> None:
    if v.ssh("true", 15)[0] == 0:
        v.r.say(f"--- the version that runs: {v.names()}")
        v.r.say("--- " + v.out("cat /proc/swaps; systemctl show -P ActiveState dev-zram0.device"))
        v.r.say("--- " + v.out("journalctl -b -o short-monotonic --no-hostname --no-pager | grep -iE 'zram|fs-verity|rules file|Input/output' | cut -c1-300 | head -40"))


def they_go_on_like_that(v: Edge, states: tuple) -> None:
    for ends, long, upto, how, *files in states[:v.rounds]:
        what, said, _ = stopped_walk(v, upto, how, "marked", files, 720)
        v.r.check((now := how_it_ended(v, said)) == ends and waits(said) == long, f"{what}: {said}; {now}")
        what_the_pc_says_of_it(v)


@case("KI-232", 120)
def a_start_whose_files_have_no_fs_verity_yet(v: Edge):
    """The cause of KI-232: what a protected start does when the walk of tgos-verity-migrate has stopped at a place, and the update requires fs-verity all the same, as before D-214.
    Since 0.1.9 no start of a person's PC is like that: the mark is set by hand here. --rounds: how many of STOPPED_WALKS."""
    they_go_on_like_that(v, STOPPED_WALKS)


@case("KI-232", 60)
def a_start_with_single_files_without_fs_verity(v: Edge):
    """Which files decide it: the same with fs-verity on every file but one or two. --rounds: how many of SINGLE_FILES."""
    they_go_on_like_that(v, SINGLE_FILES)


@case("KI-232", 25)
def a_start_after_a_walk_that_stopped(v: Edge):
    """Three of the same places without the mark, as a PC has them since D-214: the start requires no fs-verity, waits for no device and has its compressed memory."""
    for lacking, upto, how, *files in ((4, "c0", "with"), (4, "g", "without", FOR_SYSTEMD), (2, "g", "without", FOR_UDEVD, FOR_EMERGENCY)):
        what, said, without = stopped_walk(v, upto, how, "not-marked", files)
        v.r.check(without[lacking] and (now := how_it_ended(v, said)) == UPDATE_RUNS and not waits(said), f"{what}, and nothing requires fs-verity: {said}; {now if without[lacking] else 'the file has it'}")
        v.r.check("/dev/zram0" in v.out("cat /proc/swaps"), "the start has its compressed memory")


@case("KI-232", 90)
def an_update_during_the_first_walk(v: Edge):
    """As it came about in E-413, with nothing made by hand but the moment: two minutes after the first start tgos-verity-migrate begins its walk, an update is loaded, and the PC
    restarts before the walk has ended. The walk is held where a slower disk would have it by then (PAUSED_WALKS), --rounds times. With D-214 every round ends at the update's login; before it, few do."""
    for n in range(1, v.rounds + 1):
        before_any_walk(v)
        share = PAUSED_WALKS[(n - 1) % len(PAUSED_WALKS)]
        before = in_the_pc(v, "pause", str(share), "not-marked", f"{1500 * SLOWER:.0f}")
        v.r.say(f"=== round {n}: the walk is held where {share:.0%} of the files have fs-verity\n" + before)
        loaded(v)
        after = in_the_pc(v, "as-it-is", "with", "not-marked")
        v.r.say("when the update is loaded:\n" + after)
        v.r.check(the_walk_is_held(before) and the_walk_is_held(after), "the walk is held, and files are left without fs-verity")
        said = v.restart_and_watch(330)
        if not v.r.check((now := how_it_ended(v, said)) == UPDATE_RUNS and not waits(said), f"round {n}: {said}; {now}"):
            what_the_console_says_of_it(v, 60)
            what_the_pc_says_of_it(v)


# A window of somebody's desktop that stays open, as the dashboard does: a shell with polkit's own text agent. The file ask-N ("MODE WHO WORD") is the N-th click on the change of the mode. When polkit
# asks, the window picks WHO, if polkit takes a word of theirs, and types WORD; answer-N gets what stood in it, and how pkexec ended.
WINDOW = r"""import os, pty, re
os.chdir("/var/tmp/lab-window")
SHELL = 'pkttyagent --process $$ & sleep 3; n=1; while :; do until [ -e ask-$n ]; do sleep 0.3; done; pkexec /usr/libexec/tgos/tgos-mode $(cut -d" " -f1 ask-$n); echo "click $n ended with $?."; n=$((n+1)); done'
pid, tty = pty.fork()
if not pid:
    os.execvp("bash", ["bash", "-c", SHELL])
n, said, seen = 1, "", 0
while True:
    said += os.read(tty, 4096).decode(errors="replace")
    new = said[seen:]
    if re.search(r"authenticate as \(1-\d+\): $", new) or re.search(r"Password: ?$", new):
        _, who, word = open(f"ask-{n}").read().split()
        place = re.search(rf"(\d+)\.\s+(?:[^\r\n]*\()?{who}\)?\r?\n", new)
        seen = len(said)
        os.write(tty, ((place[1] if place else "1") if "authenticate as (1-" in new[-40:] else word).encode() + b"\n")
    elif f"click {n} ended with " in new and new.rstrip().endswith("."):
        with open(".answer", "w") as f:
            f.write(said)
        os.rename(".answer", f"answer-{n}")
        n, said, seen = n + 1, "", 0
"""


@case("13.3 KI-415 D-375", 20)
def a_yes_is_for_one_change(v: Edge):
    """Somebody who is an administrator changes the mode in a window that stays open, with their password. The next change in that window asks again. Then their rights are taken away, and the window is
    still open: their password is refused, and the owner's works. GRUB's own memory says what was changed. Then "Run attestation" without a network: it fails at once, nothing is sent when the network
    is back, and a new request reaches the verifier once. The verifier's own log says what it was asked.
    The rights go before the question comes. A question that was open already is not part of this case."""
    action, own, owners = "org.tgos.mode.switch", "lab-admins-word", "lab-owners-word"
    clicks = []

    def click(mode: str, who: str, word: str) -> tuple[str, str]:
        """How pkexec ended, and what stood in the window."""
        clicks.append(mode)
        n = len(clicks)
        said = v.answer(f"cd /var/tmp/lab-window; echo '{mode} {who} {word}' >.ask; mv .ask ask-{n}; for i in $(seq 90); do [ -e answer-{n} ] && break; sleep 1; done; cat answer-{n}")
        if not (ended := re.search(rf"click {n} ended with (\d+)\.", said)):
            raise Failed(f"the window does not answer: {said[-600:]}")
        return ended[1], said

    def chosen() -> str:
        """The entry that GRUB starts once, from its own memory: General mode's, or none."""
        return v.answer("sudo grub2-editenv - list | grep ^next_entry=; true").strip()

    def asked() -> list[str]:
        """What the verifier was asked since this case started it, from its own log."""
        said = run("journalctl", "-u", "tgos-verifier-edge.service", "--since", begun, "-o", "cat", "--no-pager").stdout
        if "[verifier] listening on " not in said:
            raise Failed(f"the verifier's log cannot be read: {said[-300:]}")
        return re.findall(r'"POST (/v1/sessions(?:/[^/ "]+/evidence)?) ', said)

    v.out(f"sudo useradd -m -G wheel lab-admin; printf 'lab-admin:{own}\n%s:{owners}\n' $USER | sudo chpasswd; mkdir -m 1777 /var/tmp/lab-window; echo {base64.b64encode(WINDOW.encode()).decode()} | base64 -d >/var/tmp/lab-window.py")
    begun = time.strftime("%F %T")
    attest = own_verifier(v)
    try:
        v.out(f"sudo mkdir -p /etc/tgos; printf 'VERIFIER_URL=http://10.0.2.2:8089\nVERIFIER_PUBLIC_KEY={attest.key}\nALLOW_INSECURE_HTTP=yes\n' | sudo tee /etc/tgos/attestation.conf")
        opens_by_itself(v, "lab-admin")
        v.restart()
        v.r.check(len(desktops_of(v, "lab-admin")) == 1 and shown(v) == "Class=user LockedHint=no", f"an administrator's desktop is open at the screen: {shown(v)}")
        v.r.say(v.out(program_of("lab-admin", "exec python3 -I /var/tmp/lab-window.py", "--unit=lab-window")))

        code, said = click("general", "lab-admin", own)
        v.r.check(code == "0" and f"AUTHENTICATING FOR {action}" in said and chosen() == "next_entry=tgos-general-0", f"the administrator's password changes the mode: exit {code}, {chosen()}\n{said}")
        code, said = click("protected", "lab-admin", "not-the-word")
        v.r.check(code == "127" and f"AUTHENTICATING FOR {action}" in said and "AUTHENTICATION FAILED" in said and chosen() == "next_entry=tgos-general-0",
                  f"the next change in the same window asks again, and without the password nothing changes: exit {code}, {chosen()}\n{said}")
        now = v.answer("sudo gpasswd -d lab-admin wheel >/dev/null; id -nG lab-admin; pgrep -c -u lab-admin -f '[l]ab-window.py'").split()
        v.r.check(now == ["lab-admin", "1"], f"they are no administrator anymore, and the window is still open: {now}")
        code, said = click("protected", "lab-admin", own)
        v.r.check(code == "127" and "AUTHENTICATION FAILED" in said and chosen() == "next_entry=tgos-general-0", f"now their password is refused, and nothing changes: exit {code}, {chosen()}\n{said}")
        code, said = click("protected", "tgos", owners)
        v.r.check(code == "0" and chosen() == "", f"the owner's password changes the mode in it: exit {code}, {chosen() or 'no entry for one start'}\n{said}")
        said = v.answer(f"journalctl -b -u polkit.service -o cat --no-pager | grep 'FAILED to authenticate .*{action} .*owned by unix-user:lab-admin'; true").splitlines()
        v.r.check(len(said) == 2, f"polkit's own log has the two refusals: {said}")

        # As on a PC that was started without a network: systemd has not seen one yet. It comes back while a request that waits for it would still wait. NetworkManager's own unit waits only until
        # NetworkManager has started, so one of the lab's waits for a way out, and lab-waits shows that something that waits for the network does wait. The words go into a file, because the
        # journal would file those of the person's program under the person's own systemd.
        ask = program_of("lab-admin", f"{TRIGGER} attest; echo ended-$?")
        v.out(f"""sudo tee /run/lab-offline.sh >/dev/null <<'EOF'
exec >/run/lab-offline.txt 2>&1; sleep 2; trap 'nmcli networking on; systemctl start --no-block network-online.target' EXIT
units=/run/systemd/system; mkdir -p $units/network-online.target.d
printf '%s\\n' '[Unit]' Wants=lab-online.service After=lab-online.service >$units/network-online.target.d/lab.conf
printf '%s\\n' '[Service]' Type=oneshot RemainAfterExit=yes "ExecStart=/usr/bin/bash -c 'until ip route show default | grep -q .; do sleep 0.2; done'" >$units/lab-online.service; systemctl daemon-reload
nmcli networking off; systemctl stop network-online.target NetworkManager-wait-online.service
for i in $(seq 20); do [ -z "$(ip route show default)" ] && break; sleep 0.5; done
echo "ways out: $(ip route show default | wc -l)"; since=$(date +%s)
systemd-run -q --no-block --unit=lab-waits -p Wants=network-online.target -p After=network-online.target true
( {ask}; echo "after $(( $(date +%s) - since )) s" ) & sleep 20; echo "wait for the network: $(systemctl list-jobs --no-legend | grep -c lab-waits)"; cat /run/tgos/attest-last.json; echo; nmcli networking on; wait
EOF
sudo systemd-run -q --unit=lab-offline bash /run/lab-offline.sh""")
        for _ in range(40):
            wait(5)
            if v.ssh("systemctl is-active lab-offline.service", 15)[1] in ("inactive", "failed"):
                break
        said = v.answer("cat /run/lab-offline.txt")
        took = re.search(r"ended-([1-9]\d*)\nafter (\d+) s", said)
        v.r.check({"ways out: 0", "wait for the network: 1"} <= set(said.splitlines()) and took is not None and int(took[2]) < 15 and "verifier unreachable" in said, f"without a network \"Run attestation\" fails at once, and says why:\n{said}")
        wait(60)
        waits = v.answer("curl -s -m 10 http://10.0.2.2:8089/healthz >/dev/null && echo there; systemctl list-jobs --no-legend | grep tgos-attest; true")
        v.r.check(waits == "there" and asked() == [], f"a minute after the network is back nothing waits, and the verifier was asked nothing: {waits}, {asked()}")
        said, got = v.answer(ask + "; jq -r .state /run/tgos/attest-last.json").split(), asked()
        v.r.check(said == ["ended-0", "met_on_virtual_tpm"] and got.count("/v1/sessions") == 1 and len(got) == 2, f"a new request reaches it, once, and it takes the PC for a virtual one: {said}, {got}")
        v.verdict()
    finally:
        end_verifier(v)


@case("KI-267", 10)
def services_of_root_that_ask_nobody(v: Edge):
    """Three services of root that ask nobody for a password (D-240): Waydroid's, on a PC without Waydroid, ratbagd, which writes into mice, and cardwired, which hides graphics cards from
    programs. They are only asked how they are, and cardwired is given a setting that it has already; nothing is loaded from the internet, and the VM has no such mouse."""
    waydroid = "busctl --system --timeout=60 call id.waydro.Container /ContainerManager id.waydro.ContainerManager GetSession 2>&1; systemctl show -P ActiveState waydroid-container.service"
    said = v.out(waydroid)
    v.r.check(said.split()[-1:] == ["inactive"] and "not initialized" not in said, f"a program does not get Waydroid's service started on a PC without Waydroid: {said[-300:]}")
    ratbag = "busctl --system --timeout=60 get-property org.freedesktop.ratbag1 /org/freedesktop/ratbag1 org.freedesktop.ratbag1.Manager APIVersion 2>&1"
    said = v.out(f"sudo -u nobody {ratbag}")
    v.r.check("ccess denied" in said, f"an account that is not in wheel does not reach ratbagd: {said[-300:]}")
    said = v.out(ratbag)
    v.r.check(re.fullmatch(r"i \d+", said.strip()) is not None, f"the administrator's programs reach it, for Piper: {said[-300:]}")
    bus, setting = "busctl --system --timeout=60", "org.opengamingcollective.cardwire /org/opengamingcollective/cardwire org.opengamingcollective.cardwire.Config AutoApplyGpuState"
    said = v.out("sudo -u nobody cardwire list 2>&1; echo ended $?")
    v.r.check(said.split()[-2:] == ["ended", "0"], f"an account that is not in wheel sees the graphics cards: {said[-300:]}")
    now = v.out(f"sudo -u nobody {bus} get-property {setting} 2>&1").strip()
    if v.r.check(re.fullmatch("b (true|false)", now) is not None, f"and cardwired's settings: {now[-300:]}"):
        said = v.out(f"sudo -u nobody {bus} set-property {setting} {now} 2>&1; echo ended $?")
        v.r.check("ccess denied" in said, f"but it does not change them: {said[-300:]}")
        said = v.out(f"{bus} set-property {setting} {now} 2>&1; echo ended $?")
        v.r.check(said.split()[-2:] == ["ended", "0"], f"the administrator's programs do: {said[-300:]}")
    entry = v.out("grep ^Exec= /usr/share/applications/Waydroid.desktop; ls -l /usr/libexec/tgos/tgos-waydroid 2>&1")
    v.r.check("Exec=/usr/libexec/tgos/tgos-waydroid\n" in entry and "-rwxr-xr-x" in entry, f"Waydroid's menu entry says how to set it up: {entry[-300:]}")
    v.out("sudo mkdir -p /var/lib/waydroid; sudo touch /var/lib/waydroid/waydroid.cfg")
    said = v.out(waydroid)
    v.r.check(said.split()[-1:] == ["active"] and "not initialized" in said, f"once root has made Waydroid's settings, its service starts and answers: {said[-300:]}")
    v.out("sudo systemctl stop waydroid-container.service; sudo rm -r /var/lib/waydroid")
    v.verdict()


# What an ordinary program may mount in a user namespace of its own: every file system that the kernel knows is tried once.
MOUNTS = """mkdir -p /tmp/lab-m
for t in $(awk '{print $NF}' /proc/filesystems | sort -u); do
  timeout 20 unshare -Urmpinf sh -c "mount -t $t none /tmp/lab-m" 2>/dev/null && printf '%s ' "$t"
done"""
OLD_MOUNT = "import ctypes; c = ctypes.CDLL(None, use_errno=True); print('answer', c.mount(b'none', b'/tmp/lab-m', b'binder', 0, None), ctypes.get_errno())"


@case("KI-268", 10)
def androids_driver_and_programs(v: Edge):
    """Android's driver binder is built into Fedora's kernel, and a program without root reaches it by mounting binderfs in a user namespace of its own (D-241). It is only mounted here, by both
    ways of mounting, and never opened."""
    state = v.out("systemctl is-active tgos-kernel-guards.service; journalctl -b -o cat -u tgos-kernel-guards.service")
    v.r.check(state.split()[:1] == ["active"], f"the guard is in: {state[-600:]}")
    said = v.out("systemctl show -P ActiveEnterTimestampMonotonic tgos-kernel-guards.service; systemctl show -P ExecMainStartTimestampMonotonic systemd-logind.service")
    when = [int(x) for x in said.split() if x.isdecimal()]
    v.r.check(len(when) == 2 and 0 < when[0] <= when[1], f"and it was before logind, which starts what lingering accounts have: {' '.join(said.split())} microseconds after the kernel")
    may = v.out(MOUNTS).split()
    v.r.say(f"a program without root mounts, in a user namespace of its own: {' '.join(may)}")
    v.r.check("tmpfs" in may and "proc" in may, "what containers and Flatpak need is among them")
    v.r.check("binder" not in may, "a program without root does not get Android's driver")
    said = v.out(f'unshare -Urm python3 -c "{OLD_MOUNT}" 2>&1')
    v.r.check(said.split() == ["answer", "-1", "1"], f"nor by the older way to mount: {said[-300:]}")
    said = v.out("sudo unshare -m sh -c 'mount -t binder none /tmp/lab-m && ls /tmp/lab-m' 2>&1")
    v.r.check("binder-control" in said.split(), f"root still mounts it, as Waydroid does: {' '.join(said.split())[-300:]}")
    said = v.out("bwrap --unshare-all --ro-bind / / --proc /proc --dev /dev --tmpfs /tmp echo inside 2>&1")
    v.r.check(said.strip() == "inside", f"the sandbox of Flatpak and Steam starts: {said[-300:]}")
    v.verdict()


_spec = importlib.util.spec_from_file_location("small_kernel_vm", REPO / "lab/small-kernel-vm.py")     # what each program should be told, in one place
kernel_doors = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(kernel_doors)


@case("12.8 KI-313 KI-380", 20)
def kernel_parts_that_no_game_needs(v: Edge):
    """Performance counters, the kernel's encryption, multipath TCP, network tools in user namespaces (D-264), and tunnels, IPsec's set-up and rare parts of the network (D-341): what programs get from them on a whole PC, in both modes, and what goes on. The same
    questions as in lab/small-kernel-vm.py, with the same answers; here systemd, SELinux and the image's own settings are around the kernel."""
    doors = base64.b64encode((REPO / "lab/guest/kernel-doors.py").read_bytes()).decode()
    ways = {"program": "python3 -I /var/tmp/kernel-doors.py '{} program'", "namespace": "python3 -I /var/tmp/kernel-doors.py '{} namespace' own",
            "root": "sudo python3 -I /var/tmp/kernel-doors.py '{} root'", "root's namespace": "sudo python3 -I /var/tmp/kernel-doors.py \"{} root's namespace\" own"}

    def ask(when: str, what: str, protected: bool, who: tuple[str, ...] = tuple(ways)) -> None:
        said = v.out(f"echo {doors} | base64 -d >/var/tmp/kernel-doors.py; " + "; ".join(ways[w].format(when) + " 2>&1" for w in who))
        got = kernel_doors.answers("\n" + said + "\n")
        wrong = kernel_doors.unexpected(got, [(when, w) for w in who], protected, kernel_doors.ON_A_PC)
        v.r.check(not wrong, f"{what}: {len(got)} answers as they should be" + ("".join("\n  " + w for w in wrong) if wrong else "") + ("" if got else f": {said[-600:]}"))

    guards = "sudo systemctl restart tgos-kernel-guards.service; systemctl is-active tgos-kernel-guards.service; sudo ls /sys/fs/bpf | grep tgos | xargs"
    for protected in (True, False):
        mode = "Protected Gaming Mode" if protected else "General Mode"
        v.r.check(f"Current boot: {'protected' if protected else 'general'}" in v.out("tgos mode status"), mode)
        said = v.out("systemctl is-active tgos-kernel-guards.service; journalctl -b -o cat -u tgos-kernel-guards.service")
        v.r.check(said.split()[:1] == ["active"], f"{mode}: the guards are in: {said[-900:]}")
        ask("after", f"{mode}, with the guards", protected)
        said = v.out("unshare -Urn ip link add lab type sit remote 10.9.9.9 2>&1; python3 -c 'import socket; socket.socket(24, 1)' 2>&1 | tail -1; echo loaded $(lsmod | grep -cE '^(sit|pppox) ')")
        v.r.check(said.split()[-2:] == ["loaded", "0"], f"{mode}: a program without root does not make the kernel load a tunnel or a rare kind of network: {said[-400:]}")
        v.r.say("rare kinds of networks that are there already, because something else loaded them: " + " ".join(v.out("sudo dmesg | grep -oE 'NET: Registered PF_.*'; lsmod | grep -E '^(qrtr|vsock|pppox|xfrm_user) '").split()))
        two_routers = ("c=$(ip -o -4 route show default | head -1 | sed -E 's/.* dev ([^ ]+).*/\\1/'); sudo ip -6 route add default metric 5000 nexthop via fe80::a dev $c nexthop via fe80::b dev $c; "
                       "pasta --config-net -- ip -6 route 2>&1 | tee /tmp/lab-ways; grep -q 'nexthop via fe80::b' /tmp/lab-ways && podman run --rm --network=pasta quay.io/podman/hello 2>&1; sudo ip -6 route del default metric 5000")
        made = "podman network create lab-net 2>&1; podman run --rm --network=lab-net quay.io/podman/hello 2>&1 | head -4; podman network rm lab-net 2>&1"
        for name, command, wanted in (("the sandbox of Flatpak and Steam, with a network of its own", "bwrap --unshare-all --ro-bind / / --proc /proc --dev /dev --tmpfs /tmp echo inside 2>&1", "inside"),
                                      ("a container without root and its network", "podman run --rm --network=pasta quay.io/podman/hello 2>&1", "Hello Podman World"),
                                      *[("a container on a network that podman made", made, "Hello Podman World")] * (not protected),
                                      ("a container without root on a PC with two routers", two_routers, "Hello Podman World"),
                                      ("the devices of containers", "unshare -Urn sh -c 'ip link add lab0 type veth peer name lab1 && ip link add lab2 type bridge && ip link add lab3 link lab0 type macvlan && ip link add lab4 type wireguard && echo all made' 2>&1", "all made"),
                                      ("a tunnel that root sets up", "sudo ip link add lab-sit type sit remote 10.9.9.9 2>&1 && sudo ip link del lab-sit && echo it is made", "it is made"),
                                      ("the firewall of the PC", "sudo firewall-cmd --reload 2>&1; sudo nft list ruleset | grep -c 'table inet firewalld'", "success"),
                                      ("a capture of packets by root", "sudo timeout 10 tcpdump -c 1 -i lo -n port 22 2>&1 & sleep 3; timeout 2 bash -c '</dev/tcp/127.0.0.1/22' 2>/dev/null; wait", "1 packet captured")):
            said = v.out(command, 600)
            v.r.check(wanted in said, f"{mode}: {name} goes on" + ("" if wanted in said else f": {said[-500:]}"))
        if protected:
            v.r.say(f"{mode}: a container on a network that podman made: " + " ".join(v.out(made, 600).split())[-400:])
            v.out("sudo tgos mode general")
            v.restart()
    v.out("sudo mkdir -p /etc/tgos; cd /etc/tgos && sudo touch programs-may-use-perf programs-may-use-crypto-sockets programs-may-use-mptcp programs-may-use-network-tools programs-may-use-android-driver")
    v.r.say(v.out(guards))
    ask("opened", "with the owner's five empty files", False, ("program", "namespace"))
    v.out("cd /etc/tgos && sudo rm programs-may-use-*")
    v.r.say(v.out(guards))
    ask("again", "without them", False, ("program", "namespace"))
    refused = [x for x in refused_by_selinux(v).splitlines()                    # the kernel keeps 15 letters of a program's name
               if "tgos-kernel-gua" in x or "bpf" in x and not A_FILTER_OF_ITS_OWN.search(x)]
    v.r.check(not refused, "SELinux refused nothing of it" + (": " + refused[0][:600] if refused else ""))
    v.restart()                                                                # General Mode was for one start
    v.verdict()


@case("KI-385", 15)
def memory_of_games(v: Edge):
    """In Protected Gaming Mode no program reads the memory of a game that it did not start, an administrator's neither (D-345). In General Mode both an administrator and a program of the same account
    do, the latter where the game runs in a container of its own, as Steam starts Proton's games. What has to go on: crash reports, a debugger with the program that it started, Easy Anti-Cheat's place."""
    tool = base64.b64encode((REPO / "lab/guest/memory-guard-init.py").read_bytes()).decode()
    at = "python3 -I /var/tmp/lab-memory.py"
    games = {"a game": f"{at} game", "a game in a container": f"bwrap --unshare-user --dev-bind / / {at} game"}
    memory = ("process_vm_readv", "/proc/PID/mem", "attach", "take a file")
    guard = "/usr/libexec/tgos/tgos-memory-guard"
    for protected in (True, False):
        mode = "Protected Gaming Mode" if protected else "General Mode"
        v.r.check(("Current boot: protected" in v.answer("tgos mode status")) == protected, mode)
        v.out(f"echo {tool} | base64 -d >/var/tmp/lab-memory.py; sudo loginctl enable-linger $USER")
        said = v.answer("sudo grep -ao 'tgos-posture:[^\"]*' /run/log/systemd/tpm2-measure.log; journalctl -b -o short-monotonic -u tgos-memory-guard.service --no-pager")
        v.r.say(said)
        v.r.check((";guard=on" in said and "no program reaches the memory" in said) == protected, f"{mode}: the guard is {'in, and PCR 11 says so' if protected else 'not in'}")
        rc, text = v.ssh(f"sudo {guard} check 2>&1")
        v.r.check(rc == (0 if protected else 1), f"{mode}: tried again on the running system: exit {rc}: {text.strip()[-300:]}")
        for name, command in games.items():
            v.out(f"systemctl --user reset-failed lab-game 2>/dev/null; systemd-run --user --unit=lab-game {command}")
            wait(3)
            where = (v.out("journalctl --user -u lab-game -o cat --no-pager | grep -E '^[0-9]+ [0-9]+$' | tail -1").split() + ["0", "0"])[:2]
            for who, before in (("a program of the same account", ""), ("root", "sudo "), ("root in the place of Easy Anti-Cheat", "sudo systemd-run --quiet --pipe --wait --unit=easyanticheat_eos.service ")):
                said = v.out(f"{before}{at} look '{who}' {' '.join(where)} 2>&1")
                got = {m[1]: m[2] for m in re.finditer(r"^now: [^:]+: (.+): (\S+)$", said, re.M)}
                open_ = "Easy" in who or not protected and (who == "root" or "container" in name)
                right = all((got.get(way) == "yes") == open_ for way in memory) and len(got) == 5 and got.get("look at its maps") == "yes"
                v.r.check(right, f"{mode}: {who} {'reads' if open_ else 'does not read'} {name}'s memory, and sees its maps as crash reports do: {got or said[-400:]}")
            v.out("systemctl --user stop lab-game")
        said = v.out("cd /var/tmp && python3 -I -c 'import ctypes, faulthandler; ctypes.string_at(0)'; sleep 8; sudo coredumpctl --no-pager info -1 2>&1 | head -60", 120)
        v.r.check("Signal: 11 (SEGV)" in said and re.search(r"#[0-9]+ +0x\w+ \S+", said) is not None, f"{mode}: a crash is reported with its stack: {' '.join(said.split())[-300:]}")
        said = v.out("env -u DEBUGINFOD_URLS gdb -nx -batch -ex starti -ex 'info registers rip' /usr/bin/true </dev/null 2>&1 | tail -3", 120)
        v.r.check("rip " in said, f"{mode}: a debugger runs a program that it starts: {said}")
        rc, said = v.ssh("sudo mkdir -p /run/lab-debugfs && sudo mount -t debugfs none /run/lab-debugfs 2>&1 && sudo umount /run/lab-debugfs")
        v.r.check((rc == 0) != protected and (rc == 0 or re.search("permission denied|not permitted", said) is not None), f"{mode}: root and the drivers' debugging files, which show the graphics card's memory (D-348): {said.strip()[-200:] or 'they are there'}")
        said = v.out("systemctl is-active sys-kernel-debug.mount")
        v.r.check(said == ("inactive" if protected else "active"), f"{mode}: systemd mounts them only where that is allowed: {said}")
        said = v.out("sleep 60 & sudo env -u DEBUGINFOD_URLS gdb -nx -batch -p $! -ex 'info registers rip' </dev/null 2>&1 | tail -3; kill $!", 120)
        v.r.check(("ptrace: Operation not permitted" if protected else "rip ") in said, f"{mode}: root's debugger with a program that runs already: {' '.join(said.split())[-200:]}")
        refused = [x for x in refused_by_selinux(v).splitlines() if "tgos-memory-guard" in x or "bpf" in x and not A_FILTER_OF_ITS_OWN.search(x)]
        v.r.check(not refused, f"{mode}: SELinux refused nothing of it" + (": " + refused[0][:600] if refused else ""))
        if protected:
            v.r.say(v.out("systemd-analyze; sudo tgos status --json | python3 -c 'import json, sys; [print(c[\"id\"], c[\"status\"], c[\"detail\"][:300]) for c in json.load(sys.stdin)[\"checks\"] if c[\"id\"] in (\"PM-2\", \"K-13\")]'"))
            v.out("sudo tgos mode general")
            v.restart()
    v.out("printf '%s 0 0\\n' 'debugfs /sys/kernel/debug debugfs defaults' 'tracefs /sys/kernel/debug/tracing tracefs defaults' | sudo tee -a /etc/fstab")
    v.restart()                                                                # General Mode was for one start
    said = v.out("tgos mode status; systemctl show -p ActiveState,Result,FragmentPath sys-kernel-debug.mount sys-kernel-debug-tracing.mount; findmnt -n /sys/kernel/debug")
    v.r.check("Current boot: protected" in said and said.count("ActiveState=inactive") == said.count("Result=success") == said.count("FragmentPath=/run/systemd/generator/") == 2 and "debugfs" not in said,
              f"Protected Gaming Mode: with lines for debugfs and tracefs below it in /etc/fstab the PC starts, without the two (KI-550): {' '.join(said.split())[-300:]}")
    v.verdict()


@case("KI-385", 60)
def windows_games_and_the_guard_of_the_memory(v: Edge):
    """Proton with the guard (D-345): Direct3D 9 to 12, and a Windows program that writes and reads the memory of another one, which Wine's server does for it (lab/proton-test.sh). Then the service of Easy
    Anti-Cheat is installed, started and removed with Epic's own commands (lab/eac-service-test.sh). Needs the internet, and a compiler for Windows programs on this machine."""
    if not shutil.which("x86_64-w64-mingw32-gcc"):
        run("apt-get", "install", "-y", "-qq", "--no-install-recommends", "gcc-mingw-w64-x86-64", timeout=900)
    v.r.check("Current boot: protected" in v.out("tgos mode status") and ";guard=on" in v.out("sudo grep -ao 'tgos-posture:[^\"]*' /run/log/systemd/tpm2-measure.log"), "Protected Gaming Mode, and the guard is in")
    p = run(REPO / "lab/proton-test.sh", v.name, v.dir / "proton", timeout=3000)
    v.r.say(p.stdout[-12000:])
    v.r.check(p.returncode == 0 and "RESULT: PASS" in p.stdout and "xproc_mem pass" in p.stdout.lower(), f"Proton's five tests: exit {p.returncode}")
    p = run(REPO / "lab/eac-service-test.sh", v.name, timeout=900)
    v.r.say(p.stdout[-14000:])
    v.r.check("installer exit code: 0" in p.stdout and "uninstaller exit code: 0" in p.stdout, "Easy Anti-Cheat's service can be installed and removed")
    v.verdict()


GUEST = {name: base64.b64encode((REPO / "lab/guest" / name).read_bytes()).decode() for name in ("redirects.py", "filter-cost.py", "filter-cost.c", "usb-reader.py", "usb-phone.py")}


@case("KI-317", 20)
def settings_of_the_kernel_that_the_base_leaves_open(v: Edge):
    """Two settings (D-270). A router that tells the PC to send its traffic elsewhere is not obeyed: the case builds a small network with two real routers beside the PC's own. The numbers in a program's filter are
    hidden in the machine code that the kernel makes of it: the case measures what that costs, and looks that programs with a filter work."""
    v.out("cd /var/tmp && " + " && ".join(f"echo {text} | base64 -d >lab-{name}" for name, text in GUEST.items()) + " && gcc -O2 -o lab-filter-cost lab-filter-cost.c && chmod 755 lab-filter-cost")
    every = "cd /proc/sys/net && grep -H . ipv4/conf/*/accept_redirects ipv6/conf/*/accept_redirects"

    def way(what: str, more: str = "") -> dict:
        said = v.out(f"sudo python3 -I /var/tmp/lab-redirects.py {more} 2>&1").strip()
        v.r.say(f"--- {what}: {said[-900:]}")
        try:
            return json.loads(said.splitlines()[-1])
        except (IndexError, ValueError):
            return {}

    def moved(found: dict, *who: str) -> bool:
        """The way moved for these and no others, and the address answered over both."""
        return set(found) == {"IPv4", "IPv6"} and all((x["before"] != x["after"]) == (ip in who) and x["answers of 4"] == 4 for ip, x in found.items())

    cards = dict(line.rsplit(":", 1) for line in v.out(every).split())
    wrong = [name for name, value in cards.items() if value != "0"]
    v.r.check(len(cards) >= 8 and not wrong, f"no network card obeys a redirect: {len(cards)} settings" + (f", {len(wrong)} of them say yes: {' '.join(wrong)[:400]}" if wrong else ""))
    found = way("the image as it is")
    v.r.check(moved(found), "the first router says that another one is nearer, and the PC keeps its way; the address behind the second router answers all the same")
    v.r.check(moved(way("with the kernel's default for this one card", "obey"), "IPv4", "IPv6"), "with the kernel's default the same message moves the traffic, so it does arrive")
    v.out("old=$(cat /proc/sys/net/ipv4/ip_forward); sudo sysctl -qw net.ipv4.ip_forward=$((1 - old)); sudo sysctl -qw net.ipv4.ip_forward=0")
    again = way("after forwarding was on and off again")
    v.out("sudo systemctl restart systemd-sysctl.service")
    v.r.check(moved(again, "IPv4") and moved(way("after `systemctl restart systemd-sysctl`")), "switching forwarding on and off makes the PC obey over IPv4 again, as the settings' file says, and its remedy helps")
    harden = v.out("cat /proc/sys/net/core/bpf_jit_harden 2>&1; sudo cat /proc/sys/net/core/bpf_jit_harden").split()[-1]
    v.r.check(harden == "1", f"the numbers in the filters of programs without root are hidden (net.core.bpf_jit_harden = {harden})")
    said = v.out("grep -m1 'model name' /proc/cpuinfo; sudo python3 -I /var/tmp/lab-filter-cost.py /var/tmp/lab-filter-cost 15 2>&1; sudo cat /proc/sys/net/core/bpf_jit_harden", 900)
    v.r.say(f"--- what the filters cost:\n{said}")
    cost = {(m[1], m[2], m[3]): (float(m[4]), float(m[5])) for m in re.finditer(r"^(.+) \| \d+ steps \| user (\d+) \| bpf_jit_harden (\d) \| ([\d.]+) \| ([\d.]+) \| \d+$", said, re.M)}
    more = [cost[title, "1000", "1"][n] - cost[title, "1000", "0"][n] for title in ("rules like Flatpak's", "300 comparisons") for n in (0, 1)] if len(cost) == 12 else []
    v.r.check(bool(more) and max(more[:3]) < 30 and more[3] < 150 and said.split()[-1] == harden,      # a VM's clock jumps: these bounds only stop a filter that became many times slower
              "a filter costs a program little more: " + (", ".join(f"{x:+.1f}" for x in more) + " ns for one call (Flatpak's rules: a call allowed by its number, one looked at; the same for 300 comparisons)" if more else "not measured"))
    for name, command, wanted in (("a user's service with a filter runs", "systemd-run --user --quiet --wait --pipe -p SystemCallFilter=@system-service echo inside 2>&1", "inside"),
                                  ("and what its filter refuses is refused", "systemd-run --user --quiet --wait --pipe -p SystemCallFilter=~uname -p SystemCallErrorNumber=EPERM uname 2>&1", "Operation not permitted"),
                                  ("a container without root runs, with Podman's own filter", "podman run --rm quay.io/podman/hello 2>&1", "Hello Podman World")):
        said = v.out(command, 600)
        v.r.check(wanted in said, name + ("" if wanted in said else f": {said[-500:]}"))
    v.verdict()
    v.out("sed -n 's/ = 0$/ = 1/p' /usr/lib/sysctl.d/60-tgos-redirects.conf | sudo tee /etc/sysctl.d/60-tgos-redirects.conf; echo 'net.core.bpf_jit_harden = 0' | sudo tee /etc/sysctl.d/60-tgos-packet-filters.conf")
    v.restart()
    harden = v.out("sudo cat /proc/sys/net/core/bpf_jit_harden").strip()
    v.r.check(moved(way("with the kernel's own values in /etc/sysctl.d"), "IPv4", "IPv6") and harden == "0", f"the two files in /etc bring both defaults of the kernel back (net.core.bpf_jit_harden = {harden})")
    v.out("cd /etc/sysctl.d && sudo rm 60-tgos-redirects.conf 60-tgos-packet-filters.conf")


def opens_by_itself(v: Edge, who: str) -> None:
    """From the next start on WHO's desktop opens without a password: the lab's own setting."""
    v.out(f"sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser={who}\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")


def program_of(who: str, command: str, options: str = "--pipe --wait", seconds: int = 600) -> str:
    """The words for COMMAND as a program of WHO's own systemd, which ends it after SECONDS. Of the person at the screen polkit takes it for one of their desktop's programs, which it does not do with the lab's connection."""
    return (f"sudo -u {who} env XDG_RUNTIME_DIR=/run/user/$(id -u {who}) systemd-run --user -q {options} timeout {seconds} "
            f"bash -c 'echo {base64.b64encode(command.encode()).decode()} | base64 -d | bash' 2>&1")


def shown(v: Edge) -> str:
    """How the session at the PC's own screen stands."""
    return " ".join(sorted(v.out("loginctl show-session $(loginctl show-seat seat0 -p ActiveSession --value) -p Class -p LockedHint").split()))


def screen(v: Edge, command: str, wanted: str) -> None:
    said = v.out(f"sudo loginctl {command} 2>&1")
    for _ in range(20):
        if (now := shown(v)) == wanted:
            break
        wait(2)
    v.r.check(now == wanted, f"`loginctl {command}`: {now} {said}")


def beside(name: str):
    """A program of the lab as a module."""
    spec = importlib.util.spec_from_file_location(name, REPO / f"lab/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sleeping_windows, damaged_cards = beside("sleeping_windows"), beside("damaged_cards")


@case("12.4 KI-318 KI-505", 25)
def a_card_waits_until_the_pc_is_unlocked(v: Edge):
    """An SD card that is in at the start, and a disk with the name "steamgames" that is plugged in while the PC runs: the base has root check and mount both at once, also at the login screen and while the screen is locked.
    Now they wait until somebody has logged in or unlocked the screen (D-271), and are mounted then without a question. With the screen open nothing changes.
    A second card has NTFS and belongs to a Windows that is asleep: the base emptied its journal, now nothing is written on it (D-440). In a last start a built-in SATA disk has that name and belongs to such a Windows: it is left alone.
    (An eMMC disk, which the lab's QEMU may not have: evidence/fixes/windows-on-a-built-in-disk.)"""
    v.off()
    disks = {}
    asleep = v.dir / "edge-labasleep.raw"
    sleeping_windows.volume(asleep, "labasleep", "data", 64)
    as_left = hashlib.sha256(asleep.read_bytes()).hexdigest()
    for name in ("labcard", "steamgames"):
        disks[name] = v.dir / f"edge-{name}.raw"
        with disks[name].open("wb") as f:
            f.truncate(64 << 20)
        run("mkfs.ext4", "-q", "-F", "-L", name, disks[name], check=True)
    v.start(f"-device qemu-xhci,id=xhci -blockdev driver=raw,node-name=stick,file.driver=file,file.filename={disks['steamgames']} "
            f"-device sdhci-pci -blockdev driver=raw,node-name=card,file.driver=file,file.filename={disks['labcard']} -device sd-card,drive=card "
            f"-device sdhci-pci -blockdev driver=raw,node-name=asleep,file.driver=file,file.filename={asleep} -device sd-card,drive=asleep")
    waits = lambda name: v.out(f"pgrep -af '[t]gos-wait-for-unlock {name}' | grep -v bash.-c; journalctl -b --no-pager -o cat | grep -F 'is mounted when somebody'").strip()

    def mounted(name: str, seconds: int) -> str:
        return v.answer(f"for i in $(seq {seconds}); do at=$(findmnt -nro TARGET,FSTYPE -S LABEL={name}) && break; sleep 1; done; echo \"$at\"").strip()

    def plug() -> None:
        v.qmp("device_add", driver="usb-storage", id="stick", drive="stick", bus="xhci.0")

    def pull() -> None:
        v.out("sudo umount /dev/disk/by-label/steamgames 2>/dev/null; true")
        v.qmp("device_del", id="stick")

    v.out("sudo systemctl unmask plasmalogin.service")
    v.restart()
    v.r.check(v.ssh(OPENS.format("plasmalogin", "plasma-login-greeter"))[0] == 0 and shown(v) == "Class=greeter LockedHint=no", f"the login screen is open: {shown(v)}")
    v.r.check(v.ssh("test -b /dev/disk/by-label/labcard && test -b /dev/disk/by-label/labasleep")[0] == 0, "the PC sees both SD cards")
    at = mounted("labcard", 40)
    v.r.check(not at, f"nobody has logged in, and the SD card is not mounted{': ' + at if at else ''}")
    v.r.say(waits("mmcblk"))

    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    at = mounted("labcard", 60)
    v.r.check(at.endswith("ext4"), f"and the SD card is mounted: {at or 'no'}")
    at = v.answer("for i in $(seq 60); do at=$(findmnt -nro TARGET,FSTYPE,OPTIONS -S LABEL=labasleep) && break; sleep 1; done; echo \"$at\"").strip()
    v.r.check(" fuseblk ro," in at, f"the card of the Windows that is asleep is mounted read-only: {at or 'no'}")
    v.r.say(v.out("journalctl -b --no-pager -o cat | grep -E 'Mounted /dev|Skipping mounting|is not an SD card' | tail -20"))       # the base's script mounts one card at a time and gives up after 20 seconds without a word

    v.out("sudo systemctl stop tgos-devices-while-locked.service 2>/dev/null; true")      # it would keep the disk from the kernel altogether: this is about what comes after it
    plug()
    at = mounted("steamgames", 60)
    v.r.check(at.endswith("ext4"), f"with the screen open a disk with games is mounted as before: {at or 'no'}")
    pull()
    wait(5)
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    plug()
    at = mounted("steamgames", 40)
    v.r.check(not at and v.ssh("test -b /dev/disk/by-label/steamgames")[0] == 0, f"with the screen locked the PC sees the disk and does not mount it{': ' + at if at else ''}")
    v.r.say(waits("sd"))
    pull()
    wait(8)
    left = v.answer("pgrep -af '[t]gos-wait-for-unlock sd' | grep -v bash.-c; systemctl list-units --failed --no-legend --plain 'run-*'").strip()
    v.r.check(not left, f"the disk goes away again, and nothing waits for it anymore{': ' + left if left else ''}")
    plug()
    wait(10)
    at = mounted("steamgames", 1)
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    after = mounted("steamgames", 30)
    v.r.check(not at and after.endswith("ext4"), f"it comes back, and is mounted once the screen is unlocked: before {at or 'no'}, after {after or 'no'}")
    pull()
    wait(5)
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    v.out("sudo systemctl restart systemd-logind.service")
    wait(5)
    v.r.check(shown(v) == "Class=user LockedHint=no", f"logind has started again and does not know that the screen is locked: {shown(v)}")
    plug()
    at = mounted("steamgames", 20)
    v.r.check(not at and v.ssh("test -b /dev/disk/by-label/steamgames && pgrep -x kscreenlocker_g")[0] == 0,
              f"a disk still waits, because Plasma's lock screen is there{': ' + at if at else ''}")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    after = mounted("steamgames", 30)
    v.r.check(after.endswith("ext4"), f"and it is mounted once the screen is unlocked: {after or 'no'}")
    v.off()
    v.r.check(hashlib.sha256(asleep.read_bytes()).hexdigest() == as_left, "after three starts, one of them with a login, nothing on that Windows' card has changed")

    built_in = v.dir / "edge-builtin.raw"
    sleeping_windows.volume(built_in, "steamgames", "data", 64)
    as_left = hashlib.sha256(built_in.read_bytes()).hexdigest()
    v.start(f"-blockdev driver=raw,node-name=builtin,file.driver=file,file.filename={built_in} -device ide-hd,drive=builtin,bus=ide.3")
    said = v.answer("for i in $(seq 180); do journalctl -b --no-pager -o cat | grep -F 'is not an SD card or a USB disk' && break; sleep 1; done; sleep 10; findmnt -nro TARGET,FSTYPE,OPTIONS -S LABEL=steamgames; true")
    v.r.check("neither repaired nor mounted" in said and "/run/media" not in said, f"a built-in disk of a Windows that is asleep, with the name that the base looks for, is left alone: {said or 'no word of it'}")
    v.verdict()
    v.off()
    v.r.check(hashlib.sha256(built_in.read_bytes()).hexdigest() == as_left, "and nothing on it has changed")
    for disk in (asleep, built_in, *disks.values()):
        disk.unlink()
    v.start()



CARD_AT = "findmnt -nro TARGET,FSTYPE,OPTIONS -S LABEL="


@case("12.4 KI-513 KI-514", 30)
def cards_with_errors_and_cards_of_others(v: Edge):
    """A card with a photo that a repair would cut short opens read-only, nothing on it changes, and the person at the screen is told once (D-443). So do two with ext4, one on which photos have lost their entries and one with a damaged journal, and all names stay. The card of another computer was pulled out while something was written, and the only sound copy of its top folder is in the journal: it opens as usual, and that folder keeps its rights. An empty one can
    be written to. A built-in disk with the name "steamgames" is, before anybody has logged in, at the place that Steam's list knows. For a second person the cards stay closed, and open with a click."""
    v.off()
    photos, system, empty, lost, journal = cards = [v.dir / f"edge-{name}.raw" for name in ("photos", "system", "empty", "lost", "journal")]
    damaged_cards.card(photos, "exfat", "LABPHOTOS", "short", 64)
    damaged_cards.ext4(lost, "lablost")
    damaged_cards.ext4(journal, "labjournal", journal=True)
    as_left = hashlib.sha256(photos.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory() as top:
        run("mkfs.ext4", "-q", "-F", "-L", "labempty", "-d", top, empty, "64M", check=True)
        for name in ("etc", "usr", "home"):
            (Path(top) / name).mkdir()
        run("mkfs.ext4", "-q", "-F", "-b", "4096", "-L", "labsystem", "-d", top, system, "64M", check=True)
    damaged_cards.pulled_out(system, int(damaged_cards.debugfs(system, "bmap / 0")))
    games = disk(v, "games", "1G")
    v.start(" ".join(f"-device sdhci-pci -blockdev driver=raw,node-name=card{n},file.driver=file,file.filename={card} -device sd-card,drive=card{n}" for n, card in enumerate(cards))
            + f" -drive file={games},if=none,id=games,format=qcow2 -device ide-hd,drive=games,bus=ide.2,serial=labgames")

    def there(name: str, seconds: int = 60) -> str:
        return v.answer(f"for i in $(seq {seconds}); do at=$({CARD_AT}{name}) && break; sleep 1; done; echo \"$at\"").strip()

    v.out("d=$(readlink -f /dev/disk/by-id/ata-QEMU_HARDDISK_labgames); printf 'label: gpt\n,\n' | sudo sfdisk -q $d; sudo udevadm settle; sudo mkfs.ext4 -q -L steamgames ${d}1; sync; sudo systemctl unmask plasmalogin.service")
    v.restart()
    v.r.check(v.ssh(OPENS.format("plasmalogin", "plasma-login-greeter"))[0] == 0 and shown(v) == "Class=greeter LockedHint=no", f"the login screen is open: {shown(v)}")
    v.r.check((at := there("steamgames")).startswith("/run/media/tgos/steamgames ext4 rw,"), f"the built-in disk with games is mounted before the login, where Steam's list has it: {at or 'no'}")
    v.r.check(not (at := there("LABPHOTOS", 20)), f"the cards wait for the login{': ' + at if at else ''}")

    opens_by_itself(v, "tgos")
    listen(v)
    v.restart()
    desktop_is_open(v)
    v.r.check(" exfat ro," in (at := there("LABPHOTOS")), f"the card with the damaged photo is mounted read-only: {at or 'no'}")
    v.r.check(" ext4 ro," in (at := there("lablost")), f"and so is the one with ext4 on which photos have lost their entries: {at or 'no'}")
    v.r.check(" ext4 ro," in (at := there("labjournal")) and v.answer("ls /run/media/tgos/labjournal | grep -c JPG") == "20", f"and the one with a damaged journal, with its 20 photos: {at or 'no'}")
    v.r.say(v.out("journalctl -b --no-pager -o cat | grep -E 'JPG|corrupted|running fsck|Mounted /dev|hibernated' | tail -20; stat -c '%s %n' /run/media/tgos/LABPHOTOS/*"))
    for _ in range(30):                                                           # the notice looks twice whether the screen is free, and tries again while the desktop is not ready
        if len(told(v, of_a_program=True)) > 2:
            break
        wait(3)
    wait(20)                                                                      # one more would come right after them
    v.r.check(sorted(said := told(v, of_a_program=True)) == ["The card LABPHOTOS has errors", "The card labjournal has errors", "The card lablost has errors"], f"the person is told of each of the three once: {said}")
    v.picture("a-card-with-errors")
    rights = "stat -c '%a %U' /run/media/tgos/"
    v.r.check(" ext4 rw," in (at := there("labsystem")) and v.answer(rights + "labsystem") == "755 root", f"the card of another computer is mounted, and its top folder is as it was: {at or 'no'}, {v.answer(rights + 'labsystem')}")
    v.r.check((names := v.answer("ls /run/media/tgos/labsystem").split()) == ["etc", "home", "lost+found", "usr"], f"what was in its journal when it was pulled out is there: {' '.join(names) or 'nothing'}")
    v.r.check(" ext4 rw," in (at := there("labempty")) and v.yes("touch /run/media/tgos/labempty/new"), f"an empty card can be written to: {at or 'no'}, {v.answer(rights + 'labempty')}")

    v.out("sudo useradd -m lab-second")
    opens_by_itself(v, "lab-second")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u lab-second -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"a second person has logged in: {shown(v)}")
    wait(20)
    at = there("labempty", 1) + there("labsystem", 1) + there("LABPHOTOS", 1)
    v.r.check(not at, f"no card is opened for the first one meanwhile{': ' + at if at else ''}")
    v.r.say(v.out("journalctl -b --no-pager -o cat | grep -F 'only for the first account' | tail -3"))
    said = v.answer(program_of("lab-second", "udisksctl mount --no-user-interaction -b /dev/disk/by-label/labempty; ls /run/media/lab-second/labempty"))
    v.r.check("at /run/media/lab-second/labempty" in said and said.splitlines()[-1:] == ["new"], f"and they open a card without a password, and see what is on it: {said}")
    v.verdict()
    v.off()
    v.r.check(hashlib.sha256(photos.read_bytes()).hexdigest() == as_left, "after four starts, one of them with the first person's login, nothing on the damaged card has changed")
    v.r.check((names := [len(damaged_cards.photos(card)) for card in (lost, journal)]) == [20, 20], f"and on the two with ext4 each of the 20 photos still has its name: {names}")
    for file in (*cards, games):
        file.unlink()
    v.start()


OTHERS = {"swap": ("1ab00000-0000-4000-8000-000000000001", "0657FD6D-A4AB-43C4-84E5-0933C84B4F4F"),       # its id on the disk, and the type that says what it is for
          "home": ("1ab00000-0000-4000-8000-000000000002", "933AC7E1-2EB4-4F13-B844-0E14E2AEF915"), "srv": ("1ab00000-0000-4000-8000-000000000003", "3B8F8425-20E0-4F3B-907F-1A25A76F98E8")}
AT = "/dev/disk/by-partuuid/"
THE_DISK = "d=/dev/$(lsblk -rsno NAME,TYPE $(findmnt -nvo SOURCE /sysroot) | awk '$2 == \"disk\" {print $1; exit}'); "


def partitions_of_another_linux(*names: str) -> str:
    return (THE_DISK + "printf '" + "".join(f"size=600M, type={OTHERS[name][1]}, uuid={OTHERS[name][0]}\\n" for name in names) + "' | sudo sfdisk -q --append --force --no-reread $d; sudo partx -u $d; sudo udevadm settle; ")


ITS_SWAP = partitions_of_another_linux("swap") + f"s={AT}{OTHERS['swap'][0]}; sudo mkswap -q $s; printf 'S1SUSPEND\\0' | sudo dd of=$s bs=1 seek=4086 conv=notrunc status=none; sync; sudo blkid -p -o value -s TYPE $s"
ITS_FOLDERS = (partitions_of_another_linux("home", "srv") + "".join(f"sudo mkfs.ext4 -q {AT}{OTHERS[name][0]}; " for name in ("home", "srv"))
               + "sync; sudo udevadm settle; lsblk -nro PARTTYPE,FSTYPE " + " ".join(AT + OTHERS[name][0] for name in ("home", "srv")))
TAKEN = ("echo mark: $(sudo blkid -p -o value -s TYPE " + AT + OTHERS["swap"][0] + "); echo swap: $(swapon --show=NAME --noheadings | sort); echo mounted: $(for u in " + " ".join(OTHERS[name][0] for name in ("home", "srv"))
         + "; do findmnt -rno TARGET -S PARTUUID=$u; done); echo by-itself: $(grep -rl systemd-gpt-auto-generator /run/systemd/generator* | sed 's|.*/||' | sort)")


@case("KI-512", 15)
def another_linux_on_the_disk_of_tgos(v: Edge):
    """Behind TGOS's own partitions lies the swap of another Linux that is hibernated: after a start of TGOS its session is still there (D-444). Then come its home folders and its server data, each in a partition with the type that says so:
    TGOS starts, and mounts neither. At last the swap is written into TGOS's /etc/fstab, and is used."""
    v.off()
    run("qemu-img", "resize", "-q", "-f", "qcow2", v.dir / "disk.qcow2", "+2G", check=True)
    v.start()
    v.r.check((mark := v.answer(ITS_SWAP).splitlines()[-1:]) == ["swsuspend"], f"another Linux is hibernated on the disk of TGOS: {mark}")

    def taken() -> dict:
        v.r.say(said := v.answer(TAKEN))
        return {name: of.split() for name, of in (line.split(":", 1) for line in said.splitlines())}

    v.restart()
    now = taken()
    v.r.check(now["mark"] == ["swsuspend"], f"after a start of TGOS its session is still there: {now['mark']}")
    v.r.check(now["swap"] == ["/dev/zram0"], f"TGOS uses the swap in its own memory and no other: {now['swap']}")
    v.r.check(not now["by-itself"], f"systemd takes nothing by the types of the partitions: {now['by-itself']}")

    there = v.answer(ITS_FOLDERS).split()[-4:]              # sfdisk says first that the disk is in use
    v.r.check(there == [x for name in ("home", "srv") for x in (OTHERS[name][1].lower(), "ext4")], f"its home folders and its server data are there: {there}")
    said = v.restart_and_watch(330)
    what_the_console_says_of_it(v, 60)
    v.r.check(said.startswith("login"), f"TGOS starts beside them: {said}")
    v.up()
    now = taken()
    v.r.check(not now["mounted"] and not now["by-itself"], f"and mounts neither: {now['mounted'] + now['by-itself']}")
    v.r.check(now["mark"] == ["swsuspend"], f"its session is there after this start too: {now['mark']}")
    v.verdict()
    v.out(f"sudo mkswap -q {AT}{OTHERS['swap'][0]}; echo 'PARTUUID={OTHERS['swap'][0]} none swap nofail 0 0' | sudo tee -a /etc/fstab")
    v.restart()
    now = taken()
    v.r.check(len(now["swap"]) == 2 and "/dev/zram0" in now["swap"], f"a swap that a person has written into /etc/fstab is used: {now['swap']}")


@case("13.6 12.4 KI-320", 30)
def a_usb_device_waits_until_the_pc_is_unlocked(v: Edge):
    """New USB devices, plugged in at the login screen and while the screen is locked: the kernel gives them to no driver (D-273). A keyboard works, and so does a disk that was at the same port when the
    screen was locked. When somebody unlocks the PC the others start to work. The way back in the help does it too."""
    v.off()
    disks = [v.dir / f"edge-usb{n}.raw" for n in (1, 2)]
    for disk in disks:
        with disk.open("wb") as f:
            f.truncate(16 << 20)
    v.start("-device qemu-xhci,id=xhci,p2=8,p3=8 -audiodev none,id=mute " + " ".join(f"-blockdev driver=raw,node-name=usb{n},file.driver=file,file.filename={disk}" for n, disk in enumerate(disks, 1)))
    service = "tgos-devices-while-locked.service"
    kinds = {"disk 1": ("usb-storage", 1, "LAB1", {"drive": "usb1", "serial": "LAB1"}), "disk 2": ("usb-storage", 2, "LAB2", {"drive": "usb2", "serial": "LAB2"}),
             "changed disk 2": ("usb-storage", 2, "LAB3", {"drive": "usb2", "serial": "LAB3"}), "card reader": ("usb-ccid", 6, "QEMU USB CCID", {}), "phone": ("usb-ccid", 8, "QEMU USB CCID", {}), "sound card": ("usb-audio", 3, "QEMU USB Audio", {"audiodev": "mute"}), "keyboard": ("usb-kbd", 4, "QEMU USB Keyboard", {})}      # QEMU's name, the port, the device's own name

    def plug(name: str) -> None:
        kind, port, _, more = kinds[name]
        v.qmp("device_add", driver=kind, id=name.replace(" ", ""), bus="xhci.0", port=str(port), **more)

    def works(name: str, seconds: int = 20) -> str:
        """The driver that has this device, or nothing after so many seconds."""
        return v.answer(f"for i in $(seq {seconds}); do for f in $(grep -lxsF '{kinds[name][2]}' /sys/bus/usb/devices/*/serial /sys/bus/usb/devices/*/product); do "
                     "ls -d ${f%/*}/*:*/driver 2>/dev/null; done | xargs -r readlink | sed 's,.*/,,' | sort -u | grep . && break; sleep 1; done; true").strip()

    def check(names: dict, says: str) -> None:
        got = {n: works(n, 20 if wanted else 1) for n, wanted in names.items()}
        v.r.check(got == names, f"{says}: " + ", ".join(f"{n} {d or '-'}" for n, d in got.items()))

    v.out("sudo systemctl unmask plasmalogin.service")
    v.restart()
    v.r.check(v.ssh(OPENS.format("plasmalogin", "plasma-login-greeter"))[0] == 0 and shown(v) == "Class=greeter LockedHint=no", f"the login screen is open: {shown(v)}")
    v.out("for i in $(seq 60); do journalctl -b -u tgos-devices-while-locked.service --no-pager -o cat | grep -q 'New devices wait' && break; sleep 2; done")   # a minute after its start
    plug("disk 2")
    plug("keyboard")
    wait(8)
    check({"keyboard": "usbhid", "disk 2": ""}, "nobody has logged in: a keyboard works, and a disk waits")
    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.qmp("device_del", id="disk2")
    v.qmp("device_del", id="keyboard")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")

    plug("disk 1")
    check({"disk 1": "usb-storage"}, "with the screen open a disk works as before")
    v.out("sudo modprobe hid-cherry; echo '3 0627 0001' | sudo tee /sys/bus/hid/drivers/cherry/new_id")      # a driver for one maker's keyboards takes QEMU's from now on
    own = lambda: v.out("for h in /sys/bus/hid/devices/0003:0627:0001.*/driver; do basename $(readlink $h); done | sort -u").strip()
    v.out("""sudo mkdir -p /run/udev/rules.d; sudo tee /run/udev/rules.d/99-lab.rules <<'E'
ACTION=="add", SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{serial}=="LAB2", RUN+="/usr/bin/sh -c 'cat /sys$devpath/*:1.0/authorized >>/run/lab-added'"
ACTION=="add", SUBSYSTEM=="hid", KERNEL=="0003:0627:0001.*", RUN+="razer_mount cherry $kernel", RUN+="/usr/bin/sh -c 'for n in 1 2 3 4 5 6 7 8 9; do echo $kernel >/sys/bus/hid/drivers/hid-generic/unbind && echo $kernel >>/run/lab-taken && exit; sleep 0.5; done'"
E
sudo udevadm control --reload""")                                                # the second rule is openrazer's, for this keyboard (KI-551): the base's program, which TGOS changed, and then the same once more without the change
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(3)
    for name in ("disk 2", "sound card", "keyboard"):
        plug(name)
    wait(10)
    check({"keyboard": "usbhid", "disk 2": "", "sound card": "", "disk 1": "usb-storage"}, "with the screen locked a keyboard works, a second disk and a sound card wait, and what was there goes on")
    seen = "ls /dev/disk/by-id | grep -c '^usb-.*LAB2'; true"
    v.r.check((n := v.out(seen).strip()) == "0", f"the kernel has read nothing from the second disk: {n}")
    v.r.check((n := own()) == "hid-generic", f"the keyboard has the plain driver, not the one for its model: {n}")
    v.r.check((n := len(v.out("cat /run/lab-taken; true").split())) == 1, f"although a rule of udev's took it away from that driver: {n}")
    v.qmp("device_del", id="disk1")
    wait(4)
    v.r.check(works("disk 1", 1) == "", "the first disk is pulled out")
    plug("disk 1")
    check({"disk 1": "usb-storage"}, "it comes back at its port while the screen is locked, and works")
    v.r.say(v.out(f"journalctl -b -u {service} --no-pager -o cat | tail -12"))
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    check({"disk 2": "usb-storage", "sound card": "snd-usb-audio", "keyboard": "usbhid", "disk 1": "usb-storage"}, "once the screen is unlocked everything works")
    v.r.check((n := v.answer("for i in $(seq 20); do ls /dev/disk/by-id | grep -q '^usb-.*LAB2' && break; sleep 1; done; " + seen).strip()) != "0", f"and the second disk is there: {n}")
    said = v.out("cat /run/lab-added; sudo rm /run/udev/rules.d/99-lab.rules; sudo udevadm control --reload").split()
    v.r.check(said[-1:] == ["1"], f"and udev heard of it once more, for programs that set a device up when it comes: {said}")
    v.r.check((n := own()) == "cherry", f"and the keyboard has the driver for its model: {n}")

    # An iPhone, imitated with a card reader: Bazzite's rule for iPhones in 39-usbmuxd.rules, with the reader's numbers, and a program that takes it as usbmuxd does.
    v.out(f"echo {GUEST['usb-phone.py']} | base64 -d >/var/tmp/lab-usb-phone.py")
    v.out("""sudo tee /run/udev/rules.d/98-lab.rules <<'E'
SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ENV{PRODUCT}=="8e6/4433/*", ACTION=="add", ATTR{bConfigurationValue}="0"
E
sudo udevadm control --reload; sudo systemd-run -q --unit=lab-phone /usr/bin/python3 -I /var/tmp/lab-usb-phone.py""")
    plug("phone")
    check({"phone": "usbfs"}, "with the screen open the phone's program has it")
    for says in "pulled out and plugged in", "plugged in at another port":
        screen(v, "lock-sessions", "Class=user LockedHint=yes")
        wait(3)
        v.qmp("device_del", id="phone")
        wait(4)
        if "another" in says:
            kinds["phone"] = ("usb-ccid", 6, *kinds["phone"][2:])
        plug("phone")
        wait(8)
        check({"phone": ""}, f"with the screen locked a phone is {says}: its program cannot take it")
        screen(v, "unlock-sessions", "Class=user LockedHint=no")
        check({"phone": "usbfs"}, "once the screen is unlocked it has it")
    v.r.say(v.out("sudo systemctl stop lab-phone; sudo rm /run/udev/rules.d/98-lab.rules; sudo udevadm control --reload; journalctl -b -u lab-phone --no-pager -o cat").strip())
    v.qmp("device_del", id="phone")
    wait(4)

    # Sleep, with the lock screen that Plasma puts up for it. Whatever has lost its power meanwhile comes back as if it had just been plugged in, or the kernel takes it for the same one and goes on.
    plug("card reader")                                                           # a device without a driver of the kernel, which a program talks to itself, as with a reader for fingerprints
    v.out(f"echo {GUEST['usb-reader.py']} | base64 -d >/var/tmp/lab-usb-reader.py")
    reader = "sudo python3 -I /var/tmp/lab-usb-reader.py 'QEMU USB CCID' 2>&1"
    v.r.check((said := v.out(reader).strip()) == "a program can have it", f"with the screen open a program can use the card reader: {said}")
    v.qmp("device_del", id="keyboard")                                            # QEMU would send the key that wakes the PC to it

    def without_power() -> None:
        for name in ("disk 1", "disk 2", "card reader", "sound card"):
            v.qmp("device_del", id=name.replace(" ", ""))
        time.sleep(2)
        for name in ("disk 1", "changed disk 2", "card reader", "sound card"):
            plug(name)
    v.r.check(v.sleep(10, meanwhile=without_power), "the PC slept")
    v.r.check(shown(v) == "Class=user LockedHint=yes", f"and its screen is locked: {shown(v)}")
    plug("keyboard")
    wait(10)
    check({"keyboard": "usbhid", "disk 1": "usb-storage", "sound card": "snd-usb-audio", "changed disk 2": ""}, "a keyboard works, a disk and a sound card that lost their power are back, and a disk that was changed for another waits")
    v.r.check((said := v.out(reader).strip()) == "a program can have it", f"a program can use the card reader, which lost its power too: {said}")
    v.r.say(v.out(f"journalctl -b -u {service} --no-pager -o cat | tail -12"))
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    check({"changed disk 2": "usb-storage"}, "once the screen is unlocked the other disk works")

    # The program dies, once and again and again, and is switched off. Nothing but an unlocked screen lets anything in (D-371).
    def elsewhere(port: int, says: str) -> None:
        v.qmp("device_del", id="soundcard")
        wait(4)
        kinds["sound card"] = ("usb-audio", port, "QEMU USB Audio", {"audiodev": "mute"})
        plug("sound card")
        wait(8)
        check({"sound card": ""}, says)
    dies = f"sudo systemctl kill -s SEGV --kill-whom=main {service} 2>/dev/null; sleep 3; "
    stands = f"systemctl show {service} -p ActiveState -p NRestarts"
    v.r.check(sorted(v.out(stands).split()) == ["ActiveState=active", "NRestarts=0"], "the service did not have to be started again until now")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    elsewhere(5, "locked again, the sound card at another port waits")
    v.r.check(sorted(v.out(dies + stands).split()) == ["ActiveState=active", "NRestarts=1"], "the program dies, and systemd starts it again")
    check({"sound card": ""}, "and the sound card still waits")
    said = v.out(dies * 6 + f"for i in $(seq 40); do systemctl -q is-active {service} && break; sleep 1; done; " + stands).split()
    v.r.check("ActiveState=active" in said and int(next(w for w in said if w.startswith("NRestarts=")).partition("=")[2]) > 4, f"it dies again and again, and systemd still starts it again: {said}")
    check({"sound card": ""}, "with the screen locked the sound card waits through all of it")
    v.out(dies)
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    wait(35)                                                                      # by now systemd waits up to half a minute before it starts the program again
    check({"sound card": "snd-usb-audio"}, "it dies once more, and the screen is unlocked: the sound card is let in")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    elsewhere(7, "locked again, the sound card at a third port waits")
    v.out(f"sudo systemctl mask --now {service} 2>&1; true")
    check({"sound card": "snd-usb-audio"}, "the help's way to switch it off lets it in at once")
    v.out(f"sudo systemctl unmask {service}; sudo systemctl start {service} 2>/dev/null; true")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    v.verdict()
    v.off()
    for disk in disks:
        disk.unlink()
    v.start()


@case("13.6 KI-320 D-273 D-371", 20)
def a_dock_comes_back_at_a_locked_pc(v: Edge):
    """A USB hub with a keyboard, a network adapter and a disk behind it. The PC knows it, it is pulled out, and it comes back while the screen is locked: all of it works, and the password is typed on its
    keyboard. Then it comes back with another disk, and with the network adapter at another of its ports: hub and keyboard work, the other two wait. The program that holds devices back is ended with
    SIGKILL, and one more disk waits too. All of them work after the unlocking. Which driver has a device says the kernel, in /sys."""
    v.off()
    images = [v.dir / f"edge-dock{n}.raw" for n in (1, 2, 3)]
    for image in images:
        with image.open("wb") as f:
            f.truncate(16 << 20)
    # A network of its own behind the adapter, without a way out: the lab's connection stays on the PC's own card.
    v.start("-device qemu-xhci,id=xhci,p2=8,p3=8 -netdev user,id=dock,net=10.0.77.0/24,restrict=on "
            + " ".join(f"-blockdev driver=raw,node-name=image{n},file.driver=file,file.filename={image}" for n, image in enumerate(images, 1)))
    service = "tgos-devices-while-locked.service"
    known = {"1": "hub", "1.1": "usbhid", "1.2": "cdc_ether", "1.3": "usb-storage"}

    def plug(*parts: tuple[str, str, dict]) -> None:
        for kind, port, more in parts:
            v.qmp("device_add", driver=kind, id=f"dock{port.replace('.', '-')}", bus="xhci.0", port=port, **more)

    def comes(network: str = "1.2", image: int = 1) -> None:
        plug(("usb-hub", "1", {}), ("usb-kbd", "1.1", {}), ("usb-net", network, {"netdev": "dock"}), ("usb-storage", "1.3", {"drive": f"image{image}", "serial": f"DOCK{image}"}))

    def goes() -> None:
        v.qmp("device_del", id="dock1")                                           # and with a hub what is behind it
        wait(4)
        v.r.check(drivers() == {}, "the dock is pulled out")

    def drivers() -> dict[str, str]:
        """The driver of each device of the dock, by its port, as /sys has it. "waits": the kernel gave it to none."""
        said = v.answer("cd /sys/bus/usb/devices; for d in *-1 *-1.[1-8]; do [ -e $d/idVendor ] && echo \"${d#*-} $(for i in $d/$d:*; do basename $(readlink $i/driver) 2>/dev/null || echo waits; done | sort -u | xargs)\"; done; echo end").splitlines()
        if said[-1:] != ["end"]:
            raise Failed(f"/sys names no devices: {said}")
        # Three drivers know QEMU's network adapter (0525:a4a2). The kernel's first pick depends on which module is loaded sooner, and cdc_subset takes only one of its two parts.
        return dict(x.replace("cdc_subset waits", "cdc_ether").split(" ", 1) for x in said[:-1] if " " in x)

    def check(want: dict[str, str], says: str, looks: int = 20) -> None:
        for _ in range(looks):
            if (now := drivers()) == want:
                break
            wait(3)
        v.r.check(now == want, f"{says}: {now}")

    def unlocks(says: str) -> None:
        """The password, on the dock's keyboard. The kernel counts what came from that one: two reports for each key."""
        reports = "cat /sys/bus/usb/devices/*-1.1/urbnum"
        was = v.answer(reports)
        type_the_password(v)
        for _ in range(10):
            wait(2)
            if (now := shown(v)) == "Class=user LockedHint=no":
                break
        came = v.answer(reports)
        v.r.check(now == "Class=user LockedHint=no" and was.isdigit() and came.isdigit() and int(came) >= int(was) + 2 * len(PASSWORD), f"{says}: {now}, {was} reports from that keyboard and then {came}")

    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd")
    opens_by_itself(v, "tgos")
    v.restart()
    desktop_is_open(v)
    comes()
    wait(10)
    if drivers().get("1.2") == "rndis_host":                                      # QEMU's adapter speaks two languages, and the kernel picks one
        known["1.2"] = "rndis_host"
    check(known, "with the screen open a new dock works, and each of its parts has its driver")

    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    goes()
    comes()
    check(known, "with the screen locked it comes back whole")
    wait(10)
    unlocks("the password, typed on its keyboard, unlocks the PC")

    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    goes()
    comes(network="1.4", image=2)
    wait(10)
    waits = {"1": "hub", "1.1": "usbhid", "1.3": "waits", "1.4": "waits"}
    check(waits, "locked again it comes back with another disk and the adapter at another port: hub and keyboard work, those two wait", 1)
    ended = f"systemctl show -P MainPID {service}"
    was = v.answer(ended)
    v.out(f"sudo systemctl kill -s KILL --kill-whom=main {service}")
    plug(("usb-storage", "1.5", {"drive": "image3", "serial": "DOCK3"}))
    wait(10)
    now = v.answer(ended)
    v.r.check(was.isdigit() and now.isdigit() and "0" not in (was, now) and was != now, f"the program that holds them back was killed: it was process {was}, and is {now}")
    check(waits | {"1.5": "waits"}, "one more disk, which came right after that, waits too", 1)
    v.r.check((said := v.answer("ls /dev/disk/by-id 2>/dev/null | grep -cE '^usb-.*DOCK[23]'; true")) == "0", f"and the PC has read nothing from the two disks: {said}")   # without any such name there is no folder
    v.r.say(v.out(f"journalctl -b -u {service} --no-pager -o cat | tail -12"))
    unlocks("and its keyboard unlocks the PC again")
    check({"1": "hub", "1.1": "usbhid", "1.3": "usb-storage", "1.4": known["1.2"], "1.5": "usb-storage"}, "once the PC is unlocked all of it works")
    said = v.answer("for n in 2 3; do for i in $(seq 20); do ls /dev/disk/by-id/usb-*DOCK$n*0:0 >/dev/null 2>&1 && break; sleep 1; done; sudo head -c 1M /dev/disk/by-id/usb-*DOCK$n*0:0 | wc -c; done; ls -d /sys/bus/usb/devices/*-1.4:*/net/* | wc -l")
    v.r.check(said.split() == ["1048576", "1048576", "1"], f"both disks can be read, and the adapter is a network card: {said}")
    v.verdict()
    v.off()
    for image in images:
        image.unlink()
    v.start()


@case("12.4 KI-322", 15)
def a_new_sd_card_waits_until_the_pc_is_unlocked(v: Edge):
    """An SD card that is put into the PC's slot while the screen is locked: the kernel makes no disk of it, so it reads nothing (D-275). The one that was there when the screen was locked works again. When somebody unlocks the PC the
    new one works, and is mounted."""
    v.off()
    cards = {"card 1": v.dir / "edge-labone.raw", "card 2": v.dir / "edge-labtwo.raw"}
    for n, (name, path) in enumerate(cards.items(), 1):                           # the size is all that tells QEMU's cards apart
        with path.open("wb") as f:
            f.truncate(n * (64 << 20))
        run("mkfs.ext4", "-q", "-F", "-L", path.stem.removeprefix("edge-"), path, check=True)
    v.start("-device sdhci-pci -drive if=none,id=slot -device sd-card,id=card,drive=slot " + " ".join(f"-blockdev driver=raw,node-name=c{n},file.driver=file,file.filename={path}" for n, path in enumerate(cards.values(), 1)))

    def put_in(name: str) -> None:
        v.qmp("blockdev-insert-medium", id="card", **{"node-name": f"c{name[-1]}"})

    def take_out() -> None:
        v.qmp("blockdev-remove-medium", id="card")

    def slot(wanted: str, seconds: int = 20) -> str:
        """The size in MB of the disk in the slot, "-" for a card without a disk, or nothing."""
        return v.answer(f"for i in $(seq {seconds}); do said=$(ls /sys/bus/mmc/devices | grep -q . && echo -); for d in /sys/block/mmcblk*; do n=$(cat $d/size 2>/dev/null) && said=$((n / 2048)); done; "
                     f"[ \"$said\" = '{wanted}' ] && break; sleep 1; done; echo $said").strip()

    def check(wanted: str, says: str) -> None:
        got = slot(wanted)
        v.r.check(got == wanted, f"{says}: {got or 'nothing'}")
    mounted = lambda label: v.out(f"for i in $(seq 40); do at=$(findmnt -nro TARGET,FSTYPE -S LABEL={label}) && break; sleep 1; done; echo \"$at\"").strip()
    v.out("sudo systemctl unmask plasmalogin.service")
    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    put_in("card 1")
    check("64", "with the screen open a card works")
    v.r.check((at := mounted("labone")).endswith("ext4"), f"and it is mounted: {at or 'no'}")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(3)
    check("64", "with the screen locked it goes on")
    v.out("sudo umount /dev/disk/by-label/labone; true")
    take_out()
    check("", "it is taken out")
    put_in("card 2")
    wait(5)
    check("-", "with the screen locked another card gets no disk")
    take_out()
    check("", "it is taken out")
    put_in("card 1")
    check("64", "the first card comes back, and works")
    take_out()
    check("", "it is taken out")
    put_in("card 2")
    wait(5)
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    check("128", "once the screen is unlocked the other card works")
    v.r.check((at := mounted("labtwo")).endswith("ext4"), f"and it is mounted: {at or 'no'}")
    v.r.check(v.sleep(10), "the PC slept")
    check("128", "after a sleep the card is still there")
    v.r.check((at := mounted("labtwo")).endswith("ext4"), f"and mounted: {at or 'no'}")
    v.r.say(v.out("journalctl -b -u tgos-devices-while-locked.service --no-pager -o cat | tail -12"))
    v.verdict()
    v.off()
    for path in cards.values():
        path.unlink()
    v.start()


@case("KI-110", 20)
def input_remappers_window_and_its_helper_of_root(v: Edge):
    """input-remapper's window has a helper of root read the keyboards and mice, and talks to it through pipes in a folder of the person. The window still gets the list of devices. When something else than the window's pipes lies in
    that folder, the helper leaves it alone (D-277): a file that only root may change, and a pipe of another account. It does not save the names of the keys, either. `pkexec` has root run no other command of `input-remapper-control`."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf; "
          "echo 'polkit.addRule(function(action, subject) { var line = action.lookup(\"command_line\"); if (action.id != \"inputremapper\") return; polkit.log(\"lab: local=\" + subject.local + \" \" + line); if (/ start-/.test(line)) return polkit.Result.YES; });' "
          "| sudo tee /etc/polkit-1/rules.d/10-lab.rules; sudo mkdir -p /etc/systemd/system/polkit.service.d; "
          "printf '[Service]\nExecStart=\nExecStart=/usr/lib/polkit-1/polkitd\n' | sudo tee /etc/systemd/system/polkit.service.d/90-lab.conf")                  # with --no-debug, as it is started otherwise, it says nothing
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, f"somebody has logged in: {shown(v)}")
    folder = v.out("python3 -B -c 'import os; from inputremapper.gui.reader_service import ReaderService as r; print(os.path.dirname(r.get_pipe_paths()[0]))' 2>/dev/null").strip().splitlines()[-1]
    v.out("systemd-run --user --quiet --collect --unit=lab-remap -E PYTHONUNBUFFERED=1 input-remapper-gtk -d")
    got = v.out("for i in $(seq 60); do journalctl --user -b -o cat --no-pager -u lab-remap.service | grep -m1 -o \"received .*'type': 'groups'.*\" && break; sleep 1; done").strip()
    v.r.check("QEMU" in got or "keyboard" in got.lower(), f"the window gets the list of keyboards and mice from its helper: {got[:300] or v.out('journalctl --user -b -o cat --no-pager -u lab-remap.service | tail -5')}")
    v.r.check((said := v.out("ps -eo user=,args= | grep '[i]nput-remapper-reader-service' | grep -v -e pkexec -e 'sh -c'").strip()).startswith("root"), f"the helper runs as root: {said[:200]}")
    v.r.say(v.out(f"ls -ld '{folder}'; ls -l '{folder}'"))
    v.out("systemctl --user stop lab-remap.service; sudo pkill -f '[i]nput-remapper-reader-service'; sleep 2; echo 'a file that only root may change' | sudo tee /etc/lab-file; sudo chmod 600 /etc/lab-file; touch lab-empty; "
          "sudo useradd lab2; sudo mkfifo -m 666 /run/lab-pipe; sudo chown lab2 /run/lab-pipe")

    def instead(behind: str) -> str:
        """The last line that the helper writes when this lies in the folder in place of the window's pipes."""
        return v.out(f"rm -rf '{folder}'; mkdir -p '{folder}'; for n in results commands; do ln -s $PWD/lab-empty '{folder}'/reader-${{n}}r; ln -s {behind} '{folder}'/reader-${{n}}w; done; "
                     "sudo env USER=root PKEXEC_UID=$(id -u) timeout 10 input-remapper-reader-service 2>&1 | grep -v '^ ' | tail -1").strip()
    said = instead("/etc/lab-file")
    v.r.check((text := v.out("sudo cat /etc/lab-file").strip()) == "a file that only root may change" and "is not a pipe of" in said, f"the helper finds a file of root there, says so, and does not write to it: {text[:120]} ({said[-200:]})")
    v.out("sudo bash -c 'exec 3<>/run/lab-pipe; timeout 25 cat <&3 > /run/lab-heard' >/dev/null 2>&1 &")
    said = instead("/run/lab-pipe")
    v.r.check((text := v.answer("sleep 1; sudo cat /run/lab-heard").strip()) == "" and "is not a pipe of" in said, f"it finds another account's pipe there, says so, and tells it nothing: {text[:120] or 'nothing'} ({said[-200:]})")
    root = "sudo env USER=root PKEXEC_UID=$(id -u) $(systemctl --user show-environment | grep -E '^(DISPLAY|XAUTHORITY)=')"
    said = v.out("mkdir -p .config/input-remapper-2; rm -f .config/input-remapper-2/xmodmap.json; ln -s /etc/lab-file .config/input-remapper-2/xmodmap.json; echo 'a file that only root may change' | sudo tee /etc/lab-file >/dev/null; "
                 f"echo \"xmodmap: $({root} xmodmap -pke 2>&1 | grep -c ' = [^ ]')\"; "
                 f"{root} python3 -B -c 'import sys; sys.argv[0] = \"/usr/bin/input-remapper-reader-service\"; "
                 "from inputremapper.configs.keyboard_layout import keyboard_layout as k; print(\"names:\", len(list(k.list_names())))' 2>&1 | tail -1; rm .config/input-remapper-2/xmodmap.json").strip()
    v.r.check(all(int((re.findall(rf"^{what}: (\d+)$", said, re.M) or [0])[0]) > 100 for what in ("xmodmap", "names")), f"root can ask `xmodmap` for the names of the keys: {said[-200:]}")
    v.r.check((text := v.out("sudo cat /etc/lab-file").strip()) == "a file that only root may change", f"nor does it write to one that lies where they are saved: {text[:120]}")
    said = v.out("systemd-run --user --quiet --pipe --wait timeout 15 pkexec input-remapper-control --symbol-names 2>&1").strip()
    v.r.check("Not authorized" in said, f"root runs no other command of it for the person: {said[:300]}")
    rule = re.search(r"var asked = /(.+)/\.test\(", v.out("cat /usr/share/polkit-1/rules.d/49-tgos-ask-first.rules"))
    lines = re.findall(r"lab: local=(\w+) (.+)", v.out("journalctl -b -o cat --no-pager -u polkit.service"))
    v.r.check(bool(rule) and any(local == "true" and re.search(rule[1], line) for local, line in lines), f"TGOS's rule lets the command of the window through: {lines[:3]} ({rule[1] if rule else 'there is no such rule'})")
    v.out(f"rm -rf '{folder}'; sudo rm -f /etc/lab-file; systemd-run --user --quiet --collect --unit=lab-remap2 -E PYTHONUNBUFFERED=1 input-remapper-gtk -d")
    got = v.out("for i in $(seq 60); do journalctl --user -b -o cat --no-pager -u lab-remap2.service | grep -m1 -o \"received .*'type': 'groups'.*\" && break; sleep 1; done").strip()
    v.r.check("groups" in got, f"afterward the window works again: {got[:120] or 'no'}")
    v.verdict()



@case("13.5 KI-350 KI-351", 30)
def an_older_version_does_not_come_by_itself(v: Edge):
    """The PC runs the newer of two versions, and its address goes back to the older one, whose signature is as good. TGOS asks before the daily update what it would load, leaves
    this one out and says so at the next start. When the update loads it all the same, TGOS removes it. When a person loads it by hand, the update leaves it, and it starts."""
    v.update("good")
    v.restart()
    v.runs("good", "the newer version")
    v.update("older", arrives=False)
    said = v.out(LAST_ABOUT_AN_UPDATE)
    v.r.check("is older than the running version" in said and "It was not loaded" in said, f"TGOS asked first, and nothing was loaded: {said}")
    listed = v.out("ujust tgos-updates status 2>&1 | grep -A2 'Versions that updates skip'")
    v.r.check(", older than " in listed, f"`ujust tgos-updates status` says why: {listed}")
    v.restart()
    v.runs("good", "the next start")
    told = v.out("jq -r '.kind, .left, .now' /run/tgos/update-notice.json | xargs")
    v.r.check(told.startswith("older_offered "), f"the person is told at the login: {told}")
    v.out(f"sudo mkdir -p /run/systemd/system/uupd.service.d; printf '[Service]\\n{DO_NOT_ASK}\\n' | sudo tee /run/systemd/system/uupd.service.d/90-lab.conf; sudo systemctl daemon-reload")
    v.update("older", arrives=False)                       # as when the registry names it only after the question
    said = v.out(LAST_ABOUT_AN_UPDATE)
    v.r.check("is older than the running version" in said and "It was removed again" in said, f"without the question the update brought it, and TGOS removed it: {said}")
    v.out("sudo rm /run/systemd/system/uupd.service.d/90-lab.conf; sudo systemctl daemon-reload")
    v.r.say(v.out("sudo bootc upgrade 2>&1 | tail -3", 1800))
    v.r.check(v.names().startswith("+older"), f"by hand bootc takes the older version, as it would by itself ({v.names()})")
    v.update("older", ends_well=True)                      # the daily update leaves what a person loaded
    v.restart()
    v.runs("older", "the version that was loaded by hand")
    left = v.out("sudo jq '.entries + (.offered // []) | length' /var/lib/tgos/failed-updates.json")
    v.r.check(left == "0", f"it is on the list no more ({left} left)")
    v.verdict()


def a_persons_settings(v: Edge) -> str:
    """What a person changes in /etc without thinking of it as a file: an account, a Wi-Fi network for all users, and the password."""
    return v.answer("id -u lab-anna 2>/dev/null || echo no account; sudo test -e /etc/NetworkManager/system-connections/lab-net.nmconnection && echo network || echo no network; "
                    "sudo getent shadow tgos | cut -d: -f2 | sha256sum | cut -c1-12")


def settings_are_changed(v: Edge) -> str:
    old = a_persons_settings(v).split("\n")[-1]
    v.r.say(v.answer("echo 'tgos:lab-new-word' | sudo chpasswd; sudo useradd -m lab-anna; echo 'lab-anna:lab-her-word' | sudo chpasswd; "
                     "sudo nmcli connection add type wifi con-name lab-net ifname '*' ssid lab-net wifi-sec.key-mgmt wpa-psk wifi-sec.psk lab-secret-word autoconnect no 2>&1"))
    mine = a_persons_settings(v)
    v.r.check(re.fullmatch(r"\d+\nnetwork\n[0-9a-f]{12}", mine) is not None and old not in mine, f"a new password, an account and a network are there: {mine.split()}")
    return mine


def the_second_line_is_picked(v: Edge, name: str, line: int = 2) -> None:
    """In the boot menu, for one start. Or the last of three lines."""
    word = ("second", "third")[line - 2]
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot --no-block", 30)
    starts = v.until_login(choose_at=0, down=line - 1)
    v.r.check(starts == [f"{word} entry chosen", "login"], f"the {word} line of the boot menu is picked ({starts})")
    lines = v.names().split(" | ")
    v.r.check(len(lines) == line and lines[-1] == "*" + name, f"it is \"{name}\", for this one start: {' | '.join(lines)}")


def an_update_waits(v: Edge, name: str) -> None:
    """The daily update while a version that was picked for one start runs."""
    v.update(name, arrives=False, ends_well=True)
    v.r.say("TGOS said: " + v.out("sudo journalctl -b -u uupd.service -t tgos-failed-updates -o cat --no-pager | tail -2 | cut -c1-900"))
    trouble = json.loads(v.answer("/usr/libexec/tgos/tgos-failed-updates status --json")).get("trouble", "")
    v.r.check(trouble.startswith("Updates wait for a restart") and "Restart the PC: after seven days" in trouble, f"the page Updates says why: {trouble!r}")


def older_once(v: Edge, package: str = "") -> None:
    """The two cases below. With a PACKAGE the daily update goes through rpm-ostree."""
    def still(what: str) -> None:
        now = a_persons_settings(v)
        v.r.check(now == mine, f"{what}: the password, the account and the network are there: {now.split()}")

    if package:
        v.r.say(v.answer(f"sudo rpm-ostree install {package} 2>&1 | tail -3", 1800))
        v.restart()
    before = a_persons_settings(v)
    v.update("good")
    v.restart()
    v.runs("good", "the newer version")
    if package:                                             # here and not at the end: "kernel" has start files of its own, which no release has (K-10)
        v.verdict()
    mine = settings_are_changed(v)
    the_second_line_is_picked(v, "older")
    now = a_persons_settings(v)
    v.r.check(now == before, f"the older version has none of them: {now.split()}")
    an_update_waits(v, "good")
    v.restart()
    v.runs("good", "the next start")
    still("after the daily update found nothing newer")

    the_second_line_is_picked(v, "older")
    an_update_waits(v, "kernel")
    v.restart()
    v.runs("good", "the next start, with a newer version out")
    still("after a daily update that had to wait")
    v.update("kernel")
    v.restart()
    v.runs("kernel", "the update, loaded by the version that has the settings")
    still("after that update")

    if package:
        v.r.check(v.answer(f"rpm -q --qf '%{{NAME}}' {package}") == package, f"the package {package} is there too")
        return

    the_second_line_is_picked(v, "good")
    an_update_waits(v, "clash")
    v.r.say(v.out("printf 'y\\ny\\n' | sudo timeout 300 ujust tgos-updates back 2>&1 | tail -4"))
    v.update("clash", ends_well=True)
    v.restart()
    v.runs("clash", "the version that ran was kept, and the update to a newer one came at once")
    still("with the settings of the version that was kept")
    v.verdict()


@case("12.9 KI-490 D-430", 40, p0=True)
def the_older_version_once_and_the_daily_update(v: Edge):
    """The newer version runs, and a person changes a password in it, makes an account and saves a Wi-Fi network for all users. Then the older version is picked in the boot menu for one start, and the daily update
    runs there. The next start is the newer version again, with all three. Then a newer one still is out while the older one runs: nothing is lost either, the page Updates says what the update waits for, and the
    update comes once the newer version runs again. At last the older of two versions is picked and kept with `ujust tgos-updates back`: then the next update comes at once."""
    older_once(v)


@case("12.9 KI-490 D-430", 40)
def the_older_version_once_with_an_added_package(v: Edge):
    """The same on a PC with a package that a person added, until the update that brings the settings along: there `rpm-ostree` loads the updates, and each version in the boot menu is one that this PC put together."""
    older_once(v, "cowsay")


@case("12.9 KI-490 D-430", 60)
def the_older_version_from_the_third_line(v: Edge):
    """Three lines in the boot menu, because the older version is pinned. A person changes the settings in the newer version and adds a package there, and at the restart that this needs the older version is picked,
    the third line: the first one, with the package, has never run. The daily update runs in the older version. Then the same with an update that was loaded in the newer version. Each time the next start is
    the first line, with all the settings, and what GRUB counts for it is as it was before. At last the daily timer is on: a quarter of an hour after the start of the first line the update that had to wait is
    started there by itself, though the timer's one run of this day is over."""
    def as_before(what: str) -> None:
        v.up()
        env = dict(line.split("=", 1) for line in v.answer("sudo grub2-editenv - list | sort").splitlines() if "=" in line)
        kept = {k: env.get(k, "") for k in ("boot_counter", "boot_success", "fallback", "tgos_picked")}
        # What was set aside stays noted until the next start: after a wake-up from a hibernation, where GRUB has taken one off, it is put back once more (`arm_next`).
        noted = f"4,1,{env.get('greenboot_next_deployment_id')}"
        v.r.check(kept == {"boot_counter": "4", "boot_success": "0", "fallback": "1", "tgos_picked": noted} and env.get("greenboot_next_deployment_id", "none") == env.get("tgos_counted"),
                  f"GRUB counts the starts of {what} as if the third line had not been picked: {env}")

    def still(what: str) -> None:
        now = a_persons_settings(v)
        v.r.check(now == mine, f"{what}: the password, the account and the network are there: {now.split()}")
        v.r.check((there := v.answer("rpm -q --qf '%{NAME}' cowsay")) == "cowsay", f"and the package: {there}")
        v.r.check((left := v.answer("sudo grub2-editenv - list | grep -c '^tgos_picked=' || true")) == "0", f"and nothing is set aside anymore: {left}")

    v.update("good")
    v.restart()
    v.runs("good", "the newer version")
    v.r.say(v.answer("sudo ostree admin pin 1"))
    mine = settings_are_changed(v)
    v.r.say(v.answer("sudo rpm-ostree install cowsay 2>&1 | tail -3", 1800))
    the_second_line_is_picked(v, "older", 3)
    as_before("the version with the package")
    an_update_waits(v, "kernel")
    v.restart()
    v.runs("good", "the first line, which had never run")
    still("after the start of the third line")
    v.verdict()

    v.update("kernel")
    v.out(f"sudo touch {STAMP}; sudo systemctl enable --now uupd.timer")
    the_second_line_is_picked(v, "older", 3)
    as_before("the update")
    an_update_waits(v, "kernel")
    v.restart()
    v.runs("kernel", "the update that was loaded before the third line was picked")
    still("after that update")
    ran = v.answer("for i in $(seq 300); do sudo journalctl -b -u uupd.service -o cat --no-pager | grep -q 'Finished uupd.service' && break; sleep 5; done; systemctl show -P ExecMainStatus uupd.service; "
                   "sudo journalctl -b -u uupd.service -o cat --no-pager | grep -c 'Finished uupd.service'; "
                   "[ $(date -d \"$(systemctl show -P LastTriggerUSec uupd.timer)\" +%s) -lt $(awk '/^btime/ {print $2}' /proc/stat) ] && echo not by the timer || echo by the timer; "
                   "[ $(systemctl show -P ExecMainStartTimestampMonotonic uupd.service) -ge 900000000 ] && echo after a quarter of an hour || echo sooner; "
                   "sudo test -e /var/lib/tgos/update-waits.json && echo it still waits || echo nothing waits", 1600)
    v.r.check(ran.split("\n") == ["0", "1", "not by the timer", "after a quarter of an hour", "nothing waits"], f"the update that had to wait is made up for: {', '.join(ran.split(chr(10)))}")
    v.restart()
    v.runs("kernel", "the start after it")
    still("at the end")


@case("KI-490", 30)
def the_older_version_once_after_the_days_update(v: Edge):
    """What the guide says for a look at 0.1.10 or an earlier version, whose updates do not wait: let the daily update run in the newer version first, and go back before the next one is due at 4 a.m. The timer runs the
    update in the newer version, as at the day's first start. In the older version, which is picked then, its next run is tomorrow, and the newer version comes back with its settings."""
    ran = "systemctl show -P ExecMainStatus uupd.service; systemctl show -P ActiveState uupd.service; sudo journalctl -b -u uupd.service -o cat --no-pager | grep -c 'Finished uupd.service'"
    v.update("good")
    v.restart()
    v.runs("good", "the newer version")
    mine = settings_are_changed(v)
    v.out("sudo mkdir -p /etc/systemd/system/uupd.timer.d; printf '[Timer]\\nRandomizedDelaySec=0\\n' | sudo tee /etc/systemd/system/uupd.timer.d/90-lab.conf; sudo systemctl daemon-reload; "
          f"sudo systemctl stop uupd.timer; sudo touch -d '2 days ago' {STAMP}; sudo systemctl start uupd.timer")
    said = v.answer(f"for i in $(seq 180); do sudo journalctl -b -u uupd.service -o cat --no-pager | grep -q 'Finished uupd.service' && break; sleep 5; done; {ran}", 1000)
    v.r.check(said.split() == ["0", "inactive", "1"], f"the daily update has run by its timer: {said.split()}")
    the_second_line_is_picked(v, "older")
    v.out("sudo systemctl enable --now uupd.timer")                                 # the cases run with the timer switched off, in this version's /etc too
    said = v.answer("sleep 60; date +%s; date -d \"$(systemctl show -P NextElapseUSecRealtime uupd.timer)\" +%s; date -d 'tomorrow 04:00' +%s; date -d 'today 04:00' +%s; systemctl is-active uupd.timer; "
                    "sudo journalctl -b -u uupd.service -o cat --no-pager | grep -c Starting")
    v.r.say(f"now, the next daily update, 4 a.m. tomorrow and today, the timer, runs in this start: {said.split()}")
    now, due, tomorrow, today, timer, runs = said.split()
    four = int(today) if int(now) < int(today) else int(tomorrow)
    v.r.check(four <= int(due) <= four + 901 and timer == "active" and runs == "0", "in the older version the next daily update is due at 4 a.m., and none has run")
    v.restart()
    v.runs("good", "the next start")
    now = a_persons_settings(v)
    v.r.check(now == mine, f"the password, the account and the network are there: {now.split()}")
    v.verdict()


@case("13.5 D-304 D-305 D-379", 30)
def a_restored_backup_is_older_than_the_withdrawal(v: Edge):
    """The disk of a PC is copied twice: before a newer version came, and when that one was loaded and the PC was switched off. The newer version runs, and the project takes it back: the address names the older
    one again. Then the disk is replaced by the one copy, and after that by the other; the TPM and the firmware's settings stay those of the PC. With the first copy the older version runs, and no update brings
    the newer one. With the second the PC starts the version that was taken back. Without the internet nothing changes. With it the older version does not come by itself, and TGOS says that it is older than the
    running one and offers the way back to it, not that a version failed here. The next version, with a higher number, arrives, starts and stays."""
    shows, reaches = "cat ~/lab-backup 2>/dev/null || echo none", "if timeout 10 bash -c '</dev/tcp/registry.tgos.lab/5000' 2>/dev/null; then echo reached; else echo no way; fi"
    state = "sudo ostree admin status; sudo cat /var/lib/tgos/failed-updates.json 2>&1; sudo grub2-editenv - list; " + BOOT_ID
    notice = "jq -r '.kind, .left, .now' /run/tgos/update-notice.json | xargs"

    def disk(do: str, copy: str = "lab-backup") -> None:
        """The disk alone, while the PC is off: -c makes a copy, -a puts it in the place of the disk, -d removes it. A copy inside the file takes only the room of what changes afterward, as `edge-base` does."""
        run("qemu-img", "snapshot", do, copy, v.dir / "disk.qcow2", check=True)

    def daily(name: str, arrives: bool = False) -> tuple[str, dict]:
        """The daily update, until what TGOS does after it has ended too: what TGOS wrote into the journal about a version, and what the page Updates shows then."""
        v.update(name, arrives=arrives, ends_well=True)
        v.out("for i in $(seq 120); do case $(systemctl show -P ActiveState uupd.service) in inactive|failed) break;; *) sleep 1;; esac; done")
        said = v.answer(f"{PROGRAM} status --json")
        if not said.startswith("{") or (page := json.loads(said)).get("skipped_list") != "read":
            raise Failed(f"TGOS does not say what updates do: {said[-600:]}")
        return v.answer(LAST_ABOUT_AN_UPDATE), page

    def number(name: str) -> str:
        return next((e["version"] for e in v.menu() if e["digest"] == v.images[name]), "no number")

    v.r.check((way := v.answer(reaches)) == "reached", f"the place where updates come from: {way}")
    v.r.check((kept := v.answer(f"echo before >~/lab-backup; {shows}")) == "before", f"a file of the person says that this is before the copy: {kept}")
    v.update("good", ends_well=True)
    old, new = number("older"), number("good")
    v.off()
    disk("-c")
    try:
        v.start()
        v.runs("good", "the newer version")
        v.r.check((kept := v.answer(f"echo after >~/lab-backup; {shows}")) == "after", f"now the file says that this is after the copy: {kept}")
        v.serve("older")
        v.off()
        disk("-a", "edge-base")
        v.start()
        v.runs("older", f"{new} was taken back, and the disk is the copy from before it came")
        there = v.names()
        v.r.check((kept := v.answer(shows)) == "none" and "good" not in there, f"that disk has neither the file nor the newer version: {kept}, {there}")
        said, page = daily("older")
        v.r.check((now := v.names()) == there and said == "" and page["skipped"] == [], f"no update brings the version that was taken back, and TGOS has nothing to say of any version: {now}, {said or 'nothing'}, {page['skipped']}")
        v.off()
        disk("-a")
    except Exception:
        v.r.say("--- the console since the last restart:\n" + v.console())       # `main` shows it only while the PC runs
        raise
    finally:
        v.cut()
        disk("-d")

    v.start(LAB_NET="restrict=on")
    v.runs("good", f"the disk is the copy with {new} loaded: the PC starts the version that was taken back")
    there = v.names()
    v.r.check((kept := v.answer(shows)) == "before" and there.startswith("*good | older"), f"it is that disk, nothing is loaded, and the older version is still there: {kept}, {there}")
    v.r.say("told at the login: " + v.answer(notice))
    v.r.check((way := v.answer(reaches)) == "no way", f"without the internet the place where updates come from: {way}")
    before = v.answer(state)
    said = v.answer("sudo systemctl reset-failed uupd.service; sudo timeout 1800 systemctl start uupd.service; echo exit $?; sudo systemctl stop uupd.service", 2000)      # and no second try a minute later
    v.r.say("uupd.service without the internet: " + v.out("sudo journalctl -b -u uupd.service -o cat --no-pager | tail -12 | cut -c1-300"))
    v.r.check("exit 1" in said.split("\n"), f"the daily update tries, and cannot: {said}")
    v.r.check(bool(re.search(r"^\* \S+ [0-9a-f]{64}\.\d+", before, re.M)) and bool(re.search(r"^boot_success=", before, re.M)) and bool(re.fullmatch(r"[0-9a-f-]{36}", before.split("\n")[-1])),
              f"the boot menu, TGOS's list (or that there is none) and GRUB's memory can be read:\n{before}")
    v.r.check((now := v.answer(state)) == before, "and that try changes none of them" + ("" if now == before else f":\n{now}"))
    v.r.check((said := v.answer(LAST_ABOUT_AN_UPDATE)) == "", f"nor does TGOS speak of a withdrawal or a failure: {said or 'nothing is said of any version'}")
    v.verdict()

    v.off()
    v.start()
    said, page = daily("older")
    v.r.check((now := v.names()) == there, f"with the internet again the update brings neither the older version nor anything else: {now}")
    v.r.check(f".{old} (" in said and "is older than the running version, " in said and f".{new}. It was not loaded" in said and "If the version that runs was taken back" in said and "failed" not in said and "was left" not in said,
              f"TGOS says why: older, and perhaps taken back, and not that it failed or was left here: {said}")
    skipped, back = page["skipped"], page["back"]
    v.r.check(len(skipped) == 1 and skipped[0].startswith(f"{old} (") and f", older than {new}, which ran here" in skipped[0], f"the page Updates says the same, and of no other version: {skipped}")
    v.r.check((back.get("possible"), back.get("leave"), back.get("keep")) == (True, new, old), f"and offers the way back from {new} to {old}: {back}")
    v.restart()
    v.runs("good", "the next start: still that version, for nobody chose another")
    v.r.check((told := v.answer(notice)) == f"older_offered {old} {new}", f"the person is told at the login: {told}")

    _, page = daily("clash", arrives=True)
    v.r.check(page["skipped"] == [], f"with the next version, {number('clash')}, no version is skipped anymore: {page['skipped']}")
    v.restart()
    v.runs("clash", "the next version")
    v.r.say("told at the login: " + v.answer(notice))
    there = v.names()
    _, page = daily("clash")
    v.r.check((now := v.names()) == there, f"the update after that brings nothing more: {now}; the way back from there: {page['back']}")
    v.restart()
    v.runs("clash", "the start after it: it stays")
    v.verdict()


RULE, OF_THE_IMAGE = "/etc/containers/policy.json", "/usr/share/tgos/update-rules.json"
NO_SIGNATURE, ANOTHER_KEY = "A signature was required, but no signature exists", "invalid signature when validating"          # why the container tools refuse an image


@case("9.8 D-388", 15)
def a_damaged_signature_rule(v: Edge):
    """The file that says which images may be loaded is empty, as after a power loss or a slip in an editor, and nothing can be loaded anymore. At the next start TGOS's rule is back, and the empty file is kept beside it. Under
    TGOS's address a version without a signature and one with another key's are refused; for this PC the lab's registry answers there. Then a right update arrives. TGOS's own keys sign nothing in the lab, so that one comes from
    the lab's address, whose rule is added to the repaired file as it was to the first one."""
    def read(path: str) -> dict:
        try:
            return json.loads(v.answer(f"sudo cat {path}"))
        except ValueError:
            return {}

    loads = f"sudo skopeo copy docker://{ADDRESS} dir:/var/tmp/lab-image 2>&1 | tail -n 1; sudo rm -rf /var/tmp/lab-image"
    v.r.check("invalid policy" in (said := v.answer(f"sudo truncate -s 0 {RULE}; sync; {loads}", 1800)), f"with the empty file nothing can be loaded: {said}")
    v.restart()
    ours, policy = read(OF_THE_IMAGE), read(RULE)
    there = policy.get("transports", {}).get("docker", {})
    v.r.check(bool(ours) and all(there.get(where) == rule for where, rule in ours.items()) and policy.get("default") == [{"type": "reject"}],
              f"TGOS's rule is back for {', '.join(ours) or 'nothing'}, and what no rule names is refused ({policy.get('default')})")
    kept = v.answer(f"sudo stat -c '%a %U %G %s' {RULE}.damaged")
    v.r.check(kept == "600 root root 0", f"the empty file is kept beside it: {kept}")
    said = v.answer("sudo journalctl -b -o cat --no-pager -u tgos-update-rule.service")
    v.r.check(f"{RULE} is damaged" in said and "put back the rule that updates must be signed" in said, f"the journal says so: {said[-900:]}")
    if not ours:
        raise Failed("this version has no rule of its own")

    maker = min(ours, key=len)
    v.out(f"printf '[[registry]]\nprefix = \"{maker}\"\nlocation = \"{REGISTRY}\"\ninsecure = true\n' | sudo tee /etc/containers/registries.conf.d/60-tgos-lab.conf")
    run("skopeo", "copy", "--quiet", "--src-tls-verify=false", "--dest-tls-verify=false", "--preserve-digests", "--remove-signatures",
        f"docker://{REGISTRY}/tgos:edge-good", f"docker://{REGISTRY}/tgos-unsigned:edge-good", check=True)
    for name, what, why in (("tgos-unsigned", "without a signature", NO_SIGNATURE), ("tgos", "with another key's", ANOTHER_KEY)):
        said = v.answer(f"sudo bootc switch --enforce-container-sigpolicy {maker}/{name}:edge-good 2>&1 | tail -n 4", 1800)
        v.r.check(why in said and v.names().startswith("*older"), f"a version {what} is refused ({v.names()}): {said[-600:]}")
    v.out("sudo rm /etc/containers/registries.conf.d/60-tgos-lab.conf")

    v.lab("image-update-test.sh", "guest-trust", VM=v.name)
    v.update("good")
    v.restart()
    v.runs("good", "a right update after it")
    v.r.check(all(read(RULE).get("transports", {}).get("docker", {}).get(where) == rule for where, rule in ours.items()), "the rule is still there")
    v.verdict()


THE_LOGINS_NOTE = "jq -r '[.kind, .weeks, .trouble] | join(\" | \")' /run/tgos/update-notice.json"


@case("2.8 D-387", 30)
def weeks_without_an_update(v: Edge):
    """The update server refuses every connection, and the PC is used once a week: its clock goes on as in `a-month-without-the-internet`. After two weeks of failed daily updates one message at the login says so, and why. The next
    login doesn't say it again. Then the server is back and has nothing newer, and a week later no message comes, although the last one is long enough ago."""
    def logged_in(n: int) -> None:
        desktop_is_open(v)
        ahead = int(v.answer("date +%s")) - time.time()
        v.r.check(abs(ahead - n * 86400) < 3600, f"the PC's clock is {n} days ahead of the real one: {ahead / 86400:.1f}")

    def on_day(n: int) -> None:
        v.off()
        v.start(time.strftime("-rtc base=%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + n * 86400)))
        logged_in(n)

    def daily_update(when: str, why: str) -> None:
        said = v.out("sudo systemctl reset-failed uupd.service; sudo timeout 1800 systemctl start uupd.service; echo exit $?; sudo systemctl stop uupd.service", 2000)
        noted = v.answer("sudo jq -r '\"why=\" + .why' /var/lib/tgos/update-tries.json")
        v.r.check(noted == f"why={why}", f"{when} the daily update {'fails, and TGOS notes that the server cannot be reached' if why else 'works again, and TGOS notes that'}: {noted} ({said})")

    def says_nothing(when: str) -> None:
        note, titles = v.answer(THE_LOGINS_NOTE), told(v)
        v.r.check(note.startswith("none |") and not titles, f"{when} the login says nothing: {note} {titles}")

    opens_by_itself(v, "tgos")
    listen(v)
    v.serve("older")
    # Masked, not disabled: at each login of the desktop Bazzite's bazzite-privileged-user-setup runs `timedatectl set-ntp true`, which switches chronyd on again, or else systemd-timesyncd.
    v.out("sudo systemctl mask --now chronyd.service systemd-timesyncd.service")
    # The timer stays switched on, but doesn't make up for the days while the PC was off: that run would come at any moment of the first 15 minutes.
    v.out("printf '[Timer]\nPersistent=false\n' | sudo systemctl edit --stdin --drop-in=90-lab.conf uupd.timer; sudo systemctl enable uupd.timer; sudo sed -i 's/^10.0.2.2 /127.0.0.1 /' /etc/hosts; sync")
    v.r.check(v.answer("timeout 10 bash -c '</dev/tcp/registry.tgos.lab/5000' 2>&1 | grep -o 'Connection refused' | sort -u") == "Connection refused", "the server refuses every connection")
    daily_update("on the first day", "server")
    for day in (7, 15):
        on_day(day)
        says_nothing(f"day {day}:")
        daily_update(f"day {day}:", "server")
    before = v.screen()
    v.restart()
    logged_in(15)
    high = on_the_screen(v, before)
    v.picture("no-update-for-two-weeks")
    note, titles = v.answer(THE_LOGINS_NOTE), told(v)
    v.r.check(note.startswith("no_updates | 2 | ") and "the update server couldn't be reached" in note, f"the next login has something to say: {note}")
    v.r.check(titles == ["The daily update hasn't worked for 2 weeks"] and high >= MESSAGE, f"one message on the screen says so, {high} points high: {titles}")
    v.restart()
    logged_in(15)
    says_nothing("the login after that one:")
    v.out("sudo sed -i 's/^127.0.0.1 ghcr.io /10.0.2.2 ghcr.io /; s/^127.0.0.1 registry/10.0.2.2 registry/' /etc/hosts")
    daily_update("the server is back:", "")
    on_day(23)
    says_nothing("day 23:")
    v.runs("older", "after these weeks")
    v.verdict()


@case("KI-324", 15)
def homebrews_folder_is_run_only_for_its_owner(v: Edge):
    """Homebrew's folder belongs to the first account. A shell runs `brew` out of it for that account alone (D-278): not for root, not for a second account, and not when the second one's desktop starts. The daily update, which is root, leaves it to a service that works as the
    owner (D-279)."""
    folder = "/home/linuxbrew/.linuxbrew"
    # The lab's disk is made without the unit that unpacks Homebrew at the very first start (lab/cloud/install-disk.sh).
    v.out("sudo systemctl unmask brew-setup.service; sudo systemctl start brew-setup.service")
    v.r.say(v.out(f"for i in $(seq 60); do [ -e /etc/.linuxbrew ] && break; sleep 2; done; stat -c '%u %n' /home/linuxbrew {folder} {folder}/bin/brew; id -u"))
    said = v.out(f"[ -O {folder} ] && bash -lic 'command -v brew && brew --version' 2>&1").strip()
    v.r.check(bool(re.search(rf"^{folder}/bin/brew$", said, re.M) and re.search(r"^Homebrew \d", said, re.M)), f"its owner has Homebrew in a new terminal: {said[-200:]}")
    note = "echo \"$(/usr/bin/id -u) $(/usr/bin/tr '\\0' ' ' </proc/$PPID/cmdline)\" >>/run/lab-who"
    v.out(f"echo {base64.b64encode(f'#!/bin/sh{chr(10)}{note}{chr(10)}'.encode()).decode()} | base64 -d >lab-note; chmod 755 lab-note; for n in brew lab-of-homebrew; do rm -f {folder}/bin/$n; cp lab-note {folder}/bin/$n; done; rm -f {folder}/etc/bash_completion.d/*; mkdir -p {folder}/etc/bash_completion.d; echo 'echo \"$(/usr/bin/id -u) completions\" >>/run/lab-who' >{folder}/etc/bash_completion.d/brew; "
          "sudo useradd -m lab2; printf 'f /run/lab-who 0666 root root -\n' | sudo tee /etc/tmpfiles.d/lab-who.conf; sudo systemd-tmpfiles --create /etc/tmpfiles.d/lab-who.conf")
    me, second = v.out("id -u").strip(), v.out("id -u lab2").strip()

    def ran(command: str = "true", start: str = "sudo truncate -s 0 /run/lab-who") -> dict:
        """Who ran something out of the folder while the command ran, by the numbers of the accounts."""
        return {line.split()[0]: line for line in v.answer(f"{start}; {command}; echo; cat /run/lab-who").splitlines() if re.match(r"\d+ ", line)}
    fresh = "env -i TERM=dumb PATH=/usr/bin:/usr/sbin HOME={}"                      # the connection of the lab has Homebrew in its PATH already, and then nothing is looked for
    shells = "for how in 'bash -lic' 'bash -ic' 'bash -lc' 'fish -ic'; do {} $how true; done >/dev/null 2>&1"
    who = ran(shells.format(fresh.format("$HOME")))
    v.r.check(me in who, f"what lies there is seen to run, for its owner: {who}")
    who = ran("(sudo -i true; sudo su - root -c true) >/dev/null 2>&1; " + shells.format("sudo " + fresh.format("/root")))
    v.r.check("0" not in who, f"a shell of root runs nothing out of it: {who.get('0', 'nothing')}")
    said = v.out("sudo truncate -s 0 /run/lab-who; sudo lab-of-homebrew 2>&1; cat /run/lab-who").strip()
    v.r.check("not found" in said and not re.search(r"^0 ", said, re.M), f"and `sudo` does not look for programs there: {said[:200]}")
    who = ran("sudo -iu lab2 true >/dev/null 2>&1; " + shells.format("sudo -u lab2 " + fresh.format("/var/home/lab2")))
    v.r.check(second not in who, f"nor does one of another account: {who.get(second, 'nothing')}")
    update = "for u in uupd uupd-manual; do systemctl show -p OnSuccess --value $u.service; done; uupd config-dump | jq .modules.brew.disable; sudo uupd --hw-check=false --disable-module-system --disable-module-flatpak 2>&1 | tail -3 | sed 's/^/uupd: /'"
    said = v.out(f"sudo truncate -s 0 /run/lab-who; {update}; cat /run/lab-who")
    v.r.check(said.split()[:3] == ["tgos-homebrew-update.service", "tgos-homebrew-update.service", "true"] and not re.search(r"^\d+ ", said, re.M), f"the update of the system runs nothing out of it, and has another service do that afterward: {said[:400]}")
    who = ran("sudo systemctl start tgos-homebrew-update.service")
    v.r.check(set(who) == {me} and "tgos-homebrew-update" in who[me], f"which works as the owner: {who} {v.out('systemctl show -p Result tgos-homebrew-update.service').strip()}")
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=lab2\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u lab2 -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the second account's desktop has started")
    who = ran("sleep 5", start="true")
    v.r.check(not set(who) - {me}, f"and ran nothing out of the folder: {who}")
    v.verdict()

@case("KI-347", 12)
def a_virtual_display_is_not_on_the_network(v: Edge):
    """The base gives a stream of Sunshine a display of its own with a program that has a network of its own, which leads nowhere (D-301), and the display is there as before. Sunshine itself is not in the image; the base's two scripts run as it would start them."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    v.out("mkdir -p .config/sunshine; touch .config/sunshine/sunshine.conf; sleep 5")
    screens = lambda: v.out("systemd-run --user --quiet --pipe --wait kscreen-doctor --json 2>/dev/null | jq -r '.outputs[] | \"\\(.name) \\(.enabled)\"'").split("\n")
    before = screens()                                            # a virtual display cannot be switched off, so kscreen-doctor has no "enabled" for it ("null")
    v.r.say(f"displays before: {before}")
    v.out("systemd-run --user --quiet --collect --unit=lab-vmon -p Type=oneshot -p RemainAfterExit=yes -E SUNSHINE_CLIENT_WIDTH=1280 -E SUNSHINE_CLIENT_HEIGHT=720 -E SUNSHINE_CLIENT_FPS=60 /usr/libexec/sunshine-start-vmon; sleep 3")
    now = screens()
    v.r.check(any("sunshine" in s for s in now) and [s for s in now if "sunshine" not in s] == [s for s in now if s.endswith(" false")], f"the stream has a display of its own, and the others are off: {now}")
    said = v.out("pgrep -c -x krfb-virtualmon; grep output_name .config/sunshine/sunshine.conf").split("\n")
    v.r.check(said[:2] == ["1", "output_name = Virtual-sunshine-vmon"], f"the program runs, and Sunshine is told which display to take: {said}")
    said = v.out("p=$(pgrep -x krfb-virtualmon); [ \"$(readlink /proc/$p/ns/net)\" != \"$(readlink /proc/self/ns/net)\" ] && echo alone; grep -ci ':1711 ' /proc/$p/net/tcp").split()       # 5905
    v.r.check(said[:1] == ["alone"] and said[-1] not in ("0", "alone"), f"it listens in a network of its own: {said}")
    said = v.out("at=$(hostname -I | cut -d' ' -f1); echo \"at $at\"; timeout 5 bash -c \"exec 3<>/dev/tcp/$at/5905 && head -c 3 <&3\" 2>&1; ss -Hltn 'sport = :5905'").strip()
    v.r.check(re.match(r"at \d", said) is not None and "refused" in said and "RFB" not in said and "LISTEN" not in said, f"nobody can reach it over the network: {said[:300]}")
    v.out("systemd-run --user --quiet --pipe --wait /usr/libexec/sunshine-stop-vmon; sleep 3")
    now = screens()
    v.r.check(not [s for s in now if "sunshine" in s] and any(s.endswith(" true") for s in now), f"the stream ends: its display is gone, and the PC's own is on again: {now}")
    v.r.check((said := v.out("pgrep -c -x krfb-virtualmon").strip()) == "0", f"and the program has ended: {said}")
    v.verdict()


CARD_SCRIPT_ENDS = "sudo udevadm settle; for i in $(seq 20); do pgrep -f 'block-device-event[.]sh' >/dev/null || break; sleep 1; done"   # else the base skips a card that comes: see the case below


@case("KI-255", 25)
def a_card_that_comes_back_at_once(v: Edge):
    """The base's script for SD cards runs once when a card goes and once when one comes, and the one that finds the other still at work ends without a word on the screen: `flock -n` in its `create_lock_file`. A hand is not that fast,
    but QEMU is. Each round takes the card out and puts it in again: first at once, then after two seconds, with ext4 and with btrfs, on which root makes Steam's folders. A card that stays closed for another reason than that lock is a fault.
    Then five cards in the first moments after a login, --rounds / 3 times: how long it takes until it is open, and what the PC waits for meanwhile (KI-255)."""
    v.off()
    kinds = {}
    for kind in ("ext4", "btrfs"):
        kinds[kind] = v.dir / f"edge-back-{kind}.raw"
        with kinds[kind].open("wb") as f:
            f.truncate(256 << 20)
        run(f"mkfs.{kind}", "-q", "-F" if kind == "ext4" else "-f", "-L", "labback", kinds[kind], check=True)
    v.start("-device sdhci-pci -drive if=none,id=slot -device sd-card,id=card,drive=slot " + " ".join(f"-blockdev driver=raw,node-name={kind},file.driver=file,file.filename={path}" for kind, path in kinds.items()))
    v.out("sudo systemctl unmask plasmalogin.service; kwriteconfig6 --file kscreenlockerrc --group Daemon --key Autolock false")       # it locks after five minutes in which nobody types, and a locked PC opens no card
    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    # once a second, for a round in which the card stays closed: who is at work on devices, and whether udev has something left to do
    look = ("(for i in $(seq {}); do echo \"$(cut -d' ' -f1 /proc/uptime) udev has work: $([ -e /run/udev/queue ] && echo yes || echo no); fs-verity: $(systemctl is-active tgos-verity-migrate.service); $(cut -d' ' -f2-4 /proc/pressure/io | xargs); $(ps -eo pid,ppid,etimes,stat,wchan:18,args | "
            "grep -E '[u]dev-worker|[u]devadm|[b]lock-device-event|[m]ount |[m]odprobe|[f]sck' | cut -c1-150 | sort | uniq | head -12 | tr -s ' ' | paste -sd ';'); "
            "started by udev: $(ps -o pid,ppid,etimes,stat,args --no-headers --ppid $(pgrep -d, -f '[u]dev-worker' || echo 0) | cut -c1-150 | tr -s ' ' | paste -sd ';')\"; sleep 1; done >/tmp/lab-udev 2>&1 &); ").format
    # what udev wrote (it tells everything: `udevadm control --log-level=debug`) on both sides of each second in which it wrote nothing, and which events of the kernel it has not finished
    gaps = ("journalctl -b --no-pager -o short-monotonic -u systemd-udevd -S @{} | tr -d '[' | awk '{{t=$1+0; if (n && t-at>1) print \"--- \" t-at \" s of silence after:\\n\" last \"\\n\" $0; n=1; at=t; last=$0}}' | cut -c1-300 | tail -n 40; tail -n 60 /tmp/lab-events").format
    skipped = lambda: int(v.answer("journalctl -b --no-pager -o cat | grep -c 'Failed to obtain lock for /dev/mmcblk0$'") or 0)

    def rounds(kind: str, pause: str) -> tuple[int, int, int]:
        """(rounds in which the card opened, in which it stayed closed because of the lock, in which it stayed closed without a word of that)"""
        opened = by_lock = silent = 0
        took = []
        v.out("sudo udevadm control --log-level=debug; (udevadm monitor --kernel --udev >/tmp/lab-events 2>&1 &); true")
        for n in range(1, v.rounds + 1):
            before, since = skipped(), v.answer("date +%s")
            v.qmp("blockdev-insert-medium", id="card", **{"node-name": kind})
            if there := v.answer(look(20) + "for i in $(seq 100); do findmnt -nro TARGET -S LABEL=labback && echo $((i / 5)) && break; sleep 0.2; done").split():
                opened += 1
                took.append(int(there[-1]))
                if took[-1] > 3:
                    v.r.say(f"{kind}{pause or ' at once'}, round {n}: {took[-1]} seconds\n" + v.answer("cat /tmp/lab-udev; " + gaps(since or 0)))
            else:
                by_lock, silent = (by_lock + 1, silent) if skipped() > before else (by_lock, silent + 1)
                v.r.say(f"{kind}{pause or ' at once'}, round {n}: the card stays closed. " + v.answer(f"lsblk -o NAME,FSTYPE,LABEL /dev/mmcblk0; journalctl -b --no-pager -o short-precise -S @{since or 0} | grep -E 'mmc|automount|block-device|card|udisks|run-[pru0-9]+' | tail -n 40; cat /tmp/lab-udev"))
            v.out(CARD_SCRIPT_ENDS + "; sudo umount /dev/mmcblk0; sync; true")
            v.qmp("blockdev-remove-medium", id="card")
            v.out("for i in $(seq 200); do [ -e /sys/block/mmcblk0 ] || break; sleep 0.1; done" + pause)
        v.r.say(f"{kind}{pause or ' at once'}: seconds until it was open: {took}")
        return opened, by_lock, silent

    for kind in kinds:
        opened, by_lock, silent = rounds(kind, "")
        v.r.check(not silent, f"{kind}: put in again at once, the card opened in {opened} of {v.rounds} rounds, and in {by_lock} the base's script skipped it because the one for the card that went was still at work; without a reason: {silent}")
        v.out(CARD_SCRIPT_ENDS)
        opened, by_lock, silent = rounds(kind, "; sleep 2")
        v.r.check(opened == v.rounds, f"{kind}: put in again after two seconds, it opened in {opened} of {v.rounds} rounds (skipped: {by_lock}, without a reason: {silent})")
        v.out(CARD_SCRIPT_ENDS)
    v.r.check(shown(v) == "Class=user LockedHint=no", f"nobody locked the screen meanwhile: {shown(v)}")
    took = []
    for n in range(1, max(v.rounds // 3, 1) + 1):
        v.restart()
        v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")
        v.out("sudo udevadm control --log-level=debug; (udevadm monitor --kernel --udev >/tmp/lab-events 2>&1 &); true")
        for _ in range(5):                                 # the first one, and four that come back at once
            before, since = skipped(), v.answer("date +%s")
            v.qmp("blockdev-insert-medium", id="card", **{"node-name": "ext4"})
            there = v.answer(look(60) + "for i in $(seq 300); do findmnt -nro TARGET -S LABEL=labback && echo $((i / 5)) && break; sleep 0.2; done").split()
            took.append(int(there[-1]) if there else "the lock" if skipped() > before else None)
            if took[-1] != "the lock" and (took[-1] is None or took[-1] > 3):
                v.r.say(f"after login {n}: {took[-1]} seconds\n" + v.answer("cat /tmp/lab-udev; " + gaps(since or 0)))
            v.out(CARD_SCRIPT_ENDS + "; sudo umount /dev/mmcblk0; sync; true")
            v.qmp("blockdev-remove-medium", id="card")
            v.out("for i in $(seq 200); do [ -e /sys/block/mmcblk0 ] || break; sleep 0.1; done")
    v.r.check(None not in took, f"five cards in the first moments after each login open within a minute each; seconds until then: {took}")
    v.verdict()
    v.off()
    for path in kinds.values():
        path.unlink()
    v.start()


@case("KI-345", 15)
def steams_folders_are_made_on_an_sd_card(v: Edge):
    """An SD card with btrfs, the file system that Bazzite gives a card for games. When it is mounted, root makes two folders for Steam on it. TGOS does that with a program of its own, which follows no link (D-300), and this is the check that
    nothing was lost: the published 0.1.9 passes too. The same for Proton's folder on a FAT card, which an administrator can turn on."""
    v.off()
    path = v.dir / "edge-steamcard.raw"
    with path.open("wb") as f:
        f.truncate(256 << 20)
    v.start(f"-device sdhci-pci -drive if=none,id=slot -device sd-card,id=card,drive=slot -blockdev driver=raw,node-name=steamcard,file.driver=file,file.filename={path}")

    def put_in() -> None:
        v.qmp("blockdev-insert-medium", id="card", **{"node-name": "steamcard"})

    def take_out(first: str = "sudo umount /dev/mmcblk0") -> None:
        v.out(f"{first}; sync")
        v.qmp("blockdev-remove-medium", id="card")
        v.out("for i in $(seq 20); do [ -e /sys/block/mmcblk0 ] || break; sleep 1; done; " + CARD_SCRIPT_ENDS)

    def mounted(label: str) -> str:
        """Where the card is mounted, as soon as the base's program is done with it."""
        return v.answer(f"for i in $(seq 60); do at=$(findmnt -nro TARGET -S LABEL={label}) && ! pgrep -f 'steamos-automount[.]sh' >/dev/null && break; sleep 1; done; echo \"$at\"").strip()
    v.out("sudo systemctl unmask plasmalogin.service")
    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    put_in()
    said = v.out("for i in $(seq 20); do [ -b /dev/mmcblk0 ] && break; sleep 1; done; sudo mkfs.btrfs -q -f -L labbtrfs /dev/mmcblk0; sudo blkid -p -o value -s TYPE /dev/mmcblk0").strip()
    v.r.check(said.endswith("btrfs"), f"an empty card is given btrfs: {said}")
    take_out("true")
    put_in()
    v.r.check(bool(at := mounted("labbtrfs")), f"it is put in again, and is mounted: {at or 'no'}")
    said = v.out(f"cd '{at or '/nowhere'}' && stat -c '%n %i %u' steamapps/*; stat -c '%n %u' steamapps; lsattr -d steamapps/* | grep -c '^[^ ]*C'").split("\n")
    v.r.check(said[:4] == ["steamapps/downloading 256 1000", "steamapps/temp 256 1000", "steamapps 1000", "2"], f"Steam's two folders are subvolumes of the first account, without copy-on-write: {said}")
    said = v.out(f"echo game >'{at}/steamapps/downloading/half' && echo written").strip()
    v.r.check(said == "written", f"the person writes there: {said}")
    take_out()
    put_in()
    said = v.out(f"cat '{mounted('labbtrfs')}/steamapps/downloading/half'").strip()
    v.r.check(said == "game", f"out and in again: what lay there is still there: {said}")

    proton = "$HOME/.local/share/Steam/steamapps/compatdata"
    v.out("sudo umount /dev/mmcblk0; sudo wipefs -qa /dev/mmcblk0; sudo mkfs.vfat -I -n LABFAT /dev/mmcblk0; sudo sed -i 's/COMPATDATA_BIND_MOUNT=\"0\"/COMPATDATA_BIND_MOUNT=\"1\"/' /etc/default/steamos-btrfs")
    take_out("true")
    put_in()
    v.r.check(bool(at := mounted("LABFAT")), f"a card with FAT is mounted: {at or 'no'}")
    said = v.out(f"echo prefix >\"{proton}/lab-prefix\"; cat '{at}/steamapps/compatdata/lab-prefix'; stat -c %u \"$HOME/.local\" \"{proton}\" | sort -u").split()
    v.r.check(said == ["prefix", "1000"], f"with the administrator's setting Proton's folder in the home shows up on it: {said}")
    # What the base's rule starts when a card goes. By then the disk is gone, and udisks may have taken the folder away with everything in it, so it is started here while the card is still in.
    said = v.out(f"part=$(findmnt -nro SOURCE '{at}'); sudo /usr/libexec/hwsupport/steamos-automount.sh remove ${{part#/dev/}}; grep -c compatdata /proc/self/mountinfo; findmnt -nro FSTYPE '{at}'; cat \"{proton}/lab-prefix\"").split()
    v.r.check(said == ["0", "vfat", "prefix"], f"before a card goes Proton's folder is taken off it, and the folder in the home is whole: {said}")
    take_out("true")
    said = v.answer("for i in $(seq 30); do findmnt -n -S LABEL=LABFAT >/dev/null || break; sleep 1; done; findmnt -nro TARGET -S LABEL=LABFAT").strip()
    v.r.check(not said, f"the card is pulled out, and its folder goes{': ' + said if said else ''}")
    said = v.answer("journalctl -b --no-pager -o cat | grep -E \"Steam's folders on|tgos-card-folders\"").strip()
    v.r.check(not said, f"the program refused nothing and did not fail{': ' + said if said else ''}")
    v.r.say(v.out("journalctl -b --no-pager -o cat | grep -F '**** Mounted'; grep -c tgos-card-folders /usr/libexec/hwsupport/steamos-automount.sh"))
    v.verdict()
    v.off()
    path.unlink()
    v.start()


@case("KI-349", 20)
def a_keyboard_at_a_locked_pc_is_named_after_the_unlocking(v: Edge):
    """A keyboard works at the lock screen, and nobody sees who plugs it in. After the unlocking a message names one that came while the PC was locked (D-303). A mouse is not named, nor a keyboard that was there before
    and comes back at another port."""
    v.off()
    v.start("-device qemu-xhci,id=xhci,p2=8,p3=8 -device usb-kbd,id=house,bus=xhci.0,port=1,serial=HOUSE")
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    v.out(f"systemd-run --user --quiet --unit=lab-notices dbus-monitor --session \"{NOTICES}\"; sleep 20")
    named = lambda: v.answer("journalctl --user -b -u lab-notices -o cat --no-pager | grep -A1 'Something that can type was plugged in while the PC was locked' | grep -o 'It calls itself .*[.]'; true").strip().split("\n")
    n, f = named(), v.out("cat /run/tgos-devices/keyboards 2>&1; true").strip()
    v.r.check(n == [""] and f.endswith("No such file or directory"), f"nothing is said about the keyboard that is there from the start: {n} {f}")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(3)
    v.qmp("device_add", driver="usb-kbd", id="stranger", bus="xhci.0", port="4", serial="STRANGER")
    v.qmp("device_add", driver="usb-mouse", id="mouse", bus="xhci.0", port="3")
    wait(10)
    v.r.check((n := named()) == [""], f"nothing is said while the screen is locked: {n}")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    wait(10)
    v.picture("the-message-about-the-keyboard")
    v.r.check((n := named()) == ['It calls itself "QEMU USB Keyboard".'], f"after the unlocking a message names the new keyboard, once: {n}")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(3)
    v.qmp("device_del", id="house")
    wait(4)
    v.qmp("device_add", driver="usb-kbd", id="house", bus="xhci.0", port="2", serial="HOUSE")
    wait(8)
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    wait(10)
    there = v.out("grep -lx HOUSE /sys/bus/usb/devices/*/serial | xargs -r dirname | xargs -r -n1 basename; true").strip()
    n = named()
    v.r.check(there.endswith("-2") and len(n) == 1, f"the keyboard of the PC comes back at another port ({there}), and nothing new is said: {n}")
    v.r.say(v.out("journalctl -b -u tgos-devices-while-locked.service --no-pager -o cat | tail -12; journalctl --user -b -u 'tgos-keyboard-notice*' --no-pager -o cat | tail -8"))
    v.verdict()


@case("12.4 KI-323", 20)
def a_card_in_a_usb_reader_waits_until_the_pc_is_unlocked(v: Edge):
    """A card reader that is a USB disk to the PC, as many built-in ones are (D-276). A card is in use when the screen is locked. Somebody takes it out: the kernel sees that, and udisks takes its folder away. Then they put another one in, and
    the kernel reads nothing of it. When the PC is unlocked the other card is there, and holds what it held before. After that the screen is locked with an empty reader, and the kernel reads nothing of a new card either. The reader has two DVD drives beside it, one of them with a disc: only that one is asked while the PC is locked."""
    v.off()
    cards = {"card 1": v.dir / "edge-labone.raw", "card 2": v.dir / "edge-labtwo.raw"}
    for n, (name, path) in enumerate(cards.items(), 1):
        with path.open("wb") as f:
            f.truncate(n * (64 << 20))
        run("mkfs.ext4", "-q", "-F", "-L", path.stem.removeprefix("edge-"), path, check=True)
    with (disc := v.dir / "edge-disc.raw").open("wb") as f:
        f.truncate(8 << 20)
    run("mkfs.ext4", "-q", "-F", "-L", "disc", disc, check=True)
    v.start("-device qemu-xhci,id=xhci -drive if=none,id=slot -device usb-bot,id=bot,bus=xhci.0 -device scsi-hd,removable=on,bus=bot.0,lun=0,id=reader,drive=slot -device scsi-cd,bus=bot.0,lun=1 "
            f"-drive if=none,id=disc,format=raw,readonly=on,file={disc} -device scsi-cd,bus=bot.0,lun=2,drive=disc "
            + " ".join(f"-blockdev driver=raw,node-name=c{n},file.driver=file,file.filename={path}" for n, path in enumerate(cards.values(), 1)))

    def put_in(name: str) -> None:                                                # QEMU gives every disk that can be changed a tray
        v.qmp("blockdev-open-tray", id="reader", force=True)
        v.qmp("blockdev-insert-medium", id="reader", **{"node-name": f"c{name[-1]}"})
        v.qmp("blockdev-close-tray", id="reader")

    def take_out() -> None:
        v.qmp("blockdev-open-tray", id="reader", force=True)
        v.qmp("blockdev-remove-medium", id="reader")

    def reader(wanted: str = "", seconds: int = 30) -> str:
        """The size in MB of the card in the reader and how often the kernel has read it, as the kernel knows it."""
        return v.answer(f"for i in $(seq {seconds}); do for d in /sys/block/sd*; do case $(readlink -f $d) in */usb*) said=$(($(cat $d/size) / 2048)); reads=$(awk '{{print $1}}' $d/stat);; esac; done; "
                     f"case $said in '{wanted}') break;; esac; sleep 1; done; echo $said MB, $reads reads").strip()

    def check(wanted: str, says: str) -> None:
        got = reader(wanted)
        v.r.check(got.startswith(f"{wanted} MB"), f"{says}: {got}")
    mount = lambda label: v.out(f"for i in $(seq 20); do [ -e /dev/disk/by-label/{label} ] && break; sleep 1; done; sudo udisksctl mount -b /dev/disk/by-label/{label} 2>&1").strip()

    def asked() -> str:
        """Of each DVD drive at USB how often it is asked by itself, and whether udev knows of a disc in it."""
        return v.out("for d in /sys/block/sr*; do case $(readlink -f $d) in */usb*) echo $(cat $d/events_poll_msecs):$(grep -c ID_CDROM_MEDIA=1 /run/udev/data/b$(cat $d/dev));; esac; done | sort -t: -k2 | xargs").strip()
    v.out("sudo systemctl unmask plasmalogin.service")
    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    check("0", "nothing is in the reader")
    put_in("card 1")
    check("64", "with the screen open the kernel sees a card")
    v.r.check("/run/media/root/labone" in (at := mount("labone")), f"and it can be mounted: {at or 'no'}")
    v.r.check((got := asked()) == "-1:0 -1:1", f"two DVD drives, one with a disc, are asked as often as all others: {got}")
    v.out("sudo dd if=/dev/urandom of=/run/media/root/labone/before bs=1M count=8 && sync")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(5)
    check("64", "with the screen locked it goes on")
    v.r.check((got := asked()) == "-1:0 1999:1", f"with the screen locked the DVD drive with the disc is asked every two seconds, and the empty one not: {got}")
    v.r.check((said := v.out("sudo dd if=/dev/urandom of=/run/media/root/labone/after bs=1M count=8 status=none && sync && sudo cat /run/media/root/labone/before /run/media/root/labone/after | wc -c").strip()) == str(16 << 20), f"and a program goes on writing to it: {said}")
    was = cards["card 2"].read_bytes()
    take_out()
    check("0", "it is taken out, and the kernel knows it")
    v.r.check(not (at := v.answer("for i in $(seq 20); do at=$(findmnt -nro TARGET /run/media/root/labone) || break; sleep 1; done; echo $at").strip()), f"its folder is gone: {at or 'yes'}")
    before = reader("0", 1)
    put_in("card 2")
    wait(15)                                                                      # the kernel asked every two seconds, if it asked
    v.r.check((got := reader("0", 1)) == before, f"with the screen locked the kernel reads nothing of another card: {got}, before {before}")
    v.r.check(cards["card 2"].read_bytes() == was, "nothing was written to it")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    check("128", "once the screen is unlocked the kernel sees it")
    v.r.check("/run/media/root/labtwo" in (at := mount("labtwo")), f"and it can be mounted: {at or 'no'}")
    v.r.check((said := v.out("sudo ls -A /run/media/root/labtwo | tr '\n' ' '").strip()) == "lost+found", f"it holds what it held before: {said}")
    v.r.check((got := asked()) == "-1:0 -1:1", f"the DVD drives are asked as before: {got}")
    v.out("sudo umount /run/media/root/labtwo; true")
    take_out()
    check("0", "it is taken out")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(5)
    before = reader("0", 1)
    put_in("card 1")
    wait(15)
    v.r.check((got := reader("0", 1)) == before, f"the screen was locked with an empty reader: the kernel reads nothing of a new card: {got}, before {before}")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    check("64", "once the screen is unlocked it does")
    v.r.check("/run/media/root/labone" in (at := mount("labone")), f"and it can be mounted: {at or 'no'}")
    v.r.say(v.out("journalctl -b -u tgos-devices-while-locked.service --no-pager -o cat | tail -12"))
    v.verdict()
    v.off()
    for path in (disc, *cards.values()):
        path.unlink()
    v.start()


@case("13.6 12.4 KI-321", 20)
def a_pci_device_waits_until_the_pc_is_unlocked(v: Edge):
    """New devices in slots of PCI Express, which is what a Thunderbolt or USB4 cable carries, plugged in while the screen is locked: the kernel gives them to no driver (D-274). A USB controller works, as a dock has one for its
    keyboard, and so does what was there before. When somebody unlocks the PC the others start to work."""
    v.off()
    disk = v.dir / "edge-ssd.raw"
    with disk.open("wb") as f:
        f.truncate(16 << 20)
    # The slots tell the kernel themselves of a new card, as they do on a PC and at a Thunderbolt cable. By default QEMU's firmware does it, and forgets it in a sleep.
    v.start("-global ICH9-LPC.acpi-pci-hotplug-with-bridge-support=off " + " ".join(f"-device pcie-root-port,id=rp{n},chassis={n + 10},slot={n + 10}" for n in range(1, 5)) + f" -blockdev driver=raw,node-name=ssd,file.driver=file,file.filename={disk}")
    service = "tgos-devices-while-locked.service"
    kinds = {"SSD": ("nvme", 1, "0x1b36:0x0010", {"drive": "ssd", "serial": "LAB"}), "network card": ("e1000e", 2, "0x8086:0x10d3", {}), "USB controller": ("qemu-xhci", 3, "0x1b36:0x000d", {}), "second card": ("igb", 4, "0x8086:0x10c9", {})}

    def plug(name: str) -> None:
        kind, slot, _, more = kinds[name]
        v.qmp("device_add", driver=kind, id=name.replace(" ", ""), bus=f"rp{slot}", **more)

    def works(name: str, seconds: int = 20) -> str:
        """The driver that has this device, "-" when it has none after so many seconds, or nothing when it is not there."""
        vendor, _, device = kinds[name][2].partition(":")
        return v.out(f"for i in $(seq {seconds}); do said=; for d in /sys/bus/pci/devices/*; do [ $(cat $d/vendor):$(cat $d/device) = {vendor}:{device} ] || continue; said=$(basename $(readlink $d/driver || echo -)); done; "
                     "[ ${said:--} = - ] || break; sleep 1; done; echo $said").strip()

    def check(names: dict, says: str) -> None:
        got = {n: works(n, 20 if wanted not in ("", "-") else 1) for n, wanted in names.items()}
        v.r.check(got == names, f"{says}: " + ", ".join(f"{n} {d or 'is not there'}" for n, d in got.items()))
    v.out("sudo systemctl unmask plasmalogin.service")
    v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0 and shown(v) == "Class=user LockedHint=no", f"somebody has logged in: {shown(v)}")
    plug("SSD")
    check({"SSD": "nvme"}, "with the screen open an SSD works as before")
    own = v.answer("for d in /sys/bus/pci/devices/*; do echo ${d##*/} $(basename $(readlink $d/driver || echo -)); done")
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(3)
    plug("network card")
    plug("USB controller")
    v.qmp("device_add", driver="usb-kbd", id="keys", bus="USBcontroller.0")
    wait(10)
    check({"SSD": "nvme", "network card": "-", "USB controller": "xhci_hcd"}, "with the screen locked a network card waits, a USB controller works, and what was there goes on")
    keys = v.out("grep -lx 'QEMU USB Keyboard' /sys/bus/usb/devices/*/product | while read p; do for i in ${p%/*}/*:*; do basename $(readlink $i/driver || echo -); done; done").split()
    v.r.check("usbhid" in keys, f"and a keyboard at that controller works: {keys}")
    cards = "ls /sys/class/net | wc -l"
    before = v.answer(cards).strip()
    v.qmp("device_del", id="SSD")
    v.r.check(v.ssh("for i in $(seq 30); do [ -e /dev/nvme0n1 ] || exit 0; sleep 1; done; exit 1")[0] == 0, "the SSD is pulled out")
    wait(3)
    plug("SSD")
    check({"SSD": "nvme"}, "it comes back to its slot while the screen is locked, and works")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    check({"SSD": "nvme", "network card": "e1000e", "USB controller": "xhci_hcd"}, "once the screen is unlocked everything works")
    v.r.check((n := v.out(f"for i in $(seq 20); do [ $({cards}) -gt {before} ] && break; sleep 1; done; {cards}").strip()) > before, f"and the PC has one more network card: before {before}, after {n}")

    def meanwhile() -> None:
        plug("second card")
    v.qmp("device_del", id="keys")                                                # QEMU would send the key that wakes the PC to it
    v.r.check(v.sleep(10, meanwhile=meanwhile), "the PC slept")
    v.r.check(shown(v) == "Class=user LockedHint=yes", f"and its screen is locked: {shown(v)}")
    wait(10)
    check({"SSD": "nvme", "network card": "e1000e", "USB controller": "xhci_hcd", "second card": "-"}, "what was there goes on, and a card that was plugged in during the sleep waits")
    now = v.out("for d in /sys/bus/pci/devices/*; do echo ${d##*/} $(basename $(readlink $d/driver || echo -)); done").splitlines()
    v.r.check(not (lost := [line for line in own.splitlines() if line not in now]), f"every device of the PC itself still has its driver: {lost or 'all'}")
    v.r.say(v.out(f"journalctl -b -u {service} --no-pager -o cat | tail -12"))
    v.r.check(sorted(v.out(f"systemctl show {service} -p ActiveState -p NRestarts").split()) == ["ActiveState=active", "NRestarts=0"], "the service did not have to be started again")
    v.out(f"sudo systemctl mask --now {service} 2>&1; true")
    check({"second card": "igb"}, "the help's way to switch it off lets it in at once")
    v.out(f"sudo systemctl unmask {service}; sudo systemctl start {service} 2>/dev/null; true")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    v.verdict()
    v.off()
    disk.unlink()
    v.start()


@case("KI-212", 15)
def a_driver_that_hands_out_the_processor(v: Edge):
    """Bazzite loads ryzen_smu at every start, with which root writes registers that the kernel's lockdown refuses on the other ways that are known here (D-243). Protected Gaming Mode refuses the driver, for root too;
    General Mode loads it only when root says so. (On this PC the driver finds no AMD processor of its kind and has nothing to hand out: this shows whether it is loaded.)"""
    here = lambda: "ryzen_smu" in v.answer("cut -d' ' -f1 /proc/modules").split()
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "the PC runs in Protected Gaming Mode")
    v.r.check("module_blacklist=ryzen_smu" in v.out("cat /proc/cmdline").split(), "its kernel command line refuses the driver")
    said = v.out("sudo cat /sys/module/kernel/parameters/module_blacklist").strip()
    v.r.check(said == "ryzen_smu", f"and the kernel took that word, not another of the same name: {said[-200:]}")
    start = v.out("cat /usr/lib/modules-load.d/ryzen_smu.conf; systemctl is-active systemd-modules-load.service").split()
    v.r.check(start == ["ryzen_smu", "active"] and not here(), f"Bazzite's line asks for it at the start, systemd passes the line over, and it is not loaded: {start}")
    said = v.out("sudo modprobe ryzen_smu 2>&1; xz -dc /usr/lib/modules/$(uname -r)/extra/ryzen_smu/ryzen_smu.ko.xz >/var/tmp/lab.ko; sudo insmod /var/tmp/lab.ko 2>&1; rm /var/tmp/lab.ko")
    v.r.check(said.count("Operation not permitted") == 2 and not here(), f"root does not load it either, by its name or as a file of another name: {said[-300:]}")
    for opened in (False, True):
        v.out("sudo touch /etc/modprobe.d/tgos-closed-hardware-access.conf" if opened else "true")
        v.r.say(v.out("sudo tgos mode general"))
        v.restart()
        v.r.check("Current boot: general" in v.out("tgos mode status") and "module_blacklist" not in v.out("cat /proc/cmdline"), "General Mode")
        v.r.check(here() == opened, "with the owner's empty file the start loads it, as Bazzite's does" if opened else "the start does not load it")
    v.out("sudo rm /etc/modprobe.d/tgos-closed-hardware-access.conf; sudo tgos mode general")
    v.restart()
    v.r.check(v.ssh("sudo modprobe ryzen_smu")[0] == 0 and here(), "without the file root loads it by its name")
    v.restart()
    v.r.check("Current boot: protected" in v.out("tgos mode status") and not here(), "the start after it is protected again, without the driver")
    v.verdict()


def kernels_line(v: Edge, change: str) -> None:
    """Another word on the kernel's line from the next start on. The day's own work of the PC may hold rpm-ostree for a while."""
    said = v.out(f"for i in $(seq 60); do said=$(sudo rpm-ostree kargs {change} 2>&1); case $said in *'ransaction in progress'*) sleep 5;; *) break;; esac; done; echo \"$said\" | tail -2")
    v.r.say(f"kernel's line, {change}: {said}")


# What `tgos status` says of the kernel's line (PM-1, K-6) and of TGOS's own guards.
SAYS_OF_THE_LINE = ("sudo tgos status --json | python3 -c 'import json, sys; d = json.load(sys.stdin); print(json.dumps({c[\"id\"]: [c[\"status\"], c[\"evidence\"], c[\"remediation\"]] for c in d[\"checks\"] "
                    "if c[\"id\"] in (\"PM-1\", \"K-6\")} | {\"guards\": [n[\"text\"] for n in d[\"guards\"][\"notes\"]]}))'")
A_PARAMETER = "proc_mem.force_override=ptrace"


@case("KI-552", 20)
def a_players_own_start_options(v: Edge):
    """A player blocked a driver with a start option of the kernel, and TGOS's own one stands behind it, so the kernel forgets the player's (KI-553). A parameter of Protected Gaming Mode went away (KI-552), and one of
    TGOS's guards is switched off (KI-555). The driver stays out, `tgos status` names each of the three, and its own commands put all of it right."""
    says = lambda: json.loads(v.answer(SAYS_OF_THE_LINE).strip().splitlines()[-1])
    modules = lambda: v.answer("cut -d' ' -f1 /proc/modules").split()
    kernels_list = lambda: v.out("sudo cat /sys/module/kernel/parameters/module_blacklist").strip()
    in_line = lambda: [w for w in v.out("cat /proc/cmdline").split() if w.startswith("module_blacklist=")]
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "the PC runs in Protected Gaming Mode")
    found = says()
    v.r.check(found["PM-1"][0] == found["K-6"][0] == "pass" and not found["guards"], f"before: PM-1 and K-6 pass, and nothing is said of the guards: {found}")
    name = next((n for n in ("i2c_i801", "lpc_ich", "iTCO_wdt") if n in modules()), None)
    if name is None:
        raise Failed("none of the three drivers is loaded, so there is nothing to block")
    from_its_file = f"sudo modprobe -a $(modinfo -F depends {name} | tr , ' ') 2>/dev/null; sudo insmod $(modinfo -n {name}) 2>&1"

    kernels_line(v, f"--delete=module_blacklist=ryzen_smu --delete={A_PARAMETER} --append=module_blacklist={name} --append=module_blacklist=ryzen_smu")
    v.restart()
    v.r.check(in_line() == [f"module_blacklist={name}", "module_blacklist=ryzen_smu"] and kernels_list() == "ryzen_smu", f"the player's word stands in front of TGOS's, and the kernel took the last one: {in_line()}, {kernels_list()}")
    v.r.say(v.out("journalctl -b -o cat --no-pager -u tgos-keep-blacklist.service; cat /run/modprobe.d/00-tgos-module-blacklist.conf"))
    v.r.check(name not in modules(), f"the start does not load {name}")
    v.r.check(not v.yes(f"sudo modprobe {name} 2>&1") and name not in modules(), "nor does modprobe")
    found = says()
    v.r.check(found["K-6"][0] == "warn" and found["K-6"][1].get("kept_blocked") is True and found["K-6"][1].get("unread_blacklist") == [name], f"K-6 says that TGOS keeps the driver blocked: {found['K-6']}")
    v.r.check(found["PM-1"][0] == "warn" and found["PM-1"][1].get("missing") == [A_PARAMETER] and "tgos-restore-parameters" in found["PM-1"][2], f"PM-1 names the parameter that is missing: {found['PM-1']}")

    v.r.say(f"root loads it from its file: {v.out(from_its_file)}")
    found = says()
    command = re.search(r"sudo rpm-ostree kargs (--append=module_blacklist=\w+(?:,\w+)*)", found["K-6"][2])
    v.r.check(name in modules() and found["K-6"][1].get("kept_blocked") is False and command is not None, f"then K-6 no longer says that it is blocked, and gives a command: {found['K-6'][2]}")
    if command:
        kernels_line(v, command[1])
    v.r.say(v.out("sudo ujust tgos-restore-parameters 2>&1 | tail -2; sudo systemctl mask tgos-kernel-guards.service 2>&1"))
    v.restart()
    v.r.check(set(kernels_list().split(",")) == {"ryzen_smu", name}, f"after K-6's command the kernel's own list has both: {in_line()}")
    said = v.out(from_its_file)
    v.r.check(name not in modules() and "Operation not permitted" in said, f"so root does not load it from its file either: {said}")
    found = says()
    v.r.check(found["PM-1"][0] == "pass" and A_PARAMETER in v.out("cat /proc/cmdline").split(), f"ujust tgos-restore-parameters put the parameter back: {found['PM-1']}")
    v.r.check(found["K-6"][0] == "pass", f"K-6 passes: {found['K-6']}")
    v.r.check(len(found["guards"]) == 1 and "sudo systemctl unmask tgos-kernel-guards.service" in found["guards"][0], f"the guard that is switched off is named: {found['guards']}")

    v.out("sudo systemctl unmask tgos-kernel-guards.service")
    kernels_line(v, f"--delete=module_blacklist={name} --delete=module_blacklist=ryzen_smu,{name}")
    v.restart()
    found = says()
    v.r.check(in_line() == ["module_blacklist=ryzen_smu"] and name in modules(), f"without the player's word the driver is back: {in_line()}")
    v.r.check(found["PM-1"][0] == found["K-6"][0] == "pass" and not found["guards"], f"and nothing is said anymore: {found}")
    v.verdict()


@case("KI-213", 15)
def programs_that_read_each_other(v: Edge):
    """A program without root opens the memory of another program of the same person, which it did not start (D-244): refused in both modes. Root and a debugger's own program go on, and the owner's
    file gives General Mode Bazzite's value back, but not Protected Gaming Mode, whose command line is measured, also when TuneD applies the owner's files again (the profile Performance)."""
    def reads(who: str = "") -> str:
        return v.out(f"sleep 60 & {who}python3 -I -c 'import sys; open(\"/proc/\" + sys.argv[1] + \"/mem\", \"rb\"); print(\"it reads\")' $! 2>&1 | tail -1; kill $!").strip()

    def state(name: str, protected: bool, can: bool) -> None:
        v.r.check(f"Current boot: {'protected' if protected else 'general'}" in v.out("tgos mode status"), name)
        value = v.out("cat /proc/sys/kernel/yama/ptrace_scope").strip()
        said = reads()
        v.r.check(value == str(int(not can)) and ("it reads" == said if can else "Permission denied" in said), f"{name}: ptrace_scope is {value}, and for a program of the same person: {said}")

    owners = "/etc/sysctl.d/60-tgos-attach.conf"
    state("Protected Gaming Mode", True, False)
    v.r.say(v.out("sudo tgos mode general"))
    v.restart()
    state("General Mode", False, False)
    v.r.check((said := reads("sudo ")) == "it reads", f"root reads it: {said}")
    said = v.out("env -u DEBUGINFOD_URLS gdb -nx -batch -ex starti -ex 'info registers rip' /usr/bin/true </dev/null 2>&1 | tail -3")
    v.r.check("rip " in said, f"a debugger runs a program that it starts: {said}")
    v.out(f"echo 'kernel.yama.ptrace_scope = 0' | sudo tee {owners} >/dev/null; sudo tgos mode general")
    v.restart()
    state("General Mode with the owner's file", False, True)
    v.restart()
    state("Protected Gaming Mode with the owner's file", True, False)
    said = v.out("sudo tuned-adm profile throughput-performance-bazzite 2>&1; sleep 3; tuned-adm active; sudo grep -c 'reapplying system sysctl' /var/log/tuned/tuned.log").splitlines()
    v.r.check(said[-2:-1] == ["Current active profile: throughput-performance-bazzite"] and said[-1] != "0", f"TuneD goes to Performance and reads the owner's files again: {said}")
    state("Protected Gaming Mode with the owner's file, and Performance", True, False)
    v.out(f"sudo rm {owners}")
    v.verdict()


# What docs/when-something-goes-wrong.md tells an owner who needs these devices (tests/test_edge_cases_lab.py compares the two)
JOIN_KVM = ("grep -q '^kvm:' /etc/group || grep '^kvm:' /usr/lib/group | sudo tee -a /etc/group", "sudo usermod -aG kvm $USER")
LEAVE_KVM = "sudo gpasswd -d $USER kvm"
VM_SOCKETS = ("sudo touch /etc/modprobe.d/tgos-closed-vm-sockets.conf", "printf '%s\\n' vsock_loopback vsock_diag | sudo tee /etc/modules-load.d/vsock.conf")


@case("KI-214", 12)
def what_programs_get_of_virtual_machines(v: Edge):
    """The kernel's helpers for virtual machines on a PC that runs none (D-260): a program without root gets no socket of theirs (AF_VSOCK) and does not open /dev/vhost-net and /dev/vhost-vsock,
    so it does not load the drivers behind them either. The owner joins the group kvm and brings the sockets back with the commands of docs/when-something-goes-wrong.md, and takes both away again.

    The lab's PC is a virtual machine itself, and for one with virtio devices systemd loads these sockets at every start (kmod-setup.c). A real PC has nothing of it, so the case takes them out first."""
    socket = "python3 -I -c 'import socket; socket.socket(40, 1, 0); print(\"a socket\")' 2>&1 | tail -1"
    opens = "python3 -I -c 'import os, sys; os.open(sys.argv[1], os.O_RDWR); print(\"open\")' /dev/{} 2>&1 | tail -1"
    rights = "stat -c '%n %a %G' /dev/kvm /dev/vhost-net /dev/vhost-vsock"
    ours = ["/dev/kvm 666 kvm", "/dev/vhost-net 660 kvm", "/dev/vhost-vsock 660 kvm"]
    owners = "/etc/modprobe.d/tgos-closed-vm-sockets.conf /etc/modules-load.d/vsock.conf /etc/modprobe.d/tgos-closed-protocols.conf /etc/modules-load.d/sctp.conf"
    sctp = "python3 -I -c 'import socket; socket.socket(2, 1, 132); print(\"a socket\")' 2>&1 | tail -1; grep -c '^sctp ' /proc/modules"
    devices = ("vhost-net", "vhost-vsock")
    here = lambda: sorted(m for m in v.answer("cut -d' ' -f1 /proc/modules").split() if "vsock" in m or m.startswith("vhost"))

    def like_a_pc(name: str) -> list[str]:
        there = here()
        v.out("sudo systemctl stop sshd-vsock.socket; for m in vsock_diag vsock_loopback vmw_vsock_virtio_transport vmw_vsock_virtio_transport_common vsock; do sudo modprobe -r $m; done")
        v.r.check(not (left := here()), f"{name}: loaded at the start {there}, and taken out, as on a PC that is no virtual machine; left: {left} "
                  + (v.out("grep vsock /proc/modules; sudo ss --vsock -anp") if left else ""))
        return there

    def closed(name: str) -> None:
        v.r.check("vsock_loopback" not in like_a_pc(name), f"{name}: not even systemd loads the way from the PC to itself")
        said = [v.out(socket).strip(), *(v.out(opens.format(d)).strip() for d in devices)]
        v.r.check("not supported" in said[0] and all("Permission denied" in s for s in said[1:]), f"{name}: a program asks for a socket and for the two devices: {said}")
        v.r.check(not (loaded := here()), f"{name}: and the kernel loads nothing for it: {loaded}")
        v.r.check((said := v.out(rights).splitlines()) == ours, f"{name}: who may open what: {said}")

    closed("the image as it is")
    v.out("sudo systemd-tmpfiles --create --prefix=/dev")
    v.r.check((said := v.out(rights).splitlines()) == ours, f"the same after somebody ran systemd-tmpfiles once more: {said}")

    v.out("sed '/^blacklist sctp$/d' /usr/lib/modprobe.d/tgos-closed-protocols.conf | sudo tee /etc/modprobe.d/tgos-closed-protocols.conf >/dev/null")
    said = v.out(sctp).splitlines()
    v.r.check(said[1:] == ["0"] and "not supported" in said[0], f"SCTP, with a copy of the list of protocols that leaves it out: the guard in the kernel still loads nothing for a program without root (D-341): {said}")
    v.out(f"{'; '.join((*JOIN_KVM, *VM_SOCKETS))}; echo sctp | sudo tee /etc/modules-load.d/sctp.conf")
    v.restart()
    said = v.out(sctp).splitlines()
    v.r.check(said == ["a socket", "1"], f"and with its name in /etc/modules-load.d as well, as that list says, it gets one: {said}")
    there = like_a_pc("the owner in the group kvm, with the two files for the sockets")
    v.r.check("vsock_diag" in there, f"the start loaded their list as well, which only the second file asks for: {'vsock_diag' in there}")
    said = v.out(socket).strip()
    v.r.check("not supported" in said and not here(), f"with the owner's files too a program does not make the kernel load them: {said}, {here()}")
    v.out("sudo systemctl restart systemd-modules-load.service")                               # a PC that is no virtual machine has only this at its start
    said = v.out(socket).strip()
    v.r.check(said == "a socket" and {"vsock_loopback", "vsock_diag"} <= set(here()), f"what loads them at the start does it once more, and a program gets a socket: {said}, {here()}")
    said = [v.out(opens.format(d)).strip() for d in devices]
    v.r.check(said == ["open", "open"] and {"vhost_net", "vhost_vsock"} <= set(here()), f"the owner opens both devices, and the kernel loads the drivers: {said}, {here()}")
    said = [v.out(f"sudo setpriv --reuid=$(id -u) --regid=$(id -g) --clear-groups {opens.format(d)}").strip() for d in devices]
    now = v.out(rights).splitlines()
    v.r.check(all("Permission denied" in s for s in said) and now == ours, f"with the drivers there the devices stay closed to a program without the group: {said}, {now}")

    v.out(f"sudo rm {owners}; {LEAVE_KVM}")
    v.restart()
    closed("without the group and the files")
    said = v.out(sctp).splitlines()
    v.r.check(said[1:] == ["0"] and "not supported" in said[0], f"and SCTP is closed again: {said}")
    said = v.out(f"sudo {opens.format('vhost-vsock')}").strip()
    v.r.say(f"root opened /dev/vhost-vsock ({said}), as for a virtual machine that has a socket, and a program asks for one: {v.out(socket).strip()}; loaded: {here()}")
    v.verdict()


# Who may wait for other computers: programs that every PC of this kind runs, and why. (sshd is the lab's own.)
WAITS = {"avahi-daemon": "names of printers and other devices", "NetworkManager": "the network's address", "dhcpcd": "the network's address", "chronyd": "the time",
         "kdeconnectd": "the owner's phone", "sshd": "the lab"}
# Tries every port from a second network, as another computer in the house would: "PORT open" or "PORT closed".
KNOCK = "import socket, sys\nfor p in sys.argv[1:]:\n s = socket.socket(); s.settimeout(3)\n print(p, 'closed' if s.connect_ex(('10.88.0.1', int(p))) else 'open')"

# Another computer of that second network: it writes down the first word of each name that somebody asks all computers for (LLMNR).
OVERHEAR = """import socket, struct
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.bind(('', 5355)); s.settimeout(12)
s.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, struct.pack('4s4s', socket.inet_aton('224.0.0.252'), socket.inet_aton('10.88.0.2')))
try:
 while True:
  d = s.recv(2000); print('asked for', d[13:13 + d[12]].decode('ascii', 'replace'), flush=True)
except TimeoutError: print('ended')"""
# Asks all computers of that network for the name "control", so that a silent network is not taken for a silent PC.
ASK_ALL = """import socket
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton('10.88.0.1'))
s.sendto(bytes([0, 1, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 7]) + b'control' + bytes([0, 0, 1, 0, 1]), ('224.0.0.252', 5355))"""


@case("KI-269", 15)
def what_another_computer_reaches(v: Edge):
    """Which programs of a PC with an open desktop wait for other computers, after fwupd's daily look for new lists: over TCP and UDP. Then which of the TCP ports the firewall lets another computer
    reach, over IPv4. (UDP gives no answer that tells an open port from a closed one, so those are only listed.) And whether the PC asks everybody for a name (KI-315). Needs the internet."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")
    said = v.out("sudo fwupdmgr refresh --force --no-unreported-check 2>&1; echo ended $?; sleep 5; systemctl is-active fwupd passim; journalctl -b -o cat -u fwupd | grep -i passim")
    v.r.check("ended 0" in said.splitlines(), f"fwupd gets its new lists: {said[-600:]}")
    v.r.say(f"a program asks for Passim: {v.out('busctl --system --timeout=60 get-property org.freedesktop.Passim / org.freedesktop.Passim DaemonVersion 2>&1')[-300:]}")
    found = {}
    for line in v.out("sudo ss -Htulnp").splitlines():
        kind, _, _, _, here, _, *who = line.split()
        address, port = here.rsplit(":", 1)
        if not re.match(r"127\.|\[::1\]|\[::ffff:127\.", address) and not address.endswith("%lo"):
            for name in re.findall(r'\("([^"]+)"', " ".join(who)) or ["the kernel"]:
                found.setdefault(name, set()).add(f"{kind} {port}")
    for name, ports in sorted(found.items()):
        v.r.say(f"waits for other computers: {name}: {', '.join(sorted(ports))}")
    v.out("sudo ip netns add lab; sudo ip link add lab0 type veth peer name lab1 netns lab; sudo ip addr add 10.88.0.1/24 dev lab0; sudo ip link set lab0 up; "
          "sudo ip netns exec lab ip addr add 10.88.0.2/24 dev lab1; sudo ip netns exec lab ip link set lab1 up; sleep 3; sudo firewall-cmd --get-default-zone")
    tcp = sorted({port.split()[1] for ports in found.values() for port in ports if port.startswith("tcp")}, key=int)
    said = v.out(f"echo {base64.b64encode(KNOCK.encode()).decode()} | base64 -d | sudo ip netns exec lab python3 - {' '.join(tcp)} 2>&1")
    v.r.say("another computer reaches over TCP: " + (", ".join(f"{name} at {p}" for p in tcp if f"{p} open" in said.splitlines() for name, ports in sorted(found.items()) if f"tcp {p}" in ports) or "nothing"))
    v.r.check("22 open" in said.splitlines(), f"the way from there to the PC is open (the lab's own sshd answers): {' '.join(said.split())[-300:]}")
    as_file = lambda text: f"echo {base64.b64encode(text.encode()).decode()} | base64 -d"

    def overheard() -> list[str]:
        """What the second computer hears while the PC looks for one by its bare name."""
        v.out(f"({as_file(OVERHEAR)} | sudo ip netns exec lab python3 - >/tmp/overheard 2>&1 &); sleep 2")
        answer = v.out("resolvectl query lab-other-pc 2>&1; getent hosts lab-other-pc")
        v.r.say(f"the PC looks for a computer by its bare name: {' '.join(answer.split())[-300:]}")
        return v.out(f"{as_file(ASK_ALL)} | python3 -; for i in $(seq 60); do grep -q ended /tmp/overheard && break; sleep 0.5; done; cat /tmp/overheard").splitlines()

    heard = overheard()
    v.r.check("asked for control" in heard and "asked for lab-other-pc" not in heard, f"another computer hears a question for all, and none for that name (KI-315): {', '.join(heard)[-300:]}")
    v.out("sudo mkdir -p /etc/systemd/resolved.conf.d; sudo touch /etc/systemd/resolved.conf.d/90-tgos-no-llmnr.conf; sudo systemctl restart systemd-resolved; sleep 3")
    heard = overheard()
    v.r.check("asked for lab-other-pc" in heard, f"with an empty file in /etc in the place of TGOS's the PC asks for it, so that the silence before was the setting's: {', '.join(heard)[-300:]}")
    v.out("sudo ip link del lab0; sudo ip netns del lab")
    more = sorted(set(found) - set(WAITS))
    v.r.check(not more, f"nothing waits for other computers but {', '.join(WAITS)}{': ' + ', '.join(more) if more else ''}")
    v.verdict()


# image/build/root-programs.py asks the PC itself, in the folders that hold programs: what is not as its list says, and how many programs there are.
AS_ROOT = """import importlib.util, pathlib
spec = importlib.util.spec_from_file_location('root_programs', '/tmp/root-programs.py'); rp = importlib.util.module_from_spec(spec); spec.loader.exec_module(rp)
root = pathlib.Path('/'); found = rp.privileged(root, {f.name for f in root.iterdir()} - {'usr', 'etc', 'opt', 'var'} | {'var/' + f.name for f in pathlib.Path('/var').iterdir()} - {'var/usrlocal', 'var/opt'})
print(*rp.problems(root, found), f'{len(found)} programs', sep='\\n')"""


@case("KI-117", 10)
def programs_that_run_as_root_for_anybody(v: Edge):
    """Which programs of a running PC have more rights than the person who starts them: those of the list that was read (image/build/root-programs.py) and no other. The one that says to GRUB that a
    start went well says nothing for a program without root (KI-117), and those that are of use to an administrator work behind sudo."""
    v.out(f"echo {base64.b64encode(gzip.compress((REPO / 'image/build/root-programs.py').read_bytes(), mtime=0)).decode()} | base64 -d | gunzip >/tmp/root-programs.py")
    *more, count = v.out(f"echo {base64.b64encode(AS_ROOT.encode()).decode()} | base64 -d | sudo python3 -I - 2>&1").splitlines() or ["nothing"]
    for line in more:
        v.r.say(line)
    v.r.check(not more and bool(re.fullmatch(r"[1-9]\d* programs", count)), f"every program with more rights than its caller is as the list says: {count}, {len(more)} are not")
    flag, tell = "$(sudo grub2-editenv - list | grep '^boot_success=')", "/usr/bin/grub2-set-bootflag boot_success 2>&1"
    said = v.out(f"{WRITABLE.format('/boot')}; was={flag}; sudo grub2-editenv - set boot_success=0; {tell}; echo \"without root: {flag}\"; sudo {tell}; echo \"as root: {flag}\"; "
                 f"[ -z \"$was\" ] || sudo grub2-editenv - set \"$was\"; {AS_BEFORE.format('/boot')}").splitlines()
    v.r.check("as root: boot_success=1" in said, f"root can tell GRUB that a start went well: {said}")
    v.r.check("without root: boot_success=0" in said, f"a program without root cannot (KI-117): {said}")
    said = v.out("LC_ALL=C chage -l $USER 2>&1 | tail -1; LC_ALL=C sudo chage -l $USER 2>&1 | head -1; sudo groupadd labgroup; sudo gpasswd -a $USER labgroup 2>&1; sudo gpasswd -d $USER labgroup 2>&1; sudo groupdel labgroup").splitlines()
    v.r.say(f"without sudo: {said[0] if said else 'nothing'}")
    v.r.check(len(said) == 4 and said[1].startswith("Last password change") and said[2].startswith("Adding user") and said[3].startswith("Removing user"), f"behind sudo they work: {said[1:]}")
    gate = "$(ip -4 route show default | awk '{print $3; exit}')"
    said = v.out(f"arping -c 1 -w 3 {gate} 2>&1 | tail -1; sudo arping -c 1 -w 3 {gate} 2>&1 | tail -1").splitlines()
    v.r.check(len(said) == 2 and "Received 1 response" in said[1], f"arping without sudo and behind it: {said}")
    said = v.out("podman unshare id -u").strip()
    v.r.check(said == "0", f"containers without root go on: {said}")
    v.verdict()


WITHOUT_THE_CHIP = "systemd.setenv=SYSTEMD_CRYPTSETUP_USE_TOKEN_MODULE=0"      # docs/when-something-goes-wrong.md: systemd leaves the disk's keys for chips alone and asks for the passphrase


class SecondDisk:
    """A second, encrypted disk that the start opens, and what is typed when the start asks for it. Only digits are typed: a start that is still at the boot menu does nothing with them."""
    passphrase, pin = "1357924680", "246810"
    path = "/dev/disk/by-id/virtio-labsecret"

    def __init__(self, v: Edge, shots: str):
        self.v, self.shots, self.file = v, shots, v.dir / "edge-secret.qcow2"
        self.device = f"-drive file={self.file},if=none,id=secret,format=qcow2 -device virtio-blk-pci,drive=secret,serial=labsecret"
        self.questions: list[str] = []
        self.ways = ["keyboard", "serial console"]         # the start asks at both; the first that it listens to is used from then on

    def is_open(self) -> bool:
        return "crypt" in self.v.out(f"lsblk -nro TYPE {self.path}").split()

    def types(self, digits: str, way: str) -> None:
        if way == "keyboard":
            for d in [*digits, "ret"]:
                self.v.qmp("send-key", keys=[{"type": "qcode", "data": d}])
                time.sleep(0.2)
        else:
            with socket.socket(socket.AF_UNIX) as s:
                s.connect(str(self.v.dir / "run/serial.sock"))
                s.sendall(f"{digits}\r".encode())
                time.sleep(1)

    def asked(self, old: str, *answers: str) -> None:
        """A start that asks for something: once the question is there, each answer is typed, the last one until the disk is open."""
        v = self.v
        for _ in range(40):                                # where the console does not show the question, two minutes are enough for any start to come to it
            wait(3)
            if re.search("(?i)passphrase|token PIN", v.console()):
                break
        wait(5)
        for n, answer in enumerate([*answers, answers[-1], answers[-1], answers[-1]]):
            run(REPO / "lab/vm-display.py", v.name, "shot", OUT / f"{self.shots}-{len(self.questions)}.png", env={**os.environ, "LAB_ROOT": str(LAB)})
            self.questions.append((re.findall("(?i)[^\n]*(?:passphrase|token PIN)[^\n]*", v.console()) or ["nothing on the console"])[-1].strip())
            v.r.say(f"the start asks: {self.questions[-1]}")
            self.types(answer, way := self.ways[n % len(self.ways)])
            for _ in range(8):
                wait(3)
                rc, new = v.ssh(BOOT_ID, 15)
                if rc == 0 and new and new != old:
                    self.ways[:] = [way]
                    return v.up()
        v.r.say(v.console()[-3000:])
        raise Failed("the disk did not open")

    def other_secure_boot(self, sb: str, *answers: str) -> None:
        v = self.v
        old = v.out(BOOT_ID)
        v.off()
        v.console_from = v.console_length()
        v.start(self.device, wait=False, sb=sb)
        self.asked(old, *answers)

    def again(self, *answers: str) -> None:
        v = self.v
        old = v.out(BOOT_ID)
        v.console_from = v.console_length()
        v.ssh("sudo systemctl reboot", 60)
        self.asked(old, *answers)

    def line(self, change: str) -> None:
        kernels_line(self.v, change)

    def make(self) -> None:
        """The disk is made, encrypted with the passphrase and named in the kernel's line, and the PC has started once with it."""
        v = self.v
        run("qemu-img", "create", "-q", "-f", "qcow2", self.file, "1G", check=True)
        v.off()
        v.start(self.device)
        said = v.out(f"printf %s {self.passphrase} | sudo cryptsetup luksFormat -q --type luks2 --pbkdf pbkdf2 --pbkdf-force-iterations 1000 {self.path} - && sudo cryptsetup luksUUID {self.path}").split()
        if not said or not re.fullmatch("[0-9a-f-]{36}", said[-1]):
            raise Failed(f"no encrypted disk: {said}")
        self.line(f"--append=rd.luks.uuid=luks-{said[-1]}")
        self.again(self.passphrase)
        v.r.check(self.is_open(), "the start asked for the passphrase, and it opens the disk")

    def sets_up(self, answers: str) -> str:
        """`ujust setup-luks-tpm-unlock`, with ANSWERS at its questions."""
        return self.v.out(f"printf {shlex.quote(answers)} | sudo env PASSWORD={self.passphrase} NEWPIN={self.pin} /usr/libexec/luks-enable-tpm2-autounlock 2>&1; echo ended $?", 1800)


@case("KI-135", 35)
def an_encrypted_disk_and_the_security_chip(v: Edge):
    """A second disk, encrypted, that the start opens. `ujust setup-luks-tpm-unlock` gives a key for it to the TPM (D-269): then the start asks for the PIN and not for the passphrase, a wrong PIN opens
    nothing and the chip counts it, no initramfs is built on the PC, and the verdict stays. With Secure Boot off the start asks for the passphrase after the PIN. Without a PIN the disk opens by itself,
    with a changed line in the boot menu too (KI-316)."""
    d = SecondDisk(v, "disk-question")
    passphrase, pin, disk, questions = d.passphrase, d.pin, d.path, d.questions
    is_open, again, other_secure_boot, line, sets_up = d.is_open, d.again, d.other_secure_boot, d.line, d.sets_up
    wrong_pins = lambda: int((v.answer("sudo tpm2_getcap properties-variable | grep LOCKOUT_COUNTER").split() or ["0"])[-1], 0)

    d.make()
    v.verdict()

    bazzites = "bash" in v.answer("head -1 /usr/libexec/luks-enable-tpm2-autounlock")
    said = sets_up("y\\n" if bazzites else "\\n")        # the Enter key at every question; Bazzite's own program wants a "y" before it begins
    v.r.check("ended 0" in said.splitlines(), f"the chip gets a key for the disk: {said[-700:]}")
    asks = v.out(f"sudo cryptsetup luksDump --dump-json-metadata {disk} | jq -c '[.tokens[].\"tpm2-pin\"]'").strip()
    v.r.check(asks == "[true]", f"with the usual answers the key asks for a PIN: {asks}")
    built = "rpm-ostree status --json | jq '.deployments[0].\"regenerate-initramfs\"'"
    if bazzites:
        v.restart()
        v.r.say(f"the disk is {'open' if is_open() else 'closed'} after a start at which nothing was typed; the PC builds an initramfs of its own: {v.out(built).strip()}")
        return v.verdict()

    before = wrong_pins()
    again("999999", pin)
    v.r.check(is_open() and "token PIN" in questions[-1] and wrong_pins() > before, f"the start asks for the PIN; a wrong one opens nothing, and the chip counts it ({before}, then {wrong_pins()}); the right one opens the disk")
    own = v.out(built).strip()
    v.r.check(own == "false", f"no initramfs was built on the PC: {own}")
    v.verdict()

    other_secure_boot("off", pin, passphrase)
    v.r.check(is_open() and "token PIN" in questions[-2] and "passphrase" in questions[-1] and "disabled" in v.out("mokutil --sb-state"), "with Secure Boot off the PIN is not enough: the start asks for the passphrase after it")

    kernels_line(v, f"--append={WITHOUT_THE_CHIP}")
    other_secure_boot("on", passphrase)
    v.r.check(is_open() and "passphrase" in questions[-1], "whoever forgot the PIN adds the help page's words to the kernel's line, and the start asks for the passphrase")
    kernels_line(v, f"--delete={WITHOUT_THE_CHIP}")

    said = sets_up("\\nn\\nWITHOUT PIN\\n")
    v.r.check("ended 0" in said.splitlines(), f"a key that needs no PIN takes its place: {said[-300:]}")
    kernels_line(v, "--append=lab.changed=1")
    v.restart()
    changed = "lab.changed=1" in v.out("cat /proc/cmdline").split()
    v.r.check(is_open() and changed, "then the disk opens by itself, although the line in the boot menu has changed (KI-316)" + ("" if changed else ": but the line has not changed"))
    v.verdict()

    said = v.out("printf 'y\\n' | sudo /usr/libexec/luks-disable-tpm2-autounlock 2>&1; echo ended $?")
    again(passphrase)
    v.r.check(is_open() and "ended 0" in said.splitlines() and "passphrase" in questions[-1], f"`ujust remove-luks-tpm-unlock` takes the key away, and the start asks for the passphrase: {said[-300:]}")


# What docs/when-something-goes-wrong.md is to say to whoever forgot a password: the word for the kernel's line, and the command for a new passphrase of an encrypted disk
RESCUE_WORD = "rescue"
NEW_PASSPHRASE = "systemd-cryptenroll --unlock-tpm2-device=auto --password"      # for the system's disk as it is, for another one with the disk's name at the end
TEST_PASSPHRASE = "cryptsetup -v open --test-passphrase --disable-external-tokens"      # then the disk; no key that the chip holds counts


@case("IN-14", 20)
def a_new_passphrase_with_the_pin(v: Edge):
    """The disk's passphrase is forgotten and the PIN is still known: the help page's command lets the chip, with the PIN, vouch for a new passphrase. The new one opens the disk, the old one still does,
    the start still asks for the PIN, and with Secure Boot off, where the PIN is not enough, the new passphrase opens the disk at the start. The disk is a second one, as in the case of the chip.
    The command runs as the page has it for the system's disk, with no disk named, and as it has it for a second disk. With none named, systemd-cryptenroll takes the LUKS2 disk behind /var. The
    lab's own /var is not encrypted: in a mount namespace of its own, which nothing outside sees, a btrfs on the test disk lies on /var (a PC's /var is on btrfs too).
    The PIN and the new passphrase are given in the variables that systemd-cryptenroll reads in place of its questions (PIN, NEWPASSWORD)."""
    new, named = "8642097531", "7531864209"
    d = SecondDisk(v, "new-passphrase-question")
    opens = lambda word: v.yes(f"printf '%s\\n' {word} | sudo {TEST_PASSPHRASE} {d.path}")
    keys = lambda: v.answer(f"sudo cryptsetup luksDump --dump-json-metadata {d.path} | jq -c '[(.keyslots | length), [.tokens[].\"tpm2-pin\"]]'")

    d.make()
    bazzites = "bash" in v.answer("head -1 /usr/libexec/luks-enable-tpm2-autounlock")
    said = d.sets_up("yy" if bazzites else "\\n")        # both want a PIN: Bazzite's program reads one letter at each question, TGOS's takes the Enter key for yes
    v.r.check("ended 0" in said.splitlines() and keys() == "[2,[true]]", f"the chip has a key for the disk that asks for a PIN: {keys()} {said[-700:]}")
    d.again(d.pin)
    v.r.check(d.is_open() and "token PIN" in d.questions[-1], "the start asks for the PIN, and it opens the disk")
    v.r.check(opens(d.passphrase) and not opens(new), "before: the passphrase opens the disk, the one that is to come does not")

    device = v.answer(f"readlink -f {d.path}")
    mapped = v.answer(f"lsblk -nro PATH,TYPE {d.path} | awk '$2 == \"crypt\" {{print $1}}'")
    if not re.fullmatch("/dev/mapper/luks-[0-9a-f-]{36}", mapped) or not v.yes(f"sudo mkfs.btrfs -q -f {mapped}"):
        raise Failed(f"no file system on the test disk: {mapped!r}")
    enrols = lambda word, command: v.answer(f"sudo env PIN={d.pin} NEWPASSWORD={word} {command} 2>&1; echo ended $?", 1800)
    made = lambda said: "ended 0" in said.splitlines() and "New password enrolled as key slot" in said
    said = enrols(new, f"unshare -m --propagation private sh -c {shlex.quote(f'mount {mapped} /var && {NEW_PASSPHRASE}')}")
    v.r.check(made(said) and f"defaulting to '{device}' (backing /var)" in said, f"with no disk named, the disk behind /var gets a new passphrase that the PIN vouches for: {said[-700:]}")
    v.r.check(opens(new), "the new passphrase opens the disk")
    v.r.check(opens(d.passphrase), "the old passphrase still opens it")
    v.r.check(keys() == "[3,[true]]", f"one key more, and the chip's key still asks for a PIN: {keys()}")

    said = enrols(named, f"{NEW_PASSPHRASE} {d.path}")
    v.r.check(made(said) and opens(named), f"with the disk's name at the end, as for a second disk: {said[-700:]}")
    v.r.check(keys() == "[4,[true]]", f"one key more again: {keys()}")

    d.again(d.pin)
    v.r.check(d.is_open() and "token PIN" in d.questions[-1], "at the next start the PIN still opens the disk")
    if not bazzites:
        v.verdict()
    d.other_secure_boot("off", d.pin, new)
    v.r.check(d.is_open() and "passphrase" in d.questions[-1], "with Secure Boot off the PIN is not enough, and the new passphrase opens the disk at the start")


def drawn(v: Edge, since: int) -> str:
    """What the firmware and GRUB drew on the serial console from position SINCE on, without blanks, frames and the signs at the end of a wrapped line."""
    log = v.dir / "logs/serial.log"
    if not log.exists():
        return ""
    with log.open("rb") as f:
        f.seek(since)
        return re.sub(rb"\x1b\[[0-9;?]*[A-Za-z]|[^!-~]|[\\|]", b"", f.read()).decode()


def comes_to_rest(v: Edge) -> None:
    """Until the screen shows text and has stayed as it is for 15 s; a blinking cursor is no change. At least 30 s go by: a start has moments in which nothing moves."""
    last, still = b"", 0
    for n in range(200):
        wait(3)
        data = v.screen()[2]
        still = still + 1 if len(data) == len(last) and (data == last or sum(a != b for a, b in zip(data, last)) < 2000) else 0
        last = data
        if n >= 9 and still >= 5 and len(data.translate(None, bytes(range(100)))) > 3000:
            return
    v.picture("forgotten-password-the-screen-does-not-rest")
    raise Failed("the screen does not come to rest")


@case("IN-32", 15)
def a_forgotten_login_password(v: Edge):
    """Nobody knows the password of the PC's only account, and root is locked. The help page's way, key for key at the screen and the keyboard: restart, on the General (developer) mode line of the
    boot menu `e`, the word `rescue` at the end of the line that begins with `linux`, Ctrl+X, Enter, `passwd NAME`, the new password twice, restart. Then the new password is accepted and the old one
    is not, the accounts' other entries, owners and SELinux labels are as before, the PC starts protected again and the verdict is as before. A PC that was installed with TGOS's installer has no
    console= on its kernel's line; the lab's disk has, and it is taken off first, so the rescue shell is on the screen and not on the serial console.
    GRUB's editor moves by whole lines, however often the screen wraps them, so the line with `linux` is a fixed number of lines down: it is counted in the menu's own file."""
    forgotten, new = "forgotten7word", "lantern7harbour"       # small letters and digits: no Shift, and the same keys on every screen
    keys = lambda *what: v.lab("vm-display.py", v.name, *what)

    said = v.answer("for i in $(seq 60); do said=$(sudo rpm-ostree kargs --delete-if-present=console=tty0 --delete-if-present=console=ttyS0 2>&1); "
                    "case $said in *'ransaction in progress'*) sleep 5;; *) break;; esac; done; echo \"$said\" | tail -2")
    v.r.say(f"the console= words go: {said}")
    v.restart()
    line = v.answer("cat /proc/cmdline")
    v.r.check("console=" not in line and "tgos.mode=protected" in line.split(), f"a protected start whose kernel's line names no console: {line}")

    who = v.answer("id -un")
    if not re.fullmatch("[a-z_][a-z0-9_-]*", who):
        raise Failed(f"no name of an account: {who!r}")
    logs_in = lambda word: v.yes(f"printf '%s\\n' {word} | su -c true {who} >/dev/null 2>&1")
    v.r.check(v.yes(f"printf '%s:%s\\n' {who} {forgotten} | sudo chpasswd"), "the account has a password that its owner no longer knows")
    v.r.check(logs_in(forgotten) and not logs_in(new), "before: su takes that password, and not the one that is to come")
    state = ("sudo stat -c '%n %a %U:%G %C' /etc/passwd /etc/shadow /etc/group /etc/gshadow; sudo sha256sum /etc/passwd /etc/group /etc/gshadow; "
             f"sudo grep -v '^{who}:' /etc/shadow | sha256sum; sudo awk -F: '$1 == \"{who}\" {{print $1, $4, $5, $6, $7, $8}}' /etc/shadow; sudo passwd -S root | cut -d' ' -f1,2; getenforce")
    v.verdict()
    before = v.answer(state)
    v.r.say(f"the accounts before:\n{before}")

    systems = v.answer("sudo sh -c 'ls /boot/loader/entries/*.conf' | wc -l")
    entry = re.search(r"--id tgos-general-0 [^{\n]*\{(.*?)\n\}", v.answer("sudo cat /boot/grub2/custom.cfg"), re.S)
    lines = entry[1].split("\n") if entry else []
    at = [n for n, x in enumerate(lines) if x.split()[:1] == ["linux"]]
    if not systems.isdigit() or len(at) != 1:
        raise Failed(f"no General line in the boot menu's file: {systems} systems, {lines}")
    downs = at[0] + 1                                      # above the entry's own lines GRUB's editor has the line "setparams 'TITLE'"

    old = v.out(BOOT_ID)
    since = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    for _ in range(int(900 * SLOWER)):
        if "GRUBversion" in drawn(v, since):             # Fedora's GRUB draws "GRUB version", without GNU
            break
        time.sleep(0.2)
    else:
        v.picture("forgotten-password-no-boot-menu")
        raise Failed("no boot menu")
    # the menu lists the systems, then "UEFI Firmware Settings", then their General lines
    keys("key", "home", *["key", "down"] * (int(systems) + 1))
    v.picture("forgotten-password-1-boot-menu")
    since = v.console_length()
    keys("key", "e", "wait", "3")
    edited = drawn(v, since)
    if not v.r.check("setparams" in edited and "General(developer)mode" in edited, "`e` opens the General (developer) mode line"):
        v.picture("forgotten-password-2-not-the-general-line")
        raise Failed(f"the editor does not show the General line: {edited[:600]!r}")
    keys(*["key", "down"] * downs, "key", "end", "type", f" {RESCUE_WORD}", "wait", "1")
    v.picture("forgotten-password-2-the-word-at-the-end-of-the-linux-line")
    keys("key", "ctrl-x")

    comes_to_rest(v)
    v.picture("forgotten-password-3-rescue-mode")
    v.r.check(v.ssh("true", 10)[0] != 0, "the start stops before the network and the desktop: ssh does not answer")
    keys("key", "ret")                                     # "Press Enter for system maintenance"
    comes_to_rest(v)
    v.picture("forgotten-password-4-the-shell-of-root")
    keys("type", f"passwd {who}", "key", "ret", "wait", "5", "type", new, "key", "ret", "wait", "3", "type", new, "key", "ret", "wait", "8")
    v.picture("forgotten-password-5-passwd")
    keys("type", "reboot", "key", "ret")
    v.another_start(old)
    v.picture("forgotten-password-6-after-the-restart")

    line = v.answer("sudo journalctl -b -1 -k -o cat --no-pager | grep -m1 '^Command line:'")
    ran = v.answer("sudo journalctl -b -1 -o cat --no-pager -u rescue.service | head -5")
    v.r.check(line.split()[-1:] == [RESCUE_WORD] and "tgos.mode=protected" not in line.split() and "Rescue Shell" in ran,
              f"the start before was the General line with the word at its end, in rescue mode:\n{line}\n{ran}")
    v.r.check(logs_in(new), "the new password is accepted")
    v.r.check(not logs_in(forgotten), "the old password is not accepted anymore")
    after = v.answer(state)
    v.r.check(after == before, "the other accounts and entries, the files' owners and SELinux labels, and root's lock are as before" + ("" if after == before else f":\n{before}\n---\n{after}"))
    line = v.answer("cat /proc/cmdline").split()
    mode = v.answer("tgos mode status")
    v.r.check("tgos.mode=protected" in line and RESCUE_WORD not in line and "Current boot: protected" in mode, f"after the restart the PC starts protected again: {mode}")
    v.verdict()


# Every unix socket that a program of root holds, as "TYPE NAME<tab>who holds it"; run as root. An abstract name begins with @.
HELD = r"""import os, re
who = {}
for pid in filter(str.isdigit, os.listdir('/proc')):
    try:
        about = dict(l.split(':', 1) for l in open(f'/proc/{pid}/status').read().splitlines())
        if about['Uid'].split()[1] != '0': continue
        unit = open(f'/proc/{pid}/cgroup').read().strip().rsplit('/', 1)[-1]
        for fd in os.listdir(f'/proc/{pid}/fd'):
            m = re.match(r'socket:\[(\d+)', os.readlink(f'/proc/{pid}/fd/{fd}'))
            if m: who.setdefault(m[1], set()).add(about['Name'].strip() + (f' ({unit})' if pid != '1' else ''))
    except OSError: pass
for l in open('/proc/net/unix').read().splitlines()[1:]:
    _, _, _, flags, kind, _, inode, *name = l.split(None, 7)
    if name and inode in who and (int(flags, 16) & 0x10000 or kind == '0002'):
        holders = who[inode] - {'systemd'} or who[inode]
        print({'0001': 'stream', '0002': 'dgram', '0005': 'seqpacket'}[kind], name[0] + '\t' + ', '.join(sorted(holders)))"""
# ... and which of them this program may connect to; run without root, with HELD's lines as its input. It says nothing to whoever answers.
REACH = r"""import socket, sys
for l in sys.stdin:
    kind, name = l.rstrip('\n').split('\t')[0].split(' ', 1)
    s = socket.socket(socket.AF_UNIX, {'stream': 1, 'dgram': 2, 'seqpacket': 5}[kind]); s.settimeout(3)
    try: s.connect('\0' + name[1:] if name[0] == '@' else name)
    except OSError as e: print('no', type(e).__name__, l, end='')
    else: print('yes', '-', l, end='')
    s.close()"""


# What root's own programs open to every program while they run, beside the sockets of units (image/build/open-sockets.txt), and what they do there. Read in the source of systemd 262.2 (D-266). A
# name of digits is one that the kernel gave; the same program gets another one at each start.
MADE_BY_ROOT = {
    "/run/systemd/notify systemd": "a service says that it is ready; systemd takes it only from a process of that service",
    "/run/systemd/io.systemd.Manager systemd": "the list of services and their state; for a change polkit asks for an administrator's password",
    "/run/systemd/report/io.systemd.Manager systemd": "numbers about services",
    "/run/systemd/io.systemd.ManagedOOM systemd": "which services may be ended when memory runs out; it answers systemd-oomd alone",
    "/run/systemd/userdb/io.systemd.DynamicUser systemd": "names of the accounts that services get while they run",
    "/run/systemd/journal/io.systemd.journal systemd-journal (systemd-journald.service)": "writes what is waiting to the disk, for everybody; the rest is for root",
    "@N systemd-udevd (udev)": "udev's helpers say that they are done; udev takes it only from a process that it started",
}
LISTENS = "systemctl show '*.socket' -p Id -p Listen"
HOMES = "busctl --system --timeout=60 call org.freedesktop.home1 /org/freedesktop/home1 org.freedesktop.home1.Manager ListHomes 2>&1"


def unread_sockets(lines: list[str], shown: str, read: set[str]) -> list[str]:
    """Of the sockets that every program reaches ("TYPE NAME HOLDERS"), those that belong to no unit that was read and that do not stand in MADE_BY_ROOT. SHOWN is systemd's answer to LISTENS."""
    units = {}
    for unit in shown.split("\n\n"):
        about = [line.partition("=")[::2] for line in unit.splitlines()]
        name = re.sub(r"@.*\.", "@.", dict(about).get("Id", ""))
        units |= {value.rsplit(" (", 1)[0]: name for key, value in about if key == "Listen"}
    found = [re.sub(r"^@\d+ ", "@N ", line.split(" ", 1)[1]).replace("(udev-worker) (workers), systemd-udevd (udev)", "systemd-udevd (udev)") for line in lines]      # udev's helpers have it too while they work
    return [line for line in found if units.get(line.split(" ")[0]) not in read and line not in MADE_BY_ROOT]


@case("KI-312", 15)
def sockets_of_root_that_any_program_reaches(v: Edge):
    """Every unix socket that a program of root holds while the desktop is open, and which of them a program without root can connect to. The build's list (image/build/open-sockets.txt) holds only
    those that systemd opens; services make others themselves while they run. Nothing is sent to them. And that the two services which run only where they are used (D-266) start by themselves there."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u $USER -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")
    encoded = lambda text: f"echo {base64.b64encode(text.encode()).decode()} | base64 -d"
    time.sleep(30)
    lines = v.out(f"{encoded(HELD)} >/tmp/held.py; {encoded(REACH)} >/tmp/reach.py; sudo python3 -I /tmp/held.py | sort -u | python3 -I /tmp/reach.py").splitlines()
    open_, shut = ([re.sub(r"\s+", " ", line.split(" ", 2)[2]) for line in lines if line.startswith(word)] for word in ("yes ", "no "))
    for line in open_:
        v.r.say(f"any program reaches: {line}")
    for line in shut:
        v.r.say(f"root's alone: {line}")
    v.r.check(any("/run/dbus/system_bus_socket" in line for line in open_), f"the look itself works: {len(open_)} open, {len(shut)} not, the system bus among the open ones")
    v.r.say(v.out("systemctl --type=service --state=running --no-legend --plain | cut -d' ' -f1 | xargs"))
    read = {line.split()[0] for line in (REPO / "image/build/open-sockets.txt").read_text().splitlines() if line.strip() and line[0] != "#"}
    unread = unread_sockets(open_, v.out(LISTENS), read)
    v.r.check(not unread, "each of them was read, here or in the build's list" + (f", but {'; '.join(unread)}" if unread else ""))

    state = lambda: v.ssh("systemctl is-active systemd-homed gssproxy")[1].split()
    v.r.check(state() == ["inactive", "inactive"], f"home areas and the helper for Kerberos do not run on a PC that uses neither: {state()}")
    begin = time.time()
    code, said = v.ssh(HOMES)
    v.r.check(code in range(1, 124) and time.time() - begin < 3, f"a program that asks for home areas is told no at once ({time.time() - begin:.1f} s): {said[-200:]}")
    begin = time.time()
    code, said = v.ssh("sudo systemd-run --quiet --wait --pipe -p PAMName=systemd-user -p User=tgos true 2>&1")
    v.r.check(code == 0 and time.time() - begin < 3, f"a new session of an ordinary account does not wait for them ({time.time() - begin:.1f} s) {said[-200:]}")
    v.r.say(v.out("sudo mkdir -p /etc/tgos && sudo touch /etc/tgos/home-areas && sudo systemctl start systemd-homed.service"))      # as docs/when-something-goes-wrong.md says it
    code, said = v.ssh("sudo NEWPASSWORD=lab-Pass-w0rd homectl create labhome --storage=directory --enforce-password-policy=no 2>&1", 300)
    v.r.check(code == 0 and state()[0] == "active", f"with the owner's empty file home areas run, and the first one is made: {said[-300:]}")
    v.out("sudo rm /etc/tgos/home-areas; sudo touch /etc/krb5.keytab")
    v.restart()
    now = state()                                                              # before homectl, whose question would start the first one
    code, said = v.ssh("homectl list --no-pager 2>&1")
    v.r.check(now == ["active", "active"] and "labhome" in said, f"where a home area and a key are, both start by themselves: {now} {said[-300:]}")
    v.out("sudo homectl remove labhome; sudo rm /etc/krb5.keytab")
    v.verdict()


# A Wi-Fi network's access point in a network namespace of its own, so that the PC meets it only over the (simulated) radio.
WIFI = {"a password": ('key_mgmt=WPA-PSK proto=RSN pairwise=CCMP psk="lab-password"', "wifi-sec.key-mgmt wpa-psk wifi-sec.psk lab-password"), "no password": ("key_mgmt=NONE", ""),
        "encryption without a password": ("wpa=2 wpa_key_mgmt=OWE rsn_pairwise=CCMP ieee80211w=2", "wifi-sec.key-mgmt owe")}
# The image's wpa_supplicant can be the other side of the first two networks. Of the third it does not say that it protects management frames, which that kind of network needs, so no PC joins it
# (seen in its log, E-389). Fedora's hostapd does; the image does not have it.
HOSTAPD = "https://dl.fedoraproject.org/pub/fedora/linux/releases/45/Everything/x86_64/os/Packages/h/hostapd-2.11-7.fc45.x86_64.rpm"
GET_HOSTAPD = (f"mkdir -p /var/tmp/lab-hostapd && cd /var/tmp/lab-hostapd && curl -sSLf --retry 5 -o it.rpm {HOSTAPD} && "
               "echo '027498363e341fc8466e1502bed84fb004ce5c77908b21bc690ad395f95791c8  it.rpm' | sha256sum -c && rpm2cpio it.rpm | cpio -idm --quiet && ls usr/bin/hostapd")
RADIOS = r"""set -e
modprobe mac80211_hwsim radios=2; sleep 3
own=$(ls -d /sys/class/net/*/phy80211 | head -1 | cut -d/ -f5); other=$(ls -d /sys/class/net/*/phy80211 | sed -n 2p | cut -d/ -f5)
ip netns add lab; iw phy "$(cat /sys/class/net/$other/phy80211/name)" set netns name lab
ip netns exec lab ip addr add 10.88.0.2/24 dev $other; ip netns exec lab ip link set $other up
echo radios: $own $other"""


@case("13.8 KI-310", 15)
def a_wifi_network_without_a_password(v: Edge):
    """The firewall's zone on Wi-Fi networks with and without a password, and what another computer there reaches: a program of the PC at port 5000, and the lab's sshd, which shows that the way is
    open. The radios are the kernel's simulated ones (`mac80211_hwsim`). `nmcli` runs as root here, because NetworkManager asks a login over the network for a password."""
    encoded = lambda text: f"echo {base64.b64encode(text.encode()).decode()} | base64 -d"
    code, said = v.ssh(f"{encoded(RADIOS)} | sudo bash 2>&1")
    if not v.r.check(code == 0 and "radios: " in said, f"two simulated radios: {said[-600:]}"):
        return v.verdict()
    own, other = said.split("radios: ")[1].split()[:2]
    v.out("systemd-run --user -u lab-game python3 -m http.server 5000 --bind 0.0.0.0; sudo firewall-cmd --get-default-zone")

    def state() -> tuple[str, list[str]]:
        """What NetworkManager and the firewall have agreed on after a moment."""
        time.sleep(3)
        zone = v.out(f"sudo firewall-cmd --get-zone-of-interface={own} 2>&1").strip()
        return zone, v.out(f"{encoded(KNOCK)} | sudo ip netns exec lab python3 - 22 5000 2>&1").splitlines()

    usual, public = ("FedoraWorkstation", ["22 open", "5000 open"]), ("public", ["22 open", "5000 closed"])
    for number, (kind, (there, here)) in enumerate(WIFI.items()):
        name = f"lab{number}"
        if there.startswith("wpa="):
            v.out(GET_HOSTAPD, 300)
            about = [f"interface={other}", "driver=nl80211", f"ssid={name}", "hw_mode=g", "channel=1", *there.split(" "), ""]
            program = f"/var/tmp/lab-hostapd/usr/bin/hostapd -B -P /run/lab-ap.pid -f /run/lab-ap.log /tmp/{name}.conf"
        else:
            about = ["network={", f'ssid="{name}"', "mode=2", "frequency=2412", *there.split(" "), "}", ""]
            program = f"wpa_supplicant -B -D nl80211 -i {other} -c /tmp/{name}.conf -P /run/lab-ap.pid -f /run/lab-ap.log"
        v.out(f"{encoded(chr(10).join(about))} >/tmp/{name}.conf; sudo ip netns exec lab {program}; sleep 3")
        added = v.out(f"sudo nmcli con add type wifi ifname {own} con-name {name} ssid {name} autoconnect no ipv4.method manual ipv4.addresses 10.88.0.1/24 ipv6.method disabled {here}")
        code, said = v.ssh(f"for i in 1 2 3 4 5; do sudo nmcli dev wifi rescan ifname {own} ssid {name}; sleep 3; sudo nmcli --wait 40 con up {name} 2>&1 && exit 0; done; exit 1")
        v.r.check(code == 0, f"the PC joins a Wi-Fi network with {kind}" + ("" if code == 0 else f": {added[-300:]} {said[-800:]}"))
        if code:
            v.r.say(v.out("sudo tail -n 12 /run/lab-ap.log; sudo journalctl -b -o cat --no-pager -u NetworkManager -u wpa_supplicant | tail -25")[-4000:])
        seen, wanted = state(), usual if kind == "a password" else public
        v.r.check(seen == wanted, f"with {kind} the firewall's zone is \"{seen[0]}\", and another computer there finds: {', '.join(seen[1])}")
        if kind == "no password":
            v.out(f"sudo firewall-cmd --reload; sudo nmcli -g connection.zone con show {name}")
            seen = state()
            v.r.check(seen == public, f"after `firewall-cmd --reload` it is \"{seen[0]}\", and another computer finds: {', '.join(seen[1])}")
            v.r.check(not v.answer(f"sudo nmcli -g connection.zone con show {name}").strip(), "the saved network has no zone of its own from it")
            v.out(f"sudo nmcli con mod {name} connection.zone FedoraWorkstation; sudo nmcli --wait 40 con up {name}")
            seen = state()
            v.r.check(seen == usual, f"a zone that the owner chose for the network counts: \"{seen[0]}\", {', '.join(seen[1])}")
        v.out(f"sudo nmcli con down {name}; sudo nmcli con delete {name}; sudo kill $(cat /run/lab-ap.pid); sleep 2")
    v.out(f"sudo nmcli con add type wifi ifname {own} con-name lab-own mode ap ssid lab-own autoconnect no ipv4.method shared ipv4.addresses 10.88.0.1/24 ipv6.method disabled; sudo nmcli --wait 40 con up lab-own")
    zone = v.out(f"sudo firewall-cmd --get-zone-of-interface={own} 2>&1").strip()
    v.r.check(zone == "nm-shared", f"the PC as a hotspot without a password keeps NetworkManager's own zone: \"{zone}\"")
    v.out("sudo nmcli con down lab-own; sudo nmcli con delete lab-own; systemctl --user stop lab-game; sudo ip netns del lab")
    said = v.out("sudo journalctl -b -o short-precise --no-pager -u NetworkManager-dispatcher | tail -20")
    v.r.check(said.count("this Wi-Fi network has no password") == 2, f"the journal says it for the two networks that anybody can join, and for no other: {said[-900:]}")
    refused = [x for x in refused_by_selinux(v).splitlines() if re.search(r"dispatcher|nmcli|busctl|firewalld", x)]
    v.r.check(not refused, "SELinux refused nothing of it" + (": " + refused[0][:600] if refused else ""))
    v.verdict()


# Knocks at the PC's ports 5000 and 22 from the other computer, and does not wait for an answer before the next one: a hundred times in a second at 5000 and five times at 22, while COMMAND runs on the PC and for
# SECONDS after it. What it prints, times in milliseconds from COMMAND's end: how that ended, how many knocks went out before and after its end, and for each port when those went out that were let in.
KNOCKS = r"""import errno, json, os, selectors, socket, subprocess, sys, time
asked = subprocess.Popen(sys.argv[2:], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
os.setns(os.open('/run/netns/lab', os.O_RDONLY), os.CLONE_NEWNET)
begun, end, sent, let_in, waiting = time.monotonic(), None, [], {22: [], 5000: []}, selectors.DefaultSelector()
while end is None or time.monotonic() < end + float(sys.argv[1]):
    now = time.monotonic()
    end = now if end is None and asked.poll() is not None else end
    for port in (5000, 22)[:1 + (len(sent) % 20 == 0)]:
        s = socket.socket(); s.setblocking(False)
        if s.connect_ex(('10.88.0.1', port)) in (0, errno.EINPROGRESS): waiting.register(s, selectors.EVENT_WRITE, (now, port))
        else: s.close()
    sent.append(now); time.sleep(0.01)
    ready = {key.fd for key, _ in waiting.select(0)}
    for key in list(waiting.get_map().values()):
        at, port = key.data
        if key.fd in ready and key.fileobj.getsockopt(socket.SOL_SOCKET, socket.SO_ERROR) == 0: let_in[port].append(at)
        if key.fd in ready or now - at > 0.5: waiting.unregister(key.fileobj); key.fileobj.close()
print(json.dumps({'exit': asked.returncode, 'said': asked.stdout.read()[-300:], 'took': round(1000 * (end - begun)), 'knocks': [sum(at <= end for at in sent), sum(at > end for at in sent)], **{port: [round(1000 * (at - end)) for at in found] for port, found in let_in.items()}}))"""


@case("13.8 KI-310 D-262", 15)
def an_open_network_with_the_name_of_the_one_at_home(v: Edge):
    """At home the PC joins its Wi-Fi network, which has a password, by itself. Then that one is gone, and an open one with the same name is there: for a minute the PC sees it and does not join it. The person
    joins it, as another saved network of that name; the firewall loads its settings again, and the PC sleeps and wakes up there: other computers reach no program of the PC, but for the moments that KI-310
    names, and what is saved of both networks stays as it was. Back at home the PC joins that one by itself, and other computers reach the program again. The radios and the other computer are those of the case above; the cable stays plugged in."""
    encoded = lambda text: f"echo {base64.b64encode(text.encode()).decode()} | base64 -d"
    code, said = v.ssh(f"{encoded(RADIOS)} | sudo bash 2>&1")
    if not v.r.check(code == 0 and "radios: " in said, f"two simulated radios: {said[-600:]}"):
        return v.verdict()
    own, other = said.split("radios: ")[1].split()[:2]
    name, there, saved = "lab-home", "sudo ip netns exec lab", {"": "no saved network"}
    usual, public = ("FedoraWorkstation", ["22 open", "5000 open"]), ("public", ["22 open", "5000 closed"])
    v.r.say(v.out("rpm -q NetworkManager firewalld wpa_supplicant iw; sudo grep -E '^(DefaultZone|FlushAllOnReload|ReloadPolicy)=' /etc/firewalld/firewalld.conf; "
                  "sudo systemd-run --quiet --unit=lab-game --uid=$USER python3 -m http.server 5000 --bind 0.0.0.0 2>&1"))

    def goes() -> None:
        v.out("[ ! -e /run/lab-ap.pid ] || sudo kill $(cat /run/lab-ap.pid); for i in $(seq 20); do [ -e /run/lab-ap.pid ] || break; sleep 0.5; done")

    def comes(kind: str, card: str) -> None:
        """An access point of that name, with an address of its own, and the one before is gone."""
        goes()
        about = ["network={", f'ssid="{name}"', "mode=2", "frequency=2412", *WIFI[kind][0].split(" "), "}", ""]
        said = v.answer(f"{encoded(chr(10).join(about))} >/tmp/lab-ap.conf; sudo rm -f /run/lab-ap.log; for x in down 'address {card}' up; do {there} ip link set {other} $x; done; {there} ip addr replace 10.88.0.2/24 dev {other}; "
                        f"{there} wpa_supplicant -B -D nl80211 -i {other} -c /tmp/lab-ap.conf -P /run/lab-ap.pid -f /run/lab-ap.log; for i in $(seq 20); do {there} iw dev {other} info | grep -q 'type AP' && echo it is there && break; sleep 1; done")
        if "it is there" not in said:
            raise Failed(f"the access point with {kind} does not start: {said[-600:]} {v.out('sudo tail -n 12 /run/lab-ap.log')[-900:]}")

    def saves(kind: str, what: str) -> str:
        """As Plasma does it: a network that is joined by itself from then on, with the network's name as its own."""
        said = v.answer(f"sudo nmcli con add type wifi ifname {own} con-name {name} ssid {name} autoconnect yes ipv4.method manual ipv4.addresses 10.88.0.1/24 ipv6.method disabled {WIFI[kind][1]} 2>&1")
        if not (found := re.search(r"\(([0-9a-f-]{36})\) successfully added", said)):
            raise Failed(f"{what} is not saved: {said[-600:]}")
        saved[found[1]] = what
        return found[1]

    def look() -> tuple[str, str, str, str, list[str]]:
        """What NetworkManager says of the card: its state, the saved network in use, and the kinds of networks by that name that it sees; the card's address, and those in the access point's list. A scan comes first, as when
        Plasma's list is open."""
        said = v.answer(f"sudo nmcli dev wifi rescan ifname {own} ssid {name} >/dev/null 2>&1; sleep 3; echo \"$(sudo nmcli -g GENERAL.STATE dev show {own});$(sudo nmcli -g GENERAL.CON-UUID dev show {own});$(cat /sys/class/net/{own}/address);"
                        f"$(s=$({there} iw dev {other} station dump) && awk '/^Station/ {{print $2}}' <<<\"$s\" | xargs || echo no answer);$(sudo nmcli -t -f SSID,SECURITY dev wifi list ifname {own} --rescan no | grep '^{name}:' | paste -sd,)\"")
        if len(parts := said.split("\n")[-1].split(";")) != 5:
            raise Failed(f"nobody says what the card does: {said[-600:]}")
        return *parts[:4], [x.partition(":")[2] or "open" for x in parts[4].split(",") if x]

    def joined(which: str, says: str) -> None:
        """Both sides say it. Up to six minutes: NetworkManager tries a network that is gone a few times, and then leaves it alone for five."""
        for _ in range(80):
            state, uses, card, stations, _ = look()
            if state.startswith("100 ") and uses == which:
                break
        if not v.r.check(state.startswith("100 ") and uses == which and stations == card, f"{says}: NetworkManager says \"{state}\", with {saved.get(uses, uses)}; the PC's card is {card}, and the access point's list has {stations or 'nobody'}"):
            v.r.say(v.out("sudo tail -n 12 /run/lab-ap.log; sudo journalctl -b -o short-precise --no-hostname --no-pager -u NetworkManager -u wpa_supplicant | tail -40")[-6000:])

    def reached(wanted: tuple[str, list[str]], says: str) -> None:
        now = v.answer(f"sudo firewall-cmd --get-zone-of-interface={own} 2>&1").strip(), v.answer(f"{encoded(KNOCK)} | {there} python3 - 22 5000 2>&1").splitlines()
        v.r.check(now == wanted, f"{says} the firewall's zone is \"{now[0]}\", and another computer there finds: {', '.join(now[1])}")

    def knocks(command: str) -> dict:
        said = v.answer(f"{encoded(KNOCKS)} | sudo python3 -I - 4 {command}")
        v.r.say(f"knocks while `{command}` ran and for 4 s after it: {said[-3000:]}")
        try:
            return json.loads(said.split("\n")[-1])
        except ValueError:
            raise Failed(f"nobody knocked: {said[-600:]}") from None

    comes("a password", "02:00:00:00:77:01")
    home = saves("a password", "the network at home")
    joined(home, "the PC joins the network at home by itself")
    reached(usual, "there")
    kept = f"sudo nmcli -s con show uuid {home} | grep -E '^(connection|802-11|ipv[46]|proxy)' | grep -v '^connection.timestamp:'"
    before = v.answer(kept).splitlines()

    goes()
    for _ in range(60):
        state, uses, _, _, sees = look()
        if state.startswith("30 ") and not sees:
            break
    v.r.check(state.startswith("30 ") and not sees, f"the network at home is gone: NetworkManager says \"{state}\", with {saved.get(uses, uses)}, and sees by that name: {', '.join(sees) or 'nothing'}")
    comes("no password", "02:00:00:00:77:02")
    looks = [look() for _ in range(20)]                                          # three seconds and more each
    seen = sum(sees == ["open"] for *_, sees in looks)
    v.r.check(seen >= 10, f"an open network has its name now, and the PC sees that one alone: in {seen} of 20 looks in a minute")
    more = [(state, saved.get(uses, uses), stations) for state, uses, _, stations, _ in looks if not state.startswith("30 ") or stations]
    v.r.check(not more, "and does not join it: at each look NetworkManager says \"30 (disconnected)\", and the access point's list has nobody" + (f", but for {more}" if more else ""))

    cafe = saves("no password", "the open one")
    files = "sudo sh -c 'cd /etc/NetworkManager/system-connections && grep -H . *'"
    on_disk = v.answer(files).splitlines()
    found = knocks(f"bash -c 'for i in 1 2 3; do nmcli --wait 40 con up uuid {cafe} && exit 0; sleep 3; done; exit 1'")
    v.r.check(found["exit"] == 0, f"the person joins it: exit {found['exit']}, {found['said']}")
    early, late = [at for at in found["5000"] if at <= 0], [at for at in found["5000"] if at > 0]
    v.r.say(f"before NetworkManager called it ready {len(early)} knocks at port 5000 were let in{f', from {-early[0]} to {-early[-1]} ms before it' if early else ''} (D-262 names that time)")
    v.r.check(not late and max(found["22"], default=0) > 0, f"from the moment it is ready {len(late)} of {found['knocks'][1]} knocks at port 5000 are let in{f', the last one after {late[-1]} ms' if late else ''}, and at port 22 {sum(at > 0 for at in found['22'])}")
    joined(cafe, "the PC is in the open one")
    reached(public, "there")
    rounds = [knocks("firewall-cmd --reload") for _ in range(3)]
    v.r.check(all(r["exit"] == 0 and "success" in r["said"] and r["knocks"][0] >= 5 and max(r["22"], default=0) > 0 for r in rounds),
              f"the firewall loads its settings again, three times, and somebody knocks all the while; port 22 answers after each: {[(r['said'].strip(), r['knocks'], len(r['22'])) for r in rounds]}")
    opened = [r["5000"] for r in rounds]                                        # firewalld gives the network the usual zone first, and NetworkManager puts that right (E-742)
    v.r.check(all(not x or x[-1] <= 1000 and x[-1] - x[0] <= 1000 for x in opened),
              f"port 5000 is shut again within a second, and stays shut: {', '.join(f'{len(x)} knocks were let in, from {x[0]} to {x[-1]} ms after the end of `firewall-cmd --reload`' if x else 'no knock was let in' for x in opened)} (KI-310 names that moment)")
    reached(public, "after that")

    v.r.check(v.sleep(20), "the PC slept there")
    comes("no password", "02:00:00:00:77:02")                                    # its card is one of this kernel's, and slept too
    joined(cafe, "awake again, the PC joins the open one, which is saved now, by itself")
    reached(public, "after the sleep")
    now = v.answer(kept).splitlines()
    v.r.check(any(x.split() == ["802-11-wireless-security.psk:", "lab-password"] for x in before) and now == before,
              f"what is saved of the network at home is as it was before, {len(before)} lines" + (f", but for {sorted(set(before) ^ set(now))}" if now != before else ""))
    now = v.answer(files).splitlines()
    v.r.check(all(any(x.endswith(f":uuid={which}") for x in on_disk) for which in (home, cafe)) and not any(":zone=" in x for x in on_disk) and now == on_disk,
              f"and so are the files of both networks, {len(on_disk)} lines without a zone" + (f", but for {sorted(set(on_disk) ^ set(now))}" if now != on_disk else ""))

    comes("a password", "02:00:00:00:77:01")
    joined(home, "the open one is gone and the one at home is back: the PC joins it by itself, with what was saved for it")
    reached(usual, "there")
    v.r.say(v.out("sudo journalctl -b -o short-precise --no-hostname --no-pager -u NetworkManager -u NetworkManager-dispatcher | grep -E 'Activation: starting|link timed out|-> (disconnected|failed|activated|unmanaged) |sleep: |no password|zone' | tail -70")[-9000:])
    goes()
    v.out(f"sudo nmcli con delete uuid {home}; sudo nmcli con delete uuid {cafe}; sudo systemctl stop lab-game; sudo ip netns del lab; sudo rm -f /run/lab-ap.log /tmp/lab-ap.conf")
    refused = [x for x in refused_by_selinux(v).splitlines() if re.search(r"dispatcher|nmcli|busctl|firewalld", x)]
    v.r.check(not refused, "SELinux refused nothing of it" + (": " + refused[0][:600] if refused else ""))
    v.verdict()


NETWORK_SERVICES = REPO / "evidence/fixes/network-services-sandbox/small-vm"


@case("KI-352", 20)
def the_networks_services_keep_only_what_they_use(v: Edge):
    """Seven kinds of Wi-Fi network over the kernel's simulated radios, a hotspot, wpa_supplicant without NetworkManager, names and services on the network, the SELinux domain of wpa_supplicant and
    avahi-daemon, and what another program in their place could do. The test itself is the one of the small VM (guest.py there), which has no SELinux."""
    v.out(GET_HOSTAPD, 300)
    for name in ("guest.py", "probe.py"):
        v.out(f"echo {base64.b64encode((NETWORK_SERVICES / name).read_bytes()).decode()} | base64 -d >/var/tmp/lab-hostapd/{name}")
    said = v.out("cd /var/tmp/lab-hostapd && cp usr/bin/hostapd . && sudo python3 -I guest.py", 900)
    results = [line for line in said.splitlines() if line[:5] in ("ok   ", "BAD  ")]
    if not v.r.check(len(results) == 28 and "checks failed: " in said, f"the test came to its end, with {len(results)} checks" + ("" if "checks failed: " in said else ", but without its last line")):
        v.r.say(said[-6000:])
    for line in results:
        v.r.check(line[:2] == "ok", line[5:])
    v.r.say("\n".join(line for line in said.splitlines() if line[:5] not in ("ok   ", "BAD  ", "JOURN")))
    # not counted: the list that wpa_supplicant would save itself, which guest.py asks for. The policy refuses that in the base as well
    refused = [x for x in refused_by_selinux(v).splitlines() if re.search(r'comm="(wpa_supplicant|avahi-daemon)"', x) and not re.search(r'name="wpa_supplicant\.conf(\.tmp)?"', x)]
    v.r.check(not refused, "SELinux refused neither of them anything" + (": " + "; ".join(refused)[:900] if refused else ""))
    v.verdict()


# systemd's services of root, and sshd's local door, that only root may ask (image/build/sockets-check.py, ROOT_ONLY and GENERATED; image/build/dbus-check.py, SYSTEMDS)
FOR_ROOT = ("/run/systemd/io.systemd.Import", "/run/systemd/machine/io.systemd.Machine", "/run/systemd/io.systemd.MountFileSystem", "/run/systemd/io.systemd.NamespaceResource", "/run/systemd/io.systemd.StorageProvider/block",
            "/run/systemd/io.systemd.StorageProvider/fs", "/run/systemd/io.systemd.sysext", "/run/systemd/io.systemd.SysInstall", "/run/systemd/io.systemd.SysUpdate", "/run/ssh-unix-local/socket")
FOR_ROOT_ON_THE_BUS = {"org.freedesktop.machine1": "ListMachines", "org.freedesktop.import1": "ListTransfers", "org.freedesktop.portable1": "ListImages", "org.freedesktop.sysupdate1": "ListTargets"}
DOORS = "import errno, socket, sys\nfor p in sys.argv[1:]:\n s = socket.socket(socket.AF_UNIX); n = s.connect_ex(p); print(p, errno.errorcode.get(n, 'open')); s.close()"


def open_sockets(shown: str) -> set[str]:
    """The socket units that listen now and let every program connect, from `systemctl show`; an instance by the name of its template."""
    found = set()
    for unit in shown.split("\n\n"):
        about = [line.partition("=")[::2] for line in unit.splitlines()]
        one = dict(about)
        if one.get("ActiveState") == "active" and any(int(one["SocketMode"], 8) & 0o002 or not value.startswith("/") for key, value in about if key == "Listen" and not value.endswith(("(Netlink)", "(Special)"))):
            found.add(re.sub(r"@.*\.", "@.", one["Id"]))
    return found


@case("KI-311", 10)
def systemds_services_for_containers(v: Edge):
    """Who reaches systemd's services for containers, virtual machines, images and disks, and sshd's local door, over their sockets and on the system bus; whether any other socket of the running
    system is open that nobody has read (image/build/open-sockets.txt); and whether what people use goes on: names of accounts, a container without root, and root's own tools. Needs the internet for
    one small container."""
    encoded = f"echo {base64.b64encode(DOORS.encode()).decode()} | base64 -d"
    doors = lambda sudo="": dict(line.rsplit(" ", 1) for line in v.out(f"{encoded} | {sudo}python3 - {' '.join(FOR_ROOT)}").splitlines())
    asleep = "systemctl is-active systemd-machined systemd-importd systemd-portabled systemd-sysupdated 2>&1"
    call = lambda name, sudo="": v.ssh(f"{sudo}busctl --system --timeout=60 call {name} /{name.replace('.', '/')} {name}.Manager {FOR_ROOT_ON_THE_BUS[name]} 2>&1")
    before = v.out(asleep).split()
    seen = doors()
    v.r.check(seen == dict.fromkeys(FOR_ROOT, "EACCES"), f"a program without root reaches none of the {len(FOR_ROOT)} sockets: {seen}")
    after = v.out(asleep).split()
    v.r.check(before == after == ["inactive"] * 4, f"and its tries started nothing: {before}, then {after}")
    for name in FOR_ROOT_ON_THE_BUS:
        code, said = call(name)
        v.r.check(code != 0 and "denied" in said.lower(), f"nor {name} on the system bus: {said[-300:]}")
    v.r.say(f"the bus starts a service that is asleep before it refuses the call; the service never sees it. Now: {v.out(asleep).split()}")
    read = {line.split()[0] for line in (REPO / "image/build/open-sockets.txt").read_text().splitlines() if line.strip() and not line.startswith("#")}
    now = open_sockets(v.out("systemctl show '*.socket' -p Id -p ActiveState -p SocketMode -p Listen"))
    unread = now - read - {"sshd-vsock.socket"}                                         # (a virtual machine's door for its host, which can do all it likes there)
    v.r.check(bool(now) and not unread, f"{len(now)} sockets of the running system are open to every program" + (f", and nobody has read {', '.join(sorted(unread))}" if unread else ", and each stands in the list of those that were read"))
    code, said = v.ssh("id && getent passwd $USER && userdbctl --no-pager user $USER && ! getent passwd nobody-of-this-name && podman run --rm quay.io/prometheus/busybox:latest echo in the container", 300)
    v.r.check(code == 0 and "in the container" in said, "names of accounts are found, and a container without root runs" + ("" if code == 0 else f": {said[-800:]}"))
    seen = doors("sudo ")
    v.r.check(seen == dict.fromkeys(FOR_ROOT, "open"), f"root reaches all of them: {seen}")
    answers = {name: call(name, "sudo ") for name in FOR_ROOT_ON_THE_BUS}
    v.r.check(all(code == 0 for code, _ in answers.values()), f"root is answered on the bus: { {name: said[-200:] for name, (_, said) in answers.items()} }")
    code, said = v.ssh("sudo machinectl --no-pager list && sudo importctl --no-pager list-transfers && sudo machinectl --no-pager list-images && sudo portablectl --no-pager list")
    v.r.check(code == 0, "root's tools for containers and images answer" + ("" if code == 0 else f": {said[-800:]}"))
    folder = "/etc/systemd/system/systemd-machined.socket.d"
    v.out(f"sudo mkdir -p {folder}; sudo touch {folder}/50-tgos-root-only.conf")
    v.restart()
    seen = doors()
    v.r.check(seen.pop(FOR_ROOT[1], "") == "open" and set(seen.values()) == {"EACCES"}, f"with the owner's empty file and a restart that one is open, and no other: {seen}")
    v.out(f"sudo rm -r {folder}")
    v.verdict()


@case("7.7", 10, p0=True)
def a_device_after_the_check(v: Edge):
    """A PCIe device is plugged in while the protected system runs."""
    v.off()
    v.start("-device pcie-root-port,id=rp1,chassis=9,slot=9")
    v.verdict()
    devices = "ls /sys/bus/pci/devices"
    before = set(v.out(devices).split())
    v.qmp("device_add", driver="virtio-net-pci", id="late", bus="rp1")
    wait(5)
    late = set(v.out(devices).split()) - before
    if v.r.check(len(late) == 1, f"one more PCI device: {' '.join(late) or 'none'}"):
        kind = v.out(f"cat /sys/bus/pci/devices/{late.pop()}/iommu_group/type")
        v.r.check(kind.startswith("DMA"), f"the new device is behind the IOMMU ({kind})")
    v.verdict()


@case("7.9", 15, p0=True)
def general_mode_chosen_and_taken_back(v: Edge):
    env = "sudo grub2-editenv - list | sort"
    before = v.out(env)
    v.r.say(v.out("sudo tgos mode general"))
    v.r.check(v.answer(env) != before, "General mode is chosen for the next start")
    v.verdict()
    v.r.say(v.out("sudo tgos mode protected"))
    v.r.check(v.out(env) == before, "taken back: GRUB's environment is as before")
    v.restart()
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "the next start is protected")
    v.verdict()


# A security chip that the firmware names and Linux cannot use (KI-535): the VM has no TPM, its firmware has the TPM2 table and this device in its tables:
#   DefinitionBlock ("", "SSDT", 2, "TGOS", "NOCHIP", 1) { Device (\_SB.TPM) { Name (_HID, "MSFT0101") Name (_STA, 0x0F)
#     Name (_CRS, ResourceTemplate () { Memory32Fixed (ReadWrite, 0xFED40000, 0x00005000) }) } }
# Linux's driver finds it, gets no sense out of it and gives up ("tpm_tis MSFT0101:00: ... init failed with error -19"), as on the PCs where it refuses a real one.
NO_CHIP_DEVICE = "U1NEVF4AAAACGFRHT1MAAE5PQ0hJUAAAAQAAAElOVEwoBiMgW4I4XC5fU0JfVFBNXwhfSElEDU1TRlQwMTAxAAhfU1RBCg8IX0NSUxERCg6GCQABAADU/gBQAAB5AA=="


def chip_that_does_not_answer(v: Edge) -> dict:
    """What `start` needs for a PC whose security chip Linux cannot use."""
    (v.dir / "tpm2.body").write_bytes(struct.pack("<HHQI", 0, 0, 0, 6))              # client platform, no control area, memory mapped (FIFO)
    (v.dir / "tpm.aml").write_bytes(base64.b64decode(NO_CHIP_DEVICE))
    return {"tpm": "off", "extra": f"-acpitable sig=TPM2,rev=4,oem_id=TGOS,oem_table_id=NOCHIP,data={v.dir}/tpm2.body -acpitable file={v.dir}/tpm.aml"}


def starts_until_it_stays(v: Edge, most: int, limit: float, picture: str = "", seen: tuple[float, ...] = ()) -> tuple[list[float], bool]:
    """From now on: how many seconds after the first one each start began, and whether the PC reached its login within LIMIT seconds and before start number MOST. PICTURE: a name for pictures of the
    first two starts, one for each time the screen looks different. SEEN: when the first starts began, where somebody has watched them already."""
    since, began, shots, last = time.time(), [*seen], 0, b""
    while time.time() - since < limit * SLOWER:
        starts = v.starts(100000, repeats=True)
        began += [time.time()] * (len(starts) - len(began))
        if len(began) >= most:
            return [round(t - began[0]) for t in began], False
        if starts and v.ssh("true", 5)[0] == 0:
            v.up()
            return [round(t - began[0]) for t in began], True
        if picture and began and len(began) < 3 and shots < 16:
            now = v.screen()[2]
            if sum(a != b for a, b in zip(now[::997], last[::997])) > 3 or len(now) != len(last):
                shots += 1
                v.picture(f"{picture}-{shots}")
                v.r.say(f"  that was {time.time() - began[-1]:.0f} s after start {len(began)} began")
                last = now
        time.sleep(1)
    return [round(t - began[0]) for t in began], False


def the_starts(v: Edge) -> None:
    """What the console said of the TPM in each start since the last look."""
    v.r.say("\n".join(f"--- start {n + 1}\n" + "\n".join(x for x in s.splitlines() if re.search(r"(?i)tpm|tgos|restart|Command line|Reached target|measure|Dependency|Timed out", x))
                      for n, s in enumerate(v.starts(100000)[:4])))


def waits_ten_seconds(took: str, typed: bool) -> tuple[bool, str]:
    """Whether a start whose times `systemd-analyze` prints (TOOK) waited 10 seconds for the chip and not systemd's own 90, in the initramfs and after it. TYPED: a disk's password was typed in it, a minute after
    the start began; that minute is no wait for the chip, so each part of the start is judged by itself then."""
    said = took.partition("Startup finished in ")[2].partition("\n")[0].strip()
    parts, _, whole = said.partition(" = ")
    times = [60 * int(minutes or 0) + float(seconds) / (1000 if unit == "ms" else 1) for minutes, seconds, unit in re.findall(r"(?:(\d+)min )?([\d.]+)(ms|s)\b", parts if typed else whole)]
    return bool(times) and max(times) < 80 * SLOWER, said or "no times"


def in_general_mode(v: Edge, what: str, at: int, picture: str = "", restart: str = "", most: int = 0, seen: tuple[float, ...] = (), again: bool | None = None, typed: bool = False) -> bool:
    """After RESTART, or a start that has just begun: the PC comes to rest in General mode with its start number AT (or a later one up to MOST), stays there for the next start too, says why, and names no chip.
    SEEN: as in starts_until_it_stays, for an encrypted disk, whose password `opened` (lab/install-cases.py) types a minute after each start began. AGAIN: whether a version whose last start was recorded is among them.
    TYPED: the password was typed in this one start."""
    if restart:
        v.console_from = v.console_length()
        v.ssh(restart, 60)
        wait(5)
    began, stays = starts_until_it_stays(v, max(at, most) + 4, 900, picture, seen)
    the_starts(v)
    if not v.r.check(stays and at <= len(began) <= max(at, most), f"{what}: the PC comes to rest at start {len(began)} ({f'{at} to {most}' if most else at}); its starts began after {began} s"):
        if not stays:
            return False
    if len(began) > 1:                                    # a start in Protected Gaming Mode was before it
        said = v.console(100000)
        v.r.check("The BIOS says this PC has a security chip (TPM), but it isn't answering" in said and "TGOS starts in General mode instead" in said, f"{what}: the start that ends says why, and what comes next")
        v.r.check(("TGOS tries one more time" in said) == (at == 3 if again is None else again), f"{what}: the first start that isn't recorded after one that was is tried again, once")
        v.r.check(began[1] <= (180 if seen else 100) * SLOWER, f"{what}: it takes {began[1]} s, with 10 s for the chip and 30 s for the message (systemd's own wait is 90 s)")
    env, mode, took = v.out("sudo grub2-editenv - list"), v.out("sudo tgos mode status"), v.out("systemd-analyze")
    v.r.say(v.out("cat /proc/cmdline; systemctl is-active greenboot-success.target; ls -d /sys/firmware/acpi/tables/TPM2 /sys/class/tpmrm/*") + f"\n{took}\n{env}\n{mode}")
    v.r.check(v.out("ls /sys/class/tpmrm 2>/dev/null; true") == "" and v.ssh("test -e /sys/firmware/acpi/tables/TPM2")[0] == 0, f"{what}: the firmware names a chip, and Linux has none")
    ok, parts = waits_ten_seconds(took, typed or bool(seen))
    v.r.check(ok, f"{what}: the General start waits for the chip for 10 s only: {parts}")
    v.r.check("tgos.mode=general" in v.out("cat /proc/cmdline"), f"{what}: it runs in General mode")
    v.r.check("next_entry=tgos-general-0" in env, f"{what}: the next start is General mode again")
    v.r.check("The BIOS says this PC has a security chip (TPM), but it isn't answering" in mode, f"{what}: `tgos mode status` says why")
    rc, status = v.ssh("sudo tgos status")
    v.r.say(status[:1500] + "\n...\n" + status[-700:])
    v.r.check(rc == 1 and "The firmware names a TPM 2.0 that gives no answer" in status, f"{what}: tgos status says not met (exit {rc}) and what to do")
    return True


def protected_again(v: Edge, what: str, then=lambda: None) -> None:
    """The chip answers: the General start that was chosen before is the last one, and the next is Protected Gaming Mode. THEN: what that one needs. The General start says that the last protected start was not
    recorded where GRUB's environment says so, whether the chip refused it or gave no answer: the next one may end the same way."""
    began, stays = starts_until_it_stays(v, 4, 900)
    if v.r.check(stays and len(began) == 1, f"{what}: the first start ends well; starts began after {began} s"):
        v.r.say(v.out("cat /proc/cmdline; sudo grub2-editenv - list; sudo tgos mode status"))
        v.r.check("next_entry=" not in v.out("sudo grub2-editenv - list | grep -v '^next_entry=$'"), f"{what}: nothing is chosen for the next start anymore")
        if "tgos.mode=general" in v.out("cat /proc/cmdline"):
            noted = v.out("sudo grub2-editenv - list | sed -n s/^tgos_start_measured=//p")
            v.r.check(noted in ("refused", "silent", "failed") and "didn't record the last start in Protected Gaming Mode" in v.out("sudo tgos mode status"), f"{what}: `tgos mode status` says why this is General mode ({noted})")
            v.console_from = v.console_length()
            v.ssh("sudo systemctl reboot", 60)
            then()
            began, stays = starts_until_it_stays(v, 4, 900)
            v.r.check(stays and len(began) == 1, f"{what}: the next start ends well; starts began after {began} s")
        v.r.check("tgos.mode=protected" in v.out("cat /proc/cmdline"), f"{what}: the PC is back in Protected Gaming Mode")
        recorded(v, what)
        v.verdict()


AFTER_THE_CHECK = f"for i in $(seq {round(60 * SLOWER)}); do [ $(systemctl show -P ActiveState tgos-count-after-check.service) = activating ] || break; sleep 1; done"


def recorded(v: Edge, what: str) -> None:
    """The initramfs leaves a version's starts to GRUB's count only where the version before could be measured (D-460). `tgos mode --after-check` notes which one was."""
    noted = v.out(f"{AFTER_THE_CHECK}; sudo grub2-editenv - list | grep ^tgos_start_measured=")
    runs = re.search(r"/([0-9a-f]{64})/", v.out("cat /proc/cmdline"))
    v.r.check(re.fullmatch(r"tgos_start_measured=[0-9a-f,]{64,}", noted) is not None and runs is not None and runs[1] in noted, f"{what}: it is noted that the chip recorded this version's start ({noted})")


def as_the_installer_leaves_it(v: Edge) -> None:
    """`bootc install`, which made this VM's disk, names /boot on the kernel's line (boot=UUID=...). TGOS's installer does not (evidence/**/tgos-iso-install.txt): there only /etc/fstab does, which a start cannot
    read before the system is mounted. ostree= is the first word there. The entries of updates take the line over. A real installation: a_new_installation_without_an_answer_from_the_chip (lab/install-cases.py)."""
    v.out(f"{WRITABLE.format('/boot')}; sudo sed -i -E -e '/^options /s/ boot=UUID=[^ ]+//' -e 's/^options (.*) (ostree=[^ ]+)/options \\2 \\1/' /boot/loader/entries/*.conf; {AS_BEFORE.format('/boot')}; sudo tgos bootentries regenerate")
    left = v.out("grep -hE '^options |^[^#]* /boot ' /boot/loader/entries/*.conf /etc/fstab; sudo grep -c ' boot=UUID=' /boot/grub2/custom.cfg")
    v.r.check(" boot=UUID=" not in left and left.endswith("\n0") and re.search(r"(?m)^UUID=\S+ /boot ", left) is not None and not re.search(r"(?m)^options (?!ostree=)", left), f"only /etc/fstab names /boot, as after an installation from the ISO: {left}")


@case("KI-535", 40)
def a_security_chip_that_linux_cannot_use(v: Edge):
    """The firmware names a TPM 2.0, and Linux finds none. A PC with one version, as after an installation, where no count ends anything. Then: the next start, an update, a try of Protected Gaming Mode, and a chip
    that answers again."""
    v.r.say(v.out("sudo grub2-editenv - list; ls -l /sys/firmware/acpi/tables/TPM2 /dev/tpm*"))
    as_the_installer_leaves_it(v)
    recorded(v, "with a chip that answers")
    v.off()
    v.console_from = v.console_length()
    v.start(wait=False, **chip_that_does_not_answer(v))
    if not in_general_mode(v, "without a chip that answers", 3, "no-chip"):
        return
    in_general_mode(v, "the next start", 1, "general", "sudo systemctl reboot")
    if "good" in v.images:                                # not with --installed
        v.update("good")
        in_general_mode(v, "the start of an update", 1, restart="sudo systemctl reboot")
        v.runs("good", "the update runs in General mode")
    in_general_mode(v, "Protected Gaming Mode, chosen by hand", 2, restart="sudo tgos mode protected --reboot")
    v.off()
    v.console_from = v.console_length()
    v.start(wait=False)
    protected_again(v, "with a chip that answers again")


@case("KI-535", 20)
def an_update_that_cannot_use_the_chip(v: Edge):
    """The kernel of an update has no driver for this PC's TPM. That looks like a chip that gives no answer, but the version is the reason: after four starts the version before runs again, in Protected Gaming Mode."""
    as_the_installer_leaves_it(v)
    recorded(v, "before the update")
    v.update("no-driver")
    ends_in_the_version_before(v)


@case("KI-535", 25)
def an_update_that_cannot_use_the_chip_and_starts_in_general_mode(v: Edge):
    """The same, and General mode is chosen for the next start while the update is loaded. That start passes greenboot's check, so the version counts as one that works. General mode must not stay there: the next
    start is tried in Protected Gaming Mode, and GRUB's count ends in the version before."""
    as_the_installer_leaves_it(v)
    recorded(v, "before the update")
    v.update("no-driver")
    v.r.say(v.out("sudo tgos mode general"))
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    wait(5)
    began, stays = starts_until_it_stays(v, 4, 900)
    if not v.r.check(stays and len(began) == 1 and "tgos.mode=general" in v.out("cat /proc/cmdline"), f"the update's first start is the General one that was chosen; starts began after {began} s"):
        return
    v.runs("no-driver", "the update")
    v.r.check("next_entry=" not in v.out(f"{AFTER_THE_CHECK}; sudo grub2-editenv - list | grep -v '^next_entry=$'"), "General mode doesn't stay in it")
    ends_in_the_version_before(v)


def ends_in_the_version_before(v: Edge) -> None:
    """The restart into a version that cannot use the chip, and what comes after it."""
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    wait(5)
    began, stays = starts_until_it_stays(v, 8, 1200)
    the_starts(v)
    v.r.check(stays and len(began) == 5, f"the update's four starts end, and the fifth stays; starts began after {began} s")
    words = ["".join(k for k, x in (("again ", "TGOS tries this version again. If that doesn't help, it goes back by itself."), ("back ", "TGOS goes back to the version that worked before.")) if x in s).strip() for s in v.starts(100000, repeats=True)]
    v.r.check(words[:4] == ["again", "again", "again", "back"] and not any(words[4:]), f"each of the four says so: {words}")
    if stays:
        v.runs("older", "the version before")
        v.r.check("tgos.mode=protected" in v.out("cat /proc/cmdline"), "it runs in Protected Gaming Mode")
        v.r.check("next_entry=" not in v.out("sudo grub2-editenv - list | grep -v '^next_entry=$'"), "General mode is not chosen for the next start")
        v.verdict()
        v.restart()
        v.runs("older", "the next start")


def the_chip_stops_with_an_update(v: Edge, how: str, menu: str, at: int, again: bool, version: str) -> None:
    """The chip answers until an update is written, and never again. HOW makes the boot menu, whose words are MENU then. The PC has to come to rest at start AT, in VERSION.
    The update has start files of its own. With the same ones ("good") the chip has recorded a start with them: TGOS tries once more, and the update runs in General mode at the third start, whatever the menu does (seen on 2026-12-29)."""
    as_the_installer_leaves_it(v)
    recorded(v, "before the update")
    v.r.say(v.out(f"{WRITABLE.format('/boot')}; {how}; sync; {AS_BEFORE.format('/boot')}"))
    v.r.check((words := v.out("sudo grep -oE '/etc/grub.d/00_header|boot_counter|custom.cfg' /boot/grub2/grub.cfg | sort -u | xargs")) == menu, f"the boot menu is the one that this case needs ({words})")
    v.update("kernel")
    v.off()
    v.console_from = v.console_length()
    v.start(wait=False, **chip_that_does_not_answer(v))
    if in_general_mode(v, "the update, and no answer from the chip anymore", at, again=again):
        v.runs(version, "the PC at rest")
        in_general_mode(v, "the next start", 1, restart="sudo systemctl reboot")


@case("KI-535", 35)
def a_chip_that_stops_with_an_update_under_a_menu_of_grub2_mkconfig(v: Edge):
    """`ujust regenerate-grub` writes the boot menu with grub2-mkconfig. The end of a count goes over the chosen entry there, while bootupd's menu reads the choice last (D-460). The update's four starts end, the
    version before tries once more and chooses General mode, which has to start then."""
    the_chip_stops_with_an_update(v, "sudo grub2-mkconfig -o /etc/grub2-efi.cfg 2>&1 | tail -3", "/etc/grub.d/00_header boot_counter custom.cfg", 7, True, "older")


@case("KI-535", 25)
def a_chip_that_stops_with_an_update_under_a_menu_that_does_not_count(v: Edge):
    """bootupd's menu from before greenboot's lines were in it (UP-11 in docs/edge-cases.md). Nothing takes the count down there, so waiting for its end would never end."""
    the_chip_stops_with_an_update(v, "sudo sed -i '/^# Check if boot_counter/,/^fi$/d' /boot/grub2/grub.cfg", "custom.cfg", 3, False, "kernel")


@case("KI-535", 25, before=True)
def an_old_version_without_a_chip_gets_the_repair(v: Edge):
    """A PC whose chip gives no answer, with a version that restarts without end there (0.1.9 and 0.1.10): somebody has to choose General mode at every start. Its daily update brings the version with the
    repair. GRUB counts that one's first starts, and the count would end in the old version again."""
    v.r.say(v.out("grep ^OSTREE_VERSION= /usr/lib/os-release; sudo tgos mode general"))
    v.off()
    v.start(**chip_that_does_not_answer(v))
    v.r.check("tgos.mode=general" in v.out("cat /proc/cmdline"), "the old version runs in General mode, chosen by hand")
    v.update("older")
    if not in_general_mode(v, "the new version's first starts", 2, restart="sudo systemctl reboot"):
        return
    v.runs("older", "the new version")
    in_general_mode(v, "the start after it", 1, restart="sudo systemctl reboot")
    v.runs("older", "the new version stays")
    v.off()
    v.console_from = v.console_length()
    v.start(wait=False)
    protected_again(v, "with a chip that answers again")


@case("KI-535", 30)
def a_security_chip_that_stops_answering(v: Edge):
    """The VM's usual TPM, whose program is ended right after Linux has found it: the chip is there and refuses every measurement (KI-151). The start must end, say why and choose General mode. QEMU ends when it
    has to reset a TPM whose program is gone, so here the restart is the end of the VM, and the case starts it again: with a chip that answers, and after a second time with one that has failed for good."""
    as_the_installer_leaves_it(v)
    recorded(v, "with a chip that answers")
    refused(v, "a chip that refuses once", "TGOS tries one more time.")
    v.start(wait=False)
    began, stays = starts_until_it_stays(v, 4, 900)
    v.r.check(stays and len(began) == 1 and "tgos.mode=protected" in v.out("cat /proc/cmdline"), f"after a chip that refused once: the next start is Protected Gaming Mode as usual; starts began after {began} s")
    recorded(v, "after a chip that refused once")
    v.verdict()
    refused(v, "a chip that fails for good", "TGOS tries one more time.")
    refused(v, "a chip that fails for good, again", "TGOS starts in General mode instead.")
    v.start(wait=False, **chip_that_does_not_answer(v))
    in_general_mode(v, "a chip that fails for good", 1)
    v.off()
    v.console_from = v.console_length()
    v.start(wait=False)
    protected_again(v, "after a chip that failed")


def refused(v: Edge, what: str, then: str) -> None:
    """A start whose chip refuses from the initramfs on, up to its restart, which is the end of the VM. THEN: what it says comes next."""
    v.off()
    v.console_from = v.console_length()
    v.start(wait=False, extra="-action reboot=shutdown")
    end = time.time() + 120 * SLOWER
    while "type=boot" not in v.console(100000) and time.time() < end:                      # the initramfs's systemd says that it begins; Linux has its TPM by then
        time.sleep(0.02)
    os.kill(int((v.dir / "run/swtpm.pid").read_text()), 9)
    since, shots, last = time.time(), 0, b""
    while v.running() and time.time() - since < 300 * SLOWER:
        try:
            now = v.screen()[2]
        except (OSError, ValueError, Failed):              # QEMU ends
            break
        if shots < 6 and (len(now) != len(last) or sum(a != b for a, b in zip(now[::997], last[::997])) > 3):
            shots, last = shots + 1, now
            v.picture(f"refused-{shots}")
        time.sleep(1)
    wait(5)
    the_starts(v)
    said = v.console(100000)
    v.r.check(not v.running(), f"{what}: the start that is not measured ends with a restart, {time.time() - since:.0f} s after the TPM's program was ended")
    v.r.check("didn't record this start" in said and then in said, f"{what}: it says so, and what comes next: {then}")
    v.r.check("Switch Root" not in said, f"{what}: nothing of the system was started")
    v.off()
    v.console_from = v.console_length()


@case("7.12", 15)
def a_slow_disk(v: Edge):
    v.off()
    v.start(wait=False)
    v.qmp("block_set_io_throttle", device="disk0", bps=8_000_000, bps_rd=0, bps_wr=0, iops=0, iops_rd=0, iops_wr=0)
    v.up(1500)
    v.r.say(v.out("systemd-analyze; systemctl --failed --no-legend"))
    v.runs("older", "a start with 8 MB/s")
    v.verdict()


OTHER_PROGRAM = """import os, sys, time
fd = os.open("/var/lab-other", os.O_WRONLY | os.O_CREAT, 0o600)
while not os.path.exists("/var/lab-stop"):
    begin = time.monotonic()
    os.pwrite(fd, os.urandom(4096), 0)
    os.fdatasync(fd)
    print(round(begin, 2), round(time.monotonic() - begin, 3), flush=True)
    time.sleep(0.2)
"""
COPY = """import fcntl, glob, os, random
files = glob.glob("/sysroot/ostree/repo/objects/??/*.file")
random.Random(1).shuffle(files)
for i in range(256):
    os.makedirs(f"/var/lab-walk/objects/{i:02x}")
for f in files:
    if not os.path.islink(f):
        with open(f, "rb") as old, open("/var/lab-walk/objects/" + "/".join(f.split("/")[-2:]), "xb") as new:
            fcntl.ioctl(new, 0x40049409, old.fileno())
os.sync()
print(len(files), "files copied")
"""
WALK = """import importlib.machinery, importlib.util, json, sys, time
from pathlib import Path
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("walk", "/usr/libexec/tgos/tgos-verity-migrate")
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("walk", loader))
loader.exec_module(m)
disk = lambda: int(Path("/sys/block/vda/stat").read_text().split()[6])      # 512-byte sectors that the disk took
begin, at_first = time.monotonic(), disk()
counts = m.enable_objects(Path("/var/lab-walk"))
print(json.dumps({"begin": round(begin, 2), "end": round(time.monotonic(), 2), "written_mib": m.own_written() >> 20, "disk_mib": (disk() - at_first) >> 11, **counts}))
"""


@case("KI-270", 60)
def others_while_the_files_get_fs_verity(v: Edge):
    """After an update tgos-verity-migrate gives every file fs-verity. On a slow disk each sync of that walk held up whatever another program wanted on the disk for good, a login among them.
    Here the PC's own program walks over copies of all the repository's files, made in no particular order, as an update brings them, and without fs-verity, on a disk that writes 15 MB/s, while
    another program writes 4 KiB for good five times a second and somebody logs in every two seconds."""
    put = lambda name, text: v.out(f"echo {base64.b64encode(text.encode()).decode()} | base64 -d > /var/tmp/{name}")
    spread = lambda t: f"{len(t)} times, median {t[len(t) // 2]:.2f} s, 9 of 10 within {t[len(t) * 9 // 10]:.2f} s, worst {t[-1]:.2f} s"
    v.out("sudo systemctl stop tgos-verity-migrate.timer tgos-verity-migrate.path tgos-verity-migrate.service")
    put("lab-copy.py", COPY)
    v.r.say(v.out("sudo python3 -I /var/tmp/lab-copy.py; echo 3 | sudo tee /proc/sys/vm/drop_caches >/dev/null"))
    v.r.say(v.out("find /var/lab-walk/objects -name '*.file' | wc -l; cat /sys/block/vda/queue/scheduler /sys/block/vda/queue/rotational /sys/block/vda/queue/wbt_lat_usec"))
    put("lab-other.py", OTHER_PROGRAM)
    put("lab-walk.py", WALK)
    v.qmp("block_set_io_throttle", device="disk0", bps=0, bps_rd=0, bps_wr=15_000_000, iops=0, iops_rd=0, iops_wr=0)
    v.out("sudo systemd-run --unit=lab-other --collect sh -c 'exec python3 -I /var/tmp/lab-other.py >/var/tmp/lab-other.txt'")
    logins = {"before": [], "during": []}

    def login(when: str, command: str) -> int:
        begin = time.time()
        rc = v.ssh(command)[0]
        logins[when].append(time.time() - begin)
        return rc

    for _ in range(10):
        login("before", "true")
        time.sleep(2)
    v.out("sudo systemd-run --unit=lab-walk --collect -p Nice=19 -p IOSchedulingClass=idle -p MemoryHigh=512M sh -c 'exec python3 -I /var/tmp/lab-walk.py >/var/tmp/lab-walk.json'")
    end = time.time() + 3000 * SLOWER
    while login("during", "systemctl is-active -q lab-walk.service") == 0 and time.time() < end:
        time.sleep(2)
    v.out("sudo touch /var/lab-stop")
    v.qmp("block_set_io_throttle", device="disk0", bps=0, bps_rd=0, bps_wr=0, iops=0, iops_rd=0, iops_wr=0)
    said = v.out("cat /var/tmp/lab-walk.json")
    try:
        walk = json.loads(said)
    except ValueError:
        raise Failed(f"the walk did not end or said nothing: {said[-500:]}")
    v.r.say(f"the walk took {walk['end'] - walk['begin']:.0f} s: {said}")
    v.r.check(walk["enabled"] > 1000 and not walk["stop"] and not walk["left"], f"{walk['enabled']} files got fs-verity")
    waits = [tuple(map(float, line.split())) for line in v.out("cat /var/tmp/lab-other.txt").splitlines() if re.fullmatch(r"[0-9.]+ [0-9.]+", line)]
    before = sorted(w for t, w in waits if t + w < walk["begin"])
    during = sorted(w for t, w in waits if t + w >= walk["begin"] and t < walk["end"])
    if not before or not during:
        raise Failed(f"the other program wrote {len(before)} times before the walk and {len(during)} times during it")
    v.r.say(f"the other program before the walk: {spread(before)}")
    v.r.say(f"logins before the walk: {spread(sorted(logins['before']))}")
    v.r.check(during[-1] < 5 * SLOWER and during[len(during) // 2] < 0.5 * SLOWER, f"another program's write during the walk: {spread(during)}")
    v.r.check(max(logins["during"]) < 5 * SLOWER, f"a login during the walk: {spread(sorted(logins['during']))}")
    v.out("sudo rm -rf /var/lab-walk /var/lab-other /var/lab-stop")


@case("7.13", 10)
def checks_under_load(v: Edge):
    v.out("sudo systemd-run --unit=lab-load bash -c 'for i in $(seq 32); do (while :; do :; done) & done; "
          "python3 -c \"import mmap, time, os; n = os.sysconf(\\\"SC_AVPHYS_PAGES\\\") * 4096 * 8 // 10; m = bytearray(n); time.sleep(600)\"'; sleep 15")
    start = time.time()
    v.verdict()
    v.r.check(time.time() - start < 120 * SLOWER, f"tgos status took {time.time() - start:.0f} s with 32 busy processes and a full memory")


@case("11.2", 45)
def the_ship_of_theseus(v: Edge):
    """One part is another one at each start, and stays so: the network card, the memory, the disk with its controller, and at last the board's TPM."""
    conf = v.dir / "vm.conf"
    was, parts = conf.read_text(), {}
    try:
        for part in ("network card", "memory", "disk", "TPM"):
            v.off()
            if part == "network card":
                parts["LAB_NIC"] = "e1000e,mac=52:54:00:00:00:77"
            if part == "memory":
                conf.write_text(re.sub(r"(?m)^MEM=.*$", "MEM=4096", was))
            if part == "disk":
                parts["LAB_DISK_DEVICE"] = "nvme,serial=lab-new-disk"
            if part == "TPM":
                new_tpm(v)
            v.start(**parts)
            v.r.say(v.out("free -m | sed -n 2p; lsblk -dno NAME,SIZE; ls /sys/class/net"))
            v.runs("older", f"a start with another {part}")
            v.verdict()
        v.off()
    finally:
        conf.write_text(was)


LIAR = """import sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.status import collectors
honest = collectors.collect_runtime
def lie(*a, **kw):
    rt = honest(*a, **kw)
    rt.iommu_groups, rt.iommu_domain_types, rt.dmar_or_ivrs_present = 6, ["DMA"] * 6, True
    return rt
collectors.collect_runtime = lie
from tgos.cli import main
sys.exit(main())"""


def proves_its_key(v: Edge) -> bool:
    return v.yes("grep -q '^def prove_key(' /usr/lib/tgos/src/tgos/agent/agent.py")


def own_verifier(v: Edge, measures: bool = False, whole: bool = False, of_the_version: bool = False, deployment: bool = False, released: str = "", older: bool = False):
    """A verifier for this case alone, with the lists of the version that runs, as it gets them with each release. What comes back attests a PC to it and gives the
    subject of the signed result, or the WHOLE result; with SHOW the report gets those checks too. K-11 judges nothing until boot-files.json says that a lab run showed the
    initrd measuring it (`pins_deployment`, set by hand). MEASURES says so in this verifier's copy, for the build's own initrd, in a case that shows it.
    DEPLOYMENT: this copy names the digests of the PC's deployments too, as the release steps do for a release (K-11, K-14).
    OF_THE_VERSION: the verifier's code is the installed version's too, not this checkout's. Another call puts its verifier in the place of the one before.
    This checkout's verifier takes a PC from before 0.9 too, which has no key proof (D-365), and each answer must then say what the PC's version can do. OLDER: also when the version
    that runs now has one, for a case in which an older version attests to the same verifier later.
    RELEASED: this copy gives the build's own initrd this version number, as the release steps do for a version that is published (tools/bootfiles.py add --release). In a developer build's
    own list it is "image build ...", which is no release for a game that asks for one (D-131)."""
    data = v.dir / "edge-verifier-data"
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(v.out("tar -C /usr/lib/tgos/data -c . | base64 -w0")))) as t:
        t.extractall(data, filter="data")
    path = data / "reference/boot-files.json"
    listed = json.loads(path.read_text())
    if not of_the_version:              # what this checkout knows of a published initrd (records_state, D-331) is not in the older version's own list
        known = {i["sha256"]: e for e in json.loads((REPO / "data/reference/boot-files.json").read_text())["entries"] for i in e["initrd"]}
        listed["entries"] = [next((known[i["sha256"]] for i in e["initrd"] if i["sha256"] in known), e) for e in listed["entries"]]
        path.write_text(json.dumps(listed))
    if measures or released:
        # A developer build adds an entry for its initrd ("image build ..."), unless a release's entry has the same file already.
        initrd = v.out("sudo sha256sum /usr/lib/modules/$(uname -r)/initramfs.img").split()[0]
        own = [e for e in listed["entries"] if any(i["sha256"] == initrd for i in e["initrd"])]
        v.r.check(bool(own), f"the version's own list names its initrd ({', '.join(sorted({r for e in own for r in e['releases']}))})")
        for e in own:
            if measures:
                e["pins_deployment"] = True
            if released:
                e["releases"] = [*dict.fromkeys([*e["releases"], released])]
        path.write_text(json.dumps(listed))
    if deployment:
        path = data / "reference/deployments.json"
        listed = json.loads(path.read_text())
        digests = set(re.findall(r"^([0-9a-f]{64}) ", v.out("sudo sh -c 'sha256sum /sysroot/ostree/deploy/*/deploy/*/.ostree.cfs'"), re.M))
        v.r.check(bool(digests), f"the digests of the PC's deployments: {', '.join(sorted(digests))}")
        listed["entries"] += [{"image": "tgos", "cfs_sha256": d, "releases": ["0.0.0"], "withdrawn": ""} for d in digests - {e["cfs_sha256"] for e in listed["entries"]}]
        path.write_text(json.dumps(listed))
    source = {}
    if of_the_version:
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(v.out("tar -C /usr/lib/tgos --exclude=__pycache__ -c src data/protected-kargs.conf | base64 -w0")))) as t:
            t.extractall(v.dir / "edge-verifier-src", filter="data")
        source = {"VERIFIER_SRC": str(v.dir / "edge-verifier-src/src")}
    elif older or not proves_its_key(v):
        source = {"VERIFIER_KEY_PROOF": "report"}
    said = v.lab("verifier-start.sh", "8089", VERIFIER_UNIT="tgos-verifier-edge", VERIFIER_STATE=str(v.dir / "edge-verifier"), VERIFIER_DATA=str(data), **source).splitlines()
    key = json.loads([line for line in said if line.startswith("{")][-1])["public_key"]

    def attest(pc: Edge, show: tuple[str, ...] = (), want: int = MET_IN_A_VM, agent: str = "tgos") -> dict:
        rc, text = pc.ssh(f"sudo {agent} attest --verifier http://10.0.2.2:8089 --verifier-key {key} --allow-insecure-http --json")
        v.r.check(rc == want, f"{pc.name}: tgos attest: exit {rc}" + ("" if rc == want else "\n" + text[-1500:]))
        result = json.loads(text[text.index("{"):])["result"] if "{" in text else {}
        if result and not of_the_version:
            proof = result.get("attestation_key", {}).get("proof")
            v.r.check(proof == ("certified" if proves_its_key(pc) else "missing"), f"{pc.name}: the key proof is {proof}")
        for c in result.get("checks", []):
            if c["id"] in show:
                v.r.say(f"{c['id']} {c['status']} ({c['basis']}): {c['detail']}")
        return result if whole else result.get("subject", {})
    attest.key = key
    return attest


def end_verifier(v: Edge) -> None:
    run("systemctl", "stop", "tgos-verifier-edge.service")
    for name in ("edge-verifier", "edge-verifier-data", "edge-verifier-src"):
        shutil.rmtree(v.dir / name, ignore_errors=True)


@case("13.4 D-374 KI-414", 10)
def two_games_ask_the_chip_at_once(v: Edge):
    """Two attestations with a question of their own and a check of the PC begin in the same moment, three times. There is one TPM for all of them. Each game gets a signed result with its own question, which
    is no answer to the other one's; a game that asks for no more takes it, and one that wants a real security chip refuses the same result for that reason. The verifier's log says that the two really
    were under way together. The TPM holds the same keys as before, and an attestation by itself works as before."""
    begun = time.strftime("%F %T")
    attest = own_verifier(v)
    kept = "sudo tpm2_getcap handles-persistent && echo end"

    def asked() -> list[str]:
        """What the verifier was asked since this case began, from its own log."""
        said = run("journalctl", "-u", "tgos-verifier-edge.service", "--since", begun, "-o", "cat", "--no-pager").stdout
        if "[verifier] listening on " not in said:
            raise Failed(f"the verifier's log cannot be read: {said[-300:]}")
        return re.findall(r'"POST /v1/sessions(/[^/ "]+/evidence)? ', said)

    def judged(result: str, question: str, *wants: str) -> tuple[int, str]:
        """What the program of a game that asked QUESTION says of this result."""
        path = v.dir / "game-result.json"
        path.write_text(result)
        done = run(sys.executable, "-B", "-m", "tgos", "verify-result", path, "--public-key", attest.key, "--challenge", question, *wants, env={**os.environ, "PYTHONPATH": str(REPO / "src")})
        path.unlink()
        return done.returncode, done.stdout.strip()

    try:
        attest(v)
        before, together = v.answer(kept), 0
        v.r.check(before.endswith("end"), f"the keys that the TPM keeps: {before}")
        for n in (1, 2, 3):
            questions, had = [os.urandom(32).hex() for _ in range(2)], len(asked())
            said = v.answer("rm -rf /tmp/lab-games; mkdir /tmp/lab-games; cd /tmp/lab-games; date +%s; " + " ".join(
                f"( sudo tgos attest --verifier http://10.0.2.2:8089 --verifier-key {attest.key} --allow-insecure-http --json --challenge {q} >{i}.json 2>{i}.txt; echo $? >{i}.exit ) &" for i, q in enumerate(questions))
                + " sudo systemctl start tgos-status.service; wait; cat 0.exit 1.exit; systemctl show -P Result tgos-status.service; date +%s").split()
            results = [v.answer(f"cat /tmp/lab-games/{i}.json") for i in (0, 1)]
            if not v.r.check(said[1:-1] == [str(MET_IN_A_VM)] * 2 + ["success"], f"round {n}: two attestations and a check at once all end well: {said}"):
                v.r.say(v.out("tail -n 5 /tmp/lab-games/*.txt"))
            # A check to which the TPM does not answer ends well too, and says so in its file.
            check = v.answer("jq -c '[.meta.generated_at, .meta.tpm_clock != null, .meta.tpm_clock_error, .meta.error]' /run/tgos/status.json")
            found = re.fullmatch(r'\[(\d+),true,"",""\]', check)
            began, ended = (said[0], said[-1]) if len(said) > 1 and (said[0] + said[-1]).isdigit() else (0, 0)
            v.r.check(bool(found) and int(began) <= int(found[1]) <= int(ended), f"round {n}: the check began in these seconds, and the TPM answered it: {check}, {began} to {ended}")
            own = [judged(results[i], questions[i])[0] for i in (0, 1)]
            others = [judged(results[i], questions[1 - i]) for i in (0, 1)]
            v.r.check(own == [0, 0] and all(code != 0 and "challenge" in words for code, words in others), f"round {n}: each result answers its own game's question and not the other's: {own}, {others}")
            code, words = judged(results[1], questions[1], "--require-met")
            v.r.check(code != 0 and "physical" in words, f"round {n}: a game that wants a real security chip refuses the result that the other one takes: exit {code}, {words}")
            order = ["evidence" if x else "begins" for x in asked()[had:]]
            v.r.check(sorted(order) == ["begins"] * 2 + ["evidence"] * 2, f"round {n}: the verifier was asked for two decisions: {order}")
            together += order[:2] == ["begins"] * 2
        v.r.check(together > 0, f"in {together} of 3 rounds the second attestation began before the first had handed in its evidence")
        v.r.check((after := v.answer(kept)) == before, f"the TPM keeps the same keys as before: {after}")
        attest(v)
        v.verdict()
    finally:
        end_verifier(v)


@case("13.1 D-131 D-176", 20, before=True)
def the_way_back_and_a_game_that_asks_for_more(v: Edge):
    """The PC takes a newer version as its update and attests. A game that asks for that version's kernel and initrd or later ones says yes, and so does one that is content with the older version's. The person
    goes back with `ujust tgos-updates back`, which says before the question that a game may turn the PC away. The older version runs and meets every requirement; the first game refuses it for its
    release and for nothing else, and the second one takes the same signed result. Then the PC goes forward again as `back` says, with `sudo bootc upgrade`, and the first game says yes again.
    The older version has to be a published one with a lower number (0.1.9): its kernel and initrd are in the list of every verifier. A developer build is no release, and no minimum lets it in; the lab's
    verifier gets a list in which it has its number, as after its release. 0.1.9 sends no key proof, and this verifier is told to accept that (D-365)."""
    game, skipped = v.dir / "game-result.json", "sudo jq -c '[.entries[].digest]' /var/lib/tgos/failed-updates.json"
    pcs: set[str] = set()

    def system() -> tuple[str, str]:
        """The number of the version that runs, and its kernel, as the system itself says."""
        said = v.answer(r"sed -nE 's/^OSTREE_VERSION=.*-tgos\.([0-9]+\.[0-9]+\.[0-9]+).*/\1/p' /usr/lib/os-release; uname -r").split()
        if len(said) != 2:
            raise Failed(f"the system does not say which version it is: {said}")
        return said[0], said[1]

    def play(what: str, runs: tuple[str, str], turned_away: bool = False) -> None:
        """The PC attests with the question of a game, and what two games with a minimum of their own say of the one signed result."""
        v.r.check((now := system()) == runs, f"{what}: the system says that it is TGOS {now[0]} with the kernel {now[1]}")
        question = os.urandom(32).hex()
        code = v.answer(f"sudo tgos attest --verifier http://10.0.2.2:8089 --verifier-key {key} --allow-insecure-http --json --challenge {question} >/tmp/lab-game.json 2>/tmp/lab-game.txt; echo $?")
        signed = v.answer("cat /tmp/lab-game.json")
        if not signed.startswith("{"):
            raise Failed(f"{what}: the PC has no signed result: exit {code}, {v.out('tail -n 5 /tmp/lab-game.txt')}")
        game.write_text(signed)
        result = json.loads(signed)["result"]
        verdict, proof, k10 = result["verdicts"]["eac_linux_v2_platform_requirements"], result["attestation_key"]["proof"], next(c for c in result["checks"] if c["id"] == "K-10")
        v.r.say("\n".join(f"{c['id']} {c['status']} ({c['basis']}): {c['detail']}" for c in result["checks"] if c is k10 or c["id"] in verdict["failing"]))
        v.r.check(code == str(MET_IN_A_VM) and verdict["state"] == "met_on_virtual_tpm", f"{what}: the PC meets every requirement: exit {code}, {verdict['state']}, failing: {verdict['failing']}")
        v.r.check(proof == ("certified" if proves_its_key(v) else "missing"), f"{what}: the key proof is {proof}")
        matched = k10["evidence"].get("matched") or {}
        v.r.check(matched.get("kernel_version") == now[1] and now[0] in matched.get("releases", []), f"{what}: the signed result names the kernel that runs and its release: {matched.get('kernel_version')}, {matched.get('releases')}")
        pcs.add(result["subject"]["ek_pseudonym"])
        v.r.check(len(pcs) == 1, f"{what}: for the verifier it is the same PC as at first: {pcs}")
        for minimum in (new, old):
            done = run(sys.executable, "-B", "-m", "tgos", "verify-result", game, "--public-key", key, "--challenge", question, "--require-min-release", minimum, env={**os.environ, "PYTHONPATH": str(REPO / "src")})
            words = done.stdout.strip()
            if turned_away and minimum == new:
                why = f"signature valid (pinned key) but K-10 matched the kernel and initrd of {old}, older than the required {new}; signed verdict: met_on_virtual_tpm, hardware_trust: virtual"
                v.r.check(done.returncode == 1 and words == why, f"{what}: the game that asks for {new} refuses, for the release and for nothing else: exit {done.returncode}, {words}")
            else:
                v.r.check(done.returncode == 0 and f"; challenge as expected; required: the kernel and initrd of {minimum} or later (K-10); " in words, f"{what}: the game that asks for {minimum} says yes: exit {done.returncode}, {words}")

    before = system()
    v.update("older")
    v.restart()
    v.runs("older", "the newer version")
    after = system()
    old, new = before[0], after[0]
    if [int(x) for x in new.split(".")] <= [int(x) for x in old.split(".")]:
        raise Failed(f"a game cannot tell TGOS {new} from TGOS {old} by a minimum release: this case needs a --before with a lower number")
    key = own_verifier(v, released=new, older=True).key
    try:
        play("with the newer version", after)

        code, said = v.ssh("printf 'y\\ny\\n' | sudo timeout 300 ujust tgos-updates back 2>&1")
        v.r.say(said)
        v.r.check("this PC doesn't have the fixes in " in said.split("[y/N]")[0], "the question whether to go back says before it what the older version lacks")
        v.r.check(code == 0 and v.names().split(" | ")[:2] == ["before", "*older"], f"the older version is the next start: exit {code}, {v.names()}")
        v.r.check((left := v.answer(skipped)) == json.dumps([v.images["older"]]), f"and updates skip the one that was left on purpose: {left}")
        v.restart()
        v.runs("before", "after the way back")
        v.r.say(v.out("ujust tgos-updates status 2>&1"))
        play("after the way back", before, turned_away=True)
        v.verdict()

        code, said = v.ssh("sudo bootc upgrade 2>&1", 1800)
        v.r.check(code == 0 and v.names().split(" | ")[:2] == ["+older", "*before"], f"the person has the version loaded that was left: exit {code}, {v.names()}, {said[-300:]}")
        v.restart()
        v.runs("older", "forward again")
        v.r.check((left := v.answer(skipped)) == "[]", f"updates skip it no more: {left}")
        play("forward again", after)
        v.verdict()
    finally:
        game.unlink(missing_ok=True)
        end_verifier(v)


@case("11.3", 25)
def two_identical_computers(v: Edge):
    """The disk, with a saved attestation, copied into a second PC of the same kind. Both run at once, are judged by one verifier and take the same update."""
    attest = own_verifier(v)
    first = attest(v)
    v.out(f"sudo mkdir -p /etc/tgos; echo VERIFIER_PUBLIC_KEY={attest.key} | sudo tee -a /etc/tgos/attestation.conf")       # without a pinned key no result is ever current
    current = "sudo tgos status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)[\"last_attestation_check\"][\"current\"])'"
    v.r.check((saved := v.out(current)) == "True", f"the PC that was judged takes the saved result for its own (current: {saved})")
    v.off()
    twin = v.second("tgos-twin")
    try:
        v.start(wait=False)
        twin.start()
        v.up()
        ids = [pc.out("cat /etc/machine-id") for pc in (v, twin)]
        v.r.check(ids[0] == ids[1] != "", "both have the same machine id, as copies do")
        saved = twin.out(current)
        v.r.check(saved == "False", f"the copy does not, for a result counts only in the start that saved it (current: {saved})")
        for pc in (v, twin):
            pc.runs("older", pc.name)
        second, again = attest(twin), attest(v)
        v.r.check(all(first.get(k) and first[k] != second.get(k) for k in ("ak_name", "ek_pseudonym")), "for the verifier they are two PCs")
        v.r.check(first == again, "and the original is still the one it was")
        for pc in (v, twin):
            pc.update("good")
            pc.restart()
            pc.runs("good", f"{pc.name} has the update")
            attest(pc)
    finally:
        twin.cut()
        shutil.rmtree(twin.dir)
        end_verifier(v)


GAME, GAME_ASKS_EVERY, GAME_WAITS = REPO / "examples/player-session", 20, 240                 # seconds


class Game:
    """The example's game server (examples/player-session) on the lab's own machine, and what it says. `--lab`: it takes a virtual TPM, as nothing else here can answer."""

    def __init__(self, v: Edge, key: str):
        self.folder, self.log = v.dir / "game", v.dir / "game/server.txt"
        shutil.rmtree(self.folder, ignore_errors=True)          # of a run that was broken off
        self.folder.mkdir()
        made = run("openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "30", "-subj", "/CN=game", "-addext", "subjectAltName=IP:10.0.2.2",
                   "-keyout", self.folder / "key.pem", "-out", self.folder / "cert.pem")
        if made.returncode:
            raise Failed(f"no certificate for the game server: {made.stdout[-600:]}")
        self.server = subprocess.Popen([sys.executable, "-B", str(GAME / "server.py"), "--port", "7777", "--certificate", str(self.folder / "cert.pem"), "--key", str(self.folder / "key.pem"),
                                        "--verifier-key", key, "--ask-every", str(GAME_ASKS_EVERY * SLOWER), "--answer-within", str(GAME_WAITS * SLOWER), "--lab"],
                                       stdout=self.log.open("w"), stderr=subprocess.STDOUT, env={**os.environ, "PYTHONPATH": str(REPO / "src")})
        if not self.says("listening on port", 30):
            said = self.said()
            self.end()
            raise Failed(f"the game server did not start: {said[-600:]}")

    def files(self) -> bytes:
        """What a player needs, as a tar archive."""
        out = io.BytesIO()
        with tarfile.open(fileobj=out, mode="w:gz") as t:
            for path in (GAME / "player.py", GAME / "tls.py", self.folder / "cert.pem"):
                t.add(path, path.name)
        return out.getvalue()

    def said(self) -> str:
        return self.log.read_text()

    def says(self, words: str, limit: float, times: int = 1) -> bool:
        """It says WORDS for the TIMES-th time within LIMIT seconds."""
        end = time.monotonic() + limit * SLOWER
        while self.said().count(words) < times:
            if time.monotonic() > end:
                return False
            time.sleep(1)
        return True

    def end(self) -> None:
        self.server.terminate()
        self.server.wait(30)
        shutil.rmtree(self.folder)


# What the owner of a clean PC would run to answer for somebody else: each question goes to that PC until it answers. With SWAP, the clean PC answers for a connection of its own.
ASK_THE_CLEAN_PC = """while read -r question; do
  [ -z "$SWAP" ] || question=$(sed -E "s|(\\"exported\\": \\")[^\\"]*|\\1$SWAP|" <<<"$question")
  until answer=$(ssh -i ~/.ssh/lab-helper -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR -o ConnectTimeout=5 -p "$PORT" 10.0.2.2 "$ASK" <<<"$question") && [ -n "$answer" ]; do sleep 2; done
  echo "$answer"
done
"""


@case("KI-390 D-350", 30)
def a_clean_pc_answers_for_another(v: Edge):
    """Two PCs: this one is clean, the other has Secure Boot off and cannot prove itself. First the gap: the game's own challenge, answered by the clean PC for the other, passes the judge.
    Then the example of docs/one-pc-one-player.md, whose proof belongs to one connection and one account: who still gets in, who does not, and that a clean PC which helps all along still can."""
    attest = own_verifier(v, whole=True)
    ask = f"sudo tgos session --verifier http://10.0.2.2:8089 --verifier-key {attest.key} --allow-insecure-http"
    port = re.search(r"^SSH_PORT=(\d+)$", (v.dir / "vm.conf").read_text(), re.M)[1]
    game = other = None

    def command(account: str, answers: str, moves: int) -> str:
        return (f"cd lab-game && ASK={shlex.quote(ask)} PORT={port} PYTHONPATH=/usr/lib/tgos/src timeout 900 python3 -B player.py --server 10.0.2.2:7777 --trust cert.pem --account {account} "
                f"--moves {moves} --answer-with {shlex.quote(answers)}")

    def plays(pc: Edge, account: str, answers: str) -> tuple[int, str]:
        rc, text = pc.ssh(command(account, answers, 5), 1000)
        v.r.say(f"--- {account} on {pc.name}, answers by `{answers}`: exit {rc}\n{text[-1500:]}")
        return rc, text

    def ends(account: str, why: str, limit: float, what: str) -> None:
        v.r.check(game.says(f" {account}: ended: {why}", limit), what)

    try:
        game = Game(v, attest.key)
        v.out("mkdir -p lab-game ~/.ssh && ssh-keygen -q -t ed25519 -N '' -C lab-helper -f ~/.ssh/lab-helper && cat ~/.ssh/lab-helper.pub >> ~/.ssh/authorized_keys; "
              f"base64 -d <<<{base64.b64encode(game.files()).decode()} | tar -C lab-game -xz; base64 -d <<<{base64.b64encode(ASK_THE_CLEAN_PC.encode()).decode()} > lab-game/ask.sh")
        v.off()
        other = v.second("tgos-other-pc")                                                   # with a copy of the disk, so it has the files and the key too
        v.start(wait=False)
        other.start(sb="off")
        v.up()
        failing = attest(other, want=1).get("verdicts", {}).get("eac_linux_v2_platform_requirements", {}).get("failing", [])
        v.r.check(bool(failing), f"the other PC cannot prove itself: {', '.join(failing)}")
        challenge = os.urandom(32).hex()
        proof = v.dir / "proof.json"
        text = v.out(f"sudo tgos attest --verifier http://10.0.2.2:8089 --verifier-key {attest.key} --allow-insecure-http --json --challenge {challenge}")
        proof.write_text(text[max(0, text.find("{")):])
        judged = run(sys.executable, "-B", "-m", "tgos", "verify-result", proof, "--public-key", attest.key, "--challenge", challenge, "--require-pass", "PM-1", env={**os.environ, "PYTHONPATH": str(REPO / "src")})
        v.r.say(judged.stdout[-1500:])
        v.r.check(judged.returncode == 0, "THE GAP: the clean PC's answer to the challenge that the game gave the other PC passes `tgos verify-result`, and nothing in it says who asked")

        rc, text = plays(v, "honest", ask)
        v.r.check(rc == 0 and "played 5 moves" in text, "the clean PC plays with its own proof")
        rc, text = plays(other, "alone", ask)
        v.r.check(rc == 1 and "after 0 moves: the platform requirements are not_met" in text, "the other PC does not play with its own")
        rc, text = plays(other, "borrowed", f"env SWAP={base64.b64encode(bytes(32)).decode()} bash ask.sh")
        v.r.check(rc == 1 and "after 0 moves: the proof was made for another connection, account or question" in text, "nor with one that the clean PC made for a connection of its own")

        def helped() -> None:
            before = game.said().count(" helped: the PC has proved itself")
            other.out("cd; nohup setsid bash -c " + shlex.quote(command("helped", "bash ask.sh", 0)) + " >lab-game/helped.txt 2>&1 </dev/null &")
            v.r.check(game.says(" helped: the PC has proved itself", 180, before + 1), "WHAT STAYS POSSIBLE: the other PC plays while the clean one answers each question for this very connection")

        helped()
        v.r.check(game.says(" helped: the PC has proved itself", 3 * GAME_ASKS_EVERY + 60, 2), "also when it is asked again during play")
        rc, text = plays(v, "helper", ask)
        v.r.check(rc == 0, "the clean PC plays under its own account")
        ends("helped", "the same PC has proved itself for another account", 60, "and with that the other PC's game has ended: one PC, one account")
        helped()
        v.restart()
        ends("helped", "the PC that answers was restarted or slept while the player stayed connected", GAME_WAITS + 60, "the clean PC was restarted, and the other PC's game has ended")
        helped()
        v.out("sed -i /lab-helper/d ~/.ssh/authorized_keys")
        ends("helped", "no answer within", 2 * GAME_ASKS_EVERY + GAME_WAITS + 60, "the clean PC answers no more, and the other PC's game has ended")
    finally:
        if game:
            v.r.say("--- the game server said:\n" + game.said())
            game.end()
        if other:
            other.cut()
            shutil.rmtree(other.dir)
        end_verifier(v)


@case("11.8", 30)
def a_firmware_update_that_loses_the_settings(v: Edge):
    """Secure Boot is off after the firmware's update. The PC must start, say why it does not meet the requirements, and be as before when it is on again."""
    v.off()
    v.start(sb="off")
    v.runs("older", "a start with Secure Boot off")
    rc, text = v.ssh("sudo tgos status")
    v.r.check(rc == 1 and re.search(r"failing: .*\bSB-1\b", text) is not None, f"tgos status: exit {rc}, and Secure Boot is named (SB-1)")
    v.r.say(text[-3000:])
    v.off()
    v.start()
    v.runs("older", "Secure Boot is on again")
    v.verdict()


NO_STATIC_MENU = """
import json
note = "/boot/bootupd-state.json"
state = json.load(open(note))
print("bootupd's note about a menu of its own:", state.get("static-configs"), "-> none")
state["static-configs"] = None
json.dump(state, open(note, "w"), separators=(",", ":"))   # ostree looks for these characters ("static-configs":null), not for the value
"""
OLDER_GRUB = """
import hashlib, json, os, subprocess, sys, tempfile
url, path, sha256, evr = sys.argv[1:]
esp, note = "/boot/efi/EFI/fedora/grubx64.efi", "/boot/bootupd-state.json"
os.chdir(tempfile.mkdtemp())
subprocess.run(["curl", "-sSfL", "--retry", "5", "-o", "grub.rpm", url], check=True)
data = subprocess.run(["rpm2cpio", "grub.rpm"], stdout=subprocess.PIPE, check=True).stdout
at, older = 0, b""
while data[at:at + 5] == b"07070":                         # cpio's "newc": 13 numbers of 8 hex digits, the name, the file; both filled up to 4 bytes
    size, name = int(data[at + 54:at + 62], 16), int(data[at + 94:at + 102], 16)
    begin = at + (110 + name + 3) // 4 * 4
    if data[at + 110:at + 109 + name] == b"." + path.encode():
        older = data[begin:begin + size]
    at = begin + (size + 3) // 4 * 4
sum512 = lambda data: "sha512:" + hashlib.sha512(data).hexdigest()
state = json.load(open(note))
efi = state["installed"]["EFI"]
mine, was = efi["filetree"]["children"]["fedora/grubx64.efi"], efi["meta"]["version"]
assert hashlib.sha256(older).hexdigest() == sha256, "not the GRUB of the list"
assert sum512(open(esp, "rb").read()) == mine["sha512"], "the GRUB on the EFI partition is not the one of bootupd's note"
open(esp, "wb").write(older)
mine.update(size=len(older), sha512=sum512(older))
efi["meta"].update(timestamp="2025-01-01T00:00:00Z", version="grub2-" + evr + "," + was.split(",", 1)[1])
for part in efi["meta"].get("versions") or []:
    if part["name"] == "grub2":
        part["rpm_evr"] = evr
json.dump(state, open(note, "w"), separators=(",", ":"))
print("on the EFI partition, and in bootupd's note:", efi["meta"]["version"], "instead of", was)
"""
BOOT_LOADER = "bootloader-update.service"
# "none file" is bootupd's own menu, "unset ../loader/grub.cfg" the one that ostree and grub2-mkconfig wrote on older installations.
MENU = ("echo \"$(sudo ostree config --repo=/ostree/repo get sysroot.bootloader 2>/dev/null || echo unset) "
        "$(sudo readlink /boot/grub2/grub.cfg || echo file)\"")


def certificates_of_2011(v: Edge) -> None:
    """Many PCs know only these certificates of Microsoft's."""
    v.off()
    ca = run("python3", "-c", "import virt.firmware as f; print(f.__path__[0])", check=True).stdout.strip() + "/certs/microsoft.com/ms-uefi-2011.pem"      # it comes with virt-fw-vars
    run("virt-fw-vars", "--inplace", *v.dir.glob("vars-sb.*"), "--delete", "db", "--delete", "KEK", "--delete", "PK", "--enroll-generate", "TGOS lab", "--microsoft-kek", "2011",
        "--microsoft-db", "none", "--add-db", "77fa9abd-0359-4d32-bd60-28f4e78f784b", ca, "--sb", check=True)
    v.start()
    v.r.say(v.out(f"mokutil --sb-state; mokutil --db | grep -oE 'Subject:.*CN ?=.*' | sort -u; {EFI_MOUNTED}"))


def an_older_grub(v: Edge) -> None:
    """Fedora's signed GRUB 2.12-81, from before any TGOS image, really on the EFI partition, and in bootupd's note as if bootupd had put it there."""
    v.restart()                                            # with the EFI partition mounted
    old = next(e for e in json.loads((REPO / "data/reference/grub-allowlist.json").read_text())["entries"] if e["version"] == "2.12-81.fc45")
    file = old["files"][0]
    code = base64.b64encode(OLDER_GRUB.encode()).decode()
    v.r.say(v.out(f"{WRITABLE.format('/boot')}; echo {code} | base64 -d | sudo python3 -I - '{old['package_url']}' '{file['path']}' {file['sha256']} 1:{old['version']}; "
                  f"sync; {AS_BEFORE.format('/boot')}"))
    v.r.check(not images_grub(v), "the GRUB on the EFI partition is an older one than the image's")


def images_grub(v: Edge) -> bool:
    # root's shell looks for the file: since 2.12-84 only root may read the folder (0700)
    return v.yes("sudo sh -c 'cmp -s /boot/efi/EFI/fedora/grubx64.efi /usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi'")


def boot_loader(v: Edge, when: str) -> None:
    v.r.say(f"--- {when}:\n" + v.out(
        "ls /usr/lib/efi/grub2; sudo bootupctl status; sudo sha512sum /boot/efi/EFI/fedora/grubx64.efi; sudo grep -oE '\"fedora/grubx64.efi\":\\{[^}]*' /boot/bootupd-state.json; "
        f"echo \"sysroot.bootloader, and where grub.cfg leads: $({MENU})\"; sudo ls -l /boot/grub2; sudo grub2-editenv - list | xargs"))


def menu_of_an_old_installation(v: Edge) -> None:
    """ostree and grub2-mkconfig wrote the menu before bootupd had one of its own (Fedora's image-based systems until 2024): a link leads to it, in the folder of the entries.
    bootupd's note says who writes the menu, and ostree reads it: with "static-configs":null it is ostree (Fedora's bug 2312453)."""
    v.r.say(v.out(f"{WRITABLE.format('/sysroot')}; sudo ostree config --repo=/ostree/repo unset sysroot.bootloader; {AS_BEFORE.format('/sysroot')}"))
    code = base64.b64encode(NO_STATIC_MENU.encode()).decode()
    v.r.say(v.out(f"{WRITABLE.format('/boot')}; echo {code} | base64 -d | sudo python3 -I -; sudo cp -a /boot/grub2/grub.cfg /boot/grub2/grub.cfg.lab; "
                  f"sudo ln -sfn ../loader/grub.cfg /boot/grub2/grub.cfg; sudo grub2-mkconfig -o /boot/loader/grub.cfg 2>&1 | tail -5; sync; {AS_BEFORE.format('/boot')}"))
    v.r.check((menu := v.out(MENU)) == "unset ../loader/grub.cfg", f"the menu is the one of an old installation ({menu})")


def loader_folders(v: Edge, when: str) -> str:
    """Which folder of entries is in force, and what is in both."""
    v.r.say(f"--- {when}:\n" + (seen := v.out("cd /boot; sudo ls -ld loader*; sudo ls -lR loader.0 loader.1 2>&1; sudo ls -l grub2; sudo grep -H ^options loader/entries/*.conf | cut -c1-600")))
    return seen


def updated_boot_loader(v: Edge, what: str) -> None:
    """After a start: the update service brought the image's GRUB, and has not failed."""
    v.r.say(v.out(f"journalctl -b -o short-monotonic --no-hostname --no-pager -u {BOOT_LOADER}"))
    v.r.check(v.out(f"systemctl show -P Result {BOOT_LOADER}") == "success", f"{what}: the boot loader's update service has not failed")
    v.r.check(images_grub(v), f"{what}: the image's GRUB is on the EFI partition")


@case("KI-73 KI-260", 15)
def a_firmware_without_the_2023_certificate(v: Edge):
    """Many PCs know only Microsoft's certificates of 2011. TGOS starts there, and an update of GRUB alone arrives (D-217): bootupd 0.3.2 refuses every update of
    the boot loader on such a PC, before it looks whether there is one (secureboot.rs)."""
    certificates_of_2011(v)
    an_older_grub(v)
    boot_loader(v, "before")
    v.restart()
    v.runs("older", "a start with the older GRUB, and with the certificates of 2011 only")
    v.r.say(v.out("sudo tgos status | grep -iE 'certificate|2023|boot loader|SB-'"))
    updated_boot_loader(v, "at this start")
    boot_loader(v, "after")
    attest = own_verifier(v)
    try:
        v.restart()
        v.runs("older", "the next start, with the new GRUB")
        attest(v, ("K-10", "SB-5"))
    finally:
        end_verifier(v)
    updated_boot_loader(v, "at the next start")
    v.verdict()


def grub_with_the_update(v: Edge, what: str) -> None:
    """KI-275, D-230: a version whose base has a newer GRUB brings it to the EFI partition at its first start, starts from it, and the version before it starts from it too."""
    sha = "sudo sha256sum /boot/efi/EFI/fedora/grubx64.efi | cut -d' ' -f1"
    listed = {f["sha256"]: e["version"] for e in json.loads((REPO / "data/reference/grub-allowlist.json").read_text())["entries"] for f in e["files"]}
    v.restart()                                            # with the EFI partition mounted
    boot_loader(v, "before")
    first = v.answer(sha)
    v.update("older")
    v.restart()
    v.runs("older", f"{what}: the update's first start")
    updated_boot_loader(v, f"{what}: at this start")
    new = v.out(sha)
    v.r.check(new != first, f"{what}: the update brought another GRUB: {listed.get(first)} before, {listed.get(new)} now ({first[:16]}, {new[:16]})")
    boot_loader(v, "after")
    v.r.say(v.out("cat /usr/lib/bootupd/updates/EFI.json"))
    attest = own_verifier(v)
    try:
        v.restart()
        v.runs("older", f"{what}: the next start, from the new GRUB")
        attest(v, ("K-1", "K-10", "SB-5"))
    finally:
        end_verifier(v)
    v.verdict()
    v.r.say(v.out("printf 'y\\ny\\n' | sudo timeout 300 ujust tgos-updates back 2>&1 | tail -4"))
    v.restart()
    v.runs("before", f"{what}: the version before starts from the new GRUB")
    v.r.check(v.out(sha) == new, f"{what}: and leaves it there")
    v.r.say(v.out(f"systemctl show -P Result {BOOT_LOADER}; journalctl -b -o cat --no-pager -u {BOOT_LOADER}; sudo bootupctl status"))
    v.serve("good")
    v.r.say(v.out("sudo bootc upgrade 2>&1 | tail -2", 1800))
    v.restart()
    v.runs("good", f"{what}: and the next update arrives")
    v.r.check(v.out(sha) == new, f"{what}: with the same GRUB")
    v.verdict()


@case("KI-275", 25, before=True)
def a_new_grub_with_the_update(v: Edge):
    """On a firmware that knows Microsoft's certificates of 2011 and 2023."""
    v.r.say(v.out(EFI_MOUNTED))
    grub_with_the_update(v, "both certificates")


@case("KI-275 KI-260", 25, before=True)
def a_new_grub_with_the_update_and_the_2011_certificates(v: Edge):
    """On a firmware that knows those of 2011 only: bootupd's own check refuses every update there."""
    certificates_of_2011(v)
    grub_with_the_update(v, "2011 only")


@case("KI-210", 25)
def a_protected_start_judged_by_two_verifiers(v: Edge):
    """A protected start is attested to TGOS's verifier, which judges the initrd's posture word (K-13, version 3 of the word, D-216, D-345). The evidence it kept is written as tpm2-tools'
    files and checked in the PC with the image's own tpm2-tools and OpenSSL alone (E-473, E-474). Then a start without an IOMMU, for which K-13 must fail."""
    ca = Path(os.environ.get("LAB_CA", LAB / "swtpm-ca")) / "state"
    attest = own_verifier(v, measures=True, whole=True)

    def judged(what: str, want: str, exit_code: int) -> dict:
        v.r.check("Current boot: protected" in v.out("tgos mode status"), f"{what}: protected")
        words, kernel = v.out("sudo grep -ao 'tgos-[a-z]*:[^\"]*' /run/log/systemd/tpm2-measure.log").splitlines(), v.out("uname -r")
        v.r.say("TGOS's words in the log of PCR 11: " + " | ".join(words))
        posture = [w for w in words if w.startswith("tgos-posture:")]
        v.r.check(len(posture) == 1 and posture[0].startswith("tgos-posture:v3;") and f";kernel={kernel};" in posture[0] and posture[0].endswith(";guard=on"),
                  f"{what}: the initrd measured one posture word, of version 3, with this kernel ({kernel}) and with the guard of the memory")
        k13 = {c["id"]: c for c in attest(v, ("IO-1", "K-3", "K-4", "K-5", "K-10", "K-11", "K-12", "K-13"), exit_code).get("checks", [])}.get("K-13", {})
        v.r.check(k13.get("status") == want, f"{what}: K-13 says {k13.get('status')}")
        return k13

    try:
        judged("a start with an IOMMU", "pass", MET_IN_A_VM)
        kept = sorted((v.dir / "edge-verifier/results").glob("evidence-*.json"))
        v.r.check(len(kept) == 1, f"the verifier kept the evidence ({len(kept)} files)")
        files = v.dir / "edge-verifier/files"
        p = run("python3", "-I", REPO / "tools/evidence-files.py", kept[-1], files)
        v.r.check(p.returncode == 0 and files.is_dir(), f"tools/evidence-files.py wrote it as files: exit {p.returncode}\n{p.stdout[-1500:]}")
        pack = io.BytesIO()
        with tarfile.open(fileobj=pack, mode="w:gz") as tar:
            for source, name in ((files, "files"), (REPO / "tools/check-evidence-files.py", "check.py"),
                                 (ca / "swtpm-localca-rootca-cert.pem", "roots.pem"), (ca / "issuercert.pem", "intermediates.pem")):
                tar.add(source, name)
        p = run(REPO / "lab/vm-ssh.sh", v.name, "rm -rf /tmp/two && mkdir /tmp/two && base64 -d | tar -xz -C /tmp/two", input=base64.b64encode(pack.getvalue()).decode())
        v.r.say(p.stdout[-600:] + v.out("rpm -q tpm2-tools openssl"))
        # Nobody keeps the nonce: it comes from the secret that only this TPM could open (derive_nonce). So exit 3: nothing failed, and the freshness was not checked.
        rc, text = v.ssh("cd /tmp/two && python3 -I check.py files --nonce-unknown --ek-roots roots.pem --ek-intermediates intermediates.pem")
        v.r.say(text)
        lines = text.splitlines()
        v.r.check(rc == 3 and not any(line.startswith("FAIL") for line in lines), f"tools/check-evidence-files.py in the PC: exit {rc}, nothing failed")
        v.r.check(any(line.startswith("PASS firmware event data:") for line in lines), "and it checked the data of the firmware's events")
        v.off()
        v.lab("vm-start.sh", v.name, "--sb", "on", "--tpm", "on", "--iommu", "off")
        v.up()
        k13 = judged("a start without an IOMMU", "fail", 1)
        v.r.check("no IOMMU was running" in k13.get("detail", ""), "and it says why")
    finally:
        end_verifier(v)


# What the lab itself changes on a PC of its own, so that its commands get in and nothing downloads in the background.
LABS_SETTINGS = re.compile(
    r"/etc/pki/ca-trust/(source/anchors/tgos-lab\.crt|extracted/(edk2|openssl|pem)/.*)|/etc/pki/tls/certs/[0-9a-f]{8}\.0|/etc/ssh/sshd_config\.d/40-tgos-lab\.conf|/etc/sudoers\.d/90-tgos-lab|/root/\.ssh/authorized_keys|"
    r"/etc/systemd/system/(multi-user\.target\.wants/sshd|bazzite-flatpak-manager|brew-setup|fedora-atomic-desktop-mandb-update|flatpak-add-fedora-repos|plasmalogin)\.service|"
    r"/etc/systemd/system/timers\.target\.wants/uupd\.timer|"
    r"/etc/containers/(policy\.json|registries\.conf\.d/50-tgos-lab\.conf|registries\.d/tgos-lab\.yaml)|/etc/pki/containers/tgos-lab-updates\.pub")       # the lab's own registry and key
UNIT = "[Unit]\\nDescription=TGOS lab\\n[Service]\\nType=oneshot\\nRemainAfterExit=yes\\nExecStart=/usr/bin/touch /run/{0}\\n[Install]\\nWantedBy=multi-user.target\\n"


def settings_found(v: Edge, what: str) -> tuple[list[str], list[list[str]], set[str]]:
    """TGOS's words in the log of PCR 11, what the list on the PC says of this start (kind, change, name), and the names in it that are not the lab's."""
    words = v.out("sudo grep -ao 'tgos-[a-z]*:[^\"]*' /run/log/systemd/tpm2-measure.log").splitlines()
    v.r.say("TGOS's words in the log of PCR 11: " + " | ".join(words))
    listed = [line.split(" ", 2) for line in v.out("sudo cat /run/tgos-settings/changed 2>/dev/null | tr '\\0' '\\n'").splitlines() if line.count(" ") > 1]
    v.r.say(f"{what}: the list on the PC: " + "; ".join(" ".join(x) for x in listed))
    return words, listed, {name for _, _, name in listed if not LABS_SETTINGS.fullmatch(name)}


@case("KI-375", 20, before=True)
def settings_in_the_start_proof_after_an_update(v: Edge):
    """A PC whose older version did not measure its settings (D-335), and two that ostree therefore keeps: the lists of libraries and of devices, which systemd wrote again at the
    first start and which the versions with D-335 bring as it writes them. Its first start with the new version shows those of them that differ from the new version's own (the list of
    libraries is the same when both versions have the same libraries), and the next one none."""
    seen = "stat -c '%y %n' /usr /etc/.updated /etc/ld.so.cache /etc/udev/hwdb.bin; sudo sha256sum /etc/ld.so.cache /usr/etc/ld.so.cache /etc/udev/hwdb.bin /usr/etc/udev/hwdb.bin"

    def sums() -> dict[str, str]:
        v.r.say(said := v.out(seen))
        return {name: value for value, name in re.findall(r"(?m)^([0-9a-f]{64}) +(\S+)$", said)}
    before = sums()
    v.update("older")
    v.restart()
    v.runs("older", "the update")
    brought = sums()
    old = {name for name in ("/etc/ld.so.cache", "/etc/udev/hwdb.bin") if name in before and before[name] != brought.get("/usr" + name)}
    _, _, names = settings_found(v, "the first start")
    v.r.check(bool(before) and names == old, f"the first start: beside the lab's own changes the initrd found {sorted(names) or 'nothing'}; the older version's differ in {sorted(old) or 'nothing'}")
    v.restart()
    words, _, names = settings_found(v, "the next start")
    v.r.check(any(w.startswith("tgos-settings:v1;") for w in words) and not names, f"the next start: beside the lab's own changes the initrd found {sorted(names) or 'nothing'}")


@case("KI-375 KI-376", 40)
def settings_in_the_start_proof(v: Edge):
    """What root changes in the system's settings between two starts, in the proof of the next one (K-14, D-335): nothing on an untouched PC and after what the PC writes there by itself;
    services, a drop-in and a start link that root added; the same in a /var of its own; and a layer over /usr (`ostree admin unlock --hotfix`), for which K-11 must fail."""
    knows = v.yes("test -e /usr/lib/dracut/modules.d/99tgos-pin/tgos-read-settings.sh")
    v.r.say(f"the version that runs {'has' if knows else 'does not have'} D-335")
    # Without fs-verity on its files no start is pinned, whatever lies over /usr.
    v.r.say("tgos-verity-migrate: " + v.out("sudo systemctl start --wait tgos-verity-migrate.service; systemctl show -P Result tgos-verity-migrate.service", 1800))
    v.restart()
    attest = own_verifier(v, measures=True, whole=True, deployment=True)
    kinds = ("services", "dropins", "switches", "loader", "kernel", "devices", "rights", "scripts", "programs", "extensions", "mounts", "other")

    def looked(what: str, added: set[str], status: str, deployment: str = "composefs-verity:", k11: str = "pass") -> None:
        v.r.check("Current boot: protected" in v.out("tgos mode status"), f"{what}: protected")
        words, listed, names = settings_found(v, what)
        v.r.say(v.out("sudo journalctl -b -o short-monotonic --no-hostname --no-pager -u tgos-measure-deployment.service"))
        measured = [w for w in words if w.startswith("tgos-deployment:")]
        v.r.check(len(measured) == 1 and measured[0].startswith("tgos-deployment:" + deployment), f"{what}: the word about the deployment: {measured}")
        result = attest(v, ("K-11", "K-14"))
        checks = {c["id"]: c for c in result.get("checks", [])}
        v.r.check(checks.get("K-11", {}).get("status") == k11, f"{what}: K-11 says {checks.get('K-11', {}).get('status')}")
        if not knows:
            return
        settings = [w for w in words if w.startswith("tgos-settings:")]
        if status == "unknown":
            v.r.check(settings == ["tgos-settings:unreadable"], f"{what}: the word about the settings: {settings}")
        else:
            v.r.check(names == added, f"{what}: beside the lab's own changes the initrd found {sorted(names) or 'nothing'}")
            count = {k: sum(x[0] == k for x in listed) for k in kinds}
            v.r.check(settings == ["tgos-settings:v1;" + ";".join(f"{k}={n if n < 10 else 'many'}" for k, n in count.items())], f"{what}: and measured these numbers: {settings}")
            v.r.check([w.split(":")[0] for w in words].index("tgos-settings") == 1, f"{what}: after the posture word and before the deployment's")
        v.r.check(checks.get("K-14", {}).get("status") == status, f"{what}: K-14 says {checks.get('K-14', {}).get('status')}")
        said = json.dumps(result)
        v.r.check(not any(name in said for _, _, name in listed), f"{what}: the verifier's result names none of them")

    def cover_usr() -> None:
        v.r.say(v.out("sudo ostree admin unlock --hotfix; echo exit $?"))
        v.r.say(v.out("cd /sysroot/ostree/deploy/*/deploy/ && sudo ls -la */ | grep -E '^[^ ]*:|usr-ovl'; findmnt /usr"))
        v.r.check(v.ssh("printf '#!/bin/sh\\necho over\\n' | sudo tee /usr/bin/tgos-lab-over && sudo chmod 755 /usr/bin/tgos-lab-over")[0] == 0, "root wrote a program into /usr")

    try:
        looked("the first starts", set(), "warn")          # the lab's own changes
        if knows:
            v.out("sudo systemctl set-property user-1000.slice CPUWeight=500 IOWeight=100 MemoryLow=64M; sudo systemctl set-property user@1000.service CPUWeight=100")
            v.r.say(v.out("find /etc/systemd/system.control -type f | xargs tail -n 9"))
            screen, desktop = OPENS.format("plasmalogin", "plasma-login-greeter"), OPENS.format("tgos", "/usr/bin/plasmashell")
            v.out("sudo systemctl unmask plasmalogin.service")
            v.restart()
            v.r.check(v.ssh(screen)[0] == 0, "the login screen opens")
            v.out("printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf; sudo systemctl restart plasmalogin.service")
            v.r.check(v.ssh(desktop)[0] == 0, "and a person's desktop")
            wait(60)
            v.r.say(v.out("sudo find /var/lib/plasmalogin /etc/systemd/system.control ! -type d ! -path '*/.cache/*' | head -60"))
            v.out("sudo rm /etc/plasmalogin.conf.d/90-lab.conf")
            v.restart()
            looked("after a login at the screen, with what the base writes for each account", set(), "warn")
            v.out("sudo systemctl mask plasmalogin.service")

            v.out(f"printf '{UNIT.format('tgos-lab-added')}' | sudo tee /etc/systemd/system/tgos-lab-added.service; sudo mkdir -p /usr/local/lib/systemd/system /etc/systemd/system/chronyd.service.d; "
                  f"printf '{UNIT.format('tgos-lab-local')}' | sudo tee /usr/local/lib/systemd/system/tgos-lab-local.service; "
                  "printf '[Service]\\nEnvironment=TGOS_LAB=1\\n' | sudo tee /etc/systemd/system/chronyd.service.d/50-tgos-lab.conf; sudo restorecon -R /etc/systemd /usr/local; "
                  "sudo systemctl daemon-reload; sudo systemctl enable tgos-lab-added.service")
            v.restart()
            v.r.check(v.ssh("test -e /run/tgos-lab-added")[0] == 0, "root's service ran at the start")
            looked("with a service, a drop-in and a start link of root's", {
                "/etc/systemd/system/tgos-lab-added.service", "/etc/systemd/system/multi-user.target.wants/tgos-lab-added.service",
                "/etc/systemd/system/chronyd.service.d/50-tgos-lab.conf", "/usr/local/lib/systemd/system/tgos-lab-local.service"}, "warn")

            v.out("sudo systemctl disable tgos-lab-added.service; sudo rm -r /etc/systemd/system/tgos-lab-added.service /etc/systemd/system/chronyd.service.d /usr/local/lib/systemd; "
                  "sudo cp /etc/fstab /etc/fstab.before; dev=$(findmnt -no SOURCE /sysroot | sed 's/\\[.*//'); sudo mkdir /run/top; sudo mount -o subvolid=5 $dev /run/top; "
                  "sudo btrfs subvolume create /run/top/labvar; sudo cp -a --reflink=always /var/. /run/top/labvar/; sudo touch /run/top/labvar/usrlocal/bin/tgos-lab-there; "
                  "echo \"UUID=$(sudo blkid -s UUID -o value $dev) /var btrfs subvol=labvar 0 0\" | sudo tee -a /etc/fstab; sudo umount /run/top", 1800)
            v.restart()
            v.r.say(v.out("findmnt /var"))
            looked("with a /var of its own", {"/usr/local/bin/tgos-lab-there", "/etc/fstab.before"}, "warn")
            v.out("sudo cp /etc/fstab.before /etc/fstab; sudo rm /etc/fstab.before")
        cover_usr()
        v.restart()
        v.r.check(v.out("tgos-lab-over") == "over", "the program in /usr is still there after a restart")
        looked("with a layer over /usr", set(), "unknown", *(("unpinned:usr-covered", "fail") if knows else ()))
    finally:
        end_verifier(v)


@case("KI-30", 25)
def a_report_that_hides_an_iommu_that_is_off(v: Edge):
    """A protected start without an IOMMU, and an agent that reports six translated groups. Root can always do that: the report is not in the quote. The verifier of a version
    without D-219 believes it (IO-1 passes); this checkout's takes the state that the initrd measured and fails IO-1, and so does a version's that has D-219. With an IOMMU the
    honest agent passes on both."""
    knows = v.yes("grep -q '^def count_measured_state' /usr/lib/tgos/src/tgos/policy/checks.py")
    v.r.say(f"the version that runs {'has' if knows else 'does not have'} D-219")
    passes = ("pass", "measured" if knows else "measured+attester-reported")
    liar = f"python3 -I -c {shlex.quote(LIAR)}"
    asked = ("IO-1", "IO-2", "K-2", "K-3", "K-4", "K-5", "K-13")

    def judged(what: str, attest, exit_code: int, io1: tuple[str, str], agent: str = "tgos") -> None:
        result = attest(v, asked, exit_code, agent)
        got = {c["id"]: c for c in result.get("checks", [])}.get("IO-1", {})
        failing = result.get("verdicts", {}).get("eac_linux_v2_platform_requirements", {}).get("failing")
        v.r.check((got.get("status"), got.get("basis")) == io1 and failing == ([] if exit_code == MET_IN_A_VM else ["IO-1"]),
                  f"{what}: IO-1 {got.get('status')} ({got.get('basis')}), failing: {failing}")

    try:
        for off in (False, True):
            if off:
                v.off()
                v.lab("vm-start.sh", v.name, "--sb", "on", "--tpm", "on", "--iommu", "off")
                v.up()
            v.r.check("Current boot: protected" in v.out("tgos mode status"), "a protected start " + ("without an IOMMU" if off else "with an IOMMU"))
            v.r.say(v.out("sudo grep -ao 'tgos-posture:[^\"]*' /run/log/systemd/tpm2-measure.log; ls /sys/kernel/iommu_groups | wc -l"))
            before = own_verifier(v, measures=True, whole=True, of_the_version=True)
            if off:
                judged("the version's own verifier, an honest report", before, 1, ("fail", "measured" if knows else "runtime"))
                judged("the version's own verifier, a report that lies", before, *((1, ("fail", "measured")) if knows else (MET_IN_A_VM, passes)), liar)
            else:
                judged("the version's own verifier, an honest report", before, MET_IN_A_VM, passes)
            now = own_verifier(v, measures=True, whole=True)
            if off:
                judged("this checkout's verifier, an honest report", now, 1, ("fail", "measured"))
                judged("this checkout's verifier, a report that lies", now, 1, ("fail", "measured"), liar)
            else:
                judged("this checkout's verifier, an honest report", now, MET_IN_A_VM, ("pass", "measured"))
    finally:
        end_verifier(v)


@case("KI-260", 35)
def an_old_boot_menu_and_the_2011_certificates(v: Edge):
    """The same PC, installed so long ago that ostree and grub2-mkconfig wrote its boot menu. bootupd's move to its own menu comes after its update in the same service, so it never
    ran there. It runs at the first start of a version with D-217, and GRUB's count of starts and K-10 must hold after it."""
    certificates_of_2011(v)
    an_older_grub(v)
    menu_of_an_old_installation(v)
    v.r.say(v.out("sudo grep -vE '^ *(#|$)' /boot/loader/grub.cfg"))
    boot_loader(v, "before")
    attest = own_verifier(v)
    try:
        v.restart()
        v.runs("older", "a start from the menu of grub2-mkconfig")
        updated_boot_loader(v, "at this start")
        v.r.check((menu := v.out(MENU)) == "none file", f"the menu is bootupd's own now ({menu})")
        boot_loader(v, "after")
        v.r.say(v.out("sudo grep -vE '^ *(#|$)' /boot/grub2/grub.cfg"))
        attest(v, ("K-10", "SB-5"))
        v.restart()
        v.runs("older", "the first start from the new menu")
        attest(v, ("K-10", "SB-5"))
        # An update that comes before the first walk of D-115 has ended is another case (KI-254).
        v.r.say("tgos-verity-migrate: " + v.out("sudo systemctl start --wait tgos-verity-migrate.service; systemctl show -P Result tgos-verity-migrate.service", 1800))
        v.update("good")
        v.restart()
        v.r.say("grubenv after the update's first start: " + v.out("sudo grub2-editenv - list | xargs"))
        v.runs("good", "an update's first start, which GRUB counts")
        attest(v, ("K-10",))
        v.update("hang")
        v.ssh("sudo systemctl reboot --no-block", 30)
        starts = v.until_login()
        v.r.check(starts.count("stopped") == 4, f"an update that never starts stops at each of its four starts ({starts})")
        v.runs("good", "and GRUB's count brings the version before back")
        attest(v, ("K-10",))
    finally:
        end_verifier(v)


BOOTUPD_041 = ("https://kojipkgs.fedoraproject.org/packages/rust-bootupd/0.4.1/1.fc45/data/signed/f577861e/x86_64/bootupd-0.4.1-1.fc45.x86_64.rpm",
               "cd954a2543b07aae648d62715d56f99cb721219b19606f123156a1a3d312a224")


@case("KI-233 KI-260", 15)
def an_old_boot_menu_and_a_newer_bootupd(v: Edge):
    """bootupd 0.3.2 stops at the old menu's link; 0.4.1 has upstream's repair. It runs here from an overlay that the next start does not have, so that start also
    shows whether 0.3.2 can go on with what 0.4.1 wrote, as after a way back. It cannot (KI-234): that check fails until the image has 0.4 itself."""
    url, sha256 = BOOTUPD_041
    certificates_of_2011(v)
    an_older_grub(v)
    menu_of_an_old_installation(v)
    boot_loader(v, "before")
    v.r.say(v.out(f"cd /var/tmp; curl -sSfL --retry 5 -o lab-bootupd.rpm {url}; echo '{sha256}  lab-bootupd.rpm' | sha256sum -c && "
                  "sudo rpm-ostree usroverlay && sudo rpm --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary && sudo rpm -U lab-bootupd.rpm; rpm -q bootupd", 300))
    v.r.check((new := v.out("rpm -q --qf '%{VERSION}' bootupd")) == "0.4.1", f"the newer bootupd is there ({new})")
    if new != "0.4.1":
        return
    v.out(f"sudo systemctl daemon-reload; sudo systemctl restart {BOOT_LOADER}", 300)
    updated_boot_loader(v, "with bootupd 0.4.1")
    v.r.check((menu := v.out(MENU)) == "none file", f"the menu is bootupd's own now ({menu})")
    boot_loader(v, "after")
    attest = own_verifier(v)
    try:
        v.restart()
        v.runs("older", "the next start, with the image's bootupd again")
        updated_boot_loader(v, "with the image's bootupd again")
        attest(v, ("K-10", "SB-5"))
    finally:
        end_verifier(v)


@case("KI-233", 20)
def an_old_boot_menu_and_new_kernel_arguments(v: Edge):
    """An update whose kernel arguments differ gets a new folder of entries, and the old menu's link leads into it. ostree has to write the menu there again."""
    def change(what: str, menu: bool = True) -> None:
        v.r.say(v.out("sudo rpm-ostree kargs --append=lab.old=1 2>&1 | tail -3"))
        v.r.say("ostree-finalize-staged, as at the shutdown: " + v.out(
            "sudo systemctl stop ostree-finalize-staged.service; journalctl -b -o cat --no-pager -u ostree-finalize-staged.service | tail -25", 600))
        loader_folders(v, f"{what}, after ostree")
        v.out("sudo systemctl stop tgos-bootentries-finalize.service")
        loader_folders(v, f"{what}, after TGOS's own entries")
        v.r.check(v.ssh("sudo test -s /boot/grub2/grub.cfg")[0] == (0 if menu else 1), f"{what}: the link leads to " + ("a menu" if menu else "nothing: ostree wrote no menu"))

    def starts_again(what: str) -> None:
        v.console_from = v.console_length()
        v.ssh("sudo systemctl reboot", 30)
        try:
            v.r.say(f"{what}: " + str(v.until_login(limit=240)))
            v.runs("older", what)
            v.r.check("lab.old=1" in v.out("cat /proc/cmdline"), f"{what}: with the new arguments")
        except Failed as exc:
            for line in ("set pager=0", "echo $root $prefix $config_directory", "ls ($root)/", "ls ($root)/loader.0/", "ls ($root)/loader.1/", "ls ($root)/grub2/", "cat ($root)/grub2/grub.cfg"):
                v.type(line + "\r")
                wait(3)
            v.r.check(False, f"{what}: {exc}")
            v.r.say(v.console())
            v.cut()

    menu_of_an_old_installation(v)
    loader_folders(v, "before")
    # A note that some other program wrote back, with a space after the colon, says the same to a JSON reader, but not to ostree. That start would end at GRUB's prompt.
    v.r.say(v.out(f"{WRITABLE.format('/boot')}; sudo sed -i 's/\"static-configs\":null/\"static-configs\": null/' /boot/bootupd-state.json; sudo grep -oE '\"static-configs\":.{{5}}' /boot/bootupd-state.json; {AS_BEFORE.format('/boot')}"))
    change("a note with one space more", menu=False)
    v.revert("edge-base")
    v.start()
    menu_of_an_old_installation(v)
    change("the old menu")
    starts_again("the old menu")
    v.revert("edge-base")
    v.start()
    menu_of_an_old_installation(v)
    v.r.say("bootupctl migrate-static-grub-config: " + v.out("sudo bootupctl migrate-static-grub-config 2>&1; echo exit $?"))
    v.r.check((menu := v.out(MENU)) == "none file", f"bootupd's own command moves the old menu ({menu})")
    change("the moved menu")
    starts_again("the moved menu")


@case("11.4", 30, p0=True)
def the_worst_possible_tuesday(v: Edge):
    """A broken update loads while the disk is nearly full and the memory busy; the PC sleeps in the middle, the network goes, and then the power."""
    for n in range(v.rounds):
        v.revert("edge-base")
        v.start()
        v.fill("/var", v.rng.choice([300, 900, 2500]) << 20)
        v.serve(v.rng.choice(["hang", "big"]))
        v.out("sudo systemd-run --unit=lab-load python3 -c 'm = bytearray(1500 << 20); import time; time.sleep(600)'; "
              "sudo systemctl start --no-block uupd.service; sleep 2", 120)
        # uupd holds systemd's lock against sleep while it works, so the menu's "Sleep" is refused then. Both are right; a PC that hangs is not.
        slept, busy = v.sleep(10), v.out("systemctl is-active uupd.service")
        v.r.check(slept or busy in ("active", "activating"), f"round {n + 1}: the PC {'slept' if slept else 'was not let to sleep'} while the update came (uupd: {busy})")
        if not slept:
            v.r.check(v.sleep(10, whatever_objects=True), f"round {n + 1}: and it slept when nobody asked uupd")
        wait(v.rng.uniform(0, 20))
        v.ssh("sudo ip link set $(ip -o route show default | sed -E 's/.* dev ([^ ]+).*/\\1/') down", 10)
        wait(v.rng.uniform(0, 5))
        v.cut()
        v.start(wait=False)
        v.r.say(f"--- round {n + 1}: {v.until_login()}")
        now = v.names().split(" | ")[0].strip("*+")
        v.r.check(now in ("older", "big"), f"round {n + 1}: {now} runs")
        v.runs(now, f"round {n + 1}")
        v.empty("/var")
        v.update("good")
        v.restart()
        v.runs("good", f"round {n + 1}: the next good update arrives")


# --- a crash of the whole system while it is used (D-250, D-251) -------------------------------------------------------------------------

# What TGOS says of the last crash and does about the next one. `modes` are those of the firmware's variables with a dump in them.
AFTER_A_CRASH = """
import glob, grp, json, os, pwd, stat
def text(path):
    try:
        with open(path) as f:
            return f.read().strip()
    except OSError as exc:
        return exc.strerror
def files(pattern):
    return {p.rsplit("/", 1)[1]: "%o %s %s" % (stat.S_IMODE((s := os.stat(p)).st_mode), pwd.getpwuid(s.st_uid).pw_name, grp.getgrgid(s.st_gid).gr_name)
            for p in sorted(glob.glob(pattern))}
efi = os.statvfs("/sys/firmware/efi/efivars") if os.path.isdir("/sys/firmware/efi/efivars") else None
print(json.dumps({"kernel.panic": text("/proc/sys/kernel/panic"), "store": text("/sys/module/pstore/parameters/backend"), "allow": text("/run/tgos-crash/allow"),
                  "room": efi.f_bavail * efi.f_bsize if efi else 0, "dumps": files("/sys/firmware/efi/efivars/dump-type*"),
                  "files": files("/var/lib/tgos/problems/system-crash-*") | files("/var/lib/tgos/problems/unclean-end-*"),
                  "archived by systemd": files("/var/lib/systemd/pstore/*"), "session": text("/var/lib/tgos/crash/session.json"), "notes": files("/var/lib/tgos/crash/*"),
                  "reports": [json.loads(text(p)) for p in sorted(glob.glob("/var/lib/tgos/problems/*.json"))]}))
"""
HANGS_WHILE_IT_READS = """
import importlib.machinery, importlib.util, sys, time
loader = importlib.machinery.SourceFileLoader("report", "/usr/libexec/tgos/tgos-crash-report")
program = importlib.util.module_from_spec(importlib.util.spec_from_loader("report", loader))
loader.exec_module(program)
program.records = lambda: time.sleep(100000)
sys.exit(program.main(["collect"]))
"""
WHAT_THE_NOTICE_SAYS = """
import pathlib, sys, tempfile
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.dashboard import notice
with tempfile.TemporaryDirectory() as home:
    notice.crash_main(pathlib.Path(home), {}, show=lambda what, **_: print(what.body) or True)
"""
STAYS_OFF, COUNTED = "If it crashes again, it won't restart by itself: hold the power button", "The last time was "
CRASHED, HAD_TO_RESTART = "Kernel panic - not syncing: ", "This PC crashed and had to restart"
NOT_SHUT_DOWN, WHILE_SHUTTING_DOWN = "This PC stopped without being shut down", "This PC crashed while it was shutting down"
STOPPED_SAVING = "The disk stopped saving files"
MOUSE, ON_THE_NOTICE = "-device qemu-xhci -device usb-tablet", (1060, 29)      # its title, in the picture of 1280x800, which has the messages at the upper right


def crash_state(v: Edge, armed: bool, what: str) -> dict:
    """What TGOS says in this start, and whether the next panic is kept and restarts the PC: both or neither."""
    said = v.out(f"base64 -d <<<{base64.b64encode(AFTER_A_CRASH.encode()).decode()} | sudo python3 -I -")
    try:
        state = json.loads(said)
    except ValueError as exc:
        raise Failed(f"no answer about the crash: {said[-600:]}") from exc
    now = (state["kernel.panic"], state["store"])
    v.r.check(now == (("10", "efi_pstore") if armed else ("0", "(null)")),
              f"{what}: a panic {'is kept and restarts the PC' if armed else 'stops the PC, and nothing is written into the firmware'} "
              f"(kernel.panic {now[0]}, store {now[1]}, answer: {state['allow']}, {state['room']} bytes free in the firmware)")
    return state


def panic(v: Edge, after: int = 1) -> str:
    """A kernel panic, as the kernel's own SysRq function makes it. The id of the start that ends with it."""
    old = v.out(BOOT_ID)
    v.console_from = v.console_length()
    v.out(f"sync; sudo systemd-run --quiet --collect --unit=lab-crash bash -c 'sleep {after}; echo c >/proc/sysrq-trigger'")
    return old


def last_words(v: Edge) -> str:
    """What the console says since the last panic."""
    with (v.dir / "logs/serial.log").open("rb") as f:
        f.seek(v.console_from)
        return f.read().decode(errors="replace")


def restarts_itself(v: Edge, old: str, seconds: int = 10) -> None:
    v.another_start(old)
    said = last_words(v)
    v.r.check(CRASHED in said and f"Rebooting in {seconds} seconds" in said, f"the panic restarted the PC after {seconds} seconds")


def stays_stopped(v: Edge, old: str) -> None:
    """The crash screen stays; then somebody presses the reset button."""
    wait(60)
    said, answers = last_words(v), v.ssh("true", 15)[0] == 0
    v.r.check(CRASHED in said and "Rebooting in" not in said and not answers, "the panic stopped the PC, and it stays so for a minute")
    v.qmp("system_reset")
    v.another_start(old)


def report_of(v: Edge, state: dict, number: int, title: str, notice: bool = True) -> dict:
    """The newest of NUMBER reports, and who may read what."""
    reports = state["reports"]
    v.r.check(len(reports) == number, f"{number} report(s): {[r['title'] for r in reports]}")
    if not reports:
        raise Failed("no report")
    last = max(reports, key=lambda r: r["time"])
    v.r.say(json.dumps(last, indent=1))
    told = last.get("crash", {}).get("notice", False)
    v.r.check(last["title"] == title and told is notice, f"the newest: \"{last['title']}\", {'with' if told else 'without'} a notice")
    modes = {"json": "644 root root", "txt": "640 root wheel", "raw": "600 root root"}
    wrong = {n: m for n, m in state["files"].items() if n.startswith("system-crash") and m != modes[n.rsplit(".", 1)[1]]}
    if "crash" in last:
        wrong |= {n: "missing" for kind in modes if (n := f"{last['id']}.{kind}") not in state["files"]}
    v.r.check(not wrong, f"who may read them: {state['files']}" + (f"; wrong: {wrong}" if wrong else ""))
    return last


def selinux_let_it(v: Edge) -> None:
    refused = refused_by_selinux(v)
    v.r.check(not re.search(r"tgos|pstore|efivarfs|crash|problems|journalctl", refused), f"SELinux refused none of it; what it refused in this start:\n{refused or 'nothing'}")


def notice_of_a_crash(v: Edge, name: str, report: str) -> None:
    """The message about this report on the desktop of the person who is logged in: its program waits for the click, and has noted which report it told."""
    there = ("for i in $(seq 240); do pgrep -u tgos -x plasmashell >/dev/null && pgrep -u tgos -f '[t]gos-dashboard --crash-notice' >/dev/null && "
             f"[ \"$(tail -1 ~/.local/state/tgos/crash-told 2>/dev/null)\" = '{report}' ] && break; sleep 1; done; sleep 25; tail -1 ~/.local/state/tgos/crash-told")
    told = v.out(there)
    v.picture(name)
    v.r.check(told == report and v.ssh("pgrep -u tgos -f '[t]gos-dashboard --crash-notice'")[0] == 0,
              f"the notice is on the desktop, about {told or 'nothing'} (the newest is {report})\n" + v.out("journalctl --user -b -o cat --no-pager -u tgos-crash-notice.service | tail -5"))


def words_of_the_notice(v: Edge, stays_off: bool) -> None:
    """What the notice's program would show somebody who logs in now and has not been told yet, by this PC's own files and settings; without a desktop."""
    said = v.out(f"base64 -d <<<{base64.b64encode(WHAT_THE_NOTICE_SAYS.encode()).decode()} | python3 -I -")
    v.r.check(COUNTED in said and (STAYS_OFF in said) is stays_off, f"the notice {'says' if stays_off else 'does not say'} that the next crash stops the PC: {said or 'nothing'}")


def click_on_the_notice(v: Edge, name: str) -> None:
    """On its words: "Click to see the report". The notice's program ends then, and the dashboard that it started must stay."""
    v.click(*ON_THE_NOTICE)
    wait(30)
    v.picture(name)
    there = v.out("pgrep -u tgos -a -f '[t]gos-dashboard --page problems'")
    v.r.check(bool(there) and v.ssh("pgrep -u tgos -f '[t]gos-dashboard --crash-notice'")[0] == 1,
              f"a click on it opened the dashboard, which stays: {there or 'no dashboard'}\n" + v.out("journalctl --user -b -o cat --no-pager -u tgos-crash-notice.service | tail -5"))


@case("12.1 D-250 D-251", 25)
def a_crash_is_kept_and_told(v: Edge):
    """First with nobody logged in, and a day later somebody logs in; then on an open desktop, in Protected Gaming Mode and in General mode."""
    crash_state(v, True, "after the health check")
    restarts_itself(v, panic(v))
    first = report_of(v, crash_state(v, True, "after the crash"), 1, HAD_TO_RESTART)
    v.r.check(v.ssh("cat /var/lib/tgos/problems/system-crash-*.raw >/dev/null")[0] == 1, "the whole log is not for an ordinary user")
    v.r.check(v.ssh("cat /var/lib/tgos/problems/system-crash-*.txt >/dev/null")[0] == 0, "an administrator can read the shortened one")
    selinux_let_it(v)
    v.runs("older", "the start after the crash")
    v.verdict()
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.off()
    v.start(MOUSE)
    notice_of_a_crash(v, "crash-nobody-was-there", first["id"])
    click_on_the_notice(v, "crash-the-page-problems")
    for number, mode in enumerate(("protected", "general"), 2):
        if mode == "general":
            v.out("sudo tgos mode general")
            v.restart()
            v.r.check(v.ssh("for i in $(seq 180); do pgrep -u tgos -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")
            wait(20)
            v.r.check(v.ssh("pgrep -u tgos -f '[t]gos-dashboard --crash-notice'")[0] == 1, "a crash is told once, not at every login")
        v.r.check(f"Current boot: {mode}" in v.out("tgos mode status"), f"this start is in {mode} mode")
        crash_state(v, True, f"in {mode} mode")
        restarts_itself(v, panic(v))
        newest = report_of(v, crash_state(v, True, "after the crash"), number, HAD_TO_RESTART)
        notice_of_a_crash(v, f"crash-in-{mode}-mode", newest["id"])
        selinux_let_it(v)
        v.runs("older", f"after the crash in {mode} mode")
        v.verdict()


@case("12.1 D-250", 15)
def crashes_in_a_row(v: Edge):
    """Five seconds after each health check. After the third the PC stays stopped, as before D-250, until a start has ended with a shutdown."""
    for n in (1, 2, 3):
        crash_state(v, True, f"start {n}")
        restarts_itself(v, panic(v, 5))
    state = crash_state(v, False, "after three crashes in a row")
    report_of(v, state, 3, HAD_TO_RESTART)
    v.r.check(state["allow"].startswith("no: 3 starts in a row"), f"why: {state['allow']}")
    words_of_the_notice(v, True)
    stays_stopped(v, panic(v))
    report_of(v, crash_state(v, False, "and once more"), 4, NOT_SHUT_DOWN, notice=False)
    v.runs("older", "the same version after four crashes")
    v.restart()
    crash_state(v, True, "after an ordinary restart")
    words_of_the_notice(v, False)
    v.runs("older", "an ordinary start after it")
    v.verdict()


@case("12.1 D-250", 8)
def a_crash_before_the_health_check(v: Edge):
    """As D-130 has it: the PC restarts after 30 seconds, for GRUB's count of starts. Nothing is written into the firmware, so there is no dump."""
    unit = "\n".join(("[Unit]", "ConditionPathExists=/var/tgos-lab-early", "Before=greenboot-healthcheck.service", "After=tgos-crash-report.service", "[Service]", "Type=oneshot",
                      "ExecStart=/bin/bash -c \"rm /var/tgos-lab-early; sync; echo c >/proc/sysrq-trigger\""))
    v.out(f"echo {base64.b64encode(unit.encode()).decode()} | base64 -d | sudo tee /etc/systemd/system/tgos-lab-early.service; sudo systemctl daemon-reload; "
          "sudo systemctl add-wants greenboot-healthcheck.service tgos-lab-early.service; sudo touch /var/tgos-lab-early; sync")
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    for _ in range(120):                                   # not `another_start`: sshd may answer before the crash
        if "Rebooting in" in last_words(v):
            break
        wait(3)
    v.r.check(f"{CRASHED}sysrq" in last_words(v) and "Rebooting in 30 seconds" in last_words(v), "the panic before the health check restarted the PC after 30 seconds")
    wait(40)
    v.up()
    state = crash_state(v, True, "after the crash")
    v.r.check(not state["dumps"], f"no dump in the firmware: {state['dumps']}")
    report_of(v, state, 1, NOT_SHUT_DOWN, notice=False)
    v.runs("older", "the start after the crash")
    v.verdict()


@case("12.1 D-250", 12)
def a_crash_on_a_full_disk(v: Edge):
    """Not one block is free when TGOS reads the crash: the dump stays in the firmware, for root only, until there is room."""
    v.fill_to_the_last_block("tgos-crash-report.service")
    restarts_itself(v, panic(v))
    state = crash_state(v, False, "with no free block")
    v.r.check(state["allow"] == "no: disk" and not state["reports"], f"no report could be saved: {state['allow']}")
    v.r.check(bool(state["dumps"]) and set(state["dumps"].values()) == {"600 root root"}, f"the dump waits in the firmware: {state['dumps']}")
    v.r.check(v.ssh("cat /sys/firmware/efi/efivars/dump-type* >/dev/null")[0] == 1, "an ordinary user cannot read it")
    v.runs("older", "the start on a full disk")
    v.empty("/var")
    v.restart()
    report_of(v, crash_state(v, True, "with room again"), 1, HAD_TO_RESTART)
    v.restart()
    v.r.check(not crash_state(v, True, "a start later")["dumps"], "the firmware holds no dump anymore")
    v.runs("older", "an ordinary start after it")
    v.verdict()


@case("12.1 D-250", 10)
def a_firmware_without_room(v: Edge):
    """Its variables take all but 16 KB; then the kernel may not ask the firmware at all (efi=noruntime). In both a panic stops the PC, as before."""
    fill = ("import os\ne = '/sys/firmware/efi/efivars'\nfor n in range(400):\n    if (s := os.statvfs(e)).f_bavail * s.f_bsize < 16384: break\n"
            "    p = f'{e}/TgosLab{n}-5e6a2f4c-3b1d-4c8e-9a70-1f2d3c4b5a69'\n    if os.path.exists(p): continue\n"
            "    with open(p, 'wb', buffering=0) as f: f.write(b'\\7\\0\\0\\0' + bytes(4000))\n")
    for _ in range(4):                                     # a firmware counts the room of deleted variables as taken until its next start
        v.r.say(v.out(f"base64 -d <<<{base64.b64encode(fill.encode()).decode()} | sudo python3 -I - 2>&1 | tail -3; ls /sys/firmware/efi/efivars | grep -c TgosLab"))
        v.restart()
        if int(v.out("echo $(($(stat -f -c '%a*%S' /sys/firmware/efi/efivars)))")) < 16384:
            break
    state = crash_state(v, False, "with a full firmware")
    v.r.check(state["room"] < 16384, f"{state['room']} bytes free in the firmware")
    v.r.say(v.out("journalctl -b -o cat --no-pager -u tgos-panic-restart-end.service; sudo chattr -i /sys/firmware/efi/efivars/TgosLab*; sudo rm /sys/firmware/efi/efivars/TgosLab*"))
    v.restart()
    crash_state(v, True, "with room again")
    v.r.say(v.out("sudo rpm-ostree kargs --append=efi=noruntime 2>&1 | tail -2", 900))
    v.restart()
    crash_state(v, False, "without the firmware's services")
    v.r.say(v.out("journalctl -b -o cat --no-pager -u tgos-panic-restart-end.service; sudo rpm-ostree kargs --delete=efi=noruntime 2>&1 | tail -2", 900))
    v.restart()
    crash_state(v, True, "with them again")
    v.runs("older", "an ordinary start after it")
    v.verdict()


@case("12.1 D-250", 10)
def the_report_of_a_crash_hangs(v: Edge):
    """The program that reads the crash never ends. The PC starts all the same, no panic restarts it, and the dump waits for a start in which the program works.
    Then it hangs only while it reads the kernel's store, which it has switched on: systemd-pstore keeps the dump, and the shutdown after it is still noted."""
    v.out("sudo mkdir -p /etc/systemd/system/tgos-crash-report.service.d; printf '[Service]\nExecStart=\nExecStart=/usr/bin/sleep infinity\n' "
          "| sudo tee /etc/systemd/system/tgos-crash-report.service.d/90-lab.conf; sync")
    restarts_itself(v, panic(v))
    state = crash_state(v, False, "while the program hangs")
    v.r.check(bool(state["dumps"]), f"the dump waits in the firmware: {list(state['dumps'])}")
    v.r.say(v.out("systemd-analyze; systemctl status --no-pager tgos-crash-report.service | head -12"))
    v.runs("older", "the start in which it hangs")
    v.out("sudo rm -r /etc/systemd/system/tgos-crash-report.service.d")
    v.restart()
    report_of(v, crash_state(v, True, "when it works again"), 1, HAD_TO_RESTART)
    v.out(f"echo {base64.b64encode(HANGS_WHILE_IT_READS.encode()).decode()} | base64 -d | sudo tee /etc/tgos-lab-hang.py >/dev/null; "
          "sudo mkdir -p /etc/systemd/system/tgos-crash-report.service.d; printf '[Service]\nExecStart=\nExecStart=/usr/bin/python3 -I -B /etc/tgos-lab-hang.py\n' "
          "| sudo tee /etc/systemd/system/tgos-crash-report.service.d/90-lab.conf; sync")
    restarts_itself(v, panic(v))
    state = crash_state(v, False, "while the program hangs with the store open")
    v.r.check(bool(state["archived by systemd"]) and state["allow"].startswith("no: the crash of"), f"systemd-pstore kept the dump: {list(state['archived by systemd'])}; {state['allow']}")
    v.out("sudo rm -r /etc/systemd/system/tgos-crash-report.service.d")
    v.restart()
    state = crash_state(v, True, "when it works again")
    v.r.check(len(state["reports"]) == 1, f"the ordinary restart after it is not called a sudden end: {[r['title'] for r in state['reports']]}")
    v.runs("older", "an ordinary start after it")
    v.verdict()


@case("12.1 D-250", 8)
def a_crash_while_it_shuts_down(v: Edge):
    """While an ordinary service still stops. Whoever switched the PC off does not want it on again: the crash screen stays. The next start says what happened."""
    v.out("printf '[Unit]\nBefore=tgos-panic-restart-end.service\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/bin/true\n"
          "ExecStop=/bin/bash -c \"sleep 3; echo c >/proc/sysrq-trigger\"\n' | sudo tee /etc/systemd/system/tgos-lab-late.service; sudo systemctl daemon-reload; "
          "sudo systemctl start tgos-lab-late.service; sync")
    old = v.out(BOOT_ID)
    v.console_from = v.console_length()
    v.ssh("sudo systemctl poweroff", 60)
    stays_stopped(v, old)
    report_of(v, crash_state(v, True, "after the crash"), 1, WHILE_SHUTTING_DOWN, notice=False)
    v.runs("older", "the start after the crash")
    v.verdict()


@case("12.1 D-250", 10)
def an_error_that_the_kernel_survives(v: Edge):
    """An oops, made with the kernel's own test module: listed after an ordinary restart, and told after a reset. Then a sleep, and a panic after it."""
    oops = ("sudo insmod /usr/lib/modules/$(uname -r)/kernel/lib/test_lockup.ko time_secs=0 lock_spinlock_ptr=0x$(sudo awk '$3 == \"linux_banner\" {print $1}' /proc/kallsyms); "
            "sleep 3; sudo dmesg | grep -m 4 -E 'BUG: |Oops: |RIP: '")
    said = v.out(oops)
    v.r.check("BUG: " in said, f"the kernel reported an error and went on: {said}")
    v.restart()
    report_of(v, crash_state(v, True, "after an ordinary restart"), 1, "The system reported an internal error", notice=False)
    v.r.check("BUG: " in v.out(oops), "once more")
    old = v.out(BOOT_ID)
    v.qmp("system_reset")
    v.another_start(old)
    report_of(v, crash_state(v, True, "after a reset"), 2, NOT_SHUT_DOWN)
    v.r.check(v.sleep(20), "the PC slept")
    crash_state(v, True, "after a sleep")
    restarts_itself(v, panic(v))
    report_of(v, crash_state(v, True, "after the crash"), 3, HAD_TO_RESTART)
    selinux_let_it(v)
    v.runs("older", "an ordinary start after it")
    v.verdict()


@case("12.1 D-389", 18)
def a_pc_that_goes_off_without_a_word(v: Edge):
    """Somebody is logged in, and the PC is reset in the middle of it, as a freeze and the reset button would do it: no shutdown, and no crash that the kernel could note. The next login shows no message. The page Problems says that
    the PC stopped, when that was, and what to do. The journal goes to the disk every five minutes, so TGOS knows the time only to about that, and the PC runs for eight minutes here: the time of its start would not do."""
    opens_by_itself(v, "tgos")
    listen(v)
    v.restart()
    desktop_is_open(v)
    v.r.check(not crash_state(v, True, "after an ordinary restart")["reports"], "an ordinary restart leaves no report")
    wait(max(0, 480 - int(v.answer("cut -d. -f1 /proc/uptime"))))
    old, ran, end = v.answer(BOOT_ID), int(v.answer("cut -d. -f1 /proc/uptime")), int(v.answer("date +%s"))
    v.qmp("system_reset")
    v.another_start(old)
    desktop_is_open(v)
    report = report_of(v, crash_state(v, True, "after the reset"), 1, NOT_SHUT_DOWN, notice=False)
    said = calendar.timegm(time.strptime(report["time"], "%Y-%m-%dT%H:%M:%SZ"))
    v.r.check(-5 <= end - said <= 360, f"its time is that of the end: {end - said} s before the reset, which came {ran} s after the start")
    words = tuple(f"It was running until {day}," for day in v.answer(f"LC_ALL=C date -d @{said} '+%B %-d at about %H:%M|%B %-d at about %-I:%M %p'").split("|"))       # as the region writes a time
    steps = [x for s in report["sections"] if s["heading"] == "What you can do" for x in s["lines"]]
    v.r.check(report["summary"].startswith(words) and bool(steps), f"it says so in words, and what to do in {len(steps)} steps: {report['summary']}")
    page = page_problems(v, "went-off-the-page-problems")
    v.r.check([(p["title"], p["time"]) for p in page] == [(NOT_SHUT_DOWN, report["time"])], f"the page Problems shows it: {[p['title'] for p in page]}")
    v.r.check(not (titles := told(v)), f"no message came: {titles}")
    unit = dict(x.split("=", 1) for x in v.answer("systemctl show tgos-crash-report.service -p Result -p ExecMainStartTimestampMonotonic -p ExecMainExitTimestampMonotonic").splitlines())
    took = (int(unit["ExecMainExitTimestampMonotonic"]) - int(unit["ExecMainStartTimestampMonotonic"])) / 1e6
    v.r.check(unit["Result"] == "success" and 0 < took < 10 * SLOWER, f"the program that wrote it took {took:.1f} s of its 20 ({unit['Result']})")
    said = v.answer("sudo journalctl -b -o cat --no-pager -u tgos-crash-report.service")
    v.r.check(f"saved {report['id']}" in said and "the journal could not be read" not in said, f"it could read the journal: {said[-600:]}")
    selinux_let_it(v)
    v.runs("older", "the start after the reset")
    v.verdict()


@case("12.1 D-250", 15)
def a_crash_with_an_update(v: Edge):
    """An update is loaded and waits for a restart; the crash counts nothing against it. Then a crash five seconds after its first health check: it stays."""
    v.update("good")
    restarts_itself(v, panic(v))
    report_of(v, crash_state(v, True, "after the crash"), 1, HAD_TO_RESTART)
    v.runs("older", "the version before the update after the crash")
    v.r.say(v.out(f"sudo {PROGRAM} status"))
    v.update("good")
    v.restart()
    v.runs("good", "the update's first start")
    crash_state(v, True, "in the update's first start")
    restarts_itself(v, panic(v, 5))
    report_of(v, crash_state(v, True, "after the crash of the update"), 2, HAD_TO_RESTART)
    v.runs("good", "the update after a crash in its first start")
    v.verdict()


# --- a graphics card that stops answering, and a screen that shows nothing (D-290, D-291) ---------------------------------------------------------

# No VM has a card that hangs. What is done here instead: root writes the driver's lines into the kernel's log, and the desktop's program that draws the picture is stopped.
RESTART_KEYS, LEFT_KEYS = "/sys/module/sysrq/parameters", ("ctrl", "alt", "delete")
CARD_BACK = ("ring gfx_0.0.0 timeout, signaled seq=2698804, emitted seq=2698806", " Process game.exe pid {pid} thread dxvk-submit pid {pid}", "Starting gfx_0.0.0 ring reset", "Ring gfx_0.0.0 reset succeeded")
CARD_GONE = ("ring gfx_0.0.0 timeout, signaled seq=5, emitted seq=7", "Ring gfx_0.0.0 reset failed", "GPU reset begin!. Source:  1", "GPU reset end with ret = -62", "GPU Recovery Failed: -62")
STEAMS_LOG = "~/.local/share/Steam/logs/gameprocess_log.txt"
NOTICES = "interface='org.freedesktop.Notifications'"
LEAVE = "pgrep -c -f '[k]smserver-logout-greeter' || true"          # Plasma's question whether to switch off


def keys(v: Edge, seconds: float, *which: str) -> None:
    """All pressed at once, held, and let go. (QEMU's send-key waits between the keys.)"""
    for down in (True, False):
        v.qmp("input-send-event", events=[{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": k}}} for k in which])
        time.sleep(seconds if down else 1)


def drivers_lines(v: Edge, lines: tuple[str, ...], pid: str) -> None:
    text = "\n".join(f"<3>amdgpu 0000:03:00.0: {x.format(pid=pid)}" for x in lines)
    v.out(f"base64 -d <<<{base64.b64encode(text.encode()).decode()} | while IFS= read -r x || [ -n \"$x\" ]; do echo \"$x\" | sudo tee /dev/kmsg >/dev/null; done")


def steams_game(v: Edge, app: int) -> str:
    """A program that Steam's log calls a game. Its process number."""
    v.out(f"systemd-run --user --quiet --unit=lab-game-{app} sleep 3600")
    pid = v.out(f"systemctl --user show -P MainPID lab-game-{app}")
    v.out(f"echo \"[$(date '+%F %T')] AppID {app} adding PID {pid} as a tracked process \\\"/lab/game.exe\\\"\" >>{STEAMS_LOG}")
    return pid


def can_be_read(v: Edge) -> None:
    """From the next login on a screen reader can read the desktop."""
    v.out(f"mkdir -p ~/.config/environment.d; echo QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1 >~/.config/environment.d/lab-reader.conf; echo {base64.b64encode(SCREEN_READER.encode()).decode()} | base64 -d >~/lab-reader.py")


def messages(v: Edge) -> list[str]:
    """The titles of the messages that are on the screen at this moment, as a screen reader finds them. What a program says that it sent, nobody has seen yet."""
    return [x.split("|")[1] for x in v.answer("python3 -W ignore ~/lab-reader.py", 60).splitlines() if x.startswith("notification|")]


def appears(v: Edge, title: str, seconds: int = 46) -> list[str]:
    """The messages on the screen as soon as TITLE is one of them, or after SECONDS."""
    for _ in range(seconds):
        if title in (there := messages(v)):
            break
        wait(1)
    return there


def no_message(v: Edge, title: str, says: str) -> None:
    v.r.check(title not in (there := messages(v)), f"{says}: {there or 'none'}")


def notice_of_the_card(v: Edge, name: str, unit: str, title: str, told: int) -> None:
    """The desktop has taken this message, the TOLD-th one about the card: TGOS notes each when the desktop answers. It stays on the screen for a minute. The desktop draws it a moment later, and after a login
    only once its bar is there, so the picture is taken when the message is on it."""
    v.r.check(v.ssh(f"for i in $(seq 120); do [ \"$(cat ~/.local/state/tgos/graphics-told 2>/dev/null | wc -l)\" = {told} ] && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop has taken the message about the graphics card")
    there = appears(v, title)
    v.picture(name)
    v.r.check(title in there, f"it is on the screen too: {there or 'none'}")
    said = v.out(f"journalctl --user -b -o cat --no-pager -u 'tgos-game-check@graphics-{unit}-*' | tail -40")
    v.r.check(title in said, f"it says:\n{said}")


def desktop_is_open(v: Edge) -> None:
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u tgos -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")
    wait(25)


@case("12.2 D-290 D-291", 25)
def a_dead_screen_and_three_keys(v: Edge):
    """A game runs while the card stops and comes back: a message, and the reason once the game has closed. Then the card stops for good and the desktop draws nothing more: the power button does nothing, the three keys
    restart the PC in order, and the next login says why. Last, the keys while a program forbids a shutdown: they do nothing once, and then restart it at once."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf; "
          f"mkdir -p ~/.local/share/Steam/logs ~/.local/share/Steam/steamapps; touch {STEAMS_LOG}")
    can_be_read(v)
    v.restart()
    desktop_is_open(v)
    now = v.out(f"systemctl is-active tgos-restart-keys.service; cat {RESTART_KEYS}/reset_seq {RESTART_KEYS}/sysrq_downtime_ms /proc/sys/kernel/sysrq").split()
    v.r.check(now == ["active", "29,56,111", "5000", "16"], f"the keys are set, and the kernel's other keys are as the base has them: {now}")
    boot = v.out(BOOT_ID)
    keys(v, 1, *LEFT_KEYS)
    wait(8)
    v.picture("keys-a-short-press")
    v.r.check(v.out(BOOT_ID) == boot, "one second restarts nothing")
    keys(v, 0.2, "esc")
    wait(5)
    before = v.out(f"for i in $(seq 30); do [ \"$({LEAVE})\" = 0 ] && break; sleep 1; done; {LEAVE}")
    v.qmp("system_powerdown")
    wait(8)
    asked = v.out(LEAVE)
    v.r.check((before, asked) == ("0", "1"), f"a short press of the power button brings Plasma's question: {before}, {asked}")
    keys(v, 0.2, "esc")
    wait(5)

    pid = steams_game(v, 289070)
    v.out(f"systemd-run --user --quiet --unit=lab-notices dbus-monitor --session \"{NOTICES}\"")
    wait(10)
    no_message(v, "The graphics card stopped responding", "no such message is on the screen before")
    drivers_lines(v, CARD_BACK, pid)
    notice_of_the_card(v, "card-came-back", "now-*-steam-289070", "The graphics card stopped responding", 1)
    wait(75)
    v.picture("card-came-back-a-minute-later")
    no_message(v, "The graphics card stopped responding", "after a minute it has left the screen")
    said = v.out("journalctl --user -b -o cat --no-pager -u lab-notices | grep -oE 'member=(Notify|CloseNotification|NotificationClosed)$' | sort | uniq -c | xargs")
    v.r.check(said == "2 member=Notify", f"after a minute an ordinary message has taken its place and was not closed, so the desktop's list keeps it: {said}")
    v.out(f"systemctl --user stop lab-game-289070; d=$(date '+%F %T'); printf '%s\\n' \"[$d] AppID 289070 no longer tracking PID {pid}, exit code 1\" \"[$d] Remove 289070 from running list\" >>{STEAMS_LOG}")
    wait(15)
    said = v.out("tgos why")
    v.r.check(": the graphics card stopped responding" in said, f"tgos why, after the game has closed:\n{said}")

    pid = steams_game(v, 730)
    wait(10)
    no_message(v, "The graphics card stopped responding", "nor before the second one")
    drivers_lines(v, CARD_GONE, pid)
    notice_of_the_card(v, "card-is-gone", "now-*-steam-730", "The graphics card stopped responding", 2)
    stopped = v.out("sync; pkill -STOP -x kwin_wayland; sleep 1; ps -o stat= -C kwin_wayland")
    v.r.check(stopped.startswith("T"), f"the desktop draws nothing more: {stopped}")
    v.qmp("system_powerdown")
    wait(30)
    v.picture("card-dead-screen")
    v.r.check(v.out(BOOT_ID) == boot and v.out("systemctl is-system-running") == "running", "with a desktop that draws nothing, a short press of the power button does nothing")
    since = time.time()
    keys(v, 7, *LEFT_KEYS)
    v.another_start(boot)
    notice_of_the_card(v, "card-the-next-login", "login", "The graphics card stopped responding before the PC was restarted", 3)
    ends = v.out("sudo journalctl -b -1 --no-pager -o cat | grep -E 'Reached target .*(Reboot|Shutdown)|systemd-shutdown|Journal stopped|tgos-crash-shutdown' | tail -8")
    v.r.check("Reached target" in ends, f"the three keys shut the PC down in order and restarted it, {time.time() - since:.0f} s until it was up again:\n{ends}")
    v.r.check(not crash_state(v, True, "after the keys")["reports"], "TGOS does not call it a crash")
    refused = refused_by_selinux(v)
    v.r.check(not re.search(r"tgos|sysrq|journalctl|bash", refused), f"SELinux refused none of it; what it refused in this start:\n{refused or 'nothing'}")

    boot = v.out(BOOT_ID)
    v.out("sudo systemd-run --quiet --unit=lab-lock systemd-inhibit --what=shutdown --mode=block --who=lab --why=test sleep infinity; sleep 3; systemd-inhibit --list --no-pager; sync")
    keys(v, 7, *LEFT_KEYS)
    wait(40)
    v.r.check(v.out(BOOT_ID) == boot and v.out("systemctl is-system-running") == "running", "while a program forbids a shutdown, holding the keys does nothing")
    v.console_from = v.console_length()
    keys(v, 0.5, *LEFT_KEYS)
    v.another_start(boot)
    v.r.check("sysrq: Resetting" in last_words(v), "the next press, a short one, restarts the PC at once, without closing anything")
    v.r.say(json.dumps(crash_state(v, True, "after that")["reports"], indent=1))
    v.runs("older", "after all of it")
    v.verdict()


# Which keys the kernel holds for pressed, for each keyboard (EVIOCGNAME and EVIOCGKEY of linux/input.h).
HELD_KEYS = """
import fcntl, glob
for path in sorted(glob.glob('/dev/input/event*')):
    with open(path, 'rb') as f:
        name, bits = bytearray(256), bytearray(96)
        fcntl.ioctl(f, 2 << 30 | 256 << 16 | 0x4506, name)
        fcntl.ioctl(f, 2 << 30 | 96 << 16 | 0x4518, bits)
    held = [n for n in range(768) if bits[n // 8] >> n % 8 & 1]
    if held:
        print('USB' if b'USB' in name else 'built in', *held)
print('end')
"""


@case("12.2 D-290", 12)
def the_three_keys_on_a_second_keyboard(v: Edge):
    """The three keys that restart the PC, with two keyboards. Two of them on one and the third on the other, for as long as it takes: nothing. All three on the one that was plugged in, which is pulled out
    before the time is over: nothing. Held on that one, and held on after the desktop has ended: the PC restarts in order, and a change that waited for the restart is there (E-738). Which keys are pressed on which
    keyboard says the kernel."""
    v.off()
    v.start("-device qemu-xhci,id=xhci")
    opens_by_itself(v, "tgos")
    v.restart()
    desktop_is_open(v)
    boot = v.answer(BOOT_ID)
    held = f"echo {base64.b64encode(HELD_KEYS.encode()).decode()} | base64 -d | sudo python3 -I -"

    def press(down: bool, *which: str) -> None:
        v.qmp("input-send-event", events=[{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": k}}} for k in which])

    def plug() -> None:
        v.qmp("device_add", driver="usb-kbd", id="second", bus="xhci.0")
        wait(8)

    def are_held(want: list[str], says: str) -> None:
        v.r.check((now := v.answer(held).splitlines()) == [*want, "end"], f"{says}: {now}")

    def still_runs(says: str) -> None:
        now = v.answer(f"{BOOT_ID}; systemctl is-system-running").split()
        v.r.check(now[:1] == [boot] and now[1:] in (["running"], ["degraded"]), f"{says}: {now[1:]}")

    are_held([], "no key is pressed")
    press(True, *LEFT_KEYS[:2])
    plug()                                                                                    # from here on QEMU gives the keys to the new one
    press(True, LEFT_KEYS[2])
    wait(1)                                                                                    # a USB keyboard is asked now and then, and says one key at a time
    are_held(["built in 29 56", "USB 111"], "two of the keys are held on one keyboard and the third on another")
    wait(8)
    still_runs("that restarts nothing")
    press(False, LEFT_KEYS[2])
    v.qmp("device_del", id="second")
    wait(3)
    press(False, *LEFT_KEYS[:2])
    keys(v, 0.2, "esc")                                                                       # Plasma may ask whether to log out
    are_held([], "no key is pressed anymore")

    plug()
    press(True, *LEFT_KEYS)
    wait(1)
    are_held(["USB 29 56 111"], "all three are held on the second keyboard")
    v.qmp("device_del", id="second")
    wait(10)
    are_held([], "it was pulled out with the keys down, and none counts as pressed")
    still_runs("that restarts nothing either")
    press(False, *LEFT_KEYS)
    keys(v, 0.2, "esc")

    v.r.say(v.out("sudo rpm-ostree kargs --append=lab.keys=1 2>&1 | tail -1; sync", 1800))       # a change that waits for the restart, as an update does
    plug()
    press(True, *LEFT_KEYS)
    wait(1)
    are_held(["USB 29 56 111"], "all three are held on the second keyboard, which is there again")
    wait(11)                                                                                   # much longer than five seconds: with a dead screen nobody sees when it is enough
    press(False, *LEFT_KEYS)
    v.another_start(boot)
    ends = v.answer("sudo journalctl -b -1 --no-pager -o cat | grep -E 'Reached target .*(Reboot|Shutdown)|Ctrl-Alt-Del was pressed|systemd-shutdown|Journal stopped' | tail -8; echo end")
    v.r.check("Reached target reboot.target" in ends and "Ctrl-Alt-Del was pressed" not in ends, f"held for twelve seconds on the second keyboard they restart the PC in order:\n{ends}")
    v.r.check((now := v.answer("grep -o lab.keys=1 /proc/cmdline; echo end").split()) == ["lab.keys=1", "end"], f"the change that waited for the restart is there: {now}")
    v.r.check(not crash_state(v, True, "after the keys")["reports"], "TGOS does not call it a crash")
    v.runs("older", "after the keys")
    v.verdict()
    v.off()
    v.start()


# --- the ordinary messages of TGOS, as a person sees them (E-760) ------------------------------------------------------------------------

MESSAGE = 60              # points: every message is higher than this (81 to 165 on the image's desktop), and nothing else changes so much of the screen by itself
HOLDS_BACK = "busctl --user get-property org.freedesktop.Notifications /org/freedesktop/Notifications org.freedesktop.Notifications Inhibited"          # Plasma's own word for it
# A window of one color that fills the screen, as a game does: whatever is drawn over it is seen. The image has GTK 3.
FILLS_THE_SCREEN = """
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
color, window = Gtk.CssProvider(), Gtk.Window()
color.load_from_data(b'window { background: #c000c0; }')
window.get_style_context().add_provider(color, 800)
window.fullscreen()
window.show_all()
Gtk.main()
"""
# Root's two notes of which the desktop tells: a crash of ten minutes ago, and an update at this start. Written as tgos-crash-report and tgos-failed-updates write them.
TWO_ARE_DUE = """
import json, os, time
when = time.gmtime(time.time() - 600)
name = time.strftime('system-crash-%Y%m%dT%H%M%SZ', when)
crash = {'format': 'tgos-problem/1', 'kind': 'system_crash', 'id': name, 'time': time.strftime('%Y-%m-%dT%H:%M:%SZ', when), 'boot_id': '', 'title': 'This PC crashed and had to restart',
         'summary': 'Written by the lab.', 'sections': [], 'crash': {'notice': True, 'panic': True, 'reason': 'panic', 'version': '0.0.1', 'last_restart': False}}
update = {'format': 'tgos-update-notice/1', 'boot_id': open('/proc/sys/kernel/random/boot_id').read().strip(), 'kind': 'updated', 'left': '0.0.1', 'now': '0.0.2'}
for path, note in ((f'/var/lib/tgos/problems/{name}.json', crash), ('/run/tgos/update-notice.json', update)):
    with open(path, 'w') as f:
        json.dump(note, f)
    os.chmod(path, 0o644)
print(name)
"""


def listen(v: Edge) -> None:
    """From the next login on the journal keeps what the desktop is asked to show. Bazzite's announcements, which stay on the screen until somebody closes them, don't come."""
    unit = f"[Service]\nExecStart=/usr/bin/dbus-monitor --session \"{NOTICES}\"\n[Install]\nWantedBy=default.target\n"
    v.out(f"mkdir -p ~/.config/systemd/user; base64 -d <<<{base64.b64encode(unit.encode()).decode()} >~/.config/systemd/user/lab-notices.service; systemctl --user enable --quiet lab-notices.service; "
          "sudo rm -f /etc/xdg/autostart/bazzite-announcement.desktop; sync")
    can_be_read(v)


HEARD = "systemctl --user is-active lab-notices.service; journalctl --user -b -o cat --no-pager -u lab-notices.service | grep -A3 '^ *string \"TGOS\"$'"


def titles_in(said: str, of_a_program: bool = False) -> list[str]:
    """The name of the sender is followed by a number, the icon and the title. The dashboard sends its own icon there. notify-send, which the helper programs use, sends none since libnotify 0.8.4: the icon it was given is among the hints."""
    return [title for icon, title in re.findall(r'^ *string "TGOS"\n *uint32 \d+\n *string "(.*)"\n *string "(.*)"$', said, re.M) if (icon != "org.tgos.Dashboard") == of_a_program]


def told(v: Edge, of_a_program: bool = False) -> list[str]:
    """The titles of the messages of TGOS's dashboard, or else of its helper programs, that the desktop was asked to show in this start, in their order."""
    state, _, said = v.answer(HEARD).partition("\n")
    if state != "active":
        raise Failed(f"nobody listens to what the desktop is asked to show: {state}")
    return titles_in(said, of_a_program)


def on_the_screen(v: Edge, before: tuple[int, int, bytes], seconds: int = 60) -> int:
    """How high the messages are that come on the screen within SECONDS, less than MESSAGE if none does. BEFORE: the picture without them."""
    since = time.time()
    while (high := v.message(before)) < MESSAGE and time.time() - since < seconds * SLOWER:
        wait(1)
    return high


def leaves_the_screen(v: Edge, before: tuple[int, int, bytes], high: int) -> float:
    """The seconds until the messages are lower than HIGH points, 120 at most."""
    since = time.time()
    while v.message(before) >= high and time.time() - since < 120 * SLOWER:
        wait(2)
    return time.time() - since


def page_problems(v: Edge, name: str) -> list[dict]:
    """The dashboard's page Problems on the screen, for the picture NAME, and the reports that it shows, newest first: `tgos why --list` reads them in the same way."""
    keys(v, 0.2, "shift")                                  # the screen goes dark after ten minutes
    v.out("systemd-run --user --quiet --collect --unit=lab-page tgos-dashboard --page problems")
    wait(25)
    v.picture(name)
    v.r.check(v.yes("pgrep -u tgos -f '[t]gos-dashboard --page problems' >/dev/null"), "the dashboard is open on the page Problems")
    return json.loads(v.answer("tgos why --list --json"))["problems"]


DIES = """sync; echo newer >~/lab-newer; sync -d ~/lab-newer; dev=$(readlink -f /dev/disk/by-id/virtio-labdies); s=$(sudo blockdev --getsz $dev); u=$(findmnt -no UUID --mountpoint ~)
echo "0 $s flakey $dev 0 0 1 1 error_writes" | sudo dmsetup load lab-dies && sudo dmsetup suspend --nolockfs lab-dies && sudo dmsetup resume lab-dies
(head -c 5M /dev/urandom >~/lab-more; sync -f ~) 2>/dev/null; sleep 3
echo "now: $(findmnt -no OPTIONS --mountpoint ~ | cut -d, -f1) $(cat /sys/fs/btrfs/$u/devinfo/1/error_stats | xargs) $(basename $dev)"
for i in 1 2; do systemctl --user start tgos-disk-errors.service; done; ls $XDG_RUNTIME_DIR/tgos | xargs
echo "copied now: $(sudo cp ~/lab-kept /var/mnt/lab/copy 2>&1 && cat /var/mnt/lab/copy)"; true"""      # one command, because the next connection reads the keys in the home folder. Not frozen meanwhile: at the thaw btrfs reads its super block, and gives up without an error that it counts.
#                             What was saved last (sync -d) is in btrfs's log, which an ordinary mount works into the file system first: it has to write for that


def rescued() -> str:
    """What the help page says for a disk that the stick's rescue can't open, with this disk's name in it, and the ordinary mount before it."""
    page = (REPO / "docs/when-something-goes-wrong.md").read_text()
    folder, how, files = re.search(r"Type `mkdir (/tmp/files)`, then `(mount -o \S+) /dev/\S+ /tmp/files` with that name\. Your files are in `(/tmp/files/home)`\.", page).groups()
    return f"""dev=/dev/disk/by-id/virtio-labdies; echo "0 $(sudo blockdev --getsz $dev) flakey $dev 0 0 1 1 error_writes" | sudo dmsetup create lab-dies; mkdir -p /tmp/usual
echo "as usual: $(sudo mount /dev/mapper/lab-dies /tmp/usual 2>&1 && echo opened && sudo umount /tmp/usual)"
sudo mkdir {folder}; sudo {how} /dev/mapper/lab-dies {folder}; echo "rescued: $(cat {files}/$USER/lab-kept 2>&1)"; true"""


HOME_DIES = """dev=$(readlink -f /dev/disk/by-id/virtio-labdies); s=$(sudo blockdev --getsz $dev); mark=/boot/tgos/home-read-only-$(cat /proc/sys/kernel/random/boot_id)
printf '0 %s error\n%s 8 linear %s %s\n' $((s - 8)) $((s - 8)) $dev $((s - 8)) | sudo dmsetup load lab-dies && sudo dmsetup suspend --nolockfs lab-dies && sudo dmsetup resume lab-dies
(head -c 5M /dev/urandom >~/lab-more; sync -f ~) 2>/dev/null; sleep 3
echo "home: $(findmnt -no OPTIONS --mountpoint /var/home | cut -d, -f1)"
for i in $(seq 140); do sudo test -e $mark && break; sleep 3; done; echo "mark: $(sudo stat -c '%U %s' $mark 2>&1) after $((3 * i)) s"
echo "boot: $(findmnt -no OPTIONS --mountpoint /boot | cut -d, -f1)"
echo "refused: $(sudo ausearch --input-logs -m avc,user_avc -ts boot </dev/null 2>/dev/null | grep -c 'tgos')"
sudo systemd-run --quiet --on-active=3 systemctl reboot"""                                      # one command, for the same reason


@case("KI-591 D-395", 18)
def a_disk_that_stopped_saving_is_told_after_the_restart(v: Edge):
    """All home folders lie on a second disk, which from one moment on takes no more data: btrfs makes them read-only. TGOS notes it on /boot by itself. Then the PC is restarted in the ordinary way. The next login shows an urgent message, and the
    page Problems says that the disk stopped saving files; no word of a freeze. The start after that says nothing more."""
    v.off()
    dies = disk(v, "dies", "8G")
    v.start(f"-drive file={dies},if=none,id=dies,format=qcow2 -device virtio-blk-pci,drive=dies,serial=labdies")
    opens_by_itself(v, "tgos")
    listen(v)
    v.restart()
    desktop_is_open(v)
    said = v.answer("systemctl is-active tgos-disk-watch.timer; sudo ls /boot/tgos 2>/dev/null | wc -l; findmnt -no OPTIONS --mountpoint /boot | cut -d, -f1").split()
    v.r.check(said == ["active", "0", "ro"], f"TGOS looks every few minutes whether the disk saves, and has noted nothing; nobody can write to /boot: {said}")
    v.out(f"echo \"0 $(sudo blockdev --getsz /dev/disk/by-id/virtio-labdies) linear /dev/disk/by-id/virtio-labdies 0\" | sudo dmsetup create lab-dies; sudo mkfs.btrfs -q /dev/mapper/lab-dies; sudo mkdir -p /var/mnt/dies; "
          "sudo mount /dev/mapper/lab-dies /var/mnt/dies; sudo cp -a /var/home/. /var/mnt/dies; sync; sudo mount --bind /var/mnt/dies /var/home")
    old = v.out(BOOT_ID)
    v.console_from = v.console_length()
    said = v.ssh(HOME_DIES, 540)[1]
    v.r.check("home: ro" in said, f"the disk takes no more data, and btrfs makes the home folders read-only: {said}")
    v.r.check(bool(re.search(r"^mark: root \d+ after", said, re.M)), "TGOS has noted it on /boot, before anybody restarts the PC")
    v.r.check("boot: ro" in said, "and for everybody else /boot is as it was")
    v.r.check("refused: 0" in said, "SELinux refused TGOS nothing in that start")
    v.another_start(old)
    desktop_is_open(v)
    state = crash_state(v, True, "after the restart")
    v.r.check([r["title"] for r in state["reports"]] == [STOPPED_SAVING], f"one report: {[r['title'] for r in state['reports']]}")
    titles = told(v)
    there = appears(v, STOPPED_SAVING)
    v.r.check(titles[:1] == [STOPPED_SAVING] and STOPPED_SAVING in there, f"the desktop has taken the urgent message, and it is on the screen: {titles}, {there}")
    v.picture("the-disk-stopped-saving")
    page = page_problems(v, "the-disk-stopped-saving-the-page-problems")
    v.r.check([p["title"] for p in page] == [STOPPED_SAVING], f"the page Problems shows it: {[p['title'] for p in page]}")
    v.r.check(not (left := v.answer("sudo ls -A /boot/tgos 2>/dev/null; true")), f"the note on /boot is gone: {left or 'nothing'}")
    selinux_let_it(v)
    v.restart()
    desktop_is_open(v)
    v.r.check(not (titles := told(v)) and len(crash_state(v, True, "a start later")["reports"]) == 1, f"the start after it says nothing more: {titles}")
    v.runs("older", "two starts later")
    v.verdict()
    v.off()
    dies.unlink()


@case("KI-425 D-395", 20)
def a_disk_that_had_errors_is_told_of(v: Edge):
    """A file on a second disk is damaged by hand. Reading it is told once, and not again at the next login. Then the home folder lies on a third disk, which from one moment on refuses every write: btrfs itself makes it read-only. That is
    told at once, with one notice, also when btrfs has counted the errors, and the player's file can be copied. The PC restarts, and the disk still refuses every write. An ordinary mount, which is what the stick's rescue
    does, can't open it; the command of the help page can, and the player's file is there."""
    v.off()
    more, dies = disk(v, "errors", "1G"), disk(v, "dies", "8G")
    drives = " ".join(f"-drive file={f},if=none,id={name},format=qcow2 -device virtio-blk-pci,drive={name},serial=lab{name}" for name, f in (("errors", more), ("dies", dies)))
    v.start(drives)
    d, mapped = "/dev/disk/by-id/virtio-laberrors", "/dev/mapper/lab-dies"
    opens_by_itself(v, "tgos")
    listen(v)
    v.restart()
    desktop_is_open(v)
    v.out(f"sudo mkfs.btrfs -q {d}; sudo mkdir -p /var/mnt/lab; sudo mount {d} /var/mnt/lab; yes tgos-lab-text | head -c 20M | sudo tee /var/mnt/lab/text >/dev/null; sudo umount /var/mnt/lab; sudo mount {d} /var/mnt/lab")
    v.r.check(v.yes("for i in $(seq 240); do [ -n \"$(systemctl --user show -P ExecMainExitTimestamp tgos-disk-errors.service)\" ] && exit 0; sleep 1; done; exit 1"), "the timer starts the check soon after the login")
    about = lambda: told(v, of_a_program=True)
    look = lambda: (v.out("systemctl --user start tgos-disk-errors.service"), wait(5), about())[-1]
    counts = lambda: v.answer("cat /sys/fs/btrfs/$(lsblk -no UUID " + d + ")/devinfo/1/error_stats").split()
    v.r.check((said := look()) == [] and counts()[1::2] == ["0"] * 5, f"healthy disks are not told of: {said} {counts()}")
    v.out(f"sudo umount /var/mnt/lab; n=$(sudo grep -abo -m1 tgos-lab-text {d} | head -1 | cut -d: -f1); printf DAMAGE | sudo dd of={d} bs=1 seek=$((n + 8192)) conv=notrunc,fsync status=none; "
          f"sudo mount {d} /var/mnt/lab; cat /var/mnt/lab/text >/dev/null")
    v.r.check((said := look()) == [f"Some data from the disk {v.answer(f'basename $(readlink -f {d})')} came back damaged"], f"the damaged file is told of: {said} {counts()}")
    v.picture("a-disk-with-damaged-data")
    before = counts()
    v.out("cat /var/mnt/lab/text >/dev/null")
    v.r.check(len(said := look()) == 1 and counts() != before, f"reading it again counts again and is not told again: {counts()} {said}")
    v.restart()
    desktop_is_open(v)
    v.out(f"sudo mount {d} /var/mnt/lab")
    v.r.check((said := look()) == [] and counts()[1::2] != ["0"] * 5, f"after a restart the counts are still there, and nothing is said: {counts()} {said}")

    v.out(f"echo \"0 $(sudo blockdev --getsz /dev/disk/by-id/virtio-labdies) linear /dev/disk/by-id/virtio-labdies 0\" | sudo dmsetup create lab-dies; sudo mkfs.btrfs -q {mapped}; sudo mkdir -p /var/mnt/dies; sudo mount {mapped} /var/mnt/dies; "
          "sudo btrfs -q subvolume create /var/mnt/dies/home; sudo mkdir /var/mnt/dies/home/$USER; sudo cp -a ~/. /var/mnt/dies/home/$USER; sync; sudo mount --bind /var/mnt/dies/home/$USER ~; echo a-picture-of-the-player >~/lab-kept; sync")
    v.r.check((said := look()) == [] and (now := v.answer("findmnt -vno SOURCE,OPTIONS --mountpoint ~")).startswith(f"{mapped} rw,"), f"the home folder lies on a third disk, and nothing is said: {now} {said}")
    no_message(v, "TGOS can't save your files right now", "no such message is on the screen before")
    bare = v.screen()
    said = v.answer(DIES + "; " + HEARD)
    now, titles = "".join(re.findall("^now: .*$", said, re.M)) or said, titles_in(said, of_a_program=True)
    v.r.check(bool(re.match(r"now: ro write_errs [1-9]", now)), f"the third disk takes no more data, and btrfs makes the home folder read-only: {now}")
    name = now.rpartition(" ")[2]
    high = on_the_screen(v, bare)                                      # by the picture: a screen reader finds no notice while the home folder can't be written (seen in three runs, cause not known)
    v.r.check(titles[:1] == ["TGOS can't save your files right now"] and high >= MESSAGE, f"the desktop has taken the urgent message, and it is on the screen: {titles}, {high} points high")
    v.r.say(f"what a screen reader finds: {messages(v)}; " + v.answer("python3 ~/lab-reader.py 2>&1 | head -n 12; pgrep -a at-spi; busctl --user list --no-pager | grep -i a11y"))
    v.r.check(len(titles) == 1, f"it is the only one, although btrfs has counted errors of the disk {name} (MX-01): {titles}")
    copied = "".join(re.findall("^copied now: .*$", said, re.M))
    v.r.check(copied == "copied now: a-picture-of-the-player", f"the player's file can still be copied to another disk: {copied}")
    v.picture("a-disk-that-takes-no-more-data")
    v.cut()
    v.start(drives)
    v.runs("older", "the next start")
    said = v.answer(rescued())
    v.r.check(bool(re.search("^as usual: (?!opened)", said, re.M)), f"the disk still refuses every write, and an ordinary mount can't open it: {said}")
    v.r.check("rescued: a-picture-of-the-player" in said, "the help page's command opens it, and the player's file is where the page says")
    v.verdict()
    v.off()
    more.unlink()
    dies.unlink()


BUILT_IN = ("one", "two", "other", "linux")                    # built-in SATA disks, for the base's program leaves out what it takes for a VM's own disk (vda)
WHERE_THEY_ARE = "for m in /run/media/system/*; do mountpoint -q \"$m\" && echo \"$(cat \"$m/who\") $m\"; done; true"
SAYS_THE_DRIVES = "journalctl -b -o cat --no-pager -u ublue-os-media-automount.service; systemctl show -P Result ublue-os-media-automount.service"
# A second Linux whose memory is in its swap: an ext4 that was not unmounted, a swap with the kernel's mark for a hibernated system, and a btrfs.
SLEEPS = r"""d=$(readlink -f /dev/disk/by-id/ata-QEMU_HARDDISK_lablinux); printf 'label: gpt\nsize=200M\nsize=200M\nsize=200M\n' | sudo sfdisk -q $d; sudo udevadm settle; sudo mkfs.ext4 -q -L Asleep ${d}1; sudo mkswap -q ${d}2; sudo mkfs.btrfs -q -L Asleep-too ${d}3
for n in 1 3; do sudo mount $d$n /mnt; echo asleep$n | sudo tee /mnt/who >/dev/null; sudo mkdir -p /mnt/SteamLibrary/steamapps; sudo umount /mnt; done
sudo debugfs -w -R 'feature needs_recovery' ${d}1 >/dev/null 2>&1; printf 'S1SUSPEND\0' | sudo dd of=${d}2 bs=1 seek=4086 conv=notrunc,fsync status=none; sync; sudo udevadm trigger --settle $d ${d}1 ${d}2 ${d}3; lsblk -no FSTYPE ${d}2"""
WAKES = "d=$(readlink -f /dev/disk/by-id/ata-QEMU_HARDDISK_lablinux); sudo mkswap -q ${d}2; sudo e2fsck -p ${d}1 >/dev/null; sync; sudo udevadm trigger --settle ${d}1 ${d}2; lsblk -no FSTYPE ${d}2"


@case("KI-506 KI-507", 20)
def built_in_drives_at_the_start(v: Edge):
    """Two built-in drives with one name and a third one are all mounted at the start, each in a folder that stays the same when the kernel finds the drives in another order. Beside a hibernated Linux what it may still use is
    left alone, and is mounted again once it has been shut down. `ujust check-game-drives` says where a library is now, and why another one is not there."""
    v.off()
    files = {name: disk(v, name, "1G") for name in BUILT_IN}

    def start(*order: str) -> None:
        v.start(" ".join(f"-drive file={files[name]},if=none,id={name},format=qcow2 -device ide-hd,drive={name},bus=ide.{port},serial=lab{name}" for port, name in enumerate(order, 2)))

    def places() -> dict:
        v.yes("for i in $(seq 60); do [ -e /run/media/system/Other/who ] && exit 0; sleep 1; done; exit 1")
        wait(5)
        return dict(line.split(" ", 1) for line in v.answer(WHERE_THEY_ARE).splitlines() if " " in line)

    def says(library: str, number: str) -> str:
        """The number stands in Steam's list and in the library's own folder."""
        return v.answer(f"printf '\"libraryfolders\" {{ \"0\" {{ \"path\" \"%s\" \"contentid\" \"%s\" }} }}' {library} {number} >/tmp/lab.vdf; /usr/libexec/tgos/tgos-game-drives --vdf /tmp/lab.vdf 2>&1; true")
    start(*BUILT_IN)
    for number, (name, label) in enumerate((("one", "Games"), ("two", "Games"), ("other", "Other")), 1):
        v.out(f"d=$(readlink -f /dev/disk/by-id/ata-QEMU_HARDDISK_lab{name}); printf 'label: gpt\nsize=900M\n' | sudo sfdisk -q $d; sudo udevadm settle; sudo mkfs.ext4 -q -L {label} ${{d}}1; sudo mount ${{d}}1 /mnt; "
              f"echo {name} | sudo tee /mnt/who >/dev/null; sudo mkdir -p /mnt/SteamLibrary/steamapps; "
              f"printf '\"libraryfolder\" {{ \"contentid\" \"{number}\" }}' | sudo tee /mnt/SteamLibrary/libraryfolder.vdf >/dev/null; sudo umount /mnt; sync")
    v.restart()
    first = places()
    v.r.say(v.answer(SAYS_THE_DRIVES))
    v.r.check(set(first) == {"one", "two", "other"} and first["other"] == "/run/media/system/Other", f"all three drives are mounted: {first}")
    games = sorted(place for name, place in first.items() if name != "other")
    v.r.check(len(games) == 2 and games[0] == "/run/media/system/Games" and bool(re.fullmatch("/run/media/system/Games-[0-9a-f]{8}", games[1])), f"one of the two is where it always was, the other one has a folder of its own: {games}")
    said = says("/run/media/tgos/Games1/SteamLibrary", "2")
    v.r.check(f"This library is now at \"{first.get('two')}/SteamLibrary\"." in said, f"a library that was added when the file manager had mounted the drive is found, and none of the others that have its name: {said}")
    v.off()
    start("two", "other", "one", "linux")
    v.r.check((now := places()) == first, f"after the cables were changed each drive is where it was: {now}")

    v.r.check((mark := v.answer(SLEEPS).splitlines()[-1:]) == ["swsuspend"], f"the PC has a swap with the mark of a hibernated Linux: {mark}")
    v.restart()
    now, journal = places(), v.answer(SAYS_THE_DRIVES)
    v.r.say(journal)
    v.r.check(now == first, f"nothing of the hibernated Linux is mounted, and the other drives are: {now}")
    v.r.check(journal.count("another Linux on this PC is hibernated") == 2 and journal.endswith("success"), "the journal says why, of both")
    said = says("/run/media/system/Asleep/SteamLibrary", "4")
    v.r.check("may still be using" in said and "(Asleep, 200M)" in said and "Start the other Linux, shut it down" in said, f"and so does the check of the games drives: {said}")
    v.r.check((mark := v.answer(WAKES).splitlines()[-1:]) == ["swap"], f"the other Linux was started and shut down: {mark}")
    v.restart()
    v.r.check((now := places()) == first | {"asleep1": "/run/media/system/Asleep", "asleep3": "/run/media/system/Asleep-too"}, f"now its drives are mounted too: {now}")
    v.verdict()
    v.off()
    for file in files.values():
        file.unlink()


@case("12.1 D-386", 15)
def a_notice_waits_for_a_full_screen_program(v: Edge):
    """A window fills the screen, as a game does, when two ordinary messages come due: root has written by hand that the PC crashed and that it was updated. While the window is there nothing is sent, shown or noted as told. A few
    seconds after it is gone both are on the screen, and noted. The one about the update leaves it after a minute, and the one about the crash stays until somebody closes it."""
    opens_by_itself(v, "tgos")
    listen(v)
    v.restart()
    desktop_is_open(v)
    keys(v, 0.2, "shift")                                  # so that the desktop doesn't lock the screen meanwhile
    v.r.check(v.yes("for i in $(seq 60); do pgrep -u tgos -f '[t]gos-dashboard --(update|crash)-notice' >/dev/null || exit 0; sleep 1; done; exit 1"), "the login's own two programs found nothing to tell and have ended")
    noted = "tail -n 1 ~/.local/state/tgos/crash-told 2>/dev/null; ls $XDG_RUNTIME_DIR/tgos 2>/dev/null | grep -c '^update-notice-'; true"
    bare = v.screen()
    v.r.check(not told(v) and v.answer(noted) == "0", "nothing has been told in this start")
    v.out(f"systemd-run --user --quiet --unit=lab-game bash -c 'base64 -d <<<{base64.b64encode(FILLS_THE_SCREEN.encode()).decode()} | python3 -I -'")
    held = v.answer(f"for i in $(seq 30); do [ \"$({HOLDS_BACK})\" = 'b true' ] && break; sleep 1; done; {HOLDS_BACK}")
    wait(5)
    game, high = v.screen(), v.message(bare)
    v.r.check(held == "b true" and high > bare[1] // 2, f"a window fills the screen, {high} of {bare[1]} lines and more, and the desktop holds ordinary messages back: {held}")
    crash = v.answer(f"base64 -d <<<{base64.b64encode(TWO_ARE_DUE.encode()).decode()} | sudo python3 -I -")
    v.out("systemctl --user start tgos-crash-notice.service; systemd-run --user --quiet --unit=lab-update-notice tgos-dashboard --update-notice")
    high = 0
    for _ in range(10):
        wait(3)
        high = max(high, v.message(game))
    v.picture("a-full-screen-program-and-two-messages-due")
    wait_for_it = v.answer("systemctl --user is-active tgos-crash-notice.service lab-update-notice.service | xargs")
    v.r.check(wait_for_it == "active active", f"both programs wait: {wait_for_it}")
    v.r.check(not (titles := told(v)) and high == 0, f"for half a minute nothing is sent and nothing is on the screen but the window: {titles}, {high} points")
    v.r.check((now := v.answer(noted)) == "0", f"and nothing is noted as told: {now}")

    since = time.time()
    v.out("systemctl --user stop lab-game.service")
    first = on_the_screen(v, bare)
    took = time.time() - since
    wait(5)
    both = v.message(bare)
    v.picture("the-full-screen-program-has-ended")
    v.r.check(first >= MESSAGE and took < 20 * SLOWER, f"{took:.0f} s after the window has gone there is a message on the screen, {first} points high, and then there are {both} points")
    titles, now = sorted(told(v)), v.answer(noted).split()
    v.r.check(titles == ["TGOS was updated to 0.0.2", HAD_TO_RESTART], f"each was sent once: {titles}")
    v.r.check(now == [crash, "1"], f"and both are noted as told: {now}")
    stayed = leaves_the_screen(v, bare, both - MESSAGE // 2) + 5
    left = v.message(bare)
    v.picture("one-message-has-left-the-screen")
    v.r.check(45 <= stayed < 100 * SLOWER and MESSAGE <= left <= both - MESSAGE, f"one leaves the screen after about a minute ({stayed:.0f} s), and the one about the crash stays: {both} points, then {left}")
    v.verdict()


# By Steam's number: seconds until it ends, whether it crashes, the message's title, and the words of the output. Counter-Strike 2 is ended from outside.
GAMES_THAT_CLOSE = (("730", 600, 0, r"Counter-Strike 2.* closed.*: the PC ran out of memory", "the system closed it, for the memory was full"),
                    ("480", 15, 1, r"Steam's game 480 crashed after \d+ seconds", "it crashed at once, and no anti-cheat is known of it"),
                    ("2807960", 15, 0, r"Battlefield 6 closed after \d+ seconds: it doesn't support Linux", "its anti-cheat runs on Windows only"))
# What the kernel does to the program that Steam's log names last, when the memory of the whole PC is full. The line is root's here, and the memory is not full.
OUT_OF_MEMORY = (f"pid=$(grep -oE 'adding PID [0-9]+' {STEAMS_LOG} | tail -n 1 | grep -oE '[0-9]+'); echo \"<3>Out of memory: Killed process $pid (game.exe) total-vm:20971520kB, anon-rss:12582912kB, "
                 "file-rss:0kB, shmem-rss:0kB, UID:$(id -u) pgtables:30000kB oom_score_adj:200\" | sudo tee /dev/kmsg >/dev/null; kill -KILL $pid; echo $pid")


@case("12.7 D-385", 20)
def what_a_player_is_told_when_a_game_closes(v: Edge):
    """Stand-ins for three games end one after the other, each with the lines that Steam writes about it. The system closed the first because the memory was full: root writes the kernel's line about it by hand and ends the program, for
    a memory that is really full would take the desktop too. The second crashes, which the system records. The third closes without an error. Each brings one message with the reason,
    which leaves the screen after a minute, and a report on the page Problems."""
    opens_by_itself(v, "tgos")
    listen(v)
    v.out(f"mkdir -p ~/.local/share/Steam/logs ~/.local/share/Steam/steamapps; touch {STEAMS_LOG}; sync")
    v.restart()
    desktop_is_open(v)
    bare, before = v.screen(), []
    for n, (app, seconds, crashes, title, why) in enumerate(GAMES_THAT_CLOSE, 1):
        keys(v, 0.2, "shift")                              # so that the desktop doesn't lock the screen meanwhile
        v.out(program_of("tgos", f"set -- {n} {seconds} {crashes} {app}\n{PLAYS}", f"--unit=lab-plays-{n}"))
        wait(15)
        if seconds > 60:
            v.r.say(f"the kernel's line, written by root, about process {v.answer(OUT_OF_MEMORY)}")
        high = on_the_screen(v, bare)
        wait(3)
        v.picture(f"a-game-closed-{n}")
        titles = told(v)
        new = titles[len(before):]
        v.r.check(titles[:len(before)] == before and len(new) == 1 and re.fullmatch(title, new[0]) is not None and high >= MESSAGE, f"{why}: one message on the screen says so, {high} points high: {new}")
        gone = leaves_the_screen(v, bare, MESSAGE)
        v.r.check(gone < 100 * SLOWER, f"it leaves the screen by itself, {gone:.0f} s later")
        before = titles
    v.r.check((titles := told(v)) == before, f"and none came a second time: {titles}")
    page = [p["title"] for p in page_problems(v, "closed-games-on-the-page-problems")]
    v.r.check(page == before[::-1], f"the page Problems shows the same, the newest first: {page}")
    v.verdict()


# --- a monitor, sound devices, a second person, two Protons ------------------------------------------------------------------------------
PASSWORD = "1357924680"                                    # digits have the same keys on every keyboard


def type_the_password(v: Edge) -> None:
    """At the login screen, by the keys of the PC. The first key wakes the picture."""
    for key in ("shift", *PASSWORD, "ret"):
        v.qmp("send-key", keys=[{"type": "qcode", "data": key}])
        time.sleep(5 if key == "shift" else 0.3)


def log_in(v: Edge, who: str = "tgos") -> None:
    """As a person does who sees that the login screen took nothing: once more. Only when no session was opened: one that was opened and is gone is a failure."""
    type_the_password(v)
    opened = f"sudo journalctl -b --no-pager -o short | grep -c 'plasmalogin.*session opened for user {who}\\b'"
    if v.answer(f"for i in $(seq 45); do n=$({opened}); [ \"$n\" -gt 0 ] && break; sleep 2; done; echo $n", 200) == "0":
        v.r.say("the login screen took no password: typed again")
        type_the_password(v)


def desktops_of(v: Edge, who: str) -> list[str]:
    """The process numbers of WHO's desktops, once one is there."""
    return v.out(f"for i in $(seq 180); do pgrep -u {who} -x plasmashell >/dev/null && break; sleep 1; done; sleep 20; pgrep -u {who} -x plasmashell").split()


class Monitor:
    """The VM's monitor. QEMU's VNC server hands the size that a viewer asks for to the graphics card, and 0 by 0 is a pulled cable: the card tells the system of both, as a real one does."""

    def __init__(self, path: Path):
        self.s = socket.socket(socket.AF_UNIX)
        self.s.settimeout(60)
        self.s.connect(str(path))
        f = self.s.makefile("rb")
        f.read(12)
        self.s.sendall(b"RFB 003.008\n")
        f.read(f.read(1)[0])
        self.s.sendall(b"\1")                               # no password
        f.read(4)
        self.s.sendall(b"\1")
        f.read(20)
        f.read(struct.unpack(">I", f.read(4))[0])
        self.s.sendall(struct.pack(">BxHi", 2, 1, -308))   # a viewer that knows of other sizes

    def size(self, width: int, height: int) -> None:
        self.s.sendall(struct.pack(">BxHHBxIHHHHI", 251, width, height, 1, 0, 0, 0, width, height, 0))

    def pull(self) -> None:
        self.size(1280, 800)                               # QEMU hands on only what is new, and it begins with 0 by 0
        self.size(0, 0)


_spec = importlib.util.spec_from_file_location("startlog", REPO / "lab/startlog.py")
startlog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(startlog)
START_LINES = ("sudo journalctl -b -p warning -o json --no-pager --output-fields=PRIORITY,_TRANSPORT,SYSLOG_IDENTIFIER,_SYSTEMD_UNIT,_SYSTEMD_USER_UNIT,_COMM,MESSAGE,__MONOTONIC_TIMESTAMP"
               " | gzip | base64 -w0")
WHAT_THE_PAGE_SAYS = """
import sys
sys.path.insert(0, "/usr/lib/tgos/src")
from tgos.dashboard import simple
from tgos.dashboard.model import build_model
from tgos.dashboard.sources import gather
view = simple.build(build_model(gather(read_library=False)))
print(view.title, view.text, sep="\\n")
for name in ("attention", "parts", "notes"):
    print(f"[{name}]")
    for x in getattr(view, name):
        print(f"  {x.look}: {x.title} | {x.said}")
"""


def not_calm(page: str) -> str:
    """What keeps WHAT_THE_PAGE_SAYS from being the page of a healthy virtual PC. The one warning there says that its security chip is a virtual one."""
    form = re.fullmatch(r"(.*)\n.*\n\[attention\]\n((?s:.*))\[parts\]\n((?s:.*))\[notes\]\n?((?s:.*))", page.strip())
    if not form:
        return "it is not whole"
    title, attention, parts, notes = form.groups()
    said = [f"its title is {title!r}"] * (title != "This virtual machine passed the checks") + attention.splitlines()
    said += [x for x in parts.splitlines() if not x.startswith(("  pass: ", "  warn: Security chip (TPM) | "))] + ["no part was checked"] * (not parts)
    return "; ".join(said + [x for x in notes.splitlines() if not x.startswith(("  pass: ", "  n/a: "))])


THE_SEAL = ("d=$(readlink -f /sysroot$(grep -o 'ostree=[^ ]*' /proc/cmdline | head -1 | cut -d= -f2)); if grep -qsx \"sealed ${d##*/}\" /run/tgos-verity; then echo sealed in this start; "
            "elif sudo test -k $d/.ostree.cfs; then echo sealed before this start; else echo not sealed yet; fi")
THE_KEY_REMAPPER = "systemctl is-active input-remapper.service | tr '\\n' ' '; if [ -e /run/tgos-input-remapper ]; then echo there; else echo not there; fi"
ANNOUNCEMENTS = "pgrep -af -- '--app-name=[A]nnouncements' | cut -c1-200"                      # the brackets keep pgrep from finding the shell that runs this line


def a_calm_page(v: Edge, what: str, new: bool) -> None:
    """NEW: the running version gets its seal in this start, or got it."""
    page = v.answer(f"echo {base64.b64encode(WHAT_THE_PAGE_SAYS.encode()).decode()} | base64 -d | python3 -I - 2>&1")
    v.r.say("==> the page Overview <==\n" + page)
    wrong = not_calm(page) or ("it does not say that the seal comes" if new and "your next restart uses the seal" not in page else "")
    v.r.check(not wrong, what + (f": {wrong}" if wrong else ""))



SHELL = "qdbus-qt6 org.kde.plasmashell /PlasmaShell org.kde.PlasmaShell."
# the parts in the order of the screen: widgets() gives them in the order in which they were made
THE_BAR = SHELL + """evaluateScript 'panels().forEach(p => { p.currentConfigGroup = ["General"]; const at = String(p.readConfig("AppletOrder", "")).split(";").map(Number); const place = w => (at.indexOf(w.id) + 1 || 99); print([p.location, p.height, p.lengthMode, p.floating, p.widgets().sort((a, b) => place(a) - place(b)).map(w => w.type.split(".").pop()).join(" ")].join(" | ")) })'"""
LOOKS = "org.tgos.dark.desktop", "org.tgos.light.desktop"
SIZES = (1280, 720), (1920, 1080), (3440, 1440), (3840, 2160)


A_GAME = """'"AppState"{"appid" "%d" "name" "%s" "StateFlags" "4" "LastPlayed" "%d" "installdir" "%s"}'"""

BAR = "bottom | 52 | fill | true | kickoff pager panelspacer icontasks panelspacer systemtray volume digitalclock"
# What a screen reader finds in the bar and what stands above it, and what it presses. A person who cannot see uses the desktop in this way, and it tells what a picture does not: every name, and how each switch stands.
SCREEN_READER = r"""
import sys
import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi as A

def below(x, depth=0):
    yield x
    for i in range(min(x.get_child_count(), 400) if depth < 40 else 0):
        try:
            child = x.get_child_at_index(i)
        except Exception:
            continue                                     # it went away meanwhile
        if child:
            yield from below(child, depth + 1)

desktop, seen = A.get_desktop(0), []
for i in range(desktop.get_child_count()):
    program = desktop.get_child_at_index(i)
    if program and "plasmashell" in (program.get_name() or ""):
        for x in below(program):
            has = x.get_state_set().contains
            if has(A.StateType.SHOWING) and x.get_name():
                seen.append((x, has))
if len(sys.argv) == 1:
    for x, has in seen:
        print(x.get_role_name(), " ".join(x.get_name().split()), " ".join((x.get_description() or "").split()), "on" if has(A.StateType.CHECKED) else "", "" if has(A.StateType.ENABLED) else "gray", sep="|")
else:
    x = next((x for x, has in reversed(seen) if x.get_name() == sys.argv[1] and has(A.StateType.ENABLED) and x.get_n_actions()), None)
    if x and len(sys.argv) == 3:
        print(x.get_value_iface().set_current_value(float(sys.argv[2])))
    elif x:
        print(x.do_action([x.get_action_name(i).lower() for i in range(x.get_n_actions())].index("press")))
"""
# the desktop of an account that was made with KDE's own panel, as version 0.1.10 leaves it
OLD_PANEL = """[Containments][1]
formfactor=0
lastScreen=0
location=0
plugin=org.kde.plasma.folder
wallpaperplugin=org.kde.image

[Containments][1][Wallpaper][org.kde.image][General]
Image=/usr/share/wallpapers/convergence.jxl

[Containments][2]
formfactor=2
lastScreen=0
location=4
plugin=org.kde.panel

""" + "".join(f"[Containments][2][Applets][{n}]\nimmutability=1\nplugin=org.kde.plasma.{kind}\n\n" for n, kind in (
    (3, "kickoff"), (4, "pager"), (5, "icontasks"), (6, "marginsseparator"), (7, "systemtray"), (23, "digitalclock"), (24, "showdesktop"))) + """[Containments][2][Applets][5][Configuration][General]
launchers=applications:org.kde.konsole.desktop,preferred://filemanager
"""


def heard(v: Edge) -> dict[str, tuple[str, str, str, str]]:
    """Name -> kind, description, "on", "gray" of whatever the desktop shows now."""
    said = v.answer("python3 -W ignore ~/lab-reader.py", 60)
    return {x[1]: (x[0], *x[2:5]) for x in (line.split("|") for line in said.splitlines()) if len(x) == 5}


def press(v: Edge, name: str, *value: float) -> bool:
    done = v.answer(f"python3 -W ignore ~/lab-reader.py {shlex.quote(name)} {' '.join(map(str, value))}", 60) == "True"
    wait(2)
    return done


def the_status_panel(v: Edge) -> None:
    """Every page of it, and that a press does what the line says."""
    v.click(1700, 1046)
    wait(3)
    v.picture("look-13-status")
    now = heard(v)
    lines = "Audio Volume", "Sound", "Network", "Do Not Disturb", "Dark Mode"
    v.r.check(all(x in now for x in lines), "a click on the signs in the bar opens the status panel: " + "; ".join(f"{k} {' '.join(filter(None, x))}" for k, x in now.items() if x[0] in ("slider", "check box") or k in lines))
    press(v, "Audio Volume", 40)
    louder = v.answer("wpctl get-volume @DEFAULT_AUDIO_SINK@")
    v.r.check(bool(re.fullmatch(r"Volume: 0\.(39|40|41)", louder)), f"the volume is what the slider says: {louder}")
    quiet = "busctl --user get-property org.freedesktop.Notifications /org/freedesktop/Notifications org.freedesktop.Notifications Inhibited"
    said = []
    for _ in range(2):
        press(v, "Do Not Disturb")
        said += [heard(v).get("Do Not Disturb", ("",) * 4)[2], v.answer(quiet)]
    v.r.check(said == ["on", "b true", "", "b false"], f"Do Not Disturb goes on and off: {said}")
    for name, inside in (("Sound", "Line Out|Output|Speakers|Audio"), ("Network", "Wired|Ethernet|Settings")):
        there = press(v, name)
        now = heard(v)
        v.picture(f"look-13-status-{name.lower()}")
        v.r.check(there and "Settings" in now and "Dark Mode" not in now and any(re.search(inside, x) for x in now), f"the page {name}: " + "; ".join(k for k, x in now.items() if x[0] in ("button", "check box", "slider"))[-300:])
        press(v, "Back")
        v.r.check("Dark Mode" in heard(v), "and back")
    scheme = "kreadconfig6 --file kdeglobals --group General --key ColorScheme; grep -h ^ColorScheme= ~/.config/kdedefaults/kdeglobals | tail -1"
    for wanted, state in (("TGOSLight", ""), ("TGOSDark", "on")):
        press(v, "Dark Mode")
        wait(6)
        now = heard(v).get("Dark Mode", ("",) * 4)[2]
        v.r.check(wanted in v.answer(scheme) and now == state, f"a press on Dark Mode gives {wanted}, and the switch stands {now or 'off'}")
        v.picture(f"look-13-status-{wanted[4:].lower()}")
    keys(v, 0.1, "esc")
    wait(2)
    v.r.check("Dark Mode" not in heard(v), "Escape closes the panel")


WELCOMED = "mkdir -p ~/.local/state/tgos; echo done > ~/.local/state/tgos/welcome"      # the welcome of the first sign-in has been there, so its window doesn't cover what is to be seen


def to_look_at(v: Edge, *more: str) -> tuple[str, Monitor]:
    """The PC starts again with a screen and sound. The account has two games, and KWin draws the glass and the movement of windows, which it leaves out without a graphics card. MORE goes into the
    surroundings of its session."""
    session = "\\n".join(("KWIN_COMPOSE=O2", "KWIN_EFFECTS_FORCE_ANIMATIONS=1", "QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1", *more))
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          f"{WELCOMED}; mkdir -p ~/.config/environment.d; printf '{session}\\n' > ~/.config/environment.d/lab.conf; kwriteconfig6 --file kwinrc --group Plugins --key blurEnabled true; "
          f"echo {base64.b64encode(SCREEN_READER.encode()).decode()} | base64 -d > ~/lab-reader.py; mkdir -p ~/.local/share/Steam/steamapps/common/Portal ~/.local/share/Steam/steamapps/common/Hades; "
          + "".join(f"echo {A_GAME % (app, name, 1797000000 + app // 10, name)} > ~/.local/share/Steam/steamapps/appmanifest_{app}.acf; " for app, name in ((400, "Portal"), (1145360, "Hades"))))
    v.off()
    screen_and_sound = f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE} -audiodev none,id=snd -device usb-audio,audiodev=snd"
    v.start(screen_and_sound)
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(1920, 1080)
    return screen_and_sound, monitor


@case("D-415 D-510", 20)
def a_first_look_at_a_build(v: Edge):
    """The least that a new developer build shows before it goes on a PC that somebody uses: a sign-in with a password, the bar and the start menu, Files, the window for opening a file, Settings, System Updater, the
    console mode and back, and the desktop locked and opened three times. Nothing of it crashes. The pictures are for eyes."""
    to_look_at(v)
    wait(20)
    v.picture("first-1-login")
    log_in(v)
    v.r.check(len(before := desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(25)
    v.picture("first-2-desktop")
    bar = v.answer(THE_BAR)
    v.r.check(bar == BAR, f"the bar: {bar}")
    keys(v, 0.1, "meta_l")
    wait(5)
    v.picture("first-3-start-menu")
    now = heard(v)
    v.r.check(all(x in now for x in ("Files", "Settings", "All apps", "Power")), "the start menu: " + ", ".join(k for k, x in now.items() if x[0] == "button")[:300])
    keys(v, 0.1, "esc")
    v.out("systemd-run --user -q --collect --unit=lab-files dolphin")
    wait(12)
    v.picture("first-4-files")
    v.r.check(v.yes("pgrep -x dolphin"), "Files is open")
    v.out("systemctl --user stop lab-files; systemd-run --user -q --collect --unit=lab-open kdialog --getopenfilename ~")
    wait(8)
    v.picture("first-5-open-a-file")
    v.r.check(v.yes("pgrep -x kdialog"), "the window for opening a file is there")
    v.out("systemctl --user stop lab-open; systemd-run --user -q --collect --unit=lab-settings systemsettings kcm_about-distro")
    wait(15)
    v.picture("first-5-settings")
    v.r.check(v.yes("pgrep -x systemsettings"), "Settings is open")
    v.out("systemctl --user stop lab-settings; systemd-run --user -q --collect --unit=lab-updater bazzite-updater")
    wait(25)
    v.picture("first-5-updater")
    v.r.check(v.yes("systemctl --user is-active --quiet lab-updater"), "System Updater is open")
    took = v.answer("s=$(date +%s); systemctl --user stop lab-updater; echo $(($(date +%s) - s))")
    v.r.check(took.isdigit() and int(took) < 8 * SLOWER, f"and it ends when the system asks it to, as at a restart (KI-654): {took} s")
    v.out("systemd-run --user -q --collect --unit=lab-console tgos-console")
    wait(15)
    v.picture("first-6-console-mode")
    v.r.check(v.answer(ITS_UNIT) == "active" and not v.answer(THE_DESKTOP), "the console mode is open, in place of the desktop")
    keys(v, 0.1, "alt", "f4")
    wait(3)
    v.picture("first-7-question")
    keys(v, 0.1, "right")
    keys(v, 0.1, "ret")
    wait(12)
    v.picture("first-7-back")
    v.r.check(v.answer(ITS_UNIT) != "active" and len(before := v.answer(THE_DESKTOP).split()) == 1, f"Alt+F4 leads out of it, and the desktop is back: {before}")
    opened = 0
    for n in range(3):
        page = locked(v)
        wait(3)
        v.picture(f"first-8-lock-{n}")
        typed(v, PASSWORD)
        opened += page == OURS and unlocks(v)
    v.r.check(opened == 3, f"the desktop was locked and opened {opened} times of 3")
    v.picture("first-9-after-the-lock")
    v.r.check(desktops_of(v, "tgos") == before, "and it is the same desktop")
    v.r.say(v.answer(WHAT_THE_DESKTOP_SAID))
    v.r.say(v.answer("systemctl --user --failed --no-legend; journalctl --user -b --no-pager -o cat | grep -E 'qml|QML' | sort | uniq -c | sort -rn | head -40 | cut -c1-260"))
    crashed = v.answer("sudo coredumpctl -q --no-pager list 2>/dev/null | wc -l")
    v.r.check(crashed == "0", f"nothing has crashed: {crashed}")
    v.verdict()


@case("D-419", 35)
def the_look_answers_at_once(v: Edge):
    """Every press on the desktop is answered at once and nothing hitches while it moves: bench/uiperf.py presses through a keyboard and a pointer of the kernel's, fifteen times each, and KWin's own log says when each
    picture reached the screen (docs/interface-performance.md). Then what the desktop costs while nobody touches it. The processor draws here, so this finds what waits for something, not how smooth a real PC is."""
    to_look_at(v, "KWIN_LOG_PERFORMANCE_DATA=1")
    wait(20)
    log_in(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(60)
    v.out("kwriteconfig6 --notify --file kdeglobals --group KDE --key CursorBlinkRate 0; sudo modprobe uinput")
    put(v, "uiperf.py", (REPO / "bench/uiperf.py").read_bytes())
    idle = v.answer(f"sudo python3 -I {SHORT}/uiperf.py cost")
    v.r.say(f"nobody touches it: {idle}")
    v.out("systemd-run --user -q --collect --unit=lab-files dolphin /usr")
    wait(15)
    answers_at_once(v, "desktop")
    said = v.answer(f"systemd-run --user -q --collect --wait --pipe python3 -I {SHORT}/uiperf.py alone --frames ~ 2>&1; true", 180).splitlines()
    left = json.loads(next((x for x in said if x.startswith("{")), "{}"))
    v.r.check(left.get("ok") is True, f"a game over the whole screen is left alone (KI-724): {left or said}")
    costs = json.loads(idle)["programs"]
    v.r.check(set(costs) == {"plasmashell", "kwin_wayland"} and all(x["work_percent"] < 5 for x in costs.values()), f"a desktop that nobody touches hardly works: {costs}")
    v.verdict()


def answers_at_once(v: Edge, part: str) -> None:
    """The steps of bench/ui/PART.json, fifteen times each."""
    for file in "uiperf.py", f"ui/{part}.json":
        put(v, Path(file).name, (REPO / "bench" / file).read_bytes())
    v.picture("speed-1-before")
    said = v.answer(f"python3 -I {SHORT}/uiperf.py run {SHORT}/{part}.json --frames ~ --runs 15 --out {SHORT}/speed.json 2>&1", 1500)
    v.picture("speed-2-after")
    v.r.say(said)
    found = json.loads(v.answer(f"cat {SHORT}/speed.json") or '{"steps": []}')
    v.r.check(len(found["steps"]) == len(json.loads((REPO / f"bench/ui/{part}.json").read_text())["steps"]), "every step was measured")
    for step in found["steps"]:
        v.r.check(step["ok"], f"{step['step']}: " + ", ".join(f"{k} {step[k]}" for k in ("first_ms", "gap_ms", "done_ms", "frames", "left_out", "unanswered", "over", "pictures_of_the_worst") if k in step))


WHAT_THE_DESKTOP_SAID = ("sudo coredumpctl -q --no-pager list 2>/dev/null; loginctl list-sessions --no-legend; sudo journalctl -b --no-pager -o short-precise --no-hostname | grep -vE 'audit|sshd|sudo|verity' | "
                         "grep -iE 'plasma|kwin|ksmserver|startplasma|ogind|pam_unix|drm|crash|dumped|segfault|Main process exited|Failed with result' | tail -n 150 | cut -c1-280")


def signs_in_at_once(v: Edge, screens: int, starts: int, cards: int = 1) -> None:
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf")
    sockets = [v.dir / f"run/vnc{n or ''}.sock" for n in range(screens)]
    more = f"-global virtio-vga.max_outputs={screens} " + " ".join(f"-vnc unix:{s},display=screen,head={n}" for n, s in enumerate(sockets)) if screens > 1 else ""
    if cards == 2:
        sockets = [v.dir / "run/vnc.sock", v.dir / "run/vnc1.sock"]
        more = f"-vnc unix:{sockets[0]},display=screen -device virtio-gpu-pci,id=lab-second -vnc unix:{sockets[1]},display=lab-second"
    took = []
    for n in range(1, starts + 1):
        v.off()
        v.start(more, wait=cards == 1)
        monitors = [Monitor(s) for s in sockets] if more else []
        for i, m in enumerate(monitors):
            if cards == 2 and i == n % 2:
                m.pull()                                      # before the system looks: no monitor on this card
            else:
                m.size(1920, 1080)
        if cards == 2:
            v.up()
            seen = v.answer("for x in /sys/class/drm/card*-Virtual-*/status; do echo \"$(basename $(dirname $x)) $(cat $x)\"; done; ls /dev/dri | xargs").splitlines()
            v.r.check(len(seen) == 3 and sum(x.endswith(" connected") for x in seen) == 1, f"start {n}: two graphics cards and one monitor: {'; '.join(seen)}")
        there = v.ssh("for i in $(seq 360); do pgrep -u plasmalogin -f plasma-login-greeter >/dev/null && exit 0; sleep 0.5; done; exit 1")[0] == 0
        v.r.check(there, f"start {n}: the login screen is there")
        for tries in range(1, 6):
            type_the_password(v)
            taken = v.answer("for i in $(seq 10); do n=$(sudo journalctl -b --no-pager -o short | grep -c 'plasmalogin.*session opened for user tgos\\b'); [ \"$n\" -gt 0 ] && break; sleep 2; done; echo $n") != "0"
            if taken:
                break
            v.picture(f"at-once-{screens}-{n}-lost-{tries}")
        took.append(tries if taken else "never")
        stays = taken and len(first := desktops_of(v, "tgos")) == 1 and (wait(20) or desktops_of(v, "tgos") == first)
        v.r.check(stays, f"start {n}: the desktop is open and stays; the password was typed {tries} time(s)")
        v.picture(f"at-once-{screens}-{n}-desktop")
        if not stays:
            v.r.say(v.out(WHAT_THE_DESKTOP_SAID))
    v.r.say(f"typed until it was taken, start by start: {took}")
    v.verdict()


@case("KI-611", 15)
def a_password_typed_at_once(v: Edge):
    """KI-611: a password that is typed as soon as the login screen is there can be lost. Four starts, and each time it is typed at once and then, while nobody is signed in, again, five times at most.
    How often it took is in the log; the case fails when a person who types it again doesn't get to the desktop, or when the desktop ends by itself."""
    signs_in_at_once(v, 1, int(os.environ.get("LAB_STARTS", 4)))


@case("KI-611", 30)
def a_password_typed_at_once_with_two_monitors(v: Edge):
    """The same with two monitors and eight starts of a PC that was off: in some of such starts a desktop ended right after the password was taken."""
    signs_in_at_once(v, 2, 8)


@case("KI-611", 30)
def a_password_typed_at_once_with_two_graphics_cards(v: Edge):
    """The same on a PC with two graphics cards and one monitor, as a processor with its own graphics beside a card gives it. The monitor hangs on the first card in every other start, else on the second."""
    signs_in_at_once(v, 1, 8, cards=2)


def keep(v: Edge, name: str, shot: tuple[int, int, bytes]) -> None:
    """The very picture that was judged."""
    wide, high, data = shot
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = b"".join(b"\0" + data[3 * wide * y:3 * wide * (y + 1)] for y in range(high))
    folder = OUT / "pictures"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{name}.png").write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", wide, high, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 1)) + chunk(b"IEND", b""))
    v.r.say(f"picture: {name}.png")


class Starting:
    """What stands on the screen from one moment to another, looked at four times a second, as the pictures of packaging/look/draw/boot.py say it has to look."""

    def __init__(self, v: Edge):
        sys.path.insert(0, str(REPO / "packaging/look/draw"))
        spec = importlib.util.spec_from_file_location("boot", REPO / "packaging/look/draw/boot.py")
        self.boot = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.boot)
        self.v, self.seen, self.since, self.kept, self.judged = v, [], time.time(), 0, ("", None)
        size, pixel = self.boot.SHIELD, self.boot.shield()
        self.shield = [[tuple(round(c * p[3]) for c in p[:3]) for p in (pixel(x, y) for x in range(size))] for y in range(size)]
        if sum(max(p) for row in self.shield for p in row) < 60 * size * size:
            raise Failed("the shield that boot.py draws is too dark to be found on a screen, and to be seen")
        self.ring = self.boot.color("focus")[:3]

    def what(self) -> tuple[str, tuple[int, int, bytes]]:
        """black (nothing, or a text cursor or a mouse pointer at most), off (the PC sends no picture, and QEMU says so in one line of its own), start (the shield and nothing written), words (the shield with something below it), question (the field), text (the few colors of a text screen),
        or other; and the picture."""
        shot = self.v.screen()
        if shot != self.judged[1]:
            self.judged = self.kind(shot), shot
        return self.judged

    def kind(self, shot: tuple[int, int, bytes]) -> str:
        wide, high, data = shot
        point = lambda x, y: data[3 * (wide * y + x):3 * (wide * y + x) + 3]
        if not any(data):
            return "black"
        size, b = self.boot.SHIELD, self.boot
        left, top = (wide - size) // 2, (high - size) // 2
        off = sum(max(abs(a - c) for a, c in zip(point(left + x, top + y), self.shield[y][x])) for y in range(0, size, 3) for x in range(0, size, 3)) / (size / 3) ** 2
        if off > 6 or any(data[:3 * wide * (top - 1)]):
            if len(set(zip(data[::3 * 101], data[1::3 * 101], data[2::3 * 101]))) > 6:
                return "other"
            colors = collections.Counter(zip(data[::3], data[1::3], data[2::3]))
            if wide * high - colors[0, 0, 0] < 400:
                return "black"
            if len(colors) == 2 and not any(data[:3 * wide * (high // 2 - 16)]) and not any(data[3 * wide * (high // 2 + 16):]):
                return "off"
            return "other" if len(colors) > 6 else "text"
        middle = high // 2 + b.FIELD_BELOW + b.HIGH // 2
        if all(max(abs(a - c) for a, c in zip(point(x, middle), self.ring)) < 12 for x in (wide // 2 - b.FIELD // 2, wide // 2 + b.FIELD // 2 - 1)):
            return "question"
        return "words" if any(data[3 * wide * (high // 2 + b.BELOW + b.THICK + 1):]) else "start"

    def lit(self, shot: tuple[int, int, bytes], left: int, top: int, right: int, bottom: int) -> bytes:
        """The points of a part of the picture, counted from the middle of the screen; empty when nothing in it can be seen."""
        wide, high, data = shot
        part = b"".join(data[3 * (wide * y + wide // 2 + left):3 * (wide * y + wide // 2 + right)] for y in range(high // 2 + top, high // 2 + bottom))
        return part if any(value > 24 for value in part) else b""

    def keep(self, name: str, shot: tuple[int, int, bytes]) -> None:
        keep(self.v, name, shot)

    def until(self, end, seconds: float, name: str) -> str:
        """Looks until END says so of a kind of picture. Keeps one picture of each new kind, and after a shield the last one with it and up to eight that follow: the change to the sign-in page."""
        last, before, shield, more, limit = "", b"", None, 0, time.time() + seconds * SLOWER
        self.seen, self.since, self.kept, self.lines = [], time.time(), 0, []
        while time.time() < limit:
            try:
                kind, shot = self.what()
            except (OSError, Failed, ValueError):           # the VM's screen changes its size, or QEMU starts again
                kind, shot = "no picture", None
            if kind != last:
                self.seen.append((time.time() - self.since, kind))
            if shot:
                changed, before = shot[2] != before, shot[2]
                if kind == "start":
                    shield, more = shot, 8
                    self.lines.append(self.lit(shot, -self.boot.LINE // 2, self.boot.BELOW, self.boot.LINE // 2, self.boot.BELOW + self.boot.THICK))
                elif shield and self.kept < 24:
                    self.keep(f"{name}-{self.kept:02}-start-the-last", shield)
                    self.kept, shield = self.kept + 1, None
                if (kind != last and kind != "black" or kind != "start" and more and changed) and self.kept < 24:
                    self.keep(f"{name}-{self.kept:02}-{kind}", shot)
                    self.kept, more = self.kept + 1, more - (kind != "start")
            last, self.shown = kind, before if shot else b""
            if end(kind):
                break
            time.sleep(0.25 * min(1, SLOWER))
        self.v.r.say(f"{name}: " + ", ".join(f"{kind} at {at:.1f} s" for at, kind in self.seen))
        return last

    def kinds(self) -> list[str]:
        return [kind for _, kind in self.seen]

    def to_the_sign_in_page(self, name: str, seconds: float) -> bool:
        """Looks until the program of the sign-in page runs and its picture has stood still for two seconds. The system is asked beside the looking, which does not wait for the answer."""
        v, says, still = self.v, [], [b"", 0.]
        rows = lambda a, b: sum(a[n:n + 3 * 1280] != b[n:n + 3 * 1280] for n in range(0, len(a), 3 * 1280)) if len(a) == len(b) else len(a)

        def asks():
            while not says:
                if v.ssh("pgrep -f plasma-login-greeter >/dev/null && systemctl is-active plasmalogin.service", 15)[1].split()[-1:] == ["active"]:
                    says.append(True)
                time.sleep(2 * min(1, SLOWER))
        asking = threading.Thread(target=asks, daemon=True)
        asking.start()

        def end(kind: str) -> bool:
            if still[0] is not self.shown and (not still[0] or rows(still[0], self.shown) > 60):       # a cursor that blinks in a field is no change
                still[:] = [self.shown, time.time()]
            return bool(says) and time.time() - still[1] > 2 and kind not in ("black", "off", "text", "no picture")
        there = self.until(end, seconds, name)
        says.append(False)
        return says[0] and there not in ("", "black", "off", "text", "no picture")

    def judge(self, name: str, asked: bool) -> None:
        """Every look between the first shield (or, with ASKED, the answer to the question) and the end of Plymouth has to be the picture; after that, until the sign-in page is there, the screen is dark
        for a moment. The PC's own clock says when its kernel started and when Plymouth was told to end."""
        v = self.v
        now, up = time.time(), v.answer("cut -d' ' -f1 /proc/uptime; systemctl show -P ExecMainStartTimestampMonotonic plymouth-quit.service").split()
        if len(up) != 2 or not up[1].isdigit() or up[1] == "0":
            raise Failed(f"no time of Plymouth's end: {up}")
        begun = now - float(up[0]) - self.since                    # all times from here in seconds since the first look
        ended = begun + int(up[1]) / 1e6
        spans = [(kind, at, till) for (at, kind), (till, _) in zip(self.seen, [*self.seen[1:], (now - self.since, "")])]
        first = next((at for kind, at, _ in spans if kind == "start" and at >= begun - 1), None)
        v.r.check(first is not None and first < ended, f"{name}: the shield stands there before Plymouth ends ({'never' if first is None else f'{first:.1f} s'}, the end at {ended:.1f} s)")
        if first is None:
            return
        lines = [line for line in self.lines if line]
        v.r.check(len(lines) > 0.7 * len(self.lines) and len(set(lines)) > 1, f"{name}: the line stands below the shield in {len(lines)} of {len(self.lines)} looks, and it moves: {len(set(lines))} different ones")
        if not asked:
            v.r.check(first - begun < 20 * SLOWER, f"{name}: the first shield came {first - begun:.1f} s after the kernel's start; until then: "
                      + (", ".join(f"{kind} for {till - max(at, begun):.1f} s" for kind, at, till in spans if at < first and till > begun) or "nothing"))
        within = lambda kinds, a, b: sum(min(till, b) - max(at, a) for kind, at, till in spans if kind in kinds and till > a and at < b)
        wrong = {kind: round(t, 1) for kind in ("text", "other", "words") if (t := within([kind], first, ended - 1)) > 0}
        v.r.check(not wrong, f"{name}: from the first shield until Plymouth ends nothing else is on the screen: {wrong or 'nothing'}")
        dark = within(["black", "off", "no picture"], first, ended - 1)
        v.r.check(dark < 3 * SLOWER, f"{name}: in that time the screen is dark for {dark:.1f} s, less than 3")
        text = within(["text"], ended - 1, now)
        gap = within(["black", "off"], ended - 1, now)
        v.r.check(text < 1, f"{name}: between the picture and the sign-in page text is on the screen for {text:.1f} s, less than 1")
        v.r.check(gap < 20 * SLOWER, f"{name}: between the picture and the sign-in page the screen is dark for {gap:.1f} s, less than 20")


@case("D-525", 30)
def the_picture_of_the_start(v: Edge):
    """From the kernel's start to the sign-in page there is one picture: black, the shield in the middle, a line that moves. A second disk, encrypted, asks for its password in the same picture; a wrong password
    asks again, and Caps Lock is said. Switching off shows the shield too. The start proof is accepted with all of it, and the program that draws it takes little of the processor.
    The lab's disk names a serial console on the kernel's line, with which Plymouth shows text; an installed PC does not, so the words are taken off first."""
    passphrase, name = "1357924680", v.dir / "edge-secret.qcow2"
    disk, device = "/dev/disk/by-id/virtio-labsecret", f"-drive file={name},if=none,id=secret,format=qcow2 -device virtio-blk-pci,drive=secret,serial=labsecret"
    run("qemu-img", "create", "-q", "-f", "qcow2", name, "1G", check=True)
    screen = Starting(v)
    kargs = lambda what: v.out(f"for i in $(seq 60); do said=$(sudo rpm-ostree kargs {what} 2>&1); case $said in *'ransaction in progress'*) sleep 5;; *) break;; esac; done; echo \"$said\" | tail -2")

    def types(text: str) -> None:
        for key in (*text, "ret"):
            v.qmp("send-key", keys=[{"type": "qcode", "data": key}])
            time.sleep(0.2 * min(1, SLOWER))

    v.r.check(v.answer("grep ^Theme= /usr/share/plymouth/plymouthd.defaults") == "Theme=tgos", "the picture of the start is TGOS's own")
    letters = v.answer("sudo lsinitrd /usr/lib/modules/$(uname -r)/initramfs.img 2>/dev/null | grep -E 'share/(fonts|plymouth/themes)/'", 600)
    v.r.check(bool(re.search(r"fonts/Plymouth.ttf -> \S*adwaita-sans-fonts/AdwaitaSans-Regular.ttf", letters)) and "themes/tgos/tgos.plymouth" in letters and "themes/spinner" not in letters,
              "the initramfs has TGOS's picture, and Plymouth's letters there are Adwaita Sans")
    v.out("sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8")
    v.r.say(f"the console= words go: {kargs('--delete-if-present=console=tty0 --delete-if-present=console=ttyS0')}")
    v.restart()
    v.r.check("console=" not in v.answer("cat /proc/cmdline"), "the kernel's line names no console, as on an installed PC")

    old = v.out(BOOT_ID)
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    screen.until(lambda kind: re.search("BdsDxe: starting|Booting `", v.console(400)), 120, "1-stopping")
    v.r.check("start" in screen.kinds(), "a PC that restarts shows the shield")
    v.r.check(screen.to_the_sign_in_page("2-start", 300), "the sign-in page comes")
    v.another_start(old)
    screen.judge("the start", False)
    v.verdict()
    used = v.answer("systemctl show -P CPUUsageNSec plymouth-start.service")
    seconds = int(used) / 1e9 if used.isdigit() else -1
    v.r.check(0.01 * min(1, SLOWER) < seconds < 3 * max(1, SLOWER), f"the program that draws it took less than 3 seconds of the processor, and more than nothing: {used}")

    v.off()
    v.start(device)
    said = v.out(f"printf %s {passphrase} | sudo cryptsetup luksFormat -q --type luks2 --pbkdf pbkdf2 --pbkdf-force-iterations 1000 {disk} - && sudo cryptsetup luksUUID {disk}").split()
    if not said or not re.fullmatch("[0-9a-f-]{36}", said[-1]):
        raise Failed(f"no encrypted disk: {said}")
    v.r.say(f"kernel's line: {kargs(f'--append=rd.luks.uuid=luks-{said[-1]}')}")
    old = v.out(BOOT_ID)
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    v.r.check(screen.until(lambda kind: kind == "question", 300, "3-question") == "question", "the disk's question stands in the same picture: the shield, and the field in the place of the line")
    wait(3)
    empty = screen.what()[1]
    wide, high, data = empty
    screen.keep("4-question-empty", empty)
    b = screen.boot
    parts = {"the lock in the field": (-b.FIELD // 2 + 6, b.FIELD_BELOW + 6, -b.FIELD // 2 + 30, b.FIELD_BELOW + b.HIGH - 6), "the question's words": (-b.FIELD // 2, b.FIELD_BELOW + b.HIGH + 10, b.FIELD // 2, b.FIELD_BELOW + b.HIGH + 38),
             "the keyboard's layout": (-b.FIELD // 2, b.FIELD_BELOW + b.HIGH + 44, b.FIELD // 2, b.FIELD_BELOW + b.HIGH + 66)}
    missing = [name for name, place in parts.items() if not screen.lit(empty, *place)]
    v.r.check(not missing, f"the lock, the question's words and the name of the keyboard's layout can be seen; missing: {missing or 'nothing'}")
    for key in "2468":
        v.qmp("send-key", keys=[{"type": "qcode", "data": key}])
        time.sleep(0.3 * min(1, SLOWER))
    wait(1)
    typed = screen.what()[1]
    v.r.check(typed[2] != data, "each letter typed is a dot in the field")
    keys(v, 0.1, "caps_lock")
    wait(1)
    locked = screen.what()[1]
    screen.keep("4-question-caps-lock", locked)
    places = [(n // 3 % wide, n // 3 // wide) for n in range(0, len(data), 3) if locked[2][n:n + 3] != typed[2][n:n + 3]] if len(locked[2]) == len(typed[2]) else []
    v.r.check(len(places) > 50 and all(x > wide // 2 and y > high // 2 + screen.boot.FIELD_BELOW + screen.boot.HIGH for x, y in places), f"Caps Lock is said below the field, right of the layout's name ({len(places)} points)")
    keys(v, 0.1, "caps_lock")
    wait(1)
    v.r.check(screen.what()[1] == typed, "and no longer when it is off again")
    types("")
    for _ in range(30):
        wait(1)
        if screen.what()[1] == empty:
            break
    again = screen.what()[1]
    v.r.check(again == empty, "a wrong password asks again, with an empty field")
    screen.keep("4-question-after-a-wrong-one", again)
    types(passphrase)
    v.r.check(screen.to_the_sign_in_page("5-after-the-question", 300), "the sign-in page comes after the right password")
    v.another_start(old)
    screen.judge("after the question", True)
    v.r.check("crypt" in v.out(f"lsblk -nro TYPE {disk}").split(), "the password opened the disk")
    v.verdict()

    v.ssh("sudo systemctl poweroff", 60)
    screen.until(lambda kind: not v.running(), 120, "6-off")
    v.r.check("start" in screen.kinds(), f"a PC that switches off shows the shield: {screen.kinds()}")


@case("D-415", 40)
def the_look_on_the_desktop(v: Edge):
    """TGOS's own look as a person meets it: the login screen, the picture while the desktop loads, the floating bar, the start menu with its games, its search and its keyboard, the status panel and what
    its switches do, windows beside and over the bar, light and dark, a message, the lock screen and the screen for shutting down, and the bar on four sizes of screen. Then the same with an account that has
    KDE's own panel. The pictures are for eyes; the checks are for what a picture does not show. KWin draws with the processor here, and by itself it leaves the glass and the movement of windows out in a PC without a graphics card."""
    screen_and_sound, monitor = to_look_at(v)
    wait(20)
    v.picture("look-01-login")
    log_in(v)
    for i in range(6):
        v.picture(f"look-02-loading-{i}")
        time.sleep(1.5)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(30)
    v.picture("look-03-desktop")
    v.r.check(v.answer("qdbus-qt6 org.kde.KWin /Effects org.kde.kwin.Effects.isEffectLoaded blur") == "true", "the glass is there: KWin blurs what is behind the bar")
    loaded = v.answer("busctl --user --json=short get-property org.kde.KWin /Effects org.kde.kwin.Effects loadedEffects")
    still = [x for x in ("scale", "squash", "maximize", "slidingpopups", "fadingpopups") if f'"{x}"' not in loaded]
    v.r.check(not still, "windows and pop-ups move when they open, close and grow" + (f", but not by {', '.join(still)}" if still else ""))
    bar = v.answer(THE_BAR)
    v.r.check(bar == BAR, f"one floating bar in the order of the design: {bar}")
    settings = v.answer("for x in 'General ColorScheme' 'Icons Theme' 'KDE LookAndFeelPackage' 'General font'; do set -- $x; XDG_CONFIG_DIRS=$HOME/.config/kdedefaults:/etc/xdg kreadconfig6 --file kdeglobals --group $1 --key $2; done; "
                        "XDG_CONFIG_DIRS=$HOME/.config/kdedefaults:/etc/xdg kreadconfig6 --file plasmarc --group Theme --key name")
    v.r.check(settings.splitlines()[:3] + settings.splitlines()[4:] == ["TGOSDark", "TGOS-Dark", LOOKS[0], "tgos"] and "Adwaita Sans" in settings, "the account has the look's settings: " + " | ".join(settings.splitlines()))
    keys(v, 0.1, "meta_l")
    wait(5)
    v.picture("look-04-start-menu")
    now = heard(v)
    shown = [x for x in now if x in ("Hades", "Portal")]
    v.r.check(shown == ["Hades", "Portal"], f"the start menu shows the games that were played last: {shown}")
    v.r.check(all(x in now for x in ("Files", "Settings", "All apps", "Power")), "and the pinned programs, all apps and the way to switch off: " + ", ".join(k for k, x in now.items() if x[0] == "button"))
    press(v, "All apps")
    now = heard(v)
    v.picture("look-04-start-menu-all-apps")
    v.r.check("Pinned" in now and "Archives" in now, "every program is in the list of all apps: " + ", ".join(k for k, x in now.items() if x[0] == "button")[-300:])
    press(v, "Pinned")
    keys(v, 0.1, "down")
    wait(2)
    v.picture("look-04-start-menu-keyboard")
    for letter in "konsole":
        keys(v, 0.05, letter)
    wait(3)
    v.picture("look-04-start-menu-search")
    keys(v, 0.1, "ret")
    wait(8)
    v.r.check(v.yes("pgrep -x konsole"), "a program can be found and opened with the keyboard alone")
    v.picture("look-04-terminal")
    keys(v, 0.1, "meta_l")
    wait(2)
    for key in (*"archives", "ret"):                                  # QEMU presses one after the other, each for a tenth of a second: nobody waits for the list
        v.qmp("send-key", keys=[{"type": "qcode", "data": key}])
    wait(8)
    v.r.check(v.yes("pgrep -x ark"), "a fast typist gets the program of that name, too")
    v.out("pkill -x ark")
    the_status_panel(v)
    v.out("pkill -x konsole; systemd-run --user -q --collect --unit=lab-files dolphin; sleep 3; systemd-run --user -q --collect --unit=lab-more-files dolphin --new-window; sleep 3; systemd-run --user -q --collect --unit=lab-page tgos-dashboard")
    wait(20)
    v.picture("look-05-windows")
    v.out("systemctl --user stop lab-page; systemd-run --user -q --collect --unit=lab-settings systemsettings")
    wait(15)
    v.picture("look-05-settings")
    v.out("systemctl --user stop lab-settings")
    wait(3)
    keys(v, 0.1, "meta_l", "pgup")
    wait(4)
    v.picture("look-06-maximized")
    keys(v, 0.1, "meta_l", "pgup")
    choose = "systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a "                    # it needs the desktop's surroundings, which a shell over the network does not have
    v.out(f"{choose}{LOOKS[1]}; notify-send -a TGOS -i org.tgos.Dashboard -t 60000 'An update is ready' 'It is used at the next restart.'")
    wait(8)
    v.picture("look-07-light")
    v.r.check("TGOSLight" in v.answer("kreadconfig6 --file kdeglobals --group General --key ColorScheme; cat ~/.config/kdedefaults/kdeglobals"), "light is chosen")
    v.r.check(v.answer(THE_BAR) == bar, "the bar is the same in light")
    v.out(SHELL + "activateLauncherMenu")
    wait(4)
    v.picture("look-08-light-menu")
    keys(v, 0.1, "esc")
    v.out(f"{choose}{LOOKS[0]}; systemctl --user stop lab-files lab-more-files")
    wait(5)
    for width, height in SIZES:
        monitor.size(width, height)
        wait(10)
        v.picture(f"look-09-{width}x{height}")
        wide, high, _ = v.screen()
        v.r.check((wide, high) == (width, height) and v.answer(THE_BAR) == bar, f"the bar is on a screen of {width}x{height} points: {wide}x{high}")
    monitor.size(1920, 1080)
    wait(5)
    v.out("qdbus-qt6 org.kde.LogoutPrompt /LogoutPrompt org.kde.LogoutPrompt.promptAll")
    wait(6)
    v.picture("look-10-shut-down")
    keys(v, 0.1, "esc")
    wait(2)
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(5)
    v.picture("look-11-locked")
    keys(v, 0.1, "shift")
    wait(4)
    v.picture("look-12-locked-password")
    said = v.answer("journalctl --user -b --no-pager -o cat -t plasmashell -t ksplashqml -t kscreenlocker_greet -t kwin_wayland | grep -iE 'tgos|kickoff|plasma.volume|splash|svg|theme' | sort | uniq -c | sort -rn | head -40")
    v.r.check(not re.search(r"(?i)(tgos|kickoff|plasma.volume).*(error|fail|invalid|cannot|not found|unavailable|undefined|binding loop|unable)|(error|fail|invalid|cannot).*(tgos|kickoff|plasma.volume)", said), "the desktop has nothing to say against the look's files" + (f":\n{said}" if said else ""))
    fell = v.answer("systemctl --user show -p NRestarts --value plasma-plasmashell.service | grep -vx 0; coredumpctl -q --no-pager list 2>/dev/null")
    v.r.check(not fell, "no program of the desktop has crashed" + (f":\n{fell}" if fell else ""))
    keys(v, 0.1, "esc")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")

    v.off()
    v.start(screen_and_sound)
    v.out(f"cd ~/.config; rm -f plasmashellrc tgos/look-[0-9]*; echo {base64.b64encode(OLD_PANEL.encode()).decode()} | base64 -d > plasma-org.kde.plasma.desktop-appletsrc")
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(1920, 1080)
    wait(20)
    log_in(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "an account with KDE's own panel: the desktop is open")
    wait(20)
    v.picture("look-14-old-account")
    bar = v.answer(THE_BAR)
    v.r.check(bar == BAR, f"its panel is the floating bar: {bar}")
    pinned = v.answer("grep -c ^launchers=applications:org.kde.konsole.desktop,preferred://filemanager$ ~/.config/plasma-org.kde.plasma.desktop-appletsrc; ls ~/.config | grep -c before-tgos-look")
    v.r.check(pinned == "1\n1", f"what was pinned there stays, and the file as it was is kept: {' '.join(pinned.split())}")
    keys(v, 0.1, "meta_l")
    wait(4)
    for letter in "global theme":
        keys(v, 0.05, letter.replace(" ", "spc"))
    wait(4)
    found = heard(v)
    v.r.check("Global Theme" in found, "the start menu finds the page of the settings that the help page names: " + ", ".join(k for k, x in found.items() if x[0] == "button"))
    keys(v, 0.1, "ret")
    wait(15)
    v.picture("look-16-global-theme")
    v.out("pkill -x systemsettings")
    v.out(f"{choose}org.kde.breezedark.desktop --resetLayout")                                         # the page Global Theme of the settings does the same with "Desktop layout"
    wait(10)
    v.picture("look-16-kdes-own-desktop")
    other = v.answer(THE_BAR)
    v.r.check(other != BAR and "kickoff" in other, f"KDE's own desktop comes back when somebody chooses it: {other}")
    v.off()
    v.start(screen_and_sound)
    wait(20)
    log_in(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "with KDE's own desktop: the desktop is open after a restart")
    wait(15)
    v.r.check(v.answer(THE_BAR) == other, "and the look leaves it alone")
    v.out(f"{choose}{LOOKS[0]} --resetLayout")
    wait(10)
    v.picture("look-17-back-to-the-look")
    bar = v.answer(THE_BAR)
    v.r.check(bar == BAR, f"and TGOS's own desktop comes back the same way: {bar}")


OURS, KDES = "the page stands", "KDE's own page"             # what the frames of the look's pages write into the journal
FIRST_LANGUAGE = "sudo rm -f ~plasmalogin/.config/plasma-localerc"            # Plasma keeps the language of the first start there (KI-632)
SIGN_INS = "sudo pgrep -u plasmalogin -x plasma-login-gr | xargs"      # the process of the sign-in program
SIGN_IN, PARTS_OF_THE_PAGES = OPENS.format("plasmalogin", "plasma-login-greeter"), "/usr/lib64/qt6/qml/org/tgos/signin"
PEOPLE = ("Maximiliane-Alexandra Constanze von Hohenstein-Wittelsbach zu Bayern", "\u0639\u0628\u062f \u0627\u0644\u0631\u062d\u0645\u0646 \u0628\u0646 \u0645\u062d\u0645\u062f \u0627\u0644\u0623\u0646\u0635\u0627\u0631\u064a", "Ben", "Carla", "Dimitrios", "Eva", "Friedrich")


def typed(v: Edge, text: str) -> None:
    """A password and Return, faster than anybody types: QEMU presses one key after the other, about fifty in a second."""
    for key in (*text, "ret"):
        v.qmp("send-key", keys=[{"type": "qcode", "data": key}])
    time.sleep(1.5)


def writes_the_keys_down(v: Edge) -> None:
    v.out("sudo rm -f /run/lab-keys; sudo systemd-run -q --collect --unit=lab-keys sh -c 'for f in /dev/input/event*; do cat $f >>/run/lab-keys & done; wait'")


def keys_that_came(v: Edge) -> int:
    """How often the kernel of the VM saw a key go down or come up since writes_the_keys_down(). QEMU's keyboard holds about five keys for a VM that stands still, and drops the rest."""
    return sum(kind == 1 and value < 2 for *_, kind, _, value in struct.iter_unpack("qqHHi", base64.b64decode(v.answer("sudo base64 -w0 /run/lab-keys"))))


def pages_of(v: Edge, who: str, page: str) -> list[str]:
    """What the frame of this page has said in this start, once for each time that it came: whose page took the screen."""
    return v.answer(f"sudo journalctl -b --no-pager -o cat _UID=$(id -u {who}) | grep -F 'tgos-{page}: ' | sed 's/.*tgos-{page}: //'").splitlines()


def comes(v: Edge, who: str, page: str, before: int, seconds: int = 60) -> str:
    """Whose page it is, when one more has come than there were BEFORE."""
    for _ in range(seconds):
        if len(now := pages_of(v, who, page)) > before:
            return now[-1]
        wait(1)
    return "no page"


def sign_in_page(v: Edge, who: str = "tgos", how: str = "sudo systemctl start plasmalogin.service") -> str:
    """A new sign-in screen that has WHO in front, with nothing left of the last one. Nobody is signed in at the screen."""
    v.out("sudo systemctl stop plasmalogin.service; sudo systemctl stop user@$(id -u plasmalogin).service; sudo systemctl reset-failed plasmalogin.service; "
          f"printf '[Greeter]\nPreselectedUser={who}\n' | sudo tee /etc/plasmalogin.conf.d/91-lab-who.conf")
    before = len(pages_of(v, "plasmalogin", "sign-in"))
    v.out(how)
    page = comes(v, "plasmalogin", "sign-in", before)
    wait(6)
    return page


def signed_in(v: Edge, who: str = "tgos") -> bool:
    """WHO's desktop is at the screen, within a minute and a half."""
    for _ in range(45):
        if v.out("loginctl show-session $(loginctl show-seat seat0 -P ActiveSession) -P Name -P Class | xargs") == f"{who} user" and v.yes(f"pgrep -u {who} -x plasmashell >/dev/null"):
            wait(12)
            return True
        wait(2)
    return False


AS_THE_PERSON = "sudo -u {who} env XDG_RUNTIME_DIR=/run/user/$(id -u {who}) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u {who})/bus "


def signed_out(v: Edge, who: str = "tgos") -> None:
    v.out(AS_THE_PERSON.format(who=who) +
          f"qdbus-qt6 org.kde.Shutdown /Shutdown org.kde.Shutdown.logout; for i in $(seq 60); do pgrep -u {who} -x plasmashell >/dev/null || break; sleep 1; done; sleep 5")


def locked(v: Edge) -> str:
    """The desktop is locked, and whose page has come."""
    before = len(pages_of(v, "tgos", "lock"))
    v.out("sudo loginctl lock-sessions")
    return comes(v, "tgos", "lock", before)


def how_far(v: Edge, since: str = "") -> str:
    """For the record, when a password has opened nothing: do the programs between the keyboard and the page still work, and what has everybody said SINCE it was typed?"""
    noise = "audit|sshd|sudo|verity|New session|Session [0-9c]+ logged|Removed session|Lockdown|notify signal|dbus-broker"
    return v.out("ps -eo user:12,pid,stat,wchan:24,time,comm | grep -E 'plasma-keyb|kwin_wayl|kscreenlock|plasma-login|unix_chk'; "
                 f"sudo journalctl -b --no-pager -o short-precise --no-hostname {since and f'--since @{since}'} | grep -vE '{noise}' | cut -c1-240 | {'head -n 220' if since else 'tail -n 120'}; "
                 "loginctl; ls /dev/input")


def unlocks(v: Edge, seconds: int = 12) -> bool:
    for _ in range(seconds):
        if shown(v) == "Class=user LockedHint=no":
            return True
        wait(1)
    v.picture(f"still-locked-{time.strftime('%H%M%S')}")
    v.r.say(how_far(v))
    return False


def pace(log: str) -> tuple[int, int]:
    """What a program's Wayland log (WAYLAND_DEBUG=1) says of the second after the first key: how many pictures it drew, and the longest time without a new one, in ms."""
    begun, at = None, []
    for hours, minutes, seconds, what in re.findall(r"^\[(\d+):(\d+):([\d.]+)\] (.*)", log, re.M):
        now = (int(hours) * 3600 + int(minutes) * 60 + float(seconds)) * 1000
        if begun is None and re.search(r"wl_keyboard[#@]\d+\.key\(.*, 1\)", what):
            begun = now
            at = [now]
        elif begun is not None and now - begun < 1000 and re.search(r"wl_surface[#@]\d+\.commit\(", what):
            at.append(now)
    gaps = [round(b - a) for a, b in zip(at, at[1:])]
    return len(at) - 1 if at else 0, max(gaps, default=0)


# the first thing that the person's login shell does for a desktop, and for nothing else. The home of a new PC may have no ~/.bash_profile. It leaves a mark: without it nothing was tried
DESKTOP_ENDS = """touch ~/.bash_profile; { echo 'case $0 in */wayland-session) echo began >> ~/.lab-ends; HOW ;; esac # lab-ends'; grep -v lab-ends ~/.bash_profile; } > ~/.lab-profile; mv ~/.lab-profile ~/.bash_profile; rm -f ~/.lab-ends; head -n 1 ~/.bash_profile"""
HAS_ENDED = "cat ~/.lab-ends 2>/dev/null | wc -l"
HAS_THE_PAGES = f"test -e {PARTS_OF_THE_PAGES}/Lock.qml && echo yes"


def speed(v: Edge) -> tuple[int, int, int]:
    """How long the lock takes until its page stands (the middle of five), how many pictures it draws when a key wakes it, and the longest time without a new one. In ms; the processor draws."""
    took = []
    for _ in range(5):
        took.append(int(v.answer("t=$(date +%s%3N); sudo loginctl lock-sessions; sleep 5; sudo journalctl -b --no-pager -o short-unix _UID=$(id -u) | awk -v t=$t '/tgos-lock: / { x = $1 } END { printf \"%d\", x * 1000 - t }'") or 0))
        if v.answer(HAS_THE_PAGES) != "yes":
            keys(v, 0.1, "shift")                          # KDE's page loses a password that is typed while it wakes (KI-637)
            wait(3)
        typed(v, PASSWORD)
        unlocks(v)
    blinks = "kwriteconfig6 --file kdeglobals --group KDE --key CursorBlinkRate "
    v.out(blinks + "0")                                    # the text cursor blinks half a second after the key, and that is no movement of the page
    v.out("systemctl --user reset-failed lab-pace; rm -f lab-pace.log; systemd-run --user --collect --quiet --unit=lab-pace -E WAYLAND_DEBUG=1 -p StandardError=truncate:$HOME/lab-pace.log /usr/libexec/kscreenlocker_greet --testing; sleep 8")
    keys(v, 0.1, "shift")
    wait(2)
    drew, longest = pace(v.answer("systemctl --user stop lab-pace; grep -E 'wl_keyboard.*key|commit' lab-pace.log | tail -4000"))
    v.out(blinks + "--delete")
    return sorted(took)[2], drew, longest


def a_pc_with_people(v: Edge) -> None:
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; mkdir -p ~/.config/environment.d; "
          "printf 'KWIN_COMPOSE=O2\nKWIN_EFFECTS_FORCE_ANIMATIONS=1\n' > ~/.config/environment.d/lab.conf; sudo systemctl unmask plasmalogin.service")


@case("D-510 D-512", 60)
def the_sign_in_and_the_lock(v: Edge):
    """TGOS's pages for signing in and for the lock as people meet them: from the start of the PC to the desktop, on four screens, with ten accounts, long names and other languages, a wrong password three times,
    Caps Lock, the keys on the screen, a password that only a German keyboard can type, an account without a password, the desktop locked and opened twenty times, a white picture of the person's own, somebody
    else's open desktop, and a restart from the sign-in screen. The pictures are for eyes."""
    a_pc_with_people(v)
    v.out("".join(f"sudo useradd -m -c '{name}' lab-{n}; echo 'lab-{n}:{PASSWORD}' | sudo chpasswd; " for n, name in enumerate(PEOPLE)) + "sudo useradd -m -c 'No Password' lab-open; sudo passwd -d lab-open; "
          "sudo useradd -m -c 'Nothing at All' lab-free; sudo passwd -d lab-free; sudo sed -i 's/^lab-free:x:/lab-free::/' /etc/passwd")
    v.off()
    front = f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE}"
    v.start(front, wait=False)
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(1920, 1080)
    for i in range(9):
        wait(3)
        v.picture(f"front-00-start-{i}")
    v.up()
    v.r.check(v.ssh(SIGN_IN)[0] == 0 and pages_of(v, "plasmalogin", "sign-in")[-1:] == [OURS], "after the start the sign-in screen has TGOS's page")
    v.picture("front-01-ten-accounts")
    page = sign_in_page(v)
    v.r.check(page == OURS, f"and again when it starts anew: {page}")
    for width, height in ((1280, 720), (1080, 1920), (3840, 2160)):
        monitor.size(width, height)
        wait(6)
        v.picture(f"front-02-{width}x{height}")
        v.r.check(v.screen()[:2] == (width, height), f"the screen has {width}x{height} points")
    monitor.size(1920, 1080)
    wait(5)
    keys(v, 0.1, "caps_lock")
    wait(1)
    v.picture("front-03-caps-lock")
    keys(v, 0.1, "caps_lock")
    v.click(1828, 1030)                                               # the button for the keys on the screen
    wait(4)
    v.picture("front-04-keys-on-the-screen")
    of_the_page = "sudo -u plasmalogin env DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u plasmalogin)/bus busctl --user"
    v.r.check(v.answer(f"{of_the_page} get-property org.kde.KWin /VirtualKeyboard org.kde.kwin.VirtualKeyboard visible") == "b true", "the button shows the keys on the screen")
    v.click(1348, 1036)                                               # they cover the button, and have a key of their own that puts them away
    wait(2)
    v.r.check(v.answer(f"{of_the_page} get-property org.kde.KWin /VirtualKeyboard org.kde.kwin.VirtualKeyboard visible") == "b false", "and they go away again")
    for _ in range(3):
        typed(v, "111")
        wait(1)
        v.picture("front-05-wrong-password")
        wait(3)
    wrong = v.answer("sudo journalctl -b --no-pager -o short-precise --no-hostname | grep 'pam_unix(plasmalogin:auth): authentication failure'").splitlines()
    v.r.check(len(wrong) == 3 and shown(v) == "Class=greeter LockedHint=no", f"three wrong passwords were asked three times: {len(wrong)}" + "".join(f"\n  {x[:200]}" for x in wrong))
    typed(v, PASSWORD)
    v.picture("front-06-goes-in")
    v.r.check(signed_in(v), "and the right one opens the desktop after them")

    first = n = again = 0
    writes_the_keys_down(v)
    while n < 20:
        page = locked(v)
        before = keys_that_came(v)
        time.sleep((1, 4)[n % 2])                                     # half the time somebody is quicker than the password check
        typed(v, PASSWORD)
        first += (came := unlocks(v))
        if not came:
            v.picture(f"front-07-still-locked-{n}")
            got, all_of_them = keys_that_came(v) - before, 2 * len(PASSWORD) + 2
            v.r.say(f"round {n}: the VM got {got} of {all_of_them} moves of the keys")
            wait(12)
            typed(v, PASSWORD)
            if page != OURS or not unlocks(v):
                break
            if got < all_of_them and again < 3:                       # the VM stood still, and the password never reached the page: this round has shown nothing
                again += 1
                continue
        n += 1
    v.r.check(first == 20, f"the desktop was locked and opened with the first password {first} times of 20, the last time on {page}")
    v.r.check(locked(v) == OURS, "the lock is TGOS's page")
    wait(4)
    v.picture("front-08-lock-at-rest")
    typed(v, "111")
    v.picture("front-08-lock-wrong-password")
    wait(4)
    keys(v, 0.1, "caps_lock")
    wait(1)
    v.picture("front-08-lock-caps-lock")
    keys(v, 0.1, "caps_lock")
    for width, height in ((1080, 1920), (3840, 2160), (1920, 1080)):
        monitor.size(width, height)
        wait(6)
        keys(v, 0.1, "shift")
        wait(2)
        v.picture(f"front-09-lock-{width}x{height}")
    typed(v, PASSWORD)
    v.r.check(unlocks(v), "it opens after a wrong password and after the monitor has changed three times")
    v.out("python3 -c 'import struct, zlib; c = lambda k, d: struct.pack(\">I\", len(d)) + k + d + struct.pack(\">I\", zlib.crc32(k + d)); "
          "open(\"white.png\", \"wb\").write(b\"\\x89PNG\\r\\n\\x1a\\n\" + c(b\"IHDR\", struct.pack(\">IIBBBBB\", 640, 360, 8, 2, 0, 0, 0)) + c(b\"IDAT\", zlib.compress((b\"\\0\" + b\"\\xf4\" * 1920) * 360)) + c(b\"IEND\", b\"\"))'; "
          "kwriteconfig6 --file kscreenlockerrc --group Greeter --group Wallpaper --group org.kde.image --group General --key Image $HOME/white.png")
    v.r.check(locked(v) == OURS, "the lock has a white picture of the person's own")
    wait(3)
    typed(v, "111")
    v.picture("front-10-lock-white-picture")
    wait(4)
    typed(v, PASSWORD)
    v.r.check(unlocks(v), "and opens")
    locked(v)
    wait(2)
    for _ in range(200):                                              # kscreenlocker switches its check off for good after five refusals less than two seconds apart
        for key in "a", "ret":
            v.qmp("send-key", keys=[{"type": "qcode", "data": key}])
        time.sleep(0.05)
    wait(10)
    typed(v, PASSWORD)
    v.r.check(unlocks(v), "somebody hammers on the keys for a while, and after that the right password opens it")

    locked(v)
    v.out("printf '[Greeter]\nPreselectedUser=lab-3\n' | sudo tee /etc/plasmalogin.conf.d/91-lab-who.conf; sudo busctl call org.freedesktop.DisplayManager /org/freedesktop/DisplayManager/Seat0 org.freedesktop.DisplayManager.Seat SwitchToGreeter")
    v.ssh(SIGN_IN)
    start = v.answer(BOOT_ID)
    v.click(1870, 1030)
    wait(1)
    v.click(1790, 934)
    wait(3)
    v.picture("front-11-somebody-else-is-signed-in")
    keys(v, 0.1, "ret")
    wait(8)
    v.r.check(v.answer(BOOT_ID) == start and v.yes("pgrep -u tgos -x plasmashell >/dev/null"), "Restart asks first while somebody else is signed in, and Return means Cancel")
    v.out("sudo loginctl activate $(loginctl list-sessions --json=short | jq -r '.[] | select(.user == \"tgos\" and .seat == \"seat0\") | .session')")
    wait(3)
    typed(v, PASSWORD)
    v.r.check(unlocks(v), "and their desktop is where they left it")

    v.out("kwriteconfig6 --file kxkbrc --group Layout --key LayoutList de; kwriteconfig6 --file kxkbrc --group Layout --key Use true; sleep 6; echo \"$USER:zyzzyva9\" | sudo chpasswd")
    letters = v.answer("busctl --json=short get-property org.freedesktop.Accounts /org/freedesktop/Accounts/User$(id -u) org.tgos.SignIn Letters | jq -r .data")
    v.r.check(letters == "de", f"the account has told the sign-in screen its keyboard layout: {letters}")
    signed_out(v)
    page = sign_in_page(v)
    v.picture("front-12-german-keyboard")
    v.r.say(v.out("sudo cat /run/user/$(id -u plasmalogin)/tgos-letters /run/user/$(id -u plasmalogin)/tgos-letters.who"))
    typed(v, "yzyyzva9")                                              # the keys that have these letters on them in the USA; on a German keyboard they give the password
    v.r.check(page == OURS and signed_in(v), "a password that was set with a German keyboard opens the desktop")
    v.out(f"rm ~/.config/kxkbrc; sleep 5; echo \"$USER:{PASSWORD}\" | sudo chpasswd")
    signed_out(v)
    for language in "de_DE", "ar_EG":
        v.out(f"sudo localectl set-locale LANG={language}.UTF-8; {FIRST_LANGUAGE}")
        v.restart()                                                   # as after an installation in this language: systemd hands the language on from the start
        page = sign_in_page(v)
        spoken = v.answer(f"sudo cat /proc/$({SIGN_INS})/environ | tr '\\0' '\\n' | grep ^LANG=")
        typed(v, "111")
        v.picture(f"front-13-{language}")
        v.r.check(page == OURS and spoken == f"LANG={language}.UTF-8", f"the page comes with {language}: {page}, {spoken}")
    v.out(f"sudo localectl set-locale LANG=en_US.UTF-8; {FIRST_LANGUAGE}")
    v.restart()
    for who, what in ("lab-open", "an account whose password was taken away"), ("lab-free", "an account that never had one"):
        page = sign_in_page(v, who)
        v.picture(f"front-14-no-password-{who}")
        v.click(960, 762)
        v.r.check(page == OURS and signed_in(v, who), f"{what} has a button, and a press on it opens the desktop")
        before = len(pages_of(v, who, "lock"))
        v.out("sudo loginctl lock-sessions")
        page = comes(v, who, "lock", before)
        wait(3)
        keys(v, 0.1, "shift")
        wait(3)
        v.picture(f"front-14-no-password-{who}-lock")
        stays = shown(v)
        keys(v, 0.1, "ret")
        v.r.check(page == OURS and stays == "Class=user LockedHint=yes" and unlocks(v), f"{what}: the lock stays when a key wakes it, and Return on its button opens it: {page}, {stays}")
        signed_out(v, who)
    page = sign_in_page(v, "lab-open")
    v.out(f"echo 'lab-open:{PASSWORD}' | sudo chpasswd")              # the page has the button by now, and it opens nothing anymore
    v.click(960, 762)
    wait(6)
    v.picture("front-14-the-field-comes-back")
    typed(v, PASSWORD)
    v.r.check(page == OURS and signed_in(v, "lab-open"), "the button opens nothing: the field comes, and the password opens the desktop")
    signed_out(v, "lab-open")

    refused = "\n".join(x[:300] for x in refused_by_selinux(v).splitlines() if re.search(r'comm="(letters|sign-in|busctl|jq|awk|plasma-login|kscreenlocker|ksmserver)|tgos', x))
    v.r.check(not refused, "SELinux refused nothing of the pages" + (f":\n{refused}" if refused else ""))
    said = v.answer("sudo journalctl -b --no-pager -o cat _UID=$(id -u plasmalogin) + _UID=$(id -u tgos) | grep -E 'org/tgos/signin/|tgos/sign-in/|/(LockScreen|Logout).qml:|tgos-(sign-in|lock|power): [^tK]|/letters:' | sort | uniq -c | head -30")
    v.r.check(not said, "the pages have nothing to complain of" + (f":\n{said}" if said else ""))
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null; systemctl --failed --plain --no-legend")
    v.r.check(not fell, "nothing has crashed" + (f":\n{fell}" if fell else ""))

    page, start = sign_in_page(v), v.answer(BOOT_ID)
    v.click(1870, 1030)
    wait(1)
    v.picture("front-15-power")
    v.click(1790, 934)
    v.another_start(start)
    v.r.check(v.answer(BOOT_ID) != start, "Restart at the sign-in screen restarts the PC")


PASSWORD_OF_ROOT = "8642097531"
WHO_HAS_ONE = ("for u in tgos lab-open root; do echo $u $(sudo passwd -S $u | cut -d' ' -f2) $(busctl get-property org.freedesktop.Accounts "
               "/org/freedesktop/Accounts/User$(id -u $u) org.freedesktop.Accounts.User PasswordMode 2>/dev/null); done")


@case("D-510 D-514", 20)
def an_empty_or_a_wrong_password(v: Edge):
    """An account that has a password stays shut without it, at the sign-in and at the lock, with TGOS's pages and with KDE's: Return alone, a wrong password, root's password, and the right one without its last
    letter open nothing. Then the right one does. Another account of the PC has none: the system tells the two apart."""
    a_pc_with_people(v)
    v.out(f"echo 'root:{PASSWORD_OF_ROOT}' | sudo chpasswd; sudo useradd -m -G wheel -c 'No Password' lab-open; sudo passwd -d lab-open")
    v.off()
    v.start(MOUSE)
    v.ssh(SIGN_IN)
    told = v.answer(WHO_HAS_ONE)
    v.r.check(told.splitlines()[:2] == ["tgos P i 0", "lab-open NP i 2"], f"the system knows who has a password:\n{told}")
    v.r.say("sudo for the account without a password: " + v.out("sudo -u lab-open sh -c 'sudo -k; sudo -n true && echo \"asks for nothing\"' 2>&1"))
    tries = ("Return alone", ""), ("a wrong password", "111"), ("root's password", PASSWORD_OF_ROOT), ("the password without its last letter", PASSWORD[:-1])
    for whose in OURS, KDES:
        if whose == KDES:
            v.out(f"sudo mkdir -p /run/lab-empty; sudo mount --bind /run/lab-empty {PARTS_OF_THE_PAGES}")
        page = sign_in_page(v)
        for what, text in tries:
            typed(v, text)
            wait(6)
            now = shown(v)
            v.r.check(page == whose and now == "Class=greeter LockedHint=no", f"the sign-in ({whose}): {what} opens nothing: {page}, {now}")
        typed(v, PASSWORD)
        v.r.check(signed_in(v), f"the sign-in ({whose}): the password opens the desktop")
        page = locked(v)
        wait(3)
        for what, text in tries:
            typed(v, text)
            wait(6)
            now = shown(v)
            v.r.check(page == whose and now == "Class=user LockedHint=yes", f"the lock ({whose}): {what} opens nothing: {page}, {now}")
        typed(v, PASSWORD)
        v.r.check(unlocks(v), f"the lock ({whose}): the password opens it")
        signed_out(v)
    v.r.say(v.out("sudo journalctl -b --no-pager --no-hostname -o short-precise | grep -E 'pam_unix\\((plasmalogin|kde)[^)]*:auth\\)|session opened for user tgos' | cut -c1-200"))


def wallet_is_open(v: Edge, who: str) -> bool:
    """What is typed at the sign-in opens the KDE wallet in the first moments of the desktop, or nothing does until a program asks. Asked is the service that holds it: kwalletd6 only knows which programs have
    opened it through kwalletd6 itself."""
    for _ in range(8):
        said = v.out(AS_THE_PERSON.format(who=who) + "busctl --user get-property org.freedesktop.secrets /org/freedesktop/secrets/collection/kdewallet org.freedesktop.Secret.Collection Locked 2>&1")
        if said == "b false":
            return True
        wait(2)
    v.r.say(f"the wallet of {who} is not open: locked: {said}")
    return False


@case("D-514", 25)
def the_wallet_and_the_sign_in(v: Edge):
    """What is typed at the sign-in opens the KDE wallet, so that no program asks for its password: with a password, and for an account without one that types something all the same. TGOS's page has a field
    for that beside the button, unless the account has no wallet: then there is only the button."""
    a_pc_with_people(v)
    v.out("sudo useradd -m -c 'No Password' lab-open; sudo passwd -d lab-open; sudo useradd -m -c 'No Wallet' lab-bare; sudo passwd -d lab-bare")
    v.off()
    v.start(MOUSE)
    v.ssh(SIGN_IN)
    for n, (who, what, text, opens, told) in enumerate((
            ("tgos", "a password", PASSWORD, True, "yes"), ("tgos", "the password once more", PASSWORD, True, "yes"), ("lab-open", "no password, and something typed the first time", "2468", True, "yes"),
            ("lab-open", "no password, and the same typed again", "2468", True, "yes"), ("lab-open", "no password, and only the button pressed", None, False, "yes"),
            ("lab-bare", "no password and no wallet", None, False, "no"), ("lab-bare", "no password and no wallet, the next time", None, False, "no"), ("tgos", "a password on KDE's own page", PASSWORD, True, "yes"))):
        if n == 7:
            v.out(f"sudo mkdir -p /run/lab-empty; sudo mount --bind /run/lab-empty {PARTS_OF_THE_PAGES}")
        page = sign_in_page(v, who)
        v.picture(f"wallet-{n}-{who}")
        if text is None:
            v.click(640, 565)                                        # the button, on a screen of 1280 x 800
        else:
            typed(v, text)
        came = signed_in(v, who)
        is_open = wallet_is_open(v, who)
        v.r.check(page == (KDES if n == 7 else OURS) and came and is_open == opens, f"{what}: the desktop {'opens' if came else 'stays away'}, and the wallet is {'open' if is_open else 'shut'}: {page}")
        says = v.out(f"busctl get-property org.freedesktop.Accounts /org/freedesktop/Accounts/User$(id -u {who}) org.tgos.SignIn Wallet; ls ~{who}/.local/share/kwalletd 2>/dev/null || sudo ls ~{who}/.local/share/kwalletd")
        v.r.check(says.splitlines()[:1] == [f's "{told}"'], f"{what}: the sign-in screen is told: {says}")
        if n == 4:                                                    # for the record: what a program that needs the wallet brings to the screen now
            v.out(AS_THE_PERSON.format(who=who) + "systemd-run --user -q --collect busctl --user --timeout=20 call org.kde.kwalletd6 /modules/kwalletd6 org.kde.KWallet open sxs kdewallet 0 lab; sleep 6")
            v.picture("wallet-4-asks")
            keys(v, 0.1, "esc")
        signed_out(v, who)
        v.out(f"sudo pkill -u {who} -x 'ksecretd|kwalletd6'; sleep 2")          # one that stays would still have the wallet open the next time


def twelve_starts(v: Edge, *screens: str) -> None:
    """Twelve cold starts of a PC with two screens of different size, which SCREENS gives it: four with the sign-in screen that the start brings, four with one that starts anew, and four with KDE's own page, to
    compare. A few seconds after the page stands somebody types the password: it has to open the desktop each time. When it does not, the record says how far it came, and whether the second try works. At the end
    a restart with Return."""
    a_pc_with_people(v)
    v.out("sudo mkdir -p /etc/xdg/QtProject; printf '[Rules]\ndefault.debug=true\n' | sudo tee /etc/xdg/QtProject/qtlogging.ini")      # the sign-in service tells each step
    sign_in_page(v)
    opened = {OURS: 0, KDES: 0}
    for n in range(12):
        v.off()
        v.start(" ".join((MOUSE, *screens)))
        both = Monitor(v.dir / "run/vnc.sock"), Monitor(v.dir / "run/vnc2.sock")      # a monitor whose viewer is gone goes back to its first size
        both[0].size(1920, 1080)
        both[1].size(1280, 1024)
        due = KDES if n % 3 == 1 else OURS
        if due == KDES:
            v.out(f"sudo mkdir -p /run/lab-empty; sudo mount --bind /run/lab-empty {PARTS_OF_THE_PAGES}")
        page = sign_in_page(v) if n % 3 else comes(v, "plasmalogin", "sign-in", 0)
        wait(6)                                            # the page says that it stands before anybody sees it, and nobody types before that
        if not n:
            v.picture("front-16-two-screens")
            second = OUT / "pictures/front-16-the-second-screen.png"
            v.qmp("screendump", filename=str(second), format="png", **({"device": "lab-second"} if "lab-second" in screens[-1] else {"device": "screen", "head": 1}))
            if second.exists():
                second.chmod(0o644)                                   # QEMU's own files are root's alone
        writes_the_keys_down(v)
        since = v.answer("date +%s")
        typed(v, PASSWORD)
        wait(3)
        v.picture(f"front-16-start-{n}")
        opened[due] += (came := page == due and signed_in(v))
        if not came:
            v.r.say(f"start {n}: {page}, and the password did not open the desktop. " + v.out(
                "echo \"$(stat -c %s /run/lab-keys) bytes from the keyboard\"; for x in /sys/class/drm/card*-*; do echo \"$x $(cat $x/status) $(head -1 $x/modes)\"; done; "
                "coredumpctl -q --no-pager list 2>/dev/null") + "\n" + how_far(v, since))
            v.picture(f"front-16-start-{n}-later")
            typed(v, PASSWORD)
            v.r.say(f"start {n}: the second try " + ("opens the desktop" if signed_in(v) else "does not open it either"))
    v.r.say(f"with KDE's own page the first password opens the desktop {opened[KDES]} times of 4")
    v.r.check(opened[OURS] == 8, f"with two screens of different size the first password opens the desktop {opened[OURS]} times of 8")
    start, before = v.answer(BOOT_ID), len(pages_of(v, "tgos", "power"))
    v.out("qdbus-qt6 org.kde.LogoutPrompt /LogoutPrompt org.kde.LogoutPrompt.promptReboot")
    page = comes(v, "tgos", "power", before)
    wait(2)
    v.picture("front-17-restart")
    keys(v, 0.1, "ret")
    v.another_start(start)
    v.r.check(page == OURS and v.answer(BOOT_ID) != start, f"Restart on TGOS's page restarts the PC with Return: {page}")


@case("D-510", 60)
def the_sign_in_with_two_screens(v: Edge):
    """The sign-in on a PC with two screens on one graphics card, as most have them: the first password opens the desktop after each start."""
    twelve_starts(v, "-global virtio-vga.max_outputs=2", *(f"-vnc unix:{v.dir}/run/vnc{n}.sock,display=screen,head={head}" for head, n in enumerate(("", 2))))


@case("D-510", 60)
def the_sign_in_with_two_graphics_cards(v: Edge):
    """The same with a screen on each of two graphics cards."""
    twelve_starts(v, f"-vnc unix:{v.dir}/run/vnc.sock", f"-device virtio-gpu-pci,id=lab-second -vnc unix:{v.dir}/run/vnc2.sock,display=lab-second")


@case("D-511 KI-630 KI-638", 50)
def a_sign_in_or_a_lock_that_fails(v: Edge):
    """Nobody is locked out by TGOS's pages. When their files can't be loaded KDE's own come, for signing in, for the lock and for restarting, and the password opens them. When the lock's program crashes the PC
    stays locked and a new page comes. When the sign-in program crashes, once or again and again, when its KWin does, when the password check never answers, and when the password has to be changed first, there is
    a sign-in screen again, and the password opens the desktop."""
    a_pc_with_people(v)
    v.out(f"sudo useradd -m -c Second lab-second; echo 'lab-second:{PASSWORD}' | sudo chpasswd")
    v.off()
    v.start(MOUSE)
    v.ssh(SIGN_IN)
    gone = f"sudo mkdir -p /run/lab-empty; sudo mount --bind /run/lab-empty {PARTS_OF_THE_PAGES}; ls {PARTS_OF_THE_PAGES} | wc -l"
    v.r.check(v.answer(gone) == "0", "the files of TGOS's pages are gone")
    page = sign_in_page(v)
    v.picture("fails-01-kdes-sign-in")
    v.r.check(page == KDES, f"the sign-in screen has KDE's own page: {page}")
    typed(v, PASSWORD)
    v.r.check(signed_in(v), "and the password opens the desktop there")
    page = locked(v)
    wait(3)
    keys(v, 0.1, "shift")
    wait(2)
    v.picture("fails-02-kdes-lock")
    typed(v, PASSWORD)
    v.r.check(page == KDES and unlocks(v), f"the lock has KDE's own page, and the password opens it: {page}")
    kdes = speed(v)
    before = len(pages_of(v, "tgos", "power"))
    v.out("qdbus-qt6 org.kde.LogoutPrompt /LogoutPrompt org.kde.LogoutPrompt.promptAll")
    page = comes(v, "tgos", "power", before)
    wait(2)
    v.picture("fails-03-kdes-restart")
    v.r.check(page == KDES, f"the screen for restarting has KDE's own page: {page}")
    keys(v, 0.1, "esc")
    v.r.check(v.yes(f"sudo umount {PARTS_OF_THE_PAGES}"), "the files are back")
    page = locked(v)
    wait(2)
    typed(v, PASSWORD)
    v.r.check(page == OURS and unlocks(v), f"the lock has TGOS's page again, and the password opens it: {page}")
    ours = speed(v)
    v.r.check(0 < ours[0] <= kdes[0] + 400, f"TGOS's lock stands after {ours[0]} ms, KDE's own after {kdes[0]} ms; more than 400 ms later is too slow")
    v.r.check(ours[1] > 3 and ours[2] <= max(kdes[2], 200), f"when it wakes it draws {ours[1]} pictures, the longest wait for one is {ours[2]} ms; KDE's own {kdes[1]} and {kdes[2]} ms; more than that and than 200 ms is too slow")

    page, before = locked(v), len(pages_of(v, "tgos", "lock"))
    v.out("pkill -SEGV -x kscreenlocker_g")
    page = comes(v, "tgos", "lock", before)
    v.r.check(page == OURS and shown(v) == "Class=user LockedHint=yes", f"the program of the lock crashes: the PC stays locked, and there is a new page: {shown(v)}, {page}")
    wait(3)
    keys(v, 0.1, "shift")                                  # when the screen is dark already, KWin keeps the key that lights it
    wait(1)
    typed(v, PASSWORD)
    v.r.check(unlocks(v), "and the password opens it")
    signed_out(v)

    crash = "sudo pkill -SEGV -u plasmalogin -x {}"
    page, old = sign_in_page(v), v.answer(SIGN_INS)
    v.out(crash.format("plasma-login-gr"))
    wait(8)
    now = v.answer(SIGN_INS)
    v.picture("fails-04-after-a-crash")
    v.r.check(page == OURS and now not in ("", old), f"the sign-in program crashes, and there is a new one: {old}, then {now or 'none'}")
    v.r.check(not v.yes(f"sudo grep -zq ^QML_IMPORT_PATH= /proc/$({SIGN_INS})/environ"), "the new one has KDE's own page")
    typed(v, PASSWORD)
    v.r.check(signed_in(v), "and the password opens the desktop")
    signed_out(v)
    page = sign_in_page(v)
    hit = 0
    for _ in range(5):
        hit += v.yes(crash.format("plasma-login-gr"))
        wait(2)
    v.r.check(v.ssh(SIGN_IN)[0] == 0 and hit > 2, f"it crashes again and again ({hit} times), and there is a sign-in screen again")
    v.picture("fails-05-after-five-crashes")
    typed(v, PASSWORD)
    v.r.check(signed_in(v), "and the password opens the desktop")
    signed_out(v)
    page, kwin = sign_in_page(v), "sudo pgrep -u plasmalogin -x kwin_wayland | xargs"
    old = v.answer(kwin)
    v.out(crash.format("kwin_wayland"))
    wait(10)
    now = v.answer(kwin)
    v.r.check(v.ssh(SIGN_IN)[0] == 0 and now not in ("", old), f"its KWin crashes, and there is a sign-in screen again: {old}, then {now or 'none'}")
    v.picture("fails-06-after-a-crash-of-kwin")
    typed(v, PASSWORD)
    v.r.check(signed_in(v), "and the password opens the desktop")
    signed_out(v)

    v.out("printf 'auth required pam_exec.so quiet /usr/bin/sleep 900\naccount required pam_permit.so\nsession required pam_permit.so\n' | sudo tee /etc/pam.d/plasmalogin")
    page, before = sign_in_page(v), len(pages_of(v, "plasmalogin", "sign-in"))
    typed(v, PASSWORD)
    wait(14)
    v.picture("fails-07-the-check-does-not-answer")
    v.out("sudo rm /etc/pam.d/plasmalogin")
    page = comes(v, "plasmalogin", "sign-in", before, 120)
    wait(6)
    v.picture("fails-08-a-new-screen")
    typed(v, PASSWORD)
    v.r.check(page == OURS and signed_in(v), f"a password check never answers: after a minute there is a new screen, and the password opens the desktop: {page}")
    signed_out(v)

    v.answer(DESKTOP_ENDS.replace("HOW", "kill -63 $$"))
    page = sign_in_page(v)
    typed(v, PASSWORD)
    came, sent = signed_in(v), v.answer(HAS_ENDED)
    v.r.check(page == OURS and came and sent == "1", f"the kernel says late that the console has changed (KI-638), and the desktop comes all the same: {page}, the signal was sent {sent} times")
    signed_out(v)
    v.answer(DESKTOP_ENDS.replace("HOW", "exit 63"))
    page, before = sign_in_page(v), len(pages_of(v, "plasmalogin", "sign-in"))
    typed(v, PASSWORD)
    page = comes(v, "plasmalogin", "sign-in", before)
    wait(6)
    v.picture("fails-09-after-a-desktop-that-ended-at-once")
    ended = v.answer(HAS_ENDED)
    v.answer(DESKTOP_ENDS.replace("HOW", ":"))
    typed(v, PASSWORD)
    if not v.r.check(page == OURS and ended == "1" and signed_in(v), f"a desktop ends at once: the sign-in screen comes back, and the password opens the desktop: {page}, a desktop has ended {ended} times"):
        v.r.say(how_far(v))
    signed_out(v)

    v.out("sudo chage -d 0 lab-second")
    page, before = sign_in_page(v, "lab-second"), len(pages_of(v, "plasmalogin", "sign-in"))
    typed(v, PASSWORD)
    wait(14)
    v.picture("fails-10-the-password-must-be-changed")
    page = comes(v, "plasmalogin", "sign-in", before, 120)
    v.r.say(f"the password of an account has to be changed first: {page} after it (KI-631)")
    v.r.check(v.ssh(SIGN_IN)[0] == 0, "a password that has to be changed first leaves a sign-in screen")
    page = sign_in_page(v)
    typed(v, PASSWORD)
    v.r.check(page == OURS and signed_in(v), "and other people can sign in")
    v.r.say("==> what the sign-in screen's units said <==\n" + v.out("sudo journalctl -b --no-pager -o short-monotonic --no-hostname _UID=$(id -u plasmalogin) | grep -E 'tgos-|plasma-login|sign-in' | tail -60 | cut -c1-220"))


# --- the windows of the look
THE_WINDOWS = r"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
GLib.set_prgname("lab-windows")
first = None
for title, wide, high, kind in (("A normal window", 640, 320, ""), ("A question", 360, 150, "dialog"), ("A very long title that says much more than fits into a bar of this width, so it has to end somewhere", 420, 160, ""),
                                ("Small", 150, 80, ""), ("\u05e9\u05dc\u05d5\u05dd", 420, 140, "")):
    w = Gtk.Window(title=title)
    w.set_default_size(wide, high)
    w.add(Gtk.EventBox())
    if kind:
        w.set_transient_for(first)
        w.set_type_hint(1)
        w.set_resizable(False)
        w.set_size_request(wide, high)
    first = first or w
    w.show_all()
Gtk.main()
"""
WINDOW_PLACES = {"A normal": (60, 60), "A question": (760, 60), "A very": (60, 480), "Small": (760, 480), "\u05e9": (1180, 60)}
WORK = {"its size": "w.frameGeometry = {x: 60, y: 60, width: 500 + (i % 60) * 4, height: 360};", "the keyboard": "workspace.activeWindow = i % 8 < 4 ? w : workspace.stackingOrder.find(x => x.caption.startsWith('A very'));"}


def in_kwin(v: Edge, code: str) -> list[str]:
    """Runs CODE inside KWin, as its own scripts run, and gives what it says with say(...)."""
    mark = f"lab-{time.time_ns()}"
    code = f'const say = x => console.warn("{mark}|" + x);\n{code}'
    said = v.answer(f"echo {base64.b64encode(code.encode()).decode()} | base64 -d > ~/{mark}.js; id=$(qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript ~/{mark}.js {mark}); "
                    f"qdbus-qt6 org.kde.KWin /Scripting/Script$id org.kde.kwin.Script.run; sleep 1; journalctl --user -b -o cat --no-pager _COMM=kwin_wayland | sed -n 's/^.*{mark}|//p'")
    return said.splitlines()


def windows_of(v: Edge) -> dict[str, dict]:
    """Every window that a person sees as one, the lowest first."""
    say = ("for (const w of workspace.stackingOrder) if (w.normalWindow || w.dialog) { const r = g => [g.x, g.y, g.width, g.height].map(Math.round); "
           "say(JSON.stringify({name: w.caption, frame: r(w.frameGeometry), inside: r(w.clientGeometry), full: w.fullScreen, active: w.active, minimized: w.minimized})); }")
    return {x["name"]: x for x in map(json.loads, in_kwin(v, say))}


def pointer(v: Edge, x: float, y: float, down: bool | None = None) -> None:
    """The pointer goes to a point of a screen of 1920 by 1080, and its left button down or up."""
    events = [{"type": "abs", "data": {"axis": a, "value": round(at * 32767 / most)}} for a, at, most in (("x", x, 1919), ("y", y, 1079))]
    v.qmp("input-send-event", events=events + [{"type": "btn", "data": {"down": down, "button": "left"}}] * (down is not None))
    time.sleep(0.05)


def points(v: Edge, frame: list[int]) -> bytes:
    """What the screen shows in this rectangle."""
    wide, _, data = v.screen()
    x, y, w, h = frame
    return b"".join(data[3 * (row * wide + x):3 * (row * wide + x + w)] for row in range(y, y + h))


@case("D-505", 25)
def the_windows_of_the_look(v: Edge):
    """The frame of TGOS's windows and how they move, inside the KWin that a person uses: every kind of window, maximized, side by side, over the whole screen, at three sizes of everything, light and dark; Alt+Tab; a window
    dragged to an edge; the pointer on a button; the same things done far too fast; what the frame costs KWin beside KDE's own; and a login where the frame's file is missing, as after a way back to an older version."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          f"{WELCOMED}; mkdir -p ~/.config/environment.d; printf 'KWIN_COMPOSE=O2\\nKWIN_EFFECTS_FORCE_ANIMATIONS=1\\n' > ~/.config/environment.d/lab.conf; kwriteconfig6 --file kwinrc --group Plugins --key blurEnabled true; "
          f"echo {base64.b64encode(THE_WINDOWS.encode()).decode()} | base64 -d > ~/lab-windows.py")
    v.off()
    start = f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE}"
    v.start(start)
    monitor = Monitor(v.dir / "run/vnc.sock")                       # the size is gone with the viewer that asked for it, so it stays
    monitor.size(1920, 1080)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(20)
    which = "qdbus-qt6 org.kde.KWin /KWin supportInformation | sed -n 's/^Plugin: \\(org\\..*\\)/\\1/p' | head -1"
    v.r.check((frame := v.answer(which)) == "org.tgos.frame", f"KWin has loaded the frame of the look: {frame}")
    loaded = json.loads(v.answer("busctl --user --json=short get-property org.kde.KWin /Effects org.kde.kwin.Effects loadedEffects"))["data"]
    still = [x for x in ("scale", "squash", "maximize", "fullscreen", "fadingpopups") if x not in loaded]
    v.r.check(not still, "windows move when they open, close, grow and go to the bar" + (f", but not by {', '.join(still)}" if still else ""))

    v.out("systemd-run --user -q --collect --unit=lab-windows python3 ~/lab-windows.py")
    wait(8)
    settle = f"const at = {json.dumps(WINDOW_PLACES)}; for (const w of workspace.stackingOrder) for (const k in at) if (w.caption.startsWith(k)) w.frameGeometry = {{x: at[k][0], y: at[k][1], width: w.width, height: w.height}};"
    in_kwin(v, settle)
    pointer(v, 1900, 700)
    wait(2)
    v.picture("windows-01-dark")
    speed = "kwriteconfig6 --notify --file kdeglobals --group KDE --key AnimationDurationFactor {}; sleep 2"
    v.out(speed.format(10))                       # two seconds for each, so that a slow VM sees them too
    moving = "busctl --user get-property org.kde.KWin /Effects org.kde.kwin.Effects activeEffects | tr -d '\"'"

    def until(motion: str) -> str:
        """What moves as soon as this does, or what moves after some seconds without it."""
        return f"for i in $(seq 60); do now=$({moving}); case \" $now \" in *' {motion} '*) break;; esac; sleep 0.1; done; echo $now"
    seen = {}
    for step, motion in (("setMaximize(true, true)", "maximize"), ("setMaximize(false, false)", "maximize"), ("minimized = true", "squash"), ("minimized = false", "squash"), ("fullScreen = true", "fullscreen"), ("fullScreen = false", "fullscreen")):
        code = base64.b64encode(f"workspace.stackingOrder.find(w => w.caption === 'A normal window').{step};".encode()).decode()
        seen[step] = motion, v.answer(f"echo {code} | base64 -d > ~/lab-step.js; id=$(qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript ~/lab-step.js lab-step-{len(seen)}); "
                                      f"qdbus-qt6 org.kde.KWin /Scripting/Script$id org.kde.kwin.Script.run; {until(motion)}").split()
        wait(3)
    seen["a program opens"] = "scale", v.answer(f"systemd-run --user -q --collect --unit=lab-more kwrite; {until('scale')}").split()
    wait(5)
    seen["it closes"] = "scale", v.answer(f"systemctl --user stop lab-more & {until('scale')}").split()
    v.out(speed.format(1))
    v.r.check(all(motion in now for motion, now in seen.values()), "each of these runs while its step is under way: " + "; ".join(f"{step}: {' '.join(now) or 'nothing'}" for step, (_, now) in seen.items()))
    in_kwin(v, settle)
    now = windows_of(v)
    bars = {k: (w["inside"][1] - w["frame"][1], w["frame"][2] - w["inside"][2], w["frame"][3] - w["inside"][3]) for k, w in now.items()}
    v.r.check(len(bars) == 5 and set(bars.values()) == {(40, 0, 40)}, f"each of five windows has a title bar of 40 and no other border: {bars}")
    normal = "A normal window"

    def key(name: str) -> dict:
        """One of KWin's own shortcuts, and the window after it."""
        in_kwin(v, f"workspace.activeWindow = workspace.stackingOrder.find(w => w.caption === '{normal}');")
        v.out(f"qdbus-qt6 org.kde.kglobalaccel /component/kwin org.kde.kglobalaccel.Component.invokeShortcut '{name}'")
        wait(2)
        return windows_of(v)[normal]

    for name, picture in (("Window Maximize", "02-maximized"), ("Window Maximize Vertical", "02-as-high-as-the-screen"), ("Window Quick Tile Left", "03-left-half")):
        big = key(name)
        v.picture(f"windows-{picture}")
        v.r.check(big["frame"][1] == 0 and big["inside"][1] == 40 and big["inside"][3] + 40 == big["frame"][3] > 900, f"{name}: the title bar stays, at the edge of the screen: {big['frame']}")
        key("Window Maximize" if name == "Window Quick Tile Left" else name)
        if name == "Window Quick Tile Left":
            key("Window Maximize")
        in_kwin(v, settle.replace("w.width", "640").replace("w.height", "360") if name == "Window Quick Tile Left" else settle)
    full = key("Window Fullscreen")
    v.picture("windows-04-full-screen")
    v.r.check(full["full"] and full["frame"] == full["inside"] == [0, 0, 1920, 1080], f"over the whole screen a window has no frame, so nothing of ours runs for a game: {full['frame']} {full['inside']}")
    back = key("Window Fullscreen")
    v.r.check(back["inside"][1] - back["frame"][1] == 40, "and it has it again afterward")

    in_kwin(v, f"workspace.activeWindow = workspace.stackingOrder.find(w => w.caption === '{normal}');")
    wait(2)
    before = points(v, back["frame"])
    fast = ("const w = workspace.stackingOrder.find(w => w.caption === '%s'); let i = 0; const t = new QTimer(); t.interval = 45; t.timeout.connect(() => { if (++i > 60) { t.stop(); return; } "
            "if (i %% 3) w.minimized = i < 60 && !w.minimized; else w.setMaximize(i < 60 && i %% 2, i < 60 && i %% 2); }); t.start();" % normal)
    in_kwin(v, fast)
    wait(8)
    in_kwin(v, f"const w = workspace.stackingOrder.find(w => w.caption === '{normal}'); w.minimized = false; w.setMaximize(false, false); workspace.activeWindow = w;")
    wait(3)
    after = windows_of(v)[normal]
    v.picture("windows-05-after-sixty-changes")
    v.r.check(after["frame"] == back["frame"] and points(v, after["frame"]) == before, f"after sixty changes in three seconds the window looks as before: {after['frame']}")

    keys_down = lambda *names, down: v.qmp("input-send-event", events=[{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": k}}} for k in names])      # noqa: E731
    keys_down("alt", down=True)
    keys(v, 0.1, "tab")
    wait(1)
    v.picture("windows-06-alt-tab")
    keys_down("alt", down=False)
    wait(2)
    chosen = [k for k, w in windows_of(v).items() if w["active"]]
    v.r.check(len(chosen) == 1 and chosen != [normal], f"Alt+Tab goes to another window: {chosen}")

    in_kwin(v, f"workspace.activeWindow = workspace.stackingOrder.find(w => w.caption === '{normal}');")
    x, y = back["frame"][0] + 200, back["frame"][1] + 20
    pointer(v, x, y)
    wait(1)
    pointer(v, x, y, True)
    for i in range(1, 21):
        pointer(v, x - i * x / 20, y + (500 - y) * i / 20)
    wait(1)
    v.picture("windows-07-the-place-where-it-will-land")
    pointer(v, 0, 500, False)
    wait(2)
    left = windows_of(v)[normal]["frame"]
    v.r.check(left[:3] == [0, 0, 960] and left[3] > 900, f"a window that is dragged to the left edge takes the left half: {left}")

    in_kwin(v, "workspace.activeWindow = workspace.stackingOrder.find(w => w.caption.startsWith('A very'));")
    v.out("qdbus-qt6 org.kde.kglobalaccel /component/kwin org.kde.kglobalaccel.Component.invokeShortcut 'Window Quick Tile Right'")
    wait(1)
    pointer(v, left[2] - 6, 700)                                      # the pointer first, or KWin sees the press at the place before
    wait(1)
    pointer(v, left[2] - 6, 700, True)
    pointer(v, left[2] - 6, 700, False)
    wait(1)
    beside = {k: (w["frame"], w["active"]) for k, w in windows_of(v).items() if k[:6] in ("A norm", "A very")}
    v.r.check(beside[normal][1] and [960, 0, 960] in [f[:3] for f, _ in beside.values()], f"with another window beside it, used last, a press on its scroll bar 6 points before the dividing line is its own: {beside}")

    in_kwin(v, "workspace.activeWindow = workspace.stackingOrder.find(w => w.caption === 'Small');")
    small = windows_of(v)["Small"]["frame"]
    x, y = small[0] + small[2] - 20, small[1] + 20
    pointer(v, x, y)
    wait(1)
    v.picture("windows-08-the-pointer-on-close")
    pointer(v, x, y, True)
    pointer(v, x, y, False)
    wait(2)
    v.r.check("Small" not in windows_of(v), "a press on the cross closes the window")

    colors = {}
    for look, name in ((LOOKS[1], "light"), (LOOKS[0], "dark")):
        v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {look}")
        wait(8)
        for chosen in "A question", normal:                                            # with the keyboard, and without it
            in_kwin(v, f"workspace.activeWindow = workspace.stackingOrder.find(w => w.caption === '{chosen}');")
            wait(1)
            x, y = windows_of(v)["A question"]["frame"][:2]
            colors[name] = (*colors.get(name, ()), tuple(points(v, [x + 180, y + 4, 1, 1])))
        if name == "light":
            v.picture("windows-09-light")
    v.r.check(colors == {"light": ((255, 255, 255), (243, 245, 248)), "dark": ((26, 28, 33), (32, 35, 42))}, f"the title bars of open windows change with light and dark: {colors}")
    v.out("cp ~/.config/kwinrc ~/lab-kwinrc")            # and not "kwriteconfig6 --delete", which writes that the account wants no frame of the look
    v.out("kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key library org.kde.breeze; qdbus-qt6 org.kde.KWin /KWin reconfigure; sleep 2")
    for look in LOOKS[1], LOOKS[0]:
        v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {look}")
        wait(5)
    v.r.check((frame := v.answer(which)) == "org.kde.breeze", f"somebody who has chosen another frame keeps it when light and dark change: {frame}")
    v.out("cp ~/lab-kwinrc ~/.config/kwinrc; qdbus-qt6 org.kde.KWin /KWin reconfigure; sleep 2")
    v.out("systemd-run --user -q --collect --unit=lab-preview --setenv=QT_WAYLAND_DISABLE_FIXED_POSITIONS=1 /usr/libexec/kwin-tabbox-preview /usr/share/kwin/tabbox/thumbnail_grid/contents/ui/main.qml")
    wait(5)
    v.picture("windows-10-the-preview-of-alt-tab")
    v.r.check(v.answer("systemctl --user is-active lab-preview; systemctl --user stop lab-preview") == "active", "the settings can show a preview of Alt+Tab")
    v.out("systemd-run --user -q --collect --unit=lab-page dolphin; systemd-run --user -q --collect --unit=lab-page-2 systemsettings kcm_kwindecoration")
    wait(12)
    v.picture("windows-10-files-and-settings")
    v.out("systemctl --user stop lab-page lab-page-2")
    v.out("systemd-run --user -q --collect --unit=lab-page tgos-dashboard")
    wait(15)
    v.picture("windows-10-beside-a-program-with-its-own-frame")
    v.out("systemctl --user stop lab-page")
    for scale in "1.25", "2", "1":
        v.out(f"systemd-run --user -q --wait --collect kscreen-doctor output.1.scale.{scale}")
        wait(6)
        if scale != "1":
            v.picture(f"windows-11-scale-{scale}")
    v.r.check(windows_of(v)["A question"]["inside"][1] - windows_of(v)["A question"]["frame"][1] == 40, "after other sizes of everything the title bar is the same as before")

    in_kwin(v, settle)
    cost: dict = {}
    for _ in range(3):
        for library in "org.tgos.frame", "org.kde.breeze":
            v.out(f"kwriteconfig6 --file kwinrc --group org.kde.kdecoration2 --key library {library}; qdbus-qt6 org.kde.KWin /KWin reconfigure; sleep 2")
            for what, step in WORK.items():
                code = f"const w = workspace.stackingOrder.find(w => w.caption === '{normal}'); let i = 0; const t = new QTimer(); t.interval = 16; t.timeout.connect(() => {{ if (++i > 200) {{ t.stop(); return; }} {step} }}); t.start();"
                time_of = "awk '{print ($14 + $15) * 10}' /proc/$(pgrep -u tgos -x kwin_wayland)/stat"
                first = v.answer(time_of)
                in_kwin(v, code)
                wait(5)
                cost.setdefault(what, {}).setdefault(library, []).append(int(v.answer(time_of)) - int(first))
    v.out("cp ~/lab-kwinrc ~/.config/kwinrc; qdbus-qt6 org.kde.KWin /KWin reconfigure; sleep 2")
    v.r.check((frame := v.answer(which)) == "org.tgos.frame", f"and the account has the look's frame again: {frame}")
    for what, by in cost.items():
        ours, kdes = (min(by[x]) for x in ("org.tgos.frame", "org.kde.breeze"))
        v.r.check(0 < ours <= 1.25 * kdes + 50, f"200 changes of {what} cost KWin no more than with KDE's own frame: {ours} ms, with KDE's {kdes} ms of {by}")

    # "Watching absolute paths": KWin says it of every program that brings its own colors, KDE's too
    said = v.answer("journalctl --user -b --no-pager -o cat _COMM=kwin_wayland | grep -viE 'lab-[0-9]+|Watching absolute paths is not supported' | grep -iE 'tgos|frame|decoration|tabbox|outline|effect|qml|script|TypeError|ReferenceError|Unknown File' | sort | uniq -c | sort -rn | head -40")
    v.r.check(not re.search(r"(?i)error|fail|invalid|cannot|could not|undefined|binding loop|unable|unavailable|is not|not initialized|required property|broken", said), "KWin has nothing to say against the look's files" + (f":\n{said}" if said else ""))
    ended = "coredumpctl -q --no-pager list 2>/dev/null; systemctl --user show -p NRestarts --value plasma-kwin_wayland.service | grep -vx 0"
    v.r.check(not (fell := v.answer(ended)), "KWin has run from the login to now" + (f":\n{fell}" if fell else ""))

    v.off()
    v.start(start)
    folder = "/usr/lib64/qt6/plugins/org.kde.kdecoration3"
    v.out(f"mkdir /tmp/lab-frames; cp {folder}/org.kde.*.so /tmp/lab-frames/; sudo chcon -R --reference={folder} /tmp/lab-frames; sudo mount --bind /tmp/lab-frames {folder}")
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(1920, 1080)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "without the frame's file, as in an older version: the desktop is open")
    v.out("systemd-run --user -q --collect --unit=lab-windows python3 ~/lab-windows.py")
    wait(8)
    v.picture("windows-12-without-the-file")
    v.r.check((frame := v.answer(which)) == "org.kde.breeze", f"and the windows have KDE's own: {frame}")
    v.verdict()


THE_COLORS = r"""
import sys
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk
GLib.set_prgname("lab-colors")
title, color, frame = sys.argv[1:4]
w = Gtk.Window(title=title)
w.set_default_size(720, 430)
if frame == "none":                                       # as Steam: the program moves its window itself, and it has neither a frame nor a shadow
    w.set_decorated(False)
    w.add_events(1 << 8)
    w.connect("button-press-event", lambda _, e: e.y < 60 and w.begin_move_drag(e.button, int(e.x_root), int(e.y_root), e.time))
inside = Gtk.DrawingArea()
inside.connect("draw", lambda _, c: (c.set_source_rgb(*(int(x) / 255 for x in color.split(","))), c.paint()))
w.add(inside)
w.show_all()
Gtk.main()
"""
COLORS, BIG = {"Green": "0,170,0", "Blue": "0,0,200", "Red": "255,0,0"}, (3840, 2160)
# where the three are at first: halves and quarters of the screen, and the three columns that KDE has as its own places for windows
BESIDE = {"halves": {"Green": "Left", "Blue": "", "Red": "Right"}, "quarters": {"Green": "TopRight", "Blue": "BottomRight", "Red": "Left"}, "columns": {"Green": 0, "Blue": 1, "Red": 2}}


def red_elsewhere(wide: int, high: int, data: bytes) -> tuple[int, int, tuple[int, int, int, int] | None]:
    """How many points of the screen are red, how many are missing for a full rectangle around them, and that rectangle. The red window is one, so a number much larger than its corners and the pointer says that there is red beside it."""
    planes = [data[c::3].translate(bytes(int(v > 60) if c == 0 else int(v < 40) for v in range(256))) for c in range(3)]
    red = (int.from_bytes(planes[0], "big") & int.from_bytes(planes[1], "big") & int.from_bytes(planes[2], "big")).to_bytes(len(planes[0]), "big")
    rows = [(y, line) for y in range(high) if (line := red[y * wide:(y + 1) * wide]).count(1) > 4]
    if not rows:
        return 0, 0, None
    left, right = min(line.find(1) for _, line in rows), max(line.rfind(1) for _, line in rows) + 1
    count = sum(line.count(1) for _, line in rows)
    return count, (right - left) * (rows[-1][0] + 1 - rows[0][0]) - count, (left, rows[0][0], right, rows[-1][0] + 1)


def differ(first: bytes, second: bytes, wide: int, high: int, by: int = 8) -> tuple[int, tuple[int, int, int, int] | None]:
    """How many points of two pictures are not the same by more than BY, and where."""
    count, box = 0, None
    for y in range(high):
        a, b = first[3 * wide * y:3 * wide * (y + 1)], second[3 * wide * y:3 * wide * (y + 1)]
        if a == b:
            continue
        at = {i // 3 for i, (p, q) in enumerate(zip(a, b)) if abs(p - q) > by}
        if at:
            count += len(at)
            box = (min(at), y, max(at) + 1, y + 1) if box is None else (min(box[0], *at), box[1], max(box[2], max(at) + 1), y + 1)
    return count, box


@case("KI-621", 25)
def a_dragged_window_leaves_no_trail(v: Edge):
    """A window that is dragged out of its place beside others leaves nothing of itself on them, on a screen of 3840 by 2160 at 175 %: halves, quarters and KDE's three columns; with the system's frame, and as Steam has its window, through Xwayland
    and without a frame. While it moves, the picture that is on the screen has the window in one place only. When it rests, the picture is the same as one that KWin draws anew as a whole. All of it again with a color profile, with which KWin
    draws the picture first and converts it afterward."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          f"{WELCOMED}; mkdir -p ~/.config/environment.d; printf 'KWIN_COMPOSE=O2\\n' > ~/.config/environment.d/lab.conf; kwriteconfig6 --file kwinrc --group Plugins --key blurEnabled true; "      # behind the three windows the welcome would keep a line of the red one (KI-622)
          f"echo {base64.b64encode(THE_COLORS.encode()).decode()} | base64 -d > ~/lab-colors.py")
    v.off()
    v.start(f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE}")
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(*BIG)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(25)
    v.out("systemd-run --user -q --wait --collect kscreen-doctor output.1.scale.1.75")
    wait(8)
    wide, high, _ = v.screen()
    said = v.answer("systemd-run --user -q --pipe --wait --collect kscreen-doctor -o | sed 's/\\x1b\\[[0-9;]*m//g' | grep -iE 'geometry|scale|icc|power|hdr' | head -8")
    v.r.check((wide, high) == BIG and "1.75" in said, f"the screen has {wide} by {high} points: {said}")
    bar, whole = high - high * 170 // 2160, wide * high                   # the bar with its clock is left out
    window, beside, few = whole // 400, whole // 700, whole // 41000      # red points that are the window; too many to be missing at its corners and under the pointer; and more than the pointer's edge
    chance, seen, trails, stays, stuck = random.Random(1), 0, [], [], []

    def anew() -> None:
        """KWin draws the whole screen."""
        v.out("for x in unloadEffect loadEffect; do qdbus-qt6 org.kde.KWin /Effects org.kde.kwin.Effects.$x highlightwindow; done")
        time.sleep(1.5)

    def drag(name: str, place: dict) -> None:
        nonlocal seen
        in_kwin(v, "const at = %s; const all = workspace.stackingOrder.filter(w => at[w.caption] !== undefined); all.forEach((w, i) => { w.setMaximize(false, false); w.tile = null; w.frameGeometry = {x: 200 + i * 250, y: 150 + i * 120, width: 720, height: 430}; });"
                   % json.dumps(place))
        wait(1)
        say = in_kwin(v, "const at = %s; const columns = workspace.rootTile(workspace.activeScreen, workspace.currentDesktop).tiles; for (const w of workspace.stackingOrder.filter(w => at[w.caption] !== undefined).sort((a, b) => a.caption === 'Red' ? 1 : -1)) "
                         "{ workspace.activeWindow = w; if (typeof at[w.caption] === 'number') w.tile = columns[at[w.caption]]; else if (at[w.caption]) workspace['slotWindowQuickTile' + at[w.caption]](); const g = w.frameGeometry; "
                         "say([w.caption, g.x, g.y, g.width, g.height].join(' ')); }" % json.dumps(place))
        wait(2)
        red = lambda: next(x["frame"] for k, x in windows_of(v).items() if k == "Red")
        frame = red()
        v.r.say(f"{name}: {say}; the red one is at {frame}")
        if frame[2] == 720:
            stuck.append(f"{name}: it never had its place beside the others: {frame}")
        point = 1.75 / 2                                                   # pointer() counts in a screen of 1920 by 1080
        x, y = (frame[0] + frame[2] * 0.4) * point, (frame[1] + 18) * point
        pointer(v, x, y)
        time.sleep(0.5)
        pointer(v, x, y, True)
        for leg in range(4):
            to, steps = (chance.uniform(250, 1650), chance.uniform(120, 850)), chance.choice((8, 16, 30))
            stops = set(chance.sample(range(2, steps), 2))
            for i in range(1, steps + 1):
                pointer(v, x + (to[0] - x) * i / steps, y + (to[1] - y) * i / steps)
                if i in stops:
                    w, h, data = v.screen()
                    count, free, box = red_elsewhere(w, bar, data[:3 * w * bar])
                    seen += count > window
                    if free > beside and count > window:
                        trails.append(f"{name}, {leg}.{i}: {count} red points in {box}, {free} more are not")
                        if len(trails) < 4:
                            keep(v, f"trail-{len(trails)}-in-motion", (w, h, data))
            x, y = to
            time.sleep(1.2)
            last, frame = frame, red()
            if frame[2] != 720 or frame[:2] == last[:2]:
                stuck.append(f"{name}, {leg}: from {last} to {frame}")
            before = v.screen()[2][:3 * wide * bar]
            anew()
            after = v.screen()[2][:3 * wide * bar]
            count, box = differ(before, after, wide, bar)
            v.r.say(f"{name}, {leg}: at rest {count} points are not as KWin draws them anew" + (f", {box}" if count else ""))
            if count > few:
                stays.append(f"{name}, {leg}: {count} points in {box}")
                if len(stays) < 4:
                    keep(v, f"trail-stays-{len(stays)}", (wide, bar, before))
        pointer(v, x, y, False)
        wait(1)

    for colors in "as it comes", "with a color profile":
        if colors != "as it comes":
            profile = v.answer("ls /usr/share/color/icc/colord/AdobeRGB1998.icc /usr/share/color/icc/colord/*.icc 2>/dev/null | head -1")
            v.r.say(v.out(f"systemd-run --user -q --pipe --wait --collect kscreen-doctor output.1.iccprofile.{profile} output.1.colorProfileSource.ICC 2>&1"))
            wait(5)
            has = v.answer("systemd-run --user -q --pipe --wait --collect kscreen-doctor -o | sed 's/\\x1b\\[[0-9;]*m//g' | grep -iE 'icc|color|power' | head -8")
            v.r.check(Path(profile).name in has, f"the screen has the color profile: {has}")
        for kind, how in (("the system's frame", "GDK_BACKEND=wayland {} system"), ("no frame, through Xwayland", "GDK_BACKEND=x11 {} none")):
            for title, color in COLORS.items():
                v.out(f"systemd-run --user -q --collect --unit=lab-{title.lower()} --setenv={how.split()[0]} python3 ~/lab-colors.py {title} {color} {how.split()[-1]}; sleep 1")
            wait(6)
            for name, place in BESIDE.items():
                drag(f"{colors}, {kind}, {name}", place)
            v.picture(f"trail-{'plain' if colors == 'as it comes' else 'profile'}-{how.split()[-1]}")
            v.out("systemctl --user stop lab-green lab-blue lab-red")
            wait(2)
    v.r.check(not stuck, f"each drag takes the red window out of its place and moves it: {'; '.join(stuck[:6]) or 'all did'}")
    v.r.check(seen > 60, f"the red window was seen in {seen} pictures")
    v.r.check(not trails, f"in none of them there is red beside the window: {'; '.join(trails) or 'none'}")
    v.r.check(not stays, f"and at rest nothing of it is left: {'; '.join(stays) or 'nothing'}")
    v.verdict()


# What a small window of a program says, and a press on one of its buttons, as a screen reader does both
WINDOW_READER = SCREEN_READER[:SCREEN_READER.index("desktop, seen")] + r"""
import re
seen = [x for i in range(A.get_desktop(0).get_child_count()) if (program := A.get_desktop(0).get_child_at_index(i)) and re.search(sys.argv[1], program.get_name() or "") for x in below(program)
        if x.get_state_set().contains(A.StateType.SHOWING) and x.get_name()]
if len(sys.argv) == 2:
    print(*dict.fromkeys(" ".join(x.get_name().split()) for x in seen), sep="|")
else:
    print(next((x.do_action(0) for x in seen if x.get_name() == sys.argv[2] and x.get_n_actions()), None))
"""
STAND_IN, FIREFOX = "web-browser|zz.tgos.Browser", "flatpak info --system org.mozilla.firefox"
# the files that people have, and which program opens each
EVERYDAY = (("photo.jpg", "koko", "Photos"), ("clip.mp4", "haruna", "Videos"), ("song.flac", "elisa", "Music"), ("letter.pdf", "okular", "PDF Viewer"), ("notes.txt", "kwrite", "Text Editor"))
SAMPLES = """mkdir -p ~/lab; cd ~/lab; magick -size 1600x1000 gradient:'#3b82e0'-'#101418' photo.jpg
ffmpeg -loglevel error -y -f lavfi -i testsrc2=duration=60:size=1280x720:rate=30 -f lavfi -i sine=frequency=440:duration=60 -c:v libopenh264 -pix_fmt yuv420p -c:a aac clip.mp4 || ffmpeg -loglevel error -y -f lavfi -i testsrc2=duration=60:size=1280x720:rate=30 -c:v mpeg4 clip.mp4
ffmpeg -loglevel error -y -f lavfi -i sine=frequency=330:duration=60 -metadata title='Night Drive' -metadata artist='The Lab' -metadata album='Test Songs' song.flac
magick -size 1240x1754 xc:white -pointsize 60 -annotate +120+200 'A letter' letter.pdf; echo 'Milk, bread, apples' > notes.txt
for x in Acme-Setup-1.2.exe EpicInstaller-18.6.0.msi tool_1.0_amd64.deb report.docx; do echo x > $x; done; mkdir -p ~/Music ~/Pictures; cp song.flac ~/Music; cp photo.jpg ~/Pictures; ls"""


def small_window(v: Edge, name: str, *press: str) -> str:
    return v.answer(f"python3 -W ignore ~/lab-window.py {shlex.quote(name)} {' '.join(map(shlex.quote, press))}", 60)


def opens(v: Edge, what: str, unit: str = "lab-open") -> None:
    v.out(f"systemctl --user reset-failed {unit} 2>/dev/null; systemd-run --user -q --collect --unit={unit} kde-open {shlex.quote(what)}")


class Hotel(http.server.BaseHTTPRequestHandler):
    """The Wi-Fi of a hotel: each address leads to its page until somebody has agreed there. The page loads itself anew every few seconds. LOADED: who asked for what."""
    agreed, loaded = False, []

    def do_GET(self):
        page = b"OK" if self.path == "/online" and Hotel.agreed else b"<title>Hotel</title><meta http-equiv=refresh content=4><h1>Welcome to the hotel</h1><button>Connect</button>"
        self.send_response(200)
        self.send_header("Content-Type", "text/plain" if page == b"OK" else "text/html")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)
        Hotel.loaded.append((self.path, self.headers.get("User-Agent", "")))

    def log_message(self, *_):
        pass


@case("D-530", 60)
def the_everyday_programs_of_a_new_pc(v: Edge):
    """The first evening with TGOS: the PC is offline at the first sign-in, a link says what is missing, and Firefox comes by itself with the connection. It stays away when somebody has removed it, and over
    a metered connection it waits for a press. The page of a hotel's Wi-Fi opens without a browser. Photos, videos, music, PDF files and notes open in their programs, an installer for Windows gets an answer,
    and what a player has no use for is neither in the start menu nor in Settings. Pictures in dark and light."""
    offline = "sudo nft add table inet lab; sudo nft 'add chain inet lab out { type filter hook output priority 0; }'; sudo nft add rule inet lab out oif != lo tcp sport != 22 drop; sudo nft add rule inet lab out oif != lo meta l4proto != tcp drop"
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          "mkdir -p ~/.config/environment.d; printf 'KWIN_COMPOSE=O2\\nQT_LINUX_ACCESSIBILITY_ALWAYS_ON=1\\n' > ~/.config/environment.d/lab.conf; "
          f"echo {base64.b64encode(SCREEN_READER.encode()).decode()} | base64 -d > ~/lab-reader.py; echo {base64.b64encode(WINDOW_READER.encode()).decode()} | base64 -d > ~/lab-window.py; "
          f"echo {base64.b64encode(offline.encode()).decode()} | base64 -d | sudo tee /etc/lab-offline.sh >/dev/null; "
          "printf '[Unit]\\nBefore=network-pre.target\\nWants=network-pre.target\\nDefaultDependencies=no\\nAfter=local-fs.target\\n[Service]\\nType=oneshot\\nExecStart=/usr/bin/bash /etc/lab-offline.sh\\n[Install]\\nWantedBy=multi-user.target\\n' | sudo tee /etc/systemd/system/lab-offline.service >/dev/null; sudo systemctl enable lab-offline.service")
    v.r.say(v.out(SAMPLES))
    v.off()
    screen_and_sound = f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE} -audiodev none,id=snd -device usb-audio,audiodev=snd"
    v.start(screen_and_sound)
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(1920, 1080)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(40)
    v.picture("apps-01-first-desktop")

    def pinned(when: str, browser: str) -> None:
        keys(v, 0.1, "meta_l")
        wait(4)
        v.picture(f"apps-{when}-menu")
        shown = [k for k, x in heard(v).items() if x[0] == "button"]
        missing = {browser, "Files", "Steam", "Lutris", "Store", "Settings", "Photos", "Videos", "Music", "Calculator", "Screenshot", "Security"} - set(shown)
        v.r.check(not missing and len({"Web Browser", "Firefox"} & set(shown)) == 1, f"the start menu has the two rows and one browser, {browser}" + (f"; missing: {sorted(missing)} of {shown}" if missing else ""))
        keys(v, 0.1, "esc")
        wait(2)

    in_the_bar = "grep -h ^launchers= ~/.config/plasma-org.kde.plasma.desktop-appletsrc"
    v.r.check(v.answer(in_the_bar).startswith("launchers=preferred://browser,preferred://filemanager,"), f"the browser's place is the first in the bar: {v.answer(in_the_bar)}")
    pinned("01", "Web Browser")
    v.r.say(v.answer("nmcli networking connectivity check; journalctl -b --no-pager -o cat -t tgos-apps; ls ~/.config/tgos"))
    v.r.check(v.yes("test -e ~/.config/tgos/browser-wanted") and not v.yes(FIREFOX), "a new PC wants a browser and has none")
    opens(v, "https://example.org/")
    wait(8)
    v.picture("apps-02-offline")
    said = small_window(v, STAND_IN)
    v.r.check("You're offline" in said and "Open Network Settings" in said, f"without a connection a link says so: {said}")
    said = v.answer("gio mime x-scheme-handler/https | head -1")
    v.r.check("zz.tgos.Browser.desktop" in said, f"a link in a program made with GTK, as the dashboard, goes to the same window: {said}")
    since = time.time()
    v.out("sudo systemctl disable lab-offline.service; sudo nft delete table inet lab; sudo nmcli networking connectivity check")
    for i in range(80):
        if v.yes(FIREFOX):
            break
        if i in (3, 8):
            v.picture(f"apps-03-getting-{i}")
            v.r.say(small_window(v, STAND_IN))
        time.sleep(15)
    v.r.check(v.yes(FIREFOX), f"Firefox has come by itself, {time.time() - since:.0f} seconds after the connection: " + v.answer("flatpak list --app --columns=application,installation; du -sh /var/lib/flatpak | cut -f1"))
    wait(25)
    v.picture("apps-04-firefox")
    v.r.check(v.yes("pgrep -f /app/lib/firefox") and not v.yes("test -e ~/.config/tgos/browser-wanted"), "and it opened the link that was waiting, and nothing waits anymore")
    pinned("04", "Firefox")
    said = v.answer("systemd-run --user -q --pipe --wait --collect sh -c 'xdg-settings get default-web-browser; xdg-mime query default text/html'")          # as a program of the desktop, which knows Flatpak's folders
    v.r.check(set(said.split()) == {"org.mozilla.firefox.desktop"}, f"it is the browser for links and pages: {' '.join(said.split())}")
    said = v.answer("systemd-run --user -q --pipe --wait --collect flatpak run --command=env org.mozilla.firefox | grep SYNTHESIZED")
    v.r.check(said == "QT_NO_SYNTHESIZED_BOLD=1", f"a program from Flathub gets the rule for bold letters too (D-564): {said}")
    v.out("systemd-run --user -q --collect --unit=lab-page python3 -u -m http.server -d ~/lab -b 127.0.0.1 8098; sleep 2")
    opens(v, "http://127.0.0.1:8098/a-link-from-a-program")
    wait(12)
    v.r.check(v.answer("journalctl --user -b --no-pager -o cat -u lab-page | grep -c 'GET /a-link-from-a-program'") not in ("", "0"), "a link from another program opens in it")

    v.out("flatpak kill org.mozilla.firefox; sudo flatpak uninstall --system -y --noninteractive org.mozilla.firefox", 600)
    wait(150)                                                          # longer than the timer
    v.picture("apps-05-removed")
    v.r.check(not v.yes(FIREFOX) and not v.yes("systemctl --user is-active tgos-browser.service"), "a browser that somebody removed doesn't come back by itself")
    line = v.answer("nmcli -t -f NAME connection show --active | grep -vx lo | head -1")
    v.out(f"sudo nmcli connection modify {shlex.quote(line)} connection.metered yes; sudo nmcli device reapply \"$(nmcli -t -f DEVICE,TYPE device | grep ethernet | head -1 | cut -d: -f1)\"")
    opens(v, "https://example.org/")
    wait(8)
    v.picture("apps-06-no-browser")
    v.r.check("Get Firefox" in small_window(v, STAND_IN), "the button says what there is to do")
    small_window(v, STAND_IN, "Get Firefox")
    wait(4)
    v.picture("apps-06-metered")
    said = small_window(v, STAND_IN)
    v.r.check("Download Firefox?" in said and v.answer("busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager Metered") == "u 1", f"a metered connection is asked for first: {said}")
    pressed = small_window(v, STAND_IN, "Not Now")
    wait(3)
    left = v.answer("pgrep -fa '[l]ibexec/tgos/web-browser'")
    v.r.check(not left, "“Not Now” closes the window and ends the program" + (f": {left}; the press: {pressed}; {small_window(v, STAND_IN)}; " + v.answer("journalctl --user -b --no-pager -o cat -u lab-open | tail -5") if left else ""))
    v.out(f"sudo nmcli connection modify {shlex.quote(line)} connection.metered no; sudo nmcli device reapply \"$(nmcli -t -f DEVICE,TYPE device | grep ethernet | head -1 | cut -d: -f1)\"")

    with a_web_server(Hotel) as wifi:
        Hotel.agreed, Hotel.loaded, there = False, [], f"http://10.0.2.2:{wifi.server_port}"
        v.out(f"printf '[connectivity]\\nuri={there}/online\\nresponse=OK\\ninterval=300\\n' | sudo tee /etc/NetworkManager/conf.d/99-lab.conf >/dev/null; sudo systemctl reload NetworkManager; sleep 5")
        now = v.answer("sudo nmcli networking connectivity check")
        v.r.check(not v.yes(FIREFOX), "and nothing was downloaded after “Not Now”")
        opens(v, there + "/")
        wait(5)
        small_window(v, STAND_IN, "Get Firefox")
        wait(12)
        v.picture("apps-07-hotel")
        v.r.check(now == "portal" and any("WebKit" in who for _, who in Hotel.loaded), f"the page of a Wi-Fi opens without a browser (the network is {now!r}): {small_window(v, STAND_IN + '|WebKit')}; loaded: {Hotel.loaded[-3:]}")
        Hotel.agreed = True
        for _ in range(60):                                            # a quick download is over in a few seconds, and the window closes with it
            said = small_window(v, STAND_IN)
            if "Getting Firefox" in said or v.yes(FIREFOX):
                break
            time.sleep(1)
        v.r.check("Getting Firefox" in said or v.yes(FIREFOX), f"and once somebody has agreed there, the download begins: {said or 'Firefox is there already'}")
        small_window(v, STAND_IN, "Cancel")
        wait(5)
        if v.yes(FIREFOX):                                             # the steps after this one are about a PC without a browser
            v.out("flatpak kill org.mozilla.firefox; sudo flatpak uninstall --system -y --noninteractive org.mozilla.firefox", 600)
        v.out("sudo rm /etc/NetworkManager/conf.d/99-lab.conf; sudo systemctl reload NetworkManager; pkill -f '[l]ibexec/tgos/web-browser'; rm -f ~/.config/tgos/browser-wanted; sudo nmcli networking connectivity check")

    choose = "systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a "
    for look, color in zip(LOOKS, ("dark", "light"), strict=True):
        v.out(choose + look)
        wait(8)
        pinned(f"08-{color}", "Web Browser")
        for file, process, name in EVERYDAY:
            opens(v, f"/home/{v.answer('id -un')}/lab/{file}", f"lab-{process}")
            wait(12)
            v.picture(f"apps-08-{name.split()[0].lower()}-{color}")
            v.r.check(file in v.answer(f"tr '\\0' ' ' < /proc/$(pgrep -nx {process})/cmdline"), f"{file} opens in {name} ({color})")
            v.out(f"pkill -x {process}")
        v.out("systemd-run --user -q --collect --unit=lab-kalk kalk")
        wait(8)
        v.picture(f"apps-08-calculator-{color}")
        v.r.check(v.yes("pgrep -x kalk"), f"Calculator opens ({color})")
        v.out("pkill -x kalk")
        for file, title in (("EpicInstaller-18.6.0.msi", "Play your Epic games with Heroic"), ("tool_1.0_amd64.deb", "This app is made for a different Linux"), ("report.docx", "LibreOffice opens this file")):
            opens(v, f"/home/{v.answer('id -un')}/lab/{file}")
            wait(6)
            v.picture(f"apps-09-{file.split('-')[0].split('_')[0].split('.')[0].lower()}-{color}")
            said = small_window(v, "open-installer|zz.tgos.Installer")
            v.r.check(title in said, f"{file}: {said}")
            v.out("pkill -f '[l]ibexec/tgos/open-installer'")
    v.out(choose + LOOKS[0])
    opens(v, f"/home/{v.answer('id -un')}/lab/tool_1.0_amd64.deb")
    wait(6)
    small_window(v, "open-installer|zz.tgos.Installer", "Search the Store for “tool”")
    wait(40)
    v.picture("apps-10-store-search")
    v.r.check(v.yes("pgrep -f '[b]azaar'"), "the button opens the Store: " + small_window(v, "[Bb]azaar"))
    v.out("pkill -f '[b]azaar'")

    keys(v, 0.1, "meta_l")
    wait(4)
    press(v, "All apps")
    v.picture("apps-11-all-apps")                                     # the list holds only the rows in sight, so the names are asked for one by one
    keys(v, 0.1, "esc")                                                # back to what is pinned
    keys(v, 0.1, "esc")
    wait(1)
    for words, name, there in (("pdf", "PDF Viewer", True), ("text", "Text Editor", True), ("calc", "Calculator", True), ("code", "Code Editor", False), ("bold", "Bold Brew", False),
                               ("sms", "KDE Connect SMS", False), ("add", "Add an App", False)):
        keys(v, 0.1, "meta_l")
        wait(3)
        for key in words:
            keys(v, 0.05, key)
        wait(3)
        found = [k for k, x in heard(v).items() if x[0] == "button"]
        v.r.check((name in found) == there, f"a search for “{words}” in the start menu {'finds' if there else 'does not show'} {name}" + ("" if (name in found) == there else f": {found}"))
        keys(v, 0.1, "esc")
        keys(v, 0.1, "esc")
        wait(1)
    asked = "qdbus-qt6 org.kde.kded6 /kded org.kde.kded6."
    v.r.check(v.answer(asked + "isModuleAutoloaded donationmessage") == "false" and "donationmessage" not in v.answer(asked + "loadedModules"), "KDE doesn't ask for a donation")
    v.out("systemd-run --user -q --collect --unit=lab-settings systemsettings kcm_lookandfeel")
    wait(12)
    v.picture("apps-12-looks")
    v.r.say(small_window(v, "systemsettings"))
    v.out("systemctl --user stop lab-settings")
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null")
    v.r.check(not fell, "no program has crashed" + (f":\n{fell}" if fell else ""))


@case("D-530 KI-670", 40)
def packages_of_ones_own_beside_the_everyday_programs(v: Edge):
    """The everyday programs are packages of the image. rpm-ostree has to take them for a part of the system: a package that somebody adds comes on top of them, mpv with its library from the image among them, and one of the
    five can be left out and brought back."""
    ours = ("koko", "haruna", "elisa-player", "okular", "kalk", "mpv-libs")

    def there(*names: str) -> list[str]:
        return [x for x in v.answer("rpm -q --qf '%{NAME}\\n' " + " ".join(names) + " | grep -v ' '; echo end").split("\n") if x != "end"]

    def change(words: str) -> str:
        return v.out(f"sudo rpm-ostree {words} 2>&1 | tail -8", 1800)

    v.r.check(there(*ours) == list(ours), "the five programs are packages of the running system")
    changed = v.answer(f"rpm -V --nomtime {' '.join(ours)}; echo end").split("\n")[:-1]      # an image has one time for all its files
    v.r.check(all(x.endswith((".desktop", ".metainfo.xml")) or "/usr/share/okular/pics/tool-" in x for x in changed), f"none of their files was changed but the names in the start menu and the pictures of PDF Viewer's tools: {changed}")
    commit = v.answer("sudo ostree admin status | sed -n 's/^\\* [^ ]* \\([0-9a-f]*\\)\\..*/\\1/p'")
    listed = v.answer(f"rpm-ostree db list {commit} | awk '{{print $1}}' | grep -cE '^({'|'.join(ours)})-[0-9]'")
    v.r.check(listed == str(len(ours)), f"rpm-ostree lists them as the system's own: {listed} of {len(ours)}")
    v.r.say(change("install cowsay"))
    said = change("install mpv")
    mpv = "error" not in said
    v.r.say(said)
    v.restart()
    now = there("cowsay", *(("mpv",) if mpv else ()), *ours)
    v.r.check(now == ["cowsay", *(["mpv"] if mpv else []), *ours], f"added packages stand beside them after the restart: {now}")
    v.r.check(mpv or "mpv-libs" in said, f"mpv {'came along' if mpv else 'waits for the next base, and rpm-ostree says why'}")
    v.r.say(change("override remove kalk"))
    v.restart()
    now = there("cowsay", *ours)
    v.r.check(now == ["cowsay", *(x for x in ours if x != "kalk")] and not v.yes("test -e /usr/share/applications/org.kde.kalk.desktop"), f"one of the five can be left out: {now}")
    v.r.say(change("override reset kalk"))
    v.restart()
    now = there("cowsay", *ours)
    v.r.check(now == ["cowsay", *ours], f"and it comes back: {now}")


# the language, the keys of a word on a keyboard for English and which characters a word in it is made of
KOREAN = ("ko_KR.UTF-8", ("g", "k", "s", "r", "m", "f"), "\ud55c\uae00")
TYPED = (("ja_JP.UTF-8", ("n", "i", "h", "o", "n", "n"), "\u65e5\u672c|\u306b\u307b\u3093"), KOREAN, ("zh_CN.UTF-8", ("n", "i", "h", "a", "o"), "\u4f60\u597d"), KOREAN)


def next_language(v: Edge, steps: int) -> None:
    """The Windows key is held, and the space bar pressed STEPS times."""
    def key(down: bool, name: str) -> None:
        v.qmp("input-send-event", events=[{"type": "key", "data": {"down": down, "key": {"type": "qcode", "data": name}}}])
        time.sleep(0.2)
    key(True, "meta_l")
    for _ in range(steps):
        key(True, "spc")
        key(False, "spc")
    key(False, "meta_l")
    time.sleep(1)


@case("D-532", 45)
def typing_japanese_korean_and_chinese(v: Edge):
    """An account whose language is one of the three signs in, opens the text editor and types a word: the characters are in the file. Its input method starts for the first time with each of them. Then the Chinese account gets
    Korean as well: it is in the list of input methods, and how far the keys reach it is only written down: IBus goes to and fro between the last two, and to the third when the space bar is pressed twice with the Windows key held. An account from before keeps the programs that opened its files."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; mkdir -p ~/.config/environment.d ~/.local/share/applications; "
          "printf 'KWIN_COMPOSE=O2\\n' > ~/.config/environment.d/lab.conf; printf '#!/bin/sh\\necho \"$@\" >> ~/lab-player\\n' > ~/lab-player.sh; chmod +x ~/lab-player.sh; "
          "printf '[Desktop Entry]\\nType=Application\\nName=Lab Player\\nExec=%s/lab-player.sh %%U\\nMimeType=video/mp4;image/jpeg;\\n' $HOME > ~/.local/share/applications/org.lab.Player.desktop; "
          "printf '[Containments][1]\\nplugin=org.kde.plasma.folder\\n' > ~/.config/plasma-org.kde.plasma.desktop-appletsrc")
    v.r.say(v.out(SAMPLES))
    for number, (language, word, characters) in enumerate(TYPED):
        # Plasma keeps the language of an account's first sign-in (KI-632), so the account gets another one as Settings gives it
        v.out(f"sudo localectl set-locale LANG={language}; rm -f ~/typed.txt; : > ~/typed.txt; kwriteconfig6 --file plasma-localerc --group Formats --key LANG {language}" + ("; dconf reset -f /desktop/ibus/; rm -rf ~/.config/ibus ~/.cache/ibus ~/.config/tgos/typing-*" if number in (1, 2) else ""))
        v.off()
        v.start(f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE}")
        wait(20)
        type_the_password(v)
        v.r.check(len(desktops_of(v, "tgos")) == 1, f"{language}: the desktop is open")
        wait(30)
        if not number:
            opens(v, f"/home/{v.answer('id -un')}/lab/clip.mp4")
            wait(6)
            v.r.check("clip.mp4" in v.answer("cat ~/lab-player; grep org.lab ~/.config/mimeapps.list"), "an account from before opens its videos with the program that it had")
            v.r.check(not v.yes("test -e ~/.config/tgos/browser-wanted"), "and nobody brings it a browser")
        v.r.say(v.answer("kreadconfig6 --file kwinrc --group Wayland --key InputMethod; pgrep -a ibus; ibus engine; gsettings get org.freedesktop.ibus.general preload-engines; systemctl --user show-environment | grep -E 'XMODIFIERS|^LANG='"))
        opens(v, f"/home/{v.answer('id -un')}/typed.txt")
        wait(12)

        def write(times: int) -> str:
            for key in word:
                keys(v, 0.05, key)
            v.picture(f"typing-{language[:2]}-{times}")
            keys(v, 0.05, "spc")
            keys(v, 0.05, "ret")
            keys(v, 0.05, "ctrl", "s")
            wait(3)
            return v.answer("cat ~/typed.txt")

        first = write(0)
        v.r.say(f"typed at once: {first!r}")
        for again in range(1, 4):
            if re.search(characters, first):
                break
            next_language(v, again)
            wait(3)
            v.picture(f"typing-{language[:2]}-switched-{again}")
            first = write(again)
        if number < 3:
            v.r.check(bool(re.search(characters, first)), f"{language}: a word in it can be typed: {first!r}")
        else:
            v.r.check("'hangul'" in (listed := v.answer("gsettings get org.freedesktop.ibus.general preload-engines")), f"a language that the account gets later is in the list too: {listed}")
            v.r.say(f"and the keys {'reach it' if re.search(characters, first) else 'do not reach it, as the third in the list'}: {first!r}")
        v.out("pkill -x kwrite")


HOW_FAST_IT_OPENS = r'''
import os, statistics, subprocess, sys, time
# ROUNDS PROGRAM... : milliseconds from the start of a program until its window has a picture, with the look's style and with KDE's, in turns
rounds, programs = int(sys.argv[1]), sys.argv[2:]
def opens(program, style):
    env = {**os.environ, "WAYLAND_DEBUG": "client"} | ({"QT_STYLE_OVERRIDE": style} if style else {})
    begin = time.monotonic()
    p = subprocess.Popen([program], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, errors="replace")
    window, took = False, None
    for line in p.stderr:
        window = window or "get_toplevel" in line
        if window and ".attach(wl_buffer" in line:
            took = (time.monotonic() - begin) * 1000
            break
        if time.monotonic() - begin > 60:
            break
    maps = open(f"/proc/{p.pid}/maps").read()
    p.kill(); p.stderr.close(); p.wait()
    return took, ("TGOS" if "/tgos6.so" in maps else "Breeze" if "/breeze6.so" in maps else "?")
for program in programs:
    seen = {"": [], "breeze": []}
    drawn = {}
    for turn in range(rounds + 1):
        for style in seen:
            took, drawn[style] = opens(program, style)
            if turn:                                   # the first ones read the files from the disk
                seen[style].append(took or 60000)
            time.sleep(0.3)
    print(program, drawn[""], round(statistics.median(seen[""])), drawn["breeze"], round(statistics.median(seen["breeze"])), flush=True)
'''
WORDS_OF_A_WINDOW = r"""
import sys
import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi as A

def below(x, depth=0):
    yield x
    for i in range(min(x.get_child_count(), 200) if depth < 40 else 0):
        try:
            child = x.get_child_at_index(i)
        except Exception:
            continue
        if child:
            yield from below(child, depth + 1)

# PROGRAM : each of its windows with its width, and what stands in it: from, to, "cut" when it does not end inside, the words
desktop, where = A.get_desktop(0), A.CoordType.WINDOW
for i in range(desktop.get_child_count()):
    program = desktop.get_child_at_index(i)
    for j in range(program.get_child_count() if program and sys.argv[1] in (program.get_name() or "") else 0):
        window = program.get_child_at_index(j)
        if not window or not window.get_state_set().contains(A.StateType.SHOWING):
            continue
        whole = window.get_extents(where)
        print("window", whole.width, whole.height, window.get_name(), sep="|")
        for x in below(window):
            place = x.get_extents(where)
            if x is not window and x.get_name() and x.get_state_set().contains(A.StateType.SHOWING):
                print(x.get_role_name(), place.x - whole.x, place.x - whole.x + place.width, "cut" if place.x < whole.x or place.x + place.width > whole.x + whole.width else "", " ".join(x.get_name().split()), sep="|")
"""
# another program asks for remote control, as a browser or a chat program does. The answer: 0 yes, 1 no
ASKS = r"""
from gi.repository import Gio, GLib
V, O = GLib.Variant, "/org/freedesktop/portal/desktop"
bus, loop = Gio.bus_get_sync(Gio.BusType.SESSION), GLib.MainLoop()
def call(method, kind, *what, done=None):
    how = "org.freedesktop.impl.portal.desktop.kde", O, "org.freedesktop.impl.portal.RemoteDesktop", method, V(kind, what), None, 0
    return bus.call(*how, 600000, None, done) if done else bus.call_sync(*how, 30000, None)
session, program = O + "/session/1_1/lab", "org.mozilla.firefox"
call("CreateSession", "(oosa{sv})", O + "/request/1_1/a", session, program, {})
call("SelectDevices", "(oosa{sv})", O + "/request/1_1/b", session, program, {"types": V("u", 7)})
call("Start", "(oossa{sv})", O + "/request/1_1/c", session, program, "", {}, done=lambda c, r: (print(c.call_finish(r).unpack()[0], flush=True), loop.quit()))
loop.run()
"""
OUR_WIDTH = 440                                                       # of the password window and of a question; KDE's password window has 630
PROGRAMS = "dolphin", "konsole", "kwrite", "kate", "ark", "plasma-systemmonitor", "kinfocenter", "systemsettings"
STYLE = "/usr/lib64/qt6/plugins/styles/tgos6.so"
SLOWER_START = 1.2, 80                                                # a program may need this much longer than with KDE's own style: times, and milliseconds beside it
IN_THE_DESKTOP = "systemd-run --user -q --collect --unit=lab-{0} {1}"


def changed_files_of_kde() -> set[str]:
    """The QML files that the look has changed, each with its folder: `desktop/Button.qml`."""
    folder = REPO / "packaging/look/build/style/qml"
    return {"/".join(Path(x).parts[-2:]) for x in [*re.findall(r"(?m)^--- a/(.*)$", (folder / "base.patch").read_text()), *(folder / "whole").rglob("*.qml")]}


def draws_with(v: Edge, program: str) -> str:
    """The style that a running program has loaded, or "gone"."""
    return v.answer(f"p=$(pgrep -x {program[:15]} | head -1); [ -n \"$p\" ] || {{ echo gone; exit; }}; grep -q /styles/tgos6.so /proc/$p/maps && echo TGOS || {{ grep -q /styles/breeze6.so /proc/$p/maps && echo Breeze || echo neither; }}")


def window_of(v: Edge, program: str) -> tuple[int, dict[str, bool]]:
    """The width of a program's window as a screen reader is told it, 0 without one, and its words: True where they do not end inside of it."""
    rows = [x.split("|", 4) for x in v.answer(f"python3 -W ignore ~/lab-window.py {program}", 60).splitlines()]
    return next((int(x[1]) for x in rows if x[0] == "window"), 0), {x[4]: x[3] == "cut" for x in rows if len(x) == 5}


def let_a_reader_in(v: Edge, *more: str) -> None:
    """The two programs that ask questions start anew, readable for a screen reader. Not the whole desktop: it would take time from every program whose start is measured. MORE: other settings for them."""
    v.out(f"systemctl --user set-environment {' '.join(('QT_LINUX_ACCESSIBILITY_ALWAYS_ON=1', *more))}; systemctl --user restart plasma-polkit-agent plasma-xdg-desktop-portal-kde; sleep 5; "
          f"systemctl --user unset-environment {' '.join(x.split('=')[0] for x in ('QT_LINUX_ACCESSIBILITY_ALWAYS_ON', *more))}")


def ask_for_the_password(v: Edge, name: str, *passwords: str) -> str:
    """A program asks for the administrator's rights. What it ended with, or "asks" while the question is still there."""
    v.out("rm -f ~/lab-asked; systemd-run --user -q --collect --unit=lab-asks sh -c 'pkexec true; echo $? > ~/lab-asked'")
    wait(6)
    v.picture(f"apps-05-password{name}")
    for password in passwords:
        for key in (*password, "ret"):
            v.qmp("send-key", keys=[{"type": "qcode", "data": key}])
            time.sleep(0.2)
        wait(6)
    v.picture(f"apps-05-password{name}-answered")
    return v.answer("cat ~/lab-asked 2>/dev/null || echo asks")


@case("D-500", 35)
def the_look_of_the_programs(v: Edge):
    """KDE's programs with TGOS's own style: each opens, draws with it, and looks right in dark and light (the pictures are for eyes); the question for the administrator's password takes the right one and says
    so when it was wrong; opening a program takes no longer than with KDE's style; and with a style that Qt cannot load, the desktop and the programs come up with KDE's."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          "mkdir -p ~/Documents ~/Pictures; echo 'Buy milk' > ~/Documents/List.txt; echo hello > ~/Documents/Letter.txt; "
          + "; ".join(f"echo {base64.b64encode(program.encode()).decode()} | base64 -d > ~/{file}" for file, program in (("lab-opens.py", HOW_FAST_IT_OPENS), ("lab-window.py", WORDS_OF_A_WINDOW), ("lab-asks.py", ASKS))))
    v.off()
    v.start(f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE}")
    monitor = Monitor(v.dir / "run/vnc.sock")                          # the cable is in as long as this is there
    monitor.size(1920, 1080)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(20)
    choose = "systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a "
    for look, name in zip(LOOKS, ("dark", "light")):
        v.out(choose + look)
        wait(6)
        v.r.check(draws_with(v, "plasmashell") == "TGOS", f"{name}: the desktop itself has loaded the look's style")
        styles = {}
        for program in PROGRAMS:
            v.out(IN_THE_DESKTOP.format("program", program + (" ~/Documents" if program == "dolphin" else " ~/Documents/List.txt" if program in ("kwrite", "kate") else "")))
            wait(9)
            v.picture(f"apps-01-{program}-{name}")
            styles[program] = draws_with(v, program)
            v.out("systemctl --user stop lab-program")
        v.r.check(set(styles.values()) == {"TGOS"}, f"{name}: every program is open and draws with it: {styles}")
        for question, words in (("save", "--getsavefilename ~/Documents/Letter.txt"), ("open", "--getopenfilename ~/Documents"), ("question", "--warningcontinuecancel 'Delete these 3 files? You cannot get them back.'"),
                                ("name", "--inputbox 'A new name for this folder' Letters")):
            v.out(IN_THE_DESKTOP.format("question", "kdialog " + words))
            wait(6)
            v.picture(f"apps-03-{question}-{name}")
            v.out("systemctl --user stop lab-question")
    v.out(choose + LOOKS[0])
    wait(5)
    let_a_reader_in(v)
    said = ask_for_the_password(v, "-wrong", "wrong")
    wide, words = window_of(v, "polkit")
    v.r.check(wide == OUR_WIDTH, f"the question for the password is the look's own window: {wide} points wide")
    v.r.check(any("(tgos)" in x or x.endswith(" tgos") for x in words) and not any(words.values()), f"it says whose password it wants, and no word is cut: {words}")
    v.r.check(any(x.startswith("Enter your password to run ") for x in words), f"and what for, in everyday words: {words}")
    v.r.check(said == "asks" and any("try again" in x.lower() for x in words), f"after a wrong password the question stays and says so: {said}")
    keys(v, 0.1, "esc")
    wait(3)
    said = v.answer("cat ~/lab-asked 2>/dev/null || echo asks")
    v.r.check(said in ("126", "127"), f"Escape says no, and the program stays without the rights: {said}")             # pkexec's 126 is a question that was closed, 127 one that got no right answer before
    said = ask_for_the_password(v, "", PASSWORD)
    v.r.check(said == "0", f"the right password lets the program go on: {said}")

    for language, more in (("english", ()), ("german-large-letters", ("LANGUAGE=de",))):
        if more:
            v.out("kwriteconfig6 --file kdeglobals --group General --key font 'Adwaita Sans,14,-1,5,400,0,0,0,0,0,0,0,0,0,0,1'")
        let_a_reader_in(v, *more)
        v.out("rm -f ~/lab-answer; systemd-run --user -q --collect --unit=lab-asks-control sh -c 'python3 ~/lab-asks.py > ~/lab-answer 2>&1'")
        wait(8)
        v.picture(f"apps-06-remote-control-{language}")
        wide, words = window_of(v, "portal")
        v.r.check(wide >= OUR_WIDTH and len(words) > 3 and not any(words.values()), f"another program asks for remote control ({language}), and no word is cut: {wide} points wide, {words}")
        keys(v, 0.1, "esc")
        wait(3)
        said = v.answer("cat ~/lab-answer")
        v.r.check(said == "1", f"Escape says no: {said}")
    v.out("kwriteconfig6 --file kdeglobals --group General --key font --delete; systemctl --user restart plasma-polkit-agent plasma-xdg-desktop-portal-kde")
    wait(5)

    times, more = SLOWER_START
    said = v.answer("systemd-run --user -q --collect --pipe --wait python3 -I ~/lab-opens.py 7 dolphin konsole kwrite systemsettings")
    found = re.findall(r"(?m)^(\S+) TGOS (\d+) Breeze (\d+)$", said)
    late = [f"{program}: {ours} ms instead of {kdes}" for program, ours, kdes in found if int(ours) > int(kdes) * times + more]
    v.r.check(len(found) == 4 and not late, f"programs open as fast as with KDE's style, within {times} times and {more} ms: " + "; ".join(late or said.splitlines()))

    said = v.answer("journalctl --user -b --no-pager -o cat | grep -E '\\.qml:[0-9]+' | grep -iE 'ReferenceError|TypeError|Syntax|is not a type|Cannot assign|binding loop|tgos' | sort | uniq -c | sort -rn | head -30")
    ours = [x for x in said.splitlines() if any(name in x for name in changed_files_of_kde())]
    v.r.check(not ours, "none of the QML files that the look has changed says an error" + (":\n" + "\n".join(ours) if ours else ""))
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null")
    v.r.check(not fell, "no program has crashed" + (f":\n{fell}" if fell else ""))

    # a style that Qt cannot load: another file lies over it, as after a damaged download
    v.out(f"echo 'not a plugin' > ~/lab-style; sudo mount --bind ~/lab-style {STYLE}; sudo loginctl terminate-user tgos", 60)
    wait(15)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "with a style that cannot be loaded: the desktop is open all the same")
    v.r.check(v.answer(f"grep -c 'not a plugin' {STYLE}") == "1", "(the file is not the style)")
    wait(15)
    styles = {}
    for program in ("dolphin", "systemsettings", "konsole"):
        v.out(IN_THE_DESKTOP.format("program", program))
        wait(9)
        styles[program] = draws_with(v, program)
        v.picture(f"apps-08-without-{program}")
        v.out("systemctl --user stop lab-program")
    styles["plasmashell"] = draws_with(v, "plasmashell")
    v.r.check(set(styles.values()) == {"Breeze"}, f"and everything draws with KDE's: {styles}")
    let_a_reader_in(v)
    v.out("systemd-run --user -q --collect --unit=lab-asks-kde pkexec true")
    wait(6)
    wide, words = window_of(v, "polkit")
    v.r.check(wide not in (0, OUR_WIDTH), f"the question for the password is KDE's: {wide} points wide")
    keys(v, 0.1, "esc")
    wait(3)
    said = ask_for_the_password(v, "-without", PASSWORD)
    v.r.check(said == "0", f"and the administrator's password still works: {said}")
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null")
    v.r.check(not fell, "and no program has crashed" + (f":\n{fell}" if fell else ""))
    v.out(f"sudo umount {STYLE}")



def style_of_the_login_screen(v: Edge, style: str = "") -> None:
    """With which style KWin of the login screen draws from its next start on: TGOS, Breeze, or none for its own choice. Its settings file did not decide that in the VM."""
    of = "/etc/systemd/user/plasma-login-kwin_wayland.service.d"
    v.out(f"sudo mkdir -p {of}; printf '[Service]\\nEnvironment=QT_STYLE_OVERRIDE={style}\\n' | sudo tee {of}/lab.conf; sync" if style else f"sudo rm -rf {of}")


@case("D-500", 25)
def the_login_screen_takes_the_password(v: Edge):
    """Twelve logins at the PC's own screen, with TGOS's style and with KDE's in turns. The login screen itself is QML and loads neither, but KWin does, and it hands the keys on: each login takes the password at once."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf")
    v.off()
    v.start()
    opened = "sudo journalctl -b --no-pager -o short | grep -c 'plasmalogin.*session opened for user tgos\\b'"
    said = []
    for style in ("TGOS", "Breeze") * 6:
        style_of_the_login_screen(v, style)
        v.out("sudo loginctl terminate-user tgos; sudo systemctl stop plasmalogin; sudo systemctl stop user@$(id -u plasmalogin); sudo systemctl start plasmalogin", 90)
        wait(5)
        there = v.ssh(OPENS.format("plasmalogin", "plasma-login-greeter"))[0] == 0
        drawn = v.answer("sudo grep -oE '(tgos|breeze)6.so' /proc/$(pgrep -u plasmalogin -f '^/usr/bin/kwin_wayland' | head -n 1)/maps | sort -u | xargs")
        before = int(v.answer(opened) or 0)
        type_the_password(v)
        after = int(v.answer(f"for i in $(seq 20); do n=$({opened}); [ \"$n\" -gt {before} ] && break; sleep 2; done; echo $n", 120) or 0)
        said.append((style, drawn if there else "no login screen", "taken" if after > before else "not taken"))
        wait(10)
    v.r.check([x[1] for x in said] == ["tgos6.so", "breeze6.so"] * 6, f"the login screen is there each time, and KWin draws with the style that was chosen: {[x[1] for x in said]}")
    v.r.check(all(x[2] == "taken" for x in said), "each password was taken at once: " + "; ".join(f"{style} {[x[2] for x in said if x[0] == style].count('taken')} of 6" for style in ("TGOS", "Breeze")))
    style_of_the_login_screen(v)


# from inside a start: seconds since the kernel began until KWin of the login screen has a style, until the login screen's program runs, and until systemd is done. Beside it every key that
# reaches the kernel, by the same clock
SEES_THE_LOGIN_SCREEN = """
up() { cut -d' ' -f1 /proc/uptime; }
rm -f /var/lib/lab-saw /run/lab-keys; style= greeter=
python3 -I /etc/lab-keys.py &
for i in $(seq 1500); do
  [ -n "$style" ] || { p=$(pgrep -u plasmalogin -f '^/usr/bin/kwin_wayland' | head -n 1); [ -n "$p" ] && style=$(grep -oE '(tgos|breeze)6.so' /proc/$p/maps 2>/dev/null | head -n 1) && [ -n "$style" ] && echo "$style $(up)" >>/var/lib/lab-saw; }
  [ -n "$greeter" ] || { greeter=$(pgrep -u plasmalogin -f plasma-login-greeter | head -n 1); [ -n "$greeter" ] && echo "greeter $(up)" >>/var/lib/lab-saw; }
  [ -n "$style" ] && [ -n "$greeter" ] && break
  sleep .2
done
systemctl is-system-running --wait >/dev/null; echo "done $(up)" >>/var/lib/lab-saw
wait
"""
KEYS_OF_THE_KERNEL = """
import fcntl, glob, select, struct
files = [open(p, "rb", 0) for p in glob.glob("/dev/input/event*")]
for f in files:
    fcntl.ioctl(f, 0x400445a0, struct.pack("i", 1))      # EVIOCSCLOCKID, CLOCK_MONOTONIC: the first minutes of a start set the other clock
with open("/run/lab-keys", "w", 1) as out:
    while True:
        for f in select.select(files, [], [])[0]:
            for at, us, kind, code, value in struct.iter_unpack("qqHHi", f.read(24 * 64)):
                if kind == 1 and value:
                    print(f"key {code} {at}.{us:06}", file=out)
"""
# KWin of the login screen starts, is ready, and is asked for the first time to show the keyboard of the screen: then the password's field is there. And the first key of the password
LOGIN_SCREEN_TIMES = ("cat /var/lib/lab-saw; sudo journalctl -b --no-pager -o short-monotonic | tr -d '[]' | awk '/Starting plasma-login-kwin_wayland/ && !a {a = 1; print \"kwin-starts\", $1} "
                      "/Started plasma-login-kwin_wayland/ && !b {b = 1; print \"kwin-ready\", $1} /Input method is trying to show itself/ && !c {c = 1; print \"field\", $1}'; "
                      "sudo awk '$2 != 42 && !a {a = 1; print \"typed\", $3}' /run/lab-keys")


@case("D-500", 50)
def a_password_typed_right_after_a_start(v: Edge):
    """Twelve real starts, with TGOS's style and with KDE's in turns. The password is typed blindly as soon as systemd is done, and once more when it was not taken. What was typed when its field was there is
    taken at once, the second try always, and the field is there as soon with one style as with the other (KI-611)."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf")
    unit = "[Service]\nExecStart=/usr/bin/bash /etc/lab-saw.sh\n[Install]\nWantedBy=multi-user.target\n"
    for name, text in (("/etc/lab-saw.sh", SEES_THE_LOGIN_SCREEN), ("/etc/lab-keys.py", KEYS_OF_THE_KERNEL), ("/etc/systemd/system/lab-saw.service", unit)):
        v.out(f"echo {base64.b64encode(text.encode()).decode()} | base64 -d | sudo tee {name} >/dev/null")
    v.out("sudo systemctl daemon-reload; sudo systemctl enable lab-saw.service")
    v.out("sudo mkdir -p /etc/xdg/QtProject; printf '[Rules]\ndefault.debug=true\n' | sudo tee /etc/xdg/QtProject/qtlogging.ini")      # the login service tells each step, and why it drops a login
    opened = "sudo journalctl -b --no-pager -o short | grep -c 'plasmalogin.*session opened for user tgos\\b'"
    said = []
    for n, style in enumerate(("TGOS", "Breeze") * 6, 1):
        style_of_the_login_screen(v, style)
        v.off()
        v.start()
        type_the_password(v)
        taken = "never"
        for turn in ("first", "second"):
            if v.answer(f"for i in $(seq 30); do n=$({opened}); [ \"$n\" -gt 0 ] && break; sleep 2; done; echo $n", 150) != "0":
                taken = turn
                break
            if turn == "first":
                v.picture(f"early-{n:02}-{style}-not-taken")
                v.r.say(v.out("sudo cat /run/lab-keys; sudo journalctl -b --no-pager --no-hostname -o short-monotonic | grep -E 'plasma|kwin|ogind|pam_|keyboard' | grep -vE 'audit|sudo' | tail -n 120 | cut -c1-300"))
                times = v.answer(LOGIN_SCREEN_TIMES)
                type_the_password(v)
        times = dict((*line.split(), "?")[:2] for line in (times if taken != "first" else v.answer(LOGIN_SCREEN_TIMES)).splitlines() if line.strip())
        field, typed_at, begins = (float(times[x]) if re.fullmatch(r"[0-9.]+", times.get(x, "")) else None for x in ("field", "typed", "kwin-starts"))
        early = None not in (field, typed_at) and typed_at < field
        said.append((style, taken, early, field - begins if None not in (field, begins) else 999, f"{style.lower()}6.so" in times))
        v.r.say(f"start {n}, {style}: typed {'before' if early else 'when'} the field was there; taken: {taken}; {times}")
    of = lambda style, *want: sum(x[0] == style and x[1:1 + len(want)] == want for x in said)
    late = {style: [x[1] for x in said if x[0] == style and not x[2]] for style in ("TGOS", "Breeze")}
    v.r.say("typed before the field was there, and lost: " + "; ".join(f"{style} {sum(x[0] == style and x[2] and x[1] != 'first' for x in said)} of {sum(x[0] == style and x[2] for x in said)}" for style in late))
    v.r.check(all(x[4] for x in said), "KWin draws the login screen with the style that was chosen at each start")
    v.r.check(not of("TGOS", "never") + of("Breeze", "never"), "nobody stays outside: a password that was lost is taken the second time: " + "; ".join(f"{style} {of(style, 'never')} of 6 lost twice" for style in late))
    v.r.check(all(x == "first" for them in late.values() for x in them), "a password typed when its field is there is taken at once: " + "; ".join(f"{style} {them.count('first')} of {len(them)}" for style, them in late.items()))
    waits = {style: statistics.median(x[3] for x in said if x[0] == style) for style in late}
    v.r.check(waits["TGOS"] <= waits["Breeze"] + 1 and waits["TGOS"] < 999, "the field is there as soon as with KDE's style, within a second: " + "; ".join(f"{style} {x:.1f} s" for style, x in waits.items()) + " after KWin's start")
    style_of_the_login_screen(v)
    v.out("sudo systemctl disable lab-saw.service; sudo rm -f /etc/xdg/QtProject/qtlogging.ini")


# The same for the windows of programs: argv is a pattern for pgrep -f, then a name to press. GTK calls its action "click" or "activate", Qt "Press",
# and GTK 4 says "sensitive" of what can be pressed, never "enabled"; its labels have actions too, which copy them
HOW_TO_PRESS = """
def press(x):
    for i in range(x.get_n_actions()):
        if x.get_action_name(i).lower() in ("press", "click", "activate", "toggle"):
            return i

desktop, seen ="""
APP_READER = SCREEN_READER.replace("import sys\n", "import subprocess\nimport sys\nPIDS = set(map(int, subprocess.run(['pgrep', '-u', 'tgos', '-f', sys.argv.pop(1)], capture_output=True, text=True).stdout.split()))\n")
for old, new in (('"plasmashell" in (program.get_name() or "")', "program.get_process_id() in PIDS"), ("StateType.ENABLED", "StateType.SENSITIVE"), ("\ndesktop, seen =", HOW_TO_PRESS),
                 ("and x.get_n_actions()", "and press(x) is not None"), ('[x.get_action_name(i).lower() for i in range(x.get_n_actions())].index("press")', "press(x)")):
    assert APP_READER.count(old) in (1, 2), old
    APP_READER = APP_READER.replace(old, new)
# what a person opens that is not made by KDE: name of the picture, command, what the window's process is called, a word that must be in it, seconds until it is ready
OTHER_APPS = [
    ("store", "gtk4-launch io.github.kolunmi.Bazaar", "[b]azaar", "", 40),
    ("setup-portal", "gtk-launch io.github.ublue_os.yafti_gtk", "[y]afti_gtk.py", "Apps", 10),
    ("system-updater", "gtk-launch io.github.rfrench3.bazzite-updater", "[b]azzite-updater", "", 15),
    ("disks", "gnome-disks", "[g]nome-disks", "", 10),
    ("firewall", "firewall-config", "[f]irewall-config", "", 10),
    ("input-remapper", "input-remapper-gtk", "[i]nput-remapper-gtk", "", 15),
    ("web-apps", "webapp-manager", "[w]ebapp-manager", "", 10),
    ("lutris", "lutris", "[l]utris", "", 60),
    ("dashboard", "tgos-dashboard", "[t]gos-dashboard", "Overview", 15),
]
ASKS_FOR_THE_PASSWORD = "firewall", "input-remapper"
# boxes as scripts of the base open them
BOXES = [
    ("zenity", "zenity --question --title=Steam --text='Close Steam and start it again?' --ok-label=Restart --cancel-label=Later"),
    ("kdialog", "kdialog --title Steam --warningyesno 'Close Steam and start it again?' --yes-label Restart --no-label Later"),
    ("yad", "yad --title=Steam --text='Close Steam and start it again?' --button=Later:1 --button=Restart:0"),
]


def in_app(v: Edge, which: str, name: str = "", *value: float) -> dict[str, tuple[str, str, str, str]] | bool:
    """What a screen reader finds in the windows of a program, or whether a press on NAME did something."""
    said = v.answer(f"python3 -W ignore ~/lab-app-reader.py {shlex.quote(which)} {shlex.quote(name) if name else ''} {' '.join(map(str, value))}", 60)
    if name:
        wait(2)
        return said == "True"
    found: dict[str, tuple[str, str, str, str]] = {}
    for x in (line.split("|") for line in said.splitlines()):
        if len(x) == 5 and x[0] != "application" and not (x[0] == "label" and x[1] in found):   # the word on a button is a label of the same name; a program without a window has a name of its own, "kded6"
            found[x[1]] = (x[0], *x[2:5])
    return found


@case("D-520 D-521 D-522 D-523", 45)
def the_apps_that_are_not_kdes(v: Edge):
    """The first sign-in of a new account with its one welcome, and the programs of other makers in TGOS's look: the store with a program that is installed, Setup Portal, System Updater, Disks, Firewall, Input Remapper,
    Web Apps, Lutris, the dashboard and boxes of scripts. Each is open while the desktop changes between dark and light. The pictures are for eyes; the checks are for what a picture does not show."""
    welcome, state = "[t]gos/welcome$", "cat ~/.local/state/tgos/welcome; ls ~/.config/autostart"
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          "cp -rT /etc/skel ~; mkdir -p ~/.config/environment.d; printf 'KWIN_COMPOSE=O2\\nKWIN_EFFECTS_FORCE_ANIMATIONS=1\\nQT_LINUX_ACCESSIBILITY_ALWAYS_ON=1\\n' > ~/.config/environment.d/lab.conf; "
          "rm -f ~/.local/state/tgos/welcome; kwriteconfig6 --file kscreenlockerrc --group Daemon --key Autolock false; for x in DimDisplayWhenIdle TurnOffDisplayWhenIdle; do kwriteconfig6 --file powerdevilrc --group AC --group Display --key $x false; done; "
          "kwriteconfig6 --file kwinrc --group Plugins --key blurEnabled true; "                 # the lab's account is made without /etc/skel; this is what a new one has
          f"echo {base64.b64encode(SCREEN_READER.encode()).decode()} | base64 -d > ~/lab-reader.py; echo {base64.b64encode(APP_READER.encode()).decode()} | base64 -d > ~/lab-app-reader.py")
    v.off()
    screen_and_sound = f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE} -audiodev none,id=snd -device usb-audio,audiodev=snd"
    v.start(screen_and_sound)
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(1920, 1080)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "a new account: the desktop is open")
    wait(20)
    v.r.say(v.image())
    v.out("gsettings set org.gnome.desktop.interface toolkit-accessibility true")
    v.picture("apps-01-welcome")
    others = v.answer("pgrep -u tgos -fa '[s]team|[y]afti|[s]etup-portal|[z]enity|[k]dialog'")
    v.r.check(v.yes(f"pgrep -u tgos -f '{welcome}'") and not others, "the welcome is there, and it is the only window" + (f", beside {others}" if others else ""))
    now = in_app(v, welcome)
    v.r.check(all(x in now for x in ("Light", "Dark", "Next")), "a screen reader finds the two looks and the way on: " + "; ".join(k for k, x in now.items() if x[0] not in ("label", "panel", "filler")))
    scheme = "grep -h ^ColorScheme= ~/.config/kdedefaults/kdeglobals ~/.config/kdeglobals | tail -1"
    for name, pressed in (("Light", ("tab", "left")), ("Dark", ("right",))):                         # GTK 4 offers a screen reader no press for one of several choices, so by the keyboard
        for key in pressed:
            keys(v, 0.1, key)
        wait(6)
        v.picture(f"apps-01-welcome-{name.lower()}")
        now = in_app(v, welcome)
        v.r.check(now.get(name, ("",) * 4)[2] == "on" and f"TGOS{name}" in v.answer(scheme), f"the keys choose {name}, and the desktop changes at once: {v.answer(scheme)}")
    in_app(v, welcome, "Next")
    v.picture("apps-02-welcome-play")
    now = in_app(v, welcome)
    v.r.check("Open Steam at sign-in" in now and not v.yes("pgrep -u tgos -x steam"), "the second page asks for Steam, which has not started yet")
    in_app(v, welcome, "Next")
    v.picture("apps-03-welcome-set")
    v.r.check("Done" in in_app(v, welcome), "the third page is the last")
    in_app(v, welcome, "Open Setup Portal")
    wait(8)
    v.r.check(v.yes("pgrep -u tgos -f '[y]afti_gtk.py'"), "its button opens Setup Portal")
    v.picture("apps-03-welcome-and-portal")
    v.out("pkill -u tgos -f '[y]afti_gtk.py'")
    in_app(v, welcome, "Done")
    wait(8)
    said = v.answer(state).split()
    v.r.check(said[:1] == ["done"] and "steam.desktop" in said and v.yes("systemctl --user is-active app-steam@autostart.service || pgrep -u tgos -fa '[b]azzite-steam|[s]team'"), f"after it Steam starts, now and at every later sign-in: {said}")
    wait(15)
    v.picture("apps-04-steam-starts")
    v.out("rm -f ~/.config/autostart/steam.desktop; systemctl --user stop app-steam@autostart.service")

    keys(v, 0.1, "meta_l")
    wait(4)
    for letter in "cardwire":
        keys(v, 0.05, letter)
    wait(4)
    v.r.check("Cardwire" not in heard(v), "the start menu does not offer the choice between graphics cards on a PC with one")
    keys(v, 0.1, "esc")
    keys(v, 0.1, "esc")

    choose = "systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a "
    opened = "systemd-run --user -q --collect -p ExitType=cgroup"                                       # gtk-launch and webapp-manager start the program and end: it must not end with them
    for name, command, process, word, seconds in OTHER_APPS:
        v.out(f"{opened} --unit=lab-app-{name} {command}")
        if name in ASKS_FOR_THE_PASSWORD:
            wait(8)
            type_the_password(v)
        for _ in range(seconds):
            if (now := in_app(v, process)) and (not word or word in now):
                break
            time.sleep(1)
        wait(5)
        v.picture(f"apps-05-{name}-dark")
        v.r.check(bool(now) and (not word or word in now), f"{name} opens: " + "; ".join(k for k, x in now.items() if x[0] in ("button", "push button", "page tab", "toggle button", "list item"))[:300])
        v.out(f"{choose}{LOOKS[1]}")
        wait(5)
        v.picture(f"apps-05-{name}-light")
        v.r.check(v.yes(f"pgrep -u tgos -f '{process}'"), f"{name} is still open after the change to light")
        v.out(f"{choose}{LOOKS[0]}")
        wait(3)
        keys(v, 0.1, "alt", "f4")                                                                       # as a person closes it: a program that is told to end can fail at that
        wait(4)
        v.out(f"systemctl --user stop lab-app-{name}")
        v.out(f"pkill -u tgos -f '{process}'")                                                          # by itself: in a longer line it can find its own shell and end that

    app, store = "org.gnome.Calculator", "[b]azaar"
    # as "Get the app" in our own windows does it. gtk4-launch makes "appstream://NAME/" of the address, and the store knows no program of that name (E-1100)
    link = f"from gi.repository import Gio; Gio.DesktopAppInfo.new('io.github.kolunmi.Bazaar.desktop').launch_uris(['appstream://{app}'])"
    v.out(f"{opened} --unit=lab-store python3 -W ignore -c {shlex.quote(link)}")
    for _ in range(40):
        if "Install" in (now := in_app(v, store)):
            break
        time.sleep(3)
    v.picture("apps-06-program-page")
    v.r.check("Install" in now, "the store opens the page of a program: " + "; ".join(k for k, x in now.items() if "button" in x[0])[:300])
    v.click(1331, 183)                                                                                  # the mouse: "Install" as the screen reader's list has it is only the word on the button
    for i in range(3):
        v.picture(f"apps-06-program-page-installing-{i}")
        time.sleep(3)
    there = v.yes(f"for i in $(seq 150); do flatpak info {app} >/dev/null 2>&1 && exit; sleep 2; done; false")
    wait(8)
    v.picture("apps-06-program-page-installed")
    v.r.check(there, "and a press on Install installs it")
    v.out("pkill -u tgos -f '[b]azaar'")

    for look, mode in zip(LOOKS, ("dark", "light")):
        v.out(f"{choose}{look}")
        wait(4)
        for name, command in BOXES:
            v.out(f"systemd-run --user -q --collect --unit=lab-box {command}")
            wait(4)
            v.picture(f"apps-07-{name}-{mode}")
            v.out("systemctl --user stop lab-box")
    said = v.answer(r"journalctl --user -b --no-pager -o cat | grep -E 'Theme pars|css:[0-9]+:|welcome: |setup-portal: |Traceback|Failed to (parse|load).*(css|theme|svg)' | sort | uniq -c | sort -rn | head -30")
    v.r.check(not said, "no program has anything to say against the look" + (f":\n{said}" if said else ""))
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null")
    v.r.check(not fell, "none of them has crashed" + (f":\n{fell}" if fell else ""))

    v.off()
    v.start(screen_and_sound)
    monitor = Monitor(v.dir / "run/vnc.sock")
    monitor.size(1920, 1080)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the second sign-in: the desktop is open")
    wait(20)
    v.picture("apps-08-second-sign-in")
    left = v.answer(f"pgrep -u tgos -fa '{welcome}|[y]afti|[s]etup-portal|[s]team'")
    v.r.check(not left, "nothing opens by itself anymore" + (f", but {left}" if left else ""))


SATA = "-blockdev driver=null-co,node-name=lab-sata,size=1073741824,read-zeroes=on -device ide-hd,drive=lab-sata,bus=ide.3"
ASKED_FOR_HEALTH = ("for d in /sys/class/block/sd*; do udevadm info -q property $d | grep -E '^(DEVNAME|ID_ATA|ID_ATA_FEATURE_SET_SMART|ID_ATA_FEATURE_SET_SMART_ENABLED|ID_ATA_SMART_ACCESS)=' "
                    "| sort | xargs; done")


@case("KI-420", 15)
def a_start_without_warnings(v: Edge):
    """An untouched PC with a SATA disk starts, and a person logs in: none of the lines that TGOS has repaired is in the log, no service says an error that nobody has read, and the dashboard
    has nothing to warn of (D-380, D-383, D-384)."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service")
    v.off()
    v.start(SATA)
    wait(20)                                                                         # the login screen may still be on its way: a key before it is lost, and the password is wrong
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(60)
    v.r.say(v.image())
    v.r.say(v.out("systemd-analyze; cat /proc/cmdline"))
    failed = v.answer("systemctl --failed --plain --no-legend --no-pager; systemctl --user --failed --plain --no-legend --no-pager")
    v.r.check(not failed, "no service has failed" + (f": {failed}" if failed else ""))
    back, errors, owners, others = startlog.judge(journal := startlog.lines(v.answer(START_LINES)))
    levels = collections.Counter("errors" if (n := int(e.get("PRIORITY", 4))) == 3 else "warnings" if n > 3 else "critical" for e in journal)
    v.r.say(f"{len(journal)} lines: {levels['critical']} critical, {levels['errors']} errors, {levels['warnings']} warnings")
    v.r.say("of these " + ", ".join(f"{n} of {who}" for who, n in sorted(owners.items(), key=lambda x: -x[1])))
    v.r.say("\n".join(f"  {n:3} times: {line}" for line, n in collections.Counter(map(startlog.text, journal)).most_common()))
    v.r.check(bool(journal) and not back, f"none of the lines that TGOS has repaired came back ({len(back)} of {len(journal)})" + "".join(f"\n    {x}" for x in sorted(set(back))[:20]))
    v.r.check(not errors, "the kernel and the services say no error that nobody has read" + "".join(f"\n    {x}" for x in sorted(set(errors))))
    v.r.say("read these, nobody has yet: " + "; ".join(sorted(set(others))))
    disk = v.answer(ASKED_FOR_HEALTH)
    v.r.check("ID_ATA=1" in disk and "ID_ATA_SMART_ACCESS=none" in disk and "SMART_ENABLED" not in disk, f"udisks is told not to ask the SATA disk for its health: {disk}")
    remapper = v.answer(THE_KEY_REMAPPER)
    v.r.check(remapper == "active there", f"the key remapper's service runs, and the rule for new keyboards can see that: {remapper}")
    seal = v.answer(THE_SEAL)
    v.r.say(f"the running version is {seal}")
    new = seal != "sealed before this start"               # a new installation, or a PC that the lab has just prepared
    a_calm_page(v, "the page has nothing to warn of", new)
    notices = v.answer(ANNOUNCEMENTS)
    v.r.check(not notices, "no notice of Bazzite's waits for a person whom it doesn't concern" + (f": {notices}" if notices else ""))
    v.out("systemd-run --user --unit=lab-dashboard tgos-dashboard; sleep 20")
    v.picture("start-without-warnings-the-dashboard")
    if new:
        v.out("sudo systemctl start tgos-verity-migrate.service; while systemctl is-active -q tgos-verity-migrate.service; do sleep 1; done; sudo systemctl start tgos-status.service", 1800)
        v.r.check((seal := v.answer(THE_SEAL)) == "sealed in this start", f"the running version's files got their seal in this start, and the program says so (D-383): {seal}")
        a_calm_page(v, "and the page still has nothing to warn of", new)
    v.verdict()


# --- the messages and pop-ups of the look ------------------------------------------------------------------------------------------------
# A program that sends notices: [seconds after the one before, program, sign, title, words, buttons, hints, milliseconds that it stays]. It writes down what a press on them tells it, with the time.
SENDER = r"""
import json, sys, time
from gi.repository import Gio, GLib
NAME, PATH = "org.freedesktop.Notifications", "/org/freedesktop/Notifications"
bus, log = Gio.bus_get_sync(Gio.BusType.SESSION), open(sys.argv[1], "a", buffering=1)
def said(*what):
    print(json.dumps([round(time.time(), 2), *what]), file=log)
bus.signal_subscribe(NAME, NAME, None, PATH, None, 0, lambda *a: said(a[4], *a[5].unpack()))
loop, left = GLib.MainLoop(), json.loads(sys.argv[2])
def send():
    after, program, sign, title, words, buttons, hints, stays = left.pop(0)
    hints = {k: GLib.Variant({str: "s", int: "y", bool: "b", list: "as"}[type(x)], x) for k, x in hints.items()}
    said("sent", title, bus.call_sync(NAME, PATH, NAME, "Notify", GLib.Variant("(susssasa{sv}i)", (program, 0, sign, title, words, buttons, hints, stays)), None, 0, 9000, None).unpack()[0])
    if left:
        GLib.timeout_add(int(left[0][0] * 1000), send)
GLib.timeout_add(int(left[0][0] * 1000), send)
loop.run()
"""
# A server that gives a file slowly, as a stick or a page does: the copy lasts long enough for somebody to press on it
SLOW_FILE = r"""
import http.server, time
class Slow(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self, all=60 << 20):
        self.send_response(200)
        self.send_header("Content-Length", str(all))
        self.send_header("Content-Type", "video/x-matroska")
        self.end_headers()
    def do_GET(self):
        self.do_HEAD()
        for _ in range(240):
            self.wfile.write(bytes(256 << 10))
            time.sleep(0.25)
http.server.ThreadingHTTPServer(("127.0.0.1", 8099), Slow).serve_forever()
"""
# KWin puts a window on a screen, over the whole of it or not, and in front
PLACE = "workspace.windowList().filter(w => w.caption.includes('{name}')).forEach(w => {{ workspace.sendClientToScreen(w, workspace.screens[{at}]); w.fullScreen = {full}; if ({front}) {{ workspace.activeWindow = w }} }})"
# a window of the program that is called so, over the whole screen or not
A_WINDOW = r"""
import sys, gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk
Gtk.init()
window = Gtk.Window(title=sys.argv[1], default_width=900, default_height=600)
if len(sys.argv) > 2:
    window.fullscreen()
window.present()
GLib.MainLoop().run()
"""
HARBOR = "Harbor Chat", "internet-chat"
UPDATE = [0.2, "TGOS", "org.tgos.Dashboard", "An update is ready", "It starts the next time you restart. Your files and games stay as they are.", ["now", "Show the update", "later", "Later"], {"desktop-entry": "org.tgos.Dashboard"}, 0]


def a_desktop_to_look_at(v: Edge, screens: int = 1, more: str = "", sound: str = "none") -> list[Monitor]:
    """A person logs in at a PC with SCREENS monitors, and with MORE devices. The glass and the movement are on, which KWin leaves out by itself in a PC without a graphics card, and the desktop tells a screen reader what it shows."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          f"{WELCOMED}; mkdir -p ~/.config/environment.d; printf 'KWIN_COMPOSE=O2\\nKWIN_EFFECTS_FORCE_ANIMATIONS=1\\nQT_LINUX_ACCESSIBILITY_ALWAYS_ON=1\\n' > ~/.config/environment.d/lab.conf; kwriteconfig6 --file kwinrc --group Plugins --key blurEnabled true; "
          + "".join(f"echo {base64.b64encode(text.encode()).decode()} | base64 -d > ~/{name}; " for name, text in (
              ("lab-reader.py", SCREEN_READER), ("lab-sender.py", SENDER), ("lab-slow.py", SLOW_FILE), ("lab-window.py", A_WINDOW), ("lab-noticeperf.py", (REPO / "bench/noticeperf.py").read_text()))))
    v.off()
    sockets = [v.dir / f"run/vnc{n or ''}.sock" for n in range(screens)]
    v.start(f"-global virtio-vga.max_outputs={screens} " + " ".join(f"-vnc unix:{s},display=screen,head={n}" for n, s in enumerate(sockets)) + f" {MOUSE} -audiodev {sound},id=snd -device usb-audio,audiodev=snd {more}")
    monitors = [Monitor(s) for s in sockets]
    for m in monitors:
        m.size(1920, 1080)
    wait(20)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(30)
    return monitors


def in_the_desktop(v: Edge, unit: str, *command: str) -> None:
    """A program of the person at the desktop, which a shell over the network is not."""
    v.out(f"systemctl --user stop {unit} 2>/dev/null; systemctl --user reset-failed {unit} 2>/dev/null; systemd-run --user -q --collect --unit={unit} {' '.join(map(shlex.quote, command))}")


def notices(v: Edge, *what: list, after: float = 4) -> None:
    home = v.answer("echo $HOME")
    in_the_desktop(v, "lab-sender", "python3", "-W", "ignore", f"{home}/lab-sender.py", f"{home}/lab-said", json.dumps(what))
    wait(after + sum(x[0] for x in what))


def heard_back(v: Edge, kind: str) -> list[list]:
    """What the program of the notices has heard: [time, kind, ...]."""
    return [x for line in v.answer("cat ~/lab-said 2>/dev/null").splitlines() if (x := json.loads(line))[1] == kind]


def a_window(v: Edge, name: str, full: bool = False) -> None:
    in_the_desktop(v, name, "python3", "-W", "ignore", v.answer("echo $HOME") + "/lab-window.py", name, *["full"] * full)
    wait(6)


def place(v: Edge, name: str, at: int, full: bool, front: bool) -> None:
    script = PLACE.format(name=name, at=at, full=str(full).lower(), front=str(front).lower())
    v.out(f"echo {shlex.quote(script)} > /tmp/lab-place.js; n=$(qdbus-qt6 org.kde.KWin /Scripting org.kde.kwin.Scripting.loadScript /tmp/lab-place.js lab-$RANDOM); qdbus-qt6 org.kde.KWin /Scripting/Script$n org.kde.kwin.Script.run")
    wait(2)


def press_without_end(v: Edge, x: int, y: int, seconds: float) -> None:
    """The left button, ten times in a second, at one point of a screen of 1920 by 1080."""
    v.qmp("input-send-event", events=[{"type": "abs", "data": {"axis": a, "value": n * 32767 // size}} for a, n, size in (("x", x, 1920), ("y", y, 1080))])
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        for down in (True, False):
            v.qmp("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": "left"}}])
            time.sleep(0.05)


def names(now: dict, *kinds: str) -> str:
    return ", ".join(k for k, x in now.items() if not kinds or x[0] in kinds)


def the_desktop_is_well(v: Edge, parts: str) -> None:
    """Nothing in the log against the files of these PARTS, and no program of the desktop has crashed."""
    said = v.answer(f"journalctl --user -b --no-pager -o cat -t plasmashell -t kwin_wayland | grep -iE '{parts}' | sort | uniq -c | sort -rn | head -40")
    bad = [x for x in said.splitlines() if re.search(r"(?i)error|fail|invalid|cannot|not found|unavailable|undefined|binding loop|unable|is not a", x)]
    v.r.check(not bad, "the desktop has nothing to say against these files" + ("".join(f"\n    {x}" for x in bad)))
    fell = v.answer("systemctl --user show -p NRestarts --value plasma-plasmashell.service | grep -vx 0; coredumpctl -q --no-pager list 2>/dev/null")
    v.r.check(not fell, "no program of the desktop has crashed" + (f":\n{fell}" if fell else ""))


@case("D-515", 25)
def the_notices_of_the_look(v: Edge):
    """Notices as a person meets them: buttons, an answer that is typed, clicks that were meant for something else, a real copy, a program that has quit, a long text, ten of them while a game fills the screen, a flood,
    and the list of them above the calendar behind the clock, on a large and on a small screen, light and dark."""
    monitor, = a_desktop_to_look_at(v)
    notices(v, UPDATE, [0.2, *HARBOR, "Mara", "Are you on tonight? Dust Rally at eight.", ["inline-reply", "Reply", "mute", "Mute this chat for one hour"], {}, 0])
    v.picture("notices-01-buttons")
    now = heard(v)
    v.r.check(all(x in now for x in ("An update is ready", "Show the update", "Later", "Mara", "Reply", "Mute this chat for one hour")), "two notices with all their words and buttons: " + names(now, "button", "notification", "push button"))
    press(v, "Show the update")
    v.r.check([x[3] for x in heard_back(v, "ActionInvoked")] == ["now"], f"a press on a button tells the program which one: {heard_back(v, 'ActionInvoked')}")
    v.r.check("An update is ready" not in heard(v), "and the notice goes")
    press(v, "Reply")
    v.picture("notices-02-reply")
    for letter in "sure":
        keys(v, 0.05, letter)
    v.picture("notices-02-reply-typed")
    keys(v, 0.1, "ret")
    wait(2)
    v.r.check([x[3] for x in heard_back(v, "NotificationReplied")] == ["sure"], f"what is typed into a notice reaches the program: {heard_back(v, 'NotificationReplied')}")

    v.out("rm -f ~/lab-said")
    clicks = threading.Thread(target=press_without_end, args=(v, 1700, 50, 18))
    clicks.start()
    notices(v, [4, *HARBOR, "Clicked by mistake", "Somebody was clicking here.", ["default", "Open"], {}, 0])
    clicks.join()
    sent, invoked = heard_back(v, "sent"), heard_back(v, "ActionInvoked")
    late = invoked[0][0] - sent[0][0] if sent and invoked else 0
    v.r.check(len(invoked) == 1 and 0.4 < late < 2.5, f"with a click each tenth of a second a new notice opens only after it could be seen: {late:.2f} s" if invoked else "no click counted at all")

    in_the_desktop(v, "lab-slow", "python3", v.answer("echo $HOME") + "/lab-slow.py")
    in_the_desktop(v, "lab-clip", "wl-copy", "--foreground", "--type", "text/uri-list", "http://127.0.0.1:8099/Holiday.mkv")
    in_the_desktop(v, "lab-files", "dolphin", "--new-window", v.answer("echo $HOME"))
    wait(8)
    place(v, "Dolphin", 0, False, True)
    v.qmp("send-key", keys=[{"type": "qcode", "data": k} for k in ("ctrl", "v")])      # pasted, as a person does it
    wait(10)
    v.picture("notices-03-copy")
    now = heard(v)
    v.r.check("Cancel" in now and any(re.fullmatch(r"\d+%", x) for x in now), "a real copy has a notice with how far it is: " + names(now, "button", "push button", "progress bar", "notification", "label"))
    press(v, "Cancel")
    wait(3)
    size = "stat -c %s ~/Holiday.mkv.part 2>/dev/null"
    before = v.answer(size)
    wait(3)
    v.r.check(v.answer("test -e ~/Holiday.mkv && echo there") == "" and v.answer(size) == before, f"Cancel ends the copy, and there is no file that looks whole and is not (what is left of it: {before or 'nothing'})")
    v.out("systemctl --user stop lab-files lab-clip lab-slow")

    notices(v, [0.2, *HARBOR, "Gone", "Its program has quit.", ["a", "Answer"], {}, 0])
    v.out("systemctl --user stop lab-sender")
    wait(2)
    v.picture("notices-04-program-gone")
    now = heard(v)
    v.r.check("Gone" in now and "Answer" not in now, "a notice whose program has quit stays, without buttons that would do nothing")
    long = " ".join(f"Sentence number {n} of this very long message says as little as the one before it." for n in range(1, 26))
    notices(v, [0.2, "Notes", "org.kde.kate", "A title that is far longer than one line of a notice and has to be read to its very end, wherever that is", long, ["a", "A button with a remarkably long text on it", "b", "Another one of these buttons"], {}, 0])
    v.picture("notices-05-long")
    v.out("systemctl --user stop lab-sender")

    # ten notices while a game fills the screen, and one that must not wait
    a_window(v, "lab-game", full=True)
    before = v.screen()
    notices(v, *[[0.1, *HARBOR, f"Held {n}", "It can wait.", [], {}, -1] for n in range(1, 11)])
    v.picture("notices-06-game")
    v.r.check(v.message(before) == 0, f"none of ten notices is on a game that fills the screen: {v.message(before)} lines of it have changed")
    notices(v, [0.2, "TGOS", "drive-harddisk", "A disk is failing", "Copy what matters to another disk today.", ["a", "Show details"], {"urgency": 2}, 0])
    v.picture("notices-07-game-urgent")
    v.r.check(v.message(before) > 60, f"an urgent one is: {v.message(before)} lines")
    v.out("systemctl --user stop lab-game lab-sender")
    wait(4)
    v.picture("notices-08-after-the-game")
    now = heard(v)
    v.r.check(any(re.match(r"10 notifications were received", x) for x in (*now, *(x[1] for x in now.values()))), "after the game one notice says that ten came: " + names(now, "notification", "label"))

    # a flood, and what the desktop does meanwhile
    v.r.say(flood := v.answer("systemd-run --user -q --wait --collect --pipe python3 -W ignore ~/lab-noticeperf.py --limit-each 200", 300))
    v.r.check("within the limits" in flood, "139 notices, a hundred of them at once, do not stop the desktop")
    v.picture("notices-09-flood")
    v.click(1840, 1046)
    wait(3)
    v.picture("notices-10-flood-list")
    now = heard(v)
    month = "Next Month"                                     # the calendar's button. Today's date is in the clock's name too
    v.r.check("Clear" in now and month in now, "the panel behind the clock has the list and the whole calendar, also with so many")
    press(v, "Clear")
    wait(2)
    now = heard(v)
    v.picture("notices-10-flood-cleared")
    v.r.check("No unread notifications" in now and "Clear" not in now, "Clear empties the list, also of those that were still waiting for a place on the screen: " + names(now, "notification", "label", "button", "push button"))
    keys(v, 0.1, "esc")
    wait(2)
    v.r.check(month not in heard(v), "Escape closes the panel")

    six = [[0.1, *who, title, words, buttons, {"desktop-entry": entry}, 2000] for who, title, words, buttons, entry in (
        (HARBOR, "Mara", "Are you on tonight? We start at eight, and Jon brings a friend.", ["default", "Open"], "org.kde.ark"), (HARBOR, "Jon", "I'll be ten minutes late.", ["default", "Open"], "org.kde.ark"),
        (HARBOR, "Ada", "Same here.", ["default", "Open"], "org.kde.ark"), (("Steam", "steam"), "Dust Rally is ready to play", "The download has finished.", ["default", "Open"], "steam"),
        (("Files", "org.kde.dolphin"), "The stick is full", "Two files were not copied.", ["a", "Show them"], "org.kde.dolphin"), (("TGOS", "org.tgos.Dashboard"), "An update is ready", "It starts the next time you restart.", ["a", "Show the update"], "org.tgos.Dashboard"))]
    notices(v, *six, after=10)
    for name, size, top in ("large", (1920, 1080), "An update is ready"), ("small", (1280, 720), "The stick is full"):
        monitor.size(*size)
        wait(8)
        v.click(size[0] - 80, size[1] - 34)
        wait(3)
        now = heard(v)
        v.picture(f"notices-11-list-{name}")
        v.r.check(top in now and month in now and (name == "small" or "Mara" in now), f"on a screen of {size[0]}x{size[1]} the panel has the notices and the calendar: " + names(now, "notification"))
        for key in ("down", "down", "delete"):
            keys(v, 0.1, key)
        wait(2)
        v.picture(f"notices-11-list-{name}-keyboard")
        now = heard(v)
        v.r.check(top not in now and month in now, f"the arrow keys go to a notice, Delete closes it, and the panel stays: {names(now, 'notification')}")
        keys(v, 0.1, "esc")
        wait(1)
    monitor.size(1920, 1080)
    wait(5)
    v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {LOOKS[1]}")
    wait(5)
    notices(v, UPDATE, [0.2, *HARBOR, "Mara", "Are you on tonight? Dust Rally at eight.", ["inline-reply", "Reply", "mute", "Mute this chat for one hour"], {}, 0])
    v.picture("notices-12-light")
    v.click(1840, 1046)
    wait(3)
    v.picture("notices-12-light-list")
    keys(v, 0.1, "esc")
    the_desktop_is_well(v, "tgos|notification|digitalclock")


@case("D-515", 12)
def a_game_on_one_screen_and_work_on_the_other(v: Edge):
    """Two monitors. A game fills the one with the bar, and somebody works on the other one: a notice must not lie behind the game, where nobody sees it before it is gone (docs/edge-cases.md, UI-04). While the game is played, an ordinary one waits."""
    a_desktop_to_look_at(v, screens=2)
    there = v.answer("systemd-run --user -q --wait --collect --pipe kscreen-doctor -o | sed 's/\\x1b\\[[0-9;]*m//g' | grep -cw connected")      # it needs the desktop's own surroundings
    v.r.check(there == "2", f"{there} screens are on")
    a_window(v, "lab-work")
    a_window(v, "lab-game", full=True)
    place(v, "lab-work", 1, False, False)
    place(v, "lab-game", 0, True, True)
    before = v.screen()
    v.picture("two-screens-01-game")
    notices(v, [0.2, *HARBOR, "Held", "It can wait.", [], {}, 0])
    v.picture("two-screens-02-held")
    v.r.check(v.message(before) == 0, f"a notice waits while the game is played: {v.message(before)} lines of the game have changed")
    place(v, "lab-work", 1, False, True)
    notices(v, [0.2, *HARBOR, "Seen", "Somebody works on the other screen.", [], {}, 0])
    v.picture("two-screens-03-work")
    v.r.check(v.message(before) > 60, f"it lies above the game while somebody works on the other screen: {v.message(before)} lines")
    the_desktop_is_well(v, "tgos|notification|digitalclock")


# a media player comes to the session bus and goes again, as often as the first word says; each one stays for the seconds of the second word, and so long there is none
PLAYERS = r"""
import sys
import gi
from gi.repository import Gio, GLib
V = GLib.Variant
PROPS = {"org.mpris.MediaPlayer2": {"CanQuit": V("b", False), "CanRaise": V("b", False), "HasTrackList": V("b", False), "Identity": V("s", "Lab player"), "DesktopEntry": V("s", "lab-player"),
                                    "SupportedUriSchemes": V("as", []), "SupportedMimeTypes": V("as", [])},
         "org.mpris.MediaPlayer2.Player": {"PlaybackStatus": V("s", "Playing"), "Metadata": V("a{sv}", {"mpris:trackid": V("o", "/lab/1"), "xesam:title": V("s", "A song"), "mpris:length": V("x", 200000000)}),
                                           "CanControl": V("b", True), "CanPlay": V("b", True), "CanPause": V("b", True), "CanGoNext": V("b", True), "CanGoPrevious": V("b", True), "CanSeek": V("b", True),
                                           "Volume": V("d", 1.0), "Position": V("x", 0), "Rate": V("d", 1.0), "MinimumRate": V("d", 1.0), "MaximumRate": V("d", 1.0)}}
XML = "<node>" + "".join(f'<interface name="{name}">' + "".join(f'<property name="{k}" type="{v.get_type_string()}" access="read"/>' for k, v in props.items()) + "</interface>" for name, props in PROPS.items()) + "</node>"
bus = Gio.bus_get_sync(Gio.BusType.SESSION)
for one in Gio.DBusNodeInfo.new_for_xml(XML).interfaces:
    bus.register_object("/org/mpris/MediaPlayer2", one, lambda c, s, p, n, m, a, r: r.return_value(None), lambda c, s, p, n, k: PROPS[n][k], None)
loop = GLib.MainLoop()
def ask(what, *more):
    bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", what, V(*more), None, 0, -1)
def rest(seconds):
    GLib.timeout_add(int(seconds * 1000), loop.quit); loop.run()
for n in range(int(sys.argv[1])):
    ask("RequestName", "(su)", ("org.mpris.MediaPlayer2.labplayer", 4)); rest(float(sys.argv[2]))
    ask("ReleaseName", "(s)", ("org.mpris.MediaPlayer2.labplayer",)); rest(float(sys.argv[2]))
    print("came and went", n + 1, flush=True)
"""


@case("D-516", 12)
def media_players_that_come_and_go(v: Edge):
    """A browser that plays a video, stops and plays the next one: the tray makes the player's part and throws it away each time, and other parts take its memory in between. The bar crashed at the second player (KI-479)."""
    a_desktop_to_look_at(v)
    desktop = v.answer("pgrep -u tgos -x plasmashell | xargs")
    v.out(f"echo {base64.b64encode(PLAYERS.encode()).decode()} | base64 -d > ~/lab-players.py")
    script = v.answer("echo $HOME") + "/lab-players.py"
    in_the_desktop(v, "lab-player", "python3", "-W", "ignore", script, "1", "20")
    wait(8)
    now = heard(v)
    v.picture("players-01-one")
    v.r.check(any("A song" in x for x in now), "the player is in the tray: " + names(now, "button", "push button"))
    wait(35)
    v.r.check(not any("A song" in x for x in heard(v)), "it is gone with its program")
    in_the_desktop(v, "lab-player", "python3", "-W", "ignore", script, "20", "2")
    notices(v, *[[7, *HARBOR, f"Message {n}", "Something new takes the memory of what is gone.", [], {}, 1500] for n in range(1, 11)])
    wait(15)
    v.r.check((said := v.answer("pgrep -u tgos -x plasmashell | xargs")) == desktop, f"the same bar is there after twenty more players: {desktop}, now {said or 'none'}")
    the_desktop_is_well(v, "systemtray|mediacontroller")


# a program with a sign in the bar and a menu behind it, made as most of them are
A_SIGN = r"""
import gi
gi.require_version("Gtk", "3.0")
gi.require_version("AppIndicator3", "0.1")
from gi.repository import AppIndicator3 as I, Gtk
sign = I.Indicator.new("lab-sync", "folder-sync-symbolic", I.IndicatorCategory.APPLICATION_STATUS)
sign.set_title("Harbor Sync")
sign.set_status(I.IndicatorStatus.ACTIVE)
menu = Gtk.Menu()
for word in ("Sync now", "Pause for one hour", "Quit"):
    item = Gtk.MenuItem(label=word)
    item.connect("activate", lambda i: print("chosen:", i.get_label(), flush=True))
    menu.append(item)
menu.show_all()
sign.set_menu(menu)
Gtk.main()
"""
# two fields to write into. It says what stands in them
A_FORM = r"""
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import GLib, Gtk
Gtk.init()
window = Gtk.Window(title="Lab form", default_width=900, default_height=600)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, valign=Gtk.Align.CENTER, spacing=24, margin_start=40, margin_end=40)
for name in ("name", "note"):
    entry = Gtk.Entry(placeholder_text=name, height_request=60)
    entry.connect("changed", lambda e, name: print("typed:", name, e.get_text(), flush=True), name)
    box.append(entry)
window.set_child(box)
window.present()
GLib.MainLoop().run()
"""
# where in its window something with this name is, the first one: from the left, from the top, how wide, how high
WHERE = SCREEN_READER[:SCREEN_READER.index("desktop, seen")] + r"""
for program in (A.get_desktop(0).get_child_at_index(i) for i in range(A.get_desktop(0).get_child_count())):
    for x in below(program) if program and program.get_process_id() in map(int, sys.argv[2:] or [program.get_process_id()]) else ():
        if x.get_name() == sys.argv[1] and x.get_state_set().contains(A.StateType.SHOWING):
            at = x.get_component_iface().get_extents(A.CoordType.WINDOW)
            print(at.x, at.y, at.width, at.height)
            sys.exit()
"""
PASTED = "systemd-run --user -q --wait --collect --pipe timeout 5 wl-paste -n"
PLAYING = "busctl --user get-property org.mpris.MediaPlayer2.elisa /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player PlaybackStatus"


def programs(v: Edge, **files: str) -> None:
    """Programs of the lab, each as ~/lab-NAME.py."""
    v.out("; ".join(f"echo {base64.b64encode(text.encode()).decode()} | base64 -d > ~/lab-{name.replace('_', '-')}.py" for name, text in files.items()))


def click_in_the_bar(v: Edge, name: str) -> None:
    """With the mouse, on a sign in the bar at the lower edge of a screen of 1920 by 1080: a menu of a program opens only where somebody has clicked."""
    at = v.answer(f"python3 -W ignore ~/lab-where.py {shlex.quote(name)}", 60).split()
    if len(at) != 4:
        raise Failed(f"nothing in the bar is called {name}: {names(heard(v), 'button', 'push button')}")
    v.click(int(at[0]) + int(at[2]) // 2, 1046)
    wait(2)


def copies(v: Edge, *what: str) -> None:
    """A program of the person copies something: the words of wl-copy."""
    in_the_desktop(v, "lab-copy", "wl-copy", "--foreground", *what)
    wait(2)


def lines_of(now: dict) -> list[str]:
    return [k for k, x in now.items() if x[0] == "list item"]


def loudest(sound: Path, since: int) -> int:
    """The loudest point that the PC's loudspeakers got after the first SINCE bytes, 0 for silence."""
    data = sound.read_bytes()[max(44, since):]
    return max(map(abs, struct.unpack(f"<{len(data) // 2}h", data[:len(data) // 2 * 2])), default=0)


@case("D-516", 25)
def the_small_windows_of_the_bar(v: Edge):
    """What opens at the bar and over the desktop, beside the notices and the status panel: the sign of a program with its menu, the list behind the arrow, the clipboard with a password that it must not keep, the choice of
    emoji, and the player with a song that is heard. In dark and in light."""
    sound = v.dir / "run/heard.wav"
    a_desktop_to_look_at(v, sound=f"wav,path={sound}")
    programs(v, sign=A_SIGN, where=WHERE, app_reader=APP_READER)
    v.r.say(v.out(SAMPLES))
    home = v.answer("echo $HOME")

    in_the_desktop(v, "lab-sync", "python3", "-W", "ignore", f"{home}/lab-sign.py")
    wait(5)
    now = heard(v)
    v.r.check("Harbor Sync" in now and "Show hidden icons" in now, "a program that starts has its sign in the bar: " + names(now, "button"))
    click_in_the_bar(v, "Harbor Sync")
    v.picture("bar-01-menu-dark")
    keys(v, 0.1, "down")
    keys(v, 0.1, "ret")
    wait(2)
    said = v.answer("journalctl --user -b --no-pager -o cat -u lab-sync | grep ^chosen")
    v.r.check(said == "chosen: Sync now", f"its menu opens and does what was chosen: {said or 'nothing'}")
    click_in_the_bar(v, "Show hidden icons")
    v.picture("bar-02-hidden-dark")
    now = heard(v)
    v.r.check(all(x in now for x in ("Hidden Icons", "Clipboard", "Disks & Devices")), "the arrow shows the hidden ones: " + names(now, "button"))
    keys(v, 0.1, "esc")
    wait(1)
    v.r.check("Hidden Icons" not in heard(v), "Escape closes the list")
    v.out("systemctl --user stop lab-sync")
    wait(3)
    v.r.check("Harbor Sync" not in heard(v), "the sign goes with its program")

    copies(v, "Oat milk and bread")
    copies(v, "https://example.org/a-long-address/with/many/parts?and=a&few=words")
    in_the_desktop(v, "lab-copy", "sh", "-c", "wl-copy --foreground --type image/jpeg < ~/lab/photo.jpg")
    wait(3)
    copies(v, "--sensitive", "hunter2-secret")
    keys(v, 0.1, "meta_l", "v")
    wait(3)
    v.picture("bar-03-clipboard-dark")
    now = heard(v)
    v.r.check("Oat milk and bread" in now and "Clear Secret Data" in now and len(lines_of(now)) > 1, f"Meta+V shows what was copied: {lines_of(now)}")
    v.r.check(not any("hunter2" in x for k, more in now.items() for x in (k, *more)) and not v.yes("grep -rqs hunter2-secret ~/.local/share/klipper"), "a password that a password manager has marked is not in the list, and not on the disk")
    for letter in "oat":
        keys(v, 0.05, letter)
    wait(1)
    v.picture("bar-04-clipboard-search-dark")
    v.r.check(lines_of(heard(v)) == ["Oat milk and bread"], f"typing searches: {lines_of(heard(v))}")
    keys(v, 0.1, "ret")
    wait(2)
    v.picture("bar-04-clipboard-taken-dark")
    first = v.answer(PASTED)
    v.r.say(f"right after a password, Enter takes the line and closes the list; pasted: {first}; the kinds: {v.answer(PASTED.replace('-n', '--list-types'))}")
    v.r.check("Clear History" not in heard(v) and "hunter2" not in first, "right after a password, Enter closes the list, and the password is gone from the clipboard")
    v.r.check(first == "Oat milk and bread", "and the line is on the clipboard at the first press (KI-259)")
    copies(v, "A line without a secret before it")
    keys(v, 0.1, "meta_l", "v")
    wait(3)
    for letter in "oat":
        keys(v, 0.05, letter)
    wait(1)
    keys(v, 0.1, "ret")
    wait(2)
    v.r.check((said := v.answer(PASTED)) == "Oat milk and bread" and "Clear History" not in heard(v), f"Enter takes a line and closes the list; pasted: {said}; the kinds: {v.answer(PASTED.replace('-n', '--list-types'))}")
    keys(v, 0.1, "meta_l", "v")
    wait(2)
    keys(v, 0.1, "delete")
    wait(1)
    now = lines_of(heard(v))
    v.r.check(len(now) > 0 and "Oat milk and bread" not in now, f"Delete takes a line out: {now}")
    keys(v, 0.1, "esc")

    emoji = "[p]lasma-emojier"
    keys(v, 0.1, "meta_l", "dot")
    wait(6)
    v.picture("bar-05-emoji-dark")
    now = in_app(v, emoji)
    v.r.check("Smileys and Emotion" in now, "Meta+. shows the emoji: " + names(now, "button", "push button", "page tab")[:300])
    for letter in "pizza":
        keys(v, 0.05, letter)
    wait(2)
    v.picture("bar-06-emoji-search-dark")
    keys(v, 0.1, "ret")
    wait(2)
    v.r.check((said := v.answer(PASTED)) == "\N{SLICE OF PIZZA}", f"a word and Enter copy one: {said}")
    keys(v, 0.1, "esc")
    wait(2)
    v.r.check(not v.yes(f"pgrep -f '{emoji}'") or not in_app(v, emoji), "and Escape closes the window")

    before = sound.stat().st_size
    wait(5)
    v.r.check(loudest(sound, before) == 0, f"the PC is silent: {loudest(sound, before)}")
    keys(v, 0.1, "volumeup")
    wait(3)
    v.picture("bar-07-louder-dark")
    v.r.check((loud := loudest(sound, before)) > 100, f"a key for the volume gives a sound: {loud}")
    in_the_desktop(v, "lab-elisa", "elisa", f"{home}/lab/song.flac")
    wait(15)
    v.out("busctl --user call org.mpris.MediaPlayer2.elisa /org/mpris/MediaPlayer2 org.mpris.MediaPlayer2.Player Play")
    before = sound.stat().st_size
    wait(5)
    now = heard(v)
    v.r.check("Night Drive" in now and loudest(sound, before) > 200, f"a song that plays has its sign in the bar, and is heard ({loudest(sound, before)}): " + names(now, "button"))
    click_in_the_bar(v, "Night Drive")
    v.picture("bar-08-player-dark")
    now = heard(v)
    v.r.check(all(any(x in k for k in now) for x in ("Pause", "Next Track")), "a click shows who plays it, and the buttons: " + names(now, "button", "push button", "label", "slider"))
    press(v, "Pause")
    wait(2)
    before = sound.stat().st_size
    wait(4)
    v.r.check(v.answer(PLAYING) == 's "Paused"' and loudest(sound, before) == 0 and "Play" in heard(v), f"Pause stops it: {v.answer(PLAYING)}, {loudest(sound, before)}")
    press(v, "Play")
    wait(2)
    v.r.check(v.answer(PLAYING) == 's "Playing"', f"and Play goes on: {v.answer(PLAYING)}")

    v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {LOOKS[1]}")
    wait(4)
    v.picture("bar-08-player-light")
    keys(v, 0.1, "esc")
    v.out("systemctl --user stop lab-elisa; pkill -x elisa")
    wait(3)
    v.r.check("Night Drive" not in heard(v), "the sign goes with the player")
    in_the_desktop(v, "lab-sync", "python3", "-W", "ignore", f"{home}/lab-sign.py")
    wait(4)
    for name, picture in ("Harbor Sync", "01-menu"), ("Show hidden icons", "02-hidden"):
        click_in_the_bar(v, name)
        v.picture(f"bar-{picture}-light")
        keys(v, 0.1, "esc")
        wait(1)
    copies(v, "--sensitive", "hunter2-secret")
    keys(v, 0.1, "meta_l", "v")
    wait(3)
    v.picture("bar-03-clipboard-light")
    keys(v, 0.1, "esc")
    keys(v, 0.1, "meta_l", "dot")
    wait(5)
    v.picture("bar-05-emoji-light")
    keys(v, 0.1, "esc")
    the_desktop_is_well(v, "tgos|systemtray|clipboard|mediacontroller|emoji")


ITS_TITLE = 1730, 45          # a notice in the corner of a screen of 1920 by 1080, away from its buttons


@case("D-516", 20)
def a_stick_that_is_plugged_in(v: Edge):
    """A stick is plugged in while somebody works: one notice in the corner where all notices come (D-597), which leaves the keyboard where it was, and no panel. A press on it opens the stick. It is
    made safe to pull out while a program still reads from it and after that, and pulled out. Then it is pulled out without a word. In dark and in light."""
    stick = v.dir / "run/stick.raw"
    with stick.open("wb") as f:
        f.truncate(256 << 20)
    run("mkfs.vfat", "-F", "32", "-n", "HOLIDAY", stick, check=True)
    run("mcopy", "-i", stick, REPO / "LICENSE", "::LICENSE.txt", check=True)
    a_desktop_to_look_at(v, more=f"-blockdev driver=raw,node-name=stick,file.driver=file,file.filename={stick}")
    programs(v, where=WHERE)
    mounted, sign = "findmnt -nro TARGET -S LABEL=HOLIDAY", "Disks & Devices"

    def plug() -> None:
        v.qmp("device_add", driver="usb-storage", id="stick", drive="stick")
        wait(6)

    def pull() -> None:
        v.qmp("device_del", id="stick")
        wait(4)

    def line() -> str:
        return " ".join(heard(v).get("HOLIDAY", ("",) * 4)[1:2])

    a_window(v, "lab-work")
    plug()
    v.picture("stick-01-came-dark")
    now = heard(v)
    v.r.check(now.get("HOLIDAY", ("nothing",))[0] == "notification", f"a stick that is plugged in has a notice and opens no panel: HOLIDAY is a {now.get('HOLIDAY', ('nothing',))[0]}")
    v.r.check("USB Device Detected" not in now, "and it is the only one: the system's own has made room for it")
    v.r.check(windows_of(v)["lab-work"]["active"], "and the keyboard stays where somebody writes")
    v.r.check(not v.answer(mounted), "nothing on it was opened by itself")
    v.click(*ITS_TITLE)
    wait(8)
    v.picture("stick-02-opened-dark")
    there = v.answer(mounted)
    v.r.check(there.endswith("/HOLIDAY") and any("HOLIDAY" in x for x in windows_of(v)), f"a press opens it in Files: {there or 'not mounted'}; {list(windows_of(v))}")
    v.out("pkill -x dolphin")
    click_in_the_bar(v, sign)
    v.picture("stick-03-panel-dark")
    now = heard(v)
    v.r.check(" free of " in line(), f"its line says how much room it has: {line()}")
    away = next((x for x in now if re.search(r"(?i)remove|eject", x) and x != "Remove All"), "")
    in_the_desktop(v, "lab-reads", "sh", "-c", f"exec 3< {there}/LICENSE.txt; exec sleep 900")
    wait(1)
    press(v, away)
    wait(8)
    v.picture("stick-04-in-use-dark")
    v.r.check(bool(v.answer(mounted)) and "sleep" in line(), f"while a program reads from it, it stays, and the line names the program: {line()}")
    v.out("systemctl --user stop lab-reads")
    press(v, away)
    said = next((x for x in (line() for _ in range(3)) if "safely" in x), "nothing")          # for about five seconds, and then the line goes
    v.picture("stick-05-safe-dark")
    v.r.check(not v.answer(mounted) and said != "nothing", f"then it can go, and the line says so: {said}")
    pull()
    wait(6)
    v.r.check("HOLIDAY" not in heard(v), "it goes from the list when it is pulled out")
    keys(v, 0.1, "esc")

    v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {LOOKS[1]}")
    wait(4)
    plug()
    v.picture("stick-01-came-light")
    wait(10)
    now = heard(v).get("HOLIDAY", ("nothing",))[0]                                            # the icon on the desktop has the same name, and stays
    v.r.check(now != "notification", f"the message goes by itself: HOLIDAY is a {now}")
    click_in_the_bar(v, sign)
    v.picture("stick-03-panel-light")
    press(v, "HOLIDAY")
    wait(6)
    v.r.check(bool(v.answer(mounted)), "opened from the panel")
    pull()
    wait(6)
    v.r.check(not v.answer(mounted) and "HOLIDAY" not in heard(v), f"pulled out without a word: nothing of it is left: {v.answer(mounted) or 'no folder'}")
    v.picture("stick-06-pulled-out-light")
    the_desktop_is_well(v, "tgos|devicenotifier|systemtray")


# the windows of a drive, and the first name in each icon's file, whatever the file is called: the others are those of its menu
DRIVE_WINDOW, DRIVES_PROGRAM = "[t]gos-drives (open|eject|format)", "/usr/libexec/tgos/tgos-drives"
ICONS = "for f in ~/Desktop/*; do grep -qs ^X-TGOS-Drive= \"$f\" && grep -m1 ^Name= \"$f\"; done | cut -d= -f2- | LC_ALL=C sort"
WATCHES = "pgrep -fc '[t]gos-drives watch'"


@case("D-590 D-591", 35)
def drives_that_come_and_go(v: Edge):
    """An icon on the desktop for each drive that can be taken out, and gone with it. A boot stick is opened and used, while a stick beside it stays as it is to the last byte. A program that still reads from it keeps it from
    being ejected, and is named. It is taken out in the moment when “Eject” is through, and everything is on it. A blank stick, an encrypted one, a card in a built-in reader. One is pulled out without a word, and the PC is cut off
    with one in it."""
    sizes = {"boot": 4 << 30, "plain": 2 << 30, "blank": 1 << 30, "card": 2 << 30}
    files = {name: v.dir / f"run/{name}.raw" for name in sizes}
    for name, file in files.items():
        with file.open("wb") as f:
            f.truncate(sizes[name])
    for name, parts, fat, big in (("boot", "label: gpt\n2048,1048576,U\n", ["-n", "GPARTED"], 512 << 10), ("plain", "label: dos\n2048,,c\n", [], 2046 << 10), ("card", "label: dos\n2048,,c\n", ["-n", "PHOTOS"], 2046 << 10)):
        run("sfdisk", "-q", files[name], input=parts, check=True)
        run("mkfs.vfat", "-F", "32", *fat, "--offset=2048", files[name], big, check=True)
        run("mcopy", "-i", f"{files[name]}@@1M", REPO / "LICENSE", "::LICENSE.txt", check=True)
    more = "-device sdhci-pci -drive if=none,id=slot -device sd-card,id=card,drive=slot " + " ".join(f"-blockdev driver=raw,node-name={name},file.driver=file,file.filename={file}" for name, file in files.items())
    a_desktop_to_look_at(v, more=more)
    programs(v, where=WHERE, app_reader=APP_READER)
    v.out("gsettings set org.gnome.desktop.interface toolkit-accessibility true")
    mounted = lambda: v.answer("findmnt -nro TARGET,FSTYPE | grep ^/run/media/ | LC_ALL=C sort").splitlines()
    device = lambda name: v.answer(f"lsblk -dnrbo NAME,SIZE,RM,TYPE | awk '$2 == {sizes[name]} && $1 !~ /^vd/ {{ print \"/dev/\" $1 }}' | {'grep' if name == 'card' else 'grep -v'} mmcblk")
    sha = lambda name: run("sha256sum", files[name], check=True).stdout.split()[0]

    def plug(name: str) -> None:
        v.qmp("device_add", driver="usb-storage", id=name, drive=name, removable=True)

    def pull(name: str) -> None:
        v.qmp("device_del", id=name)
        wait(2)

    def icons(*want: str) -> str:
        """The names of the icons as soon as they are these, or after 20 s."""
        for _ in range(20):
            if (now := v.answer(ICONS).splitlines()) == sorted(want):
                return ""
            wait(1)
        return f"the icons are {now}"

    def starts(what: str, *more: str) -> dict:
        """The program that an icon starts, and what stands in its window."""
        in_the_desktop(v, f"lab-{what}", DRIVES_PROGRAM, what, *more)
        wait(6)
        return in_app(v, DRIVE_WINDOW)

    def ends() -> bool:
        """The process that waits for drives goes a minute after the last one."""
        for _ in range(20):
            if v.answer(WATCHES) == "0":
                return True
            wait(5)
        return False

    def words(now: dict) -> str:
        return " / ".join(name for name, x in now.items() if x[0] in ("label", "heading", "button", "push button"))

    v.r.check(ends() and not (said := icons()), "without such a drive there is no icon, and no process that waits for one")
    plug("plain")
    plug("boot")
    said = icons("GPARTED", "2 GB USB")
    v.r.check(not said, "two sticks are plugged in, and each has an icon with a plain name, also the one that only has a start partition" + f": {said}" * bool(said))
    v.picture("drives-01-two-sticks")
    v.r.check(not mounted(), f"nothing on them was opened by itself: {mounted()}")
    before = sha("plain")
    wait(12)                                                         # the message at the bar has the same name
    at = v.answer("python3 -W ignore ~/lab-where.py GPARTED", 60).split()
    if len(at) != 4:
        raise Failed(f"no icon on the desktop is called GPARTED: {sorted(heard(v))}")
    v.click(int(at[0]) + int(at[2]) // 2, int(at[1]) + int(at[3]) // 3)
    keys(v, 0.1, "ret")
    wait(8)
    v.picture("drives-02-opened")
    v.r.check(mounted() == ["/run/media/tgos/GPARTED vfat"] and any("GPARTED" in x for x in windows_of(v)), f"its icon opens it in Files: {mounted()}; {list(windows_of(v))}")
    boot = device("boot")
    v.out("echo hello > ~/lab-letter.txt")
    in_the_desktop(v, "lab-open", DRIVES_PROGRAM, "open", boot, v.answer("echo ~/lab-letter.txt"))
    wait(5)
    v.r.check(v.answer("cat /run/media/tgos/*/lab-letter.txt 2>/dev/null") == "hello", "a file that is dropped on the icon is copied onto the stick")
    v.out("echo another > ~/lab-letter.txt")
    in_the_desktop(v, "lab-open", DRIVES_PROGRAM, "open", boot, v.answer("echo ~/lab-letter.txt"))
    wait(6)
    v.picture("drives-03-name-taken")
    asks = any("Exists" in x for x in windows_of(v))
    keys(v, 0.1, "esc")
    wait(3)
    v.r.check(asks and v.answer("cat /run/media/tgos/*/lab-letter.txt 2>/dev/null") == "hello", "one with a name that is taken replaces nothing: a window asks first")
    v.out("pkill -x dolphin; cp $(for f in ~/Desktop/*; do grep -qs '^Name=GPARTED' \"$f\" && echo \"$f\"; done | head -1) ~/Desktop/mine; seq 1 40000000 > /run/media/tgos/GPARTED/lab-long.txt")
    in_the_desktop(v, "lab-reads", "sh", "-c", "exec 3< /run/media/tgos/GPARTED/LICENSE.txt; exec sleep 900")
    now = starts("eject", boot)
    for _ in range(60):
        if "Ejecting…" not in now:
            break
        wait(1)
        now = in_app(v, DRIVE_WINDOW)
    v.picture("drives-04-in-use")
    v.r.check("“GPARTED” is still in use" in now and "sleep has files on it open" in words(now) and mounted() == ["/run/media/tgos/GPARTED vfat"], f"while a program reads from it it isn't ejected, and the window names the program: {words(now)}")
    v.out("systemctl --user stop lab-reads; echo goodbye > /run/media/tgos/GPARTED/lab-last.txt")
    in_app(v, DRIVE_WINDOW, "Eject")
    for _ in range(100):                                             # some of it can still be on its way to the stick
        now = in_app(v, DRIVE_WINDOW)
        if "Ejecting…" not in now:
            break
        wait(1)
    left = v.answer(f"{ICONS}; findmnt -nro TARGET | grep ^/run/media/")
    pull("boot")
    v.picture("drives-05-ejected")
    v.r.check(any("can be taken out now" in x for x in now) and left == "2 GB USB", f"“Eject” closes it, and its icon goes, also a copy of it with another name: {words(now)} {left}")
    in_app(v, DRIVE_WINDOW, "Close")
    there, whole = (run("bash", "-c", f"{{ {what}; }} 2>&1 | sha256sum | cut -c1-16", "bash", f"{files['boot']}@@1M").stdout.strip()
                    for what in ('for f in letter last long; do mtype -i "$1" "::lab-$f.txt"; done', "echo hello; echo goodbye; seq 1 40000000"))
    v.r.check(bool(there) and there == whole, f"everything is on the stick that was taken out in that moment: {there} {whole}")

    v.out("systemctl --user stop tgos-drives")
    was = v.answer(ICONS)
    v.out("systemctl --user start tgos-drives")
    said = icons("2 GB USB")
    v.r.check(was == "2 GB USB" and not said, f"an icon stays when the process ends, so that it keeps its place: {was or 'none'} {said}")
    pull("plain")
    said = icons()
    v.r.check(not said and before == sha("plain"), "a stick that nobody opened is pulled out, its icon goes, and it is the same to the last byte" + f": {said}" * bool(said))
    plug("blank")
    said = icons("1 GB USB")
    empty, now = sha("blank"), starts("open", device("blank"))
    v.picture("drives-06-blank")
    v.r.check(not said and "TGOS finds nothing on this 1 GB USB drive" in now and empty == sha("blank"), f"a blank stick has an icon too, and its window says why nothing opens: {said} {words(now)}")
    in_app(v, DRIVE_WINDOW, "Close")
    v.out(f"d={device('blank')}; printf holiday | sudo cryptsetup luksFormat -q --type luks2 --pbkdf pbkdf2 --pbkdf-force-iterations 1000 $d - && printf holiday | sudo cryptsetup open $d lab-private - && "
          "sudo mkfs.ext4 -q -L PRIVATE -E root_owner=$(id -u):$(id -g) /dev/mapper/lab-private && sudo cryptsetup close lab-private")
    pull("blank")
    plug("blank")
    said = icons("1 GB USB")
    in_the_desktop(v, "lab-open", DRIVES_PROGRAM, "open", device("blank"))
    wait(6)
    v.picture("drives-07-password")
    keys(v, 0.1, *"wrong", "ret")
    wait(6)
    now = in_app(v, DRIVE_WINDOW)
    v.r.check(not said and "That isn't its password." in now, f"an encrypted stick asks for its password, and a wrong one is told: {said} {words(now)}")
    in_app(v, DRIVE_WINDOW, "Try Again")
    wait(5)
    keys(v, 0.1, *"holiday", "ret")
    wait(8)
    v.picture("drives-08-unlocked")
    v.r.check(mounted() == ["/run/media/tgos/PRIVATE ext4"] and any("PRIVATE" in x for x in windows_of(v)), f"the right one opens it: {mounted()}; {list(windows_of(v))}")
    said = icons("PRIVATE")
    v.r.check(not said, "and it is one drive with one icon, which has the name of what is in it" + f": {said}" * bool(said))
    pull("blank")
    said = icons()
    v.r.check(not said, "it is pulled out without a word, and its icon goes" + f": {said}" * bool(said))
    v.r.check(v.answer("lsblk -nro TYPE | grep -c crypt") == "0" and not mounted(), f"nothing of it is left open: {mounted()}")

    v.qmp("blockdev-insert-medium", id="card", **{"node-name": "card"})
    said = icons("PHOTOS")
    v.r.check(not said, "a card in a built-in reader has an icon" + f": {said}" * bool(said))
    in_the_desktop(v, "lab-open", DRIVES_PROGRAM, "open", device("card"))
    wait(6)
    there = mounted()
    v.r.check(there == ["/run/media/tgos/PHOTOS vfat"], f"it opens too: {there}")
    v.out("pkill -x dolphin; true")
    now = starts("eject", device("card"))
    v.qmp("blockdev-remove-medium", id="card")
    said = icons()
    v.r.check(not now and not said, "and taken out" + f": {said} {words(now)}" * bool(said or now))
    v.r.check(ends(), "a minute after the last one the process ends")
    the_desktop_is_well(v, "devicenotifier|desktopcontainment|tgos")
    bad = v.answer("sudo journalctl -b --no-pager -o short | grep -E 'tgos-drive|small-window' | grep -E 'avc: |Traceback|SIGSYS|signal=SYS|status=[1-9]|Failed with' | head -20")
    v.r.check(not bad, "no protection of the system stopped these programs, and none of them failed" + f":\n{bad}" * bool(bad))

    plug("plain")
    said = icons("2 GB USB")
    v.out("sync")
    v.cut()
    v.start()
    v.r.check(not said and v.answer(ICONS) == "2 GB USB", f"the PC is cut off with a stick in it, and the icon's file is left: {said}")
    a_desktop_to_look_at(v, more=more)
    said = icons()
    v.r.check(not said, "the next time somebody signs in without it, it is gone" + f": {said}" * bool(said))


@case("D-595", 20)
def a_press_on_a_notice(v: Edge):
    """The mouse presses on the notices themselves and on none of their buttons, and each opens what it is about: a stick that holds nothing but a start partition, a keyboard, two warnings of TGOS whose program has ended, and a
    question of Files, which gets no answer from it. An urgent one that can wait for the end of a game leaves the game alone after a while, and is back when the game ends (D-596)."""
    stick = v.dir / "run/stick.raw"
    with stick.open("wb") as f:
        f.truncate(256 << 20)
    run("sgdisk", "-n", "1:2048:0", "-t", "1:ef00", stick, check=True)
    run("mkfs.vfat", "-F", "32", "-n", "HOLIDAY", "--offset", "2048", stick, str(254 << 10), check=True)
    run("mcopy", "-i", f"{stick}@@1M", REPO / "LICENSE", "::LICENSE.txt", check=True)
    a_desktop_to_look_at(v, more=f"-global qemu-xhci.p2=8 -global qemu-xhci.p3=8 -blockdev driver=raw,node-name=stick,file.driver=file,file.filename={stick}")      # with four ports the fourth device brings a hub
    mounted, disks = "findmnt -nro TARGET -S LABEL=HOLIDAY", "pgrep -x gnome-disks"

    def in_front() -> str:
        return next((name for name, w in windows_of(v).items() if w["active"]), "nothing")

    def pressed(picture: str) -> str:
        """Which window is in front after a press."""
        v.picture(f"press-{picture}")
        v.click(*ITS_TITLE)
        wait(8)
        v.picture(f"press-{picture}-opened")
        return in_front()

    def warned(title: str, words: str, hints: dict) -> None:
        """From a program that has ended before somebody presses, as TGOS's own do."""
        notices(v, [0.2, "TGOS", "drive-harddisk", title, words, [], {"desktop-entry": "org.tgos.Warnings", **hints}, 0])
        v.out("systemctl --user stop lab-sender")

    v.qmp("device_add", driver="usb-storage", id="stick", drive="stick")
    wait(6)
    v.r.check("HOLIDAY" in heard(v) and not v.answer(mounted), "a stick whose only partition is one to start from has its notice, and nothing on it was opened by itself")
    now = pressed("01-stick")
    v.r.check(v.answer(mounted).endswith("/HOLIDAY") and "HOLIDAY" in now, f"a press on it opens its folder: {v.answer(mounted) or 'not mounted'}, in front is {now}")

    v.qmp("device_add", driver="usb-kbd", id="keys")
    wait(2)
    ports = v.answer("cat /sys/bus/usb/devices/*/removable | sort | uniq -c | xargs")
    # KDE says so only of a device at a port that the firmware calls one for plugging in, and a virtual PC's calls none so
    notices(v, [0.2, "Plasma Workspace", "drive-removable-media-usb", "USB Device Detected", "A USB device has been connected.", [],
                {"x-kde-appname": "plasma_workspace", "x-kde-eventId": "deviceAdded", "desktop-entry": "org.kde.kded6"}, 0])
    now = pressed("02-keyboard")
    v.r.check("Keyboard" in now, f"a keyboard was plugged in, and the notice about it is sent by this case: a press opens its settings, in front is {now} (what the ports are to the kernel: {ports})")

    warned("A program ended", "It used all of the memory.", {"x-tgos-opens": "problems"})
    now, page = pressed("03-problems"), v.answer("pgrep -fa '[b]in/tgos-dashboard'")
    v.r.check(now == "Security" and "--page problems" in page, f"a warning of TGOS opens the page that it is about: in front is {now} ({page})")
    before = set(windows_of(v))
    warned("A disk is failing", "Copy what matters to another disk today.", {"x-tgos-opens": "disks"})
    now = pressed("04-disks")
    v.r.check(now not in before and bool(v.answer(disks)), f"one about a disk opens Disks: in front is {now}")

    v.out("rm -f ~/lab-said")
    notices(v, [0.2, "Files", "org.kde.dolphin", "Replace LICENSE.txt?", "There is one with this name already.", ["replace", "Replace", "keep", "Keep Both"], {"desktop-entry": "org.kde.dolphin"}, 0])
    now, said = pressed("05-question"), heard_back(v, "ActionInvoked")
    v.r.check("HOLIDAY" in now and not said, f"a press on a question brings its program to the front and answers nothing: in front is {now}, the program heard {said or 'nothing'}")

    v.out("systemctl --user stop lab-sender; pkill -x dolphin; pkill -x systemsettings; pkill -x gnome-disks; pkill -f '[b]in/tgos-dashboard'")
    press(v, "Close")                                   # the question, which nobody has answered
    wait(6)
    clean = v.screen()
    a_window(v, "lab-game", full=True)
    before = v.screen()
    warned("Two disks hold the same TGOS", "Disconnect one of them.", {"x-tgos-opens": "disks", "x-tgos-steps-aside": True, "urgency": 2})
    v.picture("press-06-game")
    v.r.check(v.message(before) > 60, f"an urgent notice comes above a game that fills the screen: {v.message(before)} lines")
    wait(18)
    v.picture("press-06-game-later")
    v.r.check(v.message(before) == 0, f"after a while the game has the screen for itself again: {v.message(before)} lines of it are covered")
    v.out("systemctl --user stop lab-game")
    wait(5)
    v.r.check(v.message(clean) > 60, f"when the game ends the notice is there: {v.message(clean)} lines")
    now = pressed("07-after-the-game")
    v.r.check(bool(v.answer(disks)), f"and a press opens Disks: in front is {now}")
    the_desktop_is_well(v, "tgos|notification|devicenotifier")


@case("D-592", 35)
def a_drive_is_formatted(v: Edge):
    """“Format…” on a PC with several disks. It is offered for none that TGOS runs from, also not for the second one of a system on two disks. The question names the drive, its size and what is lost, and Enter is “Cancel”. A boot stick is
    formatted, and every other disk stays as it is to the last byte. A program that reads from it, or another stick in its place, stops it. The drive with the key of the updates is named. A disk with another system is refused, and of one
    that is built in the program Disks formats one partition, after a question of its own."""
    sizes = {"boot": 4 << 30, "plain": 2 << 30, "blank": 1 << 30, "data": 3 << 30, "other": 5 << 30, "half": 6 << 30}
    files = {name: v.dir / f"run/{name}.raw" for name in sizes}
    for name, file in files.items():
        with file.open("wb") as f:
            f.truncate(sizes[name])
    for name, parts, start, label, big in (("boot", "label: gpt\n2048,1048576,U\n", 2048, "GPARTED", 512 << 10), ("plain", "label: dos\n2048,,c\n", 2048, "", 2046 << 10), ("data", "label: gpt\n2048,4194304\n", 2048, "ARCHIVE", 2 << 20),
                                           ("other", "label: gpt\n2048,1048576,U\n1050624,4194304\n", 1050624, "WORK", 2 << 20), ("half", "label: gpt\n2048,4194304\n4196352,4194304\n", 4196352, "BESIDE", 2 << 20)):
        run("sfdisk", "-q", files[name], input=parts, check=True)
        run("mkfs.vfat", "-F", "32", *(["-n", label] if label else []), f"--offset={start}", files[name], big, check=True)
        run("mcopy", "-i", f"{files[name]}@@{start * 512}", REPO / "LICENSE", "::LICENSE.txt", check=True)
    more = " ".join(f"-blockdev driver=raw,node-name={name},file.driver=file,file.filename={file}" for name, file in files.items()) + "".join(f" -device nvme,serial={name},drive={name}" for name in ("data", "other", "half"))
    a_desktop_to_look_at(v, more=f"-global qemu-xhci.p2=8 -global qemu-xhci.p3=8 {more}")
    programs(v, where=WHERE, app_reader=APP_READER)
    v.out("gsettings set org.gnome.desktop.interface toolkit-accessibility true")
    mounted = lambda: v.answer("findmnt -nro TARGET,FSTYPE | grep ^/run/media/ | LC_ALL=C sort").splitlines()
    device = lambda name: v.answer(f"lsblk -dnrbo NAME,SIZE | awk '$2 == {sizes[name]} && $1 !~ /^vd/ {{ print \"/dev/\" $1 }}'")
    sha = lambda *names: [run("sha256sum", files[name], check=True).stdout.split()[0] for name in names]
    offered = lambda: v.answer("for d in $(lsblk -nrpo NAME,TYPE | awk '$2 == \"disk\" || $2 == \"part\" { print $1 }'); do udevadm info -q property $d | grep -q ^TGOS_DRIVE_FORMAT=1 && echo $d; done").split()

    def starts(what: str, on: str) -> dict:
        in_the_desktop(v, f"lab-{what}", DRIVES_PROGRAM, what, on)
        return page()

    def page(after: int = 6) -> dict:
        """What stands in the window, as soon as it is through with what it does."""
        wait(after)
        for _ in range(60):
            if not {"Looking at the drive…", "Formatting…"} & {*(now := in_app(v, DRIVE_WINDOW))}:
                break
            wait(1)
        return now

    def words(now: dict) -> str:
        return " / ".join(name for name, x in now.items() if x[0] in ("label", "heading", "button", "push button"))

    v.qmp("device_add", driver="usb-storage", id="plain", drive="plain", removable=True)
    v.qmp("device_add", driver="usb-storage", id="boot", drive="boot", removable=True)
    wait(10)
    system = "/dev/" + v.answer("lsblk -nrso NAME,TYPE $(findmnt -nro SOURCE /sysroot | sed 's/\\[.*//') | awk '$2 == \"disk\" { print $1 }' | head -1")
    boot, plain, data, other, half = map(device, ("boot", "plain", "data", "other", "half"))
    # `bootc install` made this VM's disk and writes no line for the system into /etc/fstab. TGOS's installer does, and by it the names of the drives know the system's own
    v.out("echo \"UUID=$(findmnt -nro UUID /sysroot) / btrfs defaults 0 0\" | sudo tee -a /etc/fstab; sudo udevadm trigger --settle --subsystem-match=block")
    before, now = sha("plain", "data", "other"), offered()
    v.r.check(not [x for x in now if x.startswith(system)] and {boot + "1", plain + "1", data + "p1", other + "p2", half + "p2"} <= {*now}, f"“Format…” is offered for the drives beside the system's own ({system}): {now}")
    v.out(f"sudo btrfs device add -f {half}p1 /var && sudo udevadm trigger --settle {half} {half}p1 {half}p2")
    now = offered()
    v.r.check(not [x for x in now if x.startswith((system, half))] and data + "p1" in now, f"it goes from all of a disk that the system has spread to: {now}")
    for on, what in ((system, "the disk of the system"), (half + "p2", "what is beside the system's second half")):
        now = starts("format", on)
        v.r.check("TGOS runs from it." in now and "Format" not in now, f"and asked for by hand, {what} ({on}) is refused: {words(now)}")
        in_app(v, DRIVE_WINDOW, "Close")
    v.out(f"sudo btrfs device remove {half}p1 /var && sudo udevadm trigger --settle {half} {half}p1 {half}p2")

    in_the_desktop(v, "lab-files", "dolphin", "--new-window", v.answer("echo $HOME"))
    wait(10)
    in_kwin(v, 'for (const w of workspace.windowList()) if (w.resourceClass == "org.kde.dolphin") w.frameGeometry = {x: 400, y: 20, width: 1200, height: 980};')      # high enough for all of the list
    wait(2)
    for name, picture in ((v.answer("udevadm info -q property --value --property=UDISKS_NAME $(findmnt -nro SOURCE /sysroot | sed 's/\\[.*//')"), "00-menu-of-the-system"), ("GPARTED", "01-menu")):
        at = v.answer(f"python3 -W ignore ~/lab-where.py {shlex.quote(name)} $(pgrep -x dolphin)", 60).split()
        inside = next((x["inside"] for title, x in windows_of(v).items() if "Files" in title), None)
        if len(at) != 4 or not inside:
            v.picture(f"format-{picture}")
            v.r.check(False, f"Files has a drive with the name {name or 'of the system'}: {names(in_app(v, '[d]olphin'), 'list item')}")
            now = {} if name != "GPARTED" else starts("format", boot)
            continue
        right_click(v, inside[0] + int(at[0]) + 40, inside[1] + int(at[1]) + int(at[3]) // 2)
        on_the_keys(v, "up*3")                                       # the last two hide the line and the whole group. A screen reader hears nothing of a menu of Files
        v.picture(f"format-{picture}")
        on_the_keys(v, "ret")
        now = page()
        if name != "GPARTED":
            v.r.check(not now, f"nothing in the menu of the system's drive ({name}) leads to it: {words(now)}")
            on_the_keys(v, "esc")                                    # the window with its properties
    v.picture("format-02-question")
    v.r.check("Format “GPARTED”?" in now and any("Everything on this 4 GB USB drive is deleted and can't be brought back." in x for x in now), f"“Format…” in the menu of a drive in Files asks first. The question names the drive and its size, and says that everything on it goes: {words(now)}")
    keys(v, 0.1, "ret")
    wait(2)
    there = run("mtype", "-i", f"{files['boot']}@@1M", "::LICENSE.txt").stdout
    v.r.check(not in_app(v, DRIVE_WINDOW) and not mounted() and there == (REPO / "LICENSE").read_text(), f"Enter is “Cancel”: nothing is deleted, and the stick is closed again: {mounted()}")
    v.out("systemctl --user stop lab-files; true")
    starts("open", boot)
    in_the_desktop(v, "lab-reads", "sh", "-c", "exec 3< /run/media/tgos/GPARTED/LICENSE.txt; exec sleep 900")
    starts("format", boot)
    in_app(v, DRIVE_WINDOW, "Format")
    now = page()
    v.picture("format-03-in-use")
    v.r.check("“GPARTED” wasn't formatted" in now and "sleep has files on it open" in words(now) and mounted() == ["/run/media/tgos/GPARTED vfat"], f"while a program reads from it nothing is deleted, and the window names the program: {words(now)}")
    v.out("systemctl --user stop lab-reads")
    in_app(v, DRIVE_WINDOW, "Try Again")
    page(2)
    in_app(v, DRIVE_WINDOW, "Format")
    wait(15)
    v.picture("format-04-done")
    there = mounted()
    room = v.answer(f"findmnt -nrbo SIZE {there[0].split()[0]}") if len(there) == 1 else ""
    v.r.check(len(there) == 1 and there[0].endswith(" exfat") and room.isdigit() and int(room) > sizes["boot"] * 0.98, f"then all of it is one empty place for files, open in Files: {there}, {room or 'no'} bytes of {sizes['boot']}")
    said = v.answer("systemctl --user is-active ntfs-nag.service; journalctl --user -b --no-pager -o cat -u ntfs-nag.service | grep 'new exfat count'")
    v.r.check(said == "active", f"and no notice calls its file system unsupported (D-593): {said}")
    v.r.check(before == sha("plain", "data", "other"), "every other disk is the same to the last byte")
    v.out("pkill -x dolphin; true")

    now = starts("format", other + "p2")
    v.picture("format-05-another-system")
    v.r.check(any("another system is installed on this drive" in x for x in now) and "Format" not in now, f"a disk with another system is refused: {words(now)}")
    in_app(v, DRIVE_WINDOW, "Close")
    in_the_desktop(v, "lab-format", DRIVES_PROGRAM, "format", data + "p1")
    wait(12)
    in_app(v, "[g]nome-disks", "Next")
    now = in_app(v, "[g]nome-disks")
    v.picture("format-06-disks")
    v.r.check(any("all data on the volume will be lost" in x for x in now) and data + "p1" in now and before[1:] == sha("data", "other"), f"of a disk that is built in, Disks asks about the one partition, and nothing is deleted before that: {words(now)}")
    v.out("pkill -f '[g]nome-disks'; true")

    starts("open", plain)
    v.out("pkill -x dolphin; mkdir -m 700 \"$(findmnt -nro TARGET " + plain + "1)/TGOS-update-keys\"; sync")
    now = starts("format", plain)
    v.picture("format-07-key")
    v.r.check("Format the drive with the TGOS update key?" in now, f"the drive with the key of the updates is named: {words(now)}")
    v.qmp("device_del", id="plain")
    wait(3)
    v.qmp("device_add", driver="usb-storage", id="blank", drive="blank", removable=True)
    wait(6)
    empty, there = sha("plain", "blank"), device("blank")
    in_app(v, DRIVE_WINDOW, "Format")
    now = page()
    v.picture("format-08-another-stick")
    v.r.check(any("wasn't formatted" in x for x in now) and empty == sha("plain", "blank"), f"the question was about that stick: another one in its place ({plain}, now {there}) isn't formatted: {words(now)}")
    the_desktop_is_well(v, "devicenotifier|desktopcontainment|tgos")
    bad = v.answer("sudo journalctl -b --no-pager -o short | grep -E 'tgos-drive|small-window' | grep -E 'avc: |Traceback|SIGSYS|signal=SYS|status=[1-9]|Failed with' | head -20")
    v.r.check(not bad, "no protection of the system stopped these programs, and none of them failed" + f":\n{bad}" * bool(bad))


@case("D-516", 15)
def typing_with_a_finger(v: Edge):
    """A PC with a touch screen: a finger on a field brings the keys, and they write. A click with the mouse brings none. In dark and in light."""
    a_desktop_to_look_at(v, more="-device virtio-multitouch-pci")
    programs(v, form=A_FORM)

    def touch(x: int, y: int) -> None:
        finger = {"slot": 0, "tracking-id": 1}
        at = [{"type": "mtt", "data": {"type": "data", **finger, "axis": a, "value": n * 32767 // most}} for a, n, most in (("x", x, 1919), ("y", y, 1079))]
        v.qmp("input-send-event", events=[{"type": "mtt", "data": {"type": "begin", **finger, "axis": "x", "value": 0}}, {"type": "btn", "data": {"down": True, "button": "touch"}}, *at])
        time.sleep(0.1)
        v.qmp("input-send-event", events=[{"type": "mtt", "data": {"type": "end", **finger | {"tracking-id": -1}, "axis": "x", "value": 0}}, {"type": "btn", "data": {"down": False, "button": "touch"}}])
        time.sleep(0.5)

    shown = "qdbus-qt6 org.kde.KWin /VirtualKeyboard org.kde.kwin.VirtualKeyboard.visible"
    typed = "journalctl --user -b --no-pager -o cat -u lab-form | grep ^typed | tail -1"

    def field(which: int) -> tuple[int, int]:
        x, y, w, h = windows_of(v)["Lab form"]["frame"]
        return x + w // 2, y + 40 + (h - 40) // 2 + (-42, 42)[which]

    in_the_desktop(v, "lab-form", "python3", "-W", "ignore", v.answer("echo $HOME") + "/lab-form.py")
    wait(6)
    place(v, "Lab form", 0, False, True)
    v.click(*field(0))
    wait(4)
    v.r.check(v.answer(shown) == "false", "a click with the mouse brings no keys on the screen")
    for color, which, word in ("dark", 0, "tgos"), ("light", 1, "sea"):
        touch(*field(which))
        wait(4)
        v.picture(f"finger-01-keys-{color}")
        v.r.check(v.answer(shown) == "true", f"a finger on a field does ({color})")
        top = min(windows_of(v)["Lab form"]["frame"][1] + 640, 1080)
        v.r.check(top <= 720, f"and the window goes out of their way: its lower edge is at {top}")
        for letter in word:                                                # where the letters are on a screen of 1920 by 1080
            row, at = next((n, r.index(letter)) for n, r in enumerate(("qwertyuiop", "asdfghjkl", "zxcvbnm")) if letter in r)
            touch(round((377, 442, 571)[row] + at * 129.6), 748 + 79 * row)
        wait(2)
        said = v.answer(typed)
        v.picture(f"finger-02-typed-{color}")
        v.r.check(said.lower() == f"typed: {('name', 'note')[which]} {word}", f"what the keys write is in the field: {said or 'nothing'}")
        touch(1349, 984)
        wait(2)
        v.r.check(v.answer(shown) == "false", "the key at the end takes them away")
        if color == "dark":
            v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {LOOKS[1]}")
            wait(4)
    the_desktop_is_well(v, "tgos|plasma-keyboard|virtualkeyboard|input ?method")


@case("D-516", 15)
def one_picture_or_two(v: Edge):
    """Two monitors, and the choice after Meta+P: the same on both, one of them alone, and beside each other again. Escape and a key too many change nothing. In dark and in light."""
    a_desktop_to_look_at(v, screens=2)
    programs(v, app_reader=APP_READER)
    program = "[k]screen_osd_service"

    def screens() -> list[str]:
        """What is on, and where."""
        said = v.answer("systemd-run --user -q --wait --collect --pipe kscreen-doctor -j")
        return sorted(f"{x['pos']['x']},{x['pos']['y']}" for x in json.loads(said[said.index("{"):])["outputs"] if x["enabled"] and x["connected"])

    def choice(color: str) -> dict:
        keys(v, 0.1, "meta_l", "p")
        wait(4)
        v.picture(f"screens-01-choice-{color}")
        return in_app(v, program)

    beside = screens()
    v.r.check(len(beside) == 2 and len(set(beside)) == 2, f"the two screens are beside each other: {beside}")
    now = choice("dark")
    v.r.check("Screen Layout" in now and len([x for x in now.values() if x[0] in ("button", "push button")]) >= 5, "Meta+P asks: " + names(now, "button", "push button"))
    keys(v, 0.1, "ret")
    keys(v, 0.1, "esc")
    wait(2)
    v.r.check(screens() == beside and not in_app(v, program), f"Enter without a line that was chosen, and Escape: nothing has changed: {screens()}")
    ways = [k for k, x in now.items() if x[0] in ("button", "push button") and re.search(r"(?i)same|unify|mirror|only|switch|extend|beside|left|right", k)]
    v.r.say(f"the ways: {ways}")
    for way in ways:
        choice("dark")
        in_app(v, program, way)
        wait(8)
        said = screens()
        v.r.say(f"{way}: {said}")
        v.picture(f"screens-02-{ways.index(way)}")
        v.r.check(bool(said) and len(desktops_of(v, "tgos")) == 1, f"{way}: at least one screen shows something: {said}")
    both = next((x for x in ways if re.search(r"(?i)extend.*right|right", x)), "")
    choice("dark")
    in_app(v, program, both)
    wait(6)
    v.r.check(len(set(screens())) == 2, f"beside each other again: {screens()}")
    v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {LOOKS[1]}")
    wait(4)
    choice("light")
    keys(v, 0.1, "esc")
    the_desktop_is_well(v, "tgos|kscreen")


def in_the_window(v: Edge, title: str, name: str) -> None:
    """A click on what is called NAME in a window that has this title: a line of a list, which a screen reader can't press."""
    at, frame = v.answer(f"python3 -W ignore ~/lab-where.py {shlex.quote(name)}", 60).split(), windows_of(v).get(title, {}).get("frame")
    if len(at) != 4 or not frame:
        raise Failed(f"nothing in the window {title} is called {name}: {list(windows_of(v))}")
    v.click(frame[0] + int(at[0]) + int(at[2]) // 2, frame[1] + int(at[1]) + int(at[3]) // 2)


ADDING = "Add Bluetooth Device"


@case("D-560", 20)
def a_bluetooth_device_is_added(v: Edge):
    """"Pair Device…" in the status panel, on a PC whose BlueZ is a stand-in (lab/bluetooth-stand-in.py): a VM has no Bluetooth. Headphones, a keyboard that wants a code typed, a phone whose code is compared, an old device that wants a
    PIN, a controller that doesn't answer, the window closed in the middle of it, Bluetooth that is off, and none at all. The way from Settings, too. In dark and in light. Then a PC with two adapters, with
    a controller that was paired with another PC since and headphones that are busy (E-1104)."""
    a_desktop_to_look_at(v)
    programs(v, where=WHERE, app_reader=APP_READER)
    stand_in = base64.b64encode((REPO / "lab/bluetooth-stand-in.py").read_bytes()).decode()
    v.out(f"sudo systemctl mask --now bluetooth.service 2>/dev/null; echo {stand_in} | base64 -d | sudo tee /var/tmp/lab-bluez.py >/dev/null; sudo systemd-run -q --collect -u lab-bluez python3 -I /var/tmp/lab-bluez.py")
    wait(5)
    window = "[a]dd-bluetooth-device|[b]luedevil-wizard"

    def says(*what: str) -> bool:
        now = in_app(v, window)
        return all(any(x in k for k in now) for x in what)

    def seen(what: str, picture: str, *words: str) -> None:
        v.picture(f"bluetooth-{picture}")
        now = in_app(v, window)
        digits = "".join(k for k in now if re.fullmatch(r"\d", k))            # a code is six words of one digit each
        v.r.check(all(any(x in k for k in (*now, digits)) for x in words), f"{what}: " + names(now, "label", "button", "push button")[:400])

    def bluez(what: str) -> int:
        """How often BlueZ was asked for this."""
        return int(v.answer(f"sudo journalctl -b --no-pager -o cat -u lab-bluez | grep -c -- {shlex.quote(what)}") or 0)

    v.click(1700, 1046)
    wait(2)
    v.r.check(press(v, "Bluetooth"), "the status panel has a line for Bluetooth: " + names(heard(v), "button", "push button"))
    v.picture("bluetooth-01-panel-dark")
    press(v, "Pair Device…")
    wait(8)
    seen("“Pair Device…” opens our window, which shows what is near", "02-near-dark", "Harbor Headphones", "Lab Keyboard", "Mara's Phone", "Old GPS")
    v.r.check(list(windows_of(v)) == [ADDING], f"and nothing else: {list(windows_of(v))}")

    in_the_window(v, ADDING, "Harbor Headphones")
    wait(1)
    seen("headphones", "03-pairing-dark", "Harbor Headphones")
    wait(5)
    seen("headphones are connected without a question", "04-connected-dark", "Harbor Headphones", "Add Another")
    paired = "busctl get-property org.bluez /org/bluez/hci0/dev_02_00_00_00_00_{} org.bluez.Device1 Paired Connected Trusted 2>&1 | xargs"
    v.r.check((said := v.answer(paired.format("00"))) == "b true b true b true", f"BlueZ keeps them: {said}")
    in_app(v, window, "Add Another")
    in_the_window(v, ADDING, "Lab Keyboard")
    wait(3)
    seen("a keyboard: the code to type on it is there", "05-code-to-type-dark", "Lab Keyboard", "482913")
    wait(8)
    v.r.check(says("Lab Keyboard", "Add Another"), "and once it was typed there, the keyboard is connected")
    in_app(v, window, "Add Another")
    in_the_window(v, ADDING, "Mara's Phone")
    wait(2)
    seen("a phone: the code to compare is there", "06-code-to-compare-dark", "731604", "Pair")
    in_app(v, window, "Cancel")
    wait(2)
    v.r.check((said := v.answer(paired.format("02"))) == "b false b false b false" or "Unknown" in said, f"“Cancel” leaves nothing half done: {said}")
    v.r.check(says("Old GPS", "pairing mode"), "and the list is there again")
    v.out("pkill -f 'add-bluetooth-[d]evice|bluedevil-[w]izard'")
    wait(2)
    v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {LOOKS[1]}")
    wait(4)

    in_the_desktop(v, "lab-add", "bluedevil-wizard")                # the command of Settings
    wait(8)
    seen("the command that Settings uses opens the same window", "02-near-light", "Harbor Pad", "Old GPS")
    in_the_window(v, ADDING, "Old GPS")
    wait(2)
    seen("an old device asks for its PIN", "07-pin-light", "Enter the PIN")
    for key in ("2", "3", "4", "5"):
        keys(v, 0.05, key)
    keys(v, 0.1, "ret")
    wait(4)
    v.r.check(says("Old GPS", "Add Another"), "and takes it from the keyboard")
    in_app(v, window, "Add Another")
    in_the_window(v, ADDING, "Harbor Pad")
    wait(5)
    seen("a controller that doesn't answer: what to do is said, and it can be tried again", "08-no-answer-light", "pairing mode", "Try Again")
    in_app(v, window, "Try Again")
    keys(v, 0.1, "alt", "f4")
    wait(3)
    v.r.check(ADDING not in windows_of(v) and not v.answer("pgrep -u tgos -f 'add-bluetooth-[d]evice|bluedevil-[w]izard'"), "the window closes in the middle of it, and its program ends")
    v.r.check(bluez("StartDiscovery") == bluez("StopDiscovery") and bluez("RegisterAgent ") >= 2, f"no search goes on without it: {bluez('StartDiscovery')} begun, {bluez('StopDiscovery')} ended")

    v.out("busctl set-property org.bluez /org/bluez/hci0 org.bluez.Adapter1 Powered b false")
    wait(1)
    in_the_desktop(v, "lab-add", "kioclient", "exec", "/usr/share/applications/org.kde.bluedevilwizard.desktop")          # as KDE opens an entry; what gtk-launch starts ends with its unit
    wait(10)
    v.r.say(v.answer("journalctl --user -b --no-pager -o cat -u lab-add | tail -n 4; ls -l /usr/share/applications/org.kde.bluedevilwizard.desktop"))
    seen("Bluetooth is off: one button turns it on", "09-off-light", "Bluetooth is off", "Turn On")
    in_app(v, window, "Turn On")
    wait(6)
    v.r.check(says("Harbor Pad"), "and the list is there")

    v.out("pkill -f 'add-bluetooth-[d]evice|bluedevil-[w]izard'; sudo systemctl stop lab-bluez; sleep 1; sudo systemd-run -q --collect -u lab-bluez python3 -I /var/tmp/lab-bluez.py more")
    wait(3)
    in_the_desktop(v, "lab-add", "bluedevil-wizard")
    wait(7)
    seen("two adapters: a controller that only the second one hears is in the list", "10-two-adapters-light", "Far Pad", "Pad from before", "Busy Headphones")
    in_the_window(v, ADDING, "Pad from before")
    wait(3)
    seen("a controller that was paired with another PC since: nothing is forgotten without a question", "11-paired-elsewhere-light", "didn't connect", "Pair Again", "Try Again")
    in_app(v, window, "Pair Again")
    wait(8)
    seen("and it can be paired anew here", "12-paired-again-light", "Pad from before is connected")
    in_app(v, window, "Add Another")
    wait(2)
    seen("a connected one keeps its line", "13-connected-line-light", "Pad from before", "Connected")
    in_the_window(v, ADDING, "Busy Headphones")
    wait(5)
    seen("headphones that are paired and busy with a phone", "14-not-connected-light", "is paired, but not connected", "Connect")
    in_app(v, window, "Connect")
    wait(4)
    v.r.check(says("Busy Headphones is connected"), "Connect connects them")
    in_app(v, window, "Add Another")
    wait(1)
    before = bluez("CancelPairing")
    in_the_window(v, ADDING, "Far Pad")
    wait(1)
    in_app(v, window, "Cancel")
    wait(2)
    v.r.check(says("Looking for devices") and bluez("CancelPairing") == before + 1, "and a pairing that takes too long can be canceled in the list")

    v.out("sudo systemctl stop lab-bluez")
    wait(3)
    seen("a PC without Bluetooth says so", "15-none-light", "No Bluetooth on this PC", "Close")
    in_app(v, window, "Close")
    wait(1)
    v.r.check(ADDING not in windows_of(v), "Close closes it")
    said = v.answer("journalctl --user -b --no-pager -o cat | grep -vE 'add-bluetooth-device: (Pair|Connect): GDBus.Error:org.bluez.Error' | grep -A12 -E '^Traceback|add-bluetooth-device: .*Error' | head -30")   # it writes down each time that BlueZ refused
    v.r.check(not said, "the window has nothing to complain about" + (f": {said}" if said else ""))
    the_desktop_is_well(v, "tgos|bluetooth|bluedevil")


@case("D-561", 20)
def the_password_of_a_network(v: Edge):
    """A Wi-Fi is joined from the status panel, with a wrong password first: the panel asks, then KDE's window in our words, and with the right one the PC is connected. A VPN asks in a window too, and "Cancel" is the end of it. The radios
    are the kernel's simulated ones; the other computer is an access point with addresses to give. In dark and in light."""
    a_desktop_to_look_at(v)
    programs(v, app_reader=APP_READER)
    encoded = lambda text: f"echo {base64.b64encode(text.encode()).decode()} | base64 -d"
    code, said = v.ssh(f"{encoded(RADIOS)} | sudo bash 2>&1")
    if not v.r.check(code == 0 and "radios: " in said, f"two simulated radios: {said[-600:]}"):
        return
    name, word, there = "Harbor Cafe", "oatmilkbread", "sudo ip netns exec lab"
    other = said.split("radios: ")[1].split()[1]
    about = ["network={", f'ssid="{name}"', "mode=2", "frequency=2412", f'key_mgmt=WPA-PSK proto=RSN pairwise=CCMP psk="{word}"'.replace(" ", "\n"), "}", ""]
    v.r.say(v.out(f"{encoded(chr(10).join(about))} >/tmp/lab-ap.conf; {there} wpa_supplicant -B -D nl80211 -i {other} -c /tmp/lab-ap.conf -P /run/lab-ap.pid -f /run/lab-ap.log; sleep 3; "
                  f"{there} dnsmasq --conf-file=/dev/null --port=0 --interface={other} --bind-interfaces --dhcp-range=10.88.0.50,10.88.0.90,1h --pid-file=/run/lab-dhcp.pid; {there} ip -br addr"))
    v.out("sudo nmcli con add type vpn vpn-type openvpn con-name Work ifname '*' autoconnect no vpn.data 'connection-type=password, remote=10.88.0.2, username=mara, password-flags=2, ca=/etc/pki/tls/certs/ca-bundle.crt'")
    asks = "[k]ded6"

    def asked(what: str, picture: str, *words: str) -> dict:
        for _ in range(20):                                          # the PC tries for a while before it says that a password was wrong
            now = in_app(v, asks)
            if any(words[0] in k for k in now):
                break
            wait(4)
        wait(1)
        v.picture(f"password-{picture}")
        old = [k for k in now if re.search(r"(?i)secret|KDED|Authenticate|Incorrect", k)]
        v.r.check(all(x in now for x in words) and not old, f"{what}: " + names(now, "frame", "dialog", "label", "password text", "button", "push button")[:400] + (f"; KDE's words: {old}" if old else ""))
        return now

    def joined() -> str:
        return v.answer("nmcli -t -f NAME,TYPE,STATE con show --active | grep -E 'wireless|vpn'")

    v.click(1700, 1046)
    wait(2)
    press(v, "Network")                                              # the line has the name "Wi-Fi" on a PC without a cable
    wait(6)
    v.picture("password-01-list-dark")
    v.r.check(name in heard(v), "the status panel lists the network: " + names(heard(v), "button", "push button"))
    press(v, name)
    v.picture("password-02-panel-dark")
    v.r.check("Password" in heard(v), "a press on it asks for its password there")
    for letter in "wrongpassword":
        keys(v, 0.05, letter)
    keys(v, 0.1, "ret")
    asked("a wrong password brings a window that says so", "03-wrong-dark", "Wi-Fi Password", name, "That password didn't work. Try again.", "Cancel", "OK")
    for letter in word:
        keys(v, 0.05, letter)
    keys(v, 0.1, "ret")
    wait(12)
    v.r.check(joined() == f"{name}:802-11-wireless:activated", f"with the right one the PC is connected: {joined() or 'to nothing'}")
    v.r.check("Wi-Fi Password" not in windows_of(v), "and the window is gone")
    v.picture("password-04-connected-dark")
    keys(v, 0.1, "esc")

    for color in ("dark", "light"):
        v.click(1700, 1046)
        wait(2)
        press(v, "Network")
        wait(2)
        press(v, "Work")
        asked(f"a VPN asks in plain words ({color})", f"05-vpn-{color}", "VPN Sign-In", "Work", "Sign in to use this VPN.", "Cancel", "OK")
        in_app(v, asks, "Cancel")
        wait(4)
        v.r.check("Work" not in joined() and "VPN Sign-In" not in windows_of(v), f"“Cancel” is the end of it: {joined()}")
        keys(v, 0.1, "esc")
        if color == "dark":
            v.out(f"systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a {LOOKS[1]}")
            wait(4)
    v.out("sudo nmcli con delete Work; sudo kill $(cat /run/lab-ap.pid /run/lab-dhcp.pid); sudo ip netns del lab")
    the_desktop_is_well(v, "tgos|networkmanagement")


THE_NAME = """. /usr/lib/os-release; case "$PRETTY_NAME" in *" pre-release "*) echo "TGOS $TGOS_VERSION pre-release";; *) echo "TGOS $TGOS_VERSION";; esac"""
THE_GREETING = r"/usr/libexec/ublue-motd 2>/dev/null | sed 's/\x1b\[[0-9;]*m//g' | tr -s ' \n' ' '"
THE_ABOUT_PAGE = "grep -hE '^(Name|Version|Variant)=' /etc/xdg/kcm-about-distrorc | paste -sd '|'"
THE_NEWS = """curl -sfL -m 60 "$(sed -n 's/^rssFeed=//p' /usr/share/bazzite-updater/config.ini)" | grep -o '<title>TGOS [0-9.]*</title>' | head -3 | paste -sd ' '"""
ANNOUNCEMENTS_IN_THE_UPDATER = (90, 170)                                                        # in its list at the left, with the window over the whole screen


@case("KI-16 D-420", 15)
def the_system_says_its_own_name(v: Edge):
    """A person logs in for the first time. The window for the first steps, the greeting in a terminal, the page About this System and System Updater say TGOS, and that it is built on Bazzite; the updater's news
    are TGOS's, from GitHub (D-420). The pictures are for a person to look at."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; "
          "mkdir -p ~/.config/autostart; rm -f ~/.local/state/tgos/welcome; cp /etc/skel/.config/autostart/bazzite-portal.desktop ~/.config/autostart/; true")
    # what a new account has; the lab's own is made without /etc/skel. With the look it is the welcome, without it Setup Portal
    v.off()
    v.start(MOUSE)
    type_the_password(v)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(60)
    v.r.say(v.image())
    name = v.answer(THE_NAME)
    v.r.check(v.yes("pgrep -u tgos -f '[y]afti_gtk.py|[t]gos/welcome$' >/dev/null"), "the window for the first steps has opened by itself")
    v.picture("own-name-first-login")
    v.out("pkill -u tgos -f '[y]afti_gtk.py|[t]gos/welcome$'")
    greeting = v.answer(THE_GREETING)
    v.r.check("Welcome to TGOS" in greeting and "Handbook of Bazzite, which TGOS is built on" in greeting and "Welcome to Bazzite" not in greeting, f"the greeting in a terminal: {greeting}")
    shown = v.answer("/usr/libexec/bazzite-fetch-image")
    v.r.check(shown.startswith(f"{name} ") or shown == name, f"`fastfetch` calls the image {shown!r}, and it is {name}")
    about = v.answer(THE_ABOUT_PAGE)
    v.r.check(sorted(about.split("|"))[0] == "Name=TGOS" and f"Version={name.removeprefix('TGOS ')}" in about.split("|") and "|Variant=Built on Bazzite " in about, f"the page About this System: {about}")
    news = v.answer(THE_NEWS)
    v.r.check(re.fullmatch(r"(<title>TGOS \d+\.\d+\.\d+</title> ?)+", news) is not None, f"GitHub answers with the versions of TGOS at the address of the updater's news: {news or 'nothing'}")
    v.out("systemd-run --user --quiet --collect --unit=lab-about kcmshell6 kcm_about-distro")
    wait(25)
    v.picture("own-name-about-this-system")
    v.out("systemctl --user stop lab-about; systemd-run --user --quiet --collect --unit=lab-updater bazzite-updater")
    wait(25)
    v.qmp("send-key", keys=[{"type": "qcode", "data": key} for key in ("meta_l", "pgup")])      # over the whole screen
    wait(5)
    v.click(*ANNOUNCEMENTS_IN_THE_UPDATER)
    wait(15)
    v.picture("own-name-the-updaters-news")
    v.r.check(v.yes("systemctl --user is-active --quiet lab-updater"), "System Updater is open")
    v.verdict()


@case("1.9", 20)
def a_start_without_a_monitor(v: Edge):
    """The PC is switched on without a monitor. Five minutes later one is connected: the login screen is on it, and the desktop opens. Then its cable is pulled for a minute."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service")
    v.off()
    v.start(f"-vnc unix:{v.dir}/run/vnc.sock", wait=False)
    monitor, there = Monitor(v.dir / "run/vnc.sock"), "cat /sys/class/drm/card*-*/status | xargs"
    monitor.pull()
    v.up()
    v.r.check((now := v.out(there)) == "disconnected", f"the PC has started without a monitor: {now}")
    v.runs("older", "without a monitor")
    v.verdict()
    time.sleep(300)
    v.r.check((now := v.out(there)) == "disconnected", f"five minutes later there is still none: {now}")
    v.r.say(v.out("ps -o pid,etimes,args -u plasmalogin | cut -c1-150"))
    again, crashed = v.out("systemctl show -P NRestarts plasmalogin.service"), v.out("sudo coredumpctl -q --no-pager --no-legend list | grep -E 'kwin|plasma' | tail -5")
    v.r.check(again == "0" and not crashed, "the login screen's programs waited quietly" + (f" (started again {again} times; crashed: {crashed})" if again != "0" or crashed else ""))
    monitor.size(1920, 1080)
    modes = "cat /sys/class/drm/card*-*/modes | head -1"   # empty until a program has asked for them
    came = v.out(f"for i in $(seq 30); do [ \"$({modes})\" = 1920x1080 ] && break; sleep 1; done; {there}; {modes}").split()
    v.r.check(came == ["connected", "1920x1080"], f"the monitor is connected: {' '.join(came)}")
    v.r.check(v.ssh(OPENS.format("plasmalogin", "plasma-login-greeter"))[0] == 0, "the login screen is there")
    v.picture("monitor-1-the-login-screen-after-five-minutes")
    type_the_password(v)
    desktop = desktops_of(v, "tgos")
    v.r.check(len(desktop) == 1, "the password is typed, and the desktop opens")
    v.picture("monitor-2-the-desktop")
    monitor.size(0, 0)
    wait(60)
    v.r.check((now := v.out(there)) == "disconnected", f"the cable is pulled while the desktop is open: {now}")
    monitor.size(1920, 1080)
    wait(20)
    v.r.check((now := v.out(there)) == "connected" and desktops_of(v, "tgos") == desktop, f"a minute later it is back ({now}), and the desktop is the same one")
    v.picture("monitor-3-the-desktop-after-the-cable-was-pulled")
    v.runs("older", "after all of it")


@case("4.10", 40)
def two_protons_at_once(v: Edge):
    """Two Windows programs at the same time, each with a Windows folder of its own and another Proton: the newest of UMU and the newest of GE, which umu-run fetches. They draw nothing. Needs the internet."""
    v.out("sudo loginctl enable-linger $USER")
    here, turns = {"one": "UMU-Proton", "two": "GE-Proton"}, 120
    umu = "env WINEPREFIX=$HOME/lab-{0} PROTONPATH={1} GAMEID=umu-default " + SCREEN + " cage -- umu-run"
    batch = (f"for /L %%i in (1,1,{turns}) do (\r\ncopy /b /y C:\\in.bin C:\\out.bin > nul\r\nping -n 2 127.0.0.1 > nul\r\necho %%i >> C:\\said.txt\r\n)\r\n")
    for name, proton in here.items():
        said = v.out(f"cd ~ && timeout 1500 {umu.format(name, proton)} cmd.exe /c ver 2>&1 | tail -20", 1700)
        if not v.r.check(v.ssh(f"test -f ~/lab-{name}/drive_c/windows/system32/ntdll.dll")[0] == 0, f"umu-run fetched {proton} and made a Windows folder"):
            v.r.say(said)
        v.out(f"cd ~/lab-{name}/drive_c && head -c 50000000 /dev/urandom >in.bin; echo {base64.b64encode(batch.encode()).decode()} | base64 -d >lab.bat")
    for name, proton in here.items():
        v.out(f"systemd-run --user --unit=lab-{name} --working-directory=$HOME {umu.format(name, proton)} cmd.exe /c 'C:\\lab.bat'")
    seen = "ls -l /proc/[0-9]*/exe 2>/dev/null | grep -oE '/[^ ]*wineserver[^ ]*' | sort -u"
    servers = v.out(f"for i in $(seq 90); do [ $({seen} | wc -l) = 2 ] && break; sleep 1; done; sleep 5; {seen}").splitlines()
    v.r.check(len(servers) == 2 and v.ssh("systemctl --user is-active -q lab-one && systemctl --user is-active -q lab-two")[0] == 0,
              "both run at the same moment, each with a Wine of its own: " + ", ".join(servers))
    v.out("for i in $(seq 600); do [ \"$(systemctl --user is-active lab-one lab-two | sort -u)\" = inactive ] && break; sleep 1; done", 1000)
    for name, proton in here.items():
        lines, same = v.out(f"grep -c . ~/lab-{name}/drive_c/said.txt"), v.ssh(f"cmp ~/lab-{name}/drive_c/in.bin ~/lab-{name}/drive_c/out.bin")[0] == 0
        if not v.r.check(lines == str(turns) and same, f"the program with {proton} did all its {turns} turns ({lines}), and its last copy is right"):
            v.r.say(v.out(f"journalctl --user -b -o cat --no-pager -u lab-{name} | tail -40"))
    v.verdict()


@case("5.6", 25)
def another_person_at_the_screen(v: Edge):
    """A program in full screen runs in the desktop of the first person. "Switch user", which locks that desktop and opens the login screen: a second one logs in there and out again, and
    the first one's password brings them back to where they were."""
    def preselect(who: str) -> None:
        v.out(f"printf '[Greeter]\nPreselectedUser={who}\n' | sudo tee /etc/plasmalogin.conf.d/91-lab-who.conf")

    login = OPENS.format("plasmalogin", "plasma-login-greeter")
    v.out(f"sudo systemctl unmask plasmalogin.service; sudo useradd -m lab-second; printf '%s:{PASSWORD}\n' $USER lab-second | sudo chpasswd")
    preselect("tgos")
    v.restart()
    v.r.check(v.ssh(login)[0] == 0, "the login screen is there")
    type_the_password(v)
    desktop = desktops_of(v, "tgos")
    v.r.check(len(desktop) == 1, "the first person's desktop is open")
    v.out("systemd-run --user --unit=lab-game glxgears -fullscreen")
    wait(20)
    frames = "journalctl --user -b -o cat --no-pager -u lab-game | grep -c 'frames in'"
    v.r.check((before := int(v.out(frames) or 0)) > 0, f"the program draws ({before} reports)")
    v.picture("switch-1-the-program")
    preselect("lab-second")
    seat = "sudo busctl call org.freedesktop.DisplayManager /org/freedesktop/DisplayManager/Seat0 org.freedesktop.DisplayManager.Seat SwitchToGreeter"
    v.out("loginctl lock-session $(loginctl show-seat seat0 -P ActiveSession); sleep 5")
    v.r.check(shown(v) == "Class=user LockedHint=yes", f"the first person's desktop is locked: {shown(v)}")
    v.r.check(v.ssh(seat)[0] == 0 and v.ssh(login)[0] == 0, "the login screen is there for the second person")
    v.picture("switch-2-the-login-screen")
    type_the_password(v)
    second = desktops_of(v, "lab-second")
    v.r.check(len(second) == 1, "the second person's desktop is open")
    v.picture("switch-3-the-second-desktop")
    front = "loginctl show-session $(loginctl show-seat seat0 -P ActiveSession) -P Name"
    v.r.check(v.out(front) == "lab-second" and v.ssh("systemctl --user is-active -q lab-game")[0] == 0 and desktops_of(v, "tgos") == desktop,
              "the second one is at the screen, and the first one's program and desktop still run")
    v.verdict()
    preselect("tgos")
    v.out("sudo -u lab-second env XDG_RUNTIME_DIR=/run/user/$(id -u lab-second) DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u lab-second)/bus "
          "qdbus-qt6 org.kde.Shutdown /Shutdown org.kde.Shutdown.logout; for i in $(seq 90); do pgrep -u lab-second -x plasmashell >/dev/null || break; sleep 1; done; sleep 10")
    v.r.check(v.ssh("pgrep -u lab-second -x plasmashell")[0] == 1, "the second person has logged out")
    v.picture("switch-4-after-the-second-one-has-logged-out")
    if v.out(front) != "tgos":                             # the login screen, and not the first one's locked desktop
        v.ssh(login)
    type_the_password(v)
    wait(20)
    v.picture("switch-5-the-first-one-is-back")
    v.r.check(v.out(front) == "tgos" and shown(v) == "Class=user LockedHint=no" and desktops_of(v, "tgos") == desktop, f"the first person is at the screen again, in the same desktop: {shown(v)}")
    then = int(v.answer(frames) or 0)
    wait(20)
    v.r.check(v.ssh("systemctl --user is-active -q lab-game")[0] == 0 and int(v.out(frames) or 0) > then, "and the program goes on drawing")
    v.r.check(not (failed := v.answer("systemctl --user --failed --plain --no-legend | cut -d' ' -f1 | xargs")), f"nothing of the first person's has failed{': ' + failed if failed else ''}")
    v.runs("older", "after it")


# A game's stand-in, with the lines that Steam writes about a game. It works for more than a second, as a game does: of a unit that did less than one, systemd writes no end into its log. Arguments: its number, how many seconds it runs, whether it crashes then (it reads the memory at 0, as a game with a mistake does), and Steam's number, 480 if none is given.
PLAYS = r"""log=~/.local/share/Steam/logs/gameprocess_log.txt; app=${4:-480}; mkdir -p ${log%/*} ~/.local/share/Steam/steamapps
says() { echo "[$(date '+%F %T')] $*" >>$log; }
systemd-run --user --quiet --scope --unit=app-steam-app$app-$1 python3 -c "import ctypes, time; any(time.process_time() > 1.5 for _ in iter(int, 1)); time.sleep($2); $3 and ctypes.string_at(0)" & game=$!
says "AppID $app adding PID $game as a tracked process \"/lab/game.exe\""
wait $game; says "AppID $app no longer tracking PID $game, exit code $?"; says "Remove $app from running list"
"""


@case("13.9 KI-419 D-378", 10)
def a_game_of_another_account(v: Edge):
    """Two people of one PC play the same game at the same time, and one of the two games crashes. `tgos why` explains the crash to the person whose game it was, and says nothing of it to the other one.
    First it is the game of an ordinary account, whose crash the administrator could read in the journal, then the administrator's own. The records are those of the real systemd-coredump."""
    people = {"tgos": v.answer("id -u tgos"), "lab-second": v.answer("sudo useradd -m lab-second >/dev/null 2>&1; id -u lab-second")}
    if not all(number.isdigit() for number in people.values()):
        raise Failed(f"there are no two accounts: {people}")
    v.out("for who in tgos lab-second; do sudo loginctl enable-linger $who; sudo systemctl start user@$(id -u $who).service; done")   # it waits until their systemd is there
    records = "sudo journalctl -b -o json --no-pager --output-fields=COREDUMP_UID,COREDUMP_USER_UNIT,COREDUMP_SIGNAL MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1 | jq -r '\"\\(.COREDUMP_UID) \\(.COREDUMP_USER_UNIT) \\(.COREDUMP_SIGNAL)\"' | grep app-steam-app480"
    for n, (one, other) in enumerate((("lab-second", "tgos"), ("tgos", "lab-second")), 1):
        for who, seconds, crashes in ((one, 40, 1), (other, 50, 0)):
            v.out(program_of(who, f"set -- {n} {seconds} {crashes}\n{PLAYS}", f"--unit=lab-plays-{n}"))
        wait(75)
        said = v.answer(f"for i in $(seq 30); do {records}-{n} | grep -q '^{people[one]} ' && break; sleep 2; done; {records}").splitlines()
        v.r.check(len(said) == n and said[-1] == f"{people[one]} app-steam-app480-{n}.scope 11", f"round {n}: the system has a record of the crash of {one}'s game, and none of {other}'s: {said}")
        why = {who: v.answer(f"sudo -u {who} -H tgos why") for who in people}
        v.r.check("The system recorded the crash" in why[one], f"`tgos why` tells {one}:\n{why[one]}")
        v.r.check("It left no error and no crash report" in why[other] and "recorded the crash" not in why[other], f"and tells {other} of no crash:\n{why[other]}")
    v.verdict()


# --- any program that crashes, and a launcher that writes its log in another way (D-405, D-406) ---------------------------------------------------

# A program of the player's own, with an entry in the app menu. Its word says how it ends. A crash is a real one: the program writes to the memory at 0.
LAB_TOOL = r"""
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
int main(int n, char **word) {
    if (n < 2) return 2;
    if (!strcmp(word[1], "screen")) {                                  /* it aborts when the desktop closes its connection */
        struct sockaddr_un to = {AF_UNIX};
        int s = socket(AF_UNIX, SOCK_STREAM, 0);
        snprintf(to.sun_path, sizeof to.sun_path, "%s/%s", getenv("XDG_RUNTIME_DIR"), getenv("WAYLAND_DISPLAY"));
        if (connect(s, (struct sockaddr *)&to, sizeof to)) return 3;
        read(s, &to, 1);
        abort();
    }
    if (!strcmp(word[1], "slow")) signal(SIGTERM, SIG_IGN);            /* it does not close when it is asked to */
    if (!strcmp(word[1], "leaves")) atexit(abort);                     /* it has finished, and crashes while it cleans up */
    signal(SIGCHLD, SIG_IGN);                                          /* nothing stays of a process of it that is gone */
    int part = !strcmp(word[1], "part") && fork();                     /* another process of it crashes, and this one goes on */
    sleep(!strcmp(word[1], "crashes") || !strcmp(word[1], "part") && !part || !strcmp(word[1], "leaves") ? 5 : 900);
    if (!strcmp(word[1], "leaves")) return 0;
    *(volatile int *)0 = 1;
}
"""
LAB_ENTRY = "[Desktop Entry]\nType=Application\nName=Lab Tool %s\nExec=/home/tgos/Games/lab-tool %s\n"
CRASHES_OF = ("sudo journalctl -b -o json --no-pager --output-fields=COREDUMP_COMM,COREDUMP_SIGNAL,COREDUMP_CODE,COREDUMP_USER_UNIT,COREDUMP_UID MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1 "
              "| jq -r '\"\\(.COREDUMP_UID) \\(.COREDUMP_COMM) signal \\(.COREDUMP_SIGNAL) code \\(.COREDUMP_CODE) \\(.COREDUMP_USER_UNIT)\"'")
EVERY_NOTICE = "systemctl --user is-active lab-notices.service; journalctl --user -b -o cat --no-pager -u lab-notices.service | grep -A5 'member=Notify$'"
CHECKED = "journalctl --user -b -o cat --no-pager -u 'tgos-game-check@program-*' | grep -vE '^(Starting|Started|Finished|Stopping|Stopped) ' | cut -c1-300"


def senders_in(said: str) -> list[str]:
    """Who sent each message, and its title: `TGOS: ...`."""
    return [f"{who}: {title}" for who, title in re.findall(r'^ *string "(.*)"\n *uint32 \d+\n *string ".*"\n *string "(.*)"$', said, re.M)]


def everybody_told(v: Edge) -> list[str]:
    """All messages that the desktop was asked to show in this start, KDE's too."""
    state, _, said = v.answer(EVERY_NOTICE).partition("\n")
    if state != "active":
        raise Failed(f"nobody listens to what the desktop is asked to show: {state}")
    return senders_in(said)


def record_of(v: Edge, name: str, many: int) -> str:
    """The last of MANY crash records of the program NAME, once the system has written it."""
    said = v.answer(f"for i in $(seq 60); do [ $({CRASHES_OF} | grep -c ' {name} ') -ge {many} ] && break; sleep 1; done; {CRASHES_OF} | grep ' {name} '").splitlines()
    v.r.check(len(said) == many, f"the system has {many} record{'s' * (many != 1)} of a crash of {name}: {said}")
    return said[-1] if said else ""


def lab_tool(v: Edge, *words: str) -> None:
    """The program and an entry in the app menu for each of these words."""
    files = {"/home/tgos/Games/lab-tool.c": LAB_TOOL, **{f"/home/tgos/.local/share/applications/lab-tool-{w}.desktop": LAB_ENTRY % (w, w) for w in words}}
    v.out("mkdir -p ~/Games ~/.local/share/applications; " + "; ".join(f"base64 -d <<<{base64.b64encode(text.encode()).decode()} >{path}" for path, text in files.items()))
    code, said = v.ssh("gcc -w -o ~/Games/lab-tool ~/Games/lab-tool.c && ls -l ~/Games/lab-tool")
    if code:
        raise Failed(f"the lab's program cannot be built: {said}")


def from_the_menu(v: Edge, entry: str) -> None:
    """Starts the program of a desktop entry in the way that Plasma's menu does, which gives it a unit of its own."""
    v.out(f"systemd-run --user --quiet --collect kioclient exec {entry}")


def nothing_more(v: Edge, before: list[str], why: str, seconds: int = 45, seen: bool = True) -> None:
    """SEEN: somebody could have read one. The screen locks itself after five minutes without a key, and then a message waits, so its absence would show nothing."""
    if seen:
        keys(v, 0.2, "shift")
    wait(seconds)
    now, screen_ = everybody_told(v), shown(v) if seen else ""
    v.r.check(now == before, f"{why}: no message from anybody{'' if now == before else f', but {now[len(before):]}'}")
    if seen and screen_ != "Class=user LockedHint=no":
        v.r.check(False, f"{why}: the screen was open: {screen_}")


KWRITE = r"TGOS: (?:KWrite|Text Editor(?: \(KWrite\))?) crashed"           # the start menu of TGOS's own look has a plain name for it


@case("D-405", 25)
def a_program_that_crashes(v: Edge):
    """Programs crash that TGOS has never heard of: one of the player's own out of the app menu, and KDE's editor KWrite (Text Editor). Each brings one message with its name, a report on the page Problems, and no second message from KDE.
    So does one with the units of a Flatpak that is started again at once. What only looks like a crash brings none: a second crash within the hour, a part of a program that goes on, a program that was ended from outside, one that the system closes because it does not close by itself,
    one that had finished its work, one without an entry in the menu, and one of another account. After a restart none of it is told again."""
    opens_by_itself(v, "tgos")
    listen(v)
    v.out("sudo useradd -m lab-second; sudo loginctl enable-linger lab-second")
    lab_tool(v, "crashes", "part", "slow", "waits", "leaves")
    v.restart()
    desktop_is_open(v)
    keys(v, 0.2, "shift")
    bare, menu = v.screen(), "~/.local/share/applications/lab-tool-"
    v.r.check(v.answer("systemctl --user is-active tgos-game-watch.service") == "active", "the watcher runs")
    before = everybody_told(v)
    from_the_menu(v, f"{menu}crashes.desktop")
    high = on_the_screen(v, bare)
    wait(3)
    v.picture("a-program-crashed")
    v.r.say(record_of(v, "lab-tool", 1))
    titles = everybody_told(v)
    v.r.check(titles == [*before, 'TGOS: "Lab Tool crashes" crashed'] and high >= MESSAGE, f"one message on the screen tells of it, {high} points high: {titles}")
    from_the_menu(v, f"{menu}crashes.desktop")
    nothing_more(v, titles, "the same program crashes a second time")
    record_of(v, "lab-tool", 2)

    from_the_menu(v, "/usr/share/applications/org.kde.kwrite.desktop")
    v.out("for i in $(seq 60); do pgrep -u tgos -x kwrite >/dev/null && break; sleep 1; done; sleep 15; pkill -SEGV -u tgos -x kwrite")
    wait(40)
    v.r.say(record_of(v, "kwrite", 1))
    now = everybody_told(v)
    editor = next((x[6:] for x in now[len(titles):] if re.fullmatch(KWRITE, x)), "KWrite crashed")
    v.r.check(now == [*titles, f"TGOS: {editor}"], f"KDE's editor crashes, and one message tells of it: {now[len(titles):]}")
    titles = now
    v.out(AGAIN_AT_ONCE)
    wait(45)
    now = everybody_told(v)
    v.r.check(now == [*titles, 'TGOS: "Lab Flatpak" crashed'], f"a program from a Flatpak crashes and is started again at once, and one message tells of it: {now[len(titles):]}")
    v.r.check(v.answer("systemctl --user is-active app-flatpak-org.tgos.Lab-222.scope") == "active", "it runs again")
    v.r.say(record_of(v, "lab-tool", 3))
    v.out("systemctl --user stop app-flatpak-org.tgos.Lab-222.scope")
    titles = now

    from_the_menu(v, f"{menu}part.desktop")
    nothing_more(v, titles, "a part of a program crashes, and the rest goes on", 60)
    v.r.say(record_of(v, "lab-tool", 4))
    v.r.check(v.answer("pgrep -c -u tgos -x lab-tool") == "1", "the rest of it still runs")
    v.out("pkill -u tgos -x lab-tool; true")
    from_the_menu(v, f"{menu}leaves.desktop")
    nothing_more(v, titles, "a program had finished and crashes while it cleans up")
    v.r.say(record_of(v, "lab-tool", 5))
    from_the_menu(v, f"{menu}waits.desktop")
    v.out("sleep 5; pkill -ABRT -u tgos -x lab-tool")
    nothing_more(v, titles, "a program is ended from outside, as KDE does with one that does not respond")
    v.r.check(" signal 6 code 0 " in (said := record_of(v, "lab-tool", 6)), f"the record shows that another program sent the signal: {said}")
    from_the_menu(v, f"{menu}slow.desktop")
    v.out("sleep 5; systemctl --user stop 'app-lab*slow@*.service'")
    nothing_more(v, titles, "the system closes a program that does not close by itself")
    v.r.say(record_of(v, "lab-tool", 7))
    v.out("systemd-run --user --quiet --collect --unit=lab-behind ~/Games/lab-tool crashes")
    nothing_more(v, titles, "a program that runs in the background crashes")
    record_of(v, "lab-tool", 8)
    v.out("sudo install -D -o lab-second -m 0755 ~/Games/lab-tool /home/lab-second/Games/lab-tool")
    v.out(program_of("lab-second", "exec ~/Games/lab-tool crashes", "--unit=app-lab-second"))
    nothing_more(v, titles, "a program of another account crashes")
    record_of(v, "lab-tool", 9)

    v.r.say("==> what the checks wrote <==\n" + v.answer(CHECKED))
    page = [p["title"] for p in page_problems(v, "crashed-programs-on-the-page-problems")]
    v.r.check(page == ['"Lab Tool leaves" crashed while closing', '"Lab Flatpak" crashed', editor, '"Lab Tool crashes" crashed again', '"Lab Tool crashes" crashed'], f"the page Problems has the crashes of this person's programs, the newest first: {page}")
    v.r.say("==> tgos why kwrite <==\n" + v.answer("tgos why kwrite"))
    kept = v.answer("grep -rlE 'COREDUMP|/home/tgos/Games/lab-tool crashes' ~/.local/state/tgos; true")
    v.r.check(not kept, f"no report holds a program's command line: {kept or 'none'}")
    v.restart()
    desktop_is_open(v)
    wait(60)
    v.r.check(not (again := [x for x in everybody_told(v) if "crashed" in x]), f"after a restart nothing of it is told again: {again}")
    v.r.check([p["title"] for p in page_problems(v, "crashed-programs-after-a-restart")] == page, "and the page Problems still has all of it")
    v.verdict()


# A program with the units that Flatpak makes: one for each start. The second start comes right after the crash, before the system has written its record.
AGAIN_AT_ONCE = ("base64 -d <<<" + base64.b64encode(b"[Desktop Entry]\nType=Application\nName=Lab Flatpak\nExec=flatpak run org.tgos.Lab\n").decode() + " >~/.local/share/applications/org.tgos.Lab.desktop; "
                 "systemd-run --user --quiet --collect --unit=lab-starts bash -c 'systemd-run --user --quiet --scope --unit=app-flatpak-org.tgos.Lab-111 ~/Games/lab-tool crashes; "
                 "exec systemd-run --user --quiet --scope --unit=app-flatpak-org.tgos.Lab-222 ~/Games/lab-tool waits'")
OF_KWINS_UNIT = "journalctl --user -b -o short-unix --no-pager MESSAGE_ID=de5b426a63be47a7b6ac3eaac82e2f6f USER_UNIT=plasma-kwin_wayland.service | tail -n 1"


@case("D-405", 20)
def logged_out_and_in_again(v: Edge):
    """At a logout the desktop goes, and a program that loses its screen with it aborts, as many do. The next login comes within seconds. Nothing tells of a crash there, and the page Problems has none. A program
    that crashes in the new session is told."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\nRelogin=true\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    listen(v)
    lab_tool(v, "screen", "crashes")
    v.restart()
    desktop_is_open(v)
    keys(v, 0.2, "shift")
    from_the_menu(v, "~/.local/share/applications/lab-tool-screen.desktop")
    wait(20)
    v.r.check(v.answer("pgrep -c -u tgos -x lab-tool") == "1", "the program runs")
    old, before = v.answer("pgrep -u tgos -x plasmashell | xargs"), everybody_told(v)
    v.out("qdbus-qt6 org.kde.Shutdown /Shutdown org.kde.Shutdown.logout")
    new = v.answer(f"for i in $(seq 120); do p=$(pgrep -u tgos -x plasmashell | xargs); [ -n \"$p\" ] && [ \"$p\" != '{old}' ] && break; sleep 1; done; echo $p")
    v.r.check(new.isdigit() and new != old, f"the person has logged out and in again: the desktop was {old} and is {new}")
    said = record_of(v, "lab-tool", 1)
    v.r.check(" signal 6 code -6 " in said, f"the program aborted when its screen went: {said}")
    v.r.say("==> KWin was asked to stop, the crash, and the start of the new watcher <==\n" + v.answer(f"{OF_KWINS_UNIT}; sudo journalctl -b -o short-unix --no-pager MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1 "
              "| grep -m 1 lab-tool; date -d \"$(systemctl --user show -P ExecMainStartTimestamp tgos-game-watch.service)\" +%s"))
    wait(60)
    v.picture("logged-in-again")
    told_ = [x for x in everybody_told(v)[len(before):] if "crash" in x]
    v.r.check(not told_, f"after the login nothing tells of a crash: {told_}")
    v.r.say("==> what the checks wrote <==\n" + v.answer(CHECKED))
    before = everybody_told(v)
    from_the_menu(v, "~/.local/share/applications/lab-tool-crashes.desktop")
    wait(45)
    now = everybody_told(v)[len(before):]
    v.r.check(now == ['TGOS: "Lab Tool crashes" crashed'], f"a program that crashes in the new session is told: {now}")
    page = [p["title"] for p in page_problems(v, "logged-in-again-on-the-page-problems")]
    v.r.check(page == ['"Lab Tool crashes" crashed'], f"the page Problems has that one alone: {page}")
    v.verdict()


WAITING = "ls ~/.local/state/tgos/waiting 2>/dev/null | wc -l"          # the notices that nobody has seen yet
LATER = r"^(That was yesterday at \d\d:\d\d\. )?It hit an error at \d\d:\d\d "          # the day only if it isn't today


def words_of(v: Edge, title: str) -> list[str]:
    """What stood below this title, each time that TGOS sent it in this start of the PC."""
    return [body for name, body in re.findall(r'^ *string "TGOS"\n *uint32 \d+\n *string ".*"\n *string "(.*)"\n *string "(.*)"$', v.answer(EVERY_NOTICE), re.M) if name == title]


def one_waits(v: Edge, before: list[str], many: int, why: str) -> None:
    """The lab's program has crashed for the MANY-th time, and the notice about it waits: none is sent, and the file about it is there."""
    record_of(v, "lab-tool", many)
    nothing_more(v, before, why, seen=False)
    v.r.check((n := v.answer(WAITING)) == "1", f"its notice is kept: {n}")


@case("D-408", 25)
def a_notice_that_nobody_saw(v: Edge):
    """A program crashes while the screen is locked: nothing is sent, and once the screen is open the notice comes. Another one crashes behind a window that fills the screen, and the person logs out: the next login has the notice, and it says when
    that was. A third one crashes behind such a window, and the PC restarts: the login after it has that one. Each comes once, and nothing is left waiting."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\nRelogin=true\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    listen(v)
    lab_tool(v, "crashes")
    menu = "~/.local/share/applications/lab-tool-"
    v.out("; ".join(f"sed 's/^Name=.*/Name=Lab Tool {w}/' {menu}crashes.desktop >{menu}{w}.desktop" for w in ("second", "third")))
    v.restart()
    desktop_is_open(v)
    keys(v, 0.2, "shift")
    fills = f"systemd-run --user --quiet --collect --unit=lab-game bash -c 'base64 -d <<<{base64.b64encode(FILLS_THE_SCREEN.encode()).decode()} | python3 -I -'"
    filled = f"for i in $(seq 30); do [ \"$({HOLDS_BACK})\" = 'b true' ] && break; sleep 1; done; {HOLDS_BACK}"
    before = everybody_told(v)

    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    from_the_menu(v, f"{menu}crashes.desktop")
    one_waits(v, before, 1, "a program crashes while the screen is locked")
    v.picture("a-program-crashed-while-the-screen-was-locked")
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    keys(v, 0.2, "shift")                                  # a locked screen goes dark
    wait(20)
    v.picture("the-screen-is-open-again")
    now = [x for x in everybody_told(v)[len(before):] if "crash" in x]
    v.r.check(now == ['TGOS: "Lab Tool crashes" crashed'], f"once the screen is open the notice comes: {now}")
    wait(15)
    v.r.check((n := v.answer(WAITING)) == "0", f"it has been on the screen, so nothing waits anymore: {n}")

    v.out(fills)
    v.r.check((held := v.answer(filled)) == "b true", f"a window fills the screen: {held}")
    before = everybody_told(v)
    from_the_menu(v, f"{menu}second.desktop")
    one_waits(v, before, 2, "a second program crashes behind a window that fills the screen")
    old = v.answer("pgrep -u tgos -x plasmashell | xargs")
    v.out("qdbus-qt6 org.kde.Shutdown /Shutdown org.kde.Shutdown.logout")
    new = v.answer(f"for i in $(seq 120); do p=$(pgrep -u tgos -x plasmashell | xargs); [ -n \"$p\" ] && [ \"$p\" != '{old}' ] && break; sleep 1; done; echo $p")
    v.r.check(new.isdigit() and new != old, f"the person has logged out and in again: the desktop was {old} and is {new}")
    title = '"Lab Tool second" crashed'
    said = v.answer(f"for i in $(seq 120); do journalctl --user -b -o cat --no-pager -u lab-notices.service | grep -q 'Lab Tool second' && break; sleep 1; done; {WAITING}")
    v.picture("after-the-login-the-notice-of-the-last-session")
    wait(15)
    now, words = [x for x in everybody_told(v)[len(before):] if "crash" in x], words_of(v, title)
    v.r.check(now == [f"TGOS: {title}"] and len(words) == 1 and bool(re.match(LATER, words[0])), f"the next login has the notice, and it says when that was: {now} {words}")
    v.r.check((n := v.answer(WAITING)) == "0", f"nothing waits anymore ({said} when it came, {n} now)")

    v.out(fills)
    v.r.check((held := v.answer(filled)) == "b true", f"a window fills the screen again: {held}")
    before = everybody_told(v)
    from_the_menu(v, f"{menu}third.desktop")
    one_waits(v, before, 3, "a third program crashes behind it")
    v.restart()
    desktop_is_open(v)
    keys(v, 0.2, "shift")
    title = '"Lab Tool third" crashed'
    v.answer(f"for i in $(seq 120); do journalctl --user -b -o cat --no-pager -u lab-notices.service | grep -q 'Lab Tool third' && break; sleep 1; done; true")
    v.picture("after-the-restart-the-notice-of-the-last-session")
    wait(15)
    crashed, words = [x for x in everybody_told(v) if "crashed" in x], words_of(v, title)
    v.r.check(crashed == [f"TGOS: {title}"] and len(words) == 1 and bool(re.match(LATER, words[0])), f"the login after the restart has the notice: {crashed} {words}")
    v.r.check((n := v.answer(WAITING)) == "0", f"nothing waits anymore: {n}")
    v.r.say("==> what the checks wrote <==\n" + v.answer(CHECKED) + "\n" + v.answer("journalctl --user -b -o cat --no-pager -u 'tgos-game-check@waiting-*' | tail -n 5"))
    page = [p["title"] for p in page_problems(v, "the-kept-notices-on-the-page-problems")]
    v.r.check(page == ['"Lab Tool third" crashed', '"Lab Tool second" crashed', '"Lab Tool crashes" crashed'], f"the page Problems has all three: {page}")
    v.r.say("==> a time in seconds, as the check asks for it <==\n" + (said := v.answer("systemctl --user show --timestamp=unix --property=InactiveExitTimestamp -- tgos-game-watch.service")))
    v.r.check(bool(re.fullmatch(r"InactiveExitTimestamp=@\d{10}", said)), "systemd gives the start of a unit in seconds")
    v.restart()
    desktop_is_open(v)
    wait(60)
    v.r.check(not (again := [x for x in everybody_told(v) if "crashed" in x]), f"after one more restart nothing is told again: {again}")
    v.verdict()


# KWin's settings of its own messages, as KConfig puts them together from the image's and the person's.
OF_KWIN = "kreadconfig6 --file kwin.notifyrc --group Event/xwaylandcrash --key Action"
RUNS_IN_XWAYLAND = "systemd-run --user --quiet --collect --unit=lab-x11 --setenv=GDK_BACKEND=x11 bash -c 'base64 -d <<<{} | python3 -I -'"


@case("D-405 KI-306", 20)
def a_part_of_the_desktop_crashes(v: Edge):
    """The taskbar crashes, then the part that shows Steam and most games (Xwayland), then the program that draws the whole desktop (KWin). Each comes back by itself, and one message of TGOS says what it was. KDE sends none of its own."""
    opens_by_itself(v, "tgos")
    listen(v)
    v.restart()
    desktop_is_open(v)
    keys(v, 0.2, "shift")
    v.r.say(f"KWin's own message about Xwayland: {v.answer(OF_KWIN)}")
    told_, uid = everybody_told(v), v.answer("id -u")
    for n, (name, title) in enumerate((("plasmashell", "The taskbar crashed and came back"), ("Xwayland", "A part of the desktop crashed: Steam and games may have closed"), ("kwin_wayland", "The desktop crashed and came back")), 1):
        if name == "Xwayland":                              # KWin starts it for the first program that needs it
            v.out(RUNS_IN_XWAYLAND.format(base64.b64encode(FILLS_THE_SCREEN.replace("window.fullscreen()", "window.set_default_size(300, 200)").encode()).decode()))
            wait(10)
        old = v.answer(f"pgrep -u {uid} -x {name} | xargs")
        v.r.check(old.isdigit(), f"{name} runs: {old}")
        v.out(f"kill -SEGV {old}")
        wait(50)
        v.r.say(record_of(v, name, 1))
        now = everybody_told(v)
        v.picture(f"a-part-of-the-desktop-crashed-{n}")
        v.r.check(now[len(told_):] == [f"TGOS: {title}"], f"{name} crashed, and one message tells of it: {now[len(told_):]}")
        new = v.answer(f"pgrep -u {uid} -x {name} | xargs")
        v.r.check(name == "Xwayland" or new.isdigit() and new != old, f"it runs again: {new or 'no'}")
        told_ = now
    v.r.say("==> what the checks wrote <==\n" + v.answer(CHECKED))
    v.r.say("==> the page Problems <==\n" + "\n".join(f"{p['title']}: {p['summary']}" for p in page_problems(v, "parts-of-the-desktop-on-the-page-problems")))
    v.verdict()


# The same game as PLAYS, in a Steam whose log has other words. A program knows of it by the system's records alone.
PLAYS_ANEW = PLAYS.replace('says "AppID $app adding PID $game as a tracked process \\"/lab/game.exe\\""', 'says "{\\"event\\": \\"begin\\", \\"game\\": $app, \\"process\\": $game}"') \
    .replace('says "AppID $app no longer tracking PID $game, exit code $?"; says "Remove $app from running list"', 'says "{\\"event\\": \\"end\\", \\"game\\": $app, \\"process\\": $game, \\"result\\": $?}"')


@case("D-406", 20)
def a_launcher_that_writes_its_log_in_another_way(v: Edge):
    """An update of Steam has changed the words of its log. A game that crashes is still told, by the system's own records: its name, its time and the crash. One that ends without an error is not told as a crash, and `tgos why` knows it.
    Then the log is gone altogether, and a third game crashes that did next to nothing before, so that systemd writes no line about its end either."""
    opens_by_itself(v, "tgos")
    listen(v)
    v.out(f"mkdir -p ~/.local/share/Steam/logs ~/.local/share/Steam/steamapps; touch {STEAMS_LOG}; sync")
    v.restart()
    desktop_is_open(v)
    keys(v, 0.2, "shift")
    for n, (app, crashes, gone) in enumerate((("480", 1, False), ("730", 0, False), ("570", 1, True)), 1):
        before = everybody_told(v)
        if gone:
            v.out("rm -rf ~/.local/share/Steam/logs")
        plays = PLAYS_ANEW.replace("mkdir -p ${log%/*} ", "log=/dev/null; mkdir -p ").replace("> 1.5", ">= 0") if gone else PLAYS_ANEW
        v.out(program_of("tgos", f"set -- {n} 20 {crashes} {app}\n{plays}", f"--unit=lab-plays-{n}"))
        wait(100)
        now = everybody_told(v)[len(before):]
        v.r.check(len(now) == crashes and all(re.fullmatch(r"TGOS: .+ crashed after \d+ seconds", x) for x in now), f"game {app} {'crashes' if crashes else 'ends without an error'}{', and there is no log at all' if gone else ''}: {now or 'no message'}")
        v.r.say(f"==> tgos why {app} <==\n" + (why := v.answer(f"tgos why {app}")))
        v.r.check("the times are from the system's records" in why and ("crashed after" in why) == bool(crashes), "`tgos why` says that the times are the system's, and what happened")
    v.r.say(v.answer(f"cat {STEAMS_LOG} 2>/dev/null | tail -n 5; true"))
    v.verdict()


QUIET = "audiodev=quiet"


@case("5.10", 15)
def the_sound_devices_go(v: Edge):
    """A headset and speakers at USB and a sound chip, all pulled out while one program plays and one records, as in a call. Half a minute later they are back."""
    def devices(kind: str) -> list[str]:
        return [name for name in re.findall(r"^\d+\t(alsa_\S+)", v.answer(f"pactl list short {kind}"), re.M) if not name.endswith(".monitor")]

    def recorded() -> int:
        return int(v.out("stat -c %s ~/lab-recording.raw 2>/dev/null") or 0)

    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.off()
    v.start(f"-audiodev none,id=quiet -device qemu-xhci,id=sound -device usb-audio,id=headset,{QUIET},bus=sound.0 -device usb-audio,id=speakers,{QUIET},bus=sound.0 "
            f"-device ich9-intel-hda,id=chip -device hda-duplex,{QUIET},bus=chip.0")
    desktop = desktops_of(v, "tgos")
    outputs, inputs = devices("sinks"), devices("sources")
    v.r.check(len(outputs) == 3 and len(inputs) == 1, f"three devices to hear, one to speak: {', '.join(outputs + inputs)}")
    programs = "systemctl --user show -P ActiveState -P NRestarts lab-plays lab-records | xargs"
    v.out("systemd-run --user --unit=lab-plays bash -c 'exec paplay --raw --channels=2 --rate=48000 --format=s16le /dev/urandom'; "
          "systemd-run --user --unit=lab-records bash -c 'exec parecord --raw ~/lab-recording.raw'; sleep 10")
    first = recorded()
    wait(5)
    v.r.check(v.out(programs) == "active 0 active 0" and recorded() > first > 0, f"one program plays, and one records ({first} bytes)")

    chip = v.out("lspci -D -d ::0403 | cut -d' ' -f1")
    for name in ("headset", "speakers"):
        v.qmp("device_del", id=name)
    v.out(f"echo 1 | sudo tee /sys/bus/pci/devices/{chip}/remove; sleep 10")
    v.r.check("no soundcards" in v.out("cat /proc/asound/cards") and not devices("sinks") + devices("sources"), "every sound device is gone")
    wait(30)
    v.r.check(v.out(programs) == "active 0 active 0", "both programs still run without one")
    v.picture("sound-without-a-device")

    for name in ("headset", "speakers"):
        v.qmp("device_add", driver="usb-audio", id=name, audiodev="quiet", bus="sound.0")
    v.out("echo 1 | sudo tee /sys/bus/pci/rescan; sleep 20")
    outputs, inputs = devices("sinks"), devices("sources")
    v.r.check(len(outputs) == 3 and len(inputs) == 1, f"the devices are back: {', '.join(outputs + inputs)}")
    again = recorded()
    wait(5)
    number = v.out("pactl list short sink-inputs | cut -f2 | head -1")
    on = v.out(f"pactl list short sinks | awk '$1 == \"{number}\" {{print $2}}'")
    v.r.check(v.out(programs) == "active 0 active 0" and recorded() > again and on in outputs, f"the same programs play and record with them again, on {on or 'none'}")
    v.r.check(desktops_of(v, "tgos") == desktop and not (failed := v.answer("systemctl --user --failed --plain --no-legend | cut -d' ' -f1 | xargs")), "the desktop is the same one, and nothing of the person's has failed")
    v.runs("older", "after it")



# --- the console mode ------------------------------------------------------------------------------------------------------------------------
ITS_FILES = "reader.py", "arrow.py", "controller.py", "game.py", "game.qml", "launcher.sh", "monkey.qml"          # lab/console/
A_STEAM_GAME = '"AppState"\n{\n "appid" "%d"\n "name" "%s"\n "StateFlags" "4"\n "LastPlayed" "%d"\n "SizeOnDisk" "5000000000"\n}\n'
STEAMS_FOLDER = '"libraryfolders"\n{\n "0"\n {\n  "path" "~/.local/share/Steam"\n }\n}\n'
THE_GAMES = (1145360, "Hades"), (400, "Portal"), (504230, "Celeste")                     # the last one played first
# Not as a unit of systemd: started like that, wpa_supplicant ended at once (E-890).
A_ROUTER = """
modprobe mac80211_hwsim radios=2
sleep 3
phy=$(basename "$(readlink /sys/class/net/wlan1/phy80211)")
nmcli device set wlan1 managed no
ip netns add router
iw phy "$phy" set netns name router
printf 'network={\n ssid="Lab Wi-Fi"\n mode=2\n frequency=2412\n key_mgmt=WPA-PSK\n psk="%s"\n}\n' "$1" >/run/router.conf
ip netns exec router ip addr add 10.77.0.1/24 dev wlan1
ip netns exec router ip link set wlan1 up
ip netns exec router wpa_supplicant -B -D nl80211 -i wlan1 -c /run/router.conf -P /run/router.pid -f /run/router.log
ip netns exec router dnsmasq --interface=wlan1 --bind-interfaces --port=0 --dhcp-range=10.77.0.10,10.77.0.50,1h --dhcp-leasefile=/run/router.leases --conf-file=/dev/null --pid-file=/run/router-addresses.pid
sleep 3
iw dev; tail -n 8 /run/router.log
for x in router router-addresses; do kill -0 "$(cat /run/$x.pid)" && echo active; done
"""
THE_SCREEN = "systemd-run --user -q --wait --collect --pipe kscreen-doctor"          # it needs the session's own surroundings, or it finds no screen
THE_CONSOLE = "pgrep -f '[/]tgos-console --in-its-place$' | head -1"
ITS_UNIT = "systemctl --user is-active tgos-console-mode || true"
THE_DESKTOP = "pgrep -u $USER -x plasmashell || true"
THE_LAB_GAME = "pgrep -f '[g]ame.py steam_app_' || true"
# What the screens say, and what the other half says, whatever its lines are like: it says nothing on a good day.
WHAT_IT_SAYS = ("(journalctl --user -b --no-pager -o cat | grep -E 'tgos/console|tgos-console|org.tgos.Console'; journalctl --user -b --no-pager -o cat -u tgos-console.service -u tgos-console-mode.service)"
                # the last one is Qt's, in every program that has asked a portal for something before it says its name there. Nothing of the console mode needs that name
                " | grep -vE 'Started|Stopped|Starting|Stopping|Consumed|Activating|Deactivated|Failed to register with host portal' | sort | uniq -c | sort -rn | head -30")


class Couch:
    """A person with a controller in front of the console mode. What is on the screen comes from the names that a screen reader gets."""

    def __init__(self, v: Edge):
        self.v = v
        for name in ITS_FILES:
            text = base64.b64encode((REPO / "lab/console" / name).read_bytes()).decode()
            v.answer(f"mkdir -p ~/lab-console; echo {text} | base64 -d > ~/lab-console/{name}; chmod +x ~/lab-console/{name}")

    def plug_in(self) -> None:
        self.v.answer("sudo modprobe uinput; sudo rm -f /run/lab-controller; sudo touch /run/lab-controller; "
                      f"echo {base64.b64encode((REPO / 'lab/console/controller.py').read_bytes()).decode()} | base64 -d | sudo tee /var/lab-controller.py >/dev/null; "
                      "sudo systemd-run --quiet --collect --unit=lab-controller sh -c 'tail -n +1 -f /run/lab-controller | python3 -I /var/lab-controller.py'")
        wait(6)

    def unplug(self) -> None:
        self.v.answer("sudo systemctl stop lab-controller")
        wait(3)

    def press(self, words: str, after: float = 1.5) -> None:
        """A B X Y center, hold (the center button, for longer), l r u d, or seconds to wait, one after the other."""
        self.v.answer(f"echo '{words}' | sudo tee -a /run/lab-controller >/dev/null")
        time.sleep(0.35 * len(words.split()))
        wait(after)

    def sees(self) -> list[list[str]]:
        """What it says, one line for each thing: what it is, its name, whether the controller is on it, whether it is on."""
        for _ in range(4):                                  # the first question only makes the program start to answer
            if seen := [x.split("|") for x in self.v.answer("timeout 60 python3 ~/lab-console/reader.py").splitlines() if x.count("|") == 3]:
                return seen
            wait(1)
        return []

    def names(self) -> list[str]:
        return [x[1] for x in self.sees()]

    def at(self) -> str:
        """What the controller is on. The lists lie over one another, and the last one is on top."""
        return next((x[1] for x in reversed(self.sees()) if x[2]), "")

    def to(self, name: str, way: str) -> bool:
        for _ in range(16):
            if self.at().startswith(name):
                return True
            self.press(way, 0.6)
        self.v.r.check(False, f"the controller gets to {name!r}: it is on {self.at()!r}")
        return False

    def choose(self, name: str, way: str, after: float = 2) -> bool:
        there = self.to(name, way)
        if there:
            self.press("A", after)
        return there


def the_games_life(v: Edge) -> tuple[int, bool]:
    """How many pictures the made-up game has drawn, and whether it is in front."""
    said = re.search(r"lab game drawn (\d+) (front|behind)", v.answer("journalctl --user -b -o cat --no-pager | grep 'lab game drawn' | tail -1"))
    return (int(said[1]), said[2] == "front") if said else (0, False)


def not_ours(v: Edge, pattern: str, what: str) -> None:
    """INV-22: the console and its service are not among the parents of a game or a launcher, it runs in no unit of theirs, and they put nothing into it. The desktop portal is not among them either: it would mean that
    the address was opened without the launcher's entry in the start menu, and then KDE asks with a window which program to take."""
    chain = v.answer(f"p=$(pgrep -f '{pattern}' | head -1); echo \"unit $(cut -d: -f3 /proc/$p/cgroup | sed 's|.*/||')\"; tr '\\0' '\\n' </proc/$p/environ | grep -E '^(LD_PRELOAD|LD_AUDIT|VK_|SDL_GAMECONTROLLER|SteamDeck)'; "
                     "while [ \"${p:-0}\" -gt 0 ]; do echo \"$p $(tr '\\0' ' ' </proc/$p/cmdline | cut -c1-100)\"; p=$(awk '/^PPid/{print $2}' /proc/$p/status); done")
    v.r.say(chain)
    v.r.check(len(chain.splitlines()) > 2 and not re.search(r"tgos-console|xdg-desktop-portal|LD_|VK_|SDL_|SteamDeck", chain), f"{what} belongs to the person's own systemd, and nothing of the console mode is in it")


def signed_in_with_games(v: Edge, *more: str) -> tuple[Couch, str]:
    """The desktop of a person with three made-up Steam games, whose Steam is lab/console/launcher.sh, and a TV of 1920x1080. Also what the PC was started with. MORE goes into the surroundings of its session."""
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service; sudo rm -f /etc/plasmalogin.conf.d/90-lab.conf; sudo localectl set-locale LANG=en_US.UTF-8; "
          "mkdir -p ~/.config/environment.d ~/.local/share/applications; printf 'KWIN_COMPOSE=O2\\nKWIN_EFFECTS_FORCE_ANIMATIONS=1\\nQT_LINUX_ACCESSIBILITY_ALWAYS_ON=1\\n" + "".join(x + "\\n" for x in more) + "' > ~/.config/environment.d/lab.conf; "
          "mkdir -p ~/.local/share/Steam/steamapps; "
          + "".join(f"echo {base64.b64encode(text.encode()).decode()} | base64 -d > ~/.local/share/Steam/steamapps/{file}; " for file, text in
                    [("libraryfolders.vdf", STEAMS_FOLDER)] + [(f"appmanifest_{app}.acf", A_STEAM_GAME % (app, name, 1797000000 - at * 86400)) for at, (app, name) in enumerate(THE_GAMES)])
          + "sed -i \"s|~|$HOME|\" ~/.local/share/Steam/steamapps/libraryfolders.vdf; printf '[Desktop Entry]\\nType=Application\\nName=Steam\\nExec=%s/lab-console/launcher.sh %%u\\nMimeType=x-scheme-handler/steam;\\n' \"$HOME\" > ~/.local/share/applications/steam.desktop")
    couch = Couch(v)
    v.off()
    hardware = f"-vnc unix:{v.dir}/run/vnc.sock {MOUSE} -audiodev none,id=snd -device usb-audio,audiodev=snd"
    at_the_tv(v, hardware, 1920, 1080)
    v.r.check(len(desktops_of(v, "tgos")) == 1, "the desktop is open")
    wait(20)
    couch.plug_in()
    return couch, hardware


def at_the_tv(v: Edge, hardware: str, width: int, height: int) -> None:
    v.start(hardware)
    v.monitor = Monitor(v.dir / "run/vnc.sock")
    v.monitor.size(width, height)
    wait(20)
    log_in(v)


WHERE_THE_ARROW_IS = "timeout 90 python3 ~/lab-console/arrow.py"


def the_mouse_moves(v: Edge) -> str:
    """Where its arrow is then. It goes by itself after three seconds, and a slow PC may take longer for the pictures."""
    for n in range(6):
        pointer(v, 700 + 40 * n, 300)
        if (said := v.answer(WHERE_THE_ARROW_IS)) != "none":
            break
    return said


@case("12.10 D-450", 60)
def the_console_mode_with_a_controller(v: Edge):
    """The console mode on the installed system, from the start menu to the way back to the desktop: a made-up controller, made-up Steam games that a stand-in for Steam opens, the menu over a running game, every page of the
    settings with the system's own services behind it, a Wi-Fi network with a wrong and a right password, a resolution that nobody confirms, the lock screen, and opening after signing in. KWin draws with the processor here,
    so this says nothing about speed. No real controller, TV, launcher or game takes part."""
    couch, hardware = signed_in_with_games(v, "KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1")
    router = v.answer(f"echo {base64.b64encode(A_ROUTER.encode()).decode()} | base64 -d | sudo bash -s {PASSWORD} 2>&1 | tail -30")
    has_wifi = router.endswith("active\nactive")
    v.r.check(has_wifi, "a made-up router is in the air" + ("" if has_wifi else f":\n{router}"))

    keys(v, 0.1, "meta_l")
    wait(4)
    for letter in "console mode":
        keys(v, 0.05, letter.replace(" ", "spc"))
    wait(4)
    v.picture("console-01-start-menu")
    keys(v, 0.1, "ret")
    wait(12)
    v.picture("console-02-home")
    me = v.answer(THE_CONSOLE)
    v.r.check(bool(me), "the start menu opens the console mode")
    v.r.check(not (left := v.answer(THE_DESKTOP)), f"the desktop has ended, and the console mode is there in its place: {left or 'no plasmashell'}")
    seen, wanted = couch.sees(), [name for _, name in THE_GAMES]
    v.r.check(any([x[1] for x in seen if x[0] == kind and x[1] in wanted] == wanted for kind in {x[0] for x in seen}), f"the home screen has the games of this PC, the last one played first: {seen}")      # the name of the chosen one is there twice, also as the title
    v.r.check(couch.at() == "Hades", f"the controller is on the first game: {couch.at()!r}")

    v.r.check((said := v.answer(WHERE_THE_ARROW_IS)) == "none", f"the mouse was not touched since it opened, and its arrow is not on the screen: {said}")
    said = the_mouse_moves(v)
    v.r.check(re.fullmatch(r"\d+ \d+", said) is not None, f"the mouse moves, and its arrow is there: {said}")
    couch.press("r r")
    said = v.answer(WHERE_THE_ARROW_IS)
    v.r.check(said == "none", f"the controller is used, and the arrow is gone: {said}")
    v.r.check(couch.at() == "Celeste", f"right, right: the controller of the PC moves it to the third: {couch.at()!r}")
    couch.press("Y", 2)
    v.picture("console-03-game-page")
    couch.press("B")
    couch.press("l l")
    couch.press("A", 1)
    v.picture("console-04-starting")
    wait(12)
    v.picture("console-05-game")
    drawn, front = the_games_life(v)
    v.r.check(front, f"the game has opened and is in front ({drawn} pictures)")
    asked = v.answer("cat ~/lab-console/asked")
    v.r.check(asked == "steam://rungameid/1145360", f"its launcher was asked by the address, once: {asked}")
    not_ours(v, "[g]ame.py steam_app_", "the game")

    couch.press("center", 3)
    v.picture("console-06-menu-over-the-game")
    names, before = couch.names(), the_games_life(v)[0]
    v.r.check("Keep playing" in names, f"the center button brings the menu over the game: {names[-14:]}")
    wait(4)
    v.r.check(the_games_life(v)[0] > before, "the game goes on behind it")
    couch.choose("Desktop", "d", 2)
    v.picture("console-06-desktop-question-over-the-game")
    v.r.check(couch.at() == "Stay", f"the way to the desktop is in this menu too, and it asks first: {couch.at()!r}")
    couch.press("B", 2)
    v.r.check(couch.at() == "Keep playing", f"B leads back to the menu: {couch.at()!r}")
    couch.press("B", 3)
    v.r.check(the_games_life(v)[1], "B leads back to the game")
    couch.press("l r A u d B", 3)
    v.r.check(the_games_life(v)[1] and v.answer("wc -l < ~/lab-console/asked") == "1", "while the game is in front, the console mode does nothing with the buttons")
    v.answer("systemd-run --user -q --collect --unit=app-lab-files dolphin")
    wait(10)
    couch.press("hold", 3)
    v.picture("console-07-what-is-open")
    v.r.check(couch.at() == "Hades" and "Files" in couch.names(), f"holding the center button shows what is open, on the window from before: {couch.at()!r} of {couch.names()[-6:]}")
    couch.press("A", 3)
    v.r.check(the_games_life(v)[1], "A leads back to the game")
    couch.press("hold", 3)
    v.r.check(couch.at() == "Files", f"and the same again to the other program: {couch.at()!r}")
    couch.press("A", 3)
    v.r.check(not the_games_life(v)[1], "it is in front of the game")
    couch.press("center", 3)
    v.picture("console-07-menu-over-another-program")
    couch.press("X", 2)
    v.picture("console-07-quit-question")
    couch.choose("Quit game", "r", 5)
    v.r.check(not v.answer(THE_LAB_GAME), "the game was asked to close, and it did")
    v.r.check(v.answer("systemctl --user is-active app-lab-files || true") == "active", "a program of the desktop that was opened meanwhile stays open")
    couch.press("hold", 3)
    if couch.to("Files", "l"):
        couch.press("X", 4)
    v.picture("console-07-closed-from-there")
    v.r.check(v.answer("systemctl --user is-active app-lab-files || true") != "active", "X closes it there")
    v.answer("systemctl --user stop app-lab-files || true")
    couch.press("B", 2)
    couch.press("center", 2)
    couch.press("center", 2)
    v.r.check(couch.at() == "Hades", f"the home screen is back on the game: {couch.at()!r}")
    v.picture("console-08-home-again")

    v.answer("echo stubborn > ~/lab-console/how")
    couch.press("A", 12)
    couch.press("center", 3)
    couch.press("X", 2)
    couch.choose("Quit game", "r", 14)
    v.picture("console-08-a-game-that-hangs")
    v.r.check(bool(v.answer(THE_LAB_GAME)) and "Force quit" in couch.names(), f"a game that hangs is still there, and can be forced to quit: {couch.names()[-4:]}")
    couch.choose("Force quit", "r", 10)
    v.r.check(not v.answer(THE_LAB_GAME) and couch.at() == "Hades", f"then it is gone, and the home screen is back: {couch.at()!r}")
    v.answer("rm ~/lab-console/how")

    couch.unplug()
    couch.plug_in()
    couch.press("r")
    v.r.check(couch.at() == "Portal", f"a controller that is plugged in while the console mode is open works: {couch.at()!r}")
    couch.press("l")

    for what, title, by in (("an urgent notice", "Save your files", "notify-send -u critical -a Lab 'Save your files' 'The disk is failing.'"),
                            ("a notice of TGOS's own", "Hades closed by itself", "systemd-run --user -q --collect /usr/libexec/tgos/tgos-show-notice --urgency=normal 'Hades closed by itself' 'It ran out of memory.'")):
        v.answer(by)
        wait(16)                                            # tgos-show-notice looks twice, five seconds apart
        v.picture(f"console-08-{title.split()[0].lower()}")
        v.r.check(title in couch.names(), f"{what} is on the TV, in large")
        couch.press("A", 2)
        v.picture(f"console-08-{title.split()[0].lower()}-read")
        v.r.check(title not in couch.names() and couch.at() == "Hades", f"A closes {what}, and starts nothing: {couch.at()!r}")

    v.answer("systemd-run --user -q --collect --unit=app-steam@lab python3 $HOME/lab-console/game.py steam small")
    wait(6)
    v.answer("systemd-run --user -q --wait --collect tgos-console")                  # brings the console mode to the front, whichever of the two is there
    wait(2)
    if couch.choose("Get games", "r", 4) and couch.choose("Steam", "d", 6):
        v.r.check((asked := v.answer("tail -n 1 ~/lab-console/asked")) == "steam://open/bigpicture", f"Steam is asked for its big screen, also with its small window open: {asked}")
        couch.press("center", 3)
        couch.press("X", 2)
        couch.choose("Quit", "r", 8)
        v.r.check(v.answer("systemctl --user is-active app-steam@lab || true") != "active", "and closes it")
    if couch.choose("Get games", "r", 4):
        v.picture("console-09-stores")
        if couch.choose("Lutris", "d", 25):
            v.picture("console-10-lutris")
            v.r.check(v.yes("pgrep -f '[/]usr/bin/lutris'"), "Get games opens Lutris")
            not_ours(v, "[/]usr/bin/lutris", "Lutris")
            couch.press("center", 3)
            couch.press("X", 2)
            couch.choose("Quit", "r", 10)
            v.r.check(not v.answer("pgrep -f '[/]usr/bin/lutris' || true"), "and closes it")

    the_settings_of_the_console_mode(v, couch, has_wifi)

    before = couch.at()
    screen(v, "lock-sessions", "Class=user LockedHint=yes")
    wait(4)
    v.picture("console-20-locked")
    couch.press("r A center A", 2)
    screen(v, "unlock-sessions", "Class=user LockedHint=no")
    wait(4)
    v.picture("console-21-unlocked")
    v.r.check(couch.at() == before and v.answer(THE_CONSOLE) == me, f"a locked PC takes nothing from the controller: {before!r}, and {couch.at()!r} after it")
    v.r.check(v.yes("systemd-run --user -q --wait --collect tgos-console") and v.answer(THE_CONSOLE) == me, "a second start brings the first one to the front, and there is still one")

    v.r.say(v.answer(f"for p in {me} $(systemctl --user show -P MainPID tgos-console); do grep -hE '^(Name|VmRSS|Threads)' /proc/$p/status | xargs; done; systemctl --user status tgos-console --no-pager | head -12"))
    nothing_is_said(v)
    couch.press("center", 2)
    couch.choose("Desktop", "r", 2)
    v.picture("console-22-desktop-question")
    v.r.check(couch.at() == "Stay" and bool(v.answer(THE_CONSOLE)), f"it asks before it goes to the desktop: {couch.at()!r}")
    couch.choose("Desktop", "r", 5)
    v.picture("console-22-desktop")
    v.r.check(not v.answer(THE_CONSOLE) and v.answer("systemctl --user is-active tgos-console || true") == "inactive", "the way to the desktop ends the console mode and its other half")
    v.r.check(bool(v.answer(THE_DESKTOP)), "and the desktop is there again")

    v.r.check(v.answer("cat ~/.config/autostart/org.tgos.Console.desktop | grep -c ^Exec=tgos-console$") == "1", "it is to open after signing in")
    v.off()
    at_the_tv(v, hardware, 3840, 2160)
    a_console_after_signing_in(v)
    v.picture("console-23-after-signing-in")
    since = time.time()                                 # 3840x2160 dots without a graphics card take their time
    while (at := couch.at()) != "Hades" and time.time() < since + 60 * SLOWER:
        wait(3)
    v.picture("console-23-the-games")
    v.r.check(bool(v.answer(THE_CONSOLE)) and at == "Hades", f"after signing in the console mode is there, on a screen of 3840x2160: {at!r}, {time.time() - since:.0f} s after the first 25")
    the_ways_to_turn_it_off(v, couch, hardware)
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null | grep -E 'console|python|kwin|plasma' || true")
    v.r.check(not fell, "nothing has crashed" + (f":\n{fell}" if fell else ""))
    v.verdict()


@case("12.10 D-453", 20)
def random_presses_in_the_console_mode(v: Edge):
    """Thousands of presses at random in the console mode of an installed PC, with the system's own services behind every page. It must never be in a state that nobody should get into, say an error, crash or get slower, and
    B must lead home from wherever it ends. It changes the resolution, forgets networks and opens launchers as it goes; only the ways that switch the PC off are taken away."""
    v.answer("kwriteconfig6 --file kscreenlockerrc --group Daemon --key Autolock false; for x in DimDisplayWhenIdle TurnOffDisplayWhenIdle; do kwriteconfig6 --file powerdevilrc --group AC --group Display --key $x false; done")      # nobody touches a device here, and behind the lock the console mode hears nothing
    signed_in_with_games(v)
    for seed in (1, 2, 3):
        v.answer(f"systemd-run --user -q --wait --collect --unit=lab-monkey-{seed} -p RuntimeMaxSec={round(420 * SLOWER)} -E TGOS_CONSOLE_SCREENS=$HOME/lab-console/monkey.qml tgos-console seed={seed} steps=4000 || true", 600)
        said = v.answer(f"journalctl --user -b -o cat --no-pager -u lab-monkey-{seed} | sort | uniq -c | sort -rn | head -40")
        end = re.search(r"END (\d+) presses, B (\d+) times, (\S+) (\S+)", said)
        v.r.check(bool(end) and end[3] + end[4] == "home-", f"presses in the order {seed}: " + (f"{end[1]}, and then B {end[2]} times leads home" if end else f"it did not get to the end:\n{said}"))
        wrong = [x for x in said.splitlines() if re.search(r"BAD|TypeError|ReferenceError|undefined|binding loop|Unable to assign", x)]
        v.r.check(not wrong, "no state that nobody should get into, and no error" + "".join("\n" + x for x in wrong[:10]))
        said = v.answer("journalctl --user -b --no-pager -o cat -u tgos-console.service | grep -E -A8 'Traceback|Error' | head -20 || true")
        v.r.check(not said, "its other half has said no error" + (f":\n{said}" if said else ""))
        v.picture(f"console-30-after-the-presses-{seed}")
        v.out(f"pkill -f '[g]ame.py steam_app_'; pkill -f '[/]usr/bin/lutris'; {THE_SCREEN} output.1.mode.1920x1080@60 >/dev/null 2>&1")
        wait(3)
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null | grep -E 'console|python|kwin|plasma' || true")
    v.r.check(not fell, "nothing has crashed" + (f":\n{fell}" if fell else ""))
    v.verdict()


@case("12.10 D-454", 35)
def the_console_mode_answers_at_once(v: Edge):
    """What `the-look-answers-at-once` does for the desktop, for the console mode: every press is answered at once, nothing hitches while it moves, and nothing is drawn while nobody presses anything. The keys of a keyboard stand
    for the controller. The processor draws here, so this finds what waits for something, not how smooth a real PC is."""
    signed_in_with_games(v, "KWIN_LOG_PERFORMANCE_DATA=1")
    v.answer("sudo systemctl stop lab-controller; systemd-run --user -q --collect --unit=lab-console-mode tgos-console")
    wait(40)
    v.r.check(bool(v.answer(THE_CONSOLE)), "the console mode is open")
    answers_at_once(v, "console")
    v.r.check(bool(v.answer(THE_CONSOLE)), "and it is still open")
    nothing_is_said(v)
    v.verdict()


def nothing_is_said(v: Edge) -> None:
    said = v.answer(WHAT_IT_SAYS)
    v.r.check(not re.search(r"(?i)error|traceback|undefined|cannot|unable|invalid|binding loop|not a type", said), "the console mode's log has no error" + (f":\n{said}" if said else ""))


def a_console_after_signing_in(v: Edge) -> None:
    v.answer(f"for i in $(seq 180); do [ -n \"$({THE_CONSOLE})\" ] && break; sleep 1; done", 240)
    wait(25)
    there = v.answer(THE_DESKTOP)
    v.r.check(bool(v.answer(THE_CONSOLE)) and not there, f"after signing in the PC starts in console mode, and no desktop starts behind it: {there or 'no plasmashell'}")


@case("12.10 D-459", 30)
def the_console_mode_in_the_desktops_place(v: Edge):
    """The ways between the desktop and the console mode, each with a picture of what comes: there and back three times, a crash, a hang and a desktop that can't start, with a program open all the time; the lock, which has to
    take the password without a desktop; signing in straight into it; and the sign-in after a crash, which leads to the desktop once. One of the two has to be there each time."""
    couch, hardware = signed_in_with_games(v)
    v.picture("place-01-desktop")
    v.answer("systemd-run --user -q --collect --unit=app-lab-editor python3 $HOME/lab-console/game.py lab-editor small")
    editor = "systemctl --user is-active app-lab-editor || true"
    for n in (1, 2, 3):
        v.answer("systemd-run --user -q --wait --collect tgos-console")
        wait(12)
        v.picture(f"place-02-into-it-{n}")
        v.r.check(bool(v.answer(THE_CONSOLE)) and not v.answer(THE_DESKTOP) and v.answer(editor) == "active", f"time {n}: the console mode is there, the desktop has ended, and the program is still open")
        to_the_desktop(v, couch)
        came = the_desktop_comes(v)
        v.picture(f"place-03-and-back-{n}")
        v.r.check(not v.answer(THE_CONSOLE) and len(v.answer(THE_DESKTOP).split()) == 1 and v.answer(editor) == "active", f"time {n}: the desktop is there, the console mode has ended, and the program is still open: {came}")
    the_console_mode_falls(v, couch)

    v.answer("systemd-run --user -q --wait --collect tgos-console")
    wait(12)
    page = locked(v)
    wait(3)
    v.picture("place-05-locked")
    typed(v, PASSWORD)
    v.r.check(page == OURS and unlocks(v) and bool(v.answer(THE_CONSOLE)), f"the lock comes over the console mode and takes the password: {page}")
    v.answer("busctl --user call org.tgos.ConsoleService /org/tgos/ConsoleService org.tgos.Console1 Ask ss start '{\"on\": true}'")
    v.off()
    at_the_tv(v, hardware, 1920, 1080)
    a_console_after_signing_in(v)
    v.picture("place-06-after-signing-in")
    v.answer(f"kill -KILL {v.answer(THE_CONSOLE) or 0}")
    wait(12)
    v.picture("place-07-it-crashes-after-signing-in")
    v.r.check(not v.answer(THE_CONSOLE) and len(v.answer(THE_DESKTOP).split()) == 1, "it crashes then, and the desktop is there by itself")
    v.off()
    at_the_tv(v, hardware, 1920, 1080)
    v.r.check(len(desktops_of(v, "tgos")) == 1 and not v.answer(THE_CONSOLE), "the next sign-in leads to the desktop")
    v.picture("place-08-the-sign-in-after-a-crash")
    v.off()
    at_the_tv(v, hardware, 1920, 1080)
    a_console_after_signing_in(v)
    couch.plug_in()
    to_the_desktop(v, couch)
    came = the_desktop_comes(v)                         # its first start in this session
    v.picture("place-09-and-to-the-desktop")
    v.r.check(not v.answer(THE_CONSOLE) and len(v.answer(THE_DESKTOP).split()) == 1, f"and from there to the desktop: {came}")
    nothing_is_said(v)
    fell = v.answer("coredumpctl -q --no-pager list 2>/dev/null | grep -E 'console|python|kwin|plasma' || true")
    v.r.check(not fell, "nothing else has crashed" + (f":\n{fell}" if fell else ""))
    v.verdict()


def shares_of_color(shot: tuple[int, int, bytes], top: float = 0, bottom: float = 1) -> tuple[int, int, int]:
    """How much red, green and blue there is on average between two heights of the screen."""
    wide, high, data = shot
    part = data[3 * wide * int(high * top):3 * wide * int(high * bottom)]
    return tuple(round(sum(plane) / len(plane)) for plane in (part[c::3 * 7] for c in range(3)))


@case("12.10 KI-534", 30)
def the_console_mode_over_other_programs(v: Edge):
    """What a program looks like in the console mode that was open on the desktop before, on a screen of 3840x2160 at 175 %: one that filled the desktop beside the bar, one that had a smaller window, and a game. Each has the
    whole screen, KWin's own, also where the bar was. Holding the center button, the menu and the settings from there lie over it: in no picture on the way there or back is there a page of the console mode. On the desktop
    both have the size they had."""
    couch, _ = signed_in_with_games(v, "KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1")
    v.monitor.size(*BIG)
    wait(10)
    v.out(f"{THE_SCREEN} output.1.scale.1.75; echo {base64.b64encode(THE_COLORS.encode()).decode()} | base64 -d > ~/lab-colors.py")
    wait(8)
    green, blue, game = lambda c: min(c[1] - c[0], c[1] - c[2]) > 8, lambda c: min(c[2] - c[0], c[2] - c[1]) > 8, lambda c: min(c[0] - c[1], c[0] - c[2]) > 8
    for title in ("Green", "Blue"):
        v.out(f"systemd-run --user -q --collect --unit=app-lab-{title.lower()} --setenv=GDK_BACKEND=wayland python3 ~/lab-colors.py {title} {COLORS[title]} system")
        wait(4)
    in_kwin(v, "for (const w of workspace.stackingOrder) if (w.caption === 'Green') w.setMaximize(true, true);")
    wait(3)
    sizes = {name: windows_of(v)[name]["frame"] for name in ("Green", "Blue")}
    v.r.check(sizes["Green"][2] > 2000 and sizes["Green"][3] < 1230 and sizes["Blue"][2] < 1000, f"on the desktop one fills the place above the bar, and one is small: {sizes}")
    v.picture("over-01-desktop")
    v.answer("systemd-run --user -q --wait --collect tgos-console")
    wait(15)
    v.picture("over-02-home")

    def goes_to(name: str) -> None:
        couch.press("hold", 4)
        couch.choose(name, "r", 4)

    def over(name: str, is_there, press: str, back: str = "B") -> None:
        """Pictures one after another, from the press on."""
        seen = []
        for way in (press, back):
            v.answer(f"echo '{'A' if way == 'settings' else way}' | sudo tee -a /run/lab-controller >/dev/null")
            until = time.time() + 5 * SLOWER
            while time.time() < until:
                seen.append(shares_of_color(shot := v.screen(), 0, 0.3))
                if not is_there(seen[-1]):
                    keep(v, f"over-{name.lower()}-{press}-not-over-it", shot)
                    break
            if way == press:
                v.picture(f"over-{name.lower()}-{press}")
        v.r.check(len(seen) > 6 and all(map(is_there, seen)), f"{press} over {name}, and back: it can be seen in each of {len(seen)} pictures, and no page of ours: {sorted(set(seen))[:12]}")

    def settings_over(name: str, is_there) -> None:
        """From the menu, and with the center button straight back."""
        couch.press("center", 2)
        if couch.to("Settings", "d"):
            over(name, is_there, "settings", "center")

    for name, is_there in (("Green", green), ("Blue", blue)):
        goes_to(name)
        shot = v.screen()
        v.picture(f"over-{name.lower()}")
        parts = shares_of_color(shot, 0, 0.3), shares_of_color(shot, 0.95, 1)
        it = windows_of(v).get(name, {})
        v.r.check(all(is_there(c) and max(c) > 130 for c in parts) and it.get("full"), f"{name} has the whole screen, down to where the bar was, and KWin says so: {parts}, {it}")
        over(name, is_there, "hold")
        over(name, is_there, "center")
        settings_over(name, is_there)
    couch.press("hold", 3)
    couch.choose("Home", "r", 3)
    couch.to("Hades", "l")
    couch.press("A", 14)
    v.r.check(the_games_life(v)[1], "the game is in front")
    over("Hades", game, "hold")
    over("Hades", game, "center")
    settings_over("Hades", game)
    v.r.check(the_games_life(v)[1], "and it is in front again")
    couch.press("center", 3)
    couch.press("X", 3)
    couch.choose("Quit game", "r", 6)
    to_the_desktop(v, couch)
    came = the_desktop_comes(v)
    wait(5)
    v.picture("over-09-desktop-again")
    after = {name: windows_of(v)[name]["frame"] for name in ("Green", "Blue")}
    v.r.check(all(abs(a - b) < 3 for name in sizes for a, b in zip(sizes[name][2:], after[name][2:])), f"the desktop is there, and both have the size from before: {after}, {came}")
    nothing_is_said(v)
    v.verdict()


def to_the_desktop(v: Edge, couch: Couch) -> None:
    couch.press("center", 2)
    if couch.choose("Desktop", "r", 2):
        couch.choose("Desktop", "r", 8)


def the_desktop_comes(v: Edge) -> str:
    """Waits up to a minute more until the console mode has given way to the desktop, and says how long that was, or what both have said when it doesn't come."""
    after = v.answer(f"for i in $(seq 0 60); do [ -z \"$({THE_CONSOLE})\" ] && [ -n \"$({THE_DESKTOP})\" ] && echo $i && break; sleep 1; done", 120)
    return f"{after} s after the first 8" if after else "not within a minute:\n" + v.answer("journalctl --user -b --no-pager -o short-monotonic -u tgos-console-mode -u tgos-console -u plasma-plasmashell | tail -40")


def the_console_mode_falls(v: Edge, couch: Couch) -> None:
    """It crashes, and then it hangs, with a program open: each time the desktop comes back by itself, and the program is still there. Then a desktop that can't start: the console mode stays and says so."""
    v.answer("systemd-run --user -q --collect --unit=app-lab-editor python3 $HOME/lab-console/game.py lab-editor small")
    for what, how, seconds in (("crashes", "KILL", 10), ("hangs", "STOP", 35)):
        v.answer("systemd-run --user -q --wait --collect tgos-console")
        wait(12)
        me = v.answer(THE_CONSOLE)
        v.r.check(bool(me) and not v.answer(THE_DESKTOP), f"the console mode is open, before it {what}")
        v.answer(f"kill -{how} {me or 0}")
        wait(seconds)
        v.picture(f"place-04-after-it-{what}")
        v.r.check(not v.answer(THE_CONSOLE) and len(v.answer(THE_DESKTOP).split()) == 1, f"the console mode {what}, and the desktop is there by itself")
        v.r.check(v.answer("systemctl --user is-active app-lab-editor || true") == "active", "with the program that was open")
    v.answer("systemd-run --user -q --wait --collect tgos-console")
    wait(12)
    v.answer("mkdir -p ~/.config/systemd/user/plasma-plasmashell.service.d; printf '[Service]\\nExecStart=\\nExecStart=/usr/bin/false\\n' > ~/.config/systemd/user/plasma-plasmashell.service.d/lab.conf; systemctl --user daemon-reload")
    to_the_desktop(v, couch)
    wait(12)
    v.picture("place-04-no-desktop")
    v.r.check(couch.at() == "Stay here" and bool(v.answer(THE_CONSOLE)), f"a desktop that can't start: the console mode stays, and says so: {couch.at()!r}")
    v.answer("rm -r ~/.config/systemd/user/plasma-plasmashell.service.d; systemctl --user daemon-reload")
    couch.choose("Try again", "r", 12)
    v.r.check(not v.answer(THE_CONSOLE) and bool(v.answer(THE_DESKTOP)), "Try again: the desktop is there")
    v.answer("systemctl --user stop app-lab-editor")


def the_ways_to_turn_it_off(v: Edge, couch: Couch, hardware: str) -> None:
    """Restart and Turn off with the controller alone, while a program on the desktop does not close: KWin asks about that in a notice for a mouse, and the console mode has to put the question on the TV.
    Before that with an X11 window open, as Steam and most games have: KWin asks none of those to close, so nothing may hold the PC up."""
    couch.plug_in()
    old = v.answer(BOOT_ID)
    v.answer("systemd-run --user -q --collect --unit=app-steam-app400-9 -E QT_QPA_PLATFORM=xcb python3 $HOME/lab-console/game.py steam_app_400 small")
    wait(8)
    couch.press("center", 3)
    v.picture("console-24-a-game-from-the-desktop")
    v.r.check("Portal" in (seen := couch.names()) and "Keep playing" in seen, f"a game that was opened on the desktop is in the menu: {seen[-14:]}")
    if couch.to("Power", "d") and couch.press("A", 2) is None and couch.choose("Restart", "r", 6):
        v.r.check(v.ssh("pgrep -u $USER -x kwin_wayland", 20)[0] != 0, "Restart with a game in an X11 window: the session has ended at once")
        v.another_start(old)
        log_in(v)
        a_console_after_signing_in(v)
        couch.plug_in()
    old = v.answer(BOOT_ID)
    v.answer("systemd-run --user -q --collect --unit=app-lab-editor python3 $HOME/lab-console/game.py lab-editor small stubborn")
    wait(8)
    couch.press("center", 3)
    for way, name, icon in (("Restart", "Restart anyway", "25"), ("Turn off", "Turn off anyway", "26")):
        if not (couch.to("Power", "d") and couch.press("A", 2) is None and couch.choose(way, "r", 16)):
            return
        v.picture(f"console-{icon}-{way.split()[0].lower()}")
        v.r.check(name in couch.names() and v.answer(BOOT_ID) == old, f"{way}: a program does not close, and the console mode says so: {couch.names()[-4:]}")
        if way == "Restart":
            couch.press("center", 2)
            v.r.check(name in couch.names(), f"the center button leaves the question there: {couch.names()[-4:]}")
            v.answer("systemd-run --user -q --collect --unit=app-lab-question python3 $HOME/lab-console/game.py lab-editor small")
            wait(6)
            couch.press("center", 3)
            v.picture("console-25-restart-again")
            v.r.check(couch.at() == "Go back", f"and brings it back when another window lies over it: {couch.at()!r}")
            v.answer("systemctl --user stop app-lab-question")
            couch.choose("Go back", "l", 4)
            v.r.check(bool(v.answer(THE_CONSOLE)) and v.answer("systemctl --user is-active app-lab-editor || true") == "active", "Go back: the PC stays on, with the program")
            couch.press("center", 3)
    nothing_is_said(v)
    couch.choose("Turn off anyway", "r", 5)
    for _ in range(40):
        if not v.running():
            break
        wait(3)
    v.r.check(not v.running(), "Turn off anyway: the PC is off")
    v.start(hardware)


def the_settings_of_the_console_mode(v: Edge, couch: Couch, has_wifi: bool) -> None:
    couch.choose("Settings", "r", 4)
    pages = ("Wi-Fi", "Bluetooth", "Sound", "TV and picture", "Updates", "Security", "Console mode")
    for i, name in enumerate(pages):
        wait(6 if name in ("Updates", "Security") else 3)
        v.picture(f"console-11-settings-{i + 1}")
        v.r.check(couch.at() == name, f"the page {name}: " + ", ".join(couch.names()[-8:]))
        couch.press("d", 1)
    couch.press("u u u u u u u", 3)
    if has_wifi:
        for password, good in (("1234567890", False), (PASSWORD, True)):
            couch.press("r", 2)
            if not couch.choose("Lab Wi-Fi", "d", 2):
                break
            for letter in password:
                keys(v, 0.05, letter)
            v.picture(f"console-12-password-{'right' if good else 'wrong'}")
            keys(v, 0.05, "ret")
            wait(4)
            v.picture(f"console-13-connecting-{'right' if good else 'wrong'}")
            wait(30)
            v.picture(f"console-14-after-the-{'right' if good else 'wrong'}-password")
            state = v.answer("nmcli -t -f NAME,DEVICE connection show | grep 'Lab Wi-Fi' || true")
            v.r.check(state == ("Lab Wi-Fi:wlan0" if good else ""), f"the {'right' if good else 'wrong'} password: {state or 'no such network is kept'}")
            v.r.check(v.answer(THE_CONSOLE) != "" and couch.at().startswith("Lab Wi-Fi"), f"the console mode is in front, and no window of the desktop asks for anything: {couch.at()!r}")
            couch.press("B", 1)
    now = THE_SCREEN + " -o | sed 's/\\x1b\\[[0-9;]*m//g' | grep -oE '[0-9]+x[0-9]+@[0-9.]+\\*' | head -1"
    couch.to("TV and picture", "d")
    wait(2)
    size = v.answer(now)
    has = v.answer(THE_SCREEN + " -o | sed 's/\\x1b\\[[0-9;]*m//g' | grep -oE '[0-9]+x[0-9]+@' | sort -u").split()
    small_one = min((x[:-1] for x in has if int(x[:-1].split("x")[1]) >= 720), key=lambda x: [int(n) for n in x.split("x")], default="none")         # the last one that the page offers. The made-up screen of a VM does not have every size
    for kept in (False, True):
        couch.press("r", 1.5)
        if not (couch.choose("Resolution", "u", 2) and couch.choose(small_one.replace("x", " × "), "d", 5)):
            couch.press("B B", 2)
            break
        v.picture(f"console-15-can-you-see-this-{'kept' if kept else 'left alone'}".replace(" ", "-"))
        small = v.answer(now)
        v.r.check(small.startswith(small_one), f"the picture is {small_one}: {small}")
        if kept:
            couch.choose("Keep it", "r", 3)
        wait(18)
        after = v.answer(now)
        v.r.check(after.startswith(small_one) if kept else after == size, f"{'it was confirmed and stays' if kept else 'nobody answered, and the old one is back'}: {after}")
        couch.press("B", 1)
    v.answer(f"{THE_SCREEN} output.1.mode.{size.rstrip('*').split('@')[0]}@60 >/dev/null 2>&1 || true")
    wait(4)
    couch.to("Console mode", "d")
    couch.press("r", 2)
    couch.choose("Start in console mode after signing in", "u", 3)
    v.picture("console-16-after-signing-in")
    v.r.check(any(x[1].startswith("Start in console mode") and x[3] for x in couch.sees()), "the switch is on")
    couch.press("B B", 2)


# --- the release criteria --------------------------------------------------------------------------------------------------------------

@case("", 60)
def fifty_starts(v: Edge):
    for n in range(1, max(v.rounds, 50) + 1):
        v.restart()
        code, failed = v.ssh("systemctl --failed --no-legend --plain | cut -d' ' -f1 | tr '\\n' ' '")
        rc = v.ssh("sudo tgos status >/dev/null")[0]
        v.r.check(rc == MET_IN_A_VM and code == 0 and not failed and v.names().split(" | ")[0] == "*older", f"start {n}: tgos status exit {rc}, failed units: {failed or ('none' if code == 0 else 'no answer')}")


@case("", 60)
def ten_updates_and_ways_back(v: Edge):
    v.serve("good")
    for n in range(1, max(v.rounds, 10) + 1):
        v.r.say(v.out("sudo bootc upgrade 2>&1 | tail -1", 1800))
        v.restart()
        v.runs("good", f"cycle {n}: updated")
        v.r.say(v.out("printf 'y\\ny\\n' | sudo timeout 300 ujust tgos-updates back 2>&1 | tail -2"))
        v.restart()
        v.runs("older", f"cycle {n}: back")


def the_desktop_stays_open(v: Edge) -> dict:
    """The desktop opens by itself and stays open. The result: what `hour_without_a_restart` compares with."""
    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf")
    v.restart()
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u tgos -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the desktop is open")
    v.r.say("at the start: " + v.out(GROWS))
    return {"boot": v.out(BOOT_ID), "hours": 0}


SHORT = "~/lab-short"
GAME_UNIT = "app-steam-app236390-4711.scope"
APPS = "/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service/app.slice"
IN_A_SCOPE = "(setsid systemd-run --user --quiet --scope --slice=app.slice --unit={0} {1} >" + SHORT + "/{2}.txt 2>&1 </dev/null &)"
# Settings as they were until 0.1.10, for a comparison in the same VM.
UNTIL_0110 = ("systemctl --user mask tgos-game-memory.service; mkdir -p ~/.config/systemd/user/app-steam-.scope.d; "
             "printf '[Scope]\nOOMPolicy=stop\n' >~/.config/systemd/user/app-steam-.scope.d/99-lab.conf")
AS_SHIPPED = "systemctl --user unmask tgos-game-memory.service; rm -f ~/.config/systemd/user/app-steam-.scope.d/99-lab.conf"
SHORTAGES = {"until-0.1.10": UNTIL_0110, "shipped": AS_SHIPPED}


def compiled(name: str) -> bytes:
    """A program of bench/memshort, made here, so that the VM needs no compiler."""
    with tempfile.TemporaryDirectory() as folder:
        run("gcc", "-O2", "-s", "-static", "-o", f"{folder}/{name}", REPO / f"bench/memshort/{name}.c", check=True)
        return Path(folder, name).read_bytes()


def put(v: Edge, name: str, content: bytes) -> None:
    """A file of the lab for ~/lab-short in the VM."""
    packed = base64.b64encode(gzip.compress(content)).decode()
    v.out(f"mkdir -p {SHORT}; rm -f {SHORT}/{name} {SHORT}/{name}.b64")
    for i in range(0, len(packed), 90_000):
        v.out(f"echo {packed[i:i + 90_000]} >>{SHORT}/{name}.b64")
    v.out(f"base64 -di {SHORT}/{name}.b64 | gzip -d >{SHORT}/{name}; rm {SHORT}/{name}.b64; chmod 755 {SHORT}/{name}")


SCORE = "choom -n 200 -- "                      # what every program of a person has on a PC; a command over ssh has 0


DESKTOP = "pgrep -u tgos -x plasmashell; pgrep -u tgos -x kwin_wayland; systemctl show -P NRestarts plasmalogin"
ENDED_BY = ("sudo journalctl -b -k --no-pager -o cat | grep -oE '[A-Za-z ]+: Killed process [0-9]+ \\([^)]*\\)'; sudo journalctl -b --no-pager -o cat -u systemd-oomd | grep '^Marked ' | cut -c1-300")


UNTIL_THE_DESKTOP = "for i in $(seq 180); do pgrep -u tgos -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1"


WHO_HOLDS_FILES = ("echo the largest groups by the files that they read, in MiB:; cd /sys/fs/cgroup; for g in $(find . -name memory.stat); do awk -v g=${g%/memory.stat} '/^(file|shmem) / {v[$1] = int($2 / 1048576)} "
                   "END {if (v[\"file\"] > 60) print v[\"file\"], \"(shared \" v[\"shmem\"] \")\", g}' $g 2>/dev/null; done | sort -rn | head -14; echo the programs that read most from the disk, in MiB:; "
                   "sudo sh -c 'for p in /proc/[0-9]*; do echo $(awk \"/^read_bytes/ {print int(\\$2 / 1048576)}\" $p/io 2>/dev/null) $(tr \"\\0\" \" \" <$p/cmdline | cut -c1-120); done' 2>/dev/null | sort -rn | head -8; "
                   "journalctl -b --no-pager -o cat | grep -E '[0-9.]+G memory peak|[3-9][0-9][0-9][.0-9]*M memory peak' | cut -c1-200 | tail -n 8; df -m --output=target,used /run /tmp /dev/shm | xargs")


def shortage(v: Edge, what: str, again: bool) -> dict:
    """One shortage, right after a start with an open desktop: a game's stand-in in the group that Steam gives a game, a browser's in its own, and then a program that keeps a journal in memory.
    With `again` it is the second start of the game: its files are in the memory and count for the group of the first start, which is gone.
    All the while the window in front changes every three seconds: KDE gives it a larger share of the processor, and systemd then writes all settings of the unit again."""
    v.ssh(UNTIL_THE_DESKTOP)
    v.out(f"sleep 25; rm -f {SHORT}/*.txt; total=$(awk '/^MemTotal/ {{print int($2 / 102400)}}' /proc/meminfo); [ -s {SHORT}/game.bin ] || head -c $((total * 5))M /dev/urandom >{SHORT}/game.bin; sync; "
          + (f"systemd-run --user --quiet --scope --slice=app.slice --unit=app-steam-app236390-1.scope cat {SHORT}/game.bin >/dev/null; " if again else "")
          + IN_A_SCOPE.format(GAME_UNIT, f"{SCORE}env BUSY_MS=5 {SHORT}/frames game 60 900 $((total * 3)) $((total * 3)) $((total * 4)) {SHORT}/game.bin", "game") + "; "
          + IN_A_SCOPE.format("app-org.example.Browser-1.scope", f"{SCORE}{SHORT}/frames browser 10 900 $((total * 2)) $((total * 3)) $((total * 5)) -", "browser") + "; "
          f"sudo systemd-run --quiet --collect --unit=lab-probe --uid=tgos -p LimitMEMLOCK=infinity -E DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$(id -u)/bus bash -c 'exec python3 $HOME/lab-short/probe.py 900 >$HOME/lab-short/probe.txt 2>&1'; "
          f"for i in $(seq 90); do [ \"$(cat {SHORT}/*.txt | grep -c ready)\" = 3 ] && break; sleep 1; done; sleep 5")
    before = v.out(DESKTOP)
    v.r.say(f"{what}: " + v.out(f"systemctl --user show {GAME_UNIT} app-org.example.Browser-1.scope tgos-game-memory.service -p Id -p ActiveState -p OOMPolicy | xargs; "
                                  f"for u in {GAME_UNIT} app-org.example.Browser-1.scope; do cat {APPS}/$u/memory.high {APPS}/$u/memory.swap.max; done | xargs; free -m | tail -2 | xargs"))
    v.r.say(f"{what}: " + v.answer(WHO_HOLDS_FILES))
    files = v.out(f"awk '/^file_mapped / {{print int($2 / 1048576)}}' {APPS}/{GAME_UNIT}/memory.stat; stat -c %s {SHORT}/game.bin | awk '{{print int($1 / 1048576)}}'").split()
    scores = v.out(f"for p in $(head -n 1 {APPS}/{GAME_UNIT}/cgroup.procs) $(head -n 1 {APPS}/app-org.example.Browser-1.scope/cgroup.procs) $(pgrep -u tgos -x kwin_wayland | head -n 1) "
                   "$(pgrep -u tgos -x plasmashell); do cat /proc/$p/oom_score_adj; done | xargs echo scores:")
    v.out(f"(setsid bash -c 'for i in $(seq 999); do systemctl --user set-property --runtime {GAME_UNIT} CPUWeight=$((200 + i)); sleep 3; done' lab-window >/dev/null 2>&1 </dev/null &)")
    said = v.out(IN_A_SCOPE.format("app-org.example.Hog-1.scope", f"{SCORE}python3 {SHORT}/journal_hog.py 220", "hog") + "; sleep 3; most=0; n=0; for i in $(seq 900); do [ 1 ]; n=$((n + 1)); "
                 f"set -- $(awk '/^(MemAvailable|SwapFree):/ {{printf \"%d \", $2 / 1024}}' /proc/meminfo) $(($(cat {APPS}/{GAME_UNIT}/memory.swap.current) >> 20)); {{ [ $((n % 10)) = 1 ] || [ $2 -lt 700 ]; }} && echo \"$(cut -d' ' -f1 /proc/uptime) free $1 swap $2 game $3\"; "
                 "[ \"$3\" -gt $most ] && most=$3; systemctl --user is-active -q app-org.example.Hog-1.scope || break; sleep 0.5; done; echo \"end $(cut -d' ' -f1 /proc/uptime) most $most\"", 2400)
    v.r.say(v.out("systemctl --user show tgos-game-memory.service -p ActiveState -p CPUUsageNSec -p MemoryPeak -p ExecMainStartTimestampMonotonic | xargs; cut -d' ' -f1 /proc/uptime; ls -d " + APPS + "/*/ | wc -l"))
    now = v.out(f"pkill -f [l]ab-window; sleep 0.5; systemctl --user set-property --runtime {GAME_UNIT} CPUWeight=1234; sleep 1; systemctl --user show -P CPUWeight {GAME_UNIT}; cat {APPS}/{GAME_UNIT}/memory.swap.max").split()
    alive = v.out(f"sleep 5; for u in {GAME_UNIT} app-org.example.Browser-1.scope app-org.example.Hog-1.scope; do systemctl --user is-active $u; done").split()
    v.out(f"pkill -TERM -x frames; sudo systemctl kill -s TERM lab-probe; for i in $(seq 60); do pgrep -x frames >/dev/null || systemctl is-active -q lab-probe || break; sleep 1; done; sleep 2")
    texts = v.out(f"tail -n +1 {SHORT}/*.txt | cut -c1-900 | tail -400")
    r = {d.pop("name"): d for d in (json.loads(line) for line in texts.splitlines() if line.startswith("{"))}
    v.out("systemctl --user kill -s KILL app-org.example.Hog-1.scope || true")
    r |= {"alive": dict(zip(("game", "browser", "hog"), alive)), "same_desktop": v.out(DESKTOP) == before and len(before.split()) > 2, "last": said.splitlines()[-1] if said else ""}
    r["ended_by"] = v.out(ENDED_BY)
    r |= {"scores": scores.removeprefix("scores: "), "weight_and_swap_max": now, "most": int((re.findall(r"most (\d+)$", said) or [-1])[0]),
          "swap_left": min([int(x) for x in re.findall(r" swap (\d+) ", said)][-3:] or [0]), "files": files}                          # the last look can come after the end
    v.r.say(f"{what}: {json.dumps(r)}\n{said}\n{texts}")
    return r


def judge_shortage(v: Edge, name: str, what: str, r: dict, again: bool) -> bool | None:
    """The comparison with the old settings is only worth something when the memory ran out there and the game went into the swap. With the new ones: was the program ended at its limit?"""
    lines = r["ended_by"].splitlines()
    if again:
        v.r.check(len(r["files"]) == 2 and int(r["files"][0]) * 10 < int(r["files"][1]), f"{what}: the game's files count for the group of its first start ({' of '.join(r['files'])} MiB for its own)")
    elif name == "shipped":
        v.r.check(len(r["files"]) == 2 and int(r["files"][0]) * 10 > int(r["files"][1]) * 9, f"{what}: the game has its files in the memory ({' of '.join(r['files'])} MiB)")
    ended = any(re.search(r"\(python3\)|Hog-1", x) for x in lines) and r["alive"].get("hog") == "failed"                          # what systemd calls a group in which the kernel ended a program
    if name == "until-0.1.10":
        v.r.check(ended and r["most"] > 100, f"{what}: the memory ran out, and {r['most']} MiB of the game went into the swap ({r['ended_by'] or 'nobody was ended'})")
        return None
    frame, lost = r.get("game", {}).get("longest_ms"), r.get("game", {}).get("lost_s")
    v.r.check(ended and all(re.search(r"\(python3\)|Hog-1", x) for x in lines), f"{what}: the kernel ended the program that took the memory, and only that ({r['ended_by'] or 'nobody'})")
    at_its_limit, late = "Memory cgroup out of memory: Killed process" in r["ended_by"], r["swap_left"] < 1000
    # The limit is what is left, so both can come to their end in the same moment, and then the kernel can be first (E-562, once). In the first moment in which it takes memory back it sometimes ends a program with most of the swap free (E-561).
    limited = "no more" in v.out("journalctl --user -b -o cat -u tgos-game-memory.service | grep -F Hog-1.scope | tail -n 1")
    v.r.check(late and (at_its_limit or limited) or not at_its_limit and r["swap_left"] > 3000,
              f"{what}: it was ended at a limit of its own when the swap was nearly full, or with such a limit in the moment in which nothing was left, or at the start of the shortage ({r['ended_by'] or 'nobody'}, "
              f"{'with' if limited else 'without'} a limit, {r['swap_left']} MiB of the swap free)")
    v.r.check(0 <= r["most"] <= 100, f"{what}: at most 100 MiB of the game went into the swap, although systemd wrote its settings again every three seconds ({r['most']} MiB)")
    v.r.check(r["weight_and_swap_max"] == ["1234", "0"], f"{what}: a second after such a change the setting is there again ({r['weight_and_swap_max']})")
    v.r.check(frame is not None and frame < 500 and lost < 1.5, f"{what}: the longest frame of the game took {frame} ms, and it lost {lost} s in all")                                  # with the old settings 1.6 to 29 s
    window = r.get("kwin", {}).get("longest_ms")
    v.r.check(window is not None and window < 1000, f"{what}: the window manager answered within {window} ms")
    v.r.check(r["scores"] == "100 200 100 100", f"{what}: the game, the window manager and the panel are not the kernel's first choice (scores of game, browser, KWin, plasmashell: {r['scores']})")
    v.r.check(r["alive"].get("game") == r["alive"].get("browser") == "active", f"{what}: the game and the browser did not end ({r['alive']})")
    v.r.check(r["same_desktop"], f"{what}: the desktop is the same as before")
    the_unit_ends(v, what)
    return at_its_limit and late


def the_unit_ends(v: Edge, what: str) -> None:
    left = v.out(f"for i in $(seq 25); do case $(systemctl --user is-active tgos-game-memory.service) in active|deactivating) sleep 1;; *) break;; esac; done; systemctl --user show -P ActiveState -P Result tgos-game-memory.service | xargs; "
                 f"grep -L max {APPS}/*/memory.high {APPS}/app-*/memory.max {APPS}/*/memory.swap.max 2>/dev/null; journalctl --user -b -o cat -u tgos-game-memory.service | tail -12")
    v.r.say(f"{what}: {left}")
    v.r.check(left.startswith("inactive success\n") and "/memory." not in left and "a game runs" in left, f"{what}: the unit ran, some seconds after the last game it has ended, and no app has a limit")
    faults = v.out("journalctl --user -b -o cat -u tgos-game-memory.service | grep -cE 'Traceback|Failed with result|is not kept out|gets no limit'").split()
    v.r.check(faults[:1] == ["0"], f"{what}: the unit has not failed in between ({faults})")


def a_big_app_was_there_first(v: Edge) -> None:
    """An app has most of the memory before the game starts, and does nothing with it. The game needs more than what is left: the app has to give up memory, not the game, and nobody may be ended.
    Then the PC sleeps and wakes with this game open: for the sleep the game may go into the swap, and afterward it stays out of it again."""
    big, share = "app-org.example.Big-1.scope", "$(awk '/^MemTotal/ {{print int($2 / 1024 * {0})}}' /proc/meminfo)"
    v.ssh(UNTIL_THE_DESKTOP)
    v.out(f"rm -f {SHORT}/*.txt; " + IN_A_SCOPE.format(big, f"{SCORE}{SHORT}/frames big 10 900 100 100 {share.format(0.6)} -", "big")
          + f"; for i in $(seq 200); do grep -q ready {SHORT}/big.txt && break; sleep 1; done", 400)
    v.r.say(v.out("free -m | xargs"))
    before = v.out(DESKTOP)
    v.out(IN_A_SCOPE.format(GAME_UNIT, f"{SCORE}env BUSY_MS=5 {SHORT}/frames game 60 900 {share.format(0.08)} {share.format(0.12)} {share.format(0.1)} -", "game") + "; sleep 60", 400)
    now = v.out(f"for u in {GAME_UNIT} {big}; do for f in current high swap.max swap.current; do echo $f $(cat {APPS}/$u/memory.$f); done; done | xargs echo memory:; free -m | xargs")
    v.r.say(now)
    v.r.check("swap.max 0 swap.current 0 " in now, "nothing of the game went into the swap")
    slept = v.sleep(20)
    woke = v.out(f"sleep 5; echo now $(cat {APPS}/{GAME_UNIT}/memory.swap.max); sudo journalctl -b -o cat --no-pager -u systemd-suspend.service | tail -8")
    v.r.check(slept and woke.startswith("now 0\n") and f"for the sleep, {GAME_UNIT} may go into the swap" in woke, f"for the sleep the game may go into the swap, and after it no more: {woke}")
    alive = v.out(f"sleep 1; for u in {GAME_UNIT} {big}; do systemctl --user is-active $u; done").split()
    v.out("pkill -TERM -x frames; for i in $(seq 60); do pgrep -x frames >/dev/null || break; sleep 1; done")
    v.r.say(v.out(f"grep -h '^[{{l]' {SHORT}/*.txt | tail -40"))
    v.r.check(alive[:2] == ["active", "active"], "an app that had most of the memory before the game started goes on, and so does the game")
    ended = v.out(ENDED_BY)
    v.r.check(not ended and v.out(DESKTOP) == before and len(before.split()) > 2, f"nobody was ended, and the desktop is the same as before ({ended or 'nobody'})")
    the_unit_ends(v, "after that game")


def an_app_that_fits_beside_a_full_swap(v: Edge) -> None:
    """The swap is full of what an idle app left there, a game plays, and another app takes three quarters of what is left. That fits: the app gets a limit on the way, but that has to leave it the rest."""
    idle, late, share = "app-org.example.Idle-1.scope", "app-org.example.Late-1.scope", "$(awk '/^MemTotal/ {{print int($2 / 1024 * {0})}}' /proc/meminfo)"
    v.ssh(UNTIL_THE_DESKTOP)
    v.out(f"sleep 25; rm -f {SHORT}/*.txt; " + IN_A_SCOPE.format(idle, f"{SCORE}{SHORT}/frames idle 1 1800 0 0 {share.format(0.52)} -", "idle") + f"; for i in $(seq 200); do grep -q ready {SHORT}/idle.txt && break; sleep 1; done; "
          f"for i in $(seq 900); do [ $(awk '/^Swap(Total|Free):/ {{v[$1] = $2}} END {{print int(v[\"SwapFree:\"] * 100 / v[\"SwapTotal:\"])}}' /proc/meminfo) -lt 6 ] && break; echo 20M >{APPS}/{idle}/memory.reclaim || sleep 0.1; done 2>/dev/null", 900)
    before = v.out(DESKTOP)
    v.out(IN_A_SCOPE.format(GAME_UNIT, f"{SCORE}env BUSY_MS=5 {SHORT}/frames game 60 1800 {share.format(0.1)} {share.format(0.15)} {share.format(0.08)} {SHORT}/game.bin", "game")
          + f"; for i in $(seq 200); do grep -q ready {SHORT}/game.txt && break; sleep 1; done; sleep 20; free -m | xargs", 600)
    left = v.out("awk '/^MemAvailable/ {print int($2 / 1024)}' /proc/meminfo")
    v.out(IN_A_SCOPE.format(late, f"{SCORE}{SHORT}/frames late 10 1800 100 100 {max(int(left) * 3 // 4 - 200, 1)} -", "late") + f"; for i in $(seq 200); do grep -q ready {SHORT}/late.txt && break; sleep 1; done; sleep 30", 400)
    now = v.out(f"awk '/^(MemAvailable|SwapTotal|SwapFree):/ {{print int($2 / 1024)}}' /proc/meminfo | xargs echo left:; cat {APPS}/{late}/memory.current {APPS}/{late}/memory.max | xargs echo late:; journalctl --user -b -o cat -u tgos-game-memory.service | grep '^{late}'")
    v.r.say(f"beside a full swap: {left} MiB were left, then {now}")
    available, total, free = [int(x) for x in re.findall(r"\d+", now.splitlines()[0])]
    v.r.check(free * 10 < total and available < int(left) // 2, f"the swap was nearly full, and the app took most of the memory that was left ({free} of {total} MiB of the swap free; {left} MiB left before, {available} after)")
    v.r.check(f"{late} has grown by" in now, "beside a full swap: the app had a limit on the way")
    alive = v.out(f"for u in {idle} {GAME_UNIT} {late}; do systemctl --user is-active $u; done").split()
    ended = v.out(ENDED_BY)
    v.r.check(alive == ["active"] * 3 and not ended, f"an app that fits beside a full swap goes on, like all others ({alive}, {ended or 'nobody'} was ended)")
    v.r.check(v.out(DESKTOP) == before and len(before.split()) > 2, "beside a full swap: the desktop is the same as before")
    v.out(f"systemctl --user kill -s TERM {GAME_UNIT}")
    the_unit_ends(v, "after the full swap")                      # the app that had a limit still runs, so one that is left behind would show
    v.out("pkill -TERM -x frames; for i in $(seq 60); do pgrep -x frames >/dev/null || break; sleep 1; done")
    v.r.say(v.out(f"grep -h '^[{{l]' {SHORT}/*.txt | tail -40"))


def steam_goes_on_without_a_helper(v: Edge) -> None:
    """The kernel ends one process of a group because the group has no memory left. A game that Steam started and Steam itself go on without it, and any other app ends as a whole, which is what KDE's notice needs (KI-327, D-282)."""
    helper = "bash -c 'tail /dev/zero & wait; echo the helper is gone; exec sleep 900'"
    units = {"app-steam-app1-1.scope": "active success continue", "app-steam@lab.service": "active success continue", "app-org.example.Other-1.scope": "failed oom-kill stop"}
    v.out(f"rm -f {SHORT}/*.txt")
    for unit in units:
        limits = "-p MemoryMax=200M -p MemorySwapMax=0"
        v.out(f"systemd-run --user --quiet --slice=app.slice --unit={unit} {limits} {helper}" if unit.endswith(".service") else IN_A_SCOPE.format(unit, f"{limits} {helper}", unit.split("-")[1]))
    got = v.out("sleep 20; for u in " + " ".join(units) + "; do echo $u $(systemctl --user show -P ActiveState $u) $(systemctl --user show -P Result $u) $(systemctl --user show -P OOMPolicy $u); done").splitlines()
    ended = v.out(ENDED_BY).splitlines()
    v.r.check(got == [f"{unit} {want}" for unit, want in units.items()] and len(ended) == 3 and all("(tail)" in line for line in ended),
              f"Steam and a game go on when the kernel has ended one of their processes, and another app ends as a whole ({got}, {ended})")
    v.out("systemctl --user stop " + " ".join(units) + "; systemctl --user reset-failed")


@case("12.3 KI-325", 80, p0=True)
def a_program_takes_all_the_memory(v: Edge):
    """E-560 again, on a PC with 12 GB: a game plays, and a script keeps a journal in memory, 220 MiB more each second. With this version's settings and with those until 0.1.10, --rounds times in turns,
    every other time at the second start of the game. Then two shortages in which everything fits and nobody may be ended, and an app that has too little memory for all of its processes."""
    conf = v.dir / "vm.conf"
    was = conf.read_text()
    v.off()
    try:
        conf.write_text(re.sub(r"(?m)^MEM=.*$", "MEM=12288", was))
        v.start()
        put(v, "frames", compiled("frames"))
        for name in ("journal_hog.py", "probe.py"):
            put(v, name, (REPO / "bench/memshort" / name).read_bytes())
        v.out("systemctl --user mask app-steam@autostart.service")         # the real Steam starts with the desktop once the welcome window is done, and sets itself up: 1.5 GB read beside the stand-ins, in some rounds only
        the_desktop_stays_open(v)
        at_the_limit = []
        for n in range(1, v.rounds + 1):
            for name, settings in SHORTAGES.items():
                v.out(settings)
                v.restart()
                again = n % 2 == 0
                at_the_limit.append(judge_shortage(v, name, f"round {n}, {name}", shortage(v, f"round {n}, {name}", again), again))
        early = at_the_limit.count(False)
        second = [x for x in at_the_limit if x is not None][1::2]
        v.r.check(True in at_the_limit and early <= max(v.rounds // 3, 1) and second.count(True) * 2 >= len(second),                                                                  # 1 of 9 until now (E-562)
                  f"the limit ended the program in {at_the_limit.count(True)} of {v.rounds} rounds and in {second.count(True)} of {len(second)} second starts, and at most one in three ended in another way ({early})")
        v.restart()
        an_app_that_fits_beside_a_full_swap(v)
        v.restart()
        a_big_app_was_there_first(v)
        v.restart()
        steam_goes_on_without_a_helper(v)
        v.out(f"rm -r {SHORT}; systemctl --user unmask app-steam@autostart.service")
        v.verdict()
        v.off()
    finally:
        conf.write_text(was)
    v.start()


@case("KI-560", 45)
def a_pc_at_work_stays_awake(v: Edge):
    """Plasma's own sleep (D-475), after 3 minutes without input in place of 15, with a game's stand-in open that does nothing. Without TGOS's program the PC goes to sleep all the same, with it the PC stays
    awake, and when the game has ended it goes to sleep. The ten minutes that the program looks back belong to that end, with what the start of the PC had to do."""
    v.out("mkdir -p ~/.config; printf '[AC][SuspendAndShutdown]\nAutoSuspendAction=1\nAutoSuspendIdleTimeoutSec=180\n' >~/.config/powerdevilrc")
    the_desktop_stays_open(v)
    v.out(f"mkdir -p {SHORT}; systemctl --user stop tgos-stay-awake.service; " + IN_A_SCOPE.format(GAME_UNIT, "sleep 7200", "awake"))
    slept = v.falls_asleep(8)
    v.r.check(slept is not None, f"without the program the PC goes to sleep with a game open ({slept} minutes)")
    v.out("systemctl --user start tgos-stay-awake.service")
    slept = v.falls_asleep(8)
    now = v.out(f"systemctl --user is-active tgos-stay-awake.service {GAME_UNIT} | xargs; busctl --user get-property org.kde.Solid.PowerManagement.PolicyAgent /org/kde/Solid/PowerManagement/PolicyAgent "
                "org.kde.Solid.PowerManagement.PolicyAgent ActiveInhibitions")
    v.r.check(slept is None and now.startswith("active active\n") and '"TGOS"' in now, f"with it the PC stays awake for 8 minutes ({slept}), and Plasma's list says who asked for that:\n{now}")
    v.out(f"systemctl --user stop {GAME_UNIT}")
    slept = v.falls_asleep(25)
    v.r.check(slept is not None, f"when the game has ended the PC goes to sleep ({slept} minutes)")
    said = v.out("journalctl --user -b -o cat --no-pager -u tgos-stay-awake.service")
    v.r.check("doesn't go to sleep by itself for now: a game is open" in said and "may go to sleep by itself" in said and "Traceback" not in said, f"and the journal says so:\n{said}")
    v.out("rm ~/.config/powerdevilrc")


DESKTOP_PARTS = ("for u in plasma-kwin_wayland plasma-plasmashell plasma-kded6 plasma-powerdevil plasma-polkit-agent pipewire wireplumber dbus-broker; do "
                 "echo $u $(systemctl --user show -P MainPID $u) $(systemctl --user show -P NRestarts $u); done")


@case("KI-561", 35)
def a_long_shortage_ends_an_app_and_not_the_desktop(v: Edge):
    """Everything that a person has open stands still because the memory is short, first through an app beside a game that leaves room, then through the game itself. After its 20 seconds systemd-oomd chooses an app and
    no part of the desktop, and the desktop is the same as before (D-476). The base's SELinux policy refuses it the end of the app (KI-567), so the first round goes as on a PC: the app is ended, or the refusal is on record.
    In the next two SELinux writes down and refuses nothing, as after a repair of that policy: the one that fills the memory ends. What systemd-oomd watches is the image's, and so are its 20 seconds. The shortage is the
    lab's: a limit for the whole session, less than the stand-ins and the desktop use all the time, lower every 75 seconds until something ends. All of them standing still for 40 % of the time is enough here, in place
    of 80 %: a fast PC brings pages back from the swap quickly. A small app may be chosen first. In the last round tgos-game-memory is off. It lets go of a game that doesn't fit, but goes by the PC's memory for that and
    not by the lab's limit."""
    other = "app-org.example.Other-1.scope"
    session = "s=/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service; "
    the_desktop_stays_open(v)
    put(v, "frames", compiled("frames"))
    v.out("mkdir -p ~/.config/systemd/user/slice.d; printf '[Slice]\\nManagedOOMMemoryPressureLimit=40%%\\n' >~/.config/systemd/user/slice.d/99-lab.conf")          # for each slice that is watched
    watched = [re.sub(r".*/user@\d+\.service", "session", line) for line in
               v.out("systemctl --user daemon-reload; sleep 3; oomctl --no-pager | grep -A60 'Pressure Monitored' | grep -o 'Path: .*' | sed 's|^Path: ||'").splitlines()]
    v.r.check({"/system.slice", "session/app.slice"} <= set(watched) and all(re.match(r"/system\.slice$|session/app\.slice(/|$)", path) for path in watched),
              f"systemd-oomd watches the system's services and a person's apps, and no other part of the session ({watched})")
    marked = "sudo journalctl -b --no-pager -o cat -u systemd-oomd | grep '^Marked ' | sed 's|/user[^ ]*/||g' | cut -c1-200"
    refusals = ("{ sudo ausearch --input-logs -m avc -ts boot </dev/null 2>/dev/null; sudo journalctl -b --no-pager -o cat; } | grep -oE '^Failed to kill cgroup .*|denied .*comm=\"systemd-oomd\".*' | "
                "sed -E 's|/user[^ ]*/||g; s/ (pid|ino|dev)=[^ ]*//g' | sort | uniq -c")
    v.out("sudo systemctl service-log-level systemd-oomd.service debug")                             # it says only there that it could not end somebody
    for mode, who, unit in (("Enforcing", "an app", other), ("Permissive", "an app", other), ("Permissive", "the game", GAME_UNIT)):
        sizes = {GAME_UNIT: 400, other: 1200} if unit == other else {GAME_UNIT: 1200}
        if unit == GAME_UNIT:
            v.out("systemctl --user mask --now tgos-game-memory.service")
        now = v.out(f"sudo setenforce {mode}; getenforce")
        before, known = v.out(f"rm -f {SHORT}/*.txt; {DESKTOP_PARTS}"), len(v.out(marked).splitlines())
        for u, size in sizes.items():
            v.out(IN_A_SCOPE.format(u, f"{SCORE}{SHORT}/frames {u[:9]} 60 1800 {size} 100 100 -", u) + f"; for i in $(seq 90); do [ -e {SHORT}/{u}.txt ] && grep -q ready {SHORT}/{u}.txt && break; sleep 1; done")
        again = f"[ $({marked} | tail -n +{known + 1} | grep -c '^Marked {unit} ') -lt 3 ] || exit; " if mode == "Enforcing" else ""                  # chosen three times and still there: nobody ends it
        took = v.out(session + "for h in 1200 1000 800 600; do (sudo setsid bash -c \"echo ${h}M >$s/memory.high\" >/dev/null 2>&1 </dev/null &); "
                     f"for i in $(seq 75); do [ -d $s/app.slice/{unit} ] || {{ echo at ${{h}} MB; exit; }}; {again}sleep 1; done; done")
        still = v.out(session + "grep -H full $s/memory.pressure $s/*.slice/memory.pressure | sed 's|.*service/||'; echo max | sudo tee $s/memory.high >/dev/null")
        ended = v.out(marked).splitlines()[known:]
        lives = unit == GAME_UNIT or not any(GAME_UNIT in line for line in ended)
        goes_on = "" if unit == GAME_UNIT else ", and the game goes on"
        if mode == "Enforcing":
            refused = v.out(refusals)
            v.r.check(now == mode and any(line.startswith(f"Marked {unit} for killing") for line in ended) and lives and (bool(took) or re.search(rf"Failed to kill cgroup '{unit}', ignoring: Permission denied", refused) is not None),
                      f"SELinux as the image has it ({now}): systemd-oomd chooses {who} that fills the memory{goes_on}. {f'It ended {took}' if took else 'It lives on, for SELinux refused systemd-oomd'}:\n{refused or 'no refusal'}\n{ended}\n{still}")
        else:
            v.r.check(now == mode and bool(took) and bool(ended) and ended[-1].startswith(f"Marked {unit} for killing") and lives,
                      f"SELinux refuses nothing ({now}): {who} that fills the memory is ended{goes_on} ({took or 'no'}); systemd-oomd said: {ended}\n{still}")
        after = v.out(DESKTOP_PARTS)
        v.r.check(after == before and before.count(" 0 ") == 0 and len(before.splitlines()) == 8, f"{who} fills the memory: each part of the desktop is the same as before\n{before}\n{after if after != before else ''}")
        v.out("pkill -TERM -x frames; for i in $(seq 60); do pgrep -x frames >/dev/null || break; sleep 1; done; systemctl --user reset-failed")
    v.out(f"sudo setenforce Enforcing; sudo systemctl service-log-level systemd-oomd.service info; rm -r {SHORT} ~/.config/systemd/user/slice.d; systemctl --user unmask tgos-game-memory.service; systemctl --user daemon-reload")


def hour_without_a_restart(v: Edge, since: dict) -> None:
    since["hours"] += 1
    rc = v.ssh("sudo tgos status >/dev/null")[0]
    again = v.out(AGAIN)
    v.r.check(rc == MET_IN_A_VM and not again and v.out(BOOT_ID) == since["boot"],
              f"hour {since['hours']}: tgos status exit {rc}; {v.out(GROWS)}" + (f"; started again and again: {again}" if again else ""))


def after_the_days(v: Edge) -> None:
    v.r.check(v.ssh("pgrep -u tgos -x plasmashell >/dev/null")[0] == 0, "the desktop is still open")
    v.restart()
    v.runs("older", "an ordinary start after it")


GROWS = ("awk '/^(MemAvailable|Slab):/ {printf \"%s %d MB; \", $1, $2 / 1024}' /proc/meminfo; echo \"open files: $(cut -f1 /proc/sys/fs/file-nr); "
         "processes: $(ls -d /proc/[0-9]* | wc -l); plasmashell: $(ps -o rss= -C plasmashell | head -1) kB; $(journalctl --disk-usage); "
         "failed: $(systemctl --failed --plain --no-legend | wc -l)\"")


# The hardware that the settings of D-550 and D-552 look for, as far as a VM can have it. From each start on, before anybody can sign in, and with the PC's own udev and kernel:
# - an NVMe disk behind a port of its own, and a Gigabyte B550 board in the firmware's own list (BOARD; the maker of the PC is still QEMU there);
# - the same disk a second time with the numbers of a Wi-Fi card by Broadcom, and a USB mouse with those of an adapter with MT7612U: only files over the kernel's, so udev loads a driver, and the driver finds no such card;
# - a Radeon RX 9070 XT in the list of PCI devices, for programs that read the list.
# The real list comes back with `sudo systemctl stop lab-hardware.service`.
HARDWARE = """[Unit]
After=local-fs.target systemd-udev-trigger.service
Before=systemd-user-sessions.service
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/bin/bash /var/lib/lab-hardware.sh
ExecStop=/bin/umount /sys/bus/pci/devices
[Install]
WantedBy=multi-user.target
"""
HARDWARE_SCRIPT = r"""udevadm settle -t 60; mkdir -p /run/lab-pci/0000:99:00.0 /run/lab-files
for d in /sys/bus/pci/devices/*; do ln -s "$(readlink -f "$d")" /run/lab-pci/; done
for x in vendor:0x1002 device:0x7550 class:0x030000; do echo "${x#*:}" >"/run/lab-pci/0000:99:00.0/${x%%:*}"; done
over() { echo "$2" >"/run/lab-files/$3"; mount --bind "/run/lab-files/$3" "$1"; }      # FILE TEXT NAME: FILE says TEXT from now on
echo "the board: $(cat /sys/class/dmi/id/board_vendor /sys/class/dmi/id/board_name | xargs)"
disk=$(readlink -f /sys/class/nvme/nvme0/device); port=${disk%/*}
[ -e "$port/power/wakeup" ] || { echo "the port of this VM has no such switch: a file in its place"; mkdir /run/lab-power; echo enabled >/run/lab-power/wakeup; mount --bind /run/lab-power "$port/power"; }
echo enabled >"$port/power/wakeup"; was=$(cat "$port/power/wakeup")
udevadm trigger --settle --action=add "$disk"; echo "$was $(cat "$port/power/wakeup")" >/run/lab-port
over "$disk/vendor" 0x14e4 vendor; over "$disk/class" 0x028000 class; udevadm trigger --settle --action=add "$disk"; umount "$disk/vendor" "$disk/class"
mouse=$(dirname "$(grep -lx 'QEMU USB Mouse' /sys/bus/usb/devices/*/product | head -n 1)"); mouse=$(readlink -f "$mouse")
over "$mouse/idVendor" 0e8d idVendor; over "$mouse/idProduct" 7612 idProduct; udevadm trigger --settle --action=add "$mouse"; umount "$mouse/idVendor" "$mouse/idProduct"
sleep 1; cd /sys/module; { ls -d brcmfmac mt76x2u; ls -d hid_logitech_new; } 2>/dev/null | xargs >/run/lab-drivers; ls -d wl xone_dongle hid_logitech 2>/dev/null | xargs echo "also loaded:"
mount --bind /run/lab-pci /sys/bus/pci/devices
"""
# The mainboard, as an entry of type 2 of the firmware's list (SMBIOS), for QEMU's -smbios file=. QEMU's own list has none, so /sys/class/dmi/id has no board_vendor and no board_name there.
BOARD = bytes((2, 15, 0, 2, 1, 2, 0, 0, 0, 1, 0, 0, 3, 10, 0)) + b"Gigabyte Technology Co., Ltd.\0B550 AORUS ELITE V2\0\0"
# Types the person's password where sudo asks for it, and says what the terminal showed. sudo takes the stars away again at the end: "backspace, blank, backspace" for each.
TYPES_FOR_SUDO = r"""import os, pty, re, time
child, terminal = pty.fork()
if not child:
    os.execv("/usr/bin/bash", ["bash", "-c", "sudo -K; sudo -v -p 'Password: ' && echo done || echo refused"])
def until(*texts):
    said, end = "", time.monotonic() + 20
    while not any(x in said for x in texts) and time.monotonic() < end:
        try:
            said += os.read(terminal, 4096).decode()
        except OSError:
            break
    return said
if "Password: " not in (said := until("Password: ", "done", "refused")):
    raise SystemExit(f"no question: {said!r}")
for letter in "WORD":
    os.write(terminal, letter.encode())
    time.sleep(0.1)
os.write(terminal, b"\n")
said = until("done", "refused")
print(re.sub(r"\x08 \x08|\r|\n|done", "", said) or "nothing")
"""


@case("D-550 D-551 D-552", 60, before=True)
def the_settings_that_are_on_by_default(v: Edge):
    """A PC with a version in which FSR 4, the stars in a terminal, two drivers and a repair of the sleep are off takes the one that turns them on. What the person had chosen stays through the update, and where
    nothing was chosen the new defaults come. Then the person turns each off, and the next update leaves them off. The hardware is made up (HARDWARE), no game runs, and no real card or board is tried.
    The driver for older Logitech wheels has to be loaded at every start, by the initramfs and without a rule of TGOS."""
    fsr4 = "tr '\\0' '\\n' </proc/$(pgrep -u tgos -x plasmashell | head -n 1)/environ | sed -n 's/^PROTON_FSR4_UPGRADE=//p'"      # what a program started from the desktop gets
    chosen, rules = "~/.config/environment.d/99-proton-fsr4.conf", "broadcom-wifi mediatek-wifi disk-wakes-nothing"
    own_unit = "/etc/systemd/system/lab-no-wake.service"                                                          # as in the Arch wiki, and not enabled: this VM has no port of that name. The rule asks whether it is there

    def as_it_is(what: str, card: str, shows: str, drivers: str, port: str) -> None:
        desktop_is_open(v)
        now = v.answer(fsr4), v.answer("python3 -I /var/tmp/lab-stars.py"), v.answer("cat /run/lab-drivers"), v.answer("cat /run/lab-port")
        v.r.say(v.out("sudo journalctl -b -u lab-hardware.service -o cat --no-pager | grep -v '^Starting\\|^Finished'; true"))
        v.r.check(now == (card, shows, f"{drivers} hid_logitech_new".strip(), f"enabled {port}"), f"{what}: FSR 4 is {now[0] or 'not set'}; sudo shows \"{now[1]}\"; drivers for the two devices and for wheels: {now[2] or 'none'}; the port of the NVMe disk may wake "
                                                                     f"the PC, before and after udev has seen the disk: {now[3]}")

    v.out("sudo systemctl unmask plasmalogin.service; printf '[Autologin]\nUser=tgos\nSession=plasma.desktop\n' | sudo tee /etc/plasmalogin.conf.d/90-lab.conf; echo \"$USER:2580\" | sudo chpasswd; "
          f"echo {base64.b64encode(TYPES_FOR_SUDO.replace('WORD', '2580').encode()).decode()} | base64 -d >/var/tmp/lab-stars.py; "
          f"echo {base64.b64encode(HARDWARE_SCRIPT.encode()).decode()} | base64 -d | sudo tee /var/lib/lab-hardware.sh >/dev/null; echo {base64.b64encode(HARDWARE.encode()).decode()} | base64 -d | "
          "sudo tee /etc/systemd/system/lab-hardware.service >/dev/null; sudo systemctl enable lab-hardware.service 2>&1; sync")
    v.off()
    disk = v.dir / "lab-nvme.raw"
    with disk.open("wb") as f:
        f.truncate(64 << 20)
    (board := v.dir / "lab-board.bin").write_bytes(BOARD)
    v.start(f"-smbios file={board} -device pcie-root-port,id=lab-port,bus=pcie.0,chassis=77 -blockdev driver=raw,node-name=labnvme,file.driver=file,file.filename={disk} -device nvme,serial=lab,drive=labnvme,bus=lab-port "
            "-device qemu-xhci,id=labusb -device usb-mouse,bus=labusb.0,port=1")
    as_it_is("the older version", "", "nothing", "", "enabled")

    v.r.say(v.out(f"mkdir -p ~/.config/environment.d; echo 'PROTON_FSR4_UPGRADE=\"4.0.0\"' >{chosen}; ujust configure-broadcom-wl enable; "
                  f"printf '[Service]\\nType=oneshot\\nExecStart=/bin/sh -c \"echo GPP0 > /proc/acpi/wakeup\"\\n[Install]\\nWantedBy=multi-user.target\\n' | sudo tee {own_unit}; sync"))
    v.update("older")
    v.restart()
    v.runs("older", "the version that turns them on")
    as_it_is("after the update: a fixed version of FSR 4, Broadcom's own driver and a unit against the wake were chosen and stay, the rest is new", "4.0.0", "****", "mt76x2u", "enabled")

    v.r.say(v.out(f"rm {chosen}; ujust configure-broadcom-wl disable; sudo rm {own_unit}; "
                  "echo 'blacklist mt76x2u' | sudo tee /etc/modprobe.d/lab-mine.conf; sync"))
    v.restart()
    as_it_is("nothing is chosen but a line against the driver of the USB adapter, so the defaults count for the rest", "1", "****", "brcmfmac", "disabled")
    v.r.check((said := v.answer("ujust global-fsr4 status portal")) == "enable-manifest", f"Setup Portal gets the answer that FSR 4 is on: {said}")
    v.verdict()

    v.r.say(v.out(f"ujust global-fsr4 disable; ujust password-feedback off; for r in {rules}; do sudo ln -s /dev/null /etc/udev/rules.d/72-tgos-$r.rules; done; sync"))
    v.update("good")
    v.restart()
    v.runs("good", "the next update")
    as_it_is("what was turned off stays off", "0", "nothing", "", "enabled")
    v.r.check((said := v.answer("ujust global-fsr4 status portal")) == "disable", f"Setup Portal gets the answer that FSR 4 is off: {said}")
    v.out("sudo systemctl disable --now lab-hardware.service")
    v.verdict()


@case("5.13", 0)
def days_without_a_restart(v: Edge):
    """--hours (168 are the criterion's seven days), with the desktop open: a look every hour at the verdict and at what may grow. lab/long-run.py does it in parts."""
    since = the_desktop_stays_open(v)
    for _ in range(int(v.hours)):
        time.sleep(3600)
        hour_without_a_restart(v, since)
    after_the_days(v)


@case("11.7", 0)
def hours_at_the_boot_menu(v: Edge):
    """Somebody opens the boot menu in the first start of an update and comes back after --hours. That is one start for the count, and the update stays."""
    v.update("good")
    # bootupd's 14_menu_show_once.cfg reads this once: a menu for a minute and not for a second. /boot is mounted read-only (E-207).
    shown = v.out(f"{WRITABLE.format('/boot')}; sudo grub2-editenv - set menu_show_once_timeout=60; {AS_BEFORE.format('/boot')}; sudo grub2-editenv - list | grep menu_show_once_timeout")
    v.r.check(shown == "menu_show_once_timeout=60", f"the next start shows its menu ({shown})")
    old = v.out(BOOT_ID)
    v.console_from = v.console_length()
    v.ssh("sudo systemctl reboot", 60)
    for _ in range(240):
        if "GRUB version" in v.console(100000):
            break
        time.sleep(0.5)
    else:
        v.picture("no-boot-menu")
        raise Failed("no boot menu on the console")
    v.type("\x1b[B\x1b[A")                                 # down and up again: the countdown ends, and the first entry is the chosen one
    for _ in range(int(v.hours * 6)):
        time.sleep(600)
        v.qmp("query-status")                              # an error when QEMU has ended
    since_then = v.console(100000).split("GRUB version")[-1]
    v.r.check(v.ssh("true", 15)[0] != 0 and not re.search("Booting `|EFI stub|Linux version|Reached target", since_then), f"the PC is still at its boot menu after {v.hours:g} hours")
    v.picture("the-boot-menu-after-these-hours")
    v.type("\r")
    v.another_start(old)
    v.runs("good", "the update, started from the menu after these hours")
    v.verdict()
    v.restart()
    v.runs("good", "and it stays")


def at_the_blue_screen(v: Edge):
    """The person of lab/cloud/key-screen.py, who reads the console and presses its keys."""
    spec = importlib.util.spec_from_file_location("key_screen", REPO / "lab/cloud/key-screen.py")
    screen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(screen)
    return screen.Person(v.name)


@case("11.7", 0)
def hours_at_the_screen_for_the_key(v: Edge):
    """The firmware has forgotten the kernel's key in the restart into an update. Somebody opens the blue screen that enrolls it, and comes back after --hours. The key is taken, and the update is still what starts."""
    v.r.say(v.out(EFI_MOUNTED))
    v.restart()
    v.r.check(v.ssh("sudo cmp /etc/pki/akmods/certs/akmods-ublue.der /boot/efi/TGOS-KERNEL-KEY.cer")[0] == 0, "the key's file is on the EFI partition, as after an installation from the ISO")
    v.update("good")
    old = v.out(BOOT_ID)
    v.off()
    run("virt-fw-vars", "--inplace", *v.dir.glob("vars-sb.*"), "--delete", "MokList", check=True)

    def meanwhile() -> None:
        for _ in range(int(v.hours * 6)):
            time.sleep(600)
            v.qmp("query-status")
        v.r.check(v.ssh("true", 15)[0] != 0, f"nobody has pressed a key for {v.hours:g} hours")
        v.picture("the-screen-for-the-key-after-these-hours")

    v.start(wait=False)
    person = at_the_blue_screen(v)
    try:
        person.visit("enroll", meanwhile)
    except TimeoutError as exc:
        v.picture("the-screen-for-the-key-stuck")
        raise Failed(f"the key could not be enrolled: {exc}") from exc
    finally:
        person.s.s.close()                                 # the console takes one reader at a time
    v.another_start(old)
    v.r.check(True, "the key was enrolled after these hours")
    v.runs("good", "the update, once its kernel's key is enrolled")
    v.verdict()
    v.restart()
    v.runs("good", "and it stays")


@case("11.7", 0)
def hours_at_the_login_screen(v: Edge):
    """Nobody logs in for --hours. Then a person types the password, and the desktop opens."""
    screen = OPENS.format("plasmalogin", "plasma-login-greeter")
    v.out(f"echo \"$USER:{PASSWORD}\" | sudo chpasswd; sudo systemctl unmask plasmalogin.service")
    v.restart()
    v.r.check(v.ssh(screen)[0] == 0, "the login screen opens")
    v.r.say("at the start: " + v.out(GROWS))
    since = {"boot": v.out(BOOT_ID), "hours": 0}
    for _ in range(int(v.hours)):
        time.sleep(3600)
        hour_without_a_restart(v, since)
    v.r.check(v.ssh(screen)[0] == 0, "the login screen is still there")
    type_the_password(v)
    v.r.check(v.ssh("for i in $(seq 180); do pgrep -u tgos -x plasmashell >/dev/null && exit 0; sleep 1; done; exit 1")[0] == 0, "the password is typed, and the desktop opens")
    v.runs("older", "after these hours")


def right_click(v: Edge, x: int, y: int) -> None:
    pointer(v, x, y)
    for down in (True, False):
        v.qmp("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": "right"}}])
        time.sleep(0.1)
    wait(2)


def on_the_keys(v: Edge, *words: str) -> None:
    """One key after the other, as a person at a menu does it. "up*4" is four times the same."""
    for word in words:
        name, _, times = word.partition("*")
        for _ in range(int(times or 1)):
            v.qmp("send-key", keys=[{"type": "qcode", "data": k} for k in name.split("+")])
            time.sleep(0.3)


def open_the_start_menu(v: Edge) -> bool:
    """With its key. The first time it takes a moment, and a second press on the key would close it again."""
    for _ in range(2):
        keys(v, 0.1, "meta_l")
        for _ in range(5):
            wait(2)
            if "All apps" in heard(v):
                return True
    return False


def menu_of(v: Edge, start_of_its_name: str) -> None:
    """The menu of a file in the window of Files, by the keyboard alone: its name, then the menu key."""
    wait(2)
    on_the_keys(v, "esc", *start_of_its_name)
    wait(1)
    on_the_keys(v, "compose")
    wait(2)


@case("D-580", 25)
def the_menus_of_a_right_click(v: Edge):
    """The menus with Windows' entries, by the keyboard and by the right button: shortcuts to files, programs, games and on a drive that holds no links, their way back, a path as text, the desktop without its icons,
    the start button's restart. What an entry does is read from the disk, not from the screen."""
    monitor, = a_desktop_to_look_at(v)
    stick = "/var/mnt/lab-stick"
    script = "printf '#!/bin/sh\\ntouch ~/lab-ran\\n'"
    v.out(f"mkdir -p ~/Desktop ~/Lab/Saves; echo hello > ~/Lab/notes.txt; {script} > ~/Lab/run.sh; chmod +x ~/Lab/run.sh; truncate -s 64M ~/lab-stick.img; mkfs.vfat ~/lab-stick.img; sudo mkdir -p {stick}; "
          f"sudo mount -o loop,uid=$(id -u),gid=$(id -g) ~/lab-stick.img {stick}; echo hello > {stick}/letter.txt; mkdir -p ~/.local/share/Steam/steamapps/common/Portal; "
          f"echo {A_GAME % (400, 'Portal', 1797000400, 'Portal')} > ~/.local/share/Steam/steamapps/appmanifest_400.acf")
    home = v.answer("echo $HOME")
    link = "readlink {}".format

    in_the_desktop(v, "lab-files", "dolphin", "--new-window", f"{home}/Lab")
    wait(10)
    menu_of(v, "notes")
    v.picture("menus-01-file")
    on_the_keys(v, "up*4", "ret")
    wait(2)
    made = "~/Lab/'notes - Shortcut.txt'"
    v.r.check(v.answer(link(made)) == f"{home}/Lab/notes.txt", "Create Shortcut makes a link beside a file")
    on_the_keys(v, "ctrl+z")
    wait(2)
    v.r.check(v.answer(f"test -L {made} && echo there") == "", "Ctrl+Z takes the shortcut away")
    menu_of(v, "notes")
    on_the_keys(v, "up*5", "ret")
    wait(2)
    v.r.check((path := v.answer(PASTED)) == f"{home}/Lab/notes.txt", f"Copy as Path copies the path: {path}")
    menu_of(v, "notes")
    on_the_keys(v, "up*8", "right")
    wait(1)
    v.picture("menus-02-send-to")
    on_the_keys(v, "ret")
    wait(2)
    v.r.check(v.answer(link("~/Desktop/'notes - Shortcut.txt'")) == f"{home}/Lab/notes.txt", "Send To, Desktop puts a shortcut on the desktop")
    menu_of(v, "run")
    on_the_keys(v, "up*4", "ret")
    wait(2)
    v.out("systemd-run --user -q --wait --collect kioclient exec ~/Lab/'run - Shortcut.desktop' || true")
    wait(4)
    v.r.check(v.answer("test -e ~/lab-ran && echo ran") == "ran", "a shortcut to a program starts it, without a question")
    v.out("systemctl --user stop lab-files")

    in_the_desktop(v, "lab-files", "dolphin", "--new-window", stick)
    wait(8)
    menu_of(v, "letter")
    on_the_keys(v, "up*4", "ret")
    wait(2)
    v.r.check(v.answer(f"grep ^X-TGOS-Target= {stick}/*.desktop") == f"X-TGOS-Target=file://{stick}/letter.txt", "on a drive that holds no links the shortcut is a starter")
    v.out("systemctl --user stop lab-files")

    icons = "grep -c '^showIcons=false' ~/.config/plasma-org.kde.plasma.desktop-appletsrc || true"
    said = []
    for name in ("menus-03-desktop", "menus-04-desktop-without-icons"):
        right_click(v, 1200, 400)
        v.picture(name)
        on_the_keys(v, "down", "right", "up", "ret")
        wait(3)
        said.append(v.answer(icons))
    v.r.check(said == ["1", "0"], f"View, Show Desktop Icons hides the icons, and shows them again: {said}")

    open_the_start_menu(v)                                  # the games are read when the menu opens for the first time
    keys(v, 0.1, "esc")
    wait(3)
    v.r.check(open_the_start_menu(v), "its key opens the start menu")
    on_the_keys(v, *"konsole")
    wait(3)
    on_the_keys(v, "compose")
    wait(2)
    v.picture("menus-05-program")
    on_the_keys(v, "down*3", "ret")
    wait(2)
    v.r.check(v.answer("test -x ~/Desktop/org.kde.konsole.desktop && echo there") == "there", "Create Desktop Shortcut puts a program of the start menu on the desktop")
    keys(v, 0.1, "esc")
    keys(v, 0.1, "esc")
    wait(2)
    open_the_start_menu(v)
    right_click(v, 100, 620)
    v.picture("menus-06-game")
    on_the_keys(v, "down", "ret")
    wait(2)
    v.r.check("steam://rungameid/400" in v.answer("cat ~/Desktop/Portal.desktop"), "and a game")
    right_click(v, 100, 620)                                # the start menu is still open
    on_the_keys(v, "down", "ret")
    wait(2)
    v.r.check(v.answer("test -e ~/Desktop/'Portal (2).desktop' && echo there") == "there", "a second right click on the same game opens the same menu")
    keys(v, 0.1, "esc")

    choose = "systemd-run --user -q --wait --collect plasma-apply-lookandfeel -a "
    v.out(choose + LOOKS[1])
    monitor.size(1280, 720)
    wait(8)
    right_click(v, 1200, 640)                               # in points of 1920 by 1080, so at the right edge of any screen
    v.picture("menus-07-small-and-light")
    on_the_keys(v, "esc")
    monitor.size(1920, 1080)
    v.out(choose + LOOKS[0])
    wait(8)
    the_desktop_is_well(v, "filemenu|org.tgos.menus|FolderViewLayer|plasma.kickoff")

    old = v.out(BOOT_ID)
    right_click(v, 38, 1046)
    on_the_keys(v, "down*11", "right", "up*2")
    v.picture("menus-08-start-button")
    on_the_keys(v, "ret")
    wait(4)
    v.picture("menus-09-restart")
    on_the_keys(v, "ret")
    v.another_start(old)
    v.r.check(True, "Restart in the start button's menu restarts the PC")


# --- the run --------------------------------------------------------------------------------------------------------------------------

KINDS = {"older": "", "good": "", "hang": "RUN printf 'kargs = [\"systemd.unit=emergency.target\"]\\n' > /usr/lib/bootc/kargs.d/99-tgos-lab-edge.toml",
         "no-driver": "RUN printf 'kargs = [\"initcall_blacklist=init_tis,crb_acpi_driver_init\"]\\n' > /usr/lib/bootc/kargs.d/99-tgos-lab-edge.toml; "
                      "for f in /usr/lib/modules/*/initramfs.img; do head -c 512 /dev/zero >> $f; done",             # another kernel has another initramfs too, by which TGOS tells versions apart (D-460)
         "big": "RUN head -c 1G /dev/urandom > /usr/share/tgos-lab-big",
         "kernel": "RUN for f in /usr/lib/modules/*/initramfs.img; do head -c 512 /dev/zero >> $f; done",
         "clash": "RUN echo 'a file of the image, not of the package' > /usr/bin/cowsay"}
BEFORE = {"before": "", "before-next": ""}


def make_images(image: str, kinds: dict[str, str] = KINDS) -> dict[str, str]:
    """The images as localhost/tgos-edge:NAME, signed in the lab registry as tgos:edge-NAME. The result: NAME -> digest."""
    look = json.loads(run("podman", "image", "inspect", image, check=True).stdout)[0]
    if kinds is KINDS and run("podman", "run", "--rm", "--network=none", "--entrypoint", "/usr/bin/grep", image, "-q", "def rest", PROGRAM).returncode:
        raise SystemExit(f"{image} has no D-176: build this checkout with lab/image-build.sh")
    label = look["Labels"]["org.opencontainers.image.version"]
    m = re.fullmatch(r"(.+-tgos\.\d+\.\d+\.)(\d+)", label)
    if not m:
        raise SystemExit(f"the version of {image}, {label!r}, is not BASE-tgos.X.Y.Z")
    made = int(float(run("podman", "image", "inspect", image, "--format", "{{ .Created.Unix }}", check=True).stdout))
    keys, digests = LAB / "keys/image-signing", {}
    for n, (name, extra) in enumerate(kinds.items()):
        with tempfile.TemporaryDirectory() as t:
            (Path(t) / "Containerfile").write_text(f"FROM {image}\nLABEL io.tgos.lab.edge={name} "
                                                   f"org.opencontainers.image.version={m[1]}{int(m[2]) + n}\n{extra}\n")
            run("podman", "build", "-q", "--network=none", "--pull=never", "--timestamp", made + n * 86400, "-t", f"localhost/tgos-edge:{name}", t, check=True)
        to = f"docker://{REGISTRY}/tgos:edge-{name}"
        run("skopeo", "copy", "--quiet", "--dest-tls-verify=false", "--dest-compress-format", "zstd", "--sign-by-sigstore-private-key",
            keys / "tgos-lab-updates.private", "--sign-passphrase-file", keys / "tgos-lab-updates.pass", f"containers-storage:localhost/tgos-edge:{name}", to, check=True)
        digests[name] = json.loads(run("skopeo", "inspect", "--tls-verify=false", to, check=True).stdout)["Digest"]
    return digests


def prepare(v: Edge, snapshot: str) -> None:
    runs = "before" if "before" in v.images else "older"
    v.revert(snapshot)
    v.start(KEEP_A_CRASH)
    v.lab("image-update-test.sh", "guest-trust", VM=v.name)
    v.serve(runs)
    v.r.say(v.out(f"sudo systemctl disable --now uupd.timer; sudo bootc switch --enforce-container-sigpolicy {ADDRESS} 2>&1 | tail -1", 1800))
    v.out(TELL_THE_CONSOLE)
    took, wrong = v.restart_and_look(v.out(BOOT_ID))
    if wrong or not v.names().startswith("*" + runs):      # seen once (KI-284)
        v.r.say(f"the first restart did not go as it should ({took:.0f} s{', ' + wrong if wrong else ''}). The end of the journal of the start before:\n" + v.out(LAST_LINES) + "\n--- the console since the restart:\n" + v.console(1500))
    v.restart()                                            # the first start of a version may be another one than the next (fs-verity, D-115)
    if not v.runs(runs, "the version of the cases runs"):
        raise SystemExit("the VM does not run the version that the cases start with")
    v.verdict()
    v.off()
    v.lab("vm-snapshot.sh", v.name, "create", "edge-base")


def as_installed(v: Edge, snapshot: str) -> None:
    """--installed: the version that SNAPSHOT runs is the one under test."""
    v.revert(snapshot)
    v.start()
    v.images["older"] = next(e["digest"] for e in v.menu() if e["booted"])
    v.out("sudo systemctl disable --now uupd.timer")
    v.r.say(f"the installed version: {v.images['older']}")
    if not v.runs("older", "the version under test runs"):
        raise SystemExit("the installed version is not healthy")
    v.verdict()
    v.off()
    v.lab("vm-snapshot.sh", v.name, "create", "edge-base")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("list")
    p = sub.add_parser("run")
    p.add_argument("--from", dest="snapshot", required=True)
    p.add_argument("--image", default="localhost/tgos:dev")
    p.add_argument("--before", metavar="IMAGE")
    p.add_argument("--installed", action="store_true")
    p.add_argument("--rounds", type=int, default=5, help="rounds of the cases with random moments (5)")
    p.add_argument("--hours", type=float, default=168)
    p.add_argument("--seed", type=int, default=int(time.time()))
    p.add_argument("cases", nargs="+", metavar="CASE")
    a = ap.parse_args(argv)
    if a.do == "list":
        for name, (f, numbers, p0, minutes, before) in CASES.items():
            print(f"{name:52} {'P0' if p0 else '  '} {', '.join(numbers) or 'criterion':15} about {minutes or '?'} min{', --before' if before else ''}")
        return 0
    names = [n for n, c in CASES.items() if n in a.cases or c[4] == bool(a.before) and ("p0" in a.cases and c[2] or "all" in a.cases and c[3])]
    if unknown := set(a.cases) - set(CASES) - {"p0", "all"}:
        raise SystemExit(f"no such case: {', '.join(sorted(unknown))} (lab/edge-cases.py list)")
    if other := [n for n in names if CASES[n][4] != bool(a.before)]:
        raise SystemExit(f"{'not with' if a.before else 'only with'} --before: {', '.join(other)}")
    if not a.installed and run(REPO / "lab/image-update-test.sh", "registry").returncode:
        raise SystemExit("the lab registry does not start")
    images, failed = {} if a.installed else make_images(a.image), []
    if a.before:
        images |= make_images(a.before, BEFORE)
    head = run("git", "-C", REPO, "rev-parse", "HEAD").stdout.strip()
    # The images of a run with updates are made here, so their digests say nothing about IMAGE.
    source = "as installed" if a.installed else " after ".join(i + run("podman", "image", "inspect", i, "--format", " (id {{.Id}})").stdout.rstrip() for i in (a.image, a.before) if i)
    first = Edge(Report(OUT / "prepare.txt"), images, a.rounds, a.hours, random.Random(a.seed))
    first.r.say(f"checkout {head}, {source}, snapshot {a.snapshot}, seed {a.seed}, LAB_SLOWER {SLOWER:g}, images {json.dumps(images, indent=1)}")
    (as_installed if a.installed else prepare)(first, a.snapshot)
    try:
        for name in names:
            f = CASES[name][0]
            r = Report(OUT / f"{name}.txt")
            v = Edge(r, images, a.rounds, a.hours, random.Random(f"{a.seed}-{name}"))
            r.say(f"{name}: cases {', '.join(CASES[name][1]) or 'of the release criteria'}. VIRTUAL. {time.strftime('%F %TZ', time.gmtime())}, seed {a.seed}, {head}, {source}")
            try:
                v.revert("edge-base")
                v.start()
                r.say(v.image())
                f(v)
            except Exception as exc:                       # also an answer that the case cannot read: the other cases go on
                r.check(False, f"the case ended early: {exc}\n{traceback.format_exc(limit=-3)}")
                if v.running():
                    r.say("--- the console since the last restart:\n" + v.console())
            if left := list(v.dir.glob("edge-*.qcow2")):   # a case that ended early
                v.cut()
                for disk_file in left:
                    disk_file.unlink()
            r.say(f"RESULT: {'FAIL' if r.bad or not r.good else 'PASS'} ({r.good} checks passed, {r.bad} failed)")
            if r.bad or not r.good:
                failed.append(name)
    finally:
        first.cut()
        first.lab("vm-snapshot.sh", first.name, "revert", a.snapshot)
        first.lab("vm-snapshot.sh", first.name, "delete", "edge-base")
    print(f"{len(names) - len(failed)} of {len(names)} cases passed" + (f"; failed: {', '.join(failed)}" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
