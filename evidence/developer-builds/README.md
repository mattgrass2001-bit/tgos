# Developer builds, looked at before the development PC gets them

A developer build is a pre-release of the next version ([D-425](../../docs/decisions.md#d-425)). The first one with a new number goes the whole way in lab VMs with `lab/github-dev-test.sh`, against GitHub's real registry and with the real keys: from the last tested version to the build, a start that
passes its checks, and back. That is not a release test. Level: **VIRTUAL**.

Each build has a file named after its commit, and a second one, with the package's name, for a PC on which a package was added. The last line of a file is its result.

| Build | From | Without added packages | With one |
|---|---|---|---|
| `dev-gae80e48`, the first with the number 0.9.0 (digest `sha256:83df3a891873...`) | 0.1.10 | [PASS, 23 checks](dev-gae80e48.txt) | [PASS, 47 checks](dev-gae80e48-cowsay.txt), in the third run |
| `dev-ge6ac8ea`, the first with the whole look but the startup screens and the sign-in and lock screens (digest `sha256:55e3377ff165...`) | 0.1.10 | | [PASS, 47 checks](dev-ge6ac8ea-cowsay.txt), held by its digest |
| `dev-g6058851`, with the startup and disk password screens (digest `sha256:92ebc27da6ed...`) | `dev-ge6ac8ea`, and back to 0.1.10 | | [PASS, 53 checks](dev-g6058851-cowsay-after-ge6ac8ea.txt), loaded from the running `dev-ge6ac8ea` |
| `dev-gf4896dd`, with the sign-in, lock and power screens and the repair of KI-638 (digest `sha256:426340b3040b...`) | `dev-ge6ac8ea`, and back to 0.1.10 | | [PASS, 53 checks](dev-gf4896dd-cowsay-after-ge6ac8ea.txt), loaded from the running `dev-ge6ac8ea`; [again](dev-gf4896dd-cowsay-after-ge6ac8ea-2.txt) with the load program as it is since E-849 |
| `dev-ge99f33e`, with the repair of the bar (KI-479), the button for an account without a password, and updates that wait in an older version (KI-490) (digest `sha256:d768a0bcff82...`) | `dev-gf4896dd`, and back to 0.1.10 | | [PASS, 53 checks](dev-ge99f33e-cowsay-after-gf4896dd.txt), loaded from the running `dev-gf4896dd` |
| `dev-g598eb3a`, the first with the console mode that was looked at to the end (digest `sha256:d528b95076ef...`) | `dev-ge99f33e` | [PASS, 28 checks](dev-g598eb3a-after-ge99f33e.txt) | |
| `dev-g6a26392`, with the console mode's repairs, the right-click menus and the second reading of the look (digest `sha256:a8c727b13455...`) | `dev-g598eb3a` | [PASS, 30 checks](dev-g6a26392-after-g598eb3a.txt) | [PASS, 30 checks](dev-g6a26392-cowsay-after-g598eb3a.txt) |
| `dev-g9a53e15`, the candidate for 0.9.0: the console mode in the desktop's place, and the first build signed with the new update keys (digest `sha256:22be61f6c772...`) | `dev-g598eb3a` | [PASS, 30 checks](dev-g9a53e15-after-g598eb3a.txt) | [PASS, 30 checks](dev-g9a53e15-cowsay-after-g598eb3a.txt) |
| `dev-g07d02b7`, with the finished console mode, "Format…" and "End Task" (digest `sha256:689ab80aec8a...`) | `dev-g9a53e15` | [PASS, 31 checks](dev-g07d02b7-after-g9a53e15.txt) | [PASS, 31 checks](dev-g07d02b7-cowsay-after-g9a53e15.txt) |
| `dev-gc090059`, with the third round of the console mode, "End Task" with a password and the repair of KI-757 (digest `sha256:dd6150bbdbde...`) | `dev-g00708f6` | | [PASS, 31 checks](dev-gc090059-cowsay-after-g00708f6.txt) |
| `dev-g0170cc4`, the same with the HDR repair: Bazzite testing-45.20261229, kernel 7.3.9-ogc2.1 and KWin's own library with seven patches (digest `sha256:cbb47f3b3106...`) | `dev-g00708f6` | | [PASS, 31 checks](dev-g0170cc4-cowsay-after-g00708f6.txt) |
| `dev-g42bcebb`, the same with no arrow over games in the console mode and its notices as cards (digest `sha256:ceb3a33cd5bf...`) | `dev-gc090059` | | [PASS, 31 checks](dev-g42bcebb-cowsay-after-gc090059.txt) |

The last seven were looked at in a shorter way (`next-0.1.10` in `lab/edge-cases-1.0/pc.sh`): the PC goes from 0.1.10 to the build that runs on the development PC, and from there to the new one, held to its digest, with both older ones in the boot menu. Then somebody signs in once, and every part is
opened and photographed: the bar, the start menu, Files, the window for opening a file, Settings, System Updater, the console mode and the way out of it, and the lock screen three times. The way back was not run with them.

What the long run with a package shows, step by step: a copy of 0.1.10 waits for the restart, as on the development PC. The load program is stopped 10 seconds after rpm-ostree began to load, and takes the build back. Then it loads the build with the package
and the two new kernel parameters; the build starts, passes the check of the start, and has every protected parameter. 0.1.10, chosen in the boot menu, runs, and `ujust tgos-updates hold` makes it the next start. The build is loaded and started once more, and
`load-dev-build.py --back` brings 0.1.10 back. The package is there in every start.

The two runs before it ended in FAIL, and neither because of the build:

- [Run 1](dev-gae80e48-cowsay-run-1.txt): the load program stopped with "it is not locked" and took a good build back. rpm-ostree 2026.3 does not name the lock that its own `--lock-finalization` sets; ostree does. A review had found this in the sources of both while the run was going on. The unit
  tests had not, because their played PC named the lock as well. The program asks ostree since then, and so does the played PC.
- [Run 2](dev-gae80e48-cowsay-run-2.txt): a mirror of Fedora sent package lists that did not fit together, so the package was never added. The rest of the run went as it should, without a package. The test now tries that step up to five times and ends there if it fails.

On the development PC the same program loaded `dev-gae80e48` on 2026-12-24, 21:18:05 to 21:20:29 UTC (PHYSICAL; its output stays private, because it can name what is on that PC). The next start has the added packages and kernel parameters of before and the
two new ones; 0.1.10 runs on, unchanged and pinned. At 21:53:12 UTC `load-dev-build.py --back` took the build off again, before any restart, because that PC gets 0.9 only when its new look and its console mode are complete. It took 5 seconds. Afterward 0.1.10 is the next start, with the added
packages and the 25 kernel parameters of before; no entry and no line of the boot menu names the build, and the daily update follows `tgos:0.1.10`. A switch to `tgos:stable` that had waited for the restart before the load is gone: the load replaces what is loaded, and `--back` does not bring
that again, but names the command for it.

## Does the desktop open after the sign-in? (E-847, E-852)

Before a build with the new look goes to the development PC, exactly that build has to sign in to a desktop on GitHub's machines (VIRTUAL, on 2026-12-25 and, for `dev-ge99f33e`, on 2026-12-26). The cases are in `lab/edge-cases.py`. In the cold starts the password is typed as soon as the login screen is there, and the desktop has to stay
for 40 seconds.

| What | `dev-ge6ac8ea` | `dev-g6058851` | `dev-gf4896dd` | `dev-ge99f33e` |
|---|---|---|---|---|
| `the-look-on-the-desktop`: three sign-ins and the desktop with all its parts | [38 of 38 checks](sign-in/e6ac8ea-desktop.txt) | [38 of 38 checks](sign-in/6058851-desktop.txt) | [38 of 38 checks](sign-in/f4896dd-desktop.txt) | [38 of 38 checks](sign-in/e99f33e-desktop.txt) |
| `a-password-typed-at-once`: one graphics card, one monitor | [4 of 4 starts](sign-in/e6ac8ea-typed-at-once.txt) | not run | not run | not run |
| `...-with-two-graphics-cards`: two cards and one monitor, on the first card in every other start | 16 of 16 starts ([1](sign-in/e6ac8ea-two-cards-1.txt), [2](sign-in/e6ac8ea-two-cards-2.txt)) | [8 of 8 starts](sign-in/6058851-two-cards.txt) | [8 of 8 starts](sign-in/f4896dd-two-cards.txt) | [8 of 8 starts](sign-in/e99f33e-two-cards.txt) |
| `...-with-two-monitors`: one card and two monitors | **15 of 16 starts** ([1](sign-in/e6ac8ea-two-monitors-1.txt), [2](sign-in/e6ac8ea-two-monitors-2.txt)) | not run | [8 of 8 starts](sign-in/f4896dd-two-monitors.txt) | [8 of 8 starts](sign-in/e99f33e-two-monitors.txt) |
| `the-picture-of-the-start`: the start, the disk's password and `tgos status` after both | not run | [30 of 30 checks](sign-in/6058851-start.txt) | not run | not run |
| `the-sign-in-and-the-lock`: the sign-in, lock and power screens, with wrong passwords, other keyboards and languages, and monitors that change | | | [28 of 28 checks](sign-in/f4896dd-sign-in-and-lock.txt) | [31 of 31 checks](sign-in/e99f33e-sign-in-and-lock.txt), with accounts that have no password |

**The start that failed:** the password was accepted, the desktop ended a tenth of a second later ("plasmalogin-helper exited with 63"), and the next login screen was refused because the old one was still ending. The screen stayed black until the PC was switched off. The first two builds do not have the repair ([KI-638](../../docs/known-issues.md)); `dev-gf4896dd` has it, and its 16 cold starts all opened the desktop, as did the 16 of `dev-ge99f33e`. At 1 failure in 16 before, 8 good starts with two monitors alone would not show that; the test of the repair does ([24 of 24](../the-look/ways-in.md#a-desktop-that-ends-at-once-ki-638)).
No password was lost in these 76 cold starts: each was taken at the first try.

**On the development PC (PHYSICAL):** the same program loaded `dev-ge6ac8ea` on 2026-12-25, 05:17:15 to 05:19:53 UTC, before the runs with two monitors and two graphics cards had ended. The PC started it at 05:22 UTC. Read five minutes later: the build runs and follows its digest, with the added packages
and all 27 kernel parameters; `tgos status` ends with 0 and says that the platform requirements of EAC Linux v2 are met (25 checks passed, none failed); greenboot's check succeeded; no system service failed and no program crashed. 0.1.10 is pinned in the boot menu, and 0.1.9, which was
not pinned, is gone from it. Two faults were seen: the user's `plasma-startupsound.service` failed, because the look turns that sound off (repaired in `dev-g6058851`), and the journal had 597 warnings or worse in the first five minutes, against 312 in a similar time with 0.1.10.
Three hours after the start nothing had crashed, and no service of the system had failed. The start took 45.4 s, 25.2 of them the firmware's and the boot loader's, against 42.8 and 21.4 with 0.1.10; that is one start each. In the first ten minutes the journal had 839 warnings or worse, 81 of them errors,
against 531 and 197 with 0.1.10. Different programs were open in the two starts; System Settings wrote the most (322). Its TPM gave the new proof of its key ([E-848](../tpm-reference-code/README.md#on-a-real-chip-e-848)). The output stays private, because it can name what is on that PC.

The program as it is since E-849 loaded `dev-gf4896dd` from the running `dev-ge6ac8ea` on 2026-12-25, 21:31:42 to 21:33:28 UTC, and the PC started it on 2026-12-26 at 00:26 UTC (E-850). It follows its digest, with the added packages and the 27 kernel parameters of before; `dev-ge6ac8ea` and the pinned 0.1.10 are
in the boot menu. TGOS's sign-in page came and opened the desktop, once. `tgos status` ends with 0, 25 checks passed and none that counts failed; greenboot's check succeeded; no service of the system or of the user failed, the startup sound's included, and nothing crashed. The start took 40.8 s. The first ten minutes had 471 warnings or
worse, 78 of them errors, and about 300 of the 471 came from the commands of this check.

Two hours and 45 minutes after that start the bar crashed there and came back, and once more on 2026-12-27 ([KI-479](../the-look/player-crash.md)). `dev-ge99f33e` has the repair. **An older version that is picked in the boot menu** changes nothing for the next start in that build either: with three lines, an added package and changed settings,
[34 of 34 checks](dev-ge99f33e-third-line.txt) passed (E-852, KI-490).

The same program loaded `dev-ge99f33e` from the running `dev-gf4896dd` on 2026-12-27, 15:09:17 to 15:10:55 UTC, with the added packages and the 27 kernel parameters of before (E-853). The PC has started it three times since, first at 19:10 UTC, and was read on 2026-12-28 at 23:05 UTC. In every start
TGOS's sign-in page came and opened the desktop at the first try, greenboot's check succeeded, and both ended starts were shut down in order. `tgos status` ends with 0, 25 checks passed and none that counts failed; no unit is in a failed state; no program crashed; the kernel's log has no fault, memory shortage
or read error. A media player came back six times after one had left, without a crash. The last start took 43.2 s; the first ten minutes of the three had 201 to 240 warnings or worse, 108 of them errors each time. Games ran and the PC slept and woke in these starts. Three helpers of KDE and Fedora end with an error in every start, as they did with 0.1.9 and 0.1.10: `thermald`, the login screen's `kactivitymanagerd`, and a program that waits a minute for a splash screen that has already closed.
**Two faults are reported there, not recorded:** games stutter, and a tiled window that is dragged leaves trails. The logs show no cause for either.

`dev-g598eb3a` was loaded there from the running `dev-ge99f33e` on 2026-12-29, 02:14:38 to 02:16:55 UTC, and the PC started it at 02:21 UTC (E-854). Read eight minutes later: it is held to its digest, with the added packages and all 30 kernel parameters; `tgos status` ends with 0, 25 checks passed and none that counts failed;
no unit is in a failed state, nothing crashed, and Plasma and KWin did not restart. The start took 44.8 s, against 43.2 and 44.4 in the two before it. The console mode was opened three times with a controller over Bluetooth and ended without an error. Two faults were seen in it: the pointer stayed on the screen, and
the buttons of the question before the desktop were not centered. Both are repaired in `dev-g6a26392`, which that PC never got.

The candidate, `dev-g9a53e15`, was loaded from the running `dev-g598eb3a` on 2026-12-29, 06:50:34 to 06:52:23 UTC, for the next restart (E-1158). The version that runs trusts the old developer key only, and took the build: it is [signed with the old and the new one](../update-keys/README.md#the-first-developer-build-with-the-new-keys-e-709).
Read back: held to its digest, the added packages and all 30 kernel parameters are the same, `dev-g598eb3a` and the pinned 0.1.10 stay in the boot menu.

The PC started it at 14:24 UTC (E-1159), once, and was read within the next eleven minutes, without a game. It is held to its digest, with the added packages and all 30 kernel parameters. `tgos status` ends with 0, 25 checks passed and none that counts failed; greenboot's check succeeded; TGOS's sign-in page
came and opened the desktop at the first try; no unit is in a failed state, nothing crashed, and Plasma and KWin did not restart by themselves. The start took 41.5 s (firmware 11.9, boot loader 10.6, kernel 3.5, initrd 5.0, the rest 10.4), against 44.8 s for the first start of `dev-g598eb3a`. The longest wait
is `NetworkManager-wait-online` with 4.3 s, which greenboot's check waits for. The first ten minutes had 214 warnings or worse, 82 of them errors, against 921 and 107. The script against the stutter with HDR is loaded without an error, and no game has run with it. Xwayland is 24.1.15.

The console mode was opened once: about 1.3 s until it stood there and the desktop had ended, and back again without an error of its own. **Three faults were seen in it there:** its text is not sharp on this screen (3840x2160 at 175%, with HDR); a window that was open on the desktop before leaves the home screen visible
where the bar would be; and the switcher goes to the home screen first, in place of lying over the program. On the way back Plasma wrote that it could not register its notifications for sandboxed programs, which no start before had. So this build does not become 0.9.0, and a second candidate follows.

`dev-g07d02b7` was loaded there from the running `dev-g9a53e15` on 2026-12-29, 19:37:20 to 19:39:08 UTC, and the PC started it at 20:03 UTC (E-1161), once. Read in the ten minutes after that, without a game: it is held to its digest, with the added packages, the changed file and all 30 kernel parameters; `dev-g9a53e15` and the pinned
0.1.10 are in the boot menu. `tgos status` ends with 0, 25 checks passed and none that counts failed; greenboot's check succeeded; TGOS's sign-in page came and opened the desktop at the first try; no unit is in a failed state, nothing crashed, and Plasma and KWin did not restart by themselves. The start took 43.7 s against 41.5 s;
`NetworkManager-wait-online` took 6.2 s of it, 1.9 s more than before. The first ten minutes had 186 warnings or worse, 80 of them errors, against 214 and 82.

The console mode was opened twice in that time: once by its entry in the start menu, and **once by holding the center button of a real controller for five seconds**. It stood there after 1.4 s and 0.9 s, the desktop was back after 1.2 s and 0.9 s, and neither way wrote an error. The line about notifications for sandboxed programs
did not come again. The service that waits for the button used 45 ms of processor time and 10.5 MB in ten minutes. Until 20:29 UTC it was opened three more times with the button, for up to six minutes: 0.9 s each time, back after 0.9 to 1.0 s, without an error, and at most 319 MB of memory. The log does not say at which size the console mode draws. Reported, not recorded: its letters still looked enlarged there, and [the reason was found and repaired](../console-mode/README.md) after this build (E-1168).

One other service, which runs in a Flatpak sandbox, failed at its first try, and systemd started it again in the same second ([KI-757](../../docs/known-issues.md)).

Until its next restart at 00:20 UTC that start of `dev-g07d02b7` stayed healthy: no crash and no failed unit, and the console mode was opened eight times in all. The PC slept once while it was open, for 43 minutes, and it closed cleanly afterward.

`dev-g00708f6`, with the second round of the console mode, was loaded from the running `dev-g07d02b7` on 2026-12-29, 23:37:25 to 23:39:18 UTC, and the PC started it on 2026-12-30 at 00:20 UTC (E-1162), once. It had **no run in a VM before**: the change is small, touches nothing of the start, the sign-in, the disks, the updates or the
security, and was to be tried on a real PC first. The unit tests and both image builds with their checks had passed on the same code, and both signatures were checked before the load. Digest `sha256:86f12fb80170d952071987dcc65a78f9679cc4754e032796aa6019cd5ae42f3c`. Read in the 27 minutes after the start:
held to its digest, with the added packages, the changed file and all 30 kernel parameters; `tgos status` ends with 0, 25 checks passed and none that counts failed; greenboot's check succeeded; the desktop opened at the first try; no unit is in a failed state, nothing crashed, and Plasma and KWin did not restart by themselves. The start took 42.8 s.
The sandboxed service failed at its first try again and came back within 0.2 s, so it is no single case ([KI-757](../../docs/known-issues.md), repaired after this build).

The console mode opened twice with the center button held for three seconds, after 0.7 s and 0.3 s, and stayed open for eight and four and a half minutes with a real game running. Both ends were clean, and take 2.2 and 2.5 s now with the slower ring. Four shorter presses on the desktop opened nothing. Steam's logs name no press of the center button
while the console mode was open. **One fault:** Steam's Big Picture was opened from the console mode, and after the return to the desktop with the game running Steam stayed in it for four minutes, in which its large overlay came over the game. Whether the game kept the full screen under the menu, and how the letters look, is in no log.

**Not shown:** a build that does not start, the NVIDIA edition, and on the development PC: the lock screen of the candidate, how smooth games run, and a way back from a build that runs.

## The build with the finished console mode, `dev-g07d02b7` (E-1160)

The changes of this build had no run on a whole image of their own before, so images of its branch were built and tried in VMs before they went into `dev`, and the build itself after that (VIRTUAL, 2026-12-29):

| Case | On | Result |
|---|---|---|
| `the-menus-of-a-right-click`, with "End Task" above "Close" | a whole image of the branch, [run 52562926020](https://github.com/mattgrass2001-bit/tgos/actions/runs/52562926020) | 19 of 19 checks |
| `drives-that-come-and-go`, `a-drive-is-formatted` | the same | 28 of 28, 19 of 19 |
| `the-look-on-the-desktop` | the same | 38 of 38 |
| `the-console-mode-over-other-programs`, `the-center-button-opens-the-console-mode` | a later one, with the finished console mode, [run 52578082445](https://github.com/mattgrass2001-bit/tgos/actions/runs/52578082445) | 19 of 19, 36 of 36 |
| `the-console-mode-in-the-desktops-place` | the same | 36 of 38. A program beside the made-up game wrote the same line into the log, and the case took it for the game's. Repaired: [38 of 38](../console-mode/vm/place-6.txt), with console mode's files on the build before |
| `the-console-mode-with-a-controller` | the same, [run 52578086351](https://github.com/mattgrass2001-bit/tgos/actions/runs/52578086351) | 77 of 78. The case asked five seconds after "Desktop" whether console mode was gone. Repaired: [78 of 78](../console-mode/vm/controller-7.txt), in the same way |
| `a-first-look-at-a-build`, twice, as an update from `dev-g9a53e15` | `dev-g07d02b7` itself | 31 of 31 each, see the table above. The pictures were looked at |
| `the-look-answers-at-once`, twice, at 1920x1080 | `dev-g07d02b7` itself, [run 52595557162](https://github.com/mattgrass2001-bit/tgos/actions/runs/52595557162) and [run 52595536343](https://github.com/mattgrass2001-bit/tgos/actions/runs/52595536343) | 25 of 25 each ([first](dev-g07d02b7-speed-1.txt), [second](dev-g07d02b7-speed-2.txt)) |
| `the-menus-of-a-right-click` | `dev-g07d02b7` itself, the first of these runs | 19 of 19 |

**How fast the desktop answers depends on the machine that GitHub gives, and the case did not say so.** `the-look-answers-at-once` had asked for a screen of 1920x1080 and closed the connection at once, and in some runs the screen stayed at 1280x800, with less than half the points to draw. It keeps the connection now and fails on another size. At
1920x1080 `dev-g9a53e15` failed 7 of 25 checks on one machine ([run 52582832725](https://github.com/mattgrass2001-bit/tgos/actions/runs/52582832725)) and passed all 25 on another ([run 52590971446](https://github.com/mattgrass2001-bit/tgos/actions/runs/52590971446)). An image of the new branch failed 4 of 25, each a little over its limit ([run 52582855097](https://github.com/mattgrass2001-bit/tgos/actions/runs/52582855097)). In the first of these runs System Monitor was open at the end, and from the step "a letter in the search" on something moved beside the steps. It draws twice a second, which spoils them.

What opened it is not known. It did not open in the other two, nor in the two runs on `dev-g07d02b7`. The case writes now when each step ended and which programs started.

The same list showed a mistake of the steps: the bar has had Firefox in the first place since it has a browser at all, so "window: minimize" started Firefox and then measured its window, and "right click: an open program on the bar" was done on Firefox before it was open. Both use the window of Files now, and the build passed all 25 checks with these steps too ([run 52602424750](https://github.com/mattgrass2001-bit/tgos/actions/runs/52602424750), [output](dev-g07d02b7-speed-3.txt)). The two outputs above are from before this repair.

## The builds with "End Task" and with the HDR repair, `dev-gc090059` and `dev-g0170cc4` (E-1192)

Both were built on 2026-12-30 to be tried on the development PC first, with the runs in VMs beside that and not before it. What had to be right before a load: the unit tests, both image builds with their checks, and both signatures of both editions. All runs are VIRTUAL, on the published images themselves, installed or updated as a player does it.

| Case | On `dev-gc090059` | On `dev-g0170cc4` |
|---|---|---|
| An update from 0.1.10 to `dev-g00708f6` and from there to the build, with an added package, a sign-in and `a-first-look-at-a-build` | 31 of 31, [run 52660347875](https://github.com/mattgrass2001-bit/tgos/actions/runs/52660347875) | 31 of 31, [run 52664801223](https://github.com/mattgrass2001-bit/tgos/actions/runs/52664801223) |
| `the-menus-of-a-right-click`, with "End Task" and its password | 22 of 22, [run 52663554501](https://github.com/mattgrass2001-bit/tgos/actions/runs/52663554501) | not run |
| `the-console-mode-in-the-desktops-place`, `the-center-button-opens-the-console-mode` | 38 of 38, 36 of 36 ([E-1199](../console-mode/README.md#the-lab-on-dev-gc090059-e-1199), with the other four cases of the console mode) | 38 of 38, 36 of 36, [run 52674281341](https://github.com/mattgrass2001-bit/tgos/actions/runs/52674281341) |
| `the-sign-in-and-the-lock` | not run | 31 of 31, [run 52674259835](https://github.com/mattgrass2001-bit/tgos/actions/runs/52674259835) |
| `the-look-on-the-desktop`, `the-picture-of-the-start` | not run | 38 of 38, 30 of 30, [run 52674248735](https://github.com/mattgrass2001-bit/tgos/actions/runs/52674248735) |
| `the-look-answers-at-once`, `a-password-typed-at-once` | not run | 25 of 25, 9 of 9, [run 52674270614](https://github.com/mattgrass2001-bit/tgos/actions/runs/52674270614) |

The update to `dev-g0170cc4` changes the kernel from 7.3.9-ogc1.1 to 7.3.9-ogc2.1 and moves the PC from Bazzite's stable base to its testing one. The added package and all kernel parameters came along, both older versions stayed in the boot menu, and the first start passed its check.

The first image build with the HDR repair stopped in our own check of KWin, before anything was published: in GitHub's build container KWin writes a warning before its version, and the check compared both. It takes the line with the version alone since then ([run 52664740419](https://github.com/mattgrass2001-bit/tgos/actions/runs/52664740419), repaired in the next commit).

`dev-gc090059` was loaded on the development PC from the running `dev-g00708f6` on 2026-12-30, 03:05:28 to 03:07:17 UTC, for the next restart (PHYSICAL, the load alone).

**Not shown by these runs:** a picture in HDR, a real graphics card, or a real game. A VM has no HDR screen, so none of them says anything about the HDR repair itself; only a start of the changed KWin with an ordinary picture is seen here.

## The build after them, `dev-g42bcebb` (E-1193)

Built on 2026-12-30 from `dev-g0170cc4` and the console mode's next change ([D-630](../../docs/decisions.md#d-630), [D-631](../../docs/decisions.md#d-631)). Its runs were made before it was loaded anywhere. All are VIRTUAL, on the published image: 345 of 348 checks passed.

| Case | Result |
|---|---|
| An update from 0.1.10 to `dev-gc090059` and from there to the build, with an added package, a sign-in and `a-first-look-at-a-build` | 31 of 31, [run 52686406126](https://github.com/mattgrass2001-bit/tgos/actions/runs/52686406126) |
| `the-sign-in-and-the-lock`, `the-menus-of-a-right-click` | 31 of 31, 22 of 22, [run 52691380364](https://github.com/mattgrass2001-bit/tgos/actions/runs/52691380364) |
| `the-console-mode-over-other-programs`, `the-console-mode-answers-at-once` | 19 of 19, 16 of 16, [run 52691358701](https://github.com/mattgrass2001-bit/tgos/actions/runs/52691358701). Closing the menu takes 78 ms at worst until the first picture, against 106.6 ms on `dev-gc090059` |
| `the-console-mode-in-the-desktops-place`, `the-center-button-opens-the-console-mode` | 38 of 38, 36 of 36, [run 52691369539](https://github.com/mattgrass2001-bit/tgos/actions/runs/52691369539) |
| `the-console-mode-with-a-controller` | 79 of 80, [run 52691347637](https://github.com/mattgrass2001-bit/tgos/actions/runs/52691347637). The case moves the mouse in one leap, and the arrow comes only after three steps, as a hand makes them. `dev-gc090059` had shown it, because it counted one leap several times |
| `random-presses-in-the-console-mode` | 11 of 12, [run 52691561856](https://github.com/mattgrass2001-bit/tgos/actions/runs/52691561856). Once in 12,000 presses the list of stores opened over a game, because the menu had been opened while the list was being read; B closed it (KI-789) |
| `the-look-on-the-desktop` | 38 of 38, [run 52691391589](https://github.com/mattgrass2001-bit/tgos/actions/runs/52691391589) |
| `the-look-answers-at-once` | 24 of 25 in the same run: once in fifteen times the start menu waited 107 ms for its next picture. Again on another machine: 25 of 25, [run 52698156346](https://github.com/mattgrass2001-bit/tgos/actions/runs/52698156346) |

**Not shown:** the arrow and the notices with a real graphics card and a real game, and a picture in HDR.

## One build further, `dev-ga3fb22e`, and a sign-in that led back to the sign-in page (E-1194)

Built on 2026-12-30 from `dev-g42bcebb`. The image differs in one line of the console mode, the repair of KI-789. All runs are VIRTUAL, on the published images.

| Case | Result |
|---|---|
| An update from 0.1.10 to `dev-g42bcebb` and from there to the build, with an added package, a sign-in and `a-first-look-at-a-build` | 31 of 31, [run 52713781458](https://github.com/mattgrass2001-bit/tgos/actions/runs/52713781458), [log](dev-ga3fb22e-cowsay-after-g42bcebb.txt) |
| `the-console-mode-over-other-programs` | 19 of 19, [run 52713767486](https://github.com/mattgrass2001-bit/tgos/actions/runs/52713767486) |
| `random-presses-in-the-console-mode` | 11 of 12 in the same run. The case looked in the moment between the end of the menu and the game coming to the front, which is no fault of the console mode. The case waits for that now |
| `the-console-mode-with-a-controller` | 67 of 73, [run 52713753724](https://github.com/mattgrass2001-bit/tgos/actions/runs/52713753724): the sign-in below. Again on two other machines: 80 of 80 each, [run 52720993475](https://github.com/mattgrass2001-bit/tgos/actions/runs/52720993475), [run 52721007307](https://github.com/mattgrass2001-bit/tgos/actions/runs/52721007307) |

**The sign-in.** The last part of `the-console-mode-with-a-controller` starts the PC on a screen of 3840x2160 and signs in, with the console mode set to open. In the first run the password was taken and the session was opened, but 25 seconds later neither the console mode nor the desktop ran, and the picture showed the sign-in page again. All six failed checks follow from that. The two crashes in the last of them are the case's own programs, which found no screen when they were started after it.

The case kept no journal, so **what ended the session is not known** (KI-758). To see it again, a new case, `signing-in-on-a-large-screen`, starts the PC twelve times on such a screen and signs in, eight times into the console mode and four times into the desktop. It writes down the journal when a session is gone.

| Build | Starts on 3840x2160 | Went back to the sign-in page |
|---|---|---|
| `dev-ga3fb22e`, the new case on six machines ([run 52721190608](https://github.com/mattgrass2001-bit/tgos/actions/runs/52721190608), [run 52721206488](https://github.com/mattgrass2001-bit/tgos/actions/runs/52721206488), [run 52730348129](https://github.com/mattgrass2001-bit/tgos/actions/runs/52730348129), [run 52730364687](https://github.com/mattgrass2001-bit/tgos/actions/runs/52730364687), [run 52730379928](https://github.com/mattgrass2001-bit/tgos/actions/runs/52730379928), [run 52730395497](https://github.com/mattgrass2001-bit/tgos/actions/runs/52730395497)) | 72 | 0 |
| `dev-ga3fb22e`, `the-console-mode-with-a-controller` three times | 3 | 1 |
| `dev-gc090059`, the new case on one machine ([run 52721222791](https://github.com/mattgrass2001-bit/tgos/actions/runs/52721222791)) | 12 | 0 |

The [lines of these runs](dev-ga3fb22e-4k-sign-ins.txt) are kept. One of 87 is too few to say in which build it began: nothing in the one changed line has to do with signing in, and `dev-g42bcebb` can have it as well.

**Not shown:** the same on a real graphics card. In a VM the processor draws a picture of that size, and everything takes longer there.
