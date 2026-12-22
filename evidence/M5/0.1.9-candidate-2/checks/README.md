# 0.1.9 candidate 2 (b31e299): checks of HANDOFF-release-0.1.9.md step 6 on a VM next to the run (VIRTUAL, 2026-12-22)

Raw records. The VM `c019-checks` is a copy of `tgos-dev`'s snapshot `m6-protected-0.1.8` ([c019-make.sh](c019-make.sh): its disk an
overlay on the same base image, its own firmware variables, TPM state, folder and ssh port), updated to the release image that step 1 of
the release run published to the lab registry ([published.txt](published.txt): `sha256:a63121e6…`, `45.20261207-tgos.0.1.9`). Script:
[c019-checks.sh](c019-checks.sh), reviewed before the run; log [c019-checks.log](c019-checks.log). The first try
([c019-checks-try1.log](c019-checks-try1.log)) changed nothing: the copy's `vm.conf` could not be read (an unquoted "(" in it), so no VM
started. These records cover the update path only; the installed VM's half of 6.12 is `tgos-iso`'s.

| Start | Records |
|---|---|
| R0, 0.1.8 | [R0.txt](R0.txt) |
| R1, the update's first start | [R1.txt](R1.txt), then [R1-marked.txt](R1-marked.txt) after the mark |
| R2, the next protected start (counted) | [R2.txt](R2.txt), PCR 8's events [R2-pcr8-boot_counter.txt](R2-pcr8-boot_counter.txt), [R2-attest-summary.txt](R2-attest-summary.txt) |
| R3, one more start | [R3.txt](R3.txt) |
| R4, the deployment changed (0.1.8's `.ostree.cfs` in its place, with fs-verity and the mark) | [R4-swap.txt](R4-swap.txt), [R4-starts.txt](R4-starts.txt), the way back [R4-way-back.txt](R4-way-back.txt) |

`R*-journal-ki232.txt` were kept because the console named `dev-zram0`; they are ordinary starts: no "Job dev-zram0.device/start
running" wait (KI-232) is on any console.
