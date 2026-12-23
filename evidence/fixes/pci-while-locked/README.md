# New PCI Express and Thunderbolt devices wait while the PC is locked (E-553; D-274; KI-321)

2026-12-23, for the version after 0.1.10. It goes on from [the same rule for USB devices](../usb-while-locked/README.md) (E-552).

## Why

A Thunderbolt or USB4 socket carries PCI Express, and so do OCuLink and ExpressCard. A device there says by its numbers which driver it wants, as a USB device does. The base's kernel has 568 loadable drivers for PCI devices and 24 that are built in, and most of them were written for
cards that somebody screws into the PC, not for what a stranger plugs in.

Thunderbolt has a lock of its own: `boltd` decides whether a new device gets its PCI Express connection. On a PC whose firmware protects the memory with the IOMMU, as today's PCs do, `boltd` lets every new device in by itself, also at the lock screen (its policy `iommu`; read in the program's own words, not tried). The IOMMU keeps
such a device from reading the memory at will. It does nothing for the driver that then reads what the device sends.

## What was done

The service of E-552 looks at the buses `pci` and `thunderbolt` too, and is called `tgos-devices-while-locked.service` now. While nobody is logged in at the PC's own screen, or that screen is locked, it sets the kernel's switch `drivers_autoprobe` of these buses to 0. A new device then gets no driver by itself. When
somebody unlocks the PC, each device that waited gets its driver, without a question.

Not held back:

- **Bridges and USB controllers.** They get `pcieport` and `xhci_hcd` by name. A dock may have its keyboard at a USB controller of its own. What is plugged in at that controller is looked at like any USB device, so a disk there waits.
- **What was there before**, in the same slot and with the same numbers, while the PC was unlocked. A dock comes back like that after a sleep.

The switch also stops a driver that is loaded while the PC is locked from looking for devices. Some people take the driver of their Wi-Fi card out before each sleep and load it again after it. So the program sees when a driver is new, and asks for the devices that were there before.

A device that came while the PC was falling asleep, before the program had closed the bus, has its driver taken away again after the wake-up.

On the bus `thunderbolt` itself only connections to another PC have drivers (a network over the cable). A new one waits like the rest.

To switch it off, together with the rule for USB devices: `sudo systemctl mask --now tgos-devices-while-locked.service`.

## What this does not do

- **The kernel itself still sets a new device up**: it reads its description, gives it addresses and an IOMMU group. That code cannot be held back this way.
- **Two devices of the same model look the same.** A PCI device has no serial number that every device shows. Whoever builds one with the numbers of a device of the PC, and puts it in that device's place, gets that device's driver.
- **DisplayPort** over the cable is not touched. A screen at a dock works.
- **Before the login**, in the first minute after a start, everything is let in, as with USB.
- A bridge or USB controller by a stranger reaches the two drivers above.
- An external graphics card (eGPU) that is plugged in for the first time while the PC is locked stays dark until the unlocking.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1) and the slots' own hot plug: an SSD and a network card wait; a USB controller with a keyboard works, and a card reader there waits; a network card that was there comes back; its driver is taken out and loaded again; a card that is plugged in during a sleep waits; the program is killed and goes on from there; what got a driver before the program ran loses it; everything works after the unlocking, and after the program is stopped | VIRTUAL (a small VM with the kernel, Python and the program; the screen is a stand-in): 16 of 16 checks | [`small-vm/guest.py`](small-vm/guest.py), started by [E-552's `run.py`](../usb-while-locked/small-vm/run.py) with the word `pci`; [output](small-vm/output.txt) |
| The program's decisions | UNIT, with a stand-in for the kernel | `tests/test_devices_while_locked.py` |
| @@SEEN553@@ | | |

No Thunderbolt was there: QEMU has none. Its slots are plain slots of PCI Express, and the devices in them are QEMU's. That a Thunderbolt dock behaves like them is read in the kernel's source and **[UNTESTED]**, and so is a connection between two PCs.

## Review

@@REVIEW553@@
