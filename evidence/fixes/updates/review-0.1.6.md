# Reviews of the update path of 0.1.6 (updates from GitHub)

Five reviews by AI agents inside the project read the update path: the first two before anything was published (the image's rule
for signatures, the helper `ujust tgos-updates`, the installer, Bazzite's updater (`uupd`), the GitHub workflow and the lab's
release run), the later three with experiments against the real programs. Each finding had to name evidence (file and line, or an
experiment) and a scenario. From the second review on, sceptics tried to refute findings before anything was changed. The reviewers
changed no project file; their experiments ran in throw-away containers and in the scratchpad.

Status words: **fixed** (changed and covered by a unit test or a lab check), **documented** (a limit that stays, written
where the user or maintainer meets it), **open** (accepted, with the reason).

## First review (8 December 2026)

| Id | Finding | Status |
|---|---|---|
| PC-1 | bootc's "signed" origin checks only the default rule of `policy.json`; a changed file survives updates and never gets TGOS's rule | **fixed**: `tgos-update-rule.service` puts the rule back at every start, before the updater |
| PC-2, UY-1 | a rollback does not last: the daily updater stages the newest signed image again | **fixed**: `ujust tgos-updates hold`; the guide says to use it; second review below for the GUI and the order |
| PC-3, UY-3 | every PC would warn daily "no update for over a month", because the image's date came from the Bazzite base | **fixed**: label `org.opencontainers.image.created` is TGOS's release date |
| PC-4 | the way from 0.1.5 named a command 0.1.5 does not have, and layered packages vanished without a word | **fixed**: README and guide give the one-time `bootc switch`; the helper names local changes |
| PC-5 | the updater's "Rebase Helper" takes TGOS for Bazzite and would replace it by stock Bazzite | **fixed**: the page is off (`[Rebase] enabled=false`) |
| PC-6, UY-4 | the workflow checked "like a PC" while logged in, so private packages looked published | **fixed**: the check before `stable` moves reads without credentials |
| UY-2 | any run on an old tag moved `stable`; going back on purpose was not prepared | **fixed**: upload and signing only on a tag push; `stable` moves only in a manual run with a version, forwards or back |
| UY-5 | the spare key could not be used, and signing with a new key would lock out every PC | **fixed**: the sign job checks acceptance with the keys of this version and of the version before, and refusal with a foreign key |
| UY-6 | an older signed version is accepted | **open**, on purpose: it is also the emergency brake ("back"). Threat model §4.6, row "an OLD signed TGOS is given to PCs as stable" |
| UY-7 | on a real PC hardly anything triggers the automatic way back (a hang or black screen is not counted) | **documented**: guide §6 and protected-gaming-mode.md §6; no active health check added |
| UY-8 | PCs with packages from `rpm-ostree install` are updated by rpm-ostree, without new protected parameters | **documented** (guide §6: `tgos status` names it, `ujust tgos-restore-parameters`); the helper part is in UY8-PARTIAL below |
| UY-9 | a renamed or deleted account loses all PCs, and a stranger could take the name | **documented**: `data/update-source.json`, image/README.md, threat model; the namespace rule (GH-4) makes a stranger's images unacceptable |
| UY-10 | `update-source.ks` claimed the flag stops unsigned updates | **fixed**: the comment says the rule decides |
| UY-11 | sentences in the documents that 0.1.6 makes wrong | **fixed** with this release's documents |

## Second review (9 December 2026, after the fixes)

