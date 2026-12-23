"""D-115: when the initrd's PCR 11 steps may be skipped, run in a sandbox with a fake systemd-pcrextend.

tgos-measure-deployment and tgos-pcr-cap measure with --graceful (nothing measured, success) only where nothing can be
measured that matters: no TPM 2.0 in the firmware (no ACPI TPM2 table), and for the cap also a boot that is not a
Protected Gaming Mode one (General boots). Where the firmware has a TPM 2.0, a failed measurement fails the
unit (FailureAction=reboot-force) or keeps the shell from starting, so PCR 11 cannot be left at zero for root to extend
the whole sequence itself (review RV40-1; E-231 C cases 5b and 7c, VIRTUAL).

systemd's measured-OS mode stays off (review B1: with systemd.tpm2_measured_os on, systemd v262 also starts
systemd-tpm2-setup, which makes keys persistent in a TPM that Windows shares). systemd-pcrextend measures only with
$SYSTEMD_FORCE_MEASURE=1, which the cap exports and the units set.
"""
from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
PROTECTED = (ROOT / "data/protected-kargs.conf").read_text()


CLEAR = "000001fffffdffff"                 # every capability but CAP_SYS_RAWIO (bit 17)
FULL = "000001ffffffffff"
ZERO = "0000000000000000"
RAWIO_ONLY = "0000000000020000"
PF_KTHREAD = 0x00200000


def _status(bnd: str | None, caps: dict | None = None) -> str:
    """A status file: every capability set as `bnd` (inheritable and ambient empty), or none at all for None."""
    if bnd is None:
        return "Name:\tx\n"
    sets = {"CapInh": ZERO, "CapPrm": bnd, "CapEff": bnd, "CapBnd": bnd, "CapAmb": ZERO} | (caps or {})
    return "Name:\tx\n" + "".join(f"{k}:\t{v}\n" for k, v in sets.items())


KERNEL = "7.3.6-ogc4.1.fc45.x86_64"
# /proc/cpuinfo as Linux writes it on x86: one block per CPU; `vmx flags` is another line that must not count.
CPUINFO = "".join(f"processor\t: {i}\nvendor_id\t: AuthenticAMD\nflags\t\t: fpu vme de pse tsc msr pae {{flags}}\n"
                  "vmx flags\t: vnmi sme sev\nbugs\t\t: sysret_ss_attrs\n\n" for i in range(2))


def fake_proc(tmp_path: Path, pid1: str | None = CLEAR, umh: str | None = "4294836223 511",
              others: tuple = (), threads: dict | None = None, caps: dict | None = None,
              kexec: str | None = "1\n", osrelease: str | None = KERNEL + "\n",
              cpuinfo: str | None = CPUINFO.format(flags="svm smep smap")) -> Path:
    """A /proc with PID 1, the usermode helpers' set and other processes as (pid, state, flags, CapBnd or None). Each
    process has a task list with itself; `threads` adds tasks {pid: [(tid, state, CapBnd)]}; `caps` overrides sets of
    the other processes. `kexec`: kernel.kexec_load_disabled for E-377's posture word (None: not registered);
    `osrelease` and `cpuinfo` for its version 2 (E-471; None: missing)."""
    proc = tmp_path / "proc"
    (proc / "sys/kernel/usermodehelper").mkdir(parents=True, exist_ok=True)
    if umh is not None:
        (proc / "sys/kernel/usermodehelper/bset").write_text(umh + "\n")
    if kexec is not None:
        (proc / "sys/kernel/kexec_load_disabled").write_text(kexec)
    if osrelease is not None:
        (proc / "sys/kernel/osrelease").write_text(osrelease)
    if cpuinfo is not None:
        (proc / "cpuinfo").write_text(cpuinfo)
    for pid, state, flags, bnd in ((1, "S", 4194560, pid1),) + tuple(others):
        d = proc / str(pid)
        own = [(pid, state, bnd)] + list((threads or {}).get(pid, []))
        for tid, tstate, tbnd in own:
            for where in ([d] if tid == pid else []) + [d / "task" / str(tid)]:
                where.mkdir(parents=True, exist_ok=True)
                # comm may hold spaces and ") ": the script reads the fields after the last ") "
                (where / "stat").write_text(f"{tid} (a) b) {tstate} 0 {pid} {pid} 0 -1 {flags} 0 0 0 0 1 2 0 0 20 0 1 0 100 0 0\n")
                (where / "status").write_text(_status(tbnd, caps if pid != 1 else None))
                (where / "comm").write_text("worker one\n")
    return proc


BEFORE_POSTURE = ("tgos-deployment:unpinned:cmdline", "tgos-deployment:unpinned:rawio",
                  "tgos-deployment:unpinned:rawio-holder")
HEALTHY_LSM = "lockdown,capability,landlock,yama,selinux,bpf,ima,evm"
HEALTHY_POSTURE_V1 = (f"tgos-posture:v1;lockdown=integrity;lsm={HEALTHY_LSM};sig_enforce=N;kexec_load_disabled=1;"
                      "iommus=2;groups=DMA:3,blocked:1;no_group=none")     # what the initrd of E-377 measured
HEALTHY_POSTURE = HEALTHY_POSTURE_V1.replace(":v1;", ":v2;") + f";kernel={KERNEL};mem_encrypt=0;identity=none"
# The GPU of an AMD APU as Linux writes it in sysfs: 1002:15bf VGA behind AMD's internal GPP bridge 00:08.1, an AMD-Vi
# unit, fixed, amdgpu bound and its card registered (evidence/fixes/round4b/verdict/repro/r08_amd_igpu_exemption_premise.py).
APU_GPU = {"address": "0000:c4:00.0", "vendor": "0x1002\n", "class": "0x030000\n", "bridge": ("0000:00:08.1", "0x1022\n"),
           "iommu": "ivhd0", "removable": "fixed\n", "driver": "amdgpu", "drm": True}
APU_GPU_WORD = "1002.0300.1022.ivhd.f.amdgpu.1"


def fake_sys(tmp_path: Path, lockdown: str | None = "none [integrity] confidentiality\n",
             lsm: str | None = HEALTHY_LSM, sig: str | None = "N\n", iommus: int = 2,
             groups: tuple = ("DMA\n", "DMA\n", "blocked\n", "DMA\n"), pci: tuple = (True, True, True, True),
             members: dict | None = None) -> Path:
    """A /sys of the test's own for E-377's posture word (never the host's): the files as Linux v7.3 writes them, None for
    a file that is missing. `groups` are the groups' type files (None: missing); `pci` says for each device whether it
    has a group, as True/False (class 0x030000) or (grouped, class file or None). `members` (E-471) puts devices into
    groups, {group index: [device]}, each device a dict like APU_GPU (add_device())."""
    sys_ = tmp_path / "fakesys"
    for rel, text in (("kernel/security/lockdown", lockdown), ("kernel/security/lsm", lsm),
                      ("module/module/parameters/sig_enforce", sig)):
        f = sys_ / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        if text is not None:
            f.write_text(text)
    (sys_ / "class/iommu").mkdir(parents=True, exist_ok=True)
    for i in range(iommus):
        (sys_ / f"class/iommu/dmar{i}").mkdir()
    (sys_ / "kernel/iommu_groups").mkdir(parents=True, exist_ok=True)
    for i, t in enumerate(groups):
        g = sys_ / f"kernel/iommu_groups/{i}"
        g.mkdir()
        if t is not None:
            (g / "type").write_text(t)
    (sys_ / "bus/pci/devices").mkdir(parents=True, exist_ok=True)
    for i, dev in enumerate(pci):
        grouped, klass = dev if isinstance(dev, tuple) else (dev, "0x030000\n")
        d = sys_ / f"bus/pci/devices/0000:00:{i:02x}.0"
        d.mkdir()
        if klass is not None:
            (d / "class").write_text(klass)
        if grouped:
            (d / "iommu_group").symlink_to(sys_ / "kernel/iommu_groups/0")
    for i, devices in (members or {}).items():
        for dev in devices:
            add_device(sys_, i, dev)
    return sys_


