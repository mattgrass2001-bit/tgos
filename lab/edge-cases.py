#!/usr/bin/env python3
"""The edge cases for 1.0 that need a VM (docs/release-criteria-1.0.md). [UNTESTED]: written without a lab, not run yet.

  lab/edge-cases.py list
  lab/edge-cases.py run --from SNAPSHOT [--image IMAGE [--before IMAGE] | --installed] [--rounds N] [--hours H] [--seed N] CASE... | p0 | all

IMAGE (default localhost/tgos:dev, from lab/image-build.sh) must have D-176. Images are made from it, LAB ONLY, and served signed with the
lab's key at registry.tgos.lab:5000/tgos:edge-cases: "older" (IMAGE itself), "good" and "kernel" (newer numbers, "kernel" with other boot
files), "hang" (each start stops in the emergency shell), "big" (1 GB more) and "clash" (it has a file of the package cowsay). The VM tgos-dev is reverted to SNAPSHOT (for example
m6-protected-0.1.8), follows that address with its daily timer off, and gets the snapshot `edge-base`, from which each case begins and
which is deleted at the end. One VM runs at a time, with the memory that vm-start.sh gives it; nothing but tgos-dev and new files under
its folder is changed. `cut` ends QEMU at once, as a power cut does: what the guest had not written to its disk is lost.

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
import functools
import http.server
import io
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
LAB = Path(os.environ.get("LAB_ROOT", "/srv/tgos-lab"))
OUT = REPO / "evidence/edge-cases-1.0/vm"
REGISTRY = "registry.tgos.lab:5000"
ADDRESS = f"{REGISTRY}/tgos:edge-cases"
PROGRAM = "/usr/libexec/tgos/tgos-failed-updates"
SLOWER = float(os.environ.get("LAB_SLOWER", "1"))
EMERGENCY, LOGIN = "You are in emergency mode", "login: "
BOOT_ID = "cat /proc/sys/kernel/random/boot_id"
MET_IN_A_VM = 3                                            # `tgos status`: met_on_virtual_tpm
WRITABLE = "ro=$(findmnt -no OPTIONS {0} | grep -cE '^ro(,|$)'); [ \"$ro\" != 1 ] || sudo mount -o remount,rw {0}"
# Services that systemd started again more than twice, or that wait for another try. systemd prints the properties in its own order.
# uupd waits a minute for another try after each failure, as upstream means it (at most three): only more than two tries count for it.
AGAIN = ("systemctl show '*.service' -p Id -p NRestarts -p SubState | awk -v RS= -F'\\n' '{id = n = s = \"\"; for (i = 1; i <= NF; i++) {"
         "if ($i ~ /^Id=/) id = substr($i, 4); if ($i ~ /^NRestarts=/) n = substr($i, 11) + 0; if ($i ~ /^SubState=/) s = substr($i, 10)} "
         "if (n > 2 || (s ~ /^auto-restart/ && id != \"uupd.service\")) printf \"%s (%s times) \", id, n}'")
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
    "11.7": "as 1.2", "11.9": "back to Bazzite: lab/image-leave-test.sh",
}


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
    name = "tgos-dev"

    def __init__(self, report: Report):
        self.r, self.dir, self.console_from = report, LAB / "vms" / self.name, 0

    # --- the machine
    def lab(self, script: str, *args, timeout: float = 1800, **env) -> str:
        p = run(REPO / "lab" / script, *args, timeout=timeout * SLOWER, env={**os.environ, **env})
        if p.returncode:
            raise Failed(f"{script} {' '.join(map(str, args))}: {p.stdout[-600:]}")
        return p.stdout

    def start(self, extra: str = "", wait: bool = True, sb: str = "on", **env) -> None:
        self.lab("vm-start.sh", self.name, "--sb", sb, "--tpm", "on", "--iommu", "on", *(["--extra", extra] if extra else []), **env)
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

    def another_start(self, old: str, limit: float = 360) -> None:
        """Until a start other than OLD has ended. The console cannot tell: its login prompt comes again whenever an address of the PC changes."""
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

    def until_login(self, most: int = 9, limit: float = 600, choose_at: int | None = None, up: bool = True) -> list[str]:
        """From now on: each start that stops in the emergency shell is reset, as a person presses the reset button. Ends at the first start
        that reaches the login, and with UP once that start is done. CHOOSE_AT: at the menu after so many stopped starts the second entry is chosen."""
        log = (self.dir / "logs/serial.log").open(errors="replace")
        log.seek(0, 2)
        seen, text, chosen = [], "", False
        while len(seen) <= most:
            end, hit = time.time() + limit * SLOWER, None
            while hit is None and time.time() < end:
                text += log.read()
                if choose_at == len(seen) and not chosen and "GRUB" in text:
                    self.type("\x1b[B\r")
                    chosen = True
                    seen.append("second entry chosen")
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

    def console_length(self) -> int:
        log = self.dir / "logs/serial.log"
        return log.stat().st_size if log.exists() else 0

    def console(self, most: int = 150) -> str:
        """What came on the serial console since the last `restart`, without colours, and without the lines that systemd repeats while it waits."""
        if not self.console_length():
            return ""
        with (self.dir / "logs/serial.log").open("rb") as f:
            f.seek(min(self.console_from, self.console_length()))
            text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]|\x1b[()=>78][0-9A-Z]?", "\n", f.read().decode(errors="replace"))
        lines, last = [], ""
        for x in (x.strip() for x in re.split(r"[\r\n]+", text)):
            alike = re.sub(r"\d+|^[\[\] *]+", "", x)
            if len(x) > 3 and alike != last:
                lines.append(x[:300])
                last = alike
        return "\n".join(lines[-most:])

    def failed_units(self, what: str) -> None:
        """No check, for a VM lacks things that some units want: which ones failed, and what the journal says of them and of devices that did not come."""
        if failed := self.out("systemctl --failed --plain --no-legend | cut -d' ' -f1 | xargs"):
            self.r.say(f"{what}: failed units: {failed}\n" + self.out(
                f"for u in {failed}; do journalctl -b -o short-monotonic --no-hostname --no-pager -u $u | tail -12; done; "
                "journalctl -b -o short-monotonic --no-hostname --no-pager | grep -iE 'zram|udev|modprobe|timed out|Dependency failed' | head -40"))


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
        again = self.out(AGAIN)                            # `systemctl --failed` does not list a service that systemd starts again and again (KI-228)
        self.r.check(not again, f"{what}: no service is started again and again" + (f", but {again}" if again else ""))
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

    def update(self, name: str, arrives: bool = True) -> None:
        self.serve(name)
        self.r.say("uupd.service: " + self.out("sudo systemctl reset-failed uupd.service; sudo timeout 1800 systemctl start uupd.service; echo exit $?", 2000))
        loaded = any(e["staged"] and e["digest"] == self.images[name] for e in self.menu())
        self.r.check(loaded == arrives, f"the update \"{name}\" is {'loaded' if arrives else 'not loaded'} ({self.names()})")

    def verdict(self, want: int = MET_IN_A_VM) -> None:
        rc, text = self.ssh("sudo tgos status")
        self.r.check(rc == want, f"tgos status: exit {rc}" + ("" if rc == want else "\n" + text[-1500:]))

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

    def sleep(self, seconds: int, whatever_objects: bool = False) -> bool:
        """To sleep as the menu's "Sleep" does it (logind and systemd; suspend-to-idle, for the VM's firmware has no other), and back by a key. Whether the
        kernel says that it slept. WHATEVER_OBJECTS: also against a program's lock, as an administrator can. The clock chip does not wake this VM (seen once), so somebody has to press a key whatever happens."""
        count = "cat /sys/power/suspend_stats/success"
        before, after = self.out(count), ""
        # A unit of its own, and two seconds for the answer to get here: `systemctl suspend` may answer only after the sleep.
        self.out("sudo systemctl stop lab-sleep.service 2>/dev/null; sudo systemctl reset-failed lab-sleep.service 2>/dev/null; "
                 "sudo systemd-run --quiet --unit=lab-sleep --property=RemainAfterExit=yes bash -c 'sleep 2; exec systemctl suspend"
                 + (" --check-inhibitors=no'" if whatever_objects else "'"))
        end = time.time() + (seconds + 120) * SLOWER
        while self.ssh("true", 5)[0] == 0 and time.time() < end:                             # until it answers no more
            if self.ssh("systemctl is-failed -q lab-sleep.service", 10)[0] == 0:
                self.r.say("the sleep was refused: " + self.out("journalctl -b -o cat --no-pager -u lab-sleep.service | head -4; systemd-inhibit --list --no-pager"))
                return False
            time.sleep(1)
        time.sleep(seconds)
        while time.time() < end:
            self.qmp("send-key", keys=[{"type": "qcode", "data": "shift"}])
            after = self.ssh(count, 10)[1]
            if before.isdigit() and after.isdigit() and int(after) > int(before):
                return True
            time.sleep(2)
        self.r.say(f"it did not sleep (successes before: {before}, after: {after}):\n" + self.out(
            "grep -H . /sys/power/suspend_stats/{success,fail,last_failed_*}; journalctl -b -o short-monotonic --no-hostname --no-pager | grep -iE 'PM: |suspend|freez|sleep' | tail -25"))
        return False

    def tuned_first(self, what: str) -> None:
        """TuneD was up before greenboot's check began: both need ostree's lock, and greenboot's way back holds it for long (KI-281, D-234)."""
        times = self.out("systemctl show -P ActiveEnterTimestampMonotonic tuned.service; systemctl show -P InactiveExitTimestampMonotonic greenboot-healthcheck.service; "
                         "systemctl show -P ActiveEnterTimestampMonotonic greenboot-healthcheck.service; systemctl show -P ActiveEnterTimestampMonotonic systemd-user-sessions.service")
        tuned, begun, ended, login = (int(t) / 1e6 for t in times.split())
        self.r.check(0 < tuned <= begun, f"{what}: TuneD was up before greenboot's check began (TuneD {tuned:.1f}, the check {begun:.1f} to {ended:.1f}, logins allowed "
                                         f"{login:.1f}, in seconds after the kernel's start; 0: it did not come up)")

    def random_cuts(self, most: int = 3) -> str:
        """The restart into a loaded update, with up to MOST power cuts at random moments."""
        cuts = [round(self.rng.uniform(0.5, 45), 1) for _ in range(self.rng.randint(1, most))]
        self.ssh("sudo systemctl reboot --no-block", 30)
        for t in cuts:
            wait(t)
            self.cut()
            self.start(wait=False)
        return f"power cuts after {', '.join(f'{t * SLOWER:g}' for t in cuts)} s"


