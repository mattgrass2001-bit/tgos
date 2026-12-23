"""Only root and the group render use the PC's AI processor (KI-319, D-272): TGOS's udev rule, and what udev-check.py says of rules about /dev/accel/accel*."""
import importlib.machinery
import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
RULES = "usr/lib/udev/rules.d/"
NAME = RULES + "72-tgos-ai-processor.rules"
OURS = (REPO / "image/files" / NAME).read_text()
BASE = 'SUBSYSTEM=="accel", GROUP="render", MODE="0666"\n'                        # systemd 262.2, Bazzite 45.20261221
loader = importlib.machinery.SourceFileLoader("udev_check_ai", str(REPO / "image/build/udev-check.py"))
uc = importlib.util.module_from_spec(importlib.util.spec_from_loader("udev_check_ai", loader))
loader.exec_module(uc)


@pytest.mark.parametrize("change, says", [
    ({}, None),
    ({NAME: "# nothing\n"}, "50-udev-default.rules:1 gives away /dev/accel/accel*"),
    ({"etc/udev/rules.d/72-tgos-ai-processor.rules": ""}, "50-udev-default.rules:1 gives away /dev/accel/accel*"),
    ({NAME: OURS.replace("0660", "0666")}, "72-tgos-ai-processor.rules:8 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'KERNEL=="accel0", MODE="0666"\n'}, "99-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "60-npu.rules": 'SUBSYSTEM=="accel", TAG+="uaccess"\n'}, "60-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "60-npu.rules": 'SUBSYSTEMS=="pci", ATTRS{vendor}=="0x1022", KERNEL=="accel*", MODE:="0666"\n'}, "60-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'KERNEL=="accel*", DRIVERS=="amdxdna_accel_driver", MODE="0666"\n'}, "99-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'SUBSYSTEM=="accel", KERNELS=="0000:66:00.1", MODE="0666"\n'}, "99-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'ENV{DEVTYPE}=="accel_minor", MODE="0666"\n'}, "99-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'KERNEL!="accel*", GOTO="end"\nATTRS{fw_version}=="?*", MODE="0666"\nLABEL="end"\n'}, "99-npu.rules:2 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'SUBSYSTEM!="accel", GOTO="end"\nATTRS{fw_version}=="?*", MODE="0666"\nLABEL="end"\n'}, "99-npu.rules:2 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'SUBSYSTEM=="accel", ATTR{device/fw_version}=="?*", MODE="0666"\n'}, "99-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'SUBSYSTEM=="accel", GROUP="video"\n'}, "99-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'SUBSYSTEM=="accel", RUN+="/usr/bin/chmod 666 $devnode"\n'}, "99-npu.rules:1 gives away /dev/accel/accel*"),
    ({RULES + "99-npu.rules": 'SUBSYSTEM=="drm", RUN+="/usr/bin/sh /x /dev/accel/accel0"\n'}, "99-npu.rules:1 runs a program that names an input node"),
    ({RULES + "60-keyboard-light.rules": 'SUBSYSTEMS=="usb|hidraw", ATTRS{idVendor}=="0b05", ATTRS{idProduct}=="1abe", TAG+="uaccess"\n'}, None),
    ({RULES + "60-scanner.rules": 'ATTRS{type}=="3", ATTRS{vendor}=="EPSON*", ENV{libsane_matched}="yes"\nENV{libsane_matched}=="yes", TAG+="uaccess"\n'}, None),
    ({RULES + "60-gpu.rules": 'SUBSYSTEM=="drm", KERNEL=="renderD*", GROUP="render", MODE="0666"\n'}, None),
], ids=["as it is", "without the rule", "hidden by an empty file in the image", "open again", "by its name", "for the person at the screen", "by its maker, for good", "by its driver", "by its place", "by its kind",
        "by an attribute of its driver", "the same, by its class", "by an attribute under device/", "another group", "a program",
        "a program for another device", "a rule about a keyboard", "a rule about scanners", "a rule about graphics"])
def test_the_build_reads_who_gets_the_ai_processor(tmp_path, change, says):
    for name, text in ({RULES + "50-udev-default.rules": BASE, NAME: OURS} | change).items():
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(text)
    found = [f for f in uc.check(tmp_path) if "accel" in f]
    assert not found if says is None else any(says in f for f in found), found


def test_the_way_back_is_in_the_file():
    assert "usermod -aG render" in OURS and [line for line in OURS.splitlines() if line and not line.startswith("#")] == ['SUBSYSTEM=="accel", GROUP="render", MODE="0660"']
