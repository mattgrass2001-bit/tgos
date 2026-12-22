#!/usr/bin/env python3
"""The edge cases for 1.0 that need a VM (docs/release-criteria-1.0.md). [UNTESTED]: written without a lab, not run yet.

  lab/edge-cases.py list
  lab/edge-cases.py run --from SNAPSHOT [--image IMAGE] [--rounds N] [--hours H] [--seed N] CASE... | p0 | all

IMAGE (default localhost/tgos:dev, from lab/image-build.sh) must have D-176. Images are made from it, LAB ONLY, and served signed with the
lab's key at registry.tgos.lab:5000/tgos:edge-cases: "older" (IMAGE itself), "good" and "kernel" (newer numbers, "kernel" with other boot
files), "hang" (each start stops in the emergency shell) and "big" (1 GB more). The VM tgos-dev is reverted to SNAPSHOT (for example
m6-protected-0.1.8), follows that address with its daily timer off, and gets the snapshot `edge-base`, from which each case begins and
which is deleted at the end. One VM runs at a time, with the memory that vm-start.sh gives it; nothing but tgos-dev and new files under
its folder is changed. `cut` ends QEMU at once, as a power cut does: what the guest had not written to its disk is lost.

LAB_SLOWER=10 in the environment makes every wait, time limit and moment ten times as long, for a VM without KVM.

Output: evidence/edge-cases-1.0/vm/CASE.txt, each ending in RESULT: PASS or FAIL. A case that fails does not stop the others.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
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
FIRMWARE = "BdsDxe: starting"                              # OVMF, at every start: what comes before it is the start before
MET_IN_A_VM = 3                                            # `tgos status`: met_on_virtual_tpm
WRITABLE = "ro=$(findmnt -no OPTIONS {0} | grep -cE '^ro(,|$)'); [ \"$ro\" != 1 ] || sudo mount -o remount,rw {0}"
AS_BEFORE = "[ \"$ro\" != 1 ] || sudo mount -o remount,bind,ro {0}"
CASES: dict[str, tuple] = {}                               # name: (function, numbers in the list, P0?, about how long)

# Cases of the list that need a VM and are not here, and why. The page says the same (tests/test_edge_cases_lab.py compares the two).
BY_HAND = {
    "1.2": "hours of waiting; evidence/edge-cases-1.0/tools/password_prompt.py HOURS does it",
    "1.6": "the way back needs MokManager's screen: lab/mokmanager-enroll.py",
    "1.8": "MokManager's screen again and again: lab/mokmanager-enroll.py",
    "2.5": "needs a package that the next base refuses",
    "2.6": "starts from the oldest published version: lab/github-update-test.sh",
    "2.9": "needs a VM with two network cards", "2.10": "needs both editions: lab/image-nvidia-test.sh",
    "3.1": "an installation", "3.2": "an installation", "3.3": "an installation", "3.5": "an installation: lab/beside-windows-test.sh",
    "3.9": "needs a disk with read errors", "3.10": "needs USB devices",
    "5.1": "as 1.2", "5.3": "an installation with another keyboard", "5.4": "needs a desktop", "5.5": "needs a desktop",
    "5.7": "needs a desktop", "5.9": "needs a desktop", "5.11": "needs made-up controllers", "5.15": "needs a network folder",
    "7.1": "needs a desktop",
    "9.4": "with lab keys, a script of its own", "9.5": "as 9.4", "9.6": "as 9.4", "9.7": "as 9.4", "9.8": "as 9.4",
    "9.9": "lab/github-scripts-test.sh", "9.10": "as 9.9", "9.12": "an installation",
    "11.2": "3.7, 3.8 and 3.12 one after the other", "11.3": "two VMs, which do not fit the lab's memory at once",
    "11.7": "as 1.2", "11.8": "as 1.6", "11.9": "back to Bazzite: lab/image-leave-test.sh", "11.10": "an installation",
}


class Failed(Exception):
    """The case cannot go on."""


def case(numbers: str, minutes: int, p0: bool = False):
    def add(f):
        CASES[f.__name__.replace("_", "-")] = (f, numbers.split(), p0, minutes)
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
        self.r, self.dir = report, LAB / "vms" / self.name

    # --- the machine
    def lab(self, script: str, *args, timeout: float = 1800, **env) -> str:
        p = run(REPO / "lab" / script, *args, timeout=timeout * SLOWER, env={**os.environ, **env})
        if p.returncode:
            raise Failed(f"{script} {' '.join(map(str, args))}: {p.stdout[-600:]}")
        return p.stdout

    def start(self, extra: str = "", wait: bool = True) -> None:
        out = self.lab("vm-start.sh", self.name, "--sb", "on", "--tpm", "on", "--iommu", "on", *(["--extra", extra] if extra else []))
        if m := re.search(r"started \S+ \(pid \d+; (\d+) MiB", out):     # the memory it got: vm-start.sh may give less (lab review)
            self.memory = int(m[1])
            if m[1] != getattr(self, "said_memory", None):
                self.r.say(f"--- {self.name} started with {m[1]} MiB")
                self.said_memory = m[1]
        if m := re.search(r"starts with (\d+) MiB instead of (\d+)", out):
            self.r.say(f"--- the lab's memory limit: {m[1]} MiB instead of {m[2]}")
        if wait:
            self.up()

    def mark(self) -> int:
        """Where the console's log ends now: until_login(since=...) reads from here."""
        return (self.dir / "logs/serial.log").stat().st_size

    def cut(self) -> None:
        pids = []
        for f in ("qemu.pid", "swtpm.pid"):                # vm-stop.sh --force does not wait for them to end (lab review)
            try:
                pids.append(int((self.dir / "run" / f).read_text()))
            except (OSError, ValueError):
                pass
        self.lab("vm-stop.sh", self.name, "--force")
        end = time.monotonic() + 30
        while time.monotonic() < end and any(Path(f"/proc/{p}").exists() for p in pids):
            time.sleep(0.1)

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

    # --- its system
    def ssh(self, command: str, timeout: float = 900) -> tuple[int, str]:
        # `timeout N` and `for i in $(seq N); do [`: the limits inside the VM
        command = re.sub(r"(?<=\btimeout )\d+|(?<=\$\(seq )\d+(?=\); do \[)", lambda m: str(int(int(m[0]) * SLOWER)), command)
        try:
            p = run(REPO / "lab/vm-ssh.sh", self.name, command, timeout=timeout * SLOWER)
        except subprocess.TimeoutExpired:
            return 124, ""
        if p.returncode == 255:                            # ssh's own failure: its message is not the VM's answer (lab review)
            return 255, ""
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
        inner = max(300, int(limit) - 120)                 # the limits inside follow the caller's (lab review)
        return self.out(f"timeout {inner} systemctl is-system-running --wait; for u in greenboot-healthcheck tgos-count-after-check; do "
                        f"for i in $(seq {inner // 2}); do [ \"$(systemctl show -P ActiveState $u)\" = activating ] || break; sleep 2; done; done",
                        timeout=3 * inner + 60)

    def restart(self) -> None:
        old = self.out("cat /proc/sys/kernel/random/boot_id")
        self.ssh("sudo systemctl reboot", 60)
        for _ in range(120):
            wait(3)
            rc, new = self.ssh("cat /proc/sys/kernel/random/boot_id", 15)
            if rc == 0 and new and new != old:
                break
        else:
            raise Failed(f"no new start within {360 * SLOWER:.0f} s")
        self.up()

    def until_login(self, most: int = 9, limit: float = 600, choose_at: int | None = None, since: int | None = None) -> list[str]:
        """From SINCE (a mark() taken before the command that restarts the VM; else from now on): each start that stops in the emergency
        shell is reset, as a person presses the reset button. Ends at the first start that reaches the login. Text before a start's
        firmware line is the start before, whose shutdown prints the login prompt too, and is skipped (lab review). CHOOSE_AT: at the
        menu after so many stopped starts the second entry is chosen."""
        log = (self.dir / "logs/serial.log").open("rb")
        log.seek(since) if since is not None else log.seek(0, 2)
        seen, text, chosen, fresh = [], "", False, False
        while len(seen) <= most:
            end, hit = time.time() + limit * SLOWER, None
            while hit is None and time.time() < end:
                text += log.read().decode(errors="replace")
                if not fresh:
                    at = text.find(FIRMWARE)
                    if at < 0:
                        text = text[-len(FIRMWARE):]
                        time.sleep(0.3)
                        continue
                    text, fresh = text[at:], True
                if choose_at == len(seen) and not chosen and "GRUB" in text:
                    self.type("\x1b[B\r")
                    chosen = True
                    seen.append("second entry chosen")
                hit = next((w for w in (EMERGENCY, LOGIN) if w in text), None)
                time.sleep(0.3)
            if hit is None:
                raise Failed(f"neither the login nor the emergency shell within {limit * SLOWER:.0f} s, after: {seen}")
            if hit == LOGIN:
                self.up()
                return [*seen, "login"]
            seen.append("stopped")
            time.sleep(3)
            self.qmp("system_reset")
            text, fresh = "", False                        # no seek: the rest of the stopped start is skipped up to the next firmware line
        raise Failed(f"more than {most} starts stopped")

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


