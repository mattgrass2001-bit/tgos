# Coverage of the project brief (TGOS 0.1.5)

This document compares the project with its brief, [project-brief.md](project-brief.md), from the first to the last sentence. It was written on
2026-12-08 for TGOS 0.1.3 and brought up to TGOS 0.1.5 on the same day. The evidence since then is listed in [DEVELOPMENT.md](../DEVELOPMENT.md) E-049 to E-053.
"By hand" means with mouse and keyboard on the screen of a virtual machine. The operator was the project's AI assistant, not a human tester.

**Status words**

| Status | Meaning |
|---|---|
| done | Shown by evidence that does not depend on physical hardware |
| done, VIRTUAL | Shown only on virtual hardware (QEMU/KVM, OVMF, swtpm, emulated IOMMU, no graphics card). It says nothing about a physical PC |
| partly | Some of it is shown. The row says what is missing |
| not done | Not shown. The row says why, and who or what could change it |

Each bullet or requirement of the brief has one row. Only two lists share a row: the six steps of section 9 and the five categories of section 7.

## Summary

| Status | Rows |
|---|---|
| done | 48 |
| done, VIRTUAL | 49 |
| partly | 26 |
| not done | 3 |
| all | 126 |

**The most important gaps, in order**

1. **No physical PC has run TGOS.** The brief asks for physical TPM support, IOMMU protection and trust in the platform. Only two results come
   from a real PC, and it ran Windows: the certificate chain of its Intel TPM, and the replay of its firmware log with TGOS's code
   ([E-053](../evidence/physical/windows-precheck.md)). Needed: test machines and [physical-validation.md](physical-validation.md).
2. **No game has been played, and no vendor has accepted TGOS.** Fortnite needs a physical PC and an Epic account. Call of Duty needs a Linux client from
   Activision. The vendor submission is a draft that has not been sent.
3. **No graphics card and no display were tested.** AMD, Intel and NVIDIA graphics, HDR, variable refresh rates, GPU speed and input latency are
   all untested.
4. **Updates have no public source.** There is no public registry, no release key and no signature rule in the image. An installed system gets no
   updates, so it gets no security fixes either.
5. **The verifier does not pin what boots.** It accepts an old kernel with a valid signature and a changed initrd
   ([threat model R10](threat-model.md)).
6. **One way around lockdown is untested.** According to the kernel source, root may be able to change the kernel's security decisions with a BPF program
   ([threat model R5](threat-model.md)). Nobody has tried it on TGOS.
7. **No human tester has used TGOS.** The installation, the desktop and the repairs were tried by hand only by the project's AI assistant, in virtual machines
   ([0.1.4](../evidence/M5/0.1.4/by-hand/README.md), [0.1.5](../evidence/M5/0.1.5/by-hand/README.md)). Steam was started up to its sign-in window, without an account.
8. **The source has no licence.** It became a Git repository only on 2026-12-08, so Git does not show the earlier history. Names, logos and support links of Fedora and
   Bazzite are still visible in the installer and on the desktop. That has to be settled before TGOS is given to other people.

## Introduction of the brief

| Brief | Where | Status |
|---|---|---|
| Build and validate a distribution that genuinely satisfies the requirements of games with EAC, BattlEye and RICOCHET, such as Fortnite and Call of Duty | [final-report.md](final-report.md), [game matrix](game-compatibility-matrix.md) | partly: Epic's published list is met on virtual hardware. BattlEye publishes no platform requirements. RICOCHET has no Linux client |
| Do not circumvent anti-cheat | [vendor-submission.md](vendor-submission.md), [EAC service test](../evidence/M7/eac/README.md): Epic's own installer, nothing patched or hidden | done |
| Remove the legitimate technical and security reasons against Linux | [architecture.md §1.1](architecture.md), [threat-model.md §6](threat-model.md) | partly: the settings Epic asks for are on by default. There is no equivalent of Windows' hypervisor-enforced kernel integrity, and user space is not measured |
| Do not modify the host's bootloader, partitions, firmware or security configuration | [DEVELOPMENT.md](../DEVELOPMENT.md) §0 and D-001. The log records a WSL installation and read-only looks at the TPM and the firmware log, and no such change | done |

## 1. Research and requirements

