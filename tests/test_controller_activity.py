"""D-057: game controller input counts as activity, so the screen does not lock or sleep during a game played with a controller.

image/files/usr/libexec/tgos/tgos-controller-activity runs as the user unit tgos-controller-activity.service. These tests run its parts with
made-up /dev/input folders, udev properties, sysfs capabilities, pipes in place of event devices, a fake ioctl, a fake select and a fake
clock, and read the unit and build.sh. The event and absinfo layouts and the event codes are those of linux/input.h on 64-bit Linux.
"""
from __future__ import annotations

import configparser
import ctypes
import errno
import importlib.machinery
import importlib.util
import os
import re
import struct
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
HELPER = FILES / "usr/libexec/tgos/tgos-controller-activity"
USER_UNIT = FILES / "usr/lib/systemd/user/tgos-controller-activity.service"
BUILD = REPO / "image" / "build" / "build.sh"

EV_SYN, EV_KEY, EV_REL, EV_ABS = 0, 1, 2, 3
BTN_SOUTH, BTN_EAST, BTN_C, KEY_A, KEY_LEFT, BTN_TRIGGER_HAPPY1, BTN_DPAD_UP = 0x130, 0x131, 0x132, 30, 105, 0x2c0, 0x220
ABS_X, ABS_Y, ABS_Z, ABS_RX, ABS_GAS = 0x00, 0x01, 0x02, 0x03, 0x09
ABS_HAT0X, ABS_HAT0Y, ABS_HAT1X, ABS_HAT2X, ABS_HAT3Y = 0x10, 0x11, 0x12, 0x14, 0x17
EVENT = struct.Struct("@llHHi")

CONTROLLER = {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1", "ID_INPUT_KEY": "1"}
KEYBOARD = {"ID_INPUT": "1", "ID_INPUT_KEY": "1", "ID_INPUT_KEYBOARD": "1"}
PAD_CAPS = ({BTN_SOUTH, BTN_EAST}, {ABS_X, ABS_Y, ABS_Z, ABS_HAT0X, ABS_HAT0Y}, set())
# An Xbox Elite Series 2 over Bluetooth (KI-570): a controller whose one input device also has a whole keyboard, so udev says keyboard too
TYPING_PAD = {**CONTROLLER, "ID_INPUT_KEYBOARD": "1"}
TYPING_CAPS = (set(range(1, 128)) | {BTN_SOUTH, BTN_EAST, 0x133, 0x134}, PAD_CAPS[1], set())
# absinfo of the made-up pad: (minimum, maximum, fuzz, flat)
PAD_ABS = {ABS_X: (-32768, 32767, 16, 128), ABS_Y: (-32768, 32767, 16, 128), ABS_Z: (0, 1023, 0, 0),
           ABS_HAT0X: (-1, 1, 0, 0), ABS_HAT0Y: (-1, 1, 0, 0)}


def load(path: Path = HELPER):
    loader = importlib.machinery.SourceFileLoader("tgos_controller_activity", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def m():
    return load()


def ev(event_type: int, code: int, value: int) -> bytes:
    return EVENT.pack(0, 0, event_type, code, value)


def axis(m, lo, hi, fuzz=0, flat=0, at=0):
    """An axis entry as read_axes() makes it, through read_axes() itself."""
    def ioctl(fd, request, buf):
        if request == m.EVIOCGBIT_ABS:
            out = bytearray(len(buf)); out[0] = 1
            return bytes(out)
        return m.ABSINFO.pack(at, lo, hi, fuzz, flat, 0)
    return m.read_axes(3, ioctl)[0]


# --- which devices are controllers ------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("props, expected", [
    (CONTROLLER, True),
    ({"ID_INPUT_JOYSTICK": "1"}, True),
    ({"ID_INPUT_JOYSTICK": "0"}, False),
    ({}, False),
    (KEYBOARD, False),
    (TYPING_PAD, True),                                       # it also types: then the kernel must show a whole gamepad (below)
    ({**TYPING_PAD, "ID_INPUT_MOUSE": "1"}, False),
    ({**CONTROLLER, "ID_INPUT_MOUSE": "1"}, False),
    ({**CONTROLLER, "ID_INPUT_TOUCHPAD": "1"}, False),        # a DualSense's touchpad node
    ({**CONTROLLER, "ID_INPUT_ACCELEROMETER": "1"}, False),   # a DualSense's motion sensors: they never rest
    ({**CONTROLLER, "ID_INPUT_TOUCHSCREEN": "1"}, False),
    ({**CONTROLLER, "ID_INPUT_TABLET": "1"}, False),
    ({**CONTROLLER, "ID_INPUT_POINTINGSTICK": "1"}, False),
    ({**CONTROLLER, "ID_INPUT_SWITCH": "1"}, False),
])
def test_udev_must_call_it_a_controller_and_nothing_that_types_or_points(m, props, expected):
    assert m.is_controller(props) is expected


