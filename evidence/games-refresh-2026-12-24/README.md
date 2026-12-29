# Game list, words for single games, and drives that do not answer (2026-12-24, E-962, E-963)

Two things that a search for edge cases had found: game libraries on drives that do not answer, and wrong or missing words for single games. **No game was run for this
record.** What is said about games comes from the sources below, not from TGOS.

## 1. A library on a drive that does not answer (E-962, UNIT)

[`a-mount-that-never-answers.py`](a-mount-that-never-answers.py) mounts a FUSE file system that never answers, in a mount namespace of its own, and makes up a home around it. It has two states, because the kernel
treats them differently: in "never" a read waits but the reading program can still be killed; in "taken" the file system's program takes each question and does not answer it, as `sshfs` does when its server is gone,
and not even SIGKILL ends the read. The silent mount is a library beside two others, or it holds Steam's own folder. [Its output](a-mount-that-never-answers.txt), on a virtual machine with Linux 6.18:

| | Before | Now |
|---|---|---|
| `tgos games`, a library is silent | nothing after 60 seconds | the games of the two other libraries after 20 seconds, and "Couldn't read: ... its drive didn't answer within 20 s" |
| `tgos games`, Steam's own folder is silent | nothing after 60 seconds | after 45 seconds it says that the lists couldn't be read in time |
| `ujust check-game-drives`, a library is silent | nothing after 60 seconds | all three libraries after 10 seconds, the silent one with what to do |
| `ujust check-game-drives`, Steam's own folder is silent | nothing after 60 seconds | after 10 seconds it names the folder |

"Now" is the same in both states, and "before" could not even be killed in the state "taken". A read that waits in the kernel cannot be stopped by the program that made it, and a program with a thread in such a read
cannot end. So `tgos games`, the page Games and the drive check read in a process of its own, which is left behind if a drive holds it, and go on without the folders that are late. The dashboard reads beside its window,
shows after 3 seconds what is there, and looks once more when the disk has answered, for as long as `tgos games` does; as long as it does not answer, no second reading asks it. Games that the page had shown stay on it, with a word that they are from before. `tests/test_games_not_answering.py` and `tests/test_game_drives.py` have the other cases: a
library that is not plugged in, one that may not be read, a list full of zeros after a power loss, the paths that Steam's Flatpak writes, a disk that needs longer than the page waits.

**A drive after an error.** ext4 takes no changes anymore once it has found an error. On Linux 6.18 the table of mounts then still says `rw`, and `emergency_ro` stands at its end, so the check called such a drive healthy.
[`a-drive-after-an-error.txt`](a-drive-after-an-error.txt): a loop image, the kernel's own `trigger_fs_error`, a write that is refused, and what the check says now.

**Not shown:** a failing disk, a real server, Windows, the page Games on a screen. **Left:** `tgos why` and the notice about a closed game still read Steam's lists without a limit, so they wait for such a drive.

## 2. How the pages were read

- [`quote-check.py`](quote-check.py) fetches each page and looks for the quotation word for word: [`quote-check.txt`](quote-check.txt), 34 of 34 found.
- Rockstar's own page does not answer programs. Its words are taken from GamingOnLinux, which quotes them: "Steam Deck does not support BattlEye for GTA Online. You will be able to play GTAV Story Mode but unable to play GTA
  Online. Note: GTAV and GTA Online are not officially supported on Steam Deck" (2024-09-17,
  <https://www.gamingonlinux.com/2024/09/grand-theft-auto-v-gets-battleye-anti-cheat-breaks-online-play-on-steam-deck-linux>).
