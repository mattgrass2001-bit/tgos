# The style of KDE's programs: what was seen where (E-1001 to E-1003, 2026-12-25)

What it is and how it is built: [packaging/look](../../packaging/look/README.md#the-compiled-parts). Why: [D-500 and D-502](../../docs/decisions.md#d-500). How the step that compiles it was tried: E-1000,
[the runs](../look-compile-step/runs.txt).

**In short:** Files, Terminal, the text editors, Archives, System Monitor, About This PC and Settings draw with TGOS's own style on a real start in a VM, in light and dark (VIRTUAL). Files, Terminal and Text Editor open as fast as with KDE's
style; Settings took 45 to 59 ms longer. When the style cannot be loaded, the desktop and every program start with KDE's Breeze and the administrator's password still works. The login screen takes a password as early and as
surely as with KDE's style ([below](#logins-that-took-no-password)). No real PC has shown it yet, and KWin drew with the processor there.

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
| [3](https://github.com/mattgrass2001-bit/tgos/actions/runs/51712548973) | `4f8cf1ce`, a whole image | Twelve logins that wait about 25 seconds: all twelve passwords were taken at once, and all twelve with TGOS's style, because the case's way to change the style did nothing. `a-start-without-warnings` passed 10 of 11 checks; the one that failed found an error of the lab's own early ssh ([the lines](logins-that-wait.txt)). |
| [4](https://github.com/mattgrass2001-bit/tgos/actions/runs/51720999841) | `3f1d06b7`, a whole image | The two cases about the login screen, both styles in turns: twelve logins that wait, and twelve real starts with the password typed at once. All 24 passwords were taken at once ([the lines](logins-both-styles.txt)). |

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

In runs 1 and 2 four logins were typed as soon as the start was done, and all four were lost. In earlier runs without the style none of four was. All seven logins of these two runs for which the lab case waited 20 seconds went through. So the
style was a suspect ([KI-611](../../docs/known-issues.md)). It is not the cause:

**Twelve real starts, with TGOS's style and with KDE's in turns** (run 4, E-1003). The password was typed as soon as systemd was done.

| | TGOS | Breeze |
|---|---|---|
| Passwords taken at once | 6 of 6 | 6 of 6 |
| From the start of the login screen's KWin until its field is there, middle value | 4.1 s | 4.1 s |
| The same, shortest and longest | 3.6 and 4.6 s | 3.6 and 4.4 s |
| From then until the first key of the password | 1.7 to 5.8 s | 3.5 to 7.1 s |

"The field is there" is KWin's first line "Input method is trying to show itself", which comes when the login screen asks for the keyboard of the screen. We take it as the sign for the field; the login screen itself writes nothing.

**What a lost password looks like.** One more login was lost on the way there, in [a run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51717408999) that then stopped on a mistake in the case. [Its journal](a-lost-password.txt), in seconds of the start: KWin starts at 22.3, the field is there at
29.9, and the password is refused at 32.8. That PC needed 7.6 seconds instead of 4.1. Typing a password takes the lab 3.3 seconds, so its first digits came at about 29.1, before the field, and the service got the rest. This time is worked out and not
measured. The four older losses left no journal that says it, so for them the same reason is likely and not shown.

In the container both styles are equal, too: the first picture of the login screen after 2.50 to 2.66 seconds with TGOS's style and 2.50 to 2.72 with Breeze (six starts each), with nothing in memory 2.62 to 2.82 and 2.73 to 2.89 (five each), and
every key of a password in its field.

The other lab cases wait before they type now. A password that was refused for this reason can be typed again: that was tried once, in run 2, and it was taken.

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
