# E-377 in a lab VM: the posture word in PCR 11, with and without an IOMMU (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM) on `dev` at `c49ddf4`, which
contains PR 221 (`aea7f0f`, E-377), built in the lab (build facts and its passed GitHub image run:
[../../../fixes/init-restart/vm/build/](../../../fixes/init-restart/vm/build/)). Run on 2026-12-22. Nothing here was seen
on a PC. Script: [caseI.sh](caseI.sh), reviewed before the run. Records: [runs/](runs/).

## Results

| | I1: `-device intel-iommu,intremap=on,caching-mode=on` | I2: no emulated IOMMU |
|---|---|---|
| The word in `journalctl -b -u tgos-measure-deployment` (3.16 s, 3.15 s) | `tgos-posture:v1;lockdown=integrity;lsm=lockdown,capability,yama,selinux,bpf,landlock,ipe,ima,evm;sig_enforce=Y;kexec_load_disabled=1;iommus=1;groups=DMA:6;no_group=none` | the same, but `iommus=0;groups=none;no_group=?` |
| PCR 11 in `/run/log/systemd/tpm2-measure.log` | `enter-initrd`, the posture word, `tgos-deployment:composefs-verity:cfs-sha256:7e783bc6…`, `leave-initrd` | the same order, with I2's word |
| `/sys/class/iommu`; group types | `dmar0`; groups 0 to 5 all `DMA` | none |
| `tgos status` | exit 3 (`met_on_virtual_tpm`); IO-1 pass | exit 1 (`not_met`), failing: IO-1 |
| K-13 | **unknown** | **unknown** |

[runs/I1-iommu.txt](runs/I1-iommu.txt), [runs/I2-no-iommu.txt](runs/I2-no-iommu.txt), [runs/caseI.log](runs/caseI.log).

K-13 said "unknown" in both starts, for the first of K-11's two reasons: "the published initrd that K-10 matched is not
one that a lab run showed to measure the deployment (boot-files.json 'pins_deployment'), so PCR 11 proves nothing". K-10
passed: it matched a published initrd, whose entry in `boot-files.json` has no `pins_deployment: true`. (K-11's second
reason is that no list names the deployment: `deployments.json` has 0 entries.) So `tgos status` does not judge the word
here, and the expected K-13 fail at `iommus=0` was not shown by `tgos status`.

What K-13 would say once its preconditions hold: the build's own `posture.parse()` and then `judge(p, rawio_locked=True)`,
as K-13 calls it when the deployment word that follows names no unpinned reason (both starts measured `composefs-verity:`).
It was run on the lab host from `git archive c49ddf4f src/tgos`, with the two measured words
([k13-judge-offline.py](k13-judge-offline.py), output [runs/k13-judge-offline.txt](runs/k13-judge-offline.txt)):

- I1: nothing falls short, nothing unread.
- I2: falls short: "no IOMMU was running"; unread: "the PCI devices without an IOMMU group".

That is K-13's reading, run outside the VM on the words the VM measured. It is not `tgos status` in the VM.

## What this does not show

- K-13's own verdict in `tgos status`, the expected fail at `iommus=0` included. It needs an initrd whose published entry
  has `pins_deployment: true`.
- Anything on a PC, or an AMD IOMMU.
