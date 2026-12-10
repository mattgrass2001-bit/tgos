# Coverage of the project brief (TGOS 0.1.7)

This document compares the project with its brief, [project-brief.md](project-brief.md), from the first to the last sentence. It was written on
2026-12-08 for TGOS 0.1.3, brought up to TGOS 0.1.5 on the same day, to TGOS 0.1.6 on 2026-12-10 and to TGOS 0.1.7 later that day. The evidence since then is
listed in [DEVELOPMENT.md](../DEVELOPMENT.md) E-049 to E-059. 0.1.6 added updates from GitHub (E-054). 0.1.7 is 0.1.6 plus the fixes of the fourth and fifth
reviews of the update path and of the hands-on sessions, and `ujust tgos-updates dev` for the developer builds, on the same Bazzite base. Its release run was on
2026-12-10 (E-057).
"By hand" means with mouse and keyboard on the screen of a virtual machine. The operator was the project's AI assistant, not a human tester.
That was done with 0.1.4, with 0.1.5 and, on 2026-12-10, with the delivered ISO of 0.1.6 ([record](../evidence/M5/0.1.6/by-hand/README.md), E-055). 0.1.7 was
not installed by hand. Some steps were done by hand only with 0.1.4 or 0.1.5; the rows say which. The installer of 0.1.7 is built the same way as that of 0.1.6
(build configuration of [0.1.6](../evidence/M4/0.1.6/iso/bib-config-interactive.toml) and [0.1.7](../evidence/M4/0.1.7/iso/bib-config-interactive.toml), the same file).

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
   ([E-053](../evidence/physical/windows-precheck.md)). One USB stick with the 0.1.6 installer was written on that PC and read back, identical bit by bit
   ([log](../evidence/physical/usb-stick-0.1.6.txt)). No PC has been started from it. Needed: test machines and [physical-validation.md](physical-validation.md).
2. **No game has been played, and no vendor has accepted TGOS.** Fortnite needs a physical PC and an Epic account. Call of Duty needs a Linux client from
   Activision. The vendor submission is a draft that has not been sent.
3. **No graphics card and no display were tested.** AMD, Intel and NVIDIA graphics, HDR, variable refresh rates, GPU speed and input latency are
   all untested.
