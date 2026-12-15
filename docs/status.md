# Where TGOS stands

**As of 2026-12-14.** This page is the home of the current state: versions, branches, what is proven and how well, the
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
in the game matrix, and counts for nothing there.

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
| **0.1.7** | Released, the current version. `stable` has pointed to it since 2026-12-10 11:23 CST. Base: Bazzite 45.20261125 with kernel 7.3.5-ogc3.1.fc45. Two images: `tgos` (desktop) and `tgos-nvidia`. | Digests of both images and the update keys: [release/tested-images.json](../release/tested-images.json). Release run: E-057 ([summary](../evidence/M5/0.1.7/summary.txt)). Publication: E-059. |
| 0.1.7 ISO | Built and tested in the lab and on one PC; **not published**. It lacks the fix for an old GRUB file on the shared EFI partition ([known-issues.md](known-issues.md), KI-05). | [artifacts.txt](../evidence/M4/0.1.7/iso/artifacts.txt) |
| 0.1.6 | Previous release. Its digests are also in `release/tested-images.json`. | E-054 to E-056 |
| **0.1.8** | **Unfinished, unreleased, unreviewed.** It fixes the faults the first real PC showed and moves to Bazzite 45.20261207 with kernel 7.3.6-ogc4.1. | Branch `wip/0.1.8`, see [Work in progress](#work-in-progress) |

The version history, experiment by experiment, is in [DEVELOPMENT.md](../DEVELOPMENT.md) section 4.

## Branches

| Branch | What it holds |
|---|---|
| `main` | Released 0.1.7, plus documents, evidence and lab tools added after the release. It also holds one image file newer than any release, `image/installer/shared-efi.ks` (KI-05). |
| `dev`, `next` | Commit `224162a` of 2026-12-10, behind `main`. A push to `dev` builds both images on GitHub and publishes them as untested developer builds (`tgos-dev`, `tgos-nvidia-dev`). Bring `dev` up to `main` before the next push ([build-and-test.md](build-and-test.md#branches)). |
| `wip/0.1.8` | The unfinished 0.1.8. Its [HANDOFF-0.1.8.md](https://github.com/mattgrass2001-bit/tgos/blob/wip/0.1.8/HANDOFF-0.1.8.md) says what is done and what is left. Do not merge it as it is. |
| `wip/restart-tests` | The unfinished tool for the restart tests on a real PC (E-070 is reserved for it). Its [HANDOFF-restart-tests.md](https://github.com/mattgrass2001-bit/tgos/blob/wip/restart-tests/HANDOFF-restart-tests.md) says what is left. |
| `v0.1.6`, `v0.1.7` | Release tags. |

CI runs only on version tags, on pushes to `dev`, and when started by hand (`.github/workflows/image.yml`). Nothing runs on
pull requests or on other branches, so run the checks locally before you merge.

## What is proven, and how well

### The verdict and its checks

The verdict counts 14 checks: Epic's 12 published requirements, plus K-6 and PM-2 (decision
[D-009](decisions.md#d-009); `VERDICT_CHECKS` in `src/tgos/policy/checks.py`). The requirement behind each check is in
[requirements-matrix.md](requirements-matrix.md).

| Check | Passes on the real PC | Its failure case, highest level shown |
|---|---|---|
| TPM-1 (a TPM 2.0 is present; physical or virtual) | PHYSICAL: local and remote; the EK chain leads to Intel's on-die CA | A virtual TPM gives `met_on_virtual_tpm`: VIRTUAL. A log that no longer matches the quote: PHYSICAL (E-067) |
| MB-1, MB-2 (measured boot: log replay; logged command line) | PHYSICAL | Changed log or command line: PHYSICAL (E-067). A start through the firmware's own boot menu: **[UNTESTED]** |
| SB-1, SB-2, SB-3 (Secure Boot on; its key lists; no foreign MOK) | PHYSICAL | Hidden or missing key list: PHYSICAL (E-067). Secure Boot off, a foreign MOK: VIRTUAL only |
| K-1 to K-4 (lockdown, module signatures, kernel parameters) | PHYSICAL | VIRTUAL only (they need a restart, task 1 of the roadmap) |
| K-5 | PHYSICAL | UNIT only; the security suite has no case for it (KI-38) |
| IO-1 (IOMMU with DMA translation) | PHYSICAL: 30 groups translated, 0 identity | VIRTUAL only. AMD-Vi never ran on real hardware |
| K-6 (no weakening kernel parameter) | PHYSICAL | VIRTUAL (the parameter sweep, E-044) |
| PM-2 (Protected Gaming Mode is in force) | PHYSICAL after the login. **The check during the start fails at every start** (KI-01) | A changed sysctl: PHYSICAL (E-067). A masked hardening unit: VIRTUAL |

Results on the real PC: [status after login](../evidence/physical/first-start-2026-12-10/status-after-login.json),
[attestation](../evidence/physical/first-start-2026-12-10/attest-protected.cleaned.json) (E-064),
[attacks without a restart](../evidence/physical/security-2026-12-11.md) (E-067). The checks that are reported but not
counted (PM-1, K-7 to K-9, IO-2, CPU-1, SB-4, VIRT-1, MB-3) passed locally on the PC. Remotely, K-7, K-9, CPU-1, VIRT-1
and MB-3 were `unknown`, as designed: an attester's claim cannot prove them.

### Capabilities

| Capability | Highest level | Evidence | Needs physical |
|---|---|---|---|
| Local verdict `met` (`sudo tgos status`, after the login) | PHYSICAL, first start only | [tgos-status.txt](../evidence/physical/first-start-2026-12-10/tgos-status.txt), E-064 | More PCs; a later start checked after the login |
| Status check during the start (`tgos-status.service`, used by the dashboard) | PHYSICAL, **faulty**: `not_met` at all 9 starts that reached it | [all starts](../evidence/physical/starts-2026-12-10-to-14.txt), [2026-12-14](../evidence/physical/start-2026-12-14.txt) | The fix, on `wip/0.1.8`, is VIRTUAL |
| `met_on_virtual_tpm` with a virtual TPM | VIRTUAL | [0.1.7 release run](../evidence/M5/0.1.7/summary.txt), E-057 | - |
| Remote attestation with the PC's real TPM (Intel PTT) | PHYSICAL, verifier on the same PC | [verify-result.txt](../evidence/physical/first-start-2026-12-10/verify-result.txt), E-064 | A verifier on a second machine |
| Attacks on the attestation that need no restart | PHYSICAL: 13 passed, 0 failed | [record](../evidence/physical/security-2026-12-11.md), E-067 | - |
| Tests that need a restart (Secure Boot off, a foreign MOK, General mode, changed kernel parameters, a refused module) | VIRTUAL: security suite 30 passed, 0 failed, 5 not executable | [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) | **Yes**, roadmap task 1 |
| EK certificate chain, Intel PTT | PHYSICAL | [record](../evidence/physical/intel-ptt-ek-chain.md), E-015, E-064 | - |
| EK certificate chain, AMD fTPM and discrete TPMs | THEORETICAL: trust anchors only (D-005) | `data/tpm-roots` | **Yes** |
| EK certificate fetched online when the TPM has none stored | UNIT | `tests/test_review_regressions.py` | Yes |
| Protected Gaming Mode as the default start | PHYSICAL, all 10 starts | [all starts](../evidence/physical/starts-2026-12-10-to-14.txt) | More PCs |
| IOMMU lock: CAP_SYS_RAWIO dropped at every protected start | Self-test PHYSICAL at every start; the attack (N-11) VIRTUAL | [self-test](../evidence/physical/first-start-2026-12-10/protected-selftest.txt) | The attack, on real hardware |
| General mode, and switching modes (`tgos mode`, `ujust tgos-mode`, the dashboard) | VIRTUAL; never started on a real PC | [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) (N-05) | **Yes** |
| Install from the ISO next to Windows | PHYSICAL, at the second try (E-062 failed, E-063 installed) | [record](../evidence/physical/first-install-2026-12-10.md) | More PCs |
| MOK enrollment at the blue screen | PHYSICAL, at the second try (KI-04) | [record](../evidence/physical/first-install-2026-12-10.md), E-063 | More PCs |
| Check of a Windows PC before installing (`tools/check-windows-pc.py`) | PHYSICAL | [record](../evidence/physical/windows-precheck.md), E-053 | More PCs |
| Signed updates: unsigned and foreign images refused, rollback and roll-forward | VIRTUAL | [0.1.7 release run](../evidence/M5/0.1.7/summary.txt), E-057 | **Yes** |
| Updates from GitHub's registry, found by an installed system | VIRTUAL, with the real registry and keys | E-056, E-059 ([log](../evidence/M5/0.1.7/github-update.txt)) | **Yes**: no real PC has changed version yet (roadmap task 3) |
| Daily update started by its timer on the real PC | PHYSICAL: found no newer version (the `rpm-ostree` path, because the PC has a layered package) | [update-by-timer.txt](../evidence/physical/first-start-2026-12-10/update-by-timer.txt), E-069 | A run that loads a new version |
| `ujust tgos-updates` (`hold`, `nvidia`, `desktop`, `dev`), leaving for Bazzite and coming back | VIRTUAL | E-056, E-059, [install-and-recovery.md](install-and-recovery.md) | Yes |
| NVIDIA image | VIRTUAL, without an NVIDIA card; **[UNTESTED]** on a real GPU | E-059 | **Yes** |
| Dashboard | Root helper PHYSICAL; the window VIRTUAL; the window on the real PC [UNVERIFIED] | [screens](../evidence/dashboard/screens/) | The window on a PC |
| Games with an anti-cheat | PHYSICAL, briefly: Goose Goose Duck (EAC through Proton) at most 33 s online; Unturned (BattlEye) 14 min 45 s on an own server. No recorded whole match | [record](../evidence/physical/games-2026-12-11.md), E-065 | A recorded whole match (roadmap task 5) |
| Fortnite on TGOS | **None: reported, not recorded.** On 2026-12-15 the owner wrote that it "runs perfectly" and that one can "fully play with no issues". No version, mode, machine, match or log came with it. Epic's beta itself is confirmed by Epic's page | [owner's report](../evidence/owner-reports/fortnite-2026-12-15.md), [Epic's page as read](../evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md) | A recorded whole match (roadmap task 5) |
| Epic launcher's own check | PHYSICAL: "0 failing". A counter-check of 19 cases: VIRTUAL | E-065, [E-068 record](../evidence/M7/eac/launcher-check/README.md) | - |
| Game matrix | 45 titles, 0 `fully_verified`; one owner's report (Fortnite) is listed apart and changes no status | [matrix](game-compatibility-matrix.md) | - |
| Performance | VIRTUAL, on a Fedora prototype and TGOS 0.1.1, without a GPU | [performance.md](performance.md), E-040 | **Yes** |
| Reproducible builds | The desktop image id was identical in the lab, on GitHub and in the E-066 container. ISOs are not reproducible | [reproducibility](../evidence/M4/reproducibility.txt), [image/README.md](../image/README.md) | - |
| Publication on GitHub: only tested digests are signed | Done on GitHub's real service | `.github/workflows/image.yml`, E-059 | - |

## Real hardware

One PC so far: the development PC (Intel PTT, an AMD Radeon RX 9070 XT and Intel graphics). It runs TGOS 0.1.7 next to
Windows 11. It belongs to the project's owner, who plays games on it. The rules for it are rule 5 of
[CLAUDE.md](../CLAUDE.md). It is not "physically validated", because steps 4 to 6 of the protocol are not complete.

| Step of [physical-validation.md](physical-validation.md) | State on this PC |
|---|---|
| 0 Check from Windows before installing | PHYSICAL (E-053) |
| 1 Firmware settings | Secure Boot, PTT and VT-d on. Whether every setting was recorded: [UNVERIFIED] |
| 2 Install | PHYSICAL, at the second try (E-062, E-063) |
| 3 Local status | PHYSICAL, `met` after the login (E-064) |
| 4 Attest, verifier on a second machine | Partly: the verifier ran on the same PC (E-064) |
| 5 General mode | Not run |
| 6 Negative tests | The part without a restart: PHYSICAL, 13 passed, 0 failed (E-067). The restart part: not run (roadmap task 1) |
| 7 DMA | Not run; needs a DMA test card |
| 8 Performance | Not run |

The branch `wip/restart-tests` renumbers steps 5 and 6.

Starts so far: the PC's journal holds 10 starts of 0.1.7 from 2026-12-10 to 2026-12-14, all in Protected Gaming Mode. All
9 starts that reached the status check during the start said `not_met` (KI-01). Only the first start was checked again
after the login (`met`) ([all starts](../evidence/physical/starts-2026-12-10-to-14.txt)). The daily update ran from its
timer on 2026-12-11 (E-069) and found no newer version.

## The lab

The lab is how TGOS is built and tested. Since 2026-12-11 it runs on the development PC, in one rootful podman container
named `tgos-lab` (decision [D-010](decisions.md#d-010), E-066). How to start, use and check it is in
[build-and-test.md](build-and-test.md#the-lab).

- **State: down** since the PC restarted on 2026-12-14. Agents have no root on the PC, so only the owner can bring it up
  ([build-and-test.md](build-and-test.md#after-a-restart-of-the-pc)). Its data lies on fully allocated image files on the PC's hard disk,
  mapped with the device mapper and cached on the SSD (`lab/host-container/slow-disk.sh`, [D-011](decisions.md#d-011)).
  The PC-specific script that brings this stack back after a restart, and a READ-ME next to it, are on the PC, outside
  the repository, because they name the PC's disks.
- **What it holds** (as of 2026-12-11; not re-checked since the restart):
  - VM `tgos-dev` (0.1.7), stopped at the snapshot `m6-protected-0.1.7`, ready for the next release run;
  - VM `rehearsal` (0.1.7) for the restart tests, which lives only inside the container. Never remove the container:
    `lab/host-container.sh stop` removes it. Revert `rehearsal` to `m6-protected-0.1.7` before the next rehearsal;
  - the trial images `localhost/tgos:0.1.8-wip` and `localhost/tgos-nvidia:0.1.8-wip`. They are not release builds and
    were never started;
  - the 0.1.8 engineers' VMs and work folders.
- **Leftovers to remove**, after asking the owner: the 0.1.8 engineers' work folders and VMs, once 0.1.8 is released.
  If the lab moves elsewhere, also its data files on the PC's hard disk and its write cache on the SSD.

## Work in progress

### 0.1.8 (branch `wip/0.1.8`)

Five parts, written by engineer agents on 2026-12-11. Independent provers stopped at a usage limit before they finished.
Nothing in 0.1.8 is PHYSICAL, and nothing is independently proven. Details, prover findings and the remaining steps
with acceptance criteria are in `HANDOFF-0.1.8.md` on the branch.

| Part | What it changes | Highest level | Prover |
|---|---|---|---|
| status | The status check during the start waits for processes recorded at the drop (KI-01); the certificate warning is gone (KI-02) | VIRTUAL; the fault itself is PHYSICAL | Stopped; repeated the VM result |
| menu | A boot-menu entry that leads back to the MOK screen, and the key file on the EFI partition (KI-04) | VIRTUAL (OVMF only) | Stopped, with findings that are not yet confirmed |
| base | Bazzite 45.20261207, kernel 7.3.6-ogc4.1, the base image's signature checked, `/dev/uhid` closed | VIRTUAL in the lab; the GitHub path THEORETICAL. Trial images never started | Stopped, with a finding |
| kernel | Tables and tests for kernel 7.3.6 | UNIT and VIRTUAL; genuine 7.3.6 boot vectors are missing | None, by design |
| installer | Clock chip, a required password, a page with the MOK answers, the key file, text mode (KI-03, KI-04, KI-07) | VIRTUAL on 0.1.7 ISOs with the changed files; **no report, unfinished** | Never started |

### Restart tests (branch `wip/restart-tests`)

`lab/suite/physical_restarts.py` runs every test that needs a restart as one command for the owner, step 6 of the
branch's `docs/physical-validation.md`. It is unfinished: a safety review stopped with six open findings (S1 to S6), the
bad cases (`lab/suite/provoke_restarts.py`) never ran, and nothing about it is recorded as evidence yet. Details are in
`HANDOFF-restart-tests.md` on the branch.

## Latest test results

| What | Result | Evidence |
|---|---|---|
| Unit tests, `main` (`5c9b454`), on the development PC outside the lab, 2026-12-14 | 1 failed (KI-20, only on a PC that runs TGOS), 1,715 passed, 37 skipped (KI-21) | [log](../evidence/handoff/unit-tests-on-the-development-pc-2026-12-14.txt) |
| Unit tests, `main` (`9fbe38f`), in the lab container, 2026-12-11 | 1,748 passed, 5 skipped | [lab README](../evidence/fixes/real-pc/lab/README.md) |
| Unit tests of the 0.1.7 release build | 1,717 passed, 1 skipped | [unit-tests.txt](../evidence/M4/0.1.7/unit-tests.txt) |
| Unit tests, `wip/0.1.8`, on the development PC outside the lab, 2026-12-14 | 1 failed (KI-20), 1,911 passed, 48 skipped | `HANDOFF-0.1.8.md` on the branch |
| Security suite, 0.1.7 (VIRTUAL) | 35 tests: 30 passed, 0 failed, 5 not executable | [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) |
| Attacks without a restart on the real PC (PHYSICAL) | 13 passed, 0 failed | [record](../evidence/physical/security-2026-12-11.md) |

How to run each of them: [build-and-test.md](build-and-test.md).
