"""KI-80, E-120: an AMD card on a desktop whose BIOS offers ATPX is kept out of runtime power management.

On the development PC (Gigabyte Z890 EAGLE WIFI7, Intel graphics enabled, Radeon RX 9070 XT) amdgpu chose ATPX, the BIOS's ATPX method failed with AE_NOT_FOUND at the first
power-down, and the screen never came back until a restart. image/files/usr/lib/udev/rules.d/70-tgos-amdgpu-atpx.rules runs image/files/usr/libexec/tgos/tgos-gpu-runtime-pm,
which answers with its exit code. These tests run the program's decision on made-up /sys trees and kernel logs, and read the rule. The kernel lines are the real ones from the PC,
or the strings of amdgpu_device.c and amdgpu_atpx_handler.c in Linux v7.3.5.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
HELPER = FILES / "usr/libexec/tgos/tgos-gpu-runtime-pm"
RULE = FILES / "usr/lib/udev/rules.d/70-tgos-amdgpu-atpx.rules"
GPU = "0000:03:00.0"
IGPU = "0000:00:02.0"
# Seen on the development PC, TGOS 0.1.7, kernel 7.3.5-ogc3.1 (journalctl -k)
FOUND = "amdgpu: vga_switcheroo: detected switching method \\_SB_.PC00.GFX0.ATPX handle"
ATPX_BOOT = [FOUND, "amdgpu: ATPX version 1, functions 0x000000bf", f"amdgpu {GPU}: Using ATPX for runtime pm", f"[drm] Initialized amdgpu 3.64.0 for {GPU} on minor 2"]
TWO = ((IGPU, "0x030000", "i915"), (GPU, "0x030000", "amdgpu"))


def load(path: Path = HELPER):
    """Import the program as a module without leaving bytecode in image/files (it is installed verbatim)."""
    saved = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        loader = importlib.machinery.SourceFileLoader("tgos_gpu_runtime_pm", str(path))
        spec = importlib.util.spec_from_loader(loader.name, loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = saved


rpm = load()


def pc(root: Path, chassis="3", profile="1", displays=TWO, tables=None, state="active", batteries=()) -> Path:
    """A /sys with DMI, the ACPI profile, power supplies ((name, type, scope)), PCI devices ((name, class, driver)), ACPI tables ({name: bytes}) and the card's runtime
    power state. Returns the AMD card's folder."""
    for rel, value in (("sys/class/dmi/id/chassis_type", chassis), ("sys/firmware/acpi/pm_profile", profile)):
        if value is not None:
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(value + "\n")
    for name, kind, scope in batteries:
        supply = root / "sys/class/power_supply" / name
        supply.mkdir(parents=True, exist_ok=True)
        (supply / "type").write_text(kind + "\n")
        if scope is not None:
            (supply / "scope").write_text(scope + "\n")
    (root / "sys/bus/pci/drivers").mkdir(parents=True, exist_ok=True)
    (root / "sys/bus/pci/devices").mkdir(parents=True, exist_ok=True)
    for name, cls, driver in (*displays, ("0000:03:00.1", "0x040300", "snd_hda_intel"), ("0000:02:00.0", "0x060400", "pcieport")):
        dev = root / "sys/devices/pci0000:00" / name
        (dev / "power").mkdir(parents=True, exist_ok=True)
        (dev / "class").write_text(cls + "\n")
        (dev / "power/runtime_status").write_text(state + "\n")
        (root / "sys/bus/pci/drivers" / driver).mkdir(exist_ok=True)
        if not (dev / "driver").is_symlink():
            (dev / "driver").symlink_to(root / "sys/bus/pci/drivers" / driver)
        link = root / "sys/bus/pci/devices" / name
        if not link.is_symlink():
            link.symlink_to(dev)
    folder = root / "sys/firmware/acpi/tables"
    folder.mkdir(parents=True, exist_ok=True)
    for name, data in (tables if tables is not None else {"DSDT": b"DSDT....\x14\x0bATPX\x02", "SSDT1": b"SSDT....", "APIC": b"APIC"}).items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(data)
    return root / "sys/devices/pci0000:00" / GPU


