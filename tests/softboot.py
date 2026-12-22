"""A PC's starts, in memory: GRUB's part of greenboot, greenboot itself, ostree's boot menu, and the real `tgos-failed-updates`.

Used by tests/test_edge_recovery.py to walk through every order of power losses, broken versions, menu choices and updates. Each write to
the disk (GRUB's environment, the boot menu, TGOS's list) is one step, and the power can go right before any of them.

What stands in for the other programs follows their sources, which are kept in evidence/fixes/boot-counting/sources/:
  grub()        v0.16.7-08_greenboot.cfg; saves_success=False is the fragment of 0.16.4 and 0.16.5 as bootupd glues it, which saves no
                boot_success (that directory's README.md, fact 2)
  check()       v0.16.7-main.rs, health_check
  rollback()    `bootc rollback`: a swap of the first two entries (fact 6)
  shut_down()   v0.16.7-main.rs, SetRollbackTrigger; ostree's finalization keeps the loaded and the running deployment

UNIT: no kernel, no GRUB and no greenboot run here.
"""
import importlib.machinery
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-failed-updates"

ID, FALLBACK, COUNT, SUCCESS = "greenboot_next_deployment_id", "fallback", "boot_counter", "boot_success"


class PowerLoss(BaseException):
    pass


class Mark:
    """A file of which only the existence counts."""

    def __init__(self, exists=False):
        self.there = exists

    def exists(self):
        return self.there


def program():
    sys.dont_write_bytecode, old = True, sys.dont_write_bytecode
    try:
        loader = importlib.machinery.SourceFileLoader("failed_updates_boot", str(SCRIPT))
        m = importlib.util.module_from_spec(importlib.util.spec_from_loader("failed_updates_boot", loader))
        loader.exec_module(m)
        return m
    finally:
        sys.dont_write_bytecode = old


def digest(name):
    return "sha256:" + name.encode().hex().ljust(64, "0")


