# The checks before and after a release (E-970; D-485 to D-489)

2026-12-24. A search for cases in which something goes wrong and nobody is told found ten in our own tools for a release. We read the cause of each in the code first; all ten were as described. UNIT, and a rehearsal of the changed stages in VMs (VIRTUAL).

| What went wrong | Now |
|---|---|
| A version in which a service of the system fails at each start passed the release run. "degraded" stood in the log, and nothing read it | Each start of the new version in the release run is judged ([D-485](../../../docs/decisions.md#d-485)) |
| 25 unit tests left themselves out in the release build of 0.1.10, because four programs were missing in the lab, and the build passed | A test may be left out only for a reason that stands in a list ([D-487](../../../docs/decisions.md#d-487)) |
| The NVIDIA edition was started once. Its failed units, its services that start again and again and its rule for signed updates were not judged, and nobody updated the published one | They are judged, and a new stage updates it and goes back ([D-486](../../../docs/decisions.md#d-486)) |
| "Re-run" on the run that made an older version `stable` gave that version to all PCs again | It moves nothing. The way back needs the name of the version that is taken back ([D-488](../../../docs/decisions.md#d-488)) |
| "Re-run" on an older run of `dev` made that build the newest again | Only the newest commit of `dev` is published (D-488) |
| When the registry did not say what `stable` gives, the comparison with it was left out | The run stops (D-488) |
| When the registry failed between the two editions, nothing said that they were different now | The message says which version each edition gives now, and the next run finishes the move (D-488) |
| A second newer Bazzite changed the text of the open issue on GitHub, and nobody got a message, also when it had an urgent repair of the kernel | Each newer base gets a comment, which GitHub sends as a message |
| The documented search for personal data found 7 of 23 made-up lines, such as Linux tools print them | `tools/personal-data.py` finds all of them, and more kinds ([D-489](../../../docs/decisions.md#d-489)). It reads the whole repository in each run of the unit tests, and found no person's data that was not known before |
| Nothing noticed when the README, the guide or the help page did not name the newest version | `tools/newest-version.py`: a test that fails as soon as one of the pages names the new version and another does not, and the last step of a release, which wants all of them. The steps for publishing name each place, and now fit each other |

## What was run

- [old-code.txt](old-code.txt): the changed tests on the code from before. 35 of them fail there. The tests of the three new tools cannot run there at all.
- [github-scripts.txt](github-scripts.txt): `lab/github-scripts-test.sh`, the publishing scripts with the base's own `skopeo` against a registry of the lab, with throw-away keys. A registry that answers some requests with an error is among its 88 checks.
- A second review tried to break the change before it was merged. It found 44 things to repair, among them a repeated run that could still move `stable` back after a later move had stopped halfway, and starts of the release run that nobody judged. The tests for these repairs fail on the code from before them.
- [tests/test_together_releases.py](../../../tests/test_together_releases.py) runs the whole scripts of the release run with stand-ins for VMs and images: a version with a service that fails, and one whose NVIDIA edition does not update, do not get past step 2.

- The stages of the release run with this change's own images, in VMs on two of GitHub's machines (VIRTUAL, commit `5c4f080c`, LAB keys and a LAB registry; no release run, and nothing was published):
  - [rehearsal/desktop.txt](rehearsal/desktop.txt): `update`, `fallback`, `runtime` and `leave` pass, and each start says "running". Then the same VM got a service that fails at each start (`lab-fails.service`), and the stage `runtime` refused it: "RELEASE TEST: FAIL".
  - [rehearsal/nvidia.txt](rehearsal/nvidia.txt): `update`, `suite`, `nvidia` and the new `nvidia-update` pass. The last one took the published NVIDIA image of 0.1.10 from GitHub's registry, updated it to this build and went back. After each start only the two units had failed that need a card.
  - In that log the line about services that start again says "not more than 2 times: highest 5". The five are `nvidia-cdi-refresh.service`, which needs a card and was given up. The line names it now.
- The unit tests as step 1 runs them, in the lab's container on another of these machines ([first run](rehearsal/step-1-first.txt), commit `5c4f080c`; [second run](rehearsal/step-1-second.txt), `24caa3a9`). Both failed, so step 1 would have stopped the release run of 0.9. The container lacked two libraries, and some tests held only where nobody had a journal or where `sh` is not bash:

  | What failed there | Cause | Now |
  |---|---|---|
  | 48 tests that build a program with `-fsanitize` | `libasan` and `libubsan` were missing in the container | They are in it, and a failed step 1 names the tests |
  | 37 tests of the look's start at the login | `sh` is bash on Fedora and on TGOS, and dash on the machines where the tests run otherwise. Bash lists a variable of its own, `PIPESTATUS`, and the test took it for a name that our script leaves behind | The test knows the variable |
  | A `journalctl` that never answers, for `tgos why` | The test allowed 5 seconds. Where the account may read the system's journal, as in the container and on a PC, the program asks three times and waits 3 seconds each (20 on a PC). It never used more memory | The test has a readable journal everywhere, and allows three questions |
  | The lab's made-up controller | The test used 99 as the number of a file that does not exist. Late in a long run a real file gets that number | A number that no file gets |

  After the newest developer version had been merged, a run in a copy of the container found 19 more. In 17 of them the reason was again `sh`; one test wrote into the real `/var/lib/tgos` of the machine (two more did so without failing), and one counted the reasons for a skipped test. They are repaired too. On December 29 all unit tests passed in such a copy (UNIT, commit `96d01a39`, [the ends of the logs](rehearsal/step-1-copy.txt)).

  Then console mode and other repairs came onto the developer branch, and 32 tests failed in the copy. 30 of them loaded a program with `load_module()`, which Python 3.15 no longer has: Fedora 45 and TGOS have 3.15, and the check of each pull request
  ran with 3.13. One signed with SHA-1 and an RSA key, which Fedora's OpenSSL refuses. These 31 are repaired. The last one failed everywhere, and it was right: a controller's press just before it was unplugged was no longer told (pull request 391).
  The check of each pull request now runs with Python 3.15 and with bash as `sh`, as TGOS does, so a test that holds only with another Python or `sh` fails before it is merged.

  Its first run on GitHub's machines found a fault in a program: `tgos-disk-health` called a disk "ok" when `smartctl` ended without an error and its answer said nothing about the disk. The test for that sends an answer nested 100,000 deep, which Python refused to read until now.
  Python 3.15 reads it where a program may use 16 MB of stack or more. The program now takes only an answer in which `smartctl` names itself, as it does in each. The new lines of the test fail on the code from before, and the whole file passes with 8 MB, 16 MB and without a limit (UNIT).

  The [third run](rehearsal/step-1-third.txt) of step 1 on one of GitHub's machines (commit `2526f037`, before the disk check and pull request 391 were in it): 25,038 tests passed and 2 failed, and the publishing scripts passed all 88 checks. One of the two was the controller's test. The other
  looked for open files with numbers up to 199, and late in the run the number that it waited for was higher. It now looks at all of them. With 260 more files open, the old test fails and the new one passes. The tests took 45 minutes there, one after the other.

  With these repairs and the newest developer version (commit `700285ab`), all 25,190 tests passed in a new copy of the container, and the 13 that were left out have a reason on the list (UNIT, [the ends of the logs](rehearsal/step-1-copy-2.txt)).
  The tests of console mode's screens had come in with that version. They need Qt, which the container has now. Without it they would have been left out for a reason that is not on the list, and step 1 would have stopped.

  Then 19 more changes came onto the developer branch, most of them at once. No test failed in the copy (27,075 passed, commit `9a53e158`), but step 1 would have stopped all the same: 170 tests of damaged memory cards were left out, because `exfatprogs` was only in the workflow of the pull requests and not in
  the lab's container. It is there now, and the 170 pass ([the ends of the logs](rehearsal/step-1-copy-3.txt)). A new test compares what the workflow installs with what the container has, so the next missing package fails in the pull request that brings it.

## What this does not show

- The stages ran on commit `5c4f080c`. TGOS's own look and the new sign-in came into the branch after that, so no stage of the release run has seen them yet.
- No release was published, signed or moved for this. The first run of the changed publishing workflow on GitHub is the next change of `stable` **[UNTESTED]**.
- The VMs have no NVIDIA card. What the driver does with one is not judged.
- The search finds no person's name and does not see into pictures. A serial number without a word that says so passes it.
