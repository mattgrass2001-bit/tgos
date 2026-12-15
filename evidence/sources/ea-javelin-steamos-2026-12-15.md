# EA Javelin and SteamOS: what EA's job listing says (read 2026-12-15)

Read on 2026-12-15 with a plain web fetch (no sign-in). The quotes are EA's words; everything under "Analysis" is ours.
Used by [docs/anti-cheat-trust-gap.md](../../docs/anti-cheat-trust-gap.md#ea-javelin).

## 1. EA's job listing "Sr Manager, Anti-Cheat Engineering" (primary)

URL: https://jobs.ea.com/en_US/careers/JobDetail/Sr-Manager-Anti-Cheat-Engineering/216759

The page shows no posting date, only a "© 2026" footer. Sentences that name platforms or platform security:

- Responsibilities: "Help take EA Javelin Anticheat to new platforms, including Windows on ARM64 and SteamOS."
- Role overview: "Windows on ARM64 work is underway, and we are exploring SteamOS and other platforms."
- Bonus qualifications: "Working knowledge of the Windows security model, including Secure Boot, HVCI and measured boot
  attestation" and "Experience with security on platforms beyond Windows on x64, such as ARM64, Linux and SteamOS, or
  mobile".

The page does not mention Proton or TPM. It names no requirements, no titles for SteamOS and no date.

## 2. Press coverage (secondary, context only)

- GamingOnLinux, 2026-12-07, "Electronic Arts (EA) are exploring bringing Javelin anticheat support to SteamOS":
  https://www.gamingonlinux.com/2026/12/electronic-arts-ea-are-exploring-bringing-javelin-anticheat-support-to-steamos/
  It links the listing above and says an earlier listing (March 2026) also mentioned Linux and Proton.
- TechPowerUp, 2026-12-07, "EA follows Epic Games with bid for Javelin anti-cheat on Linux":
  https://www.techpowerup.com/355562/ea-follows-epic-games-with-bid-for-javelin-anti-cheat-on-linux
  It quotes the listing's title list: Javelin "protects Battlefield 6, Apex Legends, EA Sports FC, F1 and other titles".

## 3. Analysis (ours, not EA's)

- A job listing is a plan to hire, not a product commitment. Until EA publishes requirements, the three Javelin titles
  in the game matrix stay `blocked_proprietary_os_dependency`.
- EA's stated reason for blocking Apex Legends on Linux in 2024 was that it could not tell a genuine Steam Deck from a
  cheat claiming to be one (requirements-matrix.md, EA-2). The listing asks, as a bonus, for knowledge of Windows's
  measured boot attestation. So we assume, without evidence, that a Javelin for SteamOS would need attested platform
  evidence of some kind. Whether EA would accept distributions other than SteamOS is unknown.

## 4. Other searches on 2026-12-15

Web searches (one search engine, the first page of results) for new public statements since the game matrix's review:
"Easy Anti-Cheat Linux v2 December 2026", "Fortnite Linux EAC v2 beta Bazzite news", "BattlEye Linux attestation 2026",
"Riot Vanguard Linux support December 2026", "EA Javelin anticheat Linux Steam Deck 2026", "Call of Duty RICOCHET TPM
Secure Boot Linux December 2026" and "FACEIT anti-cheat Linux 2026". Apart from the EA listing above, the results held
nothing newer than what `docs/game-compatibility-matrix.md` and `evidence/sources/epic-eac-linux-v2-beta-2026-12-03.md`
already record. GamingOnLinux's Fortnite beta article (2026-12-02, updated 2026-12-04) matches Epic's post as recorded
there: https://www.gamingonlinux.com/2026/12/fortnite-arrives-on-linux-in-beta-but-not-for-steamos-yet/
