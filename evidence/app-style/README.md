# The style of KDE's programs: what was seen where (E-1001, E-1002, 2026-12-25)

What it is and how it is built: [packaging/look](../../packaging/look/README.md#the-compiled-parts). Why: [D-500 and D-502](../../docs/decisions.md#d-500). How the step that compiles it was tried: E-1000,
[the runs](../look-compile-step/runs.txt).

**In short:** Files, Terminal, the text editors, Archives, System Monitor, About This PC and Settings draw with TGOS's own style on a real start in a VM, in light and dark (VIRTUAL). Files, Terminal and Text Editor open as fast as with KDE's
style; Settings took 59 ms longer, in 848 ms. When the style cannot be loaded, the desktop and every program start with KDE's Breeze and the administrator's password still works. No real PC has shown it yet, and KWin drew with the processor there.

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
| [1](https://github.com/mattgrass2001-bit/tgos/actions/runs/51703132939), second machine | the same, as a whole image built from the branch | `the-look-on-the-desktop` passed 35 of 38 checks and `a-start-without-warnings` 9 of 11. All five that failed come from two logins that took no password ([below](#two-logins-that-took-no-password)). |

How long a program takes from its start until its window has a picture, the middle of seven starts, in run 1:

| Program | TGOS | Breeze |
|---|---|---|
| Files | 248 ms | 248 ms |
| Terminal | 235 ms | 231 ms |
| Text Editor | 186 ms | 186 ms |
| Settings | 848 ms | 789 ms |

The case fails when a program needs more than 1.2 times the time with Breeze and 80 ms on top.

In the container we also opened the everyday programs of [D-530](../../docs/decisions.md#d-530) with it, in light and dark: Okular with a PDF file, Koko, Elisa, Haruna and Kalk. All five drew with it and none crashed. They had no photos, music or films to show.

## With a style that cannot be loaded

In the VM the file `tgos6.so` was replaced by a text. After the next start the desktop, Files, Settings and Terminal drew with Breeze, the administrator's password worked, and nothing crashed.

In the container the file was also missing, cut in half, without one name that it needs from Qt, and marked as made for a newer Qt. Every program and the desktop ran with Breeze each time, with the style as it is after the repairs of the review ([the output](damaged-files.txt); `whole` is the undamaged file).

## Two logins that took no password

On the whole image two of four logins ended at the login screen, one of them with "Authentication failure" in the log. In the 17 test jobs before it, without the style, 1 of 59 checks for an open desktop had failed, so the style was a suspect. What we found:

- The two that failed are the two for which the lab case typed as soon as the PC answered. The two for which it waited 20 seconds went through, and so did both on the other machine.
- The login screen's own program does not load the style: its controls are QML. Only KWin does, which hands the keys on.
- In the container the login screen had its first picture after 2.50 to 2.66 seconds with TGOS's style and after 2.50 to 2.72 with Breeze, six starts each, on one processor.
- Every key of a word typed there arrived with both styles, also with four other programs on the same processor. The first key took 292 ms with TGOS's style and 276 with Breeze, every other one at most 8 ms.

So the most likely reason is a key that came before the login screen was ready. The cases wait now. It is not proven: a real start reads from a cold disk, and the container does not. The lab case `the-login-screen-takes-the-password` logs in twelve times, with both styles in turns, and is still owed.

## Runs still owed

The style went into `dev`, the channel for untested builds, before these runs:

1. `the-look-of-the-programs`, `the-look-on-the-desktop` and `a-start-without-warnings` on a whole image with the repairs of the review ([started](https://github.com/mattgrass2001-bit/tgos/actions/runs/51708011182), its result is not in this record).
2. `the-login-screen-takes-the-password`, and `a-start-without-warnings` once more with the wait.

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
