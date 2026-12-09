# R1 - Easy Anti-Cheat Linux v2 and EAC on Linux

Research note for TGOS (Trusted Gaming OS). Researcher: R1. Research date: 2026-12-01. All sources accessed 2026-12-01 unless stated.

Labels used in this document:
- **[primary]**: vendor, project, kernel or specification source.
- **[secondary]**: press, blogs, forums, aggregators.
- **[community]**: third-party tools or forum posts by non-maintainers.
- **[analysis]**: R1's own reasoning from the cited sources. It is not a vendor statement.
- **[unverified]**: plausible but not confirmed by any source fetched in this session.

Source IDs such as [S1] refer to the Sources section at the end.

Coverage limit: this session's web-search budget ran out before the last few searches (Canonical/Ubuntu Discourse, debian-devel, openSUSE channels), so no official statement from those distributions was found. The page fetches that came after that point used only URLs already known. "Not found" in this note means "not found in this session". It does not mean "does not exist".

---

## Summary

- **What Epic has published.** Epic announced EAC Linux v2 on 2026-10-14 [S1]. The news post is still the only Epic document that defines the eight requirements. No dedicated EAC Linux v2 developer documentation was found.
- **Requirements unchanged.** The post was edited on 2026-10-21 (page metadata), but on 2026-12-01 it still lists the same eight requirements and nine well-known key owners [S1].
- **Key list not open-sourced yet.** Epic says it will open-source the well-known key list and accept PRs, but no public repository exists yet [S1].
- **Fortnite pilot not live.** As of 2026-11-25 there was no Fortnite Linux client and no date [S21]. Nothing later was found.
- **Spaleta panel.** The panel with Fedora Project Leader Jef Spaleta was announced for "later this year". No date was found.
- **Server-side attestation is a paid EOS feature [primary].** Epic's EOS SDK documents a client API for "system requirement status", added in 1.19.2.1 on 2026-09-22. Epic says its results are for UI only. Secure enforcement is "server verification based on remote attestation", sold as a paid Anti-Cheat advanced service. Since 1.20.0.3 (2026-11-17), enterprise customers can require players to meet requirements such as Secure Boot to join a protected session [S4][S5].
  - Implication [analysis]: for most titles, the enforcement point is likely server-side attestation, not the local checker.
- **How each requirement can be proven.** Read together with kernel, shim, GRUB and systemd sources, the requirements split into two groups:
  - **Firmware/bootloader-measured, so remotely attestable from the TPM event log:**
    - TPM.
    - Secure Boot state and the certificates that authorised each boot binary (PCR 7).
    - Every enrolled MOK (shim measures the MOK lists into PCR 14).
    - Boot binaries (PCR 4).
    - The kernel command line: PCR 8 for GRUB, PCR 12 for systemd-boot and stub overrides, PCR 11 for a UKI's embedded command line, and PCR 9 for the Linux EFI stub's LoadOptions.
  - **Runtime kernel state, provable remotely only through the measured command line:**
    - Lockdown, kexec, IOMMU passthrough and BPF LSM.
    - Their effective state can only be checked locally, by trusting the signed kernel and Epic's own eBPF/systemd agent.
  - [analysis] This is very likely why Epic says lockdown and kexec must be set "explicitly at boot time". CachyOS's EAC kernel build says outright that EAC checks the measured command line for `lockdown=integrity lsm=...,bpf iommu.passthrough=0 intel_iommu=on module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1` [S17]. That is CachyOS's statement, not Epic's.
- **Subtle kernel facts that matter for design [primary source code, analysis of consequences]:**
  - Under lockdown, `kexec_file_load` still accepts kernels signed by keys in the *platform* keyring, which holds UEFI db and (by default) MOK certificates [S34][S35]. If kexec stayed enabled, a user's own db key could load a modified kernel without any new measurement. That explains why kexec must be disabled when custom db keys are allowed.
  - Lockdown *confidentiality* withdraws the `bpf_probe_read_kernel` helpers [S33]. This is a plausible reason Epic specifies *integrity* mode.
  - On Intel kernels that leave VT-d off by default (Fedora), the firmware "DMA protection opt-in" turns the IOMMU on but uses identity (passthrough) mapping for all internal devices [S37][S47]. So "IOMMU present" is not the same as "passthrough disabled".
  - Root can switch an unbound device's IOMMU group to `identity` at runtime. No lockdown check guards this [S37].
- **Ecosystem responses:**
  - **Universal Blue:** says Epic accepted its key [S11]. Bazzite added a read-only readiness checker [S12][S13].
  - **CachyOS:** shipped an opt-in signed EAC kernel and a signed systemd-boot on 2026-11-22, with a "CachyOS EAC CA" enrolled in db. CachyOS says the key is trusted by Epic, but it is not on Epic's public list [S15][S16][S21].
  - **Jef Spaleta:** said stock Fedora should be "just some kernel commandline settings away" from compliance. He also said he fully expects MOK-signed NVIDIA modules to be a problem [S9].
  - **RPM Fusion's NVIDIA maintainer:** declined to provide pre-built signed modules [S9][S10].
  - **Matthew Garrett:** argued the attestation can be defeated by resetting or replacing a discrete TPM [S23].
  - **Valve:** no public Valve response was found. The Steam Deck is unsupported, and Bazzite warns Deck users not to enable Secure Boot [S1][S11].
- **Pre-v2 EAC on Linux.** Native Linux clients since 2014. Wine/Proton since September 2021 [S1][S2]. It was user-mode only, opt-in per game, and unable to attest the kernel [S3][S6]. That is why Epic says many games never enabled it.

---

## Findings

### 1. What Epic has published (primary sources)

**1.1 The announcement [S1] [primary].**
- **Basics.** "Awesome Gaming on Linux Without Cheating" was published 2026-10-14. Page metadata gives `dateModified` 2026-10-21. EAC has supported native Linux clients since 2014, and Windows builds under Wine/Proton since 2021. That support is opt-in per game, and many games did not opt in because the Linux implementation was weaker than the Windows one.
- **Approach.** EAC Linux v2 rebuilds the implementation. It uses existing Linux features (signed kernel, signed modules, Secure Boot "with attestation", measured boot, the lockdown LSM, IOMMU) plus Epic's own eBPF logic. It does not use a kernel module.
- **Runtime model.** On first launch of a v2 game, the player is prompted to install an anti-cheat systemd service. The service runs only while a protected game runs.
- **Developer choice.** Games already using EAC on Linux can choose between the old implementation ("maximum compatibility") and v2.
- **Rollout.** Fortnite is the pilot, and other developers follow after validation.
- **Distributions.** Distribution maintainers are asked to email `linux-gaming@epicgames.com` to get their signing keys added to the well-known list. Epic will maintain the list "to start" and intends to open-source it and accept PRs.
- **Requirements.** The eight requirements, the nine well-known key owners and the FAQ are as summarised in the task brief.
- **FAQ points with design impact:**
  - A separate boot entry for protected games is fine.
  - The well-known-key rule applies only to the boot session in which the protected game runs.
  - Custom keys should go in db, not MOK, because all enrolled MOKs are usually trusted for module verification and so must all be well-known.
  - An unmet requirement gives an error, not a ban.
  - Server-side data is also used.
- **Edits since publication [secondary/community].** GamingOnLinux's same-day quote misspells "Jef Spatela" [S8]. A NixOS forum post on 2026-10-14 says the mailto link then pointed to `eac-linux@epicgames.com` [S25]. The current page spells "Spaleta" and its only mailto is `linux-gaming@epicgames.com` (checked in the fetched HTML). So the page has been edited, but the requirements and key list read the same as the brief's copy.

**1.2 EOS SDK documentation [S3][S4][S5] [primary].** These pages are not specific to EAC Linux v2, but they show Epic's general enforcement architecture.
- **Advanced services.** The Anti-Cheat Interfaces page lists paid "advanced services". They include "Server-side verification of security feature requirements, including Secure Boot, TPM, and HVCI" [S3].
- **Windows on Arm.** The same page requires Secure Boot, TPM and HVCI for Windows on Arm.
- **Old Linux path.** It says Wine/Proton players "will use the Linux client module". Linux support needs SDK 1.14 or later plus an activated Linux client module [S3].
- **EOS 1.19.2.1 (2026-09-22).** Added `EOS_AntiCheatClient_GetSystemRequirementStatus`, which returns NotMet, MetWithWarning or FullyMet plus a localized reason. Epic states these client values are for UI only; "server verification based on remote attestation" is part of the paid Anti-Cheat advanced services [S4][S5].
- **EOS 1.20.0.3 (2026-11-17).** "With a paid enterprise agreement, your game server can now require players to meet system security requirements, such as Secure Boot, to join a protected session." It also introduces `EOS_AntiCheatClient_GetSystemConfig` [S4][S5]. EOS 1.20.1.2 was released 2026-12-01. Its anti-cheat entry lists only a bug fix, with no Linux v2 item [S5].
- [analysis] Epic already runs a server-side, remote-attestation-based "system requirements" service across platforms. EAC Linux v2's "secure boot with attestation" very likely plugs into it. Whether Linux v2 enforcement is free or tied to the paid tier is not stated anywhere. This matters for which games will actually enforce v2 (see open questions).

**1.3 What has not been published (as found).**
- No Epic developer page specific to EAC Linux v2 (requirements, evidence format or API) was found. No EOS release note mentions Linux v2 [S5]. Bazzite's PR author notes the absence of "real documentation" [S12].
- **Key list.** No public well-known-key repository from Epic. The community tool EacReadyChecker notes Epic has not published certificates and keeps its own fingerprint list [S26] [community].
- **Fortnite pilot.** No Linux client was released. Epic told The Verge there is no timeline, as quoted by [S21] [secondary]; The Verge was not fetched.
  - *Update 2026-12-03:* superseded. Epic's beta post of 2026-12-02 says Fortnite (Windows build, Proton, Epic Games Launcher) is available on Linux with EAC v2. Epic's player guide lists per-distribution kernel arguments. See `evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md`.
