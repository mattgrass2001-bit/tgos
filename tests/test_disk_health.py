"""KI-34, D-056: the health of SATA disks is read once at the start of Protected Gaming Mode, before the capability lock.

image/files/usr/libexec/tgos/tgos-disk-health runs as tgos-disk-health.service (check) before tgos-protected-hardening drops CAP_SYS_RAWIO,
and as the user unit tgos-disk-health-notify.service (notify). These tests run its parts with made-up /sys trees and smartctl reports, and
read both units and build.sh. smartctl's exit-status bits are those of smartctl(8), "EXIT STATUS" (smartmontools 7.5).
"""
from __future__ import annotations

import configparser
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
HELPER = FILES / "usr/libexec/tgos/tgos-disk-health"
UNIT = FILES / "usr/lib/systemd/system/tgos-disk-health.service"
USER_UNIT = FILES / "usr/lib/systemd/user/tgos-disk-health-notify.service"
HARDENING = FILES / "usr/lib/systemd/system/tgos-protected-hardening.service"
BOOT = "0b5e1d0c-6a7e-4c1a-9d43-5f2e8a7b9c10"


def load(path: Path = HELPER):
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader("tgos_disk_health", str(path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = saved


dh = load()


def report(passed=True, attrs=(), model="EXAMPLE HDD 1TB", serial="TESTSERIAL", temp=34, hours=1234, errors=0) -> dict:
    """A smartctl --json report as smartmontools 7.5 writes it, cut down to the fields the program reads, plus a (made-up) serial number.
    attrs: (id, name, raw value, formatted raw string or None)."""
    return {"json_format_version": [1, 0], "smartctl": {"version": [7, 5]}, "device": {"name": "/dev/sda", "type": "sat", "protocol": "ATA"},
            "model_name": model, "serial_number": serial, "smart_status": {"passed": passed},
            "ata_smart_attributes": {"revision": 16, "table": [{"id": i, "name": n, "raw": {"value": v, "string": s if s is not None else str(v)}}
                                                               for i, n, v, s in attrs]},
            "ata_smart_error_log": {"summary": {"revision": 1, "count": errors}},
            "temperature": {"current": temp}, "power_on_time": {"hours": hours}}


OK_ATTRS = ((5, "Reallocated_Sector_Ct", 0, None), (9, "Power_On_Hours", 1234, None), (197, "Current_Pending_Sector", 0, None),
            (198, "Offline_Uncorrectable", 0, None))
SATA = "pci0000:00/0000:00:17.0/ata1/host0/target0:0:0/0:0:0:0"
SATA2 = "pci0000:00/0000:00:17.0/ata2/host1/target1:0:0/1:0:0:0"


# --- the verdict -----------------------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("rep,status,verdict", [
    (report(attrs=OK_ATTRS), 0, "ok"),
    (report(attrs=OK_ATTRS), 8, "failing"),                                   # bit 3: DISK FAILING
    (report(passed=False, attrs=OK_ATTRS), 0, "failing"),                    # the JSON says so even if the bit were missing
    (report(attrs=OK_ATTRS), 16, "failing"),                                  # bit 4: prefailure attribute at or below its threshold now
    (report(attrs=OK_ATTRS), 4 | 8, "failing"),                               # bit 2 (some SMART command failed) never hides a failing disk
    (report(passed=False, attrs=OK_ATTRS), 4 | 8 | 16, "failing"),            # smartctl's "SMART RETURN STATUS" fallback: exit 28
    (report(attrs=OK_ATTRS), 4 | 64, "unknown"),                              # a failed command and an old error log, nothing else
    (report(attrs=OK_ATTRS), 4, "unknown"),
    (report(attrs=((5, "Reallocated_Sector_Ct", 8, None),)), 4, "warning"),
    (report(attrs=OK_ATTRS), 32, "warning"),                                  # bit 5: in the past
    (report(attrs=OK_ATTRS), 64, "ok"),                                       # bit 6: the error log never empties; kept as a count only
    (report(attrs=((5, "Reallocated_Sector_Ct", 8, None),)), 0, "warning"),
    (report(attrs=((5, "Reallocated_Sector_Ct", 0x0003_0000_0000, "0 (3 0)"),)), 0, "ok"),   # raw16(raw16): the count is the first number
    (report(attrs=((197, "Current_Pending_Sector", 1, None),)), 0, "warning"),
    (report(attrs=((198, "Offline_Uncorrectable", 2, None),)), 0, "warning"),
    (report(attrs=((198, "Host_Reads_GiB", 5321, None), (197, "ECC_Error_Count", 9, None))), 0, "ok"),   # same ids, other meanings (drivedb)
    (report(attrs=((9, "Power_On_Hours", 99999, None), (194, "Temperature_Celsius", 60, None))), 0, "ok"),
    (report(attrs=OK_ATTRS), 1, "unknown"), (report(attrs=OK_ATTRS), 2, "unknown"), (report(attrs=OK_ATTRS), 2 | 8, "unknown"),
    ({}, 0, "ok"),
])
def test_the_verdict_follows_smartctls_exit_status_and_the_bad_sector_counters(rep, status, verdict):
    got, reasons = dh.judge(rep, status)
    assert got == verdict
    assert bool(reasons) == (verdict != "ok")


