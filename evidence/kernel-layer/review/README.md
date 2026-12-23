# The second review (2026-12-23)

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
| 16 of 20 planted faults went unnoticed by the tests | More tests; [mutate.py](mutate.py) plants 17 faults, all noticed ([output](mutants.txt)) |

**A later check** of the second round (the Intel machine, both runs of a whole TGOS) computed those numbers again too. The counts and the copies of the logs held. Repaired after it: the two runs of a whole TGOS count different things and stood in one column, and the text named causes for single stops that the runs
do not show. Neither run recorded which page was refused. `whole.py` prints the register that holds the address (RDI) since; no run of a whole TGOS has used that yet.

The reading of Microsoft's code (E-570) was checked in a second reading: three points were corrected, and none of them changes the conclusion.
