# The dashboard's window, the notices, and accounts (E-980 to E-985)

For version 0.9. Decisions: [D-490](../../docs/decisions.md#d-490) to [D-494](../../docs/decisions.md#d-494), and item 9 of [D-395](../../docs/decisions.md#d-395). What is left: KI-590 to KI-595 in the [known issues](../../docs/known-issues.md).

A search for edge cases in the dashboard, the notices and the accounts had found the faults that are repaired here. Each was looked for again before the repair. **What has no other mark on this page is UNIT:** the programs of the pinned base (GTK 4.24.2, Plasma and KWin 6.8.4, systemd 262, polkit) ran in containers on a virtual screen, with real clicks and keys. The last section is VIRTUAL.
Nothing here was seen on a real PC.

## A press that did nothing (E-980)

The window builds its pages again when a result gets old and when somebody comes back to it. GTK gives a click only to a button that was there from the press to the release. So the first click into a dashboard that had waited behind another window for more than a minute was always lost: the click brought the window to the front, and that rebuilt the page
between the press and the release. The same happened to a press while a new result arrived, and to the keys Return and space.

`bench/dashboardperf.py --only presses` does fifteen such presses on "Restart now..." and looks whether its question opens. Four more lines look whether the page, the keyboard, a turn of the wheel and marked words stay as they are while a new result arrives.

| Press | Before | After |
|---|---|---|
| first click into a window that waited 5 seconds | counts | counts |
| ... that waited a minute, or an hour | lost | counts |
| a moment before the window comes forward | lost | counts |
| held for 0.09 or for 0.8 seconds while a new result arrives | lost | counts |
| while a check ends | lost | counts |
| Return, or space, while a new result arrives | lost | counts |
| the page and the keyboard stay in place | the page went to its top and back | they stay |

Raw output, with the speeds below: [before](speed/before.txt), [after](speed/after.txt).

[`by-hand/window/window.py`](by-hand/window/window.py) looks at single cases, each with real clicks:

- **A row that is opened while the window's own check still runs** stays open, and the keyboard stays on it. The refresh button took both before.
- **"Turn these notices off" at the end of a long page Problems:** the page stays where it is, and a message says that it worked. While this was tried, the page still ran to its top and back in a quarter of a second, and now and then it stayed there: GTK's stack hands the keyboard to the first thing on a new page, and a
  scrolled page follows the keyboard. That is repaired too, for each page.
- **A new result while a question is open:** the age goes on behind the question, and the page is new as soon as the question is closed.
- **KDE's text at 14, 15, 16 and 20 pt** in windows of 850 to 1280 pixels: every page fits, no name of a page is cut, and the pages' names go below when there is no room at the top.
- **The first click after a minute** opens its question.

## How quickly the window answers (E-981)

`bench/dashboardperf.py` opens the real window with made-up results, uses it, and measures three things for each step: the time from the press to the next picture, the longest time between two pictures while something moves, and the longest time in which the window did nothing. The limit is 100 ms for each, drawn without a graphics card; 150 ms for a step that makes a
page anew. A plain window with a list, measured in a program of its own, raises the limits on a slow machine. The program ends with an error when a step is over its limit or a press was lost.

| Step (the longest of the three times, in ms; the worst run) | Simple view, before | after | Advanced view, before | after |
|---|---|---|---|---|
| open the window | 1457 | 847 | 2180 | 963 |
| open Games the first time | 152 | 31 | 1092 | 36 |
| open Games again | 19 | 29 | 131 | 40 |
| scroll Games | 17 | 17 | 27 | 24 |
| press *Check now* | 78 | 8 | 578 | 20 |
| a new result, with Overview in view | 444 | 43 | 1124 | 100 |
| ... with Games in view | 520 | 28 | 4523 | 31 |
| ... with Updates in view | 287 | 22 | 978 | 44 |
| open the window while a game disk sleeps | 4350 | 749 | 4796 | 868 |
| a check while a game disk sleeps | not there | 32 | 3809 | 81 |

Of the 75 steps 47 were over their limit or lost a press before; of the 83 steps now none. Measured in the base's own GTK 4.24 on a virtual screen without a graphics card, old and new with two processor cores each ([before](speed/before.txt), [after](speed/after.txt)). Opening the window has a limit of three seconds.

It runs in the built image on every pull request that changes the image (`.github/scripts/window.sh`, in `image-check.yml`), and by hand without a PC: `sudo bash tools/base-window.sh /srv/base bench/dashboardperf.py`.

What it found, and the repairs:

- The page Games was the longest stop: all 124 titles were drawn at once, also when somebody looked at another page. Now the page on the screen is drawn first, the others one by one while nothing else happens, and a long list in steps of ten rows. A page that says the same as before is not drawn again.
- The list of games was read and parsed again for each result, which takes some tenths of a second. Now once, until the file changes, and by libyaml's own parser.
- The window waited up to three seconds for a game disk that sleeps. Now it is drawn at once and says that the games are being read.

**Not shown:** a real PC with a graphics card, Wayland (no program can press a button there for another one), and a touch screen.

## A disk that stopped saving (E-982)

btrfs and ext4 stop writing when they find a fault while saving. After that nothing about this start stays on the disk, not even that it was shut down. So the next start said "This PC stopped without being shut down" and "there's nothing to fix", without a notice.

[`by-hand/disk/rig.sh`](by-hand/disk/rig.sh) starts the base's own systemd with TGOS's units, a real btrfs or ext4 as `/var` and a real ext4 as `/boot`, makes `/var`'s disk refuse to save, shuts down, and starts again. `/boot` is read-only there, as TGOS's installer leaves it: a first version of the repair missed that, and its note could not have been written on an installed PC (E-985). Now the program makes `/boot` writable for itself alone, and for everybody else it stays as it was.

| Case | Before | After |
|---|---|---|
| btrfs, an ordinary shutdown | [the program ends with an error; a report about a freeze or a power loss](disk/before-btrfs.txt) | [the report "The disk stopped saving files", and an urgent notice](disk/after-btrfs.txt) |
| ext4, an ordinary shutdown | the same as btrfs | [the same report](disk/after-ext4.txt) |
| switched off with its button, a few minutes later | a report about a freeze or a power loss | [the same report](disk/switched-off-btrfs.txt) |
| only the home folders, on a disk of their own | | [the report names that disk](disk/home-folders-and-a-full-boot.txt), so that nobody copies the files of the good disk onto the failing one |
| a `/boot` that is full, a disk that is made read-only by hand and then writable again | | the same report, once, and none for the second (same file) |
| the disk stops while the shutdown saves the last files | no report | [the report](disk/during-the-shutdown.txt): the program looks once more when everything has ended |
| the disk gives no answer at all during the shutdown | [the program that notes the shutdown holds it up for more than 85 seconds](disk/no-answer-before.txt), until the disk answers again | [after 12 seconds nobody waits for it](disk/no-answer-after.txt) |

**Not shown:** a disk that really fails. What is left stands in KI-591. The whole way on a virtual PC, with the notice on the desktop after the restart, is in the section on [virtual PCs](#whole-virtual-pcs-virtual).

## Warnings that stay (E-983)

[`by-hand/notices/run.sh`](by-hand/notices/run.sh) starts the base's KWin with virtual screens and its Plasma, installs the dashboard's files and sends TGOS's real notices.

**With the pop-ups of "TGOS Security Dashboard" switched off** in the desktop's settings ([before](notices/pop-ups-off-before.txt), [after](notices/pop-ups-off-after.txt)):

| Notice | Before | After |
|---|---|---|
| this PC's check, at the login | not on the screen | not on the screen |
| the PC crashed | **not on the screen** | on the screen |
| a disk is failing (urgent) | **not on the screen** | on the screen |
| a disk couldn't save some data | **not on the screen** | on the screen |

**A game fills the screen with the taskbar, and the person writes in a chat on the other screen** ([before](notices/two-screens-before.txt), [after](notices/two-screens-after.txt)). Before, both notices appeared behind the game within six seconds and counted as told. After, nothing was sent while the game was there; it ended after 40 seconds, and both notices were
on the screen 13 seconds later.

[In fourteen situations](notices/when-a-notice-is-covered.txt) (another window on the same screen, the game minimized, another virtual desktop, no game anymore, and so on) the answer was compared with KWin's own order of the windows. They agree in thirteen. The one marked "WRONG" is the desktop being shown ("Peek at Desktop"): the windows are moved away there and
KWin's order doesn't say so; a picture of the screen showed the notice. One look takes KWin about two milliseconds with 13 windows, in pieces of half a millisecond.

**Not shown:** a PC with two monitors, a real game, and a click on the switch in System Settings (the page lists "TGOS Warnings"; the setting itself was written into its file).

## Accounts and passwords (E-984)

- **An administrator's account without a password** is named in one line by `sudo tgos status` and on the page Overview. The base's own `useradd` and `passwd` made such an account in a container: found; with a password set: not named; a locked account: not named. Only an administrator sees the line. The account `root` without a password is named too. The step in the text, `passwd`, was done as that account and works.
- **Somebody else who is logged in** is named in the three questions of the dashboard before a restart and by `ujust tgos-mode`. The base's `loginctl` was asked with a made-up logind behind it: alone, a second desktop, a session that is ending, no answer.
- **The password window shows the whole command.** The polkit rule takes only plain text in the command of `pkexec tgos` and `pkexec tgos-mode`, and `tgos` refuses other words itself.
- **Two more things ask for an administrator's password,** with the base's own polkitd: an update of the PC's firmware by an account that is no administrator's, and starting or stopping Waydroid by an account that isn't at the screen.
- **The guide** says that TGOS's own windows are in English, and asks for a long password.
- **A folder of another PC** opens in the file manager, and files can be copied both ways ([output](shared-folder.txt), [script](by-hand/smb/inner.sh)). Sharing a folder of this PC with a right-click doesn't work: the command behind the button "Make Me a Group Member" ended without an error, and the account was in no new group
  ([KI-595](../../docs/known-issues.md)). The help page says both.

**Not shown:** two real desktops at once, KDE's whole password window, fwupd and Waydroid themselves, and the status helper reading the accounts under SELinux.

## The attack on all of it (E-985)

Five reviews, each by somebody who had not written the change, tried to break it: the accounts, the disk, the notices, the hands (what waits for a press) and the pages with the speed test. They ran the base's programs and planted faults in the code to see whether a test notices. Together they made 45 finds. Each was repaired, or stands below. The ones that mattered most:

| Found | Now |
|---|---|
| `/boot` is read-only on an installed PC, so the note about a disk that stopped saving could never have been written | the program makes `/boot` writable for itself alone (the disk's section above) |
| the open window drew 60 pictures a second for as long as it was open, also behind a game, because a waiting shape moved on a page that nobody saw | a page that nobody sees doesn't move. The window draws nothing while nobody does anything, and the speed test looks for that |
| after hours behind a game, the window no longer asked for new updates and games, because its own look every ten seconds counted as somebody's | only a person's look counts |
| a press within a fifth of a second after a page was built again was lost. With the desktop's animations switched off, each press was lost until the mouse moved | it counts. GTK looks below the mouse only when the screen asks for the next picture, so the window now asks for it |
| "Tell me at login" stopped the window for good if its file couldn't be read | the switch goes back and a message says so |
| marked words lost their mark, a turn of the wheel was thrown back, and the buttons stayed gray after a result that couldn't be read | repaired, each with a test |
| the notice about a disk that stopped saving never came if the PC stayed off for more than a week | it comes at the next login, whenever that is |
| the speed test stayed green when a press on a page's name opened nothing, when no real press was possible, and in a window that was slow all the time | a step counts only when the press did what it is meant to do, the plain window is measured in a program of its own, and the build fails when no press was tried |

Planted faults: 54 in the window's code, 11 in the disk's. The tests now notice all but one, a waiting time of 0.26 instead of 0.4 seconds, which does no harm. At first they had missed at least 18.

A search for edge cases then attacked the repaired version. Its first ten finds: three had been repaired by the reviews' finds already, one was no fault (the program that reads changed answers does say so in the log), and one, a report that a full disk holds back for more than a week, was tried and is told. The other five:

| Found | Now |
|---|---|
| "Restart now?" opens by itself after going back a version, and could open under a press that was meant for the page. A second click of a double click could be its yes | it waits until nobody presses or types, and the yes of every question takes no press for the first 0.8 seconds |
| the message about the disk didn't say which one when the home folders have a disk of their own | it does |
| a disk that stops while the shutdown saves the last files was told by nobody, and one that gives no answer held up the shutdown | the disk's section above |
| "No games are installed yet" beside "couldn't be read" | "No games were found, but not everything could be read" |
| four faults that no test would have noticed: a page that is built again under a press, the keyboard on another button, another read-only disk below `/var`, the home folders at the shutdown | a test for each |

31 more planted faults, in these repairs: the tests noticed 30, and the last one has a test now. While they were made, the speed test found one step over its limit: games that came late from a sleeping disk stopped the window for 166 ms, because two pages were built at once. Now only the page in view is built at once (112 ms).

The search attacked that version again. Of its next eight finds one belongs to the work on disks: which comes first, copying or restarting, in the notice while the PC still runs. The others:

| Found | Now |
|---|---|
| a press in the very moment in which a page is built again was lost, for 48 to 95 ms: GTK goes on sending presses to the old page | what lies below the mouse is taken off the screen for a moment as soon as the new page has its place, and GTK looks again at once. The speed test presses in that moment, with and without animations |
| an account made months later was told to copy its files "now", because of an old event, without a year | a disk counts as news for 30 days after the start that made the report, so a PC that was off for a year is still told. A date in another year has its year |
| on a full `/boot` the first note could not be written, because its folder needs room that the empty note doesn't | the first look after a start makes the folder, long before anything goes wrong |
| behind a locked screen, the notice about a disk's errors went into the desktop's list again every six hours | once for a login, until somebody has seen it |
| an opened row of the Advanced view closed when the window's own check ended | it stays open |
| an open question kept the window asking for 20 pictures a second | none. It looks whether the question is still open, and draws nothing |
| the page Problems was built twice when it came into view | once |
| the switch "Tell me at login" read a file with blanks before its keys, or with a byte-order mark, otherwise than systemd does | as systemd does |

28 more planted faults, in these repairs: the tests noticed 27, and the last one, a window that goes on looking for an end that has come, has a test now.

## Whole virtual PCs (VIRTUAL)

Three virtual PCs with an image built from this work, SELinux on, and the lab's cases (`lab/edge-cases.py`):

| Case | Seen |
|---|---|
| [`a-disk-that-stopped-saving-is-told-after-the-restart`](vm/a-disk-that-stopped-saving-is-told-after-the-restart.txt) | The disk takes no more data and btrfs makes the home folders read-only. TGOS notes it on `/boot` before anybody restarts the PC. After the restart there is one report, the urgent notice is on the screen, the page Problems shows the report, and the note is gone. The start after that says nothing more |
| [`a-disk-that-had-errors-is-told-of`](vm/a-disk-that-had-errors-is-told-of.txt) | A damaged file and a disk that takes no more data are told once each, the second with an urgent message on the screen; healthy disks are not told of |
| [`a-start-without-warnings`](vm/a-start-without-warnings.txt) | No service fails, and the log has no error that nobody has read |
| [`a-notice-waits-for-a-full-screen-program`](vm/a-notice-waits-for-a-full-screen-program.txt) | Two notices wait until the program that fills the screen has ended |
| [`a-crash-is-kept-and-told`](vm/a-crash-is-kept-and-told.txt) | A crash of the whole system is told at the next login, in both modes |
| [`a-pc-that-goes-off-without-a-word`](vm/a-pc-that-goes-off-without-a-word.txt) | A PC that was switched off with its button gets a report and no notice |
| [`another-person-at-the-screen`](vm/another-person-at-the-screen.txt) | A second person logs in and out while the first one's program goes on. Nothing of either fails |
| [`an-ordinary-restart-right-after-the-first-update`](vm/an-ordinary-restart-right-after-the-first-update.txt) | Five rounds, each with a waiting update that is installed by the restart, and one more restart after it. The update runs each time, a file from before is still there, and the journal of each shutdown is whole. The restarts with the update took 8 seconds each, the others 3. The old version was not timed in the same run |

All eight passed on 2026-12-25 with commit dab26b33, which has the dashboard's look and name and the last eight finds. The first seven had run once before, with commit 7c44007a. Then one check each of the first two was counted as failed, because the lab looked for the orange edge of an urgent message in KDE's color, and the new look has another one (240, 179, 92). The lab knows it now.

The notices together with the parts of the look that came into `dev` after that commit (#380, #386, #393, #396, #398, #399) ran on 2026-12-29 with the candidate of version 0.9.0 and passed ([record](../look-on-a-test-pc/README.md#the-first-candidate-of-version-090-e-458-virtual), VIRTUAL).
