# The programs that run cases in whole VMs (E-723, KI-411)

The tables here are UNIT, 2026-12-23: the lab's own code ran with stand-ins for the PC. The changed cases then ran in whole VMs ([outputs](vm/README.md), VIRTUAL, E-736). The faults were in the lab only, not in the
image. A refusal says something only when its reason is seen, or when the same request works for the one who may make it. The checks below
asked for neither, or an answer was lost. "Old code" is `dev` at 9e43ee80.

| Where | What passed before | What it asks for now | A recorded answer that the new form takes |
|---|---|---|---|
| `lab/key-cases.py`, 9.8, 9.6, 9.7, and the change to keys that are nowhere online (9.4, 9.6) | "two", signed with a revoked key, was left out because it is older; nobody looked at its signature, and TGOS's sentence about that has the word "signature" in it. With the registry down, the line of the try before counted | the reason of this try, in the words of `bootc` or of TGOS. TGOS's question is taken away for "two", so the signature alone has to stop it | the three reasons: [text](../../edge-cases-1.0/vm/the-registry-answers-with-old-or-wrong-data.txt), and the same case, 9.6 and 9.7 on [0.1.10's build](../../M4/0.1.10/cases/README.md); the three refusals of the change of keys: [text](../../update-keys/out/vm-no-key-on-github.txt); TGOS's words and the drop-in that takes the question away: [text](../older-update/vm/this-build.txt). The recorded runs of 9.8 are older than D-304. The changed case in a VM: [19 of 19 checks](../../together/vm/the-registry-answers-with-old-or-wrong-data.txt) |
| `lab/edge-cases.py`, "SELinux refused nothing" in the cases that ask for it | no denial, because nothing was written down or SELinux was off | `Enforcing`, and at least one audit record of this start | all 21 recorded counts in 16 outputs have records, the smallest 0 in auditd's log and 66 in the journal; `Enforcing` stands in the six of full disks ([one](../../edge-cases-1.0/vm/full-disk.txt)). The case about fs-verity had no recorded count; [now it has](vm/an-update-while-the-files-get-fs-verity.txt), 584 and 703 |
| 11.8, the lost firmware settings | any failed verdict: the words "Secure Boot" stand in every output of `tgos status` | `SB-1` among the failing checks | `failing: MB-2, SB-1, SB-2, K-1, K-10`: [text](../../edge-cases-1.0/vm/a-firmware-update-that-loses-the-settings.txt) |
| 11.3, two identical computers | "the copy does not take the saved result for its own" was true of the original too: no verifier's key was pinned, and both had started anew | the key is pinned, and the PC that was judged takes the result before the copy is made | the copy's answer: [text](../../update-recovery-edges/out/vm/two-identical-computers.txt). Both answers in a VM: [25 of 25 checks](../../together/vm/two-identical-computers.txt) |
| 3.9, a disk with read errors | every exit code of `tgos status` but 0, also a crash and a lost connection | 3, the healthy answer in a VM. Otherwise the output has what `tgos status` said: the 4,000 sectors lie by chance | exit 3: [text](../../edge-cases-1.0/vm/a-disk-with-read-errors.txt) |
| KI-266, the firewall | a call that works for nobody | root makes the same two calls, and they work | the good answers of both calls, made by a program on 0.1.8: [text](../ask-first/vm/asks-0.1.8.txt). Root's calls in a VM: [24 of 24 checks](../../together/vm/what-root-does-without-a-password.txt) |
| the outputs of all cases | they named a version number, which several builds and both editions share | the digest, the edition and the build of the image that the PC runs, and the image that the updates were made from | the line "the PC runs" of each [output](vm/README.md), and its first line |
| `main` of the three programs | an answer that a case could not read stopped all later cases (exit 1, so nothing passed wrongly) | that case fails, and the next one runs | |
| about 60 checks for "nothing found": closed parts of the kernel, disks and cards that are not mounted, what has failed, what a log does not say, and whether this is a new start | a lost connection or a time limit, because `Vm.out` gives only a command's text | an answer: `Vm.answer` ends the case as failed without one. Where one exit code is the good answer, the check names it | the questions are the same as before; only an answer that did not come counts differently |
| `lab/github/run.sh kernel-layer` | exit 0 although a run did not start or had no end | exit 1, after the measurements and the runs' own words | |
| `lab/github/run.sh part` | half of what the next machine needs was handed on when the disk was full, and each later machine would have failed to unpack it | it is deleted, and the next machine takes the part before | |
| `lab/long-run.py` | a failed hour was forgotten when the same part could not keep its state, because the next machine repeats that part | the run ends as failed. Without a failed check in this part the next machine repeats it as before. The format of the kept state is unchanged: we tried by hand, with the stand-ins, that the new program carries on and ends a run which the old one began | |

## The tests

| Test | Old code | Now |
|---|---|---|
| `tests/test_lab_case_reasons.py` | 28 failed, 11 passed (the healthy PCs and other controls) | 39 passed |
| `tests/test_key_refusals.py` | 13 failed (with the registry down 9.8 and "dev-thief", with another reason all eight), 7 passed | 20 passed |
| `tests/test_lab_github_run.py` | 4 failed (`kernel-layer`, half a part), 6 passed | 10 passed |
| `tests/test_long_run_lab.py` | 3 failed (the image's name, and the two with a failed check), 11 passed | 14 passed |
| `tests/test_edge_cases_lab.py`, one lost answer each | 57 failed | 57 passed |

The stand-ins in `tests/test_edge_cases_lab.py` give the answers that the stricter checks ask for; no check there was taken away.

## What is left

We ran each case of `lab/edge-cases.py` with the stand-ins and took away one answer at a time, without the five cases that take as long as they are told. What still passes then:
lines that are only printed, questions by which a case chooses its way (for example whether the version is from before a fix), and orders whose effect a stand-in does not need.
The case that starts the PC until one start waits still takes a lost journal for "this start did not wait": an error there would end hours of starts for one lost connection.

The three counter-checks that this record asked for (no way to the registry before "two", `firewalld` masked before KI-266's case, `setenforce 0` in a case that asks what SELinux refused) ran in VMs, and each failed at the check in question: [counter-checks](vm/README.md#counter-checks).
