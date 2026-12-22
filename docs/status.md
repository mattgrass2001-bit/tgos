# Where TGOS stands

**As of 2026-12-15.** This page is the home of the current state: versions, branches, what is proven and how well, the
real hardware, the lab and the unfinished work. What comes next is in [roadmap.md](roadmap.md); what is broken or
unsolved is in [known-issues.md](known-issues.md). When a fact here changes, change it here first, then search the
other documents for the old wording (see [CLAUDE.md](../CLAUDE.md), "Record it").

## Verification levels

Every result in this repository has one of these levels. A result counts only at the level its linked evidence shows.

| Level | Meaning |
|---|---|
| **PHYSICAL** | Seen on real hardware, with the evidence linked. So far that means one PC (see [Real hardware](#real-hardware)). |
| **VIRTUAL** | Seen in a lab VM: QEMU/KVM, OVMF firmware with Secure Boot, a software TPM (swtpm), an emulated IOMMU. Some VIRTUAL results used GitHub's real registry and the real update keys. |
| **UNIT** | Shown only by unit tests, recorded test vectors, or build and static checks. Nothing booted. |
| **THEORETICAL** | Designed, implemented or derived from source code, but never exercised. |

A row flagged **needs physical** cannot be settled in a VM. Examples: a real TPM's endorsement certificate, real firmware,
a real graphics card, DMA from a device.

A statement with no linked evidence has no level. An example is the owner's report that Fortnite plays on TGOS
([record](../evidence/owner-reports/fortnite-2026-12-15.md)). It is written down as *reported, not recorded*, listed apart
in the game matrix, and counts for nothing there. (The PC's own logs, read afterwards, later recorded the matches: E-122.)

In a remote attestation a virtual TPM never gives the verdict `met`, only `met_on_virtual_tpm`: the verifier checks the TPM's
endorsement certificate. The local check `tgos status` has to detect the VM instead. The lab's VMs are detected, so their
results say `met_on_virtual_tpm` too ([known-issues.md](known-issues.md#security-residual-risks), KI-42).

Older tags in the documents map to these levels:
- **[VERIFIED, physical]** is PHYSICAL, and **[VERIFIED, virtual]** is VIRTUAL.
- A plain **[VERIFIED]** rests on the evidence named next to it (UNIT or VIRTUAL).
- **[IMPLEMENTED]**, **[PARTIAL]**, **[UNTESTED]** and **[UNVERIFIED]** mean that not all of it was shown.
- **[PLANNED]** means not built.
- The threat model's **MITIGATED**, **PARTIAL** and **OPEN** describe risks, not test levels.

## Versions

| Version | State | Where the facts are |
|---|---|---|
| **0.1.8** | Released on 2026-12-15, the current version. `stable` has pointed to it since 2026-12-15 07:45 CST. Base: Bazzite 45.20261207 with kernel 7.3.6-ogc4.1. Two images: `tgos` (desktop) and `tgos-nvidia`. It fixes the faults the first real PC showed (KI-01 to KI-04, KI-07), the critical KI-47 and the audit's findings (E-090 to E-095), and moves to the new base. | Digests of both images and the update keys: [release/tested-images.json](../release/tested-images.json) (`tgos` `sha256:f02beaea...`, `tgos-nvidia` `sha256:c0022207...`). Release run: E-144 ([summary](../evidence/M5/0.1.8/summary.txt)), VIRTUAL. Update from 0.1.7 with a layered package: E-145, VIRTUAL. Publication: tag `v0.1.8` on `44c552c`, GitHub run 49546735555 built both images identical to the tested ones and signed them; run 49553505090 moved `stable` ([record](../evidence/M4/0.1.8/github-publish.txt)). The work is in E-071 to E-079 and later rows; the provers' results are UNIT or THEORETICAL, see [What 0.1.8 contains](#what-018-contains). |
| 0.1.8 ISO | Built and recorded in the release run, which installed only its unattended twin (VIRTUAL). Installed by hand once in a VM before the upload (E-208, VIRTUAL, [record](https://github.com/mattgrass2001-bit/tgos/blob/13a974169a5308a5f385a90b2559ca41dfb85686/evidence/M5/0.1.8/iso-by-hand/README.md)). **Published on 2026-12-16** as three parts of the [release `v0.1.8`](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.8): the release run's own file, SHA-256 in `release/` ([D-100](https://github.com/mattgrass2001-bit/tgos/blob/13a974169a5308a5f385a90b2559ca41dfb85686/docs/decisions.md#d-100)). No real PC has been installed from it. It has the fix for an old GRUB file on the shared EFI partition ([known-issues.md](known-issues.md), KI-05). | [artifacts.txt](../evidence/M4/0.1.8/iso/artifacts.txt), [publication](https://github.com/mattgrass2001-bit/tgos/blob/13a974169a5308a5f385a90b2559ca41dfb85686/evidence/fixes/iso-publication/README.md) |
| 0.1.7 | Previous release, 2026-12-10. Base: Bazzite 45.20261125 with kernel 7.3.5-ogc3.1.fc45. The development PC ran it until 2026-12-16 and keeps it as its other entry (see [Real hardware](#real-hardware)). | Release run: E-057 ([summary](../evidence/M5/0.1.7/summary.txt)). Publication: E-059. |
| 0.1.7 ISO | Built and tested in the lab and on one PC; **not published**. It lacks the fix for an old GRUB file on the shared EFI partition (KI-05). | [artifacts.txt](../evidence/M4/0.1.7/iso/artifacts.txt) |
| 0.1.6 | Older release. Its digests are also in `release/tested-images.json`. | E-054 to E-056 |

The version history, experiment by experiment, is in [DEVELOPMENT.md](../DEVELOPMENT.md) section 4.

**A critical fault in 0.1.5 to 0.1.7:** an enrolled key whose owner GUID was chosen as a DER header
reads as the Universal Blue kernel key, so the verifier can say `met_on_virtual_tpm` for a kernel signed with that key (UNIT,
through the real verifier; that shim and MokManager keep such a GUID is THEORETICAL). Enrolling such a key needs the MOK password
at the next start. Only 0.1.8 fixes it ([known-issues.md](known-issues.md), KI-47; E-077).

**An audit after KI-47 found 19 more faults** (2 critical, 3 high, 7 medium, 7 low), in the code of 0.1.7 too
([audit](../evidence/audit-2026-12-15/README.md), E-090). The two critical ones let a crafted kernel command line pass K-6 and
give `met` on a line without `tgos.mode=protected`, through how systemd and kmod read `/proc/cmdline` (THEORETICAL on their
side). Independent reviewers then broke the first fixes in several places (E-095), among them two more critical bypasses of the
command-line fix. Everything found is fixed in 0.1.8, at level UNIT (E-091 to E-095, and E-104 for the
dashboard's readers;
[KI-60 to KI-69](known-issues.md); [D-040 to D-043](decisions.md)). On `dev` since then, unreleased: the 36 AMD fTPM
intermediates reach two stored AMD roots (KI-68, D-044, E-096: UNIT, no real AMD fTPM chain seen). Still open: residuals of the EK
checks (KI-62), an Infineon certificate dated after its expired intermediate's end (KI-68), and how other versions of systemd,
dracut and kmod read the line; for 0.1.8's own, the KI-60 command-line boots in a VM confirmed CMD-1, CMD-2 and findings 1 to 4
(VIRTUAL, E-143, [record](../evidence/audit-2026-12-15/fixes/cmdline-boots/README.md)). On the development PC's real Intel PTT, 0.1.8's stricter EK rules first gave `not_met` (E-140,
KI-90); with the fix ([D-066](decisions.md#d-066), E-141) the same PC gives `met`, `hardware_trust: physical` again (PHYSICAL,
E-142, candidate `3e08846`, [record](../evidence/physical/ek-rules-2026-12-15.md)); the same with candidate 4, the released code: `met` again (PHYSICAL, E-146). Every EK pseudonym changes value once
with 0.1.8 ([D-041](decisions.md#d-041)).

## Branches

| Branch | What it holds |
|---|---|
| `main` | Released 0.1.8, with the documents, evidence and lab tools added after each release. |
| `dev` | The development line. 0.1.8 was built from its commit `ec446e5` (release candidate 4; the tag `v0.1.8` is on `44c552c`, which adds only the release run's records). A push to `dev` builds both images on GitHub and publishes them as untested developer builds (`tgos-dev`, `tgos-nvidia-dev`) ([build-and-test.md](build-and-test.md#branches)). |
| `next` | Commit `224162a` of 2026-12-10, behind `main`. Not used since. |
| `wip/0.1.8` | Superseded: its work is in 0.1.8. Kept for its history; merged `wip/` branches are to be deleted ([roadmap](roadmap.md#housekeeping)). |
| `wip/restart-tests` | Superseded: its work is on `dev` since 2026-12-15 (E-175), with [HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md). Delete the branch after the E-070 record. |
| `release/0.1.8-candidate`, `-candidate-2` to `-candidate-4` | The commits of `dev` that the lab's release runs of 0.1.8 used ([D-065](decisions.md#d-065)); candidate 4 became 0.1.8. The records of the runs are on `wip/release-0.1.8`, `wip/release-0.1.8-candidate-1` and `-candidate-2`. |
| `v0.1.6`, `v0.1.7`, `v0.1.8` | Release tags. |

The images are built and published on version tags, on pushes to `dev`, and when started by hand (`.github/workflows/image.yml`).
Both images are built with every check, without publishing, for a pull request that changes what goes into them and for a push to a
`release/...` branch ([D-065](decisions.md#d-065), `.github/workflows/image-check.yml`). The unit tests run for every pull request and
every push to `main` (`.github/workflows/tests.yml`). Run the checks locally before you push all the same
([build-and-test.md](build-and-test.md#branches)).

## What is proven, and how well

### The verdict and its checks

The verdict counts 14 checks in 0.1.8: Epic's 12 published requirements, plus K-6 and PM-2 (decision
[D-009](decisions.md#d-009); `VERDICT_CHECKS` in `src/tgos/policy/checks.py`). On `dev` (0.1.9, unreleased) it counts a
fifteenth, K-10, on TGOS protected boots only ([D-106](decisions.md#d-106)). K-11 (the deployment in PCR 11) and K-12
(the kernel modules in IMA's list) are shown there and not counted ([D-121](decisions.md#d-121), [D-133](decisions.md#d-133)). The requirement behind each check is in
[requirements-matrix.md](requirements-matrix.md).

| Check | Passes on the real PC | Its failure case, highest level shown |
|---|---|---|
| TPM-1 (a TPM 2.0 is present; physical or virtual) | PHYSICAL (0.1.7's code): local and remote; the EK chain leads to Intel's on-die CA. 0.1.8's stricter EK rules: PHYSICAL on candidate `3e08846` (E-142) and on the released 0.1.8, remote, at the development PC's first start of 0.1.8 (E-280), UNIT otherwise (KI-62) | A virtual TPM gives `met_on_virtual_tpm`: VIRTUAL. A log that no longer matches the quote: PHYSICAL (E-067) |
| MB-1, MB-2 (measured boot: log replay; logged command line) | PHYSICAL | Changed log or command line: PHYSICAL (E-067). A start through the firmware's own boot menu: **[UNTESTED]**. A log that does not replay only in PCRs the policy never reads: MB-1 fails, the other checks are judged ([D-107](decisions.md#d-107), UNIT on `dev`, E-213) |
| SB-1, SB-2, SB-3 (Secure Boot on; its key lists; no foreign MOK) | PHYSICAL | Hidden or missing key list: PHYSICAL (E-067). Secure Boot off, a foreign MOK: VIRTUAL only |
| K-1 to K-4 (lockdown, module signatures, kernel parameters) | PHYSICAL | VIRTUAL only (they need a restart, task 1 of the roadmap) |
| K-5 | PHYSICAL | UNIT only; the security suite has no case for it (KI-38) |
| IO-1 (IOMMU with DMA translation) | PHYSICAL: 30 groups translated, 0 identity | VIRTUAL only. AMD-Vi never ran on real hardware |
| K-6 (no weakening kernel parameter) | PHYSICAL | VIRTUAL (the parameter sweep, E-044). 0.1.8 also reads the line as systemd, dracut and kmod do: UNIT, those readers THEORETICAL (KI-60) |
| PM-2 (Protected Gaming Mode is in force) | PHYSICAL after the login. The check during the start failed at every start of 0.1.7 (KI-01); at the first start of 0.1.8 it said `met` (PHYSICAL, one start, E-280) | A changed sysctl: PHYSICAL (E-067). A masked hardening unit: VIRTUAL |
| K-10 (the kernel and initrd of a published release; `dev` only, 0.1.9) | PHYSICAL once: `dev`'s agent and verifier on the development PC in 0.1.8's Protected Gaming Mode, K-10 pass, verdict `met` (E-282, [record](../evidence/physical/attest-dev-2026-12-16/README.md)). UNIT on the genuine VIRTUAL vectors of the 0.1.7 base and of 0.1.8 (E-211) | An exchanged initrd, a second initrd file, an unlisted kernel: UNIT, also through the real verifier (E-211). The published initrd measured but not given to the kernel (`newc:`, a failing argument, another command reading it): UNIT (E-245, KI-147). The same through GRUB's graphical menu or rescue mode, which read files without a measured command, and an initrd on another or an unmeasured device: UNIT, GRUB's side THEORETICAL (E-250, KI-149, D-124); `gfxterm` selectable and rescue mode open on 0.1.8's GRUB, the reads not run: VIRTUAL (E-252). A kernel started without its initrd (a third unmeasured reader, a `for` loop's variable hooks) that could mount its root itself or take an initrd from memory: UNIT, GRUB's and the kernel's side THEORETICAL (E-253, KI-150, D-125); 0.1.8's kernel without its initrd panics before user space: VIRTUAL (E-252). The kernel build options that rule rests on are checked in every image build and by `tools/bootfiles.py add`: UNIT, and the real configs of 0.1.7, 0.1.8 and the next bases pass (E-254). The same gate needs the build options that K-2, K-3, K-4, K-5, IO-1 and K-8 take for granted (E-255, D-126), and since E-371 it takes the config file only when it is the config the kernel carries inside (D-132, UNIT; the 0.1.8 kernel passes) |

Results on the real PC: [status after login](../evidence/physical/first-start-2026-12-10/status-after-login.json),
[attestation](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json) (E-064),
[attacks without a restart](../evidence/physical/security-2026-12-11.md) (E-067). The checks that are reported but not
counted (PM-1, K-7 to K-9, IO-2, CPU-1, SB-4, VIRT-1, MB-3) passed locally on the PC. Remotely, K-7, K-9, CPU-1, VIRT-1
and MB-3 were `unknown`, as designed: an attester's claim cannot prove them.

### Capabilities

| Capability | Highest level | Evidence | Needs physical |
|---|---|---|---|
| Local verdict `met` (`sudo tgos status`, after the login) | PHYSICAL, at the first start of 0.1.7 and at the first start of 0.1.8 | [tgos-status.txt](../evidence/physical/first-start-2026-12-10/tgos-status.txt), E-064; E-280, [record](../evidence/physical/first-start-0.1.8-2026-12-16/README.md) | More PCs; a later start checked after the login |
| Status check during the start (`tgos-status.service`, used by the dashboard) | PHYSICAL. 0.1.7, **faulty**: `not_met` at all 9 starts that reached it. 0.1.8, with the fix: `met` at its first start (one start) | [all starts](../evidence/physical/starts-2026-12-10-to-14.txt), [2026-12-14](../evidence/physical/start-2026-12-14.txt); E-280, [record](../evidence/physical/first-start-0.1.8-2026-12-16/README.md) | Later starts of 0.1.8; more PCs |
| `met_on_virtual_tpm` with a virtual TPM | VIRTUAL | [0.1.7 release run](../evidence/M5/0.1.7/summary.txt), E-057 | - |
| Remote attestation with the PC's real TPM (Intel PTT) | PHYSICAL, verifier on the same PC | [verify-result.txt](../evidence/physical/first-start-2026-12-10/verify-result.txt), E-064 | A verifier on a second machine |
| A relying party requires the verdict and single checks when it checks a result (`tgos verify-result --require-met --require-pass CHECK`; `dev` only, 0.1.9) | UNIT, also on the real verifier's results for the genuine 0.1.8 boots (VIRTUAL vectors) | [record](../evidence/fixes/verify-result-require/README.md), E-261, [D-128](decisions.md#d-128) | A run on a real PC's result |
| A relying party refuses a PC started from an older release's kernel and initrd (`tgos verify-result --require-min-release VERSION`: K-10 passed and matched files published in VERSION or later; `dev` only, 0.1.9) | UNIT, also on the real verifier's results for the genuine 0.1.8 boots (VIRTUAL vectors) | [record](../evidence/fixes/require-min-release/README.md), E-266, [D-131](decisions.md#d-131) | A run on a real PC's result; a real verifier's result for an entry that several releases shipped |
| Attacks on the attestation that need no restart | PHYSICAL: 13 passed, 0 failed | [record](../evidence/physical/security-2026-12-11.md), E-067 | - |
| Tests that need a restart (Secure Boot off, a foreign MOK, General mode, changed kernel parameters, a refused module) | VIRTUAL: security suite 30 passed, 0 failed, 5 not executable | [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) | **Yes**, roadmap task 1 |
| EK certificate chain, Intel PTT | PHYSICAL, by 0.1.7's code and by 0.1.8's (candidate `3e08846`) | [record](../evidence/physical/intel-ptt-ek-chain.md), E-015, E-064; [0.1.8](../evidence/physical/ek-rules-2026-12-15.md), E-140 to E-142 | Other Intel generations (KI-90) |
| EK certificate chain, AMD fTPM and discrete TPMs | THEORETICAL: trust anchors only (D-005) | `data/tpm-roots` | **Yes** |
| EK certificate fetched online when the TPM has none stored | UNIT | `tests/test_review_regressions.py` | Yes |
| Protected Gaming Mode as the default start | PHYSICAL, all 10 starts | [all starts](../evidence/physical/starts-2026-12-10-to-14.txt) | More PCs |
| IOMMU lock: CAP_SYS_RAWIO dropped at every protected start; on `dev`, TGOS's initramfs already drops it, before udev and the boot splash ([D-129](decisions.md#d-129), UNIT) | Self-test PHYSICAL at every start; the attack (N-11) VIRTUAL | [self-test](../evidence/physical/first-start-2026-12-10/protected-selftest.txt) | The attack, on real hardware |
| General mode, and switching modes (`tgos mode`, `ujust tgos-mode`, the dashboard) | VIRTUAL; never started on a real PC | [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) (N-05) | **Yes** |
| Install from the ISO next to Windows | PHYSICAL, at the second try (E-062 failed, E-063 installed) | [record](../evidence/physical/first-install-2026-12-10.md) | More PCs |
| MOK enrollment at the blue screen | PHYSICAL, at the second try (KI-04) | [record](../evidence/physical/first-install-2026-12-10.md), E-063 | More PCs |
| The installer has the graphics firmware of AMD, Intel and NVIDIA cards and MediaTek's Wi-Fi firmware (KI-06, KI-118, D-114; `dev` only, unreleased): the ISO builds add Fedora's four packages, and a build stops when `tools/installer-firmware-check.py` does not find the firmware in the ISO | UNIT; the check run on the published 0.1.8 ISO (fails, as it should) and on Fedora's real file names (passes); a lab build of both ISOs passed it and the definitions equal bootc-image-builder's own plus the four lines (a lab build fact, E-283), and an unattended install worked in a VM (VIRTUAL, E-283) | E-270, E-272, [record](../evidence/fixes/installer-firmware/README.md); E-283, [lab run](../evidence/fixes/installer-firmware/lab/README.md) | **Yes**: a real PC without "GPU failed to initialize", and a MediaTek Wi-Fi card in the installer |
| Check of a Windows PC before installing (`tools/check-windows-pc.py`) | PHYSICAL for the firmware and the TPM. Its list of the player's games to keep on Windows (Steam, the Epic Games Launcher, the Riot Client) is UNIT only, in 0.1.8 | [record](../evidence/physical/windows-precheck.md), E-053; the games: E-101, [D-046](decisions.md#d-046) | More PCs; the game part on Windows |
| Signed updates: unsigned and foreign images refused, rollback and roll-forward | VIRTUAL | [0.1.7 release run](../evidence/M5/0.1.7/summary.txt), E-057 | **Yes** |
| Updates from GitHub's registry, found by an installed system | VIRTUAL, with the real registry and keys: an installed 0.1.7 took 0.1.8 by its daily update (33 checks). PHYSICAL once: the development PC took 0.1.8 by `rpm-ostree upgrade`, its daily update's path run by hand, and was `met` at the start of 0.1.8 | E-056, E-059; 0.1.8: E-144 ([log](../evidence/M5/0.1.8/github-update.txt)); E-148, E-280 ([record](../evidence/physical/first-start-0.1.8-2026-12-16/README.md)) | **Yes**: the daily update's timer changing a version on a real PC |
| Daily update started by its timer on the real PC | PHYSICAL: found no newer version (the `rpm-ostree` path, because the PC has a layered package) | [update-by-timer.txt](../evidence/physical/first-start-2026-12-10/update-by-timer.txt), E-069 | A run that loads a new version |
| `ujust tgos-updates` (`hold`, `nvidia`, `desktop`, `dev`), leaving for Bazzite and coming back | VIRTUAL | E-056, E-059, [install-and-recovery.md](install-and-recovery.md) | Yes |
| A version that greenboot took back is not loaded again by the daily update (KI-55, D-036; 0.1.8; a shutdown during the update on the bootc path, E-173 and D-086: `dev` only, unreleased); a notice at the login says that greenboot went back, or that GRUB started the previous version (E-222, D-110: `dev` only, UNIT, [record](../evidence/fixes/update-notice/README.md)) | UNIT; VIRTUAL (E-170's run showed KI-116; with the fix on `dev` the case passed, E-201; on rpm-ostree's path 0.1.8 showed KI-116 and `dev` passed, E-202) | E-087, [record](../evidence/fixes/failed-updates/README.md); a shutdown during the update: E-132, and on the bootc path E-173, [record](../evidence/fixes/bootc-shutdown/README.md); both in a VM: cases 8 and 7 of E-170's lab run, [record](../evidence/fixes/updates-back/README.md#the-lab-run-virtual-2026-12-15), and again with the fix, E-201, [record](../evidence/fixes/updates-back/e201/README.md) | In the VM greenboot's way back worked; at the shutdown the lock held, but greenboot then made the skipped version the next start (KI-116, high). Fixed on `dev` by E-178 and D-089, and the case passed in a VM with the fix (E-201, [record](../evidence/fixes/updates-back/e201/README.md)); on the rpm-ostree path too, where 0.1.8 makes the failed version the default again (E-202, [record](../evidence/fixes/rpmostree-shutdown/README.md)). On a PC |
| `ujust tgos-updates back`: one command goes back from a version that causes trouble; the daily update skips only that version (D-085; `dev` only, unreleased) | UNIT; VIRTUAL: all 88 checks of the second lab run | E-170, [record](../evidence/fixes/updates-back/README.md), [first lab run](../evidence/fixes/updates-back/README.md#the-lab-run-virtual-2026-12-15), second lab run E-201, [record](../evidence/fixes/updates-back/e201/README.md) | On a PC |
| `ujust tgos-updates status`: what updates do on this PC, in words (held, developer builds, skipped versions, the daily update), without a change or a password (D-111; `dev` only, unreleased) | UNIT | E-223, [record](../evidence/fixes/updates-status/README.md) | On a PC |
| The dashboard's page Updates: the running version, a version loaded for the next start, the daily update, the skipped versions, and a button that goes back to the version before, as `ujust tgos-updates back` does (D-155; `dev` only, unreleased) | UNIT; the window opened with real GTK 4.14 in a container, with stand-ins for rpm-ostree and pkexec | E-310, [record](../evidence/fixes/updates-page/README.md) | **Yes**: on TGOS itself (GTK 4.24, rpm-ostree, polkit's password window), in a VM, then on a PC |
| A login notice at the first start of a newer version, "TGOS was updated to ...", and a click on every update notice opens the page Updates (D-156; `dev` only, unreleased) | UNIT | E-311, [record](../evidence/fixes/updates-page/README.md) | A real first start after an update, on a desktop |
| An older version stays on the PC when an extra package, a kernel parameter or a second update would push it out, as a third line in the boot menu until the next update (KI-181, KI-180, D-157); after a version that does not start, the one that works becomes the default also with extra packages or three entries (KI-192, D-158) (`dev` only, unreleased) | UNIT, with the real ostree 2026.4 in a container; the lost version itself: PHYSICAL, on the development PC with 0.1.8 | E-314, E-315, [record](../evidence/fixes/keep-version/README.md) | **Yes**: a VM with an extra package: the shutdown, the boot menu, then a version that does not start |
| A new version whose first start never reaches greenboot's health check (a hang, a kernel panic, an emergency shell) is counted too: TGOS starts greenboot's count at the shutdown that writes the update into the boot menu, the previous version starts at the fifth start, and updates skip the version left (KI-10, D-112; `dev` only, unreleased) | UNIT; VIRTUAL (an emergency shell only: four starts, the previous version at the fifth, the version listed, the login note written) | E-224, [record](../evidence/fixes/count-starts/README.md); E-204, [lab run](../evidence/fixes/count-starts/vm-e204/README.md) | On a PC; other kinds of hang (a kernel panic, `rd.break`); a later update skipping the version and the notice on a desktop; whether a login of two minutes or more during a count ends it (Fedora's `grub-boot-success.timer` is shipped and enabled globally; on `dev` it no longer runs where greenboot is installed, KI-117, E-227, [D-113](decisions.md#d-113), UNIT; seen in a lab VM, E-207, VIRTUAL: skipped with the drop-in, without it the timer wrote 1 on a writable `/boot`; not during a count, not on a PC) |
| An update on a PC with layered packages has greenboot's way back too: TGOS sets greenboot's trigger when greenboot cannot ask rpm-ostree at the shutdown (KI-186, D-162; `dev` only, unreleased) | The fault: PHYSICAL, one update of the development PC. The fix: UNIT, with the image's own systemd and greenboot in a container | E-325, [record](../evidence/fixes/real-systemd/README.md) | An update of a PC or a VM with layered packages |
| A daily update that the updater put off, because the network was busy for example, is tried again every hour (KI-188, D-163); public time servers when the installer left only the router (KI-189, D-164); shorter waits for two programs at the shutdown (KI-187) (`dev` only, unreleased) | UNIT, with the image's own systemd and chronyd in a container | E-326 to E-328, [record](../evidence/fixes/real-systemd/README.md) | On a PC |
| Any version whose next starts stop before greenboot's health check is counted too, not only a new update: at every shutdown with nothing loaded TGOS starts greenboot's count for the running version, the previous version starts at the fifth start and becomes the default, and the login notice says so; the version is not listed, also when its counted starts fail greenboot's check (KI-151, D-135; `dev` only, unreleased). It is meant for Protected Gaming Mode starts that stop because they cannot check or measure the system's files (D-115) | UNIT | E-273, [record](../evidence/fixes/count-next-starts/README.md) | **Yes**: a lab VM whose protected start is made to stop four times, then a PC. K-10's PASS and the verdict `met` on a counted protected start must be shown before a release carries this change, because every protected start is a counted one then. Since E-262 (UNIT) the initramfs restarts instead of freezing, and that start is counted too ([D-115](decisions.md#d-115)); since E-265 (UNIT) a start that ends in a kernel panic restarts after 30 s until greenboot's check has passed ([D-130](decisions.md#d-130)). Still looping: the first start after an install, and a fault that the previous version shares |
| `tools/first-start-report.py`: a read-only report of a PC's first start of a new version (version, the start's own status check, `tgos status`, greenboot, the graphics card's rule, boot entries, event log, TPM), with the PC's names and ids replaced, ready to commit as evidence (roadmap tasks 2 and 3). With `--ek-template` it also makes the agent's transient endorsement key once and records only its template and D-123's answer | UNIT; PHYSICAL, two read-only runs before the first start (0.1.7 running), and one at the development PC's first start of 0.1.8 with `--ek-template` (exit 0, every checked row PASS, template L-1 accepted, E-280) | E-225, [record](../evidence/fixes/first-start-report/README.md); E-205, [baseline](../evidence/fixes/first-start-report/baseline-0.1.7/README.md); E-228, [record](../evidence/fixes/first-start-ek-template/README.md); E-280, [first start](../evidence/physical/first-start-0.1.8-2026-12-16/README.md) | On other PCs |
| A new version's protected kernel parameters reach a PC with local rpm-ostree changes when the daily update or the updater app loads it (KI-08, D-060; 0.1.8) | UNIT; VIRTUAL once (E-242): the word arrived through uupd on rpm-ostree's path, and the program then logged a false "went away" error (KI-165); `tgos status` not run after it | E-130, [record](../evidence/fixes/update-kargs/README.md); E-242, [record](../evidence/fixes/import-credentials/vm-e242/README.md#the-failed-check-a-wrong-message-on-rpm-ostrees-path-ki-165) | **Yes**: the first real PC takes this path |
| rpm-ostree asks for an administrator's password before a desktop program changes the next start or keeps root's update from it; the update keys and the rule are put back at every start, also when a FIFO or a huge file is in their place (KI-96, KI-100, KI-101, D-071, D-072; `dev` only, unreleased) | UNIT; not closed: uupd's load, memory and metered-network checks (its lock file is made root's alone, **[UNTESTED]** on a running system) | E-152, [record](../evidence/audit-2026-12-15/second-audit/fixes/updates.md) | **Yes**: polkitd and the unit in a VM, then the real PC |
| NVIDIA image | VIRTUAL, without an NVIDIA card; **[UNTESTED]** on a real GPU | E-059; 0.1.8: E-144, `ujust tgos-updates nvidia` and back from GitHub (17 checks, [log](../evidence/M5/0.1.8/github-nvidia.txt)) | **Yes** |
| Dashboard | Root helper PHYSICAL; the window VIRTUAL; the window on the real PC [UNVERIFIED] | [screens](../evidence/dashboard/screens/) | The window on a PC |
| Games with an anti-cheat | PHYSICAL: Fortnite (EAC Linux v2) below; briefly, Goose Goose Duck (EAC through Proton) at most 33 s online and Unturned (BattlEye) 14 min 45 s on an own server | [record](../evidence/physical/games-2026-12-11.md), E-065 | Whole matches of more titles (roadmap task 5) |
| Fortnite on TGOS | **PHYSICAL, one PC: `fully_verified`.** 8 online matches on 2026-12-13 and 14, TGOS 0.1.7 in Protected Gaming Mode, each in its own Easy Anti-Cheat session, no violation, no kick; two Blitz matches played to their end and won. Read afterwards from the PC's logs. Not recorded: TGOS's verdict at match time (the check during both starts said `not_met`; the saved result of 2026-12-14 shows PM-2 as the only failure, KI-01) | [record](../evidence/physical/fortnite-2026-12-13-and-14.md), E-122; the [owner's report](../evidence/owner-reports/fortnite-2026-12-15.md) came first | More PCs; a match with `tgos status` before and after |
| Epic launcher's own check | PHYSICAL: "0 failing". A counter-check of 19 cases: VIRTUAL | E-065, [E-068 record](../evidence/M7/eac/launcher-check/README.md) | - |
| Game matrix | 124 titles, 1 `fully_verified` (Fortnite, E-122); 71 with an open Linux path, 22 waiting for their publisher (4 of them run only on Valve's SteamOS, D-150), 21 blocked, 9 without a claim; the owner's report is listed apart and changed no status. For 15 titles the matrix records what the publisher said about Secure Boot, a TPM or attestation; 3 said Linux cannot give that proof (refreshed and extended 2026-12-22, E-300; sources only, no new run) | [matrix](game-compatibility-matrix.md), [record](../evidence/games-refresh-2026-12-22/README.md) | - |
| Which installed games are on the list, and what their status means for the player (`tgos games`, `ujust tgos-games`, the dashboard's Games page) | UNIT: Steam libraries, and Heroic's and legendary's Epic games, written by the tests; two independent provers' findings fixed. In 0.1.8. Since E-430 (UNIT, on `dev`) they also read Epic's own launcher for Linux, Lutris, Bottles, Faugus Launcher, GOG, itch, Heroic's other stores, Steam's shortcuts and the Windows launchers in Wine prefixes; **PHYSICAL on one PC:** Fortnite found in Epic's launcher, with 18 Steam games in 0.2 s (E-431). 0.1.8 reads none of these (KI-70). Since E-108 (UNIT, on `dev`) both show what the publisher said about Secure Boot, a TPM or attestation, and the dashboard puts this PC's checks next to it. Since E-301 (UNIT, on `dev`) `tgos games --find TITLE` answers for one title, installed or not (since E-430 it says which), and both name the titles that only Valve's SteamOS may run | E-100, [fixes](../evidence/games/FIXES.md), [D-045](decisions.md#d-045); E-101, [fixes](../evidence/games/prover-2/FIXES.md), [D-046](decisions.md#d-046); E-108, [D-096](decisions.md#d-096); E-301, [D-150](decisions.md#d-150); E-430 and E-431, [record](../evidence/games/launchers-2026-12-22/README.md), [D-200](decisions.md#d-200) | Real files of the other launchers (KI-240); the window |
| This PC's TPM (maker, firmware) and firmware that AMD, Activision, ST or the Linux kernel call faulty; faulTPM on AMD fTPMs of Zen 1 to 3; ROCA in an Infineon TPM's endorsement certificate (`tgos status`, the dashboard, the Windows pre-check); shown only, never part of the verdict (the verifier's own refusal of ROCA keys: next rows) | UNIT: a fake TPM in the tests; two independent provers' findings fixed. In 0.1.8. TPM-Fail on Intel PTT is not detected (KI-71) | E-102, E-103, [fixes and sources](../evidence/tpm/FIXES.md), [D-047](decisions.md#d-047), [D-048](decisions.md#d-048) | A real AMD fTPM, Intel PTT, Pluton, ST33 and Infineon TPM; tpm.msc on Windows |
| This PC's board and BIOS, the firmware's Kernel DMA Protection flag, and the pre-boot DMA flaw of boards that ASUS, GIGABYTE, MSI, ASRock and ASRock Rack listed (CERT VU#382314; `tgos status`, the dashboard, the Windows pre-check); shown only, never part of the verdict | UNIT: board files and ACPI tables made in the tests; an independent prover's findings fixed. In 0.1.8. The makers name chipsets, not BIOS versions: only a BIOS from before 2025 is known to lack the fix (KI-72) | E-103, [fixes and sources](../evidence/firmware-flaws/FIXES.md), [D-048](decisions.md#d-048) | A real board's data and ACPI tables; the registry and `GetSystemFirmwareTable` on Windows |
| Microsoft's 2023 Secure Boot certificates in the firmware's KEK and db (KEK 2K CA 2023, Windows UEFI CA 2023, UEFI CA 2023, Option ROM UEFI CA 2023; `tgos status`, the dashboard, the Windows pre-check); shown only, never part of the verdict | UNIT: lists made in the tests and the lab's OVMF logs; an independent prover's findings fixed. On `dev` (0.1.9), unreleased. TGOS's shim carries signatures under both UEFI CA 2011 and 2023, so it starts with either; a future shim may need the 2023 one (KI-73) | E-105, [record](../evidence/secureboot-certs/README.md), [D-080](decisions.md#d-080) | A real PC's KEK and db; Windows' `UEFICA2023Status`; whether Windows Update, a BIOS update or `fwupdmgr update` adds the certificates |
| The firmware's dbx (the list of revoked boot programs) compared with Microsoft's list: the 291 revocations of Microsoft's signed updates for 64-bit x86 PCs, its 154 optional ones apart, and Microsoft's certificates revoked there (`tgos status`, the dashboard, the Windows pre-check); this comparison is shown only, never part of the verdict (Microsoft's list itself counts in K-1: next row) | UNIT: lists made in the tests, Microsoft's signed update, and the lab's OVMF logs (VIRTUAL: 82 of 91 hold all of the list, 9 have Secure Boot off and an empty dbx); an independent prover's findings fixed. On `dev` (0.1.9), unreleased (KI-74) | E-106, [record](../evidence/secureboot-dbx/README.md), [D-081](decisions.md#d-081) | A real PC's dbx; whether Windows Update, `fwupdmgr update` or a BIOS update fills it; whether a real firmware refuses TGOS's shim when one of Microsoft's UEFI CAs is in dbx |
| A boot program or driver on Microsoft's dbx list (both tables, 445 hashes as of 2026-12-01) that is measured in PCR 2 or PCR 4 fails K-1, whatever the PC's own dbx holds; in `tgos status` and on the verifier, which judges with its own copy of the list; an empty copy fails every boot; the list's generator stops when Microsoft revokes an allowlisted shim, MokManager or GRUB | UNIT: logs made from the lab's vectors, local and remote, with a real and a virtual TPM; an independent review's fixes made (needs fixes, no false `met`); 37 planted faults caught; the lab's 64 distinct saved VM logs have no hit. On `dev` (0.1.9), unreleased (KI-111; the output size of such logs, KI-112, is bounded since E-215) | E-155, [record](../evidence/dbx-verifier/README.md), [D-078](decisions.md#d-078) | A real PC's boot with the rule (its PCR 4 held only shim, GRUB and the kernel, E-064, so no change is expected from PCR 4; its PCR 2 drivers are not in the evidence); no firmware ran a revoked program |
| A platform key that is a known test key (PKfail: `DO NOT TRUST` or `DO NOT SHIP` in its certificate's names, or AMI's test key by SHA-1), read from the measured PK in PCR 7: SB-1 is a warning, in `tgos status`, the dashboard and on the verifier; never part of the verdict ([D-117](decisions.md#d-117)) | UNIT: the test vectors' logs with the PK replaced; an independent review's fixes made; 24 planted faults caught. On `dev` (0.1.9), unreleased | E-235, [record](../evidence/fixes/pk-test-key/README.md) | No firmware with a test PK measured; AMI's key itself not tested; a leaked production key is not detectable this way |
| The verifier refuses a TPM key with ROCA's weakness (CVE-2017-15361), whatever the maker: an RSA endorsement key with ROCA's fingerprint makes the TPM `untrusted` and the verdict `not_met`; such an attestation key ends the session ([D-118](decisions.md#d-118)) | UNIT: a simulated TPM with real ROCA-form RSA keys through the real verifier; an independent review's fixes made; 11 planted faults caught. On `dev` (0.1.9), unreleased | E-236, [record](../evidence/fixes/ek-roca/README.md) | No real Infineon TPM with such a key read |
| The verifier refuses a TPM certificate that its maker revoked: a stored list made from the makers' CRLs (`data/tpm-roots/revoked.json`, 182 entries from 96 CRLs of 2026-12-16) covers the EK certificate, stored and TPM-sent CAs, and anchors; a renewed copy under the same key is used instead; it fetches nothing ([D-119](decisions.md#d-119)) | UNIT: throw-away keys through the real chain walk; 28 planted faults caught; an independent review's fixes made. On `dev` (0.1.9), unreleased | E-237, [record](../evidence/fixes/tpm-revocation/README.md) | No real EK certificate under a revoked CA seen; AMD's fTPM CA CRL and NSING's and Nations Technologies' CRLs not read ([KI-145](known-issues.md)); Intel's On-Die root CRL read since E-239 despite its non-strict encoding (no entries) |
| The verifier accepts only RSA attestation keys: an elliptic-curve AK ends the session, because TPM-Fail (CVE-2019-11090, CVE-2019-16863) gives its private key away on Intel's fTPM and ST33 TPMs before their fixes ([D-120](decisions.md#d-120)) | UNIT: a simulated TPM with an ECDSA AK through the real verifier; 7 planted faults caught; an independent review's points taken. On `dev` (0.1.9), unreleased | E-238, [record](../evidence/fixes/ak-ecc/README.md) | No real TPM with an elliptic-curve AK used; TGOS's agent never made one |
| An EK certificate chain through a DICE layer CA (a CA that carries DICE evidence: TcbInfo, UEID, Open DICE's extension, a DICE key purpose) gives TPM-1 PASS only if that CA's EKU names the EK purpose, or under Intel's On-Die CA or Intel's DICE SubCA (then a warning) | UNIT: certificates made in the tests, the real `Verifier` end to end; an independent review's fixes made; 29 planted faults caught; no stored certificate carries a DICE extension. On `dev` (0.1.9), unreleased (KI-62 residual) | E-210, [record](../evidence/fixes/ki62-dice-layer-ca/README.md), [D-105](decisions.md#d-105) | No real DICE TPM's chain seen; whether the development PC's on-die CAs carry a DICE extension is not recorded. A CA with neither an EKU nor DICE evidence still issues |
| On a TGOS Protected Gaming Mode boot, the verdict needs the kernel and the initrd of a published release (K-10): PCR 4's kernel and PCR 9's files against `data/reference/boot-files.json` (0.1.6 to 0.1.8, both images); an exchanged initrd, a second initrd file or an unlisted kernel give `not_met`; the image build stops when its own files are not listed | UNIT on the genuine VIRTUAL vectors of the 0.1.7 base and of 0.1.8, also through the real `Verifier`; the list read from the published images and the 0.1.8 bases; an independent review's fixes made; 23 of 25 planted faults caught. On `dev` (0.1.9), unreleased | E-211, [record](../evidence/fixes/boot-files/README.md), [D-106](decisions.md#d-106); E-282, [record](../evidence/physical/attest-dev-2026-12-16/README.md) | Passed once on a physical PC (E-282: `dev`'s agent and verifier, the development PC's installed 0.1.8); a failing case on real hardware and an installed 0.1.9 not run; no NVIDIA boot measured. Boots without `tgos.mode=protected` are judged without it; the deployment and user space are not pinned (R10). A TPM disk unlock and Protected Gaming Mode exclude each other (KI-135) |
| K-11, shown and not counted: the verifier and `tgos status` read which deployment the initrd reported in PCR 11 (D-115's word, from systemd's log, PCR 11's records only) and compare it with `data/reference/deployments.json`; it passes only for an initrd marked `pins_deployment` in `boot-files.json`, with K-6 passing and the whole word `tgos.mode=protected` in systemd's own reading of the line ([D-121](decisions.md#d-121); systemd's measured-OS mode stays off, D-115) | UNIT: logs built as systemd 262 writes them and a simulated TPM through the real verifier; 42 planted faults caught; an independent review's points taken. On `dev` (0.1.9), unreleased | E-240, [record](../evidence/fixes/deployment-pin/README.md) | No release measures a deployment yet; `dev` builds since E-258 do ([D-115](decisions.md#d-115); a lab VM showed the word between the barriers, E-231, VIRTUAL), but no entry is marked `pins_deployment`, so K-11 fails on every protected boot and changes no verdict; run once on a physical protected boot of 0.1.8, where it failed as expected and was not counted (E-282, PHYSICAL); SMBIOS credentials: see the next row ([KI-146](known-issues.md)) |
| K-12, shown and not counted: the verifier and `tgos status` compare every kernel module that IMA recorded in the TPM-bound part of PCR 10 (module files, and with `ima_policy=critical_data` modules loaded from memory) with `data/reference/kernel-modules.json` for the kernel K-10 matched (7.3.6 from the published 0.1.8 images); an entry is judged by its digest and template, never by its name; `pass` needs the start to have recorded critical data, else `warn`; without Secure Boot measured on, or with no module file recorded, `unknown` (E-375) ([D-133](decisions.md#d-133)) | UNIT: the genuine VIRTUAL 0.1.8 and 7.3.5 vectors (all 102 module entries of each 0.1.8 start listed, none of the 7.3.5 ones), entries built in the tests, the real `Verifier`; an independent review's fixes made; planted faults caught (record). On `dev` (0.1.9), unreleased | E-374, [record](../evidence/ima-modules/e374/README.md); E-375, [record](../evidence/ima-modules/e375/README.md); E-373, [research](../research/ima-module-attestation.md) | Not run on a PC or in a lab VM (lab case G queued); `dev`'s protected entry carries `ima_policy=critical_data` since E-375, so a start records modules loaded from memory, but no such start has run **[UNTESTED]**; whether TGOS's own initramfs keeps module files unchanged is **[UNTESTED]** |
| The deployment pin (D-115; `dev` only, unreleased): TGOS builds its own initramfs, which mounts a Protected Gaming Mode start's system with fs-verity required once its files have it; a timer migrates an installed PC's files two minutes after a start | VIRTUAL on earlier `dev` builds (E-231; E-263's timer in its step 11) | [record](../evidence/pinning/E-231/README.md), E-258, E-263, [image/README.md](../image/README.md) | A lab rerun, then a PC ([roadmap](roadmap.md) task 6) |
| The protected entry imports no system credentials: `systemd.import_credentials=no` keeps systemd from taking units and drop-ins from the SMBIOS type 11 OEM strings, qemu's fw_cfg or the initrd, and K-6 counts a word that switches the import back on ([D-122](decisions.md#d-122)) | VIRTUAL (E-242, one lab VM run: an SMBIOS credential's unit ignored on the protected entry, started on the General one; both update paths add the word to the protected entry only). UNIT: systemd v262.1's source read, measured lines judged by the real evaluation; 12 planted faults caught; an independent review's points taken. On `dev` (0.1.9), unreleased | E-241, [record](../evidence/fixes/import-credentials/README.md); E-242, [record](../evidence/fixes/import-credentials/vm-e242/README.md) | **[UNTESTED]** on a real PC; K-6 does not count the word's absence yet, so entries of 0.1.8 and before still import ([KI-146](known-issues.md)) |
| Performance | VIRTUAL, on a Fedora prototype and TGOS 0.1.1, without a GPU. A harness for real games (frame times, shader stalls, boot time) is built: UNIT, one VIRTUAL software-rendered run, and one PHYSICAL A/A check with vkcube on the development PC's Radeon (no game, no monitor) | [performance.md](performance.md), E-040; [game-performance-measurement.md](game-performance-measurement.md), E-114, E-128 | **Yes** |
| Reproducible builds | The desktop image id was identical in the lab, on GitHub and in the E-066 container. ISOs are not reproducible | [reproducibility](../evidence/M4/reproducibility.txt), [image/README.md](../image/README.md) | - |
| Publication on GitHub: only tested digests are signed | Done on GitHub's real service | `.github/workflows/image.yml`, E-059 | - |

## Real hardware

One PC so far: the development PC (Intel PTT, an AMD Radeon RX 9070 XT and Intel graphics). It runs TGOS 0.1.8 next to
Windows 11 since 2026-12-16 14:42 UTC, and 0.1.7 is its other entry. 0.1.8 came by the PC's own update path, staged on 2026-12-15
(E-148, PHYSICAL, [record](../evidence/physical/stage-0.1.8-2026-12-15.md)); at its first start every checked row of the
first-start report passed (E-280, PHYSICAL, [record](../evidence/physical/first-start-0.1.8-2026-12-16/README.md); roadmap task 3). It belongs to the project's owner, who plays games on it. The rules for it are rule 5 of
[CLAUDE.md](../CLAUDE.md). It is not "physically validated", because steps 4 to 6 of the protocol are not complete.

| Step of [physical-validation.md](physical-validation.md) | State on this PC |
|---|---|
| 0 Check from Windows before installing | PHYSICAL (E-053) |
| 1 Firmware settings | Secure Boot, PTT and VT-d on. Whether every setting was recorded: [UNVERIFIED] |
| 2 Install | PHYSICAL, at the second try (E-062, E-063) |
| 3 Local status | PHYSICAL, `met` after the login (E-064); on 0.1.8 `met` also in the status check during the start (E-280) |
| 4 Attest, verifier on a second machine | Partly: the verifier ran on the same PC (E-064; on 0.1.8 `met`, `hardware_trust: physical`, E-280) |
| 5 Attacks without a restart (`lab/suite/physical.py`) | PHYSICAL, 13 passed, 0 failed (E-067), with the version before its refactoring |
| 6 The tests that need a restart, General mode among them (`lab/suite/physical_restarts.py`) | Not run on the PC (roadmap task 1). Rehearsed in a lab VM on 2026-12-15 (VIRTUAL, E-175, [record](../evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)); the program refuses a real PC until the safety review with the VM |
| 7 DMA | Not run; needs a DMA test card |
| 8 Performance | Not run |

The steps were renumbered on 2026-12-15 (E-175): step 5 was General mode by hand, step 6 the negative tests; both are in the new steps 5 and 6.

Starts so far: the PC's journal holds 10 starts of 0.1.7 from 2026-12-10 to 2026-12-14, all in Protected Gaming Mode. All
9 starts that reached the status check during the start said `not_met` (KI-01). Only the first start was checked again
after the login (`met`) ([all starts](../evidence/physical/starts-2026-12-10-to-14.txt)). The daily update ran from its
timer on 2026-12-11 (E-069) and found no newer version. The first start of 0.1.8 (2026-12-16) said `met` in the status check
during the start, at 13.0 s after a wait of 0.11 s for `plymouthd` (KI-01's fix; PHYSICAL, one start, E-280).

The screen did not come back after the monitor had dropped its connection in 2 of these 10 starts: amdgpu powers the
Radeon down through ATPX, a laptop's switch that this board's BIOS offers and cannot work (KI-80, E-120). Since
2026-12-14 08:39 a workaround by hand keeps the card powered: `power/control` is `on` until the next start, and
`amdgpu.runpm=0` was staged for the next start. Since then the screen came back twice, after 7 h 26 min and 57 min
(PHYSICAL). The fix is in 0.1.8 (D-055). At the first start of 0.1.8 it kept the card powered: "runtime power management
switched off for this boot", `power/control` `on`, and no `amdgpu.runpm=0` on the command line (E-148 removed it; PHYSICAL,
E-280). On 2026-12-22 the owner reported that the monitor now wakes properly after a long sleep on 0.1.8 (PHYSICAL, the
owner's report, E-129): the fix alone keeps the screen coming back on this PC. The PC's journal also shows five suspends on
0.1.8 between 2026-12-18 and 2026-12-21, each resumed without an amdgpu or drm error; it does not show the screen itself
(PHYSICAL, E-340, [record](../evidence/physical/journal-starts-0.1.8-2026-12-22.md)).

## The lab

The lab is how TGOS is built and tested. Since 2026-12-11 it runs on the development PC, in one rootful podman container
named `tgos-lab` (decision [D-010](decisions.md#d-010), E-066). How to start, use and check it is in
[build-and-test.md](build-and-test.md#the-lab).

- **State:** the lab was built again on 2026-12-15, because its data had been lost. It ran the release run of 0.1.8
  (E-144, VIRTUAL). Its container is limited to 8 GiB of memory; the run used at most 6.2 GiB. Since the rebuild its data lies on the
  PC's system disk, not on the cached hard-disk stack of [D-011](decisions.md#d-011). Agents have no root on the PC, so only the owner can
  bring it up after a restart ([build-and-test.md](build-and-test.md#after-a-restart-of-the-pc)).
- **What it holds:** the VMs and images that the release run of 0.1.8 left. Among them
  `tgos-dev`, made again from 0.1.7 ([record](../evidence/M5/0.1.8/lab-rebuild-0.1.7/README.md)), with the snapshots `m6-protected-0.1.7`
  and `m6-protected-0.1.8`, `tgos-iso` and `tgos-mok`. The VM `rehearsal` and the trial images `localhost/tgos:0.1.8-wip` and
  `localhost/tgos-nvidia:0.1.8-wip` were in the lost data. Since E-170's lab run (2026-12-15) `localhost/tgos:dev` is `dev` at
  `0a90a9e`, the lab's build of v0.1.7 is `localhost/tgos:0.1.7-lab` (`lab/layered-update-test.sh` still takes v0.1.7 from
  `localhost/tgos:dev`), and `tgos-dev` is as the back test left it: revert it to a snapshot before use. The VM `rehearsal` was made
  again from `tgos-dev` for E-175's rehearsal, under `/srv/tgos-lab/vms/rehearsal`. Since E-200 (2026-12-15) the lab registry's
  `tgos:stable` names the take-back `tgos:0.1.7-floor` (`sha256:c8d4fe7f…`, whose version text is 0.1.7's), and the local images
  `localhost/tgos:takeback-0.1.7` and `localhost/tgos:dev-0a90a9e` (E-170's dev build) are there too. The lab-side clone
  `/srv/tgos-lab/work/dev-checkout` follows `dev`; what it held before E-200 and E-201 is in
  `/srv/tgos-lab/work/kept-2026-12-15-dev-checkout-before-e200` and `...-before-e201`. Since E-201 (2026-12-15) `localhost/tgos:dev`
  is `dev` at `ca69862`, with E-178's fix (`839f0b6e…`); E-170's build stays under `localhost/tgos:dev-0a90a9e`. E-204 built `dev`
  at `bca03ec` and kept the one before as `localhost/tgos:dev-ca69862`; since E-206 `localhost/tgos:dev` is `dev` at `e4595a8`
  (`f618923e…`), with `bca03ec`'s build under `localhost/tgos:dev-bca03ec`. E-206 left the VM `clock-onerror` and its ISO in
  `/srv/tgos-lab/images/e206`. Its ISO build overwrote the osbuild manifest of the lab's 0.1.8 LAB-unattended ISO (the dev image
  calls itself 0.1.8); that file is lost, its summary is in `evidence/M4/0.1.8/iso/`, and `SHA256SUMS` was computed again
  ([record](../evidence/fixes/clock-onerror/vm-e206/README.md)). Since E-207 (2026-12-16): `localhost/tgos:pr123-587ee61` (PR 123's
  head) and `localhost/tgos:dev-e4595a8` (the same build as `:dev`); registry tags `tgos:e207-a` and `tgos:e207-b`; a worktree of the
  lab clone at `/srv/tgos-lab/work/e207-src`; `tgos-dev` last ran the e207-b image (revert it before use).
  Never remove the container: `lab/host-container.sh stop` removes it.
- **Leftovers to remove**, after asking the owner: the work folders and VMs of the 0.1.8 engineers and provers, if any are
  found in the rebuilt lab; the folders `/srv/tgos-lab/work/kept-2026-12-15-*` once nothing in them is needed; the unused old
  VM `/opt/fast/rehearsal` inside the container.

## What 0.1.8 contains

Five parts, written by engineer agents on 2026-12-11 (E-071 to E-075). The first provers stopped at a usage limit. On
2026-12-15 new independent provers checked menu, status, base and installer, their findings were fixed or listed as known
issues, and every part's needs were applied to the documents and lab scripts (E-076 to E-079). That work ran in a cloud
container without a VM, a lab or a TPM, so it is UNIT or THEORETICAL unless a row says more. Releasing does not raise a level: each
result keeps the level of its own record. The EK rules were seen PHYSICAL on the development PC (E-140 to E-142). The release run
(E-144, VIRTUAL) used the whole of it, and its VIRTUAL results are listed in its record. A final review on 2026-12-15
found it ready for the release run (UNIT, [review](../evidence/fixes/real-pc/REVIEW-2026-12-15.md)); it was merged into `dev` the
same day in one pull request per part (PRs 8 to 14). What the provers could not show without a VM, and what the release run did or
did not show of it, is in [roadmap.md](roadmap.md#2-what-018-left-open).

| Part | What it changes | Highest level | Prover (2026-12-15, UNIT) |
|---|---|---|---|
| status | The status check during the start waits for processes recorded at the drop (KI-01); the certificate warning is gone (KI-02); an owner GUID chosen by the attacker no longer makes an enrolled key read as a well-known one (KI-47, critical, also in 0.1.7) | VIRTUAL; the fault itself is PHYSICAL; the KI-47 fix UNIT | needs_fixes: F1 critical (KI-47), F2 to F4 low, all fixed; F5 (links in the report) left as written ([result](../evidence/fixes/real-pc/status/prover/PROVER.md), [fixes](../evidence/fixes/real-pc/status/FIXES.md)) |
| menu | A boot-menu entry that leads back to the MOK screen, with a check of the key before it is enrolled, and the key file on the EFI partition (KI-04) | VIRTUAL (OVMF only); the key check UNIT, read in shim's source | needs_fixes: F1 medium, F2 to F6 low, all fixed; the fallback rests on Fedora's GRUB (KI-46), and right after an update greenboot's own fallback comes first (KI-115, THEORETICAL) ([result](../evidence/fixes/real-pc/menu/prover/PROVER.md), [fixes](../evidence/fixes/real-pc/menu/FIXES.md)) |
| base | Bazzite 45.20261207, kernel 7.3.6-ogc4.1, the base image's signature checked, `/dev/uhid` closed, build checks for udev rules and for ways out of the protected parameters | VIRTUAL in the lab; the GitHub path THEORETICAL. Trial images never started; the fixed build checks never saw a real base | needs_fixes: F1 high, F3 and F4 low, fixed; F2 medium fixed for the six forms found, the rest open (KI-48); the udev check's limits (KI-49) ([result](../evidence/fixes/real-pc/base/prover/PROVER.md), [fixes](../evidence/fixes/real-pc/base/FIXES.md)) |
| kernel | Tables and tests for kernel 7.3.6; K-6 counts `virtio_mmio.device` | UNIT and VIRTUAL; the genuine 7.3.6 boot vectors are read by the unit tests on `dev` since E-214 | None, by design; needs applied ([record](../evidence/fixes/real-pc/kernel/FIXES.md)) |
| installer | Clock chip, a required password, a page with the MOK answers, the key file, text mode (KI-03, KI-04, KI-07) | VIRTUAL on 0.1.7 ISOs with the changed files; report written afterwards from the record | good, six low findings: F1, F4 and F5 fixed; F2 and F3 open (KI-50, KI-51); F6 fixed on `dev` (KI-52, E-174, UNIT) ([result](../evidence/fixes/real-pc/installer/prover/PROVER.md), [fixes](../evidence/fixes/real-pc/installer/FIXES.md)) |

### Everyday defaults

Five small image defaults for annoyances that Linux gamers repeat, from the ranked list in
[linux-annoyances.md](linux-annoyances.md): Plasma Keyboard's hold-a-key pop-up off, a `gamemoderun` that starts the program
unchanged, shader caches of 10 GiB, Wi-Fi power saving off, and NetworkManager never renaming the PC. UNIT only (E-086): their tests read the files, and nothing
was started as an image or on a PC. They are in 0.1.8.

Three more are opt-in, because each gives something up: `ujust tgos-tweaks` turns on a Bluetooth headset that keeps its music quality when a program opens a
microphone, sound devices that do not go to sleep after 5 seconds (no pop after a pause), and a software mouse cursor. Each is one file in the person's own
settings folder (D-050, E-110). UNIT; the base's own WirePlumber read its two files on a made-up device (E-291), KWin has not, and nothing ran on a PC. They are in 0.1.8.

`ujust check-game-drives` is a read-only check of the folders where Steam keeps games: a drive that is not mounted, NTFS or FAT, read-only, `noexec`, no permission to write, little space (D-051, E-111). UNIT only: it has run on made-up lists and mount tables, not on a PC.

### Fixes in 0.1.8 beside the five parts

| Fix | Highest level | Record |
|---|---|---|
| The dashboard test that failed on every PC that runs TGOS (KI-20) | UNIT | E-080 |
| An AMD card that amdgpu would power down through ATPX on a desktop stays powered, so that the screen comes back (KI-80, D-055) | PHYSICAL on the development PC: the rule kept the card powered at the first start of 0.1.8 (E-280), and the owner reports the monitor waking after a long sleep (E-129); the rule UNIT on other PCs | E-120, E-280, E-129, [record](../evidence/fixes/real-pc/display-wake/README.md) |
| The health of SATA disks is read once at each start of Protected Gaming Mode, before the capability lock, with a desktop warning (KI-34, D-056) | The read PHYSICAL on the development PC (a result at each of nine starts, E-340); the warning UNIT | E-124, E-340, [record](../evidence/physical/journal-starts-0.1.8-2026-12-22.md) |

## On `dev`, not yet released

What `dev` holds beyond 0.1.8. It reaches PCs only with the next version, after its own release run.

### Everyday defaults after 0.1.8

One core dump is cut at 2 GiB (`/usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf`, D-052, E-112), so that a crashed program is copied, compressed and read up to 2 GiB instead of up to 32 GiB; a core that is cut has no stacks. UNIT; on the development PC (E-117, PHYSICAL) Steam games were seen to run with no core size limit, and a test core of 3 GiB took 2.6 s cut against 4.3 s whole, with no stutter in a running Vulkan program either way and no usable stack in the cut cores; by Wine's source, Windows games under Proton usually leave no core. The freeze it is meant for was reported once, its cause is not known, and it was not looked for on the PC's desktop. A freeze at full memory and the DualSense touchpad are not changed: the base already ships `systemd-oomd`, zram and `ds-inhibit`, whose values and rule were read on that PC (E-118, E-119; `ds-inhibit` switches the touchpad's kernel device off only while Steam holds the controller; KI-77).

`/usr/bin/game-performance` is a stand-in for the CachyOS command that guides paste into a game's launch options (D-053, E-113): it says it is not part of TGOS and starts the game as it is; it does not switch a power profile (the base's daemon is tuned-ppd and `powerprofilesctl` is not in it, E-291). UNIT only. The rest of round 4 (Discord, HDR, audio crackle, Heroic's drive access, the split-lock sysctl that the base already sets) is research in [linux-annoyances.md](linux-annoyances.md); the image does nothing for those (KI-78).

Two decisions of the same work are working defaults that the owner has not answered (E-115, THEORETICAL): TGOS ships no SELinux module for old Source engine games, because Bazzite's fix probably loosens SELinux for every program in the person's own domain; those games may have no sound or custom maps on community servers ([D-090](decisions.md#d-090), KI-120). The `game-performance` stand-in, Wi-Fi power saving off, the hostname mode and the 2 GiB core cut stay as they are, with no DualSense rule and no NVIDIA cleanup variable ([D-091](decisions.md#d-091)). Nothing of this was run on a PC.

A harness for measuring game performance, `bench/gameperf.py` ([D-054](decisions.md#d-054), E-114, KI-79): frame times from MangoHud logs, shader-compile stalls (a cold shader cache against a warm one), the boot time of the boot that is running, and a comparison that judges two groups only when each has at least 5 runs and they differ in nothing but the declared variable. [game-performance-measurement.md](game-performance-measurement.md) sets the rule that no tuning change is made without such a measurement, and says how a result is kept as evidence. UNIT, plus one VIRTUAL, software-rendered run in a cloud container, and one PHYSICAL A/A check on the development PC's Radeon under TGOS 0.1.7 (E-128, [record](../evidence/perf/2026-12-15-aa-vkcube/README.md)): vkcube with no monitor connected and MangoHud's limiter at 240 fps, the 8 GB cap applied, MangoHud 0.8.4; `compare` found no difference between the two equal groups. It has not been run on a real game (KI-79). None of the tuning defaults listed above was measured.

Game controller input counts as desktop activity, so that Plasma does not lock the screen or sleep during a game played only with a controller where Steam, the launcher or the game hold nothing: a small user service, `tgos-controller-activity` (D-057, E-127). KWin's own plugin for this is off by default in the base's Plasma. UNIT; the service also ran on the development PC with a made-up controller, and KWin's idle notifications resumed at each of its calls (PHYSICAL); not with a real controller, and not started by an image. The same sweep recorded two base rules that open keyboard input more widely than the desktop does (KI-83, KI-84).

The earlier everyday defaults and opt-in files (items 1 to 6, 10, 11, 14 and 15 of [linux-annoyances.md](linux-annoyances.md)) were read by the base's own programs in a cloud container, and each gave the intended value; for item 14 only that the file is found was seen (E-291, [record](../evidence/fixes/everyday-on-the-base/README.md)). That is no run on a PC: that the symptoms go away stays [UNTESTED]. Two settings that KDE already has, mouse acceleration and push-to-talk in games, are explained there and not changed ([D-147](decisions.md#d-147)).

Two sound defaults (E-290, KI-170). On mains power the PC's analog HD-audio chip stays awake in the desktop's settings "Balanced" and "Performance", to avoid the pop that some chips make when they power down and up: Bazzite's TuneD profiles include one script of TGOS's, which looks at the power supply when a profile starts ([D-145](decisions.md#d-145)). A PlayStation controller on a USB cable no longer becomes the default speaker and microphone of a person who chose none ([D-146](decisions.md#d-146)). UNIT; the base's own TuneD and WirePlumber also ran with the files on made-up devices in a cloud container. Nothing of it ran on a PC. `tools/unpack-base.py` unpacks the pinned base for such runs.

### Fixes after 0.1.8

| Fix | Highest level | Record |
|---|---|---|
| The image takes the tag `uaccess` back from the evdev, usbfs, hidraw and hiddev nodes of keyboards and mice, and from the event nodes of touchpads, touchscreens, tablets and pointing sticks, so the person at the screen no longer gets them; a Valve controller's hidraw node that Steam Input reads stays (KI-109). Only root and `wheel` may call input-remapper's root service; its GUI's root reader-service still reads any keyboard for every program of the person while it runs (KI-110, open). Cost: OpenRGB and Solaar lose Logitech's G mice, and Logitech keyboards behind a receiver or over Bluetooth (KI-83, KI-84, D-075, D-076, D-077; an independent review's fixes included) | The faults PHYSICAL (read-only sweep of the development PC); the fix UNIT, and udev's test mode (262.1) and both D-Bus brokers in a container; what Steam, OpenRGB and Solaar do with the devices read in their sources, not run | E-154, [record](../evidence/input-devices-2026-12-15/README.md) |
| The agent sends nothing over plain http to a loopback verifier until the kernel shows that root or the agent's own user owns the socket that answered; verifier answers have size limits; a task that ends during the PM-2 scan no longer counts as a holder; a failing `systemd-detect-virt` is no longer read as bare metal; one parser reads `attestation.conf` (second audit, KI-97, KI-102 to KI-105, D-070) | UNIT | E-151, [record](../evidence/audit-2026-12-15/second-audit/fixes/local.md) |
| The dashboard's privilege boundary (second audit): no polkit yes for systemd's `manage-units`, whose job mode a rule cannot see; the units are started through a pkexec trigger with one word (KI-95, D-073). A result or key named on the command line, and the result inside a status file chosen on the command line, is untrusted and never used (KI-98); the trigger runs systemctl with `--no-ask-password`; a user's game list is marked (KI-106); the pkexec dialog for `tgos` shows the command line, and the window finds no program through `PATH` (KI-99, D-074) | UNIT; no polkitd, pkexec or systemd PID 1 ran | E-153, [record](../evidence/audit-2026-12-15/second-audit/fixes/dashboard.md) |

### Restart tests (on `dev`)

`lab/suite/physical_restarts.py` runs every test that needs a restart as one command for the owner, step 6 of
[physical-validation.md](physical-validation.md). On 2026-12-15 it came to `dev`, and the six findings of its safety review
(S1 to S6) and the points of a second review without a VM were changed in code and tested with stand-ins for the PC
(UNIT, E-175, [record](../evidence/fixes/restart-tests/README.md)). The rehearsal in a lab VM followed on 2026-12-15. One series and every bad case of
`lab/suite/provoke_restarts.py` gave the expected results on 0.1.7 and 0.1.8 (VIRTUAL, E-175, [record](../evidence/fixes/restart-tests/rehearsal-2026-12-15/README.md)). One run lost
the series after its first restart, most likely through a window in `restart()` that the second review accepted (inferred from the code). That window is
closed in code since E-179 (UNIT, [record](../evidence/fixes/restart-tests/README.md#e-179-a-stop-signal-while-the-restart-is-queued)): a stop signal that comes while the restart is being queued waits, and `systemctl` runs in a process group of its own. Not yet: the VM cases of S1, S3 and S4, a safety review with the VM, and the run on the real PC (E-070).
Until the review, the program refuses a real PC. What is left: [HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md).

## Latest test results

| What | Result | Evidence |
|---|---|---|
| Unit tests, `main` (`5c9b454`), on the development PC outside the lab, 2026-12-14 | 1 failed (KI-20, only on a PC that runs TGOS), 1,715 passed, 37 skipped (KI-21) | [log](../evidence/handoff/unit-tests-on-the-development-pc-2026-12-14.txt) |
| Unit tests, `main` (`9fbe38f`), in the lab container, 2026-12-11 | 1,748 passed, 5 skipped | [lab README](../evidence/fixes/real-pc/lab/README.md) |
| Unit tests of the 0.1.7 release build | 1,717 passed, 1 skipped | [unit-tests.txt](../evidence/M4/0.1.7/unit-tests.txt) |
| Unit tests, `wip/0.1.8`, on the development PC outside the lab, 2026-12-14 | 1 failed (KI-20), 1,911 passed, 48 skipped | Hand-off file of the 0.1.8 work, deleted at the release (in the history of `dev`) |
| Unit tests, the 0.1.8 work after the provers' fixes, in a cloud container (Python 3.14), 2026-12-15 | 2,107 passed, 9 skipped (the lab's kernels and packages are missing there) | [log](../evidence/fixes/real-pc/unit-tests-2026-12-15.txt) |
| Unit tests, `dev` (`38401b7`, with the audit's command-line and policy fixes) merged with the EK and verifier fixes and the audit's records, in a cloud container (Python 3.13.18), 2026-12-15 | 2,945 passed, 59 skipped, no failure | [log](../evidence/audit-2026-12-15/whole-suite.txt), E-095 |
| Unit tests, `dev` (`37794b8`) with the KI-20 test fix, in a cloud container as root, with a met `/run/tgos/status.json` and without one, 2026-12-15 | 2,094 passed, 50 skipped, no failure, each time | [log](../evidence/fixes/ki-20/whole-suite.txt), E-080 |
| Unit tests, `dev` (`abc6966`) with the skipped-updates change (E-087), in a cloud container, 2026-12-15 | 2,191 passed, 50 skipped, no failure | [log](../evidence/fixes/failed-updates/whole-suite.txt) |
| Unit tests, `dev` (`3b825ae`) with the kernel-parameter change (E-130), in a cloud container, 2026-12-15 | 2,379 passed, 59 skipped, no failure | [log](../evidence/fixes/update-kargs/whole-suite.txt) |
| Unit tests of the 0.1.8 release build | 3,509 passed, 16 skipped | [unit-tests.txt](../evidence/M4/0.1.8/unit-tests.txt) |
| Security suite, 0.1.8 (VIRTUAL) | 35 tests: 30 passed, 0 failed, 5 not executable | [security report](../evidence/M6/tgos-dev-0.1.8/security-report.md) |
| Security suite, 0.1.7 (VIRTUAL) | 35 tests: 30 passed, 0 failed, 5 not executable | [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) |
| Attacks without a restart on the real PC (PHYSICAL) | 13 passed, 0 failed | [record](../evidence/physical/security-2026-12-11.md) |

How to run each of them: [build-and-test.md](build-and-test.md).
