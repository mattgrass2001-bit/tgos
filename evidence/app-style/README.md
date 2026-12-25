# The style of KDE's programs: what was seen where (E-1001, E-1002, 2026-12-25)

What it is and how it is built: [packaging/look](../../packaging/look/README.md#the-compiled-parts). Why: [D-500 and D-502](../../docs/decisions.md#d-500). How the step that compiles it was tried: E-1000,
[the runs](../look-compile-step/runs.txt).

**In short:** Files, Terminal, the text editors, Archives, System Monitor, About This PC and Settings draw with TGOS's own style on a real start in a VM, in light and dark (VIRTUAL). Files, Terminal and Text Editor open as fast as with KDE's
style; Settings took 45 to 59 ms longer. When the style cannot be loaded, the desktop and every program start with KDE's Breeze and the administrator's password still works. A password typed at the login screen right after a start was lost
four times of four, for a reason that is not known ([below](#logins-that-took-no-password)). No real PC has shown it yet, and KWin drew with the processor there.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look_programs.py` and `tests/test_edge_cases_lab.py` | the build step's checks, the patches, the colors and measures, the lab case on made-up answers | UNIT |
| A container | the base's own Plasma 6.8.4 and KWin with the compiled style, light and dark: pictures of all 65 pages of Settings, of the programs, of the questions, with one administrator and with two, in German with letters of 14 points | UNIT: nothing started |
| The lab case `the-look-of-the-programs` (`lab/edge-cases.py`) | a VM on one of GitHub's machines: a real start, a login by keyboard, eight programs in light and dark, a file window, the administrator's password right, wrong and refused, how long programs take to open, and the same with a damaged style | VIRTUAL |

## The runs in the VM

| Run | State | What it found |
|---|---|---|
| [1](https://github.com/mattgrass2001-bit/tgos/actions/runs/51703132939) | `33b70b3e`, the branch's files over the developer build | 15 of 16 checks passed ([the lines](run-1.txt)). The one that failed expected the wrong number: `pkexec` ends with 127 and not with 126 when somebody gives up after a wrong password. The case takes both now. |
| [1](https://github.com/mattgrass2001-bit/tgos/actions/runs/51703132939), second machine | the same, as a whole image built from the branch | `the-look-on-the-desktop` passed 35 of 38 checks and `a-start-without-warnings` 9 of 11. All five that failed come from two logins that took no password ([below](#logins-that-took-no-password)). |
| [2](https://github.com/mattgrass2001-bit/tgos/actions/runs/51708011182) | `62ed88ea`, a whole image built from the branch, with the repairs of the review | `the-look-on-the-desktop` passed all 38 checks, `the-look-of-the-programs` all 23, `a-start-without-warnings` 10 of 11 ([the lines](run-2.txt)). The one that failed is a login that took no password. |

How long a program takes from its start until its window has a picture, the middle of seven starts, in run 1:

| Program | TGOS | Breeze |
|---|---|---|
| Files | 248 ms | 248 ms |
| Terminal | 235 ms | 231 ms |
| Text Editor | 186 ms | 186 ms |
| Settings | 848 ms | 789 ms |

In run 2: Files 213 ms with TGOS's style and 206 with Breeze, Terminal 195 and 194, Text Editor 165 and 164, Settings 754 and 709.

The case fails when a program needs more than 1.2 times the time with Breeze and 80 ms on top.

In the container we also opened the everyday programs of [D-530](../../docs/decisions.md#d-530) with it, in light and dark: Okular with a PDF file, Koko, Elisa, Haruna and Kalk. All five drew with it and none crashed. They had no photos, music or films to show.

## With a style that cannot be loaded

In the VM the file `tgos6.so` was replaced by a text. After the next start the desktop, Files, Settings and Terminal drew with Breeze, the administrator's password worked, and nothing crashed.

In the container the file was also missing, cut in half, without one name that it needs from Qt, and marked as made for a newer Qt. Every program and the desktop ran with Breeze each time, with the style as it is after the repairs of the review ([the output](damaged-files.txt); `whole` is the undamaged file).

## Logins that took no password

On whole images with the style every login that was typed as soon as the PC answered was lost: two of two in run 1, two of two in run 2. None of four such early logins was lost in runs of the same cases without the style. All seven
logins for which the lab case waited 20 seconds went through. One of the four lost ones was typed a second time, and that was taken; the other three were not tried again. Without the style one login that waited was lost once. What we found:

- The login screen's own program does not load the style: its controls are QML. Only KWin does, which hands the keys on.
- In the container the login screen had its first picture after 2.50 to 2.66 seconds with TGOS's style and after 2.50 to 2.72 with Breeze, six starts each, on one processor. With nothing of it in memory, as after a start, it took 2.62 to 2.82
  seconds and 2.73 to 2.89, five starts each.
- Every key of a password arrived in its field with both styles, also when the typing began 0.3 seconds after the login screen's start, and with four other programs on the same processor.

So the VM shows a difference and the container shows none. The reason is not known, and until it is, this counts as a fault of the style: [KI-611](../../docs/known-issues.md). Four against four is a small number, and the four without the
style come from other runs. The other lab cases wait before they type now.

## Runs still owed

The style went into `dev`, the channel for untested builds, before these runs:

1. `the-login-screen-takes-the-password`, twelve logins that wait, with both styles in turns, and `a-start-without-warnings` once more with the wait ([started](https://github.com/mattgrass2001-bit/tgos/actions/runs/51712548973), its result is not in this record).
2. `a-password-typed-right-after-a-start`: twelve real starts, both styles in turns. The password is typed as soon as the start is done, and a second time when the first was lost.

## What a second review found

A reviewer who had not written it read the state `33b70b3e` and tried parts of it in the container. No crash, no endless loop and no use of freed memory. Ten findings, all repaired:

1. With one administrator the password window did not say whose password it asks for. It always does now.
2. The question of a program that wants to control the PC was cut off with large letters and in German. It wraps now.
3. Pages in windows with tabs were 8 points too short.
4. The questions of the desktop portal did not open when somebody had chosen another style for Qt's QML controls.
5. After a change to Breeze a running program kept TGOS's colors.
6. Several programs that started at once wrote the same draft of a color file. Each has its own now; 60 of 60 starts, 12 at a time, had the right colors.
7. The lab case could pass with the first two broken. It reads both windows as a screen reader does now.
8. A rebuilt package of KDE with the same version went unnoticed. The build compares the release too and stops.
9. After an empty answer the password window's OK button stayed gray. This was repaired by reading; it was not seen before or after.
10. A program that ended could wait for a drive that does not answer.

## What is not shown

- A real PC, a graphics card, and several screens with different scales.
- Windows for pairing Bluetooth devices, for signing in to a Wi-Fi network and for a VPN. They take the style like all others, and nobody has looked at them.
- Programs from Flathub draw with Breeze in TGOS's colors, because their Qt is another one.
- Small points that the style does not reach: KI-610.