# --- 1: starts and recovery ---------------------------------------------------------------------------------------------------------

@case("1.1 1.7", 60, p0=True)
def cuts_with_a_broken_update(v: Edge):
    """Power cuts at random moments of the shutdown and the starts, with an update that never starts: the version before always comes back."""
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
        what = f"round {n + 1}, power cuts {first * SLOWER:g} s after the restart ({starts}) and {second * SLOWER:g} s after that login ({again})"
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
    said = v.out(f"base64 -d <<<{base64.b64encode(FS_VERITY.encode()).decode()} | sudo python3 -I -")
    v.r.say("--- " + said)
    return said


@case("2.2 1.1", 20, p0=True)
def an_update_while_the_files_get_fs_verity(v: Edge):
    """After an update from a version without D-115, tgos-verity-migrate gives every file fs-verity. A restart stops it halfway, and in the next session an update that works is
    loaded before it runs again. The update has to start at once, and to be pinned once the rest is done (KI-254). The next update is looked at while it waits for its restart, so its
    first start is pinned (D-214)."""
    fs_verity(v)
    v.out("sudo systemctl start --no-block tgos-verity-migrate.service; for i in $(seq 600); do sudo ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity 2>/dev/null "
          "| grep -q maybe && break; sleep 0.1; done; sleep 2; sudo systemctl kill --signal=SIGKILL tgos-verity-migrate.service")
    v.r.check("maybe" in fs_verity(v), "it has begun")
    v.restart()
    v.out("sudo systemctl stop tgos-verity-migrate.timer tgos-verity-migrate.path 2>&1")
    v.update("good")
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
    v.update("big")
    v.out("for i in $(seq 120); do sudo find /sysroot/ostree/deploy/default/deploy -maxdepth 2 -name .ostree.cfs ! -perm -1000 | grep -q . || break; sleep 5; done")
    v.r.check("mark: False" not in fs_verity(v), "the next update has its mark before the restart")
    v.restart()
    v.runs("big", "the first start of the next update")
    fs_verity(v)
    pinned(v)
    # its path unit sees at the shutdown that ostree takes the file away again: that must start nothing
    v.r.say("--- the shutdown before\n" + v.out("sudo journalctl -b -1 -o short-monotonic --no-pager -u tgos-verity-migrate.path -u tgos-verity-migrate.service -u ostree-finalize-staged.service"))
    denied = [x for x in v.out('sudo journalctl -o short-monotonic --no-pager --grep "avc:  denied"').splitlines() if "ostree.cfs" in x or "verity" in x]
    v.r.check(not denied, f"SELinux refused the mark nowhere: {denied}")


