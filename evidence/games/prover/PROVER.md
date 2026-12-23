> Kept as written on 2026-12-15, apart from words about who did the work, by an independent tester that did not write the code. It ran in a cloud container without a VM, a
> lab or a TPM, and without a real Steam library, so its results are UNIT or THEORETICAL. It checked the branch
> `claude/project-thread-glasp7` at `8f42d39` (two commits on `dev` at `37794b8`). What was fixed after it is in [../FIXES.md](../FIXES.md).
> Its scripts were throwaway files in the container and are not kept.

# Result of the independent test: `tgos games`

**Nothing critical or high.** Two medium robustness bugs, then several smaller ones.

1. **Medium: one malformed manifest crashes the CLI, and the dashboard does not open at all.** `str.isdigit()` accepts Unicode digits
   that `int()` rejects.
   - Input: a manifest with `"StateFlags" "4²"`, or `"appid" "²"`, or a file named `appmanifest_².acf`. A StateFlags value longer
     than 4,300 digits does the same.
   - Result: `ValueError` with a traceback from `tgos games`.
   - `python -m tgos.dashboard --dump-model --library-home <home>` raises too. `gather()` catches only OSError and RuntimeError
     (sources.py:228-232), and `reload()` runs in the window's constructor (app.py:257). So the dashboard does not start at all,
     not just its Games page.
   - Arabic-Indic digits are read as an app id: `"٧٣٠"` matches Counter-Strike 2.
   - Same pattern for the game list: steam_index, games.py:400-403.
   - Should: accept ASCII digits only (`re.fullmatch(r"[0-9]{1,10}")`), and record a problem instead of failing.
   - Where: games.py:316-321 and 331.

2. **Medium-low: read errors are not caught per file.**
   - `read_vdf` turns only `os.open` errors into VdfError. An error from `fstat` or `read` passes through (games.py:193-202). We
     simulated EIO by monkeypatching `os.fdopen`, and `read_library` raised OSError.
   - On Python 3.13, `Path.exists()` raises PermissionError. As a non-root user with `steamapps` at mode 000, `read_library`
     crashed at games.py:257.
   - Result: a traceback in the CLI. In the dashboard, one bad file throws away the whole library and leaves only a note.

3. **Low-medium: two real Steam layouts are misread.**
   - Flatpak Steam writes library "0" as the path inside its sandbox, `~/.local/share/Steam`. Protontricks maps this explicitly in
     its `resolve_library_folder`. Simulated: every Flatpak user without native Steam gets "Could not read:
     <home>/.local/share/Steam: the library is named by Steam but not there (a disk that is not mounted?)". Their games are still
     found.
   - Old libraries with a `SteamApps` folder (capital letters) are reported as "not there" and their games are missed.
     Protontricks matches this name in any case.
   - Snap's hidden-folder layout (`.snap/data/steam/...`) is also missing.

4. **Low-medium: FACEIT is counted as an installed game.** We tried it with only Counter-Strike 2 installed.
   - Dashboard message: "2 of your installed Steam games are on TGOS's list; 0 other games are not on it."
   - "Counter-Strike 2 on FACEIT" gets the "ON THIS PC" badge with the tooltip "Found in your Steam library". FACEIT is not in the
     Steam library.
   - The CLI lists FACEIT under "Your games" too.
   - The test asserts the wrong count: test_games_library.py:290.
   - The games.yaml comment says "Only `tgos games` reads it", but the dashboard reads it too.
   - Should: count Steam apps, not matches, and label FACEIT as another way to play an installed game.
   - Where: model.py:935-938, app.py:493.

5. **Low-medium, not tested (no such mount here): the library is read in the GTK main thread.** It runs at start and on every
   return to a window that is older than 60 s. A library on an automount whose disk is missing (systemd waits 90 s by default), a
   sleeping HDD or a dead NFS mount would freeze the window. Before this change the dashboard never touched paths that the user
   chooses.

