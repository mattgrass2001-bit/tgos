# Related projects: who else builds parts of TGOS, and what to reuse

**As of 2026-12-15.** This page lists the projects that do work like TGOS's, compares them with each TGOS work area, and
says where TGOS should reuse, send its work upstream, or keep building. It is research: nothing here was run, and it
changes no check, decision or roadmap task by itself. The roadmap stays in [roadmap.md](roadmap.md), and decisions stay in
[decisions.md](decisions.md).

It builds on [R1](../research/R1-eac-linux-v2.md), [R8](../research/R8-distro-evaluation.md) and
[R9](../research/R9-attestation-prior-art.md) (2026-12-01 and 02), which already cover Keylime, go-attestation, Intel
Trust Authority, Microsoft Azure Attestation, the IETF RATS documents, Bazzite's first readiness check and the
distributions. This page adds what changed since then and what those reports left out.

Method: web searches and page reads on 2026-12-15. Each claim names its source and the source's date in
[Sources](#sources). Pages that could not be read are listed there too. "Not found" means a short search found nothing; it
does not prove that nothing exists.

## Summary

- **No other project was found that does what TGOS does as a whole:** an image that keeps EAC Linux v2's conditions true across
  starts and updates, a separate protected boot entry next to a general one, and attestation evidence that a vendor
  could check. The closest are Bazzite (TGOS's base, which now sets up EAC v2 itself), CachyOS (its own EAC kernel,
  signed by a CA that is not on Epic's public list) and `linux-game-attestation` (an attestation profile for game
  sessions, one commit old).
- **Bazzite has caught up with TGOS's starting point.** Its `ujust check-anticheat` reports on Epic's eight
  conditions (added 2026-10-16, [R8](../research/R8-distro-evaluation.md); updated for the go-live in 45.20261203), and the
  Bazzite Portal shows it. Since 45.20261205 its `--set-kargs` option sets the kernel parameters, so a stock Bazzite user
  can set them with one command; some handhelds still need lockdown off. TGOS's value is what Bazzite does not do (see
  [Not found elsewhere](#not-found-elsewhere)).
- **Four general-purpose tools that TGOS partly rebuilt are maintained elsewhere and are already on, or available
  for, a TGOS PC:** fwupd (firmware and Secure Boot checks; installed in the base), `systemd-report` (TPM-signed
  reports; systemd 262 is in the base), game anti-cheat lists (AreWeAntiCheatYet, GamingOnLinux) and MangoHud-based
  benchmark tools. TGOS should read their output instead of growing its own copies.
- **The Open Gaming Collective is the route for kernel work.** TGOS must not sign a kernel of its own
  ([TGOS-KEY-1](requirements-matrix.md)), so a kernel change reaches a TGOS PC before mainline only through the
  OGC kernel that Bazzite ships.

## Whole systems

| Project | What it does that is like TGOS | Where it stands (date of source) | What it means for TGOS |
|---|---|---|---|
| **Bazzite** (Universal Blue) | TGOS's base. Signs its kernel with a key that Bazzite says Epic accepted ([R8](../research/R8-distro-evaluation.md)). `ujust check-anticheat` reports on Epic's eight conditions; `--set-kargs` and `--unset-kargs` change the boot entry; the Bazzite Portal shows the check. EAC is not preinstalled; Fortnite installs it on first start. Some handhelds should keep lockdown off. | Check: 45.20261203, PRs #6478, #6481, #6483 (2026-12-03). Options and Portal: 45.20261205 (2026-12-05). | The basic EAC v2 setup is now upstream. TGOS already makes the recipe only look, because `--unset-kargs` would remove TGOS's protected parameters ([KI-25](known-issues.md)). |
| **CachyOS** | A separate EAC kernel and a guide; systemd-boot or Limine with a UKI; an `eac-status` tool. | An EAC kernel came with the November 2026 release (seen only in a search result's title). Its CA was not on Epic's public list on 2026-12-01 ([R8](../research/R8-distro-evaluation.md)). A forum post of 2026-11-05 lists the onboarding problems: Setup Mode in the firmware, key enrolment that can remove Microsoft's keys, a boot loader change, a decoy boot entry. | A different path (own keys, UKI) that TGOS rejected ([D-019](decisions.md#d-019)). Its users' complaints are a checklist for TGOS's install work. |
| **Nobara** | Gaming distribution with its own Secure Boot keys and local MOKs. | As in [R8](../research/R8-distro-evaluation.md). | Nothing to reuse for EAC v2. |
| **SteamOS** (Steam Deck, Steam Machine) | Valve's gaming system. | Epic, 2026-12-02: "Steam Deck and Steam Machine do not currently support the Secure Boot features that Easy Anti-Cheat v2 relies on"; "The ball is in Valve's court." | No overlap today: without Secure Boot, SteamOS has no EAC v2 path. |
| **Fedora** | Upstream of Bazzite. | Jef Spaleta (Fedora's project leader, as R1 and R8 call him), 2026-10-15: "you should be just some kernel commandline settings away". An RPM Fusion maintainer, 2026-10-16: "I have zero interest in providing pre-compiled signed modules to satisfy EACv2 requirement". No Fedora change proposal found. | Nothing to reuse yet. |
| **Playtron GameOS** | Gaming OS, OGC partner. | GameOS 1.0 release notes name no anti-cheat, Secure Boot or TPM work. | No overlap found. |
| **Amutable Foundations** | Signed images; boot measurements in a TPM; a control plane checks each machine against its declared state. | Sign-ups for a private preview opened in late October 2026. For Linux fleets; no gaming. Licence not stated. | Same ideas, different users. Watch it; nothing to reuse now. |
| **Open Gaming Collective (OGC)** | Gaming distributions sharing a kernel and other components. Founding members: Bazzite (Universal Blue), PikaOS, ASUS Linux, ShadowBlip, Fyra Labs; partners: ChimeraOS, Nobara, Playtron. Its rule: code "must be submitted to the original upstream projects". | Formed 2026-01-29. Bazzite's kernel is the OGC kernel. | The channel for TGOS's kernel proposals and gaming fixes. |

## TGOS's work areas, one by one

### 1. EAC v2 setup and the readiness check

- **TGOS:** protected parameters in `kargs.d`, a Protected Gaming Mode entry and a General entry, kept across updates
  ([KI-08](known-issues.md), D-060), and `tgos status`, whose verdict also counts the integrity of the measured command
  line (K-6), runtime enforcement (PM-2) and the detection of a virtual machine ([D-009](decisions.md#d-009)).
- **Others:** Bazzite's `ujust check-anticheat` and Portal page; CachyOS's `eac-status`; fwupd's HSI report (below).
- **Overlap:** the check of Epic's eight conditions. TGOS's additions have no counterpart.
- **Recommendation:** do not extend `tgos status` with checks that Bazzite's recipe already makes. Propose upstream
  that Bazzite's recipe leaves parameters from `/usr/lib/bootc/kargs.d` alone, so that TGOS no longer needs its own
  version of the recipe (KI-25).

### 2. Remote attestation: attester, verifier, evidence format

- **TGOS:** a pure-Python attester and development verifier ([D-004](decisions.md#d-004)); one physical TPM attested
  (Intel PTT, E-064, E-146).
- **Others:**
  - **Keylime** and the other verifiers of [R9](../research/R9-attestation-prior-art.md). D-004 chose not to use
    Keylime; nothing found since changes that.
  - **`systemd-report` with the `tpm2` signing backend** (systemd 262; the 0.1.8 base has systemd 262.2, E-060 and E-071 on `dev`; whether `systemd-report` itself is in the
    image was not checked). It signs a
    report with a TPM: a `TPM2_Quote` over the firmware PCRs except PCR 6 and the S-RTM PCRs except IMA's, the measurement
    event log, and JSON output. Its key is created when none exists and kept in `/var/lib/systemd/report.sign.tpm2/`; an
    optional "voucher" is described as proof that the key is genuine. Its manual page does not say how a verifier checks
    the report or the voucher, and says nothing about EK certificates.
  - **`linux-game-attestation`** (GitHub `5p00kyy/linux-game-attestation`, Apache-2.0, Rust). Aims at "a
    publisher-consumable integrity profile for Linux and Proton game sessions": a draft RATS/EAT profile, a verifier
    built on Keylime, and a lab. It has one commit and one star. Done: software-TPM quotes, nonce checks, a measured
    Fedora VM. Not done: IMA, the result format, any hardware TPM. Its four assurance levels (development, virtual,
    hardware, qualified) and its rule "An implementation must not present development or virtual evidence as
    hardware-rooted" match TGOS's levels and KI-42.
  - **TPM-Attest** (arXiv 2609.20909, 2026-09; its forum post names the code at GitHub `grsanudeep42-cmd/tpm-attest`).
    The post (2026-06-25) says it intercepts
    anti-cheat calls with an `LD_PRELOAD` library against mocked EOS SDK symbols, and its author wrote that the server
    "just checks PCRs are non-zero". Nothing to reuse, and intercepting an anti-cheat's calls is outside
    [CLAUDE.md](../CLAUDE.md) rule 1.
- **Overlap:** `systemd-report` covers part of the attester (quote, log, JSON) but not the EK-based proof that TGOS's
  verifier needs.
- **Recommendation:** keep the attester and verifier; they work on a real TPM. Before writing the "evidence that any
  vendor can check" ([trust gap](anti-cheat-trust-gap.md#ranked-engineering-work), rank 5), do not invent a TGOS-only
  format: base it on the IETF EAR draft (as R9 proposed), and test in a lab VM whether `tgos verify-result` could
  accept a `systemd-report` report. Never try `systemd-report --sign=tpm2` on the development PC: it creates a TPM key,
  and [CLAUDE.md](../CLAUDE.md) rule 5 forbids changes to that TPM. Sharing the profile with `linux-game-attestation`
  would avoid two formats; contacting its author is the owner's call.

### 3. TPM endorsement-key roots

- **TGOS:** `data/tpm-roots/`, built on Microsoft's TrustedTpm package ([D-005](decisions.md#d-005)). Open: 36 AMD fTPM
  intermediates reach no anchor, and an Infineon intermediate expired ([KI-68](known-issues.md)).
- **Others:** Keylime's `tpm_cert_store` (no AMD roots, per R9); **`tpm-trust`** (GitHub `loicsikidi/tpm-trust`,
  BSD-3-Clause, version 0.4.1 in nixpkgs), which "validates TPM authenticity by checking its Endorsement Key certificate
  against manufacturer root certificates". Its repository could not be read for this page.
- **Recommendation:** before more work on KI-68, compare `data/tpm-roots/` with `tpm-trust`'s bundle. If it holds the
  AMD anchor with a traceable source, take it from there with that source.

### 4. Secure Boot certificates, dbx and firmware checks

- **TGOS:** on `dev`,
  [`sbcerts.py`](https://github.com/mattgrass2001-bit/tgos/blob/dev/src/tgos/status/sbcerts.py) checks Microsoft's 2023
  certificates in KEK and db by their exact bytes and compares dbx with Microsoft's list (D-080 and D-081, on `dev`;
  warnings only); warnings for TPM firmware and old BIOS dates ([D-047](decisions.md#d-047), [D-048](decisions.md#d-048)).
- **Others:** **fwupd**, which the base image already contains (`fwupd` and `fwupd-efi` layers in the
  [base's manifest](../evidence/fixes/real-pc/base/prover/logs/desktop-manifest.json)). Its Host Security ID report
  (`fwupdmgr security`) has attributes for most of what TGOS checks or plans to check: `Uefi.SecureBoot`, `Uefi.Pk`,
  `Uefi.Db` (its "valid" result means db holds Microsoft's UEFI 2023 certificate), `Tpm.Version20`, `Tpm.EmptyPcr`, `Tpm.ReconstructionPcr0`, `Kernel.Lockdown`,
  `Kernel.Tainted`, `Iommu`, `PrebootDma`, and firmware checks TGOS does not have: Intel BootGuard
  (`IntelBootguard.*`), SPI write protection (`Spi.*`, `Amd.SpiWriteProtection`), Intel ME (`Mei.*`), AMD's SMM lock
  (`Amd.SmmLocked`, Sinkclose), AMD Platform Secure Boot (`Amd.PlatformSecureBoot`) and AMD's microcode signature flaw
  (`Amd.EntrySign`). fwupd also installs the 2023 certificates and dbx updates, which TGOS leaves to it (D-080, D-081).
- **Overlap:** the 2023 certificate in db. TGOS's checks are more exact there (KEK too, exact bytes, dbx per date).
- **Recommendation:** keep what is built. For the firmware checks still open ([trust gap](anti-cheat-trust-gap.md#ranked-engineering-work),
  rank 6), read fwupd's result (`fwupdmgr security --json`) instead of writing new detectors. Whether fwupd's HSI report
  works on a TGOS PC was not tried (**[UNTESTED]**).

### 5. Which games work with which anti-cheat

- **TGOS:** [`data/games/games.yaml`](../data/games/games.yaml): 45 titles on `main`, 53 on `dev`, with TGOS's own
  recorded matches; on `dev`, 11 of them have a `trust_signals` field (what the title's anti-cheat would need).
- **Others:** AreWeAntiCheatYet (already one of TGOS's sources); GamingOnLinux's anti-cheat list (296 games, last entry
  2026-12-11; columns: compatibility, developer, anti-cheat); ProtonDB; Valve's Steam Deck reports (already read by
  `bench/valve_compat.py`).
- **Overlap:** the works-or-broken status.
- **Recommendation:** do not grow TGOS's list into a general database. Keep pulling status from these sources, and
  keep only what they lack: the trust signals and TGOS's own recorded matches.

### 6. Measuring game performance

- **TGOS:** on `dev`, [`bench/gameperf.py`](https://github.com/mattgrass2001-bit/tgos/blob/dev/bench/gameperf.py)
  (PR 72): MangoHud frame-time capture, boot time, and an A/B comparison with an A/A check first.
- **Others:** MangoHud's own logs and FlightlessSomething uploads; **MangoHudPy** (MIT, 1.3.7, 2026-04-11: timed
  capture, percentiles, "FPS stability score", frame-time jitter, graphs, upload; described as a profiler "for Bazzite /
  SteamOS"); CapFrameX for Linux (announced 2026-01-15, beta delayed); the Phoronix Test Suite.
- **Overlap:** capture and summary numbers. TGOS's statistical A/B comparison was not found elsewhere.
- **Recommendation:** no more tooling. The missing piece is a run on a PC with a real GPU and a real game (KI-79, on `dev`).

### 7. Installing next to Windows

- **TGOS:** the install and first-start work ([install-and-recovery.md](install-and-recovery.md)); a Windows pre-check on
  `dev`; the 0.1.8 ISO is not published yet.
- **Others:** Bazzite's installer and guides; **Libertix** (Ekimia; a Windows program that installs Linux Mint or
  Zorin next to Windows without a USB stick, checks BitLocker first, "early stage", article of 2026-11-02);
  **`tuna-os/media-writer`** ("Escape Hatch"): its issue #112 is titled "validate Epic EAC v2 readiness (ujust
  check-anticheat) on an Escape Hatch-installed Bazzite", so it seems to install Bazzite from Windows. Its page could not
  be read for this page.
- **Recommendation:** before building more on the Windows side, read both projects. Adding TGOS as a target there may
  cost less than a TGOS-only tool.

### 8. Pinning the kernel and initrd (roadmap task 6)

- **TGOS:** risk R10; task 6 plans published digests of kernel and initrd that the verifier compares.
- **Others:** **bootc sealed images**: a signed UKI that holds kernel, initrd and command line, with a composefs root
  checked by fs-verity. Fedora Atomic Desktop test images exist (2026), "not signed with the official keys from Fedora",
  "Don't use those images in production". Red Hat described sealed images for RHEL image mode on 2026-12-03.
- **Overlap:** the same goal. A sealed image signed by TGOS would put a TGOS key in the boot chain, which
  [D-019](decisions.md#d-019) rules out.
- **Recommendation:** keep task 6 as planned. Ask Universal Blue whether they plan sealed images signed with their
  listed key: that would pin the initrd for every Bazzite-based system, TGOS included.

### 9. Kernel changes (roadmap task 8)

- **TGOS:** on `dev`, three IOMMU patches ([`docs/upstream/`](https://github.com/mattgrass2001-bit/tgos/tree/dev/docs/upstream)):
  a crash fix, a lockdown gate for changing IOMMU domain types, and a measured IOMMU event. Sending them is the owner's
  call.
- **Others:** no upstream patch for a lockdown gate on IOMMU domain types was found in a short search of the kernel
  list. The nearest is "iommu/amd: Block identity domain when SNP enabled" (2026-03).
- **Recommendation:** these do not duplicate known work. Offer them to the OGC kernel as well as upstream: in the OGC
  kernel they would reach Bazzite and TGOS under Universal Blue's listed key, without a TGOS key.

### 10. Everyday fixes in the image

- **TGOS:** image defaults from [linux-annoyances.md](linux-annoyances.md) (larger shader caches, Wi-Fi power saving off,
  the Plasma keyboard pop-up off, the hostname setting, the core-dump size), and the AMD GPU runtime power rule
  ([D-055](decisions.md#d-055)).
- **Others:** Bazzite ships many such defaults itself; the OGC coordinates them across gaming distributions.
- **Recommendation:** offer each default upstream to Bazzite. Each one it takes is one file less that TGOS has to check
  at every new base, and every Bazzite user gets it.

## Not found elsewhere

A short search found no other project that does these. `linux-game-attestation` plans the third one (a hardware-TPM
demonstration is listed as planned).

- a protected boot entry next to a general one, with the protected parameters kept true across updates and rollbacks;
- a verdict that also counts the measured command line's integrity, runtime enforcement and VM detection, and never
  says `met` on a virtual TPM;
- attestation by a real TPM with an EK chain check, aimed at anti-cheat vendors;
- records of real-PC results (PHYSICAL) for anti-cheat titles, such as Fortnite (E-122);
- the vendor-by-vendor trust-gap analysis ([anti-cheat-trust-gap.md](anti-cheat-trust-gap.md)).

## Sources

Searched and read on 2026-12-15. Some pages came from the fetch service's stored copies: the Bazzite 45.20261203
changelog (copy of 2026-12-04), MangoHudPy (2026-10-01), the TPM-Attest abstract (2026-10-07) and the Libertix article
(2026-12-14).

- Bazzite 45.20261203 changelog: <https://github.com/ublue-os/bazzite/releases/tag/45.20261203>; report of 2026-12-04:
  <https://www.linuxcompatible.org/story/bazzite-linux-4520261203-stable-release-ships-kernel-736-and-anticheat-readiness-tool/>
- Bazzite 45.20261205 (`--set-kargs`, `--unset-kargs`, Portal), report of 2026-12-05:
  <https://www.linuxcompatible.org/story/bazzite-linux-4520261205-release-handheld-brightness-fixes-and-easy-anticheat-support>
- Epic on SteamOS, 2026-12-02: <https://pcgamer.com/software/linux/epic-gets-fortnites-anti-cheat-working-on-linux-but-gets-passive-aggressive-with-valve-over-steamos/>
- CachyOS onboarding thread, 2026-11-05: <https://discuss.cachyos.org/t/eac-linux-v2-is-technically-impressive-but-the-onboarding-excludes-the-average-fortnite-player/38735>
- Fedora discussion, 2026-10-15 and 16: <https://discussion.fedoraproject.org/t/to-what-extent-is-fedora-workstation-good-to-go-for-easy-anti-cheat-v2/204992>
- Playtron GameOS 1.0 notes (undated): <https://www.playtron.one/release-note/gameos-1-0>
- Amutable Foundations, 2026-10-27: <https://www.helpnetsecurity.com/2026/10/27/amutable-foundations-linux-system/>
- Open Gaming Collective, 2026-01-29: <https://itsfoss.com/news/open-gaming-collective-launch/>
- `systemd-report-sign-tpm2` (systemd 262): <https://www.freedesktop.org/software/systemd/man/262/systemd-report-sign-tpm2.html>
- `linux-game-attestation`: <https://github.com/5p00kyy/linux-game-attestation>
- TPM-Attest: <https://arxiv.org/abs/2609.20909>; forum post of 2026-06-25: <https://www.gamingonlinux.com/forum/topic/6661/>
- `tpm-trust` in nixpkgs: <https://mynixos.com/nixpkgs/package/tpm-trust>
- fwupd Host Security ID attributes: <https://fwupd.github.io/libfwupdplugin/hsi.html>
- GamingOnLinux anti-cheat list: <https://www.gamingonlinux.com/anticheat>
- MangoHudPy: <https://pypi.org/project/mangohudpy/>; CapFrameX for Linux, 2026-01-15:
  <https://www.hardwareluxx.de/index.php/news/software/anwendungsprogramme/67983-capframex-beliebtes-benchmarktool-soll-linux-version-erhalten.html>
- Bazzite's key and its first check: [R1](../research/R1-eac-linux-v2.md), [R8](../research/R8-distro-evaluation.md)
- Libertix, 2026-11-02: <https://itsfoss.com/libertix/>
- Sealed Fedora Atomic images (2026): <https://planet.kde.org/siosms-blog-2026-04-27-sealed-fedora-atomic-desktop-bootable-container-images/>;
  Red Hat, 2026-12-03: <https://developers.redhat.com/articles/2026/12/03/deploying-a-sealed-image-mode-system-on-aws-with-secure-boot>
- Kernel list, 2026-03: <https://lkml.iu.edu/2603.1/03017.html>

Could not be read (the fetch service's limits, not the sites'): `tuna-os/media-writer` issue #112
(<https://github.com/tuna-os/media-writer/issues/112>), the `tpm-trust` repository, and the Red Hat article of 2026-12-03
(only its title was seen in search results). Claims about them rest on titles and package descriptions only.
