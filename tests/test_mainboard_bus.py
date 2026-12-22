"""KI-265, D-237: the mainboard's I2C and SMBus buses belong to root, unless the owner opens them or had OpenRGB when the rule came.

Part 1 runs the base's two rules for these buses, TGOS's 72-tgos-mainboard-bus.rules and systemd's 73-seat-late.rules through the model of udev in test_input_access.py. Part 2 runs
tgos-mainboard-bus in a made-up PC (its paths are moved below a folder of the test) with a stand-in for `udevadm`. Part 3 looks at the unit, the recipe and the build."""
import os
import re
import shutil
import subprocess

import pytest

from test_input_access import FILES, REPO, SYSTEMD_73, Node, apply_rules, linux

RULE = FILES / "usr/lib/udev/rules.d/72-tgos-mainboard-bus.rules"
PROGRAM = FILES / "usr/libexec/tgos/tgos-mainboard-bus"
UNIT = FILES / "usr/lib/systemd/system/tgos-mainboard-bus.service"
ALLOWED = "etc/tgos/programs-may-use-the-mainboard-bus"
BASE = {"60-openrgb.rules": 'KERNEL=="i2c-[0-99]*", TAG+="uaccess"\n',                                       # as the packages of the base have them (45.20261221)
        "60-ddcutil-i2c.rules": 'SUBSYSTEM=="i2c-dev", KERNEL=="i2c-[0-9]*", ATTRS{class}=="0x03*", TAG+="uaccess"\n', "73-seat-late.rules": SYSTEMD_73}


def pci(number, kind):
    return ("pci", f"0000:{number}", {"class": kind})


BRIDGE = pci("00:01.1", "0x060400")
SMBUS = [("i2c", "i2c-3", {}), pci("00:14.0", "0x0c0500")]
BUSES = {
    "the memory modules' bus (AMD and Intel)": (SMBUS, False),
    "a laptop's bus of the touchpad": ([("i2c", "i2c-1", {}), ("platform", "AMDI0010:01", {}), ("acpi", "AMDI0010:01", {})], False),
    "the USB-C part of a graphics card": ([("i2c", "i2c-9", {}), pci("01:00.3", "0x0c8000"), BRIDGE], False),
    "a graphics card, straight": ([("i2c", "i2c-4", {}), pci("03:00.0", "0x030000"), BRIDGE], True),
    "a monitor at a graphics card": ([("i2c", "i2c-7", {}), ("drm", "card1-DP-1", {}), ("drm", "card1", {}), pci("03:00.0", "0x030000"), BRIDGE], True),
    "a graphics card without a monitor output (3D controller)": ([("i2c", "i2c-4", {}), pci("01:00.0", "0x030200"), BRIDGE], True),
    "a DisplayLink dock": ([("i2c", "i2c-8", {}), ("platform", "evdi.0", {})], True),
    "a laptop's camera sensor behind Intel's USB bridge": ([("i2c", "i2c-8", {}), ("auxiliary", "usbio-bridge.i2c.0", {"(driver)": "i2c-usbio"}), ("usb", "1-7:1.0", {"(driver)": "usbio-bridge"}),
                                                           ("usb", "1-7", {"(driver)": "usb"}), pci("00:14.0", "0x0c0330")], False),
    "the same behind the older bridge": ([("i2c", "i2c-8", {}), ("auxiliary", "ljca.ljca-i2c.0", {}), ("usb", "1-7:1.0", {"(driver)": "ljca"}), ("usb", "1-7", {"(driver)": "usb"})], False),
    "a USB adapter": ([("i2c", "i2c-8", {}), ("usb", "1-2:1.0", {"(driver)": "i2c-tiny-usb"}), ("usb", "1-2", {}), pci("00:14.0", "0x0c0330")], True),
}


def given(tmp_path, parents, kernel="i2c-3", with_rule=True, action="add"):
    rules = tmp_path / "root/usr/lib/udev/rules.d"
    rules.mkdir(parents=True, exist_ok=True)
    for name, text in {**BASE, **({RULE.name: RULE.read_text()} if with_rule else {})}.items():
        (rules / name).write_text(text)
    return apply_rules(rules, Node("i2c-dev", kernel, {"MAJOR": "89"}, {"name": "x"}, parents), action)[2]


@linux
@pytest.mark.parametrize("parents, kept", BUSES.values(), ids=BUSES)
def test_only_the_buses_of_graphics_cards_docks_and_usb_stay_with_programs(tmp_path, parents, kept):
    assert given(tmp_path / "old", parents, with_rule=False), "the base's rules gave every bus away"
    assert given(tmp_path, parents) is kept
    assert given(tmp_path, parents, action="change") is kept
    (tmp_path / "root" / ALLOWED).parent.mkdir(parents=True)
    (tmp_path / "root" / ALLOWED).write_text("")
    assert given(tmp_path, parents), "the owner has opened them"


