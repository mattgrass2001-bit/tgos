# Round 4b lead brief (2026-12-04)

Round 4 (workflow `wf_e75ee6ac-1b9`) closed the round-3 findings: 924 unit tests pass, and no exploit that was
not_met became met. Its prover, two diff reviewers and their skeptics still found the problems below. Read the full
texts, repro paths and skeptic reasoning in [../round4/review-summary.md](../round4/review-summary.md) (and `.json`).
The round-4 lead brief, [../round4/lead-brief.md](../round4/lead-brief.md), still applies: decision D-009 (drafted as
"D-008"), interfaces, honest-configuration rules. The tree as it was before round 4b is frozen at
`/srv/tgos-lab/snap/pre-r4b-20261204`.

## Restart note (2026-12-07)

The first round-4b run hit the account's usage limit after about 28 minutes, and no agent returned a result. Its
partial edits are still in the tree and were not reverted: `src/tgos/policy/{checks,cmdline,measured,wellknown}.py`,
`src/tgos/verifier/service.py`, `src/tgos/cli.py`, `data/reference/shim-allowlist.json`, `tools/refvalues.py`,
`packaging/dashboard/{tgos-status.service,README.md}` and tests. The full suite passes with them (936 passed,
1 skipped). They are also saved as [partial-at-usage-limit.patch](partial-at-usage-limit.patch), relative to the
pre-round-4b snapshot, and the engineers' working notes and outputs are in `evidence/fixes/round4b/<engineer>/`.

Continue from that state:

1. Read `diff -ru /srv/tgos-lab/snap/pre-r4b-20261204 /srv/tgos-lab/repo` for the files you own, and your evidence
   folder.
2. Check every change as if a stranger had written it. Finish, correct or remove it. Passing tests do not show that an
   item is complete: check each item of the work list against its repro.
3. Report an item as closed only after you re-ran its repro and the counterfactual yourself in this run.

## Lead decisions

- **DV-R01 (refuted by the skeptic): K-9 stays informational** (D-006, D-009). A measured protected line that lowers
  TGOS's own sysctls (e.g. `sysctl.kernel.yama.ptrace_scope=0`) is a truthful measurement. K-9 reports it, and game
  memory protection is the anti-cheat's BPF LSM job (EAC-8, gated by K-5). Fix only the wording. PM-2's sysctl part
  checks drift (running value vs measured value), so its PASS text must say "as measured" and point to K-9, never
  imply that the values meet TGOS's baseline.
