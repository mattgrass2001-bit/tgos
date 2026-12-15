# Which failures of a new version greenboot takes back by itself (KI-10, E-177)

THEORETICAL: read in greenboot's source, together with lab records that already existed. No new run. Written on 2026-12-15.

## Sources

- greenboot-rs at the tags that `image/build/build.sh` accepts: v0.16.4 (0.1.7's base), v0.16.6 (0.1.8's base) and v0.16.7. Copies are
  in [sources/](sources/), fetched from `raw.githubusercontent.com/fedora-iot/greenboot-rs/<tag>/`:
  - `src/main.rs`
  - `src/lib/grub.rs`
  - `grub2/08_greenboot.cfg` (the part that bootupd puts into the static `grub.cfg`)
  - the units `greenboot-healthcheck.service` and `greenboot-set-rollback-trigger.service`
- v0.16.5 has the same counter logic as v0.16.4 and is not kept. `main` (0.16.7, 2026-12-15) has the same logic too.
- bootupd's static GRUB configuration, `src/grub2/grub-static-pre.cfg` on `main`.
- [counting-source.py](counting-source.py) checks every fact below in each copy: [counting-source.txt](counting-source.txt), all "yes".

The facts:

1. GRUB's part counts only while `boot_counter` is set and the last start did not report success (`boot_success=0`). It counts down by
   one at each start. At 0 it starts entry 1, the previous deployment, for that start.
2. greenboot sets `boot_counter` in one place only: when a health check fails and no counter exists yet. It then restarts the PC.
3. A passing check sets `boot_success=1` and clears the counter.
4. When an update is written into the boot menu (the trigger unit stops before `ostree-finalize-staged.service`), greenboot sets only
   `greenboot_next_deployment_id` and `fallback=1`. `fallback` is GRUB's own variable: when GRUB cannot start the default entry by
   itself, it starts entry 1 instead.
5. At the next start, if another deployment than that one runs, greenboot calls it "GRUB kernel fallback" and makes the running one the
   default. A passing check on the new version clears the id.
6. The health check runs on the way to `multi-user.target`. It does not run in an emergency or rescue shell.

The lab records agree with 1 to 3:

- The GRUB commands that a 0.1.8 lab VM ran at a normal start include `insmod increment`, `[ -n  -a 1 = 0 ]` (no counter) and
  `set boot_success=0` ([event log](../../M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected/eventlog.yaml)).
- The lab's fallback run shows the counter appear only after the first failed check: "Set grubenv: boot_counter=3", then "Boot counter
  is 2" and "Boot counter is 1" in the next two starts. The new version started four times in all
  ([0.1.8 run](../../M5/0.1.8/fallback.txt)).
- TGOS's block in `custom.cfg` raises bootupd's one-second menu to five seconds (`src/tgos/bootentries.py`, `MENU_SECONDS`; the same
  event log: `set timeout=5`).

## What that means for a new version

| What goes wrong with a new version | Does the previous version come back by itself? | Why |
|---|---|---|
| Its first start fails a health check | Yes, after four starts | Facts 1 to 3. VIRTUAL: E-052, E-057, [0.1.8](../../M5/0.1.8/fallback.txt) |
| Its first start never finishes the health check: a kernel panic, a root file system that is not mounted, an emergency shell, a hang | **No, however often the PC is restarted** | No counter exists yet (fact 2), so GRUB counts nothing (fact 1), and the same version starts every time |
| A later start hangs, after a first start that failed a check | Yes: each restart by hand counts as a start | The counter is set (facts 1 and 2) |
| GRUB cannot start the new kernel at the first start after the update ("bad shim signature", a damaged file) | Yes, in the same start | `fallback=1` (fact 4), then fact 5. Not tried in TGOS's lab **[UNTESTED]**. In that start TGOS's entry for the kernel's key is not GRUB's fallback, because the block sets its own fallback only when none is set (KI-115) |
| The new version runs, but the screen stays black | No | Its health check passes |
| At the first start after the update, the person chooses the previous version in the boot menu | It becomes the default | Fact 5: greenboot cannot tell this from GRUB's fallback. `tgos-failed-updates` does not note it either (D-036), so the daily update loads the new version again |

The boot menu shows for five seconds at every start, so the person can always choose the previous version there (§7 of the guide).

## What changed in the documents

KI-10, D-029 (a correction), the guide §6, `architecture.md` (greenboot) and `protected-gaming-mode.md` §6 now say the above. Before,
they said that a hang is not counted at all. `protected-gaming-mode.md` said that a hang "needs a restart by hand each time" until the
previous version comes back. That holds only after a first failed check.

## Not shown, and what is left

- No run in a VM. A lab case for the first-start hang would need a new version whose kernel or initrd never reaches `multi-user.target`.
- **A way to close the gap (not built):** a unit of TGOS sets `boot_counter` when an update is written into the boot menu, as the
  shell version of greenboot did before greenboot-rs. A passing first start clears it (fact 3). A first start that hangs would then be
  counted from the next start on. This changes the boot path and needs a decision and a VM run. The cost: four starts that do not
  reach the end of the health check, for whatever reason, also bring the previous version back.
- KI-115, below: a new kernel that this PC does not trust.
