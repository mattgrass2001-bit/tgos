# A security chip that the firmware names and Linux cannot use (E-900 to E-904)

For version 0.9. Decision: [D-460](../../docs/decisions.md#d-460). Known issue: [KI-535](../../docs/known-issues.md#platform-limitations). Everything here is VIRTUAL or UNIT. No PC with such a chip was at hand.

Since 0.1.9 a Protected Gaming Mode start goes on only when its system was measured into the TPM. A firmware can name a TPM 2.0 in its tables (ACPI `TPM2`) that Linux finds no device for: a chip that has failed or was taken out, or one that the board only lists. Two questions:
what does TGOS do on such a PC, and what should it do?

**The PC of these tests** is a VM without a TPM whose firmware has the table and the device all the same (`chip_that_does_not_answer` in [`lab/edge-cases.py`](../../lab/edge-cases.py)). Linux's driver finds the device, gets no sense out of it and gives up, as it does with a chip that has failed.

## 1. Before: the PC restarts without end (E-900)

The case `a-security-chip-that-linux-cannot-use`, on machines of GitHub with KVM, on a PC with one version:

| Version | The starts began after | Output | Picture |
|---|---|---|---|
| 0.1.10 | 0, 108, 217, 325, 433 and 542 s, then the case gave up | [before-0.1.10.txt](before-0.1.10.txt) | [picture](before-0.1.10.png) |
| the developer build of 2026-12-24 (`ae80e48`) | 0, 108, 217, 319, 427 and 536 s, then the case gave up | [before-dev.txt](before-dev.txt) | [picture](before-dev.png) |

Each start waits 90 seconds for `/dev/tpm0` and `/dev/tpmrm0`. systemd's own barrier then passes, because it measures nothing where Linux lists no TPM. `tgos-measure-deployment.service` fails, and its `FailureAction=reboot-force` restarts the PC five seconds later.
GRUB starts the same entry again. No start reached the login. The screen showed systemd's lines only (a time-out for `/dev/tpm0`, a failed unit), and nothing about what to do.

## 2. First forms of the repair, in whole VMs (E-901)

The repair was built in steps, and each step ran on GitHub's machines on a PC that `bootc install` made. In its first forms the start said why it ended and chose General mode, the PC came to rest at its second start, which began after 60 s, stayed in General mode, took an update there, and went back to Protected Gaming Mode when the chip answered again ([output](first-form-silent-chip.txt)).
An update whose kernel cannot use the chip gave way to the version before after four starts of about half a minute each ([output](first-form-update.txt)). A chip whose program was ended during the start was handled the same way ([output](first-form-refusing-chip.txt)).

A start without KVM, with a boot entry like the installer's ([output](barrier-without-boot-word.txt)) showed what these PCs hide: `bootc install` names `/boot` on the kernel's line (`boot=UUID=`), the installer does not, and systemd's own barrier fails before the system's disk is mounted. So the program also finds `/boot` by GRUB's word for the partition.

Four independent reviews, and a search for edge cases that attacked the change, then found what no such run shows: a power loss between two writes, the way back to 0.1.10, a menu of `grub2-mkconfig`, a GRUB that does not count, a chip that refuses once. Each find became a unit test in `tests/test_cannot_measure.py`, and the starts were walked through as a whole (section 5).

## 3. The repair as it is now, in whole VMs (E-902)

Run on 2026-12-29 on GitHub's machines with KVM, on the whole image of commit `3b36b216`, which is the repair joined with `dev` at `598eb3a3`. Each row is a VM that `bootc install` made, with nothing on the kernel's line that names `/boot`, as after TGOS's installer. The rows about the menus of `grub2-mkconfig` and without a count, and the encrypted installation of section 4, are from a second run, of commits `e2b3b06a` and `0942283c`: in the first one the lab's own cases were wrong in three places, and the image was not changed for them.

- The two cases about a menu loaded an update with the kernel and the initramfs of the version before, and expected what an update with new ones does. What such an update does is the last row.
- The check that a General mode start waits 10 seconds for the chip, and not 90, looked at the length of the whole start. With an encrypted disk that holds the minute until the lab types the password: 83 s, and 80 were allowed. It looks at each part of such a start now.

All other checks passed.

| What happens to the PC | What it did | Output |
|---|---|---|
| **The chip gives no answer from one day on**, on a PC with one version | The starts began after 0, 42 and 103 s, and the third one stays: General mode. The first start that isn't recorded is tried once more, with the message for 10 s; the second says for 30 s that TGOS starts in General mode. The next start and the start of an update are General mode at once. `tgos status` says `not met`. Protected Gaming Mode chosen by hand is tried once, and General mode is back at the start 60 s later | [now-silent-chip.txt](now-silent-chip.txt) |
| **The chip answers again** | One more start in General mode sees it and chooses nothing anymore, and the start after it is Protected Gaming Mode, recorded in the chip | the same |
| **The chip stops during a start, once** (its program is ended after the start began) | The start ends 23 s later, and nothing of the system ran. The next start is Protected Gaming Mode as usual | [now-refusing-chip.txt](now-refusing-chip.txt) |
| **The same, twice in a row** | The second start says for 30 s that TGOS starts in General mode, and it does. With a chip that works again the PC is back in Protected Gaming Mode after one General start | the same |
| **An update whose kernel cannot use the chip** | Its four starts began after 0, 42, 84 and 126 s, each says why it ends, and at 168 s the version before starts, in Protected Gaming Mode and recorded | [now-update.txt](now-update.txt) |
| **0.1.10 without a chip that answers, kept in General mode by hand, gets its daily update** | The new version's first start in Protected Gaming Mode ends, and the second start, 60 s after the first, is General mode by itself. It stays, and with a chip that answers again the PC goes back to Protected Gaming Mode | [now-from-0.1.10-without-a-chip.txt](now-from-0.1.10-without-a-chip.txt) |
| **A chip that works, and an update to this version** from 0.1.10, and from the developer builds `dev-ge99f33e` and `dev-g598eb3a` | An ordinary start in Protected Gaming Mode. The update after it, which never starts, gives way after its four starts, and the one after that works | from [0.1.10](now-from-0.1.10.txt), [`e99f33e`](now-from-dev-e99f33e.txt), [`598eb3a`](now-from-dev-598eb3a.txt) |
| **A chip that works, General mode chosen for one start and taken back** | GRUB's notes are as before, and the next start is protected | [now-general-mode-chosen.txt](now-general-mode-chosen.txt) |
| **A chip that works, one version, and a check after the start that fails** | One restart by greenboot, then the system stays | [now-failed-check.txt](now-failed-check.txt) |
| **The older version is picked from the third line of the boot menu**, with a chip that works | Settings, an added package and GRUB's count are as they were, and the note of recorded starts names both versions ([D-430](../../docs/decisions.md#d-430)) | [now-third-line.txt](now-third-line.txt) |
| **The chip stops for good while an update waits, under a menu of `grub2-mkconfig`** | The update's four starts end, the version before tries once more and then says that TGOS starts in General mode. That is the seventh start, 246 s after the first, and it stays: the choice holds although the count has ended | [now-menu-grub2-mkconfig.txt](now-menu-grub2-mkconfig.txt) |
| **The same under a menu that does not count starts** | The first start of the update leaves it to the count, the second sees that nothing counted, and the third, 96 s after the first, is General mode and stays | [now-menu-without-a-count.txt](now-menu-without-a-count.txt) |
| **The same with an update that has the kernel and the initramfs of the version before** | The chip has recorded a start with these files. So the PC tries once more, and the update runs in General mode at the third start, 96 s after the first, under both kinds of menu | [now-same-start-files.txt](now-same-start-files.txt) |

The message on the start picture: [message.png](message.png) (UNIT: the image's start picture and the message's own words in a small VM in which no system starts, made as in [the record of the picture](../start-picture/README.md)). The lab's PCs show the text screen, because their kernel's line names a serial console.
In a VM `tgos status` never says `met` with a working chip: it says that the chip is virtual (exit 3).

## 4. New installations with TGOS's installer (E-903)

TGOS's installer, made from the same image, on a VM whose chip gives no answer from the installer on. The PC has one version, no recorded start, and the installer's own boot menu.

| Installation | The first starts | The next start | The chip answers |
|---|---|---|---|
| [Ordinary](new-installation.txt) | The first start says for 30 s that TGOS starts in General mode, and the second, 61 s after the first, stays in it | General mode at once | One more General start, then Protected Gaming Mode, recorded |
| [With an encrypted disk](new-encrypted-installation.txt) | The same; the second start begins 102 s after the first, because the lab types the disk's password a minute into each start | the same | the same |

All 53 checks passed: 26 and 27.

## 5. Every order of starts, updates and choices (E-904, UNIT)

[`tests/chipboot.py`](../../tests/chipboot.py) puts a PC together from the real programs (`tgos-cannot-measure.sh`, `tgos mode`, `tgos-failed-updates`) and models of GRUB, greenboot and ostree's menu. From a healthy start on it goes through everything that can happen next: the chip refuses, is silent or works again; the PC is restarted, with an update, with General mode chosen, with the
other version chosen in the menu; the power goes before a single write, at all of them but the ones named below. Each state that is reached is started by itself until the PC runs. The outputs: [simulation.txt](simulation.txt). They are of 2026-12-29, together with the rule for a version that somebody starts once from the third line ([D-430](../../docs/decisions.md#d-430)).

| Boot menu | An update that can use the chip, with power losses | One that cannot, with power losses | The same and the way back, without power losses | A third version in the menu, without power losses |
|---|---|---|---|---|
| bootupd's (every new installation) | 24,639 states, **none restarts without end** | 23,794, **none** | 16,798, **none** | 42,286, **none** |
| `grub2-mkconfig`'s (`ujust regenerate-grub`, an old Bazzite) | 22,931, **none** | 21,901, **none** | 16,558, **none** | 41,720, **none** |
| one that does not count starts | 12,134, 31 do | 7,492, 14 do | 7,808, **none** | 20,289, **none** |

- The PC is at rest after seven starts at most.
- The 45 states that restart without end need three things at once: a menu that does not count, no answer from the chip, and a power loss in the seconds between ostree's writing of the menu and TGOS's. The screen then says to choose another entry of the boot menu, and the menu stands for a minute.
- Left out: a power loss in the seconds after greenboot has noted a good start and before TGOS's own notes of it. In a second search for edge cases, a walk with these too had no endless restarts, but an update that cannot use the chip can then stay in General mode ([D-460](../../docs/decisions.md#d-460), "What is left", g).
- With the program as it was before the last repairs, 126 of 878 states with `grub2-mkconfig`'s menu and 54 of 598 where nothing counts restarted without end, already without power losses. The simulation sees such a program (`tests/test_chip_starts.py` runs it with three broken ones).
- A PC with a working chip came back to Protected Gaming Mode by itself in all states with an update that can use the chip. With one that cannot, it stays in General mode where nothing counts the starts, and where the person chose that version (with the way back, or twice in a row in the boot menu) or no Protected Gaming Mode start of the other one was ever recorded ([D-460](../../docs/decisions.md#d-460), "What is left").