4. **Updates were shown only in lab VMs, and some paths not at all.** Since 0.1.6 an installed system is set to follow `ghcr.io/mattgrass2001-bit/tgos:stable`, and
   the image carries a rule that requires a signature of one of TGOS's two update keys for every image under `ghcr.io/mattgrass2001-bit`
   ([installation of 0.1.7](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). These are TGOS's own keys for update images only. They are not in the boot chain, which is
   unchanged. The update, the refusal of unsigned and foreign-signed images and the rollback were shown in a lab VM, with a lab registry and a lab key
   ([log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)). The first real update from GitHub's registry, 0.1.5 to 0.1.6, needed one switch to `stable`, because
   0.1.5 does not know the keys ([30 checks](../evidence/M5/0.1.6/github-update.txt)). GitHub signed both images of 0.1.7, and since 11:23 CST on 2026-12-10 `stable`
   is 0.1.7 ([record](../evidence/M4/0.1.7/github-publish.txt)). Then a 0.1.6, installed in a lab VM from its lab ISO, found 0.1.7 by itself
   ([33 checks](../evidence/M5/0.1.7/github-update.txt)): only its daily update service ran, with no switch and no other command. It loaded 0.1.7 from GitHub's
   registry under TGOS's rule, and after a restart 0.1.7 ran. A timer starts that service every day at 04:00; in the test the operator started it at once, over
   ssh. On the same VM, `ujust tgos-updates nvidia` then loaded the NVIDIA image of 0.1.7 from GitHub, and `ujust tgos-updates desktop` brought the desktop image
   back ([17 checks](../evidence/M5/0.1.7/github-nvidia.txt)); the VM has no NVIDIA card. Not shown: the timer itself at 04:00; a version taken back on GitHub;
   any of it on a physical PC. There is no fixed schedule either: a security fix of Bazzite reaches TGOS only when the project publishes a version.
5. **The verifier does not pin what boots.** It accepts an old kernel with a valid signature and a changed initrd
   ([threat model R10](threat-model.md)).
6. **One way around lockdown is untested.** According to the kernel source, root may be able to change the kernel's security decisions with a BPF program
   ([threat model R5](threat-model.md)). Nobody has tried it on TGOS.
7. **No human tester has used TGOS.** The installation, the desktop and the repairs were tried by hand only by the project's AI assistant, in virtual machines
   ([0.1.4](../evidence/M5/0.1.4/by-hand/README.md), [0.1.5](../evidence/M5/0.1.5/by-hand/README.md); installation and desktop also with
   [0.1.6](../evidence/M5/0.1.6/by-hand/README.md)). Steam was started up to its sign-in window, without an account (0.1.4).
8. **The source has no licence.** It became a Git repository only on 2026-12-08, so Git does not show the earlier history. Names, logos and support links of Fedora and
   Bazzite are still visible in the installer and on the desktop. That has to be settled before TGOS is given to other people. Since 2026-12-10 the repository
   and the update images are public ([check](../evidence/M4/0.1.6/public-repository-check.txt), gap 4). The installer ISO is not published.

## Introduction of the brief

| Brief | Where | Status |
|---|---|---|
| Build and validate a distribution that genuinely satisfies the requirements of games with EAC, BattlEye and RICOCHET, such as Fortnite and Call of Duty | [final-report.md](final-report.md), [game matrix](game-compatibility-matrix.md) | partly: Epic's published list is met on virtual hardware. BattlEye publishes no platform requirements. RICOCHET has no Linux client |
| Do not circumvent anti-cheat | [vendor-submission.md](vendor-submission.md), [EAC service test](../evidence/M7/eac/README.md): Epic's own installer, nothing patched or hidden | done |
| Remove the legitimate technical and security reasons against Linux | [architecture.md §1.1](architecture.md), [threat-model.md §6](threat-model.md) | partly: the settings Epic asks for are on by default. There is no equivalent of Windows' hypervisor-enforced kernel integrity, and user space is not measured |
| Do not modify the host's bootloader, partitions, firmware or security configuration | [DEVELOPMENT.md](../DEVELOPMENT.md) §0 and D-001. The log records a WSL installation, read-only looks at the TPM and the firmware log, and the writing of one USB stick (E-054), and no such change | done |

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
| Requirements matrix with every documented requirement, its Linux equivalent, its implementation status and an independent verification | [requirements-matrix.md](requirements-matrix.md), 89 rows. The column "Status in TGOS 0.1.7" gives the implementation status: 23 built (on virtual hardware), 40 partly, 9 not built, 17 not ours | done |
| Distinguish technical incompatibility, platform security deficiencies and publisher authorization | Column "Category" of the [matrix](requirements-matrix.md), [research-report.md §3](research-report.md), [final-report.md §4](final-report.md) | done |

## 2. Operating system architecture

| Brief | Where | Status |
|---|---|---|
| Evaluate Fedora, Ubuntu, Bazzite and others, then select a foundation | [R8 §2 and §5](../research/R8-distro-evaluation.md), [DEVELOPMENT.md](../DEVELOPMENT.md) D-002 (Bazzite) | done |
| Prefer existing distribution signing infrastructure over custom keys | Shim, GRUB, kernel and modules are unchanged ([check](../evidence/M4/0.1.7/desktop/judged.txt), [reference check](../evidence/M4/0.1.7/desktop/boot-path-refcheck.txt)). Since 0.1.6 TGOS has two keys of its own, a main key and a spare, for update images only ([rule on the installed system](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). They are not in the boot chain | done |
| A modern gaming-oriented desktop environment | KDE Plasma comes from Bazzite. Login, desktop and dashboard used by hand on [0.1.4](../evidence/M5/0.1.4/by-hand/README.md), with pictures; login and desktop again on [0.1.5](../evidence/M5/0.1.5/by-hand/README.md) and [0.1.6](../evidence/M5/0.1.6/by-hand/README.md). No graphics card was involved | done, VIRTUAL |
| Native AMD, Intel and NVIDIA graphics support | NVIDIA: the kernel accepts the driver's signature in Protected Gaming Mode, then the driver finds no GPU ([log](../evidence/M5/0.1.7/nvidia-open.txt)). AMD and Intel drivers come from Bazzite | partly: nothing has been drawn on a real graphics card. There is no ISO of the NVIDIA image |
| Vulkan and modern graphics APIs | Vulkan 1.4 and OpenGL 4.6 in both modes with software rendering ([report, 0.1.1](../evidence/M7/run-20261203-tgos011/report.md)) | done, VIRTUAL |
| Steam, Proton, Wine, DXVK and VKD3D-Proton | GE-Proton with its Wine, DXVK and VKD3D-Proton passes in [Protected](../evidence/M7/proton-tgos-0.1.7/protected.txt) and [General](../evidence/M7/proton-tgos-0.1.7/general.txt) mode. The Steam client starts up to its [sign-in window](../evidence/M5/0.1.4/by-hand/22-steam-client-sign-in-window.png) (0.1.4) | partly: nobody signed in to Steam, and Valve's own Proton build and a game were not run |
| Support for the official Epic Games Launcher when available | [Recipe](../image/files/usr/share/ublue-os/just/60-custom.just) that downloads Epic's AppImage. [EAC service](../evidence/M7/eac/README.md) installed and started on 0.1.0 | partly: the recipe and the launcher were never run on TGOS. The launcher was only inspected as a file |
| HDR, variable refresh rates and modern display standards | Nothing of TGOS's own. The research says that Bazzite offers HDR and variable refresh rates ([R8 §2](../research/R8-distro-evaluation.md)) | not done: the lab has no graphics card and no display. A physical PC with a suitable monitor can change it |
| Minimal performance overhead | [performance.md §4a](performance.md): no measurable cost for CPU throughput, memory and boot time on 0.1.1 | partly: in the VM, storage and network are up to 94 % slower in Protected Gaming Mode, because the IOMMU is emulated. The cost on real hardware is unknown |
| Reliable and secure operating system updates | Since 0.1.6 an installed system is set to follow `ghcr.io/mattgrass2001-bit/tgos:stable`, and the image carries a rule that requires a signature of one of TGOS's two update keys for every image under `ghcr.io/mattgrass2001-bit` ([installation of 0.1.7](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). The keys are TGOS's own, for update images only. They are not in the boot chain. Signed update from 0.1.6, rollback and refusal of unsigned and foreign images work in a lab VM with a lab registry and a lab key, and TGOS's rule is in force after the update ([update](../evidence/M5/0.1.7/judged-update.txt), [refusal](../evidence/M5/0.1.7/judged-negative.txt), [log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)). A new version that fails its health check at four starts is [replaced by the old one](../evidence/M5/0.1.7/judged-fallback.txt) without a person. A tested version is signed only if GitHub's own build has the digest that the lab's release run recorded ([workflow](../.github/workflows/image.yml)). The scripts for that ran in the lab with the real skopeo against a throw-away registry ([39 facts](../evidence/M4/0.1.7/github-scripts.txt)). On GitHub, the first run for the tag v0.1.7 built both images identical to the tested ones, but a fault of the workflow uploaded them to the developer address, so its sign job refused and nothing was signed. After the fix, the next run built both images identical again and signed them ([lines from the job logs](../evidence/M4/0.1.7/github-publish.txt)). A manual run set `stable` to 0.1.7 at 11:23 CST on 2026-12-10, only after it had checked both images like a PC: readable without a login, the tested digest, and a signature accepted with the keys of 0.1.7 and with those of 0.1.6 ([record](../evidence/M4/0.1.7/github-publish.txt), last section). Then, in a lab VM, a 0.1.6 installed from its lab ISO got 0.1.7 from GitHub's registry by itself ([33 checks](../evidence/M5/0.1.7/github-update.txt)). Only its daily update service ran, with no switch and no other command. It found 0.1.7, loaded it under TGOS's rule (about 1.4 MB were new) and ended without an error. After the restart 0.1.7 ran under the rule, with the verdict `met_on_virtual_tpm`. A timer starts that service every day at 04:00; here the operator started it at once, and the test gave its commands over ssh as root. A signature that matches no key of the PC was refused, and nothing waited for the next start. Bazzite's updater, started over ssh, asked GitHub's registry, found nothing newer, and its own `bootc upgrade` accepted the image under the rule. On the same VM, `ujust tgos-updates nvidia` loaded the NVIDIA image of 0.1.7 from GitHub under the rule; after the restart it ran with the tested digest and the verdict `met_on_virtual_tpm`, and `ujust tgos-updates desktop` brought the desktop image back. The VM has no NVIDIA card ([17 checks](../evidence/M5/0.1.7/github-nvidia.txt)). The first real update from GitHub, 0.1.5 to 0.1.6, had needed one switch to `stable`, because 0.1.5 does not know the keys ([30 checks](../evidence/M5/0.1.6/github-update.txt)). Since 2026-12-09 a developer branch is also set up to publish builds that are signed with the same key but not tested, under names of their own and for a test PC. A signature counts only for the repository it names ([DEVELOPMENT.md](../DEVELOPMENT.md) section 5a) | partly: the update that an installed PC found by itself ran only in a lab VM, and the timer was not seen to start it at 04:00. The NVIDIA image from GitHub ran only in a VM without an NVIDIA card, and no version was taken back on GitHub. There is no fixed schedule: a security fix of Bazzite reaches TGOS only when the project publishes a version. 0.1.7 is on Bazzite 45.20261125, like 0.1.6, and a newer base (45.20261207) exists already (section 5a). An older signed version is accepted. The first change of a 0.1.5 system to the new address is protected by HTTPS only, because 0.1.5 does not know the keys. Both private keys are still on the development PC; the spare belongs offline. GitHub's protections for the public repository are off, among them secret scanning with push protection and rules for `main` and the release tags, and any workflow that someone with push rights adds could read the signing key ([check](../evidence/M4/0.1.6/public-repository-check.txt), [DEVELOPMENT.md](../DEVELOPMENT.md) section 6). The known issues of the helper `ujust tgos-updates` in 0.1.6 are fixed in 0.1.7; a PC that still runs 0.1.6 finds the ways around them in [install-and-recovery.md §6](install-and-recovery.md#6-updates) ([reviews](../evidence/fixes/updates/review-0.1.6.md), [DEVELOPMENT.md](../DEVELOPMENT.md) E-055 and E-057). Not changed: Bazzite's updater app shows the date of the Bazzite base as the last update, on purpose, and it calls the image "bazzite:stable", which belongs to the open item about Bazzite's names (gap 8; [DEVELOPMENT.md](../DEVELOPMENT.md) section 5a) |
| An immutable or integrity-verified system architecture where beneficial | bootc image with a read-only `/usr`. Epic's installer treated TGOS as an immutable system ([test on 0.1.0](../evidence/M7/eac/README.md)). `/usr` is not verified by signature at run time ([R10](threat-model.md)) | done, VIRTUAL |
| Do not rebuild existing components unnecessarily | [Difference to Bazzite](../evidence/M4/0.1.7/desktop/image-diff-vs-bazzite.txt): TGOS adds its own programs, units and settings. Since 0.1.6 it also changes three files of Bazzite: the signature policy, the settings of the updater app, and the rollback helper, which is now a script of TGOS. Since 0.1.7 it also changes Bazzite's terminal greeting, which named Bazzite's image, and Bazzite's terminal tips about going back ([reviews](../evidence/fixes/updates/review-0.1.6.md)) | done |

## 3. Mandatory platform security implementation

### Hardware and boot security

| Brief | Where | Status |
|---|---|---|
| UEFI Secure Boot with an authenticated boot chain | SB-1, SB-2 and K-1 pass on the installed system ([status](../evidence/M5/0.1.7/iso/tgos-iso-status.json)). Secure Boot off is rejected ([N-01](../evidence/M6/tgos-dev-0.1.7/results/N-01.json)) | done, VIRTUAL |
| Physical TPM 2.0 support | Certificate chain of one Intel PTT validated, read under Windows ([evidence](../evidence/physical/intel-ptt-ek-chain.md)). On the same PC, TGOS's replay of the firmware log equals the TPM's values in PCR 0 to 14 ([E-053](../evidence/physical/windows-precheck.md)) | partly: no physical TPM has signed a TGOS quote, and no AMD or discrete TPM was tested. Needs a physical PC |
| Measured boot | MB-1 and MB-2 pass locally and remotely ([attestation](../evidence/M5/0.1.7/iso/tgos-iso-attest.json)) | done, VIRTUAL |
| TPM Platform Configuration Register measurements | The quote covers PCR 0 to 15; the use of each is in [architecture.md §3](architecture.md). A quote over fewer PCRs is rejected ([N-09f](../evidence/M6/tgos-dev-0.1.7/results/N-09f.json)) | done, VIRTUAL |
| Boot event log verification | Forged text and forged digests are rejected ([N-09b](../evidence/M6/tgos-dev-0.1.7/results/N-09b.json), [N-09c](../evidence/M6/tgos-dev-0.1.7/results/N-09c.json)). The parser also reads the 101 logs that one real Windows PC had stored ([E-053](../evidence/physical/windows-precheck.md)) | done, VIRTUAL |
| Cryptographically signed kernels and kernel modules | [Signatures of the base images](../evidence/M4/nvidia-variant-module-signatures.txt). Unsigned and foreign-signed modules are refused ([N-08a](../evidence/M6/tgos-dev-0.1.7/N-08a/enforcement-probe.json)) | done, VIRTUAL |
| Trusted certificate chains | [Well-known boot keys](../data/wellknown-keys/index.json), [TPM manufacturer roots](../data/tpm-roots/README.md). One Intel TPM is the only physical TPM whose chain was checked ([evidence](../evidence/physical/intel-ptt-ek-chain.md)) | done, VIRTUAL |
| IOMMU enforcement and DMA protection | All 6 groups are translated on emulated VT-d. Root cannot switch one to passthrough ([N-11](../evidence/M6/tgos-dev-0.1.7/N-11/downgrade.txt)) | partly: no DMA attack was tried ([X-01](../evidence/M6/tgos-dev-0.1.7/results/X-01.json)), and no real IOMMU was tested. Needs a physical PC and a DMA test card |
| Secure recovery and rollback mechanisms | `bootc rollback` and forward again, each boot attested ([log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)). A version that fails its health check is [taken back by itself](../evidence/M5/0.1.7/judged-fallback.txt). Back from stock Bazzite with [`bootc rollback`](../evidence/M5/0.1.7/judged-leave.txt). By hand: a missing Secure Boot key [repaired](../evidence/M5/0.1.4/by-hand/README.md) (0.1.4), a lost parameter [restored](../evidence/M5/0.1.5/by-hand/README.md) (0.1.5). [Recovery table](install-and-recovery.md). The reviews of 0.1.6 found that a way back alone, by hand or by the health check, does not last on a system that follows the updates, because the daily updater loads the newest version again ([reviews](../evidence/fixes/updates/review-0.1.6.md)). `ujust tgos-updates hold` is the way to stay on a version. With GitHub's registry, `hold` worked on an installed 0.1.7 in a lab VM, with commands over ssh as root: it named both versions and asked, and with the answer no nothing changed; then `hold` made the PC follow `:0.1.7`; after a restart into it and a `bootc rollback`, `hold` again made the running version the next start; the plain helper ended the hold ([log](../evidence/M5/0.1.7/github-update.txt)). Bazzite's own rollback actions are switched off, or replaced by a script of TGOS that explains this and stops, and since 0.1.7 Bazzite's terminal tips about going back are changed too ([changed files](../evidence/M4/0.1.7/desktop/image-diff-vs-bazzite.txt)). By hand on 0.1.6, the Bazzite Portal's rollback and "update track" actions showed that explanation, nothing was rebased and the PC did not restart, and Bazzite's updater app had no rollback card and no Rebase page ([record](../evidence/M5/0.1.6/by-hand/README.md)). When the project moves `stable` back to an older version, `bootc upgrade` loads it for the next start (real bootc in a container, with test images and a test registry: [output](../evidence/fixes/updates/taken-back/back.txt)) | partly: some recovery steps are still marked [UNTESTED], a black screen does not count as a failed start, and nothing stops a rollback to a version with known holes. The known issues of `ujust tgos-updates` in 0.1.6 are fixed in 0.1.7; a PC that still runs 0.1.6 finds the ways around them in [install-and-recovery.md §6](install-and-recovery.md#6-updates) ([DEVELOPMENT.md](../DEVELOPMENT.md) E-055 and E-057). The release build of 0.1.7 ran the helper against the real bootc, ostree and rpm-ostree daemon, in containers of the image, not in a VM ([241 facts in 28 scenarios](../evidence/M4/0.1.7/helper.txt)); in a VM it ran in the test with GitHub's registry above. By hand on 0.1.6, `hold` ended with the registry's "unauthorized" while the packages were private ([record](../evidence/M5/0.1.6/by-hand/README.md)); they were made public later that morning. Then `hold` and its end worked by hand in the desktop of the same VM, each with the desktop's password window ([record](../evidence/M5/0.1.6/by-hand-public/README.md)). When the project gives an older version back to all PCs, a PC that has already loaded the bad version starts it once, and a PC with local rpm-ostree changes gets the older version only on the same Bazzite base, because the image's date field keeps the base's date ([DEVELOPMENT.md](../DEVELOPMENT.md) section 5a) and rpm-ostree refuses an older date without `--allow-downgrade` (real rpm-ostree in a container with test images, not a whole PC: [record](../evidence/fixes/updates/taken-back/README.md)) |

### Kernel security

| Brief | Where | Status |
|---|---|---|
| Linux kernel lockdown in integrity mode | K-3 passes as a measured parameter, and the running kernel agrees ([status](../evidence/M5/0.1.7/iso/tgos-iso-status.json)) | done, VIRTUAL |
| Mandatory kernel module signature verification | [N-08a](../evidence/M6/tgos-dev-0.1.7/N-08a/enforcement-probe.json). A module signed with a key that the user enrolled still loads; SB-3 then fails ([N-07](../evidence/M6/tgos-dev-0.1.7/results/N-07.json)) | done, VIRTUAL |
| Protection against unauthorized kernel modification | Root is refused `/dev/mem`, MSR writes, port access and kexec ([N-08a](../evidence/M6/tgos-dev-0.1.7/N-08a/enforcement-probe.json)), and `/proc/kcore` ([log](../evidence/M7/proton-tgos-0.1.7/protected.txt)) | partly: untested whether root can weaken lockdown with a BPF program ([R6, "Risks and unknowns"](../research/R6-kernel-security.md), [threat model R5](threat-model.md)). A lab VM can answer this. A kernel exploit is not stopped either |
| Disabled kexec in the protected gaming configuration | K-4 passes, and both kexec calls are refused ([N-08a](../evidence/M6/tgos-dev-0.1.7/N-08a/enforcement-probe.json)) | done, VIRTUAL |
| Active BPF Linux Security Module support | K-5: the running kernel lists `bpf` ([status](../evidence/M5/0.1.7/iso/tgos-iso-status.json)). A remote verifier sees only the request | done, VIRTUAL |
| SELinux or an appropriate alternative | K-7: enforcing ([status](../evidence/M5/0.1.7/iso/tgos-iso-status.json)) | done, VIRTUAL |
| Restrictions on unauthorized access to protected process memory | Other processes of the same user cannot attach to a process ([N-08a](../evidence/M6/tgos-dev-0.1.7/N-08a/enforcement-probe.json)) | partly: root and a parent process can still attach. TGOS has no protection of its own for a game's memory; that is left to the vendor's eBPF program ([R4, R5](threat-model.md)) |
| Kernel address space randomization | On in the TGOS kernel, read from a kernel address ([baseline of the sweep](../evidence/fixes/round4c/lead/param_sweep-intel.txt)). `nokaslr` is rejected (K-6) | done, VIRTUAL |
| Appropriate CPU and hardware memory protections | CPU-1: SMEP, SMAP and UMIP active ([status](../evidence/M5/0.1.7/iso/tgos-iso-status.json)) | partly: the VM's CPU does not show CET (shadow stack, IBT), so it was not tested. CPU-1 does not count in the verdict |

### Attestation

| Brief | Where | Status |
|---|---|---|
| Hardware-backed attestation architecture that shows the system's integrity to an independent verifier | [attestation-protocol.md](attestation-protocol.md), [P-02](../evidence/M6/tgos-dev-0.1.7/results/P-02.json), [P-03](../evidence/M6/tgos-dev-0.1.7/results/P-03.json) | done, VIRTUAL |
| Development verifier that validates TPM quotes, boot measurements, certificate chains and the security configuration | [src/tgos/verifier](../src/tgos/verifier/service.py), [signed result](../evidence/M5/0.1.7/iso/tgos-iso-attest.json) | done, VIRTUAL |
| Attestation fails when security requirements are violated | Rejections N-01 to N-12 in the [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) | partly: an old signed kernel and a changed initrd are accepted ([R10](threat-model.md)). A dishonest machine can hide that its IOMMU is inactive or that runtime protection is off. A relayed quote from another machine verifies ([X-05](../evidence/M6/tgos-dev-0.1.7/results/X-05.json)) |
| Clearly distinguish local verification from acceptance by anti-cheat providers | Disclaimer in every [result](../evidence/M5/0.1.7/iso/tgos-iso-attest.json), labels in the [dashboard](../evidence/dashboard/screens/tgos-0.1.7-protected/light/overview-full.png) | done |
| Never fabricate attestation results or impersonate another operating system | A virtual TPM never gives `met` ([N-12](../evidence/M6/tgos-dev-0.1.7/results/N-12.json)). [R7 §5](../research/R7-wine-proton-anticheat.md) draws the line for Wine, and TGOS changes nothing there | done |

## 4. Anti-cheat compatibility engineering

| Brief | Where | Status |
|---|---|---|
| Prioritize full compliance with Epic's documented EAC Linux v2 platform requirements | All 12 checks for Epic's list hold; the TPM check warns because the TPM is virtual ([P-02](../evidence/M6/tgos-dev-0.1.7/results/P-02.json), [final-report.md §3](final-report.md)). This is TGOS's reading of the list. Bazzite's own check, `ujust check-anticheat`, passes [10 of 10](../evidence/M5/0.1.4/by-hand/23-bazzite-check-anticheat-10-of-10.png) on 0.1.4. Epic's verdict has never been seen | done, VIRTUAL |
| Investigate Linux-native guarantees equivalent to those of Windows | [R3 §5](../research/R3-windows-platform-security-and-maa.md), [architecture.md §8](architecture.md), [matrix](requirements-matrix.md) section C. Result: good for boot and TPM, no equivalent of VBS/HVCI | done |
| Evaluate which Windows security APIs and interfaces compatibility layers can legitimately support | [R7 §3-5](../research/R7-wine-proton-anticheat.md) | done |
| Identify where cooperation from anti-cheat vendors is necessary | [research-report.md §4](research-report.md), [vendor-submission.md §7-8](vendor-submission.md) | done |
| Do not disable, patch out, deceive or circumvent anti-cheat mechanisms | [EAC service test](../evidence/M7/eac/README.md), [anti-cheat environments](game-compatibility-matrix.md) | done |
| Document the precise blocker and propose a viable integration architecture | [research-report.md §4.5 and §4.6](research-report.md): blockers B1 to B10, architectures A to D. Nothing of B, C or D was built with a vendor | done |

## 5. Protected Gaming Mode

| Brief | Where | Status |
|---|---|---|
| A protected gaming configuration that can be selected during boot | It is the default boot entry, and `tgos mode` switches for the next boot ([N-05](../evidence/M6/tgos-dev-0.1.7/results/N-05.json), [protected-gaming-mode.md §4](protected-gaming-mode.md)). [General mode](../evidence/M5/0.1.4/by-hand/27-key-deleted-and-general-mode-chosen-by-hand.png) and the [previous deployment](../evidence/M5/0.1.4/by-hand/21-previous-deployment-chosen-by-hand.png) in Protected Gaming Mode were chosen by hand in the boot menu of 0.1.4 | done, VIRTUAL |
| Enforce all relevant integrity requirements and prevent unauthorized changes that would invalidate trust | [Runtime checks](../evidence/M5/0.1.7/runtime-checks.txt), [N-08a](../evidence/M6/tgos-dev-0.1.7/N-08a/enforcement-probe.json), [N-11](../evidence/M6/tgos-dev-0.1.7/N-11/downgrade.txt) | partly: many changes are detected, not prevented. Root can switch off TGOS's own services for the next boot, enroll a key or replace the initrd. The last one is not even detected ([R9, R10](threat-model.md)) |
| A separate general-purpose boot configuration | General (developer) mode ([N-08b](../evidence/M6/tgos-dev-0.1.7/results/N-08b.json)) | done, VIRTUAL |
| The transition preserves the integrity of measured boot | Every switch is a reboot with new measurements. A kexec from General mode into the protected command line is rejected ([N-06](../evidence/M6/tgos-dev-0.1.7/results/N-06.json)) | done, VIRTUAL |
| A graphical security dashboard | [src/tgos/dashboard](../src/tgos/dashboard), pictures of [Protected](../evidence/dashboard/screens/tgos-0.1.7-protected/light/overview-full.png) and [General](../evidence/dashboard/screens/tgos-0.1.7-general/light/overview-full.png) mode. Both restart buttons worked by hand on 0.1.4 ([record](../evidence/M5/0.1.4/by-hand/README.md)) | done, VIRTUAL |
| Secure Boot status | Tile "Secure Boot" ([picture](../evidence/dashboard/screens/tgos-0.1.7-protected/light/overview-full.png)), from SB-1 | done, VIRTUAL |
| TPM status | Tile "TPM 2.0". It fails without a TPM ([N-02](../evidence/M6/tgos-dev-0.1.7/N-02/dashboard-model.json)) | done, VIRTUAL |
| Kernel signature status | Tile "Kernel signature", from K-1 | done, VIRTUAL |
| Kernel module integrity | Tile "Kernel module integrity", from K-2: enforcement and the kernel's "unsigned module" mark. It does not list each module's signer | done, VIRTUAL |
| IOMMU status | Tile "IOMMU (DMA protection)". It fails in General mode ([picture](../evidence/dashboard/screens/tgos-0.1.7-general/light/checks-full.png)) | done, VIRTUAL |
| Measured boot status | Tile "Measured boot", from MB-1 and MB-2 | done, VIRTUAL |
| Kernel lockdown status | Tile "Kernel lockdown". It fails in General mode ([picture](../evidence/dashboard/screens/tgos-0.1.7-general/light/checks-full.png)) | done, VIRTUAL |
| BPF LSM status | Tile "BPF LSM", from K-5 | done, VIRTUAL |
| Attestation status | Tile "Remote attestation" and an [own page](../evidence/dashboard/screens/tgos-0.1.7-protected/light/attestation-window.png) | done, VIRTUAL |
| Game-specific platform readiness | [Games page](../evidence/dashboard/screens/tgos-0.1.7-general/light/games-window.png): readiness of this PC and the publisher's status are separate lines | done, VIRTUAL |
| Failed security checks and remediation instructions | [All checks, General mode](../evidence/dashboard/screens/tgos-0.1.7-general/light/checks-full.png) | done, VIRTUAL |
| Every reported status reflects actual measurements, not configuration assumptions | The checks read the TPM-bound boot log and the running kernel, and each shows its basis ([picture](../evidence/dashboard/screens/tgos-0.1.7-protected/light/overview-full.png)) | partly: K-8 concludes from a missing `nokaslr` that kernel randomization is on; it does not measure it. In a remote result, IOMMU, BPF LSM and runtime protection rest on the measured request and the machine's own report |

## 6. Virtual machine development and testing

| Brief | Where | Status |
|---|---|---|
| Use an appropriate virtualization platform | QEMU/KVM in WSL2 ([DEVELOPMENT.md](../DEVELOPMENT.md) D-001, E-004) | done |
| UEFI firmware | OVMF, [vm-create.sh](../lab/vm-create.sh) | done |
| Secure Boot support | On with Microsoft's keys during the [installation](../evidence/M5/0.1.7/iso/tgos-iso-install.txt) | done |
| Virtual TPM 2.0 | swtpm with a certificate of the lab's own CA ([installation log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)) | done |
| Configurable virtual hardware | TPM, IOMMU and Secure Boot can be switched off. The [security suite](../evidence/M6/tgos-dev-0.1.7/security-report.md) uses this in N-01, N-02 and N-03a | done |
| Snapshot and rollback functionality | [vm-snapshot.sh](../lab/vm-snapshot.sh) saves disk, firmware variables and TPM together. The suite [ends with a revert](../evidence/M6/tgos-dev-0.1.7/phases/final/after-revert.txt) | done |
| Test operating system installation | Unattended installation of 0.1.7 in German with the real MokManager step ([result](../evidence/M5/0.1.7/iso/judged-install.txt), [log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)). The delivered ISO of 0.1.5 was installed by hand with an encrypted disk; a second disk stayed bit-identical ([record](../evidence/M5/0.1.5/by-hand/README.md)). The delivered ISO of 0.1.6 was installed by hand too, with an encrypted disk; the other disk stayed bit-identical after the installation and after the first start ([record](../evidence/M5/0.1.6/by-hand/README.md)). The ISO of 0.1.7 was not installed by hand | done, VIRTUAL |
| Test security enforcement | [N-08a](../evidence/M6/tgos-dev-0.1.7/results/N-08a.json), [runtime checks](../evidence/M5/0.1.7/runtime-checks.txt) | done, VIRTUAL |
| Test kernel configuration | [Parameters and kernel](../evidence/M4/0.1.7/desktop/kargs-and-kernel.txt). A sweep booted the kernel with 4,471 words ([Intel](../evidence/fixes/round4c/lead/param_sweep-intel.txt), [AMD](../evidence/fixes/round4c/lead/param_sweep-amd.txt)), on a protected line typed in by hand. Run again on 2026-12-10 with TGOS's real protected line and the same kernel as 0.1.7, 4,509 words for each IOMMU type showed no new gap in the verdict ([record](../evidence/fixes/sweep-real-line/README.md), [DEVELOPMENT.md](../DEVELOPMENT.md) E-058) | done, VIRTUAL |
| Test boot integrity | N-01, N-06, N-07 and N-10 in the [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) | done, VIRTUAL |
| Test attestation | P-02 to P-04 and N-09a to N-12 in the [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) | done, VIRTUAL |
| Clearly distinguish virtual from physical validation | Verdict `met_on_virtual_tpm`, label VIRTUAL in documents, reports and the [dashboard](../evidence/dashboard/screens/tgos-0.1.7-protected/light/overview-full.png) | done |
| Do not conceal virtualization or claim that a virtual TPM establishes trust | VIRT-1 in every [result](../evidence/M5/0.1.7/iso/tgos-iso-attest.json), [N-12](../evidence/M6/tgos-dev-0.1.7/results/N-12.json) | done |
| Perform positive and negative security tests | 5 positive and 25 negative tests pass. 5 more cannot run in this lab ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md)) | done, VIRTUAL |
| Confirm that insecure configurations are correctly rejected | The same [report](../evidence/M6/tgos-dev-0.1.7/security-report.md) | partly: the suite has no test with an old signed kernel or a changed initrd. Both would be accepted ([R10](threat-model.md)) |

## 7. Compatibility and performance testing

| Brief | Where | Status |
|---|---|---|
| A repeatable testing framework | [bench/](../bench/run.py), [release-all.sh](../lab/release-all.sh), [security suite](../tests/system/README.md) | done, VIRTUAL |
| Boot reliability | 10 of 10 boots clean on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | done, VIRTUAL |
| Security enforcement | [Security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) | done, VIRTUAL |
| Graphics driver functionality | Vulkan, GLX and EGL with software rendering ([report](../evidence/M7/run-20261203-tgos011/report.md)) | partly: no driver of a real graphics card has drawn anything. Needs a physical PC |
| DirectX-to-Vulkan compatibility | Direct3D 9 to 12 under Proton, pixels read back, in [Protected](../evidence/M7/proton-tgos-0.1.7/protected.txt) and [General](../evidence/M7/proton-tgos-0.1.7/general.txt) mode. One triangle each, not a game | done, VIRTUAL |
| CPU and GPU performance | CPU: no significant difference on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | partly: GPU performance was never measured. The scores in the report come from the CPU |
| Gaming latency | Frame times of small test programs on 0.1.1, with software rendering ([report](../evidence/M7/run-20261203-tgos011/report.md)). Protocol for real hardware: [performance.md §2.3](performance.md) | partly: no game, no GPU and no input-to-screen latency. Wake-up latency was never compared between the modes on TGOS |
| Memory overhead | No difference after boot on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | done, VIRTUAL |
| Operating system stability | 10 minutes of load per mode without an error on 0.1.1 ([report](../evidence/M7/run-20261203-tgos011/report.md)) | partly: 10 minutes say little about stability. No longer run exists |
| Update reliability | Update, rollback and roll-forward for each version from 0.1.1 to 0.1.7 ([0.1.7](../evidence/M5/0.1.7/judged-update.txt), with a lab registry and a lab key). A failing update is [taken back by itself](../evidence/M5/0.1.7/judged-fallback.txt). The test of an update from GitHub's registry (`lab/github-update-test.sh`) passed with 30 checks: 0.1.5 was switched once to GitHub's address and loaded the 0.1.6 image that GitHub had signed ([log](../evidence/M5/0.1.6/github-update.txt)). It passed again with 33 checks: a 0.1.6 installed from its lab ISO found 0.1.7 by itself. Only its daily update service ran, with no switch and no other command, and after a restart 0.1.7 ran ([log](../evidence/M5/0.1.7/github-update.txt)). The operator started that service at once instead of waiting for its timer at 04:00 | done, VIRTUAL |
| Compatibility with officially supported anti-cheat test environments | [List of environments](game-compatibility-matrix.md) and what each needs | not done: none was used. They need an Epic or Steam account, a developer agreement or a physical PC. The project lead can arrange that |
| Do not claim that a game is supported because it launches | No title is "fully verified", and the [definition](game-compatibility-matrix.md) asks for a protected online session | done |
| Categorize game compatibility in five categories | [Matrix](game-compatibility-matrix.md): 0 fully verified, 21 platform requirements satisfied, 7 pending authorization, 13 blocked, 2 not tested. For 20 of the 21, no vendor publishes platform requirements, so the category says little about TGOS | done |

## 8. Deliverables

| Brief | Where | Status |
|---|---|---|
| A functioning operating system prototype | [Release test](../evidence/M5/0.1.7/summary.txt), [installation](../evidence/M5/0.1.7/iso/judged-install.txt) | done, VIRTUAL |
| Bootable installation ISO | [Artifacts of 0.1.7](../evidence/M4/0.1.7/iso/artifacts.txt), record `iso-interactive`; file in `release/`. Of 0.1.7 the unattended variant was started and installed, in the lab and without a person ([result](../evidence/M5/0.1.7/iso/judged-install.txt)). The delivered ISO of 0.1.7 was not installed by hand and not written to a stick; it is built the same way as that of 0.1.6. The delivered ISO of 0.1.6 was started in a VM as a USB stick with Secure Boot on and installed by hand ([record](../evidence/M5/0.1.6/by-hand/README.md)), as that of 0.1.5 had been ([record](../evidence/M5/0.1.5/by-hand/README.md)). The 0.1.6 ISO was written to one real USB stick and read back, identical bit by bit ([log](../evidence/physical/usb-stick-0.1.6.txt)). No PC has been started from it. Neither ISO is published | done, VIRTUAL |
| Complete source repository | [README.md](../README.md), repository map | partly: all sources are there, but there is no licence; that is the project lead's decision. The folder became a Git repository only on 2026-12-08, so the earlier history is only in [DEVELOPMENT.md](../DEVELOPMENT.md) |
| Reproducible build system | The desktop image is bit-identical when rebuilt in the lab, also with other file times ([evidence](../evidence/M4/0.1.7/desktop/reproducibility.txt)). On another machine, GitHub's two builds for the tag v0.1.7 (runs 48595610499 and 48599177880, from two commits that differ only in files that do not go into the images) gave the digests of both images that the lab's release run recorded ([lines from GitHub's job logs](../evidence/M4/0.1.7/github-publish.txt), [DEVELOPMENT.md](../DEVELOPMENT.md) E-057 and E-059; the lab's digests are in [tested-images.json](../release/tested-images.json)) | partly: the ISOs are not bit-reproducible. The lab's own rebuild compares only the desktop image; the NVIDIA image was compared only with GitHub's build |
| Virtual machine test environment | [lab/](../lab) | done |
| Automated security validation suite | [Suite](../tests/system/README.md), [report](../evidence/M6/tgos-dev-0.1.7/security-report.md), [unit tests](../evidence/M4/0.1.7/unit-tests.txt): 1,717 pass, 1 is skipped | done, VIRTUAL |
| Security readiness dashboard | Section 5 above | done, VIRTUAL |
| Architecture documentation | [architecture.md](architecture.md) | done |
| Threat model | [threat-model.md](threat-model.md) | done |
| Game compatibility matrix | [game-compatibility-matrix.md](game-compatibility-matrix.md), 43 titles | done |
| Performance benchmarks | [performance.md](performance.md) | partly: measured on the Fedora prototype and on 0.1.1, without a GPU. The full benchmark was not repeated on 0.1.6 or 0.1.7 |
| Installation and recovery instructions | [install-and-recovery.md](install-and-recovery.md). Installer, first start, missing Secure Boot key and extra key were done by hand ([0.1.4](../evidence/M5/0.1.4/by-hand/README.md), [0.1.5](../evidence/M5/0.1.5/by-hand/README.md)); installer and first start again with [0.1.6](../evidence/M5/0.1.6/by-hand/README.md). One real USB stick was written and read back with the project's own tool ([log](../evidence/physical/usb-stick-0.1.6.txt)). With GitHub's registry, these update steps of the guide worked on an installed system in a lab VM, with commands over ssh as root: the change of a 0.1.5 system to `stable` ([log](../evidence/M5/0.1.6/github-update.txt)); on 0.1.7 `sudo bootc upgrade`, the plain `ujust tgos-updates`, and `hold` and its end; the daily update that the guide describes, which loaded 0.1.7 on a 0.1.6 by itself, started at once by the operator ([log](../evidence/M5/0.1.7/github-update.txt)); and on 0.1.7 `ujust tgos-updates nvidia` and `desktop`, in a VM without an NVIDIA card ([log](../evidence/M5/0.1.7/github-nvidia.txt)) | partly: some steps are still marked [UNTESTED], such as starting a real PC from the stick, custom partitioning and the basic graphics mode. Not shown for updates: following the developer builds, a version taken back on GitHub, and the timer that starts the daily update. Of the helper, only the plain `ujust tgos-updates` and `hold` were run by hand on 0.1.6: the first answered "Image specification is unchanged.", and `hold` ended with the registry's "unauthorized", because the packages were still private ([record](../evidence/M5/0.1.6/by-hand/README.md)). They were made public later that morning. Then `hold` and its end worked by hand in the desktop of the same VM, each with the desktop's password window ([record](../evidence/M5/0.1.6/by-hand-public/README.md)) |
| Documentation of unresolved technical and publisher-dependent blockers | [final-report.md §4](final-report.md), [research-report.md §4.5](research-report.md), [threat-model.md §7](threat-model.md) | done |
| Technical submission suitable for review by Epic and other vendors | [vendor-submission.md](vendor-submission.md). Prepared, not sent. The evidence it links to is in the repository, which has been public since 2026-12-10 ([check](../evidence/M4/0.1.6/public-repository-check.txt)) | done |

## 9. Execution instructions

| Brief | Where | Status |
|---|---|---|
| Work autonomously and iteratively | [DEVELOPMENT.md](../DEVELOPMENT.md) §4: versions 0.1.0 to 0.1.7, six review rounds and the later reviews in E-049, E-052, E-054 and E-055 | done |
| Do not stop after research or a plan | [Release build](../evidence/M4/0.1.7/release.txt), [release test](../evidence/M5/0.1.7/summary.txt) | done |
| For each problem: root cause, existing solutions, implementation, test, documentation, next requirement | [DEVELOPMENT.md](../DEVELOPMENT.md) §4. Example: E-029 (cause and fix), E-035 (failing test), E-037 and E-038 (fix confirmed) | done |
| Maintain a persistent DEVELOPMENT.md | [DEVELOPMENT.md](../DEVELOPMENT.md): decisions, experiments with failures, milestones, remaining tasks | done |
| Prefer measurable results, and never mark a requirement as completed without evidence | Links in [DEVELOPMENT.md](../DEVELOPMENT.md) and [final-report.md](final-report.md). Two audits still had to correct 98 statements ([results](../evidence/docs-pass/results.md)) and 66 more ([last audit](../evidence/docs-pass/final-audit.md)) | done |
| Do not treat Linux limitations as insurmountable; investigate them from first principles | Runtime lock for the IOMMU ([experiment](../evidence/M4/iommu-lock-experiment-fc45.txt)), parameter sweep ([DEVELOPMENT.md](../DEVELOPMENT.md) E-044), [R3 §5](../research/R3-windows-platform-security-and-maa.md) on kernel integrity | done |
| Ultimate objective: Linux as a trustworthy, high-performance platform for competitive AAA games, with assurances comparable to Windows or better | [threat-model.md §6](threat-model.md) | not done: no physical PC, no game and no vendor's acceptance, and Linux has no VBS/HVCI equivalent on bare metal. It needs test machines, the vendors and upstream kernel work |
| Begin with the host, the requirements, the foundation and the virtual environment, then implement | [DEVELOPMENT.md](../DEVELOPMENT.md) §1 to §3, milestones M0 to M2 | done |
