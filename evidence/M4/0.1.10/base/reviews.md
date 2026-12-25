# What was read in the rest of the new base (E-500)

2026-12-22. [README.md](README.md) compares the two bases with a script. Here is what six readers found in what changed: greenboot, the modules beside the kernel, Bazzite's own files,
the files that TGOS replaces or extends, the kernel's flaws after 7.3.9, and TGOS's known issues and drafts. Three others then tried to refute each finding. What did not hold is not here.
Everything was read, or tried with the base's own programs in a container (UNIT). No PC and no graphics card was used. The desktop base was unpacked; of the NVIDIA base only bootupd's records
and GRUB's folder were read, until the image checks built both.

## What had to change in TGOS

| Found | What TGOS does |
|---|---|
| bootupd's record names GRUB 2.12-83 in an image that carries 2.12-84, in both editions, so no PC would take the new one | The build has bootupd write it again: [KI-275](../../../../docs/known-issues.md), [D-230](../../../../docs/decisions.md#d-230), [bootupd-record.txt](bootupd-record.txt) ([how](tools/bootupd-record.sh)) |
| Two more programs run with root's rights for whoever starts them: a helper of the SPICE client that opens any USB device to the person at the screen, and Kerberos' `ksu` | Both lose the bit, and every such program is on a list now: [D-231](../../../../docs/decisions.md#d-231). The first build of the NVIDIA edition [stopped](https://github.com/mattgrass2001-bit/tgos/actions/runs/51117687072) at one that only this edition has, `Xorg.wrap`, which starts an X server for the person at the screen. It is in the base of 0.1.8 too, and is on the list now |
| The driver of HORI's truck wheel, 1.1.3 in place of 1.0.0, now makes a keyboard, and the driver's rule opens its node to every program. A virtual mouse, open in the same way, was in 1.0.0 already | A rule after it closes both. The build takes the setting `keymap`, which says what key a button types, out of the base's rule: [hori-nodes.txt](hori-nodes.txt) ([how](tools/hori-nodes.py)) |

## What a person may notice

| Change | Known issue, decision |
|---|---|
| Kernels from 7.3.7 on freeze right after GRUB on some ASUS boards for Ryzen. Read in the machine code of `quirk_usb_handoff_xhci`: the old kernel takes a USB controller over only where the firmware holds it, the new one always | [KI-276](../../../../docs/known-issues.md), [D-233](../../../../docs/decisions.md#d-233) |
| No driver for Fanatec wheels. The other 33 modules that come beside the kernel fit it, their signatures are valid with Universal Blue's key, and no other hardware number lost its driver | [KI-277](../../../../docs/known-issues.md) |
| The sound of HDMI and DisplayPort outputs stays awake, so TVs and receivers should no longer swallow the first seconds ([hdmi-sound.txt](hdmi-sound.txt)) | [D-232](../../../../docs/decisions.md#d-232) |
| Opening a disk image (ISO) from the file manager asks for an administrator's password: udisks 2.12.0 changed the answer for `loop-setup` from "yes" to "auth_admin_keep" | - |
| Bazzite's updater app is called "System Updater", shows TGOS's own image name, and has a switch that ends the daily update | KI-16 |
| KDE's settings page "Game Controller" is hidden: Bazzite's `kdeglobals` has `kcm_gamecontroller=false` | - |
| A new entry in Bazzite's Portal for FSR 4, and one for a program that manages mods. Both do something only when a person chooses them | - |
| Mesa 26.3.2. By its own notes it repairs the water in Far Cry 6 on Radeon RX 9000 cards and figures in Death Stranding 2 | KI-222 stays |
| By the kernel's own notes: FreeSync at more than 255 Hz, FreeSync with HDR in KDE, more controllers of GameSir, Hori, 8BitDo and Hyperkin | - |
| The false "FILE CORRUPTED!" lines in the log end | [KI-279](../../../../docs/known-issues.md) |

## greenboot 0.16.7

Its unit, its program and a list of licenses changed, nothing else. The unit now also stops at a shutdown where `/boot` is not a mount of its own ([D-112](../../../../docs/decisions.md#d-112)). A list of
switched-off checks over several lines in `/etc/greenboot/greenboot.conf` now counts. The faults behind KI-116, KI-186 and KI-252 are still there, so TGOS's ways around them stay. The states of the
counter at rest, the shutdown of KI-186 and the 146 lines of [the matrix of E-334](../../../upstream-greenboot-2026-12-22/README.md) came out as recorded for 0.16.6 and 0.16.7, with the new base's own program (UNIT).

## The kernel's flaws after 7.3.9

Fixed by 7.3.9 or before, with a program or a description in public: CVE-2026-145930, CVE-2026-143204, CVE-2026-143466, CVE-2026-143532 and CVE-2026-139281. Still open in 7.3.9 and older than 7.3.6:
[KI-278](../../../../docs/known-issues.md). Closed by [D-221](../../../../docs/decisions.md#d-221)'s list, although 7.3.9 still has them: CVE-2026-157649 (`tls`), CVE-2026-156717 (`6lowpan`), CVE-2026-146375
(`act_gate`; the fix's own text shows the four commands that stop a processor core) and a fault in `can_bcm`. The full list by the kernel project's records is in [kernel-flaws-7.3.9.txt](kernel-flaws-7.3.9.txt) (E-541). Bazzite's 7.3.9-ogc2.1, in its testing branch, has the same code in every place that was compared.
On 2026-12-22 359 changes waited for the version after 7.3.10. Among them is the end of a hang of AMD's processors with GFX 11 graphics; the kernels of 0.1.8 and 0.1.9 have the same code ([KI-280](../../../../docs/known-issues.md)).

## Read, and nothing to do

- **bpfrag** loads BPF programs that sort a game's network packets. It is installed and off in both bases.
- **intel-lpmd**, on in both bases, no longer keeps programs off some of the cores of Intel's hybrid processors by default. That may change how long a laptop's battery lasts; it was not measured.
- **`hori-tcs-keymap`**: HORI's rule starts a program of this name from `/usr/local/bin` as root. The base does not bring it, and only root can put one there.
- **sysin**, a new command, prints a report about the PC for Bazzite's helpers and sends nothing.
- **KWin 6.8.4-3, PipeWire, Xwayland:** nothing in them touches KI-190, KI-220 or KI-221. The drafts for other projects still describe what the new base has.
- **The way amdgpu makes room in the card's memory** (KI-82, KI-245) has the same machine code in both kernels, function by function (`ttm_bo_validate`, `ttm_bo_evict_alloc`, `amdgpu_bo_pin` and five more).

## The review of these changes

Three reviewers who had written none of it looked at this work. One read the documents against the files and the base: 12 corrections, all taken over. The other tried to break the
checks. It planted 37 faults in them, and the tests noticed 15. It found no way to a wrong image, but these holes, all closed since:

| Found | Now |
|---|---|
| HORI's setting `keymap` stayed open, and the rule knew the keyboard only by its name | The build takes `keymap` out of the base's rule, and the rule also goes by what udev says of the node |
| A program whose capabilities could not be read counted as one that has none | The build stops |
| The list knew a program's path, the bits that give rights, and the capabilities. Another owner, group or mode passed, and so did a right that was gone | All of them are compared |
| The digest of the boot files saw their content only, not folders, links, modes and owners. Nothing watched bootupd's two records after they were written | It sees all of them. The records have a digest of their own until the build's end |
| The judge believed "the records are right" without the versions | It compares them with the shim and the GRUB that were read from the image |
| Nothing looked at the programs with root's rights after the build's own check | The image check reads them again in the finished image |
| Four of the reasons in the list were wrong | Read again and corrected |

Then 73 faults were planted in the new version, the 37 among them. The tests noticed 69. The other four showed gaps in the tests, not in the checks. With better tests all 73 are noticed.
On the real base the new checks give the same results as before (36 programs, the same two records). They stop when a capability is missing, when bootupd's record has no date, and when HORI's rule opens
one more file.

The third reviewer looked at these repairs and found four more points, all closed: the new check of HORI's rule stopped every build on the older base, 45.20261207, which is the way back when a base is bad
([D-088](../../../../docs/decisions.md#d-088)); the first way of closing `keymap` left it open for one or two thousandths of a second at each start; a comparison of the images that podman could not make
counted as "unchanged"; and one failed `find` could leave modes and folders out of the digest without a word. Both bases' udev rules pass the check now (the real files, UNIT).

## What the VMs showed

VIRTUAL, on GitHub's machines, with images built there from this branch. The first column names the file in [vm/](vm/); each ends with its result.

| Case | What it showed |
|---|---|
| `an-old-version-takes-the-newest`, `an-old-version-loads-one-that-hangs` | From released 0.1.8 to this base with the clock in 2001; an update that hangs, the older version chosen by hand, and the next update ([run 51112429977](https://github.com/mattgrass2001-bit/tgos/actions/runs/51112429977)) |
| `neither-version-passes`, `a-single-version-that-fails-its-check` | The PC comes to rest when no version passes greenboot's check. The second did not begin in the first run, because the lab had already loaded another version ("this PC has more than one version"); run alone it passed |
| `a-new-grub-with-the-update`, `...-and-the-2011-certificates` | From released 0.1.8: GRUB 2.12-83 becomes 2.12-84 at the first start (SHA-256 `723f53a32a7fcaf5...`). The next start runs from it, and K-1, K-10 and SB-5 pass. 0.1.8 starts from it too and leaves it in place ("Ignoring downgrade"). The next update arrives ([run 51137420663](https://github.com/mattgrass2001-bit/tgos/actions/runs/51137420663), like the ones below) |
| `cuts-with-a-good-update` | Five rounds of power losses at random moments: one of the two versions runs, and stays |
| `cuts-with-a-broken-update`, `...-old-base` | The same with an update that hangs, on the new base and on that of 0.1.8 and 0.1.9 (that day's developer build), with the same moments. The version before always comes back. TuneD failed in 2 and in 3 of the five first starts, and in 4 in an earlier run on the new base (`...-first-run`, run 51112429977) ([KI-281](../../../../docs/known-issues.md)). The false lines "FILE CORRUPTED": none, and 41 ([KI-279](../../../../docs/known-issues.md)) |
| `...-after-tuned`, `...-after-tuned-with-times` | The same five rounds twice on the new base, with greenboot's check after TuneD ([D-234](../../../../docs/decisions.md#d-234); [run 51156942126](https://github.com/mattgrass2001-bit/tgos/actions/runs/51156942126), [run 51161361182](https://github.com/mattgrass2001-bit/tgos/actions/runs/51161361182)). All 30 checks pass in both. In all ten first starts TuneD was up after 1.9 to 2.5 s, while greenboot's check with the way back took 25 to 59 s. The second run also shows when logins were allowed: 13.7 to 15.0 s after the kernel's start |
| `...-old-base-with-times` | The control beside the second run: the old base, without the change. TuneD failed in 3 of 5, and logins were allowed after 43.0 to 77.6 s. The new check for the order fails in all five rounds, as it must, so this case ends with FAIL |
| `switched-off-at-the-login-after-the-way-back` | With the change the login comes while the way back still works on the disk. The PC was switched off 0, 2, 5, 10 and 20 s after that login (run 51161361182). Each next start went straight into the version before, which stayed the first in the boot menu; all 26 checks pass |

The outputs with the broken update are shortened by [tools/waits.py](tools/waits.py): the lab had written down each second of a start who held a lock.

## A last look before the merge

Four readers who had written none of it looked at the whole once more, and four others tried to refute what they found (2026-12-22). They read the last two merges of `dev`, the release run's scripts
against the new base, the notes against these records, and the image's files. Nothing stood against the merge. All 18 findings held and are corrected:

- **Eleven in the notes.** Among them: two kinds of PCs keep the old GRUB; the list of boards that freeze is open; `hold` and `bootc switch` do not take added packages along; 81 modules are new, not 89.
- **One that could have failed a test of a good image:** case 7 of `lab/updates-back-test.sh` waited for a sentence that the program does not write when the update was locked first and the running
  version's own starts are counted (since [D-135](../../../../docs/decisions.md#d-135)). `tests/test_unfinalized_trigger.py` now plays both orders. That a VM has that order was not seen.
- **Six smaller ones:** two lab scripts wrote over the outputs of E-170 and E-204; the hand-off named three of them without the image to test; a comment of the setting for line disciplines said more than a protected start
  does; the list of GRUB versions said that 2.12-84 was in no TGOS image; and two gaps in the documents.

## Not shown

A real wheel, a television, a Radeon, an Intel laptop, an ASUS board; what changed inside the modules `hid-logitech-trueforce`, `nct6687d` and `sc0710`; Bazzite's own list of reported faults.
