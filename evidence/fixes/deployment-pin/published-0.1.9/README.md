# E-388: the published 0.1.9 measures the system that it starts, and stops when it cannot

**Level: VIRTUAL.** Decision: [D-261](../../../../docs/decisions.md#d-261), after point 4 of [D-121](../../../../docs/decisions.md#d-121).

## The question

Check K-11 reads from the TPM which published system a protected start runs. It believes the TPM only for an initrd that is known to measure what it starts, and to stop the start when it cannot. Otherwise PCR 11
could still be empty when root gets control, and root could fill it. "Known" means an entry with `"pins_deployment": true` in `data/reference/boot-files.json`, set by hand after a run in the lab. No entry had it. The
parts of this had been seen on developer builds (E-231, E-262, E-372), with other initrds than the published one, and a TPM that refuses a measurement had never been tried in any VM.

## How it was run

The lab case `what-a-protected-start-proves` (`lab/edge-cases.py`), on GitHub's machines, with the images that `ghcr.io` gives for `tgos:0.1.9` and `tgos-nvidia:0.1.9`, installed in a VM with Secure Boot, a TPM in
software and an IOMMU. On the branch the two entries had the mark already, so that the verifier judged with the list as it was to become. `.github/workflows/lab.yml` runs it again: `NAME on-0.1.9 what-a-protected-start-proves`,
or `on-nvidia-0.1.9`, as a line in `lab/github/request.txt`.

[lab/tpm-between.py](../../../../lab/tpm-between.py) sits between QEMU and the TPM. It writes down every word that `TPM2_PCR_Extend` gives to PCR 11, the only command that systemd and TGOS use for it, and each start of the machine. So the TPM's side says what a start measured, also when the
start ended before it had a journal. When asked, it answers the N-th measurement of each start as a broken TPM would (`TPM_RC_FAILURE`), and the TPM never gets it.

## What was seen

Run 51198310283 of `lab.yml`, 2026-12-23, commit 0d6c423a of the branch. The two VMs gave the same answers: 47 of 48 checks passed.

| What was tried | What the TPM was given | What the PC did |
|---|---|---|
| A start before `tgos-verity-migrate.service` has given the files fs-verity | | It starts. K-11 is `fail`: the files are not checked when they are read |
| An ordinary start after that | `enter-initrd`, the security state, `tgos-deployment:composefs-verity:cfs-sha256:...`, `leave-initrd`, then `sysinit` and `ready`, in this order and nothing else | K-10, K-11 and K-13 are `pass` at the verifier, and K-11 on the PC itself |
| One bit of an unimportant file changed, once without and once with fs-verity of its own | the same | It starts, and whoever reads the file gets `Input/output error` |
| One bit of the system's init changed; the init removed | the first two words, then `tgos-deployment:unpinned:init` | It starts again by itself, twice in a row, and never comes to its system |
| The TPM refuses the first, the second, the third or the fourth word | the words before it | The same |
| One package added with `rpm-ostree install` | a deployment that no list names | It starts. K-11 is `fail` at the verifier, and `unknown` on the PC, which names the added package |
| The package taken out again | the published deployment | K-11 is `pass` |

**The check that failed.** The case wanted to see that the kernel's helpers start without `CAP_SYS_RAWIO`, and read `/proc/sys/kernel/usermodehelper/bset` without root, which the kernel refuses. The mistake is the case's own. It
reads the file as root now, and was not run again for it, so this run says nothing about the helpers. That the system's init has lost the capability was seen (`000001fffffdffff`).

## What this does not show

- A real PC. The development PC's second start of 0.1.9 measured a word of the same kind (E-492), with a digest that no list names.
- A process that keeps `CAP_SYS_RAWIO` through the initrd's lock ([D-129](../../../../docs/decisions.md#d-129)): it needs another initrd. It was seen on developer builds (E-264, E-273), and the published initrd holds the same script.
- A TPM that does not answer at all, or answers late. Here it answered with an error.
- An exchanged `.ostree.cfs`, the image that names all files of a deployment, and the word `tgos-emergency` that comes before an emergency shell of the initrd. Both have tests of their own (UNIT, [the record of K-11](../README.md)), and neither was tried here.
- A start whose command line lacks `systemd.import_credentials=no`. K-11 and K-13 do not pass there ([D-261](../../../../docs/decisions.md#d-261), point 5).
- That the running system is still the one that was measured: nothing looks at that after the start.

## Review

An agent that did not write the change read it and planted faults. What it found, and what was done:

- **A start whose command line lacks `systemd.import_credentials=no` could be believed**, although the firmware's tables, or a VM's host, can give such a start's initrd units of its own (KI-146). On paper only: it was not tried. K-11 and K-13 ask for the word now ([D-261](../../../../docs/decisions.md#d-261), point 5).
- `tgos status` read the added packages of the deployment that the boot menu names, which after a rollback is not the one that runs. It finds the running one by its device and inode now (`booted_deployment()`), and counts kernel modules that were installed or replaced with the packages.
- Of 24 faults planted in the lab case 19 went unnoticed, because its stand-in could only be right or very wrong. The stand-in can be wrong in 24 ways now, each at one check, and of 26 faults planted afterwards all were noticed.
- The case did not look at a start before the files have fs-verity, nor at the fourth word of the initrd. Both were added.
- The decision had not said that a mark cannot be taken back, and gave a reason about digests of added packages that nobody had checked. Both are repaired.

The first run of the case in the two VMs failed four checks that were wrong themselves: the case lost the first record of systemd's log, because Python takes the sign between two records for white space. The numbers above are from the run after the repairs.

## Files

- [vm/desktop.txt](vm/desktop.txt), [vm/nvidia.txt](vm/nvidia.txt): what the case printed.
- `tests/test_edge_cases_lab.py` (stand-ins for PCs that prove less, 24 of them, each of which has to fail the case at the check that is about it), `tests/test_tpm_between.py` (the program in front of the TPM), `tests/test_deployment_pin.py` (the entries with the mark, and which entry counts).
