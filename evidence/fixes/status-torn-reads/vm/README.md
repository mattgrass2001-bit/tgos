# E-370 in a lab VM: 20 protected starts measure `composefs-verity:` (VIRTUAL)

**Level: VIRTUAL.** A lab VM (`tgos-dev`, QEMU with OVMF, Secure Boot on, a software TPM, an IOMMU) on `dev` at
`c0e5c10` (built in the lab; [the GitHub image run of that commit passed](build/github-image-run-c0e5c10.json)). That
commit contains PR 201 (`0e1a7c4`, E-370). Run on 2026-12-22. Nothing here was seen on a PC.

The case is the one [../README.md](../README.md) names under "Not shown": count the PCR 11 words of many protected starts on
a build with the change.

## How it was run

1. [lab-build.sh](lab-build.sh) built `c0e5c10` into `localhost/tgos:pin-c0e5c10` ([build/](build/)). The image's
   version label is still `45.20261207-tgos.0.1.8`, as on every build of `dev` since 0.1.8.
2. [dev-base.sh](dev-base.sh) made the VM ([base/](base/)):
   - the VM `tgos-dev` from the snapshot `m6-protected-0.1.8`;
   - the build served signed by the lab registry as `registry.tgos.lab:5000/tgos:devc0e5c10`
     (`sha256:7dc7df00…`), loaded with `bootc switch --enforce-container-sigpolicy` (665 s);
   - the first start, then the lab probe in `/etc` ([lab-early-a.sh](lab-early-a.sh), [lab-early-b.sh](lab-early-b.sh));
   - `tgos-verity-migrate` to its end ([base/3-migration.txt](base/3-migration.txt): fs-verity on 187,459 objects; "the
     walk synced its filesystem 73 times in 75.4 s");
   - a protected start that measured `tgos-deployment:composefs-verity:cfs-sha256:09569b61…` with `verity=require`
     ([base/4-protected.txt](base/4-protected.txt));
   - a clean shutdown and the snapshot `c0e-ready`.
3. [caseA.sh](caseA.sh) reverted to `c0e-ready` and made 20 protected starts in a row. Start 1 is the first start of
   the reverted snapshot; starts 2 to 20 each follow `systemctl reboot` (`restart` in [cb3-lib.sh](cb3-lib.sh)). In each start, as root, it kept `journalctl -b -u tgos-measure-deployment`,
   `journalctl -b -u tgos-rawio-lock` and PID 1's `CapBnd` ([runs/start-N.txt](runs/)). The serial console of each
   restart is in `runs/start-N-console.txt` (start 1 is the snapshot's own start, so it has none). The whole log:
   [runs/caseA.log](runs/caseA.log).

## Results

[runs/table.md](runs/table.md), one row per start:

| | Seen |
|---|---|
| PCR 11 word | `composefs-verity:cfs-sha256:09569b61…` in 20 of 20 starts |
| `rawio-holder` (or any `unpinned:` word) | 0 of 20 |
| `tgos-rawio-lock` | "CAP_SYS_RAWIO left PID 1's bounding set (CapBnd 000001ffffffffff -> 000001fffffdffff)" in 20 of 20, at 2.03–2.09 s |
| The measurement | the "measuring" line at 3.15–3.22 s; "Extended PCR index 11" by 3.24 s |
| PID 1's `CapBnd` after the start | `000001fffffdffff` in 20 of 20 |
| "held by pid …" | in none |

The records do not name the image of each start. That all 20 ran `c0e5c10` rests on the snapshot and on the PCR 11
word: its composefs digest `09569b61…` is the one [base/4-protected.txt](base/4-protected.txt) measured. The default GRUB
entry can be read in the console files of starts 2 to 20 only.

## What this shows, and what it does not

- No start of this build measured `rawio-holder`, and the lock and the measurement worked in every start.
- It does not prove that the torn read is gone. The old fault was seen once in about 22 starts (E-273, on `cb3eb86`). At
  that rate, 20 good starts in a row would come from the old code about 39 % of the time ((21/22)^20). The proof of the
  fix is still the unit evidence in [../README.md](../README.md) (4,542 of 33,567 old reads wrong, 0 of 29,812 new).
  These starts show that the change does not break a protected start in a VM.
- Nothing about a PC. The development PC's protected entry is not started (see docs/status.md).
