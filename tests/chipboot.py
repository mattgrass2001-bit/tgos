"""softboot's PC with a security chip and both modes: a Protected Gaming Mode start that the chip doesn't record ends in the real `tgos-cannot-measure.sh`, and a start whose check passes runs the real
`tgos mode --after-check` (KI-535, D-460). For tests/test_chip_starts.py, and by hand for the long walks with power losses:

  PYTHONPATH=src:tests python3 tests/chipboot.py [--grub KIND] [--no-driver N] [--cuts] [--back] [--pin VERSION] [--first VERSION] [--script FILE] UPDATE...

The versions are O (0.1.10, which has neither the way out nor the note; its own program is in tests/fixtures), A, N and M, each newer than the one before. --no-driver: the kernel of this version finds no chip. --pin: this version stays in the boot menu, below the two that an update leaves there.
GRUB comes in three kinds: "static" is bootupd's menu, where TGOS's part of custom.cfg reads the chosen entry last; "mkconfig" is grub2-mkconfig's, where 08_fallback_counting comes after the choice and the end of a count goes over it;
"nocount" has no greenboot part or cannot write its environment.

UNIT: no kernel, no GRUB, no greenboot and no systemd run here.
"""
from __future__ import annotations

import argparse
import collections
import contextlib
import io
import itertools
import os
import re
import subprocess
import sys
import tempfile
import time
import types
from collections import deque
from pathlib import Path

import softboot as sb
from softboot import REPO, SUCCESS, PowerLoss, checksum, digest

from tgos import bootentries as be
from tgos import mode as md

CANNOT_MEASURE = REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-cannot-measure.sh"
VERSIONS, OLD, KINDS = "OANM", "O", ("static", "mkconfig", "nocount")


def word(version: str, folder: int) -> str:
    return f"ostree=/ostree/boot.{folder}/default/{checksum(version)}/0"


class Initramfs:
    """The real script against a made-up /boot. The same PC gives the same answer, so each case runs once."""

    def __init__(self, folder: Path, grub: str, script: Path = CANNOT_MEASURE):
        self.folder, self.grub, self.known, self.boot = folder, grub, {}, folder / "boot"
        (bin_ := folder / "bin").mkdir()
        for name, does in (("mount", f'rmdir "${{!#}}"; ln -s {self.boot} "${{!#}}"'), ("umount", 'rm "$1"; mkdir "$1"'), *((n, "") for n in ("blockdev", "sleep", "plymouth", "timeout"))):
            (bin_ / name).write_text(f"#!/bin/bash\n{does}\n")
            (bin_ / name).chmod(0o755)
        (folder / "chips/tpmrm0").mkdir(parents=True)
        for name in ("1234-abcd", "TPM2"):                                               # the disk with /boot, by its UUID, and the firmware's table
            (folder / name).write_text("x")
        text = script.read_text()
        for name, new in (("TPM2_TABLE", folder / "TPM2"), ("CMDLINE", folder / "cmdline"), ("CHIPS", "$MADE_UP_CHIPS"), ("FSTAB", "/nonexistent"), ("DEVICES", folder), ("BOOT", folder / "at"), ("SCREEN", folder / "screen"), ("SHOWN", 0), ("SHOWN_AGAIN", 0)):
            text, n = re.subn(rf"^{name}=\S+", f"{name}={new}", text, flags=re.M)
            assert n == 1, name
        (folder / "script").write_text(text.replace('[ -b "$device" ]', '[ -e "$device" ]').replace("> /dev/kmsg", f"> {folder / 'kmsg'}"))

    def run(self, env: dict, menu: list, folder: int, general: list, booted: str, there: bool) -> tuple[dict, str, list]:
        """What it leaves: GRUB's environment, its words on the screen, and which folder of ostree each General entry names."""
        key = tuple(env.items()), tuple(menu), folder, tuple(general), booted, there
        if key not in self.known:
            at = self.folder / "at"
            subprocess.run(["rm", "-rf", self.boot, at], check=True)
            for d in (self.boot / "grub2", self.boot / "loader/entries", at):
                d.mkdir(parents=True)
            for n, v in enumerate(reversed(menu), 1):
                (self.boot / f"loader/entries/ostree-{n}.conf").write_text(f"title {v}\nversion {n}\noptions root=UUID=x rw {word(v, folder)} tgos.mode=protected\n")
            custom = self.boot / "grub2/custom.cfg"
            if general:
                custom.write_text(be.render_block([be.GeneralEntry(f"{be.ENTRY_ID_PREFIX}{n}", f"TGOS {v}", "x.conf", f"/{v}/vmlinuz", [f"/{v}/i.img"], f"root=UUID=x rw {word(v, f)} tgos.mode=general", [], n) for n, (v, f) in enumerate(general)]))
            (self.boot / "grub2/grub.cfg").write_text("### BEGIN /etc/grub.d/00_header ###\n" if self.grub == "mkconfig" else "set timeout=1\n")
            (self.boot / "grub2/grubenv").write_bytes(md.render_grubenv(env))
            (self.folder / "cmdline").write_text(f"BOOT_IMAGE=(hd0,gpt2)/v root=UUID=x rw boot=UUID=1234-abcd {word(booted, folder)} tgos.mode=protected\n")
            r = subprocess.run(["bash", self.folder / "script"], capture_output=True, text=True, timeout=60, env={"PATH": f"{self.folder / 'bin'}:/usr/bin:/bin", "SERVICE_RESULT": "exit-code", "EXIT_STATUS": "1",
                                                                                                                "MADE_UP_CHIPS": str(self.folder / ("chips" if there else "none"))})
            assert (r.returncode, r.stderr) == (0, ""), r
            data, cfg = (self.boot / "grub2/grubenv").read_bytes(), custom.read_text() if general else ""
            assert len(data) == 1024
            self.known[key] = md.parse_grubenv(data), (self.folder / "screen").read_text().strip(), [(v, 0 if word(v, 0) in cfg else 1) for v, _ in general]
        return self.known[key]


