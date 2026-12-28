# Fixes after the status part's independent test (TGOS 0.1.8, 2026-12-15)

Written on the branch `local/fix-statinst` from `edd09dc`, not by the author of the status code. The findings
are in [prover/PROVER.md](prover/PROVER.md). Every result here is **UNIT**: tests, scripts, real files and processes in a
cloud container (Python 3.14.6, cryptography 51.0.1) without a VM, a lab, a TPM or plymouth. Nothing here was seen in a VM
or on real hardware. Paths in the text are relative to the repository's root; links are relative to this file.

| Finding | Severity | State | Commit |
|---|---|---|---|
| F1 an owner GUID chosen by the attacker makes their MOK read as a well-known key | **critical**, also in 0.1.5 to 0.1.7 | **Fixed** | `37ed9be` |
| F2 `warnings.catch_warnings()` races between the verifier's threads | low | **Fixed** | `db12b3d` |
| F3 more than 64 recorded processes end the helper's wait early | low | **Fixed** | `bffce25` |
| F4 the agent and the EK checks still show the warning; the agent stops if the library raises | low | **Fixed** | `db12b3d` |
| F5 the 6 links of `REPORT.md` are broken | low (documents) | Left open, by design | - |
| HANDOFF section 5: comments that call 7.3.5-ogc3.1 the TGOS kernel | - | **Done** | `0428f97` |
| HANDOFF section 5: "decision D-008" in `packaging/dashboard/README.md` | - | Nothing to do: line 82 already says D-009, here and on `main` | - |
| HANDOFF section 5: a docstring with "about 1 ms" | - | Dropped, as the independent test found: no commit ever had that text | - |

The new and changed tests on the old code and on the fixed code:
[fixes/tests-old-and-new.txt](fixes/tests-old-and-new.txt). On `edd09dc`: 12 failed, 29 passed. On the fixed tree: 41
passed. The one new test that passes on the old code, `test_the_crafted_entry_is_a_trap`, checks the attack's premise.

The whole suite once on the fixed tree (both parts): 1978 passed, 9 skipped, 1 failed
([fixes/whole-suite.txt](fixes/whole-suite.txt)). The failure is the base part's `test_base_checks.py` case, where this
container's skopeo words its refusal differently. The `tools/refvalues.py` fault that the tester saw did not show here;
its four test files pass on the old tree too in this container.

## F1 (critical): Fixed

- **Change:** `src/tgos/policy/measured.py:215-250`. `_cert_authority(name, data)` now takes the shape from the variable's
  name, never from the bytes: the whole payload is a certificate only under the name `"Shim"` (shim's own built-in
  certificate, measured bare); for every other name (`db`, `MokListRT`, `vendor_db`, `devdb`) only the bytes after the
  16-byte owner GUID are read. The parsing moved into `_certificate_authority(name, raw, der)`. What fails to parse stays
  `"unparsed"`, and a 48-byte entry stays a `"hash"`, as before. `mok_certificates` (`measured.py:721-730`) now parses each
  entry's own data; its `raw_data` stays owner GUID plus data, so the key ids do not change.
- **Why these shapes (THEORETICAL, read in shim 16.1 and the TCG PC Client PFP):** shim measures its built-in certificate as
  bare DER under `"Shim"`; for `db`, `vendor_db` and `MokListRT` its `check_db_cert_in_ram()` and
  `check_db_hash_in_ram()` measure the whole `EFI_SIGNATURE_DATA`. Firmware measures a `db` authority, and an SPDM `devdb`
  one, as an `EFI_SIGNATURE_DATA`.
