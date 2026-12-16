# E-260: the second review of "systemd's measured-OS mode stays off" (D-115, review B1)

UNIT, in a cloud container, 2026-12-16. The change under review is `6c00777` (merged into `dev` with PR 167 as `e8ff90a`).
Its first review was the release thread's reading of the image part. This one is independent (Sonnet, a reviewer that
did not write it), with systemd v262's source (`units/`, `src/pcrextend/pcrextend.c`, `src/shared/efi-loader.c`,
`src/shared/condition.c`, `src/basic/proc-cmdline.c`, `src/core/load-fragment.c`, `src/tpm2-setup/`) and
`systemd-analyze condition` of systemd 255 for the matching rules.

## Findings

| Finding | What | Answer |
|---|---|---|
| RB1-1, low | systemd unquotes each word before `ConditionKernelCommandLine=tgos.mode=protected` compares it, so `tgos.mode="protected"` or `tgos.mode=prot''ected` run the barriers and TGOS's measurement. The cap script matched the raw text and stayed lenient there: with a TPM present, a failed cap would have let the shell start with PCR 11 open. A test claimed "strict wherever K-11 can pass" but tried only lines with the raw word | Fixed: the cap takes every quote and backslash out of the line before it looks for the word, a superset of both of systemd's readings. 274 lines built from the word with quotes and backslashes in every place are checked against `cmdline.systemd_split`, under `sh` (dash) and `bash` (the initrd's `/bin/sh`) |
| RB1-2, low | On a start without the word, the cap now really extends PCR 11 when a TPM answers, because the script sets `SYSTEMD_FORCE_MEASURE=1`; before B1 it was a no-op there | Intended and now written in D-115: it extends PCR 11 only (pcrextend.c's plain-word path) and touches nothing persistent |
| RB1-3, low | The drop-in tests compare the files' lines, not systemd's behaviour | Kept: the behaviour was read in systemd's source by the reviewer (below); the lab's step 8b on `c4ebea4` checks it in a VM |

No way was found for K-11 to pass on a start whose barriers did not run: K-11 needs the verifier's own reading of a
protected boot (`cmd.protected`) and the word in both of systemd's readings, and K-6 counts every word that makes PID 1 read
another command line (`container=`, the `SYSTEMD_*` environment words). The release thread's check of the fix named
`SYSTEMD_PROC_CMDLINE=`, which systemd 262 reads before `/proc/cmdline` (`proc-cmdline.c`): four spellings of it are now
in `tests/test_deployment_pin.py`, and each fails K-6 and so K-11.

## What the reviewer read and found sound

- An empty condition in a drop-in frees the whole list (load-fragment.c 3162-3166); the drop-ins restate the units' own
  path conditions; the barriers stay wanted by `initrd.target` and `sysinit.target`.
- `SYSTEMD_FORCE_MEASURE` is read before the command line in `efi_measured_os` (efi-loader.c 319-322); a unit's
  `Environment=` wins over `systemd.setenv=`.
- `ConditionSecurity=measured-os` is decided by PID 1 without that variable (condition.c 858), so the units that make
  persistent TPM objects (`systemd-tpm2-setup-early`, `systemd-tpm2-setup`, `systemd-pcrproduct`, `systemd-pcrnvdone`,
  `systemd-pcrosseparator`) and the other measured-OS units stay off on every start; the variable reaches only plain-word
  PCR 11 extends.
- The `lsattr` check reads the flags field only, so a `V` in a path does not count.

## Evidence

| File | What it shows |
|---|---|
| [REPORT.md](REPORT.md), [test_review.py](test_review.py) | the review and its three failing tests (they pass on the fix) |
| [old-code-new-tests.txt](old-code-new-tests.txt) | the new tests on `dev` `7b0aea0`, before the fix: 8 failed, 40 passed |
| [planted-faults.txt](planted-faults.txt) | 8 faults planted in the fix ([tools/planted_faults.py](tools/planted_faults.py)), all caught |

Not shown: a failed extension with a TPM present (D-115 already says **[UNTESTED]**), and the cap on a real initrd.