class PC:
    """kinds: what a version does at a start:
         ok      starts, and greenboot's check passes
         dies    never reaches greenboot (a panic, an emergency shell, a hang, a protected start that stops)
         fails   greenboot's check fails
         noload  GRUB cannot load its kernel
    The state that survives a restart is `state()`: the boot menu, GRUB's environment, TGOS's list, and whether the last start's journal
    says "Rollback successful"."""

    def __init__(self, kinds, menu, env=(), listed=(), rolled_back=False, saves_success=True):
        self.kinds, self.saves_success = dict(kinds), saves_success
        self.menu, self.env = list(menu), dict(env)
        self.listed, self.rolled_back = [dict(e) for e in listed], rolled_back
        self.rollback_fails = False                         # ostree cannot write the boot menu (/boot is full, for one)
        self.writes_left = None                             # the power goes before the write after this many; None: it stays on
        self.off()
        fu = self.fu = program()
        fu.run = self.run
        fu.log = lambda prio, msg: self.logged.append((prio, msg))
        fu.OSTREE_BOOTED, fu.STAGED, fu.LOCKED = Mark(True), Mark(), Mark()
        fu.boot_writable = lambda: True
        fu.checked_now = lambda: self.checked
        fu.load = lambda quiet=False: [dict(e) for e in self.listed]
        fu.save = self.save_list
        fu.tell = lambda kind, left, now: self.told.append(kind)
        fu.unchecked_file = lambda: Mark()
        fu.updated_from = lambda deps, now: None                # the notice after an update (E-311) writes nothing that a start reads
        self.logged, self.told = [], []

    def off(self):
        self.booted = self.staged = None
        self.checked, self.journal, self.logged, self.told = False, [], [], []

    def state(self):
        return (tuple(self.menu), tuple(sorted(self.env.items())),
                tuple(tuple(sorted(e.items())) for e in sorted(self.listed, key=lambda e: e["digest"])), self.rolled_back)

    # --- the disk -------------------------------------------------------------------------------------------------------------------
    def write(self):
        if self.writes_left is not None:
            if self.writes_left == 0:
                raise PowerLoss
            self.writes_left -= 1

    def set(self, **kv):
        self.write()
        self.env.update(kv)

    def unset(self, *names):
        self.write()
        for n in names:
            self.env.pop(n, None)

    def save_list(self, entries):
        self.write()
        self.listed = [{k: e[k] for k in ("digest", "by", "why") if k in e} for e in entries]

    # --- what tgos-failed-updates asks ------------------------------------------------------------------------------------------------
    def run(self, cmd, timeout=30):
        if cmd[0] == "grub2-editenv":
            if cmd[2] == "list":
                return "".join(f"{k}={v}\n" for k, v in self.env.items())
            if cmd[2] == "unset":
                self.unset(*cmd[3:])
            else:
                assert cmd[2] == "set", cmd
                self.set(**dict(kv.split("=", 1) for kv in cmd[3:]))
            return ""
        if cmd[:2] == ["bootc", "status"]:
            other = next((v for v in self.menu if v != self.booted), None)
            entry = lambda v: None if v is None else {"image": {"imageDigest": digest(v)}, "ostree": {"checksum": digest(v)[7:],
                                                                                                    "stateroot": "default"}}
            return json.dumps({"status": {"staged": entry(self.staged), "booted": entry(self.booted), "rollback": entry(other),
                                          "rollbackQueued": other is not None and self.menu.index(other) < self.menu.index(self.booted)}})
        if cmd[:2] == ["bootc", "rollback"]:
            self.rollback()
            return ""
        if cmd[:2] == ["rpm-ostree", "status"]:
            row = lambda v, staged: {"booted": v == self.booted and not staged, "staged": staged, "checksum": digest(v)[7:],
                                     "container-image-reference-digest": digest(v), "version": v}
            return json.dumps({"deployments": ([row(self.staged, True)] if self.staged else []) + [row(v, False) for v in self.menu],
                               "transaction": None})
        if cmd[0] == "journalctl":
            return "\n".join(self.journal)
        raise AssertionError(f"unexpected command {cmd}")

    def tgos(self, word):
        """One run of the program as its unit runs it ("-": a failure is only logged)."""
        try:
            self.fu.main(["tgos-failed-updates", word])
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            self.logged.append((3, repr(exc)))

    # --- a start --------------------------------------------------------------------------------------------------------------------
    def rollback(self):
        if len(self.menu) < 2 or self.rollback_fails:
            raise subprocess.CalledProcessError(1, ["bootc", "rollback"])
        self.write()
        self.menu[0], self.menu[1] = self.menu[1], self.menu[0]

    def grub(self):
        entry = 0
        if self.env.get(COUNT, "") != "" and self.env.get(SUCCESS) == "0":
            if self.env[COUNT] in ("0", "-1"):
                entry = 1
                self.set(**{COUNT: "-1"})
            else:
                self.set(**{COUNT: str(int(self.env[COUNT]) - 1)})
        if self.saves_success:
            self.set(**{SUCCESS: "0"})
        return entry

    def start(self, choice=None):
        """A start: "healthy" (greenboot's check passed), "dies", "again" (greenboot restarts the PC), "back" (it went back and restarts),
        "stays" (greenboot: "manual intervention required") or "menu" (GRUB can start nothing by itself). choice: the entry that the
        person takes in the boot menu."""
        self.off()
        before, self.rolled_back = self.rolled_back, False
        entry = self.grub()
        if choice is not None:
            entry = choice
        if entry >= len(self.menu):
            return "firmware"                                                             # bootupd's next entry: UEFI Firmware Settings
        if self.kinds[self.menu[entry]] == "noload":
            if self.env.get(FALLBACK) != "1" or entry == 1 or len(self.menu) < 2 or self.kinds[self.menu[1]] == "noload":
                return "menu"
            entry = 1
        self.booted = self.menu[entry]
        if self.kinds[self.booted] == "dies":
            return "dies"
        self.tgos("unfinalized")                                                          # ExecStartPre= of greenboot's check
        return self.check(before)

    def check(self, rolled_back_before):
        env, mine = self.env, digest(self.booted)
        if env.get(ID) and env[ID] != mine:                                                # BootState::GrubFallback
            self.journal.append("GRUB kernel fallback detected: expected deployment, booted")
            try:
                self.rollback()
                self.unset(ID)
                self.unset(FALLBACK)
            except subprocess.CalledProcessError:
                pass
        elif rolled_back_before:                                                          # BootState::PreviousRollback
            self.journal.append("FALLBACK BOOT DETECTED! Default bootc deployment has been rolled back.")
        elif env.get(FALLBACK) == "1":                                                    # BootState::NormalBoot
            self.unset(FALLBACK)
        if self.kinds[self.booted] == "ok":
            self.checked = True
            self.tgos("record")                                                           # green.d
            self.set(**{SUCCESS: "1"})
            self.unset(COUNT)
            if ID in env:
                self.unset(ID)
            self.tgos("arm-next")                                                         # greenboot-success.target reached
            return "healthy"
        self.set(**{SUCCESS: "0"})
        if env.get(COUNT, "") == "":
            self.set(**{COUNT: "3"})
            said = "again"
        elif int(env[COUNT]) > 0:
            said = "again"
        elif not env.get(ID):
            return "stays"
        else:
            try:
                self.rollback()
            except subprocess.CalledProcessError:
                return "stays"
            self.rolled_back = True
            self.unset(COUNT)
            self.unset(ID)
            said = "back"
        self.shut_down()                                                                  # greenboot restarts the PC in order
        return said

    def shut_down(self, load=None, written=True, locked=False):
        """A restart in order. load: the version that is loaded (staged) for the next start; written: ostree writes it into the boot menu
        (or that fails); locked: its finalization is locked, as `tgos-failed-updates after` does for a listed version."""
        self.staged, self.fu.STAGED.there, self.fu.LOCKED.there = load, load is not None, locked
        if load is not None:
            self.set(**{ID: digest(load)})
            self.set(**{FALLBACK: "1"})
            self.tgos("arm")
        self.tgos("arm-next")
        if load is not None and written and not locked:
            self.write()
            self.menu = [load, self.booted]
        self.staged, self.fu.STAGED.there, self.fu.LOCKED.there = None, False, False
