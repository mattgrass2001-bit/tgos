# E-255: the kernel build options that the checks take for granted ([D-126](../../../docs/decisions.md#d-126))

2026-12-16, in a cloud container, on `dev` at `a6f019d` (E-254 merged). UNIT. The real kernel configs were read from the
published images and the bases of the next build.

## What was missing

Most of the verifier's checks read the TPM-measured kernel command line. Each check passes on a word, but only a kernel
built with a matching feature acts on that word. A kernel built without the feature ignores the word without a sound:

| Check | Measured word | Build option the word needs |
|---|---|---|
| K-2 | `module.sig_enforce=1`, `lockdown=integrity` | `CONFIG_MODULE_SIG` |
| K-3 | `lockdown=integrity` | `CONFIG_SECURITY_LOCKDOWN_LSM`, and `CONFIG_SECURITY_LOCKDOWN_LSM_EARLY` |
| K-4 | `sysctl.kernel.kexec_load_disabled=1` | `CONFIG_SYSCTL` |
| K-5 | `lsm=...,bpf` | `CONFIG_BPF_LSM` |
| IO-1 | `intel_iommu=on`, `amd_iommu=force_isolation` | `CONFIG_INTEL_IOMMU`, `CONFIG_AMD_IOMMU` |
| K-8 (shown, not counted) | no `nokaslr` | `CONFIG_RANDOMIZE_BASE` |

- **K-3 and the early lockdown option.** K-3 does not ask for `lockdown` in `lsm=`. Only the early lockdown LSM is active
  whatever `lsm=` lists (`security/lockdown/lockdown.c` lines 164 to 167).
- **K-4 and `CONFIG_SYSCTL`.** In Linux 7.3, `proc_sysctl.c` applies the `sysctl.*` boot words, and it is built only with
  `CONFIG_SYSCTL` (`fs/proc/Makefile` line 32). `CONFIG_PROC_SYSCTL` is not in the 7.3 config.

[sources.txt](sources.txt) quotes those lines.

With one of these options different, the check would pass on a kernel that does not do what its line asks. Remote
attestation cannot see this: build options are not measured (threat model R14). Before this change, the image build
checked only `CONFIG_BPF_LSM` and `CONFIG_SECURITY_LOCKDOWN_LSM` (`image/build/gen-kargs.py`). `tools/bootfiles.py add`
checked none of them.

## The change

- `bootfiles.KERNEL_CONFIG_CHECKS` names each option, the value it must have, and the check that relies on it.
- `kernel_config_problems()` refuses a kernel whose config differs from the table. It runs on the same paths as E-254:
  - `check_image_root()` in the image build, section 8b;
  - `tools/bootfiles.py read` and `add`.
- `bootfiles.KERNEL_CONFIG_NOT_GATED` lists every other `CONFIG_` option that the code names, each with the reason it
  needs no gate. Most of these only make a check fail (fail closed), or a check asks for an explicit word, so the
  option's default does not count.
- `tests/test_kernel_build_facts.py` scans `src/tgos/` and `image/build/*.py`. It fails when a `CONFIG_` name in that
  code is in neither table, so a new assumption has to be sorted when it is written.

## Results

- [real-configs.txt](real-configs.txt): the full configs of 0.1.7 (7.3.5), 0.1.8 and both bases in `lab/bases.sh`
  (7.3.6, one file) give no problem.
- [tests-on-old-code.txt](tests-on-old-code.txt): `tests/test_kernel_build_facts.py` on `c74b1c2` (E-254). Of 31 tests,
  29 fail. The 2 that pass are controls.
- [planted-faults.txt](planted-faults.txt): 14 of 14 planted faults caught. They were written by
  [tools/gen_planted_faults.py](tools/gen_planted_faults.py) into [tools/planted_faults.py](tools/planted_faults.py).
- Whole suite: see E-255 in DEVELOPMENT.md.

## Independent review

[review/REPORT.md](review/REPORT.md) is the report of a separate reviewer. It was given the code, not this note. It checked
each entry against the Linux 7.3 source and found no wrong entry and no gap. It also judged the other candidates (for
example `STRICT_DEVMEM`, `MODULE_SIG_FORCE`, `KEXEC_*`, `IRQ_REMAP`, the `IOMMU_DEFAULT_*` options,
`LOCK_DOWN_KERNEL_FORCE_*` and `IMA_ARCH_POLICY`): none can make a check pass wrongly. Its points:

| # | Severity | Point | Done |
|---|---|---|---|
| RF-1 | low | Gating `CONFIG_IMA_DEFAULT_HASH="sha256"` is not needed. The seal reads the algorithm from the log and takes SHA-256, -384 or -512, so another default fails closed. Gating it would refuse a sha384 kernel for no reason | Moved to `KERNEL_CONFIG_NOT_GATED` with that reason |
| RF-2 | low | `image/build/gen-kargs.py` still handles a kernel without `LSM_EARLY` and checks two options again | Left as it is: `image/` belongs to the release work, and the duplicate check does no harm. The branch for a kernel without `LSM_EARLY` can no longer run |
| RF-3 | low | The scan covered only `src/tgos/`, and the build's `gen-kargs.py` names options too | The scan now also covers `image/build/*.py`; its three extra options have reasons. An assumption written without its `CONFIG_` name still escapes, and the code says so |
| RF-4 | low | K-8 is not counted | Its entry says "shown, not counted" |
| RF-5 | low | No records yet | D-126, E-255 and this file |
| RF-6 | low | The 7.3.5 config was run only against E-254's gate | [real-configs.txt](real-configs.txt) runs all four configs against this gate |
| RF-7 | info | A failure message named only one cause | It now names both |