def pinned(v: Edge):
    how = v.out("sudo journalctl -b -o cat --no-pager -u tgos-measure-deployment.service -u tgos-pin-config.service")
    v.r.check("tgos-deployment:composefs-verity:" in how, f"this start is pinned: {how}")


def refused_by_selinux(v: Edge) -> str:
    """The denials of this start, from auditd's log and from the journal. Through ssh ausearch reads its input, which is empty, unless it is told to read the logs. On a full
    disk auditd may write nothing, so how much each of the two holds is said too."""
    v.r.say(v.out("echo \"audit records of this start: $(sudo ausearch --input-logs -ts boot </dev/null 2>/dev/null | grep -c '^type=') in auditd's log, "
                  "$(sudo journalctl -b --no-pager -o cat _TRANSPORT=audit | wc -l) in the journal\""))
    return v.out("{ sudo ausearch --input-logs -m avc,user_avc -ts boot </dev/null 2>/dev/null; sudo journalctl -b --no-pager -o cat; } | grep -E 'avc: +denied' | sort -u")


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
    v.r.check(not re.search(r"available:.*EFI", v.out("sudo bootupctl status --print-if-available")) and v.out(f"systemctl show -P Result {unit}") == "success", "with room the next start updates it")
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
    v.r.check(v.ssh("timeout 10 bash -c '</dev/tcp/registry.tgos.lab/5000'")[0] != 0, "the registry cannot be reached")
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
    counts = v.ssh("test -e /usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf")[0] == 0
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
    v.r.check(rc != 0, f"tgos status with a disk that fails: exit {rc}")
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
    v.out("sudo systemctl stop plasmalogin.service")
    stopped = time.time()
    v.out(f"sleep 5; {rest.format('b')}; sudo systemctl start plasmalogin.service")
    free = v.out("df --output=avail -B1 /var | tail -1")
    v.r.check(free.isdigit() and int(free) < 1 << 20, f"free on /var while the screen comes up: {free} bytes")
    v.r.say(f"the restart took {up - began:.0f} s, the end of the first login screen {stopped - up:.0f} s, filling the disk and the start of the second {time.time() - stopped:.0f} s")
    v.r.check(v.ssh(f"test -e {FLUSHED}")[0] != 0 and "stays in memory" in v.out("journalctl -b -o cat -u systemd-journal-flush.service"),
              "the journal of this start stays in memory, and it says so (KI-235)")
    if time.time() - began > 90 * SLOWER:
        v.r.say(v.out("systemd-analyze; systemd-analyze blame --no-pager | head -12; systemctl --failed --no-legend --plain; systemctl list-jobs --no-pager; "
                      "echo '--- what waited or gave up'; sudo journalctl -b -o short-monotonic --no-hostname --no-pager | "
                      "grep -iE 'timed out|timeout|SIGKILL|SIGABRT|watchdog|no space|failed|dumped' | grep -vE 'resolve group|parse ACL|insert module|clocksource' | head -60; "
                      "echo '--- the journal service, every three seconds'; sudo cat /run/lab-journald.txt"))