class Edge(Vm):
    """What the cases have in common."""

    def __init__(self, report: Report, images: dict[str, str], rounds: int, hours: float, rng: random.Random):
        super().__init__(report)
        self.images, self.rounds, self.hours, self.rng = images, rounds, hours, rng

    def serve(self, name: str) -> str:
        """The address leads to image NAME from now on."""
        run("skopeo", "copy", "--quiet", "--src-tls-verify=false", "--dest-tls-verify=false", "--preserve-digests",
            f"docker://{REGISTRY}/tgos:edge-{name}", f"docker://{ADDRESS}", check=True)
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
        return self.r.check(ok and rc == 0, f"{what} (boot menu: {m}; check passed: {rc == 0}; grubenv: {env})")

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
        self.out(f"{WRITABLE.format(folder)}; free=$(df --output=avail -B1 {folder} | tail -1); [ $free -le {leave} ] || "
                 f"sudo fallocate -l $((free - {leave})) {folder}/tgos-lab-full; sync; {AS_BEFORE.format(folder)}")
        free = self.out(f"df --output=avail -B1 {folder} | tail -1")
        self.r.check(free.isdigit() and int(free) <= leave + (32 << 20), f"{folder} is full but for {free} bytes")

    def empty(self, folder: str) -> None:
        self.out(f"{WRITABLE.format(folder)}; sudo rm -f {folder}/tgos-lab-full; sync; {AS_BEFORE.format(folder)}")

    def sleep(self, seconds: int) -> bool:
        """To sleep (suspend-to-idle) and back by the clock chip, through systemd as a PC sleeps: suspend.target is reached after the
        wake-up and pulls tgos-status.service in (KI-206). `rtcwake -m freeze` alone writes /sys/power/state itself and passes systemd
        by (lab review). Whether the kernel says that it slept."""
        count = "cat /sys/power/suspend_stats/success"
        before = self.out(count)
        rc = self.ssh(f"sudo rtcwake -m no -s {seconds} && sudo systemctl start suspend.target", 300)[0]
        if rc == 124 and self.ssh("true", 15)[0]:
            raise Failed(f"the VM did not come back from a sleep of {seconds} s")
        after = self.out(count)
        return rc == 0 and before.isdigit() and after.isdigit() and int(after) > int(before)

    def random_cuts(self, most: int = 3) -> str:
        """The restart into a loaded update, with up to MOST power cuts at random moments."""
        cuts = [round(self.rng.uniform(0.5, 45), 1) for _ in range(self.rng.randint(1, most))]
        self.ssh("sudo systemctl reboot --no-block", 30)
        for t in cuts:
            wait(t)
            self.cut()
            self.since = self.mark()                       # until_login(since=v.since): from this QEMU's own start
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
        starts = v.until_login(since=v.since)
        v.runs("older", f"round {n + 1}, {when}: {starts}")
        v.restart()
        v.runs("older", f"round {n + 1}, the next start")


