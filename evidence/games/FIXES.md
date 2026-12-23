# `tgos games`: the independent test's findings and their fixes (2026-12-15)

The tester's report is [prover/PROVER.md](prover/PROVER.md). It checked `8f42d39`. The fixes are in `0100322`, written by the author
who wrote the feature, not by the tester. Every result here is **UNIT**: tests and scripts in a cloud container (Python 3.13, just
1.40.0 from the pip package `rust-just`), without a VM, a TPM, GTK or a real Steam library. The Steam files in the tests are written
by the tests in Steam's formats. The test log is [unit-tests.txt](unit-tests.txt).

The records were first written as D-035, E-081 and KI-54. Other work took those numbers on `dev` first, so they are
D-045, E-100 and KI-70 (2026-12-15). The tester's report keeps the old numbers.

| Finding | Severity | State | What changed | Test (`tests/test_games_library.py`) |
|---|---|---|---|---|
| 1 Digits that are not ASCII crash `int()` or match a wrong game; the dashboard does not open | medium | **Fixed** | `games.number()` takes `[0-9]{1,10}` only, for app ids, `StateFlags`, file names and the game list | `test_f1_only_ascii_digits_are_numbers` |
| 2 Read errors after `open()`, and `PermissionError` from `Path.exists()`, end the scan | medium-low | **Fixed** | `read_vdf` turns every `OSError` into a problem of that file; the folder checks catch `OSError` | `test_f2_a_file_or_folder_that_cannot_be_read_is_a_problem_not_a_crash` |
| 3 The Flatpak Steam's own folder, `SteamApps`, and Snap's hidden folder are missed | low-medium | **Fixed** | In a Flatpak root's file, `~/.local/share/Steam` means that root (as protontricks reads it); `steamapps` is found in any case; `.snap/data/steam/common/.local/share/Steam` is looked at | `test_f3_flatpak_names_its_own_folder_as_the_native_one`, `test_f3_old_steamapps_spelling_and_hidden_snap_folder` |
| 4 FACEIT is counted as an installed game and marked "ON THIS PC" | low-medium | **Fixed** | The count is of Steam apps (`games_listed`); FACEIT is "played through Counter-Strike 2" in the CLI and the dashboard; the comment in `games.yaml` names both readers | `test_dashboard_puts_your_games_first_with_the_same_advice`, `test_match_orders_by_advice_and_names_unknown_games` |
| 5 The library is read in GTK's main thread | low-medium | **Fixed** | `sources.read_library_in_time()` reads in a daemon thread and gives up after 3 s with a note; any exception there becomes a note | `test_f5_a_library_that_blocks_does_not_hold_up_the_window` |
| 6 Advice says more than the list (Fortnite and BattlEye, THE FINALS and Denuvo, "disagree", a fixed "no match yet", "need", no hint when the mode marker is missing, "Service") | low | **Fixed** | An EAC Linux v2 title names only EAC Linux v2; a title under Proton or with a Linux version names no anti-cheat as turned on; "missing or disagree"; `promise_note()` drops "no whole match yet" once one entry is `fully_verified`; "may refuse to start"; a hint also for a start without the marker; "Services" | `test_f6_advice_says_only_what_the_list_says` |
| 7 Problem texts have no size limit; names reach the terminal with control characters | low | **Fixed** | `games.clean()` removes control and direction characters and cuts at 300 characters; a key in an error is cut at 60 | `test_f7_names_and_problems_are_cleaned_and_short` |
| 8 `ujust tgos-games '$(touch /tmp/x)'` runs the command (as the user) | low | **Fixed** | `case {{ quote(WHAT) }} in`. Seen with the real just 1.40.0: the word is never run | `test_the_games_recipe`, `test_the_games_recipe_with_just` (skipped where just is not installed, as in CI) |
| 9 Fixed counts of 45; tests read the developer's library; home paths and game names in the output | low | **Fixed** in part | Counts come from the list; `test_dump_model_does_not_need_gtk` passes `--no-library`; paths in the output show the home directory as `~`. Game names stay in `tgos games --json` and `--dump-model`: they are what the command is for. [install-and-recovery.md §3](../../docs/install-and-recovery.md) says so | `test_cli_text_and_json` (no home path in the output) |
| 10 D-035 (now D-045) and the documents are missing | low | **Fixed** | D-045, E-100, KI-70, status.md, install-and-recovery.md §3, architecture.md, CLAUDE.md | - |

The tests on the code that the tester checked, with the new recipe copied in: 10 failed, 49 passed. With that code's own recipe, the
recipe tests: 10 failed, 6 passed; the real just ran the injected word there. Both are in [unit-tests.txt](unit-tests.txt). The 49
that pass on the old code test what the tester found sound.

Not shown, and not possible here:

- No real Steam library was read. The formats come from Steam's files as other tools read them (protontricks), not from a library on a
  TGOS PC.
- The dashboard's window was not drawn: this container has no GTK. `app.py` was read, not run. A screenshot of the Games page needs the
  lab or a PC.
- The 3 s limit of finding 5 was tested with a stand-in that blocks, not with a sleeping disk or a dead network share.
