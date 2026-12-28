"""Settings that the base leaves off and TGOS turns on (docs/tweaks.md, D-551, D-552). FSR 4 has its own file, test_fsr4_default.py. The base's own udev, modprobe and sudo ran with these files in
evidence/fixes/tweaks-on-by-default."""
import re
import shlex
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = REPO / "image" / "files"
BUILD = (REPO / "image" / "build" / "build.sh").read_text()
RULES = FILES / "usr/lib/udev/rules.d"


@pytest.mark.parametrize("file, mode", [("etc/sudoers.d/enable-pwfeedback", "0644"), ("usr/lib/systemd/user-environment-generators/20-tgos-upscaling", "0755")])
def test_each_file_gets_its_mode(file, mode):
    """0644 for sudo's file, as Bazzite's switch writes it: a PC that had the setting on before has the very same file, and the count of changed settings (K-14) sees none."""
    assert (FILES / file).is_file()
    choice = re.search(r'^  case "\$f" in\n.*?^  esac$', BUILD, re.M | re.S)[0]
    assert subprocess.run(["bash", "-c", f'f=./{file}\n{choice}\necho "$mode"'], capture_output=True, text=True, timeout=30).stdout == mode + "\n"


def test_sudo_shows_that_somebody_types():
    """The name and the text are those of Bazzite's switch `ujust password-feedback`: its "off" takes this very file away, and an update does not bring a file of /etc back that somebody removed."""
    assert (FILES / "etc/sudoers.d/enable-pwfeedback").read_text() == "Defaults pwfeedback\n"
    assert BUILD.index('install -m "$mode"') < BUILD.index("visudo -cf /etc/sudoers")


# --- a small reader of the rules files -----------------------------------------------------------------------------------------------------
# udev itself is not in every place where the tests run. The base's own udev and modprobe read the same files in the evidence, for every number in them.

def lines(name: str) -> list[list[tuple[str, str, str]]]:
    text = [x for x in (RULES / name).read_text().splitlines() if x and not x.startswith("#")]
    found = [re.findall(r'([A-Z]+(?:\{[^}]*(?:\][^}]*)?\})?)(==|!=|\+=|=)"([^"]*)"(?:, |$)', x) for x in text]
    assert [", ".join(f'{k}{o}"{v}"' for k, o, v in x) for x in found] == text, "a part that this reader does not know"
    return found


@pytest.fixture
def pc(tmp_path):
    """A folder with the files of /etc that the rules ask for, as the base has them."""
    for name in ("/etc/modprobe.d/default-disable-broadcom-wl.conf", "/etc/modprobe.d/hid-logitech-dd.conf"):
        put(tmp_path, name, OF_THE_BASE[name])
    return tmp_path


def put(pc: Path, name: str, text: str) -> None:
    (pc / name[1:]).parent.mkdir(parents=True, exist_ok=True)
    (pc / name[1:]).write_text(text)


def says_yes(pc: Path, question: str) -> bool:
    """The program of a rule, run on the folder that stands in for the PC. udev takes a program that ends with 0 for a yes."""
    words = shlex.split(question)
    assert words[0] == "/usr/bin/grep" and not set(question) & set("%$\\"), "udev would put something else there"
    return subprocess.run(["grep", *(f"{pc}{x}" if x.startswith(("/etc/", "/usr/")) else x for x in words[1:])], timeout=30).returncode == 0


def run(name: str, device: dict[str, str], pc: Path) -> list[str]:
    """What the rules do with this device: programs started and values written, in order."""
    done, skip = [], ""
    for line in lines(name):
        if skip:
            skip = "" if ("LABEL", "=", skip) in line else skip
            continue
        for key, how, value in line:
            if how in ("==", "!="):
                there = (says_yes(pc, value) if key == "PROGRAM" else (pc / value[1:]).exists() if key == "TEST" else any(fnmatchcase(device.get(key, ""), x) for x in value.split("|")))
                if there != (how == "=="):
                    break
            elif key == "GOTO":
                skip = value
            elif key != "LABEL":
                assert how == ("+=" if key == "RUN" else "="), "RUN= would throw away what other rules start for the device"
                done.append(f"{key} {value}")
                device = {**device, key: value} if key.startswith("ATTR") else device
    assert not skip, f"no line has the label {skip}"
    return done


