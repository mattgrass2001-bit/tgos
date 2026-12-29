"""A PC's starts, in memory: GRUB's part of greenboot, greenboot itself, ostree's boot menu, and the real `tgos-failed-updates`.

Used by tests/test_edge_recovery.py to walk through every order of power losses, broken versions, menu choices and updates. Each write to
the disk (GRUB's environment, the boot menu, TGOS's list) is one step, and the power can go right before any of them.

What stands in for the other programs follows their sources, which are kept in evidence/fixes/boot-counting/sources/:
  grub()        v0.16.7-08_greenboot.cfg; saves_success=False is the fragment of 0.16.4 and 0.16.5 as bootupd glues it, which saves no
                boot_success (that directory's README.md, fact 2)
  check()       v0.16.7-main.rs, health_check
  rollback()    `bootc rollback`: the running version first, or the second one if it is that already (fact 6): with two, a swap.
                rpm-ostree's own where the running version has changes of this PC's own (layered): the entry after the running one,
                or the running one where none follows (rpm-ostree 2026.3, rpmostreed-transaction-types.cxx, rollback_transaction_execute)
  rest          ExecStopPost= of greenboot's unit (20-tgos-unfinalized.conf), after a check that failed for good
  shut_down()   v0.16.7-main.rs, SetRollbackTrigger; ostree's finalization keeps the loaded, the running and the pinned deployments

UNIT: no kernel, no GRUB and no greenboot run here.
"""
import contextlib
import importlib.machinery
import importlib.util
import io
import itertools
import json
import os
import re
import subprocess
import sys
import types
from collections import deque
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SCRIPT = FILES / "usr/libexec/tgos/tgos-failed-updates"

AFTER_CHECK = FILES / "usr/lib/systemd/system/tgos-count-after-check.service"             # `arm-next` once the check has passed (D-176)

ID, FALLBACK, COUNT, SUCCESS = "greenboot_next_deployment_id", "fallback", "boot_counter", "boot_success"
PICKED = "tgos_picked"                                      # what `set_aside` keeps while the third line runs (D-430)


class Text:
    """A file that is only read; TEXT is asked at that moment. None: it cannot be read."""

    def __init__(self, text):
        self.text = text

    def read_text(self):
        text = self.text()
        if text is None:
            raise FileNotFoundError(2, "No such file or directory")
        return text


class PowerLoss(BaseException):
    pass


class Mark:
    """A file of which only the existence counts."""

    def __init__(self, exists=False):
        self.there = exists

    def exists(self):
        return self.there

    def unlink(self, missing_ok=False):
        self.there = False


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
    """The image's digest, which is greenboot's id of a version. "A'" is A's image once more, with another kernel parameter: the same id."""
    return "sha256:" + name.rstrip("'").encode().hex().ljust(64, "0")


def checksum(name):
    """ostree's name of the deployment: its own for A and for A'."""
    return name.encode().hex().ljust(64, "0")


NUMBER = {"O": 10, "A": 11, "N": 12, "M": 13}                  # which TGOS version is the newer one, for `back`; from 0.1.9 on each notes that it ran


def digest_of(row):
    return row["container-image-reference-digest"]


