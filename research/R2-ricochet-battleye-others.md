# R2 - RICOCHET, BattlEye and other kernel-level anti-cheats: platform requirements, Linux posture, and what a Linux platform would have to prove

*TGOS research workstream R2. Compiled 2026-12-01. Every URL below was accessed on 2026-12-01 unless stated otherwise.*

**Scope.** Call of Duty RICOCHET Anti-Cheat and BattlEye in depth. Riot Vanguard, FACEIT, EA Javelin and a few others only for their platform requirements (TPM, Secure Boot, VBS/HVCI, IOMMU, attestation) and their Linux stance. Anchor document: Epic's 2026-10-14 announcement of EAC Linux v2 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).

**Categories used throughout** (from the project brief):
- `technical_incompatibility`: cannot work on Linux/Wine as built today because of a technical difference.
- `platform_security_deficiency`: Linux, or a distro's default configuration, lacks a security property the anti-cheat relies on. OS engineering or configuration can fix it.
- `publisher_authorization`: the game publisher or anti-cheat vendor has to opt in, certify, recognise keys, or otherwise authorise.

**Method and limits.**
- Vendor pages were fetched directly. Valve's public Steam Deck compatibility endpoint was queried. Linux kernel facts were checked against mainline source (v7.4-rc5 on the day of access).
- Secondary sources are labelled "(secondary)". They include GamingOnLinux, PC Gamer, Windows Latest, Help Net Security, GameRiv, Windows Central and a reverse-engineering blog.
- The web searches ended early, so two planned sweeps were not done:
  - BattlEye's own social-media posts after 2026-10-14.
  - The current status of hypervisor-enforced kernel-integrity work for Linux, such as "Heki".
- Items marked **(background, unverified)** come from general knowledge and must be checked before anyone relies on them.

---

## Summary

