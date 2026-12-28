#!/usr/bin/env python3
"""The cases of lab/edge-cases.py about updates and recovery, and more of them, on soft PCs (lab/cloud/pc.py). LAB ONLY, as root.

  soft-edge.py list
  soft-edge.py run --store STORE --disk OLDER.raw --initrd IMAGE-ROOT [--jobs 3] [--rounds 5] [--seed N] CASE... | all
  soft-edge.py shell --store STORE --disk OLDER.raw --initrd IMAGE-ROOT       one PC, started; its number for nsenter

OLDER.raw is a disk of lab/cloud/install-disk.sh with the version "older" of lab/cloud/images.py. Each case has a PC, a network and a registry of its own.
Level: UNIT with real programs (pc.py says what is not real). Results: $LAB_OUT, else ./lab-out/soft/.
"""
import argparse
import base64
import fcntl
import gzip
import hashlib
import importlib.util
import json
import os
import random
import re
import signal
import struct
import subprocess
import sys
import threading
import time
import traceback
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pc import Pc, cable, control, drop, network, sh  # noqa: E402

spec = importlib.util.spec_from_file_location("edge_cases", HERE.parent / "edge-cases.py")
ec = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ec)
Failed, OUT = ec.Failed, Path(os.environ.get("LAB_OUT", "lab-out")) / "soft"
TAG = {"mattgrass2001-bit/tgos": "stable"}
VM_ONLY = "needs a VM"
LOCKS: dict[str, threading.Lock] = {}
MINE: set[str] = set()                                      # the PCs of this run


class SoftEdge(ec.Edge):
    """lab/edge-cases.py's Edge, with a soft PC in place of the lab's VM."""

    def __init__(self, report, pc: Pc, base: Path, rounds: int, rng: random.Random):
        self.r, self.pc, self.base, self.rounds, self.rng, self.hours = report, pc, base, rounds, rng, 1
        self.images = json.loads((pc.store / "names.json").read_text())
        self.dir = pc.work

    # --- the machine
    def start(self, extra: str = "", wait: bool = True, choice: int | None = None) -> str:
        if extra:
            raise Failed(f"{VM_ONLY}: {extra}")
        how = self.pc.start(choice)
        if wait:
            self.up()
        return how

    def cut(self) -> None:
        if self.pc.running():
            self.pc.cut()
        else:
            self.pc.kill()

    def off(self) -> None:
        if self.pc.running():
            self.pc.off()

    def revert(self, snapshot: str) -> None:
        self.pc.back_to(self.base)

    def running(self) -> bool:
        return self.pc.running()

    def qmp(self, command: str, **arguments) -> dict:
        raise Failed(f"{VM_ONLY}: {command}")

    def ssh(self, command: str, timeout: float = 900) -> tuple[int, str]:
        rc, text = self.pc.sh(command, timeout)
        return rc, re.sub(r"(?m)^grub2-editenv: warning: disk does not exist.*\n?", "", text)

    def follow(self) -> str:
        """The system has gone down by itself, or goes down now: the next start, as a PC makes it."""
        self.pc.ended()
        return self.pc.start()

    def up(self, limit: float = 600) -> str:
        """Until a start has ended and stays: greenboot restarts the PC after a failed check."""
        end = time.time() + limit
        while time.time() < end:
            if not self.pc.running():
                if self.pc.outer is None:
                    raise Failed(f"the PC does not run: {self.pc.starts[-3:]}")
                self.follow()
            elif self.pc.settle():
                time.sleep(1.5)                             # greenboot's restart is a job of its own
                if self.pc.running() and self.out("systemctl is-system-running") not in ("stopping", ""):
                    return self.out("systemctl is-system-running")
        raise Failed("the starts do not end")

    def restart(self) -> None:
        self.ssh("systemctl reboot --no-block", 30)
        if self.follow() == "runs":
            self.up()

    def until_login(self, most: int = 9, limit: float = 600, choose_at: int | None = None) -> list[str]:
        """From now on: a start that stops is ended with the reset button. Ends at the first start whose check has run and that stays."""
        seen = []
        if self.pc.running() and self.out("systemctl is-system-running") in ("stopping", ""):
            how = self.follow()
        else:
            how = "runs" if self.pc.running() else self.pc.starts[-1]
        while how != "runs":
            seen.append(how)
            if len(seen) > most:
                raise Failed(f"more than {most} starts stopped: {seen}")
            chosen = choose_at == len(seen)
            if chosen:
                seen.append("second entry chosen")
            how = self.pc.start(1 if chosen else None)
        self.up(limit)
        return [*seen, "login"]

    def random_cuts(self, most: int = 3) -> str:
        """The restart into a loaded update, with up to MOST power losses at random moments. The PC starts by itself after a restart."""
        self.ssh("systemctl reboot --no-block", 30)
        cuts = [round(self.rng.uniform(0.1, 14), 1) for _ in range(self.rng.randint(1, most))]
        for t in cuts:
            end = time.time() + t
            while time.time() < end:
                if self.pc.outer is not None and not self.pc.running():
                    self.follow()
                time.sleep(0.02)
            self.cut()
            self.pc.start()
        return f"power losses after {', '.join(map(str, cuts))} s"

    # --- what the cases have in common
    def pending(self, name: str) -> None:
        """The PC is off, and the next start is the first one of the update NAME. Made once and kept beside the installed disk."""
        kept = self.base.with_name(f"{self.base.stem}-{self.images['older'][7:15]}-{self.images[name][7:15]}")
        with LOCKS.setdefault(name, threading.Lock()):
            if not kept.exists():
                self.revert("base")
                self.start()
                self.update(name)
                self.off()
                self.pc.copy_to(kept)
        self.pc.back_to(kept)

    def earlier_starts(self) -> None:
        self.r.say(self.out("journalctl -b --no-pager -o short-monotonic -u 'greenboot*' -u 'tgos-*' | grep -vE 'pids.max|disk does not exist' | tail -60"))

    def runs_now(self, what: str) -> None:
        """What runs is the next start too, and its start passed the check."""
        self.runs(self.names().split(" | ")[0].strip("*+"), what)

    def pc_entries(self) -> list[dict]:
        self.pc.attach()
        try:
            return self.pc.entries()
        finally:
            self.pc.detach()

    def names(self) -> str:
        return self.pc.menu()

    def serve(self, name: str) -> str:
        control(self.pc.netns, tags={"mattgrass2001-bit/tgos": {"stable": self.images[name]}})
        return self.images[name]

    def verdict(self, want: int = 0) -> None:
        """Not here: no TPM and no Secure Boot."""

    def sleep(self, seconds: int) -> bool:
        raise Failed(f"{VM_ONLY}: sleep")


