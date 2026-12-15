# Game list refresh of 2026-12-15 (E-107)

What was read on 2026-12-15 to refresh `data/games/games.yaml`, how it was read, and what it changed. Quotes are the
sources' words; everything else is ours. No game was run for this record: every change is about what publishers,
Valve and AreWeAntiCheatYet say, not about TGOS (no PHYSICAL or VIRTUAL result here).

## How the pages were read

- **AreWeAntiCheatYet** (community list): the repository was cloned with git. `git ls-remote` gave the head
  `4e999a073a4da561b3aebfc68259fc08ed39ae08` (2026-12-03), the newest on 2026-12-15. Its `games.json` has 1167 entries,
  sha256 `0814988b0dee11b00525814cea2fd75be5e61f425834822b688b75f5711ac5ad`. The copy read for the matrix on 2026-12-02,
  [`evidence/M7/sources/awacy-games.json`](../M7/sources/awacy-games.json) (sha256 `0efecbb1...`), is the file of
  commit `6c26305ef` (2026-10-24). Between the two, only Fortnite's lines changed:
  [awacy-diff-since-2026-12-02.txt](awacy-diff-since-2026-12-02.txt).
- **Publisher and vendor pages, and Valve's compatibility reports:** read with a web-fetch tool that returns a summary of
  the page and short quotes, not the raw page. Some answers came from the tool's stored copy and carry its date; those
  dates are given below. The cloud machine's network refuses `store.steampowered.com`, so Valve's raw JSON could not be
  saved as `bench/valve_compat.py` does; for the six new titles without a saved report, the categories below are as the
  tool gave them on 2026-12-15 (the tool's own fetch, which the machine's network rule does not cover), and they cannot be
  checked again from the repository. Valve's ratings of the 45 titles already listed were **not** read again; their dates stay as before.

## 1. AreWeAntiCheatYet against the list

[awacy-compare.py](awacy-compare.py) compares the statuses for contradictions only (AreWeAntiCheatYet says whether a
title runs on Linux; it says nothing about platform security). Output: [awacy-compare.txt](awacy-compare.txt).

- 51 of 53 titles agree.
- **For Honor contradicts:** AreWeAntiCheatYet still says Supported (entry last changed 2024-01-19). The list keeps
  `pending_publisher_authorization`, because Ubisoft blocked For Honor on Linux from 2026-09-10
  ([requirements-matrix.md](../../docs/requirements-matrix.md) `UBI-2`). The community entry is out of date.
- **Call of Duty: Modern Warfare 4** is not in AreWeAntiCheatYet.

## 2. Publisher statements read again