# --- the decision -------------------------------------------------------------------------------------------------------------------------------------------------------------

def test_the_development_pc_keeps_its_card_powered(tmp_path):
    keep, why, prio = rpm.decide(tmp_path, pc(tmp_path), ATPX_BOOT)
    assert keep and prio == 5 and why.startswith("amdgpu uses ATPX")


@pytest.mark.parametrize("line,way", [(f"amdgpu {GPU}: Using BACO for runtime pm", "BACO"), (f"amdgpu {GPU}: Using BAMACO for runtime pm", "BAMACO"),
                                      (f"amdgpu {GPU}: Using BOCO for runtime pm", "BOCO"),
                                      (f"amdgpu {GPU}: runtime pm is manually disabled", "none"), (f"amdgpu {GPU}: Runtime PM not available", "none")])
def test_every_other_automatic_way_is_left_alone(tmp_path, line, way):
    """A desktop card that amdgpu powers down with BACO (the way without the BIOS) keeps it, even with ATPX in the tables."""
    keep, why, prio = rpm.decide(tmp_path, pc(tmp_path), [line])
    assert not keep and prio == 6 and why == f"amdgpu uses {way} for runtime power management, not ATPX"
    assert rpm.chosen_way([line], GPU) == way


@pytest.mark.parametrize("line,way", [(f"amdgpu {GPU}: Forcing BACO for runtime pm", "forced BACO"), (f"amdgpu {GPU}: Forcing BAMACO for runtime pm", "forced BAMACO"),
                                      (f"amdgpu {GPU}: Requested mode BAMACO not available,fallback to use BACO", "forced BACO")])
def test_a_forced_way_is_the_users_choice_and_the_reason_says_atpx_may_still_run(tmp_path, line, way):
    """amdgpu.runpm=1 or 2 keeps the card a PowerXpress client: the ATPX method still runs at every power-down (vga_switcheroo), but upstream reports (#6221, #6101) say the
    card comes back. The program leaves the user's choice, and does not claim that ATPX is unused."""
    assert rpm.chosen_way([*ATPX_BOOT, line], GPU) == way
    keep, why, _ = rpm.decide(tmp_path, pc(tmp_path), [*ATPX_BOOT, line])
    assert not keep and "amdgpu.runpm=1 or 2" in why and "ATPX method" in why and "not ATPX" not in why


def test_an_external_card_is_left_alone(tmp_path):
    """v7.3.5 prints this line for a Thunderbolt or removable card and returns before any other: no runtime power management, nothing to keep."""
    line = f"amdgpu {GPU}: Runtime PM disabled for externally attached device"
    assert rpm.chosen_way([line], GPU) == "external"
    keep, why, _ = rpm.decide(tmp_path, pc(tmp_path), [FOUND, line])
    assert not keep and "externally attached" in why


@pytest.mark.parametrize("line,slot", [("amdgpu 0000:03:00.0: [drm] Using ATPX for runtime pm", GPU), ("amdgpu 10000:e1:00.0: Using ATPX for runtime pm", "10000:e1:00.0"),
                                       ("amdgpu 0000:03:00.0: Using ATPX for Runtime PM", GPU)])
def test_likely_variants_of_the_line_are_read(line, slot):
    """A drm_info() prefix, a PCI domain behind Intel VMD, other case."""
    assert rpm.chosen_way([line], slot) == "ATPX"


@pytest.mark.parametrize("batteries,chassis,profile", [((), "9", "1"), ((), "10", "2"), ((), "8", None), ((), "14", "1"), ((), "31", "2"), ((), "32", "8"), ((), "30", "8"),
                                                       ((), "3", "2"), ((), "2", "8"), ((), None, "2"),
                                                       ((("BAT0", "Battery", None),), "3", "1"), ((("BAT1", "Battery", "System"),), "1", "0")])
