# Keyboards and mice that the base gives to every program of the person at the screen, and input-remapper's open bus name (KI-83, KI-84)

Fix record of E-154, decisions [D-075](../../docs/decisions.md#d-075), [D-076](../../docs/decisions.md#d-076) and [D-077](../../docs/decisions.md#d-077). Branch `local/fix-input`, based on `dev` at `5ad8a12`.
The same two faults were also found, read-only, on the development PC ([PHYSICAL record](../physical/base-input-access-2026-12-15.md), E-127), which gave them the numbers KI-83 and KI-84; this fix first called them KI-107 and KI-108, and the saved test outputs (`tests-on-*.txt`) still show the old number in one test name. An independent review of the first commit (`b0cfa60`) asked for fixes; they are in sections 3 to 7 and listed in section 9 and [review-response.md](review-response.md).
Everything here ran in a cloud container as root (Linux 6.18, Python 3.13.18), without a VM, a lab or the development PC. The fix is **UNIT**. Nothing of it
was built into an image, booted or tried on a PC: every check on real hardware below is **[UNTESTED]**.

## 1. The findings, as reported

Both were reported by a read-only sweep of the development PC on 2026-12-15 (PHYSICAL, E-127, [record](../physical/base-input-access-2026-12-15.md); not re-checked here). The PC runs TGOS 0.1.7.

- **KI-83 (Medium).** The base package `openrgb-udev-rules` installs `/usr/lib/udev/rules.d/60-openrgb.rules`. About 120 of its lines name keyboards by
  their USB numbers and add the tag `uaccess`. On the development PC the sweep saw, for a USB keyboard with RGB lighting, ACLs that give the logged-in
  user read and write access to its two event nodes, and access to its hidraw and USB nodes. With such a node any program of that user, one without a
  window too, can read every keystroke, take the keyboard away from the desktop, and type into the device's own node.
- **KI-84 (Medium).** `input-remapper.service` runs as root. Its bus policy file `/usr/share/dbus-1/system.d/inputremapper.Control.conf` allows `own` and
  `send_destination` for `inputremapper.Control` in `context="default"`, that is for every user. The service does not ask who calls it. (The same kind
  of fault as InputPlumber's CVE-2025-66005, where any local user could reach a root input service over D-Bus.)

## 2. What the upstream sources show

| Source | Version read | What it shows |
|---|---|---|
| OpenRGB, `scripts/build-udev-rules.sh` ([GitLab](https://gitlab.com/CalcProgrammer1/OpenRGB/-/blob/74cbdcce55711f57b3ca4439d3136f5bb7068db7/scripts/build-udev-rules.sh)) | commit `74cbdcce55711f57b3ca4439d3136f5bb7068db7` (2026-01-25), the commit in the base package's version `1.0~rc2-4.20260126git74cbdcc.fc45`; source archive sha256 `bc201b19...7709686` | Every USB detector becomes `SUBSYSTEMS=="usb\|hidraw", ATTRS{idVendor}=="v", ATTRS{idProduct}=="p", TAG+="uaccess", TAG+="Name"`. `SUBSYSTEMS` and `ATTRS` match the USB device as a parent, so the tag lands on every node below it: event, mouse, hidraw, hiddev and the USB node itself. The header also tags `KERNEL=="i2c-[0-99]*"` and `KERNEL=="port"` (`/dev/port` is useless without `CAP_SYS_RAWIO`, `drivers/char/mem.c`; the i2c part was not analysed and is out of scope). Of 1,128 detector registrations, 147 ask for the mouse collection (page 0x01, usage 0x02), 123 for page 0x01 usage 0x00, and 308 accept any interface; most others ask for a vendor page. OpenRGB talks to devices through hidapi's hidraw backend; it loads the libusb backend only for its "wrapped" detectors (HyperX QuadCast and DuoCast microphones, HyperX mouse mats, one JSAUX dock) |
| OpenRGB issue [#5516](https://gitlab.com/CalcProgrammer1/OpenRGB/-/work_items/5516) "Your udev rules seem to be a security nightmare" | opened 2026-03-09, closed 2026-09-03 | About the i2c and `/dev/port` lines, not keyboards. Its comments need a login and were not read |
| Solaar, `rules.d/42-logitech-unify-permissions.rules` ([GitHub](https://github.com/pwr-Solaar/Solaar/blob/master/rules.d/42-logitech-unify-permissions.rules)) | branch `master`, 2026-12-15; sha256 `b89e3105...fdbde44`; its uinput line is the one the base record shows (`evidence/fixes/real-pc/base/wheel-package.txt`) | `uaccess` for every hidraw node of a Logitech device (USB vendor `046d`), of Lenovo's nano receiver, and of Bluetooth `0005:046D:*`, and for `/dev/uinput` |
| systemd, `rules.d/73-seat-late.rules.in`, `70-uaccess.rules.in`, `60-input-id.rules`, `50-udev-default.rules.in` ([GitHub](https://github.com/systemd/systemd/tree/v262.2/rules.d)) | tag `v262.2` (the base has systemd 262.2-1.fc45, 0.1.7 had 262.1); sha256 of the three files the tool uses: `7ed83002...` (60-input-id), `54b8509d...` (70-uaccess), `5d6c585e...` (73-seat-late) | `TAG=="uaccess\|xaccess-*", ENV{MAJOR}!="", RUN{builtin}+="uaccess"` in 73-seat-late gives the ACL. 70-uaccess gives every game controller (`ENV{ID_INPUT_JOYSTICK}=="?*"`). 50-udev-default runs `usb_id` for every USB device, which sets `ID_USB_INTERFACES` (":class subclass protocol:" per interface) |
| systemd, `src/udev/udev-rules.c`, `src/libsystemd/sd-device/device-private.c` and `sd-device.c`, `src/udev/udev-builtin-uaccess.c`, `src/login/logind-seat.c` | `v262.2` | `TAG==` asks the device's current tags (`FOREACH_DEVICE_CURRENT_TAG`). `TAG-=` (`device_remove_tag`) takes a tag from the current tags only; the list of tags the device ever had keeps it, and it is written to the database. The uaccess helper asks `sd_device_has_tag(dev, "uaccess")`, the list of every tag, and xaccess tags among the current tags. It does nothing outside the udev worker (`udevadm test` and `test-builtin` skip it). logind's `seat_trigger_devices` lists devices by the tag and sends "change" only for those whose current tags have it |
| systemd, `src/libsystemd/sd-device/sd-device.c` | `v255` to `v260`; `v261`, `v262`, `v262.2`; NEWS of v261 | Up to v260, `sd_device_get_current_tag_first` falls back to every tag when the device's database version is 0 (`device_database_supports_current_tags`), which it is for a device without a database entry: a new device, and every device at boot. So up to v260 `TAG-=` cannot stop a later `TAG==`. v261 removed it ("Support for udev's old database version 0 has been removed") |
| Linux, `drivers/usb/core/devio.c`, `drivers/input/evdev.c`, `drivers/hid/hid-core.c`, `drivers/hid/usbhid/hiddev.c`, `drivers/hid/hid-logitech-dj.c` ([GitHub](https://github.com/torvalds/linux/tree/v7.3)) | tag `v7.3` | usbfs: the ioctls need only a file opened for writing (`usbdev_do_ioctl`), and `USBDEVFS_DISCONNECT` has no capability check, so a writer can take an interface from usbhid, claim it and read the reports. evdev: `EVIOCGRAB` needs no capability; `evdev_write` hands events to `input_inject_event`, which delivers them to every handler as if the device made them. HID: every input report goes to the hidraw node (`hidraw_report_event`), and every field to the hiddev node (`hiddev_hid_event`); a hiddev node exists only for an interface with a collection that is not keyboard, mouse or joystick (`IS_INPUT_APPLICATION`). hid-logitech-dj: the keystrokes of keyboards paired with a Logitech receiver arrive in DJ reports on the receiver's vendor interface, and so on its hidraw node |
| Bazzite, `build_files/bazzite/07-install-packages.sh` and `12-finalize.sh` ([GitHub](https://github.com/ublue-os/bazzite/tree/main/build_files/bazzite)) | branch `main`, 2026-12-15 | Installs `input-remapper` (line 45) and `openrgb-udev-rules` (line 81); `systemctl enable input-remapper.service` (line 162). TGOS 0.1.7 starts the service at boot: VM console log `evidence/M6/tgos-dev-0.1.7/phases/protected/serial-console.txt` lines 308 and 337, and the PC's journal scan `evidence/physical/journal-scan-2026-12-15.md` lines 62 to 65 |
| input-remapper ([GitHub](https://github.com/sezanzeb/input-remapper/tree/2.2.1)), `data/inputremapper.Control.conf`, `data/input-remapper.service`, `data/99-input-remapper.rules`, `data/input-remapper-autoload.desktop`, `data/input-remapper.policy`, `inputremapper/daemon.py` | tag `2.2.1` (the base has 2.2.1-2.fc45); the policy file's sha256 `17cd1135...` | Methods `stop_injecting`, `get_state`, `start_injecting(group_key, preset)`, `stop_all`, `set_config_dir(path)`, `autoload`, `autoload_single`, `hello`, `quit`, with no check of the caller. `set_config_dir` makes root load `config.json` from any existing folder; `start_injecting` builds `config_dir/presets/<group>/<preset>.json` and does not clean `preset` (a path with `../` reaches other `.json` files). The GUI and the autoload at login run as the user and call over the system bus (the GUI calls `set_config_dir` with the user's folder, and starts the service with `pkexec input-remapper-control --command start-daemon`, `auth_admin_keep`, when it is not running). The udev rule runs `input-remapper-control --command autoload --device` as root |
| dbus-broker ([GitHub](https://github.com/bus1/dbus-broker/tree/v37)) | tag `v37` (the base has 37-9) | Policy files in an `includedir` are read in the order of their names. `at_console` applies only to the users compiled in, not to the person at the screen, and is marked as going away: not a way to name that person |

What follows for KI-83 (THEORETICAL, from the sources): taking only the event nodes would leave keylogging through the keyboard's hidraw node, its
hiddev node where it has one, and its USB node. Taking everything below a tagged USB device would stop RGB control and break Steam's controllers, whose
rule tags their USB and hidraw nodes the same way. What breaks: lighting and settings on devices whose lighting interface also declares keys,
Logitech's G mice among them (sections 6 and 9).

What follows for KI-84 (THEORETICAL; the bus part UNIT, section 4): any account on the PC (a second user, a service account, a program in a
compromised daemon) can make the root service take any input device away from the desktop, load key maps from a folder it chose, and map keys to
macros, so that the person's next key press types what the caller wants into the window that has the focus. `quit` and `stop_all` end the
service's work; after `quit` any user could take the name and answer the GUI in the service's place. The service never sends keystrokes back over the
bus, so it is no keylogger by itself.

## 3. The fix

**KI-83, D-075:** `image/files/usr/lib/udev/rules.d/72-tgos-input-access.rules` and the helper `image/files/usr/libexec/tgos/tgos-hid-keyboard`.
The rule is read after every rule that tags (42 Solaar, 60 OpenRGB and Steam, 70 systemd) and before 73-seat-late. For nodes that have the tag it
takes the tag from:
1. event and mouse nodes with `ID_INPUT_KEY`, `ID_INPUT_KEYBOARD`, `ID_INPUT_MOUSE`, `ID_INPUT_POINTINGSTICK`, `ID_INPUT_TOUCHPAD`,
   `ID_INPUT_TOUCHSCREEN`, `ID_INPUT_TABLET` or `ID_INPUT_TABLET_PAD`, unless `ID_INPUT_JOYSTICK=1` (the last five since the review, RI-5);
2. USB nodes of a device with a boot keyboard or boot mouse interface (`03/01/01`, `03/01/02`), unless the vendor is Valve (`28de`);
3. hidraw and hiddev nodes whose HID device (hiddev: every HID device of the interface) declares keyboard input: a Keyboard or Keypad collection, or an
   Input, Output or Feature item with a usage on the Keyboard/Keypad page. The helper prints `keyboard`, `none` or, since the review (RI-1, D-077),
   `valve-controller`: a hidraw node whose own HID device has Valve's vendor number and declares a collection on a vendor-defined page besides the
   keyboard. The tag stays only on `none` and, for a hidraw node, `valve-controller`, so a descriptor it cannot read (cut short, empty, too long, a
   Pop without a Push, a missing file) takes the access away.

Wherever it takes `uaccess`, it also takes `xaccess-debug-appliance`, and it also looks at a node that has only that tag. systemd's own
`70-uaccess.rules` (v262.2, line 130) gives that tag together with `uaccess` to what `70-debug-appliance.hwdb` names by USB numbers (a few flashing and
debug modes); `73-seat-late.rules` starts the helper for `TAG=="uaccess|xaccess-*"`, and the helper then finds `uaccess` among the tags the node ever
had. The rule as first written took only `uaccess`: the real udevadm 262.1 still queued the helper for such a device's keyboard nodes
([summary](udevadm/summary-udev-262.1-rule-as-first-written.txt)), and this fix's own udev-check would have stopped every build on systemd's line
([udev-check-base-like.txt](udev-check-base-like.txt)). Both were found before the commit, while checking udev-check on systemd v262.2's own files.

The desktop keeps the keyboard: KWin, gamescope and Xwayland open input nodes through logind (`TakeDevice`), not through these ACLs.

It needs systemd 261 or newer (section 2). `image/build/build.sh` now stops the build when `udevadm --version` is below 261, and
`image/build/udev-check.py` stops it when the rule file is missing, masked or hidden by a file of the same name, when a rule read after it and before
the uaccess helper tags a hidraw, hiddev, event or mouse node again, when a rule gives such a node an `xaccess-*` tag that the rule does not take away
(or gives it after the rule), or when a rule starts the
uaccess helper for such a node before the rule or without asking for the tag. Since the review it also stops the build when a rule gives a USB node
(`/dev/bus/usb/*`) the tag back after the file or starts the helper for it (RI-3), and when a rule or a hardware database entry read before the file
changes a property that the file reads: `ID_INPUT_JOYSTICK` set, `ID_INPUT_KEY`, `ID_INPUT_KEYBOARD` or `ID_INPUT_MOUSE` set to anything but `1`,
`ID_USB_INTERFACES` set at all, or an `IMPORT` that may bring any of them (RI-4). The 14 such entries of systemd v262.2's own `60-input-id.hwdb` are in
its list of what was read ([base-like run](udev-check-base-like-review.txt)). Its two `PROGRAM` lines are in that list too.

**KI-84, D-076:** `image/files/usr/share/dbus-1/system.d/inputremapper.Control.conf` replaces the package's file: in the default context `deny own`
and `deny send_destination`; for `user="root"` `allow own` and `allow send_destination`; for `group="wheel"` `allow send_destination`.
`image/build/dbus-check.py` (run by `build.sh` after udev-check) reads `system.conf` with its includes and every policy file as the bus does (context
default, then group, user, at_console, mandatory; the last fitting rule wins) and stops the build unless root may own and call every method and a
member of wheel may call every method, and nobody else may own or call: a user in no group but their own, a user at the console, every user and every
group that any policy file names.

## 4. Tests and results

- `tests/test_input_access.py`, 91 tests in `b0cfa60` (145 after the review: section 9): the helper on 21 descriptors and on a made-up `/sys`; the rules through a model of udev with systemd 262's
  tag semantics, run with the real helper, among them a debug appliance's keyboard and USB nodes and a keyboard that only has `xaccess-debug-appliance`;
  udev-check (with systemd's line 130) and the version check of `build.sh`; dbus-check on 14 extra policy files that open the name,
  close it to root or wheel, or cannot be placed, and on 5 that change nothing for it. On the code before the fix: [53 fail, 37 pass, 1 skipped](tests-on-old.txt) (the helper's own tests pass there because the tests
  load it). 12 of those 53 are controls that failed only because the rule file was missing: with a file that holds only a comment, [41 fail,
  49 pass](tests-on-old-recount.txt) (the review's nit; section 9); on the fix: 90 pass, 1 skipped at `b0cfa60`, and [144 pass, 1 skipped](tests-on-new.txt) after the review's fixes (no `udevadm` in the container's PATH; `udevadm verify` of 255.4 and 262.1 passed by hand).
  With the rule as first written 4 of them fail, and with udev-check flagging every `xaccess-*` tag 2 (run by hand, not kept).
- `tests/test_base_checks.py` and `tests/test_gpu_runtime_pm.py`: their made-up images now hold the new rule file, since udev-check needs it; one
  harmless-rule case (systemd's 73-seat-late line written into `70-new.rules`) moved to `tests/test_input_access.py`, where it now stops the build.
- [Whole suite](whole-suite.txt) (`tests/` and `bench/tests/`, in the container, before the commit of the review's fixes): 3810 passed, 64 skipped (3756 and 64 at `b0cfa60`).
- **The real udevadm** ([tool](tools/udevadm-cases.py)): a made-up `/sys` with nine USB devices (a keyboard with RGB, one whose lighting interface
  declares keys, a mouse, a game controller, a Valve controller, one with a cut-short descriptor, a keyboard no rule names, a Logitech receiver, and a
  keyboard that a stand-in for systemd's hardware database calls a debug appliance), the
  base's kinds of rules, systemd v262.2's rules, with and without the new file, `udevadm test` as a new device ("add") and with its database entry
  ("change"). Ubuntu's udev builds (Packages index of archive.ubuntu.com; each `.deb` matched the index's SHA-256 or SHA-512):
  - **262.1** (`udev_262.1-1ubuntu1`, 27.04 "tenacious"; [summary](udevadm/summary-udev-262.1.txt)): without the file the uaccess helper is queued for
    every tagged node; with it, not for the keyboard's and the mouse's event, mouse, USB and hidraw nodes, nor for the debug appliance's four nodes,
    which had `uaccess` and `xaccess-debug-appliance`; still for the game controller, the Valve controller's USB node and the USB nodes of the two devices
    without a boot interface. With the rule as first written the debug appliance's four nodes were still queued
    ([summary](udevadm/summary-udev-262.1-rule-as-first-written.txt)). In udev 262's test mode `PROGRAM` is not run, so every hidraw and
    hiddev node takes the path of a failing helper ("not run (test mode)").
  - **255.4** (`udev_255.4-1ubuntu8.19`, 24.04) and **259.5** (`udev_259.5-0ubuntu3`, 26.04): with the file, `CURRENT_TAGS` lose `uaccess`, but the
    helper is still queued for every node ([255.4](udevadm/summary-udev-255.4.txt), [259.5](udevadm/summary-udev-259.5.txt)): the fallback of section 2.
    255.4 runs `PROGRAM`, and its log shows the helper's answers: `keyboard` for both keyboard interfaces, the combined interface and the Logitech,
    Valve and debug-appliance keyboard interfaces, `none` for the vendor, mouse and controller interfaces, and "item at 9 runs past the end" for the cut-short descriptor.
  - A node whose only current tag was `uaccess` still prints `CURRENT_TAGS=:uaccess:` after the rule (Valve's, Solaar's and the controller's lines
    give no other tag): systemd rebuilds that property only when the set is not empty (`device_properties_prepare`, v262.2). What counts is the set,
    which `TAG==`, the database and logind read; the summaries show it in the "queued" columns.
  - Sample outputs: `udevadm/udev-*/`.
- **The real bus** ([tool](tools/dbus-policy-cases.py), [summary](dbus/summary.txt)): dbus-daemon 1.14.10 (Ubuntu 24.04) and dbus-broker 37
  (`dbus-broker_37-5ubuntu6`, 27.04), each from this system's `system.conf` with only the policy file under test, users switched with `setpriv`:

  | | own: other, input, wheel, root | call `hello`: root, wheel, input, other |
  |---|---|---|
  | input-remapper 2.2.1's file, both buses | yes, yes, yes, yes | yes, yes, yes, yes |
  | TGOS's file, both buses | no, no, no, yes | yes, yes, no, no (`AccessDenied`) |

## 5. Planted faults

[planted-faults.txt](planted-faults.txt) ([tool](tools/planted-faults.py)): 53 faults, one at a time, in a copy of the worktree, with
`tests/test_input_access.py`, `tests/test_base_checks.py` and `tests/test_gpu_runtime_pm.py`. All are caught. The first 31, among them: the old code; the rule
renamed to `74-`; `ID_INPUT_KEYBOARDS`; no exception for game controllers; `TAG+=` for `TAG-=`; mouse nodes left out; no USB line; no exception for
Valve; the helper run for untagged nodes; the rule leaving `xaccess-debug-appliance`, or skipping a node that has only that tag; udev-check accepting
every `xaccess-*` tag before the rule, or the rule's own tag after it; hidraw nodes taken only when the helper says `keyboard`; a helper that always says `none`, ignores the page
in force at the main item, ignores Output and Feature items, reads only the first HID device of a hiddev node, or calls a cut-short descriptor
harmless; udev-check without the new checks; the build accepting udev 255 or not running dbus-check; the bus policy with default allow, with
everybody in place of wheel, with wheel owning the name, or with no rule for wheel; dbus-check ignoring the console, the mandatory context or
`send_destination_prefix`. The 22 added with the review's fixes: the code of `b0cfa60`; the rule without `valve-controller`; the Valve exception
for every vendor, without a vendor collection, by any parent's name, with a vendor collection read loosely, or blind to case; udev-check without USB
nodes or without a USB node's own attributes; udev-check without the new check, without the hardware database, accepting `ID_INPUT_JOYSTICK=1`,
accepting keys taken away, not following imports, counting rules after the file, or skipping `ID_USB_INTERFACES`; no line for touchpads,
touchscreens, tablets, tablet pads or pointing sticks; and the Keypad usage that the review saw missed. Two of the first 31 ("helper always says
none", "helper says none for a truncated descriptor") were rewritten for the helper's new code; they plant the same fault.

## 6. What stays open

- **Keystrokes not seen by the helper.** A Logitech receiver's vendor (HID++) interface keeps its access, and in DJ mode the keystrokes of the
  keyboards paired with it arrive there (Solaar needs that interface). The same holds for any device that sends keys in vendor reports.
- **Vendor interfaces stay writable.** A program of the person can still reprogram a keyboard through its lighting interface, where the maker allows
  macros or firmware updates there.
- **Lighting and settings that stop.** Where a device's lighting interface also declares keys, OpenRGB and Solaar lose it. The review showed that
  Logitech's G mice are built so (section 9; read, not run). Which other devices are was not checked. [UNTESTED]
- **The USB node of a keyboard without a boot interface** keeps its access (seen with udevadm 262.1, the "lighting declares keys" device).
- **Controllers that the base names.** game-devices-udev (`71-8bitdo-gdu.rules`, `71-personal_communication_systems_inc-gdu.rules`) makes 24
  named controllers joysticks before `72-tgos-input-access.rules` reads them (section 10). A keyboard with one of those names or USB numbers would keep
  its node as a controller does.
- **A Valve controller's lizard keys** (KI-109, D-077): the hidraw node that Steam Input reads stays, with the keys that the controller makes in
  lizard mode, and so does the node of any device that claims Valve's number and declares a keyboard and a vendor collection in one HID device.
- **What udev-check does not follow:** a rule or hardware database entry that clears the touch and tablet properties before the file. libwacom's
  database sets `ID_INPUT_TABLET=0` on the keyboard and mouse nodes of the tablets it knows; checking it would stop the build on that.
- **Other ways in that this does not touch:** `/dev/uinput` stays with the person at the screen (Steam Input), so a program can still make up a
  keyboard of its own; X11 clients can read each other's keys through Xwayland; members of `input` read every input node (KI-53); a keyboard that
  input_id or the hardware database calls a joystick keeps its access; OpenRGB's i2c line. A device that systemd's hardware database calls a debug
  appliance loses `xaccess-debug-appliance` with `uaccess` on its keyboard and mouse nodes; whether a real one has such nodes was not checked. Another
  `xaccess-*` tag on an input node (none in systemd v262.2; Bazzite's own rules were not read) stops the build.
- **KI-84:** a member of `wheel` can still call the service; the person at the screen is in `wheel`, so their own programs (not Flatpak apps,
  whose system bus is filtered) can still do all of section 2 to their own session. Owning the name and calling it from other accounts is closed.
  The service itself still has no caller check, `set_config_dir` still takes any folder, and preset names are still not cleaned: those need
  input-remapper ([draft](upstream-drafts/input-remapper-dbus.md)). Whether input-remapper's issue tracker already has a report was not checked
  (GitHub's API was not reachable from this session). The GUI's root reader-service reads any device named on its pipes under `/tmp`, for up to
  15 minutes; every program of the person's account can use the pipes, and another account can make them first (KI-110, medium, the review's RI-6;
  THEORETICAL, read in 2.2.1, section 9); the bus policy does not touch that.

## 7. What a lab or PC run must check

1. The image builds: `udev-check` passes, `udevadm --version` is 262 or newer, `dbus-check` prints "only root owns inputremapper.Control, and only root
   and wheel may call it". `rpm -V input-remapper` lists the policy file as changed (expected).
2. On the PC, for the RGB keyboard: `getfacl` of each of its event nodes, its hidraw nodes and its USB node (`/dev/bus/usb/BBB/DDD`) shows no
   `user:` entry for the logged-in user; on 0.1.7 it does. `udevadm info` of each shows `uaccess` in `TAGS` and not in `CURRENT_TAGS` (which
   may be missing).
3. `/usr/libexec/tgos/tgos-hid-keyboard /sys/class/hidraw/hidrawN` for each hidraw node of the keyboard (and of the mouse and any receiver) prints
   `keyboard` for the key interfaces and `none` for the others; `getfacl` agrees for each.
4. The same after the session changes (log out and in): no `user:` entry comes back.
5. `journalctl -b -u systemd-udevd | grep tgos-hid-keyboard` shows no failures for real devices.
6. A game controller (and a Steam Controller or Steam Deck, if at hand): its event and hidraw nodes still have the `user:` entry; Steam sees it and
   Steam Input works. A Steam Controller over Bluetooth, or the 2026 controller: step 3 prints `valve-controller` for its hidraw node, and Steam Input
   works. A DualSense: its touchpad's event node has no `user:` entry, its controller and motion-sensor nodes have one, and the touchpad works in
   Steam Input.
7. Steam and two games (one native, one under Proton) take keyboard and mouse input, in the desktop and in Gaming Mode.
8. If OpenRGB is used: it still sets the keyboard's and the mouse's colours. If not, which hidraw node it opens (`strace -e openat`) and what step 3
   says of that node.
9. If Solaar is used: it still shows the receiver and its devices. With a Logitech G mouse (by cable or through a Lightspeed receiver): which of
   its hidraw nodes step 3 calls `keyboard`, and what OpenRGB and Solaar still show; then the way back of docs/linux-annoyances.md for that mouse,
   and that a keyboard paired with the same receiver stays taken.
10. input-remapper: the GUI opens as the owner, applies a preset, and the preset loads again at the next login. Then
    `sudo setpriv --reuid=nobody --regid=nobody --clear-groups busctl call inputremapper.Control /inputremapper/Control inputremapper.Control hello s x`
    is refused with `AccessDenied`, and the same command as the owner without `sudo setpriv` is answered.

## 8. Files

- `tools/udevadm-cases.py`, `tools/dbus-policy-cases.py`, `tools/planted-faults.py`: what made the outputs (each says how to run it).
- `udevadm/`: the summaries of the three udev versions and sample outputs; `dbus/`: the bus runs.
- `tests-on-old.txt`, `tests-on-new.txt`, `planted-faults.txt`, `whole-suite.txt`; for the review: `tests-on-b0cfa60.txt`, `tests-on-old-recount.txt`,
  `udev-check-base-like-review.txt`, `review/test_review_input.py` (the review's tests, paths cleaned) and `review/review-tests-on-fix.txt`.
- `udev-check-base-like.txt`: udev-check on systemd v262.2's own rules, hardware database and tmpfiles.d (not the base itself), with the rule as first
  written (stops the build) and as committed (passes).
- `upstream-drafts/`: [openrgb-uaccess.md](upstream-drafts/openrgb-uaccess.md) and [input-remapper-dbus.md](upstream-drafts/input-remapper-dbus.md),
  not filed ([docs/upstream/README.md](../../docs/upstream/README.md)).

## 9. The independent review of `b0cfa60`

An independent reviewer read `b0cfa60` and tried to break it; verdict "needs fixes". Six findings (RI-1 medium, RI-2 medium, RI-3 to RI-6 low), one
planted fault that no test caught, and a nit on the counts. What changed for each, and the test names: [review-response.md](review-response.md). The
review's own tests are [review/test_review_input.py](review/test_review_input.py); on the fix RI-1, RI-3, RI-4 and RI-5 pass and the two RI-2 tests
fail by design ([output](review/review-tests-on-fix.txt)).

**Tests.** 54 new test cases in part 5 of `tests/test_input_access.py`, and one changed test (the rule's eight property lines). On the code of `b0cfa60`
([output](tests-on-b0cfa60.txt)) 30 fail: 29 new cases and the changed test. 23 new cases are controls, named so, that pass on `b0cfa60` too: they show
what must not change (another maker's keyboard below a Valve hub, the Steam Deck's keyboard interface, Logitech's G mice still taken, USB rules before
the file, harmless settings, systemd's own hardware database, motion sensors). The 2 Keypad cases pass on `b0cfa60`, whose helper already counted the
Keypad; they catch the planted fault the review saw missed. On the fix: 144 pass, 1 skipped ([output](tests-on-new.txt)).

**Sources read for the review**, 2026-12-15, raw files from the projects' repositories. What a device does was read here, never run: no real device
was used.

| Source | Version, sha256 | What it shows |
|---|---|---|
| Linux `drivers/hid/hid-steam.c`, `drivers/hid/hid-ids.h` | `master`; `724b5f8b...`, `2b7ee521...` | Valve's numbers: `1102` wired controller, `1142` dongle, `1205` Deck, `1302`/`1303` the 2026 controller by cable and over Bluetooth, `1304`/`1305`. The 2015 controller over Bluetooth (`1106`) is not in the table (hid-generic). "The 2026 wired controller creates 1 unified interface." The real device is started without a hidraw node; a client HID device with the same numbers and descriptor carries it |
| SDL `src/joystick/hidapi/SDL_hidapi_steam.c`, `SDL_hidapi_steamdeck.c`, `SDL_hidapi_steam_triton.c`, `usb_ids.h` | the copies the review fetched; `bc2438ee...`, `f8f5c546...`, `e5aa1a8a...`, `4b15703b...` | Over Bluetooth any interface; by cable interface 2, on the dongle 1 to 4; the Deck any interface; the 2026 controller any, its receivers 2 to 5. The Steam client's own code is closed: what it opens is inferred from SDL |
| Valve steam-devices `60-steam-input.rules` | `master`; `284930f8...` | `SUBSYSTEMS=="usb", ATTRS{idVendor}=="28de"`, `KERNEL=="hidraw*", ATTRS{idVendor}=="28de"`, `SUBSYSTEM=="hidraw", KERNELS=="000[356]:28DE:*"`, `SUBSYSTEM=="input", ATTRS{id/vendor}=="28de"`, each with `TAG+="uaccess"`. Older versions had `KERNEL=="hidraw*", KERNELS=="*28DE:*"` |
| Linux `drivers/hid/hid-logitech-dj.c` | `master`; `9f972112...` (the review's copy) | A device paired with a Lightspeed or "eQUAD step 4 Gaming" receiver gets `STD_KEYBOARD`, so the HID device the kernel makes for it begins with `kbd_descriptor`; HID++ reports of paired devices pass the receiver's vendor interface |
| OpenRGB `Controllers/LogitechController/LogitechControllerDetect.cpp` | commit `74cbdcc`; `89156455...` | Wired G mice: interface 1, page `FF00` usage 2; Lightspeed mice by their own numbers (G502 `407F` and others), page `FF00` usage 2; the receiver `C539`: interface 2, page `FF00` usage 1 |
| A G502 X's report descriptor, interface 1 | [published with its `lsusb` output](https://gist.github.com/patte/34f0d73f30aa0d2f78d67c594f464259), 151 bytes | A Keyboard collection, Consumer and System Control, and two HID++ collections on page `FF00`; interface 0 is a boot mouse, interface 1 is `03/00/00` |
| systemd `hwdb.d/60-input-id.hwdb` | `v262.2`; `fae575e3...` (`tests/fixtures/udev/`) | 13 entries, 14 property lines, that set `ID_INPUT_JOYSTICK=1` or clear `ID_INPUT_KEY`, `ID_INPUT_KEYBOARD` or `ID_INPUT_MOUSE` (pedals, rudders, an RC adapter, an Xbox controller, LED controllers, Logitech keyboards and mice) |
| systemd `src/udev/udev-builtin-input_id.c` | `v262.2` (the review's copy, `41f2bee4...`) | Which properties input_id sets; a device with four or more well-known keys counts as a keyboard, not a joystick |
| libwacom `tools/libwacom-update-db.py` | `master`; `f65c31d1...` | The hardware database it writes: `ID_INPUT_TABLET=1` and `ID_INPUT_JOYSTICK=0` for tablets, `ID_INPUT_TOUCHPAD=1` or `ID_INPUT_TOUCHSCREEN=1` for their touch parts, `ID_INPUT_TABLET_PAD=1`, and `ID_INPUT_TABLET=0` for nodes named "... Keyboard" and "... Mouse" |
| gamescope `src/wlserver.cpp` | `master`; `6a1d2414...` | `wlr_session_create` and `wlr_libinput_backend_create(session)`: input through a wlroots session (logind). wlroots' own side was not read: its server (`gitlab.freedesktop.org`) was not reachable from this session |
| input-remapper `inputremapper/gui/reader_service.py`, `ipc/pipe.py`, `user.py`, `configs/paths.py` | `2.2.1`; `6f7e6d2f...`, `3a172efe...`, `1c9908c8...`, `4846bdac...` | The reader-service runs as root (`pkexec ... start-reader-service`), talks through `/tmp/input-remapper-<home folder>/reader-results` and `reader-commands`, and a command that names a device group makes it read that group and send its events. `PathUtils.mkdir` returns when the folder exists; `Pipe` opens the paths it finds, following links, and warns that "existing pipes might have open permissions" (KI-110) |
| Bazzite `build_files/` | `main`, 2026-12-15 (the review's copy) | Installs `input-remapper`, `openrgb-udev-rules` and `ds-inhibit`; no piper or libratbag; no Bazzite rule sets an `ID_INPUT_*` property |

**Decisions.** RI-1: an exception for Valve, narrower than the review proposed ([D-077](../../docs/decisions.md#d-077), residual KI-109). RI-2: no
exception; the cost is written down, the wrong claims corrected, and the review's "no boot keyboard interface" idea rejected
([D-075](../../docs/decisions.md#d-075) alternatives (6) and (8)). RI-5: covered ([D-075](../../docs/decisions.md#d-075) alternative (9)). RI-6:
a known issue ([KI-110](../../docs/known-issues.md)) and the upstream draft; TGOS's image does not change for it.

## 10. The first builds on GitHub

The first image builds of this fix on GitHub (Image checks run `49575720467`, 2026-12-15, both images) stopped at `udev-check`: the base's
game-devices-udev rules set `ENV{ID_INPUT_JOYSTICK}="1"` before `72-tgos-input-access.rules` in 24 lines, which the check of RI-4 stops. Each line
names one controller by its exact name (`8BitDo Pro 2`, ...; one prefix, `Twin USB Gamepad*`) or by 8BitDo's USB numbers (vendor `2dc8`), so that Steam
Input and SDL read it as a controller; without them such a controller that input_id does not recognise would lose its node. `udev-check.py` now names
each of the 24 lines as it stands (`KNOWN_GDU`), and only for this finding: the same line is still judged by every other check. A line that matches more (every 8BitDo name or product), stands in another file, or
sets another property still stops the build. The lines, as the build printed them: `tests/fixtures/udev/game-devices-udev-lines.tsv`.
Tests: `test_ri4_control_the_bases_game_controller_lines_pass` (fails on `257445f`) and
`test_ri4_a_game_controller_line_that_matches_or_sets_more_still_stops_the_build` (4 cases, controls that pass on `257445f` too)
([output](gdu-tests-on-257445f.txt)). Whether the GitHub build passes with them shows on the next push.
