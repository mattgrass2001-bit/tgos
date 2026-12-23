"""tgos-protected-hardening as a whole program: it must not report "ok" when the right CAP_SYS_RAWIO is still there, or when nothing shows that it is gone.

PM-2 reads /run/tgos/protected-hardening.json (docs/security-invariants.md; src/tgos/policy/checks.py, pm2_findings). Two of the facts in it are known to this program alone: whether a
process that systemd starts AFTER the change still gets the right, and what the kernel answered to a write to an IOMMU group's type. Until now the unit tests ran only pieces of the program
(its Python part, the search for earlier processes, the list of IOMMU groups), so ten of twelve decisions could be taken out of it and no test failed.

The real script runs here with its folders below a temporary one, and with stand-ins for systemctl and sysctl. Nothing of this machine is read or changed. The self-test, which systemd starts
as a process of its own, is the same script with the word --selftest: the whole-program tests write its answer for it, and it has a test of its own at the end. Not shown here: a refusal by
a kernel. A made-up folder takes every write of root; on a real PC it was "Permission denied" (docs/security-invariants.md, INV-13)."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "image/files/usr/libexec/tgos/tgos-protected-hardening"
WITH, WITHOUT = "000001ffffffffff", "000001fffffdffff"                         # a bounding set with and without bit 17, CAP_SYS_RAWIO
REFUSED = "refused group=1 error=Permission denied"

SYSTEMCTL = """#!/usr/bin/bash
root={root}
echo "$* LC_ALL=${LC_ALL:-}" >>"$root/asked"
case "$*" in
  daemon-reexec)
    # what systemd does with the drop-in that the script wrote: without the line it drops nothing
    grep -qsx 'CapabilityBoundingSet=~CAP_SYS_RAWIO' "$root"/run/systemd/system.conf.d/*.conf || exit 0
    [[ -e $root/reexec-fails ]] && exit 1
    [[ -e $root/pid1-keeps-it ]] || echo "CapBnd:	{without}" >"$root/proc/1/status"
    [[ -e $root/helpers-keep-it ]] || echo "4294836223	511" >"$root/proc/sys/kernel/usermodehelper/bset" ;;
  "start tgos-protected-selftest.service")
    [[ -e $root/selftest ]] && cat "$root/selftest" >"$root/run/tgos/protected-selftest.txt" ;;
esac
exit 0
"""
SYSCTL = """#!/usr/bin/bash
[[ -e {root}/sysctl-fails ]] && exit 1
[[ "$*" == "-q -w dev.tty.ldisc_autoload=0" ]] && echo 0 >{root}/proc/sys/dev/tty/ldisc_autoload
exit 0
"""


class PC:
    def __init__(self, root: Path, cmdline: str = "root=UUID=x tgos.mode=protected quiet"):
        self.root = root
        for d in ("proc/1", "proc/self", "proc/sys/kernel/usermodehelper", "proc/sys/kernel/random", "proc/sys/dev/tty", "run", "bin", "sys/kernel/iommu_groups/1/devices/0000:01:00.0/driver"):
            (root / d).mkdir(parents=True)
        self.put("proc/cmdline", cmdline + "\n")
        self.put("proc/1/status", f"Name:\tsystemd\nCapBnd:\t{WITH}\n")
        self.put("proc/sys/kernel/usermodehelper/bset", "4294967295\t511\n")
        self.put("proc/sys/kernel/random/boot_id", "11111111-2222-3333-4444-555555555555\n")
        self.put("proc/sys/dev/tty/ldisc_autoload", "1\n")
        self.put("sys/kernel/iommu_groups/1/type", "DMA\n")
        self.put("selftest", f"capbnd={WITHOUT}\nwrite={REFUSED}\n")
        for name, text in (("systemctl", SYSTEMCTL), ("sysctl", SYSCTL)):
            self.put(f"bin/{name}", text.replace("{root}", str(root)).replace("{without}", WITHOUT)).chmod(0o755)
        text = SCRIPT.read_text()
        self.script, places = re.subn(r"(?<![\w$}/])/(proc|run|sys)/", rf"{root}/\1/", text)
        code = "\n".join(line for line in self.script.splitlines() if not line.lstrip().startswith("#"))
        assert places >= 15 and not re.search(r"/(proc|run|sys)/", re.sub(re.escape(str(root)) + r"/\S*", "", code)), "the script would reach this machine's own files"

    def put(self, name: str, text: str | None = "") -> Path:
        """A file with TEXT; None takes it away."""
        f = self.root / name
        f.parent.mkdir(parents=True, exist_ok=True)
        f.unlink(missing_ok=True) if text is None else f.write_text(text)
        return f

    def bash(self, *words: str) -> subprocess.CompletedProcess:
        self.put("hardening", self.script)
        env = {"PATH": f"{self.root}/bin:{os.environ['PATH']}", "LANG": "de_DE.UTF-8"}
        return subprocess.run(["bash", str(self.root / "hardening"), *words], env=env, capture_output=True, text=True, timeout=60)

    def run(self) -> tuple[int, dict | None, str]:
        r = self.bash()
        out = self.root / "run/tgos/protected-hardening.json"
        return r.returncode, json.loads(out.read_text()) if out.exists() else None, r.stdout + r.stderr


@pytest.fixture
def pc(tmp_path):
    return PC(tmp_path)


def test_control_the_right_is_gone_everywhere_and_the_result_is_ok(pc):
    rc, doc, said = pc.run()
    assert rc == 0 and doc["result"] == "ok" and doc["problems"] == [], said
    lock = doc["iommu_type_lock"]
    assert lock["active"] is True and lock["pid1_capbnd_before"] == WITH and lock["pid1_capbnd_after"] == WITHOUT
    assert lock["usermodehelper_has_cap_sys_rawio"] == "no" and lock["self_test"]["iommu_type_write"] == REFUSED
    assert doc["dev.tty.ldisc_autoload"] == "0" and (pc.root / "proc/sys/dev/tty/ldisc_autoload").read_text() == "0\n"
    assert "[Manager]\nCapabilityBoundingSet=~CAP_SYS_RAWIO\n" in (pc.root / "run/systemd/system.conf.d/50-tgos-protected-mode.conf").read_text()
    # the commands' messages are read or shown: they are asked for in English, whatever the language of the PC is
    assert {line.rsplit(" ", 1)[1] for line in (pc.root / "asked").read_text().splitlines()} == {"LC_ALL=C"}


@pytest.mark.parametrize("change, why, active", [
    ({"pid1-keeps-it": ""}, "PID 1 still has CAP_SYS_RAWIO in its bounding set", False),
    ({"helpers-keep-it": ""}, "usermode-helper bounding set still contains CAP_SYS_RAWIO", True),
    ({"helpers-keep-it": "", "proc/sys/kernel/usermodehelper/bset": ""}, "usermode-helper bounding set still contains CAP_SYS_RAWIO ()", True),                     # it cannot be read
    ({"reexec-fails": ""}, "systemctl daemon-reexec failed", False),
    ({"selftest": f"capbnd={WITH}\nwrite={REFUSED}\n"}, "a new process still gets CAP_SYS_RAWIO", False),
    ({"selftest": f"capbnd={WITHOUT}\nwrite=accepted group=1\n"}, "IOMMU type write self-test: accepted group=1", True),
    # with the right the kernel looks at the group and answers EPERM, because its devices have drivers: that is no proof of the lock
    ({"selftest": f"capbnd={WITHOUT}\nwrite=refused group=1 error=Operation not permitted\n"}, "IOMMU type write self-test: refused group=1 error=Operation not permitted", True),
    ({"selftest": ""}, "a new process still gets CAP_SYS_RAWIO (self-test: no output", False),
    # the self-test did not run this time, and its good answer of an earlier run still lies there
    ({"selftest": None, "run/tgos/protected-selftest.txt": f"capbnd={WITHOUT}\nwrite={REFUSED}\n"}, "a new process still gets CAP_SYS_RAWIO (self-test: no output", False),
    ({"sysctl-fails": ""}, "sysctl dev.tty.ldisc_autoload=0 failed", True),
], ids=["pid-1-keeps-it", "helpers-keep-it", "nobody-knows-about-the-helpers", "reexec-fails", "a-new-process-gets-it", "the-write-is-accepted", "refused-for-another-reason", "the-self-test-says-nothing",
        "only-an-old-answer", "sysctl-fails"])
def test_one_thing_that_is_not_so_makes_the_result_degraded_and_the_unit_fail(pc, change, why, active):
    """Each case differs from the control in one thing, and the problem that is named is that thing's own."""
    for name, text in change.items():
        pc.put(name, text)
    rc, doc, said = pc.run()
    assert rc == 1 and doc["result"] == "degraded", said
    assert any(why in p for p in doc["problems"]), doc["problems"]
    assert doc["iommu_type_lock"]["active"] is active
    assert f"<3>{next(p for p in doc['problems'] if why in p)}" in said                       # an error in the journal


@pytest.mark.parametrize("cmdline", ["root=UUID=x quiet", "root=UUID=x tgos.mode=general", "xtgos.mode=protected", "tgos.mode=protectedly"])
def test_another_start_is_left_alone(tmp_path, cmdline):
    """A control of the same kind: the only difference is the word on the command line, and then nothing is changed or written."""
    pc = PC(tmp_path, cmdline)
    rc, doc, said = pc.run()
    assert rc == 0 and doc is None and "not a Protected Gaming Mode boot" in said
    assert not (pc.root / "asked").exists() and (pc.root / "proc/sys/dev/tty/ldisc_autoload").read_text() == "1\n"


@pytest.mark.parametrize("bounding_set", [WITH, WITHOUT], ids=["with-the-right", "without-it"])
@pytest.mark.parametrize("driver, says, after", [(True, "accepted group=1", "DMA\n"), (False, "skipped (no DMA group with every device bound yet)", "DMA")], ids=["with-drivers", "a-device-without-a-driver"])
def test_the_self_test_says_what_it_sees_and_leaves_a_group_without_drivers_alone(pc, bounding_set, driver, says, after):
    """Its own bounding set, and a write that went through as "accepted". It writes only to a group whose devices all have a driver: there the kernel refuses in any case."""
    pc.put("proc/self/status", f"Name:\tbash\nCapBnd:\t{bounding_set}\n")
    group = pc.put("sys/kernel/iommu_groups/1/type", "DMA")                      # without a line end: a write adds one
    if not driver:
        (pc.root / "sys/kernel/iommu_groups/1/devices/0000:01:00.0/driver").rmdir()
    r = pc.bash("--selftest")
    assert (r.returncode, r.stdout + r.stderr) == (0, "")
    assert (pc.root / "run/tgos/protected-selftest.txt").read_text() == f"capbnd={bounding_set}\nwrite={says}\n" and group.read_text() == after
    assert not (pc.root / "asked").exists() and not (pc.root / "run/tgos/protected-hardening.json").exists()
