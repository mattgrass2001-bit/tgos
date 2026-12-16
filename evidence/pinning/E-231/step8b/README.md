# E-231 step 8b: PR 167's head in the lab VM: TPM effects, the first protected start, the migration (VIRTUAL, 2026-12-16)

The D-115 change as built, PR 167's head **c4ebea402c5678a32bb330fcb064937e771ced20** (its `image/`, `lab/` and `data/` are those of
6c00777): systemd's measured-OS mode stays off, the PCR 11 barriers and `tgos-measure-deployment` measure on `tgos.mode=protected`
starts with `SYSTEMD_FORCE_MEASURE=1`, the initrd asks for `enabled = verity` only once the deployment's `.ostree.cfs` has fs-verity,
and `tgos-verity-migrate.service` does the migration. **VIRTUAL, the lab VM's software TPM only**, one run, 20:07 to 20:23 UTC.
[e231-8b.sh](e231-8b.sh), [e231-collect8b.sh](e231-collect8b.sh) (what each start records, read-only), [e231-8b.log](e231-8b.log). The
scripts were reviewed before the run; 13 points, 12 confirmed, all acted on ([review](../review-scripts-8b-9.md)).

1. **The build** ([build/](build/)): `lab/image-build.sh --tag localhost/tgos:pin-c4ebea4` in the lab clone's clean worktree at
   c4ebea4, 72 s (`podman build --network=none`; the base's signature was checked against ghcr.io first). TGOS's initramfs:
   **`b3b226c834f97d88f187b3fd79ef4c3d98d4d4b1f4f4579a02f7884131437f6f`** (`initramfs-tgos.txt`, and the image's file has it);
   the image's `prepare-root.conf` says `enabled = verity`; its `kargs.d` has `tgos.mode=protected` and no `systemd.tpm2_measured_os`
   ([image-facts.txt](build/image-facts.txt)).
2. Served signed as `registry.tgos.lab:5000/tgos:e231c4` (`sha256:67754528584d...`); `tgos-dev` from `m6-protected-0.1.8` switched to it
   (560 s). Before the first start of the new deployment (still in 0.1.8, [2-before-the-first-start.txt](2-before-the-first-start.txt)):
   persistent handles `0x81010001`, `0x81010016`; NV indexes `0x1C00002`, `0x1C00016`, `0x1C08000`; no SRK key file.

| | 3. First start, protected, before the migration ([3](3-first-protected.txt)) | 5. Protected, after the migration ([5](5-protected-after.txt)) | 6. General ([6](6-general.txt)) |
|---|---|---|---|
| booted | `sha256:67754528584d...` (checked), `tgos.mode=protected` | `tgos.mode=protected` | `tgos.mode=general` |
| it came up | yes, `degraded` (below) | yes, `running` | yes |
| `tgos-pin-config` | ".ostree.cfs has no fs-verity yet (tgos-verity-migrate has not finished): composefs without fs-verity on this start" | "composefs with fs-verity required on this start" | skipped (`ConditionKernelCommandLine=tgos.mode=protected`) |
| `/` | overlay without `verity=require`; prepare-root: "verity=false" | **`verity=require`**; prepare-root: "verity=true" | without `verity=require` |
| PCR 11's log | `enter-initrd`, **`tgos-deployment:composefs:cfs-sha256:c7268343...`**, `leave-initrd`, `sysinit`, `ready` | `enter-initrd`, **`tgos-deployment:composefs-verity:cfs-sha256:c7268343...`** (the same digest), `leave-initrd`, `sysinit`, `ready` | empty; PCR 11 all zeros |
| replay = PCR 11; each digest its string's | yes; yes | yes; yes | yes (zeros) |
| PCR 0-7 and 9 replayed from the firmware log = the TPM | all equal | all equal | all equal |
| `.ostree.cfs` | sha256 `c72683435765...`; lsattr `V` (see below) | the same; `V` | the same; `V` |
| persistent handles / NV indexes | the same two and three as before | the same | the same |
| SRK key files | none | none | none |
| measured-OS units (journal) | `systemd-tpm2-setup-early`, `systemd-tpm2-setup`, `systemd-pcrproduct`: skipped (`ConditionSecurity=measured-os`); `systemd-pcrnvdone`, `systemd-pcrosseparator`: no line from the initrd (the running system's skip of `systemd-pcrnvdone` shows nothing: it is initrd-only); no new NV index (tpm2_getcap) | the same | the same |
| PCR 11 barriers and the measurement (journal) | `systemd-pcrphase-initrd`, `tgos-measure-deployment`, `systemd-pcrphase-sysinit`, `systemd-pcrphase`: Finished | the same | `tgos-measure-deployment` and the two barriers skipped (`tgos.mode=protected`) |
| K-11 (the image's `tgos status`) | fail, not counted: the initrd is not marked `pins_deployment`; "the deployment is mounted as composefs without fs-verity"; mode `composefs` | fail, not counted: the initrd is not marked; "no published list names the deployment c7268343..."; mode `composefs-verity` | n/a |
| verdict | `met_on_virtual_tpm` | `met_on_virtual_tpm` | `not_met` (General) |

**The migration** ([4-migration.txt](4-migration.txt)): `tgos-verity-migrate.service` started 10.4 s into the first start and ended at
20:22:08 UTC, 2 min after it started (20:20:07), exit 0: "ex-integrity.fsverity = maybe (was unset)", "ostree admin post-copy (fs-verity
for every object, then for each composefs image)", "done; the next protected start mounts the deployment with fs-verity required";
27.8 s of CPU, 2.4 GB memory peak. Afterwards the repository has `[ex-integrity] fsverity=maybe` and the booted `.ostree.cfs` the `V`
flag. The first start's record was taken at 20:22:10, after the migration had ended, so its `V` flag is the migration's; the initrd
of that start saw none (tgos-pin-config's line). In the later starts the unit said "the deployment's files have fs-verity already"
and ended at once.

**The first start waited for the migration and ended `degraded`** ([first-start-journal.txt](first-start-journal.txt), read
afterwards from the VM's journal with [e231-firststart.sh](e231-firststart.sh)): it ended about 133 s after the kernel started, 2 s
after the migration ended, against 27 to 29 s for a whole restart in starts 5 and 6. While `ostree admin post-copy` ran, `bootc`
calls did not return: `tgos-failed-updates` (greenboot's green check) logged "unfinalized: TimeoutExpired(['bootc', 'status',
'--format=json'], 30)"; a `bootc` process ran inside `tuned.service`, whose start timed out ("tuned.service: start operation timed out",
"Killing process 2425 (bootc) with signal SIGABRT"), both `tuned` and that `bootc` dumped core, `tuned.service` failed and
`tuned-ppd` with it; logins waited for that failure. The likely reason is post-copy holding the sysroot lock while `bootc` waits for
it (not traced). In starts 5 and 6, with nothing to migrate, TuneD started at once.

**No persistent TPM object and no NV index appeared in any start**, and no SRK key file was written: systemd's measured-OS mode stayed
off (compare step 8, where the prototype with `systemd.tpm2_measured_os=1` made an SRK at `0x81000001`).

## PR 172's deployment record (the coordinator's addendum)

With PR 172's branch at cdcac1d in its own lab worktree, after the run, on `tgos-dev` started again (protected, the pin build):
`lab/record-deployments.sh tgos-dev deployments.json`, then `python3 -I lab/release_judge.py deployments --to 0.1.8 deployments.json`
([e231-deploy-rec.sh](e231-deploy-rec.sh), [deployments-run.log](deployments-run.log)).

- [deployments.json](deployments.json): the booted deployment `aaaff1499c35...0`, image `tgos`, `tgos_version` 0.1.8, build id
  `dev-20261216`, **`cfs_sha256` `c7268343576567c2a2dc9eaf1a842601094dd3ca8d083049e4a3bbeafc3b94ed`**, the same as the booted
  `.ostree.cfs`'s `sha256sum` in that start ([deployments-before.txt](deployments-before.txt)); and 0.1.8's deployment, build id
  `release`, `c98ad545df68...`.
- The VM's `/tmp/tmp.*` folders: 0 before and 0 after ([deployments-after.txt](deployments-after.txt)): the tool's temporary folder was
  removed.
- The judge: FAIL, "booted tgos 0.1.8, build id release, digest read: ...: build id 'dev-20261216'" ([release-judge-deployments.txt](release-judge-deployments.txt)):
  only the build id does not fit, as expected for a pin build.

The script's checks of the entry in steps 3 and 5 (`grep -q 'tgos.mode=protected'` without anchors) would also have matched a
General start's skip lines; each start's entry is shown by its record's `## entry` section, and the boot ids all differ.

Not shown: a PC; the NVIDIA image; a measurement that fails with a TPM present; a protected start that interrupts the migration
**[UNTESTED]**: step 9 could not either ([its record](../step9/4b-not-possible.txt)), because both scripts ask only after the start
has finished, and in both runs the start finished 2 to 4 s after the migration ended (and the script's ssh login waited for
`systemd-user-sessions`, which came after TuneD's failure). A later try must restart as soon as ssh answers, before
`systemctl is-system-running --wait`, or watch the serial console.

An independent review of the step 8b and step 9 records found 12 points, all acted on ([review](../review-records-8b-9.md)).
