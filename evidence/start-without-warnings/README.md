# A start without warnings (E-750 to E-752)

What a PC with TGOS complains about at a start when nothing is wrong with it: on the dashboard, and in the log of the start. Decisions: [D-380](../../docs/decisions.md#d-380), [D-381](../../docs/decisions.md#d-381), [D-382](../../docs/decisions.md#d-382), [D-383](../../docs/decisions.md#d-383), [D-384](../../docs/decisions.md#d-384).

## The dashboard

The first start of 0.1.10 on the development PC (2026-12-23, PHYSICAL, [record](../M5/0.1.10/real-pc/)) met every requirement: all 15 checks that count passed. The page still showed three notes. We ran the code for 0.9 on that start's status (UNIT) and looked for the cause of each note.

| Note | Cause | With 0.9 |
|---|---|---|
| K-11, red: which system files were started is not proven | No published initrd has the mark that K-11 asks for: it measures the files, but somebody with root's rights can prepare a start that puts other files over the measured ones ([KI-314](../../docs/known-issues.md)). It holds for every PC | `unknown` and no failure (D-380). Grey in the Advanced view; the simple view does not name it. Any other problem of K-11 is red as before |
| K-13, question mark: the settings recorded at the start | The same missing mark | Passes: since [D-331](../../docs/decisions.md#d-331) it needs only an initrd that writes the record |
| SB-5, warning: fixes of the boot loader | The PC still started with the older GRUB. The newer one was already written, and the next start uses it ([D-230](../../docs/decisions.md#d-230)) | Gone after the next restart (not seen yet on that PC) |
| K-14, new in 0.9: changed settings | The same missing mark as K-11 | Grey in the Advanced view; the simple view does not name it. That holds with changed settings too, until an initrd has the mark: only the technical details say how many of which kind, and `/run/tgos-settings/changed` names them |
| K-15, new in 0.9: fixes of the kernel | A newer Linux comes out every few days, and Bazzite and TGOS need some time | A calm grey line for the first 30 days, then a warning (D-381) |
| K-11, warning: the files are not sealed yet. Seen on the virtual PC below, a new installation | TGOS seals its files (fs-verity) by itself, beginning two minutes into a start, and the next start uses the seal | A calm grey line while the seal is on its way; a warning when it was there before the start and was not used, when TGOS tried in this start and could not, or when a version waits for longer than three days (D-383) |

[Pictures and all sentences](../simple-dashboard/README.md) of the simple view.

## The log of a start

We read every line with the level "warning" or worse, for two PCs on which nothing was wrong: at the end no service of the system or of the person was in the failed state on either.

| Start | Level | Lines | Critical, errors, warnings |
|---|---|---|---|
| The development PC with 0.1.10, the first ten minutes, 2026-12-23 | PHYSICAL (the log itself is private and not kept here) | 531, with 57 causes | 3, 194, 334 |
| A virtual PC with the developer build `dev-g2f6bb7a`, freshly installed, until a minute after the login, 2026-12-24 ([list](vm-before.txt)) | VIRTUAL, run 51538909902 | 211 | 1, 58, 152 |
| The same with the repairs below, an image built from the branch (commit `248b1ddb`), 2026-12-24 ([list](vm-after.txt)) | VIRTUAL, run 51554350198 | 129 | 0, 2, 127 |

Of the 211 lines of the virtual PC the repairs ended all 75 that they can end there; the two about the language `"C"` need a new installer (below). The number of the others changes a little from start to start (an earlier start with the repairs wrote 128).

Whose the 531 lines of the development PC were: 233 came from programs and a theme that were installed there by hand, 126 from TGOS or from something in its base that TGOS could repair, and 172 from KDE, the kernel, the BIOS, or a protection at work (58 of them from `sudo` calls, mostly our own while we looked).
Of the 126 the repairs below end 104, two more only on a new installation, and one was repaired on `dev` before ([D-244](../../docs/decisions.md#d-244)).

### What TGOS repairs (D-384)

| Lines on the development PC | In the virtual PC | What the log said | Cause | Repair |
|---|---|---|---|---|
| 62 | 62 | `Failed to resolve group 'disk'` and others, `Failed to parse ACL` | The initramfs had no `/etc/nsswitch.conf`: Bazzite's own, and since 0.1.9 also the one that TGOS builds. So udev and `systemd-tmpfiles` did not find the groups that stand in `/usr/lib/group` | `99tgos-pin/tgos-nsswitch.conf` |
| 32 | 5 | `input-remapper-control --command autoload ... failed` | Bazzite's rule runs it for every input device, at a start before its service is there. There is nothing to load before somebody logs in, and the login loads the key maps | The rule runs it only while the service is there, which makes a file in `/run` for that |
| 1, then every ten minutes | - | `Error updating SMART data ... Operation not permitted` | Protected Gaming Mode lets no program read the health of SATA disks ([KI-34](../../docs/known-issues.md)); TGOS reads it once at every start, before that | `61-tgos-disk-health.rules` tells udisks not to ask, in that mode only |
| 3 | 3 | `"/home" already exists and is not a directory`, the same for `/srv` and `/root` | They are links into `/var` on this kind of system | The three lines are gone from `tmpfiles.d` |
| 1 | 1 | `fchmod() of / failed: Read-only file system` | `/` cannot be changed | The line is gone from `tmpfiles.d` |
| 1 | 1 | `Couldn't write 'bbr'` | Bazzite's network setting was also tried in the initramfs, which lacks the module; the system sets it later | The line is gone from the initramfs's copy only |
| 1 | - | `Conflict with earlier configuration for group 'plugdev'` | Two files, one with the group's number and one without | The same number in both |
| 1 | 1 | `lm_sensors.service: Referenced but unset environment variable` | Two words that nobody has to set | They are set, and empty |
| 2 | 2 | `No limit for Set-Printer-Attributes` | CUPS's settings lack a word, and CUPS then takes the limits that we wrote down now | `cupsd.conf` |
| 2 | 2 | `Detected locale "C"` | KDE's login screen reads the quotes in `/etc/locale.conf` as a part of the language's name (plasma-login-manager 6.8.4, `src/auth/Auth.cpp`) | The installer writes the line without them **[UNTESTED]**. An installed PC keeps the line until the quotes are taken out ([KI-420](../../docs/known-issues.md) has the command); to set the same language again does not do it. The lab's own installation has the quotes, too |

At the login of the virtual PC a notice of Bazzite's stood on the desktop ([picture](dashboard-before.png)): it had taken Fcitx5 out of its image, for people who write Chinese, Japanese or Korean with it. It came at every login of everybody until they pressed a button. Now it comes only to a person whose folder holds settings of Fcitx5, and the virtual PC with the repairs shows none ([picture](dashboard-after.png)).

### What stays, and why

- **The kernel and the BIOS** (some ten lines): the BIOS describes a timer, a power button or a card's power saving in a way that Linux does not use, or the processor lacks something. The kernel says so once. Nothing on the PC is broken by it, and only a new BIOS or kernel changes it.
- **Protections at work:** `Lockdown: ... is restricted` and `lockdown_is_locked_down: ... suppressed` say that the kernel refused a program something. Without them nobody could see it.
- **Home areas:** `couldn't list homed users`, three lines. `accounts-daemon` asks for systemd's home areas, which are off until somebody makes one ([D-266](../../docs/decisions.md#d-266)). A filter could hide the line, but it would hide it on the day when home areas are used and broken, too.
- **KDE and Fedora's programs** (most of the rest): notes for developers, functions of laptops that a desktop PC does not have, key names that the keyboard library does not know yet. They come from inside those programs. Two of KDE's helpers end with an error on the virtual PC and are gone after it: one when the login screen closes, one of the splash screen about a minute after the login.
- **Not repaired here, although it could be done** (19 lines on the development PC): the heat control for laptops (`thermald`) starts on a desktop PC, finds nothing to do and ends, 8 lines; a system extension that brings a folder `/usr/local/bin` of its own hides the link behind which seven other folders would be made; Fedora's installer named the
  router as the source of the time twice, 2 lines; Bazzite's program for televisions fails once for a Bluetooth device on a PC without such a connection; and a chip's driver in the initramfs works without its faster helper. Each needs a test on hardware that we do not have, or would take a folder or a setting away that another PC needs.

The case `a-start-without-warnings` of `lab/edge-cases.py` reads the log of such a start in every full pass from now on: it fails when one of the repaired lines comes back, when the kernel or a service says an error that nobody has read (`lab/startlog.py` has the list), when the dashboard warns of something, and when a notice of Bazzite's waits on the desktop.

## How long a repair takes

The day of each version of Linux is the one on kernel.org's page. The image is the first of Bazzite's stable images that has this version or a newer one, by the label `ostree.linux` in GitHub's registry (`ghcr.io/ublue-os/bazzite`), read on 2026-12-24. `stable-44.20260921` is the oldest stable image that is still there, so 7.2.4 may have come sooner than the table says.

| Linux | Came out | First stable Bazzite image with it or a newer one | Days |
|---|---|---|---|
| 7.2.4 | 2026-09-07 | `stable-44.20260921` | 14 |
| 7.2.5 | 2026-09-11 | `stable-44.20260928` | 17 |
| 7.2.6 | 2026-09-14 | `stable-44.20260928` | 14 |
| 7.2.7 | 2026-09-21 | `stable-44.20260928` | 7 |
| 7.2.8 | 2026-09-25 | `stable-44.20261006` | 11 |
| 7.2.9 | 2026-10-03 | `stable-44.20261012` | 9 |
| 7.2.10 | 2026-10-11 | `stable-44.20261026` | 15 |
| 7.2.11 | 2026-10-15 | `stable-44.20261026` | 11 |
| 7.2.12 | 2026-10-21 | `stable-45.20261103` | 13 |
| 7.2.13 | 2026-10-26 | `stable-45.20261103` | 8 |
| 7.2.14 | 2026-10-30 | `stable-45.20261103` | 4 |
| 7.2.15 | 2026-11-01 | `stable-45.20261103` | 2 |
| 7.3 | 2026-10-19 | `stable-45.20261111` | 23 |
| 7.3.1 | 2026-10-30 | `stable-45.20261111` | 12 |
| 7.3.2 | 2026-11-06 | `stable-45.20261111` | 5 |
| 7.3.3 | 2026-11-06 | `stable-45.20261111` | 5 |
| 7.3.4 | 2026-11-10 | `stable-45.20261115` | 5 |
| 7.3.5 | 2026-11-17 | `stable-45.20261123.1` | 6 |
| 7.3.6 | 2026-11-23 | `stable-45.20261203` | 10 |
| 7.3.7 | 2026-11-30 | `stable-45.20261216` | 16 |
| 7.3.8 | 2026-12-06 | `stable-45.20261216` | 10 |
| 7.3.9 | 2026-12-14 | `stable-45.20261217` | 3 |

7.3.10 (2026-12-19), 7.4 (2026-12-21) and 7.3.11 (2026-12-23) were in no stable image yet. The last versions of the series 7.0, 7.1 and 7.2 came 13, 16 and 13 days after the first version of the next series.
