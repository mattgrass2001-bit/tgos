"""Everyday annoyances 17 and 18 of docs/linux-annoyances.md: a PlayStation controller on a USB cable does not take over the PC's sound, and the mainboard's sound chip stays awake on mains power (no pop after a
pause). UNIT: the script runs on a made-up /sys, and the build step on copies of the base's lines. The base's own TuneD and WirePlumber ran with these files on made-up devices in a cloud container
(evidence/fixes/everyday-sound/on-the-base.sh, E-290); nothing here ran on a PC."""
from __future__ import annotations

import configparser
import os
import re
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
BUILD = Path(os.environ.get("TGOS_TEST_IMAGE_BUILD") or REPO / "image" / "build")
RULE = FILES / "usr" / "share" / "wireplumber" / "wireplumber.conf.d" / "60-tgos-controller-sound.conf"
PROFILES = FILES / "usr" / "lib" / "tuned" / "profiles"
SCRIPT = PROFILES / "tgos-sound-awake" / "script.sh"
STEP = BUILD / "power-profiles.py"

# The base's /etc/tuned/ppd.conf (Bazzite 45.20261207), without its comments
PPD = """[main]
default=balanced
battery_detection=true
sysfs_acpi_monitor=true

[profiles]
power-saver=powersave-bazzite
balanced=balanced-bazzite
performance=throughput-performance-bazzite

[battery]
balanced=balanced-battery-bazzite
power-saver=powersave-battery-bazzite
"""


# --- 17: the controller's sound ----------------------------------------------------------------------------------------------------------

def rule_lines() -> list[str]:
    return [l.strip() for l in RULE.read_text().splitlines() if l.strip() and not l.strip().startswith("#")]


def patterns() -> list[re.Pattern]:
    found = re.findall(r'\{ node\.name = "~([^"]+)" \}', "\n".join(rule_lines()))
    assert len(found) == 2
    return [re.compile(p) for p in found]


SONY = "usb-Sony_Interactive_Entertainment_"
COVERED = [f"alsa_output.{SONY}DualSense_Wireless_Controller-00.HiFi__Speaker__sink", f"alsa_input.{SONY}DualSense_Wireless_Controller-00.HiFi__Mic__source",
           f"alsa_output.{SONY}DualSense_Wireless_Controller-00.analog-surround-40", f"alsa_output.{SONY}DualSense_Edge_Wireless_Controller-00.analog-surround-40",
           "alsa_output.usb-Sony_Computer_Entertainment_Wireless_Controller-00.analog-stereo", "alsa_input.usb-Sony_Computer_Entertainment_Wireless_Controller-00.mono-fallback",
           f"alsa_output.{SONY}DUALSHOCK_R_4_USB_Wireless_Adaptor-00.analog-stereo", f"alsa_output.{SONY}DualSense_Wireless_Controller-00.2.HiFi__Speaker__sink"]
OTHERS = ["alsa_output.pci-0000_00_1f.3.analog-stereo", "alsa_input.pci-0000_00_1f.3.analog-stereo", "alsa_output.pci-0000_03_00.1.hdmi-stereo", "alsa_output.usb-Sony_INZONE_H9-00.HiFi__Headphones__sink",
          "alsa_output.usb-Sony_WH-1000XM5-00.analog-stereo", "alsa_output.usb-HyperX_Cloud_II_Wireless-00.analog-stereo", "alsa_output.usb-Microsoft_Xbox_Wireless_Controller-00.analog-stereo",
          "alsa_card." + SONY + "DualSense_Wireless_Controller-00", "bluez_output.AA_BB.1", "alsa_outputXusb-Sony_Interactive_Entertainment_Wireless_Controller-00.x"]


@pytest.mark.parametrize("name", COVERED)
def test_the_rule_covers_the_playstation_controllers(name):
    assert any(p.search(name) for p in patterns())


@pytest.mark.parametrize("name", OTHERS)
def test_the_rule_leaves_other_devices_alone(name):
    assert not any(p.search(name) for p in patterns())


