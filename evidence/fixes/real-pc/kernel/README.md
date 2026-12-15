# Kernel tables and command-line sweep for the 0.1.8 kernel 7.3.6-ogc4.1

Section **kernel** of the 0.1.8 brief. All VIRTUAL (QEMU/KVM in the lab, emulated VT-d and AMD-Vi, OVMF Secure Boot + swtpm for the
UEFI runs). Nothing here ran on real hardware or touched the PC. The goal: remake, for the new kernel, the three fixtures that exist for
7.3.5-ogc3.1 (early words, initcalls, parameter effects), compare the two kernels, and decide the one new command-line key systemd 262.2
reads (`virtio_mmio.device`).

## Kernels compared (SHA-256, VIRTUAL lab copies)

| file | 7.3.5-ogc3.1.fc45.x86_64 (0.1.7 base) | 7.3.6-ogc4.1.fc45.x86_64 (0.1.8 base) |
|---|---|---|
| vmlinuz | `4da7444c0b19515b5e0ba302d59e73cc2be5fb491fe803451df4f9d296354016` | `bdf8e89daa152f482a73aadff4878cf89fe05e6ceab6716de732fe0fe7381562` |
| vmlinux | `bf5888a727a02aa7c7f67bd851390d4965b4be188d15619f919d4c54cfadefdf` | `63576c942de0b51c5b73251cfa6e3b8e797cf89a3dd1e7570567c44d71c30657` |
| System.map | `8cddfc651c51aac073b6723945f4580f4a6f4030eccba4a2591be185feda3bd7` | `aad6a80274ec6aaac65e25f8ccf489750e50dfac0033fa7866b0ba3cf31229fe` |
| config | `5c6b6687231074734d833139efc5385138ffb6426d9fc336019ed557a1acbfae` | `c81f25ce06d2f142d20932c71a1eaa943b707181024c14b63a8e2be145f0d3f4` |

7.3.6 came from the 0.1.8 desktop base `ghcr.io/ublue-os/bazzite@sha256:c26449834016a830bd5531fdb96b100d709752b180012d941569bf778593a27f`;
7.3.5 from `@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d` (0.1.7). The base images were read with `podman image
mount`; nothing was installed.

## Tools (this directory)

- `tables.py` — the kernel tables from the kernel's own machine code: `params | early | initcalls | values | compare`. It reuses the round 4b/4c
  readers (`evidence/fixes/round4b/verdict/kernel_params.py`, `round4c/engineer/early_words_in_kernel.py`) so the method is the one the
  committed 7.3.5 fixtures were made with. Method proof and the 7.3.5 -> 7.3.6 diffs: `tables.log`.
- `probe.c` — PID 1 of the sweep: a freestanding static program (no libc, no busybox). It prints the state of every protection on the serial
  port and, on a virtio port, everything else that can show an effect (all sysctls, module parameters, CPU flags, PCI/IOMMU groups, memory map,
  keys, securityfs, kernel log) and tries what the protections forbid (unsigned module load, kexec, /dev/port, /proc/kcore, iopl, MSR write,
  unprivileged BPF, running a data page).
- `param_sweep.py` — boots a kernel once per word with TGOS's REAL protected line (what `image/build/gen-kargs.py` makes, as in E-058) plus that
  one word, on 8 small VMs at a time, and records what the kernel did. `--firmware efi` adds OVMF Secure Boot (the Universal Blue certificate in
  db) and a software TPM. It only records; `report.py` judges.
- `report.py` — judges the sweeps with the REAL policy (`cs.appraise`): writes the 7.3.6 parameter-effects fixture (`rejected` / `accepted:
  reason`), compares the two kernels, and checks the 7.3.5 run against the committed E-058 fixture. A word that loses a protection yet is not
  rejected and has no reason STOPS the run as a finding.
- `module_params.py` — every parameter of every loadable module of a base image, with the kernel's own flags (HW / UNSAFE), read from the `.ko`
  files. Used to find command-line-driven module parameters that take a physical address and are NOT HW-flagged (so lockdown does not refuse them).
- `virtio_mmio.sh` — boots a base image's own kernel + initramfs (its systemd, its modules) with the protected line plus words, with an ivshmem
  card standing in for memory behind a physical address, to show live what `virtio_mmio.device=` does.

## Results

