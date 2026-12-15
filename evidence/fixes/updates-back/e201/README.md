# The back test again, with E-178's fix: all 88 checks pass (E-201, VIRTUAL, 2026-12-15)

**PASS.** `lab/updates-back-test.sh --from m6-protected-0.1.8` ran a second time. The first run was E-170
([record](../README.md#the-lab-run-virtual-2026-12-15)). This time it ran on an image built from `dev` at `ca69862`, which holds PR 95:
E-178, [D-089](../../../../docs/decisions.md#d-089), the fix of KI-116 and of case 1's line order. All 88 checks passed ([vm.txt](vm.txt)).
The first run had 84 checks, 3 of them failed. Case 7 has four more checks now, which came with the fix.

**Level: VIRTUAL**, one run in the development PC's lab; nothing on a PC.

## How it ran

[e201.sh](e201.sh), in the lab container, from the lab's own clone of the repository ([e201.log](e201.log)):
1. It moved that clone from `233b544` to `dev` at `ca69862`. E-200's untracked records were moved to
   `/srv/tgos-lab/work/kept-2026-12-15-dev-checkout-before-e201`; the repository already has them.
2. The lab's v0.1.7 build stayed under its own tag, `localhost/tgos:0.1.7-lab` (`fc214f51…`). `localhost/tgos:dev` was rebuilt with
   `lab/image-build.sh`: `839f0b6e…`, digest `sha256:0a1802be…` ([dev-image-build.txt](dev-image-build.txt)). Before the test, the
   image was checked to hold the fix:
   - the drop-in `greenboot-healthcheck.service.d/20-tgos-unfinalized.conf` with `ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates unfinalized`;
   - `print(answer, flush=True)` in `tgos-failed-updates`.
3. Then the test ran, as in E-170.

## What changed against E-170's run

| Check | E-170 (`0a90a9e`) | E-201 (`ca69862`) |
|---|---|---|
| Case 1: over ssh, answered yes | FAILED: the "y" came after pkexec's error line | ok: `Keep 0.1.8 and skip 0.1.9? [y/N] y`, then pkexec's line |
| Case 7: after the locked shutdown | FAILED: boot menu `0.1.9 \| *0.1.8`, greenboot had run `bootc rollback` | ok: `*0.1.8 \| 0.1.9`. In the start after the shutdown, TGOS's line "greenboot's trigger names sha256:20f775eaccd5 as the next start, but sha256:a9becb5fb985 runs and is the boot menu's first entry: the update was not written into the boot menu at the last shutdown ..."; no "GRUB kernel fallback detected" |
| Case 7: one more restart (new) | not checked | ok: 0.1.8 still runs (`*0.1.8 \| 0.1.9`), and 0.1.9 is still on the skip list (`0.1.9#20f775eaccd5/user`) |
| Case 8: the daily update loads the failing version | FAILED: it came after `0.1.9`, case 7's leftover | ok: `+0.1.10 \| *0.1.8 \| ...`; greenboot's way back and TGOS's note as before |

Everything that passed in E-170 passed again. That includes cases 2 to 6, D-086's lock at the shutdown ("Not finalizing; deployment is
locked for finalization"), greenboot's own way back in case 8, and the start in Protected Gaming Mode with `met_on_virtual_tpm` at the end.

A review of these records found 11 points, all confirmed; 10 are handled, and the script's header is left to the updates thread
([review.md](review.md)).

## Not shown

- A PC (PHYSICAL), and `pkexec`'s password window in a terminal on the desktop.
- The rpm-ostree path at a shutdown, on 0.1.8 or on `dev`. That is E-202's question; its lab test is `lab/rpmostree-shutdown-test.sh`.
- What the fix itself decides at a choice in the boot menu made while greenboot's trigger is set, at a GRUB fallback, and at the
  starts greenboot counts. It logs only when it clears. Case 8 did run four counted failed starts and GRUB's fallback with the fix in
  the image, and greenboot's way back still worked. The unit tests cover the branches (E-178).
