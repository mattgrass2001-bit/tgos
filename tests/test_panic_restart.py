"""D-130: from the initramfs until greenboot's check has passed, a kernel panic restarts the PC after 30 s.

GRUB counts every start (D-135) and starts the previous version after four counted starts that did not pass greenboot's check.
A kernel panic leaves a PC stopped (kernel.panic = 0, the kernel's default), so the count only went on when somebody restarted
the PC. The case found in the release review of PR 178: the system's init opens but cannot be loaded (an object behind
one of its libraries is missing, KI-152), the new PID 1 ends at once and the kernel panics; systemd's CrashAction=reboot does
not cover that, since the initramfs's systemd has already handed PID 1 over.

tgos-panic-restart (initramfs, every start) sets kernel.panic to 30 where it is 0 and notes it in /run; tgos-panic-restart-end
(real root, after greenboot-success.target) puts the system's own setting back. Since D-250 it then switches the kernel's store in the
firmware and a restart after 10 s on, both or neither, and its `stop` takes the restart back when a shutdown begins. These tests run both
programs with stand-ins for /proc/sys/kernel/panic, /run, /sys, systemd-sysctl, mount and stat, and read the units, module-setup.sh,
build.sh and greenboot's stored units.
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


def end(tmp_path: Path, value: str, noted: str | None, config: str | None = None, allow: str | None = None, backend: str = "(null)", stat: str = "30 1024",
        fails: str = "", args: tuple = ()) -> tuple[int, str, Path, Path, Path]:
    """Run the real root's program; `config` is what a stand-in systemd-sysctl writes (the system's sysctl.d), None for nothing. `allow`: the answer of
    tgos-crash-report. `backend`: the kernel's store before. `stat`: free blocks and their size in efivarfs. `fails`: the one step that does not work:
    mount, armed, on (N changes nothing), panic (10 is not taken)."""
    panic, mark, calls = tmp_path / "panic", tmp_path / "run/tgos-panic-restart", tmp_path / "sysctl.calls"
    for d in ("run/tgos-crash", "crash", "bin"):
        (tmp_path / d).mkdir(parents=True, exist_ok=True)
    panic.write_text(value + "\n")
    if noted is not None:
        mark.write_text(noted)
    if allow is not None:
        (tmp_path / "run/tgos-crash/allow").write_text(allow + "\n")
    for name, text in (("disable", "Y\n" if backend != "efi_pstore" else "N\n"), ("backend", backend + "\n"), ("boot_id", "my-boot-id\n")):
        (tmp_path / name).write_text(text)
    sysctl = tmp_path / "systemd-sysctl"
    sysctl.write_text("#!/bin/bash\n" f'echo "$*" >> {calls}\n' + (f"echo {config} > {panic}\n" if config is not None else ""))
    if fails == "armed":
        (tmp_path / "crash").rmdir()
    log = tmp_path / "steps"
    for name, body in (("sync", f'echo "sync $*" >> {log}; exec /usr/bin/sync "$@"'), ("mount", f'echo "mount $*" >> {log}; {"exit 1" if fails == "mount" else "exit 0"}'), ("stat", f'[ "$*" = "-f -c %a %S {tmp_path}/efivars" ] && echo {stat}')):
        (tmp_path / "bin" / name).write_text(f"#!/bin/bash\n{body}\n")
        (tmp_path / "bin" / name).chmod(0o755)
    sysctl.chmod(0o755)
    text = END.read_text()
    for name, path in (("PANIC", panic), ("MARK", mark), ("SYSCTL", sysctl), ("ALLOW", tmp_path / "run/tgos-crash/allow"), ("OURS", tmp_path / "run/tgos-crash/restart"),
                       ("ARMED", tmp_path / "crash/armed"), ("BOOT_ID", tmp_path / "boot_id"), ("DISABLE", tmp_path / "disable"), ("BACKEND", tmp_path / "backend"),
                       ("PSTORE", tmp_path / "pstore"), ("EFIVARS", tmp_path / "efivars")):
        text, n = re.subn(rf"^{name}=/\S+$", f"{name}={path}", text, flags=re.M)
        assert n == 1, name
    # The kernel changes its store when Y or N is written; plain files do not. So `echo` does it here.
    text = text.replace("export LC_ALL=C\n", f"""export LC_ALL=C
