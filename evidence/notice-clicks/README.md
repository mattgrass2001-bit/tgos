# A press on a notice opens what it is about

Decisions [D-595](../../docs/decisions.md#d-595), [D-596](../../docs/decisions.md#d-596) and [D-597](../../docs/decisions.md#d-597), experiments E-1133 to E-1137, 2026-12-29. Level UNIT up to E-1136: the KWin, Plasma 6.8.4 and Files of the pinned base ran in a container
without a graphics card, with TGOS's look, and automated input pressed on the notices. [E-1137](#on-a-whole-virtual-pc-e-1137) is VIRTUAL: the developer build `dev-g9a53e15` on a whole virtual PC. Nothing here was seen on a real PC or with a real flash drive.

## What was tried (E-1133)

| Notice | What a press opened |
|---|---|
| A flash drive was plugged in (its card at the bar, which is [gone since](#one-notice-for-a-drive-e-1135); the drive was made up at the place of udisks) | The drive was mounted, and Files came to the front with its folder. The same for two quick presses and for a press while another program was mounting it |
| A new screen, a network, a USB device | Display Configuration, Wi-Fi & Networking, USB Devices |
| A battery of a device, the health of a disk, a phone | Energy, SMART Status, KDE Connect |
| A warning of TGOS with the hint `problems` | TGOS Security on the page Problems |
| A program without an action of its own | its window; the one used last when it had one open; Files when none was open |
| A picture that a notice shows, and `run.exe` | the picture opened; `run.exe` was marked in its folder and not started |
| A finished copy, one that goes on, one that failed | the folder with the file marked; the folder, and the notice stayed; Files |
| A question with the buttons "Allow" and "Refuse" | the program came to the front, and the question got no answer |
| "Log In" of a public network | the notice's own button "Log In" |
| A notice whose program has ended, with its action | the program was opened |
| Something was unplugged, and a part without a window | nothing, as intended |
| Two of these in the list behind the clock | the same as in the corner, and the list closed |

`tests/test_notice_clicks.py` runs the rules of the page `Ways.qml` with 51 notices, hostile ones among them: a hint is a name of the list and never a command.

**What was found on the way:** Plasma's list of windows names a program without ".desktop", and KDE's notices compare it with a name that has it. So the step "raise the program's window", which our first cards took over from KDE, had never
worked ([KI-747](../../docs/known-issues.md)).

**A second review** pressed hostile notices and found six faults, all repaired and held by the tests: an address such as `steam://…#.png` counted as a picture and started its program; what a program calls a folder was opened by its
kind, also when it was a file; a press ended a question that is kept in no list; a notice went away although its program could not be started; a file that is held over a notice opened the notice's page and not the window to drop it on; and one
entry of the menu restarts Waydroid when it is started.

**Not shown:** a real drive, a drive that asks for a password, a phone, and Disks itself, which needs the real udisks and only began to start here. The scripts are in [by-hand](by-hand), the windows that they saw in [logs](logs).

## Two urgent notices and a game (E-1134)

The notice about two disks with the same TGOS, and a window that fills the screen:

| Case | After 2 seconds | After 15 seconds | When the window closed |
|---|---|---|---|
| The game runs, then the notice comes | above the game (KWin's layer 7, the game is in 5) | behind it (layer 4) | in sight at its place |
| The notice is there, then the game starts | in sight | behind it | in sight at its place |
| Two screens: the game on the one with the notices, work on the other | above the game | behind it | in sight at its place |
| A notice without the mark, such as a failing disk | above the game | above the game | in sight |

How many frames that gives back was not measured.

## Many notices at once (E-1133)

`bench/noticeperf.py` in the same session, with the notices before the change (commit `9bff86c4`) and after it (`598eb3a3`), in turns, two runs each. The processor's time for all notices of a step, and the longest time in which the
desktop answered nothing:

| Notices | Before | After |
|---|---|---|
| 1 (the first, second and third) | 220 to 380 ms, at most 184 ms without an answer | 230 to 400 ms, at most 204 ms |
| 10 | 910 and 970 ms, at most 123 ms | 970 and 890 ms, at most 121 ms |
| 30 | 1010 and 1090 ms, at most 335 ms | 1050 and 1020 ms, at most 299 ms |
| 100 | 1350 and 1480 ms, at most 303 ms | 1450 and 1450 ms, at most 274 ms |

The two runs of one version differ as much as the versions do, so a cost of the change can't be seen here. The container draws with the processor, so these are no numbers of a real PC, and the limits
were wider than usual: 400 ms of the processor for one notice, 3 seconds without an answer. The output is in [logs/noticeperf.log](logs/noticeperf.log).

## One notice for a drive (E-1135)

On a real PC with the developer build `598eb3a3` a flash drive brought a second, other kind of notice at the lower right, and the one at the upper right could not be pressed (reported, not recorded). The part of the tray for
drives did that: when the drive could be read it closed the system's notice "USB Device Detected" and showed a card of its own above the bar. The first table on this page has that card in its first line. It was tried, and it was taken for
the notice.

Now the notice in the corner is the only one ([D-597](../../docs/decisions.md#d-597)). The left picture is a second after a drive was plugged in, the right one is after a press on the notice:

![The notice of a drive with its name at the upper right, and the folder of the drive in Files](drive.webp)

| Case | What was seen | Script and log |
|---|---|---|
| Plugged in, then a press | "USB Device Detected" makes room for a notice with the name of the drive at the same place; no other window of the desktop opens. The press mounts the drive and brings its folder to the front | `k1` |
| A press on "USB Device Detected", a second before the drive is there | The drive opens as soon as it is there | `k2` |
| Nobody presses, the notice leaves the screen; later a press on it in the list behind the clock | The drive opens | `k2` |
| Files is open behind another window | The folder of the drive comes to the front | `k3` |
| The drive is pulled out while its notice is there | The notice goes | `k4` |
| A press on "USB Device Detected", and no drive comes | Files opens after five seconds | `k5` |
| Two quick presses; a press while something else mounts the drive | One window with the folder | `k5` |
| The drive can't be mounted | The panel opens and says so | `k7` |
| Two partitions | Two notices, and each opens its own | `k8` |
| A copy is done while the notice of a drive is known | A press on the copy opens its folder, three times out of three | `k9` |
| Two partitions with the same name | Two notices, the second a second later, and each opens its own | `k10` |
| A press while another program makes the drive safe to unplug, and a failed unplugging later | Nothing opens, and the panel stays closed | `k10` |
| A press at 18 moments, from 0.1 to 3 seconds after "USB Device Detected" came, with a drive that can be read after 1.1 seconds | 16 presses opened the drive. Two opened nothing: one in the first moment, when no notice takes a press, and one at 1.2 seconds, when the one notice made room for the other. The first version opened nothing from 1 to 1.6 seconds | `k12`, `k12-first-version` |
| A drive without "USB Device Detected", such as an SD card, and a press in the first half second of its notice | Nothing opens: that press was meant for the window below. A press at 1.5 seconds opened the drive | `k14` |

The drive was made up at the place of udisks, and `usbnote.py` stood in for the program that sends the system's notice, with the same words and hints. It closed the notice when it was asked to. The logs leave out what the toolkit says about fonts and
old functions.

**An independent review** of the first version found the last three lines of the table, and each did the wrong thing: copies and notices are numbered separately, and a press on the second copy opened the flash drive, whose notice was the second notice;
Plasma refuses the same words twice within a second, so the second partition had no notice; and a press that had opened nothing was kept in memory, so that the panel opened by itself when unplugging failed later. All were repaired, the tests
hold them, and every case of the table ran again with the final version.

**Together with the icons on the desktop:** `tgos-newest-usb` first asked `tgos-drives`, which came with the icons (D-591), to open the drive. That program doesn't wait, so a press before the drive was ready brought its window "This drive isn't there"
(`k15-with-tgos-drives`). Now `tgos-newest-usb` only names the disk, and the tray opens the drive as soon as it is ready (`k15`). `k1`, nine of the moments of `k12` and three of `k14` ran again with all parts together. They did the same as before, but for the press at 0.3 seconds: it still fell into the notice's first half second and opened nothing.

**A click that was lost:** in one run of `k1` a press opened nothing. The card had the pointer and heard of no button: [fake.py](../edge-case-rounds/plasma-without-a-vm/fake.py), which moves the pointer and presses, creates the session's first pointer, and a press right after it reaches no window. With 1 ms between them
three of four first presses were lost, and none of four when the pointer had been there for a second (`k13`, with a card that wrote each press into a log). The script waits 200 ms since.

**Not shown:** two drives that change places in KDE's list between a press and the opening (the press is forgotten then, by reading only), a real drive, an SD card, a disc, an encrypted drive, and a real PC ([KI-749](../../docs/known-issues.md#defects-in-tgos)).

## A search for faults (E-1136)

An independent search read the part as it was in `598eb3a3` and found thirteen faults. They were repaired and tried in the same session, scripts and logs `r1` to `r7`:

| Fault | Now |
|---|---|
| A second press on a warning did nothing when TGOS Security showed that page already; the first one left a covered or minimized window where it was | The window comes to the front, with the page |
| TGOS Security, opened by a notice, ended when the desktop's program was started again | It has a unit of its own |
| A press beside the field of a half typed reply threw the reply away | The press only goes on with the reply |
| A warning about a disk was gone after a press, and with it the name of the disk | It leaves the screen and stays in the list |
| A notice of a sandboxed program stayed after a press, and one whose program had ended opened nothing | It goes, and the program is started when it has no window after three seconds |
| A slow double click opened two things: the next notice moved below the pointer | A notice that has moved takes no press for half a second |
| A picture that was deleted meanwhile brought an error of another program | Its folder opens |
| Two devices at once, a wireless receiver, a webcam with a microphone opened the page of the wrong device | The page of all USB devices |
| A controller opened a page that the base hides | The page of all USB devices, and the build stops when the base hides a page of the list |
| A press on "USB Device Detected" brought an old window of Files | See above |

While repairing them one more was found: Files, when it was open already, only asked for attention in the bar. It comes to the front now.

**Not shown:** a press on a notice with a half typed reply in the list behind the clock.

## On a whole virtual PC (E-1137)

The lab cases `a-stick-that-is-plugged-in` and `a-press-on-a-notice` ran on the developer build `dev-g9a53e15`, installed on a virtual PC. The stick is a USB drive of the virtual machine, so the kernel, udisks and Plasma find it as they find a real
one. Automated input pressed on the notice. In the second case the stick's only partition is one to start a PC from (an EFI partition), which nothing opens by itself:

![The notice of the drive HOLIDAY at the upper right of the desktop, and after a press the folder of the drive in Files](drive-vm.webp)

| What was seen | Case |
|---|---|
| One notice with the name of the drive, no panel, and the keyboard stays with the window in which somebody writes | `a-stick-that-is-plugged-in` |
| A press opens the folder of the drive in Files, also for a stick that has only a partition to start from | both |
| The panel says how much room there is, and names the program that still reads from the drive | `a-stick-that-is-plugged-in` |
| Pulled out without a word: no folder is left, and the drive goes from the list | `a-stick-that-is-plugged-in` |
| A warning of TGOS opens its page, one about a disk opens Disks, and a question gets no answer from a press | `a-press-on-a-notice` |
| An urgent notice covers a window that fills the screen, is gone from it after a while, and is there again when that window closes | `a-press-on-a-notice` |

**The first run failed at 4 of 28 checks** (run 52465743917, [output](vm/a-stick-that-is-plugged-in-first-run.txt) and [output](vm/a-press-on-a-notice-first-run.txt)). In each the image did the right thing, and the check asked wrongly:

| Failed check | Why | Repair of the case |
|---|---|---|
| "then it can go, and the line says so" | The line "This device can now be safely removed." stands for about five seconds, and the check read it after seven. In the container it stood from the press until between 3.8 and 4.9 seconds after it ([`k16`](logs/k16.log)) | It reads right after the press |
| "the message goes by itself" | The notice had gone. The icon of the drive on the desktop, which is new, has the same name | It looks for a notice with the name |
| "a keyboard was plugged in" | No notice came. By reading, KDE tells only of a device at a port that the kernel calls removable, which the firmware of a PC says. In the virtual PC it calls none so, as the second run printed | The case sends the notice with KDE's words and hints, and prints what the kernel says of the ports |
| "a warning of TGOS opens the page that it is about" | The page was in front. Its window is called "Security" since #421, and the check wanted "TGOS Security" | It wants "Security" |

**The repaired cases passed with all 28 checks** on the same build (run 52469694020, [output](vm/a-stick-that-is-plugged-in.txt) and [output](vm/a-press-on-a-notice.txt)). The line after ejecting said "This device can now be safely removed.", and
the kernel says "unknown" of the ports of all six USB devices in the virtual PC, and "removable" of none. Each of the four checks also passes against stand-ins that behave as the image did, and the old cases fail against them (`tests/test_edge_cases_lab.py`).

**Not shown:** "USB Device Detected" and how it makes room for the drive's own notice, which only the container showed (E-1135), because the virtual PC has no such port; a real drive and a real PC (KI-749).
