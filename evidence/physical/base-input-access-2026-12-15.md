# Two ways into keyboard input that the base opens (KI-83, KI-84, E-127)

**Level: PHYSICAL for what was read on the development PC; THEORETICAL for what a program could do with it (nothing was tried).**
Read on 2026-12-15 on the development PC, TGOS 0.1.7 (base Bazzite 45.20261125), as the user, without root, with `getfacl`,
`udevadm info`, `systemctl show` and the packages' own files. No input device was opened and no D-Bus method of input-remapper was
called. Found by the read-only sweep of everyday hardware problems (E-127) and confirmed by an independent check. The person's account
name and the keyboard's model are left out.

Since E-154 (on `dev`, 0.1.9, unreleased) both are mitigated in the image: see KI-83 and KI-84 in
[known-issues.md](../../docs/known-issues.md) and the [fix record](../input-devices-2026-12-15/README.md). This record stays as it was read.

## KI-83: OpenRGB's udev rules give the session's programs a gaming keyboard's input nodes

The base ships `openrgb-udev-rules-1.0~rc2-4.20260126git74cbdcc.fc45` with `/usr/lib/udev/rules.d/60-openrgb.rules`. The file has
1371 lines with `TAG+="uaccess"` (121 lines name a keyboard). Each line matches a USB vendor and product on any parent device:

```
SUBSYSTEMS=="usb|hidraw", ATTRS{idVendor}=="<vendor>", ATTRS{idProduct}=="<product>", TAG+="uaccess", TAG+="<device name>"
```

Because `SUBSYSTEMS=` and `ATTRS{}` match the parents, the tag reaches every node below the USB device, the keyboard's event nodes
included, not only the `hidraw` nodes that RGB control needs. systemd's `uaccess` then gives the person at the screen read and write
access. On this PC three event nodes of the USB gaming keyboard carry it:

```
== event12                      == event15                      == event21
user::rw-                       user::rw-                       user::rw-
user:<the person>:rw-           user:<the person>:rw-           user:<the person>:rw-
group::rw-                      group::rw-                      group::rw-
mask::rw-                       mask::rw-                       mask::rw-
other::---                      other::---                      other::---
ID_INPUT_KEY=1                  ID_INPUT_MOUSE=1                ID_INPUT_KEY=1
ID_INPUT_KEYBOARD=1             ID_INPUT_KEY=1                  ID_INPUT_KEYBOARD=1
TAGS=:uaccess:power-switch:<OpenRGB tag>:seat:   (the same tags on all three)
```

The mouse and the headset have no such ACL on their event nodes. What a program of the session could do with that access
(THEORETICAL, from the evdev interface, not tried): read every key of that keyboard, whatever window has the focus; grab the keyboard
(`EVIOCGRAB`) so that the desktop gets nothing; write events into the node as if the keyboard typed. On Wayland a program cannot do
that through the compositor, which is the isolation this undoes. Flatpak apps get no `/dev/input` unless they ask for all devices.
`image/build/udev-check.py` passes product-specific `uaccess` rules on purpose, and KI-53 covers groups, not `uaccess`, so nothing in
TGOS reports this. RGB control apps such as OpenRGB need these rules for the `hidraw` nodes.

Possible fixes, none tried: a TGOS rule ordered before `73-seat-late.rules` that takes `uaccess` back from event nodes of keyboards
(`SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_INPUT_KEYBOARD}=="1", ENV{ID_INPUT_JOYSTICK}!="1", TAG-="uaccess"`), which leaves the
`hidraw` nodes to RGB tools (whether some RGB tools or Steam need the event nodes is not known); or a report in `tgos status`. Either
needs a decision record. The keyboard's `hidraw` interface 0 (its key reports) and its `usbfs` node carry the same tag; closing those
would need per-device rules and could break RGB control.

## KI-84: input-remapper's root daemon takes D-Bus calls from any local user

The base ships `input-remapper-2.2.1-2.fc45`. `input-remapper.service` is enabled and active, runs as root (`User=` empty),
`Type=dbus`, `BusName=inputremapper.Control`. Its system-bus policy, `/usr/share/dbus-1/system.d/inputremapper.Control.conf`, is:

```
<busconfig>
  <policy context="default">
    <allow own="inputremapper.Control"/>
    <allow send_destination="inputremapper.Control"/>
  </policy>
</busconfig>
```

So every local process, of any user, may call the daemon. Its methods (`site-packages/inputremapper/daemon.py`, read, not called)
are `stop_injecting`, `get_state`, `start_injecting(group_key, preset)`, `stop_all`, `set_config_dir(config_dir)`, `autoload`,
`autoload_single`, `hello` and `quit`; no check of the caller was found. With `set_config_dir` a caller chooses where presets are read,
and with `start_injecting` the root daemon grabs a device and writes mapped events through its own uinput device (THEORETICAL). The
person at the screen already has `/dev/uinput`, so the new reach is for other accounts: system services and other local users. Nobody
owns the name before the service starts, so the window to take it is only before that or after a crash. A similar fault in another
input daemon was CVE-2025-66005 ([InputPlumber](https://security.opensuse.org/2026/01/09/inputplumber-lack-of-dbus-auth.html)); no
advisory for input-remapper was found.

Possible fix, not tried: `/etc/dbus-1/system.d/tgos-inputremapper.conf` (read after `/usr/share`) that denies `own` and `send` to the
default context and allows `send` to `root` and the group `wheel` (TGOS's installer puts its user into `wheel`), with a lab test on
dbus-broker; and a report to input-remapper, drafted like [docs/upstream](../../docs/upstream/README.md).
