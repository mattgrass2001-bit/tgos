# Rounds of edge cases

The records behind [docs/edge-cases.md](../../docs/edge-cases.md), the ranked list of the cases that are still open. Each file here is one round over one part of TGOS (`DEVELOPMENT.md` E-820 onward).

## How a round works

1. **Find.** Five separate searches over the same part, each from its own side (for example the words of other makers' logs, the state of the PC, what people do, time and load, what an update changes), and none of them knows
   what the others found. They read the code of `dev` and the files of the pinned Bazzite base, and leave out what the lists for 0.9 and 1.0, the known issues and earlier rounds already have.
2. **Merge.** Doubles are joined, and gaps between the five sides are filled.
3. **Refute.** Every case is given to a second check that tries to show that it is wrong: by the code, and by a run where a run is cheap. It corrects the case, and it sets how bad and how frequent it is.

AI tools did all three steps ([the method](../../docs/overview.md#method)). It is not an outside audit.

## What the words mean

- **Shown by a run:** a program of TGOS or of its base was run on made-up input and did what the case says. The programs ran in a cloud container, some in a namespace of the unpacked base: level UNIT. No virtual PC and
  no real PC took part unless the case says so. The scripts that start the base's real desktop this way are in
  [plasma-without-a-vm](plasma-without-a-vm/README.md). The model that walks at random through the boot menu with the
  real update program is in [boot-walks](boot-walks/README.md).
- **Read in the code:** it follows from the text of the program, and nobody ran it: THEORETICAL.
- **The claim** in a record is the case as it was first written down, before the second check. Where the check found it overdrawn, the record says so, and the title and "What happens" are the corrected ones.
- **Smallest repair** is a proposal. It is not built and, unless the case says so, not tried.
- How bad and how frequent a case is are judgments, not measurements.

## The rounds

The numbers count every case, also one that is left out of the files because [SECURITY.md](../../SECURITY.md) asks for it.

| File | Part | Read at | Written down | Different | Hold | Refuted, handled or covered |
|---|---|---|---|---|---|---|
| [round-1-crash-messages.md](round-1-crash-messages.md) | Messages about crashes | `dev` 59f3635f and the open work for a notice about any program | 97 | 87 | 77 (68 by a run) | 10 |
| [round-2-updates.md](round-2-updates.md) | Updates, the way back, the boot menu and the boot loader | `dev` 59f3635f, `v0.1.10` | 74 | 67 | 61 (54 by a run) | 6 |
| [round-3-install-and-disks.md](round-3-install-and-disks.md) | Installing, the first starts, the disks over the years, leaving TGOS | `dev` 59f3635f, `v0.1.10` | 79 | 72 | 70 (54 by a run) | 2 |
| [round-4-interface.md](round-4-interface.md) | The new interface before it is built: floating bar, start menu, status panel, window frames, light and dark, login and lock screen, animations | the design of 2026-12-24 and pull request 361 at 88e5165c | 92 | 95 | 68 (60 by a run) | 27 |
| [round-5-first-part-of-the-look.md](round-5-first-part-of-the-look.md) | The first built part of the new look: colors, icons, the floating bar, and what it does to desktops that exist | pull request 361 at c7277b48 | 53 | 40 | 37 (36 by a run) | 3 |
| [round-6-proof-of-a-start.md](round-6-proof-of-a-start.md) | The proof of a clean start: security chip, agent, local status, verifier, a player's session | `dev` ae80e48f, `v0.1.10` | 79 | 66 | 61 (61 by a run) | 5 |
| [round-7-protected-mode-and-guards.md](round-7-protected-mode-and-guards.md) | Protected Gaming Mode, the guards of the kernel, the locked PC and its devices | `dev` ae80e48f, `v0.1.10` | 61 | 54 | 52 (46 by a run) | 2 |
| [round-8-memory-graphics-sleep.md](round-8-memory-graphics-sleep.md) | Memory for games, the graphics card and its memory, sleep and waking, freezes and the restart keys | `dev` at ae80e48f | 66 | 61 | 58 (44 by a run) | 3 |
| [round-9-start-menu-and-panel.md](round-9-start-menu-and-panel.md) | The new start menu and status panel as built, against KDE's own widgets | pull request 361 at 1572832c, compared with faeeecdc | 84 | 69 | 61 (60 by a run) | 8 |
| [round-10-dashboard-notices-accounts.md](round-10-dashboard-notices-accounts.md) | The dashboard, all notices of TGOS, accounts, passwords and rights | `dev` at ae80e48f | 70 | 69 | 66 (61 by a run) | 3 |
| [round-11-games-and-devices.md](round-11-games-and-devices.md) | The game list, the launchers, game drives and cards, controllers, keyboards, Wi-Fi, Bluetooth and sound | `dev` at ae80e48f | 69 | 65 | 63 (57 by a run) | 2 |
| [round-12-releases-and-help.md](round-12-releases-and-help.md) | How TGOS is built, tested, signed and published, the update keys, the guide and the help page, the change of names | `dev` at ae80e48f and the open branches of 2026-12-24 | 69 | 70 | 66 (51 by a run) | 4 |
| [round-13-several-things-together.md](round-13-several-things-together.md) | Several parts at the same time: faults that meet, rescues that are needed twice, a PC over a year, changes made by others | `dev` at ae80e48f, `v0.1.10` | 52 | 48 | 46 (41 by a run) | 2 |
| [round-14-public-reports.md](round-14-public-reports.md) | Problems that players and Linux users report in public, each one tried on TGOS | `dev` at ae80e48f, `v0.1.10` | 60 | 62 | 57 (35 by a run) | 5 |
| [round-16-finished-look.md](round-16-finished-look.md) | The finished look of the desktop: bar, start menu, status panel, notices, clipboard, media, window frames and motion, Alt+Tab, the style inside programs, and what the look does to accounts over versions | 11779820 | 70 | 69 | 64 (64 by a run) | 2 handled, 3 not TGOS's |
| [round-17-new-parts.md](round-17-new-parts.md) | The new parts of the developer build of 2026-12-29: menus of a right click and shortcuts, a press on a notice, names and lists of drives, settings that are on by default, the window for Bluetooth devices, and where they meet | 598eb3a37 | 74 | 74 | 73 (70 by a run) | 1 is right as it is |

## Repairs, attacked

A repair that holds a version back is attacked before it is merged, or right after. Several readers try to break it, each from its own side: they bring the old fault about again in every neighboring way, look for what the change broke,
follow it through the other parts and older versions, and plant faults in its lines to see whether its tests notice. A second reader then tries to refute each find.

| File | Repair | Read at | Different finds | Hold |
|---|---|---|---|---|
| [attack-1-built-in-disks.md](attack-1-built-in-disks.md) | A Windows on a built-in eMMC disk is left alone ([D-440](../../docs/decisions.md#d-440)) | pull request 364 at 0caef578 | 12 | 12 (12 by a run) |
| [attack-2-settings-and-updates.md](attack-2-settings-and-updates.md) | The daily update waits while an older version runs for one start, so that settings are kept | pull request 366 at e7ea917a | 27 | 26 (24 by a run) |
| [attack-3-protected-mode.md](attack-3-protected-mode.md) | A debugfs line in `/etc/fstab` no longer stops a protected start, and a Razer keyboard types at a locked PC | pull request 368 at f4602657 | 17 | 17 (14 by a run) |
| [attack-4-guide-and-advice.md](attack-4-guide-and-advice.md) | Steps that can cost data name them: removing TGOS, Windows' keys and disks, a forgotten passphrase | pull request 365 at 2c6550c1 | 33 | 33 (20 by a run) |
| [attack-5-honest-pcs.md](attack-5-honest-pcs.md) | An unchanged PC is no longer refused by the check of its start: lists of start files, kernels and boot loaders, certificates of security chips with small faults | pull request 388 at d5d1202f | 18 | 17 (17 by a run) |
| [attack-6-cards-drives-installer.md](attack-6-cards-drives-installer.md) | Memory cards that have errors, extra drives, a second person, a Linux that sleeps on the disk, and an installation that cannot work | pull request 374 at 89f9b2d9 | 28 | 25 (24 by a run) |
| [attack-7-awake-and-memory.md](attack-7-awake-and-memory.md) | A PC stays awake while a game or a download runs, and only apps may be ended when the memory is full | pull request 372 at 4b4bb767 | 28 | 27 (25 by a run) |
| [attack-8-chip-that-does-not-answer.md](attack-8-chip-that-does-not-answer.md) | A PC whose security chip Linux cannot use says why and starts General mode, and no longer restarts without end | pull request 392 at 67d47172 | 26 | 26 (26 by a run) |
| [attack-9-reasons-and-refused-sleep.md](attack-9-reasons-and-refused-sleep.md) | Why a game was closed with a full memory, a graphics card that did not come back, a sleep that was refused, and a PC that keeps stopping | 6f053824, after pull request 372 | 22 | 21 (21 by a run) |
| [attack-10-games-controllers-drives.md](attack-10-games-controllers-drives.md) | Games and their folders, a drive that does not answer, the check of a game drive with the commands it prints, and controllers that keep the screen on | cc068db7 and 08384076 | 21 | 21 (21 by a run) |
| [attack-11-new-update-keys.md](attack-11-new-update-keys.md) | The new way to make update keys, without the first ones at hand (pull request 426) | 7349b777 | 28 | 28 (27 by a run) |

On 2026-12-24 seven attacks and a fifteenth round were stopped before their second look. Their finds are in
[stopped-attacks-2026-12-24.md](stopped-attacks-2026-12-24.md), as leads for later: they count for nothing until somebody has checked them.