@linux
@pytest.mark.parametrize("name", BUSES)
def test_the_advice_for_older_versions_closes_the_same_buses_and_those_of_usb_devices(tmp_path, name):
    """KI-265 tells people with 0.1.8 to write a small rule file by hand."""
    row = re.search(r"^\| KI-265 .*$", (REPO / "docs/known-issues.md").read_text(), re.M)[0].replace("\\|", "|")
    advice = re.search(r"`(printf .*?) \| sudo tee /etc/udev/rules\.d/72-no-mainboard-bus\.rules`", row)[1]
    rules = tmp_path / "root/usr/lib/udev/rules.d"
    rules.mkdir(parents=True)
    text = subprocess.run(["bash", "-c", advice], capture_output=True, text=True, check=True).stdout
    for file, lines in {**BASE, "72-no-mainboard-bus.rules": text}.items():
        (rules / file).write_text(lines)
    assert apply_rules(rules, Node("i2c-dev", "i2c-3", {}, {"name": "x"}, BUSES[name][0]))[2] is (BUSES[name][1] and name != "a USB adapter")


@linux
def test_the_rule_leaves_other_devices_alone(tmp_path):
    rules = tmp_path / "root/usr/lib/udev/rules.d"
    rules.mkdir(parents=True)
    (rules / "70-x.rules").write_text('TAG+="uaccess"\n')
    shutil.copy(RULE, rules)
    (rules / "73-seat-late.rules").write_text(SYSTEMD_73)
    assert apply_rules(rules, Node("sound", "controlC0", {}, {}, [pci("00:1f.3", "0x040300")]))[2]


@pytest.fixture
def pc(tmp_path):
    """tgos-mainboard-bus with its paths below tmp_path/pc. Returns a function that runs it."""
    root = tmp_path / "pc"
    for d in ("var/home/a/Applications", "var/home/b", "var/lib", "etc"):
        (root / d).mkdir(parents=True)
    text, n = re.subn(r"(?<=[=( ])(?=/(?:etc|var|dev|usr/bin/openrgb)\b)", str(root), PROGRAM.read_text())
    assert n == 10, n                                                                                         # every path of the program, or the test would touch this PC
    program = root / "program"
    program.write_text(text)
    (tmp_path / "bin").mkdir()
    for name in ("udevadm", "setfacl"):
        (tmp_path / "bin" / name).write_text(f'#!/bin/sh\necho "$*" >>"{root}/{name}"\n[ -e "{root}/{name}-fails" ] && exit 1\nexit 0\n')
        (tmp_path / "bin" / name).chmod(0o755)

    def run(*args):
        for name in ("udevadm", "setfacl"):
            (root / name).unlink(missing_ok=True)
        return subprocess.run(["bash", "-c", 'umask 077; exec bash "$@"', "-", str(program), *args], capture_output=True, text=True, timeout=60,
                              env={"PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}"})
    run.root = root
    run.trigger = lambda: (root / "udevadm").read_text().split() if (root / "udevadm").exists() else []
    run.setfacl = lambda: (root / "setfacl").read_text().split() if (root / "setfacl").exists() else []
    return run


TRIGGER = ["trigger", "--action=change", "--subsystem-match=i2c-dev"]


def test_on_off_and_status(pc):
    assert pc().stdout.startswith("off: only root") and pc("status").returncode == 0 and not pc.trigger()
    r = pc("on")
    assert r.returncode == 0 and "can use the mainboard's bus now" in r.stdout and pc.trigger() == TRIGGER
    assert (pc.root / ALLOWED).read_text().startswith("# Written by `ujust tgos-mainboard-bus on`.\n") and pc("status").stdout.startswith("on: ")
    assert (pc.root / ALLOWED).stat().st_mode & 0o777 == 0o644 and (pc.root / ALLOWED).parent.stat().st_mode & 0o777 == 0o755, "the person at the screen can ask for the status"
    r = pc("off")                                                                                             # a PC without such a bus
    assert r.returncode == 0 and "bus now." in r.stdout and not (pc.root / ALLOWED).exists() and pc("off").returncode == 0 and not pc.setfacl()
    (pc.root / "udevadm-fails").write_text("")
    r = pc("on")
    assert r.returncode == 0 and "restart the PC" in r.stderr
    assert pc("open").returncode == 2


