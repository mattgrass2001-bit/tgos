# Draft, not filed: OpenRGB's udev rules give keyboards' input nodes to the logged-in user

**For:** OpenRGB, a new issue at <https://gitlab.com/CalcProgrammer1/OpenRGB/-/issues>. Issue
[#5516](https://gitlab.com/CalcProgrammer1/OpenRGB/-/work_items/5516) (closed 2026-09-03) is about the i2c and `/dev/port` lines,
not this; its comments need a login and were not read. **TGOS record:** KI-83, E-154, D-075,
[record](../README.md). Whether and from which account to file it is not decided yet.

---

**Title:** udev rules: `SUBSYSTEMS=="usb|hidraw"` gives every node of a keyboard (evdev, hidraw, usbfs) to the logged-in user

**Version:** `scripts/build-udev-rules.sh` at commit `74cbdcce55711f57b3ca4439d3136f5bb7068db7`, as packaged by Fedora
(`openrgb-udev-rules 1.0~rc2-4.20260126git74cbdcc`), with systemd 262.

**What happens.** Each USB device gets a line of this form:

```
SUBSYSTEMS=="usb|hidraw", ATTRS{idVendor}=="xxxx", ATTRS{idProduct}=="yyyy", TAG+="uaccess", TAG+="Name"
```

`SUBSYSTEMS` and `ATTRS` also match parent devices, so the line matches every node below the USB device, not only the hidraw node that
OpenRGB opens: the input event nodes (`/dev/input/eventN`), legacy mouse nodes, every hidraw node, hiddev nodes and the usbfs node
(`/dev/bus/usb/BBB/DDD`). systemd's `73-seat-late.rules` then gives the active session's user read and write ACLs on all of them. For the
keyboards in the list, any process of that user can then

- read every keystroke from the event node, the keyboard interface's hidraw node, or (after `USBDEVFS_DISCONNECT` and
  `USBDEVFS_CLAIMINTERFACE`, which need no capability) the usbfs node;
- grab the keyboard with `EVIOCGRAB`;
- write events to the event node, which the kernel delivers as if the keyboard had sent them.

This bypasses the compositor's input isolation and does not need a window. It was seen on a desktop PC with systemd 262 for a USB
keyboard with RGB lighting: `getfacl` showed the user's ACL on its two event nodes and on its hidraw and usbfs nodes. The
generated file has about 120 keyboard entries. The mechanism was reproduced with `udevadm test` 262.1 on a made-up sysfs tree.

**Suggested fix.** Give only what OpenRGB opens:

```
SUBSYSTEM=="hidraw", ATTRS{idVendor}=="xxxx", ATTRS{idProduct}=="yyyy", TAG+="uaccess"
```

and, only for the controllers that use hidapi's libusb backend (the "wrapped" detectors),

```
SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTR{idVendor}=="xxxx", ATTR{idProduct}=="yyyy", TAG+="uaccess"
```

This alone still leaves the keyboard interface's hidraw node open. Narrower: give a hidraw node only when its interface is the one the
detector asks for (`ATTRS{bInterfaceNumber}`, or a check of the report descriptor's usage page), so that a keyboard's key interface
is not given away.

Where the interface that OpenRGB drives also declares keys, no rule can give the lighting without the keys. Logitech's G mice are built so,
from reading, not from a test: a wired G502 X (`046d:c099`) declares a Keyboard collection on interface 1 beside its HID++ collections
(the descriptor published with its `lsusb` output), and Linux's `hid-logitech-dj` begins the HID device that it makes for a mouse
behind a Lightspeed receiver with a keyboard descriptor. OpenRGB's Logitech detectors ask for those HID++ collections.

**How a distribution can limit it meanwhile.** A rule read after 70-uaccess and before 73-seat-late can remove the tag from keyboard and
mouse event nodes, from usbfs nodes of devices with a boot keyboard interface, and from hidraw nodes whose report descriptor
declares keyboard usages (TGOS does this in `72-tgos-input-access.rules`; it also takes mouse, touchpad, touchscreen and tablet event
nodes). It needs systemd 261 or newer: older versions still match a removed tag on a device that has no database entry yet. OpenRGB then
loses the devices of the paragraph above.