CASES = {}


def case(numbers: str, name: str | None = None):
    def add(f):
        CASES[name or f.__name__.replace("_", "-")] = (f, numbers)
        return f
    return add


for _name in ("cuts-with-a-broken-update", "cuts-with-a-good-update", "neither-version-passes", "general-right-after-the-update", "older-version-chosen-while-the-way-back-is-pending", "full-disk",
              "full-boot-partition", "three-updaters-at-once", "zombie-update", "a-release-during-a-download", "ten-updates-and-ways-back"):
    CASES[_name] = (ec.CASES[_name][0], " ".join(ec.CASES[_name][1]) or "criterion")


GIB = 1 << 30
DAILY = "systemctl reset-failed uupd.service; systemctl start uupd.service; echo exit $?"


def net(v: SoftEdge, **change) -> dict:
    return control(v.pc.netns, **change)


def daily(v: SoftEdge) -> str:
    """The daily update, with uupd's own second try, and what it said last."""
    rc = v.out(DAILY, 2000).splitlines()[-1]
    v.out("for i in $(seq 900); do case $(systemctl show -P ActiveState uupd.service) in activating|deactivating) sleep 1;; *) break;; esac; done", 1000)
    why = v.out("journalctl -b -u uupd.service --no-pager -o cat | grep -iE 'error|fail|space' | grep -v 'Failed to read pids' | tail -2")
    v.r.say(f"uupd.service: {rc}; {why[-500:]}")
    return rc


def person_sees(v: SoftEdge) -> str:
    text = v.out("/usr/libexec/tgos/tgos-failed-updates status")
    v.r.say("ujust tgos-updates status:\n    " + text.replace("\n", "\n    ") + "\n    notice: " + v.out("cat /run/tgos/update-notice.json; systemctl --failed --no-legend"))
    return text


