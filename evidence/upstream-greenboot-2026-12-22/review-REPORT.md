# Review of the patch "read the staged ID from bootc at shutdown" (greenboot-rs, on main fa295fb)

Method: reading only. Nothing was built, no test was run, no greenboot binary was started. `rustfmt --check` is clean.
Line numbers without a version are those of the patched tree. bootc, rpm-ostree and systemd lines are from their public sources
(bootc main unless a tag is named, rpm-ostree main, systemd v258).

## Verdict

The patch fixes the reported fault: at shutdown the ID no longer depends on rpm-ostreed. By reading, it compiles and all its tests
pass. I found no case where a system that got a working trigger before gets none now, except two rare ones (F2, F9).
Two things should change before it is sent: F2 (one silent "nothing staged" is left) and the wording of the claim about v0.16.7 (F3).
F1 is an older limit in greenboot that this patch makes reachable. The PR text must not promise a full rollback for that case.

## Findings, most serious first

### F1. Medium, not caused by the patch: `bootc rollback` refuses a deployment with layered packages
- `handle_rollback` runs `<manager> rollback`, and the manager follows the *booted* deployment (src/lib/handler.rs:235-240).
- `bootc rollback` stops with "Rollback is not container image based" when the other deployment has no image
  (bootc crates/lib/src/deploy.rs:1459-1461; the same in v0.1.11, v1.1.0 and v1.6.0). A layered deployment has no image there
  (crates/lib/src/status.rs, `boot_entry_from_deployment`: `incompatible` gives `CachedImageStatus::default()`).
- So the IDs are now right in both mixed directions, but the rollback command still fails in two of the four mixed cases:

| Booted -> staged | The new version fails its health check | The new kernel does not start, GRUB falls back |
|---|---|---|
| image -> layered | works now (`rpm-ostree rollback`); before: no trigger | GRUB now falls back; before: no fallback. Then `bootc rollback` fails |
| layered -> image | `bootc rollback` fails, "Manual intervention required" | works (`rpm-ostree rollback`), as before when the trigger was set |

- image -> layered, kernel does not start, traced: 1st start: GRUB falls back, `bootc rollback` fails, the check passes, the stored ID
  is removed (src/main.rs:508-511), `fallback=1` stays. 2nd start: GRUB falls back again, no ID is stored, so greenboot removes
  `fallback` (src/main.rs:458-467). 3rd start: GRUB starts the broken entry with no fallback. Better than before (the 1st start already
  failed), but not a permanent rollback. The MOTD also says "has been rolled back", which is not true.
- Suggested change: a separate commit or issue. Use `rpm-ostree rollback` when the booted or the rollback deployment has no image, or
  when `bootc rollback` fails. The package already requires rpm-ostree (greenboot-rs.spec:39). State the limit in the PR text.
- Confidence: high for the refusal (read in four versions), high for the trace, not run.

### F2. Medium/low: an empty bootc status is still read as "nothing staged"
- `bootc status --json` can succeed and print an empty host (`staged: null`, `booted: null`): when it finds no booted deployment
  (crates/lib/src/status.rs, `get_host`: `Err(_) => Host::default()`) or takes the environment for a container (`return Ok(Host::default())`).
- `parse_deployment_id` returns `Ok(None)` then (src/lib/handler.rs:105-107). The unit logs "No staged deployment found; nothing to do."
  and exits 0. That is the kind of fault the patch is about.
- Before the patch, `booted: null` led to the rpm-ostree query, which could still answer. So this rare case is slightly worse now.
- `parse_bootc_booted_is_default` next to it already treats a missing `booted` as an error (src/lib/handler.rs:153-155).
- Suggested change: in `parse_deployment_id`, fail when `status.booted` is missing or null, before looking at `key`. The unit runs only with
  `/run/ostree-booted`, so a booted deployment must exist. Then add `"booted":{}` to the JSON in `deployment_id_needs_no_rpm_ostree` and
  in the last two cases of `unreadable_deployment_id_is_an_error`, and add a case for `{"status":{"staged":null,"booted":null}}`.
