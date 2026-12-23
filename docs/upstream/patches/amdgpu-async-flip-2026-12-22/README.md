# amdgpu: a tearing flip to a picture that was pushed off the card (patch and test records, E-449)

**Status: prepared, not sent, and not ready to send. Level: UNIT** (KUnit in a user-mode kernel in a cloud container, 2026-12-22). The patched driver is **[UNTESTED]** on hardware. On the
**unpatched** driver the refusal was seen once on a card (E-446, PHYSICAL, [record](../../../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/README.md)), with each refused picture off the card. That is one event, and the condition inside the
driver was not traced ([what a card showed](../../amdgpu-async-flip-full-card.md#what-a-card-showed-e-446)). The fault, who meets it and what has to be done before sending: [amdgpu-async-flip-full-card.md](../../amdgpu-async-flip-full-card.md). An LLM found the bug by reading and wrote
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

- **No run of the patched driver on a card.** It cannot be loaded on the development PC, because the kernel there accepts only signed modules. It needs a kernel that somebody builds and signs, or another PC.
- The cases call one function with made-up buffers. They do not run `amdgpu_dm_atomic_check()`, the pin or a real push-out.
- The refusal has two causes: this comparison, and a flip that needs a full update. The debug line is the same for both, so it does not prove this fault. In E-446 the refused pictures lay off the card, but which of the two conditions refused was not traced.
- That every tearing flip to a picture off the card is refused. In E-446 three of three were, all of one event, and no exception was found (a reading of the raw traces made on the PC, [readings](../../../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md); the traces are not published).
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
2. **Done: the observation of E-446 that was open.** In a turn with tearing the pin brought one picture back from the PC's memory, and the driver had refused nothing in that turn. The raw trace, read on the PC ([readings](../../../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md); not published), shows that the
   picture lay on the card at the check and was pushed out 29 ms later, before the pin. So no tearing flip to a picture off the card had passed the check, and the patch's reason is untouched.
3. **A comparison on a card:** the unpatched and the patched driver under the same load, and how many commits fail with "Invalid argument" in each. It needs a load that reaches the refusal in most turns; E-446 reached it in one of six.
4. **On the unpatched kernel, where the new picture lies when the check refuses it.** Answered for one occurrence (E-446): in the PC's memory, in three of three refused checks. Still missing is which of the two conditions refused:
   `amdgpu_dm_crtc_mem_type_changed()` could not be traced on `7.3.6-ogc4`, and the debug messages were not on.
5. **The changelog, which is out of date since E-446.** The patch file here is unchanged. Its paragraph on hardware says that the bug "has not been reproduced on hardware"; one refusal was seen since, on the unpatched driver. Its sentence "every
   async flip to an evicted framebuffer is refused" still goes further than the evidence from a card: three refused checks of one event.

The changelog does not mention that the game of the second case had allowed tearing. That was read only after it was written ([readings](../../../../evidence/physical/ki-82-readings-2026-12-22.md)). It fits the check, and does not prove it.

## Questions the maintainers would likely ask

| Question | Answer today |
|---|---|
| Was it seen on hardware, and is there a reproducer? | Seen once on the unpatched driver, in one of six turns (E-446). There is no reliable reproducer. An IGT case (`kms_async_flips` with a push-out between two flips) would be the natural one. It is not written. |
| How is it known that the `-EINVAL` came from this comparison? | Not fully. In the one occurrence each of the three refused pictures lay off the card (E-446), which fits. None of the 14172 tearing checks with the picture on the card was refused (by the reading of the raw traces on the PC, [readings](../../../../evidence/fixes/vram-full/tearing/pc-run-2026-12-22/raw-trace-readings.md)). The condition itself was not traced. |
| Why did nobody report it between 2023 and 2024? | Not known. The refusal has no message by default. Pictures may also have been pushed out less often before Linux 7.3. Neither was tested. |
| Would one way for cards and APUs be better? | Open. In June 2026 pinning to the kind of memory of the picture on the screen was suggested for APUs ([thread](https://ratatoskr.run/dri-devel/2026/06/17137638/t)). This patch leaves APUs' shared buffers alone. |
| Is it acceptable that a tearing flip waits for the move, and that a full card gives `-ENOMEM` with two error lines? | Open. A flip without tearing does the same today. |
| Why does the helper not follow `amdgpu_bo_pin()` completely? | A program can change a buffer's `preferred_domains`, and the check does not hold the lock for reading it. For such buffers, and on Carrizo and Stoney, the wrong refusal stays. The changelog says so. |
| Can a flip pass the new check and still change its kind of memory? | Not one that may lie on the card only: it is pinned there or the commit fails. For APUs' shared buffers the old race between check and pin stays. |
| Does a test-only commit see the same refusal? | Yes. With the patch a test can pass and the real commit can still fail at the pin. |
| Which stable kernels need it? | Those with `8e792f018e10` can take the code part. There is no `Cc: stable` until it has run on a card. |

## The independent review

An independent reviewer read both kernels, ran the suite again and tried to break the patch. It confirmed the fault in the code and the design of the change. It found three blockers, three faults and 13 smaller points, none in the driver code. Two
blockers were in the changelog (a wrong history, and claims beyond the evidence) and are corrected, as are the faults. The third was that nothing is shown on a card. Since E-446, which ran after the review, the refusal was seen once there; the patch was not tried, so the third stays open.
