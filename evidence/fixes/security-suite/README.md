# The security suite with its stricter rules, in a VM (E-721, D-370)

Level: **VIRTUAL**. 2026-12-24, on GitHub's machines with KVM: OVMF, Secure Boot, a TPM in software and an emulated Intel VT-d IOMMU. The image was built from `dev` at `9207ab8e` (the branch of the runs differs from it in the lab's files only), with the version number of the last release (0.1.10), so it is **not** the released 0.1.10.
The option `after security-suite` of [the release run](../../../docs/build-and-test.md#the-release-run-on-githubs-machines) builds and installs such an image, starts the suite and judges it. It runs nothing else of a release run.

E-721 changed what counts as a pass: an attack has to be refused for its own reason, and an attack that never took place is "not tested". That was shown with recorded answers and a software TPM only. We ran the changed suite three times on a whole PC:

| Run | Result | Why |
|---|---|---|
| 1 | 26 passed, 4 failed (P-02, P-04, S-01, N-04) | The lab's verifier did not know the new build's initrd (K-10). Between two releases only the image's own list names it. A release run has the entry in the checkout already. Now the option gives the verifier the lists of the image that it tests |
| 2 | 29 passed, 1 failed (S-01) | The suite's own agent left out the record of PCR 11, and since [D-331](../../../docs/decisions.md#d-331) K-5 and IO-1 pass remotely only with it. The run without any attack was `not_met`. The real agent sends the record, and P-02 passed. Now the suite's agent sends it too |
| 3 | 30 passed, none failed, 5 cannot run in a VM (X-01 to X-05). No passed test left a part of its attack out | |

**Both causes were in the lab, not in the image.** The second one would have stopped the release run of the next version: S-01 is the suite's check of itself, and without it a refusal says nothing about the attack.
In runs 1 and 2 each attack was refused for the reason that its case names. N-04, which failed in run 1, is no refusal: the kernel ignores the word `lockdown=none`, and the verdict has to stay `met_on_virtual_tpm`.

Files, all of run 3: the [report](security-report.json) with what each test saw, the [log](suite.log), and the [judge's words](judged-suite.txt).

## What it shows

- **N-08b, for the first time with its own condition:** in the general boot the probe wrote to `/dev/mem` and to an MSR, used `iopl(3)` and loaded a kernel with `kexec_file_load`. So it is Protected Gaming Mode that refuses these four in N-08a.
- Every attack ends with its own reason, on a build with all that `dev` had at that commit.

## What it does not show

- A real PC, a real TPM and a real IOMMU. Five tests (X-01 to X-05) cannot run in a VM.
- The image that will be released. Its release run has the same suite and the same judge.
- Runs 1 and 2 were kept as text only here; their outputs are not in the repository.

`tests/test_suite_attacks.py` now also compares what the suite's agent sends with every part that evidence can have. It fails with the agent of run 2.
