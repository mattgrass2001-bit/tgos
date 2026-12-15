# Review of lab/updates-back-test.sh and the "VM test of back" unit test (commit 5f5fe0a)

Reviewer: independent (did not write the change). Method: read the script, the program it drives, the sibling lab scripts,
upstream sources (uupd, bootc, ostree, greenboot, grub2), and ran the unit test. Findings are added as found.

## Findings

### L-1 (low) `--help` prints three lines of code
Line 31: `sed -n '2,27p' "$0"` prints lines 2 to 27, but the header ends at line 24; lines 25 to 27 are `source ...`, `need ...` and
`FROM=""; IMAGE=...`. Fix: `sed -n '2,24p'`.

### L-2 (low) `publish` hides a failed `skopeo copy` and prints whatever digest the address already has
Lines 74-79, 164, 185. `DA=$(publish older)` runs `publish` in a command substitution. Bash does not pass `errexit` into a command
substitution (no `shopt -s inherit_errexit` in lab/lib.sh), so a failed `skopeo copy` (registry down, passphrase file missing, disk full)
does not stop the function: `skopeo inspect` then prints the digest that `registry.tgos.lab:5000/tgos:back-test` already serves, for
example the "newer" image of an earlier run. For `newer` the guard on line 188 catches it (`DA == DB`), but it only prints FAILED and the
run goes on for half an hour; for `older` on a second run the VM is switched to the previous run's newer image and every later line fails
with confusing words. The same holds for `variant older` (line 162): called on the left of `&&`, its `podman build` failure is ignored.
Fix: `skopeo copy ... >&2 || return 1` in `publish`, `podman build ... >/dev/null || return 1` in `variant`, and after each
`D?=$(publish ...)` a `[[ $D? == sha256:* ]] || { bad "..."; exit 1; }` (inside the group an `exit 1` reaches the "stopped early" line).
Also check the snapshot exists (`vm-snapshot.sh list` or the folder) before the minutes of building and pushing.

### L-3 (medium) Case 2 can end in RESULT: PASS without its main claim judged
Lines 236-249. Whether "back refuses while the daily update runs" is judged depends on a race: `back` is judged only if `uupd.service`
is still `activating|deactivating` when it is read after `back`; otherwise the line `(not judged: ...)` is printed and the run can still
end in `RESULT: PASS (N checks)`. docs/build-and-test.md's row says the test runs back "while it runs". In practice uupd needs more
than the 1-2 s that `back` takes, so the branch is rare, but when it happens (uupd exits at once: lock taken, a hardware check, or a
start job still queued behind an `After=` unit, which `systemctl show -p ActiveState` and `systemctl is-active` report as `inactive`)
the evidence says PASS for a case it did not show. Fix (deterministic, gone at the next restart): before the start,
`sudo mkdir -p /run/systemd/system/uupd.service.d && printf '[Service]\nExecStartPre=/usr/bin/sleep 60\n' | sudo tee .../99-lab-hold.conf && sudo systemctl daemon-reload`
(drop-ins from /run and /usr/lib are merged, and the unit is `activating` from its first ExecStartPre= on), then remove the file and
`daemon-reload` after the wait; and make the "not judged" branch a `bad` line instead of a note.

### L-4 (medium) The two lab versions have build-time dates, so the run cannot catch ordering by time (D-085, review R-2)
Lines 68-73, 162, 193-195. `podman build` of a `FROM IMAGE` + `LABEL` file without `--timestamp`/`--source-date-epoch` gives each
variant a config `created` of its build time; "older" is built first. ostree-ext takes the commit timestamp from the manifest's
`org.opencontainers.image.created` annotation or else the config's `created`
(bootc `crates/ostree-ext/src/container/store.rs`, `timestamp_of_manifest_or_config`), and rpm-ostree shows that as `timestamp`. So in
the VM the newer version also has the later timestamp, unlike real TGOS versions on one base (0.1.6 and 0.1.7 were both
`45.20261125-tgos.*`, evidence/M5/0.1.7/github-update.txt line 57). A `back` that ordered by time (the R-2 fault of the first draft) would pass every case of this run. The print at lines
193-195, under the words "TGOS images carry their Bazzite base's date", will show two different, correctly ordered times; and the
README's "Not shown" item "What rpm-ostree really shows for two TGOS versions (... .timestamp)" is not closed by this run, because these
are lab variants. Fix: build both variants with the same `--timestamp` as IMAGE (`podman image inspect -f '{{.Created.Unix}}'`), or give
"newer" an earlier `--timestamp` than "older", so that only the TGOS number can tell them apart; say in the comment which it is.

