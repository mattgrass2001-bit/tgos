# Report of the independent test: udev-check.py relaxations (e633d6c -> 0a9dc70)

Verdict: **needs_fixes**

Where it was run: a cloud container (VIRTUAL). systemd/udevadm there is **255**, not the base's version. The real base
and the development PC were not used. We also read the systemd source at v255, v258 and main (fetched 2026-12-15). The
repo was not changed. The scratch copy with the fix is `/tmp/prover-udev/repo-copy`.

Scripts:
- `harness.py`: builds each test root and runs the old and new check.
- `make_cases.py`: writes `cases.json`. `cases-all.json` also has the control cases.
- `harness-fix.py`: runs the new check against the tester's fix.
- `sysattr_paths.py`: asks libsystemd 255 for sysfs attributes.
- `proverfix.diff`, `proverfix-test.diff`: the suggested fix and its one test change.

Exit codes below are what the scripts printed; 1 means the build stops.

## F1 (high): the ATTR shortcut for real hardware fails open on path forms

Example rule (every USB keyboard's event node readable and writable by everyone):

    SUBSYSTEM=="input", KERNEL=="event*", ATTR{/device/id/bustype}=="0003", MODE="0666"

- Old check: 1. New check: 0. (UNIT)
- The same happens with `ATTR{.//device/...}`, `ATTR{//device/...}`, `ATTR{%Pdevice/...}`, `ATTR{%cdevice/...}` and
  `ATTR{$parentdevice/...}`, and with `TAG+="uaccess"` or `RUN` in place of `MODE`. That is cases A1 to A8; every one
  was old 1, new 0. (UNIT)
- udev really reads the parent's attribute for all of these forms:
  - libsystemd 255 returned `device/features` for `/device/features`, `.//device/features`, `//device/features` and
    `/./device/features` on `/sys/class/block/vda`. (UNIT)
  - `udevadm test` 255 on ttyS0 matched `ATTR{/device/uevent}`, `ATTR{.//...}`, `ATTR{//...}`, `ATTR{%Pdevice/uevent}`,
    `ATTR{%cdevice/uevent}` and `ATTR{$parentdevice/uevent}`. An attribute name that holds `%` or `$` is expanded
    before it is read (`rule_get_substitution_type`, which is the same in v255, v258 and main). `%P` is empty when the
    parent has no node; `%c` is empty when no PROGRAM ran. (UNIT)
  - In main, `device_chase` still joins the path onto the device's own folder first (source read; not run).
- Fix: answer exactly only for plain names, `re.fullmatch(r"(power/)?[A-Za-z0-9_-]+", attr)`, and not for
  `device`, `subsystem`, `driver` or `module`. Every other form falls through to MAYBE. With this fix:
  - A1 to A8 stop the build.
  - Both `40-usb_modeswitch` shapes and `80-gpu-reset` still pass (E1, E2).
  - All 242 tests pass.
- The same root cause already existed in the branch for made-up devices; this is not new in the diff:

      SUBSYSTEM=="input", KERNEL=="input*", ATTR{/name}=="Foo*", RUN+="/usr/bin/x '%s{name}'"

  Old 0, new 0 (E4, UNIT). It runs a root program, with a name that the uinput program chose, in its command line. Fix:
  treat any `%` or `$` in the name as MAYBE, and remove leading `/`, `./` and `//` before taking off `device/`.

## F2 (medium): devname_fixed() misses three ways to give DEVNAME another value

Example (one hwdb file sets `DEVNAME=/dev/input/js0 /etc/important`, matched on `tgos:*`):

    10-a.rules:  SUBSYSTEM=="input", KERNEL=="js*", IMPORT{builtin}="hwdb 'tgos:x'"
    51-these-are-not-joysticks-rm.rules:  SUBSYSTEM=="input", KERNEL=="js*", RUN+="/bin/rm %E{DEVNAME}"

- Old check: 1. New check: 0. (B1, UNIT)
- The other two ways:
  - `IMPORT{cmdline}="DEVNAME"`: old 1, new 0. (B2, UNIT)
  - `IMPORT{parent}` with a pattern that udev expands, `"DEV%cNAME"` or `"$env{WHICH}"`: old 1, new 0. (B3, B4, UNIT)
- What udev 255 did in `udevadm test` (UNIT):
  - A hwdb property `DEVNAME` went into `%E{DEVNAME}`. The run line was
    `E=/tmp/prover-from-hwdb /tmp/prover-hwdb-second`, so the second word becomes a second argument to `rm`.
  - The same held for `IMPORT{program}` and `IMPORT{file}`.
  - The `IMPORT{parent}` pattern is expanded. In the source (v255), `IMPORT{cmdline}` adds the property with no filter.
  - `$devnode` stayed `/dev/ttyS0` every time.
  - A RUN is expanded when its rule is read. A RUN written before the import showed `/dev/ttyS0`, so only imports
    earlier in rule order matter.
- What stays sound:
  - `ENV{DEVNAME}=` is refused. udevadm 255 said "Invalid ENV attribute. 'DEVNAME' cannot be set." In v258 and main,
    `device_property_can_set` lists DEVNAME. That list is only used for `ENV`, not for imports.
  - `IMPORT{db}` is not expanded (v255 source), so B6 is not a real way around.
- Effect: root deletes paths that the base's hwdb or command line chose. That is not a give-away by itself, but the
  check's own model counts every root program.
- Fix (in `proverfix.diff`, all tests pass, B1 to B4 stop, E3 passes):
  - `devname_fixed` also fails when a hwdb property fits DEVNAME (with no hwdb sources at all, it fails closed), when an
    `IMPORT{cmdline}` fits DEVNAME, or when an `IMPORT{parent}` pattern has `%` or `$`.
  - `$devnode` and `%N` always pass, because they are the node's own name.
  - One test needs a hwdb.d file, as a real base has one (`proverfix-test.diff`).
- Still open, THEORETICAL: what an `IMPORT{program}` prints. The code comment admits this, but the KNOWN reasons never
  asked whether a program can print `DEVNAME=`.
  - `80-libinput-device-groups.rules` (KNOWN) runs `libinput-device-group`. From memory, it prints the input device's
    `phys` attribute raw, and any uinput program chooses `phys`. A newline in it could add a `DEVNAME=` line. Not run;
    libinput source not reachable.
  - B5: that KNOWN line, then a `90-x.rules` rm rule for `event*` nodes: old 1, new 0. (UNIT)
  - Suggested fix: keep a table of the properties each KNOWN program prints, or keep a rm rule only when no
    `IMPORT{program}` came before it for the same kind of device in `for_device` order.

## F3 (low to medium): ENV{DEVNAME} and ENV{SUBSYSTEM} are now answered exactly for real hardware, even after an import

Example:

    SUBSYSTEM=="hidraw", IMPORT{file}="/run/hid-names"
    ENV{DEVNAME}=="/dev/dri/card0", MODE="0666"

- Old check: 1. New check: 0. (A12, UNIT)
- The hwdb version of this is A13: old 1, new 0. (UNIT)
- udev 255 showed that these imports change the property (F2).
- Fix (in the diff): answer exactly only while nothing in `env` fits the name. `IMPORT{parent}` with `%` or `$` adds `*`
  to `env`.
- A smaller point:

      ENV{DEVNAME}=="/dev/input/event[3-9][0-9][0-9]", MODE="0666"

  Old 1, new 0 (A11, UNIT). `NUMBERS` has no event, js or mouse number between 256 and 1022. From memory, the kernel
  gives dynamic minors there (event256 to event1023); not read this session. `KERNEL==` already had this gap before the
  diff: A11b was old 0, new 0. Fix: add sample numbers such as 256, 300, 511 and 999.

## F4 (medium): KNOWN matches a rule's text only, and four new entries have no condition of their own

- These four pass in a file that holds only that line, with no gate at all. Old 1, new 0 each (C1 to C4, UNIT):
  - `11-dm-lvm` `IMPORT{program}`
  - `99-fanatec-wheel-perms` `RUN{program}`
  - `99-fanatec` `RUN` (`/bin/sh -c`)
  - `99-razer` `GROUP:="plugdev"`
- For `99-razer` the reason itself says that the file's test of Razer's USB number "was not seen". Without that test,
  every keyboard and mouse event node goes to `plugdev`, and `:=` makes that final.
- The reasons for the three programs still hold without a gate (`$devnode`, `$env{DM_NAME}`), so those are low.
- Fix: read the whole files in the base. Pin entries whose safety depends on the file's gate to the whole file (its
  sha256) or to the gate lines.