- Confidence: high on the code, low on how often it happens on a real system.

### F3. Medium (wording): the claim about v0.16.7 is only partly true
Checked claim: "when the kind changes, the released code sets no trigger or stores an ID of the wrong kind, and the next start rolls back a
healthy update."
- **No trigger: true** for image -> layered, always, with or without the daemon. `get_bootc_deployment_id("staged")` reads
  `image.imageDigest`, `image` is null, the result is None (v0.16.7 src/lib/handler.rs:89-95). This is a second fault, separate from the
  daemon: the first `rpm-ostree install` on an image-based system never gets a trigger.
- **Wrong kind: true** for layered -> image, only while rpm-ostreed still runs. The checksum is stored (v0.16.7 handler.rs:98-125). The next
  start names itself by digest.
- **Rolls back a healthy update: not true in the normal case.** v0.16.7 and v0.16.6 do take the start for a GRUB fallback and do try
  (`detect_grub_fallback`, v0.16.7 src/main.rs:318-343 and :399; v0.16.6 src/main.rs:223-248 and :304). But the booted deployment is an
  image, so the command is `bootc rollback`, and the old layered deployment is refused (F1). What the user gets: "GRUB kernel fallback
  detected", "Failed to make GRUB fallback permanent" in the journal, and a wrong "FALLBACK BOOT DETECTED! ... has been rolled back" in the
  MOTD. If the check passes, the ID is removed and the update stays. A real rollback needs a third, pinned *image* deployment that sorts
  before the old one; then bootc would go back to that one.
