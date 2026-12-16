# Review of E-255 (D-126), commit 4686be4 on top of c74b1c2

Tests: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_kernel_build_facts.py tests/test_kernel_config_gate.py tests/test_boot_files.py` -> 142 passed.
Kernel source read: Linux v7.3 `fs/proc/Makefile`, `fs/proc/Kconfig`, `security/lockdown/{lockdown.c,Kconfig}`, `kernel/module/signing.c`. Nothing downloaded was run.

Verdict: no gap found that lets a check PASS wrongly. No wrong table entry. Findings are low severity.

## Entries checked and confirmed

- CONFIG_SYSCTL: `fs/proc/Makefile:32` is `proc-$(CONFIG_SYSCTL) += proc_sysctl.o`. `fs/proc/Kconfig:83-85` makes SYSCTL `depends on PROC_FS` (prompt only `if EXPERT`). So SYSCTL=y implies PROC_FS=y and the gate is complete for K-4. No separate PROC_FS entry is needed.
- CONFIG_MODULE_SIG: `kernel/module/signing.c:22-23` defines `sig_enforce` (the `module.sig_enforce` word), and `:119-125` rejects unsigned modules (sig_enforce, then `security_locked_down(LOCKDOWN_MODULE_SIGNATURE)`). Both K-2 words need MODULE_SIG. Correct. Note `security/lockdown/Kconfig` has `select MODULE_SIG if MODULES` under SECURITY_LOCKDOWN_LSM, so the MODULE_SIG entry is implied whenever LOCKDOWN_LSM=y (redundant but harmless).
- CONFIG_SECURITY_LOCKDOWN_LSM_EARLY: `lockdown.c:164-167` uses `DEFINE_EARLY_LSM` only with it, otherwise `DEFINE_LSM` (needs "lockdown" in `lsm=`). `lockdown_hooks` are added in `lockdown_lsm_init`, and `lockdown_param()` (`:53`) only sets the level. Claim true. K-3 does not ask for `lockdown` in `lsm=`, so the gate is right.
- INTEL_IOMMU, AMD_IOMMU, BPF_LSM, RANDOMIZE_BASE: bool options, no renames in 7.3 to my knowledge, and they match the real fixture.
- Every option in KERNEL_CONFIG_CHECKS is a bool except IMA_DEFAULT_HASH (string), so the "=m where y is required" false refusal cannot happen for any of them.
- NOT_GATED reasons for IMA, IMA_MEASURE_PCR_IDX, TCG_TIS, TCG_CRB hold: `src/tgos/eventlog/ima.py` `check_boot_aggregate()` returns SEAL_MISSING when the first entry is not in PCR 10, is not named boot_aggregate, has a non-SHA-2 digest, or no prefix reproduces the TPM's PCR 10. Fail closed, as claimed.

## Findings

### RF-1 (low) IMA_DEFAULT_HASH gate is redundant with the log-derived seal and stricter than the seal
- `src/tgos/policy/bootfiles.py` KERNEL_CONFIG_CHECKS wants exactly `"sha256"`. `src/tgos/eventlog/ima.py` (`SEAL_ALGORITHMS`, line 46, and `check_boot_aggregate`) accepts sha256, sha384 and sha512 and decides from the measured boot_aggregate itself. A sha1 default (or the legacy `ima` template, `d` field) is already SEAL_MISSING from the log.
- So: (a) the gate only protects the *wording* in `measured.py` seal_params (an invalid `ima_hash=` is "no effect") and cannot let MB-2 pass wrongly; (b) a future Bazzite kernel with default sha384/sha512 would be refused although the seal works. Fix: say in the table's reason that it is defense in depth and that sha384/sha512 would also be fine, or accept `IMA_SEAL_HASHES` (a set of values) instead of one string.
- Related, not gated and not in NOT_GATED because the scan never sees the name: CONFIG_IMA_DEFAULT_TEMPLATE / IMA_NG_TEMPLATE. Same fail-closed reason (legacy `ima` template gives a sha1 `d` field). Worth one sentence in NOT_GATED if the scan is widened (RF-3).

### RF-2 (low) Gate is stricter than image/build/gen-kargs.py for LSM_EARLY; dead branch and stale text
- `image/build/gen-kargs.py:56-60` supports a kernel with `SECURITY_LOCKDOWN_LSM_EARLY` unset: it prepends `lockdown` to `lsm=` and notes "required for lockdown= to work". The new gate refuses such a kernel before that point, so the branch can never run in an image build, and the module docstring (lines 9-11) still describes it as handled. Not a security problem (refusing is the safe side; the Kconfig help of SECURITY_LOCKDOWN_LSM_EARLY says early lockdown is needed for parameters parsed before the LSMs start), but the two places now disagree. Fix: either delete the non-early branch or note that the gate refuses it.
- gen-kargs.py also duplicates the BPF_LSM and LOCKDOWN_LSM checks (`:46-49`). Two homes for one fact.

### RF-3 (low) The source scan covers only `src/tgos/**/*.py`
- `tests/test_kernel_build_facts.py:84-86` (`SCANNED`). `image/build/gen-kargs.py` names CONFIG_BPF_LSM, CONFIG_SECURITY_LOCKDOWN_LSM, CONFIG_SECURITY_LOCKDOWN_LSM_EARLY and CONFIG_LSM and is a consumer that takes options for granted, but nothing keeps it in step. A new assumption in `image/`, `tools/`, `lab/` or `data/` escapes. Fix: scan `image/build/*.py` and `tools/*.py` too (and put CONFIG_LSM in the table of reasons: it is also read by gen-kargs, so the NOT_GATED text "only local status reads the running kernel's default list" is incomplete; the image build also reads it and exits when empty).
- A name built with concatenation or an f-string (`"CONFIG_" + x`, `f"CONFIG_{x}"`) is invisible to the regex `(?<![A-Za-z0-9_])CONFIG_[A-Z0-9_]+`. Prose assumptions without the `CONFIG_` prefix also escape ("AF_ALG built in" at `measured.py:1484`, "the TGOS kernel has no GART driver"). The scan is a net for names, not for assumptions. Accept, but say so in the test docstring.

### RF-4 (low) K-8 is not a counted check, yet it is listed as a gate reason
- `checks.py:1755` keeps K-8 informational (not in VERDICT_CHECKS). Gating RANDOMIZE_BASE for it refuses a kernel without KASLR in every image build, which is a stronger rule than the verdict needs. Not wrong (Fedora has it), but the table's own claim ("a check's PASS") is only true for the counted checks. Either keep and say "informational" or drop it.

### RF-5 (low, process) Records not yet written
- `D-126` and `E-255` appear only in code, tests and evidence; `docs/decisions.md` and `DEVELOPMENT.md` section 4 have no D-126 / E-255 row, and docs/status.md, docs/threat-model.md (it names R14, "CONFIG_BPF_LSM is a build option no measurement shows") and the E-254 row still say the gate covers only D-125 options. CLAUDE.md requires the record. Also the D-125 comment block in `bootfiles.py:497` still says only the D-125 options are checked.

### RF-6 (low) Existing list entries are not re-gated
- `data/reference/boot-files.json` already lists the 7.3.5 (0.1.7) and 7.3.6 kernels. The new fixture holds only the 7.3.6 lines. `evidence/fixes/ki150/gate/real-configs.txt` shows the 7.3.5 config passed the E-254 gate only; there is no run of the D-126 table on the 0.1.7 config (the 7.3.6 file is shown with sha c81f25ce...). If 0.1.7 is still a supported release, run `kernel_config_file_problems()` on its config and record it, since the gate now makes a claim about the kernels that the verifier already trusts.

### RF-7 (info) Test notes
- `test_the_table_names_these_options_and_checks` duplicates the table (CHECKS) so a change needs two edits. That is intended (planted fault 1-9 catch "not gated"), fine.
- `test_every_reason_not_to_gate_names_an_option_the_code_names` prints only `stale` in the failure message, although the second half of the assert (overlap with CHECKS) can be what failed. Cosmetic.
- The planted-fault run (14/14) shows each fault is caught by the table-equality test first; faults 10-12 cover the parse path. The per-option behavior tests (3 changes x 9 options) are what actually prove each gate, and they pass for the right reason (they filter for the key and the "(D-126)" suffix).

## Candidates judged (missing entries)

| Option | Verdict |
|---|---|
| STRICT_DEVMEM, IO_STRICT_DEVMEM | Does not matter: K-3's lockdown=integrity blocks /dev/mem (LOCKDOWN_DEV_MEM) once the lockdown LSM is active, which the gate ensures. No check asks for these. |
| MODULE_SIG_FORCE | Does not matter: the measured `module.sig_enforce=1` / lockdown supply the effect (`signing.c:22`). |
| MODULE_SIG_ALL, MODULES | Does not matter for a PASS. SIG_ALL only affects build signing (unsigned modules fail to load: availability). MODULES is implied by MODULE_SIG. |
| KEXEC_FILE, KEXEC_SIG, KEXEC_CORE | Does not matter: K-4's word only disables kexec; without KEXEC_CORE the sysctl is absent and kexec does not exist. |
| IOMMU_API, IRQ_REMAP, DMAR_TABLE, IOMMU_DMA | Implied by INTEL_IOMMU/AMD_IOMMU Kconfig; IRQ_REMAP does not affect DMA translation. Does not matter. |
| INTEL_IOMMU_DEFAULT_ON, IOMMU_DEFAULT_PASSTHROUGH / DMA_STRICT / DMA_LAZY | Does not matter: IO-1 requires explicit `intel_iommu=on`, `iommu.passthrough=0` (and the protected line adds `iommu.strict=1`). |
| SECURITY | Implied (LOCKDOWN_LSM `depends on SECURITY`). |
| LOCK_DOWN_KERNEL_FORCE_* | Only raises lockdown; cannot make K-3 pass wrongly (K-3 reads the word). |
| IMA_ARCH_POLICY | Does not matter for boot_aggregate/seal. |
| BOOT_CONFIG_FORCE | Already judged "only reads the measured initrd" (tests/test_kernel_config_gate.py:83). Consistent. |
| PM-2 sysctl features (SECURITY_YAMA, PERF_EVENTS, BPF_SYSCALL, PRINTK) | PM-2 uses attester-reported runtime values, so an absent sysctl fails or is unknown there; not a word-only PASS. Not a gap, but note K-4 itself passes with `rt.kexec_load_disabled in (1, None)` (`checks.py:1332`), which is why the KEXEC_CORE reasoning above matters. |

## Items in NOT_GATED checked

LSM, IMA, IMA_MEASURE_PCR_IDX, TCG_TIS, TCG_CRB: true (see above; LSM text incomplete, RF-3). IMA_INIT_LATE_SYNC, KALLSYMS (blacklist matching by `%pS` name only takes effects away), CRASH_DUMP (`is_kdump_kernel()` needs it), X86_ACPI_CPUFREQ, CRYPTO_USER_API_AEAD, KGDB, VIRTIO_MMIO_CMDLINE_DEVICES, GART_IOMMU: reasons are true as stated. No gap found.
