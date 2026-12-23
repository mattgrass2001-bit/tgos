# Review of the image date floor (KI-09, D-088, E-176)

(Copied from the reviewer's report. Only the working tree's path and three quoted links were changed into plain text, and later words about who did the work. The points were handled as the [README](README.md) and D-088 say.)

Reviewer: independent reviewer (did not write the change). Date: 2026-12-15. Working tree: <repo> (not changed).
Method: read the diff, ran the tests, ran planted faults in copies under /tmp, read primary sources.

## Findings

Severity count: 2 high (F1, F2), 2 medium (F4, F5), 2 low (F3, F6 with 7 items). Verdict at the end: not ready.

Tests as delivered: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_image_date_floor.py` -> `17 passed in 5.18s`.

### F1 [high] One floor for two images whose dates differ: the NVIDIA take-back would still be refused

- **Where:** `lab/bases.sh:6-11` (one `IMAGE_DATE_FLOOR` for both bases, example value `2026-12-07T04:43:55Z`), `lab/image-build.sh:81-90`,
  `docs/decisions.md` D-088 "Decision" ("sets it to the bad version's date, as `skopeo inspect` names it"), `tests/test_image_date_floor.py` (only the desktop variant is run).
- **What is wrong:** TGOS publishes two images per version, `tgos` and `tgos-nvidia`, on two Bazzite bases with different creation times. The
  floor is one value for both. The instruction names "the bad version's date" in the singular and gives the desktop date as the example. For
  0.1.8 the NVIDIA image is 7 seconds later than the desktop image. A take-back built with the desktop date as the floor gives the NVIDIA
  image a date 7 seconds older than the bad NVIDIA image, and rpm-ostree refuses it ("chronologically older"). So the NVIDIA PCs with local
  changes, the case KI-09 is about, stay on the bad version.
- **Evidence:**
  - `evidence/M4/0.1.8/base/identity.txt:39` desktop base label `org.opencontainers.image.created 2026-12-07T04:43:55Z`; `:49` NVIDIA base `2026-12-07T04:44:02Z`.
  - GitHub's image check of PR 79's head (309ab40, jobs 152632217388 and 152632218289, read through the REST API):
    `building localhost/tgos:0.1.8 (... SOURCE_DATE_EPOCH=1796618635)` and `building localhost/tgos-nvidia:0.1.8 (... SOURCE_DATE_EPOCH=1796618642)`.
  - Run of the new script in a copy, floor = the documented example, NVIDIA take-back on the old NVIDIA base (`CREATED=2026-11-25T15:40:48Z`,
    `--variant nvidia-open`), with stand-ins for podman and skopeo:
    ```
    [lab 15:06:51] image date: the date floor of lab/bases.sh, 2026-12-07T04:43:55Z, which is later than the base's date 2026-11-25T15:40:48Z
    nvidia take-back SDE=1796618635 = 2026-12-07T04:43:55Z
    bad nvidia 0.1.8 date = 1796618642 (2026-12-07T04:44:02Z, evidence/M4/0.1.8/base/identity.txt:49)
    new_ts - current_ts = -7 s -> refused: chronologically older
    ```
  - ostree `_ostree_compare_timestamps` (https://raw.githubusercontent.com/ostreedev/ostree/main/src/libostree/ostree-core.c, line ~2695):
    `if (new_ts > current_ts) return TRUE; if (new_ts == current_ts || strcmp (current_rev, new_rev) == 0) return TRUE;` otherwise the
    "chronologically older" error. 7 seconds older is refused.
- **Fix:** At least (a): say in `lab/bases.sh`, D-088 and the `image.yml` comment that the floor must be the LATEST `Created` of all
  images of the bad version (`tgos` and `tgos-nvidia`; for 0.1.8 `2026-12-07T04:44:02Z`), and change the example. Better, (b) make it hard
  to get wrong: a floor per base, next to `DESKTOP_BASE` and `NVIDIA_BASE` (each image then gets its own bad version's date). As a safety
  net, (c) the manual run of `image.yml` that gives a version to all PCs can compare `Created` of the new and the current `stable` for both
  names and refuse or warn when the new one is older (this does not touch the build, so reproducibility is unaffected). Add a test that runs
  `--variant nvidia-open --base ...` with a floor (F5 shows that a floor skipped for the NVIDIA variant is not noticed today).

### F2 [high] The new unit test fails as soon as the floor is used, so the take-back's release run stops at its first step

- **Where:** `tests/test_image_date_floor.py:107-112` (`test_the_floor_comes_only_from_the_repository`, `build(tmp_path, None, ...)`).
- **What is wrong:** With `floor=None` the test builds with the floor that `lab/bases.sh` holds in the repository, and then asserts that the
  date is the base's (`BASE_CREATED = 2026-12-07T04:43:55Z`). That is only true while the floor is empty or not later than that date. As soon
  as a take-back sets the floor to a later date (which is the point of the change, and for 0.1.8 is required by F1: `04:44:02Z`), the test
  fails. `lab/release-build.sh` runs the unit tests first and stops (`die "unit tests failed"`), and so does `tests.yml` on GitHub. The
  emergency path would need a test change and its review first.
- **Evidence:** copy of the change under `/tmp/review-floor/setfloor`, `IMAGE_DATE_FLOOR="2026-12-07T04:44:02Z"` in `lab/bases.sh`:
  ```
  $ PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_base_checks.py tests/test_update_source.py tests/test_lab_scripts_executable.py tests/test_switch_from_bazzite.py tests/test_image_date_floor.py
  FAILED tests/test_image_date_floor.py::test_the_floor_comes_only_from_the_repository
  E  ... and 1796618642 == 1796618635)
  1 failed, 503 passed, 9 skipped in 17.35s
  ```
  (With the floor empty, the whole suite passes on the copy: `4325 passed, 52 skipped in 148.34s`.)
- **Fix:** Give the repository's floor a known value in that test (`build(tmp_path, EARLIER, extra_env={"IMAGE_DATE_FLOOR": LATER})`, and also
  `build(..., "", ...)`), and assert that the date is the one the repository's value gives. Add a test that runs the whole file with the
  real `lab/bases.sh` set to a later date, or a mutant that does so, so that the suite stays green when the floor is in use.

### F3 [low] No upper bound on the floor; a floor in the future is stopped only indirectly, with a misleading message

- **Where:** `lab/image-build.sh:82-83`.
- **What is wrong:** Any well-formed date is taken, also one in the future (a typing error such as `2062-12-07T04:43:55Z` for
  `2026-12-07T04:43:55Z`). Such an image would make every PC with local rpm-ostree changes that takes it refuse every later version as
  "chronologically older" until that date. It is very likely stopped before it is published, but only by a side effect:
  `--rewrite-timestamp` lowers only times LATER than `--source-date-epoch`, so with a future floor the files written during the build keep
  their real times, the build is no longer reproducible, the lab's `--repro-check` reports "image ids DIFFER" (desktop only), and GitHub's
  digest does not match the tested one (nothing is signed). The person sees a reproducibility failure, not "the floor is in the future".
- **Evidence:** the new script in a copy with stand-ins for podman and skopeo:
  ```
  [lab 15:09:37] image date: the date floor of lab/bases.sh, 2062-12-07T04:43:55Z, which is later than the base's date 2026-11-25T15:40:35Z
  podman build got: --source-date-epoch 2932692235
  [lab 15:09:37] image date: the date floor of lab/bases.sh, 9999-12-31T23:59:59Z, which is later than the base's date 2026-11-25T15:40:35Z
  podman build got: --source-date-epoch 253402300799
  ```
  buildah's `--rewrite-timestamp` (https://raw.githubusercontent.com/containers/buildah/v1.42.1/docs/buildah-build.1.md): "ensure that no
  newly added content bears a timestamp later than the value used by the --source-date-epoch flag ... by replacing any timestamps which are
  later than that value, with that value."
- **Fix:** Refuse a floor later than the time of the build, with its own message (`(( FLOOR <= $(date -u +%s) )) || die "... is in the
  future"`). It decides only whether the build runs, not what it makes, so the lab and GitHub still build the same image (GitHub builds after
  the lab). Add the case to `test_a_floor_that_is_not_a_plain_utc_date_stops_the_build`.