@pytest.mark.parametrize("keys, axes, rel, expected", [
    ({BTN_SOUTH}, {ABS_X, ABS_Y}, set(), True),               # a gamepad
    ({0x120}, {ABS_X, ABS_Y}, set(), True),                   # a joystick (BTN_TRIGGER)
    ({BTN_TRIGGER_HAPPY1}, set(), set(), True),
    ({BTN_DPAD_UP}, set(), set(), True),
    (set(), {ABS_GAS}, set(), True),                          # pedals without buttons
    ({BTN_SOUTH, KEY_LEFT}, {ABS_HAT0X}, set(), True),        # a Wii Remote's core: arrow keys are not letters
    (set(), {ABS_RX, 0x04, 0x05}, set(), False),              # a Wii Remote's accelerometer node: only ABS_RX..RZ
    (set(), {ABS_HAT0X, ABS_HAT0Y, ABS_HAT1X, ABS_HAT3Y}, set(), False),   # a Wii Remote's IR node: only hat codes
    ({BTN_SOUTH, KEY_A}, {ABS_X}, set(), False),              # letter keys and no whole gamepad: a keyboard, whatever udev says
    ({BTN_SOUTH, BTN_EAST, KEY_A}, {ABS_X}, set(), False),
    ({BTN_SOUTH, KEY_A}, {ABS_X, ABS_Y}, set(), False),
    ({0x120, 0x121, KEY_A}, {ABS_X, ABS_Y}, set(), False),    # a keyboard with a joystick's buttons
    (*TYPING_CAPS, True),                                     # letter keys beside the buttons A and B and the left stick
    (TYPING_CAPS[0], TYPING_CAPS[1], {0x00, 0x01}, False),    # ... and pointer motion
    ({BTN_SOUTH}, {ABS_X}, {0x00, 0x01}, False),              # pointer motion: a mouse
    (set(), set(), set(), False),
])
def test_the_kernel_must_show_a_controller_button_or_main_axis_and_no_letters_or_pointer(m, keys, axes, rel, expected):
    assert m.has_controller_capabilities(keys, axes, rel) is expected


def test_a_device_that_udev_calls_a_keyboard_needs_a_whole_gamepad_even_without_letters(m):
    assert m.types(TYPING_PAD, {KEY_LEFT}) and m.types(CONTROLLER, {KEY_A}) and not m.types(CONTROLLER, {KEY_LEFT, BTN_SOUTH})
    assert not m.has_controller_capabilities({BTN_SOUTH, KEY_LEFT}, {ABS_X, ABS_Y}, set(), also_types=True)
    assert m.has_controller_capabilities({BTN_SOUTH, BTN_EAST, KEY_LEFT}, {ABS_X, ABS_Y}, set(), also_types=True)


@pytest.mark.parametrize("button", list(range(0x120, 0x130)) + [0x13f, BTN_DPAD_UP, 0x223, BTN_TRIGGER_HAPPY1, 0x2e7])
def test_every_joystick_gamepad_dpad_and_extra_button_alone_makes_a_controller(m, button):
    assert m.has_controller_capabilities({button}, set(), set())      # a button box without axes


@pytest.mark.parametrize("code, expected", [(0x00, True), (0x01, True), (0x02, True), (0x06, True), (0x07, True), (0x08, True),
                                            (0x09, True), (0x0a, True), (0x03, False), (0x05, False), (0x10, False), (0x28, False)])
def test_main_axes_alone_make_a_controller_other_axes_do_not(m, code, expected):
    assert m.has_controller_capabilities(set(), {code}, set()) is expected   # throttle, rudder, wheel, gas, brake: no buttons needed


def test_sysfs_capability_masks_are_read_most_significant_word_first(m):
    assert m.bits_from_words("1 0") == {64}
    assert m.bits_from_words("7fdb000000000000 0 0") == {128 + b for b in range(48, 63) if 0x7fdb >> (b - 48) & 1}
    assert m.bits_from_words("3") == {0, 1}
    assert m.bits_from_words("0") == set()
    with pytest.raises(ValueError):
        m.bits_from_words("zz")


def test_sysfs_capabilities_reads_key_abs_and_rel(m, tmp_path):
    caps = tmp_path / "event4" / "device" / "capabilities"
    caps.mkdir(parents=True)
    (caps / "key").write_text("7fff000000000000 0 0 0 0\n")          # bits 304..318: BTN_SOUTH and the other gamepad buttons
    (caps / "abs").write_text("3001b\n")
    (caps / "rel").write_text("0\n")
    keys, axes, rel = m.sysfs_capabilities(Path("/dev/input/event4"), tmp_path)
    assert BTN_SOUTH in keys and min(keys) == 0x130 and max(keys) == 0x13e
    assert axes == {0, 1, 3, 4, 16, 17} and rel == set()


def test_driver_is_the_name_of_the_parent_devices_driver_link(m, tmp_path):
    (tmp_path / "drivers" / "hid-steam").mkdir(parents=True)
    parent = tmp_path / "event4" / "device" / "device"
    parent.mkdir(parents=True)
    (parent / "driver").symlink_to(tmp_path / "drivers" / "hid-steam")
    assert m.driver(Path("/dev/input/event4"), tmp_path) == "hid-steam"
    assert m.driver(Path("/dev/input/event5"), tmp_path) == ""