def test_a_portable_pc_keeps_atpx(tmp_path, batteries, chassis, profile):
    """On a laptop ATPX is how the chip is switched off, and the battery needs it. A system battery counts even when DMI and ACPI say desktop."""
    keep, why, _ = rpm.decide(tmp_path, pc(tmp_path, chassis=chassis, profile=profile, batteries=batteries), ATPX_BOOT)
    assert not keep and why.startswith("portable PC")


@pytest.mark.parametrize("chassis,profile", [("3", "1"), ("4", "1"), ("6", "3"), ("7", "0"), ("13", "1"), ("35", "1"), ("1", "0"), ("2", "0"), (None, None), ("x", "y")])
def test_every_pc_that_is_not_portable_counts(tmp_path, chassis, profile):
    """Desktop, low profile, mini tower, tower, all in one, mini PC; also "other", "unknown" and a PC without DMI: the screen is worth more than the watts. A wireless
    controller's or a mouse's battery (scope "Device") does not make a PC portable."""
    devices = (("hidpp_battery_0", "Battery", "Device"), ("ps-controller-battery-aa", "Battery", "Device"), ("ucsi-source-psy-USBC000:001", "USB", None))
    keep, _, _ = rpm.decide(tmp_path, pc(tmp_path, chassis=chassis, profile=profile, batteries=devices), ATPX_BOOT)
    assert keep


def test_another_driver_or_device_is_never_touched(tmp_path):
    pc(tmp_path)
    for name in (IGPU, "0000:03:00.1", "0000:02:00.0"):
        keep, why, _ = rpm.decide(tmp_path, tmp_path / "sys/devices/pci0000:00" / name, ATPX_BOOT)
        assert not keep and why == "not driven by amdgpu"
    keep, _, _ = rpm.decide(tmp_path, tmp_path / "sys/devices/pci0000:00/0000:09:00.0", ATPX_BOOT)          # gone, or no driver link
    assert not keep


def test_only_the_line_of_this_card_counts(tmp_path):
    """A second AMD card's line, written after this card's, does not count for this card, either way."""
    other = [f"amdgpu {GPU}: Using BACO for runtime pm", "amdgpu 0000:0a:00.0: Using ATPX for runtime pm"]
    assert rpm.decide(tmp_path, pc(tmp_path), other)[:2] == (False, "amdgpu uses BACO for runtime power management, not ATPX")
    assert rpm.decide(tmp_path, pc(tmp_path), [*ATPX_BOOT, "amdgpu 0000:0a:00.0: Using BACO for runtime pm"])[0] is True


def test_a_line_that_only_contains_the_words_does_not_count(tmp_path):
    """The kernel prints text that devices bring, for example a USB stick's product name. Such text must not pose as amdgpu's choice."""
    forged = [f"usb 1-4: Product: amdgpu {GPU}: Using BACO for runtime pm", f"hid-generic 0003:1234:5678.0001: input: amdgpu {GPU}: Using BACO for runtime pm"]
    assert rpm.chosen_way([*ATPX_BOOT, *forged], GPU) == "ATPX"
    assert rpm.decide(tmp_path, pc(tmp_path), [*ATPX_BOOT, *forged])[0] is True


def test_the_last_line_counts(tmp_path):
    """The driver was taken off the card and put back with another runpm=: the newer line wins, both ways."""
    assert rpm.decide(tmp_path, pc(tmp_path), [*ATPX_BOOT, f"amdgpu {GPU}: Using BACO for runtime pm"])[0] is False
    assert rpm.decide(tmp_path, pc(tmp_path), [f"amdgpu {GPU}: runtime pm is manually disabled", *ATPX_BOOT])[0] is True


