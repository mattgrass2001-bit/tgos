# A version to go back to stays on the PC (E-314, E-315, D-157, D-158)

Level: **UNIT**. The boot menus were written by the real ostree 2026.4 in a chroot; everything else (rpm-ostree, bootc, greenboot, GRUB, systemd)
was a stand-in, a model, or read in source. Nothing here ran in a VM or on a PC.

## The faults

- **KI-181.** Seen on the development PC with 0.1.8: a package was installed with `rpm-ostree install`, and after the restart both lines of the
  boot menu were 0.1.8. 0.1.7 was gone. ostree keeps the running version, the loaded one and pinned ones, and a package loads the running version
  once more. If 0.1.8 had caused trouble a week later, there would have been nothing to go back to.
- **KI-180.** After going back from 0.1.9 to 0.1.8, an update that is loaded before the restart takes 0.1.8's place.
- **KI-192.** When an update with the first extra package does not start, GRUB starts the version before, but bootc refuses to make that the
  default ("Rollback is not container image based", [E-334](../../upstream-greenboot-2026-12-22/README.md)). The failed version starts again.

## What changed

- `tgos-keep-version` ([program](../../../image/files/usr/libexec/tgos/tgos-keep-version)) runs at each shutdown, right before ostree writes the boot
  menu. If no version to go back to would stay, it pins one. At the next update it removes its pin.
- `tgos-failed-updates record` ([program](../../../image/files/usr/libexec/tgos/tgos-failed-updates)) makes the running version the first entry after
  GRUB's fallback and a passed check, and takes the failed version's name from greenboot's own line.
- `ujust tgos-updates back`, `status`, `hold` and the dashboard's page Updates know a third entry, and two entries of one version.

## What was tried

| What | Result |
|---|---|
| [tools/rehearse.sh](tools/rehearse.sh): 13 cases of loads, shutdowns and starts with the real ostree, [output](rehearsal.txt) | Case 1 shows the fault without the program; in the others the boot menu is the expected one |
| [tools/histories.py](tools/histories.py): 4 runs of 1,500 random histories with the programs' real code on a model, [output](histories.txt) | The checks and what is left are below |
| [tools/faults.py](tools/faults.py): one fault at a time in the new code, [output](faults.txt) | See below |
| The new tests on the code before (`dev` at `929c01cc`), [output](old-code.txt) | 31 fail, and `tests/test_keep_version.py` finds no program |
| Two independent reviews: [review.md](review.md) | All findings fixed |

**The random histories.** Updates, extra packages, kernel parameters, `back`, versions that hang or fail the check, starts of another entry, and pins by hand
in three of the four runs. In all 6,000: after GRUB's fallback the running version is the first entry; no version to go back to is lost if there was one; no good image
is listed while a working entry of it is on the PC; TGOS's pin goes at an ordinary update, there is never more than one, and a person's pin stays. Left are 14
histories in which `back` refuses. In each the running version is itself on the list of skipped versions, because it failed before and works now; `back` then
names the version to start from the boot menu. In one more history every entry on the PC was broken, so nothing could start. The model leaves the space checks out.

**The planted faults.** 75 faults in the two programs, the unit, the build, `hold` and the page's words, one at a time. The tests found 73 in the first run. The other
two (which of two builds with one number is kept when updates skip the running one, and `(ostree:2)` in the page's help) got a test each and were run again.

## Not shown

- A real shutdown. The unit has the same ordering as `tgos-count-next-starts.service` (a test compares them), which ran at this point of the
  shutdown in a lab VM ([E-273](../count-next-starts/README.md)), and `systemd-analyze verify` (systemd 255) finds nothing wrong with it.
- On a PC: whether SELinux lets `ostree admin set-default` run from greenboot's service. If not, the journal says "could not be made the boot
  menu's first entry", and the PC is where it was before this change. In a lab VM it ran under Enforcing without a recorded denial
  ([vm/run-selinux/](vm/run-selinux/README.md), VIRTUAL).
- A real GRUB fallback with three entries, and the third line in GRUB's menu.
- A small `/boot` with three different kernels. The program's own check was tested with stand-ins for the sizes, and in case 8 with the real ostree.

## The case for a VM

Run in a lab VM on 2026-12-22 (VIRTUAL): [vm/](vm/README.md). Steps 1 and 2 passed; step 3 passed, and its SELinux part passed in a second run of the step ([vm/run-selinux/](vm/run-selinux/README.md)).

1. TGOS's image with one older version. `sudo rpm-ostree install PACKAGE`, restart: `sudo ostree admin status` lists three entries, the third one
   is the older version and pinned, and `/var/lib/tgos/kept-version.json` names it.
2. Load an update, restart: two entries, no pin, no note.
3. From a PC without extra packages: install the first package together with a lab-only unit that stops the start before greenboot's check. After four starts
   GRUB starts the version without it. `journalctl -b -u greenboot-healthcheck` has the line "is the boot menu's first entry now", `ausearch -m avc -ts boot`
   names no `ostree`, and the next restart starts that version again.