| Id | Severity | Finding | What was done |
|---|---|---|---|
| PC2-GUI-ROLLBACK | important | the updater app's "Rollback Last Update" runs `rpm-ostree rollback`, which the daily updater undoes | **fixed**: `systemRollbackCommand` is emptied, which hides the card; the build stops if the line is not found (`test_two_pages_of_bazzites_updater_are_off`) |
| HOLD-ORDER | minor | `hold` run in the bad version after a rollback pins the bad version, and the restart deletes the good one | **fixed**: when the next start would run another version, `hold` names both versions and asks (default no); guide gives the order. The first fix refused in that case, which also refused the guide's own way (the good version started once from the boot menu, where the running version is not the first entry either); found when re-reading it before release, corrected before any image with it was tested |
| BACK-LAYERED | minor | "back" does not reach PCs with local rpm-ostree changes across a Bazzite base change (rpm-ostree refuses an older base) | **documented**: `.github/workflows/image.yml`, guide §6 (`sudo rpm-ostree upgrade --allow-downgrade`, or boot menu + `hold`) |
| UY8-PARTIAL | minor | the helper saw only added packages, not overrides, removals, modules or initramfs settings | **fixed**: all kinds are named before a switch drops them (test with a stand-in `rpm-ostree`) |
| LAB-PKEXEC | minor | the lab's GitHub update test ran the helper over ssh, where pkexec has no agent; and it judged nothing | **fixed**: the helper runs as root (`sudo ujust`); 14 judged checks and a RESULT line |
| GH-1 | important, confirmed | context files older than the base's date kept their time in the lab but not on GitHub: the first release on a newer base would not have matched | **fixed**: every build sets all context times to `SOURCE_DATE_EPOCH`; `--repro-check` starts from times a month older |
| GH-2 | important, confirmed (minor after the sceptic) | nothing tied the digests GitHub may sign to the images step 2 tested | **fixed**: step 2 writes `evidence/M5/VERSION/release-test-passed.txt`; steps 3 to 6 and every `--start-at` check it and the build record |
| GH-3 | important, confirmed | the stolen-key procedure put the spare into the same GitHub secret at once, readable by any workflow a thief with push rights adds; and the spare is not offline | **fixed in text**: cut the thief off first, then sign with the spare, preferably outside GitHub (image.yml, threat model R8). **Open for the project lead:** move the spare offline |
| GH-4 | minor | the rule covered two exact names; Bazzite's `ujust toggle-nvk` asks for `tgos-nvidia-open`, which fell to "accept anything" | **fixed**: one rule for the namespace `ghcr.io/mattgrass2001-bit`; narrower rules under it are removed at every start |

