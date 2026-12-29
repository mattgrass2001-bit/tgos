# TGOS: technical overview

This page is for developers, researchers and anti-cheat vendors. It says what TGOS tries to show, what has been shown so far and
what has not. The [README](../README.md) introduces TGOS to players. The full state, result by result, is in [status.md](status.md).

## Summary

TGOS is a Linux gaming system, built as a bootc image on top of Bazzite, with a TPM attestation agent, a verifier and a policy.
It tests one claim: **a Linux PC can meet the platform requirements that anti-cheat vendors publish, with the signed boot chain
that Linux distributions already have.** The first target is Epic's Easy Anti-Cheat (EAC) Linux v2, announced on 2026-10-14.
TGOS does not circumvent, deceive or patch an anti-cheat, does not impersonate Windows, and adds no signing key of its own to
the boot chain.

On one physical PC the claim holds for Epic's EAC Linux v2, as judged by TGOS's own verifier. It is not shown for any other
vendor, and several of them ask for things that only Windows has ([what is missing](anti-cheat-trust-gap.md)). No vendor has
reviewed or accepted TGOS. It is a research prototype.

The current version is **0.1.10**, released on 2026-12-23 on Bazzite 45.20261221 with kernel 7.3.9-ogc1.1
([versions](status.md#versions), [release notes](../release/notes-0.1.10.md)).

## What has been shown

Each result has a level: PHYSICAL (real hardware), VIRTUAL (a lab VM with a virtual TPM), UNIT (tests and build checks) or
THEORETICAL ([definitions](status.md#verification-levels)). Numbers such as E-064 are entries in the
[development log](../DEVELOPMENT.md).

| Result | Level | Record |
|---|---|---|
| The published requirements of EAC Linux v2 are met in Protected Gaming Mode: the local check and an attestation signed by the PC's real TPM (Intel PTT) both give `met`. The verifier ran on the same PC | PHYSICAL, one PC: 0.1.7 to 0.1.10 | E-064, E-280, E-492, E-497 ([first start](../evidence/physical/first-start-2026-12-10.md), [0.1.10](../evidence/M5/0.1.10/real-pc/README.md)) |
| Fortnite ran 8 online matches in Protected Gaming Mode, each in its own EAC session, with no violation and no kick; two short Blitz matches were played to their end. TGOS's own verdict at match time was not recorded. The check during both starts had said `not_met`; the saved result of the second start shows that this came from a fault in 0.1.7's own check (KI-01) | PHYSICAL, one PC, 0.1.7 | E-122 ([record](../evidence/physical/fortnite-2026-12-13-and-14.md)) |
| Goose Goose Duck (EAC) joined an online room for seconds; the native client of Unturned (BattlEye) stayed connected to our own server on the same PC for almost 15 minutes, with nobody playing | PHYSICAL, one PC, 0.1.7 | E-065 ([record](../evidence/physical/games-2026-12-11.md)) |
| Attacks on the attestation that need no restart were all refused: another TPM's keys, old or changed evidence, a forged result | PHYSICAL, one PC, 0.1.7 | E-067 ([record](../evidence/physical/security-2026-12-11.md)) |
| The release run: signed updates, refusal of unsigned images, rollback, the way back to Bazzite, an unattended installation and the [security suite](../evidence/M6/tgos-dev-0.1.10/security-report.md) (30 passed, 0 failed, 5 cannot run in a VM). The verdict is `met_on_virtual_tpm`, the best that a virtual TPM can get | VIRTUAL, 0.1.10 | E-509 ([judged results](../evidence/M5/0.1.10/judged-stages.txt)) |
| The daily update of an installed system finds a new version on GitHub, checks its signature, and the version runs after a restart. The test started the update service at once instead of waiting for its timer | VIRTUAL, with GitHub's real registry and the real keys | E-059, E-495, E-499 ([log](../evidence/M5/0.1.10/github-update.txt)) |
| GitHub builds both images again and signs them only if they are bit-identical to the tested ones | UNIT (a build check, nothing booted) | E-496 ([record](../evidence/M4/0.1.10/github-publish.txt)) |

## What has not been shown

- **Other PCs.** Everything PHYSICAL comes from one PC with an Intel processor and a Radeon RX 9070 XT. An AMD processor with
  its fTPM and its IOMMU, a separate TPM chip and an NVIDIA card have not been tried.
- **The failure cases on real hardware that need a restart:** Secure Boot off, a foreign key, General mode, changed kernel
  parameters. They are VIRTUAL so far ([restart tests](status.md#restart-tests-in-the-repository-not-in-the-image)).
- **An installation of 0.1.8, 0.1.9 or 0.1.10 from its ISO on a real PC.** All three were installed from it in VMs only.
- **On a real PC, the way back to an earlier version, and a new version loaded by the daily timer.** The way back ran in VMs only,
  and the PC's changes to 0.1.8, 0.1.9 and 0.1.10 were started by hand (E-148, E-492, E-497).
- **A vendor's own judgment.** Epic decides on its servers. The verifier here is a development verifier and is not fit for a
  public service ([threat model](threat-model.md)).
- **Other games.** 71 of the 138 titles in the [game matrix](game-compatibility-matrix.md) have an open Linux path. No vendor
  publishes platform requirements for these paths, so TGOS checked only what Proton itself needs (VIRTUAL). Two of the 71 were
  started on TGOS, Goose Goose Duck and Unturned, and none was played to the end of a match.
- **Protection of the update signing key.** A push to `dev` runs code from the pushed commit with the key, so whoever has push
  rights or a stolen push token can use it. The way out is built and waits for steps by hand ([D-360](decisions.md#d-360), [guide](update-keys.md)). Both private keys are still on the development PC
  ([KI-13 and KI-14](known-issues.md#security-residual-risks), [threat model](threat-model.md)).

Open faults and residual risks are in [known-issues.md](known-issues.md).

## How it works

- **Boot chain.** Microsoft's UEFI CA, Fedora's shim, Fedora's signed GRUB, and the kernel and modules signed by Universal Blue,
  all byte for byte unchanged ([image](../image/README.md)). Since 0.1.9 TGOS builds its own initramfs, with a dracut module of
  its own ([D-115](decisions.md#d-115)); from 0.9 on a second one brings the pictures of the start ([D-525](decisions.md#d-525)).
- **Protected Gaming Mode**, the default start. Kernel parameters for lockdown, module signatures, kexec, the IOMMU and the BPF
  LSM ship in the image and are measured into the TPM at every start. A second boot entry, General (developer) mode, starts the
  same system without them. The measurements tell the two apart. Some parameters that tuning guides recommend
  (`mitigations=off`, `iommu=pt`) fail the check on purpose ([protected-gaming-mode.md](protected-gaming-mode.md)).
- **Status check.** `sudo tgos status` judges the running start and says what to change. The verdict counts 12 checks for Epic's
  published requirements, the measured kernel command line (K-6), the runtime enforcement of Protected Gaming Mode (PM-2) and,
  since 0.1.9, the kernel and initrd of a published release (K-10, [D-106](decisions.md#d-106)). In the version after 0.1.10 a start
  that does not carry TGOS's mark is not met ([D-330](decisions.md#d-330)).
- **Attestation.** `tgos attest` sends evidence signed by the TPM to a separate verifier in pure Python, `tgos verifier`. It
  checks the TPM's certificate, the quote and the boot log, and signs its result
  ([attestation-protocol.md](attestation-protocol.md)).
- **Dashboard.** A GTK4 and libadwaita program shows the same checks, the games on the PC and the updates
  ([src/tgos/dashboard](../src/tgos/dashboard)). On `dev`, for the version after 0.1.10, it opens in a simple view in everyday words, and a
  switch shows every check with its proof ([D-325](decisions.md#d-325)).
- **Console mode.** An optional full-screen interface for a television and a controller, an ordinary program in the desktop's session
  ([console-mode.md](console-mode.md), [D-450](decisions.md#d-450)). On `dev`, for version 0.9.
- **Updates.** An installed PC follows `ghcr.io/mattgrass2001-bit/tgos:stable` and accepts a new version only with the project's
  signature. The two public keys in the image are for updates only and are not part of the boot chain. There is no fixed
  schedule: a security fix of Bazzite arrives when TGOS publishes a version with it ([updates](install-and-recovery.md#6-updates)).

The whole design: [architecture.md](architecture.md). The requirement behind each check:
[requirements-matrix.md](requirements-matrix.md).

## Method

- **Every result carries its level and links to its record.** Raw data that would identify a PC is left out. A virtual result is
  labeled virtual. An instruction that nobody
  has tried is marked **[UNTESTED]**. A report without a record of the run is listed apart and counts for nothing.
- **A measured failure stays a failure.** What a running system says about itself never turns it into a pass. A result counts as
  authenticated only against a pinned verifier key.
- **A game is not called supported because it launches.** It needs a whole match in a session that the anti-cheat protects.
- **What only a publisher can change is written down, not worked around.**
- **A change is reviewed before it counts.** The rule for a fix is a test that fails on the old code, and a second review, not by
  the author of the change, that tries to break it. The reviewers are the project's own (some records say "tester", "skeptic" or
  "auditor"). There has been no outside audit.
- **AI tools did much of the work.** Much of the code and text was written with them ([NOTICE](../NOTICE)), and they did most of
  the reviews and lab runs. "Automated input" in a record means that software, often such a tool, moved the mouse and typed on a
  VM's screen, and that no human tester took part. "By hand" in a record of a lab VM means such input too. A person installed
  TGOS on the physical PC and played the Fortnite matches there.

## For anti-cheat vendors and publishers

What each anti-cheat asks of a PC, what TGOS gives and what is missing: [anti-cheat-trust-gap.md](anti-cheat-trust-gap.md).
Short briefs are in [outreach/](outreach/README.md), and a longer technical annex for Epic is in
[vendor-submission.md](vendor-submission.md). They are drafts and have not been sent. TGOS asks vendors for information and
decisions, never for an exception. Please report a weakness in private ([SECURITY.md](../SECURITY.md)).

## Where to find what

| You want to | Read |
|---|---|
| Install, update, go back, recover, or return to Bazzite | [install-and-recovery.md](install-and-recovery.md), in short [when-something-goes-wrong.md](when-something-goes-wrong.md) |
| Know what Protected Gaming Mode blocks, and why a check fails | [protected-gaming-mode.md](protected-gaming-mode.md) |
| Know about games and speed | [game-compatibility-matrix.md](game-compatibility-matrix.md), [performance.md](performance.md), [game-performance-measurement.md](game-performance-measurement.md) |
| See which everyday annoyances of Linux gaming are fixed | [linux-annoyances.md](linux-annoyances.md) |
| Understand the design, the risks and the rules the code must keep | [architecture.md](architecture.md), [threat-model.md](threat-model.md), [security-invariants.md](security-invariants.md) |
| See what comes next, and what versions 0.9 and 1.0 need | [roadmap.md](roadmap.md), [release-criteria-0.9.md](release-criteria-0.9.md), [release-criteria-1.0.md](release-criteria-1.0.md) |
| Repeat the lab, build the image or make a release | [build-and-test.md](build-and-test.md), [image/README.md](../image/README.md) |
| Test on real hardware | [physical-validation.md](physical-validation.md) |
| Read the background research, with sources | [research-report.md](research-report.md), [research/](../research), [related work on pinning the deployment](../research/deployment-pinning.md), [systemd's signed TPM reports](../research/systemd-signed-reports.md), [attesting kernel modules](../research/ima-module-attestation.md) |
| Read the project's report, and compare the result with its brief | [final-report.md](final-report.md), [brief-coverage.md](brief-coverage.md) |
| Follow every experiment, decision and failure | [DEVELOPMENT.md](../DEVELOPMENT.md), [decisions.md](decisions.md) |

## Repository map

| Path | Contents |
|---|---|
| [src/tgos/](../src/tgos) | Agent, verifier, policy, TPM and event-log parsers, collectors, dashboard, tools for modes and boot entries, the games check |
| [data/](../data) | Protected kernel parameters, well-known Secure Boot keys, reference digests of shim, GRUB, kernel and initrd, TPM manufacturers' roots, revoked TPM certificates, the update source, the game list |
| [image/](../image), [packaging/](../packaging) | The bootc Containerfile, build and installer configuration; packaging of the dashboard, and TGOS's own look ([packaging/look](../packaging/look/README.md)) |
| [lab/](../lab) | The test lab in one container: QEMU/KVM with OVMF Secure Boot and software TPMs, VM lifecycle, image and ISO builds, release build and test, tests with real games |
| [tools/](../tools) | Tools for a user's PC (`check-windows-pc.py`, `switch-from-bazzite.py`, `write-usb.ps1`, `first-start-report.py` and others), for maintenance (reference values, TPM roots, key lists, the link check, `stall.py` that finds unit tests which depend on a quiet machine), and for other verifiers (`evidence-files.py`, `check-evidence-files.py`: TGOS's evidence as files for tpm2-tools, checked without TGOS's code) |
| [.github/](../.github) | The workflows that build both images again, compare their digests with `release/tested-images.json`, sign them and move `stable` |
| [tests/](../tests) | Unit tests, and the [security suite](../tests/system/securitysuite) with 35 system tests ([report for 0.1.10](../evidence/M6/tgos-dev-0.1.10/security-report.md)) |
| [bench/](../bench) | Compatibility and performance measurements |
| [examples/](../examples) | For makers of games and anti-cheats: a game server and a player whose proof is tied to their connection ([one-pc-one-player.md](one-pc-one-player.md)) |
| [research/](../research), [docs/](.) | Research R1 to R9 with sources; the documents listed above |
| [evidence/](../evidence) | The raw output behind the results |
| [LICENSE](../LICENSE), [NOTICE](../NOTICE) | The Apache License 2.0 ([D-098](decisions.md#d-098)), and the files that keep other terms. Where the image names Fedora and Bazzite is decided in [D-420](decisions.md#d-420); their logos in it are an open question ([KI-16](known-issues.md#open-decisions)) |
