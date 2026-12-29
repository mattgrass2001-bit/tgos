# What TGOS 1.0 still needs after 0.9

[0.9](release-criteria-0.9.md) holds everything that the project can test by itself. Version 1.0 needs all of that again on its own build, and what is on this page: tests with real
graphics cards, games, accounts and more PCs. The list was set on 2026-12-22 and divided on 2026-12-23 ([D-199](decisions.md#d-199)).

A VM cannot run these cases, or cannot run them well enough to judge the result. Nobody is asked to run them. Each stays **open** until real use or real hardware has shown it, with a
record. Until then 0.9 and its notes say that it was not shown. What is known from our own use is linked, and is no substitute.

## Release criteria

Engineering targets of 2026-12-22, not official certification standards. The other criteria are in [0.9's list](release-criteria-0.9.md#release-criteria).

| Requirement | Target | State |
|---|---|---|
| The cases and the release criteria of 0.9 | shown on 1.0's own build | [release-criteria-0.9.md](release-criteria-0.9.md) |
| Protected matches per title that is called supported | 10 | open. No title is called supported on the project's word; [the matrix](game-compatibility-matrix.md) says what was seen |
| Physical PCs | at least 3 | one. The project has no others |

## Limits that 0.9 names

| No. | Pri. | Case | What 0.9 has | What is missing |
|---|---|---|---|---|
| 6.7 | P0 | A virtual TPM that behaves like a real one, judged by the PC alone; and a real security chip in a VM | A remote verdict tells a virtual TPM by its certificate (shown). `tgos status` finds the VM by systemd's word, or by its signs when systemd's answer is replaced by "none" (VIRTUAL, E-691). A real chip in a VM with one of the signs gives no `met` (UNIT, E-690) | A run with a real chip that is handed to a VM, on a PC that is not in use. A VM that shows no sign can get `met` from `tgos status` (KI-42), and with a real chip to itself from a verifier too, also when it only leaves the signs out of its report (KI-395): what the PC's maker or the game service could add makes that harder and does not close it ([record](../evidence/virtual-signs/README.md#what-stays-open)) |
| 8.12 | P1 | Many real PCs at once for a long time | Bounded on one machine (UNIT, E-350) | The development verifier is not made for a public network (KI-31) |

## Cases

E- numbers are rows of [DEVELOPMENT.md](../DEVELOPMENT.md) section 4, KI- numbers are in [known-issues.md](known-issues.md).

| No. | Case | Known |
|---|---|---|
| 1.9 | A real monitor that is connected five minutes after the start | The system's part is shown in a VM (E-429, [0.9](release-criteria-0.9.md#1-boot-shutdown-and-recovery)) |
| 1.11 | Firmware that needs minutes for a broken USB device | GRUB has not started then, so nothing is counted (read from the sources) |
| 4.1 to 4.3 | Graphics memory full together with RAM; a graphics reset in a protected match; a hang while the compositor recovers | KI-82, E-330: a full graphics memory can end the session. A full card alone (without full RAM) was tried with a test program: with the fix that 0.1.9 has the picture never stood still ([D-206](decisions.md#d-206), E-444, PHYSICAL, without tearing). Why the kernel refuses pictures and drawing work on a full card is read in the source and tried in a user-mode kernel (E-447 to E-449, KI-247, KI-248). A full card with tearing was tried with a program that only holds memory (E-446, PHYSICAL, [record](../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md)): without the fix's setting the refusal was seen once, in one of six turns with tearing, and the picture did not stand still (KI-247). With the setting no buffer was moved off the card in the 7 traced turns. Not tried: a real game, and the installed service |
| 4.4 to 4.9 | Monitor sleep in HDR, another cable, HDR on and off, two different monitors, another controller, updates at full graphics memory | The monitor wakes after a long sleep (PHYSICAL, a first-hand report without a log, E-129) |
| 4.10 | Two games at once, each with another version of Proton | Two programs without 3D are shown in a VM (E-429) |
| 4.11 | Shader files fill the disk | The disk's side is 2.2 and 5.8 |
| 4.12 | Another maker's graphics card without a new installation | - |
| 4.13 to 4.15 | 24 hours paused, Remote Play in HDR, a new resolution while recording | - |
| 5.6 | Switching users while a game runs on a real card | With a program drawn in software it is shown in a VM (E-429) |
| 5.10 | All sound devices go during a real call | With programs that stand in for the call it is shown in a VM (E-429) |
| 10.1 to 10.14 | Matches, reconnects, updates during matches, two anti-cheats, overlays, recording, input tools, new Proton versions, the vendor's own checker | Whole matches in Fortnite and one round in Goose Goose Duck (PHYSICAL, E-122, E-065) |
| 11.2, 11.4 | The graphics card's part of these two | - |
| 12.1 | A crash of the whole system on real firmware, which has to keep the report | KI-301: seen with a VM's firmware only |
| 12.2 | A graphics card that really hangs, and the three restart keys on a real keyboard | The card: E-580, read in the drivers' sources. The keys: in VMs (E-582, E-736, E-738) |
| 12.3 | A real game while another program takes all the memory | With stand-ins for the game it is shown in VMs (E-561, E-562) |
| 12.7 | A game that an anti-cheat refuses to start, and what TGOS says about it | KI-307 |
| 12.10 | Console mode with real controllers, a television, a graphics card, and Steam, Heroic, Lutris and Epic's launcher: [seventeen short steps](console-mode.md#what-only-a-real-pc-can-answer) | A controller that the kernel makes up and stand-ins for the launchers and games ([record](../evidence/console-mode/README.md)) |
| 13.2, 13.4 | A real PC sleeps in the middle of a check or for more than ten minutes, and wakes without a network | With the light sleep of a VM (E-736); the rest UNIT (E-720, E-726) |
| 13.4 | Two games ask a real security chip in the same moment | With a TPM in software it is shown in a VM (E-736) |
| 13.6 | A real USB dock and a real Thunderbolt dock, taken off at a locked PC and through a sleep | A dock that QEMU plays (E-736) |
| 13.7 | A real controller by cable and by Bluetooth: what holds the lock of the screen off, and what does not | One that the kernel makes up, at Plasma's own lock in a VM (E-740) |
| 13.8 | A real Wi-Fi card joins an open network again after a sleep | Two simulated radios and a light sleep (E-389, E-740) |
