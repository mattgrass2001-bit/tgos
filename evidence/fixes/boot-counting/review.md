<!-- The independent reviewer's report on E-177, copied as it was written, with two local paths replaced. What was changed for each finding is in README.md and in DEVELOPMENT.md E-177. -->

# Independent review: KI-10 correction, KI-115, E-177 (greenboot boot counting)

Reviewer: independent (did not write the change). Date: 2026-12-15. Method: read the diff in a diff of the change (not kept) and the
working tree at the repository; fetched the upstream sources again from raw.githubusercontent.com and compared; read GRUB's
menu.c and the lab records. Nothing was run on a PC or in a VM. Findings are appended as found.

## Findings

### F1 (medium): the cited event log shows that GRUB's `save_env boot_success` is broken on PCs whose static grub.cfg came from greenboot 0.16.5 or older, and the README misses it; the proposed fix would then never count there

- **Place:** evidence/fixes/boot-counting/README.md, "The facts" item 1 and the lab bullet "The GRUB commands that a 0.1.8 lab VM ran ..."
  (lines 19-20 and 32-33), "Not shown, and what is left" (the "way to close the gap" bullet, lines 62-65); counting-source.py fact
  "GRUB clears boot_success at every start".
- **What is wrong:** the README quotes three commands from the event log (`insmod increment`, `[ -n  -a 1 = 0 ]`, `set boot_success=0`)
  but leaves out the next one, which is:

      evidence/M5/0.1.8/handoff-8c/vectors-7.3.6/tgos-dev-protected/eventlog.yaml:915
      String: "grub_cmd: save_env boot_success### END 08_greenboot.cfg\0"

  greenboot-rs v0.16.4 and v0.16.5 ship `08_greenboot.cfg` without a final newline (`tail -c1` gives `s`; v0.16.6, v0.16.7 and
  `main` end in `\n`). bootupd appends `writeln!(config, "### END {name} ###")` right after the fragment
  (https://raw.githubusercontent.com/coreos/bootupd/main/src/grubconfigs.rs, line 91), so the static `grub.cfg` gets the line
  `save_env boot_success### END 08_greenboot.cfg ###`. A `#` in the middle of a word is not a comment in GRUB's script language; only
  the last `###` (at the start of a word) is. The measured string proves it: GRUB measures the expanded argv, and the argv is
  `save_env`, `boot_success###`, `END`, `08_greenboot.cfg`. GRUB's `save_env` deletes every named variable that is not set
  (https://raw.githubusercontent.com/rhboot/grub2/fedora-45/grub-core/commands/loadenv.c, `grub_cmd_save_env`:
  `value = grub_env_get (args[0]); if (value) ... else grub_envblk_delete (envblk, args[0]);`). So `boot_success=0` is set in
  GRUB's memory but never written to grubenv. The lab VM was running 0.1.8 (greenboot 0.16.6) and still had this line, so bootupd
  did not rewrite the static `grub.cfg` at the update (every GRUB event log in evidence/ has the glued line and none has the
  correct one: `grep -rhoa "grub_cmd: save_env boot_success[^\"]*" evidence/ | sort | uniq -c` gives 85 + 85 + 2 hits, the same line in
  three spellings, in 171 files: the M6 lab phases of tgos-dev 0.1.0 to 0.1.8, M5/0.1.8 and fixes/round4, all from lab VMs): every PC whose static `grub.cfg` was written from a fragment without the final
  newline (0.16.4 and 0.16.5 at least; the lab VM has had the line since its 0.1.0 records; a 0.1.7 installation, for example) is
  likely to keep it. The real PC runs a 0.1.7 installation (E-069); whether its `grub.cfg` has
  the line was not checked by anyone (and not by me).
- **Effect on the change's claims:** claims 1 and 2 still hold (greenboot itself writes `boot_success=0` when a check fails,
  `set_boot_status(false)`, so the counting after a failed check works; the lab run shows it). But the fact "GRUB clears
  boot_success at every start" is true only in GRUB's memory on these PCs. And the proposed fix is wrong for them: if a TGOS unit
  sets only `boot_counter` at update time, grubenv still holds `boot_success=1` from the old version's last good start, GRUB's test
  `[ -n "${boot_counter}" -a "${boot_success}" = "0" ]` stays false at every later start, and a first-start hang is still never
  counted. The README says "A first start that hangs would then be counted from the next start on", which holds only for PCs whose
  static `grub.cfg` was written from greenboot 0.16.6 or later.
