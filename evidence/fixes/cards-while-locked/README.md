# New cards and FireWire devices wait while the PC is locked (E-554, E-555; D-275, D-276; KI-322, KI-323)

2026-12-23, for the version after 0.1.10. It goes on from the same rule for [USB devices](../usb-while-locked/README.md) (E-552) and for [PCI Express and Thunderbolt](../pci-while-locked/README.md) (E-553).

## Why

Two more sockets can be reached from outside while a PC is locked:

- **The slot for SD cards.** The kernel makes a disk of a new card at once and reads its partition table. And what is in the slot need not be a disk: with SDIO it can be a device, and says by its numbers which driver it wants. The base's kernel (7.3.9-ogc1.1) has 22 drivers that a device can have loaded by these numbers, 17 of them for Wi-Fi. Some small
  laptops and tablets have their own Wi-Fi at this bus, inside. Some readers take memory sticks too, with drivers of their own.
- **FireWire.** Few PCs still have it, most of them on a card for audio. The kernel has 12 drivers for it. The one for disks (`firewire_sbp2`) opens the controller's direct way to the lowest 4 GB of the PC's memory for the disk (`fw_device_enable_phys_dma`, `drivers/firewire/sbp2.c`): the disk then reads and writes there without asking. Only the IOMMU
  stands in its way.

[E-550](../card-when-unlocked/README.md) keeps root from mounting a card before the PC is unlocked. The kernel had read it by then.

## What was done

`tgos-devices-while-locked.service` holds four more of the kernel's buses back: `mmc` (SD cards and other memory cards), `sdio` (devices in the card slot), `memstick` and `firewire`. They have the same switch as PCI Express (`drivers_autoprobe`), so everything in [E-553's record](../pci-while-locked/README.md) about what waits, what comes
back and what happens when the program ends holds here too. There are no exceptions like the bridges there.

What was there while the PC was unlocked works at once when it comes back:

- an SD card by its own number (CID), its size and its slot. The kernel names a card by its slot and a number that the card chooses, and may choose anew each time, so the name does not count;
- a FireWire device by its number (GUID), because the kernel counts these devices;
- a device in the card slot by its maker, model, kind and slot. A memory stick has nothing but its kind and its slot.

A card that comes back is still not mounted before the unlocking (E-550).

## What this does not do

- **A reader that is a USB disk to the PC** needs another way: [below](#card-readers-at-usb-and-dvd-drives-e-555).
- **eSATA.** A disk that is plugged in there is read as before, and not mounted.
- **The kernel's own code** still talks to a new card or device to learn what it is.
- **A copy** of the number of a card that was there gets that card's driver.
- PC Card slots (`pcmcia`) are left out. We know of no PC that has one and starts TGOS with Secure Boot.
- The first minute after a start, as with USB.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1) and SD cards in QEMU's slot: a card works while the screen is open, and goes on when it is locked; another one waits, and the kernel makes no disk of it; the first one comes back and works; the other one works after the unlocking; the program is killed and goes on from there; a sleep; the program is stopped | VIRTUAL (a small VM with the kernel, Python and the program; the screen is a stand-in): 11 of 11 checks | [`small-vm/guest.py`](small-vm/guest.py), started by [E-552's `run.py`](../usb-while-locked/small-vm/run.py) with the word `card`; [output](small-vm/output.txt) |
| An SD card that chooses another number in its name, a card in another slot, devices in the card slot, and FireWire devices that are counted anew | UNIT, with a stand-in for the kernel | `tests/test_devices_while_locked.py` |
| @@SEEN554@@ | | |

QEMU has no device for the card slot, no memory stick and no FireWire. That they behave like the rest is read in the kernel's source (`drivers/base/dd.c`, `drivers/mmc/core`, `drivers/memstick/core`, `drivers/firewire`) and **[UNTESTED]**.
All of QEMU's SD cards have the same number, so the VM tells them apart by their size. That a card with the same number is changed for another during a sleep could not be tried: the kernel itself does not see that.

## Card readers at USB, and DVD drives (E-555)

Many card readers, also built-in ones, are USB disks to the PC. The reader was there before the PC was locked, so it goes on, and a new card is not a new device: the kernel asks the reader every two seconds whether its card has changed. When it has, the kernel says so, `udev` opens the disk to see what is on it, and the kernel reads the
partition table. The same holds for a disc in a DVD drive.

The question has a switch, `events_dfl_poll_msecs` of the kernel's `block` part. `udev` sets it to two seconds at the start of the PC. `tgos-devices-while-locked.service` sets it to 0 when the PC is locked, notes what it was, and sets it back at the unlocking. The kernel then asks each reader at once.

What to know about it:

- **A card that is taken out** while the PC is locked is noticed at the unlocking. When a program uses a card that is no longer there, and another one is in its place, the reader says so with its next answer, and the kernel refuses to read or write from then on (`drivers/scsi/scsi_lib.c`, `UNIT_ATTENTION`). Nothing gets onto the wrong
  card.
- **The button of a DVD drive** whose disc is mounted does nothing until the unlocking, because the kernel hears of the button by the same question.
- **A program that opens the reader's disk** while the PC is locked makes the kernel look at the card. The image has none that does so for a card reader, as far as we know.
- **A DVD drive at SATA** may say by itself that a disc is new. `udev` then looks at it as before (`60-block.rules`), and the kernel reads it.
- **A drive with an interval of its own** (`events_poll_msecs`) is still asked. No rule of the base sets one.

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1) and a card reader at USB: the kernel sees a card while the screen is open; when it is locked and another card is put in, it goes on with what it knew and reads nothing; so it stays when the program is killed and starts again; at the unlocking it sees the other card; the program is stopped. The control: without the program the kernel sees a new card at the lock screen | VIRTUAL (the small VM): 6 of 6 checks | [`small-vm/guest.py`](small-vm/guest.py), [output](small-vm/output.txt) |
| The switch is written once, its value is kept over a crash, and it stays off where it was off before | UNIT; 9 planted faults are all noticed | `tests/test_devices_while_locked.py` |
| @@SEEN555@@ | | |

## Review

Of E-554: an independent reviewer read the change and the kernel's source for the four buses, ran the small VM, and added 15 checks of their own to it: the bus that appears only while the PC is locked, a card that is taken out or changed during a sleep, eight cards put in close to an unlocking, and others. All passed. They found no way
in which a system disk, a Wi-Fi card at one of these buses or a known card is lost, and that 23 unit tests fail without the change.

What was corrected after it: three sentences here that said more than is known (that most cards choose another number each time, that a FireWire disk reaches the whole memory, and what is counted as a driver); the program says that it lives between two devices at the unlocking; and the small VM checks that the kernel gives the attributes that
the program reads.

One point stays: a known card that is failing can hold the program up for the seconds that the kernel tries to read it, and with it a keyboard that comes back in the same moment ([E-553](../pci-while-locked/README.md) has the same limit for a slow driver).

@@REVIEW555@@