def add_device(sys_: Path, group: int, dev: dict) -> Path:
    """One PCI device of an IOMMU group, laid out as Linux lays it out: the device under /sys/devices/pci0000:00, below
    its upstream bridge when it has one (`bridge`: (address, vendor file or None) or None for a root bus), linked from
    the group's devices/ and from /sys/bus/pci/devices; `iommu` and `driver` are links to the IOMMU unit and the driver
    (None: no link), `removable` the file (None: missing), `drm` a drm/card1 directory. A key that is absent takes
    APU_GPU's value."""
    dev = {**APU_GPU, **dev}
    top = sys_ / "devices/pci0000:00"
    if dev["bridge"] is not None:
        top = top / dev["bridge"][0]
        top.mkdir(parents=True, exist_ok=True)
        if dev["bridge"][1] is not None:
            (top / "vendor").write_text(dev["bridge"][1])
    d = top / dev["address"]
    d.mkdir(parents=True)
    for name in ("vendor", "class", "removable"):
        if dev[name] is not None:
            (d / name).write_text(dev[name])
    for name, where in (("iommu", "devices/virtual/iommu"), ("driver", "bus/pci/drivers")):
        if dev[name] is not None:
            (sys_ / where / dev[name]).mkdir(parents=True, exist_ok=True)
            (d / name).symlink_to(sys_ / where / dev[name])
    if dev["drm"]:
        (d / "drm/card1").mkdir(parents=True)
    g = sys_ / f"kernel/iommu_groups/{group}"
    (g / "devices").mkdir(parents=True, exist_ok=True)
    (g / "devices" / dev["address"]).symlink_to(d)
    (d / "iommu_group").symlink_to(g)
    (sys_ / "bus/pci/devices").mkdir(parents=True, exist_ok=True)
    (sys_ / "bus/pci/devices" / dev["address"]).symlink_to(d)
    return d


def run(tmp_path: Path, script: str, cmdline: str, tpm2: bool, rc: int = 0, shell: str | None = None,
        proc: Path | None = None, sysroot: Path | None = None, sys_: Path | None = None,
        keep_posture: bool = False, change: tuple[str, str] | None = None) -> tuple[int, list[str]]:
    """Run a copy of the script whose fixed paths point into tmp_path; return its exit code and pcrextend's arguments.
    The shell is the script's own (its #! line) unless the test names one. The measuring script's /sysroot and
    /proc/self/mountinfo are a system root the test made (fake_sysroot), or a healthy one made here; its /sys is one the
    test made (fake_sys) or a healthy one. E-377: the measuring script measures the posture word first, every time; it
    is checked here and left out of the list (written to posture.txt) unless the test keeps it."""
    log = tmp_path / "pcrextend.log"
    fake = tmp_path / "pcrextend"
    fake.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\necho "${{SYSTEMD_FORCE_MEASURE-unset}}" >> "{log}.env"\nexit {rc}\n')
    fake.chmod(0o755)
    (tmp_path / "cmdline").write_text(cmdline + "\n")
    table = tmp_path / "TPM2"
    if tpm2:
        table.write_bytes(b"TPM2")
    text = (PIN / script).read_text()
    if change is not None:                                            # a fault of the test's own, in its copy only
        assert text.count(change[0]) == 1, change[0]
        text = text.replace(*change)
    for old, new in (("/usr/lib/systemd/systemd-pcrextend", str(fake)), ("/sys/firmware/acpi/tables/TPM2", str(table)),
                     ("/proc/cmdline", str(tmp_path / "cmdline"))):
        assert old in text, old
        text = text.replace(old, new)
    text = text.replace("> /dev/kmsg", f"> {tmp_path / 'kmsg'}")          # the kernel's log: a file of the test's own
    if script == "tgos-measure-deployment.sh":                       # D-129's check reads a /proc of the test's own,
        assert "\nPROC=/proc\n" in text                                 # never the host's (review RL-6)
        text = text.replace("\nPROC=/proc\n", f"\nPROC={proc or fake_proc(tmp_path)}\n")
        assert "\nSYS=/sys\n" in text                                   # E-377's posture reads a /sys of the test's own
        made_sys = tmp_path / "fakesys"
        text = text.replace("\nSYS=/sys\n", f"\nSYS={sys_ or (made_sys if made_sys.exists() else fake_sys(tmp_path))}\n")
        if sysroot is None:                                             # E-372: the init is checked before any word, so
            made = tmp_path / "sys/sysroot"                              # every run has a system root, never the host's
            sysroot = made.resolve() if made.exists() else fake_sysroot(tmp_path)
        if sysroot is not None:
            assert "< /proc/self/mountinfo" in text
            text = text.replace("< /proc/self/mountinfo", f"< {sysroot.parent / 'mountinfo'}")
            text = re.sub(r"(?<![\w/])/sysroot", str(sysroot), text)       # the leading /sysroot, not /sysroot/sysroot's second
    copy = tmp_path / script
    copy.write_text(text)
    shell = shell or ("bash" if text.startswith("#!/bin/bash") else "sh")
    r = subprocess.run([shell, str(copy)], capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")}, timeout=120)
    (tmp_path / "output.txt").write_text(r.stdout + r.stderr)
    calls = log.read_text().splitlines() if log.exists() else []
    if script == "tgos-measure-deployment.sh" and not keep_posture:
        if calls and calls[0].removeprefix("--graceful ").startswith("tgos-posture:v2;"):
            (tmp_path / "posture.txt").write_text(calls[0])
            calls = calls[1:]
        else:                                                   # only the words of D-129's check and the one before it
            assert calls and calls[0].removeprefix("--graceful ") in BEFORE_POSTURE, calls
        assert all("tgos-posture:" not in c for c in calls), calls                       # measured once
    return r.returncode, calls


# --- tgos-measure-deployment ---------------------------------------------------------------------------------------------
def test_with_a_tpm_in_the_firmware_the_measurement_is_not_graceful(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=True)
    assert rc == 0 and calls == ["tgos-deployment:unpinned:no-ostree"], calls


def test_with_a_tpm_in_the_firmware_a_failed_measurement_fails_the_unit(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=True, rc=1)
    assert rc == 1 and calls == []                       # E-377: the posture word's failed measurement stops it first
    unit = (PIN / "tgos-measure-deployment.service").read_text()
    assert "FailureAction=reboot-force" in unit and "ConditionKernelCommandLine=tgos.mode=protected" in unit


def test_without_a_tpm_in_the_firmware_the_measurement_is_graceful(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=False)
    assert rc == 0 and calls == ["--graceful tgos-deployment:unpinned:no-ostree"], calls


# --- tgos-pcr-cap ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("cmdline", ["tgos.mode=protected", "rhgb quiet tgos.mode=protected lockdown=integrity",
                                     # forms systemd's reading may or may not take as the word: strict either way (RP-2)
                                     '"tgos.mode=protected"', 'x="y tgos.mode=protected"', "tgos.mode=protectedx",
                                     "tgos.mode=protected systemd.tpm2_measured_os=0",
                                     # a line in two lines: systemd reads the whole file
                                     "rhgb quiet\ntgos.mode=protected"])
def test_on_a_line_that_names_the_protected_word_with_a_tpm_the_cap_must_work(tmp_path, cmdline):
    assert run(tmp_path, "tgos-pcr-cap.sh", cmdline, tpm2=True) == (0, ["tgos-emergency"])
    (tmp_path / "pcrextend.log").unlink()
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", cmdline, tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-emergency"], "a failed cap must keep the shell from starting"


@pytest.mark.parametrize("cmdline, tpm2", [
    ("tgos.mode=protected", False),                                  # no TPM 2.0: nothing to cap
    ("rhgb quiet", True),                                            # General
    ("rhgb quiet systemd.tpm2_measured_os=1", True),                 # General: the measured-OS word is not the mark
    ("rhgb quiet tgos.mode=general", True),
])
def test_elsewhere_the_cap_is_tried_and_its_failure_ignored(tmp_path, cmdline, tpm2):
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", cmdline, tpm2=tpm2, rc=1)
    assert rc == 0 and calls == ["--graceful tgos-emergency"], calls


@pytest.mark.parametrize("tpm2", [True, False])
def test_the_cap_forces_systemds_measuring(tmp_path, tpm2):
    """Review B1: systemd's measured-OS mode stays off, so systemd-pcrextend measures only with SYSTEMD_FORCE_MEASURE=1."""
    run(tmp_path, "tgos-pcr-cap.sh", "tgos.mode=protected", tpm2=tpm2)
    assert (tmp_path / "pcrextend.log.env").read_text().split() == ["1"]


