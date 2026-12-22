# Which failures of a new version greenboot takes back by itself (KI-10, E-177)

THEORETICAL: read in greenboot's, bootupd's and GRUB's source, together with lab records that already existed. No new run. Written on
2026-12-15, corrected after an independent review on the same day ([review](review.md)).

## Sources

- greenboot-rs at the tags that `image/build/build.sh` accepts: v0.16.4 (0.1.7's base), v0.16.6 (0.1.8's base) and v0.16.7. Copies are
  in [sources/](sources/), fetched from `raw.githubusercontent.com/fedora-iot/greenboot-rs/<tag>/`:
  - `src/main.rs` and all of `src/lib` (`mod.rs`, `grub.rs`, `handler.rs`, `greenboot.rs`, `mount.rs`)
  - `grub2/08_greenboot.cfg` (the part that bootupd puts into the static `grub.cfg`)
  - the units `greenboot-healthcheck.service`, `greenboot-set-rollback-trigger.service` and `greenboot-success.target`
- v0.16.5 is not kept: its Rust files equal v0.16.6's, and its `08_greenboot.cfg` equals v0.16.4's (review).
- greenboot's `main` of 2026-12-15, `src/main.rs` only. It is unreleased: its `Cargo.toml` still says 0.16.7.
- bootupd's static GRUB configuration (`src/grub2/grub-static-pre.cfg`) and the code that joins the fragments into it
  (`src/grubconfigs.rs`), both on `main`. GRUB's `grub-core/commands/loadenv.c` on rhboot/grub2's branch `fedora-45`.
- [counting-source.py](counting-source.py) checks every fact below in these copies ([output](counting-source.txt): every value as
  expected). A fact that says "only" or "not" is checked by the absence of anything else: every write of `boot_counter` in the
  crate's code, every command of the GRUB fragment, every unit that pulls the health check in. 30 planted faults are all caught, and
  two controls (a change in a test module, a comment) pass ([mutants.py](mutants.py), [output](mutants.txt)). The first version of the
  script checked less, and five of the reviewer's planted faults passed it (review, F4).

## The facts

1. **GRUB's part counts only while `boot_counter` is set and the last start did not report success** (`boot_success=0`). It counts
   down by one at each start. At 0 it starts entry 1, the previous deployment, for that start. The fragment has twelve commands and
   nothing else in it counts, sets a default or saves a variable.
2. **GRUB means to write `boot_success=0` at every start, but on many PCs it writes nothing.** The fragment of v0.16.4 and v0.16.5 ends
   without a newline. bootupd writes `### END 08_greenboot.cfg ###` straight after a fragment, so the static `grub.cfg` gets the line
   `save_env boot_success### END 08_greenboot.cfg ###`. In GRUB's script a `#` inside a word starts no comment, so `save_env` is asked
   for the variables `boot_success###`, `END` and `08_greenboot.cfg`. None of them is set, and `save_env` only deletes a variable that
   is not set, so `boot_success` in grubenv is not touched. Every GRUB event log in `evidence/` (170, from the lab VMs of tgos-dev 0.1.0
   to 0.1.8) measured this line, and none measured a plain `save_env boot_success`
   ([example](../../M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected/eventlog.yaml), line 915). The 0.1.8 VM still had it, so an
   update does not rewrite the static `grub.cfg` (VIRTUAL). Which PCs carry the line depends on the greenboot that wrote their
   `grub.cfg`; v0.16.6 and v0.16.7 end the fragment with a newline. The real PC was not checked (a read-only
   `grep -n "save_env boot_success" /boot/grub2/grub.cfg` would tell). *Later, 2026-12-15:* the development PC has the glued line, as
   the lab VMs do, in lines 72 to 92 of its `grub.cfg`, the same lines as in E-204's VM (E-205, PHYSICAL, [lines](../first-start-report/baseline-0.1.7/grub-cfg-greenboot-lines.txt)). Today this changes nothing: greenboot writes `boot_success`
   itself (fact 4). It matters for anything that arms the counter while grubenv still says `boot_success=1` (see the end).