- **Panel.** No date or recording was found for the Spaleta panel.

**1.4 Launcher route [S8] [secondary].**
- Epic's launcher-preview post (store.epicgames.com, quoted by GamingOnLinux; the store page itself returned HTTP 403 to this session) says Fortnite comes to Linux via the Epic Games Launcher once v2 works "with a critical mass of distro maintainers".
- The launcher preview officially supports Ubuntu 22.04+, Fedora 43+ and Debian 12+.
- GamingOnLinux observed that it runs Windows games through a GE-Proton runtime in `~/.local/share/com.epicgames.eglv2/compat/runtime/`.
- [analysis/unverified] Whether the Fortnite pilot will be a native Linux build or the Windows build under Proton is not stated.

### 2. Requirement-by-requirement interpretation: what a verifier would have to observe

**2.0 Background: what is measured, and by whom.** Sources: UAPI.7 PCR registry [S41], shim README.tpm [S46], GRUB manual [S45], systemd-boot and systemd-stub manuals [S42][S43], Linux EFI stub source [S36].

| PCR | Who extends it | What (relevant to EAC v2) |
|---|---|---|
| 0-3 | Firmware | Firmware code/config, option ROMs |
| 4 | Firmware; shim; systemd-stub | Authenticode hash of each PE image loaded (shim, GRUB/systemd-boot, kernel/UKI). Shim extends the binaries it chain-loads or verifies through `shim_lock` [S46]. |
| 5 | Firmware; systemd-boot | GPT; `loader.conf` [S41] |
| 7 | Firmware; shim | Secure Boot policy (SecureBoot, PK, KEK, db, dbx). One `EV_EFI_VARIABLE_AUTHORITY` per certificate that authorised a loaded image. Shim logs the matching cert as "db", "vendor_db", "MokListRT" or "Shim" (vendor cert), plus MokSBState and SBAT [S46][S41]. |
| 8 | GRUB | Every executed command (`grub_cmd:`) and the kernel command line (`kernel_cmdline:`) [S45] |
| 9 | GRUB; Linux EFI stub | Files GRUB reads (kernel, initrd) [S45]. The EFI stub measures initrds ("Linux initrd") and the kernel's LoadOptions, i.e. its command line, as tagged event "LOADED_IMAGE::LoadOptions" [S36] (current mainline source; first kernel version not checked). |
| 11 | systemd-stub | All UKI sections, including the embedded `.cmdline` and initrd [S43] |
| 12 | systemd-boot; systemd-stub | Kernel command line of Type #1 entries (systemd-boot). Command-line overrides, credentials and `.addon.efi` command-line additions (systemd-stub) [S42][S43]. |
| 14 | shim | MokList, MokListX, MokSBState [S46] |

- **Event log location.** The firmware event log is exported at `/sys/kernel/security/tpm0/binary_bios_measurements`. Bazzite's checker replays it with `tpm2_eventlog` [S13].
- **systemd userspace measurements.** Current systemd (manual v262) also has userspace services that extend PCRs and log to `/run/log/systemd/tpm2-measure.log`, not to the firmware log [S41][S44]:
  - `systemd-pcrphase` extends PCR 11 at boot milestones.
  - `systemd-pcrosseparator` extends PCRs 0-7, 9 and 12-14 with "os-separator".
  - [analysis] A verifier that replays only the firmware log will see PCR mismatches if these services run. TGOS must confirm Epic's verifier handles this, or leave them out of the competitive boot.

**2.1 Signed kernel with a well-known key (Requirement 1).**
- **Observation.** The certificate that authorised the kernel image appears in PCR 7:
  - With shim+GRUB, as the shim "Shim" or "MokListRT" authority, or as a db cert.
  - With systemd-boot or direct UKI boot, as the db cert that verified the image [S46][S41].
  - The kernel's PE digest is also in PCR 4.
- [analysis] Matching PCR 4 digests against a database of every distro kernel build would be impractical. The PCR 7 authority set is the practical evidence. A verifier would require every authority in PCR 7 to be on the well-known list. The exceptions would be firmware/option-ROM certificates. CachyOS says a Microsoft certificate in the log "is fine (used for GPU firmware)" [S15].
- **Local check (community tools).** `sbverify --list` on the running kernel, with the subject matched against the list [S13][S26].
- **Reference implementation [CachyOS, primary for CachyOS].** Do not re-sign the distro-signed kernel or bootloader with a user key. A second signature, or a UKI re-signed by the user's key, fails EAC [S15].

**2.2 Signed modules, including out-of-tree (Requirement 1).**
- **Not measured.** Module loads are not measured into the TPM by default. IMA could measure them into PCR 10, but no distro default does.
- **How provenance is enforced instead.**
  1. The signed kernel image carries its built-in trusted keys. Distros sign in-tree modules with a per-build ephemeral key whose certificate is compiled into the kernel image [S39]. The NixOS discussion notes this is why a fixed list of module keys is impractical [S25].
  2. Lockdown integrity forces module signature verification (`LOCKDOWN_MODULE_SIGNATURE`) [S32].
  3. MOK certificates enter the kernel's trusted (`.machine`) keyring when `CONFIG_INTEGRITY_MACHINE_KEYRING=y` and shim's MokListTrustedRT allows it. Otherwise they go to the `.platform` keyring. db certificates always go to `.platform`, which upstream does not use for module verification [S35].
  - [analysis] That is exactly why Epic requires every MOK to be well-known but allows custom db keys. MOKs can sign modules; db keys cannot (upstream). MOKs are attestable through the PCR 14 measurements [S46].
- **Local checks.** Kernel taint bit 13 (8192, "unsigned module loaded") and per-module `taint` containing `E` [S13][S39]. `modinfo -F signer`. `keyctl list %:.builtin_trusted_keys`, `%:.machine` and `%:.secondary_trusted_keys`.
- **Default distro configs [primary]:**
  - Fedora (kernel-ark fedora-7.2) and Ubuntu 26.04/26.10 both enable `CONFIG_INTEGRITY_MACHINE_KEYRING=y`, so MOKs can sign modules there [S47][S48].
  - CachyOS's EAC kernel disables it, stating that MOKs "must not be able to sign modules" because they would let user-built modules load under lockdown. It also enforces `MODULE_SIG_FORCE` [S17].
- **NVIDIA:**
  - **Ubuntu.** Ships NVIDIA modules from `linux-restricted-modules`, signed with a Canonical "Ubuntu Modules signing key" whose certificate is built into Ubuntu kernels [S49]. [analysis] These should qualify, but Epic has not confirmed.
  - **Fedora.** Users typically build RPM Fusion akmods signed by a locally generated MOK. That fails the requirement [S9].
  - **Bazzite.** Ships pre-built kmods signed by the "ublue akmods" key, an Epic-listed Universal Blue key [S26][S11].
  - **CachyOS.** Builds nvidia-open and nvidia-580xx inside the EAC kernel package and signs them with that build's key. DKMS modules will not load [S15][S17].

**2.3 TPM 2.0 (Requirement 2).**
- **Local check.** `/sys/class/tpm/tpm0/tpm_version_major` equals 2 [S13].
- **Remote check [analysis/unverified].** Attestation needs a quote signed by an attestation key whose link to a genuine TPM is proven through the TPM's Endorsement Key certificate. Garrett describes this as the presumed design [S23] [secondary/expert]. Epic has not published its evidence format.
- **Practical note.** Bazzite detects firmware with the SM3_256 PCR bank enabled, which tpm2-tools cannot replay, and tells users to disable it [S13] [community].

**2.4 Secure Boot enabled, only well-known keys used (Requirement 3).**
- **Remote evidence.** PCR 7 shows `SecureBoot`=1 and the PK, KEK, db and dbx contents. Shim's MokSBState shows whether shim validation was disabled with `mokutil --disable-validation`; Bazzite treats "validation is disabled" as a failure [S13][S46]. The authority events are the set of certificates actually used.
- **Policy reading.** Epic's wording ("only well-known keys are used to boot") and FAQ (custom db keys OK) together mean the authorities *used* must be well-known; db may contain other keys.
- **Firmware that does not enforce.** CachyOS found MSI boards whose default policy boots images *without verifying them* even with Secure Boot on. The log then lacks the authority event and their check fails. The fix is "Image Execution Policy: Deny Execute" or "Secure Boot Preset: Maximum Security" [S15] [primary for CachyOS]. TGOS must detect this.
- **Microsoft CA rollover [primary].** Microsoft UEFI CA 2011 expired 2026-06-27. It is replaced by "Microsoft UEFI CA 2023" (bootloaders) and a separate "Microsoft Option ROM UEFI CA 2023" (option ROMs). The 2011 KEK CA expired 2026-06-24 [S50].
  - Epic's list says only "Microsoft UEFI CA".
  - EacReadyChecker counts both the 2011 and 2023 UEFI CAs but not the Option ROM CA [S26] [community].
  - [analysis] A GPU option ROM signed by the 2023 Option ROM CA will show up as a PCR 7 authority. Whether Epic accepts it is an open question.

**2.5 Measured boot present (Requirement 4).**
- **Epic's wording.** It requires "these measurements to be present". systemd-boot and GRUB typically measure by default [S1].
- **Community operational definitions:**
  - Bazzite: an event log exists and contains events in PCR 8/9 (GRUB) or 11/12 (systemd-boot/stub) [S12][S13].
  - EacReadyChecker: replaying the log reproduces the TPM's PCR values, and the boot manager measured the kernel [S26].
  - CachyOS: the boot manager must verify against db *and* measure. systemd-boot does; Limine does not; rEFInd and GRUB signed with the user's key are not accepted [S15].
