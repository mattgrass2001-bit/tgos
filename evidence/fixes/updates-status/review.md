# Independent review of E-223, as the reviewer wrote it

A Sonnet subagent that had not written the code reviewed the first version of the change (before the fixes). Its report follows
unchanged, apart from the scratch paths of its own copies, which are replaced by words. Answers to each finding:
[README](README.md#review-and-answers).

## E-223 review: `ujust tgos-updates status`

Method: read the diff and the code; ran the 375 tests in a scratch copy of the repository (all pass); called follows()/show_status()/main() with stand-ins; planted 13 faults (7 survived or were not caught, see M4). Everything is UNIT / stand-in: no real systemctl or rpm-ostree here, so all claims about real output are [UNTESTED]. rollback-check: no new literal commands flagged by the diff scan (the tool's one message is about an unrelated file).

## Findings

### M1 medium. "An update is running right now." is printed falsely when systemctl fails
tgos-failed-updates:638-646 `updating()` returns True when it "cannot tell" (made for the shutdown path: do nothing). show_status (about line 800) reuses it as a fact.
Shown: stub `ask` raising FileNotFoundError -> output contains "An update is running right now." and, in the same run, "Daily update: ... systemd cannot say". Same with a hung systemctl (10 s timeout, then TimeoutExpired -> True).
Fix: in show_status use a variant that returns None/"cannot tell", and print "Cannot tell whether an update runs." Only print the running line on a positive answer.

### M2 medium. Errors from rpm-ostree are cryptic and say nothing about what to do
main() (about line 960) catches everything: rpm-ostree hangs 30 s then prints `status: TimeoutExpired('rpm-ostree', 30)`; failure prints `status: CalledProcessError(1, ['rpm-ostree'])`; exit 1. To a gamer this is noise, and it goes through log(3), so under JOURNAL_STREAM it would carry a `<3>` prefix. Also 30 s of silence with no "please wait".
Shown: a scratch script with a monkeypatched status().
Fix: in show_status wrap status() and print "rpm-ostree does not answer (it may be busy with an update). Try again in a minute; nothing was changed." with exit 1; maybe use a shorter timeout.

### M3 medium. "Daily update: on" ignores the unit-file state
daily() (line ~748-766): only ActiveState of the timer decides. A timer that is active but `disabled` (started by hand, runtime only) prints "on" though it is off after the next restart; an enabled but inactive one prints "switched off (uupd.timer is enabled, inactive)", which is confusing. A masked timer (a deliberate off) prints "is not on this system, or systemd cannot say", which is wrong: it is on the system and was switched off, and `toggle-updates` may not unmask.
Shown: reading the code; mutant "active and disabled -> off" passes all 375 tests (no test for that state).
Fix: use UnitFileState as the first word: enabled+active "on"; disabled/masked "off (masked: ...)"; mismatch "on until the next restart" / "will start at the next restart". Add the tests.

### M4 medium. Test gaps (planted faults that all 375 tests pass)
Run in the scratch copy by editing the copy only:
1. `elif nxt is not None and nxt is not running` -> compare by `version`: passes. All developer builds share one version number (the recipe's own comment, HARN-2), so a different dev build that starts next would be hidden. Real code is right; no test protects it.
2. Timer active but disabled -> "off" (see M3): passes.
3. The service-states tuple cut to ("activating",): passes. "active" and "deactivating" (the real state of a running oneshot uupd.service is "activating"/"active") have no test.
4. `rsplit(":")` without the "last path segment" guard: passes (registry with port; low value, but untested).
5. Dropping `--no-pager` passes (harmless).
Fix: add tests for the first three.

### L1 low. follows() and the recipe disagree on some addresses
Run through a scratch script (real data/update-source.json):
- `tgos@sha256:...` (tested image pinned by digest): status says "none of TGOS's addresses"; the recipe's channel logic treats it as tested.
- `tgos:stable@sha256:...` says "the tested versions" and `tgos-dev:latest@sha256:...` says "the developer builds", though both are pinned by digest and follow nothing.
- `tgos-dev:0.1.8`, `tgos-dev` (no tag), `tgos:latest`, `tgos:0.1.8-rc1`: "none of TGOS's addresses". True, but the text sounds like an alarm; add "(updates still work as far as that address allows)" or say what the recipe will do ("ujust tgos-updates" will move it to the tested versions).
- `tgos-nvidia-open:stable` (a name Bazzite derives, which data/update-source.json says is accepted by signature): "none of TGOS's addresses". The recipe only ever writes `tgos-nvidia`, so this is true for the recipe, but the data file's own comment says those names are accepted. Mention or handle.
- Transport is stripped by `address()`: `ostree-unverified-registry:ghcr.io/.../tgos:stable` prints "the tested versions of the desktop image" although no signature is checked. This conflicts with "must be signed" and with the project's never-overclaim rule. Medium-low. Fix: print "(not signature-checked)" when the transport is not `ostree-image-signed`, or say "none".

### L2 low. Wording for a gamer new to Linux
- "Updates follow: the tested versions of the desktop image." then the line "Versions that updates skip: ..." ok; but "Loaded for the next start" and "Updates then follow" are heavy. Digest `sha256:bbbbbbbbbbbb` in the Running line is noise; say it only for dev builds.
- "Daily update": the repo's own text says 04:00 daily (E-059), but I could not confirm uupd.timer's real schedule [UNTESTED]. If it is a monotonic timer (OnUnitInactiveSec, hourly) NextElapseUSecRealtime is empty and the next run is silently omitted while the word "Daily" stays.
- The skip list is one very long line for up to 20 entries (KEEP=20); use one line per entry.
- "`ujust toggle-updates` turns it on": that recipe is not defined in this repo (only Bazzite's, if it exists); [UNTESTED]. Also "the guide's section 6" has no link or file name in the terminal output; say `docs/install-and-recovery.md` is not on the PC, so quote the commands only or give the URL.
- `ujust tgos-updates status` vs `tgos status` (attestation): same word, different thing. Add "(updates only)" to the help text.

### L3 low. Last-run data
`ExecMainExitTimestamp` is lost when the unit is unloaded or after a reboot; the output says "no run since this start", which is a correct statement of what systemd knows but a reader may read it as "never ran". A GC'd inactive oneshot would behave the same; [UNTESTED] on a real system. Suggest "no run since this start (systemd keeps no older record)".

## Checked, no problem found
- Read-only: show_status writes nothing; STATE is only read (`load(quiet=True)`); the recipe `exec`s before `info=`/pkexec so no password in any path, including errors. A PermissionError on /var/lib/tgos is caught and explained (`sudo ... status`). Entries without date or version are handled (stand-in code, `what_failed`). A broken file counts as empty and is not reported to the person (quiet=True): a corrupt list is shown as "none"; low, but mention it in the output.
- Safe while an update runs: only `rpm-ostree status`, `systemctl is-active`, `systemctl show`.
- Recipe: the `status` line is before `info=`/`jq`, so it works without jq or image-info. `exec` with `set -e` fine.
- Diff has no personal data (only the public project account name).
- As ordinary user: `rpm-ostree status --json` (D-Bus, no polkit prompt; the recipe itself already uses it as the user), `systemctl show` (no root needed). [UNTESTED on a real system.]
- Claims: all results are UNIT with stand-ins; E-223's record must say so and must not say "seen on the PC".

## Verdict: not ready (no blocker; fix M1-M3 and add the M4 tests first)

One-line list: M1 false "update running" when systemctl fails; M2 raw exception text on rpm-ostree failure/timeout; M3 daily "on/off" ignores UnitFileState and mislabels masked; M4 tests miss next-start-by-same-version, active+disabled timer and service states; L1 follows() vs recipe differences (digest pins, unverified transport, nvidia-open); L2 wording/format; L3 last-run wording.