class PC:
    """kinds: what a version does at a start:
         ok      starts, and greenboot's check passes
         dies    never reaches greenboot (a panic, an emergency shell, a hang, a protected start that stops)
         fails   greenboot's check fails
         noload  GRUB cannot load its kernel
         unchecked  the system can be used, but greenboot ends before its checks, without a restart (the disk is full: KI-252)
    The state that survives a restart is `state()`: the boot menu, GRUB's environment, TGOS's list, and whether the last start's journal
    says "Rollback successful" ("earlier": the one of the last start that greenboot ran in says it, and the power went out in the starts since)."""

    def __init__(self, kinds, menu, env=(), listed=(), rolled_back=False, saves_success=True, pins=(), notes=None):
        """pins: versions that no update takes out of the boot menu (`ostree admin pin`). notes: a directory for what the program notes of the starts, if that counts."""
        self.kinds, self.saves_success, self.pins = dict(kinds), saves_success, pins
        self.menu, self.env = list(menu), dict(env)
        self.listed, self.rolled_back = [dict(e) for e in listed], rolled_back
        self.layered = False                                # a package was added on this PC: every version in the boot menu is made by rpm-ostree, and is named by its commit
        self.names_updates = True                           # greenboot can ask rpm-ostree at a shutdown (not with layered packages: KI-186)
        self.bootc_silent = False                           # bootc does not answer while the PC shuts down
        self.bootc_misses = 0                               # nor on this many questions of the next start
        self.record_silent = False                          # `record` does not get to its end, so this start has no note that its check passed
        self.entries_misses = False                         # ostree's files in the boot menu cannot be read
        self.elsewhere = ()                                 # versions that belong to another system on this PC (another stateroot)
        self.began = []                                     # units that were started
        self.rollback_fails = False                         # ostree cannot write the boot menu (/boot is full, for one)
        self.writes_left = None                             # the power goes before the write after this many; None: it stays on
        self.off()
        fu = self.fu = program()
        fu.run = self.run
        fu.ask = lambda cmd, timeout=10: self.run(cmd) if cmd[0] == "journalctl" else "stopping\n" if self.stops else "running\n"
        fu.log = self.log
        fu.OSTREE_BOOTED, fu.STAGED, fu.LOCKED = Mark(True), Mark(), Mark()
        fu.boot_writable = lambda: True
        fu.CMDLINE = Text(lambda: f"BOOT_IMAGE=(hd0,gpt2)/ostree/x/vmlinuz rw {self.kernel(self.booted)} quiet\n")
        fu.MENU = types.SimpleNamespace(glob=lambda which: [Text(lambda v=v: None if self.entries_misses else self.entry(v)) for v in reversed(self.menu)])
        fu.time = types.SimpleNamespace(**vars(fu.time) | {"sleep": lambda s: None})          # nothing here answers later
        fu.checked_now = lambda: self.checked
        fu.load = lambda quiet=False: [dict(e) for e in self.listed]
        fu.save = self.save_list
        fu.tell = self.tell
        fu.unchecked_file = lambda: Mark()
        self.ended_once = None                              # the version whose count of next starts has ended once (D-432), and its good starts since
        fu.ended_before, fu.note_ended, fu.GRUB_CFG = lambda d: bool(self.ended_once) and self.ended_once[0] == digest_of(d), self.note_ended, Path("/nonexistent/grub.cfg")
        fu.note_runs_again, fu.not_written, fu.went_off = self.note_runs_again, lambda running, before: "", lambda deps: False
        if notes is None:                                       # this machine's own /var/lib/tgos is not read
            fu.ran_before, fu.tries, fu.loaded_file, fu.tries_file = lambda: "", lambda: {}, lambda: Mark(), lambda: Mark()
            fu.updated_from = lambda deps, now: None            # the notice after an update (E-311) writes nothing that a start reads
            fu.STATE = Path("/proc/no-notes/failed-updates.json")       # where not even root can write: other notes are lost, as for a test that is not root
        else:
            fu.STATE = notes / "failed-updates.json"
        self.logged, self.told = [], []

    def off(self):
        self.booted = self.staged = None
        self.stops = False                                  # a shutdown is under way
        self.last_said = "", ""                             # the journals of the start before and of those before it, as far as greenboot writes them
        self.checked, self.journal, self.logged, self.told = False, [], [], []

    def state(self):
        env = dict(self.env)
        if env.get(COUNT, "").startswith("-") and env[COUNT] != "-1":
            env[COUNT] = "-2"                                                             # a PC at rest: GRUB counts on downward, and nothing reads how far
        return (tuple(self.menu), tuple(sorted(env.items())),
                tuple(tuple(sorted(e.items())) for e in sorted(self.listed, key=lambda e: e["digest"])), self.rolled_back, self.ended_once)

    def kernel(self, v):
        """By this the kernel finds its deployment (`ostree=`)."""
        return f"ostree=/ostree/boot.1/{'another' if v in self.elsewhere else 'default'}/{'c' * 64}/{sorted(set(self.menu)).index(v)}"

    def entry(self, v):
        """ostree's file for V in the boot menu, in the form that a lab PC has (evidence/update-recovery-edges/out/bios-reset-the-start.txt)."""
        where = f"{'another' if v in self.elsewhere else 'default'}:" if self.elsewhere else ""
        return (f"title TGOS 45.1-tgos.0.1.{NUMBER.get(v[0], 0)} (ostree:{where}{self.menu.index(v)})\nversion {len(self.menu) - self.menu.index(v)}\n"
                f"options rw {self.kernel(v)} quiet\nlinux /ostree/x/vmlinuz\n")

    def log(self, prio, msg):
        self.logged.append((prio, msg))
        if getattr(self.fu, "OWN_WAY", "-") in msg:                # it runs in greenboot's unit, so greenboot's journal has its lines too
            self.journal.append(msg)

    def ident(self, v):
        """greenboot's name of a version, and TGOS's in tgos_counted."""
        return checksum(v) if self.layered else digest(v)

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

    def note_ended(self, d):
        self.write()
        self.ended_once = (digest_of(d), 0)

    def note_runs_again(self):
        self.write()
        d, well = self.ended_once
        self.ended_once = (d, well + 1) if well + 1 < self.fu.WELL else None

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
            if self.bootc_silent and self.stops or self.bootc_misses:
                self.bootc_misses = max(0, self.bootc_misses - 1)
                raise subprocess.TimeoutExpired(cmd, timeout)
            root = lambda v: "another" if v in self.elsewhere else "default"
            others = [v for v in self.menu if v != self.booted]
            other = next((v for v in others if root(v) == root(self.booted)), None)
            entry = lambda v: None if v is None else {"image": None if self.layered else {"imageDigest": digest(v)}, "incompatible": self.layered,
                                                      "ostree": {"checksum": checksum(v), "stateroot": root(v)}}
            return json.dumps({"status": {"staged": entry(self.staged), "booted": entry(self.booted), "rollback": entry(other),
                                          "otherDeployments": [entry(v) for v in others if v != other],
                                          "rollbackQueued": other is not None and self.menu.index(other) < self.menu.index(self.booted)}})
        if cmd[:2] == ["bootc", "rollback"]:
            self.rollback()
            return ""
        if cmd[:2] == ["rpm-ostree", "status"]:
            row = lambda v, staged: {"booted": v == self.booted and not staged, "staged": staged, "checksum": checksum(v),
                                     "container-image-reference": "ostree-image-signed:docker://registry/tgos:stable",
                                     "container-image-reference-digest": digest(v), "version": f"45.1-tgos.0.1.{NUMBER.get(v[0], 0)}",
                                     "osname": "another" if v in self.elsewhere else "default"} | ({"requested-packages": ["cowsay"], "packages": ["cowsay"]} if self.layered else {})
            return json.dumps({"deployments": ([row(self.staged, True)] if self.staged else []) + [row(v, False) for v in self.menu],
                               "transaction": None})
        if cmd[:3] == ["ostree", "admin", "set-default"]:
            if self.rollback_fails:
                raise subprocess.CalledProcessError(1, cmd)
            self.write()
            self.menu.insert(0, self.menu.pop(int(cmd[3])))
            return ""
        if cmd[:2] == ["ostree", "show"]:                    # `built_on`: the commit that rpm-ostree made has no such key, its parent has
            v = next((v for v in [self.staged, *self.menu] if v and "f" + checksum(v)[1:] == cmd[3]), None)
            if v is None:
                raise subprocess.CalledProcessError(1, cmd)
            return f"'{digest(v)}'\n"
        if cmd[:2] == ["ostree", "rev-parse"]:
            return "f" + cmd[2][1:-1] + "\n"
        if cmd[0] == "journalctl":
            return "\n".join(self.journal) if cmd[3] == "0" else self.last_said[cmd[3] != "-1"]
        if cmd[0] == "sync":
            return ""
        if cmd[:3] == ["systemctl", "--no-block", "start"]:
            self.began.append(cmd[3])
            return ""
        raise AssertionError(f"unexpected command {cmd}")

    def tgos(self, word):
        """One run of the program as its unit runs it ("-": a failure is only logged). A mistake in the program itself ends the test."""
        said = len(self.logged)
        try:
            self.fu.main(["tgos-failed-updates", word])
        except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
            self.logged.append((3, repr(exc)))
        wrong = [m for _, m in self.logged[said:] if re.search(r"\b(NameError|UnboundLocalError|AttributeError|TypeError|IndexError|AssertionError)\(", m)]
        assert not wrong, wrong

    def tell(self, kind, left, now, why="", lost="", late=None):
        """The note for the desktop. `checked_now` reads from it that greenboot's check has passed in this start."""
        self.told.append(kind)
        self.checked = True

    def tgos_if_there(self, word):
        if hasattr(self.fu, word.replace("-", "_")):
            self.tgos(word)

    # --- a start --------------------------------------------------------------------------------------------------------------------
    def rollback(self):
        if len(self.menu) < 2 or self.rollback_fails:
            raise subprocess.CalledProcessError(1, ["bootc", "rollback"])
        self.write()
        i = self.menu.index(self.booted)
        self.menu.insert(0, self.menu.pop((i + 1 if i + 1 < len(self.menu) else i) if self.layered else i or 1))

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
        entry = self.grub()
        if choice is not None:
            entry = choice
        if entry >= len(self.menu):
            return "firmware"                                                             # bootupd's next entry: UEFI Firmware Settings
        if self.kinds[self.menu[entry]] == "noload":
            if self.env.get(FALLBACK) != "1" or entry == 1:
                return "menu"
            if len(self.menu) < 2:
                return "firmware"                                                         # entry 1 there (tools/grub_real.py)
            if self.kinds[self.menu[1]] == "noload":
                return "menu"
            entry = 1
        self.booted = self.menu[entry]
        before, self.rolled_back = self.rolled_back is True, self.rolled_back and "earlier"  # the journal of this start follows
        said = "INFO  greenboot            > Rollback successful"
        self.last_said = said if before else "", said if self.rolled_back else ""
        if self.kinds[self.booted] == "dies":
            return "dies"
        self.tgos("unfinalized")                                                          # ExecStartPre= of greenboot's check
        return self.check(before)

    def check(self, rolled_back_before):
        env, mine, self.rolled_back = self.env, self.ident(self.booted), False                 # greenboot writes to the journal from here on
        if env.get(ID) and env[ID] != mine:                                                # BootState::GrubFallback
            self.journal.append(f"GRUB kernel fallback detected: expected deployment {env[ID]}, booted {mine}")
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
        if self.kinds[self.booted] == "unchecked":
            self.tgos_if_there("rest")
            return "unchecked"
        if self.kinds[self.booted] == "ok":
            if not self.record_silent:
                self.tgos("record")                                                       # green.d; `tell` notes that the check has passed
            self.set(**{SUCCESS: "1"})
            self.unset(COUNT)
            if ID in env:
                self.unset(ID)
            if AFTER_CHECK.exists():
                self.tgos("arm-next")                                                     # greenboot-success.target reached
            return "healthy"
        self.set(**{SUCCESS: "0"})
        if env.get(COUNT, "") == "":
            self.set(**{COUNT: "3"})
            said = "again"
        elif int(env[COUNT]) > 0:
            said = "again"
        elif not env.get(ID):
            said = "stays"
        else:
            try:
                self.rollback()
                self.rolled_back = True
                self.unset(COUNT)
                self.unset(ID)
                said = "back"
            except subprocess.CalledProcessError:
                said = "stays"
        self.tgos_if_there("rest")                                                        # ExecStopPost= of greenboot's check, which failed
        if said == "stays":
            return said
        self.shut_down()                                                                  # greenboot restarts the PC in order
        return said

    def windows(self, puts_back=True):
        """Another system is started from its line in GRUB's menu, which grub2-mkconfig wrote. puts_back: with TGOS's step in that line (KI-492,
        D-431); evidence/windows-from-the-menu/grub-windows.txt has the same starts in the real GRUB."""
        self.off()
        self.grub()
        if puts_back and int(self.env.get(COUNT, "-1")) >= 0:
            self.set(**{COUNT: str(int(self.env[COUNT]) + 1)})

    def hibernate(self, loaded=None):
        """The PC hibernates and wakes up again: that passes GRUB, but not greenboot's check. Returns whether the session goes on.
        loaded: an update is loaded for the next restart."""
        if self.grub() != self.menu.index(self.booted):
            return False
        self.staged, self.fu.STAGED.there = loaded, loaded is not None
        if AFTER_CHECK.exists():
            self.tgos("arm-next")                                                         # hibernate.target reached
        self.staged, self.fu.STAGED.there = None, False
        return True

    def back(self):
        """`ujust tgos-updates back`, confirmed: its part that runs as root. Returns whether the older version is the next start now."""
        with contextlib.redirect_stdout(io.StringIO()):
            what = self.fu.plan(self.fu.status(), {e["digest"] for e in self.listed})
            return isinstance(what, dict) and self.fu.back_now(digest_of(what["bad"]), self.fu.entry_of(what["good"])) == 0

    def keep(self):
        """`ujust tgos-updates` (its part that runs as root): the running version becomes the first entry. Returns whether it is that now, by this."""
        was, self.fu.updating = list(self.menu), lambda: False
        with contextlib.redirect_stdout(io.StringIO()):
            assert self.fu.main(["tgos-failed-updates", "put-first"]) == 0
        return self.menu != was

    def shut_down(self, load=None, written=True, locked=False):
        """A restart in order. load: the version that is loaded (staged) for the next start; written: ostree writes it into the boot menu
        (or that fails); locked: its finalization is locked, as `tgos-failed-updates after` does for a listed version."""
        self.staged, self.fu.STAGED.there, self.fu.LOCKED.there = load, load is not None, locked
        self.stops = True
        if load is not None:
            if self.names_updates:
                self.set(**{ID: self.ident(load)})
                self.set(**{FALLBACK: "1"})
            self.tgos("arm")
        self.tgos("arm-next")
        if load is not None and written and not locked:
            self.write()
            self.menu = [load, self.booted, *(v for v in self.menu if v in self.pins and v not in (load, self.booted))]
        self.staged, self.fu.STAGED.there, self.fu.LOCKED.there, self.stops = None, False, False, False