@case("1.1 1.7", 60, p0=True)
def cuts_with_a_good_update(v: Edge):
    """The same with an update that works: one of the two versions runs, and stays."""
    for n in range(v.rounds):
        v.revert("edge-base")
        v.start()
        v.update("good")
        when = v.random_cuts()
        starts = v.until_login(since=v.since)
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
    since = v.mark()
    v.ssh("sudo systemctl reboot --no-block", 30)
    starts = v.until_login(since=since)
    v.r.check(starts.count("stopped") == 4, f"the update stopped at each of its four starts ({starts})")
    for _ in range(8):                                     # greenboot restarts the PC after each failed check, as long as it counts
        wait(45)
        v.up()
        rc, o = v.ssh("echo $(systemctl show -P ActiveState greenboot-healthcheck.service) $(cut -d. -f1 /proc/uptime)")
        state, _, secs = o.partition(" ")
        if rc == 0 and state == "failed" and secs.isdigit() and int(secs) > 90 * SLOWER:
            v.r.check(True, "greenboot restarts the PC no more")
            break
    else:
        v.r.check(False, "greenboot still restarts the PC, or its check did not fail")
    m = v.names()
    v.r.check(m.split(" | ")[0] == "*older", f"the PC rests in the version that starts ({m}; {v.out('sudo grub2-editenv - list | tr -s "\\n" " "')})")
    v.out("sudo rm /etc/greenboot/check/required.d/50-lab-fails.sh; sync")
    v.restart()
    v.runs("older", "once its check passes again, it is an ordinary start")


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
    since = v.mark()
    v.ssh("sudo systemctl reboot --no-block", 30)
    starts = v.until_login(choose_at=2, since=since)
    v.r.check(starts == ["stopped", "stopped", "second entry chosen", "login"], f"the older version was chosen after two stopped starts ({starts})")
    v.runs("older", "after two stopped starts the older version was chosen")
    v.restart()
    v.runs("older", "and stays")