- **Distro status.** Fedora carries the GRUB TPM patches [S46]. Bazzite (Fedora shim+GRUB) passed Bazzite's measured-boot check on `bazzite:unstable` 45.20261016 [S12]. Ubuntu's GRUB measurement behaviour was not verified.

**2.6 IOMMU enabled, passthrough disabled, for non-handheld devices (Requirement 5).**
- **What "passthrough" means [primary].** The kernel's default DMA domain is either *identity* or *translated*:
  - Identity ("Passthrough", `iommu=pt`, `iommu.passthrough=1`, or `CONFIG_IOMMU_DEFAULT_PASSTHROUGH=y`): device addresses equal physical addresses, so any bus-mastering device can reach all RAM.
  - Translated: each device reaches only IOVA ranges its driver mapped [S29][S37].
- **Concrete pass conditions [analysis]:**
  - VT-d or AMD-Vi enabled in firmware, so the DMAR or IVRS table is present.
  - The kernel IOMMU driver is active.
  - Every IOMMU group's default domain is `DMA` or `DMA-FQ`, never `identity`, readable at `/sys/kernel/iommu_groups/*/type` [S37].
- **Intel trap [primary].** When the kernel leaves Intel IOMMU off by default, as Fedora does (`CONFIG_INTEL_IOMMU_DEFAULT_ON` not set [S47]), firmware "platform opt-in" DMA protection force-enables VT-d. It then applies "identity map for all devices except those marked as being untrusted" [S37]. `/sys/class/iommu` is populated but internal devices are in passthrough.
  - Bazzite's checker looks only at `/sys/class/iommu`, kernel arguments and `CONFIG_IOMMU_DEFAULT_PASSTHROUGH`. [analysis] It could pass this case wrongly [S13].
  - Robust checks: the per-group `type`, and the boot log line "iommu: Default domain type: Translated/Passthrough" [S37].
- **Lazy vs strict.** Fedora and Ubuntu default to lazy invalidation (`DMA-FQ`) [S47][S48]. The kernel docs say lazy mode trades "reduced device isolation" for throughput [S29]. Epic does not mention strict mode.
- **Runtime downgrade [primary code, analysis].** A process with CAP_SYS_ADMIN and CAP_SYS_RAWIO can write `identity` to an IOMMU group's `type` file if no driver is bound. The code path has no lockdown check [S37]. Boot-time evidence therefore does not guarantee runtime state. EAC's agent, or TGOS, must police this.
- **Measured evidence.** Only the command line (`iommu.passthrough=0`, `intel_iommu=on`, no `iommu=pt`), plus knowledge of the signed kernel's defaults. Firmware IOMMU enablement is not cleanly attestable [analysis].
- **Handheld exemption.** Epic does not define "handheld" [S1].
  - Bazzite treats Valve hardware or SMBIOS chassis types 30-32 as handheld [S13].
  - EacReadyChecker uses "handheld or tablet chassis" [S26].
  - [analysis] How Epic classifies devices, including handhelds with USB4 or OCuLink external PCIe, is unknown.

**2.7 Lockdown integrity mode, explicitly at boot (Requirement 6).**
- **Kernel facts [primary]:**
  - Lockdown has three levels: none, integrity and confidentiality. It can only be raised, never lowered.
  - It can be set from the `lockdown=` early parameter, from Kconfig (`LOCK_DOWN_KERNEL_FORCE_*`), or at runtime by writing to `/sys/kernel/security/lockdown`.
  - The kernel logs the source, e.g. "Kernel is locked down from command line", "from Kernel configuration" or "from securityfs" [S31].
  - Integrity blocks unsigned modules, /dev/mem, kexec_load, hibernation, PCI BAR/config access, ioport, MSR writes, ACPI table overrides, debugfs, `bpf_probe_write_user` and more. Confidentiality adds kcore, kprobes, `bpf_probe_read_kernel`, perf, tracefs and others [S32][S33].
- **Why "explicitly at boot" [analysis].**
  - A `lockdown=integrity` token in the command line is measured (PCR 8, 12, 11 or 9 as above). A runtime write is not measured and happens after userspace has run.
  - Fedora and Ubuntu already enable lockdown when Secure Boot is on, through distro options `CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT` and `CONFIG_LOCK_DOWN_IN_SECURE_BOOT` [S47][S48]. That state is implicit and not visible in the event log.
  - CachyOS states EAC checks the measured command line [S17]. TGOS should set both the command-line token and the build-time default.
- **LSM-ordering pitfall [primary code, analysis].**
  - If the lockdown LSM is not an *early* LSM (`CONFIG_SECURITY_LOCKDOWN_LSM_EARLY` off) and a command-line `lsm=` list omits "lockdown", its hooks are never registered. The `lockdown=` token would then be present but ineffective [S31][S38].
  - Fedora and Ubuntu set LSM_EARLY=y [S47][S48]. A verifier should still check `lsm=`, and TGOS should keep lockdown early.
- **Integrity vs confidentiality.** Epic says integrity. Bazzite accepts confidentiality as a superset [S13]. EacReadyChecker fails confidentiality [S26]. [analysis] Confidentiality removes `bpf_probe_read_kernel` [S33], which plausibly breaks Epic's eBPF programs. Use exactly `integrity`.
- **Bazzite specifics [primary].** The OGC kernel used by Bazzite removed `lockdown` from `CONFIG_LSM` on 2026-08-03 ("Disable lockdown until ryzenadj is no longer a requirement for TDP control") for its Fedora, Arch and Ubuntu flavours [S14]. Bazzite tells handheld users to "hold off" enabling lockdown [S11], and its checker suggests adding `lockdown=integrity` [S13].
  - [analysis] Lockdown blocks the MSR/PCI/devmem paths that TDP tools such as ryzenadj use. This is a real trade-off for handheld gaming.

**2.8 kexec disabled, explicitly at boot (Requirement 7).**
- **Kernel facts [primary]:**
  - `kernel.kexec_load_disabled` disables both `kexec_load` and `kexec_file_load`. It is one-way: it cannot be reset to 0 [S30][S34].
  - The kernel docs note it "allows a kexec image to be loaded before disabling the syscall" [S30]. Setting it via `sysctl.kernel.kexec_load_disabled=1` on the command line applies it "right before loading the init process" [S29], so no userspace can pre-load an image.
  - Alternatives: build without `CONFIG_KEXEC`/`CONFIG_KEXEC_FILE`, or set the `kexec_load_limit_reboot`/`_panic` sysctls (which can only be made more restrictive) [S30].
- **Why lockdown alone is not enough [primary code, analysis].**
  - Lockdown blocks `kexec_load`, but `kexec_file_load` stays allowed if the image signature verifies [S34].
  - Verification tries the secondary keyring and then falls back to the *platform* keyring, which holds UEFI db and MOK certificates [S34][S35].
  - Epic explicitly allows custom db keys. So a player could sign a modified kernel with their own db key and kexec into it from a compliant boot. PCRs are not reset by kexec, so the log would still describe the compliant kernel.
  - A NixOS boot-security maintainer called the kexec requirement "a bit odd" because lockdown already restricts kexec to signed kernels [S25]. This analysis shows why it is still needed.
- **Defaults [primary].** Fedora, Ubuntu (26.04/26.10) and the CachyOS base config all have `CONFIG_KEXEC=y` and `CONFIG_KEXEC_FILE=y` [S47][S48][S17]. Disabling kexec also disables kdump [S20] [secondary].
- **Evidence.** A measured command-line token, plus `/proc/sys/kernel/kexec_load_disabled` equal to 1. A missing sysctl means a kernel built without kexec [S26][S13].

**2.9 BPF LSM loaded and active (Requirement 8).**
- **Kernel facts [primary].** Needs `CONFIG_BPF_LSM=y` and "bpf" in the active LSM list (`CONFIG_LSM`, or `lsm=` which overrides it) [S29][S39]. The active list is readable at `/sys/kernel/security/lsm` [S13].
- **Default `CONFIG_LSM` values [primary]:**

| Kernel | `CONFIG_LSM` | bpf active by default? |
|---|---|---|
| Fedora | `lockdown,yama,integrity,selinux,bpf,landlock,ipe` | Yes |
| OGC/Bazzite | `yama,integrity,selinux,bpf,landlock,ipe` | Yes |
| Ubuntu 26.04 (kernel 7.0) and 26.10 (kernel 7.3) | `landlock,lockdown,yama,integrity,apparmor,bpf` | Yes |
| Ubuntu 24.04 GA kernel 6.8 | `landlock,lockdown,yama,integrity,apparmor` | No |

  Sources: [S47][S14][S48].
- **Remote evidence [analysis].** Only through an explicit `lsm=` token or knowledge of the signed kernel's config. The practical test is that the EAC service's BPF LSM programs attach successfully.

**2.10 Attestable vs local-only (summary) [analysis based on 2.0-2.9].**

| Requirement | In TPM event log? | Local runtime signal |
|---|---|---|
| Kernel signed (well-known) | Yes: PCR 7 authority, PCR 4 digest | `sbverify --list` |
| Modules signed (well-known) | Indirect: kernel identity + MOK list (PCR 14) + lockdown token | taint bit 13, `modinfo -F signer`, keyrings |
| All MOKs well-known | Yes (PCR 14; PCR 7 for MOKs used) | `mokutil --list-enrolled` |
| TPM 2.0 | Yes (quote + EK certificate) | sysfs |
| Secure Boot, well-known authorities | Yes (PCR 7) | `mokutil --sb-state`, efivars |
| Measured boot | Yes, by definition (replay) | `tpm2_eventlog` + `tpm2_pcrread` |
| IOMMU on, no passthrough | Command-line tokens only | `/sys/kernel/iommu_groups/*/type`, dmesg |
| Lockdown integrity | Command-line token only | `/sys/kernel/security/lockdown`, dmesg source |
| kexec disabled | Command-line token only | `/proc/sys/kernel/kexec_load_disabled` |
| BPF LSM | Command-line token or kernel config | `/sys/kernel/security/lsm`, successful attach |