### L-5 (low) The unit test matches words per case, not per command output, so it passes for some wrong lab scripts
tests/test_failed_updates.py, `run_the_lab_cases`/`take`: all output and log lines of one case are joined, and each `prog` word must
appear somewhere in it. The lab script judges each word against one command's output (`$o` of one `back`, or of `journal`). Two
planted faults in a copy of the checkout (/tmp/rv-mut), each kept by the unit test (`2 passed`) although the lab run would fail:
(a) `prog "$o" "Already done: $VA"` added after line 219, i.e. on the first root answer, which says "Done. Restart ..."; (b) line 252
changed to `x=$(journal uupd.service)`, so lines 253-254 judge the journal words against `back`'s output. A fault that moves a word to
another case is caught (`1 failed`). The evidence README's sentence ("checks that the program says each of them in that case") is
accurate; the limit should be said, or the test should take one output per `o=$(...)` of the lab script (parse `o=$(back ...)`,
`o=$(journal ...)` and map each to the stand-in's printed output or log of that step).

### L-6 (low) The run as the person has no time limit
Line 209, `back y` without sudo. The test relies on pkexec finding no authentication agent (exit 127). If the lab user ever has a
graphical session with a polkit agent that polkit uses for this caller, pkexec waits for a password window that nobody answers and the
whole run hangs. Fix: `timeout 120` before `ujust` in `back()` when `$2` is empty, and judge `rc=127` there with `has`.

### L-7 (low) Two diagnostic lines say less than they could
Line 176 asks for `back-now` in the snapshot's version, before the switch: that version has no `back` by design, so it prints `0` and
`no /usr/libexec/...` (`grep -c` exits 1 on 0 matches), which reads like a fault. Asking after the restart into the older version
(after line 182) would show that the VM runs the program under test. The evidence also does not name what was tested: add IMAGE's
digest and `org.opencontainers.image.revision`, and `git -C "$REPO" rev-parse HEAD`, to the first step's lines (CLAUDE.md: say "with
which version").

### L-8 (low) "0.1.8 has no `back`" is true of the current candidate only
Script line 7, evidence README line 67, docs/build-and-test.md row. `back` (PR 60, 26f2253) is on `origin/dev`; 0.1.8's candidate 3
(`3e08846`) is 19 commits before it, but D-065 lets a later candidate be pinned from `dev`, which would carry `back`. The script itself
checks the image (`grep back-now`), so only the words are at risk. Say "0.1.8's release candidate 3 (`3e08846`) has no `back`".

### L-9 (low) uupd's own restart is not mentioned
Upstream `uupd.service` (ublue-os/uupd, main) has `Restart=on-failure`, `RestartSec=60s`, `StartLimitBurst=3`. If a run fails (a
Flatpak or Homebrew module, for example), `systemctl start` on line 189 returns at the first failure (the job fails when the unit passes
through `failed`; systemd `src/core/unit.c`, `unit_process_job`) while systemd starts uupd again 60 s later in the background, which
then runs during the step's restart. This does no harm here (nothing is listed yet, `after` returns at once), and the case 2 wait
(line 250) rightly keeps waiting through `auto-restart` (it maps to `activating`, `src/core/service.c` line 105). Worth one comment line so
that a reader of `vm.txt` is not surprised by two uupd runs. Bazzite's packaged uupd may differ from `main` (not read).

## Checked and found right (with the source)

- **Origins and references.** `bootc switch --enforce-container-sigpolicy` writes `ostree-image-signed:docker://ADDR`
  (seen in evidence/M5/0.1.7/github-update.txt line 20 for GitHub's address); `bootc upgrade` keeps the origin. `state()`'s
  `re.sub(r"^ostree-[a-z-]+:(docker://)?", "")` is the program's own `address()`, so `@...` appears only for the snapshot's entry.
- **`version` = `org.opencontainers.image.version`.** ostree-ext `version_for_config` tries `LABEL_OCI_VERSION` before `version`
  (bootc `crates/ostree-ext/src/container/mod.rs` lines 468-477), and rpm-ostree puts the image state's version into the deployment's
  `version` (`src/daemon/rpmostreed-deployment-utils.cxx` lines 225-228). The newer variant keeps the old `version` label; that is
  harmless because the OCI label wins.
- **A label-only variant is a deployment of its own.** It has its own config and manifest digest; the merge commit's metadata holds
  the manifest digest, the manifest and the config (store.rs, around line 1772), so its checksum differs too. Signatures go per manifest
  digest (`sha256-<digest>.sig` with sigstore attachments, as image-update-test.sh's comment and its passed negative tests show); "older"
  keeps its signature after the tag moves.
- **What a restart keeps.** Finalizing a staged deployment calls `ostree_sysroot_simple_write_deployment` with `NO_CLEAN` only
  (ostree `ostree-sysroot-deploy.c` ~4149-4155), which keeps the new, the booted, the merge and pinned deployments and drops the rest
  (`ostree-sysroot.c` lines 2200-2211, `main`). So the snapshot's entry goes at the restart of step 2, and the old copy of the newer version at the
  restart of case 5; the expectations hold with or without the prefix rule. A restart without a staged deployment prunes nothing.
- **bootc upgrade stages the newer image while it sits in the boot menu as the other entry** (cli.rs `upgrade`: only "staged
  unchanged" and "booted unchanged" stop it); `deploy()` calls `stage_tree_with_options` without looking at other deployments. So the
  daily update of case 2 and `sudo bootc upgrade` of case 5 load it as the test expects.
- **uupd.service is `Type=oneshot`** (ublue-os/uupd `uupd.service`). Its ExecStartPre/ExecStart run in `activating`, ExecStopPost in
  `deactivating` (systemd `src/core/service.c` lines 80-97); a `systemctl start` job ends only when the unit is inactive or failed
  (`src/core/unit.c` `unit_process_job`), so line 189 returns after TGOS's `after` has run.
- **rpm-ostree cleanup -p removes a staged deployment made by bootc** (`rpmostree_syscore_filter_deployments` drops every unpinned
  entry before the booted one; the staged one is first). **`rpm-ostree status` is not stale after `ostree admin set-default`**: the
  client calls the daemon's `Reload` before it reads (`src/app/rpmostree-clientlib.cxx` line 214).
- **GRUB's next_entry with a BLS id.** Fedora's blscfg gives each entry the id of its file name without `.conf`
  (rhboot/grub2 `fedora-43` `grub-core/commands/blscfg.c` lines 773-802 and 958), and TGOS's custom.cfg block sets
  `default="${next_entry}"` (src/tgos/bootentries.py ~644-648). The lab's titles end in `(ostree:N)` and the files are `ostree-1.conf`,
  `ostree-2.conf` (many lab logs). Not yet seen working with a BLS id in a VM, only with `tgos-general-N`.
- **greenboot does not take the boot-menu starts of cases 4 and 6 for a GRUB fallback.** greenboot-rs 0.16.6/0.16.7
  `detect_grub_fallback` compares `greenboot_next_deployment_id` with the booted image digest (`handler.rs` `get_bootc_deployment_id`
  reads `imageDigest`). That id is written only by `greenboot-set-rollback-trigger.service`'s `ExecStop` at a shutdown with a staged
  deployment (unit `RequiredBy=ostree-finalize-staged.service`; `main.rs` `SetRollbackTrigger` returns "No staged deployment found"
  otherwise) and is cleared after every healthy start. No update is staged at the shutdowns before cases 4 and 6 (case 2's loaded copy is
  removed before its shutdown), so both starts are `NormalBoot`: no rollback. greenboot logs a green.d script's stdout at info
  (`greenboot.rs` lines 158-164), so `record`'s lines reach the journal; the filter of `journal()` keeps all three expected lines
  (checked with sample lines).
- **pkexec over ssh** without an agent and without a terminal exits 127, which `back` turns into "Nothing changed: pkexec could not get
  permission"; no polkit rule in the image lets `wheel` through.
- **ujust exit codes** pass through: `sudo ujust tgos-updates hold` answered `n` gave `rc=1` with "error: recipe ... failed with exit
  code 1" (evidence/M5/0.1.7/github-update.txt lines 55-62).
- **Bash under `set -euo pipefail` in `{ ... } | tee`.** Every helper that talks to the VM ends in `|| true` or `|| echo`; a failure of
  `registry`, `revert`, `vm-start`, `guest-trust`, `variant newer` or `podman image inspect` ends the group, and the `||` after `tee`
  writes the "stopped early" FAILED line, so a stop is never a PASS. The remote command strings come out as intended (stubbed `gssh`:
  `printf '%s\n' 'y' | sudo ujust tgos-updates back 2>&1; echo rc=$?`, the journal pipeline with `"module":"system"` unquoted right).
  `expect_state` with a partial digest fails; the prefix rule only allows entries after the expected ones.
- **Fixed strings.** No judged string is satisfied by an earlier line of the same output for a wrong reason: where a word also appears
  in the description before the question ("No restart is needed."), `Done. $VA` and `rc=0` are judged on the same output.
- **Unit test.** `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_failed_updates.py -k vm_test`: 2 passed; the
  whole file: 112 passed. Its stand-in sequence follows the lab's cases in order (it skips the switch and the first daily update, which
  have an empty list, and it does not prune at a restart, which changes no word).
- **Docs.** The build-and-test row, status.md, the E-170 row and the evidence README all say the test is written and not run, with
  [UNTESTED] where the project uses it; nothing claims VIRTUAL. **Personal data:** none in the diff (the CLAUDE.md grep finds only the
  attribution address).

## Not checked

- The versions that Bazzite 45.20261207 ships (bootc, ostree, rpm-ostree, uupd, polkit) were not read; upstream `main` and greenboot-rs
  0.16.6/0.16.7 were. That buildah adds no layer for `LABEL` was not read in its source (it does not matter: distinct digests are enough).

## Verdict

**Ready to run; no blocker found.** The cases, the expected words and the expected boot-menu orders match what the real ostree,
rpm-ostree, bootc, systemd, GRUB and greenboot do, as far as their sources show. Before the lab run, fix L-3 (make case 2 deterministic,
so a PASS always includes it) and L-4 (equal or reversed timestamps, so the run can catch ordering by time); both are a few lines. L-2
saves a wasted half hour when a push fails. The rest are low.

## How each finding was handled (by the author of the lab test)

| Finding | Change |
|---|---|
| L-1 | `--help` prints the header up to its `# Evidence:` line, whatever its length. |
| L-2 | `variant` and `publish` return an error themselves (`|| return 1`); each image and each push is checked (`sha256:` digest, the two digests differ) and stops the run with a FAILED line; the snapshot is checked before anything is built. |
| L-3 | Case 2 holds the daily update for 60 s at its start with a lab-only drop-in in `/run` (read after TGOS's `20-tgos-failed-updates.conf`, removed after use), and a `back` that did not ask while the update ran is now a FAILED line, not a note. |
| L-4 | Both images are made with `--timestamp`: the older one with IMAGE's time, the newer one a day earlier, as a later TGOS version on an older Bazzite base. The run judges that rpm-ostree shows the newer version with the earlier commit time, so a `back` that went by the time would go the wrong way and fail. |
| L-5 | The unit test now matches each word in the output of one command, as the lab test does: each `o=$(...)` of the lab test is paired with one stand-in output of the same kind (back or journal), and the `lacks` lines are checked too. Both faults of the reviewer now fail it ([vm-test-check.txt](vm-test-check.txt), faults 7 and 8). |
| L-6 | Every `ujust tgos-updates back` runs under `timeout 300`; the person's run judges the status 127. |
| L-7 | The check for the program under test moved to the start of the older version (judged); the evidence begins with this checkout's commit and IMAGE's id, revision and creation time. |
| L-8 | The wording names 0.1.8's candidate 4 (`ec446e5`, which has no `back`) and the commit that brought it (`26f2253`), and mentions GitHub's developer build as a source of IMAGE. |
| L-9 | One comment line at the first start of `uupd.service` says that upstream's unit restarts it 60 s after a failure. |