def why_no_login_screen(v: Edge) -> None:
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
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Slowly, directory=folder)) as shop:
            threading.Thread(target=shop.serve_forever, daemon=True).start()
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


@case("5.15", 20)
def a_network_folder_that_is_not_there(v: Edge):
    """As people write it into /etc/fstab, without `nofail`: an NFS and a Windows share on an address where nothing answers."""
    v.out("sudo mkdir -p /var/mnt/nas /var/mnt/share; printf '10.0.2.77:/games /var/mnt/nas nfs defaults 0 0\\n"
          "//10.0.2.77/games /var/mnt/share cifs guest 0 0\\n' | sudo tee -a /etc/fstab")
    v.restart()
    v.r.say(v.out("systemd-analyze; systemd-analyze blame | head -4; systemctl --failed --no-legend"))
    v.r.check(v.ssh("findmnt /var/mnt/nas || findmnt /var/mnt/share")[0] != 0, "the folders are not there")
    v.runs("older", "a start without the network folders")
    v.verdict()


# --- 7: Protected Gaming Mode while it runs ----------------------------------------------------------------------------------------

@case("7.2 7.4 7.14", 15, p0=True)
def services_go_and_come(v: Edge):
    """The journal ends, and the protections' services run again without it."""
    v.out("sudo systemctl stop systemd-journald.socket systemd-journald-dev-log.socket systemd-journald-audit.socket systemd-journald.service")
    v.ssh("sudo systemctl restart tgos-protected-hardening.service tgos-protected-sysctl.service")
    v.r.check(v.out("systemctl show -P ActiveState systemd-journald.service") != "active", "the journal has ended")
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
    v.r.check(v.ssh("pgrep -f bin/tgos-dashboard")[0] != 0, "the dashboard has ended")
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


