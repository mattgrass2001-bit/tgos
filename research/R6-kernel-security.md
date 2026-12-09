# R6 - Linux kernel security mechanisms for anti-cheat integrity

Researcher: R6. Date: 2026-12-01. Scope: mainline Linux as of late 2026 (master = 7.4-rc5), plus Fedora 43/44/45, Bazzite 45 (OGC kernel) and Ubuntu 26.04 LTS defaults, measured against Epic's Easy Anti-Cheat (EAC) Linux v2 requirements ([Epic, 2026-10-14](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).

Conventions:
- "[src]" means read in primary source code or documentation. "[analysis]" means my inference from that source, not tested on hardware. "[secondary]" means news, blog or forum. "[unverified]" means from memory or not re-checked.
- Mainline files were fetched from `torvalds/linux` `master` on 2026-12-01; its Makefile reads `7.4-rc5` ([Makefile](https://raw.githubusercontent.com/torvalds/linux/master/Makefile)). Pin to tag `v7.4-rc5` when re-checking.
- Categories: **technical_incompatibility**, **platform_security_deficiency**, **publisher_authorization** (as defined in the task).

---

## Summary

- **Versions (2026-12-01).** Mainline is 7.4-rc5, stable 7.3.7, longterm 6.18.66 / 6.12.120 ([kernel.org releases.json](https://www.kernel.org/releases.json)). The Fedora 43, 44 and 45 dist-git branches are all at kernel 7.3.7, with byte-identical x86_64 configs; rawhide is 7.4.0-rc5 ([Fedora kernel.spec f45](https://src.fedoraproject.org/rpms/kernel/raw/f45/f/kernel.spec), [config f45](https://src.fedoraproject.org/rpms/kernel/raw/f45/f/kernel-x86_64-fedora.config)). Ubuntu 26.04 ships Linux 7.0 (7.0.0-46.46 in -proposed on 2026-11-27) ([resolute changelog](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/changelog?h=master-next)). Bazzite uses the Open Gaming Collective (OGC) kernel, latest tag v7.3.6-ogc3, built on Fedora's own config ([Bazzite README](https://raw.githubusercontent.com/ublue-os/bazzite/main/README.md), [OGC tags](https://api.github.com/repos/OpenGamingCollective/linux/tags?per_page=30)).
- **Lockdown (EAC req. 6).** Mainline has no automatic lockdown under Secure Boot. Fedora (`CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT=y`) and Ubuntu (`CONFIG_LOCK_DOWN_IN_SECURE_BOOT=y`) carry downstream patches that force *integrity* mode when booted with Secure Boot. The OGC/Bazzite kernel tree has no such patch, so lockdown stays `none` unless `lockdown=` is on the command line [src]. EAC wants lockdown "explicitly enabled at boot"; CachyOS says EAC checks the kernel command line [secondary], so all three distros need `lockdown=integrity` in the gaming boot entry.
- **Integrity mode leaves real gaps** [src]. It does not block `/proc/kcore` (root with `CAP_SYS_RAWIO` can read all RAM through the kernel direct map), kprobes, tracefs, uprobes, most of perf, or BPF helpers that read *other processes'* memory (`bpf_probe_read_user`, `bpf_copy_from_user_task`). Confidentiality mode closes some of these, but it also removes `bpf_probe_read_kernel`, which common eBPF code (libbpf `BPF_CORE_READ`) depends on. That is a plausible reason EAC asks for integrity rather than confidentiality [analysis].
- **BPF can rewrite LSM verdicts** [src]. The verifier lets `fmod_ret` programs attach to any kernel function whose name starts with `security_` (`check_attach_modify_return`). Lockdown does not gate this. A root process that can load BPF tracing programs could therefore alter the results of LSM checks, including those EAC's BPF LSM contributes to. The anti-cheat, or TGOS, must control who may load BPF while a protected game runs.
- **BPF LSM (EAC req. 8).** Active by default on Fedora and Bazzite (`bpf` is in `CONFIG_LSM`). Ubuntu 26.04 shipped *without* it: 7.0.0-14/15 through 7.0.0-38 used `landlock,lockdown,yama,integrity,apparmor`. Ubuntu appended `bpf` in 7.0.0-39.39 (changelog 2026-09-24, [LP #2166235](https://api.launchpad.net/1.0/bugs/2166235)). That bug also documents a trap: if `bpf` is not an active LSM, BPF LSM programs still load and attach without error but are never called. So checks must read `/sys/kernel/security/lsm`, not rely on a successful attach.
- **kexec (EAC req. 7).** `sysctl.kernel.kexec_load_disabled=1` on the command line works. `sysctl.*` boot parameters exist since v5.8, and are applied by `do_sysctl_args()` after all initcalls. kexec registers its sysctls in a `late_initcall`, so they already exist at that point [src]. The toggle is one-way and also blocks crash-kernel (kdump) loading.
- **Why kexec must be off even under lockdown** [src + analysis]. Lockdown only forces signature checks on `kexec_file_load`. Those checks fall back to the *platform* keyring, which holds UEFI `db` certificates, and EAC explicitly lets users put their own keys in `db`. Any validly signed kernel can also be kexec'd with a weaker command line, while the TPM PCRs still describe the original boot.
- **Module signing (EAC req. 1).** None of the three distros sets `CONFIG_MODULE_SIG_FORCE`. Under Secure Boot, enforcement comes from lockdown and from the IMA architecture policy (`CONFIG_IMA_ARCH_POLICY=y` calls `set_module_sig_enforced()`) [src]. Modules are checked against `.secondary_trusted_keys`, which links the `.machine` (MOK) keyring. That is why every enrolled MOK must be well-known. Fedora admits only CA-type MOKs into `.machine` (`INTEGRITY_CA_MACHINE_KEYRING(_MAX)=y`). Ubuntu admits all MOKs. OGC/Bazzite explicitly turns the CA restriction off so its Universal Blue MOK can sign drivers ([OGC config](https://github.com/OpenGamingCollective/kernel-packages/tree/main/config)).
- **IOMMU (EAC req. 5).** Ubuntu enables Intel VT-d by default; Fedora and Bazzite do not (`CONFIG_INTEL_IOMMU_DEFAULT_ON` unset). AMD-Vi is on by default everywhere when firmware enables it. All three use lazy (`DMA-FQ`) translated domains. Three pitfalls [src]:
  1. On Intel with the IOMMU off by default and firmware "platform opt-in" set, Linux force-enables VT-d but puts every non-external device in an *identity* (passthrough) domain. The dmesg "Default domain type: Translated" line is printed before this happens.
  2. The integrated GPU in AMD APUs is always given an identity domain by quirk.
  3. Root can switch any unbound device's IOMMU group to `identity` at runtime through sysfs; this is not lockdown-gated.
  Correct verification reads `/sys/kernel/iommu_groups/*/type`.
- **Memory-access hooks** [src]. `ptrace` attach, `/proc/<pid>/mem`, `process_vm_readv/writev` and `pidfd_getfd` all go through `security_ptrace_access_check` (ATTACH mode), so a BPF LSM can deny them even for root. Gaps:
  - threads of the same process are exempt before any LSM is consulted (in-process injection is invisible);
  - checks happen at open/attach time (pre-existing fds and tracers survive);
  - BPF helpers and `/proc/kcore` bypass the ptrace hook entirely;
  - under Wine, `wineserver` itself performs cross-process memory access (PTRACE_ATTACH/PEEKDATA/POKEDATA, `process_vm_readv`) on behalf of Windows processes ([Wine server/ptrace.c](https://gitlab.winehq.org/wine/wine/-/raw/master/server/ptrace.c)).
- **BPF provenance.** Signed BPF programs are in mainline since 6.18 ([LWN](https://lwn.net/Articles/1040203/)). Mainline docs describe a signature verdict that LSMs can enforce, and a sealed-by-default `.bpf` keyring ([signing.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/bpf/signing.rst)). No distro enforces signed BPF. The Hornet LSM was refused by Linus in June 2026 and is not in mainline ([LSM thread mirror](https://ratatoskr.run/linux-security-module/2026/06/17086264/t), secondary mirror of the mailing list).
- **Yama.** Ubuntu defaults to `ptrace_scope=1` ([procps 55-ptrace.conf](https://git.launchpad.net/ubuntu/+source/procps/plain/debian/sysctl.d/55-ptrace.conf?h=ubuntu/resolute)). Fedora ≤44 defaults to 0. Fedora 45 changed to 1 unless the opt-in `yama-ptrace-enable` package is installed, which debugger packages pull in ([Fedora Change](https://fedoraproject.org/wiki/Changes/Restrict_ptrace_by_default)). Wine depends on `PR_SET_PTRACER` under scope 1, so scopes 2 and 3 probably break wineserver [analysis].

---

## Findings

### F0. Baseline: kernels in scope

| Item | Value (2026-12-01) | Source |
|---|---|---|
| Mainline | 7.4-rc5 (2026-11-29) | [releases.json](https://www.kernel.org/releases.json), [Makefile](https://raw.githubusercontent.com/torvalds/linux/master/Makefile) |
| Stable / longterm | 7.3.7; 6.18.66, 6.12.120, 6.6.163, 6.1.193 (5.15 and 5.10 flagged EOL) | [releases.json](https://www.kernel.org/releases.json) |
| Fedora 43/44/45 | 7.3.7 (`pkgrelease` 100/200/300); x86_64 configs byte-identical | [spec f45](https://src.fedoraproject.org/rpms/kernel/raw/f45/f/kernel.spec), configs [f45](https://src.fedoraproject.org/rpms/kernel/raw/f45/f/kernel-x86_64-fedora.config) / [f44](https://src.fedoraproject.org/rpms/kernel/raw/f44/f/kernel-x86_64-fedora.config) / [f43](https://src.fedoraproject.org/rpms/kernel/raw/f43/f/kernel-x86_64-fedora.config) |
| Fedora rawhide | 7.4.0-rc5 | [spec rawhide](https://src.fedoraproject.org/rpms/kernel/raw/rawhide/f/kernel.spec) |
| Ubuntu 26.04 "resolute" | Linux 7.0; 7.0.0-46.46 in -proposed (2026-11-27) | [changelog](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/changelog?h=master-next) |
| Bazzite 45 | OGC kernel: 7.2.15 at Bazzite 45 launch (6.18.60 on NVIDIA LTS images); 7.3.1 entered testing then. OGC tags go up to v7.3.6-ogc3; the 7.3 version on Bazzite stable was not checked directly | [Bazzite 45 post](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702), [OGC tags](https://api.github.com/repos/OpenGamingCollective/linux/tags?per_page=30) |
| OGC build | Fedora's own `kernel-core` config for fc43/fc44/fc45 as base, plus OGC set/unset overlays | [OGC fedora.yaml](https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/.github/workflows/fedora.yaml), [OGC config](https://github.com/OpenGamingCollective/kernel-packages/tree/main/config) |

Access note: `src.fedoraproject.org` raw files sit behind an Anubis bot challenge for browser user agents. A plain `curl/8.x` user agent was served the files.

### F1. Lockdown LSM

#### F1.1 Mechanism, parameters, runtime interface

- **Kconfig** ([lockdown/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/security/lockdown/Kconfig)):
  - `CONFIG_SECURITY_LOCKDOWN_LSM` (selects `MODULE_SIG` if modules are enabled).
  - `CONFIG_SECURITY_LOCKDOWN_LSM_EARLY`: "lockdown will unconditionally be called before any other LSMs".
  - Build-time default choice: `LOCK_DOWN_KERNEL_FORCE_NONE`, `_INTEGRITY` or `_CONFIDENTIALITY`.
- **Boot parameter** `lockdown={integrity|confidentiality}` is an early parameter ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt), [lockdown.c](https://raw.githubusercontent.com/torvalds/linux/master/security/lockdown/lockdown.c)).
- **One-way levels.** `lock_kernel_down()` returns `-EPERM` if the current level is already greater than or equal to the request. The level can therefore only rise during a boot ([lockdown.c](https://raw.githubusercontent.com/torvalds/linux/master/security/lockdown/lockdown.c)).
- **Runtime interface.** `/sys/kernel/security/lockdown` (securityfs, mode 0644):
  - reading prints e.g. `none [integrity] confidentiality`;
  - writing `integrity` or `confidentiality` can only raise the level ([lockdown.c](https://raw.githubusercontent.com/torvalds/linux/master/security/lockdown/lockdown.c)).
- **Logging.**
  - The kernel logs where lockdown came from: "Kernel is locked down from" plus `command line`, `Kernel configuration`, `securityfs`, or the distro string `EFI Secure Boot mode`.
  - Each denial logs "Lockdown: <comm>: <reason> is restricted" (rate-limited) ([lockdown.c](https://raw.githubusercontent.com/torvalds/linux/master/security/lockdown/lockdown.c)).
  - The source string lets a verifier tell an *explicit* command-line lockdown from an automatic one [analysis].
- **Early LSM.**
  - Early LSMs are always enabled, whatever `lsm=` says (`early_security_init()` calls `lsm_enabled_set(lsm, true)`) ([lsm_init.c](https://raw.githubusercontent.com/torvalds/linux/master/security/lsm_init.c)).
  - With `LSM_EARLY=y`, `lockdown` appears first in `/sys/kernel/security/lsm` ([LSM index.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/index.rst)).
  - The man page says `lsm=` "must contain the string lockdown" ([kernel_lockdown(7)](https://man7.org/linux/man-pages/man7/kernel_lockdown.7.html)). That is only true for non-early builds.
  - If lockdown is *not* early and an `lsm=` list omits it, a `lockdown=` token would be present but ineffective [analysis from lsm_init.c].
- **History.** Lockdown has been in mainline since v5.4. Commit `000d388ed3bb` is contained in v5.4 and not in v5.3 ([GitHub compare v5.3...000d388ed3bb](https://api.github.com/repos/torvalds/linux/compare/v5.3...000d388ed3bb)).

#### F1.2 Exact list of restricted operations (mainline 7.4-rc5)

Lockdown reasons are ordered in `enum lockdown_reason` ([security.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h)). Integrity mode denies every reason below `LOCKDOWN_INTEGRITY_MAX`. Confidentiality mode denies everything below `LOCKDOWN_CONFIDENTIALITY_MAX`. The strings are from `lockdown_reasons[]` ([security.c](https://raw.githubusercontent.com/torvalds/linux/master/security/security.c)). Enforcement points were checked where noted.

| Mode | Reason (string) | What is blocked (call site checked) |
|---|---|---|
| integrity | `MODULE_SIGNATURE` "unsigned module loading" | Unsigned or unknown-key modules when `sig_enforce` is off ([module/signing.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/signing.c)) |
| integrity | `DEV_MEM` "/dev/mem,kmem,port" | Opening `/dev/mem` and `/dev/port` (also needs `CAP_SYS_RAWIO`). The code moved to `mm/char-mem.c` in Sept 2026 ([char-mem.c](https://raw.githubusercontent.com/torvalds/linux/master/mm/char-mem.c), [move commit 9ee6e52616a3](https://api.github.com/repos/torvalds/linux/commits?path=drivers/char/mem.c&per_page=2)) |
| integrity | `EFI_TEST` "/dev/efi_test access" | EFI runtime-services test driver |
| integrity | `KEXEC` "kexec of unsigned images" | All of `kexec_load`. `kexec_file_load` is blocked only when its signature check fails and IMA cannot vouch for the image ([kexec.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec.c), [kexec_file.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_file.c)) |
| integrity | `HIBERNATION` "hibernation" | `hibernation_available()` returns false ([hibernate.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/power/hibernate.c)) |
| integrity | `PCI_ACCESS` "direct PCI access" | Several PCI sysfs config and resource paths ([pci-sysfs.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/pci/pci-sysfs.c)) |
| integrity | `IOPORT` "raw io port access" | `ioperm` and `iopl` ([ioport.c](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/ioport.c)) |
| integrity | `MSR` "raw MSR access" | MSR *writes* via `/dev/cpu/*/msr` and the WRMSR ioctl. Reads stay allowed ([msr.c](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/msr.c)) |
| integrity | `ACPI_TABLES`, `DEVICE_TREE`, `PCMCIA_CIS`, `TIOCSSERIAL`, `MMIOTRACE` | ACPI table override, custom methods and RSDP override; DT modification; CIS replacement; serial port reconfiguration; mmiotrace |
| integrity | `MODULE_PARAMETERS` "unsafe module parameters" | Hardware-address module parameters ([params.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/params.c)) |
| integrity | `DEBUGFS` "debugfs access" | Only files that are read-only and have no ioctl or mmap stay usable; attribute changes are refused ([debugfs/file.c](https://raw.githubusercontent.com/torvalds/linux/master/fs/debugfs/file.c), [debugfs/inode.c](https://raw.githubusercontent.com/torvalds/linux/master/fs/debugfs/inode.c)) |
| integrity | `BPF_WRITE_USER` "use of bpf to write user RAM" | `bpf_probe_write_user` helper unavailable ([bpf_trace.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/trace/bpf_trace.c)) |
| integrity | `DBG_WRITE_KERNEL`, `XMON_WR`, `RTAS_ERROR_INJECTION`, `XEN_USER_ACTIONS` | kgdb/kdb writes; powerpc xmon and RTAS; Xen guest user actions (new reason) |
| confidentiality | `KCORE` "/proc/kcore access" | `/proc/kcore` open ([kcore.c](https://raw.githubusercontent.com/torvalds/linux/master/fs/proc/kcore.c)) |
| confidentiality | `KPROBES` "use of kprobes" | Creating kprobe events ([trace_kprobe.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/trace/trace_kprobe.c)) |
| confidentiality | `BPF_READ_KERNEL` | `bpf_probe_read_kernel(_str)` and legacy `bpf_probe_read` unavailable ([helpers.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/helpers.c), [bpf_trace.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/trace/bpf_trace.c)) |
| confidentiality | `DBG_READ_KERNEL`, `XMON_RW`, `XFRM_SECRET` | kgdb/kdb reads; xmon; xfrm SA secrets |
| confidentiality | `PERF` "unsafe use of perf" | Only `PERF_SAMPLE_REGS_INTR` is gated ([events/core.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/events/core.c)) |
| confidentiality | `TRACEFS` "use of tracefs" | tracefs file access ([tracefs/inode.c](https://raw.githubusercontent.com/torvalds/linux/master/fs/tracefs/inode.c)) |

#### F1.3 What integrity mode does *not* stop (relevant to cheating)

1. **`/proc/kcore`.**
   - Open needs only `CAP_SYS_RAWIO` under integrity.
   - kcore exports all system RAM through the direct map (`walk_system_ram_range` builds `KCORE_RAM` entries) ([kcore.c](https://raw.githubusercontent.com/torvalds/linux/master/fs/proc/kcore.c)).
   - So root can read any process's physical pages, with page-table walking [analysis].
   - The forensics tool AVML tries `/proc/kcore` first ([AVML README](https://raw.githubusercontent.com/microsoft/avml/main/README.md)). AVML's note that lockdown stops it is only accurate for confidentiality mode, per the source above.
2. **kprobes, kretprobes, tracefs and uprobe events.** These are blocked only in confidentiality mode. Uprobe fetch-args can read user memory of the traced process [analysis].
3. **BPF reads of other processes' memory.**
   - `bpf_probe_read_user`, `bpf_copy_from_user_task` and the dynptr variants are not lockdown-gated.
   - `bpf_copy_from_user_task` calls `get_task_mm()` and reads through `access_process_vm` with no ptrace check ([helpers.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/helpers.c)).
4. **BPF that changes kernel behaviour.**
   - `bpf_override_return` is gated only by `CONFIG_BPF_KPROBE_OVERRIDE`, not by lockdown ([bpf_trace.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/trace/bpf_trace.c)). It is `y` on Ubuntu 26.04 and not set on Fedora.
   - `fmod_ret` (BPF_MODIFY_RETURN) may attach to error-injection functions *and to any function named `security_*`* ([verifier.c `check_attach_modify_return`](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/verifier.c)).
   - `security_locked_down()` itself is an ordinary exported function ([security.c](https://raw.githubusercontent.com/torvalds/linux/master/security/security.c)).
   - [analysis, untested] A root `fmod_ret` program on `security_ptrace_access_check`, `security_file_open`, `security_bpf_prog_load` or even `security_locked_down` could force an "allow" result. This must be tested on a locked-down kernel before relying on it either way.
5. **Most of perf.** Only `PERF_SAMPLE_REGS_INTR` needs confidentiality. `perf_event_paranoid` still applies.
6. **Signed modules.** Any module signed by a trusted key runs with full kernel privilege. Lockdown judges provenance, not behaviour.
7. **Root's control of user space.** Lockdown protects the *kernel*. Root can still ptrace, signal, `process_vm_*` and `/proc/<pid>/mem` other processes. That is what EAC's BPF LSM is for (F4).

**Why EAC asks for integrity rather than confidentiality** [analysis]. Confidentiality removes `bpf_probe_read_kernel` ([helpers.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/helpers.c)). libbpf's `BPF_CORE_READ` uses that helper, so many eBPF programs, possibly EAC's own, would fail to load. Bazzite's checker accepts either mode ([check-anticheat](https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)). EAC's own acceptance of confidentiality is unknown.

#### F1.4 Secure Boot auto-lockdown patches

- **Mainline: none.**
  - x86 `setup.c` only logs the EFI Secure Boot state ([setup.c](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/setup.c)).
  - A generic `arch_get_secureboot()` helper appeared in 2026, authored at Red Hat ([secure_boot.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/secure_boot.h)). The IMA EFI architecture policy uses it ([ima_efi.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_efi.c)).
- **Fedora / kernel-ark.**
  - `config LOCK_DOWN_IN_EFI_SECURE_BOOT` depends on `EFI && SECURITY_LOCKDOWN_LSM_EARLY` ([kernel-ark Kconfig](https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/security/lockdown/Kconfig)).
  - `setup.c` calls `security_lock_kernel_down("EFI Secure Boot mode", LOCKDOWN_INTEGRITY_MAX)` ([kernel-ark setup.c](https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/arch/x86/kernel/setup.c)).
  - The option is `=y` in Fedora 43–45 and rawhide configs.
- **Ubuntu.** `config LOCK_DOWN_IN_SECURE_BOOT` (EFI, s390 or PPC) has the same integrity effect ([resolute Kconfig](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/security/lockdown/Kconfig?h=master-next), [resolute setup.c](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/arch/x86/kernel/setup.c?h=master-next)). It is `=y` in the 26.04 annotations.
- **OGC / Bazzite: missing.**
  - The OGC tree has neither the Kconfig option nor the `setup.c` hook in tags v7.2.11-ogc2, v7.2.15-ogc1, v7.3.1-ogc3 and v7.3.6-ogc3 ([OGC Kconfig v7.3.6-ogc3](https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/security/lockdown/Kconfig), [OGC setup.c](https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/arch/x86/kernel/setup.c)).
  - The Fedora base config's `=y` for the option is therefore silently dropped at build time [analysis].
  - OGC commit `af20a870` (2026-08-03, "Disable lockdown until ryzenadj is no longer a requirement for TDP control") removed `lockdown` from OGC's `CONFIG_LSM` ([commit](https://api.github.com/repos/OpenGamingCollective/kernel-packages/commits/af20a87079754e20d54cee5866365b9ea89a6c6d)).
  - The Fedora base keeps `SECURITY_LOCKDOWN_LSM_EARLY=y`, and OGC's tree uses `DEFINE_EARLY_LSM(lockdown)` with always-enabled early LSMs ([OGC lockdown.c](https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/security/lockdown/lockdown.c), [OGC lsm_init.c](https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/security/lsm_init.c)). So that change does not stop a `lockdown=` boot argument from taking effect [analysis; verify on hardware].
  - Bazzite's checker tells desktop users to add `lockdown=integrity`. It tells handheld users to hold off ([check-anticheat](https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just), [Bazzite 45 post](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)).
- **shim-review.** The shim review board asks how a signed kernel enforces lockdown under Secure Boot, and says shims are unlikely to be signed otherwise ([shim-review README](https://raw.githubusercontent.com/rhboot/shim-review/main/README.md)). A kernel signed through a shim vendor's CA is expected to lock down. A kernel signed with a MOK (as Bazzite's is) is not bound by that review.

#### F1.5 Verification

```sh
cat /sys/kernel/security/lockdown                 # expect: none [integrity] confidentiality
tr ' ' '\n' </proc/cmdline | grep '^lockdown='    # explicit request (measured with the cmdline)
journalctl -k -b | grep 'Kernel is locked down from'   # "command line" vs "EFI Secure Boot mode"
# functional probe (root, read-only and harmless): should fail with EPERM and log "Lockdown: dd: /dev/mem,kmem,port is restricted"
dd if=/dev/mem of=/dev/null bs=1 count=1
# Do NOT probe MSR writes on a real machine: if lockdown is off, the write really happens.
# Test MSR-write denial only inside a disposable VM.
```

The command line is measured into PCR 8 (GRUB), 12 (systemd-boot/stub) or 11 (UKI `.cmdline`). See R1 and R5 for the PCR mapping.

### F2. Module signature enforcement and the keyrings behind it

- **Options.**
  - `CONFIG_MODULE_SIG` adds signature checking.
  - `CONFIG_MODULE_SIG_FORCE` rejects unsigned modules or modules signed with an unknown key ("Without this, such modules will simply taint the kernel") ([module/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/Kconfig)).
  - The boot parameter `module.sig_enforce` makes modules without valid signatures fail. It is a no-op when `SIG_FORCE` is set ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)).
- **Runtime state.** `sig_enforce` is a `bool_enable_only` parameter with mode 0644 ([signing.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/signing.c)).
  - Read: `/sys/module/module/parameters/sig_enforce` shows `Y` or `N`.
  - Write: root can flip it N→Y at runtime, never back.
- **Decision logic in `module_sig_check()`** ([signing.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/signing.c)):
  - A valid signature is accepted.
  - A module loaded with `MODULE_INIT_IGNORE_MODVERSIONS/VERMAGIC` is treated as unsigned.
  - Unsigned, unsupported-crypto or unknown-key modules are rejected if enforced. Otherwise the decision is `security_locked_down(LOCKDOWN_MODULE_SIGNATURE)`, which rejects under any lockdown level and allows them with taint `E` (bit 13, value 8192) when lockdown is off ([tainted-kernels.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/tainted-kernels.rst)).
  - Other verification errors are always fatal.
- **IMA architecture policy.** With `CONFIG_IMA_ARCH_POLICY=y` and Secure Boot on, IMA init calls `set_module_sig_enforced()` and `set_kexec_sig_enforced()` ([ima_efi.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_efi.c)). `ima_init_policy()` always loads the architecture rules ([ima_policy.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_policy.c)). Fedora, Ubuntu and OGC all set `IMA_ARCH_POLICY=y` (OGC comments "Allow signed kernel modules"). So `sig_enforce` should read `Y` on Secure Boot systems even without a boot argument [analysis; verify].
- **Which keys verify modules.**
  - Modules are verified against `VERIFY_USE_SECONDARY_KEYRING` ([signing.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/signing.c)).
  - `.secondary_trusted_keys` links `.builtin_trusted_keys` and, when present, the `.machine` keyring ([system_keyring.c](https://raw.githubusercontent.com/torvalds/linux/master/certs/system_keyring.c)).
  - UEFI `db` certificates go to `.platform` ([keyring_handler.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/platform_certs/keyring_handler.c), [load_uefi.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/platform_certs/load_uefi.c)). `.platform` is not used for modules, but *is* used for kexec (F3).
  - MOK certificates (`MokListRT`) go to `.machine` when `CONFIG_INTEGRITY_MACHINE_KEYRING` is set and shim signalled trust via `MokListTrustedRT`; otherwise to `.platform` ([machine_keyring.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/platform_certs/machine_keyring.c), [integrity Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/Kconfig)).
  - Kconfig says keys in `.machine` "will be trusted within the kernel". This is the mechanism behind EAC's FAQ rule that every enrolled MOK must be well-known and custom keys belong in `db`.
- **CA restriction per distro.**
  - Fedora: `INTEGRITY_CA_MACHINE_KEYRING=y` and `_MAX=y`. Only CA MOKs without the digitalSignature key usage enter `.machine`; other MOKs fall back to `.platform` and cannot sign modules ([integrity Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/Kconfig)).
  - Ubuntu: CA restriction off. Every MOK can sign modules.
  - OGC/Bazzite: explicitly unsets `INTEGRITY_CA_MACHINE_KEYRING` ([ogc.config.unset](https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/config/ogc.config.unset)), so the Universal Blue MOK ([README](https://raw.githubusercontent.com/ublue-os/bazzite/main/README.md)) can sign drivers.
- **Runtime key additions.** `.secondary_trusted_keys` accepts new keys at runtime if a builtin or secondary (including machine) key vouches for them ([system_keyring.c](https://raw.githubusercontent.com/torvalds/linux/master/certs/system_keyring.c)). `SECONDARY_TRUSTED_KEYRING_SIGNED_BY_BUILTIN` is unset on Fedora and Ubuntu. So anyone holding the private key of an enrolled MOK CA could add new module-signing keys after boot [analysis]. A verifier should inventory this keyring at game start.
- **Module-key hygiene.**
  - shim-review asks whether module signing uses an ephemeral per-build key ([shim-review](https://raw.githubusercontent.com/rhboot/shim-review/main/README.md)).
  - Mainline 7.4-rc5 has no hash-based module-integrity option (no `MODULE_HASHES` in [module/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/Kconfig)). NixOS is building its own ("kmodigest") and expects upstream work to land later ([NixOS Discourse](https://discourse.nixos.org/t/eac-linux-v2-requirements-vs-boot-security-work-in-549372/80560), secondary).
- **Out-of-tree drivers (NVIDIA).**
  - CachyOS ships prebuilt NVIDIA, ZFS and r8125 modules signed at kernel build time; DKMS modules do not load in its EAC entry ([CachyOS wiki](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
  - Bazzite signs with the Universal Blue MOK.
  - A Fedora akmods MOK is a per-machine key, so not well-known [secondary: NixOS thread].
  - Ubuntu keeps kernel IBT off because precompiled binaries such as NVIDIA's must link against both IBT and non-IBT kernels ([LP #1980484](https://api.launchpad.net/1.0/bugs/1980484)).
- **Distro defaults.** `MODULE_SIG=y`, `MODULE_SIG_ALL=y`, SHA-512, `MODULE_SIG_FORCE` not set on Fedora 43–45 and Ubuntu 26.04. Bazzite uses the Fedora base.
- **Verification.**
  ```sh
  cat /sys/module/module/parameters/sig_enforce          # Y
  echo $(( $(cat /proc/sys/kernel/tainted) & 8192 ))      # 0: no unsigned module since boot
  grep -l E /sys/module/*/taint                           # none
  for m in $(cut -d' ' -f1 /proc/modules); do echo "$m $(modinfo -F signer $m)"; done
  keyctl show %:.builtin_trusted_keys; keyctl show %:.secondary_trusted_keys
  keyctl show %:.machine; keyctl show %:.platform; mokutil --list-enrolled
  ```

### F3. kexec

- **Two system calls.**
  - `kexec_load` passes raw segments.
  - `kexec_file_load` has the kernel read and verify the image.
- **Permission.** `kexec_load_permitted()` requires `CAP_SYS_BOOT`, a zero `kexec_load_disabled`, and a remaining per-type load counter ([kexec_core.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_core.c)).
- **Under lockdown.**
  - `kexec_load` always fails with `LOCKDOWN_KEXEC` ([kexec.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec.c)).
  - `kexec_file_load` is refused only if signature verification fails and either `sig_enforce` is set or (lockdown is on and IMA cannot vouch for the image) ([kexec_file.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_file.c)).
  - Verification tries the secondary keyring first, then *falls back to the platform keyring* (`CONFIG_INTEGRITY_PLATFORM_KEYRING`), i.e. UEFI `db` ([kexec_file.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_file.c)).
- **Without lockdown, IMA under Secure Boot.** Even with no lockdown, IMA refuses `kexec_load` under Secure Boot when `KEXEC_SIG` is built ([ima_main.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_main.c)). The IMA arch policy also sets `kexec` signature enforcement on Secure Boot.
- **Why EAC still needs kexec off** [analysis].
  1. A user's own `db` key, which EAC explicitly allows for other boot paths, verifies through the platform keyring. Such a key could sign a modified kernel that `kexec_file_load` accepts from inside the compliant boot.
  2. Any well-known-signed kernel can be kexec'd with a weaker command line: no `lockdown=`, `iommu=pt`, an `lsm=` without `bpf`. The PCRs keep describing the original boot, which is Epic's stated reason.
- **`kexec_load_disabled` semantics** ([kexec_core.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_core.c), [sysctl/kernel.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst)):
  - The handler is `proc_dointvec_minmax` with min = max = 1, so only 0→1 is possible.
  - It covers both syscalls and all image types, crash kernels included. A boot-time setting therefore also prevents kdump from loading its crash kernel.
- **Setting it on the command line.**
  - `sysctl.*=` applies a sysctl "right before loading the init process"; sysctls registered later by a loaded module cannot be set this way ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)).
  - `do_sysctl_args()` runs in `kernel_init()` after `kernel_init_freeable()`, i.e. after all initcalls ([init/main.c](https://raw.githubusercontent.com/torvalds/linux/master/init/main.c)).
  - kexec's sysctls are registered by `late_initcall(kexec_core_sysctl_init)` ([kexec_core.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_core.c)).
  - So `sysctl.kernel.kexec_load_disabled=1` is effective [src].
  - The `sysctl.*` mechanism is commit `3db978d480e2` (June 2020). It is contained in v5.8 and not in v5.7 ([compare v5.7...3db978d4](https://api.github.com/repos/torvalds/linux/compare/v5.7...3db978d480e2843979a2b56f2f7da726f2b295b2), [compare 3db978d4...v5.8](https://api.github.com/repos/torvalds/linux/compare/3db978d480e2843979a2b56f2f7da726f2b295b2...v5.8)).
- **`kexec_load_limit_panic` and `kexec_load_limit_reboot`.** Default -1 (unlimited); they can only be made more restrictive ([sysctl/kernel.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst)). Commit `a42aaad2e47b` is in v6.3 and not in v6.2 ([compare](https://api.github.com/repos/torvalds/linux/compare/a42aaad2e47b23d63037bfc0130e33fc0f74cd71...v6.3)).
- **Distro builds.** Fedora 43–45, Ubuntu 26.04 and (by base config) OGC have `KEXEC=y`, `KEXEC_FILE=y`, `KEXEC_SIG=y`, `KEXEC_SIG_FORCE` unset, `KEXEC_BZIMAGE_VERIFY_SIG=y`, `KEXEC_HANDOVER=y`, `KEXEC_JUMP=y` and `CRASH_DUMP=y`. `kexec_load_disabled` defaults to 0 everywhere, so a boot argument is needed.
- **Kernels built without kexec.** These have no `/proc/sys/kernel/kexec_load_disabled`. Bazzite's checker counts that as a pass ([check-anticheat](https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)). EAC's stance is unknown.
- **Verification.**
  ```sh
  cat /proc/sys/kernel/kexec_load_disabled                 # 1
  tr ' ' '\n' </proc/cmdline | grep '^sysctl.kernel.kexec_load_disabled=1$'
  cat /proc/sys/kernel/kexec_load_limit_{panic,reboot}
  cat /sys/kernel/kexec_loaded /sys/kernel/kexec_crash_loaded   # 0 0 (no image pre-loaded)
  ```

### F4. BPF LSM and the BPF subsystem

#### F4.1 Enabling and verifying the BPF LSM

- **Build and boot selection.**
  - Build with `CONFIG_BPF_LSM`.
  - Mainline's `CONFIG_LSM` default lists end in `bpf` in every variant ([security/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/security/Kconfig)).
  - `lsm=` overrides `CONFIG_LSM` and the deprecated `security=` ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)).
  - Active LSMs are listed in `/sys/kernel/security/lsm` ([LSM index.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/index.rst)).
- **Version history.** BPF LSM (`BPF_PROG_TYPE_LSM`) has been in mainline since v5.7 ([compare](https://api.github.com/repos/torvalds/linux/compare/fc611f47f218...v5.7)).
- **Distro defaults.**
  - Fedora 43–45: `CONFIG_LSM="lockdown,yama,integrity,selinux,bpf,landlock,ipe"`. Active.
  - Bazzite/OGC: `"yama,integrity,selinux,bpf,landlock,ipe"` ([fedora.config.set](https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/config/fedora.config.set)). Active.
  - Ubuntu 26.04: `"landlock,lockdown,yama,integrity,apparmor"` in tags `Ubuntu-7.0.0-14.14`, `-15.15` and `-38.38`, so *inactive* ([annotations @7.0.0-38.38](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=Ubuntu-7.0.0-38.38)). `bpf` was appended in `Ubuntu-7.0.0-39.39` ([annotations @7.0.0-39.39](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=Ubuntu-7.0.0-39.39)); its changelog section is dated 2026-09-24 ([changelog](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/changelog?h=master-next)).
- **Why Ubuntu changed** ([LP #2166235](https://api.launchpad.net/1.0/bugs/2166235)):
  - `bpf` was originally left out for per-hook overhead.
  - Static-call LSM dispatch (merged in 6.12) removed that overhead.
  - systemd, Tetragon and KubeArmor features depend on an active BPF LSM.
  - The bug also records that "bespoke BPF_PROG_TYPE_LSM programs load and attach without error and are never invoked" when the LSM is not initialized.
- **Constraints on BPF LSM programs** [src]:
  - They must have a GPL-compatible license ([bpf_lsm.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/bpf_lsm.c)).
  - LSM is a "perfmon" program type, so loading needs `CAP_BPF` + `CAP_PERFMON` or `CAP_SYS_ADMIN` ([syscall.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/syscall.c)).
  - BTF is needed: `DEBUG_INFO_BTF=y` on Fedora, Ubuntu and OGC.
  - A few hooks are disabled for BPF (e.g. `getprocattr`, `setprocattr`, `ismaclabel`).
  - A list of hooks may be sleepable, including `file_open`, `mmap_file`, `bpf`, `bpf_prog_load` and `bprm_check_security` ([bpf_lsm.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/bpf_lsm.c)).
  - Docs: [prog_lsm.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/bpf/prog_lsm.rst).
- **Verification.**
  ```sh
  tr ',' '\n' </sys/kernel/security/lsm | grep -x bpf
  ls /sys/kernel/btf/vmlinux
  bpftool prog list; bpftool link list     # inventory of every loaded program/link (who else is attached?)
  # functional proof: load a trivial lsm/file_open program that increments a map counter, open a file, read the counter
  ```

#### F4.2 Which hooks can protect a game's memory

The common gate is `__ptrace_may_access()`. It returns 0 immediately for the *same thread group* ("Don't let security modules deny introspection"). Otherwise it runs the DAC/capability check and dumpability, then calls `security_ptrace_access_check()` ([ptrace.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/ptrace.c)). A BPF LSM can therefore deny root too.

| Access path | Kernel check | LSM hook reached | Notes |
|---|---|---|---|
| `ptrace(PTRACE_ATTACH/SEIZE)` | `__ptrace_may_access(ATTACH_REALCREDS)` | `ptrace_access_check` | Yama also applies |
| `PTRACE_TRACEME` (child asks parent) | `ptrace_traceme` | `ptrace_traceme` | Covers "cheat launcher is the game's parent" |
| `/proc/<pid>/mem` open | `proc_mem_open` → `mm_access(ATTACH \| FSCREDS)` ([base.c](https://raw.githubusercontent.com/torvalds/linux/master/fs/proc/base.c)) | `ptrace_access_check` + `file_open` | Checked at open; the fd keeps the mm. FOLL_FORCE writes are governed by `proc_mem.force_override` |
| `process_vm_readv/writev` | `mm_access(ATTACH_REALCREDS)` ([process_vm_access.c](https://raw.githubusercontent.com/torvalds/linux/master/mm/process_vm_access.c)) | `ptrace_access_check` | |
| `pidfd_getfd` | `ptrace_may_access(ATTACH_REALCREDS)` ([pid.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/pid.c)) | `ptrace_access_check` | Can steal the game's fds (memfds, GPU fds) |
| `process_madvise` | `mm_access(READ_FSCREDS)` ([madvise.c](https://raw.githubusercontent.com/torvalds/linux/master/mm/madvise.c)) | `ptrace_access_check` (READ) | |
| `/proc/<pid>/maps`, `pagemap`, `environ` | `mm_access(READ_FSCREDS)` | `ptrace_access_check` (READ) | Leaks address layout |
| `kcmp` | `ptrace_may_access(READ_REALCREDS)` ([kcmp.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kcmp.c)) | `ptrace_access_check` | |
| `perf_event_open(pid)` | `ptrace_may_access` READ or ATTACH ([events/core.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/events/core.c)) | `ptrace_access_check` + `perf_event_open/alloc/read` | Samples user registers and stack |
| BPF `bpf_probe_read_user`, `bpf_copy_from_user_task` | none at run time ([helpers.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/helpers.c)) | only `bpf`, `bpf_prog_load`, `bpf_prog` at load time | Not lockdown-gated |
| tracefs / perf uprobes | tracefs (confidentiality only) | `file_open` on tracefs; perf hooks | |
| `/proc/kcore` | `CAP_SYS_RAWIO`; `LOCKDOWN_KCORE` (confidentiality only) | `file_open` | Reads physical RAM |
| `/dev/mem`, `/dev/port` | `CAP_SYS_RAWIO` + `LOCKDOWN_DEV_MEM` | `file_open` | Blocked in integrity mode |
| Signals, core dumps | `task_kill` | `task_kill` | A crash dump of the game exposes its memory |
| Executable mappings into the game | n/a | `mmap_file`, `file_mprotect`, `bprm_check_security` | Observe in-process injection |
| `io_uring` | normal file paths | `uring_override_creds`, `uring_sqpoll`, `uring_cmd`, `uring_allowed`, plus per-file hooks ([lsm_hook_defs.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/lsm_hook_defs.h)) | Bypasses syscall-level monitoring, not LSM hooks [analysis] |
| DMA from devices | IOMMU | none | See F9 |

The hook list is in [lsm_hook_defs.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/lsm_hook_defs.h): `ptrace_access_check`, `ptrace_traceme`, `file_open`, `mmap_file`, `file_mprotect`, `kernel_load_data`, `kernel_read_file`, `task_kill`, `bpf`, `bpf_map`, `bpf_prog`, `bpf_map_create`, `bpf_prog_load`, `bpf_token_*`, `locked_down`, `perf_event_*`, `uring_*`.

#### F4.3 Gaps an anti-cheat BPF LSM must handle

1. **In-process code.** Same-thread-group access bypasses LSMs entirely. `LD_PRELOAD`, Vulkan layers and DLLs in the Wine prefix run *inside* the game. Only observation is possible here (`mmap_file`, `file_mprotect`, `bprm_check_security`), plus user-mode integrity checks.
2. **Time of check.** Checks happen at open or attach time. An fd to `/proc/<pid>/mem`, a stolen pidfd fd, or a ptrace attachment obtained before protection starts survives. EAC's service starts with the game (Epic FAQ), so it must audit existing tracers (`TracerPid` in `/proc/<pid>/status`) and open fds, e.g. with BPF task/file iterators [analysis].
3. **BPF itself.**
   - Reads via BPF helpers bypass the ptrace hook (F1.3).
   - `fmod_ret` on `security_*` can change LSM results (F1.3).
   - `freplace` (`BPF_PROG_TYPE_EXT`) can replace global functions of an already loaded BPF program, given an fd to it. Root can get one with `BPF_PROG_GET_FD_BY_ID` [analysis from syscall.c].
   - The anti-cheat has to gate other processes' `bpf()` commands with the `bpf`, `bpf_prog_load` and `bpf_map` hooks, which every `bpf()` call reaches (`security_bpf(cmd, …)` in [syscall.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/syscall.c)).
4. **Detaching the anti-cheat.** BPF LSM programs use tracing links, which have no `detach` operation ([syscall.c `bpf_tracing_link_lops`](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/syscall.c)). They persist while any fd or pin references them. Killing an unpinned owner releases them, so the anti-cheat must detect its own service dying [analysis].
5. **Kernel memory and DMA.** `/proc/kcore` (F1.3), signed-but-abusable modules, kernel exploits (F8) and DMA (F9).
6. **Wine/Proton.**
   - Clients call `prctl(PR_SET_PTRACER, server_pid)` ([Wine server.c](https://gitlab.winehq.org/wine/wine/-/raw/master/dlls/ntdll/unix/server.c)).
   - `wineserver` implements cross-process memory access with `PTRACE_ATTACH`, `PTRACE_PEEKDATA`, `PTRACE_POKEDATA` and `process_vm_readv` ([Wine server/ptrace.c](https://gitlab.winehq.org/wine/wine/-/raw/master/server/ptrace.c)).
   - The LSM sees *wineserver* touching the game. It does not see which Windows process asked. A Windows cheat in the same prefix therefore reaches the game through a path the policy must allow [analysis]. This is a technical difference from Windows (see R7).
7. **Out of scope for memory hooks.** GPU and display capture, and input injection (`/dev/uinput`, observable through `file_open`).

#### F4.4 BPF program provenance: signing, Hornet, tokens, unprivileged BPF

- **Signed BPF programs** have been in mainline since 6.18 ([LWN 6.18 merge window](https://lwn.net/Articles/1040203/)), per KP Singh's series ([LWN](https://lwn.net/Articles/1038961/)). The current mainline design ([signing.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/bpf/signing.rst), [verifier.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/verifier.c), [uapi bpf.h](https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/bpf.h)):
  - A signed light-skeleton *loader* plus a frozen, exclusive metadata map is verified at `BPF_PROG_LOAD` (`signature`, `signature_size`, `keyring_id`).
  - The kernel records `prog->aux->sig.verdict` (`BPF_SIG_UNSIGNED` or `BPF_SIG_VERIFIED`) and the keyring type.
  - Enforcement is left to LSMs (`security_bpf_prog_load`, `security_bpf_prog`).
  - A `.bpf` keyring is sealed empty unless `bpf.keyring_unsealed=1`; its state is visible at `/sys/module/bpf/parameters/keyring_unsealed`.
  - Whether the `.bpf` keyring and verdict fields are present in 7.3.7 and 7.0 distro kernels is [unverified]. The doc is from the 7.4-rc tree.
- **No distro policy.** Neither Fedora, Ubuntu nor Bazzite enforces signed BPF by default [analysis: no such policy found in configs or packages reviewed].
- **Hornet LSM.** This was an alternative BPF signature LSM. Linus declined to pull it in June 2026 after the BPF maintainers NAK'd it, and asked for it to be removed from linux-next ([thread mirror](https://ratatoskr.run/linux-security-module/2026/06/17086264/t), secondary mirror of the LSM list). It is absent from mainline `security/Kconfig` ([security/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/security/Kconfig)). IPE has no BPF properties yet ([ipe.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/ipe.rst)); the signing doc names IPE as a possible future enforcer.
- **BPF token** (v6.9, [docs.ebpf.io](https://docs.ebpf.io/linux/concepts/token/), secondary) delegates a subset of BPF to a user namespace via bpffs. The LSM hooks `bpf_token_create`, `bpf_token_cmd` and `bpf_token_capable` exist ([lsm_hook_defs.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/lsm_hook_defs.h)).
- **`unprivileged_bpf_disabled`.**
  - 1 disables unprivileged `bpf()` irrecoverably; 2 disables it but stays changeable.
  - `CONFIG_BPF_UNPRIV_DEFAULT_OFF` makes 2 the default ([sysctl/kernel.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst)). It is in mainline since v5.13 ([compare](https://api.github.com/repos/torvalds/linux/compare/08389d888287...v5.13)).
  - It is `=y` on Fedora and Ubuntu.
  - This is irrelevant to root attackers.

### F5. Other access-control LSMs

- **Yama** ([Yama.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/Yama.rst), [yama_lsm.c](https://raw.githubusercontent.com/torvalds/linux/master/security/yama/yama_lsm.c)). `kernel.yama.ptrace_scope` applies to *every* ATTACH-mode check, including `/proc/<pid>/mem`, `process_vm_*` and `pidfd_getfd`:
  - 0 = classic.
  - 1 = descendants only, plus `PR_SET_PTRACER` exceptions; `CAP_SYS_PTRACE` bypasses.
  - 2 = `CAP_SYS_PTRACE` only.
  - 3 = nobody, irreversible until reboot.

  Defaults:
  - Ubuntu: 1 ([55-ptrace.conf](https://git.launchpad.net/ubuntu/+source/procps/plain/debian/sysctl.d/55-ptrace.conf?h=ubuntu/resolute)).
  - Fedora ≤44: 0, because `elfutils-libs` requires `default-yama-scope` ([elfutils.spec f44](https://src.fedoraproject.org/rpms/elfutils/raw/f44/f/elfutils.spec)).
  - Fedora 45: the kernel default 1, unless the opt-in `yama-ptrace-enable` package is installed. elfutils, gdb, strace and similar tools Recommend it ([Change page](https://fedoraproject.org/wiki/Changes/Restrict_ptrace_by_default), [bz 2448388](https://bugzilla.redhat.com/rest/bug/2448388?include_fields=summary,status,creation_time), [elfutils.spec f45](https://src.fedoraproject.org/rpms/elfutils/raw/f45/f/elfutils.spec)).
  - Bazzite: [unverified] (depends on which packages the image installs).

  Wine needs scope ≤1 for its wineserver memory path (F4.3).
- **SELinux** (Fedora, Bazzite). The `deny_ptrace` boolean denies ptrace for all domains, even `unconfined_t`, but root can switch it back off ([Fedora feature](https://fedoraproject.org/wiki/Features/SELinuxDenyPtrace)). It complements the BPF LSM; it does not replace it.
- **AppArmor** (Ubuntu). Per-profile ptrace mediation [unverified detail]. It is built into Fedora/OGC configs but not active.
- **Landlock.** A sandboxed process can only ptrace a tracee in a sub-domain of its own ([landlock.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/userspace-api/landlock.rst)). It is active in all three LSM lists and is useful for sandboxing non-game apps.
- **IPE** (v6.12, [compare](https://api.github.com/repos/torvalds/linux/compare/0311507792b5...v6.12)). Policy is based on immutable properties: `boot_verified`, `dmverity_signature`, `dmverity_roothash`, `fsverity_signature`, `fsverity_digest` ([ipe.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/ipe.rst)). It is active in the Fedora and OGC lists with no policy shipped; on Ubuntu it is built but not in the list.
- **LoadPin.** Not enabled on Fedora or Ubuntu.

### F6. File integrity: IMA/EVM, dm-verity, fs-verity, composefs

- **IMA.**
  - `ima_policy=tcb|appraise_tcb|secure_boot|fail_securely|critical_data`, `ima_appraise=` (default `enforce`), `ima_template=` ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)).
  - Measurements go to PCR 10 (`CONFIG_IMA_MEASURE_PCR_IDX=10` on Fedora and Ubuntu).
  - Without an `ima_policy=` argument only the architecture rules load. Under Secure Boot those measure and appraise kexec kernels and modules ([ima_efi.c](https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_efi.c)).
  - `IMA_KEXEC=y` carries the measurement log across kexec.
  - IMA could extend measured boot to runtime, e.g. measuring Proton/Wine and game executables, but it is not an EAC requirement.
- **EVM** is built in both distros.
- **dm-verity.**
  - Root-hash PKCS#7 signatures are checked against the builtin keyring, or secondary/platform when configured. Fedora and Ubuntu enable both options.
  - `dm_verity.require_signatures` defaults off ([verity.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/device-mapper/verity.rst)).
  - Note that the platform keyring, i.e. `db`, can vouch for verity roots [analysis].
- **fs-verity.** Per-file Merkle trees with optional builtin signatures against the `.fs-verity` keyring ([fsverity.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/filesystems/fsverity.rst)). `FS_VERITY_BUILTIN_SIGNATURES` is off on Fedora and on for Ubuntu.
- **composefs.** Enabled by default for Fedora Atomic Desktops *bootable container* images in Fedora 42 ([Fedora Change](https://fedoraproject.org/wiki/Changes/ComposefsAtomicDesktops)). It gives a read-only root via overlayfs and EROFS. Signed metadata and UKIs are named as later steps. Bazzite is bootc-based and likely inherits it [unverified].
- **Relevance.** These mechanisms could stop on-disk tampering with the gaming runtime (Proton, Wine DLLs, DXVK) and with game files. EAC does its own user-mode checks and does not require them.

### F7. Raw hardware and kernel-introspection interfaces

| Interface | Controls | Lockdown | Fedora 43–45 | Ubuntu 26.04 | Verify |
|---|---|---|---|---|---|
| `/dev/mem`, `/dev/port` | `DEVMEM`; `STRICT_DEVMEM` (x86 default y: PCI space plus BIOS regions only); `IO_STRICT_DEVMEM` ([Kconfig.debug](https://raw.githubusercontent.com/torvalds/linux/master/lib/Kconfig.debug)) | integrity blocks open | DEVMEM y, STRICT y, IO_STRICT y | DEVMEM y, STRICT y, IO_STRICT n | `dd if=/dev/mem …` → EPERM |
| MSR | `X86_MSR`; `msr.allow_writes=on\|off\|default` (default warns and taints on unknown MSRs) ([msr.c](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/msr.c)) | integrity blocks writes only | y | m | Check lockdown state. Test a write only in a VM: it really happens if lockdown is off |
| `ioperm`/`iopl`, PCI sysfs | — | integrity | — | — | functional test |
| debugfs | `DEBUG_FS_ALLOW_*`; `debugfs=on\|off` | integrity restricts | ALLOW_ALL | ALLOW_ALL | `debugfs=off` removes it entirely |
| kprobes, tracefs, uprobes | `KPROBES`, `KPROBE_EVENTS`, `UPROBE_EVENTS` | confidentiality only | y | y | `/sys/kernel/tracing` usable as root under integrity |
| perf | `perf_event_paranoid` (default 2) ([kernel.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst)) | confidentiality gates only `REGS_INTR` | kernel default | `SECURITY_PERF_EVENTS_RESTRICT=y` (Ubuntu patch; exact default [unverified]) | `sysctl kernel.perf_event_paranoid` |
| `/proc/kcore` | `PROC_KCORE` | confidentiality only | y | y | open as root → succeeds under integrity |
| `/proc/<pid>/mem` force writes | `PROC_MEM_{ALWAYS_FORCE,FORCE_PTRACE,NO_FORCE}`; `proc_mem.force_override=` ([base.c](https://raw.githubusercontent.com/torvalds/linux/master/fs/proc/base.c)) | — | ALWAYS_FORCE | ALWAYS_FORCE | cmdline |
| Hibernation | `HIBERNATION` | integrity disables it | y (unavailable when locked down) | same | `cat /sys/power/state` |
| userfaultfd | `vm.unprivileged_userfaultfd` default 0: user-mode faults only unless `CAP_SYS_PTRACE` ([vm.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/vm.rst)) | — | y | y | sysctl |
| io_uring | `kernel.io_uring_disabled` 0/1/2 plus `io_uring_group` ([kernel.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst)) | — | y, default 0 | y, default 0 | sysctl |
| `bpf_override_return` | `BPF_KPROBE_OVERRIDE` | not gated | n | **y** | config |

### F8. Exploit mitigations (raise the cost of root→kernel escalation)

- **KASLR.**
  - `RANDOMIZE_BASE` and `RANDOMIZE_MEMORY` are y; `nokaslr` disables KASLR ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)).
  - `dmesg_restrict` defaults to 1 in both distros.
  - Ubuntu sets `kptr_restrict=1` ([55-kernel-hardening.conf](https://git.launchpad.net/ubuntu/+source/procps/plain/debian/sysctl.d/55-kernel-hardening.conf?h=ubuntu/resolute)). Fedora's value: [unverified].
  - Local attackers can break KASLR through microarchitectural side channels, e.g. EntryBleed, CVE-2022-4543 ([write-up](https://www.willsroot.io/2022/12/entrybleed.html), secondary). Treat it as a speed bump.
- **CET.**
  - User shadow stack: `X86_USER_SHADOW_STACK=y` on both; `nousershstk` disables it. It needs a capable CPU, SHSTK-marked binaries and loader (glibc) enablement; `/proc/cpuinfo` shows `user_shstk` ([shstk.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/arch/x86/shstk.rst)). Whether Windows PE code under Wine benefits is [unverified].
  - Kernel IBT: `X86_KERNEL_IBT` (default y in Kconfig, [arch/x86/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/Kconfig)) is **y on Fedora and n on Ubuntu** ([LP #1980484](https://api.launchpad.net/1.0/bugs/1980484)). Only user shadow stack and kernel IBT exist on 64-bit; there is no kernel shadow stack ([shstk.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/arch/x86/shstk.rst)).
  - `cfi=` (FineIBT/kCFI, incl. `off`/`warn`) only matters with `CONFIG_FINEIBT`/`CFI`, which are not set on Fedora or Ubuntu.
- **SMEP, SMAP, UMIP.**
  - Set at CPU init when supported. CR4 pinning keeps SMEP, SMAP, UMIP, FSGSBASE and CET from being cleared later ([cpu/common.c](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/cpu/common.c)).
  - `nosmap` and `nosmep` are PPC-only now ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)).
  - `clearcpuid=` can still disable features but taints the kernel ([cpuinfo.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/arch/x86/cpuinfo.rst), [cpu/common.c](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/cpu/common.c)).
- **Heap and stack hardening** (Fedora / Ubuntu):
  - `INIT_ON_ALLOC_DEFAULT_ON` y/y, `INIT_ON_FREE_DEFAULT_ON` n/n, `INIT_STACK_ALL_ZERO` y/y.
  - `HARDENED_USERCOPY(_DEFAULT_ON)` y/y; boot parameter `hardened_usercopy=`.
  - `SLAB_FREELIST_HARDENED` y/y, `RANDOM_KMALLOC_CACHES` y/y.
  - `STRICT_KERNEL_RWX` and `STRICT_MODULE_RWX` y/y, `STACKPROTECTOR_STRONG` y/y, `FORTIFY_SOURCE` y/y.
  - `ZERO_CALL_USED_REGS` n/y, `BUG_ON_DATA_CORRUPTION` y/n.
- **Weakening flags on the command line.** `nokaslr`, `init_on_alloc=0`, `hardened_usercopy=off`, `nousershstk`, `clearcpuid=`, `proc_mem.force_override=always`, `debugfs=on` and `mitigations=off` are all part of the measured command line, so a verifier can reject them [analysis].

### F9. IOMMU and DMA protection

- **Parameters** ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)):
  - `intel_iommu=on|off|igfx_off|sm_on|sm_off`; `strict` is deprecated in favour of `iommu.strict=1`.
  - `amd_iommu=off|force_isolation|force_enable|…`; `fullflush` is deprecated.
  - `iommu=off|pt|nopt|soft|force…`; `pt` and `nopt` equal `iommu.passthrough=1` and `0`.
  - `iommu.passthrough=0|1`, `iommu.strict=0|1`, `iommu.forcedac`.
  - `efi=disable_early_pci_dma`.
- **Kconfig.**
  - `INTEL_IOMMU_DEFAULT_ON` defaults to y upstream ([intel/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/Kconfig)). Fedora sets it **n** ([kernel-ark fragment](https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/x86/CONFIG_INTEL_IOMMU_DEFAULT_ON)); Ubuntu sets it y ([LP #1951440](https://api.launchpad.net/1.0/bugs/1951440)).
  - The default-domain choice defaults to `IOMMU_DEFAULT_DMA_LAZY` on x86 ([iommu/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/Kconfig)). Fedora and Ubuntu are both LAZY.
- **Boot sequence** [src].
  - `iommu_subsys_init()` is a `subsys_initcall`. It picks passthrough or translated, switches translated to `DMA_FQ` unless strict, and prints "Default domain type: …" and "DMA domain TLB invalidation policy: … mode" ([iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/iommu.c)).
  - On x86 the vendor driver is initialised later, from `pci_iommu_init()` (a `rootfs_initcall`) ([pci-dma.c](https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/pci-dma.c)).
  - `iommu.passthrough=0` does **not** turn on a default-off Intel IOMMU. Only `intel_iommu=on` changes `dmar_policy` ([intel/iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/iommu.c)).
- **Intel platform opt-in.**
  - If firmware sets the DMAR platform opt-in flag, an external-facing PCI port exists, and the Intel IOMMU is off by default (Fedora/Bazzite with no `intel_iommu=on`), Linux logs "Intel-IOMMU force enabled due to platform opt in". It then sets the default domain to **passthrough**, with only untrusted devices translated ([intel/iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/iommu.c)).
  - Because this runs after `iommu_subsys_init()`, the earlier "Default domain type" line can say Translated while internal devices are identity-mapped [analysis].
  - The Thunderbolt docs confirm Linux auto-enables the IOMMU on such systems ([thunderbolt.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/thunderbolt.rst)).
- **Untrusted (external-facing) devices** are forced into a translated DMA domain. A driver's identity override is refused, and sub-page mappings are bounced through swiotlb ([iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/iommu.c), [dma-iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/dma-iommu.c)). Internal PCIe and M.2 slots, where DMA cheat cards sit, are *not* untrusted.
- **Per-device identity exceptions.**
  - AMD: an AMD GPU whose upstream bridge is not AMD's, i.e. an APU's iGPU, is forced to identity, except with memory encryption ([amd/iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/amd/iommu.c)). In 7.4, "PerfOpt" lets such identity-mapped iGPUs bypass translation, with only read/write permission bits enforced ([amd/iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/amd/iommu.c), [amd/init.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/amd/init.c), [Mixed News](https://mixed-news.com/en/amd-perfopt-iommu-dma-containment-default-linux-apus/), secondary).
  - Intel: Azalia audio can be identity-mapped under a quirk flag ([intel/iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/iommu.c)). `intel_iommu=igfx_off` bypasses the iGPU.
- **Runtime downgrade.**
  - `/sys/kernel/iommu_groups/<n>/type` accepts `identity`, `DMA`, `DMA-FQ` or `auto` from `CAP_SYS_ADMIN` + `CAP_SYS_RAWIO`.
  - Except for DMA→DMA-FQ, no driver may be bound; untrusted devices still cannot become identity.
  - There is no lockdown check ([iommu.c `iommu_group_store_type`](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/iommu.c), [ABI doc](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/sysfs-kernel-iommu_groups)).
- **Lazy vs strict.** Lazy mode (`DMA-FQ`) defers IOTLB invalidation, "at the cost of reduced device isolation" ([kernel-parameters.txt](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt)). `iommu.strict=1` gives the strongest isolation. EAC asks only for "passthrough disabled".
- **Early-boot window.**
  - Firmware tears down its IOMMU setup at ExitBootServices.
  - `CONFIG_EFI_DISABLE_PCI_DMA` or `efi=disable_early_pci_dma` clears bridge bus-master bits until Linux re-enables the IOMMU. It "will cause failures with some poorly behaved hardware" ([efi/Kconfig](https://raw.githubusercontent.com/torvalds/linux/master/drivers/firmware/efi/Kconfig)).
  - It is off on Fedora and Ubuntu.
- **Thunderbolt/USB4.** `/sys/bus/thunderbolt/devices/domainX/iommu_dma_protection` reads 1 when the IOMMU provides DMA protection ([thunderbolt.rst](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/thunderbolt.rst)). This is the Linux analogue of Windows Kernel DMA Protection ([Microsoft Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt)).
- **Verification recipe** [src-derived]:
  ```sh
  ls /sys/firmware/acpi/tables/ | grep -E '^(DMAR|IVRS)$'       # firmware exposes the IOMMU
  ls /sys/class/iommu/                                           # dmarN (Intel, dmar.c) / ivhdN (AMD, amd/init.c)
  journalctl -k -b | grep -E 'iommu: Default domain type|TLB invalidation policy|platform opt in|AMD-Vi|DMAR: IOMMU enabled'
  for g in /sys/kernel/iommu_groups/*; do printf '%s %s %s\n' "${g##*/}" "$(cat $g/type)" "$(ls $g/devices | tr '\n' ' ')"; done
  # pass: every group DMA or DMA-FQ, except documented exemptions (AMD APU iGPU); fail on identity
  tr ' ' '\n' </proc/cmdline | grep -E '^(iommu|iommu\.passthrough|iommu\.strict|intel_iommu|amd_iommu)='
  cat /sys/bus/thunderbolt/devices/domain*/iommu_dma_protection 2>/dev/null
  ```
- **Device names.** IOMMU class devices are named `dmar%d` ([dmar.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/dmar.c)) and `ivhd%d` ([amd/init.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/amd/init.c)).

### F10. Distro default matrix (x86_64)

| Property | Fedora 43/44/45 (7.3.7) | Bazzite 45 (OGC 7.3.x, Fedora base) | Ubuntu 26.04 (7.0) |
|---|---|---|---|
| Lockdown under Secure Boot | auto **integrity** (`LOCK_DOWN_IN_EFI_SECURE_BOOT=y`) | **none** (patch absent in OGC tree) | auto **integrity** (`LOCK_DOWN_IN_SECURE_BOOT=y`) |
| `lockdown=` on default cmdline | no | no (kargs: `quiet rhgb`, [10-bazzite-plymouth.toml](https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/lib/bootc/kargs.d/10-bazzite-plymouth.toml)) | no [unverified for Ubuntu default GRUB cmdline] |
| `SECURITY_LOCKDOWN_LSM_EARLY` | y | y (base) | y |
| BPF LSM active | **yes** | **yes** | **no** in 7.0.0-14…-38; **yes** from 7.0.0-39.39 |
| `CONFIG_LSM` | lockdown,yama,integrity,selinux,bpf,landlock,ipe | yama,integrity,selinux,bpf,landlock,ipe | landlock,lockdown,yama,integrity,apparmor(,bpf) |
| `MODULE_SIG` / `_FORCE` | y / n | y / n (base) | y / n |
| Unsigned modules under Secure Boot | rejected (lockdown + IMA arch policy) | rejected (IMA arch policy; lockdown only with karg) | rejected |
| MOKs trusted for modules | CA-type only (`INTEGRITY_CA_MACHINE_KEYRING(_MAX)=y`) | all (CA restriction unset) | all |
| kexec built / disabled | y / no | y / no | y / no |
| Intel VT-d default | **off** | **off** | on |
| AMD-Vi default | on | on | on |
| Default DMA domain | translated, lazy | translated, lazy | translated, lazy |
| `EFI_DISABLE_PCI_DMA` | n | n | n |
| Yama `ptrace_scope` | F43/44: 0; F45: 1 unless `yama-ptrace-enable` | [unverified] | 1 |
| `unprivileged_bpf_disabled` | 2 | 2 | 2 |
| `BPF_KPROBE_OVERRIDE` | n | n (base) | y |
| Kernel IBT | y | y (base) [verify] | **n** |
| IPE active | yes (no policy) | yes (no policy) | no |
| fs-verity builtin sigs | n | n | y |
| composefs root | Atomic bootc images (F42+) | likely [unverified] | n/a |

Fedora configs: [f45](https://src.fedoraproject.org/rpms/kernel/raw/f45/f/kernel-x86_64-fedora.config) (= f44 = f43). Ubuntu: [annotations master-next](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=master-next) plus the tags cited in F4.1. Bazzite: [OGC overlays](https://github.com/OpenGamingCollective/kernel-packages/tree/main/config) on the Fedora base ([workflow](https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/.github/workflows/fedora.yaml)).

### F11. Existing readiness tooling and its blind spots

- **Bazzite `ujust check-anticheat`** (added 2026-10-16, PR #6065; [file](https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just), [history](https://api.github.com/repos/ublue-os/bazzite/commits?path=system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just&per_page=30)).
  - What it checks:
    - Secure Boot via `mokutil`, and MOK subjects against the well-known list.
    - TPM2, and boot-loader PCR events (8/9/11/12).
    - Kernel signer via `sbverify`; module taint `E` and taint bit 8192.
    - IOMMU: `/sys/class/iommu/*` plus the absence of passthrough boot arguments or a passthrough config default.
    - Lockdown from sysfs (integrity or confidentiality passes); `kexec_load_disabled` (a missing file passes); `bpf` in `/sys/kernel/security/lsm`.
  - Blind spot [analysis]: the IOMMU check would **pass** on an Intel platform-opt-in system without `intel_iommu=on`, although internal devices are then identity-mapped. Per-group `type` should be checked.
- **CachyOS `linux-cachyos-eac`** ([wiki](https://wiki.cachyos.org/configuration/easy_anti_cheat/), updated 2026-11-26).
  - Separate entry through a CachyOS-signed systemd-boot.
  - Boot arguments: `lockdown=integrity lsm=landlock,lockdown,yama,integrity,bpf iommu.passthrough=0 intel_iommu=on module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1`.
  - DKMS modules do not load; NVIDIA, ZFS and r8125 modules come prebuilt and signed.
  - The wiki states that "EAC checks the kernel command line for the required options" [secondary for EAC behaviour].
- **NixOS.** As of Oct 2026, `MODULE_SIG` and the lockdown LSM were off in master, so `lockdown=integrity` "does nothing". There is no first-party signing key yet ([NixOS Discourse](https://discourse.nixos.org/t/eac-linux-v2-requirements-vs-boot-security-work-in-549372/80560), secondary).

---

## Requirements discovered

Windows-mechanism entries without a link are from general knowledge [unverified here]; R3 covers Windows in depth.

| ID | Requirement | Required by (+URL) | Category | Windows mechanism | Linux equivalent | Default: Fedora / Bazzite / Ubuntu 26.04 | How to verify independently |
|---|---|---|---|---|---|---|---|
| R6-01 | Lockdown integrity mode explicitly enabled at boot | EAC req. 6 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)); cmdline check per [CachyOS](https://wiki.cachyos.org/configuration/easy_anti_cheat/) (secondary) | platform_security_deficiency | HVCI / memory integrity ([MS Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/enable-virtualization-based-protection-of-code-integrity)), kernel patch protection | Lockdown LSM, `lockdown=integrity` | auto integrity under SB but not explicit / **none** / auto integrity under SB but not explicit | `/sys/kernel/security/lockdown`; `lockdown=` in measured cmdline; dmesg "locked down from command line"; `/dev/mem` EPERM probe |
| R6-02 | Only signed kernel modules load (incl. out-of-tree) | EAC req. 1 | platform_security_deficiency | Kernel-mode code signing policy ([MS Learn](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-)) | `MODULE_SIG` + `module.sig_enforce=1` / lockdown / IMA arch policy | enforced under SB on all three; not without SB | `sig_enforce`=Y; taint bit 13 clear; `/sys/module/*/taint` has no `E`; `modinfo -F signer` |
| R6-03 | Kernel and module signers are well-known (TGOS key on Epic's list, or reuse a listed distro's signed kernel) | EAC req. 1 + key list | publisher_authorization | Microsoft-signed drivers | Distro SB CA / MOK on Epic's list | Fedora CA ✓ / Universal Blue ✓ / Canonical ✓ | `sbverify --list /boot/vmlinuz-*` (or the UKI); TPM event-log authority (R5) |
| R6-04 | Every enrolled MOK is well-known; keyrings hold no unexpected keys | EAC FAQ | platform_security_deficiency (user config) | n/a (no MOK concept) | `.machine` → `.secondary_trusted_keys`; CA restriction options | Fedora: only CA MOKs trusted; Bazzite and Ubuntu: all MOKs trusted | `mokutil --list-enrolled`; `keyctl show %:.machine` / `%:.secondary_trusted_keys` / `%:.platform` |
| R6-05 | kexec disabled at boot | EAC req. 7 | platform_security_deficiency | n/a (no user-triggerable kernel replacement) [unverified] | `sysctl.kernel.kexec_load_disabled=1`, or build without `KEXEC*` | not disabled on any of the three | `/proc/sys/kernel/kexec_load_disabled`=1; token in cmdline; `/sys/kernel/kexec_loaded`=0 |
| R6-06 | BPF LSM loaded and active | EAC req. 8 | platform_security_deficiency | Kernel callbacks used by AC drivers, e.g. `ObRegisterCallbacks` ([MS Learn](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-obregistercallbacks)) | `CONFIG_BPF_LSM` + `bpf` in `CONFIG_LSM` / `lsm=` | ✓ / ✓ / ✗ at GA, ✓ from 7.0.0-39.39 | `bpf` in `/sys/kernel/security/lsm`; functional counter test (attach alone proves nothing) |
| R6-07 | IOMMU enabled with passthrough disabled (non-handhelds) | EAC req. 5 | platform_security_deficiency (+ firmware setting) | Kernel DMA Protection ([MS Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt)) | `intel_iommu=on` (Fedora-config kernels), `iommu.passthrough=0`, optional `iommu.strict=1` | Intel off / Intel off / on; AMD on everywhere; lazy | DMAR/IVRS table; `/sys/class/iommu`; **every** `/sys/kernel/iommu_groups/*/type` ≠ identity (minus known exemptions); boot arguments |
| R6-08 | IOMMU state still translated at game start (no runtime downgrade) | derived from EAC req. 5 + [iommu.c](https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/iommu.c) | platform_security_deficiency | n/a | Deny writes to `/sys/kernel/iommu_groups/*/type` during play (BPF LSM `file_open`/SELinux) | not protected anywhere | Re-read group types at launch; audit sysfs writes |
| R6-09 | Root cannot write physical memory, MSRs or I/O ports | EAC req. 6 text | platform_security_deficiency | `\Device\PhysicalMemory` blocked from user mode [unverified] | lockdown integrity + `STRICT_DEVMEM` | needs lockdown (see R6-01) | EPERM probes on `/dev/mem`, `/dev/cpu/*/msr` writes, `iopl` |
| R6-10 | Other processes cannot read or write the game's memory | EAC req. 8 text ("restrict other processes from reading or writing protected game process memory") | platform_security_deficiency | `ObRegisterCallbacks` handle stripping; protected processes [unverified] | BPF LSM `ptrace_access_check`, `ptrace_traceme`, `file_open`, `task_kill`; Yama ≥1 | Yama 0 (F≤44), 1 (F45, Ubuntu); no game protection by default | Attempt `ptrace`, `process_vm_readv`, `/proc/<pid>/mem`, `pidfd_getfd` against a test process under the policy |
| R6-11 | No foreign BPF tracing / `fmod_ret` / `freplace` / kprobe-override programs during protected play | derived (EAC's eBPF model) + [verifier.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/verifier.c) | platform_security_deficiency | n/a | BPF LSM `bpf` / `bpf_prog_load` / `bpf_map` policy; signed BPF verdict (6.18+); `.bpf` keyring | none enforced on any of the three | `bpftool prog list` / `bpftool link list` at launch; deny `BPF_*_GET_FD_BY_ID` to non-allowlisted processes |
| R6-12 | Close kernel-memory read paths that integrity mode leaves open | derived (F1.3) | platform_security_deficiency | n/a | Deny `/proc/kcore`, tracefs, kprobes during play; or `PROC_KCORE=n`; or confidentiality mode (breaks `BPF_CORE_READ`) | open on all three | `open("/proc/kcore")` as root → should fail in the gaming entry |
| R6-13 | Required options live in the measured, signed command line (UKI) and no weakening flags are present | derived ([CachyOS](https://wiki.cachyos.org/configuration/easy_anti_cheat/), R1/R5) | platform_security_deficiency | Measured boot + BitLocker/attestation [unverified] | UKI `.cmdline` (PCR 11) or Type-1 entry (PCR 12) | standard cmdlines lack the options | TPM event log replay; reject `nokaslr`, `iommu=pt`, `lsm=` without `bpf`, `clearcpuid=`, `proc_mem.force_override=always`, `module.sig_enforce=0`, `mitigations=off` |
| R6-14 | A Windows kernel-mode AC driver cannot run on Linux; vendor logic must become eBPF + a user-space service | EAC FAQ (no kernel module) | technical_incompatibility | AC kernel driver | eBPF LSM programs + systemd service | n/a | n/a |
| R6-15 | AC BPF LSM programs must carry a GPL-compatible license | [bpf_lsm.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/bpf_lsm.c) | publisher_authorization (vendor licensing decision) | n/a | Kernel license check | n/a | Inspect the loaded program's license / verifier log |
| R6-16 | wineserver-brokered cross-process memory access must be accounted for | derived ([Wine server/ptrace.c](https://gitlab.winehq.org/wine/wine/-/raw/master/server/ptrace.c)) | technical_incompatibility | NtRead/WriteVirtualMemory checked against the requester's handle [unverified] | Policy must tie wineserver actions to the prefix and process; Yama ≤1 | n/a | Test ReadProcessMemory from a second Windows process in the same prefix |
| R6-17 | Hibernation unavailable in the protected boot | consequence of lockdown ([hibernate.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/power/hibernate.c)) | platform_security_deficiency (UX trade-off) | n/a | — | blocked whenever lockdown is active | `cat /sys/power/state` / `systemctl hibernate` fails |
| R6-18 | No kdump in the protected boot | consequence of R6-05 ([kexec_core.c](https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_core.c)) | platform_security_deficiency (UX trade-off) | n/a | — | n/a | `/sys/kernel/kexec_crash_loaded`=0 |
| R6-19 | Exploit mitigations on (kernel IBT, KASLR, init_on_alloc, hardened usercopy, SMEP/SMAP) | derived (cost of kernel exploits) | platform_security_deficiency | CET / CFG / HVCI [unverified] | Kconfig + no weakening boot arguments | Ubuntu lacks kernel IBT | `/proc/cpuinfo` flags; cmdline audit; config |
| R6-20 | Integrity of on-disk game runtime (Proton/Wine/DXVK) | derived; not an EAC requirement | platform_security_deficiency | App Control / code integrity [unverified] | composefs, fs-verity, dm-verity + IPE/IMA | composefs on Fedora Atomic bootc; nothing on Ubuntu | `fsverity measure`; IPE policy and audit |
| R6-21 | Thunderbolt/USB4 DMA protection | derived (EAC req. 5) | platform_security_deficiency (+ firmware) | Kernel DMA Protection ([MS Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt)) | IOMMU + untrusted-device handling | depends on firmware | `iommu_dma_protection`=1 |

---

## Engineering implications for TGOS

1. **Prefer an unmodified, listed distro kernel binary.**
   - Rebuilding the kernel forces TGOS into **publisher_authorization**: Epic must recognise a TGOS key.
   - A shim-signed vendor kernel must also pass shim-review, which demands lockdown under Secure Boot.
   - Fedora's signed kernel (Fedora Secure Boot CA) or Ubuntu's (Canonical CA) already have auto-lockdown, the BPF LSM (Ubuntu from 7.0.0-39) and the IMA arch policy.
   - If TGOS needs gaming patches, copy the OGC model: ship its own kernel and get its key listed.
2. **Ship a dedicated protected boot entry as a signed UKI** with an embedded, measured command line. Minimum, matching CachyOS' working set plus F9:
   ```text
   lockdown=integrity sysctl.kernel.kexec_load_disabled=1 module.sig_enforce=1
   iommu.passthrough=0 intel_iommu=on            # intel_iommu=on is mandatory on Fedora-config kernels
   lsm=<distro list>,bpf                         # only if CONFIG_LSM lacks bpf (Ubuntu < 7.0.0-39)
   ```
   - Optional hardening, to be tested per hardware: `iommu.strict=1`, `efi=disable_early_pci_dma`, `proc_mem.force_override=ptrace`, `debugfs=off`.
   - Do not pass `nokaslr`, `iommu=pt`, `clearcpuid=`, `mitigations=off` or `nousershstk`.
   - Keep the everyday entry flexible: EAC allows separate boot entries.
3. **Ship a stronger readiness and runtime verifier than Bazzite's.**
   - Check per-group IOMMU types, keyring contents and the BPF program/link inventory.
   - Check `/proc/kcore` accessibility, Yama scope and taint bits.
   - Check that the lockdown source is the command line.
   - Run the checks at boot *and* at game launch.
4. **Load a TGOS-owned baseline BPF LSM (or SELinux) policy early in the protected entry.** This closes the integrity-mode gaps that exist before the EAC service starts:
   - deny new BPF tracing, `fmod_ret` and `freplace` loads except from allowlisted, ideally signed, loaders (systemd, sched_ext schedulers if kept, and the EAC service);
   - deny `/proc/kcore`, tracefs and kprobe creation;
   - deny writes to `iommu_groups/*/type`;
   - deny `/dev/uinput` to non-allowlisted processes (optional).

   Coordinate with Epic so the EAC service and its eBPF are allowlisted. Without coordination, TGOS' policy could block EAC itself (**publisher_authorization**).
5. **Out-of-tree drivers.** Avoid MOKs entirely: build NVIDIA open modules alongside the kernel and sign them with the kernel's ephemeral build key, as CachyOS does. Fedora's CA-only MOK policy and EAC's rule that every MOK must be well-known make akmods/DKMS unworkable in the protected entry.
6. **Ptrace policy.**
   - Keep `kernel.yama.ptrace_scope=1` in the protected entry; Fedora 45 does this already unless debug tools are installed. Wine needs `PR_SET_PTRACER` for wineserver.
   - Test 2 and 3 only after confirming Proton still works [analysis].
   - Do not rely on SELinux `deny_ptrace`, because root can toggle it.
7. **Expect user-visible costs** in the protected entry: no hibernation, no kdump, no DKMS/VFIO passthrough with `iommu=pt`, and no `/dev/mem`, MSR or PCI-config tools. Handheld TDP tools that use ryzenadj break under lockdown; that is why OGC and Bazzite hold off on handhelds.
8. **Handhelds and APUs.**
   - EAC exempts handhelds from the IOMMU rule.
   - Desktop and laptop APUs will still show an *identity* group for the iGPU (AMD quirk), and 7.4 adds PerfOpt bypass for it.
   - TGOS' verifier must whitelist exactly that device class, and the project should ask Epic whether this is acceptable.
9. **Runtime file integrity (optional, future).** Put the gaming runtime (Proton, Steam Linux Runtime) on composefs/fs-verity. Consider IPE rules such as "executables mapped into protected game processes must be fs-verity-signed". This would let an attestation cover more than the kernel. Not required by EAC today.
10. **Track upstream.** Watch the signed-BPF enforcement in LSMs (IPE BPF properties), any re-submission of Hornet, upstream hash-based module integrity, and generic Secure-Boot-to-lockdown work around `arch_get_secureboot()`. Each could change how TGOS proves BPF and module provenance.

---

## Risks and unknowns

- **EAC's exact checks are unpublished.**
  - Does it accept automatic Secure Boot lockdown, or only a `lockdown=` token? CachyOS says the command line is checked (secondary).
  - Does it accept confidentiality mode?
  - Does it accept kernels built without kexec, where no sysctl exists?
  - How does it treat identity-mapped iGPUs and Intel platform-opt-in identity domains?
  - Does it require `iommu.strict`?
- **`fmod_ret` on `security_*`** (F1.3) is source-derived and untested. If it really allows overriding `security_locked_down()` from root, lockdown is only as strong as the system's BPF-loading policy. This should be tested on Fedora 7.3.7 with `lockdown=integrity`.
- **Bazzite inferences need runtime confirmation**: lockdown is `none` by default, and a `lockdown=` boot argument works despite OGC removing lockdown from `CONFIG_LSM`. The Bazzite Yama default under F45 packaging is unknown.
- **Ubuntu 26.04 status depends on the installed kernel.** Systems still on 7.0.0-38 or earlier, or on HWE/OEM flavours not checked here, lack an active BPF LSM.
- **Wine/Proton brokering** (wineserver ptrace and `process_vm_readv`) may limit what a BPF LSM can enforce. R7 should confirm how EAC handles it.
- **Hardware variation.** Intel platform opt-in, buggy IOMMU firmware (boot slowdowns reported with `iommu=on`, [Bazzite 45 post](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)) and `efi=disable_early_pci_dma` breakage.
- **BPF signing in distro kernels.** The verdict and keyring fields are documented for 7.4-rc mainline. Their presence and behaviour in 7.3.7 and 7.0 kernels are unverified.
- **Some details remain [unverified]**: Ubuntu's exact `perf_event_paranoid` default; Fedora's `kptr_restrict`; Windows mapping details; the version that added `io_uring_disabled`. The WebSearch budget for this session ran out before these could be checked; direct fetches were used where URLs were known.

---

## Sources

All accessed 2026-12-01. Kernel sources are from `torvalds/linux` master (7.4-rc5) unless noted.

**Anchor and EAC ecosystem**
- https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 - Epic, "Awesome Gaming on Linux Without Cheating" (EAC Linux v2 requirements and FAQ), 2026-10-14.
- https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just - Bazzite `ujust check-anticheat` source (primary).
- https://api.github.com/repos/ublue-os/bazzite/commits?path=system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just&per_page=30 - commit history of that file (added 2026-10-16).
- https://universal-blue.discourse.group/t/bazzite-45-is-here/12702 - Bazzite 45 release notes (OGC kernels, anticheat checker, handheld lockdown warning).
- https://raw.githubusercontent.com/ublue-os/bazzite/main/README.md - Bazzite README (OGC kernel, Secure Boot MOK enrolment).
- https://raw.githubusercontent.com/ublue-os/bazzite/main/system_files/desktop/shared/usr/lib/bootc/kargs.d/10-bazzite-plymouth.toml - Bazzite default kargs.
- https://wiki.cachyos.org/configuration/easy_anti_cheat/ - CachyOS EAC (Linux v2) setup, boot arguments, caveats (distro primary; secondary for EAC behaviour).
- https://discourse.nixos.org/t/eac-linux-v2-requirements-vs-boot-security-work-in-549372/80560 - NixOS discussion of EAC requirements (secondary).

**Kernel releases and versions**
- https://www.kernel.org/releases.json - current mainline, stable and longterm versions.
- https://raw.githubusercontent.com/torvalds/linux/master/Makefile - master = 7.4-rc5.
- https://api.github.com/repos/torvalds/linux/compare/v5.3...000d388ed3bb - lockdown LSM first in v5.4.
- https://api.github.com/repos/torvalds/linux/compare/fc611f47f218...v5.7 - BPF_PROG_TYPE_LSM in v5.7.
- https://api.github.com/repos/torvalds/linux/compare/08389d888287...v5.13 - BPF_UNPRIV_DEFAULT_OFF in v5.13.
- https://api.github.com/repos/torvalds/linux/compare/v5.7...3db978d480e2843979a2b56f2f7da726f2b295b2 and https://api.github.com/repos/torvalds/linux/compare/3db978d480e2843979a2b56f2f7da726f2b295b2...v5.8 - `sysctl.*` boot parameters in v5.8.
- https://api.github.com/repos/torvalds/linux/compare/a42aaad2e47b23d63037bfc0130e33fc0f74cd71...v6.3 - kexec_load_limit_* in v6.3.
- https://api.github.com/repos/torvalds/linux/compare/0311507792b5...v6.12 - IPE in v6.12.

**Lockdown**
- https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h - `enum lockdown_reason`.
- https://raw.githubusercontent.com/torvalds/linux/master/security/security.c - `lockdown_reasons[]`, `security_locked_down()`.
- https://raw.githubusercontent.com/torvalds/linux/master/security/lockdown/lockdown.c - lockdown LSM, `lockdown=`, securityfs file.
- https://raw.githubusercontent.com/torvalds/linux/master/security/lockdown/Kconfig - lockdown Kconfig.
- https://raw.githubusercontent.com/torvalds/linux/master/security/lsm_init.c - early LSM handling.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/index.rst - `/sys/kernel/security/lsm`, ordering.
- https://man7.org/linux/man-pages/man7/kernel_lockdown.7.html - kernel_lockdown(7) man page.
- https://raw.githubusercontent.com/torvalds/linux/master/include/linux/secure_boot.h - generic `arch_get_secureboot()` (2026).
- https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/setup.c - mainline x86 setup (no auto-lockdown).
- https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/security/lockdown/Kconfig - Fedora `LOCK_DOWN_IN_EFI_SECURE_BOOT`.
- https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/arch/x86/kernel/setup.c - Fedora Secure Boot lockdown hook.
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/security/lockdown/Kconfig?h=master-next - Ubuntu `LOCK_DOWN_IN_SECURE_BOOT`.
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/arch/x86/kernel/setup.c?h=master-next - Ubuntu Secure Boot lockdown hook.
- https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/security/lockdown/Kconfig - OGC Kconfig without the Secure Boot option.
- https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/arch/x86/kernel/setup.c - OGC setup.c without the hook.
- https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/security/lockdown/lockdown.c - OGC `DEFINE_EARLY_LSM(lockdown)`.
- https://raw.githubusercontent.com/OpenGamingCollective/linux/v7.3.6-ogc3/security/lsm_init.c - OGC early LSM init.
- https://api.github.com/repos/OpenGamingCollective/kernel-packages/commits/af20a87079754e20d54cee5866365b9ea89a6c6d - OGC commit removing lockdown from `CONFIG_LSM` (ryzenadj).
- https://raw.githubusercontent.com/rhboot/shim-review/main/README.md - shim-review questionnaire (lockdown, ephemeral module keys).
- https://raw.githubusercontent.com/torvalds/linux/master/mm/char-mem.c - `/dev/mem` and `/dev/port` lockdown check (moved here Sept 2026).
- https://api.github.com/repos/torvalds/linux/commits?path=drivers/char/mem.c&per_page=2 - commit 9ee6e52616a3 moving mem.c.
- https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/msr.c - MSR write lockdown and `allow_writes`.
- https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/ioport.c - ioperm/iopl lockdown.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/pci/pci-sysfs.c - PCI sysfs lockdown checks.
- https://raw.githubusercontent.com/torvalds/linux/master/fs/debugfs/file.c - debugfs lockdown heuristic.
- https://raw.githubusercontent.com/torvalds/linux/master/fs/debugfs/inode.c - debugfs attribute lockdown.
- https://raw.githubusercontent.com/torvalds/linux/master/fs/tracefs/inode.c - tracefs lockdown (confidentiality).
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/trace/trace_kprobe.c - kprobe events lockdown.
- https://raw.githubusercontent.com/torvalds/linux/master/fs/proc/kcore.c - `/proc/kcore` (direct map, `CAP_SYS_RAWIO`, confidentiality gate).
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/events/core.c - perf lockdown (REGS_INTR), perf ptrace modes.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/power/hibernate.c - hibernation under lockdown.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/params.c - unsafe module parameters.
- https://raw.githubusercontent.com/microsoft/avml/main/README.md - AVML memory sources (`/proc/kcore`, `/dev/crash`, `/dev/mem`).

**Module signing, keyrings, IMA**
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/signing.c - `module_sig_check`, `sig_enforce`.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/module/Kconfig - MODULE_SIG options (no MODULE_HASHES).
- https://raw.githubusercontent.com/torvalds/linux/master/certs/system_keyring.c - builtin, secondary, machine and platform keyrings.
- https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/platform_certs/keyring_handler.c - db → platform, MOK → machine.
- https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/platform_certs/load_uefi.c - UEFI db and MokListRT loading.
- https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/platform_certs/machine_keyring.c - MokListTrustedRT handling.
- https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/Kconfig - INTEGRITY_MACHINE_KEYRING and CA restriction.
- https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_efi.c - arch policy sets module and kexec signature enforcement on Secure Boot.
- https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_policy.c - arch policy always loaded at IMA init.
- https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/ima/ima_main.c - IMA refuses `kexec_load` on Secure Boot.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/tainted-kernels.rst - taint bit table.

**kexec and sysctl**
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_core.c - kexec sysctls (late_initcall), `kexec_load_permitted`.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec.c - `kexec_load` lockdown check.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_file.c - signature verification, platform keyring fallback.
- https://raw.githubusercontent.com/torvalds/linux/master/init/main.c - `do_sysctl_args()` placement.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst - kexec_load_disabled, limits, io_uring, perf, unprivileged_bpf_disabled, kptr_restrict.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt - boot parameters (lockdown, lsm, sysctl.*, module.sig_enforce, iommu, efi, ima, cfi, proc_mem, etc.).

**BPF**
- https://raw.githubusercontent.com/torvalds/linux/master/security/Kconfig - CONFIG_LSM defaults (no Hornet).
- https://raw.githubusercontent.com/torvalds/linux/master/include/linux/lsm_hook_defs.h - LSM hook list.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/bpf_lsm.c - BPF LSM disabled and sleepable hooks, GPL requirement.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/syscall.c - prog load capabilities, `security_bpf`, tracing link ops.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/verifier.c - `check_attach_modify_return` (`security_` prefix), signature verification.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/bpf/helpers.c - `bpf_copy_from_user_task`, lockdown-gated helpers.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/trace/bpf_trace.c - `bpf_probe_write_user` and `bpf_override_return` gating.
- https://raw.githubusercontent.com/torvalds/linux/master/include/linux/bpf.h - `bpf_sig_verdict` and keyring enums.
- https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/bpf.h - `signature`, `signature_size`, `keyring_id` UAPI.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/bpf/prog_lsm.rst - BPF LSM docs.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/bpf/signing.rst - BPF signing, verdict, `.bpf` keyring.
- https://lwn.net/Articles/1040203/ - LWN 6.18 merge window part 1 (signed BPF merged) (secondary).
- https://lwn.net/Articles/1038961/ - LWN posting of "Signed BPF programs" v5 (secondary).
- https://ratatoskr.run/linux-security-module/2026/06/17086264/t - LSM list thread: Linus declines Hornet (secondary mirror).
- https://docs.ebpf.io/linux/concepts/token/ - BPF token (v6.9) (secondary).
- https://api.launchpad.net/1.0/bugs/2166235 - Ubuntu bug: append bpf to CONFIG_LSM (rationale, silent-failure trap).

**Process memory access paths and LSMs**
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/ptrace.c - `__ptrace_may_access` (same-thread-group exemption).
- https://raw.githubusercontent.com/torvalds/linux/master/mm/process_vm_access.c - `process_vm_*` access mode.
- https://raw.githubusercontent.com/torvalds/linux/master/fs/proc/base.c - `/proc/<pid>/mem` open and `proc_mem.force_override`.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/pid.c - `pidfd_getfd` access mode.
- https://raw.githubusercontent.com/torvalds/linux/master/mm/madvise.c - `process_madvise` access mode.
- https://raw.githubusercontent.com/torvalds/linux/master/kernel/kcmp.c - kcmp access mode.
- https://raw.githubusercontent.com/torvalds/linux/master/security/yama/yama_lsm.c - Yama scopes implementation.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/Yama.rst - Yama docs.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/ipe.rst - IPE docs.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/userspace-api/landlock.rst - Landlock ptrace restrictions and ABI.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/device-mapper/verity.rst - dm-verity signatures.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/filesystems/fsverity.rst - fs-verity builtin signatures.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/vm.rst - `unprivileged_userfaultfd`.
- https://gitlab.winehq.org/wine/wine/-/raw/master/server/ptrace.c - wineserver ptrace and `process_vm_readv` memory access.
- https://gitlab.winehq.org/wine/wine/-/raw/master/dlls/ntdll/unix/server.c - client `PR_SET_PTRACER(server_pid)`.

**Exploit mitigations**
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/arch/x86/shstk.rst - CET shadow stack docs.
- https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/Kconfig - X86_KERNEL_IBT, X86_USER_SHADOW_STACK.
- https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/cpu/common.c - SMEP/SMAP setup, CR4 pinning, clearcpuid taint.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/arch/x86/cpuinfo.rst - clearcpuid documentation.
- https://raw.githubusercontent.com/torvalds/linux/master/lib/Kconfig.debug - STRICT_DEVMEM / IO_STRICT_DEVMEM.
- https://www.willsroot.io/2022/12/entrybleed.html - EntryBleed KASLR bypass (CVE-2022-4543) (secondary).

**IOMMU / DMA**
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/iommu.c - default domain selection, messages, sysfs type store, untrusted handling.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/iommu.c - dmar_policy, platform opt-in, device default domain.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/Kconfig - INTEL_IOMMU_DEFAULT_ON.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/dmar.c - `dmar%d` naming.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/Kconfig - default domain type choice.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/amd/iommu.c - APU iGPU identity quirk, PerfOpt.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/amd/init.c - `ivhd%d` naming, PerfOpt enable bit.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/dma-iommu.c - untrusted device bouncing and flush-queue fallback.
- https://raw.githubusercontent.com/torvalds/linux/master/arch/x86/kernel/pci-dma.c - x86 `pci_iommu_init` rootfs_initcall.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/sysfs-kernel-iommu_groups - iommu group type ABI.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/thunderbolt.rst - Thunderbolt IOMMU DMA protection.
- https://raw.githubusercontent.com/torvalds/linux/master/drivers/firmware/efi/Kconfig - EFI_DISABLE_PCI_DMA.
- https://mixed-news.com/en/amd-perfopt-iommu-dma-containment-default-linux-apus/ - AMD PerfOpt article (secondary).

**Distro configuration**
- https://src.fedoraproject.org/rpms/kernel/raw/f45/f/kernel-x86_64-fedora.config - Fedora 45 kernel config (identical f44/f43).
- https://src.fedoraproject.org/rpms/kernel/raw/f44/f/kernel-x86_64-fedora.config - Fedora 44 kernel config.
- https://src.fedoraproject.org/rpms/kernel/raw/f43/f/kernel-x86_64-fedora.config - Fedora 43 kernel config.
- https://src.fedoraproject.org/rpms/kernel/raw/rawhide/f/kernel-x86_64-fedora.config - Fedora rawhide kernel config.
- https://src.fedoraproject.org/rpms/kernel/raw/f45/f/kernel.spec - Fedora 45 kernel version.
- https://src.fedoraproject.org/rpms/kernel/raw/rawhide/f/kernel.spec - rawhide kernel version.
- https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/x86/CONFIG_INTEL_IOMMU_DEFAULT_ON - Red Hat/Fedora fragment (not set).
- https://src.fedoraproject.org/rpms/elfutils/raw/f45/f/elfutils.spec - Fedora 45 yama-ptrace-enable.
- https://src.fedoraproject.org/rpms/elfutils/raw/f44/f/elfutils.spec - Fedora 44 default-yama-scope.
- https://fedoraproject.org/wiki/Changes/Restrict_ptrace_by_default - Fedora 45 Change.
- https://bugzilla.redhat.com/rest/bug/2448388?include_fields=summary,status,creation_time - tracker for that Change.
- https://fedoraproject.org/wiki/Features/SELinuxDenyPtrace - SELinux deny_ptrace boolean.
- https://fedoraproject.org/wiki/Changes/ComposefsAtomicDesktops - composefs default for Atomic Desktops (F42).
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=master-next - Ubuntu 26.04 kernel annotations (current).
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=Ubuntu-7.0.0-15.15 - early 26.04 annotations (no bpf).
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=Ubuntu-7.0.0-38.38 - last annotations without bpf.
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=Ubuntu-7.0.0-39.39 - first annotations with bpf.
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/changelog?h=master-next - Ubuntu 26.04 kernel changelog.
- https://api.launchpad.net/1.0/bugs/1951440 - Ubuntu Intel IOMMU default-on.
- https://api.launchpad.net/1.0/bugs/1980484 - Ubuntu disables kernel IBT (NVIDIA precompiled binaries).
- https://git.launchpad.net/ubuntu/+source/procps/plain/debian/sysctl.d/55-ptrace.conf?h=ubuntu/resolute - Ubuntu Yama scope 1.
- https://git.launchpad.net/ubuntu/+source/procps/plain/debian/sysctl.d/55-kernel-hardening.conf?h=ubuntu/resolute - Ubuntu kptr_restrict=1.
- https://github.com/OpenGamingCollective/kernel-packages/tree/main/config - OGC config overlays (ogc/fedora set and unset).
- https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/config/fedora.config.set - OGC CONFIG_LSM for Fedora flavour.
- https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/config/ogc.config.unset - OGC unsets INTEGRITY_CA_MACHINE_KEYRING.
- https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/.github/workflows/fedora.yaml - OGC build uses Fedora kernel-core config as base.
- https://raw.githubusercontent.com/OpenGamingCollective/kernel-packages/main/fedora/kernel.spec - OGC Fedora spec (single monolithic patch).
- https://api.github.com/repos/OpenGamingCollective/linux/tags?per_page=30 - OGC kernel tags.

**Windows equivalents**
- https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt - Kernel DMA Protection.
- https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-obregistercallbacks - ObRegisterCallbacks.
- https://learn.microsoft.com/en-us/windows/security/hardware-security/enable-virtualization-based-protection-of-code-integrity - Memory integrity (HVCI).
- https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later- - Kernel-mode code signing policy.
