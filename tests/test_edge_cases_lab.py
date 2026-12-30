"""lab/edge-cases.py without a lab: it covers what docs/release-criteria-0.9.md says is left for a VM, and its cases hold together."""
import ast
import base64
import calendar
import collections
import contextlib
import functools
import gzip
import hashlib
import importlib.util
import inspect
import io
import json
import os
import random
import re
import select
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import tarfile
import threading
import time
import time as real_time
import types
from pathlib import Path
from types import SimpleNamespace

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from test_ask_first import Net
from test_failed_updates import NORMAL, dep, grub_says
from test_failed_updates import module as failed_updates
from tgos import bootentries, cli, gamelogs, graphics
from tgos.policy import checks, cmdline
from tgos.status import guards as status_guards
from tgos.verifier.service import canonical

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("edge_cases", REPO / "lab/edge-cases.py")
ec = importlib.util.module_from_spec(spec)
sys.modules["edge_cases"] = ec
spec.loader.exec_module(ec)
STAYS_OFF = "If it crashes again, it won't restart by itself: hold the power button to turn it off."
spec = importlib.util.spec_from_file_location("install_cases", REPO / "lab/install-cases.py")
ic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ic)
spec = importlib.util.spec_from_file_location("key_cases", REPO / "lab/key-cases.py")
kc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(kc)
IMAGES = {n: "sha256:" + str(i) * 64 for i, n in enumerate(("older", "good", "hang", "big", "kernel", "clash", "before", "before-next", "no-driver"), 1)}


def rows():
    """(number, where it runs, state) of each case in the page."""
    for line in (REPO / "docs/release-criteria-0.9.md").read_text().split("\n"):
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if re.fullmatch(r"\d+\.\d+", cells[0]) and re.fullmatch(r"U|V|U, V", cells[-2]):
            yield cells[0], cells[-2], cells[-1]


def test_no_name_of_the_lab_stands_for_two_things():
    """Two lines of work had each given the name NOTICES to something else. The later one won when they came together, and the cases that listen to the desktop heard nothing (E-761)."""
    names = collections.Counter()
    for x in ast.parse((REPO / "lab/edge-cases.py").read_text(encoding="utf-8")).body:
        if isinstance(x, (ast.FunctionDef, ast.ClassDef)):
            names[x.name] += 1
        elif isinstance(x, ast.Assign):
            names.update(n.id for t in x.targets for n in ast.walk(t) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store))
    assert [n for n, times in names.items() if times > 1 and not n.startswith("_")] == []


def test_every_case_that_the_page_leaves_to_a_vm_has_a_place():
    page = {no: (where, state) for no, where, state in rows()}
    assert len(page) > 90
    here = {no for _, numbers, *_ in [*ec.CASES.values(), *ic.CASES.values(), *kc.CASES.values()] for no in numbers if not no.startswith(("KI-", "D-", "IN-"))}
    assert here <= set(page) and set(ec.BY_HAND) <= set(page), "a number that the page does not have"
    assert not here & set(ec.BY_HAND)
    left = {no for no, (where, state) in page.items() if "V" in where and not state.startswith(("**shown**", "**open**"))}
    assert left - here - set(ec.BY_HAND) == set()


def test_the_table_of_what_is_left_names_exactly_the_cases_that_are_not_shown():
    text = (REPO / "docs/release-criteria-0.9.md").read_text()
    table = text.split("## What is left\n")[1].split("\n## ")[0]
    named = [no for line in table.split("\n") if re.match(r"\| \d", line) for no in re.findall(r"\d+\.\d+", line.split("|")[1])]
    assert sorted(named) == sorted(no for no, _, state in rows() if not state.startswith("**shown**"))


class Modules:
    """What a PC's kernel loads when a program asks for everything, in an image that closes some modules (KI-261)."""
    MARK = base64.b64encode(ec.ASK_FOR_MODULES.encode()).decode()
    FILES = {"tgos-closed-protocols.conf": {"sctp", "sctp_diag", "rds"}, "tgos-closed-traffic-control.conf": {"sch_hfsc", "act_meta_mark"}, "tgos-closed-tls.conf": {"bonding", "tls"}}
    BRINGS = {"bonding": {"bonding", "tls"}, "tls": {"tls"}, "sctp": {"sctp"}, "sctp_diag": {"sctp", "sctp_diag"}, "rds": {"rds"}, "sch_hfsc": {"sch_hfsc"}, "wireguard": {"wireguard"}, "vxlan": {"vxlan"}, "sch_htb": {"sch_htb"}}

    def __init__(self):
        self.files, self.empty, self.loaded, self.at_start = {f: set(m) for f, m in self.FILES.items()}, set(), set(), set()
        self.guard, self.guard_works, self.guard_stays = True, True, False      # the kernel guard for network tools (D-264)
        self.user, self.asked, self.ldisc, self.way_back_works, self.by_name, self.left_behind = 1000, 198, "0", True, True, False
        self.ring, self.bits, self.sysctl, self.now, self.sysctl_works, self.settings_stay = ("1", "ring"), "32", {}, {}, True, False
        self.aliases = sorted(set().union(*self.FILES.values()) | {"wireguard", "xt-u32"})
        self.cannot, self.bond, self.copy, self.copy_works, self.copy_opens = "9pnet act_meta_mark", False, False, True, {"sctp"}

    def ssh(self, command):
        if command == "cut -d' ' -f1 /proc/modules":
            return 0, "\n".join(sorted(self.loaded | self.at_start | {"amdgpu"}))
        if self.MARK in command:
            closed = set().union(*(m for f, m in self.files.items() if f not in self.empty), set())
            refused = {"sch_htb", "sch_hfsc", "act_meta_mark"} if self.guard and self.guard_works else set()
            new = set().union(*(b for m, b in self.BRINGS.items() if m not in closed | refused)) - self.loaded
            self.loaded |= new
            return 0, f"user {0 if '| sudo python3' in command else self.user} asks for what x lists\ncannot ask for: {self.cannot}\nasked {self.asked} aliases; came in all: {' '.join(sorted(new))}"
        if command in (ec.OPEN_NETWORK_TOOLS, ec.CLOSE_NETWORK_TOOLS):
            self.guard = command == ec.CLOSE_NETWORK_TOOLS or self.guard_stays
            return 0, ""
        if command.startswith("ls /usr/lib/modprobe.d/"):
            return 0, "\n".join(self.files)
        if command.startswith("cat /usr/lib/modprobe.d/tgos-closed-"):
            return 0, "".join(f"# {f}\n" + "".join(f"blacklist {m}\n" for m in sorted(names)) for f, names in {**self.FILES, **self.files}.items() if f in self.files)
        if command == "cat /proc/sys/dev/tty/ldisc_autoload":
            return 0, self.ldisc + "\n"
        if command == "sudo cat /proc/sys/vm/mmap_rnd_bits":                      # only root may read it
            return 0, self.now.get("60-tgos-address-layout.conf", self.bits) + "\n"
        if "c.syscall(425, 1, " in command:
            return 0, ("ring" if self.now.get("60-tgos-io-uring.conf") == "0" else self.ring[command.startswith("sudo ")]) + "\n"
        if command.startswith("sed -n 's/^alias .* //p' /usr/lib/modules/"):
            return 0, "\n".join(self.aliases)
        if (line := re.fullmatch("echo '[a-z_.]+ = ([0-9]+)' \\| sudo tee /etc/sysctl.d/([a-z0-9.-]+) >/dev/null", command)):
            self.sysctl[line[2]] = line[1]
            return 0, ""
        if command.startswith("cd /etc/sysctl.d && sudo rm "):
            self.sysctl = self.sysctl if self.settings_stay else {}
            return 0, ""
        if command.startswith("cd /etc/modprobe.d && sudo touch "):
            self.empty = set(command.split("touch ")[1].split()) if self.way_back_works else set()
        elif command.startswith("cd /etc/modprobe.d && sudo rm "):
            self.empty = self.empty if self.left_behind else set()
        elif command.startswith("sudo ip link add lab-bond type bond"):
            if "tgos-closed-tls.conf" not in self.empty and not self.bond:
                return 2, "Error: Unknown device type."
            self.loaded |= {"bonding", "tls"}
        elif command.startswith("sed '/^blacklist sctp$/d' "):
            self.copy = self.copy_works
        elif command == "sudo rm /etc/modprobe.d/tgos-closed-protocols.conf":
            self.copy = False
        elif command.startswith("python3 -c 'import socket; socket.socket(2, 1, 132)'"):
            self.loaded |= {"sctp"} if self.copy else set()
            return (0, "") if self.copy else (1, "OSError")
        elif command.startswith("python3 -c 'import socket; socket.socket(21, 5, 0)'"):
            self.loaded |= self.copy_opens & {"rds"}
            return (0, "") if "rds" in self.copy_opens else (1, "OSError")
        elif command == "sudo modprobe sctp && sudo modprobe sch_hfsc":
            self.loaded |= {"sctp", "sch_hfsc"} if self.by_name else set()
        else:
            return None
        return 0, ""


class Walk:
    """A walk that gives files fs-verity, and what others wait for meanwhile (KI-270)."""

    def __init__(self):
        self.polls, self.said, self.waits = 3, {"begin": 100.0, "end": 160.0, "enabled": 47000, "stop": None, "left": 0}, ["50.0 0.01"] * 20 + ["101.0 0.2"] * 50 + ["159.0 1.5", "170.0 9.0"]

    def ssh(self, command):
        if command == "systemctl is-active -q lab-walk.service":
            self.polls -= 1
            return (0, "") if self.polls > 0 else (3, "")
        if command == "cat /var/tmp/lab-walk.json":
            return 0, json.dumps(self.said) if self.said else ""
        if command == "cat /var/tmp/lab-other.txt":
            return 0, "\n".join(self.waits) + "\n171."
        return None


class Stops:
    """A PC whose update is stopped while it is loaded (KI-285): what lab/stop-an-update.py says there."""

    def __init__(self):
        self.who = {"tgos-verity-mig": 9}
        self.did = {kind: {"switch": 0, "switched": 0, "written": 2, "ended": 0, "too late": 0, "read-only": "", "room": 60} for kind in ("uupd", "bootc", "rpm-ostree")}
        self.room, self.console = 61, ""
        self.walk, self.when = {"when": "switch", "took": 0.4, "finished": True, "read-only": ""}, "written"
        self.kept, self.loses, self.unmarked = "", False, 0

    def ssh(self, command):
        for ask, said in (("lab-stop.py who", json.dumps(self.who)), ("lab-stop.py tight", "9 files\n" + json.dumps({"room": self.room})),
                          *((f"lab-stop.py rounds 2 {kind}", "round 1\n" + json.dumps(did)) for kind, did in self.did.items()), ("cat /var/tmp/lab-walk.json", json.dumps(self.walk)),
                          ("sudo python3 -I -", f"the image has fs-verity: True, the mark: {not self.unmarked}")):
            if ask in command:
                return 0, said
        if found := re.search(r"lab-stop.py restart (\d+) (uupd|bootc|rpm-ostree)$", command):
            self.kept = self.kept if self.loses else "kept-" + found[1]
            return 255, f"{self.when}\nConnection to 127.0.0.1 closed by remote host."
        return (0, self.kept or "gone") if command.startswith("sudo cat /var/lab-just-before") else None


class Crashes:
    """D-250 on a PC as it should be: what a start says, by how the one before it ended. `here` is False for a PC without D-250."""
    LOOK, WORDS = (base64.b64encode(program.encode()).decode() for program in (ec.AFTER_A_CRASH, ec.WHAT_THE_NOTICE_SAYS))

    def __init__(self, folder):
        self.folder, self.here, self.ended, self.stopping, self.early, self.late, self.hangs, self.full, self.fills = folder, True, "shutdown", False, False, False, False, False, False
        self.oops, self.dumps, self.open, self.reports, self.told, self.on, self.shown, self.page = 0, 0, 0, [], 0, False, False, False
        self.runtime, self.next_runtime, self.archived = True, True, 0
        self.begin()

    def begin(self):
        how, was_on = self.ended, self.on
        self.ended, self.on, self.shown, self.page, self.allow = "shutdown", False, False, False, "yes"
        if not self.here:
            self.allow = "No such file or directory"
            return
        if self.oops and was_on:
            self.dumps, self.why = self.dumps or 1, "oops"
        self.oops, self.runtime = 0, self.next_runtime
        if self.hangs == "it reads":                            # the start is noted, and systemd-pstore takes the dump
            self.allow, self.archived, self.dumps = "no: the crash of an earlier start could not be read", self.archived + self.dumps, 0
            return
        if self.hangs:
            self.allow = "No such file or directory"
            return
        if self.full:
            self.allow = "no: disk"
            return
        self.open = self.open + 1 if how != "shutdown" else 0
        if self.dumps:
            title = {"panic": ec.HAD_TO_RESTART, "late": ec.WHILE_SHUTTING_DOWN, "oops": ec.NOT_SHUT_DOWN if how != "shutdown" else "The system reported an internal error"}[self.why]
            self.report(title, self.why != "late" and (self.why == "panic" or how != "shutdown"))
        elif how != "shutdown":
            self.report(ec.NOT_SHUT_DOWN, None)
        self.dumps = 0
        if self.open >= 3:
            self.allow = f"no: {self.open} starts in a row ended without a shutdown"
        self.on = self.allow == "yes" and not self.fills and self.runtime

    def report(self, title, notice):
        self.reports.append({"id": f"system-crash-{len(self.reports) + 1}", "title": title, "time": f"2026-12-22T10:{len(self.reports):02d}:00Z", **({} if notice is None else {"crash": {"notice": notice}})})

    def click(self):
        self.shown, self.page = False, self.shown

    def dies(self, how, restarts):
        """The PC has crashed: what the console says of it."""
        if self.on:
            self.dumps, self.why = 1, how
        self.ended = "panic"
        with (self.folder / "logs/serial.log").open("a") as f:
            f.write("Kernel panic - not syncing: sysrq triggered crash\n" + (f"Rebooting in {restarts} seconds..\n" if restarts else ""))

    def ssh(self, command):
        if self.LOOK in command:
            files = {f"{r['id']}.{kind}": mode for r in self.reports if "crash" in r
                     for kind, mode in (("json", "644 root root"), ("txt", "640 root wheel"), ("raw", "600 root root"))}
            return 0, json.dumps({"kernel.panic": "10" if self.on else "0", "store": "efi_pstore" if self.on else "(null)", "allow": self.allow, "room": 9000 if self.fills else 90000,
                                  "dumps": {"dump-type0-1": "600 root root"} if self.dumps else {}, "files": files, "archived by systemd": {str(n): "" for n in range(self.archived)}, "reports": self.reports})
        if self.WORDS in command:
            return 0, f"The last time was on December 22 at 15:37. {STAYS_OFF if self.open >= 3 and not self.on else ''}" if self.reports else ""
        if "--unit=lab-crash " in command:
            self.dies("panic", 10 if self.on else 0)
        elif command == "sudo systemctl poweroff" and self.late:
            self.dies("late", 0)
        elif command == "sudo systemctl reboot" and self.early:
            self.begin()
            self.on = False
            self.dies("panic", 30)
            self.begin()
        elif "insmod" in command:
            self.oops = 1
            return 0, "BUG: unable to handle page fault for address: ffffffff"
        elif command.startswith("cat /sys/firmware/efi/efivars/dump-type") or "problems/system-crash-*.raw" in command:
            return 1, ""
        elif command.endswith("tail -1 ~/.local/state/tgos/crash-told"):
            self.shown = self.shown or self.told != len(self.reports)
            self.told = len(self.reports)
            return 0, f"system-crash-{self.told}" if self.told else ""
        elif command == "pgrep -u tgos -f '[t]gos-dashboard --crash-notice'":
            return (0 if self.shown else 1), ""
        elif command == "pgrep -u tgos -a -f '[t]gos-dashboard --page problems'":
            return (0, "4321 /usr/bin/python3 /usr/bin/tgos-dashboard --page problems") if self.page else (1, "")
        elif command.startswith("echo $(($(stat -f"):
            return 0, "9000" if self.fills else "90000"
        elif command == "true" and self.ended in ("panic", "late"):
            return 255, ""
        else:
            self.early = self.early or "touch /var/tgos-lab-early" in command
            self.late = self.late or "start tgos-lab-late.service" in command
            if "/tgos-crash-report.service.d" in command:
                self.hangs = "" if "rm -r" in command else "it reads" if "tgos-lab-hang.py" in command else "it starts"
            self.full = (self.full or "add-wants tgos-crash-report.service tgos-lab-full" in command) and "rm -f /var/tgos-lab-full*" not in command
            self.fills = "rm /sys" not in command if "TgosLab" in command else self.fills
            self.next_runtime = "--delete" in command if "efi=noruntime" in command else self.next_runtime
            return None
        return 0, ""


class Lock:
    """KI-286: a PC on which a program's lock refuses a restart to root, and systemd's own target does not."""
    refuses, restarts = "both", True

    def __init__(self, v):
        self.v, self.starts, self.held = v, 1, False
        (v.dir / "logs/serial.log").touch()

    def ssh(self, command):
        if command.endswith(ec.BOOT_ID):
            return 0, f"start-{self.starts}"
        if "--unit=lab-lock" in command:
            self.held = True
        elif command.startswith("systemd-inhibit --list"):
            return 0, "lab 0 root 1234 systemd-inhibit shutdown the case block" if self.held else ""
        elif "systemctl reboot" in command:
            assert "sudo systemd-run --quiet --wait --pipe --collect" in command, "with a terminal somebody could be asked"
            if self.refuses == "neither starts":
                return 124, ""
            if self.refuses == "both" or "--check-inhibitors=no" not in command:
                return 1, "The current polkit policy does not allow root to ignore inhibitors" if "=no" in command else "Operation denied due to active block inhibitor"
            self.starts += 1
        elif "reboot.target" in command and self.restarts:
            self.starts += 1
            with (self.v.dir / "logs/serial.log").open("a") as f:
                f.write("[  100.1] reboot: Restarting system\n")
        else:
            return None
        return 0, ""


@pytest.mark.parametrize("refuses, restarts, bad", [("both", True, 0), ("the first", True, 1), ("neither starts", True, 1), ("both", False, 2)])
def test_a_lock_that_refuses_less_or_more_is_told(refuses, restarts, bad, tmp_path, monkeypatch):
    """The base of 0.1.9 let root ignore the lock; a systemd that also refused its own target would leave the restart tests without a way. A command that fails for another reason has
    shown nothing."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Lock(v)
    v.disks.refuses, v.disks.restarts = refuses, restarts
    ec.CASES["a-restart-past-a-lock"][0](v)
    assert v.r.bad == bad
    assert any("start --no-block" in x[1] for x in v.asked if x[0] == "ssh") == (refuses == "both"), "after a wrong answer the case goes no further"


class TwoGames:
    """A PC whose one TPM is asked by two games at once, and a verifier that signs with a real key. `tgos verify-result` is the real one."""

    def __init__(self, v, monkeypatch, **change):
        self.v, self.posts, self.results, self.signs, self.kept = v, [], {}, Ed25519PrivateKey.generate(), "- 0x81000001"
        self.no_chip = self.old_check = self.same = self.one_after_the_other = self.busy = self.no_check = self.no_log = self.leaves_a_key = self.unsigned = self.physical = self.swapped = False
        self.__dict__.update(change)
        self.key = base64.b64encode(self.signs.public_key().public_bytes_raw()).decode()
        monkeypatch.setattr(v, "lab", lambda script, *a, **kw: Dry.lab(v, script, *a, **kw).replace('"x"', f'"{self.key}"'))
        was = ec.run

        def run(*a, **k):
            if a[0] == "journalctl":
                return subprocess.CompletedProcess(a, 0, "" if self.no_log else "\n".join(["[verifier] listening on http://127.0.0.1:8089", *(f'[verifier] 127.0.0.1 "POST {p} HTTP/1.1" 200 -' for p in self.posts)]))
            return subprocess.run([str(x) for x in a], text=True, capture_output=True, **k) if "verify-result" in a else was(*a, **k)
        monkeypatch.setattr(ec, "run", run)

    def signed(self, question, **more):
        result = {"schema": 1, "issued_at": time.time() - 1, "expires_at": time.time() + 299, "relying_party_challenge": base64.b64encode(bytes.fromhex(question)).decode(),
                  "attestation_key": {"proof": "certified"}, "subject": {"ak_name": "00", "ek_pseudonym": "00"},
                  "verdicts": {"hardware_trust": "physical" if self.physical else "virtual", "eac_linux_v2_platform_requirements": {"state": "met" if self.physical else "met_on_virtual_tpm", "failing": []}}, "checks": [], **more}
        signature = (Ed25519PrivateKey.generate() if self.unsigned else self.signs).sign(canonical(result))
        return json.dumps({"result": result, "signature": base64.b64encode(signature).decode(), "verifier_public_key": self.key})

    def ssh(self, command):
        if "tpm2_getcap handles-persistent" in command:
            return 0, f"{self.kept}\nend"
        if "mkdir /tmp/lab-games" in command:
            questions = re.findall(r"--challenge ([0-9a-f]{64}) >(\d)\.json", command)
            assert [n for _, n in questions] == ["0", "1"] and command.count(" & ") == 2 and command.index("tgos-status.service") < command.index("; wait;")
            if self.swapped:
                questions = [(questions[1][0], "0"), (questions[0][0], "1")]
            self.results = {n: self.signed(questions[0][0] if self.same else q) for q, n in questions}
            begin, end = "/v1/sessions", "/v1/sessions/0a1b/evidence"
            self.posts += [begin, end, begin, end] if self.one_after_the_other else [begin, begin, end, end]
            self.kept += "\n- 0x81000002" * self.leaves_a_key
            self.measured = 1000 * len(self.posts) - 500 * self.old_check
            return 0, f"{1000 * len(self.posts)}\n3\n{2 if self.busy else 3}\n{'exit-code' if self.no_check else 'success'}\n{1000 * len(self.posts) + 4}"
        if command.startswith("jq -c '[.meta.generated_at, .meta.tpm_clock != null"):
            return 0, f'[{self.measured},' + ('false,"tpm2_readclock failed: the TPM is busy",""]' if self.no_chip else 'true,"",""]')
        if got := re.fullmatch(r"cat /tmp/lab-games/(\d)\.json", command):
            return 0, self.results[got[1]]
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"busy": True}, "round 1: two attestations and a check at once all end well"), ({"no_check": True}, "round 1: two attestations and a check at once all end well"),
    ({"no_chip": True}, "round 1: the check began in these seconds, and the TPM answered it"), ({"old_check": True}, "round 1: the check began in these seconds, and the TPM answered it"),
    ({"same": True}, "round 1: each result answers its own game's question"), ({"swapped": True}, "round 1: each result answers its own game's question"), ({"unsigned": True}, "round 1: each result answers its own game's question"),
    ({"physical": True}, "round 1: a game that wants a real security chip refuses"), ({"one_after_the_other": True}, "in 0 of 3 rounds the second attestation began before"),
    ({"leaves_a_key": True}, "the TPM keeps the same keys as before"), ({"no_log": True}, "the verifier's log cannot be read")])
def test_the_lab_sees_two_games_that_get_each_others_answer(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = TwoGames(v, monkeypatch, **change)
    found = failures(v, "two-games-ask-the-chip-at-once")
    assert not found if says is None else any(says in x for x in found), found


class WayBack(TwoGames):
    """A PC with 0.1.9 that takes a newer version, goes back and goes forward again, and a verifier that judges it by the list that the case has written and signs with a real key. `tgos verify-result` is the
    real one. AT: the start in which something is wrong."""
    NUMBER, KERNEL = {"before": "0.1.9", "older": "0.1.10"}, {"before": "7.3.6-ogc4.1.fc45.x86_64", "older": "7.3.9-ogc1.1.fc45.x86_64"}
    INITRD, STARTS = {"before": "aa", "older": "bb"}, ("first", "newer", "back", "again")

    def __init__(self, v, monkeypatch, at="back", **change):
        super().__init__(v, monkeypatch)
        self.at, self.start, self.turned, self.skips, self.answer = at, 0, False, [], ""
        self.one_number = self.other_number = self.no_number = self.no_update = self.unlisted = self.other_system = self.other_starts = self.no_answer = self.not_met = self.other_kernel = self.other_pc = self.other_question = False
        self.menu_stays = self.not_skipped = self.unsaid = self.says_it_late = self.broken = self.not_loaded = self.still_skipped = self.remembers = False
        self.attest_exit = self.proof = self.releases = self.program = None                                    # PROGRAM: for which minimum verify-result answers something else, its exit code and its words
        self.back_exit = self.upgrade_exit = 0
        assert set(change) <= set(self.__dict__), change
        self.__dict__.update(change)
        v.initrd, v.listed = "bb", {"0.1.8": "cc", "0.1.9": "aa", **({} if self.unlisted else {"image build 45.20261221-tgos.0.1.10": "bb"})}
        was = ec.run

        def run(*a, **k):
            if "verify-result" not in a:
                return was(*a, **k)
            with contextlib.redirect_stdout(io.StringIO()) as said:
                code = cli.main([str(x) for x in a[a.index("verify-result"):]])
            minimum, other_code, other_words = self.program if self.program and self.now() else (None, None, None)
            if minimum == a[-1]:
                return subprocess.CompletedProcess(a, code if other_code is None else other_code, said.getvalue() if other_words is None else other_words)
            return subprocess.CompletedProcess(a, code, said.getvalue())
        monkeypatch.setattr(ec, "run", run)

    def now(self):
        return self.STARTS[self.start] == self.at

    def restarted(self):
        self.start, self.turned = self.start + 1, False
        if self.other_starts and self.now():
            self.v.now, self.v.last = self.v.last, self.v.now
            self.v.next = self.v.now
        if self.start == 3 and not self.still_skipped:
            self.skips = []

    def judged(self, question):
        """What the verifier signs about the version that runs."""
        runs = "before" if self.remembers and self.now() else self.v.now
        listed = json.loads((self.v.dir / "edge-verifier-data/reference/boot-files.json").read_text())["entries"]
        entry = next((e for e in listed if e["initrd"][0]["sha256"] == self.INITRD[runs]), None)
        proof = self.proof if self.proof and self.now() else "missing" if self.v.now == "before" else "certified"
        met = (proof == "certified" or self.v.takes_no_proof) and not (self.not_met and self.now())
        kernel = self.KERNEL["older" if self.other_kernel and self.now() else runs]
        matched = entry and {"kernel_version": kernel, "releases": self.releases if self.releases and self.now() else entry["releases"]}
        return met, self.signed("00" * 32 if self.other_question and self.now() else question, subject={"ak_name": "00", "ek_pseudonym": "11" if self.other_pc and self.now() else "00"}, attestation_key={"proof": proof},
                                verdicts={"hardware_trust": "virtual", "eac_linux_v2_platform_requirements": {"state": "met_on_virtual_tpm" if met else "not_met", "failing": [] if met else ["TPM-1"]}},
                                checks=[{"id": "TPM-1", "status": "warn" if met else "fail", "basis": "tpm", "detail": "a virtual TPM"},
                                        {"id": "K-10", "status": "pass" if entry else "fail", "basis": "measured", "detail": "the kernel and its initrd", "evidence": {"matched": matched}}])

    def ssh(self, command):
        v = self.v
        if "/usr/lib/os-release" in command:                                                                    # the real sed, on lines as the images have them
            number = self.NUMBER["before" if self.one_number else v.last if self.other_number and self.now() else v.now]
            (v.dir / "os-release").write_text('NAME="Bazzite"\nOSTREE_VERSION="45.20261221' + ("" if self.no_number else f"-tgos.{number}") + '"\nBUILD_ID="TGOS 0.1.0 release on Bazzite"\n')
            kernel = self.KERNEL[v.last if self.other_system and self.now() else v.now]
            return 0, subprocess.run(["bash", "-c", command.replace("/usr/lib/os-release", str(v.dir / "os-release")).replace("uname -r", f"echo {kernel}")], capture_output=True, text=True).stdout.strip()
        if command == "rpm-ostree status --json":
            return 0, json.dumps({"deployments": [{"version": "45-tgos." + self.NUMBER[n], "container-image-reference-digest": IMAGES[n], "booted": n == v.now, "staged": n == v.next != v.now and not self.turned}
                                                  for n in dict.fromkeys((v.next, v.now, v.last))]})
        if command.startswith("grep -q '^def prove_key("):
            return int(v.now == "before"), ""
        if "start uupd.service" in command and self.no_update:
            return 0, "exit 0"
        if " attest --verifier " in command:
            question = re.search(r" --json --challenge ([0-9a-f]{64}) >/tmp/lab-game\.json 2>", command)[1]
            met, self.answer = self.judged(question)
            if self.no_answer and self.now():
                self.answer = ""
                return 0, "2"
            return 0, str(self.attest_exit if self.attest_exit and self.now() else 3 if met else 1)
        if command == "cat /tmp/lab-game.json":
            return 0, self.answer
        if command.startswith("tail -n 5 /tmp/lab-game.txt"):
            return 0, "attestation failed: verifier unreachable"
        if "tgos-updates back" in command:
            if not self.menu_stays:
                v.next, self.turned = "before", True
            self.skips = [] if self.not_skipped else [IMAGES["older"]]
            words = "Until then this PC doesn't have the fixes in 0.1.10."
            return self.back_exit, "\n".join([words * (not self.unsaid and not self.says_it_late), "Keep 0.1.9 and skip 0.1.10? [y/N] y", words * self.says_it_late, "Done. Restart the computer now: 45.20261207-tgos.0.1.9 starts."])
        if "/var/lib/tgos/failed-updates.json" in command:
            return 0, json.dumps(self.skips)
        if command == "sudo tgos status":
            return (1, "NOT_MET") if self.broken and self.now() else (3, "")
        if "bootc upgrade" in command:
            v.next = v.now if self.not_loaded else v.served
            return self.upgrade_exit, "Added layers:     0     Size: 0 bytes"
        return None


ONE_REASON = "refuses, for the release and for nothing else"


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"no_number": True}, "the system does not say which version it is"), ({"one_number": True}, "a game cannot tell TGOS 0.1.9 from TGOS 0.1.9"), ({"no_update": True}, 'the update "older" is loaded'), ({"unlisted": True}, "own list names its initrd"),
    ({"other_starts": True, "at": "newer"}, "the newer version (boot menu: *before"), ({"other_starts": True}, "after the way back (boot menu: *older"), ({"other_system": True}, "after the way back: the system says"), ({"other_number": True}, "after the way back: the system says"), ({"no_answer": True}, "after the way back: the PC has no signed result: exit 2, attestation failed: verifier unreachable"),
    ({"not_met": True}, "after the way back: the PC meets every requirement"), ({"not_met": True, "attest_exit": 3}, "after the way back: the PC meets every requirement"), ({"attest_exit": 5}, "after the way back: the PC meets every requirement"),
    ({"proof": "certified"}, "after the way back: the key proof is certified"), ({"proof": "missing", "at": "newer"}, "with the newer version: the key proof is missing"),
    ({"other_kernel": True}, "after the way back: the signed result names the kernel that runs"), ({"releases": ["0.1.8"]}, "after the way back: the signed result names the kernel that runs"), ({"other_pc": True}, "after the way back: for the verifier it is the same PC"),
    ({"releases": ["0.1.9", "0.1.10"]}, ONE_REASON), ({"other_question": True}, ONE_REASON), ({"program": ("0.1.10", 1, "Traceback (most recent call last):")}, ONE_REASON), ({"program": ("0.1.10", 0, None)}, ONE_REASON),
    ({"other_question": True, "at": "newer"}, "with the newer version: the game that asks for 0.1.10 says yes"), ({"program": ("0.1.9", 1, None)}, "after the way back: the game that asks for 0.1.9 says yes"),
    ({"program": ("0.1.10", 0, "signature valid (pinned verifier key); challenge as expected"), "at": "newer"}, "with the newer version: the game that asks for 0.1.10 says yes"), ({"program": ("0.1.10", 0, "signature valid (pinned verifier key); required: the kernel and initrd of 0.1.10 or later (K-10); valid until"), "at": "newer"}, "with the newer version: the game that asks for 0.1.10 says yes"), ({"program": ("0.1.10", 1, None), "at": "again"}, "forward again: the game that asks for 0.1.10 says yes"),
    ({"unsaid": True}, "the question whether to go back says before it"), ({"says_it_late": True}, "the question whether to go back says before it"), ({"back_exit": 1}, "the older version is the next start: exit 1"), ({"menu_stays": True}, "the older version is the next start: exit 0"),
    ({"not_skipped": True}, "updates skip the one that was left on purpose"), ({"broken": True}, "tgos status: exit 1"),
    ({"upgrade_exit": 1}, "the person has the version loaded that was left: exit 1"), ({"not_loaded": True}, "the person has the version loaded that was left: exit 0"), ({"still_skipped": True}, "updates skip it no more"),
    ({"remembers": True, "at": "again"}, "forward again: the signed result names the kernel that runs"), ({"other_starts": True, "at": "again"}, "forward again (boot menu: *before"), ({"other_system": True, "at": "again"}, "forward again: the system says"), ({"broken": True, "at": "again"}, "tgos status: exit 1")])
def test_the_lab_sees_a_game_that_does_not_go_by_the_release(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.now = v.next = v.last = "before"
    v.disks = WayBack(v, monkeypatch, **change)
    bad = failures(v, "the-way-back-and-a-game-that-asks-for-more")
    assert not bad if says is None else says in bad[0], bad
    assert not [x.name for x in tmp_path.iterdir() if x.name == "game-result.json" or x.name.startswith("edge-verifier")]


class TwoKeyboards:
    """A built-in keyboard and one that is plugged in, to which QEMU gives the keys from then on. The kernel counts the time for each keyboard by itself and forgets a keyboard that goes."""

    def __init__(self, v, monkeypatch, **change):
        self.v, self.starts, self.clock, self.down, self.second, self.since = v, 1, 0.0, {"built in": set(), "USB": set()}, False, None
        self.adds_up = self.goes_on = self.does_nothing = self.sticks = self.not_plugged = self.cut_short = self.loses_the_change = self.a_crash = self.waits = self.there = self.not_again = False
        self.plugs = 0
        self.__dict__.update(change)
        monkeypatch.setattr(ec.time, "sleep", self.sleeps)

    def all_down(self):
        return set.union(*self.down.values()) == {29, 56, 111} if self.adds_up else {29, 56, 111} in self.down.values()

    def sleeps(self, seconds):
        self.clock += seconds
        if self.since is not None and self.clock - self.since >= 5 and not self.does_nothing:
            self.starts, self.since, self.down, self.there = self.starts + 1, None, {"built in": set(), "USB": set()}, self.waits and not self.loses_the_change

    def qmp(self, command, events=(), **what):
        if command == "device_add":
            self.plugs += 1
            self.second = not self.not_plugged and not (self.not_again and self.plugs == 3)
        elif command == "device_del":
            self.second = False
            self.down["USB"] = set() if not self.sticks else self.down["USB"]
            self.since = self.since if self.goes_on else None
        for e in events:
            code = {"ctrl": 29, "alt": 56, "delete": 111, "esc": 1}[e["data"]["key"]["data"]]
            board = self.down["USB" if self.second else "built in"]
            (board.add if e["data"]["down"] else board.discard)(code)
        if events:
            self.since = (self.since if self.since is not None else self.clock) if self.all_down() else None

    def ssh(self, command):
        if command.startswith(ec.BOOT_ID):
            return 0, f"{self.starts}\nrunning" if "is-system-running" in command else str(self.starts)
        if "base64 -d | sudo python3 -I -" in command:
            return 0, "\n".join([f"{name} {' '.join(map(str, sorted(held)))}" for name, held in self.down.items() if held] + ["end"])
        if "journalctl -b -1" in command:
            return 0, "Rebooting: Ctrl-Alt-Del was pressed more than 7 times within 2s\nJournal stopped\nend" if self.cut_short else "Reached target reboot.target - System Reboot.\nJournal stopped\nend"
        if "--append=lab.keys=1" in command:
            self.waits = True
            return 0, "Changes queued for next boot."
        if "lab.keys=1 /proc/cmdline" in command:
            return 0, "lab.keys=1\nend" if self.there else "end"
        if self.a_crash and "base64 -d <<<" in command and "python3 -I -" in command:
            code, said = self.v.crashes.ssh(command)
            return code, json.dumps({**json.loads(said), "reports": ["a report"]})
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"adds_up": True}, "that restarts nothing"), ({"goes_on": True}, "that restarts nothing either"), ({"sticks": True}, "it was pulled out with the keys down, and none counts as pressed"),
    ({"not_plugged": True}, "two of the keys are held on one keyboard and the third on another"), ({"does_nothing": True}, "restart"), ({"cut_short": True}, "they restart the PC in order"),
    ({"not_again": True}, "all three are held on the second keyboard, which is there again"), ({"loses_the_change": True}, "the change that waited for the restart is there"), ({"a_crash": True}, "TGOS does not call it a crash")])
def test_the_lab_sees_keys_that_count_across_keyboards(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = TwoKeyboards(v, monkeypatch, **change)
    found = failures(v, "the-three-keys-on-a-second-keyboard")
    assert not found if says is None else any(says in x for x in found), found


class DeadScreen:
    """D-290 and D-291 on a PC as it should be. Each of the first ones below is False for a PC that lacks it: the keys, the messages, the second message only, a restart in order, a program that is really stopped, a lock that holds, a message that stays in the list,
    messages that the desktop draws and not only takes, that leave the screen after a minute, and one after the login."""
    BOOT = "cat /proc/sys/kernel/random/boot_id"

    def __init__(self, v, monkeypatch):
        self.set = self.told = self.second = self.ordered = self.frozen = self.locks = self.kept = self.drawn = self.leaves = self.at_the_login = True
        self.message = None                                   # since when an urgent message is there
        self.v, self.starts, self.lock, self.stops, self.leave, self.clock, self.since, self.requested = v, 1, False, [], "0", 0.0, None, False
        monkeypatch.setattr(ec.time, "sleep", lambda s: setattr(self, "clock", self.clock + s))
        (v.dir / "logs/serial.log").touch()

    def qmp(self, command, events=(), filename=""):
        """The keyboard, the power button and the screen. The kernel takes no second request: it restarts the PC at the next press."""
        if command == "screendump":
            Path(filename).write_bytes(b"P6\n64 200\n255\n" + b"\x10\x10\x20" * 64 * 200)
            return
        which, down = tuple(e["data"]["key"]["data"] for e in events), any(e["data"]["down"] for e in events)
        self.leave = "1" if command == "system_powerdown" else "0" if which == ("esc",) else self.leave
        if which != ec.LEFT_KEYS:
            return
        if down and self.requested:
            with (self.v.dir / "logs/serial.log").open("a") as f:
                f.write("sysrq: Resetting\n")
        elif down:
            self.since = self.clock
            return
        elif self.since is None or self.clock - self.since < 5:
            return
        elif self.lock and self.locks:
            self.requested = True
            return
        self.starts, self.since, self.requested, self.lock = self.starts + 1, None, False, False
        self.message = self.clock + 9 if self.told and self.at_the_login else None          # after a login the desktop's bar comes first

    def ssh(self, command):
        if command == self.BOOT:
            return 0, str(self.starts)
        if command == "python3 -W ignore ~/lab-reader.py":    # the desktop draws a message three seconds after it has taken it, and for a minute
            age = self.clock - self.message if self.message is not None else -1
            there = self.drawn and 3 <= age and (age < 60 or not self.leaves)
            return 0, f"notification|The graphics card stopped responding{' before the PC was restarted' * (self.starts > 1)}|Here is why.||" if there else "button|Start|||"
        if ec.RESTART_KEYS in command:
            return 0, "active\n29,56,111\n5000\n16" if self.set else "inactive\n\n0\n16"
        if "/dev/kmsg" in command:
            lines = base64.b64decode(re.search(r"base64 -d <<<(\S+)", command)[1]).decode().split("\n")
            assert all(x.startswith("<3>") for x in lines)
            self.stops += graphics.stops_in([graphics.Row(float(n), x[3:], "1" * 32) for n, x in enumerate(lines)])
            self.message = self.clock if self.told and (len(self.stops) == 1 or self.second) else None
        elif "graphics-told" in command:                      # one line for each message: in the game, in the game, at the login
            there = 0 if not self.told else len(self.stops) + (self.starts > 1) - (len(self.stops) == 2 and not self.second)
            return (0 if f'" = {there} ]' in command else 1), ""
        elif "-u 'tgos-game-check@graphics-" in command:
            return 0, "The graphics card stopped responding" + (" before the PC was restarted" if "login" in command else "") if self.told else ""
        elif "-u lab-notices" in command:
            return 0, "2 member=Notify" if self.kept else "1 member=CloseNotification 1 member=Notify 1 member=NotificationClosed"
        elif command == "tgos why":
            return 0, "Game X closed after 45 seconds: the graphics card stopped responding" if self.told else "Game X closed after 45 seconds with an error (code 1)"
        elif "kwin_wayland" in command:
            return 0, "Tsl" if self.frozen else "Ssl"
        elif ec.LEAVE in command:
            return 0, self.leave
        elif "journalctl -b -1" in command:
            return 0, "Reached target reboot.target - System Reboot." if self.ordered else ""
        elif "is-system-running" in command:
            return 0, "running"
        elif "show -P MainPID lab-game" in command:
            return 0, "4242"
        self.lock = self.lock or "--unit=lab-lock" in command
        return None


class StoppedWalk:
    """A PC whose update has files without fs-verity (KI-232), with the names that they have in the build of E-413. REQUIRES: whether its start asks for it, by what the mark is. AS_IT_CAME: where
    the walk is held, if not where the case holds it. LETTER: what the kernel says of the walk's process, when it is held and when the update is loaded. BESIDE: whether the walk and its timer run while the case makes a state."""
    MARK = base64.b64encode(ec.AS_A_STOPPED_WALK_LEFT_IT.encode()).decode()
    NAMES = "b5240572", "a8cf130c", "ed248c6c", "ec4246ea", "c5f16593", "f265f969"

    def __init__(self, **change):
        self.requires, self.as_it_came, self.waits, self.swap, self.there = (lambda mark: mark == "marked"), "", True, "/dev/zram0 partition 3014652 0 100", [True] * 6
        self.asks, self.held, self.reached, self.letter, self.beside, self.loads, self.takes = False, "", "g", "T", "inactive\ninactive", True, True
        vars(self).update(change)

    def ssh(self, command):
        if command == "cat /proc/swaps":
            return 0, self.swap
        if "is-active tgos-verity-migrate" in command:
            assert "for u in timer path service; do sudo systemctl stop tgos-verity-migrate.$u; done" in command and "set ex-integrity.fsverity maybe" in command
            return 0, "Failed to stop tgos-verity-migrate.path: Unit tgos-verity-migrate.path not loaded.\n" + self.beside
        if "sudo bootc switch" in command and not self.loads:
            return 0, "error: no room"
        assert "/etc/lab-black-box.sh" not in command, "the box would end the wait that the case looks for"
        if self.MARK not in command:
            return None
        upto, how, mark, *files = command.split("sudo python3 -I - ")[1].split()
        if upto == "pause":
            assert float(files.pop()) >= 1500
            self.held = self.as_it_came or f"{int(float(how) * 65536):04x}"
        self.reached = self.held if upto in ("pause", "as-it-is") else upto
        self.there = [name < self.reached for name in self.NAMES]
        for f in files if self.takes else ():
            self.there[{ec.FOR_UDEVD: 2, ec.FOR_EMERGENCY: 3, ec.FOR_SYSTEMD: 4, ec.FOR_THE_TPM: 5}[f]] = how == "with"
        self.asks = self.requires(mark)
        left = max(0, int((1 - int(self.reached.ljust(4, "0"), 16) / 65536) * 172252)) if self.reached < "g" else len(files) * (how == "without")
        return 0, ("; ".join(f"/usr/lib/x is {name}, {'has fs-verity' if there else 'has none'}" for name, there in zip(self.NAMES, self.there))
                   + f"\nwithout fs-verity: {left} of 172252 files, the first {self.reached}; the newest image: enabled, not marked; the walk: {self.letter[-1 if upto == 'as-it-is' else 0]}; not possible: []")

    def watched(self):
        """What the build of E-413 did (evidence/fixes/zram-wait/)."""
        udevd, emergency, rules, tpm = self.there[2:]
        waited = "dev-ttyS0.device 6 s, dev-zram0.device 88 s" if self.waits and self.reached >= "bf" and (not rules or not udevd and not emergency) else "no device"
        if not self.asks or all(self.there):
            return "login after 35 s; waited for: dev-zram0.device 7 s"
        if "b0" <= self.reached < "b5":
            return "Kernel panic after 16 s; waited for: no device"
        if not tpm:
            return "login after 542 s, at start 5; waited for: " + waited
        return f"{ec.EMERGENCY if emergency else 'neither login nor emergency shell'} after 109 s; waited for: " + waited


class Dry(ec.Edge):
    """No VM: the commands are kept, and the answers are those of a healthy PC."""

    def __init__(self, tmp):
        super().__init__(ec.Report(tmp / "case.txt"), IMAGES, 1, 1, random.Random(1))
        self.dir, self.asked, self.now, self.next, self.last = tmp, [], "older", "older", "older"
        self.served, self.full, self.mode, self.runs_in = "older", False, "protected", "protected"
        self.slept, self.devices, self.stopped, self.year = 0, ["0000:00:00.0"], [], "2026"
        self.due_in, self.modules, self.disks, self.walk = 40000, Modules(), None, Walk()
        (tmp / "logs").mkdir()
        self.crashes = Crashes(tmp)
        self.failing = []
        self.refused = 'avc:  denied  { read } for comm="other" name="x"'
        self.usb, self.lang, self.window, self.sb, self.package = 0, "en_US.UTF-8", False, "on", False
        self.older_grub, self.old_menu, self.spaced, self.words, self.grub = False, False, False, "1", "a"
        (tmp / "vm.conf").write_text("NAME=x\nMEM=6144\nCPUS=4\nSSH_PORT=2222\n")
        (tmp / "disk.qcow2").write_text("")

    asked_by, start_sets = {}, True                                              # who had fs-verity switched on, and whether a start sets ostree right
    order = "12000000\n12000001\n60000000\n13000000"                             # TuneD up, greenboot's check begun and ended, logins allowed

    def lab(self, script, *args, **kw):
        assert (REPO / "lab" / script).exists()
        self.asked.append((script, *args))
        if script == "vm-start.sh":
            self.iommu = "off" not in args[-2:]
        if script == "verifier-start.sh":
            self.old_verifier = "VERIFIER_SRC" in kw
            self.takes_no_proof = kw.get("VERIFIER_KEY_PROOF") == "report"
        if script == "verifier-start.sh" and "VERIFIER_DATA" in kw:
            self.pinned = [e["releases"] for e in json.loads((Path(kw["VERIFIER_DATA"]) / "reference/boot-files.json").read_text())["entries"] if e["pins_deployment"]]
        if script == "verifier-start.sh" and "VERIFIER_STATE" in kw:                   # the evidence that it will keep
            (Path(kw["VERIFIER_STATE"]) / "results").mkdir(parents=True, exist_ok=True)
            (Path(kw["VERIFIER_STATE"]) / "results" / "evidence-0.json").write_text("{}")
        return 'Running\n{"public_key": "x"}\n' if script == "verifier-start.sh" else ""

    programs = {"tgos-disk-health errors;": "The disk vda couldn't read some of its data\nIt may be failing.", "xwininfo -root -tree": '0x20000a "Sign in to Steam": ("steamwebhelper" "steam")', "pgrep -c steamwebhelper": "7",
                "cat $HOME/lab-prefix/drive_c/said.txt": "Microsoft Windows 10.0.19045", "podman run --rm quay.io/podman/hello": "!... Hello Podman World ...!",
                "firewall-cmd --state": "running\nsuccess", "lab quay.io/prometheus/busybox:latest true": (126, "nftables error: Operation not permitted"), "curl -s -m 20": "lab-page", "wget -T 20": "lab-page", "modprobe xt_TEE": "", "journalctl -b -o cat --no-pager -u tgos-verity-migrate.service": "stopped early: systemd asked it to stop, the next start does the rest", "-j TEE": (1, "Extension TEE revision 0 not supported"), "nmcli con up lab1": "table ip nm-shared-lab1 masquerade", "ip -br link": "waydroid0 UP",
                "pgrep -u tgos -x plasmashell; pgrep": "1200\n1100\n0", "| xargs echo scores:": "scores: 100 200 100 100",
                "systemctl --user show -P CPUWeight app-steam-app236390-4711.scope": "1234\n0",
                "tail -n +1 ~/lab-short/*.txt": '{"name": "game", "longest_ms": 34, "lost_s": 0.1}\n{"name": "kwin", "longest_ms": 80}',
                "ended beside the big app": "", "ended beside a full swap": "", "| xargs echo left:": "left: 900 6000 400\nlate: 9 max\napp-org.example.Late-1.scope has grown by 1500 MiB in 2 s",
                "awk '/^file_mapped / {print": "596 600", "at the second start": "2 600", "grep -cE 'Traceback": "0", "awk '/^MemAvailable/ {print": "3000",
                "for u in app-org.example.Idle-1.scope ": "active\nactive\nactive", "Killed process [0-9]": "Memory cgroup out of memory: Killed process 4711 (python3)", "| xargs echo memory:": "memory: current 5 high max swap.max 0 swap.current 0 current 9 high max swap.max max swap.current 7",
                "-u systemd-suspend.service | tail": "now 0\ntgos-game-memory: for the sleep, app-steam-app236390-4711.scope may go into the swap",
                "for u in app-steam-app236390-4711.scope ": "active\nactive\nfailed",
                "sleep 20; for u in app-steam-app1-1.scope": "app-steam-app1-1.scope active success continue\napp-steam@lab.service active success continue\napp-org.example.Other-1.scope failed oom-kill stop",
                "ended in a group without memory": "\n".join(f"Memory cgroup out of memory: Killed process {n} (tail)" for n in (7, 8, 9)),
                "for i in $(seq 25); do case $(systemctl --user is-active tgos-game-memory.service)": "inactive success\na game runs",
                "$PWD/lab-reads.py": "\n".join(f"{name}: {'opened' if may else 'refused'}" for name, (*_, may) in ec.TYPING.items()), "gamemoderun LAB_SETTING=": "two words, the game"}

    def second(self, name):
        (self.dir / name).mkdir()
        pc = Dry(self.dir / name)
        pc.name, pc.r, pc.disks = name, self.r, getattr(self.disks, "other", None)
        return pc

    def ssh(self, command, timeout=900):
        """A healthy PC: an update that is asked for is loaded, but on a full disk."""
        self.asked.append(("ssh", command))
        assert not re.search(r"(?<![$%\w])\{[A-Za-z_]+\}", command), f"a name of Python's in the shell's text: {command}"
        self.beside = "ended beside the big app" if "Big-1.scope" in command else "ended beside a full swap" if "Idle-1.scope" in command else "ended in a group without memory" if "Other-1.scope" in command else self.beside
        if self.beside and "Killed process [0-9]" in command:
            return 0, self.programs[self.beside]
        if "mask tgos-game-memory.service" in command:
            self.old_settings = "unmask" not in command
        if "for i in $(seq 900); do [" in command:
            return 0, "100.1 free 5000 swap 0 game 0\nend 200.2 most " + ("700" if self.old_settings else "0")
        if "for i in $(seq 90); do [" in command:
            self.first = "unit=app-steam-app236390-1.scope" not in command
        for ask, answer in self.programs.items():
            if ask in command:
                if ask.startswith("awk '/^file_mapped") and not self.first:
                    answer = self.programs["at the second start"]
                return answer if isinstance(answer, tuple) else (0, answer)
        for part in filter(None, (self.disks, self.modules, self.walk, self.crashes)):
            if (answer := part.ssh(command)) is not None:
                return answer
        if command == "rpm-ostree status --json":
            return 0, json.dumps({"deployments": [
                {"version": "45-tgos.0.1.9", "container-image-reference-digest": IMAGES[n], "booted": n == self.now, "staged": n == self.next != self.now}
                for n in dict.fromkeys((self.next, self.now, self.last))]})
        self.full = "fallocate" in command or (self.full and "rm -f" not in command)
        if " cowsay" in command and "rpm-ostree" in command:
            self.package = "uninstall" not in command.rsplit("rpm-ostree", 1)[1]
        if ("uupd.service" in command and " start " in command or "bootc upgrade" in command) and not self.full and "lab-cut" not in command and not (self.package and self.served == "clash"):
            # With an extra package, a version that never finished a start is removed: at once, or at the shutdown while the updater still runs.
            again = self.package and self.hung and self.served == "hang"
            self.at_the_shutdown = (again or self.left) and "90-lab.conf" in command
            self.next = self.now if again and not self.at_the_shutdown else self.served
        self.switched = self.switched or "bootc switch" in command
        self.next = self.served if "sudo bootc switch" in command else self.next
        if "tgos-updates desktop" in command:
            self.next = self.served
        if "nmcli dev disconnect" in command:
            self.awake = False
        if command.endswith("tgos-failed-updates status"):
            return 0, "The last update ended with an error"
        if " attest --verifier " in command:
            rc, status, detail = self.judged[self.iommu]
            self.judged_in_this_start = True
            lies = "rt.iommu_groups" in command
            assert shlex.split(command)[:2] == ["sudo", "tgos"] or lies and shlex.split(command)[:5] == ["sudo", "python3", "-I", "-c", ec.LIAR]
            io1 = self.io1.get((self.old_verifier, self.iommu, lies), ("pass", "measured"))
            failing = self.failing or (["IO-1"] if io1[0] == "fail" else [])
            if not (self.old_verifier or self.proves or self.takes_no_proof):                                      # D-365
                failing = ["TPM-1", *failing]
            return 1 if failing else 3 if lies else rc, json.dumps({"result": {
                **({} if self.old_verifier else {"attestation_key": {"proof": self.proof or ("certified" if self.proves else "missing")}}),
                "subject": {"ak_name": self.name, "ek_pseudonym": self.name}, "verdicts": {"eac_linux_v2_platform_requirements": {"failing": failing}},
                "checks": [{"id": "K-13", "status": status, "basis": "measured", "detail": detail}, {"id": "IO-1", "status": io1[0], "basis": io1[1], "detail": "x"}]}})
        if "tpm2-measure.log" in command:
            return 0, self.word
        if "check.py files" in command:
            return self.checked
        if "/etc/motd.d/boot-status" in command:
            return 0, "Enforcing\nlrwxrwxrwx. 1 root root system_u:object_r:etc_t:s0 23 /etc/motd.d/boot-status -> /run/motd.d/boot-status\nGreenboot healthcheck passed - status is GREEN."
        if f"test -e {ec.FLUSHED}" in command:
            return int(self.full), ""
        if "-u systemd-journal-flush.service" in command:
            return 0, "The disk is full (0 MB are free): the system's log of this start stays in memory" if self.full else ""
        if command == "cat /run/tgos-lab-full-said":
            return 0, "no room for one line"
        if "sudo python3 -I -" in command and "https://" not in command:
            return 0, "3 of 9 files of the repository have no fs-verity; ostree's setting: no"
        if "-u tgos-ostree-setting.service" in command:
            return 0, "tgos-verity-migrate: ex-integrity.fsverity = no (was maybe): only this program" if self.start_sets else ""
        if "lab-stop.py who" in command:
            return 0, json.dumps(self.asked_by)
        if "tgos-measure-deployment.service" in command:
            return 0, "tgos-measure-deployment: measuring 'tgos-deployment:composefs-verity:cfs-sha256:00' into PCR 11"
        if "NextElapseUSecRealtime uupd.timer" in command:
            return 0, f"Wed 2026-12-23 04:00:00 UTC\ninactive\n1797940000\n{1797940000 + self.due_in}"
        if "avc: +denied" in command:
            return 0, self.refused
        if command.startswith("sudo ostree fsck"):
            return 0, "fsck exit 0"
        if "last_attestation_check" in command:
            return 0, str(self.pins_the_key and self.judged_in_this_start)
        self.pins_the_key = self.pins_the_key or "echo VERIFIER_PUBLIC_KEY=x " in command
        if "audit records of this start" in command:
            return 0, "Enforcing\naudit records of this start: 0 in auditd's log, 66 in the journal"
        if "tgos-updates back" in command:
            self.next = self.last
        if modes := re.findall(r"tgos mode (general|protected)", command):
            self.mode = modes[-1]
        if command == "sudo grub2-editenv - list | sort":
            return 0, "saved_entry=0" + ("\ntgos_mode_once=general" if self.mode == "general" else "")
        if found := re.search(r"set-locale LANG=(\S+)", command):
            self.lang = found[1]
        if "tgos-dashboard" in command:
            self.window = "cage" in command or self.window and "pkill" not in command
            return (0 if self.window else 1), ""
        if command.startswith("udevadm info"):
            return 0, "E: ID_INPUT_JOYSTICK=1\nE: TAGS=:uaccess:seat:"
        if "Lab twin pad" in command:
            return 0, "event5\nevent6"
        if command.startswith("findmnt /var/mnt/nas"):
            return 1, ""
        if self.sb == "off" and command == "sudo tgos status":
            return 1, "EAC Linux v2 platform requirements: NOT_MET  failing: MB-2, SB-1, SB-2, K-1, K-10"
        if command == "tgos mode status":
            return 0, f"Current boot: {self.runs_in}"
        if "ActiveEnterTimestampMonotonic tuned.service" in command:
            return 0, self.order
        if "systemctl --failed" in command or command == ec.AGAIN:
            return 0, self.again if command == ec.AGAIN else ""
        if "exec systemctl suspend" in command:
            self.slept, self.awake = self.slept + 1, False
        if command.startswith("systemctl is-failed"):
            return 1, ""
        if "/boot/efi/lab-full.bin" in command:
            self.efi_full = "tee" in command
        if command.startswith("df --output=avail -B1M /boot/efi"):
            return 0, "5\nBOOT fedora"
        if command == "systemctl show -P Result bootloader-update.service":
            return 0, "exec-condition" if self.efi_full else "success"
        if command == "sudo bootupctl status --print-if-available":
            return 0, ""
        if "menu_show_once_timeout=60" in command:
            return 0, "menu_show_once_timeout=60"
        if command == "true":
            return (0 if self.awake and not self.at_the_menu else 255), ""
        if "sudo python3 -I - 'https://" in command:
            self.older_grub = True
        if command.startswith("sudo sha256sum /boot/efi/EFI/fedora/grubx64.efi"):
            return 0, self.grub * 64
        if command.startswith("sudo sh -c 'cmp -s /boot/efi/EFI/fedora/grubx64.efi"):
            return int(self.older_grub), ""
        if "unset sysroot.bootloader" in command:
            self.old_menu, self.spaced = True, False
        if command.startswith("sudo bootupctl migrate-static-grub-config"):
            self.old_menu = False
        self.spaced = self.spaced or '"static-configs": null/' in command
        if command == "sudo test -s /boot/grub2/grub.cfg":
            return int(self.spaced), ""
        if command == "rpm -q --qf '%{VERSION}' bootupd":
            return 0, "0.4.1"
        if "systemctl restart bootloader-update.service" in command:
            self.older_grub = self.old_menu = not self.updates_its_boot_loader
        if "kargs --append=lab.old=1" in command:
            self.words = "lab.old=1"
        if command == "cat /proc/cmdline":
            return 0, f"quiet {self.words}"
        if command == ec.MENU:
            return 0, "unset ../loader/grub.cfg" if self.old_menu else "none file"
        if command == "tar -C /usr/lib/tgos/data -c . | base64 -w0":
            with tarfile.open(fileobj=(data := io.BytesIO()), mode="w") as t:
                text = json.dumps({"entries": [{"releases": [r], "initrd": [{"sha256": digest}], "pins_deployment": False} for r, digest in self.listed.items()]}).encode()
                (member := tarfile.TarInfo("./reference/boot-files.json")).size = len(text)
                t.addfile(member, io.BytesIO(text))
            return 0, base64.b64encode(data.getvalue()).decode()
        if command.endswith("base64 -w0"):
            return 0, base64.b64encode(b"\0" * 10240).decode()                      # an empty folder
        if "--unit=lab-asks" in command:
            self.asks = True
        if "ujust tgos-updates back" in command:
            self.left = True
        if "seq 90" in command and command.endswith("systemctl is-active rpm-ostreed.service"):
            self.service = self.stays
            return 0, "active" if self.service else "inactive"
        if "grep -c 'It was removed again'" in command or "grep -c 'It does not start: the PC shuts down'" in command:
            assert re.search(r"_BOOT_ID=[0-9a-f]+ -S @[0-9]+ ", command), command
            return 0, str(int(self.removed and self.had_service == ("removed again" in command)))
        if command == "sudo systemctl stop rpm-ostreed.service":
            self.service = False
        if "-u greenboot-set-rollback-trigger.service" in command:
            return 0, "the loaded update sha256:10104e969d4f is locked and will not be written into the boot menu (D-086)" if self.has_words else ""
        if "/tmp/lab-tries" in command:
            return 0, "3\n1" if self.asks and self.lock_is_met else "1\n1"
        if "|Stopped target basic.target'" in command:
            assert self.counted_once(command.split(" | ", 1)[1])
            return 0, self.shutdown_lines or self.lines
        if command == "cat ~/tgos-lab-kept":
            return 0, "kept" if self.keeps else ""
        if command.startswith("grep -q '^def count_measured_state' /usr/lib/tgos/src/"):
            return int(not self.knows), ""
        if command.startswith("grep -q '^def prove_key(' /usr/lib/tgos/src/"):
            return int(not self.proves), ""
        if command.startswith("sudo sha256sum /usr/lib/modules/"):
            return 0, f"{self.initrd}  /usr/lib/modules/x/initramfs.img"
        if command == "ls /sys/bus/pci/devices":
            return 0, "\n".join(self.devices)
        if command.startswith("sudo systemctl stop systemd-journald"):
            self.stopped = ["systemd-journald.service"]
        if "/dev/tcp/" in command:
            return 1, ""
        for ask, answer in (("cat /sys/power/suspend_stats/success", self.slept), ("cat /sys/bus/pci/devices/0000:09:00.0/iommu_group/type", "DMA-FQ"),
                            ("df --output=avail", 4096), ("cat /sys/class/rtc/rtc0/date", f"{self.year}-01-01"), ("date +%s", int(self.clock)),
                            ("systemctl show -P ActiveState greenboot-healthcheck.service", "failed"), ("cut -d. -f1 /proc/uptime", 200), ("systemctl show -P SubState lab-flatpak", "running"),
                            ("systemctl show -P ActiveState systemd-journald.service", "inactive" if self.stopped else "active"),
                            ("sudo journalctl -b -1 -u ostree-finalize-staged.service -u uupd.service", "No space left on device")):
            if command.startswith(ask):
                return 0, str(answer)
        for ask, answer in (("ls /sys/bus/usb/devices", self.usb), ("sudo systemctl show-environment", f"LANG={self.lang}"), ("sudo timeout 5 head -c 24 /dev/input/event5", 24),
                            ("sudo timeout 5 head -c 24 /dev/input/event6", 0), ("sudo journalctl -k -b --no-pager | grep -c 'I/O error", 7),
                            ("systemctl list-units --state=active", "tgos-protected-hardening.service")):
            if command.startswith(ask):
                return 0, str(answer)
        return (3 if "tgos status" in command else 0), "1"

    @staticmethod
    def counted_once(pipe):
        """A journal can hold a line of systemd twice, and 14 good restarts looked like bad ones for that."""
        lines = "Stopped ostree-finalize-staged.service - OSTree Finalize.\nStopped target basic.target - Basic System.\n" * 2
        return subprocess.run(["bash", "-c", pipe], input=lines, capture_output=True, text=True).stdout.strip() == "2"

    clock, again, awake, efi_full, old_settings, beside, net = 0.0, "", True, False, False, "", ""
    hung, at_the_shutdown, removes_it, shutdown_lines, keeps = False, False, True, "", True
    asks, removed, lock_is_met, wrong, switched = False, False, True, "", False
    left, has_words = False, True                                                    # whether the journal says what became of greenboot's trigger
    service, had_service, stays = True, True, False
    pins_the_key, judged_in_this_start = False, False
    old_verifier, initrd, knows = False, "bb", False
    takes_no_proof, proves, proof = False, True, None
    iommu, listed = True, {"0.1.8": "aa", "image build 45-tgos.0.1.9": "bb"}
    judged = {True: (3, "pass", "all measured"), False: (1, "fail", "no IOMMU was running")}
    # (the installed version's verifier, an IOMMU, a report that lies): IO-1's status and basis
    io1 = {(True, True, False): ("pass", "measured+attester-reported"), (True, False, False): ("fail", "runtime"), (True, False, True): ("pass", "measured+attester-reported"),
           (False, False, False): ("fail", "measured"), (False, False, True): ("fail", "measured")}
    word = ("tgos-posture:v3;lockdown=integrity;lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm;sig_enforce=Y;kexec_load_disabled=1;"
            "iommus=1;groups=DMA:6;no_group=none;kernel=1;mem_encrypt=0;identity=none;guard=on")
    checked = 3, "PASS firmware event data: 30 events' data fit their digests\nNOTE freshness: not checked (--nonce-unknown)"

    def start(self, extra="", wait=True, sb="on", **env):
        super().start(extra, wait, sb, **env)
        self.usb, self.sb, self.net = 4 if "usb-hub" in extra else 0, sb, env.get("LAB_NET", "")
        if hasattr(self.disks, "started"):
            self.disks.started(sb)
        base = re.search(r"-rtc base=(\S+)", extra)
        self.clock = calendar.timegm(time.strptime(base[1], "%Y-%m-%dT%H:%M:%S")) if base else time.time()
        self.year = base[1][:4] if base else "2026"

    def up(self, limit=600):
        return ""

    def picture(self, name):
        self.asked.append(("picture", name))

    at_the_menu, starts_by_itself = False, False

    def type(self, keys):
        self.at_the_menu = keys != "\r" and not self.starts_by_itself

    def console(self, most=150, repeats=False):
        menu = "[ OK ] Reached target reboot.target\nGRUB version 2.12" + ("\n[ OK ] Reached target basic.target" if self.starts_by_itself else "")
        return super().console(most, repeats) or (menu if any("menu_show_once_timeout=60" in x[1] for x in self.asked if x[0] == "ssh") else "")

    def click(self, x, y):
        self.crashes.click()

    updates_its_boot_loader = True

    def restart(self):
        if self.crashes.ended != "shutdown":
            self.next = self.now                                                 # only a shutdown writes a loaded update into the menu
        self.crashes.begin()
        if self.updates_its_boot_loader:
            self.older_grub = self.old_menu = False
        self.modules.loaded, self.modules.now = set(), dict(self.modules.sysctl) if self.modules.sysctl_works else {}
        self.last, self.now = (self.now, self.next) if self.next not in (self.now, "hang", "no-driver") else (self.last, self.now)
        self.next = self.now
        if self.updates_its_boot_loader and self.now != "before":
            self.grub = "b"                                                       # and an older version leaves it there
        self.runs_in, self.mode = self.mode, "protected"                          # General is a choice for one start
        self.judged_in_this_start = False
        if hasattr(self.disks, "restarted"):
            self.disks.restarted()

    def another_start(self, old, limit=360):
        self.restart()

    def restart_and_watch(self, seconds):
        assert seconds >= 300                                                     # a start that waits needs 90 s, and a good one with a slow disk is no failure
        self.restart()
        said = self.disks.watched() if hasattr(self.disks, "watched") else "login after 20 s; waited for: no device"
        if ", at start" in said:                                                  # after a few starts the version before is chosen
            self.last, self.now = self.now, self.last
            self.next = self.now
        return said

    def restart_and_look(self, old, how=""):
        if how:
            self.said = self.ssh(how)[1]
        self.lines, self.switched = "2" if self.switched else "1", False         # ostree's own unit stops only when an update is loaded
        self.restart()
        return 9.0, self.wrong

    def off(self):
        self.restart()                                                            # an ordinary shutdown writes a loaded update into the menu

    def until_login(self, *a, choose_at=None, **kw):
        self.removed, self.had_service, self.service = self.at_the_shutdown and self.removes_it, self.service, True
        if self.removed:
            self.next = self.now
        stops = 4 if self.next == "hang" else 0
        self.hung = self.hung or bool(stops)
        self.restart()
        return ["stopped"] * stops + ["login"] if choose_at is None else ["stopped"] * choose_at + ["second entry chosen", "login"]

    ends = "system"

    def start_ends_in(self, limit=420):
        self.again_now = not getattr(self, "again_now", False)
        return "restarted" if self.again_now and self.ends == "system" and not self.r.good else self.ends

    def revert(self, snapshot):
        self.asked.append(("revert", snapshot))
        self.now = self.next = self.last = "older"

    def running(self):
        return False

    def qmp(self, command, **arguments):
        self.asked.append((command, arguments))
        self.awake = self.awake or command in ("send-key", "set_link")
        if isinstance(self.disks, (DeadScreen, TwoKeyboards, Told, Startup)):
            self.disks.qmp(command, **arguments)
        if hasattr(self.disks, "key") and command == "send-key":
            self.disks.key(arguments["keys"][0]["data"])
        if command == "system_reset" and self.crashes.ended == "shutdown":
            self.crashes.ended = "reset"
        if command == "device_add":
            self.devices.append("0000:09:00.0")
        if command == "device_del" and arguments == {"id": "hub"}:
            self.usb = 0
        return {}

    def serve(self, name, address=""):
        self.served = name
        return IMAGES[name]


def without_a_vm(tmp_path, monkeypatch):
    """What a case asks of the lab's own machine: images have sizes, the lab's TPM CA has its files, and the tools write theirs."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    layers = json.dumps({"layers": [{"size": 5}, {"size": 1 << 30}, {"size": 34}]})

    def run(*a, **kw):
        if a[0] == "qemu-img":
            Path(a[5]).write_text("")
        if a[:3] == ("python3", "-I", REPO / "tools/evidence-files.py"):
            Path(a[-1]).mkdir()
        return subprocess.CompletedProcess(a, 0, layers)
    monkeypatch.setattr(ec, "run", run)
    monkeypatch.setattr(ec, "compiled", lambda name: b"a program")
    monkeypatch.setattr(ec, "OUT", tmp_path / "evidence")                       # or a picture of a stand-in lies among the pictures of real runs
    (tmp_path / "ca/state").mkdir(parents=True)
    for pem in ("swtpm-localca-rootca-cert.pem", "issuercert.pem"):
        (tmp_path / "ca/state" / pem).write_text("")
    monkeypatch.setenv("LAB_CA", str(tmp_path / "ca"))


class SilentChip:
    """KI-535: GRUB's choice for one start, and a chip that answers, is missing, or refuses once its program was ended. A Protected Gaming Mode start that cannot be measured says so, chooses General mode and restarts."""
    FAULTS = "loops", "goes_back", "tells_nothing", "goes_on", "met", "keeps_general", "no_words", "no_restart", "starts_the_system", "names_boot", "keeps_the_update", "counts", "forgets", "no_reason", "silent_tries", "one_silent_try", "waits", "has_a_chip", "slow", "gives_up", "ignores_the_choice", \
        "never_tried", "always_refused", "ostree_last", "over_the_choice", "waits_for_the_count", "same_menu"

    def __init__(self, v, monkeypatch, **change):
        assert set(change) <= set(self.FAULTS)
        self.v, self.faults, self.chosen, self.said, self.chip, self.on, self.ends, self.dead, self.ended = v, change, "", "", True, True, False, False, False
        self.menu, self.loaded = "", False                                         # MENU: another one than bootupd's of now. LOADED: an update was written while the chip answered
        self.typed = False                                                         # a disk's password is typed at each start, a minute after it began
        self.mode, self.noted = "protected", v.now != "before"                      # NOTED: the last Protected Gaming Mode start was recorded, so one that is not is tried again
        (v.dir / "run").mkdir()
        (v.dir / "run/swtpm.pid").write_text("4711")
        monkeypatch.setattr(ec.os, "kill", self.kill)
        for name in ("start", "restart", "running", "console"):
            monkeypatch.setattr(v, name, getattr(self, name))
        monkeypatch.setattr(v, "console_length", lambda: 1)
        monkeypatch.setattr(v, "off", self.off)
        monkeypatch.setattr(v, "screen", lambda: (1, 1, b"\0\0\0"))

    def has(self, fault):
        return self.faults.get(fault, False)

    def running(self):
        return self.on

    def console(self, most=150, repeats=False):
        return self.said if self.shown_all() else self.said[:self.said.rindex("BdsDxe:")]

    def shown_all(self):
        """SLOW: the second start comes 240 s after the first."""
        return not self.has("slow") or self.said.count("BdsDxe:") < 2 or ec.time.time() - self.since > 240

    def start(self, extra="", wait=True, sb="on", tpm="on", **env):
        self.on, self.chip, self.ends = True, tpm == "on", "reboot=shutdown" in extra
        assert self.chip or "sig=TPM2" in extra                                   # the firmware names one
        self.begin()

    def restart(self):
        self.said = ""
        self.begin()

    def off(self):
        self.said, self.loaded = "", self.v.next != self.v.now

    def counted(self):
        """The chip stopped with the update. The end of GRUB's count goes over the choice in a menu of grub2-mkconfig, and an old menu doesn't count. An update with the start files of the version before is one whose start was recorded."""
        count, other, again = "TGOS tries this version again.", "TGOS goes back to the version that worked before.", "TGOS tries one more time."
        general, no_chip = "TGOS starts in General mode instead.", "The BIOS says this PC has a security chip (TPM), but it isn't answering."
        same = self.v.next == "good"
        starts = [again, general] if same else [count, count, count, other, again, general] if self.menu == "mkconfig" else [count, general]
        endless = self.has("over_the_choice") and self.menu == "mkconfig" or self.has("waits_for_the_count") and self.menu != "mkconfig"
        starts = [*starts, *starts[-1:] * 20] if self.has("over_the_choice") else starts[:1] * 20 if endless else starts
        self.said = "".join(f"\nBooting `TGOS'\n{no_chip} {x}\n" for x in starts) + "\nBooting `TGOS'\n"
        self.loaded, self.mode, self.chosen = False, "protected" if endless else "general", "tgos-general-0"
        if same or self.menu != "mkconfig":
            self.v.last, self.v.now = self.v.now, self.v.next
        self.v.next = self.v.now

    def begin(self):
        self.since = ec.time.time()
        if self.loaded and not self.chip:
            self.counted()
            return
        for _ in range(8):
            self.mode, self.chosen = ("general" if self.chosen else "protected"), ""
            self.said += "BdsDxe: starting Boot0001\nBooting `TGOS'\n]3008;type=boot\n"
            if self.mode == "general" or self.chip or self.has("goes_on"):
                self.noted = self.noted or self.chip and not self.ends and self.mode == "protected" and self.v.now != "before"
                break
            self.not_measured("The BIOS says this PC has a security chip (TPM), but it isn't answering")
        if self.has("counts") and self.v.now == "older" and self.v.last == "before" and not self.chip:                # the count ended in the old version, which cannot help itself
            self.mode = "protected"
        if self.dead:                                                             # each start of the update ends, and GRUB goes back; KEEPS_THE_UPDATE: its General mode is chosen at once
            tried = ("TGOS tries this version again. If that doesn't help, it goes back by itself.", "TGOS goes back to the version that worked before.")
            self.said, self.dead = "".join(f"\n]3008;type=boot\nBooting `TGOS'\n{'' if self.has('silent_tries') or n > 3 or self.has('one_silent_try') and n == 1 else tried[n == 3]}\n" for n in range(2 if self.has("keeps_the_update") else 5)), False
            self.mode = "general" if self.has("keeps_the_update") else "protected"
            self.v.now = "no-driver" if self.has("keeps_the_update") else self.v.now
        if self.mode == "general" and self.v.now == "no-driver" and self.has("never_tried"):
            self.chosen = "tgos-general-0"
        if self.mode == "general" and self.v.now != "before" and (not self.chip and not self.has("goes_back") or self.has("keeps_general")):       # an older version does not stay there
            self.chosen = "tgos-general-0"

    def not_measured(self, why):
        if self.noted and not self.has("gives_up"):
            self.noted = self.has("always_refused")
            self.said += "" if self.has("no_words") else f"{why}. TGOS tries one more time.\n"
            return
        if not self.has("no_words"):
            self.said += f"{why}. Protected Gaming Mode needs it, so TGOS starts in General mode instead.\n"
        self.chosen = "" if self.has("loops") else "tgos-general-0"

    def kill(self, pid, signal):
        assert (pid, signal, self.ends) == (4711, 9, True)
        self.ended = True
        self.not_measured("This PC's security chip (TPM) didn't record this start")
        self.on = self.has("no_restart")
        self.said += "Reached target initrd-switch-root.target - Switch Root.\n" if self.has("starts_the_system") else ""

    def ssh(self, command):
        if command in ("sudo systemctl reboot", "sudo tgos mode protected --reboot"):
            self.chosen = "" if "protected" in command and not self.has("ignores_the_choice") else self.chosen
            update = self.v.next == "no-driver"
            self.dead = update and not self.chosen
            self.v.now = "older" if self.dead else self.v.now
            Dry.restart(self.v)                                                   # a loaded update runs next
            if update and self.chosen:
                self.v.last, self.v.now, self.v.next = self.v.now, "no-driver", "no-driver"
            self.restart()
            return 0, ""
        if "00_header|boot_counter|custom.cfg" in command:
            return 0, {"mkconfig": "/etc/grub.d/00_header boot_counter custom.cfg", "old": "custom.cfg"}.get(self.menu, "boot_counter custom.cfg")
        if "grub2-mkconfig -o" in command or "Check if boot_counter" in command:
            self.menu = "" if self.has("same_menu") else "mkconfig" if "mkconfig" in command else "old"
            return 0, ""
        if command == "true":
            return (0 if (self.mode == "general" or self.chip or self.has("goes_on")) and self.shown_all() else 255), ""
        if command.startswith("cat /proc/cmdline"):
            return 0, f"quiet ostree=/ostree/boot.1/default/{'c' * 64}/0 tgos.mode={self.mode}"
        if command == "lsblk -no FSTYPE":
            return 0, "crypto_LUKS"
        if command == "sudo tgos mode general":
            self.chosen = "tgos-general-0"
            return 0, ""
        if command == "systemd-analyze":
            return 0, "Startup finished in 1.591s (kernel) + {}s (initrd) + 27.080s (userspace) = {}s".format(*("1min 31.631", "2min 0.302") if self.has("waits") else ("54.269", "1min 22.940") if self.typed else ("11.631", "40.302"))
        if command.startswith("ls /sys/class/tpmrm"):
            return 0, "tpmrm0" if self.chip or self.has("has_a_chip") else ""
        if command == "grep ^OSTREE_VERSION= /usr/lib/os-release; sudo tgos mode general":
            self.chosen = "tgos-general-0"
            return 0, "OSTREE_VERSION='45.1-tgos.0.1.10'"
        if command.endswith("| grep ^tgos_start_measured="):
            return 0, "" if self.has("forgets") else "tgos_start_measured=" + ("c" * 64 if self.mode == "protected" else "silent")
        if command.endswith("| sed -n s/^tgos_start_measured=//p"):
            return 0, "refused" if self.ended else "silent"
        if "sudo grub2-editenv - list" in command:
            return 0, f"next_entry={self.chosen}" if self.chosen else "" if "grep -v" in command else "boot_success=1"
        if command == "sudo tgos mode status" and self.chip:
            return 0, "Next boot: protected (default)" + ("" if self.has("no_reason") else " - The security chip (TPM) didn't record the last start in Protected Gaming Mode. If that happens again, the PC says so")
        if command == "sudo tgos mode status":
            return 0, "Next boot: general" + ("" if self.has("tells_nothing") else " - The BIOS says this PC has a security chip (TPM), but it isn't answering. Protected Gaming Mode needs it")
        if "/boot/loader/entries/*.conf /etc/fstab" in command:
            return 0, "options " + ("root=UUID=1 ostree=/x rw" if self.has("ostree_last") else "ostree=/x root=UUID=1 rw") + (" boot=UUID=2" if self.has("names_boot") else "") + "\nUUID=2 /boot auto ro 0 0\n0"
        if command == "sudo tgos status":
            return (3, "MET") if self.chip and self.mode == "protected" or self.has("met") else (1, "The firmware names a TPM 2.0 that gives no answer.")
        return None


@pytest.mark.parametrize("name", ["a-new-installation-without-an-answer-from-the-chip", "a-new-encrypted-installation-without-an-answer-from-the-chip"])
@pytest.mark.parametrize("fault, says", [(None, None), ("loops", "the first start: the PC comes to rest at start 8 (2)"), ("keeps_general", "nothing is chosen for the next start anymore"), ("names_boot", "the installer's own boot menu"),
                                         ("ostree_last", "the installer's own boot menu"), ("goes_back", "the next start is General mode again"), ("slow", "the first start: it takes 24"), ("waits", "the next start: the General start waits for the chip for 10 s only")])
def test_the_lab_sees_an_installation_that_does_not_cope_with_a_silent_chip(name, fault, says, tmp_path, monkeypatch):
    """The installer runs without an answer of the chip too. An encrypted disk gets its password at each start, once."""
    without_a_vm(tmp_path, monkeypatch)
    v, now, typed = Dry(tmp_path), [time.time()], []
    monkeypatch.setattr(ec.time, "time", lambda: now[0])
    monkeypatch.setattr(ec.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    v.disks = SilentChip(v, monkeypatch, **({fault: True} if fault else {}))
    v.disks.noted, v.disks.typed = False, "encrypted" in name
    v.install = lambda what, partitions, extra="", works=True, **env: typed.append((env["tpm"], "sig=TPM2" in extra, "--encrypted" in partitions))
    v.hand = lambda *words: typed.append("".join(words[1::2]))
    for method in set(vars(ec.Edge)) - set(dir(ic.Pc)):                              # what an installation's PC doesn't have
        monkeypatch.delattr(ec.Edge, method)
    ic.CASES[name][0](v)
    v.r.file.flush()
    said, encrypted = (tmp_path / "case.txt").read_text(), "encrypted" in name
    assert typed[0] == ("off", True, encrypted)
    if says:
        assert any(says in line for line in said.splitlines() if "FAILED" in line), said
    else:
        assert "FAILED" not in said and typed[1:] == ["laborantret"] * (5 if encrypted else 0), said


class Players:
    """The clean PC, its other PC and the game server of the example (examples/player-session). LETS: who gets in, or stays, although they should not."""

    def __init__(self, v, monkeypatch, *lets):
        self.v, self.lets, self.log, self.playing, self.door, self.other = v, lets, "", False, True, OtherPc(self)
        monkeypatch.setattr(ec, "Game", lambda v, key: self)

    def files(self):
        return b"a tar archive"

    def said(self):
        return self.log

    def ends(self, why):
        if self.playing and why.split(" ")[0] not in self.lets:
            self.log, self.playing = self.log + f"2 helped: ended: {why}\n", False

    def says(self, words, limit, times=1):
        """Some of the limit goes by."""
        if self.playing:
            self.log += "2 helped: the PC has proved itself\n"
        if self.playing and not self.door:
            self.ends("no answer within 240 s")
        return self.log.count(words) >= times

    def restarted(self):
        self.ends("the PC that answers was restarted or slept while the player stayed connected")

    def end(self):
        assert not self.playing or self.lets, "the case ends before the game does"

    def ssh(self, command):
        if "lab-helper/d" in command:
            self.door = False
        if "player.py" not in command:
            return None
        if "--account helper" in command and "same" not in self.lets:
            self.ends("the same PC has proved itself for another account")
        return 0, "the server lets us play\nplayed 5 moves"


class OtherPc:
    def __init__(self, players):
        self.players = players

    def ssh(self, command):
        if " attest --verifier " in command:
            return 1, json.dumps({"result": {"attestation_key": {"proof": "certified"}, "verdicts": {"eac_linux_v2_platform_requirements": {"failing": ["K-2"]}}}})
        if "player.py" not in command:
            return None
        account = re.search(r"--account (\w+)", command)[1]
        if account == "helped":
            self.players.playing = True
            return 0, ""
        if account in self.players.lets:
            return 0, "the server lets us play\nplayed 5 moves"
        why = {"alone": "the platform requirements are not_met", "borrowed": "the proof was made for another connection, account or question"}[account]
        return 1, f"the server ended the game after 0 moves: {why}"


@pytest.mark.parametrize("lets, said", [
    ("alone", "the other PC does not play with its own"), ("borrowed", "nor with one that the clean PC made for a connection of its own"),
    ("same", "one PC, one account"), ("the", "the clean PC was restarted, and the other PC's game has ended"), ("no", "the clean PC answers no more")])
def test_a_server_that_lets_the_wrong_one_play_fails_the_case_of_the_clean_pc(lets, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Players(v, monkeypatch, lets)
    ec.CASES["a-clean-pc-answers-for-another"][0](v)
    v.r.file.flush()
    assert any(said in line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED"))


# --- several things at once: the PCs of the five cases of evidence/together ---------------------------------------------------------------

def program_in(command):
    """Who runs a program of their own in this command (ec.program_of), and its text."""
    found = re.search(r"sudo -u (\S+) env \S+ -u \S+ systemd-run --user .*?'echo (\S+) \| base64 -d \| bash'", command)
    return (found[1], base64.b64decode(found[2]).decode()) if found else ("", "")


def failures(v, name):
    """What the case NAME finds wrong with this PC, and how it ended if that was early."""
    early = []
    try:
        ec.CASES[name][0](v)
    except ec.Failed as exc:
        early = [f"ended early: {exc}"]
    v.r.file.flush()
    return [line for line in (v.dir / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED: ")] + early


class Twice:
    """A PC with ostree's list of installations, the choice in the boot menu and the question of going back. Two installations of one version have one commit."""
    OLDER, GOOD, WITH_PACKAGE, AS_INSTALLED = "a" * 64, "b" * 64, "c" * 64, "d" * 64
    CHANGED = "The versions in the boot menu changed since the question (an update?). Nothing changed. Run it again."

    def __init__(self, v, **change):
        self.v, self.menu, self.loaded, self.once, self.skips = v, [self.OLDER + ".0", self.AS_INSTALLED + ".0"], None, None, False
        self.runs, self.pinned = self.menu[0], set()
        self.no_parameter = self.no_choice = self.no_package = self.silent = self.takes_the_old_yes = self.drops_it = self.takes_the_first = self.other_starts = self.comes_again = self.half = False
        self.goes_by_the_commit = self.stays = self.names_the_other = self.names_the_commit = self.other_words = self.no_update = self.unsaid = self.moved = False
        self.why = self.CHANGED
        self.__dict__.update(change)

    def restarted(self):
        if self.loaded:
            self.menu, self.loaded = [self.loaded, self.runs, *(x for x in self.menu if x in self.pinned and x != self.runs)], None
        self.runs, self.once = self.once or self.menu[0], None
        if self.other_starts and self.skips:
            self.runs = self.OLDER + ".1"

    def question(self):
        """Its words, and what root is asked for after a yes to it."""
        ones = [x for x in self.menu if x.startswith(self.OLDER)]
        keep = self.runs if self.runs.startswith(self.OLDER) else ones[-1 if self.names_the_other else 0]
        return self.GOOD[0] + "!" * (self.other_words and self.moved), keep[:64] if self.names_the_commit else keep, self.loaded or ""

    def ssh(self, command):
        if "kargs --append=lab.way=1" in command and not self.no_parameter:
            self.loaded = self.OLDER + ".1"
            self.pinned.add(self.AS_INSTALLED + ".0")                                 # tgos-keep-version
        if "ostree admin pin 1" in command:
            self.pinned = {self.menu[1]}
        if "start uupd.service" in command:
            if self.no_update and self.skips:
                return 0, "Job for uupd.service failed because the control process exited with error code.\nexit 1"
            self.loaded = self.loaded or (self.GOOD + ".0" if self.v.served == "good" and (self.comes_again or not self.skips) else None)
            return 0, "exit 0"
        if command == ec.LAST_ABOUT_AN_UPDATE:
            return 0, "" if self.unsaid else "ghcr.io/x names version 2 now, which was left with `ujust tgos-updates back` on 2026-12-24. It was not loaded: the next version that is published is loaded as usual."
        if "sudo python3 -I - 2" in command and not self.no_choice:
            self.once = self.menu[2]
        if "ostree admin set-default" in command and not self.stays:
            self.moved = True
            for place in re.findall(r"set-default (\d)", command):
                self.menu.insert(0, self.menu.pop(int(place)))
        if "rpm-ostree install cowsay" in command and not self.no_package:
            self.loaded = self.WITH_PACKAGE + ".0"
        if command.startswith("sudo ostree admin status --json"):
            return 0, "\n".join([self.loaded] * bool(self.loaded) + self.menu)
        if command == "rpm-ostree status --json":
            images = {self.OLDER: IMAGES["older"], self.GOOD: IMAGES["good"], self.WITH_PACKAGE: IMAGES["good"], self.AS_INSTALLED: "sha256:" + "f" * 64}
            return 0, json.dumps({"deployments": [{"version": "45-tgos.0.1.9", "container-image-reference-digest": images[x[:64]], "booted": x == self.runs and n >= bool(self.loaded), "staged": n < bool(self.loaded)}
                                                  for n, x in enumerate([self.loaded] * bool(self.loaded) + self.menu)]})
        if command.startswith("sudo readlink -f /sysroot"):
            return 0, f"{self.runs}\n{'as-installed' if self.runs == self.OLDER + '.0' else 'lab.way=1'}"
        if "failed-updates.json" in command:
            return 0, f"skips the newer version: {self.skips}"
        if command == f"{ec.PROGRAM} status --json":
            digest, checksum, drop = self.question()
            return 0, json.dumps({"back": {"possible": True, "digest": digest, "checksum": checksum, "drop_checksum": drop, "missing": "package cowsay" if drop and not self.silent else ""}})
        if "back-now" in command:
            asked, now = tuple((command.split()[3:] + [""])[:3]), self.question()
            if self.goes_by_the_commit:
                asked, now = tuple(x[:64] for x in asked), tuple(x[:64] for x in now)
            if asked != now and not self.takes_the_old_yes:
                self.loaded, self.skips = None if self.drops_it else self.loaded, self.half
                return 1, self.why
            first = next(x for x in self.menu if x.startswith(self.OLDER)) if self.takes_the_first or not self.runs.startswith(self.OLDER) else self.runs
            self.menu, self.loaded, self.skips = [first, *(x for x in self.menu if x != first)], None, True
            return 0, "Done."
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"takes_the_first": True}, "puts the installation that runs first"),                         # 0.1.10
    ({"goes_by_the_commit": True}, "the yes to that question starts neither"), ({"stays": True}, "have changed places while the question is on the screen"),
    ({"takes_the_old_yes": True}, "the yes to that question starts neither"), ({"drops_it": True}, "the yes to that question changes neither"), ({"half": True}, "the yes to that question starts neither"),
    ({"why": "An update is being loaded right now."}, "the yes to that question starts neither"), ({"silent": True}, "the next question names the package"),
    ({"other_starts": True}, "exactly that one starts"), ({"comes_again": True}, 'the update "good" is not loaded'), ({"no_update": True}, "the daily update ran to its end"), ({"unsaid": True}, "because it was left, and TGOS says so"),
    ({"names_the_other": True}, "the question is about the one of the two that comes first"), ({"names_the_commit": True}, "the question is about the one of the two that comes first"), ({"other_words": True}, "they are back in their places, and the question is the same"),
    ({"no_parameter": True}, "one version is there twice"), ({"no_choice": True}, "the older version as it was installed runs"), ({"no_package": True}, "a package is loaded while the question is on the screen")])
def test_the_lab_sees_which_of_two_installations_a_yes_is_for(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Twice(v, **change)
    bad = failures(v, "two-installations-of-one-version")
    assert not bad if says is None else says in bad[0], bad


class Restored:
    """A PC whose disk is replaced by a copy, while the address of its updates goes back too. `disk` is what a copy holds; what runs, the journal and the message at the login are of this start.
    WRONG names what is wrong with it: a word for a moment and, after a colon, for the thing."""
    NUMBERS = {"older": "0.1.10", "good": "0.1.11", "clash": "0.1.15", "as installed": "0.1.10"}
    LEFT_OUT = "registry.tgos.lab:5000/tgos:edge-cases names version 45.20261221-tgos.{} (registry.tgos.lab:5000/tgos:edge-cases, sha256:111111111111) now, which {}. It was not loaded: "
    AN_OLDER_ONE = "an older version does not come by itself, also with a good signature, and the next newer version is loaded as usual. If the version that runs was taken back, TGOS's page for releases says so."

    def __init__(self, v, monkeypatch, wrong=""):
        self.v, self.wrong, self.on, self.copy, self.days, self.later = v, wrong, True, "the PC", 0, ""
        self.disk = {"menu": ["older", "as installed"], "loaded": "", "offered": [], "told": True, "file": "none", "last": "older"}
        self.copies, was = {"edge-base": json.dumps(self.disk)}, ec.run
        monkeypatch.setattr(ec, "run", lambda *a, **kw: self.qemu_img(*a[2:]) if a[:2] == ("qemu-img", "snapshot") else was(*a, **kw))
        v.off, v.cut = self.off, self.cut
        self.boot()

    def qemu_img(self, do, copy, disk):
        assert not self.on and disk == self.v.dir / "disk.qcow2", "QEMU has the disk open"
        if do == "-c":
            self.copies[copy] = json.dumps(self.disk)
        elif do == "-d":
            del self.copies[copy]
        elif self.wrong != f"stays the disk: {copy}":
            self.disk = json.loads(self.copies[copy])
        self.copy = copy if do == "-a" else self.copy
        if do == "-a" and self.wrong == f"another file: {copy}":
            self.disk["file"] = "after"
        if do == "-a" and self.wrong == f"another menu: {copy}":
            self.disk["menu"].insert(1, "good" if copy == "edge-base" else "as installed")

    def off(self):
        """The shutdown writes a loaded version into the boot menu."""
        if self.disk["loaded"]:
            self.disk |= {"menu": [self.disk["loaded"], self.runs], "loaded": ""}
        self.on = False

    def cut(self):
        self.on = False

    def boot(self):
        self.on, self.said, self.later, self.runs = True, "", "", self.disk["menu"][0]
        last, self.disk["last"] = self.disk["last"], self.runs
        self.days += 1
        if (self.wrong, self.copy, self.runs) in (("does not start", "the PC", "good"), ("goes back by itself", "lab-backup", "good"), ("the next one does not start", "lab-backup", "clash")) and self.starts(self.runs) > (self.wrong == "goes back by itself") * 2:
            self.disk["menu"].reverse()
            self.runs = self.disk["menu"][0]
        if self.wrong == "does not stay" and self.runs == "clash" and self.starts("clash") > 1:
            self.disk["menu"].reverse()
            self.runs = self.disk["menu"][0]
        old, now = self.NUMBERS[last], self.NUMBERS[self.runs]
        self.notice = f"updated {old} {now}" if last != self.runs else f"none {now}"
        if self.disk["offered"] and not self.disk["told"] and last == self.runs:
            self.notice, self.disk["told"] = f"{'went_back' if self.wrong == 'told of a failure' else 'older_offered'} {'0.1.9' if self.wrong == 'told of another number' else self.NUMBERS['older']} {now}", True

    def starts(self, name):
        self.seen = {**getattr(self, "seen", {}), (self.copy, name): getattr(self, "seen", {}).get((self.copy, name), 0) + 1}
        return self.seen[self.copy, name]

    def restarted(self):
        self.off()
        self.boot()

    def started(self, sb):
        self.boot()

    def update(self):
        """The daily update asks what the address names. In the words of tgos-failed-updates, which are there (`later`) once its work after the update has ended."""
        at, wrong, names = {"edge-base": "the first copy", "lab-backup": "the second copy"}.get(self.copy, self.copy), self.wrong, self.v.served
        if self.v.net and wrong != "is not cut off":
            if wrong == "without the internet: forgets":
                self.disk["offered"] = ["older"]
            if wrong == "without the internet: speaks":
                self.later = self.LEFT_OUT.format("0.1.10", "failed its start-up health check on this PC on 2026-12-24 and was taken back by greenboot")
            return "exit 0" if wrong == "without the internet: ends well" else "Job for uupd.service failed because the control process exited with error code.\nexit 1"
        if wrong == f"{at}: ends with an error":
            return "Job for uupd.service failed because the control process exited with error code.\nexit 1"
        if wrong == f"{at}: brings the newer one" and names == "older" or wrong == "brings more" and names == self.runs == "clash":
            self.disk["loaded"] = "good"
        elif self.NUMBERS[names] < self.NUMBERS[self.runs]:
            self.disk |= {"offered": [names], "told": wrong == "is not told"}
            self.later = self.LEFT_OUT.format(self.NUMBERS[names], f"is older than the running version, 45.20261221-tgos.{self.NUMBERS[self.runs]}") + self.AN_OLDER_ONE
            if wrong == "loads the older one":
                self.disk["loaded"] = names
        elif names != self.runs and wrong != f"does not come: {names}":
            self.disk |= {"loaded": names, "offered": self.disk["offered"] if wrong == "keeps the list" else []}
        if wrong == f"{at}: speaks":
            self.later = self.LEFT_OUT.format("0.1.11", "was left with `ujust tgos-updates back` on 2026-12-24")
        return "exit 0"

    def status(self):
        """What `tgos-failed-updates status --json` says."""
        why = "failed its start-up checks here on 2026-12-24" if self.wrong == "the page speaks of a failure" else f"older than {self.NUMBERS[self.runs]}, which ran here when an update offered it on 2026-12-24"
        skipped = [f"{'0.1.9' if self.wrong == 'the page gives another number' else self.NUMBERS[n]} (111111111111), {why}" for n in self.disk["offered"]]
        if skipped and self.wrong == "the page names another one" or self.wrong == "the first copy: has a list" and self.copy == "edge-base":
            skipped.append("0.1.11 (222222222222), failed its start-up checks here on 2026-12-24")
        other = next((n for n in self.disk["menu"] if n != self.runs), self.runs)
        return {"skipped_list": "unreadable" if self.wrong == "the list cannot be read" else "read", "skipped": skipped,
                "back": {"possible": self.wrong != "no way back", "leave": "0.1.15" if self.wrong == "leaves another one" else self.NUMBERS[self.runs], "keep": "0.1.9" if self.wrong == "another way back" else self.NUMBERS[other]}}

    def ssh(self, command):
        if not self.on:
            return 255, ""
        if "systemctl show -P ActiveState uupd.service" in command or "systemctl stop uupd.service" in command:
            said, self.said = self.update() if "start uupd.service" in command else "", self.later
            return 0, said
        if "start uupd.service" in command:
            return 0, self.update()
        if command == "rpm-ostree status --json":
            entries = [self.disk["loaded"]] * bool(self.disk["loaded"]) + self.disk["menu"]
            return 0, json.dumps({"deployments": [{"version": "45.20261221-tgos." + self.NUMBERS[x], "container-image-reference-digest": IMAGES.get(x, "sha256:" + "f" * 64),
                                                   "staged": (loaded := n < bool(self.disk["loaded"])), "booted": x == self.runs and not loaded and x not in entries[bool(self.disk["loaded"]):n]} for n, x in enumerate(entries)]})
        if written := re.match(r"echo (\w+) >~/lab-backup", command):
            self.disk["file"] = self.disk["file"] if self.wrong == f"cannot write: {written[1]}" else written[1]
        if "cat ~/lab-backup" in command:
            return 0, self.disk["file"]
        if "/dev/tcp/registry.tgos.lab/5000" in command:
            return 0, "no way" if self.v.net and self.wrong != "is not cut off" or self.wrong == "is never connected" else "reached"
        if command == f"{ec.PROGRAM} status --json":
            return 0, json.dumps(self.status())
        if command == ec.LAST_ABOUT_AN_UPDATE:
            for change, words in (("says it failed", ("is older than", "failed here, and is older than")), ("says it was left", ("is older than", "was left, and is older than")), ("does not say taken back", (" If the version that runs was taken back", "")),
                                  ("loaded it first", ("It was not loaded", "It was removed again")), ("names another number", ("tgos.0.1.10 (", "tgos.0.1.9 (")), ("compares with another", ("tgos.0.1.11.", "tgos.0.1.12.")), ("gives no reason", ("is older than the running version, ", "is skipped, "))):
                if self.wrong == change:
                    return 0, self.said.replace(*words)
            return 0, self.said
        if command.startswith("sudo ostree admin status; "):
            lines = [f"{'*' if n == self.disk['menu'].index(self.runs) else ' '} default {IMAGES.get(x, 'sha256:' + 'f' * 64)[7:]}.0" for n, x in enumerate(self.disk["menu"])]
            start = f"{self.days:08x}-0000-4000-8000-000000000000"
            return 0, "\n".join((*(lines if self.wrong != "ostree says nothing" else ["error: Permission denied"]), str(self.disk["offered"]), "boot_success=0" if self.wrong != "GRUB says nothing" else "error", start if self.wrong != "no start has a name" else ""))
        if "/run/tgos/update-notice.json" in command:
            return 0, self.notice
        if command == "sudo tgos status" and self.wrong == ("not healthy without the internet" if self.v.net else "not healthy at the end"):
            return 1, "EAC Linux v2 platform requirements: NOT_MET"
        return None


@pytest.mark.parametrize("wrong, says", [
    ("", None), ("is never connected", "the place where updates come from: no way"), ("cannot write: before", "this is before the copy"), ("does not come: good", 'the update "good" is loaded'), ("does not start", "the newer version (boot menu"), ("cannot write: after", "this is after the copy"),
    ("stays the disk: edge-base", "the disk is the copy from before it came"), ("another file: edge-base", "neither the file nor the newer version"), ("another menu: edge-base", "neither the file nor the newer version"),
    ("the first copy: ends with an error", "the daily update ran to its end"), ("the first copy: brings the newer one", "no update brings the version that was taken back"), ("the first copy: speaks", "no update brings the version that was taken back"),
    ("the first copy: has a list", "no update brings the version that was taken back"), ("the list cannot be read", "TGOS does not say what updates do"), ("stays the disk: lab-backup", "the PC starts the version that was taken back"), ("another file: lab-backup", "it is that disk"), ("another menu: lab-backup", "it is that disk"),
    ("is not cut off", "without the internet the place where updates come from: reached"), ("without the internet: ends well", "tries, and cannot"), ("ostree says nothing", "GRUB's memory can be read"), ("GRUB says nothing", "GRUB's memory can be read"), ("no start has a name", "GRUB's memory can be read"),
    ("without the internet: forgets", "that try changes none of them"), ("without the internet: speaks", "speak of a withdrawal or a failure"), ("not healthy without the internet", "tgos status: exit 1"),
    ("the second copy: ends with an error", "the daily update ran to its end"), ("loads the older one", 'the update "older" is not loaded'), ("the second copy: brings the newer one", "brings neither the older version nor anything else"),
    *((w, "TGOS says why") for w in ("says it failed", "says it was left", "does not say taken back", "loaded it first", "names another number", "compares with another", "gives no reason")),
    ("the page speaks of a failure", "the page Updates says the same"), ("the page names another one", "the page Updates says the same"), ("the page gives another number", "the page Updates says the same"), ("no way back", "offers the way back"), ("another way back", "offers the way back"), ("leaves another one", "offers the way back"),
    ("goes back by itself", "the next start: still that version"), ("is not told", "the person is told at the login"), ("told of a failure", "the person is told at the login"), ("told of another number", "the person is told at the login"), ("does not come: clash", 'the update "clash" is loaded'), ("keeps the list", "no version is skipped anymore"),
    ("the next one does not start", "the next version (boot menu"), ("brings more", "the update after that brings nothing more"), ("does not stay", "it stays"), ("not healthy at the end", "tgos status: exit 1")])
def test_the_lab_sees_what_a_restored_disk_does_after_a_withdrawal(wrong, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Restored(v, monkeypatch, wrong)
    bad = failures(v, "a-restored-backup-is-older-than-the-withdrawal")
    assert not bad if says is None else says in bad[0], bad
    assert set(v.disks.copies) == {"edge-base"}, "a copy stays in the disk's file"


def test_a_case_that_ends_between_the_copy_and_the_restored_disk_leaves_no_copy(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Restored(v, monkeypatch)
    v.serve = lambda name, address="": (_ for _ in ()).throw(ec.Failed("the registry is gone")) if name == "older" else Dry.serve(v, name)
    bad = failures(v, "a-restored-backup-is-older-than-the-withdrawal")
    assert bad == ["ended early: the registry is gone"] and set(v.disks.copies) == {"edge-base"} and "--- the console since the last restart" in (tmp_path / "case.txt").read_text()


class OwnPackages:
    """A PC with packages of its own, on which the image's real tgos-failed-updates and notice.py run. Its rpm-ostree, ostree and registry are test_ask_first.py's; what a restart does is here. `after` is told that the PC
    shuts down and that rpm-ostree's service is gone where SERVICE_GONE. A start is counted from 1; a number in a change is the start, or the added package, from which on something is wrong. WORDS: what TGOS says
    differently in its lines with the first of them."""
    NUMBERS = {"older": "0.1.10", "good": "0.1.11", "hang": "0.1.12"}

    def __init__(self, v, monkeypatch, **change):
        self.v, self.program, self.commits, self.adds, self.clock, self.at_work, self.journal = v, failed_updates(), 0, 0, 1000, False, [[]]
        self.service_gone = self.in_the_image = self.old_list = self.silent = self.names_all = self.names_on = self.lists_twice = self.forgets = self.never_asks = self.makes_it_anew = self.takes_it_away = False
        self.forgets_at_last = self.update_fails = self.never_again = self.gives_up = self.leaves_it = self.hangs_again = self.same_start = self.grows = self.goes_back = self.offers_it_too = False
        self.rpm_lacks = self.drops = self.no_add = self.unhealthy = 99
        self.tries, self.exit, self.rpm_says, self.lacks, self.loses, self.nothing_runs, self.words, self.notice = 4, 3, "", ("packages", 99), (99, ""), False, ("no such line", "", ""), lambda said: said
        self.__dict__.update(change)
        fu = self.program
        fu.STATE, fu.BEFORE, fu.LOCKED, fu.BOOT_ID = v.dir / "lib/failed-updates.json", v.dir / "run/tgos", v.dir / "run/ostree/staged-deployment-locked", v.dir / "boot_id"
        fu.BOOT_ID.write_text("6d1a7c58-0b7e-4f5e-9a35-2f1c0e8b9d41\n")
        fu.log = self.logs
        own = fu.own_changes
        if self.silent:
            fu.own_changes = lambda d, base: ""
        if self.names_all:
            fu.own_changes = lambda d, base: own(d, None)
        self.pc = Net([self.made("older", [])])
        self.pc.deps[0] |= {"booted": True, "staged": False}
        self.pc.lock_file, fu.run, fu.ask = fu.LOCKED, self.pc.run, self.pc.ask
        if self.old_list:
            fu.save([{"digest": "sha256:" + "e" * 64}])
        monkeypatch.setattr(v, "until_login", self.until_login)
        monkeypatch.setattr(v, "another_start", self.another_start)

    def logs(self, prio, msg):
        line, was, now = self.words
        self.journal[-1].append((self.clock, re.sub(was, now, msg) if line in msg else msg))

    def made(self, name, packages, **more):
        self.commits += 1
        checksum = f"{self.commits:064x}"
        return dep(f"45.20261221-tgos.{self.NUMBERS[name]}", IMAGES[name], staged=True, checksum=checksum) | {"id": f"default-{checksum}.0", "packages": list(packages), "requested-packages": list(packages)} | more

    def loads(self, new):
        self.pc.deps = [new, *(d for d in self.pc.deps if not d["staged"])]

    def upgrade(self, **more):
        """rpm-ostree goes on from what starts next, and takes its packages along."""
        first = self.pc.deps[0]
        if first["container-image-reference-digest"] != IMAGES[self.v.served]:
            self.loads(self.made(self.v.served, first["requested-packages"][:0 if len(self.journal) >= self.drops else None], **more))

    def updates(self):
        """The daily update, to its end: then the lab's version has the parameter with which it hangs."""
        fu, self.pc.names = self.program, (IMAGES[self.v.served], f"45.20261221-tgos.{self.NUMBERS[self.v.served]}")
        fu.main(["x", "before", "uupd"])
        if self.never_asks or fu.main(["x", "offered", "rpm-ostree"]) != 77:
            self.upgrade(hangs=self.v.served == "hang")
        elif self.makes_it_anew:
            self.loads(self.made("older", self.pc.deps[0]["requested-packages"]))
        elif self.takes_it_away:
            self.pc.deps = self.pc.deps[1:]
        elif self.grows:
            self.program.save([*self.program.load(), *self.program.load()])
        fu.main(["x", "after", "uupd"])

    def ends(self):
        """The updater, if it is still at work, and then the PC: ostree writes what is loaded into the boot menu, unless that is locked."""
        fu, pc = self.program, self.pc
        if self.at_work and not (self.leaves_it or self.hangs_again):
            if self.service_gone:
                pc.state, pc.service = "stopping", False
            fu.main(["x", "after", "uupd"])
            pc.state, pc.service = "running", True
            if self.names_on and len(self.journal) > 4:
                fu.log(4, "package hello: added on this PC and not in the running version, so it went with the update. Make it again (`sudo rpm-ostree install NAME` for a package), then restart.")
            if self.lists_twice and len(self.journal) > 2:
                fu.save([*fu.load(), *fu.load()])
            if self.forgets:
                fu.save([])
        self.at_work, first = False, pc.deps[0]
        running = next(d for d in pc.deps if d["booted"])
        if first["staged"]:
            pc.deps = pc.deps[1:] if first.get("finalization-locked") else [first | {"staged": False}, running]
        pc.deps = [d | {"booted": n == 0} for n, d in enumerate(pc.deps)]

    def begins(self):
        """The start that reaches the login, and what it stopped at before: GRUB counts four starts of a new version, then takes the one before, and greenboot makes that one the first."""
        fu, pc, self.clock, seen = self.program, self.pc, self.clock + 60, []
        self.journal.append([])
        if pc.deps[0].get("hangs"):
            seen, (bad, good, *rest) = ["stopped"] * self.tries, pc.deps
            pc.deps = [good | {"booted": True}, bad | {"booted": False}, *rest]
            pc.journal, pc.grubenv = grub_says(bad["checksum"], good["checksum"]), {"boot_counter": "-1", "tgos_counted": bad["checksum"]}
        if self.goes_back and len(self.journal) == 8:
            pc.deps = [d | {"booted": n == 0} for n, d in enumerate(reversed(pc.deps))]
        if self.forgets_at_last and len(self.journal) == 8:
            fu.save([])
        if len(self.journal) >= self.loses[0]:
            pc.deps[0] |= {k: [p for p in pc.deps[0][k] if p != self.loses[1]] for k in ("packages", "requested-packages")}
        fu.main(["x", "record"])
        pc.journal, pc.grubenv = NORMAL, {"boot_success": "1"}
        return [*seen, "login"]

    def restarted(self):
        self.ends()
        self.begins()

    def until_login(self):
        if self.same_start and self.at_work:                                      # the prompt of the start that still runs
            return ["login"]
        self.ends()
        return self.begins()

    def another_start(self, old):
        if old == self.ssh(ec.BOOT_ID)[1]:
            raise ec.Failed("no new start within 360 s")

    def reads(self, command, lines):
        """What the case's own grep finds in these lines of the journal."""
        return subprocess.run(["bash", "-c", command.split("--no-pager | ", 1)[1]], input="".join(f"{x}\n" for x in lines), capture_output=True, text=True).stdout.strip()

    def ssh(self, command):
        fu, pc, now = self.program, self.pc, len(self.journal)
        self.clock += 1
        if command == ec.BOOT_ID:
            return 0, f"{now:08x}-0000-4000-8000-000000000000"
        if command == "date +%s":
            return 0, str(self.clock)
        if command == "rpm-ostree status --json":
            key, start = self.lacks
            return 0, json.dumps({"deployments": [d | ({key: d[key][:-1]} if d["booted"] and now >= start else {}) | {"booted": d["booted"] and not self.nothing_runs} for d in pc.deps]})
        if command == "systemctl is-active -q greenboot-success.target":
            return (3 if now >= self.unhealthy else 0), ""
        if command.startswith("rpm -q cowsay hello") and self.rpm_says:
            return 0, self.rpm_says
        if command.startswith("rpm -q cowsay hello"):
            there = next(d for d in pc.deps if d["booted"])["packages"][:-1 if now >= self.rpm_lacks else None] + ["hello"] * self.in_the_image
            return 0, "\n".join([{"cowsay": "cowsay-3.8.4-6.fc45.noarch", "hello": "hello-2.12.3-2.fc45.x86_64"}[p] if p in there else f"package {p} is not installed" for p in ("cowsay", "hello")] + ["end"])
        if got := re.match(r"sudo rpm-ostree install (\w+) 2>&1", command):
            self.adds += 1
            if self.adds < self.no_add:
                self.loads(self.made("older", [*pc.deps[0]["requested-packages"], got[1]]))
            return 0, "Changes queued for next boot."
        if "timeout 1800 systemctl start uupd.service" in command:
            if self.update_fails and fu.load():
                return 0, "Job for uupd.service failed because the control process exited with error code.\nexit 1"
            self.updates()
            return 0, "exit 0"
        if "systemctl start --no-block uupd.service" in command:
            assert "sleep 1500" in command and ec.DO_NOT_ASK in command and "/run/systemd/system/uupd.service.d/90-lab.conf" in command
            fu.main(["x", "before", "uupd"])
            self.at_work = not self.gives_up
            if not self.never_again:
                self.upgrade(hangs=self.hangs_again)
            return 0, ""
        if command == "systemctl is-active uupd.service":
            return (3, "activating") if self.at_work else (3, "inactive")
        if "/failed-updates.json; then" in command:
            held = json.loads(fu.STATE.read_text()) if fu.STATE.exists() else {}
            return 0, json.dumps(held | ({"offered": held["entries"]} if self.offers_it_too and held else {}))
        if command == ec.LAST_ABOUT_AN_UPDATE:
            return 0, self.reads(command, [x for _, x in self.journal[-1]])
        if got := re.match(r"sudo journalctl (?:-b|_BOOT_ID=([0-9a-f]{8})0000400080{15} -S @(\d+)) -o cat --no-pager \| grep -E 'did not", command):
            return 0, self.reads(command, [x for at, x in self.journal[int(got[1], 16) - 1 if got[1] else -1] if at >= int(got[2] or 0)])
        if got := re.fullmatch(r"base64 -d <<<(\S+) \| python3 -I -", command):
            text = base64.b64decode(got[1]).decode().replace("/usr/lib/tgos/src", str(REPO / "src")).replace("/run/tgos/update-notice.json", str(fu.note_file()))
            return 0, self.notice(subprocess.run([sys.executable, "-I", "-"], input=text, capture_output=True, text=True, check=True).stdout.strip())
        if command == "sudo tgos status":
            return self.exit, "NOT_MET" if self.exit == 1 else ""
        return None


OWN = "a-failed-update-and-packages-of-ones-own"


KEEPS, NAMES, SAYS = "what ran before has kept its packages", "gone: hello; TGOS names, with the command that adds it again: ", "TGOS says what it did with the version that failed"


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"service_gone": True}, None),                                    # the two ways in which TGOS keeps the version from starting
    ({"in_the_image": True}, "at first neither package is there"), ({"old_list": True}, "at first neither package is there"), ({"rpm_says": "error: cannot open Packages database\nend"}, "ended early: it cannot be told"),
    ({"nothing_runs": True}, "ended early: it cannot be told"), ({"no_add": 1}, "a package is added, and it is there"), ({"rpm_lacks": 2}, "a package is added, and it is there"),
    ({"lacks": ("packages", 2)}, "a package is added, and it is there"), ({"lacks": ("requested-packages", 2)}, "a package is added, and it is there"), ({"unhealthy": 2}, "with a package (boot menu"),
    # the update that never finishes a start
    ({"no_add": 2}, "a second one waits for the restart"), ({"drops": 2}, "the update is loaded in its place, and has both packages"), ({"tries": 3}, "it stops at each of its four starts"),
    ({"unhealthy": 3}, "after the failed update (boot menu"), ({"rpm_lacks": 3}, f"after the failed update: {KEEPS}"), ({"lacks": ("packages", 3)}, f"after the failed update: {KEEPS}"), ({"loses": (3, "cowsay")}, f"after the failed update: {KEEPS}"),
    ({"words": ("Updates will not load it again", ".+", "")}, f"after the failed update: {SAYS}"), ({"words": ("Updates will not load it again", "will not load", "load")}, f"after the failed update: {SAYS}"),
    ({"silent": True}, f"after the failed update: {NAMES}nothing"), ({"names_all": True}, f"after the failed update: {NAMES}cowsay, hello"),                                              # KI-416: 0.1.10 was silent
    ({"words": ("package hello: added", "`.+?`", "it")}, f"after the failed update: {NAMES}nothing"), ({"offers_it_too": True}, "after the failed update: the version that failed is on the list"),
    ({"notice": lambda said: said.replace("package hello", "something")}, "the notice at the login names it too"), ({"notice": lambda said: said.replace("Make the change again", "")}, "the notice at the login names it too"),
    ({"notice": lambda said: said.replace("package hello", "package cowsay, package hello")}, "the notice at the login names it too"),
    # the next day
    ({"no_add": 3}, "added again with that command, it waits"), ({"update_fails": True}, "the daily update ran to its end"), ({"never_asks": True}, "TGOS asked first"),                          # KI-351
    ({"words": ("It was not loaded", "did not finish starting on this PC", "is older")}, "TGOS asked first"), ({"words": ("It was not loaded", "sha256:3+", "sha256:4")}, "TGOS asked first"),
    ({"makes_it_anew": True}, "the very same as before the update"), ({"takes_it_away": True}, "the very same as before the update"), ({"grows": True}, "the version is on the list once"),
    # it comes past the question
    ({"never_again": True}, "round 1: the version that failed is loaded once more"), ({"drops": 3}, "round 1: the version that failed is loaded once more"), ({"gives_up": True}, "round 1: the version that failed is loaded once more"),
    ({"leaves_it": True}, "round 1 (boot menu: *hang"), ({"hangs_again": True}, "round 1: the first start after it reaches the login"), ({"same_start": True}, "ended early: no new start"),
    ({"unhealthy": 4}, "round 1 (boot menu"), ({"rpm_lacks": 4}, f"round 1: {KEEPS}"), ({"loses": (4, "cowsay")}, f"round 1: {KEEPS}"), ({"words": ("It was removed again", "was removed", "could not be removed")}, f"round 1: {SAYS}"),
    ({"words": ("what was loaded for the next start", "`.+?`", "it")}, f"round 1: {NAMES}nothing"), ({"lists_twice": True}, "round 1: the version that failed is on the list"), ({"forgets": True}, "round 1: the version that failed is on the list"),
    ({"no_add": 4}, "added once more and restarted at once"), ({"rpm_lacks": 5}, "added once more and restarted at once"), ({"unhealthy": 5}, "with both packages (boot menu"),
    ({"unhealthy": 6}, "round 2 (boot menu"), ({"rpm_lacks": 6}, f"round 2: {KEEPS}"), ({"loses": (6, "hello"), "names_on": True}, f"round 2: {KEEPS}"), ({"names_on": True}, "round 2: gone: nothing; TGOS names, with the command that adds it again: hello"),
    # the good version
    ({"drops": 6}, "a good version is loaded, with both packages"), ({"unhealthy": 7}, "the good version starts (boot menu"), ({"rpm_lacks": 7}, "the good version starts: both packages are in it"),
    ({"goes_back": True}, "and it stays (boot menu"), ({"rpm_lacks": 8}, "and it stays: both packages are in it"), ({"forgets_at_last": True}, "updates still skip the version that failed"), ({"exit": 1}, "tgos status: exit 1")])
def test_the_lab_sees_a_package_that_goes_with_a_failed_update_without_a_word(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = OwnPackages(v, monkeypatch, **change)
    bad = failures(v, OWN)
    assert not bad if says is None else says in bad[0], bad
    if says is None:
        said = (tmp_path / "case.txt").read_text()
        assert said.count("TGOS names, with the command that adds it again: hello") == 2 and said.count("gone: nothing; TGOS names, with the command that adds it again: nothing") == 1
        assert "--- the list, rpm-ostree's status" not in said and ("It does not start: the PC shuts down" in said) is bool(change) and ("It was removed again;" in said) is not bool(change)


class Checked:
    """A PC whose dashboard shows a check of the PC, with a loaded update beside it. A check takes a second, and one that is held stands still until somebody ends it."""

    def __init__(self, v, **change):
        self.v, self.now, self.shows, self.run_no, self.held, self.others, self.broken = v, 1000, 900, 1, False, "as it was", False
        self.refused = self.click_changes = self.never_stands = self.half = self.loses_update = self.joins = self.goes_on = self.sleep_changes = False
        self.nobody_checks = self.no_sleep = self.forgets = self.joins_old = self.over = self.ends_not = self.unreadable = self.crashes = self.crashed = False
        self.__dict__.update(change)

    def check(self):
        self.now, self.run_no, self.held = self.now + 1, self.run_no + 1, False
        self.shows = self.now

    def state(self):
        files = "".join(f"{hashlib.sha256((self.others + name).encode()).hexdigest()}  /{name}\n" for name in ("run/ostree/staged-deployment", "etc/passwd", "etc/group", "etc/shadow", "etc/gshadow"))
        return "sudo: a password is required" if self.unreadable else f"{files}  default {self.v.next}.0 (staged)\n* default older.0\nboot_success=1\n11111111-2222-3333-4444-555555555555"

    def ssh(self, command):
        who, text = program_in(command)
        if who and "tgos-dashboard-trigger status" in text:
            assert who == "tgos" and "pkexec " in text
            if "kill -STOP" in command:
                self.began, self.run_no, self.held = self.now, self.run_no + 1, not self.never_stands and "/run/tgos/.status.json.lock ] && kill -STOP" in command       # a moment later it can be over
                return 0, f"{'Ts' if self.held else ''}\n{self.run_no:032x}"
            if self.refused:
                return 0, "Error executing command as another user: Not authorized\nended-127"
            if not self.joins_old:
                self.check()
            self.others = "a file more" if self.click_changes else self.others
            return 0, "ended-0"
        if command == "date +%s":
            return 0, str(self.now)
        if command.startswith("jq -c '[.meta.generated_at, .meta.error, .verdict != null]'"):
            return (0, f'[{self.shows},"RuntimeError: tgos status crashed",false]' if self.crashed else f'[{self.shows},"",true]') if not self.broken else (5, "jq: parse error: Unfinished JSON term")
        if command.startswith("sudo sha256sum /run/ostree/staged-deployment"):
            return 0, self.state()
        if command == "sha256sum /run/tgos/status.json":
            return 0, f"{self.shows} {self.broken}"
        if "stop lab-asks.service" in command:
            was, self.held, self.broken = self.held and not self.over, False, self.half
            self.others = "without the update" if self.loses_update else self.others
            return 0, "inactive\ninactive" if not was else "activating\nactivating" if self.ends_not else "activating\nfailed"
        if "exec systemctl suspend" in command:
            if self.no_sleep:
                return 0, ""
            self.now += 100
            self.woke = self.now
            if self.goes_on:                                                      # the held check has another name now, but it began before the sleep
                self.shows, self.run_no = self.began, self.run_no + 1
            elif self.nobody_checks:
                self.run_no += 1
            elif not self.joins:
                self.check()
                self.crashed = self.crashes
            self.others = "with another GRUB" if self.sleep_changes else self.others
        if command.startswith("systemctl is-failed -q lab-sleep"):
            return (0 if self.no_sleep else 1), ""
        if "PM: suspend exit" in command:
            return 0, str(self.woke) if not self.no_sleep else ""
        if "-P InvocationID tgos-status.service" in command:
            return 0, (f"{self.run_no:032x}" if not self.forgets else "") + ("\nfailed\nexit-code" if self.crashed else "\ninactive\nsuccess")
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"refused": True}, "beside the loaded update, a check that the person at the screen asks for runs"), ({"joins_old": True}, "beside the loaded update, a check that the person at the screen asks for runs"),
    ({"over": True}, "one that is broken off in the middle"), ({"ends_not": True}, "one that is broken off in the middle"), ({"click_changes": True}, "and changes nothing of the update"),
    ({"never_stands": True}, "ended early: no check stands still"), ({"half": True}, "one that is broken off in the middle"), ({"loses_update": True}, "one that is broken off in the middle"),
    ({"no_sleep": True}, "the PC slept while a check was under way"), ({"joins": True}, "after it another check ran"),                         # 0.1.10: the start after the sleep joined the check that was held up
    ({"unreadable": True}, "the loaded update, GRUB's memory and the accounts can be read"), ({"crashes": True}, "after it another check ran to its end"),
    ({"forgets": True}, "after it another check ran"), ({"goes_on": True}, "the dashboard shows one that began after the PC woke up"), ({"nobody_checks": True}, "the dashboard shows one that began after the PC woke up"),
    ({"sleep_changes": True}, "the loaded update, GRUB's memory, the accounts and what runs are as before")])
def test_the_lab_sees_an_old_check_after_a_sleep_and_a_check_that_changes_something(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Checked(v, **change)
    bad = failures(v, "a-check-beside-a-loaded-update-and-a-sleep")
    assert not bad if says is None else says in bad[0], bad


class Rights:
    """A PC with two administrators, a window of one of them, polkit, and a verifier on the lab's machine."""

    def __init__(self, v, monkeypatch, **change):
        self.v, self.words, self.admins, self.next, self.said, self.refused, self.yes = v, {}, ["tgos", "lab-admin"], "", {}, [], False
        self.posts, self.open_window, self.verdict = [], True, "met_on_virtual_tpm"
        self.keeps = self.keeps_rights = self.any_word = self.does_nothing = self.no_question = self.unlogged = self.waits = self.later = self.twice = self.stays_online = self.never_back = self.no_log = self.broken = self.nothing_waits = False
        self.no_desktop = self.locked = self.owner_refused = self.unasked = self.changes_anyway = self.slow = self.owner_changes_nothing = False
        self.__dict__.update(change)
        was = ec.run
        monkeypatch.setattr(ec, "run", lambda *a, **k: subprocess.CompletedProcess(a, 0, self.log()) if a[0] == "journalctl" else was(*a, **k))

    def log(self):
        return "" if self.no_log else "\n".join(["[verifier] listening on http://127.0.0.1:8089", *(f'[verifier] 127.0.0.1 "POST {p} HTTP/1.1" 200 -' for p in self.posts)])

    def attests(self):
        self.posts += ["/v1/sessions", "/v1/sessions/0a1b/evidence"]

    def click(self, mode, who, word):
        """What the window of lab-admin's shows, and how pkexec ends."""
        if self.no_question:
            return "pkexec must be setuid root", 127
        if self.yes and self.keeps:
            self.next = "next_entry=tgos-general-0" if mode == "general" else ""
            return "", 0
        if self.unasked and mode == "general":
            self.next = "next_entry=tgos-general-0"
            return "", 0
        may = [*self.admins, *(["lab-admin"] if self.keeps_rights and "lab-admin" not in self.admins else [])]
        asks = "==== AUTHENTICATING FOR org.tgos.mode.switch ====\n" + ("Multiple identities can be used for authentication:" if len(may) > 1 else f"Authenticating as: {may[0]}") + "\nPassword: \n==== AUTHENTICATION "
        if (word != self.words[who if who in may else may[0]] or self.owner_refused and who == "tgos") and not self.any_word:
            self.next = "" if self.changes_anyway else self.next
            self.refused.append("Operator of unix-session:2 FAILED to authenticate to gain authorization for action org.tgos.mode.switch for unix-process:1:2 [bash] (owned by unix-user:lab-admin)")
            return asks + "FAILED ====", 127
        self.yes = True
        if not self.does_nothing and not (self.owner_changes_nothing and who == "tgos"):
            self.next = "next_entry=tgos-general-0" if mode == "general" else ""
        return asks + "COMPLETE ====", 0

    def ssh(self, command):
        if "chpasswd" in command:
            self.words = {"lab-admin": re.search(r"lab-admin:([\w-]+)", command)[1], "tgos": re.search(r"%s:([\w-]+)", command)[1]}
        if "pgrep -u lab-admin -x plasmashell" in command:
            return 0, "" if self.no_desktop else "4711"
        if "loginctl show-session" in command:
            return 0, "Class=user\nLockedHint=" + ("yes" if self.locked else "no")
        if ask := re.search(r"echo '(\w+) (\S+) (\S+)' >\.ask; mv \.ask (ask-\d+)", command):
            said, code = self.click(*ask.groups()[:3])
            return 0, f"{said}\nclick {ask[4][4:]} ended with {code}."
        if "grep ^next_entry=" in command:
            return 0, self.next
        if "gpasswd -d lab-admin wheel" in command:
            self.admins.remove("lab-admin")
            return 0, f"lab-admin\n{int(self.open_window)}"
        if "-u polkit.service" in command:
            return 0, "\n".join([] if self.unlogged else self.refused)
        if "--unit=lab-offline bash" in command:
            who, text = program_in(command)
            assert who == "lab-admin" and "tgos-dashboard-trigger attest" in text and command.index("nmcli networking off") < command.index("sudo -u lab-admin") < command.index("nmcli networking on; wait")
            # Without a unit that waits for a way out, systemd takes the network for there as soon as NetworkManager has started: then nothing waits
            unit, link = command.find("until ip route show default"), command.find("Wants=lab-online.service After=lab-online.service >$units/network-online.target.d")
            self.nothing_waits = self.nothing_waits or not 0 < link < unit < command.index("systemctl daemon-reload") < command.index("systemctl stop network-online.target")
            self.waits = self.waits and not self.nothing_waits
            if self.waits or self.stays_online:                                      # KI-415: systemd starts it when the network is there
                self.attests()
            if self.later:
                self.attests()
            return 0, ""
        if command == "systemctl is-active lab-offline.service":
            return 3, "inactive"
        if command == "cat /run/lab-offline.txt":
            if self.stays_online:
                return 0, "ways out: 1\nended-0\nafter 2 s\nwait for the network: 0\n{\"ok\": true}"
            return 0, f"ways out: 0\nwait for the network: {int(not self.nothing_waits)}\n" + ("ended-0\nafter 22 s\n{\"ok\": true}" if self.waits else f'ended-1\nafter {22 if self.slow else 1} s\n{{"error": "' + ("no VERIFIER_URL configured" if self.broken else "verifier unreachable: Network is unreachable") + '"}')
        if "8089/healthz" in command:
            return 0, "" if self.never_back else "there"
        if "tgos-dashboard-trigger attest" in program_in(command)[1]:
            self.attests()
            if self.twice:
                self.attests()
            return 0, f"ended-0\n{self.verdict}"
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"keeps": True}, "the next change in the same window asks again"),                               # 0.1.10: a yes was good for five minutes
    ({"any_word": True}, "the next change in the same window asks again"), ({"keeps_rights": True}, "now their password is refused"), ({"changes_anyway": True}, "the next change in the same window asks again"),
    ({"no_desktop": True}, "an administrator's desktop is open"), ({"locked": True}, "an administrator's desktop is open"), ({"unasked": True}, "the administrator's password changes the mode"), ({"owner_refused": True}, "the owner's password changes the mode in it"), ({"owner_changes_nothing": True}, "the owner's password changes the mode in it"),
    ({"does_nothing": True}, "the administrator's password changes the mode"), ({"no_question": True}, "the administrator's password changes the mode"),
    ({"open_window": False}, "and the window is still open"), ({"unlogged": True}, "polkit's own log has the two refusals"),
    ({"waits": True}, 'without a network "Run attestation" fails at once'), ({"stays_online": True}, 'without a network "Run attestation" fails at once'), ({"nothing_waits": True}, 'without a network "Run attestation" fails at once'), ({"slow": True}, 'without a network "Run attestation" fails at once'), ({"broken": True}, 'without a network "Run attestation" fails at once'),
    ({"later": True}, "the verifier was asked nothing"), ({"never_back": True}, "a minute after the network is back"), ({"twice": True}, "a new request reaches it, once"), ({"verdict": "met"}, "it takes the PC for a virtual one"), ({"no_log": True}, "ended early: the verifier's log cannot be read")])
def test_the_lab_sees_a_yes_that_counts_for_more_and_a_request_that_waits(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Rights(v, monkeypatch, **change)
    bad = failures(v, "a-yes-is-for-one-change")
    assert not bad if says is None else says in bad[0], bad


def test_the_window_that_stays_open_answers_polkits_agent_for_the_person_it_is_told(tmp_path):
    """Stand-ins for pkexec and polkit's text agent, with the words of the real ones (polkit 124; its library in the base has the same)."""
    (tmp_path / "pkttyagent").write_text("#!/bin/sh\n")
    (tmp_path / "pkexec").write_text("""#!/bin/bash
printf '==== AUTHENTICATING FOR org.tgos.mode.switch ====\\n' >/dev/tty; who=carl
if [ $2 = general ]; then
  printf 'Multiple identities can be used for authentication:\\n 1.  anna\\n 2.  Carl Example (carl)\\nChoose identity to authenticate as (1-2): ' >/dev/tty; read -r n </dev/tty; who=$n
else
  printf 'Authenticating as: carl\\n' >/dev/tty
fi
printf 'Password: ' >/dev/tty; read -rs word </dev/tty; echo; echo "$1 $who $word"; [ $word = right ] || exit 127
""")
    for name in ("pkttyagent", "pkexec"):
        (tmp_path / name).chmod(0o755)
    window = subprocess.Popen([sys.executable, "-I", "-c", ec.WINDOW.replace("/var/tmp/lab-window", str(tmp_path)).replace("sleep 3;", "")], env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"})
    try:
        for n, (ask, said, code) in enumerate((("general carl right", "tgos-mode 2 right", 0), ("general anna wrong", "tgos-mode 1 wrong", 127), ("protected anna right", "tgos-mode carl right", 0)), 1):
            (tmp_path / ".ask").write_text(ask + "\n")
            (tmp_path / ".ask").rename(tmp_path / f"ask-{n}")
            answer = tmp_path / f"answer-{n}"
            for _ in range(200):
                if answer.exists():
                    break
                time.sleep(0.05)
            text = answer.read_text()
            assert said in text and f"click {n} ended with {code}." in text and text.count("AUTHENTICATING FOR") == 1, text
    finally:
        window.kill()
        window.wait()


def test_the_lines_about_the_two_games_are_lines_that_tgos_reads(tmp_path):
    (tmp_path / "systemd-run").write_text('#!/bin/bash\nwhile [[ $1 == --* ]]; do shift; done; exec "$@"\n')
    (tmp_path / "systemd-run").chmod(0o755)
    log, found = gamelogs.SteamLog(), []
    for how in ("1 0 1", "2 0 0"):
        subprocess.run(["bash"], input=f"set -- {how}\n{ec.PLAYS}", text=True, stderr=subprocess.DEVNULL, env={"HOME": str(tmp_path), "PATH": f"{tmp_path}:{os.environ['PATH']}"})
    for line in (tmp_path / ".local/share/Steam/logs/gameprocess_log.txt").read_text().splitlines():
        found += filter(None, [log.feed(line)])
    assert [(s.app, s.exit_code, len(s.pids), s.launched) for s in found] == [("480", 139, 1, True), ("480", 0, 1, True)]


class Dock:
    """A PC with a screen that is locked by a command and unlocked by a password, and a USB hub with devices behind it."""
    DRIVERS = {"usb-hub": "hub", "usb-kbd": "usbhid", "usb-net": "cdc_ether", "usb-storage": "usb-storage"}

    def __init__(self, v, **change):
        self.v, self.locked, self.there, self.known, self.typed, self.reports, self.program = v, False, {}, set(), "", 0, 700
        self.lets_disks = self.lets_networks = self.keyboard_waits = self.forgets = self.kill_opens = self.stays_dead = self.not_killed = self.stays_shut = self.reads = self.stays = self.other_keyboard = self.no_lock = self.wrong_word = self.no_disks = False
        self.killed, self.adapter = False, "cdc_ether"
        self.__dict__.update(change)
        v.qmp = self.qmp

    def qmp(self, command, **a):
        self.v.asked.append((command, a))
        if command == "device_del":
            assert a["id"] == "dock1"
            if not self.stays:
                self.there = {}
        if command == "device_add":
            if self.stays and a["port"] in self.there:
                return
            assert a["port"] not in self.there and (a["port"] == "1") is (a["driver"] == "usb-hub"), "the port is taken"
            what = a["driver"], a["port"], a.get("serial")
            lets = {"usb-hub": True, "usb-kbd": not self.keyboard_waits, "usb-net": self.lets_networks, "usb-storage": self.lets_disks}[a["driver"]]
            works = not self.locked or lets or what in self.known and not self.forgets or self.killed and self.kill_opens
            self.there[a["port"]] = [what, works]
        if command == "send-key":
            key = a["keys"][0]["data"]
            self.reports += 2 * (not self.other_keyboard)
            self.typed = "" if key in ("shift", "ret") else self.typed + key
            if key == "ret" and self.before == ec.PASSWORD and not self.wrong_word:
                self.locked = False
                for d in self.there.values():
                    d[1] = d[1] or not self.stays_shut
            self.before = self.typed

    before = ""

    def ssh(self, command):
        if "loginctl lock-sessions" in command and not self.no_lock:
            self.locked, self.known = True, {d[0] for d in self.there.values()}
        if "loginctl show-session" in command:
            return 0, f"Class=user\nLockedHint={'yes' if self.locked else 'no'}"
        if command.startswith("cd /sys/bus/usb/devices"):
            return 0, "\n".join([f"{port} {({**self.DRIVERS, 'usb-net': self.adapter}[what[0]]) if works else 'waits'}" for port, (what, works) in self.there.items()] + ["end"])
        if command.endswith("-1.1/urbnum"):
            return 0, str(40 + self.reports)
        if "kill -s KILL" in command and not self.not_killed:
            self.killed, self.program = True, 0 if self.stays_dead else self.program + 1
        if command.startswith("systemctl show -P MainPID"):
            return 0, str(self.program)
        if "grep -cE '^usb-.*DOCK[23]'" in command:
            return 0, "2" if self.reads else "0" if "/dev/disk/by-id 2>/dev/null |" in command else "ls: cannot access '/dev/disk/by-id': No such file or directory\n0"
        if "head -c 1M" in command:                                                 # the kernel looks for a disk a second after its driver has it
            return 0, "0\n0\n1" if self.no_disks else "1048576\n1048576\n1" if "ls /dev/disk/by-id/usb-*DOCK$n*0:0 >/dev/null 2>&1 && break; sleep 1; done; sudo head" in command else "head: cannot open: No such file or directory\n0\n" * 2 + "1"
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"adapter": "rndis_host"}, None), ({"adapter": "cdc_subset waits"}, None), ({"forgets": True}, "with the screen locked it comes back whole"), ({"lets_disks": True}, "those two wait"), ({"lets_networks": True}, "those two wait"),
    ({"keyboard_waits": True, "forgets": True}, "with the screen locked it comes back whole"), ({"kill_opens": True}, "one more disk, which came right after that, waits too"),
    ({"stays_dead": True}, "the program that holds them back was killed"), ({"not_killed": True}, "the program that holds them back was killed"), ({"stays_shut": True}, "once the PC is unlocked all of it works"),
    ({"reads": True}, "the PC has read nothing"), ({"stays": True}, "the dock is pulled out"), ({"other_keyboard": True}, "typed on its keyboard, unlocks the PC"), ({"wrong_word": True}, "typed on its keyboard, unlocks the PC"), ({"no_disks": True}, "both disks can be read"), ({"no_lock": True}, "`loginctl lock-sessions`")])
def test_the_lab_sees_what_of_a_dock_is_let_in_at_a_locked_pc(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Dock(v, **change)
    bad = failures(v, "a-dock-comes-back-at-a-locked-pc")
    assert not bad if says is None else says in bad[0], bad


class Couch:
    """A PC with a lock that comes a minute after the last input that the desktop knows of, a controller, and TGOS's program between the two. Its clock goes on with what the case does. The person's screen has been opened as often
    as TIMES says: the first time for the minute without a controller, the second time for the long play, and so on."""

    def __init__(self, v, **change):
        self.v, self.t, self.input, self.locked, self.word, self.log, self.calls, self.runs, self.pid, self.times = v, 100.0, 100.0, False, "gone", [], [], True, 700, 0
        self.opened = self.there = self.held = self.idle = False
        self.owed = self.pressed = self.closed_at = None
        self.minute, self.state, self.slower = 60, "active", 1.0
        self.deaf = self.unopened = self.too_late = self.lets_go = self.gaps = ()                # at which times presses do not count, nobody opens the controller, or only when it has given up, the program closes it, no button is pressed
        self.hint_only = self.lock_only = self.trembling = self.still = self.goes_on = self.hold = self.dies = self.another = self.keeps = self.stays = self.first = self.press_opens = False
        self.no_lock = self.quiet = self.others = self.copy = self.not_stopped = self.never_back = self.stuck = self.uncounted = self.pad_ends = self.disobeys = self.once = self.mute = self.no_pads = self.no_files = self.waits = self.released = False
        self.__dict__.update(change)
        v.qmp = self.qmp

    def touched(self):
        self.input, self.idle = self.t, False

    def call(self):
        self.calls.append(self.t)
        self.owed = None
        self.touched()
        if self.press_opens:
            self.locked = False

    def somebody(self):
        """What the program does with a press."""
        if not self.runs or not self.opened:
            return
        if self.calls and self.t - self.calls[-1] < 5:
            self.owed = self.calls[-1] + 5
        else:
            self.call()

    def passes(self, seconds):
        for _ in range(int(seconds * 2)):
            self.t += 0.5
            if self.there and self.word == "play" and self.times not in self.gaps and not (self.quiet and self.locked) and self.t - (self.pressed or 0) >= 4:
                self.pressed = self.t
                self.log.append(f"{self.t:.1f} a press")
                if self.others:
                    self.touched()
                if self.times not in self.deaf:
                    self.somebody()
            if self.there and self.trembling and self.word == "rest" and self.times == 2:
                self.somebody()
            if self.goes_on and self.closed_at and self.t < self.closed_at + 20 and self.t - self.calls[-1] >= 5:
                self.call()
            if self.owed and self.t >= self.owed:
                self.call()
            if not self.idle and not self.held and self.t - self.input >= self.minute:             # KWin says it once, and then not before the next input: an unlocking by a command is none
                self.locked = self.idle = True

    def qmp(self, command, **a):
        assert (command, a) == ("send-key", {"keys": [{"type": "qcode", "data": "shift"}]})
        self.touched()

    def comes(self):
        self.there = True
        self.log.append(f"{self.t:.1f} it comes")
        self.passes(17 if self.waits and self.times == 4 else 3)
        self.opened = self.runs and self.times not in self.unopened
        self.log.append(f"{self.t:.1f} " + ("the program has opened it" if self.opened and self.times not in self.too_late else "nobody has opened it"))
        if self.first:
            self.somebody()

    def goes(self):
        if self.word == "play" and self.times not in self.gaps:
            self.pressed = self.t
            self.log.append(f"{self.t:.1f} a press")
        self.passes(3 if self.released else 0.5)
        self.log.append(f"{self.t:.1f} it goes")
        self.there, self.opened, self.closed_at, self.held = self.stays, self.keeps, self.t, self.hold
        if self.dies:
            self.runs = False
        self.pid += self.another

    def says(self):
        return f"{'yes' if self.locked and not self.lock_only else 'no'} b {'true' if self.locked and not self.hint_only else 'false'}"

    def ssh(self, command):
        if command.startswith("s=$(loginctl show-seat"):
            if self.mute:
                return 0, ""
            seconds, wanted = int(re.search(r"/proc/uptime\) \+ (\d+)\)\)", command)[1]), re.search(r"!= '([^']*)'", command)[1]
            end, last, lines, n = self.t + seconds, None, [], 0
            while True:
                n += 1
                if (now := self.says()) != last:
                    lines.append(f"{self.t:.2f} {now}")
                last = now
                if now == wanted or self.t >= end:
                    break
                self.passes(seconds if self.once and seconds == 160 else 1)
            return 0, "\n".join([*lines, f"until {self.t:.2f}, {n} looks"])
        if command == "cut -d' ' -f1 /proc/uptime":
            self.passes(0.5)
            return 0, f"{self.t:.2f}"
        if command == "sleep 15":
            return self.passes(15) or (0, "")
        if (found := re.match(r"sleep (\d+); echo (\w+) \| sudo tee /run/lab-pad.do", command)):
            self.passes(int(found[1]))
            if found[2] != "gone" and not self.there:
                self.comes()
            if found[2] == "gone" and self.there:
                self.goes()
            self.word = found[2]
            return 0, f"{'rest' if self.disobeys else self.word}\n{'failed' if self.pad_ends else 'active'}"
        if command == "cat /run/lab-pad.txt":
            return 0, "\n".join(self.log)
        if command.startswith("systemctl --user is-active lab-calls.service"):
            lines = [f"[{t:12.6f}] dbus-monitor[2345]: method call time=1798067482.12 sender=:1.77 -> destination=org.freedesktop.ScreenSaver serial=9 path=/org/freedesktop/ScreenSaver; interface=org.freedesktop.ScreenSaver; member=SimulateUserActivity" for t in self.calls]
            return 0, "\n".join(["failed" if self.uncounted else "active", *lines])
        if command.startswith("p=$(systemctl --user show -P MainPID"):
            files = f"{self.state} {self.pid}, {int(self.opened and self.times not in self.lets_go)} of its {0 if self.no_files else 4 + self.opened}" if self.runs else "failed 0, 0 of its 0"
            return 0, f"{files} files, {int(self.there)} of {0 if self.no_pads else 6 + self.there} devices"
        if command.startswith("systemctl --user show -P MainPID"):
            return 0, str(self.pid if self.runs else 0)
        if "head -c 24 /dev/input/" in command:
            return 0, "24" if self.there and not self.still else "0"
        if "loginctl unlock-session" in command:
            self.times += 1
            self.held = False
            if not self.stuck:
                self.locked = False
        if "loginctl lock-session" in command and not self.no_lock:
            self.locked = True
            self.passes(1)
        if command.startswith("systemctl --user stop"):
            self.runs = self.opened = self.not_stopped or self.copy
            return 0, "active" if self.not_stopped else "inactive"
        if command.startswith("systemctl --user start"):
            self.runs = self.opened = not self.never_back
            return 0, ""
        return None


COUCHES = [                                                                             # what is wrong, and what the first failed check says, or that one and others
    ({}, None), ({"minute": 30}, "without any input the screen locks after a minute: 30 s"), ({"minute": 110}, "without any input the screen locks after a minute: 110 s"), ({"minute": 1e6}, "without any input the screen locks after a minute"),
    ({"hint_only": True}, "without any input the screen locks after a minute"), ({"lock_only": True}, "without any input the screen locks after a minute"), ({"runs": False}, "TGOS's program runs, and there is no controller"),
    ({"no_pads": True}, "TGOS's program runs, and there is no controller"), ({"no_files": True}, "TGOS's program runs, and there is no controller"), ({"state": "deactivating"}, "TGOS's program runs, and there is no controller"),
    ({"minute": 1e6, "slower": 10.0}, "130 s after the last input logind and the lock say no b false"), ({"deaf": {2}}, "for more than two and a half minutes the screen stays open"),
    ({"unopened": {2}}, "for more than two and a half minutes the screen stays open"), ({"once": True}, "stays open: in 160 s 2 looks"), ({"others": True, "deaf": {2}}, "for more than two and a half minutes the screen stays open: in 160 s 161 looks"),
    ({"trembling": True}, ("the controller lies there, and the screen locks", "its sticks tremble (24 bytes")), ({"still": True}, "its sticks tremble (0 bytes"), ({"lets_go": {2}}, "its sticks tremble (24 bytes"),
    ({"deaf": {3}}, "it is pulled out in the middle of play"), ({"released": True}, "it is pulled out in the middle of play, 3.0 s"), ({"hold": True}, "it is gone, and the screen locks"), ({"goes_on": True}, "has no input device open, and the desktop was told 2 times"),
    ({"dies": True}, "the program still runs"), ({"another": True}, "the program still runs"), ({"keeps": True}, "the program still runs"), ({"stays": True}, "the program still runs"),
    ({"first": True}, ("it comes back by itself, and the screen locks as if it had not", "and the desktop was told 1 times")), ({"unopened": {4}}, "the program had it open [] s before that"), ({"too_late": {4}}, "the program had it open [] s before that"), ({"lets_go": {4}}, "the program had it open [17] s before that"), ({"waits": True}, "the program had it open [3] s"), ({"deaf": {5}}, "its presses count again"),
    ({"no_lock": True}, "the screen is locked by a command"), ({"press_opens": True}, "and it stays locked while the button is pressed"), ({"quiet": True}, "and it stays locked while the button is pressed"), ({"others": True}, "without TGOS's program the same presses do not keep the screen open"),
    ({"not_stopped": True}, "without TGOS's program the same presses do not keep the screen open"), ({"copy": True}, ("without TGOS's program the same presses do not keep the screen open", "the program was stopped (inactive)")), ({"not_stopped": True, "deaf": {6}}, "the program was stopped (active)"),
    ({"gaps": {6}}, "the button was pressed 0 times"), ({"never_back": True}, "with the program started again they do"), ({"deaf": {7}}, "with the program started again they do"), ({"mute": True}, "ended early: nobody has looked at the lock"),
    ({"stuck": True}, "ended early: the screen does not open"), ({"uncounted": True}, "ended early: nobody counts what the desktop is told"), ({"pad_ends": True}, "ended early: the made-up controller does not do as it is told"), ({"disobeys": True}, "ended early: the made-up controller does not do as it is told")]


@pytest.mark.parametrize("change, says", COUCHES, ids=[" ".join(f"{k} {w}" for k, w in c.items()) or "healthy" for c, _ in COUCHES])
def test_the_lab_sees_what_a_controller_does_with_the_lock(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Couch(v, **change)
    monkeypatch.setattr(ec, "SLOWER", v.disks.slower)
    bad = failures(v, "a-controller-holds-the-lock-off-and-leaves")
    first, *others = [says] if isinstance(says, (str, type(None))) else says
    assert not bad if says is None else bad and first in bad[0] and all(any(x in line for line in bad[1:]) for x in others), bad


@pytest.mark.parametrize("without, first_report", [(None, 0), ("axis[2] = axis[2] or None", 1)], ids=["as it is", "before E-725"])
def test_the_made_up_controller_plays_with_tgoss_own_program(without, first_report, tmp_path, monkeypatch):
    """The two real programs, with stand-ins for the kernel and the clock: the controller's presses count, its trembling does not, and it goes with the button held down. The program from before E-725 takes its first report for a
    movement (KI-413), so the case would see that fault."""
    UINPUT = 1 << 30                                                                 # no real file gets this number, also late in a long run
    text = (REPO / "image/files/usr/libexec/tgos/tgos-controller-activity").read_text()
    assert without is None or text.count(without) == 1
    exec(compile(text.replace(without, "pass") if without else text, "activity", "exec"), tgos := {"__name__": "activity"})
    node, clock, calls, sent, bits, axes, pipe = tmp_path / "dev/input/event7", [100.0], [], [], {}, {}, {}
    for d in ("dev/input", "run", "class/input", "proc/700/fd", "proc/1"):
        (tmp_path / d).mkdir(parents=True)
    (tmp_path / "proc/700/cmdline").write_bytes(b"/usr/bin/python3\0-I\0/usr/libexec/tgos/tgos-controller-activity\0")
    (tmp_path / "run/lab-pad.do").write_text("gone\n")
    plan = [(105, "play"), (160, "rest"), (200, "play"), (220, "gone"), (250, "rest"), (300, "play"), (340, None)]

    def ioctl(fd, request, value=0):
        if fd == UINPUT:                                                             # linux/uinput.h
            if request in (0x40045564, 0x40045565, 0x40045567):
                bits.setdefault(request, set()).add(value)
            elif request == 0x401c5504:
                code, *axis = struct.unpack("<Hxx6i", value)
                axes[code] = axis
            elif request == 0x405c5503:
                assert struct.unpack("<4H80sI", value)[4].rstrip(b"\0") == b"Lab pad"
            else:
                assert request == 0x5501 and bits[0x40045564] == {1, 3}
                (tmp_path / "class/input/event7/device").mkdir(parents=True)
                (tmp_path / "class/input/event7/device/name").write_text("Lab pad\n")
                node.write_text("")
                pipe["r"], pipe["w"] = os.pipe()
                os.set_blocking(pipe["r"], False)
            return 0
        if request >= tgos["EVIOCGABS_BASE"] and request < tgos["EVIOCGABS_BASE"] + 64 and request - tgos["EVIOCGABS_BASE"] in axes:
            return struct.pack("@6i", *axes[request - tgos["EVIOCGABS_BASE"]])
        out = bytearray(len(value))
        for code in {tgos["EVIOCGBIT_KEY"]: bits[0x40045565], tgos["EVIOCGBIT_ABS"]: set(axes)}.get(request, ()):
            out[code // 8] |= 1 << code % 8
        return bytes(out)

    def opener(path):
        (tmp_path / "proc/700/fd/3").symlink_to("/dev/input/event7")
        return pipe["r"]

    def closer(fd):
        (tmp_path / "proc/700/fd/3").unlink()
        real["close"](fd)

    def write(fd, data):
        if fd != UINPUT:
            return real["write"](fd, data)
        for at in range(0, len(data), 24):
            _, _, kind, code, value = struct.unpack_from("<qqHHi", data, at)
            sent.append((kind, code, value))
            if kind == 3:
                axes[code][0] = value
        return real["write"](pipe["w"], data)

    def close(fd):
        if fd != UINPUT:
            return real["close"](fd)
        for name in ("device/name", "device", ""):
            (tmp_path / "class/input/event7" / name).unlink() if name == "device/name" else (tmp_path / "class/input/event7" / name).rmdir()
        node.unlink()
        real["close"](pipe["w"])

    class Over(Exception):
        pass

    def sleep(seconds):
        clock[0] += seconds
        if clock[0] >= scans[0]:
            scans[0] += 3
            program.scan()
        program.step(0, lambda files, _w, _x, _timeout: (select.select(files, [], [], 0)[0], [], []))
        while plan and plan[0][0] <= clock[0]:
            if (word := plan.pop(0)[1]) is None:
                raise Over
            (tmp_path / "run/lab-pad.do").write_text(word + "\n")

    real, scans = {"open": os.open, "write": os.write, "close": os.close}, [102.0]
    program = tgos["Watcher"](dev_input=node.parent, properties=lambda n: {"ID_INPUT_JOYSTICK": "1"}, capabilities=lambda n: (bits[0x40045565], set(axes), set()), driver_of=lambda n: "", opener=opener, closer=closer, ioctl=ioctl,
                              poke=lambda: calls.append(clock[0]) or (True, ""), clock=lambda: clock[0], access=lambda n: True, identity=lambda n: n.stat().st_ino, fd_identity=lambda fd: node.stat().st_ino)
    pad = ec.LAB_PAD.replace('"/sys/class/input', f'"{tmp_path}/class/input').replace('replace("/sys/class/"', f'replace("{tmp_path}/class/"').replace('"/run/', f'"{tmp_path}/run/').replace('"/proc/', f'"{tmp_path}/proc/')
    with monkeypatch.context() as here:
        for module, name, stand_in in ((os, "open", lambda path, *a: UINPUT if path == "/dev/uinput" else real["open"](path, *a)), (os, "write", write), (os, "close", close), (tgos["fcntl"], "ioctl", ioctl),
                                       (time, "sleep", sleep), (time, "clock_gettime", lambda which: clock[0])):
            here.setattr(module, name, stand_in)
        with pytest.raises(Over):
            exec(compile(pad, "lab-pad", "exec"), {"__name__": "lab-pad"})
    log = [(float(at), what) for at, what in (x.split(" ", 1) for x in (tmp_path / "run/lab-pad.txt").read_text().splitlines())]
    when = {what: [at for at, w in log if w == what] for what in ("it comes", "the program has opened it", "a press", "it goes")}
    assert sum(map(len, when.values())) == len(log) and [len(when[w]) for w in ("it comes", "the program has opened it", "it goes")] == [2, 2, 1], log
    came, goes, heard = when["it comes"][1], when["it goes"][0], when["the program has opened it"][1]
    told = lambda since, until: sum(since <= at <= until for at in calls)
    assert told(105, 160) >= 9 and told(200, 220) >= 3 and told(301, 340) >= 7, calls
    assert told(168, 200) == 0 and told(goes + 5, came) == 0 and told(came, 300) == first_report, calls
    assert 0 < heard - came < 6 and 0 < goes - when["a press"][-1 - sum(at > goes for at in when["a press"])] < 1
    assert any(sent[n] == (1, 304, 1) and sent[n + 2][0] == 3 and sent[n + 2][2] > 100 for n in range(len(sent) - 2)), "the button was let go before the controller went"
    assert (tmp_path / "run/lab-pad.now").read_text() == "play"


def test_a_shell_reads_the_questions_about_the_lock_as_they_are_meant(tmp_path, monkeypatch):
    """The loop that looks at the lock, and what the case asks of the program, in a real shell. The person locks the screen after three seconds, and Plasma's lock says so a second after logind."""
    v = healthy("a-controller-holds-the-lock-off-and-leaves", tmp_path, monkeypatch)
    ec.CASES["a-controller-holds-the-lock-off-and-leaves"][0](v)
    asked = [x[1].replace("/proc/uptime", f"{tmp_path}/uptime").replace("/sys/class/input", f"{tmp_path}/input").replace("/proc/$p/fd", f"{tmp_path}/fd-$p") for x in v.asked if x[0] == "ssh"]
    for name, text in (("loginctl", '[[ $* == "show-seat seat0 -P ActiveSession" ]] && echo 3; [[ $* == "show-session 3 -P LockedHint" ]] && { (( $(cut -d. -f1 "$W/uptime") < 103 )) && echo no || echo yes; }'),
                       ("busctl", '[[ $* == "--user --timeout=5 call org.freedesktop.ScreenSaver /org/freedesktop/ScreenSaver org.freedesktop.ScreenSaver GetActive" ]] || exit 1; (( $(cut -d. -f1 "$W/uptime") < 104 )) && echo "b false" || echo "b true"'),
                       ("sleep", 'read -r up idle <"$W/uptime"; echo "$((${up%.*} + $1)).50 9.9" >"$W/uptime"'), ("sudo", 'exec "$@"'),
                       ("systemctl", 'case "$*" in "--user show -P MainPID tgos-controller-activity.service") echo 700;; "--user show -P ActiveState tgos-controller-activity.service") echo active;; *) exit 1;; esac')):
        (tmp_path / "bin").mkdir(exist_ok=True)
        (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{text}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    (tmp_path / "fd-700").mkdir()
    for n, to in enumerate(("/dev/null", "socket:[1]", "socket:[1]", "/dev/input/event1", "/dev/input/event0")):
        (tmp_path / f"fd-700/{n}").symlink_to(to)
    for n, name in enumerate(("Lab pad", "Power Button", "Lab pad 2")):
        (tmp_path / f"input/event{n}/device").mkdir(parents=True)
        (tmp_path / f"input/event{n}/device/name").write_text(name + "\n")

    def says(command):
        (tmp_path / "uptime").write_text("100.50 9.9\n")
        return subprocess.run(["bash", "-c", command], env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "W": str(tmp_path)}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60).stdout
    until_locked, for_a_while = next(c for c in asked if "+ 130))" in c), next(c for c in asked if "+ 30))" in c and "!= ''" in c)
    assert says(until_locked) == "100.50 no b false\n103.50 yes b false\n104.50 yes b true\nuntil 104.50, 5 looks\n"
    assert says(for_a_while) == "100.50 no b false\n103.50 yes b false\n104.50 yes b true\nuntil 130.50, 31 looks\n"
    assert says(next(c for c in asked if c.startswith("p=$("))) == "active 700, 2 of its 5 files, 1 of 3 devices\n"


class FastPad:
    """A PC with a controller that reports every millisecond, and what TGOS's program makes of it. `loud` tells the desktop of a controller that lies there, `mute` of none."""

    def __init__(self, v, **change):
        self.calls, self.cost, self.wakes, self.reports, self.loud, self.mute, self.counts = 0, 0.31, 8.4, 994, False, False, True
        self.__dict__.update(change)

    def ssh(self, command):
        if found := re.match(r"sudo python3 -I /var/lab-fast-pad.py '([^']+)' 30 2>&1", command):
            self.calls += 6 * (not self.mute and (self.loud or found[1] == "is played"))
            return 0, f"it {found[1]}: {self.reports} reports a second, {self.cost:.2f} % of a processor core, {self.wakes:.1f} wakes a second" if self.reports else "the program has not opened it"
        if command.startswith("systemctl --user is-active lab-calls.service"):
            return 0, f"{'active' if self.counts else 'failed'}\n{self.calls}"
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"cost": 3.2}, "3.20 % of a processor core"), ({"cost": 3.2, "slower": 10.0}, None), ({"wakes": 996.0}, "996.0 wakes a second"), ({"reports": 40}, "40 reports a second"), ({"reports": 0}, "the program has not opened it"),
    ({"loud": True}, "the desktop was told 6 times"), ({"mute": True}, "the desktop was told 0 times"), ({"counts": False}, "the desktop was told")])
def test_the_lab_sees_a_program_that_wakes_for_every_report(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = FastPad(v, **change)
    monkeypatch.setattr(ec, "SLOWER", change.get("slower", 1.0))
    bad = failures(v, "a-controller-with-a-thousand-reports-a-second")
    assert not bad if says is None else bad and says in bad[0], bad


@pytest.mark.parametrize("what", ["lies there", "is played"])
def test_the_fast_controller_measures_what_a_real_program_uses(what, tmp_path):
    """The lab's own program with a stand-in for the kernel's devices, and two programs that have the controller open: one wakes about a thousand times a second, the other does not."""
    (tmp_path / "class/input/event7/device").mkdir(parents=True)
    (tmp_path / "class/input/event7/device/name").write_text("Lab fast pad\n")
    (tmp_path / "dev/input").mkdir(parents=True)
    (tmp_path / "dev/input/event7").write_text("")
    pad = "import fcntl\nfcntl.ioctl = lambda *a: 0\n" + ec.FAST_PAD.replace("/dev/uinput", f"{tmp_path}/uinput").replace('"/dev/")', f'"{tmp_path}/dev/")').replace("/sys/class/", f"{tmp_path}/class/")
    (tmp_path / "uinput").write_text("")
    (tmp_path / "tgos-controller-activity").write_text("import sys, time\nf = open(sys.argv[1])\nwhile True: time.sleep(float(sys.argv[2]))\n")
    woke = []
    for pause in ("0.001", "0.2"):
        other = subprocess.Popen([sys.executable, str(tmp_path / "tgos-controller-activity"), str(tmp_path / "dev/input/event7"), pause])
        try:
            done = subprocess.run([sys.executable, "-I", "-c", pad, what, "1.5"], capture_output=True, text=True, timeout=60)
        finally:
            other.kill()
            other.wait()
        found = re.fullmatch(rf"it {what}: (\d+) reports a second, ([\d.]+) % of a processor core, ([\d.]+) wakes a second\n", done.stdout)
        assert found, done.stdout + done.stderr
        woke.append(float(found[3]))
    assert woke[0] > 100 and 3 <= woke[1] <= 20, woke
    data = (tmp_path / "uinput").read_bytes()
    at = [struct.unpack_from("<qqHHi", data, n)[2:] for n in range(0, len(data), 24)]
    assert at[2::3] == [(0, 0, 0)] * (len(at) // 3) and {e[:2] for e in at[::3]} == {(3, 0)}
    way = [e[2] for e in at[::3]]
    assert max(way) - min(way) == 40 * 1599 if what == "is played" and len(way) > 1600 else max(way) - min(way) < 65535 * 0.05 or what == "is played"


class TwoPlayers:
    """Two people whose games end, systemd's records of crashes, and `tgos why` with its own words."""

    def __init__(self, v, **change):
        self.v, self.records, self.last, self.numbers = v, [], {}, {"tgos": 1000, "lab-second": 1001}
        self.tells_all = self.tells_nobody = self.no_crash = self.both = self.no_second = self.mixed = self.knows_no_game = False
        self.__dict__.update(change)

    def ssh(self, command):
        if found := re.search(r"id -u (tgos|lab-second)$", command):
            return (1, "id: 'lab-second': no such user") if self.no_second and found[1] == "lab-second" else (0, str(self.numbers[found[1]]))
        who, text = program_in(command)
        if who:
            n, seconds, crashes = re.match(r"set -- (\d+) (\d+) ([01])\n", text).groups()
            assert ec.PLAYS in text and int(seconds) <= 50
            self.last[who] = f"{n}: {'crashed' if crashes == '1' and not self.no_crash else 'ended'}"
            if (crashes == "1" or self.both) and not self.no_crash:
                self.records.append(f"{self.numbers[who] if not self.mixed else 0} app-steam-app480-{n}.scope 11")
            return 0, ""
        if "MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1" in command:
            return 0, "\n".join(self.records)
        if found := re.fullmatch(r"sudo -u (\S+) -H tgos why", command):
            n, how = self.last[found[1]].split(": ")
            if self.knows_no_game and how == "ended":
                return 0, "TGOS found no game that ended."
            told = how == "crashed" and not self.tells_nobody or self.tells_all and any(f"-{n}." in r for r in self.records)
            return 0, "The system recorded the crash (signal 11: the program used a wrong memory address)." if told else "It left no error and no crash report. Start it again and watch for a message in the game's own window."
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"tells_all": True}, "and tells tgos of no crash"), ({"tells_nobody": True}, "`tgos why` tells lab-second"), ({"no_crash": True}, "round 1: the system has a record of the crash"),
    ({"both": True}, "round 1: the system has a record of the crash"), ({"mixed": True}, "round 1: the system has a record of the crash"), ({"knows_no_game": True}, "and tells tgos of no crash"), ({"no_second": True}, "ended early: there are no two accounts")])
def test_the_lab_sees_a_crash_that_is_told_to_the_wrong_person(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = TwoPlayers(v, **change)
    bad = failures(v, "a-game-of-another-account")
    assert not bad if says is None else says in bad[0], bad


class Desk:
    """A desktop with what is plugged in and who sits at it. LACKS: what this PC does not do as it should."""

    def __init__(self, v, monkeypatch, *lacks):
        self.v, self.lacks, self.monitor, self.at_the_seat, self.who, self.second, self.desktop = v, lacks, "connected", "tgos", "tgos", False, 100
        self.reports, self.sound, self.recording, self.locked = 0, True, 0, False
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        monkeypatch.setattr(ec, "at_the_blue_screen", lambda v: self)
        self.s = self

    def pull(self):
        self.monitor = "disconnected"

    def size(self, width, height):
        self.monitor = "connected" if width and "a monitor that comes late" not in self.lacks else "disconnected"
        self.desktop += "a desktop that stays" in self.lacks

    def visit(self, what, meanwhile):
        self.v.awake = "a screen that waits" in self.lacks
        meanwhile()
        self.v.awake = True
        if "a key that is taken" in self.lacks:
            raise TimeoutError("'Reboot' was not on the screen")

    def close(self):
        pass

    def key(self, key):
        self.second = self.second or self.at_the_seat == "plasmalogin"
        if key == "ret":
            self.at_the_seat, self.locked = self.who, "a lock that opens" in self.lacks and self.locked

    def ssh(self, command):
        if "xargs" in command and "/sys/class/drm/card*-*/status" in command:
            return 0, self.monitor + ("\n1920x1080" if "modes" in command else "")
        if "xargs" in command and "--failed" in command:
            return 0, ""
        if found := re.search(r"PreselectedUser=([\w-]+)", command):
            self.who = found[1]
        if "SwitchToGreeter" in command:
            self.at_the_seat = "plasmalogin"
        self.locked = self.locked or command.startswith("loginctl lock-session")
        if command.endswith("-p Class -p LockedHint"):
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass=user"
        if "NRestarts plasmalogin.service" in command:
            return 0, "7" if "a login screen that waits" in self.lacks else "0"
        if "coredumpctl" in command:
            return 0, ""
        if "loginctl show-session $(" in command:
            return 0, self.at_the_seat
        if command.startswith("sudo -u lab-second"):
            self.second, self.at_the_seat = False, "tgos"
            self.reports = 0 if "a program that goes on" in self.lacks else self.reports
        if command == "pgrep -u lab-second -x plasmashell":
            return int(not self.second), ""
        if "grep -c 'frames in'" in command:
            self.reports += "a program that goes on" not in self.lacks or not any("SwitchToGreeter" in a[1] for a in self.v.asked if a[0] == "ssh")
            return 0, str(self.reports)
        if "-x plasmashell; " in command or command.endswith("-x plasmashell"):
            return 0, str(self.desktop)
        if command.startswith("echo 1 | sudo tee /sys/bus/pci/devices/"):
            self.sound = False
        if "/sys/bus/pci/rescan" in command:
            self.sound = "devices that come back" not in self.lacks
        if command == "cat /proc/asound/cards":
            return 0, " 0 [chip]" if self.sound else "--- no soundcards ---"
        if command.startswith("pactl list short"):
            kind = command.split()[3]
            names = {"sinks": ["alsa_output.a", "alsa_output.b", "alsa_output.c"], "sources": ["alsa_output.a.monitor", "alsa_input.c"]}.get(kind, []) if self.sound else ["auto_null"]
            return 0, "7" if "cut -f2" in command else names[0] if "awk" in command else "\n".join(f"{n}\t{name}\tPipeWire" for n, name in enumerate(names))
        if "ActiveState -P NRestarts lab-plays" in command:
            return 0, "active 0 active 0" if self.sound or "programs without sound" not in self.lacks else "failed 0 active 0"
        if "lab-recording.raw 2" in command:
            self.recording += 1000
            return 0, str(self.recording)
        if "wineserver" in command:
            return 0, "\n".join(f"/x/{p}/files/bin/wineserver" for p in ("GE", "UMU")[:1 if "a Proton of its own" in self.lacks else 2])
        if "said.txt" in command:
            return 0, "120"
        if command == ec.START_LINES:
            said = [("6", "systemd-tmpfiles", "/usr/lib/tmpfiles.d/x.conf:9: Failed to resolve group 'kvm': Unknown group")] * ("the names of groups" in self.lacks)
            said += [("3", "chronyd", "a new error")] * ("a quiet service" in self.lacks) + [("4", "kernel", "Lockdown: x: y is restricted; see man kernel_lockdown.7")]
            return 0, base64.b64encode(gzip.compress("\n".join(json.dumps(dict(PRIORITY=p, SYSLOG_IDENTIFIER=who, MESSAGE=m)) for p, who, m in said).encode())).decode()
        if command == ec.ASKED_FOR_HEALTH:
            return 0, "DEVNAME=/dev/sda ID_ATA=1 ID_ATA_FEATURE_SET_SMART=1 " + ("ID_ATA_FEATURE_SET_SMART_ENABLED=1" if "a disk left alone" in self.lacks else "ID_ATA_SMART_ACCESS=none")
        if "base64 -d | python3 -I - 2>&1" in command:
            return 0, PAGES[next((x for x in self.lacks if x in PAGES), "")]
        if command == ec.ANNOUNCEMENTS:
            return 0, "1 notify-send" if "a quiet login" in self.lacks else ""
        if command == ec.THE_NAME:
            return 0, "TGOS 0.9.0 pre-release"
        if command == ec.THE_GREETING:
            return 0, "Welcome to Bazzite" if "a greeting" in self.lacks else "Welcome to TGOS Handbook of Bazzite, which TGOS is built on"
        if command == "/usr/libexec/bazzite-fetch-image":
            return 0, "TGOS 0.9.0 " if "its number" in self.lacks else "TGOS 0.9.0 pre-release "
        if command == ec.THE_ABOUT_PAGE:
            return 0, "Name=TGOS|Version=0.9.0 pre-release|Variant=" + ("Desktop Edition" if "its credit" in self.lacks else "Built on Bazzite 45 Desktop Edition")
        if command == ec.THE_NEWS:
            return 0, "" if "news" in self.lacks else "<title>TGOS 0.1.10</title> <title>TGOS 0.1.9</title>"
        if command == ec.THE_KEY_REMAPPER:
            return 0, "active not there" if "a rule that sees the service" in self.lacks else "active there"
        if command == ec.THE_SEAL:
            self.reports += 1
            return 0, "sealed before this start" if "a new installation" in self.lacks else "not sealed yet" if self.reports == 1 or "a seal" in self.lacks else "sealed in this start"
        return None


A_PAGE = ["This virtual machine passed the checks", "It passed all 15 security checks that count.", "[attention]", "[parts]", "  pass: Secure Boot | It's on.", "  warn: Security chip (TPM) | x", "[notes]", "  n/a: Proof of which system files were started | It does that by itself, and your next restart uses the seal.",
          "  n/a: Security fixes | y"]
PAGES = {"": "\n".join(A_PAGE), "a page": "Traceback (most recent call last):\nImportError: x", "an answer": "\n".join(["This virtual machine couldn't be checked", "x", *A_PAGE[2:4], "[notes]"]),
         "calm notes": "\n".join([*A_PAGE[:-1], "  warn: Security fixes | y"]), "calm parts": "\n".join([*A_PAGE[:4], "  fail: Secure Boot | It's off.", *A_PAGE[5:]]),
         "nothing to do": "\n".join([*A_PAGE[:3], "  warn: Restart the PC | An update waits.", *A_PAGE[3:]]), "a word about the seal": "\n".join([*A_PAGE[:-2], A_PAGE[-1]])}
DESKS = ("a-start-without-warnings", "the-system-says-its-own-name", "a-start-without-a-monitor", "two-protons-at-once", "another-person-at-the-screen", "the-sound-devices-go", "hours-at-the-screen-for-the-key")


@pytest.mark.parametrize("name, lacks, said", [
    ("a-start-without-a-monitor", "a monitor that comes late", "the monitor is connected: disconnected"),
    ("a-start-without-a-monitor", "a desktop that stays", "and the desktop is the same one"),
    ("a-start-without-a-monitor", "a login screen that waits", "the login screen's programs waited quietly (started again 7 times"),
    ("a-start-without-warnings", "the names of groups", "none of the lines that TGOS has repaired came back (1 of 2)"),
    ("a-start-without-warnings", "a quiet service", "the kernel and the services say no error that nobody has read"),
    ("a-start-without-warnings", "a disk left alone", "udisks is told not to ask the SATA disk for its health"),
    ("a-start-without-warnings", "a page", "the page has nothing to warn of: it is not whole"),
    ("a-start-without-warnings", "an answer", "its title is \"This virtual machine couldn't be checked\"; no part was checked"),
    ("a-start-without-warnings", "a word about the seal", "the page has nothing to warn of: it does not say that the seal comes"),
    ("a-start-without-warnings", "a quiet login", "no notice of Bazzite's waits for a person whom it doesn't concern: 1 notify-send"),
    ("a-start-without-warnings", "a rule that sees the service", "and the rule for new keyboards can see that: active not there"),
    ("a-start-without-warnings", "a seal", "the running version's files got their seal in this start, and the program says so (D-383): not sealed yet"),
    ("a-start-without-warnings", "calm notes", "the page has nothing to warn of:   warn: Security fixes | y"),
    ("a-start-without-warnings", "calm parts", "the page has nothing to warn of:   fail: Secure Boot | It's off."),
    ("a-start-without-warnings", "nothing to do", "the page has nothing to warn of:   warn: Restart the PC | An update waits."),
    ("the-system-says-its-own-name", "a greeting", "the greeting in a terminal: Welcome to Bazzite"),
    ("the-system-says-its-own-name", "its number", "`fastfetch` calls the image 'TGOS 0.9.0 ', and it is TGOS 0.9.0 pre-release"),
    ("the-system-says-its-own-name", "its credit", "the page About this System: Name=TGOS|Version=0.9.0 pre-release|Variant=Desktop Edition"),
    ("the-system-says-its-own-name", "news", "at the address of the updater's news: nothing"),
    ("two-protons-at-once", "a Proton of its own", "each with a Wine of its own"),
    ("another-person-at-the-screen", "a program that goes on", "and the program goes on drawing"),
    ("another-person-at-the-screen", "a lock that opens", "the first person is at the screen again, in the same desktop: Class=user LockedHint=yes"),
    ("the-sound-devices-go", "programs without sound", "both programs still run without one"),
    ("the-sound-devices-go", "devices that come back", "the devices are back"),
    ("hours-at-the-screen-for-the-key", "a screen that waits", "nobody has pressed a key"),
])
def test_a_desk_that_lacks_something_does_not_pass(name, lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Desk(v, monkeypatch, lacks)
    ec.CASES[name][0](v)
    assert v.r.bad and any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


def test_a_pc_whose_files_were_sealed_before_needs_no_word_about_it(tmp_path, monkeypatch):
    """A PC that the lab prepared earlier has its seal: the page then says nothing of one that comes."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Desk(v, monkeypatch, "a new installation", "a word about the seal")
    ec.a_start_without_warnings(v)
    assert not v.r.bad and "the running version is sealed before this start" in (tmp_path / "case.txt").read_text()


def test_the_questions_of_the_start_without_warnings_get_true_answers(tmp_path):
    """The shell lines themselves, below another root."""
    d, link = tmp_path / f"sysroot/ostree/deploy/default/deploy/{'b' * 64}.0", tmp_path / f"sysroot/ostree/boot.1/default/{'a' * 64}/0"
    for folder in (d, link.parent, tmp_path / "proc", tmp_path / "run"):
        folder.mkdir(parents=True)
    link.symlink_to(f"../../../deploy/default/deploy/{d.name}")
    (d / ".ostree.cfs").write_text("")
    (tmp_path / "proc/cmdline").write_text(f"quiet ostree=/ostree/boot.1/default/{'a' * 64}/0 rw\n")
    ask = lambda line: subprocess.run(["bash", "-c", re.sub(r"(?<![\w$}])/(?=sysroot|proc|run)", f"{tmp_path}/", line).replace("sudo ", "")], capture_output=True, text=True).stdout.strip()
    told = tmp_path / "run/tgos-verity"
    assert ask(ec.THE_SEAL) == "not sealed yet"
    told.write_text(f"left {d.name}\nsealed {'c' * 64}.0\n")
    assert ask(ec.THE_SEAL) == "not sealed yet"
    (d / ".ostree.cfs").chmod(0o1644)
    assert ask(ec.THE_SEAL) == "sealed before this start"
    told.write_text(f"sealed {'c' * 64}.0\nsealed {d.name}\n")                          # an update that waits was sealed too
    assert ask(ec.THE_SEAL) == "sealed in this start"
    assert ask(ec.THE_KEY_REMAPPER).endswith("not there")
    (tmp_path / "run/tgos-input-remapper").write_text("")
    assert ask(ec.THE_KEY_REMAPPER).endswith("there") and not ask(ec.THE_KEY_REMAPPER).endswith("not there")
    assert ask(ec.ANNOUNCEMENTS) == ""                                                         # and not the shell that runs the question
    with subprocess.Popen(["bash", "-c", "exec -a notify-send sleep 60 & wait", "x", "--app-name=Announcements"]) as notice:
        try:
            assert "--app-name=Announcements" in ask(ec.ANNOUNCEMENTS)
        finally:
            subprocess.run(["pkill", "-P", str(notice.pid)])
            notice.kill()


def test_the_sata_disk_of_the_lab_is_one_that_qemu_takes():
    """`size` of a -blockdev is a number of bytes: QEMU refuses "1G" there, and then no VM starts."""
    assert re.search(r"^-blockdev driver=null-co,[^ ]*\bsize=\d+,[^ ]* -device ide-hd,drive=lab-sata,", ec.SATA)


def test_a_key_that_is_not_taken_ends_the_case(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Desk(v, monkeypatch, "a key that is taken")
    with pytest.raises(ec.Failed, match="the key could not be enrolled"):
        ec.hours_at_the_screen_for_the_key(v)


def test_the_monitor_speaks_to_qemus_vnc_server(tmp_path):
    """The server's side as in RFC 6143, and each size as the client's message SetDesktopSize: 0 by 0 is a pulled cable."""
    got = []

    def serve(listener):
        s, _ = listener.accept()
        with s, s.makefile("rb") as f:
            s.sendall(b"RFB 003.008\n")
            got.append(f.read(12))
            s.sendall(b"\1\1")
            got.append(f.read(1))
            s.sendall(bytes(4))
            got.append(f.read(1))
            s.sendall(struct.pack(">HH16xI", 1280, 800, 4) + b"QEMU")
            got.append(f.read(8))
            got.append(f.read(3 * 24))
    with socket.socket(socket.AF_UNIX) as listener:
        listener.bind(str(tmp_path / "vnc.sock"))
        listener.listen()
        server = threading.Thread(target=serve, args=(listener,))
        server.start()
        monitor = ec.Monitor(tmp_path / "vnc.sock")
        monitor.pull()
        monitor.size(1920, 1080)
        server.join(10)
    assert got[:4] == [b"RFB 003.008\n", b"\1", b"\1", struct.pack(">BxHi", 2, 1, -308)]
    assert [struct.unpack(">BxHHBxIHHHHI", got[4][n:n + 24])[1:3] for n in (0, 24, 48)] == [(1280, 800), (0, 0), (1920, 1080)]
    assert {got[4][n] for n in (0, 24, 48)} == {251}


@pytest.mark.parametrize("wrong, bad", [("", 0), ("signed with another key", 0), ("no server of the updates", 1), ("online", 7), ("the clock stands still", 7), ("another service fails", 2), ("it does not switch off", 7), ("no answer about the network", 7), ("no answer about a start", None), ("no answer about the services", None), ("no answer about the desktop", None)])
def test_the_first_week_without_the_internet_is_one(wrong, bad, tmp_path, monkeypatch):
    """The installation and seven days later each start are without a way out, each a day further; only the last start has one."""
    monkeypatch.setattr(ic.time, "sleep", lambda s: None)
    monkeypatch.setattr(ic.Pc, "answers", lambda self, partitions: tmp_path / "oemdrv.iso")
    v, started, asked, on = ic.Pc(ec.Report(tmp_path / "case.txt"), tmp_path / "x.iso"), [], [], []
    v.dir = tmp_path
    (tmp_path / "logs").mkdir()

    def start(extra="", wait=True, **env):
        started.append((re.search(r"base=(\S+?)T", extra), env))
        on[:] = [calendar.timegm(time.strptime(re.search(r"base=(\S+)", extra)[1], "%Y-%m-%dT%H:%M:%S"))]
        if "x.iso" in extra:                                                      # the installer switches the PC off
            (tmp_path / "logs/serial.log").write_text(ic.DONE)
            on.clear()

    def ssh(command, timeout=900):
        assert subprocess.run(["bash", "-n", "-c", command], capture_output=True).returncode == 0, command
        if command != ec.AGAIN:
            asked.append(command)
        if "systemctl poweroff" in command and wrong != "it does not switch off":
            on.clear()
        broken = "uupd.service other.service" if wrong == "another service fails" and "start uupd.service" in " ".join(asked[-2:-1]) else ""
        for ask, answer in (("/dev/tcp/1.1.1.1", ({"online": 0, "no answer about the network": 255}.get(wrong, 1), "")), ("start uupd.service", (0, "exit 1")), ("bootc upgrade --check", (0, {"signed with another key": "error: cryptographic signature verification failed: invalid signature when validating ASN.1 encoded signature\nexit 1", "no server of the updates": "error: no route to host\nexit 1"}.get(wrong, "exit 0"))), ("systemctl --failed", (255 if wrong == "no answer about the services" and "start uupd.service" in " ".join(asked[-2:-1]) else 0, broken)),
                            ("date +%s", (0, str(int(time.time()) if wrong == "the clock stands still" else on and on[0] - 3600 + 90))), ("--failed", (255 if wrong == "no answer about the desktop" else 0, "")), (ec.AGAIN, (255 if wrong == "no answer about a start" else 0, "")),
                            ("sudo tgos status", (3, "")), ("rpm-ostree status --json", (0, '{"deployments": []}')), ("/etc/subuid", (0, "tgos:100000:65536\ntgos:100000:65536")), ("-x plasmashell", (0, "100"))):
            if ask in command:
                return answer
        return 0, ""
    v.start, v.ssh, v.up, v.off, v.picture, v.running, v.qmp = start, ssh, lambda *a: "", on.clear, lambda name: None, lambda: bool(on), lambda *a, **kw: {}
    if bad is None:                                                               # KI-411: this was "nothing has failed"
        with pytest.raises(ic.edge.Failed):
            ic.CASES["the-first-week-without-the-internet"][0](v)
        return
    ic.CASES["the-first-week-without-the-internet"][0](v)
    assert v.r.bad == bad
    assert [env.get("LAB_NET") for _, env in started] == ["restrict=on"] * 8 + [None]
    days = [calendar.timegm(time.strptime(base[1], "%Y-%m-%d")) for base, _ in started]
    assert [b - a for a, b in zip(days, days[1:])] == [86400] * 8
    assert sum("start uupd.service" in c for c in asked) == 2 and "bootc upgrade --check" in asked[-1]
    assert "${LAB_NET:+,$LAB_NET}" in (REPO / "lab/vm-start.sh").read_text()


class Sofa:
    """The console mode on a healthy PC, with what the case presses and what its screen reader finds. LACKS: what of it is wrong."""
    PAGES = "Wi-Fi", "Bluetooth", "Sound", "TV and picture", "Updates", "Security", "Console mode"

    def __init__(self, v, monkeypatch, *lacks):
        self.v, self.lacks, self.runs, self.locked, self.front, self.page, self.over, self.path = v, lacks, False, False, "", "home", [], []
        self.at = {"home": 0, "page": 0, "line": 0}
        self.game, self.asked, self.drawn, self.typed, self.wifi, self.small, self.old, self.opens, self.inside, self.late, self.menu_keys = "", [], 0, "", "", 0, 0, False, False, False, ""
        self.pulled, self.x11, self.starts, self.moves, self.arrow = False, False, 1, 999 if "an arrow that comes" in lacks else 0, False          # of the mouse, up to the last press of the controller or the last look at the arrow
        self.told, self.how, self.files, self.plugged, self.going, self.off = "", "", False, False, "", False
        self.held = True                                                          # the center button opens it on the desktop
        self.fell = self.no_desk = False                                          # console mode has ended by itself; the desktop can't start
        self.once, self.me, self.desktops = False, 4000, 1                        # it has crashed in the last ten minutes; its process; how often the desktop has started
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        self.locks = 0
        monkeypatch.setattr(ec, "keys", lambda v, pause, *names: self.key(names[0]))
        monkeypatch.setattr(ec, "typed", lambda v, text: self.types(text))
        monkeypatch.setattr(v, "running", lambda: not self.off)

    # --- the PC
    def size(self, width, height):
        self.shows = width, height

    def key(self, name):
        if name == "meta_l":
            self.menu_keys = "?"
        elif self.menu_keys:
            if name == "ret":
                self.runs, self.menu_keys = self.menu_keys == "?console mode" and "the start menu" not in self.lacks, ""
            else:
                self.menu_keys += name.replace("spc", " ")
        elif self.over and self.over[-1] == "typing":
            if name == "ret":
                right = self.typed == ec.PASSWORD
                self.wifi, self.typed, self.over = "Lab Wi-Fi:wlan0" if right or "a wrong password" in self.lacks else "", "", self.over[:-1]
            else:
                self.typed += name

    def types(self, text):
        self.locked = self.locked and (text != ec.PASSWORD or "a lock that opens" in self.lacks)

    def restarted(self):
        self.off = self.plugged = self.x11 = False
        self.starts, self.game, self.front, self.path = self.starts + 1, "", "", []
        self.runs = self.opens and "after signing in" not in self.lacks and (not self.fell or "the desktop after a crash at the sign-in" in self.lacks)
        self.page, self.over, self.at, self.inside, self.fell, self.once = "home", [], {"home": 0, "page": 0, "line": 0}, False, False, False

    # --- the screens
    def items(self):
        here = self.over[-1] if self.over else self.page
        if here == "settings":
            return self.lines()
        if here == "switch":
            return sorted(["Hades"] * (self.game == "game") + ["Files"] * self.files, key=lambda name: name != {"game": "Hades", "files": "Files"}.get(self.path[0] if self.path else "")) + ["Home", "Desktop"]
        return {"home": ["Hades", "Portal", "Celeste"][:1 if "the games" in self.lacks else 3] + ["Library", "Get games", "Settings"], "game": ["Play"], "menu": (["Keep playing", "Home", "Quit"] if self.game else ["Home", "Library", "Desktop"]) + ["Desktop"] * (bool(self.game) and "the way out over a game" not in self.lacks) + ["Power"],
                "change": ["Keep playing", "Quit game"], "stores": ["Steam", "Lutris"], "sizes": ["1920 × 1080", "1280 × 720"], "keep": ["Go back", "Keep it"], "typing": ["q"], "notice": ["OK"],
                "hangs": ["Go back", "Force quit"], "desktop": ["Stay", "Desktop"], "no desktop": ["Stay here", "Try again"], "power": ["Cancel", "Sleep", "Restart", "Turn off"], "held": ["Go back", "x anyway" if "KWin's question" in self.lacks else self.going + " anyway"]}[here]

    def lines(self):
        if not self.inside:
            return list(self.PAGES)
        return {"Wi-Fi": ["Wi-Fi", "Lab Wi-Fi"], "TV and picture": ["Resolution, 1920 × 1080"], "Console mode": ["Start in console mode after signing in", "Hold the center button to open it", "Go to the desktop"]}[self.PAGES[self.at["page"]]]

    def moved(self):
        return len([a for a in self.v.asked if a[0] == "input-send-event"])

    def key_of(self):
        here = self.over[-1] if self.over else self.page
        return here if here != "settings" else "line" if self.inside else "page"

    def press(self, word):
        if not self.plugged:
            return
        if not {"an arrow that comes", "an arrow that goes"} & set(self.lacks):
            self.moves, self.arrow = self.moved(), False
        if self.over == ["switch"] and word in ("A", "X", "B", "hold"):
            name = self.items()[self.at["switch"]]
            if word == "A" and name in ("Hades", "Files"):
                self.front, self.over, self.path = "game" if name == "Hades" or "the way to another window" in self.lacks else "files", [], []
            elif word == "X" and name == "Files":
                self.files = "a program that closes there" in self.lacks
            elif word == "B":
                self.over = []
            return
        if word == "hold" and "the switcher" not in self.lacks:
            self.over, self.path, self.front = ["switch"], [self.front] if self.front else [], ""
            self.at["switch"] = len(self.path)
            return
        if self.front:
            if word == "center":
                self.front, self.over, self.path = "", ["menu"], [self.front]
                self.at["menu"] = 0
            elif "the buttons" in self.lacks and word == "A":
                self.asked.append("steam://rungameid/400")
            return
        if not self.runs or self.locked and "the lock" not in self.lacks:
            return
        k, items = self.key_of(), self.items()
        i = self.at.setdefault(k, 0)
        if word in "lrud" and len(word) == 1:
            if k == "page" and word == "r":
                self.inside, self.at["line"] = True, 0
            elif k == "menu" and word in "ud":
                self.at[k] = min(max(i, 2) + 1, len(items) - 1) if word == "d" else i - 1 if i > 3 else 0       # three blocks side by side, and rows under them
            elif (word in "lr") == (k in ("home", "switch", "menu", "change", "keep", "hangs", "desktop", "no desktop", "power", "held")):
                self.at[k] = max(0, min(len(items) - 1, i + (1 if word in "rd" else -1)))
        elif word == "A":
            self.act(items[i])
        elif word == "Y" and k == "home":
            self.page = "game"
        elif word == "X" and k == "menu" and self.game:
            self.over = ["change"]
            self.at["change"] = 0
        elif word == "center" and (k != "held" or "a question that stays" in self.lacks):
            self.over = [] if self.over else ["menu"]
            self.at["menu"] = 0
        elif word == "B":
            if self.over == ["desktop"] and self.game:
                self.over, self.at["menu"] = ["menu"], 0
            elif self.over and self.path:
                self.front, self.over, self.path = self.path[0], [], []
            elif self.over:
                self.over = []
            elif self.inside:
                self.inside = False
            else:
                self.page = "home"

    def act(self, name):
        if name in ("Hades", "Portal", "Celeste"):
            self.asked.append({"Hades": "steam://rungameid/1145360"}.get(name, "?"))
            self.front = self.game = "" if "the game" in self.lacks else "game"
        elif name in ("Get games", "Resolution, 1920 × 1080"):
            self.over = ["stores" if name == "Get games" else "sizes"]
            self.at[self.over[0]] = 0
        elif name == "Steam":
            self.over, self.front, self.game = [], "steam", "steam"
            self.asked += ["steam://open/bigpicture"] * ("Steam's big screen" not in self.lacks)
        elif name == "Quit" and self.game == "steam":
            self.over, self.path, self.game = [], [], ""
        elif name == "Lutris":
            self.over = []
            self.front = self.game = "" if "Lutris" in self.lacks else "lutris"
        elif name == "Quit game":
            if self.how:
                self.over = [] if "a game that hangs" in self.lacks else ["hangs"]
                self.at["hangs"] = 0
                return
            self.over, self.path, self.game, self.files = [], [], self.game if "a game that closes" in self.lacks else "", self.files and "the other program" not in self.lacks
        elif name == "Force quit":
            self.over, self.path, self.game = [], [], self.game if "force" in self.lacks else ""
        elif name == "Power" or name == "Desktop" and self.over == ["menu"] and "a question first" not in self.lacks:
            self.over = [name.lower()]
            self.at[name.lower()] = 0
        elif name == "Restart" and self.x11:
            self.restarted()
        elif name in ("Restart", "Turn off"):
            self.going, self.over, self.at["held"] = name, ["held"], 0
        elif name == "Go back" and self.over == ["held"]:
            self.over, self.runs = [], "the way back from it" not in self.lacks
        elif name.endswith(" anyway"):
            self.off = "off" not in self.lacks
        elif name == "OK":
            self.over = self.over if "a notice that closes" in self.lacks else []
        elif name == "Settings":
            self.page, self.inside, self.at["page"] = "settings", False, 0
        elif name == "Lab Wi-Fi":
            self.over = ["typing"]
        elif name == "1280 × 720":
            self.old, self.small, self.over = self.small, 1, ["keep"]
            self.at["keep"] = 0
        elif name == "Keep it":
            self.over, self.late = [], False
            self.small = self.old if "what was kept" in self.lacks else 1
        elif name.startswith("Start in console mode"):
            self.opens = not self.opens
        elif name in ("Desktop", "Try again") and self.no_desk and "a question when it can't start" not in self.lacks:
            self.over, self.at["no desktop"] = ["no desktop"], 0
        elif name in ("Desktop", "Try again"):
            self.runs, self.over = "the way out" in self.lacks, []

    def screen_reader(self):
        i, items = self.at.get(self.key_of(), 0), self.items()
        lines = [f"button|{x}|{'here' if n == i and not self.front else ''}|{'on' if self.opens and x.startswith('Start in console') or self.held and x.startswith('Hold the center') else ''}" for n, x in enumerate(items)]
        return "\n".join(["frame|TGOS||", *["heading|Hades||"] * (self.key_of() == "home"), *[f"alert|{self.told}||"] * (self.over == ["notice"]), *["heading|Portal||"] * (self.x11 and self.over == ["menu"] and "a game from the desktop" not in self.lacks), *lines])

    def ssh(self, command):
        if m := re.search(r"notify-send -u critical -a Lab '([^']*)'|tgos-show-notice --urgency=normal '([^']*)'", command):
            urgent = bool(m[1])
            if ("an urgent notice" if urgent else "its own notices") not in self.lacks:
                self.told, self.over, self.at["notice"] = m[1] or m[2], ["notice"], 0
            return 0, ""
        if "lab-console/how" in command:
            self.how = "stubborn" if "echo stubborn" in command else ""
            return 0, ""
        if "--unit=lab-controller" in command or "stop lab-controller" in command:
            self.plugged, self.pulled = "--unit" in command and not ("a controller that comes later" in self.lacks and self.pulled), self.pulled or "stop" in command
            return 0, ""
        if "app-lab-files" in command:
            if "systemd-run" in command:
                self.files, self.front = True, "files"
            elif "stop" in command:
                self.files = False
            return 0, "active" if self.files else "inactive"
        if command == ec.BOOT_ID:
            return 0, f"start {self.starts}"
        if "--unit=app-steam-app400-9 -E QT_QPA_PLATFORM=xcb" in command:
            self.x11, self.game = True, "game"
            return 0, ""
        if "-x kwin_wayland" in command:
            return (0, "100") if "a restart that nothing holds up" in self.lacks else (1, "")
        if "--unit=app-steam@lab" in command:
            self.front = "steam"
            return 0, ""
        if command.endswith("--collect tgos-console"):
            self.front, self.over, self.page = "", [], "home" if not self.runs else self.page
            self.runs, self.fell = True, False
            return 0, ""
        if command == ec.TEN_MINUTES_LATER:
            self.once = False
            return 0, ""
        if command == ec.ITS_STARTS:
            return 0, str(self.desktops)
        if m := re.match(r"kill -(KILL|STOP) (\d+)$", command):
            if int(m[2]) != self.me or m[1] == "STOP" and "an end when it hangs" in self.lacks:
                return 0, ""
            self.runs, self.over, self.path, self.page = not self.once and "a second opening" not in self.lacks, [], [], "home"
            self.once, self.fell, self.me, self.desktops = True, not self.runs, self.me + 1, self.desktops + ("no desktop in between" in self.lacks)
            self.front = "" if "a game that stays in front" in self.lacks else self.front
            self.game = "" if "a game that is known again" in self.lacks else self.game
            return 0, ""
        if command.startswith("kill $(pgrep -f '[g]ame.py"):
            self.game = self.front = ""
            return 0, ""
        if "plasma-plasmashell.service.d" in command:
            self.no_desk = command.startswith("mkdir")
            return 0, ""
        if command.startswith("for i in $(seq 0 60)"):
            return 0, "" if self.runs or not self.ssh(ec.THE_DESKTOP)[1] else "3"
        if command == ec.THE_DESKTOP:
            return 0, "100" if "the desktop's end" in self.lacks or not self.runs and not (self.fell and "the desktop after a crash" in self.lacks) and "the desktop after it" not in self.lacks else ""
        if "is-active app-steam@lab" in command:
            return 0, "active" if self.game == "steam" else "inactive"
        if "is-active app-lab-editor" in command:
            return 0, "active"
        if m := re.search(r"echo '([^']*)' \| sudo tee -a /run/lab-controller", command):
            for word in m[1].split():
                self.press(word)
            return 0, ""
        if command == ec.HIDES_THE_ARROW:
            return 0, str(("an arrow that KWin hides" not in self.lacks) if self.runs else "an arrow for the desktop" in self.lacks).lower()
        if command == ec.WHERE_THE_ARROW_IS:
            self.arrow = self.arrow or self.moved() - self.moves >= 3                     # so many at once: each question takes longer than the mouse may rest on the way
            self.moves = max(self.moves, self.moved())
            return 0, "859 300" if self.front != "files" and self.arrow or "an arrow that is not there" in self.lacks else "none"
        if "lab-console/reader.py" in command and "base64" not in command:
            return 0, self.screen_reader() if self.runs else ""
        if command == ec.TAKES_FLATPAKS_NOTICES:
            return 0, "" if "Flatpaks' notices" in self.lacks else "plasmashell"
        if command == ec.THE_CONSOLE:
            return 0, str(self.me) if self.runs else ""
        if "-u tgos-console.service | grep -E -A8 'Traceback" in command:
            return 0, "Traceback (most recent call last):" if "a quiet other half" in self.lacks else ""
        if m := re.search(r"-u lab-monkey-(\d)", command):
            bad = {"a state": "1 qml: BAD 77 no such page", "an error": "2 file:///usr/share/tgos/console/Main.qml:9: TypeError: x"}
            return 0, "\n".join([f"      1 qml: END 4000 presses, B 2 times, {'settings menu' if 'the way home' in self.lacks else 'home -'} {{}}"][:"the end" not in self.lacks] + ["      " + line for what, line in bad.items() if what in self.lacks])
        if "| base64 -d | sudo bash -s" in command:
            return 0, "phy#0\nactive\nactive"
        if "grep -oE '[0-9]+x[0-9]+@'" in command:
            return 0, "1280x720@\n1920x1080@"
        if "lab game drawn" in command:
            self.drawn += "a frozen game" not in self.lacks
            return 0, f"lab game drawn {60 * self.drawn} {'front' if self.front == 'game' else 'behind'} steam_app_1145360"
        if "lab-console/asked" in command:
            return 0, str(len(self.asked)) if "wc -l" in command else self.asked[-1] if "tail -n 1" in command else "\n".join(self.asked)
        if "/cgroup" in command:
            ours = "4000 /usr/bin/python3 /usr/bin/tgos-console\n" if "INV-22" in self.lacks else ""
            return 0, f"unit app-lab@1.service\n4100 python3 game.py steam_app_1\n{ours}900 /usr/lib/systemd/systemd --user\n1 /usr/lib/systemd/systemd"
        if "[g]ame.py steam_app_" in command:
            return 0, "4100" if self.game == "game" else ""
        if "[/]usr/bin/lutris" in command:
            return (0, "4200") if self.game == "lutris" else (0 if "|| true" in command else 1, "")
        if "nmcli -t -f NAME,DEVICE" in command:
            return 0, self.wifi
        if "kscreen-doctor -o" in command:
            if "systemd-run --user" not in command:                            # it finds the screen only among the session's own programs
                return 0, ""
            if self.over and self.over[-1] == "keep":                          # it is asked at once, and again when the time is over
                self.late = not self.late
                if not self.late:
                    self.over, self.small = [], self.small if "the old picture" in self.lacks else self.old
            return 0, ("1920x1080@59.96*", "1280x720@59.86*")[self.small]
        if re.match(r"sudo loginctl (un)?lock-sessions", command):
            self.locked = "unlock" not in command
            self.locks += self.locked
            return 0, ""
        if "grep -F 'tgos-lock: '" in command:
            return 0, "\n".join(["KDE's own page" if "the lock's page" in self.lacks else "the page stands"] * self.locks)
        if "org.tgos.Console1 Ask ss start" in command:
            self.opens = '"on": true' in command
            return 0, ""
        if command.endswith("-p Class -p LockedHint"):
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass=user"
        if "is-active tgos-console" in command:
            return 0, "active" if self.runs else "inactive"
        if "autostart/org.tgos.Console.desktop" in command:
            return 0, str(int(self.opens))
        if "grep -E 'tgos[/_-]console|" in command:
            return 0, "      3 file:///usr/share/tgos/console/Main.qml:7: TypeError: Cannot read property 'x' of null" if "a quiet log" in self.lacks else ""
        if command.startswith("coredumpctl"):
            return 0, "SIGSEGV present /usr/bin/python3.15" if "a program that stays" in self.lacks else ""
        if "-x plasmashell" in command:
            return 0, "100"
        return None


@pytest.mark.parametrize("lacks, said", [
    ("the start menu", "the start menu opens the console mode"), ("an arrow that is not there", "the mouse was not touched since it opened"), ("an arrow that comes", "the mouse moves, and its arrow is there"),
    ("an arrow that goes", "the controller is used, and the arrow is gone"), ("an arrow that KWin hides", "its arrow goes again, because a controller is used"), ("an arrow for the desktop", "the arrow of the mouse stays there"), ("the games", "the home screen has the games of this PC"), ("the game", "the game has opened and is in front"), ("INV-22", "nothing of the console mode is in it"),
    ("a frozen game", "the game goes on behind it"), ("the buttons", "the console mode does nothing with the buttons"), ("a game that closes", "the game was asked to close"),
    ("an urgent notice", "an urgent notice is on the TV"), ("its own notices", "a notice of TGOS's own is on the TV"), ("a notice that closes", "A closes an urgent notice"), ("Lutris", "Get games opens Lutris"),
    ("a wrong password", "the wrong password"), ("the old picture", "the old one is back"), ("what was kept", "it was confirmed and stays"), ("the lock", "a locked PC takes nothing from the controller"),
    ("a quiet log", "the console mode's log has no error"), ("the way out", "the way to the desktop ends the console mode"), ("the desktop's end", "the desktop has ended"), ("the desktop after it", "and the desktop is there again"),
    ("the desktop's end", "no desktop starts behind it"), ("the way out over a game", "the controller gets to 'Desktop'"), ("after signing in", "after signing in the console mode is there"), ("a program that stays", "nothing has crashed"),
    ("the other program", "a program of the desktop that was opened meanwhile stays open"), ("the switcher", "holding the center button shows what is open"), ("the way to another window", "it is in front of the game"), ("a program that closes there", "X closes it there"), ("a game that hangs", "a game that hangs is still there"), ("force", "then it is gone"), ("a controller that comes later", "plugged in while the console mode is open"),
    ("a question first", "it asks before it goes to the desktop"), ("KWin's question", "a program does not close, and the console mode says so"), ("the way back from it", "the PC stays on, with the program"), ("a question that stays", "the center button leaves the question there"),
    ("a game from the desktop", "a game that was opened on the desktop is in the menu"), ("a restart that nothing holds up", "Restart with a game in an X11 window: the session has ended at once"), ("Steam's big screen", "Steam is asked for its big screen"), ("off", "the PC is off"),
])
def test_a_console_mode_with_something_wrong_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Sofa(v, monkeypatch, lacks)
    ec.CASES["the-console-mode-with-a-controller"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


def test_a_session_that_ends_after_signing_in_does_not_pass(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Sofa(v, monkeypatch, "after signing in")
    ec.CASES["signing-in-on-a-large-screen"][0](v)
    said = (tmp_path / "case.txt").read_text()
    assert "+++ FAILED: start 1: after signing in the console mode is there, and stays" in said and "+++ ok: start 3: after signing in the desktop is there, and stays" in said


@pytest.mark.parametrize("lacks, said", [
    ("the desktop's end", "time 1: the console mode is there"), ("the way out", "time 1: the desktop is there"), ("Flatpaks' notices", "time 1: the desktop takes the notices of Flatpaks again: ''"), ("the desktop after it", "time 1: the desktop is there"),
    ("the desktop after a crash", "crashes once more, and the desktop is there by itself"), ("the desktop after a crash", "crashes after signing in once more, and the desktop is there by itself"),
    ("an end when it hangs", "hangs, and is open again by itself"), ("an end when it hangs", "hangs once more, and the desktop is there by itself"), ("a second opening", "the console mode crashes, and is open again by itself"),
    ("a second opening", "crashes after signing in, and is open again by itself"), ("no desktop in between", "no desktop has started in between"), ("a game that stays in front", "the game is still in front"), ("a game that is known again", "the menu knows the game"),
    ("a question when it can't start", "a desktop that can't start: "), ("the lock's page", "the lock comes over the console mode"), ("a lock that opens", "takes the password"), ("after signing in", "after signing in the PC starts in console mode"),
    ("the desktop after a crash at the sign-in", "the next sign-in leads to the desktop"), ("a quiet log", "the console mode's log has no error"), ("a program that stays", "nothing else has crashed"),
])
def test_a_console_mode_that_leaves_no_desktop_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Sofa(v, monkeypatch, lacks)
    ec.CASES["the-console-mode-in-the-desktops-place"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


class Shelf(Sofa):
    """The same with two programs that were open on the desktop before, on a screen that shows whose color is there."""
    SHOWN = {"Green": (0, 170, 0), "Blue": (0, 0, 200), "game": (150, 20, 30)}

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.now, self.loud = ec.time.time(), False
        monkeypatch.setattr(ec.time, "time", lambda: self.now)
        monkeypatch.setattr(v, "screen", self.screen)
        monkeypatch.setattr(ec, "in_kwin", self.in_kwin)
        monkeypatch.setattr(ec, "windows_of", lambda v: {"Green": {"frame": [0, 0, 2194, 1190 if not self.fell else 1234], "full": "KWin's full screen" not in self.lacks}, "Blue": {"frame": [600, 300, 900, 600], "full": True}})

    def ssh(self, command):
        self.loud = self.loud or "set-sink-volume" in command and "a message over the game" not in self.lacks
        return super().ssh(command)

    def in_kwin(self, _v, code):
        there = self.loud and "onScreenDisplay" in code
        self.loud = self.loud and (not there or "a message that goes" in self.lacks)           # it is gone the next time that somebody asks
        return ["9"] * there

    def screen(self):
        self.now += 1
        seen = self.front or ("" if "a menu over it" in self.lacks else (self.path or [""])[0])
        color = bytes(self.SHOWN.get("" if self.over == ["panel"] and "settings over it" in self.lacks else seen, (7, 9, 13)))
        if self.over == ["switch"]:
            color = bytes(round(ground + 0.08 * c) for ground, c in zip(ec.THE_SWITCHERS_GROUND, color))
        return 10, 100, color * 950 + (bytes((7, 9, 13)) if "the place of the bar" in self.lacks else color) * 50

    def items(self):
        if self.over == ["switch"]:
            return sorted(["Green", "Blue"] + ["Hades"] * (self.game == "game"), key=lambda name: name.replace("Hades", "game") not in self.path) + ["Home", "Desktop"]
        if self.over == ["menu"]:
            return super().items()[:-1] + ["Settings", "Power"]
        return ["Wi-Fi"] if self.over == ["panel"] else super().items()

    def press(self, word):
        if self.over == ["panel"]:
            self.front, self.over, self.path = self.path[0], [], []
        elif self.over == ["switch"] and word in ("A", "B"):
            name = self.items()[self.at["switch"]] if word == "A" else (self.path or [""])[0]
            self.front, self.over, self.path, self.page = {"Home": "", "Hades": "game"}.get(name, name), [], [], "home"
        else:
            super().press(word)

    def act(self, name):
        if name == "Settings" and self.path:
            self.over, self.at["panel"] = ["panel"], 0
            return
        super().act(name)
        self.fell = name == "Desktop" and "the sizes from before" in self.lacks


@pytest.mark.parametrize("lacks, said", [
    ("the place of the bar", "Green has the whole screen, down to where the bar was"), ("a menu over it", "hold over Green, and back"), ("a menu over it", "center over Hades, and back"), ("settings over it", "settings over Blue, and back"),
    ("KWin's full screen", "and KWin says so"), ("the switcher", "the controller gets to 'Green'"), ("a message over the game", "the volume shows over the game"), ("a message that goes", "gone after some seconds"),
    ("the sizes from before", "both have the size from before"), ("a quiet log", "the console mode's log has no error")])
def test_a_console_mode_that_hides_what_is_open_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Shelf(v, monkeypatch, lacks)
    ec.CASES["the-console-mode-over-other-programs"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


@pytest.mark.parametrize("which, color, is_there", [                    # the top of the screen in the pictures of run 52663554501
    (1, (6, 20, 15), True), (0, (18, 13, 18), True), (2, (6, 7, 31), True),                              # below the switcher
    (1, (1, 111, 3), True), (0, (95, 47, 30), True), (2, (1, 2, 132), True), (0, (146, 70, 42), True),        # beside the menu, and without anything over it
    (0, (28, 40, 64), False), (1, (28, 40, 64), False), (2, (28, 40, 64), False),                        # the home page
    (0, (8, 10, 20), False), (1, (8, 10, 20), False), (2, (8, 10, 20), False)])                          # and below the switcher (computed)
def test_the_color_behind_the_switcher_is_told_from_a_page_of_the_console_mode(which, color, is_there):
    assert ec.comes_through(which)(color) == is_there


class Holds(Sofa):
    """What waits on the desktop for the center button of a controller, and the page in Settings, on a healthy PC."""
    PLACES = "Console Mode", ec.OPEN_IT, ec.SIGNING_IN, ec.HOLDING, "Show menu"       # where the keyboard goes there with Tab

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.times, self.settings, self.place, self.was_locked = 0, False, 0, False

    def has_it_open(self):
        return (self.held or "a switch that stops it" in self.lacks) and (self.plugged or "a controller that leaves" in self.lacks and self.pulled) and (not self.locked or "a closed controller" in self.lacks) and not (self.was_locked and not self.locked and "a controller after the lock" in self.lacks)

    def comes(self):
        self.runs, self.front, self.page, self.over, self.inside, self.at = True, "", "home", [], False, {"home": 0, "page": 0, "line": 0}

    def press(self, word):
        if not word.startswith("hold:"):
            return super().press(word)
        if (float(word[5:]) >= 3 or "the three seconds" in self.lacks) and self.has_it_open() and not self.runs and "the button" not in self.lacks and not (self.front == "game" and "a game in front" in self.lacks):
            self.times += 2 if "once" in self.lacks else 1
            self.comes()
            if "a quiet release" in self.lacks:
                self.over, self.at["menu"] = ["menu"], 0

    def key(self, name):
        if name == "tab" and "the keyboard" not in self.lacks:
            self.place = (self.place + 1) % len(self.PLACES)
        elif name == "spc" and self.settings:
            at = self.PLACES[self.place]
            if at == ec.OPEN_IT and "the page's button" not in self.lacks:
                self.comes()
                self.settings = "Settings behind it" not in self.lacks
            elif at == ec.SIGNING_IN:
                self.opens = "signing in" not in self.lacks
            elif at == ec.HOLDING:
                self.held = not self.held and "a switch that goes back on" not in self.lacks

    def act(self, name):
        if name == ec.HOLDING_THERE:
            self.held = "one home" in self.lacks
        else:
            super().act(name)

    def screen_reader(self):
        said = super().screen_reader()
        return said.replace("Hold the center button to open it||on", "Hold the center button to open it||") if "the same in console mode" in self.lacks else said

    def page_in_settings(self):
        on = {ec.SIGNING_IN: self.opens, ec.HOLDING: self.held and not (self.times > 2 and "a page that looks again" in self.lacks and self.asked_there)}
        return "\n".join(f"check box|{x}|{'here' if n == self.place else ''}|{'on' if on.get(x) else ''}" for n, x in enumerate(self.PLACES) if x != ec.OPEN_IT or "the page" not in self.lacks)

    asked_there = False                                                           # another program has changed the switch

    def ssh(self, command):
        if "reader.py ettings" in command:
            return 0, self.page_in_settings() if self.settings else ""
        if command == ec.ITS_CONTROLLERS:
            return 0, str(int(self.has_it_open()))
        if command == ec.IT_WAS_HELD:
            return 0, str(self.times)
        if command == ec.WHOSE_CONSOLE:
            return 0, "app-org.kde.systemsettings@1.service\nsystemsettings" if "its own parent" in self.lacks and self.settings else "tgos-console-mode.service\ntgos-console-bu" if "its own parent" in self.lacks else "tgos-console-mode.service\nsystemd"
        if "--unit=app-lab-settings" in command:
            self.settings = True
            return 0, ""
        if "is-active app-lab-settings" in command:
            return 0, "active" if self.settings else "inactive"
        if "is-enabled tgos-console-button.service" in command:
            return 0, "enabled" if self.held else "masked"
        if command.endswith("tgos-console-settings button on"):
            self.held = self.asked_there = True
            return 0, ""
        if "app-steam-app400-9" in command:
            self.game = self.front = "game" if "systemd-run" in command else ""
            return 0, ""
        said = super().ssh(command)
        self.was_locked = self.was_locked or self.locked
        return said


@pytest.mark.parametrize("lacks, said", [
    ("the three seconds", "on the desktop: held for 2 seconds, nothing opens"), ("the button", "on the desktop: held for 12 seconds, console mode opens, once"), ("once", "but it was asked for 2 times"), ("the desktop's end", "on the desktop: held for 12 seconds, console mode opens"),
    ("a quiet release", "letting it go does nothing in console mode"), ("its own parent", "console mode belongs to the person's own systemd"), ("its own parent", "which is no child of Settings"), ("the desktop after it", "the desktop is there again"),
    ("a game in front", "in a game: held for 6 seconds, console mode opens"), ("the three seconds", "in a game: held for 2 seconds, nothing opens"), ("a frozen game", "the game goes on behind it"),
    ("a closed controller", "and no controller is open"), ("a closed controller", "on a locked PC: held for 6 seconds, nothing opens"), ("a controller after the lock", "the controller is open again"),
    ("a controller that leaves", "nothing stays open"), ("a controller that comes later", "one that is plugged in later is open by itself"), ("a controller that comes later", "with a controller that came later: held for 6 seconds, console mode opens"),
    ("the page", "opens in Settings, with its button and its two switches"), ("the keyboard", "the keyboard gets to 'Open it with the controller'"), ("a switch that stops it", "then no controller is open"), ("a switch that stops it", "switched off: held for 6 seconds, nothing opens"),
    ("a switch that goes back on", "it goes on again"), ("signing in", "the switch for signing in goes on"), ("the page's button", "the button opens console mode"), ("Settings behind it", "Settings stays open behind it"), ("the same in console mode", "console mode's own settings show the same"),
    ("one home", "what is switched off there is off in Settings too"), ("one home", "switched off in console mode: held for 6 seconds, nothing opens"), ("a page that looks again", "the open page shows it"),
    ("a quiet log", "the console mode's log has no error"), ("a program that stays", "nothing has crashed")])
def test_a_center_button_or_a_page_in_settings_with_something_wrong_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Holds(v, monkeypatch, lacks)
    ec.CASES["the-center-button-opens-the-console-mode"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")), (tmp_path / "case.txt").read_text()


def test_the_made_up_controller_holds_the_center_button_for_as_long_as_a_case_says(monkeypatch):
    """lab/console/controller.py with a stand-in for the kernel."""
    program, now, told = compile((REPO / "lab/console/controller.py").read_text(), "controller.py", "exec"), [0.0], []
    with monkeypatch.context() as here:
        here.setattr(ec.os, "open", lambda *a: 99)
        here.setattr("fcntl.ioctl", lambda *a: 0)
        here.setattr(ec.os, "write", lambda fd, data: told.append((round(now[0], 2), *struct.unpack_from("<HHi", data, 16))))
        here.setattr(ec.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
        here.setattr(ec.sys, "stdin", io.StringIO("A center hold\nhold:6 1 l"))
        exec(program, {})
    down = {(kind, code): at for at, kind, code, value in told if value}
    held = [(code, round(at - max(t for t, k, c, v in told if (k, c) == (kind, code) and v and t <= at), 2)) for at, kind, code, value in told if not value]
    assert held == [(0x130, 0.08), (0x13C, 0.08), (0x13C, 0.8), (0x13C, 6.0), (0x10, 0.08)] and len(down) == 3


class QuickSofa(Sofa):
    """The same, and what bench/uiperf.py says of it."""

    def ssh(self, command):
        if "--unit=lab-console-mode" in command:
            self.runs = "it" not in self.lacks
            return 0, ""
        if command.startswith("cat ") and command.endswith("speed.json"):
            names = [x["step"] for x in json.loads((REPO / "bench/ui/console.json").read_text())["steps"]]["a step" in self.lacks:]
            return 0, json.dumps({"steps": [{"step": x, "ok": "an answer" not in self.lacks, "first_ms": [30, 400 if "an answer" in self.lacks else 60]} for x in names]})
        return super().ssh(command)


@pytest.mark.parametrize("lacks, said", [("it", "the console mode is open"), ("an answer", "home: the next game: first_ms [30, 400]"), ("a step", "every step was measured"), ("a quiet log", "the console mode's log has no error")])
def test_a_slow_console_mode_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = QuickSofa(v, monkeypatch, lacks)
    ec.CASES["the-console-mode-answers-at-once"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


@pytest.mark.parametrize("lacks, said", [("the end", "it did not get to the end"), ("the way home", "leads home"), ("a state", "BAD 77"), ("an error", "TypeError"), ("a quiet other half", "its other half has said no error"), ("a program that stays", "nothing has crashed")])
def test_random_presses_that_find_something_do_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Sofa(v, monkeypatch, lacks)
    ec.CASES["random-presses-in-the-console-mode"][0](v)
    text = (tmp_path / "case.txt").read_text()
    assert "+++ FAILED" in text and said in text[text.index("+++ FAILED"):]


class Untouched:
    """A PC that nobody touches: Plasma sends it to sleep after three minutes, but not while TGOS's program holds that off for an open game (KI-560). CHANGE says what is wrong with it."""

    def __init__(self, v, monkeypatch, **change):
        self.v, self.t, self.input, self.count, self.asleep, self.program, self.game, self.log = v, 1000.0, 1000.0, 0, False, True, False, []
        self.idle_program = self.holds_forever = self.asks_and_sleeps = self.never = self.crash = False
        self.gap = None                                                           # the connection is lost once, at this time, and the PC does not sleep
        self.__dict__.update(change)
        monkeypatch.setattr(ec, "time", types.SimpleNamespace(**{**vars(ec.time), "sleep": self.passes, "time": lambda: self.t}))
        v.qmp = self.key

    def held(self):
        return self.program and not self.idle_program and (self.game or self.holds_forever)

    def passes(self, seconds):
        for _ in range(int(seconds)):
            self.t += 1
            if self.held():
                self.log.append("This PC doesn't go to sleep by itself for now: a game is open")
                self.input = self.t if not self.asks_and_sleeps else self.input
            if self.t - self.input >= 180 and not self.asleep and not self.never:
                self.asleep = True

    def key(self, command, **arguments):
        self.count, self.asleep, self.input = self.count + self.asleep, False, self.t

    def ssh(self, command):
        if command == "true":
            lost = self.gap is not None and self.t > self.gap
            self.gap = None if lost else self.gap
            return (255 if self.asleep or lost else 0), ""
        if command.startswith("cat /sys/power/suspend_stats/success"):
            return 0, str(self.count)
        if "tgos-stay-awake.service" in command and " stop " in command:
            self.program = False
        if "sleep 7200" in command:
            self.game = True
        if command == "systemctl --user start tgos-stay-awake.service":
            self.program = True
        if command.startswith("systemctl --user is-active tgos-stay-awake.service"):
            return 0, f"{'active' if self.program else 'inactive'} active\na(ssssu) " + ('1 "sleep" "TGOS" "A game is open or this PC is still working" "block" 3' if self.held() else "0")
        if command.startswith("systemctl --user stop app-steam-app"):
            self.game = False
        if command.startswith("journalctl --user -b -o cat --no-pager -u tgos-stay-awake"):
            return 0, "\n".join([*dict.fromkeys(self.log), "This PC may go to sleep by itself", *(["Traceback (most recent call last):"] if self.crash else [])])
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"gap": 1500}, None), ({"idle_program": True}, "with it the PC stays awake"), ({"asks_and_sleeps": True}, "with it the PC stays awake"), ({"holds_forever": True}, "when the game has ended"),
    ({"never": True}, "without the program the PC goes to sleep"), ({"crash": True}, "and the journal says so")])
def test_the_case_of_a_pc_at_work_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Untouched(v, monkeypatch, **change)
    ec.CASES["a-pc-at-work-stays-awake"][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class Oomd:
    """A PC whose session stands still for lack of memory, with systemd-oomd (KI-561). REFUSED: SELinux refuses it the end of an app, as the base's policy does. CHANGE says what is wrong."""
    USER = "/user.slice/user-1000.slice/user@1000.service"
    GAME, OTHER = "app-steam-app236390-4711.scope", "app-org.example.Other-1.scope"
    REFUSED = "      9 Failed to kill cgroup '{}', ignoring: Permission denied"

    def __init__(self, **change):
        self.watched, self.refuses, self.on_record, self.ends, self.marks, self.chooses, self.desktop_goes, self.missing, self.more, self.of = ["/system.slice", f"{self.USER}/app.slice"], True, True, True, None, True, False, False, [], ""
        self.__dict__.update(change)
        self.selinux, self.high, self.sizes, self.rounds, self.said, self.pid, self.steams = "Enforcing", "max", {}, [], [], 900, "on"
        self.level = "info"

    def ssh(self, command):
        if "service-log-level" in command:
            self.level = re.search(r"systemd-oomd.service (\w+)", command)[1]
        if "oomctl" in command:
            return 0, "\n".join(self.watched)
        if "mask" in command:
            self.steams = "on" if "unmask" in command else "off"
        if "setenforce" in command:
            self.selinux = re.search(r"setenforce (\w+)", command)[1]
            return 0, self.selinux
        if "systemd-run" in command and "/frames" in command:
            unit, size = re.search(r"--unit=(\S+) .*/frames \S+ 60 1800 (\d+) ", command).groups()
            self.sizes[unit] = int(size)
        if "pkill -TERM -x frames" in command:
            self.sizes = {}
        if "echo max | sudo tee $s/memory.high" in command:
            self.high = "max"
        if "for h in 1200 1000 800 600" in command:
            assert "s=/sys/fs/cgroup/user.slice/user-$(id -u).slice/user@$(id -u).service;" in command and self.high == "max"
            self.high, large = "600M", max(self.sizes, key=self.sizes.get)
            assert self.level == "debug" and f"[ -d $s/app.slice/{large} ]" in command                                      # it waits for the end of the one that fills the memory
            self.rounds.append((self.selinux, dict(self.sizes), self.steams))
            if self.chooses:
                self.said += [f"Marked {unit} for killing due to memory pressure for app.slice being 92.92% > 80.00% for > 20s with reclaim activity" for unit in (*self.more, self.marks or large)]
            self.pid += self.desktop_goes
            return 0, "at 1000 MB" if self.ends and self.chooses and not (self.refuses and self.selinux == "Enforcing") else ""
        if "grep -oE '^Failed to kill cgroup" in command:
            return 0, self.REFUSED.format(self.of or self.OTHER) if self.refuses and self.on_record else ""
        if "-u systemd-oomd | grep '^Marked '" in command:
            return 0, "\n".join(self.said)
        if "for u in plasma-kwin_wayland plasma-plasmashell" in command:
            return 0, "plasma-kwin_wayland 0 0" if self.missing else "\n".join(f"{u} {self.pid} 0" for u in ("plasma-kwin_wayland", "plasma-plasmashell", "plasma-kded6", "plasma-powerdevil", "plasma-polkit-agent", "pipewire", "wireplumber", "dbus-broker"))
        return None


SESSION, AS_IT_IS, REPAIRED = Oomd.USER, "SELinux as the image has it", "SELinux refuses nothing"


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"refuses": False}, None), ({"watched": ["/system.slice", f"{SESSION}/app.slice", f"{SESSION}/app.slice/app-tgos\\x2dgame\\x2dcheck.slice"]}, None), ({"more": ["dconf.service"]}, None),
    ({"watched": ["/system.slice", SESSION, f"{SESSION}/app.slice"]}, "systemd-oomd watches"), ({"watched": ["/system.slice", f"{SESSION}/session.slice", f"{SESSION}/app.slice"]}, "systemd-oomd watches"),
    ({"watched": ["/system.slice"]}, "systemd-oomd watches"), ({"watched": [f"{SESSION}/app.slice"]}, "systemd-oomd watches"), ({"watched": ["/system.slice", "/user.slice", f"{SESSION}/app.slice"]}, "systemd-oomd watches"),
    ({"ends": False}, f"{REPAIRED} (Permissive): an app that fills the memory is ended, and the game goes on (no)"), ({"ends": False}, f"{REPAIRED} (Permissive): the game that fills the memory is ended (no)"),
    ({"on_record": False}, f"{AS_IT_IS} (Enforcing): systemd-oomd chooses an app"), ({"of": "dconf.service"}, f"{AS_IT_IS} (Enforcing): systemd-oomd chooses an app"), ({"refuses": False, "ends": False}, f"{AS_IT_IS} (Enforcing): systemd-oomd chooses an app"),
    ({"chooses": False}, f"{AS_IT_IS} (Enforcing): systemd-oomd chooses an app"), ({"marks": "dconf.service"}, f"{AS_IT_IS} (Enforcing)"), ({"marks": "dconf.service"}, f"{REPAIRED} (Permissive): an app"),
    ({"more": [Oomd.GAME]}, f"{AS_IT_IS} (Enforcing)"), ({"more": [Oomd.GAME]}, f"{REPAIRED} (Permissive): an app"),
    ({"desktop_goes": True}, "each part of the desktop is the same"), ({"missing": True}, "each part of the desktop is the same")])
def test_the_case_of_systemd_oomd_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = pc = Oomd(**change)
    ec.CASES["a-long-shortage-ends-an-app-and-not-the-desktop"][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed
    both, alone = {Oomd.GAME: 400, Oomd.OTHER: 1200}, {Oomd.GAME: 1200}
    assert pc.rounds == [("Enforcing", both, "on"), ("Permissive", both, "on"), ("Permissive", alone, "off")] and (pc.high, pc.selinux, pc.steams, pc.sizes, pc.level) == ("max", "Enforcing", "on", {}, "info")          # and the PC is as before


class Look:
    """The desktop with TGOS's own look, as a screen reader finds it. LACKS: what of it did not come."""

    MENU = "button|Hades|Steam||", "button|Portal|Steam||", "button|Files|||", "button|Settings|||", "button|All apps|||", "button|Power|||"
    PANEL = "slider|Audio Volume|||", "button|Sound|Line Out||", "button|Network|Wired||", "check box|Do Not Disturb||{}|", "check box|Dark Mode||{}|"
    PAGES = {"Sound": ("button|Back|||", "check box|Line Out||on|", "button|Settings|||"), "Network": ("button|Back|||", "label|Wired|||", "button|Settings|||")}

    def __init__(self, v, monkeypatch, *lacks):
        self.lacks, self.shows, self.light, self.locked, self.old = lacks, (1280, 800), False, False, False
        self.open, self.quiet, self.volume, self.kdes, self.typed = "", False, "0.62", False, ""
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        monkeypatch.setattr(v, "screen", lambda: (*self.shows, b""))
        monkeypatch.setattr(v, "click", lambda x, y: setattr(self, "open", "" if "the status panel" in lacks else "panel"))
        monkeypatch.setattr(ec, "keys", lambda v, pause, *names: self.keys(names))

    def size(self, width, height):
        self.shows = (1920, 1080) if "a big screen" in self.lacks and width > 1920 else (width, height)

    def keys(self, names):
        self.typed = "" if names == ("meta_l",) else self.typed + "".join(names).replace("spc", " ")
        self.open = {("meta_l",): "menu", ("esc",): self.open if "a panel that closes" in self.lacks else ""}.get(names, self.open)

    def reader(self, name, value):
        if not name:
            lines = {"": (), "menu": self.MENU[2 if "the games" in self.lacks else 0:], "all apps": ("button|Pinned|||", "button|Archives|||")[:1 if "all apps" in self.lacks else 2],
                     "panel": [x.format("on" * (self.quiet if "Disturb" in x else not self.light)) for x in self.PANEL]}
            if self.typed == "global theme" and "the page that the help names" not in self.lacks:
                return "button|Global Theme|||"
            return "\n".join(("button|Start|||", *(self.PAGES.get(self.open) or lines[self.open])))
        if name in self.PAGES and name not in self.lacks and self.open == "panel":
            self.open = name
        elif name == "Back" and "a way back" not in self.lacks:
            self.open = "panel"
        elif name in ("All apps", "Pinned"):
            self.open = "all apps" if name == "All apps" else "menu"
        elif name == "Do Not Disturb" and "quiet" not in self.lacks:
            self.quiet = not self.quiet
        elif name == "Dark Mode" and "the switch for dark" not in self.lacks:
            self.light = not self.light
        elif value and "the volume" not in self.lacks:
            self.volume = f"0.{value}"
        return "True"

    def ssh(self, command):
        if asked := re.fullmatch(r"python3 -W ignore ~/lab-reader.py ?(?:'(.*)'|(\w*)) ?(\d*)", command):
            return 0, self.reader(asked[1] or asked[2], asked[3])
        if "plasma-org.kde.plasma.desktop-appletsrc" in command and "base64 -d" in command:
            self.old = True
        if "--resetLayout" in command and "the way back" not in self.lacks:
            self.kdes = "breezedark" in command
            self.old = self.old and not self.kdes
        if "plasma-apply-lookandfeel" in command:
            self.light = "org.tgos.light" in command and "light" not in self.lacks
            return 0, ""
        if command == ec.THE_BAR and self.kdes:
            return 0, "bottom | 44 | fill | true | kickoff pager icontasks marginsseparator systemtray digitalclock showdesktop"
        if command == ec.THE_BAR:
            lacks = "the bar" in self.lacks or "the bar in light" in self.lacks and self.light or "the bar of an old account" in self.lacks and self.old
            return 0, "bottom | 46 | fill | false | kickoff pager icontasks" if lacks else ec.BAR
        if "before-tgos-look" in command:
            return 0, "0\n1" if "the old pins" in self.lacks else "1\n1"
        if "wpctl" in command:
            return 0, f"Volume: {self.volume}"
        if command.endswith(" Inhibited"):
            return 0, f"b {'true' if self.quiet else 'false'}"
        if "--group $1" in command:
            return 0, "\n".join(["TGOSDark", "breeze-dark" if "icons" in self.lacks else "TGOS-Dark", "org.tgos.dark.desktop", "Adwaita Sans,10,-1,5,400,0,0,0,0,0", "tgos"])
        if command.startswith("kreadconfig6 --file kdeglobals"):
            return 0, "TGOSLight" if self.light else "TGOSDark"
        if "-t plasmashell -t ksplashqml" in command:
            return 0, "      1 file:///usr/share/plasma/look-and-feel/org.tgos.dark.desktop/contents/splash/Splash.qml:3: Cannot open image" if "a picture of the splash" in self.lacks else ""
        if "-p NRestarts --value plasma-plasmashell.service" in command:
            return 0, "Thu 2026-12-24 18:35:01 UTC 2101 1000 1000 SIGSEGV present /usr/bin/plasmashell 9.1M" if "a desktop that stays" in self.lacks else ""
        if "isEffectLoaded blur" in command:
            return 0, "false" if "glass" in self.lacks else "true"
        if command == "pgrep -x konsole":
            return int("a menu for the keyboard" in self.lacks), ""
        if command == "pgrep -x ark":
            return int("a menu for the fast" in self.lacks), ""
        if "loadedEffects" in command:
            return 0, json.dumps({"type": "as", "data": ["blur", "scale", "squash", "slidingpopups", "fadingpopups", *["maximize"] * ("movement" not in self.lacks)]})
        if re.match(r"sudo loginctl (un)?lock-sessions", command):
            self.locked = "unlock" not in command
            return 0, ""
        if command.endswith("-p Class -p LockedHint"):
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass=user"
        if "-x plasmashell" in command:
            return 0, "100"
        return None


@pytest.mark.parametrize("lacks, said", [
    ("the bar", "one floating bar in the order of the design"), ("icons", "the account has the look's settings"), ("light", "light is chosen"), ("the bar in light", "the bar is the same in light"),
    ("a big screen", "the bar is on a screen of 3840x2160 points: 1920x1080"), ("glass", "KWin blurs what is behind the bar"), ("the games", "the start menu shows the games that were played last"),
    ("movement", "but not by maximize"), ("a menu for the fast", "a fast typist gets the program"), ("all apps", "every program is in the list of all apps"), ("a menu for the keyboard", "with the keyboard alone"), ("the status panel", "a click on the signs in the bar opens the status panel"),
    ("the volume", "the volume is what the slider says"), ("quiet", "Do Not Disturb goes on and off"), ("Sound", "the page Sound"), ("Network", "the page Network"), ("a way back", "and back"),
    ("the switch for dark", "a press on Dark Mode gives TGOSLight"), ("a panel that closes", "Escape closes the panel"), ("a picture of the splash", "the desktop has nothing to say against the look's files"),
    ("a desktop that stays", "no program of the desktop has crashed"), ("the bar of an old account", "its panel is the floating bar"), ("the old pins", "what was pinned there stays"),
    ("the page that the help names", "the start menu finds the page of the settings"), ("the way back", "KDE's own desktop comes back when somebody chooses it"),
])
def test_a_desktop_without_a_part_of_the_look_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Look(v, monkeypatch, lacks)
    ec.CASES["the-look-on-the-desktop"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))



class FirstLook(Look):
    """A new build that somebody looks at once: the programs that are opened, and the lock."""

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.runs, self.locks, self.last = set(), 0, []
        monkeypatch.setattr(ec, "typed", lambda v, text: self.types(text))

    def keys(self, names):
        super().keys(names)
        if self.last == [("alt", "f4"), ("right",)] and names == ("ret",) and "a way out" not in self.lacks:
            self.runs.discard("lab-console")
        self.last = [*self.last, names][-2:]

    def types(self, text):
        self.locked = self.locked and (text != ec.PASSWORD or "a lock that opens" in self.lacks and self.locks == 2)

    def ssh(self, command):
        if command == "sudo loginctl lock-sessions":
            self.locks += 1
        elif "grep -F 'tgos-lock: '" in command:
            return 0, "\n".join(["KDE's own page" if "the lock's page" in self.lacks else "the page stands"] * self.locks)
        elif command == ec.ITS_UNIT:
            return 0, "active" if "lab-console" in self.runs else "inactive"
        elif command == ec.THE_DESKTOP:
            return 0, "" if "lab-console" in self.runs and "the desktop's end" not in self.lacks or "the desktop after it" in self.lacks else "100"
        elif command in ("pgrep -x dolphin", "pgrep -x kdialog", "pgrep -x systemsettings"):
            return int({"dolphin": "lab-files", "kdialog": "lab-open", "systemsettings": "lab-settings"}[command.split()[-1]] not in self.runs), ""
        elif command == "systemctl --user is-active --quiet lab-updater":
            return int("lab-updater" not in self.runs), ""
        elif "systemctl --user stop lab-updater; echo" in command:
            return 0, "15" if "an end when asked" in self.lacks else "0"
        elif "coredumpctl" in command and command.endswith("wc -l"):
            return 0, str(int("a program that stays" in self.lacks))
        elif "--unit=lab-" in command:
            self.runs -= set(re.findall(r"user stop ([\w-]+)", command))
            self.runs |= {x for x in re.findall(r"--unit=([\w-]+)", command) if x not in self.lacks}
            return 0, ""
        return super().ssh(command)


@pytest.mark.parametrize("lacks, said", [
    ("the bar", "the bar: "), ("lab-files", "Files is open"), ("lab-open", "the window for opening a file is there"), ("lab-settings", "Settings is open"), ("lab-updater", "System Updater is open"), ("an end when asked", "and it ends when the system asks it to, as at a restart (KI-654): 15 s"), ("lab-console", "the console mode is open"), ("a way out", "Alt+F4 leads out of it"), ("the desktop's end", "in place of the desktop"), ("the desktop after it", "and the desktop is back"),
    ("a lock that opens", "opened 2 times of 3"), ("the lock's page", "opened 0 times of 3"), ("a program that stays", "nothing has crashed: 1"),
])
def test_a_build_that_fails_at_first_sight_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = FirstLook(v, monkeypatch, lacks)
    ec.CASES["a-first-look-at-a-build"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


class WaysIn:
    """The sign-in screen and the lock, as the case finds them: who is in front of which page. LACKS: what does not work there."""

    def __init__(self, v, monkeypatch, *lacks):
        self.v, self.lacks, self.shows, self.start, self.greeter = v, lacks, (1280, 800), 1, 100
        self.said, self.at, self.who, self.front, self.inside = {"sign-in": [], "lock": [], "power": []}, "sign-in", "tgos", "tgos", []
        self.ends, self.lost, self.moves, self.wallets, self.wallet = ":", False, 0, {}, False
        self.gone, self.hung, self.wrong, self.letters, self.password, self.keyboard, self.asked, self.rounds, self.old, self.language = False, False, 0, "", {}, False, "", 0, "", "en_US"
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        monkeypatch.setattr(v, "screen", lambda: (*self.shows, b""))
        monkeypatch.setattr(v, "another_start", lambda old: None)
        monkeypatch.setattr(v, "click", self.click)
        monkeypatch.setattr(v, "start", lambda *a, **kw: self.turned_on())
        monkeypatch.setattr(ec, "typed", lambda v, text: self.types(text))
        monkeypatch.setattr(ec, "keys", lambda v, pause, *names: self.presses(*names))

    def presses(self, *names):
        if names == ("ret",):
            self.types("")
        elif names == ("shift",) and self.at == "locked" and self.who == "lab-free" and "a lock that waits" in self.lacks:
            self.at = "desktop"

    def size(self, width, height):
        self.shows = (1920, 1080) if "four screens" in self.lacks and height > 1920 else (width, height)

    def turned_on(self):
        self.gone = False                                                         # what a case lays over the files lies in memory
        self.comes("sign-in")

    def comes(self, page):
        kdes = self.gone and "a way back" not in self.lacks or f"the page {page}" in self.lacks
        if not (self.gone and "a way back" in self.lacks):
            self.said[page].append("KDE's own page" if kdes else "the page stands")
        if page == "sign-in":
            self.at, self.greeter, self.keyboard, self.asked = "sign-in", self.greeter + 1, False, ""

    def click(self, x, y):
        if (x, y) in ((960, 762), (640, 565)):
            if self.who != "lab-open" or "a button" not in self.lacks:
                self.types("")
                self.lost = "a field after the button" in self.lacks and self.at == "sign-in"
        elif (x, y) == (1828, 1030):
            self.keyboard = not self.keyboard and "the keys on the screen" not in self.lacks
        elif (x, y) == (1348, 1036):
            self.keyboard = "keys that go away" in self.lacks
        elif (x, y) == (1870, 1030):
            self.asked = "menu"
        elif (x, y) == (1790, 934) and self.asked == "menu":
            self.asked = "question"
            if not self.inside or "the question" in self.lacks:
                self.start += 1

    def types(self, text):
        self.moves += 2 * len(text) + 2
        if self.at in ("sign-in", "locked") and text != ec.PASSWORD and f"a refusal of {text or 'nothing'}: {self.at}" in self.lacks:
            text = ec.PASSWORD
        if self.asked == "restart" and "a restart with Return" not in self.lacks:
            self.start, self.asked = self.start + 1, ""
        right = self.password.get(self.who, {"lab-open": "", "lab-free": "", "lab-bare": ""}.get(self.who, ec.PASSWORD))
        if self.at == "sign-in" and self.asked == "question":
            self.asked = ""
        elif self.at == "sign-in" and "a first try" in self.lacks and self.greeter == 106:
            self.greeter += 100
        elif self.at == "sign-in":
            german = self.letters == "de" and self.who == "tgos" and "the letters" not in self.lacks
            if self.who in self.old:
                return self.comes("sign-in")
            if "the lab's own hook" not in self.lacks and (self.ends == "exit 63" or self.ends != ":" and "a desktop after a late signal" in self.lacks):
                return None if "a screen after a desktop that ended" in self.lacks else self.comes("sign-in")
            if self.hung or self.lost or self.gone and "KDE's page" in self.lacks:
                return
            if ((text.translate(str.maketrans("yz", "zy")) if german else text) == right or right == "") and "in" not in self.lacks:
                self.at = "desktop"
                self.inside.append(self.who)
                self.wallet = bool(text) and self.wallets.setdefault(self.who, text) == text and "a wallet that opens" not in self.lacks or "a wallet that is shut" in self.lacks
            else:
                self.wrong += 1
        elif self.at == "locked" and text == right:
            self.rounds += 1
            if "all keys" in self.lacks and self.rounds == 7 or "keys, again and again" in self.lacks and self.rounds % 2:
                self.moves -= 9
            elif not ("a lock that opens" in self.lacks and self.rounds == 7):
                self.at = "desktop"

    def ssh(self, command):
        if command == ec.BOOT_ID:
            return 0, f"start-{self.start}"
        if "date +%s%3N" in command:
            self.ssh("sudo loginctl lock-sessions")
            return 0, "900" if self.gone else "4000" if "a quick lock" in self.lacks else "1100"
        if "lab-pace.log | tail" in command:
            after = (30, 60, 380) if self.gone else (30, 440) if "a smooth lock" in self.lacks else (30, 50, 150, 170, 190, 210)
            return 0, "\n".join(f"[01:02:{3 + ms / 1000:09.6f}] {{Default Queue}} {what}" for ms, what in ((0, "wl_keyboard#30.key(6, 52, 42, 1)"), *((ms, "-> wl_surface#24.commit()") for ms in after)))
        if "org.freedesktop.Secret.Collection Locked" in command:
            return 0, f"b {str(not self.wallet).lower()}"
        if "org.tgos.SignIn Wallet" in command:
            return 0, f's "{"yes" if self.who in self.wallets or "a word on the wallet" in self.lacks else "no"}"'
        if command == ec.WHO_HAS_ONE:
            return 0, "tgos NP i 2\nlab-open NP i 2" if "a word on who has a password" in self.lacks else "tgos P i 0\nlab-open NP i 2\nroot P"
        if command == "sudo base64 -w0 /run/lab-keys":
            return 0, base64.b64encode(b"".join(struct.pack("qqHHi", 0, 0, *one) for n in range(self.moves) for one in ((4, 4, 458782), (1, 2, n % 2), (0, 0, 0)))).decode()
        if command == ec.HAS_ENDED:
            return 0, str(int(self.ends != ":" and "the lab's own hook" not in self.lacks))
        if "lab-ends" in command:
            self.ends = re.search(r"~/.lab-ends; (.*?) ;; esac", command)[1]
            return 0, ""
        if command == ec.HAS_THE_PAGES:
            return int(self.gone), "" if self.gone else "yes"
        if "/environ | tr" in command:
            return 0, f"LANG={self.language}.UTF-8"
        if got := re.search(r"grep -F 'tgos-([\w-]+): '", command):
            return 0, "\n".join(self.said[got[1]])
        if "PreselectedUser" in command:
            self.who = re.search(r"PreselectedUser=([\w-]+)", command)[1]
            if "SwitchToGreeter" in command:
                self.comes("sign-in")
            else:
                self.inside = []
        elif command == "sudo systemctl start plasmalogin.service":
            self.comes("sign-in")
        elif command == ec.SIGN_IN:
            return int(self.at != "sign-in"), ""
        elif "Shutdown.logout" in command:
            self.inside, self.at = [], ""
        elif "loginctl activate" in command:
            self.at, self.who = "locked", "tgos"
        elif command == "sudo loginctl lock-sessions":
            self.at = "locked"
            self.comes("lock")
        elif "org.kde.LogoutPrompt" in command:
            self.comes("power")
            self.asked = "restart" * ("promptReboot" in command)
        elif "-P Name -P Class" in command:
            return 0, f"{self.inside[-1]} user" if self.at == "desktop" else "plasmalogin greeter"
        elif "-p Class -p LockedHint" in command:
            return 0, {"sign-in": "LockedHint=no\nClass=greeter", "locked": "LockedHint=yes\nClass=user"}.get(self.at, "LockedHint=no\nClass=user")
        elif "kwin.VirtualKeyboard visible" in command:
            return 0, f"b {str(self.keyboard).lower()}"
        elif "authentication failure" in command:
            return 0, "\n".join(["Dec 25 plasmalogin-helper: pam_unix(plasmalogin:auth): authentication failure"] * self.wrong)
        elif "'lab-open:" in command:
            self.password["lab-open"] = ec.PASSWORD
        elif "chpasswd" in command and "zyzzyva9" in command:
            self.password["tgos"], self.letters = "zyzzyva9", "" if "a word about the letters" in self.lacks else "de"
        elif "chage -d 0" in command:
            self.old = command.split()[-1]
        elif "rm ~/.config/kxkbrc" in command:
            self.password, self.letters = {}, ""
        elif "org.tgos.SignIn Letters" in command:
            return 0, self.letters
        elif "umount" in command:
            self.gone = False
        elif "mount --bind" in command:
            self.gone = True
            return 0, "0"
        elif "kscreenlocker_g" in command:
            if "a lock that stays" in self.lacks:
                self.at = "desktop"
            self.comes("lock")
        elif command.startswith("sudo pkill -SEGV -u plasmalogin"):
            if "a new sign-in" in self.lacks:
                self.at, self.greeter = "", 0
            else:
                self.greeter += 1
        elif "set-locale LANG=" in command:
            self.language = "en_US" if "the language" in self.lacks else re.search(r"LANG=(\w+)", command)[1]
        elif "^QML_IMPORT_PATH=" in command:
            return int("KDE's page after a crash" not in self.lacks), ""
        elif command.startswith("sudo pgrep -u plasmalogin"):
            return 0, str(self.greeter or "")
        elif "rm /etc/pam.d/plasmalogin" in command:
            self.hung = "an end of the waiting" in self.lacks
            if not self.hung:
                self.comes("sign-in")
        elif "/etc/pam.d/plasmalogin" in command:
            self.hung = True
        elif "avc: +denied" in command:
            return 0, 'avc:  denied  { read } for comm="letters" name="x"' if "SELinux's yes" in self.lacks else ""
        elif "org/tgos/signin/|" in command:
            return 0, "      1 file:///usr/lib64/qt6/qml/org/tgos/signin/Front.qml:9: TypeError" if "a clean page" in self.lacks else ""
        elif "coredumpctl" in command:
            return 0, "SIGSEGV present /usr/libexec/plasma-login-greeter" if "a program that stays" in self.lacks else ""
        else:
            return None
        return 0, ""


SHUT, WALLET = "an-empty-or-a-wrong-password", "the-wallet-and-the-sign-in"
IN, FAILS, TWO, CARDS = "the-sign-in-and-the-lock", "a-sign-in-or-a-lock-that-fails", "the-sign-in-with-two-screens", "the-sign-in-with-two-graphics-cards"


@pytest.mark.parametrize("name, lacks, said", [
    (IN, "the page sign-in", "after the start the sign-in screen has TGOS's page"), (IN, "the page lock", "the lock is TGOS's page"), (IN, "four screens", "the screen has 3840x2160 points"),
    (IN, "the keys on the screen", "the button shows the keys"), (IN, "keys that go away", "and they go away again"), (IN, "in", "the right one opens the desktop"), (IN, "a lock that opens", "with the first password 19 times of 20"),
    (IN, "keys, again and again", "with the first password"),
    (IN, "the question", "Restart asks first while somebody else is signed in"), (IN, "a word about the letters", "the account has told the sign-in screen its keyboard layout"),
    (IN, "the letters", "a password that was set with a German keyboard opens the desktop"), (IN, "SELinux's yes", "SELinux refused nothing"), (IN, "a clean page", "nothing to complain of"),
    (IN, "a program that stays", "nothing has crashed"), (IN, "a button", "whose password was taken away has a button"), (IN, "a lock that waits", "the lock stays when a key wakes it"),
    (IN, "a field after the button", "the button opens nothing: the field comes"), (FAILS, "a way back", "the sign-in screen has KDE's own page: no page"), (FAILS, "KDE's page", "the password opens the desktop there"),
    (FAILS, "a lock that stays", "the PC stays locked"), (FAILS, "a new sign-in", "and there is a new one"), (FAILS, "a new sign-in", "it crashes again and again"), (FAILS, "a new sign-in", "its KWin crashes"),
    (FAILS, "an end of the waiting", "a password check never answers"), (FAILS, "a quick lock", "TGOS's lock stands after 4000 ms"), (FAILS, "a smooth lock", "the longest wait for one is 410 ms"),
    (FAILS, "KDE's page after a crash", "the new one has KDE's own page"), (IN, "the language", "the page comes with de_DE"), (TWO, "a restart with Return", "Restart on TGOS's page restarts the PC"),
    (FAILS, "a desktop after a late signal", "the kernel says late"), (FAILS, "the lab's own hook", "the kernel says late"), (FAILS, "a screen after a desktop that ended", "a desktop ends at once"),
    (SHUT, "a refusal of nothing: sign-in", "the sign-in (the page stands): Return alone opens nothing"), (SHUT, "a refusal of nothing: locked", "the lock (the page stands): Return alone opens nothing"),
    (SHUT, "a refusal of 111: sign-in", "the sign-in (KDE's own page): a wrong password opens nothing"), (SHUT, "a refusal of 111: locked", "the lock (KDE's own page): a wrong password opens nothing"),
    (SHUT, "in", "the password opens the desktop"), (SHUT, "a word on who has a password", "the system knows who has a password"), (SHUT, "the page lock", "the lock (the page stands): Return alone opens nothing"),
    (WALLET, "a wallet that opens", "a password: the desktop opens, and the wallet is shut"), (WALLET, "a wallet that is shut", "only the button pressed: the desktop opens, and the wallet is open"),
    (WALLET, "a word on the wallet", 'no wallet: the sign-in screen is told: s "yes"'), (WALLET, "in", "the desktop stays away"), (WALLET, "the page sign-in", "the wallet is open: KDE's own page"),
    (TWO, "a first try", "opens the desktop 7 times of 8"), (CARDS, "in", "opens the desktop 0 times of 8"),
])
def test_a_way_in_that_fails_does_not_pass(name, lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = WaysIn(v, monkeypatch, lacks)
    ec.CASES[name][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


def test_a_round_in_which_the_vm_lost_keys_is_done_once_more(tmp_path, monkeypatch):
    """QEMU drops keys while its VM stands still. The page never had the password then, and the record says so."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = WaysIn(v, monkeypatch, "all keys")
    ec.CASES[IN][0](v)
    said = (tmp_path / "case.txt").read_text()
    assert "+++ FAILED" not in said and "with the first password 20 times of 20" in said and "round 6: the VM got 13 of 22 moves of the keys" in said


def test_no_case_takes_a_name_that_another_one_uses():
    """All cases are in one file: a second value or helper under the same name would change the other case without a word."""
    body = ast.parse(Path(ec.__file__).read_text()).body
    names = collections.Counter([part.name for part in body if isinstance(part, (ast.FunctionDef, ast.ClassDef))]
                                + [name.id for part in body if isinstance(part, ast.Assign) for target in part.targets for name in ast.walk(target) if isinstance(name, ast.Name)])
    assert [name for name, times in names.items() if times > 1 and not name.startswith("_")] == []


class LoginScreen:
    """The PC's login screen. LACKS: the styles with which it takes no password, or "a screen", "the style that was chosen"."""

    def __init__(self, v, *lacks, monkeypatch=None):
        self.lacks, self.style, self.typed, self.opened = lacks, "", "", 0
        v.qmp = lambda what, **how: self.key(how["keys"][0]["data"])
        if monkeypatch:
            monkeypatch.setattr(ec, "Monitor", lambda path: type("Cable", (), {"size": lambda *_: None, "pull": lambda *_: None})())

    def key(self, name):
        self.typed = "" if name == "shift" else self.typed + name.replace("ret", "")
        if name == "ret" and self.typed == ec.PASSWORD and self.style not in self.lacks:
            self.opened += 1

    def ssh(self, command):
        if chosen := re.search(r"QT_STYLE_OVERRIDE=(\w+)", command):
            self.style = chosen[1]
        if "plasma-login-greeter" in command:
            return int("a screen" in self.lacks), ""
        if "/sys/class/drm/card*-Virtual-" in command:
            return 0, "card0-Virtual-1 connected\ncard1-Virtual-2 disconnected\nby-path card0 card1 renderD128 renderD129"
        if "/maps" in command:
            return 0, "breeze6.so" if self.style == "Breeze" or "the style that was chosen" in self.lacks else "tgos6.so"
        if "session opened for user" in command:
            return 0, str(self.opened)
        return None


class LosesTheFirst(LoginScreen):
    """After each start it loses the password so many times."""

    def __init__(self, v, times):
        super().__init__(v)
        self.v, self.times, self.lost = v, times, 0
        started = v.start
        v.start = lambda *a, **how: (started(*a, **how), setattr(self, "lost", 0), setattr(self, "opened", 0))

    def key(self, name):
        if name == "ret" and self.lost < self.times:
            self.lost, self.typed = self.lost + 1, ""
        super().key(name)


def test_a_desktop_that_ends_by_itself_does_not_pass(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = LoginScreen(v)
    there = iter(["1200", ""] * 4)
    monkeypatch.setattr(ec, "desktops_of", lambda *_: next(there).split())
    ec.CASES["a-password-typed-at-once"][0](v)
    text = (tmp_path / "case.txt").read_text()
    assert text.count("+++ FAILED: start") == 4 and "start by start: [1, 1, 1, 1]" in text


@pytest.mark.parametrize("times, took", ((0, "[1, 1, 1, 1]"), (2, "[3, 3, 3, 3]"), (5, "['never', 'never', 'never', 'never']")))
def test_a_password_that_is_lost_is_typed_again_and_counted(times, took, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = LosesTheFirst(v, times)
    ec.CASES["a-password-typed-at-once"][0](v)
    text = (tmp_path / "case.txt").read_text()
    assert f"start by start: {took}" in text and ("+++ FAILED" in text) == (times == 5)


@pytest.mark.parametrize("lacks, found", (((), []), (("TGOS",), ["TGOS 0 of 6; Breeze 6 of 6"]), (("Breeze",), ["TGOS 6 of 6; Breeze 0 of 6"]),
                                          (("a screen",), ["no login screen"]), (("the style that was chosen",), ["'breeze6.so', 'breeze6.so'"])))
def test_twelve_logins_with_both_styles(lacks, found, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = LoginScreen(v, *lacks)
    ec.CASES["the-login-screen-takes-the-password"][0](v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert len(failed) == len(found) and all(words in line for words, line in zip(found, failed)), failed


class Starts(LoginScreen):
    """The same after real starts. LACKS: "TGOS early" loses the first password of each start with that style, "TGOS" every one; "a field" has the login screen come later than the password, "TGOS slow"
    later than with the other style."""

    def __init__(self, v, *lacks):
        super().__init__(v, *lacks)
        self.v, self.tries = v, 0

    def key(self, name):
        super().key(name)
        if name == "ret":
            self.tries += 1
            if self.tries == 1 and f"{self.style} early" in self.lacks:
                self.opened = 0

    def ssh(self, command):
        if "QT_STYLE_OVERRIDE" in command:
            self.opened = self.tries = 0
        if command.startswith("cat /var/lib/lab-saw"):
            drawn, field = "breeze" if "the style that was chosen" in self.lacks else self.style.lower(), 17.5 if f"{self.style} slow" in self.lacks else 14.1
            return 0, f"{drawn}6.so 9.1\ngreeter 9.8\ndone 14.2\nkwin-starts 9.0\nkwin-ready 9.7\nfield {field}\ntyped {13.9 if 'a field' in self.lacks else 19.4}" if "times" not in self.lacks else "9.1"
        return super().ssh(command)


@pytest.mark.parametrize("lacks, found", (((), []), (("TGOS early",), ["TGOS 0 of 6; Breeze 6 of 6"]), (("TGOS",), ["TGOS 6 of 6 lost twice; Breeze 0 of 6", "TGOS 0 of 6; Breeze 6 of 6"]),
                                          (("Breeze early",), ["TGOS 6 of 6; Breeze 0 of 6"]), (("the style that was chosen",), ["the style that was chosen"]), (("TGOS early", "a field"), []),
                                          (("TGOS", "a field"), ["TGOS 6 of 6 lost twice"]), (("TGOS slow",), ["TGOS 8.5 s; Breeze 5.1 s"]), (("times",), ["the style that was chosen", "within a second"])))
def test_twelve_starts_with_the_password_typed_at_once(lacks, found, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Starts(v, *lacks)
    ec.CASES["a-password-typed-right-after-a-start"][0](v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert len(failed) == len(found) and all(words in line for words, line in zip(found, failed)), failed


class Programs:
    """The desktop and KDE's programs with TGOS's style. LACKS: what is wrong."""

    def __init__(self, v, monkeypatch, *lacks):
        self.lacks, self.light, self.broken, self.asks, self.typed, self.ended, self.wrong, self.large, self.answer = lacks, False, False, False, "", None, False, False, ""
        monkeypatch.setattr(ec, "Monitor", lambda path: type("Cable", (), {"size": lambda *_: None})())
        monkeypatch.setattr(ec, "keys", lambda v, pause, *names: self.keys(names))
        v.qmp = lambda what, **how: self.key(how["keys"][0]["data"])

    def keys(self, names):
        if names == ("esc",) and self.asks and "Escape" not in self.lacks:
            self.asks, self.ended = False, "127" if self.wrong else "126"
        elif names == ("esc",) and not self.asks and "a question that takes no" not in self.lacks:
            self.answer = "1"

    def window(self, program):
        """What a screen reader finds."""
        if program == "polkit" and self.asks:
            wide = 630 if self.broken != ("a control" in self.lacks) or "the look's password window" in self.lacks else 440
            return "\n".join((f"window|{wide}|184|Permission", "heading|80|424||" + ("Authentication is needed" if "everyday words" in self.lacks else "Enter your password") + " to run a program", *(() if "whose password" in self.lacks else ("label|80|277||Password of tgos",)),
                              *(("alert|16|424||That password didn't work. Try again.",) if self.wrong and "a word about a wrong password" not in self.lacks else ()), "button|340|424||OK"))
        if program == "portal" and "a question" not in self.lacks:
            cut = "cut" if self.large and "words that fit" in self.lacks else ""
            return f"window|440|248|Remote Control Requested\nheading|80|424||Allow it?\nlabel|16|{569 if cut else 424}|{cut}|It will be able to: Move the pointer\nbutton|340|424||Allow\nbutton|214|334||Deny"
        return ""

    def key(self, name):
        if name != "ret":
            self.typed = "" if name == "shift" else self.typed + name
            return
        right = self.typed == ec.PASSWORD and "the right password" not in self.lacks and not (self.broken and "the password without the style" in self.lacks)
        if self.asks and (right or "a wrong password" in self.lacks):
            self.asks, self.ended = False, "0"
        self.wrong = self.asks
        self.typed = ""

    def ssh(self, command):
        if "pkexec true" in command:
            self.asks, self.ended, self.typed, self.wrong = True, None, "", False
        if said := re.search(r"lab-window.py (\w+)", command):
            return 0, self.window(said[1])
        if "--key font" in command:
            self.large = "--delete" not in command
        if "lab-asks-control" in command:
            self.answer = ""
        if command == "cat ~/lab-answer":
            return 0, self.answer
        if "lab-asked 2>/dev/null" in command:
            return 0, self.ended or "asks"
        if "mount --bind" in command:
            self.broken = "a style that is damaged" not in self.lacks
        if "plasma-apply-lookandfeel" in command:
            self.light = "org.tgos.light" in command
        if command.startswith("grep -c 'not a plugin'"):
            return 0, str(int(self.broken))
        if asked := re.match(r"p=\$\(pgrep -x (\S+) ", command):
            if asked[1] in self.lacks or "Files without the style" in self.lacks and self.broken and asked[1] == "dolphin":
                return 0, "gone"
            return 0, "Breeze" if self.broken or "the style in light" in self.lacks and self.light and asked[1] == "kate" else "TGOS"
        if "lab-opens.py 7" in command:
            slow = 900 if "speed" in self.lacks else 590
            return 0, f"dolphin TGOS {slow} Breeze 540\nkonsole TGOS 550 Breeze 530" + ("" if "a time" in self.lacks else "\nkwrite TGOS 440 Breeze 410\nsystemsettings TGOS 1900 Breeze 1910")
        if r"\.qml:[0-9]+" in command:
            return 0, "      4 qrc:/qt/qml/org/kde/desktop/Button.qml:31: TypeError: Cannot read property 'x' of null" if "a file without errors" in self.lacks else "      1 qrc:/other/Thing.qml:3: TypeError: x"
        if "coredumpctl" in command:
            return 0, "Fri 2026-12-25 02:01:00 UTC 900 1000 1000 SIGSEGV present /usr/bin/dolphin 9.1M" if "a program that stays" in self.lacks or "a program that stays without the style" in self.lacks and self.broken else ""
        if "-x plasmashell" in command:
            return 0, "" if "a desktop without the style" in self.lacks and self.broken else "100"
        return None


class Apps(Look):
    """The same desktop with a new account's welcome and the programs of other makers."""

    STEPS = ["radio button|Light||{}|", "label|Light|||", "radio button|Dark||{}|", "label|Dark|||", "button|Next|||"], ["check box|Open Steam at sign-in||on|", "button|Next|||"], ["button|Open Setup Portal|||", "button|Done|||"]

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.step, self.steam, self.portal, self.page, self.app = 0, "Steam that waits" in lacks, False, False, False
        elsewhere = v.click
        monkeypatch.setattr(v, "click", lambda x, y: self.installs() if (x, y) == (1331, 183) else elsewhere(x, y))

    def installs(self):
        """A press of the mouse on the Store's button."""
        self.app = self.page and "an installation" not in self.lacks

    def reader(self, name, value):
        return "button|Cardwire|||" if not name and self.typed == "cardwire" and "one card" in self.lacks else super().reader(name, value)

    def keys(self, names):
        super().keys(names)
        if self.step == 0 and names in (("left",), ("right",)) and "a look that changes" not in self.lacks:
            self.light = names == ("left",)

    def in_app(self, which, name):
        if "welcome" not in which:
            buttons = ["Apps", "Overview", *["Install"] * ("azaar" in which and self.page)]
            return "True" if name else "" if any(x in self.lacks and x[1:] in which for x in ("disks", "firewall")) else "\n".join(f"button|{x}|||" for x in buttons)
        if self.step == 3:
            return "False" if name else ""
        if not name:
            return "\n".join(self.STEPS[self.step]).format("on" * self.light, "on" * (not self.light))
        if name in ("Next", "Done"):
            self.step += 1
            self.steam = self.steam or self.step == 3 and "Steam after it" not in self.lacks
        elif name == "Open Setup Portal":
            self.portal = "the button for the Portal" not in self.lacks
        return "True"

    def ssh(self, command):
        if asked := re.fullmatch(r"python3 -W ignore ~/lab-app-reader.py (?:'([^']*)'|(\S+)) ?(?:'(.*)'|(\w*)) ?", command):
            return 0, self.in_app(asked[1] or asked[2], asked[3] or asked[4])
        if command.startswith("grep -h") and "ColorScheme=" in command:
            return 0, "ColorScheme=TGOSLight" if self.light else "ColorScheme=TGOSDark"
        if "cat ~/.local/state/tgos/welcome" in command:
            return 0, ("done\nsteam.desktop" if self.steam else "done") if self.step == 3 else "waiting 1"
        if "rm -f ~/.config/autostart/steam.desktop" in command:
            self.steam = "a Steam that stays away" in self.lacks
            return 0, ""
        if command.startswith("pgrep -u tgos -fa"):
            return 0, "4711 /usr/bin/python3 /usr/bin/yafti_gtk.py" if "one window" in self.lacks and not self.step or self.step == 3 and self.steam else ""
        if command == "pgrep -u tgos -x steam":
            return int(not self.steam), ""
        if command.startswith("systemctl --user is-active app-steam@autostart.service"):
            return int(not self.steam), ""
        if command == "pgrep -u tgos -f '[y]afti_gtk.py'":
            return int(not self.portal), ""
        if command.startswith("pgrep -u tgos -f "):
            return int("a program that stays" in self.lacks and "disks" in command), ""
        if "appstream://" in command:
            self.page = "the page of a program" not in self.lacks
            return 0, ""
        if "flatpak info" in command:
            return int(not self.app), ""
        if "Theme pars" in command:
            return 0, "      2 Theme parsing error: gtk.css:12:3: 'corner' is not a valid property name" if "rules that can be read" in self.lacks else ""
        if command.startswith("coredumpctl"):
            return 0, "Thu 2026-12-24 18:35:01 UTC 2101 1000 1000 SIGSEGV present /usr/bin/bazaar 9.1M" if "a store that stays" in self.lacks else ""
        return super().ssh(command)


@pytest.mark.parametrize("lacks, said", [
    ("one window", "the welcome is there, and it is the only window, beside 4711"), ("a look that changes", "the keys choose Light, and the desktop changes at once"), ("Steam that waits", "the second page asks for Steam, which has not started yet"),
    ("the button for the Portal", "its button opens Setup Portal"), ("Steam after it", "after it Steam starts"), ("one card", "the start menu does not offer the choice between graphics cards"),
    ("disks", "disks opens"), ("a program that stays", "disks is still open after the change to light"), ("the page of a program", "the store opens the page of a program"), ("an installation", "a press on Install installs it"),
    ("rules that can be read", "no program has anything to say against the look"), ("a store that stays", "none of them has crashed"), ("a Steam that stays away", "nothing opens by itself anymore, but 4711"),
])
def test_a_first_sign_in_and_apps_that_lack_something_do_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Apps(v, monkeypatch, lacks)
    ec.CASES["the-apps-that-are-not-kdes"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


class Speed(Look):
    """The same desktop, and what bench/uiperf.py says of it."""

    def size(self, width, height):
        if "a size that is kept" not in self.lacks:
            super().size(width, height)

    def ssh(self, command):
        if command.endswith("uiperf.py cost"):
            return 0, json.dumps({"programs": {name: {"work_percent": 40.0 if "rest" in self.lacks else 0.1} for name in ("plasmashell", "kwin_wayland")}})
        if command.startswith("cat ") and command.endswith("speed.json"):
            names = [x["step"] for x in json.loads((REPO / "bench/ui/desktop.json").read_text())["steps"]][len(self.lacks) if "a step" in self.lacks else 0:]
            return 0, json.dumps({"steps": [{"step": x, "ok": "an answer" not in self.lacks, "first_ms": [30, 400 if "an answer" in self.lacks else 60]} for x in names]})
        if "uiperf.py alone" in command:
            assert command.endswith("; true"), "it ends with 1 when it found something, and the case wants to read what"
            return 0, "Traceback: no display" if "a count" in self.lacks else ("a word of systemd\n" + json.dumps({"behind_the_game": 953 if "a quiet bar" in self.lacks else 15, "ok": "a quiet bar" not in self.lacks}))
        return super().ssh(command)


@pytest.mark.parametrize("lacks, said", [("a size that is kept", "the screen has the size that the limits are for: 1280x800"), ("a quiet bar", "a game over the whole screen is left alone"), ("a count", "a game over the whole screen is left alone"), ("rest", "a desktop that nobody touches hardly works"), ("an answer", "start menu: open: first_ms [30, 400]"), ("a step", "every step was measured")])
def test_a_slow_desktop_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Speed(v, monkeypatch, lacks)
    ec.CASES["the-look-answers-at-once"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


class Windows:
    """KWin with TGOS's own frame around five windows. LACKS: what of it is not as it should be."""

    PLACES = {"A normal window": (640, 360), "A question": (360, 190), "A very long title": (420, 200), "Small": (150, 120), "\u05e9\u05dc\u05d5\u05dd": (420, 180)}

    def __init__(self, v, monkeypatch, *lacks):
        self.v, self.lacks, self.light, self.library, self.active, self.clock, self.at, self.held = v, lacks, False, "org.tgos.frame", "A normal window", 0, (0, 0), None
        self.windows = {name: [0, 0, *size] for name, size in self.PLACES.items()}
        self.big, self.full, self.changes, self.starts = "", False, 0, 0
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        monkeypatch.setattr(v, "screen", self.screen)
        monkeypatch.setattr(v, "qmp", self.qmp)

    def size(self, width, height):
        self.starts += 1

    def screen(self):
        way = "active" if self.active == "A question" else "inactive"
        color = {"active": b"\xff\xff\xff", "inactive": b"\xf3\xf5\xf8"}[way] if self.light else {"active": b"\x1a\x1c\x21", "inactive": b"\x20\x23\x2a"}[way]
        if "a picture that heals" in self.lacks and self.changes:
            color = b"\1\2\3"
        return 1920, 1080, color * (1920 * 1080)

    def qmp(self, command, events=(), **what):
        self.v.asked.append((command, what))
        for e in events:
            data = e["data"]
            if e["type"] == "abs":
                self.at = (round(data["value"] * 1919 / 32767), self.at[1]) if data["axis"] == "x" else (self.at[0], round(data["value"] * 1079 / 32767))
            elif e["type"] == "key" and data["key"]["data"] == "alt" and not data["down"] and "Alt+Tab" not in self.lacks:
                self.active = "Small"
            elif e["type"] == "btn" and data["down"]:
                self.held = next((n for n, (x, y, w, _) in reversed(sorted(self.windows.items(), key=lambda w: w[0] == self.active)) if x <= self.at[0] < x + w and y <= self.at[1] < y + 40), None)
                if self.at[1] == 700 and self.at[0] < 960 - 8 * ("a scroll bar beside another window" in self.lacks):
                    self.active = "A normal window"
            elif e["type"] == "btn" and self.held:
                if self.at[0] == 0 and "the left edge" not in self.lacks:
                    self.windows[self.held] = [0, 0, 960, 1028]
                if self.held == "Small" and "the cross" not in self.lacks:
                    del self.windows["Small"]

    def shown(self, name):
        frame = self.windows[name]
        if name == "A normal window":
            frame = {"Window Maximize": [0, 0, 1920, 1028], "Window Maximize Vertical": [60, 0, 640, 1028], "Window Quick Tile Left": [0, 0, 960, 1028]}.get(self.big, frame)
        bar = 30 if "the height" in self.lacks else 40
        if name == "A normal window" and self.full:
            frame, bar = [0, 0, 1920, 1080], 40 if "a game without a frame" in self.lacks else 0
        x, y, w, h = frame
        return json.dumps({"name": name, "frame": frame, "inside": [x, y + bar, w, h - bar], "full": self.full, "active": name == self.active, "minimized": False})

    def script(self, code):
        """What the case's own lines in KWin do."""
        if "say(JSON.stringify" in code:
            return "\n".join(self.shown(name) for name in self.windows)
        if at := re.search(r"const at = (\{.*?\});", code):
            for start, (x, y) in json.loads(at[1]).items():
                for name in self.windows:
                    if name.startswith(start):
                        self.windows[name] = [x, y, *((640, 360) if "width: 640" in code else self.windows[name][2:] if self.windows[name][2] != 960 else (640, 360))]
        elif "setMaximize" in code:
            self.changes += 1
            if "a window that stays" in self.lacks:
                self.windows["A normal window"] = [60, 60, 333, 360]
        elif "QTimer" in code:
            self.clock += 200 if self.library == "org.kde.breeze" or "a cheap frame" not in self.lacks else 900
        elif chosen := re.search(r"w\.caption(?: === |\.startsWith\()'([^']+)'", code):
            self.active = next(name for name in self.windows if name.startswith(chosen[1]))
        return ""

    def ssh(self, command):
        if script := re.match(r"echo (\S+) \| base64 -d > ~/lab-\d+\.js", command):
            return 0, self.script(base64.b64decode(script[1]).decode())
        if "activeEffects" in command:
            step = re.match(r"echo (\S+) \| base64 -d > ~/lab-step\.js", command)
            name = next(x for part, x in (("setMaximize", "maximize"), ("minimized", "squash"), ("fullScreen", "fullscreen"), ("", "scale")) if part in (base64.b64decode(step[1]).decode() if step else ""))
            return 0, "blur" if name in self.lacks else f"blur {name}"
        if command == "cp ~/lab-kwinrc ~/.config/kwinrc; qdbus-qt6 org.kde.KWin /KWin reconfigure; sleep 2":
            self.library = "org.tgos.frame"
            return 0, ""
        if "is-active lab-preview" in command:
            return 0, "failed" if "the preview" in self.lacks else "active"
        if "invokeShortcut" in command:
            name = re.search("invokeShortcut '([^']+)'", command)[1]
            if name == "Window Fullscreen":
                self.full = not self.full
            elif name == "Window Quick Tile Right":
                self.windows[self.active] = [960, 0, 960, 1028]
            else:
                self.big = "" if self.big == name else name
            return 0, ""
        if "supportInformation" in command:
            gone = self.starts > 1 and "the way back" not in self.lacks or "the frame" in self.lacks
            return 0, "org.kde.breeze" if gone else self.library
        if "loadedEffects" in command:
            return 0, json.dumps({"type": "as", "data": ["blur", "scale", "squash", "fullscreen", "fadingpopups", *["maximize"] * ("movement" not in self.lacks)]})
        if "plasma-apply-lookandfeel" in command:
            self.light = "light" in command and "light" not in self.lacks
            self.library = "org.tgos.frame" if "a choice that stays" in self.lacks else self.library
            return 0, ""
        if chosen := re.search(r"--key library (org\S+);", command):
            self.library = chosen[1]
            return 0, ""
        if "print ($14 + $15)" in command:
            return 0, str(self.clock)
        if "grep -viE 'lab-" in command:
            return 0, "      1 file:///usr/share/kwin/outline/plasma/outline.qml:3: Type Window unavailable" if "a quiet log" in self.lacks else ""
        if "NRestarts --value plasma-kwin_wayland" in command:
            return 0, "Thu 2026-12-24 18:35:01 UTC 2101 1000 1000 SIGSEGV present /usr/bin/kwin_wayland 9.1M" if "a KWin that stays" in self.lacks else ""
        if "-x plasmashell" in command:
            return 0, "100"
        return None


class Dragged:
    """Three windows of one color each, and the red one is dragged over the others. LACKS: what of the picture is not as it should be."""

    def __init__(self, v, monkeypatch, *lacks):
        self.lacks, self.at, self.red, self.held, self.left, self.welcomed = lacks, (0, 0), [1097, 0, 1097, 1130], None, [], False
        monkeypatch.setattr(ec, "BIG", (384, 216))                            # a tenth of the real one each way, or the test takes minutes
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        monkeypatch.setattr(v, "screen", self.screen)
        monkeypatch.setattr(v, "qmp", self.qmp)

    def size(self, width, height):
        pass

    def screen(self):
        data = bytearray(b"\x00\xaa\x00" * (384 * 216))
        for x, y, w, h in [] if "a red window" in self.lacks else [*self.left, self.red]:
            left, right = (min(max(round(a * 0.175), 0), 384) for a in (x, x + w))
            for row in range(max(round(y * 0.175), 0), min(round((y + h) * 0.175), 216)):
                data[3 * (row * 384 + left):3 * (row * 384 + right)] = b"\xff\x00\x00" * (right - left)
        return 384, 216, bytes(data)

    def qmp(self, command, events=(), **what):
        for e in events:
            data = e["data"]
            if e["type"] == "abs":
                self.at = (data["value"] / 32767 * 2194, self.at[1]) if data["axis"] == "x" else (self.at[0], data["value"] / 32767 * 1234)
            else:
                self.held = (self.at[0] - self.red[0], self.at[1] - self.red[1]) if data["down"] else None
        if self.held and "a drag that moves it" not in self.lacks:
            if "a clean way" in self.lacks:
                self.left.append([*self.red[:2], 720, 430])                   # every place where it was stays red
            self.red = [self.at[0] - self.held[0], self.at[1] - self.held[1], 720, 430]
            if "a clean rest" in self.lacks or not self.welcomed:              # behind the three windows the welcome keeps a line of what lay over it (KI-622)
                self.left = [[self.red[0] - 12, self.red[1], 12, 430]]        # a strip beside it, too narrow to be seen as more than an edge

    def ssh(self, command):
        self.welcomed |= "echo done > ~/.local/state/tgos/welcome" in command
        if script := re.match(r"echo (\S+) \| base64 -d > ~/lab-\d+\.js", command):
            code = base64.b64decode(script[1]).decode()
            if "say(JSON.stringify" in code:
                return 0, json.dumps({"name": "Red", "frame": [round(x) for x in self.red], "inside": [0, 0, 1, 1], "full": False, "active": True, "minimized": False})
            self.red, self.left = [300, 200, 720, 430] if "a place beside the others" in self.lacks else [1097, 0, 1097, 1130], []
            return 0, ""
        if "highlightwindow" in command:
            self.left = []
            return 0, ""
        if "kscreen-doctor -o" in command:
            return 0, "Geometry: 0,0 2194x1234\nScale: " + ("1" if "175 %" in self.lacks else "1.75") + "\nICC profile: " + ("incapable" if "a color profile" in self.lacks else "/usr/share/color/icc/colord/AdobeRGB1998.icc")
        if "ls /usr/share/color" in command:
            return 0, "/usr/share/color/icc/colord/AdobeRGB1998.icc"
        return (0, "100") if "-x plasmashell" in command else None


class Messages:
    """The desktop with the notices of TGOS's look, as a screen reader finds it. LACKS: what of them does not work."""

    def __init__(self, v, monkeypatch, *lacks):
        self.lacks, self.shows, self.there, self.kept, self.said, self.panel, self.typed, self.at = lacks, (1920, 1080), [], [], [], False, None, 0
        self.game, self.work, self.held, self.over, self.copies, self.time = False, False, 0, 0, False, 1000.0
        self.plays, self.bar = False, "100"
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        monkeypatch.setattr(ec, "press_without_end", lambda *a: None)
        monkeypatch.setattr(ec, "keys", lambda v, pause, *names: self.keys(names))
        monkeypatch.setattr(v, "screen", lambda: (*self.shows, b""))
        monkeypatch.setattr(v, "message", lambda before: self.over)
        monkeypatch.setattr(v, "click", lambda x, y: setattr(self, "panel", (x, y) == (self.shows[0] - 80, self.shows[1] - 34)))

    def size(self, width, height):
        self.shows = width, height

    def keys(self, names):
        if names == ("esc",):
            self.panel = self.panel and "a panel that closes" in self.lacks
        elif names == ("delete",) and "the keyboard" not in self.lacks:
            self.kept.pop()
        elif names == ("ret",):
            self.said.append((self.time, "NotificationReplied", 2, self.typed if "the answer" not in self.lacks else ""))
        elif self.typed is not None:
            self.typed += names[0]

    def reader(self, name):
        note = next((n for n in self.there if name in n[5]), None)
        if name == "Reply":
            self.typed = ""
        elif name == "Clear" and "clearing" not in self.lacks:
            self.kept = []
        elif name == "Cancel":
            self.copies = "a copy that ends" in self.lacks
        elif note:
            self.said.append((self.time, "ActionInvoked", 1, note[5][note[5].index(name) - 1]))
            self.there = [n for n in self.there if n is not note or "a notice that goes" in self.lacks]
        elif not name:
            lines = [x for n in self.there for x in (f"notification|{n[3]}|{n[4]}||", *(f"button|{b}|||" for b in n[5][1::2]))]
            if self.plays:
                lines.append("button|A song|||")
                self.plays = "a player that goes" in self.lacks
            if self.copies and "a copy" not in self.lacks:
                lines += "notification|Copying|||", "progress bar|12%|||", "button|Cancel|||"
            if self.panel:
                lines += ["button|Clear|||", *(f"notification|{n[3]}|{n[4]}||" for n in self.kept)] if self.kept else ["label|No unread notifications|||"]
                lines += [] if "the calendar" in self.lacks and len(self.kept) > (100 if self.shows[0] == 1920 else 3) else ["button|Next Month|||"]
            return "\n".join(lines)
        return "True"

    def notify(self, notes):
        for n in notes:
            self.time += n[0]
            self.said.append((self.time, "sent", n[3], 1))
            waits = self.game and not self.work and n[6].get("urgency") != 2 and "the game" not in self.lacks
            behind = self.work and "two screens" in self.lacks
            self.held += waits
            self.over = self.over if waits or behind else 90
            self.kept.append(n)
            if n[7] == 0 and not waits:
                self.there.append(n)
            if n[3] == "Clicked by mistake":
                self.there.remove(n)
                self.said.append((self.time + (0.05 if "the first moment" in self.lacks else 0.6), "ActionInvoked", 3, "default"))

    def ssh(self, command):
        if asked := re.fullmatch(r"python3 -W ignore ~/lab-reader.py ?(?:'(.*)'|(\w*)) ?", command):
            return 0, self.reader(asked[1] or asked[2])
        if command == "echo $HOME":
            return 0, "/var/home/lab"
        if command.startswith("systemctl --user stop"):
            ends, start = command.split(";")[0], command.rsplit("; ", 1)[-1] if "systemd-run" in command else ""
            if "lab-game" in ends and not start:
                self.game, self.over = False, 0
                self.there.append([0, "", "", f"{self.held} notifications were received while Do Not Disturb was active." if "the word after the game" not in self.lacks else "Hello", "", [], {}, 0])
            if "lab-sender" in ends:
                self.there = [[*n[:5], n[5] if "a program that quits" in self.lacks else [], *n[6:]] for n in self.there]
            if start:
                words = shlex.split(start)
                self.game, self.over = self.game or "full" in words, 0 if "full" in words else self.over
                self.copies = self.copies or "dolphin" in words
                if "lab-players.py" in start:
                    self.plays = "the player" not in self.lacks
                    self.bar = "200" if "the second player" in self.lacks and int(words[-2]) > 1 else self.bar
                if "lab-sender.py" in start:
                    self.notify(json.loads(words[-1]))
            return 0, ""
        if "lab-place.js" in command:
            self.work = "lab-work" in command and "if (true)" in command
            self.over = 0
            return 0, ""
        if command == "cat ~/lab-said 2>/dev/null":
            return 0, "\n".join(map(json.dumps, self.said))
        if command.startswith("rm -f ~/lab-said"):
            self.said = []
            return 0, ""
        if command == "test -e ~/Holiday.mkv && echo there":
            return (0, "there") if self.copies else (1, "")
        if command.startswith("stat -c %s ~/Holiday.mkv.part"):
            return 0, "9420800"
        if "lab-noticeperf.py" in command and "systemd-run" in command:
            self.kept += [[0, "", "", f"Notice {n}", "", [], {}, 5000] for n in range(142)]
            self.there = []
            return 0, "100 notices: the desktop stood still for 900 ms, the limit is 250" if "a quick desktop" in self.lacks else "within the limits"
        if "kscreen-doctor" in command:
            return 0, "1" if "the second screen" in self.lacks else "2"
        if "-t plasmashell -t kwin_wayland" in command:
            return 0, "      3 file:///usr/lib64/qt6/qml/org/tgos/notices/Card.qml:12: TypeError: Cannot read property 'x' of null" if "a quiet log" in self.lacks else ""
        if "-p NRestarts --value plasma-plasmashell.service" in command:
            return 0, "Thu 2026-12-24 18:35:01 UTC 2101 1000 1000 SIGSEGV present /usr/bin/plasmashell 9.1M" if "a desktop that stays" in self.lacks else ""
        if "-x plasmashell" in command:
            return 0, self.bar
        return None


@pytest.mark.parametrize("lacks, said", [
    ("the frame", "KWin has loaded the frame of the look: org.kde.breeze"), ("movement", "but not by maximize"), ("the height", "has a title bar of 40"), ("a game without a frame", "a window has no frame, so nothing of ours runs for a game"),
    ("a picture that heals", "after sixty changes in three seconds the window looks as before"), ("a window that stays", "after sixty changes in three seconds the window looks as before"), ("Alt+Tab", "Alt+Tab goes to another window"),
    ("the left edge", "takes the left half"), ("a scroll bar beside another window", "6 points before the dividing line"), ("the cross", "a press on the cross closes the window"), ("light", "the title bars of open windows change with light and dark"), ("a cheap frame", "200 changes of its size cost KWin no more"),
    *((motion, "each of these runs while its step is under way") for motion in ("maximize", "squash", "fullscreen", "scale")), ("the preview", "the settings can show a preview of Alt+Tab"),
    ("a choice that stays", "somebody who has chosen another frame keeps it"),
    ("a quiet log", "KWin has nothing to say against the look's files"), ("a KWin that stays", "KWin has run from the login to now"), ("the way back", "and the windows have KDE's own"),
])
def test_windows_that_are_not_as_designed_do_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Windows(v, monkeypatch, lacks)
    ec.CASES["the-windows-of-the-look"][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    assert any(said in line for line in failed), failed


@pytest.mark.parametrize("lacks, said", [
    ("a clean way", "in none of them there is red beside the window"), ("a clean way", "at rest nothing of it is left"), ("a clean rest", "at rest nothing of it is left"), ("a red window", "the red window was seen in 0 pictures"),
    ("175 %", "the screen has 384 by 216 points"), ("a color profile", "the screen has the color profile"),
    ("a drag that moves it", "each drag takes the red window out of its place"), ("a place beside the others", "each drag takes the red window out of its place"),
])
def test_a_window_that_leaves_a_trail_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Dragged(v, monkeypatch, lacks)
    ec.CASES["a-dragged-window-leaves-no-trail"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


@pytest.mark.parametrize("lacks, said", [
    ("plasmashell", "dark: the desktop itself has loaded the look's style"), ("konsole", "dark: every program is open and draws with it"), ("the style in light", "light: every program is open and draws with it"),
    ("a wrong password", "after a wrong password the question stays and says so: 0"), ("a word about a wrong password", "after a wrong password the question stays and says so: asks"),
    ("the look's password window", "the question for the password is the look's own window: 630"), ("whose password", "it says whose password it wants"), ("everyday words", "and what for, in everyday words"), ("a control", "the question for the password is KDE's: 440"),
    ("a question", "another program asks for remote control (english), and no word is cut: 0"), ("words that fit", "another program asks for remote control (german-large-letters), and no word is cut"),
    ("a question that takes no", "Escape says no: "), ("Escape", "Escape says no, and the program stays without the rights: asks"), ("the right password", "the right password lets the program go on: asks"),
    ("speed", "programs open as fast as with KDE's style"), ("a time", "programs open as fast as with KDE's style"), ("a file without errors", "none of the QML files that the look has changed says an error"),
    ("a program that stays", "no program has crashed"), ("a desktop without the style", "the desktop is open all the same"), ("a style that is damaged", "(the file is not the style)"),
    ("Files without the style", "and everything draws with KDE's"), ("the password without the style", "and the administrator's password still works: asks"), ("a program that stays without the style", "and no program has crashed"),
])
def test_programs_that_the_style_does_not_fit_do_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Programs(v, monkeypatch, lacks)
    ec.CASES["the-look-of-the-programs"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


@pytest.mark.parametrize("lacks, said", [
    ("a notice that goes", "and the notice goes"), ("the answer", "what is typed into a notice reaches the program"), ("the first moment", "a new notice opens only after it could be seen: 0.05 s"), ("a copy", "a real copy has a notice"),
    ("a copy that ends", "Cancel ends the copy"), ("a program that quits", "without buttons that would do nothing"), ("the game", "none of ten notices is on a game"), ("the word after the game", "one notice says that ten came"),
    ("a quick desktop", "do not stop the desktop"), ("the calendar", "the list and the whole calendar"), ("the calendar", "on a screen of 1280x720"), ("clearing", "Clear empties the list"), ("a panel that closes", "Escape closes the panel"),
    ("the keyboard", "Delete closes it"), ("a quiet log", "nothing to say against these files"), ("a desktop that stays", "no program of the desktop has crashed"),
    ("two screens", "it lies above the game"), ("the game", "a notice waits while the game is played"), ("the second screen", "1 screens are on"),
])
def test_notices_that_do_something_wrong_do_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Messages(v, monkeypatch, lacks)
    ec.CASES["a-game-on-one-screen-and-work-on-the-other" if said.startswith(("it lies", "a notice waits", "1 screens")) else "the-notices-of-the-look"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


@pytest.mark.parametrize("lacks, said", [
    ("the player", "the player is in the tray"), ("a player that goes", "it is gone with its program"), ("the second player", "the same bar is there after twenty more players: 100, now 200"), ("a desktop that stays", "no program of the desktop has crashed"),
])
def test_a_bar_that_a_player_ends_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Messages(v, monkeypatch, lacks)
    ec.CASES["media-players-that-come-and-go"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


class AtTheBar(Messages):
    """The same desktop, for what opens at the bar and over it. A part says what a screen reader finds (`shown`, and `inside` for the windows of other programs), and what a press, a key and a click do."""

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.v, self.light, self.windows, self.sent = v, False, [], []
        (v.dir / "run").mkdir(exist_ok=True)
        monkeypatch.setattr(v, "click", self.click)
        monkeypatch.setattr(v, "qmp", self.qmp)
        monkeypatch.setattr(ec, "windows_of", lambda v: {title: {"frame": [500, 100, 900, 640], "inside": [500, 142, 900, 598], "active": n == len(self.windows) - 1} for n, title in enumerate(self.windows)})

    def has(self, what):
        return what not in self.lacks

    def shown(self):
        return {}

    def inside(self, which):
        return {}

    def press(self, name):
        """What a press on NAME does."""

    def click(self, x, y):
        """With the mouse: `where` has put the pointer on something, or it is at a place in the bar."""

    def qmp(self, command, **what):
        """A device comes or goes, or a finger touches the screen."""

    def ssh(self, command):
        if asked := re.fullmatch(r"python3 -W ignore ~/lab-(reader|app-reader|where)\.py ?(.*)", command):
            words = shlex.split(asked[2])
            which = words.pop(0) if asked[1] == "app-reader" else ""
            now = self.inside(which) if which else {**self.shown(), **(self.inside("") if asked[1] == "where" else {})}
            if asked[1] == "where":
                self.pointed = words[0] if words[0] in now else ""
                return 0, "20 10 40 30" if self.pointed else ""
            if not words:
                return 0, "\n".join(f"{kind}|{name}|{more}||" for name, (kind, more) in now.items())
            if words[0] not in now:
                return 0, "False"
            self.press(words[0])
            return 0, "True"
        if "plasma-apply-lookandfeel" in command:
            self.light = "light" in command
            return 0, ""
        return super().ssh(command)


def buttons(*what):
    return {x: ("button", "") for x in what}


class SmallWindows(AtTheBar):
    """Copies, emoji, a sign with a menu, and a player that is heard."""

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.sign, self.open, self.menu, self.list, self.pasted, self.plays, self.written, self.pointed, self.chosen = False, "", 0, [], "", "", "", "", ""
        self.sound = v.dir / "run/heard.wav"
        self.sound.write_bytes(bytes(44))
        self.beep, self.secret = 0, False
        monkeypatch.setattr(ec, "wait", self.passes)

    def passes(self, seconds):
        loud = self.beep or (900 if self.plays == "Playing" and self.has("a song") else 0) or (0 if self.has("silence") else 5)
        self.sound.write_bytes(self.sound.read_bytes() + struct.pack("<h", loud) * 100)
        self.beep = 0

    def shown(self):
        now = buttons("Show hidden icons", *["Harbor Sync"] * self.sign, *["Night Drive"] * bool(self.plays))
        if self.open == "hidden":
            now |= {"Hidden Icons": ("label", ""), **buttons("Clipboard", *["Disks & Devices"] * self.has("devices"))}
        if self.open == "clipboard":
            now |= {**buttons("Clear Secret Data", "Clear History"), **{x: ("list item", "") for x in self.list if self.has("a search") is False or self.written in x.lower()}}
        if self.open == "player":
            now |= {"Night Drive – The Lab": ("label", ""), **buttons("Pause" if self.plays == "Playing" else "Play", *["Next Track"] * self.has("its buttons"))}
        return now

    def inside(self, which):
        return {"Smileys and Emotion": ("page tab", "")} if self.open == "emoji" and self.has("emoji") else {}

    def click(self, x, y):
        self.open = {"Harbor Sync": "menu", "Show hidden icons": "hidden", "Night Drive": "player"}.get(self.pointed, "")
        self.menu = 0

    def press(self, name):
        if name in ("Pause", "Play"):
            self.plays = {"Pause": "Paused" if self.has("a pause") else "Playing", "Play": "Playing" if self.has("a way on") else "Paused"}[name]

    def keys(self, names):
        if names == ("esc",):
            self.open = self.open if self.open == "hidden" and not self.has("Escape") or self.open == "emoji" and not self.has("Escape in emoji") else ""
        elif names[0] == "meta_l":
            self.open, self.written = {"v": "clipboard", "dot": "emoji"}[names[1]], ""
        elif names == ("down",):
            self.menu += 1
        elif names == ("ret",) and self.open == "menu":
            self.chosen, self.open = "chosen: Sync now" if self.has("a menu") else "", ""
        elif names == ("ret",) and self.open == "clipboard":
            taken = self.has("a line right after a password") if self.secret else self.has("a line that is taken")
            self.pasted, self.open, self.secret = self.written and next(x for x in self.list if self.written in x.lower()) if taken else "", "" if self.has("a list that closes") else self.open, False
        elif names == ("ret",):
            self.pasted = "\N{SLICE OF PIZZA}" if self.written == "pizza" and self.has("a copy of it") else ""
        elif names == ("delete",):
            self.list = [x for x in self.list if x != self.pasted] if self.has("a way out") else self.list
        elif names == ("volumeup",):
            self.beep = 3000 * self.has("sounds")
        elif len(names[0]) == 1:
            self.written += names[0]

    def ssh(self, command):
        if "--unit=lab-copy" in command:
            self.secret = "--sensitive" in command
            if "--sensitive" not in command or not self.has("a secret that stays one"):
                self.list = [shlex.split(command)[-1] if "wl-copy --foreground" in command and "--type" not in command else "photo", *self.list]
            return 0, ""
        if "--unit=lab-sync" in command:
            self.sign = self.has("a sign")
            return 0, ""
        if "stop lab-sync" in command:
            self.sign = not self.has("a sign that goes")
            return 0, ""
        if "--unit=lab-elisa" in command:
            self.plays = "Playing" if self.has("a player") else ""
            return 0, ""
        if "stop lab-elisa" in command:
            self.plays = "" if self.has("a player that goes") else "Paused"
            return 0, ""
        for ask, answer in (("-u lab-sync | grep ^chosen", self.chosen), ("wl-paste", self.pasted), ("PlaybackStatus", f's "{self.plays}"')):
            if ask in command:
                return 0, answer
        if "grep -rqs hunter2-secret" in command:
            return int(self.has("a secret that is not kept")), ""
        if "pgrep -f '[p]lasma-emojier'" in command:
            return int(self.open != "emoji"), ""
        return super().ssh(command)


class Stick(AtTheBar):
    """A stick that can be plugged in and pulled out."""

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.plugged = self.mounted = self.read = self.safe = self.told = self.list = False
        self.windows, self.since = [], 0
        monkeypatch.setattr(ec, "wait", self.passes)

    def passes(self, seconds):
        self.since += seconds
        self.told = self.told and (seconds < 10 or not self.has("a message that goes"))

    def shown(self):
        line = "Used by sleep" * self.has("the name of the program") if self.read and self.asked else "It can be pulled out safely" * self.has("a word at the end") if self.safe else "120 MB free of 256 MB" * self.has("how much room")
        there = self.plugged and (self.told or self.list) and self.has("a message") and not (self.safe and self.since > 4) or not self.has("a list that forgets") and self.list
        told = self.told and not self.list and self.has("one place")
        more = {"USB Device Detected": ("notification", "")} if self.told and not self.has("room for it") else {}
        return {**buttons("Disks & Devices"), **more, **({"HOLIDAY": ("icon", "")} if self.plugged and not there else {} if not there else {"HOLIDAY": ("notification", "Open in File Manager")} if told else {"HOLIDAY": ("button", line), "Safely Remove": ("button", "")})}

    pointed, asked = "", False

    def click(self, x, y):
        if (x, y) == ec.ITS_TITLE:
            self.press("HOLIDAY")
        self.list = self.pointed == "Disks & Devices"

    def keys(self, names):
        self.list = False

    def qmp(self, command, **what):
        self.plugged = command == "device_add"
        self.told, self.safe, self.asked = self.plugged, False, False
        self.mounted = command == "device_add" and not self.has("a stick that nobody opened") or command == "device_del" and self.mounted and not self.has("a clean end")
        if command == "device_add" and not self.has("the keyboard"):
            self.windows.append("a message")

    def press(self, name):
        if name == "HOLIDAY":
            self.mounted = self.has("a way in")
            self.windows = [*self.windows, "HOLIDAY — Files"]
        else:
            self.asked, self.since = True, 0
            self.mounted = self.mounted and (self.read and self.has("care") or not self.has("a way out"))
            self.safe = not self.mounted

    def ssh(self, command):
        if command.startswith("findmnt"):
            return (0, "/run/media/tgos/HOLIDAY") if self.mounted else (1, "")
        if "--unit=lab-work" in command:
            self.windows = ["lab-work"]
            return 0, ""
        if "--unit=lab-reads" in command:
            self.read = True
            return 0, ""
        if "stop lab-reads" in command:
            self.read = False
            return 0, ""
        return super().ssh(command)


class Drives(AtTheBar):
    """Sticks and a card with their icons on the desktop, and the window of tgos-drives. WINDOW is the page that it shows, for the drive ON."""

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.plugged, self.names, self.open, self.window, self.on, self.stale = [], {"boot": "GPARTED", "plain": "2 GB USB", "blank": "1 GB USB", "card": "PHOTOS"}, {}, "", "", []
        self.reads = self.locked = self.touched = False
        self.letter = self.new = ""
        monkeypatch.setattr(ec, "run", self.host)
        monkeypatch.setattr(ec, "wait", lambda seconds: None)
        monkeypatch.setattr(v, "cut", self.cut)

    def host(self, *cmd, **more):
        words = [str(c) for c in cmd]
        out = f"{'other' if self.touched and Path(words[-1]).stem == 'plain' else 'same'} x" if words[0] == "sha256sum" else "whole" if words[0] == "bash" and ("mtype" not in words[2] or self.has("a copy that stays")) else "torn" if words[0] == "bash" else ""
        return subprocess.CompletedProcess(words, 0, out)

    def cut(self):
        self.stale = self.icons() if self.has("a file that is left") else []
        self.plugged, self.open, self.window = [], {}, ""

    def icons(self):
        return sorted([self.names[x] for x in self.plugged] + self.stale)

    def qmp(self, command, **what):
        name = what.get("node-name") or what.get("id")
        if command in ("device_add", "blockdev-insert-medium") and (name != "card" or self.has("an icon for a card")) and (name != "blank" or self.locked or self.has("an icon for a blank stick")):
            self.plugged.append(name)
            if self.has("care") is False:
                self.open[name] = "vfat"
        elif command in ("device_del", "blockdev-remove-medium") and name in self.plugged:
            self.plugged.remove(name)
            self.stale += [self.names[name]] if name == "blank" and self.locked and self.open and not self.has("an end without a word") or name == "plain" and not self.has("an end of an icon") else []
            self.open = {k: x for k, x in self.open.items() if k != name or not self.has("nothing left open")}

    def shown(self):
        return {x: ("canvas", "") for x in self.icons() if self.has("icons") and x != "PHOTOS"}

    def click(self, x, y):
        """On the icon of the boot stick."""

    def opens(self, name):
        self.open[name] = "ext4" if name == "blank" else "vfat"
        self.names["blank"] = "PRIVATE" if name == "blank" and self.has("the name of what is inside") else self.names["blank"]
        self.touched = not self.has("care for the other stick")
        self.windows.append(f"{'PRIVATE' if name == 'blank' else self.names[name]} — Files")

    def keys(self, names):
        if names == ("esc",):
            self.windows = [x for x in self.windows if "Exists" not in x]
        elif names == ("ret",) and self.has("a way in"):
            self.opens("boot")
        elif names[-1] == "ret":
            if "".join(names[:-1]) == "holiday" and self.has("the right password"):
                self.opens("blank")
            elif self.has("a word about a wrong password"):
                self.window = "wrong"

    def eject(self):
        if self.reads and self.has("care for what is open"):
            self.window = "in use" if self.has("the name of the program") else "in use by one"
        elif self.has("an ejector"):
            self.open.pop(self.on, None)
            self.plugged, self.window = [x for x in self.plugged if x != self.on], "out" * (self.on == "boot")

    def pages(self):
        if not self.window:
            return {}
        name = self.names.get(self.on, "")
        text = {"in use": (f"“{name}” is still in use", "sleep has files on it open. Close it and try again.", "Eject", "Close"), "in use by one": (f"“{name}” is still in use", "A program has files on it open.", "Eject", "Close"),
                "nothing": ("TGOS finds nothing on this 1 GB USB drive", "If it's new, format it in Disks.", "Close"), "out": (f"“{name}” can be taken out now", "Everything is written.", "Close"),
                "wrong": ("“1 GB USB” can't be opened", "That isn't its password.", "Try Again", "Close")}[self.window]
        return {x: ("button" if x in ("Eject", "Close", "Try Again") else "label", "") for x in text}

    def ssh(self, command):
        if asked := re.fullmatch(r"python3 -W ignore ~/lab-app-reader\.py '\[t\]gos-drives \(open\|eject\|format\)' ?(.*?) *", command):
            words = shlex.split(asked[1])
            if words:
                self.window = ""
                if words[0] == "Eject":
                    self.eject()
                return 0, "True"
            return 0, "\n".join(f"{kind}|{name}|{more}||" for name, (kind, more) in self.pages().items())
        if command.startswith("for f in ~/Desktop/*; do grep -qs ^X-TGOS-Drive="):
            return 0, "\n".join([*(self.icons() if self.has("icons") else []), *(x for x in self.open if "findmnt" in command)])
        if "pgrep -fc '[t]gos-drives watch'" in command:
            return 0, str(int(bool(self.plugged) or not self.has("a quiet PC")))
        if command.startswith("findmnt -nro TARGET,FSTYPE"):
            return 0, "\n".join(f"/run/media/tgos/{'PRIVATE' if x == 'blank' else self.names[x]} {kind}" for x, kind in sorted(self.open.items()))
        if command.startswith("lsblk -dnrbo"):
            return 0, "/dev/mmcblk0" if "| grep mmcblk" in command else "/dev/sda" if f"== {4 << 30} " in command else "/dev/sdb"
        if command.startswith("lsblk -nro TYPE"):
            return 0, "0"
        if "sudo chpasswd" in command:                               # somebody signs in soon
            self.stale = self.stale if not self.has("a clean start") else []
        if "cryptsetup luksFormat" in command:
            self.locked = True
            return 0, ""
        if command.startswith("echo ") and command.endswith("> ~/lab-letter.txt"):
            self.new = command.split()[1]
            return 0, ""
        if "lab-letter.txt 2>/dev/null" in command:
            return 0, self.letter
        if "systemctl --user stop tgos-drives" in command and not self.has("an icon that keeps its place"):
            self.names["plain"] = ""
        if "systemctl --user start tgos-drives" in command:
            self.names["plain"] = "2 GB USB"
        if "avc: " in command:
            return 0, "avc: denied" * (not self.has("peace with SELinux"))
        if "--unit=lab-reads" in command or "stop lab-reads" in command:
            self.reads = "--unit" in command
            return 0, ""
        if asked := re.search(r"--unit=lab-(open|eject) /usr/libexec/tgos/tgos-drives \w+ (/dev/\w+)", command):
            what, self.on = asked[1], {"/dev/mmcblk0": "card", "/dev/sda": "boot", "/dev/sdb": "plain" if "plain" in self.plugged else "blank"}[asked[2]]
            if what == "eject":
                self.eject()
            elif self.on == "boot":
                if self.letter and self.has("a question before it replaces"):
                    self.windows.append("File Already Exists")
                elif self.has("a way onto it"):
                    self.letter = self.new
            elif self.on == "blank" and not self.locked:
                self.window = "nothing"
            elif self.on == "card" and self.has("a way into a card"):
                self.opens("card")
            return 0, ""
        return super().ssh(command)


class Presses(AtTheBar):
    """Notices that a mouse presses on. `opens` is what the one in the corner leads to."""
    WINDOWS = {"a keyboard": "Keyboard — System Settings", "problems": "Security", "disks": "256 MB USB — Disks", "org.kde.dolphin": "HOLIDAY — Files"}

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.stick = self.mounted = self.game = self.late = False
        self.windows, self.opens, self.runs = ["lab"], "", set()
        monkeypatch.setattr(ec, "wait", self.passes)

    def passes(self, seconds):
        self.late = self.late or seconds > 15
        self.over = 90 if self.opens and not (self.game and (self.late and self.has("a step aside") or not self.has("a word above the game"))) and (self.game or not self.late or self.has("the way back")) else 0

    def shown(self):
        return buttons(*["HOLIDAY"] * (self.stick and self.has("a notice")))

    def qmp(self, command, **what):
        if what.get("driver") == "usb-storage":
            self.stick, self.mounted, self.opens = True, not self.has("a stick that nobody opened"), "org.kde.dolphin"
        self.newest = what.get("driver")

    def click(self, x, y):
        what = self.opens
        self.mounted = self.mounted or what == "org.kde.dolphin" and self.has("a folder")
        if what in self.lacks:
            return
        self.runs.add(what)
        self.windows = [w for w in self.windows if w != self.WINDOWS[what]] + [self.WINDOWS[what]]
        self.said += [(self.time, "ActionInvoked", 1, "replace")] * (not self.has("care") and what == "org.kde.dolphin")
        self.opens = ""

    def notify(self, notes):
        super().notify(notes)
        hints = notes[-1][6]
        self.opens = "a keyboard" if hints.get("x-kde-eventId") == "deviceAdded" and self.newest == "usb-kbd" else hints.get("x-tgos-opens") or hints["desktop-entry"]
        self.late = False

    def ssh(self, command):
        if command.startswith("findmnt"):
            return (0, "/run/media/tgos/HOLIDAY") if self.mounted else (1, "")
        if command == "pgrep -x gnome-disks":
            return (0, "4242") if "disks" in self.runs else (1, "")
        if command.startswith("pgrep -fa"):
            return 0, "4243 /usr/bin/python3 -I /usr/bin/tgos-dashboard" + " --page problems" * self.has("its page")
        if "pkill -x gnome-disks" in command:
            self.runs, self.windows = set(), ["lab"]
        if "lab-window.py" in command and "base64" not in command:
            self.game = True
        elif "stop lab-game" in command:
            self.game = False
        return super().ssh(command)


class Formatting(AtTheBar):
    """Three disks inside, two sticks, and the window of tgos-drives. WINDOW is the page that it shows, for the drive ON."""
    DISKS = {"boot": "/dev/sdb", "plain": "/dev/sda", "blank": "/dev/sdc", "data": "/dev/nvme0n1", "other": "/dev/nvme1n1", "half": "/dev/nvme2n1"}

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.window, self.on, self.open, self.changed, self.gone = "", "", {}, set(), False
        self.reads = self.spread = self.disks = self.key = False
        self.menu = ""
        self.asked_about = ""
        monkeypatch.setattr(ec, "run", self.host)
        monkeypatch.setattr(ec, "wait", lambda seconds: None)
        monkeypatch.setattr(ec, "right_click", lambda v, x, y: setattr(self, "menu", self.pointed))

    def host(self, *cmd, **more):
        words = [str(c) for c in cmd]
        name = Path(words[-1]).stem
        return subprocess.CompletedProcess(words, 0, f"{name in self.changed} x" if words[0] == "sha256sum" else (ec.REPO / "LICENSE").read_text() if words[0] == "mtype" and "boot" not in self.changed else "")

    def shown(self):
        return {"GPARTED": ("list item", ""), "47 GB HDD" if self.has("a name for the system's drive") else "tgos": ("list item", "")}

    def qmp(self, command, **what):
        self.gone = self.gone or command == "device_del"
        if command == "send-key" and what["keys"][0]["data"] == "ret" and (self.has("an entry in the menu") if self.menu == "GPARTED" else not self.has("a menu without it")):
            self.window, self.on = "ask", "boot"
        elif command == "send-key" and what["keys"][0]["data"] == "esc":
            self.window = ""

    def keys(self, names):
        if names == ("ret",) and self.window == "ask":
            self.press("Cancel" if self.has("Enter as Cancel") else "Format")

    def press(self, name):
        if name == "Next":
            self.disks = "confirm"
        elif name == "Try Again":
            self.window = "ask"
        elif name != "Format":
            self.window = ""
        elif self.gone and self.has("care for another stick"):
            self.window = "kept"
        elif self.reads and self.has("care for what is open"):
            self.window = "in use"
        else:
            self.changed |= {"blank" if self.gone else "boot"} | ({"plain"} if not self.has("care for the other disks") else set())
            self.open, self.window = {self.on: "exfat" if self.has("a new file system") else "vfat"}, ""

    def inside(self, which):
        if which == "[g]nome-disks":
            return {"Next": ("push button", "")} | ({"Warning: all data on the volume will be lost": ("label", ""), "/dev/nvme0n1p1": ("label", "")} if self.disks == "confirm" else {}) if self.disks else {}
        title = "Format the drive with the TGOS update key?" if self.key and self.has("the name of the key") else "Format “GPARTED”?" if self.has("the name of the drive") else "Format this drive?"
        text = {"": (), "ask": (title, "Everything on this 4 GB USB drive is deleted and can't be brought back. Then it's empty.", "Cancel", "Format"), "system": ("It can't be formatted", "TGOS runs from it.", "Close"),
                "other": ("It can't be formatted", "Windows or another system is installed on this drive.", "Close"), "kept": ("“2 GB USB” wasn't formatted", "It was taken out.", "Try Again", "Close"),
                "in use": ("“GPARTED” wasn't formatted", "sleep has files on it open. Close it and try again.", "Try Again", "Close")}[self.window]
        return {x: ("button" if x in ("Cancel", "Format", "Try Again", "Close") else "label", "") for x in text}

    def ssh(self, command):
        if command.startswith("findmnt -nro TARGET,FSTYPE"):
            return 0, "\n".join(f"/run/media/tgos/GPARTED {kind}" for kind in self.open.values())
        if command.startswith("findmnt -nrbo SIZE"):
            return 0, str((4 << 30) - (2 << 20))
        if command.startswith("lsblk -dnrbo"):
            return 0, next(x for name, x in self.DISKS.items() if f"== {({'boot': 4, 'plain': 2, 'blank': 1, 'data': 3, 'other': 5, 'half': 6}[name]) << 30} " in command)
        if command.startswith("lsblk -nrso"):
            return 0, "vda"
        if "TGOS_DRIVE_FORMAT=1" in command:
            out = ["/dev/sda1", "/dev/sdb1", "/dev/nvme0n1p1", "/dev/nvme1n1p2"] + (["/dev/nvme2n1p2"] if not self.spread or not self.has("care for the second half") else [])
            return 0, "\n".join(out + ["/dev/vda3"] * (not self.has("care for the system")))
        if "btrfs device add" in command:
            self.spread = True
            return 0, ""
        if "TGOS-update-keys" in command:
            self.key, self.open = True, {}
            return 0, ""
        if "qdbus-qt6 org.kde.KWin" in command:
            return 0, ""
        if "--property=UDISKS_NAME " in command:
            return 0, "47 GB HDD"
        if "ntfs-nag" in command:
            return 0, "active" + "\nexfat count: 0 -> new exfat count: 1" * (not self.has("peace with the notice of Bazzite"))
        if "avc: " in command:
            return 0, "avc: denied" * (not self.has("peace with SELinux"))
        if "--unit=lab-files" in command:
            self.windows = ["tgos — Files"]
            return 0, ""
        if "--unit=lab-reads" in command or "stop lab-reads" in command:
            self.reads = "--unit" in command
            return 0, ""
        if asked := re.search(r"--unit=lab-(open|format) /usr/libexec/tgos/tgos-drives \w+ (/dev/\w+)", command):
            what, on = asked[1], asked[2]
            if what == "open":
                self.open = {"boot": "vfat"}
            elif on in ("/dev/vda", "/dev/nvme2n1p2"):
                self.window = "system" if self.has("a refusal") else "ask"
            elif on == "/dev/nvme1n1p2":
                self.window = "other" if self.has("care for another system") else "ask"
            elif on == "/dev/nvme0n1p1":
                self.disks = self.has("the way to Disks")
            else:
                self.window, self.on = "ask", "boot"
            return 0, ""
        return super().ssh(command)


class Finger(AtTheBar):
    """A touch screen, two fields and the keys on the screen."""
    ROWS = (377, "qwertyuiop"), (442, "asdfghjkl"), (571, "zxcvbnm")

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.keys_there, self.field, self.text, self.place = False, 0, "", {}
        self.windows = ["Lab form"]
        moves = lambda v: {"Lab form": {"frame": [500, 80 if self.keys_there and self.has("a window that moves") else 300, 900, 640]}}
        monkeypatch.setattr(ec, "windows_of", moves)
        monkeypatch.setattr(ec, "place", lambda *a: None)

    def click(self, x, y):
        self.keys_there = not self.has("a mouse without keys")

    def qmp(self, command, events=(), **what):
        for e in events:
            if e["type"] == "mtt" and e["data"]["type"] == "data":
                self.place[e["data"]["axis"]] = e["data"]["value"]
        if not any(e["type"] == "btn" and e["data"]["down"] for e in events):
            return
        x, y = round(self.place["x"] * 1919 / 32767), round(self.place["y"] * 1079 / 32767)
        if y < 740:
            self.keys_there, self.field, self.text = self.has("keys"), int(y > (80 if self.keys_there else 300) + 340), ""
        elif y > 970:
            self.keys_there = not self.has("a way to be rid of them")
        elif self.has("letters"):
            left, letters = self.ROWS[round((y - 748) / 79)]
            self.text += letters[round((x - left) / 129.6)]

    def ssh(self, command):
        if "VirtualKeyboard.visible" in command:
            return 0, "true" if self.keys_there else "false"
        if "-u lab-form | grep ^typed" in command:
            return 0, f"typed: {('name', 'note')[self.field]} {self.text}" if self.text else ""
        return super().ssh(command)


class TwoPictures(AtTheBar):
    """Two screens, and the choice between five ways."""
    WAYS = {"Only the First": ["0,0"], "Same on Both": ["0,0", "0,0"], "Extend to the Right": ["0,0", "1920,0"], "Extend to the Left": ["0,0", "1920,0"], "Only the Second": ["0,0"]}

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.on, self.open = ["0,0", "1920,0"], False
        if not self.has("the second screen"):
            self.on = ["0,0"]

    def inside(self, which):
        return {"Screen Layout": ("label", ""), **buttons(*list(self.WAYS)[:5 if self.has("every way") else 2])} if self.open else {}

    def press(self, name):
        self.open = False
        if name.startswith("Extend") and not self.has("a way back"):
            return
        self.on = [] if name == "Only the Second" and not self.has("a picture") else self.WAYS[name]

    def keys(self, names):
        if names == ("meta_l", "p"):
            self.open = True
        elif names == ("ret",) and not self.has("a first press without harm"):
            self.press("Only the First")
        elif names == ("esc",):
            self.open = False

    def ssh(self, command):
        if "kscreen-doctor -j" in command:
            spots = [dict(zip("xy", map(int, x.split(",")))) for x in self.on]
            return 0, "some words " + json.dumps({"outputs": [{"pos": x, "enabled": True, "connected": True} for x in spots] + [{"pos": {"x": 0, "y": 0}, "enabled": False, "connected": True}]})
        if "-x plasmashell >/dev/null && break" in command:
            return 0, "100"
        return super().ssh(command)


class Adding(AtTheBar):
    """The window "Add Bluetooth Device" and what the stand-in for BlueZ writes down."""
    NEAR = {"Harbor Headphones": "00", "Lab Keyboard": "01", "Mara's Phone": "02", "Old GPS": "03", "Harbor Pad": "04"}
    MORE = {"Far Pad": "00", "Pad from before": "01", "Busy Headphones": "02"}

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.panel, self.page, self.about, self.paired, self.log, self.power, self.bluez, self.pointed = False, "", "", set(), [], True, True, ""
        self.known, self.busy, self.more = {"Pad from before"}, {"Busy Headphones"}, False
        monkeypatch.setattr(ec, "wait", self.passes)

    def passes(self, seconds):
        if self.page == "pairing" and seconds >= (8 if self.about == "Lab Keyboard" else 2 if self.about in self.known else 4):
            self.page = ("failed" if self.about == "Harbor Pad" else "code" if self.about in ("Mara's Phone", "Old GPS") else "refused" if self.about in self.known and self.has("a question before it forgets") else
                         "busy" if self.about in self.busy and self.has("a word about busy headphones") else self.done())

    def done(self):
        if self.has("a connection"):
            self.paired.add((self.NEAR | self.MORE)[self.about])
        return "done"

    def opens(self):
        self.page = "none" if not self.bluez else "off" if not self.power else "list"
        self.windows = ["Add Bluetooth Device"] if self.has("our window") else ["Add Bluetooth Device", "KDE"]
        self.log += ["RegisterAgent /org/tgos/bluetooth", *["StartDiscovery"] * (self.page == "list")]

    def ends(self):
        self.log += ["StopDiscovery"] * (self.page == "list" or not self.has("an end of the search"))
        self.windows, self.page = [], ""

    def shown(self):
        return buttons(*["Bluetooth"] * self.has("a line in the panel"), "Pair Device…") if self.panel else {}

    def inside(self, which):
        more = [name for name in self.MORE if name != "Far Pad" or self.has("a second adapter")] + ["Connected"] * self.has("a line for what is connected")
        words = {"list": ["Put the device in pairing mode, then choose it here.", *(more if self.more else self.NEAR), "Looking for devices…"] if self.has("devices") else [],
                 "refused": [f"{self.about} didn't connect", "Pair Again", "Try Again"], "busy": [f"{self.about} is paired, but not connected", "Connect", "Done"],
                 "pairing": [f"Pairing with {self.about}", *["Cancel"] * self.has("a way to cancel"), *list("482913") * (self.about == "Lab Keyboard" and self.has("a code to type"))], "done": [f"{self.about} is connected", "Add Another", "Done"],
                 "code": [*("731604" if self.has("a code to compare") else "?"), "Cancel", "Pair"] if self.about == "Mara's Phone" else ["Enter the PIN" if self.has("a PIN") else "?", "Pair", "Cancel"],
                 "failed": ["Put it in pairing mode again" if self.has("a word about it") else "Failed", "Try Again", "Cancel"], "off": ["Bluetooth is off", *["Turn On"] * self.has("a way to turn it on"), "Cancel"],
                 "none": ["No Bluetooth on this PC" if self.has("a word about no Bluetooth") else "", "Close"], "": []}[self.page]
        return buttons(*words)

    def click(self, x, y):
        if (x, y) == (1700, 1046):
            self.panel = True
        elif self.pointed:
            self.about, self.page = self.pointed, "pairing"
            self.log.append("StopDiscovery")
            self.passes(4 if self.pointed in ("Mara's Phone", "Old GPS") else 0)

    def press(self, name):
        if name == "Pair Device…":
            self.opens()
        elif name in ("Add Another", "Cancel") and self.page in ("done", "code", "failed"):
            if name == "Cancel" and not self.has("a clean end"):
                self.paired.add(self.NEAR[self.about])
            self.page = "list"
            self.log.append("StartDiscovery")
        elif name == "Pair Again" and self.has("a second pairing"):
            self.known.clear()
            self.page = "pairing"
        elif name == "Connect":
            self.busy.clear()
            self.page = "pairing" if self.has("a second try") else "busy"
        elif name == "Cancel" and self.page == "pairing" and self.has("a way to cancel"):
            self.page = "list"
            self.log += ["CancelPairing", "StartDiscovery"]
        elif name == "Try Again":
            self.page = "pairing"
        elif name == "Turn On":
            self.power, self.page = True, "list"
            self.log.append("StartDiscovery")
        elif name == "Close" and self.has("a window that closes"):
            self.ends()

    def keys(self, names):
        if names == ("ret",) and self.page == "code":
            self.page = self.done() if self.has("a PIN that arrives") else self.page
        elif names == ("alt", "f4"):
            self.ends() if self.has("a way out in the middle") else None

    def ssh(self, command):
        if "pkill -f 'add-bluetooth-" in command:
            self.ends()
            self.more = "lab-bluez.py more" in command
        elif "--unit=lab-add" in command:
            self.opens() if self.has("the way from Settings") or "kioclient exec" in command else None
        elif "Powered b false" in command:
            self.power = False
        elif "systemctl stop lab-bluez" in command:
            self.bluez, self.page = False, "none"
        elif asked := re.search(r"dev_02_00_00_00_00_(\d\d) .* Paired Connected Trusted", command):
            return 0, "b true b true b true" if asked[1] in self.paired else "b false b false b false"
        elif asked := re.search(r"-u lab-bluez \| grep -c -- '?([^']+)'?$", command):
            return 0, str(sum(asked[1] in x for x in self.log))
        elif "grep -A12 -E '^Traceback" in command:
            return 0, "Traceback (most recent call last):" if not self.has("a program without errors") else ""
        elif command.startswith("pgrep -u tgos -f 'add-bluetooth-"):
            return (0, "4711") if self.windows else (1, "")
        else:
            return super().ssh(command)
        return 0, ""


class Joins(AtTheBar):
    """A Wi-Fi with a password, a VPN, and KDE's window that asks for both."""

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.panel, self.asks, self.typing, self.joined, self.tries = False, "", None, "", 0

    def shown(self):
        return buttons("Wi-Fi", *["Harbor Cafe"] * self.has("the network"), "Work", *["Password"] * (self.typing is not None and self.has("a field"))) if self.panel else {}

    def inside(self, which):
        plain = self.has("plain words")
        words = {"wifi": ["Wi-Fi Password", "Harbor Cafe", "That password didn't work. Try again." if plain else 'Incorrect password for the Wi-Fi network "Harbor Cafe". Please try again.'],
                 "vpn": ["VPN Sign-In", "Work", "Sign in to use this VPN." if self.has("plain words for a VPN") else 'Provide the secrets for the VPN connection "Work":']}.get(self.asks, [])
        return {x: ("label", "") for x in words} | (buttons("Cancel", "OK") if words else {})

    def click(self, x, y):
        self.panel = True

    def press(self, name):
        if name == "Harbor Cafe":
            self.typing = ""
        elif name == "Work":
            self.asks = "vpn" if self.has("a VPN that asks") else ""
        elif name == "Cancel":
            self.asks, self.joined = "" if self.has("an end") else self.asks, self.joined if self.has("an end") else self.joined + "\nWork:vpn:activating"

    def keys(self, names):
        if names == ("ret",):
            right = self.typing == "oatmilkbread" and self.has("a connection")
            self.asks, self.joined, self.typing = "" if right else "wifi", "Harbor Cafe:802-11-wireless:activated" if right else "", ""
            if not self.has("a window that asks"):
                self.asks = ""
        elif names == ("esc",):
            self.panel = False
        else:
            self.typing = (self.typing or "") + names[0]

    def ssh(self, command):
        if "radios=2" in command or base64.b64encode(ec.RADIOS.encode()).decode() in command:
            return 0, "radios: wlan0 wlan1" if self.has("radios") else "modprobe: not found"
        if "nmcli -t -f NAME,TYPE,STATE" in command:
            return 0, self.joined
        return super().ssh(command)


PARTS_OF_THE_DESK = {
    "the-small-windows-of-the-bar": (SmallWindows, [
        ("a sign", "a program that starts has its sign in the bar"), ("a menu", "its menu opens and does what was chosen: nothing"), ("devices", "the arrow shows the hidden ones"), ("Escape", "Escape closes the list"), ("a sign that goes", "the sign goes with its program"),
        ("a secret that stays one", "is not in the list"), ("a secret that is not kept", "and not on the disk"), ("a search", "typing searches"), ("a list that closes", "right after a password, Enter closes the list"), ("a line right after a password", "at the first press (KI-259)"),
        ("a line that is taken", "Enter takes a line and closes the list"), ("a way out", "Delete takes a line out"),
        ("emoji", "Meta+. shows the emoji"), ("a copy of it", "a word and Enter copy one"), ("Escape in emoji", "and Escape closes the window"), ("silence", "the PC is silent: 5"), ("sounds", "a key for the volume gives a sound: 0"),
        ("a song", "has its sign in the bar, and is heard (0)"), ("its buttons", "a click shows who plays it"), ("a pause", "Pause stops it"), ("a way on", "and Play goes on"), ("a player that goes", "the sign goes with the player")]),
    "a-stick-that-is-plugged-in": (Stick, [
        ("a message", "a stick that is plugged in has a notice and opens no panel: HOLIDAY is a icon"), ("one place", "opens no panel: HOLIDAY is a button"), ("room for it", "and it is the only one"), ("the keyboard", "the keyboard stays where somebody writes"), ("a stick that nobody opened", "nothing on it was opened by itself"), ("a way in", "a press opens it in Files"),
        ("how much room", "its line says how much room it has"), ("care", "while a program reads from it, it stays"), ("the name of the program", "the line names the program"), ("a way out", "then it can go"), ("a word at the end", "and the line says so"),
        ("a message that goes", "the message goes by itself"), ("a clean end", "nothing of it is left: /run/media"), ("a list that forgets", "it goes from the list")]),
    "drives-that-come-and-go": (Drives, [
        ("a quiet PC", "no process that waits for one"), ("icons", "two sticks are plugged in, and each has an icon"), ("care", "nothing on them was opened by itself"), ("a way in", "its icon opens it in Files"),
        ("care for what is open", "while a program reads from it it isn't ejected"), ("the name of the program", "while a program reads from it it isn't ejected"), ("care for the other stick", "and it is the same to the last byte"),
        ("a way onto it", "a file that is dropped on the icon is copied"), ("a question before it replaces", "one with a name that is taken replaces nothing"), ("an ejector", "“Eject” closes it"),
        ("a copy that stays", "everything is on the stick that was taken out in that moment: torn"), ("an icon that keeps its place", "an icon stays when the process ends"),
        ("an end of an icon", "a stick that nobody opened is pulled out"), ("an icon for a blank stick", "a blank stick has an icon too"),
        ("a word about a wrong password", "asks for its password, and a wrong one is told"), ("the right password", "the right one opens it"), ("the name of what is inside", "one icon, which has the name of what is in it"),
        ("an end without a word", "it is pulled out without a word"), ("nothing left open", "nothing of it is left open"), ("an icon for a card", "a card in a built-in reader has an icon"), ("a way into a card", "it opens too"),
        ("peace with SELinux", "no protection of the system stopped these programs"), ("a file that is left", "the PC is cut off with a stick in it"), ("a clean start", "the next time somebody signs in without it, it is gone")]),
    "a-press-on-a-notice": (Presses, [
        ("a notice", "has its notice"), ("a stick that nobody opened", "nothing on it was opened by itself"), ("a folder", "a press on it opens its folder: not mounted"), ("a keyboard", "a press opens its settings, in front is HOLIDAY"),
        ("problems", "a warning of TGOS opens the page that it is about: in front is Keyboard"), ("its page", "a warning of TGOS opens the page that it is about: in front is Security"), ("disks", "one about a disk opens Disks"),
        ("care", "answers nothing"), ("org.kde.dolphin", "brings its program to the front"), ("a word above the game", "an urgent notice comes above a game"), ("a step aside", "the game has the screen for itself again: 90"),
        ("the way back", "when the game ends the notice is there: 0")]),
    "a-drive-is-formatted": (Formatting, [
        ("care for the system", "“Format…” is offered for the drives beside the system's own"), ("care for the second half", "it goes from all of a disk that the system has spread to"),
        ("a refusal", "and asked for by hand, the disk of the system"), ("a name for the system's drive", "Files has a drive with the name 47 GB HDD: "), ("a menu without it", "nothing in the menu of the system's drive (47 GB HDD) leads to it: "), ("an entry in the menu", "“Format…” in the menu of a drive in Files asks first"), ("the name of the drive", "The question names the drive and its size"),
        ("Enter as Cancel", "Enter is “Cancel”"), ("care for what is open", "while a program reads from it nothing is deleted"), ("a new file system", "then all of it is one empty place for files"), ("peace with the notice of Bazzite", "and no notice calls its file system unsupported"),
        ("care for the other disks", "every other disk is the same to the last byte"), ("care for another system", "a disk with another system is refused"), ("the way to Disks", "Disks asks about the one partition"),
        ("the name of the key", "the drive with the key of the updates is named"), ("care for another stick", "another one in its place"), ("peace with SELinux", "no protection of the system stopped these programs")]),
    "typing-with-a-finger": (Finger, [
        ("a mouse without keys", "a click with the mouse brings no keys"), ("keys", "a finger on a field does (dark)"), ("a window that moves", "the window goes out of their way"), ("letters", "what the keys write is in the field: nothing"), ("a way to be rid of them", "the key at the end takes them away")]),
    "one-picture-or-two": (TwoPictures, [
        ("the second screen", "the two screens are beside each other"), ("every way", "Meta+P asks"), ("a first press without harm", "Enter without a line that was chosen"), ("a picture", "Only the Second: at least one screen shows something: []"), ("a way back", "beside each other again")]),
    "a-bluetooth-device-is-added": (Adding, [
        ("a line in the panel", "the status panel has a line for Bluetooth"), ("devices", "opens our window, which shows what is near"), ("our window", "and nothing else"), ("a connection", "BlueZ keeps them: b false"), ("a code to type", "the code to type on it is there"),
        ("a code to compare", "the code to compare is there"), ("a clean end", "leaves nothing half done"), ("the way from Settings", "the command that Settings uses opens the same window"), ("a PIN", "an old device asks for its PIN"), ("a PIN that arrives", "and takes it from the keyboard"),
        ("a word about it", "a controller that doesn't answer"), ("a way out in the middle", "the window closes in the middle of it"), ("an end of the search", "no search goes on without it"), ("a way to turn it on", "Bluetooth is off: one button turns it on"),
        ("a second adapter", "two adapters: a controller that only the second one hears"), ("a question before it forgets", "nothing is forgotten without a question"), ("a second pairing", "and it can be paired anew here"),
        ("a line for what is connected", "a connected one keeps its line"), ("a word about busy headphones", "headphones that are paired and busy with a phone"), ("a second try", "Connect connects them"),
        ("a way to cancel", "can be canceled in the list"), ("a word about no Bluetooth", "a PC without Bluetooth says so"), ("a window that closes", "Close closes it"), ("a program without errors", "the window has nothing to complain about: Traceback")]),
    "the-password-of-a-network": (Joins, [
        ("radios", "two simulated radios: modprobe"), ("the network", "the status panel lists the network"), ("a field", "a press on it asks for its password there"), ("a window that asks", "a wrong password brings a window that says so"), ("plain words", "KDE's words: ['Incorrect password"),
        ("a connection", "with the right one the PC is connected: to nothing"), ("a VPN that asks", "a VPN asks in plain words (dark)"), ("plain words for a VPN", "KDE's words: ['Provide the secrets"), ("an end", "“Cancel” is the end of it: ")]),
}


@pytest.mark.parametrize("name, lacks, said", [(name, *more) for name, (_, lacks) in PARTS_OF_THE_DESK.items() for more in (*lacks, ("a quiet log", "nothing to say against these files"), ("a desktop that stays", "no program of the desktop has crashed"))])
def test_a_part_of_the_desk_that_lacks_something_does_not_pass(name, lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = PARTS_OF_THE_DESK[name][0](v, monkeypatch, lacks)
    with contextlib.suppress(ec.Failed):                        # a click on what isn't there ends the case
        ec.CASES[name][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    assert any(said in line for line in failed), failed


class Menus:
    """A desktop with the menus of a right click. LACKS: which entry does nothing, or something else."""

    def __init__(self, v, monkeypatch, *lacks):
        self.v, self.lacks, self.typed, self.files, self.icons, self.clip, self.ran, self.asks, self.start, self.hangs = v, lacks, [], set(), True, "", False, False, "one", False
        monkeypatch.setattr(ec, "Monitor", lambda path: self)
        monkeypatch.setattr(ec, "keys", lambda v, pause, *names: self.typed.clear())
        monkeypatch.setattr(v, "another_start", lambda old: ec.Edge.another_start(v, old))         # which looks for a new start
        monkeypatch.setattr(v, "failed_units", lambda *a: None)
        monkeypatch.setattr(v, "up", lambda *a: None)
        monkeypatch.setattr(ec, "right_click", lambda v, x, y: setattr(self, "typed", [f"right {x}"]))
        self.of_roots = self.asked = False
        monkeypatch.setattr(ec, "typed", lambda v, word: setattr(self, "of_roots", self.of_roots and not (self.asked and word == ec.PASSWORD and "the end with it" not in self.lacks)))
        monkeypatch.setattr(ec, "on_the_keys", lambda v, *words: self.keys(words))

    def size(self, width, height):
        pass

    def keys(self, words):
        if words[0] == "ctrl+z" and "the way back" not in self.lacks:
            self.files.discard("Lab/notes - Shortcut.txt")
        self.typed = [] if words[0] in ("esc", "meta_l") and len(words) < 3 else self.typed + list(words)
        if words[-1] != "ret":
            return
        did, self.typed = " ".join(self.typed).removeprefix("esc "), []
        for keys, name in (("n o t e s compose up*4 ret", "Lab/notes - Shortcut.txt"), ("n o t e s compose up*8 right ret", "Desktop/notes - Shortcut.txt"), ("r u n compose up*4 ret", "Lab/run - Shortcut.desktop"),
                           ("l e t t e r compose up*4 ret", "stick/letter - Shortcut.desktop"), ("k o n s o l e compose down*3 ret", "Desktop/org.kde.konsole.desktop"), ("right 100 down ret", "Desktop/Portal (2).desktop" if "Desktop/Portal.desktop" in self.files else "Desktop/Portal.desktop")):
            if did.endswith(keys) and name not in self.lacks:
                self.files.add(name)
        self.clip = "/home/tgos/Lab/notes.txt" if did.endswith("up*5 ret") and "the path" not in self.lacks else self.clip
        if did == "right 1200 down right up ret" and "the icons" not in self.lacks:
            self.icons = not self.icons
        self.asked = did == "right 1139 up*2 ret" and not self.hangs
        self.of_roots = self.of_roots and not (self.asked and "a question for the password" in self.lacks)
        self.hangs = self.hangs and not (did == "right 1139 up*2 ret" and "End Task" not in self.lacks)
        self.asks, self.start = did == "right 38 down*11 right up*2 ret" and "Restart" not in self.lacks, "another" if did == "ret" and self.asks else self.start

    def ssh(self, command):
        if command == ec.BOOT_ID:
            return 0, self.start
        if "lab-reader.py" in command:
            return 0, "button|All apps|||" * ("the start menu" not in self.lacks)
        if "kioclient exec" in command:
            self.ran = "Lab/run - Shortcut.desktop" in self.files and "a question" not in self.lacks
        self.hangs = self.hangs or "pkill -STOP -u tgos -x kwrite" in command
        self.of_roots = self.of_roots or "systemd-run" in command and "lab-of-roots" in command and "its window" not in self.lacks
        if "pgrep -u 0 -x lab-of-roots" in command:
            return 0, ("open" if "echo open" in command else "4712") if self.of_roots else "gone" if "echo gone" in command else ""
        for part, answer in {"readlink ~/Lab": ("Lab/notes - Shortcut.txt", "/home/tgos/Lab/notes.txt"), "readlink ~/Desktop": ("Desktop/notes - Shortcut.txt", "/home/tgos/Lab/notes.txt"), "test -L ": ("Lab/notes - Shortcut.txt", "there"),
                             "grep ^X-TGOS-Target=": ("stick/letter - Shortcut.desktop", "X-TGOS-Target=file:///var/mnt/lab-stick/letter.txt"), "test -x ~/Desktop/org.kde.konsole": ("Desktop/org.kde.konsole.desktop", "there"),
                             "'Portal (2).desktop'": ("Desktop/Portal (2).desktop", "there"), "cat ~/Desktop/Portal.desktop": ("Desktop/Portal.desktop", 'Exec=kde-open "steam://rungameid/400"')}.items():
            if part in command:
                return 0, answer[1] if answer[0] in self.files else ""
        for part, answer in {"wl-paste": self.clip, "test -e ~/lab-ran": "ran" * self.ran, "^showIcons=false": str(int(not self.icons)), "coredumpctl -q": "plasmashell" * ("a desktop that stays" in self.lacks), "echo $HOME": "/home/tgos",
                             "pkill -STOP": "hangs", "pgrep -u tgos -x kwrite": "4711" if self.hangs else "gone", "--failed": "app-org.kde.kwrite@1.service loaded failed failed" * ("a clean list" in self.lacks),
                             "-t tgos-end-task": "ended 3 processes of app-org.kde.kwrite@1.service: 4711 4712 4713" * ("a line about it" not in self.lacks),
                             "journalctl --user -b": "org.tgos.menus: is not a type" * ("a quiet log" in self.lacks)}.items():
            if part in command:
                return 0, answer
        return None


@pytest.mark.parametrize("lacks, said", [
    ("Lab/notes - Shortcut.txt", "Create Shortcut makes a link beside a file"), ("the way back", "Ctrl+Z takes the shortcut away"), ("the path", "Copy as Path copies the path"), ("Desktop/notes - Shortcut.txt", "Send To, Desktop"),
    ("Lab/run - Shortcut.desktop", "a shortcut to a program starts it"), ("a question", "a shortcut to a program starts it"), ("stick/letter - Shortcut.desktop", "the shortcut is a starter"), ("the icons", "hides the icons, and shows them again: ['0', '0']"),
    ("the start menu", "its key opens the start menu"), ("Desktop/org.kde.konsole.desktop", "puts a program of the start menu on the desktop"), ("Desktop/Portal.desktop", "and a game"), ("Desktop/Portal (2).desktop", "a second right click on the same game"), ("End Task", "End Task ends it"), ("a clean list", "among what has failed"),
    ("its window", "a program of the administrator's is open"), ("a question for the password", "asks for the password first"), ("the end with it", "with the password it ends that, too"),
    ("a line about it", "says who ended it"), ("a quiet log", "nothing to say against these files"), ("a desktop that stays", "no program of the desktop has crashed"),
])
def test_a_menu_whose_entry_does_nothing_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Menus(v, monkeypatch, lacks)
    ec.CASES["the-menus-of-a-right-click"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


def test_a_restart_in_the_start_buttons_menu_that_does_nothing_does_not_pass(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Menus(v, monkeypatch, "Restart")
    with pytest.raises(ec.Failed, match="no new start"):
        ec.CASES["the-menus-of-a-right-click"][0](v)


class FirstEvening(Look):
    """A new PC with the everyday programs, without a browser and offline at first. LACKS: what of it does not come."""

    TILES = "Files", "Steam", "Lutris", "Store", "Settings", "Photos", "Videos", "Music", "Calculator", "Screenshot", "Security", "All apps", "Power"
    SEARCH = {"pdf": "PDF Viewer", "text": "Text Editor", "calc": "Calculator", "code": "Kate's page", "bold": "Settings"}
    INSTALLERS = {"msi": "Play your Epic games with Heroic", "deb": "This app is made for a different Linux", "docx": "LibreOffice opens this file"}

    def __init__(self, v, monkeypatch, *lacks):
        super().__init__(v, monkeypatch, *lacks)
        self.online, self.waits, self.metered, self.hotel, self.firefox, self.removed, self.looks, self.window, self.runs, self.files = False, True, False, False, False, False, 0, "", set(), {}
        self.removed_again = False

    def reader(self, name, value):
        if name or self.open not in ("menu", "all apps"):
            return super().reader(name, value)
        browsers = ["Firefox"] * self.firefox + ["Web Browser"] * (not self.firefox or "one browser" in self.lacks)
        names = [self.SEARCH.get(self.typed, "Nothing found"), *["Bold Brew"] * ("programs out of sight" in self.lacks)] if self.typed else (*browsers, *self.TILES)
        return "\n".join(f"button|{x}|||" for x in names if x not in self.lacks)

    def keys(self, names):
        self.typed = "" if names in (("meta_l",), ("esc",)) else self.typed + "".join(names)
        kept, _ = self.typed, super().keys(names)
        self.typed = kept

    def small_window(self, press):
        if self.hotel and ec.Hotel.agreed and "a slow download" in self.lacks:
            self.window, self.firefox = "", not self.removed_again
        elif self.hotel and ec.Hotel.agreed:
            self.window = "Getting Firefox|Cancel" if "the download after it" not in self.lacks else self.window
        elif press == "Get Firefox":
            if self.hotel and "the page of a hotel" not in self.lacks:
                ec.Hotel.loaded.append(("/", "AppleWebKit"))
            self.window = "Welcome to the hotel" if self.hotel and "the page of a hotel" not in self.lacks else "Download Firefox?|Not Now" if self.metered and "a question first" not in self.lacks else "Getting Firefox"
        elif press.startswith("Search the Store") and "the Store" not in self.lacks:
            self.runs.add("bazaar")
        return self.window

    def ssh(self, command):
        if "~/lab-window.py " in command and "base64" not in command:
            return 0, self.small_window(" ".join(shlex.split(command)[5:]))
        if opened := re.search(r"--unit=lab-(\w+) (?:kde-open (\S+)|kalk)$", command):
            program, file = opened[1], opened[2] or ""
            self.window = self.INSTALLERS.get(file.rpartition(".")[2], "Get Firefox" if self.online or "a word when offline" in self.lacks else "You're offline|Open Network Settings")
            self.runs |= {program} - set(self.lacks)
            self.files[program] = f"{program} {file}" if program not in self.lacks else ""
        if command == ec.FIREFOX:
            self.looks += self.online
            if self.looks == 9 and "Firefox by itself" not in self.lacks:
                self.firefox, self.waits = True, "the link that waited" in self.lacks
            return int(not (self.firefox or self.removed and "a browser that stays away" in self.lacks)), ""
        if "flatpak uninstall" in command:
            self.firefox, self.removed, self.removed_again = False, True, self.removed
        self.online = self.online or "disable lab-offline.service" in command
        self.hotel = "99-lab.conf >/dev/null" in command or self.hotel and "rm /etc/NetworkManager" not in command
        self.metered = "metered yes" in command or self.metered and "metered no" not in command
        self.runs -= {command.split()[-1]} if command.startswith("pkill") else set()
        for part, answer in {
                "pgrep -fa '[l]ibexec/tgos/web-browser'": (1, "") if "a way out" not in self.lacks else (0, "4711 python3 web-browser"), "pgrep -f /app/lib/firefox": (int(not self.firefox), ""), "test -e ~/.config/tgos/browser-wanted": (int(not self.waits), ""), "is-active tgos-browser.service": (3, "inactive"),
                "pgrep -nx ": (0, self.files.get((re.search(r"pgrep -nx (\w+)", command) or [0, ""])[1], "")), "pgrep -x ": (int(command.split()[-1] not in self.runs), ""), "connectivity check": (0, "portal" if self.hotel else "full"),
                "GET /a-link-from-a-program": (0, "0" if "a link from another program" in self.lacks else "1"), "pgrep -f '[b]azaar'": (int("bazaar" not in self.runs), ""), "id -un": (0, "tgos"), "coredumpctl -q": (0, "koko" if "programs that stay" in self.lacks else ""),
                "grep -h ^launchers=": (0, "launchers=" + "preferred://browser," * ("a place in the bar" not in self.lacks) + "preferred://filemanager,applications:steam.desktop"),
                "gio mime x-scheme-handler/https": (0, "No default applications" if "links of GTK" in self.lacks else "Default application: zz.tgos.Browser.desktop"), "nmcli -t -f NAME": (0, "Wired connection 1"),
                "xdg-settings get default-web-browser": (0, "org.mozilla.firefox.desktop\n" + ("zz.tgos.Browser.desktop" if "the browser for links" in self.lacks else "org.mozilla.firefox.desktop")),
                "| grep SYNTHESIZED": (0, "QT_NO_SYNTHESIZED_BOLD=1" * ("bold letters" not in self.lacks)), "Metered": (0, f"u {1 if self.metered else 4}"), "isModuleAutoloaded": (0, "true" if "no question for money" in self.lacks else "false"), "loadedModules": (0, "keyboard mprisservice")}.items():
            if part in command:
                return answer
        return super().ssh(command)


@pytest.mark.parametrize("lacks, said", [
    *((x, "the start menu has the two rows and one browser, Web Browser; missing: ['%s']" % x) for x in ("Photos", "Security")), ("one browser", "the start menu has the two rows and one browser, Firefox"),
    ("a place in the bar", "the browser's place is the first in the bar"), ("a word when offline", "without a connection a link says so"), ("links of GTK", "a link in a program made with GTK"),
    ("Firefox by itself", "Firefox has come by itself"), ("the link that waited", "and it opened the link that was waiting"), ("the browser for links", "it is the browser for links and pages"),
    ("a browser that stays away", "a browser that somebody removed doesn't come back"), ("a question first", "a metered connection is asked for first"), ("a way out", "“Not Now” closes the window and ends the program"), ("the page of a hotel", "the page of a Wi-Fi opens without a browser"),
    ("okular", "letter.pdf opens in PDF Viewer (light)"), ("kalk", "Calculator opens (dark)"), ("the Store", "the button opens the Store"), ("PDF Viewer", "a search for “pdf” in the start menu finds PDF Viewer"), ("the download after it", "and once somebody has agreed there, the download begins"),
    ("a link from another program", "a link from another program opens in it"), ("bold letters", "a program from Flathub gets the rule for bold letters too"), ("programs out of sight", "a search for “bold” in the start menu does not show Bold Brew"), ("no question for money", "KDE doesn't ask for a donation"), ("programs that stay", "no program has crashed: koko")])
def test_a_new_pc_without_a_part_of_the_everyday_programs_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = FirstEvening(v, monkeypatch, lacks)
    ec.CASES["the-everyday-programs-of-a-new-pc"][0](v)
    assert any(said in line.replace("\n", "") for line in (tmp_path / "case.txt").read_text().replace(":\n", ": ").split("\n") if line.startswith("+++ FAILED"))


def test_a_download_that_is_over_at_once_is_a_download(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = FirstEvening(v, monkeypatch, "a slow download")
    ec.CASES["the-everyday-programs-of-a-new-pc"][0](v)
    said = (tmp_path / "case.txt").read_text()
    assert "+++ FAILED" not in said and "the download begins: Firefox is there already" in said and v.disks.removed_again


class Writes(Look):
    """An account in Japanese, Korean or Chinese. LACKS: a language whose letters do not come, or what of the account from before is lost. LATE: the letters come after the key for the next input method only."""

    WORDS = {"ja": "\u65e5\u672c", "ko": "\ud55c\uae00", "zh": "\u4f60\u597d"}

    def __init__(self, v, monkeypatch, *lacks, late=False):
        super().__init__(v, monkeypatch, *lacks)
        self.late, self.language, self.switched = late, "", False
        monkeypatch.setattr(ec, "next_language", lambda v, steps: setattr(self, "switched", True))

    def ssh(self, command):
        if found := re.search(r"set-locale LANG=(\w\w)_", command):
            self.language, self.switched = found[1], False
        if command == "cat ~/typed.txt":
            return 0, self.WORDS[self.language] if self.language not in self.lacks and (self.switched or not self.late) else "nihonn"
        if command == "gsettings get org.freedesktop.ibus.general preload-engines":
            return 0, "['xkb:us::eng', 'libpinyin'" + ", 'hangul'" * ("the later language" not in self.lacks) + "]"
        if command.startswith("cat ~/lab-player"):
            return 0, "" if "the player from before" in self.lacks else "/home/tgos/lab/clip.mp4\nvideo/mp4=org.lab.Player.desktop;"
        if command == "test -e ~/.config/tgos/browser-wanted":
            return int("no browser" not in self.lacks), ""
        return super().ssh(command)


@pytest.mark.parametrize("lacks, late, said", [("", True, ""), ("ko", False, "ko_KR.UTF-8: a word in it can be typed: 'nihonn'"), ("ja", True, "ja_JP.UTF-8: a word in it can be typed"),
                                               ("the player from before", False, "opens its videos with the program that it had"), ("no browser", False, "and nobody brings it a browser"), ("the later language", False, "a language that the account gets later is in the list too")])
def test_the_lab_sees_a_language_that_cannot_be_typed(lacks, late, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Writes(v, monkeypatch, lacks, late=late)
    ec.CASES["typing-japanese-korean-and-chinese"][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    assert len(failed) == bool(said) and said in "".join(failed)


class XPrograms:
    """The desktop with Xwayland and the X11 programs that the case starts, on a screen of 800x600 points. A new account's welcome opens over them and takes what is typed. LACKS: what goes wrong."""

    SAYS = {"xdpyinfo": "vendor release number:    12401015\nnumber of extensions:    2\n    Composite\n    GLX\n    MIT-SHM\n    Present\n    RANDR\n    RENDER\n    SYNC\n    XFIXES\n    XInputExtension\n    XTEST\n    XWAYLAND",
            "xrandr --query": "Virtual-1 connected primary 800x600+0+0\n   800x600  59.81*+"}
    DRAWS = {"glxgears -fullscreen": (480000, "9 frames in 5.0 seconds = 1.8 FPS\nended 124"), "glxgears;": (90000, "812 frames in 5.0 seconds = 162.4 FPS\nended 124"),
             "--wsi xcb --present_mode 0": (250000, "Selected GPU 0: llvmpipe\nended 124"), "--wsi xcb;": (250000, "Selected GPU 0: llvmpipe\nended 124")}

    def __init__(self, v, *lacks):
        self.lacks, self.window, self.typed, self.steam, self.lab, self.draws, self.welcomed = lacks, False, None, False, v.lab, (0, ""), False
        v.lab, v.screen = self.hands, self.screen

    def screen(self):
        """The first points of the wallpaper are covered by what a program draws."""
        return 800, 600, bytes(3) * self.draws[0] + bytes([90, 90, 90]) * (480000 - self.draws[0])

    def hands(self, script, name, *what, **how):
        if script == "vm-display.py" and self.window and self.welcomed and what[:1] == ("type",) and "the keyboard" not in self.lacks:
            self.typed = what[1]
        if script == "vm-display.py" and what[:1] == ("key",):
            self.window = False
        return self.lab(script, name, *what, **how)

    def ssh(self, command):
        if "echo done > ~/.local/state/tgos/welcome" in command:
            self.welcomed = True
            return 0, ""
        if said := program_in(command)[1]:
            if "kdialog" in said:
                self.window = "a window" not in self.lacks and "QT_QPA_PLATFORM=xcb" in said
                return 0, ""
            if said == "/usr/bin/steam":
                self.steam = int(re.search(r" timeout (\d+) ", command)[1]) > 60 * 10 + 60          # as long as the case waits for it
                return 0, ""
            if "xwininfo" in said:
                return 0, "\n".join(['0x1 "kwin": ()', *['0x2 "lab-x11": ("kdialog" "kdialog")'] * self.window, *['0x3 "Sign in to Steam": ("steamwebhelper" "steam")'] * (self.steam and "steam" not in self.lacks)])
            if "cat ~/lab-draws" in said or "tail -n 4 ~/lab-draws" in said:
                shown, self.draws = self.draws[1], (0, "")
                return 0, shown
            if "--unit=lab-draws" in command:
                for word, (points, words) in self.DRAWS.items():
                    if word in said:
                        points = 90000 if word in self.lacks and "small" in self.lacks else 0 if "hidden" in self.lacks or " --c " in said else points          # a counted number of frames is over before anybody looks
                        self.draws = points, "ended 139" if word in self.lacks and "small" not in self.lacks else words
                        return 0, ""
            for word, answer in self.SAYS.items():
                if word in said:
                    return 0, answer.replace("12401015", "12600099") if "the repairs" in self.lacks else "no display" if word in self.lacks else answer
            raise AssertionError(said)
        if command.startswith("rpm -qf --qf"):
            return 0, "terra-xorg-x11-server-Xwayland " + ("26.0.99.903 1.fc45" if {"the version", "the repairs"} & {*self.lacks} else "24.1.15 1.fc45")
        if "sha256sum /proc/" in command:
            return (1, "") if "the program" in self.lacks else (0, "the same")
        if command.startswith("pgrep -u tgos -x Xwayland"):
            return 0, "" if "xwayland" in self.lacks else "9000" if self.steam and "one process" in self.lacks else "1700"
        if "lab-typed" in command:
            return 0, self.typed or ""
        if command.startswith("coredumpctl"):
            crashes = {"Xwayland crashed": "Tue 2026-12-29 1700 1000 1000 SIGABRT present /usr/bin/Xwayland", "KWin crashed": "Tue 2026-12-29 1700 1000 1000 SIGSEGV present /usr/bin/kwin_wayland", "Xwayland gave up": "(EE) Fatal server error:"}
            asked = re.search("grep -E '([^']+)'", command)[1]
            return 0, "\n".join(words for what, words in crashes.items() if what in self.lacks and (re.search(asked, words) or words[5:23] in command))


def x11_case(tmp_path, monkeypatch, *lacks):
    """The case about X11 programs, which asks packaging/xwayland/repaired.sh itself."""
    without_a_vm(tmp_path, monkeypatch)
    beside = ec.run
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.run([str(x) for x in a], text=True, capture_output=True) if a[0] == "bash" else beside(*a, **kw))
    v = Dry(tmp_path)
    v.disks = XPrograms(v, *lacks)
    return failures(v, "x11-programs-and-steam-on-the-desktop")


def test_x11_programs_on_a_healthy_desktop(tmp_path, monkeypatch):
    assert x11_case(tmp_path, monkeypatch) == []


@pytest.mark.parametrize("lacks, words", [
    ("the version", "it calls itself 12401015"), ("the repairs", "the repairs of the last advisory"), ("the program", "byte for byte"), ("xdpyinfo", "not Composite, GLX"), ("a window", "opens a window"),
    ("the keyboard", "takes what the keyboard types: ''"), ("glxgears;", "OpenGL in a window"), ("glxgears -fullscreen", "OpenGL over the whole screen"), ("glxgears -fullscreen small", "OpenGL over the whole screen: 90000 points"),
    ("--wsi xcb;", "Vulkan in a window"), ("--wsi xcb --present_mode 0", "without waiting"), ("hidden", "OpenGL in a window: 0 points"), ("hidden", "Vulkan in a window: 0 points"), ("steam", "Steam asks for an account"),
    ("xwayland", "the process that it was"), ("one process", "the process that it was"), ("Xwayland crashed", "SIGABRT"), ("KWin crashed", "SIGSEGV"), ("Xwayland gave up", "Fatal server error")])
def test_what_goes_wrong_with_x11_programs_is_seen(lacks, words, tmp_path, monkeypatch):
    wrong = x11_case(tmp_path, monkeypatch, *([lacks.removesuffix(" small"), "small"] if lacks.endswith(" small") else [lacks]))
    assert len(wrong) == 1 or lacks in ("the version", "xdpyinfo", "a window", "hidden", "xwayland"), wrong
    assert any(words in line for line in wrong), wrong


class OnTopOfTheImage:
    """rpm and rpm-ostree on a PC with the everyday programs in its image. LACKS: what goes wrong. MPV: whether the base has the library that Fedora's mpv of today asks for."""

    OURS = "koko", "haruna", "elisa-player", "okular", "kalk", "mpv-libs"

    def __init__(self, lacks="", mpv=True):
        self.lacks, self.mpv, self.now, self.next = lacks, mpv, set(self.OURS), set(self.OURS)

    def restarted(self):
        self.now = set(self.next) - {"cowsay" if self.lacks == "an added package" else "kalk" if self.lacks == "a program that comes back" else ""}

    def ssh(self, command):
        if command.startswith("rpm -q --qf '%{NAME}"):
            return 0, "\n".join([x for x in re.search(r"\\n' (.*) \| grep", command)[1].split() if x in self.now] + ["end"])
        if command.startswith("rpm -V "):
            return 0, "S.5....T.    /usr/share/applications/org.kde.koko.desktop\n" + "S.5......    /usr/share/okular/pics/tool-base-okular.png\n" + "S.5....T.    /usr/bin/koko\n" * (self.lacks == "files as Fedora made them") + "end"
        if "ostree admin status" in command:
            return 0, "ab12"
        if command.startswith("rpm-ostree db list ab12 "):
            return 0, "5" if self.lacks == "the list of the system" else "6"
        if found := re.match(r"sudo rpm-ostree (install|override remove|override reset) (\S+) ", command):
            if found[2] == "mpv" and not self.mpv:
                return 0, "error: Could not depsolve transaction; 1 problem detected:\n - mpv requires mpv-libs = 0.41.0-11.fc45" if self.lacks != "the reason" else "error: it failed"
            (self.next.discard if "remove" in found[1] else self.next.add)(found[2])
            return 0, "Staging deployment...done"
        if command == "test -e /usr/share/applications/org.kde.kalk.desktop":
            return int("kalk" not in self.now), ""
        return None


@pytest.mark.parametrize("lacks, mpv, said", [
    ("", False, ""), ("files as Fedora made them", True, "none of their files was changed"), ("the list of the system", True, "rpm-ostree lists them as the system's own: 5 of 6"),
    ("an added package", True, "added packages stand beside them"), ("a program that comes back", True, "and it comes back"), ("the reason", False, "mpv waits for the next base, and rpm-ostree says why")])
def test_the_lab_sees_packages_that_do_not_go_together(lacks, mpv, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = OnTopOfTheImage(lacks, mpv)
    ec.CASES["packages-of-ones-own-beside-the-everyday-programs"][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    assert (not failed if not said else any(said in line for line in failed)), failed


class Startup:
    """A PC that starts with TGOS's own picture, and whose second disk asks for its password in it, with a clock of its own. LACKS: what goes wrong."""

    class Clock:
        """Time goes on when the case waits or looks. What the case asks beside its looking does not move it."""
        now = 1000.

        def time(self):
            return self.now

        def sleep(self, seconds):
            if threading.current_thread() is threading.main_thread():
                self.now += seconds
            else:                                           # who asks beside the looking waits as long as the one who looks
                till, tries = self.now + seconds, 0
                while self.now < till and tries < 5000:
                    real_time.sleep(0.001)
                    tries += 1

        def __getattr__(self, name):
            return getattr(real_time, name)

    def __init__(self, v, monkeypatch, *lacks):
        self.lacks, self.typed, self.encrypted, self.caps, self.drawn, self.clock, self.serial, self.on = lacks, "", False, False, {}, self.Clock(), True, True
        monkeypatch.setattr(ec, "time", self.clock)
        monkeypatch.setattr(ec, "SLOWER", 1)
        monkeypatch.setattr(ec, "OUT", v.dir / "out")
        self.look = ec.Starting(v)
        self.plays([("page", 0)], 0, 0)
        monkeypatch.setattr(v, "screen", self.screen)
        monkeypatch.setattr(v, "running", lambda: self.on)
        monkeypatch.setattr(v, "console", lambda *_: "BdsDxe: starting Boot0001" if self.clock.now - self.since > 4 else "")

    def plays(self, scenes, kernel, end):
        """SCENES one after the other, the last one for good; when the kernel started and when Plymouth was told to end, in seconds from now."""
        self.scenes, self.since, self.kernel, self.end = scenes, self.clock.now, kernel, end

    def starts(self):
        """The rest of a start, from the kernel on."""
        text = "text" if self.serial else "start"
        end = [(text, 3), ("text" if "a dark change" in self.lacks else "off", 2), ("pointer", 1), ("pointer" if "a sign-in page" in self.lacks else "page", 0)]
        return [("text" if "a quick shield" in self.lacks else "black", 30 if "a quick shield" in self.lacks else 3),
                (text, 3), *[("words", 1)] * ("a quiet start" in self.lacks), *[("text", 2)] * ("no text" in self.lacks)] + ([("question", 0)] if self.encrypted and "the question" not in self.lacks else end)

    def restarts(self):
        down = "black" if "the shield at a restart" in self.lacks else "start"
        scenes = [(down, 2), ("black", 2), ("page", 1), ("text", 2), *self.starts()]
        self.plays(scenes, 7, sum(t for _, t in scenes) - 2)

    def screen(self):
        self.clock.now += 0.02
        at, now = self.clock.now - self.since, self.scenes[-1][0]
        for kind, seconds in self.scenes[:-1]:
            if at < seconds:
                now = kind
                break
            at -= seconds
        dots = len(self.typed) if now == "question" and "dots" not in self.lacks else 0
        caps = now == "question" and self.caps and "Caps Lock" not in self.lacks
        if now == "start":
            dots = 0 if "a moving line" in self.lacks else int(self.clock.now * 5) % 7
        if (now, dots, caps) not in self.drawn:
            wide, high, b = 1280, 800, self.look.boot
            data = bytearray(3 * wide * high) if now != "page" else bytearray(b"".join(bytes((20 + y % 90, 30, 60)) * wide for y in range(high)))

            def put(x, y, color):
                data[3 * (wide * y + x):3 * (wide * y + x) + 3] = bytes(color)
            if now in ("start", "words", "question"):
                for y, row in enumerate(self.look.shield):
                    for x, color in enumerate(row):
                        put((wide - b.SHIELD) // 2 + x, (high - b.SHIELD) // 2 + y, color)
            for n in range(40) if now == "start" and "the line" not in self.lacks else ():
                put(wide // 2 - 80 + 10 * dots + n, high // 2 + b.BELOW + 1, (240, 240, 240))
            if now == "question":
                for what, x, y in ("the lock", -b.FIELD // 2 + 15, b.FIELD_BELOW + 15), ("the words", 0, b.FIELD_BELOW + b.HIGH + 20), ("the layout", 0, b.FIELD_BELOW + b.HIGH + 52):
                    for n in range(9) if what not in self.lacks else ():
                        put(wide // 2 + x + n, high // 2 + y, (200, 200, 200))
                for x in (*(wide // 2 - b.FIELD // 2 + i for i in range(3)), *(wide // 2 + b.FIELD // 2 - 1 - i for i in range(3)), *(wide // 2 - 40 + 8 * n for n in range(dots))):
                    for y in range(b.HIGH):
                        put(x, high // 2 + b.FIELD_BELOW + y, self.look.ring)
            for n in range(100) if caps else ():
                put(wide // 2 + 60 + n, high // 2 + 180, (200, 160, 40))
            for n in range(600) if now == "text" else range(1) if now == "words" else ():
                put(100 + n, high - 40, (170, 170, 170))
            for n in range(500) if now == "off" else ():        # QEMU's own line in the middle
                put(wide // 2 - 60 + n % 125, high // 2 - 2 + n // 125, (170, 170, 170))
            for n in range(200) if now == "pointer" else ():    # with soft edges
                put(wide // 2 + n % 14, high // 2 + n // 14, (n, n, n))
            self.drawn[now, dots, caps] = bytes(data)
        return 1280, 800, self.drawn[now, dots, caps]

    def qmp(self, command, **arguments):
        pressed = [e["data"]["key"]["data"] for e in arguments.get("events", ()) if e["data"]["down"]]
        self.caps ^= command == "input-send-event" and pressed == ["caps_lock"]

    def key(self, name):
        if name != "ret":
            self.typed += name
        elif "an Enter key" not in self.lacks:
            opened, self.typed = self.typed == "1357924680", ""
            if opened:
                scenes = [("text" if "a picture after the question" in self.lacks else "start", 4), ("black", 2), ("page", 0)]
                self.plays(scenes, -30, 4)
            elif "a second try" in self.lacks:
                self.plays([("start", 0)], 0, 0)

    def ssh(self, command):
        if command.startswith("grep ^Theme="):
            return 0, "Theme=spinner" if "the theme" in self.lacks else "Theme=tgos"
        if "lsinitrd" in command:
            font = "google-noto/NotoSans-Regular.ttf" if "the letters" in self.lacks else "adwaita-sans-fonts/AdwaitaSans-Regular.ttf"
            return 0, f"usr/share/fonts/Plymouth.ttf -> /usr/share/fonts/{font}\nusr/share/plymouth/themes/" + ("spinner/spinner" if "the initramfs" in self.lacks else "tgos/tgos") + ".plymouth"
        if "--delete-if-present=console=ttyS0" in command:
            self.serial = "a line without a console" in self.lacks
            return 0, "Changes queued for next boot."
        if command == "cat /proc/cmdline":
            return 0, "quiet rhgb tgos.mode=protected" + " console=tty0 console=ttyS0" * self.serial
        if "systemctl reboot" in command:
            self.restarts()
            return 0, ""
        if "systemctl poweroff" in command:
            self.plays([("black" if "the shield at the end" in self.lacks else "start", 0)], 0, 0)
            self.on = False
            return 0, ""
        if "plasma-login-greeter" in command:
            return (0, "active") if self.clock.now - self.since > self.end + 2 and self.scenes[-1][0] != "question" else (1, "")
        if "/proc/uptime" in command:
            return 0, f"{self.clock.now - self.since - self.kernel:.2f}\n{int((self.end - self.kernel) * 1e6)}"
        if "CPUUsageNSec plymouth-start.service" in command:
            return 0, "41200000000" if "speed" in self.lacks else "0" if "a measurement" in self.lacks else "412000000"
        if "cryptsetup luksUUID" in command:
            return 0, "0a1b2c3d-0000-4000-8000-00000000abcd"
        if "--append=rd.luks.uuid=" in command:
            self.encrypted = True
            return 0, "Kernel arguments updated."
        if command.startswith("lsblk -nro TYPE"):
            return 0, "disk" if "an open disk" in self.lacks else "disk\ncrypt"
        return None


@pytest.mark.parametrize("lacks, said", [
    ("the theme", "the picture of the start is TGOS's own"), ("the initramfs", "the initramfs has TGOS's picture"), ("the letters", "the initramfs has TGOS's picture"), ("the shield at a restart", "a PC that restarts shows the shield"),
    ("a line without a console", "names no console"), ("a line without a console", "the start: the shield stands there"), ("a quick shield", "the first shield came"), ("a sign-in page", "the sign-in page comes"),
    ("a quiet start", "the start: from the first shield until Plymouth ends nothing else"), ("no text", "the start: from the first shield until Plymouth ends nothing else"), ("a dark change", "text is on the screen for"),
    ("speed", "less than 3 seconds of the processor"), ("a measurement", "less than 3 seconds of the processor"), ("the question", "the disk's question stands in the same picture"), ("dots", "each letter typed is a dot"),
    ("the line", "the start: the line stands below the shield in 0 of"), ("a moving line", "and it moves: 1 different ones"), ("the lock", "missing: ['the lock in the field']"), ("the words", "missing: [\"the question's words\"]"),
    ("the layout", "missing: [\"the keyboard's layout\"]"),
    ("Caps Lock", "Caps Lock is said"), ("a second try", "a wrong password asks again"), ("an Enter key", "a wrong password asks again"), ("a picture after the question", "after the question: the shield stands there"),
    ("an open disk", "the password opened the disk"), ("the shield at the end", "a PC that switches off shows the shield"),
])
def test_a_start_without_a_part_of_its_picture_does_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Startup(v, monkeypatch, lacks)
    ec.CASES["the-picture-of-the-start"][0](v)
    assert any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")), (tmp_path / "case.txt").read_text()


def test_a_shield_that_nobody_can_see_is_not_looked_for(tmp_path, monkeypatch):
    """The case compares the screen with the picture that boot.py draws: with a black shield there, a black screen would be right."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    monkeypatch.setattr(ec, "importlib", SimpleNamespace(util=SimpleNamespace(spec_from_file_location=lambda *_: SimpleNamespace(loader=SimpleNamespace(exec_module=lambda _: None)),
                        module_from_spec=lambda _: SimpleNamespace(SHIELD=90, shield=lambda: lambda x, y: (0, 0, 0, 1.)))))
    with pytest.raises(ec.Failed, match="too dark"):
        ec.Starting(v)


DEFAULTS = "the-settings-that-are-on-by-default"


class ByThemselves:
    """The PC of D-550 to D-552, which has the made-up hardware: what is on by itself in a version that has it, and what the person chose. LACKS: what is wrong on it."""

    def __init__(self, v, *lacks):
        self.v, self.lacks, self.chosen, self.at_the_start = v, lacks, {}, {}

    def restarted(self):
        self.at_the_start = dict(self.chosen)

    def ssh(self, command):
        c = self.chosen
        if "ujust configure-broadcom-wl enable" in command:
            assert "/proc/acpi/wakeup" in command
            c.update(card="4.0.0", wl=True, unit=True)
        if "ujust configure-broadcom-wl disable" in command:
            assert "sudo rm /etc/systemd/system/lab-no-wake.service" in command and "'blacklist mt76x2u' | sudo tee /etc/modprobe.d/" in command
            c.clear()
            c.update(adapter=True)
        if "ujust password-feedback off" in command:
            c.update(card="0", stars="off", masked=command.count("/dev/null"))
        new, now = self.v.now != "before", self.at_the_start
        if "PROTON_FSR4_UPGRADE=//p" in command:
            card = now.get("card") if "card" in now else "1" if new else ""
            return 0, "" if "the card" in self.lacks else "1" if card == "0" and "an off" in self.lacks or card == "4.0.0" and "a version of FSR 4" in self.lacks else card
        if "/var/tmp/lab-stars.py" in command and "base64" not in command:
            return 0, "****" if new and ("stars" not in c or "stars off" in self.lacks) and "the stars" not in self.lacks else "nothing"
        masked = "masked" in now and "a masked rule" not in self.lacks
        if command == "cat /run/lab-drivers":
            loaded = [x for x, chose in (("brcmfmac", "wl"), ("mt76x2u", "adapter")) if new and not masked and (chose not in now or f"a choice against {x}" in self.lacks)]
            return 0, " ".join(x for x in (*loaded, "hid_logitech_new") if x not in self.lacks)
        if command == "cat /run/lab-port":
            return 0, "enabled " + ("disabled" if new and not masked and ("unit" not in now or "a repair of one's own" in self.lacks) and "the port" not in self.lacks else "enabled")
        if command == "ujust global-fsr4 status portal":
            return 0, "disable" if now.get("card", "1") == "0" or "the switch" in self.lacks else "enable-manifest"
        return None


@pytest.mark.parametrize("lacks, said", [
    ("the card", "nothing is chosen"), ("a version of FSR 4", "after the update"), ("an off", "what was turned off stays off"), ("the stars", "nothing is chosen"), ("stars off", "what was turned off stays off"),
    ("brcmfmac", "nothing is chosen"), ("hid_logitech_new", "the older version"), ("mt76x2u", "after the update"), ("a choice against brcmfmac", "after the update"),
    ("a choice against mt76x2u", "nothing is chosen"), ("a masked rule", "what was turned off stays off"), ("the port", "nothing is chosen"), ("a repair of one's own", "after the update"), ("the switch", "Setup Portal gets the answer that FSR 4 is on")])
def test_a_setting_that_does_not_come_or_a_choice_that_does_not_stay_fails(lacks, said, tmp_path, monkeypatch):
    v = healthy(DEFAULTS, tmp_path, monkeypatch)
    v.disks = ByThemselves(v, lacks)
    ec.CASES[DEFAULTS][0](v)
    assert any(line.startswith("+++ FAILED") and said in line for line in (tmp_path / "case.txt").read_text().split("\n")), (tmp_path / "case.txt").read_text()


def healthy(name, tmp_path, monkeypatch):
    """The PC of this case, on which nothing is wrong."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    if ec.CASES[name][4]:
        v.now = v.next = v.last = "before"
    v.disks = {"settings-in-the-start-proof": Changes, "settings-in-the-start-proof-after-an-update": ChangesOfAnUpdate, "an-older-version-does-not-come-by-itself": lambda: OlderUpdate(v), "the-older-version-once-and-the-daily-update": lambda: PickedOnce(v, monkeypatch), "the-older-version-once-after-the-days-update": lambda: PickedOnce(v, monkeypatch), "the-older-version-once-with-an-added-package": lambda: PickedOnce(v, monkeypatch), "the-older-version-from-the-third-line": lambda: PickedOnce(v, monkeypatch), "a-keyboard-at-a-locked-pc-is-named-after-the-unlocking": lambda: NewKeyboard(v), "steams-folders-are-made-on-an-sd-card": lambda: SteamCard(v), "a-card-that-comes-back-at-once": lambda: QuickCard(v), "a-virtual-display-is-not-on-the-network": VirtualDisplay, "input-remappers-window-and-its-helper-of-root": Remapper, "a-usb-device-waits-until-the-pc-is-unlocked": lambda: Usb(v), "a-pci-device-waits-until-the-pc-is-unlocked": lambda: Slots(v), "a-new-sd-card-waits-until-the-pc-is-unlocked": lambda: CardSlot(v), "a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked": lambda: UsbReader(v), "homebrews-folder-is-run-only-for-its-owner": lambda: Homebrew(v), "an-encrypted-disk-and-the-security-chip": lambda: Secret(v), "a-new-passphrase-with-the-pin": lambda: Secret(v), "a-forgotten-login-password": lambda: Forgotten(v), "a-card-waits-until-the-pc-is-unlocked": lambda: Cards(v), "disks-that-a-person-or-a-program-brings": Disks, "settings-of-the-kernel-that-the-base-leaves-open": Settings, "the-mainboards-bus": Bus, "what-root-does-without-a-password": Asks,
               "services-of-root-that-ask-nobody": OpenServices, "androids-driver-and-programs": Android, "kernel-parts-that-no-game-needs": KernelDoors, "what-another-computer-reaches": Ports, "a-driver-that-hands-out-the-processor": lambda: Driver(v), "a-players-own-start-options": lambda: StartOptions(v),
               "a-restart-past-a-lock": lambda: Lock(v), "a-restored-backup-is-older-than-the-withdrawal": lambda: Restored(v, monkeypatch),
               OWN: lambda: OwnPackages(v, monkeypatch),
               "a-pc-that-goes-off-without-a-word": lambda: WentOff(v, monkeypatch), "a-notice-waits-for-a-full-screen-program": lambda: FullScreen(v, monkeypatch), "a-disk-that-stopped-saving-is-told-after-the-restart": lambda: DiskStops(v, monkeypatch),
               "what-a-player-is-told-when-a-game-closes": lambda: ClosedGames(v, monkeypatch),
               **dict.fromkeys(("a-program-that-crashes", "logged-out-and-in-again", "a-part-of-the-desktop-crashes", "a-launcher-that-writes-its-log-in-another-way"), lambda: Crashing(v, monkeypatch)), "a-notice-that-nobody-saw": lambda: Unseen(v, monkeypatch), "a-disk-that-had-errors-is-told-of": lambda: SickDisk(v, monkeypatch), "weeks-without-an-update": lambda: Weeks(v, monkeypatch), "built-in-drives-at-the-start": lambda: BuiltIn(v), "a-damaged-signature-rule": lambda: SignatureRule(v),
               "two-installations-of-one-version": lambda: Twice(v), "a-check-beside-a-loaded-update-and-a-sleep": lambda: Checked(v), "a-yes-is-for-one-change": lambda: Rights(v, monkeypatch),
               "a-dock-comes-back-at-a-locked-pc": lambda: Dock(v), "a-game-of-another-account": lambda: TwoPlayers(v), "two-games-ask-the-chip-at-once": lambda: TwoGames(v, monkeypatch), "the-way-back-and-a-game-that-asks-for-more": lambda: WayBack(v, monkeypatch), "the-three-keys-on-a-second-keyboard": lambda: TwoKeyboards(v, monkeypatch),
               "a-controller-holds-the-lock-off-and-leaves": lambda: Couch(v), "a-controller-with-a-thousand-reports-a-second": lambda: FastPad(v), "another-linux-on-the-disk-of-tgos": lambda: second_linux(v, monkeypatch), "cards-with-errors-and-cards-of-others": lambda: cards_of_others(v, monkeypatch), "the-look-on-the-desktop": lambda: Look(v, monkeypatch), "a-first-look-at-a-build": lambda: FirstLook(v, monkeypatch), "the-picture-of-the-start": lambda: Startup(v, monkeypatch), "the-look-answers-at-once": lambda: Speed(v, monkeypatch), "the-windows-of-the-look": lambda: Windows(v, monkeypatch),
               "the-notices-of-the-look": lambda: Messages(v, monkeypatch), "a-game-on-one-screen-and-work-on-the-other": lambda: Messages(v, monkeypatch), "media-players-that-come-and-go": lambda: Messages(v, monkeypatch), **{case: functools.partial(desk, v, monkeypatch) for case, (desk, _) in PARTS_OF_THE_DESK.items()}, **dict.fromkeys((IN, FAILS, TWO, CARDS, SHUT, WALLET), lambda: WaysIn(v, monkeypatch)), "a-dragged-window-leaves-no-trail": lambda: Dragged(v, monkeypatch),
               "x11-programs-and-steam-on-the-desktop": lambda: XPrograms(v),
               "the-menus-of-a-right-click": lambda: Menus(v, monkeypatch),
               "the-everyday-programs-of-a-new-pc": lambda: FirstEvening(v, monkeypatch), "typing-japanese-korean-and-chinese": lambda: Writes(v, monkeypatch),
               "packages-of-ones-own-beside-the-everyday-programs": OnTopOfTheImage,
               "the-look-of-the-programs": lambda: Programs(v, monkeypatch), "the-login-screen-takes-the-password": lambda: LoginScreen(v), "a-password-typed-right-after-a-start": lambda: Starts(v),
               **dict.fromkeys(("a-password-typed-at-once", "a-password-typed-at-once-with-two-monitors", "a-password-typed-at-once-with-two-graphics-cards"), lambda: LoginScreen(v, monkeypatch=monkeypatch)),
               "the-apps-that-are-not-kdes": lambda: Apps(v, monkeypatch),
               "the-center-button-opens-the-console-mode": lambda: Holds(v, monkeypatch),
               "the-console-mode-with-a-controller": lambda: Sofa(v, monkeypatch), "the-console-mode-in-the-desktops-place": lambda: Sofa(v, monkeypatch), "the-console-mode-over-other-programs": lambda: Shelf(v, monkeypatch), "random-presses-in-the-console-mode": lambda: Sofa(v, monkeypatch), "signing-in-on-a-large-screen": lambda: Sofa(v, monkeypatch), "the-console-mode-answers-at-once": lambda: QuickSofa(v, monkeypatch),
               "a-start-whose-files-have-no-fs-verity-yet": StoppedWalk, "a-start-with-single-files-without-fs-verity": StoppedWalk, "a-start-after-a-walk-that-stopped": StoppedWalk, "an-update-during-the-first-walk": StoppedWalk,
               "an-update-is-stopped-while-it-is-loaded": Stops, "a-pc-at-work-stays-awake": lambda: Untouched(v, monkeypatch), "a-long-shortage-ends-an-app-and-not-the-desktop": Oomd,
               "a-security-chip-that-linux-cannot-use": lambda: SilentChip(v, monkeypatch), "a-security-chip-that-stops-answering": lambda: SilentChip(v, monkeypatch), "an-update-that-cannot-use-the-chip": lambda: SilentChip(v, monkeypatch), "an-old-version-without-a-chip-gets-the-repair": lambda: SilentChip(v, monkeypatch),
               **dict.fromkeys(("an-update-that-cannot-use-the-chip-and-starts-in-general-mode", "a-chip-that-stops-with-an-update-under-a-menu-of-grub2-mkconfig",
                                "a-chip-that-stops-with-an-update-under-a-menu-that-does-not-count"), lambda: SilentChip(v, monkeypatch)),
               DEFAULTS: lambda: ByThemselves(v),
               "a-clean-pc-answers-for-another": lambda: Players(v, monkeypatch), "programs-that-read-each-other": lambda: Attach(v), "memory-of-games": lambda: Memory(v), "windows-games-and-the-guard-of-the-memory": lambda: Memory(v, monkeypatch), "what-programs-get-of-virtual-machines": lambda: Machines(), "a-wifi-network-without-a-password": Radio, "an-open-network-with-the-name-of-the-one-at-home": lambda: SameName(v), "the-networks-services-keep-only-what-they-use": NetworkServices, "systemds-services-for-containers": Containers, "sockets-of-root-that-any-program-reaches": Doors, "a-dead-screen-and-three-keys": lambda: DeadScreen(v, monkeypatch), "programs-that-run-as-root-for-anybody": AsRoot}.get(name, lambda: Desk(v, monkeypatch) if name in DESKS else None)()
    return v


@pytest.mark.parametrize("name", ec.CASES)
def test_a_case_runs_to_its_end_and_asks_the_shell_nothing_it_cannot_read(name, tmp_path, monkeypatch):
    v = healthy(name, tmp_path, monkeypatch)
    ec.CASES[name][0](v)
    assert v.r.good and not v.r.bad, "a check that a healthy PC does not pass"
    for kind, *rest in v.asked:
        if kind == "ssh":
            done = subprocess.run(["bash", "-n", "-c", rest[0]], capture_output=True, text=True)
            assert done.returncode == 0, f"{rest[0]}\n{done.stderr}"
        if kind == "vm-start.sh" and "--extra" in rest:
            assert "'" not in rest[-1] and '"' not in rest[-1]                    # vm-start.sh splits it at spaces
    assert "MEM=6144" in (tmp_path / "vm.conf").read_text()                       # what a case changes in the VM's settings goes back


MODULES, CLOSED = "/proc/modules", "cat /usr/lib/modprobe.d/tgos-closed-"


@pytest.mark.parametrize("name, part", [
    *(("the-center-button-opens-the-console-mode", part) for part in ("lab-console/reader.py", "reader.py ettings", "sudo ls -l /proc/$p/fd", "button was held for", "is-enabled tgos-console-button", "/proc/$p/cgroup", "coredumpctl")),
    *(("the-console-mode-with-a-controller", part) for part in ("lab-console/reader.py", "tgos-console --in-its-place$", "lab game drawn", "/run/lab-controller", "nmcli -t -f NAME", "kscreen-doctor -o", "coredumpctl")),
    ("random-presses-in-the-console-mode", "-u lab-monkey-"), ("random-presses-in-the-console-mode", "coredumpctl"), ("the-console-mode-in-the-desktops-place", "coredumpctl"), ("the-console-mode-in-the-desktops-place", "tgos-console --in-its-place$"),
    *((IN, part) for part in ("VirtualKeyboard visible", "authentication failure", "org.tgos.SignIn Letters", "coredumpctl", "avc: +denied", "org/tgos/signin/|", "tgos-lock: ")), (FAILS, "tgos-sign-in: "), (FAILS, "sudo pgrep -u plasmalogin"),
    *(("the-windows-of-the-look", part) for part in ("supportInformation", "loadedEffects", "activeEffects", "is-active lab-preview", "print ($14 + $15)", "NRestarts", "_COMM=kwin_wayland | grep -viE")),
    *(("the-look-on-the-desktop", part) for part in ("python3 -W ignore", "wpctl", "isEffectLoaded", "loadedEffects", "pgrep -x ark", "NRestarts", "-t ksplashqml", "before-tgos-look")),
    *(("the-look-of-the-programs", part) for part in ("p=$(pgrep", "lab-asked 2>", "lab-opens.py 7", ".qml:[0-9]+", "coredumpctl")),
    *(("the-apps-that-are-not-kdes", part) for part in ("lab-app-reader.py '[t]gos/welcome$'", "[s]etup-portal|[z]enity", "cat ~/.local/state", "flatpak info", "Theme pars", "coredumpctl")),
    *(("the-notices-of-the-look", part) for part in ("python3 -W ignore ~/lab-reader.py", "cat ~/lab-said", "echo $HOME", "--pipe python3", "stat -c %s ~/Holiday.mkv.part", "test -e ~/Holiday.mkv", "-t plasmashell -t kwin_wayland", "NRestarts")),
    ("a-game-on-one-screen-and-work-on-the-other", "kscreen-doctor"),
    *(("x11-programs-and-steam-on-the-desktop", part) for part in ("rpm -qf", "-x Xwayland", "cat ~/lab-typed", "coredumpctl")),
    ("fifty-starts", "systemctl --failed --no-legend"), ("a-network-folder-that-is-not-there", "NRestarts"), ("an-update-while-the-files-get-fs-verity", "base64 -d <<<"), ("an-update-while-the-files-get-fs-verity", 'grep "avc:  denied"'), ("a-month-without-the-internet", "/dev/tcp/registry"), ("full-disk", "avc: +denied"), ("services-go-and-come", "ActiveState systemd-journald"),
    ("the-desktop-on-a-full-disk", "test -e /run/systemd/journal/flushed"), ("a-network-folder-that-is-not-there", "findmnt /var/mnt/nas"), ("the-dashboard-ends", "pgrep -f bin/tgos-dashboard"),
    ("what-a-program-can-make-the-kernel-load", MODULES), ("what-a-program-can-make-the-kernel-load", "socket.socket(2"), ("what-a-program-can-make-the-kernel-load", "type bond"), ("networks-that-people-use", "PREROUTING -j TEE"), ("steam-and-a-windows-program-start", MODULES), ("steam-and-a-windows-program-start", CLOSED),
    ("steam-and-a-windows-program-start", "sys_io_uring_setup"), ("disks-that-a-person-or-a-program-brings", MODULES), ("disks-that-a-person-or-a-program-brings", "udisksctl mount --no-user"), ("disks-that-a-person-or-a-program-brings", "loop[0-9]+: p1"), ("what-root-does-without-a-password", "IPAddressDeny uupd"),
    ("what-root-does-without-a-password", "-u polkit.service"), ("networks-that-people-use", MODULES), ("networks-that-people-use", CLOSED), ("a-card-waits-until-the-pc-is-unlocked", "findmnt -nro"), ("a-card-waits-until-the-pc-is-unlocked", "list-units --failed"),
    ("a-usb-device-waits-until-the-pc-is-unlocked", "grep -lxsF"), ("a-new-sd-card-waits-until-the-pc-is-unlocked", "/sys/block/mmcblk*"), ("input-remappers-window-and-its-helper-of-root", "sleep 1; sudo cat /run/lab-heard"),
    ("homebrews-folder-is-run-only-for-its-owner", "echo; cat /run/lab-who"), ("steams-folders-are-made-on-an-sd-card", "findmnt -n"), ("steams-folders-are-made-on-an-sd-card", "Steam's folders on"), ("a-keyboard-at-a-locked-pc-is-named-after-the-unlocking", "It calls itself"),
    ("a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked", "findmnt -nro"), ("a-pci-device-waits-until-the-pc-is-unlocked", "/sys/bus/pci/devices/*; do echo"), ("a-pci-device-waits-until-the-pc-is-unlocked", "ls /sys/class/net"),
    ("a-driver-that-hands-out-the-processor", MODULES), ("a-players-own-start-options", MODULES), ("a-players-own-start-options", "sudo modprobe lpc_ich"), ("a-players-own-start-options", "d[\"guards\"]"), ("a-driver-that-hands-out-the-processor", "tgos mode status"), ("programs-that-read-each-other", "tgos mode status"), ("memory-of-games", "tgos-memory-guard.service"), ("memory-of-games", "tgos-memory-guard check"), ("memory-of-games", "-p $!"), ("memory-of-games", "tgos mode status"), ("what-programs-get-of-virtual-machines", MODULES),
    ("sockets-of-root-that-any-program-reaches", "ListHomes"), ("general-mode-chosen-and-taken-back", "grub2-editenv - list | sort"), ("a-new-grub-with-the-update", "sha256sum /boot/efi"),
    ("an-old-boot-menu-and-new-kernel-arguments", "test -s /boot/grub2/grub.cfg"), ("a-crash-is-kept-and-told", "[t]gos-dashboard --crash-notice'"), ("a-crash-is-kept-and-told", "system-crash-*.raw"), ("a-crash-on-a-full-disk", "cat /sys/firmware/efi/efivars/dump"),
    ("another-person-at-the-screen", "pgrep -u lab-second -x plasmashell"), ("another-person-at-the-screen", "systemctl --user --failed"), ("another-person-at-the-screen", "grep -c 'frames in'"), ("the-sound-devices-go", "pactl list short sources"), ("the-sound-devices-go", "systemctl --user --failed"),
    ("an-old-version-loads-one-that-hangs", "20-tgos-count-starts.conf"), ("a-report-that-hides-an-iommu-that-is-off", "def count_measured_state"),
    ("a-report-that-hides-an-iommu-that-is-off", "def prove_key"),
    (OWN, "rpm-ostree status --json"), (OWN, "rpm -q cowsay hello"), (OWN, "failed-updates.json; then"), (OWN, "did not finish starting on this PC|sudo rpm-ostree"), (OWN, "base64 -d <<<"), (OWN, "is-active uupd.service"), (OWN, "date +%s"), (OWN, ec.BOOT_ID), (OWN, "2>&1 | tail -3"),
    ("two-installations-of-one-version", "ostree admin status --json"), ("two-installations-of-one-version", "readlink -f /sysroot"), ("two-installations-of-one-version", "failed-updates status --json"),
    ("two-installations-of-one-version", "failed-updates.json"), ("two-installations-of-one-version", "back-now"), ("a-check-beside-a-loaded-update-and-a-sleep", "/run/ostree/staged-deployment"),
    ("a-check-beside-a-loaded-update-and-a-sleep", "/run/tgos/status.json"), ("a-check-beside-a-loaded-update-and-a-sleep", "-P InvocationID"), ("a-check-beside-a-loaded-update-and-a-sleep", "PM: suspend exit"),
    ("an-open-network-with-the-name-of-the-one-at-home", "type AP"), ("an-open-network-with-the-name-of-the-one-at-home", "nmcli con add"), ("an-open-network-with-the-name-of-the-one-at-home", "station dump"), ("an-open-network-with-the-name-of-the-one-at-home", "get-zone-of-interface"),
    ("an-open-network-with-the-name-of-the-one-at-home", "exec lab python3 - 22"), ("an-open-network-with-the-name-of-the-one-at-home", "python3 -I - 4"), ("an-open-network-with-the-name-of-the-one-at-home", "nmcli -s con show"), ("an-open-network-with-the-name-of-the-one-at-home", "avc: +denied"),
    ("a-yes-is-for-one-change", "grep ^next_entry="), ("a-yes-is-for-one-change", "cat answer-"), ("a-yes-is-for-one-change", "gpasswd -d"), ("a-yes-is-for-one-change", "-u polkit.service"),
    ("a-yes-is-for-one-change", "cat /run/lab-offline.txt"), ("a-yes-is-for-one-change", "8089/healthz"), ("a-dock-comes-back-at-a-locked-pc", "cd /sys/bus/usb/devices"), ("a-dock-comes-back-at-a-locked-pc", "urbnum"),
    ("a-dock-comes-back-at-a-locked-pc", "-P MainPID"), ("a-dock-comes-back-at-a-locked-pc", "DOCK"), ("a-game-of-another-account", "fc2e22bc6ee647b6b90729ab34a250b1"), ("a-game-of-another-account", "-H tgos why"),
    *(("a-restored-backup-is-older-than-the-withdrawal", part) for part in ("cat ~/lab-backup", "/dev/tcp/registry", "failed-updates status --json", "ostree admin status", "names version", "echo exit $?; sudo systemctl stop", "/run/tgos/update-notice.json")),
    ("two-games-ask-the-chip-at-once", "tpm2_getcap"), ("two-games-ask-the-chip-at-once", "mkdir /tmp/lab-games"), ("two-games-ask-the-chip-at-once", "cat /tmp/lab-games/"),
    ("the-way-back-and-a-game-that-asks-for-more", "/usr/lib/os-release"), ("the-way-back-and-a-game-that-asks-for-more", "tgos attest"), ("the-way-back-and-a-game-that-asks-for-more", "cat /tmp/lab-game.json"), ("the-way-back-and-a-game-that-asks-for-more", "def prove_key"),
    ("the-way-back-and-a-game-that-asks-for-more", "tgos-updates back"), ("the-way-back-and-a-game-that-asks-for-more", "failed-updates.json"), ("the-way-back-and-a-game-that-asks-for-more", "bootc upgrade"),
    *(("a-controller-holds-the-lock-off-and-leaves", part) for part in ("GetActive", "unlock-session", "loginctl lock-session", "cut -d' ' -f1 /proc/uptime", "/run/lab-pad.do", "cat /run/lab-pad.txt", "SimulateUserActivity", "MainPID", "head -c 24")),
    ("a-controller-with-a-thousand-reports-a-second", "/var/lab-fast-pad.py '"), ("a-controller-with-a-thousand-reports-a-second", "SimulateUserActivity; true"),
    ("a-pc-that-goes-off-without-a-word", "lab-notices.service; journalctl"), ("a-pc-that-goes-off-without-a-word", "-u tgos-crash-report.service"), ("a-pc-that-goes-off-without-a-word", "avc: +denied"),
    ("a-pc-that-goes-off-without-a-word", "[t]gos-dashboard --page problems"), ("a-notice-waits-for-a-full-screen-program", "lab-notices.service; journalctl"), ("a-notice-waits-for-a-full-screen-program", "local/state/tgos/crash-told"),
    *(("the-older-version-once-and-the-daily-update", part) for part in ("id -u lab-anna", "chpasswd", "status --json")), *(("the-older-version-once-with-an-added-package", part) for part in ("rpm-ostree install cowsay", "chpasswd", "rpm -q --qf")), *(("the-older-version-once-after-the-days-update", part) for part in ("id -u lab-anna", "Finished uupd.service", "tomorrow 04:00")),
    *(("the-older-version-from-the-third-line", part) for part in ("editenv - list | sort", "ostree admin pin", "rpm-ostree install cowsay", "chpasswd", "id -u lab-anna", "rpm -q --qf", "status --json", "btime")),
    ("a-notice-waits-for-a-full-screen-program", "Inhibited"), ("a-notice-waits-for-a-full-screen-program", "--(update|crash)-notice"), ("a-notice-waits-for-a-full-screen-program", "is-active tgos-crash-notice.service"),
    ("a-program-that-crashes", "member=Notify$"), ("a-program-that-crashes", "grep ' lab-tool '"), ("a-program-that-crashes", "tgos why --list"), ("a-program-that-crashes", "pgrep -c -u tgos"), ("a-part-of-the-desktop-crashes", "member=Notify$"),
    ("a-notice-that-nobody-saw", "member=Notify$"), ("a-notice-that-nobody-saw", "tgos/waiting"), ("a-notice-that-nobody-saw", "Inhibited"), ("a-notice-that-nobody-saw", "tgos why --list"), ("a-notice-that-nobody-saw", "--timestamp=unix"),
    ("a-part-of-the-desktop-crashes", "-x plasmashell | xargs"), ("a-part-of-the-desktop-crashes", "grep ' Xwayland '"), ("a-launcher-that-writes-its-log-in-another-way", "member=Notify$"),
    ("a-launcher-that-writes-its-log-in-another-way", "tgos why"),
    ("what-a-player-is-told-when-a-game-closes", "lab-notices.service; journalctl"), ("what-a-player-is-told-when-a-game-closes", "tgos why --list"), ("weeks-without-an-update", "lab-notices.service; journalctl"),
    ("weeks-without-an-update", "/run/tgos/update-notice.json"), ("weeks-without-an-update", "update-tries.json"), ("weeks-without-an-update", "/dev/tcp/registry"), ("a-damaged-signature-rule", "sudo cat /etc/containers/policy.json"),
    ("a-disk-that-had-errors-is-told-of", "/devinfo/1/error_stats"), ("a-disk-that-had-errors-is-told-of", "lab-notices.service; journalctl"), ("a-disk-that-had-errors-is-told-of", "findmnt -vno SOURCE"), ("a-disk-that-had-errors-is-told-of", "sudo dmsetup load"),
    ("cards-with-errors-and-cards-of-others", "findmnt -nro"), ("cards-with-errors-and-cards-of-others", "stat -c '%a %U'"), ("cards-with-errors-and-cards-of-others", "touch /run/media"), ("cards-with-errors-and-cards-of-others", "lab-notices.service; journalctl"),
    ("cards-with-errors-and-cards-of-others", "sudo -u lab-second env"),
    ("another-linux-on-the-disk-of-tgos", "S1SUSPEND"), ("another-linux-on-the-disk-of-tgos", "swapon --show"),
    ("built-in-drives-at-the-start", "mountpoint -q"), ("built-in-drives-at-the-start", "-u ublue-os-media-automount.service"), ("built-in-drives-at-the-start", "tgos-game-drives --vdf"), ("built-in-drives-at-the-start", "lsblk -no FSTYPE"),
    ("a-damaged-signature-rule", "sudo truncate"), ("a-damaged-signature-rule", "policy.json.damaged"), ("a-damaged-signature-rule", "bootc switch --enforce"), ("a-damaged-signature-rule", "-u tgos-update-rule.service"),
    ("a-forgotten-login-password", "su -c true"), ("a-forgotten-login-password", "sudo stat -c"), ("a-forgotten-login-password", "journalctl -b -1"), ("a-new-passphrase-with-the-pin", "--test-passphrase"), ("a-new-passphrase-with-the-pin", "luksDump"), ("a-new-passphrase-with-the-pin", "unshare -m"), ("a-new-passphrase-with-the-pin", "mkfs.btrfs"),
    ("the-three-keys-on-a-second-keyboard", "base64 -d | sudo python3 -I -"), ("the-three-keys-on-a-second-keyboard", "is-system-running"), ("the-three-keys-on-a-second-keyboard", "journalctl -b -1"), ("the-three-keys-on-a-second-keyboard", "lab.keys=1 /proc/cmdline")])
def test_a_lost_connection_is_not_the_answer_nothing(name, part, tmp_path, monkeypatch):
    """KI-411: "no module is loaded" and "nobody answered" were the same to these checks. Each answer to the question is lost once, and the case must not pass then."""
    def passes(lost: int) -> tuple[bool, int]:
        """Whether the case passes when this answer is lost, and how often it has asked."""
        (folder := tmp_path / str(lost)).mkdir()
        with monkeypatch.context() as here:
            v, asked = healthy(name, folder, here), []
            ssh = v.ssh

            def answers(command, timeout=900):
                if part in command:
                    asked.append(command)
                return (255, "") if part in command and len(asked) == lost else ssh(command, timeout)
            v.ssh = answers
            try:
                ec.CASES[name][0](v)
            except ec.Failed:
                return False, len(asked)
            return not v.r.bad, len(asked)
    good, times = passes(0)
    assert good and times
    assert [n for n in range(1, times + 1) if passes(n)[0]] == []


def test_a_new_start_can_only_be_told_from_a_known_one(tmp_path, monkeypatch):
    """KI-411: when the question which start this is got no answer, the start that still ran counted as the new one."""
    v = ec.Vm(ec.Report(tmp_path / "case.txt"))
    v.ssh, v.up = lambda command, timeout=900: (0, "the start that still runs"), lambda: ""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v.another_start("the start before")
    with pytest.raises(ec.Failed):
        v.another_start("")


def test_a_boot_menu_that_does_not_wait_is_a_failure(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.starts_by_itself = True
    ec.hours_at_the_boot_menu(v)
    assert v.r.bad == 1 and "FAILED: the PC is still at its boot menu after 1 hours" in (tmp_path / "case.txt").read_text()


def test_all_leaves_out_the_cases_that_take_as_long_as_they_are_told():
    """`all` is for the cases that end by themselves; --hours is a week by default."""
    text = (REPO / "lab/edge-cases.py").read_text()
    assert '"all" in a.cases and c[3])' in text
    assert {n for n, c in ec.CASES.items() if not c[3]} == {"days-without-a-restart", "starts-until-one-waits", "hours-at-the-boot-menu", "hours-at-the-login-screen", "hours-at-the-screen-for-the-key"}


@pytest.mark.parametrize("without, bad", [("set", 1), ("told", 10), ("second", 3), ("ordered", 1), ("frozen", 1), ("locks", 2), ("kept", 1), ("drawn", 3), ("leaves", 2), ("at_the_login", 1)])
def test_a_pc_without_the_keys_or_the_messages_does_not_pass(without, bad, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = DeadScreen(v, monkeypatch)
    setattr(v.disks, without, False)
    ec.CASES["a-dead-screen-and-three-keys"][0](v)
    assert v.r.bad == bad
    came_back, gone = v.disks.stops                                               # the lines that the case writes are lines that TGOS reads
    assert (came_back.state, came_back.named, gone.state, gone.card) == ("recovered", [("game.exe", 4242)], "failed", True)


COMES_AGAIN = "a-failed-version-comes-again-at-the-shutdown"


def test_a_failed_version_that_starts_again_after_the_shutdown_is_a_failure_and_its_journal_is_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.removes_it = False
    ec.CASES[COMES_AGAIN][0](v)
    said = (tmp_path / "case.txt").read_text()
    assert v.r.bad == 1 and "FAILED: round 1, bootc asked all the time" in said and "--- TGOS, rpm-ostree and greenboot at that shutdown:" in said


def test_the_rounds_of_a_failed_version_that_comes_again_differ(tmp_path, monkeypatch):
    """bootc asks, then rpm-ostree's service is gone, then an ordinary restart; and every command is one that the shell can read."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.rounds = 3
    ec.CASES[COMES_AGAIN][0](v)
    said = (tmp_path / "case.txt").read_text()
    assert v.r.bad == 0 and all(x in said for x in ("round 1, bootc asked all the time", "round 2, rpm-ostree's service had ended before", "round 3, an ordinary restart"))
    for command in (x[1] for x in v.asked if x[0] == "ssh"):
        assert subprocess.run(["bash", "-n", "-c", command], capture_output=True).returncode == 0, command


def test_a_run_in_which_nobody_held_ostrees_lock_shows_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.lock_is_met = False
    ec.CASES[COMES_AGAIN][0](v)
    assert v.r.bad == 1 and "FAILED: rpm-ostree was refused ostree's lock at least once in these rounds (0 times)" in (tmp_path / "case.txt").read_text()


def test_a_run_in_which_rpm_ostrees_service_never_ended_does_not_show_the_other_way(tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.rounds, v.stays = 3, True
    ec.CASES[COMES_AGAIN][0](v)
    assert v.r.bad == 1 and "FAILED: in 0 round(s) rpm-ostree's service was gone" in (tmp_path / "case.txt").read_text()


@pytest.mark.parametrize("what, says", [({"has_words": False}, "in every round TGOS said what it did with greenboot's trigger (not in [1, 2])"),
                                        ({"removes_it": False}, "round 1: ostree was told not to write it into the boot menu (0)")], ids=["no word", "not locked"])
def test_a_shutdown_that_says_nothing_of_the_trigger_is_found(what, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    vars(v).update(what)
    v.rounds = 2
    ec.CASES["a-version-that-was-left-comes-again-at-the-shutdown"][0](v)
    said = (tmp_path / "case.txt").read_text()
    assert v.r.bad and "FAILED: " + says in said and ("--- round 1, the whole end of that shutdown:" in said) is ("has_words" in what)


def test_the_lab_looks_for_words_that_the_program_says():
    said = (REPO / "image/files/usr/libexec/tgos/tgos-failed-updates").read_text()
    assert '"It was removed again;"' in said and '"It does not start: the PC shuts down' in said
    assert "Until then this PC doesn't have the fixes in " in said


@pytest.mark.parametrize("said, status, wrong", [
    ("[   99.1] reboot: Restarting system", "running", ""),
    ("[   40.2] systemd[1]: Stopping sshd.service\nBdsDxe: starting Boot0001", "running", "the PC was reset in the middle of it"),
    ("[   40.2] Kernel panic - not syncing: Fatal exception", "watchdog", "the watchdog ran out"),
    ("[   40.2] systemd[1]: Stopping sshd.service", "running", "the kernel did not end it")])
def test_a_restart_that_the_kernel_did_not_end_is_told_apart(said, status, wrong, tmp_path, monkeypatch):
    """KI-284: after a crash the watchdog resets the PC within a minute or two, and from outside that looks like an ordinary restart."""
    v, now = Dry(tmp_path), [0.0]
    monkeypatch.setattr(ec.time, "time", lambda: now[0])
    monkeypatch.setattr(ec.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    v.console, v.another_start = lambda most=150: said, lambda old: None

    def qmp(command, **arguments):
        v.asked.append((command, arguments))
        return {"return": {"status": status} if command == "query-status" else "RIP=0010:"}
    v.qmp = qmp
    took, why = ec.Edge.restart_and_look(v, "an-old-start")
    assert wrong in why and bool(why) is bool(wrong) and (took < 5) is (why != "the kernel did not end it")
    pressed = [c for c in v.asked if c[0] == "send-key"]
    assert len(pressed) == (5 if why == "the kernel did not end it" else 0)
    assert [c[0] for c in v.asked if c[0] in ("system_reset", "cont")] == (["system_reset", "cont"] if status == "watchdog" else [])


@pytest.mark.parametrize("what", [{"shutdown_lines": "0"}, {"keeps": False}, {"wrong": "the PC was reset in the middle of it"}])
def test_the_lab_notices_a_restart_that_lost_something(what, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    vars(v).update(what)
    ec.CASES["an-ordinary-restart-right-after-the-first-update"][0](v)
    assert v.r.bad >= 1 and "--- the console since the restart:" in (tmp_path / "case.txt").read_text()


@pytest.mark.parametrize("change, says", [
    (lambda s: s.who.update({"tokio-rt-worker": 40}), "only TGOS's own program"),
    (lambda s: s.who.clear(), "only TGOS's own program"),
    (lambda s: setattr(s, "room", 600), "the disk's metadata has little room"),
    (lambda s: s.did["bootc"].update({"room": 600}), "bootc: no stop made the file system read-only"),
    *((lambda s, kind=kind: s.did[kind].update({"read-only": kind}), f"{kind}: no stop made the file system read-only") for kind in ("uupd", "bootc", "rpm-ostree")),
    (lambda s: s.did["uupd"].update({"written": 1, "ended": 1}), "uupd did not ask for the switch, and most stops came"),
    (lambda s: s.did["rpm-ostree"].update({"written": 2, "switch": 1}), "rpm-ostree did not ask for the switch, and most stops came"),
    (lambda s: s.did["bootc"].update({"written": 2, "switched": 1}), "bootc did not ask for the switch, and most stops came"),
    (lambda s: setattr(s, "loses", True), "what was saved right before the restart: gone"),
    (lambda s: setattr(s, "console", "[   40.1] lab-stop: an updater asked for the switch after all"), "restart 1, while bootc loads the update"),
    (lambda s: setattr(s, "console", "[   40.1] BTRFS info (device vda3 state E): forced readonly"), "restart 1, while bootc loads the update"),
    *((lambda s, when=when: setattr(s, "when", when), "restart 1, while bootc loads the update") for when in ("switch", "ended", "too late", "", "Traceback\nOSError: no")),
    (lambda s: s.walk.update({"when": "switched"}), "TGOS's own program was stopped"),
    (lambda s: s.walk.update({"finished": False}), "TGOS's own program was stopped"),
    (lambda s: s.walk.update({"when": "too late"}), "TGOS's own program was stopped"),
    (lambda s: s.walk.update({"read-only": "Read-only file system"}), "TGOS's own program was stopped"),
    (lambda s: setattr(s, "unmarked", 1), "every version has its mark")])
def test_the_case_of_the_stopped_update_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Stops()
    change(v.disks)
    if v.disks.console:
        v.console = lambda most=150: v.disks.console
    ec.CASES["an-update-is-stopped-while-it-is-loaded"][0](v)
    failed = [x for x in (tmp_path / "case.txt").read_text().splitlines() if x.startswith("+++ FAILED")]
    assert len(failed) == v.r.bad == 1 and says in failed[0], failed


@pytest.mark.parametrize("what, says", [({"asked_by": {"ostree": 40}}, "the daily update switched"), ({"asked_by": {"tgos-verity-mig": 1}}, "the daily update switched"),
                                        ({"start_sets": False}, "the start set ostree right")], ids=str)
def test_the_lab_notices_a_start_that_does_not_set_ostree_right(what, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    vars(v).update(what)
    ec.CASES["an-update-while-the-files-get-fs-verity"][0](v)
    failed = [x for x in (tmp_path / "case.txt").read_text().splitlines() if x.startswith("+++ FAILED")]
    assert len(failed) == v.r.bad == 1 and says in failed[0], failed


def test_the_case_about_the_files_takes_the_marks_away_before_its_walk(tmp_path, monkeypatch):
    """The preparation of the lab's PC lasts longer than the walk, so every version has its mark when the case begins, and the program would say that it has nothing to do."""
    without_a_vm(tmp_path, monkeypatch)
    v, marked = Dry(tmp_path), [True]
    ssh = v.ssh

    def answer(command, timeout=900):
        if "chmod -t /sysroot/ostree/deploy/" in command:
            marked[0] = False
        code, said = ssh(command, timeout)
        if marked[0] and "journalctl -b -o cat --no-pager -u tgos-verity-migrate.service" in command:
            said = "tgos-verity-migrate: the files of every deployment have fs-verity already"
        return code, said
    v.ssh = answer
    ec.CASES["an-update-while-the-files-get-fs-verity"][0](v)
    assert not marked[0] and v.r.bad == 0, (tmp_path / "case.txt").read_text()


@pytest.mark.parametrize("order", ["0\n12000001\n80000000\n75000000", "42000000\n12000001\n60000000\n43000000"], ids=["TuneD gave up", "TuneD waited"])
def test_the_lab_notices_a_tuned_that_waited_for_the_way_back(order, tmp_path, monkeypatch):
    """KI-281: a TuneD that waits and does not give up counts too, because the login waited with it."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.order = order
    ec.CASES["cuts-with-a-broken-update"][0](v)
    assert v.r.bad == 1 and "FAILED: round 1, the start that made the way back permanent: TuneD was up before greenboot's check began" in (tmp_path / "case.txt").read_text()


class Changes:
    """What TGOS's initrd says of the settings of a PC (D-335), start by start, in the case settings-in-the-start-proof. LACKS: what does not work."""
    LABS = ("rights A /etc/sudoers.d/90-tgos-lab", "switches A /etc/systemd/system/multi-user.target.wants/sshd.service", "other A /etc/pki/tls/certs/32a4a7ed.0")
    PLANTED = {"services A /etc/systemd/system/tgos-lab-added.service", "switches A /etc/systemd/system/multi-user.target.wants/tgos-lab-added.service",
               "dropins A /etc/systemd/system/chronyd.service.d/50-tgos-lab.conf", "services A /usr/local/lib/systemd/system/tgos-lab-local.service"}
    KINDS = ("services", "dropins", "switches", "loader", "kernel", "devices", "rights", "scripts", "programs", "extensions", "mounts", "other")

    def __init__(self, lacks="", knows=True):
        self.lacks, self.knows, self.there, self.seen, self.over, self.covered, self.once = lacks, knows, set(), set(), False, False, set()

    def restarted(self):
        self.seen, self.covered = self.there | self.once, self.over
        self.once = self.once if "lists that systemd writes again" in self.lacks else set()

    def words(self):
        deployment = f"tgos-deployment:composefs-verity:cfs-sha256:{'ab' * 32}"
        if self.covered and self.knows and "a layer that is seen" not in self.lacks:
            deployment = "tgos-deployment:unpinned:usr-covered"
        count = {k: sum(x.startswith(k + " ") for x in [*self.LABS, *self.seen]) for k in self.KINDS}
        settings = ["tgos-settings:unreadable" if self.covered else "tgos-settings:v1;" + ";".join(f"{k}={n}" for k, n in count.items())] if self.knows else []
        return [Dry.word, *settings, deployment]

    def ssh(self, command):
        if command.startswith("test -e /usr/lib/dracut/modules.d/99tgos-pin/tgos-read-settings.sh"):
            return int(not self.knows), ""
        if command == "tar -C /usr/lib/tgos/data -c . | base64 -w0":
            with tarfile.open(fileobj=(data := io.BytesIO()), mode="w") as t:
                for name, entries in (("boot-files", [{"releases": ["image build x"], "initrd": [{"sha256": "bb"}], "pins_deployment": False}]), ("deployments", [])):
                    text = json.dumps({"entries": entries}).encode()
                    (member := tarfile.TarInfo(f"./reference/{name}.json")).size = len(text)
                    t.addfile(member, io.BytesIO(text))
            return 0, base64.b64encode(data.getvalue()).decode()
        if "/.ostree.cfs" in command:
            return 0, "ab" * 32 + "  /sysroot/ostree/deploy/default/deploy/x.0/.ostree.cfs"
        if "restart plasmalogin.service" in command and "what the login screen writes" in self.lacks:
            self.there.add("programs A /var/lib/plasmalogin/.local/share/kwin/x")
        if "set-property" in command and "what the PC writes itself" in self.lacks:
            self.there.add("dropins A /etc/systemd/system.control/user-1000.slice.d/50-CPUWeight.conf")
        if "enable tgos-lab-added.service" in command:
            self.there |= self.PLANTED
        if "disable tgos-lab-added.service" in command:
            self.there -= self.PLANTED
            self.there.add("other A /etc/fstab.before")
            if "a /var of its own" not in self.lacks:
                self.there.add("programs A /usr/local/bin/tgos-lab-there")
        if "rm /etc/fstab.before" in command:
            self.there = set()
        if command.endswith("tee /usr/bin/tgos-lab-over && sudo chmod 755 /usr/bin/tgos-lab-over"):
            self.over = True
        if command == "tgos-lab-over":
            return 0, "over" if self.covered else ""
        if "tpm2-measure.log" in command:
            return 0, "\n".join(self.words())
        if "/run/tgos-settings/changed" in command:
            return 0, "\n".join(sorted([*self.LABS, *self.seen])) if self.knows else ""
        if " attest --verifier " in command:
            named = " ".join(self.LABS[:1]) if "a result without names" in self.lacks else ""
            checks = [{"id": "K-11", "status": "fail" if "unpinned" in self.words()[-1] else "pass", "basis": "measured", "detail": "x"}]
            if self.knows:
                checks.append({"id": "K-14", "status": "unknown" if self.covered else "warn", "basis": "measured", "detail": named})
            return 3, json.dumps({"result": {"attestation_key": {"proof": "certified" if getattr(self, "proves", True) else "missing"}, "checks": checks}})
        return None


@pytest.mark.parametrize("lacks, said", [
    ("what the login screen writes", "after a login at the screen, with what the base writes for each account: beside the lab's own changes the initrd found ['/var/lib/plasmalogin/.local/share/kwin/x']"),
    ("what the PC writes itself", "after a login at the screen, with what the base writes for each account: beside the lab's own changes the initrd found ['/etc/systemd/system.control"),
    ("a /var of its own", "with a /var of its own: beside the lab's own changes the initrd found ['/etc/fstab.before']"),
    ("a layer that is seen", "with a layer over /usr: the word about the deployment"),
    ("a result without names", "the verifier's result names none of them")])
def test_settings_that_are_not_in_the_proof_do_not_pass(lacks, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Changes(lacks)
    ec.CASES["settings-in-the-start-proof"][0](v)
    v.r.file.flush()
    assert v.r.bad and any(said in line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED"))


def test_a_version_before_the_settings_word_shows_the_layer_over_usr_as_pinned(tmp_path, monkeypatch):
    """KI-376 as 0.1.10 has it: the case passes there when the old mistake is seen."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Changes(knows=False)
    ec.CASES["settings-in-the-start-proof"][0](v)
    assert v.r.good and not v.r.bad


class ChangesOfAnUpdate(Changes):
    """The same on a PC whose older version did not know D-335. SAME: the list of libraries is the same in both versions."""
    def __init__(self, lacks="", same=False):
        super().__init__(lacks)
        self.once = {"devices M /etc/udev/hwdb.bin"} | ({"loader M /etc/ld.so.cache"} if not same or lacks == "a list that did not change" else set())
        self.same, self.looks = same, 0

    def ssh(self, command):
        if command.startswith("stat -c") and "/usr/etc/udev/hwdb.bin" in command:
            self.looks += 1                                 # each start writes them again; the version that is there brings its own
            new = {"/etc/ld.so.cache": "a" if self.same or self.looks > 1 else "b", "/usr/etc/ld.so.cache": "a", "/etc/udev/hwdb.bin": "c" if self.looks > 1 else "d", "/usr/etc/udev/hwdb.bin": "c"}
            return 0, "1970-01-01 00:00:00.000000000 +0000 /usr\n" + "\n".join(f"{letter * 64}  {name}" for name, letter in new.items())
        return super().ssh(command)


def test_lists_that_stay_changed_after_an_update_do_not_pass(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.now = v.next = v.last = "before"
    v.disks = ChangesOfAnUpdate("lists that systemd writes again")
    ec.CASES["settings-in-the-start-proof-after-an-update"][0](v)
    v.r.file.flush()
    assert v.r.bad == 1 and "+++ FAILED: the next start: beside the lab's own changes the initrd found ['/etc/ld.so.cache', '/etc/udev/hwdb.bin']" in (tmp_path / "case.txt").read_text()


@pytest.mark.parametrize("lacks, bad", [("", 0), ("a list that did not change", 1)])
def test_an_update_with_the_same_libraries_shows_only_the_other_list(tmp_path, monkeypatch, lacks, bad):
    """From 0.1.10 to a build on the same base (E-1051): the list of libraries is the same file, and the start proof does not name it."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.now = v.next = v.last = "before"
    v.disks = ChangesOfAnUpdate(lacks, same=True)
    ec.CASES["settings-in-the-start-proof-after-an-update"][0](v)
    v.r.file.flush()
    assert v.r.bad == bad and "the older version's differ in ['/etc/udev/hwdb.bin']" in (tmp_path / "case.txt").read_text()


GOOD = Dry.word


@pytest.mark.parametrize("answers, said", [
    ({"word": GOOD.replace("v3", "v2").removesuffix(";guard=on")}, "of version 3"),
    ({"word": GOOD.replace("guard=on", "guard=off")}, "with the guard of the memory"),
    ({"word": GOOD.replace("kernel=1", "kernel=7.3.5")}, "with this kernel"),
    ({"word": GOOD + "\n" + GOOD}, "one posture word"),
    ({"word": ""}, "one posture word"),
    ({"judged": {**Dry.judged, True: (3, "unknown", "")}}, "a start with an IOMMU: K-13 says unknown"),
    ({"judged": {**Dry.judged, False: (3, "pass", "")}}, "a start without an IOMMU: K-13 says pass"),
    ({"judged": {**Dry.judged, False: (1, "fail", "a group was identity")}}, "and it says why"),
    ({"listed": {"0.1.8": "aa"}}, "own list names its initrd"),
    ({"checked": (1, Dry.checked[1] + "\nFAIL signature: not the AK's")}, "nothing failed"),
    ({"checked": (3, Dry.checked[1] + "\nFAIL signature: not the AK's")}, "nothing failed"),
    ({"checked": (2, "tpm2_checkquote is missing")}, "nothing failed"),
    ({"checked": (3, "NOTE freshness: not checked (--nonce-unknown)")}, "the data of the firmware's events"),
])
def test_an_answer_that_falls_short_fails_the_case_of_two_verifiers(answers, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    for name, answer in answers.items():
        setattr(v, name, answer)
    ec.CASES["a-protected-start-judged-by-two-verifiers"][0](v)
    v.r.file.flush()
    assert any(said in line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED"))


@pytest.mark.parametrize("which, answer, said", [
    ((False, False, True), ("pass", "measured+attester-reported"), "this checkout's verifier, a report that lies"),       # it believes the report
    ((False, False, True), ("fail", "runtime"), "this checkout's verifier, a report that lies"),                         # it fails for another reason
    ((False, True, False), ("pass", "measured+attester-reported"), "this checkout's verifier, an honest report"),
    ((False, True, False), ("fail", "measured"), "this checkout's verifier, an honest report"),
    ((True, False, True), ("fail", "runtime"), "the version's own verifier, a report that lies"),                        # the lie did not work: nothing is shown
])
def test_an_answer_that_falls_short_fails_the_case_of_the_report_that_lies(which, answer, said, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.io1 = {**Dry.io1, which: answer}
    ec.CASES["a-report-that-hides-an-iommu-that-is-off"][0](v)
    v.r.file.flush()
    assert any(said in line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED"))


@pytest.mark.parametrize("change, wrong", [
    ({}, []), ({(True, False, True): ("pass", "measured+attester-reported")}, ["a report that lies"]), ({(True, True, False): ("pass", "measured+attester-reported")}, ["an honest report"])])
def test_a_version_that_has_the_newer_verifier_must_see_the_lie_too(change, wrong, tmp_path, monkeypatch):
    """The first run on a build with D-219 said FAILED three times although both verifiers were right (E-479)."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.knows = True
    v.io1 = {**Dry.io1, **{(True, iommu, lies): ("pass", "measured") if iommu else ("fail", "measured") for iommu, lies in ((True, False), (False, False), (False, True))}, **change}
    ec.CASES["a-report-that-hides-an-iommu-that-is-off"][0](v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED: the version's own verifier")]
    assert len(failed) == len(wrong) and all(w in line for w, line in zip(wrong, failed))


@pytest.mark.parametrize("proves", [True, False])
def test_this_checkout_s_verifier_takes_a_version_before_0_9_and_says_that_the_key_proof_is_missing(proves, tmp_path, monkeypatch):
    """D-365: this checkout's verifier insists on the key proof of a version that has one, and a case that starts from an older version still has a verdict to look at."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.proves = proves
    ec.CASES["a-report-that-hides-an-iommu-that-is-off"][0](v)
    assert v.takes_no_proof is (not proves)
    v.iommu = True
    v.proof = "missing" if proves else "certified"                                       # the answer does not say what the version can do
    ec.own_verifier(v)(v)
    v.r.file.flush()
    said = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++")]
    assert [line for line in said if "FAILED" in line] == [said[-1]] and "the key proof is " + v.proof in said[-1]


def test_only_the_case_that_shows_what_the_initrd_measures_marks_it_and_only_its_own(tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    ec.own_verifier(v)
    assert v.pinned == []
    ec.own_verifier(v, measures=True)
    assert v.pinned == [["image build 45-tgos.0.1.9"]]
    v.initrd = "aa"                                                                     # a build whose initrd a release has already adds no entry of its own
    ec.own_verifier(v, measures=True)
    assert v.pinned == [["0.1.8"]]


def test_a_developer_build_gets_its_number_only_where_a_case_asks_for_it(tmp_path, monkeypatch):
    """D-131: in its own list a developer build's initrd is no release's."""
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)

    def releases(**how):
        ec.own_verifier(v, **how)
        return [e["releases"] for e in json.loads((tmp_path / "edge-verifier-data/reference/boot-files.json").read_text())["entries"]]
    assert releases() == releases(older=True) == [["0.1.8"], ["image build 45-tgos.0.1.9"]] and v.takes_no_proof
    assert releases(released="0.1.10") == [["0.1.8"], ["image build 45-tgos.0.1.9", "0.1.10"]] and v.pinned == [] and not v.takes_no_proof
    v.initrd = "aa"                                                                     # its files are a release's already, as 0.1.7's were 0.1.6's
    assert releases(released="0.1.8") == [["0.1.8"], ["image build 45-tgos.0.1.9"]]
    assert releases(released="0.1.9") == [["0.1.8", "0.1.9"], ["image build 45-tgos.0.1.9"]]


class Idle(Dry):
    """The same PC, on which what the case is about does not happen."""
    ends = "firmware page"
    updates_its_boot_loader = False

    def ssh(self, command, timeout=900):
        if command.startswith("systemctl is-failed") or "exec systemctl suspend" in command:       # the sleep is refused
            return 0, ""
        if command.startswith("df --output=avail -B1M /boot/efi") or command == "systemctl show -P Result bootloader-update.service":
            return 0, "exit-code"                                                      # bootupd ran, and failed
        if "for i in $(seq 900); do [" in command:                                      # the program that takes the memory ended at once
            return 0, "end 200.2 most 0"
        if "| xargs echo left:" in command:                                                # the swap is empty, and the app that would fit never started
            return 0, "left: 3000 6000 6000\nlate:"
        if "awk '/^file_mapped / {print" in command:
            return 0, "590 600"
        if "tail -n +1 ~/lab-short/*.txt" in command or "Killed process [0-9]" in command or "for i in $(seq 25); do case $(systemctl --user is-active" in command:
            return 0, "inactive success"[:16 * ("seq 25" in command)]
        rc, text = super().ssh(command, timeout)
        if command == "systemctl show -P SubState lab-flatpak":
            return 0, "exited"
        if command.startswith("df --output=avail"):
            return 0, str(300 << 20)
        if command.startswith("cat /sys/class/rtc/rtc0/date"):
            return 0, time.strftime("%Y-%m-%d")
        if command == "systemctl show -P ActiveState systemd-journald.service":
            return 0, "active"
        if command == "pgrep -f bin/tgos-dashboard" or command.startswith("sudo timeout 5 head -c 24 /dev/input/"):
            return 0, "24"
        if command.startswith("sudo journalctl -k -b --no-pager | grep -c 'I/O error") or command.startswith("sudo systemctl show-environment"):
            return 1, "0"
        if command == "sudo grub2-editenv - list | sort":
            return 0, "saved_entry=0"
        if command == "sudo tgos status" and self.sb == "off":
            return 3, "met_on_virtual_tpm"
        if command == "systemctl is-active -q tgos-protected-sysctl.service":
            return 3, ""
        if command == "systemctl show -P ActiveState greenboot-healthcheck.service":
            return 0, "active"
        return rc, text

    def qmp(self, command, **arguments):
        return {}

    def until_login(self, *a, **kw):
        self.now = self.next if self.next != "hang" else self.now
        self.next = self.now
        return ["login"]


@pytest.mark.parametrize("name, words", [
    ("a-single-version-that-fails-its-check", ["the starts that greenboot made: ['firmware page']", "start 1 by hand: firmware page"]),
    ("neither-version-passes", ["stopped at each of its four starts", "still restarts the PC"]),
    ("older-version-chosen-while-the-way-back-is-pending", ["chosen after two stopped starts"]),
    ("an-old-version-loads-one-that-hangs", ["the update stops at each of its four starts"]), ("wrong-clocks", ["the clock chip says"]),
    ("a-new-boot-loader-on-a-full-efi-partition", ["MB free on the EFI partition", "was put off", "the next start updates it"]),
    ("a-firmware-without-the-2023-certificate", ["at this start: the boot loader's update service", "at this start: the image's GRUB", "at the next start: the image's GRUB"]),
    ("an-old-boot-menu-and-a-newer-bootupd", ["with bootupd 0.4.1: the image's GRUB", "the menu is bootupd's own now"]),
    ("a-new-grub-with-the-update", ["at this start: the boot loader's update service", "the update brought another GRUB"]),
    ("a-new-grub-with-the-update-and-the-2011-certificates", ["at this start: the boot loader's update service", "the update brought another GRUB"]),
    ("an-old-boot-menu-and-the-2011-certificates", ["at this start: the boot loader's update service", "at this start: the image's GRUB", "the menu is bootupd's own now", "stops at each of its four starts"]),
    ("full-boot-partition", ["/boot is full but for"]), ("sleep-with-a-loaded-update", ["the kernel says that it slept"]),
    ("services-go-and-come", ["the journal has ended", "tgos-protected-sysctl.service runs again"]), ("fifty-sleeps", ["did not sleep"]),
    ("sleep-while-a-flatpak-is-installed", ["the download runs", "the PC slept"]),
    ("a-device-after-the-check", ["one more PCI device: none"]),
    ("a-disk-with-read-errors", ["the kernel saw read errors: 0"]), ("a-usb-hub-goes", ["all four are gone"]), ("another-language", ["the system's language: 0"]),
    ("two-controllers-with-the-same-ids", ["only one of the two reports the button"]), ("the-dashboard-ends", ["the dashboard has ended"]),
    ("general-mode-chosen-and-taken-back", ["General mode is chosen"]), ("a-firmware-update-that-loses-the-settings", ["Secure Boot is named"]), ("the-worst-possible-tuesday", ["while the update came"]),
    ("a-program-takes-all-the-memory", ["the memory ran out, and 0 MiB of the game", "the kernel ended the program that took the memory", "the longest frame of the game took None ms", "for the sleep the game may", "the swap was nearly full, and the app took", "the limit ended the program in 0 of 1 rounds",
                                        "round 1, shipped: the unit ran"])])
def test_a_case_that_did_not_happen_does_not_pass(name, words, tmp_path, monkeypatch):
    """Second review of D-176, 6: a check of the end alone is content when nothing was cut off, chosen, filled or put to sleep."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "disk", lambda v, name, size: tmp_path / name)                 # no qemu-img needed
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, ""))                    # and no virt-fw-vars
    monkeypatch.setattr(ec, "compiled", lambda name: b"a program")
    (tmp_path / "stick").write_text("")
    v = Idle(tmp_path)
    ec.CASES[name][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    for w in words:
        assert any(w in line for line in failed), failed


@pytest.mark.parametrize("asked, answer, said", [
    ("tail -n +1 ~/lab-short/*.txt", '{"name": "game", "longest_ms": 38000, "lost_s": 150}\n{"name": "kwin", "longest_ms": 80}', "took 38000 ms"),
    ("tail -n +1 ~/lab-short/*.txt", '{"name": "game", "longest_ms": 34, "lost_s": 0.1}\n{"name": "kwin", "longest_ms": 3800}', "the window manager answered within 3800 ms"),
    ("for i in $(seq 25); do case $(systemctl --user is-active", "inactive success", "the unit ran"),
    ("pgrep -u tgos -x plasmashell; pgrep", "0", "the desktop is the same"),
    ("| xargs echo scores:", "scores: 100 200 200 200", "not the kernel's first choice"),
    ("Killed process [0-9]", "Out of memory: Killed process 9 (kwin_wayland)\nMemory cgroup out of memory: Killed process 4711 (python3)", "and only that"),
    ("Killed process [0-9]", "Out of memory: Killed process 4711 (python3)", "at a limit of its own|the limit ended the program in 0 of 1 rounds"),
    ("ended beside the big app", "Out of memory: Killed process 7 (plasmashell)", "nobody was ended"),
    ("ended beside a full swap", "Memory cgroup out of memory: Killed process 7 (frames)", "an app that fits beside a full swap goes on"),
    ("for u in app-org.example.Idle-1.scope ", "active\nactive\nfailed", "an app that fits beside a full swap goes on"),
    ("sleep 20; for u in app-steam-app1-1.scope", "app-steam-app1-1.scope failed oom-kill stop\napp-steam@lab.service active success continue\napp-org.example.Other-1.scope failed oom-kill stop", "Steam and a game go on"),
    ("sleep 20; for u in app-steam-app1-1.scope", "app-steam-app1-1.scope active success continue\napp-steam@lab.service active success continue\napp-org.example.Other-1.scope active success continue", "Steam and a game go on"),
    ("ended in a group without memory", "Memory cgroup out of memory: Killed process 7 (tail)", "Steam and a game go on"), ("ended in a group without memory", "Memory cgroup out of memory: Killed process 7 (bash)\n" * 3, "Steam and a game go on"),
    ("| xargs echo left:", "left: 900 6000 3000\nlate: 9 max\napp-org.example.Late-1.scope has grown by 1500 MiB in 2 s", "the swap was nearly full"),
    ("| xargs echo left:", "left: 2900 6000 400\nlate: 9 max\napp-org.example.Late-1.scope has grown by 1500 MiB in 2 s", "the swap was nearly full"),
    ("| xargs echo left:", "left: 900 6000 400\nlate: 9 max", "the app had a limit on the way"),
    ("grep -cE 'Traceback", "2", "has not failed in between"), ("grep -cE 'Traceback", "", "has not failed in between"),
    ("systemctl --user show -P CPUWeight app-steam", "1234\nmax", "the setting is there again"),
    ("tail -n +1 ~/lab-short/*.txt", '{"name": "game", "longest_ms": 312, "lost_s": 6.1}\n{"name": "kwin", "longest_ms": 80}', "and it lost 6.1 s in all"),
    ("for i in $(seq 25); do case $(systemctl --user is-active", "inactive success\n/sys/fs/cgroup/x/app-org.example.Late-1.scope/memory.max\na game runs", "no app has a limit"),
    ("for i in $(seq 25); do case $(systemctl --user is-active", "inactive success\nnothing said", "the unit ran"),
    ("awk '/^file_mapped / {print", "2 600", "the game has its files in the memory"), ("awk '/^file_mapped / {print", "", "the game has its files in the memory"),
    ("systemctl --user show -P CPUWeight app-steam", "240\n0", "the setting is there again"),
    ("| xargs echo memory:", "memory: current 5 high max swap.max 0 swap.current 3000000000 current 9 high max swap.max max swap.current 7", "nothing of the game went into the swap"),
    ("-u systemd-suspend.service | tail", "now max\nfor the sleep, app-steam-app236390-4711.scope may go into the swap", "for the sleep the game may")])
def test_the_case_of_a_memory_shortage_notices_each_fault(asked, answer, said, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None); monkeypatch.setattr(ec, "compiled", lambda name: b"a program")
    v = Dry(tmp_path)
    assert [ask for ask in v.programs if asked in ask or ask in asked], "the dry PC has no answer for this"
    v.programs = {asked: answer} | {k: x for k, x in v.programs.items() if k != asked}
    ec.CASES["a-program-takes-all-the-memory"][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    assert failed and all(any(x in line for x in said.split("|")) for line in failed), failed


@pytest.mark.parametrize("kills, passes", [("LLLLL", True), ("LELLL", True), ("LEELL", False), ("LELLEL", True), ("EEEEE", False), ("LTLLL", False), ("LBLLL", True), ("LBBLL", False), ("LNLLL", False), ("LHLLL", False), ("LELELL", False)])
def test_the_kernel_may_end_the_program_before_it_has_a_limit_but_not_often(kills, passes, tmp_path, monkeypatch):
    """It sometimes does so in the first moment in which it takes memory back, with most of the swap free (E): the right program too, and no fault of the limit (L). At the end of the swap (T) it is one, unless the program has its limit and both come to
    their end in the same moment (B), and so is a limit that ends a program with most of the swap free (N), or an end with a third of the swap free (H). Too many of them must not be second starts."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None); monkeypatch.setattr(ec, "compiled", lambda name: b"a program")
    v = Dry(tmp_path); ssh = v.ssh; v.rounds = len(kills)
    v.programs = {k: x for k, x in v.programs.items() if k != "Killed process [0-9]"}
    turn = iter(kills)

    def answer(command, timeout=900):
        if "for i in $(seq 900); do [ 1 ]" in command and not v.old_settings:
            v.kill = next(turn)
        if "grep -F Hog-1.scope" in command:
            return 0, "app-org.example.Hog-1.scope has grown by 784 MiB in 5 s, and 727 MiB are left: it may take that and no more" if v.kill == "B" else ""
        if "Killed process [0-9]" in command and not v.beside:
            return 0, ("Out" if not v.old_settings and v.kill in "ETHB" else "Memory cgroup out") + " of memory: Killed process 4711 (python3)"
        code, text = ssh(command, timeout)
        return code, text.replace("100.1 free 5000 swap 0 game 0", "99 free 5000 swap 4392 game 0\n100 free 9000 swap 5391 game 0" if v.kill in "EN" else "99 free 5000 swap 2000 game 0\n100 free 9000 swap 5391 game 0" if v.kill == "H" else "99 free 5000 swap 9 game 0\n100 free 9000 swap 5391 game 0") if "for i in $(seq 900); do [ 1 ]" in command and not v.old_settings else text

    v.ssh = answer
    ec.CASES["a-program-takes-all-the-memory"][0](v)
    text = (tmp_path / "case.txt").read_text()
    assert ("FAILED" not in text) == passes and next(turn, None) is None
    assert sum("unit=app-steam-app236390-1.scope" in a[1] for a in v.asked if a[0] == "ssh") == 2 * (len(kills) // 2), "every other round is a second start"


def test_a_second_start_whose_files_count_for_itself_shows_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None); monkeypatch.setattr(ec, "compiled", lambda name: b"a program")
    v = Dry(tmp_path); v.rounds = 2; v.programs = v.programs | {"at the second start": "596 596"}
    ec.CASES["a-program-takes-all-the-memory"][0](v)
    failed = [line for line in (tmp_path / "case.txt").read_text().split("\n") if line.startswith("+++ FAILED")]
    assert len(failed) == 2 and all("round 2" in x and "count for the group of its first start (596 of 596 MiB" in x for x in failed), failed


def test_a_vm_of_the_installer_has_all_that_a_restart_needs():
    """The installer's PC is a Vm and no Edge: a restart that asked for the console's length ended its cases with an AttributeError (E-417, first run)."""
    used = set(re.findall(r"self\.(\w+)", inspect.getsource(ec.Vm)))
    pc = ic.Pc(ec.Report(Path("/dev/null")), Path("x.iso"))
    assert "console_length" in used and [n for n in sorted(used) if not hasattr(pc, n)] == []


@pytest.mark.parametrize("slower", [1.0, 10.0])
def test_a_slower_vm_gets_longer_limits_here_and_inside(slower, tmp_path, monkeypatch):
    seen, slept = [], []
    monkeypatch.setattr(ec, "SLOWER", slower)
    monkeypatch.setattr(ec, "run", lambda *a, timeout, **kw: seen.append((a[-1], timeout)) or subprocess.CompletedProcess(a, 0, "7"))
    monkeypatch.setattr(ec.time, "sleep", slept.append)
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    assert ec.Vm.ssh(v, "for i in $(seq 200); do [ x ] || sleep 3; done; sudo timeout 300 y; for i in $(seq 32); do z; done", 60) == (0, "7")
    n = int(slower)
    assert seen == [(f"for i in $(seq {200 * n}); do [ x ] || sleep 3; done; sudo timeout {300 * n} y; for i in $(seq 32); do z; done", 60 * slower)]
    ec.wait(5)
    assert slept == [5 * slower]


def test_an_installed_version_is_tested_without_images(tmp_path, monkeypatch):
    """--installed: the VM's own version is "older", and a case that loads an update says why it cannot go on."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.images, v.serve = {}, lambda name: ec.Edge.serve(v, name)
    ec.as_installed(v, "installed")
    assert v.images == {"older": IMAGES["older"]} and not v.r.bad
    assert [a[:4] for a in v.asked if a[0] == "vm-snapshot.sh"] == [("vm-snapshot.sh", "tgos-dev", "create", "edge-base")]
    ec.CASES["checks-under-load"][0](v)
    assert not v.r.bad
    with pytest.raises(ec.Failed, match="--installed does not make"):
        ec.CASES["the-memory-changes"][0](v)


def test_a_service_that_is_started_again_and_again_fails_the_case(tmp_path):
    """KI-228: cardwired.service ended every few seconds, and neither `systemctl --failed` nor greenboot's check said a word."""
    show = ("NRestarts=0\nId=a.service\nSubState=running\n\nNRestarts=16\nId=cardwired.service\nSubState=start\n\nId=b.service\nNRestarts=2\nSubState=running\n\n"
            "NRestarts=1\nId=slow.service\nSubState=auto-restart\n\nNRestarts=0\nId=uupd.service\nSubState=auto-restart\n")     # uupd's own second try is no loop
    awk = ec.AGAIN.split(" | ", 1)[1]
    assert subprocess.run(["bash", "-c", awk], input=show, capture_output=True, text=True).stdout == "cardwired.service (16 times) slow.service (1 times) "
    v = Dry(tmp_path)
    v.runs("older", "a start")
    assert not v.r.bad
    v.again = "cardwired.service (16 times)"
    v.runs("older", "a start")
    assert v.r.bad == 1


def console(tmp_path, parts, monkeypatch):
    """A Vm whose console says PARTS, one after each reset."""
    (tmp_path / "logs").mkdir()
    log = tmp_path / "logs/serial.log"
    log.write_text("an old start\nlogin: ")
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    v.dir, v.typed, resets = tmp_path, [], []
    real = time.sleep

    def write():
        real(0.4)                                                                 # after until_login has gone to the end of the log
        with log.open("a") as f:
            f.write(parts.pop(0))
    v.qmp = lambda c, **kw: (resets.append(c), threading.Thread(target=write).start())
    v.type = v.typed.append
    v.resets = resets
    monkeypatch.setattr(ec.time, "sleep", lambda s: real(min(s, 0.05)))
    threading.Thread(target=write).start()
    return v


COUNTS = "greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf"


@pytest.mark.parametrize("counts, said", [(1, "the update starts five times in a row, then the older version is chosen"),
                                          (0, "the update stops at each of its four starts, then the older version starts by itself")])
def test_the_update_that_hangs_is_judged_by_what_the_older_version_can_do(counts, said, tmp_path, monkeypatch):
    assert (REPO / "image/files/usr/lib/systemd/system" / COUNTS).exists()
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.now = v.next = v.last = "before"
    v.programs = {**Dry.programs, "grep ^OSTREE_VERSION=": 'OSTREE_VERSION="45.20261207-tgos.0.1.8"\n', COUNTS: (counts, "")}
    ec.CASES["an-old-version-loads-one-that-hangs"][0](v)
    assert v.r.good and not v.r.bad
    assert '+++ ok: OSTREE_VERSION="45.20261207-tgos.0.1.8": ' + said in (tmp_path / "case.txt").read_text()


def test_starts_that_stop_are_reset_until_the_login_comes(tmp_path, monkeypatch):
    v = console(tmp_path, ["GRUB\nYou are in emergency mode. ", "GRUB\nYou are in emergency mode. ", "GRUB\nbazzite login: "], monkeypatch)
    assert ec.Vm.until_login(v, limit=20) == ["stopped", "stopped", "login"]
    assert v.resets == ["system_reset"] * 2 and v.typed == []


def test_the_second_entry_is_chosen_once(tmp_path, monkeypatch):
    v = console(tmp_path, ["GRUB\nYou are in emergency mode. ", "GNU GRUB  version 2.12\n", "never"], monkeypatch)
    late = threading.Timer(1.5, lambda: (tmp_path / "logs/serial.log").open("a").write("login: "))
    late.start()
    assert ec.Vm.until_login(v, limit=20, choose_at=1) == ["stopped", "second entry chosen", "login"]
    assert v.typed == ["\x1b[B\r"]


def test_a_vm_that_says_nothing_ends_the_case(tmp_path, monkeypatch):
    v = console(tmp_path, ["GRUB\n"], monkeypatch)
    with pytest.raises(ec.Failed, match="neither the login nor"):
        ec.Vm.until_login(v, limit=1)


def test_the_qmp_socket_s_events_are_passed_over(tmp_path):
    import socket
    (tmp_path / "run").mkdir()
    server = socket.socket(socket.AF_UNIX)
    server.bind(str(tmp_path / "run/qmp.sock"))
    server.listen()

    def answer():
        c, _ = server.accept()
        f = c.makefile("rw")
        for text in ('{"QMP": {}}', '{"return": {}}', '{"event": "RESET"}\n{"error": {"desc": "no such device"}}'):
            f.write(text + "\n")
            f.flush()
            f.readline()
    threading.Thread(target=answer, daemon=True).start()
    v = Dry.__new__(Dry)
    v.dir = tmp_path
    with pytest.raises(ec.Failed, match="no such device"):
        ec.Vm.qmp(v, "device_del", id="x")
    server.close()


def test_where_a_start_ends(tmp_path, monkeypatch):
    """The firmware's page is read from the console; a system has to stay for a while, and a restart shows as another boot id."""
    (tmp_path / "logs").mkdir()
    log = tmp_path / "logs/serial.log"
    log.write_text("Boot Manager Device Manager of an earlier start")
    v = Dry.__new__(Dry)
    ec.Vm.__init__(v, ec.Report(tmp_path / "case.txt"))
    v.dir, clock = tmp_path, [0.0]
    monkeypatch.setattr(ec.time, "time", lambda: clock[0])
    monkeypatch.setattr(ec.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    v.ssh = lambda command, timeout=0: (0, "a")
    assert ec.Vm.start_ends_in(v) == "system" and clock[0] > 90
    clock[0] = 0.0
    v.ssh = lambda command, timeout=0: (0, "a" if clock[0] < 40 else "b")
    assert ec.Vm.start_ends_in(v) == "restarted"
    v.ssh = lambda command, timeout=0: (255, log.open("a").write("> Device Manager\n> Boot Manager") and "")
    assert ec.Vm.start_ends_in(v) == "firmware page"
    v.ssh, clock[0] = lambda command, timeout=0: (255, ""), 0.0
    assert ec.Vm.start_ends_in(v) == "nothing seen"


@pytest.mark.parametrize("partitions", [ic.WHOLE_DISK.format("vda"), ic.FREE_SPACE])
def test_the_answers_for_the_installer(partitions, tmp_path, monkeypatch):
    """lab/install-cases.py: the lab's login, the partitions of the case and the stick's own text, and nothing left to fill in. The stick itself is not changed."""
    lab, asked = tmp_path / "lab", []
    (lab / "keys").mkdir(parents=True)
    (lab / "keys/lab_ed25519.pub").write_text("ssh-ed25519 AAAA lab\n")

    def run(*cmd, **kw):
        asked.append(cmd)
        if "-extract" in cmd:
            Path(cmd[-1]).write_text("%include /run/install/repo/osbuild-base.ks\nxconfig --startxonboot\n" if cmd[-2] == "/osbuild.ks" else "ostreecontainer --url=/x\n")
        return subprocess.CompletedProcess(cmd, 0, "$6$hash\n")
    monkeypatch.setattr(ic, "LAB", lab)
    monkeypatch.setattr(ic, "run", run)
    v = ic.Pc(ec.Report(tmp_path / "case.txt"), tmp_path / "x.iso")
    v.work = tmp_path
    v.answers(partitions)
    ks = (tmp_path / "oemdrv/ks.cfg").read_text()
    commands = [line.split()[0] for line in re.sub(r"^%.*?^%end$", "", ks, flags=re.S | re.M).splitlines() if line and not line.startswith("#")]
    assert commands.count("ignoredisk") == commands.count("autopart") == commands.count("clearpart") == 1
    assert ks.count("ostreecontainer --url=/x") == 1 and "%include" not in ks and "ssh-ed25519 AAAA lab" in ks and "$6$hash" in ks
    assert not re.search(r"@[A-Z_]+@", ks) and "LAB-ONERROR" in ks
    assert not [c for c in asked if str(tmp_path / "x.iso") in map(str, c) and "-extract" not in c]


ASKS = "Please make a selection from the above ['{}, 'q' to quit,\r\n'r' to refresh]: "
LIST = "\r\n3) [!] Installation Destination          4) [ ] Network configuration\r\n       (Processing...)                          (Not connected)\r\n6) [ ] User creation\r\n\r\n" + ASKS.format("b' to begin installation")
DISK, OPTIONS, SCHEME, USER = (f"\r\n{page}\r\n\r\n" + ASKS.format("c' to continue") for page in ("Installation Destination\r\n\r\n1) [x] DISK (vda)", "Partitioning Options\r\n\r\n1) [ ] Use All Space\r\n2) [x] Use Free Space",
                                                                                                    "Partition Scheme Options\r\n\r\n1) [x] BTRFS", "User creation\r\n\r\n1) [x] Create user\r\n2) Full name\r\n       Lab Person\r\n3) User name\r\n       labperson\r\n5) Password"))
WORDS = (REPO / "image/installer/product/usr/share/anaconda/tgos-needs-uefi.txt").read_text()


class TextMode(ic.Pc):
    """A PC with Anaconda's text mode on its console. ANSWERS: what comes after each line that is typed in one start (None: the PC goes off). SHOWN: the stick's menu and the installer in a start the old BIOS way,
    five seconds after its beginning. FAULT: "writes", every start changes the disk; "early", an Enter from before the words restarts the PC; "dies", the installed PC goes
    off."""
    def __init__(self, tmp_path, monkeypatch, answers, shown=("", ""), fault=""):
        super().__init__(ec.Report(tmp_path / "case.txt"), tmp_path / "x.iso")
        self.dir, self.work, self.answers, self.shown = tmp_path, tmp_path / "work", answers, shown
        self.now, self.on, self.cable, self.starts, self.typed, self.fault, self.there, self.early = 0.0, False, True, [], [], fault, True, 0
        (tmp_path / "logs").mkdir()
        self.new()
        for module in (ic, ic.edge):
            monkeypatch.setattr(module, "time", SimpleNamespace(time=lambda: self.now, sleep=self.sleeps))
        monkeypatch.setattr(ic, "run", self.does)

    def new(self):
        self.work.mkdir(exist_ok=True)
        (self.dir / "disk.qcow2").write_text("as it was")

    def sleeps(self, seconds):
        self.now += seconds
        if not self.there and self.now > self.began + 5:
            self.there = True
            with (self.dir / "logs/serial.log").open("a") as f:
                f.write(self.shown[1])
            self.on = self.on and not (self.early and self.fault == "early")
        if self.fault == "dies" and not self.starts[-1][1]:
            self.on = False

    def does(self, *cmd, **kw):
        if "-extract" in cmd:
            Path(cmd[-1]).write_text("linux /images/pxeboot/vmlinuz inst.stage2=hd:LABEL=TGOS-45 rd.live.check quiet\n")
        return subprocess.CompletedProcess(cmd, int(cmd[:2] == ("qemu-img", "compare") and Path(cmd[2]).read_text() != Path(cmd[3]).read_text()), "")

    def start(self, extra="", wait=True, sb="on", **env):
        start = re.search(r"-readconfig (\S+)", extra)
        self.starts.append((Path(start[1]).read_text() if start else "", "-no-reboot" in extra, env))
        self.on, self.cable, self.left, self.there, self.early, self.began = True, True, list(self.answers), not env, 0, self.now
        (self.dir / "logs/serial.log").write_text("Starting installer, one moment...\r\n" + ("" if env else LIST))
        if self.fault == "writes":
            (self.dir / "disk.qcow2").write_text("changed")

    def running(self): return self.on
    def cut(self): self.on = False
    def picture(self, name): self.r.say("picture: " + name)
    def hand(self, *commands): self.by_hand = commands

    def qmp(self, command, **a):
        if command == "set_link":
            self.cable = a["up"]
        elif command == "send-key":
            self.type("\r")
        else:
            assert (command, a["val"], a["size"]) == ("pmemsave", 0xb8000, 4000), "the text screen of a graphics card is there"
            Path(a["filename"]).write_bytes(b"".join(bytes((c, 7)) for c in "".join(line.ljust(80) for line in self.shown[0].splitlines() if self.there).ljust(2000).encode()))

    def type(self, keys):
        assert self.on and keys.endswith("\r") and (self.starts[-1][2] or not self.cable), "text mode with a network stops (KI-24)"
        if not self.there:
            self.early += 1
            return
        self.typed.append(keys[:-1])
        answer = self.left.pop(0)
        if answer is None:
            self.on = False
            return
        if "Setting up the installation environment" in answer:
            (self.dir / "disk.qcow2").write_text("changed")
        with (self.dir / "logs/serial.log").open("a") as f:
            f.write(answer)

    def failed(self, name):
        try:
            ic.CASES[name][0](self)
        except ic.edge.Failed as exc:
            self.r.check(False, f"the case ended early: {exc}")
        self.r.file.flush()
        return [line for line in (self.dir / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]


WARNED = "Your / partition is less than 40 GiB which is lower than recommended for a normal TGOS install.\r\n"
REFUSED = "Your / partition size is lower than required 27.5 GiB.\r\n" + WARNED
AGAIN, BEGINS = "Please complete all spokes before continuing\r\n" + ASKS.format("b' to begin installation"), "Secure boot is off\r\n\r\nPress ENTER to continue: "
A_USER = [USER, USER, "Enter a new value for 'Full name' and press ENTER\r\n: ", USER, "Enter a new value for 'User name' and press ENTER\r\n: ",
          "User name is reserved for system: power\r\nEnter a new value for 'User name' and press ENTER\r\n: ", USER, "Password: ", "Password (confirm): ", USER, LIST]
NAMED = ["1", "2", "Lab Person", "3", "power", "labperson", "5", "a-Lab-password-7", "a-Lab-password-7", "c"]


NO, WARNS = (REFUSED, AGAIN), (WARNED, BEGINS)


@pytest.mark.parametrize("small, large, fault, bad", [(NO, WARNS, "", []), (("", BEGINS), WARNS, "", ["needs 27.5 GiB", "does not begin"] * 2), ((REFUSED, BEGINS), WARNS, "", ["does not begin"] * 2),
                                                      ((WARNED, AGAIN), WARNS, "", ["needs 27.5 GiB"] * 2), (NO, NO, "", ["recommends 40 GiB", "could begin"]), (NO, ("", BEGINS), "", ["recommends 40 GiB"]),
                                                      (tuple(x.replace("required", "reqquired").replace("complete", "commplete") for x in NO), WARNS, "", []),             # a letter that the serial port sends twice
                                                      (NO, WARNS, "writes", ["every byte"] * 3)])
def test_too_little_free_space_is_refused_before_a_write_and_nothing_else_passes(small, large, fault, bad, tmp_path, monkeypatch):
    seen = []

    def disk(v, windows, free):
        seen.append(free)
        says, after_b = small if free <= 20 else large
        v.answers = [DISK, OPTIONS, SCHEME.replace("Scheme", "Schemme"), "Checking storage configuration...\r\n" + says + LIST, *A_USER, after_b]
    monkeypatch.setattr(ic, "windows_and_free_space", disk)
    v = TextMode(tmp_path, monkeypatch, [], fault=fault)
    failed = v.failed("too-little-free-space")
    assert len(failed) == len(bad) and all(what in line for what, line in zip(bad, failed)), failed
    assert seen == [5, 20, 35] and v.typed == ["3", "c", "c", "c", "6", *NAMED, "b"] * 3
    assert "inst.stage2=hd:LABEL=TGOS-45 inst.text " in v.starts[0][0] and "rd.live.check" not in v.starts[0][0]


INSTALLS = [BEGINS, "Write this down now.\r\n\r\nPress ENTER to start the installation, or 'q' to quit: ", "Setting up the installation environment\r\nInstallation complete. Press ENTER to quit: ", None]


def test_an_installer_that_takes_a_name_of_the_system_fails_and_shows_the_rest_too(tmp_path, monkeypatch):
    """0.1.10 did. The case ended there and said nothing about what it is for: the disk with Windows."""
    monkeypatch.setattr(ic, "windows_and_free_space", lambda v, windows, free: "the copy")
    monkeypatch.setattr(ic, "as_before", lambda v, disk: v.r.check(False, "compared"))
    v = TextMode(tmp_path, monkeypatch, [DISK, OPTIONS, SCHEME, LIST, *A_USER[:5], USER.replace("labperson", "power"), A_USER[4], *A_USER[6:], *INSTALLS])
    failed = v.failed("text-mode-next-to-windows")
    assert len(failed) == 2 and "a login name that the system uses itself is refused" in failed[0] and "compared" in failed[1] and v.typed[9:13] == ["power", "3", "labperson", "5"], failed


@pytest.mark.parametrize("double", ["continue", "User creation", "Press ENTER"])
def test_a_letter_that_the_serial_port_sends_twice_stops_no_case(double, tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "windows_and_free_space", lambda v, windows, free: "the copy")
    monkeypatch.setattr(ic, "as_before", lambda v, disk: None)
    says = [x and x.replace(double, double[:3] + double[2:]) for x in (DISK, OPTIONS, SCHEME, LIST, *A_USER, *INSTALLS)]
    v = TextMode(tmp_path, monkeypatch, says)
    assert v.failed("text-mode-next-to-windows") == [] and v.typed == ["3", "c", "c", "c", "6", *NAMED, "b", "", "", ""]


def test_a_tgos_beside_windows_that_goes_off_by_itself_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(ic, "windows_and_free_space", lambda v, windows, free: "the copy")
    monkeypatch.setattr(ic, "as_before", lambda v, disk: None)
    v = TextMode(tmp_path, monkeypatch, [DISK, OPTIONS, SCHEME, LIST, *A_USER, *INSTALLS], fault="dies")
    (failed,) = v.failed("text-mode-next-to-windows")
    assert "runs four minutes after its start" in failed


@pytest.mark.parametrize("marked, good", [("Use Free Space", True), ("Use All Space", False)])
def test_text_mode_next_to_windows_takes_only_what_is_marked(marked, good, tmp_path, monkeypatch):
    compared = []
    monkeypatch.setattr(ic, "windows_and_free_space", lambda v, windows, free: "the copy")
    monkeypatch.setattr(ic, "as_before", lambda v, disk: compared.append(disk))
    options = OPTIONS.replace("[x]", "[ ]").replace(f"[ ] {marked}", f"[x] {marked}")
    v = TextMode(tmp_path, monkeypatch, [DISK, options, SCHEME, LIST, *A_USER, *INSTALLS])
    failed = v.failed("text-mode-next-to-windows")
    assert (failed == []) is good and compared == ["the copy"], failed
    assert v.typed == ["3", "c", "c", "c", "6", *NAMED, "b", "", "", ""] and v.starts[0][1] and v.starts[1:] == [("", False, {})] and v.by_hand[:4] == ("type", ic.WORD, "key", "ret")


@pytest.mark.parametrize("menu, installer, enter, fault, bad", [(WORDS, WORDS.replace("\n", "\x1b[5;1H").replace("UEFI in", "UEFFI in"), None, "", []),
                                                                ("Install TGOS 45", WORDS, None, "", ["menu says what", "menu waits"]),                                   # an Enter begins there
                                                                (WORDS, LIST, None, "", ["without that menu says", "without that menu waits"] * 2),
                                                                (WORDS, WORDS, "", "", ["Enter restarts"] * 3), (WORDS, WORDS, None, "early", ["waits, although"] * 3),
                                                                (WORDS, WORDS, None, "writes", ["every byte"] * 3)],
                         ids=["good", "the old menu", "the old installer", "Enter does nothing", "an early Enter counts", "it writes"])
def test_a_start_the_old_bios_way_has_to_say_what_to_do_three_times(menu, installer, enter, fault, bad, tmp_path, monkeypatch):
    v = TextMode(tmp_path, monkeypatch, [enter], (menu, installer), fault)
    failed = v.failed("started-the-old-bios-way")
    assert len(failed) == len(bad) and all(what in line for what, line in zip(bad, failed)), failed
    assert [(re.findall(r"inst\.\w+", words), no_reboot, env) for words, no_reboot, env in v.starts] == [(x, True, {"LAB_FIRMWARE": "bios"}) for x in ([], ["inst.stage2"], ["inst.stage2", "inst.text"])]


@pytest.mark.parametrize("told, env, iommu", [(None, {}, "on"), (None, {"LAB_DISK_DEVICE": "nvme"}, "on"), (None, {"LAB_FIRMWARE": "bios"}, "off"), ("off", {}, "off")])
def test_the_iommu_is_on_but_for_a_start_the_old_bios_way(told, env, iommu, monkeypatch):
    """TGOS asks for it, so a case that ran without it by mistake would say little. In software emulation LAB_IOMMU=off turns it off."""
    monkeypatch.delenv("LAB_IOMMU", raising=False)
    if told:
        monkeypatch.setenv("LAB_IOMMU", told)
    asked = []
    ec.Vm.start(SimpleNamespace(name="tgos-x", lab=lambda *a, **k: asked.append((a, k))), wait=False, **env)
    (words, passed), = asked
    assert words[words.index("--iommu") + 1] == iommu and passed == env


@pytest.mark.skipif(any(shutil.which(t) is None for t in ("sgdisk", "qemu-img", "mkfs.vfat", "mcopy", "cmp")), reason="needs gdisk, qemu-utils, dosfstools, mtools and diffutils")
def test_a_change_of_windows_partitions_is_noticed_and_an_installation_beside_them_is_none(tmp_path, monkeypatch):
    """The comparison of the case text-mode-next-to-windows, with the real programs on small disks. Only NTFS itself is random here."""
    def small(*cmd, **kw):
        if cmd[0] == "mkfs.ntfs":
            return Path(cmd[-1]).write_bytes(os.urandom(1 << 20)) and subprocess.CompletedProcess(cmd, 0, "")
        return real(*("64M" if c == "4G" else c for c in cmd), **kw)

    def must(*cmd):
        return real(*cmd, check=True).stdout

    def sector(n, which):
        return int(re.search(rf"{which} sector: (\d+)", must("sgdisk", f"-i{n}", copy))[1]) * 512

    def put(at, what=b"changed"):
        with now.open("r+b") as f:
            f.seek(at)
            f.write(what)

    def installed():
        must("sgdisk", "-c1:EFI System Partition", "-n4:0:+200M", "-n5:0:0", now)
        must("mmd", "-i", f"{now}@@1M", "::/EFI/fedora")
        for to in ("::/EFI/fedora/shimx64.efi", "::/EFI/Boot/bootx64.efi"):
            must("mcopy", "-o", "-i", f"{now}@@1M", other, to)
        put(sector(3, "Last") + 512 + (2 << 20))

    real = ic.run
    monkeypatch.setattr(ic, "run", small)
    v = ic.Pc(ec.Report(tmp_path / "case.txt"), tmp_path / "x.iso")
    v.dir, v.work, now, other = tmp_path, tmp_path / "work", tmp_path / "now.raw", tmp_path / "other.efi"
    v.work.mkdir()
    other.write_bytes(os.urandom(9000))
    copy = ic.windows_and_free_space(v, 1, 1)
    disk = tmp_path / "disk.qcow2"
    free = int(must("sgdisk", "-E", copy).split()[-1]) - int(must("sgdisk", "-F", copy).split()[-1])
    assert "identical" in must("qemu-img", "compare", copy, disk) and 1023 << 11 < free <= 1 << 21                        # 1 GiB in sectors, without the ends of the table
    for what, does, bad in (
            ("an installation in the free space", installed, []),
            ("the reserved partition", lambda: put(sector(2, "First") + 700), ["every byte"]),
            ("the last sector of C:", lambda: put(sector(3, "Last") + 500), ["every byte"]),
            ("another start program of Windows", lambda: must("mcopy", "-o", "-i", f"{now}@@1M", other, "::/EFI/Microsoft/Boot/bootmgr.efi"), ["Windows' own files on the EFI partition are as before: efi/microsoft/boot/bootmgr.efi"]),
            ("a smaller C:", lambda: must("sgdisk", "-d3", "-n3:0:+500M", "-t3:0700", "-c3:Basic data partition", now), ["partition table"])):
        must("qemu-img", "convert", "-O", "raw", copy, now)
        does()
        must("qemu-img", "convert", "-f", "raw", "-O", "qcow2", now, disk)
        v.r = ec.Report(tmp_path / "case.txt")
        ic.as_before(v, copy)
        v.r.file.close()
        failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
        assert len(failed) == len(bad) and all(x in line for x, line in zip(bad, failed)) and v.r.good == 3 - len(bad), (what, failed)


def test_the_typed_password_is_the_one_of_the_installation():
    """The keys of the German keyboard, by the names of the same places on an American one, as lab/vm-display.py wants them."""
    places = {"bracket_left": "\u00fc", "minus": "\u00df", "slash": "-", "y": "z", "z": "y", "alt_r-q": "@", "alt_r-e": "\u20ac", "shift-g": "G"}
    password, keys = ic.GERMAN
    assert "".join(places.get(k, k) for k in keys) == password


def test_versions_with_other_keys(tmp_path):
    """lab/key-cases.py: each version ships its two keys in the place of TGOS's, is signed with the keys that the table names and nothing else, and has a number of its own. One with a
    third key ships it for the developer builds, with the rules that go with it (D-360)."""
    shop, root = kc.Shop(tmp_path), tmp_path / "root/usr/share/tgos"
    root.mkdir(parents=True)
    (root / "image-info.json").write_text(json.dumps({"tgos_version": "0.1.9", "update_source": "x"}))
    (tmp_path / "root/etc/containers").mkdir(parents=True)
    others = {"": [{"type": "insecureAcceptAnything"}]}
    (tmp_path / "root" / kc.RULE_FILES[0]).write_text(json.dumps({"default": [], "transports": {"docker": others | {"ghcr.io/mattgrass2001-bit/tgos": "an older rule"}}}))
    config = {"created": "2026-12-01T00:00:00Z", "config": {"Labels": {"org.opencontainers.image.version": "45.1-tgos.0.1.9"}}, "rootfs": {"diff_ids": []}, "history": []}
    shop.name("pc", shop.put(json.dumps({"schemaVersion": 2, "config": {"digest": shop.put(json.dumps(config).encode())}, "layers": []}).encode()))
    kc.make(shop, tmp_path / "root")
    all_tags, numbers = json.loads((tmp_path / "tags.json").read_text()), []
    tags = all_tags[kc.OURS]
    assert all_tags[kc.DEV]["latest"] == shop.name("dev-build") and {all_tags[kc.DEV][kc.own_tag(shop.name(n))] for n in kc.DEV_BUILDS} == {shop.name(n) for n in kc.DEV_BUILDS} and not {shop.name(n) for n in kc.DEV_BUILDS} & set(tags.values())
    assert tags["stable"] == shop.name("one")
    for name, (ships, signed) in kc.VERSIONS.items():
        digest = shop.name(name)
        manifest = shop.json(digest)
        numbers.append(shop.json(manifest["config"]["digest"])["config"]["Labels"]["version"])
        with tarfile.open(shop.blobs / manifest["layers"][-1]["digest"][7:]) as t:
            assert [t.extractfile(f).read() for f in (*kc.images.KEY_FILES, kc.DEV_KEY)[:len(ships)]] == [shop.public(k) for k in ships]
            policy, rules = (json.loads(t.extractfile(f).read()) for f in kc.RULE_FILES)
            assert (kc.DEV_KEY in t.getnames()) == (len(ships) == 3)
        space = "ghcr.io/mattgrass2001-bit"
        assert policy == {"default": [], "transports": {"docker": others | rules}}
        assert {s: [Path(k).name for k in r[0]["keyPaths"]] for s, r in rules.items()} == {space: ["tgos-updates.pub", "tgos-updates-backup.pub"]} | (
            {f"{space}/{n}-dev": ["tgos-dev.pub", "tgos-updates.pub", "tgos-updates-backup.pub"] for n in ("tgos", "tgos-nvidia")} if len(ships) == 3 else {})
        repo = all_tags[kc.DEV if name in kc.DEV_BUILDS else kc.OURS]
        sig = repo.get(digest.replace(":", "-") + ".sig")
        assert (sig is None) == (name == "unsigned")
        found = ""
        for layer in shop.json(sig)["layers"] if sig else []:
            said = shop.blobs / layer["digest"][7:]
            (tmp_path / "sig").write_bytes(base64.b64decode(layer["annotations"]["dev.cosignproject.cosign/signature"]))
            assert json.loads(said.read_text())["critical"]["identity"]["docker-reference"] == f"ghcr.io/{kc.DEV if name in kc.DEV_BUILDS else kc.OURS}:stable"
            for k in "ABCDEFG":
                (tmp_path / "pub").write_bytes(shop.public(k))
                ok = subprocess.run(["openssl", "dgst", "-sha256", "-verify", tmp_path / "pub", "-signature", tmp_path / "sig", said], capture_output=True).returncode == 0
                found += k if ok else ""
            assert (json.loads(said.read_text())["critical"]["image"]["docker-manifest-digest"] == digest) == (name != "mixed-up")
        assert found == (signed or ("C" if name == "mixed-up" else ""))
    assert len(set(numbers)) == len(kc.VERSIONS) and numbers[0] == "45.1-tgos.0.1.10"


def test_the_console_is_shown_without_what_systemd_repeats(tmp_path):
    v = Dry(tmp_path)
    log = v.dir / "logs/serial.log"
    assert v.console() == ""
    log.write_text("an earlier start\n")
    v.console_from = v.console_length()
    with log.open("a") as f:
        f.write("BdsDxe: starting Boot0001\r\n" + "".join(f"\x1b[K[{'*' * (n % 3)}   ] Job dev-zram0.device/start running ({n}s / 1min 30s)\r\n" for n in range(60))
                + "\x1b[0;1;31mFAILED\x1b[0m zram\r\n[  *** ] M\r\n")
    assert v.console().splitlines() == ["BdsDxe: starting Boot0001", "[   ] Job dev-zram0.device/start running (0s / 1min 30s)", "FAILED", "zram", "[  *** ] M"]


@pytest.mark.parametrize("hosts", ["10.0.2.2 registry.tgos.lab\n", None])
def test_a_month_without_the_internet_cuts_the_registry_off_on_both_kinds_of_disk(hosts, tmp_path, monkeypatch):
    """The registry's line in /etc/hosts as lab/image-update-test.sh writes it, and as lab/cloud/install-disk.sh does."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    line = hosts or re.search(r'printf "(10\.0\.2\.2 [^"]*)" >>\$E/hosts', (REPO / "lab/cloud/install-disk.sh").read_text())[1].replace("\\n", "\n")
    f = tmp_path / "hosts"
    f.write_text("127.0.0.1 localhost\n" + line)
    seen = []
    v = Dry(tmp_path)
    ec.CASES["a-month-without-the-internet"][0](v)
    for _, command, *_ in (x for x in v.asked if x[0] == "ssh" and "/etc/hosts" in x[1]):
        sed = re.search(r"sed -i '[^']+' /etc/hosts", command)[0].replace("/etc/hosts", str(f))
        subprocess.run(["bash", "-c", sed], check=True)
        seen.append(re.search(r"(\S+) .*registry\.tgos\.lab", f.read_text())[1])
    assert seen == ["10.0.2.99", "10.0.2.2"]


@pytest.mark.parametrize("name", kc.CASES)
def test_the_cases_of_the_keys_hold_together(name, tmp_path, monkeypatch):
    """A PC that loads what is signed with a key it trusts, and nothing else, passes; one that loads everything does not pass the cases that have to refuse something."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)

    class Shop:
        def name(self, n):
            return "sha256:" + f"{list(kc.VERSIONS).index(n):02d}" * 32

        def public(self, k):
            return f"key {k}\n".encode()

        def json(self, digest):
            return {"config": {"digest": digest, "Labels": {"version": "45-tgos.0.1." + digest[-2:]}}}

    class Keys(kc.Pc):
        careful, now, staged, stable, latest = True, "one", "", "one", "dev-build"

        def serve(self, n):
            if n in kc.DEV_BUILDS:
                self.latest = n
            else:
                self.stable = n
            return self.images[n]

        def load(self, n):
            if not self.careful or set(kc.VERSIONS[self.now][0][:3 if n in kc.DEV_BUILDS else 2]) & set(kc.VERSIONS[n][1]):       # the third key: developer builds only (D-360)
                self.staged = n

        def ssh(self, command, timeout=900):
            assert subprocess.run(["bash", "-n", "-c", command]).returncode == 0
            if command == "rpm-ostree status --json":
                return 0, json.dumps({"deployments": [{"version": "x", "container-image-reference-digest": self.images[n], "booted": n == self.now, "staged": n == self.staged}
                                                      for n in dict.fromkeys(filter(None, (self.staged, self.now)))]})
            if "systemctl start uupd.service" in command and not (self.careful and list(kc.VERSIONS).index(self.stable) < list(kc.VERSIONS).index(self.now)):      # D-304
                self.load(self.stable)
            if m := re.search(r"ujust tgos-updates (dev)? ?2>&1", command):
                self.load(self.latest if m[1] else self.stable)
                return 0, "" if self.staged else f"error: Switching: {kc.OTHER_KEY} ASN.1 encoded signature"
            if m := re.search(r"bootc switch .*:(\S+) 2>&1", command):
                self.load(self.stable if m[1] == "stable" else next((n for n in kc.DEV_BUILDS if kc.own_tag(self.images[n]) == m[1]), None) or list(kc.VERSIONS)[int(m[1].split(".")[-1])])
            if "bootc upgrade" in command:
                self.load(self.stable)
                return 0, "" if self.staged else f"error: Upgrading: {kc.OTHER_KEY} ASN.1 encoded signature"
            if command == "sudo cat /etc/containers/policy.json":
                return 0, kc.rules(kc.VERSIONS[self.now][0], {"transports": {"docker": {"ghcr.io/ublue-os": []}}})[kc.RULE_FILES[0]].decode()
            if "cat tgos-updates.pub" in command:
                return 0, "".join(f"key {k}\n" for k in kc.VERSIONS[self.now][0]).strip()
            if kc.OLDER in command:                                  # what the journal says of each; test_key_refusals.py asks the real programs
                return 0, {"unsigned": kc.NO_SIGNATURE, "mixed-up": "Signature for digest sha256:0 does not match"}.get(self.stable, kc.OLDER if (self.now, self.stable) in (("six", "four"), ("seven", "one-more")) else kc.OTHER_KEY)
            return (3 if "tgos status" in command else 0), ""

        def restart(self):
            self.now, self.staged = self.staged or self.now, ""
    v = Keys(ec.Report(tmp_path / "a.txt"), Shop())
    kc.CASES[name][0](v)
    assert v.r.good and not v.r.bad, (tmp_path / "a.txt").read_text()
    v = Keys(ec.Report(tmp_path / "b.txt"), Shop())
    v.careful = False
    kc.CASES[name][0](v)
    assert (v.r.bad > 0) == (name not in ("the-main-key-is-lost", "an-old-key-signs-along"))


@pytest.mark.parametrize("refused, passes", [
    ("", True), ('avc:  denied  { read } for comm="other" name="x"', True),
    ('avc:  denied  { write } for comm="greenboot" name="motd.d"', False), ('avc:  denied  { read } for comm="sshd" name="boot-status"', False)])
def test_a_line_that_selinux_refuses_fails_the_full_disk(refused, passes, tmp_path):
    v = Dry(tmp_path)
    v.refused = refused
    ec.line_for_the_login(v)
    assert bool(v.r.bad) == (not passes)
    assert (refused or "nothing") in (tmp_path / "case.txt").read_text()


@pytest.mark.parametrize("comm, passes", [("chattr", False), ("tgos-desktop-ca", False), ("other", True)])
def test_a_step_that_selinux_refuses_fails_the_desktop_on_a_full_disk(comm, passes, tmp_path):
    v = Dry(tmp_path)
    v.refused = f'avc:  denied  {{ setattr }} for comm="{comm}" name=".cache" scontext=x'
    ec.the_desktop_on_a_full_disk(v)
    assert (v.r.bad == 0) == passes, (tmp_path / "case.txt").read_text()


def test_ausearch_reads_the_logs_and_not_its_input():
    """Without a terminal, as through ssh, ausearch reads its standard input unless it gets --input-logs: "<no matches>" then means nothing."""
    for f in (Path(ec.__file__).parent).rglob("*"):
        if f.is_file() and f.suffix in (".py", ".sh"):
            for line in f.read_text().splitlines():
                if "ausearch -" in line:
                    assert "ausearch --input-logs" in line and "</dev/null" in line, f"{f.name}: {line.strip()}"


def test_a_daily_update_that_waits_until_2035_fails_the_wrong_clocks(tmp_path):
    v = Dry(tmp_path)
    v.due_in = 8 * 365 * 86400
    ec.wrong_clocks(v)
    assert v.r.bad == 1 and "FAILED: the daily update that ran last in 2035" in (tmp_path / "case.txt").read_text()


@pytest.mark.parametrize("failing, bad", [([], 0), (["K-10"], 3), (["K-6"], 3)])
def test_the_cases_verifier_has_the_lists_of_the_version_that_runs_and_may_refuse_nothing(failing, bad, tmp_path, monkeypatch):
    monkeypatch.setattr(ec, "run", lambda *a, **k: None)
    v = Dry(tmp_path)
    v.failing = failing
    given = []
    lab = v.lab
    v.lab = lambda script, *a, **kw: given.append(kw.get("VERIFIER_DATA")) or lab(script, *a, **kw)
    ec.two_identical_computers(v)
    assert v.r.bad == bad and str(tmp_path / "edge-verifier-data") in given


def test_an_image_that_has_only_one_layer_more_shares_all_the_others():
    """lab/cloud/images.py built: an image made on another one's layers. The first VM with this checkout's files ran the developer build without them."""
    spec = importlib.util.spec_from_file_location("lab_images", REPO / "lab/cloud/images.py")
    images = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(images)
    assert images.shared(["a", "b", "c"], ["a", "b"]) == 2 and images.shared(["a", "b"], ["a", "b", "c"]) == 2
    assert images.shared(["a", "x"], ["a", "b", "c"]) == 1 and images.shared(["x"], ["a"]) == 0


@pytest.mark.parametrize("change, says", [
    (lambda m: None, None),
    (lambda m: m.files.clear(), "the image closes 0 modules"),
    (lambda m: m.BRINGS.update(gone={"rds"}), "none of the closed modules came, and 2 others did: rds"),
    (lambda m: setattr(m, "user", 0), "without root: a program without root asked 198 times"),
    (lambda m: setattr(m, "asked", 20), "a program without root asked 20 times"),
    (lambda m: m.BRINGS.pop("wireguard"), "modules that are not closed came"),
    (lambda m: m.at_start.add("sch_hfsc"), "the start itself loads none of them: sch_hfsc"),
    (lambda m: setattr(m, "guard_works", False), "a program does not get a queue for a network of its own"),
    (lambda m: setattr(m, "guard_stays", True), "with network tools opened to every program, without root: a program without root asked 198 times"),
    (lambda m: setattr(m, "ldisc", "1"), "dev.tty.ldisc_autoload = 1"),
    (lambda m: setattr(m, "ring", ("ring", "ring")), "FAILED: without root io_uring says ring, with root ring"),
    (lambda m: setattr(m, "ring", ("1", "1")), "FAILED: without root io_uring says 1, with root 1"),
    (lambda m: setattr(m, "bits", "28"), "one of 2^28 places"),
    (lambda m: setattr(m, "sysctl_works", False), "with the kernel's own values in /etc/sysctl.d: without root io_uring says 1"),
    (lambda m: setattr(m, "settings_stay", True), "and so are the settings: without root io_uring says ring"),
    (lambda m: setattr(m, "by_name", False), "root still loads closed modules by their names"),
    (lambda m: setattr(m, "way_back_works", False), "the way back works"),
    (lambda m: setattr(m, "left_behind", True), "closed again: bonding, rds, sch_hfsc, sctp, sctp_diag, tls"),
    (lambda m: setattr(m, "bond", True), "a network bond is refused, for root too"),
    (lambda m: setattr(m, "copy_works", False), "with a copy of the file in /etc without its line, it does"),
    (lambda m: setattr(m, "copy", True), "a program gets no SCTP socket"),
    (lambda m: setattr(m, "copy_opens", {"sctp", "rds"}), "and the other lines of the copy still hold"),
    (lambda m: setattr(m, "cannot", "9pnet"), "asked for and not here: act_meta_mark"),
    (lambda m: (setattr(m, "cannot", "9pnet"), m.aliases.remove("act_meta_mark")), None),                             # a module without any alias, like tipc
], ids=["healthy", "no files", "another way in", "asked as root", "hardly asked", "no control", "loaded at the start", "no guard", "the guard cannot be opened", "line disciplines", "io_uring for all", "io_uring for nobody", "few places", "no way back for the settings", "settings stay open", "not by name", "no way back", "left open", "a bond", "no way back for one", "an SCTP socket", "a copy that opens all", "an unknown request", "no alias at all"])
def test_the_case_of_closed_modules_sees_a_module_that_comes(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.modules.BRINGS = dict(Modules.BRINGS)
    change(v.modules)
    ec.what_a_program_can_make_the_kernel_load(v)
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


def test_the_program_of_that_case_knows_how_to_ask():
    """It is only read here, never run: on the PC of whoever runs these tests it would load the modules there."""
    module = {}
    exec(compile(ec.ASK_FOR_MODULES.replace("ctypes.CDLL(None, use_errno=True)", "None"), "ask", "exec"), {"__name__": "ask"}, module)
    def kind(alias):
        return next((p for p in module["ASK"] if re.fullmatch(p, alias)), None)
    assert kind("net-pf-16-proto-4-type-2-132").endswith(r"type-(\d+)-(\d+)") and kind("net-pf-16-proto-4-type-43").startswith("net-pf-16-proto-4-type")
    assert all(kind(a) for a in ("ematch-kind-3", "rtnl-lwt-MPLS", "nfct-helper-h323", "nfct-helper-Q.931")) and kind("rtnl-lwt-SEG6") is None
    assert kind("xfrm-type-10-50") == r"xfrm-type-(\d+)-(50|51|108)" and kind("xfrm-type-2-4") is None and kind("xfrm-offload-2-50") == r"xfrm-offload-(\d+)-(\d+)"
    assert {kind(a) for a in ("ipt_TEE", "ip6t_hbh", "ebt_AUDIT", "arpt_AUDIT")} == {"(ipt|ip6t|ebt|arpt)_(.+)"} and kind("nf_conntrack_bridge") and kind("nfnetlink-subsys-5") and kind("nft-obj-10") == r"nft-obj-(\d+)"
    assert kind("nft-expr-5-fwd") == r"nft-expr-(\d+)-(.+)" and kind("nft-expr-synproxy") == r"nft-expr-(\D.*)"
    assert kind("net-pf-16-proto-16-family-ovs_meter").endswith("family-(.+)") and kind("net-pf-2-proto-132") == r"net-pf-(\d+)-proto-(\d+)" and kind("net-pf-21") == r"net-pf-(\d+)"
    assert all(kind(a) for a in ("rtnl-link-bond", "net-sch-hfsc", "net-cls-route", "net-act-ct", "can-proto-2", "tcp-ulp-tls", "fs-afs")) and kind("pci:v000015B3d*") is None


@pytest.mark.parametrize("ask, answer, says", [
    ("nothing", "", None),
    ("xwininfo -root -tree", '0x20000a "Steam - Fatal Error": ("steam" "steam")', "Steam asks for an account: windows ['Steam - Fatal Error', 'steam'], 7 processes"),
    ("pgrep -c steamwebhelper", "0", "0 processes of its browser"),
    ("pgrep -x steam", (1, ""), "and it still runs a minute later"),
    ("windows/system32/ntdll.dll", (1, ""), "umu-run fetched a Proton"),
    ("cmp $HOME/lab-prefix/", (1, ""), "a 32-bit Windows program copied 200 MB"),
    ("cat $HOME/lab-prefix/drive_c/said.txt", "", "a 64-bit Windows program copied 200 MB"),
    ("podman run --rm quay.io/podman/hello", "Error: crun", "a container of Podman runs"),
    ("enter_io_uring_setup/enable", (1, ""), "the kernel writes down who asks for io_uring"),
], ids=["healthy", "a message in place of the window", "no browser", "Steam ends", "no Proton", "a bad copy", "nothing said", "no container", "no tracer"])
def test_the_case_of_steam_and_proton_sees_a_program_that_does_not_start(ask, answer, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.programs = {**Dry.programs, ask: answer}
    ec.steam_and_a_windows_program_start(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class Disks:
    """What a PC does with file systems and with the driver of virtual drives, in an image that closes some (KI-263)."""

    def __init__(self):
        self.closed, self.opened, self.loaded, self.desktop, self.by_name, self.asks, self.password, self.way_back, self.stays = {"nilfs2", "minix", "vhba"}, set(), set(), True, True, True, False, True, False
        self.type = dict(ec.DRIVES)
        self.said = ""
        self.image, self.parts, self.now, self.second_driver = {"first": False, "open": True, "last": False}, False, "first", False
        self.walls, self.wall_stops, self.table = True, True, True        # SELinux: on, does it stop the mounter, and does the kernel read a table without it

    def ssh(self, command):
        node = "vhba" in self.loaded
        if command == "cut -d' ' -f1 /proc/modules":
            return 0, "\n".join(sorted(self.loaded | {"amdgpu"}))
        if "-x plasmashell" in command:
            return (0, "") if self.desktop else (1, "")
        if "! test -e /dev/vhba_ctl" in command:
            return (0, "") if not node and self.asks else (1, "")
        if (made := re.search(r"truncate -s 512M lab-(\w+)", command)):
            return 0, f"/dev/loop-{made[1]}\n"
        if (asked := re.search(r"udisksctl mount --no-user-interaction -b /dev/loop-(\w+)", command)):
            if asked[1] in self.closed:
                return 1, f"Error mounting: unknown filesystem type '{asked[1]}'"
            self.loaded |= {"ntfs"} if self.type.get(asked[1]) == "ntfs" or asked[1] == "ntfs" and self.second_driver else set()
            return 0, f"Mounted\n{self.type.get(asked[1], asked[1])}\nUnmounted"
        if (name := re.match(r"sudo modprobe (\w+) && sudo mount", command)):
            return (0, "") if self.by_name else (1, "")
        if "io.systemd.MountFileSystem.MountImage" in command:
            self.parts = self.image[self.now] and not (self.walls and self.wall_stops) and self.table
            return 0, self.said or ("Method call io.systemd.MountFileSystem.MountImage() failed: Permission denied" if self.image[self.now] else "Failed to connect to socket: Permission denied")
        if command.startswith("sudo setenforce "):
            self.walls = command.endswith("1")
            return 0, ""
        if "loop[0-9]+: p1" in command:
            return (0, " loop0: p1") if self.parts else (1, "")
        if "sudo touch /etc/modprobe.d/tgos-closed-virtual-drives.conf" in command:
            assert "tgos-closed-file-systems.conf /etc/systemd/system/systemd-mountfsd.socket.d/50-tgos-root-only.conf" in command
            self.loaded |= {"vhba"} if self.way_back else set()
            self.closed, self.now = set(), "open"
        elif command.startswith("sudo rm /etc/modprobe.d/tgos-closed-virtual-drives.conf"):
            self.loaded -= set() if self.stays else {"vhba"}
            self.now = "last"
        elif "lab-virtual-drive.py lab-shown" in command:
            return 0, "Error mounting /dev/sdb: Not authorized" if self.password or not node else "Mounted /dev/sdb at /run/media/tgos/lab-shown\n/dev/sdb ext4 ro"
        else:
            return None
        return 0, ""


@pytest.mark.parametrize("change, says", [
    (lambda d: None, None),
    (lambda d: setattr(d, "desktop", False), "the desktop is open"),
    (lambda d: d.loaded.add("vhba"), "Bazzite's line asks for the driver of virtual drives at the start, and it is not loaded"),
    (lambda d: setattr(d, "asks", False), "Bazzite's line asks"),
    (lambda d: d.type.update(exfat="?"), "a drive with exfat opens: Mounted"),
    (lambda d: d.type.update(ntfs="ntfs"), "a drive with ntfs opens: Mounted"),
    (lambda d: setattr(d, "second_driver", True), "and that driver was not used"),
    (lambda d: d.image.update(first=True), "a program asks systemd to mount an image file and is not let in"),
    (lambda d: setattr(d, "said", "varlinkctl: unrecognized option"), "a program asks systemd to mount an image file and is not let in"),
    (lambda d: d.image.update(open=False), "systemd's image mounter lets the program in"),
    (lambda d: setattr(d, "wall_stops", False), "and SELinux keeps the kernel from its file"),
    (lambda d: setattr(d, "table", False), "without SELinux the kernel reads the partition table in the program's file"),
    (lambda d: d.image.update(last=True), "without the files both are closed again"),
    (lambda d: d.closed.discard("minix"), "one with minix does not"),
    (lambda d: setattr(d, "by_name", False), "until root loads nilfs2 by its name"),
    (lambda d: setattr(d, "way_back", False), "with the owner's empty files the driver of virtual drives is loaded"),
    (lambda d: setattr(d, "password", True), "the disk service mounts it without a password"),
    (lambda d: setattr(d, "stays", True), "without the files both are closed again"),
], ids=["healthy", "no desktop", "loaded at the start", "nobody asks for it", "a drive does not open", "the other NTFS driver", "that driver beside ntfs-3g", "images for programs", "the question was never asked", "no way back for images", "SELinux does not stop it", "the kernel never reads it", "images stay open", "a file system is open", "no way back for one", "no way back", "a password", "not closed again"])
def test_the_case_of_the_disks_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Disks()
    change(v.disks)
    ec.disks_that_a_person_or_a_program_brings(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class Bus:
    """Who may open the mainboard's bus (KI-265)."""

    def __init__(self):
        self.name, self.open, self.on, self.off, self.stays_off, self.openrgb, self.desktop, self.was_off = "i2c-0", False, True, True, True, True, True, False

    def ssh(self, command):
        if "-x plasmashell" in command:                                               # a new start
            self.open = self.open or self.was_off and not self.stays_off
            return (0, "") if self.desktop else (1, "")
        if "/sys/class/i2c-dev/" in command:
            return 0, self.name + "\n"
        if command.startswith("systemd-run --user --pipe --wait -q python3 -I -c"):
            return 0, "opened\nuser::rw- user:tgos:rw-" if self.open else "PermissionError: [Errno 13] Permission denied: '/dev/i2c-0'\nuser::rw-"
        if "tgos-mainboard-bus on " in command:
            self.open = self.on
        elif "tgos-mainboard-bus off " in command:
            self.open, self.was_off = not self.off, True
        elif "OpenRGB_1.0_x86_64.AppImage" in command:
            self.open = self.openrgb
        else:
            return None
        return 0, ""


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"desktop": False}, "the desktop is open"), ({"open": True}, "a program may not open the memory modules' bus: opened"), ({"on": False}, "a program may, without a restart"),
    ({"off": False}, "after `off` it may not, without a restart"), ({"stays_off": False}, "nor after a restart"), ({"openrgb": False}, "on a PC with OpenRGB the first start"),
], ids=["healthy", "no desktop", "open to programs", "on does nothing", "off does nothing", "off is forgotten", "OpenRGB is not seen"])
def test_the_case_of_the_mainboards_bus_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Bus()
    vars(v.disks).update(change)
    ec.the_mainboards_bus(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


def test_a_pc_without_such_a_bus_is_not_taken_for_a_closed_one(tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Bus()
    v.disks.name = "basename: missing operand"
    with pytest.raises(ec.Failed, match="this PC shows no SMBus"):
        ec.the_mainboards_bus(v)


def test_the_virtual_drive_of_that_case_answers_as_a_disk_does():
    """Only its answers are tried here. On the PC of whoever runs these tests it would show the system a disk."""
    drive = {"__name__": "drive"}
    exec(compile(ec.VIRTUAL_DRIVE, "drive", "exec"), drive)
    disk = b"".join(bytes([n]) * 512 for n in range(8))
    ask = lambda *command: drive["answer"](bytes(command).ljust(16, b"\0"), disk)
    assert drive["REQUEST"].size == 32 and drive["RESPONSE"].size == 12
    assert ask(0x00) == (0, b"") and ask(0x25) == (0, b"\0\0\0\7\0\0\2\0") and ask(0x9E, 0x10)[1][:12] == b"\0" * 7 + b"\7\0\0\2\0"
    assert ask(0x12)[1][:2] == b"\0\x80" and len(ask(0x12)[1]) == 36 and ask(0x1A)[1][2] & 0x80 and ask(0x5A)[1][3] & 0x80
    assert ask(0x28, 0, 0, 0, 0, 2, 0, 0, 3) == (0, disk[1024:2560]) and ask(0x88, 0, *[0] * 7, 2, 0, 0, 0, 3) == (0, disk[1024:2560])
    assert [ask(*c)[0] for c in ((0x28, 0, 0, 0, 0, 7, 0, 0, 2), (0x2A,), (0x12, 1), (0xA0,))] == [2, 2, 2, 2] and ask(0x2A)[1][2] == 5


class Asks:
    """What root does for a program without a password (KI-266)."""

    def __init__(self):
        self.answers = dict(ec.ASKED)
        self.desktop, self.where, self.udev, self.usb, self.port, self.iptables, self.deny, self.refused, self.starts, self.runs, self.root, self.word, self.log = \
            True, "1 2", False, False, "no", False, "", 2, True, True, "success\nyes\nsuccess", True, ""
        self.there, self.node = "there", "group::rw-\nother::r--"

    def ssh(self, command):
        if "-x plasmashell" in command:
            return (0, "") if self.desktop else (1, "")
        if "grep -qs Keyboard" in command:
            return 0, self.where
        if command.startswith("getfacl -cp /dev/bus/usb/001/002"):
            return 0, "user:tgos:rw-\n" * self.udev + self.node
        if (sent := re.match(r"echo (\S+) \| base64 -d > lab-asks.sh; systemd-run --user ", command)):
            asked = base64.b64decode(sent[1]).decode()
            assert subprocess.run(["bash", "-n", "-c", asked], capture_output=True).returncode == 0
            if "pkcheck" in asked:
                return 0, "\n".join(f"{a} {n}" for a, n in self.answers.items())
            if "spice-client-glib-usb-acl-helper" in asked:
                assert "echo '1 2'" in asked and "getfacl -cp /dev/bus/usb/001/002;" in asked
                return 0, self.there + ("\nSUCCESS\nuser::rw-\nuser:tgos:rw-\ngroup::rw-" if self.usb else "\nuser::rw-\ngroup::rw-")
            if "addPort sssi" in asked:
                return 0, "Call failed: Connection timed out"
            if "passthrough sas" in asked:
                return 0, 's "-P INPUT ACCEPT\\n"' if self.iptables else "Call failed: Connection timed out"
            if "stop uupd.service" in asked:
                return 0, "Failed: Interactive authentication required.\n" * self.refused + "cut-off" * (self.refused == 1)
            if "Unit Ref" in asked:
                return 0, "free\n" * self.starts + "stopped" * (self.refused == 0)
            assert "/usr/libexec/uupd-update" in asked
            return 0, "lab-update\nended-0" if self.runs else "ended-1"
        if command.startswith("for i in $(seq 9); do said=$(sudo firewall-cmd --query-port=4/tcp"):
            return 0, self.port
        if command.startswith("sudo busctl") and "FirewallD1" in command:
            return 0, 's "FedoraWorkstation"\nyes\nsuccess' if "addPort" in command else 's "-P INPUT ACCEPT\\n"'
        if command == "systemctl show -P IPAddressDeny uupd.service":
            return 0, self.deny
        if command.startswith("sudo firewall-cmd --add-port=4/tcp;"):
            return 0, self.root
        if "lab-answer.sh" in command:
            return 0, "Password: \nanswer-0" if self.word else "Password: \nanswer-1"
        if "-u polkit.service" in command:
            return 0, self.log
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"desktop": False}, "the desktop is open"),
    ({"answers": {**ec.ASKED, "org.fedoraproject.FirewallD1.direct": 0}}, "polkit wants the password: org.fedoraproject.FirewallD1.direct (0)"),
    ({"answers": dict.fromkeys(ec.ASKED, 2)}, "polkit says yes: org.freedesktop.login1.reboot (2)"), ({"answers": {}}, "polkit wants the password: org.spice-space.lowlevelusbaccess"),
    ({"udev": True}, "the keyboard's USB node belongs to root"), ({"usb": True}, "and the USB helper does not give it to a program"), ({"port": "yes"}, "a program does not open a port"), ({"port": "Error"}, "a program does not open a port"),
    ({"iptables": True}, "nor does firewalld run iptables for it"), ({"there": ""}, "the USB helper does not give it to a program"), ({"node": ""}, "the keyboard's USB node belongs to root"), ({"deny": "::/0 0.0.0.0/0", "refused": 1}, "does not cut it off from the network"), ({"refused": 1}, "a program does not stop the daily update"),
    ({"starts": False}, "without a question"), ({"refused": 0}, "and does not stop it"), ({"runs": False}, "the updater app's program starts an update"), ({"root": "success\nno\nsuccess"}, "root changes the firewall as before"),
    ({"word": False}, "with the administrator's password polkit says yes"), ({"log": "Error compiling script /usr/share/polkit-1/rules.d/49-tgos-ask-first.rules"}, "polkit complains about no rules file"),
], ids=["healthy", "no desktop", "one yes", "not the person at the screen", "nothing asked", "an open keyboard", "the USB helper", "a port", "no answer from firewalld", "iptables", "no USB helper", "no node", "no network for the update", "a stopped update", "a question while it waits", "a stopped update by hand",
        "an update that does not run", "root is asked too", "no way with the password", "a file that polkit cannot run"])
def test_the_case_of_the_passwords_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Asks()
    for name, value in change.items():
        setattr(v.disks, name, value)
    ec.what_root_does_without_a_password(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class OpenServices:
    """Services of root that ask nobody (KI-267)."""

    def __init__(self):
        self.gate, self.answers, self.nobody, self.wheel = True, True, "Failed to get property: Access denied", "i 2"
        self.made, self.read, self.change, self.own, self.lists = False, "b true", "Failed to set property: Access denied\nended 1", "ended 0", "0 AMD\nended 0"
        self.entry = "Exec=/usr/libexec/tgos/tgos-waydroid\nExec=waydroid session stop\n-rwxr-xr-x. 1 root root 600 Jan  1  1970 /usr/libexec/tgos/tgos-waydroid"

    def ssh(self, command):
        if "cardwire list" in command:
            return 0, self.lists
        if "get-property org.opengamingcollective.cardwire" in command:
            return 0, self.read
        if "set-property org.opengamingcollective.cardwire" in command:
            assert "AutoApplyGpuState b true " in command
            return 0, self.change if command.startswith("sudo -u nobody ") else self.own
        if "Waydroid.desktop" in command:
            return 0, self.entry
        if "GetSession" in command:
            if self.gate and not self.made:
                return 0, "Call failed: Could not activate remote peer 'id.waydro.Container'\ninactive"
            return 0, "Call failed: RuntimeError: Waydroid is not initialized\nactive" if self.answers else "Call failed: Connection timed out\nfailed"
        if "org.freedesktop.ratbag1.Manager APIVersion" in command:
            return 0, self.nobody if command.startswith("sudo -u nobody ") else self.wheel
        if command.endswith("sudo touch /var/lib/waydroid/waydroid.cfg"):
            self.made = True
            return 0, ""
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"gate": False}, "a program does not get Waydroid's service started"), ({"nobody": "i 2"}, "an account that is not in wheel does not reach ratbagd"),
    ({"wheel": "Failed to get property: Access denied"}, "the administrator's programs reach it"), ({"answers": False}, "its service starts and answers"),
    ({"lists": "Error: Access denied\nended 1"}, "sees the graphics cards"), ({"read": "Failed to get property: Access denied"}, "and cardwired's settings"), ({"change": "ended 0"}, "but it does not change them"),
    ({"own": "Failed to set property: Access denied\nended 1"}, "the administrator's programs do"), ({"entry": "Exec=waydroid"}, "Waydroid's menu entry says how to set it up"),
], ids=["healthy", "no gate", "an open ratbagd", "ratbagd for nobody", "no way to use Waydroid", "no graphics cards", "nothing to read", "an open cardwired", "cardwired for nobody", "the old menu entry"])
def test_the_case_of_the_open_services_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = OpenServices()
    for name, value in change.items():
        setattr(v.disks, name, value)
    ec.services_of_root_that_ask_nobody(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else len(failed) == 1 and says in failed[0], failed


class Android:
    """Android's driver and programs (KI-268)."""

    def __init__(self):
        self.guard, self.may, self.old = "active\ntgos-kernel-guards: only root reaches Android's driver now", "devpts mqueue proc sysfs tmpfs ", "answer -1 1"
        self.root, self.sandbox, self.when = "binder  binder-control  features", "inside", "6100000\n6400000\n"

    def ssh(self, command):
        for words, answer in (("is-active tgos-kernel-guards", self.guard), ("TimestampMonotonic", self.when), ("/proc/filesystems", self.may), ("ctypes", self.old), ("mount -t binder", self.root), ("bwrap", self.sandbox)):
            if words in command:
                return 0, answer
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"guard": "failed"}, "the guard is in"), ({"may": "binder proc tmpfs"}, "does not get Android's driver"), ({"may": ""}, "what containers and Flatpak need"), ({"old": "answer 0 0"}, "nor by the older way"),
    ({"root": "mount: permission denied"}, "root still mounts it"), ({"sandbox": "bwrap: Can't mount proc"}, "the sandbox of Flatpak and Steam starts"),
    ({"when": "6500000\n6400000\n"}, "before logind"), ({"when": "0\n6400000\n"}, "before logind"), ({"when": "\n6400000\n"}, "before logind"),
], ids=["healthy", "no guard", "open", "nothing mounts", "open by mount(2)", "not for Waydroid", "no sandbox", "too late", "never", "no time"])
def test_the_case_of_androids_driver_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = Android()
    for name, value in change.items():
        setattr(v.disks, name, value)
    ec.androids_driver_and_programs(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else len(failed) == 1 and says in failed[0], failed


class KernelDoors:
    """The parts of the kernel that no game needs (KI-313): the kernel's answers are those that lab/small-kernel-vm.py expects, but for WRONG: {(when, who, what): answer}."""

    def __init__(self):
        self.next, self.protected, self.guard, self.wrong, self.refusals, self.dead = True, True, "active\ntgos-kernel-guards: closed", {}, "", False
        self.goes_on = {"bwrap": "inside", "--network=pasta": "Hello Podman World", "firewall-cmd --reload": "success\n1", "tcpdump": "1 packet captured", "network create": "lab-net\nHello Podman World",
                        "type veth": "all made", "ip link del lab-sit": "it is made", "socket(24": "RTNETLINK answers: Operation not supported\nloaded 0"}

    def restarted(self):
        self.protected, self.next = self.next, True                            # General Mode is for one start

    def ssh(self, command):
        if "tgos mode general" in command:
            self.next = False
        if "tgos mode status" in command:
            return 0, "Current boot: " + ("protected" if self.protected else "general")
        if "is-active tgos-kernel-guards" in command:
            return 0, self.guard
        if "avc: +denied" in command:
            return 0, self.refusals
        if "touch programs-may-use-" in command:
            self.opened = set(re.findall(r"programs-may-use-([a-z-]+)", command))
        for words, answer in self.goes_on.items():
            if words in command:
                return 0, answer
        if command == "sudo tgos status" and not self.protected:
            return 1, "NOT_MET"
        if "kernel-doors.py" in command:
            asked = re.findall(r"""kernel-doors\.py ['"](\w+) ([a-z' ]+?)['"](?: own)? 2>&1""", command)
            assert asked, command
            return 0, "" if self.dead else "\n".join(f"{when} {who}: {what}: {self.wrong.get((when, who, what), right)}" for when, who in asked for what in ec.kernel_doors.ON_A_PC
                                                    if (right := ec.kernel_doors.expected(when, who, what, self.protected, ec.kernel_doors.ON_A_PC)) is not None)
        return None


@pytest.mark.parametrize("change, says", [
    ({}, []), ({"guard": "failed"}, ["the guards are in"] * 2), ({"dead": True}, ["with the guards"] * 2 + ["five empty files", "without them"]),
    ({"wrong": {("after", "program", "multipath TCP"): "yes"}}, ["with the guards"] * 2), ({"wrong": {("after", "root", "performance counters"): "EACCES"}}, ["with the guards"] * 2),
    ({"wrong": {("after", "namespace", "a question about the network"): "EPERM"}}, ["with the guards"] * 2),
    ({"wrong": {("opened", "program", "the kernel's encryption"): "EPERM"}}, ["five empty files"]), ({"wrong": {("again", "program", "the kernel's encryption"): "yes"}}, ["without them"]),
    ({"goes_on": {"bwrap": "bwrap: loopback: Failed RTM_NEWADDR"}}, ["a rare kind of network", "the sandbox of Flatpak and Steam", "a container without root", "with two routers", "the devices of containers", "a tunnel that root sets up", "the firewall of the PC", "a capture of packets",
                                                                     "a rare kind of network", "the sandbox of Flatpak and Steam", "a container without root", "a container on a network", "with two routers", "the devices of containers", "a tunnel that root sets up", "the firewall of the PC", "a capture of packets"]),
    ({"refusals": 'avc:  denied  { prog_load } for  comm="tgos-kernel-gua" tclass=bpf'}, ["SELinux refused nothing of it"]),
], ids=["healthy", "no guards", "no answers", "a program still gets one", "root does not", "a sandbox may not ask", "not opened", "not closed again", "nothing else goes on", "SELinux"])
def test_the_case_of_the_kernels_parts_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = KernelDoors()
    for name, value in change.items():
        setattr(v.disks, name, value)
    ec.kernel_parts_that_no_game_needs(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    named = re.findall(r"^    ([a-z]+(?:-[a-z]+)*)   ", (REPO / "image/files/usr/libexec/tgos/tgos-kernel-guards").read_text(), re.M)
    assert len(named) == 5 and v.disks.opened == set(named), "the case opens every part, by the names that the program knows"
    assert len(failed) == len(says) and all(word in line for word, line in zip(says, failed)), failed


class Ports:
    """Programs that wait for other computers (KI-269)."""
    LIST = """udp UNCONN 0 0 0.0.0.0:5353 0.0.0.0:* users:(("avahi-daemon",pid=1,fd=12))
udp UNCONN 0 0 127.0.0.53%lo:53 0.0.0.0:* users:(("systemd-resolve",pid=2,fd=13))
udp UNCONN 0 0 [::1]:323 [::]:* users:(("chronyd",pid=3,fd=6))
tcp LISTEN 0 128 0.0.0.0:22 0.0.0.0:* users:(("sshd",pid=4,fd=3))
tcp LISTEN 0 50 *:1716 *:* users:(("kdeconnectd",pid=5,fd=19))
tcp LISTEN 0 4096 127.0.0.1:631 0.0.0.0:* users:(("cupsd",pid=6,fd=8),("systemd",pid=1,fd=70))"""

    def __init__(self):
        self.list, self.knock, self.lists = self.LIST, "22 open\n1716 open", "Successfully downloaded new metadata\nended 0\nactive\ninactive"
        self.heard, self.back, self.undone = "asked for control\nended", "asked for lab-other-pc\nasked for control\nended", False

    def ssh(self, command):
        self.undone |= "touch /etc/systemd/resolved.conf.d/90-tgos-no-llmnr.conf; sudo systemctl restart systemd-resolved" in command
        for words, answer in (("ss -Htulnp", self.list), ("fwupdmgr refresh", self.lists), ("netns exec lab python3 - 22", self.knock), ("cat /tmp/overheard", self.back if self.undone else self.heard)):
            if words in command:
                return 0, answer
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"list": Ports.LIST + '\ntcp LISTEN 0 10 [::]:27500 [::]:* users:(("passimd",pid=9,fd=9))'}, "but avahi-daemon"), ({"list": Ports.LIST + "\ntcp LISTEN 0 10 0.0.0.0:2049 0.0.0.0:*"}, ": the kernel"),
    ({"knock": "22 closed\n1716 closed"}, "the way from there"), ({"lists": "failed to load Passim\nended 1\ninactive\ninactive"}, "fwupd gets its new lists"),
    ({"list": Ports.LIST + '\nudp UNCONN 0 0 0.0.0.0:9999 0.0.0.0:* users:(("something",pid=9,fd=9))'}, "something"),
    ({"list": Ports.LIST + '\ntcp LISTEN 0 4096 0.0.0.0:5355 0.0.0.0:* users:(("systemd-resolve",pid=2,fd=12))'}, "systemd-resolve"),
    ({"heard": "asked for lab-other-pc\nasked for control\nended"}, "none for that name"), ({"heard": "ended"}, "none for that name"),
    ({"back": "asked for control\nended"}, "the silence before"),
], ids=["healthy", "one more program", "the kernel itself", "no way in", "no lists", "one more over UDP", "LLMNR waits", "the PC asks everybody", "nobody listened", "silent for another reason"])
def test_the_case_of_the_open_ports_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = Ports()
    for name, value in change.items():
        setattr(v.disks, name, value)
    ec.what_another_computer_reaches(v)
    v.r.file.flush()
    said = (tmp_path / "case.txt").read_text()
    failed = [line for line in said.splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else len(failed) == 1 and says in failed[0], failed
    assert "cupsd" not in said and "waits for other computers: kdeconnectd: tcp 1716" in said and "waits for other computers: avahi-daemon: udp 5353" in said
    assert ("another computer reaches over TCP: " + ("nothing" if "knock" in change else "sshd at 22, kdeconnectd at 1716")) in said


class AsRoot:
    """Programs that run as root whoever starts them (D-268). `flag`: what GRUB's environment says after a program without root, and then root, told it that the start went well."""

    def __init__(self, **change):
        self.said, self.flag = "27 programs", ("0", "1")
        self.behind, self.arping, self.rest = "Last password change : never\nAdding user tgos to group labgroup\nRemoving user tgos from group labgroup", "Received 1 response(s)", "0"
        self.__dict__.update(change)

    def ssh(self, command):
        for words, answer in (("base64 -d | sudo python3 -I -", self.said), ("chage -l", "chage: cannot open /etc/shadow\n" + self.behind), ("sudo arping", "arping: socket: Operation not permitted\n" + self.arping), ("podman unshare", self.rest),
                              ("; /usr/bin/grub2-set-bootflag", "grub2-set-bootflag: not running as root, no action taken\nwithout root: boot_success={}\nas root: boot_success={}".format(*self.flag))):
            if words in command:
                return 0, answer
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"said": "/usr/bin/chage has 4755 root:root, setuid: read it\n28 programs"}, "1 are not"), ({"said": ""}, "as the list says"), ({"said": "Traceback"}, "as the list says"), ({"said": "0 programs"}, "as the list says"),
    ({"flag": ("1", "1")}, "a program without root cannot"), ({"flag": ("0", "0")}, "root can tell GRUB"), ({"behind": "chage: cannot open /etc/shadow\nx\ny"}, "behind sudo they work"), ({"arping": "Received 0 response(s)"}, "arping without sudo"),
    ({"rest": "cannot clone"}, "containers without root"),
], ids=["healthy", "one more", "no answer", "an error", "none at all", "GRUB's flag", "nobody can write there", "not behind sudo", "no answer from the network", "no containers"])
def test_the_case_of_the_programs_that_run_as_root_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = AsRoot(**change)
    ec.programs_that_run_as_root_for_anybody(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else len(failed) == 1 and says in failed[0], failed


def test_the_program_that_asks_the_pc_reads_the_folders_with_programs(tmp_path):
    """It runs here as it runs on the PC, with this machine's own root folder: it finds a program, and none in a folder that it leaves out."""
    code = ec.AS_ROOT.replace("/tmp/root-programs.py", str(REPO / "image/build/root-programs.py"))
    done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=60)
    if os.geteuid() == 0:
        assert done.returncode == 0 and re.fullmatch(r"\d+ programs", done.stdout.splitlines()[-1]), done.stderr
        assert not re.search(r"^/(?:tmp|root|home|var/lib|proc)/", done.stdout, re.M)
    else:
        assert "Error" in done.stderr or re.search(r"\d+ programs", done.stdout)


class NetworkServices:
    """The test of wpa_supplicant and avahi-daemon (KI-352), as it comes back from the PC."""

    def __init__(self, **change):
        self.checks, self.bad, self.end, self.refused, self.sent = 28, "", True, "", set()
        self.__dict__.update(change)

    def ssh(self, command):
        if "base64 -d >/var/tmp/lab-hostapd/" in command:
            self.sent.add(command.rpartition("/")[2])
            compile(base64.b64decode(command.split()[1]), "sent", "exec")
        if "guest.py" in command and "sudo python3" in command:
            assert self.sent == {"guest.py", "probe.py"} and "cp usr/bin/hostapd ." in command
            lines = [f"ok   check {n}" for n in range(self.checks)]
            if self.bad:
                lines[5] = f"BAD  {self.bad}"
            return 0, "\n".join(["wpa_supplicant: user 0", *lines, "TRIED wpa_supplicant: write in /usr: EROFS", "JOURNAL x", *([f"checks failed: {int(bool(self.bad))}"] if self.end else ["Traceback"])])
        if "ausearch --input-logs -m avc" in command:
            return 0, self.refused
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"checks": 27}, "with 27 checks"), ({"end": False}, "without its last line"), ({"bad": "the PC joins a network with no password"}, "the PC joins a network with no password"),
    ({"refused": 'avc:  denied  { read } for  pid=1 comm="wpa_supplicant" name="x"'}, "SELinux refused neither of them anything: avc"), ({"refused": 'avc:  denied  { read } for  pid=1 comm="other" name="x"'}, None),
    ({"refused": 'avc:  denied  { unlink } for  pid=1 comm="wpa_supplicant" name="wpa_supplicant.conf" dev="x"'}, None), ({"refused": 'avc:  denied  { read } for  pid=1 comm="wpa_supplicant" name="wpa_supplicant.config"'}, "SELinux refused neither"),
], ids=["healthy", "a check less", "no end", "a network fails", "SELinux", "SELinux, another program", "SELinux, its own list", "SELinux, another name"])
def test_the_case_of_the_networks_services_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = NetworkServices(**change)
    ec.the_networks_services_keep_only_what_they_use(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else len(failed) == 1 and says in failed[0], failed


class Radio:
    """Wi-Fi networks and the firewall's zones (KI-310). `script`: whether TGOS's script runs; `told`: whether it tells NetworkManager, too; `saves`: whether that changes the saved network."""

    def __init__(self, **change):
        self.script, self.told, self.saves, self.owners, self.refused, self.way, self.radios, self.joins = True, True, False, True, "", True, True, True
        self.key, self.chosen, self.zone, self.lines = "", "", "", 0
        self.__dict__.update(change)

    def ssh(self, command):
        if "sudo bash" in command and "netns" not in command:
            return (0, "radios: wlan0 wlan1") if self.radios else (1, "modprobe: FATAL: Module mac80211_hwsim not found")
        if "nmcli con add" in command:
            self.key, self.chosen = re.search(r"key-mgmt (\S+)|$", command)[1] or "", "nm-shared" if "mode ap" in command else ""
        if "connection.zone FedoraWorkstation" in command and self.owners:
            self.chosen = "FedoraWorkstation"
        if "firewall-cmd --reload" in command and not self.told:
            self.zone = self.chosen or "FedoraWorkstation"
        if "con up" in command:
            if not self.joins:
                return 1, "Error: Connection activation failed: The Wi-Fi network could not be found"
            by_script = self.script and not self.chosen and self.key in ("", "owe")
            self.zone, self.lines = self.chosen or ("public" if by_script else "FedoraWorkstation"), self.lines + by_script
            return 0, "Connection successfully activated"
        for words, answer in (("get-zone-of-interface", self.zone), ("netns exec lab python3", f"22 {'open' if self.way else 'closed'}\n5000 {'closed' if self.zone == 'public' or not self.way else 'open'}"),
                              ("nmcli -g connection.zone", self.zone if self.saves else self.chosen),
                              ("-u NetworkManager-dispatcher", "wlan0: this Wi-Fi network has no password.\n" * self.lines), ("ausearch --input-logs -m avc", self.refused)):
            if words in command:
                return 0, answer
        return None


@pytest.mark.parametrize("change, count, says", [
    ({}, 0, ""), ({"script": False}, 4, 'with no password the firewall\'s zone is "FedoraWorkstation"'), ({"told": False}, 1, 'after `firewall-cmd --reload` it is "FedoraWorkstation"'), ({"saves": True}, 1, "the saved network has no zone"),
    ({"owners": False}, 2, "a zone that the owner chose"), ({"way": False}, 5, "22 closed"), ({"radios": False}, 1, "two simulated radios"), ({"joins": False}, 10, "could not be found"),
    ({"refused": 'avc:  denied  { send_msg } for comm="busctl" scontext=system_u:system_r:NetworkManager_dispatcher_custom_t:s0'}, 1, "SELinux refused"),
], ids=["healthy", "without the script", "NetworkManager does not know", "it changes the saved network", "the owner's zone does not count", "no way in", "no radios", "it joins none", "SELinux says no"])
def test_the_case_of_the_wifi_network_sees_what_is_wrong(change, count, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Radio(**change)
    ec.a_wifi_network_without_a_password(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert len(failed) == count and any(says in line for line in failed or [""]), failed


class SameName:
    """A PC with saved Wi-Fi networks, and one access point at a time, all of one name (KI-310). A network that is gone is in the PC's list for one more look, and NetworkManager gives the link up at the third.
    `opens_ready` and `opens_reload` (one list for each time): when port 5000 is open, in milliseconds from the end of what was asked for. `shut_after`: what closes port 22."""
    HOME, OPEN = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"

    def __init__(self, v, **change):
        self.v, self.point, self.saved, self.on, self.by, self.zone, self.sees, self.lost, self.slept = v, "", [], "", "", "", {}, 0, False
        self.settings = "connection.id: lab-home\n802-11-wireless-security.key-mgmt: wpa-psk\n802-11-wireless-security.psk: lab-password\nconnection.zone: --"
        self.radios = self.starts = self.saves = self.home_joins = self.program = self.up = self.knocks = self.way = self.script = self.told = self.loads = self.wakes = self.reads = self.comes_back = True
        self.speaks = True
        self.no_way_back = self.takes_the_other = self.unheard = self.hangs = self.leaks = self.everywhere = self.stays = self.stays_listed = self.blind = self.both = self.trusts = self.says_so = self.is_there = self.few = self.no_sleep = self.forgets = False
        self.changes = self.changes_asleep = self.with_the_open_one = self.sticks = self.writes = self.has_a_zone = self.no_files = False
        self.joined, self.no_file_of = False, ""
        self.opens_ready, self.opens_reload, self.exit_reload, self.refused, self.shut_after, self.usual = [-300, -40], [[-60, -10], [], [-60, -10, 40]], 0, "", "nothing", "FedoraWorkstation"
        self.__dict__.update(change)

    def joins(self, which):
        """With the saved network WHICH, over the access point that is there."""
        self.on, self.by, self.lost = which, self.point, 0
        public = self.everywhere or self.script and which == self.OPEN and not (self.forgets and self.slept) or self.sticks and self.slept
        self.zone = "public" if public else self.usual

    def files(self):
        return "\n".join(f"{which}.nmconnection:{x}" for which in self.saved if which != self.no_file_of for x in ("[connection]", f"uuid={which}", *["zone=public"] * (which == self.OPEN and (self.has_a_zone or self.writes and self.joined))))

    def looks(self):
        """What happens in the seconds of one look, and what is said then."""
        self.sees = {x: n - 1 for x, n in self.sees.items() if n > 1 or self.stays_listed}
        self.sees |= {x: 2 for x in (self.HOME, self.OPEN) if x == self.point and not (self.blind and x == self.OPEN) or self.both and self.point == self.OPEN}
        if self.on and self.by != self.point and not self.stays:
            self.lost += 1
            if self.lost == 3:
                self.on = self.zone = ""
        waits = self.point == self.OPEN and self.OPEN not in self.saved                # the open one is there, and nobody has asked for it
        if not self.on and self.point in self.saved and not {self.HOME: not self.comes_back if self.slept else not self.home_joins, self.OPEN: self.slept and not self.wakes}[self.point]:
            self.joins(self.OPEN if self.with_the_open_one and self.slept else self.point)
        elif not self.on and waits and self.trusts:
            self.joins(self.HOME)
        if not self.speaks:
            return "Error: NetworkManager is not running."
        state, station = "70 (connecting (getting IP configuration))" if self.on and self.hangs else "100 (connected)" if self.on or waits and self.says_so else "30 (disconnected)", self.on and self.by == self.point and not self.unheard or waits and self.is_there
        return f"{state};{self.on};02:00:00:00:00:07;{'02:00:00:00:00:07' * bool(station)};" + ",".join("lab-home:" + {self.HOME: "WPA2", self.OPEN: ""}[x] for x in self.sees)

    def knock(self, seconds, command):
        if not self.knocks:
            return "sudo: a password is required"
        if command == "firewall-cmd --reload":
            if not self.told:
                self.zone = "FedoraWorkstation"
            code, said, let_in = self.exit_reload, "success\n" if self.loads else "", self.opens_reload.pop(0)
        else:
            assert self.OPEN in command
            if self.up:
                self.joins(self.HOME if self.takes_the_other else self.OPEN)
            self.joined = True
            code, said, let_in = 0 if self.up else 4, "Connection successfully activated", self.opens_ready
        answers = [at for at in range(-800, 4000, 200) if self.way and (at <= 0 or self.shut_after not in command)]
        return json.dumps({"exit": code, "said": said, "took": 900, "knocks": [3 if self.few else 85, 380], "22": answers, "5000": let_in})

    def ssh(self, command):
        if "| sudo bash 2>&1" in command:
            return (0, "radios: wlan0 wlan1") if self.radios else (1, "modprobe: FATAL: Module mac80211_hwsim not found")
        if "sudo kill $(cat /run/lab-ap.pid)" in command:
            self.point = ""
        if "wpa_supplicant -B" in command:
            about = base64.b64decode(command.split()[1]).decode()
            assert not self.point and 'ssid="lab-home"' in about and "mode=2" in about, "one access point at a time, of that name"
            self.point = self.HOME if 'key_mgmt=WPA-PSK' in about and 'psk="lab-password"' in about else self.OPEN
            assert ("02:00:00:00:77:01" if self.point == self.HOME else "02:00:00:00:77:02") in command, "each has an address of its own"
            return 0, "it is there" if self.starts else "Failed to initialize driver 'nl80211'"
        if "nmcli con add" in command:
            assert "con-name lab-home ssid lab-home autoconnect yes" in command
            which = self.HOME if "wpa-psk" in command else self.OPEN
            if not self.saves:
                return 0, "Error: Failed to add 'lab-home' connection: Insufficient privileges"
            self.saved.append(which)
            if which == self.OPEN and self.changes:
                self.settings = self.settings.replace("zone: --", "zone: public")
            return 0, ("Warning: There is another connection with the name 'lab-home'. Reference the connection by its uuid '" + which + "'\n") * (len(self.saved) - 1) + f"Connection 'lab-home' ({which}) successfully added."
        if "nmcli dev wifi rescan" in command:
            return 0, self.looks()
        if "sudo python3 -I - 4 " in command:
            return 0, self.knock(4, command.split("sudo python3 -I - 4 ")[1])
        if "exec systemctl suspend" in command:
            if self.no_sleep:
                return 0, ""
            self.slept, self.on, self.zone, self.sees = True, "", "", {}
            if self.changes_asleep:
                self.settings = self.settings.replace("lab-password", "")
        if command.startswith("systemctl is-failed -q lab-sleep"):
            return (0 if self.no_sleep else 1), ""
        way = self.way and not (self.slept and self.no_way_back)
        for words, answer in (("get-zone-of-interface", self.zone or "no zone"), ("netns exec lab python3", f"22 {'open' if way else 'closed'}\n5000 {'open' if (self.zone != 'public' or self.leaks) and way and self.program else 'closed'}"),
                              ("nmcli -s con show", self.settings if self.reads else ""), ("grep -H . *", "grep: *: No such file or directory" if self.no_files else self.files()), ("ausearch --input-logs -m avc", self.refused)):
            if words in command:
                return 0, answer
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"radios": False}, "two simulated radios"), ({"starts": False}, "ended early: the access point with a password does not start"), ({"saves": False}, "ended early: the network at home is not saved"),
    ({"speaks": False}, "ended early: nobody says what the card does"), ({"home_joins": False}, "the PC joins the network at home by itself"), ({"hangs": True}, "the PC joins the network at home by itself: NetworkManager says \"70"), ({"unheard": True}, "the PC joins the network at home by itself"), ({"everywhere": True}, 'there the firewall\'s zone is "public"'), ({"program": False}, "22 open, 5000 closed"), ({"way": False}, "22 closed, 5000 closed"), ({"usual": "trusted"}, 'there the firewall\'s zone is "trusted"'),
    ({"stays": True}, "the network at home is gone"), ({"stays_listed": True}, "the network at home is gone"), ({"blind": True}, "the PC sees that one alone: in 0 of 20"), ({"both": True}, "the PC sees that one alone: in 0 of 20"),
    ({"trusts": True}, "and does not join it"), ({"says_so": True}, "and does not join it"), ({"is_there": True}, "and does not join it"),
    ({"up": False}, "the person joins it: exit 4"), ({"knocks": False}, "ended early: nobody knocked"), ({"opens_ready": [-300, -40, 60, 200]}, "2 of 380 knocks at port 5000 are let in, the last one after 200 ms"),
    ({"shut_after": "con up"}, "and at port 22 0"), ({"takes_the_other": True}, "the PC is in the open one: NetworkManager says \"100 (connected)\", with the network at home"), ({"leaks": True}, 'there the firewall\'s zone is "public", and another computer there finds: 22 open, 5000 open'), ({"script": False}, 'there the firewall\'s zone is "FedoraWorkstation"'),
    ({"exit_reload": 1}, "the firewall loads its settings again"), ({"loads": False}, "the firewall loads its settings again"), ({"few": True}, "the firewall loads its settings again"), ({"shut_after": "--reload"}, "the firewall loads its settings again"),
    ({"opens_reload": [[], [], [900, 1040]]}, "shut again within a second, and stays shut: no knock was let in, no knock was let in, 2 knocks were let in, from 900 to 1040 ms"), ({"opens_reload": [[-700, 400], [], []]}, "2 knocks were let in, from -700 to 400 ms"), ({"told": False}, 'after that the firewall\'s zone is "FedoraWorkstation"'),
    ({"writes": True}, "the files of both networks, 4 lines without a zone, but for ['22222222-2222-2222-2222-222222222222.nmconnection:zone=public']"), ({"has_a_zone": True}, "the files of both networks, 5 lines"), ({"no_files": True}, "the files of both networks, 1 lines"), ({"no_file_of": SameName.HOME}, "the files of both networks, 2 lines"), ({"no_file_of": SameName.OPEN}, "the files of both networks, 2 lines"),
    ({"no_sleep": True}, "the PC slept there"), ({"wakes": False}, "awake again, the PC joins the open one"), ({"forgets": True}, 'after the sleep the firewall\'s zone is "FedoraWorkstation"'),
    ({"no_way_back": True}, "after the sleep the firewall's zone is \"public\", and another computer there finds: 22 closed, 5000 closed"),
    ({"changes": True}, "what is saved of the network at home"), ({"changes_asleep": True}, "what is saved of the network at home"), ({"reads": False}, "what is saved of the network at home is as it was before, 0 lines"),
    ({"comes_back": False}, "the one at home is back"), ({"with_the_open_one": True}, "the one at home is back"), ({"sticks": True}, 'there the firewall\'s zone is "public"'),
    ({"refused": 'avc:  denied  { send_msg } for comm="busctl" scontext=system_u:system_r:NetworkManager_dispatcher_custom_t:s0'}, "SELinux refused")],
    ids=lambda x: "+".join(x) or "healthy" if isinstance(x, dict) else "")
def test_the_lab_sees_a_pc_that_takes_an_open_network_for_the_one_at_home(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = SameName(v, **change)
    bad = failures(v, "an-open-network-with-the-name-of-the-one-at-home")
    assert not bad if says is None else says in bad[0], bad


@pytest.mark.parametrize("station, listed, says", [
    ("printf 'Station 02:00:00:00:00:07 (on wlan1)\\n\\tinactive time:\\t3 ms\\n'", "printf 'other:WPA2\\nlab-home:WPA2\\nlab-home:\\nlab-home-2:\\n'", "100 (connected);u-1;02:00:00:00:00:07;02:00:00:00:00:07;lab-home:WPA2,lab-home:"),
    ("true", "true", "100 (connected);u-1;02:00:00:00:00:07;;"), ("exit 237", "true", "100 (connected);u-1;02:00:00:00:00:07;no answer;")], ids=["joined", "nobody", "iw does not answer"])
def test_the_question_about_the_card_can_be_read_and_a_list_that_nobody_gave_is_not_an_empty_one(station, listed, says, tmp_path, monkeypatch):
    """The real words for the shell, with stand-ins for the programs of the PC."""
    name = "an-open-network-with-the-name-of-the-one-at-home"
    v = healthy(name, tmp_path, monkeypatch)
    ec.CASES[name][0](v)
    asked = next(rest[0] for kind, *rest in v.asked if kind == "ssh" and "station dump" in rest[0])
    (tmp_path / "bin").mkdir()
    (tmp_path / "address").write_text("02:00:00:00:00:07\n")
    for program, text in {"sudo": 'exec "$@"', "sleep": "", "ip": f'[ "$*" = "netns exec lab iw dev wlan1 station dump" ] || exit 1\n{station}',
                          "nmcli": f'case "$*" in "dev wifi rescan ifname wlan0 ssid lab-home") exit 1;; "-g GENERAL.STATE dev show wlan0") echo "100 (connected)";; "-g GENERAL.CON-UUID dev show wlan0") echo u-1;; "-t -f SSID,SECURITY dev wifi list ifname wlan0 --rescan no") {listed};; *) exit 2;; esac'}.items():
        (tmp_path / "bin" / program).write_text(f"#!/bin/bash\n{text}\n")
        (tmp_path / "bin" / program).chmod(0o755)
    done = subprocess.run(["bash", "-c", asked.replace("/sys/class/net/wlan0/address", str(tmp_path / "address"))], capture_output=True, text=True, env={"PATH": f"{tmp_path}/bin:{os.environ['PATH']}"})
    assert (done.returncode, done.stdout, done.stderr) == (0, says + "\n", "")


def test_the_program_that_knocks_sees_a_port_that_is_open_for_a_moment():
    """It runs here, against this machine alone: port 5000 opens for a moment while the command runs, and the other one is open all the time."""
    with socket.create_server(("127.0.0.1", 0), backlog=100) as always, socket.create_server(("127.0.0.1", 0)) as free:
        ports = always.getsockname()[1], free.getsockname()[1]
        free.close()
        threading.Thread(target=lambda: [always.accept()[0].close() for _ in iter(int, 1)], daemon=True).start()
        code = ec.KNOCKS.replace("os.setns(os.open('/run/netns/lab', os.O_RDONLY), os.CLONE_NEWNET)", "").replace("10.88.0.1", "127.0.0.1").replace("(5000, 22)", str(ports[::-1])).replace("{22: [], 5000: []}", f"{{{ports[0]}: [], {ports[1]}: []}}")
        assert "netns" not in code and "5000" not in code and "22" not in code.replace(str(ports), "").replace(str(ports[0]), "").replace(str(ports[1]), "")
        opens = f"import socket, time; time.sleep(0.4); s = socket.create_server(('127.0.0.1', {ports[1]}), backlog=100); time.sleep(0.3); s.close(); time.sleep(0.4); print('success'); raise SystemExit(3)"
        done = subprocess.run([sys.executable, "-I", "-", "0.5", sys.executable, "-c", opens], input=code, capture_output=True, text=True, timeout=60)
    found = json.loads(done.stdout)
    assert (found["exit"], found["said"]) == (3, "success\n") and found["took"] > 1000 and min(found["knocks"]) > 5
    open_at, all_the_time = found[str(ports[1])], found[str(ports[0])]
    assert open_at and -found["took"] + 400 < open_at[0] and open_at[-1] < -300 and all_the_time[0] < open_at[0] and all_the_time[-1] > 0


class Containers:
    """systemd's services for containers and images (KI-311). `open`: sockets that a program without root reaches; `bus`: names that answer it; `more`: what `systemctl show` says besides."""

    def __init__(self, **change):
        self.open, self.bus, self.up, self.starts, self.more, self.runs, self.root, self.tools, self.deaf, self.way_back, self.touched, self.asked = (), (), False, False, "", True, True, True, (), True, False, False
        self.__dict__.update(change)

    def ssh(self, command):
        if "python3 - /run/systemd" in command:
            sudo = "| sudo python3" in command
            one = ec.FOR_ROOT[1] if self.touched and self.way_back else ""
            self.asked = True
            return 0, "\n".join(f"{p} {'open' if (sudo and self.root) or p in self.open or p == one else 'EACCES'}" for p in ec.FOR_ROOT)
        if "touch /etc/systemd/system/systemd-machined.socket.d" in command:
            self.touched = True
        if "busctl --system" in command:
            name = command.split(" call ")[1].split()[0]
            return (0, "a(ssso) 0") if name not in self.deaf and command.startswith("sudo ") or name in self.bus else (1, "Call failed: Access denied")
        for words, answer in (("sudo machinectl", (0, "No machines.") if self.tools else (1, "Failed to list machines")), ("is-active systemd-machined", (3, "active\ninactive\ninactive\ninactive" if self.up or self.starts and self.asked else "inactive\n" * 4)),
                              ("systemctl show '*.socket'", (0, SHOWN + self.more)), ("podman run", (0, "in the container") if self.runs else (125, "cannot set up namespace"))):
            if words in command:
                return answer
        return None


unit = lambda name, mode="0666", state="active", listen="/run/x (Stream)": f"SocketMode={mode}\nListen={listen}\nId={name}\nActiveState={state}\n"
SHOWN = "\n".join([unit("cups.socket"), unit("sshd.socket", listen="[::]:22 (Stream)"), unit("systemd-udevd-kernel.socket", listen="kobject-uevent 1 (Netlink)"), unit("systemd-machined.socket", "0600"), unit("systemd-journald@a.socket"),
                   unit("new.socket", state="inactive"), unit("sshd-vsock.socket", listen="vsock::22 (Stream)")])


class Doors:
    """The sockets of root's programs, and the two services that run only where they are used (KI-312). A line of `more` is one more that every program reaches."""
    OPEN = ("stream /run/dbus/system_bus_socket\tsystemd", "stream /run/cups/cups.sock\tcupsd (cups.service)", "dgram /run/systemd/notify\tsystemd", "dgram @9194195135516437221\tsystemd-udevd (udev)")
    SHOWN = ("Listen=/run/dbus/system_bus_socket (Stream)\nId=dbus.socket\n\nListen=/run/cups/cups.sock (Stream)\nListen=[::]:631 (Stream)\nId=cups.socket\n\nListen=/run/new (Stream)\nId=new.socket\n\n"
             "Listen=/run/report/a@b (Stream)\nId=systemd-journald@lab.socket")

    def __init__(self, **change):
        """`comes_back`: what a start of the PC brings when a home area or a key is there; `by_the_file`: a home area alone brings nothing, only the file does."""
        self.more, self.runs, self.bus_waits, self.session, self.made, self.comes_back, self.by_the_file = (), (), 0, (0, 0), True, ("homed", "gssproxy"), False
        self.folder, self.asked_for, self.home, self.key, self.lost, self.clock = False, False, False, False, False, 0.0
        self.__dict__.update(change)
        self.up = set(self.runs)

    def restarted(self):
        used = {name for name, there in (("homed", self.asked_for or self.home and not self.by_the_file), ("gssproxy", self.key)) if there}
        self.up = set(self.runs) | used & set(self.comes_back)

    def running(self):
        return ["active" if name in self.up else "inactive" for name in ("homed", "gssproxy")]

    def ssh(self, command):
        if "/tmp/reach.py" in command:
            return 0, "\n".join([*(f"yes - {x}" for x in (*self.OPEN, *self.more)), "no PermissionError stream /run/systemd/private\tsystemd"])
        if command == ec.LISTENS:
            return 0, self.SHOWN
        if command == "systemctl is-active systemd-homed gssproxy":
            return 3, "\n".join(self.running())
        if command == ec.HOMES:
            self.clock += self.bus_waits
            return (0, "a(susussso) 0") if "homed" in self.up else (1, "Call failed: The name org.freedesktop.home1 was not provided by any .service files")
        if "PAMName=systemd-user" in command:
            self.clock += self.session[1]
            return self.session[0], ""
        for step in re.split(" && |; ", command):                              # each step as a shell does it; one that fails ends those behind its &&
            if step == "sudo mkdir -p /etc/tgos":
                self.folder = True
            elif step == "sudo touch /etc/tgos/home-areas" and self.folder:
                self.asked_for = True
            elif step.startswith("sudo systemctl start systemd-homed") and (self.asked_for or self.home):
                self.up.add("homed")
            elif step.startswith("sudo rm /etc/tgos/home-areas"):
                self.asked_for = False
            elif step.startswith("sudo touch /etc/krb5.keytab"):
                self.key = True
            elif "homectl create labhome" in step:
                self.home = self.made and "homed" in self.up
                return (0, "") if self.home else (1, "Operation on home labhome failed")
            elif step.startswith("homectl list"):
                self.up |= {"homed"} if self.home else set()                   # the bus starts it for the question
                return 0, "labhome 60001" if self.home and not self.lost else "No home areas."
            else:
                return None
        return 0, ""


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"more": ("stream /run/new\tsomething (new.service)",)}, "but /run/new something (new.service)"), ({"more": ("stream /run/gssproxy.sock\tgssproxy (gssproxy.service)",)}, "but /run/gssproxy.sock"),
    ({"more": ("dgram @55\tsystemd-homed (systemd-homed.service)",)}, "but @N systemd-homed"), ({"more": ("stream /run/report/a@b\tsystemd",)}, None), ({"more": ("dgram @55\t(udev-worker) (workers), systemd-udevd (udev)",)}, None),
    ({"more": ("dgram /run/systemd/notify\tanother (another.service)",)}, "but /run/systemd/notify another"), ({"runs": ("homed",)}, "do not run on a PC that uses neither"),
    ({"runs": ("gssproxy",)}, "do not run on a PC that uses neither"), ({"bus_waits": 4}, "is told no at once"), ({"session": (0, 4)}, "does not wait for them"), ({"session": (1, 0)}, "does not wait for them"),
    ({"made": False}, "the first one is made"), ({"comes_back": ()}, "both start by themselves"), ({"comes_back": ("homed",)}, "both start by themselves"), ({"comes_back": ("gssproxy",)}, "both start by themselves"),
    ({"by_the_file": True}, "both start by themselves"), ({"lost": True}, "both start by themselves")],
    ids=["healthy", "a unit nobody read", "gssproxy's", "homed's", "an instance of a unit that was read", "udev while its helpers work", "another program at a known name", "homed runs", "gssproxy runs", "the bus waits", "a session waits", "a session fails",
         "no home area can be made", "they stay away", "gssproxy stays away", "homed stays away", "homed comes by the file alone", "the home area is lost"])
def test_the_case_of_roots_own_sockets_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    v = Dry(tmp_path)
    v.disks = Doors(**change)
    ticks = iter(range(10**9))
    monkeypatch.setattr(ec.time, "time", lambda: v.disks.clock + next(ticks) / 100)
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    ec.sockets_of_root_that_any_program_reaches(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"open": ec.FOR_ROOT}, "reaches none of the 10 sockets"), ({"open": ec.FOR_ROOT[-1:]}, "reaches none of the 10 sockets"), *(({"bus": (name,)}, f"nor {name} on the system bus") for name in ec.FOR_ROOT_ON_THE_BUS),
    ({"starts": True}, "started nothing"), ({"up": True}, "started nothing"), ({"more": "\n" + unit("new.socket")}, "nobody has read new.socket"), ({"more": "\n" + unit("new.socket", "0600", listen="@new (Stream)")}, "nobody has read new.socket"),
    ({"runs": False}, "cannot set up namespace"), ({"root": False}, "root reaches all of them"), ({"deaf": ("org.freedesktop.import1",)}, "root is answered on the bus"), ({"tools": False}, "root's tools"), ({"way_back": False}, "the owner's empty file"),
], ids=["healthy", "open sockets", "one open socket", "machined on the bus", "importd on the bus", "portabled on the bus", "sysupdated on the bus", "a service started", "a service was up before", "a new open socket", "a new name without a file", "no container",
        "closed to root", "the bus closed to root", "root's tools fail", "no way back"])
def test_the_case_of_the_services_for_containers_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = Containers(**change)
    ec.systemds_services_for_containers(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed) and len(failed) == (2 if "open" in change else 1), failed


def test_the_case_asks_for_the_sockets_and_names_that_the_build_closes():
    build = Path(__file__).resolve().parent.parent / "image/build"
    assert set(re.findall(r'"[\w-]+\.socket": "(/run/[^"]+)"', (build / "sockets-check.py").read_text())) == set(ec.FOR_ROOT)
    assert dict(re.findall(r'\("systemd-\w+", "([\w.]+)", "(\w+)"\)', (build / "dbus-check.py").read_text())) == ec.FOR_ROOT_ON_THE_BUS


class Driver:
    """Bazzite's ryzen_smu, on a PC in Protected Gaming Mode and in General Mode (KI-212)."""

    def __init__(self, v, **change):
        self.v, self.open, self.by_hand = v, False, ""                          # by_hand: the mode of the start in which root loaded it
        self.word, self.closed, self.unit, self.protected_refuses, self.by_name, self.taken = True, True, "active", True, True, "ryzen_smu"
        self.__dict__.update(change)

    def loaded(self):
        return self.by_hand == self.v.runs_in or (self.open or not self.closed) and not (self.word and self.v.runs_in == "protected")

    def ssh(self, command):
        refused = self.word and self.protected_refuses and self.v.runs_in == "protected"
        if command == "cut -d' ' -f1 /proc/modules":
            return 0, "fuse\nryzen_smu" if self.loaded() else "fuse"
        if command == "cat /proc/cmdline":
            return 0, "rw" + (" module_blacklist=ryzen_smu" if self.word and self.v.runs_in == "protected" else "")
        if command == "sudo cat /sys/module/kernel/parameters/module_blacklist":
            return 0, self.taken if self.word else "(null)"
        if command.startswith("cat /usr/lib/modules-load.d/ryzen_smu.conf"):
            return 0, f"ryzen_smu\n{self.unit}"
        if command.startswith("sudo modprobe ryzen_smu"):
            self.by_hand = self.v.runs_in if self.by_name and not refused else ""
            return (1, "Operation not permitted\n" * 2) if refused else (0 if self.by_name else 1, "")
        if "touch /etc/modprobe.d/tgos-closed-hardware-access.conf" in command:
            self.open = True
        if "rm /etc/modprobe.d/tgos-closed-hardware-access.conf" in command:
            self.open = False
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"word": False}, "its kernel command line refuses the driver"), ({"closed": False}, "the start does not load it"), ({"unit": "failed"}, "Bazzite's line asks for it"),
    ({"protected_refuses": False}, "root does not load it either"), ({"by_name": False}, "without the file root loads it by its name"), ({"taken": "hid_sensor_hub"}, "and the kernel took that word"),
], ids=["healthy", "no word", "loaded at the start", "a failed unit", "not refused", "not even for root", "another word came later"])
def test_the_case_of_the_driver_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = Driver(v, **change)
    ec.a_driver_that_hands_out_the_processor(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class StartOptions:
    """A player's own module_blacklist= in front of TGOS's, a parameter that went away and a guard that is switched off (KI-552, KI-553, KI-555). The words of the checks are TGOS's own."""

    def __init__(self, v, **change):
        self.v, self.line = v, ["rw", "tgos.mode=protected", "proc_mem.force_override=ptrace", "module_blacklist=ryzen_smu"]
        self.next, self.by_hand, self.masked, self.off = list(self.line), False, False, False
        self.keeps, self.notes, self.names, self.appends, self.restores = True, True, True, True, True
        self.driver, self.wrong, self.told, self.starts, self.sneaks = "lpc_ich", {}, {}, 0, False                   # wrong: {(the start, what is asked): another answer}
        self.__dict__.update(change)

    def words(self):
        return [w.partition("=")[2].split(",") for w in self.line if w.startswith("module_blacklist=")] or [[""]]

    def lost(self):
        return sorted({n for names in self.words()[:-1] for n in names} - set(self.words()[-1]))

    def loaded(self):
        return self.driver not in self.words()[-1] and (self.by_hand or self.driver not in self.lost() or not self.keeps)

    def says(self):
        missing = [] if ec.A_PARAMETER in self.line or not self.names else [ec.A_PARAMETER]
        kept = not self.loaded()
        fix = checks._one_blacklist(cmdline.parse(" ".join(self.line)), kept) if self.lost() else ""
        guards = [status_guards.judge({"tgos-kernel-guards.service": {"load_state": "masked", "active_state": "inactive", "unit_file_state": "masked"}})[0].text] if self.off and self.notes else []
        said = {"PM-1": ["warn" if missing else "pass", {"mode": "protected"} | ({"missing": missing} if missing else {}), checks._restore(cmdline.parse(" ".join(self.line)), "no_mark", missing) if missing else ""],
                "K-6": ["warn" if self.lost() else "pass", {"unread_blacklist": self.lost(), "kept_blocked": kept} if self.lost() else {}, fix], "guards": guards}
        return said | self.told.get((self.starts, self.by_hand), {})

    def restarted(self):
        self.line, self.by_hand, self.off, self.starts = list(self.next), False, self.masked, self.starts + 1

    def ssh(self, command):
        for (start, part), answer in self.wrong.items():
            if start == self.starts and part in command:
                return answer
        if command == "cat /proc/cmdline":
            return 0, " ".join(self.line) + "\n"
        elif command == "cut -d' ' -f1 /proc/modules":
            return 0, "fuse\n" + (self.driver if self.loaded() else "")
        elif command.endswith("parameters/module_blacklist"):
            return 0, ",".join(self.words()[-1])
        elif command == ec.SAYS_OF_THE_LINE:
            return 0, "a line of the shell\n" + json.dumps(self.says())
        elif "sudo rpm-ostree kargs" in command:
            for how, word in re.findall(r"--(append|delete)=(\S+)", command.partition("kargs")[2].partition(" 2>&1")[0]):
                self.next.append(word) if how == "append" and self.appends else self.next.remove(word) if how == "delete" and word in self.next else None
            return 0, "Changes queued for next boot."
        elif command.startswith(f"sudo modprobe {self.driver} "):
            self.by_hand = self.sneaks
            return (0, "") if self.loaded() and not self.sneaks else (1, "Operation not permitted")
        elif f"sudo insmod $(modinfo -n {self.driver})" in command:
            refused = self.driver in self.words()[-1]
            self.by_hand = not refused
            return 0, "insmod: ERROR: could not insert module /var/tmp/lab.ko: Operation not permitted" if refused else ""
        elif "unmask tgos-kernel-guards" in command:
            self.masked = False
        elif "mask tgos-kernel-guards" in command:
            self.masked = True
            if "ujust tgos-restore-parameters" in command and self.restores:
                self.next.append(ec.A_PARAMETER)
            return 0, "The protection settings are back."
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"keeps": False}, "the start does not load lpc_ich"), ({"names": False}, "PM-1 names the parameter that is missing"), ({"notes": False}, "the guard that is switched off is named"),
    ({"restores": False}, "ujust tgos-restore-parameters put the parameter back"), ({"appends": False}, "the player's word stands in front of TGOS's"),
    ({"line": ["rw", "tgos.mode=protected", "module_blacklist=ryzen_smu"]}, "before: PM-1 and K-6 pass"), ({"driver": "e1000e"}, "none of the three drivers is loaded"),
    ({"wrong": {(1, "parameters/module_blacklist"): (0, "lpc_ich")}}, "the player's word stands in front"), ({"wrong": {(2, "parameters/module_blacklist"): (0, "ryzen_smu")}}, "after K-6's command"),
    ({"wrong": {(1, "sudo modprobe lpc_ich "): (0, "")}}, "nor does modprobe"), ({"sneaks": True}, "nor does modprobe"),
    ({"told": {(1, False): {"K-6": ["warn", {"unread_blacklist": ["lpc_ich"], "kept_blocked": False}, ""]}}}, "K-6 says that TGOS keeps"), ({"told": {(1, False): {"K-6": ["warn", {"unread_blacklist": ["e1000e"], "kept_blocked": True}, ""]}}}, "K-6 says that TGOS keeps"),
    ({"told": {(1, False): {"PM-1": ["warn", {"missing": [ec.A_PARAMETER]}, "restart"]}}}, "PM-1 names the parameter"),
    ({"told": {(1, True): {"K-6": ["warn", {"kept_blocked": True}, "sudo rpm-ostree kargs --append=module_blacklist=ryzen_smu,lpc_ich"]}}}, "then K-6 no longer says"),
    ({"wrong": {(1, "sudo insmod"): (1, "")}, "told": {(1, False): {"K-6": ["warn", {"unread_blacklist": ["lpc_ich"], "kept_blocked": False}, "sudo rpm-ostree kargs --append=module_blacklist=ryzen_smu,lpc_ich"]}}}, "then K-6 no longer says"),
    ({"wrong": {(2, "sudo insmod"): (0, "")}}, "so root does not load it from its file"), ({"told": {(2, False): {"K-6": ["warn", {}, ""]}}}, "K-6 passes"), ({"told": {(2, False): {"guards": ["another guard"]}}}, "the guard that is switched off is named"),
    ({"wrong": {(3, "/proc/modules"): (0, "fuse")}}, "without the player's word the driver is back"), ({"told": {(3, False): {"guards": ["tgos-kernel-guards.service is masked"]}}}, "and nothing is said anymore"),
], ids=["healthy", "the driver loads", "no word about the parameter", "no word about the guard", "not put back", "rpm-ostree adds nothing", "wrong before", "no such driver", "the kernel took the first word", "the kernel passes K-6's word over",
        "modprobe says yes", "modprobe loads it", "not kept", "another driver is named", "no recipe", "still kept", "insmod does nothing", "insmod is not refused", "K-6 still warns", "another guard", "the driver stays away", "a note stays"])
def test_the_case_of_a_players_start_options_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = StartOptions(v, **change)
    try:
        ec.a_players_own_start_options(v)
    except ec.Failed as e:
        v.r.check(False, str(e))
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class Memory:
    """Who reads a game's memory, by the mode of the start (KI-385). WRONG: {(who, what the game runs in): answer}; the rest by name."""
    WAYS = ("process_vm_readv", "/proc/PID/mem", "attach", "take a file")

    def __init__(self, v, monkeypatch=None, **change):
        if monkeypatch:
            monkeypatch.setattr(ec, "run", self.run)
        self.v, self.guard, self.tries, self.maps, self.wrong, self.crash, self.gdb, self.other, self.refusals, self.inside = v, "on", 0, "yes", {}, "Signal: 11 (SEGV)\n#0  0x00007f string_at (ctypes)", True, None, "", False
        self.lines = "\n\n".join(f"Result=success\nActiveState=inactive\nFragmentPath=/run/systemd/generator/{unit}.mount" for unit in ("sys-kernel-debug", "sys-kernel-debug-tracing"))
        self.drivers, self.unit, self.unmarked, self.windows, self.epic = False, "", "", "RESULT: PASS | xproc_mem pass", "installer exit code: 0\nuninstaller exit code: 0"
        self.__dict__.update(change)

    def ssh(self, command):
        protected = self.v.runs_in == "protected"
        if "tpm2-measure.log" in command:
            return 0, f"tgos-posture:v3;x=y;guard={self.guard}\nno program reaches the memory of another one" if protected else self.unmarked
        if "tgos-memory-guard check" in command:
            return (self.tries if protected else 1), "tried"
        if "--unit=lab-game" in command:
            self.inside = "bwrap" in command
        if "journalctl --user -u lab-game" in command:
            return 0, "4711 1234"
        if found := re.search(r"look '([^']+)' 4711 1234", command):
            who = found[1]
            can = "Easy" in who or not protected and (who == "root" or self.inside)
            answer = self.wrong.get((who, self.inside, protected), "yes" if can else "EPERM")
            return 0, "\n".join(f"now: {who}: {way}: {answer}" for way in self.WAYS) + f"\nnow: {who}: look at its maps: {self.maps}"
        if "coredumpctl" in command:
            return 0, self.crash
        if "mount -t debugfs" in command:
            return (0, "") if self.drivers or not protected else (32, "mount: /run/lab-debugfs: permission denied.")
        if "sys-kernel-debug-tracing.mount" in command:
            return 0, "Current boot: protected\n" + self.lines
        if "sys-kernel-debug.mount" in command:
            return 0, self.unit or ("inactive" if protected else "active")
        if " gdb " in command:
            works = self.gdb if "starti" in command else self.other if self.other is not None else not protected
            return 0, "rip            0x7ffff7fe4540      0x7ffff7fe4540 <_start>" if works else "ptrace: Operation not permitted."
        if "ausearch --input-logs -m avc" in command:
            return 0, self.refusals
        return None

    def run(self, *command, **more):
        return subprocess.CompletedProcess(command, 0, self.windows if "proton" in str(command[0]) else self.epic)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"guard": "off"}, "Protected Gaming Mode: the guard is in"), ({"tries": 1}, "tried again on the running system: exit 1"), ({"unmarked": "x;guard=on\nno program reaches the memory"}, "General Mode: the guard is not in"),
    ({"wrong": {("root", False, True): "yes"}}, "Protected Gaming Mode: root does not read a game's memory"), ({"wrong": {("root", True, True): "yes"}}, "Protected Gaming Mode: root does not read a game in a container's memory"),
    ({"wrong": {("a program of the same account", True, True): "yes"}}, "a program of the same account does not read a game in a container's memory"),
    ({"wrong": {("root in the place of Easy Anti-Cheat", False, True): "EPERM"}}, "in the place of Easy Anti-Cheat reads a game's memory"), ({"wrong": {("root", False, False): "EPERM"}}, "General Mode: root reads a game's memory"),
    ({"maps": "EACCES"}, "sees its maps as crash reports do"), ({"crash": "Signal: 11 (SEGV)\n(no stack)"}, "a crash is reported with its stack"), ({"gdb": False}, "a debugger runs a program that it starts"),
    ({"other": True}, "Protected Gaming Mode: root's debugger with a program that runs already"), ({"drivers": True}, "Protected Gaming Mode: root and the drivers' debugging files"),
    ({"unit": "failed"}, "systemd mounts them only where that is allowed"), ({"lines": "Result=exit-code\nActiveState=failed\nFragmentPath=/run/systemd/generator/sys-kernel-debug.mount\n\nResult=success\nActiveState=inactive\nFragmentPath=/run/systemd/generator/sys-kernel-debug-tracing.mount"}, "in /etc/fstab the PC starts, without the two"),
    ({"lines": "Result=success\nActiveState=inactive\nFragmentPath=/run/systemd/generator/sys-kernel-debug.mount\n\nResult=success\nActiveState=inactive\nFragmentPath=/run/systemd/generator/sys-kernel-debug-tracing.mount\n/sys/kernel/debug debugfs debugfs rw"}, "in /etc/fstab the PC starts, without the two"),
    ({"lines": "Result=success\nActiveState=inactive\nFragmentPath=/usr/lib/systemd/system/sys-kernel-debug.mount\n\nResult=success\nActiveState=inactive\nFragmentPath="}, "in /etc/fstab the PC starts, without the two"),
    ({"refusals": 'avc:  denied  { bpf } for  pid=1285 comm="kmscon" capability=39  scontext=x tclass=capability2 permissive=0'}, None),
    ({"refusals": 'avc:  denied  { bpf } for  pid=1285 comm="tgos-memory-gua" capability=39  scontext=x tclass=capability2 permissive=0'}, "SELinux refused nothing of it"),
    ({"refusals": 'avc:  denied  { prog_load } for  pid=1 comm="systemd" scontext=x tclass=bpf permissive=0'}, "SELinux refused nothing of it")])
def test_the_case_of_the_memory_of_games_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Memory(v, **change)
    ec.memory_of_games(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


@pytest.mark.parametrize("change, says", [({}, None), ({"guard": "off"}, "and the guard is in"), ({"windows": "RESULT: FAIL | xproc_mem fail"}, "Proton's five tests"), ({"epic": "installer exit code: 1"}, "Easy Anti-Cheat's service")])
def test_the_case_of_windows_games_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Memory(v, monkeypatch, **change)
    ec.windows_games_and_the_guard_of_the_memory(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class Attach:
    """Who opens another program's memory, by the mode of the start and the owner's file (KI-213)."""

    def __init__(self, v, **change):
        self.v, self.owners, self.general, self.general_way_back, self.protected, self.root, self.debugger = v, False, "1", "0", "1", True, True
        self.owners_wins, self.tuned, self.reads = "1", "1", None                # ptrace_scope of a protected start with the owner's file, and after TuneD; what the memory does whatever the value is
        self.performance = False
        self.__dict__.update(change)

    def ssh(self, command):
        scope = self.general_way_back if self.owners else self.general
        if self.v.runs_in == "protected":
            scope = self.protected if not self.owners else self.tuned if self.performance else self.owners_wins
        if command == "cat /proc/sys/kernel/yama/ptrace_scope":
            return 0, scope
        if command.startswith("sleep 60 & "):
            can = self.root if "sudo python3" in command else scope == "0" if self.reads is None else self.reads
            return 0, "it reads" if can else "PermissionError: [Errno 13] Permission denied: '/proc/4711/mem'"
        if " gdb " in command:
            return 0, "rip            0x7ffff7fe4540      0x7ffff7fe4540 <_start>" if self.debugger else "warning: ptrace: Operation not permitted"
        if "tuned-adm profile throughput-performance-bazzite" in command:
            self.performance = True
            return 0, "Current active profile: throughput-performance-bazzite\n1"
        if "tee /etc/sysctl.d/60-tgos-attach.conf" in command:
            self.owners = True
        if "rm /etc/sysctl.d/60-tgos-attach.conf" in command:
            self.owners = False
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"general": "0"}, "General Mode: ptrace_scope is 0"), ({"protected": "0"}, "Protected Gaming Mode: ptrace_scope is 0"), ({"general_way_back": "1"}, "General Mode with the owner's file: ptrace_scope is 1"),
    ({"root": False}, "root reads it"), ({"debugger": False}, "a debugger runs a program that it starts"),
    ({"owners_wins": "0"}, "Protected Gaming Mode with the owner's file: ptrace_scope is 0"), ({"tuned": "0"}, "Protected Gaming Mode with the owner's file, and Performance: ptrace_scope is 0"),
    ({"reads": True}, "General Mode: ptrace_scope is 1, and for a program of the same person: it reads"), ({"reads": False}, "General Mode with the owner's file: ptrace_scope is 0, and for a program of the same person: PermissionError"),
], ids=["healthy", "as before", "not protected", "no way back", "not even root", "no debugger", "the owner's file wins", "TuneD brings it back", "the value is right and the memory open",
        "the value is right and the memory closed"])
def test_the_case_of_programs_that_read_each_other_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = Attach(v, **change)
    ec.programs_that_read_each_other(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


class Machines:
    """What the kernel gives a program of the helpers for virtual machines (KI-214)."""

    def __init__(self, **change):
        self.file = self.listed = self.member = False                               # the owner's empty file; the group in /etc/group; the owner in it
        self.rights = {"vhost-net": "660", "vhost-vsock": "660"}
        # what may be wrong
        self.stuck = self.loopback = self.for_all = self.loads_anyway = self.early_file = self.no_drivers = self.no_loopback = self.opens_later = self.stays_open = self.sctp = False
        self.no_guard = self.start_loads_nothing = self.sctp_stays = self.sctp_at_once = self.no_list = self.copied = False
        self.advice_works = True
        self.after_the_driver = "660"
        self.__dict__.update(change)
        self.start()

    def start(self):
        """The lab's PC is a virtual machine: systemd loads the sockets for its device, and the way to itself where no file keeps it out."""
        self.listens = True
        self.modules = {"vsock", "vmw_vsock_virtio_transport", "vmw_vsock_virtio_transport_common"} | ({"vsock_loopback"} if self.file or self.loopback else set())

    def ssh(self, command):
        if command == "cut -d' ' -f1 /proc/modules":
            return 0, "\n".join({"fuse"} | self.modules)
        if "modprobe -r" in command:
            self.listens = self.listens and "stop sshd-vsock.socket" not in command
            for m in re.search(r"for m in (.*?);", command)[1].split():                                    # a module goes only once nothing needs it
                if not (m == "vsock" and (self.listens or self.stuck or len(self.modules & {"vsock_loopback", "vmw_vsock_virtio_transport", "vmw_vsock_virtio_transport_common"}))):
                    self.modules.discard(m)
        if "socket.socket(40" in command:
            if self.for_all or self.file and self.no_guard:
                self.modules |= {"vsock", "vsock_loopback"}
            if self.loads_anyway:
                self.modules |= {"vsock_loopback"}
            return 0, "a socket" if "vsock" in self.modules else "OSError: [Errno 97] Address family not supported by protocol"
        if "os.open(" in command:
            device = "vhost-net" if "/dev/vhost-net" in command else "vhost-vsock"
            root, bare = "sudo python3" in command, "--clear-groups" in command
            may = root or self.rights[device] == "666" or self.member and not bare
            if may and not self.no_drivers:
                self.modules |= {"vhost", device.replace("-", "_")} | ({"vsock"} if device == "vhost-vsock" else set())
                self.rights[device] = "666" if self.rights[device] == "666" else self.after_the_driver
            return 0, "open" if may else f"PermissionError: [Errno 13] Permission denied: '/dev/{device}'"
        if "systemd-tmpfiles --create" in command and self.early_file:                 # the base's line comes last
            self.rights = dict.fromkeys(self.rights, "666")
        if command.startswith("stat -c"):
            return 0, "/dev/kvm 666 kvm\n" + "\n".join(f"/dev/{d} {r} kvm" for d, r in self.rights.items())
        if "socket.socket(2, 1, 132)" in command:
            return 0, "a socket\n1" if self.sctp else "OSError: [Errno 93] Protocol not supported\n0"
        if command.startswith("sed '/^blacklist sctp$/d'"):                              # one of the two files
            self.copied, self.sctp = "tee /etc/modprobe.d/tgos-closed-protocols.conf" in command, self.no_guard or self.sctp_at_once
        if command == "sudo systemctl restart systemd-modules-load.service" and self.file and not self.start_loads_nothing:
            self.modules |= {"vsock"} | (set() if self.no_loopback else {"vsock_loopback"}) | (set() if self.no_list else {"vsock_diag"})
        if "tgos-closed-vm-sockets.conf" in command:                                    # the case restarts the PC after each
            self.file = "touch" in command or self.stays_open
            self.sctp = self.copied and "echo sctp | sudo tee /etc/modules-load.d/sctp.conf" in command and not self.start_loads_nothing or self.sctp_stays
            assert self.file == ("vsock_loopback vsock_diag | sudo tee /etc/modules-load.d/vsock.conf" in command) or self.stays_open
            self.listed = self.listed or "grep '^kvm:' /usr/lib/group | sudo tee -a /etc/group" in command
            if "usermod -aG kvm $USER" in command:                                      # without the group's line in /etc/group usermod says nothing and does nothing
                self.member = self.listed and self.advice_works
            if "gpasswd -d $USER kvm" in command:
                self.member = False
            self.rights = {"vhost-net": "666" if self.opens_later else "660", "vhost-vsock": "660"}
            self.start()
            if self.file and not self.start_loads_nothing and not self.stays_open:
                self.modules |= {"vsock_diag"} - ({"vsock_diag"} if self.no_list else set())
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"stuck": True}, "taken out, as on a PC"), ({"loopback": True}, "not even systemd loads"), ({"for_all": True}, "the image as it is: a program asks"),
    ({"loads_anyway": True}, "the image as it is: and the kernel loads nothing"), ({"rights": {"vhost-net": "666", "vhost-vsock": "660"}}, "the image as it is: a program asks"),
    ({"rights": {"vhost-net": "660", "vhost-vsock": "664"}}, "the image as it is: who may open what"), ({"early_file": True}, "after somebody ran systemd-tmpfiles once more"),
    ({"advice_works": False}, "the owner opens both devices"), ({"no_drivers": True}, "the owner opens both devices"), ({"no_loopback": True}, "does it once more, and a program gets a socket"),
    ({"no_guard": True}, "with the owner's files too a program does not make the kernel load them"), ({"start_loads_nothing": True}, "with its name in /etc/modules-load.d as well"), ({"sctp_stays": True}, "and SCTP is closed again"),
    ({"sctp_at_once": True}, "the guard in the kernel still loads nothing"), ({"no_list": True}, "the start loaded their list as well"),
    ({"after_the_driver": "666"}, "with the drivers there the devices stay closed"), ({"opens_later": True}, "without the group and the files: who may open"),
    ({"stays_open": True}, "without the group and the files: not even systemd loads"),
], ids=["healthy", "not taken out", "loopback at the start", "sockets for all", "refused, but loaded", "vhost-net for all", "wrong rights", "the base's line of tmpfiles.d comes last", "the advice does nothing",
        "no driver behind the devices", "a socket without loopback", "a program loads them itself", "the start loads nothing", "SCTP stays open", "SCTP without the start", "the list does not come", "open once the driver is there", "open after a restart", "the way back is for good"])
def test_the_case_of_virtual_machines_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = Machines(**change)
    ec.what_programs_get_of_virtual_machines(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


def test_the_case_of_virtual_machines_tries_what_the_help_page_says():
    """The first form of the advice, `usermod` alone, did nothing: the group stands in /usr/lib/group only (review of E-387)."""
    page = (REPO / "docs/when-something-goes-wrong.md").read_text().replace("\\|", "|")
    rule = (REPO / "image/files/usr/lib/udev/rules.d/72-tgos-vm-devices.rules").read_text()
    for command in ec.JOIN_KVM:
        assert f"`{command}`" in page and f"#   {command}" in rule
    closed = [(REPO / "image/files/usr/lib/modprobe.d" / f"tgos-closed-{name}.conf").read_text() for name in ("vm-sockets", "protocols")]
    for command in ec.VM_SOCKETS:                                                      # the first alone stopped being enough with D-341 (E-739)
        assert f"`{command}`" in page and f"#   {command}\n" in closed[0]
    assert "\n#   echo sctp | sudo tee /etc/modules-load.d/sctp.conf\n" in closed[1]                      # a line of its own: broken over two it writes no file, and says "sctp" all the same
    assert f"`{ec.LEAVE_KVM}`" in page
    assert ec.NOT_IN_THIS_VM == {"hv_sock", "ryzen_smu", "vsock_loopback", "vmw_vsock_vmci_transport"}


class Settings:
    """The two settings of the kernel (KI-317): who obeys a redirect, and what a filter costs."""

    def __init__(self, **change):
        self.obeys, self.harden, self.arrives, self.costs, self.old_card, self.reaches, self.way_back, self.files, self.filter = False, "1", True, 4.0, False, 4, True, False, True
        self.versions, self.forwarded, self.remedy, self.hides = (4, 6), False, True, False
        self.__dict__.update(change)

    def restarted(self):
        if self.files and self.way_back:
            self.obeys, self.harden = True, "1" if self.hides else "0"

    def ssh(self, command):
        if command.startswith("cd /proc/sys/net && grep"):
            cards = [f"ipv{n}/conf/{card}/accept_redirects:{int(self.obeys)}" for n in (4, 6) for card in ("all", "default", "lo", "enp1s0")]
            return 0, "\n".join(cards[:-1] + [cards[-1][:-1] + str(int(self.obeys or self.old_card))])
        if "lab-redirects.py" in command:
            to = {n: "3" if self.arrives and (self.obeys or "obey" in command or self.forwarded and n == 4) else "1" for n in (4, 6)}
            return 0, json.dumps({f"IPv{n}": {"before": net + "1", "after": net + to[n], "answers of 4": self.reaches} for n, net in ((4, "10.77.1."), (6, "fe80::")) if n in self.versions})
        if "net.ipv4.ip_forward=0" in command:
            self.forwarded = True
        if "restart systemd-sysctl" in command and self.remedy:
            self.forwarded = False
        if "lab-filter-cost.py" in command:
            rows = [f"{title} | 9 steps | user {user} | bpf_jit_harden {value} | 70.1 | {100 + value * self.costs * (user > 0)} | 31" for title in ("no filter", "rules like Flatpak's", "300 comparisons") for user in (1000, 0) for value in (0, 1)]
            return 0, "\n".join(["model name : lab", *rows, self.harden])
        if command.endswith("cat /proc/sys/net/core/bpf_jit_harden"):
            return 0, self.harden
        if "tee /etc/sysctl.d/60-tgos-redirects.conf" in command:
            self.files = True
        if "SystemCallFilter=~uname" in command:
            return 1, "uname: Operation not permitted" if self.filter else "Linux"
        if "SystemCallFilter=@system-service" in command:
            return 0, "inside"
        if "podman run" in command:
            return 0, "!... Hello Podman World ...!"
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"old_card": True}, "ipv6/conf/enp1s0/accept_redirects"), ({"arrives": False}, "so it does arrive"), ({"reaches": 0}, "the PC keeps its way"), ({"reaches": 3}, "the PC keeps its way"), ({"harden": "0"}, "net.core.bpf_jit_harden = 0"),
    ({"costs": 200.0}, "a filter costs a program little more: +0.0, +200.0"), ({"filter": False}, "what its filter refuses is refused"), ({"way_back": False}, "bring both defaults of the kernel back"),
    ({"hides": True}, "bring both defaults of the kernel back"), ({"versions": (4,)}, "the PC keeps its way"), ({"remedy": False}, "its remedy helps"),
], ids=["healthy", "a card that was there before the setting", "the redirect does not arrive", "the address does not answer", "one answer is lost", "the numbers are not hidden", "a filter became slow", "a filter that filters nothing", "no way back", "a way back for one setting only", "no answer for IPv6", "the remedy does not help"])
def test_the_case_of_the_kernels_settings_sees_what_is_wrong(change, says, tmp_path):
    v = Dry(tmp_path)
    v.disks = Settings(**change)
    ec.settings_of_the_kernel_that_the_base_leaves_open(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed


class Cards:
    """An SD card and a disk with games, and when the base's program mounts them (KI-318)."""

    def __init__(self, v, **change):
        self.v, self.locked, self.login, self.stick, self.on, self.waits, self.starts = v, False, False, False, set(), set(), 0
        self.card_at_once = self.stick_at_once = self.never = self.left = self.no_card = self.no_lock = self.only_logind = self.hint = self.remembers = self.deaf_after = self.writable = self.repaired = self.built_in_too = self.built_in_repaired = False
        self.__dict__.update(change)
        v.qmp = self.qmp

    def restarted(self):
        self.on, self.waits = set(), set()
        self.come("labcard", self.card_at_once)
        self.come("labasleep", False)
        if self.repaired and self.login:
            with (self.v.dir / "edge-labasleep.raw").open("r+b") as f:
                f.write(b"repaired")

    def come(self, name, at_once):
        (self.on if at_once or self.open() else self.waits).add(name)

    def open(self):
        return self.login and not (self.hint if self.only_logind else self.locked)

    def qmp(self, command, **arguments):
        assert arguments["id"] == "stick"
        if command == "device_add":
            assert not self.stick
            self.come("steamgames", self.stick_at_once)
        else:
            assert self.stick and "steamgames" not in self.on, "a disk is unmounted before it is pulled"
            self.waits -= set() if self.left else {"steamgames"}
        self.stick = command == "device_add"

    def ssh(self, command):
        if "90-lab.conf" in command:
            self.login = True
        if "loginctl lock-sessions" in command:
            self.locked = self.hint = not self.no_lock
        if "loginctl unlock-sessions" in command:
            self.locked = self.hint = False
            if not self.never:
                self.on, self.waits = self.on | self.waits, set()
        if "restart systemd-logind" in command:
            self.hint = self.remembers                                            # systemd 262 keeps the hint in no file
            self.never = self.deaf_after
        if "loginctl show-session" in command:
            return 0, f"LockedHint={'yes' if self.hint else 'no'}\nClass={'user' if self.login else 'greeter'}"
        if "is not an SD card or a USB disk" in command and (disk := self.v.dir / "edge-builtin.raw").exists():
            if self.built_in_repaired:
                disk.write_bytes(b"repaired")
            return 0, "/run/media/tgos/steamgames fuseblk rw" if self.built_in_too else "/dev/sda1 is not an SD card or a USB disk, so it is neither repaired nor mounted by itself"
        if "sudo umount" in command:
            self.on -= {"steamgames"}
        if "findmnt" in command:
            name = re.search("LABEL=([a-z]+)", command)[1]
            return 0, f"/run/media/tgos/{name} {'ext4' if name != 'labasleep' else 'fuseblk rw,nosuid' if self.writable else 'fuseblk ro,nosuid'}" if name in self.on else ""
        if command.startswith("test -b /dev/disk/by-label/labcard"):
            return int(self.no_card), ""
        if "systemctl list-units --failed" in command and "gos-wait-for-unlock" in command:
            return 0, "77 /usr/bin/bash /usr/libexec/tgos/tgos-wait-for-unlock sda" if "steamgames" in self.waits else ""
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"card_at_once": True}, "nobody has logged in, and the SD card is not mounted: /run/media"), ({"stick_at_once": True}, "with the screen locked the PC sees the disk and does not mount it: /run/media"),
    ({"never": True}, "is mounted once the screen is unlocked: before no, after no"), ({"left": True}, "nothing waits for it anymore: 77"), ({"no_card": True}, "the PC sees both SD cards"),
    ({"no_lock": True}, "`loginctl lock-sessions`: Class=user LockedHint=no"),
    ({"only_logind": True}, "a disk still waits, because Plasma's lock screen is there: /run/media"),
    ({"remembers": True}, "logind has started again and does not know that the screen is locked: Class=user LockedHint=yes"),
    ({"deaf_after": True}, "and it is mounted once the screen is unlocked: no"),
    ({"writable": True}, "the card of the Windows that is asleep is mounted read-only: /run/media/tgos/labasleep fuseblk rw"),
    ({"repaired": True}, "after three starts, one of them with a login, nothing on that Windows' card has changed"),
    ({"built_in_too": True}, "with the name that the base looks for, is left alone: /run/media"), ({"built_in_repaired": True}, "and nothing on it has changed"),
], ids=["healthy", "a card at the login screen", "a disk while locked", "never mounted again", "the waiting goes on", "no card", "the screen does not lock",
        "logind's word alone counts", "logind keeps the hint", "never mounted again after logind's new start", "the sleeping Windows' card is writable", "the sleeping Windows' card is repaired",
        "a built-in disk is mounted", "a built-in disk is repaired"])
def test_the_case_of_the_card_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, ""))
    monkeypatch.setattr(ec.sleeping_windows, "volume", lambda path, name, asleep, mib: path.write_text(f"{name} {asleep}"))
    v = Dry(tmp_path)
    v.disks = Cards(v, **change)
    ec.a_card_waits_until_the_pc_is_unlocked(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed
    assert not list(tmp_path.glob("edge-*"))


class AnotherLinux:
    """The partitions of a second, hibernated Linux on TGOS's disk, and what a start makes of them."""
    FAULTS = "takes_the_swap", "stops_the_start", "mounts", "no_folders", "not_from_fstab"

    def __init__(self, v, **change):
        assert set(change) <= set(self.FAULTS), "a fault that this PC doesn't know"
        self.v, self.theirs, self.folders, self.written = v, "", False, False
        self.__dict__.update({fault: False for fault in self.FAULTS} | change)

    def restarted(self):
        if self.theirs and self.takes_the_swap:
            self.theirs = "swap"

    def watched(self):
        """systemd refuses to mount at /home and /srv, which are links here, and the start ends."""
        return ("You are in emergency mode" if self.folders and self.stops_the_start else "login") + " after 30 s; waited for: no device"

    def ssh(self, command):
        if command == ec.ITS_SWAP:
            assert ("qemu-img", "resize") in self.v.on_the_host, "the disk has no room for them"
            self.theirs = "swsuspend"
            return 0, "swsuspend"
        if command == ec.ITS_FOLDERS:
            self.folders = not self.no_folders
            return 0, "Re-reading the partition table failed.: Device or resource busy\n" + ("\n".join(f"{kind.lower()} ext4" for _, kind in list(ec.OTHERS.values())[1:]) if self.folders else "")
        if command == ec.TAKEN:
            on = self.takes_the_swap or self.written and not self.not_from_fstab
            by = [name for name, here in (("dev-vda4.swap", self.takes_the_swap), ("srv.mount", self.folders and self.mounts)) if here]
            return 0, "\n".join(["mark: " + self.theirs, "swap: " + ("/dev/vda4 " if on else "") + "/dev/zram0", "mounted:" + " /var/srv" * (self.folders and self.mounts), " ".join(["by-itself:", *by])])
        if "tee -a /etc/fstab" in command:
            self.theirs, self.written = "swap", True
            return 0, ""
        return None


def second_linux(v, monkeypatch, **change):
    v.on_the_host, runs = [], ec.run
    monkeypatch.setattr(ec, "run", lambda *a, **kw: v.on_the_host.append(a[:2]) or runs(*a, **kw))
    return AnotherLinux(v, **change)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"takes_the_swap": True}, "its session is still there: ['swap']"), ({"takes_the_swap": True}, "no other: ['/dev/vda4"), ({"takes_the_swap": True}, "of the partitions: ['dev-vda4.swap"), ({"mounts": True}, "and mounts neither: ['/var/srv', 'srv.mount"),
    ({"stops_the_start": True}, "TGOS starts beside them: You are in emergency mode"), ({"no_folders": True}, "its server data are there: ['Device', 'or'"),
    ({"not_from_fstab": True}, "written into /etc/fstab is used")])
def test_the_lab_sees_what_is_taken_from_another_linux(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = second_linux(v, monkeypatch, **change)
    finds("another-linux-on-the-disk-of-tgos", v.disks, change, says)


class Usb:
    """A PC with USB sockets, and the drivers that its devices get (KI-320)."""
    DRIVERS = {"usb-storage": "usb-storage", "usb-audio": "snd-usb-audio", "usb-kbd": "usbhid", "usb-ccid": "nobody"}                    # but a phone, which is "usb-ccid" too, has "usbfs" once its program has it

    def __init__(self, v, **change):
        self.v, self.login, self.locked, self.there, self.known, self.masked = v, False, False, {}, set(), False
        self.at_login = self.while_locked = self.keyboard_waits = self.forgets = self.never = self.no_way_back = self.read = self.falls = self.open_too = self.no_lock = self.swapped = self.no_reader = self.own_at_once = self.plain_for_ever = self.stays_shut = self.crash_opens = self.gives_up = self.silent = self.taken = self.no_rule = False
        self.dead = 0
        self.__dict__.update(change)
        v.qmp = self.qmp

    def closed(self):
        return not self.masked and (not self.login or self.locked)

    def restarted(self):
        pass

    def qmp(self, command, **a):
        if command == "send-key":
            return None
        if command == "device_del":
            return self.there.pop(a["id"], None)
        self.stranger = a.get("serial") == "LAB3"
        assert a["id"] not in self.there and a["port"] not in [p for p, *_ in self.there.values()], "the port is taken"
        known = (a["driver"], a["port"]) in self.known and not self.forgets and (not self.stranger or self.swapped) and not (a["driver"] == "usb-ccid" and self.no_reader)
        waits = self.open_too or self.closed() and not known and (a["driver"] != "usb-kbd" or self.keyboard_waits) and not (self.while_locked if self.login else self.at_login)
        self.there[a["id"]] = [a["port"], a["driver"], "" if waits else self.DRIVERS[a["driver"]]]
        if a["id"] == "phone":
            self.phones += 1
            self.there["phone"][2] = "usbfs" if not self.closed() or self.phone_at_once else ""

    phones, phone_at_once, phone_lost = 0, False, 0

    def lets_in(self):
        for name, d in self.there.items():
            d[2] = self.DRIVERS[d[1]] if name != "phone" else "usbfs" if self.phones != self.phone_lost else ""

    def ssh(self, command):
        if "90-lab.conf" in command:
            self.login = True
        if "loginctl lock-sessions" in command:
            self.locked, self.known = True, {(kind, port) for port, kind, _ in self.there.values()}
        if "exec systemctl suspend" in command and not self.no_lock:             # Plasma locks the screen first
            self.ssh("loginctl lock-sessions")
        if "loginctl unlock-sessions" in command:
            self.locked = False
            self.lets_in() if not self.never and not (self.stays_shut and self.dead) else None
        if "lab-usb-reader.py 'QEMU" in command:
            return 0, "a program can have it" if self.there["cardreader"][2] else "no program can have it: No such device"
        if "loginctl show-session" in command:
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass={'user' if self.login else 'greeter'}"
        if "mask --now" in command and "unmask" not in command:
            self.masked = True
            self.lets_in() if not self.no_way_back else None
        if "unmask" in command:
            self.masked = False
        if "kill -s SEGV" in command:
            self.dead += command.count("kill -s SEGV")
            self.lets_in() if self.dead > 5 and self.gives_up or self.crash_opens else None
        if "lab-added" in command and command.startswith("cat"):
            return 0, "0\n1" if not self.silent else "0"
        if "cat /run/lab-taken" in command:
            return 0, "" if self.no_rule else "0003:0627:0001.0004"
        if "/sys/bus/hid/devices" in command and self.taken and self.locked:
            return 0, ""
        if "/sys/bus/hid/devices" in command:
            return 0, "cherry" if self.own_at_once or not self.locked and not self.plain_for_ever else "hid-generic"
        if "/dev/disk/by-id" in command:
            return 0, "1" if self.read or self.there["disk2"][2] else "0"
        if "/sys/bus/usb/devices/*/serial" in command:
            what = {"LAB1": "disk1", "LAB2": "disk2", "LAB3": "changeddisk2", "QEMU USB Audio": "soundcard", "QEMU USB Keyboard": "keyboard", "QEMU USB CCID": "phone"}[re.search("grep -lxsF '([^']+)'", command)[1]]
            return 0, self.there.get(what, ["", "", ""])[2]
        if "-p NRestarts" in command:
            return 0, f"NRestarts={int(self.falls) + self.dead}\nActiveState=active"
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"at_login": True}, "nobody has logged in: a keyboard works, and a disk waits: keyboard usbhid, disk 2 usb-storage"), ({"open_too": True}, "a disk waits: keyboard -"),
    ({"while_locked": True}, "what was there goes on: keyboard usbhid, disk 2 usb-storage, sound card snd-usb-audio"), ({"keyboard_waits": True}, "nobody has logged in: a keyboard works, and a disk waits: keyboard -"),
    ({"forgets": True}, "it comes back at its port while the screen is locked, and works: disk 1 -"), ({"never": True}, "once the screen is unlocked everything works: disk 2 -"),
    ({"no_way_back": True}, "the help's way to switch it off lets it in at once: sound card -"), ({"stays_shut": True}, "it dies once more, and the screen is unlocked: the sound card is let in: sound card -"),
    ({"gives_up": True}, "with the screen locked the sound card waits through all of it: sound card snd-usb-audio"),
    ({"crash_opens": True}, "and the sound card still waits: sound card snd-usb-audio"), ({"silent": True}, "and udev heard of it once more"), ({"read": True}, "the kernel has read nothing from the second disk: 1"), ({"falls": True}, "the service did not have to be started again until now"),
    ({"no_lock": True}, "and its screen is locked: Class=user LockedHint=no"), ({"swapped": True}, "a disk that was changed for another waits: keyboard usbhid, disk 1 usb-storage, sound card snd-usb-audio, changed disk 2 usb-storage"),
    ({"own_at_once": True}, "the keyboard has the plain driver, not the one for its model: cherry"), ({"plain_for_ever": True}, "and the keyboard has the driver for its model: hid-generic"),
    ({"taken": True}, "the keyboard has the plain driver, not the one for its model: "), ({"no_rule": True}, "although a rule of udev's took it away from that driver: 0"),
    ({"no_reader": True}, "a program can use the card reader, which lost its power too: no program"), ({"phone_at_once": True}, "its program cannot take it: phone usbfs"),
    ({"phone_lost": 2}, "once the screen is unlocked it has it: phone -"), ({"phone_lost": 3}, "once the screen is unlocked it has it: phone -"),
], ids=["healthy", "works at the login screen", "waits always", "works while locked", "no keyboard", "a known disk waits", "never let in", "no way back", "nobody lets in after a failure", "many crashes let in", "a crash lets in", "udev hears nothing", "read all the same", "the service falls over",
        "no lock screen for the sleep", "a changed disk works", "the keyboard's own driver at once", "the plain driver forever", "a rule takes the keyboard away", "the rule did not run", "the reader waits", "a phone that works while locked", "a phone that came back stays dead", "a new phone stays dead"])
def test_the_case_of_the_usb_devices_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Usb(v, **change)
    ec.a_usb_device_waits_until_the_pc_is_unlocked(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed
    assert not list(tmp_path.glob("edge-*"))


class Slots:
    """A PC with slots of PCI Express that take devices while it runs (KI-321)."""
    IDS = {"0x1b36:0x0010": ("SSD", "nvme"), "0x8086:0x10d3": ("networkcard", "e1000e"), "0x1b36:0x000d": ("USBcontroller", "xhci_hcd"), "0x8086:0x10c9": ("secondcard", "igb")}

    def __init__(self, v, **change):
        self.v, self.login, self.locked, self.there, self.known, self.masked = v, False, False, {}, set(), False
        self.open_too = self.no_dock = self.forgets = self.never = self.no_keys = self.lost = self.falls = self.no_way_back = self.in_the_sleep = False
        self.__dict__.update(change)
        v.qmp = self.qmp

    def restarted(self):
        pass

    def qmp(self, command, **a):
        if command == "device_del":
            return self.there.pop(a["id"], None)
        if command == "device_add" and a["driver"] != "usb-kbd":
            assert a["id"] not in self.there and a["bus"] not in [port for port, _ in self.there.values()], "the slot is taken"
            own = next(driver for name, driver in self.IDS.values() if name == a["id"])
            free = self.open_too or not self.locked or a["id"] in self.known and not self.forgets or a["id"] == "USBcontroller" and not self.no_dock or a["id"] == "secondcard" and self.in_the_sleep
            self.there[a["id"]] = [a["bus"], own if free else "-"]
        return None

    def lets_in(self):
        for name, d in self.there.items():
            d[1] = next(driver for n, driver in self.IDS.values() if n == name)

    def ssh(self, command):
        if "90-lab.conf" in command:
            self.login = True
        if "exec systemctl suspend" in command:
            self.ssh("loginctl lock-sessions")
        if "loginctl lock-sessions" in command:
            self.locked, self.known = True, set(self.there)
        if "loginctl unlock-sessions" in command:
            self.locked = False
            self.lets_in() if not self.never else None
        if "loginctl show-session" in command:
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass={'user' if self.login else 'greeter'}"
        if "mask --now" in command and "unmask" not in command and not self.no_way_back:
            self.lets_in()
        if ids := re.search(r"/device\) = (\S+) \]", command):
            return 0, self.there.get(self.IDS[ids[1]][0], ["", ""])[1]
        if "echo ${d##*/}" in command:
            return 0, "0000:00:02.0 virtio-pci\n0000:00:1f.2 " + ("-" if self.lost and self.locked else "ahci")
        if "QEMU USB Keyboard" in command:
            return 0, "-" if self.no_keys else "usbhid"
        if "/sys/class/net" in command:
            return 0, str(2 + (self.there.get("networkcard", ["", "-"])[1] != "-"))
        if "-p NRestarts" in command:
            return 0, f"NRestarts={int(self.falls)}\nActiveState=active"
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"open_too": True}, "a network card waits, a USB controller works, and what was there goes on: SSD nvme, network card e1000e"), ({"no_dock": True}, "what was there goes on: SSD nvme, network card -, USB controller -"),
    ({"no_keys": True}, "a keyboard at that controller works: ['-']"), ({"forgets": True}, "it comes back to its slot while the screen is locked, and works: SSD -"), ({"never": True}, "once the screen is unlocked everything works: SSD nvme, network card -"),
    ({"in_the_sleep": True}, "a card that was plugged in during the sleep waits: SSD nvme, network card e1000e, USB controller xhci_hcd, second card igb"), ({"lost": True}, "still has its driver: ['0000:00:1f.2 ahci']"),
    ({"falls": True}, "the service did not have to be started again"), ({"no_way_back": True}, "the help's way to switch it off lets it in at once: second card -"),
], ids=["healthy", "works while locked", "no controller of a dock", "no keyboard at it", "a known device waits", "never let in", "a sleep lets in", "a device of the PC loses its driver", "the service falls", "no way back"])
def test_the_case_of_the_pci_devices_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Slots(v, **change)
    ec.a_pci_device_waits_until_the_pc_is_unlocked(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed
    assert not list(tmp_path.glob("edge-*"))


class CardSlot:
    """A PC with a slot for SD cards (KI-322). "disk" is the size in MB that the kernel's disk has, if it made one."""

    def __init__(self, v, **change):
        self.v, self.login, self.locked, self.card, self.known, self.disk = v, False, False, "", set(), 0
        self.open_too = self.forgets = self.never = self.lost_in_sleep = self.no_mount = False
        self.__dict__.update(change)
        v.qmp = self.qmp

    def restarted(self):
        pass

    def makes_a_disk(self):
        self.disk = 64 * int(self.card[1]) if self.card else 0

    def qmp(self, command, **a):
        if command == "blockdev-remove-medium":
            assert self.card, "nothing is in the slot"
            self.card, self.disk = "", 0
        if command == "blockdev-insert-medium":
            assert not self.card, "the slot is taken"
            self.card = a["node-name"]
            if self.open_too or not self.locked or self.card in self.known and not self.forgets:
                self.makes_a_disk()

    def ssh(self, command):
        if "90-lab.conf" in command:
            self.login = True
        if "loginctl lock-sessions" in command:
            self.locked, self.known = True, {self.card}
        if "loginctl unlock-sessions" in command:
            self.locked = False
            self.makes_a_disk() if not self.never else None
        if "exec systemctl suspend" in command and self.lost_in_sleep:
            self.disk = 0
        if "loginctl show-session" in command:
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass={'user' if self.login else 'greeter'}"
        if "/sys/block/mmcblk*" in command:
            return 0, str(self.disk or "-" * bool(self.card))
        if label := re.search(r"-S LABEL=lab(one|two)", command):
            return 0, "/run/media/x ext4" if self.disk == {"one": 64, "two": 128}[label[1]] and not self.no_mount else ""
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"open_too": True}, "with the screen locked another card gets no disk: 128"), ({"forgets": True}, "the first card comes back, and works: -"), ({"never": True}, "once the screen is unlocked the other card works: -"),
    ({"lost_in_sleep": True}, "after a sleep the card is still there: -"), ({"no_mount": True}, "and it is mounted: no"),
], ids=["healthy", "works while locked", "a known card waits", "never let in", "a sleep loses it", "it is not mounted"])
def test_the_case_of_the_new_sd_card_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, ""))                   # and no mkfs.ext4
    v = Dry(tmp_path)
    v.disks = CardSlot(v, **change)
    ec.a_new_sd_card_waits_until_the_pc_is_unlocked(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed
    assert not list(tmp_path.glob("edge-*"))


class Remapper:
    """input-remapper's window and its helper of root (KI-110). `writes` and `tells`: the helper opens a file of root, or another account's pipe."""

    def __init__(self, **change):
        self.writes = self.tells = self.deaf = self.not_root = self.breaks = self.saves = self.others = self.another_line = self.names = self.waits = self.no_display = self.far = False
        self.behind, self.tried = "", 0
        self.__dict__.update(change)

    def ssh(self, command):
        if "xmodmap.json" in command:
            self.names = True
            return 0, f"xmodmap: {0 if self.no_display else 248}\nnames: 700"
        if "--symbol-names" in command:
            return 0, "KEY_A\nKEY_B" if self.others else "Error executing command as another user: Not authorized\n\nThis incident has been reported."
        if "49-tgos-ask-first.rules" in command:
            return 0, (REPO / "image/files/usr/share/polkit-1/rules.d/49-tgos-ask-first.rules").read_text()
        if "-u polkit.service" in command:
            return 0, f"Started\nlab: local={'false' if self.far else 'true'} /usr/bin/input-remapper-control --command start-reader-service{' --more' if self.another_line else ' -d'}\nlab: local=true /usr/bin/input-remapper-control --symbol-names"
        if "lab2" in command:
            assert "pkill -f input" not in command, "ends the shell that runs it, too"
        if link := re.search(r"ln -s (/\S+) ", command):
            self.behind, self.tried = link[1], self.tried + 1
            return 0, "Waiting for pipes to be created by the GUI" if self.waits else f'PermissionError: "/run/user/1000/input-remapper/reader-resultsw" is not a pipe of tgos ({self.tried})'
        if "get_pipe_paths" in command:
            return 0, "/run/user/1000/input-remapper"
        if "'groups'" in command:
            return 0, "" if self.deaf or self.breaks and self.tried else "received {'type': 'groups', 'message': '[{\"key\": \"QEMU QEMU USB Keyboard\"}]'}"
        if "ps -eo" in command:
            return 0, f"{'tgos' if self.not_root else 'root'} /usr/bin/python3 /usr/bin/input-remapper-reader-service"
        if "sudo cat /etc/lab-file" in command:
            return 0, "[1798021395, {\"type\": \"status\"}]" if self.writes or self.saves and self.names else "a file that only root may change"
        if "/run/lab-heard" in command and "exec 3" not in command:
            return 0, "[1798021395, {\"type\": \"status\"}]" if self.tells else ""
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"deaf": True}, "the window gets the list of keyboards"), ({"not_root": True}, "the helper runs as root"), ({"writes": True}, "finds a file of root there"), ({"tells": True}, "another account's pipe"), ({"waits": True}, "says so"),
    ({"breaks": True}, "afterward the window works again"), ({"saves": True}, "where they are saved"), ({"no_display": True}, "root can ask `xmodmap`"), ({"others": True}, "no other command"),
    ({"another_line": True}, "TGOS's rule lets"), ({"far": True}, "TGOS's rule lets"),
], ids=["healthy", "no list", "not root", "writes to the file", "writes to the other pipe", "looks at nothing", "does not come back", "saves the names", "no names", "other commands", "another command line", "not at the screen"])
def test_the_case_of_input_remappers_helper_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Remapper(**change)
    ec.input_remappers_window_and_its_helper_of_root(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed


class OlderUpdate:
    """A PC whose updates go to an older version (KI-350): "asks" is whether TGOS leaves it out before the update, "removes" and "leaves" what it does when the update, or a person, has loaded it."""

    def __init__(self, v, asks=True, removes=True, says=True, tells=True, leaves=True, forgets=True, runs=True):
        self.runs = runs
        self.v, self.asks, self.removes, self.says, self.tells, self.leaves, self.forgets, self.by_hand, self.asking = v, asks, removes, says, tells, leaves, forgets, False, asks

    def ssh(self, command):
        v = self.v
        if "UnsetEnvironment=UUPD_" in command:
            self.asking = False
        elif "rm /run/systemd/system/uupd.service.d" in command:
            self.asking = self.asks
        if "bootc upgrade" in command:
            self.by_hand = True
        elif "start uupd.service" in command and self.by_hand and not self.runs:
            return 0, "Job for uupd.service failed because the control process exited with error code.\nexit 1"
        elif "start uupd.service" in command and v.now == "good" and v.served == "older":
            v.next = "older" if self.by_hand and self.leaves or not self.by_hand and not self.asking and not self.removes else "good"
            return 0, "exit 0"
        elif "start uupd.service" in command and v.now == "older" and self.by_hand:
            return 0, "exit 0"
        if "the update loaded version" in command:
            if self.asking:
                return 0, "ghcr.io/x names version 0.1.9 now, which is older than the running version, 0.1.10. It was not loaded: an older version"
            return 0, "the update loaded version 0.1.9, which is older than the running version, 0.1.10. It was removed again; an older version" if self.removes else ""
        if "tgos-updates status" in command:
            return 0, "Versions that updates skip:\n  - 0.1.9 (0123456789ab), older than 0.1.10, which ran here" if self.says else "Versions that updates skip: none."
        if "/run/tgos/update-notice.json" in command:
            return 0, "older_offered 0.1.9 0.1.10" if self.tells else "none 0.1.10"
        if command.endswith("/var/lib/tgos/failed-updates.json"):                       # as the program writes it: an offered version stands apart (D-377)
            words, held = shlex.split(command), {"entries": [], "offered": [] if self.forgets else [{"by": "older"}]}
            return 0, subprocess.run(words[1:-1], input=json.dumps(held), capture_output=True, text=True, check=True).stdout.strip()
        return None


class PickedOnce:
    """The boot menu of a PC as ostree keeps it, with each version's own settings (KI-490). An update gets those of the version that runs, and what neither runs nor starts next leaves the menu.
    WRONG: what TGOS or the PC does not do."""

    def __init__(self, v, monkeypatch, wrong=""):
        self.v, self.wrong, self.home, self.ran, self.said = v, wrong, True, False, ""
        self.menu, self.loaded, self.runs, self.pinned = [["older", ("no account", "no network", "0ld0ld0ld0ld")]], None, 0, None
        monkeypatch.setattr(v, "restart", self.restart)
        monkeypatch.setattr(v, "until_login", self.until_login)

    def restart(self, at=0):
        if self.loaded:
            self.menu, self.loaded = [self.loaded, (now := self.menu[self.runs]), *(e for e in self.menu if e is self.pinned and e is not now)], None
        self.runs, self.home = at, at == 0
        self.v.now = self.menu[at][0]

    def until_login(self, choose_at=None, down=1, **kw):
        self.restart(0 if self.wrong == "the menu is not used" else min(down, len(self.menu) + bool(self.loaded) - 1))
        if self.wrong == "the third line goes first" and down == 2:
            self.menu.insert(0, self.menu.pop())
            self.runs, self.home = 0, True
        return [("second", "third")[down - 1] + " entry chosen", "login"]

    def update(self):
        name, (first, *_), now = self.v.served, self.menu, self.menu[self.runs]
        waits = not self.home and self.wrong != "every update" and not (self.wrong == "a newer one" and name != first[0])
        self.said = "no update was looked for: version" if waits else ""
        if not waits and name != now[0]:
            self.loaded = [name, now[1]]

    def ssh(self, command):
        now = self.menu[self.runs]
        if command == "rpm-ostree status --json":
            entries = [(self.loaded, False, True)] * bool(self.loaded) + [(e, n == self.runs, False) for n, e in enumerate(self.menu)]
            return 0, json.dumps({"deployments": [{"version": "45-tgos.0.1.9", "container-image-reference-digest": IMAGES[e[0]], "booted": b, "staged": s} for e, b, s in entries]})
        if "start uupd.service" in command:
            self.update()
            return 0, "exit 0"
        if "chpasswd" in command:
            now[1] = ("1001", "network", "0ld0ld0ld0ld" if self.wrong == "the password does not change" else "4e34e34e34e3")
            return 0, ""
        if "id -u lab-anna" in command:
            return 0, "\n".join(now[1])
        if "ostree admin pin 1" in command:
            self.pinned = self.menu[1]
        if "rpm-ostree install" in command:
            self.loaded = [*now]
        if "rpm -q --qf" in command:
            return 0, "cowsay"
        if "btime" in command:
            return 0, {"not made up for": "0\n0\nnot by the timer\nsooner\nit still waits", "too soon": "0\n1\nnot by the timer\nsooner\nnothing waits"}.get(self.wrong, "0\n1\nnot by the timer\nafter a quarter of an hour\nnothing waits")
        if command == "sudo grub2-editenv - list | sort":
            return 0, {"the count is gone": "boot_success=1\ntgos_counted=sha256:1", "the third line is counted": "boot_counter=4\nboot_success=0\ngreenboot_next_deployment_id=sha256:3\ntgos_counted=running:sha256:3",
                       "nothing was set aside": "boot_counter=4\nboot_success=0\nfallback=1\ngreenboot_next_deployment_id=sha256:1\ntgos_counted=sha256:1"}.get(
                self.wrong, "boot_counter=4\nboot_success=0\nfallback=1\ngreenboot_next_deployment_id=sha256:1\ntgos_counted=sha256:1\ntgos_picked=4,1,sha256:1")
        if "grep -c '^tgos_picked='" in command:
            return 0, "1" if self.wrong == "it stays set aside" else "0"
        if "touch -d '2 days ago'" in command and self.wrong != "the timer":
            self.update()
            self.ran = True
        if "Finished uupd.service" in command:
            return 0, "0\ninactive\n1" if self.ran else "0\nactivating\n0"
        if "tomorrow 04:00" in command:                                           # Persistent=true: the time of the last run is on the disk, for every version
            return 0, "1766800000\n" + {"at once": "1766800300"}.get(self.wrong, "1766876700") + "\n1766876400\n1766790000\nactive\n" + ("1" if self.wrong == "it runs" else "0")
        if "status --json" in command:
            return 0, json.dumps({"trouble": "Updates wait for a restart, because an update from this version would lose something. Restart the PC: after seven days ..." if self.said and self.wrong != "the page" else ""})
        if "tgos-updates back" in command and self.wrong != "back":
            self.menu, self.runs, self.home = [now, *(e for e in self.menu if e is not now)], 0, True
        return None


@pytest.mark.parametrize("wrong, says", [("", ()), ("every update", ("the update \"good\" is not loaded", "says why", "found nothing newer", "the update \"kernel\" is not loaded", "a newer version out", "had to wait")),
                                         ("a newer one", ("the update \"kernel\" is not loaded", "had to wait")), ("the page", ("says why",)), ("back", ("the update \"clash\" is loaded", "came at once")),
                                         ("the menu is not used", ("for this one start",)), ("the password does not change", ("a new password",))])
def test_the_case_of_the_older_version_once_sees_what_is_wrong(wrong, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = PickedOnce(v, monkeypatch, wrong)
    ec.the_older_version_once_and_the_daily_update(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert bool(failed) == bool(says) and all(any(s in line for line in failed) for s in says), failed


@pytest.mark.parametrize("wrong, says", [("", ()), ("the third line goes first", ("for this one start", "the update \"kernel\" is not loaded", "which had never run", "the network are there")),
                                         ("every update", ("the update \"kernel\" is not loaded", "says why", "the network are there")), ("not made up for", ("is made up for",)), ("too soon", ("is made up for",)),
                                         ("the count is gone", ("GRUB counts",)), ("the third line is counted", ("GRUB counts",)), ("nothing was set aside", ("GRUB counts",)),
                                         ("it stays set aside", ("nothing is set aside anymore",)), ("the menu is not used", ("for this one start",))])
def test_the_case_of_the_third_line_sees_what_is_wrong(wrong, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = PickedOnce(v, monkeypatch, wrong)
    ec.the_older_version_from_the_third_line(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert bool(failed) == bool(says) and all(any(s in line for line in failed) for s in says), failed


@pytest.mark.parametrize("wrong, says", [("", ()), ("the timer", ("has run by its timer",)), ("at once", ("due at 4 a.m.",)), ("it runs", ("none has run",)), ("the menu is not used", ("for this one start",))])
def test_the_case_of_the_guides_advice_sees_what_is_wrong(wrong, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = PickedOnce(v, monkeypatch, wrong)
    ec.the_older_version_once_after_the_days_update(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert bool(failed) == bool(says) and all(any(s in line for line in failed) for s in says), failed


@pytest.mark.parametrize("change, says", [({}, ()), ({"asks": False}, ("TGOS asked first",)), ({"removes": False}, ('the update "older" is not loaded', "TGOS removed it")),
                                          ({"asks": False, "removes": False}, ('the update "older" is not loaded', "TGOS asked first", "the next start", "TGOS removed it", "as it would by itself", 'the update "older" is loaded')), ({"says": False}, ("says why",)), ({"tells": False}, ("is told at the login",)),
                                          ({"leaves": False}, ('the update "older" is loaded', "loaded by hand")), ({"forgets": False}, ("on the list no more",)),
                                          ({"runs": False}, ("the daily update ran to its end",))],
                         ids=["healthy", "does not ask", "does not remove", "as before", "status", "no notice", "takes it from the person", "stays on the list", "the last update never ran"])
def test_the_case_of_an_older_version_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = OlderUpdate(v, **change)
    ec.an_older_version_does_not_come_by_itself(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert len(failed) == len(says) and all(any(s in line for line in failed) for s in says), failed


class Homebrew:
    """A PC with Homebrew's folder (KI-324). "lets" holds who else runs `brew` out of it, and when."""

    def __init__(self, v, *lets, no_brew=False, sudo=False, silent=False, as_before=False, by_root=False):
        self.v, self.lets, self.no_brew, self.sudo, self.silent, self.as_before, self.by_root, self.starts = v, lets, no_brew, sudo, silent, as_before, by_root, 0

    def restarted(self):
        self.starts += 1

    def ssh(self, command):
        if "brew --version" in command:
            return 0, "" if self.no_brew else "Welcome\n/home/linuxbrew/.linuxbrew/bin/brew\nHomebrew 7.0.21"
        if command in ("id -u", "id -u lab2"):
            return 0, "1001" if "lab2" in command else "1000"
        if "uupd config-dump" in command:
            return 0, "\n\nfalse\nuupd: updated\n1000 /usr/bin/pkexec" if self.as_before else "tgos-homebrew-update.service\ntgos-homebrew-update.service\ntrue\nuupd: updated"
        if "start tgos-homebrew-update.service" in command:
            return 0, f"\n{0 if self.by_root else 1000} /usr/bin/bash /usr/libexec/tgos/tgos-homebrew-update"
        if "sudo lab-of-homebrew" in command:
            return 0, "0 sudo lab-of-homebrew" if self.sudo else "sudo: lab-of-homebrew: command not found"
        if "cat /run/lab-who" in command:
            assert ("truncate" in command) == (self.starts == 0), "a new start empties it, and what is in it then counts"
            when = "sudo" if "sudo -i " in command else "lab2" if "-iu lab2" in command else "own" if "bash -lic" in command else "desktop"
            return 0, "\n".join([""] + ([] if self.silent else ["1000 bash -c"]) + [f"{n} sh /usr/share/plasmalogin/scripts/wayland-session" for w, n in self.lets if w == when])
        return None


@pytest.mark.parametrize("lets, change, says", [
    ((), {}, None), ((), {"no_brew": True}, "its owner has Homebrew"), ((), {"silent": True}, "is seen to run"), ((("sudo", 0),), {}, "a shell of root"), ((), {"sudo": True}, "`sudo` does not look"),
    ((), {"as_before": True}, "the update of the system"), ((), {"by_root": True}, "which works as the owner"), ((("lab2", 1001),), {}, "one of another account"), ((("desktop", 1001),), {}, "ran nothing out of the folder"),
], ids=["healthy", "no Homebrew", "the stand-in says nothing", "root", "sudo", "uupd does it", "as root", "a second account", "the second one's desktop"])
def test_the_case_of_homebrews_folder_sees_what_is_wrong(lets, change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Homebrew(v, *lets, **change)
    ec.homebrews_folder_is_run_only_for_its_owner(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else len(failed) == 1 and says in failed[0], failed


class VirtualDisplay:
    """A PC that gives a stream a display of its own (KI-347)."""

    def __init__(self, **change):
        self.on = False
        self.no_display = self.both = self.reached = self.stays = self.not_told = self.dead = self.deaf = self.not_alone = False
        self.__dict__.update(change)

    def restarted(self):
        pass

    def ssh(self, command):
        if "loginctl show-session" in command:
            return 0, "LockedHint=no\nClass=user"
        if "kscreen-doctor" in command:
            return 0, "\n".join([f"Virtual-1 {'true' if self.both or not self.on else 'false'}"] + ["Virtual-sunshine-vmon null"] * (self.on and not self.no_display))
        if "sunshine-start-vmon" in command:
            self.on = True
        if "sunshine-stop-vmon" in command:
            self.on = self.stays
        if "output_name" in command:
            return 0, "1" if self.not_told else f"{int(not self.dead)}\noutput_name = Virtual-sunshine-vmon"
        if "/ns/net" in command:
            return 0, ("" if self.not_alone else "alone\n") + ("0" if self.deaf or self.dead else "2")
        if "/dev/tcp/" in command:
            return 0, "at 10.0.2.15\nRFBLISTEN 0 32 0.0.0.0:5905 0.0.0.0:*" if self.reached else "at 10.0.2.15\nbash: connect: Connection refused"
        if "pgrep -c -x krfb-virtualmon" in command:
            return 0, str(int(self.on))
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"no_display": True}, "the stream has a display of its own"), ({"both": True}, "the stream has a display of its own"), ({"not_told": True}, "Sunshine is told"), ({"dead": True}, "the program runs"), ({"deaf": True}, "it listens in a network of its own: ['alone', '0']"),
    ({"not_alone": True}, "it listens in a network of its own: ['2']"), ({"reached": True}, "nobody can reach it over the network: at 10"),
    ({"stays": True}, "the stream ends"),
], ids=["healthy", "no display", "the others stay on", "Sunshine is not told", "it has died", "it does not listen", "the PC's network", "on the network", "it does not end"])
def test_the_case_of_the_virtual_display_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = VirtualDisplay(**change)
    ec.a_virtual_display_is_not_on_the_network(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed


class SteamCard:
    """A PC with one SD card that is formatted, taken out and put in again, and what the base's program makes on it (KI-345)."""

    def __init__(self, v, **change):
        self.v, self.login, self.inside, self.fs, self.on, self.made, self.game, self.option, self.joined, self.prefix = v, False, False, "", False, False, False, False, False, False
        self.no_btrfs = self.no_mount = self.no_folders = self.of_root = self.read_only = self.lost = self.no_join = self.stays = self.folder_stays = self.refused = False
        self.__dict__.update(change)
        v.qmp = self.qmp

    def restarted(self):
        pass

    def qmp(self, command, **a):
        assert self.inside == (command == "blockdev-remove-medium") and a["id"] == "card"
        self.inside = not self.inside
        self.on = self.inside and bool(self.fs) and not self.no_mount
        self.made = self.made or self.on and self.fs == "btrfs" and not self.no_folders
        self.joined = self.on and self.fs == "vfat" and self.option and not self.no_join or self.joined and self.stays

    def ssh(self, command):
        if "90-lab.conf" in command:
            self.login = True
        if "umount /dev/mmcblk0" in command:
            self.on = False
        if "mkfs.btrfs" in command:
            assert self.inside and not self.on
            self.fs = "" if self.no_btrfs else "btrfs"
            return 0, self.fs
        if "mkfs.vfat" in command:
            assert self.inside and not self.on and "BIND_MOUNT" in command
            self.fs, self.option = "vfat", True
        if "loginctl show-session" in command:
            return 0, f"LockedHint=no\nClass={'user' if self.login else 'greeter'}"
        if "findmnt -nro TARGET -S LABEL=LABFAT" in command and "$at" not in command:
            return 0, "/run/media/tgos/LABFAT" if self.folder_stays else ""
        if label := re.search(r"-S LABEL=(\w+)", command):
            return 0, "/run/media/tgos/" + label[1] if self.on and {"labbtrfs": "btrfs", "LABFAT": "vfat"}[label[1]] == self.fs else ""
        if "stat -c '%n %i %u'" in command:
            who = 0 if self.of_root else 1000
            return 0, f"steamapps/downloading 256 {who}\nsteamapps/temp 256 {who}\nsteamapps {who}\n2" if self.made else "0"
        if "echo game" in command:
            self.game = self.made and not self.read_only
            return 0, "written" if self.game else "Permission denied"
        if "downloading/half" in command:
            return 0, "game" if self.game and not self.lost else ""
        if "echo prefix" in command:
            self.prefix = True
            return 0, "prefix\n1000" if self.joined else "1000"
        if "steamos-automount.sh remove ${part" in command:
            self.joined = self.joined and self.stays
            return 0, f"{int(self.joined)}\nvfat\nprefix"
        if "grep -E" in command and "folders on" in command:
            return 0, "Steam's folders on /run/media/tgos/labbtrfs: no" if self.refused else ""
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"no_btrfs": True}, "an empty card is given btrfs"), ({"no_mount": True}, "it is put in again, and is mounted: no"), ({"no_folders": True}, "Steam's two folders are subvolumes"), ({"of_root": True}, "Steam's two folders are subvolumes"),
    ({"read_only": True}, "the person writes there: Permission denied"), ({"lost": True}, "what lay there is still there"), ({"no_join": True}, "Proton's folder in the home shows up"), ({"stays": True}, "Proton's folder is taken off it"), ({"folder_stays": True}, "the card is pulled out, and its folder goes: /run"),
    ({"refused": True}, "the program refused nothing and did not fail: Steam's folders on"),
], ids=["healthy", "no btrfs", "not mounted", "no folders", "folders of root", "read-only", "lost", "no Proton folder", "a mount stays", "its folder stays", "refused"])
def test_the_case_of_steams_folders_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = SteamCard(v, **change)
    ec.steams_folders_are_made_on_an_sd_card(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed
    assert not list(tmp_path.glob("edge-*"))


class QuickCard:
    """A PC whose script for SD cards skips a card that comes while the script for the last one still runs."""

    def __init__(self, v, **change):
        self.v, self.login, self.inside, self.on, self.skipped, self.goes = v, False, False, False, 0, 0
        self.slow = self.silent = self.always = self.late = False
        self.starts, self.first = 0, None
        self.__dict__.update(change)
        v.qmp = self.qmp

    def restarted(self):
        self.goes, self.starts = 0, self.starts + 1

    def qmp(self, command, **a):
        assert self.inside == (command == "blockdev-remove-medium") and a["id"] == "card"
        self.inside = not self.inside
        self.first = self.starts if self.first is None else self.first
        if self.inside:
            self.on = not (self.always or self.goes and self.slow or self.late and self.starts > self.first)
            self.skipped += not self.on and not self.silent
        else:
            assert not self.on
            self.goes += 1

    def ssh(self, command):
        if "90-lab.conf" in command:
            self.login = True
        if "umount /dev/mmcblk0" in command:
            self.on = False
        if "sleep 2" in command or command == ec.CARD_SCRIPT_ENDS:
            self.goes = 0
        if "loginctl show-session" in command:
            return 0, f"LockedHint=no\nClass={'user' if self.login else 'greeter'}"
        if "LABEL=labback" in command:
            return 0, "/run/media/tgos/labback\n1" if self.on else ""
        if "Failed to obtain lock" in command:
            return 0, str(self.skipped)
        return None


@pytest.mark.parametrize("change, says", [({}, None), ({"slow": True}, None), ({"slow": True, "silent": True}, "without a reason: 2"), ({"always": True}, "it opened in 0 of 3 rounds"),
                                          ({"late": True, "silent": True}, "after each login open within a minute each; seconds until then: [None, None, None, None, None]")], ids=["healthy", "the lock", "no reason", "never", "after a login"])
def test_the_case_of_a_card_that_comes_back_at_once(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = QuickCard(v, **change)
    v.rounds = 3
    ec.a_card_that_comes_back_at_once(v)
    v.r.file.flush()
    text = (tmp_path / "case.txt").read_text()
    failed = [line for line in text.splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed
    assert change != {"slow": True} or "the card opened in 1 of 3 rounds, and in 2 the base's script skipped it" in text
    assert not list(tmp_path.glob("edge-*"))


class NewKeyboard:
    """A PC that names a keyboard which came while it was locked (KI-349)."""

    def __init__(self, v, **change):
        self.v, self.locked, self.here, self.seen, self.said = v, False, {"HOUSE"}, {"HOUSE"}, 0
        self.silent = self.at_once = self.always = self.twice = self.by_port = self.mouse = self.file = self.gone = False
        self.__dict__.update(change)
        v.qmp = self.qmp

    def restarted(self):
        self.said += self.always

    def qmp(self, what, **more):
        if what == "device_add" and more["driver"] == "usb-kbd":
            self.here.add(more["serial"] + ("2" if self.by_port and more["serial"] == "HOUSE" else ""))
            self.said += self.at_once
        elif what == "device_del":
            self.here.discard("HOUSE")

    def ssh(self, command):
        if "loginctl lock-sessions" in command:
            self.locked = True
        elif "loginctl unlock-sessions" in command:
            self.locked = False
            self.said += 0 if self.silent or self.at_once else (1 + self.twice) * len(self.here - self.seen)
            self.seen |= self.here
        elif "loginctl show-session" in command:
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass=user"
        elif "It calls itself" in command:
            return 0, "\n".join(['It calls itself "QEMU USB Keyboard"' + ', and there is "QEMU USB Mouse"' * self.mouse + "."] * self.said)
        elif "/run/tgos-devices/keyboards" in command:
            return 0, "QEMU USB Keyboard" if self.file else "cat: /run/tgos-devices/keyboards: No such file or directory"
        elif "grep -lx HOUSE" in command:
            return 0, "" if self.gone else "1-2"
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"silent": True}, "after the unlocking a message names the new keyboard, once"), ({"at_once": True}, "nothing is said while the screen is locked"),
    ({"always": True}, "nothing is said about the keyboard that is there from the start"), ({"twice": True}, "after the unlocking a message names the new keyboard, once"), ({"by_port": True}, "the keyboard of the PC comes back at another port"),
    ({"mouse": True}, "after the unlocking a message names the new keyboard, once"), ({"file": True}, "nothing is said about the keyboard that is there from the start"), ({"gone": True}, "the keyboard of the PC comes back at another port ()"),
], ids=["healthy", "it says nothing", "it says it too early", "it names every keyboard", "it says it twice", "it goes by the port", "it names the mouse too", "it named one at the login", "the keyboard does not come back"])
def test_the_case_of_the_new_keyboard_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = NewKeyboard(v, **change)
    ec.a_keyboard_at_a_locked_pc_is_named_after_the_unlocking(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed


class UsbReader:
    """A PC with a card reader at USB (KI-323). "seen" is the size in MB that the kernel knows, and "mounted" the card whose folder is there."""

    def __init__(self, v, **change):
        self.v, self.login, self.locked, self.card, self.tray, self.seen, self.reads, self.mounted, self.files = v, False, False, "", False, 0, 0, "", 0
        self.disc_forgotten = self.asks_a_drive = self.asks = self.sleeps = self.never = self.no_mount = self.only_reads = self.folder_stays = self.writes = self.asks_an_empty_one = False
        self.__dict__.update(change)
        v.qmp = self.qmp

    def restarted(self):
        pass

    def looks(self):
        size = 64 * int(self.card[1]) if self.card and not self.tray else 0
        self.reads += size not in (0, self.seen)
        self.seen = size
        if not size and not self.folder_stays:
            self.mounted = ""

    def qmp(self, command, **a):
        assert a["id"] == "reader"
        if command == "blockdev-open-tray":
            self.tray = True
        else:
            assert self.tray, "the tray is closed"
        if command == "blockdev-remove-medium":
            self.card = ""
        if command == "blockdev-insert-medium":
            assert not self.card, "a card is in it"
            self.card = a["node-name"]
            if self.locked and self.writes:
                (self.v.dir / "edge-labtwo.raw").write_bytes(b"x")
        if command == "blockdev-close-tray":
            self.tray = False
        if self.asks or not self.locked or self.seen and not self.sleeps or self.asks_an_empty_one and not self.mounted and self.card == "c1":
            self.looks()
        elif self.only_reads:
            self.reads += 1

    def ssh(self, command):
        if "90-lab.conf" in command:
            self.login = True
        if "loginctl lock-sessions" in command:
            self.locked = True
        if "loginctl unlock-sessions" in command:
            self.locked = False
            self.looks() if not self.never else None
        if "loginctl show-session" in command:
            return 0, f"LockedHint={'yes' if self.locked else 'no'}\nClass={'user' if self.login else 'greeter'}"
        if "/sys/block/sd*" in command:
            return 0, f"{self.seen} MB, {self.reads} reads"
        if "/sys/block/sr*" in command:
            return 0, "1999:0 1999:1" if self.locked and self.asks_a_drive else "-1:0 1999:1" if self.locked and not self.disc_forgotten else "-1:0 -1:1"
        if label := re.search(r"udisksctl mount -b /dev/disk/by-label/lab(one|two)", command):
            self.mounted = {64: "c1", 128: "c2"}.get(self.seen, "") if not self.no_mount else ""
            return 0, f"Mounted /dev/sdb at /run/media/root/lab{label[1]}" if self.mounted == {"one": "c1", "two": "c2"}[label[1]] else "Error"
        if "labone/after" in command:
            return 0, str(16 << 20) if self.mounted == "c1" else ""
        if "ls -A /run/media/root/labtwo" in command:
            return 0, "lost+found "
        if "sudo umount" in command:
            self.mounted = ""
        if "findmnt -nro TARGET /run/media/root/labone" in command:
            return 0, "/run/media/root/labone" if self.mounted == "c1" else ""
        return None


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"asks": True}, "with the screen locked the kernel reads nothing of another card: 128 MB, 2 reads, before 0 MB, 1 reads"), ({"only_reads": True}, "the kernel reads nothing of another card: 0 MB"),
    ({"sleeps": True}, "it is taken out, and the kernel knows it: 64 MB"), ({"folder_stays": True}, "its folder is gone: /run/media/root/labone"), ({"writes": True}, "nothing was written to it"),
    ({"never": True}, "once the screen is unlocked the kernel sees it: 0 MB"), ({"no_mount": True}, "and it can be mounted: Error"), ({"disc_forgotten": True}, "is asked every two seconds, and the empty one not: -1:0 -1:1"), ({"asks_a_drive": True}, "is asked every two seconds, and the empty one not: 1999:0 1999:1"), ({"asks_an_empty_one": True}, "the screen was locked with an empty reader: the kernel reads nothing of a new card: 64 MB"),
], ids=["healthy", "asked while locked", "read while locked", "the card in use is not asked for", "the folder stays", "something writes to it", "never asked again", "it is not mounted", "a disc is not asked for", "an empty DVD drive is asked", "an empty one is asked"])
def test_the_case_of_the_usb_card_reader_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, ""))                   # and no mkfs.ext4
    v = Dry(tmp_path)
    v.disks = UsbReader(v, **change)
    ec.a_card_in_a_usb_reader_waits_until_the_pc_is_unlocked(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else failed and says in failed[0], failed
    assert not list(tmp_path.glob("edge-*"))


class Secret:
    """A second, encrypted disk that the start opens: with the passphrase, or with a key of the TPM and its PIN (KI-135, KI-316)."""

    def __init__(self, v, **change):
        self.v, self.asks, self.here, self.sealed, self.own, self.wrong, self.sb, self.typed, self.start_no, self.words = v, False, False, None, False, 0, "on", "", 1, ""
        self.open = True                                                          # what is on now has started
        # what may be wrong
        self.keyboard = self.counts = self.pin_kept = self.bound = self.goes = True
        self.builds = self.any_pin = self.bazzites = self.refuses = self.by_line = self.deaf = self.busy = False
        self.enrols, self.takes, self.old_stays, self.pin_stays = True, True, True, True        # of a new passphrase that the PIN vouches for
        self.takes_another, self.last = True, ""      # a disk that the command names gets the passphrase too; the last word that was typed where the start asks for the passphrase
        self.behind_var, self.formatted = True, False
        self.passphrases = {"1357924680"}
        self.__dict__.update(change)
        (v.dir / "run").mkdir(exist_ok=True)
        self.socket = socket.socket(socket.AF_UNIX)
        self.socket.bind(str(v.dir / "run/serial.sock"))
        self.socket.listen()

    def begins(self):
        self.start_no, self.typed = self.start_no + 1, ""
        chip = self.sealed if self.sb == "on" or not self.bound or self.sealed == "pin" else None
        chip = None if self.by_line and "lab.changed" in self.words else chip
        chip = None if ec.WITHOUT_THE_CHIP in self.words and not self.deaf else chip
        self.open = not self.asks or chip == "without"
        self.says("Starting...")
        if not self.open:
            self.says("Please enter LUKS2 token PIN:" if chip == "pin" else "Please enter passphrase for disk labsecret:")

    def says(self, line):
        self.question = line
        with (self.v.dir / "logs/serial.log").open("a") as f:
            f.write(line + "\n")

    def restarted(self):
        self.begins()

    def started(self, sb):
        self.sb = sb
        self.begins()

    def key(self, name):
        if self.keyboard:
            self.line(self.typed) if name == "ret" else setattr(self, "typed", self.typed + name)

    def line(self, answer):
        self.typed = ""
        if self.open:
            return
        if "PIN" in self.question:
            right = self.any_pin or answer == "246810"
            self.wrong += self.counts and not right
            self.open = right and (self.sb == "on" or not self.bound)
            if right and not self.open:
                self.says("Please enter passphrase for disk labsecret:")
        else:
            self.last, self.open = answer, answer in self.passphrases

    def ssh(self, command):
        self.socket.setblocking(False)
        try:
            self.line(self.socket.accept()[0].recv(100).decode().rstrip("\r"))
        except BlockingIOError:
            pass
        if command == ec.BOOT_ID:
            return (0, f"start-{self.start_no}") if self.open else (255, "")
        if command == "sudo systemctl reboot":
            self.begins()
        elif "cryptsetup luksFormat" in command:
            return 0, "0a1b2c3d-1111-2222-3333-444455556666"
        elif "kargs --append=rd.luks.uuid=luks-0a1b2c3d-1111-2222-3333-444455556666" in command:
            self.asks = True
        elif word := re.search(r"sudo rpm-ostree kargs --(append|delete)=(\S+)", command):
            assert "ransaction in progress" in command, "waits while rpm-ostree has other work"
            if not (self.busy and "lab.changed" in word[2]):
                self.words = word[2] if word[1] == "append" else ""
        elif command == "cat /proc/cmdline":
            return 0, "quiet " + self.words
        elif command.startswith("lsblk -nro TYPE"):
            return 0, "disk\ncrypt" if self.asks and self.open else "disk"
        elif command.startswith("head -1 /usr/libexec/luks-enable-tpm2-autounlock"):
            return 0, "#!/usr/bin/bash" if self.bazzites else "#!/usr/bin/python3 -I"
        elif "/usr/libexec/luks-enable-tpm2-autounlock 2>&1" in command:
            answers = re.match("printf '?(.*?)'? \\|", command)[1].split("\\n")
            assert answers in (["y", ""], ["yy"]) if self.bazzites else answers in (["", ""], ["", "n", "WITHOUT PIN", ""])
            self.sealed = "without" if "WITHOUT PIN" in answers or self.bazzites or not self.pin_kept else "pin"
            self.own = self.builds
            return 0, "Nothing more was done\nended 1" if self.refuses else "Done.\nended 0"
        elif "/usr/libexec/luks-disable-tpm2-autounlock 2>&1" in command:
            self.sealed = None if self.goes else self.sealed
            return 0, "Done.\nended 0"
        elif "(.keyslots | length)" in command:
            return 0, f"[{len(self.passphrases) + bool(self.sealed)},[{'true' if self.sealed == 'pin' else 'false'}]]"
        elif '"tpm2-pin"' in command:
            return 0, "[true]\n" if self.sealed == "pin" else "[false]\n"
        elif command == "readlink -f /dev/disk/by-id/virtio-labsecret":
            return 0, "/dev/vdb"
        elif command.startswith("lsblk -nro PATH,TYPE"):
            return 0, "/dev/mapper/luks-0a1b2c3d-1111-2222-3333-444455556666" if self.asks and self.open else ""
        elif command == "sudo mkfs.btrfs -q -f /dev/mapper/luks-0a1b2c3d-1111-2222-3333-444455556666":
            self.formatted = True
        elif word := re.match(r"printf '%s\\n' (\d+) \| sudo cryptsetup -v open --test-passphrase --disable-external-tokens /dev/disk/by-id/virtio-labsecret$", command):
            return (0, "Command successful.") if word[1] in self.passphrases else (2, "No key available with this passphrase.")
        elif word := re.match(r"sudo env PIN=(\d+) NEWPASSWORD=(\d+) (.*) 2>&1; echo ended \$\?$", command):
            how, said = shlex.split(word[3]), ""
            if how[:6] == ["unshare", "-m", "--propagation", "private", "sh", "-c"]:          # no disk named: the one behind /var in that namespace
                assert self.formatted and how[6:] == ["mount /dev/mapper/luks-0a1b2c3d-1111-2222-3333-444455556666 /var && systemd-cryptenroll --unlock-tpm2-device=auto --password"]
                said = f"No device specified, defaulting to '{'/dev/vdb' if self.behind_var else '/dev/vda3'}' (backing /var).\n"
            else:
                assert how == ["systemd-cryptenroll", "--unlock-tpm2-device=auto", "--password", "/dev/disk/by-id/virtio-labsecret"]
            if not self.enrols or word[1] != "246810" or self.sealed != "pin":
                return 0, said + "TPM2 PIN unlock failed\nended 1"
            takes = self.takes and (self.takes_another or how[0] == "unshare")
            self.passphrases = (self.passphrases if self.old_stays else set()) | ({word[2]} if takes else {"0" + word[2]})
            self.sealed = "pin" if self.pin_stays else None
            return 0, said + "New password enrolled as key slot 2.\nended 0"
        elif "LOCKOUT_COUNTER" in command:
            return 0, f"TPM2_PT_LOCKOUT_COUNTER: {self.wrong:#x}"
        elif "regenerate-initramfs" in command:
            return 0, str(self.own).lower()
        elif command == "mokutil --sb-state":
            return 0, "SecureBoot " + ("enabled" if self.sb == "on" else "disabled")
        elif command == "sudo tgos status" and self.own:
            return 1, "FAIL K-10"
        else:
            return None
        return 0, ""


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"keyboard": False}, None), ({"refuses": True}, "the chip gets a key for the disk: Nothing more was done"), ({"counts": False}, "the start asks for the PIN; a wrong one opens nothing"),
    ({"any_pin": True}, "the start asks for the PIN; a wrong one opens nothing"), ({"pin_kept": False}, "with the usual answers the key asks for a PIN: [false]"), ({"builds": True}, "no initramfs was built on the PC: true"),
    ({"bazzites": True}, "with the usual answers the key asks for a PIN: [false]"), ({"bazzites": True, "builds": True}, "tgos status: exit 1"), ({"by_line": True}, "then the disk opens by itself"), ({"bound": False}, "with Secure Boot off the PIN is not enough"), ({"goes": False}, "takes the key away, and the start asks for the passphrase"),
    ({"deaf": True}, "the disk did not open"), ({"busy": True}, "but the line has not changed"),
], ids=["healthy", "asks at the serial console only", "refused", "the chip counts nothing", "any PIN opens", "no PIN", "an initramfs of its own", "Bazzite's program", "and one that builds", "bound to the line", "not bound to Secure Boot", "the key stays", "no way past a forgotten PIN", "rpm-ostree stays busy"])
def test_the_case_of_the_encrypted_disk_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, ""))
    v = Dry(tmp_path)
    v.disks = Secret(v, **change)
    try:
        ec.an_encrypted_disk_and_the_security_chip(v)
    except ec.Failed as e:                                                        # as the lab's runner writes it down
        v.r.check(False, str(e))
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"enrols": False}, "with no disk named"), ({"behind_var": False}, "with no disk named"), ({"takes": False}, "the new passphrase opens the disk"),
    ({"old_stays": False}, "the old passphrase still opens it"), ({"pin_stays": False}, "the chip's key still asks for a PIN"), ({"pin_kept": False}, "the chip has a key for the disk that asks for a PIN"),
    ({"takes_another": False}, "with the disk's name at the end, as for a second disk"), ({"bound": False}, "with Secure Boot off the PIN is not enough"),
], ids=["healthy", "the PIN is refused", "another disk behind /var", "the new one opens nothing", "the old one is gone", "the chip's key is gone", "a key without a PIN",
        "the named disk takes nothing", "not bound to Secure Boot"])
def test_the_case_of_the_new_passphrase_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    monkeypatch.setattr(ec, "run", lambda *a, **kw: subprocess.CompletedProcess(a, 0, ""))
    v = Dry(tmp_path)
    v.disks = Secret(v, **change)
    try:
        ec.a_new_passphrase_with_the_pin(v)
    except ec.Failed as e:
        v.r.check(False, str(e))
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed
    assert says or v.disks.last == "8642097531", "at the start with Secure Boot off it is the new passphrase that is typed, not the old one"


class Forgotten:
    """A PC whose password nobody knows: the boot menu as TGOS writes it, GRUB's editor and the rescue shell as far as the case goes into them, and the keys that are pressed there. GRUB's editor
    has the line `setparams 'TITLE'` above the entry's own lines and moves by whole lines (grub-core/normal/menu_entry.c, next_line)."""
    TITLE = "TGOS (Bazzite-based) (ostree:0) - General (developer) mode"

    def __init__(self, v, **change):
        self.v, self.password, self.place, self.cursor, self.row, self.added, self.said = v, "nobody-knows", "system", 0, 0, "", []
        self.console_words, self.boot, self.before, self.changed = True, "tgos.mode=protected", "", False
        self.keyboard = self.writes = self.old_goes = self.labels = self.protected = self.rescues = True
        self.__dict__.update(change)
        lab = v.lab

        def press(script, *args, **kw):
            lab(script, *args, **kw)
            if script == "vm-display.py":
                self.pressed(list(args[1:]))
        v.lab, v.screen = press, lambda: (100, 100, b"\xaa" * 30000)
        entry = bootentries.GeneralEntry("tgos-general-0", self.TITLE, "ostree-1.conf", "/ostree/x/vmlinuz", ["/ostree/x/initramfs.img"], "root=UUID=0 rw quiet rhgb", [], 0)
        self.menu = bootentries.render_block([entry])

    def draws(self, text):
        with (self.v.dir / "logs/serial.log").open("a") as f:
            f.write(text)

    def pressed(self, words):
        while words:
            how, what = words.pop(0), words.pop(0)
            if how == "key":
                self.key(what)
            elif how == "type":
                self.types(what)

    def key(self, name):
        if self.place == "menu" and self.keyboard:
            if name == "home":
                self.cursor = 0
            elif name == "down":
                self.cursor += 1
            elif name == "e":
                self.place, self.row, self.added = "editor", 0, ""
                title = self.TITLE if self.cursor == 3 else "TGOS (Bazzite-based) (ostree:0)"       # two systems, the firmware's settings, then the General lines
                self.draws(f"\x1b[2J\x1b[4;3Hsetparams '{title[:40]}\\\r\n|{title[40:]}'\r\n")
        elif self.place == "editor":
            self.row += name == "down"
            if name == "ctrl-x":
                self.place = "rescue" if self.added == " rescue" and self.rescues else "system"
                self.boot = "rw quiet rhgb" + (self.added if self.row == 5 else "")
        elif self.place in ("rescue", "shell") and name == "ret":
            if self.place == "rescue":
                self.place = "shell"
            elif len(self.said) == 3 and self.said[0] == "passwd tgos" and self.said[1] == self.said[2] and self.writes:
                self.password, self.changed = self.said[1], True

    def types(self, text):
        if self.place == "editor":
            self.added = text
        elif self.place == "shell":
            self.said.append(text)

    def restarted(self):
        self.before, self.place = self.boot, "system"
        self.boot = "rw quiet rhgb " + ("tgos.mode=protected" if self.protected or not self.changed else "tgos.mode=general")

    def ssh(self, command):
        if command == "true":
            return (255, "") if self.place in ("rescue", "shell") else None
        if command == "sudo systemctl reboot":
            self.place = "menu"
            self.draws("\x1b[H\x1b[J\x1b[2;30HGRUB version 2.12\r\n")      # as the pinned base's GRUB draws it
        elif command == "id -un":
            return 0, "tgos"
        elif "--delete-if-present=console=ttyS0" in command:
            self.console_words = False
        elif command == "cat /proc/cmdline":
            return 0, self.boot + (" console=tty0 console=ttyS0" if self.console_words else "")
        elif command == "tgos mode status":
            return 0, "Current boot: " + ("protected" if "tgos.mode=protected" in self.boot else "general")
        elif command.endswith("sudo chpasswd"):
            self.password = re.search(r"tgos (\S+) \| sudo chpasswd", command)[1]
        elif word := re.match(r"printf '%s\\n' (\S+) \| su -c true tgos ", command):
            return int(word[1] != self.password and not (not self.old_goes and word[1] == "forgotten7word")), ""
        elif command.startswith("sudo stat -c"):
            return 0, f"/etc/shadow 0 root:root system_u:object_r:{'shadow_t' if self.labels or not self.changed else 'etc_t'}:s0\nroot L"
        elif "/boot/loader/entries/*.conf" in command:
            return 0, "2"
        elif command == "sudo cat /boot/grub2/custom.cfg":
            return 0, self.menu
        elif "journalctl -b -1 -k" in command:
            return 0, f"Command line: BOOT_IMAGE=/x {self.before}"
        elif "-u rescue.service" in command:
            return 0, "Started rescue.service - Rescue Shell." if "rescue" in self.before.split() else "-- No entries --"
        else:
            return None
        return 0, ""


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"keyboard": False}, "`e` opens the General (developer) mode line"), ({"rescues": False}, "ssh does not answer"), ({"writes": False}, "the new password is accepted"),
    ({"old_goes": False}, "the old password is not accepted anymore"), ({"labels": False}, "SELinux labels, and root's lock are as before"), ({"protected": False}, "the PC starts protected again"),
], ids=["healthy", "GRUB gets no keys", "the word does nothing", "passwd writes nothing", "the old one still works", "another label", "not protected after it"])
def test_the_case_of_the_forgotten_password_sees_what_is_wrong(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.disks = Forgotten(v, **change)
    try:
        ec.a_forgotten_login_password(v)
    except ec.Failed as e:
        v.r.check(False, str(e))
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


def test_the_cases_of_the_forgotten_passwords_type_what_the_help_page_says():
    """The record says that the help page's steps passed (E-883, E-884, E-886). The cases type constants of their own, so a command that changes on the page alone would keep that claim."""
    page = " ".join((REPO / "docs/when-something-goes-wrong.md").read_text().split())
    for typed in (f"type a space and then `{ec.RESCUE_WORD}`", f"`sudo {ec.NEW_PASSPHRASE}`", f"`sudo {ec.TEST_PASSPHRASE} /dev/NAME`", f"`{ec.WITHOUT_THE_CHIP}`"):
        assert typed in page, typed


b64 = lambda text: base64.b64encode(text.encode()).decode()


@pytest.mark.parametrize("ask, answer, says", [
    ("nothing", "", None),
    ("firewall-cmd --state", "not running", "firewalld runs"),
    ("lab quay.io/prometheus/busybox:latest true", "", "a container of the user gets no network of its own, but it did"),
    ("curl -s -m 20", "", "a container of root in a network of its own answers"),
    ("wget -T 20", "wget: bad address 'lab'", "a container of the user in a network of its own answers"),
    (b64("set -e\n" + ec.RULES["nftables"]), (1, "Error: Could not process rule"), "rules of nftables can be set: Error: Could not process rule"),
    (b64("set -e\n" + ec.RULES["ebtables, by the name of a card"]), (4, "Invalid argument"), "rules of ebtables, by the name of a card can be set"),
    ("-j TEE", "", "a rule with a closed part (TEE) is refused"),
    ("modprobe xt_TEE", (1, "No such file"), "until root loads the part by its name"),
    ("nmcli con up lab1", "Connection successfully activated", "NetworkManager shares the internet"),
    ("wg-quick up", (1, "Error"), "WireGuard takes the whole traffic, with its firewall rules: Error"),
    ("ip -br link", "lo UNKNOWN", "Waydroid's network starts"),
    ("--unshare-net", (1, "bwrap: loopback: Failed RTM_NEWADDR"), "a sandbox without network"),
], ids=["healthy", "no firewall", "no guard", "no port", "no name", "no nftables", "no ebtables", "nothing is closed", "no way back", "no hotspot", "no WireGuard", "no Waydroid", "no sandbox"])
def test_the_case_of_the_networks_sees_one_that_does_not_work(ask, answer, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.programs = {**Dry.programs, ask: answer}
    ec.networks_that_people_use(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"waits": ["50.0 0.01"] * 20 + ["101.0 0.2"] * 50 + ["99.0 45.8"]}, "another program's write during the walk: 51 times, median 0.20 s, 9 of 10 within 0.20 s, worst 45.80 s"),
    ({"waits": ["50.0 0.01"] * 20 + ["101.0 3.2"] * 50}, "another program's write during the walk: 50 times, median 3.20 s"),
    ({"said": {"begin": 100.0, "end": 160.0, "enabled": 3, "stop": "Read-only file system", "left": 0}}, "3 files got fs-verity"),
], ids=["healthy", "one long wait", "long waits", "no walk"])
def test_the_case_of_the_walk_sees_what_others_wait_for(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    vars(v.walk).update(change)
    ec.others_while_the_files_get_fs_verity(v)
    v.r.file.flush()
    failed = [line for line in (tmp_path / "case.txt").read_text().splitlines() if line.startswith("+++ FAILED")]
    assert not failed if says is None else any(says in line for line in failed), failed


@pytest.mark.parametrize("change, says", [({"said": None}, "the walk did not end or said nothing"), ({"waits": ["101.0 0.2"]}, "0 times before the walk")])
def test_the_case_of_the_walk_ends_when_nothing_was_measured(change, says, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    vars(v.walk).update(change)
    with pytest.raises(ec.Failed, match=says):
        ec.others_while_the_files_get_fs_verity(v)


@pytest.mark.parametrize("name", [n for n, c in ec.CASES.items() if "D-250" in c[1]])
def test_a_pc_that_keeps_no_crash_does_not_pass(name, tmp_path, monkeypatch):
    """0.1.10 and before: a panic after the health check stops the PC, and nothing says so afterward."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    v.crashes.here = v.crashes.on = False
    with contextlib.suppress(ec.Failed):
        ec.CASES[name][0](v)
    assert v.r.bad


@pytest.mark.parametrize("kind", ["raw", "txt"])
def test_a_report_without_one_of_its_files_does_not_pass(kind, tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    real = v.crashes.ssh

    def loses(command):
        said = real(command)
        if v.crashes.LOOK not in command:
            return said
        state = json.loads(said[1])
        state["files"] = {n: m for n, m in state["files"].items() if not n.endswith(kind)}
        return 0, json.dumps(state)
    monkeypatch.setattr(v.crashes, "ssh", loses)
    ec.CASES["a-crash-is-kept-and-told"][0](v)
    assert v.r.bad == 3 and "wrong: {'system-crash-1." + kind + "': 'missing'}" in (tmp_path / "case.txt").read_text()


def test_a_dashboard_that_ends_with_the_notice_does_not_pass(tmp_path, monkeypatch):
    """systemd ends what a unit started when the unit ends: the click opened a window that was gone at once."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    monkeypatch.setattr(v.crashes, "click", lambda: vars(v.crashes).update(shown=False))
    ec.CASES["a-crash-is-kept-and-told"][0](v)
    assert v.r.bad == 1


@pytest.mark.parametrize("says, bad", [("", 1), (STAYS_OFF, 1), (None, 2)])
def test_a_notice_that_is_wrong_about_the_next_crash_does_not_pass(says, bad, tmp_path, monkeypatch):
    """It never says that the PC stays off, it always says so, or it says nothing at all."""
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    real = v.crashes.ssh
    monkeypatch.setattr(v.crashes, "ssh", lambda c: (0, "" if says is None else f"The last time was on December 22 at 15:37. {says}") if v.crashes.WORDS in c else real(c))
    ec.CASES["crashes-in-a-row"][0](v)
    assert v.r.bad == bad


def test_a_notice_about_an_older_crash_does_not_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    real = v.crashes.ssh
    monkeypatch.setattr(v.crashes, "ssh", lambda c: (0, "system-crash-1") if c.endswith("tail -1 ~/.local/state/tgos/crash-told") and not vars(v.crashes).update(shown=True) else real(c))
    ec.CASES["a-crash-is-kept-and-told"][0](v)
    assert v.r.bad >= 2


def test_a_restart_after_a_hanging_report_that_is_taken_for_a_crash_does_not_pass(tmp_path, monkeypatch):
    monkeypatch.setattr(ec.time, "sleep", lambda s: None)
    v = Dry(tmp_path)
    begin = v.crashes.begin

    def forgets():
        if v.crashes.archived and not v.crashes.hangs:
            v.crashes.ended = "not noted"
        begin()
    monkeypatch.setattr(v.crashes, "begin", forgets)
    ec.CASES["the-report-of-a-crash-hangs"][0](v)
    assert v.r.bad == 1


class Told:
    """A desktop with TGOS's ordinary messages: each is sent at its time, drawn at the lower right above the bar, the newest on top, and gone after a minute. The clock in the bar changes with every picture."""
    WIDE, HIGH, EACH = 64, 400, 90

    def __init__(self, v, monkeypatch, **change):
        self.v, self.begun, self.slept, self.mail, self.window, self.listens, self.enabled, self.day = v, time.time(), 0.0, [], False, False, False, 0.0
        self.draws, self.stays, self.fresh = True, 60, True
        self.__dict__.update(change)
        assert set(change) <= set(self.FAULTS) | {"draws", "stays"}, "a fault that this PC doesn't know"
        monkeypatch.setattr(ec.time, "sleep", lambda s: setattr(self, "slept", self.slept + s))
        monkeypatch.setattr(ec.time, "time", self.now)
        self.up_since = self.now() - 60

    FAULTS, ICON = (), "org.tgos.Dashboard"

    def heard(self, command):
        """What the journal has of TGOS's messages: the sender's name, a number, the icon and the title."""
        return "\n".join(["active" if self.listens else "inactive"] + [f'   string "TGOS"\n   uint32 0\n   string "{self.ICON}"\n   string "{title}"\n--' for title in self.sent() if """grep -A3 '^ *string "TGOS"$'""" in command])

    def __getattr__(self, name):
        if name in type(self).FAULTS:
            return False
        raise AttributeError(name)

    def now(self):
        return self.begun + self.slept

    def send(self, title, after=0.0, stays=None):
        since = self.now() + after
        self.mail.append((title, since, since + (self.stays if stays is None else stays)))

    def sent(self):
        return [title for title, since, _ in self.mail if since <= self.now()]

    def restarted(self):
        self.mail, self.window, self.listens, self.up_since, self.fresh = [], False, self.enabled, self.now() - 60, True

    def login(self):
        """What the login itself tells."""

    def qmp(self, command, filename="", **_):
        if command != "screendump":
            return
        there = sum(since + 1 <= self.now() < until for _, since, until in self.mail) if self.draws and not getattr(self, "not_drawn", False) and (not self.window or self.shows_over_it) else 0
        rows = [b"\xc0\x00\xc0" * self.WIDE if self.window else b"\x10\x10\x20" * self.WIDE] * self.HIGH
        for n in range(there):
            end = self.HIGH * 9 // 10 - 5 - n * (self.EACH + 10)
            rows[end - self.EACH:end] = [rows[0][:3 * 34] + b"\x20\x23\x26" * 26 + rows[0][:12]] * self.EACH
        if not self.window:
            rows[-20:] = [bytes([int(self.now()) % 200]) * 3 * self.WIDE] * 20
        Path(filename).write_bytes(b"P6\n%d %d\n255\n" % (self.WIDE, self.HIGH) + b"".join(rows))

    def ssh(self, command):
        if self.fresh and "pgrep -u tgos -x plasmashell" in command:
            self.fresh = False
            self.login()
        if "systemctl --user enable --quiet lab-notices.service" in command:
            self.enabled = True
        elif command.startswith("systemctl --user is-active lab-notices.service; journalctl"):
            return 0, self.heard(command)
        elif command == "python3 -W ignore ~/lab-reader.py":
            return 0, "\n".join(["button|Start|||", *(f"notification|{title}|What to do.||" for title, since, until in self.mail
                                                       if self.draws and not self.window and not getattr(self, "not_drawn", False) and since + 1 <= self.now() < until)])
        elif command == "tgos why --list --json":
            return 0, json.dumps({"problems": self.page()})
        elif "[t]gos-dashboard --page problems" in command:
            return 0, "4321"
        elif command == "date +%s":
            return 0, str(int(self.now()))
        elif command == "cut -d. -f1 /proc/uptime":
            return 0, str(int(self.now() - self.up_since))
        else:
            return None
        return 0, ""

    shows_over_it = False


class CardsOfOthers(Told):
    """D-443: a card with errors, one with a system on it, an empty one and a built-in disk with games."""
    FAULTS = "repairs", "writable", "silent", "twice", "opened", "closed", "elsewhere", "early", "for_the_first", "asks", "deletes", "silent_of_ext4", "writable_ext4", "refuses_the_journal", "loses_the_journal"
    ICON = "media-flash-sd-mmc"

    def restarted(self):
        super().restarted()
        self.on = {"steamgames": "/run/media/system/steamgames" if self.elsewhere else "/run/media/tgos/steamgames"}
        if self.who == "tgos" or self.early or self.who and self.for_the_first:
            self.on |= {name: f"/run/media/tgos/{name}" for name in ("LABPHOTOS", "labsystem", "labempty", "lablost", *["labjournal"] * (not self.refuses_the_journal))}
            self.send("The card labjournal has errors")
            if not self.silent_of_ext4:
                self.send("The card lablost has errors")
            for _ in range(0 if self.silent else 2 if self.twice else 1):
                self.send("The card LABPHOTOS has errors")
            if self.repairs:
                with (self.v.dir / "edge-photos.raw").open("r+b") as f:
                    f.write(b"repaired")

    who, on = "", {}

    def ssh(self, command):
        if who := re.search(r"User=([a-z-]+)\nSession=plasma.desktop", command):
            self.who = who[1]
        if "loginctl show-session" in command:
            return 0, f"LockedHint=no\nClass={'user' if self.who else 'greeter'}"
        if name := re.search(r"at=\$\(findmnt -nro TARGET,FSTYPE,OPTIONS -S LABEL=(\w+)\)", command):
            kind = ("exfat rw," if self.writable else "exfat ro,") if name[1] == "LABPHOTOS" else "ext4 ro," if name[1] in ("lablost", "labjournal") and not self.writable_ext4 else "ext4 rw,"
            return 0, f"{self.on[name[1]]} {kind}nosuid" if name[1] in self.on else ""
        if command == "ls /run/media/tgos/labjournal | grep -c JPG":
            return 0, "20"
        if command == "ls /run/media/tgos/labsystem":
            return 0, "" if self.loses_the_journal else "etc\nhome\nlost+found\nusr"
        if command.startswith("stat -c '%a %U' "):
            return 0, "755 root" if command.endswith("labempty") and self.closed or command.endswith("labsystem") and not self.opened else "777 root"
        if command.startswith("touch /run/media/tgos/labempty"):
            return int(self.closed), ""
        if command.startswith("sudo -u lab-second env"):
            return 0, "Error mounting: not authorized" if self.asks else "Mounted /dev/mmcblk2 at /run/media/lab-second/labempty\nnew"
        return super().ssh(command)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"repairs": True}, "nothing on the damaged card has changed"), ({"writable": True}, "is mounted read-only: /run/media/tgos/LABPHOTOS exfat rw"), ({"silent": True}, "told of each of the three once: ['The card labjournal has errors', 'The card lablost has errors']"), ({"twice": True}, "told of each of the three once"), ({"silent_of_ext4": True}, "told of each of the three once"),
    ({"writable_ext4": True}, "photos have lost their entries: /run/media/tgos/lablost ext4 rw"), ({"deletes": True}, "each of the 20 photos still has its name: [4, 4]"), ({"refuses_the_journal": True}, "with its 20 photos: no"), ({"loses_the_journal": True}, "when it was pulled out is there: nothing"),
    ({"opened": True}, "its top folder is as it was"), ({"closed": True}, "an empty card can be written to"), ({"elsewhere": True}, "where Steam's list has it: /run/media/system"), ({"early": True}, "the cards wait for the login: /run"),
    ({"for_the_first": True}, "no card is opened for the first one meanwhile: /run"), ({"asks": True}, "without a password")])
def test_the_lab_sees_what_is_wrong_with_cards_of_others(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = cards_of_others(v, monkeypatch, **change)
    finds("cards-with-errors-and-cards-of-others", v.disks, change, says)


def cards_of_others(v, monkeypatch, **change):
    monkeypatch.setattr(ec.damaged_cards, "card", lambda path, *_: path.write_bytes(b"a card with a fault"))
    monkeypatch.setattr(ec.damaged_cards, "ext4", lambda path, name, journal=False: path.touch())
    monkeypatch.setattr(ec.damaged_cards, "debugfs", lambda path, what: {"bmap / 0": "10\n"}[what])
    monkeypatch.setattr(ec.damaged_cards, "pulled_out", lambda path, block: path.write_bytes(b"%d" % block))
    monkeypatch.setattr(ec.damaged_cards, "photos", lambda path: dict.fromkeys(range(4 if v.disks.deletes else 20)))
    runs = ec.run
    monkeypatch.setattr(ec, "run", lambda *a, **kw: Path(a[a.index("-d") + 2]).touch() if a[0] == "mkfs.ext4" and "-d" in a else runs(*a, **kw))
    return CardsOfOthers(v, monkeypatch, **change)


class WentOff(Told):
    """D-389: the PC is reset, and its journal went to the disk three minutes before."""
    FAULTS = "of_the_start", "no_steps", "other_words", "says_so", "slow", "blind", "refused", "not_on_the_page", "no_report", "calls_a_restart_one"

    def __init__(self, v, monkeypatch, **change):
        super().__init__(v, monkeypatch, **change)
        monkeypatch.setattr(v.crashes, "report", self.report)
        v.refused += '\navc:  denied  { search } for comm="tgos-crash-repor" name="journal"' * self.refused

    def report(self, title, notice):
        assert (title, notice) == (ec.NOT_SHUT_DOWN, None)
        end = self.v.crashes.end = int(self.before + 40 if self.of_the_start else self.now() - 180)
        if self.no_report:
            return
        words = time.strftime("It was running until %B %-d at about %H:%M, then it stopped without shutting down.", time.gmtime(end))
        self.v.crashes.reports.append({"id": time.strftime("unclean-end-%Y%m%dT%H%M%SZ", time.gmtime(self.before)), "title": title, "time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(end)),
                                       "summary": "It stopped." if self.other_words else words, "sections": [] if self.no_steps else [{"heading": "What you can do", "lines": ["If it was the power button, all is well."]}]})

    def login(self):
        if self.says_so and self.v.crashes.reports:
            self.send(ec.NOT_SHUT_DOWN, 5)

    def restarted(self):
        super().restarted()
        if self.calls_a_restart_one and not self.v.crashes.reports:
            self.report(ec.NOT_SHUT_DOWN, None)

    def qmp(self, command, **arguments):
        super().qmp(command, **arguments)
        self.before = self.up_since if command == "system_reset" else self.before

    before = 0.0

    def page(self):
        return [] if self.not_on_the_page else self.v.crashes.reports

    def ssh(self, command):
        if command.startswith("LC_ALL=C date -d @"):
            return 0, subprocess.run(["bash", "-c", command], capture_output=True, text=True, env={**os.environ, "TZ": "UTC"}).stdout.strip()
        if command.startswith("systemctl show tgos-crash-report.service -p Result"):
            return 0, f"Result={'timeout' if self.slow else 'success'}\nExecMainStartTimestampMonotonic=5000000\nExecMainExitTimestampMonotonic={25000000 if self.slow else 6200000}"
        if command.endswith("-u tgos-crash-report.service"):
            allowed = "tgos-crash-report: automatic restart after a crash of this start: "         # the program says "no" first, at every start, in case it's killed
            return 0, "\n".join((f"{allowed}no: the crash of an earlier start could not be read", f"{allowed}yes",
                                 "tgos-crash-report: " + ("the journal could not be read: exit 1" if self.blind else f"saved {self.v.crashes.reports[-1]['id']}")))
        return super().ssh(command)


class FullScreen(Told):
    """D-386: two programs that wait until no window fills the screen, and note what they have told once it is on the screen."""
    FAULTS = "no_window", "not_held", "shows_over_it", "sends_at_once", "notes_at_once", "gives_up", "never", "late", "twice", "short", "both_leave", "both_stay", "notes_nothing", "told_before", "still_there"
    due, noted_at = False, None

    def login(self):
        if self.told_before:
            self.send("This PC's security check didn't finish")

    def tell(self, after):
        self.send(ec.HAD_TO_RESTART, after, 60 if self.both_leave else 9999)
        for n in range(1 + self.twice):
            self.send("TGOS was updated to 0.0.2", after + n, 5 if self.short else 9999 if self.both_stay else 60)
        self.noted_at = None if self.notes_nothing else self.now() + after

    def ssh(self, command):
        if "--unit=lab-game bash -c" in command:
            self.window = not self.no_window
        elif command.startswith("for i in $(seq 30); do [ \"$(busctl --user get-property"):
            return 0, "b true" if self.window and not self.not_held else "b false"
        elif "[t]gos-dashboard --(update|crash)-notice" in command:
            return int(self.still_there), ""
        elif base64.b64encode(ec.TWO_ARE_DUE.encode()).decode() in command:
            return 0, "system-crash-20261222T100000Z"
        elif command.startswith("systemctl --user start tgos-crash-notice.service; systemd-run"):
            self.due = True
            self.noted_at = self.now() if self.notes_at_once else None
            if self.sends_at_once or self.shows_over_it:
                self.tell(1)
        elif command.startswith("systemctl --user is-active tgos-crash-notice.service lab-update-notice.service"):
            return 0, "inactive inactive" if self.gives_up else "active active"
        elif command == "systemctl --user stop lab-game.service":
            self.window = False
            if self.due and not (self.mail or self.gives_up or self.never):
                self.tell(50 if self.late else 5)
        elif command.startswith("tail -n 1 ~/.local/state/tgos/crash-told"):
            return 0, "0" if self.noted_at is None or self.noted_at > self.now() else "system-crash-20261222T100000Z\n1"
        else:
            return super().ssh(command)
        return 0, ""


class ClosedGames(Told):
    """D-385: a message about each game that closed for a reason, some seconds after it."""
    FAULTS = "silent", "no_reason", "twice", "again_later", "not_on_the_page"
    SAYS = {"730": "Counter-Strike 2 (Valve matchmaking) closed: the PC ran out of memory", "480": "Steam's game 480 crashed after 15 seconds", "2807960": "Battlefield 6 closed after 15 seconds: it doesn't support Linux"}

    def __init__(self, v, monkeypatch, **change):
        super().__init__(v, monkeypatch, **change)
        self.closed = []

    def closes(self, app, after):
        title = "The game closed after 15 seconds with an error" if self.no_reason else self.SAYS[app]
        self.closed.append(title)
        for n in range(1 + self.twice):
            self.send(title, after + 8 + n) if not self.silent else None
        if self.again_later and len(self.closed) == 3:
            self.send(self.closed[0], after + 25)

    def page(self):
        return [{"title": t} for t in self.closed[::-1]][self.not_on_the_page:]

    def ssh(self, command):
        who, text = program_in(command)
        if who:
            assert who == "tgos" and ec.PLAYS in text
            n, seconds, crashes, app = re.match(r"set -- (\d+) (\d+) ([01]) (\d+)\n", text).groups()
            assert int(crashes) == (app == "480")
            if int(seconds) < 60:
                self.closes(app, int(seconds))
            self.runs = app
            return 0, ""
        if "Out of memory: Killed process" in command:
            assert self.runs == "730"
            self.closes("730", 0)
            return 0, "4711"
        return super().ssh(command)


class Crashing(Told):
    """D-405, D-406: programs that crash, with systemd's records, the desktop that starts its own parts again, and TGOS's messages. `mail` has the sender in front of the title."""
    FAULTS = ("silent", "kde_too", "twice", "tells_a_part", "tells_leaving", "tells_the_ended", "tells_the_closed", "tells_the_background", "tells_the_other_account", "each_time", "again_after_the_start", "loses_reports", "keeps_the_command", "blind_to_a_flatpak", "tells_the_logout", "stays_logged_in", "falls_silent",
              "no_watcher", "no_record", "stays_away", "wrong_part", "wrong_editor", "locks_itself", "blind_without_the_log", "calls_the_end_a_crash", "no_times", "no_compiler")
    SAYS = {"plasmashell": "The taskbar crashed and came back", "Xwayland": "A part of the desktop crashed: Steam and games may have closed", "kwin_wayland": "The desktop crashed and came back"}

    def __init__(self, v, monkeypatch, **change):
        super().__init__(v, monkeypatch, **change)
        self.records, self.reports, self.pids, self.runs, self.of, self.checked = [], [], {"plasmashell": 1200, "kwin_wayland": 1100}, "", {}, ""

    def login(self):
        self.send("KDE Connect: A phone is near")
        if self.again_after_the_start and self.reports:
            self.send("TGOS: " + self.reports[0])

    def crash(self, name, signal=11, code=1, uid=1000, title="", tells=True):
        if not self.no_record:
            self.records.append(f"{uid} {name} signal {signal} code {code} app-x@1.service")
        if title:
            self.reports.append(title)
        if tells and not self.silent:
            for _ in range(1 + self.twice):
                self.send(f"TGOS: {title or name}", 8)
            if self.kde_too:
                self.send(f"KWin: {name} has crashed", 1)

    def page(self):
        return [{"title": t, "summary": "x"} for t in self.reports[::-1]][self.loses_reports:]

    def tool(self, how):
        if how == "crashes":
            again = any(t.startswith('"Lab Tool crashes"') for t in self.reports)
            self.crash("lab-tool", title='"Lab Tool crashes" crashed' + " again" * again, tells=(not again or self.each_time) and not (self.falls_silent and self.records))
        elif how == "leaves":
            self.crash("lab-tool", 6, -6, title='"Lab Tool leaves" crashed while closing', tells=self.tells_leaving)
        elif how == "part":
            self.crash("lab-tool", tells=self.tells_a_part)
        self.runs = how if how in ("part", "waits", "slow", "screen") else ""

    def ssh(self, command):
        who, text = program_in(command)
        if command == ec.EVERY_NOTICE:
            return 0, "\n".join(["active" if self.listens else "inactive"] + ['   string "{}"\n   uint32 0\n   string "x"\n   string "{}"\n   string "y"\n--'.format(*title.split(": ", 1)) for title in self.sent()])
        if ec.CRASHES_OF in command:
            name = re.search(r"grep ' (\S+) '$", command)[1]
            return 0, "\n".join(r for r in self.records if f" {name} " in r)
        if command.startswith("gcc "):
            return (127, "gcc: command not found") if self.no_compiler else (0, "x")
        if found := re.search(r"kioclient exec \S*lab-tool-(\w+)\.desktop$", command):
            self.tool(found[1])
        elif command.startswith("sleep 5; pkill -ABRT"):
            assert self.runs == "waits"
            self.crash("lab-tool", 6, 0, tells=self.tells_the_ended)
        elif command.startswith("sleep 5; systemctl --user stop 'app-lab*slow@"):
            assert self.runs == "slow"
            self.crash("lab-tool", 6, 0, tells=self.tells_the_closed)
        elif "--unit=lab-behind" in command:
            self.crash("lab-tool", tells=self.tells_the_background)
        elif command == ec.AGAIN_AT_ONCE:
            self.crash("lab-tool", title="" if self.blind_to_a_flatpak else '"Lab Flatpak" crashed', tells=not self.blind_to_a_flatpak)
        elif command == "systemctl --user is-active app-flatpak-org.tgos.Lab-222.scope":
            return 0, "active"
        elif command.endswith("-p Class -p LockedHint"):
            return 0, f"LockedHint={'yes' if self.locks_itself else 'no'}\nClass=user"
        elif command.endswith("org.kde.Shutdown.logout"):
            assert self.runs == "screen"
            self.pids["plasmashell"] += 1000 * (not self.stays_logged_in)
            self.crash("lab-tool", 6, -6, title='"Lab Tool screen" crashed' if self.tells_the_logout else "", tells=self.tells_the_logout)
        elif command == "pgrep -u tgos -x plasmashell | xargs" or "p=$(pgrep -u tgos -x plasmashell | xargs)" in command:
            return 0, str(self.pids["plasmashell"])
        elif command.startswith(ec.OF_KWINS_UNIT):
            return 0, "1.0 x\n2.0 x\n3"
        elif "pkill -SEGV -u tgos -x kwrite" in command:
            self.crash("kwrite", 11, -6, title="Editor crashed" if self.wrong_editor else "Text Editor (KWrite) crashed")
        elif who == "lab-second":
            assert "lab-tool crashes" in text
            self.crash("lab-tool", uid=1001, tells=self.tells_the_other_account)
        elif who:
            n, seconds, crashes, app = re.match(r"set -- (\d+) (\d+) ([01]) (\d+)\n", text).groups()
            assert "tracked process" not in text and '\\"event\\"' in text and ("log=/dev/null" in text) == (n == "3")
            self.of[app] = crashes == "1"
            if (crashes == "1" or self.calls_the_end_a_crash) and not (self.blind_without_the_log and n == "3"):
                self.send(f"TGOS: Steam's game {app} crashed after {seconds} seconds", 30)
        elif found := re.fullmatch(r"tgos why (\d+)", command):
            return 0, ("crashed after 20 seconds" if self.of[found[1]] else "closed after 20 seconds without saying why") + "\nSteam's own log doesn't have this start, so " + "the times are from the system's records." * (not self.no_times)
        elif command == "systemctl --user is-active tgos-game-watch.service":
            return 0, "failed" if self.no_watcher else "active"
        elif command == "pgrep -c -u tgos -x lab-tool":
            return 0, "1" if self.runs in ("part", "screen") else "0"
        elif command.startswith("grep -rlE 'COREDUMP"):
            return 0, "/home/tgos/.local/state/tgos/problems/x.json" if self.keeps_the_command else ""
        elif command == "id -u":
            return 0, "1000"
        elif "--unit=lab-x11" in command:
            self.pids["Xwayland"] = 1300
        elif found := re.fullmatch(r"pgrep -u 1000 -x (\w+) \| xargs", command):
            return 0, str(self.pids.get(found[1], ""))
        elif found := re.fullmatch(r"kill -SEGV (\d+)", command):
            name = next(n for n, pid in self.pids.items() if pid == int(found[1]))
            self.crash(name, title="The desktop crashed" if self.wrong_part else self.SAYS[name])
            self.pids[name] = "" if self.stays_away or name == "Xwayland" else self.pids[name] + 1000
        else:
            return super().ssh(command)
        return 0, ""


class Unseen(Crashing):
    """D-408: a notice waits behind the lock or a full screen, and the next login tells what nobody saw."""
    FAULTS = ("shows_at_the_lock", "never", "loses_at_the_logout", "loses_at_the_restart", "without_when", "tells_twice", "again_later", "still_waits", "keeps_none", "other_seconds", "stays_locked", "stays_logged_in",
              "no_record", "no_compiler", "loses_reports")
    locked, kept, bodies, last = False, None, {}, ""

    def tells(self, later=True):
        if self.kept:
            title, self.kept = f'"Lab Tool {self.kept}" crashed', self.kept if self.still_waits else None
            self.bodies = {**self.bodies, title: "It hit an error." if later and self.without_when else "It hit an error at 20:15 and had to stop."}
            for _ in range(1 + self.tells_twice):
                self.send(f"TGOS: {title}", 8)

    def login(self):
        self.last = self.kept or self.last
        if self.again_later and self.last and not self.kept:
            self.kept = self.last
        self.tells()

    def restarted(self):
        super().restarted()
        self.kept = None if self.loses_at_the_restart else self.kept

    def ssh(self, command):
        if command == ec.EVERY_NOTICE:
            state, said = super().ssh(command)[1].partition("\n")[::2]
            return 0, "\n".join([state] + [f'   string "TGOS"\n   uint32 0\n   string "x"\n   string "{t[6:]}"\n   string "{self.bodies.get(t[6:], "")}"\n--' for t in self.sent() if t.startswith("TGOS: ")])
        if command == ec.WAITING:
            return 0, str(int(self.kept is not None and not self.keeps_none))
        if "loginctl lock-sessions" in command:
            self.locked = True
        elif "loginctl unlock-sessions" in command:
            self.locked = self.stays_locked
            if not self.never:
                self.tells(later=False)
        elif "-p LockedHint" in command:
            return 0, f"Class=user\nLockedHint={'yes' if self.locked else 'no'}"
        elif "--unit=lab-game bash -c" in command:
            self.window = True
        elif command.startswith("for i in $(seq 30); do [ \"$(busctl --user get-property"):
            return 0, "b true" if self.window else "b false"
        elif found := re.search(r"kioclient exec \S*lab-tool-(\w+)\.desktop$", command):
            assert self.locked or self.window
            self.crash("lab-tool", title=f'"Lab Tool {found[1]}" crashed', tells=False)
            self.kept = found[1]
            if self.shows_at_the_lock:
                self.tells()
        elif command.endswith("org.kde.Shutdown.logout"):
            self.window, self.kept, self.pids["plasmashell"] = False, None if self.loses_at_the_logout else self.kept, self.pids["plasmashell"] + 1000 * (not self.stays_logged_in)
            self.tells()
        elif "--timestamp=unix" in command:
            return 0, "InactiveExitTimestamp=" + ("Thu 2026-12-24 20:15:00 UTC" if self.other_seconds else "@1798143240")
        else:
            return super().ssh(command)
        return 0, ""


class SickDisk(Told):
    """D-395: a second disk whose damaged file is counted at each reading, and a home folder on a third one, which takes no more data from one moment on."""
    ICON = ""                                              # notify-send's icon is among the hints
    FAULTS = "no_timer", "says_it_of_a_healthy_disk", "silent", "names_no_disk", "each_time", "again_after_the_login", "not_damaged", "forgets", "never_moves", "stays_writable", "no_word_of_it", "not_drawn", "two_orders", "twice", "lost", "not_copied", "opens_as_usual"
    count, damaged, home, read_only, remembered, looked = 0, False, "/dev/vda3[/home]", False, 0, 0

    def restarted(self):
        super().restarted()
        self.count, self.remembered = 0 if self.forgets else self.count, -1 if self.again_after_the_login and self.count else self.remembered

    def looks(self):
        title = "Some data from the disk" + " vdb" * (not self.names_no_disk) + " came back damaged"
        if self.count > self.remembered and not self.silent and (not self.remembered or self.each_time or self.remembered < 0) or self.says_it_of_a_healthy_disk and not self.damaged:
            self.send(title, 0, 9999)
            self.remembered = self.count

    def dies(self):
        """All of it is one command, and so is the answer."""
        self.mail, self.read_only = [], not self.stays_writable
        if self.read_only and not self.no_word_of_it:
            for title in ["TGOS can't save your files right now"] * (1 + self.twice) + ["The disk vdc couldn't save some data"] * self.two_orders:
                self.send(title)
        errors = "write_errs 0 read_errs 0" if self.stays_writable else "write_errs 7 read_errs 0"
        return f"bash: line 3: warning: something else came first\nnow: {'rw' if self.stays_writable else 'ro'} {errors} flush_errs 0 corruption_errs 0 generation_errs 0 vdc\nread-only-told\ncopied now: {'cp: error reading' if self.not_copied else 'a-picture-of-the-player'}\n"

    def ssh(self, command):
        self.damaged = self.damaged or "printf DAMAGE" in command and not self.not_damaged
        if "cat /var/mnt/lab/text >/dev/null" in command:
            self.count += 2 * self.damaged
        if "-P ExecMainExitTimestamp tgos-disk-errors.service" in command:
            return int(self.no_timer), ""
        if "sudo dmsetup load lab-dies" in command:
            return 0, self.dies() + self.heard(command)
        if "sudo mount -o ro,rescue=all /dev/mapper/lab-dies /tmp/files; echo \"rescued: $(cat /tmp/files/home/$USER/lab-kept 2>&1)" in command:
            return 0, f"as usual: {'opened' if self.opens_as_usual else 'mount: can not read superblock'}\nrescued: {'No such file or directory' if self.lost else 'a-picture-of-the-player'}"
        if command == "systemctl --user start tgos-disk-errors.service":
            self.looks()
        elif "sudo mount --bind /var/mnt/dies/home/$USER ~" in command:
            self.home = self.home if self.never_moves else "/dev/mapper/lab-dies"
            self.mail = []
        elif command.startswith("findmnt -vno SOURCE,OPTIONS --mountpoint ~"):
            return 0, f"{self.home} rw,relatime"
        elif "/devinfo/1/error_stats" in command:
            return 0, f"write_errs 0\nread_errs 0\nflush_errs 0\ncorruption_errs {self.count}\ngeneration_errs 0"
        elif command.startswith("basename $(readlink -f /dev/disk/by-id/virtio-laberrors"):
            return 0, "vdb"
        else:
            return super().ssh(command)
        return 0, ""


class DiskStops(Told):
    """KI-591: the disk of the home folders takes no more data. TGOS notes it on /boot, which nobody else can write to, and tells it after the restart."""
    FAULTS = "no_timer", "open", "stays_writable", "no_note", "of_a_person", "stays_open", "refused", "says_freeze", "silent", "not_drawn", "not_on_the_page", "keeps_the_note", "each_start"
    stopped = noted = False

    def login(self):
        reports = self.v.crashes.reports
        if self.noted and not reports:
            title = ec.NOT_SHUT_DOWN if self.says_freeze else ec.STOPPED_SAVING
            reports.append({"id": "unclean-end-20261224T100000Z", "title": title, "time": "2026-12-24T10:00:00Z", "summary": "It stopped.", "sections": []})
            if not self.silent:
                self.send(title, 0, 9999)
        elif reports and self.each_start:
            self.send(ec.STOPPED_SAVING, 0, 9999)

    def page(self):
        return [] if self.not_on_the_page else self.v.crashes.reports

    def ssh(self, command):
        if command.startswith("systemctl is-active tgos-disk-watch.timer"):
            return 0, f"{'inactive' if self.no_timer else 'active'}\n0\n{'rw' if self.open else 'ro'}"
        if "sudo dmsetup load lab-dies" in command:
            self.stopped = not self.stays_writable
            self.noted = self.stopped and not self.no_note
            mark = f"{'tgos' if self.of_a_person else 'root'} 0" if self.noted else "stat: cannot statx '/boot/tgos/read-only-1': No such file or directory"
            return 0, f"home: {'ro' if self.stopped else 'rw'}\nmark: {mark} after 201 s\nboot: {'rw' if self.stays_open else 'ro'}\nrefused: {int(self.refused)}"
        if command.startswith("sudo ls -A /boot/tgos"):
            return 0, "read-only-1" if self.keeps_the_note else ""
        return super().ssh(command)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"no_timer": True}, "TGOS looks every few minutes"), ({"open": True}, "nobody can write to /boot"), ({"stays_writable": True}, "btrfs makes the home folders read-only"), ({"no_note": True}, "noted it on /boot"),
    ({"of_a_person": True}, "noted it on /boot"), ({"stays_open": True}, "/boot is as it was"), ({"refused": True}, "SELinux refused TGOS nothing"), ({"says_freeze": True}, "one report"), ({"silent": True}, "the desktop has taken the urgent message"),
    ({"not_drawn": True}, "the desktop has taken the urgent message"), ({"not_on_the_page": True}, "the page Problems shows it"), ({"keeps_the_note": True}, "the note on /boot is gone"), ({"each_start": True}, "says nothing more")])
def test_the_lab_sees_a_disk_that_stopped_saving_and_is_told_of_wrongly(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = DiskStops(v, monkeypatch, **change)
    finds("a-disk-that-stopped-saving-is-told-after-the-restart", v.disks, change, says)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"no_timer": True}, "the timer starts the check"), ({"says_it_of_a_healthy_disk": True}, "healthy disks are not told of"), ({"silent": True}, "the damaged file is told of"),
    ({"names_no_disk": True}, "the damaged file is told of"), ({"not_damaged": True}, "the damaged file is told of"), ({"each_time": True}, "is not told again"), ({"again_after_the_login": True}, "and nothing is said"),
    ({"forgets": True}, "after a restart the counts are still there"), ({"never_moves": True}, "the home folder lies on a third disk"), ({"stays_writable": True}, "makes the home folder read-only"),
    ({"no_word_of_it": True}, "the desktop has taken the urgent message"), ({"not_drawn": True}, "the desktop has taken the urgent message"), ({"two_orders": True}, "it is the only one"), ({"twice": True}, "it is the only one"), ({"lost": True}, "the help page's command opens it"), ({"not_copied": True}, "can still be copied"), ({"opens_as_usual": True}, "an ordinary mount can't open it")])
def test_the_lab_sees_a_disk_that_is_told_of_wrongly(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = SickDisk(v, monkeypatch, **change)
    finds("a-disk-that-had-errors-is-told-of", v.disks, change, says)


class BuiltIn:
    """Built-in drives, the folders that the start gives them, and a second Linux on one of them."""
    FAULTS = "stops_at_the_second", "one_folder_for_both", "forgets", "wakes_it", "silent", "names_one", "blames_nobody", "does_not_look", "stays_away"

    def __init__(self, v, **change):
        assert set(change) <= set(self.FAULTS), "a fault that this PC doesn't know"
        self.v, self.drives, self.order, self.known, self.mounted, self.journal, self.linux = v, {}, [], {}, {}, "", ""
        self.__dict__.update({fault: False for fault in self.FAULTS} | change)
        v.start = self.start

    def start(self, extra="", **kw):
        self.v.asked.append(("vm-start.sh", "--extra", extra))
        self.order = re.findall(r"serial=lab(\w+)", extra)
        self.restarted()

    def restarted(self):
        self.mounted, self.journal, taken = {}, "", set()
        self.known = {} if self.forgets else self.known
        for name in sorted((n for n in self.order if n in self.drives), key=lambda n: n not in self.known):
            label = self.drives[name]
            place = self.known.get(name) or (label if label not in taken or self.one_folder_for_both else f"{label}-0000000{len(taken)}")
            taken.add(place)
            self.known[name], self.mounted[name] = place, f"/run/media/system/{place}"
            if self.stops_at_the_second and len(self.mounted) == 1 and len(self.drives) > 1:
                break
        for name, label in {"asleep1": "Asleep", "asleep3": "Asleep-too"}.items() if self.linux else ():
            if self.linux == "wakes" and not self.stays_away or self.wakes_it:
                self.mounted[name] = f"/run/media/system/{label}"
            elif not self.silent and not (self.names_one and name == "asleep3"):
                self.journal += f"Skipping /dev/sdd1: another Linux on this PC is hibernated (/dev/sdd2) and may still use it.\n"

    def ssh(self, command):
        if made := re.search(r"-L (\w+) \$\{d\}1; sudo mount \$\{d\}1 /mnt; echo (\w+) ", command):
            self.drives[made[2]] = made[1]
        elif command == ec.WHERE_THEY_ARE:
            return 0, "\n".join(f"{name} {place}" for name, place in self.mounted.items())
        elif command == ec.SAYS_THE_DRIVES:
            return 0, self.journal + "success"
        elif command in (ec.SLEEPS, ec.WAKES):
            self.linux = "sleeps" if command == ec.SLEEPS else "wakes"
            return 0, "swsuspend" if command == ec.SLEEPS else "swap"
        elif "tgos-game-drives --vdf" in command:
            if "Asleep" in command:
                return 0, "PROBLEM: The folder is not there." + " It may still be using /dev/sdd1 (Asleep, 200M). Start the other Linux, shut it down, and start TGOS again." * (not self.blames_nobody)
            return 0, "PROBLEM: The folder is not there." + f" This library is now at \"{self.mounted.get('two')}/SteamLibrary\"." * (not self.does_not_look)
        elif "/run/media/system/Other/who" in command:
            return int("other" not in self.mounted), ""
        else:
            return None
        return 0, ""


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"stops_at_the_second": True}, "all three drives are mounted"), ({"one_folder_for_both": True}, "the other one has a folder of its own"), ({"forgets": True}, "each drive is where it was"),
    ({"wakes_it": True}, "nothing of the hibernated Linux is mounted"), ({"silent": True}, "the journal says why"), ({"names_one": True}, "the journal says why"), ({"blames_nobody": True}, "so does the check of the games drives"), ({"does_not_look": True}, "is found"),
    ({"stays_away": True}, "now its drives are mounted too")])
def test_the_lab_sees_built_in_drives_that_are_not_where_they_were(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = BuiltIn(v, **change)
    finds("built-in-drives-at-the-start", v.disks, change, says)


class Weeks(Told):
    """D-387: a daily update that fails, and the login that says so after two weeks, once a week at most."""
    FAULTS = "silent", "early", "each_time", "goes_on", "no_reason", "forgets", "gets_through"
    cut, first, last, told_on, why, note, held = False, None, None, None, "", ("none", "", ""), False

    def __init__(self, v, monkeypatch, **change):
        super().__init__(v, monkeypatch, **change)
        v.clock, v.served, self.makes_up = self.begun, "good", True          # what the case before this one left at the address

    def login(self):
        """`v.clock` is the PC's own: the days pass there. Bazzite's setup at the login switches the time service on, unless it's masked."""
        if not self.held:
            self.v.clock = self.begun
        today, self.note = self.v.clock, ("none", "", "")
        if self.makes_up:
            self.runs_now()
        failing = self.first is not None or self.goes_on and self.told_on is not None
        if self.silent or not failing or self.last - (self.first or 0) < (7 if self.early else 14) * 86400 - 3600 or not self.each_time and self.told_on is not None and today - self.told_on < 7 * 86400:
            return
        self.told_on, self.note = today, ("no_updates", 2, "" if self.no_reason else "the update server couldn't be reached")
        self.send("The daily update hasn't worked for 2 weeks", 10)

    def runs_now(self):
        self.last, self.why = self.v.clock, "server" if self.cut and not self.forgets else ""
        self.first = (self.first if self.first is not None else self.last) if self.cut else None
        self.v.next = self.v.next if self.cut else self.v.served

    def ssh(self, command):
        if "sed -i 's/^10.0.2.2 /127.0.0.1 /' /etc/hosts" in command:
            self.cut, self.makes_up = not self.gets_through, "[Timer]\nPersistent=false\n" not in command
        elif "s/^127.0.0.1 registry/10.0.2.2 registry/' /etc/hosts" in command:
            self.cut = False
        elif command == "sudo systemctl mask --now chronyd.service systemd-timesyncd.service":
            self.held = True
        elif command == "date +%s":
            return 0, str(int(self.v.clock))
        elif "/dev/tcp/registry.tgos.lab/5000" in command:
            return 0, "Connection refused" if self.cut else ""
        elif "systemctl start uupd.service" in command:
            self.runs_now()
            return 0, "exit 0"
        elif command.startswith("sudo jq -r '\"why=\" + .why'"):
            return 0, f"why={self.why}"
        elif command == ec.THE_LOGINS_NOTE:
            return 0, " | ".join(map(str, self.note)).strip()
        else:
            return super().ssh(command)
        return 0, ""


class SignatureRule:
    """D-388: the image's rule comes back at the next start, and it refuses what TGOS didn't sign. The lab's own address has a rule of the lab's."""
    FAULTS = "stays_empty", "loses_the_file", "lets_all_in", "takes_unsigned", "takes_any_key", "refuses_all", "says_nothing", "has_no_rule", "still_loads"
    OURS = {"ghcr.io/tgos-lab": [{"type": "sigstoreSigned", "keyPath": "/etc/pki/containers/tgos.pub"}]}

    def __init__(self, v, **change):
        assert set(change) <= set(self.FAULTS)
        self.__dict__.update(dict.fromkeys(self.FAULTS, False) | change)
        self.v, self.rule, self.kept, self.said, self.mirror, self.trust = v, self.whole(), "", "", False, True

    def whole(self):
        return {"default": [{"type": "insecureAcceptAnything" if self.lets_all_in else "reject"}], "transports": {"docker": self.OURS}}

    def restarted(self):
        if self.rule is None and not self.stays_empty:
            self.rule, self.kept, self.trust = self.whole(), "" if self.loses_the_file else "600 root root 0", False
            self.said = "" if self.says_nothing else f"tgos-update-rule: {ec.RULE} is damaged (it is empty)\ntgos-update-rule: put back the rule that updates must be signed"

    def ssh(self, command):
        if command.startswith(f"sudo truncate -s 0 {ec.RULE}"):
            self.rule = None
            return 0, "" if self.still_loads else f'time="x" level=fatal msg="Error loading trust policy: invalid policy in \\"{ec.RULE}\\": unexpected end of JSON input"'
        if command == f"sudo cat {ec.RULE}":
            return 0, json.dumps(self.rule) if self.rule else ""
        if command == f"sudo cat {ec.OF_THE_IMAGE}":
            return (1, "cat: No such file or directory") if self.has_no_rule else (0, json.dumps(self.OURS))
        if command == f"sudo stat -c '%a %U %G %s' {ec.RULE}.damaged":
            return (0, self.kept) if self.kept else (1, "stat: cannot statx: No such file or directory")
        if command.endswith("-u tgos-update-rule.service"):
            return 0, self.said
        if "/registries.conf.d/60-tgos-lab.conf" in command:
            self.mirror = " tee " in command
            assert not self.mirror or 'prefix = "ghcr.io/tgos-lab"' in command and f'location = "{ec.REGISTRY}"' in command
        elif found := re.search(r"bootc switch --enforce-container-sigpolicy ghcr.io/tgos-lab/(\S+):edge-good", command):
            assert self.mirror
            if self.takes_unsigned if found[1] == "tgos-unsigned" else self.takes_any_key:
                self.v.next = "good"
                return 0, "Queued for next boot"
            return 1, "Source image rejected: A signature was required, but no signature exists" if found[1] == "tgos-unsigned" else "cryptographic signature verification failed: invalid signature when validating ASN.1 encoded signature"
        elif "systemctl start uupd.service" in command and (self.refuses_all or ("image-update-test.sh", "guest-trust") not in self.v.asked):
            return 0, "exit 0"
        else:
            return None
        return 0, ""


def finds(name, stand_in, change, says):
    """The case NAME passes on a healthy PC, and on one with this fault it names SAYS."""
    bad = failures(stand_in.v, name)
    assert not bad if says is None else any(says in x for x in bad), (change, bad)


@pytest.mark.parametrize("name, fault, says", [
    *(("a-security-chip-that-linux-cannot-use", *x) for x in ((None, None), ("loops", "comes to rest at start 8 (3)"), ("gives_up", "comes to rest at start 2 (3)"), ("ignores_the_choice", "chosen by hand: the PC comes to rest at start 1 (2)"), ("ostree_last", "as after an installation from the ISO"), ("goes_back", "the next start is General mode again"), ("tells_nothing", "`tgos mode status` says why"),
                                                               ("goes_on", "it runs in General mode"), ("met", "tgos status says not met"), ("keeps_general", "nothing is chosen for the next start anymore"), ("names_boot", "only /etc/fstab names /boot"), ("forgets", "it is noted that the chip recorded this version's start"),
                                                               ("no_words", "the start that ends says why"), ("waits", "waits for the chip for 10 s only"), ("no_reason", "says why this is General mode (silent)"),
                                                               ("slow", "it takes 236 s"), ("has_a_chip", "Linux has none"))),
    *(("an-update-that-cannot-use-the-chip", *x) for x in ((None, None), ("keeps_the_update", "the update's four starts end"), ("names_boot", "only /etc/fstab names /boot"), ("silent_tries", "each of the four says so"), ("one_silent_try", "each of the four says so"),
                                                            ("forgets", "before the update: it is noted"))),
    *(("an-update-that-cannot-use-the-chip-and-starts-in-general-mode", *x) for x in ((None, None), ("never_tried", "General mode doesn't stay in it"), ("keeps_the_update", "the update's four starts end"), ("silent_tries", "each of the four says so"))),
    *(("a-chip-that-stops-with-an-update-under-a-menu-of-grub2-mkconfig", *x) for x in ((None, None), ("over_the_choice", "the PC comes to rest at start 27 (7)"), ("same_menu", "the boot menu is the one that this case needs"), ("goes_back", "the next start is General mode again"))),
    *(("a-chip-that-stops-with-an-update-under-a-menu-that-does-not-count", *x) for x in ((None, None), ("waits_for_the_count", "the PC comes to rest at start 21 (3)"), ("same_menu", "the boot menu is the one that this case needs"))),
    *(("an-old-version-without-a-chip-gets-the-repair", *x) for x in ((None, None), ("loops", "the PC comes to rest"), ("counts", "the PC comes to rest"), ("goes_back", "the next start is General mode again"))),
    *(("a-security-chip-that-stops-answering", *x) for x in ((None, None), ("no_words", "it says so, and what comes next: TGOS tries one more time"), ("no_restart", "ends with a restart"), ("loops", "the PC comes to rest"), ("no_reason", "says why this is General mode (refused)"),
                                                              ("gives_up", "what comes next: TGOS tries one more time"), ("always_refused", "what comes next: TGOS starts in General mode instead"),
                                                              ("starts_the_system", "nothing of the system was started"), ("keeps_general", "nothing is chosen for the next start anymore")))])
def test_the_lab_sees_a_pc_that_does_not_cope_with_a_silent_chip(name, fault, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    now = [time.time()]
    monkeypatch.setattr(ec.time, "time", lambda: now[0])
    monkeypatch.setattr(ec.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    if ec.CASES[name][4]:
        v.now = v.next = v.last = "before"
    v.disks = SilentChip(v, monkeypatch, **({fault: True} if fault else {}))
    finds(name, v.disks, fault, says)


@pytest.mark.parametrize("took, typed, ok", [
    ("1.577s (kernel) + 11.794s (initrd) + 28.593s (userspace) = 41.965s", False, True),                 # a new installation, 2026-12-29
    ("1.603s (kernel) + 54.269s (initrd) + 27.070s (userspace) = 1min 22.943s", True, True),             # the same with an encrypted disk: the password came after a minute, and the check called it a wait for the chip
    ("1.603s (kernel) + 54.269s (initrd) + 27.070s (userspace) = 1min 22.943s", False, False),
    ("900ms (kernel) + 1min 31.794s (initrd) + 17.070s (userspace) = 1min 49.764s", True, False),        # 90 s in the initramfs, and only after it
    ("900ms (kernel) + 54.269s (initrd) + 1min 37.070s (userspace) = 2min 32.239s", True, False),
    ("", True, False), ("", False, False)])
def test_a_password_that_is_typed_is_no_wait_for_the_chip(took, typed, ok):
    said = f"Startup finished in {took} \ngraphical.target reached after 27.069s in userspace." if took else "Bootup is not yet finished"
    assert ec.waits_ten_seconds(said, typed) == (ok, took or "no times")


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"of_the_start": True}, "its time is that of the end"), ({"no_steps": True}, "what to do in 0 steps"), ({"other_words": True}, "it says so in words"), ({"says_so": True}, "no message came"), ({"slow": True}, "the program that wrote it took 20.0 s"),
    ({"blind": True}, "it could read the journal"), ({"refused": True}, "SELinux refused none of it"), ({"not_on_the_page": True}, "the page Problems shows it"), ({"no_report": True}, "ended early: no report"), ({"calls_a_restart_one": True}, "an ordinary restart leaves no report")])
def test_the_lab_sees_what_is_wrong_after_a_pc_went_off(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = WentOff(v, monkeypatch, **change)
    finds("a-pc-that-goes-off-without-a-word", v.disks, change, says)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"no_window": True}, "a window fills the screen"), ({"not_held": True}, "a window fills the screen"), ({"shows_over_it": True}, "nothing is on the screen but the window"), ({"sends_at_once": True}, "for half a minute nothing is sent"),
    ({"notes_at_once": True}, "nothing is noted as told"), ({"gives_up": True}, "both programs wait"), ({"never": True}, "there is a message on the screen"), ({"late": True}, "there is a message on the screen"), ({"twice": True}, "each was sent once"),
    ({"short": True}, "one leaves the screen after about a minute"), ({"both_leave": True}, "one leaves the screen after about a minute"), ({"both_stay": True}, "one leaves the screen after about a minute"), ({"notes_nothing": True}, "both are noted as told"),
    ({"draws": False}, "there is a message on the screen"), ({"told_before": True}, "nothing has been told in this start"), ({"still_there": True}, "have ended")])
def test_the_lab_sees_a_message_over_a_game_and_one_that_never_comes(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = FullScreen(v, monkeypatch, **change)
    finds("a-notice-waits-for-a-full-screen-program", v.disks, change, says)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"silent": True}, "one message on the screen says so"), ({"no_reason": True}, "one message on the screen says so"), ({"twice": True}, "one message on the screen says so"), ({"draws": False}, "one message on the screen says so"),
    ({"stays": 9999}, "it leaves the screen by itself"), ({"again_later": True}, "none came a second time"), ({"not_on_the_page": True}, "the page Problems shows the same")])
def test_the_lab_sees_what_a_player_is_not_told(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = ClosedGames(v, monkeypatch, **change)
    finds("what-a-player-is-told-when-a-game-closes", v.disks, change, says)


@pytest.mark.parametrize("case, change, says", [
    ("a-program-that-crashes", {}, None), ("a-program-that-crashes", {"silent": True}, "one message on the screen tells of it"), ("a-program-that-crashes", {"kde_too": True}, "one message on the screen tells of it"),
    ("a-program-that-crashes", {"twice": True}, "one message on the screen tells of it"), ("a-program-that-crashes", {"draws": False}, "one message on the screen tells of it"), ("a-program-that-crashes", {"no_watcher": True}, "the watcher runs"),
    ("a-program-that-crashes", {"each_time": True}, "crashes a second time: no message from anybody"), ("a-program-that-crashes", {"tells_a_part": True}, "a part of a program crashes"), ("a-program-that-crashes", {"tells_leaving": True}, "a program had finished"),
    ("a-program-that-crashes", {"tells_the_ended": True}, "a program is ended from outside"), ("a-program-that-crashes", {"tells_the_closed": True}, "the system closes a program"), ("a-program-that-crashes", {"tells_the_background": True}, "runs in the background"),
    ("a-program-that-crashes", {"tells_the_other_account": True}, "a program of another account"), ("a-program-that-crashes", {"wrong_editor": True}, "KDE's editor crashes, and one message tells of it"), ("a-program-that-crashes", {"locks_itself": True}, "the same program crashes a second time: the screen was open"), ("a-program-that-crashes", {"again_after_the_start": True}, "after a restart nothing of it is told again"), ("a-program-that-crashes", {"loses_reports": True}, "the page Problems has the crashes"),
    ("a-program-that-crashes", {"keeps_the_command": True}, "no report holds a program's command line"), ("a-program-that-crashes", {"no_record": True}, "the system has 1 record of a crash of lab-tool"), ("a-program-that-crashes", {"no_compiler": True}, "ended early: the lab's program"),
    ("a-program-that-crashes", {"blind_to_a_flatpak": True}, "is started again at once, and one message tells of it"),
    ("logged-out-and-in-again", {}, None), ("logged-out-and-in-again", {"tells_the_logout": True}, "after the login nothing tells of a crash"), ("logged-out-and-in-again", {"stays_logged_in": True}, "the person has logged out and in again"),
    ("logged-out-and-in-again", {"falls_silent": True}, "a program that crashes in the new session is told"), ("logged-out-and-in-again", {"no_record": True}, "the system has 1 record of a crash of lab-tool"),
    ("a-part-of-the-desktop-crashes", {}, None), ("a-part-of-the-desktop-crashes", {"silent": True}, "plasmashell crashed, and one message"), ("a-part-of-the-desktop-crashes", {"kde_too": True}, "Xwayland crashed, and one message"),
    ("a-part-of-the-desktop-crashes", {"wrong_part": True}, "plasmashell crashed, and one message"), ("a-part-of-the-desktop-crashes", {"stays_away": True}, "it runs again"), ("a-part-of-the-desktop-crashes", {"twice": True}, "kwin_wayland crashed, and one message"),
    ("a-launcher-that-writes-its-log-in-another-way", {}, None), ("a-launcher-that-writes-its-log-in-another-way", {"blind_without_the_log": True}, "game 570 crashes, and there is no log at all"),
    ("a-launcher-that-writes-its-log-in-another-way", {"calls_the_end_a_crash": True}, "game 730 ends without an error"), ("a-launcher-that-writes-its-log-in-another-way", {"no_times": True}, "says that the times are the system's")])
def test_the_lab_sees_a_crash_that_is_told_wrongly(case, change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Crashing(v, monkeypatch, **change)
    finds(case, v.disks, change, says)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"shows_at_the_lock": True}, "while the screen is locked: no message from anybody"), ({"never": True}, "once the screen is open the notice comes"), ({"keeps_none": True}, "its notice is kept: 0"),
    ({"still_waits": True}, "so nothing waits anymore: 1"), ({"loses_at_the_logout": True}, "the next login has the notice"), ({"loses_at_the_restart": True}, "the login after the restart has the notice"),
    ({"without_when": True}, "it says when that was"), ({"tells_twice": True}, "the next login has the notice"), ({"again_later": True}, "after one more restart nothing is told again"), ({"other_seconds": True}, "in seconds"),
    ({"stays_locked": True}, "`loginctl unlock-sessions`"), ({"stays_logged_in": True}, "the person has logged out and in again"), ({"no_record": True}, "the system has 1 record of a crash"), ({"loses_reports": True}, "the page Problems has all three"),
    ({"no_compiler": True}, "the lab's program cannot be built")])
def test_the_lab_sees_a_notice_that_nobody_gets_to_see(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Unseen(v, monkeypatch, **change)
    finds("a-notice-that-nobody-saw", v.disks, change, says)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"silent": True}, "the next login has something to say"), ({"early": True}, "day 15: the login says nothing"), ({"each_time": True}, "the login after that one: the login says nothing"), ({"goes_on": True}, "day 23: the login says nothing"),
    ({"no_reason": True}, "the next login has something to say"), ({"forgets": True}, "on the first day the daily update fails"), ({"gets_through": True}, "the server refuses every connection"), ({"draws": False}, "one message on the screen says so")])
def test_the_lab_sees_weeks_without_an_update_that_nobody_is_told_of(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = Weeks(v, monkeypatch, **change)
    finds("weeks-without-an-update", v.disks, change, says)


@pytest.mark.parametrize("change, says", [
    ({}, None), ({"stays_empty": True}, "TGOS's rule is back"), ({"loses_the_file": True}, "the empty file is kept beside it"), ({"lets_all_in": True}, "what no rule names is refused"), ({"takes_unsigned": True}, "a version without a signature is refused"),
    ({"takes_any_key": True}, "a version with another key's is refused"), ({"refuses_all": True}, 'the update "good" is loaded'), ({"says_nothing": True}, "the journal says so"), ({"has_no_rule": True}, "ended early: this version has no rule"),
    ({"still_loads": True}, "with the empty file nothing can be loaded")])
def test_the_lab_sees_a_signature_rule_that_does_not_come_back(change, says, tmp_path, monkeypatch):
    without_a_vm(tmp_path, monkeypatch)
    v = Dry(tmp_path)
    v.disks = SignatureRule(v, **change)
    finds("a-damaged-signature-rule", v.disks, change, says)


def test_a_message_is_told_from_the_bars_clock_and_from_small_changes(tmp_path, monkeypatch):
    """Of the picture only the right half above the bar counts, and there only lines of which an eighth of the screen's width is new."""
    v = ec.Vm(ec.Report(tmp_path / "case.txt"))
    v.dir, dark, light = tmp_path, b"\x10\x10\x20", b"\xf0\xf0\xf0"
    (tmp_path / "logs").mkdir()

    def shows(*parts, wide=80, high=200):
        rows = [[dark] * wide for _ in range(high)]
        for x, y, w, h in parts:
            for row in rows[y:y + h]:
                row[x:x + w] = [light] * w
        monkeypatch.setattr(v, "qmp", lambda command, filename: Path(filename).write_bytes(b"P6\n%d %d\n255\n" % (wide, high) + b"".join(b"".join(r) for r in rows)))
    shows((50, 20, 8, 3))
    before = v.screen()
    assert before[:2] == (80, 200) and v.message(before) == 0
    for parts, lines in ((((55, 60, 20, 90),), 90), (((55, 60, 20, 70), (55, 135, 20, 40)), 110), (((0, 0, 40, 200),), 0), (((40, 180, 40, 20),), 0), (((60, 60, 9, 90),), 0), (((60, 60, 10, 90),), 90), (((0, 0, 80, 200),), 180)):
        shows((50, 20, 8, 3), *parts)
        assert v.message(before) == lines, parts
    shows(wide=100)
    with pytest.raises(ec.Failed, match="80x200 points and has 100x200"):
        v.message(before)


def test_the_two_notes_of_the_lab_are_ones_that_tgos_reads(tmp_path, monkeypatch):
    """Root's stand-ins for a crash and an update bring the titles that the case waits for, in TGOS's own words."""
    from tgos.dashboard import notice, sources
    (tmp_path / "problems").mkdir()
    program = ec.TWO_ARE_DUE.replace("/var/lib/tgos/problems", str(tmp_path / "problems")).replace("/run/tgos", str(tmp_path))
    name = subprocess.run([sys.executable, "-I", "-"], input=program, capture_output=True, text=True, check=True).stdout.strip()
    note = json.loads((tmp_path / "update-notice.json").read_text())
    assert note["boot_id"] == sources.local_boot_id() and notice.update_notice_for(note).title == "TGOS was updated to 0.0.2"

    def read(path):
        return json.loads(Path(path).read_text()), "", ""
    assert [c["id"] for c in notice.crashes(tmp_path / "problems", read)] == [name]
    told = []
    notice.crash_main(tmp_path / "home", {}, found=lambda: notice.crashes(tmp_path / "problems", read), version=lambda: "0.0.2", stopped=lambda: False, show=lambda what, **_: told.append(what.title) or True)
    assert told == [ec.HAD_TO_RESTART]


def test_the_lines_about_three_games_bring_the_messages_that_the_lab_waits_for(tmp_path, monkeypatch):
    """The stand-ins write Steam's log here as they do in the VM; the kernel's line about the memory and systemd's record of the crash are those of the case."""
    from test_why_game import journal
    from tgos import whygame
    (tmp_path / "bin").mkdir()
    for program, does in (("systemd-run", 'while [[ $1 == --* ]]; do shift; done; exec "$@"'), ("sudo", 'exec "$@"'), ("tee", f"cat >>{tmp_path}/kmsg")):
        (tmp_path / "bin" / program).write_text(f"#!/bin/bash\n{does}\n")
        (tmp_path / "bin" / program).chmod(0o755)
    monkeypatch.setattr(graphics, "can_read", lambda: True)
    env, log = {**os.environ, "HOME": str(tmp_path), "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"}, tmp_path / ".local/share/Steam/logs/gameprocess_log.txt"
    for n, (app, seconds, crashes, title, _) in enumerate(ec.GAMES_THAT_CLOSE, 1):
        game = subprocess.Popen(["bash", "-c", f"set -- {n} {min(seconds, 60) if seconds > 60 else 2} {crashes} {app}\n{ec.PLAYS}"], env=env, stderr=subprocess.DEVNULL)
        kernel = []
        if seconds > 60:
            for _ in range(100):
                if log.exists() and f"AppID {app} adding PID" in log.read_text():
                    break
                time.sleep(0.05)
            subprocess.run(["bash", "-c", ec.OUT_OF_MEMORY], env=env, check=True, capture_output=True)
            kernel = [(int(time.time()), (tmp_path / "kmsg").read_text().strip().removeprefix("<3>"))]
        assert game.wait(20) == 0
        at, pid = re.findall(rf"\[(.*)\] AppID {app} adding PID (\d+)", log.read_text())[-1]
        began = int(time.mktime(time.strptime(at, "%Y-%m-%d %H:%M:%S")))
        told = []
        whygame.check(f"steam-{app}-{began}", tmp_path, tell=lambda problem, *a: told.append(problem.title), run=journal(*([(int(pid), 11, "", int(time.time()))] if crashes else []), kernel=kernel))
        assert len(told) == 1 and re.fullmatch(title, told[0]), (told, log.read_text())


STOPPED = "a-start-whose-files-have-no-fs-verity-yet", "a-start-after-a-walk-that-stopped", "an-update-during-the-first-walk", "a-start-with-single-files-without-fs-verity"
AS_BEFORE = {"requires": lambda mark: True}                                                    # as before D-214


@pytest.mark.parametrize("name, change, bad", [
    (STOPPED[0], {}, 0),
    (STOPPED[0], {"waits": False}, 4),
    (STOPPED[0], {"requires": lambda mark: False}, 8),                                         # every start is well
    (STOPPED[0], {"beside": "inactive\nactive"}, 8), (STOPPED[0], {"beside": ""}, 8), (STOPPED[0], {"beside": "active\ninactive"}, 8),
    (STOPPED[3], {}, 0),
    (STOPPED[3], {"waits": False}, 2),
    (STOPPED[3], {"requires": lambda mark: False}, 4),
    (STOPPED[3], {"takes": False}, 4),
    (STOPPED[1], {}, 0),
    (STOPPED[1], AS_BEFORE, 3),
    (STOPPED[1], {"swap": ""}, 3),
    (STOPPED[1], {"takes": False}, 2),                                                         # the files have fs-verity after all, so nothing was tried
    (STOPPED[1], {"beside": "active\ninactive"}, 3),
    (STOPPED[2], {}, 0),
    (STOPPED[2], AS_BEFORE, 14),
    *((STOPPED[2], AS_BEFORE | {"as_it_came": x}, 14) for x in ("80", "b0", "b8", "f0")),      # no wait in these, and no login of the update
    (STOPPED[2], {"letter": "-"}, 14), (STOPPED[2], {"letter": "S"}, 14), (STOPPED[2], {"letter": "TS"}, 14), (STOPPED[2], {"as_it_came": "g"}, 14)])
def test_the_cases_of_the_stopped_walk_see_a_start_that_waits(name, change, bad, tmp_path):
    v = Dry(tmp_path)
    v.disks, v.rounds = StoppedWalk(**change), 14
    ec.CASES[name][0](v)
    assert v.r.bad == bad and v.r.good >= 1
    assert {x[1] for x in v.asked if x[0] == "revert"} == {"installed"}                          # in the other snapshot the walk has been through


@pytest.mark.parametrize("name", STOPPED)
def test_an_update_that_is_not_loaded_ends_the_case(name, tmp_path):
    v = Dry(tmp_path)
    v.disks = StoppedWalk(loads=False)
    with pytest.raises(ec.Failed, match="without the update"):
        ec.CASES[name][0](v)
    assert v.r.bad == 1


@pytest.mark.parametrize("said, runs, ended", [
    ("login after 35 s; waited for: no device", "good", ec.UPDATE_RUNS), ("login after 195 s, at start 5; waited for: no device", "older", ec.OLDER_RUNS),
    ("login after 35 s; waited for: no device", "older", "a login, but *older"), ("login after 95 s, at start 2; waited for: no device", "good", "a login, not at the first start, but *good"),
    ("Kernel panic after 16 s; waited for: no device", "older", "Kernel panic"), ("neither login nor emergency shell after 720 s, and no new start; waited for: no device", "older", "neither login nor emergency shell")])
def test_a_login_of_the_version_before_is_not_one_of_the_update(said, runs, ended, tmp_path):
    v = Dry(tmp_path)
    v.now = v.next = runs
    assert ec.how_it_ended(v, said) == ended


WELL = """BdsDxe: starting Boot0004
] Job dev-zram0.device/start running (6s / 1min 30s)
] Job dev-ttyS0.device/start running (7s / 1min 30s)
[  OK  ] Finished systemd-user-sessions.service - Permit User Sessions.
TGOS (Bazzite-based)
Kernel 7.3.9-ogc1.1.fc45.x86_64 on x86_64 (ttyS0)

tgos-lab login: """


WAITS = WELL.split("[  OK")[0].replace("(6s", "(1min 28s")


@pytest.mark.parametrize("console, came, waited, long", [
    ({2: WELL}, "login", "dev-zram0.device 6 s, dev-ttyS0.device 7 s", False),
    ({2: WELL.split("[  OK")[0], 41: WELL.split("7s / 1min 30s)")[1]}, "login", "dev-zram0.device 6 s, dev-ttyS0.device 7 s", False),
    ({2: WELL.replace("] Job", "] Job dev-zram0.device/start running (1min 2s / 1min 30s)\n] Job", 1).replace("(6s", "(1min 28s")}, "login", "dev-zram0.device 88 s, dev-ttyS0.device 7 s", True),
    ({2: WAITS + "\n] Job dev-zram0.device/start running (3s / 1min 30s)\ntgos-lab login: "}, "login", "dev-zram0.device 88 s, dev-ttyS0.device 7 s", True),      # it waits for it twice
    ({2: WELL.split("[  OK")[0], 60: "] Job dev-zram0.device/start running (59s / 1min 30s)\ntgos-lab login: "}, "login", "dev-zram0.device 59 s, dev-ttyS0.device 7 s", False),
    ({2: WELL.replace("(6s / 1min 30s)", "(14min 31s / 15min)").split("[  OK")[0]}, "neither login nor emergency shell", "dev-zram0.device 871 s, dev-ttyS0.device 7 s", True),
    ({2: WELL.replace("(6s", "(1min").split("[  OK")[0], 90: "You are in emergency mode. After logging in"}, "You are in emergency mode", "dev-zram0.device 60 s, dev-ttyS0.device 7 s", True),
    ({2: WELL.replace("zram0", "ttyS1").replace("(6s", "(1min 28s")}, "login", "dev-ttyS1.device 88 s, dev-ttyS0.device 7 s", False),
    ({2: WAITS, 110: "BdsDxe: loading Boot0004\n" + WELL}, "login", "dev-zram0.device 88 s, dev-ttyS0.device 7 s", True),                                       # the wait is in the first of two starts
    ({2: WELL.split("] Job")[0], 14: "[    4.3] Kernel panic - not syncing: Attempted to kill init!"}, "Kernel panic", "no device", False),
    ({2: WELL.split("] Job")[0] + "tgos-lab login: "}, "login", "no device", False),
    ({}, "neither login nor emergency shell", "no device", False)])
def test_the_console_says_how_a_start_went(console, came, waited, long, tmp_path, monkeypatch):
    """What `restart_and_watch` reads is what `console` makes of the serial line, which keeps no blank at the end: a login prompt has to be found there. CONSOLE: what comes when, in seconds after
    the restart. The log keeps what earlier starts said."""
    clock, v = [1000.0], Dry(tmp_path)
    v.console = ec.Edge.console.__get__(v)
    serial, due = tmp_path / "logs/serial.log", {}
    serial.write_text("BdsDxe: starting Boot0004\n] Job dev-zram0.device/start running (1min 11s / 1min 30s)\ntgos-lab login: ")

    def sleep(seconds):
        clock[0] += seconds
        for at in [x for x in due if x <= clock[0]]:
            serial.write_text(serial.read_text() + "\x1b[0;1;31m" + due.pop(at).replace("] Job", "]\x1b[0m Job", 1))
    monkeypatch.setattr(ec.time, "sleep", sleep)
    monkeypatch.setattr(ec.time, "time", lambda: clock[0])
    v.ssh = lambda command, *a, **kw: (0, "") if due.update({clock[0] + at: text + "\n" for at, text in console.items()} if command == "sudo systemctl reboot" else {}) is None else None
    said = ec.Edge.restart_and_watch(v, 200)
    starts = sum(x.count("starting") for x in console.values())
    assert said.startswith(came + " after ") and said.endswith("waited for: " + waited) and ec.waits(said) == long and (", at start 2;" in said) == (starts == 2) and (", and no new start" in said) == (not starts)
    assert not due and (came == "login" or clock[0] < 1330)
    assert len(v.starts(2)) == starts and all(len(x.splitlines()) <= 2 for x in v.starts(2))


def test_a_slower_vm_may_wait_longer(monkeypatch):
    monkeypatch.setattr(ec, "SLOWER", 10)
    assert not ec.waits("login after 330 s; waited for: dev-zram0.device 70 s") and ec.waits("login after 1300 s; waited for: dev-zram0.device 880 s")


def test_a_pc_that_says_nothing_of_the_six_files_ends_the_case(tmp_path):
    v = Dry(tmp_path)
    with pytest.raises(ec.Failed, match="without the update|no answer about the six files"):
        ec.CASES["a-start-whose-files-have-no-fs-verity-yet"][0](v)
    with pytest.raises(ec.Failed, match="no answer about the six files"):
        ec.lacks("; ".join(["/usr/lib/x is b5240572, has fs-verity"] * 5))


def stopped_walk(tmp_path, *words):
    """AS_A_STOPPED_WALK_LEFT_IT on a made-up repository. fs-verity belongs to a file's inode, so a list of inodes stands for it. The walk that goes on gives one file more at each look."""
    top, deployments, verity = tmp_path / "objects", tmp_path / "deploy", tmp_path / "verity"
    walk = subprocess.Popen(["sleep", "100"]) if words[0] == "pause" else None
    code = ec.AS_A_STOPPED_WALK_LEFT_IT
    for real, here in (("/sysroot/ostree/repo/objects", top), ("/sysroot/ostree/deploy/default/deploy", deployments), ("/usr/libexec/tgos/tgos-verity-migrate", REPO / "image/files/usr/libexec/tgos/tgos-verity-migrate")):
        assert real in code
        code = code.replace(real, str(here))
    stand_in = f"""
from pathlib import Path
import os
kept = Path({str(verity)!r})
def enable(fd, name):
    inode = str(os.stat(name, dir_fd=fd).st_ino)
    if inode in kept.read_text().split():
        return "had"
    kept.write_text(kept.read_text() + inode + " ")
    return "enabled"
walk.enable_verity, walk.writable_sysroot = enable, lambda run: None
walk.verity_state = lambda path: "enabled" if str(os.stat(path).st_ino) in kept.read_text().split() else "missing"
stopped = []
def goes_on(seconds):
    if stopped:                                            # it has its signal, but the kernel may not have stopped it yet
        return sleeps(seconds)
    kept.write_text(kept.read_text() + str(next(i for _, i in objects if str(i) not in kept.read_text().split())) + " ")
sleeps, time.sleep = time.sleep, goes_on
def systemctl(argv, **kw):
    if argv == ["systemctl", "show", "-P", "MainPID", "tgos-verity-migrate.service"]:
        return really(["echo", "{walk.pid if walk else 0}"], **kw)
    if argv == ["systemctl", "kill", "--signal=SIGSTOP", "tgos-verity-migrate.service"]:
        print(*argv)
        stopped.append(True)
        return really(["kill", "-STOP", "{walk.pid if walk else 0}"], **kw)
    assert argv == ["sync"] or argv[0] == "cp", argv
    return really(argv, **kw)
really, subprocess.run = subprocess.run, systemctl
"""
    assert code.count("loader.exec_module(walk)\n") == 1
    code = code.replace("loader.exec_module(walk)\n", "loader.exec_module(walk)\n" + stand_in)
    done = subprocess.run([sys.executable, "-I", "-", *words], input=code, capture_output=True, text=True)
    if walk:
        walk.kill()
        walk.wait()
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_an_update_gets_the_state_of_a_stopped_walk(tmp_path):
    names = [hashlib.sha256(str(i).encode()).hexdigest() for i in range(400)]
    file = {name: tmp_path / "objects" / name[:2] / f"{name[2:]}.file" for name in names}
    for name, path in file.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(name)
    (tmp_path / "verity").write_text("")
    paths = "usr/lib64/libgcc_s.so.1", "usr/lib/systemd/system-generators/zram-generator", *(f[1:] for f in (ec.FOR_UDEVD, ec.FOR_EMERGENCY, ec.FOR_SYSTEMD, ec.FOR_THE_TPM))
    six = [next(n for n in sorted(names) if n > least) for least in ("20", "40", "e0", "d0", "c0", "f0")]
    old, new = (tmp_path / "deploy" / f"{c * 64}.0" for c in "ab")
    for d in (old, new):
        for path, name in zip(paths, six):
            (d / path).parent.mkdir(parents=True, exist_ok=True)
            os.link(file[name], d / path)
        (d / ".ostree.cfs").write_text("")
        time.sleep(0.02)
    os.chmod(new / ".ostree.cfs", 0o644)                   # the newest
    says = lambda *there: "; ".join(f"/{p} is {n[:8]}, {'has fs-verity' if t else 'has none'}" for p, n, t in zip(paths, six, there))      # noqa: E731
    said = stopped_walk(tmp_path, "80", "with", "not-marked")
    left = sorted(n for n in names if n >= "80")
    assert says(True, True, False, False, False, False) in said and f"{len(left)} of 400 files, the first {left[0][:8]}" in said and "not possible: []" in said and ec.lacks(said) == [False, False, True, True, True, True]
    assert not os.stat(new / ".ostree.cfs").st_mode & 0o1000
    said = stopped_walk(tmp_path, "as-it-is", "with", "not-marked")
    assert f"{len(left)} of 400 files, the first {left[0][:8]}" in said and says(True, True, False, False, False, False) in said and "systemctl" not in said
    assert "not marked; the walk: -;" in said and not ec.the_walk_is_held(said)
    said = stopped_walk(tmp_path, "pause", "0.6", "not-marked", "1500")
    assert "systemctl kill --signal=SIGSTOP" in said and "without fs-verity: 161 of 400 files" in said and ec.the_walk_is_held(said)      # it looks at every second file
    with pytest.raises(AssertionError, match="the walk does not come to 0.9 of the files"):
        stopped_walk(tmp_path, "pause", "0.9", "not-marked", "0")
    left = sorted(names)[239:]
    said = stopped_walk(tmp_path, "80", "with", "marked", ec.FOR_SYSTEMD)
    assert says(True, True, False, False, True, False) in said and f"{len(left) - 1} of 400 files" in said and ec.lacks(said) == [False, False, True, True, False, True]
    assert os.stat(new / ".ostree.cfs").st_mode & 0o1000 and not os.stat(old / ".ostree.cfs").st_mode & 0o1000
    assert "the newest image: enabled, marked;" in said.replace("missing", "enabled") and ", marked;" in stopped_walk(tmp_path, "as-it-is", "with", "not-marked")     # what it is, not what was asked for


@pytest.mark.parametrize("files, first, without", [([ec.FOR_SYSTEMD], "c", [4]), ([ec.FOR_UDEVD], "e", [2]), ([ec.FOR_UDEVD, ec.FOR_EMERGENCY], "d", [2, 3]), ([ec.FOR_THE_TPM], "f", [5])])
def test_single_files_can_lose_their_fs_verity(files, first, without, tmp_path):
    test_an_update_gets_the_state_of_a_stopped_walk(tmp_path)
    assert not any(ec.lacks(stopped_walk(tmp_path, "g", "with", "marked")))
    assert "without fs-verity: 0 of 400 files, the first -;" in stopped_walk(tmp_path, "as-it-is", "with", "not-marked")
    said = stopped_walk(tmp_path, "g", "without", "marked", *files)
    assert f"{len(files)} of 400 files, the first {first}" in said and [i for i, x in enumerate(ec.lacks(said)) if x] == without


def test_a_stick_started_by_its_own_kernel_does_not_ask_for_the_first_place(tmp_path, monkeypatch):
    """QEMU gives a kernel that it starts itself the first place (bootindex 0), and does not start when a device has that number too."""
    cls = next(c for c in vars(ic).values() if isinstance(c, type) and "by_kernel" in vars(c))
    v = cls.__new__(cls)
    v.dir, v.work, v.iso, started = tmp_path, tmp_path, tmp_path / "x.iso", []
    monkeypatch.setattr(ic, "run", lambda *a, **k: Path(a[-1]).write_text("linux /x inst.stage2=hd:LABEL=TGOS quiet\n"))
    v.start = lambda extra, **k: started.append(extra)
    v.by_kernel("inst.text", "-no-reboot")
    assert "drive=stick" in started[0] and "bootindex" not in started[0] and "-no-reboot" in started[0] and "bootindex=0" in v.stick()


def test_a_web_server_of_a_case_ends_with_its_block():
    """Its thread went on after the case and asked the closed socket without a pause: the unit tests took half an hour in the place of minutes."""
    before = set(threading.enumerate())
    with pytest.raises(ZeroDivisionError), ec.a_web_server(ec.http.server.BaseHTTPRequestHandler) as server:
        assert [t for t in threading.enumerate() if t not in before], server
        1 / 0
    for t in set(threading.enumerate()) - before:
        t.join(5)
        assert not t.is_alive()


def test_every_question_about_the_screens_is_asked_inside_the_session():
    """`kscreen-doctor` says nothing without the session's own surroundings, and a command over SSH has none: the case about the console mode found no size to try, twice."""
    asked = [line.strip() for line in (REPO / "lab/edge-cases.py").read_text().split("\n") if re.search(r"(?<!systemd)\bkscreen-doctor\b", line) and not line.lstrip().startswith("#")]
    outside = [line for line in asked if "kscreen-doctor" in re.sub(r"systemd-run --user [^|;&]*?kscreen-doctor", "", line.split("  # ")[0])]
    assert len(asked) > 9 and not outside, outside