def test_udev_properties_reads_the_E_lines_of_the_nodes_database_file(m, tmp_path):
    node = tmp_path / "event7"
    node.write_text("")
    rdev = os.stat(node).st_rdev
    data = tmp_path / "data"
    data.mkdir()
    (data / f"c{os.major(rdev)}:{os.minor(rdev)}").write_text(
        "S:input/by-id/usb-Made_up-event-joystick\nI:1234\nE:ID_INPUT=1\nE:ID_INPUT_JOYSTICK=1\nE:ID_MODEL=Pad=2\nG:seat\nQ:seat\n")
    assert m.udev_properties(node, data) == {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1", "ID_MODEL": "Pad=2"}


def test_udev_properties_raises_when_udev_has_no_data_yet(m, tmp_path):
    node = tmp_path / "event7"
    node.write_text("")
    with pytest.raises(OSError):
        m.udev_properties(node, tmp_path / "nothing")


# --- which events count -----------------------------------------------------------------------------------------------------------

def test_a_button_press_counts_but_not_its_release_or_autorepeat(m):
    assert m.counts(EV_KEY, BTN_SOUTH, 1, {})
    assert not m.counts(EV_KEY, BTN_SOUTH, 0, {})
    assert not m.counts(EV_KEY, BTN_SOUTH, 2, {})
    assert m.counts(EV_KEY, KEY_LEFT, 1, {})                  # some pads report arrow or media keys


@pytest.mark.parametrize("code", range(ABS_HAT0X, ABS_HAT3Y + 1))
def test_a_dpad_hat_counts_its_press_but_not_its_return(m, code):
    axes = {code: axis(m, -1, 1)}
    assert m.counts(EV_ABS, code, -1, axes)
    assert m.counts(EV_ABS, code, 1, axes)
    assert not m.counts(EV_ABS, code, 0, axes)


@pytest.mark.parametrize("code, lo, hi, rest, pressed", [
    (ABS_HAT0X, 0, 1023, 512, 700),                           # a Wii Remote's IR camera on the hat codes
    (ABS_HAT1X, -30, 30, 1, 20),                              # a Wii Classic Controller's stick
    (ABS_HAT2X, 0, 255, 50, 200),                             # the Steam Controller's analog trigger
    (ABS_HAT3Y, -32767, 32767, 300, 12000),                   # a trackpad
])
def test_hat_codes_with_a_wider_range_are_measured_like_any_axis(m, code, lo, hi, rest, pressed):
    axes = {code: axis(m, lo, hi, at=rest)}
    for jitter in (rest + 1, rest - 1, rest + 2, rest) * 100:
        assert not m.counts(EV_ABS, code, jitter, axes)
    assert m.counts(EV_ABS, code, pressed, axes)


def test_a_twentieth_of_the_range_counts_and_less_does_not(m):
    axes = {ABS_X: axis(m, -32768, 32767, fuzz=16, flat=128)}
    for value in (0, 300, -300, 2000, -2000, 3000):           # up to 4.6 % of 65535 away from the last counted position (0)
        assert not m.counts(EV_ABS, ABS_X, value, axes)
    assert m.counts(EV_ABS, ABS_X, 3277, axes)                # 5 %
    assert axes[ABS_X][2] == 3277                             # the new reference position
    assert not m.counts(EV_ABS, ABS_X, 5000, axes)
    assert m.counts(EV_ABS, ABS_X, 0, axes)


def test_a_stick_swinging_a_fifth_of_its_travel_around_the_centre_counts(m):
    axes = {ABS_X: axis(m, -32768, 32767, fuzz=16, flat=128)}
    swings = [m.counts(EV_ABS, ABS_X, v, axes) for v in (6553, -6553) * 10]   # +-20 % of a centered stick's way to one side
    assert all(swings)


def test_fuzz_and_flat_raise_the_smallest_movement_that_counts(m):
    assert axis(m, 0, 255, fuzz=20)[3] == 40                  # 2 x fuzz above 5 % of 255
    assert axis(m, 0, 255, flat=60)[3] == 60
    assert axis(m, 0, 255)[3] == 13
    assert axis(m, 0, 1)[3] == 1


def test_a_pedal_resting_off_centre_with_jitter_never_counts(m):
    axes = {ABS_Z: axis(m, 0, 1023, at=180)}
    for value in (170, 190, 175, 185, 200, 160) * 50:
        assert not m.counts(EV_ABS, ABS_Z, value, axes)
    assert m.counts(EV_ABS, ABS_Z, 700, axes)


def test_unknown_axes_other_event_types_and_empty_ranges_never_count(m):
    axes = {ABS_X: axis(m, 5, 5)}
    assert not m.counts(EV_ABS, ABS_X, 1000, axes)            # a range of zero
    assert not m.counts(EV_ABS, ABS_Y, 1000, axes)            # an axis the device did not announce
    assert not m.counts(EV_ABS, ABS_HAT0X, 1, axes)           # a hat the device did not announce
    assert not m.counts(EV_SYN, 0, 0, axes)
    assert not m.counts(EV_REL, 0, 50, axes)
    assert not m.counts(0x04, 4, 123, axes)                   # EV_MSC (scan codes)


def test_read_axes_takes_ranges_and_positions_from_the_device(m):
    def ioctl(fd, request, buf):
        if request == m.EVIOCGBIT_ABS:
            bits = bytearray(len(buf))
            for code in (ABS_X, ABS_Z, ABS_HAT0X):
                bits[code // 8] |= 1 << (code % 8)
            return bytes(bits)
        code = request - m.EVIOCGABS_BASE
        ranges = {ABS_X: (120, -32768, 32767), ABS_Z: (0, 0, 1023), ABS_HAT0X: (0, -1, 1)}
        if code == ABS_Z:
            raise OSError(errno.EINVAL, "no")
        value, lo, hi = ranges[code]
        return m.ABSINFO.pack(value, lo, hi, 16, 128, 0)
    assert m.read_axes(3, ioctl) == {ABS_X: [-32768, 32767, 120, 3277], ABS_HAT0X: [-1, 1, 0, 128]}


def test_read_axes_of_a_device_without_axes_is_empty(m):
    def ioctl(fd, request, buf):
        raise OSError(errno.ENOTTY, "no")
    assert m.read_axes(3, ioctl) == {}


def test_ioctl_numbers_are_those_of_linux_input_h(m):
    assert m.EVENT.size == 24 and m.ABSINFO.size == 24
    assert m.EVIOCGABS_BASE == 0x80184540                     # EVIOCGABS(0)
    assert m.EVIOCGBIT_ABS == 0x80084523                      # EVIOCGBIT(EV_ABS, 8)
    assert m.EVIOCGBIT_KEY == 0x80604521                      # EVIOCGBIT(EV_KEY, 96)
    assert m.EVIOCGBIT_REL == 0x80024522                      # EVIOCGBIT(EV_REL, 2)
    assert m.EVIOCSMASK == 0x40104593 and m.INPUT_MASK.size == 16


# --- the watcher ------------------------------------------------------------------------------------------------------------------

class Rig:
    """A made-up /dev/input: names to udev properties, capabilities and drivers, and pipes as the controllers' nodes."""

    def __init__(self, m, tmp_path, devices: dict[str, dict]):
        self.m = m
        self.dir = tmp_path / "input"
        self.dir.mkdir()
        self.props, self.caps, self.drivers, self.ids, self.fd_ids = {}, {}, {}, {}, {}
        self.opened, self.closed, self.pipes, self.fds = [], [], {}, {}
        self.denied, self.no_access = set(), set()
        self.masks, self.mask_works = {}, True                 # node -> the keys, and the types, that the kernel still sends
        self.types, self.opened_caps = {}, {}                  # opened_caps: what the opened file says, where it's not what sysfs says
        self.pokes = []
        self.now = 1000.0
        self.poke_result = (True, "")
        for name, props in devices.items():
            self.add(name, props)

    def add(self, name, props, caps=PAD_CAPS, drv="", ident=None):
        (self.dir / name).write_text("")
        self.props[name], self.caps[name], self.drivers[name] = props, caps, drv
        self.ids[name] = ident if ident is not None else (13 * 256 + 64 + len(self.ids), 1)

    def remove(self, name):
        (self.dir / name).unlink()

    def properties(self, node):
        props = self.props[node.name]
        if props is None:
            raise OSError(errno.ENOENT, "no udev data")
        return props

    def capabilities(self, node):
        return self.caps[node.name]

    def opener(self, node):
        self.opened.append(node.name)
        if node.name in self.denied:
            raise PermissionError(errno.EACCES, "denied")
        r, w = os.pipe()
        os.set_blocking(r, False)
        self.pipes[node.name] = w
        self.fds[r] = node.name
        self.fd_ids[r] = self.ids[node.name]
        return r

    def closer(self, fd):
        self.closed.append(self.fds.get(fd))
        os.close(fd)

    def ioctl(self, fd, request, buf):
        if request == getattr(self.m, "EVIOCSMASK", None):
            if not self.mask_works:
                raise OSError(errno.EINVAL, "no such request")
            event_type, size, at = struct.unpack("@IIQ", buf)
            assert (event_type, size) in ((EV_KEY, 0x300 // 8), (EV_SYN, 8))          # the kernel takes whole longs only
            (self.masks if event_type else self.types)[self.fds[fd]] = self.m.bits_from_bytes(ctypes.string_at(at, size))
            return buf
        keys, axes, rel = self.opened_caps.get(self.fds[fd]) or self.caps[self.fds[fd]]
        bits = {self.m.EVIOCGBIT_KEY: keys, self.m.EVIOCGBIT_ABS: axes, self.m.EVIOCGBIT_REL: rel}.get(request)
        if bits is not None:
            out = bytearray(len(buf))
            for code in bits:
                out[code // 8] |= 1 << (code % 8)
            return bytes(out)
        lo, hi, fuzz, flat = PAD_ABS[request - self.m.EVIOCGABS_BASE]
        return self.m.ABSINFO.pack(0, lo, hi, fuzz, flat, 0)

    def poke(self):
        self.pokes.append(self.now)
        return self.poke_result

    def watcher(self):
        return self.m.Watcher(dev_input=self.dir, properties=self.properties, capabilities=self.capabilities,
                              driver_of=lambda p: self.drivers[p.name], opener=self.opener, closer=self.closer, ioctl=self.ioctl,
                              poke=self.poke, clock=lambda: self.now, access=lambda p: p.name not in self.no_access,
                              identity=lambda p: self.ids[p.name], fd_identity=lambda fd: self.fd_ids[fd],
                              name_of=lambda p: "Made-up pad")

    def send(self, name, *events):
        os.write(self.pipes[name], b"".join(events))


def test_scan_opens_controllers_only_and_never_a_keyboard_or_mouse(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    rig.add("event0", KEYBOARD, caps=({KEY_A, BTN_SOUTH}, set(), set()))
    rig.add("event2", {"ID_INPUT_MOUSE": "1"}, caps=({0x110}, set(), {0, 1}))
    rig.add("event3", CONTROLLER, caps=({KEY_A}, set(), set()))            # udev says controller, the kernel says letter keys
    rig.add("event4", CONTROLLER, caps=(set(), {ABS_RX, 0x04, 0x05}, set()))  # a sensor node without buttons or main axes
    rig.add("mouse0", CONTROLLER)
    w = rig.watcher()
    w.scan()
    assert rig.opened == ["event1"]
    assert set(w.devices) == {str(rig.dir / "event1")}
    w.scan()
    assert rig.opened == ["event1"]                           # not opened twice


def test_a_controller_that_also_types_is_watched_and_its_keys_never_reach_the_program(m, tmp_path, capsys):
    rig = Rig(m, tmp_path, {})
    rig.add("event0", KEYBOARD, caps=(set(range(1, 128)), set(), set()))
    rig.add("event1", TYPING_PAD, caps=TYPING_CAPS)
    w = rig.watcher()
    w.scan()
    assert rig.opened == ["event1"] and set(w.devices) == {str(rig.dir / "event1")}
    assert rig.masks == {"event1": m.CONTROLLER_BUTTONS} and not rig.masks["event1"] & set(range(0x100))
    assert rig.types == {"event1": {EV_KEY, EV_ABS}}                    # not EV_MSC, with which the kernel sends every key's scan code
    rig.send("event1", ev(EV_KEY, KEY_A, 1), ev(EV_SYN, 0, 0))           # typed between the open and the mask
    w.step(0)
    assert rig.pokes == []
    rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1), ev(EV_SYN, 0, 0))
    w.step(0)
    assert rig.pokes == [rig.now]
    assert "watching game controller event1" in capsys.readouterr().err


def test_a_controller_without_keys_gets_no_mask(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    rig.watcher().scan()
    assert rig.opened == ["event1"] and rig.masks == rig.types == {}


def test_letter_keys_that_only_the_opened_file_shows_are_kept_out_too(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER, "event2": CONTROLLER})
    keys, axes, rel = PAD_CAPS
    rig.opened_caps = {"event1": (keys | {KEY_A}, axes, rel), "event2": ({BTN_SOUTH, KEY_A}, axes, rel)}
    w = rig.watcher()
    w.scan()
    assert set(w.devices) == {str(rig.dir / "event1")} and rig.masks == {"event1": m.CONTROLLER_BUTTONS} and rig.closed == ["event2"]


def test_a_controller_that_also_types_is_closed_where_the_kernel_can_not_keep_its_keys_out(m, tmp_path):
    rig = Rig(m, tmp_path, {})
    rig.add("event1", TYPING_PAD, caps=TYPING_CAPS)
    rig.mask_works = False
    w = rig.watcher()
    w.scan()
    assert w.devices == {} and rig.closed == ["event1"]


def test_a_game_controller_that_is_left_out_is_named_once(m, tmp_path, capsys):
    rig = Rig(m, tmp_path, {})
    rig.add("event1", TYPING_PAD, caps=({KEY_A, BTN_SOUTH}, {ABS_X}, set()))
    rig.add("event2", {**CONTROLLER, "ID_INPUT_MOUSE": "1"})
    rig.add("event3", KEYBOARD, caps=({KEY_A}, set(), set()))
    w = rig.watcher()
    w.scan(); w.scan()
    err = capsys.readouterr().err
    assert rig.opened == [] and err.count("not watching event1") == 1 and err.count("not watching event2") == 1 and "event3" not in err


@pytest.mark.parametrize("name", ["tmff2", "hid-t150", "hid-hori-control-systems"])
def test_a_wheel_that_its_driver_switches_on_when_it_is_opened_stays_closed(m, tmp_path, name):
    """KI-572: the names are those of the drivers in Bazzite's own modules (struct hid_driver .name in hid-tmff-new.ko, hid-t150.ko and hid-hori.ko)."""
    rig = Rig(m, tmp_path, {})
    rig.add("event5", CONTROLLER, caps=({0x120, 0x121}, {ABS_X, ABS_Y, ABS_Z}, set()), drv=name)
    rig.watcher().scan()
    assert rig.opened == []


def test_devices_whose_driver_changes_them_on_open_are_named_once_and_not_opened(m, tmp_path, capsys):
    rig = Rig(m, tmp_path, {})
    rig.add("event5", CONTROLLER, drv="hid-steam")
    rig.add("event6", CONTROLLER, drv="wiimote")
    rig.add("event7", CONTROLLER, drv="microsoft")
    w = rig.watcher()
    w.scan(); w.scan()
    assert rig.opened == ["event7"]
    err = capsys.readouterr().err
    assert err.count("not watching event5") == 1 and err.count("not watching event6") == 1
    assert "driver hid-steam changes the device" in err


def test_a_node_replaced_between_the_look_and_the_open_is_closed_again(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    original = rig.opener
    def opener(node):
        fd = original(node)
        rig.fd_ids[fd] = (999, 999)                           # the open found another device
        return fd
    rig.opener = opener
    w = rig.watcher()
    w.scan()
    assert w.devices == {} and rig.closed == ["event1"]


def test_a_node_with_pointer_motion_on_the_open_file_is_closed_again(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    original = rig.opener
    def opener(node):
        fd = original(node)
        rig.caps["event1"] = ({BTN_SOUTH}, {ABS_X}, {0x00, 0x01})   # sysfs said gamepad; the open file moves a pointer
        return fd
    rig.opener = opener
    w = rig.watcher()
    w.scan()
    assert w.devices == {} and rig.closed == ["event1"]


def test_garbage_in_sysfs_does_not_stop_the_scan(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER, "event2": CONTROLLER})
    real_caps = rig.capabilities
    def capabilities(node):
        if node.name == "event1":
            return m.sysfs_capabilities(node, tmp_path / "sys")
        return real_caps(node)
    caps = tmp_path / "sys" / "event1" / "device" / "capabilities"
    caps.mkdir(parents=True)
    for name in ("key", "abs", "rel"):
        (caps / name).write_text("not hex\n")
    rig.capabilities = capabilities
    w = rig.watcher()
    w.scan()
    assert set(w.devices) == {str(rig.dir / "event2")}


def test_a_late_loop_never_gives_select_a_negative_timeout(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.last_poke, w.pending = rig.now - 60.0, True            # the loop ran late (a slow call): the owed call is overdue
    assert w.due() == 0.0
    def select_fn(r, wl, x, timeout):
        if timeout < 0:
            raise ValueError("timeout must be non-negative")
        return [], [], []
    w.run(select_fn, steps=2)
    assert rig.pokes == [rig.now]


def test_a_node_that_is_not_a_controller_on_the_open_file_is_closed_again(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    original = rig.opener
    def opener(node):
        fd = original(node)
        rig.caps["event1"] = ({KEY_A}, set(), set())          # the open file is a keyboard
        return fd
    rig.opener = opener
    w = rig.watcher()
    w.scan()
    assert w.devices == {} and rig.closed == ["event1"]


def test_a_node_without_udev_data_sysfs_or_access_is_tried_again_at_the_next_scan(m, tmp_path):
    rig = Rig(m, tmp_path, {"event3": None, "event4": CONTROLLER, "event5": CONTROLLER})
    rig.denied.add("event4")
    sysfs_missing = {"event5"}
    real_caps = rig.capabilities
    def capabilities(node):
        if node.name in sysfs_missing:
            raise OSError(errno.ENOENT, "gone")
        return real_caps(node)
    rig.capabilities = capabilities
    w = rig.watcher()
    w.scan()
    assert w.devices == {}
    rig.props["event3"] = CONTROLLER
    rig.denied.clear()
    sysfs_missing.clear()
    w.scan()
    assert set(w.devices) == {str(rig.dir / n) for n in ("event3", "event4", "event5")}


def test_a_device_that_is_not_a_controller_is_looked_at_again_so_stale_udev_data_cannot_hide_a_controller(m, tmp_path):
    rig = Rig(m, tmp_path, {})
    rig.add("event0", KEYBOARD)                               # udev's data still says keyboard for a new controller on event0
    w = rig.watcher()
    w.scan()
    assert rig.opened == []
    rig.props["event0"] = CONTROLLER                          # udev has written the new device's data
    w.scan()
    assert rig.opened == ["event0"]


def test_a_reused_node_name_with_a_new_inode_is_a_new_device(m, tmp_path):
    rig = Rig(m, tmp_path, {"event0": CONTROLLER})
    w = rig.watcher()
    w.scan()
    rig.ids["event0"] = (13 * 256 + 64, 4711)                 # unplugged and replaced between two scans: a new inode
    w.scan()
    assert rig.opened == ["event0", "event0"] and rig.closed == ["event0"]


def test_the_default_identity_is_device_number_and_inode(m, tmp_path):
    node = tmp_path / "event9"
    node.write_text("")
    st = os.stat(node)
    w = m.Watcher()
    assert w.identity(node) == (st.st_rdev, st.st_ino)
    fd = os.open(node, os.O_RDONLY)
    try:
        assert w.fd_identity(fd) == (st.st_rdev, st.st_ino)
    finally:
        os.close(fd)


def test_a_controller_is_closed_when_unplugged_replaced_or_no_longer_ours(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER, "event2": CONTROLLER, "event3": CONTROLLER})
    w = rig.watcher()
    w.scan()
    assert len(w.devices) == 3
    rig.remove("event1")                                      # unplugged
    rig.ids["event2"] = (4242, 2)                             # the node now belongs to another device
    rig.no_access.add("event3")                               # another user took the seat: the ACL is gone
    w.scan()
    assert sorted(rig.closed) == ["event1", "event2", "event3"]
    assert set(w.devices) == {str(rig.dir / "event2")} and rig.opened.count("event2") == 2


def test_a_button_press_is_reported_and_jitter_is_not(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.scan()
    rig.send("event1", ev(EV_ABS, ABS_X, 500), ev(EV_ABS, ABS_Z, 20), ev(EV_SYN, 0, 0))
    w.step(0)
    assert rig.pokes == []
    rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1), ev(EV_SYN, 0, 0), ev(EV_KEY, BTN_SOUTH, 0), ev(EV_SYN, 0, 0))
    w.step(0)
    assert rig.pokes == [1000.0]


def test_the_first_report_after_a_controller_came_only_says_where_its_sticks_rest(m, tmp_path):
    """Linux says 0 for an axis until the controller has sent something, and many sticks rest at 128 of 0..255. A controller that goes and comes back again and again (a loose cable, a weak battery) kept the screen from locking, though nobody
    touched it (KI-413). What a person does counts from then on, and buttons and the d-pad at once."""
    rig = Rig(m, tmp_path, {})
    pad, sticks = rig.ioctl, [m.EVIOCGABS_BASE + axis for axis in (ABS_X, ABS_Y)]
    rig.ioctl = lambda fd, request, buf: m.ABSINFO.pack(0, 0, 255, 0, 15, 0) if request in sticks else pad(fd, request, buf)
    w = rig.watcher()

    def comes(number: int) -> None:
        rig.now = 1000.0 + 240 * number
        rig.add("event1", CONTROLLER, ident=(3392, number))
        w.scan()
    for number in range(9):
        comes(number)
        for turn in range(3):
            rig.send("event1", ev(EV_ABS, ABS_X, 128 + turn % 2), ev(EV_ABS, ABS_Y, 127 - turn % 2), ev(EV_ABS, ABS_Z, turn), ev(EV_SYN, 0, 0))
            w.step(0)
    assert rig.pokes == [] and rig.opened == ["event1"] * 9
    rig.send("event1", ev(EV_ABS, ABS_X, 145))
    w.step(0)
    assert rig.pokes == [rig.now]
    for number, event in enumerate((ev(EV_KEY, BTN_SOUTH, 1), ev(EV_ABS, ABS_HAT0X, -1)), 10):
        comes(number)
        rig.send("event1", event)
        w.step(0)
        assert rig.pokes[-1] == rig.now


def test_the_first_movement_of_a_stick_that_has_said_where_it_rests_counts(m, tmp_path):
    """The program starts at the login, and the controller has been there for longer."""
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    pad = rig.ioctl
    rig.ioctl = lambda fd, request, buf: m.ABSINFO.pack(128, 0, 255, 0, 15, 0) if request == m.EVIOCGABS_BASE + ABS_X else pad(fd, request, buf)
    w = rig.watcher()
    w.scan()
    rig.send("event1", ev(EV_ABS, ABS_X, 200))
    w.step(0)
    assert rig.pokes == [rig.now]


def test_calls_come_at_most_every_5_seconds_and_activity_in_between_gets_one_call_at_the_end(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.scan()
    for t in (1000.0, 1001.0, 1003.0):
        rig.now = t
        rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1))
        w.step(0)
    assert rig.pokes == [1000.0] and w.due() == 2.0
    rig.now = 1004.9
    w.step(0)
    assert rig.pokes == [1000.0]
    rig.now = 1005.0
    w.step(0)                                                 # the call owed for the presses at 1001 and 1003
    assert rig.pokes == [1000.0, 1005.0] and w.due() is None
    rig.now = 1020.0
    w.step(0)
    assert rig.pokes == [1000.0, 1005.0]                      # nothing owed, nothing called


def test_presses_16_seconds_apart_are_each_reported_at_once(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.scan()
    for t in range(0, 100, 16):
        rig.now = 1000.0 + t
        rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1))
        w.step(0)
    assert rig.pokes == [1000.0 + t for t in range(0, 100, 16)]


def test_a_failing_call_is_rate_limited_too_and_logged_once_with_its_recovery(m, tmp_path, capsys):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.scan()
    capsys.readouterr()
    rig.poke_result = (False, "The name is not activatable")
    for i in range(10):                                       # ten presses in 4.5 s
        rig.now = 1000.0 + i / 2
        rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1))
        w.step(0)
    assert rig.pokes == [1000.0]
    for t in (1030.0, 1060.0):
        rig.now = t
        rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1))
        w.step(0)
    rig.poke_result = (True, "")
    rig.now = 1090.0
    rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1))
    w.step(0)
    err = capsys.readouterr().err
    assert err.count("could not report controller activity") == 1
    assert err.count("works again") == 1


