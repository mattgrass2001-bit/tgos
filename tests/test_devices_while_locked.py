"""New devices wait while the PC is locked, except keyboards, mice and hubs (KI-320, D-273; KI-321, D-274). The kernel is a stand-in here (class Kernel, after drivers/usb/core and drivers/base/bus.c of Linux 7.3.9);
the VM case `a-usb-device-waits-until-the-pc-is-unlocked` and evidence/fixes/usb-while-locked/small-vm have the real one."""
import importlib.machinery
import importlib.util
import json
import os
import random
import re
import shutil
import socket
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROGRAM = REPO / "image/files/usr/libexec/tgos/tgos-devices-while-locked"
UNIT = (REPO / "image/files/usr/lib/systemd/system/tgos-devices-while-locked.service").read_text()
loader = importlib.machinery.SourceFileLoader("devices_while_locked", str(PROGRAM))
uw = importlib.util.module_from_spec(importlib.util.spec_from_loader("devices_while_locked", loader))
loader.exec_module(uw)
WHICH = uw.which
DISK, KEYS, SOUND, HUB, RADIO, PHONE = ("08",), ("03",), ("01", "01", "01"), ("09",), ("e0", "e0"), ("ff",)
BY_KIND = {"08": "usb-storage", "03": "usbhid", "01": "snd-usb-audio", "09": "hub", "e0": "btusb"}


class Killed(BaseException):
    """The program ends in this moment."""


class Kernel:
    """/sys/bus/usb with what the kernel does when a device comes and when somebody writes there."""

    def __init__(self, root: Path):
        self.root, self.number, self.log, self.by_numbers, self.refuses, self.special, self.had = root, 1, [], {}, set(), {}, set()
        self.phones, self.heard, self.broken = {}, set(), set()
        self.hid, self.plain = root.parent / "hid", root.parent / "ignore_special_drivers"
        self.plain.write_text("0\n")
        for d in (root / "devices", root / "drivers", self.hid / "devices", self.hid / "drivers/hid-generic", self.hid / "drivers/special"):
            d.mkdir(parents=True)
        for name in (*BY_KIND.values(), "usb", "usbfs", "evil"):
            (root / "drivers" / name).mkdir()
            (root / "drivers" / name / "bind").touch()
        (root / "drivers_autoprobe").write_text("1\n")
        (root / "drivers_probe").touch()
        self.controller("usb1")

    def controller(self, name: str):
        self.plug(name, HUB, product="xHCI Host Controller", interface=f"{name[3:]}-0:1.0", default="1")

    def phone(self, name: str):
        """An iPhone. Bazzite's rule for it (39-usbmuxd.rules) sets it to no configuration whenever udev says that it came, and usbmuxd, which hears of it through libusb, then chooses one and takes it."""
        self.phones[name] = PHONE
        self.plug(name, (), ids=("05ac", "12a8"))
        self.says(name, "add")

    def says(self, name: str, word: str):
        """udev passes on what is written to a device's "uevent"."""
        if (kinds := self.phones.get(name)) is None:
            return
        me = name, self.get(f"devices/{name}/devnum")
        if word == "remove":
            self.heard.discard(me)
            return
        for i in (self.root / "devices").glob(name + ":*"):
            self.empty(i)
        if me not in self.heard:                                                  # libusb passes over a device that it knows
            self.heard.add(me)
            self.parts(name, kinds)
            i = self.root / "devices" / f"{name}:1.0"
            if self.get(f"devices/{i.name}/authorized") == "1":
                (i / "driver").symlink_to(self.root / "drivers/usbfs")

    def plug(self, name: str, kinds, says=b"", product="Thing", interface=None, default=None, ids=("1234", "0001"), serial="S"):
        d = self.root / "devices" / name
        d.mkdir()
        self.number += 1
        self.numbered(d)
        for f, text in {"devnum": self.number, "product": product, "idVendor": ids[0], "idProduct": ids[1], "serial": serial, "authorized": 1}.items():
            (d / f).write_text(f"{text}\n")
        (d / "descriptors").write_bytes(says or repr((kinds, ids)).encode())
        (d / "uevent").touch()
        if default:
            (d / "interface_authorized_default").write_text(default + "\n")
        if self.get("drivers_autoprobe") != "1":
            self.unset = {**self.unset, name: (kinds, interface)}
            return                                                                # the device itself gets no driver, so nobody sets it up
        (d / "driver").symlink_to(self.root / "drivers/usb")
        self.parts(name, kinds, interface)

    unset = {}

    def numbered(self, folder: Path):
        """The kernel never gives a folder's number in /sys to another one (kernfs), and a disk does."""
        self.number += 1
        (folder / "number").write_text(str(self.number))

    def parts(self, name: str, kinds, interface=None):
        bus = next(p for p in (self.root / "devices").glob("usb*") if p.name[3:] == (name[3:] if name.startswith("usb") else name.partition("-")[0]))
        for n, kind in enumerate(kinds):
            i = self.root / "devices" / (interface or f"{name}:1.{n}")
            i.mkdir()
            self.numbered(i)
            (i / "bInterfaceClass").write_text(kind + "\n")
            (i / "uevent").touch()
            (i / "authorized").write_text(self.get(f"devices/{bus.name}/interface_authorized_default") + "\n")
        for i in sorted((self.root / "devices").glob(interface or f"{name}:*")):
            self.probe(i)

    def pull(self, name: str):
        for d in (self.root / "devices").iterdir():
            if d.name == name or d.name.startswith((name + ":", name + ".")):
                self.empty(d)

    def empty(self, d: Path):
        self.no_hid(d)
        for f in d.iterdir():
            f.unlink()
        d.rmdir()

    def get(self, path: str) -> str:
        return (self.root / path).read_text(errors="replace").strip()

    def probe(self, i: Path, only: str = ""):
        if i.name in self.unset and i.exists() and not (i / "driver").is_symlink():
            (i / "driver").symlink_to(self.root / "drivers/usb")
            self.parts(i.name, *self.unset[i.name])
        if ":" not in i.name or (i / "driver").is_symlink() or self.get(f"devices/{i.name}/authorized") != "1":
            return
        kind, device = self.get(f"devices/{i.name}/bInterfaceClass"), i.name.partition(":")[0]
        numbers = self.get(f"devices/{device}/idVendor") if (self.root / "devices" / device).exists() else ""
        if kind not in BY_KIND:                                                   # no driver of the kernel is for it
            return
        name = self.by_numbers.get(numbers, BY_KIND[kind]) if not only else only
        if name == "btusb":                                                       # wants both parts, asks for the second one itself, and gives up without it (usb_driver_claim_interface)
            other = i.with_name(i.name[:-1] + "1")
            if i == other or not other.exists() or self.get(f"devices/{other.name}/authorized") != "1":
                return
            (other / "driver").symlink_to(self.root / "drivers/btusb")
        if name not in self.refuses and (not only or BY_KIND[kind] == only):
            (i / "driver").symlink_to(self.root / "drivers" / name)
            self.had.add((i.name, name))
            if name == "usbhid":
                self.new_hid(i, numbers)

    def new_hid(self, parent: Path, numbers: str) -> Path:
        self.number += 1
        h = parent / f"0003:{numbers}:0001.{self.number:04X}"
        h.mkdir()
        self.numbered(h)
        (h / "numbers").write_text(numbers)
        (self.hid / "devices" / h.name).symlink_to(h)
        self.probe_hid(h)
        return h

    def probe_hid(self, h: Path):
        (h / "driver").symlink_to(self.hid / "drivers" / ("special" if self.special.get((h / "numbers").read_text()) and self.plain.read_text().strip() == "0" else "hid-generic"))

    def no_hid(self, i: Path):
        for h in [h for h in (self.hid / "devices").iterdir() if h.resolve().parent == i]:
            real = h.resolve()
            h.unlink()
            for f in real.iterdir():
                f.unlink()
            real.rmdir()

    def hids(self) -> dict:
        return {h.resolve().parent.name: (h / "driver").readlink().name for h in sorted((self.hid / "devices").iterdir())}

    def write(self, path: Path, value: str) -> bool:
        if path.parent.name in uw.Bus.SAYS:                                       # this PC has none of these
            return False
        where = str(path.relative_to(self.root if path.is_relative_to(self.root) else self.root.parent))
        self.log.append((where, value))
        if where.endswith("/uevent"):
            assert value == "add" or value == "remove" and ":" not in where, where
            self.says(where.split("/")[1], value)
            return True
        if where == "ignore_special_drivers":
            path.write_text(value)
            return True
        if where in ("hid/drivers/hid-generic/unbind", "hid/drivers/special/unbind"):
            if uw.driver(h := self.hid / "devices" / value) != path.parent.name:
                return False                                                      # ENODEV
            (h / "driver").unlink()
            return True
        if where in ("hid/drivers/hid-generic/bind", "hid/drivers/special/bind"):
            h = self.hid / "devices" / value / "driver"
            if "special" in where and self.plain.read_text().strip() == "1" or h.is_symlink() or value in self.broken:
                return False                                                      # ENODEV, EBUSY; EINVAL when nobody can read what the device says of itself
            h.symlink_to(path.parent)
            return True
        if where == "hid/drivers_probe":
            self.probe_hid(self.hid / "devices" / value)
            return True
        if where == "drivers/usbhid/unbind" and not (self.root / "devices" / value / "driver").is_symlink():
            return False
        if where == "drivers/usbhid/unbind":
            self.no_hid(self.root / "devices" / value)
            (self.root / "devices" / value / "driver").unlink()
            return True
        if where == "drivers_probe":
            self.probe(self.root / "devices" / value)
        elif where.endswith("/bind"):
            before = (self.root / "devices" / value / "driver").is_symlink()
            self.probe(self.root / "devices" / value, where.split("/")[1])
            return not before and (self.root / "devices" / value / "driver").is_symlink()
        elif not path.exists():
            return False
        else:
            path.write_text(value + "\n")
            if where == "drivers_autoprobe" and value == "1" and self.loading:
                for i in sorted((self.root / "devices").glob("*:*")):
                    self.probe(i)
            if where.endswith("/authorized") and value == "0":
                self.no_hid(path.parent)
                (path.parent / "driver").unlink(missing_ok=True)
            elif where.endswith("/authorized") and self.get("drivers_autoprobe") == "1":
                self.probe(path.parent) if self.loading else None                 # a driver that is being loaded in this moment asks for everything that is free
        return True

    loading = True

    def drivers(self) -> dict:
        return {i.name: (i / "driver").readlink().name if (i / "driver").is_symlink() else "" for i in sorted((self.root / "devices").iterdir()) if ":" in i.name and "-0:" not in i.name}


@pytest.fixture(autouse=True)
def no_readers(tmp_path, monkeypatch):
    """Never the real switches of the computer that runs the tests. Without these files it is a kernel that has no such switches, and a PC without a card reader."""
    for name, path in {"MEDIA": "events_dfl_poll_msecs", "DISKS": "block", "DISCS": "udev"}.items():
        monkeypatch.setattr(uw, name, tmp_path / path)


@pytest.fixture
def pc(tmp_path, monkeypatch):
    k = Kernel(tmp_path / "usb")
    monkeypatch.setattr(uw, "BUSES", tmp_path)
    monkeypatch.setattr(uw, "USB", tmp_path / "usb")
    monkeypatch.setattr(uw, "HID", tmp_path / "hid")
    monkeypatch.setattr(uw, "PLAIN", tmp_path / "ignore_special_drivers")
    monkeypatch.setattr(uw, "STATE", tmp_path / "run/state")
    monkeypatch.setattr(uw, "KEYBOARDS", tmp_path / "run/keyboards")
    monkeypatch.setattr(uw, "write", k.write)
    monkeypatch.setattr(uw, "which", lambda one: (one.name, int(uw.read(one / "number") or 0)))
    monkeypatch.setattr(uw.time, "sleep", lambda seconds: None)
    k.door = uw.Door()
    close = k.door.close

    def close_with_a_look():
        """As the program does it while the screen is open: it looks at every news of USB."""
        k.door.remember()
        close()
    k.close_at_once, k.door.close = close, close_with_a_look
    return k


def held(pc) -> list:
    return [name for name, _ in json.loads(uw.STATE.read_text())["held"]]


def test_with_the_screen_open_everything_works_and_nothing_is_asked(pc):
    pc.plug("1-1", DISK)
    pc.plug("1-2", SOUND)
    assert set(pc.drivers().values()) == {"usb-storage", "snd-usb-audio"} and pc.log == []


def test_what_is_there_goes_on_and_what_comes_waits(pc, capsys):
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.plug("1-2", SOUND)
    pc.plug("1-3", DISK)
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-2:1.1": "", "1-2:1.2": "", "1-3:1.0": ""}
    pc.door.look()
    pc.door.look()
    assert not any([d for i, d in pc.drivers().items() if i[:3] in ("1-2", "1-3")]) and held(pc) == ["1-2:1.0", "1-2:1.1", "1-2:1.2", "1-3:1.0"]
    assert capsys.readouterr().out.count("1-3:1.0 (kind 08, 1234:0001) waits until the PC is unlocked") == 1
    pc.log.clear()
    pc.door.open()
    assert "" not in pc.drivers().values() and held(pc) == [] and pc.get("devices/usb1/interface_authorized_default") == "1"
    asked = [w for w in pc.log if w[0] == "drivers_probe" or w[0].endswith(":1.2/authorized")]
    assert asked[0][0] == "devices/1-2:1.2/authorized"                            # every part is let in before the first driver is asked
    pc.plug("1-4", DISK)
    assert pc.drivers()["1-4:1.0"] == "usb-storage"


@pytest.mark.parametrize("kinds, name", [(KEYS, "usbhid"), (HUB, "hub"), (("03", "03"), "usbhid")])
def test_keyboards_and_hubs_work_at_once(pc, kinds, name):
    pc.door.close()
    pc.plug("1-1", kinds)
    pc.door.look()
    assert set(pc.drivers().values()) == {name} and held(pc) == [] and pc.get("drivers_autoprobe") == "1"
    assert pc.plain.read_text().strip() == ("1" if name == "usbhid" else "0") and len(pc.door.plain) == (len(kinds) if name == "usbhid" else 0)


def test_a_new_keyboard_has_the_plain_driver_until_the_pc_is_unlocked(pc):
    pc.special = {"1234": True, "5555": True, "7777": True}
    pc.plug("1-1", KEYS, says=b"keyboard of the house")
    pc.door.close()
    assert pc.hids() == {"1-1:1.0": "special"} and pc.plain.read_text().strip() == "0"
    pc.plug("1-2", KEYS, ids=("5555", "0001"))
    pc.plug("1-3", KEYS, ids=("9999", "0001"))
    pc.door.look()
    assert pc.hids() == {"1-1:1.0": "special", "1-2:1.0": "hid-generic", "1-3:1.0": "hid-generic"} and pc.plain.read_text().strip() == "1"
    pc.pull("1-1")
    pc.plug("1-1", KEYS, says=b"keyboard of the house")                           # was there before. The kernel's switch is for all, so it has to do without its own driver until then too
    pc.door.look()
    pc.plug("1-4", KEYS, ids=("7777", "0001"))
    pc.door.look()
    radio = pc.new_hid(pc.root / "devices/usb1", "5555")                          # a keyboard over Bluetooth: the kernel's switch is for all of them
    assert pc.hids() == {"1-1:1.0": "hid-generic", "1-2:1.0": "hid-generic", "1-3:1.0": "hid-generic", "1-4:1.0": "hid-generic", "usb1": "hid-generic"}
    assert [name for name, _ in json.loads(uw.STATE.read_text())["plain"]] == ["1-1:1.0", "1-2:1.0", "1-3:1.0", "1-4:1.0"] and [v for w, v in pc.log if w == "ignore_special_drivers"] == ["1"]
    pc.door.open()
    assert pc.hids() == {"1-1:1.0": "special", "1-2:1.0": "special", "1-3:1.0": "hid-generic", "1-4:1.0": "special", "usb1": "special"} and (pc.hid / "devices" / radio.name).exists()
    assert pc.plain.read_text().strip() == "0" and json.loads(uw.STATE.read_text())["before"] is None and held(pc) == []
    pc.door.close()                                                               # known now
    pc.pull("1-2")
    pc.plug("1-2", KEYS, ids=("5555", "0001"))
    pc.door.look()
    assert pc.hids()["1-2:1.0"] == "special" and pc.plain.read_text().strip() == "0"
    pc.door.open()
    assert [w for w in pc.log if w[0] == "drivers/usbhid/unbind"][3:] == [("drivers/usbhid/unbind", "1-4:1.0")]      # at this unlocking no keyboard started again


