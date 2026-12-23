# TGOS Research Report — legitimate anti-cheat platform integrity on Linux

| | |
|---|---|
| Document | `docs/research-report.md`, version 1; statements about TGOS updated 2026-12-11 for release 0.1.7 |
| Compiled | 2026-12-02. Research cut-off 2026-12-01; fact-check re-fetches of primary sources on 2026-12-01 and 2026-12-02; Epic's beta post, player guide and launcher FAQ read on 2026-12-03 ([notes][Epic-beta]) |
| Inputs | Nine research notes ([R1]–[R9]), 72 fact-check verdicts (53 confirmed, 19 partially correct, none refuted), Epic's EAC Linux v2 post ([Epic]) |
| Companion | [requirements-matrix.md][matrix] — 89 requirement rows with categories, defaults, TGOS plan and exact verification evidence |
| Status labels | **[virtual]** = TGOS lab result on OVMF + swtpm; **[physical]** = real hardware. Research facts are not lab results. |

All statements are paraphrased from the cited sources. Where a fact-check corrected a research note, the corrected version is used (see §7).

---

## 1. Executive summary

1. **EAC Linux v2 is the first attestation-based route for Linux in competitive gaming.** Epic's post of 2026-10-14 asks for eight things: a kernel and modules signed with well-known keys, TPM 2.0, Secure Boot using only well-known keys, measured-boot measurements, an IOMMU without passthrough (non-handhelds), kernel lockdown in integrity mode and kexec disabled — both *explicitly at boot* — and an active BPF LSM. Instead of a kernel module, Epic uses a systemd service that runs only during protected play, plus eBPF programs. That post remains the only definition of the requirements: there is no developer documentation, evidence format or public key repository. Since 2026-12-02 v2 is live with Fortnite on Linux in beta; requirements and key list did not change *(fact-check)*. Epic's player guide now names the kernel parameters per distribution. For Bazzite these are `lockdown=integrity iommu.passthrough=0 intel_iommu=on sysctl.kernel.kexec_load_disabled=1` ([notes][Epic-beta]).
2. **TGOS can meet all eight using only keys Epic already lists.** No evaluated distribution meets all eight out of the box. Every one leaves kexec enabled; Fedora and Ubuntu apply lockdown only implicitly under Secure Boot; Bazzite's OGC kernel does not lock down at all without `lockdown=integrity`; Fedora and Bazzite leave Intel VT-d off; Ubuntu 26.04's launch kernel lacked an active BPF LSM, which current updates fix *(fact-check)*. Every gap closes with measured kernel parameters on an unmodified, distro-signed boot chain.
3. **The design rule that follows: put every setting on the measured command line.** Lockdown, kexec, IOMMU mode and the LSM list are runtime kernel state. A remote verifier can see them only through the measured kernel command line (GRUB extends it into PCR 8) plus knowledge of the signed kernel's defaults. CachyOS's EAC kernel build states that EAC checks exactly these tokens — a CachyOS claim, not Epic's. The measured line proves what was requested. Whether the IOMMU hardware is active or the kernel was built with the BPF LSM is not measured ([threat-model.md](threat-model.md) R14).
4. **Kernel-source findings change what "compliant" means.** `kexec_file_load` falls back to the UEFI-db (platform) keyring, so kexec must be off whenever users may add their own db keys. Fedora, Ubuntu and Debian kernels also trust db keys for *module* signatures through a downstream patch, which makes Epic's advice to put custom keys in db unsafe on those kernels (the OGC kernel lacks the patch). Intel's firmware "platform opt-in" turns VT-d on but in identity mode for internal devices. Root can switch an unbound IOMMU group to identity at runtime with no lockdown check. Integrity lockdown leaves `/proc/kcore`, kprobes, tracefs, BPF reads of other processes' memory and `fmod_ret` on `security_*` functions open. A BPF LSM that is not in the active LSM list accepts programs silently and never runs them.
5. **Lab status (TGOS evidence, not research).** TGOS 0.1.7, the Bazzite-based image, reaches `met_on_virtual_tpm` in Protected Gaming Mode, locally and through remote attestation **[virtual]** (DEVELOPMENT.md E-057, [judgement](../evidence/M5/0.1.7/iso/judged-install.txt)). That verdict counts the twelve checks of Epic's requirements, the integrity of the measured command line (K-6) and TGOS's runtime enforcement (PM-2; D-009). Intel PTT endorsement-key chains were verified on the development host **[physical]**, EK provenance only (E-015). On the same PC, under Windows, TGOS's replay of the firmware's log equals the TPM's values in PCR 0 to 14 **[physical]** (E-053). TGOS 0.1.7 was then installed on that PC, next to Windows. In one start it reaches `met` there, in the local check after the login and in an attestation signed by the Intel PTT, with the verifier on the same PC **[physical]** (E-064, [record](../evidence/physical/first-start-2026-12-10.md)). Not shown on physical hardware: any other PC, and every test that needs a restart.
6. **The other big anti-cheats are Windows-only and rising.** RICOCHET attests TPM/Secure Boot through Microsoft Azure Attestation with Windows-only client APIs; Vanguard asks for TPM, Secure Boot, HVCI/VBS and IOMMU, and its on-demand mode depends on a Windows 11 25H2 driver-attestation feature; FACEIT mandates TPM + Secure Boot and enforces IOMMU + VBS in waves; EA enforces TPM strictly for Battlefield 6 and lists HVCI/VBS. BattlEye runs on Linux only in user space and only for titles whose publishers enable it — the biggest ones have not. Microsoft is turning eight protections into one attestable Windows signal and auto-enabling memory integrity, widening the gap.
7. **Three structural Linux gaps remain.** There is no hypervisor-enforced kernel integrity on bare-metal Linux (Heki stalled; LVBS and VBS-on-KVM are guest-only RFCs); no routine revocation of vulnerable *signed* kernels (SBAT cannot revoke a kernel that carries no SBAT data); and no typed security-configuration events in measured boot. Physical attacks — discrete-TPM reset and replay, an external TPM on a cheap bus bridge, relay, fTPM state extraction, firmware that misreports DMA protection — bound attestation on every OS.
8. **Vendor cooperation is unavoidable in four places** (§4): kernel interfaces (Windows drivers cannot run; vendors must ship Linux-native privileged components), platform certification (which configurations, devices and OS profiles count), signing-key recognition (Epic's list, module signers, Microsoft's 2023 CAs) and remote attestation (evidence format, EK trust, server-side admission, MAA's AIK path).
9. **Base recommendation:** a bootc image derived from Bazzite (Universal Blue), pinned by digest, keeping Fedora's shim and GRUB and the Universal-Blue-signed OGC kernel and akmods byte-for-byte, with the protected parameters shipped in `/usr/lib/bootc/kargs.d`. Hedge with a Fedora-kernel flavour; keep Ubuntu 26.04 LTS as contingency. This is conditional on Epic confirming that a non-re-signing Universal Blue derivative is covered (§5).
10. **Top risks:** Epic's verifier is a black box; Universal Blue's single long-lived signing key is held as a CI secret, and so is TGOS's own update key since 0.1.6: every installed TGOS accepts what it signs, and any workflow that someone with push rights adds could read it (threat model R8, DEVELOPMENT.md section 6); only one physical PC has run TGOS (E-064, [record](../evidence/physical/first-start-2026-12-10.md)), so other firmware may fail the strict checks (threat-model R13); the kernel and initrd are not compared with reference values, so an old, validly signed kernel is accepted (R10). Two risks of the first version are closed: `ptrace_scope=2` breaks Wine's cross-process memory, so TGOS ships scope 1 (D-006), and the development verifier rejects boot events appended after boot (E-018, D-007).

---

## 2. Key findings by topic

### 2.1 EAC Linux v2 — [R1]

- **What Epic published.** The eight requirements, nine well-known key owners (Canonical, Fedora, Universal Blue, Debian, openSUSE, SUSE Linux Enterprise, Rocky, Microsoft UEFI CA, AlmaLinux), a contact address for distributions (linux-gaming@epicgames.com), a promise to open-source the list, and an FAQ: a separate boot entry for protected games is fine; the well-known-key rule applies only to the protected boot session; custom keys belong in db because every MOK is usually trusted for modules; an unmet requirement shows an error, not a ban; server data is used too.
- **Enforcement point.** EOS SDK 1.19.2.1 added a client "system requirement status" call whose results Epic says are for UI only; secure enforcement is server verification by remote attestation, sold as a paid advanced service, and since 1.20.0.3 enterprise customers can require Secure Boot and similar to join protected sessions *(fact-check)*. Whether Linux v2 enforcement needs the paid tier is not stated.
- **Two classes of requirement.** Firmware and boot-loader measurements make TPM, Secure Boot authorities (PCR 7), MOKs (PCR 14), boot binaries (PCR 4) and the command line (PCR 8/9/11/12) remotely provable. Lockdown, kexec, IOMMU passthrough and BPF LSM are provable remotely only through the measured command line.
- **Ecosystem.** Universal Blue says Epic accepted its key. CachyOS shipped a db-CA-signed EAC kernel and implies Epic trusts its key, but the CA is not on the public list *(fact-check)*. Fedora's project leader expects stock Fedora to be a few kernel arguments from compliance and expects MOK-signed NVIDIA modules to be a problem; RPM Fusion declined to provide pre-signed NVIDIA modules. Matthew Garrett outlined two cheap bypasses (discrete-TPM reset with log replay; external TPM).
- **Pre-v2 history.** EAC supported native Linux since 2014 and Wine/Proton since 2021, per title, user-mode only, with no kernel attestation — which is why many titles never enabled it.

### 2.2 RICOCHET, BattlEye and other vendors — [R2]

- **RICOCHET** combines a session-only kernel driver with server-side detection (ML, DMA-cheat detection, server culling). Its TPM 2.0 + Secure Boot gate is verified through MAA; Modern Warfare 4 and Warzone allow no online play without both, Black Ops 7 restricts modes and may pool players separately *(fact-check)*. No Linux statement exists.
- **BattlEye** uses the BEDaisy driver on Windows; on Linux it runs only through Valve's Proton BattlEye Runtime and only for titles the developer has had configured. Rainbow Six Siege, Destiny 2, Marathon and GTA V Enhanced are rated Unsupported by Valve with the token for a missing anti-cheat configuration *(fact-check)*. No statement on attestation was found.
- **Vanguard, FACEIT, Javelin** have no Linux clients. Vanguard may require TPM, Secure Boot, HVCI/VBS and IOMMU and applies stricter requirements to suspicious or high-ranked accounts; its on-demand mode exists because Windows 11 25H2 measures every driver loaded after boot into the TPM *(fact-check)*. FACEIT's attestation can fail on dual-boot PCs with self-signed or DBX-revoked loaders, while standard Ubuntu/Fedora loaders are generally permitted *(fact-check)*.
- **Convergence.** TPM 2.0 + Secure Boot is near-universal; remote attestation, IOMMU and VBS/HVCI are spreading, enforced first for ranked or suspicious players. Microsoft's "Windows baseline protection" (preview 2026-11-17) turns eight protections into one yes/no signal with an attestation token *(fact-check)*.
- **What Linux would have to prove beyond EAC v2:** HVCI-class kernel integrity, revocation of signed-but-vulnerable modules, debugger off, a version floor, a bare-metal TPM with a manufacturer EK certificate, sound firmware.

### 2.3 Wine/Proton and anti-cheat — [R7]

- **Injection mechanism.** Valve's Wine fork adds the vendor runtimes to Wine's DLL search path through `PROTON_EAC_RUNTIME` and `PROTON_BATTLEYE_RUNTIME` *(fact-check)*. Heroic reuses the mechanism with third-party Lutris-hosted copies whose redistribution status is unknown.
- **Kernel anti-cheat cannot work in Wine.** Drivers load into the user-mode `winedevice` process; `ObRegisterCallbacks` succeeds with a dummy handle and never calls back; notify routines are stubs; `MmCopyVirtualMemory` is unimplemented *(fact-check)*.
- **Platform-state APIs.** Wine 11.23 hard-codes code integrity "enabled" and "no kernel debugger", does not implement the Secure Boot information class, and reports no TPM through TBS *(fact-check)*. These are compatibility stubs, not evidence. Translating Linux security state into Windows security flags would be impersonation; TGOS must not do it.
- **Containers.** Proton 11 runs in Steam Linux Runtime 4.0 (Debian 13) *(fact-check)*. pressure-vessel shares the host PID, IPC and network namespaces and `/tmp` (except `/tmp/.X11-unix`); `/run` is private but D-Bus, Wayland and PulseAudio sockets are shared; the host system bus is reachable. Flathub Steam may talk on the system bus only to UDisks2 and UPower *(fact-check)*.
- **A Wine-specific conflict.** wineserver reads and writes other Wine processes' memory with `process_vm_readv/writev`, falling back to ptrace and `/proc/<pid>/mem`, and every Wine process names wineserver as its permitted tracer *(fact-check)*. Any memory-protection policy must model wineserver explicitly.
- **Epic Games Launcher.** A native Linux preview exists (first public build 0.94.0, 2026-10-10); GamingOnLinux observed it running Windows games through a downloaded GE-Proton runtime; Ubuntu 22.04+, Fedora 43+ and Debian 12+ are supported *(fact-check)*.

### 2.4 Windows platform security and Microsoft Azure Attestation — [R3]

- **Windows stack used by anti-cheat:** boot integrity (Secure Boot, Trusted Boot, ELAM, measured boot with typed boot-manager events), kernel integrity (Microsoft-only driver signing, vulnerable-driver blocklist, cross-signed trust removal from April 2026, VBS/HVCI), runtime protection (handle-stripping callbacks, notify callbacks, PPL, ETW threat intelligence).
- **Linux has close equivalents** for boot integrity and most kernel integrity: shim Secure Boot, signed kernel and modules, lockdown, IOMMU, measured boot (firmware log, shim, GRUB, systemd-stub, IMA), BPF LSM, Yama/SELinux/Landlock/IPE.
- **Missing on Linux:** hypervisor-enforced kernel integrity, upstream DRTM (TrenchBoot unmerged), routine kernel revocation. Windows widens the gap: memory integrity is enabled on eligible existing Windows 11 devices from October 2026 *(fact-check)*.
- **MAA** checks TCG/IMA logs and AIK-signed quotes against customer policies. Its Windows claims (code integrity, test-signing, HVCI) come from Windows boot-manager events Linux never emits. Linux IMA policies are documented, but they still require a validated AIK, the TPM endpoint needs Entra authentication, and there is no documented AIK path for bare-metal Linux *(fact-check)*.

### 2.5 TPM 2.0 and measured boot — [R4]

- **Specification baseline:** TCG PC Client PFP 1.06 r52 defines PCR 0–7, the crypto-agile log and the PCR 7 order; firmware logs each db entry that verified an image only once per boot, so PCR 7 shows *which authorities*, not which binaries *(fact-check)*.
- **Where the command line appears:** GRUB PCR 8 (`kernel_cmdline:` event; the digest covers the text without the prefix) *(fact-check)*; systemd-boot PCR 12; UKI `.cmdline` in PCR 11; the kernel EFI stub's LoadOptions in PCR 9 since 6.1 *(fact-check)*.
- **MOK evidence:** shim's PCR 14 events carry only variable names, so a verifier must hash the `MokListRT` contents supplied by the OS *(fact-check)*.
- **systemd interplay:** on measured-OS boots (by default only when systemd-stub measured a UKI), systemd's os-separator extends PCRs 0–7, 9 and 12–14 and logs only to its own log *(fact-check)*. A firmware-log-only verifier would see mismatches.
- **Quotes and identity:** only restricted AKs prove TPM origin; EK certificates come from NV (discrete TPMs) or Intel/AMD online services (firmware TPMs); swtpm certificates chain to a host-local CA and must never be trusted as physical.
- **Hard limit:** an EK certificate proves that *some* genuine TPM signed a quote, not that it is the TPM in the machine running the game ([Garrett][mjg59]) *(fact-check)*.

### 2.6 Attestation prior art — [R9]

- Mature verifiers (Keylime, Intel Trust Authority, MAA, go-tpm-tools) replay the event log against the quote and apply a policy to what was measured; fixed PCR values work only in uniform clouds.
- Replay is not enough: the event type is not covered by the digest, and boot-application digests are not hashes of the event data, so a parser must reject anything unexpected *(fact-check)*.
- Keylime (latest 7.14.3) is fleet-oriented, pins firmware digests in its example policy, lacks AMD/Pluton/newer roots, uses endorsement-hierarchy AKs (unobfuscated counters) and had a critical CVE in 2026 *(fact-check)*.
- systemd 261–263 add the os-separator, optional TPM-signed reports, EK persistence when possible, and a nonce option *(fact-check)*. IETF AR4SI and EAR are drafts *(fact-check)*.
- Recommendation: a small purpose-built verifier with a strict parser, reference values from signed distro packages, a curated EK root store, results labelled as local checks, privacy-preserving defaults; Keylime as a cross-check. (TGOS chose a pure-Python verifier under decision D-004.)

### 2.7 Secure Boot chain — [R5]

- **Microsoft CA rollover:** UEFI CA 2011 expired 2026-06-27; since 2026-06-26 Microsoft returns only 2023-signed binaries *(fact-check)*. Fedora 45 and Debian ship dual-signed shims; Ubuntu's next shim is 2023-only *(fact-check)*. A verifier must accept both CAs as shim's db authority.
- **MOK trust:** since shim 15.6 MOKs are trusted unless the user opts out. Where they land depends on kernel configuration — all MOKs enter `.machine` on Ubuntu amd64 and OGC; on Fedora/RHEL/SUSE only CA MOKs do, and the rest fall back to `.platform` *(fact-check)*.
- **db keys sign modules on several distros:** Fedora, Ubuntu and Debian kernels retry module verification against `.platform` (db + non-machine MOKs) *(fact-check)*. Epic's db advice does not prevent module signing there.
- **Universal Blue key:** one self-signed leaf certificate (valid to 2124) signs Bazzite's kernel and every ublue akmod including NVIDIA; the private key comes from a GitHub Actions secret *(fact-check)*.
- **Revocation:** the newest SBAT level is in shim `main` but in no released shim; 11 legacy Microsoft-signed shims were added to dbx in June 2026 and pre-date SBAT *(fact-check)*.

### 2.8 Kernel security mechanisms — [R6]

- **Lockdown:** Fedora and Ubuntu switch to integrity automatically under Secure Boot; the OGC tree has no such hook, so Bazzite needs `lockdown=integrity` *(fact-check)*. Integrity mode leaves `/proc/kcore`, kprobes/tracefs, BPF reads of other processes' memory and `fmod_ret` on `security_*` open *(fact-check)*. This is about lockdown alone: on a protected TGOS boot root cannot open `/proc/kcore`, because TGOS removes CAP_SYS_RAWIO **[virtual]** (E-057, [log](../evidence/M7/proton-tgos-0.1.7/protected.txt)).
- **BPF LSM:** active on Fedora and Bazzite; on Ubuntu 26.04 active since the 7.0.0-42.42 update *(fact-check)*. An inactive BPF LSM accepts programs that never run.
- **kexec:** `sysctl.kernel.kexec_load_disabled=1` on the command line works (applied after all initcalls), is one-way and also blocks kdump *(fact-check)*.
- **Modules:** no distribution forces signatures by build option; under Secure Boot, lockdown and the IMA architecture policy enforce them.
- **IOMMU:** Intel off by default on Fedora/Bazzite; platform opt-in yields identity domains when an external-facing port exists *(fact-check)*; the AMD IOMMU driver identity-maps an APU's iGPU: up to Linux 7.3 as a PASID-capable device unless `amd_iommu=force_isolation` is set (TGOS sets it), since Linux 7.4 whatever that option says; not with active memory encryption (source-checked, no AMD processor in the lab); root can switch unbound groups to identity at runtime except where devices are untrusted or the driver forces DMA domains *(fact-check)*.
- **Yama:** Ubuntu 1; Fedora 45 1 unless the `yama-ptrace-enable` package (pulled in by debugging tools) is installed, as it is on Bazzite 45 (0; E-029); Fedora 43/44 0; Wine relies on `PR_SET_PTRACER` under scope 1. Signed BPF is in mainline since 6.18; the Hornet LSM was refused.

### 2.9 Distribution evaluation — [R8]

- **Universal Blue (Bazzite first)** is the strongest base: listed key that Epic accepted, NVIDIA modules signed with it, cosign-signed bootc images with rollback, an existing readiness checker.
- **Confirmed default gaps:** Bazzite lockdown `none`; Ubuntu 26.04 GA without BPF LSM (current updates fixed — *fact-check*); openSUSE defaults to IOMMU passthrough and leaves Intel VT-d off *(fact-check)*; Fedora leaves Intel VT-d off; Fedora and Debian lack a listed-key NVIDIA path *(fact-check)*.
- **CachyOS and Nobara** ship EAC kernels signed by CAs that are not on Epic's list; Nobara also enrolls local DKMS/akmods MOKs, conflicting with the FAQ. **Pop!_OS, ChimeraOS and SteamOS** need Secure Boot off *(fact-check)*.
- **Derivation path:** bootc applies `/usr/lib/bootc/kargs.d/*.toml` at install and on update, so a derived image can add the EAC parameters without re-signing anything (for BLS entries; a UKI's command line is inside the signed image) *(fact-check)*.

---

## 3. The three-way distinction

| Category | Definition | Test question | Who can fix it |
|---|---|---|---|
| **technical_incompatibility** | Cannot work on Linux/Wine as built today because of a technical difference | "Would it work if every party wanted it to, without changing the incompatible component?" — No. | The owner of the incompatible component (usually the vendor), sometimes with Valve/Wine/upstream |
| **platform_security_deficiency** | Linux or a distribution's defaults lack a security property the anti-cheat relies on | "Can OS engineering or configuration supply the property?" — Yes (or, for firmware, at least detect it). | TGOS, distributions, upstream kernel/systemd; firmware vendors |
| **publisher_authorization** | A publisher or vendor must opt in, certify, recognise keys or accept evidence | "Is the property already provable, and the blocker a decision?" — Yes. | The publisher, the anti-cheat vendor, platform owners |

The categories combine. A requirement can be a deficiency that TGOS fixes *and* need authorization (Epic must still list the key). It can also start as a deficiency and become an authorization question when Linux cannot meet it at all: HVCI is a missing platform property, but because no upstream Linux equivalent exists, the only path is for a vendor to accept a Linux profile without it.

| Example | Category | Why | Fix / owner | Matrix |
|---|---|---|---|---|
| RICOCHET, BEDaisy, Vanguard and FACEIT kernel drivers under Wine | TI | Wine hosts drivers in user mode; the callbacks they rely on are stubs | Vendor ships a Linux-native privileged component (EAC v2 model) | RIC-1, BE-1, VAN-1, FCT-1, WIN-14 |
| RICOCHET's attestation client | TI + PA | Uses Windows-only TPM/log APIs and Microsoft's AIK service; Activision owns the MAA policy | Activision ports the client and writes a Linux policy; Microsoft or Activision solves AIK issuance | RIC-3, WIN-19 |
| EAC v2 service ↔ containerised Proton game | TI (integration) + PA | `/run` is private in pressure-vessel; Flatpak/Snap confine the system bus | Epic defines the IPC; Valve/Flathub/Canonical permit it | EAC-SVC, TGOS-CTR-1 |
| Bazzite lockdown `none`; kexec enabled everywhere; Intel VT-d off on Fedora/Bazzite | PSD | Default configuration | TGOS protected parameters | EAC-5, EAC-6, EAC-7 |
| Lockdown only implicit on Fedora/Ubuntu | PSD (+ PA on interpretation) | Not visible in the measured command line | TGOS adds the explicit token; Epic confirms what it checks | EAC-6 |
| No revocation of vulnerable signed kernels | PSD (+ PA) | SBAT cannot revoke kernels without SBAT data | TGOS digest deny-list; vendors must consume it | TGOS-REV-1, WIN-6 |
| No hypervisor-enforced kernel integrity | PSD in substance → PA in practice | No upstream bare-metal equivalent | Vendors accept a Linux profile without HVCI, or wait for upstream | WIN-7, WIN-8, VAN-2 |
| Pre-boot DMA firmware flaws; fTPM firmware bugs | PSD (firmware) | OS cannot fix firmware; can only detect and warn | Firmware vendors; TGOS preflight | VAN-3, RIC-4, TGOS-FW-1 |
| NVIDIA on Fedora signed with a local MOK | PSD + PA | No organisation-signed build pipeline; which signers Epic accepts | TGOS uses Universal Blue's signed akmods | EAC-1 |
| CachyOS/Nobara EAC CAs not on Epic's list | PA | The technical setup is complete; listing is Epic's decision | Epic | EAC-KEYS |
| BattlEye titles not enabled for Proton | PA | Per-title configuration requested by the developer | Publishers | BE-4 |
| For Honor (2026) and Apex (2024) Linux blocks | PA | Publisher withdrew support | Publishers | UBI-2, EA-2 |
| Steam Deck | TI (firmware) + PA | No Secure Boot keys enrolled; Epic and Valve must agree | Valve, Epic | EAC-PLAT, TGOS-HH-1 |

---

## 4. Where anti-cheat vendor cooperation is required

### 4.1 Kernel interfaces

- **Windows drivers do not port.** Every Windows kernel anti-cheat needs a Linux-native privileged design from its vendor. EAC v2's model — a root systemd service loading BPF LSM programs — is the template; TGOS's job is to make that model work reliably (BPF LSM active, lockdown, IOMMU, measured configuration).
- **Specific integration points the vendor must own or agree:**
  - BPF LSM programs must carry a GPL-compatible licence and need CAP_BPF + CAP_PERFMON (or CAP_SYS_ADMIN) and BTF ([R6] R6-15).
  - Policing other root BPF users (`fmod_ret` on `security_*`, `freplace`, kprobes, `/proc/kcore`) while the game runs. If TGOS adds a baseline policy (TGOS-BPF-1), it must allowlist the vendor's service; done without coordination it could block the anti-cheat itself.
  - Runtime IOMMU downgrade monitoring (TGOS-IO-3) and detection of the service's own death (unpinned BPF links disappear with their owner).
  - **wineserver:** the vendor's memory-protection policy must treat wineserver as part of the protected game while still stopping other Windows programs in the same prefix from reading the game through it ([R7] §8 item 6). This needs vendor + Valve/CodeWeavers co-design.

### 4.2 Platform certification

- **Epic:** the criteria for listing a distribution key are unpublished (shim-review? HSM? SBAT? security-update SLA? kernel configuration?). So are the handheld definition, APU iGPU treatment, VM/ARM64 scope and whether kexec-less kernels or implicit lockdown pass. (Since 2026-12-11: the local check in Epic's launcher does not accept implicit lockdown, [E-068](../evidence/M7/eac/launcher-check/README.md). What decides when a game starts is still unknown.)
- **Other vendors:** support lists name Windows versions only. A Linux profile would need certifying as a platform — and, for HVCI-requiring vendors, a decision to accept its absence.

### 4.3 Signing-key recognition

- **Epic's list names owners, not certificates**, so tooling must match by key (TGOS's `data/wellknown-keys/index.json` reconstructs it). Open points: which Universal Blue certificates are listed; whether "Microsoft UEFI CA" covers the 2023 CA and the separate Option ROM CA; whether Canonical's built-in NVIDIA module key counts; whether a derivative that re-signs nothing is covered.
- **TGOS strategy:** own no key in the protected chain (TGOS-KEY-1). Any TGOS kernel patch would force a TGOS key and a listing request. Since 0.1.6 TGOS has two keys of its own (one is a spare), for update images only. They are not in the boot chain: kernel, shim, GRUB and modules are unchanged from Bazzite ([check](../evidence/M4/0.1.7/desktop/judged.txt)), and an installed 0.1.7 has only Fedora's and Universal Blue's keys as MOKs **[virtual]** ([log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). Since 2026-12-10 the images on GitHub are public ([record](../evidence/M4/0.1.6/github-publish.txt), last section), and since 11:23 CST that day `stable` is 0.1.7 ([record](../evidence/M4/0.1.7/github-publish.txt)). A real update from GitHub's registry, 0.1.5 to 0.1.6 by command, passed 30 checks: 0.1.5 does not know TGOS's keys, so that one download was protected by HTTPS only; afterwards 0.1.6 follows `stable` under its signature rule, and a signature that matches no key of the PC is refused **[virtual]** ([log](../evidence/M5/0.1.6/github-update.txt)). Then a 0.1.6 installed from its lab ISO found 0.1.7 by itself, with no switch: its daily update service loaded 0.1.7 from GitHub under the signature rule, and after the restart 0.1.7 runs and follows `stable`; 33 checks passed **[virtual]** ([log](../evidence/M5/0.1.7/github-update.txt)). The lab started that service over ssh at once, not at 04:00 by its timer, and gave no other command for that update. The NVIDIA image of 0.1.7 was loaded from GitHub with `ujust tgos-updates nvidia` in the same VM, which has no NVIDIA card ([log](../evidence/M5/0.1.7/github-nvidia.txt)). On the one physical PC, which follows `stable` under the signature rule, the updater app asked GitHub, accepted the signed image and found the version that already runs **[physical]** ([record](../evidence/physical/first-start-2026-12-10.md), E-064). Not shown yet: the timer itself, an NVIDIA GPU, a version taken back on GitHub, and a change of version on a physical PC; DEVELOPMENT.md section 5a says where the publication stands.
- **FACEIT** effectively certifies "standard" distribution loaders on dual-boot PCs; keeping the Microsoft → Fedora chain current protects Windows players (TGOS-DUAL-1).

### 4.4 Remote attestation

- **Epic** has not published its evidence format: PCR selection and bank, accepted EK roots (discrete TPM, AMD fTPM, Intel PTT, Pluton), AK provenance, nonce and session binding, which logs it consumes (firmware only, systemd's log, IMA), what is uploaded and how long it is kept.
- **MAA-based vendors** need an AIK certificate MAA will validate for bare-metal Linux clients, a vendor backend (Entra authentication), and a Linux policy; the Windows-derived claims cannot be produced and must not be faked.
- **Privacy:** vendors use the EK as a hardware ban identifier; privacy-preserving designs (per-relying-party keys, privacy CA) need vendor acceptance (TGOS-PRIV-1).

### 4.5 Precise blockers

| # | Blocker | Owner | What TGOS already has | What is needed | If unresolved |
|---|---|---|---|---|---|
| B1 | Is a non-re-signing Universal Blue derivative covered by the "Universal Blue" entry? Which UB certificates are listed? | Epic (+ Universal Blue) | Byte-for-byte Microsoft → Fedora shim/GRUB → ublue kernel/akmods; SPKI-pinned list | Written confirmation, or the listing criteria and process | TGOS must apply for its own listing with unknown criteria |
| B2 | Verifier semantics: PCRs/bank, EK roots, AK provenance, nonce binding, logs consumed, exact command-line tokens, implicit lockdown, confidentiality, kexec-less kernels, 2023/Option ROM CAs, lazy IOMMU, APU identity group, handheld test | Epic | Every setting on the measured command line (GRUB/PCR 8); GRUB path avoids systemd PCR 0–7 extends | Published spec, or answers plus a conformance test or test title | False failures; design choices (UKI, systemd measurements) may be rejected late |
| B3 | Service packaging, update and IPC on immutable SELinux systems with containerised Proton; allowlisting with a TGOS baseline BPF policy; wineserver handling | Epic (+ Valve, Flathub, Canonical) | Epic's service 0.1.7 installs on TGOS 0.1.0 as a systemd-sysext and starts in Protected Gaming Mode **[virtual]** (E-031; not repeated on later TGOS versions); native Steam (shared namespaces, system bus visible) | Service needs during a protected game session (not testable in the lab), update path, IPC; Flathub `--system-talk-name`; snapd interface | Service fails to reach or protect the game on some setups |
| B4 | Commercial and per-title enablement: is Linux v2 server attestation available to all EAC titles or only the paid tier? Which titles opt in? | Epic, publishers | — | Public policy; developer adoption | Few titles enforce or enable v2 |
| B5 | Universal Blue key custody, rotation and revocation (one leaf key valid to 2124, held as a GitHub Actions secret; MOK rotation needs console interaction) | Universal Blue | Nothing built. The proposed hedge is a Fedora-kernel flavour that also carries Fedora's signature (§5) | Hardware-backed key, rotation/revocation plan | A compromise could get the key delisted and strand TGOS users |
| B6 | Per-title BattlEye Proton enablement; any BattlEye Linux-native privileged component or attestation | Publishers; BattlEye | Native Steam in the image. Direct3D test programs pass under GE-Proton in the Steam Linux Runtime container **[virtual]** (E-057); the BattlEye runtime was not run ([performance.md](performance.md) §5) | Publisher requests; vendor design | Major BattlEye titles remain unavailable |
| B7 | Linux client, MAA Linux policy and AIK path for bare-metal Linux | Activision, Microsoft | TCG + IMA evidence capability; EK chain validation | Port, policy, AIK service or tenant trust root | Call of Duty remains unavailable |
| B8 | Linux clients and acceptance of a profile without VBS/HVCI | Riot, FACEIT, EA | Measured lockdown, signed modules, strict IOMMU; planned IMA and deny-list | Vendor risk decision (waiver profile) | Titles remain unavailable — structural gap |
| B9 | Steam runtime provisioning outside Steam, `/run` sharing if needed, Steam Deck/Machine Secure Boot keys | Valve | Native Steam in the image | Valve decisions | Deck/Machine unsupported; IPC limits |
| B10 | 2023 CA deployment to Linux-only machines (KEK updates must be signed by the OEM's PK); AIK certification for Linux | Microsoft, OEMs | fwupd/LVFS path | OEM-signed KEK payloads on LVFS | Future 2023-only shims fail on old dbs |

### 4.6 Proposed integration architectures

**A. EAC Linux v2 on TGOS (the path that exists now).**

```
Firmware: Secure Boot on, TPM 2.0, IOMMU on
  Microsoft UEFI CA ─▶ Fedora shim ─▶ Fedora GRUB (tpm module) ─▶ Universal-Blue-signed OGC kernel
     PCR 7: SecureBoot + authorities   PCR 14: MokList   PCR 4: binaries
     PCR 8: kernel_cmdline = protected tokens + tgos.mode=protected
Kernel (Protected Gaming Mode): lockdown=integrity, kexec disabled, IOMMU translated + strict,
     BPF LSM active, only ublue/in-tree signed modules
Game (Windows build) in Proton / pressure-vessel
  └─ EAC Linux client module (PROTON_EAC_RUNTIME) ─▶ host EAC systemd service (IPC: Epic's choice)
        └─ BPF LSM programs: deny other processes' access to game memory, monitor loads
EAC service ─▶ Epic backend: TPM quote + firmware event log + MokListRT (+ nonce)
        └─ well-known key list + policy ─▶ game server admits or refuses the session
TGOS side: preflight (`tgos status`), development verifier (labelled, never "vendor accepted"),
           baseline BPF policy that allowlists the EAC service (planned)
```

TGOS supplies the measured, compliant platform and honest self-checks; Epic supplies the service, the evidence protocol and the decision. Residual risks: relay, physical TPM attacks, kernel exploits (no HVCI), userspace tampering before the service starts.

**B. Vendor-neutral protected-game facility and "TGOS baseline" evidence (for BattlEye and similar vendors).**

- A versioned TGOS posture ("baseline vN"): a fixed criteria set (Section A + selected Section D rows) with a yes/no answer and the list of missing items, modelled on Windows baseline protection.
- An evidence bundle any vendor can verify itself: nonce-bound SHA-256 quote over PCRs 0–9 and 11–14 (plus 10 if IMA is enabled), the firmware event log, systemd's log if present, raw `MokListRT`, EK certificate chain and AK activation, and the IDs of TGOS's signed reference values.
- A protected-process facility: a TGOS-maintained BPF LSM policy that, for a designated set of game PIDs, denies ptrace, `process_vm_*`, `/proc/<pid>/mem`, `pidfd_getfd`, perf and foreign BPF access, with an explicit wineserver rule. Its policy digest would be measured (TGOS-MB-4) so a vendor can verify it is in force.
- Trade-off: vendors would be trusting TGOS-maintained protection, which some will reject; it is a starting point for vendors that do not want to write eBPF, not a substitute for their own detection. Value depends entirely on vendor uptake.

**C. MAA-mediated path for RICOCHET-style vendors.**

- A vendor Linux client gathers a quote, the TCG log and an IMA log and sends them to the vendor backend, which calls MAA's TPM endpoint (protocol v2 accepts TCG and IMA logs).
- A vendor-authored Linux policy derives claims: Secure Boot and keys from PCR 7, kernel version and built-in keys from IMA, and — by inference from MAA policy 1.2's access to parsed events — command-line tokens.
- Blocker: `aikValidated`. Options are Microsoft certifying Linux AIKs, a tenant-configured trust root, or the vendor verifying EK certificates directly (MakeCredential/ActivateCredential) instead of relying on MAA's AIK claim.

**D. Profile for vendors that require HVCI/VBS.**

- A risk-tiered "Linux profile" a vendor could accept instead of HVCI: measured lockdown integrity, enforced module signatures from listed keys only, a kernel digest deny-list (TGOS-REV-1), runtime module measurement via IMA (TGOS-IMA-1), the baseline BPF policy, strict IOMMU, and an fTPM preference for high-risk tiers.
- With an explicit residual-risk statement: a kernel exploit can disable these protections, which VTL1 would survive on Windows. This is a vendor risk decision (publisher authorization); upstream hypervisor-enforced integrity for bare metal does not exist.

---

## 5. Base-distribution recommendation inputs

| Candidate | Key on Epic's list | Gaps vs EAC v2 by default | NVIDIA with a listed key | Image-based updates + rollback | Gaming curation | Main risks | Verdict |
|---|---|---|---|---|---|---|---|
| **Bazzite 45** (Universal Blue, OGC kernel) | Yes — accepted per Bazzite 45 | Lockdown `none`; kexec on; Intel VT-d off; MOK enrolment needed | Yes (ublue akmods) | Yes — cosign-signed bootc/rpm-ostree, 90-day rollback | Best (gamescope, HDR/VRR, handhelds) | One CI-held leaf key; OGC configuration drift (lockdown already dropped from `CONFIG_LSM`); handheld lockdown conflict | **Primary** |
| Bluefin / Aurora (Fedora kernel + ublue signature) | Yes (Fedora + Universal Blue) | Lockdown implicit; kexec on; Intel VT-d off | Yes (ublue akmods; ublue MOK required) | Yes | General desktop | Some images miss the MOK enrolment step for kmods | **Hedge-flavour basis** |
| Fedora 45 Workstation / Atomic | Yes | Lockdown implicit; kexec on; Intel VT-d off | **No** (Fedora ships none; RPM Fusion uses a local MOK) | Atomic only | Low | NVIDIA gap; db keys trusted for modules | Not primary |
| Ubuntu 26.04 LTS | Yes | Lockdown implicit; kexec on; launch kernel lacked BPF LSM (current updates have it) | Yes (Canonical-signed modules; Epic unconfirmed) | No | Low | No atomic delivery; 2023-only shim coming; db keys trusted for modules | **Contingency** |
| openSUSE Tumbleweed / Aeon / Kalpa | Yes | IOMMU passthrough default and Intel VT-d off; kexec on | Probably (signed KMPs; CA unverified) | Aeon/Kalpa (Aeon still a release candidate) | Low | — | Viable alternative |
| Debian 13 | Yes | Lockdown implicit; kexec on; Intel IOMMU on except the integrated GPU | **No** (DKMS local MOK) | No | Low | Older stack | Not recommended |
| CachyOS / Nobara (EAC entries) | **No** | None inside the EAC entry | Own (unlisted) CA | Partial | High | Listing; Nobara's local-MOK model conflicts with the FAQ | Blocked |
| Pop!_OS 26.04, ChimeraOS, SteamOS | **No** (Secure Boot off) | — | — | ChimeraOS/SteamOS image-based | High | Secure Boot unsupported | Not viable |

**Recommendation** (consistent with decision D-002 in DEVELOPMENT.md): a bootc image `FROM ghcr.io/ublue-os/bazzite*` pinned by digest and cosign-verified, keeping shim, GRUB, kernel and kmods byte-for-byte; protected parameters in `/usr/lib/bootc/kargs.d`; Protected Gaming Mode as the default entry and a measured General entry for everything else.

**Trade-offs to weigh:**
- *Inherit vs own the kernel:* inheriting avoids any boot-chain key and listing request but ties TGOS to OGC's configuration choices (e.g. no auto-lockdown, `lockdown` absent from `CONFIG_LSM`) — TGOS must re-check every kernel update (protected-gaming-mode.md §7). The Fedora-kernel hedge gains auto-lockdown and a second listed signature but loses OGC's gaming patches.
- *GRUB + kargs.d vs signed UKIs:* kargs.d works because BLS command lines are measured but not signed; a UKI would make the command line tamper-proof but needs a signing key on Epic's list, and triggers systemd's PCR 0–7 extends.
- *NVIDIA:* only ublue-built signed kmods qualify; new and beta drivers may lag.
- *Handhelds:* lockdown breaks ryzenadj-style TDP control; Bazzite holds off lockdown on handhelds.
- *Dependence:* Universal Blue's key custody (B5) is a single point of failure for both the kernel and NVIDIA.

**Conditions:** (1) Epic confirms coverage of a non-re-signing derivative (B1) — otherwise TGOS needs its own listing; (2) continuous checks for OGC configuration drift (`SECURITY_LOCKDOWN_LSM_EARLY`, `CONFIG_LSM` with `bpf`); (3) a handheld profile decision (TGOS-HH-1); (4) `ptrace_scope=1`, chosen after a Wine test (D-006), confirmed with real Proton titles (TGOS-K-9).

---

## 6. Open questions

### 6.1 For Epic (linux-gaming@epicgames.com), in priority order

1. Does a derived image that ships an upstream-signed shim, boot loader, kernel and modules unchanged (Universal Blue) qualify under that owner's entry? Is any OS-identity check made, or only key checks? Which Universal Blue certificates are listed?
2. What exactly is checked for lockdown, kexec, IOMMU and LSM: exact command-line tokens, or also implicit Secure Boot lockdown, build-time configuration, or a kernel built without kexec? Is confidentiality mode acceptable? Must `lsm=` list `lockdown` and `bpf`? *(2026-12-11, for the local check in Epic's launcher only: it wants the tokens; implicit lockdown, confidentiality and kexec switched off at run time do not pass; an `lsm=` list without `bpf` fails. [E-068](../evidence/M7/eac/launcher-check/README.md))*
3. Attestation format: which PCRs and banks are quoted; which EK root CAs are accepted (discrete TPM, AMD fTPM, Intel PTT, Pluton); how the AK is provisioned; how freshness and session binding work; which logs are consumed (firmware log only, systemd's log, IMA); are systemd's os-separator and phase extensions tolerated?
4. Are Microsoft UEFI CA 2023 and Microsoft Option ROM UEFI CA 2023 authorities in PCR 7 accepted?
5. Module signers: are in-kernel ephemeral keys and embedded per-build certificates fine; which NVIDIA signers are acceptable (distro build key, Canonical's module key, NVIDIA's own)?
6. How is "handheld" determined; how are handhelds with USB4/OCuLink treated; is lazy invalidation (DMA-FQ) acceptable; is an identity-mapped AMD APU iGPU group acceptable; does the agent watch runtime IOMMU group changes; is firmware pre-boot DMA protection required?
7. Service integration: package format, install path and self-update signing; SELinux permissions; support for image-based systems; IPC between the in-container client module and the host service; support for Flatpak and Snap Steam; Proton/GE-Proton coverage; how wineserver is treated.
8. Listing process for new distributions: criteria (shim-review, HSM, SBAT, update SLA, kernel configuration), accepted key forms (db CA, shim vendor certificate, MOK), submission format, turnaround, revocation, and when the open-source list appears.
9. Is Linux v2 server-side attestation available to all EAC titles or only the paid tier? What data (EK certificate, event logs, command line) is uploaded and retained; what TPM-level ban policy applies?
10. Does Epic know that Fedora, Ubuntu and Debian kernels trust db certificates for module signatures, so the FAQ's "custom keys in db" advice does not stop user-signed modules there?
11. Are VMs ever supported? What happens on bare metal with KVM loaded but unused? Steam Deck and Steam Machine plans?
12. Can TGOS get pre-release builds, a test title or a conformance test, and a contact for requirement changes? Now that the Fortnite beta is live, what changed in the client?

### 6.2 For Universal Blue / Open Gaming Collective

- Key custody: plans for hardware-backed signing, rotation and revocation of the 2024 key; incident response if the CI secret leaks.
- Will OGC restore a lockdown-on-Secure-Boot path or keep `lockdown` out of `CONFIG_LSM`? Will ryzenadj be replaced by an in-kernel TDP interface?
- Will Universal Blue publish measured-boot reference values (Authenticode digests) for each image?

### 6.3 For Valve, Flathub and Canonical

- How should host anti-cheat services reach games inside pressure-vessel, Flatpak and Snap (a shared `/run` socket, system-bus names, a snapd interface)?
- Secure Boot keys and measured-boot support for Steam Deck, Steam Machine and SteamOS PC installs.
- Contents, app IDs and redistribution terms of the EAC and BattlEye Proton runtimes.

### 6.4 For BattlEye and publishers

- Any attestation-based Linux mode comparable to EAC v2? Would a vendor-neutral protected-process facility (§4.6 B) be usable?
- Per-title Proton enablement for Rainbow Six Siege, Destiny 2, Marathon, GTA V Enhanced, PUBG and Escape from Tarkov.

### 6.5 For Activision and Microsoft

- Would Activision run a Linux MAA policy, and can a bare-metal Linux client obtain an AIK certificate that MAA validates (Microsoft's AIK service or a tenant trust root)?
- Will Microsoft deliver OEM-signed KEK updates for Linux-only machines through LVFS?

### 6.6 For Riot, FACEIT and EA

- Would a Linux profile without VBS/HVCI but with measured lockdown, enforced signatures, kernel deny-lists, IMA module measurement and strict IOMMU (§4.6 D) ever be acceptable, and for which risk tiers?
- How should EK-based hardware bans coexist with privacy-preserving attestation?

### 6.7 Internal questions for the TGOS lab

- Does the IMA architecture policy under Secure Boot measure module loads on Ubuntu too? (Fedora 45 and the Bazzite kernel: yes, see below.)
- Can a root `fmod_ret` program on `security_locked_down` override lockdown on Fedora 7.3.7 with `lockdown=integrity`?
- Does Ubuntu's GRUB measure by default?

Answered since the first version:

- `ptrace_scope=2` breaks Wine's cross-process memory access, so TGOS ships scope 1 (D-006, [performance.md](performance.md) F1).
- The Bazzite kernel refuses unsigned modules under Secure Boot even without TGOS's parameters: `sig_enforce` is `Y` and an unsigned module is rejected, both on stock Bazzite ([log](../evidence/M5/0.1.7/leave.txt)) and in TGOS's General mode ([probe](../evidence/M6/tgos-dev-0.1.7/N-08b/enforcement-probe.json)) **[virtual]**.
- The verifier rejects duplicate `kernel_cmdline:` and MOK events (threat-model R1, E-018).
- Under Secure Boot, the IMA lists of Fedora 45 and of both TGOS modes contain the loaded kernel modules, as R6 says **[virtual]** (matrix row TGOS-IMA-1).
- Fedora's GRUB boots the kernel via EFI handover on the one physical PC that has run TGOS: the kernel is in PCR 4 once, and PCR 9 holds no command line from the kernel's EFI stub **[physical]** ([result](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json), MB-2; E-064).

---

## 7. Corrections made by fact-checking

72 research claims were re-checked against primary sources: 53 confirmed, 19 partially correct, none refuted. The corrected statements below are what the matrix uses.

| # | Topic | What the research said | Corrected statement | Matrix rows |
|---|---|---|---|---|
| 1 | R1 — OGC lockdown | OGC removed `lockdown` from `CONFIG_LSM`; Bazzite's checker tells users to add `lockdown=integrity` | The removal (2026-08-03) covered the Arch, Fedora and Ubuntu configs and still stands. The checker gives non-handheld users the `rpm-ostree kargs` command, but tells handheld users to hold off on lockdown | EAC-6, TGOS-HH-1 |
| 2 | R2 — RICOCHET pools | Since Season 04, failing Black Ops 7/Warzone PCs are pooled separately | True as of June 2026, but the current support article bars MW4 and Warzone non-compliant PCs from every online mode; only Black Ops 7 keeps restricted playlists and possible separate pools | RIC-2 |
| 3 | R2 — Vanguard On-Demand | Requirements exist *because* of the Runtime Driver Attestation Report | The report is what makes on-demand mode possible and mostly explains the 25H2 minimum; Secure Boot, IOMMU and VBS/HVCI are justified separately | VAN-4 |
| 4 | R2 — FACEIT | Attestation fails with self-signed, DBX-revoked or old GRUB loaders | Self-signed and DBX-revoked loaders fail; old GRUB only *may sometimes* interfere (upgrade fixes it); TPM + Secure Boot mandatory since 2025-11-25 | FCT-2, FCT-4 |
| 5 | R7 — pressure-vessel | `/tmp` shared; `/run` private except D-Bus and Wayland sockets | `/tmp` shared except `/tmp/.X11-unix`; `/run` private in general but several paths inside are shared — D-Bus session and system sockets, Wayland and PulseAudio sockets, sometimes `/run/media` and `/run/udev` | TGOS-CTR-1 |
| 6 | R7 — Epic Games Launcher | Native Linux preview released on 2026-10-14 runs games via GE-Proton | Linux builds predate the announcement (0.94.0 on 2026-10-10; Linux AppImage fix in 0.95.1 on 2026-10-13). GE-Proton use is GamingOnLinux's observation; Epic's FAQ says only that a compatibility layer may be needed. `.deb` + AppImage since 0.120.0 (2026-11-20) | — |
| 7 | R3 — VAN:Restriction | Since 2025-12-18 Vanguard blocks VALORANT on affected boards until a BIOS update | Riot announced stricter checks "for certain players"; VAN:Restriction is applied per account/HWID on suspicious signals and can include the pre-boot DMA flaw — not a blanket block; Riot was investigating Ascendant+ enforcement | VAN-3 |
| 8 | R3 — Activision wizard | The wizard flags AMD fTPM 3.*.0.* and Intel 302.12/303.12 firmware | Those versions appear in the article's separate BIOS-update guidance; the article does not say the wizard detects them. Black Ops 7 restrictions include Ranked | RIC-2, RIC-4 |
| 9 | R4 — systemd os-separator | The `systemd-pcr*` services are no-ops unless booted via systemd-stub | They run when `ConditionSecurity=measured-os` holds — true by default only after systemd-stub measured a UKI, but forceable since v261 with `systemd.tpm2_measured_os=` (or `$SYSTEMD_FORCE_MEASURE`) | EAC-4, TGOS-LOG-2 |
| 10 | R4 — CachyOS / MSI | CachyOS's tool reports that MSI's default policy leaves no authority record | The MSI "Image Execution Policy" explanation is the wiki's hedged troubleshooting diagnosis ("most likely cause"), not a tool output; the setting name varies by firmware | EAC-3, TGOS-FW-1 |
| 11 | R9 — Keylime | Push attestation and the one-shot verify endpoint were introduced in 7.14.0 | 7.14.0 shipped push attestation and the reworked API v2.5 endpoint, but an initial one-shot handler and push groundwork already shipped in 7.13.0 (2025-09-15) | — |
| 12 | R9 — systemd 262 | systemd 262 signs reports and persists an EK verified against the EK certificate | Report signing is optional (`--sign=`); the EK is created "when possible" and checked against an EK certificate only if one is available | WIN-4, TGOS-ATT-1 |
| 13 | R5 — MOK trust | With `MokListTrustedRT=1` and the machine keyring, all MOKs go to `.machine` | Depends on `INTEGRITY_CA_MACHINE_KEYRING`: unset (Ubuntu amd64, OGC) → all MOKs to `.machine`; set (Fedora/RHEL/SUSE, with `_MAX`) → only CA certificates without digitalSignature; other MOKs fall back to `.platform`, trusted for modules only via the downstream patch. The shim change was merged 2022-05-04 and first released in 15.6 | EAC-MOK, TGOS-DB-1 |
| 14 | R6 — Intel platform opt-in | Without `intel_iommu=on`, firmware opt-in forces VT-d with an identity default | Only when at least one PCI device is external-facing and VT-d was not disabled by the user or firmware; otherwise VT-d stays off | EAC-5 |
| 15 | R6 — runtime IOMMU downgrade | Root can switch any unbound group to identity except untrusted devices | Also refused when the group is empty, has a bound driver/DMA owner, or the IOMMU driver requires a different domain type (e.g. Intel units without pass-through capability) | EAC-5, TGOS-IO-3 |
| 16 | R8 — Epic page history | The post is unchanged since 2026-10-14 | Edited: AlmaLinux added and Spaleta's name fixed by 2026-10-19; on 2026-12-02 a line says EAC Linux v2 is live with Fortnite on Linux in beta. Nobara's accepted EAC kernels start at 7.3.1-202 / 6.18.60-200 | Section A, EAC-KEYS, EAC-SVC |
| 17 | R8 — Ubuntu BPF LSM | Ubuntu 26.04 LTS does not activate the BPF LSM by default | True at launch; `bpf` was appended in 7.0.0-39.39 and reached resolute-updates in 7.0.0-42.42 (2026-10-28); current 7.0.0-44.44 has it. 26.10 also has it | EAC-8 |
| 18 | R8 — openSUSE | Tumbleweed 7.3.7 and Leap 16.0 default to passthrough | Tumbleweed ships 7.3.6 (snapshot 20261130); both default to passthrough **and** leave Intel VT-d off, so `iommu.passthrough=0` and `intel_iommu=on` are both needed | (§5) |
| 19 | R8 — Fedora NVIDIA | No listed-key NVIDIA path; RPM Fusion declined | Fedora itself ships no NVIDIA driver; the RPM Fusion akmod flow signs with a local MOK; Fedora's own signature covers only nouveau (and experimental nova) | EAC-1 |

**Caveats attached to confirmed claims** (used in the matrix):
- The kexec platform-keyring fallback happens only on `-ENOKEY` and needs `CONFIG_KEXEC_SIG` with an architecture verification hook (x86 has one).
- Ubuntu's 7.0.0-39.39 kernel only reached -proposed; the first -updates kernel with `bpf` was 7.0.0-42.42.
- Microsoft's sample MAA policies re-derive several "built-in" TPM claims from boot events, so the built-in vs policy-derived split is less clean than it looks.
- Mainline lacks in-kernel TrenchBoot Secure Launch, but a DRTM launch through external tboot (Intel TXT) remains possible.
- The 11 legacy shims added to dbx in June 2026 pre-date SBAT, so dbx or PCR 4 digests — not SbatLevel — catch them.
- AR4SI -11's collected CDDL still calls tier 127 "appraisal-aborted".
- CachyOS's release implies, but does not state outright, that Epic trusts its key.
- Debian's db/MOK keyring patch was confirmed through changelogs; the patch file itself was behind a bot challenge.

---

## 8. Discrepancies and unverified items

**Internal discrepancies, with resolution status:**
- Ubuntu 26.04 BPF LSM (R1 "active", R8 "inactive", R6 "from 39.39") — **resolved** by fact-check (#17).
- Fedora MOK module trust (R6: only CA MOKs can sign modules; R5: every MOK and every db certificate can, via `.platform`) — **resolved** in R5's favour (#13 plus the confirmed downstream patch).
- Default IMA measurement of module loads (R1–R3: none; R6: the Secure Boot architecture policy measures modules and kexec kernels) — **resolved** for module loads on Fedora 45 and the Bazzite kernel, in R6's favour (§6.7, TGOS-IMA-1); Ubuntu was not tested.
- Riot's IOMMU check (R2: BIOS IOMMU setting, Kernel DMA Protection not required; R3: msinfo32 Kernel DMA Protection) — **unresolved**.
- Bazzite kernel module enforcement under Secure Boot (DEVELOPMENT.md D-002, before its correction: accepts unsigned modules; R6 + fact-check config: IMA architecture policy enforces) — **resolved** by test: unsigned modules are refused (§6.7).
- `ptrace_scope=2` in the first protected parameter set vs R6/R7 analysis that wineserver needs scope ≤ 1 — **resolved** by test: scope 1 (D-006).
- FACEIT history page (Windows 11 mandatory since November 2025) vs FAQ (Windows 10 22H2 + ESU until October 2027); DayZ Valve token vs community reports; the date Warzone moved from a casual pool to a full block.

**Not verified by the research** (the web searches ended early, or sources were blocked): official positions of Canonical, Debian, openSUSE/SUSE and Valve; BattlEye's social-media posts after 2026-10-14; AMD fTPM and Pluton EK root names (TGOS later imported roots from Microsoft's signed TrustedTpm.cab — D-005); Ubuntu's default GRUB measurement and default command line; Fedora GRUB's runtime kernel-load path on physical firmware (later seen on one PC, §6.7); OGC TPM configuration (later read on that PC: the drivers are built in, [check](../evidence/physical/first-start-2026-12-10/hw-support.txt), E-064); presence of signed-BPF fields in 7.3.x/7.0 distro kernels; the PPI operation code for PCR bank changes; whether Keylime consumes systemd's log; EGL's handling of the EAC Proton runtime; Proton runtime contents and app IDs; whether Kernel DMA Protection applies to Windows Home; exact Ubuntu `perf_event_paranoid` and Fedora `kptr_restrict` defaults.

---

## 9. Sources

Every research note ends with a full, dated source list: [R1], [R2], [R3], [R4], [R5], [R6], [R7], [R8], [R9]. Key primary sources:

- Epic: [EAC Linux v2 post][Epic]; [beta post, player guide and launcher FAQ, notes][Epic-beta]; [EOS anti-cheat interfaces][EOS-AC]; [EOS What's New][EOS-new].
- Linux kernel (mainline 7.4-rc5): [kernel parameters][kparams], [`security.h` lockdown reasons][security.h], [`kexec_file.c`][kexec_file.c], [`iommu.c`][iommu.c]; Fedora [kernel-ark configs][kernel-ark] and [module signing][ark-signing]; Ubuntu [LP #2166235][LP2166235]; OGC [commit af20a87][OGC-af20a87].
- Boot chain and measurement: [shim README.tpm][shim-tpm], [SbatLevel list][SbatLevel], [UAPI.7 PCR registry][UAPI7], [systemd NEWS][systemd-NEWS], [go-attestation disclosure][ga-disclosure], [Microsoft CA expiry KB][MS-CA].
- Ecosystem: [Bazzite 45][Bazzite-45], [Bazzite checker][Bazzite-check], [CachyOS wiki][CachyOS-wiki], [Fedora discussion][Fedora-EAC], [bootc kernel arguments][bootc-kargs], [Garrett's analysis][mjg59].
- Other vendors and Microsoft: [Activision TPM/Secure Boot][ATVI-TPM], [BattlEye FAQ][BE-FAQ], [Riot Vanguard On-Demand][Riot-OD], [FACEIT TPM attestation failed][FCT-tpmfail], [EA Season 4][EA-S4], [Windows baseline protection][MS-baseline], [MAA TPM attestation][MAA-TPM], [Valve Proton docs][Valve-Proton].

[matrix]: requirements-matrix.md
[R1]: ../research/R1-eac-linux-v2.md
[R2]: ../research/R2-ricochet-battleye-others.md
[R3]: ../research/R3-windows-platform-security-and-maa.md
[R4]: ../research/R4-tpm-measured-boot.md
[R5]: ../research/R5-secure-boot-chain.md
[R6]: ../research/R6-kernel-security.md
[R7]: ../research/R7-wine-proton-anticheat.md
[R8]: ../research/R8-distro-evaluation.md
[R9]: ../research/R9-attestation-prior-art.md
[Epic]: https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2
[Epic-beta]: ../evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md
[EOS-AC]: https://dev.epicgames.com/docs/epic-online-services/trust-and-safety/anti-cheat-interfaces/anti-cheat-interfaces
[EOS-new]: https://dev.epicgames.com/docs/epic-online-services/whats-new
[kparams]: https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/kernel-parameters.txt
[security.h]: https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h
[kexec_file.c]: https://raw.githubusercontent.com/torvalds/linux/master/kernel/kexec_file.c
[iommu.c]: https://raw.githubusercontent.com/torvalds/linux/master/drivers/iommu/iommu.c
[kernel-ark]: https://gitlab.com/cki-project/kernel-ark/-/tree/os-build/redhat/configs
[ark-signing]: https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/kernel/module/signing.c
[LP2166235]: https://bugs.launchpad.net/ubuntu/+source/linux/+bug/2166235
[OGC-af20a87]: https://github.com/OpenGamingCollective/kernel-packages/commit/af20a87079754e20d54cee5866365b9ea89a6c6d
[shim-tpm]: https://github.com/rhboot/shim/blob/main/README.tpm
[SbatLevel]: https://github.com/rhboot/shim/blob/main/SbatLevel_Variable.txt
[UAPI7]: https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/
[systemd-NEWS]: https://github.com/systemd/systemd/blob/main/NEWS
[ga-disclosure]: https://github.com/google/go-attestation/blob/master/docs/event-log-disclosure.md
[MS-CA]: https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e
[Bazzite-45]: https://universal-blue.discourse.group/t/bazzite-45-is-here/12702
[Bazzite-check]: https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just
[CachyOS-wiki]: https://wiki.cachyos.org/configuration/easy_anti_cheat/
[Fedora-EAC]: https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992
[bootc-kargs]: https://bootc-dev.github.io/bootc/building/bootc-kernel-arguments.7.html
[mjg59]: https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/
[ATVI-TPM]: https://support.activision.com/articles/trusted-platform-module-and-secure-boot
[BE-FAQ]: https://www.battleye.com/support/faq/
[Riot-OD]: https://www.riotgames.com/en/news/vanguard-on-demand
[FCT-tpmfail]: https://support.faceit.com/hc/en-us/articles/20669555338268-TPM-attestation-failed
[EA-S4]: https://www.ea.com/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-4
[MS-baseline]: https://techcommunity.microsoft.com/blog/windows-itpro-blog/a-verifiable-security-state-with-windows-baseline-protection/4572654
[MAA-TPM]: https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts
[Valve-Proton]: https://partner.steamgames.com/doc/steamhardware/proton?l=english
