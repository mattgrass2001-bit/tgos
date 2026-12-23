# A locked PC stays closed when the program that closes it fails (E-724; D-371, D-372; KI-412)

2026-12-23, for the version after 0.1.10. The first two parts are UNIT. The third ([E-608](#the-bases-own-systemd-and-kernel-e-608)) ran later the same day with the base's own systemd and kernel, and with the whole image in VMs. No PC ran any of it.

## What was found

`tgos-devices-while-locked` holds new devices back while the PC is locked ([USB](../usb-while-locked/README.md), [PCI Express and Thunderbolt](../pci-while-locked/README.md), [cards](../cards-while-locked/README.md)). A search for moments in which it does not found six on
`dev`, and a second review a seventh. No released version has the program.

| What happens at a locked PC | Before | Now |
|---|---|---|
| A device says something that is no UTF-8, such as another PC at a Thunderbolt cable with the byte `0xff` in the name of its service ([KI-412](../../../docs/known-issues.md)) | The program ended at each start. After five new starts systemd gave up, and `tgos-devices-release.service` let everything in | Every byte is read. An error with one device is written into the journal, and the program goes on with the next one |
| The program ends again and again, for whatever reason | the same | systemd starts it for as long as it takes, and after a failure only an open screen lets in what waits ([D-371](../../../docs/decisions.md#d-371)) |
| The program starts again after a failure, and slow devices hold its first look up for longer than systemd waits for a start (90 seconds) | systemd stopped the program, which took that for a stop by an administrator and let everything in. The next start took it for known | The program says that it is up before it looks. When it hangs later, the watchdog kills it, and that opens nothing |
| The PC falls asleep in the first minute after its start, before anybody has logged in | The rest of the minute was left at the wake-up, hours later | The minute goes on in the sleep |
| A dock's graphics card gets its driver right after the locking, which can take seconds | New USB devices got a driver in that time, and lost it again | USB is closed first |
| A known device takes the place of a strange one while the program looks at the parts of the strange one | The known device stayed dead until the unlocking | It works |
| The PC is shut down | In 5 of 40 runs everything was let in for the last moments. systemd's signal also ended the `systemctl` that the program asks whether the PC shuts down, and no answer counted as "no" | In none of 40 |

Two more stay as they are, and are named: a sleep that begins in the moment of the locking ([D-372](../../../docs/decisions.md#d-372)), and a disk at an eSATA socket ([D-275](../../../docs/decisions.md#d-275)).

## Seen

| What | Level | How |
|---|---|---|
| Each row of the table but the last. Before the second review, with the program and the unit from before 15 of the test cases in this file fail. All 17 faults planted in the new lines of the two are noticed | UNIT, with a stand-in for the kernel | `tests/test_devices_while_locked.py` |
| Five new starts after a planted failure, and then everything open: before the change. With it, 80 seconds in which every start fails: new starts after waits that grow to about 31 seconds, and the switches never open; the reason goes away, and it works again, with a new keyboard let in and a new disk not; an unlocking while every start fails; a stop by an administrator; a shutdown | UNIT: a real systemd 255 as the first process of namespaces of its own, the real unit and the real program, with a made-up `/sys` and stand-ins for `loginctl` and `gdbus` | [`with_systemd.py`](with_systemd.py), [output](output.txt) |
| A new start whose first look takes 20 seconds, where systemd waits 5: everything open with the program from before the second review, closed with the new one. A stop by an administrator in the pause between two starts: what waits goes on waiting, also with the screen open, until `release` is run by hand | the same | `with_systemd.py REPO REVISION slow` and `pause`, [output](output.txt) |
| 40 shutdowns of a locked PC with the unit and the program from before, and 40 with the new ones | the same | `with_systemd.py REPO REVISION shutdown`, [output](output.txt) |

Not shown: that a real device holds the first look up for so long. That the kernel hands a Thunderbolt service's name on
with bytes above `0xa0` in it is from knowledge of its source (`key_show` in `drivers/thunderbolt/xdomain.c`), and was not looked up or tried.

## The base's own systemd and kernel (E-608)

A second review ran these on `dev` at b578cfae. The base is Bazzite 45.20261221, unpacked by `tools/unpack-base.py`: systemd 262.2 and Linux 7.3.9.

| What | Level | Result |
|---|---|---|
| The same runs with the base's systemd, Python and other programs (`LAB_BASE=BASE with_systemd.py`), [output](output-262.txt) | UNIT: a made-up `/sys` and stand-ins for `loginctl` and `gdbus`, as above | As with systemd 255. Before the change five new starts within 1.1 seconds, and then everything open; with it, 80 seconds in which every start fails and the switches never open. It works again 11 seconds after the reason is gone. An unlocking while every start fails lets everything in after 29 seconds. A slow first look opens nothing. 20 shutdowns of a locked PC on a busy machine: everything let in in 2 of them before the change, and in none with it |
| The program at real devices of an emulated controller, with the base's kernel: the small VMs of [E-552](../usb-while-locked/README.md), [E-553](../pci-while-locked/README.md), and [E-554 and E-555](../cards-while-locked/README.md), run again with the changed program | VIRTUAL, without systemd | [USB](small-vm/usb.txt) 28 of 28, [PCI Express](small-vm/pci.txt) 16 of 16, [cards](small-vm/card.txt) 23 of 23, as before the change |
| The kernel ends a helper of the program for want of memory while the PC is locked ([`out_of_memory.py`](small-vm/out_of_memory.py)): the unit may use 100 MB, and the stand-in for `loginctl` takes 300 | VIRTUAL: the base's kernel and systemd, the real unit and program | [2 of 2](small-vm/out-of-memory.txt). With `OOMPolicy=stop`, systemd's default, systemd stops the program, and **everything is let in**. With `OOMPolicy=continue`, as the unit has it, the same program goes on and nothing opens |
| Six cases in a whole VM with GitHub's developer build of b578cfae, on GitHub's machines (`lab/edge-cases.py`) | VIRTUAL: the whole image, SELinux on, a real sleep, devices of the emulated PC | All passed: [USB](vm/a-usb-device-waits-until-the-pc-is-unlocked.txt) 45 of 45 checks, [PCI Express](vm/a-pci-device-waits-until-the-pc-is-unlocked.txt) 18 of 18, [the slot for SD cards](vm/a-new-sd-card-waits-until-the-pc-is-unlocked.txt) 17 of 17, [the mounting of cards and disks](vm/a-card-waits-until-the-pc-is-unlocked.txt) 17 of 17, [card readers and DVD drives](vm/a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked.txt) 25 of 25, [the message about a new keyboard](vm/a-keyboard-at-a-locked-pc-is-named-after-the-unlocking.txt) 10 of 10. In the end of the USB case the program dies six times at a locked PC: systemd starts it each time, and a sound card waits through all of it. It dies once more, the screen is unlocked, and the sound card works |

Still not shown: a real PC and real devices.
