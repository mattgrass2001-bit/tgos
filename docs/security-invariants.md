# Security invariants

This file lists the properties that TGOS's code must always keep, and for each one where it is enforced, which tests
check it and how far it has been shown. The risks behind them are in the [threat model](threat-model.md) and the
requirements in the [requirements matrix](requirements-matrix.md); this file links to both and does not repeat them.

- A change that weakens an invariant needs a decision record in [decisions.md](decisions.md) and a test that fails on the
  weakened code ([CONTRIBUTING.md](../CONTRIBUTING.md)). A new invariant gets the next free number. Numbers are never reused.
- **Level** uses the words defined in [status.md](status.md#verification-levels): PHYSICAL, VIRTUAL, UNIT, THEORETICAL.
  **Needs physical** marks what only real hardware can show.
- Tests are named `file::function`. The lab's test IDs (P-01, N-01, ...) are explained in the
  [security suite report of 0.1.7](../evidence/M6/tgos-dev-0.1.7/security-report.md), the ones tried on the real PC (P-03,
  N-09ap, ...) in [security-2026-12-11.md](../evidence/physical/security-2026-12-11.md).
- Checked against the code of `main` at commit 5c9b454 (TGOS 0.1.7) on 2026-12-14. Changes marked "0.1.8" or "audit" describe 0.1.8 after the [audit of 2026-12-15](../evidence/audit-2026-12-15/README.md) and its four fixes (UNIT, E-090 to E-094); the independent review of the four fixes and the second round are E-095 (UNIT). Changes marked "since 0.1.9" are in 0.1.9 and not in 0.1.8; they include the fixes of the second audit.

| ID | Invariant | Level |
|---|---|---|
| [INV-01](#inv-01) | TGOS never works against an anti-cheat and never pretends | a rule for people; kept by review |
| [INV-02](#inv-02) | The verdict fails closed | PHYSICAL, VIRTUAL, UNIT |
| [INV-03](#inv-03) | A virtual TPM never gives `met` | VIRTUAL, UNIT; a physical TPM giving `met`: PHYSICAL (one PC) |
| [INV-04](#inv-04) | Attester-reported facts never make a check pass (PM-2 is the one documented exception) | VIRTUAL, UNIT |
| [INV-05](#inv-05) | Every fact names its basis | PHYSICAL, VIRTUAL, UNIT |
| [INV-06](#inv-06) | Measured facts count only from a TPM-bound, sealed log | PHYSICAL, VIRTUAL, UNIT |
| [INV-07](#inv-07) | A quote is fresh, used once and bound to its session | PHYSICAL, VIRTUAL, UNIT |
| [INV-08](#inv-08) | The EK certificate must chain to a configured anchor | PHYSICAL (one Intel PTT), VIRTUAL, UNIT |
| [INV-09](#inv-09) | The AK is a restricted key of the same TPM as the EK | PHYSICAL, VIRTUAL, UNIT |
| [INV-10](#inv-10) | A result counts only if a pinned key signed it and it is current | PHYSICAL, VIRTUAL, UNIT |
| [INV-11](#inv-11) | The boot path is judged by digests and well-known keys | VIRTUAL, UNIT; the honest path: PHYSICAL |
| [INV-12](#inv-12) | The measured kernel command line decides | VIRTUAL, UNIT; the honest line: PHYSICAL |
| [INV-13](#inv-13) | Protected Gaming Mode's runtime enforcement is in force, or PM-2 fails | PHYSICAL, VIRTUAL, UNIT |
| [INV-14](#inv-14) | Leaving Protected Gaming Mode needs a restart | VIRTUAL, UNIT |
| [INV-15](#inv-15) | IO-1 needs a translating IOMMU | PHYSICAL (one Intel VT-d), VIRTUAL, UNIT |
| [INV-16](#inv-16) | Updates are accepted only with TGOS's signature | accepting: PHYSICAL; refusing: VIRTUAL; UNIT |
| [INV-17](#inv-17) | TGOS adds no key to the boot chain and changes nothing in it but its own initramfs | PHYSICAL, UNIT |
| [INV-18](#inv-18) | The dashboard gives an ordinary user no new power | UNIT |
| [INV-19](#inv-19) | The TPM's identity leaves the PC only on request | PHYSICAL, UNIT; partly not built |
| [INV-20](#inv-20) | The verifier bounds what a client can make it hold | UNIT |
| [INV-21](#inv-21) | Malformed input fails closed | UNIT |
| [INV-22](#inv-22) | In Protected Gaming Mode no right and no setting opens another program's memory, and the start's record says when that does not hold | VIRTUAL, UNIT |

## INV-01

**TGOS never works against an anti-cheat and never pretends.**

- **Rule:** no code, script or document of TGOS circumvents, patches out, deceives or disables an anti-cheat, fabricates
  attestation evidence, impersonates Windows or hides virtualization. A goal that can only be reached that way is not
  reached, and the reason is written down.
- **Why:** the project brief, [DEVELOPMENT.md section 0](../DEVELOPMENT.md#0-ground-rules-from-the-project-brief), and the
  rules in [CONTRIBUTING.md](../CONTRIBUTING.md); requirement TGOS-LBL-1 ([matrix §D](requirements-matrix.md#d-derived-requirements-tgos-adds)).
- **Enforced in:** review. In the code it shows as [INV-03](#inv-03), [INV-05](#inv-05) and the disclaimer that every
  signed result carries (`DISCLAIMER` in `src/tgos/verifier/service.py`): the development verifier's result is not an
  anti-cheat vendor's decision.
- **Tests:** `tests/test_dashboard_model.py::test_attestation_current_boot_valid_signature_virtual_tpm` (the dashboard
  shows the disclaimer word for word). No test can cover a rule about intent.
- **Level:** not a property of the code.
- **If broken:** TGOS loses its purpose, a platform that anti-cheat vendors can check because it says what it is.

## INV-02

**The verdict fails closed.**

- **Rule:** `eac_linux_v2_platform_requirements` is `met` or `met_on_virtual_tpm` only if every check in
  `VERDICT_CHECKS` is present and none of them is FAIL or UNKNOWN; anything else gives `not_met`. Only `pass`, `warn` and `n/a` count as
  satisfied: any other status (`"error"`, an empty one, `None`) is listed as `unverified` (audit CMD-3, [KI-67](known-issues.md)). Which checks count, and why, is [D-009](decisions.md#d-009).
- **Why:** [D-009](decisions.md#d-009), [D-017](decisions.md#d-017) (TGOS's own hardening is reported, not counted);
  [D-106](decisions.md#d-106) (K-10, counted since 0.1.9, not in 0.1.8); requirements EAC-1 to EAC-8, TGOS-K-6, TGOS-PM-2 and TGOS-K-10
  ([matrix §E](requirements-matrix.md#e-cross-reference-implemented-checks--requirements)).
- **Enforced in:** `src/tgos/policy/checks.py` `VERDICT_CHECKS`, `SATISFIED`, `eac_v2_verdict`. The dashboard takes the list from
  there and keeps no copy (`src/tgos/dashboard/model.py` `verdict_check_ids`). `src/tgos/cli.py` returns exit code 1 for
  every state other than `met` (0) and `met_on_virtual_tpm` (3).
- **Tests:** `tests/test_verdict_r4.py::test_verdict_counts_epics_twelve_plus_k6_pm2_and_k10`, `tests/test_boot_files.py`,
  `tests/system/test_suite_regressions.py::test_unknown_eac_check_never_yields_met`,
  `tests/test_verdict_r4b.py::test_p_mut_v24_k6_is_unknown_without_a_measured_command_line`,
  `tests/test_verdict_r4.py::test_k6_review_advisory_entries_are_reported_but_not_counted`,
  `tests/test_round4_protocol.py::test_the_dashboard_takes_the_verdict_set_from_the_policy`,
  `tests/test_audit_policy.py::test_cmd3_only_pass_warn_and_na_satisfy_the_verdict` (0.1.8).
- **Level:** PHYSICAL: on the one real PC the verdict was `met` with every counted check passing, and `not_met` whenever
  PM-2 failed: in the check during the start, while the boot splash still ran
  ([record](../evidence/physical/first-start-2026-12-10.md), E-064), and after root lowered a sysctl (SYSCTL in
  [E-067](../evidence/physical/security-2026-12-11.md)). VIRTUAL: 17 attacks of the 0.1.7 security suite end
  `not_met` ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)).
- **If broken:** a PC with a failing or unknown fact is reported as meeting Epic's requirements, the first weakness that
  [SECURITY.md](../SECURITY.md) asks people to report.

## INV-03

**A virtual TPM never gives `met`.**

- **Rule:** `met` needs TPM-1 PASS. Remotely, TPM-1 passes only if the EK certificate chains to an anchor classed
  `physical`, the AK is bound to the EK and the quote verifies. A TPM classed `virtual` gives TPM-1 WARN and therefore at
  most `met_on_virtual_tpm` (exit code 3); a verifier started with `--require-physical` fails it. Locally, TPM-1 warns
  whenever `systemd-detect-virt` reports virtualization. In the version after 0.1.10, TPM-1 warns locally and remotely, also for a
  `physical` TPM, when the PC shows a sign of a virtual machine or reports one ([D-355](decisions.md#d-355)).
- **Details:** a certificate whose model is `swtpm`, or whose manufacturer id is `00001014` (the id swtpm uses), or one
  that chains to an anchor given with `--trust-virtual`, is classed `virtual` whatever else it shows. A chain with any
  problem is `untrusted`. In remote attestation VIRT-1 is always reported. All exit codes:
  [protected-gaming-mode.md](protected-gaming-mode.md#exit-codes).
- **Why:** [DEVELOPMENT.md section 0](../DEVELOPMENT.md#0-ground-rules-from-the-project-brief) (never hide
  virtualization); [R7](threat-model.md#r7--vm-based-cheating--mitigated-by-disclosure--open-for-a-real-tpm-that-a-vm-has-to-itself); [D-004](decisions.md#d-004);
  requirements EAC-2 and TGOS-VIRT.
- **Enforced in:** `src/tgos/policy/checks.py` `evaluate` (TPM-1 and VIRT-1) and `eac_v2_verdict`;
  `src/tgos/tpm/ekcert.py` `validate_ek_certificate`; `src/tgos/verifier/service.py` `Verifier.appraise`
  (`require_physical`); `src/tgos/cli.py` `EXIT`.
- **Tests:** `tests/test_policy.py::test_remote_virtual_tpm_is_never_reported_as_full_pass`,
  `tests/test_policy.py::test_protected_mode_command_line_meets_eac_v2_requirements` (locally in a VM:
  `met_on_virtual_tpm`), `tests/test_ek_and_credential.py::test_swtpm_never_classified_physical_even_if_misconfigured`,
  `tests/test_ek_and_credential.py::test_lab_ek_certificate_chains_and_is_virtual`,
  `tests/test_policy_honesty.py::test_e2e_virtual_tpm_is_disclosed_whatever_the_attester_says`,
  `tests/test_policy_honesty.py::test_virt1_is_always_emitted_in_remote_attestation`,
  `tests/test_verdict_r4.py::test_genuine_protected_vector_stays_met_on_virtual_tpm`, and `tests/test_virtual_signs.py`. No unit test covers
  `--require-physical`; only the lab's N-12 does.
- **Level:** VIRTUAL: P-01 (local) and P-02 (remote) give `met_on_virtual_tpm`, N-12 gives TPM-1 FAIL
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). PHYSICAL, for the other side: the Intel PTT of the one
  real PC, whose EK chain reaches Intel's pinned root, gives `hardware_trust: physical` and `met` from a verifier started
  with `--require-physical` ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json),
  [command](../evidence/physical/first-start-2026-12-10/verify-result.txt), E-064). Locally, up to 0.1.10, a virtual machine
  that `systemd-detect-virt` does not see goes unnoticed (VIRTUAL, with systemd's answer replaced by `none` in an ordinary VM, E-691). In the version after 0.1.10 one that shows no sign either does (THEORETICAL). With a
  real TPM of its own, a virtual machine that shows no sign, or leaves the signs out of the report it sends, gives `met` remotely too ([KI-395](known-issues.md)). When the tool cannot run or cannot tell and there is no
  sign, the value `unknown` counts as not virtual (`src/tgos/status/collectors.py` `detect_virtualization`).
  Since 0.1.9 a failing `systemd-detect-virt` (no output, exit 1) is "cannot tell", not `none`, so the CPU's flag
  decides (audit L-4, [KI-104](known-issues.md), UNIT: `tests/test_audit2_local.py::test_l4_*`); up to 0.1.8 it read as
  `none`. Only remote attestation proves the TPM
  ([R7](threat-model.md#r7--vm-based-cheating--mitigated-by-disclosure--open-for-a-real-tpm-that-a-vm-has-to-itself)).
- **If broken:** a VM or a TPM emulator passes as real hardware.

## INV-04

**Attester-reported facts never make a check pass, PM-2 excepted (see Details).**

- **Rule:** in remote attestation, a fact that only the attester's own software reports, and that the quote does not
  bind, can make a check FAIL or UNKNOWN but never makes it pass on its own.
- **Details:** every remote row with basis `runtime` that would pass or be n/a becomes UNKNOWN. K-5 can pass remotely
  only if the measured `lsm=` requests `bpf`. IO-1 passes remotely on the measured request and the firmware's PCR 7
  events; the attester's IOMMU facts can only add failures, its chassis type never grants the handheld exemption, and its
  CPU vendor is not trusted. MB-3 (the attester's `/proc/cmdline` against the measured line) can only FAIL or stay
  UNKNOWN, and it is not counted. PM-2 is the one documented exception: its remote PASS rests on the attester's report
  alone, but an attester that reports nothing gets n/a, which the verdict counts the same, so the report can only move
  the verdict toward `not_met` ([R2](threat-model.md#r2--runtime-iommu-downgrade-on-an-unbound-device--partial-closed-for-a-running-protected-boot-not-attestable),
  [D-009](decisions.md#d-009)).
- **Measured states** (E-476, for the version after 0.1.10; [D-219](decisions.md#d-219)): a state that the published initrd
  measured into PCR 11 is not the attester's report. Where K-13 can read it, it decides K-2 to K-5, IO-1 and IO-2: a
  contradiction fails the check whatever is reported, and a state that meets the check gives a remote pass the basis
  `measured`. It never makes a pass of a fail, a warning or an unknown (`count_measured_state` in `checks.py`;
  `tests/test_measured_state.py`).
- **Why:** [D-023](decisions.md#d-023);
  [threat model §4.4](threat-model.md#44-attestation-agent-attester-root-and-local-status),
  [R12](threat-model.md#r12--handheld-iommu-exemption--by-design-fails-closed); requirements EAC-5, EAC-8, TGOS-PM-2,
  TGOS-MB-3.
- **Enforced in:** `src/tgos/policy/checks.py` `evaluate` (the remote rule at its end, and the K-5 and IO-1 blocks),
  `protected_enforcement_check`; `src/tgos/verifier/service.py` `runtime_cmdline_check`.
- **Tests:** `tests/test_policy_honesty.py::test_attester_reported_iommu_state_can_only_add_failures`,
  `tests/test_policy_honesty.py::test_k5_attester_report_can_only_add_a_failure`,
  `tests/test_policy_honesty.py::test_k5_remote_pass_says_the_measured_lsm_is_only_the_request`,
  `tests/system/test_suite_regressions.py::test_remote_io1_does_not_trust_the_attester_reported_cpu_vendor`,
  `tests/system/test_suite_regressions.py::test_remote_attester_cannot_claim_the_handheld_exemption`,
  `tests/test_cmdline_semantics.py::test_attester_cannot_inflate_exemptions`,
  `tests/test_verdict_r4.py::test_pm2_remote_reported_failing_fails`,
  `tests/test_verdict_r4.py::test_pm2_remote_incomplete_report_is_unknown`,
  `tests/test_verdict_r4.py::test_pm2_remote_junk_from_the_attester_never_passes`,
  `tests/test_protocol_hardening.py::test_mb3_is_never_silently_absent`.
- **Level:** VIRTUAL: N-09g (a forged runtime report on a General boot), N-09i (a claimed AMD processor) and N-09j (a
  claimed handheld) stay `not_met` ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). The real PC's signed
  result shows these bases ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json)), but no
  forged report was tried there.
- **If broken:** a changed agent makes a weakened PC look protected.

## INV-05

**Every fact names its basis.**

- **Rule:** every check states the basis of its evidence (`measured`, `tpm`, `runtime`, `measured+runtime`,
  `attester-reported`, `measured+attester-reported`). A signed result marks the platform fields that the attester sent
  (`virtualization`, `kernel`, `os`) as attester-reported, and it names the TPM's maker, model and EK chain only for a
  TPM that the verifier proved.
- **Why:** the honesty rules ([CONTRIBUTING.md](../CONTRIBUTING.md)); [threat model §4.4](threat-model.md#44-attestation-agent-attester-root-and-local-status).
- **Enforced in:** `src/tgos/policy/checks.py` (each `Check` carries its basis); `src/tgos/verifier/service.py`
  `Verifier.appraise` (the `platform` block); `src/tgos/dashboard/model.py` `BASIS`; `src/tgos/cli.py` `_print_checks`.
- **Tests:** `tests/test_round4_protocol.py::test_attester_reported_bases_have_labels_and_legend_entries`,
  `tests/test_protocol_hardening.py::test_platform_fields_from_the_attester_are_labelled_in_the_signed_result`,
  `tests/test_policy_honesty.py::test_remote_io1_pass_names_its_basis`,
  `tests/test_review_regressions.py::test_verifier3_trust_labels_only_for_a_proven_tpm`,
  `tests/test_round4_protocol.py::test_virt1_unknown_is_not_a_virtual_platform`.
- **Level:** PHYSICAL: the result that the real TPM signed carries these labels
  ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json), E-064). VIRTUAL: P-02
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)).
- **If broken:** a reader takes the attester's word for a measurement.

## INV-06

**Measured facts count only from a TPM-bound, sealed log.**

- **Rule:** a fact read from the event log counts only if each event's data hashes to its digest and the log's replay
  equals the TPM's PCR values (read locally, or quoted). Otherwise MB-1 or MB-2 fails and every other measured row
  becomes UNKNOWN. One narrower case (since 0.1.9, [D-107](decisions.md#d-107)): when every PCR the policy reads (2, 4, 7, 8, 9, 14)
  replays and IMA's `boot_aggregate` equals the TPM's own PCR 0 to 9, MB-1 still fails, the rows that read only those
  PCRs keep their results, and MB-2 and K-1 (which read every PCR) can fail but not pass. In remote attestation a measured row other than MB-1 can pass only when IMA's `boot_aggregate`, bound
  through PCR 10, equals the replayed PCR 0 to 9 (the seal). A seal that contradicts the log makes those rows UNKNOWN
  locally too.
- **K-11** (since 0.1.9, not counted in the verdict) reads another log: PCR 11 and systemd's measurement log
  ([D-115](decisions.md#d-115), [D-121](decisions.md#d-121)). It passes only if PCR 11 is TPM-bound (remotely, only
  from a verified quote that covers it) and the log replays to it. The IMA seal does not cover PCR 11, so it also needs
  K-10 on an initrd marked `pins_deployment`, K-6, and `tgos.mode=protected` in systemd's reading of the command line
  (`deployment_check` in `checks.py`, `judge` in `src/tgos/policy/deployment.py`; `tests/test_deployment_pin.py`, for
  example `::test_a_log_that_does_not_replay_fails`, `::test_pcr_11_counts_only_from_a_verified_quote_that_covers_it`,
  `::test_without_k10_pcr_11_proves_nothing`, `::test_a_published_initrd_not_shown_to_measure_proves_nothing`).
- **K-12** (since 0.1.9, not counted in the verdict) reads only the entries of the IMA list that PCR 10 binds, only when
  the firmware measured Secure Boot as on and IMA recorded at least one module file, and only with an `ok` seal: the seal carries those entries (`BootSeal.entries`, never in a result), and the verifier replaces a
  seal whose quote did not verify ([D-133](decisions.md#d-133); `kernel_modules_check` in `checks.py`, `judge` in
  `src/tgos/policy/kernelmodules.py`; `tests/test_kernel_modules.py`, for example
  `::test_k12_is_unknown_without_a_bound_list_and_an_intact_seal`,
  `::test_k12_through_the_real_verifier_needs_an_intact_seal`, `::test_the_local_collector_passes_the_bound_entries`).
  A module that a release withdrew (`withdrawn_modules`) fails K-12 by the rule of an unknown module, and a withdrawal in any
  list wins ([D-134](decisions.md#d-134); `tests/test_module_withdrawal.py`).
- **K-13** (since 0.1.9, not counted in the verdict; its states decide six other checks, and since [D-345](decisions.md#d-345) PM-2, last sentence) judges the initrd's posture word only where K-11's words prove something
  (`pcr11_reading()` in `checks.py`: K-10 matched an initrd that writes the record, `records_state` ([D-331](decisions.md#d-331)), K-6 passes, systemd's own reading holds
  `tgos.mode=protected`, PCR 11 is TPM-bound and its log replays), only in the place right after `enter-initrd`, and
  proves the IOMMU groups' types only with a deployment word measured after D-129's check (`posture.AFTER_LOCK`). The
  initrd measures the word only after that check ([D-180](decisions.md#d-180); `tests/test_posture.py`, for example
  `::test_k13_needs_a_record_and_k11s_other_preconditions`, `::test_a_posture_proves_the_lock_only_with_a_word_from_after_the_check`,
  `::test_the_lock_words_after_the_posture_are_the_verifiers_list`). K-2 to K-5, IO-1 and IO-2 take its states only after
  the downgrades of this rule, and only while K-10 still passes ([D-219](decisions.md#d-219);
  `tests/test_measured_state.py::test_a_word_that_rests_on_an_unverified_k10_decides_nothing`). A remote pass of IO-1 or K-5
  needs them, on a line with `systemd.import_credentials=no`: the attester's report alone leaves the check unknown ([D-331](decisions.md#d-331); `tests/test_own_report.py`).
- **K-14** (for the version after 0.1.10, not counted in the verdict) judges the initrd's settings word only where K-11's words prove something, as K-13 does, and only in the place right after the posture word. It passes only
  when every kind was read and is zero and a list names the measured version, because the comparison is with that version's own files. The word holds numbers: no name, content or digest of a setting is in the evidence or in a
  verifier's result ([D-335](decisions.md#d-335); `tests/test_settings.py`, for example `::test_what_is_not_shown_is_unknown_and_never_a_pass`, `::test_the_agent_sends_no_name_and_no_list`,
  `::test_the_pc_shows_the_names_and_a_verifier_never_has_them`).
- **Why:** [D-007](decisions.md#d-007);
  [R1](threat-model.md#r1--post-boot-pcr-8--pcr-14-append--mitigated-e-018-e-020-e-034-live-proofs-e-023-e-036),
  [threat model §4.3](threat-model.md#43-measured-boot-event-log); requirements EAC-4 and TGOS-LOG-1.
- **Enforced in:** `src/tgos/eventlog/tcg.py` (`check_event_data`, `check_all`); `src/tgos/eventlog/ima.py`
  `check_boot_aggregate`; `src/tgos/verifier/service.py` `bind_ima_pcr10`, `Verifier.appraise`;
  `src/tgos/policy/checks.py` `evaluate` (the downgrades at its end, `gap_excused`, `GAP_UNPROVABLE`).
- **Tests:** `tests/system/test_suite_regressions.py::test_measured_checks_are_unverified_when_the_log_is_not_bound`,
  `tests/test_vectors_core.py::test_event_data_is_bound_to_digests`,
  `tests/test_vectors_core.py::test_forged_cmdline_text_detected`,
  `tests/test_vectors_core.py::test_forged_event_digest_breaks_quote_binding`,
  `tests/test_append_attack.py::test_appended_protected_cmdline_is_rejected`,
  `tests/test_ima_seal.py::test_e2e_sealed_protected_boot_is_met`,
  `tests/test_ima_seal.py::test_policy_remote_seal_states`,
  `tests/test_ima_seal.py::test_policy_local_seal_states`,
  `tests/test_ima_seal.py::test_genuine_vtpm_quote_binds_pcr10_only_through_ima_replay`,
  `tests/test_firmware_log_gap.py` (D-107: which gaps are excused, and that MB-2 and K-1 cannot pass across one).
- **Level:** PHYSICAL: with the real TPM, a word added to the logged command line fails MB-2 (N-09bp), the same with
  matching digests fails MB-1 and TPM-1 (N-09cp) ([record](../evidence/physical/security-2026-12-11.md), E-067); the
  genuine result has the seal `ok` with 211 IMA entries bound
  ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json)). VIRTUAL: N-09b, N-09c
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)).
- **If broken:** root appends or rewrites events after the start and makes a weakened boot look protected.

## INV-07

**A quote is fresh, used once and bound to its session.**

- **Rule:** the quote's nonce is SHA-256 over `tgos-attest-v1`, the session id, the secret that only the certified TPM
  could recover, and the relying party's challenge. A proof for a player's connection (for the version after 0.1.10,
  [D-350](decisions.md#d-350)) has the label `tgos-attest-session-v1` instead, and the binding to that connection in the
  challenge's place: the result names the two in different fields, and an answer to a challenge never counts for a
  connection. A session can be used once, and its answer has to be complete within
  30 s (`--answer-limit`, at most 60; [D-366](decisions.md#d-366), for 0.9; 120 s up to 0.1.10). The values of PCR 0 to 9
  and 14 that the policy uses come from the replay of the event log, which the quote must match; PCR 10 is bound
  through the replay of the IMA list. Values that the attester states are never used.
- **Details:** the session id (16 bytes) and the secret (32 bytes) are random; a challenge has 8 to 64 bytes, a `session_binding` 32, and a
  request with both is refused. Evidence
  that names another session, carries other keys, or whose quote is not the session's activation token is refused before
  the session is used up. The quote must come from the TPM (`TPM_GENERATED`), be signed with a scheme and hash of SHA-256
  or stronger, and cover the required PCRs with a digest of the exact size. Since 0.1.8 the quote may select only the SHA-256
  bank, with at most 3 bytes of `pcrSelect` (PCR 0 to 23), no bank twice and only hash algorithms TGOS can name; a quote that
  does not is refused before the session is used up (audit TPM-1, TPM-3).
- **Why:** [D-004](decisions.md#d-004); [threat model §4.5](threat-model.md#45-development-verifier);
  [protocol §7](attestation-protocol.md#7-cryptographic-bindings-the-core-of-the-protocol); requirement TGOS-ATT-1. A
  live relay to another, compliant PC passes with a challenge. A binding refuses it unless that PC's administrator, or a
  program with administrator rights on it, gives the TPM the other connection's value. That helper has to stay for the next
  question: up to 420 seconds later with the numbers a game server starts with (KI-390, [R6](threat-model.md#r6--relay--cuckoo-attestation--partial--out-of-scope-fixable)).
- **Enforced in:** `src/tgos/evidence.py` `derive_nonce`, `REQUIRED_BOUND_PCRS`; `src/tgos/verifier/service.py`
  `ANSWER_LIMIT`, `SESSION_TTL`, `Verifier.create_session`, `Verifier._open_session`, `Verifier._consume`, `Verifier._admit`,
  `Verifier.appraise`, `PCR_BANKS`; `src/tgos/tpm/quote.py` `verify_quote`; `src/tgos/tpm/structures.py`
  `parse_pcr_selection_list`. The binding: `src/tgos/session.py` `binding`, `PlayerSessions`.
- **Tests:** `tests/test_vectors_core.py::test_wrong_nonce_rejected`,
  `tests/test_vectors_core.py::test_modified_quote_rejected`,
  `tests/test_vectors_core.py::test_quote_verifies_with_replayed_and_quoted_pcrs`,
  `tests/test_protocol_hardening.py::test_a_session_cannot_be_burnt_by_a_party_that_only_knows_its_id` (also: used once),
  `tests/test_verifier_one_session_one_result.py` (used once also when the same evidence arrives twice at the same moment, E-733),
  `tests/test_round4_protocol.py::test_evidence_for_no_open_session_is_refused_before_the_body_is_buffered`,
  `tests/test_review_regressions.py::test_tpm3_pcr_length_smuggling_on_the_genuine_quote_fails_closed`,
  `tests/test_review_regressions.py::test_verifier6_sha1_attestation_keys_and_quotes_are_refused`,
  `tests/test_audit_verifier.py::test_tpm1_a_quote_over_a_bank_the_verifier_does_not_use_is_refused_before_the_session_is_used`,
  `tests/test_audit_verifier.py::test_tpm3_a_quote_with_an_sm3_bank_is_refused_before_the_session_is_used` (0.1.8),
  `tests/test_player_session.py` (the label and the field of a binding, and every refusal of a game server),
  `tests/test_key_proof.py::test_an_answer_after_the_limit_is_refused`,
  `tests/test_key_proof.py::test_waiting_for_the_verifier_is_not_counted_against_the_pc`,
  `tests/test_key_proof.py::test_over_http_the_limit_ends_with_the_last_byte_of_the_answer` (for 0.9). P-04 sends evidence after the limit in the lab
  (`tests/test_result_linkers.py::test_p04_waits_for_the_answer_limit_and_a_verifier_without_one_does_not_pass`).
- **Level:** the limit of 30 s (for 0.9) is UNIT (E-710). The rest: PHYSICAL: with the real TPM, evidence handed in after 125 s, when the session of 120 s was over, was refused (P-04), accepted evidence sent again
  in three ways was refused (N-09ap), and a correctly signed quote over PCR 0 to 7 only failed MB-1 and TPM-1 (N-09f)
  ([record](../evidence/physical/security-2026-12-11.md), E-067). VIRTUAL: P-04, N-09a, N-09f (PCR 8, 9 and 14 left
  out) ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). Not executable in the security suite: a relay (X-05).
  The binding to a player's connection: UNIT (E-680) and VIRTUAL (E-681), not with a physical TPM.
- **If broken:** old or borrowed evidence passes as the PC's present state.

## INV-08

**The EK certificate must chain to a configured anchor.**

- **Rule:** TPM-1 passes only for an EK certificate whose key is the TPM's EK and whose chain reaches a trust anchor that
  the verifier was given (`--trust-physical-dir`, `--trust-virtual`). The chain may run only through strictly encoded
  intermediates, from the verifier's store or from the TPM, or through a non-strict intermediate whose hash
  `data/tpm-roots/index.json` pins and whose signature over its original bytes a configured anchor has verified. Any
  problem makes the TPM `untrusted`. Since 0.1.8 (audit EK-1 to EK-5, [D-042](decisions.md#d-042)): the leaf must be for an
  EK (the EK purpose `2.23.133.8.1` in its EKU, or without an EKU a TCG subjectAltName naming a TPM maker; not a CA; no
  `keyCertSign` or `cRLSign`); every intermediate must be within its validity period, keep its `pathLenConstraint` and
  have `keyCertSign`; and a critical extension that TGOS does not know makes a certificate unusable. These are problems,
  no longer warnings. Since the second round (E-095): an intermediate that has an EKU must name `tcg-kp-EKCertificate` or
  `anyExtendedKeyUsage` (EKU chaining, RE-1: a DICE Embedded CA cannot issue an EK leaf; a CA with no EKU at all is not
  restricted, [KI-62](known-issues.md), unless, since 0.1.9, it carries DICE evidence: then it needs the EK purpose or a chain that
  ends at one of Intel's own anchors, [D-105](decisions.md#d-105); `2.23.133.8.12`, the purpose of Intel's on-die PTT CAs, counts only in a
  chain that ends at a key of Intel's On-Die CA, [D-066](decisions.md#d-066)); an intermediate that expired after it issued the certificate below it is used with
  a warning, and one that expired before, or is not yet valid, is refused ([D-043](decisions.md#d-043)); and the unsigned
  EK certificate is read in bounded time (INV-20, INV-21). Since E-236 (in 0.1.9, [D-118](decisions.md#d-118)): an RSA EK whose
  modulus has ROCA's fingerprint (CVE-2017-15361) is a problem, because its private key can be computed. Since E-237
  (since 0.1.9, [D-119](decisions.md#d-119)): a certificate on the path (the EK certificate, a stored intermediate, one the TPM sends,
  or a pinned non-strict one) that the trust set's revocation list (`data/tpm-roots/revoked.json`) names is a problem; a
  anchor that it names is not used, whichever of the two was read first; and a list that exists but cannot be read is a problem for every EK
  certificate. Since version 0.9 ([D-465](decisions.md#d-465)): an EK certificate that is not strict DER may have one of three known
  defects (names in another order, "critical: no" in writing, times without seconds). Its content is read from a copy in DER's
  form, which passes every rule above, and its signature is verified over the original bytes, never over the copy; any other
  defect is a problem. Two names that differ only in the order inside a SET, or in their text types, are the same name.
- **Details:** certificates from the TPM (`ek_chain`, read from the NV indices `0x01C00100` to `0x01C001FF`; at most 16,
  each at most 16 KiB) are untrusted path material and never read leniently. Intel PTT needs them: its issuing
  authorities are stored only in the TPM (E-015). The verifier refuses a session without an EK certificate. If the TPM
  stores no RSA EK certificate, the agent asks the TPM maker's service ([INV-19](#inv-19)). A leaf with no EKU, `cA=FALSE`,
  no signing key usage and a TCG subjectAltName naming a TPM maker that is a key of `TPM_MANUFACTURERS` (RE-2) is still
  accepted, with a warning ([KI-62](known-issues.md)).
- **Why:** [D-005](decisions.md#d-005); [threat model §4.2](threat-model.md#42-tpm--the-ekak-identity); requirements
  EAC-2 and TGOS-ATT-1.
- **Enforced in:** `src/tgos/tpm/ekcert.py` `validate_ek_certificate`, `TrustStore.verify_lenient`,
  `load_pinned_index`, `Revocations`, `TrustStore.revoked`, `_load_leaf`, `_load_repaired_leaf`, `_strict_copy`, `_same_name`, `TrustAnchor.issues`, `_leaf_profile_problems`, `_issuer_problems`, `_dice_layer`, `_intel_firmware_anchor`, `_strict_issuer_problems`, `parse_lenient_intermediate`, `_names_a_tpm_maker`, `_oid`, `_extension_list`, `KNOWN_CRITICAL_EXTENSIONS`; `src/tgos/agent/agent.py` `read_ek_chain`, `_online_ek_certificate`;
  `src/tgos/verifier/service.py` `Verifier.create_session`; `src/tgos/cli.py` `cmd_verifier`.
- **Tests:** `tests/test_ek_and_credential.py::test_untrusted_without_anchor`,
  `tests/test_ek_and_credential.py::test_cert_key_must_match_tpm_ek`,
  `tests/test_round4_protocol.py::test_genuine_ondie_issuing_cas_reach_the_pinned_ondie_root`,
  `tests/test_round4_protocol.py::test_a_tampered_lenient_intermediate_is_never_used`,
  `tests/test_round4_protocol.py::test_a_lenient_intermediate_is_unused_until_its_pinned_issuer_verifies_it`,
  `tests/test_round4_protocol.py::test_a_non_strict_certificate_from_the_tpm_is_ignored_never_trusted`,
  `tests/test_round4_protocol.py::test_a_session_whose_tpm_chain_holds_the_csme_intermediate_is_not_refused`,
  `tests/test_ekcert_intel_odca.py::test_pins_match_two_sources`,
  `tests/test_ekcert_intel_odca.py::test_tampered_intermediate_rejected`,
  `tests/test_ekcert_intel_odca.py::test_unparsable_files_are_skipped_not_trusted`,
  `tests/test_tpm_revocation.py` (revocation list, E-237), `tests/test_ek_not_strict_der.py` (E-910),
  `tests/test_audit_ekcert.py` (101 tests: `test_ek1_*` to `test_ek5_*`, `test_re1_*` to `test_re5_*`, the `test_control_*` and `test_kill_*` tests; 0.1.8).
- **Level:** PHYSICAL, one Intel PTT only: its chain was read from Windows
  ([record](../evidence/physical/intel-ptt-ek-chain.md), E-015) and, under TGOS, reached Intel's pinned root in the
  attestation that the real TPM signed ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json),
  E-064), by the code of 0.1.7, and by 0.1.8's rules after the fix of KI-90 (E-142,
  [record](../evidence/physical/ek-rules-2026-12-15.md); its on-die certificates are not stored); with another TPM's EK and certificate, the TPM could not open the session's secret and the quote sent
  without it was refused (N-09e, [record](../evidence/physical/security-2026-12-11.md)). VIRTUAL: the lab's own CA for
  swtpm, N-09e ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). The rules added since 0.1.9, ROCA (E-236)
  and revocation (E-237), are UNIT, and so is reading a certificate that is not strict DER (E-910, with one genuine certificate each of
  Intel and AMD, [record](../evidence/fixes/honest-pcs/README.md)). Needs physical: AMD fTPM and discrete TPMs.
- **If broken:** a TPM simulator with a self-made certificate passes as real hardware.

## INV-09

**The AK is a restricted key of the same TPM as the EK, and the TPM itself says so.**

- **Rule:** the AK must be a restricted signing key that the TPM made and can never export (`fixedTPM`, `fixedParent`,
  `sensitiveDataOrigin`, `restricted`, `sign`, not `decrypt`), an RSA key of at least 2048 bits, with a name algorithm
  and a fixed RSASSA or RSAPSS signing scheme of SHA-256 or stronger. An elliptic-curve AK is refused: TPM-Fail gives
  its private key away on Intel's fTPM and ST33 TPMs before their fixes (E-238, [D-120](decisions.md#d-120)). An RSA AK whose modulus has ROCA's fingerprint is
  refused (E-236, [D-118](decisions.md#d-118)). Since 0.1.9 the verifier takes only one EK, the TCG RSA 2048 key of
  template L-1 ([D-123](decisions.md#d-123)). The verifier encrypts the session secret to the EK
  for exactly this AK's name, so only the TPM that holds both can recover it and build the nonce. `tgos verifier` also
  requires the quote's `qualifiedSigner` to be the AK's Qualified Name under the EK. That check is also what ties the EK
  area the client presents to the TPM's own key, and so makes one pseudonym per TPM true ([D-123](decisions.md#d-123),
  amended by E-251); the result's `subject.ek_pseudonym_bound` says whether it held.
- **The TPM's own word (for 0.9, [D-365](decisions.md#d-365)):** the secret alone does not prove it on a TPM without the repair for
  CVE-2026-6726 ([KI-405](known-issues.md)). So the TPM must also certify the AK (`TPM2_Certify`) with three HMAC keys that the verifier made
  for this session and wrapped for the EK. Each statement must carry the AK's Name and, as its Qualified Name, the AK's under this EK; the
  second is what a key outside the TPM does not get. TPM-1, the TPM's trust and `ek_pseudonym_bound` need all three. A proof that is there and
  does not hold is never accepted; one that is missing only with `--key-proof-check report`. The result then says `missing`, its pseudonym is not
  bound, and `tgos verify-result` says so and refuses it with `--require-met` or `--require-baseline`. A TPM whose RSA
  decryptions can be timed (CVE-2026-6727) could still give the secret and the HMAC keys away: the 30 s of [INV-07](#inv-07) are the only guard
  against that ([D-366](decisions.md#d-366)).
- **Why:** [D-004](decisions.md#d-004); [threat model §4.2](threat-model.md#42-tpm--the-ekak-identity);
  [protocol §7](attestation-protocol.md#7-cryptographic-bindings-the-core-of-the-protocol); requirement TGOS-ATT-1.
- **Enforced in:** `src/tgos/tpm/structures.py` `check_attestation_key`, `check_endorsement_key`,
  `ak_qualified_name_under_ek`;
  `src/tgos/tpm/credential.py` `make_credential`; `src/tgos/tpm/keyproof.py`; `src/tgos/verifier/service.py` `Verifier.create_session`,
  `Verifier._admit`, `key_proof`, `Verifier.appraise`; `src/tgos/cli.py` (`--qualified-signer-check` and `--key-proof-check`, default
  `enforce`; the library's default is `report`, for simulation harnesses).
- **Tests:** `tests/test_ek_and_credential.py::test_make_credential_round_trip`,
  `tests/test_ak_ecc_refused.py` (E-238),
  `tests/test_ek_and_credential.py::test_wrong_name_fails_integrity`,
  `tests/test_vectors_core.py::test_non_restricted_key_rejected`,
  `tests/test_review_regressions.py::test_verifier6_sha1_attestation_keys_and_quotes_are_refused`,
  `tests/test_review_regressions.py::test_verifier6_oversized_qualified_signer_is_rejected`,
  `tests/test_protocol_hardening.py::test_verify_quote_enforces_the_expected_qualified_signer_on_the_genuine_quote`,
  `tests/test_protocol_hardening.py::test_enforcing_verifier_meets_a_sealed_protected_boot_and_rejects_a_foreign_signer`,
  `tests/test_protocol_hardening.py::test_tgos_verifier_cli_enforces_the_qualified_signer_by_default`,
  `tests/test_ek_roca_verifier.py` (ROCA keys, E-236),
  `tests/test_tpm_identity.py` (the EK template),
  `tests/test_key_proof.py` (the key proof, E-710).
- **Level:** PHYSICAL: the real TPM refused a secret for a key it does not hold and one made for another TPM (P-03);
  it would not load another TPM's AK, and the quotes then signed with its own AK were refused (N-09d); with another
  TPM's EK it could not open the session's secret (N-09e) ([record](../evidence/physical/security-2026-12-11.md),
  E-067); the genuine result records the qualified signer as matching and enforced
  ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json)). VIRTUAL: P-03, N-09d, N-09e
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). The rules added since 0.1.9 that refuse an elliptic-curve
  or ROCA AK are UNIT; the level of the EK template rule is in [D-123](decisions.md#d-123). The TPM's own word (for 0.9) is UNIT:
  TGOS's real programs with a software TPM (E-710). No physical TPM has given it yet.
- **If broken:** a key outside the TPM signs quotes in the TPM's name.

## INV-10

**A result counts only if a pinned key signed it and it is current.**

- **Rule:** an attestation result counts only if its Ed25519 signature verifies with a verifier key pinned beforehand
  (`--verifier-key`, or `VERIFIER_PUBLIC_KEY` in `/etc/tgos/attestation.conf`), it belongs to this session and challenge,
  and it is within its signed lifetime. Without a pinned key it is UNAUTHENTICATED (exit code 5) and never authoritative,
  whatever verdict it shows.
- **Details:** the verifier signs canonical JSON and sets `expires_at` 600 s after `issued_at`. A result without a valid
  `expires_at`, or with a lifetime of 0 or less or of more than 24 hours, is never current. The agent accepts only
  results for its session and pinned key and saves no other. It talks to `https://` or to a loopback `http://` address
  only, unless `ALLOW_INSECURE_HTTP` allows plain `http://`, follows no redirect, and refuses a malformed pinned key
  before any TPM work. Since 0.1.9 (audit L-1, [D-070](decisions.md#d-070), [KI-97](known-issues.md)) a loopback address
  must be written out (`localhost` is refused), and over plain `http://` the agent sends nothing until `/proc/net/tcp`
  or `tcp6` shows that the socket that took this very connection belongs to root or to its own user;
  `ALLOW_INSECURE_HTTP` turns that check off too. It also reads at most 4 MiB of an answer, cuts a refusal text to 300
  characters, refuses a result that would make `latest.json` larger than 4 MiB, and `tgos status` reads no more than
  that (audit L-2, [KI-102](known-issues.md)). The agent, `tgos status` and `tgos verify-result` read
  `/etc/tgos/attestation.conf` with one parser, `src/tgos/attestconf.py` (audit L-5, [KI-105](known-issues.md)). `tgos
  status` and the dashboard show a saved result as current only if it is authenticated, within its lifetime and not
  recorded in an earlier boot (the dashboard since the version after 0.1.10 also before the first check of a start, KI-414). A result is saved only if
  no later quote of the same start is saved already and, where a verifier is configured, only if it is that verifier's
  ([D-374](decisions.md#d-374)). The verifier creates its signing key with mode 0600. Since 0.1.8 (audit VER-3, VER-4):
  `tgos verify-result`, the agent and the verifier read JSON strictly (a key twice in an object, a non-finite number or
  nesting that is too deep is refused), the signature, the embedded key and the pinned key must be base64 in its one
  spelling (`b64encode`'s: RV-3), the agent refuses a pinned key in another spelling before any TPM work,
  `verify-result` prints the signed verdict and `hardware_trust`, and a verifier answer that cannot be shown ends in
  exit code 2. The agent refuses an answer that is not I-JSON (an unpaired surrogate, RV-1), and printing never ends in
  exit code 1: stdout writes text it cannot encode as a backslash escape (`cli.main`). Since 0.1.9 an empty `--challenge`
  or `--expect-*` value is an error, not a check that is skipped (E-219), and `verify-result` can require what the
  signed result must hold: `--require-met`, `--require-pass CHECK` (only a pass that rests on the TPM counts),
  `--require-min-release` and `--require-baseline N`, which also judges the signed checks itself and needs a physical TPM
  ([D-128](decisions.md#d-128), [D-131](decisions.md#d-131), [D-215](decisions.md#d-215)). Also since 0.1.9 ([D-175](decisions.md#d-175)): a
  result issued more than 300 s in the reader's future is not current; `tgos status` and the dashboard show no result as current while the
  last status check heard nothing from the TPM ([KI-204](known-issues.md)); and a verifier that cannot record a result does not give it.
- **Why:** [threat model §4.4](threat-model.md#44-attestation-agent-attester-root-and-local-status) and
  [§4.5](threat-model.md#45-development-verifier);
  [protocol §7b](attestation-protocol.md#7b-result-authentication-on-the-attester); requirement TGOS-ATT-1.
- **Enforced in:** `src/tgos/verifier/service.py` `Verifier.appraise`, `verify_result_signature`, `result_lifetime`,
  `_write_private`; `src/tgos/agent/agent.py` `check_pinned_key`, `check_result`, `check_result_shape`, `_NoRedirect`,
  `listener_problem`, `_server_end_uid`, `_post` (`MAX_ANSWER`), `_bounded_json` (`MAX_SAVED`); `src/tgos/attestconf.py`;
  `src/tgos/evidence.py` `verifier_url_problem`, `strict_json_loads`, `refuse_unpaired_surrogates`, `strict_b64decode`; `src/tgos/cli.py` `main`, `cmd_attest`, `cmd_verify_result`,
  `describe_last_attestation`; `src/tgos/dashboard/model.py` `build_attestation`.
- **Tests:** `tests/test_protocol_hardening.py::test_unpinned_attest_is_never_authoritative`,
  `tests/test_protocol_hardening.py::test_plain_http_to_a_non_loopback_verifier_is_refused_unless_allowed`,
  `tests/test_protocol_hardening.py::test_verifier_redirects_are_not_followed`,
  `tests/test_protocol_hardening.py::test_a_malformed_pinned_key_is_refused_before_any_tpm_work`,
  `tests/test_protocol_hardening.py::test_dashboard_never_uses_an_unpinned_result`,
  `tests/test_protocol_hardening.py::test_verify_result_checks_challenge_ak_name_and_ek_pseudonym`,
  `tests/test_round4_protocol.py::test_verify_result_fails_without_a_valid_expires_at`,
  `tests/test_round4_protocol.py::test_a_genuine_legacy_result_is_not_valid_forever`,
  `tests/test_round4_protocol.py::test_the_dashboard_never_shows_an_expired_or_lifetime_less_result_as_current`,
  `tests/test_review_regressions.py::test_agent7_only_results_for_this_session_and_the_pinned_key_are_accepted`,
  `tests/test_review_regressions.py::test_agent7_refused_results_are_never_saved`,
  `tests/test_review_regressions.py::test_agent3_verify_result_requires_a_pinned_key`,
  `tests/test_review_regressions.py::test_verifier13_signing_key_is_never_group_or_world_readable`,
  `tests/system/test_suite_regressions.py::test_edited_result_fails`,
  `tests/system/test_suite_regressions.py::test_resigned_forgery_is_rejected_only_with_a_pinned_key`,
  `tests/test_audit_verifier.py::test_ver3_*`, `test_ver4_*`, `test_rv1_*` and `test_rv3_*` (0.1.8),
  `tests/test_audit2_local.py::test_l1_*`, `test_l2_*` and `test_l5_*`,
  `tests/test_edge_units.py::test_a_result_from_the_future_is_not_valid`, `::test_a_result_is_not_current_while_its_tpm_is_silent`,
  `::test_a_result_whose_audit_line_cannot_be_written_is_not_given` and `tests/test_edge_attestation.py::test_8_5_clocks_that_differ_are_named`,
  `tests/test_fuzz_regression.py::test_verify_result_refuses_a_signed_result_out_of_date_or_for_another_party`,
  `tests/test_verify_result_require.py`, `tests/test_verify_result_release.py`, `tests/test_status_over_time.py`.
- **Level:** PHYSICAL: the real TPM's result verified with the pinned key
  ([check](../evidence/physical/first-start-2026-12-10/verify-result.txt)); a result changed to be valid a day longer, and
  the same re-signed with another key, were both refused by `tgos verify-result` (N-09h,
  [record](../evidence/physical/security-2026-12-11.md), E-067). VIRTUAL: P-02, N-09h
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)).
- **If broken:** whoever can answer for the verifier, or edit a saved file, can show `met`.

## INV-11

**The boot path is judged by digests and well-known keys.**

- **Rule:** K-1 passes only if the first boot application in PCR 4 is a Microsoft-signed shim on the Authenticode-digest
  allowlist, followed by an allowlisted GRUB build (and, if it is listed with that shim, MokManager) and then by exactly
  one kernel; nothing may run before shim. PCR 7 must show a well-known boot CA (Microsoft's UEFI CA) as a `db` authority
  before shim's SbatLevel, and every authority that verified the boot path must be on TGOS's well-known list. SB-2 and
  SB-3 accept only keys pinned by the SHA-256 of their public key in `data/wellknown-keys/index.json`; a MOK that is not
  on that list fails SB-3. Labels and device paths never count, only digests. An authority's shape comes from the name of
  its variable, never from its bytes: only shim's own `Shim` entry is a bare certificate, every other one is an
  `EFI_SIGNATURE_DATA` whose first 16 bytes (the owner GUID) are never read as part of a certificate. Whoever enrolls a MOK
  chooses those bytes ([KI-47](known-issues.md), fixed in 0.1.8). Since 0.1.8 (audit, [KI-61](known-issues.md),
  [KI-64](known-issues.md)): SB-2 and K-1 fail on every PCR 7 event that the policy skips (a relabeled authority hides
  nowhere); after shim's SbatLevel K-1 accepts only a key with the role `shim-vendor`, `mok` or `kernel-signer`, so a
  firmware `db` CA (Microsoft's UEFI CA, the Option ROM CA) never verifies a kernel; and SB-3 accepts a `shim-vendor-db`
  leaf only if the shim that ran carries it (`vendor_certs` in `data/reference/shim-allowlist.json`; no record for that
  shim fails closed). Since the second round (E-095, RP-1): SB-2 and K-1 also fail on a PCR 7 configuration event for a
  variable other than `SecureBoot`, `PK`, `KEK`, `db`, `dbx`, `dbt` and `dbr`, on shim's `SbatLevel` before the PCR 7
  separator (the separator must come before shim's `SbatLevel`), and on a log with PCR 7 events and no PCR 7 separator;
  an option ROM's authority before the separator still only warns. Since E-155 (in 0.1.9, [D-078](decisions.md#d-078)): K-1
  fails, whatever the PC's own dbx holds, if any PCR 2 or PCR 4 extension (any logged type except `EV_NO_ACTION`) has the
  SHA-256 digest of a program on Microsoft's dbx list for 64-bit x86 PCs, the optional revocations included (`X64` and
  `X64_OPTIONAL` in `src/tgos/status/dbxlist.py`); the appraiser's own copy of the list decides, never one the attester
  sends; an empty copy fails every boot; no build on the shim or GRUB allowlist may be on the list, and
  `tools/gen-dbx-list.py` stops when a refresh would put one there.
  Since 0.1.9, K-10 also counts on a measured TGOS Protected Gaming Mode boot ([D-106](decisions.md#d-106)): the kernel and
  the initrd must be those of a published release (`data/reference/boot-files.json`). PCR 8 must show one GRUB `initrd`
  command after the kernel, naming files on the kernel's local device, and neither `gfxterm` nor `normal_exit`
  ([D-124](decisions.md#d-124)). The command line must leave a kernel without its initrd no way into user space: every
  `root=` by UUID or label, no `initrd=` ([D-125](decisions.md#d-125)).
- **Why:** [D-007](decisions.md#d-007), [D-002](decisions.md#d-002), [D-019](decisions.md#d-019) (shim, GRUB and
  kernel, no signed UKI), [D-026](decisions.md#d-026) (the firmware-log rules stay strict), [D-078](decisions.md#d-078)
  (revoked programs);
  [threat model §4.1](threat-model.md#41-firmware--boot-chain-shim--grub--kernel),
  [R9](threat-model.md#r9--a-user-enrolled-mok-loads-modules-in-protected-mode--partial-detected-not-prevented);
  requirements EAC-1, EAC-3, TGOS-REF-1, TGOS-MOK-1, TGOS-REV-1.
- **Enforced in:** `src/tgos/policy/measured.py` `tgos_boot_path`, `GrubAllowlist`, `pcr7_unexplained`, `DBX_REVOKED`,
  `_dbx_revoked`, `dbx_problems`; `src/tgos/policy/wellknown.py`
  `WellKnownKeys`, `KERNEL_PATH_ROLES`, `ShimBuild.carries` (loading fails if a file does not match its pinned fingerprint); `src/tgos/policy/checks.py` `evaluate`
  (K-1, SB-1 to SB-3; K-1's evidence `dbx_list`); the lists in `data/reference/` and `data/wellknown-keys/`;
  `lab/image-build.sh` refuses an image whose shim or GRUB is not listed; `tools/gen-dbx-list.py` (`allowlisted`).
  K-10: `src/tgos/policy/bootfiles.py` `boot_files_finding`; `checks.py` `boot_files_check`.
- **Tests:** `tests/test_bootpath_anchor.py::test_pcr4_must_be_exactly_shim_grub_kernel`,
  `tests/test_bootpath_anchor.py::test_fedora_signed_grub_that_measures_no_pcr8_cannot_stand_in_for_tgos_grub`,
  `tests/test_bootpath_anchor.py::test_db_authority_appended_after_shim_ran_fails_k1_without_the_seal`,
  `tests/test_bootpath_anchor.py::test_grub_allowlist_loader_fails_closed`,
  `tests/test_wellknown_keys.py::test_loader_rejects_a_pem_that_does_not_match_its_pin`,
  `tests/test_policy.py::test_rogue_mok_enrolled_and_measured_fails`,
  `tests/test_mok_owner_guid.py` (a crafted owner GUID; 0.1.8),
  `tests/test_policy.py::test_mok_list_substitution_is_detected`,
  `tests/test_append_attack.py::test_appended_benign_moklist_is_rejected`,
  `tests/test_audit_policy.py` (87 tests: `test_sb1_*`, `test_sb2_*`, `test_sb4_*`, `test_rp1_*`, `test_holds_*` and controls; 0.1.8),
  `tests/test_dbx_verdict.py` (33 tests, local and remote, real and virtual TPM; E-155),
  `tests/test_dbx_verdict_review.py` (49 tests: any logged type, both tables in PCR 2, every hit, a bounded detail; E-155's
  independent review). K-10 (since 0.1.9): `tests/test_boot_files.py`, `tests/test_k10_initrd_command.py`,
  `tests/test_k10_root_without_initrd.py`, `tests/test_audit4_boot.py`.
  Two cases stay open and THEORETICAL: a `db` authority relabeled as the first `db` configuration event, and a device
  authority relabeled as the first `devdb` policy ([record](../evidence/audit-2026-12-15/fixes/policy.md)).
- **Level:** VIRTUAL: N-01 (Secure Boot off), N-07 (a self-made MOK; the kernel loaded a module signed with it, and only
  SB-3 refuses the boot) and N-10 (a substituted MOK list) end `not_met`
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). PHYSICAL: the honest path passes on the one real PC, with
  the authorities Microsoft UEFI CA 2011, Fedora Secure Boot CA (2020-07-09) and the Universal Blue kernel key
  ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json)); hiding part or all of the
  enrolled-key list from the evidence fails SB-3 there (N-10p, N-10p2,
  [record](../evidence/physical/security-2026-12-11.md)). Needs physical: a changed boot path on a real PC (it needs a
  restart). The dbx rule (E-155) is UNIT only: no real PC and no firmware ran a revoked program for it, and the lab's 64
  distinct saved VM logs have no hit ([record](../evidence/dbx-verifier/README.md)); the list is a snapshot
  ([KI-111](known-issues.md)). K-10's levels are in [D-106](decisions.md#d-106), [D-124](decisions.md#d-124) and
  [D-125](decisions.md#d-125).
- **If broken:** an unlisted boot loader, or a kernel signed by a key that is not well-known, passes as a protected boot;
  on a PC whose dbx is stale, a program or driver that Microsoft revoked passes wherever the other rules let it stand: a
  PCR 2 driver, or a shim, MokManager or GRUB build revoked after it was allowlisted. (In the kernel's place, a program
  signed by one of Microsoft's CAs already fails K-1 through the `db` authority that shim logs after its SbatLevel; read
  in shim's source, not seen.)

## INV-12

**The measured kernel command line decides.**

- **Rule:** the kernel command line that counts is the one that GRUB measured into PCR 8 for the kernel of the boot path
  ([INV-11](#inv-11)), read with the kernel's own parsing rules and, for the words that user space applies, also with the
  rules of systemd, dracut and kmod (no stop at `--`; [D-040](decisions.md#d-040)). The debug units
  (`debug-shell.service` and the `breakpoint-*.service` units) count on every line when `systemd.wants=`,
  `rd.systemd.wants=`, `systemd.unit=`, `rd.systemd.unit=` or systemd's `--unit` names them (E-095). A parameter on it that weakens integrity or controls the
  boot (K-6's gating list) fails the verdict, whichever of these readings sees it, and the protected parameters of `data/protected-kargs.conf` are judged by
  K-2 to K-5 and IO-1 (and reported by K-9) from that line, never from the running system's `/proc/cmdline`.
- **Details:** the image ships these parameters in `/usr/lib/bootc/kargs.d/` and GRUB measures them
  ([D-019](decisions.md#d-019)). Since 0.1.9 they include `systemd.import_credentials=no` ([D-122](decisions.md#d-122)): on
  the protected entry a word that switches the import back on fails K-6; the word's absence does not yet
  ([KI-146](known-issues.md)). Without a measured line K-6 is UNKNOWN. K-6 is a reject list: a word that nobody reviewed
  passes, and reviewed words that do not count are listed with their reasons (`K6_ADVISORY`, `K6_REVIEWED`;
  [D-024](decisions.md#d-024)). A protected boot needs a clean line: printable ASCII words separated by single spaces,
  with no quote or backslash characters and no bare `--`; `bootconfig` is refused on every boot. `tgos.mode=protected`
  anywhere on the line makes the stricter rules apply. An `initcall_blacklist=` name that TGOS does not know to be
  harmless (`HARMLESS_INITCALLS`), or a word that keeps IMA from extending PCR 10, fails K-6; one that keeps
  `kernel.kexec_load_disabled` from being registered fails K-4.
- **Why:** [D-009](decisions.md#d-009), [D-024](decisions.md#d-024), [D-007](decisions.md#d-007);
  [threat model §4.3](threat-model.md#43-measured-boot-event-log),
  [R14](threat-model.md#r14--kernel-build-options-and-unreviewed-words-that-measurements-cannot-show--partial);
  [protected-gaming-mode.md §1](protected-gaming-mode.md#1-the-parameters); requirements EAC-1, EAC-6, EAC-7, EAC-8,
  TGOS-K-6.
- **Enforced in:** `src/tgos/policy/cmdline.py` `parse`, `next_arg`, `clean_line_problems`, `k6_findings`,
  `userspace_findings`, `module_option_findings`, `KernelCmdline.protected`, `KernelCmdline.userspace_tokens`,
  `KernelCmdline.kmod_tokens`, `DEBUG_UNITS`, `init_argv_debug_units`; `src/tgos/policy/checks.py` `evaluate` (K-2 to K-6), `_k6_seal_findings`,
  `_kexec_sysctl_blocked`; `src/tgos/policy/measured.py` `ima_seal_params`, `blocked_sysctls`, `HARMLESS_INITCALLS`;
  the image builds its line from `data/protected-kargs.conf` (`image/build/gen-kargs.py`).
- **Tests:** `tests/test_verdict_r4.py::test_f1_measured_weakening_or_unit_control_parameter_is_not_met`,
  `tests/test_verdict_r4.py::test_k6_review_advisory_entries_are_reported_but_not_counted`,
  `tests/test_cmdline_semantics.py::test_protected_boot_needs_a_clean_command_line`,
  `tests/test_cmdline_semantics.py::test_quote_wrapped_protected_tokens_are_not_seen`,
  `tests/test_cmdline_semantics.py::test_protected_tokens_after_dashes_are_init_arguments`,
  `tests/test_cmdline_semantics.py::test_k4_requires_the_exact_kexec_sysctl`,
  `tests/test_bootpath_anchor.py::test_protected_line_that_disables_or_weakens_ima_is_rejected`,
  `tests/test_bootpath_r4b.py::test_dvr02_every_measured_sysctl_has_its_registering_initcall`,
  `tests/test_audit_cmdline.py` (187 tests: the attacks on the genuine Fedora 45 boot, `test_rc1_*` to `test_rc4_*`, the debug-unit tests, the controls and the ports; 0.1.8); the word tables are kept
  in step by `tests/test_param_effects.py` and `tests/test_round4c.py`. `tests/test_import_credentials.py` covers the
  credential-import word (since 0.1.9).
- **Level:** VIRTUAL: N-03b, N-03c, N-03d, N-05 and N-06 end `not_met`; N-04 (`lockdown=none` after
  `lockdown=integrity`) shows the kernel's own rule, the level only rises, so K-3 passes and K-6 warns
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)); `systemd.mask=tgos-protected-hardening.service` added to
  the line gives `not_met` naming K-6, locally and remotely ([log](../evidence/M5/0.1.7/runtime-checks.txt), step c1);
  every kernel word booted once on TGOS's real protected line (E-058,
  [record](../evidence/fixes/sweep-real-line/README.md)). PHYSICAL: the honest protected line passes on the real PC
  ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json)). Needs physical: a changed line
  on a real PC (it needs a restart). The readings of systemd 262, dracut 111 and kmod 34 are ports, checked against their
  sources by the independent review (two were wrong and are fixed, RC-1 and RC-2, E-095): UNIT for the code, THEORETICAL
  for whether those programs read the line so (a lab VM would show it, see [KI-60](known-issues.md)). `emergency`,
  `rescue`, `single` and `systemd.unit=emergency.target` still count only on the protected entry
  ([D-040](decisions.md#d-040)).
- **If broken:** `init=/bin/sh`, a kernel debugger or a masked hardening unit on the protected entry passes the verdict
  again, as the round-3 review showed before [D-009](decisions.md#d-009).

## INV-13

**Protected Gaming Mode's runtime enforcement is in force, or PM-2 fails.**

- **Rule:** on a measured Protected Gaming Mode boot, PM-2 passes locally only if both enforcement units ran in this boot
  and reported `ok`, the hardening result reports the IOMMU domain-type lock active, `CAP_SYS_RAWIO` is gone from the
  bounding sets of PID 1 and of the kernel's usermode helper, no live process still holds the capability (after the drop
  only processes started before it can), neither unit is masked or failed, and every measured `sysctl.*` value is still
  in force. A fact that was not collected fails. On every other boot PM-2 is n/a; remotely see [INV-04](#inv-04).
- **Details:** `tgos-protected-hardening.service` runs before `sysinit.target`, and only if the running command line
  carries `tgos.mode=protected`. It removes the capability with a systemd drop-in in `/run` and `daemon-reexec`, which
  locks every IOMMU group's domain type, checks that a new process cannot change one, and records the boot id and every
  earlier process that still holds the capability (pid, start time, name). `tgos-protected-sysctl.service` puts the
  measured sysctl values back after `systemd-sysctl` and records them. `tgos-disk-health.service` (D-056) runs just
  before the drop with `CAP_SYS_RAWIO` as its only capability, `/sys` read-only (so it cannot change an IOMMU group's
  type) and only its own directory writable (not `/run/tgos`). Its program has ended before the drop: the hardening
  unit is ordered after it, and the program bounds itself to about 12.5 s. A `smartctl` it left behind, stuck on a disk
  that does not answer, is recorded as a holder and fails PM-2 like any other. Since D-129 (in 0.1.9) the initramfs reads the
  disks just before its own lock (`tgos-initrd-smart.service`, the same sandbox), and `tgos-disk-health` in the real root,
  without the capability, only judges the answers. A task whose user namespace cannot be read
  counts as a holder (fail closed); since 0.1.9 not one that has ended during the scan (ENOENT or ESRCH and no `/proc`
  entry anymore, audit L-3, [KI-103](known-issues.md)). Since [D-129](decisions.md#d-129) (since 0.1.9), TGOS's initramfs makes the same
  drop first, before udev and the boot splash, and the real root's unit finds the capability gone.
- **Why:** [D-009](decisions.md#d-009), [D-015](decisions.md#d-015) (the lock drops `CAP_SYS_RAWIO`);
  [R2](threat-model.md#r2--runtime-iommu-downgrade-on-an-unbound-device--partial-closed-for-a-running-protected-boot-not-attestable),
  [R10](threat-model.md#r10--the-deployment-is-not-pinned-and-userspace-and-etc-are-not-measured--open);
  [protected-gaming-mode.md §2](protected-gaming-mode.md#2-what-is-restricted-in-protected-mode); requirements TGOS-PM-2,
  TGOS-IO-3.
- **Enforced in:** `src/tgos/policy/checks.py` `protected_enforcement_check`, `pm2_findings`, `sysctl_drift`,
  `_holder_key`, `_result_file_problems`; `src/tgos/status/collectors.py` `collect_protected_enforcement`,
  `rawio_holders`; `image/files/usr/libexec/tgos/tgos-protected-hardening` and `tgos-protected-sysctl`, with their
  units in `image/files/usr/lib/systemd/system/`; since 0.1.9, the initramfs's `tgos-rawio-lock.sh` (with its unit) and
  `tgos-measure-deployment.sh` in `image/files/usr/lib/dracut/modules.d/99tgos-pin/`.
- **Tests:** `tests/test_verdict_r4.py::test_pm2_local_honest_protected_boot_passes`,
  `tests/test_verdict_r4.py::test_pm2_local_fails_when_enforcement_is_not_in_force`,
  `tests/test_verdict_r4.py::test_pm2_local_measured_sysctl_drift_fails_and_names_key_measured_and_running`,
  `tests/test_verdict_r4.py::test_pm2_l4_holder_that_has_exited_does_not_fail_one_still_running_does`,
  `tests/test_verdict_r4.py::test_pm2_l4_a_reused_pid_is_not_taken_for_the_recorded_holder`,
  `tests/test_verdict_r4.py::test_pm2_local_facts_not_collected_fail_closed`,
  `tests/test_verdict_r4.py::test_pm2_is_not_applicable_off_tgos_protected_boots`,
  `tests/test_verdict_r4.py::test_img1_part_b_local_status_sees_the_unmeasured_mask`,
  `tests/test_verdict_r4b.py::test_p_mut_v29_pm2_requires_the_iommu_type_lock_to_be_reported_active`,
  `tests/test_image_runtime.py::test_hardening_result_records_boot_id_and_rawio_holders`,
  `tests/test_image_runtime.py::test_sysctl_rerun_restores_and_is_idempotent`,
  `tests/test_disk_health.py::test_the_check_runs_before_the_lock_ends_before_it_and_may_touch_only_disks_and_its_own_directory`,
  `tests/test_disk_health.py::test_the_lock_is_not_ordered_before_the_check`,
  `tests/test_audit2_local.py::test_l3_*`. The real root's drop, in its shell script: `tests/test_protected_hardening_says_no.py`
  (E-733, with stand-ins for `systemctl`, `sysctl`, `/proc`, `/run` and `/sys`). `tests/test_protected_sysctl_says_no.py`,
  `tests/test_pm2_a_value_nobody_reports.py`. The initramfs's (since 0.1.9): `tests/test_pin_initrd_scripts.py::test_the_lock_drops_cap_sys_rawio_from_pid_1`,
  `::test_the_lock_runs_first_and_waits_for_nothing`,
  `::test_the_deployment_counts_as_pinned_only_without_cap_sys_rawio`.
- **Level:** PHYSICAL: on the real PC the hardening result was `ok` with the lock active, and a new process's write of an
  IOMMU group type was refused with "Permission denied"
  ([result](../evidence/physical/first-start-2026-12-10/protected-hardening.json),
  [self-test](../evidence/physical/first-start-2026-12-10/protected-selftest.txt)); the sysctl unit set
  `kernel.yama.ptrace_scope` back from 0 to the measured 1
  ([result](../evidence/physical/first-start-2026-12-10/protected-sysctl.json)); root lowering `kernel.dmesg_restrict`
  gave `not_met` until the unit restored it (SYSCTL, [record](../evidence/physical/security-2026-12-11.md), E-067). The
  boot splash keeps the capability until it ends, so the check during the start failed PM-2 (E-064, and again in the
  start of 2026-12-14: [record](../evidence/physical/start-2026-12-14.txt); [known issues](known-issues.md)). VIRTUAL:
  N-08a (every forbidden action refused, kexec included), N-11 (the runtime IOMMU downgrade refused)
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)); a masked unit gives `not_met`
  ([log](../evidence/M5/0.1.7/runtime-checks.txt), step a1, E-057). Needs physical: N-08a, which on the development PC may
  run only right before a restart ([D-016](decisions.md#d-016)). Cannot be proven remotely: the drop is not measured.
  Since D-129, K-11's pass shows it (UNIT), and K-11 is not counted yet.
- **If broken:** root, or a process from before the drop, switches an IOMMU group to an identity domain or lowers a sysctl
  while the verdict says `met`.

## INV-14

**Leaving Protected Gaming Mode needs a restart.**

- **Rule:** nothing in TGOS switches a running protected boot to General mode or lifts a protection without a restart.
  General mode is a separate boot entry that `tgos mode general` selects once, for the next start only; kexec is off on
  protected boots; General mode is refused while the default deployment is not TGOS.
  From 0.9 on TGOS selects it by itself in two cases, also for one start: in the initramfs of a protected start that could not be measured, which then restarts, and in a General boot whose security chip gives no answer ([D-460](decisions.md#d-460)).
- **Details:** a General boot measures `tgos.mode=general` into PCR 8, so it cannot pass for a protected one. A kexec from
  General into the protected command line still measures General. A protection that root lowers at runtime, such as a
  sysctl, makes PM-2 fail instead ([INV-13](#inv-13)). If the restart is refused, a General selection is undone.
- **Why:** [D-003](decisions.md#d-003), [D-021](decisions.md#d-021) (General entries, chosen for one boot);
  [protected-gaming-mode.md §4](protected-gaming-mode.md#4-switching-modes);
  [SECURITY.md](../SECURITY.md) (switching a protection off without a restart is a weakness to report); requirements
  EAC-7, TGOS-PM-1.
- **Enforced in:** `src/tgos/mode.py` `select`, `boot_sync`, `after_check`; `image/files/usr/libexec/tgos/tgos-mode`;
  the initramfs's `tgos-cannot-measure`, which runs only after a unit that measures has failed;
  `sysctl.kernel.kexec_load_disabled=1` in `data/protected-kargs.conf`, judged by K-4.
- **Tests:** `tests/test_mode.py::test_select_general_sets_one_shot_and_creates_entries`,
  `tests/test_mode.py::test_boot_sync_clears_consumed_one_shot`,
  `tests/test_mode.py::test_select_protected_clears_pending_selection`,
  `tests/test_mode.py::test_general_refused_when_the_default_deployment_is_not_tgos`,
  `tests/test_honest_machines.py::test_a_refused_restart_changes_nothing`,
  `tests/test_mode_switch_that_was_not_written.py` (E-733), `tests/test_cannot_measure.py`.
- **Level:** VIRTUAL: the General boot, chosen once with `tgos mode general`
  ([selection](../evidence/M6/tgos-dev-0.1.7/phases/general/precondition.txt)), ends `not_met` (N-05); the kexec
  transition is caught (N-06); `kexec_load` and `kexec_file_load` are refused on the protected boot (N-08a)
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). Needs physical: no mode switch has been tried on the real
  PC; the tests that need a restart are written but not yet rehearsed (`HANDOFF-restart-tests.md`, E-070).
- **If broken:** a player starts a game in Protected Gaming Mode and then weakens the running system without the verdict
  noticing.

## INV-15

**IO-1 needs a translating IOMMU.**

- **Rule:** IO-1 passes only if the measured line asks for DMA remapping with translation, using only the allowlisted
  IOMMU spellings, the firmware measured no "DMA Protection Disabled" event into PCR 7, and the IOMMU groups translate
  (read locally; remotely the attester's report can only add a failure). Where the published initrd measured the IOMMUs
  and their groups into PCR 11, that state decides too, whatever is reported ([D-219](decisions.md#d-219), E-476, for the
  version after 0.1.10). On protected boots no IOMMU group can be
  switched to an identity domain after the start ([INV-13](#inv-13)).
- **Details:** remotely, the handheld exemption comes only from the verifier's own policy (`EvalContext.treat_as_handheld`,
  a library option without a `tgos verifier` switch), never from the chassis type that the attester reports. An AMD
  APU's integrated GPU that the AMD IOMMU driver itself puts in an identity domain removes only the runtime reason
  (reviews policy-8 and DV-R08); the measured reasons stay, so it never turns a measured failure into a pass.
- **Why:** requirements EAC-5, TGOS-IO-2, TGOS-IO-3, TGOS-HH-1;
  [R2](threat-model.md#r2--runtime-iommu-downgrade-on-an-unbound-device--partial-closed-for-a-running-protected-boot-not-attestable),
  [R3](threat-model.md#r3--dma--pcie-hardware-cheat-on-internal-slots--partial--out-of-scope-fixable-in-part),
  [R12](threat-model.md#r12--handheld-iommu-exemption--by-design-fails-closed); [D-006](decisions.md#d-006) (handhelds).
- **Enforced in:** `src/tgos/policy/checks.py` `evaluate` (IO-1), `RuntimeState.amd_apu_igpu_identity_groups`,
  `RuntimeState.igpu_exemption_applies`; `src/tgos/policy/cmdline.py` `iommu_allowlist_violations`,
  `passthrough_disabled`, `iommu_prevented`, `iommu_weakening`.
- **Tests:** `tests/test_policy_honesty.py::test_firmware_dma_protection_disabled_event_fails_io1`,
  `tests/test_policy_honesty.py::test_relabelling_the_dma_event_does_not_hide_it`,
  `tests/test_cmdline_semantics.py::test_iommu_spellings_fail_io1_on_a_protected_boot`,
  `tests/test_cmdline_semantics.py::test_iommu_passthrough_must_be_disabled_explicitly`,
  `tests/test_cmdline_semantics.py::test_igpu_exemption_never_turns_a_measured_failure_into_a_pass`,
  `tests/test_policy.py::test_handheld_iommu_not_applicable`,
  `tests/test_verdict_r4b.py::test_dv_r02_io1_fails_when_the_line_keeps_the_iommu_from_starting`.
- **Level:** VIRTUAL, with an emulated Intel VT-d: N-03a to N-03d, N-09i, N-09j, N-11
  ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)). PHYSICAL: IO-1 passes with the one real Intel VT-d
  ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json), E-064). Needs physical: an AMD
  IOMMU, and a DMA attack from a real device (X-01, not executable in the lab).
- **If broken:** a DMA device reads or writes game memory while the verdict says `met`.

## INV-16

**Updates are accepted only with TGOS's signature.**

- **Rule:** an installed TGOS accepts an image under the project's namespace (`namespace` in
  `data/update-source.json`) only with a sigstore signature made for that repository by one of its two update keys, and
  puts this rule back at every start, before `uupd` and `uupd-manual` run. Since 0.1.9 (the second audit's fix) it
  also puts back the two key files that the rule names, and rpm-ostree asks for an administrator's password before a
  program of the desktop user rolls the PC back, drops a loaded update, or stops, locks or blocks root's update (UNIT; not
  closed: uupd's own checks of load, memory and network, which any program can make fail at the update's time).
- **Details:** the build adds the rule (`sigstoreSigned`, two different P-256 keys, `matchRepository`) to the base's
  `policy.json`, whose default must be `reject`, and stops if a rule for the namespace exists already.
  `tgos-update-rule.service` restores the rule and removes narrower rules that would win. Since 0.1.9 it reads a `policy.json` with
  a byte that is not UTF-8 as containers/image does, with U+FFFD in its place, instead of stopping (KI-100), and it
  replaces a key file in `/etc/pki/containers` that differs from the image's copy in `/usr/etc`, is missing or is a link,
  because an update keeps a changed `/etc` file and a new key would never arrive (KI-101, D-072). It opens these files
  without blocking and reads them only if they are regular files of a sane size; anything else is replaced, the rule is
  repaired before the keys are looked at, and the unit has a start timeout (the review of E-152, RU-2).
  In version 0.9 a `policy.json` that is no JSON, has the wrong shape or no default, or that `skopeo` itself calls invalid, is replaced by the image's copy with TGOS's rule, as a missing one already was ([D-388](decisions.md#d-388)): the damaged
  file accepted nothing, nothing of it is taken over, and if `skopeo` doesn't take the image's copy with the rule either, or that cannot be read, the damaged file stays (with TGOS's rule and root's rights, if it is JSON) and the program ends with an error. A link, a second name, another owner or a mode that group or others may write at `policy.json` or at a key makes it write the file again as root's own 0644 file (RU2-1). Since 0.1.9 the image also makes uupd's lock file `/run/uupd.lock` root-only (`tmpfiles.d`, RU2-2, **[UNTESTED]** on a running system). TGOS's polkit rule
  `49-tgos-rpm-ostree.rules` (since 0.1.9), read before the base's, gives rpm-ostree's actions that change what the next start runs
  (rollback, cleanup, cancel, package changes, deploy, rebase, boot configuration), and those that can keep root's update
  from it (`upgrade`, whose `--lock-finalization` stages a version that never applies, and the downloads of
  `repo-refresh`, which keep the daemon busy), back rpm-ostree's own default, an administrator's password; the base
  answered yes for rollback, cleanup, cancel, package changes, upgrade and downloads (KI-96, D-071). Drop-ins make `uupd`,
  `uupd-manual`, `rpm-ostreed` and `bootc-fetch-apply-updates` read `/etc/containers/policy.json`, not a file in root's
  home. On GitHub only the two signing steps get the private key: tested versions are signed only from a tag and only
  with the digest in `release/tested-images.json`, developer builds only under names that end in `-dev`, and `stable`
  moves only after each image was checked as a PC would check it. No private key is in the repository. From the version after
  0.1.10, once it ships new keys ([D-360](decisions.md#d-360)): the developer builds have a third key, which the rule names for `tgos-dev` and
  `tgos-nvidia-dev` only; **no key that a PC with that version accepts for a tested version is on GitHub**, and the job `sign` publishes the signatures
  that the maintainer made ([guide](update-keys.md)). The first main key stays on GitHub and signs along for PCs with 0.1.6 to 0.1.10, which accept only the first two; **no program and no workflow of the project deletes or replaces
  that secret** ([D-363](decisions.md#d-363)); until a tested version with new keys is out, `latest` of the developer builds moves only to a build that a PC with 0.1.10 accepts; `stable` moves past the PCs of an earlier version only when the file with the signatures names them, or on the way back from a bad version; a new public key enters the source only with a proof by its private half.
- **Why:** [D-012](decisions.md#d-012), [D-360](decisions.md#d-360), [D-363](decisions.md#d-363); [threat model §4.6](threat-model.md#46-signing-anchors--supply-chain-a5),
  [R8](threat-model.md#r8--compromised-signing-key--open-by-nature); requirements TGOS-UPD-1, TGOS-KEY-1; the signing keys
  are the maintainer's ([CONTRIBUTING.md](../CONTRIBUTING.md)).
- **Enforced in:** `image/build/update-source.py`; `image/files/usr/libexec/tgos/tgos-update-rule` and
  `tgos-update-rule.service`; the drop-ins `10-tgos-policy.conf` in `image/files/usr/lib/systemd/system/`;
  `image/files/usr/share/polkit-1/rules.d/49-tgos-rpm-ostree.rules` and `image/build/polkit-check.py` (since 0.1.9);
  `.github/workflows/image.yml`; `.github/scripts/sign.sh`, `sign-in-container.sh`, `dev-in-container.sh`,
  `stable-in-container.sh`, `attach.py`, `registry.sh`; `tools/update-keys.py`, `tools/new-update-keys.py`.
- **Tests:** `tests/test_update_keys.py` (the keys of the version after 0.1.10); `tests/test_update_source.py::test_every_image_of_the_namespace_needs_the_projects_signature_and_nothing_else_changes`,
  `tests/test_update_source.py::test_a_base_with_other_rules_stops_the_build`,
  `tests/test_update_source.py::test_both_public_keys_are_there_and_no_private_one`,
  `tests/test_update_source.py::test_a_changed_file_gets_the_rule_of_this_version_back`,
  `tests/test_update_source.py::test_a_rule_that_would_win_is_named_in_the_journal`,
  `tests/test_update_source.py::test_a_damaged_file_is_replaced_by_the_images_and_is_never_less_strict`,
  `tests/test_update_source.py::test_a_damaged_file_stays_when_the_images_copy_cannot_be_read_either`,
  `tests/test_update_source.py::test_where_nothing_can_take_the_damaged_files_place_the_program_ends_with_an_error`,
  `tests/test_update_source.py::test_the_service_runs_at_every_start_before_the_updater`,
  `tests/test_update_source.py::test_the_updater_follows_the_systems_rule_and_not_one_in_roots_home`,
  `tests/test_update_source.py::test_the_signing_step_signs_the_tested_digest_and_moves_nothing`,
  `tests/test_update_source.py::test_the_signing_step_fails_if_anything_is_wrong`,
  `tests/test_update_source.py::test_stable_does_not_move_if_a_pc_could_not_take_the_version`,
  `tests/test_update_source.py::test_developer_builds_come_only_from_the_dev_branch_and_tested_versions_only_from_a_tag`,
  `tests/test_update_source.py::test_the_developer_step_signs_only_names_that_end_in_dev`,
  `tests/test_update_source.py::test_every_variable_reaches_the_container_and_no_secret_is_on_a_command_line`,
  `tests/test_update_source.py::test_the_workflow_gives_away_as_little_as_possible`,
  `tests/test_release_judge.py::test_negative_step_that_accepted_the_images_fails`;
  since 0.1.9: `tests/test_audit2_updates.py` (U-1: `test_u1_a_desktop_process_cannot_change_the_next_start_without_an_administrators_password`,
  `test_u1_every_action_that_changes_the_next_start_gets_rpm_ostrees_own_defaults_back`,
  `test_u1_the_build_stops_if_a_rule_could_decide_before_tgos`; U-2:
  `test_u2_a_policy_that_containers_image_reads_gets_tgos_rule_back_even_with_a_non_utf8_byte`; U-3:
  `test_u3_tgos_update_rule_says_signed_while_the_trusted_key_is_somebody_elses`,
  `test_u3_a_missing_or_linked_key_is_put_back`) and `tests/test_audit2_updates_review.py` (RU-1:
  `test_rr1_a_desktop_program_cannot_keep_the_next_update_from_the_next_start_without_a_password`; RU-2:
  `test_rr2_a_fifo_at_a_key_path_does_not_hang_the_unit`, `test_ru2_a_fifo_at_the_policy_does_not_hang_and_the_rule_comes_back`,
  `test_ru2_whatever_the_key_check_raises_the_rule_is_put_back_first`).
- **Level:** PHYSICAL, accepting only: the one real PC follows `stable` under the rule; the updater app accepted the
  signed image and found the version that runs (E-064), and the daily update, started by its timer, asked for `stable`
  under the same rule and found no newer version (E-069,
  [log](../evidence/physical/first-start-2026-12-10/update-by-timer.txt)). VIRTUAL: unsigned and foreign-signed images
  refused ([6 facts](../evidence/M5/0.1.7/judged-negative.txt)); real updates from GitHub's registry with its real
  signature and keys ([E-056](../evidence/M5/0.1.6/github-update.txt), [E-059](../evidence/M5/0.1.7/github-update.txt));
  the signing scripts with the real skopeo against a test registry ([log](../evidence/M4/0.1.7/github-scripts.txt)).
  Needs physical: a refusal, and any change of version, on a real PC. The key restore, the UTF-8 reading and the polkit
  rule since 0.1.9 are UNIT only: no polkitd, VM or PC has run them (node stood in for polkitd's duktape). Up to 0.1.10 an older signed version is
  accepted ([D-028](decisions.md#d-028)); the version after it removes one that an update brings ([D-304](decisions.md#d-304)). Open: newer versions can be withheld, and whoever holds both the account and a key is not stopped
  ([R8](threat-model.md#r8--compromised-signing-key--open-by-nature)).
- **If broken:** whoever can write to the package, or forge the TLS connection to the registry, installs their own
  system on every TGOS PC that updates.

## INV-17

**TGOS adds no key to the boot chain and changes nothing in it but its own initramfs.**

- **Rule:** the TGOS build changes nothing below the boot payload paths (`/usr/lib/modules`, `/usr/lib/efi`,
  `/usr/lib/bootupd`, `/usr/lib/ostree-boot`, `/boot`) except the kernel's `initramfs.img`, so shim, GRUB, the kernel and
  its modules stay the base's, signed by Microsoft, Fedora and Universal Blue. Since [D-115](decisions.md#d-115) (in 0.1.9) the
  initramfs is TGOS's own: the base's dracut procedure with the base's packages plus the dracut module `tgos-pin`
  (`image/build/build-initramfs.sh`) and, with the look in the image, the module `tgos-look` ([D-525](decisions.md#d-525)): the pictures of the start, the font of
  their words, and what brings the question for a disk's password back as text when Plymouth crashes (a drop-in, two units, a program of six lines). It decides nothing about the start, and it takes nothing of the base's out. No signature covers an initramfs in the base either; GRUB measures it into PCR 9, and
  K-10 accepts only the digests that the list of a release names (`data/reference/boot-files.json`, added before the
  release run builds, [build-and-test.md](build-and-test.md#publishing-a-version)). Where the list does not hold a build's
  initramfs, `image/build/build.sh` adds it to the image's own copy as `image build VERSION`, only for a kernel that the
  repository names for that edition with its version, file and Authenticode digest: in the list, or, while no version of TGOS has had that kernel,
  in `data/reference/base-kernels.json`, which the build and two tools read and no judge does ([D-572](decisions.md#d-572)). A kernel that the list
  withdraws gets none. That is no release name. TGOS puts no key of its own into `db` or the MOK list: the interactive
  installer only queues Universal Blue's kernel key (`/etc/pki/akmods/certs/akmods-ublue.der`) as a MOK. TGOS's
  update keys only check container images ([INV-16](#inv-16)).
  One exception since [D-230](decisions.md#d-230): when the base's own record of its boot loader is wrong, the build has bootupd
  write the two files `/usr/lib/bootupd/updates/EFI.json` and `BIOS.json` again. They hold version numbers and a date, no program
  and no key, and nothing measures them. Without that a PC never takes the base's newer GRUB.
  At run time the kernel may write into the firmware too, since [D-250](decisions.md#d-250): only when it crashes after a passed health check, only its own
  variables with the end of its log (`dump-type0-...`), and the next start deletes them. They are no part of the boot chain, and nothing reads them to start the PC.
- **Why:** [D-002](decisions.md#d-002); [DEVELOPMENT.md section 0](../DEVELOPMENT.md#0-ground-rules-from-the-project-brief)
  (prefer existing distribution signing keys); requirements EAC-1, EAC-3, TGOS-KEY-1.
- **Enforced in:** `image/build/build.sh` (`boot_path_digest` before and after: every file, folder and link with its mode and
  owner, but `initramfs.img` and bootupd's two records; `records_digest` for those two, from D-230's step to the end; the
  build stops if one of them differs); `lab/release_judge.py` `judge_build` (the whole image diff, with no change below those paths but the
  one kernel's `initramfs.img`, and only when the image's file has the digest the build recorded, `tgos_initramfs`; and
  bootupd's two records, only with the check's line that they are right and the versions of the image's own shim and GRUB,
  `right_records`); `image/build/bootupd-record.py` (stops the build when bootupd's command changed anything else below those paths);
  `image/installer/interactive.ks` (the MOK request).
- **Tests:** `tests/test_release_judge.py::test_build_evidence` and the D-115 cases after it. `tests/test_own_initramfs.py`
  (the `image build` entry). `tests/test_boot_files.py` (D-572: the two steps of `build.sh` themselves on a kernel that is listed, named beside the list or in neither file,
  which stops, and on a faulty file; who reads `base-kernels.json`, and what it may hold). `tests/test_bootupd_record.py` (D-230, and `build.sh`'s two digests on a made-up tree). No test checks that no TGOS key is enrolled.
- **Level:** UNIT for the judge's rule. The lab's 0.1.7 image build logged equal digests
  ([build log](../evidence/M4/0.1.7/desktop/image-build.txt)) and the judge passed it
  ([judged](../evidence/M4/0.1.7/desktop/judged.txt)). PHYSICAL: on the real PC the measured boot authorities are
  Microsoft's, Fedora's and Universal Blue's, no TGOS key
  ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json)). Not built: the base image's own
  signature is not verified (TGOS-KEY-1).
- **If broken:** protected boots would rest on a TGOS key, which Epic would have to list first (TGOS-KEY-1), and whoever
  stole that key could sign boot code.

## INV-18

**The dashboard gives an ordinary user no new power.**

- **Rule:** without a password, the active local user may only start `tgos-status.service` and `tgos-attest.service`,
  which take no parameters, and only through `pkexec /usr/libexec/tgos/tgos-dashboard-trigger status|attest` (polkit action
  `org.tgos.dashboard.trigger`: `yes` for the active local session, `no` for everybody else). The trigger accepts exactly
  one of the two words and runs `/usr/bin/systemctl --no-ask-password start --job-mode=fail` for the unit itself, so it never reverses a job
  that is already queued and never opens systemd's tty password agent as root for the caller's terminal (RD-3). No polkit rule of TGOS
  answers for systemd's `manage-units`: systemd gives polkit no job mode, so such a rule would also allow
  `--job-mode=flush` (KI-95, [D-073](decisions.md#d-073)). Everything else that needs root asks for an administrator's
  password through pkexec: `tgos` itself (`auth_admin`, not kept; the dialog shows the whole command line, KI-99), the
  mode helper `/usr/libexec/tgos/tgos-mode` (the same; kept for five minutes up to 0.1.10, KI-415), which accepts only `status`,
  `protected` or `general` with `--reboot` and `--json`, and, since E-310, `/usr/libexec/tgos/tgos-failed-updates back-now DIGEST ENTRY [ENTRY]` (`auth_admin`,
  not kept, polkit action `org.tgos.updates.back` for that first word only; the program goes back only if its own plan names these
  two versions, the same entry of the boot menu (`CHECKSUM.SERIAL`) and the same loaded copy to drop, if there is one, [D-155](decisions.md#d-155), [D-376](decisions.md#d-376)). Its page reads what `tgos-failed-updates status --json` says as the user, and restarts
  with the user's own `systemctl reboot`.
- **Details:** this rule holds since 0.1.9. Up to 0.1.8 a TGOS polkit rule answered `manage-units` for the two units
  (KI-95), forged test files were not marked untrusted (KI-98, KI-106) and the window found its programs through `PATH`
  (KI-99, [known issues](known-issues.md)). The attestation unit takes its verifier address and key from the root-owned
  `/etc/tgos/attestation.conf`. The status unit runs as root without network (`PrivateNetwork=yes`, only `AF_UNIX`), on
  a read-only system but for `/run/tgos` (`ProtectSystem=strict` and, since the version after 0.1.10, `ReadOnlyPaths=/run`: without it
  `/run` was open, E-728), and of the devices it may open only `/dev/tpmrm0` besides the standard
  pseudo-devices (`DevicePolicy=closed`). The dashboard uses `/run/tgos/status.json` only if root owns it and nobody
  else can write it, and reads `TGOS_RUN_DIR` only with `--testing-env-run-dir`, then marked untrusted. A result or
  verifier key named with `--attestation-file` or `--attestation-conf`, and the result inside a status file chosen with
  `--status-file` or `--testing-env-run-dir`, is shown as untrusted test data, never used, and Run attestation and the
  mode switches are off (KI-98, RD-1, [D-074](decisions.md#d-074)). `--now` is accepted only with those two options
  (RD-2), and a game list chosen with `--games` or `$TGOS_GAMES_FILE` is marked untrusted (KI-106). The `yes` of the
  trigger holds for the session that polkit finds for the caller. A locked session is still active for polkit, until another one
  comes to the front, so its programs get `yes` too. A login over SSH gets `no`, but a process outside any session
  (`systemd-run --user`, also when it is started over SSH) is mapped to the user's display session, so a user who is also active at
  the seat gets `yes` there (N-1, as the old rule did; seen with polkit 124, E-727). They gain no more than the active session has. The window runs pkexec, the
  trigger, the mode helper and `tgos` by absolute paths, never through PATH (KI-99). `tgos status` refuses to run
  without root (exit code 4), and so does the helper (unless given its hidden test option `--allow-unprivileged`),
  instead of reporting unreadable facts as failures.
- **Why:** [SECURITY.md](../SECURITY.md) (root's rights through something that TGOS adds);
  [threat model §4.4](threat-model.md#44-attestation-agent-attester-root-and-local-status).
- **Enforced in:** `packaging/dashboard/tgos-dashboard-trigger` `command`, `packaging/dashboard/org.tgos.dashboard.policy`,
  `packaging/dashboard/tgos-status.service`, `packaging/dashboard/tgos-attest.service`;
  `image/files/usr/share/polkit-1/actions/org.tgos.mode.policy`; `image/files/usr/libexec/tgos/tgos-mode` `main`;
  `image/files/usr/share/polkit-1/actions/org.tgos.updates.policy`; `image/files/usr/libexec/tgos/tgos-failed-updates` `back_now`;
  `src/tgos/dashboard/updates.py` `back_command`;
  `src/tgos/dashboard/helper.py` `_require_root`; `src/tgos/dashboard/sources.py` `read_root_json`, `gather`,
  `tgos_command`; `src/tgos/dashboard/actions.py` (`PKEXEC`, `TRIGGER`); `src/tgos/dashboard/model.py`
  `build_attestation`, `build_actions`; `src/tgos/cli.py` `cmd_status`.
- **Tests:** `tests/test_dashboard_packaging.py::test_polkit_actions`, `tests/test_audit2_dashboard.py` (every shipped
  polkit rule evaluated for `manage-units`, the trigger's grammar and action, the untrusted attestation options, the
  absolute paths; E-153), `tests/test_dashboard_packaging.py::test_units`,
  `tests/test_dashboard_helper.py::test_helper_refuses_unprivileged_runs`,
  `tests/test_review_regressions.py::test_agent6_status_refuses_to_guess_without_root`,
  `tests/test_round4_protocol.py::test_the_status_snapshot_is_used_only_when_root_owned_and_not_writable_by_others`
  (runs only as root), `tests/test_dashboard_updates.py` (the action and the command of the way back),
  `tests/test_dashboard_window.py`, `tests/test_round4_protocol.py::test_tgos_run_dir_is_ignored_without_the_testing_flag`,
  `tests/test_round4_protocol.py::test_the_testing_flag_shows_tgos_run_dir_as_untrusted`. The defaults of every action of
  TGOS: `tests/test_polkit_check.py::test_who_gets_what_from_tgoss_own_actions`, `tests/test_together_people.py` (E-720), and in the build `image/build/polkit-check.py`. What the two units can write: `tests/test_image_runtime.py::test_a_unit_with_a_closed_file_system_closes_run_too`
  (the text), and by hand the [record](../evidence/fixes/status-over-time/README.md) of E-727 and E-728. The grammar of `tgos-mode`: `tests/test_mode_helper_grammar.py` (E-733).
- **Level:** UNIT. The files of 0.1.7 are in its image
  ([diff](../evidence/M4/0.1.7/desktop/image-diff-vs-bazzite.txt)), and on the real PC the boot snapshot ran as this
  unit ([record](../evidence/physical/start-2026-12-14.txt)). The trigger (since 0.1.9) has run with no polkitd,
  pkexec or systemd PID 1 ([record](../evidence/audit-2026-12-15/second-audit/fixes/dashboard.md)). Nobody has tried as an
  ordinary user to start another unit or to pass other arguments.
- **If broken:** a local program gets root's rights through TGOS, or makes the dashboard show a forged state.

## INV-19

**The TPM's identity leaves the PC only on request.**

- **Rule:** `tgos status` uses no network. The EK and the event log leave the PC only in an explicit `tgos attest` (or a
  start of `tgos-attest.service`), over `https://` or to a loopback socket that root owns unless plain `http://` is
  allowed ([INV-10](#inv-10); since 0.1.9, [D-070](decisions.md#d-070): up to 0.1.8 any local user listening on the loopback
  port got them). Since 0.1.9, `ONLINE_EK_CERT` asks the TPM maker's service only while it is unset or a clear yes (audit L-5). A file that cannot be read, or that has any problem (a line that is not `KEY=VALUE`, an unknown or misspelled key) without a clear `ONLINE_EK_CERT=yes`, switches it off too (review RL-2); `tgos attest` prints each problem to stderr.
  Since version 0.9 ([D-468](decisions.md#d-468)) the agent keeps what the service gave in `/var/lib/tgos/aks/ek-certificate.der` (mode 0600), for this TPM's
  EK only, and asks again after 30 days, or after a verifier refused it and then at most once an hour, no longer at each proof.
  While the service has none for this TPM it is asked at each proof, in `tgos session` at most every ten minutes.
  A signed result names the TPM by a pseudonym, an HMAC of the EK's public key with a secret of that verifier,
  never by the EK. Since 0.1.8 (version 2, [D-041](decisions.md#d-041)) the HMAC input is a label and the DER
  SubjectPublicKeyInfo of the key, so one TPM has one pseudonym whatever the encoding of its request, and every pseudonym
  changed value once. Since E-246 (in 0.1.9, [D-123](decisions.md#d-123)) the verifier takes only the RSA 2048 EK of the TCG template
  L-1, so a TPM with several certified EKs still has one pseudonym where the quote's qualifiedSigner is checked (the
  default of `tgos verifier`; E-251, `subject.ek_pseudonym_bound`). The verifier creates its state directory with mode 0700 and its two secret keys (signing and
  pseudonym) with mode 0600; about an existing signing key that others can read it only warns. Evidence is redacted
  before it is published in this repository; personal data that reached the public history earlier stays there until
  we decide to rewrite it ([D-032](decisions.md#d-032)).
  Since 0.1.9 ([D-181](decisions.md#d-181), E-379) the agent sends the firmware log without the data of the events that name
  the PC: GPT, boot entries, handoff tables and the other types of `tcg.PRIVATE_TYPES` in every PCR, and every type in
  PCR 1, 3, 5 and 6 whose data the parser does not bind to its digest. An image's device path keeps only the parts the
  checks show. Every event and digest stays, so the log replays the same. A log the parser refuses is not sent at all.
  A signed result shows GRUB's and the kernel's file-system identifiers (UUIDs, `PARTUUID=`, `systemd.machine_id=`, a
  `search --fs-uuid` volume) as `<uuid>`.
  Since 0.1.9 ([D-182](decisions.md#d-182), E-380) the agent keeps one AK per verifier, in `/var/lib/tgos/aks/` (mode 0700,
  each directory named by a digest of the verifier's URL), so two verifiers' results name two AKs.
- **Known gaps (TGOS-PRIV-1, partly built):** up to 0.1.8 the agent sends the whole firmware log, with SMBIOS serials and
  disk GUIDs in PCR 1 and 5 events. Since 0.1.9 a configuration variable that firmware measures into PCR 1 is still sent
  whole, because MB-2 checks its data against the digest; the stored evidence still has GRUB's text and the kernel's
  line with their UUIDs (the digest is the text's), IMA's critical data with device-mapper names and UUIDs, the MOK lists
  and PCR 7's certificates; and results show `LABEL=`, `/dev/disk/by-id/...` and `ifname=` values as they are. The agent
  uses one AK for every verifier up to 0.1.8, so `subject.ak_name` is the same everywhere. Up to 0.1.8 a result also
  carries the TPM's clock and its reset and restart counters (`quote.clock`), digests over PCR 0 to 9 (`boot.boot_seal`)
  and the EK certificate's subject (`platform.ek_chain`); since 0.1.9 it does not ([D-184](decisions.md#d-184), E-382), but
  it still shows the TPM's firmware version and the PC's own configuration that the checks show, and the saved
  `latest.json` the unsigned `boot_id` (`tgos attest --json` prints none), which can link two verifiers' results too
  (D-184 lists them). Without an RSA EK
  certificate in the TPM it asks the TPM maker's service unless `ONLINE_EK_CERT=no`. The development verifier stores every
  evidence body, with the EK certificate. Up to 0.1.8 it never deletes it; since 0.1.9 the oldest records go once they pass
  `--store-limit`, 1 GiB by default ([D-108](decisions.md#d-108)). Since 0.1.9 the evidence also carries the records of systemd's measurement log for
  PCR 11 only.
- **Why:** [threat model §4.7](threat-model.md#47-privacy-a6); [protocol §12](attestation-protocol.md#12-privacy);
  requirement TGOS-PRIV-1; the repository is public ([CONTRIBUTING.md](../CONTRIBUTING.md), [D-032](decisions.md#d-032)).
- **Enforced in:** `src/tgos/verifier/service.py` `Verifier.ek_pseudonym`, `Verifier.__init__`, `_write_private`;
  `src/tgos/evidence.py` `verifier_url_problem`; `src/tgos/agent/agent.py` `_maker_ek_certificate`, `_online_ek_certificate`, `listener_problem`,
  `firmware_log_to_send`, `ak_home`, `verifier_identity`; `src/tgos/eventlog/tcg.py` `without_private_data`; `src/tgos/verifier/service.py`
  `without_file_system_ids` (since 0.1.9);
  `src/tgos/attestconf.py`;
  `packaging/dashboard/tgos-status.service`; `tools/redact.py` for published evidence.
- **Tests:** `tests/test_review_regressions.py::test_verifier9_result_names_the_tpm_the_challenge_and_an_expiry`,
  `tests/test_review_regressions.py::test_verifier13_signing_key_is_never_group_or_world_readable`,
  `tests/test_review_regressions.py::test_verifier7_ek_certificate_falls_back_to_the_manufacturer_service`,
  `tests/test_review_regressions.py::test_verifier11_audit_trail_records_refusals_and_keeps_the_evidence`,
  `tests/test_protocol_hardening.py::test_plain_http_to_a_non_loopback_verifier_is_refused_unless_allowed`,
  `tests/test_redact.py::test_names_from_the_option_and_from_the_names_file`,
  `tests/test_audit_verifier.py::test_tpm2_*` (0.1.8),
  `tests/test_audit2_local.py::test_l1_the_agent_hands_the_tpm_identity_and_logs_to_any_loopback_listener`,
  `test_l5_the_online_ek_certificate_opt_out_is_ignored`, `tests/test_maker_certificate_service.py` (E-913),
  `tests/test_deployment_pin.py::test_only_pcr_11_records_are_kept_and_only_their_digest_and_word`,
  `tests/test_firmware_log_privacy.py` (E-379: every test; `test_no_check_reads_the_data_of_those_events`
  fails first when a check starts to read withheld data), `tests/test_ak_per_verifier.py` (E-380).
- **Level:** PHYSICAL: the result that the real TPM signed names it by pseudonym and AK name only (both cut from the
  published copy, [D-032](decisions.md#d-032);
  [result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json)). UNIT for the rest; the log
  without private data was not seen on real firmware, and one AK per verifier not on a TPM. Not built: a consent step and
  an AK whose quotes hide the TPM's counters.
- **If broken:** a player can be followed across verifiers and sessions by a permanent hardware identifier.

## INV-20

**The verifier bounds what a client can make it hold.**

- **Rule:** request bodies have a limit per endpoint (1 MiB for a session, 32 MiB for evidence) and are scanned before
  JSON parsing; the verifier serves at most 16 connections (8 per client address), keeps at most 1,024 open sessions (64
  per address), runs at most 2 appraisals at a time and reads at most 300,000 IMA entries in one; a client gets 30 s per
  socket operation and 120 s per request. Beyond a limit it answers 503 or 429 instead of growing. Since 0.1.8 (audit
  TPM-1, LOG-1) the work per request is bounded too: the parser refuses PCR selections no PC Client TPM signs (more
  entries than hash algorithms, a bank twice, an unknown algorithm, `sizeofSelect` above 3), the verifier refuses a quote
  over any bank but SHA-256 before the session is used, and the IMA prefix search costs one hash of at most 32 + 13 x 32
  bytes per prefix (300,000 entries: 1.0 s of CPU, UNIT); at most 4096 entries of a `MokListRT` or `devdb` are read, and
  SB-3 names at most 32, and every certificate subject and issuer is cut to 256 characters (RP-2). Since the second round
  (E-095, RE-5): the EK certificate and each `ek_chain` certificate are at most 16 KiB and are refused before the session
  request is parsed, and an OBJECT IDENTIFIER over 64 bytes, or a sub-identifier over 19 bytes, is refused (an OID cost
  44 s of CPU for one 1 MB request, the reviewer's figure). Since 0.1.9 the verifier also bounds what it keeps on disk
  (about 1 GiB of evidence and results and a rotated audit log, [D-108](decisions.md#d-108)), ignores a TPM-sent chain
  certificate with a key of a kind no maker's CA uses (E-246, E-251), and cuts what the checks list, so a padded log does
  not make the signed result grow with it (E-215, [KI-112](known-issues.md)).
- **Why:** [threat model §4.5](threat-model.md#45-development-verifier); [protocol §2.1](attestation-protocol.md#21-limits);
  [D-025](decisions.md#d-025) (four limits documented instead of fixed).
- **Enforced in:** `src/tgos/verifier/service.py` (the limits at its top, `ClientSlots`, `json_body_problem`,
  `parse_request_json`, `make_handler`, `Verifier.check_session_capacity`); `src/tgos/tpm/quote.py` `first_matching_pcr_value`; `src/tgos/tpm/structures.py`
  `parse_pcr_selection_list`; `src/tgos/eventlog/uefi.py` `MAX_SIGNATURE_ENTRIES`, `parse_signature_lists`;
  `src/tgos/policy/checks.py` `SB3_LISTED`; `src/tgos/policy/measured.py` `TEXT_LIMIT`, `cut`; `src/tgos/tpm/ekcert.py` `_oid`, `_key_usage`; `src/tgos/verifier/service.py` `MAX_CERTIFICATE`; `src/tgos/cli.py` `cmd_verifier` keeps the
  per-address limits in proportion when an operator changes the global ones. Since 0.1.9: `service.py` `ResultStore`,
  `measured.py` `named`, `ekcert.py` `_slow_key`.
- **Tests:** `tests/test_round4_protocol.py::test_open_sessions_are_bounded`,
  `tests/test_round4_protocol.py::test_appraisals_are_bounded_and_wait_for_a_slot`,
  `tests/test_round4_protocol.py::test_the_prescan_refuses_amplifying_bodies_before_json_loads`,
  `tests/test_protocol_hardening.py::test_concurrency_cap_answers_503_and_bounds_threads`,
  `tests/test_protocol_hardening.py::test_request_deadline_disconnects_a_trickling_client`; the per-address limits:
  `tests/test_round4b_protocol.py`; since 0.1.8 `tests/test_audit_verifier.py::test_tpm1_*` and
  `tests/test_audit_policy.py::test_log1_*` and `test_rp2_*`, `tests/test_audit_ekcert.py::test_re5_*`,
  `tests/test_audit_verifier.py::test_re5_an_ek_certificate_over_16_kib_is_refused_before_it_is_parsed`; since 0.1.9
  `tests/test_verifier_disk.py`, `tests/test_output_bounds.py`,
  `tests/test_tpm_identity.py::test_a2_a_chain_certificate_with_a_costly_rsa_key_is_ignored` and
  `tests/test_audit4_tpm.py::test_a4_1_*`. The CPU figures are single runs in one container, not lab measurements.
- **Level:** UNIT, plus lab measurements of the memory that a large body needs
  ([memory](../evidence/fixes/round4/protocol/memory-bound.txt)) and of many attesters behind one address
  ([burst](../evidence/fixes/round4b/protocol/psess_nat_burst.txt)). Open: clients with
  several addresses get several shares ([threat model §4.5](threat-model.md#45-development-verifier)). Up to 0.1.8 stored
  evidence had no limit; since 0.1.9 a client that sends enough pushes older records out instead.
- **If broken:** one client exhausts the verifier's memory or threads, and nobody else can attest.

## INV-21

**Malformed input fails closed.**

- **Rule:** a malformed TPM structure, event log, IMA list, HTTP request or attester-supplied value ends in a refusal, or
  in a FAIL or UNKNOWN row with a reason; never in a crash that skips a check, and never in a pass. Since 0.1.8 (audit EK-4, SB-3, TPM-3, VER-4, VER-5) this also holds
  for the EK certificate check (`validate_ek_certificate` never raises), for a bound `MokListRT` that cannot be read (SB-3
  fails with the reason), for a quote with a bank that TGOS cannot name, and for the JSON of the verifier's answers and
  results (no `Infinity`, no deep nesting, no unpaired surrogate, base64 in one spelling: second round, RV-1 to RV-3), also
  where the dashboard reads them (E-104, KI-69: a result it cannot read, or one of an unexpected shape, is shown as
  unreadable, never half read). Refusing a request before the session is used is a fail-closed answer, as is a
  signed `not_met`.
- **Why:** [threat model §4.5](threat-model.md#45-development-verifier) (the parser is the attack surface).
- **Enforced in:** `src/tgos/tpm/structures.py` `Reader`; `src/tgos/eventlog/tcg.py`; `src/tgos/eventlog/ima.py`
  `parse`; `src/tgos/eventlog/systemd_log.py` (PCR 11's log, since 0.1.9); `src/tgos/policy/checks.py` (type checks on every attester value, `_holder_key`, the SB-3 handling of an unreadable
  `MokListRT`); `src/tgos/verifier/service.py` `parse_request_json`, `canonical`; `src/tgos/evidence.py` `strict_json_loads`, `refuse_unpaired_surrogates`, `strict_b64decode`;
  `src/tgos/tpm/quote.py` `verify_quote`; `src/tgos/tpm/ekcert.py` `validate_ek_certificate`, `_extension_list`;
  `src/tgos/dashboard/sources.py` `parse_json_object`, `src/tgos/dashboard/model.py` `_result_shape_problem`, `_id_list`,
  `finite_number`.
- **Tests:** `tests/test_ima_seal.py::test_e2e_malformed_ima_list_fails_closed`,
  `tests/test_ima_seal.py::test_http_malformed_event_log_yields_signed_not_met`,
  `tests/test_ima_seal.py::test_tcg_parse_truncation_and_mutation_fuzz`,
  `tests/test_verdict_r4b.py::test_dv_r05_no_runtime_field_of_any_json_type_crashes_the_evaluation`,
  `tests/test_verdict_r4b.py::test_dv_r05_no_pm2_fact_of_any_json_type_crashes_or_passes_by_junk`,
  `tests/test_policy_honesty.py::test_malformed_attester_iommu_values_do_not_crash_the_verifier`,
  `tests/test_review_regressions.py::test_verifier10_malformed_requests_always_get_an_answer`,
  `tests/test_review_regressions.py::test_agent9_collector_reports_unusable_logs_instead_of_crashing`,
  `tests/test_audit_ekcert.py::test_ek4_*`, `tests/test_audit_policy.py::test_sb3_*`,
  `tests/test_audit_verifier.py::test_tpm3_*`, `test_ver4_*` and `test_ver5_*`, and since the second round `test_rv2_*`,
  `test_rv3_*`, `test_rv4_*` and `test_evidence_from_json_*` (0.1.8); `tests/test_dashboard_strict.py` (E-104).
- **Level:** UNIT. Fuzzing: the truncation and mutation test above; since 0.1.8 also 600 seeded changes each in the extensions
  and in the whole EK certificate (in `test_ek4_no_change_to_an_unsigned_leaf_raises`) and, outside the suite, 3 runs of
  20,000 changes ([record](../evidence/audit-2026-12-15/fixes/ekcert.md)); about 2,000 random digest-consistent changes to the
  six vector logs gave no crash and no `met` (E-090); 42,000 changed status captures, results re-signed, gave no exception
  in the dashboard's model (E-104). Since 0.1.9, longer campaigns are recorded (E-218, E-219 and E-247:
  [parser-fuzz](../evidence/fixes/parser-fuzz/README.md), [parser-fuzz-2](../evidence/fixes/parser-fuzz-2/README.md);
  fixed-seed tests in `tests/test_fuzz_regression.py`).
- **If broken:** a crafted input skips a check or stops the verifier.

## INV-22

**In Protected Gaming Mode no right and no setting opens another program's memory, and the start's record says when that does not hold.** (For the version after 0.1.10.)

- **Rule:** the initramfs of a protected start puts the guard into the kernel before the installed system runs, tries it, and measures `guard=on` only after the trial: a process of root was refused the memory of a process that it had not started. Anything else is `guard=off`: no program, no answer, a
  kernel that refuses it. `met` alone does not say that it is in: starts of 0.1.9 and 0.1.10 have no guard and give `met`; K-13's fact `memory_guard` says it. The guard holds for root, whatever Yama's setting says later, and nobody can take it out or put a program beside it that answers for it. On the judge's side `guard=off` in a word that K-13 trusts fails PM-2, which counts, and `guard=on` never makes a pass of anything.
- **What it does not say:** that nobody can look into a game. Programs of root in the kernel, swap memory, crash reports, the program that starts the game and the name of Easy Anti-Cheat's service stay open ([D-346](decisions.md#d-346)). No text may say more.
- **Why:** [D-345](decisions.md#d-345), [KI-385](known-issues.md), [R4](threat-model.md#r4--userspace-root-before-the-anti-cheat-loads--partial).
- **Enforced in:** `image/build/memory-guard.py` (the rule), `image/build/memory-guard.c` (puts it in and tries it), `image/build/build-initramfs.sh` (builds both for the image's kernel, or stops), `image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-memory-guard.service` and `tgos-measure-deployment.sh`;
  `src/tgos/policy/posture.py` `parse`, `judge`; `src/tgos/policy/checks.py` `count_measured_state`; `src/tgos/policy/initramfs.py` (a published initramfs must hold the program and its unit).
- **Tests:** `tests/test_memory_guard.py` runs the instructions in a small model of the kernel; each of 25 changes to the rule was noticed. `tests/test_pin_initrd_scripts.py`, `tests/test_posture.py`, `tests/test_measured_state.py`, `tests/test_initramfs_contents.py`.
- **Level:** VIRTUAL: 275 answers of the base's own kernel 7.3.9 in a small VM, root's attempts to get the guard out among them (`lab/memory-guard-vm.py`, E-670, [record](../evidence/fixes/memory-guard/README.md)). The same on a whole system in the lab.
- **If broken:** a program reads the game while the verdict says `met`, and nothing records that it could.
