# Independent review of efe0650 (the executable bit of two lab scripts), 2026-12-15

A reviewer that did not write the change tried to break it, read-only, on copies of da185ea and efe0650. UNIT level: no VM.

**Verdict: good.** Nothing blocks the change.

1. **Other files on the release path started by path without the executable bit: none.** A scanner over every `*.sh` of
   `lab/`, `.github/scripts/`, `tools/`, `bench/`, `image/` and `packaging/` (resolving `$REPO`, `$L`, `$SNAP` and `$(dirname ...)`)
   found every file of mode 100644 on that path read through an interpreter, or sourced, or fed on stdin: `lab/bases.sh` (sourced by
   `lab/release-build.sh:32`), `lab/helper-harness.sh` (`bash -s <` in `lab/image-helper-test.sh:61`), `.github/scripts/*.sh`
   (`--entrypoint bash` in `lab/github-scripts-test.sh:58`), `tools/tested-images.py` (`python3 -I`, `lab/release-all.sh:156`),
   `lab/release_judge.py`, `lab/mokmanager-enroll.py` and the security suite's scripts (`python3`, `bash`).
2. **The test:** on da185ea 1 failed, 2 passed (naming `lab/release-build.sh:68` and `:71`); on efe0650 3 passed. No false positive
   in the tree (99 matches, all real calls). False negatives, low, none of them on a file that is not executable today:
   - only targets under `lab/` are checked, so `"$REPO/bench/guest/dx_build.sh"` (`lab/proton-test.sh:16`, 100755) is not seen;
   - `bench/**/*.sh` is not scanned (`bench/lab-prepare.sh`, `bench/lab-scratch-disk.sh`, `bench/update_reliability.sh:44` start lab
     scripts by path);
   - commands after `until`, `while`, `if`, `elif`, `else`, `exec`, `timeout`, `nice`, `sudo`, `env`, `time` or a quoted
     `VAR='a b'` are not seen (for example `lab/image-leave-test.sh:26`, `until "$REPO/lab/vm-ssh.sh"`, 100755);
   - the test reads the modes on disk, so on a Windows folder it passes without checking anything; GitHub's unit tests see git's
     modes.
3. **The images cannot change:** `lab/image-build.sh:49-57` builds the context from `image/`, `src/tgos`, `data/` and `packaging/`
   only and sets every mode itself; the context of both commits has the same hashes (modes and paths `44899cf0...`, contents
   `9369b345...`), and `git diff --stat da185ea efe0650 -- image src data packaging` is empty. The release run confirms it: step 1
   built `localhost/tgos:0.1.8` with the same image id `4e916cef...` from both commits.

**Also seen (low, not on the release path):** `lab/beside-windows-test.sh`, `lab/github-nvidia-test.sh` and
`lab/handoff-setup-test.sh` have a shebang and mode 100644, while their headers (lines 6, 6 and 8) show them run as `lab/X.sh`. Run
so, they stop with the same exit 126. Suggested: `git update-index --chmod=+x` on the three, and the test widened to `bench/`,
`tools/` and the missing keywords. Left for a follow-up pull request.
