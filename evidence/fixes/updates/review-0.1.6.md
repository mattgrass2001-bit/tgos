# Reviews of the update path of 0.1.6 (updates from GitHub)

Two independent reviews read the update path before anything was published: the image's rule for signatures, the helper
`ujust tgos-updates`, the installer, Bazzite's updater (`uupd`), the GitHub workflow and the lab's release run. Each finding
had to name evidence (file and line, or an experiment) and a scenario. In the second review, four findings were checked
again by sceptics who tried to refute them; all four held. The reviewers changed no project file; their experiments ran in
throw-away containers and in the scratchpad.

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

## Where it is tested

- Unit tests: `tests/test_update_source.py` (70 tests), run in every release build.
- The release run of 0.1.6 in the lab (update, refusals, rollback, fallback, installation): `evidence/M5/0.1.6/`.
- The real way from GitHub, once 0.1.6 is published: `lab/github-update-test.sh`, evidence `evidence/M5/0.1.6/github-update.txt`.
