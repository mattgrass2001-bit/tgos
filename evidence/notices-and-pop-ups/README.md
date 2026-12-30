# The notices and the calendar in TGOS's look: what was seen where (E-1030 to E-1033, 2026-12-24 and 2026-12-25)

What it is and how it is built: [packaging/look](../../packaging/look/README.md#the-notices-and-the-calendar). Why: [D-515](../../docs/decisions.md#d-515).

**In short:** the notices, their list and the calendar work on a real start in a VM (VIRTUAL): buttons, an answer that is typed, a copy with how far it is, a hundred notices at once, a game that fills the screen, two screens, a large and a small screen, light and dark. The third run passed all 28 checks, on
a whole system built from the branch. No real PC has shown it yet.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look_notices.py` | the rules that must stay true: which file asks what, the words in 21 languages, the limits, the files that stand before KDE's | UNIT |
| A container | Plasma 6.8.4 of the pinned base, on another compositor (sway) without a graphics card: pictures, clicks, typing. No glass, no window animations | UNIT: nothing starts there as on a PC |
| The lab cases `the-notices-of-the-look` and `a-game-on-one-screen-and-work-on-the-other` (`lab/edge-cases.py`) | a VM on one of GitHub's machines: a real start, a login by keyboard, KWin, a screen reader that reads and presses, automated input | VIRTUAL |

## The runs in the VM

| Run | State | What it found |
|---|---|---|
| [1](https://github.com/mattgrass2001-bit/tgos/actions/runs/51682909403) | `302dbd7a`, its files over that day's developer build | Both cases failed, 19 checks passed and 9 did not. Four faults were in the look (below), the others in the cases: `kioclient` tells the desktop nothing about its copy, `kscreen-doctor` ends with an error outside the desktop's session, and the clock's own name has today's date in it, so its panel looked open. |
| [2](https://github.com/mattgrass2001-bit/tgos/actions/runs/51691419935) | `435da89e`, a whole system built from it | The case with two screens passed (6 checks). The other one passed 20 checks and 2 did not: ten notices at once took 107 ms of the processor each, the limit was 100; and a screen reader did not hear that the list was empty, because the words were only drawn. |
| [3](https://github.com/mattgrass2001-bit/tgos/actions/runs/51703022474) | `5f1ec447`, a whole system built from it | Nothing: both cases passed, 22 and 6 checks. The longest wait of the desktop during a hundred notices was 73 ms. |

What run 1 found in the look, all repaired:

- **A notice that stays until it is closed was moved below the open list, and lay on the bar and the clock.** KDE moves the cards out of the way of an open panel, and below ours is only the bar. While the list is open the cards are off the screen now: the list has the
  same notices. A notice that KDE's settings keep out of the list keeps its card, beside the list.
- **Clear left notices behind.** After a hundred at once, those that still waited for a place on the screen counted as not seen and stayed. They go into the list as soon as it is open, and Clear empties the whole list, also of those that stay until they are closed. A
  copy that is still running stays.
- **Delete did nothing while the keyboard was on a button of a notice.** It closes that notice now.
- **The limit for a flood counted the movement on the screen**, which one notice and ten notices need alike. It is taken off now. What is left on the VM, which draws with the processor, is mostly drawing too, and it varies: 44, 107 and 74 ms for each of ten notices in the three runs, and
  5 to 10 ms for each of a hundred. The case therefore has a limit of 200 ms there, and the tool keeps 50 ms for a PC with a graphics card. The other limit, that the desktop never stands still for more than 250 ms, is the same everywhere; the longest wait was 213 ms.

## What two reviews found

Two reviews of the files by reading, the second one after the repairs of the first. The second gave 17 points. The worst: the desktop crashed at the next notice after somebody had taken a bar with a bell away, because what makes the cards belonged to that bar. It belongs to
KDE's part that lives as long as the desktop now, and in the container a bar was taken away and notices came. Of two clocks both opened when somebody pressed "Show Notifications"; one does now. A picture that was dragged out of a notice opened that notice. All of them are
repaired but the small ones in [KI-640](../../docs/known-issues.md#defects-in-tgos).

## What is not shown

- No real PC has shown it, and no graphics card has drawn it. How smooth it is there is not known.
- No human tester has used it: all input was automated.
- The line for the time that is left, which KDE's settings can switch on, was built and not looked at.

## The other pop-ups (E-1034)

The tray, the clipboard, the choice of emoji, plugged-in devices, the media player, the choice of screens (Meta+P), the list of words for Chinese, Japanese and Korean, the on-screen keyboard and the sounds are ours since 2026-12-25 ([D-516](../../docs/decisions.md#d-516)).

**They ran only in the container and in the unit tests (UNIT).** There, with the real base's Plasma 6.8.4 and stand-ins for the disks, the players and the clipboard's content, each of them opened in light and in dark (the list of words only in dark, with a stand-in for the input method), and KDE's log had no complaint about a file of ours. The
build's own check (`check.py`) found every name and every text in twenty languages in the real base.

**A review by reading and by trying gave six points, all repaired:** an entry of the clipboard that was found with the search and then changed was not on the clipboard afterward; one that was changed to a text that is there already put the old text there; with the search going from no match to some, the
first was not marked; Delete that is held took out one entry after another; a stick stayed "safe to remove" while another part of it was opened; and with Meta+P one Enter turned a screen off when the program could not tell how the screens stand. The clipboard's four were tried again in the container
afterward, and the choice of screens starts without a marked line there. The stick was only read.

**On whole virtual PCs** all of them ran on 2026-12-29 with the candidate of version 0.9.0: the menu of a program in the bar, a stick that is plugged in and taken out, a second screen, the clipboard with a password that a password manager has marked, and the on-screen keyboard with a touch device
([record](../look-on-a-test-pc/README.md#the-first-candidate-of-version-090-e-458-virtual)). One small fault came of it ([KI-259](../../docs/known-issues.md)).

**Not shown:** real screens, sticks and touch screens, and what the sounds are like.