- **Every recorded authority checked (UNIT):** [fixes/authority_shapes.py](fixes/authority_shapes.py) reads every
  authority event of every event log in the repository: 6 in `tests/vectors/`, 3 in `tests/fixtures/eventlogs/`, 76 under
  `evidence/M6/` (the lab's VMs of 0.1.0 to 0.1.7). It also reads every recorded `MokListRT` (6 files, 8 entries). Result
  ([fixes/f1-authority-shapes.txt](fixes/f1-authority-shapes.txt)): 238 authority events. 85 are `db` with Microsoft's
  owner GUID `77fa9abd-...`, and 152 are `MokListRT` with shim's owner GUID `605dab50-...`; all of them have the certificate
  after the 16 bytes. One `MokSBState` event of 1 byte is neither (`unparsed` before and after). **No event's whole payload
  parses as a certificate**, and no log holds a `"Shim"`, `vendor_db` or `devdb` event. The script's output is byte for
  byte the same on the old and the fixed tree. The PHYSICAL first-start records keep no event log; their SB-2 lines name
  only `db` and `MokListRT` authorities. Neither of those two owner GUIDs starts with `0x30`, so the old code never even
  tried the whole payload there (THEORETICAL).
- **Test:** `tests/test_mok_owner_guid.py` (new, 9 tests). It builds the tester's crafted payload itself (a port of
  `prover/scripts/spoof.py`: an RSA-2048 key of the attacker, the Universal Blue key's names and key inside a private
  extension, and an owner GUID that is a DER header). It checks:
  - that the payload really parses whole as the Universal Blue key (the premise);
  - that `db`, `MokListRT`, `vendor_db` and `devdb` read the attacker's certificate;
  - that `mok_certificates` names the attacker;
  - that only `"Shim"` reads a bare certificate;
  - the verdict through the real `evaluate()`: the attack gives the same result as the control with shim's GUID,
    `not_met`, with SB-2, SB-3 and K-1 failing;
  - the verdict through the real `Verifier` on a copy of `tests/vectors/tgos-dev-protected`: `not_met`, with the
    attacker's key named, while the genuine vector stays `met_on_virtual_tpm`.

  Before: 8 of 9 fail (the premise passes). After: 9 pass.
- **The tester's experiment repeated (UNIT):** `prover/scripts/spoof_verifier.py` and `prover/scripts/spoof_verdict.py`,
  unchanged, with the tester's own `payload.bin` (sha256 `c1dd6927...`), on both trees
  ([fixes/f1-decisive-experiment.txt](fixes/f1-decisive-experiment.txt)). The old tree:
  `attack: ... verdict met_on_virtual_tpm; SB-2 pass, SB-3 pass, K-1 pass`. The fixed tree:
  `attack: ... verdict not_met; SB-2 fail, SB-3 fail, K-1 fail`, and SB-2 names `CN=Attacker kernel signing key`. The
  genuine vector: `met_on_virtual_tpm` on both.
- **"Unparsed fails SB-2, SB-3 and K-1":** kept. The tests that show it pass unchanged:
  `test_an_authority_or_enrolled_key_with_such_a_serial_costs_no_warning_and_later_fails_closed` and
  `test_a_certificate_that_the_library_refuses_late_fails_closed` (`tests/test_certificate_reading.py:143`, `:168`).
- **Not shown:** a VM or real hardware. That a real shim measures such an entry, and that MokManager keeps an owner GUID
  that root wrote into `MokNew` by hand (`mokutil --import` always writes shim's GUID). The whole path needs a VM with
  shim 16.1 and MokManager: write `MokNew` with the crafted GUID, enroll it, start a kernel signed by the attacker's key,
  then `tgos status` and an attestation. **Residual:** a firmware that logs a bare certificate under `db`, against the
  TCG PFP, would now give `unparsed`, and SB-2 would fail for an honest PC. This fails closed. No recorded log has that
  shape.

## F2 (low): Fixed

- **Change:** `src/tgos/tpm/ekcert.py:24-48`. One module-level `threading.Lock()`, held around
  `warnings.catch_warnings()`, in `load_certificate(data, pem=False)` and `load_pem_certificates(data)`. The filter only
  hides the library's message "Parsed a serial number which wasn't positive". `measured.py` uses this loader (its own
  `_load_certificate` is gone).
- **Test:** `test_two_threads_that_load_at_once_leave_the_warning_filters_as_they_were`
  (`tests/test_certificate_reading.py:194`). It forces the bad order of two threads with events and a 1 s limit, then
  checks that the filter list is the same as before. Before: fails (the filter leaks). After: passes.
- **The tester's experiment repeated (UNIT):** `prover/scripts/race.py`, 3 runs in each mode on each tree
  ([fixes/f2-race.txt](fixes/f2-race.txt)). The old tree leaks the filter in all 6 runs. The fixed tree leaks in none,
  shows no warning and has no `unparsed` authority. (The tester also saw a warning get through, 3 times in 24,000 loads;
  in this container it got through 0 times in either tree, so only the leak tells them apart here.)