def test_an_error_text_from_the_bus_cannot_add_lines_to_the_journal(m, tmp_path, capsys):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.scan()
    capsys.readouterr()
    rig.poke_result = (False, "x\nwatching game controller event7 (forged)\n<3>forged critical\x1b[2J")
    rig.send("event1", ev(EV_KEY, BTN_SOUTH, 1))
    w.step(0)
    err = capsys.readouterr().err
    assert err.count("\n") == 1 and err.startswith("<4>could not report") and "\x1b" not in err


def test_a_controller_that_ends_is_closed_and_others_keep_working(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER, "event2": CONTROLLER})
    w = rig.watcher()
    w.scan()
    os.close(rig.pipes["event1"])                             # end of file, as after an unplug
    rig.send("event2", ev(EV_KEY, BTN_SOUTH, 1))
    w.step(0)
    assert str(rig.dir / "event1") not in w.devices and rig.closed == ["event1"]
    assert rig.pokes == [1000.0]


def test_a_read_error_closes_the_device_and_nothing_waiting_keeps_it(m, tmp_path, monkeypatch):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER, "event2": CONTROLLER})
    w = rig.watcher()
    w.scan()
    assert w.read(str(rig.dir / "event2")) is False           # EAGAIN: nothing waiting
    assert str(rig.dir / "event2") in w.devices
    real_read = os.read
    monkeypatch.setattr(m.os, "read", lambda fd, n: (_ for _ in ()).throw(OSError(errno.ENODEV, "No such device")))
    assert w.read(str(rig.dir / "event1")) is False
    monkeypatch.setattr(m.os, "read", real_read)
    assert set(w.devices) == {str(rig.dir / "event2")} and rig.closed == ["event1"]