1. **RICOCHET is Windows-only and is moving deeper into Windows-specific attestation.**
   - **Components:** a kernel driver that runs only during game sessions, server-side machine-learning detection and in-game mitigations ([Activision](https://support.activision.com/articles/ricochet-overview)).
   - **Gate:** since the Black Ops 7 cycle, a TPM 2.0 + Secure Boot gate verified by **remote attestation through Microsoft Azure Attestation (MAA)** ([CoD blog, Sept 2025](https://www.callofduty.com/blog/2025/09/call-of-duty-black-ops-7-beta-ricochet-anti-cheat-update); [Season 04, June 2026](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04)).
   - **Enforcement as of December 2026:**
     - Modern Warfare 4 and Warzone block all online modes without TPM 2.0 and Secure Boot.
     - Black Ops 7 restricts non-compliant players to limited playlists and separate pools.
     - Only Windows 10 22H2+ and Windows 11 are supported ([Activision support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)).
   - **Linux:** We found no Activision statement about Linux. The attestation client uses Windows-only APIs and Microsoft's AIK enrollment (`enrollaik.exe`).
   - **Possible opening:** MAA itself documents Linux TPM evidence (TCG and IMA logs) ([Microsoft Learn](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts)). A Linux path is therefore technically conceivable, but it is entirely Activision's decision (`publisher_authorization`) plus vendor engineering.
2. **BattlEye's Linux model is per-title opt-in, and the bottleneck is publishers.**
   - On Windows it uses the kernel driver BEDaisy. On Linux, BattlEye installs nothing system-wide ([BattlEye FAQ](https://battleye.com/support/faq)) and runs via Valve's Proton BattlEye Runtime.
   - Each title needs a manual configuration step requested by the developer ([Valve Steamworks](https://partner.steamgames.com/doc/steamdeck/proton)).
   - On 2026-12-01, Valve's own compatibility data showed Rainbow Six Siege, Destiny 2, Marathon and GTA V Enhanced as **Unsupported** with the token `UnsupportedAntiCheatConfiguration` (Valve endpoint, see Sources).
   - We found **no public BattlEye statement** about Linux attestation or an EAC-v2-like mode.
3. **The industry has converged on a common platform baseline, enforced in tiers by risk.**
   - TPM 2.0 + Secure Boot is near-universal: RICOCHET, Vanguard, FACEIT, EA, Ubisoft (R6), Delta Force.
   - Remote or hardware attestation is spreading: RICOCHET/MAA, FACEIT, Vanguard's driver attestation, and Microsoft's new attestation token.
   - IOMMU is required by Vanguard, FACEIT and EAC v2.
   - VBS/HVCI is rising: Vanguard Pre-Check, FACEIT for some players, EA listed but not yet enforced, and Windows auto-enabling memory integrity from October 2026.
   - Enforcement starts with ranked, high-Elo or suspicious accounts and then widens. Examples: VALORANT Ascendant+ from 2026-12-11 ([patch notes 13.11](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-13-11/)), FACEIT >3,000 Elo, R6 "Top of the Ladder", CoD separate pools.
4. **Riot's Vanguard On-Demand (2026-06-24) is the closest Windows analogue to EAC v2's "only while playing" model.**
   - It is allowed only when Windows 11 25H2's **Runtime Driver Attestation Report** is available. That report measures every driver loaded after boot into the TPM.
   - It also needs Secure Boot, TPM 2.0, VBS, HVCI and IOMMU ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)).
   - The Linux analogue is IMA measurement of module, firmware and kexec loads plus lockdown and enforced module signing.
5. **What Linux would have to prove, beyond EAC v2's eight items:**
   - HVCI-class kernel code integrity.
   - Revocation of signed-but-vulnerable drivers/modules.
   - Kernel debugger off.
   - An OS version floor.
   - A bare-metal TPM with a manufacturer EK certificate (virtual TPMs cannot get Microsoft AIK certificates).
   - Sound firmware: AMD fTPM 3.x attestation bug, and pre-boot DMA CVE-2025-14303/14304/11901 ([NVD](https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-14303)).
   - fTPM rather than dTPM for high-risk accounts.
   - TPM-EK-based hardware identity for bans.
6. **Microsoft is making the Windows side a single attestable signal.** "Windows baseline protection" entered preview on 2026-11-17, with GA planned for 2027 ([Microsoft Tech Community](https://techcommunity.microsoft.com/blog/windows-itpro-blog/a-verifiable-security-state-with-windows-baseline-protection/4572654)).
   - It turns eight protections into one yes/no answer plus a hardware-backed attestation token: TPM, Secure Boot, VBS, memory integrity, signed drivers only, Windows-certified drivers, kernel-debugger protection and vulnerable-driver protection.
   - Battle.net is an early partner.
   - No Linux equivalent exists yet. TGOS could define one.
7. **Dual-boot coexistence is a near-term requirement for TGOS.** RICOCHET, Vanguard, FACEIT and Javelin titles will stay Windows-only for the foreseeable future. FACEIT's TPM attestation fails if the PC's boot chain includes **self-signed or DBX-revoked boot loaders**, while standard Ubuntu and Fedora loaders are "generally permitted" ([FACEIT](https://support.faceit.com/hc/en-us/articles/20669555338268-TPM-attestation-failed)).

---

## Findings

### 1. Call of Duty - RICOCHET Anti-Cheat (Activision)

#### 1.1 Architecture

- **Multi-layer system.** Activision describes RICOCHET as:
  - server-side analytics and detections;
  - investigations, legal action and account-security measures;
  - a PC kernel-level driver developed in-house, deployed globally and mandatory for PC play.
  
  The driver monitors and reports applications that interact with the protected game. It loads with the game and shuts down on exit. Activision says the driver has no extra system requirements of its own ([Activision support: RICOCHET overview](https://support.activision.com/articles/ricochet-overview); [callofduty.com/ricochet](https://www.callofduty.com/ricochet)).
- **TPM/Secure Boot complement the driver; they do not replace it.** Activision says TPM 2.0/Secure Boot establish boot-time trust. The driver remains the runtime monitor and enforcer, and it still runs only while CoD runs ([CoD blog, BO6 Season 05, Aug 2025](https://www.callofduty.com/blog/2025/08/call-of-duty-black-ops-6-ricochet-anti-cheat-season-05)).
- **Server-side measures.** These are platform-agnostic and would apply equally to any Linux client:
  - machine-learning aimbot and behavioural models ([CoD blog, Sept 2025](https://www.callofduty.com/blog/2025/09/call-of-duty-black-ops-7-beta-ricochet-anti-cheat-update); [CoD blog, Nov 2025](https://www.callofduty.com/blog/2025/11/call-of-duty-black-ops-7-ricochet-anticheat-day-one));
  - in-game "mitigations" on verified cheaters, such as Disarm, Cloaking and Hallucinations (decoy players only flagged cheaters can see; Quicksand was decommissioned) ([CoD blog, June 2023](https://www.callofduty.com/blog/2023/06/call-of-duty-ricochet-anti-cheat-season-04-update));
  - with Modern Warfare 4 (launched 2026-10-23): **DMA-cheat detections**, **Server Culling** (the server withholds information a client should not see, which defeats wallhacks), and "stronger hardware banning technology" that builds on TPM 2.0/Secure Boot ([callofduty.com/ricochet](https://www.callofduty.com/ricochet)). Secondary coverage of a DMA ban wave around DMZ early access: [GameRiv](https://gameriv.com/call-of-dutys-new-ricochet-anti-cheat-update-targets-dma-cheats/) (secondary).

#### 1.2 PC platform requirements - timeline

| Date | Title(s) | Requirement / enforcement | Source |
|---|---|---|---|
| Aug 2025 (BO6 Season 05) | Black Ops 6, Warzone | Phased, non-enforced rollout of TPM 2.0 + Secure Boot checks, with in-game notifications. Announced as required for BO7. | [CoD blog](https://www.callofduty.com/blog/2025/08/call-of-duty-black-ops-6-ricochet-anti-cheat-season-05) |
| 2025-10-02 / 10-05 (BO7 beta) | Black Ops 7 beta | TPM 2.0 + Secure Boot **required** to play. | [CoD blog, 2025-09-29](https://www.callofduty.com/blog/2025/09/call-of-duty-black-ops-7-beta-ricochet-anti-cheat-update) |
| 2025-11-14 (BO7 launch) | Black Ops 7 | Adds "Remote Attestation" validating TPM 2.0/Secure Boot settings "with Microsoft Azure servers in the cloud". Described as harder to spoof than local checks. | [CoD blog, 2025-09-29](https://www.callofduty.com/blog/2025/09/call-of-duty-black-ops-7-beta-ricochet-anti-cheat-update); [CoD blog, Nov 2025](https://www.callofduty.com/blog/2025/11/call-of-duty-black-ops-7-ricochet-anticheat-day-one) |
| 2025-12-04 (Season 01) | Warzone | TPM 2.0 + Secure Boot become required for Warzone. Secure Attestation Wizard announced. | [CoD blog](https://callofduty.com/blog/2025/12/call-of-duty-ricochet-anti-cheat-update-season-01) |
| Season 02 (early 2026; exact date not checked) | BO7 Ranked Play | "Expanded protections" using Microsoft's cloud attestation. | [CoD blog, Season 04](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04) |
| June 2026 (Season 04) | BO7, Warzone | PCs failing **Microsoft Azure Attestation (MAA)** go to a separate matchmaking pool: BO7 limited to Nuketown 24/7, Warzone to BR Casual. No matchmaking with compliant players or console players. A failing party member fails the whole party. | [CoD blog, 2026-06](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04) |
| 2026-09-30 (MW4 PC specs) | Modern Warfare 4 | TPM 2.0 and Secure Boot required. "Other security measures may be enforced." OS: Windows 10 64-bit (minimum) / Windows 11 (recommended). | [CoD blog](https://www.callofduty.com/blog/2026/09/call-of-duty-modern-warfare-4-pc-trailer-tech-specs-features) |
| Current (support article; Wizard v1.3.0 dated 2026-10-21) | MW4 + Warzone: no online modes at all without TPM 2.0 + SB. BO7: non-compliant players restricted from some modes (incl. Ranked) and pooled separately. | Windows 10 22H2+ or Windows 11. TPM 2.0 (Intel 8th gen+ PTT / Ryzen 2000+ fTPM / dTPM). UEFI boot mode (not CSM). GPT disk. Secure Boot on. | [Activision support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot) |

**No VBS/HVCI or IOMMU requirement for any CoD title appears in Activision's published material.** The June 2026 compliance list names only TPM 2.0 and Secure Boot ([Season 04](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04)). MW4's spec sheet, however, reserves the right to enforce "other security measures" ([MW4 PC blog](https://www.callofduty.com/blog/2026/09/call-of-duty-modern-warfare-4-pc-trailer-tech-specs-features)).

*Inference:* the attestation verdict is computed by an MAA policy Activision controls. That policy could also evaluate claims MAA documents, such as `iommuEnabled`, `vbsEnabled` and `bootDebuggingDisabled` ([MAA claim sets](https://learn.microsoft.com/en-us/azure/attestation/claim-sets)), without any player-visible announcement. I have no evidence that it does.

#### 1.3 How RICOCHET's attestation works (and why it is Windows-bound)

- **What players see.** First launch triggers a UAC prompt for `CODBrokerInstaller.exe` or `enrollaik.exe` "to validate your TPM 2.0 settings". Declining blocks play. Failures appear as "TCG Event Log failure" (fix: apply Windows updates) or "Failed Attestation Status" ([Activision support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)).
- **What Activision says the check is.** Windows runs a security check at startup, and the result is passed to Activision when the client connects. The check uses only "Windows diagnostic data" ([CoD blog, Aug 2025](https://www.callofduty.com/blog/2025/08/call-of-duty-black-ops-6-ricochet-anti-cheat-season-05)).
- **Microsoft's documented pipeline** matches those player-visible artefacts:
  - An **AIK (attestation identity key)** is created in the TPM and certified by Microsoft's AIK service. Per Microsoft, that service is "Azure Certificate Services", which validates the TPM's **endorsement-key (EK) certificate**.
  - Microsoft's published samples do this with Windows tooling (`EnrollAik.ps1` wraps the Windows Cert Request utility).
  - Microsoft notes a **virtual TPM cannot obtain an AIK certificate** because it lacks a trusted EK certificate ([microsoft/Attestation-Client-Samples README](https://github.com/microsoft/Attestation-Client-Samples)).
  - In MAA's documented TPM protocol, the client sends the SRTM/DRTM boot logs, the AIK certificate and TPM "claims" (quotes). These are gathered with Windows APIs such as `Tbsi_Get_TCG_Log_Ex`, `NCryptGetProperty` and `NCryptCreateClaim` ([MAA TPM/VBS protocol](https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol)).
- **Firmware fragility.** Activision documents that AMD fTPM firmware "3.x.0.x" fails attestation (BIOS update needed), certain Intel PTT versions (302.12.x / 303.12.x) may need updates, and Lenovo machines need vendor BIOS ([Activision support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)). These are firmware defects and would affect any OS's attestation on the same hardware.
- **MAA is not Windows-only as a service.** Its TPM attestation page documents Linux evidence:
  - TCG event-log parsing for Secure Boot state and PK/KEK/db/dbx;
  - **IMA** measurements, including kernel version and `.builtin_trusted_keys`, with non-file measurements needing kernel ≥ 5.15;
  - a v2 request format that accepts "TCG" and "IMA" logs
  
  ([MAA TPM concepts](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts); [MAA protocol](https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol)).
  
  **Unknown:** how a Linux client would obtain an AIK certificate that MAA's `aikValidated` claim accepts. The published path is the Windows AIK enrollment.

#### 1.4 Stance on Linux, Proton and Steam Deck

- **We found no Activision statement** about Linux, Proton or Steam Deck in 2025-2026 primary sources. Activision's requirement documents list only Windows 10 22H2+ / Windows 11 ([Activision support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot); [MW4 PC specs](https://www.callofduty.com/blog/2026/09/call-of-duty-modern-warfare-4-pc-trailer-tech-specs-features)).
- **Valve's compatibility data** (2026-12-01):
  - The **Call of Duty HQ** app (1938090) is *Unsupported* on Steam Deck, SteamOS and Steam Machine with token `UnsupportedAntiCheat_Other`.
  - The BO7 (3606480) and MW4 (4435490) store entries return no rating ("Unknown").
  
  Source: Valve endpoint, see Sources.
- **Valve's general guidance** says kernel-space anti-cheat is "not currently supported and not recommended" under Proton ([Valve Steamworks](https://partner.steamgames.com/doc/steamdeck/proton)).
- **Community tracker:** GamingOnLinux lists every RICOCHET title, including MW4 (entry updated 2026-10-21), as "Broken" ([GOL](https://www.gamingonlinux.com/anticheat/vendor/ricochet-anti-cheat/), secondary).

#### 1.5 RICOCHET: technical need vs publisher authorisation

- **Technical needs (Windows today):**
  - a Windows kernel driver monitoring processes that touch the game (`technical_incompatibility`: cannot load in Linux or Wine);
  - a TPM 2.0 with valid EK certificate chain and working firmware (`platform_security_deficiency` only in the firmware sense; OS-agnostic);
  - Secure Boot on;
  - a Windows-generated TCG log and AIK quotes evaluated by MAA (`technical_incompatibility` for the client side).
- **Publisher authorisation:** whether to ship a Linux client at all, and whether an MAA policy (or another verifier) would accept a Linux measured-boot/IMA profile and which kernels/keys it would trust. Activision has not opened this door.

### 2. BattlEye (BattlEye Innovations)

#### 2.1 Architecture on Windows

- BattlEye describes itself as a "fully proactive kernel-based protection system". Scanning is dynamic and controlled by the backend "on the fly", plus server-side administration and global bans ([battleye.com](https://www.battleye.com/)).
- **BEDaisy.sys** is the kernel driver; **BEService** is the Windows service; the in-game client and launcher are user-mode. A 2026 static/dynamic analysis reports (secondary, not vendor-confirmed):
  - BEService loads BEDaisy on demand when a protected game launches, and it unloads on exit;
  - it registers as a filesystem minifilter;
  - it is heavily virtualised/obfuscated;
  - it refuses to initialise when a kernel debugger is attached
  
  ([s4dbrd.github.io](https://s4dbrd.github.io/posts/reversing-bedaisy), secondary).
- **Integrity conditions in BattlEye's own FAQ** ([BattlEye FAQ](https://battleye.com/support/faq)):
  - refuses **Windows test-signing mode** and **kernel debugging**;
  - flags "Windows kernel modification detected" (cracked or patched kernels);
  - blocks software using **known-vulnerable kernel drivers**;
  - needs SHA-2 driver-signature support;
  - is incompatible with Windows 11 **Kernel-mode Hardware-enforced Stack Protection**: BattlEye says it fixed the driver, but Windows still blocks it pending a Microsoft update;
  - is active only while a BE-protected game runs.

#### 2.2 Linux / Proton support model

- **Announcement (Sept 2021).** BattlEye said it had long offered native Linux/Mac support and would support Steam Deck (Proton) on an **opt-in basis per game developer** (BattlEye post quoted by [GamingOnLinux, 2021-09-24](https://www.gamingonlinux.com/2021/09/battleye-confirms-linux-support-for-steam-deck-will-be-opt-in-like-easy-anti-cheat/), secondary).
- **Simplification (Nov 2021).** Valve said developers only need to contact BattlEye to enable Proton support, with no other work. Steam installs a separate "**Proton BattlEye Runtime**" tool ([GamingOnLinux, 2021-11-06](https://www.gamingonlinux.com/2021/11/supporting-linux-proton-and-the-steam-deck-with-battleye-is-just-an-email-away/), secondary).
- **Current Valve developer documentation:** "Proton supports BattlEye… Each title requires a manual configuration step" via the Valve or BattlEye contact ([Valve Steamworks](https://partner.steamgames.com/doc/steamdeck/proton)).
- **No kernel component on Linux.** BattlEye's FAQ states BE installs into the system only on Windows (as a service) ([BattlEye FAQ](https://battleye.com/support/faq)). Valve states kernel-space anti-cheat is not supported under Proton ([Valve](https://partner.steamgames.com/doc/steamdeck/proton)). *Inference:* on Linux, BattlEye protection is user-space only, so a game can be protected but with weaker system visibility than on Windows. This is presumably why many publishers decline.

#### 2.3 Which major BattlEye titles enable Linux (status on 2026-12-01)

| Title | Publisher | Valve rating / token (Steam Deck) | GamingOnLinux status (secondary) |
|---|---|---|---|
| Rainbow Six Siege (X) | Ubisoft | Unsupported / `UnsupportedAntiCheatConfiguration` | Broken |
| Destiny 2 | Bungie | Unsupported / `UnsupportedAntiCheatConfiguration` | Broken |
| Marathon (release date 2026-03-05 per GOL) | Bungie | Unsupported / `UnsupportedAntiCheatConfiguration` | Broken |
| GTA V Enhanced (online) | Rockstar | Unsupported / `UnsupportedAntiCheatConfiguration` | Single-player only |
| PUBG: Battlegrounds | Krafton | Unsupported / `UnsupportedAntiCheat_Other` | Broken |
| Escape from Tarkov (Steam) | Battlestate | Unsupported / `SteamOSDoesNotSupport` | Broken |
| Dune: Awakening | Funcom | **Verified** (Deck); SteamOS Playable | Works |
| Arma Reforger | Bohemia | Playable | Works |
| DayZ, Arma 3, ARK (SE/SA), Unturned, PlanetSide 2, Bannerlord, War Thunder, SCUM, Path of Titans, Conan Exiles… | various | not all queried | Works |

Sources: Valve's `ajaxgetdeckappcompatibilityreport` endpoint (see Sources) and [GamingOnLinux BattlEye list](https://www.gamingonlinux.com/anticheat/vendor/battleye/) (secondary).

*Interpretation (mine):* the token name `UnsupportedAntiCheatConfiguration` matches Valve's documented per-title BattlEye configuration step. That would make these titles **publisher_authorization** blocks, not technical ones. One discrepancy remains unresolved: Valve's token for DayZ (221100) is `SteamOSDoesNotSupport`, while GamingOnLinux reports DayZ working.

#### 2.4 2025-2026 changes

- **Dune: Awakening (2025)** shipped with BattlEye enabled for Linux/SteamOS ([GOL, 2025-05-23](https://www.gamingonlinux.com/2025/05/dune-awakening-will-have-battleye-enabled-for-linux-steamos-steam-deck/), secondary). Valve rates it Verified.
- **Marathon (Bungie, 2026)** shipped without Linux enablement. Bungie did not answer press questions ([GOL, Jan 2026](https://www.gamingonlinux.com/2026/01/marathon-from-bungie-is-out-march-5th-likely-unplayable-on-steamos-linux), secondary). A petition dated 2026-11-12 asks Bungie to enable it (seen in search results only; not relied on).
- **Rainbow Six Siege, Year 11 (announced 2026-01-30).** Ubisoft adds the "**R6 ShieldGuard Secure Platform**", a layer "built around Secure Boot". It rolls out first to the high-level "Top of the Ladder" playlist, with a limited test phase before broader deployment ([Ubisoft](https://www.ubisoft.com/en-us/game/rainbow-six/siege/news-updates/7czNpwEkWYwtxFclCtso1F/player-protection-in-year-11)). A search-result summary of a Japanese Ubisoft page said it also relies on TPM and VBS/HVCI; I did not verify that.
- **Windows platform friction:** BattlEye's driver is blocked when Windows 11's kernel-mode hardware-enforced stack protection is on ([BattlEye FAQ](https://battleye.com/support/faq)).
- BattlEye's website news section has not been updated since 2017 ([battleye.com/news](https://www.battleye.com/news/)). Announcements appear to go through social media, which we could not fetch.

#### 2.5 Has BattlEye said anything about Linux attestation or an EAC-v2-like approach?

**No public statement found** as of 2026-12-01 (BattlEye site, FAQ, press search). Because the web searches ended early, BattlEye's social-media posts after Epic's 2026-10-14 announcement were not checked. This needs a follow-up.

#### 2.6 BattlEye: technical need vs publisher authorisation

- **Technical (Windows):** kernel driver BEDaisy (`technical_incompatibility` on Linux); no test-signing, no kernel debugger, intact kernel, no known-vulnerable drivers (all `platform_security_deficiency`-type properties on Linux).
- **Linux today:** a user-space protection path already exists and works for many titles.
- **Publisher authorisation is the dominant blocker:** each title must be enabled at the developer's request, and the biggest competitive titles have not been enabled.

### 3. Riot Vanguard (VALORANT, League of Legends)

- **Why it starts at boot.** The driver loads when the system boots so it can see whether any vulnerable driver broke kernel integrity before the game started (the "who loads first" problem). It keeps a local blocklist of drivers favoured by cheaters ([Riot, 2026-06-24](https://www.riotgames.com/en/news/vanguard-on-demand)).
- **Baseline requirements.**
  - VALORANT already requires TPM and Secure Boot on Windows 11.
  - From **2026-12-11**, all **Ascendant+** PC players, including those on Windows 10, need TPM and Secure Boot, with expansion to more ranks during 2027 ([VALORANT patch notes 13.11, 2026-12-01](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-13-11/)).
  - League of Legends enforces TPM 2.0 for Windows 11 users. Riot enforces Windows 11's own TPM requirement because Microsoft's enforcement was easy to bypass ([Riot dev blog, 2024-04-11](https://www.leagueoflegends.com/en-us/news/dev/dev-vanguard-x-lol/)). LoL did not require Secure Boot for Windows 11 players as of June 2026 ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)).
  - Vanguard "may require" TPM 2.0, Secure Boot, Memory Integrity (HVCI/VBS) and IOMMU, depending on configuration ([Riot support](https://support.riotgames.com/en-us/riot/performance/vanguard-security-requirements)).
- **VAN:Restriction.** Applied to accounts or hardware IDs that look suspicious. It forces specific security features or a firmware update before the player can continue ([Riot, 2025-12-18](https://www.riotgames.com/en/news/vanguard-security-update-motherboard)).
  - For restricted accounts only an **fTPM** is accepted: discrete TPMs are easy to swap, which would make hardware-ban evasion cheap.
  - For about a year Riot has applied full IOMMU restrictions to high-ranked DMA cheaters ([Riot, 2026-06-24](https://www.riotgames.com/en/news/vanguard-on-demand)).
- **Firmware pre-boot DMA flaw.** Riot found motherboard firmware that reported "Pre-Boot DMA Protection" as active while the IOMMU was not actually initialised in early boot. Vendors issued BIOS fixes, and VAN:Restriction now prompts affected players to update. Riot cites CVE-2025-11901, CVE-2025-14303 and CVE-2025-14304 ([Riot](https://www.riotgames.com/en/news/vanguard-security-update-motherboard)). NVD attributes them to ASUS (Intel 400-700-series boards), MSI and ASRock. The MSI and ASRock entries describe pre-OS arbitrary memory read/write by a DMA-capable PCIe device because the "IOMMU was not properly enabled" ([NVD 11901](https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-11901), [14303](https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-14303), [14304](https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-14304)).
- **IOMMU check detail.** Vanguard checks that the IOMMU is enabled in BIOS. It does not require Windows to report Kernel DMA Protection as "On", and some OEM drivers are incompatible with DMA protection ([Riot support](https://support.riotgames.com/en-us/riot/support-tools/enabling-iommu)).
- **Vanguard Pre-Check / On-Demand (2026-06-24).** An optional mode in which the driver runs only while a Riot game runs. Requirements ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand); [Riot support](https://support.riotgames.com/en-us/riot/performance/vanguard-pre-check)):
  - Windows 11 **25H2+**, because the **Runtime Driver Attestation Report** first shipped there;
  - Secure Boot;
  - TPM 2.0 (dTPM or fTPM);
  - **IOMMU**;
  - **VBS**, which also activates Microsoft's vulnerable-driver blocklist;
  - **HVCI**.
  
  The Runtime Driver Attestation Report measures each on-demand driver's name and hash into the TPM, the way Windows Boot Manager does for boot-start drivers. Vanguard can then learn which drivers loaded while it was not running, from a PII-free, extend-only record. About 34-35% of players already qualified, and about 3% lack the hardware.
- **Linux stance (2024).** Riot said Linux "does not currently afford us sufficient ability to attest boot state or kernel modules". It added that differences between distributions make this harder, that emulation or VMs are dangerous, and that roughly 800 Linux users were not worth the risk ([Riot dev blog, 2024-04-11](https://www.leagueoflegends.com/en-us/news/dev/dev-vanguard-x-lol/)). Riot named attestation of boot state and kernel modules as the missing capability. That is exactly what EAC Linux v2's requirements aim to provide.
- **Technical vs authorisation.**
  - Technical: the boot-start Windows driver (`technical_incompatibility`).
  - Platform properties the Linux equivalent would need: SB, TPM, IOMMU, an HVCI-like guarantee, and a runtime driver/module attestation record.
  - Riot's 2024 refusal is an authorisation and risk decision layered on top.

### 4. FACEIT (Counter-Strike 2 third-party platform)

- **Architecture.** A client app, a **kernel-mode driver loaded at PC boot** (players can disable it until the next restart), and a server-side SDK. FACEIT AC is "only available for Windows 10 and 11", with no Mac or Linux versions, explicitly to stop circumvention ([FACEIT support](https://support.faceit.com/hc/en-us/articles/9394666828188-What-is-FACEIT-Anti-cheat-and-how-does-it-work)).
- **Requirements.**
  - **TPM 2.0 has been mandatory for all players since 2025-11-25** ([FACEIT known issues](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)), and Secure Boot is part of the same mandate ([FACEIT history](https://support.faceit.com/hc/en-us/articles/9394645990044-The-history-of-the-FACEIT-Anti-cheat)).
  - FACEIT explains that the TPM signs boot measurements and the anti-cheat verifies them, which is remote attestation ([FACEIT FAQ](https://support.faceit.com/hc/en-us/articles/23117181142556)).
  - **IOMMU + VBS** rolled out partially from April 2025. About 60% of players are required to have them, enforced in full for everyone above **3,000 Elo since August 2025**, in waves. FACEIT says VBS is needed "to support IOMMU reliably on Windows" ([FACEIT known issues](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements); [FACEIT FAQ](https://support.faceit.com/hc/en-us/articles/23117181142556)).
  - Memory Integrity is required for "some players" ([FACEIT known issues](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)).
  - From 2026-10-14, Windows 10 needs 22H2 with Extended Security Updates. Windows 11 becomes required after October 2027 ([FACEIT FAQ, updated 2026-11-18](https://support.faceit.com/hc/en-us/articles/23117181142556)). The history page says Windows 11 was made mandatory from November 2025, which is inconsistent; the FAQ is newer.
- **Dual-boot relevance (important for TGOS).** FACEIT's "TPM attestation failed" article lists these causes ([FACEIT](https://support.faceit.com/hc/en-us/articles/20669555338268-TPM-attestation-failed)):
  - **old GRUB versions**;
  - **self-signed boot loaders**, which "are not allowed", while standard Ubuntu and Fedora loaders are "generally permitted";
  - **DBX-revoked boot loaders** (e.g., `shdloader.efi` from restore software);
  - faulty discrete TPMs (switch to fTPM);
  - an internet-café cloud-update product.
  
  On a dual-boot PC, the Linux side of the boot chain is therefore part of what a Windows anti-cheat attests.
- **Secure Boot can look enabled without being enforced.** Some MSI boards with default settings do not enforce Secure Boot even though the UI shows it enabled. The fix is "Image Execution Policy" / "Maximum Security" settings ([FACEIT known issues](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)).

### 5. EA Javelin (Battlefield 6) and EA's Linux decisions

- **Battlefield 6 (launched October 2025)** requires Secure Boot. EA says Secure Boot lets it use dependent features "like TPM". It lists target threats including kernel cheats/rootkits, HWID spoofing and "Virtual Machines and Emulation" ([EA](https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information)).
- **Season 1 (November 2025).** Secure Boot adoption rose from 62.5% to 92.5% during the beta. About 1.5% of PC players could not enable it. TPM 2.0, **HVCI and VBS** are listed in BF6's system requirements, with enforcement held back until needed ([EA](https://www.ea.com/en/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-1)).
- **Season 3 (2026-06-01)** and **Season 4 (2026-08-28).**
  - TPM allowances were removed. **Strict TPM 2.0 enforcement** is in effect "from today" (Season 4).
  - EA says 98.76% of players are compliant, and most of the remaining 1.24% use emulators or spoofing or are linked to cheating.
  - HVCI/VBS remain **not enforced**. EA may apply them only to suspicious players (e.g., missing or falsified telemetry), to ranked, or to tournaments, and promises notice before enforcing.
  
  Sources: [EA S3](https://www.ea.com/games/battlefield/redsec/news/battlefield-6-anticheat-update-season-3); [EA S4](https://www.ea.com/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-4).
- **Linux.**
  - Valve rates BF6 (2807960) Unsupported with `SteamOSDoesNotSupport` (Valve endpoint).
  - EA blocked **Apex Legends** on Linux and Steam Deck in October 2024. EA said Linux is a path for "impactful exploits and cheats" and that it could not reliably tell a legitimate Steam Deck from a cheat claiming to be one ([PC Gamer, 2024-10-31](https://www.pcgamer.com/games/battle-royale/apex-legends-ditches-steam-deck-support-ea-says-linux-is-a-path-for-a-variety-of-impactful-exploits-and-cheats/), secondary quoting EA's post at [forums.ea.com](https://forums.ea.com/blog/apex-legends-game-info-hub-en/dev-team-update-linux--anti-cheat/9468053), which returned HTTP 403 to automated fetch).
  - That is a `publisher_authorization` decision with a stated technical rationale: no attestable device identity on Linux.
- **Kernel-level status of Javelin:** EA's pages do not state it explicitly in what we read. Press groups Javelin with kernel-level systems ([Windows Central](https://www.windowscentral.com/gaming/pc-gaming/steam-machine-anti-cheat-woes-will-it-ever-get-better), secondary).

### 6. Other data points

- **Ubisoft, For Honor (EAC).** Proton-enabled since 2023, then blocked on all Linux platforms from **2026-09-10**. Ubisoft said it "cannot meaningfully deploy protection on this platform" and may reopen later ([Ubisoft statement quoted by GamingOnLinux](https://gamingonlinux.com/2026/09/ubisofts-for-honor-will-block-steamos-linux-on-september-10), secondary). Valve now rates For Honor `UnsupportedAntiCheat_Other` (Valve endpoint). Even an anti-cheat that supports Linux can be withdrawn by the publisher, which is a clear `publisher_authorization` risk.
- **Delta Force (Garena/Tencent).** On 2025-12-23 the notice asks players who see an in-game prompt to enable Secure Boot and TPM 2.0 (UEFI + GPT) ([Garena](https://deltaforce.garena.com/en/news/announcement/CNDZCB)).
- **Rockstar, GTA Online.** BattlEye was added in 2024 and Proton was not enabled; online play is unavailable on Steam Deck/Linux. See [GamingOnLinux, Sept 2024](https://www.gamingonlinux.com/2024/09/grand-theft-auto-v-gets-battleye-anti-cheat-breaks-online-play-on-steam-deck-linux), secondary; seen in search results, not re-read. Valve's current token for GTA V Enhanced is `UnsupportedAntiCheatConfiguration`.

### 7. Platform-owner moves that shape these requirements

- **Microsoft / Xbox (2025-11-14).** Microsoft positions Secure Boot, TPM 2.0, **VBS** and **remote attestation** as the Windows 11 anti-cheat foundation and expects "more titles requiring features like TPM, Secure Boot, and advanced protections such as VBS" ([Xbox Wire](https://news.xbox.com/en-us/2025/11/14/building-a-trusted-gaming-future-how-security-powers-fair-play/)). Riot says it worked with Microsoft's Xbox OS Security team on the kernel changes behind Vanguard On-Demand ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)).
- **Windows baseline protection (preview 2026-11-17, GA planned 2027).**
  - A "versioned, attestable device security state" that apps query as yes/no, as a list of missing items, or as a **hardware-backed attestation token** verified server-side.
  - v1 criteria: TPM 2.0, Secure Boot, VBS, memory integrity, signed drivers only, Windows-certified drivers, kernel-debugger protection, vulnerable-driver protection.
  - It is evaluated at boot from TPM measurements, and changing any item requires a reboot.
  - Partners include **Battle.net** (Blizzard) and Adobe. Microsoft explicitly cites anti-cheat driver-signing checks as something apps can replace with this signal.
  
  Source: [Microsoft Tech Community](https://techcommunity.microsoft.com/blog/windows-itpro-blog/a-verifiable-security-state-with-windows-baseline-protection/4572654); see also [Windows Latest](https://www.windowslatest.com/2026/11/18/apps-could-soon-refuse-to-run-on-your-windows-11-pc-if-it-fails-microsofts-new-security-check-and-adobe-and-battle-net-are-already-on-board/), secondary.
- **Kernel trust policy (April 2026).** Windows 11 24H2/25H2/26H1 removes trust for drivers signed under the deprecated cross-signing program, apart from an allow-list. The rollout runs in evaluation mode first. Custom drivers can be allowed only through an App Control policy signed by a key in the Secure Boot **PK or KEK** ([Microsoft Tech Community](https://techcommunity.microsoft.com/blog/windows-itpro-blog/advancing-windows-driver-security-removing-trust-for-the-cross-signed-driver-pro/4504818)). This mirrors EAC v2's rule that custom keys belong in db, not MOK.
- **Memory integrity (HVCI) on by default.** From October 2026, Windows quality updates enable memory integrity (and VBS if needed) on eligible devices. Devices where users disabled it are not changed ([Microsoft 365 Message Center MC1465669 via mc.merill.net](https://mc.merill.net/message/MC1465669), secondary mirror; [Help Net Security](https://www.helpnetsecurity.com/2026/09/03/windows-memory-integrity-update/), secondary).
- **Secure Boot CA rollover.** The Microsoft KEK CA 2011 expired 2026-06-24, the Microsoft UEFI CA 2011 (third-party loaders and option ROMs) 2026-06-27, and the Windows Production PCA 2011 2026-10-19. Replacements are KEK 2K CA 2023, Microsoft UEFI CA 2023, Option ROM UEFI CA 2023 and Windows UEFI CA 2023 ([Microsoft KB](https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e)). Any verifier that checks db contents or boot-loader signers must accept both generations.
- **Valve.** Valve recommends user-space anti-cheat, does not support kernel-space anti-cheat under Proton, and requires per-title BattlEye configuration ([Valve](https://partner.steamgames.com/doc/steamdeck/proton)). Epic says Steam Deck lacks the features EAC v2 needs ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- **Distro precedent.** CachyOS's November 2026 release ships an opt-in signed `linux-cachyos-eac` kernel and signed systemd-boot with its own boot entry. DKMS modules do not work there, so NVIDIA, ZFS and r8125 modules ship as prebuilt signed packages. It adds an `eac-status` verifier and warns BitLocker/TPM-unlock users ([GamingOnLinux quoting CachyOS](https://www.gamingonlinux.com/2026/11/cachyos-november-2026-release-brings-support-for-easy-anti-cheat-linux-v2/), secondary).

### 8. Cross-vendor synthesis - what a Linux platform would have to prove

| Property a vendor relies on | RICOCHET | BattlEye | Vanguard | FACEIT | EA Javelin | EAC Linux v2 | MS baseline v1 |
|---|---|---|---|---|---|---|---|
| TPM 2.0 present | Required | - | Required (VALORANT on W11; VALORANT Ascendant+ on any Windows from 2026-12-11; LoL on W11) | Required (2025-11-25) | Required, strict from 2026-08-28 | Required | Required |
| Secure Boot | Required | - (R6 ShieldGuard uses SB) | Required (VAL W11; Pre-Check) | Required | Required | Required, well-known keys only | Required |
| Remote / hardware attestation | MAA remote attestation | none stated | Runtime Driver Attestation (Pre-Check) | TPM-signed boot measurements | not stated | "secure boot with attestation"; measured boot required | attestation token |
| IOMMU / DMA protection | detections only | - | VAN:Restriction; Pre-Check | waves; >3,000 Elo | - | Required (non-handheld), no passthrough | - |
| VBS / HVCI | not stated | - | Pre-Check | some players; VBS for IOMMU | listed, not enforced | no equivalent required (lockdown + BPF LSM instead) | Required |
| No kernel debugger / test-signing | not stated | Required | (implied) | - | - | lockdown integrity | Required |
| Vulnerable-driver blocking | not stated | blocks known-vulnerable drivers | local blocklist; VBS blocklist | - | - | (only well-known-signed modules) | Required |
| OS version floor | Win10 22H2+ | - | Win11 25H2+ (Pre-Check) | Win10 22H2+ESU; Win11 after Oct 2027 | - | - | versioned baseline |
| Hardware identity for bans (TPM EK) | "stronger hardware banning" | (global bans) | EK as non-fungible HWID; fTPM only when restricted | - | HWID spoofing listed as threat | - | - |
| Linux client exists | No | Yes (user-space, per title) | No (refused 2024) | No | No (Apex blocked 2024) | Yes (v2 piloting with Fortnite) | n/a |

"-" means we found no published requirement.

---

## Requirements discovered

Notes:
- "Default status" is given only where known. Most distro-default facts were **not** verified in R2; they are labelled and left to the kernel/distro workstreams.
- Verification commands marked (bg) are background knowledge (unverified) and should be confirmed during implementation.

| # | Requirement | Required by (URL) | Category | Windows mechanism | Linux equivalent | Default status: Fedora / Bazzite / Ubuntu (where known) | How to verify independently |
|---|---|---|---|---|---|---|---|
| 1 | Vendor kernel component present while protected game runs | RICOCHET ([Activision](https://support.activision.com/articles/ricochet-overview)); BattlEye BEDaisy ([FAQ](https://battleye.com/support/faq)); Vanguard vgk boot-start ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)); FACEIT boot driver ([FACEIT](https://support.faceit.com/hc/en-us/articles/9394666828188-What-is-FACEIT-Anti-cheat-and-how-does-it-work)) | technical_incompatibility | WHCP-signed `.sys` driver (callbacks, minifilter) | None for Windows drivers. Vendor-native Linux design: eBPF + BPF LSM with no module (EAC v2), or a distro-signed module | n/a | Windows: `fltmc`, `sc query BEDaisy` (bg). Linux: n/a |
| 2 | TPM 2.0 present and enabled in firmware | RICOCHET ([support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)); Vanguard ([patch 13.11](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-13-11/)); FACEIT ([known issues](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)); EA ([S4](https://www.ea.com/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-4)); EAC v2 | platform_security_deficiency (firmware setting; OS-agnostic) | TBS, `tpm.msc`, PTT/fTPM | In-kernel `tpm_tis`/`tpm_crb`; `/dev/tpmrm0` | Drivers built into all three (bg, unverified) | `cat /sys/class/tpm/tpm0/tpm_version_major` = 2; `tpm2_getcap properties-fixed` (bg) |
| 3 | TPM firmware free of known attestation bugs (AMD fTPM 3.x.0.x; some Intel PTT 302.12/303.12) | RICOCHET ([support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot); [S04](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04)); FACEIT ([known issues](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)) | platform_security_deficiency (firmware; OS-agnostic) | `tpm.msc` manufacturer version; BIOS update | Same firmware; read `TPM2_PT_MANUFACTURER` / `TPM2_PT_FIRMWARE_VERSION_1/2` | n/a (firmware) | `tpm2_getcap properties-fixed` (bg); compare with vendor advisories |
| 4 | fTPM rather than discrete TPM (anti-interposer, anti-swap) | Vanguard for restricted accounts ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)); FACEIT recommends fTPM when dTPM fails ([FACEIT](https://support.faceit.com/hc/en-us/articles/20669555338268-TPM-attestation-failed)) | platform_security_deficiency (hardware choice) / publisher_authorization (policy) | fTPM selection in BIOS | Same; detectable by manufacturer ID (AMD/INTC vs IFX/NTC/STM, bg) | n/a | `tpm2_getcap properties-fixed`, check `TPM2_PT_MANUFACTURER` (bg) |
| 5 | TPM EK certificate chains to a TPM-manufacturer CA (bare-metal TPM; supports AIK certification and hardware bans) | RICOCHET via `enrollaik.exe` ([support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)); Microsoft AIK service validates EK cert, vTPM fails ([MS samples](https://github.com/microsoft/Attestation-Client-Samples)); Vanguard EK as HWID ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)) | technical_incompatibility (Windows AIK enrollment path) + publisher_authorization (verifier must accept Linux-produced AIK/EK evidence) | Windows AIK enrollment with Azure Certificate Services; NCrypt Platform Crypto Provider | EK cert in TPM NV (0x01C00002 RSA / 0x01C0000A ECC, bg); MakeCredential/ActivateCredential AIK flows (tpm2-tools, Keylime, bg) | n/a | `tpm2_getekcertificate` / `tpm2_nvread 0x01C00002` and chain validation (bg) |
| 6 | Secure Boot enabled, and actually enforced | RICOCHET; Vanguard; FACEIT; EA ([EA](https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information)); R6 ShieldGuard ([Ubisoft](https://www.ubisoft.com/en-us/game/rainbow-six/siege/news-updates/7czNpwEkWYwtxFclCtso1F/player-protection-in-year-11)); Delta Force ([Garena](https://deltaforce.garena.com/en/news/announcement/CNDZCB)); MS baseline; EAC v2 | platform_security_deficiency (config/firmware) | UEFI SB + Windows Boot Manager | shim (MS UEFI CA 2011/2023) → distro-signed GRUB/systemd-boot → signed kernel | Fedora/Ubuntu boot with SB via MS-signed shim; Bazzite kernel signed with Universal Blue key, listed as well-known by Epic (bg/anchor, unverified for current releases) | `mokutil --sb-state`; event-log entry `SecureBoot`=1 in PCR7 (MAA policy pattern, [MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts)); check MSI boards' Image Execution Policy ([FACEIT](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)) |
| 7 | UEFI boot mode (no CSM) and GPT system disk | RICOCHET ([support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)); FACEIT ([FAQ](https://support.faceit.com/hc/en-us/articles/23117181142556)); Delta Force | platform_security_deficiency (config) | `msinfo32` BIOS Mode; `mbr2gpt` | Same | Standard UEFI installs (bg) | `[ -d /sys/firmware/efi ]`; `lsblk -o NAME,PTTYPE` (bg) |
| 8 | Boot chain contains only accepted, non-revoked, current loaders (no self-signed, no DBX-revoked, no old GRUB) | FACEIT TPM attestation ([FACEIT](https://support.faceit.com/hc/en-us/articles/20669555338268-TPM-attestation-failed)); EAC v2 well-known keys only (anchor) | publisher_authorization (which signers are accepted) + platform_security_deficiency (updates/revocation hygiene) | db/dbx; Windows UEFI CA 2023 | Distro-signed shim/GRUB/systemd-boot; SBAT; dbx updates via fwupd (bg) | FACEIT: standard Ubuntu/Fedora loaders "generally permitted" (Windows-side attestation) | `mokutil --list-enrolled`; replay PCR4/PCR7 events with `tpm2_eventlog` (bg) |
| 9 | Remote attestation of boot state to a vendor-chosen verifier | RICOCHET → MAA ([S04](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04)); FACEIT ([FAQ](https://support.faceit.com/hc/en-us/articles/23117181142556)); MS baseline token ([MS](https://techcommunity.microsoft.com/blog/windows-itpro-blog/a-verifiable-security-state-with-windows-baseline-protection/4572654)); EAC v2 (anchor) | technical_incompatibility (Windows-only client stacks: `Tbsi_Get_TCG_Log_Ex`, NCrypt claims) + publisher_authorization (policy must accept Linux evidence) | MAA TPM attestation; Windows Device Health; baseline token | TPM quote + TCG log (`/sys/kernel/security/tpm0/binary_bios_measurements`, bg) + IMA log. MAA documents Linux TCG+IMA evidence ([MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts)) | Not verified here | `tpm2_quote` + `tpm2_checkquote` with nonce, event-log replay; Keylime as independent verifier (bg) |
| 10 | Measured-boot event log present and consistent ("TCG Event Log failure") | RICOCHET ([support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)); EAC v2 #4 | platform_security_deficiency | Windows WBCL / TCG log | Firmware log exposed by kernel; GRUB and systemd-boot/stub measure kernel, initrd and cmdline (anchor; PCR details bg) | Epic: systemd-boot and GRUB measure by default (anchor) | Replay log against PCRs (`tpm2_eventlog`, `systemd-analyze pcrs`, bg) |
| 11 | OS currency / version floor | CoD Win10 22H2+ ([support](https://support.activision.com/articles/trusted-platform-module-and-secure-boot)); Vanguard Pre-Check Win11 25H2+ ([Riot](https://support.riotgames.com/en-us/riot/performance/vanguard-pre-check)); FACEIT Win10 22H2+ESU, then Win11 ([FAQ](https://support.faceit.com/hc/en-us/articles/23117181142556)); MS baseline is versioned | technical_incompatibility (Windows build requirement) + platform_security_deficiency (Linux analogue: patched-kernel floor) | Windows build/servicing | Attested kernel version (IMA `CRITICAL_DATA`/kernel version; MAA `kernelVersions` claim) plus SBAT/revocation of old signed kernels | Not verified | `uname -r` locally; remotely from IMA log ([MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts)) |
| 12 | VBS (hypervisor-isolated security environment) | Vanguard Pre-Check ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)); FACEIT ([FAQ](https://support.faceit.com/hc/en-us/articles/23117181142556)); EA listed ([S4](https://www.ea.com/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-4)); MS baseline | technical_incompatibility as specified; property-level platform_security_deficiency (no mainline Linux equivalent) | Hyper-V VTL1 secure kernel | None in mainline (bg). KVM/pKVM-based research only; status not checked (the web searches ended early) | None (bg) | Windows: `msinfo32` "Virtualization-based security: Running" (bg). Linux: n/a |
| 13 | HVCI / memory integrity (hypervisor-enforced kernel code integrity) | Vanguard Pre-Check; FACEIT some players; EA listed; MS baseline; Windows default from Oct 2026 ([MC1465669](https://mc.merill.net/message/MC1465669)) | technical_incompatibility as specified; property-level platform_security_deficiency | HVCI in VTL1 | Partial only: enforced module signing + lockdown integrity + IPE LSM ([kernel doc](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/ipe.rst)) + strict kernel W^X (bg). No hypervisor enforcement | None equivalent (bg) | Windows: `msinfo32` services "Hypervisor enforced Code Integrity" (bg). Linux: `cat /sys/kernel/security/lockdown`; module.sig_enforce |
| 14 | Block known-vulnerable (but signed) kernel drivers | BattlEye ([FAQ](https://battleye.com/support/faq)); Vanguard local blocklist and VBS blocklist ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)); MS baseline | platform_security_deficiency (no standard Linux revocation list for signed modules) | Microsoft Vulnerable Driver Blocklist (with VBS/HVCI) | Not standard. Candidates: distro module-hash denylist enforced via IPE or BPF LSM; key revocation; kernel version floor | None (bg) | n/a today; future: signed denylist in measured boot plus attested policy |
| 15 | Only properly signed kernel code (no test-signing / unsigned modules) | BattlEye ([FAQ](https://battleye.com/support/faq)); MS baseline; Windows April 2026 kernel trust policy ([MS](https://techcommunity.microsoft.com/blog/windows-itpro-blog/advancing-windows-driver-security-removing-trust-for-the-cross-signed-driver-pro/4504818)); EAC v2 #1 | platform_security_deficiency (config) + publisher_authorization (key recognition, e.g., Epic's well-known list) | DSE, WHCP signing, no test-signing | Module signature enforcement (`LOCKDOWN_MODULE_SIGNATURE` in integrity mode, [security.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h)); MOK hygiene | Not verified | `cat /proc/sys/kernel/tainted`; `modinfo -F signer <mod>`; `mokutil --list-enrolled` (bg) |
| 16 | Kernel debugger disabled | BattlEye ([FAQ](https://battleye.com/support/faq)); MS baseline; MAA claim `bootDebuggingDisabled` ([MAA](https://learn.microsoft.com/en-us/azure/attestation/claim-sets)) | platform_security_deficiency (config) | BCD `debug off` | No kgdb/kdb; lockdown integrity blocks kernel-write debugging (`LOCKDOWN_DBG_WRITE_KERNEL`). Read-side debugging/kprobes/BPF kernel reads need **confidentiality** mode ([security.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h)) | Not verified | `/proc/cmdline` (no `kgdboc`/`kgdbwait`); `cat /sys/kernel/security/lockdown` (bg) |
| 17 | IOMMU enabled (DMA remapping), no passthrough | Vanguard ([Riot](https://support.riotgames.com/en-us/riot/support-tools/enabling-iommu)); FACEIT ([known issues](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)); EAC v2 #5; MAA claim `iommuEnabled` | platform_security_deficiency (config) | VT-d/AMD-Vi + Kernel DMA Protection | `intel_iommu`/AMD IOMMU, `iommu.passthrough=0`, strict mode (bg) | Not verified | `ls /sys/class/iommu`; `cat /sys/kernel/iommu_groups/*/type` (not `identity`); dmesg DMAR/AMD-Vi (bg) |
| 18 | Firmware pre-boot DMA protection actually effective | Vanguard VAN:Restriction BIOS-update gate ([Riot](https://www.riotgames.com/en/news/vanguard-security-update-motherboard)); CVE-2025-11901/14303/14304 ([NVD](https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-14303)) | platform_security_deficiency (firmware; OS cannot fix the pre-OS window) | Pre-boot DMA protection in firmware | Same exposure. Mitigate by firmware-version attestation (PCR0) and a denylist of vulnerable BIOS versions | n/a | BIOS version vs vendor advisories (`dmidecode -s bios-version`, `fwupdmgr get-devices`, bg) |
| 19 | Runtime record of kernel code loaded while the anti-cheat was not running | Vanguard Pre-Check via Windows 11 25H2 Runtime Driver Attestation Report ([Riot](https://www.riotgames.com/en/news/vanguard-on-demand)) | platform_security_deficiency (needs IMA policy) | Runtime Driver Attestation Report (TPM-extended) | IMA `measure func=MODULE_CHECK` (+ `FIRMWARE_CHECK`, `KEXEC_KERNEL_CHECK`, `KEY_CHECK`, `CRITICAL_DATA`) ([ima_policy ABI](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/ima_policy)), extended into a PCR | Not verified (IMA usually compiled in, no measure policy by default; bg) | `/sys/kernel/security/ima/ascii_runtime_measurements` contains `.ko` entries (bg); quote IMA PCR |
| 20 | Bare metal (no VM/emulation) | EA threat list ([EA](https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information)); Riot 2024 ([Riot](https://www.leagueoflegends.com/en-us/news/dev/dev-vanguard-x-lol/)); vTPM cannot get MS AIK cert ([MS](https://github.com/microsoft/Attestation-Client-Samples)) | technical (VM detection) + platform_security_deficiency | EK-cert-backed AIK; hypervisor checks | EK chain to manufacturer CA (row 5); `systemd-detect-virt` (bg) | n/a | Validate EK chain; `systemd-detect-virt` (bg) |
| 21 | Separate pools / tiered enforcement by risk (ranked, high Elo, suspicious, tournaments) | RICOCHET pools ([S04](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04)); VALORANT Ascendant+ ([13.11](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-13-11/)); FACEIT >3,000 Elo; EA HVCI options ([S4](https://www.ea.com/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-4)); R6 Top of the Ladder ([Ubisoft](https://www.ubisoft.com/en-us/game/rainbow-six/siege/news-updates/7czNpwEkWYwtxFclCtso1F/player-protection-in-year-11)) | publisher_authorization | Policy in matchmaking | Same policy could admit attested Linux clients, if vendors chose to | n/a | Vendor documentation |
| 22 | Per-title enablement of Linux/Proton support | BattlEye ([Valve](https://partner.steamgames.com/doc/steamdeck/proton)); EAC (same page; anchor) | publisher_authorization | n/a | Proton BattlEye Runtime; EAC Linux module | n/a | Valve compatibility tokens (`UnsupportedAntiCheatConfiguration`) via store endpoint |
| 23 | Vendor ships a Linux client at all | RICOCHET (none); Vanguard (refused, [Riot 2024](https://www.leagueoflegends.com/en-us/news/dev/dev-vanguard-x-lol/)); FACEIT (Windows only, [FACEIT](https://support.faceit.com/hc/en-us/articles/9394666828188-What-is-FACEIT-Anti-cheat-and-how-does-it-work)); EA (Apex blocked, [PC Gamer](https://www.pcgamer.com/games/battle-royale/apex-legends-ditches-steam-deck-support-ea-says-linux-is-a-path-for-a-variety-of-impactful-exploits-and-cheats/), secondary) | publisher_authorization (+ vendor engineering) | n/a | n/a | n/a | Vendor docs |
| 24 | Windows-native posture API (single attested signal) | MS baseline protection; Battle.net testing ([MS](https://techcommunity.microsoft.com/blog/windows-itpro-blog/a-verifiable-security-state-with-windows-baseline-protection/4572654)) | technical_incompatibility (Windows API) | Windows baseline protection | None today. TGOS could define a versioned "Linux baseline" plus attestation token | None | Settings > Security > Baseline protection (Windows) |

---

## Engineering implications for TGOS

1. **Split the problem into two tiers and say so publicly.**
   - **Tier A: reachable by OS engineering.** EAC Linux v2 titles, and BattlEye/EAC titles whose publishers enable Proton. TGOS can meet every technical item, but per-title publisher enablement stays outside TGOS's control. For Honor shows a publisher can also withdraw support ([GOL](https://gamingonlinux.com/2026/09/ubisofts-for-honor-will-block-steamos-linux-on-september-10)).
   - **Tier B: not reachable without vendor action.** RICOCHET, Vanguard, FACEIT and Javelin titles have no Linux client. Their Windows kernel drivers cannot run under Wine, and their attestation clients use Windows-only APIs. TGOS must not attempt workarounds; impersonating Windows or forging attestation is out of scope by charter. The deliverable for Tier B is **evidence and interfaces** that would let a vendor choose to support TGOS. Examples:
     - MAA-compatible TCG+IMA evidence ([MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts));
     - a documented posture specification;
     - a protected-process facility.
2. **Exceed EAC v2's eight items with the extra properties these vendors already demand.**
   - **Runtime kernel-code attestation:** an IMA policy measuring `MODULE_CHECK`, `FIRMWARE_CHECK`, `KEXEC_*`, `KEY_CHECK` and `CRITICAL_DATA` ([ima_policy](https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/ima_policy)). This is the Linux counterpart of the Runtime Driver Attestation Report that made Vanguard On-Demand possible.
   - **Revocation of signed-but-vulnerable modules:** Linux has no counterpart to Microsoft's Vulnerable Driver Blocklist. Proposal: a signed, measured, distro-maintained module-hash denylist enforced through IPE or a BPF LSM, plus SBAT/dbx hygiene for loaders.
   - **Kernel debugger off:** lockdown integrity blocks kernel-write debugging but not read-side tools (kprobes, BPF kernel reads, `/proc/kcore`, perf). Those are confidentiality-mode reasons ([security.h](https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h)). Decide deliberately whether a "gaming boot" should forbid read-side introspection by root, and how that interacts with vendors' own eBPF programs.
   - **Version floor:** attest kernel version and refuse kernels older than a TGOS-defined floor (MAA can extract `kernelVersions` from IMA).
   - **HVCI-class code integrity:** plan a research track. Mainline Linux has no hypervisor-enforced kernel code integrity. In the near term, combine enforced module signing, lockdown integrity, IPE and strict kernel memory permissions, and be explicit with vendors that this is weaker than HVCI.
3. **Ship a TGOS "baseline" posture service modelled on Windows baseline protection and EAC v2.** It should provide:
   - a versioned criteria set;
   - a local yes/no answer with the list of missing items;
   - an evidence bundle (TPM quote + TCG log + IMA log + EK/AIK material) verifiable by Epic, MAA, Keylime or any vendor;
   - a user-facing checker similar to CachyOS `eac-status`, Activision's Secure Attestation Wizard or Riot's VGTray.
   
   Version it so vendors can pin to "TGOS baseline vN", as Microsoft does ([MS](https://techcommunity.microsoft.com/blog/windows-itpro-blog/a-verifiable-security-state-with-windows-baseline-protection/4572654)).
4. **Bare metal and identity.**
   - Require a manufacturer-certified EK for attested sessions; this is the strongest available "not a VM" signal ([MS samples](https://github.com/microsoft/Attestation-Client-Samples)).
   - Offer fTPM preference for high-trust tiers (Riot).
   - Anti-cheats use the EK as a ban identifier. TGOS needs an explicit consent and privacy design (EK and AIK disclosure, per-vendor keys), and must accept that vendors will treat the EK as a hardware ID.
5. **Firmware hygiene is part of the platform.**
   - Detect and warn about AMD fTPM 3.x.0.x and the Intel PTT versions Activision lists.
   - Detect board/BIOS versions affected by CVE-2025-11901/14303/14304, and attest firmware measurements (PCR0) so verifiers can deny known-bad firmware.
   - Detect "Secure Boot shown on but not enforced" setups, such as MSI's Image Execution Policy defaults ([FACEIT](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements)).
   - Integrate fwupd for updates (bg).
6. **Dual-boot coexistence is mandatory, because Tier B games stay on Windows.**
   - Keep the TGOS boot chain Microsoft-signed shim (UEFI CA 2011 *and* 2023 signatures where possible) → distro-signed, current GRUB/systemd-boot. FACEIT fails attestation on self-signed, old-GRUB or DBX-revoked loaders ([FACEIT](https://support.faceit.com/hc/en-us/articles/20669555338268-TPM-attestation-failed)).
   - Put custom keys in db rather than MOK (EAC v2 rule), and warn that db/PCR7 changes trigger BitLocker recovery (CachyOS warning, secondary).
   - Track the 2026 Microsoft CA rollover ([Microsoft KB](https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e)).
7. **Offer a vendor-neutral "protected game process" facility.** Windows vendors use kernel callbacks to strip handles to the game process. A TGOS-maintained LSM/BPF-LSM policy could do the same for ptrace, `process_vm_readv`, `/proc/<pid>/mem` and perf/BPF attach on a designated game process. That lowers the bar for BattlEye-, RICOCHET- or FACEIT-style vendors to build a Linux client without shipping their own kernel module. Its value depends on vendor uptake (`publisher_authorization`).
8. **DMA.** Make strict IOMMU (no passthrough) the default in the gaming boot entry, and report IOMMU state in the evidence bundle. Note that RICOCHET relies on DMA *detection* rather than an IOMMU requirement. Vanguard and FACEIT gate on IOMMU, Vanguard does so per-account. Linux cannot close the pre-OS window, so firmware attestation (point 5) matters.
9. **Make server-side measures part of the publisher pitch.** Activision's Server Culling, ML aimbot/behaviour models and hallucination decoys, and EA's match-infection metrics, are platform-agnostic. They reduce how much trust a publisher must put in a Linux client. TGOS's publisher-facing case should pair strong attestation with those measures.

---

## Risks and unknowns

- **Can MAA accept Linux clients?** MAA documents Linux evidence formats. The AIK-certificate path it validates (`aikValidated`) is documented only through Windows tooling. Whether Microsoft's AIK service, or a tenant-configured trust root, can certify a Linux-generated AIK is **unknown**.
- **BattlEye's intentions are unknown.** We found no statement on attestation or an EAC-v2-like model, and could not check its social-media posts after 2026-10-14 (the web searches ended early).
- **Requirements keep rising, on Windows timelines.**
  - EA may enforce HVCI/VBS at any time for some cohorts.
  - VALORANT expands TPM/SB through 2027.
  - FACEIT moves to Windows 11 after October 2027.
  - MW4 reserves "other security measures".
  - Microsoft is versioning a baseline and auto-enabling memory integrity.
  
  Each step widens the gap between "Linux can match EAC v2" and "Linux can match what Windows-only vendors now demand", especially on VBS/HVCI, where Linux has no mainline equivalent.
- **Linux HVCI analogue not assessed.** The status of hypervisor-enforced kernel-integrity work (e.g., Heki) was not checked because the web searches ended early. IPE exists in mainline, but no distro default use was verified.
- **Firmware undermines every OS's claims.** Examples: the AMD fTPM attestation bug; pre-boot DMA CVEs on ASUS, MSI and ASRock boards; MSI Secure Boot defaults that do not enforce. Platform attestation is only as good as the firmware.
- **Privacy tension.** Hardware bans keyed on the TPM EK (Riot; Activision's "stronger hardware banning") conflict with privacy-preserving attestation designs. Vendors are unlikely to accept anonymised attestation for bans.
- **Data discrepancies to resolve.**
  - Activision Season 04 (June 2026) put failing Warzone players into a BR Casual pool. The current support article says MW4 and Warzone non-compliant players cannot play any online mode. This is probably a later tightening, but the date is undocumented.
  - Valve rates DayZ `SteamOSDoesNotSupport`, while GOL reports it working.
  - BO7 and MW4 store entries have no Valve rating.
  - FACEIT's history page says Windows 11 has been mandatory since November 2025, while its FAQ (updated 2026-11-18) says Windows 10 22H2+ESU is usable until October 2027.
- **Reliance on secondary sources.** These cover per-title BattlEye status (GOL), EA's Apex statement (PC Gamer; EA forum returned 403), the For Honor statement (GOL), BEDaisy internals (s4dbrd blog) and memory-integrity enablement (Help Net Security; Message Center mirror).
- **Steam Deck / Steam Machine.** Epic says Steam Deck lacks EAC v2's required features. Valve has not published an attestation plan in anything we read. Valve's ratings also show kernel-level titles stay Unsupported.

---

## Sources

All accessed 2026-12-01.

**Anchor**
- https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 - Epic, "Awesome Gaming on Linux Without Cheating" (2026-10-14): EAC Linux v2 requirements, well-known keys, FAQ.

**Activision / RICOCHET (primary)**
- https://support.activision.com/articles/ricochet-overview - RICOCHET overview FAQ: kernel driver role, session-only operation, mandatory on PC, no extra driver requirements.
- https://www.callofduty.com/ricochet - RICOCHET page: MW4-era DMA detections, Server Culling, TPM-based hardware banning.
- https://support.activision.com/articles/trusted-platform-module-and-secure-boot - TPM 2.0/Secure Boot support article: per-title enforcement, OS/hardware requirements, `enrollaik.exe`, TCG log failures, AMD/Intel/Lenovo firmware issues, Secure Attestation Wizard v1.3.0 (2026-10-21).
- https://www.callofduty.com/blog/2025/08/call-of-duty-black-ops-6-ricochet-anti-cheat-season-05 - BO6 Season 05 (Aug 2025): phased TPM/SB rollout, how attestation works, complementary to driver.
- https://www.callofduty.com/blog/2025/09/call-of-duty-black-ops-7-beta-ricochet-anti-cheat-update - BO7 beta update (2025-09-29): TPM/SB required; Remote Attestation via Microsoft Azure at launch.
- https://www.callofduty.com/blog/2025/11/call-of-duty-black-ops-7-ricochet-anticheat-day-one - BO7 pre-launch update (Nov 2025): ML models, Remote Attestation.
- https://callofduty.com/blog/2025/12/call-of-duty-ricochet-anti-cheat-update-season-01 - Season 01 (2025-12-04): Warzone requires TPM/SB.
- https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04 - Season 04 (June 2026): MAA enforcement, separate pools, AMD 3.x issue.
- https://www.callofduty.com/blog/2026/09/call-of-duty-modern-warfare-4-pc-trailer-tech-specs-features - MW4 PC specs (2026-09-30): TPM/SB required, "other security measures may be enforced", Windows OS.
- https://www.callofduty.com/blog/2023/06/call-of-duty-ricochet-anti-cheat-season-04-update - 2023 RICOCHET update: mitigations (Hallucinations, Quicksand decommissioned).

**BattlEye (primary and secondary)**
- https://www.battleye.com/ - BattlEye home: kernel-based, backend-controlled dynamic scanning.
- https://battleye.com/support/faq - BattlEye FAQ: BEDaisy/BEService errors, test-signing and kernel-debug refusal, vulnerable-driver blocking, Windows-only service, HW stack protection conflict.
- https://www.battleye.com/news/ - BattlEye news page (last post 2017).
- https://s4dbrd.github.io/posts/reversing-bedaisy - (secondary) static/dynamic analysis of BEDaisy.sys.
- https://www.ubisoft.com/en-us/game/rainbow-six/siege/news-updates/2999gdyIXLbeiZP78R7545/battleye-faq - Ubisoft R6 BattlEye FAQ: scope of scanning, session-only.
- https://partner.steamgames.com/doc/steamdeck/proton - Valve Steamworks "Steam Hardware and Proton": BattlEye per-title configuration; kernel-space AC unsupported.
- https://www.gamingonlinux.com/2021/09/battleye-confirms-linux-support-for-steam-deck-will-be-opt-in-like-easy-anti-cheat/ - (secondary) BattlEye's 2021 opt-in announcement quoted.
- https://www.gamingonlinux.com/2021/11/supporting-linux-proton-and-the-steam-deck-with-battleye-is-just-an-email-away/ - (secondary) Valve: enabling BattlEye on Proton requires only contacting BattlEye; Proton BattlEye Runtime.
- https://www.gamingonlinux.com/anticheat/vendor/battleye/ - (secondary) per-title BattlEye Linux status list.
- https://www.gamingonlinux.com/2025/05/dune-awakening-will-have-battleye-enabled-for-linux-steamos-steam-deck/ - (secondary) Dune: Awakening BattlEye Linux enablement.
- https://www.gamingonlinux.com/2026/01/marathon-from-bungie-is-out-march-5th-likely-unplayable-on-steamos-linux - (secondary) Marathon not enabled; no Bungie statement.
- https://www.gamingonlinux.com/2024/09/grand-theft-auto-v-gets-battleye-anti-cheat-breaks-online-play-on-steam-deck-linux - (secondary) GTA Online BattlEye without Proton enablement (seen via search, not re-read).
- https://www.ubisoft.com/en-us/game/rainbow-six/siege/news-updates/7czNpwEkWYwtxFclCtso1F/player-protection-in-year-11 - Ubisoft R6 Year 11 (2026-01-30): R6 ShieldGuard Secure Platform built on Secure Boot.

**Valve compatibility data (primary)**
- https://store.steampowered.com/saleaction/ajaxgetdeckappcompatibilityreport?nAppID=1938090 - Steam Deck/SteamOS/Machine compatibility report (same endpoint queried for app IDs 359550, 1085660, 3065800, 3240220, 578080, 3932890, 2807960, 1172470, 304390, 1874880, 1172710, 221100, 3606480, 4435490).
- https://store.steampowered.com/api/storesearch/?term=Marathon&cc=US - Steam store search API used to resolve app IDs (similar queries for other titles).
- https://www.gamingonlinux.com/anticheat/vendor/ricochet-anti-cheat/ - (secondary) RICOCHET titles all listed "Broken".

**Riot Vanguard (primary)**
- https://www.riotgames.com/en/news/vanguard-on-demand - Riot (2026-06-24): On-Demand / Pre-Check, Runtime Driver Attestation Report, TPM/fTPM, IOMMU, VBS/HVCI, statistics.
- https://support.riotgames.com/en-us/riot/performance/vanguard-pre-check - Pre-Check requirements (Win11 25H2+, VBS, HVCI).
- https://support.riotgames.com/en-us/riot/performance/vanguard-security-requirements - Vanguard security features that may be required.
- https://support.riotgames.com/en-us/riot/support-tools/enabling-iommu - IOMMU check details (BIOS-enabled; Kernel DMA Protection not required).
- https://www.riotgames.com/en/news/vanguard-security-update-motherboard - Riot (2025-12-18): pre-boot DMA/IOMMU firmware flaw, VAN:Restriction, CVEs.
- https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-13-11/ - VALORANT 13.11 (2026-12-01): TPM+SB for Ascendant+ from 2026-12-11.
- https://www.leagueoflegends.com/en-us/news/dev/dev-vanguard-x-lol/ - Riot (2024-04-11): Vanguard for LoL, TPM 2.0, Linux statement.
- https://www.gamingonlinux.com/2024/04/riot-games-talk-vanguard-anti-cheat-for-league-of-legends-and-why-its-a-no-for-linux/ - (secondary) reproduces Riot's Linux statement.

**NVD (primary)**
- https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-11901 - ASUS (Intel 400-700 series boards) DMA-related CVE.
- https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-14303 - MSI: IOMMU not properly enabled, pre-OS DMA read/write.
- https://services.nvd.nist.gov/rest/json/cves/2.0?cveId=CVE-2025-14304 - ASRock: same class.

**FACEIT (primary; fetched via Zendesk Help Center API)**
- https://support.faceit.com/hc/en-us/articles/9394666828188-What-is-FACEIT-Anti-cheat-and-how-does-it-work - architecture (boot-time kernel driver), Windows-only.
- https://support.faceit.com/hc/en-us/articles/23117181142556 - Windows Security Requirements FAQ (updated 2026-11-18): attestation, IOMMU+VBS, Windows 10/11 timeline.
- https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements - TPM mandatory 2025-11-25; IOMMU/VBS waves; MSI Secure Boot defaults; memory integrity for some players.
- https://support.faceit.com/hc/en-us/articles/20669555338268-TPM-attestation-failed - attestation failure causes incl. old GRUB, self-signed loaders, DBX-revoked loaders, dTPM.
- https://support.faceit.com/hc/en-us/articles/9394645990044-The-history-of-the-FACEIT-Anti-cheat - history; Windows 11/SB/TPM mandate statement.
- https://support.faceit.com/hc/en-us/articles/23117375791772-How-can-I-check-if-I-need-to-make-any-changes-to-my-PC-before-using-the-FACEIT-Anti-Cheat - pre-check guidance (TPM Attestation "Ready").
- https://support.faceit.com/hc/en-us/articles/4407006362002-Enabling-TPM-2-0 - TPM 2.0 required on Windows 10 and 11.

**EA (primary and secondary)**
- https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information - BF6 Secure Boot requirement and threat list.
- https://www.ea.com/en/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-1 - Season 1: adoption numbers; TPM/HVCI/VBS in requirements.
- https://www.ea.com/games/battlefield/redsec/news/battlefield-6-anticheat-update-season-3 - Season 3 (2026-06-01): TPM enforcement intent; HVCI/VBS not enforced.
- https://www.ea.com/games/battlefield/battlefield-6/news/battlefield-6-anticheat-update-season-4 - Season 4 (2026-08-28): strict TPM 2.0 enforcement; HVCI/VBS still pending.
- https://www.pcgamer.com/games/battle-royale/apex-legends-ditches-steam-deck-support-ea-says-linux-is-a-path-for-a-variety-of-impactful-exploits-and-cheats/ - (secondary, 2024-10-31) EA's Apex Linux block, quoted.
- https://forums.ea.com/blog/apex-legends-game-info-hub-en/dev-team-update-linux--anti-cheat/9468053 - EA's original Apex post (HTTP 403 to automated access; not read directly).

**Other publishers**
- https://gamingonlinux.com/2026/09/ubisofts-for-honor-will-block-steamos-linux-on-september-10 - (secondary) Ubisoft For Honor Linux block statement.
- https://deltaforce.garena.com/en/news/announcement/CNDZCB - Delta Force Secure Boot & TPM notice (2025-12-23).

**Microsoft (primary unless noted)**
- https://news.xbox.com/en-us/2025/11/14/building-a-trusted-gaming-future-how-security-powers-fair-play/ - Xbox Wire (2025-11-14): SB, TPM, VBS, remote attestation for anti-cheat.
- https://blogs.windows.com/windowsexperience/2025/11/14/help-game-developers-build-trusted-communities/ - Windows Experience blog companion post (general).
- https://techcommunity.microsoft.com/blog/windows-itpro-blog/a-verifiable-security-state-with-windows-baseline-protection/4572654 - Windows baseline protection (2026-11-17).
- https://www.windowslatest.com/2026/11/18/apps-could-soon-refuse-to-run-on-your-windows-11-pc-if-it-fails-microsofts-new-security-check-and-adobe-and-battle-net-are-already-on-board/ - (secondary) baseline protection details and criteria table.
- https://techcommunity.microsoft.com/blog/windows-itpro-blog/advancing-windows-driver-security-removing-trust-for-the-cross-signed-driver-pro/4504818 - kernel trust policy (April 2026).
- https://mc.merill.net/message/MC1465669 - (secondary mirror of Microsoft 365 Message Center) memory integrity auto-enable from Oct 2026.
- https://www.helpnetsecurity.com/2026/09/03/windows-memory-integrity-update/ - (secondary) memory integrity auto-enable, Microsoft quote.
- https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e - Secure Boot 2011 CA expiry dates and 2023 replacements.
- https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts - MAA TPM attestation incl. Linux IMA policy example.
- https://learn.microsoft.com/en-us/azure/attestation/claim-sets - MAA TPM claims (`aikValidated`, `secureBootEnabled`, `iommuEnabled`, `bootDebuggingDisabled`, `vbsEnabled`…).
- https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol - MAA TPM/VBS protocol (Windows APIs; v2 TCG/IMA logs).
- https://learn.microsoft.com/en-us/azure/attestation/azure-tpm-vbs-attestation-usage - MAA TPM endpoint setup.
- https://github.com/microsoft/Attestation-Client-Samples - Microsoft samples: AIK enrollment via Azure Certificate Services; vTPM cannot get AIK cert.

**Linux kernel (primary, mainline mirror)**
- https://raw.githubusercontent.com/torvalds/linux/master/include/linux/security.h - lockdown reasons (integrity vs confidentiality).
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/ABI/testing/ima_policy - IMA policy `func` values.
- https://raw.githubusercontent.com/torvalds/linux/master/Documentation/admin-guide/LSM/ipe.rst - IPE LSM admin guide.
- https://raw.githubusercontent.com/torvalds/linux/master/Makefile - mainline version on access date (7.4-rc5).

**Other secondary context**
- https://www.windowscentral.com/gaming/pc-gaming/steam-machine-anti-cheat-woes-will-it-ever-get-better - (secondary) Steam Machine and kernel anti-cheat overview.
- https://gameriv.com/call-of-dutys-new-ricochet-anti-cheat-update-targets-dma-cheats/ - (secondary) RICOCHET DMA ban wave and Wizard 1.3.0.
- https://www.gamingonlinux.com/2026/11/cachyos-november-2026-release-brings-support-for-easy-anti-cheat-linux-v2/ - (secondary) CachyOS EAC v2 kernel approach.