6. **Low: some advice text says more than the list does.**
   - Fortnite: "The publisher turned on Easy Anti-Cheat and BattlEye for Linux". The entry's blocker names only EAC Linux v2.
   - The Finals: "turned on Denuvo Anti-Cheat … for Linux". The blocker says the Denuvo disclosure describes the Windows component.
   - Every `not_tested` entry, and any unknown status, gets "The sources TGOS read disagree". The status definition also covers
     *missing* evidence.
   - `NOT_A_PROMISE` hard-codes "TGOS has not recorded a whole match of any game yet". Once one title is `fully_verified`, this
     contradicts that title's own advice in the same output.
   - The General-mode header says EAC v2 games "need" Protected Gaming Mode. The `check-anticheat` recipe says they "may refuse".
   - A boot without a mode marker (`unmarked`) gets no hint.
   - "Krafton Security Service" in games.py:83 differs from the list's "Services".

7. **Low: problem messages have no size limit.** `VdfError(f"key {key!r} has no value")` repeats the file's content. A 4 MB file
   of backslashes produced an 8 MB problem string, which would end up in a dashboard row. A manifest zero-filled after a crash
   gives a similar but smaller message. Game names are printed raw, so ANSI and control characters reach the terminal.

8. **Low: the `ujust tgos-games` recipe.** `ujust tgos-games '$(touch /tmp/x)'` runs the command, as the user only. There is no
   privilege gain; `tgos-mode` and `check-anticheat` use the same pattern. The test's injection case (`--json; touch pwned`) would
   also pass with an unquoted `case {{ WHAT }}`, so it proves less than its docstring claims.

9. **Low: tests and privacy.**
   - `len(... ) == 45` in test_games_library.py:259 and :285 breaks whenever the game list grows.
   - On a non-root developer PC, existing tests that call `--dump-model` or `gather()` now read the developer's real Steam library:
     test_dashboard_model.py:381 and test_round4_protocol.py:619.
   - `tgos games --json` (`steam_roots`, `libraries`, problems) and `--dump-model` contain home-directory paths and the owner's
     game names. `--no-library` exists, but `--screenshot` and `--dump-model` read the library by default. This needs care before
     anything like it is saved under evidence/ (CLAUDE.md rule 4).

10. **Low, expected for work in progress: documentation.** Decision D-035 is cited in games.py but does not exist in
    docs/decisions.md. No document mentions `tgos games`, including the subcommand list in CLAUDE.md and docs/status.md.

## What held

- **Test suite:** 2136 passed and 50 skipped as root (Python 3.13, also in the CI order `bench/tests tests`). As the non-root user
  `prover`: 2135 passed, 51 skipped. The new file alone: 42 passed.
- **Game matrix:** `bench/gen_game_matrix.py --check` passes (45 games). `played_via_steam_appid` is never treated as a Steam app of
  its own, so no Valve rating is attached to FACEIT.
- **File reading:**
  - Linked manifests are refused (O_NOFOLLOW).
  - A FIFO does not hang, and directories and files over 4 MB are refused.
  - The nesting limit works.
  - BOM, CRLF, NUL, Latin-1 and binary content cause no crash.
  - Link loops in library paths are reported as problems.
  - Libraries pointing at `/`, `/proc`, `/sys` or `/dev` read nothing, because only `<path>/steamapps/appmanifest_*.acf` is ever
    opened.
  - 100 libraries are capped at 64.
  - The `~/.steam` links and a `steamapps` that is a link are each counted once.
- **Speed:** 500 realistic manifests take 0.05 s and 5,000 take 0.5 s. The worst 4 MB manifest takes about 5 s and peaks at 68 MB.
- **Privilege:** the CLI refuses euid 0. `gather()` as root reads no library unless `--library-home` is given. games.py runs no
  program and uses no network.
- **app.py:** `action_row` calls `set_use_markup(False)`, and group titles are escaped. `set_header_suffix` needs libadwaita 1.1 or
  later, and Bazzite ships much newer. The `flag_badge` arguments match its signature.
- **Advice:** for all 45 entries in the modes protected, general, unmarked and None, no text says a game works or is supported. The
  General-mode hint appears only for open EAC v2 titles.

Sources:
- Protontricks discussion (Fedora): <https://discussion.fedoraproject.org/t/protontricks-steam-library-folder-does-not-exist/175896>
- Protontricks `src/protontricks/steam.py` (raw.githubusercontent.com/Matoking/protontricks): its Flatpak path mapping, its
  case-insensitive `steamapps` match and its Snap folders.