# --- drivers that the base keeps from loading (D-552) ----------------------------------------------------------------------------------------

BROADCOM, MEDIATEK, LOGITECH = "72-tgos-broadcom-wifi.rules", "72-tgos-mediatek-wifi.rules", "72-tgos-logitech-wheels.rules"
OF_THE_BASE = {
    "/usr/lib/modprobe.d/broadcom-wl-blacklist.conf": "# modules blacklisted for broadcom-wl\nblacklist ssb\nblacklist bcma\nblacklist b43\nblacklist brcmsmac\nblacklist brcmfmac\n",
    "/etc/modprobe.d/default-disable-broadcom-wl.conf": "blacklist wl\n", "/usr/lib/modprobe.d/xone.conf": "blacklist mt76x2u\n", "/usr/lib/modprobe.d/new-lg4ff.conf": "blacklist hid_logitech",
    "/etc/modprobe.d/hid-logitech-dd.conf": "softdep hid-logitech pre: hid-logitech-dd\n# hid-logitech-new is a fork\nblacklist hid-logitech-new\n",
    "/usr/share/ublue-os/just/50-akmods.just": "      sudo rm -f /etc/modprobe.d/default-disable-broadcom-wl.conf\n"}
BCM4350 = {"ACTION": "add", "SUBSYSTEM": "pci", "ATTR{vendor}": "0x14e4", "ATTR{class}": "0x028000"}
MT7612U = {"ACTION": "add", "SUBSYSTEM": "usb", "ATTR{idVendor}": "0e8d", "ATTR{idProduct}": "7612"}
G29 = {"ACTION": "add", "SUBSYSTEM": "hid", "KERNEL": "0003:046D:C24F.0003"}
LOADS = {BROADCOM: ["RUN /usr/sbin/modprobe brcmfmac"], MEDIATEK: ["RUN /usr/sbin/modprobe -a xone_dongle mt76x2u"], LOGITECH: ["RUN /usr/sbin/modprobe hid-logitech"]}


@pytest.mark.parametrize("change, does", [
    ({}, True), ({"SUBSYSTEM": "sdio", "ATTR{vendor}": "0x02d0", "ATTR{class}": "0x00"}, True), ({"ACTION": "remove"}, False), ({"ACTION": "bind"}, False),
    ({"ATTR{class}": "0x020000"}, False), ({"ATTR{vendor}": "0x8086"}, False), ({"SUBSYSTEM": "usb"}, False), ({"SUBSYSTEM": "sdio", "ATTR{vendor}": "0x024c"}, False)])       # a network card for a cable, an Intel card
def test_a_broadcom_wifi_card_gets_the_kernels_driver(pc, change, does):
    assert run(BROADCOM, BCM4350 | change, pc) == (LOADS[BROADCOM] if does else [])


# Every number that the driver of Linux 7.3.9 knows and no other driver does (the evidence reads them from the kernel in the image).
ADAPTERS = "0471:7600 056e:400a 057c:8503 0846:9014 0846:9053 0b05:17eb 0b05:180b 0b05:1833 0e8d:7612 0e8d:7632 2357:0137 2c4e:0103".split()
WHEELS = "C101 C20A C20E C211 C215 C216 C218 C219 C24F C283 C286 C287 C293 C294 C295 C298 C299 C29A C29B C29C C30A C50C C512 C623 C626 C704 CA03 CA04".split()


def test_every_mediatek_adapter_gets_its_driver_and_no_other_device(pc):
    """045e:02e6 and 045e:02fe are Microsoft's dongle for Xbox controllers, which belongs to another driver, as 0e8d:7610 does."""
    asked = {*ADAPTERS, "045e:02e6", "045e:02fe", "0e8d:7610", "0b05:7612"}
    assert [x for x in sorted(asked) if run(MEDIATEK, MT7612U | dict(zip(("ATTR{idVendor}", "ATTR{idProduct}"), x.split(":"))), pc) == LOADS[MEDIATEK]] == sorted(ADAPTERS)
    named = [(v, p) for line in lines(MEDIATEK) for (a, _, v), (b, _, ps) in zip(line, line[1:]) if a == "ATTR{idVendor}" for p in ps.split("|")]
    assert sorted(":".join(x) for x in named) == sorted(ADAPTERS)
    assert run(MEDIATEK, MT7612U | {"ACTION": "remove"}, pc) == run(MEDIATEK, MT7612U | {"SUBSYSTEM": "hid"}, pc) == []


