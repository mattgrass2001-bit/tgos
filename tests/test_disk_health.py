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
from types import SimpleNamespace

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
    assert verdict == "failing" and reasons[0].startswith("Its own health check")
    assert "It has replaced 120 damaged spots" in reasons and "It still has to replace 3 damaged spots" in reasons and "Some of its health data couldn't be read" in reasons


@pytest.mark.parametrize("when_failed, verdict", [({190: "past"}, "ok"), ({194: "now", 190: "past"}, "ok"), ({190: "past", 177: "past"}, "warning"), ({}, "warning")],
                         ids=["once too warm", "too warm now", "a worn SSD that was warm", "smartctl names none"])
def test_a_disk_that_was_once_too_warm_is_no_dying_disk(when_failed, verdict):
    """smartctl's bit 5 never goes away, so the warning came at every login, forever (E-760)."""
    rep = report(attrs=(*OK_ATTRS, (177, "Wear_Leveling_Count", 900, None), (190, "Airflow_Temperature_Cel", 31, "31 (Min/Max 24/61)"), (194, "Temperature_Celsius", 31, None)))
    for row in rep["ata_smart_attributes"]["table"]:
        row["when_failed"] = when_failed.get(row["id"], "")
    assert dh.judge(rep, 32) == (verdict, ["One of its health values has been past its limit"] * (verdict == "warning"))


def test_one_spot_is_one_spot():
    assert dh.judge(report(attrs=((5, "Reallocated_Sector_Ct", 1, None),)), 0) == ("warning", ["It has replaced 1 damaged spot"])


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
    assert entry["verdict"] == "warning" and entry["reasons"] == ["It didn't answer in time when the PC started"]


def test_a_missing_smartctl_or_garbage_gives_unknown_not_ok():
    assert dh.read_disk("sda", 8, Smartctl({"sda": FileNotFoundError(2, "No such file or directory")}))["verdict"] == "unknown"
    garbage = lambda name, s: (2, "Smartctl open device: /dev/sda failed: Permission denied")
    assert dh.read_disk("sda", 8, garbage)["verdict"] == "unknown"
    # the last: RecursionError (review RS-1), or an answer that is not smartctl's where the stack is big enough for it (Python 3.15 on GitHub's machines)
    for out in ("", "not json", "[1]", "{}", '{"a":1}', '{"a":' + "[" * 100000 + "]" * 100000 + "}"):
        assert dh.read_disk("sda", 8, lambda name, s: (0, out))["verdict"] == "unknown", out[:20]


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
                      "<4>/dev/sdc (EXAMPLE SSD 512GB): failing: Its own health check says it's failing. It has replaced 7 damaged spots"]


def test_check_stops_reading_when_its_time_is_up(tmp_path, monkeypatch):
    root = sysfs(tmp_path / "sys", {"sda": SATA, "sdc": SATA2})
    (root / "class/block/sda/device/model").write_text("EXAMPLE HDD 1TB \n")
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    now = [0.0]

    def run(name, seconds):
        now[0] += 11.8                          # the first disk uses almost all of the 12 s
        return None, ""
    out = tmp_path / "disk-health.json"
    dh.check(root, out, run, clock=lambda: now[0], rawio=lambda: True)
    doc = json.loads(out.read_text())
    assert [(d["disk"], d["verdict"], d["model"]) for d in doc["disks"]] == [("sda", "warning", "EXAMPLE HDD 1TB"), ("sdc", "unknown", "")]      # smartctl gave no name, the kernel knows it
    assert doc["disks"][1]["reasons"] == ["not read: the time for all disks had run out"]