def test_off_takes_the_access_back_at_once_or_says_that_it_does_not(pc):
    """udev gives access and never takes it back."""
    (pc.root / "dev").mkdir()
    nodes = [str(pc.root / "dev" / n) for n in ("i2c-0", "i2c-11")]
    for n in (*nodes, str(pc.root / "dev/input")):
        open(n, "w").close()
    r = pc("off")
    assert r.returncode == 0 and "bus now." in r.stdout and pc.setfacl() == ["-b", *nodes] and pc.trigger() == TRIGGER
    for name in ("udevadm", "setfacl"):
        (pc.root / f"{name}-fails").write_text("")
        r = pc("off")
        assert r.returncode == 0 and r.stdout == "Only root can use the mainboard's bus from the next start on.\n"
        (pc.root / f"{name}-fails").unlink()


@pytest.mark.parametrize("there", [
    "var/home/a/Applications/OpenRGB_1.0rc2_x86_64_0fca93e.AppImage",                                      # Bazzite's `ujust openrgb install`
    "var/home/b/Applications/openrgb.appimage",
    "usr/bin/openrgb",
    "var/lib/flatpak/app/org.openrgb.OpenRGB/current",
    "var/home/b/.local/share/flatpak/app/org.openrgb.OpenRGB/current",
    "var/home/b/.local/share/applications/OpenRGB.desktop",
    "var/home/b/.config/autostart/OpenRGB.desktop",
    "var/home/b/.config/OpenRGB/OpenRGB.json",                                                               # started once, from wherever it is
])
def test_whoever_has_openrgb_keeps_the_bus_at_the_first_start(pc, there):
    (pc.root / there).parent.mkdir(parents=True, exist_ok=True)
    (pc.root / there).write_text("")
    r = pc("first")
    assert (r.returncode, r.stderr) == (0, "") and "because OpenRGB is on this PC" in (pc.root / ALLOWED).read_text() and pc.trigger() == TRIGGER
    assert (pc.root / "var/lib/tgos/mainboard-bus-asked").exists()


@pytest.mark.parametrize("there", ["var/home/a/Applications/Other.AppImage", "var/home/a/Downloads/OpenRGB.AppImage", "var/home/a b/x"])
def test_nobody_else_does(pc, there):
    (pc.root / there).parent.mkdir(parents=True, exist_ok=True)
    (pc.root / there).write_text("")
    r = pc("first")
    assert (r.returncode, r.stderr) == (0, "") and not (pc.root / ALLOWED).exists() and not pc.trigger() and (pc.root / "var/lib/tgos/mainboard-bus-asked").exists()


def test_the_unit_asks_once_and_the_image_starts_it():
    unit = UNIT.read_text()
    assert "ConditionPathExists=!/var/lib/tgos/mainboard-bus-asked\n" in unit and "ExecStart=/usr/libexec/tgos/tgos-mainboard-bus first\n" in unit
    assert f"allowed=/{ALLOWED}\n" in PROGRAM.read_text() and "asked=/var/lib/tgos/mainboard-bus-asked\n" in PROGRAM.read_text() and f'TEST=="/{ALLOWED}", GOTO=' in RULE.read_text()
    assert " tgos-mainboard-bus.service " in re.search(r"^for u in tgos-bootentries.service.*$", (REPO / "image/build/build.sh").read_text(), re.M)[0]


@pytest.mark.skipif(shutil.which("just") is None, reason="just is not installed (pip install rust-just)")
@pytest.mark.parametrize("word, runs", [(None, "status"), ("status", "status"), ("on", "PKEXEC on"), ("off", "PKEXEC off"), ("on; id", None), ("$(id)", None)])
def test_the_recipe(tmp_path, word, runs):
    text = (FILES / "usr/share/ublue-os/just/60-custom.just").read_text()
    recipe = re.search(r'\[group\("hardware"\)\]\ntgos-mainboard-bus ACTION="status":\n(?:    .*\n|\n)+', text)[0]
    program = tmp_path / "program"
    program.write_text('#!/bin/sh\necho "$@"\n')
    program.chmod(0o755)
    (tmp_path / "pkexec").write_text('#!/bin/sh\nshift\necho PKEXEC "$@"\n')
    (tmp_path / "pkexec").chmod(0o755)
    (tmp_path / "t.just").write_text(recipe.replace("/usr/libexec/tgos/tgos-mainboard-bus", str(program)))
    r = subprocess.run(["just", "--justfile", str(tmp_path / "t.just"), "tgos-mainboard-bus", *([word] if word else [])], capture_output=True, text=True, timeout=60,
                       env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "HOME": str(tmp_path)})
    assert (r.returncode, r.stdout) == ((0, runs + "\n") if runs else (2, "usage: ujust tgos-mainboard-bus [on|off]\n"))