@pytest.mark.parametrize("state", ["suspended", "error"])
def test_a_card_that_already_powered_down_is_reported_not_woken(tmp_path, state):
    """A start without a monitor: amdgpu took the card in the initramfs and powered it down before the coldplug. Writing "on" would only run the failing wake inside udev,
    so the answer is no, and the line is a warning that says that only a restart helps."""
    keep, why, prio = rpm.decide(tmp_path, pc(tmp_path, state=state), ATPX_BOOT)
    assert not keep and prio == 4 and f"already '{state}'" in why and "restart" in why
    assert rpm.decide(tmp_path, pc(tmp_path, state="active"), ATPX_BOOT)[0] is True


# --- without the kernel's word on this card -------------------------------------------------------------------------------------------------------------------------------------

def test_amdgpus_own_atpx_line_decides_when_the_cards_line_is_missing(tmp_path):
    dev = pc(tmp_path, tables={"DSDT": b"DSDT"})
    keep, why, _ = rpm.decide(tmp_path, dev, [FOUND])
    assert keep and "amdgpu found an ATPX method" in why
    keep, why, _ = rpm.decide(tmp_path, dev, [FOUND, "amdgpu: ATPX Hybrid Graphics"])
    assert not keep and "hybrid" in why
    assert rpm.decide(tmp_path, dev, [FOUND, "amdgpu: ATPX Hybrid Graphics, forcing to ATPX"])[0] is True


def test_without_any_log_line_atpx_in_a_table_and_two_displays_decide(tmp_path):
    keep, why, _ = rpm.decide(tmp_path, pc(tmp_path), [])
    assert keep and "an ACPI table has an ATPX method" in why and "does not say" in why


def test_an_unreadable_kernel_log_is_named_as_such(tmp_path):
    keep, why, _ = rpm.decide(tmp_path, pc(tmp_path), None)
    assert keep and why.startswith("the kernel log could not be read")


def test_without_a_log_line_atpx_in_a_dynamic_table_counts(tmp_path):
    dev = pc(tmp_path, tables={"DSDT": b"DSDT", "dynamic/SSDT14": b"SSDT..ATPX.."})
    assert rpm.decide(tmp_path, dev, [])[0]


def test_without_a_log_line_no_atpx_means_no(tmp_path):
    keep, why, _ = rpm.decide(tmp_path, pc(tmp_path, tables={"DSDT": b"DSDT ATIF ATCS", "SSDT1": b"SSDT", "FACP": b"ATPX in a table that holds no methods"}), [])
    assert not keep and "no ACPI table has an ATPX method" in why


def test_without_a_log_line_unreadable_tables_count_as_atpx(tmp_path, monkeypatch):
    """The program runs as root under udev; a policy could still forbid the tables. Then the screen wins. (Made unreadable by the test itself, so that it also runs as root.)"""
    dev = pc(tmp_path)
    real = Path.read_bytes

    def refuse(self):
        if "acpi/tables" in str(self):
            raise PermissionError(13, "Permission denied", str(self))
        return real(self)
    monkeypatch.setattr(Path, "read_bytes", refuse)
    keep, why, _ = rpm.decide(tmp_path, dev, [])
    assert keep and "could not be read" in why
    assert rpm.acpi_has_atpx(tmp_path) is None


def test_without_a_log_line_a_removable_card_is_left_alone(tmp_path):
    """amdgpu never uses ATPX for a removable card (dev_is_removable)."""
    dev = pc(tmp_path)
    (dev / "removable").write_text("removable\n")
    keep, why, _ = rpm.decide(tmp_path, dev, [])
    assert not keep and "removable" in why
    (dev / "removable").write_text("fixed\n")
    assert rpm.decide(tmp_path, dev, [])[0] is True


@pytest.mark.parametrize("displays", [((GPU, "0x030000", "amdgpu"),),
                                      ((IGPU, "0x030000", "i915"), (GPU, "0x030000", "amdgpu"), ("0000:0b:00.0", "0x038000", "amdgpu"))])