- **Not shown:** Python 3.15, where `catch_warnings()` may follow the context instead.

## F3 (low): Fixed

- **Change:** `src/tgos/status/collectors.py:240-286`: `rawio_holders(root="/", *, uncapped=False)`. With `uncapped=True`
  the list is not cut at `MAX_RAWIO_HOLDERS` (64). PM-2 and the report still call it without the keyword, so their cap
  is unchanged. `src/tgos/dashboard/helper.py:183`: the wait's `still_counted` asks for the whole list. At `:201-203` the
  journal line names at most 64 processes and then says "and N more".
- **Test:** `test_it_waits_for_recorded_processes_after_the_first_64` (`tests/test_dashboard_helper.py:340`). It starts
  70 real processes (the tests' stand-in for the splash) and shows them to the scan through a fake `/proc`. The 64
  lowest pids end after 0.3 s, the other 6 after 1 s. The test checks that the wait lasts until the last one ends and
  that the line ends with "and 6 more". Before: fails (the wait ended after 0.32 s, while 6 recorded processes still
  ran). After: passes.
- **The tester's experiment repeated (UNIT):** `prover/scripts/harness.py many_holders` in a new PID namespace, with real
  processes that hold the real `CAP_SYS_RAWIO` ([fixes/f3-wait-scenarios.txt](fixes/f3-wait-scenarios.txt)). Old tree:
  the helper took 0.33 s, and PM-2 counted 6 holders at the snapshot. Fixed tree: it waited 3.05 s, with no PM-2 holder
  failure. On the fixed tree the decisive scenarios of the wait are unchanged: 1 s late, 1.01 s and no failure; a process
  that stays, 15.01 s and `not_met`; a zombie collected after 3 s, 3.24 s; a zombie never collected and a stopped
  process, 15.01 s and `not_met`.
- **Not shown:** more than 70 processes, and the real plymouthd.

## F4 (low): Fixed

- **Change:** every certificate load in `src/tgos/tpm/ekcert.py` goes through the same locked loader as in F2: the PEM
  bundle and the PEM and DER intermediates and anchors in `TrustStore.add_file` (`:334-349`), the leaf in
  `validate_ek_certificate` (`:564`), and the chain certificates from the TPM (`:593`). `src/tgos/agent/agent.py:111-122`
  (`_online_ek_certificate`) uses it too. If the library refuses that PEM, the agent now writes
  `tgos attest: the EK certificate from the TPM vendor's service could not be read (...); attesting without it` to stderr
  and goes on without it, as for a service that does not answer. The verifier then refuses with "EK certificate
  required" unless it allows a missing EK certificate. Nothing that failed closed before passes now.
- **Tests:** `test_the_agent_reads_such_an_ek_certificate_quietly_and_goes_on_without_it_if_the_library_refuses`
  (`tests/test_certificate_reading.py:244`) and `test_the_ek_certificate_checks_read_such_certificates_quietly` (`:259`).
  The helper `library_as_announced()` now turns the warning into an error in all three library functions. Before: both
  fail. After: both pass.
- **The tester's experiment repeated (UNIT):** `prover/scripts/other_loads.py` with its serial-0 certificate
  ([fixes/f4-other-loads.txt](fixes/f4-other-loads.txt)). Old tree: the warning comes from `agent.py:113` and
  `ekcert.py:314`, `:320`, `:535` and `:564`, and in "raise" mode the agent raises `ValueError`. Fixed tree: no warning
  anywhere; in "raise" mode the agent returns `None` with the note above, the leaf still fails closed ("not valid DER
  X.509", `untrusted`), and an intermediate is still refused (unchanged).
- **Not shown:** a real cryptography release that raises (only the tester's stand-in). One load in `src/` still calls
  the library directly: `src/tgos/policy/wellknown.py:198`, which reads TGOS's own list of well-known keys. None of the
  393 certificates shipped in `data/` has a serial number that is not positive (the tester's `scan_serials.py`), so it
  cannot warn today. That file is not in this part's list; moving it to `load_certificate` is a one-line change for later.

## F5 (low, documents): Left open, by design

The six links are written for the files that they are meant for: five for `DEVELOPMENT.md` and `README.md` at the root,
one (`../evidence/...`) for `docs/requirements-matrix.md`. Each is right there. `REPORT.md`'s header says that its paths
are relative to the root, and the report is kept as written, so it is not changed. When the texts are copied into
their files, the links work as they are. To keep `linkcheck` quiet over `evidence/`, one could add a line to the
HANDOFF instead; no known-issues entry is proposed, because it is not a fault of TGOS.

## HANDOFF section 5, the status part's leftovers

- **Comments** (`0428f97`): `measured.py` around lines 1139, 1170, 1194-1197 and 1269, `checks.py:1295` and
  `tests/test_verdict_r4b.py:237` now say that 7.3.5-ogc3.1 is the kernel of 0.1.7, and that 0.1.8's 7.3.6-ogc4.1 was
  compared only by its initcall and parameter tables (`evidence/fixes/real-pc/kernel/tables.log`). `measured.py:44` and
  `:1164` still cite the Linux v7.3.5 source; that is where the code was read, and they do not call it the TGOS kernel.
  Comments only, no code.
- **D-008:** nothing to do; `packaging/dashboard/README.md:82` names D-009 on this branch and on `main`.
- **"about 1 ms":** dropped. The tester's `git log -S "1 ms"` found no commit with that text.

## Proposed texts

These go into files that this part must not edit. KI-46 was the next free ID on `edd09dc`; the installer part
proposed KI-46 to KI-48 too, so the numbers were given centrally. Final numbers (2026-12-15): this row is KI-47, the experiment
row is E-077.

**docs/known-issues.md, "Defects in TGOS", a new row:**

| ID | Problem | Affects | Effect, and what to do | State |
|---|---|---|---|---|
| KI-47 | `tgos status` and the verifier read an enrolled certificate's whole `EFI_SIGNATURE_DATA` (owner GUID and certificate) as one certificate when it parses as one (`src/tgos/policy/measured.py`, `_cert_authority`). Whoever enrolls the entry chooses the 16 GUID bytes. Chosen as a DER header, they make the attacker's own MOK read as the Universal Blue kernel key. | 0.1.5 to 0.1.7 | In a test the real verifier gave `met_on_virtual_tpm` for a kernel signed with the attacker's key (UNIT, status test F1). Not shown: that a real shim and MokManager keep such a GUID. Enrolling it needs the MOK password at the next start, which the PC's owner has. Update to 0.1.8. | Fixed on `wip/0.1.8` (`evidence/fixes/real-pc/status/FIXES.md`, UNIT) |

**docs/known-issues.md, KI-02, the column "State":** "Fixed on `wip/0.1.8` for `db` (`measured.py`) and for the agent and the
EK checks (`agent.py`, `ekcert.py`): one loader, one thread at a time (`evidence/fixes/real-pc/status/FIXES.md`, F2 and F4,
UNIT)".

**docs/threat-model.md:** the SB-2 and SB-3 sections could say that an authority's shape is taken from the variable's name
(`"Shim"` bare, everything else an `EFI_SIGNATURE_DATA`), never from its bytes. Still to be decided: whether this is a
security invariant ([security-invariants.md](../../../../docs/security-invariants.md)); if so, `tests/test_mok_owner_guid.py`
is its test.

**docs/status.md:** where 0.1.8's changes are listed, add "an owner GUID chosen by the attacker no longer makes an enrolled
key read as a well-known one (critical, also in 0.1.7; UNIT)".

**HANDOFF-0.1.8.md**, section 5: the comment row done (`0428f97`); the D-008 row done (already D-009); the "about 1 ms" row
dropped. The status test's F1 to F4 fixed, F5 left as written (this file). The menu part's `sync_key_file` is not in
this part; the installer's F4 asks for the same rule there.

**DEVELOPMENT.md section 4, a proposed row** (in a code block, because its links are relative to the repository's root,
as DEVELOPMENT.md needs them):

```text
| E-077 | 2026-12-15 | **The status prover's findings fixed, and a critical fault of 0.1.5 to 0.1.7 closed (UNIT).** An enrolled key's owner GUID chosen as a DER header made the whole `EFI_SIGNATURE_DATA` parse as the Universal Blue kernel key; the shape is now taken from the variable's name. Also: one locked certificate loader for `measured`, the agent and the EK checks; the dashboard helper's wait no longer stops after 64 recorded processes ([fixes](evidence/fixes/real-pc/status/FIXES.md), [prover](evidence/fixes/real-pc/status/prover/PROVER.md)) | **Fixed.** The prover's attack through the real verifier: `met_on_virtual_tpm` before, `not_met` with SB-2, SB-3 and K-1 failing after; the genuine vector stays `met_on_virtual_tpm`. All 238 authority events of the 85 recorded event logs have the shape that the fix expects; the scan's output is the same before and after. The filter race leaked in 6 of 6 runs before, 0 after. 70 holders: the wait now lasts until the last one ends. 12 new tests fail on the old code, 41 of 41 pass on the new | Not shown: a VM or real hardware; that shim and MokManager keep a crafted owner GUID; a library release that raises. A firmware that logs a bare certificate under `db` would now fail SB-2 (fails closed; none recorded) |
```

## Needs applied, 2026-12-15

Applied in the documentation step of 0.1.8 (HANDOFF-0.1.8.md §6 step 4), in a cloud container without a VM or a lab. Line
numbers are those after that step. Rows that name DEVELOPMENT.md, HANDOFF-0.1.8.md or docs/status.md were applied in the
commits right after this one.

From the part's [report](REPORT.md#needs-from-others-documents-lab-scripts-release-test):

| Need | State |
|---|---|
| DEVELOPMENT.md, a new row | Done: E-073 (the part's work, VIRTUAL), E-077 (this file, UNIT) |
| DEVELOPMENT.md, the fault in section 5a (then line 290) and the wish in section 6 (then lines 342-343) | Not done: both sections are records of 2026-12-11 that "are not updated any more" (`DEVELOPMENT.md:185-186` and `:240`). The current state is in `docs/known-issues.md` KI-01 and in `docs/status.md` |
| `evidence/physical/first-start-2026-12-10.md`, a third fault | Done: heading `:34` ("Three faults"), a dated note under fault 1 (`:41-42`), fault 3 (`:52-55`) with the lines of `real-pc.txt` and the remark that `journal.txt` lacks them |
| `README.md`, lines 66-67 | Done, `README.md:67-68` |
| `docs/threat-model.md`, R2 and R13 | Done, `docs/threat-model.md:258-260` ("To be fixed in the next version" removed) and `:449` |
| `docs/protected-gaming-mode.md`, lines 121-123 | Done, `docs/protected-gaming-mode.md:121-125` |
| `docs/final-report.md`, lines 189-190, 15 and 89 | Done, `docs/final-report.md:15`, `:89-90` and `:190-191` (the list's opening and its first item) |
| `docs/architecture.md`, lines 610-611 | Done, `docs/architecture.md:637-638` |
| `docs/vendor-submission.md`, lines 420 and 16 | Done, `docs/vendor-submission.md:16-17` and `:421-422` |
| `docs/brief-coverage.md`, line 43 | Done, `docs/brief-coverage.md:43` |
| `docs/requirements-matrix.md`, PM-2 | Done, `docs/requirements-matrix.md:197` |
| `docs/install-and-recovery.md`, lines 271-273 and 583 | Done, `docs/install-and-recovery.md:305-309` and the row at `:626` |
| `docs/physical-validation.md`, lines 171-173 and a step for the first start of 0.1.8 | Done, `docs/physical-validation.md:168-175`; the step is **[UNTESTED]** |
| `evidence/README.md`, an index line | Done, `evidence/README.md:28-38`, with the other parts' folders |

From "Proposed texts" above:

| Text | State |
|---|---|
| `docs/known-issues.md`, the new row | Done as KI-47, `docs/known-issues.md:24`, marked **Critical**. "Affects" says "0.1.5 to 0.1.7": the parse of the whole payload is in `_cert_authority` at `5a10286` (0.1.5, where the repository's history starts) and at `v0.1.7` (read with `git show`) |
| `docs/known-issues.md`, KI-02 | Done, `docs/known-issues.md:15` |
| `docs/threat-model.md`, the authority's shape | Done as a row in section 4.1, `docs/threat-model.md:115` (open in 0.1.5 to 0.1.7, fixed on the 0.1.8 work at UNIT level). Whether it becomes a security invariant is not decided yet: HANDOFF-0.1.8.md §7 |
| `docs/status.md` | Done in docs/status.md, the table of 0.1.8 |
| HANDOFF-0.1.8.md §5 | Done in HANDOFF-0.1.8.md |
| DEVELOPMENT.md section 4 | Done as E-077 |
