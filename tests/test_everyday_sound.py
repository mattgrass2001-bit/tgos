"""Everyday annoyances 17 and 18 of docs/linux-annoyances.md: a PlayStation controller on a USB cable does not take over the PC's sound, and the PC's analog sound chip stays awake on mains power, to avoid a pop
after a pause. UNIT: the script runs on a made-up /sys, and the build step on copies of the base's lines. The base's own TuneD and WirePlumber ran with these files on made-up devices in a cloud container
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
STEP = BUILD / "sound-profiles.py"

# The base's /etc/tuned/ppd.conf and two of its profiles (Bazzite 45.20261207), without their comments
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
BASE = """#
# tuned configuration
#

[main]
summary = General non-specialized tuned profile with added Bazzite tweaks
include = {}

[script]
script=${{i:PROFILE_DIR}}/script.sh
"""
INCLUDES = {"balanced-bazzite": "balanced", "throughput-performance-bazzite": "throughput-performance"}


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

    def run(self, *args: str, on_mains: bool = True) -> subprocess.CompletedProcess:
        done = subprocess.run([str(SCRIPT), *args], capture_output=True, text=True, timeout=30,
                              env={"PATH": os.environ["PATH"], "TGOS_SYSFS": str(self.root), "TGOS_SOUND_STATE": str(self.note), "TGOS_ON_MAINS": "/bin/true" if on_mains else "/bin/false"})
        assert done.returncode == 0, done.stderr
        return done

    def state(self) -> dict[str, str]:
        return {p.name: (p / "power" / "control").read_text().strip() for p in sorted((self.bus / "devices").iterdir())}


CHIPS = {"hdaudioC0D0": ("snd_hda_codec_alc882", "auto"), "hdaudioC0D2": ("snd_hda_codec_intelhdmi", "auto"), "hdaudioC1D0": ("snd_hda_codec_atihdmi", "auto"),
         "hdaudioC2D0": ("snd_hda_codec_nvhdmi", "auto"), "hdaudioC3D0": ("snd_hda_codec_generic", "on"), "hdaudioC4D0": ("", "auto"), "hdaudioC5D0": ("another_driver", "auto"), "hdaudioC6D0": ("snd_hda_codec_cx20751", "auto"), "hdaudioC7D0": ("snd_hda_codec_hdmi", "auto"), "hdaudioC8D0": ("snd_hda_codec_simplehdmi", "auto"), "ehdaudio0D0": ("snd_hda_codec_alc269", "auto")}


def test_start_wakes_only_the_analog_chips(tmp_path):
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.run("start")
    assert s.state() == {**before, "hdaudioC0D0": "on", "hdaudioC6D0": "on"}                    # no HDMI chip (KI-81), none without a driver or with an unknown one, none of another kind of controller
    assert s.note.read_text() == "hdaudioC0D0\nhdaudioC6D0\n"                          # the chip that was "on" is the kernel's or the person's, so it is not noted


@pytest.mark.parametrize("args", [["stop"], ["stop", "full_rollback"]])
def test_stop_puts_back_only_what_start_changed(tmp_path, args):
    """TuneD calls the script with "stop full_rollback" when it changes the profile and when it ends."""
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.run("start")
    s.run(*args)
    assert s.state() == before                                            # hdaudioC3D0 is still "on"
    assert not s.note.exists()


def test_on_battery_the_chip_is_left_to_the_kernel(tmp_path):
    """Bazzite's balanced-battery-bazzite includes balanced-bazzite, so TuneD starts the script on battery too."""
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.run("start", on_mains=False)
    assert s.state() == before and not s.note.exists()
    s.run("start")
    s.run("stop", "full_rollback", on_mains=False)                        # unplugged: the old profile ends while the PC is on battery already
    assert s.state() == before and not s.note.exists()


def test_a_chip_that_cannot_be_noted_is_not_changed(tmp_path):
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.note.parent.rmdir()
    s.run("start")
    assert s.state() == before


def test_the_defaults_are_the_real_places():
    text = SCRIPT.read_text()
    assert re.search(r"^sysfs=\$\{TGOS_SYSFS:-/sys\}$", text, re.M)
    assert re.search(r"^changed=\$\{TGOS_SOUND_STATE:-/run/tuned/tgos-sound-awake\} ", text, re.M)       # TuneD's own folder: it exists while TuneD runs
    assert re.search(r"^on_mains=\$\{TGOS_ON_MAINS:-/usr/bin/systemd-ac-power\} ", text, re.M)


def test_two_starts_and_one_stop(tmp_path):
    """TuneD does not stop a profile before a start after a crash; the note must not lose the chip or name it twice."""
    s = Sys(tmp_path, CHIPS)
    before = s.state()
    s.run("start")
    s.run("start")
    assert s.note.read_text() == "hdaudioC0D0\nhdaudioC6D0\n"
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
    left = s.root / "bus" / "hdaudio" / "devices" / "hdaudioC9D0" / "power" / "control"
    left.parent.mkdir(parents=True)
    left.write_text("on\n")
    s.note.write_text("hdaudioC8D9\n../../../devices/x\n\nhdaudioC9D0\n")    # a card that was taken out, lines that are no chip, and a chip that is still there
    assert s.run("stop").stderr == ""
    assert left.read_text() == "auto\n"
    assert not s.note.exists() and not (s.root / "bus" / "hdaudio" / "devices" / "hdaudioC8D9").exists()


