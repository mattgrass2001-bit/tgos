# Review of PR 66 (HEAD 67c9084): KI-93 (cp -T) and KI-92 (named replaced change)
Level of our work: UNIT only (suite run, own mutants, own probes of own_changes). Nothing on a real rpm-ostree or FAT32.

Suite: `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_installer.py tests/test_failed_updates.py` = 165 passed. Linkcheck on touched docs: 0 broken links. Diff scan for personal data: nothing found (the public GitHub account name in test strings is allowed by CLAUDE.md).

## KI-93 (interactive.ks): no findings that block
cp -T / mv -fT cases: no file, older key, right key (cmp -s short-circuits), folder at key name (mv -T refuses; guarded rm only for regular files), folder at .new (cp -T refuses, new test), cp/mv failing: all behave as described. Leftover regular `.new` file is overwritten by cp -T; `rm -f "$FILE.new"` on a folder just prints "Is a directory" and fails harmlessly (no set -e, only set -u), the folder stays.
- F-1 (low, cosmetic) interactive.ks failure path: `rm -f "$FILE.new"` on a folder writes an rm error to stderr into /root/tgos-ks-key-file.log. Harmless. Fix (optional): `[ -d "$FILE.new" ] || rm -f "$FILE.new"`.
- F-2 (info) tests/test_installer.py now ends without a trailing newline (`\ No newline at end of file`), plus 3 blank lines before the new test. Style only.

## KI-92 (tgos-failed-updates)
Crash isolation: `before` and `after` are separate processes (ExecStartPre=- / ExecStopPost=-), so a crash in `before` cannot stop `after` from removing a listed version. Old one-line notes read safely (note[1] absent -> what ""). Empty digest + a loaded deployment gives "\nNAME\n", read correctly. "\n\n" for nothing loaded gives no message (tested; K2 mutant caught).

- F-3 (low) Message can be untrue/misleading when what was loaded before was not a hand change. `before` names ANY staged deployment. Cases: (a) an ordinary update of a non-listed version loaded earlier by the other updater or a previous run and not yet restarted: `after` says "what was loaded ... is not loaded any more either ... Make that change again (rpm-ostree install NAME / kargs)". There is no change to make again. (b) a `ujust tgos-updates hold/dev/nvidia` switch (a rebase to another image): the advice names rpm-ostree install/kargs, not the ujust command. (c) a kargs change is named only by version, so the line reads as if the version were lost. Not wrong that it was replaced (only one staged deployment exists), but the advice is. Evidence: after_locked prints the line whenever note line 2 is non-empty and the listed version was removed. Suggested fix: only name it if own_changes is non-empty or the loaded digest equals the running digest (kargs); for a different digest without own changes say "the version X loaded before was replaced; the next published version is loaded as usual" (or say nothing); mention `ujust tgos-updates` for image switches. Docs should list these cases under "Not shown".
- F-4 (low) own_changes misses `requested-base-remote-replacements`, which 60-custom.just (lines 197-200) handles (entries can be arrays `[repo, [pkgs]]` or strings). A hand-made `rpm-ostree override replace` from a remote repo is therefore named only by version. Also wrong-type robustness: a string value is iterated per character (`{"requested-packages":"foo"}` -> "package f, package o"), an int raises TypeError (we ran both against the real module). rpm-ostree does not emit those, so low. Dict/list items are stringified, no crash. Suggested fix: a small helper `items(x,k)` that accepts only lists, and add the remote key in the same way as 60-custom.just.
- F-5 (low) New crash paths in `before` (TypeError above, or `deployments()` failing) leave the previous run's note in /run/tgos in place. A stale note then feeds `after` a wrong `was` (a listed version "loaded before" stays) or a wrong `what`. The first part existed before, but own_changes adds a crash source. Suggested fix: wrap own_changes in try/except (fall back to name(new)) or remove the old note first, then write.
- F-6 (low) Note format: line 2 is name(new) with the version string and image reference unsanitised. A newline in one of them is cut at the first newline on reading (harmless), and the message is then incomplete but not unsafe; package names with newlines were not probed beyond own_changes (they go into line 2 too, same truncation). Fix: replace control characters (`" ".join(s.split())`) in `what`. Realistically never happens.
- F-7 (low, correctness assumption) "Running" = the deployment with booted == True. If the person booted an older entry from the boot menu, the loaded deployment is compared to that entry; this matches the claim "rpm-ostree builds on the booted/merge deployment" but that claim is only "read in its source" per the README, not shown (README says so under "Not shown"; fine). The mutant `base = first non-staged deployment` is caught, but only by tests where booted equals first non-staged; there is no test with booted != first non-staged. Suggest one test (older entry booted, layered package present in booted must not be named).
- F-8 (info) The message is printed only after drop_loaded() succeeded (after the "could not be removed" return), correct. A test that the line is NOT printed when removal fails is missing: our mutant moving the log before drop_loaded() passes all 116 tests. Add a test, since the line says "removing the update does not bring it back".
- F-9 (info) The line is logged at priority 4 (warning); not asserted in tests.