The sceptic of GH-2 found the more likely way to an untested image: running step 1's own script again rewrites the lab
registry and the build record as well, so comparing those three would not notice. The record that step 2 writes closes that
way. The sceptic of GH-3 confirmed from the session record, without reading the keys, that both private keys are on the
development PC (lab and the project lead's folder).

## Third review (9 December 2026, of the commits adcc0e1 and 420a383)

Three reviewers (the image on a PC, the recovery flows of the helper, the lab scripts), 23 findings; the first five of each reviewer were checked again by
sceptics, two for each important one. A first attempt was cut off at 01:29 by a Windows Update restart of the PC and started again at 08:30.

| Id | Severity | Finding | What was done |
|---|---|---|---|
| HOLD-NOOP | important, confirmed twice with the real bootc 1.17.1 and ostree 2026.4 | `hold`, `desktop` and `nvidia` changed nothing when the version started from the boot menu already followed that address (bootc: "Image specification is unchanged"), and the helper still said the PC stays on it | **fixed**: in that case the helper runs `bootc rollback`, which makes the running version the next start, and judges the result by the order (bootc changes the order and still reports an error when `/sysroot/ostree/bootc` is missing). Tested with the real programs on a small sysroot in a container (session scratchpad `lead/hold-real.sh`, `hold-real2.out`, `rollback-dir.out`) and in the lab's GitHub update test |
| F1-PORTAL-ROLLBACK | important, confirmed twice | the Bazzite Portal's "Rollback to the prior Bazzite deployment" runs `brh rollback -y && reboot`: a rollback the daily updater undoes | **fixed**: TGOS's own `/usr/bin/bazzite-rollback-helper` (reached by `brh`, `bruh`, `/usr/sbin` and the Portal) explains the TGOS way and stops before the restart; the build stops if the Portal rolls back or rebases without it |
| F2-PORTAL-REBASE | minor | the Portal's "Move to the stable/testing update track" rebases to stock Bazzite | **fixed** by the same file |
| HOLD-STAGED | minor | `hold` did not ask when a loaded (staged) update would start next | **fixed**: the next start is the first deployment, staged ones included; versions are compared by checksum |
| PENDING-CHANGES | minor | local changes loaded for the next start were dropped without a question | **fixed**: the helper also names them; guide: restart after `ujust tgos-restore-parameters` before `ujust tgos-updates` |
| HOLD-MESSAGE | minor | the question said "removed" for pinned versions and named versions without their image | **fixed**: versions are named with their image, and the removal list leaves pinned ones out |
| F3-ROOT-USER-POLICY | minor | a policy.json in root's home overrides `/etc` for bootc, and tgos-update-rule cannot see it | **fixed for the updater**: `uupd.service` and `uupd-manual.service` run with `CONTAINERS_POLICY_JSON=/etc/containers/policy.json`. **Open:** root's own `sudo bootc ...` still reads root's file, which only root can create |
| F4-JOURNAL-WORDING | minor | the journal said "put back" for rules that were only removed | **fixed** |
| FALLBACK-REPEATS, MONTH-WARNING, BACK-STAGED, KARG-HOLD, HOLD-015 | minor | the guide missed: the updater loads a failed version again after the automatic way back; the month warning also means "held" or "not restarted"; a PC that already loaded the bad version starts it once; a kernel parameter needs no hold; the way back to 0.1.5 | **documented** in install-and-recovery.md §6/§7, protected-gaming-mode.md §6 and `.github/workflows/image.yml` |
| LAB3-INSTALL79 | important for the reviewer, minor for both sceptics | the installation test stopped on 0.1.5, which has no update rules, so the GitHub update test could not start | **fixed** |
| LAB3-HOLD-TAIL, LAB3-HOLD-STATE-AFTER-ROLLBACK, LAB3-FOREIGN-REASON, LAB3-GH-TEST-EARLY-STOP | minor | the GitHub update test cut off the line it judged, judged a state it had restored itself, counted any error as a refused signature, and could stop without a result | **fixed**; it also tests HOLD-NOOP in a real VM now |
| LAB3-TESTED-DURING-STEP2, LAB3-STARTAT-VERIFIER, LAB3-REBUILD-RULE-SCOPE | minor | images rebuilt during step 2 would have been recorded as tested; a continuation could keep a verifier from the working tree; the rebuild rule left out the lab scripts GitHub's build runs | **fixed** |

## Fourth review (9 December 2026, of commit 5e17e86, which is TGOS 0.1.6)

Three reviewers again; the reviewer of the helper ran the real recipe against the real bootc 1.17.1, ostree 2026.4 and the real rpm-ostree 2026.3 daemon in a
container, with a small registry of test images. Eight findings from two reviewers, each confirmed by a sceptic; the third reviewer (lab scripts) was cut off when
the session restarted, and the fifth review took its subject over. **None of these is in 0.1.6: they are fixed on the developer branch, for 0.1.7.** The decision of the project
lead's assistant: 0.1.6 is published with them as known issues, because none of them lets an unsigned or untested image in or loses data, and the one rated important
needs three rare things at once.

| Id | Severity | Finding in 0.1.6 | Fixed for 0.1.7 |
|---|---|---|---|
| REV4-R4, the sceptic's part | **important** for the sceptic (minor for the reviewer) | when `hold` finds that the running version already follows the address and `bootc rollback` refuses (the other version has local rpm-ostree changes), the helper advises `sudo rpm-ostree rollback`. With a third version behind the running one (a pinned one), that command puts the third version first, and the updater then loads the bad one again. **In 0.1.6: do not run that advice on a PC with more than two versions; run `sudo ostree admin set-default N`, where N is the place of the running version in `rpm-ostree status` (the first is 0).** | the helper runs `ostree admin set-default` itself and judges by the order |
| REV4-R2 | minor | `hold` run in the newest version asks nothing, and the restart removes the previous version | it asks whenever another version would be removed, and says what to do if the running one is the bad one |
| REV4-R1 | minor | `nvidia` and `desktop` end a hold without saying so | they keep the hold of a tested version; for a held developer build they say that it ends |
| REV4-R3 | minor | the guide said hold "asks nothing" after the automatic way back; it asks if the updater has loaded the failing version again | guide corrected |
| REV4-R4, the rest | minor | messages: the advice after a cancelled password dialog, "(local packages)" for an entry without a container image, raw JSON for remote replacements, a name twice in the removal list, "Restart" when nothing was loaded | all five |
| REV4-R5 | minor | two unit-test cases fed rpm-ostree fields in shapes the real daemon never gives; no test ran the helper with the real programs | the cases use the real shapes; a lab test with the real programs is planned for the release build |
| F3-RPMOSTREE-PATH | minor | a PC with local rpm-ostree changes is updated by rpm-ostree's daemon, which did not get the updater's policy setting, so a policy.json in root's home still counted there | the daemon and bootc's own update service have the setting too; the helper's switch as well |
| BUILD-CHECK-NARROW | minor | the build check for the Bazzite Portal read one file for direct calls | `image/build/rollback-check.py` reads every script and recipe of the image, with tests for the likely changes of a later Bazzite |
| MOTD-ROLLBACK-TIP | minor | two of Bazzite's terminal tips send people to Bazzite's rollback guide | replaced by TGOS's tip at build time; the check stops the build if one comes back |

Three more, found by reading the helper after the third review and fixed with the above: `desktop`/`nvidia` rolled back when the other entry was only another version
of the same image; a kernel parameter loaded for the next start was dropped by a switch without a word; a "no" to the question about local changes ended silently.

## Fifth review (10 December 2026, of the developer branch at 6a2dccd, and of `lab/github-update-test.sh` before its first real run)

Three reviewers. The first put 78 faults into the helper, one at a time, and ran the new real-program test (`lab/image-helper-test.sh`, developer branch) against
each: it caught 46, and 31 got through (one more was not a fault but the repair of a real one: R5M-01). The second read that test for checks that cannot fail. The
third ran the lines of `lab/github-update-test.sh` against the real programs in a container, among them Bazzite's real updater uupd 1.5.9. 24 findings; 15 went to
sceptics, and all 15 held (two of them important; three were rated lower by their sceptic). The other nine are minor gaps of the test, taken over as written.
The hands-on session of the same night (DEVELOPMENT.md E-055) is in the last row.

| Id | Severity | Finding | Status |
|---|---|---|---|
| R5M-01 | **important**, confirmed | the plain `ujust tgos-updates` does nothing when the running version was started from the boot menu, already follows the tested versions, and another address would start next: the tested version after a bad developer build, or the newer version on a held PC. The next start runs the other entry again. **0.1.6 has this** (known issue: guide §6) | **fixed** on the developer branch (commit 62c1fab): the helper puts the running entry first; unit cases, and the scenarios devplain and followmenu of the real-program test |
| GT5-UUPD-NOT-JUDGED | **important**, confirmed | the updater step of `lab/github-update-test.sh` could not fail: it judged the state, which uupd does not change. A policy that refuses every image, or the lock held by the daily run, still gave ok | **fixed** on main: the updater's own answer is judged ("No changes in", "System module has completed"), and its daily timer is switched off after the installation |
| R5M-02 | important for the reviewer, minor for the sceptic | no test let pkexec or the switch fail: a helper that calls a failed switch done passed the real-program test and every unit case | **fixed** (62c1fab): a failed switch ends with a plain sentence and the command's own status, and says nothing about a restart; unit cases, scenario cancelled |
| HARN-1 | important for the reviewer, minor for the sceptic | the check "the daily updater finds nothing" said ok when bootc had just loaded another version, and bootc's answer was not in the evidence | **fixed** on the developer branch (d1f3d5d): the exact line, the status and the unchanged entries are judged, and bootc's answer is in the evidence |
| HARN-2 | important for the reviewer, minor for the sceptic | every developer build has the same version number, but the test's developer build had a number of its own; the helper gave two builds one name | the helper names them by the start of their digest (62c1fab); **fixed** on the developer branch (d1f3d5d): two developer builds with one version number, told apart by digest (scenarios dev, dev2, devback) |
| GT5-GOES-ON-AFTER-FAILURE | minor | after a failed first step `lab/github-update-test.sh` ran on for half an hour and printed ok lines for things that never happened (the verdict stayed FAIL) | **fixed** on main: it stops when GitHub does not serve the tested images, and when the new version does not run |
| GT5-PLAIN-HELPER-STATUS | minor | its step "the helper sets the address again" did not judge the helper's status | **fixed** on main |
| R5M-03 | minor | the stand-in for pkexec kept the environment and took any shell, so what the helper does for the real pkexec was not tested | **fixed** on the developer branch (d1f3d5d): a stricter stand-in that clears the environment and can refuse; scenario rootpolicy) |
| R5M-04, R5M-07 | minor | no scenario ran the words on a PC with the NVIDIA image, nor hold's question, hold from the boot menu and `dev` as the end of a hold on the developer builds | **fixed** on the developer branch (d1f3d5d; scenarios nvidia, devask, devhold, dev2) |
| R5M-05, HARN-5 | minor | the branch "already follows" ran only with the answer yes and with the running entry in place 1; a helper with a fixed `set-default 1` passed | **fixed** on the developer branch (d1f3d5d; scenarios story2, place2, sameimage; unit case with place 2 in 62c1fab) |
| R5M-06 | minor | no scenario had a kernel parameter loaded for the next start | **fixed** on the developer branch (d1f3d5d; scenarios kargs, kargsheld) |
| R5M-08, R5M-09 | minor | local changes only with the answer no; no unknown word, no yes in capitals, no version twice in the boot menu | **fixed** on the developer branch (d1f3d5d; scenarios pending, local2, words, twice) |
| R5M-10, HARN-10 | minor | the line "registry check" printed an error in every scenario of a passing run | **fixed** on the developer branch (d1f3d5d: `--no-tags`) |
| HARN-3, HARN-4 | minor | the helper ran as root with a pkexec that only printed; three facts "after the restart" could not fail if the fact before them passed | **fixed** on the developer branch (d1f3d5d) |
| HARN-6 to HARN-9 | minor | a hung scenario could hang the release build; a try with `--tree` overwrote the release's evidence file; a failed helper test left an older good record; one total minimum for all scenarios | **fixed** on the developer branch (d1f3d5d) |
| HARN-11 | minor | no evidence file showed one of the helper's four questions | the helper prints them also when the answer comes from a pipe (62c1fab); **fixed** on the developer branch (d1f3d5d): each question is judged with its answer |
| Hands-on session (E-055) | | three texts on the screen: Bazzite's terminal greeting names `ghcr.io/ublue-os/bazzite:stable` as the image; Bazzite's updater app calls the image "bazzite:stable" and shows the Bazzite base's date as the last update; before the packages were public, `hold` passed on bootc's long "unauthorized" message without a plain word | greeting and message **fixed** (62c1fab; the build check stops a greeting that names Bazzite's image again). The date stays the base's **on purpose**: with it a PC with local rpm-ostree changes can follow a version that is taken back within one base ([experiment](taken-back/)). The name belongs to the open item about Fedora's and Bazzite's names |

## Independent check of the merged helper test (10 December 2026, of d1f3d5d)

After the fifth review's scenarios and fixes were merged (d1f3d5d, which is in 0.1.7), a separate agent checked the merged test without changing it: it ran it unchanged
(PASS, 241 facts in 28 scenarios), put 39 faults into copies of the current helper one at a time, and looked for checks that say ok when the state is wrong.
**38 of the 39 faults were caught**: all 31 that had got through the old test (adapted to the current helper), the three that the change 62c1fab could bring in
(a failed switch that ends with status 0, the ", build" part of a name dropped, the answer not printed), the repaired R5M-01 turned back (g02r), and four more.
**No false pass** was found; every control that had to fail did. Verdict: good with remarks.

| Remark | What | Status |
|---|---|---|
| fault nd | a helper that prints the answer a second time when it is typed on a terminal passes: every scenario answers through a pipe | cosmetic; open (one question answered on a pseudo-terminal would cover it) |
| `--only` without `--tree` | a try of one scenario against an image's own helper stopped at its last line with status 1 (under `set -e` an assignment takes the status of its last command substitution); no wrong PASS | **fixed** (the label line ends each test with `\|\| true`); one scenario tried: it ends with its RESULT line |
| a release record of another image | `release-all.sh` continued on any `RESULT: PASS` in `evidence/M4/VERSION/helper.txt`, also one written by a full run with an older image | **fixed**: a continuation also requires that the record's first line names `localhost/tgos:VERSION` with its image id, as a release run writes it (no `--tree`, no `--only`) |
| HARN-4, three facts | in story, devplain and followmenu the fact after the restart can fail only together with the check before it (whose entries must not change) | the comment is wrong there; the check before it covers the state. Open: reword |
| single nets | eight faults are caught by exactly one fact, and the unit tests alone miss eleven of them; the sceptics' unit cases are not written yet | open, for the next version |
| HARN-7 unit test | it checks the text of the evidence-file rule, not what the script does | open |

## Where it is tested

- Unit tests: `tests/test_update_source.py` (95 tests in 0.1.6), run in every release build.
- The release run of 0.1.6 in the lab (update, refusals, rollback, fallback, installation): `evidence/M5/0.1.6/`.
- The real way from GitHub, once 0.1.6 is published: `lab/github-update-test.sh`, evidence `evidence/M5/0.1.6/github-update.txt`.
- The scripts that sign and publish, with the real skopeo against a test registry: `lab/github-scripts-test.sh` ([0.1.6](../../M4/0.1.6/github-scripts.txt)).
- The helper with the real bootc, ostree and rpm-ostree: `lab/image-helper-test.sh` on the developer branch, part of every release build from 0.1.7 on.
- What a PC does when a version is taken back, with the real programs: [taken-back/](taken-back/) (E-055).
