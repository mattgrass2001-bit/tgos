# The kernel of a new base, named beside the list of boot files (E-1107, D-572, KI-725)

2026-12-29. Level: **UNIT**, plus the step run once on real images of Bazzite. No image of TGOS was built on a base with a new kernel, and no VM started one.

## What was wrong

The step for a new base, `tools/new-base.py`, could not bring a base with a new kernel through the unit tests ([KI-725](../../../docs/known-issues.md)). The image build needs the
repository to name the image's kernel, the only place for a kernel was an entry of `data/reference/boot-files.json`, and an entry needs an initramfs. So the step listed the
base's kernel with the initramfs that Bazzite made, under the name of the next version. K-10 would then take a start of the plain base for that version, and
`tests/test_own_report.py` refuses such an entry ([D-571](../../../docs/decisions.md#d-571)).

## What changed

A new kernel is named in `data/reference/base-kernels.json`, which the image build and two tools read and no check of a PC or of a verifier does
([D-572](../../../docs/decisions.md#d-572) has the rules and the rejected alternatives). The list of boot files is not changed by a new base at all.

## What was run

| What | Result | Output |
|---|---|---|
| `tools/bootfiles.py add --only-a-new-kernel` on a copy of the repository's list, with the kernel file and the config of 7.3.9-ogc2.1 from its package | Exit 0. The list has the same SHA-256 before and after, "8 entries, 0 problems", and the kernel is named beside it | [step-on-a-copy-of-the-list.txt](step-on-a-copy-of-the-list.txt) |
| `tools/new-base.py 0.9.0 --tag testing` in a scratch checkout, on Bazzite's `testing` of 2026-12-29 (desktop `testing-45.20261229.1`, NVIDIA `testing-45.20261229`, both with kernel 7.3.9-ogc2.1) | Exit 0 after 4 min 31 s. Both editions are named in `base-kernels.json`; `boot-files.json` is unchanged; the list of modules has the kernel (5,134 and 5,139 module files); two of the kernel's three tables are written; the step prints what is left | [new-base.log](new-base.log), [the file it wrote](base-kernels-of-the-try.json) |
| `tools/kernel-fixes.py --records` on that checkout, with the kernel project's CVE records of 2026-12-24 | Exit 0. 7.3.9-ogc2.1 is counted like 7.3.9-ogc1.1: 549 flaws repaired since, 3 that no finished version repairs | [kernel-fixes.log](kernel-fixes.log) |
| The two steps of the build's gate (`image/build/build.sh`, section 8b) on a tree with the kernel of 7.3.9-ogc2.1, without and with the name | Without the name: no entry, and the gate names the kernel as not in the list. With it: the entry `image build 0.9.0` for the kernel, and no problem | [gate-with-a-named-kernel.txt](gate-with-a-named-kernel.txt), [script](gate-with-a-named-kernel.py) |
| The whole unit test suite on that checkout | 3 failed, 24,398 passed, 444 skipped, in 53 minutes. None of the three is about the kernel's name. `tests/test_look_apps.py::test_the_list_was_made_for_the_base_of_today` asks for `packaging/apps/choose.sh` in a container of the new base, which is among the steps that the tool prints as left. `tests/test_together_devices.py::test_a_controller_that_leaves_takes_its_activity_with_it[a call still owed]` fails the same way on `dev` itself, without this change. `tests/test_games_not_answering.py::test_the_reading_process_keeps_nothing_open_and_its_end_is_an_error` counts the open files of the test's own process; it failed in the whole run and passed three times alone on the same checkout. Every test of the list of boot files, of the own report, of the step and of the kernel's repairs passed | [unit-tests-on-the-try.txt](unit-tests-on-the-try.txt) |

Three things about these runs:

- **The try set one guard of the step aside.** On that day Bazzite's two `testing` images had different build numbers, and the step refuses that ("the two editions are not the same Bazzite today"). [try.py](try.py) passes over this
  one reason when both kernels are the same, and every other reason still stops it. A real base change does not use it. In the log the checkout's path is replaced by `CHECKOUT/`.
- **The gate's tree is not an image of TGOS.** It holds the real kernel file and config of 7.3.9-ogc2.1 and, in the place of an initramfs that TGOS built, the initramfs of Bazzite 45.20261228. That is why the entry says `records_state False`.
  The run shows that the build finds the kernel through its name; it does not show that an image passes the gate.
- **The scratch checkout is not a change for `dev`.** A `testing` image is taken only for a flaw that cannot wait (`tools/new-base.py` says so). Nothing of it is committed
  but the outputs here; `base-kernels-of-the-try.json` is kept as what the step wrote, with the file's description as the tool worded it then.

## The tests

`tests/test_boot_files.py` and `tests/test_kernel_fixes.py` hold the new tests; [D-572](../../../docs/decisions.md#d-572) names them. On the tree before the change, with the two new test files put in, 30 of the 32 tests that touch the step, the file and its
readers fail, most of them because the reader that they call is not there; the two that pass are the ones for a withdrawn kernel, which the tree before had
([output](new-tests-on-the-old-code.txt), its lines cut at 230 characters).

## What was not shown

- An image build on a base with a new kernel, and a start of such a build. The first base with a new kernel shows both, in the build's own gate and in the lab runs that every base change asks for.
- The third table of the new kernel (`param-effects`), which needs a lab sweep that boots it once per word.
- That the release's `add` takes the name out was shown in a unit test with made-up files, not with a published image.
