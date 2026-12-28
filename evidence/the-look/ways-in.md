# Signing in, the lock and restarting: what was seen where (E-1020, 2026-12-24 and 2026-12-25)

What the pages are and how they are built: [packaging/look](../../packaging/look/README.md). Why, and what they leave out: [D-510 to D-512](../../docs/decisions.md#d-510).

**In short:** with the right password people get in, on a real start in a VM (VIRTUAL): after wrong passwords, with ten accounts, with a German keyboard, without a password, and after our files were gone, the programs had crashed, or
the password check did not answer. The desktop was locked and opened 20 times of 20 with the first password. With two screens the desktop often ended right after the password, with KDE's page as with ours: a fault of KDE's sign-in service, found and repaired here ([below](#a-desktop-that-ends-at-once-ki-638)). TGOS's lock comes up as quickly as KDE's own. No real PC has shown these pages yet, and nobody independent has looked at their security.

## How it was tried

| Where | What runs | Level |
|---|---|---|
| Unit tests, `tests/test_look_signin.py` | the logic of the pages (run in node, with a made-up password check that answers in every order), the scripts and units, every text and its contrast, and whether the build stops on a base that no longer fits | UNIT |
| The build of the image, `packaging/look/check.py pages` | KDE's three real programs load the pages from the finished image, and load KDE's own when ours are gone. A page that does not come stops the build | UNIT |
| A container | KDE's real sign-in, lock and restart programs of the pinned base (Plasma 6.8.4) in a KWin with virtual screens, drawn by the processor: keys, clicks, pictures, a screen reader's events. No systemd, no logind, no accounts service | UNIT |
| The lab cases `the-sign-in-and-the-lock`, `a-sign-in-or-a-lock-that-fails`, `the-sign-in-with-two-screens` and `the-sign-in-with-two-graphics-cards` (`lab/edge-cases.py`) | a VM on one of GitHub's machines with the newest developer build and this branch's files over it: a real start, real accounts, PAM, SELinux, automated input | VIRTUAL |

## The page that is built into the lock can't open a PC (KI-630)

`kscreenlocker` has a page of its own for the case that the desktop's lock page can't be loaded. With the right password it stayed shut in 3 of 3 runs in the container; KDE's ordinary page opened in 3 of 3, with the same program and password.
The built-in page answers inside the signal that asks for the password, and `PamAuthenticator` takes an answer only after it. So a broken lock page would lock a person out. That is why our lock page is a frame that needs nothing but Qt,
and gives way to KDE's ordinary page. The report for KDE is a [draft](../../docs/upstream/kscreenlocker-lost-answer.md).

## The runs in the VM

| Run | State | Case | What it found |
|---|---|---|---|
| [1](https://github.com/mattgrass2001-bit/tgos/actions/runs/51683774686) | `5b76a203` | `the-sign-in-and-the-lock` | 28 of 29 checks passed. The desktop was locked and opened with the first password 20 times of 20. A password that only a German keyboard types, an account without a password, a white picture, two screens and a restart worked, and SELinux refused nothing. The failed check: three wrong passwords were asked about four times. It was the case's own mistake: it wanted to put the keys on the screen away and pressed their Enter. The pages for German and Arabic came in English (run 2). |
| 1 | `5b76a203` | `a-sign-in-or-a-lock-that-fails` | 18 of 19 checks passed. The right password opened the PC after every fault: our files gone, the lock's program crashed, the sign-in program crashed once and five times, its KWin crashed, a password check that never answers. The failed check: KDE's own page came at the sign-in, but did not say so in the journal. It does now. |
| [2](https://github.com/mattgrass2001-bit/tgos/actions/runs/51703003782) | `41784ecc` | `the-sign-in-and-the-lock` | 25 of 28 checks passed. The failed ones: the fourth password again, and this time the times in the journal showed where it came from; and German and Arabic. Plasma writes the language of its first start into the settings of the sign-in screen's account and keeps it ([KI-632](../../docs/known-issues.md#defects-in-tgos)). The case removes that now, so that the page starts as after an installation in the language. |
| 2 | `41784ecc` | `a-sign-in-or-a-lock-that-fails` | All 21 checks passed. TGOS's lock stood after 338 ms and KDE's own after 389 ms (the middle of five each). How smoothly the page wakes was measured twice for the same page by mistake, so that number counts for nothing. |
| [3](https://github.com/mattgrass2001-bit/tgos/actions/runs/51708328634) | `d45bafe0` | both | Did not begin. The case laid the look's files over a developer build that has them already, and that is refused. Since then the whole image is built from the branch. |
| [4](https://github.com/mattgrass2001-bit/tgos/actions/runs/51710605724) | `2eb917ed` | `the-sign-in-and-the-lock` | 28 checks passed, three wrong passwords, German and Arabic among them. One failed, and with it the last one: after a cold start with two screens of different size the password was typed about eight seconds after the page stood, and no desktop came. Three minutes later the page stood there as new. The record doesn't say whether the keys or the desktop were lost. |
| 4 | `2eb917ed` | `a-sign-in-or-a-lock-that-fails` | All 21 checks passed. TGOS's lock stood after 481 ms and KDE's own after 393 ms. When it wakes the longest wait for a picture was 184 ms; KDE's own waited 33 and 77 ms. The limit is 200 ms. |
| [5](https://github.com/mattgrass2001-bit/tgos/actions/runs/51719149212) | `83018f34` | `the-sign-in-and-the-lock` | 27 of 28 checks passed. From here on the state has the new windows' style, the notices and the on-screen keyboard of the look in it. The failed check was the case's own: the key that puts the on-screen keyboard away stands at another place now. |
| 5 | `83018f34` | `a-sign-in-or-a-lock-that-fails` | 17 of 21 checks passed. While the time of KDE's own lock page was measured, with our files gone, that page kept ten dots in its field and did not open; the other three failures followed from it. Run 6 showed why. |
| [6](https://github.com/mattgrass2001-bit/tgos/actions/runs/51725351219) | `8f9fb845` | `the-sign-in-and-the-lock` | All 28 checks passed. The desktop was locked and opened with the first password 20 times of 20. |
| 6 | `8f9fb845` | `a-sign-in-or-a-lock-that-fails` | The same four failures, now with the journal: KDE's own lock page loses a password that is typed while it wakes ([KI-637](../../docs/known-issues.md#defects-in-tgos)). TGOS's page waits for the password check and was opened by the same quick typing each time. The case wakes KDE's page first since then. |
| [7](https://github.com/mattgrass2001-bit/tgos/actions/runs/51729480022) | `20e58a8b` | `a-sign-in-or-a-lock-that-fails` | 20 of 21 checks passed, everything about getting in among them. TGOS's lock stood after 274 ms and KDE's own after 394 ms. The failed check: the longest wait for a picture was 202 ms, and the limit is 200. The measurement had counted the text cursor, which blinks half a second after the key. In a container (UNIT) the page draws 14 pictures in 241 ms with at most 45 ms between two, and nothing after that when the cursor does not blink. So the 184 ms of run 4 were the cursor as well. |
| [9](https://github.com/mattgrass2001-bit/tgos/actions/runs/51734907128) | `fcb6887b`, before the repair of KI-638 | `the-sign-in-and-the-lock` | All 28 checks passed. The lock opened with the first password 20 times of 20. |
| 9 | `fcb6887b` | `a-sign-in-or-a-lock-that-fails` | All 21 checks passed. TGOS's lock stood after 307 ms and KDE's own after 507 ms. When a key wakes it, the page draws 16 pictures and the longest wait for one is 25 ms; KDE's own 31 and 57 ms. |
| [10](https://github.com/mattgrass2001-bit/tgos/actions/runs/51735656318) | `9865b9cc`, with the repair | `a-sign-in-or-a-lock-that-fails` | 22 of 23 checks passed: the 21 of run 9, and two new ones that tried nothing. They should end a desktop on purpose, but the PC of the lab has no `~/.bash_profile`, and the case put its line into an empty file with a command that needs a first line. So one passed and the other failed for no reason of the system's. The line leaves a mark since then, and both checks need it. |
| [11](https://github.com/mattgrass2001-bit/tgos/actions/runs/51740167844) | `02a0d3ec`, with the repair | `the-sign-in-and-the-lock` | All 28 checks passed. The lock opened with the first password 20 times of 20. |
| [12](https://github.com/mattgrass2001-bit/tgos/actions/runs/51740808667) | `6c088f0d`, with the repair | `a-sign-in-or-a-lock-that-fails` | All 23 checks passed. Signal 63 was sent to the session's script on purpose, and the desktop came. A desktop was ended at once on purpose, the sign-in screen came back, and the password opened the desktop. TGOS's lock stood after 285 ms and KDE's own after 480 ms; 17 pictures when it wakes, the longest wait 26 ms, KDE's own 34 and 67 ms. |

## A desktop that ends at once (KI-638)

After a cold start with two screens the right password often opened no desktop. The case starts the PC twelve times, four of them with KDE's own page to compare, and types the password six seconds after the page stands.

| Run | Screens | First password opens the desktop, TGOS's page | the same, KDE's page |
|---|---|---|---|
| [5](https://github.com/mattgrass2001-bit/tgos/actions/runs/51719149212) | two graphics cards with a screen each | 3 of 8 | not tried |
| [6](https://github.com/mattgrass2001-bit/tgos/actions/runs/51725351219) | two graphics cards with a screen each | 6 of 8 | 1 of 4 |
| [6b](https://github.com/mattgrass2001-bit/tgos/actions/runs/51725705073) | one graphics card with two screens | 5 of 8 | 3 of 4 |
| [another run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51725675203), developer build `e6ac8ea9`, without these pages | two screens | none there | 15 of 16 |
| [9](https://github.com/mattgrass2001-bit/tgos/actions/runs/51734907128), before the repair | two graphics cards with a screen each | 7 of 8 | 2 of 4 |
| 9, before the repair | one graphics card with two screens | 5 of 8 | 4 of 4 |
| [10](https://github.com/mattgrass2001-bit/tgos/actions/runs/51735656318), `9865b9cc`, repaired | one graphics card with two screens | 8 of 8 | 4 of 4 |
| [11](https://github.com/mattgrass2001-bit/tgos/actions/runs/51740167844), `02a0d3ec`, repaired | two graphics cards with a screen each | 8 of 8 | 4 of 4 |

The developer build's run has the journal (05:10:56 UTC): the session opens, `startplasma-wayland` starts, and 0.24 seconds after the opening the session is closed with "plasmalogin-helper exited with 63". No program crashed, and the desktop's KWin never began.
Run 9 has the same words for each of its six lost starts. In one of them the signal ended the new sign-in screen in the same way, a seventh of a second after the desktop.

63 is a signal. KDE's service (`src/common/VirtualTerminal.cpp`) has the kernel report with SIGRTMAX-1 that the console has changed over to the new desktop, waits for the change, and then becomes the session's script. The kernel can say that the
console is there while it is still changing over, and it sends the signal at the end. We read that and did not measure it; it fits that two screens make it worse, because changing over takes longer with them. A signal that comes that late meets a script that
does not expect it, and ends it. In a container (UNIT) the base's script ends with 63 on that signal, and the repaired one goes on to the desktop.

Then the screen stayed black. The new sign-in screen comes at once, the KWin of the old one is still ending, and systemd refuses the start of `plasma-login-wayland.target`. KDE's program writes that down and waits forever.

There was a second way to the same black screen, and that one was ours: `tgos-sign-in-again.service` started the sign-in screen anew when the old one ended with an error in the five seconds in which KDE's service keeps it beside the new desktop, and the
service ended the desktop with it. It waits now while a desktop has the screen.

The repairs are in [D-513](../../docs/decisions.md#d-513). The case `a-sign-in-or-a-lock-that-fails` sends the signal on purpose, and ends a desktop at once on purpose.

## An account without a password (KI-639)

Two kinds of accounts have none: one whose password is empty in `/etc/passwd`, and the usual one, whose password was taken away and is empty in `/etc/shadow`. KDE's list of people knows only the first kind. So the second one got the empty field in run 11, and Return opened it without a word about it.
The page asks the accounts service now.

| Where | What was tried | What it showed |
|---|---|---|
| A container (UNIT) | KDE's sign-in program, with an accounts service that says that the account has no password | "Log In" stands there. Above it is a field, "Password (optional)", which has the keyboard, unless the account has said that it has no KDE wallet: then there is only the button, at the same place |
| the same | one that says nothing like that, and none at all | the field, as before. Without the service the page writes one line about it |
| the same | KDE's lock program with an account without a password, before the change | the lock was gone after the first key. The check for fingers had said that there is no reader, and KDE's program counts that as a question |
| the same, after the change | one key, then a press on the button; one key, then Return; one key and 14 seconds of rest, then Return twice | "Unlock" comes and the lock stays. The press opens it, Return opens it. After ten seconds the button goes out of sight; the next Return only wakes the page, and the one after it opens |
| the same | an account with a password | the field, and the password opens it |

In a VM (VIRTUAL), with images built from the state named here and the case `the-sign-in-and-the-lock`: an account whose password was taken away and one that never had one, each with a press on the button at the sign-in, a key and Return at the lock. Then the first one gets a password while
its button stands on the screen.

| Run | State | Result |
|---|---|---|
| [13](https://github.com/mattgrass2001-bit/tgos/actions/runs/51858521546) | `bb4f3e55` | The first account: "Log In" opens the desktop, the lock stays after a key, and Return on "Unlock" opens it. The next presses of the mouse went nowhere, so 4 of 31 checks failed. The fault was the lab's: a click at the place of the last one did not tell a sign-in screen that had started since where the pointer is. `lab/vm-display.py` moves the pointer first now (`tests/test_vm_display.py`) |
| the same | `bb4f3e55` | `a-sign-in-or-a-lock-that-fails`: all 23 checks passed |
| [14](https://github.com/mattgrass2001-bit/tgos/actions/runs/51862361856) | `e4b10516` | All 31 checks passed, for both accounts. When the button opened nothing, the field came, and the password opened the desktop. The pictures showed two wrong lines: "That password didn't work" though nobody had typed one, and "Or use your fingerprint" at the lock of a PC without a reader |
| [15](https://github.com/mattgrass2001-bit/tgos/actions/runs/51867045160) | `60267c8b`, without the two wrong lines | 30 of 31 checks passed: the lock opened with the first password 19 times of 20. In the other round the password was refused, and the second try opened it. The VM had stood still while the letters came: its journal is empty for 3.6 seconds, and the lab's `ssh`, which takes a tenth of a second otherwise, came through a second late, at the same moment as the password check. QEMU's keyboard holds about five keys for such a VM and drops the rest, so the page probably never got the whole password. The record of this run can't show that. The case counts the keys that the VM gets now, and repeats a round, three at most, in which some are missing |
| the same | `60267c8b` | `a-sign-in-or-a-lock-that-fails`: all 23 checks passed |
| [16](https://github.com/mattgrass2001-bit/tgos/actions/runs/51871082243) | `f829d3c6`, with the keys counted | All 31 checks passed. The lock opened with the first password 20 times of 20 |
| [17](https://github.com/mattgrass2001-bit/tgos/actions/runs/51872199049) | `ee1f49dd`, with the field beside the button | All 31 checks passed. The pictures showed the system's words "Authentication failure" for a button that opens nothing; it is KDE's "Login Failed" now, in English too |
| the same | `ee1f49dd` | `a-sign-in-or-a-lock-that-fails`: all 23 checks passed |
| [18](https://github.com/mattgrass2001-bit/tgos/actions/runs/51876603250) | `8cc367fd`, with the plain words | All 31 checks passed. The lock opened with the first password 20 times of 20 |

The case `an-empty-or-a-wrong-password` asks the other way around: an account with a password gets Return alone, a wrong password, root's password and its own password without the last letter, each at the sign-in and at the lock, on TGOS's pages and on KDE's. All 21 checks passed
([run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51871526660), `ac782a13`): none of them opens anything, and the right password does.

The case `the-wallet-and-the-sign-in` asks what becomes of the KDE wallet, which the password check of the sign-in opens with what was typed (`pam_kwallet5`). All 16 checks passed ([run](https://github.com/mattgrass2001-bit/tgos/actions/runs/51876368196), `ea0c98b8`); the service that holds the wallet was asked each time whether it is locked:

| Account | At the sign-in | The wallet afterward | What the next sign-in shows |
|---|---|---|---|
| with a password | the password, twice on TGOS's page and once on KDE's | open, all three times | the field |
| without one | something typed, and the same at the next sign-in | made with that, and open both times | the field "Password (optional)" and the button |
| the same | only the button | shut. A program that needs it brings KDE's question for the wallet's password | the same |
| without one, and without a wallet | only the button, twice | none | only the button |

So TGOS's page opens the wallet as KDE's does, and only whoever types nothing is asked later. The first run of this case ([17](https://github.com/mattgrass2001-bit/tgos/actions/runs/51872199049), `ee1f49dd`) failed in 10 of 16 checks by faults of the lab: it asked `kwalletd6`, which knows only the programs that opened the wallet through it, and it
pressed beside the button.

"Or use your fingerprint" came because the page ends all checks once the lock is open, and `kscreenlocker` takes a check for fingers without an answer for a reader after two seconds. The page asks for no finger now where one press opens.

## Two reviews

The first looked at use by keyboard, languages and screen readers (18 findings), and at the build and its tests (12 findings). The second asked whether everybody with the right password always gets in, at the sign-in and at the lock (5 findings).

The worst of the first: the restart menu had no mark when it was opened by keyboard, Escape left a half-typed password behind, a white picture made the words hard to read, and the build did not notice when KDE renamed a role or a signal that the pages use.
They are repaired, and each repair has a test. Two things are in the shared module and belong to the look as a whole.

The second review found two ways to be locked out, both by a run (UNIT). They are repaired, tried again with the same steps, and have tests that fail on the older state:

| What happened | Before | After the repair |
|---|---|---|
| Somebody hammers on the keys of a locked PC: "a" and Enter over and over for 80 seconds, then the right password | 1 of 2 runs stayed locked for good. `kscreenlocker` had switched its password check off after five refusals less than two seconds apart. KDE's own page opened in 2 of 2 | opened in 2 of 2, and in 2 of 2 runs of the reviewer's |
| The sign-in program crashes four times within a minute | black for good: systemd refused the next start | a new screen after each of 6 crashes in a row, about 3.5 seconds later |
| KWin can't start for the first 14 seconds | black for good on a quick PC, for the same reason | a new screen as soon as KWin works |

The other three: the reason why an account can't sign in was overwritten by "That password didn't work"; a typed name changed the keyboard layout in the middle of the word when it began with another account's name; and a password could be lost when the
pointer went to another monitor right after Enter. Not found: a sign-in or lock page that waits for good after a wrong password, a check that never answers, a monitor that goes and comes back, or fast typing into a page at rest (18 of 18 opened).

## What is not shown

- **A real PC.** The sign-in page opened the desktop in the four starts of the development PC that were read (PHYSICAL, [E-850 and E-853](../developer-builds/README.md)). No physical PC has shown the lock and power pages. How smooth the pages are on a graphics card, how they look on a real monitor that was asleep, and a fingerprint reader or smart card are open.
- **The security of these pages has no independent review**, neither at the sign-in nor at the lock. The password check itself is KDE's and PAM's, and KWin holds the lock; both are unchanged. Only the pages that take the password and hand it on are new.
  They were taken into the developer branch knowing this on 2026-12-25. The finished 0.9 waits for such a review ([roadmap](../../docs/roadmap.md#what-version-09-needs-and-what-is-left-for-10)).
- **The few milliseconds before the script's first line.** A signal 63 that comes right then still ends the desktop. The sign-in screen comes back after it, and the password has to be typed again.
- Accounts from a network directory were only read about, not tried.
