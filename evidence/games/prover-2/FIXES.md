# Other launchers and the Windows pre-check: the second independent test's findings and their fixes (2026-12-15)

A second independent test checked the change that adds other launchers to `tgos games` (`f2f042e` on a local branch; the same change is
the first commit of this pull request, `8835810`): Epic games from Heroic and legendary on Linux, and in `tools/check-windows-pc.py`
the games of Steam, the Epic Games Launcher and the Riot Client on Windows. The tester did not write the code, and the code's author
made the fixes. The test's report came back as a message to the code's author and was not saved as a file; the findings below are the
author's short version of it, one row per finding, with the tester's severity. Every result here is **UNIT**: tests in a cloud
container (Python 3.13, just 1.40.0 from the pip package `rust-just`), without Windows, a real launcher or a real game. The launchers'
files in the tests are written by the tests in the launchers' formats. The test log is [unit-tests.txt](unit-tests.txt).

| Finding | Severity | State | What changed | Test (`tests/test_games_library.py`) |
|---|---|---|---|---|
| 1 The pre-check's `--json` file counts games with an open Linux path under the key `verified` | medium | **Fixed** | One count per status kind (`verified`, `open`, `pending`, `windows`, `unknown`) and `not_listed` | `test_the_windows_precheck_names_the_games_to_keep_on_windows`, `..._prints_games_and_writes_only_counts` |
| 2 A JSON file that nests too deep (`[` 100,000 times, below the 4 MiB limit) raises `RecursionError`: `tgos games` stops, the dashboard loses the library | medium | **Fixed** | `read_json` turns `RecursionError` into a problem of that file | `test_p2_f2_json_that_nests_too_deep_is_a_problem_not_a_crash` |
| 3 With only `src` and `tools` copied (as the guide said), the pre-check prints the folders it looked in, with the user's name; its hint says `py -m pip`, the guide `python` | medium | **Fixed** | It says that the game list was not found and to copy the folder `data`; the hint is `python -m pip install pyyaml`; the guide (install-and-recovery.md section 1) says to copy `data` too and that PyYAML is needed for the games | `test_p2_f3_the_precheck_names_no_user_folder_when_the_game_list_is_missing`, `..._without_launchers_and_without_pyyaml` |
| 4 The Epic Games Launcher's add-ons and Unreal Engine plugins are counted as games | medium | **Fixed** | `epic_item_is_game()` leaves out an item whose `MainGameAppName` names another app, whose `AppCategories` has `plugins`, or `addons` without `addons/launchable`, or whose `CompatibleApps` names `UE_` versions | `test_p2_f4_epic_add_ons_and_engine_plugins_are_no_games` |
| 5 Adding a game of another launcher compares it with every earlier one; the cap of 5000 is not reported | low | **Fixed** | A set of the games seen (not a field, so `--json` keeps its fields); one problem when the cap is reached | `test_p2_f5_other_launchers_are_capped_once_and_quickly` |
| 6 A game name that the console's code page cannot show (cp1252 when the output is redirected) ends the pre-check with `UnicodeEncodeError`, outside the code that catches errors | low | **Fixed** | `main()` makes standard output and standard error replace what they cannot write | `test_p2_f6_the_precheck_prints_names_the_console_cannot_show` |
| 7 Fortnite installed with Heroic or legendary gets the same advice as from the Epic Games Launcher, but Epic names its own launcher, through Proton, as the way, and no start through Heroic was recorded | low | **Fixed** | For an EAC Linux v2 game with an open path, found through Heroic or legendary, the advice adds `THROUGH_HEROIC`, which says both | `test_p2_f7_fortnite_from_heroic_names_epics_own_way` |
| 8a A game in two launchers is counted twice in `games_listed` | low | **Fixed** | `games_listed` counts the list's ids | `test_a_game_in_two_launchers_is_listed_once` |
| 8b An old copy of legendary's file (left in `~/.config/legendary` after Heroic moved it) shows games that are gone | low | **Fixed** | A game whose `install_path` is not there counts as not fully installed ("[not fully installed]") | `test_p2_f8_old_copies_test_versions_and_old_steam_folders` |
| 8c A Riot test version (`league_of_legends.pbe`) is "not on the list" | low | **Fixed** | A Riot product that is not listed is looked up again as the same product's `.live` | same |
| 8d The registry still names Steam's folder after Steam was removed; the pre-check then says that Steam was read | low | **Fixed** | The pre-check reads Steam only when its folder has `steamapps`; `steam_found` means that a library was read | same |
| 8e The docstring says that `game-scanner` reads only Riot's file names; it also reads `RiotClientInstalls.json` | low | **Fixed** | The docstring says so | - |
| 8f A legendary file that is a symbolic link is a problem, not read | low | **Kept** | TGOS follows no link in a file it parses, for Steam's files too (`read_small`, `O_NOFOLLOW`). The problem names the file, so the player sees why | - |
| 9 The documents still say "Steam only" (module docstring, `--home`, KI-70, the guide, status, D-045) and there is no log row | low | **Fixed** | [D-046](../../../docs/decisions.md#d-046), E-101, KI-70, status.md, install-and-recovery.md sections 1 and 3, architecture.md, physical-validation.md step 0, the help texts | - |
| 10 Missing tests: `_tilde` with backslashes, Windows library paths, Epic add-ons, deep JSON; one test held finding 1 in place | low | **Fixed** | The tests above, `test_p2_f10_home_with_backslashes_and_windows_paths` (the Windows path part runs only on Windows) | - |

The new and changed tests on the code that the tester checked: 11 failed, 56 passed. On the fixed code all pass, and the whole suite
passes. Both are in [unit-tests.txt](unit-tests.txt). `test_p2_f10` passes on the old code too: it adds a test that was missing, not a
fix.

Not shown, and not possible here:

- No real launcher's files were read. The formats come from the launchers' files as other tools read them: legendary-gl 0.21.1 for
  `installed.json`, the crate `game-scanner` 1.1.1 for the Epic Games Launcher's `*.item` files and the Riot Client's folders. The
  field names for add-ons and plugins (`MainGameAppName`, `AppCategories`, `CompatibleApps`) are from the Epic Games Launcher's item
  files as tools that read them describe them; no add-on of a real launcher was seen. **[UNTESTED]** on a PC.
- The pre-check's game part did not run on Windows: `winreg` is not in the container. Its registry keys are those of `game-scanner`.