def test_the_script_is_a_program_with_bash():
    assert stat.S_IMODE(SCRIPT.stat().st_mode) & 0o111 == 0o111
    assert SCRIPT.read_text().startswith("#!/usr/bin/bash\n")


def test_the_profile_is_only_the_script():
    c = configparser.ConfigParser(interpolation=None)
    c.read_string((PROFILES / "tgos-sound-awake" / "tuned.conf").read_text())
    assert c.sections() == ["main", "script"] and "include" not in c["main"]
    assert dict(c["script"]) == {"script": "${i:PROFILE_DIR}/script.sh"}


# --- the build step ---------------------------------------------------------------------------------------------------------------------

def image(root: Path, ppd: str = PPD, profiles: dict[str, str] | None = None) -> Path:
    files = {f"usr/lib/tuned/profiles/{name}/tuned.conf": BASE.format(includes) for name, includes in INCLUDES.items()}
    files |= {"usr/lib/tuned/profiles/tgos-sound-awake/tuned.conf": "[main]\n", "etc/tuned/ppd.conf": ppd}
    files |= {f"usr/lib/tuned/profiles/{name}/tuned.conf": text for name, text in (profiles or {}).items()}
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def tree(root: Path) -> dict[str, str]:
    return {str(p.relative_to(root)): p.read_text() for p in root.rglob("*") if p.is_file()}


def step(root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(STEP), "--root", str(root)], capture_output=True, text=True, timeout=30)


def test_the_build_step_adds_the_profile_to_the_two_includes_and_changes_nothing_else(tmp_path):
    """No new profile names and no change in /etc: TuneD saves the running profile's name in /etc, and on an image without that name it would apply no profile (the review of E-290)."""
    root = image(tmp_path)
    before = tree(root)
    done = step(root)
    assert done.returncode == 0, done.stderr
    want = dict(before)
    for name, includes in INCLUDES.items():
        want[f"usr/lib/tuned/profiles/{name}/tuned.conf"] = BASE.format(f"{includes},tgos-sound-awake")
    assert tree(root) == want


def refused(root: Path) -> None:
    before = tree(root)
    done = step(root)
    assert done.returncode == 1 and "D-145" in done.stderr, done.stderr
    assert tree(root) == before


@pytest.mark.parametrize("change", [("balanced=balanced-bazzite", "balanced=balanced"), ("performance=throughput-performance-bazzite", "performance=latency-performance"),
                                    ("performance=throughput-performance-bazzite\n", ""), ("[profiles]", "[profile]")])
def test_the_build_stops_when_the_base_changed_its_mapping(tmp_path, change):
    assert PPD.replace(*change) != PPD
    refused(image(tmp_path, PPD.replace(*change)))


@pytest.mark.parametrize("name", INCLUDES)
@pytest.mark.parametrize("line", ["include = other", "include = balanced, other", "", "include = {0}\ninclude = {0}", "#include = {0}", "include = {0}-x", "include = {0}\n[x]\ninclude=y"])
def test_the_build_stops_when_a_profile_of_the_base_is_built_in_another_way(tmp_path, name, line):
    text = BASE.format(INCLUDES[name]).replace(f"include = {INCLUDES[name]}", line.format(INCLUDES[name]))
    refused(image(tmp_path, profiles={name: text}))


def test_the_build_stops_when_it_ran_already_or_the_profile_is_missing(tmp_path):
    root = image(tmp_path)
    assert step(root).returncode == 0
    refused(root)
    root = image(tmp_path / "2")
    (root / "usr/lib/tuned/profiles/tgos-sound-awake/tuned.conf").unlink()
    refused(root)


def test_the_build_runs_the_step_between_the_files_and_the_image_checks():
    """build.sh installs the script as a program, then runs the step, and only then the checks that read the image's TuneD files (rollback-check.py)."""
    build = (BUILD / "build.sh").read_text()
    places = [build.index(x) for x in ("./usr/lib/tuned/profiles/*/script.sh) mode=0755 ;;", "*) mode=0644 ;;", '\npython3 "$CTX/image/build/sound-profiles.py"\n', '\npython3 "$CTX/image/build/rollback-check.py"\n')]
    assert places == sorted(places)
    assert 'add_argument("--root", default="/", type=Path)' in STEP.read_text()


def test_the_image_has_no_tuned_profile_name_that_a_pc_would_save():
    """Only the part that Bazzite's profiles include: a profile of TGOS's own that the desktop chooses would be saved in /etc/tuned/active_profile and be missing on every other image."""
    assert sorted(p.name for p in PROFILES.iterdir()) == ["tgos-sound-awake"]
    assert not (FILES / "etc" / "tuned").exists()
