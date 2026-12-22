# The fs-verity walk of an updated deployment, measured in the VM (VIRTUAL, 2026-12-22)

Why: in 0.1.9 candidate 4's release run, the security suite's cases between 17:35:59 and 17:37:09 UTC took 10 to 25 times as long as in
candidate 2's. N-12 failed because the ssh call that reads `tgos attest --help` gave up without an answer (ServerAlive 5 s x 4), so the
attestation went without `--allow-insecure-http` and was refused ([../../../M5/0.1.9/suite.log](../../../M5/0.1.9/suite.log),
[../../../M6/tgos-dev-0.1.9/N-12/](../../../M6/tgos-dev-0.1.9/N-12/)). This starts two minutes after the start, when
`tgos-verity-migrate.timer` starts the walk, because the snapshot `m6-protected-0.1.9` (updated from 0.1.8) is not yet marked.

Set-up: `tgos-dev` from `m6-protected-0.1.9` (candidate 4, eae9c50b), started as the release test starts it (Secure Boot on, virtual TPM, vIOMMU).
Nothing else of ours ran in the lab or on the PC (lab container's journal and the host's, read-only, 17:33-17:41 UTC and during this measurement).
The VM's disk is a qcow2 file (`cache=writeback`, virtio-blk) on the PC's NVMe SSD (btrfs, 82 % full). Script: [walk-measure.sh](walk-measure.sh), log:
[walk-measure.log](walk-measure.log).

## B. Logins during the walk

From 90 s after the start until 60 s after the walk's unit ended: a fresh `ssh ... true` every 3 s, each its own process (ConnectTimeout 60, no
ServerAlive) ([B-logins.txt](B-logins.txt)). Inside, a root logger every 2 s (started at 33 s): pressure, Dirty and Writeback, every task in D state
with its stack ([B-guest-log.txt](B-guest-log.txt)). On the host, `/proc/pressure/io` every 2 s ([B-host-pressure.txt](B-host-pressure.txt)). Then the
start's whole journal ([B-journal.txt](B-journal.txt)) and the unit ([B-unit.txt](B-unit.txt)).

| | during the walk (120.7-751.3 s) | outside it (90-120 s, 751-811 s) |
|---|---|---|
| logins | 210 | 32 |
| median | 3.18 s | 0.24 s |
| 90th percentile | 6.91 s | 0.28 s |
| slowest | 45.8 s (at 376 s), then 25.5, 23.5, 21.0 s | 0.55 s |
| over 5 s / over 20 s | 27 / 4 | 0 / 0 |
| guest I/O pressure, `some avg10` | median 68.5, highest 88.2 | median 2.2 |
| host I/O pressure, `some avg10` | median 4.7, highest 18.3 | median 0.1 |

Every login succeeded. The walk: started at 120.7 s by the timer, ended at 751.3 s (631 s). It reported "fs-verity switched on for 187497 objects
without the sysroot lock (0 had it, 17725 skipped, 0 left without)" and "synced its filesystem 72 times in 546.3 s (71 for its own 64 MiB, 0 for the
system's Dirty, 1 at its end)". `ostree admin post-copy` and the mark took 5 s. CPU 30.3 s, `Nice=19`, `IOSchedulingClass=3` (idle). Dirty stayed
under 78 MB, Writeback under 1.8 MB.

Where the time goes (394 samples):

- `sshd-session` was in D state in 226 samples. It waited in `fdatasync` -> `btrfs_sync_file` -> `btrfs_sync_log` -> `wait_log_commit`, and in
  `wbt_wait` (writeback throttling, `rq_qos_wait`) under `blk_mq_submit_bio`, also from `write_dev_supers`. A login's session opens
  `pam_lastlog2`, which writes the SQLite file `/var/lib/lastlog/lastlog2.db`. The journal has 102 "pam_lastlog2(sshd:session): SQL error:
  database is locked" lines from logins that overlapped.
- The walk itself was in `build_merkle_tree` (reading the file) and in `syncfs` -> `wb_wait_for_completion`. The btrfs flush workers and
  `btrfs-transaction` were in `wbt_wait` too.
- The VM's disk `vda` has the scheduler `none`, reports itself as rotational, and has `wbt_lat_usec` 75000. With `none`, the walk's idle I/O class
  does not put its requests behind anyone else's. Each fsync of anyone else waits for a btrfs log commit behind the walk's writes.

## C. A restart during the walk and after it

`systemctl reboot` over ssh; the serial console with the lab host's time per line until "reboot: Restarting system"
([C1-console.txt](C1-console.txt), [C2-console.txt](C2-console.txt)).

| | asked at | "Restarting system" | length |
|---|---|---|---|
| C1, 40 s into the walk (uptime about 160 s) | 18:52:20.1 | 18:52:30.1 (kernel 171.6 s) | 9.9 s; the longest wait 2.2 s, on greenboot-healthcheck's stop job ("3s / 15s") |
| C2, 20 s after the walk had ended | 19:07:14.9 | 19:07:17.6 (kernel 873.4 s) | 2.7 s |

C1 did not repeat the release run's slow shutdown. In the run, the restart was asked about 170 s into the walk, not 40 s. Its console was not kept
with times: the protected phase's console was saved at 17:33, and the general phase's begins at "Unmounting boot.mount". A restart at 170 s into
the walk was not measured here (the PC had to go back to the release run). What the shutdown waited for in the run is therefore not shown.

## What this shows, and what it does not

- Shown (VIRTUAL): during the walk of an updated deployment, a login in this VM takes 3 s at the median and up to 46 s, against 0.24 s without it;
  the logins wait for btrfs log commits that the walk's writes hold up. That explains the suite's slow cases and N-12's empty help call.
- Not shown: whether the same happens on real hardware (an NVMe SSD with its own queue, not a qcow2 file); why the run's shutdown took about two
  minutes.
