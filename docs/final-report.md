# TGOS (Trusted Gaming OS): project report

**Date:** 2026-12-08. **Version:** TGOS 0.1.5. **Scope:** the [brief](project-brief.md) "Develop a Trusted Gaming Linux Distribution". [brief-coverage.md](brief-coverage.md) compares the
project with it point by point.

**How to read it.** Results point to evidence in this repository, by a link or by number. "E-0xx" is a row in the development log,
[DEVELOPMENT.md](../DEVELOPMENT.md). "VIRTUAL" means QEMU/KVM, OVMF Secure Boot, an swtpm virtual TPM and an emulated IOMMU in the lab.
**No physical PC has run TGOS yet.** That is the largest gap, and §8 says how to close it.

## 1. Bottom line

1. **On virtual hardware, a Linux distribution meets the eight platform requirements Epic has published for EAC Linux v2, judged by TGOS's own
   checks, with keys whose owners are on Epic's list.** TGOS does it by default and adds no signing key of its own to the boot path; the user confirms
   Universal Blue's key once. Epic names key owners, not certificates, and has not confirmed that a derived image like TGOS counts.
   TGOS is Bazzite (bootc image, Universal-Blue-signed kernel, Microsoft → Fedora shim → Fedora GRUB) with one structural change: **Protected Gaming Mode is the default boot.** Every required kernel
   parameter is on the command line that GRUB measures into the TPM (PCR 8). A separate **General (developer) mode** stays available, and the
   measurements tell the two apart.
