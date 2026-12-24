# Game list, words for single games, and drives that do not answer (2026-12-24, E-962, E-963)

Two things that a search for edge cases had found: game libraries on drives that do not answer, and wrong or missing words for single games. **No game was run for this
record.** What is said about games comes from the sources below, not from TGOS.

## 1. A library on a drive that does not answer (E-962, UNIT)

[`a-mount-that-never-answers.py`](a-mount-that-never-answers.py) mounts a FUSE file system whose program never answers, in a mount namespace of its own, and makes up a home with Steam's own folder, a library on
that mount and a third library. [Its output](a-mount-that-never-answers.txt), on a virtual machine with Linux 6.18:

| | Before | Now |
|---|---|---|
| `tgos games` | nothing after 40 seconds, killed | the games of the two other libraries after 20 seconds, and "Couldn't read: ... its drive didn't answer within 20 s" |
| `ujust check-game-drives` | nothing after 40 seconds, killed | all three libraries after 10 seconds, the silent one with what to do |

A read that waits in the kernel cannot be stopped by the program that made it. So `tgos games` and the page Games read each library in a thread of its own and go on without the ones that are late, and the drive
check asks a process of its own. `tests/test_games_not_answering.py` and `tests/test_game_drives.py` have the other cases: a library that is not plugged in, one that may not be read, a list full of zeros after a
power cut, the paths that Steam's Flatpak writes.

**Not shown:** a failing disk, a real server, Windows, the page Games on a screen.

## 2. How the pages were read

- [`quote-check.py`](quote-check.py) fetches each page and looks for the quotation word for word: [`quote-check.txt`](quote-check.txt), 29 of 29 found.
- Rockstar's page closes the connection to that program. It was read with another one on the same day: "Steam Deck does not support BattlEye for GTA Online. You will be able to play GTAV Story Mode but unable to play GTA
  Online." and "BattlEye only needs to be active during online play sessions, such as when playing GTA Online." (last updated on 2025-06-17,
  <https://support.rockstargames.com/articles/1nenwhZlVrJY6CTFeSS2Fx/grand-theft-auto-online-battleye-faq>).
- [`valve/`](valve/): Valve's raw reports for the 14 new titles, by `bench/valve_compat.py`.
- [`steam-app-info.json`](steam-app-info.json): the Proton version that Valve chose for four games, from Steam's app information. It was read through <https://api.steamcmd.net>, a public mirror, not from Valve itself.
- [`steam-announcements.json`](steam-announcements.json): two posts by Embark, checked with `python3 bench/steam_news.py check`.
- Not read: ProtonDB and PCGamingWiki (their rules for programs refuse it), EA's own forum (403), the anti-cheat field of the age-gated Steam pages.

## 3. What changed in the list

| Title | Before | Now | Source |
|---|---|---|---|
| Grand Theft Auto V Enhanced | "Play it on Windows" | online play needs Windows, the story mode does not need BattlEye | Rockstar (above); GamingOnLinux: "Single Player Only" |
| Grand Theft Auto V Legacy | not on the list | the same | the same |
| Fortnite | no word about tournaments; named BattlEye too | "Epic doesn't let Linux PCs into tournaments."; Easy Anti-Cheat only | Epic, 2026-12-02; AreWeAntiCheatYet, 2024-06-11 ("Removed BattlEye") |
| Dead by Daylight | the same words for every store | the copy from Epic's store was last reported as broken | AreWeAntiCheatYet, entry of 2024-09-01. No newer report was found, for or against |
| THE FINALS | Denuvo Anti-Cheat and Easy Anti-Cheat | Denuvo Anti-Cheat and Anybrain | the Steam page; Embark, 2025-11-13. A player wrote on 2026-06-06 that the update of 2026-04-23 removed Easy Anti-Cheat. Two help pages of Embark (2026-02-16 and 2026-05-07) still name it, so that is likely, not certain |
| THE FINALS, The Crew Motorfest | no Proton version | Valve chose Proton Experimental | section 4 |
| Roblox | Wine only | Sober too, in the record | section 5 |
| 13 games of EA | not on the list | blocked, EA Javelin | section 6 |

`offline_play` stands at no other title. Looked at and left out: Le Mans Ultimate (its developer and players disagree), Escape from Tarkov, Rust, F1 25, Call of Duty and EA's games (no source, or the whole game needs the anti-cheat).

## 4. Proton versions

| Title | Valve's choice, with the day of its test | What else was read |
|---|---|---|
| THE FINALS | Proton Experimental, 2025-02-28 | Embark, 2025-07-24: "our required dependence on Proton Experimental"; GamingOnLinux's list (no date): "Currently it needs Proton Experimental" |
| The Crew Motorfest | Proton Experimental, 2025-10-08 | GamingOnLinux, 2025-11-05: "Valve have it set to Proton Experimental by default" |
| Space Marine 2 | Proton Experimental, 2025-02-05 | GamingOnLinux's list (no date) still says that Proton Experimental crashes it. That was so from about 2026-08-28; a guide in Steam's forum says it is repaired since 2026-09-21. Players still reported crashes during missions in November 2026, with every version of Valve's. **No advice is given** |
| ARC Raiders | the stable Proton, 2026-11-25 | GamingOnLinux's list (no date): Proton Experimental "appears to be needed right now". Valve's changes of Proton 11.0-2 have the repair of June 2026. **No advice is given** |

## 5. Roblox and Sober

- Sober's makers: "It's not supported by Roblox and may be discontinued at any time." (<https://sober.vinegarhq.org/>)
- Roblox, 2025-05-06: "While we don't officially support Linux, we want to be clear that we never intentionally seek to break it"
  (<https://devforum.roblox.com/t/an-update-on-automated-action-against-modified-clients/3640609>).
- Roblox's staff, 2026-11-09: "Sober pretends to be an Android device" (<https://devforum.roblox.com/t/improve-your-game-security-with-the-device-trust-api/4961129/60>). With the interface of that post a game's maker can refuse
  devices that do not pass a hardware check.

What follows from it is [D-482](../../docs/decisions.md#d-482).

## 6. EA's games with Javelin

Battlefield 1, Battlefield V, FIFA 23, EA SPORTS FC 24, FC 25 and FC 27 Lite, Madden NFL 24, 25 and 26, F1 24, EA SPORTS WRC, Plants vs. Zombies Garden Warfare 2 and Battle for Neighborville. With the ten that the list had, these are all that
GamingOnLinux names (22, read on 2026-12-24) and the demo FC 27 Lite. EA publishes no list; it wrote on 2026-09-10 that 20 titles are protected.

- The whole game needs it, not only online play. EA: "any game that uses EA Javelin anticheat protection won't be playable until you reinstall it"
  (<https://help.ea.com/en-ca/help/pc/ea-anticheat>). In Battlefield 1 and V players see "Wine, Proton, and Steam Deck are not supported by this application" when they start the campaign.
- EA's staff in Battlefield 6's forum on Steam, 2026-12-21: "I think it is unlikely we will see any support there any time soon, if ever."
  (<https://steamcommunity.com/app/2807960/discussions/0/743820756921689532/>); on 2026-12-18: "Sadly, there are no plans for Linux support at the moment." Its job listing still says "we are exploring SteamOS and other platforms".
- Without it: EA SPORTS PGA TOUR and Madden NFL 23 (no such field on Steam, and Valve rates both Playable).
- One site (caniplayonlinux.com, 2026-05-11) says that Battlefield 1 and V run. Valve's rating, both trackers and the dated reports of players contradict it.
