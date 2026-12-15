# Independent review of K-10 "Kernel and initrd of a published TGOS release" (E-211)

Reviewed: commits `8054a83..85b48a2` (`git diff 8054a83 HEAD`), roadmap task 6, threat-model risk R10. The reviewer did
not write the change. Date: 2026-12-15. Everything here ran in a cloud container: no VM, no PC. Verification level of all
results below: UNIT, on the lab's VIRTUAL vectors, plus two published registry images read over the network.

## What was checked

- Read: `CLAUDE.md`, `docs/security-invariants.md`, the module docstrings of `bootfiles.py`, `measured.py`, `checks.py`,
  `authenticode.py`, `tools/bootfiles.py`, the diff of `image/build/build.sh`, `tests/conftest.py`, `tests/test_boot_files.py`,
  the dashboard's grouping code, the threat model §4.4 and R10, the roadmap task 6, and the docs that list the verdict's checks.
- Ran `tests/test_boot_files.py` (47 passed) and the whole suite on `85b48a2`: **4791 passed, 64 skipped**
  ([output](whole-suite-85b48a2.txt)).
- Wrote [test_k10_review.py](test_k10_review.py): 21 pass, 2 `xfail(strict=True)` that mark findings
  ([output](review-tests-85b48a2.txt)). Run it with
  `cd <repo> && PYTHONPATH=src:tests python3 -m pytest -q -p no:cacheprovider evidence/fixes/boot-files/review/test_k10_review.py`.
  It lies outside `tests/`, so `tests/conftest.py` (the Fedora test-only entry) never applies to it.
- Planted 16 faults in a copy of `src/` ([mutants.py](mutants.py), [result](mutants-85b48a2.txt)).
- Ran the build gate's own heredoc through bash with the same `set -xeuo pipefail ... | tee` pipeline on made-up image roots
  ([gate_run.py](gate_run.py), [result](gate-run-85b48a2.txt)).
- Confirmed two entries of `data/reference/boot-files.json` with an independent script ([stream_check.py](stream_check.py)): its
  own Authenticode code (checked first against the Fedora 45 shim 16.1-7 fixture, whose digest `shim-allowlist.json` names) and
  its own anonymous ghcr.io pull, with manifest, config and every streamed layer checked against their digests.

## Findings

| ID | Severity | Short |
|---|---|---|
| RB-1 | high (scope, claim) | An exchanged initrd still gives `met` when the word `tgos.mode=protected` is dropped; K-10 does not pin the deployment |
| RB-2 | medium | A withdrawal is undone by the union with other deployments' lists (local status, and a verifier on a TGOS host) |
| RB-8 | medium (false fail) | Every PC with a locally built initramfs (`ujust setup-luks-tpm-unlock`, `rpm-ostree initramfs --enable`, `initramfs-etc`) is `not_met` in Protected Gaming Mode; the remediation removes the TPM disk unlock without saying so |
| RB-3 | low (by design) | Locally, any `boot-files.json` under `/ostree/deploy/*/deploy/*/...` counts, without any check |
| RB-4 | low | The docstring says a remote verifier uses its own copy only; on a TGOS host it does not, and one test is not hermetic there |
| RB-5 | low | K-10 does not tie the PCR 9 digests after the kernel to GRUB's `initrd` command in PCR 8 |
| RB-6 | low (privacy) | Every signed result carries the verifier's absolute path of its list |
| RB-7 | low | Dashboard, docs and records not yet updated for a 15th counted check |
| RB-9 | note | False-fail risks to watch (not bugs today) |
| RB-10 | low | Test gaps: 4 planted faults survive |
| RB-11 | low | `tools/bootfiles.py`: smaller correctness points |
| RB-12 | note | K-10 checks PCR 9's binding but not PCR 4's or PCR 8's |
| RB-13 | note | "Shown on real boots" in the docstring means lab VMs |

### RB-1 (high, scope and claim): `met` does not depend on the initrd, and the deployment is not pinned

