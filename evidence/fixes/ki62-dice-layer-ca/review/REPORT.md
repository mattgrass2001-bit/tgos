# Independent review: KI-62 residual, DICE layer CAs (commit af9327a, E-210, D-105)

Reviewer: an independent reviewer that did not write the change. Date: 2026-12-15. Level: UNIT only (unit tests and
planted faults in a detached worktree of af9327a; no TPM, no lab, nothing PHYSICAL).

Files reviewed: `src/tgos/tpm/ekcert.py`, `tests/test_audit_ekcert.py` (diff `af9327a~1..af9327a`).
Proof tests: `/tmp/ki62-review/test_ki62_review.py`. Fault runner: `/tmp/ki62-review/faults.py`, raw output in
`faults-suite.txt` (the change's suite alone) and `faults-suite-plus-review.txt` (suite plus the review tests).

## Verdict

**Good, with small fixes.** No bypass of the rule as stated was found. The rule fires when any CA in the walked path
carries DICE evidence, and the firmware that holds a layer key cannot remove the evidence from its own CA certificate:
the layer above signed it. The exemption is keyed on the SPKI hash of the final anchor, the hash is right, and the DCP
root is not exempt. No stored certificate and no documented real chain carries a DICE extension, so no known chain is
newly refused.

Fix before merge:
- RK-1 (low): DICE key purposes next to `anyExtendedKeyUsage` are not treated as DICE evidence.
- RK-2 (medium, tests): 6 of 24 planted faults survive the change's suite. Three of them switch the rule off for real
  stores or exempt the DCP root. The review tests catch all 24.
- RK-5 (records): the records are not written yet. The commit says WIP, so this is expected.

## Findings

### RK-1 (low, THEORETICAL): DICE key purposes in the EKU are not counted as DICE evidence

A CA whose EKU is `[tcg-dice-kp-eca (2.23.133.5.4.100.12), anyExtendedKeyUsage]` and that has no DICE extension issues
EK certificates under any physical anchor. RE-1 lets it through because of `anyExtendedKeyUsage`. The KI-62 rule lets
it through because `_dice_extensions()` looks only at extension OIDs. The change's own reason applies here, and even
more strongly: the EKU says outright that this is a DICE Embedded CA, whose key the firmware layer holds.

Reproduction: `dice_layer_chain(layer_eku=[DICE_KP_ECA, ANY_EXTENDED_KEY_USAGE])` under a test root gives
`ok=True, trust=physical`, no problems and no warnings.

Proof: `test_rk1_a_ca_whose_eku_names_a_dice_purpose_and_any_eku_cannot_issue[eca+any]` and
`[attestinit+eca+any]`. Both FAIL on af9327a.

Suggested fix: in the walk, count a purpose in `2.23.133.5.4.100.` (tcg-dice-kp) as DICE evidence too, for example
`parent_dice += tuple(p for p in parent_eku or () if p.startswith("2.23.133.5.4.100."))`. A CA that also names
`2.23.133.8.1` stays accepted. Without `anyExtendedKeyUsage`, RE-1 already refuses such a CA. Tried in the review copy: with that one line, the suite and the review tests give 160 of 160 passed. Likelihood: low. The TCG
profile puts TcbInfo on an ECA, and anyEKU next to a DICE purpose is unusual. No stored certificate has it.

### RK-2 (medium, test gap): six planted faults survive the change's suite; three of them weaken security

The suite `tests/test_audit_ekcert.py` catches 18 of the 24 planted faults (table below). These survive:

| Fault | Effect | Caught by (review file) |
|---|---|---|
| F20: exempt when the store holds *any* Intel anchor, not when the chain ends at one | **the rule is switched off in production**, because the verifier always loads `physical/intel` | `test_gap_the_rule_holds_with_the_whole_stored_trust_set_loaded` |
| F10: exempt by label (`intel/...`) | DCP DICE Global Root and the EPID root become exempt, which reopens KI-62 for every DCP licensee | `test_gap_through_the_walk_only_intels_firmware_keys_exempt[DCP_DICE_Global_RootCA.cer]`, `[EKRootPublicKey.cer]` |
| F11b: DCP root's key exempt in the walk (helper unchanged) | same as F10 for the DCP root | `test_gap_through_the_walk_only_intels_firmware_keys_exempt[DCP_DICE_Global_RootCA.cer]` |
| F9: the EK certificate's own DICE extensions counted | false refusal of a DICE-based TPM whose EK certificate carries a UEID or TcbInfo | `test_gap_an_ek_certificate_that_carries_dice_evidence_is_still_accepted` (3) |
| F18: EKU must be exactly `[2.23.133.8.1]` | false refusal of `[EK, DICE purpose]` | `test_gap_a_dice_layer_ca_whose_eku_names_the_ek_purpose_among_others_issues` |
| F15: only the last DICE CA remembered | the message names one CA of two (still refused) | `test_gap_the_problem_names_every_dice_layer_ca_of_the_path` |

The cause: every walk test uses a store that holds only the test root. "The DCP root is not exempt" is tested only on
the helper `_intel_firmware_anchor()`, never through the walk. The review's walk test swaps in each stored Intel
anchor's real key hash (it monkeypatches `_anchor_key_hash` for the test root) and gives the test root that anchor's
label. It expects exempt for the three On-Die keys and the DICE SubCA, and refused for the DCP root and the EPID root.
Suggested: copy these tests into the suite. Also,
`test_ki62_the_dice_layer_rule_holds_under_intels_epid_root` does not use the EPID root's key: it shows only that a
key in neither table refuses. Rename it, or make it use the real hash as the review test does.

### RK-3 (low, design note): the SubCA exemption covers every Intel product under it, not only CSME

`INTEL_DICE_ANCHOR_KEYS` exempts every DICE layer CA below `Intel DICE SubCA CAID:343_1`. The only stored product CAs
below it are `DICE_CSME_NVL_P_00004632_001.cer` and `..._00004647_001.cer`, which carry no DICE extension. If Intel
issues product CAs below the same SubCA for devices that have a DICE layer whose code Intel did not write, those layers
also issue EK certificates (`met` with a warning). This is not a regression: before af9327a every DICE layer CA without
an EKU was accepted under any anchor. The comment "whose firmware layers TGOS trusts as Intel's" claims more than the
code checks. Options: require that the path pass through a *stored* Intel product CA (today the `DICE_CSME_*` files),
or write the anchor-wide scope into D-105. Also not checked under the exemption: the SVN in TcbInfo. An old but
Intel-signed CSME layer is accepted, as with D-066 (KI-90 says the same about "SVN 01").

### RK-4 (info): the exemption does not cover a layer CA that marks TcbInfo critical

The repository's own comment at `DICE_TCB_INFO` says that DICE certificates mark TcbInfo critical. Such a CA is refused
by EK-5 (unknown critical extension), under Intel's anchors too (`test_note_the_intel_exemption_does_not_cover_a_critical_tcbinfo`).
This fails closed, so it is not a security issue. But the docstring of
`test_ki62_a_dice_layer_ca_under_intels_own_anchors_issues_with_a_warning` says "A Nova Lake PTT chain whose CSME DICE
layer CAs carry TcbInfo without an EKU must not fail". That holds only if Intel marks TcbInfo non-critical. D-105
should say so, and should not present the exemption as what keeps a future Nova Lake chain working.

### RK-5 (records, expected for WIP)

- D-105 and E-210 do not exist yet in `docs/decisions.md` and `DEVELOPMENT.md`. The test header cites
  `evidence/fixes/ki62-dice-layer-ca/`, which does not exist.
- The KI-62 row in `docs/known-issues.md`, D-042's "Accepted risks (1)" in `docs/decisions.md`, and
  `evidence/audit-2026-12-15/fixes/ekcert.md` still call the residual open and name the old test
  `test_control_re1_residual_a_dice_ca_without_any_eku_still_issues`. Check `docs/threat-model.md` line 129 too.
- The docstring of `test_control_ki62_residual_a_ca_without_an_eku_or_a_dice_extension_still_issues` says "175 stored
  CAs have no EKU". The review counts 196 CA certificates without an EKU (54 anchors and 142 intermediates); 175 is that
  count without the 21 non-strict files. Say how it was counted.

### RK-6 (info, message quality)

The problem text names the CA, the extension OID(s) and the anchor label, for example: "CN=Layer1 CA (DICE extension
2.23.133.5.4.1); CN=DeviceID (DICE extension 2.23.133.5.4.4) is a DICE layer CA: ... and the chain ends at vendor-root
(KI-62, D-105)". Nits:
- With two CAs, "is a DICE layer CA" should be "each is a DICE layer CA".
- Name the extension as well as its OID ("TcbInfo 2.23.133.5.4.1").
- For a CA without an EKU, write "has no extended key usage" instead of "its extended key usage does not name".
- `_dice_extensions()` sorts the OIDs as strings, so `.10` comes before `.4`. This is cosmetic only.