@case("KI-261", 20)
def what_a_program_can_make_the_kernel_load(v: Edge):
    """A program without root asks for what the kernel's own list says a program may ask for: sockets, network devices, queues, filters, firewall helpers, file systems. None of the
    modules that the image closes may come; with empty files in place of the image's they do, so they were worth closing. Nobody uses a flaw here: the case looks at which modules
    are loaded. The few closed modules that lab/ask-for-modules.py cannot ask for are named. Never run lab/ask-for-modules.py on a PC that somebody uses: it leaves every module that it brought in the kernel, also those that TGOS refuses to a protected start."""
    def loaded() -> set[str]:
        return set(v.out("cut -d' ' -f1 /proc/modules").split())

    def came(what: str, root: bool = False) -> set[str]:
        said = v.out(f"base64 -d <<<{base64.b64encode(ASK_FOR_MODULES.encode()).decode()} | {'sudo ' if root else ''}python3 -I -")
        v.r.say(f"--- {what}:\n{said}")
        asked = re.search("^asked ([0-9]+) aliases; came in all:(.*)$", said, re.M)
        v.r.check(asked is not None and int(asked[1]) > 150 and re.search("^user 0 " if root else "^user [1-9]", said) is not None and {"wireguard", "vxlan", "sch_htb"} <= loaded(),
                  f"{what}: a program {'with' if root else 'without'} root asked {asked[1] if asked else 0} times, and modules that are not closed came")
        cannot.update(re.search("^cannot ask for:(.*)$", said, re.M)[1].split() if asked else ())
        return set(asked[2].split()) if asked else set()

    files = v.out("ls /usr/lib/modprobe.d/ | grep ^tgos-closed-").split()
    closed = set(re.findall("^blacklist ([a-z0-9_]+)$", v.out("cat /usr/lib/modprobe.d/tgos-closed-*.conf"), re.M))
    v.r.check(bool(closed), f"the image closes {len(closed)} modules, in {', '.join(files)}")
    cannot = closed - {name.replace("-", "_") for name in v.out("sed -n 's/^alias .* //p' /usr/lib/modules/$(uname -r)/modules.alias | sort -u").split()}      # no alias at all
    v.r.check(not (at_start := loaded() & closed), f"the start itself loads none of them{': ' + ', '.join(sorted(at_start)) if at_start else ''}")
    for root in (False, True):
        new = came(f"the image as it is, {'with' if root else 'without'} root", root)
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
    v.r.check(v.ssh("sudo ip link add lab-bond type bond")[0] != 0 and "bonding" not in loaded(), "a network bond is refused, for root too")
    ways_back = {"60-tgos-io-uring.conf": "kernel.io_uring_disabled = 0", "60-tgos-address-layout.conf": "vm.mmap_rnd_bits = 28"}
    for name, line in ways_back.items():                   # the initrd has set the image's values by then, so a file without a line would change nothing
        v.out(f"echo '{line}' | sudo tee /etc/sysctl.d/{name} >/dev/null")
    v.restart()
    v.r.check((now := settings()) == ("ring", "ring", "28"), "with the kernel's own values in /etc/sysctl.d: " + is_set.format(*now))
    v.out("cd /etc/sysctl.d && sudo rm " + " ".join(ways_back))
    protocols, sctp = "/etc/modprobe.d/tgos-closed-protocols.conf", "python3 -c 'import socket; socket.socket(2, 1, 132)'"
    v.r.check(v.ssh(sctp)[0] != 0 and not loaded() & {"sctp", "rds"}, "a program gets no SCTP socket")
    v.out(f"sed '/^blacklist sctp$/d' /usr/lib/modprobe.d/tgos-closed-protocols.conf | sudo tee {protocols} >/dev/null")
    v.r.check(v.ssh(sctp)[0] == 0 and "sctp" in loaded(), "with a copy of the file in /etc without its line, it does")
    v.r.check(v.ssh("python3 -c 'import socket; socket.socket(21, 5, 0)'")[0] != 0 and "rds" not in loaded(), "and the other lines of the copy still hold")
    v.out(f"sudo rm {protocols}")
    v.out("cd /etc/modprobe.d && sudo touch " + " ".join(files))
    came("the same image with empty files of the same names")
    old = loaded()
    unknown = closed & cannot - old
    v.r.check(closed <= old | cannot and len(unknown) < 10,
              f"the way back works, and {len(old & closed)} of the {len(closed)} came. No request is known for {', '.join(sorted(unknown)) or 'none'}"
              + (f"; asked for and not here: {', '.join(sorted(left))}" if (left := closed - old - cannot) else ""))
    v.r.check(v.ssh("sudo ip link add lab-bond type bond && sudo ip link delete lab-bond")[0] == 0, "and so does a network bond")
    v.out("cd /etc/modprobe.d && sudo rm " + " ".join(files))
    v.restart()
    new = came("after a restart without those files")
    v.r.check(not new & closed, f"closed again{': ' + ', '.join(sorted(new & closed)) if new & closed else ''}")
    v.r.check((now := settings()) == ("1", "ring", "32"), "and so are the settings: " + is_set.format(*now))
    v.verdict()


SCREEN = "WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1 LIBGL_ALWAYS_SOFTWARE=1"      # cage, the image's own small compositor, without a screen