def test_without_the_capability_the_check_leaves_this_starts_result_alone(tmp_path, monkeypatch, capsys):
    """A manual start after the lock would read 'unknown' for every disk and hide a failing one."""
    out = tmp_path / "disk-health.json"
    out.write_text('{"kept": true}')
    called = []
    assert dh.check(tmp_path / "sys", out, lambda n, s: called.append(n), rawio=lambda: False, initrd=tmp_path / "none") == 0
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
    failing = {"disk": "sdc", "model": "EXAMPLE SSD", "verdict": "failing", "reasons": ["Its own health check says it's failing", "It has replaced 8 damaged spots"]}
    worn = {"disk": "sda", "model": "", "verdict": "warning", "reasons": ["It has replaced 8 damaged spots"]}
    silent, twin = ({"disk": d, "model": "EXAMPLE HDD", "verdict": "warning", "reasons": ["It didn't answer in time when the PC started"]} for d in ("sde", "sdf"))
    fine = {"disk": "sdb", "model": "Some SSD", "verdict": "ok", "reasons": []}
    unknown = {"disk": "sdd", "model": "X", "verdict": "unknown", "reasons": ["smartctl couldn't open or query the disk (exit status 2)"]}
    msgs = dh.messages(doc(fine, worn, unknown, silent, twin, failing), BOOT)
    assert [(u, t) for u, t, _ in msgs] == [("critical", "The disk EXAMPLE SSD (sdc) is failing"), ("normal", "The disk sda shows warning signs"),       # the failing one first: the others may wait
                                           ("normal", "The disk EXAMPLE HDD (sde) shows warning signs"), ("normal", "The disk EXAMPLE HDD (sdf) shows warning signs")]
    assert msgs[0][2] == "Its own health check says it's failing. It has replaced 8 damaged spots. Copy your files to another disk now, then replace this one."
    assert msgs[2][2] == "It didn't answer in time when the PC started. Keep a copy of your files on another disk."
    assert dh.messages(doc(failing, boot="another-start"), BOOT) == []
    assert dh.messages({"schema": "other", "boot_id": BOOT, "disks": [failing]}, BOOT) == []
    assert dh.messages(doc({"disk": "../../x", "verdict": "failing", "reasons": []}), BOOT) == []


def test_text_from_the_disk_cannot_bring_markup_into_the_notification_or_lines_into_the_journal():
    evil = {"disk": "sda", "model": "<a href='x'>Disk</a>\n<0>\x1b[31m", "verdict": "warning", "reasons": ["It has replaced <b>1</b> damaged spot\n"]}
    ((_, title, body),) = dh.messages(doc(evil), BOOT)
    assert not re.search(r"[<>&\n\x1b]", title + body) and "Disk" in title
    rep = report(model="EXAMPLE\n<0>forged line", attrs=OK_ATTRS)
    entry = dh.read_disk("sda", 8, lambda n, s: (0, json.dumps(rep)))
    assert "\n" not in entry["model"] and "<" not in entry["model"]