## Planted faults

Each fault was applied to a fresh copy of the af9327a file. `__pycache__` was removed and `PYTHONDONTWRITEBYTECODE=1`
was set for every run, and the file was restored after each one (`git status` was clean at the end).

| # | Fault | Change's suite | Suite + review tests |
|---|---|---|---|
| F1 | arc prefix without the trailing dot | caught (`test_control_ki62_other_extensions...[2.23.133.5.40.1]`, `[2.23.133.5.4]`) | caught |
| F2 | Open DICE OID dropped | caught (`..._without_an_eku_cannot_issue[open-dice]`) | caught |
| F3 | anyEKU counts as the EK purpose | caught (`test_ki62_a_dice_layer_ca_with_any_extended_key_usage_cannot_issue`) | caught |
| F4 | walk ignores the lenient intermediate's `dice` | caught (`test_ki62_a_pinned_non_strict_dice_layer_ca_cannot_issue`) | caught |
| F4b | `parse_lenient_intermediate` leaves `dice` empty | caught (same) | caught |
| F5 | every anchor exempt | caught (13 tests) | caught |
| F6 | only On-Die keys exempt | caught (`..._under_intels_own_anchors...[dice-subca]`, 3 tests) | caught |
| F7 | only the first intermediate checked | caught (`test_ki62_a_dice_layer_ca_higher_up_the_path_counts_too`) | caught |
| F8 | problem turned into a warning | caught (13 tests) | caught |
| F9 | the leaf's DICE extensions counted | **survived** | caught (RK-2) |
| F10 | exemption by anchor label | **survived** | caught (RK-2) |
| F11 | DCP root key added to `INTEL_DICE_ANCHOR_KEYS` | caught (`test_ki62_intels_dice_anchor_key_is_the_stored_subcas_and_not_the_dcp_roots`) | caught |
| F11b | DCP root exempt in the walk, helper unchanged | **survived** | caught (RK-2) |
| F12 | only critical DICE extensions count | caught (16 tests) | caught |
| F13 | Open DICE matched by prefix | caught (`test_control_ki62_other_extensions...[1.3.6.1.4.1.11129.2.1.240]`) | caught |
| F14 | no warning under Intel's anchors | caught (3 tests) | caught |
| F15 | only the last DICE CA remembered | **survived** | caught (RK-2) |
| F16 | only stored intermediates judged | caught (13 tests) | caught |
| F17 | only TPM-supplied intermediates judged | caught (`test_ki62_a_stored_dice_layer_ca_is_judged_the_same`, 3 tests) | caught |
| F18 | EKU must be exactly `[EK]` | **survived** | caught (RK-2) |
| F19 | arc widened to `2.23.133.5.` | caught (3 controls) | caught |
| F20 | exempt if the store holds any Intel anchor | **survived** | caught (RK-2) |
| F21 | only CAs without an EKU judged | caught (anyEKU test) | caught |
| F22 | only CAs that have an EKU judged | caught (13 tests) | caught |