Mutants (our own, TGOS_TEST_IMAGE_FILES copy; script /tmp/mut.py): base=first-non-staged caught (3 fail); base=None caught (1); unsorted output caught (1); drop `was==digest` branch caught (1); message printed never caught (2); kargs hint removed caught (1); `.strip()` removed on what NOT caught (116 pass; equivalent unless trailing space, ignore); log moved before drop_loaded NOT caught (F-8). The author's nine K-mutants are plausible; tests are mostly meaningful.

## Docs
Plain English, level UNIT stated in README, KI-92/93 rows say "Fixed on `dev` ... unreleased", E-171/E-172 state "Not shown". Good. Small points:
- F-10 (low) README "Fix" says the message tells how to make the change again for every case; given F-3 the "Not shown" list should say that ordinary updates and image switches also produce the line.
- F-11 (info) The commit trailer says "Claude Opus 5.5", while the current attribution instruction names Sonnet 5.5; only matters if the PR author's convention requires it.
- docs/decisions.md D-036 sentence is one very long line; acceptable.

## Verdict
No blocker, no medium. Installer part: ready. KI-92 part: ready to merge into dev (it is a log line only and the removal behaviour is unchanged), with F-3 and F-5 recommended before release because the wording can mislead and a crash can leave a stale note. NOT a blocker: verdict ready (dev), with the low findings above to be fixed or recorded.

## How each finding was handled

The report above is the reviewer's, as written apart from words about who did the work, of the change at 67c9084. The fixes are in the next commit of PR 66.

| Finding | Handled |
|---|---|
| F-1 | Fixed: `[ -d "$FILE.new" ] \|\| rm -f "$FILE.new"`; the KI-93 test checks that the log has no `rm` complaint (it fails with the old line). |
| F-2 | Fixed: the file ends with a newline, two blank lines before the new test. |
| F-3 | Fixed: the note says what kind of thing was loaded (`change`, `address`, `update`), and the journal's advice follows it: make the change again; run the `ujust tgos-updates` command again; or the next published version is loaded as usual, with its own changes named. Tests for an update (with and without a package of its own) and for a switch to the NVIDIA image. |
| F-4 | Fixed: only lists are read; `requested-base-remote-replacements` is read in both shapes (`[REPO, [NAMES]]` and a name). Test with a string, an int, `None` and both replacement shapes. |
| F-5 | Fixed: `before` removes the earlier note first. Test: a `before` that fails leaves no note, and `after` removes the listed version. |
| F-6 | Fixed: the second line is JSON, and white space in a name is made one space. Tested in the own-changes test (planted fault K16). |
| F-7 | Test added: the running version started from the boot menu, not the first entry (planted fault K19). That rpm-ostree counts against it is still read in its source only (README, Not shown). |
| F-8 | Test added: a removal that fails names nothing. |
| F-9 | Tested: the line has priority 4. |
| F-10 | Fixed: the README names the three kinds and what is not shown. |
| F-11 | Nothing to do: the commit trailers name the model that wrote the commits. |