def test_many_events_at_once_are_all_read(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.scan()
    noise = b"".join(ev(EV_ABS, ABS_X, v) for v in range(0, 3000, 10))   # 300 small moves: more than one read
    rig.send("event1", noise + ev(EV_KEY, BTN_SOUTH, 1))
    w.step(0)
    assert rig.pokes == [1000.0]


def test_a_device_that_floods_events_cannot_hold_the_loop(m, tmp_path, monkeypatch):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    w.scan()
    reads = []
    full = ev(EV_ABS, ABS_X, 0) * m.READ_EVENTS
    def flood(fd, n):
        reads.append(fd)
        if len(reads) > 100:
            raise AssertionError("read() kept reading a device that never runs dry")
        return full
    monkeypatch.setattr(m.os, "read", flood)
    assert w.read(str(rig.dir / "event1")) is False
    assert len(reads) == m.READS_PER_STEP


def test_the_loop_waits_in_select_scans_every_3_seconds_and_wakes_for_an_owed_call(m, tmp_path):
    rig = Rig(m, tmp_path, {"event1": CONTROLLER})
    w = rig.watcher()
    scans, timeouts = [], []
    real_scan = w.scan
    w.scan = lambda: scans.append(rig.now) or real_scan()
    def select_fn(r, wl, x, timeout):
        timeouts.append(round(timeout, 3))
        rig.now += timeout                                    # select sleeps for the whole timeout: nothing arrives
        return [], [], []
    w.run(select_fn, steps=4)
    assert scans == [1000.0, 1003.0, 1006.0, 1009.0]
    assert timeouts == [3.0, 3.0, 3.0, 3.0]                   # never a busy loop
    w.last_poke, w.pending = rig.now - 4.0, True              # a call is owed in 1 s, the next scan is due in 3 s
    timeouts.clear()
    w.run(select_fn, steps=1)
    assert timeouts == [1.0] and rig.pokes == [rig.now] and w.pending is False


# --- the call to the desktop ------------------------------------------------------------------------------------------------------

def test_the_report_is_SimulateUserActivity_on_the_session_bus_by_absolute_path(m):
    assert m.POKE == ["/usr/bin/busctl", "--user", "--timeout=5", "call", "org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver",
                      "org.freedesktop.ScreenSaver", "SimulateUserActivity"]
    seen = []
    ok = m.run_poke(run=lambda cmd, **kw: seen.append((cmd, kw)) or subprocess.CompletedProcess(cmd, 0, "", ""))
    assert ok == (True, "") and seen[0][0] == m.POKE and seen[0][1]["timeout"] == 10


@pytest.mark.parametrize("outcome, expected", [
    (subprocess.CompletedProcess([], 1, "", "Call failed: The name is not activatable\n"), (False, "Call failed: The name is not activatable")),
    (subprocess.CompletedProcess([], 1, "", ""), (False, "exit 1")),
    (subprocess.TimeoutExpired(["busctl"], 10), None),
    (FileNotFoundError(errno.ENOENT, "busctl"), None),
])
def test_a_failed_call_is_reported_not_raised(m, outcome, expected):
    def run(cmd, **kw):
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome
    ok, detail = m.run_poke(run=run)
    assert ok is False and detail
    if expected:
        assert (ok, detail) == expected


def test_main_refuses_arguments(m, monkeypatch):
    def no_watcher(*a, **kw):
        raise AssertionError("main() started watching the real /dev/input")
    monkeypatch.setattr(m, "Watcher", no_watcher)              # a fault in main() must fail here, never run the real loop
    assert m.main(["tgos-controller-activity", "--now"]) == 2
    with pytest.raises(AssertionError):
        m.main(["tgos-controller-activity"])


def test_device_name_comes_from_sysfs_and_is_cleaned(m, tmp_path):
    (tmp_path / "event5" / "device").mkdir(parents=True)
    (tmp_path / "event5" / "device" / "name").write_text("Xbox Wireless\x1b[31m Controller\n")
    assert m.device_name(Path("/dev/input/event5"), tmp_path) == "Xbox Wireless [31m Controller"
    assert m.device_name(Path("/dev/input/event6"), tmp_path) == "name unknown"


# --- what the program may do ------------------------------------------------------------------------------------------------------

def test_the_program_opens_devices_read_only_and_never_grabs_or_writes_them():
    text = HELPER.read_text()
    assert "os.O_RDONLY | os.O_NONBLOCK | os.O_CLOEXEC" in text
    for word in ("O_RDWR", "O_WRONLY", "EVIOCGRAB", "os.write", "uinput"):
        assert word not in text, word


def test_the_program_keeps_no_input_contents():
    text = HELPER.read_text()
    logs = re.findall(r"log\(\d, (f?\".*?\")\)", text)
    assert logs and not any(word in line for line in logs for word in ("value", "code", "event_type", "data"))


# --- the unit and the build -------------------------------------------------------------------------------------------------------

def unit():
    parser = configparser.ConfigParser(strict=False, interpolation=None, comment_prefixes=("#",))
    parser.optionxform = str
    parser.read(USER_UNIT)
    return parser


def test_the_user_unit_runs_the_helper_in_the_desktop_session_with_its_hardening():
    u = unit()
    assert u["Service"]["ExecStart"] == "/usr/libexec/tgos/tgos-controller-activity"
    assert u["Service"]["Type"] == "simple"
    assert u["Unit"]["PartOf"] == "graphical-session.target"
    assert u["Unit"]["After"] == "graphical-session.target"
    assert "Install" not in u                                 # static: linked by build.sh, masked by a user who does not want it
    for key, value in {"NoNewPrivileges": "yes", "RestrictAddressFamilies": "AF_UNIX", "LockPersonality": "yes",
                       "RestrictRealtime": "yes", "SystemCallArchitectures": "native", "RestrictNamespaces": "yes",
                       "MemoryDenyWriteExecute": "yes", "SystemCallFilter": "@system-service", "SystemCallErrorNumber": "EPERM",
                       "RestrictSUIDSGID": "yes", "UMask": "0077", "CPUQuota": "20%", "TasksMax": "8", "MemoryMax": "96M"}.items():
        assert u["Service"][key] == value, key


def test_build_links_the_unit_into_the_session_and_checks_the_helper():
    text = BUILD.read_text()
    assert ("ln -sfn ../tgos-controller-activity.service "
            "/usr/lib/systemd/user/graphical-session.target.wants/tgos-controller-activity.service") in text
    checked = re.search(r"for f in ([^;]*tgos-controller-activity[^;]*); do\n\s+python3 -I -c 'import ast", text)
    assert checked, "build.sh does not parse the helper"