def test_notify_sends_one_notification_per_disk_and_nothing_without_a_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    calls, ends = [], [0, 1]
    run = lambda argv, **kw: calls.append(argv) or SimpleNamespace(returncode=ends[len(calls) - 1])
    assert dh.notify(tmp_path / "missing.json", run) == 0 and calls == []
    f = tmp_path / "disk-health.json"
    f.write_text(json.dumps(doc(*({"disk": d, "model": "M", "verdict": v, "reasons": ["r"]} for d, v in (("sdb", "warning"), ("sda", "failing"))))))
    assert dh.notify(f, run) == 1                                                      # the second one was never taken: the unit ends as failed, and the journal has the text
    assert "tgos-disk-health: not shown: The disk M (sdb) shows warning signs: r. " in capsys.readouterr().err
    assert [a[:4] for a in calls] == [[str(HELPER.with_name("tgos-show-notice")), f"--urgency={u}", "--expire-time=60000", "--icon=drive-harddisk"] for u in ("critical", "normal")]
    assert [a[5] for a in calls if a[4] == "--hint=string:x-tgos-opens:disks"] == ["The disk M (sda) is failing", "The disk M (sdb) shows warning signs"]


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
    assert s["RemainAfterExit"] == "yes"                                               # else it ran 3 to 5 times per start (E-329)
    assert int(s["TimeoutStartSec"]) <= 30 and int(s["TimeoutStopSec"]) <= 10            # it must not hold up the lock for long
    assert dh.TOTAL_SECONDS + 1 < int(s["TimeoutStartSec"]) and dh.PER_DISK_SECONDS <= dh.TOTAL_SECONDS
    assert s["KillMode"] == "process" and s["TimeoutStopFailureMode"] == "kill"       # a smartctl stuck in the kernel is not waited for
    assert u["RefuseManualStart"] == "yes"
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
    can do the same: with Before=tgos-protected-hardening that is an ordering cycle, and systemd may drop the lock to break it.
    ReadOnlyPaths=/run is not in this list: `systemctl show` gives the same After=, Requires=, Wants= and RequiresMountsFor= with it (E-728)."""
    s = unit(UNIT)["Service"]
    assert s["ReadOnlyPaths"] == "/run"
    for key in ("PrivateTmp", "ReadWritePaths", "InaccessiblePaths", "BindPaths", "BindReadOnlyPaths",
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
    assert c["Service"]["Type"] == "simple"                                            # a notice can wait for hours until no program fills the screen, and nothing may wait for it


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



# --- D-129 (E-264): the initramfs reads the disks before its lock, the real root judges --------------------------------------------------------------------------------
PIN = REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin"
COLLECTOR = PIN / "tgos-initrd-smart.sh"
INITRD_UNIT = PIN / "tgos-initrd-smart.service"


def fake_smartctl(tmp_path: Path, answers: dict) -> Path:
    """A smartctl on PATH: for /dev/NAME it prints answers[NAME] = (report, exit status, seconds to wait first), and logs its arguments."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    data = tmp_path / "answers"
    data.mkdir()
    for name, (rep, status, wait) in answers.items():
        (data / f"{name}.json").write_text(json.dumps(rep))
        (data / f"{name}.rc").write_text(str(status))
        (data / f"{name}.wait").write_text(str(wait))
    sc = bin_dir / "smartctl"
    sc.write_text(f"""#!/bin/bash
echo "$*" >> {tmp_path}/smartctl.log
name=${{@: -1}}; name=${{name#/dev/}}
sleep "$(< {data}/$name.wait)"
cat {data}/$name.json
exit "$(< {data}/$name.rc)"
""")
    sc.chmod(0o755)
    return bin_dir


def collect(tmp_path: Path, sys_root: Path, bin_dir: Path, per_disk_us: int = 1_000_000, total_us: int = 3_000_000) -> tuple[Path, str, float]:
    """Run a copy of tgos-initrd-smart with its /sys and its limits replaced; return its directory, its output and its run time."""
    text = COLLECTOR.read_text()
    for old, new in (("\nSYS=/sys\n", f"\nSYS={sys_root}\n"), ("\nPER_DISK_US=8000000\n", f"\nPER_DISK_US={per_disk_us}\n"),
                     ("\nTOTAL_US=12000000\n", f"\nTOTAL_US={total_us}\n")):
        assert old in text, old
        text = text.replace(old, new)
    copy = tmp_path / "tgos-initrd-smart"
    copy.write_text(text)
    out = tmp_path / "run/tgos-initrd-smart"
    import time as _time
    start = _time.monotonic()
    r = subprocess.run(["bash", str(copy)], capture_output=True, text=True, timeout=30,
                       env={"PATH": f"{bin_dir}:/usr/bin:/bin", "RUNTIME_DIRECTORY": str(out)})
    assert r.returncode == 0, r.stderr
    return out, r.stdout, _time.monotonic() - start


