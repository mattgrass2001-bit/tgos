"""Bazzite's fix for the keyboard of Framework laptops with an Intel processor, beside TGOS's own `module_blacklist=` (D-243): the kernel keeps only the last word of that name. The build's step runs here
on the parts of Bazzite's script that it touches (`bazzite-hardware-setup` of 45.20261221), and the changed script on made-up PCs."""
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
SCRIPT = r'''#!/usr/bin/bash
HWS_VER=93
HWS_VER_FILE="/etc/bazzite/hws_version"
HWS_VER_RAN=$(cat $HWS_VER_FILE)
if [[ "$HWS_VER_RAN" == "$HWS_VER" ]]; then
  echo "Hardware setup already ran for version $HWS_VER_RAN, skipping"
  exit 0
fi
VEN_ID="$(cat /sys/devices/virtual/dmi/id/chassis_vendor)"
CPU_VENDOR=$(grep "vendor_id" "/proc/cpuinfo" | uniq | awk -F": " '{ print $2 }')
KARGS=$(rpm-ostree kargs)
NEEDED_KARGS=()
SHOULD_REBOOT=false
if [[ ":Framework:" =~ ":$VEN_ID:" ]]; then
  if [[ "GenuineIntel" == "$CPU_VENDOR" ]]; then
    if [[ ! $KARGS =~ "hid_sensor_hub" ]]; then
      echo "Intel Framework Laptop detected, applying needed keyboard fix"
      NEEDED_KARGS+=("--append-if-missing=module_blacklist=hid_sensor_hub");
    fi
  fi
fi
if (( ${#NEEDED_KARGS[@]} > 0 )); then
  rpm-ostree kargs "${NEEDED_KARGS[@]}" || exit 1
  SHOULD_REBOOT=true
fi
echo $HWS_VER > $HWS_VER_FILE
if [[ "$SHOULD_REBOOT" == true ]]; then
  reboot
fi
'''
OLD, NEW, OURS = "module_blacklist=hid_sensor_hub", "modprobe.blacklist=hid_sensor_hub", "module_blacklist=ryzen_smu"


def step(root: Path, script: str) -> subprocess.CompletedProcess:
    text = re.search(r"^# --- 6f\. .*?(?=^# --- 7\.)", (REPO / "image/build/build.sh").read_text(), re.M | re.S)[0]
    (root / "usr/libexec").mkdir(parents=True)
    (root / "usr/libexec/bazzite-hardware-setup").write_text(script)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", text.replace("setup=/usr/", f"setup={root}/usr/")], capture_output=True, text=True, timeout=20)


def start(root: Path, vendor: str, cpu: str, line: str, ran: str) -> tuple[list[str], bool]:
    """One start of a PC: the parameters that the script asks rpm-ostree for, and whether it restarts the PC."""
    for name, text in (("sys/devices/virtual/dmi/id/chassis_vendor", vendor), ("proc/cpuinfo", f"vendor_id\t: {cpu}\n" * 2), ("proc/cmdline", line), ("etc/bazzite/hws_version", ran)):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text + "\n")
    asked = root / "asked"
    asked.write_text("")
    (root / "bin").mkdir(exist_ok=True)
    for tool, does in (("rpm-ostree", f'if [ $# = 1 ]; then cat {root}/proc/cmdline; else shift; printf "%s\\n" "$@" >>{asked}; fi'), ("reboot", f"echo RESTART >>{asked}")):
        (root / "bin" / tool).write_text(f"#!/bin/sh\n{does}\n")
        (root / "bin" / tool).chmod(0o755)
    text = re.sub(r"(?<=[\s\"])/(?=etc/|proc/|sys/)", f"{root}/", (root / "usr/libexec/bazzite-hardware-setup").read_text())
    p = subprocess.run(["bash", "-c", text], env={**os.environ, "PATH": f"{root}/bin:{os.environ['PATH']}"}, capture_output=True, text=True, timeout=20)
    assert p.returncode == 0, p
    said = asked.read_text().split()
    return [w for w in said if w != "RESTART"], "RESTART" in said


@pytest.mark.parametrize("vendor, cpu, line, ran, asks", [
    ("Framework", "GenuineIntel", f"rw {OURS}", "", True), ("Framework", "GenuineIntel", f"rw {OLD} {OURS}", "93", True), ("Framework", "GenuineIntel", f"rw {OURS} {NEW}", "93", False),
    ("Framework", "GenuineIntel", f"rw {OURS} {NEW}", "92", False), ("Framework", "GenuineIntel", f"rw {OURS}", "93", False), ("Framework", "AuthenticAMD", f"rw {OLD} {OURS}", "93", False),
    ("Lenovo", "GenuineIntel", f"rw {OLD} {OURS}", "93", False), ("Framework", "GenuineIntel", f"rw {OLD}x {OURS}", "93", False),
], ids=["a new installation", "an update from the old word", "the start after it", "a later version of the script", "the owner took it away", "an AMD processor", "another maker", "another word"])
def test_the_keyboard_fix_no_longer_takes_the_place_of_tgos_word(tmp_path, vendor, cpu, line, ran, asks):
    p = step(tmp_path, SCRIPT)
    assert p.returncode == 0, p
    assert start(tmp_path, vendor, cpu, line, ran) == (([f"--append-if-missing={NEW}", f"--delete-if-present={OLD}"], True) if asks else ([], False))


def test_a_base_that_no_longer_has_it_is_left_alone(tmp_path):
    script = SCRIPT.replace(OLD, NEW)
    assert step(tmp_path, script).returncode == 0 and (tmp_path / "usr/libexec/bazzite-hardware-setup").read_text() == script


@pytest.mark.parametrize("change", [
    (OLD, "module_blacklist=hid_sensor_hub,other"), ('=~ "hid_sensor_hub"', '=~ "sensor_hub"'), ("HWS_VER_RAN=$(", "RAN=$("), ("reboot\nfi\n", "reboot\nfi\nrpm-ostree kargs --append-if-missing=module_blacklist=another\n"),
], ids=["another word", "another question", "another version check", "a second driver"])
def test_a_base_that_does_it_differently_stops_the_build(tmp_path, change):
    assert SCRIPT.count(change[0]) == 1
    p = step(tmp_path, SCRIPT.replace(*change))
    assert p.returncode == 1 and "in another way than the one that was read for D-243" in p.stderr