### 1. The three fixtures for 7.3.6 (`tests/fixtures/kernel/`, names sort after the 7.3.5 ones so existing tests keep reading 7.3.5)

- `early-words-7.3.6-ogc4.1.fc45.x86_64.tsv` — 42 rows, **identical** to 7.3.5 (same x86 words outside the parameter tables; K-6 covers them unchanged).
- `initcalls-7.3.6-ogc4.1.fc45.x86_64.tsv` — 991 rows; the only name change from 7.3.5 is `dquot` `dquot_init` -> `init_fs_dquot_sysctls`
  (a quota sysctl registration, not referenced by any policy); the rest is source-line churn. All 34 initcalls that `src/tgos/policy/measured.py`
  pins by name are still present, so its blacklist detection needs no change.
- `param-effects-7.3.6-ogc4.1.fc45.x86_64.tsv` — 151 words (82 rejected on the protected line, 69 accepted-with-reason), from the bios sweeps of
  both IOMMU types judged by `report.py` with the real policy. It lists more words than the committed 7.3.5 fixture because the probe reads more
  protection states; `report.py validate` confirmed this run agrees with the committed E-058 7.3.5 fixture on rejected/accepted for all 101/101 of
  its words (the 54 extra words this richer probe flags are all accepted-with-reason). The run log is `report.log`.

### 2. 7.3.5 vs 7.3.6 (`tables.log`, `compare-7.3.5-ogc3.1.fc45.x86_64-7.3.6-ogc4.1.fc45.x86_64.txt`)

The method was checked first: `tables.py` regenerates the committed 7.3.5 early-words fixture byte-for-byte and the initcalls fixture identically
(only the generated-by header line differs). Then, 7.3.5 -> 7.3.6:

- **Parameter tables:** 992 parameters, every name and handler identical; the only change is `nvme.quirks`, which moved from level -1 to level 6.
  `nvme.quirks=` is not a protection-relevant word (not in K-6's `DANGEROUS`, not a physical-address word) and `nvme` is a module not loaded in the
  bare-kernel sweep, so neither the policy nor the sweep sees any difference; the level only changes WHEN the parameter would be applied.
- **Handler code:** changed in only three handlers: `init=` and `rdinit=` (the stale-argument clearing loop bound rose 0x20 -> 0x21, one more word
  cleared) and `reserve_mem=` (a new page-alignment check with a message). None of the three is a word whose EFFECT K-6 reads: `init=`/`rdinit=`
  are counted whatever their handler does, and `reserve_mem=` is reviewed-harmless.
- **Protection sweep:** across 4805 words on both IOMMU types, exactly ONE word's recorded effect differs between the two kernels, and it is not a
  protection: `tcp_cubic.bic_scale=0` panics 7.3.5 (a divide-by-zero in `cubictcp_register`, so it never reaches the probe) but 7.3.6 rejects the value
  (`invalid beta 717 or bic_scale 0`) and boots - an upstream robustness fix, no Epic protection involved (`tcp_cubic-bic_scale.txt`). Every other word
  changes the same protection states with the same `met`/`not_met` verdict on both kernels, and no word is present for only one kernel. The full
  per-word comparison is the compare file.

### 3. `virtio_mmio.device` — systemd 262.2's one new command-line key (K-6 now counts it)

systemd 262.2 (the 0.1.8 base) reads one command-line key that 262.1 (0.1.7) did not: `virtio_mmio.device`. This was confirmed by diffing the
command-line-key string constants of both bases' `systemd`/`libsystemd-*` binaries: the ONLY addition is `virtio_mmio.device`; `dracut-111-5`,
`ostree-2026.4-1`, `bootc-1.17.1-1` and `kmod-34.2-6` are the same build in both bases, so their keys are unchanged. (`us/` holds the binaries and
the key diff.)

What it does (`virtio_mmio.sh`, VIRTUAL): `virtio_mmio.device=<size>@<address>:<irq>[:<id>]` makes the kernel register a platform device at
`<address>`, map it (`ioremap`), read the magic value and set up a DMA-capable virtio device there (`drivers/virtio/virtio_mmio.c vm_cmdline_set`,
CONFIG_VIRTIO_MMIO_CMDLINE_DEVICES=y). Live on the 0.1.8 base: with a virtio header behind the address the driver bound and set up the device; with
plain data it reported "Wrong magic value"; against System RAM or a reserved range `request_mem_region` refused it (EBUSY) — so it cannot map over
kernel RAM, only an MMIO hole or a device BAR.

**Decision: K-6 counts it** (`log_address_findings` in `src/tgos/policy/cmdline.py`), in the "maps a physical memory address given on the command
line" class, for three reasons:
1. On the 0.1.8 base systemd 262.2 loads the `virtio_mmio` module by itself when the word is on the line (`has_virtio_mmio` -> `kmod_table`), so the
   word acts during the measured boot. On 0.1.7 the module stayed unloaded unless root loaded it.
2. The value's parser is NOT `module_param_hw`, so `lockdown=integrity` does not refuse it (LOCKDOWN_MODULE_PARAMETERS only gates HWPARAM
   parameters). Contrast `ramoops.mem_address`, which IS HW-flagged and so is refused — `module_params.py` shows the flags.
