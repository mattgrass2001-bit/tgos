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
- **eSATA, and bays for bare SATA disks.** A disk that is plugged in there is read as before, and not mounted.
- **The kernel's own code** still talks to a new card or device to learn what it is.
- **A copy** of the number of a card that was there gets that card's driver.
- PC Card slots (`pcmcia`) are left out. We know of no PC that has one and starts TGOS with Secure Boot.
- The first minute after a start, as with USB.

## Seen

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1) and SD cards in QEMU's slot: a card works while the screen is open, and goes on when it is locked; another one waits, and the kernel makes no disk of it; the first one comes back and works; the other one works after the unlocking; the program is killed and goes on from there; a sleep; the program is stopped | VIRTUAL (a small VM with the kernel, Python and the program; the screen is a stand-in): 11 of 11 checks | [`small-vm/guest.py`](small-vm/guest.py), started by [E-552's `run.py`](../usb-while-locked/small-vm/run.py) with the word `card`; [output](small-vm/output.txt) |
| An SD card that chooses another number in its name, a card in another slot, devices in the card slot, and FireWire devices that are counted anew | UNIT, with a stand-in for the kernel | `tests/test_devices_while_locked.py` |
| The whole image in a VM, with Plasma's lock screen, `logind`, `udisks` and a sleep: a card works and is mounted; it goes on when the PC is locked; another one gets no disk; the first one comes back and works; the other one is mounted after the unlocking, and after a sleep | VIRTUAL: 17 of 17 checks. The published 0.1.9 fails one of them, as expected | [this build](vm/sd-card-this-build.txt), [0.1.9](vm/sd-card-0.1.9.txt); the VM case `a-new-sd-card-waits-until-the-pc-is-unlocked` in `lab/edge-cases.py` |

QEMU has no device for the card slot, no memory stick and no FireWire. That they behave like the rest is read in the kernel's source (`drivers/base/dd.c`, `drivers/mmc/core`, `drivers/memstick/core`, `drivers/firewire`) and **[UNTESTED]**.
All of QEMU's SD cards have the same number, so the VM tells them apart by their size. That a card with the same number is changed for another during a sleep could not be tried: the kernel itself does not see that.

## Card readers at USB, and DVD drives (E-555)

Many card readers, also built-in ones, are USB disks to the PC. The reader was there before the PC was locked, so it goes on, and a new card is not a new device: the kernel asks the reader every two seconds whether its card has changed. When it has, the kernel says so, `udev` opens the disk to see what is on it, and the kernel reads the
partition table. The same holds for a disc in a DVD drive.

The question has a switch, `events_dfl_poll_msecs` of the kernel's `block` part, and each disk can have an interval of its own, `events_poll_msecs`. `udev` sets the first to two seconds at the start of the PC. When the PC is locked, `tgos-devices-while-locked.service` does this:

- A reader that has a card in it gets an interval of its own, half a second. A DVD drive with a disc in it keeps its two seconds. So the kernel notices when the card or disc is taken out, and its folder is taken away as always, by `udisks` or, for a disc, by `systemd`.
- Then the switch goes to 0. Empty readers and drives are not asked.
- When the kernel knows that a reader is empty (its size is 0), its interval ends. The next card waits. A DVD drive counts as empty when `udev` has looked and found no disc.

At the unlocking everything goes back, and the kernel asks each reader at once.

What to know about it:

- **A card that is taken out and put back** while the PC is locked is there again after the unlocking.
- **A quick hand.** Who swaps a card within one or two seconds, or a disc within about three, gets the new one read. For a card in use the kernel then sees another card at once, as without this change.
- **A reader that is unplugged and comes back** is one that was there before, so it works again ([E-552](../usb-while-locked/README.md)). The kernel then reads the card that is in it, also another one.
- **A reader that hangs** can hold the program up for as long as the kernel waits for its answer, half a minute or more. A keyboard that is plugged in in that time waits, and so does an unlocking of the devices that wait.
- **A DVD drive has to say by itself** that its disc is gone when the kernel asks. QEMU's does not, so the removal of a disc could not be tried.
- **A folder that `udisks` did not make**, such as one from `/etc/fstab`, stays when the card is taken out, and may write onto the next card. That is so without this change, too.
- **A program that opens the disk of an empty reader** while the PC is locked makes the kernel look at the card. We know of none in the image that does so for a card reader.
- **A card that is put in just before the locking** is still read. From then on its reader is asked, like any other with a card in it.
- **A lock and a sleep in the same moment.** The service may get to its work only after the PC wakes up. The kernel can ask before that, and reads a card that was put in during the sleep.
- **USB sticks** say of themselves that they are readers with a card in them, so they are asked twice a second, too. The question is one short command without data.
- **A DVD drive at SATA** can say by itself that a disc is new, and `udev` then looks at it (`60-block.rules`). The kernel has this off by default (`libata.atapi_an`), and the image leaves it so.
- **A drive whose interval somebody has set** keeps it. No rule of the base sets one.

