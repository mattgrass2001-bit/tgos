> **What was done with this report (2026-12-22, by the author of the change).** The report below is the reviewer's, unchanged but for one folder name.
> It describes the state before these corrections; its counts (23 pending, 8 not tested) are therefore older than the list's.
>
> | Finding | What was done |
> |---|---|
> | 1 HELLDIVERS 2 | The answer about Linux is quoted; the post is in `steam-announcements.json` |
> | 2 NTE | Three of the four were tested on both systems, NTE on desktop Linux only: corrected in the list, D-150 and the record |
> | 3 iRacing | `not_tested` (only trackers speak). Counts: 1, 71, 22, 21, 9 |
> | 4 D-150 | Point 3 says what the list does (it says that such settings exist, and spells none out) and what the test reads. The test reads the matrix too. The link stays |
> | 5 `--find` | New field `aliases` for about 30 titles, and a message that points to the whole list |
> | 6 Legend Division | "new with the middle update of the season", in the list and in `UBI-1` |
> | 7 Old counts | `docs/outreach/README.md` and `docs/brief-coverage.md` corrected |
> | 8 Record | Comparison run again and saved, the two sentences corrected, this file added |
> | 9 THE FINALS | Both posts quoted |
> | 10 Tests | Tests added. 26 single-line faults of the same kinds were then planted in the changed code, one at a time: all caught |
> | 11 `games.py` | A wrong type no longer ends in a traceback, unreadable entries are named, "SteamOS only" stands in the plain report too, and JSON has no control or bidi characters. A search for "ea" matches where a word starts, so it still finds "Easy" |
> | 12 Validator | Types, another title's app, a lost app id, addresses and unknown fields are refused. A date in the future is not |
> | 13 `steam_news.py` | Empty records, short or wrong quotes, wrong addresses and unreadable files are errors; an old post is asked for by its day |
> | 14 Older entries | 28 entries name their second sign and where the anti-cheat's name comes from |
> | 15 Marvel Rivals | Stays `platform_requirements_satisfied`: the dated article (2026-07-11) is taken over the undated note, whose launch option players named since January 2025 in Steam's forum. The entry says that the two contradict each other |
> | 16 WARDOGS | The developer's words added, and the sentence about Elytra corrected |
> | 17 Smaller points | Corrected, except the general advice "The publisher opened a Linux path", which is older than this change |

# Review of the game list refresh (E-300, E-301, D-150, D-151)

**Result: no blocker. 5 major and 12 minor findings.** The numbers, the quotes from Steam posts and the Valve ratings are right with few exceptions. The major findings are two wrong statements about sources, one status that breaks D-151, one decision record that claims too much, and one wrong answer of `--find`. I would fix 1 to 5 before the commit. Findings 6 to 9 are short text corrections.

## What I checked and how

- **State reviewed:** the uncommitted tree of the working copy. It was still identical to my copy at the end.
- **Counts:** recounted from the YAML. 124 titles: 1 / 71 / 23 / 21 / 8 (verified / satisfied / pending / blocked / not tested). 71 are new. Only Delta Force and MapleStory changed status. 18 statements on 15 titles, 4 `steamos_only`.
- **All 124 entries, by script:** rating sentences, `valve` fields, and what the Steam page discloses, against the saved raw reports. "The anti-cheat's name is from ..." against the two trackers. No mismatch.
- **More than 50 entries by reading sources:** all 34 cited Steam posts with the text around each quote, and the publisher pages, GamingOnLinux articles and forum posts behind the changed, `steamos_only`, `trust_signals` and many new entries.
- **All 117 Steam titles:** scanned their announcements for Linux, Proton and SteamOS, to find statements the list misses.
- **Live check:** fetched 6 Valve reports again. All equal the saved ones except the fetch time.
- **Commands:** `gen_game_matrix.py --check` (OK), `steam_news.py check` (OK, 48 quotes in 34 posts), `tracker-compare.py` (same summary, but see 8), `tools/linkcheck.py` on the changed documents (0 broken links), CLAUDE.md's personal-data search over the added text and the raw reports (no hit).
- **Tests:** the unchanged copy gives 201 passed, 8 skipped. I then planted **36 single-line faults: 21 caught, 15 missed** (finding 10).