| Brief | Where | Status |
|---|---|---|
| Do the research before implementing anything | [research/](../research), [DEVELOPMENT.md](../DEVELOPMENT.md) E-005 to E-014 | partly: research and the first verifier tests both date from 2026-12-01, and the matrix was compiled on 2026-12-02. This cannot be changed any more |
| Easy Anti-Cheat Linux v2 requirements | [R1](../research/R1-eac-linux-v2.md), [Epic's beta post and player guide](../evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md) | done |
| RICOCHET anti-cheat architecture | [R2 §1](../research/R2-ricochet-battleye-others.md). Public sources only; Activision's attestation policy is not public | done |
| BattlEye Linux compatibility | [R2 §2](../research/R2-ricochet-battleye-others.md), [R7 §1](../research/R7-wine-proton-anticheat.md) | done |
| Windows 11 platform security architecture | [R3 §1-2](../research/R3-windows-platform-security-and-maa.md) | done |
| Microsoft Azure Attestation | [R3 §3](../research/R3-windows-platform-security-and-maa.md). Read from the documentation; the service was not used | done |
| TPM 2.0 and hardware-backed attestation | [R4](../research/R4-tpm-measured-boot.md), [R9](../research/R9-attestation-prior-art.md) | done |
| UEFI Secure Boot | [R5](../research/R5-secure-boot-chain.md) | done |
| Linux kernel security mechanisms | [R6](../research/R6-kernel-security.md) | done |
| Wine and Proton compatibility limitations | [R7](../research/R7-wine-proton-anticheat.md) | done |
| Existing gaming-oriented Linux distributions | [R8](../research/R8-distro-evaluation.md) | done |
| Pay particular attention to Epic's announcement of 2026-10-14 | [R1 §1-2](../research/R1-eac-linux-v2.md), [requirements-matrix.md](requirements-matrix.md) section A | done |
| Requirements matrix with every documented requirement, its Linux equivalent, its implementation status and an independent verification | [requirements-matrix.md](requirements-matrix.md), 89 rows. The column "Status in TGOS 0.1.5" gives the implementation status: 23 built (on virtual hardware), 40 partly, 9 not built, 17 not ours | done |
| Distinguish technical incompatibility, platform security deficiencies and publisher authorization | Column "Category" of the [matrix](requirements-matrix.md), [research-report.md §3](research-report.md), [final-report.md §4](final-report.md) | done |

## 2. Operating system architecture

| Brief | Where | Status |
|---|---|---|
| Evaluate Fedora, Ubuntu, Bazzite and others, then select a foundation | [R8 §2 and §5](../research/R8-distro-evaluation.md), [DEVELOPMENT.md](../DEVELOPMENT.md) D-002 (Bazzite) | done |
| Prefer existing distribution signing infrastructure over custom keys | Shim, GRUB, kernel and modules are unchanged ([check](../evidence/M4/0.1.5/desktop/judged.txt), [reference check](../evidence/M4/0.1.5/desktop/boot-path-refcheck.txt)) | done |
| A modern gaming-oriented desktop environment | KDE Plasma comes from Bazzite. Login, desktop and dashboard used by hand on [0.1.4](../evidence/M5/0.1.4/by-hand/README.md), with pictures; login and desktop again on [0.1.5](../evidence/M5/0.1.5/by-hand/README.md). No graphics card was involved | done, VIRTUAL |
| Native AMD, Intel and NVIDIA graphics support | NVIDIA: the kernel accepts the driver's signature in Protected Gaming Mode, then the driver finds no GPU ([log](../evidence/M5/0.1.5/nvidia-open.txt)). AMD and Intel drivers come from Bazzite | partly: nothing has been drawn on a real graphics card. There is no ISO of the NVIDIA image |
| Vulkan and modern graphics APIs | Vulkan 1.4 and OpenGL 4.6 in both modes with software rendering ([report, 0.1.1](../evidence/M7/run-20261203-tgos011/report.md)) | done, VIRTUAL |
| Steam, Proton, Wine, DXVK and VKD3D-Proton | GE-Proton with its Wine, DXVK and VKD3D-Proton passes in [Protected](../evidence/M7/proton-tgos-0.1.5/protected.txt) and [General](../evidence/M7/proton-tgos-0.1.5/general.txt) mode. The Steam client starts up to its [sign-in window](../evidence/M5/0.1.4/by-hand/22-steam-client-sign-in-window.png) (0.1.4) | partly: nobody signed in to Steam, and Valve's own Proton build and a game were not run |
| Support for the official Epic Games Launcher when available | [Recipe](../image/files/usr/share/ublue-os/just/60-custom.just) that downloads Epic's AppImage. [EAC service](../evidence/M7/eac/README.md) installed and started on 0.1.0 | partly: the recipe and the launcher were never run on TGOS. The launcher was only inspected as a file |
| HDR, variable refresh rates and modern display standards | Nothing of TGOS's own. The research says that Bazzite offers HDR and variable refresh rates ([R8 §2](../research/R8-distro-evaluation.md)) | not done: the lab has no graphics card and no display. A physical PC with a suitable monitor can change it |
| Minimal performance overhead | [performance.md §4a](performance.md): no measurable cost for CPU throughput, memory and boot time on 0.1.1 | partly: in the VM, storage and network are up to 94 % slower in Protected Gaming Mode, because the IOMMU is emulated. The cost on real hardware is unknown |
| Reliable and secure operating system updates | Signed update, rollback and refusal of unsigned and foreign images work with a lab registry and a lab key ([update](../evidence/M5/0.1.5/judged-update.txt), [refusal](../evidence/M5/0.1.5/judged-negative.txt)). A new version that fails its health check at four starts is [replaced by the old one](../evidence/M5/0.1.5/judged-fallback.txt) without a person | partly: no public registry, no release key and no signature rule in the image. An installed system has no update source. Publishing is the project lead's decision |
| An immutable or integrity-verified system architecture where beneficial | bootc image with a read-only `/usr`. Epic's installer treated TGOS as an immutable system ([test on 0.1.0](../evidence/M7/eac/README.md)). `/usr` is not verified by signature at run time ([R10](threat-model.md)) | done, VIRTUAL |
| Do not rebuild existing components unnecessarily | [Difference to Bazzite](../evidence/M4/0.1.5/desktop/image-diff-vs-bazzite.txt): TGOS adds its own programs, units and settings | done |

## 3. Mandatory platform security implementation

### Hardware and boot security

| Brief | Where | Status |
|---|---|---|
| UEFI Secure Boot with an authenticated boot chain | SB-1, SB-2 and K-1 pass on the installed system ([status](../evidence/M5/0.1.5/iso/tgos-iso-status.json)). Secure Boot off is rejected ([N-01](../evidence/M6/tgos-dev-0.1.5/results/N-01.json)) | done, VIRTUAL |
| Physical TPM 2.0 support | Certificate chain of one Intel PTT validated, read under Windows ([evidence](../evidence/physical/intel-ptt-ek-chain.md)). On the same PC, TGOS's replay of the firmware log equals the TPM's values in PCR 0 to 14 ([E-053](../evidence/physical/windows-precheck.md)) | partly: no physical TPM has signed a TGOS quote, and no AMD or discrete TPM was tested. Needs a physical PC |
| Measured boot | MB-1 and MB-2 pass locally and remotely ([attestation](../evidence/M5/0.1.5/iso/tgos-iso-attest.json)) | done, VIRTUAL |
| TPM Platform Configuration Register measurements | The quote covers PCR 0 to 15; the use of each is in [architecture.md §3](architecture.md). A quote over fewer PCRs is rejected ([N-09f](../evidence/M6/tgos-dev-0.1.5/results/N-09f.json)) | done, VIRTUAL |
| Boot event log verification | Forged text and forged digests are rejected ([N-09b](../evidence/M6/tgos-dev-0.1.5/results/N-09b.json), [N-09c](../evidence/M6/tgos-dev-0.1.5/results/N-09c.json)). The parser also reads the 101 logs that one real Windows PC had stored ([E-053](../evidence/physical/windows-precheck.md)) | done, VIRTUAL |
| Cryptographically signed kernels and kernel modules | [Signatures of the base images](../evidence/M4/nvidia-variant-module-signatures.txt). Unsigned and foreign-signed modules are refused ([N-08a](../evidence/M6/tgos-dev-0.1.5/N-08a/enforcement-probe.json)) | done, VIRTUAL |
| Trusted certificate chains | [Well-known boot keys](../data/wellknown-keys/index.json), [TPM manufacturer roots](../data/tpm-roots/README.md). One Intel TPM is the only physical TPM whose chain was checked ([evidence](../evidence/physical/intel-ptt-ek-chain.md)) | done, VIRTUAL |
| IOMMU enforcement and DMA protection | All 6 groups are translated on emulated VT-d. Root cannot switch one to passthrough ([N-11](../evidence/M6/tgos-dev-0.1.5/N-11/downgrade.txt)) | partly: no DMA attack was tried ([X-01](../evidence/M6/tgos-dev-0.1.5/results/X-01.json)), and no real IOMMU was tested. Needs a physical PC and a DMA test card |
| Secure recovery and rollback mechanisms | `bootc rollback` and forward again, each boot attested ([log](../evidence/M5/0.1.5/update-0.1.4-to-0.1.5.txt)). A version that fails its health check is [taken back by itself](../evidence/M5/0.1.5/judged-fallback.txt). Back from stock Bazzite with [`bootc rollback`](../evidence/M5/0.1.5/judged-leave.txt). By hand: a missing Secure Boot key [repaired](../evidence/M5/0.1.4/by-hand/README.md) (0.1.4), a lost parameter [restored](../evidence/M5/0.1.5/by-hand/README.md). [Recovery table](install-and-recovery.md) | partly: some recovery steps are still marked [UNTESTED], a black screen does not count as a failed start, and nothing stops a rollback to a version with known holes |

### Kernel security

| Brief | Where | Status |
|---|---|---|
| Linux kernel lockdown in integrity mode | K-3 passes as a measured parameter, and the running kernel agrees ([status](../evidence/M5/0.1.5/iso/tgos-iso-status.json)) | done, VIRTUAL |
| Mandatory kernel module signature verification | [N-08a](../evidence/M6/tgos-dev-0.1.5/N-08a/enforcement-probe.json). A module signed with a key that the user enrolled still loads; SB-3 then fails ([N-07](../evidence/M6/tgos-dev-0.1.5/results/N-07.json)) | done, VIRTUAL |
| Protection against unauthorized kernel modification | Root is refused `/dev/mem`, MSR writes, port access and kexec ([N-08a](../evidence/M6/tgos-dev-0.1.5/N-08a/enforcement-probe.json)), and `/proc/kcore` ([log](../evidence/M7/proton-tgos-0.1.5/protected.txt)) | partly: untested whether root can weaken lockdown with a BPF program ([R6, "Risks and unknowns"](../research/R6-kernel-security.md), [threat model R5](threat-model.md)). A lab VM can answer this. A kernel exploit is not stopped either |
| Disabled kexec in the protected gaming configuration | K-4 passes, and both kexec calls are refused ([N-08a](../evidence/M6/tgos-dev-0.1.5/N-08a/enforcement-probe.json)) | done, VIRTUAL |
| Active BPF Linux Security Module support | K-5: the running kernel lists `bpf` ([status](../evidence/M5/0.1.5/iso/tgos-iso-status.json)). A remote verifier sees only the request | done, VIRTUAL |
| SELinux or an appropriate alternative | K-7: enforcing ([status](../evidence/M5/0.1.5/iso/tgos-iso-status.json)) | done, VIRTUAL |
| Restrictions on unauthorized access to protected process memory | Other processes of the same user cannot attach to a process ([N-08a](../evidence/M6/tgos-dev-0.1.5/N-08a/enforcement-probe.json)) | partly: root and a parent process can still attach. TGOS has no protection of its own for a game's memory; that is left to the vendor's eBPF program ([R4, R5](threat-model.md)) |
| Kernel address space randomization | On in the TGOS kernel, read from a kernel address ([baseline of the sweep](../evidence/fixes/round4c/lead/param_sweep-intel.txt)). `nokaslr` is rejected (K-6) | done, VIRTUAL |
| Appropriate CPU and hardware memory protections | CPU-1: SMEP, SMAP and UMIP active ([status](../evidence/M5/0.1.5/iso/tgos-iso-status.json)) | partly: the VM's CPU does not show CET (shadow stack, IBT), so it was not tested. CPU-1 does not count in the verdict |

### Attestation

| Brief | Where | Status |
|---|---|---|
| Hardware-backed attestation architecture that shows the system's integrity to an independent verifier | [attestation-protocol.md](attestation-protocol.md), [P-02](../evidence/M6/tgos-dev-0.1.5/results/P-02.json), [P-03](../evidence/M6/tgos-dev-0.1.5/results/P-03.json) | done, VIRTUAL |
| Development verifier that validates TPM quotes, boot measurements, certificate chains and the security configuration | [src/tgos/verifier](../src/tgos/verifier/service.py), [signed result](../evidence/M5/0.1.5/iso/tgos-iso-attest.json) | done, VIRTUAL |
| Attestation fails when security requirements are violated | Rejections N-01 to N-12 in the [security report](../evidence/M6/tgos-dev-0.1.5/security-report.md) | partly: an old signed kernel and a changed initrd are accepted ([R10](threat-model.md)). A dishonest machine can hide that its IOMMU is inactive or that runtime protection is off. A relayed quote from another machine verifies ([X-05](../evidence/M6/tgos-dev-0.1.5/results/X-05.json)) |
| Clearly distinguish local verification from acceptance by anti-cheat providers | Disclaimer in every [result](../evidence/M5/0.1.5/iso/tgos-iso-attest.json), labels in the [dashboard](../evidence/dashboard/screens/tgos-0.1.5-protected/light/overview-full.png) | done |
| Never fabricate attestation results or impersonate another operating system | A virtual TPM never gives `met` ([N-12](../evidence/M6/tgos-dev-0.1.5/results/N-12.json)). [R7 §5](../research/R7-wine-proton-anticheat.md) draws the line for Wine, and TGOS changes nothing there | done |

## 4. Anti-cheat compatibility engineering

| Brief | Where | Status |
|---|---|---|
| Prioritize full compliance with Epic's documented EAC Linux v2 platform requirements | All 12 checks for Epic's list hold; the TPM check warns because the TPM is virtual ([P-02](../evidence/M6/tgos-dev-0.1.5/results/P-02.json), [final-report.md §3](final-report.md)). This is TGOS's reading of the list. Bazzite's own check, `ujust check-anticheat`, passes [10 of 10](../evidence/M5/0.1.4/by-hand/23-bazzite-check-anticheat-10-of-10.png) on 0.1.4. Epic's verdict has never been seen | done, VIRTUAL |
| Investigate Linux-native guarantees equivalent to those of Windows | [R3 §5](../research/R3-windows-platform-security-and-maa.md), [architecture.md §8](architecture.md), [matrix](requirements-matrix.md) section C. Result: good for boot and TPM, no equivalent of VBS/HVCI | done |
| Evaluate which Windows security APIs and interfaces compatibility layers can legitimately support | [R7 §3-5](../research/R7-wine-proton-anticheat.md) | done |
| Identify where cooperation from anti-cheat vendors is necessary | [research-report.md §4](research-report.md), [vendor-submission.md §7-8](vendor-submission.md) | done |
| Do not disable, patch out, deceive or circumvent anti-cheat mechanisms | [EAC service test](../evidence/M7/eac/README.md), [anti-cheat environments](game-compatibility-matrix.md) | done |
| Document the precise blocker and propose a viable integration architecture | [research-report.md §4.5 and §4.6](research-report.md): blockers B1 to B10, architectures A to D. Nothing of B, C or D was built with a vendor | done |

## 5. Protected Gaming Mode

| Brief | Where | Status |
|---|---|---|
| A protected gaming configuration that can be selected during boot | It is the default boot entry, and `tgos mode` switches for the next boot ([N-05](../evidence/M6/tgos-dev-0.1.5/results/N-05.json), [protected-gaming-mode.md §4](protected-gaming-mode.md)). [General mode](../evidence/M5/0.1.4/by-hand/27-key-deleted-and-general-mode-chosen-by-hand.png) and the [previous deployment](../evidence/M5/0.1.4/by-hand/21-previous-deployment-chosen-by-hand.png) in Protected Gaming Mode were chosen by hand in the boot menu of 0.1.4 | done, VIRTUAL |
| Enforce all relevant integrity requirements and prevent unauthorized changes that would invalidate trust | [Runtime checks](../evidence/M5/0.1.5/runtime-checks.txt), [N-08a](../evidence/M6/tgos-dev-0.1.5/N-08a/enforcement-probe.json), [N-11](../evidence/M6/tgos-dev-0.1.5/N-11/downgrade.txt) | partly: many changes are detected, not prevented. Root can switch off TGOS's own services for the next boot, enroll a key or replace the initrd. The last one is not even detected ([R9, R10](threat-model.md)) |
| A separate general-purpose boot configuration | General (developer) mode ([N-08b](../evidence/M6/tgos-dev-0.1.5/results/N-08b.json)) | done, VIRTUAL |
| The transition preserves the integrity of measured boot | Every switch is a reboot with new measurements. A kexec from General mode into the protected command line is rejected ([N-06](../evidence/M6/tgos-dev-0.1.5/results/N-06.json)) | done, VIRTUAL |
| A graphical security dashboard | [src/tgos/dashboard](../src/tgos/dashboard), pictures of [Protected](../evidence/dashboard/screens/tgos-0.1.5-protected/light/overview-full.png) and [General](../evidence/dashboard/screens/tgos-0.1.5-general/light/overview-full.png) mode. Both restart buttons worked by hand on 0.1.4 ([record](../evidence/M5/0.1.4/by-hand/README.md)) | done, VIRTUAL |
| Secure Boot status | Tile "Secure Boot" ([picture](../evidence/dashboard/screens/tgos-0.1.5-protected/light/overview-full.png)), from SB-1 | done, VIRTUAL |
| TPM status | Tile "TPM 2.0". It fails without a TPM ([N-02](../evidence/M6/tgos-dev-0.1.5/N-02/dashboard-model.json)) | done, VIRTUAL |
| Kernel signature status | Tile "Kernel signature", from K-1 | done, VIRTUAL |
| Kernel module integrity | Tile "Kernel module integrity", from K-2: enforcement and the kernel's "unsigned module" mark. It does not list each module's signer | done, VIRTUAL |
| IOMMU status | Tile "IOMMU (DMA protection)". It fails in General mode ([picture](../evidence/dashboard/screens/tgos-0.1.5-general/light/checks-full.png)) | done, VIRTUAL |
| Measured boot status | Tile "Measured boot", from MB-1 and MB-2 | done, VIRTUAL |
| Kernel lockdown status | Tile "Kernel lockdown". It fails in General mode ([picture](../evidence/dashboard/screens/tgos-0.1.5-general/light/checks-full.png)) | done, VIRTUAL |
| BPF LSM status | Tile "BPF LSM", from K-5 | done, VIRTUAL |
| Attestation status | Tile "Remote attestation" and an [own page](../evidence/dashboard/screens/tgos-0.1.5-protected/light/attestation-window.png) | done, VIRTUAL |
| Game-specific platform readiness | [Games page](../evidence/dashboard/screens/tgos-0.1.5-general/light/games-window.png): readiness of this PC and the publisher's status are separate lines | done, VIRTUAL |
| Failed security checks and remediation instructions | [All checks, General mode](../evidence/dashboard/screens/tgos-0.1.5-general/light/checks-full.png) | done, VIRTUAL |
| Every reported status reflects actual measurements, not configuration assumptions | The checks read the TPM-bound boot log and the running kernel, and each shows its basis ([picture](../evidence/dashboard/screens/tgos-0.1.5-protected/light/overview-full.png)) | partly: K-8 concludes from a missing `nokaslr` that kernel randomization is on; it does not measure it. In a remote result, IOMMU, BPF LSM and runtime protection rest on the measured request and the machine's own report |

## 6. Virtual machine development and testing

| Brief | Where | Status |
|---|---|---|
| Use an appropriate virtualization platform | QEMU/KVM in WSL2 ([DEVELOPMENT.md](../DEVELOPMENT.md) D-001, E-004) | done |
| UEFI firmware | OVMF, [vm-create.sh](../lab/vm-create.sh) | done |
| Secure Boot support | On with Microsoft's keys during the [installation](../evidence/M5/0.1.5/iso/tgos-iso-install.txt) | done |
| Virtual TPM 2.0 | swtpm with a certificate of the lab's own CA ([installation log](../evidence/M5/0.1.5/iso/tgos-iso-install.txt)) | done |
| Configurable virtual hardware | TPM, IOMMU and Secure Boot can be switched off. The [security suite](../evidence/M6/tgos-dev-0.1.5/security-report.md) uses this in N-01, N-02 and N-03a | done |
| Snapshot and rollback functionality | [vm-snapshot.sh](../lab/vm-snapshot.sh) saves disk, firmware variables and TPM together. The suite [ends with a revert](../evidence/M6/tgos-dev-0.1.5/phases/final/final-state.txt) | done |
| Test operating system installation | Unattended installation in German with the real MokManager step ([result](../evidence/M5/0.1.5/iso/judged-install.txt)). The delivered ISO was installed by hand with an encrypted disk; a second disk stayed bit-identical ([record](../evidence/M5/0.1.5/by-hand/README.md)) | done, VIRTUAL |
| Test security enforcement | [N-08a](../evidence/M6/tgos-dev-0.1.5/results/N-08a.json), [runtime checks](../evidence/M5/0.1.5/runtime-checks.txt) | done, VIRTUAL |
| Test kernel configuration | [Parameters and kernel](../evidence/M4/0.1.5/desktop/kargs-and-kernel.txt). A sweep booted the kernel with 4,471 words ([Intel](../evidence/fixes/round4c/lead/param_sweep-intel.txt), [AMD](../evidence/fixes/round4c/lead/param_sweep-amd.txt)) | done, VIRTUAL |
| Test boot integrity | N-01, N-06, N-07 and N-10 in the [security report](../evidence/M6/tgos-dev-0.1.5/security-report.md) | done, VIRTUAL |
| Test attestation | P-02 to P-04 and N-09a to N-12 in the [security report](../evidence/M6/tgos-dev-0.1.5/security-report.md) | done, VIRTUAL |
| Clearly distinguish virtual from physical validation | Verdict `met_on_virtual_tpm`, label VIRTUAL in documents, reports and the [dashboard](../evidence/dashboard/screens/tgos-0.1.5-protected/light/overview-full.png) | done |
| Do not conceal virtualization or claim that a virtual TPM establishes trust | VIRT-1 in every [result](../evidence/M5/0.1.5/iso/tgos-iso-attest.json), [N-12](../evidence/M6/tgos-dev-0.1.5/results/N-12.json) | done |
| Perform positive and negative security tests | 5 positive and 25 negative tests pass. 5 more cannot run in this lab ([report](../evidence/M6/tgos-dev-0.1.5/security-report.md)) | done, VIRTUAL |
| Confirm that insecure configurations are correctly rejected | The same [report](../evidence/M6/tgos-dev-0.1.5/security-report.md) | partly: the suite has no test with an old signed kernel or a changed initrd. Both would be accepted ([R10](threat-model.md)) |

## 7. Compatibility and performance testing

| Brief | Where | Status |
|---|---|---|
| A repeatable testing framework | [bench/](../bench/run.py), [release-all.sh](../lab/release-all.sh), [security suite](../tests/system/README.md) | done, VIRTUAL |
| Boot reliability | 10 of 10 boots clean on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | done, VIRTUAL |
| Security enforcement | [Security report](../evidence/M6/tgos-dev-0.1.5/security-report.md) | done, VIRTUAL |
| Graphics driver functionality | Vulkan, GLX and EGL with software rendering ([report](../evidence/M7/run-20261203-tgos011/report.md)) | partly: no driver of a real graphics card has drawn anything. Needs a physical PC |
| DirectX-to-Vulkan compatibility | Direct3D 9 to 12 under Proton, pixels read back, in [Protected](../evidence/M7/proton-tgos-0.1.5/protected.txt) and [General](../evidence/M7/proton-tgos-0.1.5/general.txt) mode. One triangle each, not a game | done, VIRTUAL |
| CPU and GPU performance | CPU: no significant difference on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | partly: GPU performance was never measured. The scores in the report come from the CPU |
| Gaming latency | Frame times of small test programs on 0.1.1, with software rendering ([report](../evidence/M7/run-20261203-tgos011/report.md)). Protocol for real hardware: [performance.md §2.3](performance.md) | partly: no game, no GPU and no input-to-screen latency. Wake-up latency was never compared between the modes on TGOS |
| Memory overhead | No difference after boot on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | done, VIRTUAL |
| Operating system stability | 10 minutes of load per mode without an error on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | partly: 10 minutes say little about stability. No longer run exists |
| Update reliability | Update, rollback and roll-forward for each version from 0.1.1 to 0.1.5 ([0.1.5](../evidence/M5/0.1.5/judged-update.txt)). A failing update is [taken back by itself](../evidence/M5/0.1.5/judged-fallback.txt) | done, VIRTUAL |
| Compatibility with officially supported anti-cheat test environments | [List of environments](game-compatibility-matrix.md) and what each needs | not done: none was used. They need an Epic or Steam account, a developer agreement or a physical PC. The project lead can arrange that |
| Do not claim that a game is supported because it launches | No title is "fully verified", and the [definition](game-compatibility-matrix.md) asks for a protected online session | done |
| Categorize game compatibility in five categories | [Matrix](game-compatibility-matrix.md): 0 fully verified, 21 platform requirements satisfied, 7 pending authorization, 13 blocked, 2 not tested. For 20 of the 21, no vendor publishes platform requirements, so the category says little about TGOS | done |

## 8. Deliverables

| Brief | Where | Status |
|---|---|---|
| A functioning operating system prototype | [Release test](../evidence/M5/0.1.5/summary.txt), [installation](../evidence/M5/0.1.5/iso/judged-install.txt) | done, VIRTUAL |
| Bootable installation ISO | [Artifacts](../evidence/M4/0.1.5/iso/artifacts.txt), last record; file in `release/`. Started as a USB stick with Secure Boot on and installed by hand ([record](../evidence/M5/0.1.5/by-hand/README.md)). It was never written to a real stick | done, VIRTUAL |
| Complete source repository | [README.md](../README.md), repository map | partly: all sources are there, but there is no licence; that is the project lead's decision. The folder became a Git repository only on 2026-12-08, so the earlier history is only in [DEVELOPMENT.md](../DEVELOPMENT.md) |
| Reproducible build system | The desktop image is bit-identical when rebuilt ([evidence](../evidence/M4/0.1.5/desktop/reproducibility.txt)) | partly: the ISO is not bit-reproducible, and the rebuild of the NVIDIA image was not compared |
| Virtual machine test environment | [lab/](../lab) | done |
| Automated security validation suite | [Suite](../tests/system/README.md), [report](../evidence/M6/tgos-dev-0.1.5/security-report.md), [unit tests](../evidence/M4/0.1.5/unit-tests-final.txt): 1,546 pass, 1 is skipped | done, VIRTUAL |
| Security readiness dashboard | Section 5 above | done, VIRTUAL |
| Architecture documentation | [architecture.md](architecture.md) | done |
| Threat model | [threat-model.md](threat-model.md) | done |
| Game compatibility matrix | [game-compatibility-matrix.md](game-compatibility-matrix.md), 43 titles | done |
| Performance benchmarks | [performance.md](performance.md) | partly: measured on the Fedora prototype and on 0.1.1, without a GPU. Not repeated on 0.1.5 |
| Installation and recovery instructions | [install-and-recovery.md](install-and-recovery.md). Installer, first start, missing Secure Boot key and extra key were done by hand ([0.1.4](../evidence/M5/0.1.4/by-hand/README.md), [0.1.5](../evidence/M5/0.1.5/by-hand/README.md)) | partly: some steps are still marked [UNTESTED], such as writing a real USB stick, custom partitioning and the basic graphics mode |
| Documentation of unresolved technical and publisher-dependent blockers | [final-report.md §4](final-report.md), [research-report.md §4.5](research-report.md), [threat-model.md §7](threat-model.md) | done |
| Technical submission suitable for review by Epic and other vendors | [vendor-submission.md](vendor-submission.md). Prepared, not sent; a vendor would also need access to the linked evidence | done |

## 9. Execution instructions

| Brief | Where | Status |
|---|---|---|
| Work autonomously and iteratively | [DEVELOPMENT.md](../DEVELOPMENT.md) §4: versions 0.1.0 to 0.1.5, six review rounds and the later reviews in E-049 and E-052 | done |
| Do not stop after research or a plan | [Release build](../evidence/M4/0.1.5/release.txt), [release test](../evidence/M5/0.1.5/summary.txt) | done |
| For each problem: root cause, existing solutions, implementation, test, documentation, next requirement | [DEVELOPMENT.md](../DEVELOPMENT.md) §4. Example: E-029 (cause and fix), E-035 (failing test), E-037 and E-038 (fix confirmed) | done |
| Maintain a persistent DEVELOPMENT.md | [DEVELOPMENT.md](../DEVELOPMENT.md): decisions, experiments with failures, milestones, remaining tasks | done |
| Prefer measurable results, and never mark a requirement as completed without evidence | Links in [DEVELOPMENT.md](../DEVELOPMENT.md) and [final-report.md](final-report.md). Two audits still had to correct 98 statements ([results](../evidence/docs-pass/results.md)) and 66 more ([last audit](../evidence/docs-pass/final-audit.md)) | done |
| Do not treat Linux limitations as insurmountable; investigate them from first principles | Runtime lock for the IOMMU ([experiment](../evidence/M4/iommu-lock-experiment-fc45.txt)), parameter sweep ([DEVELOPMENT.md](../DEVELOPMENT.md) E-044), [R3 §5](../research/R3-windows-platform-security-and-maa.md) on kernel integrity | done |
| Ultimate objective: Linux as a trustworthy, high-performance platform for competitive AAA games, with assurances comparable to Windows or better | [threat-model.md §6](threat-model.md) | not done: no physical PC, no game and no vendor's acceptance, and Linux has no VBS/HVCI equivalent on bare metal. It needs test machines, the vendors and upstream kernel work |
| Begin with the host, the requirements, the foundation and the virtual environment, then implement | [DEVELOPMENT.md](../DEVELOPMENT.md) §1 to §3, milestones M0 to M2 | done |
