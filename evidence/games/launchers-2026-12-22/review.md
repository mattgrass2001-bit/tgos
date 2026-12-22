# Independent review of the launcher readers

2026-12-22. Two reviewers (Claude, in contexts of their own, with the code and no part in writing it) tried to break the readers with made-up
home folders and hostile files. This page gives their findings in short, and what was done. Each test named below fails on the code that
the finding is about.

## Part 1: the first version, commit c8fbf1a

One blocker, nine faults, eight smaller points. Fixed in 7446e46.

| # | Finding | Done |
|---|---|---|
| 1 | Blocker: when one launcher was slow, the dashboard's 3 s passed and Steam's games were lost too | Steam is read first and handed over; the launchers get 1.5 s. `test_r1` |
| 2 | Epic's newer launcher for Windows keeps `installations.jsonl` too; in a prefix it was not read | Read, with the titles from its library cache. `test_r2` |
| 3 | Games that Lutris or Heroic imported stayed "installed" after their launcher had removed them, or when their program was gone | The launcher's own list decides; missing programs and folders count. `test_r3` (two) |
| 4 | "No game library was found" although a game was found in a registry | `test_r4` |
| 5 | "Rust" typed by a player was called a game that TGOS knows nothing about | A group of its own: the name is not enough to tell. `test_r5` |
| 6 | Steam shortcuts that stream a game (GeForce Now, Moonlight, Xbox Cloud) counted as installed | Left out. `test_steam_shortcuts_...` |
| 7 | Bottles' umu games name their prefix by a relative path, which was not read | `test_bottles_...` |
| 8 | Epic games that the EA app or Ubisoft Connect installs for Heroic were not read | `third-party-installed.json`. `test_r8` |
| 9 | A YAML file of a few hundred bytes (merge keys), a view in a database and a long log could fill the memory or take minutes | Limits. `test_r9` (three) |
| 10 | No records, and documents that still named only Steam and Heroic | E-430, E-431, D-200, D-201, KI-70, KI-240, KI-241, this folder |
| 11 to 18 | Missing Epic namespaces; Epic's note missing for other ways; two of Lutris's store names; a bottle that was moved; a `-journal` that goes during the copy; two sentences; the pre-check's text; 24 of the reviewer's own changes to the code that no test noticed | Corrected; `test_r12`, `test_r13`, `test_r15`, `test_r18` (several), and [mutate.py](mutate.py) |

What held: the ids in the list, 34 names close to a listed one, databases that a launcher was writing, broken input, no personal data in the output.

## Part 2: the fixes, up to commit 2aa28ef

Two blockers, five faults, seven smaller points; findings 3 to 6 came with the fixes, most others were there before. All were reproduced.

| # | Finding | Done |
|---|---|---|
| 1 | Blocker: one file ended the whole program: an emoji in a folder's name in a Wine registry (two halves of a character), `\ud800` in a path, or a YAML value such as `!!bool foo` | Halves are joined; a name that no file can have is "not there"; YAML values are read as text; and an error in one launcher's step is named, while the others go on. `test_s1` (four) |
| 2 | Blocker: a path of 20,000 parts in a registry took 35 s with a limit of 1.5 s | The way ends at the first folder that is not there, and the clock is looked at for each entry. `test_s2` (two) |
| 3 | A `pga.db` of 4 KB whose `games` is a view made SQLite write 5 GB of temporary files | Only real tables are read. `test_s3` |
| 4 | An installed game was called "not fully installed" when its launcher's list could not be read or had no titles | Then the importing program's word counts. `test_s4` |
| 5 | Without Steam, a slow launcher gave "No game library was found for you" | The page says that the libraries were not read. `test_s5` |
| 6 | Epic's library cache was read without a look at the clock, up to 16 MB | 4 MB, with the clock. `test_s6` |
| 7 | "None of your installed games is on TGOS's list" above a game that may be on it | `test_s7_and_s12` |
| 8, 9 | More loops without a look at the clock; 5000 rows of long text took 737 MB | `test_s8`, `test_s9` |
| 10, 11 | A Steam account's number, a person's name in a prefix or in `/home` against `/var/home`, and control characters in a folder's name reached the output | One function shows every path. `test_s10_and_s11` |
| 12 | `--find --json` did not tell that a name is unsure | `installed_unsure`. `test_s7_and_s12` |
| 13 | An Epic game with a listed game's whole title counts although its namespace is not in the list | Kept: a store can sell one game under more than one namespace, and the output says "recognised by its name" |
| 14 | "Rust+" (a phone app) was taken for "Rust" | `test_s14` |

What held: Steam's games as they are handed over; Epic's log with deleted, moved, updating, doubled and half-written entries; 14 names of betas,
demos and sequels; about 5700 homes with random damage; no temporary folder left behind.

Not checked by either: the dashboard's window, Windows, and real files of the launchers (KI-240).
