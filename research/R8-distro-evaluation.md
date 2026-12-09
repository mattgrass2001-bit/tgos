# R8: Choosing a base distribution for TGOS (status on 2026-12-01)

Research ID: R8. Accessed: 2026-12-01. Anchor document: Epic's announcement "Awesome Gaming on Linux Without Cheating" (2026-10-14) ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)). I fetched S1 again on 2026-12-01 and compared it with the workflow's copy. The text is the same, so the well-known key list has not changed since 2026-10-14.

Conventions:
- **Primary** means vendor or project documentation, a repository, a kernel config, or a maintainer post. **Secondary** means news, blogs or forum users, and is marked as such.
- **[inference]** marks my own reasoning from evidence. **[unverified]** marks something I could not confirm against a primary source.
- Kernel-config facts come from the distributions' own config trees, fetched today.
- The web-search budget ran out near the end of this research. A few items therefore rest on search-result snippets and are marked "(snippet)".

---

## Summary

- **Readiness ranking.** For a derived distribution that must keep an upstream-signed kernel, the **Universal Blue family (Bazzite first, then Bluefin and Aurora)** is the strongest base for TGOS today.
  - Its key ("Universal Blue") is on Epic's list ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
  - Bazzite says Epic made it an accepted well-known signing key, and Bazzite 45 (2026-11-03) ships `ujust check-anticheat` ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)).
  - Universal Blue ships NVIDIA kernel modules signed with its own key ([S13](https://github.com/ublue-os/akmods)).
  - Its OCI images are signed with cosign and updated through bootc or rpm-ostree, with rollback ([S6](https://github.com/ublue-os/bazzite/blob/main/README.md), [S18](https://github.com/ublue-os/image-template)).
  - None of the evaluated distributions meets all eight EAC v2 requirements out of the box. Every candidate needs at least some kernel arguments, at minimum to disable kexec explicitly.
- **Signing keys of the major distributions.**
  - **Fedora** (Workstation, KDE and Atomic), **Ubuntu 26.04/26.10**, **openSUSE Tumbleweed/Aeon/Kalpa** and **Debian 13** all boot through shim with a CA on Epic's list. Their stock kernels all switch on integrity-mode lockdown automatically when Secure Boot is on ([S22](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT), [S33](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/arch/x86/kernel/setup.c), [S37](https://github.com/SUSE/kernel-source/blob/stable/config/x86_64/default), [S42](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/config/config)).
  - They differ on NVIDIA:
    - Ubuntu (Canonical-signed `linux-modules-nvidia-*`) and openSUSE (`*-signed` KMPs) have an NVIDIA path signed with a listed key ([S34](https://documentation.ubuntu.com/server/how-to/graphics/install-nvidia-drivers/), [S38](https://sndirsch.github.io/nvidia/2025/07/16/nvidia-drivers.html)).
    - Fedora and Debian do not. RPM Fusion's akmods and Debian's DKMS sign with a locally generated MOK, which is not well-known ([S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992), [S30](https://fedoraproject.org/wiki/Changes/NvidiaInstallationWithSecureboot), [S44](https://wiki.debian.org/SecureBoot)).
    - RPM Fusion's NVIDIA maintainer said he has no interest in shipping pre-signed modules for EAC v2. The Fedora Project Leader expects MOK-signed drivers to be a problem ([S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992)).
- **Default-configuration gaps confirmed in the distributions' own config trees:**
  - **Ubuntu 26.04 LTS** does not activate the BPF LSM by default (`CONFIG_LSM` has no `bpf`). Ubuntu 26.10 adds it ([S31](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations), [S32](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/stonking/plain/debian.master/config/annotations)).
  - **openSUSE** kernels (Tumbleweed 7.3.7, Leap 16.0) default to **IOMMU passthrough** (`CONFIG_IOMMU_DEFAULT_PASSTHROUGH=y`), which fails requirement 5 unless `iommu.passthrough=0` is added ([S37](https://github.com/SUSE/kernel-source/blob/stable/config/x86_64/default)).
  - **Fedora** does not turn on Intel VT-d by default (`CONFIG_INTEL_IOMMU_DEFAULT_ON` is unset) ([S24](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_INTEL_IOMMU_DEFAULT_ON)).
  - **Bazzite's OGC kernel** has no automatic lockdown under Secure Boot. Its lockdown Kconfig lacks the option, and users report `none` with Secure Boot on ([S12](https://github.com/OpenGamingCollective/linux/blob/ogc-7.2.y/security/lockdown/Kconfig), [S4](https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704)).
  - Every distribution leaves **kexec enabled** by default.
- **Projects publicly working towards EAC v2:**
  - **Bazzite/Universal Blue**: key accepted, readiness checker shipped ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702), [S3](https://github.com/ublue-os/bazzite/pull/6065)).
  - **Nobara**: Secure Boot support since October 2026, separate `kernel-eac` signed by a "Nobara EAC CA", developed "while working with Epic" ([S45](https://wiki.nobaraproject.org/secureboot), [S46](https://wiki.nobaraproject.org/FAQ/FAQ)).
  - **CachyOS**: November 2026 release adds `linux-cachyos-eac`, a CachyOS-signed systemd-boot, and `eac-setup`/`eac-status` ([S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/), [S48](https://cachyos.org/blog/2611-november-release/)).
  - **The CachyOS and Nobara EAC CAs are not on Epic's published list.** Nobara's model also enrolls local DKMS/akmods keys as MOKs for its normal kernel. That conflicts with Epic's FAQ rule that every MOK must be well-known, unless Epic has privately accepted the model [unverified].
- **Cannot meet EAC v2 as shipped:** **Pop!_OS 26.04** and **ChimeraOS** tell users to disable Secure Boot ([S50](https://system76.com/download-pop/), [S51](https://chimeraos.org/download/)). Epic says the **Steam Deck** lacks the required features ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)). **SteamOS** installs reportedly require Secure Boot off (secondary).
- **Recommendation.** Build TGOS as a **bootc-derived image `FROM ghcr.io/ublue-os/bazzite*` (pinned by digest)**:
  - Keep the Universal-Blue-signed kernel, the ublue akmods, and Fedora's shim and GRUB byte-for-byte.
  - Ship the EAC kernel-argument profile through `/usr/lib/bootc/kargs.d` ([S19](https://bootc-dev.github.io/bootc/building/bootc-kernel-arguments.7.html)).
  - Add MOK hygiene, firmware checks and a readiness verifier.
  - Hedge with a Fedora-kernel flavour built like Aurora/Bluefin, which carries both Fedora and Universal Blue signatures ([S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh)).
  - Keep Ubuntu 26.04/26.10 as the contingency base, because Canonical signs its NVIDIA modules.

---

## Findings

### 1. Cross-cutting facts that decide the evaluation

#### 1.1 What Epic requires and how "well-known" interacts with shim and MOK

- **The eight requirements** ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)):
  1. A signed kernel and signed modules, including out-of-tree modules such as NVIDIA. Modules must be "built by an organization and signed with a well-known key".
  2. TPM 2.0 enabled.
  3. Secure Boot enabled, with only well-known keys used to boot.
  4. Measurements from measured boot present.
  5. IOMMU enabled in firmware and kernel, with passthrough disabled. This applies to non-handheld devices only.
  6. Lockdown in integrity mode, explicitly enabled at boot.
  7. kexec explicitly disabled at boot.
  8. The BPF LSM loaded and active.
- **The well-known list:** Canonical Master CA, Fedora Secure Boot CA, Universal Blue, Debian Secure Boot CA, openSUSE Secure Boot CA, SUSE Linux Enterprise Secure Boot CA, Rocky Linux Secure Boot Root CA, Microsoft UEFI CA, and AlmaLinux Secure Boot CA ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- **MOK rule.** All enrolled MOKs must be well-known, because MOKs are normally trusted for module verification. User keys belong in `db`. A separate boot entry for play is acceptable ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) FAQ).
- **Why the MOK rule matters on every major distro:** each one builds with `CONFIG_INTEGRITY_MACHINE_KEYRING=y`, which trusts MOKs in the kernel's `.machine` keyring:
  - Fedora: [S69](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/CONFIG_INTEGRITY_MACHINE_KEYRING)
  - Ubuntu: [S31](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations)
  - openSUSE: [S37](https://github.com/SUSE/kernel-source/blob/stable/config/x86_64/default)
  - Debian: [S42](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/config/config)
- **Real-world MOK failures.** Bazzite users' checker runs flagged stale MOKs from Ventoy and old installs (`grub`, "Ventoy Secure Boot Root CA") as not well-known. Bazzite then changed the checker to confirm a key is unused before suggesting deletion (PR #6234 on unstable, 2026-11-04) ([S4](https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704)).
- **How a verifier can tell what actually booted.**
  - shim measures MokList and the certificates used for verification into the TPM event log.
  - CachyOS's `eac-status` reads "which certificates the firmware used to verify the boot (from the TPM event log)". It treats a Microsoft certificate there as normal, because GPU option ROMs use it ([S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
  - Nobara states the same principle: the firmware records which CA verified GRUB and the kernel ([S45](https://wiki.nobaraproject.org/secureboot)).
  - [inference] A stale or extra MOK is visible to the anti-cheat even if it is never used.

#### 1.2 Kernel defaults that decide requirements 5 to 8, per distribution kernel (primary config evidence)

| Distribution kernel (version seen) | Auto-lockdown under Secure Boot | BPF LSM active by default (`CONFIG_LSM`) | Intel VT-d on by default | IOMMU default domain | kexec | Evidence |
|---|---|---|---|---|---|---|
| Fedora 45 (kernel-ark `os-build`, `fedora-7.2`, `fedora-7.3` / 7.3.7) | **Yes, integrity**: `CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT=y`; `setup.c` calls lockdown with `LOCKDOWN_INTEGRITY_MAX` when EFI Secure Boot is on | **Yes**: `"lockdown,yama,integrity,selinux,bpf,landlock,ipe"` | **No** (`CONFIG_INTEL_IOMMU_DEFAULT_ON` unset) | Translated, lazy (`DMA_LAZY=y`, passthrough unset) | Enabled (`KEXEC=y`, `KEXEC_FILE=y`, `KEXEC_SIG=y`) | [S22](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT), [S23](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/fedora/generic/CONFIG_LSM), [S24](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_INTEL_IOMMU_DEFAULT_ON), [S25](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/arch/x86/kernel/setup.c) |
| Bazzite 45 (OGC kernel 7.2.15; LTS 6.18.60 for NVIDIA LTS images) | **No**: OGC branches (`ogc-7.2.y`, `ogc-7.3.y`, `ogc-lts`) have no Secure-Boot lockdown option; users see `Lockdown mode is 'none'` with Secure Boot on | **Yes**: OGC overlay sets `"yama,integrity,selinux,bpf,landlock,ipe"`; checker passes | Probably no (Fedora base config; checker suggests `intel_iommu=on`) [inference] | Translated (checker passes on desktops) | Enabled (checker fails by default) | [S11](https://github.com/OpenGamingCollective/kernel-packages/blob/main/config/fedora.config.set), [S12](https://github.com/OpenGamingCollective/linux/blob/ogc-7.2.y/security/lockdown/Kconfig), [S4](https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704), [S5](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just) |
| Bluefin / Aurora (Fedora `main`, `coreos-stable` or `coreos-testing` kernels, Fedora signature kept plus ublue signature added; Bluefin `hwe` flavours use the Bazzite kernel instead) | Yes (Fedora kernel) | Yes | No | Translated, lazy | Enabled | [S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh), [S16](https://github.com/ublue-os/bluefin/blob/main/Containerfile), [S17](https://github.com/ublue-os/aurora/blob/main/Justfile) |
| Ubuntu 26.04 LTS "resolute" (7.0) | **Yes, integrity**: `CONFIG_LOCK_DOWN_IN_SECURE_BOOT=y`; `setup.c` uses `LOCKDOWN_INTEGRITY_MAX` | **No**: `"landlock,lockdown,yama,integrity,apparmor"` (`CONFIG_BPF_LSM=y` but not in the list) | **Yes** (`amd64: y`) | Translated, lazy | Enabled (`KEXEC_SIG=y`) | [S31](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations), [S33](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/arch/x86/kernel/setup.c) |
| Ubuntu 26.10 "stonking" (7.3) | Yes | **Yes**: `"landlock,lockdown,yama,integrity,apparmor,bpf"` | Yes | Translated, lazy | Enabled | [S32](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/stonking/plain/debian.master/config/annotations) |
| openSUSE Tumbleweed (SUSE `stable` branch, 7.3.7) | Yes (`CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT=y`) | Yes: `"landlock,lockdown,yama,loadpin,safesetid,integrity,apparmor,selinux,smack,tomoyo,bpf"` | No | **Passthrough** (`CONFIG_IOMMU_DEFAULT_PASSTHROUGH=y`) | Enabled | [S37](https://github.com/SUSE/kernel-source/blob/stable/config/x86_64/default) |
| openSUSE Leap 16.0 (`SL-16.0`, 6.12) | Yes | Yes: `"landlock,lockdown,yama,integrity,selinux,bpf"` | n/a | **Passthrough** | n/a | [S37b](https://github.com/SUSE/kernel-source/blob/SL-16.0/config/x86_64/default) |
| Debian 13 "trixie" (6.12; 13.8 released 2026-11-21) | Yes (Debian patch `efi-lock-down-the-kernel-if-booted-in-secure-boot-mo`; `CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT=y`) | Yes: `"landlock,lockdown,yama,loadpin,safesetid,integrity,apparmor,selinux,smack,tomoyo,bpf,ipe"` | **On except integrated GPU** (Debian patch; `CONFIG_INTEL_IOMMU_DEFAULT_ON_INTGPU_OFF=y`) | Translated, lazy (upstream x86 default) | Enabled | [S42](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/config/config), [S42b](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/config/kernelarch-x86/config), [S42c](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/series), [S43](https://www.debian.org/News/) |
| Nobara `kernel-eac` (7.3.1-202.eac / 6.18.60 LTS) | Set on the command line, and the kernel enforces it "itself" | Yes, via `lsm=` | `intel_iommu=on` | `iommu.passthrough=0` | Disabled on the command line | [S45](https://wiki.nobaraproject.org/secureboot) |
| CachyOS `linux-cachyos-eac` (7.3.x) | Set on the command line | Yes, via `lsm=landlock,lockdown,yama,integrity,bpf` | `intel_iommu=on` | `iommu.passthrough=0` | `sysctl.kernel.kexec_load_disabled=1` | [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/) |

Secondary corroboration: a FOSS Linux test (VMs, so no Secure Boot or TPM) recorded `/sys/kernel/security/lsm` as `lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm` on Fedora 45 and `lockdown,capability,landlock,yama,apparmor,bpf,ima,evm` on Ubuntu 26.10 ([S54](https://www.fosslinux.com/164184/anti-cheat-on-linux-what-works.htm), secondary).

Interpretation:
- Every distribution can reach requirements 5 to 8 with kernel arguments alone, without re-signing anything.
- The kernel documentation gives the semantics:
  - `lockdown={integrity|confidentiality}` ([S62](https://www.kernel.org/doc/html/latest/admin-guide/kernel-parameters.html))
  - `iommu.passthrough=0` means "use IOMMU translation" ([S62](https://www.kernel.org/doc/html/latest/admin-guide/kernel-parameters.html))
  - `sysctl.*=` is applied "right before loading the init process" ([S62](https://www.kernel.org/doc/html/latest/admin-guide/kernel-parameters.html))
  - `kexec_load_disabled` is a one-way toggle that blocks both `kexec_load` and `kexec_file_load` ([S61](https://www.kernel.org/doc/html/latest/admin-guide/sysctl/kernel.html))
- [inference] Epic's word "explicitly" probably means the setting should appear on the **measured** command line. GRUB measures it into PCR 8 and systemd-boot into PCR 12. Nobara and CachyOS both encode every requirement as kernel arguments in a dedicated EAC entry ([S45](https://wiki.nobaraproject.org/secureboot), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)). TGOS should follow that pattern even on kernels that lock down automatically.

#### 1.3 Integrity versus confidentiality, and the side effects of lockdown

- **What integrity mode blocks.** In the kernel's `enum lockdown_reason`, everything up to `LOCKDOWN_INTEGRITY_MAX` is blocked in integrity mode ([S63](https://github.com/torvalds/linux/blob/master/include/linux/security.h)):
  - unsigned modules, `/dev/mem`, and kexec of unsigned images
  - hibernation
  - raw PCI access, I/O ports, MSRs and ACPI table overrides
  - module parameters, and `bpf_probe_write_user`
- **What confidentiality adds.** Confidentiality additionally blocks kprobes, **`LOCKDOWN_BPF_READ_KERNEL`**, perf and tracefs ([S63](https://github.com/torvalds/linux/blob/master/include/linux/security.h)).
  - [inference] Choosing confidentiality could break the anti-cheat's own eBPF programs if they read kernel memory. Epic asks for integrity specifically.
  - Bazzite's checker currently accepts confidentiality as a pass ([S3](https://github.com/ublue-os/bazzite/pull/6065)). TGOS should require **exactly** `integrity`.
- **Handheld tools.** Bazzite 45 tells handheld users to hold off on enabling lockdown while it works on a solution ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)). Nobara lists what does not work in its EAC kernel: hibernation, kexec, `/dev/mem` tools and unsigned drivers ([S45](https://wiki.nobaraproject.org/secureboot)).
  - [inference] The handheld problem is probably TDP, fan or RGB tools that use `/dev/mem`, MSRs, I/O ports or ACPI calls, all of which integrity mode blocks.
  - One project notes that `ryzenadj`-based TDP control requires Secure Boot off ([SimpleDeckyTDP](https://github.com/aarron-lee/SimpleDeckyTDP), secondary).
  - An AMD "DPTCi" kernel driver has been proposed to replace userspace `acpi_call`/`ryzenadj` access ([Phoronix, snippet](https://phoronix.com/news/amd-dptci-linux-driver), secondary).

#### 1.4 Who signs NVIDIA (out-of-tree) modules

| Path | Signed by | On Epic's list? | Evidence |
|---|---|---|---|
| Ubuntu `linux-modules-nvidia-<branch>-<flavour>` (prebuilt) | Canonical. Ubuntu's docs say DKMS builds are not signed with Canonical's key | **Yes** | [S34](https://documentation.ubuntu.com/server/how-to/graphics/install-nvidia-drivers/) |
| openSUSE `nvidia-open-driver-G06/G07-signed-*-kmp` (prebuilt, "secureboot-signed") | openSUSE/SUSE build key [exact CA unverified; check with `modinfo -F signer nvidia`] | **Probably yes** (openSUSE or SUSE CA) | [S38](https://sndirsch.github.io/nvidia/2025/07/16/nvidia-drivers.html) |
| Universal Blue akmods (`nvidia`, `nvidia-open`, plus xone, v4l2loopback, wheels, etc.) used by Bazzite/Bluefin/Aurora `-nvidia*` images | "ublue kernel" key (the same key that signs Bazzite's kernel) | **Yes** ("Universal Blue") | [S13](https://github.com/ublue-os/akmods), [S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh), [S15](https://github.com/ublue-os/akmods/blob/main/certs/public_key.der) |
| AlmaLinux 9/10 native NVIDIA open modules | AlmaLinux kernel key | Yes (AlmaLinux) | [S60](https://almalinux.org/blog/2025-08-06-announcing-native-nvidia-suport/) (snippet) |
| Fedora with RPM Fusion `akmod-nvidia` (the Fedora 41 GNOME Software flow) | Local key generated by `mokutil`/akmods, enrolled by the user as a MOK | **No** | [S30](https://fedoraproject.org/wiki/Changes/NvidiaInstallationWithSecureboot), [S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992), [S21](https://discussion.fedoraproject.org/t/easy-anti-cheat-v2-x-nvidia-the-first-anti-cheat-module-is-released-but-has-some-requirement-so-hard-for-fedora-user-with-nvidia/205055) |
| Debian `nvidia-kernel-dkms` | Local DKMS MOK (`/var/lib/dkms/mok.key`) | **No** | [S44](https://wiki.debian.org/SecureBoot) |
| Nobara `kmod-nvidia-{prod,nf}-signed-<kernel>` | Nobara EAC CA | **No** (not on the published list) | [S45](https://wiki.nobaraproject.org/secureboot) |
| CachyOS `linux-cachyos-eac-nvidia-open`, `-580xx` (signed at kernel build) | CachyOS EAC CA | **No** (not on the published list) | [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/) |

Notes on the NVIDIA paths:
- **No upstream driver soon.** The in-tree Rust "nova" driver was still not ready for end users at LPC 2026 ([Phoronix, snippet](https://www.phoronix.com/news/Nova-Driver-LPC-2026), secondary). It cannot close Fedora's NVIDIA gap in the near term.
- **Fedora's position.** Jef Spaleta (Fedora Project Leader) said he fully expects MOK-signed drivers to be a problem. He expects that Bazzite, as a "closely aligned downstream", can fill the gap ([S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992)).
- **RPM Fusion's position.** Leigh Scott (RPM Fusion NVIDIA packager) said he has zero interest in providing pre-compiled signed modules ([S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992), [S21](https://discussion.fedoraproject.org/t/easy-anti-cheat-v2-x-nvidia-the-first-anti-cheat-module-is-released-but-has-some-requirement-so-hard-for-fedora-user-with-nvidia/205055)).

#### 1.5 Measured boot

- **Epic's expectation.** Epic says systemd-boot and GRUB typically measure by default ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- **How Bazzite's checker tests it.** It counts PCR 8/9 events (GRUB) or PCR 11/12 events (systemd-boot/systemd-stub) in `/sys/kernel/security/tpm0/binary_bios_measurements`. It passes on Bazzite's Fedora GRUB ([S5](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just), [S4](https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704)). The checker also notes that an enabled SM3_256 PCR bank makes the log unreadable to `tpm2_eventlog`.
- **CachyOS's boot-manager rules** ([S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)):
  - **Limine does not measure.**
  - rEFInd and GRUB signed with the user's own key are not accepted.
  - GRUB must include the `tpm` module.
- **Ubuntu.** No primary confirmation that Ubuntu's signed GRUB measures by default. A user report that PCR 9 changes after an initramfs update suggests it does ([Launchpad comment](https://bugs.launchpad.net/ubuntu/+source/cryptsetup/+bug/1980018/comments/37), secondary) [unverified].
- **openSUSE.** User-space disk encryption (`sdbootutil` plus `systemd-pcrlock`) relies on measured boot with both GRUB2 and systemd-boot ([S39](https://news.opensuse.org/2026/03/11/dropping-pcr-oracle/)).

#### 1.6 Expiry of the Microsoft UEFI CA 2011 (affects every shim-based distribution)

- **What expired.** Microsoft Corporation KEK CA 2011 expired 2026-06-24 and Microsoft Corporation UEFI CA 2011 expired 2026-06-27 ([S59](https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/)).
- **What still works.** Already-signed shims keep booting. Future shims will be signed only with the 2023 CA, so firmware needs the 2023 certificate in `db`.
- **Distribution status.**
  - AlmaLinux and RHEL ship dual-signed x86_64 shims ([S59](https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/); [Red Hat, snippet](https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026)).
  - Fedora's and Ubuntu's shim signing status was **not verified** here.
- Epic's list names "Microsoft UEFI CA" without a year [unverified whether both the 2011 and 2023 CAs count].

#### 1.7 Epic launcher and distribution targeting

- **Launcher packaging and support.** Epic Games Launcher Preview 0.120.0 (2026-11-20) officially supports Ubuntu 22.04+, Fedora 43+ and Debian 12+. It offers a `.deb` for Ubuntu and Debian and an AppImage for Fedora; other distributions "may work" ([S56](https://www.gamingonlinux.com/2026/11/epic-games-launcher-preview-now-supported-across-fedora-ubuntu-and-debian/), secondary quoting Epic's FAQ).
- **Stated plans.** Epic's communications director said Epic plans to support Fedora, SteamOS, Cachy, Omarchy "and more" ([S55](https://www.gamingonlinux.com/2026/11/epic-games-comments-on-planned-linux-distribution-support/), secondary; [S57](https://mixed-news.com/en/epic-games-launcher-steamos-fedora-linux-support-plans/), secondary).
- **Fortnite timing.** Fortnite on Linux has no date. Epic will pilot EAC v2 in Fortnite first ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).

---

### 2. Per-distribution evaluation

#### 2.1 Bazzite 45 (Universal Blue): Fedora 45 base with the OGC kernel

- **Release and stack** ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)):
  - Released 2026-11-03, based on Fedora 45.
  - GNOME 51.1 and KDE 6.8.2, Mesa 26.2.6.
  - OGC kernels 7.2.15, plus 6.18.60 for the "NVIDIA LTS" images; 7.3.1 is in testing on unstable.
  - Bazzite reports 103,000 weekly active devices.
- **Secure Boot chain.**
  - Microsoft-signed shim → Fedora-signed GRUB [inference from the Fedora Atomic base; Bazzite docs describe shim checking Bazzite against enrolled MOKs ([S7](https://docs.bazzite.gg/General/Installation_Guide/secure_boot/))] → kernel signed by the **"ublue kernel"** certificate.
  - The certificate is self-signed: `O=Universal Blue, OU=kernel signing, CN=ublue kernel, emailAddress=security@universal-blue.org`. It is valid 2024-07-11 to 2124-06-17, with SHA-256 fingerprint `4E:5C:68:47:4C:B1:33:FD:89:84:D9:59:97:62:CE:CE:91:00:C3:E6:CD:8A:97:09:AE:AA:BD:85:DD:9E:70:D1` (I parsed `certs/public_key.der` in ublue-os/akmods and `secure_boot.der` in the Bazzite repo; they are identical) ([S15](https://github.com/ublue-os/akmods/blob/main/certs/public_key.der), [S6](https://github.com/ublue-os/bazzite/blob/main/README.md)).
  - Users must enroll the key as a **MOK** (MokManager password `universalblue`, or `ujust enroll-secure-boot-key`) ([S7](https://docs.bazzite.gg/General/Installation_Guide/secure_boot/)).
- **How the kernel is signed.** Universal Blue's `fetch-kernel.sh` **strips** existing signatures from non-Fedora kernels (OGC) and signs with each active ublue key. For Fedora `main`/`coreos` kernels it **keeps** Fedora's signature and adds ublue's ([S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh)).
- **OGC kernel builds** ([S11](https://github.com/OpenGamingCollective/kernel-packages)):
  - The build system verifies kernel.org tarball signatures and an OGC patch-signing key.
  - It cosign-signs its OCI kernel artifacts and attests build provenance (`.github/workflows/fedora.yaml`).
- **NVIDIA.** The `-nvidia` and `-nvidia-open` images carry ublue-signed kmods ([S13](https://github.com/ublue-os/akmods), [S6](https://github.com/ublue-os/bazzite/blob/main/README.md)).
- **EAC status.**
  - Bazzite says Epic made it one of the accepted well-known signing keys ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)).
  - `ujust check-anticheat` (PR #6065, merged 2026-10-16) reports PASS or FAIL for all eight requirements and treats handhelds (Valve hardware or SMBIOS chassis types 30–32) as IOMMU-exempt ([S3](https://github.com/ublue-os/bazzite/pull/6065), [S5](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)).
  - Typical defaults from user runs ([S4](https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704)):
    - Pass: signed kernel and modules, TPM, Secure Boot, measured boot, IOMMU, BPF LSM.
    - Fail: lockdown (`none`), kexec, and sometimes stale MOKs.
    - The checker's fixes are `rpm-ostree kargs` commands: `lockdown=integrity`, `sysctl.kernel.kexec_load_disabled=1`, `iommu.passthrough=0`, `intel_iommu=on`, `lsm=…,bpf` ([S5](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)).
  - Bazzite-DX's virtualization helper now sets `iommu=on` instead of `iommu=pt` "to comply with" EAC v2 ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702), [S8](https://universal-blue.discourse.group/t/setting-up-bazzite-for-eac-linux-v2/12695)).
- **Caveats** ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702), [S6](https://github.com/ublue-os/bazzite/blob/main/README.md)):
  - Handheld users should not enable lockdown yet.
  - **Steam Deck users must not enable Secure Boot**: the Deck ships with no keys enrolled.
  - A Bazzite maintainer believes the Steam Machine also lacks Secure Boot keys (community statement, [S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702) reply #10) [unverified].
- **Immutability and updates.**
  - OCI images deployed with rpm-ostree or bootc. The deployment reference is `ostree-image-signed:docker://ghcr.io/ublue-os/bazzite:stable` ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702) thread, [S4](https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704)).
  - Images are cosign-signed, verifiable with the repo's `cosign.pub` ([S6](https://github.com/ublue-os/bazzite/blob/main/README.md)).
  - Rollback to any build from the last 90 days via `brh`, a front end to `rpm-ostree` ([S9](https://docs.bazzite.gg/Installing_and_Managing_Software/Updates_Rollbacks_and_Rebasing/bazzite_rollback_helper/)).
  - composefs is a Fedora Atomic default since F42 ([S28](https://fedoramagazine.org/whats-new-for-fedora-atomic-desktops-in-fedora-42/)); Bazzite inheriting it is [inference].
- **Gaming stack** ([S6](https://github.com/ublue-os/bazzite/blob/main/README.md), [S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)):
  - HDR and VRR available by default.
  - Steam Gaming Mode (gamescope session) on `-deck` images.
  - InputPlumber and OpenGamepadUI for handhelds, with broad handheld support (Ally X20, Acer Atlas 8).
  - Patched Mesa for gamescope frame control.
  - Bazzite joined the Open Gaming Collective (OGC) on 2026-01-28 and adopted its shared kernel ([S10](https://universal-blue.discourse.group/t/a-brighter-future-for-bazzite/11575)).

#### 2.2 Universal Blue Bluefin and Aurora

- **Bases and kernels.**
  - Bluefin builds from `ghcr.io/ublue-os/silverblue-main`. Its Justfile picks the kernel flavour by tag ([S16](https://github.com/ublue-os/bluefin/blob/main/Containerfile)):
    - `stable` tags: `coreos-stable`
    - other tags: `main`
    - `hwe` flavours: the `bazzite` akmods flavour, which I assume means the Bazzite/OGC kernel [inference]
  - Aurora uses `main`, or `coreos-testing` "until coreos-stable moves to Fedora 45" ([S17](https://github.com/ublue-os/aurora/blob/main/Justfile)).
  - Apart from Bluefin's `hwe` flavours, both use **Fedora-built kernels** that keep Fedora's signature and gain the ublue signature ([S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh)).
- **Consequences.**
  - Both keys in the chain (Fedora Secure Boot CA and Universal Blue) are on Epic's list.
  - Fedora's automatic integrity lockdown under Secure Boot applies ([S22](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT)).
  - The kernel can boot without the ublue MOK, but ublue kmods (v4l2loopback, NVIDIA) need the ublue key enrolled. A third-party PR found Bluefin and Aurora missing this step ([tuna-os/wootc PR #676](https://github.com/tuna-os/wootc/pull/676), secondary/snippet).
- **Signing and verification.** Images are cosign-signed. Aurora's repository carries `quay.io-fedora-ostree-desktops.pub` to verify Fedora's base images ([S17](https://github.com/ublue-os/aurora/blob/main/Justfile)).
- **Gaming.** Bluefin and Aurora are general desktops; Universal Blue's gaming focus is Bazzite.

#### 2.3 Fedora Workstation and Fedora KDE Plasma Desktop 45

- **Release.** Fedora 45 was released 2026-11-03 ([S26](https://fedoramagazine.org/announcing-fedora-linux-45/)) with GNOME 51 and Linux 7.2 at release ([Phoronix, snippet](https://phoronix.com/news/Fedora-45-Released), secondary). kernel-ark now also has a `fedora-7.3` branch (7.3.7) ([GitLab branches](https://gitlab.com/cki-project/kernel-ark/-/branches)).
- **Secure Boot.** Microsoft → Fedora shim → GRUB and kernel signed by the **Fedora Secure Boot CA**. No MOK is needed for the stock kernel.
- **Defaults** (section 1.2): integrity lockdown automatic under Secure Boot; BPF LSM active; Intel IOMMU off by default; kexec enabled.
- **Fedora users' observations** ([S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992)):
  - Users confirmed automatic lockdown through GNOME's Device Security report.
  - Fedora Project Leader Jef Spaleta said that with in-tree drivers, Fedora should be "some kernel commandline settings away", for example through a selectable boot entry.
- **NVIDIA.** Fedora 41's GNOME Software flow has the user sign RPM Fusion's NVIDIA modules with a locally created MOK ([S30](https://fedoraproject.org/wiki/Changes/NvidiaInstallationWithSecureboot)). That key is **not well-known**, so EAC v2 fails for NVIDIA users on Fedora proper.
- **Atomic flavours and updates** (Silverblue, Kinoite, COSMIC Atomic):
  - The Fedora 45 Atomic Desktops still use rpm-ostree.
  - Bootable-container (bootc) images are being readied but are not yet official.
  - "Fedora Remix" container images for easier derivation are in progress ([S27](https://fedoramagazine.org/whats-new-for-fedora-atomic-desktops-in-fedora-linux-45/)).
  - composefs has been the default since F42, and the unofficial container images are cosign-signed ([S28](https://fedoramagazine.org/whats-new-for-fedora-atomic-desktops-in-fedora-42/)).
  - "Sealed" test images (systemd-boot plus a signed UKI plus composefs with fs-verity, managed by bootc) exist but are signed with **test keys, not Fedora's** ([S29](https://fedoramagazine.org/sealed-atomic-desktops-test-images/)).
  - [inference] Once Fedora signs UKIs, a derivative could not change the initrd or command line inside the UKI without re-signing it. A distribution without a listed key would therefore lose the ability to customise. Today's GRUB and BLS layout keeps the kernel signed while the initramfs and command line are only measured.
- **Gaming.** Steam comes from RPM Fusion or Flathub, with no gamescope session by default [general]. Kinoite shipped Plasma 6.7 at release, with 6.8 expected right after ([S27](https://fedoramagazine.org/whats-new-for-fedora-atomic-desktops-in-fedora-linux-45/)).

#### 2.4 Ubuntu 26.04 LTS "Resolute Raccoon" and 26.10 "Stonking Stingray"

- **Releases.**
  - 26.04 LTS was released in April 2026 with Linux 7.0 ([Canonical blog, snippet](https://canonical.com/blog/2026/04/23/canonical-releases-ubuntu-26-04-lts-resolute-raccoon/); [Ubuntu Discourse, snippet](https://discourse.ubuntu.com/t/26-04-lts-resolute-raccoon-shipping-with-the-final-7-0-linux-kernel/80838)).
  - 26.10 was released mid-October 2026 with Linux 7.3 and has 9 months of support ([Phoronix, snippet](https://phoronix.com/news/Ubuntu-26.10-Released), secondary).
- **Security posture in 26.04** ([S35](https://ubuntu.com/blog/ubuntu-26-04-lts-security-updates)):
  - TPM-backed full-disk encryption is generally available.
  - NX is enabled across Secure Boot variants.
  - A Security Center shows Secure Boot and encryption state.
- **Secure Boot.** shim → GRUB and kernel signed under the **Canonical Ltd. Master Certificate Authority** (on Epic's list).
- **Kernel defaults** ([S31](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations), [S32](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/stonking/plain/debian.master/config/annotations), [S33](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/arch/x86/kernel/setup.c)):
  - Automatic integrity lockdown under Secure Boot.
  - Intel IOMMU on by default; translated DMA.
  - kexec enabled. A secondary run of 26.10 showed `crashkernel=` reserved on the default command line, which implies kdump expects kexec [inference] ([S54](https://www.fosslinux.com/164184/anti-cheat-on-linux-what-works.htm)).
  - **BPF LSM: inactive on 26.04, active on 26.10.**
- **NVIDIA.** Prebuilt, **Canonical-signed** modules through `ubuntu-drivers` or `linux-modules-nvidia-*`. This is the best NVIDIA path that needs no MOK ([S34](https://documentation.ubuntu.com/server/how-to/graphics/install-nvidia-drivers/)).
- **Immutability.** None by default: apt updates, no atomic images or rollback [general]. Not image-based.
- **Statements.** I found no Canonical statement on EAC v2. Search returned only secondary coverage of community debate.

#### 2.5 SteamOS 3.9.x (Valve)

- **Current release.** SteamOS 3.9.5 became stable on 2026-10-23/24: Linux 7.2, Plasma 6.7.3, preliminary hibernation support, revoked compromised eMudhra CAs ([S53](https://www.gamingonlinux.com/2026/10/steamos-3-9-5-released-with-plasma-6-7-linux-7-2-security-fixes-better-steam-frame-wireless-adapter-support/), secondary quoting Valve's notes). It is an A/B image-based OS with the best gamescope experience [general].
- **EAC v2 status.**
  - Epic says the **Steam Deck lacks the required features** and that it is talking with Valve ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
  - The Deck ships with Secure Boot disabled and no keys enrolled ([S6](https://github.com/ublue-os/bazzite/blob/main/README.md)). It has "no standard Secure Boot toggle", and enrolling keys can leave it unbootable ([S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
  - Installing SteamOS on your own PC (3.8+) reportedly requires Secure Boot disabled (secondary snippets, e.g. [TechSpot](https://www.techspot.com/downloads/6351-steamos.html)) [unverified against Valve].
  - Lockdown would block hibernation, which 3.9.5 is introducing [inference, S63].
- **Verdict.** Not a viable base for EAC v2 today. Monitor Valve and Epic.

#### 2.6 openSUSE Tumbleweed, Aeon and Kalpa

- **Secure Boot.** shim → GRUB2 or systemd-boot, kernel signed by the **openSUSE** key (openSUSE Secure Boot CA is on Epic's list).
- **Kernel defaults** ([S37](https://github.com/SUSE/kernel-source/blob/stable/config/x86_64/default)):
  - Automatic lockdown under Secure Boot; BPF in `CONFIG_LSM`.
  - **IOMMU passthrough by default.** This fails requirement 5 unless `iommu.passthrough=0` is added; also add `intel_iommu=on` on Intel.
  - kexec enabled.
- **NVIDIA.** Prebuilt "secureboot-signed" open KMPs (G06/G07) are recommended ([S38](https://sndirsch.github.io/nvidia/2025/07/16/nvidia-drivers.html)). The DKMS alternative needs a local MOK and fails.
- **Aeon (GNOME) and Kalpa (Plasma).**
  - Both are transactional-update systems derived from MicroOS ([S41](https://kalpadesktop.org/)).
  - **Aeon is still a Release Candidate** ([S40](https://aeondesktop.github.io/)).
  - Encryption uses systemd-boot and `sdbootutil` with `systemd-pcrlock` (TPM2 NV-index policy); `pcr-oracle` is being dropped ([S39](https://news.opensuse.org/2026/03/11/dropping-pcr-oracle/)).
- **Gaming.** Not curated. Steam comes from the repositories or Flatpak [general].
- **Statements.** None found on EAC v2.

#### 2.7 Debian 13 "trixie" (13.8)

- **Secure Boot.** Microsoft-signed shim; GRUB and kernel signed under the **Debian Secure Boot CA**. Lockdown is active under Secure Boot ([S44](https://wiki.debian.org/SecureBoot), [S42c](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/series)).
- **Kernel defaults.** BPF in `CONFIG_LSM`. Intel IOMMU on except for the integrated GPU (a Debian-specific choice) [S42b].
- **NVIDIA.** DKMS with a local MOK. The Debian wiki says DKMS modules cannot be signed with Debian's keys ([S44](https://wiki.debian.org/SecureBoot)). Fails for NVIDIA users.
- **Other.** Not image-based; conservative gaming stack. Point release 13.8 came out 2026-11-21 ([S43](https://www.debian.org/News/)).

#### 2.8 Nobara (Fedora-based, by GloriousEggroll)

- **What changed.** Secure Boot has been supported since October 2026, developed "while working with Epic Games" ([S46](https://wiki.nobaraproject.org/FAQ/FAQ)).
- **Design** ([S45](https://wiki.nobaraproject.org/secureboot)):
  - **Two CAs enrolled as MOKs:** "Nobara EAC CA" signs GRUB, `kernel-eac` and its signed drivers; "Nobara Secure Boot CA" signs the normal kernel.
  - `kernel-eac` boots with `lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 iommu.passthrough=0 intel_iommu=on` and an `lsm=` list that includes bpf.
  - It loads only Nobara-signed drivers: NVIDIA prod and new-feature branches, xone, xpad-noone, OpenRazer, wheel drivers, DisplayLink (evdi), r8125, nct6687d, and ZFS on LTS.
  - Broadcom `wl` is excluded because Epic "wouldn't accept" a blob Nobara cannot review. NVIDIA beta drivers have no signed builds.
  - The EAC kernel becomes the default boot entry once its conditions are met.
- **Conflicts with Epic's rules.**
  - `nobara-eac-enroll` also enrolls the user's **DKMS and akmods keys as MOKs** for the normal kernel and says the EAC kernel ignores them. Epic's public FAQ requires *all* MOKs to be well-known. Nobara's wiki says Epic rejected an earlier model (nobara-eac 1.0) in which the EAC boot loaded user-key drivers.
  - **Neither Nobara CA is on Epic's published list** ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) re-checked 2026-12-01).
  - Nobara swaps SELinux for AppArmor and has dropped X11 ([S46](https://wiki.nobaraproject.org/FAQ/FAQ)).
- **Verdict.** Technically the most complete "EAC mode" design among traditional distributions. It still depends on Epic listing Nobara's key and accepting its MOK model, both **publisher_authorization** items.

#### 2.9 CachyOS (Arch-based)

- **What shipped** in the November 2026 release (2026-11-22) ([S48](https://cachyos.org/blog/2611-november-release/), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)):
  - `linux-cachyos-eac` (Linux 7.3.x), signed with the CachyOS key.
  - `systemd-boot-cachyos-signed` and `cachyos-eac-signing-key`, which puts the "CachyOS EAC CA" into **db**, not MOK. This matches Epic's FAQ advice.
  - `eac-setup` and `eac-status`.
  - Prebuilt signed modules: NVIDIA open and 580xx, ZFS, r8125. DKMS does not work in the EAC entry.
- **EAC command line:** `lockdown=integrity lsm=landlock,lockdown,yama,integrity,bpf iommu.passthrough=0 intel_iommu=on module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1` ([S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
- **Boot managers.** Limine does not measure. Users of Limine, rEFInd or GRUB boot the EAC kernel through the CachyOS-signed systemd-boot using UEFI BootNext. Unified kernel images must stay disabled ([S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
- **Gap.** The **CachyOS EAC CA is not on Epic's published list.** CachyOS's own wiki says that whether a game starts "is still up to Easy Anti-Cheat" ([S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)). A forum post says CachyOS started a contact thread with Epic ([S49](https://discuss.cachyos.org/t/new-eac-v2-announcement-brings-better-eac-to-linux-curious-questions/37034), secondary).
- **Reference value.** Rollback via `cachyos-recovery` with Btrfs snapshots ([S48](https://cachyos.org/blog/2611-november-release/)). CachyOS is the best public reference for an **opt-in EAC boot entry using db enrollment**.

#### 2.10 Pop!_OS 26.04 LTS (COSMIC)

- System76's download page says to **disable Secure Boot to install** ([S50](https://system76.com/download-pop/)). That fails requirements 1 and 3 as shipped.
- COSMIC brings VRR settings, gaming and fullscreen improvements, and NVIDIA ISOs ([S50](https://system76.com/download-pop/)).
- Upgrades from 24.04 are to be enabled in December 2026 ([S50](https://system76.com/download-pop/)).
- No EAC v2 statement found.

#### 2.11 ChimeraOS

- The download page says **"secure boot must be disabled"** ([S51](https://chimeraos.org/download/)).
- Custom `linux-chimeraos` kernel with frzr A/B Btrfs image updates ([S52](https://github.com/ChimeraOS/chimeraos/wiki/Feature-Details)).
- Latest GitHub releases are 49-2 (2026-07-01) and unstable 50 builds (latest 2026-07-22). The repository was last pushed 2026-08-02 (GitHub API) ([S52b](https://github.com/ChimeraOS/chimeraos/releases)), so activity has slowed.
- ChimeraOS is an OGC member ([S10](https://universal-blue.discourse.group/t/a-brighter-future-for-bazzite/11575)).
- Not viable for EAC v2.

#### 2.12 Other actors

- **Open Gaming Collective** (founded January 2026): Bazzite, ChimeraOS, Nobara, Fyra Labs, PikaOS, ShadowBlip, ASUS Linux and others. It shares an upstream-first kernel and tooling. Bazzite said adopting the OGC kernel ensures "continued support for features like secure boot" ([S10](https://universal-blue.discourse.group/t/a-brighter-future-for-bazzite/11575)). Secondary coverage describes unified Secure Boot support as a goal ([GamingOnLinux](https://www.gamingonlinux.com/2026/01/open-gaming-collective-ogc-formed-to-push-linux-gaming-even-further), secondary).
  - OGC also hosts **cardwire**, a GPU manager that uses eBPF LSM hooks ([OGC GitHub org](https://github.com/OpenGamingCollective)). This shows the BPF LSM is already in gaming-distro use.
- **Crown-OS** (Arch/CachyOS-based) has an open proposal to sign its kernel with a Crown-OS key and apply to Epic ([S58](https://github.com/Crown-OS/crownos-installer/issues/5)).
- **AlmaLinux and Rocky Linux** are on Epic's list. AlmaLinux ships Secure-Boot-signed native NVIDIA modules ([S60](https://almalinux.org/blog/2025-08-06-announcing-native-nvidia-suport/), snippet). Neither is a gaming base.
- **Market context** (secondary): Linux was 3.95% of the October 2026 Steam survey, with CachyOS 16.39% of Linux users ([S54](https://www.fosslinux.com/164184/anti-cheat-on-linux-what-works.htm)).

---

### 3. Public statements about EAC Linux v2

| Project | Statement or action | Date | Source |
|---|---|---|---|
| Epic | Requirements and key list; contact linux-gaming@epicgames.com to get keys added; list to be open-sourced | 2026-10-14 (unchanged 2026-12-01) | [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) |
| Bazzite / Universal Blue | "Kind enough to make us one of the accepted well-known signing keys"; `ujust check-anticheat`; handheld lockdown caveat; Steam Deck must not enable Secure Boot | 2026-10-16 (PR), 2026-11-03 (release) | [S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702), [S3](https://github.com/ublue-os/bazzite/pull/6065) |
| Fedora (Project Leader Jef Spaleta) | A compliant entry should be possible with kernel arguments; MOK-signed drivers expected to be a problem; Bazzite may fill the NVIDIA gap | 2026-10-15/16 | [S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992) |
| RPM Fusion (Leigh Scott) | No interest in pre-compiled signed NVIDIA modules for EAC v2 | 2026-10-16 | [S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992), [S21](https://discussion.fedoraproject.org/t/easy-anti-cheat-v2-x-nvidia-the-first-anti-cheat-module-is-released-but-has-some-requirement-so-hard-for-fedora-user-with-nvidia/205055) |
| Nobara | Secure Boot plus `kernel-eac`, "while working with Epic" | October 2026; boot path shipped 2026-10-30 per a third party | [S45](https://wiki.nobaraproject.org/secureboot), [S46](https://wiki.nobaraproject.org/FAQ/FAQ), [S58](https://github.com/Crown-OS/crownos-installer/issues/5) |
| CachyOS | `linux-cachyos-eac`, `eac-setup`/`eac-status`; contact with Epic reported | 2026-11-22 | [S48](https://cachyos.org/blog/2611-november-release/), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/), [S49](https://discuss.cachyos.org/t/new-eac-v2-announcement-brings-better-eac-to-linux-curious-questions/37034) |
| Ubuntu / Canonical, openSUSE, Debian, System76, Valve | No official EAC v2 statement found (search budget exhausted, see Risks) | n/a | n/a |

---

### 4. Shipping a derived image while keeping the upstream-signed kernel

- **ublue image-template (recommended by Universal Blue)** ([S18](https://github.com/ublue-os/image-template)):
  - The `Containerfile` defaults to `FROM ghcr.io/ublue-os/bazzite:stable`. Alternatives listed include `aurora:stable`, `bluefin-nvidia-open:stable`, `quay.io/fedora/fedora-bootc:44` and `centos-bootc:stream10`.
  - Builds run `build.sh` in GitHub Actions. A **cosign key pair is mandatory** (builds fail without the `SIGNING_SECRET`).
  - Users switch with `sudo bootc switch ghcr.io/<user>/<image>`. ISO, qcow and raw images come from bootc-image-builder.
  - NVIDIA on non-NVIDIA bases goes through the akmods installer. The akmods image and the base image must match on Fedora release **and exact kernel version**, after which the initramfs is rebuilt with dracut ([S18](https://github.com/ublue-os/image-template)).
- **BlueBuild.** Declarative `recipes/recipe.yml` with automated cosign setup ([S58b](https://blue-build.org/how-to/setup/)).
- **Kernel arguments without touching the kernel.** `/usr/lib/bootc/kargs.d/*.toml` (`kargs = [...]`, optional `match-architectures`) is applied at install and on update. bootc and `rpm-ostree kargs` interoperate ([S19](https://bootc-dev.github.io/bootc/building/bootc-kernel-arguments.7.html)).
- **Rules for keeping the upstream signature** [inference, from S14, S18, S47]:
  1. Never rebuild, patch or re-sign `vmlinuz`, shim, GRUB or ublue kmods.
  2. Never layer akmods or DKMS kmods locally; that needs a local MOK and violates the MOK rule.
  3. Never build a self-signed UKI.
  4. Keep dracut changes minimal. The initramfs is not signed, but GRUB measures it into PCR 9, and whether Epic checks it is unknown.
  5. Pin base images by digest and `cosign verify` the base in CI. Universal Blue itself verifies upstream images (Aurora's `quay.io-fedora-ostree-desktops.pub`, Bluefin's `verify-container`) ([S17](https://github.com/ublue-os/aurora/blob/main/Justfile), [S16](https://github.com/ublue-os/bluefin/blob/main/Containerfile)).
- **Ease of derivation by base:**
  - **Bazzite/Bluefin/Aurora:** easiest. The documented, supported path; Epic's list explicitly covers "derived distros" ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
  - **Fedora bootc or Atomic:** easy, but no NVIDIA path with a listed key.
  - **Ubuntu, openSUSE, Debian:** possible as package-based remixes (ISO remastering, or OBS/kiwi for openSUSE). These lose atomic updates and signed-image delivery unless TGOS builds that layer itself [inference].
  - **Nobara and CachyOS:** deriving gains nothing until their keys are listed.

---

### 5. Scored comparison

**How to read the scores.** Requirements R1–R8 are scored per distribution on its stock kernel with the user enabling TPM, Secure Boot and IOMMU in firmware:
- **2**: met out of the box.
- **1**: achievable with documented configuration (kernel arguments or sysctl) and only listed keys.
- **0**: not achievable without an unlisted key, or unsupported.
- **?**: no primary evidence.

R2 (TPM) depends on hardware and is equal for all. The extra columns are also scored 0–3:
- **Gaming**: curated stack and gamescope session, HDR/VRR, handhelds.
- **Immutable**: atomic image updates and rollback.
- **Sign/Derive**: signed delivery, plus the ability to ship a derivative that keeps the upstream-signed kernel.

Key on Epic's list: **Y** yes, **N** no.

| Distribution | Key listed | R1 signed kernel and kmods | R2 TPM | R3 Secure Boot with well-known keys only | R4 measured boot | R5 IOMMU | R6 lockdown | R7 kexec off | R8 BPF LSM | EAC /16 | Gaming | Immutable | Sign/Derive | **Total /25** |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Bazzite 45** (OGC kernel, ublue key) | Y | 2 (incl. NVIDIA images) | 2 | 2 (ublue MOK enrollment) | 2 | 1 (Intel needs `intel_iommu=on`) | 1 (default `none`) | 1 | 2 | **13** | 3 | 3 | 3 | **22** |
| Bluefin / Aurora (Fedora kernel, Fedora+ublue signatures) | Y | 2 | 2 | 2 | 2 | 1 | 2 (automatic) | 1 | 2 | **14** | 1 | 3 | 3 | **21** |
| Fedora Atomic 45 (Silverblue/Kinoite) | Y | 2 (AMD/Intel GPUs) / **0 (NVIDIA)** | 2 | 2 | 2 | 1 | 2 | 1 | 2 | **14 / 12** | 1 | 3 | 2 | **20 / 18** |
| Fedora Workstation / KDE 45 | Y | 2 / **0 (NVIDIA)** | 2 | 2 | 2 | 1 | 2 | 1 | 2 | **14 / 12** | 1 | 0 | 2 | **17 / 15** |
| openSUSE Aeon / Kalpa (RC) | Y | 2 (signed KMPs) | 2 | 2 | 2 | 1 (passthrough default) | 2 | 1 | 2 | **14** | 1 | 3 | 2 | **20** |
| openSUSE Tumbleweed | Y | 2 | 2 | 2 | 2 | 1 (passthrough default) | 2 | 1 | 2 | **14** | 1 | 2 (snapper) | 2 | **19** |
| Ubuntu 26.10 | Y | 2 (Canonical-signed NVIDIA) | 2 | 2 | 2? | 2 | 2 | 1 | 2 | **15** | 1 | 0 | 2 | **18** (9-month support) |
| Ubuntu 26.04 LTS | Y | 2 | 2 | 2 | 2? | 2 | 2 | 1 | 1 (`lsm=` needed) | **14** | 1 | 0 | 2 | **17** |
| Debian 13.8 | Y | 2 / **0 (NVIDIA)** | 2 | 2 | 2? | 1 (iGPU excluded) | 2 | 1 | 2 | **14 / 12** | 0 | 0 | 2 | **16 / 14** |
| CachyOS (EAC entry) | **N** | 0 (CachyOS EAC CA unlisted) | 2 | 0 (unlisted CA in boot chain) | 2 (signed systemd-boot) | 2 | 2 | 2 | 2 | **12** (blocked) | 3 | 1 | 1 | **17** (blocked) |
| Nobara (`kernel-eac`) | **N** | 0 (Nobara EAC CA unlisted) | 2 | 0 (unlisted CA plus local MOKs) | 2 | 2 | 2 | 2 | 2 | **12** (blocked) | 3 | 0 | 1 | **16** (blocked) |
| Pop!_OS 26.04 | N | 0 (Secure Boot off) | 2 | 0 | ? | ? | ? | ? | ? | **≤6** | 2 | 0 | 1 | **≤9** |
| ChimeraOS | N | 0 (Secure Boot off) | 2 | 0 | ? | ? | ? | ? | ? | **≤6** | 2 | 3 | 1 | **≤12** |
| SteamOS 3.9.5 | N | 0 | 2 | 0 (Deck: no keys; PC install needs Secure Boot off, secondary) | ? | handheld-exempt on Deck | ? | ? | ? | **≤6** | 3 | 3 | 1 | **≤13** |

**Recommendation and rationale**

1. **Primary base: a Bazzite-derived bootc image.**
   - Use `FROM ghcr.io/ublue-os/bazzite{,-nvidia-open,-deck}:stable@sha256:…`.
   - It is the only gaming-curated base that combines:
     - a key on Epic's list that Epic has positively accepted ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702));
     - NVIDIA kmods signed with that key;
     - signed OCI delivery with rollback;
     - a documented derivation path ([S18](https://github.com/ublue-os/image-template)) under the list's "derived distros" wording ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
   - The remaining gaps (R5 to R7) close with kernel arguments TGOS can ship in `kargs.d` ([S19](https://bootc-dev.github.io/bootc/building/bootc-kernel-arguments.7.html)).
2. **Hedge flavour: a Fedora-kernel image built like Aurora/Bluefin.**
   - Base on `ghcr.io/ublue-os/aurora*` or `*-main` plus ublue akmods.
   - The kernel carries **both** Fedora and ublue signatures and locks down automatically ([S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh), [S22](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT)).
   - This protects TGOS from OGC kernel configuration drift. If the ublue key ever became a problem, AMD/Intel systems would still boot under Fedora's key.
3. **Contingency base: Ubuntu 26.04 LTS, or a later LTS kernel with bpf by default.**
   - Use it only if Universal Blue's listing or build pipeline becomes untenable.
   - Canonical-signed NVIDIA modules need no MOK. The cost is building an atomic, signed-image delivery layer.
4. **Not recommended as a base:**
   - Fedora proper (no listed-key NVIDIA path); Debian (same, plus an older stack).
   - openSUSE (passthrough default, Aeon still RC, no curated gaming stack); it remains a viable alternative.
   - Nobara and CachyOS (keys unlisted); Pop!_OS, ChimeraOS and SteamOS (no Secure Boot).

---

## Requirements discovered

Notes on the columns:
- The "Windows mechanism" column is background knowledge, **not re-verified in this pass**.
- In the defaults column, ✔ means met by default, ✗ not met, ~ partially met.

| # | Requirement | Required by (URL) | Category | Windows mechanism (background) | Linux equivalent | Default: Fedora 45 / Bazzite 45 / Ubuntu 26.04 (26.10) | How to verify independently |
|---|---|---|---|---|---|---|---|
| 1 | Kernel image signed with a key on Epic's list | EAC v2 #1 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency (signing) and publisher_authorization (listing) | Microsoft-signed kernel verified by Secure Boot and winload | PE/Authenticode signature on `vmlinuz`, verified by shim against its vendor cert, MOK or db | Fedora ✔ (Fedora CA) / Bazzite ✔ ("ublue kernel", via MOK) / Ubuntu ✔ (Canonical) | `sbverify --list /usr/lib/modules/$(uname -r)/vmlinuz` (or `/boot/vmlinuz-*`); compare the issuer with Epic's list |
| 2 | Out-of-tree modules built by an organisation and signed with a listed key; no user-signed modules | EAC v2 #1 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | publisher_authorization and platform_security_deficiency | WHQL/attestation-signed drivers, Driver Signature Enforcement | Distribution-prebuilt signed kmods (Ubuntu `linux-modules-nvidia`, openSUSE `*-signed` KMPs, ublue akmods) | Fedora ✗ for NVIDIA (RPM Fusion, local MOK) / Bazzite ✔ (ublue kmods) / Ubuntu ✔ | `modinfo -F signer <mod>` for each loaded module; kernel taint flag E (unsigned) in `/proc/sys/kernel/tainted` |
| 3 | TPM 2.0 present and enabled | EAC v2 #2 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency (user firmware setting) | TPM 2.0 (Windows 11 baseline) | `tpm_crb` / `tpm_tis`, `/dev/tpmrm0` | Firmware-dependent on all three | `cat /sys/class/tpm/tpm0/tpm_version_major` returns 2 |
| 4 | Secure Boot on, with only listed keys verifying the boot chain | EAC v2 #3 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency and publisher_authorization | UEFI Secure Boot with Microsoft PCA | Microsoft UEFI CA → shim → distribution CA or MOK | ✔ / ✔ (needs ublue MOK) / ✔ | `mokutil --sb-state`; EV_EFI_VARIABLE_AUTHORITY events in `tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements` |
| 5 | Every enrolled MOK is well-known; custom keys go in db | EAC v2 FAQ [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency (key hygiene) | None (no MOK concept) | `.machine` keyring (`CONFIG_INTEGRITY_MACHINE_KEYRING=y`) | Fedora ✔ unless NVIDIA akmods add a MOK / Bazzite ~ (ublue ✔; stale Ventoy and old keys seen) / Ubuntu ✔ unless DKMS | `mokutil --list-enrolled`; `sudo keyctl show %:.machine` |
| 6 | Bootloader measurements present | EAC v2 #4 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency | Windows Measured Boot (TCG log) | GRUB `tpm` module (PCR 8/9); systemd-boot/systemd-stub (PCR 11/12) | ✔ (same GRUB as Bazzite) / ✔ (observed) / ✔? (secondary) | `tpm2_eventlog … \| grep -E 'PCRIndex: (8\|9\|11\|12)'`; watch for an SM3_256 bank breaking parsing [S5](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just) |
| 7 | IOMMU on in firmware and kernel, passthrough off (non-handheld) | EAC v2 #5 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency | Kernel DMA Protection (VT-d / AMD-Vi) | `intel_iommu=on`, `iommu.passthrough=0`, `CONFIG_IOMMU_DEFAULT_*` | Fedora ~ (Intel off by default) / Bazzite ~ (same) / Ubuntu ✔ (Intel on, translated). openSUSE ✗ (passthrough default) | `ls /sys/class/iommu`; `cat /sys/kernel/iommu_groups/*/type` must not be `identity`; `/proc/cmdline` must not contain `iommu=pt` |
| 8 | Lockdown in **integrity** mode, explicitly at boot | EAC v2 #6 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency | Closest: HVCI/KMCI, DSE, PatchGuard | Lockdown LSM, `lockdown=integrity` | Fedora ~ (automatic under Secure Boot, not on command line) / Bazzite ✗ (`none`) / Ubuntu ~ (automatic) | `cat /sys/kernel/security/lockdown` shows `[integrity]`; `grep -w lockdown=integrity /proc/cmdline` |
| 9 | kexec explicitly disabled at boot | EAC v2 #7 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency | No supported in-place kernel swap on Windows | `sysctl.kernel.kexec_load_disabled=1` on the command line [S61](https://www.kernel.org/doc/html/latest/admin-guide/sysctl/kernel.html), [S62](https://www.kernel.org/doc/html/latest/admin-guide/kernel-parameters.html) | ✗ / ✗ / ✗ (kdump expects kexec) | `cat /proc/sys/kernel/kexec_load_disabled` returns 1; the argument appears in `/proc/cmdline` |
| 10 | BPF LSM loaded and active | EAC v2 #8 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | platform_security_deficiency | Anti-cheat kernel-driver callbacks (no OS-native equivalent) | `CONFIG_BPF_LSM=y` plus `bpf` in `CONFIG_LSM` or `lsm=` | ✔ / ✔ / ✗ on 26.04 (✔ on 26.10) | `cat /sys/kernel/security/lsm` contains `bpf` |
| 11 | Module signature enforcement | Implied by #1 and #6; Nobara and CachyOS add `module.sig_enforce=1` [S45](https://wiki.nobaraproject.org/secureboot), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/) | platform_security_deficiency | Driver Signature Enforcement | Lockdown `LOCKDOWN_MODULE_SIGNATURE` and/or `module.sig_enforce=1` [S62](https://www.kernel.org/doc/html/latest/admin-guide/kernel-parameters.html) | ✔ (under Secure Boot lockdown) / ✗ unless lockdown or argument / ✔ | `cat /sys/module/module/parameters/sig_enforce` |
| 12 | EAC settings present on the **measured** command line, with conflicting arguments removed (`iommu=pt`, `amd_iommu=off`, other `lockdown=`) | Inferred from "explicitly at boot" [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2); Nobara strips conflicts [S45](https://wiki.nobaraproject.org/secureboot) | platform_security_deficiency | Measured boot-configuration data (background) | GRUB measures the command line into PCR 8; systemd-boot into PCR 12 | None of the three by default | `/proc/cmdline` plus event-log command-line events |
| 13 | Distribution key listed, and configuration aligned with Epic | "Join the initiative" [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | publisher_authorization | Microsoft signing programmes (analogy) | Email linux-gaming@epicgames.com; list to be open-sourced | Fedora ✔ / Bazzite ✔ (Universal Blue) / Ubuntu ✔. CachyOS and Nobara ✗ | Compare the boot-chain certificates with Epic's published list; watch for the open-sourced list |
| 14 | Per-game opt-in to EAC Linux v2 (Fortnite pilots first) | [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | publisher_authorization | Per-title EAC configuration | n/a | n/a | Epic and game announcements |
| 15 | Install and run Epic's systemd service plus eBPF programs (only while a protected game runs) | [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | technical_incompatibility (possible on immutable or SELinux systems; unknown) | EAC service plus driver | systemd unit; CAP_BPF/CAP_SYS_ADMIN; BPF LSM | Unknown on all; ostree `/usr` is read-only, `/etc` writable | During play: `systemctl list-units --type=service`, `bpftool prog show`, AVC denials in `journalctl -t setroubleshoot` |
| 16 | Handhelds: IOMMU exempt; Steam Deck unsupported | [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | technical_incompatibility (Deck firmware) and publisher_authorization (Valve/Epic) | n/a | Deck ships with no Secure Boot keys [S6](https://github.com/ublue-os/bazzite/blob/main/README.md), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/) | Bazzite: Deck must not enable Secure Boot; lockdown on handhelds on hold [S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702) | DMI `sys_vendor` and `chassis_type` (Epic's own handheld test unknown) |
| 17 | Lockdown side effects: no hibernation, `/dev/mem`, MSR, raw PCI or I/O port access, or ACPI table override | Kernel [S63](https://github.com/torvalds/linux/blob/master/include/linux/security.h); [S45](https://wiki.nobaraproject.org/secureboot); [S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702) | technical_incompatibility (userspace tools) | n/a | Replace tools with in-kernel drivers | Affects all in EAC mode | `dmesg \| grep -i 'lockdown'` for denials |
| 18 | Firmware trusts Microsoft UEFI CA 2023 (future shims are 2023-only) | Derived from the 2026 CA expiry [S59](https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/) | platform_security_deficiency (firmware update) | Windows UEFI CA 2023 rollout | fwupd/LVFS db and KEK updates | Fedora and Ubuntu shim dual-signing not verified here | `mokutil --db \| grep 'UEFI CA 2023'`; `mokutil --kek \| grep 'KEK 2K CA 2023'` [S59](https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/) |

---

## Engineering implications for TGOS

1. **Base image and supply chain**
   - Build TGOS from `ghcr.io/ublue-os/bazzite*` using the ublue image-template or BlueBuild ([S18](https://github.com/ublue-os/image-template), [S58b](https://blue-build.org/how-to/setup/)).
   - Pin base images by digest. Verify Universal Blue's cosign signature in CI before building (`cosign verify --key cosign.pub ghcr.io/ublue-os/bazzite`, [S6](https://github.com/ublue-os/bazzite/blob/main/README.md)).
   - Sign TGOS images and enforce the `ostree-image-signed` transport through `policy.json`.
2. **Do not touch the boot chain**
   - Ship shim, GRUB, `vmlinuz` and every kmod exactly as Universal Blue built them.
   - TGOS must not own a kernel or module signing key, must not build a self-signed UKI, and must not enroll any MOK.
   - Out-of-tree drivers can come only from ublue akmods, which are signed with the listed key.
   - [inference] Anything else needs a Universal Blue key and therefore an upstream contribution to Universal Blue.
3. **EAC kernel-argument profile via `/usr/lib/bootc/kargs.d/30-tgos-eac.toml`** ([S19](https://bootc-dev.github.io/bootc/building/bootc-kernel-arguments.7.html)), x86_64 only:
   - `lockdown=integrity` (exactly integrity, not confidentiality; see 1.3)
   - `module.sig_enforce=1`
   - `sysctl.kernel.kexec_load_disabled=1`
   - `iommu.passthrough=0`
   - `intel_iommu=on` (Intel only; [inference] ignored on AMD)
   - Keep the existing LSM order. Bazzite already has `bpf` active, so add `lsm=` only where `bpf` is missing.
   - Remove conflicting arguments (`iommu=pt`, `amd_iommu=off`, other `lockdown=`), as Nobara does ([S45](https://wiki.nobaraproject.org/secureboot)).
4. **Boot-entry strategy**
   - Epic allows a separate entry ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)). On ostree and bootc, kernel arguments apply per deployment, and `rpm-ostree kargs` always creates a new deployment ([S19](https://bootc-dev.github.io/bootc/building/bootc-kernel-arguments.7.html)).
   - Recommended: make the EAC-compliant configuration **the default for desktop images**. Offer an explicit "maintenance" path (a separate deployment with relaxed arguments) for hibernation, VFIO passthrough or kdump.
   - Handheld images default to the relaxed profile until lockdown-compatible TDP tooling exists ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)).
5. **Key hygiene tooling**
   - On first boot and before play: list MOKs and flag any that are not well-known.
   - Confirm a key is unused before suggesting deletion, as in Bazzite PR #6234 ([S4](https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704)).
   - Teach users to put their own keys in **db**, not MOK, as Epic and CachyOS do ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
   - Detect a missing ublue MOK on Fedora-kernel flavours, where the kernel boots but kmods would not load.
6. **Readiness verifier**
   - Extend or reimplement Bazzite's checker ([S5](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just); check its licence before reuse) with:
     - TPM event-log PCR 7 authority checks, like CachyOS `eac-status`;
     - an exact-integrity lockdown check;
     - a check that the arguments are on the measured command line;
     - checks for the Microsoft 2023 CA in db and KEK;
     - SM3_256 bank detection.
   - The verifier is diagnostic only. It must never alter what EAC reads.
7. **NVIDIA**
   - Ship only `-nvidia-open` / `-nvidia` derived images.
   - Document that NVIDIA beta drivers and brand-new driver releases may have no signed build yet. Nobara shows the same constraint ([S45](https://wiki.nobaraproject.org/secureboot)).
8. **Fedora-kernel hedge flavour**
   - Keep a TGOS variant built from `aurora*`/`*-main` with the Fedora kernel, which carries Fedora and ublue signatures and auto-lockdown ([S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh), [S22](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT)).
   - Test both flavours with the same verifier.
9. **Authorisation**
   - Email linux-gaming@epicgames.com ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) to confirm three things:
     - that a Universal Blue derivative which does not re-sign anything is covered by the "Universal Blue" entry;
     - what "explicitly enabled" means (command line or sysfs);
     - whether initramfs or command-line measurements (PCR 8/9/12) are allowlisted.
   - Coordinate with Universal Blue rather than diverging.
10. **Firmware and user experience**
    - Guide users through enabling TPM, IOMMU/VT-d and Secure Boot, including ASUS/MSI "OS Type" and execution-policy pitfalls documented by Nobara and CachyOS ([S45](https://wiki.nobaraproject.org/secureboot), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
    - Offer fwupd/LVFS 2023-CA updates ([S59](https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/)).
    - Warn BitLocker dual-booters about recovery prompts.
11. **Immutable-OS integration of Epic's service**
    - Make sure `/etc/systemd/system` and `/var` paths work. Plan an SELinux review: Bazzite enforces SELinux ([S6](https://github.com/ublue-os/bazzite/blob/main/README.md)).
    - The launcher is supported as an AppImage on Fedora-family systems ([S56](https://www.gamingonlinux.com/2026/11/epic-games-launcher-preview-now-supported-across-fedora-ubuntu-and-debian/)).
    - Do not modify or impersonate anything Epic ships.
12. **Steam Deck and Steam Machine**
    - Exclude them from EAC mode. Never enable Secure Boot on the Deck ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702), [S47](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).

---

## Risks and unknowns

- **Concentration of trust in Universal Blue's key.**
  - Bazzite's kernel relies on a single self-signed key ("ublue kernel"), held as a GitHub Actions secret and used by GitHub-hosted builds ([S14](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh), [S15](https://github.com/ublue-os/akmods/blob/main/certs/public_key.der)).
  - A compromise could lead Epic to delist the key. Rotating a MOK requires every user to interact with MokManager, as Antheas Kapenekakis described in the Fedora thread ([S20b](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992?page=2)).
  - Mitigating factors: Universal Blue's tooling supports several active signing keys (`certs/production/signing-keys`, `KSIGN_IDS`), and Fedora-kernel flavours keep Fedora's signature.
- **OGC kernel divergence.** The kernel lacks automatic lockdown under Secure Boot ([S12](https://github.com/OpenGamingCollective/linux/blob/ogc-7.2.y/security/lockdown/Kconfig)), and its `CONFIG_LSM` overlay omits `lockdown` from the list ([S11](https://github.com/OpenGamingCollective/kernel-packages/blob/main/config/fedora.config.set)). [inference] It works because lockdown is an early LSM, but configuration drift could silently break compliance. Continuous checks are needed.
- **Epic's verification is undisclosed.**
  - It is unknown whether automatic lockdown counts as "explicit", whether initramfs hashes or the command line are allowlisted, and how handhelds are detected.
  - Requirements "will iterate" ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
  - The list is maintained by Epic and not yet open source.
- **Coverage of derivatives.** The list says "derived distros", but TGOS's coverage is not confirmed in writing.
- **Handhelds.** Lockdown currently conflicts with some TDP and fan tooling ([S2](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702)). The Steam Deck is unsupported ([S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- **NVIDIA.** Signed builds lag new and beta drivers. Fedora proper may never offer a listed-key NVIDIA path before nova matures ([S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992)).
- **Shim and Microsoft CA rollover.** Older firmware without the 2023 CA will not boot future 2023-only shims ([S59](https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/)). Fedora and Ubuntu dual-signing status was not verified.
- **Fedora sealed/UKI future.** If Fedora moves Atomic to signed UKIs, derivatives that customise the initramfs or command line would need a listed key [inference from S29].
- **Nobara and CachyOS models.** If Epic lists these keys, competitive alternatives appear. Nobara's local-MOK coexistence model contradicts Epic's public FAQ unless Epic has agreed otherwise [unverified].
- **Community acceptance.** Strong objections appear in the Fedora and CachyOS threads ([S20](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992), [S49](https://discuss.cachyos.org/t/new-eac-v2-announcement-brings-better-eac-to-linux-curious-questions/37034)). TGOS should keep EAC mode transparent and reversible.
- **Research limitations.**
  - The web-search budget was exhausted before some items could be re-checked against primary sources: Ubuntu GRUB measurement defaults; the SteamOS Secure Boot policy for PC installs and the Steam Machine; official Canonical, openSUSE, Debian and Valve statements; secureblue's position; and the exact openSUSE signing CA for the NVIDIA KMPs.
  - Release dates for Fedora 45 (kernel version), Ubuntu 26.04/26.10 and SteamOS 3.9.5 partly rely on secondary coverage.

---

## Sources

All accessed 2026-12-01. "Secondary" marks news, blogs and forums; "snippet" means seen only in a search-result summary, not fetched.

- **S1** https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2: Epic's EAC Linux v2 announcement, requirements, key list and FAQ (re-fetched; unchanged).
- **S2** https://universal-blue.discourse.group/t/bazzite-45-is-here/12702: Bazzite 45 release notes, EAC section, maintainer replies.
- **S3** https://github.com/ublue-os/bazzite/pull/6065: PR adding `ujust check-anticheat` (merged 2026-10-16).
- **S4** https://universal-blue.discourse.group/t/ujust-check-anticheat-output/12704: user outputs (lockdown `none`, kexec, stale MOKs) and the MOK-in-use fix.
- **S5** https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just: checker source (well-known regex, PCR logic, handheld detection).
- **S6** https://github.com/ublue-os/bazzite/blob/main/README.md: Bazzite features (OGC kernel, HDR/VRR, cosign, Secure Boot, Steam Deck warning).
- **S7** https://docs.bazzite.gg/General/Installation_Guide/secure_boot/: Bazzite Secure Boot and MOK guide.
- **S8** https://universal-blue.discourse.group/t/setting-up-bazzite-for-eac-linux-v2/12695: `iommu=on` versus `pt` discussion.
- **S9** https://docs.bazzite.gg/Installing_and_Managing_Software/Updates_Rollbacks_and_Rebasing/bazzite_rollback_helper/: `brh` rollback helper.
- **S10** https://universal-blue.discourse.group/t/a-brighter-future-for-bazzite/11575: Open Gaming Collective announcement (2026-01-28).
- **S11** https://github.com/OpenGamingCollective/kernel-packages (and `config/fedora.config.set`, `.github/workflows/fedora.yaml`): OGC kernel build system, configuration overlays, signing and provenance.
- **S12** https://github.com/OpenGamingCollective/linux/blob/ogc-7.2.y/security/lockdown/Kconfig: OGC kernel lockdown Kconfig (no Secure Boot option); branches `ogc-7.2.y`, `ogc-7.3.y`, `ogc-lts`.
- **S13** https://github.com/ublue-os/akmods: Universal Blue akmods README (kernel flavours, kmod list, NVIDIA).
- **S14** https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh: kernel signature stripping and adding logic.
- **S15** https://github.com/ublue-os/akmods/blob/main/certs/public_key.der: "ublue kernel" certificate (subject, validity, fingerprint parsed locally).
- **S16** https://github.com/ublue-os/bluefin/blob/main/Containerfile (and Justfile): Bluefin base and akmods flavour.
- **S17** https://github.com/ublue-os/aurora/blob/main/Justfile (and Containerfile.in): Aurora akmods flavour and upstream image verification.
- **S18** https://github.com/ublue-os/image-template: Universal Blue template for derived bootc images (cosign, `bootc switch`, NVIDIA notes).
- **S19** https://bootc-dev.github.io/bootc/building/bootc-kernel-arguments.7.html: bootc `kargs.d` documentation.
- **S20** https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992: Fedora thread (Jef Spaleta, Leigh Scott).
- **S20b** https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992?page=2: same thread, page 2 (Antheas Kapenekakis on signing infrastructure and revocation).
- **S21** https://discussion.fedoraproject.org/t/easy-anti-cheat-v2-x-nvidia-the-first-anti-cheat-module-is-released-but-has-some-requirement-so-hard-for-fedora-user-with-nvidia/205055: Fedora NVIDIA and EAC thread.
- **S22** https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT: Fedora config (also checked on `fedora-7.2` and `fedora-7.3`).
- **S23** https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/fedora/generic/CONFIG_LSM: Fedora `CONFIG_LSM`.
- **S24** https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/x86/CONFIG_INTEL_IOMMU_DEFAULT_ON: Fedora Intel IOMMU default; also `CONFIG_IOMMU_DEFAULT_PASSTHROUGH` and `fedora/generic/CONFIG_IOMMU_DEFAULT_DMA_LAZY`.
- **S25** https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/arch/x86/kernel/setup.c: Fedora lockdown-on-Secure-Boot call (`LOCKDOWN_INTEGRITY_MAX`).
- **S26** https://fedoramagazine.org/announcing-fedora-linux-45/: Fedora 45 announcement (2026-11-03).
- **S27** https://fedoramagazine.org/whats-new-for-fedora-atomic-desktops-in-fedora-linux-45/: Fedora Atomic in F45 (bootc roadmap, Remix images).
- **S28** https://fedoramagazine.org/whats-new-for-fedora-atomic-desktops-in-fedora-42/: composefs default, cosign-signed unofficial images.
- **S29** https://fedoramagazine.org/sealed-atomic-desktops-test-images/: sealed UKI, systemd-boot and composefs test images (test keys).
- **S30** https://fedoraproject.org/wiki/Changes/NvidiaInstallationWithSecureboot: Fedora 41 NVIDIA Secure Boot flow with a user-created MOK.
- **S31** https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations: Ubuntu 26.04 kernel configuration annotations.
- **S32** https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/stonking/plain/debian.master/config/annotations: Ubuntu 26.10 kernel configuration annotations.
- **S33** https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/arch/x86/kernel/setup.c: Ubuntu lockdown-on-Secure-Boot call.
- **S34** https://documentation.ubuntu.com/server/how-to/graphics/install-nvidia-drivers/: Ubuntu prebuilt signed NVIDIA modules versus DKMS.
- **S35** https://ubuntu.com/blog/ubuntu-26-04-lts-security-updates: Ubuntu 26.04 security changes.
- **S37** https://github.com/SUSE/kernel-source/blob/stable/config/x86_64/default: openSUSE Tumbleweed kernel config (7.3.7); `master` (7.4-rc5) also checked.
- **S37b** https://github.com/SUSE/kernel-source/blob/SL-16.0/config/x86_64/default: Leap 16.0 / SLE 16 kernel config.
- **S38** https://sndirsch.github.io/nvidia/2025/07/16/nvidia-drivers.html: SUSE NVIDIA packager's guide (prebuilt Secure-Boot-signed KMPs; updated 2026-11-10).
- **S39** https://news.opensuse.org/2026/03/11/dropping-pcr-oracle/: openSUSE full-disk encryption with `sdbootutil` and `systemd-pcrlock`.
- **S40** https://aeondesktop.github.io/: Aeon homepage (Release Candidate status).
- **S41** https://kalpadesktop.org/: Kalpa homepage.
- **S42** https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/config/config: Debian 13 kernel config.
- **S42b** https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/config/kernelarch-x86/config: Debian x86 config (lockdown, IOMMU).
- **S42c** https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/series: Debian patch series (lockdown and IOMMU patches).
- **S43** https://www.debian.org/News/: Debian news (13.8 on 2026-11-21).
- **S44** https://wiki.debian.org/SecureBoot: Debian Secure Boot (lockdown, DKMS with MOK, Debian CA).
- **S45** https://wiki.nobaraproject.org/secureboot: Nobara Secure Boot and `kernel-eac` guide.
- **S46** https://wiki.nobaraproject.org/FAQ/FAQ: Nobara FAQ (Secure Boot since October 2026, AppArmor, no X11).
- **S47** https://wiki.cachyos.org/configuration/easy_anti_cheat/: CachyOS EAC v2 guide (updated 2026-11-26).
- **S48** https://cachyos.org/blog/2611-november-release/: CachyOS November 2026 release.
- **S49** https://discuss.cachyos.org/t/new-eac-v2-announcement-brings-better-eac-to-linux-curious-questions/37034: CachyOS forum discussion (secondary).
- **S50** https://system76.com/download-pop/: Pop!_OS 26.04 download page ("Disable Secure Boot").
- **S51** https://chimeraos.org/download/: ChimeraOS download page ("secure boot must be disabled").
- **S52** https://github.com/ChimeraOS/chimeraos/wiki/Feature-Details: ChimeraOS components (frzr, `linux-chimeraos`).
- **S52b** https://github.com/ChimeraOS/chimeraos/releases: ChimeraOS releases (via the GitHub API).
- **S53** https://www.gamingonlinux.com/2026/10/steamos-3-9-5-released-with-plasma-6-7-linux-7-2-security-fixes-better-steam-frame-wireless-adapter-support/: SteamOS 3.9.5 notes (secondary).
- **S54** https://www.fosslinux.com/164184/anti-cheat-on-linux-what-works.htm: FOSS Linux VM checks on Fedora 45, Ubuntu 26.10 and CachyOS (secondary).
- **S55** https://www.gamingonlinux.com/2026/11/epic-games-comments-on-planned-linux-distribution-support/: Epic statement on distribution targets (secondary).
- **S56** https://www.gamingonlinux.com/2026/11/epic-games-launcher-preview-now-supported-across-fedora-ubuntu-and-debian/: launcher 0.120.0 supported distributions (secondary).
- **S57** https://mixed-news.com/en/epic-games-launcher-steamos-fedora-linux-support-plans/: Epic SteamOS launcher plans (secondary).
- **S58** https://github.com/Crown-OS/crownos-installer/issues/5: Crown-OS EAC v2 proposal (third-party summary of Nobara, Bazzite and CachyOS timing).
- **S58b** https://blue-build.org/how-to/setup/: BlueBuild setup (`recipe.yml`, cosign).
- **S59** https://almalinux.org/blog/2026-07-14-secure-boot-2023-certificates/: Microsoft 2011 CA expiry dates and dual-signed shims.
- **S60** https://almalinux.org/blog/2025-08-06-announcing-native-nvidia-suport/: AlmaLinux native signed NVIDIA modules (snippet).
- **S61** https://www.kernel.org/doc/html/latest/admin-guide/sysctl/kernel.html: `kexec_load_disabled` semantics (read from the torvalds/linux source of the same doc).
- **S62** https://www.kernel.org/doc/html/latest/admin-guide/kernel-parameters.html: `lockdown=`, `iommu.passthrough=`, `sysctl.*=`, `module.sig_enforce` (read from the source text).
- **S63** https://github.com/torvalds/linux/blob/master/include/linux/security.h: `enum lockdown_reason` (integrity versus confidentiality boundary).
- **S69** https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/redhat/configs/common/generic/CONFIG_INTEGRITY_MACHINE_KEYRING: Fedora machine keyring config.
- Other secondary or snippet links used once, cited inline above:
  - Phoronix on Fedora 45, Ubuntu 26.10, Nova and AMD DPTCi
  - Canonical and Ubuntu Discourse on the 26.04 release and kernel
  - Red Hat on the 2026 certificate expiry
  - tuna-os/wootc PR #676
  - SimpleDeckyTDP
  - Launchpad bug 1980018 comment 37
  - TechSpot SteamOS listing
  - OGC GitHub organisation listing: https://github.com/OpenGamingCollective