def test_the_initramfs_reads_the_sata_disks_and_the_real_root_judges_them(tmp_path, monkeypatch, capsys):
    """The release review of E-264: with the lock in the initrd no process in the real root can read SATA SMART. The initrd
    reads it first; tgos-disk-health judges the answers with the same rules and writes the same file."""
    root = sysfs(tmp_path / "sys", {"sda": SATA, "sdc": SATA2,
                                    "sdb": "pci0000:00/0000:00:14.0/usb2/2-1/2-1:1.0/host8/target8:0:0/8:0:0:0",
                                    "sda1": SATA + "/block/sda/sda1",
                                    "sdd": "pci0000:00/0000:00:01.0/0000:01:00.0/host9/port-9:0/end_device-9:0/target9:0:0/9:0:0:0"})
    bin_dir = fake_smartctl(tmp_path, {"sda": (report(attrs=OK_ATTRS, errors=2), 64, 0),
                                       "sdc": (report(model="EXAMPLE SSD 512GB", attrs=((5, "Reallocated_Sector_Ct", 7, None),)), 8, 0)})
    out, said, took = collect(tmp_path, root, bin_dir, per_disk_us=3_000_000, total_us=10_000_000)
    assert took < 2.5, took                                    # a disk that answered is not waited on for its whole limit (3 s)
    assert sorted(p.name for p in out.iterdir()) == ["done", "sda.json", "sda.status", "sdc.json", "sdc.status", "started"]
    assert (out / "started").read_text().split() == ["sda", "sdc"]
    assert (tmp_path / "smartctl.log").read_text().splitlines() == ["--json=c -n standby -H -A -l error /dev/sda",
                                                                          "--json=c -n standby -H -A -l error /dev/sdc"]
    assert "/dev/sda read (smartctl exit status 64)" in said
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    result = tmp_path / "disk-health.json"
    assert dh.check(root, result, run=lambda n, s: pytest.fail("smartctl run in the real root"), rawio=lambda: False, initrd=out) == 0
    doc = json.loads(result.read_text())
    assert doc["source"] == "initramfs" and doc["complete"] is True and "in the initramfs" in doc["note"]
    assert [(d["disk"], d["verdict"]) for d in doc["disks"]] == [("sda", "ok"), ("sdc", "failing")]
    assert doc["disks"][0]["error_log_entries"] == 2 and "TESTSERIAL" not in result.read_text()
    assert dh.messages(doc, BOOT)[0][1] == "The disk EXAMPLE SSD 512GB (sdc) is failing"


def test_a_disk_that_does_not_answer_in_the_initramfs_is_a_warning_and_the_rest_are_bounded(tmp_path, monkeypatch):
    """Each disk gets at most its own limit (here 1 s, then half a second after the kill), so a slow first disk leaves time
    for the next; all disks together get at most the total (here 3.4 s), so the last is not read. The earliest the third disk
    can end is 3.0 s, which leaves less than the 0.5 s a disk needs; the second and third start with more than 1 s to spare."""
    ata5 = "pci0000:00/0000:00:17.0/ata5/host4/target4:0:0/4:0:0:0"
    ata6 = "pci0000:00/0000:00:17.0/ata6/host5/target5:0:0/5:0:0:0"
    root = sysfs(tmp_path / "sys", {"sda": SATA, "sdc": SATA2, "sde": ata5, "sdf": ata6})
    bin_dir = fake_smartctl(tmp_path, {"sda": (report(), 0, 5), "sdc": (report(attrs=OK_ATTRS), 0, 0), "sde": (report(), 0, 5),
                                       "sdf": (report(), 0, 0)})
    out, said, took = collect(tmp_path, root, bin_dir, per_disk_us=1_000_000, total_us=3_400_000)
    assert took < 8, took
    assert (out / "sda.status").read_text().strip() == "timeout" and "/dev/sda did not answer in time" in said
    assert (out / "sdc.status").read_text().strip() == "0"
    assert (out / "sde.status").read_text().strip() == "timeout"
    assert not (out / "sdf.status").exists() and "/dev/sdf not read: the time for all disks had run out" in said
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    result = tmp_path / "disk-health.json"
    dh.check(root, result, rawio=lambda: False, initrd=out)
    disks = {d["disk"]: d for d in json.loads(result.read_text())["disks"]}
    assert disks["sda"]["verdict"] == "warning" and disks["sda"]["reasons"] == ["It didn't answer in time when the PC started"]
    assert disks["sdc"]["verdict"] == "ok"
    assert disks["sdf"]["verdict"] == "unknown" and disks["sdf"]["reasons"][0].startswith("not read at the start")