def test_without_a_log_line_atpx_needs_exactly_two_displays(tmp_path, displays):
    """amdgpu_atpx_detect() takes ATPX only with exactly two display devices: one card alone, or three, are not this fault."""
    keep, why, _ = rpm.decide(tmp_path, pc(tmp_path, displays=displays), [])
    assert not keep and "ATPX needs exactly 2" in why


def test_only_the_classes_that_amdgpu_counts_are_counted(tmp_path):
    """pci_get_class() matches 0x030000 and 0x038000 exactly: a 3D controller (0x030200) or another programming interface is not counted."""
    assert rpm.display_devices(tmp_path) == []
    pc(tmp_path, displays=((IGPU, "0x030000", "i915"), (GPU, "0x038000", "amdgpu"), ("0000:0c:00.0", "0x030200", "nouveau"), ("0000:0d:00.0", "0x030001", "x")))
    assert rpm.display_devices(tmp_path) == [IGPU, GPU]
    assert rpm.decide(tmp_path, tmp_path / "sys/devices/pci0000:00" / GPU, [])[0] is True


# --- reading the kernel log -----------------------------------------------------------------------------------------------------------------------------------------------------

def test_kmsg_records_are_read_one_by_one_past_an_overwritten_one(tmp_path, monkeypatch):
    """/dev/kmsg gives one record per read, EPIPE when a record was overwritten, and EAGAIN at the end. Header and dictionary are dropped."""
    records = [b"6,1200,6798125,-;amdgpu 0000:03:00.0: Using ATPX for runtime pm\n SUBSYSTEM=pci\n DEVICE=+pci:0000:03:00.0\n", BrokenPipeError(),
               b"6,1201,6800403,-;[drm] Initialized amdgpu 3.64.0 for 0000:03:00.0 on minor 2\n", BlockingIOError()]
    fake = tmp_path / "kmsg"
    fake.write_text("")

    def read(fd, n):
        item = records.pop(0)
        if isinstance(item, Exception):
            raise item
        return item
    monkeypatch.setattr(rpm.os, "read", read)
    assert rpm.kernel_log(fake) == [f"amdgpu {GPU}: Using ATPX for runtime pm", f"[drm] Initialized amdgpu 3.64.0 for {GPU} on minor 2"]
    assert records == []


def test_an_unreadable_kernel_log_is_none(tmp_path):
    assert rpm.kernel_log(tmp_path / "missing") is None


# --- the program as udev runs it --------------------------------------------------------------------------------------------------------------------------------------------------

def test_main_answers_with_its_exit_code_and_says_why(tmp_path, monkeypatch):
    dev = pc(tmp_path)
    log = tmp_path / "kmsg-out"
    monkeypatch.setattr(rpm, "kernel_log", lambda: ATPX_BOOT)
    monkeypatch.setattr(rpm, "decide", lambda root, device, messages, real=rpm.decide: real(tmp_path, device, messages))
    monkeypatch.setattr(rpm, "note", lambda prio, msg, real=rpm.note: real(prio, msg, log))
    assert rpm.main(["x", str(dev)]) == 0
    assert re.fullmatch(r"<5>tgos-gpu-runtime-pm: 0000:03:00\.0: runtime power management switched off for this boot: amdgpu uses ATPX.*\(KI-80\)\n", log.read_text())
    log.unlink()
    monkeypatch.setattr(rpm, "kernel_log", lambda: [f"amdgpu {GPU}: Using BACO for runtime pm"])
    assert rpm.main(["x", str(dev)]) == 1
    assert log.read_text().startswith("<6>tgos-gpu-runtime-pm: 0000:03:00.0: runtime power management unchanged: amdgpu uses BACO")
    log.unlink()
    (dev / "power/runtime_status").write_text("suspended\n")
    monkeypatch.setattr(rpm, "kernel_log", lambda: ATPX_BOOT)
    assert rpm.main(["x", str(dev)]) == 1
    assert log.read_text().startswith("<4>tgos-gpu-runtime-pm: 0000:03:00.0: runtime power management unchanged: amdgpu uses ATPX")
    assert rpm.main(["x"]) == 2