def test_every_older_logitech_wheel_gets_the_kernels_driver_and_no_other_device(pc):
    """C262 is the G920, C266 and C267 the G923, C52B the receiver of most Logitech mice; 045E is another maker. The kernel writes the numbers in capitals."""
    asked = {*(f"0003:046D:{x}.0003" for x in (*WHEELS, "C262", "C266", "C267", "C268", "C52B")), "0003:045E:C24F.0003", "0005:046D:C24F.0003"}
    assert [x for x in sorted(asked) if run(LOGITECH, G29 | {"KERNEL": x}, pc) == LOADS[LOGITECH]] == [f"0003:046D:{x}.0003" for x in WHEELS]
    assert sorted(re.findall(r"0003:046D:(\w+)\.\*", " ".join(v for line in lines(LOGITECH) for k, _, v in line if k == "KERNEL"))) == WHEELS
    assert run(LOGITECH, G29 | {"ACTION": "remove"}, pc) == []


@pytest.mark.parametrize("name, device, file, text", [
    (BROADCOM, BCM4350, "/etc/modprobe.d/default-disable-broadcom-wl.conf", "# blacklist wl\n"), (BROADCOM, BCM4350, "/etc/modprobe.d/mine.conf", "options x y=1\n  blacklist \tbrcmfmac \n"),
    (MEDIATEK, MT7612U, "/etc/modprobe.d/mine.conf", "blacklist mt76x2u\n"),
    (LOGITECH, G29, "/etc/modprobe.d/mine.conf", "blacklist hid_logitech\n"), (LOGITECH, G29, "/etc/modprobe.d/mine.conf", "blacklist hid-logitech\n"),
    (LOGITECH, G29, "/etc/modprobe.d/hid-logitech-dd.conf", "# blacklist hid-logitech-new\n"), (LOGITECH, G29, "/sys/module/hid_logitech_new/version", "1\n"),
    (LOGITECH, G29, "/etc/systemd/system/wheel.service", "[Service]\nExecStart=/usr/sbin/modprobe hid-logitech-new\n"), (LOGITECH, G29, "/etc/udev/rules.d/90-wheel.rules", 'RUN+="/usr/sbin/modprobe hid_logitech_new"\n')])
def test_what_somebody_chose_about_a_driver_counts(pc, name, device, file, text):
    assert run(name, device, pc) == LOADS[name]
    put(pc, file, text)
    assert run(name, device, pc) == []


def test_broadcoms_own_driver_chosen_with_the_base_s_switch(pc):
    """`ujust configure-broadcom-wl enable` removes the file, and `disable` writes it again and lets the kernel's older drivers load with a link to /dev/null."""
    (pc / "etc/modprobe.d/default-disable-broadcom-wl.conf").unlink()
    assert run(BROADCOM, BCM4350, pc) == []
    (pc / "etc/modprobe.d/broadcom-wl-blacklist.conf").symlink_to("/dev/null")
    put(pc, "/etc/modprobe.d/default-disable-broadcom-wl.conf", "blacklist wl\n")
    assert run(BROADCOM, BCM4350, pc) == LOADS[BROADCOM]


@pytest.mark.parametrize("file, text", [
    ("/etc/modprobe.d/mine.conf", "# blacklist brcmfmac\n# blacklist mt76x2u\n# blacklist hid-logitech\nblacklist hid-logitech-hidpp\nblacklist brcmfmac_wcc\n"),
    ("/etc/modprobe.d/mine.conf.bak", "blacklist brcmfmac\nblacklist mt76x2u\nblacklist hid-logitech\n"), ("/etc/systemd/system/mine.service", "ExecStart=/usr/sbin/modprobe hid-logitech-hidpp\n")])
def test_other_settings_change_nothing(pc, file, text):
    put(pc, file, text)
    assert [run(BROADCOM, BCM4350, pc), run(MEDIATEK, MT7612U, pc), run(LOGITECH, G29, pc)] == [*LOADS.values()]


STANDS_ON = re.search(r"^while read -r list line; do\n.*?^LINES$", BUILD, re.M | re.S)[0]


