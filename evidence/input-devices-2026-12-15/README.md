# Keyboards and mice that the base gives to every program of the person at the screen, and input-remapper's open bus name (KI-107, KI-108)

Fix record of E-154, decisions [D-075](../../docs/decisions.md#d-075) and [D-076](../../docs/decisions.md#d-076). Branch `local/fix-input`, based on `dev` at `5ad8a12`.
Everything here ran in a cloud container as root (Linux 6.18, Python 3.13.18), without a VM, a lab or the development PC. The fix is **UNIT**. Nothing of it
was built into an image, booted or tried on a PC: every check on real hardware below is **[UNTESTED]**.

## 1. The findings, as reported

Both were reported by a read-only sweep of the development PC on 2026-12-15 (PHYSICAL, not re-checked here). The PC runs TGOS 0.1.7.

- **KI-107 (Medium).** The base package `openrgb-udev-rules` installs `/usr/lib/udev/rules.d/60-openrgb.rules`. About 120 of its lines name keyboards by
  their USB numbers and add the tag `uaccess`. On the development PC the sweep saw, for a USB keyboard with RGB lighting, ACLs that give the logged-in
  user read and write access to its two event nodes, and access to its hidraw and USB nodes. With such a node any program of that user, one without a
  window too, can read every keystroke, take the keyboard away from the desktop, and type into the device's own node.
- **KI-108 (Medium).** `input-remapper.service` runs as root. Its bus policy file `/usr/share/dbus-1/system.d/inputremapper.Control.conf` allows `own` and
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

What follows for KI-107 (THEORETICAL, from the sources): taking only the event nodes would leave keylogging through the keyboard's hidraw node, its
hiddev node where it has one, and its USB node. Taking everything below a tagged USB device would stop RGB control and break Steam's controllers, whose
rule tags their USB and hidraw nodes the same way. What may break: RGB on devices whose lighting interface also declares keys (section 6).

What follows for KI-108 (THEORETICAL; the bus part UNIT, section 4): any account on the PC (a second user, a service account, a program in a
compromised daemon) can make the root service take any input device away from the desktop, load key maps from a folder it chose, and map keys to
macros, so that the person's next key press types what the caller wants into the window that has the focus. `quit` and `stop_all` end the
service's work; after `quit` any user could take the name and answer the GUI in the service's place. The service never sends keystrokes back over the
bus, so it is no keylogger by itself.

## 3. The fix

**KI-107, D-075:** `image/files/usr/lib/udev/rules.d/72-tgos-input-access.rules` and the helper `image/files/usr/libexec/tgos/tgos-hid-keyboard`.
The rule is read after every rule that tags (42 Solaar, 60 OpenRGB and Steam, 70 systemd) and before 73-seat-late. For nodes that have the tag it
takes the tag from:
1. event and mouse nodes with `ID_INPUT_KEY`, `ID_INPUT_KEYBOARD` or `ID_INPUT_MOUSE`, unless `ID_INPUT_JOYSTICK=1`;
2. USB nodes of a device with a boot keyboard or boot mouse interface (`03/01/01`, `03/01/02`), unless the vendor is Valve (`28de`);
3. hidraw and hiddev nodes whose HID device (hiddev: every HID device of the interface) declares keyboard input: a Keyboard or Keypad collection, or an
   Input, Output or Feature item with a usage on the Keyboard/Keypad page. The helper prints `keyboard` or `none`; the tag stays only on `none`, so a
   descriptor it cannot read (cut short, empty, too long, a Pop without a Push, a missing file) takes the access away.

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
uaccess helper for such a node before the rule or without asking for the tag. Its two `PROGRAM` lines are in udev-check's list of rules that were read.

**KI-108, D-076:** `image/files/usr/share/dbus-1/system.d/inputremapper.Control.conf` replaces the package's file: in the default context `deny own`
and `deny send_destination`; for `user="root"` `allow own` and `allow send_destination`; for `group="wheel"` `allow send_destination`.
`image/build/dbus-check.py` (run by `build.sh` after udev-check) reads `system.conf` with its includes and every policy file as the bus does (context
default, then group, user, at_console, mandatory; the last fitting rule wins) and stops the build unless root may own and call every method and a
member of wheel may call every method, and nobody else may own or call: a user in no group but their own, a user at the console, every user and every
group that any policy file names.

## 4. Tests and results

- `tests/test_input_access.py`, 91 tests: the helper on 21 descriptors and on a made-up `/sys`; the rules through a model of udev with systemd 262's
  tag semantics, run with the real helper, among them a debug appliance's keyboard and USB nodes and a keyboard that only has `xaccess-debug-appliance`;
  udev-check (with systemd's line 130) and the version check of `build.sh`; dbus-check on 14 extra policy files that open the name,
  close it to root or wheel, or cannot be placed, and on 5 that change nothing for it. On the code before the fix: [53 fail, 37 pass, 1 skipped](tests-on-old.txt) (the helper's own tests pass there because the tests
  load it); on the fix: [90 pass, 1 skipped](tests-on-new.txt) (no `udevadm` in the container's PATH; `udevadm verify` of 255.4 and 262.1 passed by hand).
  With the rule as first written 4 of them fail, and with udev-check flagging every `xaccess-*` tag 2 (run by hand, not kept).
- `tests/test_base_checks.py` and `tests/test_gpu_runtime_pm.py`: their made-up images now hold the new rule file, since udev-check needs it; one
  harmless-rule case (systemd's 73-seat-late line written into `70-new.rules`) moved to `tests/test_input_access.py`, where it now stops the build.
- [Whole suite](whole-suite.txt) (`tests/` and `bench/tests/`, in the container, before the commit): 3756 passed, 64 skipped.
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

[planted-faults.txt](planted-faults.txt) ([tool](tools/planted-faults.py)): 31 faults, one at a time, in a copy of the worktree, with
`tests/test_input_access.py`, `tests/test_base_checks.py` and `tests/test_gpu_runtime_pm.py`. All 31 are caught, among them: the old code; the rule
renamed to `74-`; `ID_INPUT_KEYBOARDS`; no exception for game controllers; `TAG+=` for `TAG-=`; mouse nodes left out; no USB line; no exception for
Valve; the helper run for untagged nodes; the rule leaving `xaccess-debug-appliance`, or skipping a node that has only that tag; udev-check accepting
every `xaccess-*` tag before the rule, or the rule's own tag after it; hidraw nodes taken only when the helper says `keyboard`; a helper that always says `none`, ignores the page
in force at the main item, ignores Output and Feature items, reads only the first HID device of a hiddev node, or calls a cut-short descriptor
harmless; udev-check without the new checks; the build accepting udev 255 or not running dbus-check; the bus policy with default allow, with
everybody in place of wheel, with wheel owning the name, or with no rule for wheel; dbus-check ignoring the console, the mandatory context or
`send_destination_prefix`.

## 6. What stays open

- **Keystrokes not seen by the helper.** A Logitech receiver's vendor (HID++) interface keeps its access, and in DJ mode the keystrokes of the
  keyboards paired with it arrive there (Solaar needs that interface). The same holds for any device that sends keys in vendor reports.
- **Vendor interfaces stay writable.** A program of the person can still reprogram a keyboard through its lighting interface, where the maker allows
  macros or firmware updates there.
- **RGB that may stop.** Where a device's lighting interface also declares keys, OpenRGB loses it. Which real devices do so was not checked: no
  real descriptor was read for this record. [UNTESTED]
- **The USB node of a keyboard without a boot interface** keeps its access (seen with udevadm 262.1, the "lighting declares keys" device).
- **Other ways in that this does not touch:** `/dev/uinput` stays with the person at the screen (Steam Input), so a program can still make up a
  keyboard of its own; X11 clients can read each other's keys through Xwayland; members of `input` read every input node (KI-53); a keyboard that
  input_id or the hardware database calls a joystick keeps its access; OpenRGB's i2c line. A device that systemd's hardware database calls a debug
  appliance loses `xaccess-debug-appliance` with `uaccess` on its keyboard and mouse nodes; whether a real one has such nodes was not checked. Another
  `xaccess-*` tag on an input node (none in systemd v262.2; Bazzite's own rules were not read) stops the build.
- **KI-108:** a member of `wheel` can still call the service; the person at the screen is in `wheel`, so their own programs (not Flatpak apps,
  whose system bus is filtered) can still do all of section 2 to their own session. Owning the name and calling it from other accounts is closed.
  The service itself still has no caller check, `set_config_dir` still takes any folder, and preset names are still not cleaned: those need
  input-remapper ([draft](upstream-drafts/input-remapper-dbus.md)). Whether input-remapper's issue tracker already has a report was not checked
  (GitHub's API was not reachable from this session).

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
   Steam Input works.
7. Steam and two games (one native, one under Proton) take keyboard and mouse input, in the desktop and in Gaming Mode.
8. If OpenRGB is used: it still sets the keyboard's and the mouse's colours. If not, which hidraw node it opens (`strace -e openat`) and what step 3
   says of that node.
9. If Solaar is used: it still shows the receiver and its devices.
10. input-remapper: the GUI opens as the owner, applies a preset, and the preset loads again at the next login. Then
    `sudo setpriv --reuid=nobody --regid=nobody --clear-groups busctl call inputremapper.Control /inputremapper/Control inputremapper.Control hello s x`
    is refused with `AccessDenied`, and the same command as the owner without `sudo setpriv` is answered.

## 8. Files

- `tools/udevadm-cases.py`, `tools/dbus-policy-cases.py`, `tools/planted-faults.py`: what made the outputs (each says how to run it).
- `udevadm/`: the summaries of the three udev versions and sample outputs; `dbus/`: the bus runs.
- `tests-on-old.txt`, `tests-on-new.txt`, `planted-faults.txt`, `whole-suite.txt`.
- `udev-check-base-like.txt`: udev-check on systemd v262.2's own rules, hardware database and tmpfiles.d (not the base itself), with the rule as first
  written (stops the build) and as committed (passes).
- `upstream-drafts/`: [openrgb-uaccess.md](upstream-drafts/openrgb-uaccess.md) and [input-remapper-dbus.md](upstream-drafts/input-remapper-dbus.md),
  not filed ([docs/upstream/README.md](../../docs/upstream/README.md)).