**What.** K-10 is n/a unless the measured command line contains `tgos.mode=protected` (`checks.py` line 711). Root can rebuild
the initrd and boot the protected entry's line without that one word, keeping every parameter Epic's list needs. K-10 and
PM-2 are then n/a and the verdict is `met` (locally) or `met_on_virtual_tpm` (the real Verifier with swtpm). This is the
situation R10 describes ("Root can rebuild it and keep the measured line unchanged; the verdict stays met"), changed by one
word. Second half: K-10 reads only PCR 4 and PCR 9. The `ostree=` word that selects the deployment is not read, and any image
built on a listed Bazzite base boots the same kernel and initramfs as TGOS (that is how the list was made). So any such
image, also a hostile one, passes K-10 in Protected Gaming Mode.

**Reproducer.** `test_rb1_demo_without_the_protected_marker_an_exchanged_initrd_still_gives_met` (local and real Verifier),
`test_rb1_demo_k10_does_not_pin_the_deployment`.

**Assessment.** The code does what D-009's rule says ("a distribution that meets Epic's list is judged by the same rules").
The risk is the claim: roadmap task 6 and R10 must not say that an exchanged initrd now gives `not_met`. It does so only on a
boot that keeps the marker.

**Suggested fix.** Decide in D-106 and write it in R10: (a) keep the rule and state that K-10 covers only boots that carry the
marker, so a relying party that wants "an unchanged TGOS release" must require K-10 = pass and PM-1 = pass, not only `met`;
or (b) also apply K-10 when the PCR 4 kernel's Authenticode digest is listed, whatever the marker (a TGOS or Bazzite kernel
with a rebuilt initrd then fails; Bazzite users with `rpm-ostree initramfs --enable` would fail too); or (c) add a second,
TGOS-specific result (for example `tgos_release_unchanged`) beside Epic's verdict. Keep R10's "Deployment" bullet open.

### RB-2 (medium): a withdrawal does not survive the union

**What.** `BootFilesList.union` (`bootfiles.py` line 129) removes only identical entries. The same kernel and initrd listed
as withdrawn in one list and not withdrawn in another are two entries, and `boot_files_finding` accepts any entry that is not
withdrawn (line 203). Two real cases: (1) local status on a PC that booted an older deployment, whose kernel the newer,
installed release withdrew; (2) a verifier that runs on a TGOS PC with the installed data (as in E-064): its newer list
withdraws the kernel, its rollback deployment's older list does not. In both K-10 passes. The withdrawal is meant to be "the
home of a BYOVK deny-list" (R10).

**Reproducer.** `test_rb2_demo_the_union_lets_an_older_list_undo_the_withdrawal` (passes: K-10 PASS),
`test_rb2_a_withdrawal_survives_the_union_with_older_deployments` (xfail strict), control
`test_rb2_control_the_withdrawal_works_without_another_deployment`.

**Suggested fix.** In `union`, key entries by (Authenticode, kernel file, initrd digests) and let a withdrawal in any list win
(keep the reason). Or, in `boot_files_finding`, refuse a kernel when any entry with the same kernel and initrd is withdrawn.
The planted fault M10 (union keeps everything) then needs a test too.

### RB-8 (medium, false fail): locally built initramfs