def parts_for_hid(pc, port: str) -> list:
    return sorted(h for i in (pc.root / "devices").glob(f"{port}:*") for h in i.glob("0003:*"))


def openrazer(pc, port: str) -> None:
    """What the base's /usr/lib/udev/razer_mount does with each new HID device of a Razer keyboard or mouse: it takes it away from the plain driver and gives it to its own one, which the kernel refuses while its switch is on."""
    for h in parts_for_hid(pc, port):
        if uw.driver(h) == "hid-generic":
            pc.write(pc.hid / "drivers/hid-generic/unbind", h.name)
            pc.write(pc.hid / "drivers/special/bind", h.name)


def hid_drivers(pc) -> dict:
    return {h.resolve().parent.name: uw.driver(h) for h in (pc.hid / "devices").iterdir()}


def test_a_keyboard_that_a_rule_takes_away_from_the_plain_driver_gets_it_back(pc, capsys):
    """KI-551: without that nobody could type at the lock screen with a new Razer keyboard."""
    pc.special = {"1532": True}
    pc.plug("1-1", KEYS, ids=("1532", "0001"), says=b"of the house")
    pc.plug("1-2", KEYS)
    pc.write(pc.hid / "drivers/hid-generic/unbind", parts_for_hid(pc, "1-2")[0].name)      # the administrator's wish
    pc.door.close()
    pc.plug("1-3", KEYS * 3, ids=("1532", "0001"))                                # as real ones: keys, more keys, a mouse
    pc.door.look()
    capsys.readouterr()
    openrazer(pc, "1-3")
    assert {uw.driver(h) for h in parts_for_hid(pc, "1-3")} == {""} and len(parts_for_hid(pc, "1-3")) == 3
    pc.door.look()                                                                # the kernel's news of it wakes the program
    assert capsys.readouterr().out.splitlines() == [f"{h.name} had lost its driver, and has the plain one again" for h in parts_for_hid(pc, "1-3")]
    pc.pull("1-1")
    pc.plug("1-1", KEYS, ids=("1532", "0001"), says=b"of the house")
    pc.door.look()
    openrazer(pc, "1-1")
    pc.door.look()
    assert hid_drivers(pc) == {"1-1:1.0": "hid-generic", "1-2:1.0": "", "1-3:1.0": "hid-generic", "1-3:1.1": "hid-generic", "1-3:1.2": "hid-generic"}
    pc.door.open()
    assert hid_drivers(pc) == {"1-1:1.0": "special", "1-2:1.0": "", "1-3:1.0": "special", "1-3:1.1": "special", "1-3:1.2": "special"}


def test_a_rule_and_the_program_do_not_take_turns_without_end(pc, capsys):
    """A rule that takes a keyboard away each time that it gets a driver, and a keyboard that no driver can read: the kernel says an error for each try."""
    pc.door.close()
    pc.plug("1-1", KEYS)
    pc.plug("1-2", KEYS)
    pc.door.look()
    taken, broken = (parts_for_hid(pc, port)[0].name for port in ("1-1", "1-2"))
    pc.broken.add(broken)
    pc.write(pc.hid / "drivers/hid-generic/unbind", broken)
    for n in range(12):
        if uw.driver(pc.hid / "devices" / taken):
            pc.write(pc.hid / "drivers/hid-generic/unbind", taken)
        pc.door.look()
        assert uw.driver(pc.hid / "devices" / taken) == ("hid-generic" if n < uw.AGAIN else ""), n
    tries = [name for w, name in pc.log if w == "hid/drivers/hid-generic/bind"]
    assert tries.count(taken) == tries.count(broken) == uw.AGAIN and 3 <= uw.AGAIN <= 10
    said = capsys.readouterr().out
    assert said.count(f"{taken} had lost its driver") == uw.AGAIN and broken not in said                    # it says what it did, not what it tried


def test_the_limit_holds_at_each_locking(pc):
    """A keyboard that was there before does not start again at the unlocking, so it is the same one at the next locking."""
    pc.plug("1-1", KEYS, says=b"of the house")
    keyboard = parts_for_hid(pc, "1-1")[0]
    for lock in range(3):
        pc.write(pc.hid / "drivers/hid-generic/bind", keyboard.name)
        pc.log.clear()
        pc.door.close()
        pc.plug(f"1-{lock + 2}", KEYS)                                            # a new one: from now on the plain driver alone
        for _ in range(12):
            if uw.driver(keyboard):
                pc.write(pc.hid / "drivers/hid-generic/unbind", keyboard.name)
            pc.door.look()
        assert pc.log.count(("hid/drivers/hid-generic/bind", keyboard.name)) == uw.AGAIN and not uw.driver(keyboard), lock
        pc.door.open()
        assert uw.driver(keyboard) == "hid-generic", lock


@pytest.mark.parametrize("parts", [1, 2], ids=["a keyboard that somebody has silenced", "a tablet whose driver leaves a part alone"])
def test_what_came_back_without_a_driver_stays_without_one(pc, parts):
    """The PC is locked, a known device leaves and comes back, and a rule or its own driver leaves it, or a part of it, without a driver again. Then somebody plugs in a new keyboard."""
    silence = lambda: pc.write(pc.hid / "drivers/hid-generic/unbind", parts_for_hid(pc, "1-1")[-1].name)
    pc.plug("1-1", KEYS * parts, says=b"of the house")
    silence()
    pc.door.remember()
    pc.door.close()
    pc.pull("1-1")
    pc.plug("1-1", KEYS * parts, says=b"of the house")
    pc.door.look()
    silence()
    pc.door.look()
    pc.plug("1-2", KEYS)
    wanted = {f"1-1:1.{n}": "hid-generic" for n in range(parts - 1)} | {f"1-1:1.{parts - 1}": "", "1-2:1.0": "hid-generic"}
    for _ in range(3):
        pc.door.look()
        assert hid_drivers(pc) == wanted
    pc.door.open()
    assert hid_drivers(pc) == wanted


def test_a_keyboard_that_was_there_before_gets_its_own_driver_back_at_the_unlocking(pc):
    pc.special = {"1532": True}
    pc.plug("1-1", KEYS, ids=("1532", "0001"), says=b"of the house")
    pc.door.close()
    pc.plug("1-2", KEYS)
    pc.door.look()
    pc.write(pc.hid / "drivers/special/unbind", parts_for_hid(pc, "1-1")[0].name)
    pc.door.look()
    assert hid_drivers(pc) == {"1-1:1.0": "hid-generic", "1-2:1.0": "hid-generic"}
    pc.door.open()
    assert hid_drivers(pc) == {"1-1:1.0": "special", "1-2:1.0": "hid-generic"}


def test_a_keyboard_between_two_drivers_is_not_taken_for_one_that_somebody_has_silenced(pc):
    """A rule takes it away in the moment in which another one comes: at the look before it had a driver."""
    pc.plug("1-1", KEYS, says=b"of the house")
    pc.door.close()
    pc.door.look()
    pc.write(pc.hid / "drivers/hid-generic/unbind", parts_for_hid(pc, "1-1")[0].name)
    pc.plug("1-2", KEYS)
    pc.door.look()
    assert hid_drivers(pc) == {"1-1:1.0": "hid-generic", "1-2:1.0": "hid-generic"}


def test_with_the_switch_off_no_keyboard_is_given_a_driver(pc):
    """Then the kernel gives each its own, and one without any is not this program's business. A locked PC to which no new keyboard has come has the switch off too."""
    pc.plug("1-1", KEYS)
    pc.door.close()
    pc.write(pc.hid / "drivers/hid-generic/unbind", parts_for_hid(pc, "1-1")[0].name)
    pc.door.look()
    assert pc.plain.read_text().strip() == "0" and hid_drivers(pc) == {"1-1:1.0": ""} and "hid/drivers/hid-generic/bind" not in dict(pc.log)


def test_a_keyboard_that_came_in_the_sleep_starts_again_with_the_plain_driver(pc):
    pc.special = {"1234": True}
    pc.door.remember()
    pc.plug("1-1", KEYS)
    pc.close_at_once()
    assert pc.hids() == {"1-1:1.0": "hid-generic"} and set(pc.drivers().values()) == {"usbhid"}


ALL_KEYS = "1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe"                       # /sys/.../capabilities/key of a keyboard, and of the buttons of a mouse and of a headset
MOUSE_BUTTONS, VOLUME = "ff0000 0 0 0 0", "c000000000000 0"


def types(pc, name: str, keys: str):
    """The kernel has made an input device of this HID device, with these keys."""
    of = next((pc.root / "devices" / f"{name}:1.0").glob("0003:*")) / "input/input7/capabilities"
    pc.no_hid = lambda i, remove=type(pc).no_hid: ([shutil.rmtree(h / "input", ignore_errors=True) for h in i.glob("0003:*")], remove(pc, i))
    of.mkdir(parents=True)
    (of / "key").write_text(keys + "\n")


def told(pc) -> list:
    return uw.KEYBOARDS.read_text().splitlines() if uw.KEYBOARDS.exists() else []


def test_a_keyboard_that_came_while_the_pc_was_locked_is_named_at_the_unlocking(pc, capsys):
    pc.plug("1-1", KEYS, says=b"the keyboard of the house", product="House")
    types(pc, "1-1", ALL_KEYS)
    pc.door.close()
    pc.plug("1-2", KEYS, says=b"new", product="Keys <b>of a stranger</b>\u202e\x07 with a name that does not come to an end")
    pc.plug("1-3", KEYS, says=b"a mouse", product="Mouse")
    pc.plug("1-4", KEYS, says=b"a headset", product="Headset")
    pc.plug("1-5", DISK, product="Disk")
    pc.door.look()
    for name, keys in (("1-2", ALL_KEYS), ("1-3", MOUSE_BUTTONS), ("1-4", VOLUME)):
        types(pc, name, keys)
    assert told(pc) == [] and pc.hids()["1-2:1.0"] == "hid-generic"
    pc.door.open()
    assert told(pc) == ["Keys <b>of a stranger</b> with a name th"] and "can type: Keys <b>" in capsys.readouterr().out
    uw.KEYBOARDS.unlink()
    pc.door.close()                                                               # known now, also at another port
    pc.pull("1-2")
    pc.plug("1-6", KEYS, says=b"new", product="Keys")
    pc.door.look()
    types(pc, "1-6", ALL_KEYS)
    pc.door.open()
    assert not uw.KEYBOARDS.exists()


@pytest.mark.parametrize("keys, can", [(ALL_KEYS, True), ("10000", True), ("4000000000000", True), ("4", True), ("8000000", True), ("80000", True), ("4000 0 0 0", False), ("1 0", False), ("0", False), ("", False),
                                       (MOUSE_BUTTONS, False), (VOLUME, False), ("10000001", False)])
def test_what_can_type(pc, keys, can):
    """One key for text is enough: a letter, a digit or a sign. Volume keys, mouse buttons, and Escape and Enter alone are none."""
    assert bin(uw.TEXT).count("1") == 12 + 12 + 12 + 11 + 3 + 13 and not uw.TEXT & (1 << 1 | 1 << 14 | 1 << 15 | 1 << 28 | 1 << 29 | 1 << 42 | 1 << 70)      # not Escape, Backspace, Tab, Enter, Ctrl, Shift, Scroll Lock
    pc.plug("1-1", KEYS)
    types(pc, "1-1", keys)
    assert uw.can_type(pc.root / "devices/1-1") == can


@pytest.mark.parametrize("seen", [True, False])
def test_a_keyboard_that_gets_its_driver_only_at_the_unlocking_is_named(pc, seen):
    """Its driver did not take it, or it came in the moment before the unlocking. What it can do is not known then, so any HID device counts."""
    pc.door.close()
    pc.refuses.add("usbhid")
    pc.plug("1-1", KEYS, product="Late keys")
    pc.plug("1-2", DISK, product="Disk")
    pc.door.look() if seen else None
    pc.refuses.clear()
    pc.door.open()
    assert told(pc) == ["Late keys"] and pc.drivers() == {"1-1:1.0": "usbhid", "1-2:1.0": "usb-storage"}


def test_no_error_about_a_name_keeps_the_devices_out(pc, monkeypatch, capsys):
    pc.door.close()
    pc.plug("1-1", KEYS, says=b"a")
    pc.plug("1-2", DISK)
    pc.door.look()
    types(pc, "1-1", ALL_KEYS)
    (pc.root / "devices/1-1/product").write_bytes(b"\xff\xfeKeys\n")
    assert uw.name(pc.root / "devices/1-1") == "\ufffd\ufffdKeys" and uw.name(pc.root / "devices/9-9") == "without a name"
    monkeypatch.setattr(uw, "name", lambda device: 1 / 0)
    pc.door.open()
    assert pc.drivers()["1-2:1.0"] == "usb-storage" and not pc.door.closed and not uw.KEYBOARDS.exists() and "could not be named: ZeroDivisionError" in capsys.readouterr().err


def test_the_names_are_there_before_the_drivers_which_may_take_long(pc, monkeypatch):
    pc.door.close()
    pc.plug("1-1", KEYS, product="Keys")
    pc.door.look()
    types(pc, "1-1", ALL_KEYS)
    pc.plug("1-2", DISK)
    monkeypatch.setattr(uw, "let_in", lambda parts: (_ for _ in ()).throw(Killed))
    with pytest.raises(Killed):
        pc.door.open()
    assert told(pc) == ["Keys"]


def test_two_new_keyboards_and_one_without_a_name(pc):
    pc.door.close()
    for name, product in (("1-1", " \n"), ("1-2", "Second")):
        pc.plug(name, KEYS, says=name.encode(), product=product)
        pc.door.look()
        types(pc, name, ALL_KEYS)
    pc.door.open()
    assert told(pc) == ["without a name", "Second"] and [p.name for p in uw.KEYBOARDS.parent.iterdir() if "new" in p.name] == []


def test_a_keyboard_that_was_there_at_the_start_of_the_pc_is_not_named(pc):
    pc.plug("1-1", KEYS)
    types(pc, "1-1", ALL_KEYS)
    pc.door.remember()
    pc.close_at_once()
    pc.door.open()
    assert told(pc) == []


def test_whoever_wants_the_plain_driver_for_good_keeps_it(pc):
    pc.plain.write_text("1\n")
    pc.plug("1-2", KEYS)
    pc.door.close()
    pc.plug("1-1", KEYS)
    pc.pull("1-2")
    pc.plug("1-2", KEYS)
    pc.door.look()
    assert pc.plain.read_text() == "1\n"
    pc.door.open()
    assert pc.plain.read_text() == "1\n"


def test_a_keyboard_with_a_disk_in_it_is_a_keyboard_only(pc):
    pc.door.close()
    pc.plug("1-1", ("03", "08"))
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usbhid", "1-1:1.1": ""} and held(pc) == ["1-1:1.1"]
    pc.door.open()
    assert pc.drivers() == {"1-1:1.0": "usbhid", "1-1:1.1": "usb-storage"}


def test_a_device_that_only_says_it_is_a_keyboard_gets_no_other_driver(pc):
    pc.by_numbers["6666"] = "evil"
    pc.door.close()
    pc.plug("1-1", KEYS, ids=("6666", "0001"))
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usbhid"}
    pc.refuses.add("usbhid")                                                      # and when the keyboard's driver does not want it, it waits
    pc.plug("1-2", KEYS, ids=("6666", "0001"))
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usbhid", "1-2:1.0": ""} and held(pc) == ["1-2:1.0"] and pc.get("drivers_autoprobe") == "1"
    assert {h for h in pc.had if h[1] != "hub"} == {("1-1:1.0", "usbhid")}                                      # the other driver had neither of them for a moment