def test_a_usb_disk_is_not_read_even_behind_an_ata_port(tmp_path):
    """As ata_disks() in the real root: a path through a USB host is left out, whatever else it runs through."""
    root = sysfs(tmp_path / "sys", {"sda": SATA, "sdg": "pci0000:00/0000:00:14.0/usb2/2-1/2-1:1.0/ata9/host8/target8:0:0/8:0:0:0"})
    assert dh.ata_disks(root) == ["sda"]
    bin_dir = fake_smartctl(tmp_path, {"sda": (report(), 0, 0), "sdg": (report(), 0, 0)})
    out, _, _ = collect(tmp_path, root, bin_dir)
    assert (out / "started").read_text().split() == ["sda"] and not (out / "sdg.status").exists()


def test_a_disk_asleep_at_the_start_is_not_woken_and_reads_unknown(tmp_path, monkeypatch):
    """`-n standby` (release review of PR 178): a disk the firmware left asleep answers exit status 2 at once
    (smartctl(8): bit 1 includes "device is in a low-power mode"), instead of being woken, which can take longer than its limit and
    leave a killed smartctl holding CAP_SYS_RAWIO. The real root calls it unknown, never ok, and says why."""
    root = sysfs(tmp_path / "sys", {"sda": SATA})
    bin_dir = fake_smartctl(tmp_path, {"sda": ({"smartctl": {"exit_status": 2}}, 2, 0)})
    out, said, _ = collect(tmp_path, root, bin_dir)
    assert "-n standby" in (tmp_path / "smartctl.log").read_text()
    assert (out / "sda.status").read_text().strip() == "2"
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    result = tmp_path / "disk-health.json"
    assert dh.check(root, result, run=lambda n, s: pytest.fail("smartctl run in the real root"), rawio=lambda: False, initrd=out) == 0
    disk = json.loads(result.read_text())["disks"][0]
    assert disk["verdict"] == "unknown" and "asleep" in disk["reasons"][0]
    assert dh.messages(json.loads(result.read_text()), BOOT) == []


@pytest.mark.parametrize("damage", ["garbage", "too big", "link", "fifo", "no answer file", "empty answer", "answer not json", "300",
                                    "arabic-indic zero", "deep answer", "another exit status", "status a directory"])
def test_a_damaged_record_from_the_initramfs_reads_as_unknown_never_ok(tmp_path, monkeypatch, damage):
    root = sysfs(tmp_path / "sys", {"sda": SATA})
    out = tmp_path / "initrd"
    out.mkdir()
    (out / "started").write_text("sda\n")
    (out / "sda.json").write_text(json.dumps(report()))
    status = out / "sda.status"
    if damage == "garbage":
        status.write_text("0; rm -rf /\n")
    elif damage == "too big":
        status.write_text("0" + " " * (dh.INITRD_MAX_BYTES + 1))
    elif damage == "link":
        (tmp_path / "elsewhere").write_text("0\n")
        status.symlink_to(tmp_path / "elsewhere")
    elif damage == "fifo":
        os.mkfifo(status)
    elif damage == "no answer file":
        status.write_text("0\n")
        (out / "sda.json").unlink()
    elif damage in ("empty answer", "answer not json"):
        status.write_text("0\n")
        (out / "sda.json").write_text("" if damage == "empty answer" else "[1, 2]")
    elif damage == "arabic-indic zero":                       # \d would take it, int() reads 0 (review RS-2)
        status.write_text("\u0660\n")
    elif damage == "deep answer":                             # json.loads raises RecursionError (review RS-1)
        status.write_text("0\n")
        (out / "sda.json").write_text('{"a":' + "[" * 100000 + "]" * 100000 + "}")
    elif damage == "another exit status":                     # the report says 8 (failing), the record 0
        status.write_text("0\n")
        (out / "sda.json").write_text(json.dumps(report() | {"smartctl": {"version": [7, 5], "exit_status": 8}}))
    elif damage == "status a directory":
        status.mkdir()
    else:
        status.write_text(damage + "\n")
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    result = tmp_path / "disk-health.json"
    dh.check(root, result, rawio=lambda: False, initrd=out)
    assert json.loads(result.read_text())["disks"][0]["verdict"] == "unknown"