- The other new reasons look right:
  - `70-uaccess` `ID_GPHOTO2`: its safety depends on hwdb content that is not pinned.
  - `90-dolphin-motion`, `80-stelladaptor`, `99-fanatec` `0eb7` `GROUP`: no problem found.
  - `KNOWN_LINES` (lp, major 6): sound.

## F5 (medium; an old gap in the model, made wider)

A root program that runs for a device other than the node (the USB device, an interface, the input parent) is not
judged.

Example (the shape of a `40-usb_modeswitch` rule):

    ATTR{idVendor}=="046d", RUN+="/bin/sh -c 'chmod 0666 /dev/hidraw*'"

- Old check: 1. New check: 0. (A10, UNIT)
- The old check stopped it only by accident. With `SUBSYSTEM=="usb"` added, both checks pass it (A10b: old 0, new 0).
- Fix: look at the `RUN`, `PROGRAM` and `IMPORT{program}` values of every rule, whatever device it is about. Flag any
  that name an input node path (`/dev/uhid`, `/dev/uinput`, `/dev/vhci`, `/dev/hidraw`, `/dev/usb/hiddev`,
  `/dev/usbmon`, `/dev/input`) or use `chmod`, `chown`, `chgrp`, `setfacl` or the `uaccess` builtin.

Not in the diff (THEORETICAL): `/dev/bus/usb` is not in `NODES`. A user who can write a keyboard's usbfs node, for
example through `plugdev`, `games` or `uaccess`, can detach usbhid and read the keys.

## Each relaxation as its comment states it

1. **Removing the node**
   - Sound for `$devnode` and `%N`.
   - For `%E{DEVNAME}` and `$env{DEVNAME}`, the claim that "no rule can change DEVNAME" is incomplete: hwdb, cmdline,
     expanded parent patterns and program output can all change it (F2).
2. **ATTR on real hardware**
   - The idea is right: the class device's own attributes are only `dev`, `uevent` and `power/`. That comes from memory
     of the kernel; there was no such device in the container to look at.
   - `!=` on a missing attribute does not match in udev 255: seen in the run, where the `ATTR{prover_missing}!="x"`
     rule did not apply. main's source reads the same.
   - The path regex fails open (F1).
   - The exact answer for DEVNAME and SUBSYSTEM ignores imports (F3).
3. **KNOWN and KNOWN_LINES**
   - The entries and their reasons are mostly correct.
   - Matching by text alone lets lines whose meaning depends on the rest of their file pass (F4).

Container state: the test rules, `/etc/udev/hwdb.bin`, `/run/udev/data` and `/run/udev/tags` that this work created
were all removed.