K11_PROTECTED = ["tgos.mode=protected", '"tgos.mode=protected"', "rhgb tgos.mode=protected quiet",
                 "tgos.mode=protected systemd.tpm2_measured_os=0", "x=1\ttgos.mode=protected"]


@pytest.mark.parametrize("line", K11_PROTECTED)
def test_the_cap_is_strict_wherever_k11_can_pass(tmp_path, line):
    """Every line on which K-11 can pass (a protected boot in the verifier's reading, and the whole word in systemd's,
    checks.systemd_reads_protected) makes the cap strict, so a shell cannot start with PCR 11 uncapped on a boot K-11
    could accept (reviews RP-2, B1)."""
    from tgos.policy import checks, cmdline as kcmd
    proc = "BOOT_IMAGE=(hd0,gpt2)/vmlinuz " + line                    # /proc/cmdline, as the cap and K-11 read it
    cmd = kcmd.parse(proc)
    assert cmd.protected and checks.systemd_reads_protected(cmd), "the line must be one K-11 can accept"
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", proc, tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-emergency"], (line, rc, calls)


# Review RB1-1 (second review of B1): systemd unquotes each word before ConditionKernelCommandLine= compares it, so these
# lines run the barriers and TGOS's measurement although the raw text does not hold tgos.mode=protected.
SYSTEMD_ONLY = ['tgos.mode="protected"', "tgos.mode=prot''ected", 'tgos.mode=""protected""', "tgos.mode=prot\\ected",
                'tgos."mode"=protected', 'x=1 "tgos.mode"="protected" y=2']


def systemd_sees_word(proc: str) -> bool:
    """Either of systemd's readings of the line holds the whole word (K-11 asks for both; the barriers run on one)."""
    from tgos.policy import cmdline as kcmd
    return any("tgos.mode=protected" in kcmd.systemd_split(proc + "\n", retain_escape=keep) for keep in (True, False))


@pytest.mark.parametrize("line", SYSTEMD_ONLY)
def test_the_cap_is_strict_wherever_systemd_runs_the_barriers(tmp_path, line):
    """RB1-1: a line whose raw text lacks the word but whose systemd reading has it (so the barriers and
    tgos-measure-deployment run) gets a strict cap: a failed cap stops the shell."""
    proc = "BOOT_IMAGE=(hd0,gpt2)/vmlinuz " + line
    assert "tgos.mode=protected" not in proc and systemd_sees_word(proc), line
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", proc, tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-emergency"], (line, rc, calls)


def _corpus() -> list[str]:
    """Lines built from pieces of the word with quotes and backslashes in every place, and some that are no word."""
    pieces = ["tgos", ".", "mode", "=", "prot", "ected"]
    marks = ["", '"', "'", "\\", '""', "''"]
    out = set()
    for i in range(len(pieces) + 1):
        for m in marks:
            for j in range(len(pieces) + 1):
                for n in marks:
                    w = pieces[:]
                    w.insert(i, m)
                    w.insert(j + (1 if j >= i else 0), n)
                    out.add("".join(w))
    out |= {"tgos.mode=general", "tgos-mode=protected", "tgos_mode=protected", "TGOS.mode=protected",
            "rd.tgos.mode=protected", 'x="a tgos.mode=protected"', "tgos.mode=protecte", "tgos.mode=protected\\"}
    return sorted(out)


@pytest.mark.parametrize("shell", ["sh", "bash"])         # bash is /bin/sh in Fedora's initrd
def test_the_cap_is_strict_on_every_line_systemd_reads_as_protected(tmp_path, shell):
    """RB1-1, cross-check over a corpus: wherever either of systemd's readings holds the word, the cap is strict. The
    cap may be strict on more lines than that; it is never lenient on fewer."""
    tried = 0
    for k, word in enumerate(_corpus()):
        proc = "BOOT_IMAGE=(hd0,gpt2)/vmlinuz rhgb " + word + " quiet"
        if not systemd_sees_word(proc):
            continue
        d = tmp_path / str(k)
        d.mkdir()
        rc, calls = run(d, "tgos-pcr-cap.sh", proc, tpm2=True, rc=1, shell=shell)
        assert rc == 1 and calls == ["tgos-emergency"], (word, rc, calls)
        tried += 1
    assert tried >= 40, tried


# --- systemd's measured-OS mode stays off; TGOS's own units force measuring on protected starts (review B1) ------------------
SYSTEM = ROOT / "image/files/usr/lib/systemd/system"
DROPINS = {PIN / "tgos-pcrphase-initrd.conf": "ConditionPathExists=/etc/initrd-release",
           SYSTEM / "systemd-pcrphase-sysinit.service.d/tgos-protected.conf": "ConditionPathExists=!/etc/initrd-release",
           SYSTEM / "systemd-pcrphase.service.d/tgos-protected.conf": "ConditionPathExists=!/etc/initrd-release"}