def program_of_0_1_10(folder: Path):
    """The published version's own `tgos-failed-updates`, as it is at the tag v0.1.10 (a checkout on GitHub brings no tags)."""
    now, sb.SCRIPT = sb.SCRIPT, REPO / "tests/fixtures/tgos-failed-updates-0.1.10"
    try:
        return sb.program()
    finally:
        sb.SCRIPT = now


class Environment(type(Path())):
    """The path of GRUB's environment, with this PC's words in it."""

    def read_bytes(self):
        return md.render_grubenv(self.pc.env)


class PC(sb.PC):
    """`folder` is the other of ostree's two names (boot.0, boot.1) after each writing of the boot menu; `general` has the General entries as TGOS wrote them last: a version, and the folder that they name."""

    def __init__(self, menu, initramfs: Initramfs, no_driver=(), pins=()):
        super().__init__({v: "ok" for v in VERSIONS}, menu, pins=pins)
        self.initramfs, self.no_driver, self.chip, self.folder = initramfs, no_driver, "ok", 0
        self.mode = self.measured = None
        self.programs = {False: self.fu}
        if OLD in menu:
            self.programs[True] = old = program_of_0_1_10(initramfs.folder)
            for name in ("run", "ask", "log", "OSTREE_BOOTED", "STAGED", "LOCKED", "boot_writable", "checked_now", "load", "save", "tell", "ran_before", "tries", "unchecked_file", "updated_from"):
                setattr(old, name, getattr(self.fu, name))
        self.fu.GRUBENV = Environment("/boot/grub2/grubenv")
        self.fu.GRUBENV.pc = self
        self.said, self.general, self.shown = "", self.fresh(), None

    def fresh(self) -> list:
        return [(v, self.folder) for v in self.menu]

    def regenerate(self):
        if self.general != self.fresh():
            self.write()
            self.general = self.fresh()

    def rollback(self):
        super().rollback()
        self.folder ^= 1

    def run(self, cmd, timeout=30):
        if cmd[:3] == ["/usr/bin/tgos", "bootentries", "regenerate"]:
            self.regenerate()
            return ""
        said = super().run(cmd, timeout)
        if cmd[:3] == ["ostree", "admin", "set-default"]:
            self.folder ^= 1
        return said

    def on_disk(self):
        return *self.state(), tuple((v, (f - self.folder) % 2) for v, f in self.general), self.chip

    def restore(self, s, writes_left=None):
        menu, env, listed, rolled_back, self.kept, self.damaged, general, chip = s
        self.off()
        self.menu, self.env, self.listed, self.rolled_back = list(menu), dict(env), [dict(x) for x in listed], rolled_back
        self.general, self.folder, self.chip, self.writes_left = list(general), 0, chip, writes_left
        self.fu.STAGED.there = self.fu.LOCKED.there = False
        self.mode, self.measured, self.said = None, None, ""

    def silent(self) -> bool:
        return self.chip == "silent" or self.booted in self.no_driver

    def chosen_by_grub(self) -> tuple[int, str]:
        kind, asked = self.initramfs.grub, self.env.get("next_entry", "")
        self.shown = self.env.pop("menu_show_once_timeout", None)                         # how long this menu stands, for once (the base's 14_menu_show_once)
        if kind == "mkconfig" and asked:
            self.set(next_entry="")
        entry = 0 if kind == "nocount" else self.grub()
        if kind != "mkconfig" and asked and self.general:                                 # TGOS's part of the menu reads it, and there is none without a General entry
            self.set(next_entry="")
        elif kind == "mkconfig" and entry:
            asked = ""
        n = re.fullmatch(rf"{be.ENTRY_ID_PREFIX}(\d+)", asked)
        if n and int(n[1]) < len(self.general):
            return int(n[1]), "general"
        return (0 if asked and self.general else entry), "protected"

    def start(self, choice=None):
        """CHOICE: None, or a person's in the boot menu: a number for the versions, "general" for General mode of the first one."""
        self.off()
        self.measured, self.said = None, ""
        entry, self.mode = self.chosen_by_grub()
        if choice is not None:
            entry, self.mode = (0, "general") if choice == "general" else (choice, "protected")
        if self.mode != "general":
            if entry >= len(self.menu):
                return "firmware"
            self.booted = self.menu[entry]
        else:                                                                             # by its place among the General entries: after a power loss there may be more of them than versions
            self.booted, folder = self.general[entry]
            if folder != self.folder or self.booted not in self.menu:
                return "leads nowhere"                                                    # the emergency shell: ostree has no such folder anymore
        old = self.booted == OLD
        self.fu = self.programs[old]
        before, self.rolled_back = self.rolled_back is True, self.rolled_back and "earlier"
        said = "INFO  greenboot            > Rollback successful"
        self.last_said = said if before else "", said if self.rolled_back else ""
        if self.mode == "protected":
            self.measured = self.chip == "ok" and self.booted not in self.no_driver
            if not self.measured:
                if not old:
                    env, self.said, general = self.initramfs.run(self.env, self.menu, self.folder, self.general, self.booted, self.chip != "silent" and self.booted not in self.no_driver)
                    if general != self.general:
                        self.write()
                        self.general = general
                    if env != self.env:
                        self.write()
                        self.env = dict(env)
                return "restarts"
        if self.mode == "general" and self.env.get("next_entry", "").startswith(be.ENTRY_ID_PREFIX):
            self.unset("next_entry")                                                      # tgos-bootentries.service, before greenboot's check
        self.regenerate()
        if not old:
            with self.as_the_system():
                md.boot_sync(None, None, None)
        self.tgos("unfinalized")
        r = self.check(before)
        if r == "healthy" and not old:
            with self.as_the_system():
                md.after_check(None, None, None, None, silent=self.silent, table=sb.Mark(True), chosen=sb.Mark(False))
        return r

    @contextlib.contextmanager
    def as_the_system(self):
        """tgos.mode's own code with this PC's boot menu and environment."""
        def regenerate(*_, **__):
            self.regenerate()
            return types.SimpleNamespace(notes=[], changed=False, deployments=[], general=[{"id": f"{be.ENTRY_ID_PREFIX}{n}", "title": v} for n, (v, _) in enumerate(self.general)])

        def write(path, env, remount=None):
            self.write()
            self.env = dict(env)
            return []

        def status(*_, **__):
            return {"up_to_date": self.general == self.fresh(), "errors": [], "default_entries": [{"title": v, "tgos_mode": "protected", "options": f"root=UUID=x {word(v, self.folder)}"} for v in self.menu]}

        ours = (be, "status", status), (be, "regenerate", regenerate), (md, "read_grubenv", lambda path: dict(self.env)), (md, "write_grubenv", write), \
            (md, "_read_cmdline", lambda path: f"{word(self.booted, self.folder)} tgos.mode={self.mode}"), (md, "grubenv_path", lambda boot: None)
        theirs = [(where, name, getattr(where, name)) for where, name, _ in ours]
        try:
            for x in ours:
                setattr(*x)
            yield
        finally:
            for x in theirs:
                setattr(*x)

    def choose_general(self):
        with self.as_the_system():
            md.select("general", Path("/nonexistent"), None, None, silent=self.silent)

    def back(self):
        if self.booted != OLD:
            return super().back()
        with contextlib.redirect_stdout(io.StringIO()):                                   # 0.1.10's plan names the version by its checksum
            what = self.fu.plan(self.fu.status(), {e["digest"] for e in self.listed})
            return isinstance(what, dict) and self.fu.back_now(sb.digest_of(what["bad"]), what["good"]["checksum"]) == 0

    def shut_down(self, load=None, written=True, locked=False):
        menu = list(self.menu)
        super().shut_down(load, written, locked)
        if self.menu != menu:
            self.folder ^= 1
        self.regenerate()                                                                 # after ostree has written its menu: a power loss in between leaves the old folder's name


