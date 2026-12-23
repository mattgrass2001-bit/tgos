# Why a game closed: for the right person, in words that are not TGOS's own (E-731, E-732)

For the version after 0.1.10. Decision: [D-378](../../../docs/decisions.md#d-378). Limits: [KI-419](../../../docs/known-issues.md). Level: UNIT. Nothing here ran on a PC with TGOS or with two real people on it.

## What was wrong

| What happened | What TGOS said | Now |
|---|---|---|
| Two people play the same game on one PC, each with an account of their own. One game crashes; the other person, an administrator, closes theirs as usual | "The Shared Game crashed after 40 seconds", to the administrator, and a saved report. An administrator's `journalctl` shows everybody's records, and the unit `app-steam-app<number>-N.scope` has the same name for every account | Only crashes of the person's own account count (`COREDUMP_UID`) |
| The same with Easy Anti-Cheat's log, in the game's Proton folder on the shared drive | the message that the other person got | Only a log that belongs to the person counts |
| The graphics card stops because of a program of the one account, the desktop ends, the other account logs in | the name of that program, in a report that nobody had asked for. For Intel's and NVIDIA's drivers it also stood in the driver's quoted line | The stop, without the name |
| Steam's file calls a game "System Update Required", or "Your PC is infected", a no-break space, "Open example.invalid now" | that text at the head of a notice of TGOS's | The same text in quotation marks |
| ... or `<0>System Update Required` | the same, and the line went into the journal as an emergency | Quotation marks, and the two units take no level from a line |
| A game closes 45 seconds before the kernel of the next start begins, and the PC starts in the other mode | the checks and the mode of the new start | "The PC was restarted since then, so TGOS has no result of its own security checks from that time." |
| The disk is full when a game closes | "A click shows more.", and the page Problems has no such report | "The report could not be saved: the disk may be full." |
| The check is killed while it writes its report | half a report stayed in the player's folder for good | The next report that is saved removes what is older than an hour |
| `tgos games` is killed while it reads the database of Lutris or itch | a copy of the database stayed in `/tmp` | The copy lies in `$XDG_RUNTIME_DIR`, which the system removes after the last logout |
| `tools/first-start-report.py` writes on a full disk | "written", exit code 0, and the end of `report.md` is missing | "NOT complete", exit code 2 |

## With systemd's own programs

The unit tests answer in `journalctl`'s place. Two things were also tried with the programs of systemd 255 in a container:

**Two accounts.** Journal files written by `systemd-journald`, with one crash record sent by a process of account 1001 in the form of `systemd-coredump` (no real core dump). `crash_of()` asked the real `journalctl`, as account 1000, about that account's own start of the same game:

| The start | Before | Now |
|---|---|---|
| 40 seconds, ended right after the crash | "crashed after 40 seconds" | "closed after 40 seconds, and did not say why" |
| two hours, ended 60 seconds after the crash | "crashed at its end, after 2 hours" | a normal end |
| ended ten minutes after the crash | "The system recorded a crash of one of its processes" | a normal end |
| the first two, asked as account 1001 | a crash | a crash |

**The level of a line.** `tgos why --check` behind `systemd-cat`, with the name `<0>System Update Required: open Konsole and run ...` in Steam's file, and what `systemd-journald` stored:

| Program | `--level-prefix=` | Level | Text |
|---|---|---|---|
| before | true (what a unit has without a word) | 0, an emergency | `System Update Required: open Konsole ...` |
| now | true | 6 | `"<0>System Update Required: open Konsole ..."` |
| before | false (the units' `SyslogLevelPrefix=no`) | 6 | `<0>System Update Required: open Konsole ...` |

## The tests

`tests/test_diagnosis.py`, and one or two tests each in `tests/test_launchers.py` and `tests/test_first_start_report.py`. On the code before this change every repair's test fails; what passes there are controls.

```
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_diagnosis.py tests/test_why_game.py tests/test_graphics.py tests/test_problems.py tests/test_launchers.py tests/test_first_start_report.py
```

## Not shown

- A real crash of a real game under a second account, and a real `systemd-coredump` record of one.
- How KDE Plasma draws the quotation marks in a notice, and a line of level 0 on every terminal (read in journald's defaults).
- A disk that is really full on a PC: the tests let the write fail, or limit the size of a file.