def _settings(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


@pytest.mark.parametrize("path, own", DROPINS.items(), ids=lambda x: getattr(x, "name", ""))
def test_each_barrier_runs_on_protected_starts_only_and_forces_measuring(path, own):
    """An empty Condition...= drops every condition of the unit (systemd.unit(5)); the drop-in must then name the unit's
    own one again, and add the protected mark. SYSTEMD_FORCE_MEASURE=1: efi_measured_os() reads it first."""
    s = _settings(path)
    assert s == ["[Unit]", "ConditionSecurity=", own, "ConditionKernelCommandLine=tgos.mode=protected",
                 "[Service]", "Environment=SYSTEMD_FORCE_MEASURE=1"], s


def test_the_initrd_carries_its_barriers_drop_in():
    setup = (PIN / "module-setup.sh").read_text()
    assert ('inst_simple "$moddir/tgos-pcrphase-initrd.conf" '
            '"$systemdsystemunitdir/systemd-pcrphase-initrd.service.d/tgos-protected.conf"') in setup


def test_the_measurement_runs_on_protected_starts_only_and_forces_measuring():
    s = _settings(PIN / "tgos-measure-deployment.service")
    assert "ConditionKernelCommandLine=tgos.mode=protected" in s and "Environment=SYSTEMD_FORCE_MEASURE=1" in s
    assert not any(x.startswith("ConditionSecurity") for x in s) and "FailureAction=reboot-force" in s


def test_nothing_in_the_image_switches_systemds_measured_os_mode_on():
    """Neither a kernel parameter nor a global setting: SYSTEMD_FORCE_MEASURE only in the units' own Environment=."""
    found = []
    for base in (ROOT / "image", ROOT / "data"):
        for f in base.rglob("*"):
            if not f.is_file() or f.suffix in (".png", ".gz", ".img"):
                continue
            try:
                lines = f.read_text(encoding="utf-8").splitlines()
            except UnicodeDecodeError:
                continue
            for ln in lines:
                s = ln.strip()
                if s.startswith("#"):
                    continue
                if "tpm2_measured_os" in s or "tpm2-measured-os" in s or (
                        "SYSTEMD_FORCE_MEASURE" in s and s not in ("Environment=SYSTEMD_FORCE_MEASURE=1",
                                                                  "SYSTEMD_FORCE_MEASURE=1", "export SYSTEMD_FORCE_MEASURE")):
                    found.append(f"{f.relative_to(ROOT)}: {s}")
    assert found == [], found


def test_every_shell_of_the_initrd_runs_the_cap_and_its_failure_counts():
    conf = (PIN / "tgos-pcr-cap.conf").read_text()
    assert "\nExecStartPre=/usr/libexec/tgos-pcr-cap\n" in conf and "ExecStartPre=-" not in conf
    setup = (PIN / "module-setup.sh").read_text()
    assert 'inst_simple "$moddir/tgos-pcr-cap.sh" /usr/libexec/tgos-pcr-cap' in setup
    assert '"$initdir/usr/libexec/tgos-pcr-cap"' in setup
    assert "for u in emergency rescue dracut-emergency; do" in setup


# --- tgos-pin-config: fs-verity read from lsattr's V flag (review B2: no fsverity program, no download at build time) ------
TARGET = "/ostree/boot.1/default/0123abcd/0"
V_FLAG = "--------------------V- {cfs}"


def _pin_config(tmp_path, answer, rc, mode, shell="sh"):
    """tgos-pin-config with a stand-in for lsattr and a composefs image of this `mode` (None: no image). `asks` is whether the
    start would require fs-verity."""
    cfs = f"{tmp_path}/sysroot{TARGET}/.ostree.cfs"
    if mode is not None:
        Path(cfs).parent.mkdir(parents=True)
        Path(cfs).write_text("x")
        os.chmod(cfs, mode)
    fake = tmp_path / "lsattr"
    fake.write_text(f"#!/bin/sh\n[ \"$1\" = -- ] && [ \"$2\" = \"{cfs}\" ] || exit 9\necho '{answer.format(cfs=cfs)}'\nexit {rc}\n")
    fake.chmod(0o755)
    (tmp_path / "cmdline").write_text(f"BOOT_IMAGE=/vmlinuz root=UUID=x ostree={TARGET} rw tgos.mode=protected\n")
    text = (PIN / "tgos-pin-config.sh").read_text()
    for old, new in (("/proc/cmdline", str(tmp_path / "cmdline")), ("/etc/ostree", str(tmp_path / "etc-ostree")),
                     ("lsattr -- ", f"{fake} -- "), ('cfs="/sysroot', f'cfs="{tmp_path}/sysroot')):
        assert old in text, old
        text = text.replace(old, new)
    copy = tmp_path / "pin-config.sh"
    copy.write_text(text)
    r = subprocess.run([shell, str(copy)], capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")},
                       timeout=120)
    conf = tmp_path / "etc-ostree/prepare-root.conf"
    assert r.returncode == 0, r.stderr
    r.asks = conf.exists()
    if r.asks:
        assert conf.read_text() == "[composefs]\nenabled = verity\n[sysroot]\nreadonly = true\n"
    return r


@pytest.mark.parametrize("answer, rc, verity", [
    (V_FLAG, 0, True),                                               # btrfs/ext4: FS_VERITY_FL
    ("-----------------------e----V----- {cfs}", 0, True),
    ("---------------------- {cfs}", 0, False),                      # no fs-verity
    ("-------------e-------- /sysroot/V/x/.ostree.cfs", 0, False),   # a V only in the name
    ("", 1, False),                                                  # lsattr failed (no answer, xfs, no file)
    ("--------------------V- {cfs}", 1, False),                      # failed: its output is not trusted
])
def test_the_initrd_asks_for_verity_only_when_lsattr_shows_it(tmp_path, answer, rc, verity):
    r = _pin_config(tmp_path, answer, rc, mode=0o1644)
    assert r.asks is verity, r.stdout


@pytest.mark.parametrize("shell", ["sh", "bash", "dash"])
@pytest.mark.parametrize("mode, verity", [(0o1644, True), (0o1600, True), (0o644, False), (0o600, False), (0o2644, False),
                                          (0o4755, False), (None, False)])
def test_the_initrd_asks_for_verity_only_for_a_marked_deployment(tmp_path, mode, verity, shell):
    """KI-254, D-214: ostree writes the image of every new deployment with fs-verity from the moment the migration has begun, so
    that image says nothing about the files that the deployment shares with older ones. Such an update did not start (VIRTUAL,
    E-453). Only tgos-verity-migrate's mark, the sticky bit, says that all of them have it. `None`: no image at all."""
    if not shutil.which(shell):
        pytest.skip(f"no {shell} here")
    r = _pin_config(tmp_path, V_FLAG, 0, mode, shell)
    assert r.asks is verity, r.stdout
    if not verity:
        assert "has not marked" in r.stdout and "not pinned (K-11)" in r.stdout


@pytest.mark.parametrize("shell", ["sh", "bash"])
@pytest.mark.parametrize("line", ["tgos.mode=general", "rhgb quiet", 'x="tgos.mode=general" y=protected'])
def test_the_cap_stays_lenient_where_the_word_is_not_named(tmp_path, shell, line):
    """RB1-1's fix takes quotes and backslashes out before it looks, nothing more: a General start keeps its shell
    when the extend fails."""
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", "BOOT_IMAGE=(hd0,gpt2)/vmlinuz " + line, tpm2=True, rc=1, shell=shell)
    assert rc == 0 and calls == ["--graceful tgos-emergency"], (line, rc, calls)


# --- D-129: the IOMMU domain type lock in the initrd ------------------------------------------------------------------------
NO_OSTREE = "BOOT_IMAGE=/vmlinuz root=UUID=x"


@pytest.mark.parametrize("pid1, umh, others, word", [
    (FULL, "4294836223 511", (), "rawio"),                              # PID 1 kept the capability
    (None, "4294836223 511", (), "rawio"),                              # PID 1's set unreadable: counts as kept
    ("zz", "4294836223 511", (), "rawio"),
    (CLEAR, "4294967295 511", (), "rawio"),                             # the usermode helpers kept it
    (CLEAR, None, (), "rawio"),
    (CLEAR, "x 511", (), "rawio"),
    (CLEAR, "4294836223 511", ((500, "S", 0, FULL),), "rawio-holder"),   # a process from before the drop
    (CLEAR, "4294836223 511", ((500, "R", 4194304, FULL),), "rawio-holder"),
    (CLEAR, "4294836223 511", ((500, "S", 0, None),), "rawio-holder"),  # sets unreadable while it runs (review RL-2)
    (CLEAR, "4294836223 511", ((2, "S", PF_KTHREAD, FULL), (3, "I", PF_KTHREAD | 0x40, FULL)), None),   # kernel threads
    (CLEAR, "4294836223 511", ((500, "Z", 0, FULL),), None),            # a zombie runs nothing
    (CLEAR, "4294836223 511", ((500, "S", 0, CLEAR), (501, "S", 0, CLEAR)), None),
])
def test_the_deployment_counts_as_pinned_only_without_cap_sys_rawio(tmp_path, pid1, umh, others, word):
    """D-129: where PID 1, the usermode helpers or a running process still has CAP_SYS_RAWIO, the deployment is measured as
    unpinned (K-11 fails); otherwise the measurement goes on as before (here: no ostree= word)."""
    proc = fake_proc(tmp_path, pid1=pid1, umh=umh, others=others)
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc)
    want = f"tgos-deployment:unpinned:{word}" if word else "tgos-deployment:unpinned:no-ostree"
    assert rc == 0 and calls == [want], calls


def test_a_thread_is_checked_even_when_its_leader_has_ended(tmp_path):
    """Review RL-1: capabilities belong to each thread; a group whose leader ended (Z) can still have a running thread."""
    proc = fake_proc(tmp_path, others=((500, "Z", 0, CLEAR),), threads={500: [(501, "S", FULL)]})
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"], calls
    proc = fake_proc(tmp_path / "b", others=((500, "S", 0, CLEAR),), threads={500: [(501, "Z", FULL), (502, "X", FULL)]})
    rc, calls = run(tmp_path / "b", "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc)
    assert calls == ["tgos-deployment:unpinned:no-ostree"], calls                       # ended threads run nothing


@pytest.mark.parametrize("field", ["CapInh", "CapPrm", "CapEff", "CapAmb"])
def test_every_capability_set_is_read(tmp_path, field):
    """Review RL-3: a process that dropped the capability only from its bounding set keeps using it (permitted,
    effective), and an inheritable one comes back through a file capability at the next execve."""
    proc = fake_proc(tmp_path, others=((500, "S", 0, CLEAR),), caps={field: RAWIO_ONLY})
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"], (field, calls)
    (tmp_path / "pcrextend.log").unlink()
    st = proc / "1" / "status"
    st.write_text(st.read_text().replace(f"{field}:\t", f"{field}:\t{RAWIO_ONLY}\nX:\t"))   # PID 1 too
    for f in (proc / "500").rglob("status"):
        f.write_text(_status(CLEAR))
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc)
    assert calls == ["tgos-deployment:unpinned:rawio"], (field, calls)


def test_a_running_thread_whose_sets_cannot_be_read_counts_as_a_holder(tmp_path):
    """Review RL-2: the process is there (its stat is read), its status file is not: that counts as the capability."""
    proc = fake_proc(tmp_path, others=((500, "S", 0, CLEAR),))
    for f in (proc / "500").rglob("status"):
        f.unlink()
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"], calls


