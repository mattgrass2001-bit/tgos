# The messages on a whole PC (E-761)

Level: **VIRTUAL**. 2026-12-24. A PC in QEMU/KVM with OVMF, Secure Boot, a TPM in software and an emulated Intel VT-d IOMMU, on GitHub's machines
([how](../../../docs/build-and-test.md#the-lab-on-githubs-machines)). The desktop is the image's own Plasma. No real PC, no graphics card, no game and no anti-cheat was used; accounts and keys were made for the run.

[The record above](../README.md) shows the messages with stand-ins for the system. These 25 cases ran on a whole PC, with 395 checks, all passed. In six of them the messages are on the desktop, where a player meets them.
The others check what is behind the messages: the report on the disk, the words that a program prints, and which version starts.
The number of a case is the one in [the release criteria](../../../docs/release-criteria-0.9.md). Each file is what its case said: one line for each check, and `RESULT` at the end.

## Crashes, games, the graphics card and other notices

| Case | What happens | File | Checks |
|---|---|---|---|
| 12.1 | The PC crashes with nobody logged in, on an open desktop, in Protected Gaming Mode and in General mode. It restarts by itself, keeps a report, and the next login says so once | [a-crash-is-kept-and-told](a-crash-is-kept-and-told.txt) | 43 of 43 |
| 12.1 | Three crashes, each five seconds after the health check. After the third the text of the message (printed without a desktop) says that the next one stops the PC, and it does; one normal restart sets that back | [crashes-in-a-row](crashes-in-a-row.txt) | 24 of 24 |
| 12.1 | An error in the kernel after which the PC goes on: after an ordinary restart its report is only listed, after a reset it is marked for a message (no login here). Then a sleep and a crash after it | [an-error-that-the-kernel-survives](an-error-that-the-kernel-survives.txt) | 22 of 22 |
| 12.1 | The PC crashes while it shuts down: it stops there and doesn't restart by itself (watched for a minute, then reset). The next start keeps a report that says what happened, without a message | [a-crash-while-it-shuts-down](a-crash-while-it-shuts-down.txt) | 8 of 8 |
| 12.1 | The PC crashes before the health check of its start. It restarts after 30 seconds, and nothing is written into the firmware. The report says that no crash log could be saved | [a-crash-before-the-health-check](a-crash-before-the-health-check.txt) | 9 of 9 |
| 12.1 | Not one block is free: the log waits in the firmware, for root only, and becomes a report when there is room | [a-crash-on-a-full-disk](a-crash-on-a-full-disk.txt) | 17 of 17 |
| 12.1 | The firmware has less than 16 KB free, and then may not be asked at all: the PC is set to stop at a crash, and with room again to restart ([D-250](../../../docs/decisions.md#d-250)). No crash is made here | [a-firmware-without-room](a-firmware-without-room.txt) | 8 of 8 |
| 12.1 | The program that reads a crash never ends. The PC starts all the same, and is set to stop at another crash. Where it hung from the beginning, the report comes at the next start in which it works; where it hung while it read, systemd keeps the log and there is no report | [the-report-of-a-crash-hangs](the-report-of-a-crash-hangs.txt) | 17 of 17 |
| 12.1 | An update waits for its restart when the PC crashes: it has to be loaded again, and the crash does not count against it. Then a crash right after the update's first health check: the update stays | [a-crash-with-an-update](a-crash-with-an-update.txt) | 20 of 20 |
| 12.1 | The PC is reset while somebody is logged in. No message comes, and the page Problems says until when it ran and what to do | [a-pc-that-goes-off-without-a-word](a-pc-that-goes-off-without-a-word.txt) | 20 of 20 |
| 12.2 | The driver's lines about a stopped graphics card are written by hand: first it comes back, then it doesn't. The messages, the reason after the game has closed, and the three keys | [a-dead-screen-and-three-keys](a-dead-screen-and-three-keys.txt) | 31 of 31 |
| 12.1 | A window fills the screen while a crash and an update are to be told; the notes about both are written by hand. Nothing is shown or noted as told until the window is gone; then both are on the screen | [a-notice-waits-for-a-full-screen-program](a-notice-waits-for-a-full-screen-program.txt) | 12 of 12 |
| 12.7 | Stand-ins for three games end with the lines that Steam writes: closed for lack of memory, crashed, gone without an error. One message each, with the reason, and a report | [what-a-player-is-told-when-a-game-closes](what-a-player-is-told-when-a-game-closes.txt) | 11 of 11 |
| 13.9 | Two people run the same program and one of the two crashes: `tgos why` explains the crash to its own person, and tells the other one only that the program closed without saying why. Then the other way around. No message on a desktop was looked at | [a-game-of-another-account](a-game-of-another-account.txt) | 7 of 7 |
| KI-349 | A keyboard is plugged in at a locked PC, and a message names it after the unlocking. A mouse is not named | [a-keyboard-at-a-locked-pc-is-named-after-the-unlocking](a-keyboard-at-a-locked-pc-is-named-after-the-unlocking.txt) | 10 of 10 |

## Updates, with the changed programs

These cases judge what the PC does: which version starts, what the boot menu holds, what is refused. The words of their messages were checked with stand-ins (E-760), unless the table says otherwise.

| Case | What happens | File | Checks |
|---|---|---|---|
| 3.6 | A copy of the disk stays in the PC: six starts, an update, and a start without the copy, and the right version runs. In two of the six starts `/boot` came from the copy ([KI-231](../../../docs/known-issues.md)); that is written down, not judged. The message about it has no check here | [the-cloned-disk-is-connected-too](the-cloned-disk-is-connected-too.txt) | 7 of 7 |
| 9.8 | The file that says which images may be loaded is empty. At the next start TGOS's rule is back, and versions without a signature or with another key's are refused. Then an update from the lab's address arrives, whose rule is added by hand | [a-damaged-signature-rule](a-damaged-signature-rule.txt) | 11 of 11 |
| 2.8 | The update server refuses every connection, and the clock goes on. After two weeks one message says so, and why; when the server is back it stops | [weeks-without-an-update](weeks-without-an-update.txt) | 24 of 24 |
| 1.3 | The update never starts and the version before fails its check: the PC comes to rest in the one that starts | [neither-version-passes](neither-version-passes.txt) | 6 of 6 |
| 1.3 | As after an installation: only one version, and its check always fails. The PC stays usable | [a-single-version-that-fails-its-check](a-single-version-that-fails-its-check.txt) | 4 of 4 |
| 2.3 | `/boot` is full when an update is to be written: the version before runs, and the update arrives once there is room | [full-boot-partition](full-boot-partition.txt) | 7 of 7 |
| 2.2, 5.8 | An update of 1 GB with 700 MB, 50 MB and not one block free: it is not loaded, the version before runs, and the update arrives once there is room | [full-disk](full-disk.txt) | 23 of 23 |
| 1.1, 1.7 | The power is cut one to three times at random moments after the restart into an update that never starts, in five rounds: the version before came back each time. In one round the cut came before the update was in the boot menu | [cuts-with-a-broken-update](cuts-with-a-broken-update.txt) | 30 of 30 |
| 1.5 | Somebody picks the older version in the boot menu after two starts of the update stopped: it runs, and it stays after the next restart | [older-version-chosen-while-the-way-back-is-pending](older-version-chosen-while-the-way-back-is-pending.txt) | 6 of 6 |
| 13.5 | The update address goes back to an older version: TGOS leaves it out, says so, and lets a person load it by hand | [an-older-version-does-not-come-by-itself](an-older-version-does-not-come-by-itself.txt) | 18 of 18 |

## How it looks

Cut out of the screen, but for the pages of the dashboard. Each is from the run whose output is in the tables:

| | |
|---|---|
| The PC ran out of memory and closed the game | ![notice](closed-for-lack-of-memory.png) |
| The third crash of a day | ![notice](the-third-crash-of-a-day.png) |
| The graphics card stopped and doesn't come back | ![notice](the-graphics-card-is-gone.png) |
| No daily update has worked for two weeks | ![notice](no-update-for-two-weeks.png) |
| A keyboard was plugged in at the locked PC | ![notice](a-keyboard-at-a-locked-pc.png) |

The page Problems: [after a reset without a crash](page-problems-went-off.png), [after three games that closed](page-problems-three-games.png).

## Which files ran

A developer build of `dev` (`dev-gf3110c4` or `dev-g1a9966f`, the second line of each file) with this change's files over it, as they were at the commit in the first line. The change went on while the cases ran, so there are several states of it:

- `15cba5bd`, `39963d2b` and `002e0349`, with all repairs, the last nine points too (the three differ in the lab alone): `a-game-of-another-account`, `a-pc-that-goes-off-without-a-word`, `neither-version-passes`, `what-a-player-is-told-when-a-game-closes`, `a-damaged-signature-rule`, `a-firmware-without-room`, `the-report-of-a-crash-hangs`, `weeks-without-an-update`.
- `f7ab9aed`, with the repairs of the first two rounds of reviews (E-763): `a-crash-before-the-health-check`, `a-crash-is-kept-and-told`, `a-crash-on-a-full-disk`, `a-crash-while-it-shuts-down`, `a-dead-screen-and-three-keys`, `a-keyboard-at-a-locked-pc-is-named-after-the-unlocking`, `a-notice-waits-for-a-full-screen-program`, `a-single-version-that-fails-its-check`, `an-error-that-the-kernel-survives`, `crashes-in-a-row`.
- `f9bb1590`, with the repairs of the first round: `a-crash-with-an-update`, `the-cloned-disk-is-connected-too`.
- `ee1deeb7`, with the repairs of E-760, before any review of them: `an-older-version-does-not-come-by-itself`, `cuts-with-a-broken-update`, `full-boot-partition`, `full-disk`, `older-version-chosen-while-the-way-back-is-pending`. The programs behind them (`tgos-failed-updates`, `tgos-update-rule`) were changed after that, and `neither-version-passes` ran with the changed ones.

None of them is the image that 0.9 will be: that one runs all cases once more.

## What failed on the way

No case found a fault in TGOS. Nine runs, of seven cases, failed because of the lab. It was repaired, and they ran again:

- **Four cases could not hear the desktop:** `a-pc-that-goes-off-without-a-word`, `a-notice-waits-for-a-full-screen-program`, `what-a-player-is-told-when-a-game-closes` and `weeks-without-an-update`. Two parts of `lab/edge-cases.py` had each come to use the name `NOTICES`, and the second one won. A unit test looks for names that are given twice now.
- **`a-pc-that-goes-off-without-a-word`** looked for "could not be read" in the log. `tgos-crash-report` writes that at every start as its cautious first answer, before the real one, and the PC had done everything right. The case looks for the journal's own line now.
- **`weeks-without-an-update`** lost its weeks: at each login of the desktop Bazzite's own setup switches the time service on, and that put the clock back to the first day. So no message came. The case keeps the service off now, and looks at the clock after each login.
- **`a-single-version-that-fails-its-check`** ran on a machine that was prepared for updates, and such a PC has two versions from the beginning. **`a-crash-with-an-update`** and **`the-cloned-disk-is-connected-too`** ran on machines that had not been told to make updates.

## What was not shown

- **A graphics card that hangs.** The driver's lines were written into the kernel's log by hand, all at once, and the desktop's program that draws the picture was stopped. So the wait for a driver that needs up to a minute for its last word was not shown (UNIT only).
- **A game.** The programs are stand-ins; Steam's lines about them and the kernel's line about the memory were written by hand. The memory was never full here:
  what happens then has [a record of its own](../../fixes/memory-shortage/README.md).
- **A real reset, power loss or firmware, and a crash with a cause.** The crashes are the kernel's own, asked for with its test function, and the reports say so ("Somebody asked for this crash"). The words for a driver, the memory or a disk as the cause were checked with made-up logs only (E-760).
  What the board of a real PC does with the log of a crash: [KI-301](../../../docs/known-issues.md).
- **An update of TGOS's own.** The updates are copies of the tested image, changed so that they don't start, are 1 GB larger or bring other boot files, and signed with a key of the lab. After the repair of the rule for signatures no version with TGOS's own signature was loaded.
- **The message about an update that really happened.** In `a-notice-waits-for-a-full-screen-program` the notes about the crash and about the update to "0.0.2" were written by hand, and the window is a plain one.
- **A person at the PC.** The desktop opened without a password by a setting of the lab, `loginctl` locked and unlocked the screen, and all keys and clicks are automated input. The keyboard that is plugged in is QEMU's.
- **Two real weeks.** The clock of the VM was put forward, and the only reason tried is a server that refuses connections.
- **The time in the panel.** At the message about the graphics card Plasma's clock shows 12:02. The message is right: the driver's line stands in the kernel's log at 12:03:44.
