# A full memory beside a launcher, and a graphics card that is lost in other ways (E-953)

For version 0.9. Cases GM-01, GM-05, GM-17, GM-19 and GM-24 of [the list](../../../docs/edge-cases.md), [KI-562, KI-563 and KI-337](../../../docs/known-issues.md), decision [D-477](../../../docs/decisions.md#d-477).
How a report is built stands in [why-game-quit](../../why-game-quit/README.md), and what the drivers do in [graphics-hangs](../graphics-hangs/README.md).

**Level.** UNIT: made-up journals with the drivers' and the kernel's real words. The base's own `journalctl` (systemd 262.2) answered the questions about such journals. **No kernel closed a game beside a real launcher, and no graphics card was
lost, on a PC or in a VM.** Two lab cases for a whole virtual PC are written and have not run ([below](#the-two-lab-cases)).

## What was wrong, and what is told now

| Case | Before | Now |
|---|---|---|
| GM-17: the kernel closes the game because the memory is full, and the EA app or Ubisoft Connect stays open | Steam's log has the game's end only when the launcher is closed. More than ten seconds later there was no notice, and after three minutes `tgos why` called it a normal end | About six seconds after the kernel's line: "Game X closed after 10 minutes: the PC ran out of memory". `tgos why` says the same, whenever the launcher is closed |
| GM-17: `systemd-oomd` closes the game | "Stopped from outside", as after Steam's Stop button | The same notice as for the kernel's |
| GM-01: the card doesn't come back after a sleep, or after the driver had switched it off | Nothing at the login; `tgos why` blamed the sleep and said to start the game again | "The graphics card didn't wake up with the PC", in the game, as the reason after it, and at the next login |
| GM-19: the card is lost, and the PC is restarted hours later | Nothing: only the last ten minutes before a restart counted | The login tells it, and says how long after the stop the PC was restarted |
| GM-05: the picture stands still, and the driver writes only that it waits for the screen | Nothing | At the login: "The graphics card stopped updating the screen before the PC was restarted". After a game that ended with an error, a crash or from outside it is the likely reason |
| GM-24: NVIDIA's `intermapRegisterDmaMapping: Failed to insert new mapping node` | The line was read and thrown away; the advice was to check the game's files | After a game that ended with an error or a crash: "... closed after 25 minutes: the graphics driver had an error". At the login after a PC that stopped without a shutdown: "The graphics driver had an error before the PC stopped" |

## By which signs

**A full memory.** The kernel writes two lines when it closes a program. The first names the program's control group, and Steam makes one for each start of a game (`app-steam-app<app>-<number>.scope`). That decides whose it was. Steam's list of process numbers counts only where the
group says nothing, or where the kernel left that line out because it closed many programs at once. The closed process counts as the game if it was using at least a tenth of the PC's memory. **The tenth was chosen, not measured.** `systemd-oomd` ends the whole unit, and the person's own systemd writes that down (`app-steam-app570-4711.scope: systemd-oomd killed ...`).

- If other processes came into the same start more than ten seconds after the kill, the game may have been started once more in its launcher, and the last end counts. If that has only an error code, the sentence is "the PC's memory had been full", without a second report.
- A later recorded crash of a program in the game's own folder counts more than the kill.

**A card that doesn't wake up.**

| Driver | The line | Counts |
|---|---|---|
| amdgpu | `resume of IP block <...> failed`, `amdgpu_device_ip_resume failed` | always; inside a restart of the card the driver's last word decides |
| i915 | `Failed to re-initialize GPU`; `Failed to initialize GPU, declaring it wedged` | the second only if the first such line of that start came with a wake-up: the driver writes it for a card that never worked, too |
| xe | `resume failed`, `runtime resume failed` | always |
| NVIDIA | `RmInitAdapter failed` | as i915's second, and only from the second one within three minutes: one try can fail and the next one work |

amdgpu's `ring ... uses VM inv eng` says that the card is back, however late it comes. The other drivers have no such line. After one more sleep without a new error the card's state is unknown for them, and no later game is blamed on it.

**A card that died while nobody was there.** There is no limit in time where the driver says that only a restart helps (NVIDIA's numbers 79, 120 and 154, xe's `declared ... as wedged`, amdgpu's `device lost from bus`). For another stop that the driver couldn't repair there is none if nobody logged in, started a program or
restarted from the menu after it: `GPU Recovery Failed` alone doesn't prove a dead card.

**A picture that stands still.** `flip_done timed out` and NVIDIA's `Error while waiting for GPU progress` count without a stop of the card in two cases only: three of them within a minute, if that start of the PC ended within ten minutes; or a single one in the last three minutes of a start that ended without a shutdown.
Nothing is told if the desktop or the PC was closing already, or if somebody used the desktop after the line. A DMCUB error alone never counts: it says that a command to the card's display processor failed, and nothing about the picture.

**NVIDIA's error.** Only in the last ten seconds before an end with an error or a crash, or in the last three minutes of a start that ended without a shutdown. The driver's source shows that the line is a failed mapping, not a full memory. So the text says: "Players report it when the card's memory is nearly full."

## Together with the notices that wait

A notice waits behind the lock screen, and what a session left over comes at the next login ([D-408](../../../docs/decisions.md#d-408)). Where the two met, four things were wrong and are repaired, each with a test in `tests/test_why_waits.py` that fails on the code before:

- A notice said "restart the PC" about a card that had come back with the next sleep while the notice waited. It is dropped now if the driver says that the card is back.
- NVIDIA's error was told twice at a login: by the look at the card, and by the notice that the game had left over.
- A program that crashed with a card which NVIDIA's or Intel's driver couldn't start got no word about the card while a game ran.
- The notice about a crash of the whole desktop said "stopped responding" about every card, also about one that hadn't woken up.

A game that the kernel closes behind the lock screen is told once, whether or not its launcher is closed meanwhile, and not if the game was started again since.

## What was run

- `tools/kernel-words.py` on the unpacked base (kernel 7.3.9-ogc1.1): 68 of 68 texts are there. NVIDIA's lines can't be checked in this base.
- The new tests on the code before: 142 of them fail. The others hold what must stay silent. 32 faults planted in the new code were each noticed by a test, after tests were added for the ones that had slipped through.
- A second review found eight points, and seven are repaired; 28 of the new test cases fail on the code before these repairs. The worst: a game that failed 45 minutes after a second, good wake-up was blamed on the card. The eighth stays on purpose: a stopped screen is told after the game and once more at the next login, as a lost card is, because nobody
  may have seen the first notice. 28 more planted faults were noticed.
- The review ran 6,000 random mixes of all known lines through the reader: no exception, and nothing told twice at two logins in a row.
- The base's `journalctl` in the place of the stand-in, on made journal files: all tests of `tests/test_graphics.py` pass but one, which asks for a journal without a last record.
- `tests/test_why_waits.py`: 23 tests, 10 of which fail on the code before the repairs of the section above.

## The two lab cases

`lab/edge-cases.py`, for a whole virtual PC. **They have not run yet.** A stand-in for the PC runs each of them with 15 and 14 wrong answers, and the case notices every one (`tests/test_edge_cases_lab.py`).

- `a-launcher-that-stays-open-after-a-full-memory`: a launcher, a small helper and a game with a fifth of the memory in one start of Steam's. The kernel itself closes the helper, about which nothing may be told, and then the game. The memory isn't full, for that would take the desktop too: root asks the kernel for its program against a full memory (SysRq f) and marks the process.
- `a-graphics-card-that-does-not-wake-up`: the PC really sleeps, and root writes amdgpu's lines after it. Nothing is told behind the lock screen, nor of a card that the next sleep brings back. One that stays away is told once the screen is open, by `tgos why`, and once more at the next login.

## Limits

- Steam from Flathub and Epic's launcher have no early notice after a full memory: neither gives a group or a list of numbers that says whose process it was.
- A launcher that uses more than a tenth of the memory would be told as the game. If the kernel closes a second large process first and the game runs on, there is a notice all the same.
- That Wine sets a program's working folder, on which the rule about a later crash rests, was not checked. If it is another one, the full memory stays the reason.
- During a game nothing is told of the lines that NVIDIA's driver and i915 also write for a card that never worked, only after it and at the login. Waking from hibernation is called "didn't wake up". An older Radeon (RX 400 and 500) has no line that says that the card is back.
- If the card fails once more in the same start of a game after it had come back, the game's end and the next login tell it, but no second notice comes during the game.
- On a laptop with two graphics chips, a card that doesn't wake up brings the advice to restart the PC, although the game may run on the other chip.
- The three keys start `/sbin/reboot`, which asks systemd as an ordinary restart does (read in the source). So a frozen picture with a single line, and then the three keys, is not told. Three such lines within ten minutes before a restart from a terminal, from the login screen or with TGOS's own button are told although nothing may have been wrong.
- A game that hangs after NVIDIA's error and is closed with Steam's Stop button is not told, nor is a frozen PC that was restarted with the three keys.
- After a login the two reports of one stop can stand beside each other: the game's about the stopped screen, and the login's about NVIDIA's error, if the driver wrote both kinds of lines.
