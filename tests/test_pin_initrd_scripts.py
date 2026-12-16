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

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
PROTECTED = (ROOT / "data/protected-kargs.conf").read_text()


def run(tmp_path: Path, script: str, cmdline: str, tpm2: bool, rc: int = 0, shell: str = "sh") -> tuple[int, list[str]]:
    """Run a copy of the script whose fixed paths point into tmp_path; return its exit code and pcrextend's arguments."""
    log = tmp_path / "pcrextend.log"
    fake = tmp_path / "pcrextend"
    fake.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\necho "${{SYSTEMD_FORCE_MEASURE-unset}}" >> "{log}.env"\nexit {rc}\n')
    fake.chmod(0o755)
    (tmp_path / "cmdline").write_text(cmdline + "\n")
    table = tmp_path / "TPM2"
    if tpm2:
        table.write_bytes(b"TPM2")
    text = (PIN / script).read_text()
    for old, new in (("/usr/lib/systemd/systemd-pcrextend", str(fake)), ("/sys/firmware/acpi/tables/TPM2", str(table)),
                     ("/proc/cmdline", str(tmp_path / "cmdline"))):
        assert old in text, old
        text = text.replace(old, new)
    copy = tmp_path / script
    copy.write_text(text)
    r = subprocess.run([shell, str(copy)], capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    return r.returncode, log.read_text().splitlines() if log.exists() else []


# --- tgos-measure-deployment ---------------------------------------------------------------------------------------------
def test_with_a_tpm_in_the_firmware_the_measurement_is_not_graceful(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=True)
    assert rc == 0 and calls == ["tgos-deployment:unpinned:no-ostree"], calls


def test_with_a_tpm_in_the_firmware_a_failed_measurement_fails_the_unit(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-deployment:unpinned:no-ostree"]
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


@pytest.mark.parametrize("answer, rc, verity", [
    ("--------------------V- {cfs}", 0, True),                      # btrfs/ext4: FS_VERITY_FL
    ("-----------------------e----V----- {cfs}", 0, True),
    ("---------------------- {cfs}", 0, False),                      # no fs-verity
    ("-------------e-------- /sysroot/V/x/.ostree.cfs", 0, False),   # a V only in the name
    ("", 1, False),                                                  # lsattr failed (no answer, xfs, no file)
    ("--------------------V- {cfs}", 1, False),                      # failed: its output is not trusted
])
def test_the_initrd_asks_for_verity_only_when_lsattr_shows_it(tmp_path, answer, rc, verity):
    cfs = f"/sysroot{TARGET}/.ostree.cfs"
    fake = tmp_path / "lsattr"
    fake.write_text(f"#!/bin/sh\n[ \"$1\" = -- ] && [ \"$2\" = \"{cfs}\" ] || exit 9\necho '{answer.format(cfs=cfs)}'\nexit {rc}\n")
    fake.chmod(0o755)
    (tmp_path / "cmdline").write_text(f"BOOT_IMAGE=/vmlinuz root=UUID=x ostree={TARGET} rw tgos.mode=protected\n")
    text = (PIN / "tgos-pin-config.sh").read_text()
    for old, new in (("/proc/cmdline", str(tmp_path / "cmdline")), ("/etc/ostree", str(tmp_path / "etc-ostree")),
                     ("lsattr -- ", f"{fake} -- ")):
        assert old in text, old
        text = text.replace(old, new)
    copy = tmp_path / "pin-config.sh"
    copy.write_text(text)
    r = subprocess.run(["sh", str(copy)], capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    conf = tmp_path / "etc-ostree/prepare-root.conf"
    assert r.returncode == 0, r.stderr
    assert conf.exists() is verity, r.stdout
    if verity:
        assert conf.read_text() == "[composefs]\nenabled = verity\n[sysroot]\nreadonly = true\n"


@pytest.mark.parametrize("shell", ["sh", "bash"])
@pytest.mark.parametrize("line", ["tgos.mode=general", "rhgb quiet", 'x="tgos.mode=general" y=protected'])
def test_the_cap_stays_lenient_where_the_word_is_not_named(tmp_path, shell, line):
    """RB1-1's fix takes quotes and backslashes out before it looks, nothing more: a General start keeps its shell
    when the extend fails."""
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", "BOOT_IMAGE=(hd0,gpt2)/vmlinuz " + line, tpm2=True, rc=1, shell=shell)
    assert rc == 0 and calls == ["--graceful tgos-emergency"], (line, rc, calls)