2. **This was shown on the real TGOS image, on virtual hardware** (0.1.5: E-052):
   - local status and signed remote attestation report `met_on_virtual_tpm`, the best verdict that TGOS's verifier gives a virtual TPM;
   - General mode is `not_met`, and so is each manipulated boot of the security suite that weakens a protection. An added `lockdown=none`, which the
     kernel ignores, only gives a warning (N-04). All 30 tests that a VM lab can run pass;
   - a signed update, a rollback and a roll-forward keep Protected Gaming Mode. Unsigned and foreign-signed images are refused once the system has a
     signature rule; the lab adds that rule with a lab key, the image does not ship one;
   - an installation ends in the same protected state, with Secure Boot on and the real key confirmation: by hand with mouse and keyboard from the delivered ISO, started as a USB stick, in English with a German keyboard and an
     encrypted disk ([record](../evidence/M5/0.1.5/by-hand/README.md)), and without a person from a separate lab ISO, in German ([judgement](../evidence/M5/0.1.5/iso/judged-install.txt)). "By hand" was the project's AI assistant, not a human tester;
   - a new version that fails its health check is replaced by the previous one without anybody doing anything (greenboot, from Bazzite). The lab made the check fail on purpose ([log](../evidence/M5/0.1.5/fallback.txt));
   - Bazzite's own EAC Linux v2 check, `ujust check-anticheat`, which this project did not write, passes all of its 10 checks on TGOS 0.1.4 (E-051, not repeated on 0.1.5). It does not say that the TPM is virtual;
   - a real Proton stack (GE-Proton in Valve's Steam Linux Runtime, with its own Wine, DXVK and VKD3D-Proton) runs small Direct3D 9 to 12 test programs
     in Protected Gaming Mode, rendered on the CPU;
   - after `bootc switch` to stock Bazzite, the Bazzite system has no TGOS parameter, program, service or General-mode entry. The state folder
     `/var/lib/tgos` stays, and TGOS stays in the boot menu as the previous version; `bootc rollback` brings it back, protected.
3. **The anti-cheat side now exists.** Since 2026-12-02 Fortnite runs on Linux with EAC v2 (beta, Proton, Epic Games Launcher), and Bazzite is
   among the distributions Epic tested (E-024). TGOS is not. Epic's EAC service installed on TGOS 0.1.0 in Protected Gaming Mode and started by hand
   (E-031; no game, VIRTUAL; not repeated on later versions).
4. **What only others can do:** Epic's server has to accept a TGOS machine; publishers have to enable EAC or BattlEye on Linux per title; RICOCHET,
   Vanguard, FACEIT and Javelin have no Linux client. **What no distribution can do today:** hypervisor-enforced kernel integrity like
   Windows' VBS/HVCI, proof that the IOMMU hardware is really active, and defence against attacks on the TPM's wires or a relayed attestation.
5. **Judging a measured boot correctly is the hard part.** Six review rounds, the last five with a separate prover, found and closed real bypasses in TGOS's
   own verifier (§5, §6). Known gaps remain: a changed initrd or an old signed kernel still passes (§7). Several findings may matter to other Linux
   attestation verifiers, and the vendor submission offers them.

## 2. Deliverables (brief §8)

| Deliverable | Where | Status |
|---|---|---|
| Bootable installation ISO | `release/tgos-45.20261125-tgos.0.1.5-x86_64-installer.iso`, built by `lab/image-iso.sh` | 6,191,710,208 bytes, SHA-256 `b29759b448e05f40a209f02adfe257fb44120129a113dd6608e578981e3f6c3f`. All 1,013 RPMs in the ISO build's cache carry a valid signature of the Fedora 45 key. Installed from this file by hand in a VM with two disks: it ticks no disk by itself if there are several, and the disk that was not chosen stayed as it was, bit by bit (E-052). No physical PC has started it, and nobody has written it to a real USB stick. There is no ISO of the NVIDIA image |
| Complete source repository | this repository ([README.md](../README.md)) | Attester, verifier, policy, dashboard, image, installer, lab, bench, tests. It has no licence yet: that is the project lead's decision |
| Reproducible build | `lab/image-build.sh` (no network, base pinned by digest, `--repro-check`) | Desktop image: a rebuild without cache on the same machine gives the identical image ID ([evidence](../evidence/M4/0.1.5/desktop/reproducibility.txt)). The ISOs are not bit-reproducible (Fedora's live repositories, random file-system IDs) |
| VM test environment | `lab/` (WSL2, QEMU/KVM, OVMF Secure Boot, swtpm with EK certificates, emulated VT-d, snapshots, MokManager automation) | Working. `lab/release-all.sh` runs a whole release without a person: 0.1.4 in 70 minutes (E-050), 0.1.5 in 88. The second run stopped once, because other work in the lab had used up its memory, and was continued at the same step. The delivered ISO was built again after that run (E-052). `lab/vm-display.py` operates a VM's screen with mouse and keyboard |
| Automated security validation | `tests/system/securitysuite` (35 system tests) and `tests/` (unit tests) | 30 system tests pass on 0.1.5, the other 5 cannot run in a VM lab (E-052); 1,546 unit tests pass, 1 is skipped ([log](../evidence/M4/0.1.5/unit-tests-final.txt)) |
| Security dashboard | `src/tgos/dashboard` (GTK4/libadwaita) with a root helper service, in the image | Runs on the image. Pictures of [Protected Gaming Mode](../evidence/dashboard/screens/tgos-0.1.5-protected/light/overview-full.png) and [General mode](../evidence/dashboard/screens/tgos-0.1.5-general/light/overview-full.png). Used by hand on the desktop, with its restart buttons, on 0.1.4 (E-051) |
| Architecture documentation | [architecture.md](architecture.md), [protected-gaming-mode.md](protected-gaming-mode.md), [attestation-protocol.md](attestation-protocol.md) | Current; audited against code and evidence for 0.1.2 and 0.1.3 (§5), then moved to 0.1.5 |
| Threat model | [threat-model.md](threat-model.md) | Current: threats per component, residual risks R1-R14 |
| Game compatibility matrix | [game-compatibility-matrix.md](game-compatibility-matrix.md), from `data/games/games.yaml` | 43 titles, none run on TGOS: 0 fully verified, 21 platform requirements satisfied, 7 pending publisher authorization, 13 blocked by proprietary OS dependencies, 2 not tested. Of the 21, only Fortnite has published platform security requirements; the other 20 run through Proton or a native client and publish none, so their status says nothing about TGOS's protections |
| Performance benchmarks | [performance.md](performance.md), `bench/` | Fedora prototype and TGOS 0.1.1, VIRTUAL, no GPU (§5) |
| Install and recovery instructions | [install-and-recovery.md](install-and-recovery.md) | Current. Most steps were done by hand in a VM and corrected by what the screens showed; what nobody has tried is marked `[UNTESTED]` |
| Check of a PC before the installation | [`tools/check-windows-pc.py`](../tools/check-windows-pc.py) | Read-only, runs on Windows without administrator rights. On the one physical PC it has run on it finds nothing to change ([result](../evidence/physical/windows-precheck.md)) |
| Documented blockers | §4; [requirements-matrix.md](requirements-matrix.md) (89 rows; all but one optional Windows feature are classified) | Current |
| Submission to anti-cheat vendors | [vendor-submission.md](vendor-submission.md) | Draft. **Not sent**: that is the project lead's decision |
| Development log | [DEVELOPMENT.md](../DEVELOPMENT.md) | Decisions D-001..D-009, experiments E-001..E-053, failures included |

## 3. EAC Linux v2 requirements on TGOS

| # | Requirement | How TGOS meets it | Lab result (VIRTUAL) | On a physical PC |
|---|---|---|---|---|
| 1 | Kernel and modules signed with well-known keys | Bazzite's Universal-Blue-signed kernel, unchanged (the build compares the boot files). Out-of-tree modules, the NVIDIA ones included, carry the same key (E-027, E-041); in-tree modules are signed with the key built into that kernel | pass (K-1, K-2, SB-2) | untested |
| 2 | TPM 2.0 | The verifier classifies the EK certificate chain as physical, virtual or untrusted, and proves that the signing key lives in that TPM (credential activation) | warning: virtual, as designed (TPM-1) | only the EK certificate chain of one Intel PTT (E-015) |
| 3 | Secure Boot, only well-known keys | Factory keys; the installer queues only the Universal Blue key; SB-3 binds the enrolled keys to PCR 14 | pass (SB-1..SB-3) | untested |
| 4 | Measured boot | Firmware log, GRUB's measurements in PCR 8 and 9, IMA's seal over the boot registers, reference lists for shim and GRUB | pass (MB-1, MB-2) | only that TGOS's parser gets from the firmware log of one Windows PC exactly the values in its TPM (E-053) |
| 5 | IOMMU on, no passthrough | `intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma`, and a runtime lock against changing a device group's IOMMU domain type | pass (IO-1, IO-2); the downgrade as root is refused (N-11) | untested |
| 6 | `lockdown=integrity` at boot | measured parameter | pass (K-3) | untested |
| 7 | kexec disabled at boot | `sysctl.kernel.kexec_load_disabled=1` | pass (K-4) | untested |
| 8 | BPF LSM active | measured `lsm=` list with `bpf` | pass (K-5) | untested |

TGOS counts two things on top of Epic's list (decision D-009): no weakening or boot-controlling word on the measured command line (K-6), and, on
its own protected boots, runtime enforcement (PM-2). Without them, root could add `init=/bin/sh` to the genuine protected entry and still "meet"
every item above.

## 4. Blockers, classified (brief §1)

- **Publisher authorization.** Only the vendor can change these:
  - Epic's server-side acceptance of TGOS machines;
  - EAC v2 for titles other than Fortnite, which Epic opens to other developers later;
  - EAC and BattlEye on Proton per title (Rust, Destiny 2, Rainbow Six Siege, GTA Online, …);
  - Fortnite tournaments on Linux;
  - Secure Boot on Valve's Steam Deck.
- **Technical incompatibility:**
  - Windows-only anti-cheat: RICOCHET, Vanguard, FACEIT and EA Javelin are Windows kernel drivers without a Linux client. The matrix lists four more
    systems without a Linux path (PUBG, Delta Force, MapleStory, Roblox);
  - Windows-specific attestation (Microsoft Azure Attestation);
  - handhelds: lockdown blocks TDP control on Bazzite's handheld path (D-006).
- **Platform security deficiency:**
  - Solved by TGOS's defaults: implicit or missing lockdown, kexec enabled, IOMMU off in the kernel or in passthrough (the firmware switch stays the user's), an unmeasured list of security modules,
    a measured setting that the distribution silently lowered after boot (E-029).
  - Detected, not prevented: a foreign enrolled key. Modules signed with it load even in Protected Gaming Mode. SB-3 fails, and a boot-time check warns (N-07, R9).
  - Open in TGOS: no reference values for the kernel and the initrd (R10).
  - Structural, not solvable by a distribution: no VBS/HVCI equivalent on bare metal, no routine revocation of old signed kernels, user space that is
    not measured (R10), IOMMU hardware state that no measurement shows (R14).

## 5. Validation

- **Unit tests:** 1,546 unit tests pass, 1 is skipped. They include logs and quotes recorded from virtual TPMs, not made by hand:
  Fedora 45 (GRUB, UKI, MokManager, MokPolicy) and both TGOS modes.
- **Security suite:** 35 system tests; 30 can run in the lab. Fedora prototype 30 of 30 (E-021); 0.1.0 29 of 30, a real bug (E-029, E-035); 0.1.1 29 of 30, then 30 of 30
  after a wrong expectation in the test was corrected and that test was run again (E-038); 0.1.2 to 0.1.5 30 of 30 (E-045, E-048, E-050, E-052). The other 5: four need physical
  hardware, and the live relay of an attestation is a known limit of TPM attestation.
- **Release test:** signed update, refusal of unsigned and foreign-signed images, rollback, roll-forward, runtime enforcement, leaving TGOS, NVIDIA image without a GPU; new in 0.1.5: an update that fails its health check, and coming back from Bazzite. Recorded by
  `lab/release-test.sh`, judged by `lab/release_judge.py`. 0.1.2: E-045, 0.1.3: E-048, 0.1.4: E-050, 0.1.5: E-052.
- **Installation:** from the unattended lab ISO onto an empty disk with Secure Boot on, including the MokManager step a user has to confirm (0.1.0: E-030, 0.1.2: E-046, 0.1.3: E-048, 0.1.4: E-050, 0.1.5 in German: E-052).
- **Tried by hand:** TGOS installed and used with mouse and keyboard through a VM's screen: three installations with 0.1.4, two from the delivered ISO and one from a test ISO with language screens (E-051), and one from the delivered ISO of 0.1.5 (E-052). It found what no automatic test had shown: **on a system that was not set up in English
  TGOS judged itself NOT MET**, because a service recognised the kernel's refusal by its English text; an installer without a choice of language, keyboard and time zone; a boot menu of one second; and advice that could not help.
- **Ordinary honest machines:** because the lab's machines had been too much alike to show this, five reviewers looked for more ordinary configurations that TGOS would treat wrongly, each checked by a skeptic ([results](../evidence/fixes/hands-on/honest-machines.md)).
  17 of 22 situations were confirmed, none as common as the language bug. For 12 of them 0.1.5 changes the program, the installer or the advice; the other 5 are only documented.
  One stays NOT MET although the PC is honest: a firmware that writes an incomplete log (R13).
- **Proton:** GE-Proton with its own DXVK and VKD3D-Proton in Valve's container, on the image as installed, in both modes (E-047, E-048, E-050, E-052). Direct3D 9, 10, 11 and 12 each draw a
  triangle whose pixels are read back. Software rendering, no game.
- **Parameter sweep:** the TGOS kernel was booted once with every name in its parameter tables, in several value forms: 4,471 words on emulated VT-d and the same on emulated
  AMD-Vi. 101 words visibly changed a protection: 73 are rejected, 28 are accepted for a written reason. A unit test keeps it that way (E-044).
- **Performance (0.1.1, VIRTUAL, no GPU, E-040):** no measurable cost in boot time, memory after boot, CPU and memory throughput. Storage and network are far slower in
  protected mode **in the VM** (4k random read -94 %, TCP send -88 %); the likely cause is QEMU's emulated IOMMU. Two losses are unexplained: context switches -31 % and
  uncapped software-rendered Vulkan frames 14 % slower (3 runs per mode on a busy host). The cost on real hardware is unmeasured.
- **Review of the code, inside the project.** Separate AI agents worked as engineers, as provers who re-ran the exploits, and as reviewers whose findings a skeptic tried to
  refute. Round 4c had an engineer and a prover only. No person or organisation outside the project has reviewed TGOS.

  | Round | Found | Outcome |
  |---|---|---|
  | 1 (E-019) | trust in facts the attester reports, results without a pinned key and others | fixed |
  | 2 (E-020, E-023) | 12 findings, 5 of them critical: injection into an empty PCR 8, a command line that the verifier read differently from the kernel | fixed; the prover re-ran every exploit, some of them live, and found one new conditional bypass (closed in round 3) |
  | 3 (E-032..E-036) | the residuals of round 2; then 17 new findings, all confirmed, the worst: the verdict ignored K-6 | fixed in round 4, two remainders in 4b |
  | 4 (E-042) | the round-3 findings closed; its prover and reviewers handed 18 points to the next round | fixed in round 4b |
  | 4b (E-043) | the 18 points closed; its reviewers found 8 more | fixed in round 4c |
  | 4c and sweep (E-044) | the 8 points closed; four more words found, `nolapic` by booting instead of reading | fixed by the lead, with tests but no further prover. One reviewer and a skeptic read the later changes (E-049): six small findings, fixed in 0.1.4 |
  | changes to 0.1.5 (E-052) | 13 findings, 11 confirmed, none critical; the same 4,000 inputs gave the same statuses as before, except for three harmless IOMMU words that now pass | fixed before the release was built |

- **Audit of the documents, for 0.1.2.** Four writers brought the documents up to the code. Four auditors and a last reader, also AI agents, made 1,015 claim checks
  against code, evidence and the other documents ([results](../evidence/docs-pass/results.md)). They corrected 98 statements and
  found the small mistakes in code and texts that 0.1.3 fixes (E-047, E-048). Five more auditors checked 766 claims for 0.1.3 and corrected 66 (E-049).

## 6. What we learned that others can use

- **Post-boot extension.** Root can extend PCR 8 after the boot and append a matching log entry. A verifier must use the first occurrence, anchor the boot path and require a
  seal such as IMA's `boot_aggregate` (E-018, E-020, E-034).
- **The verifier must read the command line like the kernel does,** and each parameter has its own parser: quotes, comma lists matched by prefix, the last or the first
  occurrence, words that only the early x86 code looks for (E-020, E-042..E-044).
- **A requested protection is not an active one.** `nolapic` keeps the IOMMU from starting although the measured line asks for it (E-044). Fedora's `yama-ptrace-enable` lowered
  a measured setting after boot (E-029).
- **Boot it, do not only read it.** Three rounds of reading kernel sources missed `nolapic`; booting the kernel with every parameter found it within minutes (E-044).
- **Machines that are all alike hide bugs.** Every lab system was English, so nobody saw that the self-test of a service read a translated message. One installation in German showed it at the first look (E-051). The automatic installation is German since then.
- **Try it by hand.** A few hours of clicking found more that matters to a user than the last two rounds of reading (E-051).
- **Root-only kernel interfaces fool sandboxed checks.** The list of enrolled keys reads as empty without `CAP_SYS_ADMIN`, so a check falsely said "ok" (E-029).
- **`ptrace_scope=2` breaks Wine's access to another process's memory,** so TGOS uses 1 (D-006, tested: [performance.md](performance.md) F1).
- **Epic's EAC service handles an immutable system** with a systemd-sysext and starts without `CAP_SYS_RAWIO` (E-031). Whether it needs that capability while a game runs is untested.

## 7. Honest limits

- Everything is VIRTUAL except two results from one Windows PC: the EK certificate chain of its Intel PTT (E-015), and that TGOS's parser gets from its firmware log exactly the values in its TPM (E-053).
- No game was played: the lab has no GPU and no accounts, and the EAC client does not support virtual machines ([requirements-matrix.md](requirements-matrix.md),
  EAC-PLAT). Epic's side can only be tested on a physical PC. Nothing in the matrix is `fully_verified`.
- The verifier is TGOS's own development verifier, not fit for a public service. Its verdicts are not anti-cheat decisions, and no vendor has accepted TGOS.
- **K-6 is a reject list.** The sweep covers the parameters of this kernel, one at a time, in a few spellings, on a lab CPU. A combination, or a word of a later kernel, can still
  slip through.
- **What boots is not pinned.** Neither the initrd nor the kernel version is compared with a reference value, so an old but validly signed kernel is accepted.
  Root can also change the initrd, which nothing signs, and the verdict stays met. User space and `/etc` are not measured (R10).
- **A remote verifier sees requests, not states.** Whether the IOMMU, the BPF LSM and the runtime enforcement are really active is reported by the machine itself. Such facts can add a failure, never prove a pass.
- **No public registry and no public signing key.** An installed system's update source is the lab name `localhost/tgos:0.1.5`. Updates work in the lab with a lab registry and a lab key.
  **A PC installed from the ISO gets no updates, security fixes included,** until someone publishes signed images. The image also ships no rule that requires a signature.
- **Names and logos.** The installer shows Fedora's logo, and the start screen, the desktop and its welcome window are Bazzite's, with links to Bazzite's support. That has to be settled before TGOS is given to other people.
- Open risks: [threat-model.md](threat-model.md) §5. Expect false failures on real firmware (R13).

## 8. Next steps (in order)

1. **Physical validation** on at least three machines (first `tools/check-windows-pc.py` on Windows, which needs no installation), following [physical-validation.md](physical-validation.md): Intel PTT, AMD fTPM, a discrete TPM, with AMD and NVIDIA
   graphics cards.
2. **Send the vendor submission** to Epic (linux-gaming@epicgames.com) after a review, with a licence for the repository chosen first. Both are the project lead's decisions.
3. **Publish signed images** with a matching policy, and reference values for kernel and initrd per release (R10).
4. **Fortnite end to end** on a physical TGOS machine with an Epic account: the first `fully_verified` row.
5. **Upstream proposals:** a lockdown gate for changing IOMMU domain types (R2), and a measured "IOMMU active" event.
