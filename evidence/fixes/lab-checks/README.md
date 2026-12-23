# The programs that run cases in whole VMs (E-723, KI-411)

Everything here is UNIT, 2026-12-23: the lab's own code ran with stand-ins for the PC. No VM was started. The faults were in the lab only, not in the
image. A refusal says something only when its reason is seen, or when the same request works for the one who may make it. The checks below
asked for neither, or an answer was lost. "Old code" is `dev` at 3ee4245a.

| Where | What passed before | What it asks for now | A recorded answer that the new form takes |
|---|---|---|---|
| `lab/key-cases.py`, 9.8, 9.6, 9.7 | "two", signed with a revoked key, was left out because it is older; nobody looked at its signature, and TGOS's sentence about that has the word "signature" in it. With the registry down, the line of the try before counted | the reason of this try, in the words of `bootc` or of TGOS. TGOS's question is taken away for "two", so the signature alone has to stop it | the three reasons: [text](../../edge-cases-1.0/vm/the-registry-answers-with-old-or-wrong-data.txt), and the same case, 9.6 and 9.7 on [0.1.10's build](../../M4/0.1.10/cases/README.md); TGOS's words and the drop-in that takes the question away: [text](../older-update/vm/this-build.txt). **The changed case as a whole has not run in a VM**, and the recorded runs are older than D-304 |
| `lab/edge-cases.py`, "SELinux refused nothing" in the cases that ask for it | no denial, because nothing was written down or SELinux was off | `Enforcing`, and at least one audit record of this start | all 21 recorded counts in 16 outputs have records, the smallest 0 in auditd's log and 66 in the journal; `Enforcing` stands in the six of full disks ([one](../../edge-cases-1.0/vm/full-disk.txt)). The case about fs-verity has no recorded count |
| 11.8, the lost firmware settings | any failed verdict: the words "Secure Boot" stand in every output of `tgos status` | `SB-1` among the failing checks | `failing: MB-2, SB-1, SB-2, K-1, K-10`: [text](../../edge-cases-1.0/vm/a-firmware-update-that-loses-the-settings.txt) |
| 11.3, two identical computers | "the copy does not take the saved result for its own" was true of the original too: no verifier's key was pinned, and both had started anew | the key is pinned, and the PC that was judged takes the result before the copy is made | the copy's answer: [text](../../update-recovery-edges/out/vm/two-identical-computers.txt). **The answer before it has not been asked in a VM** |
| 3.9, a disk with read errors | every exit code of `tgos status` but 0, also a crash and a lost connection | 3, the healthy answer in a VM | exit 3: [text](../../edge-cases-1.0/vm/a-disk-with-read-errors.txt) |
| KI-266, the firewall | a call that works for nobody | root makes the same two calls, and they work | the good answers of both calls, made by a program on 0.1.8: [text](../ask-first/vm/asks-0.1.8.txt). **Root's calls have not run in a VM** |
| the outputs of all cases | they named a version number, which several builds and both editions share | the digest, the edition and the build of the image that the PC runs, and the image that the updates were made from | the two commands behind it are in many outputs. The new line has not run in a VM |
| `main` of the three programs | an answer that a case could not read stopped all later cases (exit 1, so nothing passed wrongly) | that case fails, and the next one runs | |
| `lab/github/run.sh kernel-layer` | exit 0 although a run did not start or had no end | exit 1, after the measurements | |
| `lab/long-run.py` | a failed hour was forgotten when the same part could not keep its state, because the next machine repeats that part | the run ends as failed. Without a failed check the next machine repeats it as before. The format of the kept state is unchanged | |

## The tests

| Test | Old code | Now |
|---|---|---|
| `tests/test_lab_case_reasons.py` | 28 failed, 11 passed (the healthy PCs and other controls) | 39 passed |
| `tests/test_key_refusals.py` | 4 failed (all of 9.8), 4 passed (9.6 and 9.7, whose refusals were sound) | 8 passed |
| `tests/test_lab_github_run.py` | 1 failed (`kernel-layer`), 5 passed | 6 passed |
| `tests/test_long_run_lab.py` | 3 failed (the image's name, and the two new ones with a failed check), 10 passed | 13 passed |

The stand-ins in `tests/test_edge_cases_lab.py` give the answers that the stricter checks ask for; no check there was taken away.

## What is left

`Vm.out` gives only a command's text, so a lost connection, a time limit and "nothing found" look the same to it. Some single checks still pass on an empty
answer, among them: the drivers that are not loaded for a foreign disk, the list of programs that use io_uring, the
second account of Homebrew, how often a card reader is asked, the build's list of root's sockets, and the parts of the kernel that are closed (General
mode). An error in `Vm.out` for every lost connection would close them all, but only a VM shows which commands lose their connection on purpose.

Three counter-checks for the next run in a VM, each of which must fail: the registry stopped before "two"; `firewalld` masked before KI-266's case; `setenforce 0`
in a case that asks what SELinux refused.
