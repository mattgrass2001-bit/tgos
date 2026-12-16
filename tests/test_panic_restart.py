"""D-130: from the initramfs until greenboot's check has passed, a kernel panic restarts the PC after 10 s.

GRUB counts every start (D-135) and starts the previous version after four counted starts that did not pass greenboot's check.
A kernel panic leaves a PC stopped (kernel.panic = 0, the kernel's default), so the count only went on when somebody restarted
the PC. The case found in the release thread's review of PR 178: the system's init opens but cannot be loaded (an object behind
one of its libraries is missing, KI-152), the new PID 1 ends at once and the kernel panics; systemd's CrashAction=reboot does
not cover that, since the initramfs's systemd has already handed PID 1 over.

tgos-panic-restart (initramfs, every start) sets kernel.panic to 10 where it is 0 and notes it in /run; tgos-panic-restart-end
(real root, after greenboot-success.target) puts the system's own setting back. These tests run both programs with stand-ins
for /proc/sys/kernel/panic, /run and systemd-sysctl, and read the units, module-setup.sh, build.sh and greenboot's stored units.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PIN = ROOT / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
START = PIN / "tgos-panic-restart.sh"
START_UNIT = PIN / "tgos-panic-restart.service"
END = ROOT / "image/files/usr/libexec/tgos/tgos-panic-restart-end"
END_UNIT = ROOT / "image/files/usr/lib/systemd/system/tgos-panic-restart-end.service"
BUILD = ROOT / "image/build/build.sh"
GREENBOOT = ROOT / "evidence/fixes/boot-counting/sources"


def _copy(tmp_path: Path, script: Path, panic: Path, mark: Path, sysctl: Path | None = None) -> Path:
    text = script.read_text()
    swaps = [("\nPANIC=/proc/sys/kernel/panic\n", f"\nPANIC={panic}\n"), ("\nMARK=/run/tgos-panic-restart\n", f"\nMARK={mark}\n")]
    if sysctl is not None:
        swaps.append(("\nSYSCTL=/usr/lib/systemd/systemd-sysctl\n", f"\nSYSCTL={sysctl}\n"))
    for old, new in swaps:
        assert text.count(old) == 1, old
        text = text.replace(old, new)
    copy = tmp_path / script.name
    copy.write_text(text)
    return copy


def _read_only_zero() -> Path | None:
    """A file that reads 0 and that even root cannot write: a read-only sysctl (proc_sys_permission() checks root against the
    owner's bits), so the test runs as root too, as CI does."""
    for name in ("kernel/bootloader_version", "fs/aio-nr", "kernel/hung_task_detect_count", "fs/quota/drops"):
        f = Path("/proc/sys") / name
        try:
            if f.read_text().strip() == "0" and not os.access(f, os.W_OK):
                return f
        except OSError:
            continue
    return None


def start(tmp_path: Path, value: str | None, writable: bool = True) -> tuple[int, str, Path, Path]:
    panic, mark = tmp_path / "panic", tmp_path / "run/tgos-panic-restart"
    mark.parent.mkdir(exist_ok=True)
    if value is not None and not writable:
        panic = _read_only_zero()
    elif value is not None:
        panic.write_text(value + "\n")
    r = subprocess.run(["bash", str(_copy(tmp_path, START, panic, mark))], capture_output=True, text=True, timeout=10,
                       env={"PATH": "/usr/bin:/bin"})
    return r.returncode, r.stdout + r.stderr, panic, mark


def end(tmp_path: Path, value: str, noted: str | None, config: str | None = None) -> tuple[int, str, Path, Path, Path]:
    """Run the real root's program; `config` is what a stand-in systemd-sysctl writes (the system's sysctl.d), None for nothing."""
    panic, mark, calls = tmp_path / "panic", tmp_path / "run/tgos-panic-restart", tmp_path / "sysctl.calls"
    mark.parent.mkdir(exist_ok=True)
    panic.write_text(value + "\n")
    if noted is not None:
        mark.write_text(noted)
    sysctl = tmp_path / "systemd-sysctl"
    sysctl.write_text("#!/bin/bash\n" f'echo "$*" >> {calls}\n' + (f"echo {config} > {panic}\n" if config is not None else ""))
    sysctl.chmod(0o755)
    r = subprocess.run(["bash", str(_copy(tmp_path, END, panic, mark, sysctl))], capture_output=True, text=True, timeout=10,
                       env={"PATH": "/usr/bin:/bin"})
    return r.returncode, r.stdout + r.stderr, panic, mark, calls


def _settings(path: Path) -> list[str]:
    return [ln.strip() for ln in path.read_text().splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def _values(path: Path, key: str) -> list[str]:
    out = []
    for ln in _settings(path):
        if ln.startswith(key + "="):
            out += ln.split("=", 1)[1].split()
    return out


# --- the initramfs's part ------------------------------------------------------------------------------------------------------
def test_a_kernel_panic_restarts_the_pc_from_the_initramfs_on(tmp_path):
    rc, said, panic, mark = start(tmp_path, "0")
    assert rc == 0, said
    assert panic.read_text().strip() == "10" and mark.read_text().strip() == "10"
    assert "restarts the PC after 10 s" in said


@pytest.mark.parametrize("value", ["5", "-1", "30", "", "garbage"])
def test_a_timeout_set_before_tgos_is_left_alone(tmp_path, value):
    """A `panic=` parameter, the kernel's build (CONFIG_PANIC_TIMEOUT) or anything earlier: not TGOS's to change, and the real
    root must not put back 0 over it (no note)."""
    rc, said, panic, mark = start(tmp_path, value)
    assert rc == 0, said
    assert panic.read_text() == value + "\n" and not mark.exists()
    assert "left as it is" in said


def test_a_kernel_without_the_setting_gets_no_note(tmp_path):
    rc, said, panic, mark = start(tmp_path, None)
    assert rc == 0 and not mark.exists() and not panic.exists(), said


@pytest.mark.skipif(_read_only_zero() is None, reason="no read-only sysctl that reads 0 on this machine")
def test_a_setting_that_does_not_take_fails_the_unit_and_notes_nothing(tmp_path):
    rc, said, panic, mark = start(tmp_path, "0", writable=False)
    assert rc == 1 and not mark.exists(), said
    assert panic.read_text().strip() == "0"


def test_the_initramfs_part_runs_on_every_start_before_udev():
    """Every start: GRUB counts General starts too (D-135). Before udev, which loads the drivers a new kernel may panic in.
    `!panic`: a `panic=` parameter is the owner's choice (systemd.unit(5): a word without `=` matches `panic=...` too)."""
    s = _settings(START_UNIT)
    assert "DefaultDependencies=no" in s and "ConditionPathExists=/etc/initrd-release" in s
    assert _values(START_UNIT, "ConditionKernelCommandLine") == ["!panic", "!sysctl.kernel.panic", "!sysctl/kernel/panic"]
    before = _values(START_UNIT, "Before")
    assert {"systemd-modules-load.service", "dracut-pre-udev.service", "systemd-udevd.service", "systemd-udev-trigger.service",
            "sysinit.target", "initrd-switch-root.target"} <= set(before)
    for key in ("After", "Requires", "Wants", "BindsTo", "Requisite"):
        assert _values(START_UNIT, key) == [], key
    assert "Type=oneshot" in s and "ExecStart=/usr/libexec/tgos-panic-restart" in s


def test_the_initramfs_part_is_not_ordered_against_the_lock():
    """tgos-rawio-lock waits for nothing (D-129); this unit adds no ordering in either direction."""
    assert not any("tgos-rawio-lock" in v for k in ("Before", "After") for v in _values(START_UNIT, k))
    lock = PIN / "tgos-rawio-lock.service"
    assert not any("tgos-panic-restart" in v for k in ("Before", "After") for v in _values(lock, k))


def test_the_initramfs_gets_the_program_and_starts_it(tmp_path):
    from test_pin_initrd_scripts import installed_tree
    tree = installed_tree(tmp_path)
    prog = tree / "usr/libexec/tgos-panic-restart"
    assert prog.is_file() and os.access(prog, os.X_OK)
    assert prog.read_text() == START.read_text()
    assert (tree / "usr/lib/systemd/system/tgos-panic-restart.service").read_text() == START_UNIT.read_text()
    assert (tree / "etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service").is_symlink()


# --- the real root's part ------------------------------------------------------------------------------------------------------
def test_after_the_check_the_systems_own_setting_comes_back(tmp_path):
    rc, said, panic, mark, calls = end(tmp_path, "10", "10\n")
    assert rc == 0, said
    assert panic.read_text().strip() == "0" and not mark.exists()
    assert calls.read_text().split() == ["--prefix=kernel.panic"]


def test_a_sysctl_d_setting_wins_over_the_kernels_default(tmp_path):
    """Bazzite's ramoops recipe writes kernel.panic = 5 to /etc/sysctl.d; it applies again, not 0."""
    rc, said, panic, mark, calls = end(tmp_path, "10", "10\n", config="5")
    assert rc == 0, said
    assert panic.read_text().strip() == "5" and "'5' again" in said


def test_a_setting_changed_since_the_initramfs_is_left_alone(tmp_path):
    rc, said, panic, mark, calls = end(tmp_path, "5", "10\n")
    assert rc == 0, said
    assert panic.read_text().strip() == "5" and not calls.exists() and not mark.exists()


def test_a_note_without_a_line_end_still_counts(tmp_path):
    """Review RP-3: `read` fails at the end of a file without a line end but has read the value."""
    rc, said, panic, mark, calls = end(tmp_path, "10", "10")
    assert rc == 0, said
    assert panic.read_text().strip() == "0" and calls.exists() and not mark.exists()


def test_the_real_root_part_may_write_kernel_parameters():
    """Its sandbox must leave /proc/sys writable (systemd.exec(5): ProtectKernelTunables= makes it read-only), or the setting
    never comes back and the unit fails at every healthy start."""
    s = _settings(END_UNIT)
    for key in ("ProtectKernelTunables", "ReadOnlyPaths", "InaccessiblePaths", "ProtectProc", "ProcSubset", "PrivateUsers",
                "DynamicUser", "User", "CapabilityBoundingSet", "SystemCallFilter"):
        assert not any(ln.startswith(key + "=") for ln in s), key
    assert "ReadWritePaths=/run" in s


def test_without_the_initramfs_note_nothing_happens(tmp_path):
    rc, said, panic, mark, calls = end(tmp_path, "10", None)
    assert rc == 0, said
    assert panic.read_text().strip() == "10" and not calls.exists()


@pytest.mark.parametrize("noted", ["0\n", "\n", "abc\n", "10 ; x\n", "-1\n", "99999\n", "１０\n"])
def test_a_note_that_tgos_does_not_write_changes_nothing(tmp_path, noted):
    rc, said, panic, mark, calls = end(tmp_path, noted.strip() or "0", noted)
    assert rc == 1, said
    assert panic.read_text().strip() == (noted.strip() or "0") and not calls.exists()


def test_both_parts_name_the_same_note_and_the_value_the_end_accepts():
    start_text, end_text = START.read_text(), END.read_text()
    assert "\nMARK=/run/tgos-panic-restart\n" in start_text and "\nMARK=/run/tgos-panic-restart\n" in end_text
    wait = re.search(r"\nWAIT=(\d+)\n", start_text).group(1)
    pattern = re.search(r"\[\[ \$noted =~ (\S+) \]\]", end_text).group(1)
    assert re.fullmatch(pattern, wait) and wait == "10"
    assert "ConditionPathExists=/run/tgos-panic-restart" in _settings(END_UNIT)


def test_the_real_root_part_runs_only_after_a_passed_check():
    """greenboot-success.target is reached only when the check passed; Requisite= fails this unit's job when the target's job
    failed, so after a failed check a panic still restarts the PC and the count goes on."""
    assert _values(END_UNIT, "Requisite") == ["greenboot-success.target"]
    assert _values(END_UNIT, "After") == ["greenboot-success.target"]
    for key in ("Wants", "Requires", "WantedBy", "RequiredBy", "Before"):
        assert _values(END_UNIT, key) == [], key
    assert "[Install]" not in END_UNIT.read_text()
    build = BUILD.read_text()
    assert ("ln -sfn ../tgos-panic-restart-end.service "
            "/usr/lib/systemd/system/greenboot-success.target.wants/tgos-panic-restart-end.service") in build
    assert "bash -n /usr/libexec/tgos/tgos-panic-restart-end" in build


def test_greenboot_reaches_its_success_target_only_after_a_passed_check():
    """The stored units of greenboot 0.16.7 (the base's version): the check is RequiredBy= greenboot-success.target, which is
    ordered after it. A change in greenboot that breaks this must be seen here."""
    check = _settings(GREENBOOT / "v0.16.7-greenboot-healthcheck.service")
    target = _settings(GREENBOOT / "v0.16.7-greenboot-success.target")
    assert "RequiredBy=greenboot-success.target" in check and "Wants=greenboot-success.target" in check
    assert "After=greenboot-healthcheck.service" in target