### 3. How the v2 runtime is described, and what is inferred

- **Epic's own description [primary] [S1]:**
  - No kernel module.
  - A systemd service that starts with the protected game and stops on exit, installed after a prompt on first launch.
  - eBPF programs on BPF LSM hooks that "restrict other processes from reading or writing protected game process memory", and that monitor "for cheats loaded in different ways".
  - Requirements are checked when a protected game starts.
- **Kernel hooks this maps to [primary code, analysis].** The relevant memory-access paths all go through `ptrace_may_access()` and so through the LSM hook `security_ptrace_access_check`:
  - `ptrace` attach.
  - `/proc/<pid>/mem`, which uses `PTRACE_MODE_ATTACH`.
  - `process_vm_readv/writev`, which uses `mm_access(..., PTRACE_MODE_ATTACH_REALCREDS)`.
  - A BPF LSM program can deny all of these [S40][S39].
- **Gaps lockdown leaves open [analysis].** Integrity mode does not restrict `bpf_probe_read_user` or `bpf_copy_from_user_task` [S33]. EAC therefore has to police other processes' BPF use itself, through the LSM `bpf*` hooks. The service needs root (CAP_BPF/CAP_SYS_ADMIN) to load LSM programs, which is the likely reason it is a system service.
- **Attestation flow [secondary/expert analysis].** Garrett reads the design as remote attestation, and argues it can be defeated [S23]:
  - The TPM produces a signed quote of the boot measurements.
  - A server checks that the quote came from a real TPM (EK certificate chain), that Secure Boot was on, and which keys were used.
  - Attack 1: reset a plug-in discrete TPM through its reset pin and replay a good log while running a modified kernel.
  - Attack 2: attach a separate TPM through a USB-to-SPI bridge and program it with good measurements.
  - Garrett notes server-side detection could then ban that TPM, raising the cost to about $20 per attempt.
  - Lobsters commenters suggested whitelisting CPU-integrated firmware-TPM vendors to raise the bar [S24] [community].
  - [unverified] Epic has not described its evidence format, its accepted EK roots, or any mitigation.
- **Proton integration [unverified].**
  - In v1, Proton loads EAC's native Linux library (`easyanticheat_x64.so`) next to the Windows DLL [S6].
  - How the v2 client module talks to the systemd service, and whether Steam's Proton EAC path supports v2, is unpublished.
  - Epic's launcher preview uses GE-Proton for Windows games [S8].

### 4. Ecosystem responses since 2026-10-14

**4.1 Fedora.**
- **Jef Spaleta (Fedora Project Leader) [primary] [S9]:**
  - On hardware with in-kernel drivers from signed Fedora kernels, a user should be "just some kernel commandline settings away" from compliance, e.g. via a selectable boot option.
  - He will relay unresolved questions to Epic for a FAQ.
  - He "fully expect[s] MOK signed drivers will be a problem". He points to the in-tree Nova driver work and to Bazzite as a downstream that can fill the NVIDIA gap.
  - He calls Epic's described approach "well inline with how I would design an anticheat system framework". He frames compliance as a boot-time user choice.
  - He says the parameters' trade-offs should be documented, and that he cannot ask detailed questions until a prototype exists.
- **Fedora defaults.** Another participant cites Fedora's `CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT` [S9], which kernel-ark confirms [S47].
- **RPM Fusion.** Its NVIDIA maintainer (Leigh Scott) stated "zero interest" in providing pre-compiled signed modules for EACv2, citing effort and Fedora's kernel cadence [S9][S10].
- **Antheas Kapenekakis [community/downstream maintainer] [S9].** Raised several issues:
  - Packaging and SELinux confinement for a rootful, self-updating binary on Fedora and immutable systems.
  - Building NVIDIA open modules alongside the kernel and signing them with the ephemeral key.
  - Hardening build and signing infrastructure, because an approved key becomes a commercially valuable target.
  - Revocation pain for shims and MOKs.
- No Fedora Change proposal or FESCo decision to change defaults was found.

**4.2 Universal Blue / Bazzite [primary].**
- **Bazzite 45 (2026-11-03, posted by Bazzite maintainer "kylegospo") [S11]:**
  - "They were kind enough to make us one of the accepted well-known signing keys", and "further discussions are underway".
  - Adds `ujust check-anticheat`.
  - Handheld users should hold off on lockdown.
  - "Steam Deck users must not enable Secure Boot".
  - VFIO setup now uses `iommu=on` instead of `iommu=pt` to comply.