Score: **18 of 24** caught by the change's suite, **24 of 24** with the review tests added.

## Checked and found sound

- **Claim that every `test_ki62_*` fails on the parent:** confirmed. With the parent's `ekcert.py`, 17 tests fail (all
  `test_ki62_*`, including the renamed RE-1 test). The 126 others pass. At af9327a, 143 of 143 pass.
- **Extension reading.** `_extension_list()` and the library list the same extension OIDs for all 382 strict-loadable
  stored and vector certificates (0 mismatches). A duplicate extension, a malformed OID (also a non-minimal one,
  which `_oid()` reads to the same value), or an over-long OID raises `ValueError`. `_strict_issuer_problems()` reads
  the same bytes and turns that into a problem, so `_strict_dice()` returning `()` on `ValueError` never accepts
  anything.
- **Who controls the evidence.** The firmware that holds a layer key cannot change its own CA certificate; the layer
  above signed it. Every CA in the path is judged, so a sub-CA without evidence below a marked CA is still refused.
- **Walk selection.** A self-signed DICE-free copy of the layer CA, sent first, makes the walk loop until "certificate
  chain too long". A copy that names the DeviceID as issuer but is signed with the layer key does not verify under the
  DeviceID (`test_note_a_dice_free_twin_of_a_dice_layer_ca_needs_the_parents_key`). The DICE rule is not part of the
  candidate choice. A DICE-marked candidate listed first could therefore hide a DICE-free twin of the same key, but only
  one the vendor issued itself, and that fails closed. Stored copies come first in the pool.