def test_the_rule_only_lowers_the_priorities():
    lines = rule_lines()
    assert lines[0] == "monitor.alsa.rules = [" and lines[-1] == "]"
    text = "\n".join(lines)
    assert text.count("{") == text.count("}") and text.count("[") - text.count("[.]") == text.count("]") - text.count("[.]")
    assert re.findall(r"^([a-z.]+) = (\d+)$", text, re.M) == [("priority.driver", "100"), ("priority.session", "100")]
    assert "update-props = {" in text
    assert not re.search(r"disabled|hidden|suspend", text)                # the controller can still be chosen


# --- 18: the sound chip stays awake -----------------------------------------------------------------------------------------------------

class Sys:
    """A made-up /sys with sound chips: name, driver ("" for none) and what power/control holds."""

    def __init__(self, root: Path, chips: dict[str, tuple[str, str]]):
        self.root, self.note = root / "sys", root / "run" / "tgos-sound-awake"
        self.note.parent.mkdir()
        self.bus = self.root / "bus" / "hdaudio"
        (self.bus / "devices").mkdir(parents=True)
        for name, (driver, control) in chips.items():
            d = self.root / "devices" / "pci" / name
            (d / "power").mkdir(parents=True)
            (d / "power" / "control").write_text(control + "\n")
            if driver:
                (self.bus / "drivers" / driver).mkdir(parents=True, exist_ok=True)
                (d / "driver").symlink_to(self.bus / "drivers" / driver)
            (self.bus / "devices" / name).symlink_to(d)

    def run(self, *args: str) -> subprocess.CompletedProcess:
        done = subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, timeout=30,
                              env={"PATH": os.environ["PATH"], "TGOS_SYSFS": str(self.root), "TGOS_SOUND_STATE": str(self.note)})
        assert done.returncode == 0, done.stderr
        return done

    def state(self) -> dict[str, str]:
        return {p.name: (p / "power" / "control").read_text().strip() for p in sorted((self.bus / "devices").iterdir())}


CHIPS = {"hdaudioC0D0": ("snd_hda_codec_alc882", "auto"), "hdaudioC0D2": ("snd_hda_codec_intelhdmi", "auto"), "hdaudioC1D0": ("snd_hda_codec_atihdmi", "auto"),
         "hdaudioC2D0": ("snd_hda_codec_nvhdmi", "auto"), "hdaudioC3D0": ("snd_hda_codec_generic", "on"), "hdaudioC4D0": ("", "auto"), "hdaudioC5D0": ("another_driver", "auto"), "ehdaudio0D0": ("snd_hda_codec_alc269", "auto")}


def test_start_wakes_only_the_mainboards_chip(tmp_path):
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.run("start")
    assert s.state() == {**before, "hdaudioC0D0": "on"}                    # no HDMI chip (KI-81), none without a driver or with an unknown one, none of another kind of controller
    assert s.note.read_text() == "hdaudioC0D0\n"                          # the chip that was "on" is the kernel's or the person's, so it is not noted


def test_stop_puts_back_only_what_start_changed(tmp_path):
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.run("start")
    s.run("stop")
    assert s.state() == before                                            # hdaudioC3D0 is still "on"
    assert not s.note.exists()


def test_two_starts_and_one_stop(tmp_path):
    """TuneD does not stop a profile before a start after a crash; the note must not lose the chip or name it twice."""
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.run("start")
    s.run("start")
    assert s.note.read_text() == "hdaudioC0D0\n"
    s.run("stop")
    assert s.state() == before


@pytest.mark.parametrize("control", ["on", "auto"])
def test_stop_without_a_start_and_other_words_change_nothing(tmp_path, control):
    """TuneD also calls the script with "verify"."""
    s = Sys(tmp_path, {"hdaudioC0D0": ("snd_hda_codec_alc882", control)})
    for args in (["stop"], ["verify"], ["reload"], [], ["start; echo x"]):
        assert s.run(*args).stdout == ""
        assert s.state() == {"hdaudioC0D0": control} and not s.note.exists()


def test_a_pc_without_such_a_chip_and_a_chip_that_is_gone(tmp_path):
    s = Sys(tmp_path, {})
    assert s.run("start").stderr == "" and s.run("stop").stderr == ""
    assert not s.note.exists()
    s.note.write_text("hdaudioC9D9\n../../../devices/x\n\n")               # a card that was taken out, and lines that are no chip
    (s.root / "bus" / "hdaudio" / "devices" / "hdaudioC0D0").mkdir()
    assert s.run("stop").stderr == ""
    assert not s.note.exists() and not (s.root / "bus" / "hdaudio" / "devices" / "hdaudioC9D9").exists()


