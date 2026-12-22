# Review of 26ce43d (guide-join), E-271

Verdict: **not ready.** One high finding will make the Windows job fail on its first run, whatever the guide says. The rest can follow.

Checked here: 36 tests pass, and `guide-join.py check` prints "consistent". I did not run the Windows or macOS paths: there is no `pwsh` or `zsh` in this container. Windows claims below rest on PowerShell's documented behaviour.

1. **HIGH. The swapped run on Windows will always be judged "NOT AS EXPECTED".**
   - Where: `.github/scripts/guide-join.py`, `run()`: `fine = got == want and (rc == 0) == good`. The swapped run is added with `good=False` for every system.
   - What goes wrong: on Windows the second line is `(Get-FileHash ...).Hash -eq '...'`. For `-Command`, the documented exit code is 0 when `$?` is true and 1 when `$?` is false (about_pwsh). A `$false` value leaves `$?` true, so the swapped run prints `False` with exit 0. `(rc == 0) == False` then fails. Linux and macOS are fine because `sha256sum -c` and `shasum -c` exit 1 on a mismatch.
   - How checked: by reading the code and the PowerShell docs. No test fakes a Windows-style shell that prints `False` and exits 0. The Linux evidence cannot show this.
   - Fix: take the exit code from the system: `bad_rc_ok = system == "windows"`. For Windows, judge only the last line (`False`) and require the rc to be 0. Add a test whose fake shell prints `False` and exits 0, for example `bash -c 'echo False'`, to pin it.

2. **MEDIUM. On windows-latest the script cannot use C:.**
   - Where: `pick_folder()`.
   - What goes wrong: `RUNNER_TEMP` on Windows runners is on D: (`D:\a\_temp`), and the extra candidate `D:\guide-join` is the same drive. D: is the small temporary drive (about 14 GB documented; check the runner-images README). The run needs 2 x 6.21 GB + 0.5 GB = 12.9 GB. That is tight, and if D: has less free the run ends with exit 2 ("cannot run"). C: has far more free space and is never tried.
   - Fix: add `C:\guide-join` (or `%SystemDrive%`) as a candidate on Windows. The code already takes the candidate with the most free space.
   - macOS: only `RUNNER_TEMP` is tried, and I could not verify its free space. If it is small, the job has the same exit 2. Consider `/Users/Shared` or `$HOME` as a second candidate, and log `df` first.

3. **MEDIUM. A size tolerance that is too strict for the next release.**
   - Where: `abs(float(size.group(1)) - total / 1e9) > 0.006`.
   - What goes wrong: it is right for "6.21 GB" but wrong for any prose with fewer decimals. A release that prints "6.3 GB" or "7 GB" fails spuriously, because the real total differs by more than 0.006. I confirmed that 6.3 against 6.2144 gives True (fails).
   - Fix: allow half a unit of the last printed digit, `0.5 * 10**-decimals(size.group(1))`.

4. **MEDIUM. `-Command -` is not exactly what a person typing does.**
   - What differs: the script writes the lines plus a blank line to a pipe, so the shell is non-interactive. A person types into an interactive window. Two cases the check cannot see:
     - `cmd /c copy` inherits stdin. This is harmless today, because `copy` does not read it. A future line whose native command reads stdin would eat the rest of the script in stdin mode but not in a typed session.
     - PowerShell 5.1 reading from a pipe uses the console input code page. Python writes with the locale encoding (`text=True`). This is harmless while the lines are ASCII.
   - Fix: say in the workflow comment and the run summary that the check is "stdin mode, not an interactive window". Keep the guide's text [UNTESTED] for a person at a keyboard on a Windows PC and a Mac, and say so in E-271 (the commit message already hedges; check the DEVELOPMENT.md row).

5. **LOW. The PowerShell 7 run has no swapped partner.**
   - Where: `if i == 0:` in `run()`. Only the first shell gets the failing run. A `-Command -` difference in `pwsh` that makes it print `True` for a wrong file would go unseen.
   - Fix: run the swapped case for every shell. It is about 1 minute and 6 GB of disk I/O per shell.

6. **LOW. Time and disk use.**
   - Windows does three joins and hashes of 6.2 GB on a slow D: drive. The job's 60-minute limit is above `type_lines`'s 3,600 s timeout per run, so one hung run can use the whole job.
   - Fix: set the per-run timeout to about 1,200 s.
   - Cleanup: the parts and the ISO are only removed on the success path. A raised `Unusable` after the download leaves 12 GB on the disk. This is harmless on a throw-away runner, but bad for a local run. Use `try/finally`.

7. **LOW. Workflow safety is good; two details.**
   - Good: `contents: read` only, no secrets, `pull_request` (not `pull_request_target`), `persist-credentials: false`, and the checkout pinned by SHA as in the other 8 workflows.
   - Detail: `GITHUB_TOKEN` is exported to the step that runs the PR's own script. For a same-repo PR, a changed script could use that token (read-only contents). The token only avoids the API rate limit.
   - Fix: drop the token. Retry the API call on 403/429 instead, or hand over the token only to the file-list call.
   - Detail: a path-filtered workflow cannot be a required check. Nothing re-runs it when the release assets change. The roadmap could carry a manual run per release (`workflow_dispatch` exists).
   - Detail: the macOS job costs 10 times the minutes.

8. **LOW. Parsing.**
   - Number words stop at nine. With 10 parts or more, `WORDS[0]` is "zero" and every "ten parts" is flagged. That is a spurious failure, not a loose check.
   - The Windows join line is checked only for the parts in order and the ISO as its last token, not for `copy /b` and the `+` signs. The run catches this, so it is acceptable.
   - Each "must print" is compared with a hard-coded `True` or `NAME: OK`. That is a good design, and it ties the guide to the script.
   - Not tested: a step written with `\r\n` line endings (git `autocrlf` on a Windows checkout). The `STEP` regex uses `^`/`$` with `re.M`, and the fence regex expects `\n`. On a Windows runner `actions/checkout` writes `\n` by default, so it is fine today.

9. **LOW. Guide text and overclaims.**
   - The macOS bullet is correct: `shasum -a 256 -c` prints `NAME: OK` and `NAME: FAILED`. It is still marked [UNTESTED], which is right until the macOS job has run.
   - Missing detail: Terminal may ask to access the Downloads folder, and a browser may rename `.part1` files. Both are optional.
   - The Windows bullet says "After a while the second line must print `True`". Fine.
   - The run's own summary line "AS THE GUIDE SAYS" must be read as "in stdin mode on GitHub's image". The workflow header says this, which is good.

10. **Test gaps.**
    - No test pins the Windows exit-code behaviour (finding 1).
    - No test for `pick_folder` (candidates, free space, Windows paths).
    - No test for `release_assets` and `download` against redirects (all tests use `file://` URLs).
    - No test that `main()` writes the summary on exit 2.
    - No test for a CRLF guide.
    - No test for the 4-part case end to end through `run` (`test_more_or_fewer_parts_than_the_step` exists, but only checks the refusal).

Personal data: I found none in the diff. The only account name is the project's public one (`mattgrass2001-bit`), which CLAUDE.md allows. No home paths or e-mail addresses.

Sources: PowerShell `about_pwsh`, section "-Command" (exit code, and "-" reads stdin). GitHub runner-images README for windows-latest (the D: drive is the temporary drive; I did not fetch it, so the 14 GB figure is from memory, [UNVERIFIED]).