## Major

**1. `helldivers-2` (games.yaml:851): "No statement by the publisher about Linux was found" is false.**
The post the entry itself cites (2026-10-20) has one: "Q. I play HELLDIVERS 2 on Steam Deck / Linux. Will I still be able to play? A. Yes, you can still play. Steam Deck and Linux compatibility remains unchanged."
Source: https://steamstore-a.akamaihd.net/news/externalpost/steam_community_announcements/1846651706693839
*Fix:* quote it, add it to `steam-announcements.json`, write the matrix again. The status stays right.

**2. NTE was not tested on a Steam Deck by GamingOnLinux.**
`evidence/games-refresh-2026-12-22/README.md:69` says of the four titles "GamingOnLinux tested each on a Steam Deck and on desktop Linux". `docs/decisions.md:4402` says "For four titles GamingOnLinux saw it in its own tests". The NTE article (2026-07-08) tested Fedora KDE only. That it runs on SteamOS is Valve's rating; the entry's own `seen` field says so.
Source: https://www.gamingonlinux.com/2026/07/nte-neverness-to-everness-released-on-steam-works-on-steamos-linux-with-a-workaround/
*Fix:* say "three of the four" in both places, and for NTE "refused on desktop Linux (GamingOnLinux); runs on SteamOS (Valve's rating only)". Soften "Only Valve's SteamOS gets in" in the blocker (games.yaml:1827).

**3. `iracing` (games.yaml:1689) breaks D-151.**
D-151: where "only trackers speak, the title is `not_tested`". Valve has no rating, the Steam page discloses no anti-cheat, and the entry says no publisher statement was found. Only the two trackers speak, yet it is `pending_publisher_authorization`. `genshin-impact` has the same kind of evidence and is `not_tested`.
*Fix:* set `not_tested` (counts become 1 / 71 / 22 / 21 / 9 everywhere), or write the exception into D-151.

**4. D-150 point 3 (decisions.md, D-150) claims more than the list and the test do.**
It says no such setting is "named" by TGOS, and that "A test checks that no text of the list, the advice or the matrix names such a setting".
- Texts do describe them: `wuthering-waves` ("only with a launch option that says the system is SteamOS", "a Proton build that sets it"), `marvel-rivals` ("a launch option that says the PC is a Steam Deck"), and the matrix section (gen_game_matrix.py:398). `tgos games --details` prints the blockers.
- `wuthering-waves` links the DWProton article, which contains the literal setting.
- The test (`test_games_library.py:952`) searches three literal patterns in advice, `blocker` and `seen`. It reads neither `sources` nor the matrix.

Rule 1 itself is kept: no text recommends pretending, and several say TGOS does not do it.
*Fix:* reword to "described as the reason for the status, never given literally or recommended"; say what the test really reads; drop the DWProton link or accept it in the record.

**5. `tgos games --find` tells users that listed games are unknown (games.py:1004).**
"gta v", "gta 5", "overwatch 2", "cs2", "csgo", "r6", "lol", "tft", "ea fc", "dbd", "wuwa" and "mw4" give: "No game on TGOS's list matches ... TGOS has no information about it", exit code 1. All these games are listed. The second sentence is false for them.
*Fix:* at least change the message: "No match. Try the full title, or `tgos games --all`." Better, add an optional `aliases` field.

## Minor

**6. `rainbow-six-siege-x` (games.yaml:451) and `requirements-matrix.md:154`: "since November 2026" is not what the source says.** The post of 2026-11-02 says the Legend Division "launched with the mid-season update". The mid-season patch notes (Y11S3.2) are dated 2026-10-15. Source: https://steamstore-a.akamaihd.net/news/externalpost/steam_community_announcements/1847920302249111. *Fix:* "since the mid-season update of October 2026".

