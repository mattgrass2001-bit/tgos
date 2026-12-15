# Audit of the attestation, the event log, the policy and the verifier (2026-12-15)

After KI-47 (a crafted MOK owner GUID made an attacker's MOK read as the Universal Blue kernel key), six independent
auditors looked for more faults of that class on `dev` at `37794b8` (0.1.8, unreleased). Each took one part of the code
and attacked it with crafted inputs. Every finding below, except the four marked "found while fixing", has a test that fails on that commit because of the fault.
Everything here is **UNIT**: a cloud container (Python 3.13.18, cryptography 50.0.1) without a VM, a lab or a TPM. Claims
about how systemd, kmod or shim read their input are **THEORETICAL**: the auditors wrote them from memory, and the
reviewers (E-095) checked the command-line ports against the sources, which is still no boot.

The auditors' tests are kept as they ran, in [proof-tests/](proof-tests/). On `37794b8`: 56 failed, 2 passed (the two
controls) ([output](proof-tests-on-dev-37794b8.txt)). Run them from the repository's root with
`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/`.

## Findings

Severity: **critical** means a false `met` or `met_on_virtual_tpm`; **high** means a check passes that should fail, or
the verifier can be stopped for everyone; **medium** and **low** do not change a verdict.

| Id | Severity | Where | What | State |
|---|---|---|---|---|
| CMD-1 | critical, THEORETICAL on systemd's side | `src/tgos/policy/cmdline.py`, `k6_findings` | K-6 reads the command line only as the kernel splits it. systemd also takes `'` as a quote, so `p='"' systemd.debug_shell=1 '"'` is one kernel parameter but a separate `systemd.debug_shell=1` for systemd (a root shell on tty9). K-6 passed and the verdict was `met`. Only lines without `tgos.mode=protected`; the protected line refuses quotes. | Fixed (UNIT), [record](fixes/cmdline.md); [KI-60](../../docs/known-issues.md) |
| CMD-2 | critical, THEORETICAL on kmod's side | `cmdline.py`, `k6_findings` | After `--`, K-6 judges only dracut's and systemd's words. modprobe reads module parameters from the whole `/proc/cmdline`, so `-- vfio.enable_unsafe_noiommu_mode=1` passed K-6 and gave `met`. Only lines without the protected marker. | Fixed (UNIT), [record](fixes/cmdline.md); [KI-60](../../docs/known-issues.md) |
| SB-1 | high | `src/tgos/policy/measured.py:272-286`, `checks.py` SB-2 | An authority event in PCR 7 relabelled as `EV_SEPARATOR` or `EV_EFI_VARIABLE_DRIVER_CONFIG` (the type is not covered by the digest) became only an MB-2 anomaly. SB-2 passed and named only well-known authorities. MB-2, K-1 and SB-3 still failed, so the verdict stayed `not_met`. | Fixed (UNIT), [record](fixes/policy.md); [KI-61](../../docs/known-issues.md) |
| EK-1 | high (critical if a physical anchor certifies a key the owner holds) | `src/tgos/tpm/ekcert.py:575-584` | The leaf's purpose is not enforced: an EKU without `2.23.133.8.1`, `cA=TRUE` or `keyCertSign` only adds a warning. Under a DICE-style anchor of the physical set such a leaf gave TPM-1 PASS and `met`. That a real hierarchy certifies a key its owner can use is not shown. | Fixed (UNIT), [record](fixes/ekcert.md); [KI-62](../../docs/known-issues.md) |
| TPM-1 / VER-1 | high | `src/tgos/tpm/structures.py:157,163`, `src/tgos/verifier/service.py:343-353` | A quote may select 16 banks of 64 PCRs. `bind_ima_pcr10` then hashes 1,024 PCR values per IMA prefix: 108.5 s of CPU for one 13 MB request (1.5 s with the agent's selection). Two such requests hold both appraisal slots; everyone else gets 503. No TPM needed (a self-made EK gets a session). Found by two auditors independently. | Fixed (UNIT), [record](fixes/verifier.md); [KI-63](../../docs/known-issues.md) |
| SB-2 | medium | `checks.py:919-922` | A kernel verified by Microsoft's UEFI CA through `db` passed K-1 and gave `met_on_virtual_tpm`. That CA signs shims and UEFI programs, never Linux kernels. That GRUB starts such a program as a kernel is not shown. | Fixed (UNIT), [record](fixes/policy.md); [KI-64](../../docs/known-issues.md) |
| SB-4 | medium | `checks.py:883-888` | A MOK that is a public `shim-vendor-db` leaf (AlmaLinux) passed SB-3 as "shim built-in vendor_db entry", although the shim that ran (Fedora's) has no such entry. | Fixed (UNIT), [record](fixes/policy.md); [KI-64](../../docs/known-issues.md) |
| EK-2 | medium | `ekcert.py:609-641` | A strictly parsed intermediate is used outside its validity period. | Fixed (UNIT), [record](fixes/ekcert.md); [KI-62](../../docs/known-issues.md) |
| EK-3 | medium | `ekcert.py:629-641`, `:388` | `pathLenConstraint` and `keyCertSign` are not enforced on intermediates. | Fixed (UNIT), [record](fixes/ekcert.md); [KI-62](../../docs/known-issues.md) |
| EK-5 | medium | `ekcert.py` | An unknown critical extension is ignored in the leaf and in intermediates (RFC 5280 §4.2 says refuse). | Fixed (UNIT), [record](fixes/ekcert.md); [KI-62](../../docs/known-issues.md) |
| TPM-2 / VER-2 | medium | `service.py:491-492, 556, 687` | `ek_pseudonym` is an HMAC over the request's bytes, not over the EK. One TPM sends its EK as `TPM2B_PUBLIC` and as a bare `TPMT_PUBLIC` and gets two identities; in `report` mode, unlimited ones. A ban list by pseudonym can be evaded. Found by two auditors independently. | Fixed (UNIT), [record](fixes/verifier.md); [KI-65](../../docs/known-issues.md) |
| LOG-1 | medium | `src/tgos/eventlog/uefi.py:96-114`, `measured.py:721-731`, `checks.py:879` | A bound `MokListRT` of minimal 16-byte entries is parsed without a limit: about 25 times its size in memory, a 16.5 MB SB-3 detail in the signed result. No check passes. | Fixed (UNIT), [record](fixes/policy.md); [KI-66](../../docs/known-issues.md) |
| SB-3 | low | `checks.py:879` | A bound `MokListRT` with trailing bytes raises out of `evaluate()`: `tgos status` stops with a traceback, the verifier answers 400 after the session is used, no signed `not_met`. | Fixed (UNIT), [record](fixes/policy.md); [KI-66](../../docs/known-issues.md) |
| CMD-3 | low | `checks.py:1490-1494` | The verdict treats every status other than `fail` and `unknown` as satisfied (`"error"`, `""`, `None`). No code writes such a status today. | Fixed (UNIT), [record](fixes/policy.md); [KI-67](../../docs/known-issues.md) |
| EK-4 | low | `ekcert.py:91, 456, 486-506` | A malformed extension in the unsigned leaf raises `IndexError`: HTTP 500 instead of a refusal. | Fixed (UNIT), [record](fixes/ekcert.md); [KI-67](../../docs/known-issues.md) |
| TPM-3 | low | `src/tgos/tpm/quote.py:119` | A quote with an SM3-256 bank raises after the session is used up: HTTP 500, no signed result. | Fixed (UNIT), [record](fixes/verifier.md); [KI-67](../../docs/known-issues.md) |
| VER-3 | low | `src/tgos/cli.py:200`, `service.py:744` | `tgos verify-result` accepts a file with two `result` keys; the signature covers the last one, a reader that keeps the first sees a forged verdict. | Fixed (UNIT), [record](fixes/verifier.md); [KI-67](../../docs/known-issues.md) |
| VER-4 | low | `cli.py:129, 200-206`, `src/tgos/agent/agent.py:270, 302-315` | Hostile verifier answers or files (a missing field, 200,000-deep nesting) end in a traceback and exit 1 instead of 2 or 5. | Fixed (UNIT), [record](fixes/verifier.md); [KI-67](../../docs/known-issues.md) |
| VER-5 | low | `service.py:221-232` | `1e999` in an attester's value is signed back as `Infinity`, which strict JSON readers refuse. | Fixed (UNIT), [record](fixes/verifier.md); [KI-67](../../docs/known-issues.md) |
| CMD-4 | critical (same class as CMD-1; the record gives no rating of its own), THEORETICAL | `cmdline.py`, `k6_findings` | Found while fixing CMD-1. K-6 judged the words after `--` as the kernel hands them to init, and the kernel's `parse_args()` stops again at a second `--`. systemd and dracut read on: `-- -- rd.break` and `-- x -- rd.shell` passed K-6. | Fixed (UNIT), [record](fixes/cmdline.md); [KI-60](../../docs/known-issues.md) |
| CMD-5 | critical (same class as CMD-1; the record gives no rating of its own), THEORETICAL | `cmdline.py`, `_USERSPACE` | Found while fixing CMD-1. `systemctl switch-root` without an init argument (what `initrd-switch-root.service` runs) takes `init=` from `/proc/cmdline` with systemd's rules. `-- init=/bin/sh` and `p='"' init=/bin/sh '"'` passed K-6. | Fixed (UNIT), [record](fixes/cmdline.md); [KI-60](../../docs/known-issues.md) |
| CMD-6 | critical (same class as CMD-1; the record gives no rating of its own), THEORETICAL | `cmdline.py`, `module_option_findings` | Found while fixing CMD-2. kmod gives a module the options of its name and of the alias that modprobe was asked for, so `char-major-10-196.enable_unsafe_noiommu_mode=1` (vfio's device), a CPU modalias with `.vmentry_l1d_flush=never` and `char-major-10-232.nx_huge_pages=off` (kvm's device) passed K-6, before `--` as well (the kernel reads them as an unknown module's parameters). | Fixed (UNIT), [record](fixes/cmdline.md); [KI-60](../../docs/known-issues.md) |
| CMD-7 | critical (same class as CMD-1; the record gives no rating of its own), THEORETICAL | `cmdline.py`, user-space readings | Found while fixing CMD-1. An older systemd unescapes a backslash, and a shell splits at spaces and keeps quote characters: `x=\" systemd.debug_shell=1 y=\"` is one parameter for the kernel and for systemd 262 but three words for the older reading; `"p=a rd.break b"` (one GRUB argument with spaces) is one word for the kernel, systemd and `dracut-getarg` but a shell splits `rd.break` off. | Fixed (UNIT), [record](fixes/cmdline.md); [KI-60](../../docs/known-issues.md) |

