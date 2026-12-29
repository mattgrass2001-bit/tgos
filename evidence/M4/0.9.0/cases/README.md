# The pass on the first candidate of version 0.9.0 (E-458, E-459)

[Rule 2 of the list for 0.9](../../../../docs/release-criteria-0.9.md#when-testing-ends) asks for one pass of all lab cases on the version itself. It ran on 2026-12-29, on GitHub's machines with KVM and a virtual TPM (VIRTUAL).

**The version:** the developer build `dev-g9a53e15`, built from commit `9a53e158`: `tgos-dev@sha256:22be61f6c772882385e9845178af0b7cbf593ffe70b71f4ebfd6ac06692052a1` and `tgos-nvidia-dev@sha256:a98e1e3ab4942d68ea58c9c764a3d57052573db5c31af058db8e1bf5860f7f2f`.
Each output names the build that its PC ran. 0.9.0 itself will be a later build: what changed after this one runs again on it, with the release run ([rule 3](../../../../docs/release-criteria-0.9.md#when-testing-ends)).

**The result:** 241 results of cases, with 4,895 of 4,991 checks passed. In 205 every check passed, and 36 had a failed one. Each of those was read, with its log and its pictures, and the table says what it was. **None is a loss of data, a PC that
does not start or a security check that passes wrongly**, so none holds the release ([rule 4](../../../../docs/release-criteria-0.9.md#when-testing-ends)). Faults of TGOS or of what it is built on stand in [known-issues.md](../../../../docs/known-issues.md); faults of a case were repaired in `lab/edge-cases.py`,
and the case ran again.

Five cases of the pass have their records elsewhere, on the same build: [the console mode in the desktop's place, and with a controller](../../../console-mode/README.md) (E-890, E-1139), [a stick that is plugged in, and a press on a notice](../../../notice-clicks/README.md#on-a-whole-virtual-pc-e-1137) (E-1137), and
[X11 programs and Steam on the desktop](../../../fixes/xwayland/README.md#on-a-whole-virtual-pc-e-1121) (E-1121). The start of the build as an update from the build before it: [developer builds](../../../developer-builds/README.md) (E-1158).

## 200 restarts for the rare faults

| Restarts | Good |
|---|---|
| 100 ordinary ones in a row (`fifty-starts --rounds 100`) | 100 |
| 100 around an update, on five PCs: ten times an update is loaded and the PC restarts into it, and ten times it restarts right after that ([1](an-ordinary-restart-right-after-the-first-update.txt), [2](an-ordinary-restart-right-after-the-first-update-restarts-2.txt), [3](an-ordinary-restart-right-after-the-first-update-restarts-3.txt), [4](an-ordinary-restart-right-after-the-first-update-restarts-4.txt), [5](an-ordinary-restart-right-after-the-first-update-restarts-5.txt)) | 100 |

None in 200 means that a fault which comes in fewer than about 3 of 200 restarts can still be there (95 % confidence).

## What was seen once

### The sign-in page on a disk without a free byte

In the pass, the second of five starts with 0 bytes free ended with a sign-in page that crashed again and again ([output](the-login-screen-on-a-full-disk.txt)): `plasma-login-greeter` and KDE's service for activities, `kactivitymanagerd`, died of `SIGBUS` in the same second, and
again after each new start. That signal means that a program wrote to a file whose pages lie in its memory, and that btrfs had no room for one of them. TGOS prepares the files of this kind that it knows so that btrfs changes them in place ([KI-229](../../../../docs/known-issues.md)). This was another
one, and the log doesn't say which.

The same case then ran for 60 more starts with 0 bytes free on two machines, and the sign-in page opened in each ([first](the-login-screen-on-a-full-disk-full-disk-login-1.txt), [second](the-login-screen-on-a-full-disk-full-disk-login-2.txt)). 0.1.10 had 40 such starts, all good ([output](the-login-screen-on-a-full-disk-full-disk-login-old.txt)). Since then the case names the file when a program
ends like this. It is [KI-257](../../../../docs/known-issues.md); the way out is a text console (`Ctrl`+`Alt`+`F3`), where a large file can be deleted.

### A memory card that was not opened when it was put in again

In [`steams-folders-are-made-on-an-sd-card`](steams-folders-are-made-on-an-sd-card.txt) the card was put in again within milliseconds after it had gone, and stayed closed. [Again](steams-folders-are-made-on-an-sd-card-cards-again.txt), 12 of 12 checks passed. A case of its own then took a card out and put it in
again, at once and after two seconds, with ext4 and with btrfs, and looked for 20 seconds whether it opened:

| Version | Opened | Seconds until then |
|---|---|---|
| the candidate, [first run](a-card-that-comes-back-at-once.txt) (ext4) | 20 of 20 | not written down |
| the candidate, [second run](a-card-that-comes-back-at-once-cards-2.txt) | 51 of 60: the first 51, and none after that | not written down |
| the candidate, [third run](a-card-that-comes-back-at-once-cards-3.txt) | 58 of 60: not the second and the third, both in the first minute after the sign-in | not written down |
| the candidate, [fourth run](a-card-that-comes-back-at-once-cards-4.txt) | 60 of 60, and 5 of 5 right after a sign-in | 8, 18 and 16 for the third, fourth and seventh card, then 0 or 1 |
| the candidate, [fifth run](a-card-that-comes-back-at-once-cards-5.txt) | 60 of 60, and 5 of 5 right after a sign-in | 19 for the second card, then 0 or 1 |
| the candidate, [sixth](a-card-that-comes-back-at-once-cards-6.txt) and [seventh run](a-card-that-comes-back-at-once-cards-7.txt), with everything that udev writes | 120 of 120, and 50 of 50 right after ten sign-ins | 10, 18 and 17, and 7, 19 and 18, each time for the second, third and sixth card, then 0 or 1 |
| the candidate, [eighth run](a-card-that-comes-back-at-once-cards-8.txt), with a list of the mounts | 35 of 36, and 15 of 15 right after three sign-ins | 9, 18 and 12 for the second, third and eighth card, and the sixth stayed closed |
| 0.1.10, [first](a-card-that-comes-back-at-once-cards-old.txt) and [second run](a-card-that-comes-back-at-once-cards-old-2.txt) | 80 of 80 | not written down |
| 0.1.10, [third](a-card-that-comes-back-at-once-cards-old-3.txt), [fourth](a-card-that-comes-back-at-once-cards-old-4.txt), [fifth](a-card-that-comes-back-at-once-cards-old-5.txt) and [sixth run](a-card-that-comes-back-at-once-cards-old-6.txt) | 172 of 172, and 38 of 38 right after sign-ins | 0 or 1 |

The nine of the second run have a reason: five minutes after the sign-in the desktop had locked itself, because nobody touched it, and a locked PC opens no card that is put in ([D-271](../../../../docs/decisions.md#d-271)). The log says so for each of them. The case keeps the screen open since then. The others are
[KI-255](../../../../docs/known-issues.md), and the runs from the sixth on say why. After the first sign-in this version brings Firefox from Flathub by itself ([how](../../../../packaging/apps/README.md)), which takes about two minutes in these VMs. Flatpak mounts a FUSE file system for each part of it and takes it away again. For each such mount udev starts
`nfsrahead`, a program of the base that sets up network drives, and when the mount is gone before it looks, it waits ten seconds for it. The base's own script for cards waits until udev has nothing left to do, and it leaves out a card that came more than 30 seconds before.

No rule or program of TGOS takes part in the wait, and 0.1.10 does the same: right after twenty FUSE mounts that were gone at once, a card took 10 seconds on 0.1.10 and 9 on the candidate (the last lines of the sixth and the eighth run). 0.1.10 doesn't bring Firefox this way, and none of its other cards was late.

### A shutdown that did not say what it left out

The release run's test of the way back asks the log of the shutdown why a version that was left does not come back into the boot menu. In one run (`52466888148`, "the tests after it") the line was not there. The version stayed out, as it should. In
[20 more rounds](a-version-that-was-left-comes-again-at-the-shutdown.txt) of a case that was written for it, the version stayed out each time, and the line was there each time.

## A game while a program takes all the memory

`a-program-takes-all-the-memory` plays a game's stand-in on a PC with 12 GB, while another program takes 220 MiB more each second until nothing is left, once with 0.1.10's settings and once with this version's, in turns. The limits of the case are 500 ms for the longest frame and 1.5 s for all that is lost:

| Round | 0.1.10's settings: lost, longest frame | This version's: lost, longest frame |
|---|---|---|
| 1 | 9.6 s, 581 ms / 7.8 s, 363 ms / 10.0 s, 503 ms | 0.3 s, 91 ms / 0.3 s, 61 ms / 2.2 s, 187 ms |
| 2 | 32.7 s, 7616 ms / 35.8 s, 6382 ms / 3.6 s, 638 ms | 4.3 s, 726 ms / 6.1 s, 640 ms / **18.6 s**, 225 ms |
| 3 | 30.5 s, 4387 ms / 20.5 s, 7379 ms / 48.4 s, 5240 ms | 4.2 s, 267 ms / 4.6 s, 481 ms / 4.6 s, 242 ms |
| 4 | 30.9 s, 4043 ms / 16.1 s, 4809 ms | 7.4 s, 646 ms / 2.7 s, 210 ms |
| 5 | 17.1 s, 6158 ms / 19.9 s, 4984 ms | 3.6 s, 220 ms / 5.6 s, 303 ms |

([First run](a-program-takes-all-the-memory.txt) / [second](a-program-takes-all-the-memory-memory-again.txt) / [third](a-program-takes-all-the-memory-memory-why.txt), VIRTUAL.) Nothing of the game went into the swap (2 MiB at most, 611 to 813 with 0.1.10's settings), the program that took the
memory was ended and no other, and the desktop stayed. The game lost more than in [the runs of 2026-12-23](../../../fixes/memory-shortage/README.md) (0 to 0.9 s), and the third run wrote down why: once the welcome window is done, the real Steam opens with the desktop. It read 1.5 to 1.9 GB beside the
stand-ins, on four processor cores and without a graphics card. In the round with 18.6 s it was setting itself up for the first time, and pictures of the stand-ins came late already with 5 GB still free; its partner with 0.1.10's settings ran before Steam was there.

So the case ran again with the real Steam kept closed, on two machines ([fourth](a-program-takes-all-the-memory-memory-alone.txt) and [fifth run](a-program-takes-all-the-memory-memory-alone-2.txt)). On the first every check passed. On the second the same rounds took about twice as long. The game went over the limit in one of three, and in another one KDE's window manager answered after 1.15 s, where the limit is 1 s:

| Round | 0.1.10's settings: lost, longest frame | This version's: lost, longest frame |
|---|---|---|
| 1 | 12.3 s, 353 ms / 17.6 s, 408 ms | 0.2 s, 106 ms / 4.4 s, 202 ms |
| 2 | 3.5 s, 228 ms / 13.3 s, 1392 ms | 0.1 s, 87 ms / 1.0 s, 252 ms |
| 3 | 2.9 s, 363 ms / 44.6 s, 1604 ms | 0.2 s, 130 ms / 0.9 s, 145 ms |

So the real Steam explains most of what the first three runs lost, and not all of it. In 18 of the 19 pairs of rounds the game lost less with this version's settings.

What stays: when a second large program starts beside a game while the memory runs out, or on a slow PC, the game can still lose some seconds ([KI-328](../../../../docs/known-issues.md) (a)). 0.1.10 itself lost 3.7, 5.8 and 5.3 s in [three rounds of the same case](a-program-takes-all-the-memory-memory-old.txt), without the real Steam, and up to 732 MiB of the game went into the swap.

## Five hours without a restart

[Rule 5](../../../../docs/release-criteria-0.9.md#when-testing-ends) asks for five hours with the measurements of the seven days. The PC ran the build after the candidate, `dev-gfed02cf`, whose image files differ only in two lists of `data/reference/`. The desktop was open and nothing was played (E-461, VIRTUAL,
[output](five-hours-without-a-restart.txt)): 12 of 12 checks passed. From the first hour to the fifth the free memory went from 3428 to 3425 MB, plasmashell's from 526,496 to 526,080 kB and the open files from 2655 to 2653. The kernel's own memory and the journal kept their size, no unit failed, and the
start after it was healthy. On 2026-12-22 [the same five hours](../../../edge-cases-1.0/vm/five-hours-without-a-restart.txt) had cost 149 MB.

## The results

"Run" is the end of the run's number and the name of its machine. A name with the machine's name at its end is a second run of the same case.

| Case | Row of the list | Checks passed | Run |
|---|---|---|---|
| [`a-bluetooth-device-is-added-bar-again`](a-bluetooth-device-is-added-bar-again.txt) | D-560 | 31 of 32. The case counted a line of the program's log about a connection that its own stand-in refuses. Repaired, [again](a-bluetooth-device-is-added-devices-again.txt) | …0457, `bar-again` |
| [`a-bluetooth-device-is-added-devices-again`](a-bluetooth-device-is-added-devices-again.txt) | D-560 | 32 of 32 | …9874, `devices-again` |
| [`a-bluetooth-device-is-added-look-again`](a-bluetooth-device-is-added-look-again.txt) | D-560 | 28 of 32. Three mistakes of the case: its stand-in for BlueZ did not end the search of a program that had gone, `gtk-launch` took the window with it when it ended, and pairings that the case itself refuses counted as complaints. Repaired, [again](a-bluetooth-device-is-added-bar-again.txt) | …1508, `look-again` |
| [`a-bluetooth-device-is-added`](a-bluetooth-device-is-added.txt) | D-560 | 28 of 32. First run on a whole PC (KI-477). A stand-in plays the adapter. Headphones, a keyboard, a phone, an old device and a controller were added | …2906, `look-34` |
| [`a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked`](a-card-in-a-usb-reader-waits-until-the-pc-is-unlocked.txt) | 12.4, KI-323 | 25 of 25 | …3734, `locked-passwords` |
| [`a-card-that-comes-back-at-once-cards-2`](a-card-that-comes-back-at-once-cards-2.txt) | KI-255 | 5 of 6. After 51 cards the desktop locked itself, and a locked PC opens none, see below | …2988, `cards-2` |
| [`a-card-that-comes-back-at-once-cards-3`](a-card-that-comes-back-at-once-cards-3.txt) | KI-255 | 6 of 7. Two of 60 cards stayed closed for 20 s, both in the first minute after the sign-in, see below | …4848, `cards-3` |
| [`a-card-that-comes-back-at-once-cards-4`](a-card-that-comes-back-at-once-cards-4.txt) | KI-255 | 8 of 8 | …0457, `cards-4` |
| [`a-card-that-comes-back-at-once-cards-5`](a-card-that-comes-back-at-once-cards-5.txt) | KI-255 | 8 of 8 | …9874, `cards-5` |
| [`a-card-that-comes-back-at-once-cards-6`](a-card-that-comes-back-at-once-cards-6.txt) | KI-255 | 8 of 8 | …9730, `cards-6` |
| [`a-card-that-comes-back-at-once-cards-7`](a-card-that-comes-back-at-once-cards-7.txt) | KI-255 | 8 of 8 | …9730, `cards-7` |
| [`a-card-that-comes-back-at-once-cards-8`](a-card-that-comes-back-at-once-cards-8.txt) | KI-255 | 7 of 8. KI-255: one card came while Firefox was being installed, and stayed closed | …6611, `cards-8` |
| [`a-card-that-comes-back-at-once-cards-old-2`](a-card-that-comes-back-at-once-cards-old-2.txt) | KI-255 | 6 of 6 | …2988, `cards-old-2` |
| [`a-card-that-comes-back-at-once-cards-old-3`](a-card-that-comes-back-at-once-cards-old-3.txt) | KI-255 | 8 of 8 | …0457, `cards-old-3` |
| [`a-card-that-comes-back-at-once-cards-old-4`](a-card-that-comes-back-at-once-cards-old-4.txt) | KI-255 | 8 of 8 | …0457, `cards-old-4` |
| [`a-card-that-comes-back-at-once-cards-old-5`](a-card-that-comes-back-at-once-cards-old-5.txt) | KI-255 | 8 of 8 | …9730, `cards-old-5` |
| [`a-card-that-comes-back-at-once-cards-old-6`](a-card-that-comes-back-at-once-cards-old-6.txt) | KI-255 | 8 of 8 | …6611, `cards-old-6` |
| [`a-card-that-comes-back-at-once-cards-old`](a-card-that-comes-back-at-once-cards-old.txt) | KI-255 | 4 of 4 | …6045, `cards-old` |
| [`a-card-that-comes-back-at-once-cards-old`](a-card-that-comes-back-at-once-cards-old.txt) | KI-255 | 8 of 8 | …0457, `cards-old` |
| [`a-card-that-comes-back-at-once`](a-card-that-comes-back-at-once.txt) | KI-255 | 4 of 4 | …6045, `cards-again` |
| [`a-card-waits-until-the-pc-is-unlocked`](a-card-waits-until-the-pc-is-unlocked.txt) | 12.4, KI-318, KI-505 | 21 of 21 | …3734, `locked-passwords` |
| [`a-check-beside-a-loaded-update-and-a-sleep`](a-check-beside-a-loaded-update-and-a-sleep.txt) | 13.2, KI-414, KI-415, D-373 | 14 of 14 | …2911, `chip-shutdown` |
| [`a-chip-that-stops-with-an-update-under-a-menu-of-grub2-mkconfig`](a-chip-that-stops-with-an-update-under-a-menu-of-grub2-mkconfig.txt) | KI-535 | 23 of 23 | …3684, `chip-menus` |
| [`a-chip-that-stops-with-an-update-under-a-menu-that-does-not-count`](a-chip-that-stops-with-an-update-under-a-menu-that-does-not-count.txt) | KI-535 | 23 of 23 | …3684, `chip-menus` |
| [`a-clean-pc-answers-for-another`](a-clean-pc-answers-for-another.txt) | KI-390, D-350 | 15 of 15 | …3734, `proof` |
| [`a-controller-holds-the-lock-off-and-leaves`](a-controller-holds-the-lock-off-and-leaves.txt) | 13.7, D-057 | 18 of 18 | …3734, `daily-hardware` |
| [`a-controller-with-a-thousand-reports-a-second`](a-controller-with-a-thousand-reports-a-second.txt) | KI-579 | 6 of 6 | …3734, `daily-hardware` |
| [`a-crash-before-the-health-check`](a-crash-before-the-health-check.txt) | 12.1, D-250 | 9 of 9 | …3734, `crashes-guards` |
| [`a-crash-is-kept-and-told`](a-crash-is-kept-and-told.txt) | 12.1, D-250, D-251 | 43 of 43 | …3734, `crashes-guards` |
| [`a-crash-on-a-full-disk`](a-crash-on-a-full-disk.txt) | 12.1, D-250 | 17 of 17 | …3734, `crashes-guards` |
| [`a-crash-while-it-shuts-down`](a-crash-while-it-shuts-down.txt) | 12.1, D-250 | 8 of 8 | …3734, `crashes-guards` |
| [`a-crash-with-an-update`](a-crash-with-an-update.txt) | 12.1, D-250 | 20 of 20 | …2911, `chip-shutdown` |
| [`a-damaged-signature-rule`](a-damaged-signature-rule.txt) | 9.8, D-388 | 11 of 11 | …2911, `up-older` |
| [`a-dead-screen-and-three-keys`](a-dead-screen-and-three-keys.txt) | 12.2, D-290, D-291 | 31 of 31 | …3734, `crashes-guards` |
| [`a-device-after-the-check`](a-device-after-the-check.txt) | 7.7 | 4 of 4 | …3734, `daily-hardware` |
| [`a-disk-that-had-errors-is-told-of-evening`](a-disk-that-had-errors-is-told-of-evening.txt) | KI-425, D-395 | 18 of 18 | …4848, `evening` |
| [`a-disk-that-had-errors-is-told-of`](a-disk-that-had-errors-is-told-of.txt) | KI-425, D-395 | 17 of 18. The message stands on the screen ([picture](pictures/a-disk-that-takes-no-more-data.png)); the case's question through the screen reader did not find it | …3734, `daily-hardware` |
| [`a-disk-that-stopped-saving-is-told-after-the-restart`](a-disk-that-stopped-saving-is-told-after-the-restart.txt) | KI-591, D-395 | 21 of 21 | …3734, `daily-hardware` |
| [`a-disk-with-read-errors`](a-disk-with-read-errors.txt) | 3.9 | 6 of 6 | …3734, `daily-hardware` |
| [`a-dock-comes-back-at-a-locked-pc-cards-again`](a-dock-comes-back-at-a-locked-pc-cards-again.txt) | 13.6, KI-320, D-273, D-371 | 16 of 16 | …6045, `cards-again` |
| [`a-dock-comes-back-at-a-locked-pc`](a-dock-comes-back-at-a-locked-pc.txt) | 13.6, KI-320, D-273, D-371 | 15 of 16. The kernel gave QEMU's network adapter another of the three drivers that know it. Case repaired, [again](a-dock-comes-back-at-a-locked-pc-cards-again.txt): 16 of 16 | …3734, `locked-passwords` |
| [`a-dragged-window-leaves-no-trail`](a-dragged-window-leaves-no-trail.txt) | KI-621 | 8 of 8 | …3684, `drag` |
| [`a-failed-update-and-packages-of-ones-own`](a-failed-update-and-packages-of-ones-own.txt) | 13.1, KI-92, KI-351, KI-416 | 50 of 50 | …2911, `up-packages` |
| [`a-failed-version-comes-again-at-the-shutdown`](a-failed-version-comes-again-at-the-shutdown.txt) | 2.5 | 27 of 28. In none of the five rounds did the shutdown meet the updater's lock, as in E-507; the version stayed out in all five | …2911, `chip-shutdown` |
| [`a-firmware-update-that-loses-the-settings`](a-firmware-update-that-loses-the-settings.txt) | 11.8 | 6 of 6 | …3734, `daily-hardware` |
| [`a-firmware-without-room`](a-firmware-without-room.txt) | 12.1, D-250 | 8 of 8 | …3734, `crashes-guards` |
| [`a-firmware-without-the-2023-certificate`](a-firmware-without-the-2023-certificate.txt) | KI-73, KI-260 | 12 of 12 | …3734, `proof` |
| [`a-first-look-at-a-build-words`](a-first-look-at-a-build-words.txt) | D-415, D-510 | 14 of 14 | …4848, `words` |
| [`a-first-look-at-a-build`](a-first-look-at-a-build.txt) | D-415, D-510 | 13 of 13 | …2911, `starts` |
| [`a-forgotten-login-password`](a-forgotten-login-password.txt) | IN-32 | 12 of 12 | …3734, `locked-passwords` |
| [`a-game-of-another-account`](a-game-of-another-account.txt) | 13.9, KI-419, D-378 | 7 of 7 | …2906, `look-34` |
| [`a-game-on-one-screen-and-work-on-the-other`](a-game-on-one-screen-and-work-on-the-other.txt) | D-515 | 6 of 6 | …2906, `look-34` |
| [`a-german-keyboard-and-an-encrypted-disk`](a-german-keyboard-and-an-encrypted-disk.txt) | 5.3 | 5 of 5 | …2906, `installs-2` |
| [`a-key-is-revoked-while-its-update-is-loaded`](a-key-is-revoked-while-its-update-is-loaded.txt) | 9.6 | 13 of 13 | …3734, `keys` |
| [`a-keyboard-at-a-locked-pc-is-named-after-the-unlocking`](a-keyboard-at-a-locked-pc-is-named-after-the-unlocking.txt) | KI-349 | 10 of 10 | …3734, `locked-passwords` |
| [`a-launcher-that-writes-its-log-in-another-way`](a-launcher-that-writes-its-log-in-another-way.txt) | D-406 | 8 of 8 | …2906, `look-34` |
| [`a-month-without-the-internet`](a-month-without-the-internet.txt) | 2.8, 5.12 | 10 of 10 | …2911, `chip-shutdown` |
| [`a-nearly-full-efi-partition`](a-nearly-full-efi-partition.txt) | 3.2 | 13 of 13 | …2911, `installs-1` |
| [`a-new-boot-loader-on-a-full-efi-partition`](a-new-boot-loader-on-a-full-efi-partition.txt) | 3.2 | 10 of 10 | …2911, `up-room` |
| [`a-new-passphrase-with-the-pin`](a-new-passphrase-with-the-pin.txt) | IN-14 | 13 of 13 | …3734, `locked-passwords` |
| [`a-new-sd-card-waits-until-the-pc-is-unlocked-cards-again`](a-new-sd-card-waits-until-the-pc-is-unlocked-cards-again.txt) | 12.4, KI-322 | 17 of 17 | …6045, `cards-again` |
| [`a-new-sd-card-waits-until-the-pc-is-unlocked`](a-new-sd-card-waits-until-the-pc-is-unlocked.txt) | 12.4, KI-322 | 16 of 17. The case read a file of the card that was just going. Repaired, [again](a-new-sd-card-waits-until-the-pc-is-unlocked-cards-again.txt): 17 of 17 | …3734, `locked-passwords` |
| [`a-notice-that-nobody-saw`](a-notice-that-nobody-saw.txt) | D-408 | 28 of 28 | …2906, `look-34` |
| [`a-notice-waits-for-a-full-screen-program`](a-notice-waits-for-a-full-screen-program.txt) | 12.1, D-386 | 12 of 12 | …2906, `look-12` |
| [`a-part-of-the-desktop-crashes`](a-part-of-the-desktop-crashes.txt) | D-405, KI-306 | 15 of 15 | …2906, `look-34` |
| [`a-password-typed-at-once`](a-password-typed-at-once.txt) | KI-611 | 9 of 9 | …3734, `sign-in-1` |
| [`a-password-typed-at-once-with-two-graphics-cards`](a-password-typed-at-once-with-two-graphics-cards.txt) | KI-611 | 25 of 25 | …2906, `sign-in-23` |
| [`a-password-typed-at-once-with-two-monitors`](a-password-typed-at-once-with-two-monitors.txt) | KI-611 | 17 of 17 | …3734, `sign-in-1` |
| [`a-password-typed-right-after-a-start`](a-password-typed-right-after-a-start.txt) | D-500 | 4 of 4 | …2906, `sign-in-23` |
| [`a-pc-at-work-stays-awake`](a-pc-at-work-stays-awake.txt) | KI-560 | 5 of 5 | …2906, `sleeps-memory` |
| [`a-pc-that-goes-off-without-a-word`](a-pc-that-goes-off-without-a-word.txt) | 12.1, D-389 | 20 of 20 | …3734, `crashes-guards` |
| [`a-pci-device-waits-until-the-pc-is-unlocked`](a-pci-device-waits-until-the-pc-is-unlocked.txt) | 13.6, 12.4, KI-321 | 18 of 18 | …3734, `locked-passwords` |
| [`a-players-own-start-options`](a-players-own-start-options.txt) | KI-552 | 16 of 16 | …3734, `locked-passwords` |
| [`a-program-takes-all-the-memory-memory-again`](a-program-takes-all-the-memory-memory-again.txt) | 12.3, KI-325 | 79 of 83. The same again, see below | …1508, `memory-again` |
| [`a-program-takes-all-the-memory-memory-alone`](a-program-takes-all-the-memory-memory-alone.txt) | 12.3, KI-325 | 56 of 56 | …9730, `memory-alone` |
| [`a-program-takes-all-the-memory-memory-alone-2`](a-program-takes-all-the-memory-memory-alone-2.txt) | 12.3, KI-325 | 54 of 56. The same on a slower machine: KI-328 (a) and (c), [above](#a-game-while-a-program-takes-all-the-memory) | …9730, `memory-alone-2` |
| [`a-program-takes-all-the-memory-memory-old`](a-program-takes-all-the-memory-memory-old.txt) | 12.3, KI-325 | 29 of 56. 0.1.10 for a comparison: it doesn't have this protection, and the failed checks say so | …0457, `memory-old` |
| [`a-program-takes-all-the-memory-memory-why`](a-program-takes-all-the-memory-memory-why.txt) | 12.3, KI-325 | 53 of 56. KI-328 (a), and the real Steam beside the stand-ins: [above](#a-game-while-a-program-takes-all-the-memory) | …0457, `memory-why` |
| [`a-program-takes-all-the-memory`](a-program-takes-all-the-memory.txt) | 12.3, KI-325 | 79 of 83. In four of five rounds the game lost 3.6 to 7.4 s, and the limit is 1.5; with 0.1.10's settings it lost 17 to 33 s in the same rounds, see below | …2906, `sleeps-memory` |
| [`a-program-that-crashes`](a-program-that-crashes.txt) | D-405 | 33 of 33 | …2906, `look-34` |
| [`a-protected-start-judged-by-two-verifiers`](a-protected-start-judged-by-two-verifiers.txt) | KI-210 | 16 of 16 | …3734, `proof` |
| [`a-release-during-a-download`](a-release-during-a-download.txt) | 2.13 | 3 of 3 | …2911, `up-packages` |
| [`a-report-that-hides-an-iommu-that-is-off`](a-report-that-hides-an-iommu-that-is-off.txt) | KI-30 | 21 of 21 | …3734, `proof` |
| [`a-restart-past-a-lock`](a-restart-past-a-lock.txt) | KI-286 | 5 of 5 | …2911, `up-packages` |
| [`a-restored-backup-is-older-than-the-withdrawal`](a-restored-backup-is-older-than-the-withdrawal.txt) | 13.5, D-304, D-305, D-379 | 42 of 42 | …2911, `up-older` |
| [`a-security-chip-that-linux-cannot-use`](a-security-chip-that-linux-cannot-use.txt) | KI-535 | 46 of 46 | …2911, `chip-shutdown` |
| [`a-security-chip-that-stops-answering`](a-security-chip-that-stops-answering.txt) | KI-535 | 28 of 28 | …3684, `chip-menus` |
| [`a-sign-in-or-a-lock-that-fails`](a-sign-in-or-a-lock-that-fails.txt) | D-511, KI-630, KI-638 | 23 of 23 | …2906, `sign-in-23` |
| [`a-single-version-that-fails-its-check-single`](a-single-version-that-fails-its-check-single.txt) | 1.3 | 4 of 4 | …3308, `single` |
| [`a-single-version-that-fails-its-check`](a-single-version-that-fails-its-check.txt) | 1.3 | 0 of 1. The case needs a PC without other versions; [again](a-single-version-that-fails-its-check-single.txt) on one: 4 of 4 | …2911, `up-cuts` |
| [`a-slow-disk`](a-slow-disk.txt) | 7.12 | 3 of 3 | …2911, `up-tuesday` |
| [`a-start-after-a-walk-that-stopped`](a-start-after-a-walk-that-stopped.txt) | KI-232 | 12 of 12 | …3734, `verity-1` |
| [`a-start-whose-files-have-no-fs-verity-yet`](a-start-whose-files-have-no-fs-verity-yet.txt) | KI-232 | 15 of 15 | …3734, `verity-1` |
| [`a-start-without-a-monitor`](a-start-without-a-monitor.txt) | 1.9 | 13 of 13 | …3734, `daily-hardware` |
| [`a-start-without-warnings`](a-start-without-warnings.txt) | KI-420 | 11 of 11 | …2911, `starts` |
| [`a-usb-device-waits-until-the-pc-is-unlocked`](a-usb-device-waits-until-the-pc-is-unlocked.txt) | 13.6, 12.4, KI-320 | 46 of 46 | …3734, `locked-passwords` |
| [`a-version-that-was-left-comes-again-at-the-shutdown`](a-version-that-was-left-comes-again-at-the-shutdown.txt) | 2.5, KI-116 | 88 of 88 | …3308, `trigger` |
| [`a-yes-is-for-one-change`](a-yes-is-for-one-change.txt) | 13.3, KI-415, D-375 | 11 of 11 | …3734, `locked-passwords` |
| [`an-empty-or-a-wrong-password`](an-empty-or-a-wrong-password.txt) | D-510, D-514 | 21 of 21 | …3734, `sign-in-1` |
| [`an-encrypted-disk-and-the-security-chip`](an-encrypted-disk-and-the-security-chip.txt) | KI-135 | 13 of 13 | …3734, `locked-passwords` |
| [`an-extra-package-does-not-fit`](an-extra-package-does-not-fit.txt) | 2.5 | 16 of 16 | …2911, `up-back` |
| [`an-old-boot-menu-and-a-newer-bootupd`](an-old-boot-menu-and-a-newer-bootupd.txt) | KI-233, KI-260 | 11 of 12. The same one as on 0.1.10's build (KI-260). The PC starts | …3734, `up-restart` |
| [`an-old-boot-menu-and-new-kernel-arguments`](an-old-boot-menu-and-new-kernel-arguments.txt) | KI-233 | 13 of 13 | …3734, `up-restart` |
| [`an-old-boot-menu-and-the-2011-certificates`](an-old-boot-menu-and-the-2011-certificates.txt) | KI-260 | 21 of 24. The same three as on 0.1.10's build: bootupd's faults with old certificates (KI-260). The PC starts | …3734, `up-restart` |
| [`an-old-key-signs-along`](an-old-key-signs-along.txt) | 9.7 | 11 of 11 | …3734, `keys` |
| [`an-old-version-loads-one-that-hangs`](an-old-version-loads-one-that-hangs.txt) | 2.6, 1.1 | 10 of 10 | …2911, `from-0110` |
| [`an-old-version-takes-the-newest`](an-old-version-takes-the-newest.txt) | 2.6, 11.1 | 14 of 14 | …2911, `from-0110` |
| [`an-old-version-without-a-chip-gets-the-repair`](an-old-version-without-a-chip-gets-the-repair.txt) | KI-535 | 30 of 30 | …2911, `from-0110` |
| [`an-older-installer`](an-older-installer.txt) | 9.12 | 14 of 14 | …2906, `installs-2` |
| [`an-older-version-does-not-come-by-itself`](an-older-version-does-not-come-by-itself.txt) | 13.5, KI-350, KI-351 | 18 of 18 | …2911, `up-older` |
| [`an-ordinary-restart-right-after-the-first-update-restarts-2`](an-ordinary-restart-right-after-the-first-update-restarts-2.txt) | 1.7, 12.5 | 20 of 20 | …2906, `restarts-2` |
| [`an-ordinary-restart-right-after-the-first-update-restarts-3`](an-ordinary-restart-right-after-the-first-update-restarts-3.txt) | 1.7, 12.5 | 20 of 20 | …3308, `restarts-3` |
| [`an-ordinary-restart-right-after-the-first-update-restarts-4`](an-ordinary-restart-right-after-the-first-update-restarts-4.txt) | 1.7, 12.5 | 20 of 20 | …3308, `restarts-4` |
| [`an-ordinary-restart-right-after-the-first-update-restarts-5`](an-ordinary-restart-right-after-the-first-update-restarts-5.txt) | 1.7, 12.5 | 20 of 20 | …3308, `restarts-5` |
| [`an-ordinary-restart-right-after-the-first-update`](an-ordinary-restart-right-after-the-first-update.txt) | 1.7, 12.5 | 20 of 20 | …2906, `restarts-1` |
| [`an-update-during-the-first-walk`](an-update-during-the-first-walk.txt) | KI-232 | 15 of 15 | …3734, `verity-2` |
| [`an-update-is-stopped-while-it-is-loaded`](an-update-is-stopped-while-it-is-loaded.txt) | 12.5, KI-285 | 25 of 25 | …2911, `up-room` |
| [`an-update-that-cannot-use-the-chip`](an-update-that-cannot-use-the-chip.txt) | KI-535 | 12 of 12 | …2911, `chip-shutdown` |
| [`an-update-that-cannot-use-the-chip-and-starts-in-general-mode`](an-update-that-cannot-use-the-chip-and-starts-in-general-mode.txt) | KI-535 | 16 of 16 | …2911, `chip-shutdown` |
| [`an-update-while-the-files-get-fs-verity-verity-again`](an-update-while-the-files-get-fs-verity-verity-again.txt) | 2.2, 1.1 | 18 of 18 | …3308, `verity-again` |
| [`an-update-while-the-files-get-fs-verity`](an-update-while-the-files-get-fs-verity.txt) | 2.2, 1.1 | 16 of 17. The files already had what the case waits for. Case repaired, [again](an-update-while-the-files-get-fs-verity-verity-again.txt): 18 of 18 | …2911, `up-room` |
| [`androids-driver-and-programs`](androids-driver-and-programs.txt) | KI-268 | 8 of 8 | …3734, `crashes-guards` |
| [`another-linux-on-the-disk-of-tgos`](another-linux-on-the-disk-of-tgos.txt) | KI-512 | 10 of 10 | …2906, `speed-cards-console` |
| [`another-person-at-the-screen`](another-person-at-the-screen.txt) | 5.6 | 14 of 14 | …3734, `locked-passwords` |
| [`another-tpm`](another-tpm.txt) | 3.7, 6.3 | 3 of 3 | …3734, `daily-hardware` |
| [`bitlocker-on-the-other-disk`](bitlocker-on-the-other-disk.txt) | 3.5 | 11 of 11 | …2911, `installs-1` |
| [`built-in-drives-at-the-start`](built-in-drives-at-the-start.txt) | KI-506, KI-507 | 11 of 11 | …2906, `speed-cards-console` |
| [`cards-with-errors-and-cards-of-others`](cards-with-errors-and-cards-of-others.txt) | 12.4, KI-513, KI-514 | 17 of 17 | …2906, `speed-cards-console` |
| [`checks-under-load`](checks-under-load.txt) | 7.13 | 2 of 2 | …2911, `up-tuesday` |
| [`controllers-that-also-type`](controllers-that-also-type.txt) | KI-570 | 9 of 9 | …3734, `daily-hardware` |
| [`crashes-in-a-row`](crashes-in-a-row.txt) | 12.1, D-250 | 24 of 24 | …3734, `crashes-guards` |
| [`cuts-with-a-broken-update`](cuts-with-a-broken-update.txt) | 1.1, 1.7 | 30 of 30 | …2911, `up-cuts` |
| [`cuts-with-a-good-update`](cuts-with-a-good-update.txt) | 1.1, 1.7 | 30 of 30 | …2911, `up-cuts` |
| [`disks-that-a-person-or-a-program-brings`](disks-that-a-person-or-a-program-brings.txt) | KI-263 | 28 of 28 | …3734, `crashes-guards` |
| [`drives-that-come-and-go`](drives-that-come-and-go.txt) | D-590, D-591 | 25 of 28. Two of the three are KI-746, the third is a mistake of the case | …2906, `speed-cards-console` |
| [`fifty-sleeps`](fifty-sleeps.txt) | 7.3 | 7 of 7 | …2906, `sleeps-memory` |
| [`fifty-starts-starts-100`](fifty-starts-starts-100.txt) | of the release criteria | 100 of 100 | …2906, `starts-100` |
| [`fifty-starts`](fifty-starts.txt) | of the release criteria | 50 of 50 | …2911, `starts` |
| [`full-boot-partition`](full-boot-partition.txt) | 2.3 | 7 of 7 | …2911, `up-room` |
| [`full-disk`](full-disk.txt) | 2.2, 5.8 | 23 of 23 | …2911, `up-room` |
| [`general-mode-chosen-and-taken-back`](general-mode-chosen-and-taken-back.txt) | 7.9 | 5 of 5 | …3734, `daily-hardware` |
| [`general-right-after-the-update`](general-right-after-the-update.txt) | 1.4, 7.9 | 10 of 10 | …2911, `up-cuts` |
| [`input-remappers-window-and-its-helper-of-root`](input-remappers-window-and-its-helper-of-root.txt) | KI-110 | 11 of 11 | …3734, `locked-passwords` |
| [`installed-again-over-itself`](installed-again-over-itself.txt) | 11.10 | 22 of 22 | …2906, `installs-2` |
| [`logged-out-and-in-again`](logged-out-and-in-again.txt) | D-405 | 10 of 10 | …2906, `sign-in-23` |
| [`media-players-that-come-and-go`](media-players-that-come-and-go.txt) | D-516 | 6 of 6 | …2906, `look-12` |
| [`neither-version-passes`](neither-version-passes.txt) | 1.3 | 6 of 6 | …2911, `up-back` |
| [`network-goes-at-99-percent`](network-goes-at-99-percent.txt) | 2.1 | 6 of 6 | …2911, `up-back` |
| [`no-key-for-tested-versions-on-github`](no-key-for-tested-versions-on-github.txt) | 9.4, 9.6 | 25 of 25 | …3734, `keys` |
| [`off-during-two-changes-of-keys`](off-during-two-changes-of-keys.txt) | 9.7 | 11 of 11 | …3734, `keys` |
| [`older-version-chosen-while-the-way-back-is-pending`](older-version-chosen-while-the-way-back-is-pending.txt) | 1.5 | 6 of 6 | …2911, `up-back` |
| [`one-picture-or-two`](one-picture-or-two.txt) | D-516 | 12 of 12 | …2906, `look-34` |
| [`others-while-the-files-get-fs-verity`](others-while-the-files-get-fs-verity.txt) | KI-270 | 3 of 3 | …3734, `verity-2` |
| [`packages-of-ones-own-beside-the-everyday-programs-layers`](packages-of-ones-own-beside-the-everyday-programs-layers.txt) | D-530, KI-670 | 7 of 7 | …4848, `layers` |
| [`packages-of-ones-own-beside-the-everyday-programs`](packages-of-ones-own-beside-the-everyday-programs.txt) | D-530, KI-670 | 6 of 7. The case does not know Okular's pictures that are the look's own | …2906, `look-34` |
| [`power-button-at-every-stage`](power-button-at-every-stage.txt) | 1.12 | 18 of 18 | …2911, `up-tuesday` |
| [`programs-that-run-as-root-for-anybody`](programs-that-run-as-root-for-anybody.txt) | KI-117 | 7 of 7 | …3734, `crashes-guards` |
| [`random-presses-in-the-console-mode`](random-presses-in-the-console-mode.txt) | 12.10, D-453 | 11 of 12. One line about an error in the log in 12,000 presses, nothing on the screen: KI-534 (11) | …2906, `speed-cards-console` |
| [`services-go-and-come`](services-go-and-come.txt) | 7.2, 7.4, 7.14 | 6 of 6 | …3734, `daily-hardware` |
| [`services-of-root-that-ask-nobody`](services-of-root-that-ask-nobody.txt) | KI-267 | 10 of 10 | …3734, `crashes-guards` |
| [`settings-in-the-start-proof`](settings-in-the-start-proof.txt) | KI-375, KI-376 | 55 of 55 | …3734, `proof` |
| [`settings-in-the-start-proof-after-an-update`](settings-in-the-start-proof-after-an-update.txt) | KI-375 | 5 of 5 | …2911, `from-0110` |
| [`settings-of-the-kernel-that-the-base-leaves-open`](settings-of-the-kernel-that-the-base-leaves-open.txt) | KI-317 | 11 of 11 | …3734, `crashes-guards` |
| [`sleep-with-a-loaded-update`](sleep-with-a-loaded-update.txt) | 2.12 | 7 of 7 | …2911, `up-packages` |
| [`sockets-of-root-that-any-program-reaches`](sockets-of-root-that-any-program-reaches.txt) | KI-312 | 9 of 9 | …3734, `crashes-guards` |
| [`steam-and-a-windows-program-start`](steam-and-a-windows-program-start.txt) | 12.8, KI-261 | 9 of 9 | …3734, `daily-hardware` |
| [`steams-folders-are-made-on-an-sd-card-cards-again`](steams-folders-are-made-on-an-sd-card-cards-again.txt) | KI-345 | 12 of 12 | …6045, `cards-again` |
| [`steams-folders-are-made-on-an-sd-card`](steams-folders-are-made-on-an-sd-card.txt) | KI-345 | 11 of 12. **The card did not open when it was put in a second time**, see below. [Again](steams-folders-are-made-on-an-sd-card-cards-again.txt): 12 of 12 | …3734, `locked-passwords` |
| [`switched-off-at-the-login-after-the-way-back`](switched-off-at-the-login-after-the-way-back.txt) | 1.1, 1.3 | 26 of 26 | …2911, `up-back` |
| [`systemds-services-for-containers`](systemds-services-for-containers.txt) | KI-311 | 13 of 13 | …3734, `locked-passwords` |
| [`ten-updates-and-ways-back`](ten-updates-and-ways-back.txt) | of the release criteria | 40 of 40 | …3734, `up-restart` |
| [`the-apps-that-are-not-kdes-look-again`](the-apps-that-are-not-kdes-look-again.txt) | D-520, D-521, D-522, D-523 | 34 of 34 | …1508, `look-again` |
| [`the-apps-that-are-not-kdes`](the-apps-that-are-not-kdes.txt) | D-520, D-521, D-522, D-523 | 33 of 34. The case pressed the Store's button through the screen reader's interface, and nothing was installed | …2906, `look-12` |
| [`the-cloned-disk-is-connected-too`](the-cloned-disk-is-connected-too.txt) | 3.6 | 7 of 7 | …3734, `daily-hardware` |
| [`the-console-mode-answers-at-once`](the-console-mode-answers-at-once.txt) | 12.10, D-454 | 15 of 16. The menu's first picture while it closes took 100.3 ms at worst, 67 in the median; the limit is 100, and the VM draws with the processor | …2906, `speed-cards-console` |
| [`the-dashboard-ends`](the-dashboard-ends.txt) | 7.1 | 5 of 5 | …3734, `daily-hardware` |
| [`the-desktop-on-a-full-disk`](the-desktop-on-a-full-disk.txt) | 5.8 | 17 of 17 | …3734, `daily-hardware` |
| [`the-everyday-programs-of-a-new-pc-evening`](the-everyday-programs-of-a-new-pc-evening.txt) | D-530 | 49 of 49 | …4848, `evening` |
| [`the-everyday-programs-of-a-new-pc`](the-everyday-programs-of-a-new-pc.txt) | D-530 | 45 of 48. As on 2026-12-28 (KI-477): after somebody has agreed on a hotel's page the browser's download did not begin. The other two follow from Firefox being there | …2906, `look-12` |
| [`the-first-key-is-lost-after-the-change`](the-first-key-is-lost-after-the-change.txt) | 9.16 | 13 of 13 | …3734, `keys` |
| [`the-first-key-is-lost-and-only-a-developer-build-has-both`](the-first-key-is-lost-and-only-a-developer-build-has-both.txt) | 9.16 | 12 of 12 | …3734, `keys` |
| [`the-first-week-without-the-internet`](the-first-week-without-the-internet.txt) | 5.12 | 54 of 55. The update server's version is 0.1.10, signed with the old keys, which 0.9 does not trust ([D-362](../../../../docs/decisions.md#d-362)). It is right once `stable` is 0.9.0, and the case takes this answer since then | …2906, `installs-2` |
| [`the-game-drive-goes`](the-game-drive-goes.txt) | 3.4 | 5 of 5 | …2911, `up-packages` |
| [`the-login-screen-on-a-full-disk-full-disk-login-1`](the-login-screen-on-a-full-disk-full-disk-login-1.txt) | 5.8, KI-229 | 181 of 181 | …9306, `full-disk-login-1` |
| [`the-login-screen-on-a-full-disk-full-disk-login-2`](the-login-screen-on-a-full-disk-full-disk-login-2.txt) | 5.8, KI-229 | 181 of 181 | …9306, `full-disk-login-2` |
| [`the-login-screen-on-a-full-disk-full-disk-login-old`](the-login-screen-on-a-full-disk-full-disk-login-old.txt) | 5.8, KI-229 | 241 of 241 | …9306, `full-disk-login-old` |
| [`the-login-screen-on-a-full-disk`](the-login-screen-on-a-full-disk.txt) | 5.8, KI-229 | 30 of 31. **In one of five rounds with 0 bytes free the login screen crashed again and again**, see below | …3734, `daily-hardware` |
| [`the-login-screen-takes-the-password`](the-login-screen-takes-the-password.txt) | D-500 | 2 of 2 | …2906, `sign-in-23` |
| [`the-look-answers-at-once`](the-look-answers-at-once.txt) | D-419 | 23 of 23 | …2906, `speed-cards-console` |
| [`the-look-of-the-programs`](the-look-of-the-programs.txt) | D-500 | 24 of 24 | …2906, `look-12` |
| [`the-look-on-the-desktop`](the-look-on-the-desktop.txt) | D-415 | 38 of 38 | …2906, `look-12` |
| [`the-main-key-is-lost`](the-main-key-is-lost.txt) | 9.4, 9.5 | 11 of 11 | …3734, `keys` |
| [`the-mainboards-bus`](the-mainboards-bus.txt) | KI-265 | 9 of 9 | …3734, `crashes-guards` |
| [`the-menus-of-a-right-click-look-again`](the-menus-of-a-right-click-look-again.txt) | D-580 | 13 of 14. The start menu had not opened yet when the case typed. Repaired, [again](the-menus-of-a-right-click-menus-again.txt) | …1508, `look-again` |
| [`the-menus-of-a-right-click-menus-again`](the-menus-of-a-right-click-menus-again.txt) | D-580 | 15 of 15 | …0457, `menus-again` |
| [`the-menus-of-a-right-click`](the-menus-of-a-right-click.txt) | D-580 | 13 of 14. The case read the clipboard at an address that is not there | …2906, `look-34` |
| [`the-networks-services-keep-only-what-they-use`](the-networks-services-keep-only-what-they-use.txt) | KI-352 | 32 of 32 | …3734, `crashes-guards` |
| [`the-notices-of-the-look`](the-notices-of-the-look.txt) | D-515 | 22 of 22 | …2906, `look-12` |
| [`the-older-version-from-the-third-line`](the-older-version-from-the-third-line.txt) | 12.9, KI-490, D-430 | 34 of 34 | …3734, `up-older-2` |
| [`the-older-version-once-after-the-days-update`](the-older-version-once-after-the-days-update.txt) | KI-490 | 12 of 12 | …3734, `up-older-2` |
| [`the-older-version-once-and-the-daily-update`](the-older-version-once-and-the-daily-update.txt) | 12.9, KI-490, D-430 | 36 of 36 | …2911, `up-older` |
| [`the-older-version-once-with-an-added-package`](the-older-version-once-with-an-added-package.txt) | 12.9, KI-490, D-430 | 27 of 27 | …3734, `up-older-2` |
| [`the-password-of-a-network-look-again`](the-password-of-a-network-look-again.txt) | D-561 | 10 of 13. The windows are right ([D-561](../../../../docs/decisions.md#d-561)); the case took the name of KDE's own process for a word in them. Repaired, [again](the-password-of-a-network-menus-again.txt) | …1508, `look-again` |
| [`the-password-of-a-network-menus-again`](the-password-of-a-network-menus-again.txt) | D-561 | 13 of 13 | …0457, `menus-again` |
| [`the-password-of-a-network`](the-password-of-a-network.txt) | D-561 | 7 of 13. First run on a whole PC (KI-477). The case pressed "Wi-Fi"; with a cable in, the line is "Network" | …2906, `look-34` |
| [`the-picture-of-the-start`](the-picture-of-the-start.txt) | D-525 | 30 of 30 | …2911, `starts` |
| [`the-registry-answers-with-old-or-wrong-data`](the-registry-answers-with-old-or-wrong-data.txt) | 9.8, 9.1 | 19 of 19 | …3734, `keys` |
| [`the-report-of-a-crash-hangs`](the-report-of-a-crash-hangs.txt) | 12.1, D-250 | 17 of 17 | …3734, `crashes-guards` |
| [`the-settings-that-are-on-by-default`](the-settings-that-are-on-by-default.txt) | D-550, D-551, D-552 | 18 of 18 | …3308, `from-0110-tweaks` |
| [`the-ship-of-theseus`](the-ship-of-theseus.txt) | 11.2 | 12 of 12 | …2911, `up-tuesday` |
| [`the-sign-in-and-the-lock`](the-sign-in-and-the-lock.txt) | D-510, D-512 | 31 of 31 | …3734, `sign-in-1` |
| [`the-sign-in-with-two-graphics-cards`](the-sign-in-with-two-graphics-cards.txt) | D-510 | 2 of 2 | …2906, `sign-in-23` |
| [`the-sign-in-with-two-screens`](the-sign-in-with-two-screens.txt) | D-510 | 2 of 2 | …2906, `sign-in-23` |
| [`the-small-windows-of-the-bar-bar-again`](the-small-windows-of-the-bar-bar-again.txt) | D-516 | 24 of 25. KI-259: the first line that is chosen right after a password was copied does not arrive. Without a password it does | …0457, `bar-again` |
| [`the-small-windows-of-the-bar-look-again`](the-small-windows-of-the-bar-look-again.txt) | D-516 | 21 of 23. Right after a password was copied, the first line that is chosen from the clipboard's list does not arrive: KI-259. The emoji window had closed; the case looked for the process. [Again](the-small-windows-of-the-bar-bar-again.txt) | …1508, `look-again` |
| [`the-small-windows-of-the-bar`](the-small-windows-of-the-bar.txt) | D-516 | 17 of 23. First run on a whole PC (KI-477). The pictures show each window; the case expected other names, a picture in the clipboard and a louder song | …2906, `look-34` |
| [`the-stick-is-pulled-out`](the-stick-is-pulled-out.txt) | 3.3 | 12 of 12 | …2911, `installs-1` |
| [`the-system-says-its-own-name`](the-system-says-its-own-name.txt) | KI-16, D-420 | 8 of 8 | …2911, `starts` |
| [`the-three-keys-on-a-second-keyboard`](the-three-keys-on-a-second-keyboard.txt) | 12.2, D-290 | 16 of 16 | …3734, `crashes-guards` |
| [`the-version-with-new-keys-is-withdrawn`](the-version-with-new-keys-is-withdrawn.txt) | 9.15 | 17 of 17 | …3734, `keys` |
| [`the-wallet-and-the-sign-in`](the-wallet-and-the-sign-in.txt) | D-514 | 16 of 16 | …3734, `sign-in-1` |
| [`the-way-back-and-a-game-that-asks-for-more`](the-way-back-and-a-game-that-asks-for-more.txt) | 13.1, D-131, D-176 | 36 of 36 | …2911, `from-0110` |
| [`the-windows-of-the-look`](the-windows-of-the-look.txt) | D-505 | 27 of 27 | …2906, `look-12` |
| [`the-worst-possible-tuesday`](the-worst-possible-tuesday.txt) | 11.4 | 45 of 45 | …2911, `up-tuesday` |
| [`three-updaters-at-once`](three-updaters-at-once.txt) | 2.4 | 4 of 4 | …2911, `up-back` |
| [`to-the-other-edition-with-an-update-pending`](to-the-other-edition-with-an-update-pending.txt) | 2.10 | 7 of 7 | …2906, `from-other-edition` |
| [`two-equal-disks`](two-equal-disks.txt) | 3.1 | 13 of 13 | …2911, `installs-1` |
| [`two-games-ask-the-chip-at-once`](two-games-ask-the-chip-at-once.txt) | 13.4, D-374, KI-414 | 23 of 23 | …3734, `proof` |
| [`two-identical-computers`](two-identical-computers.txt) | 11.3 | 25 of 25 | …3734, `proof` |
| [`two-installations-of-one-version`](two-installations-of-one-version.txt) | 13.1, KI-416, D-376 | 20 of 20 | …2911, `up-older` |
| [`typing-japanese-korean-and-chinese-words`](typing-japanese-korean-and-chinese-words.txt) | D-532 | 10 of 10 | …4848, `words` |
| [`typing-japanese-korean-and-chinese`](typing-japanese-korean-and-chinese.txt) | D-532 | 7 of 8. As on 2026-12-28 (KI-477): Korean stayed Latin letters. Japanese and Chinese can be typed | …2906, `look-12` |
| [`typing-with-a-finger`](typing-with-a-finger.txt) | D-516 | 12 of 12 | …2906, `look-34` |
| [`weeks-without-an-update`](weeks-without-an-update.txt) | 2.8, D-387 | 24 of 24 | …3734, `up-older-2` |
| [`what-a-player-is-told-when-a-game-closes`](what-a-player-is-told-when-a-game-closes.txt) | 12.7, D-385 | 11 of 11 | …2906, `look-34` |
| [`what-a-program-can-make-the-kernel-load`](what-a-program-can-make-the-kernel-load.txt) | KI-261 | 27 of 27 | …3734, `crashes-guards` |
| [`what-another-computer-reaches`](what-another-computer-reaches.txt) | KI-269 | 7 of 7 | …3734, `crashes-guards` |
| [`what-root-does-without-a-password`](what-root-does-without-a-password.txt) | KI-266 | 24 of 24 | …3734, `crashes-guards` |
| [`windows-games-and-the-guard-of-the-memory`](windows-games-and-the-guard-of-the-memory.txt) | KI-385 | 4 of 4 | …2906, `sleeps-memory` |
| [`wrong-clocks`](wrong-clocks.txt) | 1.10, 11.1, 11.5 | 13 of 13 | …2911, `up-tuesday` |
| [`zombie-update`](zombie-update.txt) | 2.11, 11.6 | 11 of 11 | …2911, `up-packages` |

## Cases that did not run again

29 cases had passed between 2026-12-22 and 2026-12-29 on earlier builds with the same base and kernel, and the files of TGOS that they are about are the same in this build (compared without their comments). A repeat would have tried the same files again.
The seven days without a restart are not repeated on the version either ([rule 5](../../../../docs/release-criteria-0.9.md#when-testing-ends)).

| Case | Row of the list | Last passed | Record |
|---|---|---|---|
| `a-driver-that-hands-out-the-processor` | KI-212 | 2026-12-29 | [output](../../../fixes/missing-words/vm/joined-build.txt) |
| `a-long-shortage-ends-an-app-and-not-the-desktop` | KI-561 | 2026-12-29 | [output](../../../fixes/oomd-only-apps/selinux/lab-run-52410131432.txt) |
| `a-network-folder-that-is-not-there` | 5.15 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/a-network-folder-that-is-not-there.txt) |
| `a-new-grub-with-the-update` | KI-275 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/a-new-grub-with-the-update.txt) |
| `a-new-grub-with-the-update-and-the-2011-certificates` | KI-275, KI-260 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/a-new-grub-with-the-update-and-the-2011-certificates.txt) |
| `a-start-with-single-files-without-fs-verity` | KI-232 | 2026-12-23 | [output](../../../fixes/zram-wait/single-files.txt) |
| `a-usb-hub-goes` | 3.10 | 2026-12-23 | [output](../../0.1.10/cases/release-build/a-usb-hub-goes.txt) |
| `a-virtual-display-is-not-on-the-network` | KI-347 | 2026-12-23 | [output](../../../fixes/virtual-display/vm/this-build.txt) |
| `a-wifi-network-without-a-password` | 13.8, KI-310 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/a-wifi-network-without-a-password.txt) |
| `an-error-that-the-kernel-survives` | 12.1, D-250 | 2026-12-24 | [output](../../../error-messages/vm/an-error-that-the-kernel-survives.txt) |
| `an-open-network-with-the-name-of-the-one-at-home` | 13.8, KI-310, D-262 | 2026-12-24 | [output](../../../together/vm/an-open-network-with-the-name-of-the-one-at-home.txt) |
| `another-language` | 5.4 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/another-language.txt) |
| `another-network-card-in-the-middle` | 2.9 | 2026-12-23 | [output](../../0.1.10/cases/release-build/another-network-card-in-the-middle.txt) |
| `homebrews-folder-is-run-only-for-its-owner` | KI-324 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/homebrews-folder-is-run-only-for-its-owner.txt) |
| `hours-at-the-boot-menu` | 11.7 | 2026-12-23 | [output](../../../edge-cases-1.0/vm/hours-at-the-boot-menu.txt) |
| `hours-at-the-login-screen` | 11.7 | 2026-12-23 | [output](../../../edge-cases-1.0/vm/hours-at-the-login-screen.txt) |
| `hours-at-the-screen-for-the-key` | 11.7 | 2026-12-23 | [output](../../../edge-cases-1.0/vm/hours-at-the-screen-for-the-key.txt) |
| `kernel-parts-that-no-game-needs` | 12.8, KI-313, KI-380 | 2026-12-29 | [output](../../../fixes/missing-words/vm/joined-build.txt) |
| `memory-of-games` | KI-385 | 2026-12-29 | [output](../../../fixes/missing-words/vm/joined-build.txt) |
| `networks-that-people-use` | 12.8, KI-261 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/networks-that-people-use.txt) |
| `programs-that-read-each-other` | KI-213 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/programs-that-read-each-other.txt) |
| `sleep-while-a-flatpak-is-installed` | 5.7 | 2026-12-23 | [output](../../0.1.10/cases/release-build/sleep-while-a-flatpak-is-installed.txt) |
| `starts-until-one-waits` | KI-232 | 2026-12-22 | [output](../../../edge-cases-1.0/vm/starts-until-one-waits-2.txt) |
| `the-memory-changes` | 3.8, 3.11 | 2026-12-23 | [output](../../0.1.10/cases/release-build/the-memory-changes.txt) |
| `the-sound-devices-go` | 5.10 | 2026-12-24 | [output](../../../fixes/lab-checks/vm/the-sound-devices-go.txt) |
| `twelve-more-disks` | 3.12 | 2026-12-23 | [output](../../0.1.10/cases/release-build/twelve-more-disks.txt) |
| `two-controllers-with-the-same-ids` | 5.11 | 2026-12-24 | [output](../../../fixes/controllers-with-keys/vm/first-run.txt) |
| `two-protons-at-once` | 4.10 | 2026-12-23 | [output](../../../edge-cases-1.0/vm/two-protons-at-once.txt) |
| `what-programs-get-of-virtual-machines` | KI-214 | 2026-12-24 | [output](../../../fixes/virtual-machine-devices/vm/the-way-back.txt) |

## The runs

| Run | What |
|---|---|
| [52466902911](https://github.com/mattgrass2001-bit/tgos/actions/runs/52466902911) | the first ten machines: installing, starting, updating, and the way back |
| [52468813734](https://github.com/mattgrass2001-bit/tgos/actions/runs/52468813734) | the next ten: the update keys, signing in, the proof of a start, passwords and devices of a locked PC |
| [52478882906](https://github.com/mattgrass2001-bit/tgos/actions/runs/52478882906) | the last ten: the look, sleep and memory, 100 ordinary starts, 40 of the restarts around an update |
| [52495613308](https://github.com/mattgrass2001-bit/tgos/actions/runs/52495613308) | 60 more restarts around an update, the shutdown after a way back 20 times, and the first repaired cases |
| [52495909306](https://github.com/mattgrass2001-bit/tgos/actions/runs/52495909306) | the sign-in page on a full disk, 60 more starts |
| [52496696045](https://github.com/mattgrass2001-bit/tgos/actions/runs/52496696045) | cards and docks again, and 0.1.10 beside it |
| [52509091508](https://github.com/mattgrass2001-bit/tgos/actions/runs/52509091508) | the look's cases and the short memory again |
| [52509232988](https://github.com/mattgrass2001-bit/tgos/actions/runs/52509232988) | a card that comes back at once, on the candidate and on 0.1.10 |
| [52515013684](https://github.com/mattgrass2001-bit/tgos/actions/runs/52515013684) | four cases that came to `dev` after the list was made |
| [52516174848](https://github.com/mattgrass2001-bit/tgos/actions/runs/52516174848) | the everyday programs, typing, packages and cards after repairs |
| [52523300457](https://github.com/mattgrass2001-bit/tgos/actions/runs/52523300457) | the look's last cases; cards and the short memory on the candidate and on 0.1.10 |
| [52533019874](https://github.com/mattgrass2001-bit/tgos/actions/runs/52533019874) | Bluetooth and cards again |
| [52541329730](https://github.com/mattgrass2001-bit/tgos/actions/runs/52541329730) | cards with everything that udev writes, and the short memory without the real Steam |
| [52548676611](https://github.com/mattgrass2001-bit/tgos/actions/runs/52548676611) | cards beside FUSE mounts, on the candidate and on 0.1.10 |
| [52496923291](https://github.com/mattgrass2001-bit/tgos/actions/runs/52496923291) | five hours without a restart |

## What this does not show

A real PC, a graphics card, a real TPM, real cards and docks, and games. [The list for 1.0](../../../../docs/release-criteria-1.0.md) has those.