def walk(folder: Path, first="A", updates=("N",), no_driver=(), grub="static", chip_changes=2, power_cuts=False, back=False, seconds=1e9, script=CANNOT_MEASURE, until_endless=False, pins=()) -> dict:
    """Every state in which a PC can be left, from a first healthy start on, and from each of them whether it comes to a running system by itself ("endless": it doesn't within 40 starts), and, with a chip that works,
    into Protected Gaming Mode within five whole sessions ("stays general").

    What can happen: the chip refuses, is silent or works again (CHIP_CHANGES times); a start by itself, with another version chosen in the menu, or with General mode chosen there; in a session: a restart
    with any of UPDATES loaded, with General mode chosen, or after `ujust tgos-updates back`; with POWER_CUTS the power goes before any one of the writes of all of that, in up to three starts in a row before one passes the check."""
    pc = PC(list(first), Initramfs(folder, grub, script), no_driver, pins)
    assert pc.start() == "healthy"
    pc.shut_down()
    begin = pc.on_disk(), 0, 0
    came_from, queue, endless, general, longest, since = {begin: None}, deque([begin]), [], [], 0, time.time()

    def way(s) -> list[str]:
        steps = []
        while came_from[s]:
            s, step = came_from[s]
            steps.append(step)
        return steps[::-1]

    def by_itself(s) -> tuple[bool, list]:
        pc.restore(s)
        said = []
        while len(said) < 40:
            r = pc.start()
            said.append((pc.booted, pc.mode, r, *pc.said.splitlines()[-1:]))
            if r == "healthy":
                return True, said
        return False, said

    while queue and time.time() - since < seconds and not (until_endless and endless):
        s = queue.popleft()
        disk, cut, changes = s
        well, said = by_itself(disk)
        if not well:
            endless.append((way(s), said[:9]))
            continue
        longest = max(longest, len(said))
        if disk[-1] == "ok" and set(disk[0]) - set(no_driver):
            for _ in range(5):
                pc.shut_down()
                if not any(pc.start() == "healthy" for _ in range(40)):
                    endless.append((way(s), [(pc.booted, pc.mode, "in a later session")]))
                    break
            if not pc.measured:
                general.append((way(s), (pc.booted, pc.mode)))

        def reach(step, s2):
            if s2 not in came_from:
                came_from[s2] = s, step
                queue.append(s2)

        for chip in {"ok", "refuses", "silent"} - {disk[-1]} if changes < chip_changes else ():
            reach(f"chip: {chip}", ((*disk[:-1], chip), cut, changes + 1))
        for choice in (None, *range(1, len(disk[0])), *(("general",) if disk[4] else ())):
            for n in itertools.count():
                pc.restore(disk, n)
                try:
                    r = pc.start(choice)
                except PowerLoss:
                    if power_cuts and cut < 3 and not (pc.checked and pc.env.get(SUCCESS) == "1"):
                        reach(f"start ({choice or 'by itself'}): power loss in {pc.booted or 'GRUB'} before write {n + 1}", (pc.on_disk(), cut + 1, changes))
                    continue
                break
            step = f"start ({choice or 'by itself'}): {pc.booted} {pc.mode} {r} {' '.join(pc.said.splitlines()[1:2])}".strip()
            if r != "healthy":
                if cut + (choice is not None) <= 3:
                    reach(step, (pc.on_disk(), cut + (choice is not None), changes))
                continue
            reach(f"{step}; reset button", (pc.on_disk(), 0, changes))
            session, runs, mode, checked, journal = pc.on_disk(), pc.booted, pc.mode, pc.checked, list(pc.journal)

            def again(writes_left=None):
                pc.restore(session, writes_left)
                pc.booted, pc.mode, pc.checked, pc.journal, pc.fu = runs, mode, checked, list(journal), pc.programs[runs == OLD]

            refused = {e["digest"] for e in pc.listed}
            for load, by_hand in itertools.product((None, *(u for u in updates if sb.NUMBER[u] > sb.NUMBER[runs] and digest(u) not in refused)), (False, True)):
                step2 = f"{step}; {'General mode chosen; ' if by_hand else ''}restart{f', {load} loaded' if load else ''}"
                for n in itertools.count():
                    again(n)
                    try:
                        if by_hand:
                            pc.choose_general()
                        pc.shut_down(load)
                    except PowerLoss:
                        if power_cuts:
                            reach(f"{step2}: power loss before write {n + 1}", (pc.on_disk(), 0, changes))
                        continue
                    reach(step2, (pc.on_disk(), 0, changes))
                    break
            if back:
                again()
                if pc.back():
                    pc.shut_down()
                    reach(f"{step}; tgos-updates back; restart", (pc.on_disk(), 0, changes))
    return {"states": len(came_from), "not visited": len(queue), "script runs": len(pc.initramfs.known), "longest": longest, "endless": endless, "stays general": general}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("updates", nargs="+", choices=list(VERSIONS))
    ap.add_argument("--grub", choices=KINDS, default="static")
    ap.add_argument("--first", choices=list(VERSIONS), default="A")
    ap.add_argument("--no-driver", nargs="*", default=[])
    ap.add_argument("--cuts", action="store_true")
    ap.add_argument("--back", action="store_true")
    ap.add_argument("--pin", nargs="*", default=[])
    ap.add_argument("--chip-changes", type=int, default=2)
    ap.add_argument("--script", type=Path, default=CANNOT_MEASURE)
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(dir="/dev/shm" if os.access("/dev/shm", os.W_OK) else None) as d:                   # faster
        r = walk(Path(d), a.first, a.updates, a.no_driver, a.grub, a.chip_changes, a.cuts, a.back, script=a.script, pins=a.pin)
    print(" ".join(sys.argv[1:]) + ":", *(f"{k} {len(v) if isinstance(v, list) else v}," for k, v in r.items()))
    for (version, words), n in collections.Counter((end[-1][0], end[-1][-1]) for _, end in r["endless"]).items():
        print(f"  endless, {n} times in {version}: {words}")
    for what in ("endless", "stays general"):
        for steps, end in sorted(r[what], key=lambda x: len(x[0]))[:3]:
            print(f"  {what}:", *steps, f"-> {end}", sep="\n    ")
    return 1 if r["endless"] else 0


if __name__ == "__main__":
    sys.exit(main())