def test_the_script_is_a_program_with_bash():
    assert stat.S_IMODE(SCRIPT.stat().st_mode) & 0o111 == 0o111
    assert SCRIPT.read_text().startswith("#!/usr/bin/bash\n")


def profile(name: str) -> configparser.ConfigParser:
    c = configparser.ConfigParser(interpolation=None)
    c.read_string((PROFILES / name / "tuned.conf").read_text())
    return c


def test_the_profiles_are_the_bases_plus_the_script():
    for ours, base in (("tgos-balanced", "balanced-bazzite"), ("tgos-performance", "throughput-performance-bazzite")):
        c = profile(ours)
        assert c.sections() == ["main"] and c["main"]["include"] == f"{base},tgos-sound-awake"
    c = profile("tgos-sound-awake")
    assert c.sections() == ["main", "script"] and "include" not in c["main"]
    assert dict(c["script"]) == {"script": "${i:PROFILE_DIR}/script.sh"}


# --- the build step ---------------------------------------------------------------------------------------------------------------------

def image(root: Path, ppd: str = PPD, without: str = "") -> Path:
    for name in ("balanced-bazzite", "throughput-performance-bazzite", "tgos-balanced", "tgos-performance"):
        if name != without:
            (root / "usr/lib/tuned/profiles" / name).mkdir(parents=True)
            (root / "usr/lib/tuned/profiles" / name / "tuned.conf").write_text("[main]\n")
    (root / "etc/tuned").mkdir(parents=True)
    (root / "etc/tuned/ppd.conf").write_text(ppd)
    return root


def step(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(STEP), "--root", str(root)], capture_output=True, text=True, timeout=30)


def test_the_build_step_changes_two_lines_on_mains_power_only(tmp_path):
    root = image(tmp_path)
    done = step(root)
    assert done.returncode == 0, done.stderr
    assert (root / "etc/tuned/ppd.conf").read_text() == PPD.replace("\nbalanced=balanced-bazzite\n", "\nbalanced=tgos-balanced\n").replace("=throughput-performance-bazzite\n", "=tgos-performance\n")


@pytest.mark.parametrize("change", [("balanced=balanced-bazzite", "balanced=balanced"), ("performance=throughput-performance-bazzite", "performance=latency-performance"),
                                    ("performance=throughput-performance-bazzite\n", ""), ("[profiles]", "[profile]"),
                                    ("performance=throughput-performance-bazzite\n", "performance=throughput-performance-bazzite\nperformance=throughput-performance-bazzite\n")])
def test_the_build_stops_when_the_base_changed_its_mapping(tmp_path, change):
    ppd = PPD.replace(*change)
    assert ppd != PPD
    root = image(tmp_path, ppd)
    done = step(root)
    assert done.returncode == 1 and "D-145" in done.stderr
    assert (root / "etc/tuned/ppd.conf").read_text() == ppd


@pytest.mark.parametrize("name", ["balanced-bazzite", "throughput-performance-bazzite", "tgos-balanced", "tgos-performance"])
def test_the_build_stops_when_a_profile_is_missing(tmp_path, name):
    done = step(image(tmp_path, without=name))
    assert done.returncode == 1 and name in done.stderr


def test_the_step_fits_the_files_and_the_build_runs_it():
    """The names in the build step, in the profiles of image/files and in the base's lines are the same, and build.sh installs the script as a program before it runs the step."""
    text = STEP.read_text()
    for ours, base in (("tgos-balanced", "balanced-bazzite"), ("tgos-performance", "throughput-performance-bazzite")):
        assert f'("{base}", "{ours}")' in text and (PROFILES / ours / "tuned.conf").is_file()
    build = (BUILD / "build.sh").read_text()
    mode = build.index("./usr/lib/tuned/profiles/*/script.sh) mode=0755 ;;")
    assert mode < build.index("*) mode=0644 ;;") < build.index('\npython3 "$CTX/image/build/power-profiles.py"\n')
