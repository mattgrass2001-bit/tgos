# The mainboard's service bus (E-486, D-237, KI-265)

2026-12-22, for the version after 0.1.10.

A PC has small serial buses (I2C, and its relative SMBus) on which the mainboard talks to its parts: the memory modules' own description, voltage regulators, fan and temperature chips, lighting, and in laptops the touchpad and sometimes the
keyboard. The base gives all of them to every program of the person at the screen, for one program that lights memory modules and mainboards. TGOS now keeps them for root, unless the PC's owner opens them or already had that program.

## What the base does

`60-openrgb.rules` (package `openrgb-udev-rules`, base 45.20261221) has this line, and three files in `/usr/lib/modules-load.d` load `i2c-dev`, the driver behind these nodes, at every start:

```
KERNEL=="i2c-[0-99]*", TAG+="uaccess"
```

OpenRGB itself is not in the image. `ujust openrgb install` puts it into `~/Applications`.

Read in the kernel 7.3.9:

- `drivers/i2c/i2c-dev.c` asks for no privilege. Whoever may open the node may send anything to any address on the bus, also to an address that a driver of the kernel is using (`I2C_SLAVE_FORCE`, `I2C_RDWR`).
- On many Intel PCs the firmware sets "SPD Write Disable", and then the chipset itself refuses to write to the memory modules' descriptions (`drivers/i2c/busses/i2c-i801.c` reads and logs that bit). `i2c-piix4.c` (AMD) knows nothing of the
  kind, so there it depends on the module.

## What that means

- **Damage that stays.** The description on a memory module (SPD) is a small memory chip that can be written. With a broken one a PC may not start any more. An older read-me of OpenRGB ([in a copy of the project](https://github.com/fjardon/OpenRGB);
  the project's own pages did not answer) calls the probing of this bus "a potentially dangerous operation if you don't know what you're doing", and says that lights or whole boards of one maker broke when certain parts were only read out.
- **An attack below the system.** [AMD's bulletin on CVE-2024-21944](https://www.amd.com/en/resources/product-security/bulletin/amd-sb-3015.html) ("BadRAM") describes how a changed description makes a module look larger than it is, so that two
  addresses reach the same memory. The bulletin counts on somebody with the module in hand, with the kernel's rights on a PC whose module is not locked, or with control over the firmware's updates, and it is about servers (SEV-SNP). With the base's rule a program needs none of the
  three to write to this bus. What such a module does to a PC with TGOS was not looked into; TGOS's checks do not see it.
- **Input.** Where a laptop's touchpad or keyboard is on such a bus, a program could talk to it past the rules that keep programs from reading keys ([D-075](../../../docs/decisions.md#d-075)). Not tried.

Nothing of this was tried, here or on a PC: a wrong write can break hardware for good. We know of no program that does it through this rule, and did not search for one at length.

## What was done

`72-tgos-mainboard-bus.rules` is read after the base's rules and before systemd's step that gives the access. It takes the tag away from every I2C bus, except:

| Bus | Why it stays |
|---|---|
| of a graphics card (PCI class 0x03) | KDE sets the brightness of monitors over it, and the base has a rule of its own for these (`60-ddcutil-i2c.rules`) |
| of a DisplayLink dock (`evdi`) | the same |
| of a USB device | somebody plugged it in. The two USB bridges that Intel builds into laptops (drivers `usbio-bridge` and `ljca`), with a camera's sensor behind them, are closed |
| all of them, where the file `/etc/tgos/programs-may-use-the-mainboard-bus` is | the PC's owner wants it |

`ujust tgos-mainboard-bus on` makes that file and opens the buses at once. `off` removes it and closes them at once; udev never takes access back that it gave, so the program does that itself. A program that already uses a bus keeps it until it
ends. Without a word the command says how things stand.

**Who uses OpenRGB keeps the lights with an update.** At the first start with this rule `tgos-mainboard-bus.service` looks for OpenRGB: its AppImage in `~/Applications` (where Bazzite's recipe puts it), an entry in the person's application menu
or in what starts at login, the settings that it writes (`~/.config/OpenRGB`), the Flatpak, or a package. If one of them is there, the service makes the file itself. It asks once on each PC. Not found is a copy that lies somewhere else and was
never started. A program that is already on the PC before that update could make up such a file; it had the access until then anyway.

**What it costs.** Somebody who installs OpenRGB later sees no memory modules and not every mainboard in it until they run `ujust tgos-mainboard-bus on`. Lights of USB devices are not concerned.

The build's check of udev rules (`image/build/udev-check.py`) now knows the I2C buses. A new rule of the base that gives them away stops the build until somebody has read it, and OpenRGB's rule passes only while TGOS's file is there to take the access back.

## Seen

| What | Level | How |
|---|---|---|
| Ten kinds of buses, with the base's two rules and systemd's step: all open without the new rule; with it only those of graphics cards, a dock and a USB adapter; all with the PC owner's file | UNIT, in a model of udev | `tests/test_mainboard_bus.py` |
| `on`, `off`, the search for OpenRGB in eight places, the recipe | UNIT, in a made-up PC | the same |
| The build's check passes the base's real rules and stops two others | UNIT | `tests/test_base_checks.py` |
| A whole PC | VIRTUAL, 9 of 9 checks on the version after the review ([output](vm/bus-7.3.9.txt)); on 0.1.8 the program opens the memory modules' bus ([output](vm/bus-0.1.8.txt)) | the VM case `the-mainboards-bus`: a program opens the node and sends nothing |

Not shown: that KDE still sets the brightness of a monitor on a real graphics card (only the model says so), a real mainboard, OpenRGB itself, a laptop's touchpad or camera, a DisplayLink dock (that its buses have a parent named `evdi` was read
in the driver).

## Review

An independent reviewer read the first version, the base's rules, systemd 262 and the drivers. The rule and the program held, and no player loses the brightness of monitors as far as it can be read. Eight points were taken in: OpenRGB is looked for in
more places; `off` works at once (the first version said "only root" while the access was still there); the bridges inside laptops are closed; the advice for older versions in KI-265 says when to delete its file; the build's check knows that a
bus's name is no product, and that the rule of the base needs TGOS's file; the program sets its own `umask`; and several sentences here were corrected.

## What stays open

- `/dev/port`, which the same file gives away. The kernel asks for `CAP_SYS_RAWIO` when it is opened, so the rule changes nothing.
- The buses of graphics cards. The card's own chips can be on them as well as the monitors.
- Whoever switches the buses on for OpenRGB gives them to every other program too.