@case("2.1")
def network_goes_at_99_percent(v: SoftEdge):
    """The cable goes at 99 % of the new layer, then a restart; the same with a power loss; the same with a server that only falls silent."""
    v.serve("big")
    for how in ("a restart", "a power loss", "silence, then a restart"):
        cut = {"cut_at" if how != "silence, then a restart" else "hold_at": GIB * 99 // 100}
        net(v, **cut)
        v.ssh("systemctl reset-failed uupd.service; systemctl start --no-block uupd.service", 30)
        end = time.time() + 400
        while time.time() < end and net(v)["sent"] < GIB * 98 // 100:
            time.sleep(0.5)
        time.sleep(3)
        net(v, down=how != "silence, then a restart")
        begin = time.time()
        if how == "a power loss":
            v.cut()
            v.start()
        else:
            v.restart()
        v.r.say(f"--- the update stopped at 99 %, then {how}: {time.time() - begin:.0f} s to the next login")
        net(v, down=False, cut_at=None, hold_at=None)
        v.runs("older", f"99 %, then {how}")
        v.r.check("big" not in v.names(), "nothing of the update is in the boot menu")
        control(v.pc.netns, sent=0)
    v.update("big")
    v.restart()
    v.runs("big", "the update arrives at the next try")


@case("2.9")
def another_network_card_in_the_middle(v: SoftEdge):
    """The cable's card goes in the middle of a download, and another one comes."""
    v.serve("big")
    net(v, rate=40_000_000)
    v.ssh("systemctl start --no-block uupd.service", 30)
    while net(v)["sent"] < GIB // 3:
        time.sleep(0.5)
    cable(v.pc.netns, 1, True)
    time.sleep(2)
    cable(v.pc.netns, 0, False)
    begin = time.time()
    v.out("for i in $(seq 1500); do case $(systemctl show -P ActiveState uupd.service) in activating|deactivating) sleep 1;; *) break;; esac; done", 1600)
    v.r.say(f"--- the update went on or ended {time.time() - begin:.0f} s after the change: {v.names()}; {v.out('ip -br a')}")
    if "+big" not in v.names():
        v.update("big")
    v.restart()
    v.runs("big", "the update arrives over the other card")


@case("2.5")
def an_extra_package_does_not_fit(v: SoftEdge):
    """An extra package owns a file that the update brings too, so the two cannot be put together."""
    v.r.say(v.out("rpm-ostree install tgos-lab-tool 2>&1 | tail -3", 1800))
    v.restart()
    v.r.check(v.names().startswith("*older(tgos-lab-tool)"), f"the package is there ({v.names()})")
    v.runs_now("with the package")
    v.serve("clash")
    for day in (1, 2):
        rc = daily(v)
        v.r.check(rc != "exit 0", f"day {day}: the daily update says that it failed ({rc})")
        v.r.check("clash" not in v.names(), f"the update is not loaded ({v.names()})")
        text = person_sees(v)
        v.r.check("with an error" in text, "the person can see that the last update failed")
        v.restart()
        v.runs_now(f"day {day}, after the refused update")
    v.r.check(v.names().startswith("*older(tgos-lab-tool)"), f"still the version before, with its package ({v.names()})")
    v.r.say(v.out("rpm-ostree uninstall tgos-lab-tool 2>&1 | tail -3", 1800))
    daily(v)
    v.restart()
    v.runs_now("without the package the update arrives")
    v.r.check(v.names().startswith("*clash"), v.names())


@case("2.8 11.9")
def the_registry_is_gone(v: SoftEdge):
    """No answer, errors and an address that does not exist, for some days each, with a restart after each day."""
    v.serve("good")
    for what in ({"down": True}, {"down": False, "status": 500}, {"status": 404}, {"status": 0}):
        if what == {"status": 0}:
            cable(v.pc.netns, 0, False)
            what = "no network at all"
        else:
            net(v, **what)
        begin = time.time()
        rc = daily(v)
        v.r.check(rc != "exit 0" and "+" not in v.names(), f"{what}: the daily update failed after {time.time() - begin:.0f} s ({rc}, {v.names()})")
        person_sees(v)
        v.restart()
        v.runs("older", f"{what}: the next start")
    cable(v.pc.netns, 0, True)
    net(v, down=False, status=0)
    v.update("good")
    v.restart()
    v.runs("good", "the registry answers again: the update arrives")


@case("11.1 2.6")
def forgotten_while_the_key_changed(v: SoftEdge):
    """The signing key changes while the PC is off: with the key that the PC has as its spare, and, after two changes, with one it has never seen."""
    for name in ("strange", "unsigned", "after-next"):
        v.serve(name)
        rc = daily(v)
        v.r.check(rc != "exit 0" and name not in v.names(), f"\"{name}\", signed with a key that this PC does not know or not at all, is refused ({rc}, {v.names()})")
    person_sees(v)
    v.restart()
    v.runs("older", "after three refused updates")
    v.update("rotated")
    v.restart()
    v.runs("rotated", "signed with the spare key")
    v.update("next-keys")
    v.restart()
    v.runs("next-keys", "which brings the next key")
    v.update("after-next")
    v.restart()
    v.runs("after-next", "signed with that key")


@case("2.6")
def five_versions_skipped(v: SoftEdge):
    """A PC with the oldest published version takes the newest one directly."""
    v.update("first")
    v.restart()
    v.runs("first", "the oldest version")
    v.r.say(v.out("cat /usr/share/tgos/image-info.json; systemctl --failed --no-legend; ls /usr/libexec/tgos"))
    v.update("good")
    v.restart()
    v.runs("good", "straight to the newest")
    v.r.say(v.out("systemctl --failed --no-legend; ls -la /var/lib/tgos; ostree admin status"))
    v.update("newer")
    v.restart()
    v.runs("newer", "and the one after it")


@case("2.10")
def to_the_other_edition_with_an_update_pending(v: SoftEdge):
    """NVIDIA edition, its next update is loaded, and now the desktop edition is asked for."""
    nvidia = "mattgrass2001-bit/tgos-nvidia"
    switch = "printf 'y\\ny\\n' | ujust tgos-updates {} 2>&1 | tail -12"
    v.serve("good")
    control(v.pc.netns, tags={nvidia: {"stable": v.images["nvidia"]}})
    v.r.say(v.out(switch.format("nvidia"), 2000))
    v.restart()
    v.runs("nvidia", "the NVIDIA edition")
    control(v.pc.netns, tags={nvidia: {"stable": v.images["nvidia-newer"]}})
    daily(v)
    v.r.check("+nvidia-newer" in v.names(), f"its next update is loaded ({v.names()})")
    v.r.say(v.out(switch.format("desktop"), 2000))
    v.restart()
    v.runs("good", "the desktop edition")
    v.r.check("nvidia-newer" not in v.names() and "nvidia" in v.names(), f"with the NVIDIA edition that ran to go back to ({v.names()})")
    v.update("newer")
    v.restart()
    v.runs("newer", "and its updates arrive")


def is_told(v: SoftEdge) -> None:
    """The person learns at the login and from `status` that the loaded update did not arrive (KI-250)."""
    text, note = person_sees(v), json.loads(v.out("cat /run/tgos/update-notice.json") or "{}")
    v.r.check(note.get("kind") == "not_written" and bool(note.get("why")) and note["why"] in text, f"the login notice and `status` say that the update did not arrive: {note}")


@case("2.3 2.8")
def full_boot_partition_for_days(v: SoftEdge):
    """`/boot` is full, the daily update loads the same version each day, and each shutdown fails to write it into the boot menu."""
    v.fill("/boot", 0)
    v.serve("kernel")
    for day in (1, 2):
        daily(v)
        v.r.check("+kernel" in v.names(), f"day {day}: the update is loaded ({v.names()})")
        v.restart()
        v.runs("older", f"day {day}: it could not be written into the boot menu")
        is_told(v)
    v.restart()
    v.runs("older", "a start with nothing loaded before")
    v.r.check(json.loads(v.out("cat /run/tgos/update-notice.json"))["kind"] == "none", "which tells nothing")
    v.empty("/boot")
    v.update("kernel")
    v.restart()
    v.runs("kernel", "with room again the update arrives")


@case("1.4 1.1")
def general_first_for_an_update_that_fails(v: SoftEdge):
    """The first start of an update is General mode, and the update never passes its check: the way back counts the versions' starts, whatever their mode."""
    v.update("fails")
    v.r.say(v.out("tgos mode general"))
    n = len(v.pc.starts)
    v.restart()
    v.r.say(f"starts: {', '.join(v.pc.starts[n:])}")
    v.r.check(["tgos.mode=general" in c for c in v.pc.modes[n:]].count(True) == 1 and "tgos.mode=general" in v.pc.modes[n], "the first of them, and no other, was General mode")
    v.runs("older", "the way back after a first start in General mode")
    v.r.check("Current boot: protected" in v.out("tgos mode status"), "and the start that stays is protected")
    person_sees(v)
    v.update("fails", arrives=False)


@case("1.12 1.1")
def power_button_in_the_first_start_of_an_update(v: SoftEdge):
    """The power button at ever later moments of an update's first start. The start after it is an ordinary one. Then four times in a row, which counts as an update that
    does not start (D-112), and the PC goes back."""
    for t in (0, 0.3, 0.7, 1.2, 1.8, 2.5, 3.5, 5, 7):
        v.pending("kernel")
        v.pc.start()
        time.sleep(t)
        v.pc.button()
        v.pc.start()
        v.until_login()
        v.runs("kernel", f"the button {t} s after systemd began; the start after it")
    v.pending("kernel")
    for _ in range(4):
        v.pc.start()
        v.pc.button()
    v.pc.start()
    v.until_login()
    v.r.check(v.names().startswith("*older"), f"four starts of an update, all switched off at once: the version before runs ({v.names()})")
    person_sees(v)


@case("2.2 5.8 1.7")
def no_room_for_greenboots_line(v: SoftEdge):
    """On a disk without a free block greenboot cannot write its line for the login, and its check ends before it began (KI-252). This PC's btrfs still
    finds room for one line, so here the file refuses every change; then with TGOS's link, where the folder takes no new file."""
    name, line = "tgos-greenboot-motd.conf", "/etc/motd.d/boot-status"
    v.out(f"ln -sf /dev/null /etc/tmpfiles.d/{name}")
    v.update("good")
    v.restart()
    v.runs("good", "an update that works")
    v.out(f"[ ! -L {line} ] || rm {line}; echo x >{line}; chattr +i {line}")
    for n in range(6):
        v.restart()
        v.r.say(f"--- without the link, start {n + 1}: {v.names()}; greenboot's check: {v.out('systemctl show -P ActiveState greenboot-healthcheck.service')}; "
                + v.out("grub2-editenv - list | grep boot_counter"))
        if not v.names().startswith("*good"):
            break
    v.r.check(v.names().startswith("*older"), "without the link the PC goes back to the version before, although the update works")
    v.r.say("--- " + v.out("/usr/libexec/tgos/tgos-failed-updates status"))
    v.revert("base")
    v.start()
    v.out(f"rm -f /etc/tmpfiles.d/{name}; cat >/etc/tmpfiles.d/{name} <<'EOF'\n{(ec.REPO / 'image/files/usr/lib/tmpfiles.d' / name).read_text()}EOF")
    v.restart()
    v.runs("older", "with the link, and with room")
    v.out("chattr +i /etc/motd.d; echo x >/etc/motd.d/another")
    for _ in range(5):
        v.restart()
        v.runs("older", "with the link, and without room for a file")
    v.r.say("--- " + v.out("ls -l /etc/motd.d; cat /run/motd.d/boot-status"))
    # What a person sees who logs in: pam_motd, asked by sshd.
    said = v.out("mkdir -p -m 700 /root/.ssh /run/lab; ssh-keygen -q -t ed25519 -N '' -f /run/lab/key <<<y >/dev/null; cat /run/lab/key.pub >>/root/.ssh/authorized_keys; "
                 "systemctl start sshd; ssh -tt -i /run/lab/key -o StrictHostKeyChecking=no root@localhost </dev/null 2>&1 | grep -a -i greenboot")
    v.r.check(said.count("status is GREEN") == 1, f"the login shows the line once: {said}")
    v.update("good")
    v.restart()
    v.runs("good", "an update arrives")


@case("2.2 1.1")
def a_broken_update_after_a_start_without_a_check(v: SoftEdge):
    """The disk is full at a start, so greenboot does not check it. There is room again, and in the same session comes an update that never starts. It has to
    get starts of its own, and be told and skipped afterward (KI-253). LAB_PROGRAM: a tgos-failed-updates to try instead of the image's."""
    line, mine = "/etc/motd.d/boot-status", os.environ.get("LAB_PROGRAM")
    v.out("ln -sf /dev/null /etc/tmpfiles.d/tgos-greenboot-motd.conf")
    v.update("good")                                       # with a single version on the PC nothing is counted
    v.restart()
    v.runs("good", "two versions on the PC")
    v.out(f"[ ! -L {line} ] || rm {line}; echo x >{line}; chattr +i {line}")
    v.restart()
    v.r.say(f"--- greenboot's check: {v.out('systemctl show -P ActiveState greenboot-healthcheck.service')}; {v.out('grub2-editenv - list | xargs')}")
    v.out(f"chattr -i {line}")
    v.update("hang")
    if mine:
        v.out(f"base64 -d <<'EOF' | gzip -d >/run/lab-program\n{base64.b64encode(gzip.compress(Path(mine).read_bytes())).decode()}\nEOF\nchmod 755 /run/lab-program; "
              "mount --bind /run/lab-program /usr/libexec/tgos/tgos-failed-updates")
    v.ssh("systemctl reboot --no-block", 30)
    starts = v.until_login()
    v.r.check(starts == ["stopped"] * 4 + ["login"], f"the update got four starts: {starts}")
    v.runs("good", "the version before runs again")
    said = v.out("/usr/libexec/tgos/tgos-failed-updates status; cat /run/tgos/update-notice.json")
    v.r.check("count_ended" in said, f"and the person is told, and updates skip it: {said}")


@case("2.2 1.7")
def full_disk_at_the_restart(v: SoftEdge):
    """The disk fills up after the update is loaded: writing it into the boot menu happens at the shutdown."""
    v.update("good")
    v.fill("/var", 0)
    v.restart()
    now = v.names().split(" | ")[0].strip("*+")
    v.r.check(now in ("older", "good"), f"{now} runs")
    v.runs(now, "after a restart with a full disk")
    is_told(v) if now == "older" else person_sees(v)
    v.empty("/var")
    if now != "good":
        v.update("good")
        v.restart()
    v.runs("good", "with room again the update runs")


@case("1.1 2.1")
def cuts_while_the_update_loads(v: SoftEdge):
    """Power losses at random moments of the daily update, before any restart."""
    v.serve("kernel")
    for n in range(v.rounds * 2):
        v.ssh("systemctl start --no-block uupd.service", 30)
        t = v.rng.uniform(0.5, 115)
        time.sleep(t)
        now = v.out("ls /run/ostree/staged-deployment 2>/dev/null")
        v.cut()
        v.start()
        v.runs("older", f"cut {n + 1}, {t:.0f} s into the update{' (it was loaded)' if now else ''}")
    v.update("kernel")
    v.restart()
    v.runs("kernel", "the update arrives after all")
    v.r.say(v.out("ostree admin status; ls /boot/ostree /ostree/deploy/default/deploy; df -h /boot | tail -1"))


def boot_blocks(disk: Path) -> bytes:
    """Where the /boot partition's data lies on this machine's disk: the same for two copies when /boot is the same in both."""
    end, at, found = 5425152 * 512, 0, []                   # the end of partition 2 (install-disk.sh)
    with (disk / "disk.raw").open("rb") as f:
        while at < end:
            answer = bytearray(struct.pack("=QQIIII", at, end - at, 0, 0, 2000, 0) + bytes(2000 * 56))
            fcntl.ioctl(f, 0xC020660B, answer)              # FS_IOC_FIEMAP
            count = struct.unpack_from("=I", answer, 20)[0]
            if not count:
                break
            found.append(bytes(answer[32:32 + count * 56]))
            logical, _, length = struct.unpack_from("=QQQ", answer, 32 + (count - 1) * 56)
            at = logical + length
    return hashlib.sha256(b"".join(found)).digest()


def film(v: SoftEdge, act, every: float = 0.1, at_least: float = 1.5) -> list[tuple[float, Path]]:
    """ACT(v) with copies of the disk: each is what a power loss at that moment leaves. Looks every so many seconds and keeps each copy whose
    /boot differs from the one before, and one every AT_LEAST seconds."""
    shots, done, begin, seen = [], threading.Event(), time.time(), 0

    def shoot():
        nonlocal seen
        was = None
        while not done.is_set():
            path = v.pc.disk.with_name(f"{v.pc.disk.stem}-shot{seen:04d}")
            t = time.time() - begin
            v.pc.copy_now(path)
            seen, now = seen + 1, boot_blocks(path)
            if now != was or t - shots[-1][0] > at_least:
                shots.append((t, path))
                was = now
            else:
                drop(path)
            done.wait(max(0.0, every - (time.time() - begin - t)))
    thread = threading.Thread(target=shoot)
    thread.start()
    try:
        act(v)
    finally:
        done.set()
        thread.join()
    v.r.say(f"--- {seen} looks in {time.time() - begin:.0f} s, {len(shots)} moments kept")
    return shots


def judge(v: SoftEdge, shots: list[tuple[float, Path]], works: set[str], second_cut: bool) -> None:
    """A PC with each of these disks comes to its login by itself, in a version that works, and stays there. SECOND_CUT: after another cut in
    the first seconds of that start."""
    bad = 0
    for t, path in shots:
        v.pc.back_to(path)
        drop(path)
        v.pc.starts.clear()
        how = v.pc.start()
        if second_cut and how == "runs":
            time.sleep(v.rng.uniform(0, 7))
            if v.pc.running():
                v.cut()
            else:
                v.pc.ended()
            v.pc.start()
        try:
            v.until_login()
            first = v.names()
            starts, v.pc.starts = list(v.pc.starts), []
            v.restart()
            then = v.names() if v.pc.running() else "does not start"
            good = first.split(" | ")[0].strip("*+") in works and then.split(" | ")[0] == "*" + first.split(" | ")[0].strip("*+") and "*" in first.split(" | ")[0]
        except Failed as exc:
            good, first, then, starts = False, f"{exc}", "", list(v.pc.starts)
        bad += not good
        v.r.say(f"{'ok ' if good else 'BAD'} cut at {t:6.2f} s: starts {', '.join(starts)}: {first}; the next start: {then}")
        if not good:
            v.r.say(v.out("journalctl -b --no-pager -o short-monotonic -u 'greenboot*' -u 'tgos-*' | grep -vE 'pids.max|disk does not exist' | tail -40"))
        v.pc.kill()
    v.r.check(shots and not bad, f"{len(shots)} moments of a power loss{', each with a second one' if second_cut else ''}: {bad} end badly")


def filmed(name: str, works: set[str], second_cut: bool):
    def f(v: SoftEdge) -> None:
        v.update(name)

        def act(v):
            v.ssh("systemctl reboot --no-block", 30)
            v.until_login()
            v.restart()
        shots = film(v, act)
        v.pc.kill()
        judge(v, shots, works, second_cut)
    f.__doc__ = f"The power goes at every moment from the restart into \"{name}\" to the end of the start after it."
    return f


for _name, _works in (("kernel", {"older", "kernel"}), ("hang", {"older"}), ("fails", {"older"})):
    case("1.1 1.7", f"every-moment-of-{_name}")(filmed(_name, _works, False))
    case("1.1 1.7", f"every-moment-of-{_name}-and-again")(filmed(_name, _works, True))


@case("everything at once")
def random_lives(v: SoftEdge):
    """Lives of PCs: updates that work and do not, packages, ways back, full disks, a network that goes, restarts and power losses, in any order.
    After each step the PC must come to a login by itself, and after each life the next good update must arrive."""
    for life in range(v.rounds):
        v.revert("base")
        v.start()
        for step in range(v.rng.randint(6, 14)):
            what = v.rng.choices(STEPS, [s[2] for s in STEPS])[0]
            v.r.say(f"--- life {life + 1}, step {step + 1}: {what[0]}")
            v.pc.starts.clear()
            what[1](v)
            if v.pc.outer is None or not v.pc.running() or v.out("systemctl is-system-running") in ("stopping", ""):
                v.until_login()
            else:
                v.up()
            v.r.check(v.pc.starts.count("stopped") <= 9 and not {"menu", "firmware"} & set(v.pc.starts), f"at the login ({v.names()}; starts: {', '.join(v.pc.starts) or 'none'})")
        v.pc.starts.clear()
        net(v, down=False, cut_at=None, hold_at=None, status=0)
        cable(v.pc.netns, 0, True)
        for folder in ("/var", "/boot"):
            v.empty(folder)
        v.out("systemctl stop uupd.service", 700)
        v.serve("newer")
        for _ in range(3):
            daily(v)
            v.restart()
            if v.names().startswith("*newer"):
                break
        v.r.check(v.names().startswith("*newer"), f"life {life + 1}: the next good update arrives ({v.names()})")
        v.runs_now(f"life {life + 1}: and runs")


def by_hand(command: str, limit: int = 1500):
    return lambda v: v.r.say("    " + v.out(f"{command} 2>&1 | tail -2", limit).replace("\n", "\n    ")[-400:])


def part_of_an_update(v: SoftEdge) -> None:
    v.ssh("systemctl reset-failed uupd.service; systemctl start --no-block uupd.service", 30)
    time.sleep(v.rng.uniform(0, 130))


def update_and_cut(v: SoftEdge) -> None:
    part_of_an_update(v)
    v.cut()
    v.pc.start()


def cuts_at_a_restart(v: SoftEdge) -> None:
    v.r.say("    " + v.random_cuts())


def second_entry(v: SoftEdge) -> None:
    v.off()
    v.pc.start(1 if len(v.pc_entries()) > 1 else None)


def bad_net(v: SoftEdge) -> None:
    net(v, **v.rng.choice([{"down": True}, {"down": False}, {"status": 500}, {"status": 0}, {"cut_at": v.rng.randrange(GIB)}, {"cut_at": None}]))


STEPS = [
    ("another version is published", lambda v: v.r.say("    " + (n := v.rng.choice(["good", "newer", "hang", "hang", "fails", "fails", "kernel", "big"])) + v.serve(n)[:0]), 5),
    ("the daily update", lambda v: daily(v), 5),
    ("bootc upgrade", by_hand("bootc upgrade"), 1),
    ("rpm-ostree install cowsay", by_hand("rpm-ostree install cowsay"), 1),
    ("rpm-ostree uninstall cowsay", by_hand("rpm-ostree uninstall cowsay"), 1),
    ("rpm-ostree cleanup -p", by_hand("rpm-ostree cleanup -p"), 0.5),
    ("tgos-updates back", by_hand("printf 'y\\ny\\n' | /usr/libexec/tgos/tgos-failed-updates back"), 1.5),
    ("a restart", lambda v: v.restart(), 5),
    ("power losses around a restart", cuts_at_a_restart, 4),
    ("a power loss in the middle of an update", update_and_cut, 1.5),
    ("a restart in the middle of an update", lambda v: (part_of_an_update(v), v.restart()), 1),
    ("the second entry is chosen", second_entry, 1.5),
    ("the disk is full", lambda v: v.fill("/var", v.rng.choice([0, 50 << 20, 700 << 20])), 0.7),
    ("the disk has room", lambda v: v.empty("/var"), 1),
    ("/boot is full", lambda v: v.fill("/boot", v.rng.choice([0, 100 << 20])), 0.7),
    ("/boot has room", lambda v: v.empty("/boot"), 1),
    ("the network", bad_net, 1),
]


def one(a, name: str, slot: int, base: Path, store: Path) -> tuple[str, bool, float]:
    f, numbers = CASES[name]
    begin, netns = time.time(), f"tgospc{slot}"
    MINE.add(netns)
    r = ec.Report(OUT / f"{name}.txt")
    pc = Pc(base.parent / f"pc{slot}", a.initrd, network(store, netns), netns)
    v = SoftEdge(r, pc, base, a.rounds, random.Random(f"{a.seed}-{name}"))
    r.say(f"{name}: cases {numbers}. UNIT, soft PC (lab/cloud/pc.py). {time.strftime('%F %TZ', time.gmtime())}, seed {a.seed}")
    try:
        v.revert("base")
        v.start()
        f(v)
    except (Failed, subprocess.SubprocessError, OSError, RuntimeError, AssertionError) as exc:
        r.check(False, f"the case ended early: {exc}\n{traceback.format_exc(limit=-4)}")
    finally:
        pc.kill()
        r.say(f"starts: {', '.join(pc.starts)}")
        r.say(f"RESULT: {'FAIL' if r.bad or not r.good else 'PASS'} ({r.good} checks passed, {r.bad} failed, {time.time() - begin:.0f} s)")
        if not (r.bad and a.keep):
            drop(pc.disk)
    return name, bool(r.good and not r.bad), time.time() - begin


def stop(*_) -> None:
    """The PCs end with this program."""
    for name in MINE:
        for pid in sh("ip", "netns", "pids", name, check=False).split() + sh("ip", "netns", "pids", name + "-net", check=False).split():
            os.kill(int(pid), signal.SIGKILL)
    os._exit(1)


def main() -> int:
    signal.signal(signal.SIGTERM, stop)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="do", required=True)
    sub.add_parser("list")
    for do in ("run", "shell"):
        p = sub.add_parser(do)
        p.add_argument("--store", type=Path, required=True)
        p.add_argument("--disk", type=Path, required=True)
        p.add_argument("--initrd", type=Path, required=True)
        p.add_argument("--jobs", type=int, default=3)
        p.add_argument("--rounds", type=int, default=5)
        p.add_argument("--seed", type=int, default=int(time.time()))
        p.add_argument("--keep", action="store_true", help="keep the disk of a case that failed")
        p.add_argument("--slot", type=int, default=0, help="the first PC's number; two runs at once need different ones")
        p.add_argument("cases", nargs="*")
    a = ap.parse_args()
    if a.do == "list":
        print("\n".join(f"{n:55} {c[1]}" for n, c in CASES.items()))
        return 0
    if a.do == "shell":
        MINE.add(f"tgospc{a.slot}")
        store = network(a.store, f"tgospc{a.slot}")
        pc = Pc(a.disk.parent / f"pc{a.slot}", a.initrd, store, f"tgospc{a.slot}")
        pc.back_to(a.disk)
        t = time.time()
        print(pc.start(), pc.settle(), f"{time.time() - t:.1f} s", pc.menu(), f"nsenter -t {pc.pid} -m -p -u -i -n --root --wdns=/ bash", flush=True)
        try:
            pc.outer.wait()
        finally:
            pc.kill()
        return 0
    names = list(CASES) if a.cases == ["all"] else a.cases
    if unknown := set(names) - set(CASES):
        raise SystemExit(f"no such case: {', '.join(sorted(unknown))}")
    free, results = [a.slot + n for n in range(a.jobs)], []

    def go(name):
        slot = free.pop()
        try:
            return one(a, name, slot, a.disk, a.store)
        finally:
            free.append(slot)
    with ThreadPoolExecutor(a.jobs) as pool:
        for name, good, took in pool.map(go, names):
            results.append(good)
            print(f"{'pass' if good else 'FAIL'}  {name} ({took:.0f} s)", flush=True)
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
