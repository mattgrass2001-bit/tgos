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


def run(name: str, device: dict[str, str], true: set[str] = frozenset()) -> list[str]:
    """What the rules do with this device: programs started and values written, in order. TRUE: the files that are there, and the programs that say yes."""
    done, skip = [], ""
    for line in lines(name):
        if skip:
            skip = "" if ("LABEL", "=", skip) in line else skip
            continue
        for key, how, value in line:
            if how in ("==", "!="):
                there = value in true if key in ("TEST", "PROGRAM") else any(fnmatchcase(device.get(key, ""), x) for x in value.split("|"))
                if there != (how == "=="):
                    break
            elif key == "GOTO":
                skip = value
            elif key != "LABEL":
                done.append(f"{key} {value}")
                device = {**device, key: value} if key.startswith("ATTR") else device
    assert not skip, f"no line has the label {skip}"
    return done


# --- drivers that the base keeps from loading (D-552) ----------------------------------------------------------------------------------------

BROADCOM, MEDIATEK, LOGITECH = "72-tgos-broadcom-wifi.rules", "72-tgos-mediatek-wifi.rules", "72-tgos-logitech-wheels.rules"
KEEPS_WL_AWAY = {"/etc/modprobe.d/default-disable-broadcom-wl.conf"}
BCM4350 = {"ACTION": "add", "SUBSYSTEM": "pci", "ATTR{vendor}": "0x14e4", "ATTR{class}": "0x028000"}
LOADS = ["RUN /usr/sbin/modprobe brcmfmac"]


@pytest.mark.parametrize("change, does", [
    ({}, LOADS), ({"SUBSYSTEM": "sdio", "ATTR{vendor}": "0x02d0", "ATTR{class}": "0x00"}, LOADS), ({"ACTION": "remove"}, []), ({"ACTION": "bind"}, []),
    ({"ATTR{class}": "0x020000"}, []), ({"ATTR{vendor}": "0x8086"}, []), ({"SUBSYSTEM": "usb"}, []), ({"SUBSYSTEM": "sdio", "ATTR{vendor}": "0x024c"}, [])])       # a network card for a cable, an Intel card, ...
def test_a_broadcom_wifi_card_gets_the_kernels_driver(change, does):
    assert run(BROADCOM, BCM4350 | change, KEEPS_WL_AWAY) == does


def test_whoever_chose_broadcoms_own_driver_keeps_it():
    """`ujust configure-broadcom-wl enable` removes the file. Four chips are known to both drivers."""
    assert run(BROADCOM, BCM4350, set()) == []


@pytest.mark.parametrize("vendor, product, does", [
    ("0e8d", "7612", True), ("0b05", "17eb", True), ("0846", "9053", True), ("2357", "0137", True),
    ("045e", "02e6", False), ("045e", "02fe", False), ("0e8d", "7610", False), ("0b05", "7612", False)])       # Microsoft's dongle for Xbox controllers belongs to another driver
def test_a_mediatek_adapter_gets_its_driver_and_the_xbox_dongle_does_not(vendor, product, does):
    adapter = {"ACTION": "add", "SUBSYSTEM": "usb", "ATTR{idVendor}": vendor, "ATTR{idProduct}": product}
    assert run(MEDIATEK, adapter) == (["RUN /usr/sbin/modprobe -a xone_dongle mt76x2u"] if does else [])
    assert run(MEDIATEK, adapter | {"ACTION": "remove"}) == run(MEDIATEK, adapter | {"SUBSYSTEM": "hid"}) == []


OTHER_IS_KEPT_AWAY = "/usr/bin/grep -qsx 'blacklist hid-logitech-new' /etc/modprobe.d/hid-logitech-dd.conf"


@pytest.mark.parametrize("number, does", [("046D:C24F", True), ("046D:C29B", True), ("046D:C218", True), ("046D:CA04", True),
                                          ("046D:C266", False), ("046D:C262", False), ("046D:C52B", False), ("045E:C24F", False)])       # G923, G920, the receiver of most Logitech mice, another maker