@case("KI-261", 40)
def steam_and_a_windows_program_start(v: Edge):
    """What closed modules, a closed io_uring and long addresses (D-221, D-222) do to the programs that this PC is for. Steam starts as far as it goes without an account. Two Windows
    programs run with the Proton that the image's umu-run fetches without one. A container of Podman runs. The kernel says who asked for io_uring and what it answered. Needs the internet."""
    def windows() -> list[str]:
        return re.findall('"([^"]+)"', v.out("export DISPLAY=$(pgrep -u $(id -u) -a Xwayland | grep -oE ':[0-9]+' | head -1); xwininfo -root -tree 2>/dev/null | grep -v 'has no name'"))

    tracer = "/sys/kernel/tracing/events/syscalls/sys_"
    v.r.check(v.ssh(f"sudo sh -c 'echo 1 >{tracer}enter_io_uring_setup/enable && echo 1 >{tracer}exit_io_uring_setup/enable'")[0] == 0, "the kernel writes down who asks for io_uring")
    v.r.say(v.out("sysctl kernel.io_uring_disabled dev.tty.ldisc_autoload; sudo sysctl vm.mmap_rnd_bits; df -h --output=avail /var | tail -1; free -m | sed -n 2p"))

    v.out(f"systemd-run --user --unit=lab-steam env {SCREEN} cage -- /usr/bin/steam")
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
    asked = v.out("sudo grep -oE '^ *.{1,16}-[0-9]+ .*sys_io_uring_setup(\\(entries: [0-9a-f]+| -> 0x[0-9a-f]+)' /sys/kernel/tracing/trace | sed -E 's/-[0-9]+ .*sys_io_uring_setup/: /; s/^ *//' | sort | uniq -c")
    v.r.say(f"--- who asked for io_uring, and the kernel's answers (0xffffffffffffffff is \"not permitted\"):\n{asked or 'nobody'}")
    here = set(v.out("cut -d' ' -f1 /proc/modules").split()) & set(re.findall("^blacklist ([a-z0-9_]+)$", v.out("cat /usr/lib/modprobe.d/tgos-closed-*.conf"), re.M))
    v.r.check(not here, f"and none of the closed modules was loaded{': ' + ', '.join(sorted(here)) if here else ''}")
    v.r.say("--- programs that the kernel ended:\n" + (v.out("sudo journalctl -k -b --no-pager -o cat | grep -E 'segfault|general protection|traps:' | tail -10; coredumpctl --no-pager list 2>/dev/null | tail -10") or "none"))
    v.verdict()


@case("KI-232", 0)
def starts_until_one_waits(v: Edge):
    """About one start in a few hundred waits for a device that is there (/dev/zram0 in E-413): starts for --hours, and a black box in the first that waits."""
    unit = ("[Unit]\nDefaultDependencies=no\nBefore=shutdown.target\nConflicts=shutdown.target\n[Service]\nExecStart=/usr/bin/bash /etc/lab-black-box.sh\n"
            "[Install]\nWantedBy=sysinit.target\n")
    for name, text in (("/etc/lab-black-box.sh", BLACK_BOX), ("/etc/systemd/system/lab-black-box.service", unit),
                       ("/etc/systemd/system.conf.d/99-lab-device.conf", "[Manager]\nDefaultDeviceTimeoutSec=90s\n")):      # as on a PC; the lab's 15 minutes hide what follows
        v.out(f"sudo mkdir -p {name.rsplit('/', 1)[0]}; echo {base64.b64encode(text.encode()).decode()} | base64 -d | sudo tee {name} >/dev/null")
    v.out("sudo restorecon -R /etc/lab-black-box.sh /etc/systemd; sudo systemctl daemon-reload; sudo systemctl enable lab-black-box.service")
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
    v.r.check(v.out(env) != before, "General mode is chosen for the next start")
    v.verdict()
    v.r.say(v.out("sudo tgos mode protected"))
    v.r.check(v.out(env) == before, "taken back: GRUB's environment is as before")
    v.restart()
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "the next start is protected")
    v.verdict()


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


def own_verifier(v: Edge):
    """A verifier for this case alone, with the lists of the version that runs, as it gets them with each release. What comes back attests a PC to it and gives the
    subject of the signed result; with SHOW the report gets those checks too."""
    data = v.dir / "edge-verifier-data"
    with tarfile.open(fileobj=io.BytesIO(base64.b64decode(v.out("tar -C /usr/lib/tgos/data -c . | base64 -w0")))) as t:
        t.extractall(data, filter="data")
    said = v.lab("verifier-start.sh", "8089", VERIFIER_UNIT="tgos-verifier-edge", VERIFIER_STATE=str(v.dir / "edge-verifier"), VERIFIER_DATA=str(data)).splitlines()
    key = json.loads([line for line in said if line.startswith("{")][-1])["public_key"]

    def attest(pc: Edge, show: tuple[str, ...] = ()) -> dict:
        rc, text = pc.ssh(f"sudo tgos attest --verifier http://10.0.2.2:8089 --verifier-key {key} --allow-insecure-http --json")
        v.r.check(rc == MET_IN_A_VM, f"{pc.name}: tgos attest: exit {rc}" + ("" if rc == MET_IN_A_VM else "\n" + text[-1500:]))
        result = json.loads(text[text.index("{"):])["result"] if "{" in text else {}
        for c in result.get("checks", []):
            if c["id"] in show:
                v.r.say(f"{c['id']} {c['status']} ({c['basis']}): {c['detail']}")
        return result.get("subject", {})
    return attest


