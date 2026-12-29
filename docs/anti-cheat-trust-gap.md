# The anti-cheat trust gap

**As of 2026-12-15.** For each major anti-cheat, this page says what platform evidence it asks for, what TGOS gives
today and how well that is shown, and what is still missing, with who can close it. It ends with the engineering work
ranked by how many titles it could move.

This page is a summary across other documents. It is not the home of the facts it uses:

- each vendor requirement, with its source and its Linux counterpart: [requirements-matrix.md](requirements-matrix.md).
  Row IDs such as `EAC-3`, `VAN-4` or `TGOS-IMA-1` below point there;
- each title's status, blocker and sources: [game-compatibility-matrix.md](game-compatibility-matrix.md);
- what TGOS has shown, and at which level: [status.md](status.md);
- defects, limits and risks (`KI-..`): [known-issues.md](known-issues.md);
- what comes next: [roadmap.md](roadmap.md). The ranking at the end is input for the roadmap. It does not replace it.

When one of those facts changes, change it in its home, then correct this page.

## Ground rules

Only genuine mechanisms close a gap: real measurements, real keys, real TPMs, and vendors who choose to accept them.
TGOS never patches out, deceives or disables an anti-cheat, never fabricates evidence, never impersonates Windows and
never hides a VM ([CONTRIBUTING.md](../CONTRIBUTING.md) rule 1). Where a gap could only be closed that way, this page says that it
stays open.

## How to read this page

Every statement carries one of these bases.

| Basis | Meaning |
|---|---|
| **Vendor** | The anti-cheat vendor's or the publisher's own page (primary source). |
| **Press** | A secondary report, usually quoting the vendor. |
| **PHYSICAL**, **VIRTUAL**, **UNIT**, **THEORETICAL** | TGOS's own result, at the [verification level](status.md#verification-levels) its evidence shows. |
| **Assumption** | Our inference. Nobody has shown it. |

