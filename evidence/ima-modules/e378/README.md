# E-378: a renamed IMA template never makes K-12 better (KI-136)

UNIT, in a cloud container on `dev` after E-377, 2026-12-22. Nothing here ran on a PC or in a VM.

## Question

An IMA entry's template name is outside the digest that the kernel extends into PCR 10 (KI-136). The attester can
rename any entry, and the list still replays to the quoted PCR 10. KI-136 said that only the `boot_aggregate` seal reads
an entry's fields. Since E-374, check K-12 reads file and buffer measurements too, and it takes the field layout from the
template name. Can a rename make K-12 better?

## Answer

No. A rename can leave an entry as it was, make it unreadable, or turn its digest into another one. K-12 counts a module
as known only by a digest that the release's list holds, and it reads a buffer entry only when the entry's digest is the
SHA-256 of its buffer (the kernel's own rule for `ima-buf`). So a rename cannot make a module known. It can turn `fail`
into `unknown`: an entry made unreadable before the unknown module leaves the result open, as an entry that root appends
does ([D-133](../../../docs/decisions.md#d-133)). It never gives `pass` or `warn` where the list gave neither.

Linux v7.3 writes `ima-buf` for every buffer measurement unless a policy rule names another template
(`security/integrity/ima/ima_main.c` `process_buffer_measurement()`: `ima_template_desc_buf()`, then the rule's template from
`ima_get_action()`), and the default template for files (`ima_template_desc_current()`). K-12 does not ask for those names:
a rename that it would refuse is one it reads as unreadable already, so asking would not change a result.

## Results

- `tests/test_kernel_modules.py::test_ki136_a_renamed_entry_never_makes_k12_better` renames each entry of the 0.1.8 list in
  turn to 20 names (known templates, field formats in other orders, two-field formats with `buf`, unknown names). It does so
  for the genuine list, the list with an unknown module, and the list with critical data. For each rename the count of
  known modules does not grow; for entry 1 and the last entry the whole evaluation runs, and K-12 never reaches `pass` or
  `warn` from a worse result. The existing `test_relabelling_a_template_never_hides_an_unlisted_entry` (E-374) tries every
  label on the unlisted entry itself.
- [planted-faults.txt](planted-faults.txt): 2 of 2 planted faults are caught by the new test
  ([tools/planted_faults.py](tools/planted_faults.py)). Without the check that a buffer's digest is its buffer's SHA-256,
  the unknown module renamed to `d-ng|buf` gave `warn` instead of `fail`. Without the open result for an entry with no
  readable digest, a rename hid the unknown module. K-12's earlier tests catch both too.
- The new test passes on the code it was written against (it adds no fix); it is a guard.

## Not shown

- A rename by a real attester. This is a model over the 0.1.8 vector's list.
