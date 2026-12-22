# The mainboard's service bus (E-486, D-237, KI-265)

2026-12-22, for the version after 0.1.9.

A PC has small serial buses (I2C, and its relative SMBus) on which the mainboard talks to its parts: the memory modules' own description, voltage regulators, fan and temperature chips, lighting, and in laptops the touchpad and sometimes the
keyboard. The base gives all of them to every program of the person at the screen, for one program that lights memory modules and mainboards. TGOS now keeps them for root, unless the owner opens them or already had that program.

## What the base does

`60-openrgb.rules` (package `openrgb-udev-rules`, base 45.20261221) has this line, and three files in `/usr/lib/modules-load.d` load `i2c-dev`, the driver behind these nodes, at every start:

```
KERNEL=="i2c-[0-99]*", TAG+="uaccess"
```

OpenRGB itself is not in the image. `ujust openrgb install` puts it into `~/Applications`.

Read in the kernel 7.3.9:

- `drivers/i2c/i2c-dev.c` asks for no privilege. Whoever may open the node may send anything to any address on the bus, also to an address that a driver of the kernel is using (`I2C_SLAVE_FORCE`, `I2C_RDWR`).
- `drivers/i2c/busses/i2c-i801.c` (Intel) lets nobody write to the memory modules' description where the firmware has set "SPD Write Disable". `i2c-piix4.c` (AMD) has no such check, so there it depends on the module.

## What that means

- **Damage that stays.** The description on a memory module (SPD) is a small memory chip that can be written. With a broken one a PC may not start any more. [OpenRGB's own page](https://github.com/fjardon/OpenRGB) calls the probing of this bus
  "a potentially dangerous operation if you don't know what you're doing" and reports mainboards of one maker that broke.
- **An attack below the system.** [AMD's bulletin on CVE-2024-21944](https://www.amd.com/en/resources/product-security/bulletin/amd-sb-3015.html) ("BadRAM") describes how a changed description makes a module look larger than it is, so that two
  addresses reach the same memory. The bulletin counts on somebody with the module in hand, or with the kernel's rights on a PC whose module is not locked. With the base's rule a program needs neither the one nor the other to write to this bus. TGOS's checks do not see such a module.
- **Input.** Where a laptop's touchpad or keyboard is on such a bus, a program could talk to it past the rules that keep programs from reading keys ([D-075](../../../docs/decisions.md#d-075)). Not tried.

Nothing of this was tried, here or on a PC: a wrong write can break hardware for good. No program that does it on Linux through this rule is known to us.

## What was done

`72-tgos-mainboard-bus.rules` is read after the base's rules and before systemd's step that gives the access. It takes the tag away from every I2C bus, except:

| Bus | Why it stays |
|---|---|
| of a graphics card (PCI class 0x03) | KDE sets the brightness of monitors over it, and the base has a rule of its own for these (`60-ddcutil-i2c.rules`) |
| of a DisplayLink dock (`evdi`) | the same |
| of a USB device | somebody plugged it in, and the mainboard is not behind it |
| all of them, where the file `/etc/tgos/programs-may-use-the-mainboard-bus` is | the owner wants it |

`ujust tgos-mainboard-bus on` makes that file and opens the buses at once. `off` removes it, and the buses are closed from the next start on. Without a word it says how things stand.

**Nobody loses their lights with an update.** At the first start with this rule `tgos-mainboard-bus.service` looks for OpenRGB: its AppImage in `~/Applications` (where Bazzite's recipe puts it), an entry in the person's application menu, the
Flatpak, or a package. If it is there, the service makes the file itself. It asks once on each PC. A program that is already on the PC before that update could make up such a file; it had the access until then anyway.

**What it costs.** Somebody who installs OpenRGB later sees no memory modules and not every mainboard in it until they run `ujust tgos-mainboard-bus on`. Lights of USB devices are not concerned.

The build's check of udev rules (`image/build/udev-check.py`) now knows the I2C buses. A new rule of the base that gives them away stops the build until somebody has read it.

## Seen

| What | Level | How |
|---|---|---|
| Eight kinds of buses, with the base's two rules and systemd's step: all open without the new rule; with it only those of graphics cards, a dock and a USB adapter; all with the owner's file | UNIT, in a model of udev | `tests/test_mainboard_bus.py` |
| `on`, `off`, the search for OpenRGB in five places, the recipe | UNIT, in a made-up PC | the same |
| The build's check passes the base's real rules and stops two others | UNIT | `tests/test_base_checks.py` |
| A whole PC | @@VM486@@ | the VM case `the-mainboards-bus`: a program opens the node and sends nothing |

Not shown: a real mainboard, OpenRGB itself, a laptop's touchpad, a DisplayLink dock (that its buses have a parent named `evdi` was taken from the driver's name, not seen).

## What stays open

- `/dev/port`, which the same file gives away. The kernel asks for `CAP_SYS_RAWIO` when it is opened, so the rule changes nothing.
- The buses of graphics cards. The card's own chips can be on them as well as the monitors.
- Whoever switches the buses on for OpenRGB gives them to every other program too.