| What | Level | How |
|---|---|---|
| With the base's own kernel (7.3.9-ogc1.1) and a card reader at USB: a card that was there goes on when the PC is locked; the reader says that something has changed, with the same card in it, and is still asked; the card is taken out, and the kernel knows it; another one is put in, and the kernel reads nothing; so it stays when the program is killed and starts again; at the unlocking the kernel sees the other card. The PC is locked with an empty reader, and the kernel reads nothing of a new card. The control: without the program the kernel reads a new card at the lock screen | VIRTUAL (the small VM): 12 of 12 checks | [`small-vm/guest.py`](small-vm/guest.py), [output](small-vm/output.txt) |
| An end of the program between any two writes, a `udev` that opens a disk late, a reader that comes back, a DVD drive, values that somebody else has set | UNIT, with a stand-in for the kernel; 27 planted faults and both older versions are noticed | `tests/test_devices_while_locked.py` |
| 1,500 PCs on which cards come and go by chance, the PC is locked and unlocked, and the program is killed | UNIT; of the second version 9 of 60 such PCs fail | the same file, `test_cards_that_come_and_go_by_chance` with `TGOS_READER_PCS=1500` |
| The whole image in a VM, with a card reader at USB and two DVD drives: a program goes on writing to a mounted card while the PC is locked; the card is taken out and its folder goes; another card is not read, nothing is written to it, and it works after the unlocking; a card that is put into an empty reader waits, too; the DVD drive with a disc is asked every two seconds and the empty one is not | VIRTUAL: 25 of 25 checks. The published 0.1.9 fails three of them, as expected | [this build](vm/usb-reader-this-build.txt), [0.1.9](vm/usb-reader-0.1.9.txt); the VM case `a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked` |

## Review

Of E-554: an independent reviewer read the change and the kernel's source for the four buses, ran the small VM, and added 15 checks of their own to it: the bus that appears only while the PC is locked, a card that is taken out or changed during a sleep, eight cards put in close to an unlocking, and others. All passed. They found no way
in which a system disk, a Wi-Fi card at one of these buses or a known card is lost, and that 23 unit tests fail without the change.

What was corrected after it: three sentences here that said more than is known (that most cards choose another number each time, that a FireWire disk reaches the whole memory, and what is counted as a driver); the program says that it lives between two devices at the unlocking; and the small VM checks that the kernel gives the attributes that
the program reads.

One point stays: a known card that is failing can hold the program up for the seconds that the kernel tries to read it, and with it a keyboard that comes back in the same moment ([E-553](../pci-while-locked/README.md) has the same limit for a slow driver).

Of E-555: a second independent reviewer read the first version, which asked no reader at all, and wrote a test of their own for the small VM: a card with a FAT file system is mounted, the screen is locked, the card is swapped, the screen is unlocked, and a program writes to the old folder. The write gave no error, and the text was on the
other card, whose own files were damaged. With ext4 the other card was damaged within seconds of the unlocking, before any program wrote. Our first record had said that this cannot happen. The kernel does refuse to read and write once a card has changed, but only until it is asked the next time, and the unlocking does that. They also
found that the switch went back late in the unlocking, where a slow driver could hold it up. It now goes back first.

A third reader read the second version, which asked for a card in use until the kernel counted a change. They let QEMU's reader say "changed" with the same card in it, swapped the card after that, and saw the same damage. They also found that a card which is put in just before the locking was not asked for, and that a reader which hangs could hold
up the rule for new USB devices. All three are repaired in the version described here: what counts is whether the kernel knows the reader to be empty, the program looks again soon after the locking, and the readers come last.

One point is older than this change and stays: a `systemctl stop` in the fraction of a second in which the service starts can leave everything held back until it is started again (read, not tried).

A fourth reader read the third version and tried it in the small VM with a reader of two slots and a DVD drive: a FAT card is mounted, the PC is locked, the reader says "changed" with the same card in it, the card is taken out, another one is put in, and after the unlocking a program writes to the old folder. The kernel knew of the empty
reader after a quarter of a second, a stand-in for `udisks` took the folder away, and the other card's image was the same to the last bit. A card in the second, empty slot was not read. They found one case for DVD drives: when somebody presses the eject button and the disc does not come out, `udev`'s note says nothing of a disc, and
the drive was not asked any more. It is now asked as long as `udev` has not found it empty. They also asked for the limits about a reader that comes back, a reader that hangs and DVD drives, which are listed above.
