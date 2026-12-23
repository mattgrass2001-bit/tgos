# The reviews (2026-12-23)

## Of the first round (E-570 to E-573)

A review apart from the work on the tools tried to break them and the first version of the record: it read them, computed every number again from GitHub's log, and ran cases of its own in the emulated machine. It is a review inside the project, not an outside audit.

**What held:** the main result. All 124 rows equal the log, and every number computes. The seal is the cause: with only the constants sealed, the write into the code went through again. All eight stopped attacks stopped at the stand-in's own copy instruction, all twelve stopped
ordinary changes in the kernel's `text_poke_memcpy`. The three attacks that "still worked" are no trick of the test.

**What was wrong, and is changed:**

| Finding | Change |
|---|---|
| "For good" was wrong. After a restart the guest's kernel lies elsewhere (its place is chosen anew), unsealed, and the run still said that nothing had changed. A memory balloon or a second mapping would get around the seal too; the tests use neither | The words; `whole.py` compares the start's id after each thing |
| When the guest did not say where its kernel lies, nothing was sealed and the run read "it still worked". No published run was such a one | `run.py` stops there, and each row names the sealed pages |
| Every internal error of QEMU was called "stopped by the layer", without a layer too. All published ones were genuine | Only KVM's refused write in a sealed guest is called so |
| Ordinary work that failed counted as "finished"; a kprobe on a name that this kernel does not have had shown "0 writes" | Each row has `worked` |
| "Nothing" lasted 0.0 seconds | It lasts ten seconds since |
| Several wordings: page writes are a lower bound, a driver's own code is not sealed, what the 95 % range means, 4 % instead of 3 % that could stay hidden | The words |
| 16 of 20 planted faults went unnoticed by the tests | More tests; [mutate.py](mutate.py) planted 17 faults, all noticed (it has grown since, see below) |

**A later check** of the second round (the Intel machine, both runs of a whole TGOS) computed those numbers again too. The counts and the copies of the logs held. Repaired after it: the two runs of a whole TGOS count different things and stood in one column, and the text named causes for single stops that the runs
do not show. Neither run recorded which page was refused. `whole.py` prints the register that holds the address (RDI) since; no run of a whole TGOS has used that yet.

The reading of Microsoft's code (E-570) was checked in a second reading: three points were corrected, and none of them changes the conclusion.

## Of the second round (E-574 to E-578)

Three reviews side by side, of the tools, of the claims and of the survey; for each a further one tried to refute what it had found. All apart from the work on the tools, and inside the project like the first.

**What held:** every result of the tables. All rows equal GitHub's logs, and the numbers come out again from scripts of the reviewers' own. The kernel's sources agree with the three steps, and the names of the places are right.

**What was wrong, and is changed:**

| Finding | Change |
|---|---|
| The turned switch was called ordinary work ("a program asks for the arrival times of packets"). The *attacker* turns it, and `check` lets it through | The tables and rows say so, and that the list cannot tell who turns a switch |
| "163,627 functions" are named places in the code; about 75,000 of them are functions. "9,740 switches" are 3,734 switches and 6,006 calls | The numbers |
| "No cost seen" sounded like the cost of checking. No code changed in those runs | The words: it is the cost of the layer while it waits |
| "One machine, one build" for the watched and the checked TGOS: they were two of each | The words |
| "The USB stick failed for a reason of the test": most likely TGOS held it back | The words, marked as inferred |
| "The program is `chronyd`": the requests are all its own, but the counts of single lines do not fit, and in E-572 nobody recorded who asked | "Most likely" |
| Missing limits: a driver's code is not watched, the guard never ran under a whole TGOS, a changed copy of a constant is open too | They are named |
| The report about Easy Anti-Cheat was on an Arm guest, not on a computed x86 processor, and two reports about other games were left out | The survey |
| Three lists of who asks for memory integrity lacked Ubisoft and IRONMACE | [requirements-matrix.md](../../../docs/requirements-matrix.md), [anti-cheat-trust-gap.md](../../../docs/anti-cheat-trust-gap.md) |
| A breakpoint may be left behind under `check`, and the kernel looks up its way on in ordinary memory | Named as a limit in the record and in `seal.c` |
| More than half of the places that a changeable call might lead to were padding or parts of functions | `rules.py` leaves them out; twelve cases were run again in the computed PC, with the same results ([after-review.jsonl](../emulated/after-review.jsonl)) |
| With `check`, a stop because the host did not let the layer write would have been called a refusal; no published row is one | `run.py` tells the two apart, and asks for the layer's own word |
| An attack that works under the layer gave no failure | It does now |
| The part of `seal.c` that acts had no test: 46 of 61 planted faults went unnoticed | [fake_kvm.c](../../../lab/kernel-layer/fake_kvm.c) answers in KVM's place, and more tests. [mutate.py](mutate.py) plants 89 faults, all noticed ([output](mutants.txt)) |
| In the two watched runs of a whole TGOS 3 of 2,764 lines name no changed byte; most likely those writes were counted twice. The audit's test failed now and then on a busy machine for the same reason | Lines without bytes are left out from now on; the published numbers stay as they were |

A further reader, inside the project too but with no part in this work or in the three reviews, then read the whole change and computed the numbers again from the kernel file and from the rows. All agreed. Changed after it: with the guard three attacks stay open and not two (an ordinary switch that the attacker turns
is the third); [architecture.md](../../../docs/architecture.md) said of all the kernel's own changes that they can be checked, which holds exactly for switches only; FACEIT's rule about virtual machines is marked as second hand; Rainbow Six Siege counts as "listed", because it is not confirmed that memory integrity is enforced there.