def test_a_holder_is_named_in_the_log(tmp_path):
    """Review RL-5: on a PC whose K-11 reads rawio-holder, the unit's log says which process held it."""
    proc = fake_proc(tmp_path, others=((612, "S", 0, FULL),))
    log = tmp_path / "pcrextend.log"
    text = (PIN / "tgos-measure-deployment.sh").read_text()
    assert 'echo "tgos-measure-deployment: CAP_SYS_RAWIO held by pid ${d##*/}, thread ${t##*/} ($(name_of "$t"))"' in text
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", NO_OSTREE, tpm2=True, proc=proc)
    assert calls == ["tgos-deployment:unpinned:rawio-holder"] and log.exists()
    assert "CAP_SYS_RAWIO held by pid 612, thread 612 (worker?one)" in (tmp_path / "output.txt").read_text()


# --- E-370: a status file that changes while it is read -------------------------------------------------------------------
_TARGET = """
import time
print("ready", flush=True)
while True:                                                          # State flips between R (running) and S (sleeping),
    for _ in range(3000):                                            # whose lines differ in length
        pass
    time.sleep(0.0002)
"""


def _function(text: str, name: str) -> str:
    m = re.search(rf"^{name}\(\) \{{.*?^\}}\n", text, re.M | re.S)
    assert m, name
    return m.group(0)


@pytest.fixture
def changing_status():
    """A running process whose /proc status file changes length all the time, as PID 1's does while it starts units: the
    status path and its CapBnd. Needs no privilege, so it never skips."""
    target = subprocess.Popen([sys.executable, "-I", "-c", _TARGET], stdout=subprocess.PIPE, text=True)
    try:
        assert target.stdout.readline() == "ready\n"
        status = Path(f"/proc/{target.pid}/status")
        capbnd = next(ln.split(":\t", 1)[1] for ln in status.read_text().splitlines() if ln.startswith("CapBnd:"))
        yield status, capbnd.strip()
    finally:
        target.kill()
        target.wait()


def _hammer(body: str, check: str) -> tuple[int, int]:
    """Run `check` (a shell condition that is true on a wrong answer) up to 3000 times in 6 s; the counts of runs and
    wrong answers."""
    script = body + (f"n=0; bad=0; end=$((SECONDS + 6))\n"
                     f"while (( n < 3000 && SECONDS < end )); do n=$((n + 1)); if {check}; then bad=$((bad + 1)); fi; done\n"
                     f'echo "$n $bad"\n')
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stderr
    n, bad = map(int, r.stdout.split())
    return n, bad


def test_a_status_file_that_changes_while_it_is_read_gives_the_right_answer(changing_status):
    """E-370: E-273's VM case (VIRTUAL) measured rawio-holder on a good start, naming PID 1, which held no CAP_SYS_RAWIO.
    Read line by line, bash seeks back after each line and the kernel writes the file anew; a line before the capability
    sets that changed length tears the rest, and the reader counts that as holding. The function runs here with the
    capability's bit number set to 63, which no set has, so that a process of any privilege stands in for one without
    the capability: it must never count as a holder."""
    status, _ = changing_status
    text = (PIN / "tgos-measure-deployment.sh").read_text()
    assert "\nCAP_SYS_RAWIO=17\n" in text
    n, bad = _hammer("CAP_SYS_RAWIO=63\n" + _function(text, "holds_rawio"), f'holds_rawio "{status}"')
    assert n >= 200 and bad == 0, f"{bad} of {n} reads counted a process without the capability as a holder"


def test_the_lock_reads_pid_1s_bounding_set_whole(changing_status):
    """E-370: tgos-rawio-lock reads CapBnd the same way; a torn read failed the unit after a lock that took."""
    status, capbnd = changing_status
    n, bad = _hammer(_function(LOCK.read_text(), "capbnd"), f'[ "$(capbnd "{status}")" != {capbnd} ]')
    assert n >= 200 and bad == 0, f"{bad} of {n} reads gave another CapBnd than {capbnd}"


def test_no_pin_script_reads_a_changing_file_line_by_line():
    """E-370: a `while read` loop over a file reads it in pieces and seeks back after each line, and the kernel writes a
    /proc file anew at each seek. Only /proc/cmdline, which does not change, is read that way; status files and the mount
    table are read from start to end first and then taken apart. The test sees `done ... < file` only (not `read -u` on an
    opened descriptor or a `{ read; read; } < file` group), in the initrd's scripts."""
    for script in sorted(PIN.glob("*.sh")):
        for no, line in enumerate(script.read_text().splitlines(), 1):
            code = line.split("#", 1)[0]
            if re.match(r"\s*done\b", code) and "<" in code:
                assert "<<<" in code or re.search(r"<\s*/proc/cmdline\s*$", code), f"{script.name}:{no}: {line}"


def test_a_mount_table_that_cannot_be_read_is_not_pinned(tmp_path):
    """A guard for the new read (it passes on the old code too): no table, no pinned word."""
    root = fake_sysroot(tmp_path)
    (root.parent / "mountinfo").unlink()
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=root)
    assert rc == 0 and calls == ["tgos-deployment:unpinned:not-composefs"], calls


def test_k11_reads_the_lock_words_as_unpinned():
    from tgos.policy import deployment as dep
    for reason in ("rawio", "rawio-holder"):
        assert dep.UNPINNED.fullmatch(f"tgos-deployment:unpinned:{reason}")


LOCK = PIN / "tgos-rawio-lock.sh"


def run_lock(tmp_path: Path, status: str | None, reexec_rc: int = 0, reexec_clears: bool = True) -> tuple[int, list[str], str]:
    """Run tgos-rawio-lock with a fake PID 1 status file and a fake systemctl that, on daemon-reexec, rewrites PID 1's
    CapBnd from the drop-in it finds (as systemd's initialize_runtime does)."""
    st = tmp_path / "status"
    if status is not None:
        st.write_text(f"Name:\tsystemd\nCapBnd:\t{status}\n")
    dropin = tmp_path / "run/systemd/system.conf.d"
    calls = tmp_path / "systemctl.log"
    bindir = tmp_path / "bin"
    bindir.mkdir()
    clear = f"sed -i 's/^CapBnd:.*/CapBnd:\\t{CLEAR}/' '{st}'" if reexec_clears else ":"
    (bindir / "systemctl").write_text(
        f'#!/bin/sh\necho "$*" >> "{calls}"\n'
        f'if [ "$1" = daemon-reexec ]; then\n'
        f'  grep -qx "CapabilityBoundingSet=~CAP_SYS_RAWIO" "{dropin}/40-tgos-initrd-rawio.conf" && {clear}\n'
        f'  exit {reexec_rc}\nfi\nexit 0\n')
    (bindir / "systemctl").chmod(0o755)
    text = LOCK.read_text()
    for old, new in (("PID1_STATUS=/proc/1/status", f"PID1_STATUS={st}"), ("DROPIN_DIR=/run/systemd/system.conf.d", f"DROPIN_DIR={dropin}")):
        assert old in text, old
        text = text.replace(old, new)
    copy = tmp_path / "lock.sh"
    copy.write_text(text)
    r = subprocess.run(["bash", str(copy)], capture_output=True, text=True,
                       env={"PATH": f"{bindir}:{os.environ.get('PATH', '/usr/bin:/bin')}"})
    return r.returncode, calls.read_text().splitlines() if calls.exists() else [], r.stdout + r.stderr


def test_the_lock_drops_cap_sys_rawio_from_pid_1(tmp_path):
    rc, calls, out = run_lock(tmp_path, FULL)
    assert rc == 0 and calls[0] == "daemon-reexec" and "left PID 1's bounding set" in out, (calls, out)
    dropin = tmp_path / "run/systemd/system.conf.d/40-tgos-initrd-rawio.conf"
    assert [ln for ln in dropin.read_text().splitlines() if not ln.startswith("#")] == \
        ["[Manager]", "CapabilityBoundingSet=~CAP_SYS_RAWIO"]
    assert not (tmp_path / "run/systemd/system.conf.d/40-tgos-initrd-rawio.conf.tmp").exists()


def test_the_lock_does_nothing_where_pid_1_has_dropped_it(tmp_path):
    rc, calls, out = run_lock(tmp_path, CLEAR)
    assert rc == 0 and calls == [] and "already" in out