def walk(kinds, menu, updates=(), turns=None, saves_success=True, cuts=3, failing_writes=True, window=False, rollback_fails=False, names_updates=True,
         back=False, keep=False, by_hand=True, bootc_silent=False, pins=(), layered=False):
    """Every state that a PC can be left in, from a first healthy start on, and from each of them whether it finds back by itself.

    What can happen: a start, by itself or with the other version chosen in the boot menu, whole or with the power gone before any one of
    its writes; in a session that came that far, a restart with nothing loaded or with any of UPDATES that TGOS's list does not refuse,
    again with the power gone before any write, and with failing_writes also with an update that ostree does not write or whose
    finalization is locked; and with TURNS a version that worked and stops working ({"N": "dies"}).
    cuts: how many starts in a row may be cut off, or spent by hand on a version that does not work, before one passes the check. Four of
    them end a count, whatever version runs (D-112, D-135).
    back: a person goes back to the older version in any healthy session (`ujust tgos-updates back`).
    keep: a person makes the running version the first entry in any healthy session (`ujust tgos-updates`).
    by_hand: a person also chooses another version in the boot menu.
    pins: versions that stay in the boot menu below the two that an update leaves there.
    layered: a package was added on this PC, so greenboot goes back with rpm-ostree.
    window: also cut the power between greenboot's passing check, which clears the count, and `arm-next`, which starts it again.

    Returns (states, bad, worst): bad has (the way there, the state, what the next starts did) for each state from which the PC does not
    reach a healthy version without a person; worst is the largest number of starts that any other state needed. With no healthy version in
    the boot menu, the PC must come to rest in a version that can be used (one that "stays"), always the same one."""
    pc = PC(kinds, menu, saves_success=saves_success, pins=pins)
    pc.layered = layered
    while pc.start() not in ("healthy", "stays"):
        pass
    pc.rollback_fails, pc.names_updates, pc.bootc_silent = rollback_fails, names_updates, bootc_silent

    def restore(s, writes_left=None):
        (order, env, listed, rolled_back, pc.ended_once), k, _ = s
        pc.off()
        pc.menu, pc.env, pc.listed, pc.rolled_back = list(order), dict(env), [dict(x) for x in listed], rolled_back
        pc.kinds, pc.writes_left = dict(k), writes_left
        pc.fu.STAGED.there = pc.fu.LOCKED.there = False

    def now(cut):
        return pc.state(), tuple(sorted(pc.kinds.items())), cut

    def trace(was, now):
        """What a start of the third line changed, apart from what any start does: where nothing is counted, `went_back` drops the name of an update that passed, and `arm-next` counts the first line's
        starts when nothing speaks against it. greenboot's own way back in the start before is noted, and what it went back from is put on the list."""
        a, b = (dict(x[1]) for x in (was, now))
        if PICKED in a:                                     # the power went in an earlier start of the third line
            a = {k: v for k, v in zip((COUNT, FALLBACK, ID), a[PICKED].split(",")) if v} | a
        keep = {k: a.get(k) for k in (COUNT, ID, FALLBACK, "tgos_counted", "tgos_left")}
        if a.get("tgos_counted") == "unnamed":
            keep["tgos_counted"] = "running:" + pc.ident(was[0][0])                                 # `arm` could not name the update
        may = [keep, keep | {COUNT: "-1"}] if a.get(COUNT) == "0" else [keep]                    # GRUB writes that; both mean the second line
        if not a.get(COUNT):
            may += [keep | {"tgos_counted": None}, keep | {COUNT: "4", ID: pc.ident(was[0][0]), FALLBACK: None, "tgos_counted": "running:" + pc.ident(was[0][0])}]
        said = was[3] is not False or a.get(SUCCESS) == "1"  # there the power went between greenboot's two writes after a check that passed: what counts then says nothing
        return [what for what, ok in (("the boot menu", was[0] == now[0]), ("the count", said or {k: b.get(k) for k in keep} in may), ("the list", said or was[2] == now[2])) if not ok]

    def third_stays(s, how, choice, said):
        """GRUB never starts the third line by itself. Where nobody picked it, it does not become the first one either, unless no other line works."""
        menu = s[0][0]
        if choice != 2 and len(menu) > 2 and any(pc.kinds[v[0]] == "ok" for v in menu[:2]):
            assert pc.menu[0] != menu[2], ("the third line starts next", way(s), how, said, menu, pc.menu)

    def finds_back(s):
        restore(s)
        said = []
        for _ in range(24):
            r = pc.start()
            said.append((pc.booted, r))
            if r == "healthy":
                return True, said
            if len(said) > 5 and nothing_better() and at_rest(said[-6:]):
                return True, said[:-5]
            if r == "stays":
                pc.shut_down()
        return False, said

    def at_rest(last):
        """Always the same version can be used, at once or after one restart (an older version that worked here once is tried first)."""
        kinds = [r for _, r in last]
        return len({v for v, r in last if r == "stays"}) == 1 and set(kinds) <= {"stays", "again"} and ("again", "again") not in zip(kinds, kinds[1:])

    def nothing_better():
        return not any(pc.kinds[v[0]] == "ok" for v in pc.menu)

    first = now(0)
    came_from, queue, bad, worst = {first: None}, deque([first]), [], 0

    def way(s):
        steps = []
        while came_from[s]:
            s, step = came_from[s]
            steps.append(step)
        return steps[::-1]

    while queue:
        s = queue.popleft()
        ok, said = finds_back(s)
        if not ok:
            bad.append((way(s), s, said))
            continue
        worst = max(worst, len(said))

        def reach(step, s2):
            if s2 not in came_from:
                came_from[s2] = (s, step)
                queue.append(s2)

        for choice in (None, *range(1, len(s[0][0]) if by_hand else 1)):
            how = ("start", "start, the other version chosen in the menu", "start, the third version chosen in the menu")[choice or 0]
            for n in itertools.count():
                restore(s, n)
                try:
                    r = pc.start(choice)
                except PowerLoss:
                    third_stays(s, how, choice, "power loss")
                    if (window or not (pc.checked and pc.env.get(SUCCESS) == "1")) and s[2] < cuts:
                        reach(f"{how}: power loss in {pc.booted or 'GRUB'} before write {n + 1}", now(s[2] + 1))
                    continue
                good = [e["digest"] for e in pc.listed if e.get("by") != "user" and {k for v, k in dict(s[1]).items() if digest(v) == e["digest"]} == {"ok"}]
                # The second end of a count within two weeks lists a version that may work: D-432 took that on. It is judged when it comes on the list.
                good = [d for d in good if d not in {dict(e)["digest"] for e in s[0][2]} and not (s[0][4] and s[0][4][0] == d)]
                assert not good, ("a version that works is on the list", way(s), how, pc.menu)
                third_stays(s, how, choice, r)
                if choice == 2 and r in ("healthy", "again", "stays") and pc.booted == s[0][0][2]:
                    assert trace(s[0], pc.state()) == [], ("the third line left a trace", trace(s[0], pc.state()), way(s), s)
                aside = choice == 2 and r in ("healthy", "again") and pc.menu.index(pc.booted) > 1    # the starts of the first line are counted on from where they were
                rested = r == "healthy" and not aside or r == "stays" and nothing_better()
                cut = 0 if rested else s[2] + (choice is not None and not aside)
                if cut <= cuts:
                    reach(f"{how}: {pc.booted} {r}", now(cut))
                break
            if r not in ("healthy", "stays"):
                continue
            running, refused = pc.booted, {e["digest"] for e in pc.listed}
            session, checked = now(0), pc.checked
            sessions = [(None, {})] + [(u, x) for u in updates if u != running and digest(u) not in refused
                                       for x in ([{}, {"written": False}, {"locked": True}] if failing_writes else [{}])]
            for (load, x), n in ((c, n) for c in sessions for n in range(20)):
                restore(session, n)
                pc.booted, pc.checked = running, checked
                try:
                    pc.shut_down(load, **x)
                except PowerLoss:
                    reach(f"{how}: {running} {r}; restart with {load} loaded {x or ''}: power loss before write {n + 1}", now(0 if rested else s[2]))
                    continue
                reach(f"{how}: {running} {r}; restart with {load} loaded {x or ''}", now(0 if rested else s[2]))
            for word, n in ((w, n) for w, wanted in (("back", back), ("keep", keep)) if wanted and checked for n in range(20)):
                restore(session, n)
                pc.booted, pc.checked = running, checked
                try:
                    if getattr(pc, word)():
                        pc.shut_down()
                        reach(f"{how}: {running} {r}; {word}; restart", now(0 if rested else s[2]))
                except PowerLoss:
                    reach(f"{how}: {running} {r}; {word}; restart: power loss before write {n + 1}", now(0 if rested else s[2]))
        env = dict(s[0][1])
        for v, kind in (turns or {}).items():
            # Only while GRUB counts: the moment without a count is the window above.
            if dict(s[1])[v] == "ok" and (window or env.get(COUNT, "") != "" and env.get(SUCCESS) == "0"):
                restore(s)
                pc.kinds[v] = kind
                reach(f"{v} does not work anymore ({kind})", now(s[2]))
    return came_from, bad, worst


def chosen_by_hand(b, good):
    """Whether an entry of `walk`'s BAD is no more than D-176's limit (a): after GOOD was written into the boot menu and before it had its starts,
    the person took the other version there, which can be used but fails the check. The PC stays with their choice. GOOD can be chosen in the
    menu, and the next update is counted as usual. The walks without a choice by hand (by_hand=False) have no such exception."""
    steps, state, said = b
    rests = {v for v, r in said[6:] if r == "stays"}
    if len(rests) != 1 or good in rests or good not in state[0][0]:
        return False
    written = [i for i, x in enumerate(steps) if x.endswith(f"restart with {good} loaded ")]
    return written != [] and any(re.match(f"start, the other version chosen in the menu: (power loss in )?{re.escape(*rests)}\\b", x)
                                 for x in steps[written[-1] + 1:])