3. **greenboot writes `boot_counter` in one place only.** `set_boot_counter_at` in `grub.rs` writes it, and refuses when a counter
   exists. It is called once, in the health check's failure branch, when no counter exists yet ("First health check failure"). Then
   greenboot restarts the PC. Nothing else in the crate's code writes the counter or writes grubenv except `grub.rs`'s three writers.
4. **A passing check writes `boot_success=1` and clears the counter. A failed check writes `boot_success=0`.**
5. **At every shutdown with a staged deployment, greenboot sets `greenboot_next_deployment_id` (that deployment's id; on the bootc path
   its image digest) and `fallback=1`, and nothing else.** The trigger unit stops before `ostree-finalize-staged.service` (it is
   ordered after it), and greenboot does not look at whether ostree will write the deployment into the boot menu: an update whose
   finalization is locked gets the trigger too. `fallback` is GRUB's own variable: when GRUB cannot start the default entry by itself,
   it starts entry 1 instead. The lab shows the id: at 0.1.8's first start after 0.1.7 (greenboot 0.16.4) greenboot logged "Clear
   grubenv: greenboot_next_deployment_id" ([record](../../M5/0.1.8/layered-update/layered-update.txt), line 476; VIRTUAL). A comment in
   the saved `grub.rs` of v0.16.6 and v0.16.7 says that the released versions up to v0.16.4 wrote `greenboot_rollback_trigger`
   instead; the code at the tag v0.16.4 and that lab line say otherwise. `fallback=1` itself rests on the source only: no lab record
   shows it.
6. **At the next start, before its checks, greenboot compares the running deployment with that id.** If it is the same, greenboot
   clears `fallback`; a passing check later clears the id. If it is another one, greenboot logs "GRUB kernel fallback detected" and
   runs `bootc rollback`, or `rpm-ostree rollback` on a PC with local rpm-ostree changes, then clears both variables. It does not ask
   why another deployment runs.
   - `bootc rollback` swaps the first two deployments. That keeps the running version only when it is not already the default: after a
     real GRUB fallback, or a choice of entry 1 in the menu. When the update was never written into the boot menu, the running
     version *is* the default, and the swap makes the boot menu's other entry the next start (KI-116): the version before the
     running one, or after `ujust tgos-updates back` the version that was left, as E-170's lab run saw (VIRTUAL). Fixed on `dev` by E-178.
   - `rpm-ostree rollback` puts the deployment after the running one on top when there is one. With two deployments it keeps the
     running one; with a pinned third one, after a start of entry 1, the third one becomes the default (review, F8).
   - greenboot's `main` (unreleased) handles the never-written update: when the running deployment is the default, it only clears the
     two variables ("Update was never finalized; clearing stale rollback trigger").
7. **The health check runs only on the way to `multi-user.target`.** It is pulled in by that target and by `greenboot-success.target`,
   which nothing pulls in except the health check. It does not run in an emergency or rescue shell.

The lab records agree with 1, 3 and 4:

- A normal start of a 0.1.8 lab VM ran `insmod increment`, `[ -n  -a 1 = 0 ]` (no counter) and `set boot_success=0`, then the glued
  `save_env` of fact 2 ([event log](../../M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected/eventlog.yaml), lines 879 to 915).
- The lab's fallback run shows the counter appear only after the first failed check: "Set grubenv: boot_counter=3", then "Boot counter
  is 2" and "Boot counter is 1" in the next two starts. The new version started four times in all
  ([0.1.8 run](../../M5/0.1.8/fallback.txt)). The counting worked although GRUB's `save_env` wrote nothing (fact 2): greenboot had
  written `boot_success=0` itself.
- TGOS's block in `custom.cfg` raises bootupd's one-second menu to five seconds when bootupd's defaults are in force
  (`src/tgos/bootentries.py`, `MENU_SECONDS`; the same event log: `set timeout=5`). A hidden menu, or another time that the person set,
  stays as it is.

## What that means for a new version