@pytest.mark.parametrize("status, reexec_rc, clears", [
    (FULL, 1, True),               # daemon-reexec failed
    (FULL, 0, False),              # PID 1 came back with the capability
    (None, 0, False),              # PID 1's status unreadable before and after
])
def test_a_lock_that_did_not_take_fails_the_unit(tmp_path, status, reexec_rc, clears):
    rc, calls, out = run_lock(tmp_path, status, reexec_rc=reexec_rc, reexec_clears=clears)
    assert rc == 1 and "daemon-reexec" in calls, (calls, out)


def test_the_lock_runs_first_and_waits_for_nothing():
    """It runs on protected starts only, in the initrd, before udev, dracut's hooks and the boot splash; it may not wait for a
    device (devices come from udev, which is ordered after it), and its failure does not stop the start."""
    s = _settings(PIN / "tgos-rawio-lock.service")
    assert "DefaultDependencies=no" in s and "ConditionPathExists=/etc/initrd-release" in s
    assert "ConditionKernelCommandLine=tgos.mode=protected" in s
    before = " ".join(x.split("=", 1)[1] for x in s if x.startswith("Before="))
    for unit in ("sysinit.target", "systemd-udevd.service", "systemd-udev-trigger.service", "dracut-cmdline.service",
                 "dracut-pre-udev.service", "plymouth-start.service", "initrd-switch-root.target"):
        assert unit in before.split(), unit
    after = [x.split("=", 1)[1] for x in s if x.startswith(("After=", "Requires=", "Wants=", "BindsTo="))]
    assert after == ["systemd-journald.socket"], after
    assert not any(x.startswith(("FailureAction", "SuccessAction", "OnFailure")) for x in s)


def test_the_initrd_carries_the_lock_and_the_measurement_comes_after_it():
    setup = (PIN / "module-setup.sh").read_text()
    assert 'inst_simple "$moddir/tgos-rawio-lock.sh" /usr/libexec/tgos-rawio-lock' in setup
    assert 'inst_simple "$moddir/tgos-rawio-lock.service" "$systemdsystemunitdir/tgos-rawio-lock.service"' in setup
    assert '$SYSTEMCTL -q --root "$initdir" add-wants sysinit.target tgos-rawio-lock.service' in setup
    assert '"$initdir/usr/libexec/tgos-rawio-lock"' in setup                               # made executable
    assert "inst_multiple sha256sum readlink lsattr sleep systemctl smartctl" in setup
    s = _settings(PIN / "tgos-measure-deployment.service")
    assert "tgos-rawio-lock.service" in next(x for x in s if x.startswith("After=")).split()



_INSTALL = r"""
set -euo pipefail
moddir=$1 initdir=$2 systemdsystemunitdir=/usr/lib/systemd/system
inst_multiple() { printf '%s\n' "$@" >> "$initdir/.inst_multiple"; }
inst_simple() { local dst=${2:-$1}; mkdir -p "$initdir$(dirname "$dst")"; cp "$1" "$initdir$dst"; }
derror() { echo "derror: $*" >&2; }
fake_systemctl() {   # -q --root DIR add-wants TARGET UNIT, as dracut's $SYSTEMCTL is called
    [ "$1 $2 $4" = "-q --root add-wants" ] || { echo "unexpected systemctl $*" >&2; return 1; }
    mkdir -p "$3/etc/systemd/system/$5.wants"
    ln -s "/usr/lib/systemd/system/$6" "$3/etc/systemd/system/$5.wants/$6"
}
SYSTEMCTL=fake_systemctl
source "$moddir/module-setup.sh"
install
"""