def end_verifier(v: Edge) -> None:
    run("systemctl", "stop", "tgos-verifier-edge.service")
    for name in ("edge-verifier", "edge-verifier-data"):
        shutil.rmtree(v.dir / name, ignore_errors=True)


@case("11.3", 25)
def two_identical_computers(v: Edge):
    """The disk, with a saved attestation, copied into a second PC of the same kind. Both run at once, are judged by one verifier and take the same update."""
    attest = own_verifier(v)
    first = attest(v)
    v.off()
    twin = v.second("tgos-twin")
    try:
        v.start(wait=False)
        twin.start()
        v.up()
        ids = [pc.out("cat /etc/machine-id") for pc in (v, twin)]
        v.r.check(ids[0] == ids[1] != "", "both have the same machine id, as copies do")
        saved = twin.out("sudo tgos status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)[\"last_attestation_check\"][\"current\"])'")
        v.r.check(saved == "False", f"the copy does not take the saved result for its own (current: {saved})")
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


@case("11.8", 30)
def a_firmware_update_that_loses_the_settings(v: Edge):
    """Secure Boot is off after the firmware's update. The PC must start, say why it does not meet the requirements, and be as before when it is on again."""
    v.off()
    v.start(sb="off")
    v.runs("older", "a start with Secure Boot off")
    rc, text = v.ssh("sudo tgos status")
    v.r.check(rc == 1 and "Secure Boot" in text, f"tgos status: exit {rc}, and Secure Boot is named")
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
    return v.ssh("sudo sh -c 'cmp -s /boot/efi/EFI/fedora/grubx64.efi /usr/lib/efi/grub2/*/EFI/fedora/grubx64.efi'")[0] == 0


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
    first = v.out(sha)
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
        v.r.check((v.ssh("sudo test -s /boot/grub2/grub.cfg")[0] == 0) == menu, f"{what}: the link leads to " + ("a menu" if menu else "nothing: ostree wrote no menu"))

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
STAYS_OFF = "If it crashes again before a normal shutdown, it will not restart by itself."
CRASHED, HAD_TO_RESTART = "Kernel panic - not syncing: ", "This PC crashed and had to restart"
NOT_SHUT_DOWN, WHILE_SHUTTING_DOWN = "This PC stopped without being shut down", "This PC crashed while it was shutting down"
MOUSE, OPEN_THE_DASHBOARD = "-device qemu-xhci -device usb-tablet", (1170, 683)      # the notice's button in a picture of 1280x800 (seen on 2026-12-22)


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
    v.r.check(not re.search(r"tgos|pstore|efivarfs|crash|problems", refused), f"SELinux refused none of it; what it refused in this start:\n{refused or 'nothing'}")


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
    v.r.check("Each time TGOS " in said and (STAYS_OFF in said) is stays_off, f"the notice {'says' if stays_off else 'does not say'} that the next crash stops the PC: {said or 'nothing'}")


def click_on_the_notice(v: Edge, name: str) -> None:
    """On its button. The notice's program ends then, and the dashboard that it started must stay."""
    v.click(*OPEN_THE_DASHBOARD)
    wait(30)
    v.picture(name)
    there = v.out("pgrep -u tgos -a -f '[t]gos-dashboard --page problems'")
    v.r.check(bool(there) and v.ssh("pgrep -u tgos -f '[t]gos-dashboard --crash-notice'")[0] != 0,
              f"a click on it opened the dashboard, which stays: {there or 'no dashboard'}\n" + v.out("journalctl --user -b -o cat --no-pager -u tgos-crash-notice.service | tail -5"))


@case("D-250 D-251", 25)
def a_crash_is_kept_and_told(v: Edge):
    """First with nobody logged in, and a day later somebody logs in; then on an open desktop, in Protected Gaming Mode and in General mode."""
    crash_state(v, True, "after the health check")
    restarts_itself(v, panic(v))
    first = report_of(v, crash_state(v, True, "after the crash"), 1, HAD_TO_RESTART)
    v.r.check(v.ssh("cat /var/lib/tgos/problems/system-crash-*.raw >/dev/null")[0] != 0, "the whole log is not for an ordinary user")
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
            v.r.check(v.ssh("pgrep -u tgos -f '[t]gos-dashboard --crash-notice'")[0] != 0, "a crash is told once, not at every login")
        v.r.check(f"Current boot: {mode}" in v.out("tgos mode status"), f"this start is in {mode} mode")
        crash_state(v, True, f"in {mode} mode")
        restarts_itself(v, panic(v))
        newest = report_of(v, crash_state(v, True, "after the crash"), number, HAD_TO_RESTART)
        notice_of_a_crash(v, f"crash-in-{mode}-mode", newest["id"])
        selinux_let_it(v)
        v.runs("older", f"after the crash in {mode} mode")
        v.verdict()


