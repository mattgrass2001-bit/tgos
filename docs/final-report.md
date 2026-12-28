# TGOS (Trusted Gaming OS): project report

> Written on 2026-12-11 for 0.1.7. 0.1.8 was released on 2026-12-15 (Bazzite 45.20261207, kernel 7.3.6-ogc4.1). The current state is in [status.md](status.md); this report is not updated except for the places that say so.

**Date:** 2026-12-11. **Version:** TGOS 0.1.7 (release run on 2026-12-10, E-057): 0.1.6 plus the fixes of the fourth and fifth reviews of the update path and of the tests by hand on 0.1.6, most of them in the helper `ujust tgos-updates`. The helper can now also follow the untested developer builds (`ujust tgos-updates dev`, after a question). Same Bazzite base as 0.1.6. 0.1.6 (E-054) had added the parts for updates from GitHub to 0.1.5. The boot chain, the verifier, the policy checks and the dashboard are unchanged since 0.1.5. **Scope:** the [brief](project-brief.md) "Develop a Trusted Gaming Linux Distribution". [brief-coverage.md](brief-coverage.md) compares the
project with it point by point.

**How to read it.** Results point to evidence in this repository, by a link or by number. "E-0xx" is a row in the development log,
[DEVELOPMENT.md](../DEVELOPMENT.md). "VIRTUAL" means QEMU/KVM, OVMF Secure Boot, an swtpm virtual TPM and an emulated IOMMU in the lab.
"PHYSICAL" means a real PC. **Only one has run TGOS, the development PC, and its results here come from its first start of 0.1.7** (E-064, [record](../evidence/physical/first-start-2026-12-10.md)). §7 says what is still open, and §8 how to close it.

## 1. Bottom line

1. **On virtual hardware and on one physical PC, a Linux distribution meets the eight platform requirements Epic has published for EAC Linux v2, judged by TGOS's own
   checks, with keys whose owners are on Epic's list.** TGOS does it by default and adds no signing key of its own to the boot path; the user confirms
   Universal Blue's key once. Epic names key owners, not certificates, and has not confirmed that a derived image like TGOS counts.
   On the physical PC the local status and an attestation signed by its Intel TPM, judged by the development verifier on that same PC, say `met` (PHYSICAL, E-064, [record](../evidence/physical/first-start-2026-12-10.md)). The check that runs during the start had said `not_met`, a fault of 0.1.7, repaired in 0.1.8 (§7).
   TGOS is Bazzite (bootc image, Universal-Blue-signed kernel, Microsoft → Fedora shim → Fedora GRUB) with one structural change: **Protected Gaming Mode is the default boot.** Every required kernel
   parameter is on the command line that GRUB measures into the TPM (PCR 8). A separate **General (developer) mode** stays available, and the
   measurements tell the two apart.