3. It is a DMA-capable device at an address root chose, on the line the attestation covers. The protected entry carries no such word; K-6 reads the
   measured line, like every other word it judges. Root could also load the module at runtime, but so is true of many K-6 words — the measured line
   is what the verifier sees.

`module_params.py` also compared all loadable-module parameters between the bases: one new module (`hid_logitech_dd`, a wheel driver) with new
parameters, and the physical-address-taking parameters that carry no HW flag (listed in `modparams-*.tsv`). None other than `virtio_mmio.device` is
auto-loaded by the new base's systemd, so only it acts on the measured line without root first loading its module.

### 4. Other 7.3.5 mentions

Grep of `src`, `tests`, `data`: the files this section owns (`cmdline.py`, the two test files, the fixtures) carry the new kernel or are
version-agnostic by design (final review FR-1: no policy decision depends on the kernel version, and the tables were re-verified identical). The
mentions in files this section does NOT own are in the result's `needs`.

## Notes and limits (honest)

- **Emulated AMD-Vi interrupt remapping.** This kernel starts interrupt remapping on the emulated AMD IOMMU only if the PCI device at 00:14.0 (where
  AMD boards have their southbridge) is an SMBus controller or ISA bridge — otherwise `early_amd_iommu_init` logs "No southbridge IOAPIC found" and
  disables it (it reads that device's PCI class with `read_pci_config_16` and compares with 0xc05/0x601). E-044 and E-058 could not see on AMD which
  words switch remapping off. The sweep gives the AMD VM an `igd-passthrough-isa-bridge` at 00:14.0, so interrupt remapping is up and such words show.
- **test_suspend.** The parallel sweep recorded `test_suspend` reverting kexec/kptr_restrict once; a clean isolated boot shows no protection change
  and a whole command line (`test_suspend-oneboot.txt`). It is a suspend/resume self-test; the sweep misread one resume. Left out of the fixture.
- **User-space keys for 0.1.8.** `tests/fixtures/kernel/userspace-keys-tgos-0.1.8.tsv` is the 0.1.1 fixture plus the verified systemd 262.1->262.2
  delta (exactly `+virtio_mmio.device`). A full re-run of `userspace_keys.sh` against a BUILT TGOS 0.1.8 image (its own units) belongs to the image
  owner; no 0.1.8 TGOS image was built in this section.
- **UEFI / Secure Boot / TPM sweep (`--firmware efi`) - trialed, not folded in.** The sweep the brief asks for (task 1) is emulated VT-d and AMD-Vi;
  that is the four bios sweeps, and the committed fixture, the comparison and the E-058 validation are all built from them (this matches E-058's own
  SeaBIOS methodology; Secure Boot / TPM / IMA-measured state is `measured.py`'s domain and is judged on the real line there). The efi profile (OVMF
  Secure Boot with the Universal Blue `db` certificate plus a software TPM) was trialed and works end to end; a full efi sweep of both kernels was
  started but stopped so the lab is left free with no VM of this section running. The profile stays in `param_sweep.py` for a follow-up.
- The two completeness guards added to `tests/test_policy_honesty.py` were checked to actually bite: calling the param-effects guard on a mutated copy
  of the 7.3.6 fixture (an accepted word flipped to `rejected`, and a reason blanked) made it fail both ways, while the real fixture passes.
- The raw sweep JSON (about 17 MB each) stays in the lab scratch, not in the repository; `report.py` digests it into the fixture and the small
  comparison file.