- **Suggested fix:** quote the `save_env` line in the README and add it to the facts (VIRTUAL, from the existing event log). Say in the
  "way to close the gap" bullet that the unit must also set `boot_success=0` (or that the static `grub.cfg` must be repaired first),
  and that which PCs carry the old line depends on the version that installed them. Consider a known issue for the broken line
  itself, and check the real PC's `/boot/grub2/grub.cfg` (read-only) when the owner next runs the lab. The unit must also not arm
  the counter for a staged update whose finalization is locked, or it falls into the trap of F2. The counting script could
  check the fragment's final newline per tag.

### F2 (high; the defect is outside this diff, the wrong statement is in it): greenboot 0.16.4 to 0.16.7 takes an update that was never written into the boot menu for a GRUB fallback and runs a swap rollback; TGOS's D-086 lock creates exactly that state

- **Place:** evidence/fixes/boot-counting/README.md facts 4 and 5 (lines 23-27: "When an update is written into the boot menu ...",
  "if another deployment than that one runs, greenboot calls it 'GRUB kernel fallback' and makes the running one the default") and
  line 13 ("`main` (0.16.7, 2026-12-15) has the same logic too"); counting-source.py fact "a start of another deployment than
  greenboot_next_deployment_id is taken as GRUB's fallback and made permanent". The defect itself is in the interplay with
  image/files/usr/libexec/tgos/tgos-failed-updates `keep_out()` (E-173, D-086, `dev` only).