| Page | Its date | What it says (quotes) | Stored copy of |
|---|---|---|---|
| [Riot, "Vanguard x LoL" dev blog](https://www.leagueoflegends.com/en-us/news/dev/dev-vanguard-x-lol/) | 2024-04-11 | "Linux does not currently afford us sufficient ability to attest boot state or kernel modules, and the difficulty in securing it is only compounded by all the frustrating differences between distributions." | 2026-12-14 |
| [VALORANT patch notes 13.11](https://playvalorant.com/en-us/news/game-updates/valorant-patch-notes-13-11/) | 2026-12-01 | "(PC only) On December 11th, we're requiring all Ascendant and above players to have TPM and Secureboot enabled."; "TPM and Secureboot are already required for players on Windows 11"; "Throughout 2027, these requirements will be expanded to more ranks". Vanguard is not named. | 2026-12-15 |
| [FACEIT, known issues with anti-cheat requirements](https://support.faceit.com/hc/en-us/articles/22851956652956-Known-issues-with-Anti-Cheat-Requirements) | published 2025-10-09, updated 2025-12-22 | "From November 25th 2025, TPM 2.0 being enabled will be mandatory for all players wanting to play on FACEIT."; Secure Boot "will be required to be enabled for all players from 25th of November 2025 onwards"; "Together, Secure Boot and TPM 2.0 can create a verifiable report that guarantees your PC started up". Linux is not mentioned. | 2026-12-14 |
| [Activision, TPM and Secure Boot](https://support.activision.com/articles/trusted-platform-module-and-secure-boot) | page shows 12/08/26 | Modern Warfare 4 and Warzone: "Both TPM 2.0 and Secure Boot are required to play", otherwise players "will be restricted from playing any online game mode". Black Ops 7: the same sentence; otherwise "restricted from accessing certain game modes (including Ranked Play)". Windows 10 22H2 or later, or Windows 11. This page names the local Secure Attestation Wizard, not remote attestation. | 2026-12-14 |
| [Call of Duty blog, RICOCHET Season 04](https://www.callofduty.com/blog/2026/06/call-of-duty-black-ops-7-warzone-ricochet-anti-cheat-season-04) | 2026-06-04 | "RICOCHET Anti-Cheat uses Remote Attestation to help verify important PC security settings directly with Microsoft"; "IMPORTANT: Players who fail Microsoft Azure Attestation (MAA) checks will be placed into a separate matchmaking pool." Linux is not mentioned. | 2026-12-14 |
| [EA, Battlefield 6 Secure Boot information](https://www.ea.com/games/battlefield/battlefield-6/news/secure-boot-information) | 2025-08-04 | "Secure Boot is a requirement to play Battlefield 6 on PC"; it allows "related dependent security features like TPM"; "Virtual Machines and Emulation" among the cheating targeted. Linux is not mentioned. | none given |
| [PC Gamer on Apex Legends and Linux](https://www.pcgamer.com/games/battle-royale/apex-legends-ditches-steam-deck-support-ea-says-linux-is-a-path-for-a-variety-of-impactful-exploits-and-cheats/) (quoting EA's Apex anti-cheat team) | 2024-10-31 | "There is currently no reliable way for us to differentiate a legitimate Steam Deck from a malicious cheat" "claiming to be a Steam Deck (via Linux)"; "The openness of the Linux operating systems makes it an attractive one for cheaters and cheat developers." | 2026-10-06 |
| [Ubisoft, player protection in Year 11](https://www.ubisoft.com/en-us/game/rainbow-six/siege/news-updates/7czNpwEkWYwtxFclCtso1F/player-protection-in-year-11) | 2026-01-30 | "the R6 ShieldGuard Secure Platform, a new layer of protection built around Secure Boot technology"; "It will first be deployed in Top of the Ladder". TPM, attestation and Linux are not mentioned. | 2026-12-14 |
| [Delta Force, Security Brief Vol. 3](https://deltaforce.garena.com/en/news/announcement/CYM3EF) | 2025-12-19 | Our summary: ACE checks only whether TPM 2.0 is on and whether Secure Boot is on, once when the player enters the Game Lobby, keeps that status for one week for Player Support, then deletes it. Quote: "We do not check your personal files." Linux, VMs and the Steam Deck are not mentioned. | none given |
| [PC Gamer on Rust and Linux](https://www.pcgamer.com/games/survival-crafting/rust-developer-has-no-plans-for-linux-or-proton-support-says-games-that-support-them-are-not-serious-about-anti-cheat) (quoting Facepunch's COO on Reddit) | 2025-11-20 | "There are no plans to support Proton or Linux"; "It's a vector for cheat developers"; "poorly maintained by both us and EAC due to the low user base"; "if a game supports Proton or Linux, they're not serious about anti-cheat." Secure Boot, TPM and attestation are not mentioned. | 2026-10-15 |
| [Rocket League news](https://www.rocketleague.com/news/easy-anti-cheat-comes-to-rocket-league-on-pc-today?lang=en) | 2026-04-28 | "Epic Online Services' Easy Anti-Cheat (EAC) is required for online play on PC starting today."; "Steam Deck and Linux are also supported, so you can keep playing on your preferred hardware." | none given |

Read during the review (section 5): [GamingOnLinux, 2022-10-07](https://www.gamingonlinux.com/2022/10/facepunch-put-out-a-fresh-statement-on-rust-for-steam-deck-linux/)
for Rust ("Don't expect to see Proton support in the near future, but we hope to have it enabled someday."), Blizzard's
forum for Overwatch and Ubisoft's Steam update for The Division 2 (both in section 3).

Epic's post of 2026-10-14 (`introducing-easy-anti-cheat-linux-v2`) could not be fetched (the site refused the tool).
Fortnite's statement in the list is therefore our summary of requirements 2 and 3 as recorded in
[requirements-matrix.md](../../docs/requirements-matrix.md) `EAC-2` and `EAC-3`, and of Epic's player guide as read on
2026-12-03 ([record](../sources/epic-eac-linux-v2-beta-2026-12-03.md)).

## 3. Titles added

Valve's categories: Steam Deck / SteamOS / Steam Machine; 3 Verified, 2 Playable, 1 Unsupported.

| Title (Steam app) | Anti-cheat | Valve, as read | Read from | Linux path's primary source |
|---|---|---|---|---|
| Rocket League (252950) | EAC | 3 / 2 / 3; no anti-cheat token. Steam Frame 1 with `UnsupportedAntiCheatConfiguration` | the tool, no stored-copy date | Psyonix, 2026-04-28 (above) |
| ARC Raiders (1808500) | EAC | 3 / 2 / 3; no anti-cheat token | the tool's stored copy of 2026-10-01 | Valve's rating only |
| Sea of Thieves (1172620) | EAC | 3 / 2 / 3; no anti-cheat token. Steam Frame 1 with `UnsupportedAntiCheatConfiguration` | the tool, no stored-copy date | Valve's rating only |
| Squad (393380) | EAC, VAC | 2 / 2 / 2; no anti-cheat token | the tool, no stored-copy date | Valve's rating only |
| Hell Let Loose (686810) | EAC | 2 / 2 / 2; no anti-cheat token | the tool, no stored-copy date | Valve's rating only |
| Tom Clancy's The Division 2 (2221490) | EAC | 2 / 2 / 2 | the tool's stored copy of 2026-09-24 | Valve's rating. [Ubisoft's Steam update of 2023-01-18](https://steamcommunity.com/games/2221490/announcements/detail/3632750190483497137), which AreWeAntiCheatYet links as "Added Proton EAC Support", says only "Fixed an issue that caused the game to be unable to boot on Steam Deck" |
| NARAKA: BLADEPOINT (1203220) | NetEase's (AreWeAntiCheatYet: "NEAC Protect") | Playable on all three | the raw report saved on 2026-12-03, [valve-1203220.json](../M7/sources/valve/valve-1203220.json) | Valve's rating only |
| Overwatch (2357570; formerly Overwatch 2) | Blizzard's own (AreWeAntiCheatYet: "Warden") | Playable on all three | the raw report saved on 2026-12-03, [valve-2357570.json](../M7/sources/valve/valve-2357570.json) | Valve's rating. A [forum answer of 2018-04-20](https://us.forums.blizzard.com/en/overwatch/en/overwatch/t/can-we-get-banned-for-playing-on-linux/70929/4) by a poster who wrote "We at Blizzard can't support it directly" (not marked as staff): "playing on Linux or even a Mac while on an emulated Windows environment is not bannable" |

All eight are `platform_requirements_satisfied` with the `proton-runtime` profile: a Linux path is open and it publishes
no platform requirements. None was run on TGOS. As for the titles already listed, the status says nothing about TGOS's
protections. Steam Frame ratings are about Valve's Arm headset and are left out of the list.

Considered and left out:

- **Highguard** (Wildlight, Steam app 4128260): its support page said Secure Boot and TPM 2.0 are required on PC
  (PC Gamer, 2026-01-23), but the game's servers closed on 2026-03-12
  ([Game Informer, 2026-03-03](https://gameinformer.com/2026/03/03/highguard-is-shutting-down-for-good-next-week)).
- **Throne and Liberty** (2429640): Valve rated it Playable on 2026-12-03, but its Steam page discloses a kernel-level
  "Anti-Cheat Solution" ([valve-2429640.json](../M7/sources/valve/valve-2429640.json)). A kernel-level anti-cheat has no
  Linux part, so the two disagree and were not reconciled. NARAKA and Overwatch were added because their Steam pages
  disclosed no anti-cheat on 2026-12-03; their anti-cheats' names come only from AreWeAntiCheatYet.
- **Genshin Impact** (not on Steam), **Deadlock** (closed testing), **Fall Guys** (EAC) and **Warframe** (its own
  anti-cheat): not checked further.

## 4. Statements that name Secure Boot, a TPM or attestation

The new optional field `trust_signals` holds them (11 titles, 12 statements). The rendered list is in
[game-compatibility-matrix.md](../../docs/game-compatibility-matrix.md#where-a-publisher-names-secure-boot-tpm-or-attestation).

- **Says Linux lacks it (3):** VALORANT and League of Legends (Riot, 2024), Apex Legends (EA, 2024). Riot names
  attestation of the boot state and of kernel modules. EA names none of Secure Boot, TPM or attestation; it says it
  cannot tell a real Steam Deck from a cheat that claims to be one, and reading that as a missing proof of the platform
  is ours (the entry says so). TGOS's Protected Gaming Mode is built to give such a proof (measured boot, a TPM quote,
  Secure Boot), but no publisher's verifier checks a TGOS PC, and TGOS does not attest which kernel modules were loaded
  (`VAN-1`, `TGOS-IMA-1`).
- **Requires it on Windows (8 statements):** Battlefield 6, Call of Duty Black Ops 7, Modern Warfare 4 and Warzone,
  Counter-Strike 2 on FACEIT, Delta Force, Rainbow Six Siege X, VALORANT.
- **Requires it on Linux (1):** Fortnite (EAC Linux v2).
- **Not flagged:** Rust. Facepunch's reason is cheating through Linux and Proton in general; it names no proof that is
  missing.

## 5. Independent review

A reviewer who did not write the change checked the quotes against the sources, the new titles, the code and this
record: [review-REPORT.md](review-REPORT.md). Its findings and what was done about them are at the end of that file.

## 6. Tests

- [tests-on-old-code.txt](tests-on-old-code.txt): the new tests and the new list on the code before the change
  (origin/dev `4a2e916`): 21 fail, among them every new `trust_signals` validation case and the check that every
  anti-cheat of the list has a name (`blizzard-warden`).