- **Lenient path.** `dice` is filled from the signed TBS. The walk ends at `verified_by`, and that anchor decides the
  exemption. Lenient intermediates are only pinned, stored ones.
- **TPM-supplied vs stored.** Both are judged (F16 and F17 caught). A non-strict TPM-supplied certificate is ignored,
  never read leniently.
- **Chain without an anchor:** refused ("no trusted issuer"); the DICE message is not added, and nothing is accepted.
  Chain length: the limit of 6 refuses a longer chain anyway.
- **The anchor itself.** The extensions of an anchor are not read (pinned name and key). No stored anchor carries a
  DICE extension, and `test_control_ki62_no_stored_certificate_carries_a_dice_extension` would fail if an import
  brought one.
- **Exemption key.** SHA-256 of the SPKI of `physical/intel/Intel_DICE_SubCA_CAID343_1_001.cer` is
  `54b4e194...5dd1` (openssl). It matches the table. The DCP DICE Global Root (`fa8abeae...6cd3`) and the EPID root are
  not exempt; the review's walk test confirms this with their real hashes. The walk checks anchors first at every step,
  so a chain through Intel's SubCA ends at the SubCA, never at the DCP root above it. A chain of another DCP licensee
  ends at the DCP root and is judged.
- **Interaction with KI-90.** A DICE CA with EKU `2.23.133.8.12` only, under the SubCA: refused by the On-Die rule.
  Under the On-Die anchors: accepted with the DICE warning. This is consistent with D-066.
- **False refusals of real chains.** No stored or vector certificate carries an extension in `2.23.133.5.4.`, the
  Open DICE OID, or DMTF's `1.3.6.1.4.1.412.` arc; the 21 non-strict files were read with `_extension_list()`. The
  development PC's PTT chain (`evidence/fixes/ki90/README.md`) ends at `ODCA CA2 CSME Intermediate CA`, an exempt
  key. So even if its TPM-supplied ROM, Kernel and PTT CAs carry a DICE extension, the result is a warning, not a
  refusal. The repository does not record their full extension OIDs, so whether the warning appears is not shown; a
  PHYSICAL run would show it. Not shown either: AMD fTPM, Pluton or discrete TPM chains with TPM-supplied CAs.
- **Residual as stated.** A CA with neither an EKU nor a DICE extension is still accepted
  (`test_note_a_layer_below_a_dice_free_deviceid_is_the_stated_residual`). In practice this covers layer 0, which
  holds the DeviceID key, when the maker's DeviceID certificate carries no DICE evidence. Vendors that mark layers only
  in the subject name (Intel's own ODCA chain does: "ROM CA", "Kernel CA", "SVN 01"), or with DMTF SPDM OIDs, are not
  detected. DMTF's arc `1.3.6.1.4.1.412.274` (from memory, unverified) could be a further signal.

## How to run

```
cd <repository root>
PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider /tmp/ki62-review/test_ki62_review.py
# at af9327a: 2 failed (test_rk1_*), 15 passed
```