echo() {{
    builtin echo "$@" || return 1
    [ "$*" = Y ] && builtin echo "off" >> {log} && builtin echo "(null)" > {tmp_path}/backend
    [ "$*" = N ] && builtin echo "on" >> {log} && [ -z "{'x' if fails == 'on' else ''}" ] && builtin echo efi_pstore > {tmp_path}/backend
    [ "$*" = 10 ] && [ -n "{'x' if fails == 'panic' else ''}" ] && builtin echo 0 > {panic}
    return 0
}}
""", 1)
    if fails == "zero":                                     # the write of 0 to kernel.panic
        text = text.replace('echo 0 > "$PANIC" ||', "false ||")
    copy = tmp_path / END.name
    copy.write_text(text)
    r = subprocess.run(["bash", str(copy), *args], capture_output=True, text=True, timeout=10, env={"PATH": f"{tmp_path}/bin:/usr/bin:/bin"})
    return r.returncode, r.stdout + r.stderr, panic, mark, calls


def steps(tmp_path: Path) -> list[str]:
    f = tmp_path / "steps"
    return f.read_text().split("\n")[:-1] if f.exists() else []


def store_on(tmp_path: Path) -> bool:
    return (tmp_path / "backend").read_text() == "efi_pstore\n"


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
    assert panic.read_text().strip() == "30" and mark.read_text().strip() == "30"
    assert "restarts the PC after 30 s" in said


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
    rc, said, panic, mark, calls = end(tmp_path, "30", "30\n")
    assert rc == 0, said
    assert panic.read_text().strip() == "0" and not mark.exists()
    assert calls.read_text().split() == ["--prefix=kernel.panic"]


def test_a_sysctl_d_setting_wins_over_the_kernels_default(tmp_path):
    """Bazzite's ramoops recipe writes kernel.panic = 5 to /etc/sysctl.d; it applies again, not 0."""
    rc, said, panic, mark, calls = end(tmp_path, "30", "30\n", config="5")
    assert rc == 0, said
    assert panic.read_text().strip() == "5" and "'5' again" in said and not store_on(tmp_path)


def test_a_setting_changed_since_the_initramfs_is_left_alone(tmp_path):
    rc, said, panic, mark, calls = end(tmp_path, "5", "30\n")
    assert rc == 0, said
    assert panic.read_text().strip() == "5" and not calls.exists() and not mark.exists()


def test_a_note_without_a_line_end_still_counts(tmp_path):
    """Review RP-3: `read` fails at the end of a file without a line end but has read the value."""
    rc, said, panic, mark, calls = end(tmp_path, "30", "30")
    assert rc == 0, said
    assert panic.read_text().strip() == "0" and calls.exists() and not mark.exists()


def test_the_real_root_part_may_write_kernel_parameters():
    """Its sandbox must leave /proc/sys writable (systemd.exec(5): ProtectKernelTunables= makes it read-only), or the setting
    never comes back and the unit fails at every healthy start."""
    s = _settings(END_UNIT)
    for key in ("ProtectKernelTunables", "ReadOnlyPaths", "InaccessiblePaths", "ProtectProc", "ProcSubset", "PrivateUsers",
                "DynamicUser", "User", "SystemCallFilter"):
        assert not any(ln.startswith(key + "=") for ln in s), key
    assert "ReadWritePaths=/run -/var/lib/tgos/crash" in s and "CapabilityBoundingSet=CAP_SYS_ADMIN" in s      # for `mount -o remount` alone


def test_without_the_initramfs_note_nothing_happens(tmp_path):
    rc, said, panic, mark, calls = end(tmp_path, "30", None)
    assert rc == 0, said
    assert panic.read_text().strip() == "30" and not calls.exists()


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
    assert re.fullmatch(pattern, wait) and wait == "30"
    assert re.fullmatch(re.search(r"\[\[ \$ours =~ (\S+) &&", end_text).group(1), re.search(r"\nWAIT=(\d+) ", end_text).group(1))
    assert "ConditionPathExists=/run/tgos-panic-restart" in _settings(END_UNIT)


# --- D-250: a saved report and a restart, both or neither ------------------------------------------------------------------------------------------
def test_with_the_answer_yes_a_panic_is_kept_and_restarts_the_pc(tmp_path):
    rc, said, panic, mark, calls = end(tmp_path, "30", "30\n", allow="yes")
    assert rc == 0, said
    assert panic.read_text().strip() == "10" and (tmp_path / "run/tgos-crash/restart").read_text() == "10\n" and store_on(tmp_path) and not mark.exists()
    assert (tmp_path / "crash/armed").read_text() == "my-boot-id\n" and (tmp_path / "crash/armed").stat().st_mode & 0o777 == 0o600
    # Off and on again, always: the store then stands behind the graphics driver, and the panic screen is drawn before the firmware is called.
    # And the note that a report will be this start's is on the disk before that.
    assert steps(tmp_path) == [f"sync {tmp_path}/crash/armed.new", f"sync {tmp_path}/crash", f"mount -o remount,kmsg_bytes=4096 {tmp_path}/pstore", "off", "on"]