def test_a_failing_disk_keeps_its_warning_signs_in_the_reasons():
    verdict, reasons = dh.judge(report(attrs=((5, "Reallocated_Sector_Ct", 120, None), (197, "Current_Pending_Sector", 3, None))), 4 | 8)
    assert verdict == "failing" and reasons[0].startswith("the disk's own health check")
    assert "120 reallocated sectors" in reasons and "3 sectors waiting to be reallocated" in reasons and "some SMART commands to the disk failed" in reasons


# --- which disks ------------------------------------------------------------------------------------------------------------------------------------------------------------

def sysfs(root: Path, disks: dict) -> Path:
    """/sys/class/block/<name>/device -> a device path; partitions and NVMe disks too."""
    for name, path in disks.items():
        dev = root / "devices" / path
        dev.mkdir(parents=True, exist_ok=True)
        blk = root / "class/block" / name
        blk.mkdir(parents=True, exist_ok=True)
        (blk / "device").symlink_to(dev)
    return root


def test_only_whole_disks_behind_the_ata_layer_are_read(tmp_path):
    root = sysfs(tmp_path, {
        "sda": SATA,
        "sdb": "pci0000:00/0000:00:14.0/usb2/2-1/2-1:1.0/host8/target8:0:0/8:0:0:0",          # a USB disk: the bridge decides, left out
        "sdc": SATA2,
        "sda1": SATA + "/block/sda/sda1",                                                       # a partition
        "nvme0n1": "pci0000:00/0000:00:1d.0/0000:3d:00.0/nvme/nvme0",                           # NVMe: its health needs no raw commands
        "sdd": "pci0000:00/0000:00:01.0/0000:01:00.0/host9/port-9:0/end_device-9:0/target9:0:0/9:0:0:0",   # behind a SAS controller
    })
    assert dh.ata_disks(root) == ["sda", "sdc"]
    assert dh.ata_disks(tmp_path / "missing") == []


# --- reading one disk --------------------------------------------------------------------------------------------------------------------------------------------------------

class Smartctl:
    """A stand-in for run_smartctl(name, seconds): answers (exit status, stdout) as smartctl would, and remembers what it was asked."""
    def __init__(self, answers, on_call=None):
        self.answers, self.calls, self.on_call = answers, [], on_call

    def __call__(self, name, seconds):
        self.calls.append((name, seconds))
        if self.on_call:
            self.on_call(name)
        a = self.answers[name]
        if isinstance(a, BaseException):
            raise a
        rep, status = a
        return status, (json.dumps(rep) if status is not None else "")


def test_smartctl_is_asked_only_to_read(monkeypatch):
    seen = {}

    class Proc:
        returncode = 0

        def __init__(self, argv, **kw):
            seen["argv"], seen["kw"] = argv, kw

        def communicate(self, timeout):
            seen["timeout"] = timeout
            return json.dumps(report(attrs=OK_ATTRS)), ""
    monkeypatch.setattr(dh.subprocess, "Popen", Proc)
    entry = dh.read_disk("sda", 8)
    assert seen["argv"] == ["/usr/bin/smartctl", "--json=c", "-H", "-A", "-l", "error", "/dev/sda"] and seen["timeout"] == 8
    # nothing that changes the disk: no -s (SMART on/off), -o (offline tests), -S (attribute autosave), -t (self-test), --set
    assert not set(seen["argv"]) & {"-s", "-o", "-S", "-t", "--set", "-X", "--smart", "--test"}
    assert seen["kw"]["stdin"] == subprocess.DEVNULL
    assert entry == {"disk": "sda", "model": "EXAMPLE HDD 1TB", "verdict": "ok", "reasons": [], "exit_status": 0,
                     "temperature_c": 34, "power_on_hours": 1234}