def test_the_program_runs_as_installed_and_only_reads(tmp_path):
    """Started like udev starts it (python3 -I, a path under /sys that does not exist here): it answers no, says so, and writes nothing next to itself. A copy writes its line
    to a file instead of /dev/kmsg, so that a test run as root (the lab, the CI container) leaves no line in the kernel log."""
    text = HELPER.read_text()
    assert text.startswith("#!/usr/bin/python3 -I\n") and text.count('Path("/dev/kmsg")') == 2
    copy, out = tmp_path / HELPER.name, tmp_path / "kmsg"
    copy.write_text(text.replace('Path("/dev/kmsg")', f'Path("{out}")'))
    run = subprocess.run([sys.executable, "-I", str(copy), "/sys/devices/pci0000:00/0000:ff:1f.7"], capture_output=True, text=True, timeout=60)
    assert run.returncode == 1
    assert out.read_text() == "<6>tgos-gpu-runtime-pm: 0000:ff:1f.7: runtime power management unchanged: not driven by amdgpu\n"
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted([copy.name, out.name])


# --- the rule ---------------------------------------------------------------------------------------------------------------------------------------------------------------------

def rule_lines() -> list[str]:
    return [line for line in RULE.read_text().splitlines() if line.strip() and not line.lstrip().startswith("#")]


def test_the_rule_runs_the_program_for_amdgpu_display_devices_only_and_writes_on():
    (line,) = rule_lines()
    keys = dict(re.findall(r'([A-Z]+(?:\{[^}]*\})?)\s*(?:==|=)\s*"([^"]*)"', line))
    assert keys == {"ACTION": "add|bind", "SUBSYSTEM": "pci", "DRIVER": "amdgpu", "ATTR{class}": "0x03*", "TEST": "power/control",
                    "PROGRAM": "/usr/libexec/tgos/tgos-gpu-runtime-pm %S%p", "ATTR{power/control}": "on"}
    assert line.rstrip().endswith('ATTR{power/control}="on"')        # the only assignment, after every match
    assert (FILES / keys["PROGRAM"].split()[0].lstrip("/")).resolve() == HELPER.resolve()


def test_the_rule_comes_with_the_image_and_passes_the_udev_check(tmp_path):
    """build.sh installs every file under image/files (helpers 0755); image/build/udev-check.py must not stop the build for it."""
    build = (REPO / "image/build/build.sh").read_text()
    assert "./usr/bin/*|./usr/libexec/*) mode=0755" in build
    root = tmp_path / "root"
    (root / "usr/lib/udev/rules.d").mkdir(parents=True)
    (root / "usr/lib/udev/rules.d" / RULE.name).write_text(RULE.read_text())
    taker = "usr/lib/udev/rules.d/72-tgos-input-access.rules"                  # (without TGOS's rule for keyboards and mice the check stops the build, KI-83)
    (root / taker).write_text((FILES / taker).read_text())
    (root / "usr/lib/udev/rules.d/99-systemd.rules").write_text("")           # a file of the base: with none of them the check says that it read nothing (E-734)
    run = subprocess.run([sys.executable, "-I", str(REPO / "image/build/udev-check.py"), "--root", str(root)], capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr


def test_the_real_udev_reads_the_rule_if_it_is_there():
    """udevadm verify (systemd 254 or newer) parses the rule as udev does. Skipped where there is no such udevadm (the CI container)."""
    try:
        version = subprocess.run(["udevadm", "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    except (FileNotFoundError, PermissionError):
        pytest.skip("no udevadm")
    if not version.split(".")[0].isdigit() or int(version.split(".")[0]) < 254:
        pytest.skip(f"udevadm {version!r} has no verify (systemd 254 or newer)")
    run = subprocess.run(["udevadm", "verify", "--resolve-names=never", str(RULE)], capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stdout + run.stderr
