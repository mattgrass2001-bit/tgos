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

@@LEVEL@@

## 4. New installations with TGOS's installer (E-903)

@@LEVEL@@

## 5. Every order of starts, updates and choices (E-904, UNIT)

[`tests/chipboot.py`](../../tests/chipboot.py) puts a PC together from the real programs (`tgos-cannot-measure.sh`, `tgos mode`, `tgos-failed-updates`) and models of GRUB, greenboot and ostree's menu. From a healthy start on it goes through everything that can happen next: the chip refuses, is silent or works again; the PC is restarted, with an update, with General mode chosen, with the
other version chosen in the menu; the power goes before a single write, at all of them but the ones named below. Each state that is reached is started by itself until the PC runs. The outputs: [simulation.txt](simulation.txt). They are of 2026-12-28, together with the rule for a version that somebody starts once from the third line ([D-430](../../docs/decisions.md#d-430)). The first nine gave the same numbers on 2026-12-24, before that rule.

| Boot menu | An update that can use the chip, with power losses | One that cannot, with power losses | The same and the way back, without power losses | A third version in the menu, without power losses |
|---|---|---|---|---|
| bootupd's (every new installation) | 24,599 states, **none restarts without end** | 23,754, **none** | 16,798, **none** | 42,286, **none** |
| `grub2-mkconfig`'s (`ujust regenerate-grub`, an old Bazzite) | 22,878, **none** | 21,848, **none** | 16,558, **none** | 41,720, **none** |
| one that does not count starts | 12,134, 31 do | 7,492, 14 do | 7,808, **none** | 20,289, **none** |

- The PC is at rest after seven starts at most.
- The 45 states that restart without end need three things at once: a menu that does not count, no answer from the chip, and a power loss in the seconds between ostree's writing of the menu and TGOS's. The screen then says to choose another entry of the boot menu, and the menu stands for a minute.
- Left out: a power loss in the seconds after greenboot has noted a good start and before TGOS's own notes of it. In a second search for edge cases, a walk with these too had no endless restarts, but an update that cannot use the chip can then stay in General mode ([D-460](../../docs/decisions.md#d-460), "What is left", g).
- With the program as it was before the last repairs, 126 of 878 states with `grub2-mkconfig`'s menu and 54 of 598 where nothing counts restarted without end, already without power losses. The simulation sees such a program (`tests/test_chip_starts.py` runs it with three broken ones).
- A PC with a working chip came back to Protected Gaming Mode by itself in all states with an update that can use the chip. With one that cannot, it stays in General mode where nothing counts the starts, and where the person chose that version (with the way back, or twice in a row in the boot menu) or no Protected Gaming Mode start of the other one was ever recorded ([D-460](../../docs/decisions.md#d-460), "What is left").