- **What is wrong:**
  1. greenboot does not set its trigger "when an update is written into the boot menu". `set-rollback-trigger` runs at the
     shutdown, before `ostree-finalize-staged`, for any staged deployment, and does not look at whether finalization is locked
     (v0.16.6 `src/main.rs`, `Commands::SetRollbackTrigger`: `let deployment_id = match get_staged_deployment_id() { Some(id) => id,
     ... }; with_boot_rw(|| { set_next_deployment_id(&deployment_id)?; set_fallback() })?;`). bootc lists a locked staged deployment
     under `status.staged` (tgos-failed-updates itself reads `staged.get("downloadOnly")` from it).
  2. greenboot does not "make the running one the default". In the `GrubFallback` branch it calls `handle_rollback(RollbackMode::Forced)`,
     which runs `bootc rollback` or `rpm-ostree rollback` (v0.16.6 `src/lib/handler.rs`: `Command::new(deployment_cmd).arg("rollback")`).
     `bootc rollback` swaps the first two deployments
     (https://raw.githubusercontent.com/bootc-dev/bootc/main/crates/lib/src/deploy.rs, `rollback`: `let new_deployments = if reverting
     { [booted_ostree.deployment, rollback_deployment] } else { [rollback_deployment, booted_ostree.deployment] };`). That keeps the
     running one only when it is not already the default (a real GRUB fallback, or a menu choice of entry 1).
  3. When the staged update is never written (ostree's finalization locked, or a failing finalize), the next start runs the old
     default, `booted_id != expected_id`, and v0.16.4 to v0.16.7 log "GRUB kernel fallback detected" and run the swap: the version
     *before* the running one becomes the default for the start after. On `dev`, `tgos-failed-updates after` locks finalization of a
     listed version on the bootc path (`keep_out()`: `run(["ostree", "admin", "lock-finalization"], LOCK_WAIT)`). Nothing in TGOS clears
     `greenboot_next_deployment_id` or `fallback` afterwards (no file under image/ or src/ names `greenboot_next_deployment_id` or
     runs `grub2-editenv`; `src/tgos/mode.py` writes grubenv only for `next_entry` and keeps the other variables).
     So, read in the source, D-086's lock would make the PC go back one version further than the version it ran, with "FALLBACK BOOT
     DETECTED" in the message of the day. THEORETICAL; not run.
  4. Upstream saw this. `main` is not "the same logic": it adds `BootState::UnfinalizedUpdate` ("ID mismatch, booted deployment is the
     default (stale ID)") with the log text "update was never finalized; clearing stale rollback trigger", and a `BootState::Unknown`
     that no longer marks the start successful (https://raw.githubusercontent.com/fedora-iot/greenboot-rs/main/src/main.rs,
     `classify_fallback`; `diff v0.16.7 main` shows it). `main`'s Cargo.toml still says `version = "0.16.7"`, so this is unreleased.
     The counter logic is the same in `main` (one `set_boot_counter` call, in the `None =>` branch). If "the same logic" means the
     counter logic, the sentence is right; for facts 4 and 5 it is not, and a reader cannot tell which is meant.
- **Evidence (commands):** `diff v0.16.7-main.rs main-main.rs` (fetched from the URLs above) shows the `UnfinalizedUpdate` hunk;
  `grep -n "lock-finalization" image/files/usr/libexec/tgos/tgos-failed-updates` gives lines 16, 338, 343, 354, 416.
- **Suggested fix:** in this change, reword facts 4 and 5: the trigger is set at every shutdown with a staged deployment, written or
  not; greenboot then runs `bootc rollback` / `rpm-ostree rollback`, which keeps the running version only if it is not the default.
  Replace the `main` sentence with what `main` changed. Outside this change: open a known issue for the D-086 interplay, tell the
  thread that owns E-173/D-086, and add a VM case (lock a listed version, restart twice, read `bootc status`). A fix could clear
  `greenboot_next_deployment_id` and `fallback` after a successful lock, or unlock only after greenboot's unit has stopped; that is a
  decision for that thread.

### F3 (medium): a start in which GRUB falls back is `not_met` by TGOS's own policy; KI-115 says "Nothing breaks"

- **Place:** docs/known-issues.md KI-115, "Effect" column ("Nothing breaks, but the new version never arrives"); README table row
  "GRUB cannot start the new kernel at the first start after the update" (line 47); DEVELOPMENT.md E-177.
- **What is wrong:** GRUB measures every command into PCR 8 before it runs it, so the failed `linux` of entry 0 is in the log next to
  entry 1's `linux` (https://raw.githubusercontent.com/rhboot/grub2/fedora-45/grub-core/script/execute.c, lines 1012-1025:
  `grub_verify_string (cmdstring, GRUB_VERIFY_COMMAND);` comes before `(grubcmd->func) (grubcmd, argc, args)` at line 1092). TGOS's
  policy rejects that on purpose: src/tgos/policy/measured.py lines 12-13, "A genuine boot where GRUB loaded two kernels (failed entry +
  fallback) is also rejected - the booted kernel is ambiguous from measurements alone", and lines 646-648 add the anomaly "GRUB
  measured N kernel loads in PCR 8". So in the fallback start of KI-115 (and of the README's "bad shim signature" row), the
  attestation fails until the next restart (`src/tgos/policy/checks.py` lines 1018-1019 turn any anomaly into a failed K-1,
  "event-log anomalies (see MB-2)", and lines 756-758 into an MB-2 problem). The same holds after every daily update, since the same
  happens again.
- **Suggested fix:** in KI-115's effect: "the start in which GRUB falls back is not_met (two kernel loads in PCR 8, by design); the
  next start is not". Add the same to the README row and to E-177. Read, not run: THEORETICAL.

### F4 (medium): counting-source.py can pass when the central fact is false

- **Place:** evidence/fixes/boot-counting/counting-source.py lines 32-34 (fact "the counter is set in one place only"), 27-28, 37-39,
  45-46; README line 15 ("checks every fact below in each copy").
- **What is wrong:** "one place only" is checked by counting `set_boot_counter(` calls in `main.rs`. A write through
  `set_grub_var("boot_counter", ...)` in `main.rs` or `grub.rs`, or any write in `handler.rs`, `greenboot.rs` or `mount.rs` (not saved
  at all), is not seen. Facts that say "only" or "not" are checked by the presence of the expected text, not by the absence of other
  text. I ran the script on a copy under /tmp with planted changes ([replaced path: the reviewer's scratch folder, not kept; the same faults are planted again by [mutants.py](mutants.py)]):

      M10 set_fallback_at in grub.rs also runs set_grub_var("boot_counter", 3, ...)   rc=0, not caught
      M11 health_check runs set_grub_var("boot_counter", 3, ...) at its start          rc=0, not caught
      M4  08_greenboot.cfg gets a second block that counts without boot_counter        rc=0, not caught
      M6  the health check unit is also WantedBy=emergency.target                     rc=0, not caught
      M3  08_greenboot.cfg loses its final newline (F1)                                rc=0, not caught
      M1, M2, M5b, M7, M8b (set_boot_counter at the update, on a pass; fallback renamed; forced rollback removed)  caught

  The conclusions are still right for the real sources: I grepped every file of the library at v0.16.4, v0.16.6, v0.16.7 and `main`
  (`src/lib/mod.rs` lists `greenboot`, `grub`, `handler`, `mount`); the only writer of `boot_counter` is `set_boot_counter_at` in
  `grub.rs`, called once in `main.rs`, and none of the default checks (`01_repository_dns_check.sh`, `02_watchdog.sh`,
  `01_update_platforms_check.sh`) touches grubenv.
- **Suggested fix:** save all of `src/lib/*.rs` per tag and check that the only text that writes `boot_counter` in the whole crate is
  `set_grub_var("boot_counter", reboot_count, grub_path)` inside `set_boot_counter_at`, and that `set_boot_counter(` occurs once
  outside it. Check the "only" facts by absence (no other `if [ ... boot_counter` block, no `WantedBy=` other than
  `multi-user.target`). Add a check of the fragment's final newline (F1). Show that the script fails on each planted change, as the
  project does for its tests.

### F5 (low): the key-entry fix that KI-115 suggests does not reach KI-115's main case

- **Place:** docs/known-issues.md KI-115, "State" column ("A fallback list such as `1 tgos-enroll-key` would offer the key screen when
  entry 1 fails too").
- **What is wrong:** the sentence is accurate, but the KI's main case is "the new kernel is not trusted, the running one is". With
  `fallback=1 tgos-enroll-key`, entry 1 starts and the key screen is never offered, so the new version still never arrives. The list
  only helps when both kernels fail, which the "Effect" column already says ends in the menu with the entry there. In Fedora's GRUB the
  list itself works: `get_entry_number_helper` tries ids, then titles, then a number with a space after it, and
  `get_and_remove_first_entry_number` keeps the rest of the list
  (https://raw.githubusercontent.com/rhboot/grub2/fedora-45/grub-core/normal/menu.c, lines 196-285).
- **Suggested fix:** say that this list does not change the main case, and name what would (for example the key entry before entry 1,
  with its own costs), or leave the fix open. Link KI-46, the other way the key entry stops being GRUB's fallback, and add KI-115 to
  status.md's "menu" row (line 220), which names only KI-46.

### F6 (low): the guide's §7.2 still says the key entry "opens by itself" whenever the start fails

- **Place:** docs/install-and-recovery.md lines 702-704 (not changed by this diff).
- **What is wrong:** while greenboot's `fallback=1` is pending (from the update's shutdown until greenboot's next health check), the
  entry does not open by itself: GRUB starts entry 1, or, if that fails too, prints "Failed to boot both default and fallback
  entries." and shows the menu without a countdown (menu.c `notify_execution_failure`; `grub_menu_execute_entry` unsets `timeout`).
  §7.2 names "after a firmware reset" as a cause; a firmware reset with an update loaded is exactly that case.
- **Suggested fix:** one sentence in §7.2: "Right after an update the previous version may start instead, or the menu stays: choose
  the entry there (KI-115)."

### F7 (low): KI-115's "only greenboot's message of the day says so" is not quite right

- **Place:** docs/known-issues.md KI-115, "Effect" column.
- **What is wrong:** at that start GRUB shows "error: bad shim signature" and "Press any key to continue..." for up to 10 s
  (menu.c `grub_wait_after_message`: `endtime = grub_get_time_ms () + 10000`), and greenboot's journal has "GRUB kernel fallback
  detected". The message of the day lasts one start: at the next start `check_previous_rollback()` looks for "Rollback successful" in
  the previous start's journal, but the GrubFallback branch logs "Rollback to previous deployment completed successfully", so the
  prefix is gone (v0.16.6 `src/main.rs`, `check_previous_rollback`, `generate_motd_message`).
- **Suggested fix:** "GRUB's error on the screen at that start, greenboot's journal, and its message of the day until the next
  start say so."

### F8 (low): "made permanent" also holds at later starts, and on a PC with local rpm-ostree changes only with two deployments

- **Place:** README table, last row, line 49 ("At the first start after the update, the person chooses the previous version"); fact 5;
  E-177's "a choice of the previous version in the menu at that start".
- **What is wrong:** (a) `greenboot_next_deployment_id` is cleared only by a passing check or a rollback, so after a first start that
  hung, a choice of the previous version at any later start is also taken for a GRUB fallback and made the default. That is what the
  guide now tells people to do after a hang, so it is worth saying. (b) On a PC with local rpm-ostree changes bootc reports no image
  (https://raw.githubusercontent.com/bootc-dev/bootc/main/crates/lib/src/status.rs, line 283: "If there are local changes, we can't
  represent it as a bootc compatible image."), so greenboot's `detect_os_deployment` picks `rpm-ostree`, and `rpm-ostree rollback`
  puts the deployment *after* the booted one on top when there is one
  (https://raw.githubusercontent.com/coreos/rpm-ostree/main/src/daemon/rpmostreed-transaction-types.cxx, lines 462-479, with
  https://raw.githubusercontent.com/ostreedev/ostree/main/src/libostree/ostree-sysroot.c, `ostree_sysroot_query_deployments_for`,
  lines 1822-1843). With a third (pinned) deployment, the previous version started from entry 1 is not the one made the default.
  The real PC is on the rpm-ostree path (E-069).
- **Suggested fix:** "at any start before the new version passes a check"; "with two deployments; with a pinned third one on the
  rpm-ostree path, that third one becomes the default". THEORETICAL.

### F9 (low): a contradiction inside the saved sources is not addressed, and lab evidence for fact 4 is not cited

- **Place:** README "Sources" (lines 7-15) and "The lab records agree with 1 to 3" (line 30). Also line 66 says "KI-115, below", but
  nothing follows in the README; KI-115 is in docs/known-issues.md.
- **What is wrong:** the saved `sources/v0.16.6-grub.rs` (and v0.16.7) says "All released greenboot versions up to and including
  v0.16.4 wrote greenboot_rollback_trigger=1; main switched to greenboot_next_deployment_id in 9db9a1b". That contradicts fact 4 for
  0.1.7's greenboot 0.16.4. The tag v0.16.4 does call `set_next_deployment_id` and `set_fallback`, and the lab shows the packaged
  0.16.4 did write the id: evidence/M5/0.1.8/layered-update/layered-update.txt line 476, at 0.1.8's first start after 0.1.7 (greenboot
  0.16.4, line 149) loaded it: "Clear grubenv: greenboot_next_deployment_id". No lab record shows `fallback=1` itself (no "disarming GRUB
  fallback" line anywhere in evidence/).
- **Suggested fix:** name the stale comment, cite line 476 as VIRTUAL support for the id, and say that `fallback=1` rests on the source
  only.

### F10 (low): "five seconds at every start" and "can always choose" are conditional

- **Place:** README line 51; docs/install-and-recovery.md line 569; docs/known-issues.md KI-10 "Effect" column.
- **What is wrong:** TGOS's block raises the time only when bootupd's defaults are in force
  (src/tgos/bootentries.py line 652: `if [ "${timeout_style}" = "menu" -a "${timeout}" = "1" ]; then`). A hidden menu or another time
  set by the person stays, as the block's own comment says. The guide already says "five seconds" elsewhere (§5, line 467), so this is
  wording, not a new claim.
- **Suggested fix:** "shows for five seconds at every start (unless the menu was hidden or its time changed)", or drop "always".

### F11 (low): KI-10 says the GRUB fallback "catches" a kernel GRUB cannot start, but the daily update loads that version again

- **Place:** docs/known-issues.md KI-10 ("It catches ... a kernel that GRUB cannot start at the first start after the update"); README
  table row, line 47; docs/architecture.md new lines 552-553; docs/vendor-submission.md new lines 469-470.
- **What is wrong:** greenboot's `GrubFallback` start is not noted by `tgos-failed-updates` (it notes only `CAME_BACK =
  "FALLBACK BOOT DETECTED!"`, logged in the `PreviousRollback` branch; D-036 (4) rejected noting it). So for every cause, not only the
  untrusted key of KI-115, the daily update loads the same version again and the next start falls back again, each time with a
  `not_met` start (F3). The change says this only for the key case (KI-115) and for a menu choice.
- **Suggested fix:** add to KI-10 and the README row: "the daily update loads that version again (D-036), so this repeats after
  every update until `ujust tgos-updates back` or `hold`".

### Checked and found right

- The 16 saved files in `sources/` are byte-identical to the upstream files at the same tags and on bootupd's `main` (`cmp`, all
  SAME). counting-source.py's output on a copy is identical to `counting-source.txt`.
- Claim 1 and claim 2 hold in the source at v0.16.4, v0.16.6, v0.16.7 (and v0.16.5, whose Rust files equal v0.16.6's): the counter is
  written only in the `None =>` branch of the failed check (`set_boot_counter_at` even refuses an existing counter: "already set
  boot_counter"), and `08_greenboot.cfg` counts only with `-n "${boot_counter}"`. After a failed check greenboot writes
  `boot_success=0` itself (`set_boot_status(false)`), so later hangs are counted even on PCs with the line of F1. The 0.1.8 lab run
  agrees ("Set grubenv: boot_counter=3" at the first failed start, which `set_boot_counter_at` could not log if a counter existed).
- Claim 3's GRUB part: a value from `load_env` is an ordinary variable; `get_and_remove_first_entry_number` reads it with
  `grub_env_get`. Fedora's `grub_menu_execute_with_fallback` uses `fallback` only after an automatic start whose entry returned an
  error (an entry whose `linux` fails ends with a failing `initrd`), and `run_menu` unsets `fallback` when a key is pressed
  (menu.c line 743) and starts a chosen entry without fallback (`*auto_boot = 0`). The lab saw this fallback work with TGOS's own
  value (E-144, 8 (a)).
- Claim 4: the block's `if [ -z "${fallback}" ]; then set fallback=tgos-enroll-key` is at src/tgos/bootentries.py lines 624-626 and
  ran in the lab (`grub_cmd: [ -z  ]`, then `set fallback=tgos-enroll-key`, event log lines 1180-1192). `tgos-failed-updates` notes only
  "FALLBACK BOOT DETECTED!" (`CAME_BACK`), which greenboot logs in the `PreviousRollback` branch, not in `GrubFallback`.
- Verification levels: every new statement is marked THEORETICAL or [UNTESTED], with "not run in a VM" said. The link check gives
  "0 broken links" for the eight changed documents. The personal-data grep from CLAUDE.md finds nothing in the diff or the new files.
- Old wording left: docs/final-report.md line 252 keeps "A hang or a black screen does not", but its header says it is not updated;
  D-029 keeps its first sentence and adds the correction, as a decision record should.

## Verdict

**Not ready.**

The core reading is right and I could not break it: in greenboot-rs 0.16.4 to 0.16.7 the start counter is set only after a failed
health check, so a new version whose first start never finishes the check is never taken back by itself, and a hang after a failed
check is counted. The saved sources match upstream byte for byte, and the verification levels are marked honestly (THEORETICAL,
[UNTESTED], "not run in a VM").

What has to change before it is merged:

- F1 (medium): the event log that the README cites shows `save_env boot_success### END 08_greenboot.cfg`; on PCs whose static
  `grub.cfg` came from a fragment without a final newline (every lab VM record; likely every 0.1.7 installation) GRUB never writes
  `boot_success=0`. Say so, and correct the proposed fix, which would not count there.
- F2 (high, outside the diff): facts 4 and 5 are wrong as written. greenboot sets its trigger for any staged deployment, written or
  not, and its "make permanent" is a `bootc rollback` swap. With D-086's `ostree admin lock-finalization` on `dev`, that reads as a
  silent step back to the version before the running one. Fix the wording here; open a known issue and tell the D-086 thread.
- F3 (medium): a start in which GRUB falls back is `not_met` by TGOS's own policy (two kernel loads in PCR 8); "Nothing breaks" in
  KI-115 is not true for that start.
- F4 (medium): counting-source.py does not check its central fact against the whole crate; two planted writes of `boot_counter`
  pass. The conclusion holds for the real sources (checked by hand), but the record says the script "checks every fact".

The low points (F5 to F11) are wording and missing links: the suggested key-entry list that does not reach KI-115's main case, §7.2 of
the guide, the message-of-the-day wording, the menu choice at later starts and the pinned-deployment case, the stale comment in the
saved `grub.rs`, the conditional five seconds, and the daily reload after any GRUB fallback.
