# E-271: the guide's join lines, run as typed on GitHub's Windows, Linux and macOS machines

The guide ([install-and-recovery.md](../../../docs/install-and-recovery.md) §2, step 1) tells people how to join the three
parts of the published 0.1.8 installer ISO and check the result against the SHA-256 written in the guide. The Linux lines were
tried on the published parts in E-209. The Windows lines (`cmd /c copy /b`, `Get-FileHash`) and the macOS line were
**[UNTESTED]**. This record adds a check that runs each system's lines as the guide gives them, on GitHub's own machines, and
keeps running them when a later release changes the step.

## The check

- [`.github/scripts/guide-join.py`](../../../.github/scripts/guide-join.py) reads the step itself, not a copy.
  - `check` (no network): the ISO's name, the release link, the SHA-256, the list of parts and every "N parts" in the prose, and
    for each system the two lines and what the second "must print". They must agree with each other and with
    `release/<ISO>.sha256`.
  - `run windows|linux|macos`: downloads the parts that the release serves, without signing in, and compares each with GitHub's
    own SHA-256 of the file. The ISO's size and the free space in the prose ("6.21 GB", "about 12.5 GB") must fit the parts.
    Then it types the system's two lines into the standard input of its shell:
    - Windows: Windows PowerShell 5.1 (what File Explorer's address bar opens) and PowerShell 7;
    - Linux: bash;
    - macOS: zsh, macOS's own shell.
  - In each shell the lines run twice. Once as written: the check must print the guide's `True` or `NAME: OK`, the shell must
    end with 0, and the joined file must have the parts' size. Once with parts 1 and 2 swapped in the join line: the check must
    print `False` or `NAME: FAILED`.
  - Exit codes: 0 as the guide says, 1 not, 2 the run could not be done.
- [`.github/workflows/guide-join.yml`](../../../.github/workflows/guide-join.yml) runs `run` on `windows-latest`,
  `ubuntu-24.04` and `macos-15-intel` (Apple silicon machines were not free, see below). It runs for pull requests into `main` that change the guide, `release/` or the check, and
  by hand. It has only read access and no secret.
- The guide's macOS step was a sentence ("join with the same `cat` and compare `shasum -a 256 ...`"). It is now two lines like
  the Linux ones, with `shasum -a 256 -c`, so that it can be typed and run.

## What was seen

- **In a cloud container** (not a PC, not the lab), `run linux` on the published parts: each part equal to GitHub's digest,
  the guide's lines printed `...: OK` and joined 6,214,385,664 bytes, and the swapped join printed `...: FAILED` with exit 1
  ([cloud-linux.txt](cloud-linux.txt)).
- **On GitHub's Windows, Linux and macOS machines:** as the guide says on all three (below).
- Tests: `tests/test_guide_join.py`, 54 tests. They use the real guide, guides changed in 11 ways, releases served as files
  (also in four parts), and the judging of every run. On `main` before the change, 18 of them fail
  ([old-code.txt](old-code.txt)). 39 of 39 planted faults are caught ([mutants.py](mutants.py), [mutants.txt](mutants.txt)).

## Runs on GitHub

Pull request 150, 2026-12-16, all three systems **as the guide says**. Each part downloaded without signing in was equal to
GitHub's own SHA-256 of the file, and every joined file had 6,214,385,664 bytes.

| System | Shell | The guide's lines | Parts 1 and 2 swapped | Log |
|---|---|---|---|---|
| Windows Server 2025 (`windows-2025-vs2026`, 10.0.26100) | Windows PowerShell 5.1.26100.33822 | `1 file(s) copied.`, `True`, exit 0 | `False`, exit 0 | [github-windows.txt](github-windows.txt) |
| the same | PowerShell 7.6.10 | `True`, exit 0 | `False`, exit 0 | the same |
| Ubuntu 24.04 | bash 5.2.21 | `...: OK`, exit 0 | `...: FAILED`, exit 1 | [github-linux.txt](github-linux.txt) |
| macOS 15.8.3 on Intel (`macos-15-intel`) | zsh 5.9 | `...: OK`, exit 0 | `...: FAILED`, exit 1 | [github-macos.txt](github-macos.txt) |

- PowerShell ends with exit 0 when the check prints `False`. So on Windows only the printed line tells a good file from a
  wrong one, as the guide says ("must print `True`").
- The macOS job first ran on `macos-latest` (Apple silicon). Twice, GitHub found no free machine and dropped the job after 15
  minutes: "The job was not acquired by Runner of type hosted even after multiple attempts", "Due to capacity constraints, jobs
  targeting macOS arm64 runners may experience longer queue times". It now runs on GitHub's Intel Mac. The lines and their
  programs (zsh, `cat`, `shasum`) are the same on both.
- The Windows and Linux logs are from run 49754326536, and the macOS log is from run 49759745499. Each later push to the pull
  request ran all three again.

## 0.1.9 (E-494)

The same check by hand on `main` after 0.1.9's page was public, with its four parts (6,958,153,728 bytes), run
[51186088709](https://github.com/mattgrass2001-bit/tgos/actions/runs/51186088709) on 2026-12-22: as the guide says in Windows PowerShell
5.1.26100 and PowerShell 7.6.11 on Windows Server 2025 ([log](0.1.9-github-windows.txt)) and in bash 5.2.21 on Ubuntu 24.04
([log](0.1.9-github-linux.txt)), with parts 1 and 2 swapped refused each time. The macOS job
got no machine from GitHub in two runs ("The job was not acquired by Runner of type hosted even after multiple attempts"). In the third, of
pull request 273 (run [51198928194](https://github.com/mattgrass2001-bit/tgos/actions/runs/51198928194)), it ran in zsh 5.9 on macOS 15.8.3
with the same results ([log](0.1.9-github-macos.txt)).

## 0.1.10 (E-498)

The same check after 0.1.10's page was public, with its four parts (6,911,623,168 bytes), run
[51469868923](https://github.com/mattgrass2001-bit/tgos/actions/runs/51469868923) on 2026-12-24: as the guide says in Windows PowerShell
5.1.26100 and PowerShell 7.6.11 on Windows Server 2025 ([log](0.1.10-github-windows.txt)) and in bash 5.2.21 on Ubuntu 24.04
([log](0.1.10-github-linux.txt)), with parts 1 and 2 swapped refused each time. The macOS job
got no machine from GitHub; the lines are those of 0.1.9 with other names.

## Review

An independent reviewer tried to break the first version ([review.md](review.md)). Verdict "not ready": 1 high, 3 medium,
4 low findings, and test gaps. Answers:

1. **High, Windows' swapped run would always fail:** `-eq` prints `False`, and PowerShell still ends with 0. On Windows the
   swapped run is now judged by its line and the exit code 0; on Linux and macOS it must end with an error. A test pins both.
2. **Medium, folders:** on Windows `C:\guide-join` and `D:\guide-join` are candidates next to `RUNNER_TEMP`, and on macOS the
   home folder too. The one with the most free space is used. The free space of each is printed.
3. **Medium, sizes:** a size in the prose now fits when it is the parts' size rounded to its printed digits (6.21, 6.2 or 6).
4. **Medium, typed versus standard input:** the lines go into the shell's standard input, not an interactive window. The
   workflow, the script's output and this record say so. The guide says where the lines were tried, not that a person tried them.
5. **Low:** every shell gets the swapped run, PowerShell 7 too.
6. **Low:** 20 minutes at most per run. The parts and the ISO are removed also when a run stops early.
7. **Low, token:** kept. It is given only to the call that lists the release's files (`contents: read`, no write), against
   the limit for anonymous calls. The parts are downloaded without it.
8. **Low:** "N parts" is not compared for ten parts or more. A guide with Windows line ends is read (test).
9. **Low, macOS text:** confirmed correct. The guide keeps it [UNTESTED] until a run on GitHub's Mac.
10. **Test gaps:** judging, folders, Windows line ends, four parts end to end, and the summary of a run that cannot be done now
    have tests. Downloads through GitHub's redirects are covered by the real runs only.

## Not shown

- A person on Windows 10 or 11, or on a Mac, typing the lines into an interactive window. GitHub's Windows machine is Windows
  Server.
- A Mac with Apple silicon, and opening Terminal in the folder by dragging it into the window (the guide keeps that
  **[UNTESTED]**).
- Writing the joined ISO to a stick, and an installation from it.