2. **The details were shown on the real TGOS image, on virtual hardware** (0.1.7: E-057, unless a line names an older version):
   - local status and signed remote attestation report `met_on_virtual_tpm`, the best verdict that TGOS's verifier gives a virtual TPM;
   - General mode is `not_met`, and so is each manipulated boot of the security suite that weakens a protection. An added `lockdown=none`, which the
     kernel ignores, only gives a warning (N-04). All 30 tests that a VM lab can run pass;
   - a signed update from 0.1.6, a rollback and a roll-forward keep Protected Gaming Mode ([log](../evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)). Unsigned and foreign-signed
     images are refused where a signature rule covers their address. In this test the lab adds such a rule for its own registry, with a lab key, and the system that refuses them is the one before the update, still on 0.1.6. Since 0.1.6 the image ships
     a rule of its own for the project's namespace on GitHub's registry, with two update keys of TGOS, and that rule is in the system's policy after the update and after an
     installation. The update keys sign update images only; they are not in the boot chain. **A real update from GitHub's registry passed as well** (E-056, [log](../evidence/M5/0.1.6/github-update.txt)):
     0.1.5 loaded the tested 0.1.6 from GitHub after one switch; 0.1.6 then accepted GitHub's signature under its rule and refused a signature that matches no key of the PC.
     **Then an installed 0.1.6 found 0.1.7 by itself** (E-059, [log](../evidence/M5/0.1.7/github-update.txt)): with no switch and no helper, its daily update service loaded 0.1.7 from
     GitHub under the rule, and after the restart 0.1.7 ran with the local status `met_on_virtual_tpm`. The lab started that service at once, over ssh, instead of waiting for its timer at 04:00 (§7);
   - an installation ends in the same protected state, with Secure Boot on and the real key confirmation. Without a person: from a separate lab ISO of 0.1.7, in German
     ([judgment](../evidence/M5/0.1.7/iso/judged-install.txt)); the installed system has the project's address on GitHub's registry as its update source. By hand with mouse
     and keyboard: from the delivered ISO of 0.1.5, attached to the VM as a USB stick, in English with a German keyboard and an encrypted disk
     ([record](../evidence/M5/0.1.5/by-hand/README.md)), and from the delivered ISO of 0.1.6 in the same way, with a US keyboard (E-055, [record](../evidence/M5/0.1.6/by-hand/README.md));
     that system follows the same address and has the digest that GitHub signed. The ISO of 0.1.7 was not installed by hand in a VM. "By hand" was automated input ([what that means](overview.md#method)), not a human tester; on the physical PC a person installed 0.1.7 (E-063);
   - a new version that fails its health check is replaced by the previous one without anybody doing anything (greenboot, from Bazzite). The lab made the check fail on purpose ([log](../evidence/M5/0.1.7/fallback.txt));
   - Bazzite's own EAC Linux v2 check, `ujust check-anticheat`, which this project did not write, passes all of its 10 checks on TGOS 0.1.4 (E-051, not repeated on 0.1.5, 0.1.6 or 0.1.7). It does not say that the TPM is virtual;
   - a real Proton stack (GE-Proton in Valve's Steam Linux Runtime, with its own Wine, DXVK and VKD3D-Proton) runs small Direct3D 9 to 12 test programs
     in Protected Gaming Mode, rendered on the CPU;
   - after `bootc switch` to stock Bazzite, the Bazzite system has no TGOS parameter, program, service or General-mode entry. The state folder
     `/var/lib/tgos` stays, and TGOS stays in the boot menu as the previous version; `bootc rollback` brings it back, protected.
3. **The anti-cheat side now exists.** Since 2026-12-02 Fortnite runs on Linux with EAC v2 (beta, Proton, Epic Games Launcher), and Bazzite is
   among the distributions Epic tested (E-024). TGOS is not. Epic's EAC service installed on TGOS 0.1.0 in Protected Gaming Mode and started by hand
   (E-031; no game, VIRTUAL; not repeated on later versions).
4. **What only others can do:** Epic's server has to accept a TGOS machine; publishers have to enable EAC or BattlEye on Linux per title; RICOCHET,
   Vanguard, FACEIT and Javelin have no Linux client. **What no distribution can do today:** hypervisor-enforced kernel integrity like
   Windows' VBS/HVCI, proof that the IOMMU hardware is really active, and defense against attacks on the TPM's wires or against a second, clean PC whose owner lets it answer for another player during the whole match (what a game server can do about the rest, for the version after 0.1.10 and used by no game, is in [one-pc-one-player.md](one-pc-one-player.md)).
5. **Judging a measured boot correctly is the hard part.** Six review rounds, the last five with a separate tester, found and closed real bypasses in TGOS's
   own verifier (§5, §6). Known gaps remain: a changed initrd or an old signed kernel still passes (§7). Several findings may matter to other Linux
   attestation verifiers, and the vendor submission offers them.

## 2. Deliverables (brief §8)

| Deliverable | Where | Status |
|---|---|---|
| Bootable installation ISO | `release/tgos-45.20261125-tgos.0.1.7-x86_64-installer.iso`, built by `lab/image-iso.sh`; the ISO of 0.1.6 stays in `release/` too. Git holds only their checksum files | 0.1.7: 6,191,775,744 bytes, SHA-256 `67f807a8fa13ebdc7b2e9fbe46440724b9bdb14be0df88c06d8fd4807a860aa9` ([record](../evidence/M4/0.1.7/iso/artifacts.txt)). All 1,023 RPMs in the ISO build's cache carry a valid signature of the Fedora 45 key ([check](../evidence/M4/0.1.7/iso/installer-rpm-signatures.txt)). It is built the same way as the ISO of 0.1.6. The lab installed its unattended variant, without a person ([judgment](../evidence/M5/0.1.7/iso/judged-install.txt)). The ISO of 0.1.7 itself was not installed by hand in a VM. A USB stick with its installer and a data partition was written and read back ([log](../evidence/physical/usb-stick-0.1.7.txt)), and from it a person installed 0.1.7 on a real PC, next to Windows (PHYSICAL): the first try stopped at the GRUB file of an old Linux (E-062, [record](../evidence/physical/first-install-2026-12-10.md)), the second went through (E-063). 0.1.6: 6,191,775,744 bytes, SHA-256 `50fd4453b49b577116db5f3612c9ce3222694be1d8744c7699a020445cccd1af` ([record](../evidence/M4/0.1.6/iso/artifacts.txt)). The ISO of 0.1.5 was installed by hand in a VM with two disks: it selects no disk by itself if there are several, and the disk that was not chosen stayed as it was, bit by bit (E-052). The ISO of 0.1.6 is built the same way, with one more installer step that writes the update source. It was installed by hand too, in a VM with an empty disk and a disk with Windows partitions (no Windows on it): the installer selected neither disk, and the other disk was unchanged, bit by bit, after the installation and after the first start (E-055, [record](../evidence/M5/0.1.6/by-hand/README.md)). The ISO of 0.1.6 was written to one real USB stick and read back, identical bit by bit (E-054, [log](../evidence/physical/usb-stick-0.1.6.txt)). No physical PC has started the ISO of 0.1.6. There is no ISO of the NVIDIA image |
| Complete source repository | this repository ([README.md](../README.md)) | Attester, verifier, policy, dashboard, image, installer, lab, bench, tests and, since 0.1.6, the GitHub workflow that builds the update images, compares them with the tested ones and signs them. It is under Apache-2.0, our choice of 2026-12-15 ([D-098](decisions.md#d-098)) |
| Reproducible build | `lab/image-build.sh` (no network, base pinned by digest, `--repro-check`) | Desktop image: a rebuild without cache on the same machine, from a build context with other file times, gives the identical image ID ([evidence](../evidence/M4/0.1.7/desktop/reproducibility.txt), 0.1.7). On another machine: both of GitHub's runs for the tag `v0.1.7` built both images with the digests that the lab's release run had recorded in `release/tested-images.json` ([lines from the job logs](../evidence/M4/0.1.7/github-publish.txt), E-059); for 0.1.6, GitHub's trial build (run 48471839540) and its build for the tag `v0.1.6` did the same (E-054, [lines from the job logs](../evidence/M4/0.1.6/github-publish.txt)). The ISOs are not bit-reproducible (Fedora's live repositories, random file-system IDs) |
| VM test environment | `lab/` (QEMU/KVM in WSL2, since 2026-12-11 [in a container on TGOS](../evidence/fixes/real-pc/lab/README.md); OVMF Secure Boot, swtpm with EK certificates, emulated VT-d, snapshots, MokManager automation) | Working. `lab/release-all.sh` runs a whole release without a person: 0.1.4 in 70 minutes (E-050), 0.1.5 in 88, 0.1.6 in 85 ([log](../evidence/M5/0.1.6/release-run.log)), 0.1.7 in 81, with 16 GB of memory for the lab ([log](../evidence/M5/0.1.7/release-run.log), E-057). The run of 0.1.5 stopped once, because other work in the lab had used up its memory, and was continued at the same step; its delivered ISO was built again after that run (E-052). Before the run of 0.1.6 that passed, three runs were stopped because a review had changed the image, and one because Windows Update restarted the PC (E-054). `lab/vm-display.py` operates a VM's screen with mouse and keyboard |
| Automated security validation | `tests/system/securitysuite` (35 system tests), `tests/` (unit tests) and, since 0.1.7, `lab/image-helper-test.sh` | 30 system tests pass on 0.1.7, the other 5 cannot run in a VM lab ([report](../evidence/M6/tgos-dev-0.1.7/security-report.md), E-057); 1,717 unit tests pass, 1 is skipped ([log](../evidence/M4/0.1.7/unit-tests.txt)); the helper `ujust tgos-updates` with the real bootc, ostree and rpm-ostree daemon: 241 facts in 28 scenarios ([log](../evidence/M4/0.1.7/helper.txt)) |
| Security dashboard | `src/tgos/dashboard` (GTK4/libadwaita) with a root helper service, in the image | Runs on the image. Pictures of [Protected Gaming Mode](../evidence/dashboard/screens/tgos-0.1.7-protected/light/overview-full.png) and [General mode](../evidence/dashboard/screens/tgos-0.1.7-general/light/overview-full.png) on 0.1.7. Used by hand on the desktop, with its restart buttons, on 0.1.4 (E-051) |
| Architecture documentation | [architecture.md](architecture.md), [protected-gaming-mode.md](protected-gaming-mode.md), [attestation-protocol.md](attestation-protocol.md) | Current; audited against code and evidence for 0.1.2 and 0.1.3 (§5), then moved to 0.1.5, with the update path to 0.1.6, and to 0.1.7 with the results of the first real PC |
| Threat model | [threat-model.md](threat-model.md) | Current: threats per component, residual risks R1-R14; since 0.1.6 with the update keys and the GitHub account (its §4.6 and R8) |
| Game compatibility matrix | [game-compatibility-matrix.md](game-compatibility-matrix.md), from `data/games/games.yaml` | 45 titles, two of them run on TGOS with their anti-cheat, none for a whole match: 0 fully verified, 23 platform requirements satisfied, 7 pending publisher authorization, 13 blocked by proprietary OS dependencies, 2 not tested. Of the 23, only Fortnite has published platform security requirements; the other 22 run through Proton or a native client and publish none, so their status says nothing about TGOS's protections |
| Performance benchmarks | [performance.md](performance.md), `bench/` | Fedora prototype and TGOS 0.1.1, VIRTUAL, no GPU (§5) |
| Install and recovery instructions | [install-and-recovery.md](install-and-recovery.md) | Current. Most steps were done by hand in a VM, with 0.1.4 and 0.1.5, and corrected by what the screens showed; what nobody has tried is marked `[UNTESTED]`. Its §6 on updates was rewritten for 0.1.6. On 0.1.6, key enrollment, boot menu, passphrase and login were done by hand again and work as the instructions say (E-055). The helper `ujust tgos-updates` was run by hand while the packages were private: it loaded nothing, and `hold` ended with the registry's "unauthorized". The packages were made public later that day; a lab test with commands over ssh then showed a real update from GitHub's registry and a `hold` that works (E-056). After that, `hold` and its end worked by hand in the desktop of the 0.1.6 installed from the delivered ISO, each with the desktop's password window, and the updater app's "Start update" asked GitHub and found nothing new: at that time there was no version newer than 0.1.6 ([record](../evidence/M5/0.1.6/by-hand-public/README.md)). 0.1.7 was not tried by hand in a VM. On a real PC a person installed it, confirmed the key and started it (PHYSICAL, E-062 to E-064). The first installation stopped at an old Linux's GRUB file, and the first start at the missing kernel key; both are in the guide's recovery table. The release run of 0.1.6 did not use the helper; the release build of 0.1.7 runs it with the real programs (§5, §7). The section says what the lab tested, and names the known issues of 0.1.6 with the way out on a PC that still runs it |
| Check of a PC before the installation | [`tools/check-windows-pc.py`](../tools/check-windows-pc.py) | Read-only, runs on Windows without administrator rights. On the one physical PC it has run on it finds nothing to change ([result](../evidence/physical/windows-precheck.md)) |
| Documented blockers | §4; [requirements-matrix.md](requirements-matrix.md) (89 rows; all but one optional Windows feature are classified) | Current |
| Submission to anti-cheat vendors | [vendor-submission.md](vendor-submission.md) | Draft. **Not sent**: still to be decided |
| Development log | [DEVELOPMENT.md](../DEVELOPMENT.md) | Decisions D-001..D-009, experiments E-001..E-069, failures included |

## 3. EAC Linux v2 requirements on TGOS

| # | Requirement | How TGOS meets it | Lab result (VIRTUAL) | On one physical PC (PHYSICAL) |
|---|---|---|---|---|
| 1 | Kernel and modules signed with well-known keys | Bazzite's Universal-Blue-signed kernel, unchanged (the build compares the boot files). Out-of-tree modules, the NVIDIA ones included, carry the same key (E-027, E-041); in-tree modules are signed with the key built into that kernel | pass (K-1, K-2, SB-2) | pass (K-1, K-2, SB-2) |
| 2 | TPM 2.0 | The verifier classifies the EK certificate chain as physical, virtual or untrusted, and proves that the signing key lives in that TPM (credential activation) | warning: virtual, as designed (TPM-1) | pass (TPM-1): an Intel PTT, `hardware_trust: physical` in the attestation |
| 3 | Secure Boot, only well-known keys | Factory keys; the installer queues only the Universal Blue key; SB-3 binds the enrolled keys to PCR 14 | pass (SB-1..SB-3) | pass (SB-1..SB-3) |
| 4 | Measured boot | Firmware log, GRUB's measurements in PCR 8 and 9, IMA's seal over the boot registers, reference lists for shim and GRUB | pass (MB-1, MB-2) | pass (MB-1, MB-2) |
| 5 | IOMMU on, no passthrough | `intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma`, and a runtime lock against changing a device group's IOMMU domain type | pass (IO-1, IO-2); the downgrade as root is refused (N-11) | pass (IO-1, IO-2), all 30 groups translated; N-11 was not run |
| 6 | `lockdown=integrity` at boot | measured parameter | pass (K-3) | pass (K-3) |
| 7 | kexec disabled at boot | `sysctl.kernel.kexec_load_disabled=1` | pass (K-4) | pass (K-4) |
| 8 | BPF LSM active | measured `lsm=` list with `bpf` | pass (K-5) | pass (K-5) |

The last column is the development PC after the login, in its first start of 0.1.7 ([status](../evidence/physical/first-start-2026-12-10/tgos-status.txt), [attestation](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json), E-064).
Of the negative tests, only the attacks on the attestation that need no restart were run there, and each passed (E-067, §7).

TGOS counts two things on top of Epic's list (decision D-009): no weakening or boot-controlling word on the measured command line (K-6), and, on
its own protected boots, runtime enforcement (PM-2). Without them, root could add `init=/bin/sh` to the genuine protected entry and still "meet"
every item above. On the physical PC both pass too, but PM-2 had failed in the check during the start (§7: a fault of
0.1.7, repaired in 0.1.8, shown in a VM, VIRTUAL, not yet on the real PC).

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

- **Unit tests:** 1,717 unit tests pass, 1 is skipped, at the release build of 0.1.7 ([log](../evidence/M4/0.1.7/unit-tests.txt)). They include logs and quotes recorded from virtual TPMs, not made by hand:
  Fedora 45 (GRUB, UKI, MokManager, MokPolicy) and both TGOS modes.
- **Security suite:** 35 system tests; 30 can run in the lab. Fedora prototype 30 of 30 (E-021); 0.1.0 29 of 30, a real bug (E-029, E-035); 0.1.1 29 of 30, then 30 of 30
  after a wrong expectation in the test was corrected and that test was run again (E-038); 0.1.2 to 0.1.7 30 of 30 (E-045, E-048, E-050, E-052, E-054, E-057). The other 5: four need physical
  hardware, and the live relay of an attestation is a known limit of TPM attestation (for the version after 0.1.10 a game server can narrow it: E-681, VIRTUAL, used by no game, [one-pc-one-player.md](one-pc-one-player.md)).
- **Release test:** signed update, refusal of unsigned and foreign-signed images, rollback, roll-forward, runtime enforcement, leaving TGOS, NVIDIA image without a GPU; new in 0.1.5: an update that fails its health check, and coming back from Bazzite; new in 0.1.6: after the update and after the roll-forward the image's own signature rule must be in the system's policy. Recorded by
  `lab/release-test.sh`, judged by `lab/release_judge.py`. 0.1.2: E-045, 0.1.3: E-048, 0.1.4: E-050, 0.1.5: E-052, 0.1.6: E-054, 0.1.7: E-057 ([summary](../evidence/M5/0.1.7/summary.txt)). The images of this test come from a lab registry, and its TGOS versions are signed with a lab key.
  The scripts that sign and publish on GitHub also run in the lab, with the real skopeo against a throw-away registry, with test images and test keys: for 0.1.6 ([30 facts](../evidence/M4/0.1.6/github-scripts.txt)) and in the release build of 0.1.7 ([39 facts](../evidence/M4/0.1.7/github-scripts.txt)).
  New in the release build of 0.1.7: the helper `ujust tgos-updates` with the real bootc, ostree and rpm-ostree daemon, in one container per scenario with test images: 241 facts in 28 scenarios ([log](../evidence/M4/0.1.7/helper.txt)).
  After each publication, a lab VM took the new version from GitHub's registry with `lab/github-update-test.sh`: 0.1.5 to 0.1.6 after one switch, 30 checks (E-056, [log](../evidence/M5/0.1.6/github-update.txt)), and 0.1.6 to 0.1.7 with no switch, through its daily update service, 33 checks (E-059, [log](../evidence/M5/0.1.7/github-update.txt)); §7.
- **Installation:** from the unattended lab ISO onto an empty disk with Secure Boot on, including the MokManager step a user has to confirm (0.1.0: E-030, 0.1.2: E-046, 0.1.3: E-048, 0.1.4: E-050, 0.1.5 in German: E-052, 0.1.6 in German: E-054, 0.1.7 in German: E-057).
  The installed 0.1.7 has `ghcr.io/mattgrass2001-bit/tgos:stable` as its update source and the signature rule in its policy ([log](../evidence/M5/0.1.7/iso/tgos-iso-install.txt)).
- **Tried by hand:** TGOS installed and used with mouse and keyboard through a VM's screen: three installations with 0.1.4, two from the delivered ISO and one from a test ISO with language screens (E-051), one from the delivered ISO of 0.1.5 (E-052), and one from the delivered ISO of 0.1.6 (E-055). It found what no automatic test had shown: **on a system that was not set up in English
  TGOS judged itself NOT MET**, because a service recognized the kernel's refusal by its English text; an installer without a choice of language, keyboard and time zone; a boot menu of one second; and advice that could not help.
  On 0.1.6 ([record](../evidence/M5/0.1.6/by-hand/README.md)) it showed `met_on_virtual_tpm`, the update source on GitHub's registry with the digest that GitHub signed, and that Bazzite's own
  rollback and rebase actions are off or explain the TGOS way; it found three texts on the screen that are wrong or unclear (§7). It did not show an update or a `hold` that works: the packages were still private.
  They were made public later that day, and a lab test with commands over ssh then showed both (E-056, §7). After that, `hold` and its end worked by hand in the desktop of the 0.1.6
  installed from the delivered ISO, each with the desktop's password window, and the updater app's "Start update" asked GitHub and found nothing new: at that time there was no version newer than 0.1.6
  (E-056, [record](../evidence/M5/0.1.6/by-hand-public/README.md)). 0.1.7 was not tried by hand in a VM. A person installed it on the development PC next to Windows and started it
  (PHYSICAL, E-062 to E-064, [record](../evidence/physical/first-start-2026-12-10.md)). That showed faults that no VM had shown (§7).
- **Ordinary honest machines:** because the lab's machines had been too much alike to show this, five reviews looked for more ordinary configurations that TGOS would treat wrongly, each checked by a second review that tried to refute it ([results](../evidence/fixes/hands-on/honest-machines.md)).
  17 of 22 situations were confirmed, none as common as the language bug. For 12 of them 0.1.5 changes the program, the installer or the advice; the other 5 are only documented.
  One stays NOT MET although the PC is honest: a firmware that writes an incomplete log (R13).
- **Proton:** GE-Proton with its own DXVK and VKD3D-Proton in Valve's container, on the image as installed, in both modes (E-047, E-048, E-050, E-052, E-054, E-057). Direct3D 9, 10, 11 and 12 each draw a
  triangle whose pixels are read back. Software rendering, no game.
- **Parameter sweep:** the TGOS kernel was booted once with every name in its parameter tables, in several value forms: 4,471 words on emulated VT-d and the same on emulated
  AMD-Vi. 101 words visibly changed a protection: 73 are rejected, 28 are accepted for a written reason. A unit test keeps it that way (E-044).
  E-044 had booted each word on a protected line typed in by hand, not on the line that TGOS boots. On 2026-12-10 the sweep ran again on the real line, 4,509 words for
  each IOMMU type, and found no new gap in the verdict. Its new `met` rows touch only TGOS's own hardening (Yama, SELinux, Landlock, IPE, TGOS's sysctls), which the verdict
  reports but does not count; whether it should count is still to be decided (E-058, [record](../evidence/fixes/sweep-real-line/README.md)).
- **Performance (0.1.1, VIRTUAL, no GPU, E-040):** no measurable cost in boot time, memory after boot, CPU and memory throughput. Storage and network are far slower in
  protected mode **in the VM** (4k random read -94 %, TCP send -88 %); the likely cause is QEMU's emulated IOMMU. Two losses are unexplained: context switches -31 % and
  uncapped software-rendered Vulkan frames 14 % slower (3 runs per mode on a busy host). The cost on real hardware is unmeasured.
- **Review of the code, inside the project** ([the method](overview.md#method)). After the fixes, independent testers re-ran the exploits, and second reviewers tried to
  refute the findings of independent reviewers. Round 4c had the fixes and a tester only. No person or organization outside the project has reviewed TGOS.

  | Round | Found | Outcome |
  |---|---|---|
  | 1 (E-019) | trust in facts the attester reports, results without a pinned key and others | fixed |
  | 2 (E-020, E-023) | 12 findings, 5 of them critical: injection into an empty PCR 8, a command line that the verifier read differently from the kernel | fixed; the tester re-ran every exploit, some of them live, and found one new conditional bypass (closed in round 3) |
  | 3 (E-032..E-036) | the residuals of round 2; then 17 new findings, all confirmed, the worst: the verdict ignored K-6 | fixed in round 4, two remainders in 4b |
  | 4 (E-042) | the round-3 findings closed; its tester and reviewers handed 18 points to the next round | fixed in round 4b |
  | 4b (E-043) | the 18 points closed; its reviewers found 8 more | fixed in round 4c |
  | 4c and sweep (E-044) | the 8 points closed; four more words found, `nolapic` by booting instead of reading | fixed, with tests but no further independent test. One reviewer, and a second one who tried to refute the findings, read the later changes (E-049): six small findings, fixed in 0.1.4 |
  | changes to 0.1.5 (E-052) | 13 findings, 11 confirmed, none critical; the same 4,000 inputs gave the same statuses as before, except for three harmless IOMMU words that now pass | fixed before the release was built |
  | update path of 0.1.6 (E-054), four reviews ([record](../evidence/fixes/updates/review-0.1.6.md)) | in the first three, among others: a changed `policy.json` would never have gotten TGOS's rule, and a rollback did not last, because the daily updater loads the newest version again. In the fourth, of the commit that is 0.1.6: 8 findings, most of them about the helper `ujust tgos-updates`, each confirmed by a second reviewer who tried to refute it, one of them rated important there | the first three: fixed, documented or left open with a reason, before the release run. The fourth: known issues of 0.1.6 ([install-and-recovery.md §6](install-and-recovery.md#6-updates)), fixed in 0.1.7 (E-057) |
  | update path of 0.1.6, fifth review (E-055) | 24 findings: one fault of the helper that 0.1.6 has too (§7); the others are places where a test or a lab script would not have noticed a fault, and one unclear question of the helper on the developer builds | fixed: for 0.1.7 (E-057), and those about `lab/github-update-test.sh` before its first real run (E-056) |

- **Audit of the documents, for 0.1.2.** Four passes of writing brought the documents up to the code. Four checks and a last reading, all inside the project and with AI tools, made 1,015 claim checks
  against code, evidence and the other documents ([results](../evidence/docs-pass/results.md)). They corrected 98 statements and
  found the small mistakes in code and texts that 0.1.3 fixes (E-047, E-048). Five more checks went through 766 claims for 0.1.3 and corrected 66 (E-049).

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

- Everything is VIRTUAL except what one PC has shown: the development PC (Gigabyte Z890, Intel PTT, a Radeon and Intel graphics). Read under Windows: the EK certificate chain of its TPM (E-015), and that TGOS's parser gets from its firmware log exactly the values in that TPM (E-053).
  Written there and read back, identical bit by bit: a USB stick with the installer of 0.1.6 (E-054, [log](../evidence/physical/usb-stick-0.1.6.txt)), then of 0.1.7 ([log](../evidence/physical/usb-stick-0.1.7.txt)).
  Installed from it next to Windows and started: 0.1.7, which is `met` there in its first start, locally and in an attestation by the real TPM (E-062 to E-064, [record](../evidence/physical/first-start-2026-12-10.md)).
  In the same start the attacks on the attestation that need no restart were repeated with the real TPM; each was refused (E-067, [record](../evidence/physical/security-2026-12-11.md)).
  **Not shown on real hardware:** a later start checked after the login, General mode and the negative tests that need a restart; a change of version; AMD fTPM, a discrete TPM, an NVIDIA card or any other PC; a verifier on a separate machine (it ran on the same PC).
  Every essential device of that PC has its driver, and the Radeon draws the desktop with acceleration. That is not a test of every function.
- **Faults that the real PC showed in 0.1.7** (E-062 to E-064). 0.1.8 repairs each of them; the repairs are shown in a VM (VIRTUAL), not on a real PC:
  - The status check that runs during the start said `not_met` (PM-2), because the boot splash had not ended yet. The same check after the login said `met`. Since 0.1.8 the check waits for the splash ([record](../evidence/fixes/real-pc/status/README.md), E-073).
  - Next to Windows the installer leaves the PC's clock chip in UTC, so Windows was six hours ahead. Since 0.1.8 the installer leaves it on local time ([record](../evidence/fixes/real-pc/installer/README.md), E-075).
  - The password of the kernel key is not on the screen that asks for it, and the only ways back to that screen are turning Secure Boot off or using another system. Since 0.1.8 the installer shows the questions and answers before the restart, the key lies on the EFI partition as a file, and the boot menu leads back to the key screen ([installer record](../evidence/fixes/real-pc/installer/README.md), [menu record](../evidence/fixes/real-pc/menu/README.md), E-072, E-075).
  - The ISO of 0.1.7 stops if the EFI partition it shares still holds the GRUB file of an old Linux. The way out is in [install-and-recovery.md §7](install-and-recovery.md#7-recovery). The fix, `image/installer/shared-efi.ks`, is in both ISOs of 0.1.8 ([record](../evidence/fixes/real-pc/installer/README.md#4-the-boot-files-of-an-old-linux)).
- **No whole match was played.** On that PC two games ran with their anti-cheat in Protected Gaming Mode (PHYSICAL, E-065, [record](../evidence/physical/games-2026-12-11.md)): Goose Goose Duck (Easy
  Anti-Cheat through Proton) joined an online room for at most 33 seconds, and the native client of Unturned stayed connected for 14 minutes and 45 seconds to a server of our own with BattlEye,
  without a player. No violation and no kick. Epic's launcher says "EAC readiness checked: 0 failing" (in lab VMs the same launcher names what is missing, E-068, [record](../evidence/M7/eac/launcher-check/README.md)); Fortnite was not started. The lab's VMs cannot do this: they have no graphics card, and the EAC
  client does not support virtual machines ([requirements-matrix.md](requirements-matrix.md), EAC-PLAT). Nothing in the matrix is `fully_verified`.
- The verifier is TGOS's own development verifier, not fit for a public service. Its verdicts are not anti-cheat decisions, and no vendor has accepted TGOS.
- **K-6 is a reject list.** The sweep covers the parameters of this kernel, one at a time, in a few spellings, on a lab CPU. A combination, or a word of a later kernel, can still
  slip through.
- **What boots is not pinned.** Neither the initrd nor the kernel version is compared with a reference value, so an old but validly signed kernel is accepted.
  Root can also change the initrd, which nothing signs, and the verdict stays met. User space and `/etc` are not measured (R10).
- **A remote verifier sees requests, not states.** Whether the IOMMU, the BPF LSM and the runtime enforcement are really active is reported by the machine itself. Such facts can add a failure, never prove a pass.
- **Updates from GitHub are built in, and in a VM an installed 0.1.6 found 0.1.7 by itself. No physical PC has changed its version yet.** Since 0.1.6 an installed system follows `ghcr.io/mattgrass2001-bit/tgos:stable`; the installer writes that address.
  The image ships a rule that accepts an image of the namespace `ghcr.io/mattgrass2001-bit` only with a signature of one of two keys, a main key and a spare, and a service puts the rule
  back at every start. The two keys are TGOS's own keys for update images. They are not in the boot chain, which is unchanged. For a tested version the workflow on GitHub signs an image
  only if GitHub's own build has the digest that passed the lab's release run (`release/tested-images.json`). Shown in the lab: the update, the refusals and the way back with a lab registry
  and a lab key, and the signing scripts with the real skopeo against a throw-away registry (§5). Shown on GitHub on 2026-12-10: the workflow's build for the tag `v0.1.6` has both tested digests, and
  its sign job signed both images as `0.1.6`; by the job's own check the keys that 0.1.6 ships accept the signatures and another key does not
  ([lines from the job logs](../evidence/M4/0.1.6/github-publish.txt)). Later that day the packages were made public, and a manual run set `stable` to 0.1.6 only after it had
  checked both images like a PC: readable without a login, the tested digest, and a signature accepted with the keys of 0.1.6 ([same record](../evidence/M4/0.1.6/github-publish.txt), last section).
  So an installed 0.1.6 now finds an update source that answers. **A real update from GitHub's registry passed** in a lab VM (VIRTUAL, but GitHub's real registry, signature and keys):
  30 checks ([log](../evidence/M5/0.1.6/github-update.txt), E-056). 0.1.5, installed from its lab ISO, switched once to the published address and loaded the tested image; after the restart
  0.1.6 ran, followed `stable` under the signature rule, and its local status was `met_on_virtual_tpm`. A signature that matches no key of the PC was refused, and nothing waited for the
  next start (for this test, the PC's two public keys were replaced by another key). `hold` with the answer no changed nothing; with yes the PC followed `:0.1.6`, and the plain helper ended
  the hold. Bazzite's updater (uupd), started with a command, asked GitHub and found nothing new. All commands were given over ssh as root, not in the desktop. After this test,
  `hold` and its end worked by hand in the desktop of the 0.1.6 installed from the delivered ISO, in another VM, each with the desktop's password window. The updater app's "Start update"
  there ran without a password, asked GitHub and found nothing new, and the daily update is on in that system. "By hand" was automated input, not a human tester
  (E-056, [record](../evidence/M5/0.1.6/by-hand-public/README.md)).
  **0.1.7 was published the same way on the same day** ([lines from the job logs](../evidence/M4/0.1.7/github-publish.txt), E-059). GitHub's first run for the tag `v0.1.7` signed and
  published nothing: an expression in the workflow gave a tag the developer address, so the sign job found no image at the address of the tested versions and refused, and the fix
  (b6a30b4) came with a unit test that evaluates the workflow's expressions. That run's two unsigned uploads stay in the developer packages, where no PC accepts them. The second run
  built both images identical to the tested digests and signed them as `0.1.7`; by the job's own check a PC with 0.1.7 and a PC with 0.1.6 accept each signature, and another key does
  not. A manual run then checked both images like a PC and set `stable` to 0.1.7 at 11:23 CST. **Then an installed 0.1.6 found 0.1.7 by itself** in a lab VM (VIRTUAL, but GitHub's
  real registry, signature and keys): 33 checks ([log](../evidence/M5/0.1.7/github-update.txt), E-059). The 0.1.6, installed from its lab ISO, already followed `stable` under its rule:
  no switch, no helper. Only its daily update service ran, `uupd.service`, which `uupd.timer` starts every day at 04:00; the lab started it at once, over ssh as root, instead of
  waiting. It found 0.1.7, loaded it under the rule (about 1.4 MB were new) and ended without an error. After the restart 0.1.7 ran, followed `stable` under the rule, and its local
  status was `met_on_virtual_tpm`. Then the checks of E-056 passed on 0.1.7: `hold` asked and worked, a signature that matches no key of the PC was refused, and Bazzite's updater
  found nothing newer. Where 0.1.6 said "Restart the computer now.", the plain helper of 0.1.7 said "Nothing had to be loaded, and no restart is needed." On the same VM, now on 0.1.7,
  `ujust tgos-updates nvidia` (also over ssh as root) loaded the NVIDIA image of 0.1.7 from GitHub under the rule, and `ujust tgos-updates desktop` brought the desktop image back:
  17 checks ([log](../evidence/M5/0.1.7/github-nvidia.txt), E-059). The NVIDIA image ran with the tested digest, and its verdict was `met_on_virtual_tpm`, locally and remotely.
  The VM has no NVIDIA card: the kernel accepted the driver's signature, the driver stopped with "No such device", and systemd said "degraded", because `nvidia-cdi-refresh` fails
  without a card, as in the release test. **Not shown yet:** the NVIDIA image with an NVIDIA card, a version taken back on GitHub,
  the helper of 0.1.7 run by hand, and a change of version on a physical PC. There the updater app's "Start update" has asked GitHub, accepted the signed image and found the version that
  already runs (PHYSICAL, E-064, [journal](../evidence/physical/first-start-2026-12-10/journal.txt), part 4), and the daily update, started by its own timer, asked `stable` under the rule and found no newer version (E-069, [log](../evidence/physical/first-start-2026-12-10/update-by-timer.txt)).
  [DEVELOPMENT.md](../DEVELOPMENT.md) §5a says where the publication stands.
  It also describes the developer branch, new on 2026-12-09, from which 0.1.7 came: its builds are for a test PC and are signed without a test, under names of their own
  (`tgos-dev`, `tgos-nvidia-dev`). The installer ISO is not published.
- **Limits of the update path** ([install-and-recovery.md §6](install-and-recovery.md#6-updates), [threat-model.md](threat-model.md) §4.6 and R8):
  - The first change from 0.1.5 to the published address is protected by HTTPS only: 0.1.5 does not know the key.
  - An older signed version is accepted. That is also the way to take a bad version back. (Until 0.1.10; changed for the version after it, [D-304](decisions.md#d-304).)
  - When the project takes a version back, a PC with local rpm-ostree changes gets the older one only within the same Bazzite base, and a PC that has already loaded the bad version starts it once.
    Run with the real bootc, ostree and rpm-ostree in a container, with small test images and a test registry, not on a PC (E-055): when `stable` moves back, bootc, which TGOS's daily update uses,
    loads the older version, and it runs after the restart ([output](../evidence/fixes/updates/taken-back/back.txt)). rpm-ostree's own upgrade, which Bazzite's updater uses instead on a PC with local
    rpm-ostree changes, loads it if both have the same image date ([output](../evidence/fixes/updates/taken-back/same-date-backrpm.txt)), and refuses one with an older date unless it is given
    `--allow-downgrade` ([output](../evidence/fixes/updates/taken-back/backrpm.txt)). In this container rpm-ostree's last check ends with an error after the entry is loaded, in a forward update too
    ([output](../evidence/fixes/updates/taken-back/fwdrpm.txt)). The image's date field of 0.1.6, and of 0.1.7, is the date of their Bazzite base, on purpose: that is what lets such a PC follow a version taken back
    within one base ([DEVELOPMENT.md](../DEVELOPMENT.md) §5a).
  - Only a failed start-up health check triggers the automatic way back. A hang or a black screen does not.
  - Both private keys are still on the development PC. The spare belongs offline; moving it is the maintainer's step.
  - After the repository became public, a check of its whole history (34 commits then) found no private key, access token or lab password ([check](../evidence/M4/0.1.6/public-repository-check.txt)). GitHub's protections for the
    public repository are on since 2026-12-11 ([state](../evidence/M4/0.1.7/github-protections-2026-12-11.txt)): secret scanning and push protection, private vulnerability reporting, rules for `main` and the version tags.
    Still open: the key that GitHub's workflow signs with is a repository secret, which any workflow that someone with push rights adds could read ([DEVELOPMENT.md](../DEVELOPMENT.md) §6).
  - There is no fixed schedule: Bazzite's security fixes reach TGOS only when the project publishes a version. TGOS 0.1.7, like 0.1.6, was built on 45.20261125 with kernel 7.3.5; 0.1.8 is built on Bazzite 45.20261207 with kernel 7.3.6-ogc4.1 ([E-060](../evidence/M4/0.1.8/base/README.md)).
  - **Issues of 0.1.6, fixed in 0.1.7** (E-057, [record](../evidence/fixes/updates/review-0.1.6.md)). In the helper `ujust tgos-updates`, the fourth review found that `hold` in the newest
    version asked nothing, that `nvidia` and `desktop` ended a hold without a word, that the helper said "Restart the computer now." also when nothing was loaded, and one piece
    of advice that was wrong in a rare state. The fifth review found (E-055) that the plain
    `ujust tgos-updates` did nothing when the running version was started from the boot menu and already followed the tested versions, so the other entry, for example a developer build
    that does not start properly, stayed the next start. The test by hand found ([record](../evidence/M5/0.1.6/by-hand/README.md)) that Bazzite's terminal greeting named
    `ghcr.io/ublue-os/bazzite:stable` as the image, which is not where TGOS gets its updates, and that when the registry refused, the helper passed on the registry's long message without a
    plain word. In 0.1.7 the plain helper makes the running version the next start, `hold` asks whenever the restart would remove another version, `nvidia` and `desktop` keep a hold of
    a tested version, a failed switch ends with a plain sentence and the command's own status, and "Restart the computer now." comes only when something was loaded. The release build's
    helper test shows each of these with the real programs ([log](../evidence/M4/0.1.7/helper.txt)). The greeting of 0.1.7 names TGOS's version and the helper (E-057); no record shows
    it on a screen yet. A PC that still runs 0.1.6 keeps these issues until it takes 0.1.7. Way out there, for the boot-menu case: `ujust tgos-updates hold` in that version, restart,
    then `ujust tgos-updates`; the others are in [install-and-recovery.md §8](install-and-recovery.md#8-how-updates-were-tested-and-issues-of-old-versions). **Not changed, on purpose:** Bazzite's updater app calls the image
    "bazzite:stable" (names and logos, below) and gives the date of the Bazzite base, November 25, 2026, as the last update (see above). None of these issues lets an unsigned or untested image in.
    The release run of 0.1.6 did not use this helper; the release build of 0.1.7 runs it with the real bootc, ostree and rpm-ostree daemon (§5). It also ran in unit tests, in the
    reviewers' containers, by hand in a VM on 0.1.6 before and after the packages were made public (§5), and with commands over ssh in a VM after each publication, in
    `lab/github-update-test.sh` (E-056, E-059).
- **Names and logos.** The installer shows Fedora's logo, and the start screen, the desktop and its welcome window are Bazzite's, with links to Bazzite's support. Bazzite's updater app calls the image "bazzite:stable". That has to be settled before TGOS is given to other people.
- Open risks: [threat-model.md](threat-model.md) §5. Expect false failures on real firmware (R13).

## 8. Next steps (in order)

This list is the one of 2026-12-11. The maintained list, with acceptance criteria, is [roadmap.md](roadmap.md).

1. **0.1.8 on the newer Bazzite base** (45.20261207, kernel 7.3.6; [DEVELOPMENT.md](../DEVELOPMENT.md) §5a): new kernel tables and a new parameter sweep for 7.3.6 on TGOS's real
   protected line (E-058), the checks of shim, GRUB and Universal Blue's keys for that base, and the fixes for the faults that the real PC showed (§7). 0.1.7 was done: tested, signed on GitHub, `stable` since 2026-12-10, and found by an installed 0.1.6
   by itself in the lab (E-057, E-059). Moving the spare key offline is the maintainer's step. Reference values for kernel and
   initrd per release (R10) are still to do.
2. **Physical validation** on at least three machines (first `tools/check-windows-pc.py` on Windows, which needs no installation), following [physical-validation.md](physical-validation.md): Intel PTT, AMD fTPM, a discrete TPM, with AMD and NVIDIA
   graphics cards. The first one, the development PC (Intel PTT, a Radeon), runs 0.1.7 and is `met` (PHYSICAL, E-064), and the attacks that need no restart were refused (E-067); General mode and the tests that need a restart are still to be done there. The others are missing.
   The USB stick has the installer of 0.1.7 ([log](../evidence/physical/usb-stick-0.1.7.txt)).
3. **Send the vendor submission** to Epic (linux-gaming@epicgames.com) after a review, with a license for the repository chosen first. Both need a decision of their own.
4. **A whole match with an anti-cheat** on a physical TGOS machine: one full round of Goose Goose Duck would be the first `fully_verified` row. The one that matters for EAC Linux v2 is Fortnite, which needs somebody with an Epic account.
5. **Upstream proposals:** a lockdown gate for changing IOMMU domain types (R2), and a measured "IOMMU active" event.
