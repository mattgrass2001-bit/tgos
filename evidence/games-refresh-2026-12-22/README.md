# Game list refresh of 2026-12-22 (E-300, E-301)

What was read on 2026-12-21 and 22 (UTC) to refresh and extend `data/games/games.yaml`, how it was read, and what it changed. Quotes are the
sources' words; everything else is ours. **No game was run for this record.** Every change is about what publishers, Valve and two trackers
say, not about TGOS (no PHYSICAL or VIRTUAL result here). The list has 124 titles now, 53 before. The decisions behind the new rules are
[D-150](../../docs/decisions.md#d-150) (titles that only SteamOS may run) and [D-151](../../docs/decisions.md#d-151) (what a title needs to be listed
with an open Linux path).

| Status | 2026-12-15 | 2026-12-22 |
|---|---|---|
| `fully_verified` | 1 | 1 (Fortnite, E-122; nothing new was played) |
| `platform_requirements_satisfied` | 30 | 71 |
| `pending_publisher_authorization` | 7 | 22, of them 4 that only SteamOS may run |
| `blocked_proprietary_os_dependency` | 13 | 21 |
| `not_tested` | 2 | 9 |

## How the pages were read

- **Valve's compatibility reports:** 118 raw reports in [`valve/`](valve/), saved with `bench/valve_compat.py` (Steam's hosts answered the cloud machine this
  time): all 117 titles of the list that have a Steam app of their own to rate, and the app that the Call of Duty titles share (1938090). Each file holds Valve's raw answer, the
  Steam page's anti-cheat disclosure and the time of the fetch. For an age-gated page the tool could read no disclosure; the entry says so.
- **Announcements on Steam:** read with the new `bench/steam_news.py`, which asks Steam's news interface for a title's posts and searches them
  for Linux, Proton, Steam Deck, anti-cheat, Secure Boot and TPM. The posts that the list quotes are in
  [`steam-announcements.json`](steam-announcements.json) with their address, date and quotes. `python3 bench/steam_news.py check` fetches the
  posts again and looks for every quote word for word: [`quote-check.txt`](quote-check.txt) (58 quotes in 38 posts, all found).
- **AreWeAntiCheatYet** (community list): cloned with git, head `5e711e4ef336cbad6b03d25913aa0213db515461` (2026-12-17). Its `games.json` is the same
  file as on 2026-12-15 (1167 entries, sha256 `0814988b...`).
- **GamingOnLinux's anti-cheat page** (a news site's list, <https://www.gamingonlinux.com/anticheat/>): 296 titles, page of 2026-12-21, sha256 in
  the comparison's output. It is newer than AreWeAntiCheatYet for most titles (many of its rows changed in December 2026). The page is not
  copied here.
- **Publisher and press pages:** listed in section 4; each quotation in the list was looked up in the page's text by a script on the day.

Nothing of these pages was run. No account was used.

## 1. The list against the two trackers

[`tracker-compare.py`](tracker-compare.py) matches every title with both trackers and prints where they contradict its status:
[`tracker-compare.txt`](tracker-compare.txt). It also checks each sentence of the list that says what a tracker says. (It found three wrong ones
before the review, matched through an empty Steam number: Genshin Impact, Teamfight Tactics and Predecessor.) Every title is in at least
one of the two. 107 agree, 9 are `not_tested`, and 8 contradict:

| Title | Our status | The contradiction | Why the status stands |
|---|---|---|---|
| FOR HONOR | pending | AreWeAntiCheatYet: Supported (2024) | Ubisoft closed it on 2026-09-10 (`UBI-2`); GamingOnLinux: Broken |
| Space Marine 2 | satisfied | AreWeAntiCheatYet: Broken (2024-10-05) | the publisher's hotfix 3.1 of 2024-10-08 "Fixed launch issue on Linux and Steam Deck"; Valve and GamingOnLinux agree |
| Starship Troopers: Extermination | satisfied | AreWeAntiCheatYet: Broken (2024-10-07) | the entry is from the week of the release; Valve: Playable on SteamOS (2026-12-21); GamingOnLinux: Works |
| SCUM | satisfied | AreWeAntiCheatYet: Broken (2024) | the developer on 2026-11-11: "Joining multiplayer servers through Proton is now officially supported on Linux devices, including Steam Deck and Steam Machine." |
| Conan Exiles Enhanced | satisfied | AreWeAntiCheatYet: Broken (2024) | that entry is for the game before the Enhanced version; Valve and GamingOnLinux agree |
| Pax Dei | pending | AreWeAntiCheatYet: Running (2025) | Valve's token `UnsupportedAntiCheatConfiguration` and GamingOnLinux: Broken are newer |
| Wuthering Waves, NTE: Neverness to Everness | pending (SteamOS only) | both trackers: works | they count a start with a setting or a modified Proton; with Valve's Proton it did not start on other Linux systems (section 3) |

## 2. What changed for titles already listed

