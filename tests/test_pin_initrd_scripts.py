"""D-115: when the initrd's PCR 11 steps may be skipped, run in a sandbox with a fake systemd-pcrextend.

tgos-measure-deployment and tgos-pcr-cap measure with --graceful (nothing measured, success) only where nothing can be
measured that matters: no TPM 2.0 in the firmware (no ACPI TPM2 table), and for the cap also a boot that is not measured
(systemd.tpm2_measured_os off, as on General boots). Where the firmware has a TPM 2.0, a failed measurement fails the
unit (FailureAction=reboot-force) or keeps the shell from starting, so PCR 11 cannot be left at zero for root to extend
the whole sequence itself (review RV40-1; E-231 C cases 5b and 7c, VIRTUAL).
"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
PROTECTED = (ROOT / "data/protected-kargs.conf").read_text()


def run(tmp_path: Path, script: str, cmdline: str, tpm2: bool, rc: int = 0) -> tuple[int, list[str]]:
    """Run a copy of the script whose fixed paths point into tmp_path; return its exit code and pcrextend's arguments."""
    log = tmp_path / "pcrextend.log"
    fake = tmp_path / "pcrextend"
    fake.write_text(f'#!/bin/sh\necho "$*" >> "{log}"\nexit {rc}\n')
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
    r = subprocess.run(["sh", str(copy)], capture_output=True, text=True, env={"PATH": os.environ.get("PATH", "/usr/bin:/bin")})
    return r.returncode, log.read_text().splitlines() if log.exists() else []


# --- tgos-measure-deployment ---------------------------------------------------------------------------------------------
def test_with_a_tpm_in_the_firmware_the_measurement_is_not_graceful(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=True)
    assert rc == 0 and calls == ["tgos-deployment:unpinned:no-ostree"], calls


def test_with_a_tpm_in_the_firmware_a_failed_measurement_fails_the_unit(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-deployment:unpinned:no-ostree"]
    unit = (PIN / "tgos-measure-deployment.service").read_text()
    assert "FailureAction=reboot-force" in unit and "ConditionSecurity=measured-os" in unit


def test_without_a_tpm_in_the_firmware_the_measurement_is_graceful(tmp_path):
    rc, calls = run(tmp_path, "tgos-measure-deployment.sh", "BOOT_IMAGE=/vmlinuz root=UUID=x", tpm2=False)
    assert rc == 0 and calls == ["--graceful tgos-deployment:unpinned:no-ostree"], calls


# --- tgos-pcr-cap ----------------------------------------------------------------------------------------------------------
def test_a_protected_boot_has_the_measured_word():
    assert any(ln.strip() == "systemd.tpm2_measured_os=1" for ln in PROTECTED.splitlines()), "protected-kargs.conf"


@pytest.mark.parametrize("cmdline", ["tgos.mode=protected systemd.tpm2_measured_os=1",
                                     "systemd.tpm2_measured_os=0 systemd.tpm2_measured_os=yes",
                                     "systemd.tpm2_measured_os",
                                     # spellings systemd reads as on (review RP-2): case-insensitive values, '-' for '_', quotes
                                     "systemd.tpm2_measured_os=YES", "systemd.tpm2_measured_os=On",
                                     "systemd.tpm2-measured-os=1", "systemd.tpm2_measured-os", '"systemd.tpm2_measured_os=1"',
                                     "systemd.tpm2_measured_os='1'",
                                     # named switched off: strict without need, never the other way round
                                     "systemd.tpm2_measured_os=1 systemd.tpm2_measured_os=0", "systemd.tpm2_measured_os=0",
                                     "systemd.tpm2_measured_os=bogus",
                                     # a line in two lines: systemd reads the whole file
                                     "rhgb quiet\nsystemd.tpm2_measured_os=1"])
def test_on_a_line_that_names_the_measured_word_with_a_tpm_the_cap_must_work(tmp_path, cmdline):
    assert run(tmp_path, "tgos-pcr-cap.sh", cmdline, tpm2=True) == (0, ["tgos-emergency"])
    (tmp_path / "pcrextend.log").unlink()
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", cmdline, tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-emergency"], "a failed cap must keep the shell from starting"


@pytest.mark.parametrize("cmdline, tpm2", [
    ("tgos.mode=protected systemd.tpm2_measured_os=1", False),      # no TPM 2.0: nothing to cap
    ("rhgb quiet", True),                                            # General: not a measured boot
    ("rhgb quiet systemd.tpm2_measured", True),                      # not the name
])
def test_elsewhere_the_cap_is_tried_and_its_failure_ignored(tmp_path, cmdline, tpm2):
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", cmdline, tpm2=tpm2, rc=1)
    assert rc == 0 and calls == ["--graceful tgos-emergency"], calls


K11_ON = ["systemd.tpm2_measured_os=1", "systemd.tpm2-measured-os=YES", '"systemd.tpm2_measured_os=on"',
          "systemd.tpm2_measured_os", "systemd.tpm2_measured-os=T", "systemd.tpm2_measured_os=1 systemd.tpm2_measured_os=y",
          "systemd.tpm2_measured_os=TRUE", "rhgb systemd.tpm2_measured_os=1 quiet"]


@pytest.mark.parametrize("line", K11_ON)
def test_the_cap_is_strict_wherever_k11_reads_the_measured_word_as_on(tmp_path, line):
    """Every line the verifier's K-11 reads as measured (checks.measured_os_on, all user-space readings) makes the cap
    strict, so a shell cannot start with PCR 11 uncapped on a boot K-11 could accept (review RP-2)."""
    from tgos.policy import checks, cmdline as kcmd
    proc = "BOOT_IMAGE=(hd0,gpt2)/vmlinuz " + line                    # /proc/cmdline, as the cap and K-11 read it
    assert checks.measured_os_on(kcmd.parse(proc)), "the line must be one K-11 reads as on"
    rc, calls = run(tmp_path, "tgos-pcr-cap.sh", proc, tpm2=True, rc=1)
    assert rc == 1 and calls == ["tgos-emergency"], (line, rc, calls)


def test_every_shell_of_the_initrd_runs_the_cap_and_its_failure_counts():
    conf = (PIN / "tgos-pcr-cap.conf").read_text()
    assert "\nExecStartPre=/usr/libexec/tgos-pcr-cap\n" in conf and "ExecStartPre=-" not in conf
    setup = (PIN / "module-setup.sh").read_text()
    assert 'inst_simple "$moddir/tgos-pcr-cap.sh" /usr/libexec/tgos-pcr-cap' in setup
    assert '"$initdir/usr/libexec/tgos-pcr-cap"' in setup
    assert "for u in emergency rescue dracut-emergency; do" in setup