@pytest.mark.parametrize("changed", [{"allow": None}, {"allow": "no: 3 starts in a row ended without a shutdown"}, {"allow": "no: disk"}, {"allow": ""}, {"allow": "yes please"},
                                     {"config": "5"}, {"backend": "ramoops"}, {"backend": "erst"}, {"backend": ""}, {"stat": "15 1024"}, {"stat": "0 4096"}, {"stat": ""},
                                     {"stat": "x y"}, {"fails": "mount"}, {"fails": "armed"}, {"fails": "on"}, {"fails": "panic"}], ids=str)
def test_where_one_thing_is_missing_a_panic_stops_the_pc_as_before(tmp_path, changed):
    """Never the store without the restart, and never the restart without the store: an error in the firmware must not cost more than it gives, and a PC that keeps
    no report must not restart in silence."""
    rc, said, panic, mark, calls = end(tmp_path, "30", "30\n", **{"allow": "yes", **changed})
    assert rc == 0, said
    assert panic.read_text().strip() == changed.get("config", "0") and not store_on(tmp_path) and not (tmp_path / "run/tgos-crash/restart").exists(), said
    assert "no automatic restart after a crash" in said or "no saved report after a crash" in said
    assert not list(tmp_path.glob("crash/*.new"))


@pytest.mark.parametrize("room, on", [("16 1024", True), ("16383 1", False), ("16384 1", True), ("4 4096", True), ("3 4096", False)])
def test_the_firmware_needs_room_for_a_dump(tmp_path, room, on):
    end(tmp_path, "30", "30\n", allow="yes", stat=room)
    assert store_on(tmp_path) is on


@pytest.mark.parametrize("value, noted", [("30", "30\n"), ("5", "30\n"), ("30", "x\n")])
def test_a_store_that_the_collector_left_on_goes_off(tmp_path, value, noted):
    """tgos-crash-report was ended by its time limit while it read a dump: the start goes on, and the store does not stay on without the restart."""
    rc, said, panic, mark, calls = end(tmp_path, value, noted, allow="no: the crash of an earlier start could not be read", backend="efi_pstore")
    assert not store_on(tmp_path)
    assert panic.read_text().strip() == {("30", "30\n"): "0", ("5", "30\n"): "5", ("30", "x\n"): "30"}[value, noted]


def test_a_value_that_cannot_be_set_back_fails_the_unit_and_leaves_no_store_on(tmp_path):
    rc, said, panic, mark, calls = end(tmp_path, "30", "30\n", allow="yes", backend="efi_pstore", fails="zero")
    assert rc == 1 and not store_on(tmp_path) and mark.exists() and panic.read_text().strip() == "30" and "could not be set back" in said


@pytest.mark.parametrize("allow", ["no: other store", None])
def test_a_store_that_somebody_else_switched_on_stays_on(tmp_path, allow):
    """This PC's own setting on the command line, or a system in which tgos-crash-report did not run."""
    rc, said, panic, mark, calls = end(tmp_path, "30", "30\n", allow=allow, backend="efi_pstore")
    assert rc == 0 and store_on(tmp_path) and panic.read_text().strip() == "0" and steps(tmp_path) == []


def test_a_shutdown_takes_the_restart_back_and_leaves_the_store_on(tmp_path):
    (tmp_path / "run/tgos-crash").mkdir(parents=True)
    (tmp_path / "run/tgos-crash/restart").write_text("10\n")
    rc, said, panic, mark, calls = end(tmp_path, "10", None, allow="yes", backend="efi_pstore", args=("stop",))
    assert rc == 0, said
    assert panic.read_text().strip() == "0" and calls.read_text().split() == ["--prefix=kernel.panic"] and store_on(tmp_path)
    assert not (tmp_path / "run/tgos-crash/restart").exists()