**What.** The project's own records say that `ujust setup-luks-tpm-unlock` rebuilds the initramfs on the PC
([D-060](../../../../docs/decisions.md#d-060), [D-063](../../../../docs/decisions.md#d-063),
[install-and-recovery.md](../../../../docs/install-and-recovery.md)). Such a PC, and any PC with `rpm-ostree initramfs --enable`
or `rpm-ostree initramfs-etc --track` (ostree adds the overlay as a second `initrd` file), now gets K-10 FAIL and `not_met` in
Protected Gaming Mode. This is the intended fail-closed behaviour, and the second-file case is tested
(`test_a_second_initrd_after_the_published_one_fails`). But K-10's remediation (`rpm-ostree initramfs --disable`) does not say
that it ends the TPM disk unlock, and neither `docs/protected-gaming-mode.md` §3 nor `docs/known-issues.md` mention the
trade-off. The development PC's measured line in E-064 has no `rd.luks` word, so it is probably not affected.

**Suggested fix.** A known-issue row and a line in D-106's consequences and in protected-gaming-mode.md §3 ("a TPM disk unlock
set up with `ujust setup-luks-tpm-unlock` and a met verdict exclude each other"); say it in the remediation text. Whether
Bazzite's current recipe still rebuilds the initramfs was not checked here **[UNTESTED]**.

### RB-3 (low, by design): any file under the deploy root counts locally

**What.** `local_boot_files_sources()` reads every `/ostree/deploy/*/deploy/*/usr/lib/tgos/data/reference/boot-files.json`.
Unlike the GRUB allowlist's extra entries (each must pass `refvalues.py` structural checks), a boot-files entry cannot be
checked, so root, or `rpm-ostree rebase` to any image, can list any initrd and local K-10 passes.

**Reproducer.** `test_rb3_demo_any_file_under_the_deploy_root_counts_locally`.

**Assessment.** The threat model already says "local status trusts root by design" (§4.4, last row) and remote verifiers never
read the attester's files. **Suggested fix:** extend that §4.4 row to boot files; optionally accept only directories that
`ostree admin status` (or the `.origin` files) name as deployments.

### RB-4 (low): a verifier on a TGOS host, and a test that is not hermetic

**What.** `bootfiles.py`'s docstring (line 23) says "A remote verifier uses its own copy only". `boot_files_for()` does not know
the mode: a verifier on a booted TGOS PC with the installed data also reads that PC's deployment lists (the threat model says
so for GRUB). Consequence for the tests: CLAUDE.md runs the unit tests on the development PC, which runs TGOS. Once a release
with `boot-files.json` is installed there, `tests/test_boot_files.py::test_the_verifier_reads_its_own_list` (asserts the
source is the repository's file) fails, and every K-10 test that uses the default list also reads the PC's lists.

**Reproducer.** `test_rb4_demo_a_verifier_on_an_ostree_host_also_reads_its_deployments_lists`,
`test_rb4_demo_on_a_tgos_host_the_repository_tests_read_the_installed_lists`.

**Suggested fix.** Correct the docstring. In `tests/conftest.py`, monkeypatch `bootfiles.OSTREE_BOOTED` to a path that does not
exist for every test that does not set it itself.

### RB-5 (low): PCR 9 is not tied to GRUB's `initrd` command

**What.** K-10 reads only PCR 9's digests. If the boot entry reads the published initramfs with another GRUB command after
`linux` (for example `cat <path>`), PCR 9 holds the same sequence and K-10, MB-2, K-1 and K-6 pass, although GRUB gave the
kernel no initrd. PCR 8 holds GRUB's command text and is digest-bound, so the difference is visible.

**Reproducer.** `test_rb5_demo_the_initrd_file_read_by_another_grub_command_passes` (verdict `met`),
`test_rb5_k10_requires_grubs_initrd_command` (xfail strict).

**Assessment.** What a kernel without an initrd can do on TGOS (`root=` of another partition; x86 `initrdmem=`, which the
kernel uses only when the boot loader passed no initrd) was not tried **[UNTESTED]**. The open deployment gap (RB-1) already
gives an attacker their own userspace with K-10 PASS, so the added risk is small. **Suggested fix:** require that PCR 8 holds
exactly one `initrd` command after the single `linux` command (`mb.initrd_images`, digest-bound) and that it names as many
files as the matched entry has; let K-6 count `initrdmem=` and `initrd=` on the protected line.

### RB-6 (low, privacy): the verifier's path in every signed result

**What.** K-10's PASS detail ends "as published in `<absolute path>`" and its evidence has `"reference": <absolute path>`
(`checks.py` lines 722 and 729). A verifier run from a checkout in a home directory writes that path, with the account name,
into every result it signs and sends to the attester. Results are kept as evidence in this public repository (CLAUDE.md rule 4).

**Reproducer.** `test_rb6_demo_a_remote_result_names_the_verifiers_file_path`.

**Suggested fix.** Report the file name, the number of entries and the file's SHA-256 instead of its path.

### RB-7 (low): the 15th counted check is not yet everywhere

- Dashboard: K-10 lands in the group "Other checks" (no group or tile names it), and `GATING_TEXT`, the docstring of
  `verdict_check_ids` and the comments at `model.py` 243 and `app.py` 196 name only K-6 and PM-2
  (`test_rb7_demo_the_dashboard_files_k10_under_other_checks`).
- Docs that still say "14" or list the verdict without K-10: `docs/status.md` 91, `docs/attestation-protocol.md` 533-540,
  `docs/architecture.md` §9, `docs/requirements-matrix.md` 84, `docs/decisions.md` D-009, `docs/brief-coverage.md` 27,
  `docs/anti-cheat-trust-gap.md` 107 ("All 14 checks ... are met on one PC": K-10 never ran there), `docs/known-issues.md` KI-18.
- `docs/security-invariants.md` INV-02 names `test_verdict_counts_epics_twelve_plus_k6_and_pm2`, which this change renamed.
- D-106 and E-211 are cited in code but exist in no record yet; R10 and roadmap task 6 are not updated; `build.sh` refers to
  `docs/build-and-test.md` "Changing the base", which does not exist.
- `tgos status`, the verifier's result, `tgos games` and `data/games/games.yaml` handle K-10 consistently: the CLI prints every
  check, the games profile equals `VERDICT_CHECKS` (tested), and the dashboard shows a status without K-10 as not evaluated.

### RB-9 (note): false-fail risks to watch

- A future GRUB or kernel that measures into PCR 9 after the initrd fails K-10 (and MB-2, which already refuses EFI-stub tags):
  for example GRUB entering the kernel through its PE entry point, or an initrd passed by LoadFile2, which the EFI stub
  measures a second time into PCR 9. Today's Fedora GRUB 2.12-83 uses the handover entry (genuine vectors).
- A verifier older than the PC's release fails every PC on a new base. Developer builds on a new base fail against a release
  verifier. Acceptable fail-closed; the release steps should publish the list with or before the images.
- An entry added on `dev` for the next base before its release counts on any verifier built from that tree.
- The NVIDIA entries were never seen in a measured boot (registry only). K-10 never ran on the physical PC; the 0.1.7 result
  of E-064 shows only that MB-2's label check and the IMA seal passed (no PCR 0-9 extension after the kernel started).
- Honest-boot variants that were checked and pass or fail as intended: the kernel file is measured once by Fedora's GRUB
  (vectors), a rollback to 0.1.6/0.1.7/0.1.8 is listed, a mixed desktop kernel with the NVIDIA initrd passes as the NVIDIA
  entry, `initramfs-etc` and a second `initrd` file fail with the right text.

### RB-10 (low): test gaps

16 planted faults ([result](mutants-85b48a2.txt)). Caught by `tests/test_boot_files.py`: M01-M03, M05, M06, M09, M11, M13-M15.
Caught only by this review's tests: M04 (EV_NO_ACTION counted in PCR 9) and M12 (a pinned verifier reads the host's
deployment lists). Survive: M07 (`kernel_loads == 1` dropped; harmless today, two `linux` commands fail through PCR 4 or PCR 9
anyway), M08 (the matched entry's kernel file not compared; harmless while `verify` forbids two files per Authenticode
digest), M10 (union keeps duplicates and conflicting withdrawals: RB-2), M16 (equivalent: unreachable after the
"measured N times" check). Also: 45 of the 47 tests fail on `8054a83` mostly by `ImportError` or `KeyError: 'K-10'`, which
shows the check is new, not that each test catches its fault; the planted faults above are the better measure. There is no
test that every version in `release/tested-images.json` has an entry for both images (the reviewer checked it by hand: all
six pairs match, with the right published digests).