def test_a_device_that_comes_while_no_driver_is_asked_is_not_forgotten(pc):
    pc.door.close()
    pc.plug("1-1", KEYS)
    real, more = pc.write, []

    def write(path, value):
        if path.name == "bind" and not more:
            more.append(1)
            d = pc.root / "devices/1-2"
            d.mkdir()
            for f, text in {"devnum": "77", "authorized": "1"}.items():
                (d / f).write_text(text)
        return real(path, value)
    uw.write = write
    pc.door.look()
    assert ("drivers_probe", "1-2") in pc.log and ("drivers_probe", "1-1") not in pc.log


def test_a_device_that_was_there_may_leave_and_come_back(pc):
    pc.plug("1-1", DISK, says=b"disk of the house")
    pc.plug("1-2", SOUND, says=b"sound of the house")
    pc.door.close()
    for name in ("1-1", "1-2"):
        pc.pull(name)
    pc.door.look()
    pc.plug("1-1", DISK, says=b"disk of the house")
    pc.plug("1-2", SOUND, says=b"another sound card")
    pc.plug("1-3", DISK, says=b"disk of the house")                               # at another port
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-2:1.1": "", "1-2:1.2": "", "1-3:1.0": ""}
    pc.pull("1-1")
    pc.plug("1-1", DISK, says=b"disk of the house", serial="T")
    pc.door.look()
    assert pc.drivers()["1-1:1.0"] == ""


def test_what_was_there_before_may_come_back_too(pc):
    """Not only what is there in the moment of locking. And some Bluetooth adapters come back with another version number until they have gotten their program."""
    pc.plug("1-1", DISK, says=b"a disk with this VERSION number and its parts"[:12] + b"01" + b"parts")
    pc.door.remember()
    pc.pull("1-1")
    pc.door.close()
    pc.plug("1-1", DISK, says=b"a disk with this VERSION number and its parts"[:12] + b"02" + b"parts")
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usb-storage"} and held(pc) == []


def test_what_comes_in_a_sleep_that_began_with_the_locking_waits(pc):
    pc.plug("1-1", DISK, says=b"disk of the house")
    pc.door.remember()
    pc.plug("1-2", DISK, says=b"disk of a stranger")
    pc.plug("1-3", KEYS)
    pc.close_at_once()
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-3:1.0": "usbhid"} and held(pc) == ["1-2:1.0"]


def test_the_list_of_what_was_there_has_an_end(pc):
    pc.door.known = {("1-9", str(n), "") for n in range(1001)}
    pc.plug("1-1", DISK)
    pc.door.remember()
    assert {name for name, *_ in pc.door.known} == {"usb1", "1-1"}


def test_a_device_that_leaves_and_comes_is_looked_at_again(pc):
    pc.door.close()
    pc.plug("1-1", KEYS)
    pc.door.look()
    pc.pull("1-1")
    pc.door.look()
    assert pc.door.passed == pc.door.plain == set()
    pc.door.open()
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.pull("1-1")
    pc.plug("1-1", DISK)
    pc.door.look()
    assert len(pc.door.back) == len(pc.door.told) == 1
    pc.pull("1-1")
    pc.door.look()
    assert pc.door.back == pc.door.told == set()                                  # the note does not grow with every device that comes and goes


def test_a_known_device_that_takes_the_place_of_a_new_one_in_the_middle_of_a_look_works(pc, monkeypatch):
    """While the program gives the first part of a strange device its driver, that one goes and the Bluetooth adapter that was at this port comes back. The rest of the look is about the strange one. With the adapter's second part noted as
    waiting its driver gives up, and a wireless keyboard is dead at the lock screen."""
    pc.plug("1-1", RADIO)
    pc.door.close()
    pc.pull("1-1")
    pc.door.look()
    pc.plug("1-1", ("03", "08"), says=b"a stranger's")

    def write(path, value):
        done = pc.write(path, value)
        if path.name == "bind" and pc.get("devices/1-1:1.0/bInterfaceClass") == "03":
            assert pc.drivers() == {"1-1:1.0": "usbhid", "1-1:1.1": ""}
            pc.pull("1-1")
            pc.plug("1-1", RADIO)
        return done
    monkeypatch.setattr(uw, "write", write)
    pc.door.look()
    pc.door.look()                                                                # the kernel's news of the adapter
    assert pc.drivers() == {"1-1:1.0": "btusb", "1-1:1.1": "btusb"} and held(pc) == []


@pytest.mark.parametrize("file", ["serial", "product", "idProduct", "bInterfaceClass"])
def test_nothing_that_a_usb_device_says_ends_the_program(pc, file):
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.plug("1-2", ("08", "03"))
    for at in (pc.root / "devices/1-2", pc.root / "devices/1-2:1.0"):
        (at / file).write_bytes(bytes(range(256)))
    pc.plug("1-3", KEYS)
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-2:1.1": "usbhid", "1-3:1.0": "usbhid"}
    pc.door.open()
    pc.door.close()
    assert set(pc.drivers()) == {"1-1:1.0", "1-2:1.0", "1-2:1.1", "1-3:1.0"} and held(pc) == []


def test_one_device_that_cannot_be_looked_at_does_not_keep_the_program_from_the_others(pc, monkeypatch, capsys):
    """Whatever the reason is. It waits, as every new device does by default."""
    slots = Slots(pc.root.parent / "pci", {"xhci_hcd": lambda says: says["class"].startswith("0x0c03"), "nvme": lambda says: says["class"] == "0x010802"})
    monkeypatch.setattr(uw, "write", lambda path, value: (slots if path.is_relative_to(slots.root) else pc).write(path, value))
    pc.door.close()
    slots.plug("0000:05:00.0", **pci("0x010802", "broken"))
    slots.plug("0000:06:00.0", **pci("0x0c0330"))
    pc.plug("1-1", ("03",), ids=("broken", "0001"))
    pc.plug("1-2", DISK)
    pc.plug("1-3", KEYS)
    real, fails = uw.read, []

    def read(path):
        if path == slots.root / "devices/0000:05:00.0/vendor" or path == pc.root / "devices/1-1:1.0/bInterfaceClass":
            fails.append(path)
            raise RuntimeError("never seen")
        return real(path)
    monkeypatch.setattr(uw, "read", read)
    pc.door.look()
    assert len(fails) == 2 and slots.drivers() == {"0000:05:00.0": "", "0000:06:00.0": "xhci_hcd"} and pc.drivers() == {"1-1:1.0": "", "1-2:1.0": "", "1-3:1.0": "usbhid"}
    assert re.findall(r"^(.*) is passed over: RuntimeError", capsys.readouterr().err, re.M) == ["0000:05:00.0", "1-1:1.0"]
    monkeypatch.setattr(uw, "read", real)
    pc.door.open()
    assert slots.drivers()["0000:05:00.0"] == "nvme" and pc.drivers() == {"1-1:1.0": "usbhid", "1-2:1.0": "usb-storage", "1-3:1.0": "usbhid"}


def test_what_waited_once_is_known_after_the_unlocking(pc):
    pc.door.close()
    pc.plug("1-1", DISK)
    pc.door.look()
    pc.door.open()
    pc.close_at_once()                                                            # without news of USB in between
    pc.pull("1-1")
    pc.plug("1-1", DISK)
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usb-storage"}


def test_what_somebody_switched_off_by_hand_stays_off(pc):
    pc.plug("1-1", SOUND)
    pc.write(pc.root / "devices/1-1:1.0/authorized", "0")
    pc.door.close()
    pc.door.look()
    pc.door.open()
    assert pc.drivers()["1-1:1.0"] == "" and pc.drivers()["1-1:1.1"] == "snd-usb-audio"


def test_a_new_controller_is_no_way_in(pc):
    pc.door.close()
    pc.controller("usb2")                                                         # a Thunderbolt dock has one of its own, and the kernel lets everything in there
    pc.plug("2-1", DISK)
    pc.plug("2-2", KEYS)
    assert pc.drivers() == {"2-1:1.0": "usb-storage", "2-2:1.0": "usbhid"}
    pc.door.look()
    assert pc.drivers() == {"2-1:1.0": "", "2-2:1.0": "usbhid"} and pc.get("devices/usb2/interface_authorized_default") == "0"
    pc.plug("2-3", DISK)
    assert pc.drivers()["2-3:1.0"] == ""


def test_another_device_at_the_place_of_one_that_waited(pc):
    pc.door.close()
    pc.plug("1-1", DISK)
    pc.door.look()
    pc.pull("1-1")
    pc.plug("1-1", KEYS)
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usbhid"} and held(pc) == []
    pc.pull("1-1")
    pc.plug("1-1", DISK)                                                          # comes, and nobody looks before the PC is unlocked
    pc.door.open()
    assert pc.drivers() == {"1-1:1.0": "usb-storage"}


def test_a_device_with_a_driver_that_wants_two_parts_comes_back(pc):
    """The Bluetooth adapter of a keyboard, for example, that lost its power in a sleep: with one part alone its driver gives up."""
    pc.plug("1-1", RADIO)
    pc.plug("1-2", KEYS)
    pc.door.close()
    pc.door.look()
    pc.plug("1-3", KEYS, ids=("5555", "0001"))                                    # the switch for plain drivers is on
    pc.door.look()
    pc.pull("1-1")
    pc.plug("1-1", RADIO)
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "btusb", "1-1:1.1": "btusb", "1-2:1.0": "usbhid", "1-3:1.0": "usbhid"} and held(pc) == []
    pc.pull("1-1")
    pc.plug("1-1", RADIO)                                                         # the kernel names the parts one after the other: the program sees the first one, and a moment later the second
    second, away = pc.root / "devices/1-1:1.1", pc.root / "later"
    second.rename(away)
    pc.door.look()
    assert pc.drivers()["1-1:1.0"] == ""
    away.rename(second)
    pc.door.look()
    assert pc.drivers()["1-1:1.0"] == pc.drivers()["1-1:1.1"] == "btusb" and pc.plain.read_text() == "1"


def test_a_device_that_came_back_without_a_driver_gets_it_at_the_unlocking(pc):
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.pull("1-1")
    pc.plug("1-1", DISK)
    pc.refuses.add("usb-storage")                                                 # its module is not there yet
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": ""}
    pc.refuses.clear()
    pc.door.open()
    assert pc.drivers() == {"1-1:1.0": "usb-storage"}


def test_udev_hears_of_a_device_that_waited_or_came_back(pc):
    """usb_modeswitch, the printers' service and others set a device up when udev says that it came. While it waited they could not."""
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.plug("1-2", SOUND)
    pc.pull("1-1")
    pc.plug("1-1", DISK)
    pc.door.look()
    said = [w for w, _ in pc.log if w.endswith("/uevent")]
    assert said == ["devices/1-1/uevent", "devices/1-1:1.0/uevent"]
    pc.log.clear()
    pc.door.open()
    said = [w for w, _ in pc.log if not w.endswith("/interface_authorized_default")]
    assert said[-4:] == ["devices/1-2/uevent"] + [f"devices/1-2:1.{n}/uevent" for n in range(3)]


@pytest.mark.parametrize("last", ["bind", "authorized", "ignore_special_drivers", "drivers_autoprobe", "drivers_probe"])
def test_a_program_that_is_killed_in_the_middle_leaves_nothing_behind(pc, monkeypatch, last):
    """At each write of a look: the next run goes on from there, and a release puts everything right."""
    pc.special, pc.loading = {"1234": True, "5555": True}, False
    pc.plug("1-4", DISK)
    pc.door.close()
    pc.pull("1-4")
    number = 0
    for ends_with_release in (False, True):
        for at in range(1, 40):
            pc.plug("1-1", DISK)
            pc.plug("1-2", KEYS, ids=("5555", "0001"))
            pc.plug("1-3", ("03", "08"))
            pc.plug("1-4", DISK)
            count = 0

            def write(path, value):
                nonlocal count
                if path.name == last:
                    count += 1
                    if count == at:
                        raise Killed
                return True if count >= at else pc.write(path, value)             # after a kill nothing is written, not in a "finally" either
            monkeypatch.setattr(uw, "write", write)
            try:
                pc.door.look()
                break
            except Killed:
                number += 1
            finally:
                monkeypatch.setattr(uw, "write", pc.write)
            pc.door = uw.Door()
            assert pc.door.load() and pc.door.closed
            if not ends_with_release:
                monkeypatch.setattr(uw, "is_open", lambda: False)
                monkeypatch.setattr(uw.Logind, "start", lambda self: next(iter(())))                 # right after the first look
                monkeypatch.setattr(uw.socket, "socket", lambda *a: type("S", (), {"bind": lambda s, a: None})())
                with pytest.raises(StopIteration):
                    uw.watch(pc.door)
                assert pc.drivers() == {"1-1:1.0": "", "1-2:1.0": "usbhid", "1-3:1.0": "usbhid", "1-3:1.1": "", "1-4:1.0": "usb-storage"} and set(pc.hids().values()) == {"hid-generic"}, at
            pc.door.open()
            assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "usbhid", "1-3:1.0": "usbhid", "1-3:1.1": "usb-storage", "1-4:1.0": "usb-storage"}, at
            assert set(pc.hids().values()) == {"special"} and pc.plain.read_text().strip() == "0" and pc.get("drivers_autoprobe") == "1", at
            for name in ("1-1", "1-2", "1-3", "1-4"):
                pc.pull(name)
            pc.door.known = {d for d in pc.door.known if d[0] in ("usb1", "1-4")}
            pc.door.close()
        for name in ("1-1", "1-2", "1-3", "1-4"):
            pc.pull(name)
        pc.door.open()
        pc.door.known = {d for d in pc.door.known if d[0] in ("usb1", "1-4")}
        uw.Door.close(pc.door)
    assert number


def test_an_end_of_the_program_lets_things_in_only_when_the_screen_is_open(pc, monkeypatch):
    """systemd runs `release` after each end (D-371). At a locked PC it changes nothing, however often the program ends. A person at an open PC has everything, also when the program does not start anymore."""
    pc.special = {"1234": True}
    pc.door.close()
    pc.plug("1-1", DISK)
    pc.plug("1-2", KEYS)
    pc.door.look()
    monkeypatch.setattr(uw.sys, "argv", ["x", "release"])
    monkeypatch.setattr(uw, "is_open", lambda: False)
    note = uw.STATE.read_text()
    pc.log.clear()
    assert [uw.main() for _ in range(9)] == [0] * 9 and pc.log == [] and uw.STATE.read_text() == note
    pc.plug("1-3", DISK)
    assert pc.drivers() == {"1-1:1.0": "", "1-2:1.0": "usbhid", "1-3:1.0": ""}
    monkeypatch.setattr(uw, "is_open", lambda: True)
    assert uw.main() == 0
    assert pc.hids() == {"1-2:1.0": "special"} and pc.plain.read_text() == "0"
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "usbhid", "1-3:1.0": "usb-storage"} and pc.get("devices/usb1/interface_authorized_default") == "1"
    pc.log.clear()
    assert uw.main() == 0 and pc.log == []                                        # with nothing to do
    assert (new := uw.Door()).load() and not new.closed                           # the next start goes on from here, and is no start of the PC


@pytest.mark.parametrize("system, lets_in", [("running", True), ("degraded", True), ("stopping", False), ("", True)])
def test_when_it_is_stopped(pc, monkeypatch, system, lets_in):
    """`systemctl stop` lets in what waits, and so does `mask --now`, after which systemd knows nothing of the unit but its processes. A shutdown does not: the PC runs on for a while."""
    pc.door.close()
    pc.plug("1-1", DISK)
    pc.door.look()

    def watch(door):
        uw.stopped()
    monkeypatch.setattr(uw, "watch", watch)
    heard = []
    monkeypatch.setattr(uw.signal, "signal", lambda *a: heard.append(a))
    monkeypatch.setattr(uw.subprocess, "run", lambda command, **more: type("R", (), {"stdout": system + "\n"}) if command[2:] == ["systemctl", "is-system-running"] else 1 / 0)
    monkeypatch.setattr(uw.sys, "argv", ["x"])
    assert uw.main() == 0
    assert pc.drivers() == {"1-1:1.0": "usb-storage" if lets_in else ""}
    assert heard == [(uw.signal.SIGTERM, uw.stopped), (uw.signal.SIGTERM, uw.signal.SIG_IGN)]