def test_a_report_that_names_the_same_exit_status_is_judged(tmp_path, monkeypatch):
    root = sysfs(tmp_path / "sys", {"sda": SATA})
    out = tmp_path / "initrd"
    out.mkdir()
    (out / "started").write_text("sda\n")
    (out / "sda.status").write_text("8\n")
    (out / "sda.json").write_text(json.dumps(report() | {"smartctl": {"version": [7, 5], "exit_status": 8}}))
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    result = tmp_path / "disk-health.json"
    dh.check(root, result, rawio=lambda: False, initrd=out)
    assert json.loads(result.read_text())["disks"][0]["verdict"] == "failing"


def test_with_the_capability_the_real_root_still_reads_the_disks_itself(tmp_path, monkeypatch):
    """A protected start of an initramfs without the lock (0.1.8's) keeps D-056's way."""
    root = sysfs(tmp_path / "sys", {"sda": SATA})
    initrd = tmp_path / "initrd"
    initrd.mkdir()
    (initrd / "started").write_text("sda\n")
    (initrd / "sda.status").write_text("8\n")
    monkeypatch.setattr(dh, "boot_id", lambda: BOOT)
    result = tmp_path / "disk-health.json"
    run = Smartctl({"sda": (report(attrs=OK_ATTRS), 0)})
    dh.check(root, result, run, rawio=lambda: True, initrd=initrd)
    assert run.calls and json.loads(result.read_text())["disks"][0]["verdict"] == "ok"


def _unit_keys(path: Path) -> dict:
    keys = {}
    for ln in path.read_text().splitlines():
        ln = ln.strip()
        if ln and not ln.startswith(("#", "[")) and "=" in ln:
            k, v = ln.split("=", 1)
            keys.setdefault(k, []).append(v)
    return keys


def test_the_initramfs_reads_before_the_lock_with_the_same_sandbox_as_the_real_roots_reader():
    u, real = _unit_keys(INITRD_UNIT), _unit_keys(UNIT)
    assert u["ConditionPathExists"] == ["/etc/initrd-release"] and u["ConditionKernelCommandLine"] == ["tgos.mode=protected"]
    assert "tgos-rawio-lock.service" in u["Before"][0].split()
    assert u["Type"] == ["oneshot"] and u["KillMode"] == ["process"] and u["RuntimeDirectory"] == ["tgos-initrd-smart"]
    assert u["RuntimeDirectoryPreserve"] == ["yes"] and u["ExecStart"] == ["/usr/libexec/tgos-initrd-smart"]
    for k in ("ProtectSystem", "ProtectKernelTunables", "ProtectKernelModules", "ProtectKernelLogs", "ProtectHome",
              "ProtectControlGroups", "PrivateNetwork", "NoNewPrivileges", "CapabilityBoundingSet", "DevicePolicy", "DeviceAllow",
              "RestrictAddressFamilies", "RestrictNamespaces", "LockPersonality", "MemoryDenyWriteExecute", "SystemCallArchitectures",
              "SystemCallFilter"):
        assert u.get(k) == real.get(k), k
    assert u["CapabilityBoundingSet"] == ["CAP_SYS_RAWIO"] and u["SystemCallFilter"] == ["~@raw-io"]
    for k in ("After", "Requires", "Wants", "BindsTo"):
        assert all(x in ("systemd-journald.socket",) for v in u.get(k, []) for x in v.split()), k
    assert "PrivateTmp" not in u
    lock = _unit_keys(PIN / "tgos-rawio-lock.service")
    assert not any("tgos-initrd-smart" in v for k in ("Before", "Requires", "BindsTo") for v in lock.get(k, []))


def test_the_initramfs_runs_smartctl_only_to_read():
    text = COLLECTOR.read_text()
    calls = [ln.strip() for ln in text.splitlines() if ln.strip().startswith("smartctl ")]
    assert calls == ['smartctl --json=c -n standby -H -A -l error "/dev/$name" > "$OUT/$name.json" 2> /dev/null < /dev/null &']
    assert "PER_DISK_US=8000000" in text and "TOTAL_US=12000000" in text
    assert dh.PER_DISK_SECONDS == 8 and dh.TOTAL_SECONDS == 12