**7. Old counts.**
- `docs/outreach/README.md:38`: "124 titles: 1, 71, 24, 20, 8". Right is 1, 71, 23, 21, 8. This table feeds letters to vendors, so fix it first.
- `docs/brief-coverage.md:235`: still "0 fully verified, 23 ... 7 ... 13 ... 2", and line 234 still 'No title is "fully verified"', while another row of the file was updated to 124.
- `docs/final-report.md` also has old numbers, but it is a dated record. That is fine.

**8. Evidence record.**
- `tracker-compare.txt:107` is stale: it lists `wardogs` as pending. Run the script again and save.
- README section 2 says of Delta Force and MapleStory "a player sees no difference". `tgos games` changes from "Needs Windows" to "No Linux path yet". Say "still not playable" instead.
- The README says the raw reports include "candidates that were left out". There is one extra report (1938090).
- `review-REPORT.md` there is still a placeholder.

**9. `the-finals` (games.yaml:924) leaves out its best evidence.** Embark wrote on 2025-07-24 that "Proton and Steam Deck are important to our development plans" and on 2025-08-14 "Compatibility with SteamDeck and Proton has been tested as well, and we are still committed to serving that part of our community". The first post also says Steam Deck is not officially supported. Sources: the same address as in 6, with 1806064758605463 and 1808061939338156. *Fix:* quote both.

**10. Tests: 15 of 36 planted faults were missed.** The current code is right in each case, but these changes would go unseen:

