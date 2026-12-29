"""What both programs that listen to controllers have in common: pad.py, while console mode is open, and button.py on the desktop.

Which device is a controller is asked of tgos-controller-activity. It is opened read-only and without grabbing it, so a game sees every event as before, and the kernel is told which
buttons we want (EVIOCSMASK): the others reach neither of the two programs and don't wake them up.
"""
from __future__ import annotations

import ctypes
import fcntl
import importlib.machinery
import importlib.util
import os
import struct
from pathlib import Path

from .buttons import Known, Layout, layout, number

HELPER = Path("/usr/libexec/tgos/tgos-controller-activity")
LOCK = ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver")

EV_SYN, EV_KEY, EV_ABS, SYN_DROPPED = 0, 1, 3, 3
EVIOCGKEY = 0x80604518          # _IOC(_IOC_READ, 'E', 0x18, 96): which buttons are down
EVIOCSMASK = 0x40104593         # _IOW('E', 0x93, struct input_mask): which events of one kind the kernel gives to this reader, and to nobody else's harm
AT_ONCE, READS = 64, 16         # events in one read, and reads in a row: a device that floods must not hold the others up


def helper(path: Path = HELPER):
    """The module of tgos-controller-activity, which knows what a controller is."""
    loader = importlib.machinery.SourceFileLoader("tgos_controller_activity", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def mask(fd: int, keys: set[int], axes: set[int], ioctl=fcntl.ioctl) -> bool:
    """Tell the kernel which buttons and axes of this controller we want. False: it did not take it."""
    done = True
    for kind, size, wanted in ((EV_KEY, 96, keys), (EV_ABS, 8, axes), (2, 8, set()), (4, 8, set())):        # sizes: KEY_CNT / 8, ABS_CNT / 8. EV_REL and EV_MSC never:
        codes = bytes(sum(1 << code % 8 for code in wanted if code // 8 == at) for at in range(size))         # some controllers type too, and that is none of ours
        room = ctypes.create_string_buffer(codes, len(codes))
        try:
            ioctl(fd, EVIOCSMASK, struct.pack("@IIQ", kind, len(codes), ctypes.addressof(room)))
        except OSError:
            done = False
    return done


def its_layout(devices, node: str, about, known: Known | None = None) -> Layout:
    """Where the buttons are of a controller that DEVICES, a Watcher of the helper, has open."""
    fd, axes, ioctl = devices.devices[node][0], devices.devices[node][2], devices.ioctl
    return layout(devices.driver_of(Path(node)), about.fd_capabilities(fd, ioctl)[0], axes, number(fd, ioctl), known)


def centers(does: dict[int, str]) -> set[int]:
    """The codes of the center button: it has two on some controllers, and none on others."""
    return {code for code, what in does.items() if what == "center"}


def are_down(devices, fd: int, about) -> set[int]:
    """The buttons that are down now. The kernel throws away what still waits of this controller's buttons when it is asked, so everything is read before."""
    try:
        return about.bits_from_bytes(devices.ioctl(fd, EVIOCGKEY, bytes(96)))
    except OSError:
        return set()


READ, GONE = "all of it is read", "the controller is gone"


def waiting(fd: int, event: struct.Struct):
    """What waits on one controller, one (kind, code, value) after the other. The last word is READ or GONE; there is none when more waits than one look reads."""
    for _ in range(READS):
        try:
            data = os.read(fd, event.size * AT_ONCE)
        except BlockingIOError:
            yield READ
            return
        except InterruptedError:
            continue
        except OSError:
            data = b""
        if not data:
            yield GONE
            return
        for at in range(0, len(data) - event.size + 1, event.size):
            yield event.unpack_from(data, at)[2:]
        if len(data) < event.size * AT_ONCE:
            yield READ
            return