@case("D-250", 15)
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


@case("D-250", 8)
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


@case("D-250", 12)
def a_crash_on_a_full_disk(v: Edge):
    """Not one block is free when TGOS reads the crash: the dump stays in the firmware, for root only, until there is room."""
    v.fill_to_the_last_block("tgos-crash-report.service")
    restarts_itself(v, panic(v))
    state = crash_state(v, False, "with no free block")
    v.r.check(state["allow"] == "no: disk" and not state["reports"], f"no report could be saved: {state['allow']}")
    v.r.check(bool(state["dumps"]) and set(state["dumps"].values()) == {"600 root root"}, f"the dump waits in the firmware: {state['dumps']}")
    v.r.check(v.ssh("cat /sys/firmware/efi/efivars/dump-type* >/dev/null")[0] != 0, "an ordinary user cannot read it")
    v.runs("older", "the start on a full disk")
    v.empty("/var")
    v.restart()
    report_of(v, crash_state(v, True, "with room again"), 1, HAD_TO_RESTART)
    v.restart()
    v.r.check(not crash_state(v, True, "a start later")["dumps"], "the firmware holds no dump any more")
    v.runs("older", "an ordinary start after it")
    v.verdict()


@case("D-250", 10)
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


@case("D-250", 10)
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


@case("D-250", 8)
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


@case("D-250", 10)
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


@case("D-250", 15)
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


# --- the release criteria --------------------------------------------------------------------------------------------------------------

@case("", 60)
def fifty_starts(v: Edge):
    for n in range(1, max(v.rounds, 50) + 1):
        v.restart()
        failed = v.out("systemctl --failed --no-legend --plain | cut -d' ' -f1 | tr '\\n' ' '")
        rc = v.ssh("sudo tgos status >/dev/null")[0]
        v.r.check(rc == MET_IN_A_VM and not failed and v.names().split(" | ")[0] == "*older", f"start {n}: tgos status exit {rc}, failed units: {failed or 'none'}")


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


@case("5.13", 0)
def days_without_a_restart(v: Edge):
    """--hours (168 are the criterion's seven days), with the desktop open: a look every hour at the verdict and at what may grow. lab/long-run.py does it in parts."""
    since = the_desktop_stays_open(v)
    for _ in range(int(v.hours)):
        time.sleep(3600)
        hour_without_a_restart(v, since)
    after_the_days(v)


# --- the run --------------------------------------------------------------------------------------------------------------------------

KINDS = {"older": "", "good": "", "hang": "RUN printf 'kargs = [\"systemd.unit=emergency.target\"]\\n' > /usr/lib/bootc/kargs.d/99-tgos-lab-edge.toml",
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
    v.start()
    v.lab("image-update-test.sh", "guest-trust", VM=v.name)
    v.serve(runs)
    v.r.say(v.out(f"sudo systemctl disable --now uupd.timer; sudo bootc switch --enforce-container-sigpolicy {ADDRESS} 2>&1 | tail -1", 1800))
    v.restart()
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
    names = [n for n, c in CASES.items() if n in a.cases or c[4] == bool(a.before) and ("p0" in a.cases and c[2] or "all" in a.cases and n != "days-without-a-restart")]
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
    first = Edge(Report(OUT / "prepare.txt"), images, a.rounds, a.hours, random.Random(a.seed))
    first.r.say(f"checkout {head}, {'as installed' if a.installed else a.image}{f' after {a.before}' if a.before else ''}, snapshot {a.snapshot}, seed {a.seed}, LAB_SLOWER {SLOWER:g}, images {json.dumps(images, indent=1)}")
    (as_installed if a.installed else prepare)(first, a.snapshot)
    try:
        for name in names:
            f = CASES[name][0]
            r = Report(OUT / f"{name}.txt")
            v = Edge(r, images, a.rounds, a.hours, random.Random(f"{a.seed}-{name}"))
            r.say(f"{name}: cases {', '.join(CASES[name][1]) or 'of the release criteria'}. VIRTUAL. {time.strftime('%F %TZ', time.gmtime())}, seed {a.seed}, {head}")
            try:
                v.revert("edge-base")
                v.start()
                f(v)
            except (Failed, subprocess.SubprocessError, OSError, ValueError) as exc:              # ValueError: a number was asked for, and the PC gave none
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