def installed_tree(tmp_path: Path) -> Path:
    """Run module-setup.sh's install() with dracut's helpers replaced by copies into a directory, so a test sees what
    the initramfs gets, not what the script's text says (review RC-7: a commented or unreached line has the same text)."""
    tree = tmp_path / "initrd"
    tree.mkdir()
    r = subprocess.run(["bash", "-c", _INSTALL, "install", str(PIN), str(tree)], capture_output=True, text=True,
                       env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    assert r.returncode == 0, r.stderr
    return tree


SYSTEM_CONF_DIRS = ("etc/systemd/system.conf.d", "run/systemd/system.conf.d", "usr/lib/systemd/system.conf.d",
                    "usr/local/lib/systemd/system.conf.d")


def test_the_initramfs_restarts_instead_of_freezing_as_installed(tmp_path):
    """E-262, D-265: after install() the initramfs has two files with manager settings from this module, CrashAction=reboot and
    the place of the PC's /etc/fstab, each in the [Manager] section of a .conf file in a directory systemd's PID 1 reads
    (systemd-system.conf(5)), and nothing else there; the drop-in of the lock (D-129) is written at start time to /run, not
    shipped."""
    tree = installed_tree(tmp_path)
    found = {}
    for d in SYSTEM_CONF_DIRS:
        for f in sorted((tree / d).glob("*")):
            found[f"{d}/{f.name}"] = _settings(f)
    assert found == {
        "usr/lib/systemd/system.conf.d/99-tgos-crash-reboot.conf": ["[Manager]", "CrashAction=reboot", "CrashShell=no"],
        "usr/lib/systemd/system.conf.d/99-tgos-own-mounts.conf": ["[Manager]", "ManagerEnvironment=SYSTEMD_SYSROOT_FSTAB=/dev/null",
                                                                  "DefaultEnvironment=SYSTEMD_SYSROOT_FSTAB=/dev/null"]}
    stray = [p for p in tree.rglob("*.conf") if "CrashAction" in p.read_text() and "system.conf.d" not in str(p)]
    assert stray == []


def test_the_install_step_installs_and_starts_every_piece(tmp_path):
    """The lock, the measurement and the config unit are in the tree, executable, and wanted by their targets."""
    tree = installed_tree(tmp_path)
    for prog in ("tgos-measure-deployment", "tgos-pin-config", "tgos-pcr-cap", "tgos-rawio-lock", "tgos-initrd-smart",
                 "tgos-panic-restart"):
        p = tree / "usr/libexec" / prog
        assert p.is_file() and os.access(p, os.X_OK), prog
    wants = {(p.parent.name, p.name) for p in (tree / "etc/systemd/system").glob("*.wants/*")}
    assert wants == {("initrd-root-fs.target.wants", "tgos-pin-config.service"),
                     ("initrd.target.wants", "tgos-measure-deployment.service"),
                     ("sysinit.target.wants", "tgos-rawio-lock.service"),
                     ("sysinit.target.wants", "tgos-initrd-smart.service"),
                     ("sysinit.target.wants", "tgos-panic-restart.service")}
    for unit in ("tgos-measure-deployment.service", "tgos-pin-config.service", "tgos-rawio-lock.service", "tgos-initrd-smart.service",
                 "tgos-panic-restart.service",
                 "systemd-pcrphase-initrd.service.d/tgos-protected.conf", "emergency.service.d/tgos-pcr-cap.conf",
                 "rescue.service.d/tgos-pcr-cap.conf", "dracut-emergency.service.d/tgos-pcr-cap.conf"):
        assert (tree / "usr/lib/systemd/system" / unit).is_file(), unit
    assert {"sha256sum", "readlink", "lsattr", "sleep", "systemctl", "smartctl"} <= set(
        (tree / ".inst_multiple").read_text().split())


@pytest.mark.skipif(not __import__("shutil").which("systemd-analyze"), reason="systemd-analyze is not installed")
def test_systemd_reads_the_crash_action_from_the_installed_tree(tmp_path):
    """systemd's own reader (systemd-analyze cat-config, the drop-in search of PID 1) finds the file in the tree."""
    tree = installed_tree(tmp_path)
    r = subprocess.run(["systemd-analyze", "cat-config", f"--root={tree}", "systemd/system.conf"],
                       capture_output=True, text=True)
    assert "99-tgos-crash-reboot.conf" in r.stdout and "CrashAction=reboot" in r.stdout, r.stdout + r.stderr
    assert "ManagerEnvironment=SYSTEMD_SYSROOT_FSTAB=/dev/null" in r.stdout, r.stdout + r.stderr


# --- the whole measurement, in a system root the test makes -----------------------------------------------------------------
PROTECTED_LINE = f"BOOT_IMAGE=(hd0,gpt2)/vmlinuz root=UUID=x rw ostree={TARGET} tgos.mode=protected"
CFS = b"composefs image of a published deployment\n"


def fake_sysroot(tmp_path: Path, options: str = "ro,lowerdir+=/x,datadir+=/y,verity=require", init: str = "file",
                 more: tuple[str, ...] = (), physical: int = 1) -> Path:
    """A system root as ostree-prepare-root leaves it: the deployment at /sysroot (an overlay whose source is composefs), the
    physical root at /sysroot/sysroot, the boot link `ostree=` names, the deployment's .ostree.cfs, and the system's init
    (/usr/lib/systemd/systemd, /sbin -> usr/sbin, /usr/sbin/init -> ../lib/systemd/systemd, as on Fedora). `init`: file,
    missing (the object behind it is gone: kernel 7.3 answers ENOENT), dir (not a regular file) or dangling. The mount table is
    the one a VM's initrd had before the switch (evidence/pinning/E-231/a/initrd-at-pre-switch-root.txt); `more`: further mount
    points, seen from /sysroot; `physical`: how many mounts there are at /sysroot/sysroot."""
    root = (tmp_path / "sys").resolve() / "sysroot"
    deploy = root / "sysroot/ostree/deploy/default/deploy/0123abcd.0"
    deploy.mkdir(parents=True)
    (deploy / ".ostree.cfs").write_bytes(CFS)
    link = root / ("sysroot" + TARGET)
    link.parent.mkdir(parents=True)
    link.symlink_to(deploy)
    (root / "usr/lib/systemd").mkdir(parents=True)
    (root / "usr/sbin").mkdir(parents=True)
    (root / "sbin").symlink_to("usr/sbin")
    (root / "usr/sbin/init").symlink_to("../lib/systemd/systemd")
    systemd = root / "usr/lib/systemd/systemd"
    if init == "file":
        systemd.write_bytes(b"\x7fELF")
    elif init == "dir":
        systemd.mkdir()
    elif init == "dangling":
        (root / "usr/sbin/init").unlink()
        (root / "usr/sbin/init").symlink_to("../lib/systemd/gone")
        systemd.write_bytes(b"\x7fELF")
    elif init == "unopenable":                  # a regular file by stat whose open fails, as overlayfs's for a lost object
        systemd.symlink_to(_UNOPENABLE)
    (root.parent / "mountinfo").write_text(
        f"1 0 0:20 / / rw,relatime - tmpfs none rw\n"
        f"2 1 0:21 / {root} ro,relatime shared:2 - overlay composefs {options}\n"
        f"3 2 0:22 /deploy/etc {root}/etc rw,relatime shared:3 - btrfs /dev/vda3 rw\n"
        + f"4 2 0:22 / {root}/sysroot rw,relatime shared:3 - btrfs /dev/vda3 rw\n" * physical
        + f"5 4 0:22 /var {root}/sysroot/ostree/deploy/default/var rw,relatime shared:3 - btrfs /dev/vda3 rw\n"
        + "".join(f"{n} 2 0:30 / {root}{m} rw,relatime shared:9 - btrfs /dev/vdb rw\n" for n, m in enumerate(more, 6)))
    return root


@pytest.mark.parametrize("options, mode", [("ro,lowerdir+=/x,datadir+=/y,verity=require", "composefs-verity"),
                                           ("ro,lowerdir+=/x,datadir+=/y", "composefs")])
def test_a_whole_protected_start_measures_the_composefs_image(tmp_path, options, mode):
    """The word K-11 reads, end to end: the deployment that `ostree=` names, the overlay's verity option, the SHA-256 of
    the .ostree.cfs file."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True,
                    sysroot=fake_sysroot(tmp_path, options=options))
    assert rc == 0 and calls == [f"tgos-deployment:{mode}:cfs-sha256:{hashlib.sha256(CFS).hexdigest()}"], (
        calls, (tmp_path / "output.txt").read_text())


MOUNTED_OVER = "tgos-deployment:unpinned:mounted-over"


@pytest.mark.parametrize("where", ["/usr", "/usr/lib/systemd", "/opt", "/sysrootx", "/sysroot/ostree/repo", "/etcetera", "/varied",
                                   "/sysroot/ostree/deploy/default/deploy/0123abcd.0", "/sysroot/ostree/deploy/other/var",
                                   "/sysroot/ostree/deploy/default/var/lib"])
def test_a_mount_over_the_measured_system_is_never_pinned(tmp_path, where):
    """KI-314, D-265: what is mounted over a part of the deployment runs instead of what the digest names. Before, such a start
    was measured as pinned: ostree's hotfix (an overlay on /usr) and systemd's reading of the PC's /etc/fstab make such mounts."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path, more=(where,)))
    out = (tmp_path / "output.txt").read_text()
    assert rc == 0 and calls == [MOUNTED_OVER], (calls, out)
    assert f"something else is mounted over the deployment: " in out and where in out


@pytest.mark.parametrize("physical", [0, 2])
def test_the_place_the_digest_is_read_from_is_mounted_once(tmp_path, physical):
    """The .ostree.cfs is read below /sysroot/sysroot: a second mount there would show another file than the one composefs uses."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True,
                    sysroot=fake_sysroot(tmp_path, physical=physical))
    assert rc == 0 and calls == [MOUNTED_OVER], calls
    assert f"the physical root, {physical} times" in (tmp_path / "output.txt").read_text()


@pytest.mark.parametrize("where", ["/var", "/var/home", "/boot", "/boot/efi", "/etc", "/etc/ssh"])
def test_mounts_in_places_no_measurement_covers_change_nothing(tmp_path, where):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path, more=(where,)))
    assert rc == 0 and calls == [f"tgos-deployment:composefs-verity:cfs-sha256:{hashlib.sha256(CFS).hexdigest()}"], calls


def test_the_measurement_comes_after_every_mount_of_the_initrd():
    """KI-314: a mount made after the look at the mount table would not be seen. initrd-parse-etc.service starts what the PC's
    /etc/fstab asks for and then these two targets, which wait for the mounts."""
    after = [w for line in (PIN / "tgos-measure-deployment.service").read_text().splitlines() if line.startswith("After=")
             for w in line[6:].split()]
    assert {"ostree-prepare-root.service", "initrd-parse-etc.service", "initrd-fs.target", "initrd-usr-fs.target"} <= set(after)


def _unopenable() -> str | None:
    """A file that stat calls regular and that even root cannot open for reading: a write-only sysctl (procfs checks its
    mode for root too)."""
    for f in ("/proc/sys/vm/drop_caches", "/proc/sys/vm/compact_memory"):
        try:
            if os.path.isfile(f):
                open(f, "rb").close()
        except PermissionError:
            return f
        except OSError:
            continue
    return None


_UNOPENABLE = _unopenable()


@pytest.mark.parametrize("init", ["missing", "dir", "dangling", pytest.param("unopenable", marks=pytest.mark.skipif(
    _UNOPENABLE is None, reason="no write-only sysctl file here"))])
def test_a_system_whose_init_does_not_open_is_not_pinned_and_restarts(tmp_path, init):
    """Review RC-2 of E-262: when /sbin/init does not exist after the switch (ENOENT), systemd v262 starts /bin/sh from the
    system as PID 1, a root shell. On kernel 7.3 a missing ostree object answers ENOENT at open, so the init must open in
    the initrd before a pinned word is measured. E-372 (KI-152, seen in a lab VM): the start waited at that shell, so the
    word is measured and then the unit fails, and its FailureAction restarts the PC, a start GRUB counts."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True,
                    sysroot=fake_sysroot(tmp_path, init=init))
    out = (tmp_path / "output.txt").read_text()
    assert rc != 0 and calls == ["tgos-deployment:unpinned:init"], (rc, calls, out)
    assert "the system's init" in out and "restarting" in out


def test_the_reason_for_the_restart_reaches_the_kernels_log_at_error_level(tmp_path):
    """The release thread's review of E-372: the restart throws the initrd's journal away, so the reason goes to the
    kernel's log too, at error level (<3>), which the console shows even with 'quiet'. A healthy start writes nothing."""
    run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path, init="missing"))
    lines = (tmp_path / "kmsg").read_text().splitlines()
    assert len(lines) == 1 and lines[0].startswith("<3>tgos-measure-deployment: the system's init ") and \
        "does not open" in lines[0] and "restarting" in lines[0], lines
    (tmp_path / "kmsg").unlink()
    healthy = tmp_path / "healthy"
    healthy.mkdir()
    run(healthy, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(healthy))
    assert not (healthy / "kmsg").exists()