- Epic's help page about Performance Mode was read once, on 2026-12-24, and then refused `quote-check.py` (403): "We're investigating an issue with Performance Mode on Linux causing Fortnite to crash". It names an error window,
  "Application Hang Detected", and a way around it: to start the launcher with `VKD3D_DISABLE_EXTENSIONS=VK_NV_raw_access_chains`, which switches off an extension that only NVIDIA's driver has. It names no card. A player
  with an NVIDIA card reports that this helped (2026-12-12, <https://universal-blue.discourse.group/t/fixing-fortnite-performance-mode-crashes/12839>).
- [`valve/`](valve/): Valve's raw reports for the 14 new titles, by `bench/valve_compat.py`.
- [`steam-app-info.json`](steam-app-info.json): the Proton version that Valve chose for four games, from Steam's app information. It was read through <https://api.steamcmd.net>, a public mirror, not from Valve itself.
- [`steam-announcements.json`](steam-announcements.json): two posts by Embark, checked with `python3 bench/steam_news.py check`.
- Not read: ProtonDB and PCGamingWiki (their rules for programs refuse it), EA's own forum (403), the anti-cheat field of the age-gated Steam pages.

## 3. What changed in the list

| Title | Before | Now | Source |
|---|---|---|---|
| Grand Theft Auto V Enhanced | "Play it on Windows" | online play needs Windows, the story mode does not need BattlEye | Rockstar, by GamingOnLinux (above); GamingOnLinux's list: "Single Player Only" |
| Grand Theft Auto V Legacy | not on the list | the same | the same |
| Fortnite | no word about tournaments; named BattlEye too | "Epic doesn't let Linux PCs into tournaments."; Easy Anti-Cheat only | Epic, 2026-12-02; AreWeAntiCheatYet, 2024-06-11 ("Removed BattlEye") |
| Dead by Daylight | the same words for every store | "In September 2024, the copy from the Epic Games Store was reported as broken on Linux. Play the Steam copy." | AreWeAntiCheatYet, entry of 2024-09-01. No newer report was found, for or against |
| Fortnite | no word about Performance Mode | "Epic is looking into crashes and freezes of Performance Mode on Linux. The rendering mode DirectX 12 doesn't use it." | Epic's help page (above). DirectX 12 is the other rendering mode, so the fault does not apply to it; nobody tried it for this record |
| Counter-Strike 2 | no word about Proton | "Play its Linux version: with Proton, Valve's anti-cheat may ban the account." | Bazzite's handbook: "You may get VAC-banned for running CS2 through Proton" (<https://docs.bazzite.gg/Gaming/Common_gaming_issues/>). No statement by Valve was found |
| Rocket League | "That's known about the Steam version of the game" for the copy from Epic's store | GamingOnLinux played that copy online on Linux | GamingOnLinux, 2026-04-28 |
| Space Marine 2 | no word about crashes | "Players report that it crashes during missions on Linux, with any settings." | a player's guide in Steam's forum, last checked by its author on 2026-09-29 (section 4) |
| ARC Raiders | Denuvo Anti-Cheat | Denuvo Anti-Cheat and Anybrain | Embark, 2026-09-30: "In addition to kernel-level protection from Denuvo and detections from Anybrain" |
| THE FINALS | Denuvo Anti-Cheat and Easy Anti-Cheat | Denuvo Anti-Cheat and Anybrain | the Steam page; Embark, 2025-11-13. A player wrote on 2026-06-06 that the update of 2026-04-23 removed Easy Anti-Cheat ([Proton issue 7317](https://protonscr.com/issue/ValveSoftware/Proton/7317), a mirror). That is likely, not certain: two help pages of Embark still name it ([2026-02-16](https://id.embark.games/the-finals/support/faq/78-system-integrity-violation), [2026-05-07](https://id.embark.games/the-finals/support/faq/26-troubleshooting-launch-or-loading-issues---pc)), and a player on Linux speaks of "the EAC splash screen" on 2026-12-17 (<https://steamcommunity.com/app/2073850/discussions/0/694280898547377682/>). `tgos why` therefore goes by the files in the game's folder |
| THE FINALS, The Crew Motorfest | no Proton version | Valve chose Proton Experimental | section 4 |
| Roblox | Wine only | Sober too, in the record | section 5 |
| 13 games of EA | not on the list | blocked, EA Javelin | section 6 |

`offline_play` stands at no other title. Looked at and left out: Le Mans Ultimate (its developer and players disagree), Escape from Tarkov, Rust, F1 25, Call of Duty and EA's games (no source, or the whole game needs the anti-cheat).

## 4. Proton versions

| Title | Valve's choice, with the day of its test | What else was read |
|---|---|---|
| THE FINALS | Proton Experimental, 2025-02-28 | Embark, 2025-07-24: "our required dependence on Proton Experimental"; GamingOnLinux's list (no date): "Currently it needs Proton Experimental" |
| The Crew Motorfest | Proton Experimental, 2025-10-08 | GamingOnLinux, 2025-11-05: "Valve have it set to Proton Experimental by default" |
| Space Marine 2 | Proton Experimental, 2025-02-05 | GamingOnLinux's list (no date) still says that Proton Experimental crashes it. That was so from about 2026-08-28; a guide in Steam's forum says that is repaired since 2026-09-21. The same guide reports crashes during missions with Valve's versions (last checked on 2026-09-29), and on 2026-11-03 that another maker's build has the repair, which is not passed on ([D-150](../../docs/decisions.md#d-150)). **No version is named to players** |
| ARC Raiders | the stable Proton, 2026-11-25 | GamingOnLinux's list (no date): Proton Experimental "appears to be needed right now". Valve's changes of Proton 11.0-2 have the repair of June 2026. **No advice is given** |

## 5. Roblox and Sober

- Sober's makers: "It's not supported by Roblox and may be discontinued at any time." (<https://sober.vinegarhq.org/>)
- Roblox, 2025-05-06: "While we don't officially support Linux, we want to be clear that we never intentionally seek to break it"
  (<https://devforum.roblox.com/t/an-update-on-automated-action-against-modified-clients/3640609>).
- Roblox's staff, 2026-11-09: "Sober pretends to be an Android device" (<https://devforum.roblox.com/t/improve-your-game-security-with-the-device-trust-api/4961129/60>). With the interface of that post a game's maker can refuse
  devices that do not pass a hardware check.
- Roblox tests a version for Chrome since 2026-12-02 and names Windows, macOS and Android for it, not Linux (<https://9to5google.com/2026/12/02/roblox-web-google-chrome-public-beta/>).

What follows from it is [D-482](../../docs/decisions.md#d-482).

## 6. EA's games with Javelin

Battlefield 1, Battlefield V, FIFA 23, EA SPORTS FC 24, FC 25 and FC 27 Lite, Madden NFL 24, 25 and 26, F1 24, EA SPORTS WRC, Plants vs. Zombies Garden Warfare 2 and Battle for Neighborville. With the ten that the list had, these are all that
GamingOnLinux names (22, read on 2026-12-24) and the demo FC 27 Lite. EA publishes no list; it wrote on 2026-09-10 that 20 titles are protected (<https://www.ea.com/news/ea-javelin-anticheat-2026-update>).

- The whole game needs it, not only online play. EA: "any game that uses EA Javelin anticheat protection won't be playable until you reinstall it"
  (<https://help.ea.com/en-ca/help/pc/ea-anticheat>). In Battlefield 1 and V players see "Wine, Proton, and Steam Deck are not supported by this application" when the game starts.
- EA's staff in Battlefield 6's forum on Steam, 2026-12-21: "I think it is unlikely we will see any support there any time soon, if ever."
  (<https://steamcommunity.com/app/2807960/discussions/0/743820756921689532/>); on 2026-12-18: "Sadly, there are no plans for Linux support at the moment." Its job listing still says "we are exploring SteamOS and other platforms".
- Without it: EA SPORTS PGA TOUR and Madden NFL 23 (no such field on Steam, and Valve rates both Playable).
- One site (caniplayonlinux.com, 2026-05-11) says that Battlefield 1 and V run. Valve's rating, both trackers and the dated reports of players contradict it.