def test_a_smartctl_stuck_in_the_kernel_is_left_behind_not_waited_for(monkeypatch):
    """A command that waits for the disk in the kernel cannot be killed until it ends (smartctl's own timeout is 60 s): the program kills,
    waits half a second, and goes on."""
    events = []

    class Stuck:
        returncode = None

        def __init__(self, argv, **kw):
            pass

        def communicate(self, timeout):
            events.append(("communicate", timeout))
            raise subprocess.TimeoutExpired("smartctl", timeout)

        def send_signal(self, sig):
            events.append(("signal", sig))

        def wait(self, timeout=None):
            events.append(("wait", timeout))
            raise subprocess.TimeoutExpired("smartctl", timeout)
    monkeypatch.setattr(dh.subprocess, "Popen", Stuck)
    assert dh.run_smartctl("sda", 3) == (None, "")
    assert events == [("communicate", 3), ("signal", dh.signal.SIGKILL), ("wait", 0.5)]
    entry = dh.read_disk("sda", 3)
    assert entry["verdict"] == "warning" and entry["reasons"] == ["the disk did not answer within 3 s"]


def test_a_missing_smartctl_or_garbage_gives_unknown_not_ok():
    assert dh.read_disk("sda", 8, Smartctl({"sda": FileNotFoundError(2, "No such file or directory")}))["verdict"] == "unknown"
    garbage = lambda name, s: (2, "Smartctl open device: /dev/sda failed: Permission denied")
    assert dh.read_disk("sda", 8, garbage)["verdict"] == "unknown"


# --- the result file and the journal --------------------------------------------------------------------------------------------------------------------------------------

def test_check_writes_the_result_after_each_disk_for_everybody_without_serial_numbers(tmp_path, monkeypatch, capsys):
    root = sysfs(tmp_path / "sys", {"sda": SATA, "sdc": SATA2})
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    out = tmp_path / "run/tgos-disk-health/disk-health.json"
    out.parent.mkdir(parents=True)
    snapshots = []
    run = Smartctl({"sda": (report(attrs=OK_ATTRS, errors=2), 64),
                    "sdc": (report(model="EXAMPLE SSD 512GB", serial="OTHERSERIAL", attrs=((5, "Reallocated_Sector_Ct", 7, None),)), 8)},
                   on_call=lambda name: snapshots.append(json.loads(out.read_text())))
    assert dh.check(root, out, run, rawio=lambda: True) == 0
    # before sda: both 'not read yet'; before sdc: sda's result is already in the file
    assert [[d["reasons"] for d in s["disks"]] for s in snapshots][0] == [["not read yet"], ["not read yet"]]
    assert snapshots[1]["disks"][0]["verdict"] == "ok" and snapshots[1]["disks"][1]["reasons"] == ["not read yet"]
    text = out.read_text()
    doc = json.loads(text)
    assert doc["schema"] == "tgos-disk-health/1" and doc["boot_id"] == BOOT and doc["complete"] is True
    assert [(d["disk"], d["verdict"]) for d in doc["disks"]] == [("sda", "ok"), ("sdc", "failing")]
    assert doc["disks"][0]["error_log_entries"] == 2
    assert "serial" not in text and "TESTSERIAL" not in text and "OTHERSERIAL" not in text
    assert out.stat().st_mode & 0o777 == 0o644 and [p.name for p in out.parent.iterdir()] == ["disk-health.json"]
    logged = capsys.readouterr().out.splitlines()
    assert logged == ["<6>/dev/sda (EXAMPLE HDD 1TB): ok; 2 entries in its error log",
                      "<4>/dev/sdc (EXAMPLE SSD 512GB): failing: the disk's own health check says it is failing; 7 reallocated sectors"]


def test_check_stops_reading_when_its_time_is_up(tmp_path, monkeypatch):
    root = sysfs(tmp_path / "sys", {"sda": SATA, "sdc": SATA2})
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    now = [0.0]

    def run(name, seconds):
        now[0] += 11.8                          # the first disk uses almost all of the 12 s
        return None, ""
    out = tmp_path / "disk-health.json"
    dh.check(root, out, run, clock=lambda: now[0], rawio=lambda: True)
    doc = json.loads(out.read_text())
    assert [(d["disk"], d["verdict"]) for d in doc["disks"]] == [("sda", "warning"), ("sdc", "unknown")]
    assert doc["disks"][1]["reasons"] == ["not read: the time for all disks had run out"]


def test_without_the_capability_the_check_leaves_this_starts_result_alone(tmp_path, monkeypatch, capsys):
    """A manual start after the lock would read 'unknown' for every disk and hide a failing one."""
    out = tmp_path / "disk-health.json"
    out.write_text('{"kept": true}')
    called = []
    assert dh.check(tmp_path / "sys", out, lambda n, s: called.append(n), rawio=lambda: False) == 0
    assert out.read_text() == '{"kept": true}' and called == [] and "no CAP_SYS_RAWIO" in capsys.readouterr().out