| What goes wrong with a new version | Does the previous version come back by itself? | Why |
|---|---|---|
| Its first start fails a health check | Yes, after four starts | Facts 1, 3 and 4. VIRTUAL: E-052, E-057, [0.1.8](../../M5/0.1.8/fallback.txt) |
| Its first start never finishes the health check: a kernel panic, a root file system that is not mounted, an emergency shell, a hang | **No, however often the PC is restarted** | No counter exists yet (fact 3), so GRUB counts nothing (fact 1), and the same version starts every time |
| A later start hangs, after a first start that failed a check | Yes: each restart by hand counts as a start | The counter is set (facts 1 and 3) |
| GRUB cannot start the new kernel at the first start after the update ("bad shim signature", a damaged file) | Yes, in the same start, but not for long | `fallback=1` (fact 5), then fact 6. `tgos-failed-updates` does not note this start (D-036), so the daily update loads the same version again, and it happens again after every update until `ujust tgos-updates back` or `hold`. That start is `not_met`: GRUB measured two kernel loads in PCR 8, which the verdict refuses on purpose (`src/tgos/policy/measured.py`). Not tried in TGOS's lab **[UNTESTED]**. TGOS's key entry is not GRUB's fallback then (KI-115) |
| The new version runs, but the screen stays black | No | Its health check passes |
| At any start before the new version passes a check, the person chooses the previous version in the boot menu | It becomes the default (with two deployments; on the rpm-ostree path with a pinned third one, that one) | Fact 6: greenboot cannot tell this from GRUB's fallback. The daily update loads the new version again (D-036) |
| The update was never written into the boot menu (ostree's finalization locked, as `tgos-failed-updates` does on `dev` for a listed version, D-086) | The boot menu's other entry starts next: the version before the running one, or after `back` the version that was left (seen in a VM, E-170) | Facts 5 and 6: KI-116, fixed on `dev` by E-178 |

The boot menu shows for five seconds at every start where bootupd's defaults are in force, so the person can choose the previous
version there (§7 of the guide).

## What changed in the documents

KI-10, D-029 (a correction), the guide §6 and §7.2, `architecture.md` (greenboot), `protected-gaming-mode.md` §6, the vendor draft and
the "menu" row of `status.md` now say the above. Before, they said that a hang is not counted at all. `protected-gaming-mode.md` said
that a hang "needs a restart by hand each time" until the previous version comes back. That holds only after a first failed check.
New: KI-115 (a new kernel that this PC does not trust) and KI-116 (the never-written update) in
[known-issues.md](../../../docs/known-issues.md).

## Not shown, and what is left

- No run in a VM. A lab case for the first-start hang would need a new version whose kernel or initrd never reaches `multi-user.target`.
  *Later, 2026-12-15:* E-204 ran one with D-112's count (VIRTUAL, [record](../count-starts/vm-e204/README.md)): a first start that stops
  in the emergency shell; other kinds of hang were not run.
- **A way to close the gap (built on `dev` as E-224, [D-112](../../../docs/decisions.md#d-112), [record](../count-starts/README.md); UNIT; seen in a lab VM, E-204, VIRTUAL, [record](../count-starts/vm-e204/README.md)):** a unit of TGOS sets `boot_counter` when an update is written into the boot menu, as the
  shell version of greenboot did before greenboot-rs. A passing first start clears it (fact 4), and a first start that hangs would then
  be counted from the next start on. It must also write `boot_success=0`, because on PCs with the line of fact 2 GRUB never does, and
  grubenv still says `boot_success=1` from the last good start. It must not arm the counter for an update whose finalization is locked.
  This changes the boot path and needs a decision and a VM run. The cost: four starts that do not reach the end of the health check,
  for whatever reason, also bring the previous version back.
- The real PC's `grub.cfg` (fact 2) was not read. *Later, 2026-12-15:* read on the development PC, read-only: it has greenboot's
  counting lines and the glued line of fact 2 (E-205, PHYSICAL, [record](../first-start-report/baseline-0.1.7/README.md)).
