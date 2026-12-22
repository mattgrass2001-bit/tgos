# E-374: independent review of K-12 and `tools/kernelmodules.py`

An independent reviewer (a separate agent that had not written the code) read the first version of the change (commit
`3cbd95d` on `wip/ima-report`) with the brief "review this change", and wrote tests that state the expected behaviour
and fail where the code differed: [test_review_k12.py](test_review_k12.py), run against that first version. The made-up
path `/var/home/alice/...` in it is test data, not a person's.

Each point below was taken. Each now has a test in `tests/test_kernel_modules.py` (named `test_rk...`) that fails on the
first version, and a planted fault ([../planted-faults.txt](../planted-faults.txt)).

| Point | What the first version did | What it does now |
|---|---|---|
| RK12-1 | After a loaded IMA policy (`ima_policy_loaded`), or on a start with `ima_policy=tcb`, any file the policy measured (for example a program in `/usr/bin`) was an unlisted entry and gave `fail`: a false failure on an honest PC | An unlisted entry gives `fail` only when nothing before it leaves the result open and the measured command line carries no IMA word other than `ima_policy=critical_data`. Otherwise the result is `unknown`. An unlisted module before the first opener still fails |
| RK12-2 | Many violations or other buffers made the result grow without limit | Every list in the result holds at most 20 items; the counts stay exact |
| RK12-3 | A list with an entry the loader could not read (skipped) was still used, so a withdrawal in the skipped part was lost | A list with a skipped part judges nothing: K-12 is `unknown` |
| RK12-4 | The registry reader kept the digest of a module that a later layer removed by replacing a directory with a file, by an opaque marker at the image's root, or by writing a file through a symbolic link | A member replaces the whole subtree below its path; an opaque marker at the root drops everything below it; a write through a link that lies in, or leads to, the modules directory or a directory above it is refused (the tool stops) |
| RK12-5 | A whiteout also removed a file that the same layer added | A whiteout removes only what lower layers added |
| RK12-6 | `ima_tcbx` and `ima_tcb=0` were not seen as IMA words | `ima_tcb` is matched by prefix, as the kernel's `__setup` matches it (`init/main.c`) |
| RK12-7 | An unlisted entry's whole path reached the result, so a home directory could be shown | An entry is named by its file name only, cleaned to printable ASCII and 80 characters |
| RK12-8 | Not a code fault: one list per kernel covers both images and every release of that kernel, and a signed custom IMA policy that drops the critical-data rule is not visible | Written down in [D-133](../../../../docs/decisions.md#d-133) (decision item 1, consequences) |

The reviewer also tried to turn an unlisted entry into `pass` or `warn` by giving it another template name (the name is
not covered by the entry's digest). Every template name of IMA and made-up ones were tried: none hid the entry
(`test_relabelling_a_template_never_hides_an_unlisted_entry`).