@pytest.mark.parametrize("change", [{}, *({name: text} for name in OF_THE_BASE for text in ("something else\n", None))])
def test_the_build_stops_when_the_base_no_longer_keeps_such_a_driver_away(tmp_path, change):
    for name, text in (OF_THE_BASE | change).items():
        if text is not None:
            (tmp_path / name[1:]).parent.mkdir(parents=True, exist_ok=True)
            (tmp_path / name[1:]).write_text(text)
    done = subprocess.run(["bash", "-euo", "pipefail", "-c", re.sub(r"^/", f"{tmp_path}/", STANDS_ON, flags=re.M) + "\necho goes on"], capture_output=True, text=True, timeout=30)
    if change:
        assert done.returncode == 1 and next(iter(change)) in done.stdout and "goes on" not in done.stdout
    else:
        assert (done.returncode, done.stdout, done.stderr) == (0, "goes on\n", "")


# --- the port that wakes a PC with a Gigabyte board (D-552) -------------------------------------------------------------------------------

WAKE = "72-tgos-disk-wakes-nothing.rules"
DISK = {"ACTION": "add", "SUBSYSTEM": "pci", "ATTR{class}": "0x010802", "ATTR{[dmi/id]board_vendor}": "Gigabyte Technology Co., Ltd.", "ATTR{[dmi/id]board_name}": "B550 AORUS ELITE V2",
        "ATTR{../power/wakeup}": "enabled"}


@pytest.mark.parametrize("change, does", [
    ({}, True), ({"ATTR{[dmi/id]board_name}": "A520M K V2"}, True), ({"ATTR{[dmi/id]board_name}": "B550M DS3H"}, True),
    ({"ATTR{[dmi/id]board_name}": "B650 AORUS ELITE AX"}, False), ({"ATTR{[dmi/id]board_name}": "B560M DS3H"}, False), ({"ATTR{[dmi/id]board_name}": "A620M GAMING X"}, False),
    ({"ATTR{[dmi/id]board_name}": "Z890 EAGLE WIFI7"}, False), ({"ATTR{[dmi/id]board_vendor}": "ASUSTeK COMPUTER INC."}, False), ({"ATTR{class}": "0x010601"}, False), ({"SUBSYSTEM": "nvme"}, False),
    ({"ATTR{class}": "0x0c0330"}, False), ({"ATTR{class}": "0x020000"}, False), ({"ATTR{../power/wakeup}": "disabled"}, False), ({"ATTR{../power/wakeup}": ""}, False), ({"ACTION": "remove"}, False)])
def test_only_the_port_above_an_nvme_disk_on_such_a_board_loses_its_wake(pc, change, does):
    assert run(WAKE, DISK | change, pc) == (["ATTR{../power/wakeup} disabled"] if does else [])


@pytest.mark.parametrize("file", ["/etc/systemd/system/wakeup-disable_GPP0.service", "/etc/tmpfiles.d/no-wake.conf", "/etc/rc.d/rc.local", "/usr/local/bin/no-wake"])
def test_a_repair_of_ones_own_goes_on_working(pc, file):
    """/proc/acpi/wakeup turns the switch around at each write. After this rule, a unit like the one in the Arch wiki would let the port wake the PC again."""
    put(pc, file, "echo GPP0 > /proc/acpi/wakeup\n")
    assert run(WAKE, DISK, pc) == []


@pytest.mark.parametrize("name, device, does", [(WAKE, DISK, ["ATTR{../power/wakeup} disabled"]), (LOGITECH, G29, LOADS[LOGITECH])])
def test_a_copy_of_the_rule_in_etc_that_somebody_changed_does_not_find_itself(pc, name, device, does):
    put(pc, f"/etc/udev/rules.d/{name}", (RULES / name).read_text())
    assert run(name, device, pc) == does


def test_the_build_looks_at_the_programs_of_the_sign_in_and_at_the_changed_recipe():
    """A generator that cannot be started, or a recipe that `just` cannot read, stops the build."""
    after = BUILD[BUILD.index("(D-550)."):]
    assert "for g in 20-tgos-upscaling 30-systemd-environment-d-generator; do [[ -x /usr/lib/systemd/user-environment-generators/$g ]]; done" in after
    assert after.index("image/build/fsr4-default.py") < after.index("just --justfile /usr/share/ublue-os/just/99-bazzite-fsr4.just --show global-fsr4")
