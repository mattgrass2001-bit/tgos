# Keep-version (PR 207) in a lab VM: three entries with an added package, and the version that works is the default after GRUB's fallback (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`: QEMU with OVMF, Secure Boot on, a software TPM), on `dev` at `c0e5c10`, built in
the lab (its GitHub image run passed; the build's facts are in
[../../status-torn-reads/vm/build/](../../status-torn-reads/vm/build/)). `c0e5c10` contains PR 207 (`06d1331`). Run on
2026-12-22. Nothing here was seen on a PC. The steps are those of [../README.md](../README.md), "The case for a VM".

The VM starts from the snapshot `c0e-ready`: `c0e5c10` first (`a4c14c04…`), 0.1.8 second (`cba976f5…`,
`sha256:9a5aacfd78cf`), migrated and pinned. Script: [caseE.sh](caseE.sh). Run 1 was stopped at step 3 for another
thread's use of the PC ([run-1-stopped/](run-1-stopped/)). It also showed that the script's first `dep()` followed the
start's `ostree=` link, which names the other deployment after `set-default`. The fix reads the `*` line of
`ostree admin status`. Run 2 is the whole case ([run-2/](run-2/), [run-2/caseE.log](run-2/caseE.log)).

## Results (run 2)

| Step | Expected | Seen | Pass or fail |
|---|---|---|---|
| 1. `rpm-ostree install hello`, restart | three entries, the third the older version and pinned; `kept-version.json` names it | three entries: the new one (`330263df…`), `c0e5c10` (rollback), 0.1.8 `cba976f5…` with "Pinned: yes"; `kept-version.json`: `{"kept": {"cba976f5….0": …}}`; at the shutdown: "45.20261207-tgos.0.1.8 (sha256:9a5aacfd78cf) stays on this PC (pinned), because what is loaded is the running version once more …" ([run-2/E1-layered.txt](run-2/E1-layered.txt)) | **pass** |
| 2. an update (the `e921e7f` build, by `rpm-ostree rebase`), restart | two entries, no pin, no note | two entries (`06e70498…` and `330263df…`), no pin, no `kept-version.json`; at the shutdown: "0.1.8 (sha256:9a5aacfd78cf) is not needed any more: it leaves this PC with this restart" ([run-2/E2-updated.txt](run-2/E2-updated.txt)) | **pass** |
| 3. from `c0e-ready`: `hello` with a lab unit that restarts each start of the deployment that has it, before greenboot's check | after GRUB's fallback, "is the boot menu's first entry now"; no SELinux denial naming `ostree`; the next restart starts the same version | five restarts on the console (the reboot and four starts of `87f2597a…`, the deployment with `hello`), then `c0e5c10` (`a4c14c04…`) answered; greenboot: "GRUB kernel fallback detected …", "Making GRUB fallback permanent by rolling back …", "error: Rollback: Rollback (ostree): Rollback is not container image based"; then TGOS's green script: "… which GRUB started instead of the version that did not start, is the boot menu's first entry now: greenboot's own way back did not make it that (KI-192)"; `ostree admin status`: `a4c14c04…` first, `87f2597a…` second, 0.1.8 third and pinned; denials naming `ostree`: none; the next restart: `a4c14c04…` again ([run-2/E3-fallback-greenboot.txt](run-2/E3-fallback-greenboot.txt), [run-2/E3-fallback.txt](run-2/E3-fallback.txt), [run-2/E3-next-entries.txt](run-2/E3-next-entries.txt)) | **pass** |

In step 3, greenboot's own way back failed. bootc refused the rollback because the other deployment ("Rollback (ostree)") is
not a container image: it was made by rpm-ostree for the layered package. PR 207's green script then made the running
version the first entry with `ostree admin set-default`. That is the case PR 207 was written for (KI-192).

## What this does not show

- Anything on a PC.
- The kinds of SELinux denials. The fallback start had 19 denials (`avc:  denied` in its journal), none naming `ostree`. Their
  kinds were not recorded, and the VM was taken back to its snapshot afterwards.
- A small `/boot` with three different kernels: the three deployments here share a kernel.
- [run-2/E3-starts.txt](run-2/E3-starts.txt) starts with run 1's line (06:20:43), because the file was appended to. Run 2's
  line is the 07:31:51 one.