"To be closed by" names who must act for a gap to close: TGOS engineering; the maintainer, "by hand" (hardware, game accounts, money,
contact with vendors: [roadmap.md](roadmap.md#what-has-to-be-done-by-hand)); the anti-cheat vendor; the publisher; Valve;
Microsoft; or the upstream kernel.

The vendor facts were reviewed for the game matrix between 2026-12-02 and 2026-12-11. On 2026-12-15 we searched the web
again for new public statements by Epic, BattlEye, Riot, EA, Activision and FACEIT. The searches found something new
only for EA ([EA Javelin](#ea-javelin)); what was searched is listed in the
[record](../evidence/sources/ea-javelin-steamos-2026-12-15.md#4-other-searches-on-2026-12-15). A search that finds
nothing does not prove there is nothing. Also on 2026-12-15 the game list was refreshed: eight titles were added, and
for 11 titles the list now records what the publisher said about Secure Boot, a TPM or attestation
([matrix](game-compatibility-matrix.md#where-a-publisher-names-secure-boot-tpm-or-attestation), E-107). On 2026-12-22 it was
refreshed again and extended from 53 to 124 titles (E-300, [record](../evidence/games-refresh-2026-12-22/README.md)); the counts below are
of 2026-12-24, when 14 more titles came in (E-963, [record](../evidence/games-refresh-2026-12-24/README.md)). The other vendor facts were not read again then, except where a date says so.

## Summary

- The game matrix tracks 138 titles. **One is `fully_verified`: Fortnite** (EAC Linux v2). On one PC with TGOS 0.1.7 in
  Protected Gaming Mode, two whole online matches were played and won in EAC sessions, among 8 matches with no violation
  and no kick ([record](../evidence/physical/fortnite-2026-12-13-and-14.md), E-122). 71 more have an open Linux path whose requirements TGOS meets, 23 wait for their publisher, 34 are blocked because
  their anti-cheat has no Linux client, and 9 are unresolved ([matrix](game-compatibility-matrix.md#summary)). Of these 72
  open paths (Fortnite's included), only Fortnite's publishes platform requirements; TGOS's own verifier finds them met on one PC (PHYSICAL). For the
  other 71 no vendor publishes any, and TGOS checks only the preconditions that Proton itself needs (VIRTUAL, software
  rendering).
- The gap is of three kinds. TGOS controls only the first.
  1. **Proof gap, 72 titles.** The vendor and the publisher have opened a Linux path, and TGOS meets what the path asks
     for, at the levels above. Missing: a whole match on TGOS, and evidence that Protected Gaming Mode keeps these
     paths working across titles, PCs and updates. This can be closed inside the project.
  2. **Authorization gap, 23 titles** (7 EAC, 9 BattlEye, 6 ACE, 1 NGS). The anti-cheat has a Linux path, but the publisher has not
     turned it on, turned it off again, or (4 ACE titles) lets only Valve's SteamOS in ([D-150](decisions.md#d-150)). Publishers have named
     cheating from Linux as their reason (Press). TGOS can
     lower that risk and offer evidence. The decision stays with the publisher.
  3. **Platform gap, 34 titles.** The anti-cheat is a Windows kernel driver with Windows-only attestation, and its
     vendor has no Linux client. Several of these vendors also ask for hypervisor-enforced kernel integrity (VBS and
     HVCI). Bare-metal Linux has nothing like it upstream
     ([R3 §5.2](../research/R3-windows-platform-security-and-maa.md#52-hypervisor-enforced-kernel-integrity-on-linux-proposal-status-as-of-2026-12-01)).
     Only the vendor can close this gap, and for HVCI only by accepting a platform without it.
- Epic's Easy Anti-Cheat (EAC) Linux v2 is the only anti-cheat that publishes platform requirements for Linux and
  checks them. TGOS's own verifier finds them met on one physical PC (PHYSICAL, E-064), and Epic's launcher finds
  nothing missing there (PHYSICAL, E-065). Epic's server has never been seen to judge a TGOS PC in a record (KI-33).

## At a glance

The title counts come from `data/games/games.yaml`. Six titles use two anti-cheats (Unturned: BattlEye and VAC;
ARC Raiders and THE FINALS: Denuvo Anti-Cheat and Anybrain; Squad: EAC and VAC; The First Descendant: EAC and NGS;
STALZONE: EAC and its own EXENS), so the counts add up to more than 138.

| Anti-cheat | Titles in the matrix | Linux path today | Platform evidence it asks for | What TGOS gives today | Main gap, and who must act |
|---|---|---|---|---|---|
| [EAC Linux v2](#easy-anti-cheat-linux-v2) (Epic) | 1 fully verified (Fortnite, E-122) | Windows build under Proton, Epic's system service and eBPF programs; beta since 2026-12-02 (Vendor) | TPM 2.0, measured boot, Secure Boot with listed keys only, lockdown `integrity`, kexec off, IOMMU without passthrough, BPF LSM, signed modules; a verdict on Epic's server (Vendor: `EAC-1` to `EAC-8`, `EAC-KEYS`, `EAC-ATT`) | All 14 counted checks `met` on one PC with Intel PTT (PHYSICAL, E-064). Epic's launcher: "0 failing" (PHYSICAL, E-065). Fortnite: 8 online matches in Protected Gaming Mode, two of them whole, no violation and no kick (PHYSICAL, E-122, [record](../evidence/physical/fortnite-2026-12-13-and-14.md)) | TGOS's own verdict at match time not recorded, Epic's verdict never seen in a record (by hand: a match with `tgos status` before and after; Epic). One PC and one TPM type only (by hand: hardware) |
| [EAC under Proton](#easy-anti-cheat-under-proton-the-older-linux-module) (older Linux module) | 48: 38 satisfied, 7 pending (among them Rust and FOR HONOR), 3 unresolved | Per title, when the developer turns on EAC's Linux module (Vendor: `EAC-OPTIN`) | None published | EAC loaded and joined an online room for at most 33 s in Goose Goose Duck (PHYSICAL, E-065) | No whole match (by hand). The 7 pending titles: their publishers |
| [BattlEye](#battleye) | 28: 18 satisfied, 9 pending, 1 unresolved (DayZ) | Proton BattlEye Runtime per title, or a native client; user space only (Vendor: `BE-1`, `BE-4`) | None for Linux. On Windows: no test-signing, no kernel debugger, no modified kernel, no known-vulnerable driver (Vendor: `BE-2`, `BE-3`) | Native BattlEye connected for 14 min 45 s to our own Unturned server (PHYSICAL, E-065). The Proton runtime was never run | 9 titles wait for their publishers. No deny-list of vulnerable signed kernels or modules (TGOS: `TGOS-REV-1`) |
| [Riot Vanguard](#riot-vanguard) | 3 blocked | None. Riot refused Linux in 2024 (Vendor) | Boot-start driver; TPM 2.0 and Secure Boot; HVCI, VBS and IOMMU on demand; a record of drivers loaded after boot for its on-demand mode (Vendor: `VAN-1` to `VAN-4`) | Boot state attested on one PC (PHYSICAL). IMA records module loads; since 0.1.9 K-12 shows them against the release's list, not counted (`WIN-17`). No HVCI | A Linux client (Riot). Module attestation (TGOS). HVCI (no upstream path) |
| [EA Javelin](#ea-javelin) | 23 blocked | None. EA is "exploring SteamOS" (Vendor: an undated job listing, reported on 2026-12-07) | Secure Boot, strict TPM 2.0; HVCI and VBS listed but not enforced; VMs and emulation named as threats (Vendor: `EA-1`) | Secure Boot and TPM (PHYSICAL). The EK chain proves a physical TPM (PHYSICAL, Intel PTT) | A Linux client and its requirements (EA) |
| [Activision RICOCHET](#activision-ricochet) | 4 blocked | None | Kernel driver; TPM 2.0 and Secure Boot checked through Microsoft Azure Attestation (MAA), with an attestation key enrolled by a Windows tool; TPM firmware not on Activision's list; Windows 10 22H2 or later (Vendor: `RIC-1` to `RIC-4`) | TPM quote, event log and EK chain, judged by TGOS's own verifier (PHYSICAL). MAA not used. Activision's listed TPM firmware is only a warning, outside the verdict (UNIT, E-102) | A Linux client and an MAA policy for Linux (Activision). A key-certification path for Linux (Microsoft) |
| [FACEIT](#faceit) | 1 blocked | None, by design (Vendor) | Boot-start driver; TPM 2.0 and Secure Boot with TPM-signed boot measurements; IOMMU and VBS for some players (Vendor: `FCT-1` to `FCT-5`) | The same boot evidence. A Microsoft-signed shim and a current GRUB, which FACEIT needs on dual-boot PCs (`FCT-4`) | A Linux client (FACEIT). Whether FACEIT on the Windows side of a TGOS PC still passes: not tested (by hand) |
| [Others with a Linux path](#the-other-anti-cheats) | ACE 7, VAC 6, NetEase Game Security 4, Denuvo Anti-Cheat 3, Anybrain 2, NGS 3, XIGNCODE3 2, HoYoKProtect 2, nProtect GameGuard 1, IronShield 1, Blizzard's own 1, EXENS 1 | Native client or per-title Proton runtime; ACE only on Valve's SteamOS in the titles seen | None published for Linux. On Windows Delta Force (ACE) and Dark and Darker (IronShield) ask for Secure Boot and TPM 2.0 (Vendor: `DF-1`; [matrix](game-compatibility-matrix.md#where-a-publisher-names-secure-boot-tpm-or-attestation)) | Proton's preconditions hold in Protected Gaming Mode (VIRTUAL, software rendering) | A whole match (by hand); ACE and NGS titles that are closed to TGOS: their publishers |
| [Others without one](#the-other-anti-cheats) | KSS 1, Hyperion 1, Elytra 1 | None | Windows kernel drivers | The same boot evidence | The vendor |

## Easy Anti-Cheat Linux v2

**What it asks for (Vendor).** Epic's eight requirements of 2026-10-14, keys from Epic's list only, no Machine Owner
Key that is not on the list, Epic's system service running while the game runs, and a verdict computed on Epic's server
from remote attestation ([requirements-matrix.md §A](requirements-matrix.md#a-eac-linux-v2-requirements-epic-2026-10-14):
`EAC-1` to `EAC-8`, `EAC-KEYS`, `EAC-MOK`, `EAC-SVC`, `EAC-ATT`, `EAC-PLAT`). Fortnite is the first title, in beta since
2026-12-02. Tournaments, the Steam Deck and the Steam Machine are excluded. After Fortnite, Epic will open v2 to other
developers, with no date given ([Epic's beta post, as read 2026-12-03](../evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md)).
Epic has not published the evidence format its server checks
([research-report.md §4.5](research-report.md#45-precise-blockers), blocker B2).

**What TGOS gives.**

- Protected Gaming Mode is the measured default boot entry. Its command line holds every parameter of Epic's Bazzite
  guide and more. TGOS re-signs nothing: the boot chain is Microsoft, then Fedora, then Universal Blue, and all three
  owners are on Epic's list (`TGOS-KEY-1`). Whether Epic counts an unchanged Bazzite derivative under "Universal Blue"
  is not confirmed (blocker B1).
- All 14 checks that counted in 0.1.7's verdict are `met` on one PC with Intel PTT, locally and by remote attestation
  with the verifier on the same PC (PHYSICAL, E-064, [record](../evidence/physical/first-start-2026-12-10.md)). Virtual
  TPMs give `met_on_virtual_tpm`, never `met` (VIRTUAL).
- Epic's launcher 0.133.0 says "EAC readiness checked: 0 failing" on that PC (PHYSICAL, E-065,
  [record](../evidence/physical/games-2026-12-11.md)). In lab VMs, with one setting changed at a time, it agreed
  with TGOS's check in 17 of 19 cases (VIRTUAL, E-068, [record](../evidence/M7/eac/launcher-check/README.md)).
- Epic's system service installs over the read-only `/usr` as a systemd-sysext and starts in Protected Gaming Mode
  without `CAP_SYS_RAWIO` (VIRTUAL, install only, TGOS 0.1.0, E-031).

**What is missing.**

| Gap | To be closed by | Way to close it |
|---|---|---|
| Fortnite is verified on one PC only (E-122), and TGOS's own verdict at match time was not recorded. Epic's server verdict for a TGOS PC was not seen beyond Epic letting it play (KI-33). | By hand (more PCs, a match with `tgos status` before and after); Epic | Roadmap task 4 |
| What the service needs while a protected game runs is not published. In 8 Fortnite matches in Protected Gaming Mode it logged no error and the game no violation (E-122), so nothing it needed was missing then (threat-model risk R11). | Epic; TGOS | Ask Epic ([vendor-submission.md §7](vendor-submission.md#7-requests-to-epic), question 3) |
| Only Intel PTT on one PC was tested. AMD fTPM, discrete TPMs, AMD-Vi and NVIDIA cards never ran on real hardware (KI-36). | By hand (hardware); TGOS | Roadmap task 4 |
| Updates and the base's own tool can lose the parameters. `rpm-ostree` does not apply a new version's parameters (KI-08); 0.1.8 adds them when the daily update or the updater app loads the update (D-060; seen once in a VM, E-242, with a false error message, KI-165), not after an `rpm-ostree upgrade` typed by hand. `ujust check-anticheat --unset-kargs` in the 0.1.8 base would remove four of them; TGOS 0.1.8's recipe only looks (KI-25). TGOS's own check during the start failed PM-2 at every start of 0.1.7 (KI-01; a TGOS check, not Epic's); 0.1.8 has the fix (PHYSICAL, one start, E-280). | TGOS | Roadmap tasks 2 and 3 |
| Key coverage for a derivative (B1), the server's evidence format and rules (B2). | Epic | The [vendor submission](vendor-submission.md) is a draft. Whether to send it is still to be decided (KI-17); the license it waited for is chosen (Apache-2.0, [D-098](decisions.md#d-098)) |
| Steam Deck and Steam Machine | Valve | Not a TGOS target ([D-006](decisions.md#d-006)) |
| Tournaments | Epic | None |

## Easy Anti-Cheat under Proton (the older Linux module)

**What it asks for (Vendor).** No platform requirements. The developer turns on EAC's Linux module for each title
(`EAC-OPTIN`).

**What TGOS gives.** In Goose Goose Duck, EAC loaded, and the game joined an online room in an EAC session for at most
33 seconds, with no kick (PHYSICAL, E-065). The preconditions of Proton itself (user namespaces, `/dev/ntsync`, Wine's
memory access under Yama `ptrace_scope=1`, Direct3D 9 to 12) hold in Protected Gaming Mode (VIRTUAL, software
rendering; [matrix](game-compatibility-matrix.md#requirement-profiles)).

**What is missing.**

- A whole match (by hand, roadmap task 5).
- **Assumption:** Protected Gaming Mode does not break EAC in the other 37 titles. This was shown for one title only.
  The module can differ by title and version.
- The seven pending titles: the publishers. Rust's and FOR HONOR's named cheating on Linux as their reason (Press,
  [matrix](game-compatibility-matrix.md#pending-publisher-authorization)). HUNGER's developer wrote on 2026-11-25 that it "would like to
  revisit Linux support as additional security and compatibility improvements become available" (Vendor).
  Rust's servers can require a TPM and Secure Boot of Windows players since 2026-03-05 (Vendor).
  The genuine route is that a publisher turns the module on again, or adopts EAC Linux v2 once Epic opens it. TGOS
  meets v2's published checks, but only the publisher can make that choice.

## BattlEye

**What it asks for (Vendor).** On Linux BattlEye runs in user space only, through Valve's Proton BattlEye Runtime or a
native client, and only for titles whose developer asked for it (`BE-1`, `BE-4`). BattlEye publishes no platform
requirements or attestation for Linux, and we found no statement about Linux attestation
([R2 §2.5](../research/R2-ricochet-battleye-others.md#25-has-battleye-said-anything-about-linux-attestation-or-an-eac-v2-like-approach)).
On Windows it refuses test-signing, kernel debugging and modified kernels, and it blocks known-vulnerable drivers
(`BE-2`, `BE-3`). Rainbow Six Siege X also has Ubisoft's ShieldGuard, built around Secure Boot, for top ranked play
(`UBI-1`).

**What TGOS gives.** BattlEye's native client in Unturned connected to a server of our own and stayed connected with no
kick; nobody played (PHYSICAL, E-065, [record](../evidence/physical/games-2026-12-11.md)). The Proton BattlEye Runtime has
never run on TGOS. The Linux counterparts of `BE-2`, kernel lockdown and signed modules only, pass on the real PC
(PHYSICAL, K-1 to K-3). For `BE-3`, since 0.1.9 a release can withdraw one of its own kernel modules (a known flaw), and K-12
names it, with the reason, where a protected start read it (UNIT, E-376, [D-134](decisions.md#d-134)); K-12 is shown, not
counted, one module is withdrawn (`tls.ko` of kernel 7.3.6, CVE-2026-145930), and nothing refuses a module when it loads. Since 0.1.9, programs can no
longer make the kernel load that one and four protocol modules by asking for them ([D-220](decisions.md#d-220)). For boot programs, since E-155 (since 0.1.9) K-1
refuses a PCR 2 or PCR 4 digest on Microsoft's dbx list (UNIT, [D-078](decisions.md#d-078)); `WIN-6`: SBAT covers boot
loaders only.

**What is missing.**

- Nine titles wait for their publishers: Deadside, Destiny 2, DUCKSIDE, Escape from Tarkov, GTA V Enhanced and Legacy (GTA Online), Marathon, Rainbow Six Siege X and The Crew 2
  (Vendor and Valve's ratings, [matrix](game-compatibility-matrix.md#pending-publisher-authorization)). The step that
  enables a title is the publisher's request to BattlEye or Valve. Nothing on the OS side can or may stand in for it.
- DayZ: the sources disagree ([matrix](game-compatibility-matrix.md#not-tested--unresolved)).
- TGOS engineering: run a BattlEye title under Proton on a real PC (Arma 3, Arma Reforger or Dune: Awakening), and
  build the deny-list (rank 4).

## Riot Vanguard

**What it asks for (Vendor).** A Windows kernel driver that starts at boot and keeps a local driver blocklist
(`VAN-1`). VALORANT needs TPM 2.0 and Secure Boot on Windows 11, and since 2026-12-11 also for Ascendant and higher
players on any Windows. Vanguard may also require HVCI, VBS and the IOMMU (`VAN-2`). Restricted accounts must use a
firmware TPM and may have to update their BIOS (`VAN-3`). The optional on-demand mode needs Windows 11 25H2, VBS with
HVCI, the IOMMU, and Windows's Runtime Driver Attestation Report, which measures every driver loaded after boot into
the TPM (`VAN-4`). In 2024 Riot said Linux "does not currently afford us sufficient ability to attest boot state or
kernel modules", and named distribution diversity, VMs and the small number of players as further reasons (Vendor,
[R2 §3](../research/R2-ricochet-battleye-others.md#3-riot-vanguard-valorant-league-of-legends)).

**What TGOS gives.**

- Boot state, attested by a TPM quote with an EK chain to Intel's CA (PHYSICAL, one PC).
- The IOMMU translates every device group, in strict mode (PHYSICAL, Intel VT-d only).
- IMA measures module loads into PCR 10. In 0.1.8 TGOS's verifier ignores those entries (`WIN-17`, `TGOS-IMA-1`). On 0.1.9 K-12 names every module that is not a release's own, and is shown, not counted ([D-133](decisions.md#d-133), E-374; UNIT on VIRTUAL vectors); `init_module()` loads are recorded only with `ima_policy=critical_data`, which the protected entry of 0.1.9 carries (E-375; no such start has run yet).
- The TPM's type (firmware or discrete) and a BIOS older than the pre-boot DMA fix of a chipset its maker listed are shown as
  warnings, outside the verdict (`VAN-3`, UNIT, E-102, E-103). The makers name chipsets, not BIOS versions (KI-72).
- No VBS or HVCI (`WIN-7`, `WIN-8`).

**What is missing.** A Linux client is Riot's decision. Of the technical reason Riot gave, boot state has been shown to
TGOS's own verifier on one PC (PHYSICAL), though no release pins the whole of what boots (KI-29) and Riot has seen no TGOS
evidence. Kernel modules are not attested at all. Runtime module attestation, reference values per release and firmware checks would answer the
second half (rank 4). HVCI has no bare-metal path upstream; the most TGOS can do is describe a profile without it that
Riot could accept or refuse ([research-report.md §4.6](research-report.md#46-proposed-integration-architectures), part
D). **Assumption:** even then, Riot's decision also rests on player numbers and risk, which engineering does not change.

## EA Javelin

**What it asks for (Vendor).** Battlefield 6 requires Secure Boot and has enforced TPM 2.0 strictly since 2026-08-28.
HVCI and VBS are listed but not enforced; EA may apply them to suspicious players, ranked play or tournaments, with
notice. EA names VMs and emulation among the threats it blocks (`EA-1`). EA blocked Apex Legends on Linux and the Steam
Deck in 2024, saying it could not tell a genuine Steam Deck from a cheat claiming to be one (Press quoting EA, `EA-2`).

**New since the matrix review.** An EA job listing read on 2026-12-15 asks the new manager to "Help take EA Javelin
Anticheat to new platforms, including Windows on ARM64 and SteamOS", and says "we are exploring SteamOS and other
platforms" (Vendor, [record](../evidence/sources/ea-javelin-steamos-2026-12-15.md)). It names no requirements, no
titles and no date. A job listing is not a product commitment, so the Javelin titles stay blocked, 23 since 2026-12-24.
EA's staff wrote on 2026-12-21 in Battlefield 6's forum on Steam: "I think it is unlikely we will see any support there any time soon, if ever." ([record](../evidence/games-refresh-2026-12-24/README.md)).

**What TGOS gives.** Secure Boot and TPM 2.0 (PHYSICAL). A physical TPM, shown by its EK chain to Intel's CA (PHYSICAL,
E-015, E-064, [record](../evidence/physical/intel-ptt-ek-chain.md)). VMs are disclosed, and one with a virtual TPM never gives `met` remotely (VIRTUAL;
the local check relies on detecting the VM, KI-42). A real TPM that a VM has to itself is a gap: `met` up to 0.1.10, and in the version after it
still when the VM shows no sign of being one or leaves the signs out of its report (UNIT, KI-395).

**What is missing.** A Linux client, and the requirements it will have: EA. **Assumption:** EA's 2024 reason was that it
could not tell a genuine device from a false claim, and the listing asks for knowledge of Windows's measured boot
attestation. So a Javelin for SteamOS would likely ask for attested platform evidence of some kind. Whether EA would accept distributions other than
SteamOS is unknown. TGOS's part: keep its evidence vendor-neutral (rank 5), and contact EA once EA
publishes requirements.

## Activision RICOCHET

**What it asks for (Vendor).** A Windows kernel driver (`RIC-1`). TPM 2.0 and Secure Boot, without which some or all
online play is closed, and Windows 10 22H2 or Windows 11 (`RIC-2`).
Remote attestation through MAA, with an attestation key enrolled by `enrollaik.exe` and a check of the TCG event log
(`RIC-3`). TPM firmware that is not on Activision's list of versions that need a BIOS update (`RIC-4`).

**What TGOS gives.** A nonce-bound SHA-256 quote, a replayed firmware event log and an EK chain to Intel's CA, judged by
TGOS's own verifier (PHYSICAL). MAA has not been tried (`WIN-19`). The TPM firmware versions on Activision's list are named as a
warning, outside the verdict (`RIC-4`, UNIT, E-102).
TGOS cannot produce MAA's Windows-derived claims, such as code integrity or HVCI flags, and must not fake them
(`TGOS-WINE-1`).

**What is missing.** A Linux client and an MAA policy for Linux: Activision. MAA's TPM protocol accepts TCG and IMA
logs, but the key certification it relies on is documented only for Windows tools (`RIC-3`): Microsoft. TGOS could
show that its evidence parses in MAA, which needs an Azure subscription (by hand, money), and could check TPM firmware
versions (rank 6).

## FACEIT

**What it asks for (Vendor).** A Windows driver that loads at boot, by design for Windows only (`FCT-1`). TPM 2.0 and
Secure Boot since 2025-11-25, with TPM-signed boot measurements (`FCT-2`). IOMMU and VBS in waves, for everyone above
3,000 Elo (`FCT-3`). On dual-boot PCs, attestation fails when the boot chain holds self-signed, revoked or old boot
loaders (`FCT-4`). A Windows version floor (`FCT-5`).

**What TGOS gives.** The same boot evidence as above. It keeps a Microsoft-signed shim and Fedora's GRUB unchanged, the
kind of loaders FACEIT "generally" permits (`TGOS-DUAL-1`). TGOS runs next to Windows 11 on the development PC, but
FACEIT on that Windows has not been tried.

**What is missing.** A Linux client: FACEIT. For dual-boot users, proof that FACEIT on the Windows side of a TGOS PC
still passes its attestation (rank 7, to be run by hand).

## The other anti-cheats

| Anti-cheat | Titles in the matrix | Linux path | What is missing |
|---|---|---|---|
| Valve Anti-Cheat (VAC) | Counter-Strike 2, Dota 2, Left 4 Dead 2, Squad (with EAC), Team Fortress 2, Unturned: satisfied | Native clients; no platform requirements | A whole match |
| nProtect GameGuard | SoulWorker: satisfied (HELLDIVERS 2 moved to EAC on 2026-10-20) | Per-title Proton runtime | A whole match; never run on TGOS |
| XIGNCODE3 | Eternal Return: satisfied. Black Desert: unresolved | Per-title Proton runtime | A whole match; Black Desert's sources disagree |
| NetEase Game Security | Marvel Rivals, NARAKA: BLADEPOINT: satisfied. FragPunk, Once Human: unresolved | Per-title Proton runtime | A whole match |
| Blizzard's own (Warden) | Overwatch: satisfied | Proton; Valve rates it Playable, Blizzard names no Linux path | A whole match; never run on TGOS |
| Denuvo Anti-Cheat | ARC Raiders and THE FINALS (both with Anybrain), eFootball: satisfied | Per-title Proton runtime | A whole match |
| Anti-Cheat Expert (ACE) | Infinity Nikki, Mecha BREAK, NTE: Neverness to Everness, Wuthering Waves: only on Valve's SteamOS, so pending ([D-150](decisions.md#d-150)). Arena Breakout: Infinite, Delta Force: pending. Strinova: unresolved | Proton, but in the four titles it refused other Linux systems (Press). On Windows Delta Force prompts for Secure Boot and TPM 2.0 (Vendor: `DF-1`) | The publishers' decision to let other Linux systems in. TGOS never says it is SteamOS |
| Krafton Security Services | PUBG: BATTLEGROUNDS: blocked | None | A Linux client |
| Nexon Game Security (NGS) | Blue Archive, The First Descendant (with EAC): satisfied. MapleStory: pending | Per-title Proton runtime | MapleStory: Nexon's decision |
| HoYoKProtect (HoYoverse) | Zenless Zone Zero: satisfied. Genshin Impact: unresolved | Proton; HoYoverse names no Linux path | A whole match; never run on TGOS |
| IronShield (IRONMACE) | Dark and Darker: satisfied | Per-title Proton runtime | A whole match; never run on TGOS |
| Elytra (Embark Studios) | WARDOGS: blocked | None published; WARDOGS' developer is "still working on Official Linux Proton compatibility" (Vendor, 2026-09-04) | A Linux part, or word that it needs none |
| Hyperion (Roblox) | Roblox: blocked | None; refuses to run under Wine (Press) | A Linux client |

Two platform changes move the target for every vendor. Microsoft's Windows baseline protection (preview 2026-11-17)
turns eight protections, among them VBS, memory integrity and vulnerable-driver blocking, into one attested yes/no state,
and Battle.net is an early adopter (Vendor: `MS-1`). Windows updates turn on memory integrity on eligible Windows 11 PCs
from October 2026 (Vendor: `WIN-8`). Both widen what a Linux platform is compared with.

## What Linux cannot prove today

The properties behind most of the gaps above, across vendors.

| Property | Asked for by | TGOS today | Can TGOS close it? |
|---|---|---|---|
| Boot state: TPM quote, measured boot, Secure Boot | EAC v2, RICOCHET, FACEIT, Vanguard, Javelin, Delta Force | PHYSICAL on one PC (Intel PTT) | Yes, on more hardware (roadmap task 4) |
| A physical TPM, not a VM | EAC v2 (`EAC-PLAT`), Javelin, Vanguard, MAA | EK chain PHYSICAL for Intel PTT; AMD fTPM and discrete TPMs THEORETICAL | Yes, on more hardware |
| What boots is pinned (kernel and initrd) | Any verifier (**Assumption**) | Up to 0.1.8, releases do not pin it. Since 0.1.9, an exchanged initrd gives `not_met` on protected boots (K-10, UNIT), and after 0.1.10 a boot without TGOS's mark does too ([D-330](decisions.md#d-330), UNIT); the deployment is measured but not counted (K-11) (KI-29, risk R10) | Yes (roadmap task 6) |
| Kernel code loaded after boot | Vanguard's on-demand mode (`VAN-4`); Riot's 2024 reason | IMA measures it; since 0.1.9 K-12 shows it against the release's list, not counted (`WIN-17`) | Yes (`TGOS-IMA-1`) |
| Vulnerable but validly signed kernels and modules refused | BattlEye (`BE-3`), Vanguard, Windows baseline (`MS-1`) | SBAT for boot loaders only (`WIN-6`); since 0.1.9, K-1 refuses boot programs on Microsoft's dbx list by digest (E-155, UNIT), which names no kernel, and K-10 accepts only published releases' kernels on protected boots; a listed kernel can be marked `withdrawn`, and so can one of its modules, which K-12 then names (shown, not counted, E-376, [D-134](decisions.md#d-134)); none is | Partly: built in the verifier (`TGOS-REV-1`); the list must be kept, and the kernel cannot refuse a module by its hash (D-134). Whether a vendor uses it (`tgos verify-result --require-pass K-12`) is the vendor's choice |
| States at run time, not only requests (IOMMU, BPF LSM, enforcement) | EAC v2 (IOMMU, BPF LSM); Vanguard and FACEIT (IOMMU) | Reported by the attester: such a value can add a failure, never prove a pass (KI-30, [D-023](decisions.md#d-023)). Since 0.1.9 TGOS's initrd measures the states into PCR 11 and K-13 shows them, not counted (`TGOS-MB-4`, [D-180](decisions.md#d-180), UNIT); for the version after 0.1.10 they decide K-2 to K-5, IO-1 and IO-2 ([D-219](decisions.md#d-219), E-476, UNIT) | Partly: a release's initrd must be marked as one that measures them; devices that appear later are not covered; the upstream proposals of roadmap task 8 |
| Hypervisor-enforced kernel integrity (VBS, HVCI) | Vanguard's on-demand mode, FACEIT for some players, two modes of Dark and Darker, Rainbow Six Siege's Legend Division (listed), EA (listed), Windows baseline | None (`WIN-7`, `WIN-8`) | No. Only a written profile that vendors may accept |
| A protected game process (handle stripping, protected processes) | The Windows drivers of EAC, BattlEye, RICOCHET and Vanguard (`WIN-13`, `WIN-14`) | Yama `ptrace_scope=1`; root can still attach. For the version after 0.1.10 a guard in the kernel refuses root too, and the measured start says whether it is in ([D-345](decisions.md#d-345), VIRTUAL). It does not stop programs of root in the kernel (BPF) that read memory ([D-346](decisions.md#d-346)) | Partly: the rest of a TGOS policy (`TGOS-BPF-1`). For EAC v2, Epic says its own eBPF programs do this (Vendor, [R1 §3](../research/R1-eac-linux-v2.md#3-how-the-v2-runtime-is-described-and-what-is-inferred)) |
| An attestation key certified by Microsoft | RICOCHET through MAA (`RIC-3`, `WIN-4`) | None | No: Microsoft |
| TPM firmware and BIOS not on a known-bad list | Activision (`RIC-4`), Riot (`VAN-3`) | TPM firmware: a warning for Activision's, AMD's and ST's versions and for ROCA in an Infineon EK certificate, outside the verdict (UNIT, E-102, E-103); since 0.1.9 the verifier refuses an EK or AK with ROCA's fingerprint (UNIT, E-236, D-118). For 0.9 also the two flaws of August 2026 (CVE-2026-6726, -6727): firmware that its maker names is told, and the verifier asks every TPM for a proof that holds without the repair too (UNIT, E-710, [D-365](decisions.md#d-365)). BIOS: a warning when it is older than the pre-boot DMA fix of a listed chipset, outside the verdict (UNIT, E-103; no BIOS versions known, KI-72) | Yes |
| An OS version floor | Activision, Riot, FACEIT (`FCT-5`) | Not in the verdict. Since 0.1.9, a relying party can refuse an older release's kernel and initrd (`tgos verify-result --require-min-release`, UNIT, E-266, [D-131](decisions.md#d-131)); it says which files started the PC, not which system runs | Yes, with reference values (rank 4) |
| A hardware identity for bans (the EK) | Riot, Activision | The EK chain is sent; the consent design is unfinished (`TGOS-PRIV-1`) | Yes, the consent part |

## Vendor engagement

Every genuine route for the authorization and platform gaps runs through a vendor or a publisher. Contact outside the
project is the maintainer's ([roadmap.md](roadmap.md#what-has-to-be-done-by-hand)). Nothing has been sent.

| Who | What TGOS would ask or offer | Ready? |
|---|---|---|
| Epic | Key coverage for a derivative (B1); the evidence format or a conformance test (B2); what the service needs ([vendor-submission.md §7](vendor-submission.md#7-requests-to-epic)) | The draft is written. Whether to send it is still to be decided (KI-17); the repository has a license since 2026-12-15 ([D-098](decisions.md#d-098)) |
| Publishers of the 23 pending titles | Turn on the Linux path; for EAC titles, consider v2 once Epic opens it | Not yet. Outside EAC v2, TGOS has no evidence a publisher could check (rank 5) |
| BattlEye | Whether it would use attested platform evidence | No statement found |
| EA | What Javelin on SteamOS will require, and whether other distributions can qualify | Wait until EA publishes requirements |
| Riot | Runtime module attestation, once it exists | After rank 4 |
| Activision and Microsoft | An MAA policy for Linux; key certification for Linux | After an MAA test (by hand: an Azure subscription) |
| FACEIT | A report on dual-boot PCs with TGOS | After rank 7 |
| Valve | Secure Boot on Steam devices, which Epic named as missing | Not a TGOS target: handhelds are not protected by default ([D-006](decisions.md#d-006)) |

## Ranked engineering work

How the work is ranked. First by who takes the last step: work that can be finished inside the project comes before work
that changes nothing until a vendor acts. Then by how many titles it affects, and by what other work builds on it.

- Ranks 1 to 3 can be finished inside the project. They prove or protect titles that are open today.
- Ranks 4 and 5 move no title until a vendor or publisher acts. They answer reasons that vendors have given, and rank 5
  builds on rank 4.
- Ranks 6 to 9 move no title on Linux. They keep TGOS's claims sound (6), keep Windows play working on a TGOS PC (7), or
  help only if vendors take them up (8, 9).

The effect on titles is our estimate (**Assumption**).

| Rank | Work | Effect on titles | Who takes the last step | Roadmap |
|---|---|---|---|---|
| 1 | A whole match, and a check at every release on a real PC that Protected Gaming Mode keeps the open paths working | Each whole match moves one title to `fully_verified`; 71 titles are eligible. The release check of three titles catches regressions by TGOS early, but it does not cover every title | By hand (accounts, play); TGOS builds the check | Task 5, extended |
| 2 | Keep the EAC Linux v2 conditions true at every start and every update | Fortnite now, and each later EAC v2 title | TGOS | Tasks 2 and 3 |
| 3 | More hardware: AMD fTPM, a discrete TPM, AMD-Vi, NVIDIA | The EAC v2 titles, on PCs without Intel PTT | By hand (hardware) | Task 4 |
| 4 | Pin what boots, and attest kernel code loaded at run time | Answers Riot's stated reason (3 Vanguard titles) and BattlEye's rule on vulnerable drivers (9 pending titles) | Riot; publishers | Task 6 in part |
| 5 | Evidence that any vendor can check, and a versioned TGOS baseline | Javelin 23, RICOCHET 4, FACEIT 1, if their vendors build Linux clients; the 23 pending titles, if their publishers want evidence | Vendors; publishers | Task 8 in part |
| 6 | Firmware and TPM checks | None by itself | TGOS | None |
| 7 | Proof that Windows anti-cheats still pass on a dual-boot TGOS PC | None on Linux. The 34 blocked titles stay playable on the Windows side | By hand (play) | None |
| 8 | A protected game-process policy | None by itself | Vendors | None |
| 9 | A profile for vendors that ask for HVCI | None by itself; aimed at Vanguard's on-demand mode, FACEIT's high tiers, and Rainbow Six Siege's Legend Division and EA if they enforce HVCI | Vendors; upstream | None |

1. **A whole match, and a release check of the open paths.** Fortnite has the matrix's first `fully_verified` row
   (E-122). Every other title needs its own match; the quickest is Goose Goose Duck. Beyond that, each release should be checked on a real PC with a
   graphics card: an EAC title under Proton, a BattlEye title under Proton and Fortnite, each up to the anti-cheat's
   online session. So far two anti-cheats were run once, on 0.1.7: EAC under Proton and BattlEye's native client
   (E-065). The scripts in [lab/games](../lab/games) are a start. Its last step needs no one outside the project.
2. **Keep the EAC Linux v2 conditions true.** Release 0.1.8 has the fix for the check during the start (KI-01), carries
   new protected parameters on the `rpm-ostree` path when the daily update or the updater app loads the update (KI-08,
   D-060; seen once in a VM, E-242), and keeps the base's `ujust check-anticheat --unset-kargs` from removing them
   (KI-25). The first real change of version is done on one PC (roadmap task 3; the development PC on 2026-12-16, 0.1.7
   to 0.1.8, `met` with its TPM's attestation, E-280). Epic plans to open v2 to other developers, so every EAC title that
   adopts v2 depends on this.
3. **More hardware.** `met` holds on one PC with Intel PTT. AMD fTPM, discrete TPMs, AMD-Vi and NVIDIA have never run on
   real hardware (KI-36). Without them, a large share of gaming PCs is unknown for EAC v2 (roadmap task 4).
4. **Pin what boots, and attest kernel code loaded at run time.** Publish reference digests of the kernel and initrd per
   release and check them (roadmap task 6, risk R10; since 0.1.9 K-10 does this on protected boots). Let the verifier judge IMA's module entries (`TGOS-IMA-1`; since 0.1.9 K-12, shown and not counted, [D-133](decisions.md#d-133): on the four recorded TGOS boots every entry matched a module file of the published image, VIRTUAL, [E-373](../research/ima-module-attestation.md), E-374). Keep
   a deny-list of vulnerable signed kernels and modules (`TGOS-REV-1`; since 0.1.9 a release can withdraw a kernel, K-10, or one
   of its modules, K-12, [D-134](decisions.md#d-134); one is withdrawn, [D-220](decisions.md#d-220)). For the version after 0.1.10 K-15 names
   the published repairs that the kernel lacks, and a vendor can refuse a PC by their age ([D-340](decisions.md#d-340), UNIT). An attested kernel version also gives
   the OS version floor that Activision, Riot and FACEIT use. Together this answers the half of Riot's 2024 reason that
   boot-state attestation leaves open, and BattlEye's rule on vulnerable drivers.
5. **Evidence that any vendor can check.** A documented, versioned bundle: the quote, the firmware event log, the IMA
   log, the EK chain and the IDs of the release's reference values, with a fixed criteria set ("TGOS baseline vN")
   ([research-report.md §4.6](research-report.md#46-proposed-integration-architectures), part B). Since 0.1.9,
   every signed result judges TGOS baseline 1 and `tgos verify-result --require-baseline 1` asks for it (UNIT, E-470,
   [D-215](decisions.md#d-215)): 19 checks passed on a basis the TPM binds, no failure the attester reports, and a
   physical TPM; judged offline, the development PC's protected start meets it (E-282, PHYSICAL). No vendor has said it
   accepts it, and the deployment, modules and posture word (K-11, K-12, K-13), and for the version after 0.1.10 the settings word (K-14, [D-335](decisions.md#d-335)), do not count in version 1. A vendor can
   check the evidence without TGOS's code: the repository's `tools/evidence-files.py` (since 0.1.9, not in the image) writes it as tpm2-tools' files and
   `tools/check-evidence-files.py` checks them with tpm2-tools and OpenSSL alone (UNIT, E-473, [D-218](decisions.md#d-218)). The measured
   posture event (`TGOS-MB-4`) is built, and for the version after 0.1.10 its states decide the checks that ask for them
   ([D-219](decisions.md#d-219), UNIT). The upstream proposals of roadmap task 8 would add the devices that appear later
   (KI-30). This is what EA, Activision through MAA, FACEIT or a cautious publisher could verify
   themselves.
6. **Firmware and TPM checks.** Warn about TPM firmware on Activision's list, BIOS versions with the pre-boot DMA flaw
   Riot named, Secure Boot that is shown on but not enforced, and missing 2023 Microsoft certificates (`TGOS-FW-1`,
   `RIC-4`, `VAN-3`). This moves no title by itself. The TPM firmware part is built as a warning (E-102): it does not prevent a
   `met`, because EAC v2 names no firmware version and the verdict says only what EAC v2 publishes
   ([D-047](decisions.md#d-047)). The BIOS part is built the same way (E-103, [D-048](decisions.md#d-048)): the makers name
   chipsets, so TGOS warns only about a BIOS from before 2025. The certificate part is built the same way (E-105,
   [D-080](decisions.md#d-080)): a missing Microsoft UEFI CA 2023 or KEK 2K CA 2023 is a warning, never part of the verdict. So is a
   dbx that lacks revocations of Microsoft's signed updates, or revokes one of Microsoft's UEFI CAs (E-106, [D-081](decisions.md#d-081)).
7. **Dual-boot proof.** On a PC with TGOS next to Windows, show that FACEIT, Vanguard and RICOCHET on the Windows side
   still pass their attestation (`TGOS-DUAL-1`, `FCT-4`). The 34 blocked titles have no Linux path, so for now a TGOS
   user plays them on Windows. TGOS must not cost them that.
8. **A protected game-process policy.** Its first part is built for the version after 0.1.10: a BPF LSM guard that denies other processes,
   root's included, access to any program's memory in Protected Gaming Mode ([D-345](decisions.md#d-345)). Not built: rules for BPF programs that read memory
   (`TGOS-BPF-1`). It could lower the cost of a Linux client for vendors that do not write eBPF. It must never
   block a vendor's own programs, and vendors may prefer their own. Its value depends on vendors using it.
9. **A profile for vendors that ask for HVCI.** Linux has no hypervisor-enforced kernel integrity on bare metal, and the
   upstream work is for guests only
   ([R3 §5.2](../research/R3-windows-platform-security-and-maa.md#52-hypervisor-enforced-kernel-integrity-on-linux-proposal-status-as-of-2026-12-01)).
   TGOS tried simple layers in VMs and waits for upstream ([D-285](decisions.md#d-285), [D-286](decisions.md#d-286)).
   TGOS can write down what it offers instead (lockdown, listed keys only, the deny-list, module attestation, strict
   IOMMU) and what that does not protect against: a kernel exploit can turn these protections off, which VBS would
   survive. Whether that is enough is the vendor's risk decision.

## What this page does not show

- No vendor or publisher has been asked anything. Their answers could change the ranking.
- Epic's server has never been seen to judge a TGOS PC in a record, and no other vendor's verifier has seen TGOS evidence.
- Fortnite's verification rests on the logs of one PC, read after the matches (E-122); an earlier report without a log adds nothing.
- The 138 titles were chosen by the project as notable multiplayer games. They are not a sample weighted by players.
- Everything PHYSICAL is from one PC: Intel PTT, Intel VT-d, an AMD Radeon card; TGOS 0.1.7, then 0.1.8 (E-280) and
  once `dev`'s agent and verifier (E-282).

## Sources

Vendor requirements, title statuses and their sources are in their homes:
[requirements-matrix.md §A](requirements-matrix.md#a-eac-linux-v2-requirements-epic-2026-10-14),
[§B](requirements-matrix.md#b-other-anti-cheat-vendors--documented-requirements-only),
[§C](requirements-matrix.md#c-windows-11-platform-security-mechanisms-relied-on-by-anti-cheat-and-their-linux-equivalents),
[§D](requirements-matrix.md#d-derived-requirements-tgos-adds) and the
[game matrix](game-compatibility-matrix.md#blockers-and-sources). The research behind them:
[R1](../research/R1-eac-linux-v2.md), [R2](../research/R2-ricochet-battleye-others.md),
[R3](../research/R3-windows-platform-security-and-maa.md), [R7](../research/R7-wine-proton-anticheat.md) and the
[research report](research-report.md). Primary pages cited directly on this page:

- Epic, "EAC Linux v2 Brings Fortnite to Linux in Beta", 2026-12-02:
  <https://onlineservices.epicgames.com/news/eac-linux-v2-brings-fortnite-to-linux-in-beta>
  ([notes](../evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md))
- EA, job listing "Sr Manager, Anti-Cheat Engineering", read 2026-12-15:
  <https://jobs.ea.com/en_US/careers/JobDetail/Sr-Manager-Anti-Cheat-Engineering/216759>
  ([notes](../evidence/sources/ea-javelin-steamos-2026-12-15.md))
- Riot, "/dev: Vanguard x LoL", 2024-04-11: <https://www.leagueoflegends.com/en-us/news/dev/dev-vanguard-x-lol/>
- Activision, "TPM 2.0 and Secure Boot for Call of Duty":
  <https://support.activision.com/articles/trusted-platform-module-and-secure-boot>
- FACEIT, "What is FACEIT Anti-cheat and how does it work":
  <https://support.faceit.com/hc/en-us/articles/9394666828188-What-is-FACEIT-Anti-cheat-and-how-does-it-work>
- EA, "Battlefield 6 Secure Boot information": <https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information>
- BattlEye FAQ: <https://battleye.com/support/faq>
- Valve, Proton for Steamworks partners: <https://partner.steamgames.com/doc/steamhardware/proton?l=english>
