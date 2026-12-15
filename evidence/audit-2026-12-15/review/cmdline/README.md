# Independent review of the CMD-1/CMD-2 fix (2026-12-15)

**Level: UNIT.** A cloud container (Python 3.13), no VM, no lab, no TPM. How systemd, dracut and kmod read the line was read in
their sources, not run.

An independent reviewer, who did not write the fix, tried to break the first fix of the audit findings CMD-1 and CMD-2:
commit `af00eb9` on the branch `local/fix-cmdline`, mainly `src/tgos/policy/cmdline.py`
([fix record](../../fixes/cmdline.md)). The reviewer read the sources of the three readers, compared the fix's ports with them,
fuzzed the ports against transcriptions of those sources, replayed attacks through `appraise()` of
`tests/test_cmdline_semantics.py`, and planted 16 faults to see which ones the fix's tests catch.

**Verdict: needs fixes.** The second round of the fix answers every finding; see
[the fix record, section "Independent review and second round"](../../fixes/cmdline.md#independent-review-and-second-round).

## Findings

Severity as in the [audit](../../README.md#findings): critical means a false `met`.

| Id | Severity | What |
|---|---|---|
| RC-1 | critical | kmod 34 ends a `module.param=value` option at space, newline, tab, vertical tab, form feed and return (the same since kmod 30). The port `kmod_kcmdline()` ended it only at space and newline. The GRUB argument `-- "x=1<TAB>vfio.enable_unsafe_noiommu_mode=1"` (also `\v` `\f` `\r`; also the `vfio_pci`, `kvm`, `kvm_intel`, `virtio_mmio.device` and `kgdboc` words; without `--` through an alias, `x=1<TAB>char-major-10-232.nx_huge_pages=off`) gave K-6 pass and `met`. |
| RC-2 | critical | `dracut-getarg` splits with `kernel_isspace()`, the kernel's character table, which includes 0xA0. The port `dracut_getarg_split()` used the C library's `isspace()`. `-- -- x<U+00A0>rd.break` (also `rd.shell`, `rd.break=pre-pivot`) gave `met`. The first record also named the wrong file: it is `src/util/util.c`, not `modules.d/80base/dracut-util.c`. dracut 111 no longer reads the old names `rdbreak` and `rdshell`. |
| RC-3 | medium | Test gaps. `tests/test_audit_cmdline.py` caught 10 of the 16 planted faults of `mutants.py`; M5, M6, M7, M8, M11 and M16 survived (run again in the second round: [output](../../fixes/cmdline-mutants-on-af00eb9.txt)). The reviewer wrote four tests that pass on the fix and catch M6, M7, M8 and M16. |
| RC-4 | low | systemd reads `/proc/cmdline` with its trailing newline. An unclosed quote takes the newline into the last word: `systemd.debug_shell=0<NL>` is no boolean, and the debug generator then turns the shell on. The port read the line without the newline. Not shown to be reachable through GRUB. |
| RC-5 | low | `evidence/audit-2026-12-15/fixes/recorded_lines.py` skipped `tests/*.py` and event logs stored base64 inside JSON. `recorded_lines_holes.py` found 2 lines it missed (both with the same findings on the old and new code). |
| pre-existing | critical by the audit's scale, outside the first fix's scope | On a line without `tgos.mode=protected`, `systemd.wants=debug-shell.service` starts the same root shell as `systemd.debug_shell`, which K-6 counts on every line, but K-6 passed and the verdict was `met` (`preexisting_wants.py`). |

## Files

All files are the reviewer's, copied on 2026-12-15. Only their absolute paths were changed: the review tree is now the
repository's root (`.`, or `tests` for its tests), and the reviewer's scratch folder is this folder. In `mutants.py` and
`fix_check.py` the root became `Path(".").resolve()`, so that their copies of `src/` can link to `data/`. Run everything from
the repository's root with `PYTHONPATH=src`.

| File | What it is |
|---|---|
| [`test_review_cmdline.py`](test_review_cmdline.py), [`conftest.py`](conftest.py) | The reviewer's 56 tests. `PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/review/cmdline/`. On `af00eb9`: 50 failed, 6 passed (the RC-3 tests) ([output](../../fixes/cmdline-review-own-tests-on-af00eb9.txt)); on the second round: 56 passed ([output](../../fixes/cmdline-review-own-tests-on-new.txt)). |
| [`ref_ports.py`](ref_ports.py) | Python transcriptions of the C code: kmod 34 `kmod_config_parse_kcmdline()`, dracut-ng 111 `next_arg()` with `getcmdline()`'s joining, systemd 262 `extract_first_word()`. |
| [`fuzz_ports.py`](fuzz_ports.py), [`fuzz_ports2.py`](fuzz_ports2.py), [`fuzz_systemd.py`](fuzz_systemd.py) | Differential fuzzing of the ports against `ref_ports.py`. `fuzz_ports2.py` takes the first round's known differences out of the comparison, so it fits only the first round's ports. |
| [`explore1.py`](explore1.py), [`explore2.py`](explore2.py), [`explore3.py`](explore3.py) | The attacks of RC-1 and RC-2 replayed through `appraise()`. |
| [`honest_lines.py`](honest_lines.py) | 38 honest lines (Fedora, Bazzite and TGOS words, quoted values in GRUB's forms): K-6 on `e091fe0` against the fix. |
| [`perf.py`](perf.py) | Time of K-6 on crafted lines of the maximum length, and the growth of the readers at 2x and 4x the length. |
| [`preexisting_wants.py`](preexisting_wants.py) | The `systemd.wants=debug-shell.service` case. |
| [`recorded_lines_holes.py`](recorded_lines_holes.py) | RC-5: lines that `recorded_lines.py` did not collect. |
| [`recorded-lines-review-tree.txt`](recorded-lines-review-tree.txt), [`recorded-lines-suggested-fix.txt`](recorded-lines-suggested-fix.txt) | `recorded_lines.py` on the fix and on the fix with the reviewer's suggested changes: identical. |
| [`mutants.py`](mutants.py) | 16 planted faults (M1 to M16), each in a scratch copy of `src/`, run against `tests/test_audit_cmdline.py`. |
| [`fix_check.py`](fix_check.py) | The reviewer's suggested fixes for RC-1, RC-2 and RC-4, applied to a scratch copy of `src/`. |

Three scripts (`honest_lines.py`, `perf.py`, `recorded_lines_holes.py`) compare with the code before the fix. They read it from
`old/cmdline_old.py` here, which is not committed: create it with
`git show e091fe0:src/tgos/policy/cmdline.py > evidence/audit-2026-12-15/review/cmdline/old/cmdline_old.py`, and delete it
afterwards (`recorded_lines.py` reads Python files too). `mutants.py` and `fix_check.py` write their scratch copies into `mut/`
here; delete it afterwards. Neither folder belongs in the repository.

## The sources the reviewer read

The reviewer fetched these files on 2026-12-15 and kept them outside the repository. They are not committed (they are other
projects' code). Get them from the projects' tags:

- **kmod v34:** `libkmod/libkmod-config.c` (`kmod_config_parse_kcmdline()`, `kcmdline_parse_result()`), `libkmod/libkmod-module.c`,
  `shared/util.c` (`underscores()`, `read_str_safe()`); for comparison `libkmod/libkmod-config.c` of v28, v30, v31, v32 and v33.
- **dracut-ng 111:** `src/util/util.c` (`dracut-getarg`, its copy of `next_arg()` with `kernel_isspace()`), `dracut-lib.sh`
  (`getcmdline()`, `getarg()`, `getargbool()`) and `pre-pivot.sh` of the 80base module. The reviewer reports the same
  `kernel_isspace()` in dracut 055, 059 and 105; only the 111 files were kept.
- **systemd v262:** `src/basic/extract-word.c`, `src/basic/proc-cmdline.c`, `src/basic/strv.c`, `src/basic/string-util.h`,
  `src/fundamental/string-util-fundamental.h`, `src/debug-generator/debug-generator.c`, `src/systemctl/systemctl-switch-root.c`,
  `src/core/kmod-setup.c`.

The second round of the fix read the same copies, and also `src/core/main.c` of systemd v262 (fetched on 2026-12-15, not
committed) for `systemd.unit=` and `--unit`.
