# Known issues and unsolved problems

**As of 2026-12-14.** This page is the home of every known defect, limitation and open problem of TGOS. The IDs KI-01
to KI-45 are stable: never renumber or reuse one. When an issue is fixed in a release, mark it "fixed in 0.1.x" with
the evidence, and keep the row. The security residual risks R1 to R14 have their home in
[threat-model.md](threat-model.md) section 5. They are listed here only by one line ([below](#security-residual-risks)).
What is planned is in [roadmap.md](roadmap.md). The verification levels (PHYSICAL, VIRTUAL, UNIT, THEORETICAL) are
defined in [status.md](status.md#verification-levels).

## Defects in TGOS

| ID | Problem | Affects | Effect, and what to do | State |
|---|---|---|---|---|
| KI-01 | The status check during the start (`tgos-status.service`) says `not_met`, failing PM-2. The boot splash's process `plymouthd` still holds CAP_SYS_RAWIO when the check counts such processes. The unit waits for `plymouth-quit-wait.service`, not for the process to exit. | 0.1.7 and earlier, in Protected Gaming Mode | Seen at every start of the real PC: 9 of 9 (PHYSICAL, [all starts](../evidence/physical/starts-2026-12-10-to-14.txt)). The dashboard shows NOT MET until it is refreshed. Nothing is less protected. After the login, the dashboard's Refresh or `sudo tgos status` gives the right verdict. | Fix on `wip/0.1.8` (part "status"), VIRTUAL only |
| KI-02 | A `CryptographyDeprecationWarning` at every start: a certificate in the firmware's `db` list has serial number 0 (`src/tgos/policy/measured.py`, where `db` certificates are read). | 0.1.7 | Journal noise only. | `db` part fixed on `wip/0.1.8`. The same library warning could come from other certificate parsers (`src/tgos/agent/agent.py`, `src/tgos/tpm/ekcert.py`); not seen |
| KI-03 | The 0.1.7 installer leaves the PC's clock chip on UTC next to Windows. Two things write UTC: the kernel, and Anaconda's own clock command, because the installer system has no time zone. Merely booting the installer with a network does it. | 0.1.7 ISO | Windows shows the wrong time; TGOS's first start runs hours ahead for a few seconds. Set Windows' clock again ([install-and-recovery.md](install-and-recovery.md)). The older records say only the kernel wrote it; the cause above was found later, VIRTUAL. | Fix (`clock.ks`) on `wip/0.1.8`, VIRTUAL |
| KI-04 | The MOK password is not shown on the screen that asks for it. A missed or failed MOK screen can only be reached again with Secure Boot off or from another system. | 0.1.7 | A dropped request makes the first start fail ("bad shim signature"): PHYSICAL (E-063). Put the request back from Windows or another system ([install-and-recovery.md](install-and-recovery.md)). | Fixes on `wip/0.1.8` (parts "menu" and "installer"), VIRTUAL |
| KI-05 | The ISO stops when the shared EFI partition holds an old Linux's GRUB file (`grub2-mkconfig` exits with 1). | The released 0.1.7 ISO | The installation aborts: PHYSICAL (E-062). Remove the old Linux's boot files, then install again ([install-and-recovery.md](install-and-recovery.md) section 7; partly **[UNTESTED]**). | Fixed on `main` (`image/installer/shared-efi.ks`), in no released ISO |
| KI-20 | The unit test `test_tgos_run_dir_is_ignored_without_the_testing_flag` (`tests/test_round4_protocol.py`) reads the real `/run/tgos/status.json`, so it fails on any PC that runs TGOS. | `main` and both `wip/` branches | One expected failure outside the lab ([log](../evidence/handoff/unit-tests-on-the-development-pc-2026-12-14.txt)). | Open: the test needs isolation |
| KI-41 | The dashboard's legend says that a value with the basis "attester-reported" can never make a check pass (`src/tgos/dashboard/model.py`, `BASIS`). But a remote PM-2 passes with exactly that basis, as the real PC's signed result shows. | 0.1.7 | Only the legend's text is wrong: for the verdict such a pass counts as nothing more than a missing failure ([D-009](decisions.md#d-009), [D-023](decisions.md#d-023)). | Open |
| KI-22 | `/boot` gets 45 s to appear, and udev starts only after `tgos-protected-hardening`. On a very slow disk a protected start can end in emergency mode. | The 0.1.7 unit, unchanged on `wip/0.1.8` | Seen once in about 80 VM starts (VIRTUAL). Press Enter to continue, or restart. | Open; a longer time limit is the owner's decision ([roadmap](roadmap.md#waiting-for-the-owner)) |
| KI-23 | One VM start of about 80 hung for 20 minutes at the boot splash. | Seen during the 0.1.8 work (VIRTUAL) | Cause unknown; not seen in about 70 later starts. Reset. | Open; recorded only in `evidence/fixes/real-pc/status/README.md` on `wip/0.1.8` |

## Platform limitations

| ID | Problem | Affects | Effect, and what to do | State |
|---|---|---|---|---|
| KI-06 | The installer says "GPU failed to initialize": it has the graphics drivers but not their firmware. | 0.1.7 ISO | A message only. The installer's pages worked on the Radeon RX 9070 XT (PHYSICAL, E-062). | Open. Whether 0.1.8 changes it: [UNVERIFIED] |
| KI-08 | With locally layered packages, updates go through `rpm-ostree`, which does not apply a new version's `kargs.d`. `sudo bootc upgrade` refuses on such systems. | 0.1.6 and later | A version that adds a protected parameter arrives without it, and the verdict fails until it is put back: `ujust tgos-restore-parameters`, then restart ([install-and-recovery.md](install-and-recovery.md) section 6). The real PC is on this path (E-069). | Documented. A change of version on this path was never shown, not even in a VM |
| KI-09 | A version taken back on GitHub: a PC with local `rpm-ostree` changes follows only within one base date, and an older base needs `--allow-downgrade`. A PC that already loaded the bad version starts it once. | 0.1.6 and later | `sudo rpm-ostree upgrade --allow-downgrade`, or the boot menu and `ujust tgos-updates hold` ([install-and-recovery.md](install-and-recovery.md) section 6). | Shown in a container test only (E-055). 0.1.8 changes the base, so taking `stable` back to 0.1.7 would not reach such PCs |
| KI-10 | Only a failed start-up health check triggers the automatic way back. A hang or a black screen does not. | All versions | The user chooses the older entry in the boot menu. | By design ([D-029](decisions.md#d-029)) |
| KI-24 | Anaconda 45.30's question "Connect via RDP / Use text mode" stops with an error at either answer when a network is connected. | 0.1.7 ISO, and the 0.1.8 work | A text-mode installation is blocked while a network is connected. Without a network: [UNVERIFIED]. | Upstream; `evidence/fixes/real-pc/installer/README.md` on `wip/0.1.8` |
| KI-25 | In Bazzite 45.20261207, `ujust check-anticheat --unset-kargs` removes four of TGOS's protected parameters from the next start. The new base also adds `quiet rhgb` to every command line (`10-bazzite-plymouth.toml`; K-6 counts neither word). | The 0.1.8 base | A user who follows Bazzite's recipe would lose the verdict. | Both handled on `wip/0.1.8` (the recipe only looks; `quiet rhgb` kept); unreleased. [Base check](../evidence/M4/0.1.8/base/README.md), E-060 |
| KI-26 | 0.1.8 closes `/dev/uhid`, which the base's package `logitech-trueforce` opens to every user. `logi-ffb` then works only as root, and Sunshine's own rule opens it again. | `wip/0.1.8` | Owners of Logitech wheels lose `logi-ffb`. Read from the source, never tried with a wheel. | Unreleased; decide before release |
| KI-33 | What EAC's service and Epic's servers check while a game runs is unknown. Epic's launcher reads the command line, not the state. It ignores enrolled keys: a MOK on nobody's list passes the launcher, while TGOS says `not_met` (SB-3). | All versions | TGOS's verdict and the launcher's can differ. | Not ours to fix. [E-068 record](../evidence/M7/eac/launcher-check/README.md), threat-model R11 |
| KI-34 | Limits of Protected Gaming Mode by design: undervolting and TDP tools, DKMS or akmods with an own key (SB-3), VirtualBox, VFIO **[UNTESTED]**, kdump and kexec, hibernation, SMART and `hdparm` (not tested), programs with a forced `cap_sys_rawio` file capability, cardwire GPU blocking **[UNTESTED]**. | All versions | Use General mode for these. | By design: [protected-gaming-mode.md](protected-gaming-mode.md) section 3 |
| KI-35 | Instructions nobody has tried: basic graphics mode, removing an old Linux's files, custom partitioning that keeps `/home`, MSI's Secure Boot enforcement, TPM disk unlock after a TPM clear, Fedora Media Writer, a start through the firmware's boot menu, NVIDIA on a real GPU, the EAC `ujust` recipes. | 0.1.7 | Each is marked **[UNTESTED]** in [install-and-recovery.md](install-and-recovery.md). | Open |
| KI-36 | Hardware never tested: an AMD fTPM, a discrete TPM, an NVIDIA GPU, any second PC, a verifier on a separate machine, DMA from a device (X-01), a TPM bus interposer (X-02), physical TPM provenance (X-03), firmware that does not verify or measure (X-04), a relay (X-05). | All versions | Results on such hardware are unknown. | Roadmap task 4; the X-tests are "not executable" in the [security report](../evidence/M6/tgos-dev-0.1.7/security-report.md) |

## Security residual risks

These are accepted or open risks of the design, not bugs. Changing one needs a decision record.

| ID | Problem | Affects | Effect, and what to do | State |
|---|---|---|---|---|
| KI-07 | An administrator account without a password can become root without being asked (`nullok`). | 0.1.7, when "Require a password" was not ticked at installation | Undoes much of Protected Gaming Mode's protection against ordinary programs. Give the account a password. | `wip/0.1.8` requires a password, VIRTUAL |
| KI-11 | The first switch from 0.1.5 to the published address was protected by HTTPS only. An older signed version is accepted. | All versions | A downgrade to an older signed version is possible. It is also the intended way back ([D-028](decisions.md#d-028)). | By design; [threat-model.md](threat-model.md) section 4.6 |
| KI-12 | No fixed update schedule: Bazzite's fixes reach TGOS only with a TGOS release. 0.1.7 is on Bazzite 45.20261125; Bazzite's stable is 45.20261207 (kernel 7.3.6). | 0.1.7 | Security fixes arrive late. | 0.1.8 moves to the new base (roadmap task 2) |
| KI-13 | Both private update-signing keys are on the development PC. The spare belongs offline. | 0.1.6 and later | Whoever steals both can sign updates that every TGOS PC accepts (threat-model R8). | The owner's step ([roadmap](roadmap.md#waiting-for-the-owner)) |
| KI-14 | The signing key is a GitHub repository secret. A push to `dev` runs `.github/scripts/dev.sh` from the pushed commit with the key, and a push token on the development PC can be read by every program of that account. A stolen token is a stolen update key. | 0.1.6 and later | Options: a separate key for developer builds, a GitHub environment limited to `v*` tags with a required reviewer, a rule for `dev`, signing outside GitHub. | The owner decides ([roadmap](roadmap.md#waiting-for-the-owner)) |
| KI-28 | K-6 is a reject list, and its sweep is per kernel. The sweep's fixture is from kernel 7.3.5 (E-044); genuine 7.3.6 boot vectors are missing. | All versions; 0.1.8 | An unreviewed kernel parameter or combination can slip through (threat-model R14). | Open; a new sweep belongs to each new kernel |
| KI-29 | What boots is not pinned: an old but validly signed kernel is accepted, root can change the initrd, and user space and `/etc` are not measured. | All versions | threat-model R10. | Reference values per release: roadmap task 6 |
| KI-30 | A remote verifier sees requests, not states: the IOMMU, BPF LSM and runtime enforcement are reported by the attester. They can add a failure, never prove a pass ([D-023](decisions.md#d-023)). | All versions | - | By design; [threat-model.md](threat-model.md) section 4 |
| KI-42 | The local check `tgos status` cannot tell a virtual TPM from a real one by itself. It relies on detecting the VM (`systemd-detect-virt`, else the CPU's hypervisor flag). In a VM that hides itself, the local TPM-1 passes and the local verdict can be `met`. | All versions | Only remote attestation proves a physical TPM, through its endorsement certificate; there a virtual TPM never gives `met`. The lab's VMs are detected and give `met_on_virtual_tpm`. | By design, THEORETICAL (never tried); [security-invariants.md](security-invariants.md) INV-03 |
| KI-31 | The development verifier is not fit for a public network (no limits per client, no proxy). Its verdicts are not anti-cheat decisions, and no vendor has accepted TGOS. | All versions | - | Open; [threat-model.md](threat-model.md) section 4.5 |

| Risk ([threat-model.md](threat-model.md) section 5) | Status there |
|---|---|
| R1 Appending to PCR 8 or 14 after the start | MITIGATED (sealed by IMA's `boot_aggregate`) |
| R2 Changing an IOMMU group's domain type at run time | PARTIAL: the lock holds for the running protected start, but cannot be attested; KI-01 belongs here |
| R3 DMA and PCIe hardware cheats | PARTIAL; no physical DMA test (X-01) |
| R4 Root in user space before the anti-cheat loads | PARTIAL |
| R5 eBPF programs against the anti-cheat | PARTIAL |
| R6 Relay ("cuckoo") attestation | PARTIAL; X-05 not executable |
| R7 Cheating from a VM | MITIGATED by disclosure: a virtual TPM never gives `met` |
| R8 A stolen signing key | OPEN by nature (KI-13, KI-14) |
| R9 A user-enrolled MOK loads modules in Protected Gaming Mode | PARTIAL: detected by SB-3, not prevented |
| R10 The deployment is not pinned | OPEN (KI-29) |
| R11 The vendor's anti-cheat service on TGOS | PARTIAL: installs and starts; game time untested |
| R12 The handheld IOMMU exemption | By design: fails closed |
| R13 False failures on real firmware | OPEN (KI-18, KI-36) |
| R14 Kernel build options and unreviewed parameters | PARTIAL (KI-28) |

## Process and tooling

| ID | Problem | Effect, and what to do | State |
|---|---|---|---|
| KI-21 | 37 unit tests are skipped outside the lab: they need ISO tools, lab-only packages, root, CAP_SYS_RAWIO (which Protected Gaming Mode removes), the lab's kernel images, or a UKI. | Less coverage on the development PC. Run the full set in the lab ([build-and-test.md](build-and-test.md#unit-tests)). | By environment |
| KI-27 | The image `registry:2` was pulled from Docker Hub for lab work on 0.1.8. | A supply-chain question for the lab. | Decide before 0.1.8 is released |
| KI-32 | No recorded whole match with an anti-cheat; 0 of 45 titles `fully_verified`. The owner reported on 2026-12-15 that Fortnite plays fully on TGOS, but gave no version, machine or log ([report](../evidence/owner-reports/fortnite-2026-12-15.md)). | The game matrix cannot show a played game yet ([matrix](game-compatibility-matrix.md)). | Roadmap task 5 (owner) |
| KI-37 | The restart tests have not run on a real PC. The tool's safety review stopped with six open findings, its bad cases never ran, and the refactored `lab/suite/physical.py` has not run on the real PC again. | Physical validation stays incomplete. | Roadmap task 1; `HANDOFF-restart-tests.md` on `wip/restart-tests` |
| KI-38 | K-5 has no failure case in the security suite; it is covered by unit tests only. | A regression in K-5 would show only in unit tests. | Open |
| KI-39 | The lab runs as root in one container on the development PC. It guards against mistakes, not hostile software. The set-up script of its disk stack is not in the repository, and the lab is down after every restart of the PC. | Only the owner can start it ([status.md](status.md#the-lab)). Lessons from moving it there: [lab README](../evidence/fixes/real-pc/lab/README.md) (E-066). | Open |
| KI-43 | `tools/linkcheck.py` always exits with 0, even when it finds broken links. | It cannot stop a script or a hook; read its last line ("0 broken links"). | Open |
| KI-44 | Some comments and headers in `lab/` still describe the old lab in WSL: `lab/lib.sh`, `lab/suite/run-suite.sh`, `tests/system/README.md`, the 8 GB of `lab/release-all.sh` and `lab/image-iso.sh`, and `lab/vm-start.sh --gui`, which has no display in the container. `lab/image-hardening-experiment.sh` names scripts that no longer exist. The header of `.github/workflows/image.yml` suggests `bootc switch` without `--enforce-container-sigpolicy`. | Misleading text only; [build-and-test.md](build-and-test.md) gives the current commands. | Open |
| KI-45 | `lab/host-container.sh` computes the memory it keeps back from 70 % of the PC's memory whatever `LAB_MEMORY` says. With a smaller `LAB_MEMORY`, `lab/vm-start.sh` can give VMs more than the container may use. The desktop base digest is written in three places (`lab/image-build.sh`, `lab/bases.sh`, `image/Containerfile`), and nothing checks that they agree. | A VM can be killed for lack of memory; a base change can miss one place. | Open; `wip/0.1.8` makes `lab/image-build.sh` read `lab/bases.sh` |
| KI-40 | The ISO is not published, and ISOs are not reproducible (the Anaconda runtime comes from Fedora's current updates). | Users cannot install from a published ISO. | Open; [image/README.md](../image/README.md) |

## Open decisions

These wait for the owner. The list of what only the owner can do is in [roadmap.md](roadmap.md#waiting-for-the-owner).

| ID | Question | Background |
|---|---|---|
| KI-15 | Rewrite the public history to remove personal data (E-061)? An old user name is in nine evidence file names, and an e-mail address is in the first commit. | A rewrite changes every commit id and tag that installed systems and records name. GitHub's "Keep my email addresses private" covers new commits. |
| KI-16 | A licence for the repository; Fedora's and Bazzite's names, logos and support links in the image (the updater app says "bazzite:stable" and shows the base date). | Must be settled before TGOS is given to other people or the vendor submission is sent. |
| KI-17 | Send the vendor submission? | [vendor-submission.md](vendor-submission.md) is a draft ([D-018](decisions.md#d-018)). |
| KI-18 | PCs with an incomplete firmware log (review finding HW-1): one missing event in a PCR that the policy never reads loses 12 of the 14 counted checks. Should MB-1 replay only PCRs 4, 7, 8, 9 and 14 and compare `boot_aggregate` with the TPM's PCRs 0 to 9? | Decide with logs from real PCs ([D-026](decisions.md#d-026), roadmap task 7). `tools/check-windows-pc.py` finds such PCs before installing. |
| KI-19 | Should TGOS's own hardening (Yama, SELinux, Landlock, IPE, sysctls) count in the verdict? Today it is reported, not counted, so a measured protected command line without Yama stays `met`. | [D-009](decisions.md#d-009), [D-017](decisions.md#d-017) |
