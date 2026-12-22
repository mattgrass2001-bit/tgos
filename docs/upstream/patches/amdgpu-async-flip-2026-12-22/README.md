# amdgpu: a tearing flip to a picture that was pushed off the card (patch and test records, E-449)

**Status: prepared, not sent, and not ready to send. Level: UNIT** (KUnit in a user-mode kernel in a cloud container, 2026-12-22). No run on a card has shown that this check caused a failure, or
that the patch removes one: **[UNTESTED]** on hardware. The fault, who meets it and what the owner would have to do: [amdgpu-async-flip-full-card.md](../../amdgpu-async-flip-full-card.md). An LLM found the bug by reading and wrote
the change, the tests and the changelog.

The patch and the two `kunitconfig` files are kernel code under the kernel's licence, GPL-2.0-only, not under this repository's Apache-2.0 ([D-098](../../../decisions.md#d-098)).

## What the patch changes

`amdgpu_dm_crtc_mem_type_changed()` compares where the old and the new picture lie at that moment. The patch lets it compare where they lie **while they are scanned out**. A new helper, `get_scanout_mem_type()`, answers "on the card" for
each buffer that `prepare_fb` pins to the card anyway: every picture on a card with its own memory, and every mouse pointer. All other buffers, which exist only on processors with built-in graphics (APUs), are compared as today.

What else changes, as the changelog says:

- A tearing flip to a pushed-out picture now waits until the picture is back on the card, so it can be late. If there is no room it fails with `-ENOMEM` and two error lines, as a flip without tearing does today.
- On an APU, a flip from a picture in the PC's memory to one that may lie on the card only, but is in the PC's memory at that moment, is now refused. It passed before, although the pin then changes the kind of memory.

## The files

| File | What it is |
|---|---|
| [0001-drm-amd-display-compare-scanout-memory-types.patch](0001-drm-amd-display-compare-scanout-memory-types.patch) | The patch with its KUnit cases, against mainline `c912c0c963` (2026-12-21) |
| [backport-7.3.6-ogc4-code-only.patch](backport-7.3.6-ogc4-code-only.patch) | The driver change alone, for `v7.3.6-ogc4`; one context line differs |
| [kunit-baseline.txt](kunit-baseline.txt), [kunit-test-only.txt](kunit-test-only.txt), [kunit-patched.txt](kunit-patched.txt) | The runs i, ii and iii below |
| [kunit-patched-stock-config.txt](kunit-patched-stock-config.txt) | Run iii again with the kernel's own test configuration |
| [kunit-wrong-helpers.txt](kunit-wrong-helpers.txt) | Five deliberately wrong versions of the change |
| [run-suites.sh](run-suites.sh), [run-mutants.sh](run-mutants.sh) | The scripts that wrote these outputs |
| [kunitconfig-nogcov](kunitconfig-nogcov), [kunitconfig-stock-plus-pci](kunitconfig-stock-plus-pci) | The two configurations; the first is the kernel's own without coverage and debug information, both have `CONFIG_KUNIT_UML_PCI=y` added |
| [build-x86.txt](build-x86.txt), [checkpatch.txt](checkpatch.txt) | The compile for x86_64, and `checkpatch.pl --strict` |

**Edited for this repository:** in the text records and the scripts the folder in which the work was done is replaced by `<work>`. Put your own folder there before you run a script. The two patches are unchanged, byte for byte. After the
copy `git apply --check` accepted the first on `c912c0c963` and the second on `v7.3.6-ogc4`.

## Results

| Run | Suite `amdgpu_dm`, which holds the changed cases | All 25 suites of the driver |
|---|---|---|
| i: unpatched | 208 passed | 1908 cases: 1809 passed, 11 failed, 88 did not run |
| ii: only the new tests, driver unpatched | 210 passed, **5 failed** | 1915 cases: 1811 passed, 16 failed, 88 did not run |
| iii: the whole patch | **215 passed** | 1915 cases: 1816 passed, 11 failed, 88 did not run |

- **Fail before, pass after:** `dm_test_mem_type_changed_` with the endings `vram_only_gtt`, `vram_only_system`, `cursor`, `sg_no_uswc` and `sg_to_vram_only`. Two more new cases, `sg_same_domain` and `sg_from_vram_only`, pass on
  the old code too. They guard against a wrong fix. The old case `different_domain` expected a change on a card with its own memory; it now describes an APU.
- **Unpatched mainline is not clean.** The same 11 cases of other suites fail in all three runs, and the suite `amdgpu_dm_irq` ends in a kernel panic in `amdgpu_dm_hpd_init()`. The 88 are the cases after the panic (KUnit's
  own word is "crashed"). For this reason each suite ran in a kernel of its own.
- **Wrong versions:** each of the five is noticed by at least one case.
- **x86_64, `W=1`, warnings as errors:** `amdgpu_dm.o` and the test's object compile, and so does `amdgpu_dm.o` of `v7.3.6-ogc4` with the backport. Nothing was linked, and `sparse` was not run.
- **`checkpatch.pl --strict`:** one error, the missing `Signed-off-by`. The commit ids of 2023 and 2024 were supplied to it from a second repository, because the clone does not reach back that far.

## What was not shown

- **No run on a card.** The patched driver cannot be loaded on the owner's PC, because the kernel there accepts only signed modules. It needs a kernel that somebody builds and signs, or another PC.
- The cases call one function with made-up buffers. They do not run `amdgpu_dm_atomic_check()`, the pin or a real push-out.
- The debug line of the refusal has two causes: this comparison, and a flip that needs a full update. So the line alone does not prove this fault.
- On processors without the memory mapping `USWC`, six of the eleven `mem_type_changed` cases skip, among them each one that expects a change. In the runs here none skipped.
- Not looked up: the first release with `a7c0cad0dc06`, and which stable kernels carry `8e792f018e10`.

## Where the check comes from

| Commit | What it did |
|---|---|
| `a7c0cad0dc06` ("drm/amd/display: ensure async flips are only accepted for fast updates", 2023) | Brought the comparison |
| `4caacd1671b7` ("drm/amd/display: Do not elevate mem_type change to full update", December 2024, v6.14) | Moved it into the helper, which compared the new state with itself. So it refused nothing, by mistake |
| `8e792f018e10` ("drm/amd/display: Fix mem_type change detection for async flips", 2026-06-11, first in v7.2-rc1) | Compares old and new again. It cures wrong pixels on an APU whose pictures move between the two kinds of memory |

So mainline from 6.14 to 7.1 did not have the refusal, and 7.2 and later have it. The patch keeps the cure of the third commit for such APUs. A kernel without the second commit has an older form of the check and needs another patch.

## What is missing before it can be sent

1. **The sender's lines.** The `From:` line holds a placeholder, and there is no `Signed-off-by`. By the kernel's rules an AI must not add one ([rules](../../README.md#what-each-project-says-about-ai)). Both must name the same person,
   who has reviewed all of it.
2. **A comparison on a card:** the unpatched and the patched driver under the same load, and how many commits fail with "Invalid argument" in each.
3. **On the unpatched kernel, where the new picture lies when the check refuses it** (with `bpftrace` at `amdgpu_dm_atomic_check`, or debugfs `amdgpu_gem_info`), because the debug line has two causes.
4. The changelog's paragraph on hardware, brought up to date with the results.

The changelog does not mention that the game of the second case had allowed tearing. That was read only after it was written ([readings](../../../../evidence/physical/ki-82-readings-2026-12-22.md)). It fits the check, and does not prove it.

## Questions the maintainers would likely ask

| Question | Answer today |
|---|---|
| Was it seen on hardware, and is there a reproducer? | No. An IGT case (`kms_async_flips` with a push-out between two flips) would be the natural one. It is not written. |
| How is it known that the `-EINVAL` came from this comparison? | It is not known. |
| Why did nobody report it between 2023 and 2024? | Not known. The refusal has no message by default. Pictures may also have been pushed out less often before Linux 7.3. Neither was tested. |
| Would one way for cards and APUs be better? | Open. In June 2026 pinning to the kind of memory of the picture on the screen was suggested for APUs ([thread](https://ratatoskr.run/dri-devel/2026/06/17137638/t)). This patch leaves APUs' shared buffers alone. |
| Is it acceptable that a tearing flip waits for the move, and that a full card gives `-ENOMEM` with two error lines? | Open. A flip without tearing does the same today. |
| Why does the helper not follow `amdgpu_bo_pin()` completely? | A program can change a buffer's `preferred_domains`, and the check does not hold the lock for reading it. For such buffers, and on Carrizo and Stoney, the wrong refusal stays. The changelog says so. |
| Can a flip pass the new check and still change its kind of memory? | Not one that may lie on the card only: it is pinned there or the commit fails. For APUs' shared buffers the old race between check and pin stays. |
| Does a test-only commit see the same refusal? | Yes. With the patch a test can pass and the real commit can still fail at the pin. |
| Which stable kernels need it? | Those with `8e792f018e10` can take the code part. There is no `Cc: stable` until it has run on a card. |

## The independent review

A second agent read both kernels, ran the suite again and tried to break the patch. It confirmed the fault in the code and the design of the change. It found three blockers, three faults and 13 smaller points, none in the driver code. Two
blockers were in the changelog (a wrong history, and claims beyond the evidence) and are corrected, as are the faults. The third is open: nothing is shown on a card.
