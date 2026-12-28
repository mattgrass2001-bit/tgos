# Edge cases for 1.0 (E-350 to E-356, D-175 to D-177)

On 2026-12-22 a list of about 145 edge cases was set that TGOS has to pass before 1.0; since 2026-12-23 most of them are required for 0.9 ([D-199](../../docs/decisions.md#d-199)). The list, the state of each case and the
release criteria are in [docs/release-criteria-0.9.md](../../docs/release-criteria-0.9.md). This page holds what was tried without a whole PC. What ran on a
whole PC in a VM, on GitHub's machines, is in [vm/](vm/README.md).

Level: **UNIT**, with two parts that are **VIRTUAL** (the real GRUB, and the disk password's prompt, both in QEMU without KVM). No TGOS system
was started for this record, and nothing ran on a PC.

## What was found and fixed

| Issue | Fault | Found by |
|---|---|---|
| KI-200 | A result from the reader's future counted as valid: a clock that had gone back to 2001, or a verifier ten years ahead | cases 6.12, 8.5, 11.5 |
| KI-201 | The verifier's sessions followed the wall clock | 7.11, 8.5 |
| KI-202 | A verifier with a full disk ended the connection, or gave a result that stood in no record | 8.7 |
| KI-203 | A silent certificate service of the TPM's maker ended the attestation at the service's time limit, without a word | 6.9 |
| KI-204 | A result stayed current while its TPM no longer answered; a busy TPM was asked once | 6.1, 6.8 |
| KI-205 | An open window of the dashboard never looked again: a result that had expired stayed "valid, 25 s left" | 7.5, 8.2 |
| KI-206 | Nothing was checked again after a sleep | 7.3 |
| KI-207 | A power loss in the start that came back from a broken update brought the broken version back, for good | 1.1 |
| KI-208 | A session that ended with a power loss left no count, so a system damaged by it was started again and again | 1.1, 1.7 |
| KI-209 | Four starts switched off early on a PC with one version ended in the firmware's settings, at every start from then on | 1.12 |
| KI-225 | A damaged GRUB environment stayed damaged, and nothing was counted anymore | review |
| KI-226 | Seven of TGOS's programs stopped in the middle of their work when the journal was gone | 7.14 |
| KI-227 | A single version that fails greenboot's check ended in the firmware's settings at every start, also in 0.1.8; an update that never starts held a PC on which no version passes | review of pull request 216 |
| KI-228 | On every protected start of `dev` Bazzite's graphics card manager was started again every few seconds | the virtual PC |
| KI-229 | On a disk with no free block KDE's compositor crashed on its own cache file: no login screen, no desktop, a black screen, also in 0.1.8 | 5.8 |

## What was tried

| Row | What | Result |
|---|---|---|
| E-350 | `tests/test_edge_attestation.py`: the real agent, verifier (HTTP) and software TPMs in the cases of sections 6, 7, 8 and 11. `tests/test_edge_units.py`: clocks, a full disk, a silent TPM. [versions_and_load.py](tools/versions_and_load.py): TGOS 0.1.6, 0.1.7, 0.1.8 and this tree as agent and verifier in all pairs ([output](out/versions.txt)) | all as wanted |
| E-351 | [open_window.py](tools/open_window.py): the dashboard's window with the real GTK stays open while its result expires, its snapshot grows old and a new one arrives ([before](out/open-window-old.txt), [now](out/open-window-new.txt)). [after_sleep.sh](tools/after_sleep.sh): the real systemd and the real unit around four kinds of sleep ([before](out/after-sleep-old.txt), [now](out/after-sleep-new.txt)). [thirty_dashboards.sh](tools/thirty_dashboards.sh): 30 starts at once ([output](out/thirty-dashboards.txt)) | the window tells the truth within 10 s; one check after each sleep; one window |
| E-352 | [recovery_walk.py](tools/recovery_walk.py): every order of power losses before each single write, broken versions, choices in the menu, `back`, a second entry of the same image and a full `/boot`, around the real `tgos-failed-updates` ([before](out/recovery-walk-old.txt), [with D-176](out/recovery-walk-216.txt), the first 31 cases) | before: 665 of 19,272 states never left a broken version. With D-176: 4 of 19,676, all from a power loss between the two writes of `ujust tgos-updates back`; from every other state at most 6 starts. Since E-357 none (see [below](#a-pc-on-which-no-version-passes-the-check)) |
| | [grub_real.py](tools/grub_real.py): the simulation's GRUB against the base's own GRUB, menu file and kernel in QEMU ([output](out/grub-real.txt)) | see [below](#the-real-grub) |
| | [histories_d176.py](tools/histories_d176.py): E-314's random histories with extra packages, pins and three versions ([output](out/histories.txt)) | the same kinds of history are left as before D-176 |
| | [hibernation_cache.sh](tools/hibernation_cache.sh): what a woken kernel reads of a file that GRUB changed meanwhile ([output](out/hibernation-cache.txt)) | the old value, until `read_afresh` |
| | [faults.py](tools/faults.py): 80 faults, one at a time, in the program and its units ([output](out/faults.txt)) | all found. The first runs of the versions of the program missed seven, and each of the seven got a test |
| | Two independent reviews that ran the program, and the release review: [review.md](review.md) | seven findings, six and one, all handled |
| E-353 | [password_prompt.py](tools/password_prompt.py): TGOS's own kernel and initramfs wait at the disk password ([a minute](out/password-prompt-short.txt), [90 minutes](out/password-prompt.txt), [twelve hours](out/password-prompt-12-hours.txt), E-427) | see [below](#the-disk-passwords-prompt) |
| E-354 | Everyday cases: [names.sh](tools/names.sh), user names and home folders with accents, spaces and other scripts ([output](out/names.txt)). [timezone.sh](tools/timezone.sh), a new time zone while the daily update is scheduled, with the image's own systemd ([output](out/timezone.txt)). [older_reads_newer.py](tools/older_reads_newer.py), what older versions read of the files that this one writes ([output](out/older-reads-newer.txt)). [released_files.py](tools/released_files.py), a search of both published 0.1.8 images for keys, tokens and lab settings ([output](out/released-files-0.1.8.txt)). Programs without a journal: `tests/test_edge_units.py` | as wanted; the programs without a journal after KI-226 |
| E-355 | [key_changes.py](tools/key_changes.py): a lost, a revoked and twice changed update keys, and a registry that answers with old, foreign or cut data, with test keys ([output](out/key-changes.txt)) | see [below](#changed-update-keys) |
| E-356 | The same walk with PCs on which no version passes the check ([with D-176](out/recovery-walk-216.txt), [now](out/recovery-walk-new.txt)); [greenboot_at_rest.sh](tools/greenboot_at_rest.sh), the base's own greenboot with a failing check at each count ([output](out/greenboot-at-rest.txt)); [grub_real.py](tools/grub_real.py) with counts of -2 and -3 ([output](out/grub-real-at-rest.txt)) | see [below](#a-pc-on-which-no-version-passes-the-check) |
| E-357 | The same walk with 27 more cases, 24 of them without any choice in the boot menu, after the review of E-356 ([now](out/recovery-walk-new.txt)) | five more orders of failures were found and fixed; none of 97,694 states is stuck. See [below](#a-pc-on-which-no-version-passes-the-check) |
| E-358 | A whole virtual PC with `dev` in the cloud container, without KVM; Bazzite's graphics card manager with and without tracefs ([output](out/cardwire-tracefs.txt)) | a fault that every protected start of `dev` had (KI-228), fixed. See [below](#the-virtual-pc-in-the-cloud) |
| E-359 | [desktops.sh](tools/desktops.sh): two Plasma desktops of the image at once, and KWin killed three times behind full-screen programs ([output](out/desktops.txt)) | all as wanted. See [below](#two-desktops-and-a-compositor-that-ends) |
| E-360 | [full_home.sh](tools/full_home.sh): Plasma with a home folder on a btrfs that has no free block ([before](out/full-home-before.txt), [now](out/full-home.txt)); [full_login_screen.sh](tools/full_login_screen.sh): the login screen on such a disk ([output](out/full-login-screen.txt)) | a fault of every version (KI-229), fixed. See [below](#a-full-home-folder) |
| E-361 | [keyboard_prompt.py](tools/keyboard_prompt.py): the disk password on a German, a French and an American keyboard, in Plymouth's picture and as text ([output](out/keyboard-prompt.txt)) | the password opens the disk each time; the wrong layout's keys do not |

**On the code before.** 64 of the 119 new tests that can be loaded there fail, and `tests/test_edge_units.py` asks for names that did not exist
([list](old-code/dev-before.txt)). Of the tests for the seven programs without a journal, 14 of 16 fail. The tests that came with the review fail on
the program as it was at the review ([list](old-code/before-the-review.txt)).

### The real GRUB

240 states of GRUB's environment: one or two entries, a first entry that starts or cannot be loaded, every value of the count, `boot_success` and
`fallback`, and greenboot's fragment with and without a line end. Each was started once. The simulation gives the same entry and the
same environment in all 240 ([output](out/grub-real.txt), two runs).

The first run differed in 29 of 240: 26 times the simulation said "menu" where the real GRUB starts the only other entry, the firmware's settings
(the simulation was corrected, and the walk run again), and three starts did not finish within 45 s.

### The disk password's prompt

TGOS's own kernel and initramfs, started in QEMU with a small encrypted disk, asked for the password, waited, took it, and mounted the file system behind it
5 s later. In the first run the prompt waited for a little over a minute ([output](out/password-prompt-short.txt)), in the second for 90 minutes
([output](out/password-prompt.txt)), in the third for twelve hours (E-427, [output](out/password-prompt-12-hours.txt)). In all three the job that waits for the password has no time limit on the console. The limit of 1 min 31 s that the second output
shows is of the job that waited for the encrypted disk itself, before the prompt.

GRUB's count goes down once, before the prompt, and nothing behind the prompt has a time limit. So a prompt that waits for hours is one start, and
does not bring the previous version.

### A PC on which no version passes the check

greenboot's check fails, but the desktop works. That can be a check of the person's own, or a fault of the PC. Before, a PC with a single version, as
after an installation, restarted three times, was usable once, and opened the firmware's settings at every start from then on: greenboot
leaves its ended count, GRUB starts the second entry, and that is "UEFI Firmware Settings" (KI-227). This is so in 0.1.8 as well.

Now the count is set to -2 after the first failed check. The base's GRUB starts the first entry then and counts on downward (96 starts, all as
simulated, VIRTUAL). The base's greenboot 0.16.6 takes every number below 1 for an ended count: it does not restart the PC, and a check that
passes removes the count (12 runs of the real program with stand-ins for `systemctl` and `bootc`, UNIT). An update that is loaded then gets
its own count.

The walk had 12 new cases for this. Before, 56 of 8,508 states in them were stuck, and none afterward.

**E-357: the review of that change, and what it led to.** Five more orders of failures ended in a PC that did not come back by itself:

- The running version worked and never starts again, and the older one fails the check. One damaged disk can cause both. GRUB then started the
  version that never starts, at every start.
- The boot menu was turned around, and the power went out before an ended count was cleared, with no note that says whose count it was. The second
  entry ran at every start, although the first one works.
- Neither greenboot nor bootc could name an update at the shutdown. It had no count, and one that never starts held the PC.
- A person took the older version at the last start of the running version's count, and that ended the count.
- The power went out between the two writes of `ujust tgos-updates back`: the 4 stuck states that D-176 had left.

All are fixed. The walk with 27 more cases and `--wide` ([output](out/recovery-walk-new.txt)): 97,694 states, **none of them stuck**, at most 15 starts
until the PC is back or at rest. In 71 states the PC stays with a version that fails the check although a good update is there: the person took just that version
in the boot menu before the update had its starts (limit (a) of [D-176](../../docs/decisions.md#d-176)). In the 24 cases without a choice
in the boot menu there is no such exception, and nothing is stuck either.

32 of the 80 faults of [faults.py](tools/faults.py) belong to these two changes ([output](out/faults.txt)).

### The virtual PC in the cloud

A disk with `dev` (built from 6b947a8b) was made with the image's own `bootc install` and started in QEMU without KVM, with OVMF, Secure Boot and a
software TPM, by the tools that are being written for updates and recovery. A start takes 6 to 10 minutes. The first one ended in Protected Gaming
Mode with `tgos status` at `met_on_virtual_tpm` (exit 3), 22 checks passed, and greenboot's check passed.

**What it showed (KI-228).** `cardwired.service`, Bazzite's graphics card manager, ended with "tracefs not found" at every try, 45 s after its first start and then
again and again: 10 times in 9 minutes on this slow PC. systemd starts it again 5 s after each end, without a limit. The cause is
[D-129](../../docs/decisions.md#d-129): TGOS's initramfs takes `CAP_SYS_RAWIO` from the system's first process, and systemd mounts tracefs only
while it has that capability itself. Neither `systemctl --failed` nor `systemctl is-system-running` nor greenboot's check says a word about such
a service, which is why the lab's earlier runs on `dev` did not show it.

With TGOS's drop-in, which asks for `CAP_SYS_ADMIN` instead, tracefs was mounted at the next start, the service started once and stayed, and
`tgos status` said the same as before ([output](out/cardwire-tracefs.txt)). The capability stays gone, debugfs and configfs stay unmounted, and only root
can enter the folder. The drop-in lay in `/etc` for this run; the image has it in `/usr/lib`.

[lab/edge-cases.py](../../lab/edge-cases.py) now fails a case when a service was started again more than twice.

### Two desktops, and a compositor that ends

The image's own systemd runs as the first process of a namespace in the cloud container, and two made-up accounts log in to Plasma the way the login
screen does it. There is no screen, no graphics card and no seat: KWin draws a virtual screen in software. The rest is what a PC starts at a login,
about 60 programs for each person, with TGOS's notices, `tgos-controller-activity` and the dashboard.

- **Two at once (5.5).** Both desktops, a full-screen program and the dashboard in each run side by side; no unit of TGOS fails and nothing is started
  again and again. When the first person logs out nothing of theirs is left, and the second desktop goes on.
- **The compositor ends (5.9).** KWin was ended with SIGSEGV, SIGKILL and SIGABRT. Another one was there after about 0.3 s, in the same session, with a
  panel. The second desktop kept its processes. The first desktop's X11 program ended ("X connection broken"), because its X server ends with KWin,
  and the dashboard, a GTK program, ended too. Both could be opened again. Windows games run through the same X server, so a game ends as well.

### A full home folder

The same way, with `/var/home` on a btrfs of 1 GB that is filled until not one block is free.

**Before (KI-229).** The panel or KWin crashed in the running desktop when the disk became full. At the next login KWin crashed 11 times in two seconds
and the session ended. A trace shows why: KWin maps `~/.cache/kwinsession.kcache` into memory and changes it. btrfs writes each change to a new
place, there is none, and the kernel ends the program with SIGBUS. The panel does the same with `plasma_theme_*.kcache`. KDE reserves the file's
room with `posix_fallocate`, which holds for the first write to each block only. KDE knows such crashes ([496245](https://bugs.kde.org/show_bug.cgi?id=496245),
[339829](https://bugs.kde.org/show_bug.cgi?id=339829)), and somebody met the black screen after the login
([496401](https://bugs.kde.org/show_bug.cgi?id=496401)).

**Now ([D-178](../../docs/decisions.md#d-178)).** `tgos-desktop-cache` gives the cache folder btrfs's attribute C, so these files are changed in place. The
running desktop goes on when the disk becomes full, and the next login opens it with no free block. The dashboard opens. `ujust tgos-tweaks` says that
nothing was changed and why. KDE's own settings cannot be changed until there is room. After a large file was deleted everything could be changed again.
Files that KDE writes anew at each login (the GTK colors) were empty while the disk was full and had their content after the next login.

**The login screen** runs the same compositor under an account of its own, with its cache in `/var/lib/plasmalogin`, which is on the same file system on
a PC. Without the change it did not open on the full disk (SIGBUS again), so a person would not even get to the login. With it, it opened twice. Its
own program was run (`startplasma-login-wayland`); plasmalogin around it needs a seat and was not.

**What this does not show.** No graphics card, no whole PC, and SELinux was off. The image's policy was read: it allows a login screen (`xdm_t`) and a
person's session (`unconfined_t`) to change the folder's attributes and to remove the files. In some of these sessions KDE's logout did nothing. A trace of one shows why:
systemd refused to end the session because `xdg-desktop-portal` was still starting ("Transaction for graphical-session.target/stop is
destructive"). Most likely it waited for `rtkit`, which can start no thread in this container. A person who logs out in the seconds in which a PC
starts its portal may meet the same; that was not tried. The tool then ends the session through systemd.

### Changed update keys

Each version ships two public keys, the main one and the spare. Two programs of the base asked a small registry for updates with the rule
and the keys that each version puts in place: skopeo, and bootc's own code for signed addresses. They agreed in all 21 situations
([output](out/key-changes.txt)), and all ended as the rule says:

- A version signed with the spare alone is accepted, and the next one after it too (9.4, 9.5).
- A revoked key is refused as soon as the next version runs. An update that it signed and that is loaded already still starts (9.6).
- **A PC that goes back to an older version trusts that version's keys again**, a revoked one too, as long as it runs (9.6).
- **A PC that was off during two changes of keys refuses the newest version.** By its number it still gets the version between, and from there the
  newest. A version that the old key signed as well is accepted by all (9.7).
- An older version is accepted when the PC trusts its key (KI-11), and refused when it does not. So are an image without its signature, with
  another version's signature, and with half a manifest (9.8).

What follows for a change of keys is [D-177](../../docs/decisions.md#d-177). No update was installed, and TGOS's own keys were not used.

### A start without the internet

Read in the pinned base (`/etc/greenboot/greenboot.conf`): the two checks of greenboot that need a network, `01_repository_dns_check.sh` and
`01_update_platforms_check.sh`, are switched off there (`DISABLED_HEALTHCHECKS`). So a PC without the internet passes greenboot's check, and its starts are
not counted as failed. It was not tried in a VM (`a-month-without-the-internet` in `lab/edge-cases.py`).

## Not shown

- **A real PC**; a whole one in a VM is in [vm/](vm/README.md). The simulation knows greenboot, bootc and rpm-ostree only from their sources and from recorded starts. A cut
  "before a write" is exact there; a real disk can also lose or tear a write.
- **A broken file system.** A power loss that damages files is only "this version does not start anymore" here.
- **Limits that stay**: they are listed in [D-176](../../docs/decisions.md#d-176).
- The random histories leave one kind of history in which `back` refuses, as before (E-314, [KI-180](../../docs/known-issues.md)), and one in
  which every version on the PC is broken: the model drew the number of an installed package twice and broke it the second time.
- Real TPMs. The attestation cases ran with software TPMs, and a verdict there is at best `met_on_virtual_tpm`.