def test_when_it_closes_and_opens(pc, monkeypatch):
    """Not in the first minute, unless somebody was logged in before; at once after that."""
    clock, story, said = [1000.0], [], []
    monkeypatch.setattr(uw.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(uw.time, "clock_gettime", lambda _: clock[0])
    monkeypatch.setattr(uw.socket, "socket", lambda *a: type("S", (), {"bind": lambda s, a: said.append(a)})())
    pipe = type("P", (), {"fileno": lambda s: 0, "read": lambda s: b"x"})()
    monkeypatch.setattr(uw.subprocess, "Popen", lambda *a, **k: said.append(a[0]) or type("G", (), {"stdout": pipe, "wait": lambda s: 0})())
    monkeypatch.setattr(uw, "tell_systemd", said.append)
    monkeypatch.setattr(uw.os, "set_blocking", lambda *a: None)
    monkeypatch.setattr(uw.sys, "argv", ["x"])

    def run(steps, ready=lambda r: [pipe]):
        clock[0], door = 1000.0, []
        uw.STATE.unlink(missing_ok=True)
        monkeypatch.setattr(uw.Door, "close", lambda self: (door.append(("closed", clock[0] - 1000)), setattr(self, "closed", True)))
        monkeypatch.setattr(uw.Door, "open", lambda self: (door.append(("open", clock[0] - 1000)), setattr(self, "closed", False)))
        steps = iter(steps)

        def is_open():
            clock[0], answer = 1000 + (step := next(steps))[0], step[1]
            return answer
        monkeypatch.setattr(uw, "is_open", is_open)
        monkeypatch.setattr(uw.select, "select", lambda r, w, x, left: (ready(r), [], []))
        with pytest.raises(StopIteration):
            uw.main()
        return door
    assert run([(0, False), (30, False), (59, False), (61, False), (90, False), (100, True), (101, True), (110, False)]) == [("closed", 61), ("open", 100), ("closed", 110)]
    assert run([(0, True), (5, False), (9, True)]) == [("closed", 5), ("open", 9)]
    did = []
    monkeypatch.setattr(uw.Door, "remember", lambda self: did.append(("remembers", clock[0] - 1000)))
    monkeypatch.setattr(uw.Door, "look", lambda self: did.append(("looks", clock[0] - 1000)) or (len(did) > 5 and next(iter(()))))
    told = []
    monkeypatch.setattr(uw, "news_of_devices", lambda news, closed: told.append(closed) or True)
    # News of USB: remembered while the screen is open. With the screen locked it closes first, and what came is new.
    assert run([(0, True), (3, True), (5, False), (6, False)], ready=lambda r: [r[0]]) == [("closed", 6)]
    assert did == [("remembers", 0), ("remembers", 3), ("looks", 6), ("looks", 6), ("looks", 6), ("looks", 6)]
    assert told == [False] * 2 + [True] * (len(told) - 2) and len(told) > 3        # with the screen locked it wants to hear of HID devices too
    assert said[:4] == [(0, 1), "READY=1", ["gdbus", "monitor", "--system", "--dest", "org.freedesktop.login1"], "WATCHDOG=1"]


@pytest.mark.parametrize("slept, not_before, not_after", [(0, 60, 62), (8 * 3600, 15, 17)], ids=["without a sleep", "with a sleep of eight hours"])
def test_the_first_minute_does_not_go_on_after_a_sleep(pc, monkeypatch, slept, not_before, not_after):
    """The PC goes to sleep at the login screen, 15 seconds after its start. When somebody wakes it up hours later, it is no PC that has just started, and its disk is unlocked already."""
    awake, closed = 1000.0, []
    monkeypatch.setattr(uw.time, "monotonic", lambda: awake)                      # stands still in a sleep
    monkeypatch.setattr(uw.time, "clock_gettime", lambda clock: awake + (slept if clock == uw.time.CLOCK_BOOTTIME and awake >= 1015 else 0))
    pipe = type("P", (), {"fileno": lambda s: 0, "read": lambda s: b"x"})()
    monkeypatch.setattr(uw.subprocess, "Popen", lambda *a, **k: type("G", (), {"stdout": pipe})())
    monkeypatch.setattr(uw.os, "set_blocking", lambda *a: None)
    monkeypatch.setattr(uw.socket, "socket", lambda *a: type("S", (), {"bind": lambda s, a: None})())
    monkeypatch.setattr(uw.select, "select", lambda *a: ([pipe], [], []))         # logind says something every second
    monkeypatch.setattr(uw.Door, "close", lambda self: closed.append(awake - 1000) or next(iter(())))

    def is_open():
        nonlocal awake
        awake += 1
        assert awake < 1100
        return False
    monkeypatch.setattr(uw, "is_open", is_open)
    with pytest.raises(StopIteration):
        uw.watch(uw.Door())
    assert not_before <= closed[0] <= not_after


def test_after_news_it_looks_again_for_a_while(pc, monkeypatch):
    """No driver may have a new device yet when the kernel says that it is there."""
    now, looks, news = 1000.0, [], [1003.0, 1008.5]

    def select(those, *_):
        nonlocal now
        assert now < 1200
        if news and now + _[2] >= news[0]:
            now = news.pop(0)
            return [those[0]], [], []
        now += _[2]
        return [], [], []
    pc.door.close()
    monkeypatch.setattr(uw.Door, "look", lambda self: looks.append(now - 1000) if now < 1100 else next(iter(())))
    monkeypatch.setattr(uw, "news_of_devices", lambda news, closed: True)
    monkeypatch.setattr(uw.time, "monotonic", lambda: now)
    monkeypatch.setattr(uw.time, "clock_gettime", lambda _: now)
    monkeypatch.setattr(uw.subprocess, "Popen", lambda *a, **k: type("G", (), {"stdout": type("P", (), {"fileno": lambda s: 0})()})())
    monkeypatch.setattr(uw.os, "set_blocking", lambda *a: None)
    monkeypatch.setattr(uw.socket, "socket", lambda *a: type("S", (), {"bind": lambda s, a: None})())
    monkeypatch.setattr(uw.select, "select", select)
    monkeypatch.setattr(uw, "is_open", lambda: False)
    with pytest.raises(StopIteration):
        uw.watch(uw.Door())
    assert looks == [0, 0, 3, 4, 6, 8.5, 9.5, 11.5, 15.5, 23.5, 30, 30, 60, 90], looks
    # Also after the locking: a card that came just before it is known only when udev has opened its disk.
    now, looks[:] = 1000.0, []
    uw.STATE.unlink()
    monkeypatch.setattr(uw.Door, "close", lambda self: (looks.append(("closed", now - 1000)), setattr(self, "closed", True)))
    with pytest.raises(StopIteration):
        uw.watch(uw.Door())
    assert looks == [("closed", 90), 91, 93, 97], looks


def test_without_news_from_logind_it_looks_every_two_seconds(pc, monkeypatch):
    """The bus is started again, and gdbus ends with it."""
    slept, began = [], []
    pipe = type("P", (), {"fileno": lambda s: 0, "read": lambda s: b""})()
    monkeypatch.setattr(uw.subprocess, "Popen", lambda *a, **k: began.append(1) or type("G", (), {"stdout": pipe, "wait": lambda s: 0})())
    monkeypatch.setattr(uw.os, "set_blocking", lambda *a: None)
    monkeypatch.setattr(uw.socket, "socket", lambda *a: type("S", (), {"bind": lambda s, a: None})())
    monkeypatch.setattr(uw.select, "select", lambda *a: ([pipe], [], []))
    monkeypatch.setattr(uw.time, "sleep", slept.append)
    monkeypatch.setattr(uw, "is_open", lambda: len(slept) < 3 or next(iter(())))
    with pytest.raises(StopIteration):
        uw.watch(uw.Door())
    assert slept == [2, 2, 2] and len(began) == 4


def test_a_new_run_after_a_crash_gives_no_new_minute(pc, monkeypatch):
    pc.plug("1-1", DISK, says=b"disk of the house")
    pc.door.close()
    pc.plug("1-2", DISK, says=b"disk of a stranger")
    pc.door.look()
    pc.pull("1-1")
    pc.plug("1-3", DISK, says=b"another stranger's")                              # while no program runs
    pc.plug("1-1", DISK, says=b"disk of the house")
    pc.write(pc.root / "drivers_autoprobe", "0")                                  # it was killed in this moment
    pc.plug("1-4", DISK)
    assert not (pc.root / "devices/1-4/driver").exists()
    pipe = type("P", (), {"fileno": lambda s: 0, "read": lambda s: b"x"})()
    monkeypatch.setattr(uw.subprocess, "Popen", lambda *a, **k: type("G", (), {"stdout": pipe})())
    monkeypatch.setattr(uw.os, "set_blocking", lambda *a: None)
    monkeypatch.setattr(uw.socket, "socket", lambda *a: type("S", (), {"bind": lambda s, a: None})())
    monkeypatch.setattr(uw.select, "select", lambda *a: next(iter(())))
    monkeypatch.setattr(uw, "is_open", lambda: False)
    with pytest.raises(StopIteration):
        uw.watch(uw.Door())
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-3:1.0": "", "1-4:1.0": ""} and held(pc) == ["1-2:1.0", "1-3:1.0", "1-4:1.0"]
    assert ("drivers_probe", "1-4") in pc.log and ("drivers_probe", "1-1") not in pc.log and pc.get("drivers_autoprobe") == "1"


@pytest.mark.parametrize("closed, first", [(True, "look"), (False, "remember")])
def test_a_new_start_is_up_before_it_asks_a_device_anything(pc, monkeypatch, closed, first):
    """A device may take long for each answer. systemd stops a program that is not up after 90 seconds, and at a stop everything is let in, also while the PC is locked. Later its watchdog looks after the program, and that is no stop."""
    pc.door.close()
    pc.door.open() if not closed else None
    did = []
    monkeypatch.setattr(uw, "tell_systemd", did.append)
    monkeypatch.setattr(uw.socket, "socket", lambda *a: type("S", (), {"bind": lambda s, a: None})())
    monkeypatch.setattr(uw.Door, first, lambda self: did.append(first) or next(iter(())))
    pc.log.clear()
    monkeypatch.setattr(uw, "write", lambda *what: did.append("write") or pc.write(*what))
    with pytest.raises(StopIteration):
        uw.watch(uw.Door())
    assert did[0] == "READY=1" and did[-1] == first and did.count("READY=1") == 1


def test_a_keyboard_has_the_plain_driver_also_after_a_note_that_could_not_be_written(pc, monkeypatch, capsys):
    """For example because /run was full for a moment. The program goes on then, and the next look lets the keyboard in."""
    pc.special = {"5555": True}
    pc.door.close()
    pc.plug("1-1", KEYS, ids=("5555", "0001"))
    save, full = uw.Door.save, [OSError(28, "No space left on device")]

    def writes(self):
        if full:
            raise full.pop()
        save(self)
    monkeypatch.setattr(uw.Door, "save", writes)
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": ""} and "1-1:1.0 is passed over: OSError(28" in capsys.readouterr().err
    pc.door.look()
    assert pc.hids() == {"1-1:1.0": "hid-generic"}
    pc.door.open()
    assert pc.hids() == {"1-1:1.0": "special"} and pc.plain.read_text().strip() == "0"


def test_it_is_written_down_that_it_closed_before_anything_else(pc, monkeypatch):
    monkeypatch.setattr(uw.Door, "look", lambda self: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        pc.door.close()
    assert json.loads(uw.STATE.read_text())["closed"] is True


def switched_off(pc, name: str):
    """As the kernel makes a part while the bus is closed."""
    (pc.root / "devices" / name / "driver").unlink()
    (pc.root / "devices" / name / "authorized").write_text("0\n")
    pc.numbered(pc.root / "devices" / name)


def test_which_one_it_is(tmp_path):
    (tmp_path / "1-1").mkdir()
    (tmp_path / "1-2").mkdir()
    assert WHICH(tmp_path / "1-1") == ("1-1", os.stat(tmp_path / "1-1").st_ino) and WHICH(tmp_path / "1-2")[1] != WHICH(tmp_path / "1-1")[1] and WHICH(tmp_path / "1-3") == ("1-3", 0)


def test_a_device_that_the_kernel_is_setting_up_in_the_moment_of_the_unlocking(pc, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(uw.time, "monotonic", lambda: clock[0])
    pc.plug("1-3", SOUND)
    pc.write(pc.root / "devices/1-3:1.2/authorized", "0")                         # by hand
    pc.door.close()
    pc.door.open()
    pc.plug("1-1", DISK)
    switched_off(pc, "1-1:1.0")                                                   # its part was made before the bus was opened, and appears only now
    clock[0] += 29
    pc.door.remember()
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-3:1.0": "snd-usb-audio", "1-3:1.1": "snd-usb-audio", "1-3:1.2": ""} and pc.log[-1] == ("devices/1-1:1.0/uevent", "add")
    clock[0] += 2
    pc.write(pc.root / "devices/1-1:1.0/authorized", "0")                         # what is switched off later is somebody's wish
    pc.door.remember()
    assert pc.drivers()["1-1:1.0"] == ""


def test_parts_that_are_made_anew_while_the_pc_is_locked(pc):
    """A program chooses another configuration of a device: the same name, the same number, and a new part that is off."""
    pc.plug("1-1", DISK)
    pc.plug("1-2", SOUND)
    pc.write(pc.root / "devices/1-2:1.0/authorized", "0")
    pc.door.close()
    switched_off(pc, "1-1:1.0")
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-2:1.1": "snd-usb-audio", "1-2:1.2": "snd-usb-audio"} and held(pc) == []
    switched_off(pc, "1-1:1.0")                                                   # and with nobody looking before the PC is unlocked
    pc.door.open()
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-2:1.1": "snd-usb-audio", "1-2:1.2": "snd-usb-audio"}


@pytest.mark.parametrize("known", [False, True])
def test_a_phone_that_only_a_program_can_use(pc, known):
    """It is not enough to let an iPhone in: usbmuxd has tried to take it, and does not try again before it hears that it went and came."""
    if known:
        pc.phone("1-1")
        assert pc.drivers() == {"1-1:1.0": "usbfs"}
    pc.door.close()
    if known:
        pc.pull("1-1")
    pc.phone("1-1")
    assert pc.drivers() == {"1-1:1.0": ""}
    for _ in range(4):
        pc.door.look()
    assert pc.drivers() == {"1-1:1.0": ""} and not [w for w in pc.log if w[0] == "devices/1-1/uevent"]      # its program could not take it now either
    pc.log.clear()
    uw.time.sleep = lambda seconds: pc.log.append(("waits", seconds))
    pc.door.open()
    assert pc.drivers() == {"1-1:1.0": "usbfs"} and [w for w in pc.log if w[0] in ("devices/1-1/uevent", "waits")] == [("devices/1-1/uevent", "remove"), ("waits", 1), ("devices/1-1/uevent", "add")]
    pc.door.remember()
    assert pc.drivers() == {"1-1:1.0": "usbfs"}


def test_an_end_in_the_middle_of_the_unlocking(pc, monkeypatch):
    """At each thing that it does then. The next run finds the PC unlocked and does the rest."""
    pc.special = {"5555": True}
    pc.phone("1-1")
    pc.plug("1-6", RADIO)
    pc.door.close()
    for at in range(1, 200):
        for name in ("1-1", "1-6"):
            pc.pull(name)
        pc.phone("1-1")
        pc.phone("1-2")
        pc.plug("1-3", DISK)
        pc.plug("1-4", KEYS, ids=("5555", "0001"))
        pc.plug("1-5", ("ff", "08"))
        pc.plug("1-6", RADIO)
        pc.door.look()
        assert pc.drivers() == {"1-1:1.0": "", "1-2:1.0": "", "1-3:1.0": "", "1-4:1.0": "usbhid", "1-5:1.0": "", "1-5:1.1": "", "1-6:1.0": "btusb", "1-6:1.1": "btusb"}
        count = 0

        def does(*what):
            nonlocal count
            count += 1
            if count == at:
                raise Killed
            return True if count > at or len(what) == 1 else pc.write(*what)
        monkeypatch.setattr(uw, "write", does)
        monkeypatch.setattr(uw.time, "sleep", does)
        try:
            pc.door.open()
        except Killed:
            pass
        monkeypatch.setattr(uw, "write", pc.write)
        monkeypatch.setattr(uw.time, "sleep", lambda seconds: None)
        if count >= at:
            pc.door = uw.Door()
            assert pc.door.load() and pc.door.closed
            pc.door.look()
            pc.door.open()
        assert pc.drivers() == {"1-1:1.0": "usbfs", "1-2:1.0": "usbfs", "1-3:1.0": "usb-storage", "1-4:1.0": "usbhid", "1-5:1.0": "", "1-5:1.1": "usb-storage", "1-6:1.0": "btusb", "1-6:1.1": "btusb"}, at
        assert pc.hids() == {"1-4:1.0": "special"} and pc.get("drivers_autoprobe") == pc.get("devices/usb1/interface_authorized_default") == "1" and pc.plain.read_text().strip() == "0", at
        if count < at:
            break
        for name in ("1-2", "1-3", "1-4", "1-5"):
            pc.pull(name)
        pc.door.known = {d for d in pc.door.known if d[0] in ("usb1", "1-1", "1-6")}
        uw.Door.close(pc.door)
    assert 30 < at < 199


@pytest.mark.parametrize("ends", [False, True], ids=["it goes on", "it is killed"])
def test_devices_that_come_and_go_in_the_middle(tmp_path, monkeypatch, ends):
    """By chance: 40 PCs on which devices of the house leave and come back, are changed for others, and new ones come, also between any two things that the program writes to the kernel."""
    house = {"1-1": RADIO, "1-2": SOUND, "1-3": DISK, "1-4": KEYS}
    monkeypatch.setattr(uw, "which", lambda one: (one.name, int(uw.read(one / "number") or 0)))
    monkeypatch.setattr(uw.time, "sleep", lambda seconds: None)
    happened = 0
    for seed in range(int(os.environ.get("TGOS_USB_PCS", 40))):
        r, strangers, chances, root = random.Random(seed), set(), 0, tmp_path / str(seed)
        root.mkdir()
        k = Kernel(root / "usb")
        k.loading, k.special = False, {"1234": True}
        for name, path in {"BUSES": ".", "USB": "usb", "HID": "hid", "PLAIN": "ignore_special_drivers", "STATE": "run/state"}.items():
            monkeypatch.setattr(uw, name, root / path)
        for name, kinds in house.items():
            k.plug(name, kinds)

        def something():
            what, name = r.choice(["back", "new", "changed"] + ["end"] * ends), r.choice(list(house))
            if what == "end":
                raise Killed
            if what == "new":
                name = f"1-{r.randint(5, 7)}"
            k.pull(name)
            k.plug(name, house[name]) if what == "back" else k.plug(name, r.choice([DISK, SOUND, RADIO]), says=r.randbytes(8))
            strangers.discard(name) if what == "back" else strangers.add(name)

        def write(path, value):
            nonlocal chances, happened
            try:
                done = k.write(path, value)
            except FileNotFoundError:                                             # it has just gone
                done = False
            if chances and r.random() < 0.08:
                chances, happened = chances - 1, happened + 1
                something()
            return done
        monkeypatch.setattr(uw, "write", write)
        k.door = uw.Door()
        k.door.remember()

        def does(name: str, locked: bool):
            """This, and whatever a new run does after an end in the middle."""
            todo = [name]
            while todo:
                try:
                    getattr(k.door, todo[0])()
                    todo.pop(0)
                except Killed:
                    k.door = uw.Door()
                    if k.door.load() and k.door.closed:
                        k.write(root / "usb/drivers_autoprobe", "1")
                        k.write(root / "ignore_special_drivers", "1") if k.door.before is not None else None
                        todo = ["ask_for_devices", "look"] + ["open"] * (not locked)
                    else:
                        todo = ["remember"] + ["close"] * locked
        for _ in range(3):
            strangers.clear()
            does("close", True)
            for _ in range(r.randint(1, 3)):
                for chances in (0, 2, 0, 0):
                    if chances == 0 and r.random() < 0.3:
                        try:
                            something()
                        except Killed:
                            pass
                    does("look", True)
            does("look", True)
            assert not [part for part, name in k.drivers().items() if name and part.partition(":")[0] in strangers], f"PC {seed}: a new device works while it is locked"
            assert not [part for part, name in k.drivers().items() if not name and part.partition(":")[0] not in strangers], f"PC {seed}: a device of the house does not work while it is locked"
            chances = 2
            does("open", False)
            chances = 0
            does("remember", False)
            does("open", False) if k.door.closed else None
            assert "" not in k.drivers().values() and set(k.hids().values()) <= {"special"}, f"PC {seed}: something is dead after the unlocking"
            assert k.get("drivers_autoprobe") == k.get("devices/usb1/interface_authorized_default") == "1" and k.plain.read_text().strip() == "0", f"PC {seed}: a switch is left"
    assert happened > 100


def rule(pc, monkeypatch, part: str) -> list:
    """A rule of udev's by which the administrator keeps this part switched off, whenever it comes or gets a driver. What it did stands in the list."""
    did = []

    def write(path, value):
        had = pc.drivers().get(part)
        done = pc.write(path, value)
        if pc.drivers().get(part) and not had or path.parent.name == part and path.name == "uevent":
            pc.write(pc.root / "devices" / part / "authorized", "0")
            did.append(part)
        return done
    monkeypatch.setattr(uw, "write", write)
    return did


def test_a_rule_that_switches_a_part_off_has_the_last_word(pc, monkeypatch):
    """Each part is let in once. The program and the rule would never end otherwise."""
    pc.plug("1-1", SOUND)
    did = rule(pc, monkeypatch, "1-1:1.2")
    pc.door.close()
    pc.pull("1-1")
    pc.plug("1-1", SOUND)
    for _ in range(9):
        pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "snd-usb-audio", "1-1:1.1": "snd-usb-audio", "1-1:1.2": ""} and 1 <= len(did) <= 2
    pc.door.open()
    pc.door.remember()
    assert pc.drivers()["1-1:1.2"] == ""
    pc.door.close()
    did = rule(pc, monkeypatch, "1-2:1.2")
    pc.plug("1-2", SOUND)
    pc.door.look()
    assert did == []
    pc.door.open()
    for _ in range(9):
        pc.door.remember()
    assert pc.drivers()["1-2:1.2"] == "" and pc.drivers()["1-2:1.1"] == "snd-usb-audio" and 1 <= len(did) <= 2


def test_a_part_that_comes_later_does_not_switch_on_what_a_rule_switched_off(pc):
    pc.plug("1-1", SOUND)
    pc.door.close()
    pc.pull("1-1")
    pc.plug("1-1", SOUND)
    last, away = pc.root / "devices/1-1:1.2", pc.root / "later"
    last.rename(away)
    pc.door.look()
    pc.write(pc.root / "devices/1-1:1.0/authorized", "0")
    away.rename(last)
    pc.door.look()
    assert pc.drivers() == {"1-1:1.0": "", "1-1:1.1": "snd-usb-audio", "1-1:1.2": "snd-usb-audio"}


def test_a_phone_whose_part_appears_right_after_the_unlocking(pc):
    pc.phone("1-1")
    pc.door.close()
    pc.pull("1-1")
    pc.door.open()
    pc.write(pc.root / "devices/usb1/interface_authorized_default", "0")          # as it was when the kernel began to make the part
    pc.phone("1-1")
    pc.write(pc.root / "devices/usb1/interface_authorized_default", "1")
    pc.door.remember()
    assert pc.drivers() == {"1-1:1.0": "usbfs"}


def test_what_is_switched_off_right_after_the_unlocking_stays_off(pc):
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.door.open()
    pc.write(pc.root / "devices/1-1:1.0/authorized", "0")
    pc.door.remember()
    assert pc.drivers() == {"1-1:1.0": ""}


def test_a_late_part_and_the_next_locking(pc):
    pc.door.close()
    pc.plug("1-1", ())                                                            # the device is there, its part not yet
    pc.door.look()
    pc.door.open()
    pc.parts("1-1", DISK)
    switched_off(pc, "1-1:1.0")
    pc.close_at_once()                                                            # before the program has heard of the part
    assert pc.drivers() == {"1-1:1.0": "usb-storage"}


def test_what_the_administrator_switched_off_stays_off_after_a_new_start_of_the_program(pc):
    pc.plug("1-1", DISK)
    pc.plug("1-2", KEYS)
    pc.write(pc.root / "devices/1-1:1.0/authorized", "0")
    (pc.root / "devices/1-2/driver").unlink()                                     # the whole device
    pc.door.close()
    pc.door = uw.Door()
    assert pc.door.load()
    pc.log.clear()
    pc.plug("1-3", KEYS)
    pc.door.look()
    assert pc.drivers()["1-1:1.0"] == "" and ("drivers_probe", "1-2") not in pc.log
    pc.door.open()
    assert pc.drivers()["1-1:1.0"] == "" and ("drivers_probe", "1-2") not in pc.log


def test_a_device_with_drivers_only_does_not_go_for_udev(pc):
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.pull("1-1")
    pc.plug("1-1", DISK)
    pc.plug("1-2", DISK)
    pc.door.look()
    pc.door.open()
    assert "remove" not in [value for _, value in pc.log] and pc.log.count(("devices/1-1/uevent", "add")) == pc.log.count(("devices/1-2/uevent", "add")) == 1


def test_a_device_without_a_driver_gets_one_in_the_end(pc):
    """The kernel had put it on the bus and asked for its driver only after "drivers_autoprobe" was 0."""
    pc.door.close()
    pc.plug("1-1", KEYS)
    pc.write(pc.root / "drivers_autoprobe", "0")
    pc.plug("1-2", KEYS)
    pc.write(pc.root / "drivers_autoprobe", "1")
    assert "1-2:1.0" not in pc.drivers()
    pc.door.look()                                                                # for the keyboard, and asks for everything afterward
    assert "1-2:1.0" in pc.drivers()
    pc.write(pc.root / "drivers_autoprobe", "0")
    pc.plug("1-3", DISK)
    pc.door.open()
    assert pc.drivers() == {"1-1:1.0": "usbhid", "1-2:1.0": "usbhid", "1-3:1.0": "usb-storage"}


def test_what_the_administrator_switches_off_with_the_pc_unlocked_stays_off_at_a_stop(pc, monkeypatch):
    pc.door.close()
    pc.door.open()
    pc.plug("1-1", DISK)
    pc.write(pc.root / "devices/1-1:1.0/authorized", "0")
    pc.log.clear()
    monkeypatch.setattr(uw, "watch", uw.stopped)
    monkeypatch.setattr(uw.signal, "signal", lambda *a: None)
    monkeypatch.setattr(uw.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "running\n"}))
    monkeypatch.setattr(uw.sys, "argv", ["x"])
    assert uw.main() == 0 and pc.log == [] and not uw.STATE.exists()


def test_a_device_that_has_just_gone_is_like_no_other(pc):
    assert uw.description(pc.root / "devices/9-9") != uw.description(pc.root / "devices/9-9") and uw.read(pc.root / "devices/9-9/serial") == "" and uw.names(pc.root / "nothing") == []


@pytest.mark.parametrize("abstract", [False, True])
def test_what_systemd_hears(tmp_path, monkeypatch, abstract):
    name = f"tgos-test-{os.getpid()}" if abstract else str(tmp_path / "notify")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
        s.bind("\0" + name if abstract else name)
        s.settimeout(5)
        monkeypatch.setenv("NOTIFY_SOCKET", "@" + name if abstract else name)
        uw.tell_systemd("READY=1")
        assert s.recv(99) == b"READY=1"


@pytest.mark.parametrize("note", ["{", "[]", "{}", '{"buses": [{"known": 7}], "closed": false}', '{"buses": [], "held": [["1-3:1.0", 1]], "known": [[[]]]}'])
def test_with_an_unreadable_note_what_works_goes_on_and_nothing_else_comes_in(pc, note):
    pc.plug("1-1", DISK)
    pc.door.close()
    pc.plug("1-2", DISK)
    pc.door.look()
    uw.STATE.write_text(note)
    door = uw.Door()
    assert door.load() and door.closed and door.held == set()
    door.look()
    pc.plug("1-3", DISK)
    door.look()
    assert pc.drivers() == {"1-1:1.0": "usb-storage", "1-2:1.0": "", "1-3:1.0": ""}
    door.open()
    assert set(pc.drivers().values()) == {"usb-storage"}


def test_what_the_program_asks_about_the_screen(monkeypatch):
    for code, is_open in ((0, True), (1, False), (124, False)):
        monkeypatch.setattr(uw.subprocess, "run", lambda command, **more: type("R", (), {"returncode": code if command == ["/usr/libexec/tgos/tgos-screen-open"] else 99}))
        assert uw.is_open() is is_open


def test_a_hub_that_is_there_is_not_started_again(pc):
    """What is behind it would be gone for a moment, with the disk of an open game."""
    pc.door.remember()
    pc.plug("1-1", HUB)
    pc.close_at_once()
    assert ("devices/1-1:1.0/authorized", "0") not in pc.log and pc.drivers() == {"1-1:1.0": "hub"}


def test_each_part_of_a_device_has_the_watchdogs_whole_time(pc, monkeypatch):
    said = []
    monkeypatch.setattr(uw, "tell_systemd", said.append)
    pc.door.close()
    pc.plug("1-1", ("03",) * 9)
    pc.door.look()
    assert said == ["WATCHDOG=1"] * 9
    for h in parts_for_hid(pc, "1-1"):
        pc.write(pc.hid / "drivers/hid-generic/unbind", h.name)
    said.clear()
    pc.door.look()
    assert said == ["WATCHDOG=1"] * 9 and set(hid_drivers(pc).values()) == {"hid-generic"}


@pytest.mark.parametrize("news, about", [([b"add@/x\0SUBSYSTEM=usb\0"], True), ([b"unbind@/x\0SUBSYSTEM=hid\0"], "locked"), ([b"add@/x\0SUBSYSTEM=pci\0"], True), ([b"add@/x\0SUBSYSTEM=thunderbolt\0"], True), *(([b"add@/x\0SUBSYSTEM=%s\0" % name], True) for name in (b"mmc", b"sdio", b"memstick", b"firewire")), ([b"add@/bus/pci/drivers/x\0SUBSYSTEM=drivers\0"], True), ([b"add@/x\0SUBSYSTEM=usbmisc\0", b"add@/x\0SUBSYSTEM=net\0"], False), ([b"add@/x\0SUBSYSTEM=usb\0X=1\0", b"a\0SUBSYSTEM=net\0"], True),
                                       ([b"change@/x\0SUBSYSTEM=block\0DISK_MEDIA_CHANGE=1\0"], True), ([b"change@/x\0SUBSYSTEM=block\0"], False),
                                       ([OSError(105, "No buffer space available")], True), ([], False)], ids=["usb", "a keyboard that lost its driver", "pci", "thunderbolt", "SD card", "device in the card slot", "memory stick", "FireWire", "a driver", "others", "usb first", "another card", "a disk", "news were lost", "nothing"])
def test_news_from_the_kernel(news, about):
    class News:
        def recv(self, size):
            if not news:
                raise BlockingIOError
            if isinstance(one := news.pop(0), Exception):
                raise one
            return one
    here, there = list(news), news
    news = here
    assert uw.news_of_devices(News(), True) is bool(about) and not news
    news = there
    assert uw.news_of_devices(News(), False) is (about is True) and not news       # with the screen open a HID device that comes and goes is no reason to look, as in a game


def test_the_service():
    unit = dict(re.findall(r"^\[(\w+)\]\n(.*?)(?=^\[|\Z)", UNIT, re.M | re.S))
    assert "DefaultDependencies" not in UNIT and "ExecStop=" not in UNIT and "[Install]" not in UNIT
    # systemd never gives up, and nothing but `release`, which looks at the screen, lets anything in after a failure (D-371).
    assert "StartLimitIntervalSec=0\n" in unit["Unit"] and "OnFailure" not in UNIT and "StartLimitBurst" not in UNIT
    assert "ExecStopPost=/usr/libexec/tgos/tgos-devices-while-locked release\nRestart=on-failure\nRestartSteps=8\nRestartMaxDelaySec=30\n" in unit["Service"]
    assert "KillMode=mixed\n" in unit["Service"]                                 # otherwise a shutdown also ends the question whether it is one, and everything is let in
    assert "OOMPolicy=continue\n" in unit["Service"]                             # otherwise systemd stops the program when memory runs out and one of its helpers is ended, and at a stop everything is let in
    assert "ProtectKernelTunables" not in UNIT and "PrivateNetwork" not in UNIT and "ProtectProc" not in UNIT     # it writes to /sys, hears the kernel's news and looks for the lock screen
    assert int(re.search(r"WatchdogSec=(\d+)min", UNIT)[1]) * 60 > 2 * uw.LOOK + 30
    build = (REPO / "image/build/build.sh").read_text()
    assert "/usr/lib/systemd/system/graphical.target.wants/tgos-devices-while-locked.service\n" in build and "type loginctl pgrep gdbus" in build


class Slots:
    """/sys/bus/pci or /sys/bus/thunderbolt, with what the kernel does there (drivers/base/bus.c and dd.c of Linux 7.3.9). "for" says for each driver which devices it takes."""

    def __init__(self, root: Path, drivers: dict):
        self.root, self.number, self.log, self.takes, self.not_yet = root, 0, [], {}, set()
        (root / "devices").mkdir(parents=True)
        (root / "drivers").mkdir()
        (root / "drivers_autoprobe").write_text("1\n")
        for name, takes in drivers.items():
            self.load(name, takes)

    def load(self, name: str, takes):
        """A driver comes. It looks for devices only with "drivers_autoprobe" at 1."""
        (self.root / "drivers" / name).mkdir()
        self.numbered(self.root / "drivers" / name)
        self.takes[name] = takes
        for d in sorted((self.root / "devices").iterdir()):
            if self.by_itself():
                self.probe(d)

    def unload(self, name: str):
        for d in (self.root / "devices").iterdir():
            if self.drivers()[d.name] == name:
                (d / "driver").unlink()
        (self.root / "drivers" / name / "number").unlink()
        (self.root / "drivers" / name).rmdir()
        del self.takes[name]

    def numbered(self, folder: Path):
        self.number += 1
        (folder / "number").write_text(str(self.number))

    def by_itself(self) -> bool:
        return (self.root / "drivers_autoprobe").read_text().strip() == "1"

    def probe(self, d: Path, only: str = ""):
        if d.name in self.not_yet:                                              # it is announced, and no driver may have it (pci_dev_binding_disallowed)
            return
        for name, takes in self.takes.items():
            if not (d / "driver").is_symlink() and only in ("", name) and takes(json.loads((d / "all").read_text())):
                (d / "driver").symlink_to(self.root / "drivers" / name)

    def plug(self, name: str, **says):
        d = self.root / "devices" / name
        d.mkdir()
        self.numbered(d)
        (d / "all").write_text(json.dumps(says))
        for f, text in says.items():
            (d / f).write_text(text + "\n")
        if self.by_itself():
            self.probe(d)

    def pull(self, name: str):
        for f in (d := self.root / "devices" / name).iterdir():
            f.unlink()
        d.rmdir()

    def write(self, path: Path, value: str) -> bool:
        where = path.relative_to(self.root).as_posix()
        self.log.append((where, value))
        if where == "drivers_autoprobe":
            path.write_text(value + "\n")
        elif where == "drivers_probe":
            self.probe(self.root / "devices" / value)
        elif where.endswith("/bind"):
            assert where.startswith("drivers/")
            self.probe(self.root / "devices" / value, where.split("/")[1])
        elif where == f"devices/{value}/driver/unbind":
            (path.parent).unlink()
        elif where.endswith("/uevent"):
            assert value == "add"
        else:
            raise AssertionError(where)
        return True

    def drivers(self) -> dict:
        return {d.name: (d / "driver").readlink().name if (d / "driver").is_symlink() else "" for d in sorted((self.root / "devices").iterdir())}


def pci(kind: str, ids: str = "0x1234 0x0001") -> dict:
    vendor, _, device = ids.partition(" ")
    return {"vendor": vendor, "device": device, "subsystem_vendor": "0x1", "subsystem_device": "0x2", "revision": "0x00", "class": kind}


SSD, NET, PORT, USB3, CARD = pci("0x010802"), pci("0x020000", "0x8086 0x10d3"), pci("0x060400"), pci("0x0c0330"), pci("0x030000", "0x1002 0x7550")


@pytest.fixture
def slots(tmp_path, monkeypatch):
    is_a = lambda *kinds: lambda says: says["class"].startswith(kinds)
    k = Slots(tmp_path / "pci", {"nvme": is_a("0x0108"), "e1000e": lambda says: says["vendor"] == "0x8086", "pcieport": is_a("0x0604"), "xhci_hcd": is_a("0x0c03"), "amdgpu": is_a("0x03"), "greedy": lambda says: says["vendor"] == "0x6666"})
    monkeypatch.setattr(uw, "BUSES", tmp_path)
    monkeypatch.setattr(uw, "write", k.write)
    monkeypatch.setattr(uw, "which", lambda one: (one.name, int(uw.read(one / "number") or 0)))
    k.plug("0000:01:00.0", **CARD)
    k.plug("0000:02:00.0", **NET)
    k.bus = uw.Bus("pci")
    k.bus.remember()
    return k


def test_pci_with_the_screen_open_nothing_changes(slots):
    slots.plug("0000:05:00.0", **SSD)
    slots.bus.remember()
    assert slots.drivers() == {"0000:01:00.0": "amdgpu", "0000:02:00.0": "e1000e", "0000:05:00.0": "nvme"} and slots.log == []


def test_pci_what_comes_waits_and_what_is_there_goes_on(slots, capsys):
    slots.bus.look()
    slots.plug("0000:04:00.0", **PORT)
    slots.plug("0000:05:00.0", **SSD)
    slots.plug("0000:06:00.0", **USB3)
    slots.plug("0000:07:00.0", **{**USB3, "vendor": "0x6666"})
    for _ in range(3):
        slots.bus.look()
    assert slots.drivers() == {"0000:01:00.0": "amdgpu", "0000:02:00.0": "e1000e", "0000:04:00.0": "pcieport", "0000:05:00.0": "", "0000:06:00.0": "xhci_hcd", "0000:07:00.0": "xhci_hcd"}
    slots.bus.open()
    assert slots.drivers()["0000:05:00.0"] == "nvme" and slots.by_itself()
    assert capsys.readouterr().out.count("0000:05:00.0") == 1
    slots.plug("0000:08:00.0", **SSD)
    assert slots.drivers()["0000:08:00.0"] == "nvme"


def test_pci_a_device_that_no_driver_may_have_yet_gets_it_a_moment_later(slots, monkeypatch):
    """The kernel says that a device is there before it lets a driver have it."""
    now = 100.0
    monkeypatch.setattr(uw.time, "monotonic", lambda: now)
    names = "0000:02:00.0", "0000:04:00.0", "0000:05:00.0", "0000:06:00.0"
    slots.bus.look()
    slots.pull("0000:02:00.0")
    slots.not_yet = set(names)
    for name, says in zip(names, (NET, PORT, SSD, USB3)):
        slots.plug(name, **says)
    slots.bus.look()
    assert [slots.drivers()[n] for n in names] == ["", "", "", ""]
    slots.not_yet = set()
    slots.bus.look()
    assert [slots.drivers()[n] for n in names] == ["e1000e", "pcieport", "", "xhci_hcd"]
    slots.pull("0000:02:00.0")
    slots.not_yet = {"0000:02:00.0"}
    slots.plug("0000:02:00.0", **NET)
    slots.bus.look()
    slots.not_yet, now = set(), now + uw.LATE
    slots.bus.look()                                                            # its driver may fail at it, which can take seconds: not again and again
    assert slots.drivers()["0000:02:00.0"] == ""
    slots.bus.open()
    assert [slots.drivers()[n] for n in names] == ["e1000e", "pcieport", "nvme", "xhci_hcd"]


@pytest.mark.parametrize("known", [True, False])
def test_pci_nothing_at_a_new_usb_controller_gets_in_before_the_next_device_is_looked_at(slots, monkeypatch, known):
    """The kernel looks for what is plugged in at a new controller while the program goes on with the next device, which may take seconds."""
    monkeypatch.setattr(uw, "by_default", lambda value: slots.log.append(("new USB parts", value)))
    dock = {"0000:06:00.0": USB3, "0000:07:00.0": PORT, "0000:08:00.0": NET}
    if known:
        for name, says in dock.items():
            slots.plug(name, **says)
        slots.bus.remember()
        for name in dock:
            slots.pull(name)
    slots.bus.look()
    for name, says in dock.items():
        slots.plug(name, **says)
    slots.log.clear()
    slots.bus.look()
    its = next(n for n, (where, value) in enumerate(slots.log) if value == "0000:06:00.0")
    assert slots.log[its + 1] == ("new USB parts", "0") and slots.drivers()["0000:07:00.0"] == "pcieport" and slots.drivers()["0000:06:00.0"] == "xhci_hcd"
    slots.log.clear()
    slots.bus.look()
    assert ("new USB parts", "0") not in slots.log


def test_pci_usb_controllers_of_every_age_work(slots, monkeypatch):
    """The one of the first kind here is taken by a driver of its own (xhci-pci-renesas), as Linux does it with two models."""
    slots.load("xhci-pci-renesas", lambda says: says["vendor"] == "0x1912")
    xhci = slots.takes["xhci_hcd"]
    slots.takes["xhci_hcd"] = lambda says: xhci(says) and says["class"] == "0x0c0330" and says["vendor"] != "0x1912"
    for name, kind in (("uhci_hcd", "0x0c0300"), ("ohci-pci", "0x0c0310"), ("ehci-pci", "0x0c0320")):
        slots.load(name, lambda says, kind=kind: says["class"] == kind)
    slots.bus.remember()
    slots.bus.look()
    kinds = {"0000:05:00.0": pci("0x0c0330", "0x1912 0x0014"), "0000:05:00.1": pci("0x0c0300"), "0000:05:00.2": pci("0x0c0310"), "0000:05:00.3": pci("0x0c0320"), "0000:06:00.0": USB3}
    for name, says in kinds.items():
        slots.plug(name, **says)
    monkeypatch.setattr(uw, "by_default", lambda value: slots.log.append(("new USB parts", value)))
    slots.log.clear()
    slots.bus.look()
    assert slots.log.count(("new USB parts", "0")) == 5 and [slots.drivers()[n] for n in kinds] == ["xhci-pci-renesas", "uhci_hcd", "ohci-pci", "ehci-pci", "xhci_hcd"]
    slots.log.clear()
    slots.bus.look()
    assert slots.log == [("drivers_autoprobe", "0")]                             # nobody's keyboard goes away again


def test_which_buses_it_looks_at():
    assert [b.path.name for b in uw.Door().buses] == ["pci", "thunderbolt", "mmc", "sdio", "memstick", "firewire"]


@pytest.mark.parametrize("bus, what", [("pci", w) for w in ("vendor", "device", "subsystem_vendor", "subsystem_device", "revision", "class")] + [("thunderbolt", w) for w in ("unique_id", "../unique_id", "vendor", "device", "key", "prtcid")]
                         + [("mmc", w) for w in ("cid", "csd", "type")] + [("sdio", w) for w in ("vendor", "device", "class", "../cid")] + [("memstick", w) for w in ("type", "category", "class")]
                         + [("firewire", w) for w in ("guid", "../guid", "vendor", "model", "specifier_id", "version")])
def test_a_device_that_differs_in_one_thing_is_another_one(tmp_path, monkeypatch, bus, what):
    monkeypatch.setattr(uw, "BUSES", tmp_path)
    d = tmp_path / bus / "devices/above/one"
    d.mkdir(parents=True)
    for f in ("unique_id", "cid", "guid"):
        (d.parent / f).write_text("0x1\n")
    first = uw.Bus(bus).description(d)
    (d / what).write_text("0x2\n")
    assert uw.Bus(bus).description(d) != first


def test_pci_at_the_unlocking_udev_hears_of_what_has_no_driver_yet(slots, monkeypatch):
    """NVIDIA's driver does not stay when it finds no device, so it was not there anymore when the PC was unlocked."""
    slots.takes["amdgpu"] = lambda says: says["vendor"] == "0x1002"
    slots.bus.look()
    slots.plug("0000:03:00.0", **pci("0x030000", "0x10de 0x2684"))
    slots.plug("0000:05:00.0", **SSD)
    slots.bus.look()
    said = []
    monkeypatch.setattr(uw, "tell_systemd", said.append)
    slots.bus.open()
    assert [where for where, value in slots.log if value == "add"] == ["devices/0000:03:00.0/uevent"] and said == ["WATCHDOG=1"] * 2
    slots.load("nvidia", lambda says: says["vendor"] == "0x10de")
    assert slots.drivers()["0000:03:00.0"] == "nvidia"


def test_pci_a_device_that_comes_in_the_moment_of_the_locking_gets_its_driver(slots, monkeypatch):
    """The kernel says that the devices of a dock are there, and gives them their drivers one after the other. The PC is locked in the middle of that."""
    now = 100.0
    monkeypatch.setattr(uw.time, "monotonic", lambda: now)
    slots.not_yet = {"0000:05:00.0"}
    slots.plug("0000:05:00.0", **SSD)
    slots.bus.remember()
    now += 1
    slots.bus.remember()
    slots.bus.look()
    slots.bus.look()
    note = json.loads(json.dumps(slots.bus.note()))
    slots.not_yet = set()
    slots.bus.look()
    assert slots.drivers()["0000:05:00.0"] == "nvme"
    (slots.root / "devices/0000:05:00.0/driver").unlink()
    slots.write(slots.root / "drivers_autoprobe", "0")
    slots.bus = uw.Bus("pci")                                                   # the same when the program died meanwhile
    slots.bus.take(note)
    slots.bus.look()
    assert slots.drivers()["0000:05:00.0"] == "nvme"
    (slots.root / "devices/0000:05:00.0/driver").unlink()
    now += uw.LATE
    slots.bus.look()
    assert slots.drivers()["0000:05:00.0"] == ""
    slots.bus.open()
    assert slots.drivers()["0000:05:00.0"] == "nvme"
    (slots.root / "devices/0000:05:00.0/driver").unlink()                       # taken away with the PC open, and long after it came
    slots.bus.remember()
    slots.bus.look()
    slots.bus.open()
    assert slots.drivers()["0000:05:00.0"] == ""


def test_pci_a_driver_that_fails_slowly_is_asked_once(slots, monkeypatch):
    """Whoever unlocks the PC would have to wait for each try, and so would the keyboard at the same dock."""
    now, asked, said = 100.0, [], []
    write = slots.write

    def slowly(path, value):
        nonlocal now
        if value == "0000:02:00.0":
            asked.append(path.name)
            now += 12
            return True
        if value == "0000:06:00.0":
            asked.append("USB controller")
        return write(path, value)
    monkeypatch.setattr(uw.time, "monotonic", lambda: now)
    monkeypatch.setattr(uw, "tell_systemd", said.append)
    slots.bus.look()
    slots.pull("0000:02:00.0")
    slots.plug("0000:02:00.0", **NET)
    slots.plug("0000:06:00.0", **USB3)
    slots.log.clear()
    monkeypatch.setattr(uw, "write", slowly)
    slots.bus.look()
    assert asked == ["USB controller", "drivers_probe"] and said == ["WATCHDOG=1"] and slots.drivers()["0000:06:00.0"] == "xhci_hcd"
    for _ in range(3):
        slots.bus.look()
    assert asked == ["USB controller", "drivers_probe"]


def test_pci_a_driver_that_is_taken_away_just_after_the_device_came_stays_away(slots):
    slots.not_yet = {"0000:05:00.0"}
    slots.plug("0000:05:00.0", **SSD)
    slots.bus.remember()
    slots.not_yet = set()
    slots.write(slots.root / "drivers_probe", "0000:05:00.0")
    slots.bus.remember()                                                        # the kernel says that it has a driver now
    (slots.root / "devices/0000:05:00.0/driver").unlink()
    slots.bus.remember()
    slots.bus.look()
    slots.bus.open()
    assert slots.drivers()["0000:05:00.0"] == ""


def test_pci_after_a_new_start_of_the_program_the_moment_of_the_locking_is_no_other(slots):
    note = json.loads(json.dumps(slots.bus.note()))
    slots.bus = uw.Bus("pci")
    slots.bus.take(note)
    slots.not_yet = {"0000:05:00.0"}
    slots.plug("0000:05:00.0", **SSD)
    slots.bus.remember()
    slots.bus.look()
    slots.not_yet = set()
    slots.bus.look()
    assert slots.drivers()["0000:05:00.0"] == "nvme"


def test_pci_what_was_there_comes_back(slots):
    slots.bus.look()
    slots.pull("0000:02:00.0")
    slots.bus.look()
    assert {name for name, _ in slots.bus.passed} == {"0000:01:00.0"}
    slots.plug("0000:02:00.0", **NET)
    slots.bus.look()
    assert slots.drivers()["0000:02:00.0"] == "e1000e"
    slots.pull("0000:02:00.0")
    slots.plug("0000:02:00.0", **{**NET, "subsystem_device": "0x9"})
    slots.bus.look()
    assert slots.drivers()["0000:02:00.0"] == ""


def test_pci_what_came_in_a_sleep_that_began_with_the_locking_loses_its_driver(slots, capsys):
    slots.plug("0000:05:00.0", **SSD)
    slots.plug("0000:06:00.0", **{**USB3, "vendor": "0x6666"})
    (slots.root / "devices/0000:06:00.0/driver").unlink()
    (slots.root / "devices/0000:06:00.0/driver").symlink_to(slots.root / "drivers/greedy")
    slots.bus.look()
    slots.bus.look()
    assert slots.drivers() == {"0000:01:00.0": "amdgpu", "0000:02:00.0": "e1000e", "0000:05:00.0": "", "0000:06:00.0": "xhci_hcd"}
    assert sorted(re.findall(r"^(\S+) \(.*\) has no driver anymore", capsys.readouterr().out, re.M)) == ["0000:05:00.0", "0000:06:00.0"]
    slots.bus.open()
    assert slots.drivers()["0000:05:00.0"] == "nvme"


def test_pci_a_driver_that_is_loaded_while_the_pc_is_locked_gets_the_devices_that_were_there(slots):
    """Some people take their Wi-Fi's driver out before each sleep and load it again after it, when the lock screen is there."""
    slots.bus.look()
    slots.plug("0000:05:00.0", **{**NET, "revision": "0x07"})
    net = slots.takes["e1000e"]
    slots.unload("e1000e")
    slots.bus.look()
    slots.load("e1000e", net)
    assert slots.drivers()["0000:02:00.0"] == ""
    slots.log.clear()
    slots.bus.look()
    assert slots.drivers() == {"0000:01:00.0": "amdgpu", "0000:02:00.0": "e1000e", "0000:05:00.0": ""}
    assert slots.log == [("drivers_autoprobe", "0"), ("drivers/e1000e/bind", "0000:02:00.0")]
    (slots.root / "devices/0000:02:00.0/driver").unlink()
    slots.bus.look()                                                            # only once: whoever takes it away now wants it so
    assert slots.drivers()["0000:02:00.0"] == ""


def test_pci_a_device_without_a_driver_is_left_alone(slots):
    """Whoever took the driver away wants it so, for a VM for example."""
    (slots.root / "devices/0000:01:00.0/driver").unlink()
    slots.bus.remember()
    slots.bus.look()
    slots.load("another", lambda says: False)
    slots.bus.look()
    assert slots.drivers()["0000:01:00.0"] == ""
    slots.bus.open()
    slots.bus.remember()
    assert slots.drivers()["0000:01:00.0"] == ""


def test_pci_with_an_unreadable_note_the_devices_of_the_pc_keep_their_drivers(slots, tmp_path, monkeypatch):
    monkeypatch.setattr(uw, "STATE", tmp_path / "state")
    monkeypatch.setattr(uw, "USB", tmp_path / "usb")
    monkeypatch.setattr(uw, "write", lambda path, value: slots.write(path, value) if path.is_relative_to(slots.root) else True)
    slots.bus.look()
    slots.plug("0000:05:00.0", **SSD)
    slots.plug("0000:07:00.0", **SSD)
    uw.STATE.write_text("{")
    door = uw.Door()
    assert door.load() and door.closed
    slots.pull("0000:05:00.0")
    slots.plug("0000:05:00.0", **SSD)
    slots.plug("0000:06:00.0", **SSD)
    door.look()
    assert slots.drivers() == {"0000:01:00.0": "amdgpu", "0000:02:00.0": "e1000e", "0000:05:00.0": "", "0000:06:00.0": "", "0000:07:00.0": ""}
    door.open()
    assert "" not in slots.drivers().values()


def test_pci_is_in_the_note(slots, tmp_path, monkeypatch):
    """A new run of the program after an end in the middle knows what was there and what came."""
    monkeypatch.setattr(uw, "STATE", tmp_path / "run/state")
    monkeypatch.setattr(uw, "USB", tmp_path / "usb")
    monkeypatch.setattr(uw, "write", lambda path, value: slots.write(path, value) if path.is_relative_to(slots.root) else True)
    door = uw.Door()
    (slots.root / "devices/0000:01:00.0/driver").unlink()                       # as the administrator wants it
    door.remember()
    door.close()
    slots.plug("0000:05:00.0", **SSD)
    slots.pull("0000:02:00.0")
    slots.plug("0000:02:00.0", **NET)
    door = uw.Door()
    assert door.load() and door.closed
    door.look()
    assert slots.drivers() == {"0000:01:00.0": "", "0000:02:00.0": "e1000e", "0000:05:00.0": ""} and not slots.by_itself()
    door.open()
    assert slots.drivers()["0000:01:00.0"] == ""
    assert slots.drivers()["0000:05:00.0"] == "nvme" and slots.by_itself()
    slots.plug("0000:06:00.0", **SSD)
    door.remember()
    door.close()
    slots.pull("0000:06:00.0")
    slots.plug("0000:06:00.0", **SSD)
    door.look()
    assert slots.drivers()["0000:06:00.0"] == "nvme"


def test_at_the_locking_usb_is_closed_before_a_slow_driver_of_another_device_starts(pc, monkeypatch):
    """The PC is locked just after a graphics card was plugged in, and the first look gives the card its driver, which takes seconds. A disk that is plugged in at USB meanwhile waits."""
    card = Slots(pc.root.parent / "pci", {"amdgpu": lambda says: True})

    def write(path, value):
        if not path.is_relative_to(card.root):
            return pc.write(path, value)
        if path.name == "drivers_probe":
            pc.plug("1-1", DISK)
        return card.write(path, value)
    monkeypatch.setattr(uw, "write", write)
    pc.door.remember()
    card.not_yet.add("0000:05:00.0")
    card.plug("0000:05:00.0", **pci("0x030000"))
    pc.door.remember()
    card.not_yet.clear()
    pc.close_at_once()
    assert card.drivers() == {"0000:05:00.0": "amdgpu"} and pc.drivers() == {"1-1:1.0": ""} and ("1-1:1.0", "usb-storage") not in pc.had
    pc.door.open()
    assert pc.drivers() == {"1-1:1.0": "usb-storage"}


def test_at_the_unlocking_usb_comes_first_and_new_controllers_stay_open(slots, tmp_path, monkeypatch):
    """A graphics card's driver may take seconds. And a USB controller that found no driver before gets it now."""
    log = []
    monkeypatch.setattr(uw, "STATE", tmp_path / "run/state")
    monkeypatch.setattr(uw, "USB", tmp_path / "usb")
    monkeypatch.setattr(uw, "write", lambda path, value: log.append((path.name, value)) or (slots.write(path, value) if path.is_relative_to(slots.root) else True))
    monkeypatch.setattr(uw, "by_default", lambda value: log.append(("new USB parts", value)))
    door = uw.Door()
    door.remember()
    door.close()
    xhci = slots.takes.pop("xhci_hcd")
    slots.plug("0000:06:00.0", **USB3)
    door.look()
    slots.takes["xhci_hcd"] = xhci
    log.clear()
    door.open()
    assert log[0] == ("new USB parts", "1") and log[1:3] == [("drivers_autoprobe", "1"), ("drivers_autoprobe", "1")] and slots.drivers()["0000:06:00.0"] == "xhci_hcd"
    assert [value for what, value in log if what == "new USB parts"] == ["1", "0", "1"]


@pytest.mark.parametrize("seed", range(int(os.environ.get("TGOS_PCI_PCS", 60))))
def test_pci_devices_that_come_and_go_in_the_middle(slots, monkeypatch, seed):
    """Between any two writes of the program a device comes, leaves, or may have its driver only now, and the program may end. The PC is locked and unlocked at any moment. A device that somebody saw working works again within 30
    seconds, everything works after the unlocking, and nothing else ever has a driver while the PC is locked but bridges and USB controllers with their own."""
    chance, now, locked, note, seen, came, busy = random.Random(seed), 100.0, False, slots.bus.note(), set(), {}, False
    kinds = [SSD, {**SSD, "device": "0x0002"}, NET, PORT, USB3, CARD, {**USB3, "vendor": "0x6666"}]
    monkeypatch.setattr(uw.time, "monotonic", lambda: now)
    write = slots.write

    def may_have_drivers(*those) -> None:
        for one in those:
            slots.not_yet.discard(one)
            if slots.by_itself():
                slots.probe(slots.root / "devices" / one)

    def world() -> None:
        name, here = f"0000:0{chance.randint(3, 8)}:00.0", slots.drivers()
        if slots.not_yet and chance.random() < 0.5:
            may_have_drivers(chance.choice(sorted(slots.not_yet)))
        elif name not in here:
            slots.not_yet.add(name)
            slots.plug(name, **chance.choice(kinds))
            came[name] = now
        elif chance.random() < 0.3:
            slots.not_yet.discard(name)
            slots.pull(name)

    def meanwhile(path, value):
        if busy and chance.random() < 0.03:
            raise Killed
        if chance.random() < 0.3:
            world()
        try:
            return write(path, value)
        except FileNotFoundError:                                               # it has left
            return False

    def does(*what) -> None:
        nonlocal busy, note
        for _ in range(9):
            try:
                busy = _ < 8
                for one in what:
                    getattr(slots.bus, one)()
                note = json.loads(json.dumps(slots.bus.note()))
                return
            except Killed:
                slots.bus = uw.Bus("pci")
                slots.bus.take(note)
            finally:
                busy = False
    def nothing_new_has_a_driver() -> None:
        for name, has in slots.drivers().items():
            d = slots.root / "devices" / name
            assert slots.bus.description(d) in seen or name not in came or has in ("", {"0x060400": "pcieport", "0x0c0330": "xhci_hcd"}.get(uw.read(d / "class"))), name
    monkeypatch.setattr(uw, "write", meanwhile)
    for _ in range(40):
        now += chance.choice([0, 0.1, 1, 7])
        may_have_drivers(*(one for one in sorted(slots.not_yet) if now > came[one] + 10))
        if chance.random() < 0.6:
            world()
        if chance.random() < 0.2:
            does(*(("open", "remember") if locked else ("look",)))
            locked = not locked
        does("look" if locked else "remember")
        if not locked:
            seen |= {slots.bus.description(d) for d in slots.bus.devices()}
        else:
            nothing_new_has_a_driver()
    monkeypatch.setattr(uw, "write", write)
    may_have_drivers(*sorted(slots.not_yet))
    does("look")
    nothing_new_has_a_driver()
    for name, has in slots.drivers().items():
        kind = uw.read(slots.root / "devices" / name / "class")
        assert has or now >= came[name] + uw.LATE or not kind.startswith(("0x0604", "0x0c03")) and slots.bus.description(slots.root / "devices" / name) not in seen, name
    does("open")
    assert "" not in slots.drivers().values()


def test_another_pc_at_a_thunderbolt_cable(tmp_path, monkeypatch):
    k = Slots(tmp_path / "thunderbolt", {"thunderbolt-net": lambda says: says.get("key") == "network"})
    monkeypatch.setattr(uw, "BUSES", tmp_path)
    monkeypatch.setattr(uw, "write", k.write)
    monkeypatch.setattr(uw, "which", lambda one: (one.name, int(uw.read(one / "number") or 0)))
    bus = uw.Bus("thunderbolt")
    k.plug("0-1", unique_id="one")
    k.plug("0-1.0", key="network", prtcid="1")
    bus.remember()
    bus.look()
    k.plug("0-3.0", key="network", prtcid="1")
    bus.look()
    assert k.drivers() == {"0-1": "", "0-1.0": "thunderbolt-net", "0-3.0": ""}
    bus.open()
    assert k.drivers()["0-3.0"] == "thunderbolt-net"


@pytest.mark.parametrize("name", uw.Bus.SAYS)
def test_nothing_that_a_device_says_ends_the_program(tmp_path, monkeypatch, name):
    """A PC at the other end of a Thunderbolt cable, for example, names its services itself, and as far as we know the kernel passes on bytes that are no text (`key`). The program ended at them, again and again, and then everything was let in
    while the PC was locked (KI-412)."""
    k = Slots(tmp_path / name, {"any": lambda says: True})
    monkeypatch.setattr(uw, "BUSES", tmp_path)
    monkeypatch.setattr(uw, "write", k.write)
    monkeypatch.setattr(uw, "which", lambda one: (one.name, int(uw.read(one / "number") or 0)))
    bus = uw.Bus(name)
    bus.remember()
    bus.look()
    files = [f for f in uw.Bus.SAYS[name] if "/" not in f]
    for number, says in enumerate((b"network\n", b"\xff\xfe\xa0net\n", bytes(range(256)))):                 # the first one shows that such a device waits at all
        k.plug(f"0-1.{number}", **dict.fromkeys(files, "x"))
        for f in files:
            (k.root / f"devices/0-1.{number}" / f).write_bytes(says)
        bus.look()
        assert set(k.drivers().values()) == {""} and len(k.drivers()) == number + 1
    bus.open()
    bus.remember()
    assert set(k.drivers().values()) == {"any"}
    bus.look()
    k.pull("0-1.1")
    k.plug("0-1.1", **dict.fromkeys(files, "x"))
    for f in files:
        (k.root / "devices/0-1.1" / f).write_bytes(b"\xff\xfe\xa1net\n")
    bus.look()
    assert k.drivers()["0-1.1"] == ""                                             # one other byte is another device


def test_an_sd_card_that_comes_back_works_and_another_one_waits(tmp_path, monkeypatch):
    """The card itself chooses the number in its name, and may choose another one each time (mmc_send_relative_addr)."""
    k = Slots(tmp_path / "mmc", {"mmcblk": lambda says: says["type"] == "SD"})
    monkeypatch.setattr(uw, "BUSES", tmp_path)
    monkeypatch.setattr(uw, "write", k.write)
    monkeypatch.setattr(uw, "which", lambda one: (one.name, int(uw.read(one / "number") or 0)))
    bus, mine = uw.Bus("mmc"), {"type": "SD", "cid": "03534453", "csd": "400e0032"}
    bus.remember()                                                              # nothing was ever in the slot
    k.plug("mmc0:59b4", **mine)
    bus.remember()
    bus.look()
    k.pull("mmc0:59b4")
    bus.look()
    k.plug("mmc0:aaaa", **mine)
    bus.look()
    assert k.drivers() == {"mmc0:aaaa": "mmcblk"}
    k.pull("mmc0:aaaa")
    k.plug("mmc0:aaaa", **mine | {"cid": "1b534d45"})
    k.plug("mmc1:59b4", **mine)                                                 # in the PC's other slot
    bus.look()
    assert k.drivers() == {"mmc0:aaaa": "", "mmc1:59b4": ""}
    bus.open()
    assert k.drivers() == {"mmc0:aaaa": "mmcblk", "mmc1:59b4": "mmcblk"}


def test_a_device_in_the_card_slot_and_one_at_firewire_wait(tmp_path, monkeypatch):
    monkeypatch.setattr(uw, "BUSES", tmp_path)
    monkeypatch.setattr(uw, "which", lambda one: (one.name, int(uw.read(one / "number") or 0)))
    for name, driver, there, back, new, says in (("sdio", "brcmfmac", "mmc0:0001:1", "mmc0:0007:1", "mmc1:0001:1", {"vendor": "0x02d0", "device": "0x4345", "class": "0x00"}),
                                                 ("firewire", "firewire_sbp2", "fw1.0", "fw3.0", "fw4.0", {"vendor": "0x001"})):
        k = Slots(tmp_path / name, {driver: lambda says: True})
        monkeypatch.setattr(uw, "write", k.write)
        bus = uw.Bus(name)
        k.plug(there, **says)
        bus.remember()
        bus.look()
        k.pull(there)
        bus.look()
        k.plug(back, **says)
        k.plug(new, **says | {"vendor": "0x666"})
        bus.look()
        assert k.drivers() == {back: driver, new: ""}, name
        bus.open()
        assert k.drivers() == {back: driver, new: driver}, name


def test_the_list_of_known_pci_devices_has_an_end(slots):
    slots.bus.known = {(str(n),) for n in range(1000)}
    slots.bus.remember()
    assert {name for name, *_ in slots.bus.known} == {"0000:01:00.0", "0000:02:00.0"}


class Readers:
    """Card readers that are disks to the kernel, and DVD drives (block/disk-events.c, drivers/scsi/sd.c). "inside" is what is in them, and "known" what the kernel found when it asked last. The size and udev's note follow when udev has
    opened the disk, which it may do late."""

    def __init__(self, pc, media, disks, discs):
        self.pc, self.media, self.disks, self.discs = pc, media, disks, discs
        self.inside, self.known, self.log, self.news, self.udev_is_busy = {}, {}, [], set(), False
        discs.mkdir()
        (discs / "b8:4").write_text("E:ID_CDROM=1\nE:ID_CDROM_DVD=1\n")
        media.write_text("2000\n")
        for n, (name, what) in enumerate({"nvme0n1": "", "sda": "", "sdb": "media_change", "sdc": "media_change", "sr0": "media_change eject_request", "loop0": "media_change"}.items()):
            (disks / name).mkdir(parents=True)
            for file, text in {"events": what, "events_poll_msecs": "-1", "size": "0" if name[:3] in ("sdb", "sdc") else "2097151", "diskseq": str(n + 1), "dev": f"8:{n}"}.items():
                (disks / name / file).write_text(text + "\n")

    def own(self, name: str) -> str:
        return uw.read(self.disks / name / "events_poll_msecs")

    def size(self, name: str) -> str:
        return uw.read(self.disks / name / "size")

    def says_changed(self, name: str) -> None:
        """What a reader may also say with the same card in it, as after a sleep. The kernel counts it."""
        (self.disks / name / "diskseq").write_text(str(int(uw.read(self.disks / name / "diskseq")) + 10) + "\n")
        self.news.add(name)

    def ask(self, name: str) -> None:
        if (now := self.inside.get(name)) != self.known.get(name):
            self.known[name] = now
            self.says_changed(name)
        self.udev() if not self.udev_is_busy else None

    def udev(self) -> None:
        for name in self.news:
            if name == "sr0":
                (self.discs / "b8:4").write_text("E:ID_CDROM=1\nE:ID_CDROM_DVD=1\n" + "E:ID_CDROM_MEDIA=1\n" * bool(self.known.get(name)))
            else:
                (self.disks / name / "size").write_text(("8192" if self.known.get(name) else "0") + "\n")
        self.news.clear()

    def somebody_presses_eject(self) -> None:
        """udev then writes its note without looking at the disc (60-cdrom_id.rules), and the drive may not open."""
        (self.discs / "b8:4").write_text("E:ID_CDROM=1\n")
        self.pc.door.look() if self.pc.door.closed else None

    def two_seconds(self) -> None:
        """The kernel asks whom it asks, and the program looks at the news of it and once more."""
        for name in ("sdb", "sdc", "sr0"):
            if (self.own(name) if self.own(name) != "-1" else uw.read(self.media)) not in ("0", ""):
                self.ask(name)
        self.pc.door.look() if self.pc.door.closed else None

    def put(self, name: str, what: str | None) -> None:
        self.inside[name] = what
        self.two_seconds()

    def write(self, path, value) -> bool:
        if path == self.media or path.is_relative_to(self.disks):
            self.log.append((path.parent.name if path != self.media else "all", value))
            if not path.exists():
                return False
            path.write_text(value + "\n")
            for name in ("sdb", "sdc", "sr0") if path == self.media else (path.parent.name,):
                self.ask(name)                                                    # each write makes the kernel ask once
            return True
        return self.pc.write(path, value)


@pytest.fixture
def readers(pc, monkeypatch):
    r = Readers(pc, uw.MEDIA, uw.DISKS, uw.DISCS)
    monkeypatch.setattr(uw, "write", r.write)
    return r


def test_an_empty_card_reader_is_not_asked_while_the_pc_is_locked(readers):
    door = readers.pc.door
    door.close()
    assert readers.log == [("all", "0")]
    for name in ("sdb", "sdc", "sr0"):
        readers.put(name, "new")
        readers.pc.door.look()
    assert readers.size("sdb") == readers.size("sdc") == "0" and not readers.known and readers.log == [("all", "0")]
    door.open()
    assert readers.known == {"sdb": "new", "sdc": "new", "sr0": "new"} and readers.log == [("all", "0"), ("all", "2000")]


@pytest.mark.parametrize("name, often", [("sdb", "499"), ("sr0", "1999")])
@pytest.mark.parametrize("ends", [False, True], ids=["it goes on", "it is killed"])
def test_a_card_that_a_program_uses_is_asked_for_until_it_is_gone(readers, capsys, name, often, ends):
    """Else the program would write what belongs on the first card onto the next one: the kernel would only see that there is a card, as before."""
    def killed():
        if ends:
            readers.pc.door = uw.Door()
            assert readers.pc.door.load() and readers.pc.door.closed
            readers.pc.door.look()
    readers.put(name, "in use")
    readers.pc.door.close()
    assert readers.log == [(name, often), ("all", "0")]                           # first the one, so that there is no moment in which it is not asked
    killed()
    readers.two_seconds()
    assert readers.own(name) == often and len(readers.log) == 2
    readers.put(name, None)
    assert readers.known[name] is None and readers.own(name) == "-1" and f"{name}: empty. " in capsys.readouterr().out
    killed()
    readers.put(name, "new")
    killed()
    readers.two_seconds()
    assert readers.known[name] is None and len(readers.log) == 3                  # another write would have found the new one
    readers.pc.door.open()
    assert readers.known[name] == "new" and readers.own(name) == "-1" and uw.read(readers.media) == "2000"
    readers.pc.door.close()
    assert readers.own(name) == often
    readers.pc.door.open()
    assert readers.own(name) == "-1"
    readers.put(name, None)
    del readers.log[:]
    readers.pc.door.close()
    assert readers.log == [("all", "0")]                                          # what was in it at the last locking counts no more


@pytest.mark.parametrize("name, often", [("sdb", "499"), ("sr0", "1999")])
def test_a_reader_that_says_changed_with_the_same_card_in_it_is_still_asked(readers, name, often):
    """The first repair took this for "the card is gone", and asked no more. Then somebody could swap the card in use unseen."""
    readers.put(name, "in use")
    readers.pc.door.close()
    readers.says_changed(name)
    readers.pc.door.look()
    readers.two_seconds()
    assert readers.own(name) == often
    readers.put(name, None)
    assert readers.known[name] is None and readers.own(name) == "-1"


@pytest.mark.parametrize("before", [True, False])
def test_a_disc_that_does_not_come_out_is_still_asked_for(readers, before):
    readers.put("sr0", "in use")
    readers.somebody_presses_eject() if before else None
    readers.pc.door.close()
    readers.somebody_presses_eject() if not before else None
    readers.two_seconds()
    assert readers.own("sr0") == "1999"
    readers.put("sr0", None)
    assert readers.known["sr0"] is None and readers.own("sr0") == "-1"
    readers.put("sr0", "new")
    assert readers.known["sr0"] is None


def test_a_card_that_comes_just_before_the_locking_is_asked_for_too(readers):
    """The kernel finds it because the program switches the question off, and udev opens it after that."""
    readers.inside["sdb"], readers.udev_is_busy = "just before", True
    readers.pc.door.close()
    assert readers.known["sdb"] and readers.size("sdb") == "0" and readers.own("sdb") == "-1"
    readers.udev_is_busy = False
    readers.udev()
    readers.pc.door.look()
    assert readers.own("sdb") == "499"
    readers.put("sdb", None)
    assert readers.known["sdb"] is None


def test_a_reader_that_comes_back_with_its_card_is_asked_for_it(readers):
    """As after a sleep in which it had no power. It is a new disk then, and udev has opened it."""
    readers.pc.door.close()
    readers.inside["sdc"] = readers.known["sdc"] = "in use"
    (readers.disks / "sdc/size").write_text("8192\n")
    readers.pc.door.look()
    assert readers.own("sdc") == "499"


def test_a_reader_that_hangs_holds_up_nothing_but_the_readers(readers, monkeypatch):
    """The kernel lets each of these writes wait for a question that is under way."""
    said = []
    monkeypatch.setattr(uw, "tell_systemd", said.append)

    def write(path, value):
        if path.is_relative_to(readers.disks):
            assert readers.pc.get("devices/usb1/interface_authorized_default") == "0" and readers.pc.drivers()["1-1:1.0"] == "", "a new device got its driver meanwhile"
            assert said[-1] == "WATCHDOG=1"
        said.append(path.name)
        return readers.write(path, value)
    readers.put("sdb", "in use")
    readers.pc.door.remember()
    readers.pc.plug("1-1", DISK)
    monkeypatch.setattr(uw, "write", write)
    readers.pc.close_at_once()
    assert readers.log == [("sdb", "499"), ("all", "0")]


@pytest.mark.parametrize("seed", range(int(os.environ.get("TGOS_READER_PCS", 60))))
def test_cards_that_come_and_go_by_chance(readers, monkeypatch, seed):
    """While the PC is locked nobody swaps a card in use unseen, and nothing is read of a card that comes into an empty reader. Afterward everything is as before."""
    r, program = random.Random(seed), readers.pc
    names = ("sdb", "sdc", "sr0")
    for step in range(60):
        what, name = r.choice(("put", "out", "out", "changed", "eject", "lock", "unlock", "killed", "busy", "nothing")), r.choice(names)
        if what == "put" and not readers.inside.get(name):
            unknown = program.door.closed and not readers.known.get(name) and readers.own(name) == "-1" and uw.read(readers.media) == "0"
            readers.put(name, card := f"card {step}")
            assert readers.known.get(name) != card if unknown else readers.known.get(name) == card, (step, name)
        elif what == "out" and readers.inside.get(name):
            knew = readers.known.get(name)
            readers.udev_is_busy = False
            readers.udev()                                                        # a card that has been in for some seconds
            readers.two_seconds()
            readers.put(name, None)
            assert not readers.known.get(name), (step, name, knew)
        elif what == "changed":
            readers.says_changed(name)
        elif what == "eject" and readers.known.get("sr0") and not readers.news:   # the button of an empty drive says nothing to udev
            readers.somebody_presses_eject()
        elif what == "lock" and not program.door.closed:
            program.door.close()
        elif what == "unlock" and program.door.closed:
            program.door.open()
        elif what == "killed" and program.door.closed:
            program.door = uw.Door()
            assert program.door.load()
            program.door.look()
        elif what == "busy":
            readers.udev_is_busy = not readers.udev_is_busy
        if not readers.udev_is_busy:
            readers.udev()
            program.door.look() if program.door.closed else None                  # it looks again after 1, 2, 4 ... seconds
        if not program.door.closed:
            readers.two_seconds()
            assert {n: readers.known.get(n) for n in names} == {n: readers.inside.get(n) for n in names}
            assert [readers.own(n) for n in names] == ["-1"] * 3 and uw.read(readers.media) == "2000"


@pytest.mark.parametrize("last", [("sdb", "499"), ("all", "0"), ("sdb", "-1"), ("all", "2000")])
def test_the_program_ends_between_two_writes_to_the_card_readers(readers, monkeypatch, last):
    class Killed(BaseException):
        pass

    def write(path, value):
        done = readers.write(path, value)
        if readers.log and readers.log[-1] == last and path in (readers.media, readers.disks / "sdb/events_poll_msecs"):
            raise Killed
        return done
    readers.put("sdb", "in use")
    monkeypatch.setattr(uw, "write", write)
    with pytest.raises(Killed):
        readers.pc.door.close()
        readers.put("sdb", None)
        readers.pc.door.open()
    monkeypatch.setattr(uw, "write", readers.write)
    if last == ("sdb", "-1"):
        readers.inside["sdb"] = "new"                                             # a second write would find it
    readers.pc.door = uw.Door()
    assert readers.pc.door.load() and readers.pc.door.closed
    readers.pc.door.look()
    assert uw.read(readers.media) == "0"
    if last != ("sdb", "-1"):
        readers.put("sdb", None)
    readers.put("sdb", "new")
    assert readers.known["sdb"] is None
    readers.pc.door.open()
    assert readers.known["sdb"] == "new" and readers.own("sdb") == "-1" and uw.read(readers.media) == "2000"


def test_a_card_reader_with_an_interval_of_its_own_keeps_it(readers):
    (readers.disks / "sdb/events_poll_msecs").write_text("7000\n")
    readers.put("sdb", "in use")
    readers.pc.door.close()
    readers.pc.door.open()
    assert readers.own("sdb") == "7000" and [name for name, _ in readers.log] == ["all", "all"]


@pytest.mark.parametrize("there", [True, False])
def test_card_readers_that_are_never_asked_stay_so(readers, there):
    """The PC's administrator may have switched it off, and a kernel may not have the switch."""
    readers.put("sdb", "in use")
    readers.media.write_text("0\n") if there else readers.media.unlink()
    for _ in range(2):
        readers.pc.door.close()
        readers.pc.door.look()
        readers.pc.door.open()
    assert not readers.log and readers.media.exists() == there


@pytest.mark.parametrize("ends", [True, False])
def test_udev_switches_the_question_on_while_the_pc_is_locked(readers, ends):
    """At the start of the PC the login screen may be there before udev has done this."""
    readers.media.write_text("0\n")
    readers.pc.door.close()
    assert not readers.log
    readers.media.write_text("2000\n")
    readers.pc.door.look()
    assert readers.log == [("all", "0")]
    if ends:
        readers.pc.door = uw.Door()
        assert readers.pc.door.load()
    readers.pc.door.open()
    assert uw.read(readers.media) == "2000"


def test_what_somebody_sets_just_before_the_unlocking_stays(readers):
    readers.pc.door.close()
    readers.media.write_text("3000\n")
    readers.pc.door.open()
    assert uw.read(readers.media) == "3000"


@pytest.mark.parametrize("note", [True, False])
def test_after_a_crash_the_card_readers_are_asked_again_at_the_unlocking(readers, note):
    readers.media.write_text("5000\n")
    readers.put("sdb", "in use")
    readers.pc.door.close()
    if not note:
        uw.STATE.write_text("{")
    door = readers.pc.door = uw.Door()
    assert door.load() and door.closed
    door.look()
    assert uw.read(readers.media) == "0" and readers.own("sdb") == "499" and len(readers.log) == 2
    readers.put("sdb", None)
    readers.put("sdb", "new")
    assert readers.known["sdb"] is None
    door.open()
    assert uw.read(readers.media) == ("5000" if note else "2000") and readers.own("sdb") == "-1"          # without a note, what udev sets


def test_release_asks_the_card_readers_again(readers, monkeypatch):
    monkeypatch.setattr(uw, "is_open", lambda: True)
    readers.put("sdb", "in use")
    readers.pc.door.close()
    assert uw.read(readers.media) == "0" and readers.own("sdb") == "499"
    monkeypatch.setattr(uw.sys, "argv", ["x", "release"])
    assert uw.main() == 0
    assert uw.read(readers.media) == "2000" and readers.own("sdb") == "-1"