| Missed fault | File |
|---|---|
| The call of `validate_valve` removed from the validator (then a wrong `valve` field is no longer named as an error) | `gen_game_matrix.py:218` |
| The call of `validate_steamos_only` removed | `gen_game_matrix.py:217` |
| `steam_news.py` always exits with 0 | `steam_news.py:147` |
| `printable()` returns text unchanged (terminal escapes) | `steam_news.py` |
| `clean()` removed from the title line, the blocker line, the advice line (3 faults) | `games.py`, `_print_found` |
| Publisher left out of the search ("krafton" also matches the anti-cheat's name) | `games.py:996` |
| Results sorted wrongly | `games.py:997` |
| `--games` ignores the app ids given; only the first app is fetched (2 faults) | `valve_compat.py` |
| The new heading removed | `check-windows-pc.py:279` |
| Accents not folded (hidden, because the id has no accent) | `games.py`, `_words` |
| "SteamOS only" given to titles that are not pending (2 faults; the validator refuses such lists) | `games.py:713`, `model.py:1198` |

*Fix:* the first five rows matter most. One test that runs `validate` on a bad list, one of `main()`'s exit code, and one hostile entry through `_print_found` cover them. Search for "electronic arts" to cover the publisher.

**11. `games.py`, other behaviour.**
- `--find ... --json` and `--all --json` end in a traceback if a list's `steam_appid` is a date or a set. The exit code is 1, the same as "not in the list".
- `--find` does not show `list_problems`. A listed entry without an id is dropped silently and then reported as unknown.
- "ea" finds 54 titles, because every Easy Anti-Cheat title matches. "cod" finds only F1 25 (Codemasters).
- Plain `tgos games` puts an installed `steamos_only` title under "No Linux path yet". "SteamOS only" appears only with `--all`, `--find` and in the dashboard. D-150, E-301 and `install-and-recovery.md` say `tgos games` says it.
- JSON output keeps C1 and bidi characters of a title. `--all` did this before; `--find` now does too.

**12. `gen_game_matrix.py`, validation.**
- Traceback instead of an error line on `valve: [..]` and `steam_appid: [1]`.
- Accepted without complaint: a satisfied title whose `steam_appid` is removed or 0 (this skips rule 2 of D-151); another title's app id; `steamos_only.source: "https://"`, or one with spaces, a pipe or a newline (breaks the table); a date in the future; unknown keys.

**13. `steam_news.py`.**
- `check` accepts an empty list ("OK: 0 quotes stand in 0 announcements", exit code 0), a `quotes` that is a string (it checks single letters), a one-letter quote and a wrong `url`.
- Traceback on a missing file, invalid JSON, a missing `appid` and an invalid `--match`.
- It reads only an app's newest 200 posts, so old quotes will fail later although they are right.

**14. D-151 is not written into older satisfied entries that say `last_reviewed: 2026-12-22`.** `elden-ring`, `elden-ring-nightreign`, `arma-reforger`, `soulworker`, `eternal-return`, `naraka-bladepoint`, `overwatch`, `sea-of-thieves` and `the-division-2` name no second sign beyond SteamOS. The first three also name no source for the anti-cheat's name. Both trackers agree with the status, so only the text is missing.

**15. `marvel-rivals` (games.yaml:908): "none is needed" is not settled.** GamingOnLinux's list, read on 2026-12-21, says desktop Linux "currently needs to use" a launch option. The entry prefers that site's article of 2026-07-11. The list's note has no date, so it could be newer. *Fix:* say that the two contradict each other and that the note is undated. If that cannot be settled, D-151 asks for `not_tested`.

**16. `wardogs` (games.yaml:1989): "No title with Elytra is known to run on Linux" conflicts with `the-finals`.** Embark's post of 2026-07-30 says Elytra may be running in the background for players of THE FINALS, and GamingOnLinux lists that game as Works. The entry also omits the developer's words that they "cannot commit to having support for launch" and that earlier tests worked on Linux by chance. `tgos games` then says Elytra's maker offers no Linux version, which is more than is known. Source: https://steamcommunity.com/app/1867240/discussions/0/588436698284962639/. Blocked is defensible, because Valve's token is `SteamOSDoesNotSupport`.

**17. Smaller text points.**
- `rust`: the "1-in-63 ... vs 1-in-42" quote is from SPRING CLEAN (2026-04-02, post 1828894815558283), which the entry does not cite. Also uncited: Infinity Nikki's fix (1808601382396886), ARC Raiders' May post (1832065502811700), Le Mans V1.2.
- `stalzone`: "its new client" is an optional beta client in the post, which calls EAC there "an experiment".
- `dark-and-darker`: "ask for more, on Linux too as far as is known" has no source, and the same entry says it "is not published".
- `killing-floor-3`, `f1-25`, `duckside`, `rematch`, `fragpunk`: the AreWeAntiCheatYet entries they cite are marked as speculative or as from a closed test. Say so.
- `broken-arrow`: the developer's own second anti-cheat is missing.
- Space Marine 2 and The Crew Motorfest: GamingOnLinux's notes about Proton versions are missing.
- The advice "The publisher opened a Linux path" is also printed where no publisher statement was found (Zenless Zone Zero, Darktide, Insurgency). The wording is older than this change.

## What is right

- Rule 1 is kept. Nothing tells a player to pretend to be SteamOS, a Steam Deck or Windows.
- No text promises that a game works.
- The four `steamos_only` titles are rightly pending. Blocked → pending for Delta Force and MapleStory follows from the sources.
- Counts in `status.md`, `anti-cheat-trust-gap.md` (also per anti-cheat), `build-and-test.md`, E-300, E-301 and the evidence README agree with the YAML.
- `--find` text output removes control and bidi characters. Its exit codes are as documented.
- `valve_compat.py --games`, the dashboard label and the new heading in `check-windows-pc.py` do what they say.

## What I could not check

- The date of GamingOnLinux's Marvel Rivals note, and Proton's issue comments (GitHub refused, the web archive was unreachable).
- Age-gated Steam pages, and pages of PC Gamer, Garena, callofduty.com, FACEIT and Blizzard's forum. I did not open them.
- The Le Mans "Known Issues" quote at its first source, and the reasons for titles that were left out, such as 2XKO.
- The dashboard's window, and anything on a real PC.
- I read `tests-on-old-code.txt` (28 failed, as E-301 says) but did not run it again.

**Side effect:** one of my scripts left a Python cache file in `evidence/games-refresh-2026-12-22/__pycache__/` (ignored by git). I removed that file and its folder. I changed nothing else in the repository.