### RB-11 (low): `tools/bootfiles.py`

The registry reader checks the manifest, the config and every layer it streams against their digests, for gzip and zstd
(the reviewer's script and the tool give the same values for 0.1.8 `tgos`: [tool](tool-read-tgos-0.1.8.json),
[independent](independent-tgos-0.1.8.json)). Smaller points:
- It reads only layers whose history names `rpm/kernel-core` or `initramfs.img`. A later layer that overwrites or whites out
  those paths is not seen. Fine for chunkah-rechunked images (each path once); the build gate covers the TGOS build itself.
- A hard-linked `vmlinuz` member (`islnk()`) is skipped, giving "no vmlinuz" (fails closed).
- `add` writes the file before `verify` runs: a failing `verify` leaves a changed file.
- `--root` follows symbolic links: an absolute link in a mounted image root would read the host's file.
- A network or token error gives a traceback, not a message (still exit code 1).

### RB-12 (note): binding of PCR 4 and PCR 8

`interpret()` records PCR 9 only when PCR 9 is bound, but PCR 4's applications and PCR 8's grammar (the protected marker,
`kernel_loads`) are read whatever the binding. Locally, with PCR 4 or PCR 8 outside the bound set, K-10 still passes
(`test_rb12_demo_k10_reads_unbound_pcr4_and_pcr8_facts`); the verdict fails on MB-1 then. Remotely binding is all or nothing.
**Suggested fix:** pass only when 4, 8 and 9 are bound (or `ctx.log_bound`), so the row never shows PASS on unbound facts.

