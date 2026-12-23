# R3: Windows 11 platform security as used by anti-cheat, and Microsoft Azure Attestation (MAA)

- Researcher: R3
- Date: 2026-12-01. Every URL below was accessed on 2026-12-01 unless stated otherwise.
- Scope: the Windows platform-integrity features that modern anti-cheat (Vanguard, RICOCHET, EA Javelin, BattlEye, EAC) uses, how Microsoft Azure Attestation (MAA) turns them into verifiable claims, the closest Linux equivalents, and what Linux lacks. Wine/Proton handling of these APIs is out of scope (R7 covers it).
- Labels used below:
  - [P] primary source (vendor docs or announcements, kernel source or docs, maintainers' posts, mailing-list patches).
  - [S] secondary source (news, blogs, community trackers, mirrors).
  - "Inference" marks my own reasoning from sources.
  - "Unverified" marks claims I could not confirm against a fetched source.
- Method note: the shared web-search budget ran out part-way through. Later items were checked by fetching known primary URLs directly, not by searching. Section "Risks and unknowns" lists what was left unchecked.

---

## Summary

1. **Windows anti-cheats now require platform security features before a player can join.**
   - **Riot Vanguard** may require TPM 2.0, Secure Boot, Memory Integrity (HVCI/VBS) and IOMMU.
     - Since December 2025 it has also forced BIOS updates for a pre-boot DMA/IOMMU firmware flaw (VU#382314; CVE-2025-11901, -14302, -14303, -14304).
   - **Activision (RICOCHET)** requires TPM 2.0 and Secure Boot:
     - Modern Warfare 4 and Warzone: no online play at all without them.
     - Black Ops 7: restricted modes and separate matchmaking pools without them.
     - Activision's "Secure Attestation Wizard" (v1.3.0, updated 2026-10-21) enrolls a TPM AIK and checks the TCG event log. It also flags specific AMD and Intel firmware-TPM versions.
   - **EA Javelin** requires Secure Boot for Battlefield 6. EA lists TPM 2.0, HVCI and VBS as system requirements it may enforce later.
   - **BattlEye** on Windows refuses to run with:
     - test-signing mode on;
     - kernel debugging enabled;
     - a modified Windows kernel.
     It also blocks known-vulnerable drivers.
   - **Microsoft/Xbox** publicly endorsed this model in November 2025 (TPM 2.0, Secure Boot, VBS, remote attestation). It said more titles will require these features.
2. **The Windows stack has three layers that anti-cheat uses.**
   - (a) **Boot integrity.** UEFI Secure Boot, then Windows Boot Manager, then Trusted Boot/ELAM. Measured Boot records into the TPM, including Windows-specific "SIPA" events in PCRs 12–14 and DRTM events in PCRs 17–22.
   - (b) **Kernel integrity.**
     - Microsoft-only (WHCP) kernel code signing.
     - The vulnerable-driver blocklist.
     - Removal of trust for cross-signed drivers (from April 2026).
     - VBS/HVCI, which moves code-integrity decisions into a hypervisor-isolated VTL1.
   - (c) **Runtime protection** used by anti-cheat kernel drivers:
     - `ObRegisterCallbacks` handle stripping;
     - process, thread and image-load notify callbacks;
     - Protected Process Light (only for ELAM/antimalware vendors);
     - the ETW Threat-Intelligence provider (only consumable by PPL antimalware).
3. **Linux has credible equivalents for layer (a) and most of layer (b).**
   - Boot: shim-based Secure Boot, signed kernel and modules with kernel keyrings, and TPM measured boot (firmware log, shim, GRUB/systemd-stub, IMA).
   - Kernel: the lockdown LSM and IOMMU DMA translation.
   - Runtime: BPF LSM for runtime policy, plus upstream SELinux, Yama, Landlock and IPE.
   - Fedora's current kernel configuration (kernel-ark) already builds in lockdown, auto-enables it under Secure Boot, and lists `bpf` in `CONFIG_LSM`.
4. **The largest structural gap: no hypervisor-enforced kernel integrity on bare-metal Linux.**
   - Mainline (v7.4-rc5) has no HVCI/VBS equivalent.
   - Heki stalled at RFC v3 (2024).
   - Two Microsoft 2026 RFCs exist, both guest-only:
     - LVBS for Hyper-V guests (Sep 2026);
     - VBS/VSM on KVM "VM planes" (Aug 2026).
   - Secure Launch (DRTM), via TrenchBoot v16 (May 2026, Intel TXT only), is not merged.
   - Windows is widening the gap: from October 2026, quality updates turn on memory integrity (and VBS) by default on eligible existing Windows 11 devices.
5. **The second gap is revocation.**
   - Windows routinely revokes:
     - vulnerable drivers (blocklist on by default since Windows 11 22H2);
     - cross-signed drivers (April 2026 policy);
     - boot managers (DBX/SVN).
   - On Linux, shim's own SBAT design document states two things:
     - kernels without SBAT metadata can only be revoked by revoking their signing key;
     - revoking a kernel for a lockdown bypass is not a shim-signing requirement.
   - Consequence: "signed by a well-known key" also admits old, vulnerable distro kernels, unless the verifier blocklists kernel measurements.
6. **What MAA consumes.** The evidence is:
   - TCG logs plus a TPM2 quote signed by an AIK, with the AIK certificate;
   - optionally IMA logs;
   - optionally a VBS enclave report.

   A claim-rule policy language (version 1.2 adds JmesPath functions) derives claims from this evidence.
7. **MAA's claims are mostly Windows-specific.**
   - Built-in TPM claims: `aikValidated`, `aikPubHash`, `tpmVersion`, `secureBootEnabled`, `iommuEnabled`, `bootDebuggingDisabled`, `notSafeMode`, `notWinPE`, `vbsEnabled`, `vbsReportPresent`.
   - Claims such as `codeIntegrityEnabled`, `testSigningDisabled`, `osKernelDebuggingDisabled`, `hvciEnabled`, `bootMgrSvn` and `osRevListInfo` are derived by policy from Windows boot events.
   - Linux has no equivalent events. For Linux, Microsoft documents IMA-based policies (kernel version, built-in trusted keys, Secure Boot variables).
8. **MAA's trust model.**
   - It rests on four things:
     - an AIK bound to a validated EK (on Windows, TPM attestation uses Microsoft's service at `*.microsoftaik.azure.net`; that this issues the AIK certificate is inferred from the name);
     - replaying the log against the quoted PCRs;
     - the customer's own (optionally signed) policy;
     - MAA's token-signing keys.
   - MAA's critical operations run in AMD SEV-SNP confidential containers and are recorded in Microsoft Signing Transparency.
   - What MAA certifies: what was measured at boot, as interpreted by the policy.
   - What it does not certify:
     - runtime integrity (except via IMA logs or VBS enclave reports);
     - that firmware measured honestly (Riot's 2025 finding shows firmware can claim IOMMU protection it does not provide);
     - the absence of DMA hardware.
9. **Device Health Attestation (DHA) is being folded into MAA.** The Windows 11 HealthAttestation CSP gained MAA nodes. Intune moves Windows Health Attestation compliance from DHA to MAA by the end of Q1 2027 [S, mirror of a Microsoft Message Center post].
10. **The Secure Boot CA rollover matters to Linux.**
    - Microsoft's 2011 KEK and third-party UEFI CAs expired in June 2026; the Windows Production PCA 2011 expired on 2026-10-19.
    - Canonical states that shims it ships after June 2026 are signed only with "Microsoft UEFI CA 2023". The 2023 certificates are delivered to existing machines via fwupd ≥2.0.0.
    - So EAC's "Microsoft UEFI CA" well-known entry must cover the 2023 CA. Unverified whether it does.
11. **What this means for TGOS.**
    - TGOS can meet all eight EAC Linux v2 requirements by configuration, and make them provable through measured boot (kernel command line measured into PCR 8 or 12).
    - It cannot, and must not try to, produce Windows-only evidence (`vbsEnabled`, `hvciEnabled`).
    - Publisher or anti-cheat vendor authorization is needed for:
      - recognising TGOS keys;
      - accepting Linux-native evidence (firmware TCG log plus IMA) instead of Windows SIPA events;
      - accepting the absence of an HVCI equivalent.

---

## Findings

### 1. How Windows anti-cheats consume platform security (2025–2026)

**Riot Vanguard** [P]
- Vanguard "may require" four features before launching a Riot game:
  - TPM 2.0;
  - Secure Boot;
  - Memory Integrity (HVCI/VBS);
  - IOMMU.
  Source: https://support.riotgames.com/en-us/riot/performance/vanguard-security-requirements
- Error VAN 9005 says this Vanguard version requires TPM 2.0 and UEFI firmware in order to use VBS. Riot's fix steps for it are TPM 2.0, Secure Boot and Memory Integrity. Source: https://support.riotgames.com/en-us/riot/client/error-van-9005 (page dated 2026-01-15).
- Riot's IOMMU guide tells players to check **"Kernel DMA Protection"** in `msinfo32`. "On" counts as IOMMU active. It also points users to the BIOS option "Control IOMMU Pre-boot Behavior". Source: https://support.riotgames.com/en-us/riot/support-tools/enabling-iommu
  - So Vanguard's practical IOMMU signal is Windows Kernel DMA Protection (inference from the support text).
- Riot's memory-integrity guide checks msinfo32's "Virtualization-based security" status. It treats "enabled but not running" as virtualization disabled in BIOS. Source: https://support.riotgames.com/riot/support-tools/enabling-memory-integrity
- **Pre-boot DMA gap (2025-12-18).** Source: https://www.riotgames.com/en/news/vanguard-security-update-motherboard
  - Riot found that some motherboard firmware **reported "Pre-Boot DMA Protection" as active while not actually initializing the IOMMU** during early boot. That leaves a window where a DMA cheat device can inject code before the OS starts.
  - Vendor advisories cited by Riot: ASUS CVE-2025-11901, Gigabyte CVE-2025-14302, MSI CVE-2025-14303, ASRock CVE-2025-14304. CERT/CC case: VU#382314 (https://kb.cert.org/vuls/id/382314).
  - "VAN:Restriction" blocks launch until the firmware is updated or features are enabled. Restrictions are applied per account or per HWID when Riot sees suspicious hardware or statistical anomalies.
  - Riot said it is investigating enforcing these requirements for all players at Ascendant rank and above.

**Activision / RICOCHET (Call of Duty)** [P]. Source: https://support.activision.com/articles/trusted-platform-module-and-secure-boot
- Black Ops 7: TPM 2.0 and Secure Boot are required. Players who don't meet them are restricted from some modes (including Ranked) and may be matched separately.
- **Modern Warfare 4 and Warzone**: without both, players are restricted from **any online mode**.
- Stated platform requirements:
  - Windows 10 22H2 or later;
  - Intel 8th gen+ with PTT, or AMD Ryzen 2000+ with fTPM, or a discrete TPM;
  - UEFI boot (not Legacy) and a GPT disk.
- The **Secure Attestation Wizard** (v1.3.0, "updated October 21, 2026") reports these failure categories:
  - "TPM 2.0 Not Enabled";
  - "Secure Boot Not Enabled";
  - GPT/UEFI not set;
  - "BIOS Firmware Update Required";
  - "**Authorization Key Failed**": the wizard triggers a UAC prompt for `enrollaik.exe` to validate TPM settings;
  - "**TCG Event Log Failed**".
- An account can receive a "Failed Attestation Status", which restricts Ranked play.
- TPM firmware versions flagged:
  - AMD "Manufacturer Version 3.*.0.*" is called incompatible (example 3.92.0.5, fix 3.92.5.5; AMD support article PA-420);
  - Intel "INTC 302.12.*.*" and "303.12.*.*" may need a firmware update.
- Inference: RICOCHET performs TPM-backed attestation (AIK enrollment plus TCG log), not just a local "Secure Boot = on" check. It also keeps a TPM-firmware deny list.

**EA Javelin (Battlefield 6)** [P]. Source: https://www.ea.com/en/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-1 (2025-11-28)
- Secure Boot is required.
- EA reports Secure Boot adoption went from 62.5% to 92.5% during the beta, and that 1.5% of players could not enable it.
- EA says TPM 2.0, HVCI and VBS "are part of the Battlefield 6 system requirements". It advises enabling them ahead of possible enforcement.

**BattlEye (Windows)** [P]. Source: https://www.battleye.com/support/faq/
- Fails to start with:
  - "Kernel Debugging enabled";
  - "Windows Test-Signing Mode not supported" (described as not supported "in any way");
  - "Windows Kernel modification detected" (cracked or patched kernel).
- Blocks software whose kernel drivers have known exploitable flaws (a vendor-side vulnerable-driver block).
- Documents a past incompatibility with Windows "Kernel-mode Hardware-enforced Stack Protection".
- The FAQ says nothing about Linux requirements.

**FACEIT.** Unverified: the support page (https://support.faceit.com/hc/en-us/articles/23117181142556) returned 403 to both curl and WebFetch. A search snippet suggested TPM 2.0, Secure Boot and "IOMMU with VBS", with "universal enforcement" planned. Treat as unverified.

**Microsoft / Xbox** [P]. "Building a Trusted Gaming Future: How Security Powers Fair Play" (2025-11-14), https://news.xbox.com/en-us/2025/11/14/building-a-trusted-gaming-future-how-security-powers-fair-play/ (read via WebFetch summary)
- Presents TPM 2.0, Secure Boot, VBS and TPM-based remote attestation as the anti-cheat foundation on Windows 11.
- Asks players to keep these enabled and their firmware updated.
- Says more titles will require these features.
- Riot cites this article as evidence of industry adoption.

**EAC Linux v2 (anchor)** [P], https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 (2026-10-14). Eight requirements:
1. signed kernel and modules (well-known keys);
2. TPM 2.0;
3. Secure Boot with well-known keys only;
4. measured-boot measurements present;
5. IOMMU on with passthrough off (non-handheld);
6. lockdown integrity enabled explicitly at boot;
7. kexec disabled explicitly at boot;
8. BPF LSM active.

It uses no kernel module: a systemd service plus eBPF.

### 2. Windows mechanisms, one by one (with Linux equivalent and gap)

#### 2.1 UEFI Secure Boot and Windows Boot Manager
- **What it is.** Firmware verifies the boot loader against `db`/`dbx`. Windows Boot Manager is Microsoft-signed, then "Trusted Boot" verifies the kernel, boot drivers and ELAM (https://learn.microsoft.com/en-us/windows/security/operating-system-security/system-security/secure-the-windows-10-boot-process) [P].
- **Requirements on certified PCs.** Certified-for-Windows x86 PCs must:
  - ship with Secure Boot on by default;
  - trust Microsoft's certificate;
  - let users trust other loaders;
  - let users disable Secure Boot. [P, same page]
- **Secured-core PCs** are configured to **distrust the Microsoft 3rd-party UEFI CA by default**. Booting Linux on them needs a firmware setting change to trust the "3rd Party CA" [P, same page].
- **Windows 11 minimum** is "UEFI, Secure Boot capable" plus TPM 2.0. Secure Boot does not have to be *enabled*, which is why games must require it separately (https://learn.microsoft.com/en-us/windows/whats-new/windows-11-requirements) [P].
- **2011 → 2023 CA rollover** (https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e) [P]:

  | Expiring certificate | Expiry date | Replacement | Role of replacement |
  |---|---|---|---|
  | Microsoft Corporation KEK CA 2011 | 2026-06-24 | Microsoft Corporation KEK 2K CA 2023 | Signs DB/DBX updates |
  | Microsoft Windows Production PCA 2011 | 2026-10-19 | Windows UEFI CA 2023 | Signs Windows Boot Manager |
  | Microsoft UEFI CA 2011 (third-party) | 2026-06-27 | Microsoft UEFI CA 2023 | Third-party boot loaders and EFI apps (shim) |
  | Microsoft UEFI CA 2011 (third-party) | 2026-06-27 | Microsoft Option ROM UEFI CA 2023 | Third-party option ROMs |

  - Devices without the 2023 certificates keep booting. They can no longer receive boot-manager, DB/DBX or revocation updates.
  - IT admins can force the full update by setting `HKLM\SYSTEM\CurrentControlSet\Control\Secureboot\AvailableUpdates = 0x5944` (https://support.microsoft.com/en-us/help/5068202) [P].
- **BlackLotus (CVE-2023-24932).** Microsoft revokes boot managers via DBX and SVN updates. The final "Enforcement Phase" will add Windows Production PCA 2011 to DBX on capable devices. Microsoft says this will not begin before January 2026 and will be announced at least six months ahead (https://support.microsoft.com/en-us/topic/kb5025885-how-to-manage-the-windows-boot-manager-revocations-for-secure-boot-changes-associated-with-cve-2023-24932-41a975df-beb2-40c1-99a3-b3ff139f832d) [P].
  - The page I fetched still says the date is "to be announced".
  - This revokes the *Windows* PCA, not the third-party CA that signs shim.
- **Linux equivalent.** shim (signed by the Microsoft UEFI CA, 2011 or 2023) loads GRUB or systemd-boot, which loads a distro-signed kernel. Machine Owner Keys (MOKs) are enrolled through shim.
  - Canonical: after June 2026, Ubuntu shim updates are signed **only** with Microsoft UEFI CA 2023. 2023 db/KEK updates go out via fwupd ≥2.0.0 from LVFS. UEFI firmware "does not check the expiry date of CAs", so 2011-signed assets keep booting unless revoked. Ubuntu 26.04 LTS media still needs the 2011 CA; future media and Q4-2026+ updates will need the 2023 CA (https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652) [P].
  - Microsoft's own Linux-on-Azure guidance: update firmware variables first, then shim. Updating shim first can cause boot failure (https://support.microsoft.com/en-us/servicing/os/secure-boot/2026/06/secure-boot-certificate-updates-for-linux-on-azure-virtual-machines) [P].
- **Gap.**
  - Not in mechanism, but in **trust-list governance**. Windows trusts one vendor's chain. EAC must maintain a list of distro CAs plus every MOK (EAC FAQ).
  - On Secured-core PCs the user must opt in to the third-party CA before any shim boots.

#### 2.2 Trusted Boot and ELAM
- **Windows.** Boot Manager → winload → kernel → boot drivers, with each stage verified. ELAM drivers, signed for anti-malware vendors, can veto boot drivers (same Microsoft page) [P].
- **Linux equivalent.**
  - GRUB/systemd-boot verify the kernel through shim's protocol.
  - The kernel verifies modules (`CONFIG_MODULE_SIG`, `module.sig_enforce`; https://docs.kernel.org/admin-guide/module-signing.html) [P].
  - Lockdown forces module signature checks ("Only validly signed modules may be loaded"; https://man7.org/linux/man-pages/man7/kernel_lockdown.7.html) [P].
- **Gap.** Linux has no ELAM-like "anti-malware veto on early drivers". Most Linux drivers are in-tree, built and signed with the kernel, so the need is smaller (also noted in the EAC anchor).

#### 2.3 Measured Boot and the TCG log
- **Windows.**
  - Firmware and Windows measure every boot component into TPM PCRs. Windows provides the APIs, but a third-party attestation client and server are needed to make use of them (Microsoft page above) [P].
  - Logs are retrieved with `Tbsi_Get_TCG_Log_Ex`, which has log types for SRTM current/boot/resume (PCRs 0–15) and DRTM current/boot/resume (PCRs 17–22) (https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log_ex) [P].
  - Windows adds its own "trust boundary" events (`EV_EVENT_TAG`) in **PCRs 12, 13, 14** and, under DRTM, **19 and 20**. Policies can query these MAA-parsed event names:
    - `EVENT_BOOTDEBUGGING`, `EVENT_OSKERNELDEBUG`, `EVENT_TESTSIGNING`, `EVENT_FLIGHTSIGNING`, `EVENT_CODEINTEGRITY`;
    - `EVENT_VBS_VSM_REQUIRED`, `EVENT_VBS_HVCI_POLICY`, `EVENT_VBS_IOMMU_REQUIRED`;
    - `EVENT_LOADEDMODULE_AGGREGATION` (boot-loaded driver paths), `EVENT_SI_POLICY` (code-integrity policies, PCR 13);
    - `EVENT_APPLICATION_SVN`, `EVENT_OS_REVOCATION_LIST`, `EVENT_SAFEMODE`, `EVENT_WINPE`, `EVENT_BITLOCKER_UNLOCK`;
    - `EVENT_DRTM_STATE_AUTH` and `EVENT_DRTM_SMM` (PCR 20).

    Sources: https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-sample-policies and https://learn.microsoft.com/en-us/windows/client-management/mdm/healthattestation-csp [P].
  - Microsoft's TCG log naming is "WBCL/SIPA". The event names above are as used in MAA policies.
- **Linux equivalent.**
  - Firmware log at `/sys/kernel/security/tpm0/binary_bios_measurements`. The EFI stub copies the log and merges the final-events table (https://raw.githubusercontent.com/torvalds/linux/master/Documentation/security/tpm/tpm_event_log.rst) [P].
  - OS PCR use follows the UAPI "Linux TPM PCR Registry" (https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/) [P]:
    - PCR 4: boot loader and kernel PE images (shim measures what it chain-loads);
    - PCR 7: Secure Boot state, keys, shim certificates and SBAT;
    - PCR 8: GRUB commands and kernel command line;
    - PCR 9: files GRUB reads, and initrds;
    - PCR 10: IMA;
    - PCR 11: UKI sections and boot phases (systemd-stub/pcrphase);
    - PCR 12: kernel command line (systemd-boot/stub);
    - PCR 13: sysexts;
    - PCR 14: shim MOK certificates and hashes.
  - IMA appends runtime measurements to PCR 10 and supports `CRITICAL_DATA` (e.g. a `kernel_info` label) and `KEY_CHECK` (e.g. `.builtin_trusted_keys`) (https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/ima_policy) [P].
- **Gap.**
  - Linux has **no standard, typed "security configuration" events** like Windows' `EVENT_TESTSIGNING`.
  - A Linux verifier must:
    - parse the **measured kernel command line** for `lockdown=`, `module.sig_enforce`, `iommu.*`, `lsm=`, `sysctl.kernel.kexec_load_disabled`;
    - identify the kernel by hash (PCR 4/9/11);
    - read keys and SBAT from PCR 7/14;
    - optionally use IMA critical data.
  - Inference: this is a likely reason EAC requires lockdown and kexec settings to be set "explicitly at boot". Fedora's automatic lockdown under Secure Boot (see §5) does not appear in the command line.

#### 2.4 TPM 2.0 requirement
- **Windows.**
  - Windows 11 requires TPM 2.0 (https://learn.microsoft.com/en-us/windows/whats-new/windows-11-requirements) [P].
  - Microsoft's TPM guidance: Windows 11 requires TPM 2.0 "by default" to make security features (System Guard, Credential Guard) easier to enable. TPMs come as discrete, integrated or firmware TPMs (https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/tpm-recommendations) [P].
- **Attestation identity on Windows.**
  - Windows' TPM attestation process needs access to `*.microsoftaik.azure.net`. Inference from the name and from MAA's `aik_cert` field: this is where Windows gets AIK certificates.
  - Firmware TPMs (Intel, AMD, Qualcomm) fetch EK certificates from the manufacturer on first use, e.g. `https://ekop.intel.com/ekcertservice`, `https://ftpm.amd.com/pki/aia`. Discrete TPMs ship with them preinstalled (https://learn.microsoft.com/en-us/autopilot/networking-requirements) [P].
- **Linux equivalent.**
  - Kernel TPM drivers (`tpm_tis`, `tpm_crb`), and since Linux 6.3 Pluton via the CRB interface (commit 4d2732882703, "tpm_crb: Add support for CRB devices based on Pluton"; https://lore.kernel.org/all/20221231091432.40365-1-mjg59@srcf.ucam.org/T/) [P].
  - Userspace: tpm2-tss and tpm2-tools.
  - TPM firmware version is visible via `tpm2_getcap properties-fixed` (https://raw.githubusercontent.com/tpm2-software/tpm2-tools/master/man/tpm2_getcap.1.md) [P].
- **Gap.**
  - None in capability.
  - Linux lacks a *Microsoft-run AIK certificate service*. Verifiers must use EK certificates directly (MakeCredential/ActivateCredential, as Keylime does) or their own CA.
  - Pluton firmware updates are delivered via Windows Update. Without Windows, Pluton runs the firmware from SPI flash (see §2.9). Inference: a vendor TPM-firmware deny list like Activision's could hit Linux-only machines unless firmware is updated via BIOS or fwupd.

#### 2.5 Virtualization-based Security (VBS)
- **Windows.**
  - The Windows hypervisor creates an isolated environment (VTL1, secure kernel) that "assumes the kernel can be compromised".
  - Requirements: 64-bit CPU with VT-x/AMD-V and SLAT; "All I/O devices capable of DMA must be behind an IOMMU or SMMU"; TPM 2.0; SMM protections (WSMT); UEFI Memory Attributes Table; Secure MOR v2; HVCI-compatible drivers; Secure Boot (https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-vbs) [P].
- **Linux equivalent.** None on bare metal in mainline (§5.2).
  - arm64 pKVM protects *guests from the host*, not the host from itself.
  - x86 pKVM is out of tree (KSPP tracker, §5.2).
- **Gap.** This is the fundamental missing primitive.

#### 2.6 HVCI / Memory integrity (and related VBS features)
- **What HVCI does.** HVCI runs kernel-mode code-integrity decisions in VBS. The hypervisor prevents kernel-mode execution of code that code integrity has not validated, and protects the kernel CFG bitmap. On supported versions it **also enforces the vulnerable-driver blocklist** (https://learn.microsoft.com/en-us/windows/security/hardware-security/enable-virtualization-based-protection-of-code-integrity, updated 2026-11-17) [P].
- **Default state.** Memory integrity is on by default on clean Windows 11 installs on hardware that qualifies:
  - Intel 8th gen+ (22H2), AMD Zen 2+;
  - 8 GB RAM, 64 GB SSD;
  - compatible drivers;
  - virtualization enabled in BIOS.

  Source: https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-hvci-enablement [P].
- **New in 2026.** "Beginning in October 2026", Windows quality updates enable memory integrity, and VBS if needed, on **eligible existing devices**. Explicit user or admin choices are kept (Microsoft, 2026-08-31/09-01: https://techcommunity.microsoft.com/blog/windows-itpro-blog/expanding-memory-integrity-protection-across-windows-devices/4551984) [P].
  - Microsoft's comments under the post add: on unmanaged devices with no policy, it can be enabled after an update, staged rollout and reboot, or during OOBE.
- **Related VBS features listed by `Win32_DeviceGuard`** (same Microsoft page):
  - Credential Guard;
  - System Guard Secure Launch;
  - SMM Firmware Measurement;
  - Kernel-mode Hardware-enforced Stack Protection (kCET);
  - Hypervisor-Enforced Paging Translation.
  - kCET requires VBS and HVCI and CET or shadow-stack hardware (https://learn.microsoft.com/en-us/windows-server/security/kernel-mode-hardware-stack-protection) [P].
- **VBS enclaves for third-party apps.** These are available on Windows 11 build 26100.2314+ and Server 2025, need VBS/HVCI enabled, and need a Trusted Signing account (https://learn.microsoft.com/en-us/windows/win32/trusted-execution/vbs-enclaves) [P].
  - Inference: an anti-cheat could run integrity logic or keys in VTL1, isolated even from a compromised Windows kernel. Linux on bare metal has nothing comparable.
- **Linux equivalent (partial).**
  - Lockdown integrity: blocks `/dev/mem`, MSR writes, unsigned modules, unsigned kexec, debugfs and more.
  - `STRICT_KERNEL_RWX`.
  - Module signing.
  - Kernel IBT and CFI options.
  - IPE/dm-verity/IMA appraisal for userspace code integrity.
  - None of these is enforced by a more-privileged layer. A kernel exploit can disable them.
- **Gap.** No hypervisor-enforced W^X or "executable only after CI check" for the host kernel. See §5.2 for proposal status.

#### 2.7 Kernel DMA Protection (and pre-boot DMA)
- **Windows.**
  - Uses the IOMMU to stop hot-pluggable PCIe peripherals (Thunderbolt, USB4, CFexpress) from doing DMA unless their drivers support DMA remapping. Incompatible devices are held until a user signs in or unlocks.
  - Needs UEFI support and VT-d/AMD-Vi enabled. Does **not** require VBS.
  - Explicitly does **not** protect during boot: that "is the responsibility of the system firmware" (https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt) [P].
  - The edition table on that page lists Pro, Enterprise, Pro Education/SE and Education. Home is not listed. Whether Home gets the protection is unverified.
  - Status is shown in Windows Security ("Memory access protection") and msinfo32.
- **OEM firmware requirements** (https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-kernel-dma-protection) [P]:
  - pre-boot DMA isolation;
  - clear Bus Master Enable bits on root ports not needed;
  - IOMMU powered on at ExitBootServices;
  - Intel: set `DMA_CTRL_PLATFORM_OPT_IN_FLAG` in the DMAR table;
  - AMD: set the "DMA remap support" bit in IVRS IVinfo;
  - whenever the IOMMU or Kernel DMA Protection is disabled or lowered, **extend an `EV_EFI_ACTION` "DMA Protection Disabled" event into PCR[7]**.
- **Riot's 2025 finding** (§1): some firmware said pre-boot protection was active when it was not.
- **Linux equivalent.**
  - Intel/AMD IOMMU drivers; `intel_iommu=on`.
  - `iommu.passthrough=0` (translate) vs `1` (bypass). The default comes from `CONFIG_IOMMU_DEFAULT_PASSTHROUGH`.
  - `iommu.strict=1` gives strict TLB invalidation (lazy mode trades isolation for speed).
  - `efi=disable_early_pci_dma` clears bus-master bits on PCI bridges while in the EFI stub. Source for all four: https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt [P].
  - Thunderbolt: Linux "automatically enables IOMMU" on systems whose firmware opts in to DMA protection. Visible as `/sys/bus/thunderbolt/devices/domainX/iommu_dma_protection` (https://docs.kernel.org/admin-guide/thunderbolt.html) [P].
  - Per-group domain type is shown in `/sys/kernel/iommu_groups/<grp>/type` (DMA, DMA-FQ, identity). **"A privileged user could request kernel to change the group type"** (https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/sysfs-kernel-iommu_groups) [P].
- **Gap.**
  - Linux's IOMMU coverage when translating is *broader* than Windows' default: all devices, not just hot-plug ports.
  - But root can weaken a group's domain at runtime (`identity`).
  - Pre-boot protection depends on firmware in both cases.
  - Linux can check the firmware's "DMA Protection Disabled" PCR 7 event in the TCG log, which is OS-independent evidence. Inference: only where firmware implements Microsoft's OEM requirement.

#### 2.8 System Guard Secure Launch (DRTM), SMM protection, FASR
- **Windows.**
  - Secure Launch (since Windows 10 1809) moves the system into a hardware-measured state via DRTM, after the untrusted early firmware has run. This reduces the firmware that VBS must trust.
  - SMM protection: firmware supplies an SMM access policy. Secure Launch evaluates it, and it is measured for attestation.
  - FASR is an alternative SRTM-based Secured-core path for devices without DRTM.
  - Requirements: TPM 2.0, VBS-capable platform, Intel vPro (Coffee Lake+), AMD Zen 2+ or Qualcomm SD850+.
  - Status is shown in msinfo32 "Virtualization-based Security Services Running".
  - Sources (both updated 2026-11-17): https://learn.microsoft.com/en-us/windows/security/hardware-security/how-hardware-based-root-of-trust-helps-protect-windows and https://learn.microsoft.com/en-us/windows/security/hardware-security/system-guard-secure-launch-and-smm-protection [P].
  - MAA can verify the DRTM state via `drtmMleValid` and `smmLevel` (sample policies) [P].
- **Linux equivalent.**
  - TrenchBoot "Secure Launch" v16 (2026-05-15; 38 patches; Intel TXT, based on v7.0; AMD SKINIT pending) [P, mailing-list mirror] https://ratatoskr.run/lkml/2026/05/9012184/t.
  - **Not in mainline v7.4-rc5**: `arch/x86/kernel/slaunch.c`, `include/linux/slaunch.h` and `Documentation/security/launch-integrity/*` from the series all return 404 on torvalds/linux master (checked 2026-12-01).
  - tboot (Intel) exists out of tree.
- **Gap.** No upstream DRTM. No anti-cheat requires DRTM today (none found).

#### 2.9 Microsoft Pluton
- **Windows.**
  - Pluton is a Microsoft-designed security processor in the SoC, available on:
    - AMD Ryzen 6000–9000 and AI series;
    - Intel Core Ultra 200V, Series 3 and Ultra Series 3;
    - Qualcomm Snapdragon 8cx Gen 3, X and X2;
    - NVIDIA RTX Spark N1X.
  - It can act as the TPM.
  - Microsoft writes the firmware and ships updates through Windows Update. At boot, Pluton loads firmware from SPI flash; Windows can then load newer firmware.
  - Source: https://learn.microsoft.com/en-us/windows/security/hardware-security/pluton/microsoft-pluton-security-processor (updated 2026-11-17) [P].
- **Linux.**
  - Pluton-as-TPM is supported via `tpm_crb` since 6.3 (§2.4).
  - Inference from the Microsoft text: without Windows, Pluton runs the SPI-flash firmware. Updates depend on BIOS updates, or on whether fwupd/LVFS carries capsules that include it (unverified).
- **Gap.** Servicing path only.

#### 2.10 App Control for Business / Smart App Control
- **Windows.**
  - App Control (formerly WDAC) is policy-based allowlisting for user and kernel code.
  - Smart App Control (Windows 11 22H2+) is built on App Control. It allows code that is signed (by a Trusted Root Program CA) or predicted safe by Microsoft's cloud service (ISG), and blocks the rest. It starts in evaluation mode.
  - Sources: https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/appcontrol and https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/overview [P].
  - SAC, S mode and HVCI each also enforce the vulnerable-driver blocklist (§2.12).
- **Linux equivalent.**
  - IPE (immutable-property policy, e.g. dm-verity/fs-verity origin; https://docs.kernel.org/admin-guide/LSM/ipe.html) [P].
  - IMA appraisal.
  - fapolicyd (Fedora/RHEL).
  - SELinux exec rules.
  - Landlock (unprivileged self-sandboxing; https://docs.kernel.org/userspace-api/landlock.html) [P].
- **Gap.** No anti-cheat found requires SAC or App Control. This is optional hardening, not a requirement.

#### 2.11 Kernel-mode code signing policy
- **Windows.**
  - Since Windows 10 1607 (with Secure Boot on), new kernel drivers must be signed through Microsoft's Dev Portal, using WHCP or attestation signing (https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later-) [P].
  - **2026 change:** Microsoft removes trust for kernel drivers signed under the deprecated cross-signed root program:
    - evaluation mode from the April 2026 update on Windows 11 24H2/25H2/26H1 and Server 2025;
    - the policy enforces after 250 hours and 3 restarts if no untrusted cross-signed driver loaded;
    - an allow list keeps a set of reputable cross-signed drivers working;
    - a new **App Control policy signed by an authority in the device's PK or KEK** can *expand* kernel trust to custom signers.

    Source: https://techcommunity.microsoft.com/blog/windows-itpro-blog/advancing-windows-driver-security-removing-trust-for-the-cross-signed-driver-pro/4504818 [P].
  - Inference: this PK/KEK-anchored model resembles EAC's advice to put custom keys in `db` rather than MOK. Both tie local key extensions to the firmware-owner hierarchy.
  - The kernel-side query is `NtQuerySystemInformation(SystemCodeIntegrityInformation)`. It exposes `CODEINTEGRITY_OPTION_ENABLED` (0x1), `TESTSIGN` (0x2), `DEBUGMODE_ENABLED` (0x80), `FLIGHTING_ENABLED` (0x200), `HVCI_KMCI_ENABLED` (0x400), `HVCI_KMCI_STRICTMODE_ENABLED` (0x1000) and others (https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation) [P].
- **Linux equivalent.**
  - Module signature verification against:
    - `.builtin_trusted_keys`;
    - the secondary keyring;
    - `.machine`: MOKs, trusted for kernel use when `CONFIG_INTEGRITY_MACHINE_KEYRING=y`. "Unlike keys in the platform keyring, keys contained in the .machine keyring will be trusted within the kernel" (https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/Kconfig) [P].
  - Enforcement comes from `CONFIG_MODULE_SIG_FORCE`, `module.sig_enforce=1`, or lockdown.
- **Gap.**
  - Windows has a single signing authority with HLK testing and malware scanning.
  - Linux has N distro authorities plus any user-enrolled MOK. EAC compensates by requiring every MOK to be well-known.
  - Out-of-tree modules (NVIDIA) must be built and signed by an organization with a well-known key (EAC #1).

#### 2.12 Vulnerable driver blocklist (and boot-component revocation)
- **Windows.** Source: https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/design/microsoft-recommended-driver-block-rules [P].
  - The blocklist is enabled by default for all devices since the Windows 11 2022 update.
  - It is also enforced when HVCI, Smart App Control or S mode is active.
  - It is updated quarterly and serviced monthly.
  - A fuller list can be applied as an App Control policy.
  - BattlEye additionally blocks vulnerable drivers itself (§1).
- **Linux equivalent.**
  - `dbx` and shim **SBAT** generation numbers for boot components; the `.blacklist` keyring.
  - shim's SBAT design document says (https://raw.githubusercontent.com/rhboot/shim/main/SBAT.md) [P]:
    - "Until a component (e.g. the Linux kernel) gains SBAT metadata it can not be revoked via SBAT", only by revoking its signing keys;
    - revoking a kernel with a lockdown compromise "is not spelled out as a requirement for shim signing".
- **Gap.**
  - No routine revocation of vulnerable signed kernels exists.
  - Inference: any old distro kernel with a known lockdown bypass still passes "signed by a well-known key". The Linux analog of the driver blocklist would have to be:
    - a verifier-side deny list of kernel or UKI hashes (feasible through measured boot), and/or
    - distro SBAT bumps on UKIs.

#### 2.13 Protected Process Light (PPL)
- **Windows.**
  - Protected services (since 8.1) only load code signed by Windows or by the vendor's certificate. Non-protected processes, including admin ones, cannot inject threads or write their memory.
  - Requires an **ELAM driver** carrying the vendor's certificate hashes, i.e. anti-malware vendors (https://learn.microsoft.com/en-us/windows/win32/services/protecting-anti-malware-services-) [P].
  - Inference: game anti-cheats generally cannot use PPL for the game itself, so they use kernel callbacks (§2.14).
- **Linux equivalent.**
  - No "protected process" class.
  - Closest pieces:
    - non-dumpable processes (`PR_SET_DUMPABLE`);
    - Yama `ptrace_scope` 1/2/3 (3 = no attach, irreversible) (https://docs.kernel.org/admin-guide/LSM/Yama.html) [P];
    - SELinux domain rules;
    - **BPF LSM** programs that deny access to a protected PID (EAC's stated approach).
- **Gap.** Linux has no signer-level code-loading policy per process. IPE/IMA can enforce file-origin rules system-wide.

#### 2.14 ObRegisterCallbacks handle stripping
- **Windows.**
  - `ObRegisterCallbacks` registers pre/post callbacks on process, thread and desktop handle operations. It fails with `STATUS_ACCESS_DENIED` unless the callbacks live in a signed kernel image (https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-obregistercallbacks) [P].
  - A pre-callback may lower `DesiredAccess`, for example removing `PROCESS_VM_READ/WRITE` (https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/ns-wdm-_ob_pre_create_handle_information) [P].
  - Anti-cheats combine this with `PsSetCreateProcessNotifyRoutineEx`, `PsSetLoadImageNotifyRoutine` and `CmRegisterCallbackEx` (Microsoft Learn DDI pages, §4).
- **Linux equivalent.**
  - Linux has no handles; access is checked per operation.
  - `process_vm_readv`/`writev` use a `PTRACE_MODE_ATTACH_REALCREDS` check (https://man7.org/linux/man-pages/man2/process_vm_readv.2.html) [P].
  - `/proc/<pid>/mem` and `ptrace` also go through ptrace access checks, which call the LSM `ptrace_access_check` hook.
  - BPF LSM programs can attach to these hooks and to others (`file_open`, `bpf`, `perf_event_open`, `file_mprotect`, ...) (https://docs.kernel.org/bpf/prog_lsm.html) [P].
- **Gap.**
  - Inference: Linux has more user-memory access paths for root to cover.
  - Lockdown integrity mode leaves some kernel-introspection paths open: kprobes, `BPF_READ_KERNEL`, perf and tracefs are restricted **only at confidentiality level** (`enum lockdown_reason`, https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h) [P].
  - `bpf_probe_write_user` is blocked at integrity level.
  - Root can also detach BPF links.
  - The anti-cheat's own BPF LSM policy must therefore also police `bpf()`, `perf_event_open` and ptrace-family access while the game runs (inference).

#### 2.15 ETW Threat-Intelligence
- **Windows.**
  - The kernel `Microsoft-Windows-Threat-Intelligence` ETW provider emits events for cross-process operations: remote alloc, protect, map, APC, set-context and read/write VM.
  - Only processes running as PPL (antimalware signer) can consume it.
  - Sources: [S] SpecterOps, https://specterops.io/blog/2023/03/15/uncovering-windows-events/; [S] Elastic, https://www.elastic.co/security-labs/blog/kernel-etw-best-etw. Elastic also notes that public documentation of kernel telemetry is sparse.
  - Microsoft has no public reference page for this provider. Its event list is unverified against a primary source.
- **Linux equivalent.**
  - eBPF LSM and tracing (kprobes, tracepoints, fentry) on `ptrace`, `process_vm_*`, `mmap`/`mprotect`, `bpf`.
  - Audit subsystem.
  - EAC Linux v2 uses its own eBPF logic for monitoring (anchor).
- **Gap.** Linux restricts consumers by privilege (`CAP_BPF`, `CAP_PERFMON`), not by signer. Any root process can observe, or interfere with, the same telemetry.

#### 2.16 System Guard runtime attestation and VBS-based runtime evidence
- **Windows (2018 design).**
  - An "assertion engine" runs in a VBS enclave (VTL1). It produces signed runtime "assertions" bound to a session certificate chained to Microsoft. Trust starts from the TPM-measured launch of the hypervisor and secure kernel.
  - Microsoft explicitly listed **anti-cheat** among intended consumers, but said the client API was "not yet public".
  - Source [P, read via WebFetch summary]: https://www.microsoft.com/en-us/security/blog/2018/04/19/introducing-windows-defender-system-guard-runtime-attestation/
  - The 2026 System Guard overview no longer describes runtime attestation. It says attestation is separate from enabling Secure Launch, and a management or security service must evaluate the evidence (https://learn.microsoft.com/en-us/windows/security/hardware-security/how-hardware-based-root-of-trust-helps-protect-windows) [P].
  - Today's practical successors are MAA's VBS-enclave attestation (`vsm_report` in the protocol) and third-party VBS enclaves (§2.6).
- **Linux equivalent.**
  - IMA runtime measurement log (PCR 10) checked by a remote verifier, e.g. Keylime: "remote boot attestation and runtime integrity measurement" (https://keylime.dev/) [P].
  - There is no isolated measuring agent on bare metal; IMA runs inside the kernel it measures.
- **Gap.** No equivalent of an enclave-resident attestation agent.

#### 2.17 Device Health Attestation (DHA)
- **Windows 10 DHA.**
  - The HealthAttestation CSP sends boot data to DHA-Service ("DHA-Cloud" or an on-prem Server 2016+ role) and receives an encrypted report used by MDM.
  - Windows 11 adds **MAA-based CSP nodes**. `TriggerAttestation` takes `rpID`, `serviceEndpoint` (an MAA URL), `nonce` and `aadToken`. The device collects boot logs, TPM audit trails and the TPM certificate, and sends them to the configured MAA instance.
  - Source (updated 2026-10-14): https://learn.microsoft.com/en-us/windows/client-management/mdm/healthattestation-csp [P].
- **Intune.** Message Center MC1473156 says Intune migrates Windows Health Attestation compliance (BitLocker, Secure Boot, Code Integrity) from DHA to MAA, expected at the end of Q1 2027 ([S] archive mirror: https://mc.merill.net/message/MC1473156).
- **Linux equivalent.** Keylime or a custom verifier. MAA itself also accepts Linux IMA logs (§3).

### 3. Microsoft Azure Attestation (MAA)

#### 3.1 What it is
- MAA verifies evidence from TPMs, SGX and VBS enclaves, Trusted Launch VMs and SEV-SNP confidential VMs and containers.
- It turns the evidence into claims, checks them against a policy, and issues a signed JWT.
- Source (updated 2026-06-29): https://learn.microsoft.com/en-us/azure/attestation/overview [P].
- **TPM endpoints are provisioned with no default policy.**
- **A Microsoft Entra identity is needed** to call the TPM endpoint, with the "Attestation Reader" role (https://learn.microsoft.com/en-us/azure/attestation/azure-tpm-vbs-attestation-usage) [P].
  - Inference: a consumer game client cannot call MAA directly without the vendor brokering authentication. The likely pattern is client → vendor backend → MAA.

#### 3.2 TPM attestation flow
Sources: https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts (updated 2026-09-24) and the protocol page https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol [P].

**Step 1: TPM authenticity**
- Each TPM has an EK. Some carry a manufacturer EKCert.
- A CA trusts the TPM via EKPub or EKCert. The device proves that the key being certified is bound to the EK.
- The CA then issues a certificate with a special issuance policy. That attested key is the AIK.
- The `aikValidated` claim records whether the AIK certificate validates.
- On Windows the AIK certificate is read with `NCryptGetProperty(NCRYPT_CERTIFICATE_PROPERTY)` from the Microsoft Platform Crypto Provider.

**Step 2: Protocol messages**
1. **Init:** `{"type":"aikcert"}`.
2. **Challenge:** MAA returns `challenge` and an opaque `service_context`.
3. **Request (JWS, PS256), v1:**
   - `srtm_boot_log`, `srtm_resume_log`, `drtm_boot_log`, `drtm_resume_log` (from `Tbsi_Get_TCG_Log_Ex`);
   - `aik_cert` and `aik_pub`;
   - `current_claim` and `boot_claim` (from `NCryptCreateClaim` with `NCRYPT_CLAIM_PLATFORM` over all PCRs, with the challenge mixed in);
   - `attest_key`, `custom_claims`, `rp_id`, `rp_data`.
   - `rp_id` is "used by the service in the computation of the machine ID claim". Inference: this gives a per-relying-party device identifier.
4. **Request v2 (`attReqV2`):**
   - `current_attestation`: an ordered list of logs, each of type **"TCG" or "IMA"**; the PCR banks quoted; a raw `TPMS_ATTEST` quote (the nonce goes in `qualifyingData`); and a `TPMT_SIGNATURE`;
   - optional `boot_attestation`, for hibernate/resume within the same cold boot;
   - `request_key` and `other_keys`, for TPM key attestation via `tpm_quote` or `tpm_certify`;
   - optional `vsm_report`, a VBS enclave report whose `EnclaveData` is the SHA-512 of the signed request.
5. **Report:** the JWT.

#### 3.3 Claim set

**Built-in incoming TPM claims** (https://learn.microsoft.com/en-us/azure/attestation/claim-sets) [P]:
- `aikValidated`
- `aikPubHash` (base64 SHA-256 of the DER AIK public key)
- `tpmVersion`
- `secureBootEnabled`
- `iommuEnabled`
- `bootDebuggingDisabled`
- `notSafeMode`
- `notWinPE`
- `vbsEnabled`
- `vbsReportPresent`

**VBS enclave claims:** `enclaveAuthorId`, `enclaveImageId`, `enclaveOwnerId`, `enclaveFamilyId`, `enclaveSvn`, `enclavePlatformSvn`, `enclaveFlags`.

**Policy-derived claims (Windows)**, shown in Microsoft's DHA-on-MAA sample report:

| Claim | Source event in TCG log (as named by MAA) | Linux analog evidence |
|---|---|---|
| `secureBootEnabled` | `EV_EFI_VARIABLE_DRIVER_CONFIG` "SecureBoot" (EFI global GUID 8BE4DF61-…) = 1, PCR 7 | **Same firmware event**; OS-independent |
| `bootDebuggingDisabled` | `EVENT_BOOTDEBUGGING` (SIPA) | None typed. Parse measured command line (e.g. absence of `kgdboc`/`kgdbwait`) |
| `osKernelDebuggingDisabled` | `EVENT_OSKERNELDEBUG` | Same as above, plus lockdown state |
| `testSigningDisabled` | `EVENT_TESTSIGNING` | `module.sig_enforce=1` or `lockdown=` in the measured command line; IMA `KEY_CHECK` of trusted keyrings |
| `flightSigningNotEnabled` | `EVENT_FLIGHTSIGNING` | n/a |
| `codeIntegrityEnabled` | `EVENT_CODEINTEGRITY` (PCRs 12/13/19/20) | Lockdown and signature enforcement in the command line |
| `codeIntegrityPolicy` | `EVENT_SI_POLICY` (PCR 13) | None standard |
| `vbsEnabled` | `EVENT_VBS_VSM_REQUIRED` / `EVENT_VBS_MANDATORY_ENFORCEMENT` | **None** |
| `hvciEnabled` | `EVENT_VBS_HVCI_POLICY` "HypervisorEnforcedCodeIntegrityEnable" | **None** |
| `iommuEnabled` | `EVENT_VBS_IOMMU_REQUIRED` | No typed event. Firmware "DMA Protection Disabled" PCR 7 event (absent = good); `intel_iommu`/`iommu.*` in the command line |
| `depPolicy` | `EVENT_DATAEXECUTIONPREVENTION` | n/a |
| `bootMgrSvn`, `bootAppSvn` | `EVENT_APPLICATION_SVN` (PCR 12) | shim SBAT data measured into PCR 7 |
| `osRevListInfo`, `bootRevListInfo` | `EVENT_OS_REVOCATION_LIST` (PCR 13) | `dbx` and SbatLevel (PCR 7) |
| `secureBootCustomPolicy` | UEFI var `CurrentPolicy` (GUID 77FA9ABD-…, PCR 7) | n/a |
| `WindowsDefenderElamDriverLoaded` | `EVENT_LOADEDMODULE_AGGREGATION` (wdboot.sys) | IMA module measurements (inference) |
| `bitlockerEnabled` | `EVENT_BITLOCKER_UNLOCK` | n/a (systemd measures a LUKS volume key into PCR 15) |
| `notSafeMode`, `notWinPE` | `EVENT_SAFEMODE`, `EVENT_WINPE` | n/a |
| `drtmMleValid`, `smmLevel` | `EVENT_DRTM_STATE_AUTH`, `EVENT_DRTM_SMM` (PCR 20) | None upstream (no Secure Launch) |
| `kernelVersions`, `builtintrustedkeys` (Microsoft's Linux sample) | `IMA_MEASUREMENT_EVENT` (critical data, `KEY_CHECK`) | **Native** |

Sources for the table: https://learn.microsoft.com/en-us/windows/client-management/mdm/healthattestation-csp and https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-sample-policies [P].

**Key attestation claims:** `x-ms-tpm-request-key`, `x-ms-tpm-other-keys` (type, `tpm_quote` hash algorithm, `tpm_certify` name algorithm, object attributes, auth policy).

**Outgoing claims:**
- `x-ms-ver`, `x-ms-attestation-type`, `x-ms-policy-hash`, `x-ms-policy-signer`, `x-ms-runtime`, `x-ms-inittime`;
- JWT `jti`/`iss`/`iat`/`exp`/`nbf`;
- `nonce`;
- for TPM/VBS: `cnf` (proof-of-possession JWK, RFC 7800) and `rp_data`.

**Property claims:** `report_validity_in_minutes` (default one day, maximum one year) and `omit_x5c`.

#### 3.4 Policy language
- **Structure.** A policy has `version=`, then optional `configurationrules`, then `authorizationrules` (actions `permit()`/`deny()`/`add()`), then `issuancerules` (`add`/`issue`/`issueproperty`) (https://learn.microsoft.com/en-us/azure/attestation/claim-rule-grammar) [P].
- **Claims.** Each claim has type, value (string, integer or boolean; sets via conversion), valueType and issuer. The issuer is one of `AttestationService`, `AttestationPolicy` or `CustomClaim`.
- **Rules.** A rule is `conditions => action`. Conditions are joined with `&&`, and identifiers (`c:[...]`) can reference matched claims.
- **Version 1.2** exposes the whole parsed log as JSON (the claims `events`, `pcrs` and `bootEvents`) and adds functions (https://learn.microsoft.com/en-us/azure/attestation/claim-rule-functions) [P]:
  - `JmesPath(json, query)`
  - `JsonToClaimValue`
  - `ContainsOnlyValue`
  - `AppendString`
  - others (the page says "one new operator and six functions").
- **Policy upload.** Plain text, or a JWS with payload `AttestationPolicy` (https://learn.microsoft.com/en-us/azure/attestation/author-sign-policy) [P].
- **Two authorization models** (https://learn.microsoft.com/en-us/azure/attestation/basic-concepts) [P]:
  - Microsoft Entra RBAC;
  - the "isolated" model, where policies must be signed by certificates registered at provider creation.

#### 3.5 Trust model, and what MAA does and does not certify
- **Chain of trust.** Microsoft's VBS protocol page says the hypervisor and secure kernel binaries must be "signed by the correct official Microsoft authorities". Only once TPM-to-hypervisor trust is established can MAA trust enclave keys found in the measured boot log [P].
- **Token trust** (https://learn.microsoft.com/en-us/azure/attestation/overview) [P]:
  - JWTs are signed with self-signed certificates published via an OpenID metadata endpoint.
  - "To keep Microsoft operationally out of TCB", quote validation, policy evaluation and token signing run in **AMD SEV-SNP confidential containers**. Signing certificates embed the SEV-SNP report; relying parties can check HOST_DATA.
  - Builds are recorded in **Microsoft Signing Transparency** (SCITT receipts).
  - Planned key rotations come with two months' notice; unplanned ones with one month.
- **What a token certifies:**
  1. the quote came from a TPM key the configured authority certified as an AIK (`aikValidated`);
  2. the supplied logs replay to the quoted PCRs, under the challenge nonce;
  3. whatever the customer policy derives from those logs.
- **What it does not certify:**
  - that firmware measured truthfully (Riot's IOMMU case shows firmware can report protection it doesn't provide);
  - runtime state after boot, unless the evidence includes IMA logs or a VBS enclave report;
  - absence of DMA hardware or hardware attacks;
  - anything about non-measured configuration.
- **Policy correctness is the relying party's job.** MAA ships no default TPM policy.

#### 3.6 Linux in MAA, and fit for consumer anti-cheat
Source: https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts (updated 2026-09-24) [P].
- **IMA support.** MAA documents extending attestation "via Integrity Measurement Architecture (IMA) on Linux". Supported IMA rules:
  - `measure func=CRITICAL_DATA template=ima-buf`
  - `measure func=KEY_CHECK keyrings=.builtin_trusted_keys`
  - `BPRM_CHECK`
  - `FILE_MMAP mask=MAY_EXEC`

  Kernel version measurement needs `ima_policy=critical_data`. Non-file measurements need kernel ≥5.15.
- **Sample Linux policy.** It derives `secureBootEnabled`, `bootOrder`, `platformKey`, `keyExchangeKey`, `keyDatabase`, `forbiddenSignatures`, `kernelVersions` and `builtintrustedkeys`. Its `authorizationrules` require `aikValidated == true`.
- **Constraints for a consumer PC (inference):**
  - (a) No documented path for a bare-metal Linux client to obtain an AIK certificate MAA will validate. Windows uses Microsoft's AIK service; Azure Linux VMs use platform-provisioned vTPM credentials.
  - (b) An Entra token is required.
  - (c) The Windows-derived claims have no Linux source events.
- **Conclusion (inference).** Keylime-style verification (EK certificate chain + MakeCredential + quote + TCG/IMA log replay) run by the anti-cheat vendor is the more natural fit for EAC Linux v2. MAA is technically able to evaluate Linux TCG/IMA evidence if the AIK question is solved.

### 4. Windows APIs anti-cheats use to learn platform state

Note: which APIs each anti-cheat calls is not publicly documented. These are the interfaces that expose each signal. Public evidence of use:
- Activision's wizard: AIK enrollment and TCG log.
- Riot's msinfo32 guidance: Kernel DMA Protection and VBS state.
- BattlEye's error strings: test-signing, kernel debugging, kernel modification.

R7 covers how Wine implements these.

| API / interface | Mode | Reveals | Doc status |
|---|---|---|---|
| `NtQuerySystemInformation(SystemCodeIntegrityInformation)` | user/kernel | Code-integrity options: enabled, test-sign, debug-mode, flight-signing, HVCI KMCI (and audit/strict), UMCI | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation |
| `NtQuerySystemInformation` classes `SystemSecureBootInformation`, `SystemSecureBootPolicyInformation`, `SystemKernelDebuggerInformation`, `SystemIsolatedUserModeInformation`, `SystemVsmProtectionInformation` (formerly DmaProtection), `SystemDmaGuardPolicyInformation`, `SystemHypervisorDetailInformation`, `SystemCodeIntegrityPolicyInformation`, `SystemFirmwareTableInformation`, `SystemBootEnvironmentInformation` | user/kernel | Secure Boot state/policy, kernel debugger, IUM/VBS, DMA guard, hypervisor, CI policies, SMBIOS/ACPI tables | **Undocumented**; names from reverse-engineered headers [S] https://raw.githubusercontent.com/winsiderss/phnt/master/ntexapi.h |
| `SystemKernelVaShadowInformation`, `SystemSpeculationControlInformation` | user | Speculative-execution mitigations | Documented [P] (same NtQSI page) |
| `GetFirmwareEnvironmentVariable(Ex)W` | user (needs `SE_SYSTEM_ENVIRONMENT_NAME`) | UEFI variables: `SecureBoot`, `SetupMode`, PK/KEK/db/dbx, and others | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfirmwareenvironmentvariablew |
| `GetFirmwareType` | user | UEFI vs legacy BIOS | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfirmwaretype |
| `Confirm-SecureBootUEFI` / `Get-SecureBootUEFI` | PowerShell | Secure Boot on/off; variable contents | Documented [P] https://learn.microsoft.com/en-us/powershell/module/secureboot/confirm-securebootuefi |
| `Tbsi_GetDeviceInfo` | user | TPM version and interface | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_getdeviceinfo |
| `Tbsi_Get_TCG_Log` / `Tbsi_Get_TCG_Log_Ex` | user | Measured-boot logs: SRTM/DRTM, boot/resume/current | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log_ex |
| `Tbsip_Submit_Command` | user | Raw TPM2 commands (quote, EK ReadPublic, GetCapability including firmware version) | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsip_submit_command |
| NCrypt + Microsoft Platform Crypto Provider: `NCryptCreateClaim(NCRYPT_CLAIM_PLATFORM)`, AIK creation, `NCryptGetProperty(NCRYPT_CERTIFICATE_PROPERTY)` | user | PCR quotes; AIK and AIK certificate (via Microsoft AIK service) | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/ncrypt/nf-ncrypt-ncryptcreateclaim and MAA protocol page |
| WMI `Win32_Tpm` | user | TPM enabled, activated, owned, spec version | Documented [P] https://learn.microsoft.com/en-us/windows/win32/secprov/win32-tpm |
| WMI `Win32_DeviceGuard` (`root\Microsoft\Windows\DeviceGuard`) | user | VBS status; services configured/running (Credential Guard, HVCI, Secure Launch, SMM measurement, kCET, HEPT); available/required properties (incl. DMA protection, MBEC) | Documented [P] (Enable memory integrity page) |
| `msinfo32` | UI | "Kernel DMA Protection", VBS state and services | Documented [P] (Kernel DMA Protection page) |
| Registry `HKLM\SYSTEM\CurrentControlSet\Control\DeviceGuard\...`, `...\Control\Secureboot` (`AvailableUpdates`, `UEFICA2023Status`), `...\Control\CI\Policy` | user | Configured state only, not proof | Documented [P] (memory integrity page; KB5068202; App Control page) |
| `IsProcessorFeaturePresent` | user | CPU and virtualization features | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent |
| `SetProcessMitigationPolicy` (e.g. binary signature policy) | user | Game self-hardening against DLL injection | Documented [P] https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessmitigationpolicy |
| `ObRegisterCallbacks`, `PsSetCreateProcessNotifyRoutineEx`, `PsSetLoadImageNotifyRoutine`, `CmRegisterCallbackEx`, `ExGetFirmwareEnvironmentVariable`, `KdRefreshDebuggerNotPresent` | kernel driver | Handle stripping; process and image-load visibility; registry monitoring; UEFI variables; debugger presence | Documented [P] (Microsoft Learn DDI pages in Sources) |
| ETW `Microsoft-Windows-Threat-Intelligence` | PPL consumer | Cross-process memory and thread operations | No public reference page [S] |
| VBS enclaves (`EnclaveGetAttestationReport`) | user (signed enclave) | Isolated code; enclave attestation report (MAA `vsm_report`) | Documented [P] https://learn.microsoft.com/en-us/windows/win32/trusted-execution/vbs-enclaves |
| HealthAttestation CSP | MDM only | DHA/MAA boot health | Documented [P] (not a consumer anti-cheat path) |

**Linux self-report analogs** (inference: all are only as trustworthy as the kernel unless backed by a measured-boot quote):
- `/sys/kernel/security/lockdown`
- `/sys/kernel/security/lsm`
- `/sys/kernel/security/tpm0/binary_bios_measurements`
- `/sys/kernel/security/ima/ascii_runtime_measurements`
- efivarfs `SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c`
- `mokutil --sb-state`
- `/proc/cmdline`
- `/proc/sys/kernel/kexec_load_disabled` (https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst) [P]
- `/sys/module/module/parameters/sig_enforce`
- `/proc/sys/kernel/tainted`
- `/sys/kernel/iommu_groups/*/type`
- `/sys/class/tpm/tpm0/tpm_version_major` (shown on Keylime's site) [P]

### 5. Linux equivalents and what Linux lacks (consolidated)

#### 5.1 Mapping table

| Windows mechanism | Closest Linux mechanism | Parity | Notes / sources |
|---|---|---|---|
| UEFI Secure Boot + Boot Manager | shim + GRUB/systemd-boot + signed kernel; MOK | Good | 2023 CA required for new shims (Canonical) [P] |
| Trusted Boot / ELAM | Kernel and module signature verification; lockdown | Good (no ELAM) | module-signing doc [P] |
| Measured Boot / WBCL / SIPA | Firmware TCG log + shim/GRUB/systemd-stub PCRs + IMA | Partial | No typed security-config events; use measured command line (UAPI PCR registry) [P] |
| TPM 2.0 (+AIK service) | Kernel TPM stack, tpm2-tools, Keylime; Pluton since 6.3 | Good (no AIK service) | §2.4 |
| VBS / VTL1 | None on bare metal | **Missing** | §5.2 |
| HVCI / memory integrity | Lockdown integrity + `STRICT_KERNEL_RWX` + module signing (not hypervisor-enforced) | **Missing** (hypervisor part) | §2.6 |
| Kernel DMA Protection | IOMMU translation (all devices), Thunderbolt DMA protection, `efi=disable_early_pci_dma` | Good (root can change group type) | kernel-parameters, sysfs ABI [P] |
| System Guard Secure Launch (DRTM) | TrenchBoot Secure Launch (unmerged) | **Missing upstream** | §2.8 |
| Pluton | `tpm_crb` Pluton support | TPM role only | §2.9 |
| App Control / Smart App Control | IPE, IMA appraisal, fapolicyd, SELinux | Comparable (different model) | IPE doc [P] |
| Kernel-mode code signing (WHCP) | Module signing; distro keys; MOK `.machine` keyring | Comparable; trust is federated | Kconfig [P] |
| Vulnerable driver blocklist | dbx/SBAT for boot components; `.blacklist` keyring | **Weak for kernels** | SBAT.md [P] |
| PPL | Yama, dumpable flag, SELinux, BPF LSM | Partial | Yama doc [P] |
| `ObRegisterCallbacks` | LSM hooks via BPF LSM (`ptrace_access_check`, `file_open`, `bpf`, ...) | Comparable for user processes | BPF LSM doc [P] |
| ETW-TI | eBPF tracing/LSM, audit | Comparable telemetry; weaker consumer isolation | §2.15 |
| System Guard runtime attestation / VBS enclaves | IMA + Keylime | Partial (agent not isolated) | keylime.dev [P] |
| DHA / MAA | Keylime; MAA accepts TCG+IMA (AIK caveat) | Comparable | §3.6 |

#### 5.2 Hypervisor-enforced kernel integrity on Linux: proposal status (as of 2026-12-01)
- **Heki** (Hypervisor-Enforced Kernel Integrity, Mickaël Salaün; KVM-based, guest kernels). RFC v1 (May 2023), then RFC v3 (May 2024, CR pinning). **Not merged.**
  - [P] https://lore.kernel.org/all/20230505152046.6575-1-mic@digikod.net/ and [S mirror] https://patchew.org/linux/20240503131910.307630-1-mic@digikod.net/
- **LVBS for Hyper-V guests** (Thara Gopinath, Microsoft). "[RFC PATCH 00/12] Introduce LVBS support for Hyper-V guests", 2026-09-01.
  - Boots a secure kernel in VTL1 alongside the normal kernel in VTL0. Adds `CONFIG_HYPERV_VSM`.
  - Explicitly foundational: future RFCs are to add VTL0→VTL1 services, attestation and memory protection.
  - Review feedback came from the Hyper-V maintainer (Wei Liu).
  - Source: [P] https://lore.kernel.org/all/20260901165647.3160413-1-tgopinath@linux.microsoft.com/ (thread view via mirror https://ratatoskr.run/linux-hyperv/2026/09/17493022/t).
  - **Guest-only.**
- **VBS/VSM on KVM "VM planes"** (Sriram Nambakam, Microsoft). RFC v1, 42 patches, 2026-08-05; RFC v2 host series 2026-08-11.
  - The secure plane can seal kernel text and rodata, take part in module validation and permission changes, and validate kexec images, i.e. HEKI.
  - Depends on the unmerged KVM VM-planes work.
  - Sources: [P] https://lore.kernel.org/all/20260811003114.30107-1-snambakam@linux.microsoft.com/; mirror https://ratatoskr.run/kvm/2026/08/17370331/t.
  - **Guest-only.**
- **KSPP tracker** (Oct 2026 triage; mainline `d24e8ac715de` ≈ v7.3-rc5+). Source: [S/P, project tracker] https://github.com/KSPP/linux/issues/75
  - Bare-metal "self-hosting" hypervisor integrity remains open.
  - intel/vbh was archived in April 2024.
  - x86 pKVM is out of tree.
  - arm64 pKVM protects guests, not the host.
  - **KVM gained Intel MBEC/AMD GMET support in v7.2-rc1**, a prerequisite for hypervisor-enforced W^X in guests.
- **Inference.** For a bare-metal gaming PC, an HVCI-like guarantee would need Linux to boot as a guest of a small, measured hypervisor that it cannot modify (the Windows root-partition model). No upstream path exists today. TGOS should not plan on it for 2027.
- **Update of 2026-12-23** (the whole list with its sources: [survey](../evidence/kernel-layer/survey.md); the decision: [D-285](../docs/decisions.md#d-285)). The inference above still holds. What changed or was wrong:
  - Mainline is 7.4 (2026-12-20). VM planes and the new per-page no-read, no-write and no-execute attributes for guests are in neither 7.4 nor `kvm.git`'s `next`. KVM's maintainer showed a plan for both in November 2026 ("Planes core in
    progress", "Memory attributes mostly ready"), without a release. The same slides: the DMA of a passed-through device is not covered, "Upstream work not planned for now".
  - Correction: sealing, module and kexec validation belong to v1 of the VBS series (2026-08-05) and the authors' branches of June and July 2026 only. v2 says that it does "not yet include memory protection between planes". And in the July branch
    the secure plane answers every request to seal with a no-op, so the code is asked for and not there (read, not run: E-570). The newest branch for Linux guests (2026-10-27) has no sealing code at all.
  - Missed: a second series, "Hyper-V VSM on VM planes" (David Woodhouse, Amazon; October and November 2026), boots Windows Server guests with Credential Guard. The active work serves Windows guests.
  - Bare metal: pKVM for x86 (Intel and Google, out of tree, active) puts a small hypervisor under the running Linux and keeps its devices. It is for Intel only, off by default, and leaves the host kernel's code writable. BlueRock's patches on the
    NOVA microhypervisor do lock Linux's code, for Linux 6.12.52 and without kprobes. Bitdefender's HVMI and Napoca are archived. Microsoft's own hypervisor may be used only with an Azure agreement.

#### 5.3 Other relevant upstream status
- **BPF program signing.** The mainline UAPI `union bpf_attr` has `signature`, `signature_size` and `keyring_id` for program load (https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/bpf.h) [P]. The release version that merged it is not verified here.
- **Hornet LSM** (Microsoft, signed eBPF): not in mainline (`security/hornet` absent).
- **IPE** is upstream (`security/ipe`). Upstream default `CONFIG_LSM` now lists `...,ipe,bpf` (https://raw.githubusercontent.com/torvalds/linux/master/security/Kconfig) [P].
- **Mainline version.** docs.kernel.org and torvalds/linux show **7.4.0-rc5** (2026-12-01).

---

## Requirements discovered

Categories:
- **TI** = technical_incompatibility
- **PSD** = platform_security_deficiency
- **PA** = publisher_authorization

Default-status sources:
- Fedora: kernel-ark `os-build` config fragments (gitlab.com/cki-project/kernel-ark) [P].
- Bazzite and Ubuntu: not verified unless stated (Launchpad returned errors).

| # | Requirement | Required by (URL) | Category | Windows mechanism | Linux equivalent | Default status: Fedora / Bazzite / Ubuntu | How to verify independently |
|---|---|---|---|---|---|---|---|
| 1 | TPM 2.0 present and enabled | EAC Linux v2 #2 (https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2); Activision (https://support.activision.com/articles/trusted-platform-module-and-secure-boot); Vanguard (https://support.riotgames.com/en-us/riot/performance/vanguard-security-requirements); Windows 11 requirement | PSD (firmware setting) | TPM 2.0 + TBS + Platform Crypto Provider | Kernel TPM drivers (`tpm_crb`, incl. Pluton since 6.3), tpm2-tss | Kernel support standard in all three (per-distro config not checked); enabling is a firmware setting | `/sys/class/tpm/tpm0/tpm_version_major` = 2; `tpm2_getcap properties-fixed` |
| 2 | Genuine hardware TPM provable to a remote verifier (EK certificate chain / AIK) | Activision wizard ("Authorization Key", `enrollaik.exe`); MAA `aikValidated` (https://learn.microsoft.com/en-us/azure/attestation/claim-sets) | PA (verifier must accept Linux EK/AIK evidence) + TI (no Microsoft AIK service for Linux) | EKCert from manufacturer; AIK certificate from `*.microsoftaik.azure.net` | EK certificate from TPM NV (dTPM) or Intel/AMD services (fTPM); MakeCredential/ActivateCredential (Keylime) | n/a (verifier-side) | Read EK certificate and validate its chain to the vendor CA; run a Keylime registrar/verifier against the machine |
| 3 | TPM firmware not on vendor deny list | Activision (AMD 3.*.0.*; Intel 302.12/303.12) | PSD (firmware update) + PA (vendor policy) | TPM firmware via OEM BIOS; Pluton via Windows Update | BIOS/fwupd; Pluton firmware from SPI flash without Windows | Unknown | `tpm2_getcap properties-fixed` (firmware version fields) |
| 4 | Secure Boot enabled, only well-known keys | EAC #3; Activision; BF6 (https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information); Vanguard | PSD + PA (key recognition) | UEFI Secure Boot; Windows Boot Manager (PCA 2011 → Windows UEFI CA 2023) | shim (MS UEFI CA) → GRUB/systemd-boot → distro-signed kernel; MOK | Fedora/Ubuntu: signed shim chain out of the box. Bazzite: Universal Blue kernels/kmods signed "for Secure Boot and MOK enrollment" (https://raw.githubusercontent.com/ublue-os/akmods/main/README.md), so the UB key is a MOK | `mokutil --sb-state`; `mokutil --list-enrolled`; `efi-readvar -v db`; TCG log PCR 7 `SecureBoot` = 1 (MAA uses the same event) |
| 5 | No unknown MOKs (all enrolled MOKs well-known; custom keys in db) | EAC FAQ | PSD (configuration) | n/a (custom kernel signers via PK/KEK-signed App Control policy, 2026) | shim MokList → `.machine` keyring (trusted for kernel) | Fedora: `CONFIG_INTEGRITY_MACHINE_KEYRING=y` (MOKs trusted). Bazzite: requires UB MOK. Ubuntu: unknown | `mokutil --list-enrolled`; PCR 14 (shim MOK measurements); `keyctl show %:.machine` |
| 6 | Microsoft 2023 Secure Boot CAs present (db: Microsoft UEFI CA 2023; KEK 2K CA 2023) | Implied by EAC's "Microsoft UEFI CA" entry once shims are 2023-signed (Canonical: https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652); Microsoft (https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e) | PSD (firmware db) + PA (EAC list must include the 2023 CA) | Windows Update `AvailableUpdates=0x5944` | fwupd ≥2.0.0 / LVFS db and KEK updates | Ubuntu: fwupd ≥2.0.0 rolled out to 22.04/24.04 -updates (complete 2026-06-23); the CA itself arrives via LVFS where vendors publish updates. Fedora/Bazzite: unknown | `efi-readvar -v db` contains "UEFI CA 2023"; `efi-readvar -v KEK` contains "KEK 2K CA 2023" (Microsoft KB) |
| 7 | Measured-boot log present and consistent with PCRs | EAC #4; Activision ("TCG Event Log Failed"); MAA | PSD (boot loader configuration) | Measured Boot; `Tbsi_Get_TCG_Log_Ex` | Firmware log via securityfs; shim/GRUB/systemd-stub/IMA measurements | GRUB and systemd-boot measure by default per the EAC anchor; distro specifics not verified | `tpm2_eventlog /sys/kernel/security/tpm0/binary_bios_measurements` and replay against `tpm2_pcrread`; `systemd-analyze pcrs` |
| 8 | Boot/kernel debugging disabled | BattlEye ("Kernel Debugging enabled") (https://www.battleye.com/support/faq/); MAA `bootDebuggingDisabled`/`osKernelDebuggingDisabled` | PSD | BCD debug flags measured as `EVENT_BOOTDEBUGGING`/`EVENT_OSKERNELDEBUG`; `KdDebuggerEnabled` | No kgdb/kdb options; lockdown (debugfs and kernel writes blocked; kcore/kprobes only at confidentiality) | Unknown | Parse measured command line (PCR 8/12); check `/sys/kernel/security/lockdown` |
| 9 | Unsigned or test-signed kernel code disallowed | BattlEye (test-signing); MAA `testSigningDisabled`, `codeIntegrityEnabled`; EAC #1/#6 | PSD (+PA for out-of-tree modules) | KMCS/WHCP; CI flags; cross-signed trust removal (2026) | `module.sig_enforce` / `CONFIG_MODULE_SIG_FORCE` / lockdown | Fedora: `MODULE_SIG_FORCE` not set, but `LOCK_DOWN_IN_EFI_SECURE_BOOT=y` forces signatures under Secure Boot. Ubuntu/Bazzite: unknown | `/sys/module/module/parameters/sig_enforce`; taint flags in `/proc/sys/kernel/tainted`; measured command line |
| 10 | Kernel lockdown integrity explicitly on at boot | EAC #6 | PSD | (no direct equivalent; KMCS + PatchGuard + HVCI; BattlEye "kernel modification") | `lockdown=integrity` | Fedora: lockdown LSM built in (`SECURITY_LOCKDOWN_LSM=y`, `_EARLY=y`, `FORCE_NONE=y`), auto-lockdown under Secure Boot (downstream patch; level presumed integrity, unverified), **not explicit on command line**. Ubuntu/Bazzite: unknown | `/sys/kernel/security/lockdown` shows `[integrity]`; measured command line contains `lockdown=integrity` |
| 11 | kexec disabled explicitly at boot | EAC #7 | PSD | n/a (MAA treats hibernate resume via separate resume logs) | `sysctl.kernel.kexec_load_disabled=1` on the command line (generic `sysctl.*` boot parameter); lockdown alone still allows **signed** kexec | Fedora: `KEXEC_SIG=y` (kexec allowed for signed images), so not disabled by default | `/proc/sys/kernel/kexec_load_disabled` = 1; measured command line |
| 12 | BPF LSM loaded and active | EAC #8 | PSD | `ObRegisterCallbacks`/notify routines/ETW-TI (driver-based) | `CONFIG_BPF_LSM=y` and `bpf` in `lsm=`/`CONFIG_LSM` | Fedora: `CONFIG_LSM="lockdown,yama,integrity,selinux,bpf,landlock,ipe"`, `BPF_LSM=y`, so active by default. Ubuntu/Bazzite: unknown | `/sys/kernel/security/lsm` contains `bpf` |
| 13 | IOMMU on, no passthrough; pre-boot DMA protection working | EAC #5 (non-handheld); Vanguard (IOMMU + BIOS fixes; https://www.riotgames.com/en/news/vanguard-security-update-motherboard); MAA `iommuEnabled`; FACEIT (unverified) | PSD (+ firmware bugs) | Kernel DMA Protection (DMAR opt-in / IVRS); VBS IOMMU requirement; firmware pre-boot DMA protection; "DMA Protection Disabled" PCR 7 event | `intel_iommu=on`; `iommu.passthrough=0` (opt. `iommu.strict=1`); Thunderbolt `iommu_dma_protection`; `efi=disable_early_pci_dma` | Fedora: `INTEL_IOMMU_DEFAULT_ON` **not set** (Intel needs `intel_iommu=on` unless firmware opt-in auto-enables); `IOMMU_DEFAULT_DMA_LAZY=y` (translated, lazy flush); `EFI_DISABLE_PCI_DMA` not set. Ubuntu/Bazzite: unknown | `/sys/kernel/iommu_groups/*/type` ∈ {DMA, DMA-FQ} (no `identity`); TCG log has no "DMA Protection Disabled" event; `/sys/bus/thunderbolt/devices/domain*/iommu_dma_protection`; BIOS version vs vendor advisories |
| 14 | Hypervisor-enforced kernel code integrity (HVCI) / VBS running | Vanguard (Memory Integrity; VAN 9005); EA BF6 (listed, not yet enforced); MAA `vbsEnabled`/`hvciEnabled`; Windows default-on expansion Oct 2026 | PSD (deep; no upstream design) + TI (the claims are Windows-specific) + PA (vendors must accept the absence) | VBS/VTL1 + HVCI | None for bare metal (Heki, LVBS, VBS-on-KVM are guest-only RFCs) | Not available in any distro | N/A. Do not emulate or fabricate these claims |
| 15 | Old/vulnerable signed kernels and drivers rejected | Windows blocklist (default); BattlEye vulnerable-driver blocking; implied by EAC #1 | PSD (distro SBAT/revocation) + PA (vendor kernel deny list) | Vulnerable-driver blocklist; DBX/SVN; cross-signed trust removal | dbx/SBAT (boot components; kernels only if they carry SBAT), `.blacklist` keyring, verifier-side kernel-hash deny list | Not available as a kernel-revocation service in any distro (SBAT.md) | Compare kernel/UKI digests in PCR 4/9/11 events against a known-vulnerable list; read shim SbatLevel |
| 16 | Remote attestation of boot state to a vendor verifier | EAC (secure boot "with attestation"); Activision attestation wizard; Xbox article | PA (vendor must accept Linux TCG/IMA evidence and keys) + TI (Windows NCrypt/TBS APIs absent natively; see R7) | NCrypt PCP AIK + TBS logs → MAA or vendor | tpm2 quote + TCG/IMA logs → Keylime-style verifier; MAA v2 accepts TCG+IMA (AIK caveat) | n/a | Run Keylime against TGOS; compare with MAA's Linux sample policy |
| 17 | Runtime integrity evidence beyond boot | None required yet; System Guard runtime attestation listed anti-cheat as a use case (2018) | PSD | VBS-enclave assertion engine; VBS enclaves | IMA (PCR 10) + verifier | IMA built in (Fedora `CONFIG_IMA=y`, `IMA_ARCH_POLICY=y`); policy off by default (unverified) | `/sys/kernel/security/ima/ascii_runtime_measurements` replay vs PCR 10 |
| 18 | DRTM / Secure Launch | Not required by any anti-cheat found; MAA `drtmMleValid` | PSD (future) | System Guard Secure Launch | TrenchBoot (unmerged; v16 May 2026) | Not available | N/A |
| 19 | User-mode code integrity (App Control/SAC) | Not required by any anti-cheat found | n/a (optional) | App Control, SAC | IPE, IMA appraisal, fapolicyd | IPE in Fedora `CONFIG_LSM` | n/a |

---

## Engineering implications for TGOS

1. **Ship a "competitive" boot entry whose security settings are on the command line and therefore measured.** EAC allows a separate entry (anchor FAQ). Suggested parameters:
   - `lockdown=integrity`
   - `sysctl.kernel.kexec_load_disabled=1`
   - `module.sig_enforce=1`
   - `lsm=...,bpf,...` (keep Fedora's order and add only what is needed)
   - `intel_iommu=on` and `iommu.passthrough=0` (`iommu.strict=1` optional; it costs throughput)
   - optionally `efi=disable_early_pci_dma`

   With systemd-boot plus a UKI, the command line is measured into PCR 11 (UKI `.cmdline`) or PCR 12 (overrides). With GRUB it goes to PCR 8. This makes EAC #6, #7, #8 and #5 provable remotely rather than self-reported (§2.3). Inference: "explicitly enabled at boot" suggests EAC parses the measured command line.
2. **Prefer UKIs signed by a TGOS key enrolled in `db`, not MOK** (EAC FAQ). Keep MokList empty, or only well-known. Add a `.sbat` section to UKIs and bump the generation on any lockdown-bypass fix. This gives TGOS a revocation story (§2.12) that EAC can use. TGOS needs **publisher authorization**: its CA added to EAC's well-known list via linux-gaming@epicgames.com (anchor).
3. **Handle the 2023 CA transition.**
   - Ship shims signed with Microsoft UEFI CA 2023 where possible.
   - Use fwupd ≥2.0.0 to enroll the 2023 db/KEK updates (Canonical's method).
   - Provide guidance for Secured-core PCs, which distrust the third-party CA by default.
   - Ask Epic to confirm whether "Microsoft UEFI CA" covers both 2011 and 2023.
4. **Do not sign or ship old kernels.**
   - Keep a public manifest of TGOS kernel/UKI digests with a "known-vulnerable" flag, so anti-cheat verifiers can deny-list them via PCR events. This is the Linux counterpart of Windows' driver blocklist and boot-manager SVN.
   - Pre-sign out-of-tree modules (NVIDIA) with the TGOS key in CI, as Universal Blue does. Never ask users to sign akmods with a local MOK: EAC would reject it, and Universal Blue explicitly warns that public test keys must never be enrolled.
5. **IOMMU hygiene.**
   - Check at runtime that no IOMMU group is `identity`. Root can change it (sysfs ABI); EAC's BPF LSM may need to watch that sysfs write.
   - Surface the firmware's "DMA Protection Disabled" PCR 7 event in a local self-check.
   - Link to BIOS advisories (CVE-2025-11901, -14302, -14303, -14304; VU#382314).
   - Keep the handheld exemption (EAC #5) in mind for handheld TGOS builds.
6. **Provide a local self-check tool**, the counterpart of Activision's Secure Attestation Wizard. It should evaluate exactly the evidence a remote verifier sees:
   - TCG log replay;
   - measured command line;
   - lockdown, LSM, kexec and sig_enforce status;
   - IOMMU group types;
   - Secure Boot keys and MOKs;
   - TPM firmware version;
   - EK certificate presence.

   Use the same logic in CI with a Keylime verifier, so TGOS releases are tested for "attestable compliance".
7. **TPM coverage.**
   - Support Pluton (kernel ≥6.3).
   - Make sure fTPM EK certificates can be fetched (Intel/AMD endpoints) by user-space tools.
   - Integrate TPM firmware updates via fwupd where vendors publish them.
   - Warn about known-bad fTPM versions (Activision's list).
8. **Be honest about the HVCI gap.**
   - TGOS cannot provide VBS/HVCI. It must not fake `vbsEnabled`/`hvciEnabled`, or Windows SIPA events, through Wine or anything else (project constraint; R7).
   - Track the LVBS and VBS-on-KVM RFCs and Heki; plan nothing on them for 2027.
   - Titles whose anti-cheat requires HVCI (Vanguard's restriction; possibly BF6 later) need **publisher authorization** to accept a Linux profile without it.
9. **Harden what BPF-LSM-based anti-cheat depends on.**
   - Keep BPF LSM in the default LSM list.
   - Consider `kernel.unprivileged_bpf_disabled` (verify the default).
   - Watch the upstream BPF signing UAPI (now present).
   - Document that lockdown *integrity* still allows kprobes and BPF kernel reads (they are confidentiality-level), so anti-cheat policy must police `bpf()`/`perf_event_open` itself. Offering `lockdown=confidentiality` in the competitive entry is an option, but may break tools EAC expects; to be checked with Epic.
10. **Hibernation and resume.** Lockdown disallows unencrypted hibernation (lockdown man page). MAA treats resume logs separately. Recommend disabling hibernation in the competitive entry.
11. **Optional future items:** DRTM (TrenchBoot) when merged; IPE/dm-verity for an immutable competitive root (TGOS may be image-based like Bazzite); IMA-based runtime evidence, if vendors ask for it.

---

## Risks and unknowns

1. **EAC's verification method is unknown.**
   - Local checks vs TPM-quote remote attestation.
   - Which PCRs and events it uses.
   - Whether it uses MAA, Keylime-like tooling, or its own verifier.
   - Whether "explicitly at boot" means the measured command line (inference).
2. **The well-known key list is unclear.** Does EAC's "Microsoft UEFI CA" include *Microsoft UEFI CA 2023*? Does it accept the Option ROM 2023 CA in db?
3. **MAA for bare-metal Linux.** No documented AIK-certificate issuance path for non-Windows physical clients. Entra authentication is mandatory, so a vendor proxy is needed.
4. **Firmware honesty.**
   - Riot showed firmware can report IOMMU protection it does not provide.
   - Measured boot only records what firmware chooses to measure.
   - Without upstream DRTM, Linux cannot reduce firmware trust.
5. **Moving Windows baseline.** Each of these raises what anti-cheats may expect from Linux:
   - memory integrity default expansion (Oct 2026);
   - cross-signed driver trust removal (April 2026, staged);
   - BlackLotus enforcement phase (date not yet announced);
   - 2023 CA servicing.
6. **HVCI-requiring titles.** Vanguard and possibly EA/FACEIT may stay out of reach on Linux without publisher waivers.
7. **Lockdown-bypass kernels.** Any distro kernel with a known lockdown bypass remains "signed by a well-known key". Kernel revocation (SBAT for kernels/UKIs) is not standard practice.
8. **Root can interfere with BPF-based anti-cheat** (detach links, change IOMMU group types, use kprobes under integrity lockdown) unless the anti-cheat's own LSM programs police these paths. EAC's design here is not public.
9. **Unverified items in this pass:**
   - FACEIT requirements (403);
   - Ubuntu and Bazzite kernel configs (Launchpad CGI error/403; Bazzite kernel not checked);
   - exact Fedora shipped-kernel vs kernel-ark differences;
   - AMD PA-420 contents (timeout);
   - Phoronix Linux 7.3 TPM article (403);
   - Microsoft "Windows Resiliency Initiative" anti-cheat implications (blocked);
   - the EAC Windows error catalogue (search budget exhausted);
   - which release merged BPF signing;
   - whether Kernel DMA Protection applies on Windows Home.
10. **Secondary-source dependencies:**
    - ETW-TI behaviour (SpecterOps/Elastic);
    - the Intune DHA→MAA migration date (Message Center mirror);
    - the KSPP status summary, which is AI-assisted and maintainer-reviewed per its own note;
    - mailing-list mirrors (ratatoskr.run) used for thread content. The lore links are given for primary access.

---

## Sources

All accessed 2026-12-01. [P] = primary, [S] = secondary.

**Anchor and anti-cheat vendors**
- [P] https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 — Epic, "Awesome Gaming on Linux Without Cheating" (EAC Linux v2 requirements, FAQ), 2026-10-14.
- [P] https://support.riotgames.com/en-us/riot/performance/vanguard-security-requirements — Vanguard security requirements (TPM 2.0, Secure Boot, Memory Integrity, IOMMU).
- [P] https://support.riotgames.com/en-us/riot/client/error-van-9005 — VAN 9005 (TPM 2.0/UEFI for VBS), 2026-01-15.
- [P] https://support.riotgames.com/en-us/riot/support-tools/enabling-iommu — Riot IOMMU guide (msinfo32 Kernel DMA Protection, pre-boot IOMMU setting).
- [P] https://support.riotgames.com/riot/support-tools/enabling-memory-integrity — Riot memory integrity guide.
- [P] https://www.riotgames.com/en/news/vanguard-security-update-motherboard — Riot, pre-boot DMA gap and VAN:Restriction, 2025-12-18.
- [P] https://kb.cert.org/vuls/id/382314 — CERT/CC VU#382314 (pre-boot IOMMU firmware flaw).
- [P] https://support.activision.com/articles/trusted-platform-module-and-secure-boot — Activision TPM 2.0/Secure Boot requirements, Secure Attestation Wizard v1.3.0 (2026-10-21), TPM firmware lists.
- [P] https://www.ea.com/en/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-1 — EA Javelin BF6 anticheat update (Secure Boot stats; TPM/HVCI/VBS requirements), 2025-11-28.
- [P] https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information — EA Secure Boot requirement notice for BF6 (known from search listing; not fetched).
- [P] https://www.battleye.com/support/faq/ — BattlEye FAQ (test-signing, kernel debugging, kernel modification, vulnerable drivers, kCET).
- [P] https://news.xbox.com/en-us/2025/11/14/building-a-trusted-gaming-future-how-security-powers-fair-play/ — Xbox/Windows security article on anti-cheat and platform security (via WebFetch summary), 2025-11-14.
- [S] https://support.faceit.com/hc/en-us/articles/23117181142556 — FACEIT Windows Security Requirements FAQ (403; unverified).

**Microsoft Azure Attestation**
- [P] https://learn.microsoft.com/en-us/azure/attestation/overview — MAA overview, TEE (SEV-SNP) operation, trust establishment, MST, rotation policy (2026-06-29).
- [P] https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts — TPM attestation concepts, Linux IMA support, key attestation (2026-09-24).
- [P] https://learn.microsoft.com/en-us/azure/attestation/claim-sets — incoming, outgoing and property claims.
- [P] https://learn.microsoft.com/en-us/azure/attestation/claim-rule-grammar — claim rule grammar and actions.
- [P] https://learn.microsoft.com/en-us/azure/attestation/claim-rule-functions — policy 1.2 functions (JmesPath, JsonToClaimValue, ...).
- [P] https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-sample-policies — sample TPM policies (Windows, DRTM/SMM, Linux, drivers, key attestation).
- [P] https://learn.microsoft.com/en-us/azure/attestation/basic-concepts — providers, policies, isolated signing model, tokens.
- [P] https://learn.microsoft.com/en-us/azure/attestation/author-sign-policy — policy authoring and JWS upload.
- [P] https://learn.microsoft.com/en-us/azure/attestation/azure-tpm-vbs-attestation-usage — TPM endpoint setup (no default policy; Entra identity required).
- [P] https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol — TPM/VBS attestation protocol (v1/v2 messages, TCG/IMA logs, quotes).

**Device Health Attestation**
- [P] https://learn.microsoft.com/en-us/windows/client-management/mdm/healthattestation-csp — HealthAttestation CSP; Windows 11 MAA flow and sample claims (2026-10-14).
- [P] https://learn.microsoft.com/windows-server/security/device-health-attestation — DHA on-prem server role.
- [P] https://learn.microsoft.com/intune/device-enrollment/windows/attestation — Intune Windows enrollment attestation (TPM 2.0, physical devices only).
- [S] https://mc.merill.net/message/MC1473156 — Message Center archive: Intune DHA→MAA migration (end of Q1 2027).

**Windows platform security**
- [P] https://learn.microsoft.com/en-us/windows/security/operating-system-security/system-security/secure-the-windows-10-boot-process — Secure Boot, Trusted Boot, ELAM, Measured Boot; Secured-core 3rd-party CA distrust.
- [P] https://learn.microsoft.com/en-us/windows/whats-new/windows-11-requirements — Windows 11 requirements (Secure Boot capable, TPM 2.0).
- [P] https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/tpm-recommendations — TPM types and Windows TPM requirements.
- [P] https://learn.microsoft.com/en-us/autopilot/networking-requirements — `*.microsoftaik.azure.net` AIK service; fTPM EK certificate endpoints.
- [P] https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-vbs — VBS hardware requirements.
- [P] https://learn.microsoft.com/en-us/windows/security/hardware-security/enable-virtualization-based-protection-of-code-integrity — HVCI/memory integrity, `Win32_DeviceGuard` fields (2026-11-17).
- [P] https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-hvci-enablement — memory integrity default-enablement criteria.
- [P] https://techcommunity.microsoft.com/blog/windows-itpro-blog/expanding-memory-integrity-protection-across-windows-devices/4551984 — memory integrity expansion from October 2026 (2026-08-31).
- [P] https://learn.microsoft.com/en-us/windows-server/security/kernel-mode-hardware-stack-protection — kCET prerequisites (VBS+HVCI).
- [P] https://learn.microsoft.com/en-us/windows/win32/trusted-execution/vbs-enclaves — VBS enclaves for third-party apps (26100.2314+).
- [P] https://learn.microsoft.com/en-us/windows/security/hardware-security/kernel-dma-protection-for-thunderbolt — Kernel DMA Protection (2026-11-17).
- [P] https://learn.microsoft.com/en-us/windows-hardware/design/device-experiences/oem-kernel-dma-protection — OEM requirements (pre-boot DMA, DMAR/IVRS flags, "DMA Protection Disabled" PCR 7 event).
- [P] https://learn.microsoft.com/en-us/windows/security/hardware-security/how-hardware-based-root-of-trust-helps-protect-windows — System Guard overview (DRTM, SMM, FASR) (2026-11-17).
- [P] https://learn.microsoft.com/en-us/windows/security/hardware-security/system-guard-secure-launch-and-smm-protection — Configure Secure Launch (2026-11-17).
- [P] https://www.microsoft.com/en-us/security/blog/2018/04/19/introducing-windows-defender-system-guard-runtime-attestation/ — System Guard runtime attestation design (anti-cheat listed as a use case; via WebFetch).
- [P] https://learn.microsoft.com/en-us/windows/security/hardware-security/pluton/microsoft-pluton-security-processor — Pluton (chipsets, firmware servicing) (2026-11-17).
- [P] https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/appcontrol — App Control for Business / Smart App Control relationship (2026-11-17).
- [P] https://learn.microsoft.com/en-us/windows/apps/develop/smart-app-control/overview — Smart App Control.
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kernel-mode-code-signing-policy--windows-vista-and-later- — Driver signing policy (Dev Portal signing since 1607).
- [P] https://techcommunity.microsoft.com/blog/windows-itpro-blog/advancing-windows-driver-security-removing-trust-for-the-cross-signed-driver-pro/4504818 — cross-signed driver trust removal; PK/KEK-signed custom kernel signers (2026-03-26, updated 2026-10-22).
- [P] https://support.microsoft.com/topic/ecd2a78c-750c-415d-93f2-e37302ce0443 — "The Windows Driver Policy" support article (fetched; linked from the blog).
- [P] https://learn.microsoft.com/en-us/windows/security/application-security/application-control/app-control-for-business/design/microsoft-recommended-driver-block-rules — vulnerable driver blocklist (default since Windows 11 2022 update).
- [P] https://learn.microsoft.com/en-us/windows/win32/services/protecting-anti-malware-services- — PPL for anti-malware services (ELAM requirement).
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-obregistercallbacks — `ObRegisterCallbacks`.
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/ns-wdm-_ob_pre_create_handle_information — `DesiredAccess` stripping.
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntddk/nf-ntddk-pssetcreateprocessnotifyroutineex — process notify callbacks.
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntddk/nf-ntddk-pssetloadimagenotifyroutine — image-load notify callbacks.
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-cmregistercallbackex — registry callbacks.
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-exgetfirmwareenvironmentvariable — kernel UEFI variable read.
- [P] https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/wdm/nf-wdm-kdrefreshdebuggernotpresent — kernel debugger presence.
- [P] https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntquerysysteminformation — NtQSI incl. `SYSTEM_CODEINTEGRITY_INFORMATION` flags.
- [S] https://raw.githubusercontent.com/winsiderss/phnt/master/ntexapi.h — reverse-engineered `SYSTEM_INFORMATION_CLASS` names (undocumented classes).
- [P] https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log_ex — TCG log retrieval and log types.
- [P] https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log — TCG log retrieval.
- [P] https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_getdeviceinfo — TPM device info.
- [P] https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsip_submit_command — raw TPM commands.
- [P] https://learn.microsoft.com/en-us/windows/win32/api/ncrypt/nf-ncrypt-ncryptcreateclaim — platform claims (PCR quotes).
- [P] https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfirmwareenvironmentvariablew — UEFI variable read (privilege requirement).
- [P] https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-getfirmwaretype — firmware type.
- [P] https://learn.microsoft.com/en-us/powershell/module/secureboot/confirm-securebootuefi — Confirm-SecureBootUEFI.
- [P] https://learn.microsoft.com/en-us/powershell/module/secureboot/get-securebootuefi — Get-SecureBootUEFI.
- [P] https://learn.microsoft.com/en-us/windows/win32/secprov/win32-tpm — `Win32_Tpm` WMI class.
- [P] https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-isprocessorfeaturepresent — CPU feature query.
- [P] https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-setprocessmitigationpolicy — process mitigation policies.
- [P] https://techcommunity.microsoft.com/blog/windows-itpro-blog/new-security-capabilities-in-event-tracing-for-windows/3949941 — ETW security additions (context only).
- [S] https://specterops.io/blog/2023/03/15/uncovering-windows-events/ — ETW Threat-Intelligence provider; PPL requirement.
- [S] https://www.elastic.co/security-labs/blog/kernel-etw-best-etw — kernel ETW telemetry; sparse documentation; TI provider additions.

**Secure Boot CA rollover and revocation**
- [P] https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e — 2011→2023 CA table and impact (rev. 2026-05-18).
- [P] https://support.microsoft.com/en-us/help/5068008 — Secure Boot update FAQ.
- [P] https://support.microsoft.com/en-us/help/5068202 — registry keys (`AvailableUpdates` 0x5944, `UEFICA2023Status`).
- [P] https://techcommunity.microsoft.com/blog/windows-itpro-blog/act-now-secure-boot-certificates-expire-in-june-2026/4426856 — Microsoft "Act now" post on expiry (fetched; context).
- [P] https://support.microsoft.com/en-us/servicing/os/secure-boot/2026/06/secure-boot-certificate-updates-for-linux-on-azure-virtual-machines — Linux-on-Azure CA update guidance (firmware before shim; fwupd).
- [P] https://support.microsoft.com/en-us/servicing/os/secure-boot/2025/08/windows-secure-boot-key-creation-and-management-guidance — Secure Boot key creation and management guidance (fetched; context).
- [P] https://support.microsoft.com/en-us/topic/kb5025885-how-to-manage-the-windows-boot-manager-revocations-for-secure-boot-changes-associated-with-cve-2023-24932-41a975df-beb2-40c1-99a3-b3ff139f832d — BlackLotus boot-manager revocation phases.
- [P] https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652 — Canonical: 2023-CA-signed shims, fwupd rollout, media requirements.
- [P] https://raw.githubusercontent.com/rhboot/shim/main/SBAT.md — shim SBAT design (kernel revocation limits).

**Linux kernel and ecosystem**
- [P] https://man7.org/linux/man-pages/man7/kernel_lockdown.7.html — lockdown coverage.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h — `enum lockdown_reason` (integrity vs confidentiality levels).
- [P] https://docs.kernel.org/admin-guide/module-signing.html — module signing, keyrings, enforcement.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/security/integrity/Kconfig — `.machine` keyring (MOKs trusted in kernel).
- [P] https://raw.githubusercontent.com/torvalds/linux/master/security/Kconfig — upstream default `CONFIG_LSM` order.
- [P] https://docs.kernel.org/bpf/prog_lsm.html — BPF LSM programs (docs show 7.4.0-rc5).
- [P] https://docs.kernel.org/admin-guide/LSM/Yama.html — Yama `ptrace_scope`.
- [P] https://docs.kernel.org/admin-guide/LSM/ipe.html — IPE.
- [P] https://docs.kernel.org/userspace-api/landlock.html — Landlock.
- [P] https://docs.kernel.org/admin-guide/thunderbolt.html — Thunderbolt DMA protection via IOMMU.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt — `iommu.passthrough`, `iommu.strict`, `intel_iommu`, `lockdown=`, `module.sig_enforce`, `efi=disable_early_pci_dma`, `ima_policy=`, `lsm=`, `sysctl.*`.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/sysctl/kernel.rst — `kexec_load_disabled` semantics.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/sysfs-kernel-iommu_groups — IOMMU group type (DMA, DMA-FQ, identity) and runtime change.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/intel/Kconfig — upstream `INTEL_IOMMU_DEFAULT_ON` default y.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/Documentation/security/tpm/tpm_event_log.rst — UEFI TPM event log hand-over.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/ima_policy — IMA policy (`CRITICAL_DATA`, `KEY_CHECK`).
- [P] https://raw.githubusercontent.com/torvalds/linux/master/include/uapi/linux/bpf.h — BPF program signature fields in UAPI.
- [P] https://raw.githubusercontent.com/torvalds/linux/master/Makefile — mainline version 7.4-rc5.
- [P] https://man7.org/linux/man-pages/man2/process_vm_readv.2.html — ptrace access mode check for cross-process memory access.
- [P] https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/ — Linux TPM PCR registry.
- [P] https://lore.kernel.org/all/20221231091432.40365-1-mjg59@srcf.ucam.org/T/ — tpm_crb Pluton support patch (merged for 6.3).
- [P] https://lore.kernel.org/all/20230505152046.6575-1-mic@digikod.net/ — Heki RFC v1.
- [S] https://patchew.org/linux/20240503131910.307630-1-mic@digikod.net/ — Heki RFC v3 (CR pinning) mirror.
- [P] https://lore.kernel.org/all/20260901165647.3160413-1-tgopinath@linux.microsoft.com/ — LVBS for Hyper-V guests RFC (2026-09-01).
- [S] https://ratatoskr.run/linux-hyperv/2026/09/17493022/t — LVBS thread mirror (cover letter, review).
- [P] https://lore.kernel.org/all/20260811003114.30107-1-snambakam@linux.microsoft.com/ — VBS/VSM-on-KVM host series (2026-08-11).
- [S] https://ratatoskr.run/kvm/2026/08/17370331/t — VBS/VSM-on-KVM RFC v1 thread mirror (2026-08-05).
- [S] https://ratatoskr.run/lkml/2026/05/9012184/t — TrenchBoot Secure Launch v16 thread mirror (2026-05-15).
- [S] https://github.com/KSPP/linux/issues/75 — KSPP "thin self-hosting hypervisor layer" tracker with Oct 2026 status triage.
- [P] https://keylime.dev/ — Keylime remote boot attestation and runtime integrity.
- [P] https://keylime-docs.readthedocs.io/en/latest/ — Keylime documentation index (fetched; context).
- [P] https://raw.githubusercontent.com/tpm2-software/tpm2-tools/master/man/tpm2_getcap.1.md — `tpm2_getcap properties-fixed`.
- [P] https://raw.githubusercontent.com/ublue-os/akmods/main/README.md — Universal Blue kernel/kmod signing keys and MOK enrollment.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/fedora/generic/CONFIG_LSM — Fedora `CONFIG_LSM` (lockdown, yama, integrity, selinux, bpf, landlock, ipe).
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/CONFIG_BPF_LSM — `BPF_LSM=y`.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/x86/CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT — auto-lockdown under Secure Boot = y.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/CONFIG_LOCK_DOWN_KERNEL_FORCE_NONE — no forced lockdown without Secure Boot.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/CONFIG_KEXEC_SIG — signed kexec allowed.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/x86/CONFIG_INTEL_IOMMU_DEFAULT_ON — Intel IOMMU not default-on.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/fedora/generic/CONFIG_IOMMU_DEFAULT_DMA_LAZY — lazy DMA translation default.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/CONFIG_EFI_DISABLE_PCI_DMA — not set.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/CONFIG_INTEGRITY_MACHINE_KEYRING — `.machine` keyring = y.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/CONFIG_MODULE_SIG_FORCE — not set.
- [P] https://gitlab.com/cki-project/kernel-ark/-/raw/os-build/redhat/configs/common/generic/CONFIG_IMA — IMA = y (plus `CONFIG_IMA_ARCH_POLICY=y`).