@pytest.mark.parametrize("capeff,expected", [("0000000000020000", True), ("000001fffffdffff", False), ("000001ffffffffff", True)])
def test_the_capability_is_read_from_capeff(tmp_path, capeff, expected):
    f = tmp_path / "status"
    f.write_text(f"Name:\tpython3\nCapInh:\t0000000000000000\nCapPrm:\t{capeff}\nCapEff:\t{capeff}\n")
    assert dh.has_rawio(f) is expected
    assert dh.has_rawio(tmp_path / "missing") is False


def test_check_with_no_sata_disk_writes_an_empty_list(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    out = tmp_path / "disk-health.json"
    assert dh.check(tmp_path / "sys", out, Smartctl({}), rawio=lambda: True) == 0
    assert json.loads(out.read_text())["disks"] == [] and "no SATA disk to check" in capsys.readouterr().out


# --- the notification ---------------------------------------------------------------------------------------------------------------------------------------------------------

def doc(*disks, boot=BOOT):
    return {"schema": "tgos-disk-health/1", "boot_id": boot, "disks": list(disks)}


def test_only_failing_or_suspect_disks_of_this_start_are_shown():
    failing = {"disk": "sdc", "model": "EXAMPLE SSD", "verdict": "failing", "reasons": ["the disk's own health check says it is failing"]}
    worn = {"disk": "sda", "model": "", "verdict": "warning", "reasons": ["8 reallocated sectors"]}
    silent = {"disk": "sde", "model": "EXAMPLE HDD", "verdict": "warning", "reasons": ["the disk did not answer within 8 s"]}
    fine = {"disk": "sdb", "model": "Some SSD", "verdict": "ok", "reasons": []}
    unknown = {"disk": "sdd", "model": "X", "verdict": "unknown", "reasons": ["smartctl could not open or query the disk (exit status 2)"]}
    msgs = dh.messages(doc(fine, failing, worn, unknown, silent), BOOT)
    assert [(u, t) for u, t, _ in msgs] == [("critical", "The disk EXAMPLE SSD is failing"), ("normal", "The disk /dev/sda shows warning signs"),
                                           ("normal", "The disk EXAMPLE HDD shows warning signs")]
    assert msgs[0][2].startswith("the disk's own health check says it is failing. Copy your files")
    assert dh.messages(doc(failing, boot="another-start"), BOOT) == []
    assert dh.messages({"schema": "other", "boot_id": BOOT, "disks": [failing]}, BOOT) == []
    assert dh.messages(doc({"disk": "../../x", "verdict": "failing", "reasons": []}), BOOT) == []


def test_text_from_the_disk_cannot_bring_markup_into_the_notification_or_lines_into_the_journal():
    evil = {"disk": "sda", "model": "<a href='x'>Disk</a>\n<0>\x1b[31m", "verdict": "warning", "reasons": ["<b>1</b> reallocated sectors\n"]}
    ((_, title, body),) = dh.messages(doc(evil), BOOT)
    assert not re.search(r"[<>&\n\x1b]", title + body) and "Disk" in title
    rep = report(model="EXAMPLE\n<0>forged line", attrs=OK_ATTRS)
    entry = dh.read_disk("sda", 8, lambda n, s: (0, json.dumps(rep)))
    assert "\n" not in entry["model"] and "<" not in entry["model"]


def test_notify_sends_one_notification_per_disk_and_nothing_without_a_file(tmp_path, monkeypatch):
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    calls = []
    run = lambda argv, **kw: calls.append(argv)
    assert dh.notify(tmp_path / "missing.json", run) == 0 and calls == []
    f = tmp_path / "disk-health.json"
    f.write_text(json.dumps(doc({"disk": "sda", "model": "M", "verdict": "failing", "reasons": ["r"]})))
    assert dh.notify(f, run) == 0
    ((argv),) = calls
    assert argv[:4] == ["notify-send", "--app-name=TGOS", "--icon=drive-harddisk", "--urgency=critical"] and argv[4] == "The disk M is failing"


def test_main_takes_only_its_two_words():
    assert dh.main(["x"]) == 2 and dh.main(["x", "check", "now"]) == 2


# --- the units and the build -----------------------------------------------------------------------------------------------------------------------------------------------

def unit(path: Path) -> configparser.ConfigParser:
    c = configparser.ConfigParser(strict=False, interpolation=None, delimiters=("=",))
    c.optionxform = str
    c.read_string(re.sub(r"^#.*$", "", path.read_text(), flags=re.M))
    return c


def values(path: Path, section: str, key: str) -> list[str]:
    return [line.split("=", 1)[1].strip() for line in path.read_text().splitlines()
            if line.startswith(key + "=") and section in path.read_text()]


def test_the_check_runs_before_the_lock_ends_before_it_and_may_touch_only_disks_and_its_own_directory():
    c = unit(UNIT)
    u, s = c["Unit"], c["Service"]
    assert u["ConditionKernelCommandLine"] == "tgos.mode=protected" and u["DefaultDependencies"] == "no"
    assert "tgos-protected-hardening.service" in u["Before"].split()
    assert s["Type"] == "oneshot" and s["ExecStart"] == "/usr/libexec/tgos/tgos-disk-health check"
    assert int(s["TimeoutStartSec"]) <= 30 and int(s["TimeoutStopSec"]) <= 10            # it must not hold up the lock for long
    assert dh.TOTAL_SECONDS + 1 < int(s["TimeoutStartSec"]) and dh.PER_DISK_SECONDS <= dh.TOTAL_SECONDS
    assert s["KillMode"] == "process" and s["TimeoutStopFailureMode"] == "kill"       # a smartctl stuck in the kernel is not waited for
    assert u["RefuseManualStart"] == "yes" and "RemainAfterExit" not in s
    assert s["RuntimeDirectory"] == "tgos-disk-health"                                 # not /run/tgos, where the lock writes before the drop
    assert s["CapabilityBoundingSet"] == "CAP_SYS_RAWIO"                                   # nothing else, not CAP_SYS_ADMIN
    for k, v in {"ProtectKernelTunables": "yes", "ProtectSystem": "strict", "NoNewPrivileges": "yes", "PrivateNetwork": "yes",
                 "DevicePolicy": "closed", "ProtectKernelModules": "yes", "RestrictNamespaces": "yes", "ProtectHome": "yes"}.items():
        assert s[k] == v, k
    assert values(UNIT, "[Service]", "DeviceAllow") == ["block-sd r", "/dev/null rw"]
    assert str(dh.RESULT) == "/run/tgos-disk-health/disk-health.json"
    assert (FILES / s["ExecStart"].split()[0].lstrip("/")).resolve() == HELPER.resolve()


def test_the_check_adds_no_ordering_that_could_put_it_after_the_lock():
    """PrivateTmp= orders a unit after systemd-tmpfiles-setup (which comes after udev, which comes after the lock), and mount-bound options
    can do the same: with Before=tgos-protected-hardening that is an ordering cycle, and systemd may drop the lock to break it."""
    s = unit(UNIT)["Service"]
    for key in ("PrivateTmp", "ReadWritePaths", "ReadOnlyPaths", "InaccessiblePaths", "BindPaths", "BindReadOnlyPaths",
                "TemporaryFileSystem", "JoinsNamespaceOf", "PrivateDevices", "DynamicUser", "StateDirectory", "CacheDirectory", "LogsDirectory"):
        assert key not in s, key
    u = unit(UNIT)["Unit"]
    for key in ("After", "Requires", "Wants", "RequiresMountsFor", "BindsTo"):
        assert key not in u, key


def test_the_lock_is_not_ordered_before_the_check():
    """A cycle would let systemd drop one of the two units at the start: the hardening unit names neither Before= nor Wants= for it."""
    text = HARDENING.read_text()
    assert "tgos-disk-health" not in text
    h = unit(HARDENING)["Unit"]
    assert h["DefaultDependencies"] == "no" and "Before" in h


def test_the_notification_is_a_user_unit_of_the_desktop_session():
    c = unit(USER_UNIT)
    assert c["Unit"]["ConditionPathExists"] == str(dh.RESULT) and c["Unit"]["PartOf"] == "graphical-session.target"
    assert c["Service"]["ExecStart"] == "/usr/libexec/tgos/tgos-disk-health notify"


def test_the_build_links_both_units():
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-disk-health.service /usr/lib/systemd/system/sysinit.target.wants/tgos-disk-health.service" in build
    assert "/usr/lib/systemd/user/graphical-session.target.wants/tgos-disk-health-notify.service" in build
    assert "XDG_RUNTIME_DIR=$(mktemp -d) systemd-analyze verify --user --man=no /usr/lib/systemd/user/tgos-*.service" in build
    assert "Failed to initialize manager" in build                                     # a verify that could not start stops the build


def test_the_program_starts_as_installed():
    text = HELPER.read_text()
    assert text.startswith("#!/usr/bin/python3 -I\n")
    run = subprocess.run([sys.executable, "-I", str(HELPER)], capture_output=True, text=True, timeout=60)
    assert run.returncode == 2 and "usage" in run.stderr