@pytest.mark.parametrize("ours, value", [("10\n", "5"), ("10\n", "0"), (None, "10"), ("", "10"), ("x\n", "x")])
def test_a_shutdown_touches_only_the_value_that_tgos_wrote(tmp_path, ours, value):
    (tmp_path / "run/tgos-crash").mkdir(parents=True)
    if ours is not None:
        (tmp_path / "run/tgos-crash/restart").write_text(ours)
    rc, said, panic, mark, calls = end(tmp_path, value, None, args=("stop",))
    assert rc == 0 and panic.read_text().strip() == value and not calls.exists(), said


def test_the_answer_and_the_paths_are_those_of_the_collector():
    collector, here = (ROOT / "image/files/usr/libexec/tgos/tgos-crash-report").read_text(), END.read_text()
    assert 'OTHER_STORE = "no: other store"' in collector and "'no: other store'" in here
    assert "/run/tgos-crash/allow" in collector and "\nALLOW=/run/tgos-crash/allow\n" in here
    assert "/var/lib/tgos/crash/armed" in collector and "\nARMED=/var/lib/tgos/crash/armed\n" in here
    assert re.findall(r"^([A-Z_]+)=(/\S+)$", here, re.M) == [
        ("PANIC", "/proc/sys/kernel/panic"), ("MARK", "/run/tgos-panic-restart"), ("SYSCTL", "/usr/lib/systemd/systemd-sysctl"), ("ALLOW", "/run/tgos-crash/allow"),
        ("OURS", "/run/tgos-crash/restart"), ("ARMED", "/var/lib/tgos/crash/armed"), ("BOOT_ID", "/proc/sys/kernel/random/boot_id"),
        ("DISABLE", "/sys/module/efi_pstore/parameters/pstore_disable"), ("BACKEND", "/sys/module/pstore/parameters/backend"), ("PSTORE", "/sys/fs/pstore"),
        ("EFIVARS", "/sys/firmware/efi/efivars")]
    for path in ("/proc/sys/kernel/random/boot_id", "/sys/module/efi_pstore/parameters/pstore_disable", "/sys/module/pstore/parameters/backend", "/sys/fs/pstore", "/sys/firmware/efi/efivars"):
        assert f'"{path}"' in collector, path


def test_the_real_root_part_is_bounded_and_runs_once():
    """All of its settings. With DefaultDependencies=no, for example, nothing would stop it at a shutdown, and a panic there would switch the PC on again."""
    assert sorted(x for x in _settings(END_UNIT) if not x.startswith(("Description=", "Documentation="))) == sorted((
        "[Unit]", "ConditionPathExists=/run/tgos-panic-restart", "Requisite=greenboot-success.target", "After=greenboot-success.target tgos-crash-report.service", "[Service]", "Type=oneshot",
        "RemainAfterExit=yes", "ExecStart=/usr/libexec/tgos/tgos-panic-restart-end", "ExecStop=/usr/libexec/tgos/tgos-panic-restart-end stop", "TimeoutStartSec=20", "TimeoutStopSec=20",
        "ProtectSystem=strict", "ReadWritePaths=/run -/var/lib/tgos/crash", "ProtectHome=yes", "PrivateTmp=yes", "PrivateNetwork=yes", "NoNewPrivileges=yes",
        "CapabilityBoundingSet=CAP_SYS_ADMIN"))


def test_the_real_root_part_runs_only_after_a_passed_check():
    """greenboot-success.target is reached only when the check passed; Requisite= fails this unit's job when the target's job
    failed, so after a failed check a panic still restarts the PC and the count goes on."""
    assert _values(END_UNIT, "Requisite") == ["greenboot-success.target"]
    assert _values(END_UNIT, "After") == ["greenboot-success.target", "tgos-crash-report.service"]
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


def test_the_help_page_says_what_the_code_on_the_crash_screen_is():
    """KI-565: whoever scans it and opens the address sends away the end of the log. The base's kernel must still have that address: tools/kernel-words.py."""
    (part,) = [x for x in (ROOT / "docs/when-something-goes-wrong.md").read_text(encoding="utf-8").split("\n\n") if x.startswith("**The QR code on the crash screen:** you don't need to scan it.")]
    (address,) = re.findall(r"`(github\.com/[^`]+)`", part)
    assert f'"https://{address}"' in (ROOT / "tools/kernel-words.py").read_text()
    for words in ("the end of the system's log", "names of devices, addresses and serial numbers", "sends all of that to GitHub", "keeps the end of the same log on the PC by itself"):
        assert words in part
    script = START.read_text()
    assert "long enough to scan" not in script and "\nWAIT=30\n" in script
