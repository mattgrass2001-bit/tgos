# Independent review of case 8 of lab/updates-back-test.sh (first version, before the fixes below)

Run: `pytest tests/test_failed_updates.py`: 148 passed. `bash -n lab/updates-back-test.sh`: ok.
Planted fault in a copy (the word "went back to $VA (" changed to $VB): the pairing test fails, so the pairing works for case 8.
Not done: greenboot's source could not be fetched (raw.githubusercontent.com answered 404 for every tag and for main; the repo may have moved).
Greenboot facts below rest on evidence/M5/0.1.7/fallback.txt and the program's comments only.

## Findings

1. LOW, lab/updates-back-test.sh, the wait loop (about line 405 of the diff): the loop ends when the log has ' fail ' somewhere and the LAST line is ' pass '.
   Not early: the log is deleted when the check is written, nothing runs the check before the restart, and case 7's state cannot leak in
   (the log is new, B is only a third deployment). A "no-digest pass" line (bootc status failing in the check) in the middle would end the loop at once, but only
   when it is the last line. If bootc status fails in the failing version, the check passes there and the later `has " $DC fail "` fails, so no false pass.
   Wrong in one way: the loop ends when the check logs `pass`, which is BEFORE greenboot's green.d hooks (`record`) have run. The `is-system-running --wait`
   (300 s) that follows covers it only if greenboot-healthcheck.service is part of the startup transaction (0.1.7's run shows `running` after a
   healthy start, but nobody checked the order). Suggested fix: after the loop, also wait for `systemctl is-active greenboot-healthcheck.service`
   to leave `activating` (or wait for `boot-complete.target`) before `journal`.
2. LOW, same loop: a boot of A before C's first failed start cannot add a `pass` line, but if the restart is slow and the ssh command `systemctl reboot` fails,
   the loop waits 1500 s for nothing, then goes on and prints many FAILED lines. Acceptable; no change needed (same as fallback).
3. INFO, `bootc upgrade` with C already in the rollback slot (second uupd): nothing in the repository shows that bootc stages an image whose digest
   equals the rollback deployment. If bootc says "no update", the state stays `*A | C`, the state check passes, and only the two `prog` lines
   ("It was removed again") fail, which is the right detection, but the failure text would blame the program. Case 2 relies on the same thing for B. Suggested: add
   `lacks`/`says` on uupd's journal for "loaded" or print `bootc status` staged digest after the second update so a failure is understandable. Not a blocker.
4. INFO, quoting: checked. `$DC`, `$LOGF` expand locally; `\$d`, `\$r`, `\$(date ...)`, `\${d:-no-digest}`, `\$(cat ...)`, `\$r == pass` stay literal. The python one-liner has
   only single quotes outside and double quotes inside, no `$` or backslash, so the unquoted heredoc does not touch it. The `has` regexes use `sha256:<hex>`, which has
   no regex metacharacters. `^-rwxr-xr-x.* $CHK` also matches SELinux's trailing dot. No fault found.
5. INFO, greenboot facts: GREENBOOT_MAX_BOOT_ATTEMPTS=3 and four failed starts, then A first and C second in the boot menu, are the same as in the 0.1.7 log
   (`rollback` = the failed version). The lab case prints `GREENBOOT_MAX` and `rpm -q greenboot` but does not assert them; fine. `bootc status` in a required check:
   greenboot 0.16.4 itself logs "System detected as bootc (status.booted.image: ...)" in that log, so bootc status runs at that point of the start (as root, python3 is in the image: the
   program and case 7 use `python3 -I`). `imageDigest` under `status.booted.image` is what case 7 reads under `staged`. The digest of `skopeo inspect` (DC) and bootc's
   `imageDigest` are the same manifest digest, as case 7 already assumes for DB.
6. INFO, B after case 7: the list keeps B/user (load() does not prune by existing deployments, KEEP=20), B is pruned from the boot menu when C is finalized, and `failed_one` takes
   left[1], which is C either way. The `says "$s" "$B/user"` line is right. The first uupd does not touch the list (C is not on it).
7. LOW, false-pass check: with the program missing, `record` never runs: the `prog` on the journal fails and `says "$s" "$C/greenboot"` fails. With the program present but `after`
   doing nothing, the state would read `+C | *A | C`, which does not match `*$A | $C`, so it fails. The state checks alone would pass without `record` only up to the rollback itself,
   which is greenboot's work, as intended. No false pass found.
8. LOW, stand-in (tests/test_failed_updates.py): word counts match (record: 1 `prog`; uupd journal: 2 `prog`; 0 `lacks`, total `lacks` still 3) and the command order matches
   (journal, journal). The stand-in's second update puts C into the deployments again with C already present as the second entry; it models the real bootc behaviour of finding 3 as
   "loads it", which is assumed, not shown. Suggested comment in the stand-in: "assumed: bootc stages an image that is in the rollback slot ([UNTESTED])".
9. LOW, docs: all four places say "not run" / **[UNTESTED]**, so no overclaim of a result. Two small points: (a) evidence/fixes/failed-updates/README.md says "(written on 2026-12-15, after PR 69)": a PR number that
   nothing in the diff supports; drop it or link it. (b) evidence/fixes/updates-back/README.md still points to vm-test-check.txt ("nine faults ... eight caught") in the same
   paragraph that now says eight cases: that run was made before case 8, so it should say "for cases 1 to 7" (case 8 is not in the mutation run).
10. INFO, case 8 ends with `protected` and the verdict (exit 3), like the other cases; the removal of the check is the last step, but if the script stops early (`exit 1` on publish) the check stays in
    the VM's /etc. The VM is reverted from a snapshot at the next run, so harmless; a comment would do.

## Verdict
ready with low findings

## How each point was handled

The reviewer (another model instance, given the code and the task, not the author's conclusions) wrote the text above; this table was
added by the author.

| Point | Handling |
|---|---|
| 1 | Fixed: after the healthy start the case waits (up to 300 s) until `greenboot-healthcheck.service` is no longer `activating`, so that greenboot's green.d hooks, TGOS's `record` among them, have run before the journal is read. |
| 2 | Kept, and said in the case and in the stand-in: that bootc loads the second entry's image again is assumed, as in case 2 (**[UNTESTED]**). The journal lines of uupd that the case prints show what bootc did. |
| 3 | Fixed: the PR number is gone from the record. |
| 4 | Fixed: the record says that the nine faults of `vm-test-check.txt` were put into cases 1 to 6. |
| 5 | Fixed with a comment: the next run reverts the VM to its snapshot. |