- **Checker (PR #6065, merged 2026-10-16) [S12][S13].** Report-only. It checks kernel signer, module taint, Secure Boot, MOKs against the list, TPM, PCR 8/9/11/12 events, IOMMU/passthrough kernel arguments (handheld-exempt), lockdown, the `kexec_load_disabled` sysctl and BPF LSM. Fixes are printed as `rpm-ostree kargs` commands.
- **Signing setup.** Bazzite's kernel is the OGC kernel signed "ublue kernel", and its modules are signed "ublue akmods". Both are enrolled as MOKs over Fedora's shim [S12][S26].

**4.3 CachyOS [primary for CachyOS] [S15][S16][S17][S19].**
- **Timeline.** Draft announced late October; shipped in the 2026-11-22 release.
- **Contents:** an opt-in `linux-cachyos-eac` kernel, a CachyOS-signed systemd-boot, the `cachyos-eac-signing-key` package (enrols the "CachyOS EAC CA" in db, *not* MOK), `eac-setup`/`eac-status`, and packaged NVIDIA/ZFS/r8125 modules. DKMS is not supported.
- **Boot path.** The EAC entry is reached by BootNext through the signed systemd-boot. Limine/rEFInd/GRUB users keep their own loader for daily use.
- **EAC kernel build** forces:
  - Lockdown integrity, early.
  - `MODULE_SIG_FORCE`, with the machine keyring disabled.
  - Hibernation off.
  - `ACPI_TABLE_UPGRADE` off ("ACPI tables from the initramfs are loaded before the lockdown hook is registered ... The initramfs is not signed").
  - `INTEL_IOMMU_DEFAULT_ON`, no passthrough default, no ACS override.
  - An SBAT section.
  - Signing through PKCS#11 or a hardware token.
- **Epic trust.** CachyOS says the key is one "Epic trusts" [S16]. A Terapep check on 2026-11-25 found CachyOS still absent from Epic's public list [S21] [secondary], and R1's re-fetch on 2026-12-01 confirms the public list is unchanged [S1].

**4.4 NixOS [S25] [community, incl. project lead].**
- **Status.** The boot-security co-lead (author of autopen/kmodigest) says the requirements are "wholly compatible" with NixOS's planned Secure Boot work. NixOS has no first-party signing keys yet, and shim review plus Epic listing are further milestones.
- **Module keys.** Epic cannot maintain fixed module-key lists given ephemeral keys. In-kernel embedded module certificates, such as kmodigest, should be fine.
- **Proposed tactic.** Package a Universal Blue binary kernel plus Fedora's shim as a NixOS "specialisation". This is a derived-image tactic directly relevant to TGOS.

**4.5 Canonical/Ubuntu, openSUSE/SUSE, Debian, AlmaLinux, Rocky.**
- No official statements were found before the search budget ran out.
- Their CAs are on Epic's list [S1]. Press coverage (e.g. OMG! Ubuntu) notes that Ubuntu's kernel is signed with a listed key [S28] [secondary].

**4.6 Valve / Steam Deck / Steam Machine.**
- Epic says the Deck lacks the required features and that it is talking with Valve [S1].
- CachyOS warns that the Deck has no standard Secure Boot toggle and that enrolling keys can leave it unbootable [S15].
- A Bazzite maintainer says Valve devices have no Secure Boot keys enrolled, and that the Steam Machine probably does not support Secure Boot either [S11] [community].
- No Valve statement was found.

**4.7 Security commentary.**
- Garrett's bypass analysis is covered in section 3 [S23]. Lobsters participants add that DMA cards plus overlay boxes are the high-end cheat vector, which the IOMMU requirement targets [S24] [community].
- TechPowerUp lists PCI passthrough, hibernation and kdump as features broken by the requirements [S20] [secondary].

**4.8 The well-known key list: what is public.**
- **Epic's list.** Only the nine owner names (no certificates) [S1].
- **Third-party fingerprints [community].** EacReadyChecker lists SHA-256 fingerprints, each taken from the distro's signed shim (`.vendor_cert`) and cross-checked against the distro's `rhboot/shim-review` submission. Last checked 2026-10-26 [S26]. Provenance is third-party and not endorsed by Epic. Verify before use.

| Epic owner name | Certificate (subject CN) | SHA-256 (per EacReadyChecker) |
|---|---|---|
| Canonical Ltd. Master Certificate Authority | Canonical Ltd. Master Certificate Authority | ED:1F:E7:2C:B9:CA:31:C9:AF:5B:75:7A:FC:D7:33:32:3D:67:58:25:03:2E:6C:ED:7F:E1:AE:9E:B7:67:99:8C |
| Fedora Secure Boot CA | fedoraca (OU=Fedora Secure Boot CA 20200709) | A3:B3:84:81:0D:48:F1:66:6D:5D:F0:1C:06:84:C5:F5:32:5B:57:EF:5D:EE:52:23:D9:BF:66:AE:EF:EF:33:2E |
| Fedora Secure Boot CA | Fedora Secure Boot CA (2012, expired) | 14:7D:D2:DC:D7:0F:9B:12:D7:21:40:4B:53:D8:B0:7A:51:1D:59:BC:DE:74:7D:38:A4:C3:3E:B2:79:C3:02:DB |
| Universal Blue | ublue kernel | 4E:5C:68:47:4C:B1:33:FD:89:84:D9:59:97:62:CE:CE:91:00:C3:E6:CD:8A:97:09:AE:AA:BD:85:DD:9E:70:D1 |
| Universal Blue | ublue akmods | C0:1E:F5:E7:FB:9F:61:08:FC:58:73:5F:7E:EB:4D:EC:08:47:64:A8:AA:C4:04:83:1E:0C:E3:F9:DA:63:75:7D |
| Debian Secure Boot CA | Debian Secure Boot CA | 07:96:46:97:4B:CE:09:B1:F0:4D:A6:7B:D7:22:D1:FB:09:47:AE:4C:40:10:BC:CD:BB:A5:2D:5B:23:CB:F1:A2 |
| openSUSE Secure Boot CA | openSUSE Secure Boot CA | 20:7C:5D:A8:02:26:97:33:F7:E6:9B:FB:38:DD:DC:35:DC:13:97:47:DC:75:1D:C9:BB:04:C6:9D:5B:EF:BB:7D |
| SUSE Linux Enterprise Secure Boot CA | SUSE Linux Enterprise Secure Boot CA | C3:15:E3:76:90:D6:84:7D:66:03:DB:8C:6F:7B:4C:20:AA:E7:C8:9A:F3:BF:5E:8E:41:C4:84:16:EA:1D:A5:B4 |
| Rocky Linux Secure Boot Root CA | Rocky Linux Secure Boot Root CA | BB:EB:A8:B3:7A:B5:D2:28:9F:F1:E8:20:52:7C:85:2C:5E:9E:E7:13:AB:8D:14:FC:89:9E:E6:0D:D7:46:42:27 |
| Microsoft UEFI CA | Microsoft Corporation UEFI CA 2011 | 48:E9:9B:99:1F:57:FC:52:F7:61:49:59:9B:FF:0A:58:C4:71:54:22:9B:9F:8D:60:3A:C4:0D:35:00:24:85:07 |
| Microsoft UEFI CA | Microsoft UEFI CA 2023 | F6:12:4E:34:12:5B:EE:3F:E6:D7:9A:57:4E:AA:7B:91:C0:E7:BD:9D:92:9C:1A:32:11:78:EF:D6:11:DA:D9:01 |
| AlmaLinux Secure Boot CA | AlmaLinux Secure Boot CA (+2 expired EV certs in the same shims) | 3D:5C:19:8D:C5:84:9C:E4:0D:55:D6:A8:8F:CA:C3:98:32:7D:84:D6:AA:25:E0:B9:1E:89:75:7B:72:7E:6D:EA |

Notes:
- CachyOS EAC CA is not on Epic's public list, although CachyOS claims Epic trusts it [S16][S21].
- Red Hat's RHEL/CentOS CAs, the Windows CAs and the Option ROM CA are not named by Epic [S26].
- Universal Blue's keys are MOKs over Fedora's shim, not shim vendor certificates [S26].

### 5. Pre-v2 EAC on Linux and Proton, and why it was weaker

- **History [primary]:**
  - Native Linux game clients have been supported since 2014 [S1].
  - On 2021-09-23 Epic extended EAC (via EOS) to native Linux/Mac builds. It added Wine/Proton support that developers activate "with just a few clicks" in the developer portal, starting with that SDK release [S2]. EOS docs: SDK 1.14+ and an activated Linux client module [S3].
  - In January 2022 Valve simplified the process: no SDK update or EOS integration needed. Enable Linux in the EAC dashboard and ship `easyanticheat_x64.so` next to `EasyAntiCheat_x64.dll` [S7] [secondary quoting Valve].
  - Valve's current Steamworks docs say Proton supports EAC "without requiring any recompilation" but each build must be enabled manually. They recommend user-space anti-cheat and state kernel-space solutions "are not currently supported" under Proton [S6] [primary].
- **Model.** Per-game opt-in, user-mode client module only, no kernel component, and no platform requirements.
- **Why weaker [primary statements + analysis]:**
  - Epic says the Linux implementation "couldn't offer the same level of protection" as Windows, so many games never opted in, Fortnite included [S1].
  - In February 2022 Tim Sweeney said Epic lacked confidence it could fight cheating "at scale under a wide array of kernel configurations" [S21] [secondary quoting The Verge/Sweeney].
  - EA blocked Linux/Steam Deck from Apex Legends in 2024. It said it could not reliably tell a legitimate Steam Deck from a cheat claiming to be one [S51] [secondary; search-result summary, page not fetched].
  - [analysis] Without kernel integrity and attestation, a user-mode client cannot tell whether:
    - root, ptrace, `process_vm_readv` or BPF are reading game memory;
    - the kernel itself is modified;
    - a DMA device is reading RAM;
    - Wine/Proton was patched.
  - v2 targets exactly these gaps with lockdown, BPF LSM, IOMMU, signed and measured boot, and attestation.

---

## Requirements discovered

Categories:
- **TI** = technical_incompatibility.
- **PSD** = platform_security_deficiency.
- **PA** = publisher_authorization.

Default columns describe stock installs as of 2026-12-01, from the configs and sources cited. "Partial" means it depends on hardware, firmware or user setup.

| # | Requirement | Required by + URL | Category | Windows mechanism | Linux equivalent | Default: Fedora / Bazzite / Ubuntu | How to verify independently |
|---|---|---|---|---|---|---|---|
| 1 | Kernel image signed with a well-known key | Epic req. 1 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD (signing) + PA (key must be listed) | Secure Boot chain to Microsoft-signed boot manager/kernel; EAC kernel driver checks (Epic says Windows "rely heavily on a kernel driver") | shim → GRUB/systemd-boot verifying vmlinuz/UKI against db/vendor cert/MOK | F: Yes (Fedora CA). B: Yes ("ublue kernel" MOK; Universal Blue listed). U: Yes (Canonical) | `sbverify --list /path/vmlinuz`; event log PCR 7 `EV_EFI_VARIABLE_AUTHORITY` certificates ⊆ list; PCR 4 kernel digest [S13][S46] |
| 2 | All loaded modules signed by a well-known key, incl. out-of-tree (NVIDIA); no unsigned module loaded this boot | Epic req. 1 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD + PA (which module signers count) | Kernel-mode code signing via Microsoft; HVCI (general knowledge) | `MODULE_SIG(_FORCE)`/`module.sig_enforce`, lockdown; per-build key in kernel; machine keyring | F: in-tree Yes; NVIDIA via RPM Fusion akmods + local MOK: No. B: Yes for shipped kmods ("ublue akmods"). U: in-tree Yes; NVIDIA LRM signed by Canonical built-in key: likely Yes (unconfirmed by Epic); DKMS: No | `cat /proc/sys/kernel/tainted` (bit 13 = 8192); `/sys/module/*/taint` has no `E`; `modinfo -F signer`; `keyctl list %:.builtin_trusted_keys` / `%:.machine` [S13][S39] |
| 3 | Every enrolled MOK is well-known; custom keys in db, not MOK | Epic FAQ [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD (configuration) + PA | n/a (no MOK; db/KEK managed by OEM/Microsoft) | shim MokList (measured to PCR 14); kernel machine keyring | F: Yes unless a local akmods/DKMS MOK is enrolled. B: Yes if only ublue MOKs. U: Yes unless a DKMS MOK is enrolled | `mokutil --list-enrolled` / `--export` + fingerprint match; PCR 14 "MokList" events [S13][S46] |
| 4 | Signing CA/key appears on Epic's well-known list (list is Epic-maintained, not yet open source) | Epic "Join the initiative" + FAQ [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PA | Single Microsoft root; no per-OS list | Email `linux-gaming@epicgames.com`; future PRs to the list | F: Listed. B: Listed ("accepted" per Bazzite [S11]). U: Listed. (CachyOS: claimed, not on public list) | Compare against Epic's page or future repo; third-party fingerprints [S26] |
| 5 | TPM 2.0 present and enabled in firmware | Epic req. 2 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD (firmware setting) | TPM 2.0 (Windows 11 baseline; EOS requires SB/TPM/HVCI on Windows on Arm [S3]) | tpm_tis/tpm_crb, `/dev/tpmrm0` | All: hardware/firmware dependent; drivers present | `cat /sys/class/tpm/tpm0/tpm_version_major` = 2; `tpm2_getekcertificate` (EK certificate exists) [S13] |
| 6 | Secure Boot on (not Setup Mode; firmware actually enforcing), only well-known authorities used; shim validation not disabled | Epic req. 3 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2); firmware-enforcement issue [S15](https://wiki.cachyos.org/configuration/easy_anti_cheat/) | PSD (+ PA for the list) | UEFI Secure Boot; Measured Boot | Same UEFI Secure Boot; shim MokSBState | F: supported. B: supported (MOK enrolment step; never on Steam Deck). U: supported | `mokutil --sb-state` (no "validation is disabled"); SecureBoot/SetupMode efivars; PCR 7 SecureBoot=1 + authority events present (missing authority ⇒ firmware not verifying) [S13][S15] |
| 7 | Microsoft UEFI CA 2023 in db when boot components are signed under it (2011 CA expired 2026-06-27); option-ROM CA acceptance | Microsoft [S50](https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e); implied by Epic req. 3 | PSD (firmware db update) + PA (whether Epic counts 2023 / Option ROM CAs) | Windows UEFI CA 2023 rollout | db update via firmware/fwupd/OEM | Firmware dependent | `efi-readvar -v db` or `mokutil --db` and look for "UEFI CA 2023"; PCR 7 authority subjects |
| 8 | Measured boot: boot manager/stub measurements present and event log replayable | Epic req. 4 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD (bootloader choice) | Measured Boot (TCG log) used by health attestation | Firmware TCG2 + shim (PCR 4/7/14) + GRUB (8/9) or systemd-boot/stub (5/11/12/13) + EFI stub (9) | F: Yes (GRUB TPM patches [S46]). B: Yes (PR test [S12]). U: shim Yes; GRUB not verified | `tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements` replay = `tpm2_pcrread`; events in PCR 8/9 or 11/12; avoid SM3-only bank issues [S13][S26] |
| 9 | IOMMU enabled (firmware + kernel), default domain translated (no passthrough), non-handheld; stays translated at runtime | Epic req. 5 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD | Kernel DMA Protection (VT-d/AMD-Vi), VBS (general knowledge) | `intel_iommu=on`/AMD-Vi, `iommu.passthrough=0`, optionally `iommu.strict=1` | F: AMD Yes (lazy) if firmware on; Intel No by default (`INTEL_IOMMU_DEFAULT_ON` unset; platform opt-in ⇒ identity). B: as Fedora (checker suggests `intel_iommu=on`). U 26.04/26.10: Yes if firmware on (Intel default on, lazy) | All `/sys/kernel/iommu_groups/*/type` ∈ {DMA, DMA-FQ}; dmesg "Default domain type: Translated"; no `iommu=pt` / `iommu.passthrough=1`; re-check at runtime (root can switch unbound groups to identity [S37]) |
| 10 | Lockdown = integrity (not confidentiality), explicitly at boot, with lockdown LSM actually registered | Epic req. 6 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD | HVCI/VBS kernel integrity + code signing (general knowledge) | `lockdown=integrity` (measured), `LOCK_DOWN_KERNEL_FORCE_INTEGRITY`, `SECURITY_LOCKDOWN_LSM_EARLY` | F: auto integrity with SB (implicit) ⇒ add token. B: OGC dropped lockdown from `CONFIG_LSM` (2026-08-03) ⇒ add token (handhelds: TDP-tool conflict). U: auto with SB (implicit) ⇒ add token | `/sys/kernel/security/lockdown` shows `[integrity]`; dmesg "locked down from command line"; measured command line contains token and any `lsm=` includes lockdown [S31] |
| 11 | kexec explicitly disabled at boot | Epic req. 7 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD | No direct equivalent in Windows' supported boot paths [analysis] | `sysctl.kernel.kexec_load_disabled=1` on command line, or kernel without `KEXEC`/`KEXEC_FILE` | F/B/U: No (kexec built in, enabled) ⇒ add token (kdump lost) | `/proc/sys/kernel/kexec_load_disabled` = 1 (absent ⇒ built without kexec); measured command-line token [S30][S13] |
| 12 | BPF LSM loaded and active | Epic req. 8 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PSD | EAC Windows kernel driver callbacks (driver per Epic; specific APIs general knowledge) | `CONFIG_BPF_LSM=y` + "bpf" in `CONFIG_LSM`/`lsm=` | F: Yes. B: Yes. U 26.04/26.10: Yes (24.04 GA 6.8: No) | `cat /sys/kernel/security/lsm` contains `bpf`; test attach of an LSM program [S13][S39] |
| 13 | OS lets the player install and run Epic's root systemd service + eBPF programs during play (MAC policy, immutable /usr, polkit) | Epic runtime description [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2); concerns [S9](https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992?page=2) | PSD (OS integration) | EAC service + driver installed by game setup (general knowledge) | systemd unit, BPF LSM via libbpf, SELinux/AppArmor policy | Unknown for all (no client shipped) | Once available: service starts/stops with game; `bpftool prog`/`link` list LSM programs; SELinux AVC log |
| 14 | Game developer opts the title into v2 (v1 remains available); Epic validates v2 on Fortnite first | Epic [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) | PA | Windows EAC is the default target | Developer portal client-module settings | n/a | Per-title announcements; EAC behaviour at launch |
| 15 | Server-side enforcement of system requirements by remote attestation (EOS "advanced services" / enterprise agreement) | EOS docs [S4](https://dev.epicgames.com/docs/epic-online-services/whats-new), [S5](https://dev.epicgames.com/docs/epic-online-services/release-notes), [S3](https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces) | PA | Same service verifies SB/TPM/HVCI on Windows | Linux v2 attestation (format unpublished) | n/a | `EOS_AntiCheatClient_GetSystemRequirementStatus` (UI-only); real result = whether server admits session |
| 16 | Handheld/Steam Deck support: firmware Secure Boot keys and Epic/Valve agreement; IOMMU exempt for handhelds | Epic FAQ/req. 5 [S1](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2); Bazzite [S11](https://universal-blue.discourse.group/t/bazzite-45-is-here/12702) | TI (Deck firmware) + PA (Valve/Epic) | n/a | Vendor firmware with SB keys; handheld detection (chassis type?) | Deck: unsupported; must not enable SB (Bazzite) | DMI `chassis_type`/`sys_vendor` (what Epic uses is unknown) |

---

## Engineering implications for TGOS

**E1. Pick a signing strategy early. It decides everything else.**
- **(A) Derived-image path (lowest friction).**
  - Ship an upstream distro's signed shim, bootloader and kernel *unchanged*, e.g. Fedora's (as Silverblue does) or Universal Blue's (as Bazzite does).
  - Epic's list explicitly covers "derived distros" for Canonical and Fedora [S1]. NixOS contributors propose exactly this (Universal Blue kernel + Fedora shim) [S25].
  - Cost: no TGOS kernel patches or config changes in the competitive boot. Any extra module needs an Epic-listed signer.
- **(B) Own-key path.**
  - Option 1: a TGOS CA enrolled in db, as CachyOS does. Users need Setup Mode or sbctl.
  - Option 2: a Microsoft-signed TGOS shim via `rhboot/shim-review`. Since June 2026 that is signed under Microsoft UEFI CA 2023 (S50 for the rollover; [analysis] for the signing consequence).
  - In both cases, request Epic listing.
  - Expect Epic to scrutinise signing infrastructure. Antheas and CachyOS both point to hardware-backed keys (HSM/PKCS#11), SBAT and a revocation plan [S9][S17].
- **(C) Hybrid.** Daily-driver boot with TGOS's own kernel and keys. Competitive boot with (A) or (B). Epic explicitly endorses separate boot entries [S1].

**E2. Competitive boot entry: make every requirement both measured and enforced.**
- **Command line.** Embed it in a signed UKI so it sits in PCR 11 and is covered by the signature:
  - `lockdown=integrity`
  - `sysctl.kernel.kexec_load_disabled=1`
  - `iommu.passthrough=0`
  - `intel_iommu=on` (Intel)
  - `module.sig_enforce=1`
  - an `lsm=` list that includes both `lockdown` and `bpf`
  - optionally `iommu.strict=1` and `efi=disable_early_pci_dma` [S29]
  - CachyOS uses the same token set [S15][S17].
- **No addon override.** Do not allow UKI `.cmdline` addons in the competitive entry. They are validated against db/MOK and appended to the command line [S43].
- **Kernel config:**
  - `SECURITY_LOCKDOWN_LSM_EARLY=y` and `LOCK_DOWN_KERNEL_FORCE_INTEGRITY=y`.
  - `MODULE_SIG_FORCE=y`.
  - `INTEGRITY_MACHINE_KEYRING` off, so MOKs cannot sign modules. Consider `SECONDARY_TRUSTED_KEYRING_SIGNED_BY_BUILTIN`.
  - `HIBERNATION` off and `ACPI_TABLE_UPGRADE` off.
  - `INTEL_IOMMU_DEFAULT_ON=y`, `IOMMU_DEFAULT_PASSTHROUGH` off, no `PCI_ACS_OVERRIDE`.
  - `BPF_LSM=y` with bpf in `CONFIG_LSM`.
  - Optionally build without kexec.
  - SBAT section.
  - All of these mirror CachyOS's EAC build [S17].
- **Initramfs.** Embed it in the signed UKI. CachyOS notes a separately loaded initramfs is unsigned [S17].
- **Bootloader.** systemd-boot + UKI (PCRs 4/11/12), or GRUB with the TPM module (8/9). Not Limine [S15].

**E3. Modules.**
- Build every out-of-tree module needed in the competitive boot inside the kernel build: nvidia-open (MIT/GPL), plus legacy branches if needed. Sign them with the ephemeral build key [S9][S17][S25].
- Do not use DKMS or akmods with local MOKs there.
- Prefer Ubuntu's model only if TGOS is Ubuntu-derived: Canonical-signed LRM modules [S49].
- Track Nova, the in-tree NVIDIA driver [S9].

**E4. MOK and db hygiene tooling.** Ship a checker and fixer, as Bazzite and EacReadyChecker do [S13][S26]:
- Flag non-well-known MOKs, never deleting one the current boot depends on.
- Guide users to put custom keys in db.
- Detect firmware that does not enforce Secure Boot (no PCR 7 authority events).
- Check that the db has Microsoft UEFI CA 2023.
- Warn about TPM-sealed BitLocker/LUKS before changing keys [S15].

**E5. Robust readiness checks.** Check effective state, not just kernel arguments:
- IOMMU group `type`.
- The lockdown source in dmesg.
- The `lsm` list.
- `kexec_load_disabled`.
- Event-log replay and PCR 7/14 parsing.
- Bazzite's IOMMU check can pass the Intel platform-opt-in identity case wrongly [S13][S37].
- Treat these as advisory. CachyOS: whether a game starts "is still up to Easy Anti-Cheat" [S15].

**E6. Runtime hardening TGOS can add without touching EAC.**
- In the competitive boot, block runtime IOMMU default-domain changes to `identity`, by a small LSM/BPF policy or a kernel patch, unless EAC does it. There is no lockdown gate today [S37].
- Never use lockdown confidentiality, which breaks kernel-reading BPF helpers [S33].
- Keep `kernel.unprivileged_bpf_disabled` as hardening. It does not affect a root service.

**E7. Measurement hygiene.**
- Keep a SHA-256 bank and avoid SM3-only firmware settings [S13].
- Until Epic confirms its verifier consumes systemd's `tpm2-measure.log`, do not enable systemd services that extend firmware PCRs 0-7/9/12-14 in the competitive boot, such as `systemd-pcrosseparator` [S44][S41].

**E8. EAC service integration [analysis, pending Epic docs].**
- Provide an install location and policy for a third-party root service on an immutable image: `/etc/systemd/system`, plus `/opt` or `/var/lib`.
- Ship an SELinux/AppArmor module that allows its BPF LSM loading and TPM access (`/dev/tpmrm0`, event-log read).
- Provide a polkit prompt.
- Do not block BPF LSM attach by other LSM policy (IPE, Landlock) [S9].

**E9. Hardware support matrix.**
- Handhelds: lockdown conflicts with TDP tools (ryzenadj) [S14][S11]. The IOMMU exemption definition is unknown [S1].
- Steam Deck / Steam Machine: do not enable Secure Boot [S11][S15].
- NVIDIA pre-Turing: limited to the 580xx legacy branch [S15].

**E10. Engage Epic now.** Send `linux-gaming@epicgames.com` the questions listed below. Ask for test access before the Fortnite pilot.

---

## Risks and unknowns

1. **Requirements are provisional and undocumented.** Epic expects to iterate [S1]. No developer specification, evidence format or list repository exists yet. The community checkers (Bazzite, EacReadyChecker, CachyOS eac-status) disagree on details, e.g. whether confidentiality mode passes [S13][S26][S15].
2. **What Epic actually checks is unverified.** That it checks command-line tokens comes from CachyOS [S17]. Implicit lockdown via distro Secure Boot patches, or build-time-only settings, might pass or fail.
3. **List governance.** Criteria, turnaround, revocation and publication date are unknown. Universal Blue says it was accepted [S11]. CachyOS claims trust but is not on the public list [S16][S21]. A new distro like TGOS has no documented path beyond email.
4. **Attestation strength.** Discrete-TPM reset and external TPM substitution are argued feasible at low cost [S23]. Epic's EK root policy and its countermeasures (TPM bans, fTPM-only rules) are unknown. Firmware-TPM-specific attacks were not researched here.
5. **Signed-but-vulnerable components [analysis].** Any well-known-signed kernel or module with an exploitable bug is a Linux analogue of Windows "bring your own vulnerable driver". How Epic will deny-list kernels (SBAT/dbx, version lists) is unknown [S9].
6. **IOMMU residual risks [analysis].** Lazy invalidation windows [S29]. Runtime identity switching [S37]. Pre-boot DMA [S36][S29]. PCIe ATS on trusted internal devices (not researched here). The handheld exemption combined with USB4/OCuLink.
7. **Microsoft CA rollover.** 2011 CAs expired June 2026. The Option ROM CA is now separate [S50], and Epic's list wording is ambiguous.
8. **Firmware variance.** Non-enforcing Secure Boot defaults (MSI), ASUS/Gigabyte key-enrolment quirks [S15], SM3 banks [S13], and the Steam Deck / Steam Machine lacking Secure Boot keys [S11].
9. **User-facing costs.** No hibernation, kdump, DKMS/akmods modules or VFIO passthrough in the competitive boot [S20][S15][S11]. Handheld TDP tools are blocked by lockdown [S14].
10. **NVIDIA on Fedora-family systems.** Locally signed akmods fail. RPM Fusion declined to ship signed builds [S9]. TGOS must build NVIDIA modules in-house or rely on listed downstream keys.
11. **systemd measurement interplay.** Userspace PCR extensions logged outside the firmware log could break naive verifiers [S41][S44].
12. **Commercial gating.** Server-side requirement enforcement is a paid EOS tier [S4][S5]. How it relates to Linux v2 enforcement per title is unknown.
13. **Timeline.** No pilot date [S21]. The Spaleta panel date was not found. Debian, Canonical, openSUSE and Valve statements were not found (search budget exhausted).
14. **Privacy and legal.** What evidence leaves the machine (EK certificate = unique hardware identifier, full event logs) and how long it is kept is undocumented. Not researched further here.

### Open questions TGOS should put to Epic (linux-gaming@epicgames.com)

1. **Listing a new distribution key:**
   - Eligibility criteria: shim-review/Microsoft signing required? HSM? SBAT? Kernel security-update SLA? Required kernel config?
   - Accepted forms: db CA (CachyOS model) vs shim vendor cert vs MOK.
   - Submission format: X.509 DER/PEM or SHA-256 fingerprint.
   - Turnaround, revocation process, and where and when the open-source list will be published.
2. **Derived images.** Does an image that ships an upstream-signed shim, bootloader and kernel unchanged (e.g. Fedora-signed) qualify with no listing of its own? Is any OS-identity check made (os-release, image signatures), or only key checks?
3. **Is CachyOS's "CachyOS EAC CA" on the list?** If so, is the public page out of date?
4. **Module signers:**
   - Does Epic inspect the kernel's built-in or secondary keyrings, or only MOKs?
   - Are per-build ephemeral keys and kmodigest-style embedded certificates acceptable?
   - Which signers are acceptable for NVIDIA modules (distro build key, Canonical LRM, NVIDIA's own key)?
   - Will in-kernel builds of nvidia-open qualify?
5. **Exact evidence:**
   - Must lockdown and kexec be command-line tokens (exact strings), or do `CONFIG_LOCK_DOWN_KERNEL_FORCE_INTEGRITY`, distro Secure Boot auto-lockdown or a kexec-less kernel pass?
   - Is `lockdown=confidentiality` acceptable?
   - Must `lsm=` contain lockdown and bpf?
   - Is `iommu.strict=1` required or planned?
6. **Attestation:**
   - Which PCRs and hash banks are quoted?
   - Which EK root CAs are accepted (discrete TPMs, AMD fTPM, Intel PTT, Pluton)?
   - How is the AK provisioned? Nonce and freshness?
   - Which event logs are consumed (firmware log only? IMA? systemd `tpm2-measure.log`)?
   - Are systemd-pcrphase / pcrosseparator extensions tolerated?
7. **Boot paths.** Which boot managers and stubs are accepted (shim+GRUB, systemd-boot, UKI direct from firmware)? Are UKI addons or Type #1 command lines acceptable? Expectations for initrd measurement or signing?
8. **Microsoft certificates.** Are Microsoft UEFI CA 2023 and Microsoft Option ROM UEFI CA 2023 authorities in PCR 7 accepted?
9. **IOMMU and handhelds:**
   - How is "handheld" determined?
   - How are handhelds with USB4/Thunderbolt/OCuLink treated?
   - Is DMA-FQ (lazy) acceptable?
   - Does the agent monitor runtime IOMMU group changes?
   - Is firmware pre-boot DMA protection required?
10. **VMs.** Is any virtualised configuration supported (vTPM, GPU passthrough)? What exactly happens on bare metal with KVM loaded but unused?
11. **Handheld roadmap.** Steam Deck and Steam Machine plans, and how to reconcile lockdown with TDP tools.
12. **Service integration:**
    - Package format, install path and self-update mechanism (signed by whom).
    - Required SELinux/AppArmor permissions.
    - Support for image-based/immutable systems and non-systemd distributions.
    - Proton/GE-Proton and Steam integration for Windows builds.
13. **Commercial and licensing.** Is server-side attestation for Linux v2 available to all EAC titles or only under the paid advanced-services tier? Will titles be able to require v2 independently of Fortnite's pilot?
14. **Privacy.** What data is uploaded (EK certificate, event logs, command line), how long it is retained, and what TPM-level ban policy applies.
15. **Testing.** Can TGOS get pre-release builds or a test title and a conformance test suite? Is there a contact for ongoing changes to requirements?

---

## Sources

All accessed 2026-12-01.

- **[S1]** https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 - Epic, "Awesome Gaming on Linux Without Cheating" (2026-10-14; dateModified 2026-10-21). EAC Linux v2 requirements, key list and FAQ. [primary]
- **[S2]** https://onlineservices.epicgames.com/news/epic-online-services-launches-anti-cheat-support-for-linux-mac-and-steam-deck - Epic, 2021-09-23 announcement of Linux/Mac EAC and Wine/Proton activation. [primary]
- **[S3]** https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces - EOS Anti-Cheat Interfaces: Linux/Wine/Proton client module, SDK 1.14+, Windows SB/TPM/HVCI requirements, paid server-side verification. [primary]
- **[S4]** https://dev.epicgames.com/docs/epic-online-services/whats-new - EOS What's New: 1.19.2.1 system-requirement status API (remote attestation as paid service); 1.20.0.3 enterprise requirement enforcement. [primary]
- **[S5]** https://dev.epicgames.com/docs/epic-online-services/release-notes - EOS SDK release notes through 1.20.1.2 (2026-12-01). [primary]
- **[S6]** https://partner.steamgames.com/doc/steamhardware/proton?l=english - Valve Steamworks Proton docs: EAC/BattlEye enablement, user-space anti-cheat recommendation. [primary]
- **[S7]** https://www.gamingonlinux.com/2022/01/easy-anti-cheat-gets-much-simpler-for-proton-and-steam-deck/ - GamingOnLinux, 2022-01-22, Valve's simplified EAC Proton enablement. [secondary]
- **[S8]** https://www.gamingonlinux.com/2026/10/epic-games-launcher-preview-arrives-native-linux-support-fortnite-for-linux-is-coming-and-upgraded-easy-anti-cheat/ - GamingOnLinux, 2026-10-14, launcher preview, "critical mass" quote, GE-Proton runtime observation. [secondary]
- **[S9]** https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992 (and `?page=2`) - Fedora Discussion with Jef Spaleta, RPM Fusion maintainer, Antheas Kapenekakis. [primary for Spaleta's statements; community otherwise]
- **[S10]** https://discussion.fedoraproject.org/t/easy-anti-cheat-v2-x-nvidia-the-first-anti-cheat-module-is-released-but-has-some-requirement-so-hard-for-fedora-user-with-nvidia/205055 - Fedora Discussion on NVIDIA module signing for EAC v2. [community]
- **[S11]** https://universal-blue.discourse.group/t/bazzite-45-is-here/12702 - Bazzite 45 release post (2026-11-03): accepted well-known key, checker, handheld lockdown and Steam Deck warnings. [primary]
- **[S12]** https://github.com/ublue-os/bazzite/pull/6065 - Bazzite PR adding `ujust check-anticheat` (merged 2026-10-16), with test output. [primary]
- **[S13]** https://raw.githubusercontent.com/ublue-os/bazzite/unstable/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just - Bazzite readiness-check script source. [primary for Bazzite]
- **[S14]** https://github.com/OpenGamingCollective/kernel-packages/commit/af20a87079754e20d54cee5866365b9ea89a6c6d - OGC kernel commit removing lockdown from `CONFIG_LSM` (2026-08-03); config deltas in https://github.com/OpenGamingCollective/kernel-packages. [primary]
- **[S15]** https://wiki.cachyos.org/configuration/easy_anti_cheat/ - CachyOS wiki "Easy Anti-Cheat (Linux v2)" (updated 2026-11-26): setup, command line, firmware pitfalls. [primary for CachyOS]
- **[S16]** https://cachyos.org/blog/2611-november-release/ - CachyOS November 2026 release notes. [primary for CachyOS]
- **[S17]** https://github.com/CachyOS/linux-cachyos/blob/master/linux-cachyos-eac/PKGBUILD - CachyOS EAC kernel PKGBUILD: config hardening, "EAC checks the measured command line" comment. [primary for CachyOS]
- **[S18]** https://www.gamingonlinux.com/2026/11/cachyos-november-2026-release-brings-support-for-easy-anti-cheat-linux-v2/ - GamingOnLinux on the CachyOS release. [secondary]
- **[S19]** https://www.gamingonlinux.com/2026/10/cachyos-linux-working-on-a-dedicated-kernel-for-supporting-easy-anti-cheat-v2/ - GamingOnLinux, 2026-10-29, CachyOS draft kernel and signing hardware. [secondary]
- **[S20]** https://www.techpowerup.com/354244/cachyos-announces-eac-linux-v2-compatible-kernel-with-lockdown - TechPowerUp, 2026-10-28: broken features (PCI passthrough, hibernation, kdump). [secondary]
- **[S21]** https://www.terapep.com/blog/cachyos-eac-kernel-fortnite-linux-setup-guide-2026/ - Terapep, 2026-11-25: CachyOS not on public list, no Fortnite client, quotes The Verge/Sweeney. [secondary]
- **[S22]** https://mixed-news.com/en/epic-eac-linux-v2-steam-deck-unsupported-valve-talks-fortnite-pilot/ - MIXED News, 2026-10-15: summary, Steam Deck. [secondary]
- **[S23]** https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/ - Matthew Garrett, 2026-10-15: attestation bypass analysis. [secondary, expert]
- **[S24]** https://lobste.rs/s/1iin5o/epic_s_eac2_v2_seems_fairly_easily - Lobsters discussion of S23. [community]
- **[S25]** https://discourse.nixos.org/t/eac-linux-v2-requirements-vs-boot-security-work-in-549372/80560 - NixOS Discourse: boot-security lead's analysis, module-key and kexec remarks, mailto observation. [community/project]
- **[S26]** https://github.com/Mahir007/EacReadyChecker (README); https://github.com/Mahir007/EacReadyChecker/blob/main/docs/well-known-keys.md; https://raw.githubusercontent.com/Mahir007/EacReadyChecker/main/src/data/well-known-keys.json - Third-party readiness checker and certificate fingerprints. [community]
- **[S27]** https://discuss.cachyos.org/t/new-eac-v2-announcement-brings-better-eac-to-linux-curious-questions/37034 - CachyOS forum reaction thread. [community]
- **[S28]** https://www.omgubuntu.co.uk/2026/10/epic-confirm-fortnite-linux - OMG! Ubuntu on launcher, EAC v2 and Ubuntu. [secondary]
- **[S29]** https://github.com/torvalds/linux/blob/master/Documentation/admin-guide/kernel-parameters.txt - Kernel parameters: `lockdown=`, `lsm=`, `iommu*`, `intel_iommu`, `amd_iommu`, `sysctl.*`, `module.sig_enforce`, `efi=`. Mainline 7.4-rc5. [primary]
- **[S30]** https://github.com/torvalds/linux/blob/master/Documentation/admin-guide/sysctl/kernel.rst - `kexec_load_disabled`, `kexec_load_limit_*`. [primary]
- **[S31]** https://github.com/torvalds/linux/blob/master/security/lockdown/lockdown.c and https://github.com/torvalds/linux/blob/master/security/lockdown/Kconfig - Lockdown LSM implementation and Kconfig. [primary]
- **[S32]** https://github.com/torvalds/linux/blob/master/include/linux/security.h - `enum lockdown_reason` (integrity vs confidentiality items). [primary]
- **[S33]** https://github.com/torvalds/linux/blob/master/kernel/bpf/helpers.c and https://github.com/torvalds/linux/blob/master/kernel/trace/bpf_trace.c - Lockdown gating of `bpf_probe_read_kernel` and `bpf_probe_write_user`. [primary]
- **[S34]** https://github.com/torvalds/linux/blob/master/kernel/kexec_file.c; https://github.com/torvalds/linux/blob/master/kernel/kexec.c; https://github.com/torvalds/linux/blob/master/kernel/kexec_core.c - kexec signature verification (secondary, then platform keyring), lockdown check, `kexec_load_disabled`. [primary]
- **[S35]** https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/load_uefi.c; https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/keyring_handler.c; https://github.com/torvalds/linux/blob/master/security/integrity/Kconfig - db/MOK certificate keyring placement, machine keyring. [primary]
- **[S36]** https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/efi-stub-helper.c - EFI stub measures initrd and LoadOptions into PCR 9. [primary]
- **[S37]** https://github.com/torvalds/linux/blob/master/drivers/iommu/intel/iommu.c and https://github.com/torvalds/linux/blob/master/drivers/iommu/iommu.c - Platform opt-in identity mapping, default domain logging, group type sysfs. [primary]
- **[S38]** https://github.com/torvalds/linux/blob/master/security/lsm_init.c - Early LSM initialisation (always enabled). [primary]
- **[S39]** https://github.com/torvalds/linux/blob/master/Documentation/bpf/prog_lsm.rst and https://github.com/torvalds/linux/blob/master/Documentation/admin-guide/module-signing.rst - BPF LSM programs; module signing and autogenerated build key. [primary]
- **[S40]** https://github.com/torvalds/linux/blob/master/mm/process_vm_access.c; https://github.com/torvalds/linux/blob/master/kernel/ptrace.c; https://github.com/torvalds/linux/blob/master/fs/proc/base.c - Memory-access paths through ptrace access checks. [primary]
- **[S41]** https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/ - UAPI.7 Linux TPM PCR Registry. [primary/specification]
- **[S42]** https://www.freedesktop.org/software/systemd/man/latest/systemd-boot.html - systemd-boot (v262): PCR 12 command-line measurement. [primary]
- **[S43]** https://www.freedesktop.org/software/systemd/man/latest/systemd-stub.html - systemd-stub (v262): PCR 11/12/13, addons, Secure Boot and command line. [primary]
- **[S44]** https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrosseparator.service.html - systemd-pcrphase/pcrosseparator and other PCR services. [primary]
- **[S45]** https://github.com/rhboot/grub2/blob/fedora-44/docs/grub.texi (section "Measured Boot"). Canonical HTML is https://www.gnu.org/software/grub/manual/grub/html_node/Measured-Boot.html, which was unreachable at access time. GRUB PCR 8/9 measurements. [primary]
- **[S46]** https://github.com/rhboot/shim/blob/main/README.tpm - shim measurements into PCR 4/7/8/9/14. [primary]
- **[S47]** https://gitlab.com/cki-project/kernel-ark/-/tree/fedora-7.2/redhat/configs - Fedora kernel config fragments: `CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT`, `CONFIG_LSM`, IOMMU, kexec, machine keyring. [primary]
- **[S48]** https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/plain/debian.master/config/annotations?h=master-next and https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/stonking/plain/debian.master/config/annotations?h=master - Ubuntu 26.04 (kernel 7.0) and 26.10 (kernel 7.3) kernel config annotations; noble (6.8) via the repository default branch. [primary]
- **[S49]** https://bugs.launchpad.net/bugs/1898716 and https://bugs.launchpad.net/bugs/1918134 - Canonical built-in kmod signing keys; NVIDIA LRM signing via Ubuntu Modules signing key. [primary]
- **[S50]** https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e - Microsoft: 2011 Secure Boot CA expirations (UEFI CA 2011: 2026-06-27) and 2023 replacements incl. separate Option ROM CA. [primary]
- **[S51]** https://pcgamer.com/games/battle-royale/apex-legends-ditches-steam-deck-support-ea-says-linux-is-a-path-for-a-variety-of-impactful-exploits-and-cheats - EA blocking Apex Legends on Linux (2024). [secondary; known via search-result summary, page not fetched]
