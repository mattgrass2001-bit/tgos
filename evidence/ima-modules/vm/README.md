# E-373 to E-375 in a lab VM: IMA's module entries and K-12 on a protected start with critical data (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM) on `dev` at `c49ddf4`, kernel
`7.3.6-ogc4.1.fc45.x86_64`, built in the lab (build facts and its passed GitHub image run:
[../../fixes/init-restart/vm/build/](../../fixes/init-restart/vm/build/)). `c49ddf4` contains K-12 (PR 213, `f8f373b`)
and `ima_policy=critical_data` on the protected entry (PR 215, `469fa99`). Run on 2026-12-22. Nothing here was seen on a
PC, and no module was loaded on a PC. Script: [caseG.sh](caseG.sh), reviewed before the run. Records: [runs/](runs/),
log [runs/caseG.log](runs/caseG.log). Each step saved IMA's list, `/proc/modules`, IMA's policy and `tgos status --json`
(`runs/STEP.txt`, `runs/STEP-status.json`). K-12's evidence fields are in `STEP-status.json` (`checks[K-12].evidence`);
`runs/STEP-k12.txt` holds K-12's first 600 characters only.

PR 215 is in the build, so the protected entry already has `ima_policy=critical_data`, and the steps are the E-375 ones
(G1 to G4b). G-A is the normal protected start.

## Results

| Step | Seen | Expected | |
|---|---|---|---|
| G-A, a protected start | `tgos.mode=protected ima_policy=critical_data`; 96 modules loaded, 102 module files in IMA's list, none loaded without an entry. K-12 **pass**: "Of the 106 IMA entries after boot_aggregate that the TPM binds, 102 are module files and 0 modules loaded from memory that TGOS published …, and no entry is of another module" ([runs/GA.txt](runs/GA.txt), [runs/GA-k12.txt](runs/GA-k12.txt)) | pass | as expected |
| G1, the first entries | entry 0 `boot_aggregate` (ima-ng), entry 1 `kernel_version` (ima-buf, the text `7.3.6-ogc4.1.fc45.x86_64` in hex), entry 2 `fuse.ko` ([runs/G1-head3.txt](runs/G1-head3.txt)) | `kernel_version` as entry 1 | as expected |
| G2, K-12 | the same as G-A | pass | as expected |
| G3, `modprobe -v dummy` | `insmod …/kernel/drivers/net/dummy.ko`, rc 0; 103 module files; K-12 **pass** ([runs/G3-load.txt](runs/G3-load.txt), [runs/G3-k12.txt](runs/G3-k12.txt)) | still pass | as expected |
| G4a, a copy of a module, `xz -dk`, `insmod` of the copy | the script picked `nlmon`, an in-tree module, and the in-tree modules are uncompressed: `modinfo -n nlmon` is `…/nlmon.ko`, so `xz -dk` said "File format not recognized". The copy in `/tmp` has the shipped file's digest (`3a3dee62…`), `insmod /tmp/nlmon.ko` worked, and K-12 stayed **pass** ([runs/G4a-load.txt](runs/G4a-load.txt)) | fail: a file entry whose digest is an unpacked module (the release lists those only for `init_module` buffers) | **not shown**: as run, G4a only shows that a copy under `/tmp` with the release's bytes is judged by its digest, not its path. The `extra/` modules are compressed (13 `.ko.xz` entries in IMA's list), but the audit thread notes that an unpacked release module's digest is listed too, so an unpacked `extra/` module would also pass; it was not tried |
| G4b, a fresh protected start; the same bytes through `init_module` (syscall 175) | the syscall returned 0 (errno 0), `nlmon` loaded. IMA has no file entry for it, and K-12 **pass**: "102 are module files and 1 modules loaded from memory that TGOS published" ([runs/G4b-load.txt](runs/G4b-load.txt), [runs/G4b-k12.txt](runs/G4b-k12.txt)) | one more known buffer, pass | as expected |

K-12's evidence fields ([runs/GA-status.json](runs/GA-status.json) and the others):

| Step | judged | files_known | buffers_known | unknown |
|---|---|---|---|---|
| G-A | 106 | 102 | 0 | none |
| G3 | 107 | 103 | 0 | none |
| G4a | 108 | 104 | 0 | none |
| G4b | 107 | 102 | 1 | none |

The other judged entries are `kernel_version` and SELinux's critical data (`selinux-state` twice, `selinux-policy-hash`).

IMA's policy could be read in each step (`runs/STEP.txt`, "## policy"): `measure func=KEXEC_KERNEL_CHECK`,
`appraise func=POLICY_CHECK appraise_type=imasig`, `measure func=MODULE_CHECK`, `measure func=CRITICAL_DATA`.

## Before committing: what the lists hold

All the records were searched (`grep -rhoiE` for `/home/`, the lab user's name, e-mail addresses, `dm-N`, `/dev/mapper`,
`luks-`, UUIDs). IMA's lists and `/proc/modules` hold no device-mapper name, no home folder and no UUID. UUIDs are in other
files and are the lab VM's own: its `root=UUID=` and `boot=UUID=` in `STEP-status.json` (the measured command line), its
EFI partition GUID in `G4b-console.txt`, and boot ids in `caseG.log`. Nothing of a PC is in them.

## What this does not show

- K-12's fail. Neither G4a as run nor an unpacked `extra/` module (listed too, as the audit thread notes) makes an entry
  that the release does not list; a module with valid signatures and an unknown digest was not made.
- Anything on a PC, or a kernel other than 7.3.6.