@pytest.mark.parametrize("tpm2", [True, False])
@pytest.mark.parametrize("extend_rc", [0, 1])
def test_a_missing_init_restarts_whether_or_not_its_word_was_measured(tmp_path, tpm2, extend_rc):
    """E-372: the restart does not depend on the measurement. Without a TPM in the firmware the word is graceful, and a
    failed measurement fails the unit anyway (since E-377 the posture word's, which comes first)."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=tpm2, rc=extend_rc,
                    sysroot=fake_sysroot(tmp_path, init="missing"))
    word = ("--graceful " if not tpm2 else "") + "tgos-deployment:unpinned:init"
    assert rc != 0 and calls == ([] if extend_rc else [word]), (rc, calls)


def test_a_system_whose_init_opens_is_measured_and_goes_on(tmp_path):
    """The other side of E-372: with the init there, the unit succeeds and no restart follows."""
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", PROTECTED_LINE, tpm2=True, sysroot=fake_sysroot(tmp_path))
    assert rc == 0 and len(calls) == 1 and calls[0].startswith("tgos-deployment:composefs-verity:cfs-sha256:"), calls


def _earlier_word(tmp_path: Path, case: str) -> tuple[str, Path | None, str]:
    """A protected start that stops at an unpinned word before the init check's own word: (command line, /proc, word)."""
    root = tmp_path / "sys/sysroot"
    if case == "cmdline":
        return PROTECTED_LINE + " \x01", None, "tgos-deployment:unpinned:cmdline"
    if case == "rawio":
        return PROTECTED_LINE, fake_proc(tmp_path, pid1="000001ffffffffff"), "tgos-deployment:unpinned:rawio"
    if case == "ostree-path":
        return PROTECTED_LINE.replace(f"ostree={TARGET}", "ostree=/elsewhere/0"), None, "tgos-deployment:unpinned:ostree-path"
    if case == "no-composefs-image":
        next(root.glob("sysroot/ostree/deploy/*/deploy/*/.ostree.cfs")).unlink()
        return PROTECTED_LINE, None, "tgos-deployment:unpinned:no-composefs-image"
    if case == "not-composefs":
        (root.parent / "mountinfo").write_text(f"1 0 0:20 / / rw,relatime - tmpfs none rw\n"
                                               f"2 1 0:21 / {root.resolve()} ro - btrfs /dev/sda3 ro\n")
        return PROTECTED_LINE, None, "tgos-deployment:unpinned:not-composefs"
    raise AssertionError(case)


@pytest.mark.parametrize("case", ["cmdline", "rawio", "ostree-path", "no-composefs-image", "not-composefs"])
@pytest.mark.parametrize("init", ["missing", "file"])
def test_every_word_sees_the_init_check(tmp_path, case, init):
    """Review RE372-1: the init is checked before any word, so a start that stops at an earlier unpinned reason restarts
    too when its init does not open; with the init there the same word is measured and the start goes on."""
    sysroot = fake_sysroot(tmp_path, init=init)
    line, proc, word = _earlier_word(tmp_path, case)
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", line, tpm2=True, proc=proc, sysroot=sysroot)
    assert calls == [word], (calls, (tmp_path / "output.txt").read_text())
    assert (rc != 0) == (init == "missing"), (rc, (tmp_path / "output.txt").read_text())


def test_the_measuring_unit_ends_before_the_switch_and_its_failure_counts():
    """Review RE372-4: what makes the restart come before the switch. The unit is a oneshot that initrd.target waits for
    (Before=, and install() links it into initrd.target's wants), and a failing ExecStart is not ignored ('-')."""
    unit = (PIN / "tgos-measure-deployment.service").read_text().splitlines()
    assert "Type=oneshot" in unit
    assert "ExecStart=/usr/libexec/tgos-measure-deployment" in unit
    assert sum(line.startswith("ExecStart") for line in unit) == 1
    before = [w for line in unit if line.startswith("Before=") for w in line[len("Before="):].split()]
    assert {"initrd-switch-root.target", "initrd.target"} <= set(before)
    setup = (PIN / "module-setup.sh").read_text()
    assert '$SYSTEMCTL -q --root "$initdir" add-wants initrd.target tgos-measure-deployment.service' in setup


def test_the_unit_whose_failure_restarts_runs_on_protected_starts_only():
    """E-372: the restart for a missing init comes from the measuring unit's FailureAction, and that unit runs on
    protected starts only. A General start keeps systemd's fallback shell, the last way in when both versions share the
    broken file (the release thread's review)."""
    unit = (PIN / "tgos-measure-deployment.service").read_text().splitlines()
    assert "FailureAction=reboot-force" in unit
    assert "ConditionKernelCommandLine=tgos.mode=protected" in unit
    assert sum(line.startswith("FailureAction=") for line in unit) == 1


def test_the_init_check_reads_the_paths_systemd_runs():
    """systemd v262's do_reexecute: SYSTEMD_BINARY_PATH (/usr/lib/systemd/systemd), then /sbin/init; the check opens both
    and comes before the digest, so no pinned word follows a failed open."""
    text = (PIN / "tgos-measure-deployment.sh").read_text()
    loop = "for init in /sysroot/usr/lib/systemd/systemd /sysroot/sbin/init; do"
    assert loop in text
    assert text.index(loop) < text.index('out=$(sha256sum -b < "$cfs")')
    assert '{ : < "$init"; }' in text and '[ -f "$init" ]' in text


# --- release review point 2: the init the initrd opens is the one systemd runs ------------------------------------------------
def _image(tmp_path: Path, sbin: str = "usr/sbin", init: str = "../lib/systemd/systemd", systemd: str = "file") -> Path:
    root = tmp_path / "image"
    (root / "usr/lib/systemd").mkdir(parents=True)
    (root / "usr/sbin").mkdir(parents=True)
    if sbin:
        (root / "sbin").symlink_to(sbin)
    (root / "usr/sbin/init").symlink_to(init)
    if systemd == "file":
        (root / "usr/lib/systemd/systemd").write_bytes(b"\x7fELF")
    elif systemd == "link":
        (root / "usr/lib/systemd/systemd-real").write_bytes(b"\x7fELF")
        (root / "usr/lib/systemd/systemd").symlink_to("/usr/lib/systemd/systemd-real")
    return root


def test_fedoras_relative_init_links_pass(tmp_path):
    from tgos.policy.deployment import init_link_problems, resolve_in_root
    root = _image(tmp_path)
    assert init_link_problems(root) == []
    assert resolve_in_root(root, "sbin/init") == "usr/lib/systemd/systemd"


@pytest.mark.parametrize("kw, why", [
    ({"init": "/usr/lib/systemd/systemd"}, "absolute link"),                     # in the initrd: the initrd's own systemd
    ({"sbin": "/usr/sbin"}, "absolute link"),
    ({"init": "../lib/systemd/other"}, "leads to"),
    ({"init": "../../../../lib/systemd/systemd"}, "above the image's root"),
    ({"systemd": "missing"}, "not a regular file"),
    ({"systemd": "link"}, "absolute link"),
])
def test_an_init_the_initrd_could_not_check_stops_the_build(tmp_path, kw, why):
    from tgos.policy.deployment import init_link_problems
    problems = init_link_problems(_image(tmp_path, **kw))
    assert problems and any(why in p for p in problems), problems


def test_a_link_loop_is_a_problem_not_a_hang(tmp_path):
    from tgos.policy.deployment import init_link_problems
    root = _image(tmp_path, init="init2")
    (root / "usr/sbin/init2").symlink_to("init")
    assert any("more than 16" in p for p in init_link_problems(root))


def test_the_image_build_checks_the_init_links():
    build = (ROOT / "image/build/build.sh").read_text()
    assert "from tgos.policy.deployment import init_link_problems" in build
    assert '+ init_link_problems(Path("/"))' in build
    from tgos.policy.deployment import INIT_NAMES
    text = (PIN / "tgos-measure-deployment.sh").read_text()
    assert "for init in " + " ".join(f"/sysroot/{n}" for n in INIT_NAMES) + "; do" in text
