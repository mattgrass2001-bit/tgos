> Kept as written on 2026-12-15 by an independent tester who did not write the code. It ran in a cloud container without VMs, a lab or a TPM, so its results are UNIT or THEORETICAL. Paths to logs and scripts are relative to this folder; other paths are relative to the repository's root. What was fixed after it is in HANDOFF-0.1.8.md and the experiment log. Since then only words about who did the work changed.

# Result of the independent test: part "status" of TGOS 0.1.8

Checked: `HEAD` = `bb04c6c` (branch `claude/project-thread-thmbd0`), against `5c9b454` (0.1.7's code). Copies in
`new` and `old`. Scripts in `scripts/`, raw output in
`logs/`. Levels: **UNIT** (tests, scripts, real files and processes in this container) and
**THEORETICAL** (read in code or sources). Nothing here is VIRTUAL or PHYSICAL: this container has no KVM, no TPM and no
plymouth.

## 1. Verdict

**needs_fixes.**

The wait itself is sound. Every process that stays (still running, a zombie, stopped with SIGSTOP, a child it forked) still
gives `not_met` after 15 s. The verdict is still made by the unchanged PM-2. An ordinary user can only make the wait slower,
by at most one `/proc` scan. With real processes that hold the real `CAP_SYS_RAWIO`, the late-splash case went from
`not_met` (0.1.7) to a 1.01 s wait and no PM-2 holder failure (0.1.8).

The certificate change has three small faults. The silencing is not thread-safe. More than 64 recorded processes cut the
wait short. The same warning still comes from the agent and the verifier.

While checking `_cert_authority()`, which this change rewrote, we found a **critical fault that is older than this change**:
an enrolled MOK certificate can be read as the Universal Blue kernel key. The real verifier then says
`met_on_virtual_tpm` for a kernel signed with the attacker's own key, in 0.1.7 and in 0.1.8 (UNIT). The firmware side
(shim and MokManager keeping an owner GUID that the attacker chose) is THEORETICAL. A VM must show it.

## 2. Findings

### F1. critical (older than 0.1.8, also in 0.1.7): an owner GUID chosen by the attacker makes their MOK certificate read as a well-known key

- **Where:** `src/tgos/policy/measured.py:235-240` (`_cert_authority`: the whole payload is tried before `data[16:]`),
  reached from `:314` (PCR 7 authority events) and `:730` (`mok_certificates`, MokListRT for SB-3).
- **Problem:** a db or MokList authority is an `EFI_SIGNATURE_DATA`: a 16-byte owner GUID, then the certificate C that
  shim or the firmware used. The genuine TGOS vector confirms this: PCR 7 #36 and #90 start with the owner GUID
  `605dab50-...`. If the payload starts with `0x30`, `_cert_authority` first parses the WHOLE payload as a certificate,
  and if that works it uses that certificate. Whoever enrols the entry chooses the 16 GUID bytes.
  `scripts/spoof.py` chooses them as a DER header (`3082065a3082052e028201e501020304`). The whole payload then parses as a
  version-1 certificate. Its serial number swallows the first part of C. Its subject, issuer and SubjectPublicKeyInfo are
  the Universal Blue kernel key's (`universal-blue-ksign-20240711`, roles mok and kernel-signer). They sit inside a
  non-critical private extension of C. C itself is a complete, normal certificate of the attacker's own RSA key.
  OpenSSL 3.0.13 parses C, and a CMS signature by C verifies with C as anchor.
- **Proof (UNIT):**
  - `scripts/spoof_verifier.py` takes the REAL `Verifier` (as `tests/test_bootpath_r4.py` `honest()` uses it) and the
    genuine `tests/vectors/tgos-dev-protected` log. It replaces the authority that verified the kernel (PCR 7 #90,
    MokListRT, ublue key) with C, adds C to MokListRT and measures PCR 14 MokList again. Log:
    `logs/mok-owner-guid-spoof-verifier.txt`.
    ```
    -- new   (0.1.7 "old" prints the same)
    genuine vector: verdict met_on_virtual_tpm
    control: shim's owner GUID + C: quote ok True; verdict not_met; SB-2 fail, SB-3 fail, K-1 fail
    attack: crafted owner GUID + C: quote ok True; verdict met_on_virtual_tpm; SB-2 pass, SB-3 pass, K-1 pass
        SB-2: Authorities used (PCR 7): db: Microsoft Corporation UEFI CA 2011; MokListRT: Fedora Secure Boot CA (20200709); MokListRT: Universal Blue kernel/akmods signing key (KSIGN_20240711, CN=ublue kernel)
    ```
  - The same through local `evaluate()` on `fc45-generic`: `logs/mok-owner-guid-spoof.txt`.
  - K-1 does not pin the kernel binary. `tgos_boot_path` checks the boot path's shape, and the kernel is trusted through
    its signer. So nothing else in the verdict notices (THEORETICAL, `measured.py:1027` ff., `checks.py:925-970`).
- **What is not shown:** that a real shim measures such an entry, and that MokManager keeps an owner GUID from a `MokNew`
  that root wrote by hand. `mokutil --import` always writes `605dab50-...`. MokManager needs the person at the keyboard
  and the MOK password, which is exactly the PC owner in the anti-cheat threat model. A VM must show the whole path:
  write `MokNew` with this GUID, enrol it, boot a kernel signed by C, then `tgos status` and an attestation.
- **Fix:** decide the shape from the variable's name, never from the bytes. Parse the whole payload only for shim's bare
  vendor certificate (`"Shim"`), otherwise only `data[16:]`. In `mok_certificates`, parse `ent.data` directly.
  Candidate in `logs/candidate-fix-measured.diff`. On the scratch copy `fixed`, the attack gives
  `not_met` with SB-2, SB-3 and K-1 failing and the attacker's key named; the genuine vector stays `met_on_virtual_tpm`;
  `tests/` has the same 5 failed + 1 error as without the fix, all unrelated (`logs/mok-owner-guid-spoof-fixed.txt`).
  Check the `"Shim"` and `vendor_db` shapes against shim's source. Add `scripts/spoof.py` as a test that fails on
  today's code. Since 0.1.7 has the same fault, decide whether to repair it in 0.1.8 and list it as a known issue.

### F2. low: `warnings.catch_warnings()` in `_load_certificate` races between the verifier's threads

- **Where:** `src/tgos/policy/measured.py:221-223`. The verifier uses threads (`src/tgos/verifier/service.py:970`,
  `ThreadingHTTPServer`). Python 3.14 here: `sys.flags.context_aware_warnings == 0`, so the filter list is global.
- **Problem:** one thread's exit restores the filter list while another thread is loading a certificate. Three effects:
  - The ignore filter leaks into the whole process for good. That is harmless.
  - The warning gets through now and then.
  - Under a global `error` filter (`-W error`; none is set today), an authority ends `unparsed`, and SB-2, SB-3 and K-1
    fail for an honest PC. This fails closed; it is never a wrong `met`.
- **Proof (UNIT):** `scripts/race.py`, 8 threads × 3000 loads of a serial-0 authority with `sys.setswitchinterval(1e-6)`
  (`logs/catch-warnings-race.txt`):
  ```
  mode=default ... warnings shown=3 unparsed=0 filters before=6 after=7 leaked=["Parsed a serial number which wasn't positive"]
  mode=error   ... warnings shown=0 unparsed=1 filters before=6 after=7 leaked=["Parsed a serial number which wasn't positive"]
  ```
  With the default switch interval: none in 4 × 24,000 loads. With a module lock: none in 6 runs
  (`logs/catch-warnings-race-with-lock.txt`).
- **Fix:** `with _WARNINGS_LOCK, warnings.catch_warnings():` with a module-level `threading.Lock()` (in
  `logs/candidate-fix-measured.diff`).

### F3. low: with more than 64 processes holding the capability, the helper stops waiting too early

- **Where:** `src/tgos/dashboard/helper.py:182-183`, `:196` uses `collectors.rawio_holders()`, whose list is capped at
  `MAX_RAWIO_HOLDERS = 64` (`src/tgos/status/collectors.py:33`, `:285`).
- **Problem:** recorded processes beyond the first 64 (by pid) never enter `left`. When the first 64 end, the wait ends
  while the others still run, and the snapshot says `not_met`. This only costs an honest `met` and needs more than 64
  holders from before the drop, which was never seen (the real PC had only `plymouthd`).
- **Proof (UNIT):** `scripts/harness.py many_holders`: 70 recorded holders; the 64 with the lowest pids end after
  0.3 s, 6 after 3 s (`logs/wait-64-cap.txt`):
  ```
  helper rc=0 took 0.33 s ... waited 0.32 s for the end of processes ...
  PM-2 holder failures at the snapshot: ["6 live process(es) ... 66:plymouthd (recorded at the drop), ..."]
  ```
- **Fix:** check the recorded (pid, starttime) pairs themselves, with the same per-task rule as PM-2's scan, or scan
  without the cap in `still_counted`. Add a test with more than 64 holders.

### F4. low: the same library warning still comes from the agent and the verifier; if the library raises, `tgos attest` stops

- **Where:** `src/tgos/agent/agent.py:113` (the online EK certificate, the PEM from the fTPM vendor's service);
  `src/tgos/tpm/ekcert.py:314`, `:320` (trust files at verifier start), `:535` (the EK certificate the agent sends),
  `:564` (chain certificates from the TPM). Not this part's files; the part's author named them under "Open".
- **Problem and proof (UNIT):** `scripts/other_loads.py` with a serial-0 certificate (`logs/other-cert-loads.txt`).
  - Today all five places print the warning, on 0.1.7 and on 0.1.8 alike. `measured._cert_authority` is now silent.
  - With a stand-in for a library that raises (the warning turned into `ValueError`):
    - `agent._online_ek_certificate` **raises** `ValueError`. `prepare_keys` (`agent.py:146-148`) does not catch it, so
      the whole attestation stops.
    - `validate_ek_certificate` fails closed ("EK certificate is not valid DER X.509", trust `untrusted`). An honest PC
      whose TPM has such an EK certificate loses `met`.
    - An anchor falls back to the lenient parser. An intermediate is refused, and `add_dir` skips it.
  - No certificate shipped in `data/` has a serial that is not positive: 393 checked with `scripts/scan_serials.py`.
- **Fix:** one shared, locked loader (as in F2) for `agent.py` and `ekcert.py`. In `_online_ek_certificate`, catch
  `ValueError` and return `None` with a note, as for a vendor service that does not answer.

### F5. low (documents): the 6 links of `REPORT.md` are broken

- **Where:** `evidence/fixes/real-pc/status/REPORT.md` (the Markdown links in "Proposed DEVELOPMENT.md row" and
  "Evidence").
- **Problem and proof:** `python3 -I tools/linkcheck.py . evidence/fixes/real-pc/status/REPORT.md ...` ends with
  "6 broken links" (`logs/linkcheck.txt`). The paths are relative to the repository's root, as the report's header says,
  but the links resolve from the report's folder. `packaging/dashboard/README.md` and the record `README.md` have none.
- **Fix:** when the row moves into DEVELOPMENT.md (HANDOFF step 5), the links are right there. In `REPORT.md` itself,
  make them code spans or relative to the file.

## 3. HANDOFF section 3, part "status"

- **The decisive experiment** (old helper + late splash `not_met`; new helper waits, then `met_on_virtual_tpm`; a process
  that stays plus a zombie: 15 s, then `not_met`). **Not testable here as VIRTUAL** (no KVM, no plymouth). **Repeated
  at UNIT level** with real processes in a fresh PID namespace. The holders carry the real `CAP_SYS_RAWIO`; PID 1 then
  drops it from its bounding, permitted, effective and inheritable sets, as the hardening does. The result file is
  written as `tgos-protected-hardening` writes it. The helper's real `main(["status"])` runs, and PM-2's real
  `pm2_findings` judges `collectors.rawio_holders()` at the moment of the snapshot (`scripts/harness.py`,
  `logs/wait-scenarios.txt`):
  - Process ends 1 s late: 0.1.7 takes the snapshot at 0.01 s, with the PM-2 failure `2:plymouthd (recorded at the
    drop)`. 0.1.8: `waited 1.01 s`, no holder failure.
  - Process that stays: 0.1.8 `waited 15.01 s ...; gave up, still there: 2:plymouthd (PM-2 counts them)`, `not_met`.
  - Zombie never collected: 15.00 s, `not_met`.
  - Zombie collected after 3 s: 3.23 s, no failure.
  - SIGSTOP: 15.01 s, `not_met`.
  - A child forked by a recorded process after the drop: 15.01 s; PM-2 counts the child.
  - Pid reused by a process without the capability: no wait, no failure.
  - Pid reused by a holder with another starttime: no wait; PM-2 counts it, `not_met`.

  What a VM must still show: the real plymouthd, the unit's sandbox, `met_on_virtual_tpm` end to end.
- **"The verdict is still made by the unchanged PM-2, after the wait, so the wait can only delay it":** confirmed.
  - `git diff 5c9b454 HEAD` changes nothing in `src/tgos/status/`, `cli.py` or the hardening script, and only a comment
    in `checks.py` (line 112).
  - `cmd_status` runs the wait, then `build_snapshot()`, which runs `tgos status --json` afresh (THEORETICAL).
  - In every scenario above, `not_met` stays `not_met` for a process that stays (UNIT).
- **"The certificates of db had no readers":** confirmed. In 0.1.7, `db_certs` is only written (`measured.py:182`,
  `:293`), and the note "db not parseable" is read by no check. The only note that `checks.py:1147` reads is
  'DMA Protection Disabled' (THEORETICAL, grep of both trees).
- **"The certificate loads of `ekcert.py` fail closed":** confirmed for the verifier: the EK leaf becomes a problem and
  `untrusted`; an anchor goes to the lenient parser; an intermediate is refused and skipped by `add_dir`; TPM-supplied
  chain certificates are ignored with a warning (UNIT, `logs/other-cert-loads.txt`). **Not** for `agent.py:113`, which
  raises (F4).
- **"Low: `catch_warnings()` is not thread-safe, the verifier uses threads, no effect on a verdict found":** confirmed
  and measured (F2). The filter leaks into the whole process and the warning gets through now and then. Under a global
  `error` filter one authority in 24,000 failed closed. No wrong `met` is possible from it.
- **"4 failures of the earlier prover's partial copy":** confirmed in part. A copy without `evidence/`
  (`logs/suite-without-evidence.txt`) fails exactly the two bench tests (`test_games_yaml_is_valid_and_has_coverage`,
  `test_generated_markdown_is_current`). The two early-words cases are skipped here (no lab kernels), but
  `tests/test_round4c.py:434` runs `evidence/fixes/round4c/engineer/early_words_in_kernel.py`, so they would fail
  without `evidence/`. On the full copy (`logs/whole-suite.txt`, Python 3.14.6): 1913 passed, 8 skipped, 5 failed,
  1 error. Four failures and the error are the known `tools/refvalues.py` registration fault
  (`test_boot_path.py`, `test_bootpath_anchor.py`, `test_bootpath_r4.py`, two in `test_bootpath_r4b.py`). The fifth is
  `test_base_checks.py::...[image2-...aurora...]`, a skopeo message text: base part, not this one.
- **"Not done: attacks by an ordinary user or a crashed program":** done now, see "Tested".

## 4. Tested and not tested

**Tested**
- UNIT: the 38 tests of the three test files pass on 0.1.8. The 14 new ones fail on 0.1.7's code
  (`logs/new-tests-on-old.txt`), as the part's report said.
- UNIT: 11 mutants of our own (`scripts/mutants.py`, `logs/own-mutants.txt`). Ten were caught. The one missed (re-check
  all recorded pairs at each step) behaves the same, because a recorded (pid, starttime) cannot come back.
- UNIT: all wait scenarios in section 3, with real processes and the real capability.
- UNIT, ordinary user (`tgosprobe`) against a root-owned 0755 run directory, as `/run/tgos` is
  (`packaging/dashboard/tgos-dashboard.tmpfiles`, `RuntimeDirectoryMode=0755`): writing, replacing and linking the
  result file were refused. Stopping or killing a root process got "Operation not permitted"
  (`logs/ordinary-user.txt`). So such a user cannot change the record, the recorded processes or the scan.
- UNIT, load from an ordinary user: 18 processes with 25,018 threads plus 8 busy loops on 4 CPUs. One PM-2 scan then
  takes 1.7 s. A process that stays was waited for 16.24 s and the helper took 19.8 s, so the limit holds to within one
  scan. Without load: 15.01 s (`logs/wait-load.txt`). Far inside `TimeoutStartSec=120`; even the worst case, about
  10 s `systemctl` + 15 s + scans + `tgos status`, fits.
- THEORETICAL, clocks: the limit uses `time.monotonic()` and the start window uses `CLOCK_BOOTTIME`. An ordinary user
  can change neither, and the unit has `ProtectClock=yes`. The mutant with the wall clock is caught by the tests.
- THEORETICAL, the start limit: `StartLimitBurst=10` in 60 s only matters for restarts. A user allowed by polkit can
  restart the unit during the wait, but could already exhaust the start limit in 0.1.7; it never changes a verdict. The
  dashboard's refresh has no time limit (`app.py:616`, asynchronous).
- UNIT: the certificate warning is gone from `_cert_authority`, also with the race fixed; it still comes from five other
  places (F4).
- UNIT: what happens when the library raises (stand-in), for every load (F4); `measured` fails closed.
- UNIT and real verifier: F1 on 0.1.7, 0.1.8 and a candidate fix.
- THEORETICAL: `packaging/dashboard/README.md` now names D-009, which is the right decision (`docs/decisions.md:255`).
  The HANDOFF point "a docstring with 'about 1 ms'": no commit of `tests/test_dashboard_packaging.py` or
  `packaging/dashboard/` ever had that text (`git log -S "1 ms"`), so drop it.

**Not tested**
- Any VM or real hardware: the real plymouthd, the unit's sandbox, `systemctl is-system-running` inside it, an encrypted
  disk, a built 0.1.8 image, the real PC's first start (*needs physical*).
- That shim and MokManager keep an owner GUID chosen by the attacker (F1). This needs a VM with shim 16.1 and
  MokManager.
- A real cryptography release that raises (only a stand-in); Python 3.15, where `catch_warnings` may behave differently.
- More load than 25,000 tasks. The user's real limit on Fedora (`UserTasksMax`) was not measured.
- The hang at the splash and the emergency start of the part author's lab (no lab).
