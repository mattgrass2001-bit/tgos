# E-388: the published 0.1.9 measures the system that it starts, and stops when it cannot

**Level: @@LEVEL388@@.** Decision: [D-261](../../../../docs/decisions.md#d-261), after point 4 of [D-121](../../../../docs/decisions.md#d-121).

## The question

Check K-11 reads from the TPM which published system a protected start runs. It believes the TPM only for an initrd that is known to measure what it starts, and to stop the start when it cannot. Otherwise PCR 11
could still be empty when root gets control, and root could fill it. "Known" means an entry with `"pins_deployment": true` in `data/reference/boot-files.json`, set by hand after a run in the lab. No entry had it. The
parts of this had been seen on developer builds (E-231, E-262, E-372), with other initrds than the published one, and a TPM that refuses a measurement had never been tried in any VM.

## How it was run

The lab case `what-a-protected-start-proves` (`lab/edge-cases.py`), on GitHub's machines, with the images that `ghcr.io` gives for `tgos:0.1.9` and `tgos-nvidia:0.1.9`, installed in a VM with Secure Boot, a TPM in
software and an IOMMU. On the branch the two entries had the mark already, so that the verifier judged with the list as it was to become. `.github/workflows/lab.yml` runs it again: `NAME on-0.1.9 what-a-protected-start-proves`,
or `on-nvidia-0.1.9`, as a line in `lab/github/request.txt`.

[lab/tpm-between.py](../../../../lab/tpm-between.py) sits between QEMU and the TPM. It writes down every word that is given to PCR 11, and each start of the machine. So the TPM's side says what a start measured, also when the
start ended before it had a journal. When asked, it answers the N-th measurement of each start as a broken TPM would (`TPM_RC_FAILURE`), and the TPM never gets it.

## What was seen

@@SEEN388@@

## What this does not show

- A real PC. The development PC's second start of 0.1.9 measured a word of the same kind (E-492), with a digest that no list names.
- A process that keeps `CAP_SYS_RAWIO` through the initrd's lock ([D-129](../../../../docs/decisions.md#d-129)): it needs another initrd. It was seen on developer builds (E-264, E-273), and the published initrd holds the same script.
- A TPM that does not answer at all, or answers late. Here it answered with an error.
- That the running system is still the one that was measured: nothing looks at that after the start.

## Files

- [vm/desktop.txt](vm/desktop.txt), [vm/nvidia.txt](vm/nvidia.txt): what the case printed.
- `tests/test_edge_cases_lab.py` (each check of the case fails for a PC that proves less), `tests/test_tpm_between.py` (the program in front of the TPM), `tests/test_deployment_pin.py` (the entries with the mark, and which entry counts).