@case("1.10 11.1 11.5", 30)
def wrong_clocks(v: Edge):
    """A start in 2001 and one in 2035, without anything that sets the clock, then the right time again."""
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
    since = v.mark()
    v.out(f"""sudo systemd-run --unit=lab-cut bash -c 'c=$(ip -o route show default | sed -E "s/.* dev ([^ ]+).*/\\1/"); f=/sys/class/net/$c/statistics/rx_bytes
a=$(cat $f); while [ $(( $(cat $f) - a )) -lt {size * 99 // 100} ]; do sleep 0.01; done; ip link set $c down; echo cut at $(( $(cat $f) - a )) bytes; sleep 5; systemctl reboot'
sudo systemctl start --no-block uupd.service""")
    v.r.say(f"--- the layer that is new has {size} bytes; {v.until_login(since=since)}")
    v.r.say("--- " + v.out("sudo journalctl -b -1 -u lab-cut -o cat --no-pager | grep cut"))
    v.runs("older", "the network went at 99 % of the download, then a restart")
    v.r.check(len(v.menu()) <= 2 and "big" not in v.names(), "nothing of the update is in the boot menu")
    v.update("big")
    v.restart()
    v.runs("big", "the update arrives at the next try")


@case("2.2 5.8", 30, p0=True)
def full_disk(v: Edge):
    """1 GB of update with 700 MB, 50 MB and nothing free."""
    for leave in (700 << 20, 50 << 20, 0):
        v.fill("/var", leave)
        v.update("big", arrives=False)
        v.restart()
        v.runs("older", f"with {leave >> 20} MB free")
        v.verdict()
        v.empty("/var")
    v.update("big")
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
    con = v.out("nmcli -g GENERAL.CONNECTION dev show $(ip -o route show default | sed -E 's/.* dev ([^ ]+).*/\\1/' | head -1)")
    if not con:
        raise Failed("the network card's connection is not known")
    c = shlex.quote(con)                                   # the connection of the card with the way out, not `lo` (lab review)
    v.out("sudo sed -i 's/^10.0.2.2 registry/10.0.2.99 registry/' /etc/hosts; "
          f"sudo nmcli con mod {c} ipv4.never-default yes ipv4.ignore-auto-dns yes ipv6.method disabled; sudo systemctl disable chronyd; sync")
    v.off()
    v.start(time.strftime("-rtc base=%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() + 31 * 86400)))
    now = v.out("date +%s")
    v.r.check(now.isdigit() and int(now) > time.time() + 30 * 86400, f"the clock is a month ahead: {v.out('date -u')}")
    v.r.check(v.ssh("timeout 10 bash -c '</dev/tcp/registry.tgos.lab/5000'")[0] != 0, "the registry cannot be reached")
    v.r.check(v.out("ip -o route show default; ip -6 -o route show default") == "" and v.ssh("timeout 10 getent hosts fedoraproject.org")[0] != 0,
              f"no way out and no name server ({con})")
    v.runs("older", "a start after a month without the internet")
    v.verdict()
    v.r.say("uupd.service: " + v.out("sudo timeout 1800 systemctl start uupd.service; echo exit $?", 2000))
    v.restart()
    v.runs("older", "and one after an update that could not be asked for")
    v.out("sudo sed -i 's/^10.0.2.99 registry/10.0.2.2 registry/' /etc/hosts; "
          f"sudo nmcli con mod {c} ipv4.never-default no ipv4.ignore-auto-dns no ipv6.method auto; sudo systemctl enable chronyd; sync")
    v.off()
    v.start()
    v.update("good")
    v.restart()
    v.runs("good", "the internet is back: the update arrives")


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
    v.serve("newer")                                       # newer than "big": "good" is older than it (lab review)
    v.out("for i in $(seq 300); do [ \"$(systemctl show -P ActiveState uupd.service)\" = activating ] || break; sleep 3; done", 1000)
    v.r.say(f"--- a newer image came during the download: {v.names()}")
    v.update("newer")
    v.restart()
    v.runs("newer", "the newest release runs")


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
    v.off()
    clone = v.dir / "edge-clone.qcow2"
    shutil.copyfile(v.dir / "disk.qcow2", clone)
    v.start(f"-drive file={clone},if=none,id=clone,format=qcow2 -device virtio-blk-pci,drive=clone,bootindex=9")
    v.r.say(v.out("lsblk -o NAME,SIZE,MOUNTPOINTS; findmnt -no SOURCE /sysroot /boot"))
    v.runs("older", "a start with both disks")
    v.update("good")
    v.restart()
    v.runs("good", "an update with both disks")
    v.off()
    clone.unlink()
    v.start()
    v.runs("good", "and without the clone")


@case("3.7 6.3", 10)
def another_tpm(v: Edge):
    """As after a new board: the TPM is another one."""
    before = v.out("sudo tgos status --json | python3 -c 'import json, sys; print(json.load(sys.stdin)[\"verdict\"][\"state\"])'")
    v.off()
    lab = LAB / "swtpm-ca/swtpm_setup.conf"
    run("swtpm_setup", "--tpm2", "--tpmstate", v.dir / "tpm", "--config", lab, "--create-ek-cert", "--create-platform-cert", "--lock-nvram",
        "--pcr-banks", "sha1,sha256", "--overwrite", check=True)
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
    rc = v.ssh("sudo tgos status >/dev/null")[0]
    failing = v.out("sudo tgos status --json | python3 -c 'import json, sys; print(*json.load(sys.stdin)[\"verdict\"][\"failing\"])'")
    v.r.check(rc == 1 and "PM-2" in failing.split(), f"one setting undone (kptr_restrict=0): tgos status exit {rc}, failing: {failing or 'none'}")
    v.restart()
    v.verdict()


@case("7.3", 90, p0=True)
def fifty_sleeps(v: Edge):
    """50 times to sleep and back (suspend-to-idle, by the clock chip)."""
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


@case("7.12", 15)
def a_slow_disk(v: Edge):
    v.off()
    v.start(wait=False)
    v.qmp("block_set_io_throttle", device="disk0", bps=8_000_000, bps_rd=0, bps_wr=0, iops=0, iops_rd=0, iops_wr=0)
    v.up(1500)
    v.r.say(v.out("systemd-analyze; systemctl --failed --no-legend"))
    v.runs("older", "a start with 8 MB/s")
    v.verdict()


@case("7.13", 10)
def checks_under_load(v: Edge):
    v.out("sudo systemd-run --unit=lab-load bash -c 'for i in $(seq 32); do (while :; do :; done) & done; "
          "python3 -c \"import mmap, time, os; n = os.sysconf(\\\"SC_AVPHYS_PAGES\\\") * 4096 * 8 // 10; m = bytearray(n); time.sleep(600)\"'; sleep 15")
    start = time.time()
    v.verdict()
    v.r.check(time.time() - start < 120 * SLOWER, f"tgos status took {time.time() - start:.0f} s with 32 busy processes and a full memory")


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
        v.r.check(v.sleep(10), f"round {n + 1}: the PC slept while the update came")
        wait(v.rng.uniform(0, 20))
        v.ssh("sudo ip link set $(ip -o route show default | sed -E 's/.* dev ([^ ]+).*/\\1/') down", 10)
        wait(v.rng.uniform(0, 5))
        v.cut()
        since = v.mark()
        v.start(wait=False)
        v.r.say(f"--- round {n + 1}: {v.until_login(since=since)}")
        now = v.names().split(" | ")[0].strip("*+")
        v.r.check(now in ("older", "big"), f"round {n + 1}: {now} runs")
        v.runs(now, f"round {n + 1}")
        v.empty("/var")
        v.update("good")
        v.restart()
        v.runs("good", f"round {n + 1}: the next good update arrives")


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


@case("5.13", 0)
def days_without_a_restart(v: Edge):
    """--hours (168 are the criterion's seven days): a look every hour."""
    boot = v.out("cat /proc/sys/kernel/random/boot_id")
    for n in range(1, int(v.hours) + 1):
        time.sleep(3600)
        rc = v.ssh("sudo tgos status >/dev/null")[0]
        v.r.check(rc == MET_IN_A_VM and v.out("cat /proc/sys/kernel/random/boot_id") == boot,
                  f"hour {n}: tgos status exit {rc}; {v.out('free -m | sed -n 2p')}; failed: {v.out('systemctl --failed --no-legend | wc -l')}")
    v.restart()
    v.runs("older", "an ordinary start after it")


# --- the run --------------------------------------------------------------------------------------------------------------------------

def make_images(image: str) -> dict[str, str]:
    """The images as localhost/tgos-edge:NAME, signed in the lab registry as tgos:edge-NAME. The result: NAME -> digest."""
    look = json.loads(run("podman", "image", "inspect", image, check=True).stdout)[0]
    if run("podman", "run", "--rm", "--network=none", "--entrypoint", "/usr/bin/grep", image, "-q", "def rest", PROGRAM).returncode:
        raise SystemExit(f"{image} has no D-176: build this checkout with lab/image-build.sh")
    label = look["Labels"]["org.opencontainers.image.version"]
    m = re.fullmatch(r"(.+-tgos\.\d+\.\d+\.)(\d+)", label)
    if not m:
        raise SystemExit(f"the version of {image}, {label!r}, is not BASE-tgos.X.Y.Z")
    made = int(float(run("podman", "image", "inspect", image, "--format", "{{ .Created.Unix }}", check=True).stdout))
    hang = "RUN printf 'kargs = [\"systemd.unit=emergency.target\"]\\n' > /usr/lib/bootc/kargs.d/99-tgos-lab-edge.toml"
    kinds = {"older": "", "good": "", "hang": hang, "big": "RUN head -c 1G /dev/urandom > /usr/share/tgos-lab-big",
             "kernel": "RUN for f in /usr/lib/modules/*/initramfs.img; do head -c 512 /dev/zero >> $f; done", "newer": ""}   # n=5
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
    v.revert(snapshot)
    v.lab("vm-snapshot.sh", v.name, "delete", "edge-base")   # left by a run that was killed; without one nothing happens (lab review)
    v.start()
    v.lab("image-update-test.sh", "guest-trust", VM=v.name)
    v.serve("older")
    v.r.say(v.out(f"sudo systemctl disable --now uupd.timer; sudo bootc switch --enforce-container-sigpolicy {ADDRESS} 2>&1 | tail -1", 1800))
    v.restart()
    # The version's one-time work (D-115): the fs-verity migration's timer fires 2 min into a start; without it every case would start
    # unpinned and walk the repository while it runs (lab review). Run it to its end here, then the first pinned start.
    v.out("sudo systemctl start --no-block tgos-verity-migrate.service; sleep 5; for i in $(seq 900); do "
          "[ \"$(systemctl show -P ActiveState tgos-verity-migrate.service)\" = active ] || break; sleep 2; done", 2400)
    res = v.out("systemctl show -P Result tgos-verity-migrate.service; systemctl show -P ExecMainStatus tgos-verity-migrate.service | tr '\\n' ' '")
    v.r.say(f"--- tgos-verity-migrate: {res}")
    if not res.startswith("success"):
        raise Failed(f"the fs-verity migration did not finish: {res}")
    v.restart()
    pin = v.out("sudo journalctl -b -o cat --no-pager -u tgos-measure-deployment | grep -o \"tgos-deployment:[a-z-]*\" | head -1")
    v.r.say(f"--- the first start after the migration measures {pin or 'nothing'}")
    if not v.runs("older", "the version under test runs"):
        raise SystemExit("the VM does not run the version under test")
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
    p.add_argument("--rounds", type=int, default=5, help="rounds of the cases with random moments (5)")
    p.add_argument("--hours", type=float, default=168)
    p.add_argument("--seed", type=int, default=int(time.time()))
    p.add_argument("cases", nargs="+", metavar="CASE")
    a = ap.parse_args(argv)
    if a.do == "list":
        for name, (f, numbers, p0, minutes) in CASES.items():
            print(f"{name:52} {'P0' if p0 else '  '} {', '.join(numbers) or 'criterion':15} about {minutes or '?'} min")
        return 0
    names = []                                             # in the order given; p0 and all where they stand (the most useful first)
    for want in a.cases:
        names += [n for n, c in CASES.items() if n not in names and (n == want or (want == "p0" and c[2]) or
                                                                     (want == "all" and n != "days-without-a-restart"))]
    if unknown := set(a.cases) - set(CASES) - {"p0", "all"}:
        raise SystemExit(f"no such case: {', '.join(sorted(unknown))} (lab/edge-cases.py list)")
    if run(REPO / "lab/image-update-test.sh", "registry").returncode:
        raise SystemExit("the lab registry does not start")
    for s in (signal.SIGTERM, signal.SIGHUP):                # so that every finally runs: edge-base, vm.conf, the snapshot (lab review)
        signal.signal(s, lambda n, _f: sys.exit(128 + n))
    images, failed = make_images(a.image), []
    g = subprocess.run(["git", "-c", "safe.directory=*", "-C", str(REPO), "rev-parse", "HEAD"], capture_output=True, text=True)
    head = os.environ.get("TGOS_EDGE_HEAD") or (g.stdout.strip() if g.returncode == 0 else "checkout unknown")
    rev = run("podman", "image", "inspect", a.image, "--format", '{{ index .Labels "org.opencontainers.image.revision" }}').stdout.strip()
    head = f"{head} (the image's revision label: {rev or 'none'})"
    first = Edge(Report(OUT / "prepare.txt"), images, a.rounds, a.hours, random.Random(a.seed))
    first.r.say(f"checkout {head}, {a.image}, snapshot {a.snapshot}, seed {a.seed}, LAB_SLOWER {SLOWER:g}, images {json.dumps(images, indent=1)}")
    try:
        prepare(first, a.snapshot)
        for name in names:
            f = CASES[name][0]
            r = Report(OUT / f"{name}.txt")
            v = Edge(r, images, a.rounds, a.hours, random.Random(f"{a.seed}-{name}"))
            r.say(f"{name}: cases {', '.join(CASES[name][1]) or 'of the release criteria'}. VIRTUAL. {time.strftime('%F %TZ', time.gmtime())}, seed {a.seed}, {head}")
            try:
                v.revert("edge-base")
                v.start()
                f(v)
            except Exception as exc:                       # a fault in one case never ends the run (lab review)
                r.check(False, f"the case ended early: {exc}\n{traceback.format_exc(limit=-3)}")
                if v.running():
                    r.say("--- the end of the console:\n" + (v.dir / "logs/serial.log").read_text(errors="replace")[-3000:])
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
