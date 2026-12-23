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

- **Bridges and USB controllers.** They get their driver by name: `pcieport` for a bridge, and `xhci_hcd`, `xhci-pci-renesas`, `ehci-pci`, `ohci-pci` or `uhci_hcd` for a USB controller. A dock may have its keyboard at a USB controller of its own. What is plugged in at that controller is looked at like any
  USB device, so a disk there waits.
- **What was there before**, in the same slot and with the same numbers, while the PC was unlocked. A dock comes back like that after a sleep.

The switch also stops a driver that is loaded while the PC is locked from looking for devices. Some people take the driver of their Wi-Fi card out before each sleep and load it again after it. So the program sees when a driver is new, and asks for the devices that were there before.

The kernel says that a device is there a moment before it lets a driver have it (`pci_bus_add_device`). So the program looks again after 1, 2, 4, 8 and 16 seconds, and for 30 seconds it asks for a device that came back, or that came just before the PC was locked. When a driver takes longer than a second to fail, it is not asked again before the unlocking.

Some drivers do not stay loaded when they find no device. As far as we know NVIDIA's is one. A device that waited and still has no driver after the unlocking is therefore announced to `udev` once more, which loads the driver again. Not tried with such a card.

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
- On some older PCs the Thunderbolt controller itself is there only while something is plugged in. When nothing was plugged in since the start of the PC, it is a new device too, and waits with the dock's PCI Express devices. The kernel's source says so; nobody has tried it.
- **A slow driver holds the program up.** While the driver of a graphics card at a returning dock starts, which can take seconds, a keyboard at the same dock waits, and so does an unlocking. USB controllers and bridges come first, so the keyboard's own controller is ready by then.
- A device whose numbers change while the PC is locked waits, for example after an update of its firmware. So do virtual functions (SR-IOV) that somebody switches on then.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1) and the slots' own hot plug: an SSD and a network card wait; a USB controller with a keyboard works, and a card reader there waits; a network card that was there comes back; its driver is taken out and loaded again; a card that is plugged in during a sleep waits; the program is killed and goes on from there; what got a driver before the program ran loses it; everything works after the unlocking, and after the program is stopped | VIRTUAL (a small VM with the kernel, Python and the program; the screen is a stand-in): 16 of 16 checks | [`small-vm/guest.py`](small-vm/guest.py), started by [E-552's `run.py`](../usb-while-locked/small-vm/run.py) with the word `pci`; [output](small-vm/output.txt) |
| With the same kernel, docks of eight devices each: a known one comes back whole, and a USB disk that is new at it waits and never had a driver; of a new one only the USB controller works; every slot of the VM is taken out and found again at once, and what worked works; everything works after the unlocking | VIRTUAL (the same small VM): 9 of 9 checks. The first version fails 5 of them | the same with the word `dock`; [output](small-vm/docks.txt), [the first version's](small-vm/docks-first-version.txt) |
| The rule for USB devices, with the changed program | VIRTUAL (E-552's small VM): 28 of 28 checks | [E-552's `guest.py`](../usb-while-locked/small-vm/guest.py) |
| The program's decisions. By chance, on 60 stand-ins for a PC in each run of the tests and on 2,000 once, devices come, leave and may have a driver only later, between any two things that the program writes, and the program ends in the middle | UNIT, with a stand-in for the kernel. The version before the second review fails about 4 in 10 of these | `tests/test_devices_while_locked.py` |
| The whole image in a VM, with Plasma's lock screen, `logind`, `udev` and a sleep: a network card waits, also one that is plugged in during the sleep; a USB controller and a keyboard at it work; an SSD comes back to its slot; every device of the PC itself keeps its driver; everything works after the unlocking; the help's way to switch it off | VIRTUAL: 18 of 18 checks. The published 0.1.9 fails 4 of them, as expected | [this build](vm/this-build.txt), [0.1.9](vm/published-0.1.9.txt); the VM case `a-pci-device-waits-until-the-pc-is-unlocked` in `lab/edge-cases.py` |

No Thunderbolt was there: QEMU has none. Its slots are plain slots of PCI Express, and the devices in them are QEMU's. That a Thunderbolt dock behaves like them is read in the kernel's source and **[UNTESTED]**, and so is a connection between two PCs.

## Review

An independent reviewer read the change and the kernel's source, ran the small VM with devices of their own choice, and planted 24 faults in the program, of which the tests noticed 13. What the first version did wrong:

- **A strange USB disk got its driver at a dock with several devices.** The kernel looks for what is plugged in at a new USB controller while the program goes on with the next device of the dock, and the program closed that controller only at the end. Now it closes each controller before it looks at the next device.
- **Devices stayed dead, also after the unlocking**, when many came at once. The kernel had announced them and did not let a driver have them yet, and the program asked only once. When every slot was taken out and found again, the slots themselves, a network card and 23 of 24 SSDs were lost. Now it looks again for a while, and at the unlocking it asks for each device
  that had a driver when the PC was locked, or came after that.
- **With an unreadable note the PC's own disk controller would have lost its driver.** The program writes its note in a way that makes this unlikely. Now whatever works at that moment goes on.
- A device whose driver the administrator had taken away got it back when any driver was loaded while the PC was locked. Now only the new driver is asked.
- USB controllers of older kinds, and two models of Renesas's, waited, and a keyboard at them with them.

Each has a test that fails on the first version.

A second reader, who had not written the change either, looked at these repairs, tried them in the small VM, and found that they hold. In no run did a new device other than a bridge or a USB controller get a driver after the PC was locked. They found four more things, all repaired:

- **A device that came in the moment of the locking could stay without a driver, also after the unlocking.** The kernel gives the devices of a dock their drivers one after the other. One that had none yet looked like one that the administrator had switched off. It happened in 1 of 5 rounds in the small VM, with a quicker stand-in for the screen.
- **A driver that fails slowly was asked again and again**, and an unlocking had to wait for it.
- After an end of the program in the 30 seconds in which a dock comes back, the rest of the dock waited for the unlocking.
- Four changes to the program that the tests did not notice.

The test with devices that come and go by chance was written after that. We also took away each statement of the new part in turn, and changed 29 more: the tests notice all but four, which change nothing that anybody could see.