- **L3 (image engineer's extension) accepted:** no General entries while the default deployment is known not to be
  TGOS.
- **K-6 advisory set accepted** as the verdict engineer reviewed it in round 4:
  - `vfio_pci.ids`, `ima_appraise=`, `selinux=0` and `enforcing=0` are reported but not counted;
  - `proc_mem.force_override=always` and `debugfs=on` stay counted, even though they are this kernel's defaults.
    An explicit measured weakening is still a weakening.

## Work (owner -> files are the same as in round 4)

| ID | Sev. (skeptic) | Owner | What to do |
|---|---|---|---|
| DV-R02 | high | verdict | `initcall_blacklist=kexec_core_sysctl_init` (and any initcall that registers a measured sysctl or brings up IOMMU/TPM/IMA/LSM) leaves kexec enabled while K-4 passes, on lines without `tgos.mode=protected`. Count the security-relevant initcall blacklist (`measured.ima_seal_params(...).protected_only`, as classified by the bootpath engineer) in K-6 on ALL lines. K-4 must FAIL when the measured line blacklists the initcall that registers `kexec_load_disabled`. |
| DV-R04 | medium | verdict | K-6 misses systemd PID-1 argv spellings (`--unit X`, `--confirm-spawn`, `--crash-shell`, unique prefixes, separate-argument form). On protected lines count EVERY dotless word starting with `-` that the kernel hands to init (after `--` and unknown dotless words; init/main.c `unknown_bootoption`). |
| DV-R04b | medium | verdict | K-6 evasion by equivalents. Read `mitigations=` with the kernel's prefix and attack-vector semantics (`off,...`, `off,`, `auto,no_user_kernel,...`). Count `nopti`/`pti=off`, every per-mitigation `=off` and `nospectre_*` switch the TGOS kernel accepts, `noefi`, `norandmaps` and `sysctl.kernel.randomize_va_space=0`, each read with its own parser. List the switches from the kernel source or image you checked. |
| DV-R05 | low | verdict | `pm2_findings` must never raise on attester or file junk: use pid/starttime only when int (or str); anything else gives a "malformed holder" FAIL/UNKNOWN. |
| DV-R08 | low | verdict | AMD-APU iGPU identity exemption. Correct the premise text: in v7.3.5, `amd_iommu_def_domain_type()` gives identity to PASID-capable devices, suppressed by `amd_iommu=force_isolation`, and `quirks_force_identity_mapping` does not exist. Skip the exemption when the measured line carries `amd_iommu=force_isolation`. |
| P-MM | low | verdict | On MokManager boots the MB-2/K-1 PASS details call PCR 4 #37 (MokManager) GRUB. Use the boot path's GRUB app/summary. |
| FF3-6 rest | low | verdict | The MB-2 prefix "PCR 8 holds a GRUB kernel load that the boot path does not back (GRUB measurements extended after...)" must not frame pre-shim firmware events, MokManager or rollback as post-boot extension. Use the specific problem wording. |
| FF3-8 rest | low | verdict | SB-2 must disclose SPDM device authorities (WARN) through `measured.device_authority_warning()`. |
| P-MUT | - | verdict | Close the surviving mutations V16, V23 and V29 from the round-4 prover. V23: a test that checks.py actually uses `measured.boot_problem_remediation`. V29: a test that PM-2 requires the lock to be active. V16: a test of K-9's requirement that the mutation broke. See the prover's mutation text in review-summary. |
| DV-R01 wording | nit | verdict | PM-2 PASS text: "measured sysctl values unchanged since boot (as measured; see K-9 for TGOS's baseline)". |
| DS-1 | medium | protocol | `json_body_problem()` regex depth scan is O(quotes x body): a CPU/GIL freeze, unauthenticated. Make the scan linear. The skeptic verified this one-line candidate: `_JSON_TOKEN = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"\|\\?\Z)\|[\[\]{}]', re.DOTALL)` (each `\|` is a plain regex `|`, escaped only for this table; the exact text is in review-summary.md, DS-1). Verify it independently. Add a regression test with the crafted body and a time bound, and re-run the reviewer's `s1_live` and `s5_honest_limits`. |
| P-SESS | medium | protocol | Availability residual created by PROTO-1: one client fills the global 1,024 open sessions in 0.19 s. Add a per-source-address cap on open sessions (and on concurrent connections if cheap). An honest attester behind NAT must still work: choose limits with margin and document them. |
| DV-R07 | medium | protocol | Honest-boot false fail. `packaging/dashboard/tgos-status.service` takes its boot snapshot while plymouthd, a pre-drop CAP_SYS_RAWIO holder, still runs. Order it `After=plymouth-quit-wait.service`. Check that this cannot deadlock or delay boot when plymouth is absent or disabled, and add a packaging test. |
| M1 | low | bootpath | shim 16.1 logs MokPolicy into PCR 14 after MokListTrusted when the MokPolicy variable is set (`mok.c` `mok_state_variables`: `MOK_VARIABLE_LOG`, pcr 14). Accept it in the PCR 14 grammar at exactly that position, digest-bound, and only for allowlisted shim builds that log it. Prove it against the shim source, and with a genuine boot if feasible on a `fix4b-*` VM. |
| DV-R02 support | - | bootpath | Make sure the security-relevant classification in `ima_seal_params` covers every initcall that registers a sysctl TGOS measures or that EAC-5/6/7/8 depends on: kexec, the yama, kptr, dmesg and bpf sysctls, IOMMU init (`pci_iommu_init`, `intel_iommu_init`, `amd_iommu_init`...), TPM, IMA/EVM/integrity, LSM/lockdown, landlock and IPE. Check this against the TGOS kernel (System.map in the image) and Linux v7.3.5. |
| IMA mem | low | bootpath | Optional: `__slots__` on the IMA list entries (`eventlog/ima.py`) to lower per-entry memory. Prove the gain. |
| DS-2 | nit | bootpath (owns `tests/test_image_runtime.py` for this one change) | Make the bytecode-guard test self-cleaning and deterministic. |

## Rules

Same as round 4 (lead VMs off-limits, own verifier ports 8091-8095, `fix4b-*` throwaway VMs, one at a time per
agent). The genuine vectors keep their verdicts: `tgos-dev-protected` met_on_virtual_tpm, the other four (including
`fc45-mokmanager`) as round 4 left them. No honest configuration may start failing; say so in `false_fail_risks` if
one does on purpose. The full unit suite stays green.
