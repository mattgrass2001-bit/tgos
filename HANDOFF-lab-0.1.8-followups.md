# Hand-off: the lab work after the 0.1.8 release (paused 2026-12-15 14:39 UTC, at the owner's request)

0.1.8 is released: tag `v0.1.8` on 44c552c, signed by GitHub (run 49546735555), `stable` moved (run 49553505090), staged on the
development PC without a restart (E-148). The lab is up on the PC's SSD (container `tgos-lab`, memory limit 8 GiB, no swap); no VM runs.

## Done in the lab (records on this branch)

E-143 (KI-60 boots, with case 1b), E-144 (candidate 4's release run, 8 (a), 8 (c)), E-145 (step 9), E-146 (PHYSICAL EK check),
E-148 (staged on the PC), publishing step 4 (`evidence/M4/0.1.8/github-publish*.txt`), and publishing step 6's first half:
`lab/github-update-test.sh OLD-ISO --by-itself` from the published 0.1.7: **RESULT: PASS (33 checks)**
(`evidence/M5/0.1.8/github-update.txt`, `github-step6-run.log`).

## Interrupted and still to do, one VM at a time, within 8 GB

1. **`lab/github-nvidia-test.sh`** (publishing step 6, second half): stopped at "restart into the NVIDIA image", after "the helper succeeds"
   and "the NVIDIA image of 0.1.8 ... waits for the next start". VM `tgos-iso` was stopped by force in that state. Run
   `lab/github-update-test.sh` again first (it reinstalls `tgos-iso` from the old ISO, `/srv/tgos-lab/images/tgos/*-tgos.0.1.7-x86_64-LAB-unattended.iso`),
   then `lab/github-nvidia-test.sh`: `/srv/tgos-lab/run/step6.sh` does both (it pulls the published 0.1.7 again, which is quick).
2. **`lab/bazzite-switch-test.sh`** (E-147), from a checkout of `dev` (it is not in 0.1.8): stopped twice before its VM. Its stock ISO is
   built: pass it as the argument, `/srv/tgos-lab/images/stock-bazzite/stock-bazzite-45.20261207-x86_64-LAB-unattended.iso`.
3. **`lab/updates-back-test.sh --from m6-protected-0.1.8 IMAGE`** (E-170, PR 65, merged): needs an image with `back`, built from `dev` with
   `lab/image-build.sh` (or GitHub's `tgos-dev:latest`).
4. **The restart-tests rehearsal of PR 77** (E-175), in the lab only.

The lab runs its long jobs as transient units (`systemd-run` in the container) with their output in `/srv/tgos-lab/logs/`, and every lab
command gets `LAB_MEM_RESERVE_MB` so that VMs get at most about 6 GB (the PC's memory in MB less 8192 plus 2048). After a restart of
the PC the lab's data is on the SSD, so only `sudo podman start tgos-lab` is needed, then the memory limit again
(`sudo podman update --memory 8g --memory-swap 8g tgos-lab`), and the two loop-device placeholders of E-144's record
(`evidence/M5/0.1.8/lab-rebuild-0.1.7/README.md`).