The last four rows (CMD-4 to CMD-7) were found while fixing CMD-1 and CMD-2, not by the six auditors; the ids are given
here for the record. They have their own tests, which fail on `e091fe0` (`37794b8` plus this record), in
[tests/test_audit_cmdline.py](../../tests/test_audit_cmdline.py). The number of findings found by the auditors is 19.

## Fixes

Four fixes, each made from `e091fe0` and then merged. All **UNIT**; the independent review of each
is in [Review](#review) below (E-095). The records say what changed, the tests that fail on the old code, the whole-suite result and what is not shown.

| Record | Findings | Experiment | Known issue |
|---|---|---|---|
| [fixes/cmdline.md](fixes/cmdline.md) | CMD-1, CMD-2 and CMD-4 to CMD-7 | E-091 | [KI-60](../../docs/known-issues.md) |
| [fixes/policy.md](fixes/policy.md) | SB-1, SB-2, SB-3, SB-4, LOG-1, CMD-3 | E-092 | KI-61, KI-64, KI-66, KI-67 |
| [fixes/ekcert.md](fixes/ekcert.md) | EK-1 to EK-5 | E-093 | KI-62, KI-67, KI-68 (side finding; the AMD part fixed in [fixes/ki68.md](fixes/ki68.md), E-096) |
| [fixes/verifier.md](fixes/verifier.md) | TPM-1/VER-1, TPM-2/VER-2, TPM-3, VER-3, VER-4, VER-5 | E-094 | KI-63, KI-65, KI-67 |

Decisions: [D-040](../../docs/decisions.md#d-040) (K-6 readers), [D-041](../../docs/decisions.md#d-041) (the EK pseudonym),
[D-042](../../docs/decisions.md#d-042) (the EK leaf), [D-043](../../docs/decisions.md#d-043) (an expired intermediate), [D-044](../../docs/decisions.md#d-044) (anchors from outside the package). The audit itself is E-090. Open after the fixes and the review: two PCR 7 relabelling cases (THEORETICAL), an EK
leaf with no EKU but a TCG subjectAltName naming a TPM maker is still accepted and a DICE CA with no EKU still issues
(KI-62), the ports of systemd, dracut and kmod follow their sources but no boot has shown them (KI-60), and a certificate
dated after the expired Infineon intermediate's end is refused (KI-68). The dashboard's lenient readers (KI-69) were fixed
later by E-104 ([record](../fixes/dashboard-strict/README.md)).

## Review

Four independent reviewers, who did not write the fixes, each tried to break one fix (E-095, all **UNIT**). Each gave the
verdict **needs fixes**, and the second round of each fix answers every finding (the section "Independent review and second
round" of each record). Severity as in [Findings](#findings). The ids RC, RP, RE and RV are the reviewers' own.

| Review | Reviewed | Findings | Known issue |
|---|---|---|---|
| [review/cmdline/](review/cmdline/README.md) | `af00eb9` (E-091) | RC-1 (critical: kmod ends an option at tab, vertical tab, form feed and return), RC-2 (critical: `dracut-getarg` splits at 0xA0), RC-3 (medium: 6 of 16 planted faults uncaught), RC-4 (low: systemd's trailing newline), RC-5 (low: the script of recorded lines had holes), and a fault older than the fix (critical by the scale): `systemd.wants=debug-shell.service` passed K-6 | [KI-60](../../docs/known-issues.md) |
| [review/policy/](review/policy/README.md) | `2dd667d` (E-092) | RP-1 (medium, THEORETICAL: a late or missing PCR 7 separator hides a relabelled authority), RP-2 (low: names of any length), 4 of 20 planted faults uncaught | KI-61, KI-66 |
| [review/ekcert/](review/ekcert/README.md) | `bf78d36` (E-093) | RE-1 (high: no EKU chaining, a DICE Embedded CA could issue an EK leaf), RE-2 (low: any TCG subjectAltName value counted as a maker), RE-3 (low: a test filter hid too much), RE-4 (medium: an intermediate that expired after it issued was refused, [D-043](../../docs/decisions.md#d-043)), RE-5 (high, older than the fix: one long OID cost 44 s of CPU), 4 planted faults uncaught | KI-62, KI-63, KI-68 |
| [review/verifier/](review/verifier/README.md) | `7b6fa2d` (E-094) | RV-1 (low: an unpaired surrogate crashed the printing), RV-2 (low: an unpaired surrogate was signed back), RV-3 (low: base64 with more than one spelling), RV-4 (low: 5 of 10 planted faults uncaught) | KI-67; open: KI-69 |

The second rounds found nothing the reviewers' scripts and tests still break: the planted faults are all caught (command
line 24 of 24, policy 25 of 25, EK certificate 29 of 30 with one equivalent fault, verifier 36 of 36 and the reviewer's
10 of 10). Not shown: any boot, TPM or lab run; how systemd, dracut and kmod read the line (their sources were read, not
run). Still open: a DICE CA with no EKU (KI-62). The dashboard's lenient readers (KI-69) were fixed by E-104.

## What was found sound

- The KI-47 fix is complete: every path that reads a certificate from log or variable data goes through `_cert_authority`
  or `mok_certificates`, keys are matched only by the SHA-256 of their public key, and no two well-known entries share one.
- INV-08's key binding holds: the same public area is used for the EK comparison and for MakeCredential. The verifier never
  fetches anything from the network.
- About 2,000 random digest-consistent changes to the six vector logs gave no crash and no `met`.

## Not covered

Real shim, MokManager, GRUB, systemd, dracut and kmod (their behaviour was read, not run); chains of real hardware other
than the stored Intel certificates; the ECC credential arithmetic; the dashboard; load from several addresses.