- **Delta Force and MapleStory: blocked → pending.** The list had them as blocked because it took Anti-Cheat Expert (ACE) and Nexon Game Security
  (NGS) for Windows-only. Both run under Proton in other titles: ACE in the four titles of section 3, NGS in The First Descendant and
  Blue Archive (Valve: Playable and Verified). So the publishers decide, not the makers. Delta Force's director wrote in April 2025 that "support for Linux Desktop
  is not part of our agenda in the future" (quoted by GamingOnLinux). Neither title opened: both are still not playable on TGOS. `tgos games` now says "No Linux path yet" for them, before "Needs Windows".
- **HELLDIVERS 2: nProtect GameGuard → Easy Anti-Cheat** since 2026-10-20 (Arrowhead: "Transitioning from GameGuard to Easy Anti-Cheat today, October 20th").
- **ARC Raiders: Easy Anti-Cheat → Denuvo Anti-Cheat** (Embark's own posts); Valve's Steam Deck rating went from Verified to Playable.
- **Rust:** two new statements. Servers of Facepunch's update SHIPSHAPE (2026-03-05) can require Secure Boot and a TPM 2.0; on 2026-10-01 (LIVESTOCK) it wrote that requiring them on every server is its goal. Still
  closed on Linux.
- **Rainbow Six Siege X:** Ubisoft's Legend Division needs Secure Boot (one more statement).
- **THE FINALS** (a test of the anti-cheat Elytra), **Dead by Daylight** (a Denuvo Anti-Cheat trial), **Marvel Rivals** (patch notes that name Bazzite), **Squad** (Offworld on Linux),
  **Escape from Tarkov**, **PUBG** and **Call of Duty: Black Ops 7:** newer statements added to the text. No status changed.
- Valve's rating of every title was read again. Only ARC Raiders' changed.

## 3. Only on Valve's SteamOS

Four new titles use ACE and let in Valve's SteamOS only: Mecha BREAK, Infinity Nikki, Wuthering Waves and NTE: Neverness to Everness. GamingOnLinux tested the
first three on a Steam Deck and on desktop Linux. It tested NTE on desktop Linux only (Fedora), where it was refused; that NTE runs on SteamOS is Valve's rating
and nobody's test that we know of (dates and links in the list, field `steamos_only`). Players get past it with a variable that names the system
SteamOS, or a modified Proton that sets it. **TGOS does not do that, and its tools do not suggest it** (ground rule 1, D-150): the anti-cheat would
be told something false about the PC. The titles stay `pending_publisher_authorization`.

## 4. Titles added

71 titles; the texts, sources and dates are in the [matrix](../../docs/game-compatibility-matrix.md).

- **Open Linux path (41):** NBA 2K27, Halo: The Master Chief Collection, Gears of War: Reloaded, Space Marine 2, Darktide, The Outlast Trials, Killing Floor 3,
  Insurgency: Sandstorm, Gray Zone Warfare, REMATCH, Hell Let Loose: Vietnam, World of Tanks: HEAT, Off The Grid, Predecessor, Chivalry 2, BattleBit Remastered, Bodycam,
  Starship Troopers: Extermination, Broken Arrow, Throne and Liberty, The First Descendant, 7 Days to Die, SCUM, ARK: Survival Ascended, Conan Exiles Enhanced, Enlisted,
  Mount & Blade II: Bannerlord, PlanetSide 2, Riders Republic, The Crew Motorfest, Skull and Bones, SAND: Raiders of Sophie, Active Matter, Crossout, Albion Online,
  Dark and Darker, Zenless Zone Zero, Blue Archive, eFootball, Team Fortress 2, Left 4 Dead 2.
- **Waiting for the publisher (13):** Arena Breakout: Infinite, MARVEL Tōkon: Fighting Souls, HUNGER, Pax Dei, Le Mans Ultimate, STALZONE, The Crew 2, Deadside,
  DUCKSIDE, and the four of section 3.
- **Blocked (10):** EA SPORTS FC 27, Madden NFL 27, College Football 27, F1 25, skate., Battlefield 2042, Battlefield REDSEC (all EA Javelin), Call of Duty: Black Ops 6 (RICOCHET),
  Teamfight Tactics (Vanguard), WARDOGS (Elytra: no Linux part is published; the developer says it is working on Linux).
- **No claim (7):** Warhammer: Vermintide 2, Strinova, Once Human, FragPunk, Mortal Online 2, iRacing, Genshin Impact. Their sources contradict each other, or only trackers speak.

Throne and Liberty was left out on 2026-12-15 because its Steam page discloses a kernel-level anti-cheat. That was too strict: Valve's page
discloses the Windows component, and Easy Anti-Cheat and BattlEye titles with a working Linux path carry the same line (D-151).

Pages other than Steam's and the trackers':

| Page | Used for |
|---|---|
| [GamingOnLinux, 2026-06, ARC Raiders and Proton Hotfix](https://www.gamingonlinux.com/2026/06/valve-update-proton-hotfix-for-arc-raiders-compatibility-on-linux-steamos/) | ARC Raiders |
| [GamingOnLinux, 2025-04, Delta Force and desktop Linux](https://www.gamingonlinux.com/2025/04/delta-force-devs-say-desktop-linux-support-is-not-part-of-our-agenda-in-the-future) | Delta Force |
| [GamingOnLinux, 2026-07, Marvel Rivals and Proton Hotfix](https://www.gamingonlinux.com/2026/07/valve-fix-up-marvel-rivals-on-steamos-linux-with-proton-hotfix/) | Marvel Rivals |
| [GamingOnLinux, 2023-04, Halo: The Master Chief Collection](https://www.gamingonlinux.com/2023/04/halo-the-master-chief-collection-gets-steam-deck-support/) | Halo: MCC |
| [GamingOnLinux, 2026-06, Zenless Zone Zero](https://www.gamingonlinux.com/2026/06/zenless-zone-zero-has-arrived-on-steam-and-works-on-linux-steamos/) | Zenless Zone Zero |
| [GamingOnLinux, 2026-07, MARVEL Tōkon](https://www.gamingonlinux.com/2026/07/marvel-tokon-fighting-souls-appears-to-block-steamos-linux/) | MARVEL Tōkon |
| [Mecha BREAK, 2025-07](https://www.gamingonlinux.com/2025/07/mecha-break-is-out-now-on-steam-works-on-steam-deck-but-blocks-desktop-linux/), [Infinity Nikki, 2025-04](https://www.gamingonlinux.com/2025/04/infinity-nikki-on-steam-works-on-steam-deck-but-the-situation-is-odd-and-anti-cheat-blocks-desktop-linux/), [Wuthering Waves, 2025-07](https://www.gamingonlinux.com/2025/07/wuthering-waves-now-steam-deck-playable-and-works-on-desktop-linux-with-one-tweak/) and [2026-11](https://www.gamingonlinux.com/2026/11/wuthering-waves-fixes-for-steamos-linux-in-the-new-dwproton-11-0-17-release/), [NTE, 2026-07](https://www.gamingonlinux.com/2026/07/nte-neverness-to-everness-released-on-steam-works-on-steamos-linux-with-a-workaround/) | section 3 |
| [WARDOGS, a developer's answer in the Steam forum](https://steamcommunity.com/app/1867240/discussions/0/588436698284962639/) | WARDOGS |
| [EA, Javelin 2026 update](https://www.ea.com/news/ea-javelin-anticheat-2026-update), [REDSEC's system requirements](https://www.ea.com/games/battlefield/redsec/system-requirements), [EA's job listing](https://jobs.ea.com/en_US/careers/JobDetail/Sr-Manager-Anti-Cheat-Engineering/216759) | the EA titles |
| [Activision, RICOCHET overview](https://support.activision.com/articles/ricochet-overview) | Black Ops 6 |
| [Riot, Vanguard FAQ](https://support.riotgames.com/en-us/league-of-legends/performance/riot-vanguard-faq-league-of-legends), [TFT's system requirements](https://support.riotgames.com/en-us/tft/performance/tft-minimum-and-recommended-pc-specs) | Teamfight Tactics |

Considered and left out: Forza Horizon 6, Splitgate, New World, SMITE (the first game), Ashes of Creation, EVE Vanguard, Star Citizen, Fall Guys, PSO2 New Genesis,
2XKO and Highguard. Some closed or are closing, some are in tests, some are covered by a newer title, and for some no anti-cheat could be named from a source.
2XKO dropped Vanguard with patch 1.3.3b (2026-11-12), so it no longer belongs in a list of anti-cheat titles.

## 5. Statements on Secure Boot, a TPM or attestation

15 titles and 18 statements now (11 and 12 on 2026-12-15): Rust (2), Rainbow Six Siege X (one more), Dark and Darker (IRONMACE, 2026-04-28), Battlefield 2042 and Battlefield REDSEC. All
six new ones ask it of Windows PCs. The rendered list is in the
[matrix](../../docs/game-compatibility-matrix.md#where-a-publisher-names-secure-boot-tpm-or-attestation).

## 6. The tools (E-301)

- `tgos games --find TITLE` answers for one title of the list, installed or not (exit code 0 found, 1 not in the list); `--json` works with it. It searches
  titles, publishers, anti-cheats and the new field `aliases`, the short names players use ("GTA V", "CS2", "LoL").
- `tgos games` and the dashboard say "SteamOS only" for the titles of section 3, and that TGOS does not say it is SteamOS.
- `bench/gen_game_matrix.py` refuses a list whose `valve` field differs from the newest saved raw report, an open Linux path for a Steam title that Valve's newest
  report calls Unsupported or Unknown on SteamOS, sources that name another Steam app than the entry, a malformed `steamos_only` or `aliases`, and an unknown field.
- `bench/valve_compat.py --games data/games/games.yaml` fetches every listed title. `bench/steam_news.py` is new (scan and check).

The next refresh: `valve_compat.py --games`, `steam_news.py scan --games`, `tracker-compare.py`, then `gen_game_matrix.py`. The commands are in
[build-and-test.md](../../docs/build-and-test.md).

## 7. Review and tests

- [review-REPORT.md](review-REPORT.md): an independent review, and what was done about each finding.
- [tests-on-old-code.txt](tests-on-old-code.txt): the new tests on the code before the change.