- v0.16.6: the ID code is identical (src/lib/handler.rs has no difference between the tags). But its unit has no `Conflicts=final.target`, so
  it stops at shutdown only when a separate `/boot` is unmounted (issue #218; tests/greenboot-bootc-qcow2.sh:33-36).
- main fa295fb: no rollback either. The booted deployment is the default, so the state is `UnfinalizedUpdate`
  (src/main.rs:366-371). It logs "update was never finalized", which is wrong, and **removes the trigger** (src/main.rs:472-479).
  If the health check then fails, greenboot ends with "no rollback trigger". image -> layered is as in v0.16.7: no trigger.
- With the patch: the IDs match in both directions, so no false fallback and no lost trigger. What remains is F1.
- Suggested change: say "is taken for a GRUB fallback (v0.16.6, v0.16.7) or for an unfinalized update (main), and the trigger is lost"
  instead of "is rolled back".
- Confidence: high, by reading. Not run.

### F4. Low/medium: a trigger written by a released version for layered -> image does not match
- The released version stores rpm-ostree's checksum. The patched one reads the digest after the update. On main's logic this is
  `UnfinalizedUpdate`: the trigger is removed and a failed check of that one update is not rolled back. No healthy update is rolled back.
- All other pairs match (see "Checked and right").
- Suggested change (optional, small): let `detect_grub_fallback` accept the stored ID when it equals the booted deployment's digest *or* its
  checksum. Or say in the PR that this one update is not covered.
- Also worth saying: the running version sets the trigger. So the update that brings the patch is itself not protected on a layered system.

### F5. Low: the reason of a bootc failure is lost
- `.output()` captures bootc's stderr and the patch drops it (src/lib/handler.rs:83-92). The only message is "failed with status: exit
  status: 1", at a shutdown, where nobody can look again.
- Suggested change: add `String::from_utf8_lossy(&output.stderr).trim()` to the error, as src/lib/grub.rs and
  `check_previous_rollback` in src/main.rs do.
- Related: the error leaves `main` as "Error: ..." on stderr, without a log level. A `log::error!` line would look like greenboot's others.

### F6. Low: the same bootc query is now there twice
- `query_deployment_id` (src/lib/handler.rs:82-96) and `is_booted_default_bootc` (:133-147) differ only in the last line. A maintainer will
  ask for one helper, for example `fn bootc_status() -> Result<Value>`. F5 then needs one change instead of two.

### F7. Low: what the new tests do not show
- `deployment_id_needs_no_rpm_ostree`: the `rpm-ostree` stub does nothing, because `query_deployment_id` never calls rpm-ostree. The old choice
  of the tool was one level up (`get_staged_deployment_id`), which needs `/run/ostree-booted` and is not tested. If someone brings the
  choice back there, all unit tests still pass. The test is not empty: it checks the arguments, the null image and the checksum.
- Nothing tests that `set-rollback-trigger` exits non-zero (src/main.rs:643-645).
- The integration test cannot see the reported fault: tests/greenboot-ostree.yaml:453-483 installs a package and restarts shortly after, while
  rpm-ostreed still runs (its default idle time is 60 s, `IdleExitTimeout`).
- Suggested change: add a step `systemctl stop rpm-ostreed` right before the restart at tests/greenboot-ostree.yaml:476. By reading, the old
  code then sets no trigger and the test fails. This is the best proof for the PR.
- Style: `deployment_id_names_the_deployment_itself` works out the expected value with `deployment == &image`. A table with the expected IDs
  written out is easier to read.

### F8. Low: `After=rpm-ostreed.service` has lost its reason
- usr/lib/systemd/system/greenboot-set-rollback-trigger.service:4. Commit 31f79eb added it "to fix null next deployment ID in rpm-ostree
  deployment". It does not help when the daemon has already exited, and the patched code does not need it. It is harmless.
- Suggested change: remove it in the same PR, or say why it stays.

### F9. Very low: small points
- A deployment staged for another stateroot: bootc lists it under `otherDeployments`, not `staged` (crates/lib/src/status.rs, `get_status`:
  the partition by `osname`). rpm-ostree marks it as staged. The old layered path found it, the patch says "nothing staged".
- bootc v1.6.0 prints "Waiting for sysroot lock..." on **stdout** when another program holds the lock
  (v1.6.0 crates/ostree-ext/src/sysroot.rs:47). The JSON then does not parse. The released code fails there too, silently; the patch reports it.
  In v1.12.0 and main the lock code is different; main writes to stderr.
- The text "names neither image nor checksum" is also used for an image without a digest. "has no usable ID" would fit both.
- `get_staged_deployment_id` is public in the library and its return type changes. The binary is the only caller in this repository.
- Two deployments of the same image with different kernel arguments have the same ID, as before. The comment "depends only on the deployment
  itself" is right, but the ID is not unique.

## The six questions

**1. Compiles, tests pass? Yes, by reading (high confidence).**
- Types: `id` is `Option<&Value>` in both match arms; `and_then(Value::as_str)`, `map(|id| Some(..))`, `ok_or_else` gives
  `Result<Option<String>>`. `Value::pointer` and `Value::get` with `&str` exist in the locked serde_json 1.0.157.
- `json!` with `&Value` variables: the macro calls `to_value(&expr)`, and `&&Value` can be serialized. `deployment == &image` compares `&Value`
  with `&Value`.
- `{key}` inside `anyhow!("...")`: a single literal goes to `format_args!` (anyhow 1.0.105), so it is filled in. `{:#}` prints the whole chain;
  each expected text is part of it.
- Imports: all are used, in the code (`Context`, `anyhow!`, `bail!`, `Path`, `Command`) and in the tests. No unused function is left.
- clippy: I expect no warning. CI runs `cargo clippy -- -D warnings`, which does not cover test code.
- The older tests in src/main.rs still fit: their bootc stub ignores its arguments, and without `/run/ostree-booted` the result is still `Unknown`.
- On the old code: all four tests fail to compile there (new functions). By behaviour:
  `deployment_id_names_the_deployment_itself`, `deployment_id_needs_no_rpm_ostree` and `unreadable_deployment_id_is_an_error` describe things the old
  code got wrong. `nothing_staged_is_not_an_error` describes what the old code also did; it guards the new error path. None is empty.

**2. Are the IDs right? Yes (high confidence).**
- bootc: `checksum: deployment.csum()` (crates/lib/src/status.rs, `boot_entry_from_deployment`). rpm-ostree: `dict.insert("checksum",
  deployment.csum())` (rust/src/daemon.rs:138). Same ostree call, so equal, also for layered ones; the base commit is a separate key
  (`base-checksum`).
- `ostree.checksum` exists in v0.1.9, v1.1.0, v1.6.0 and main and is filled for every ostree deployment. `imageDigest` is a required field of
  `image`, so an image without digest does not come from bootc; the patch reports an error for it and does not guess.
- composefs backend: the entry has an image digest and no `ostree`. The digest is used, as before. The unit needs
  `ostree-finalize-staged.service` and `/run/ostree-booted`, so I do not expect it to run there (not checked).
- Triggers across versions:

| Booted -> staged | Released version writes | Patched version reads | Match |
|---|---|---|---|
| image -> image | digest | digest | yes |
| layered -> layered | checksum (if the daemon runs) | checksum | yes |
| layered -> image | checksum (if the daemon runs) | digest | **no**, see F4 |
| image -> layered | nothing | - | no trigger |

  Written by the patched version and read by a released one: matches in all four rows.

**3.** See F3.

**4. The non-zero exit does no harm (high confidence).**
- systemd ends a stop job as "done" also when the unit ends as failed (src/core/unit.c, `unit_process_job`, `JOB_STOP`:
  `UNIT_IS_INACTIVE_OR_FAILED` gives `JOB_DONE`). So `ostree-finalize-staged.service` still stops afterwards and writes the update.
  `RequiredBy=` acts on a failed *start*, not on a failed stop. The shutdown goes on. The update goes in without a trigger, as
  before, but the journal now shows a failed unit.
- The command could already exit non-zero before (a failed `/boot` remount or grub2-editenv).
- bootc missing: before "nothing to do" and exit 0, now a failed unit at each shutdown with a staged update. No trigger in both cases, so the new
  message is the honest one. rpm-ostree itself requires bootc (packaging/rpm-ostree.spec:183), so this should be rare.
- Not an ostree system: exit 0 as before (src/lib/handler.rs:72-75). Container: exit 0 as before (src/main.rs:638-641). Nothing staged: exit 0.
- One side effect: systemd runs further `ExecStop=` lines only after a success (src/core/service.c, `f == SERVICE_SUCCESS`). A distribution's
  drop-in with a second `ExecStop=` on this unit is now skipped when bootc fails. Before, it ran.
- Load at shutdown: one bootc call instead of two calls (bootc and rpm-ostree, or bootc twice). The released code already needed bootc at that
  moment, so the patch adds no new dependency.

**5. Nothing in the repository depends on what was removed (high confidence).**
- No test script, playbook, tmt file, README or spec line uses the removed functions, "Error parsing bootc status", "Error parsing rpm-ostree
  status" or "System detected as".
- tests/greenboot-bootc.yaml:238, 296 and 329 look for "Rollback trigger set successfully", which is unchanged.
- `get_booted_deployment_id()` without `--booted`: bootc computes the whole status first and only then filters
  (`status()` calls `get_host()`, then `filter_to_slot`). So the call fails in the same cases as before. An error still ends in `Unknown`, now with
  the reason in the log.

**6. Simpler or safer.** In this order: require `status.booted` (F2); one shared `bootc_status()` helper that also prints stderr (F5, F6); the
`systemctl stop rpm-ostreed` step in the integration test (F7); remove `After=rpm-ostreed.service` (F8). Using `ostree.checksum` for
every deployment would be simpler still, but it breaks the match with triggers of released versions on image-based systems. The patch's
choice is the better one.

## Not checked

- Nothing was compiled or run. "Compiles", "passes" and "no clippy warning" are by reading.
- No real shutdown, no GRUB fallback and no rollback was run. The traces in F1 and F3 follow the source.
- Whether removing the last layered package makes the deployment an image again for bootc (that decides how often layered -> image happens).
- Whether a system with bootc's composefs backend has `/run/ostree-booted`.
- systemd's behaviour was read in v258 only.