### F4 [medium] D-088 links to a record that does not exist, cites an experiment row that does not exist, and claims GitHub digests not yet shown

- **Where:** `docs/decisions.md` D-088 ("Decided: ... (a link to E-176 in DEVELOPMENT.md)", "Consequences: ... and on GitHub the same digests
  (a link to this folder's README.md)", "Evidence: ... a link to this folder's README.md").
- **What is wrong:**
  1. `evidence/fixes/take-back-date/README.md` is not in the change: both links are broken.
  2. There is no row E-176 in `DEVELOPMENT.md` section 4 (CLAUDE.md, "Record it": every experiment gets a row).
  3. "on GitHub the same digests" is not shown yet. The only image check on GitHub so far ran on 309ab40, the commit that added the
     empty variable "not read yet, so this build is the baseline". The `lab/image-build.sh` change is staged, not pushed, so no build of it exists.
     This is the overclaim CLAUDE.md rule 2 forbids, until the README holds the two runs and their digests.
  4. "for 0.1.8 E-145" names a row that is not on this branch or on `dev`; it is only on `origin/wip/release-0.1.8` (commit 0d0864a).
- **Evidence:**
  ```
  $ python3 -I tools/linkcheck.py . docs/decisions.md
  docs/decisions.md: missing file ../evidence/fixes/take-back-date/README.md
  docs/decisions.md: missing file ../evidence/fixes/take-back-date/README.md
  2 broken links
  $ grep -n "E-176" DEVELOPMENT.md      # (nothing)
  $ ls evidence/fixes/take-back-date/
  mutants.py  mutants.txt  same-command.py  same-command.txt
  ```
  Baseline on GitHub (PR 79 image check on 309ab40, read through the REST API): `tgos` built `sha256:fadc77664d24b46307bebf9aaa78760afae6c7a475bdebe1021c7c8e61017094`
  (image id f4861a1a...), `tgos-nvidia` built `sha256:bf005252cc7e539988e4022c0d3cfda5f21ff400363f2d0e1fd558c45cc234c2` (image id 2eb8a4ef...).
- **Fix:** Add the README (what was run, the baseline above, and the digests of the image check after the push, which must be the same),
  add the E-176 row, and until the second run exists write "to be shown by PR 79's image check" instead of "on GitHub the same digests".
  Say that E-145 is on `wip/release-0.1.8`, or link its evidence there.

### F5 [medium] Test gaps: faults the tests miss

- **Where:** `tests/test_image_date_floor.py`.
- **What is wrong:** Five planted faults of mine pass all 17 tests (each in a fresh copy under /tmp, never in the repository):
  ```
  $ python3 -I /tmp/review-floor/mut/extra_mutants.py <repo>
  MISSED  floor skipped for the NVIDIA variant: 17 passed in 5.22s
  MISSED  '>=' instead of '>' (equal floor reported as 'later'): 17 passed in 11.21s
  caught  floor log line goes to stdout instead of stderr: 3 failed, 14 passed in 4.83s
  MISSED  unset path gets an extra podman flag (also on the earlier-floor path): 17 passed in 3.21s
  MISSED  lowercase t/z accepted: 17 passed in 2.50s
  MISSED  repro-check rebuild uses the base date, not the floored one: 17 passed in 2.80s
  caught  floor read also from a second variable in the environment: 1 failed, 16 passed in 3.08s
  ```
  (script and output: `/tmp/review-floor/mut/extra_mutants.py`, `/tmp/review-floor/mut/extra_mutants.txt`). The ones that matter:
  1. **NVIDIA variant never run.** No test passes `--base ... --variant nvidia-open`, so a floor applied to one image only is not noticed (see F1).
  2. **"Unset = as before" is not pinned by a unit test.** `test_unset_the_build_command_is_the_one_without_the_floor` compares two paths of
     the NEW script with each other; a change that alters both (here an added `--inherit-annotations=true`) passes. The old-versus-new
     comparison exists only as the one-off `evidence/fixes/take-back-date/same-command.py`. Afterwards only GitHub's digest comparison
     would notice, and only at a release.
  3. `>=` for `>` only makes the record say "later than" for an equal date (a wrong statement in evidence, not a wrong image).
  4. The `--repro-check` path is not exercised; a fault there makes the lab's rebuild check fail, so it is self-revealing.
  Also: the tests use the `linux` mark from `test_update_source.py`, which skips when `jq` is missing; these tests need no `jq`, so on a
  machine without it all 17 are skipped silently (`pytest.mark.skipif(... shutil.which("jq") is None ...)`, `tests/test_update_source.py:44`).
- **Evidence:** the output above; the delivered `mutants.py` re-run gives the recorded 16 of 16 (`/tmp/review-floor/mutants-rerun.txt`).
- **Fix:** Add a test with `--variant nvidia-open --base <nvidia ref>` and a floor; add a test that compares the unset command with a frozen
  expected command (for example the `podman build` line of `same-command.txt`, with paths replaced), or state in the test's docstring that
  it does not check this; assert the "is not later" wording for the equal case; use a mark of its own that needs only bash and GNU date.

### F6 [low] Smaller points in D-088, the comments and nearby documents

1. **D-088 does not name the step its chain depends on.** The Bazzite base's own manifest carries an `org.opencontainers.image.created`
   annotation, and it is the base's CONFIG time (`2026-12-07T04:54:35.96227986Z`), not the label time that becomes SDE (`04:43:55Z`):
   `evidence/fixes/real-pc/base/prover/logs/desktop-manifest.json`, top-level `annotations`. buildah inherits base annotations
   (`--inherit-annotations`, default true) and then overwrites this one with SDE (`--created-annotation`, default true; buildah v1.42.1
   `image.go` lines 603-610: `annotations[v1.AnnotationCreated] = created.UTC().Format(time.RFC3339Nano)`). ostree-ext prefers the annotation.
   So the floor works only while that default holds. E-145 shows it held for 0.1.8 (rpm-ostree compared against `Mon Dec 7 04:43:55 2026`,
   the SDE, not 04:54:35; `origin/wip/release-0.1.8:evidence/M5/0.1.8/layered-update/downgrade-refusal.txt`). Fix: one sentence in D-088,
   and record the built image's manifest annotation next to `SOURCE_DATE_EPOCH` in `image-build.txt` (or have `release_judge.py` check that
   it equals SDE).
2. **Which date to copy.** `skopeo inspect` shows two "created" values for a TGOS image: `Created` (the image date) and the label
   `org.opencontainers.image.created` (the release date, `TGOS_RELEASED`, e.g. `2026-12-15T00:00:00Z` for 0.1.8). The comment names
   `Created`, which is right; a person who takes the label gets a later date, which still works. The value rpm-ostree actually compares is
   the one `rpm-ostree status` shows next to the version (`Version: 45.20261207-tgos.0.1.8 (2026-12-07T04:43:55Z)` in E-145). Fix: name that
   as a cross-check.
3. **Equal dates rest on a branch whose comment says the opposite.** ostree's `_ostree_compare_timestamps` says "If they're equal, ensure
   they're the same rev" but the code accepts any equal timestamp (`new_ts == current_ts || strcmp (...) == 0`). TGOS already depends on
   this for every update within one base, so the risk is not new; but a floor one second later than the bad version's latest date costs
   nothing and does not depend on it. Fix: suggest "at least one second later" in `lab/bases.sh`.
4. **A trailing comment on the floor line breaks the tests.** `IMAGE_DATE_FLOOR="2026-12-15T00:00:00Z" # bad 0.1.8` works in the script
   (checked), but `checkout()` (`^IMAGE_DATE_FLOOR=".*"$`, `assert n == 1`) and `test_the_floor_comes_only_from_the_repository` fail, and
   `same-command.py` reports "no IMAGE_DATE_FLOOR". Fix: say "on a line of its own, no comment after it" in `lab/bases.sh`.
5. **Old wording left.** `lab/image-build.sh:11-12` (also printed by `--help`): "a fixed SOURCE_DATE_EPOCH (base image creation time)";
   KI-09 in `docs/known-issues.md` does not mention D-088 as the planned, untested remedy. `image/README.md:249`, the docstring of
   `tgos_version()` in `image/files/usr/libexec/tgos/tgos-failed-updates` (~line 441) and `docs/install-and-recovery.md:563` say the image
   date is the base's; they stay true while the floor is empty. Note: `image/README.md` and `image/files/` are in the build context, so
   changing them changes the image digest; they must wait for a change that changes the image anyway. Fix: update the `lab/` header and
   KI-09 now; the others with the next image change.
6. **The PR's image check runs only because of the comment in `image.yml`.** `.github/workflows/image-check.yml` `paths:` includes
   `lab/bases.sh` but not `lab/image-build.sh` or `lab/lib.sh`, although both decide the image. Pre-existing, not caused by this change.
   Fix: add both paths.
7. `lab/release-build.sh:64` pipes the build through `| quiet | tail -4`, so the person running a take-back release does not see the
   "image date:" line; it is only in `image-build.txt`. Fix: have `release.txt` repeat it.

## What holds (checked, no finding)

- **Hard condition 1 (unset = before).** Holds for everything the script controls. With stand-ins for podman and skopeo, the old script
  (`origin/dev` 681cc58) and the new one make the same calls apart from the name of `mktemp -d`, produce the same context tree (634
  entries: names, times, modes, sizes) and the same `ctx.sha256`, and write the same log lines to stderr (my run in
  `/tmp/review-floor/work`, `tree-old.txt`/`tree-new.txt`). The delivered `same-command.py` re-run gives the recorded result
  (`/tmp/review-floor/same-command-rerun.txt`). `lab/bases.sh` is not in the build context (`parts=(image src/tgos data packaging)`), so
  the new lines there cannot change the image. The GitHub digests are the remaining proof (F4).
- **Hard condition 2 (applied only when set).** `[[ -n "${IMAGE_DATE_FLOOR:-}" ]]` guards all new behaviour; `FLOOR` is used only inside it.
- **Hard condition 3 (lab = GitHub).** `.github/scripts/build-in-container.sh` runs `bash /repo/lab/image-build.sh`, which sources
  `/repo/lab/bases.sh` itself; `IMAGE_DATE_FLOOR=""` is a plain assignment, so neither an exported variable in the parent nor the job's
  environment can change it (the test covers the environment case). The floor is in the image-check `paths:` via `lab/bases.sh`.
- **Bash under `set -euo pipefail`.** `A && FLOOR=$(...) || die` is safe under `set -e` (a failure of the form check or of `date` reaches
  `die`); `${IMAGE_DATE_FLOOR:-}` is safe under `set -u`; `log` goes to stderr. Every path run in a copy: empty -> base date, no line;
  later -> floor; earlier, equal, year 0000 -> base date with the "is not later" line; `2026-12-07T04:43:56Z` -> one second later;
  `2026-02-30`, trailing space, embedded quote -> refused with the message; `$(echo ...)`, single quotes, no quotes, trailing comment in
  `bases.sh` -> the shell's own expansion, then accepted. GNU `date` refuses hour 24, second 60, month 0, day 0 and 29 February of 2026.
- **Other consumers.** `lab/release-build.sh` (stops on a failed build through `pipefail`), `lab/release_judge.py` (does not parse
  `image-build.txt`'s header), `lab/updates-back-test.sh` (reads the image's `.Created`, works with any date), `lab/github-scripts-test.sh`,
  `lab/bazzite-switch-test.sh`, `.github/scripts/common.sh` and `build-in-container.sh` (only source `bases.sh`): none uses `FLOOR`,
  `FLOOR_NOTE` or `IMAGE_DATE_FLOOR`, and none breaks on the extra log line. The whole unit suite passes on a copy of the change:
  `4325 passed, 52 skipped`. No personal data in the staged diff (CLAUDE.md rule 4 scan: no hits).
- **D-088's sources.**
  - ostree-ext (https://raw.githubusercontent.com/bootc-dev/bootc/main/crates/ostree-ext/src/container/store.rs, read 2026-12-15):
    `timestamp_of_manifest_or_config` takes `manifest.annotations()[org.opencontainers.image.created]`, else `config.created()`, and the
    merge commit is written with it (`let timestamp = timestamp_of_manifest_or_config(&import.manifest, &import.config)`). As D-088 says.
  - rpm-ostree (https://raw.githubusercontent.com/coreos/rpm-ostree/main/src/daemon/rpmostree-sysroot-upgrader.cxx,
    `rpmostree_sysroot_upgrader_pull_base`): for a container refspec `new_base_rev = import->merge_commit`, then unless `allow_older`,
    `ostree_sysroot_upgrader_check_timestamps (self->repo, self->base_revision, new_base_rev, error)` with the prefix "While checking
    against deployment timestamp"; `base_revision` is the deployment's base layer (`rpmostree_deployment_get_base_layer`), so local
    packages do not change the compared date.
  - ostree (https://raw.githubusercontent.com/ostreedev/ostree/main/src/libostree/ostree-sysroot-upgrader.c and `ostree-core.c`):
    `ostree_sysroot_upgrader_check_timestamps` compares `ostree_commit_get_timestamp` of both; `_ostree_compare_timestamps` accepts a later
    or EQUAL timestamp. So D-088's equal-date case is accepted (and E-055's same-date run agrees).
  - podman/buildah `--source-date-epoch` (https://raw.githubusercontent.com/containers/podman/main/docs/source/markdown/options/source-date-epoch.md):
    "the image configuration's "created" timestamp is always set to the time specified"; `--created-annotation` (default on) sets the
    manifest annotation to the same time. Seen on a real 0.1.8 image: E-145's refusal names `Mon Dec 7 04:43:55 2026`, the SDE.
  - The Containerfile declares no `ARG SOURCE_DATE_EPOCH`, so the floor changes no file content through a build argument.
- **Where the floor lives.** `lab/bases.sh` is a good home: both builders source it, it is already the one home of the bases, and it is
  in the image-check paths. Keeping the floor after a newer base arrives does no harm: it then has no effect (`FLOOR > SDE` is false), and
  it keeps protecting if a later version ever goes back to an older base. The only harm of keeping it is a stale value that looks
  meaningful; F1's per-image form would make that clearer.

## Verdict

**Not ready.** The unset case meets the three conditions set for the release as far as can be shown without GitHub (F4 lists the missing
GitHub proof). But the change does not yet do what it is for: the documented procedure leaves NVIDIA PCs on the bad version (F1, high),
and the new test fails the moment the floor is used, which would stop the take-back's release run at its first step (F2, high). D-088 links
to a record that does not exist and claims GitHub digests not yet built (F4, medium), and the tests miss the NVIDIA case and do not pin
"unset = before" (F5, medium). F3 and F6 are low.

Minimum to be ready: F1 (rule or per-image floors, plus an NVIDIA test), F2, F4 (README with both GitHub runs, E-176 row, wording), and
the NVIDIA test from F5.