def test_an_older_logitech_wheel_gets_the_kernels_driver(number, does):
    wheel = {"ACTION": "add", "SUBSYSTEM": "hid", "KERNEL": f"0003:{number}.0003"}
    assert run(LOGITECH, wheel, {OTHER_IS_KEPT_AWAY}) == (["RUN /usr/sbin/modprobe hid-logitech"] if does else [])
    assert run(LOGITECH, wheel | {"ACTION": "remove"}, {OTHER_IS_KEPT_AWAY}) == []


@pytest.mark.parametrize("true", [set(), {"/sys/module/hid_logitech_new"}, {OTHER_IS_KEPT_AWAY, "/sys/module/hid_logitech_new"}])
def test_whoever_chose_the_other_driver_for_a_wheel_keeps_it(true):
    """The line that keeps it away is gone from the file of /etc, or the driver is loaded."""
    assert run(LOGITECH, {"ACTION": "add", "SUBSYSTEM": "hid", "KERNEL": "0003:046D:C24F.0003"}, true) == []


@pytest.mark.parametrize("line, there", [("blacklist hid-logitech-new", True), ("# blacklist hid-logitech-new", False), ("blacklist hid-logitech", False), (None, False)])
def test_the_question_whether_the_other_driver_is_kept_away(tmp_path, line, there):
    if line:
        (tmp_path / "list").write_text(f"softdep hid-logitech pre: hid-logitech-dd\n{line}\n")
    assert f'PROGRAM=="{OTHER_IS_KEPT_AWAY}"' in (RULES / LOGITECH).read_text()
    program = ["grep", *shlex.split(OTHER_IS_KEPT_AWAY)[1:-1], str(tmp_path / "list")]
    assert (subprocess.run(program, timeout=30).returncode == 0) == there


STANDS_ON = re.search(r"^while read -r list line; do\n.*?^LINES$", BUILD, re.M | re.S)[0]
OF_THE_BASE = {
    "/usr/lib/modprobe.d/broadcom-wl-blacklist.conf": "# modules blacklisted for broadcom-wl\nblacklist ssb\nblacklist bcma\nblacklist b43\nblacklist brcmsmac\nblacklist brcmfmac\n",
    "/etc/modprobe.d/default-disable-broadcom-wl.conf": "blacklist wl\n", "/usr/lib/modprobe.d/xone.conf": "blacklist mt76x2u\n", "/usr/lib/modprobe.d/new-lg4ff.conf": "blacklist hid_logitech",
    "/etc/modprobe.d/hid-logitech-dd.conf": "softdep hid-logitech pre: hid-logitech-dd\nblacklist hid-logitech-new\n",
    "/usr/share/ublue-os/just/50-akmods.just": "      sudo rm -f /etc/modprobe.d/default-disable-broadcom-wl.conf\n"}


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

DISK = {"ACTION": "add", "SUBSYSTEM": "pci", "ATTR{class}": "0x010802", "ATTR{[dmi/id]board_vendor}": "Gigabyte Technology Co., Ltd.", "ATTR{[dmi/id]board_name}": "B550 AORUS ELITE V2",
        "ATTR{../power/wakeup}": "enabled"}


@pytest.mark.parametrize("change, does", [
    ({}, True), ({"ATTR{[dmi/id]board_name}": "A520M K V2"}, True), ({"ATTR{[dmi/id]board_name}": "B550M DS3H"}, True),
    ({"ATTR{[dmi/id]board_name}": "B650 AORUS ELITE AX"}, False), ({"ATTR{[dmi/id]board_name}": "Z890 EAGLE WIFI7"}, False), ({"ATTR{[dmi/id]board_vendor}": "ASUSTeK COMPUTER INC."}, False),
    ({"ATTR{class}": "0x0c0330"}, False), ({"ATTR{class}": "0x020000"}, False), ({"ATTR{../power/wakeup}": "disabled"}, False), ({"ATTR{../power/wakeup}": ""}, False), ({"ACTION": "remove"}, False)])
def test_only_the_port_above_an_nvme_disk_on_such_a_board_loses_its_wake(change, does):
    assert run("72-tgos-disk-wakes-nothing.rules", DISK | change) == (["ATTR{../power/wakeup} disabled"] if does else [])