### RB-13 (note): wording

`bootfiles.py` line 19 says "Shown on real boots" for the lab VM vectors. CLAUDE.md rule 2 asks for PHYSICAL or VIRTUAL:
write "genuine lab boots (VIRTUAL)".

## What holds (attacks that K-10 refuses, all UNIT)

- An exchanged initrd hidden by relabelling its measurement EV_NO_ACTION, or by moving it to PCR 16, after extending PCR 9 with
  the published digest post-boot: the TPM's PCR 9 does not match the shown log, the quote fails, K-10 fails (real Verifier).
- The published initrd's digest extended after an exchanged one; a second initrd before or after the published one; the
  kernel file twice; another release's initrd with this kernel; another kernel file under this PCR 4 kernel.
- EV_NO_ACTION records anywhere in PCR 9 change nothing either way (replay skips them, and so does K-10).
- Entries with two initrds need both and nothing after them; duplicate entries and a skipped bad entry change nothing.
- A broken list next to the verifier's shim allowlist fails K-10 and never falls back to the repository copy.
- The attester's evidence carries no list; the verifier reads its own (`test_the_verifier_reads_its_own_list`).

## The build gate (section 8b)

The heredoc runs under `set -xeuo pipefail`, so `python3 ... | tee` returns Python's exit code and bash stops. Run on made-up
roots: a listed kernel and initramfs pass; a changed initramfs, an unknown variant (`KeyError`), an unreadable list, a bad entry
anywhere in the list, and a root without a kernel all stop the build ([result](gate-run-85b48a2.txt)). `IMAGES` covers both
variants that `.github/workflows/image.yml`, `image-check.yml` and `lab/image-build.sh` build (`desktop`, `nvidia-open`).
`python3 -I -B -` with `sys.path.insert(0, "/usr/lib/tgos/src")` imports the installed package; `DEFAULT_BOOT_FILES` resolves
to `/usr/lib/tgos/data/reference/boot-files.json` there (`parents[3]` of `/usr/lib/tgos/src/tgos/policy/bootfiles.py`), and
section 2 of `build.sh` installs `data/` to `/usr/lib/tgos/data`. Not run inside a real image build.

## Independent confirmation of the list

| Image | Kernel | vmlinuz SHA-256 | Authenticode | initramfs SHA-256 (size) | List |
|---|---|---|---|---|---|
| `tgos-nvidia@sha256:aa0e9781…` (0.1.7) | 7.3.5-ogc3.1 | `4da7444c…354016` | `ddc846e0…03e330` | `2851f5a5…26f775` (235039379) | equal |
| `tgos@sha256:f02beaea…` (0.1.8) | 7.3.6-ogc4.1 | `bdf8e89d…381562` | `b063c38e…32b3e2` | `25cacde1…2f3553` (266771319) | equal |

Raw output: [0.1.7 NVIDIA](independent-tgos-nvidia-0.1.7.json), [0.1.8 desktop](independent-tgos-0.1.8.json). The script's
Authenticode code is the reviewer's own; its self-test on the Fedora 45 shim fixture gives
`9d5c8223…57821f`, the digest in `shim-allowlist.json`. All streamed layers matched their manifest digests.

## What was not checked

- No image was built, no VM or PC booted; K-10 has not run on a physical boot (RB-9).
- Layers other than the kernel and initramfs layers of the two images were not read (another layer overwriting those paths
  would not be seen; the images are rechunked, where each path occurs once).
- The 0.1.6 images, the 0.1.7 desktop image, the 0.1.8 NVIDIA image and the two Bazzite bases were not re-read independently.
- Whether Bazzite's current `setup-luks-tpm-unlock` rebuilds the initramfs, and what a kernel without an initrd or with
  `initrdmem=` does on TGOS (RB-5, RB-8), were not tried.
- The dashboard was checked through its view model only, not on screen.
