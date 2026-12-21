# E-231 step 11: the first start's timing with E-263's migration (VIRTUAL, 2026-12-16/17)

E-263 (#177) moves `tgos-verity-migrate` to a timer two minutes into the start, after greenboot's check and TuneD, gives the objects
fs-verity in its own process without ostree's sysroot lock (the walk), and only then runs a short `ostree admin post-copy`. The build:
`dev`'s head **e921e7f** (#177's squash merge, on 2a1f551 = #174, E-273), built in the lab as `localhost/tgos:pin-e921e7f`
([build/](build/), [e231-11-build.sh](e231-11-build.sh); `dev`'s image run on GitHub for e921e7f passed:
[github-image-run-e921e7f.json](build/github-image-run-e921e7f.json)). The build script's check of PR 177's head failed (that commit is not in
the lab clone: a squash merge), and its facts step stopped at a quoting error; the facts were made by hand afterwards with
[facts11.sh](build/facts11.sh) ([build/e231-11-build.log](build/e231-11-build.log)). The migration's files are the same in e921e7f as at PR 177's
head 2b029a7 ([pr177-files-vs-e921e7f.txt](build/pr177-files-vs-e921e7f.txt), compared in a clone that has both). **VIRTUAL**, lab VMs with software TPMs, one run of each case.

Scripts: [e231-11.sh](e231-11.sh) (the host side) and [e231-watch.sh](e231-watch.sh), a watcher copied into the VM over ssh and started
with `systemd-run` as soon as ssh answers. Every 0.2 s (0.05 s during the walk) it writes each change of the timer, the service, its
phase (an `ostree config` child, an `ostree admin post-copy` child, or neither: the program's own walk), greenboot's check, TuneD and
`tuned-ppd`, and `is-system-running` to `timeline.log`; every 2 s while the migration runs it writes Dirty and Writeback and the kernel
stack of every task in D state to `writeback.log`; its timed checks go to `actions.log`. Reviewed before the run
([review-scripts-11.md](../review-scripts-11.md)). The image has no `powerprofilesctl`: the power-profile switch goes through
`busctl` on `org.freedesktop.UPower.PowerProfiles` (tuned-ppd's API), each call under `timeout 60`. The 200 MiB reads use
`dd iflag=direct` on `/usr/lib64/libQt6WebEngineCore.so.6.11.2` (during the walk) and `/usr/lib/locale/locale-archive.real` (after);
QEMU's disk cache is `writeback`, so the lab host's memory may serve them: the numbers are the guest's view only.

## Run A: an update (tgos-dev from m6-protected-0.1.8)

The build served signed by the lab registry, `bootc switch` (677 s), then the first start of the new deployment, protected
([A0-served.txt](A0-served.txt), [e231-11a.log](e231-11a.log)).

| | A1: first start, a clean reboot during the walk | A2: the next start, the migration to its end |
|---|---|---|
| start finished (`systemd-analyze`) | 13.5 s | 10.0 s, `running` |
| greenboot's check passed / TuneD / tuned-ppd / user sessions | 12.8 s / 12.2 s / 12.3 s / 12.2 s | 9.3 s / 8.9 s / 8.9 s / 8.9 s |
| first ssh login (the lab host's poll) | 14.2 s | 13.6 s |
| the timer fired | 120.0 s | 120.2 s |
| `ostree config` (the setting) | not caught (set between two samples) | 120.4 s to 120.7 s |
| the walk (no lock) | 120.0 s, stopped by the reboot at 126.4 s | 120.7 s to 218.3 s (**97.6 s**) |
| `ostree admin post-copy` (the lock) | did not run | 218.3 s to about 223.4 s (**about 5 s**) |
| the service's journal | stopped at once by the reboot ("Stopping" 127.43 s, "Deactivated" 127.78 s) | "fs-verity switched on for 177013 objects without the sysroot lock (10411 had it, 17719 skipped)"; 26.3 s CPU over 1 min 43.2 s |
| memory peak (`MemoryPeak`; `MemoryHigh=512M`) | 512.5 M | 537,518,080 bytes (512.6 M) |
| core dumps | none | none |

Records: [A-watch/1-3451293e9c984c7cb32f7142179de0af/](A-watch/1-3451293e9c984c7cb32f7142179de0af/), [A-watch/2-d04fd0d881d14d17ad79d73abf59184f/](A-watch/2-d04fd0d881d14d17ad79d73abf59184f/), [A1-journal.txt](A1-journal.txt),
[A1-migrate-journal.txt](A1-migrate-journal.txt), [A2-journal.txt](A2-journal.txt), [A2-analyze.txt](A2-analyze.txt).

**During the walk (A1, 2.7 s into it):** `ostree admin status` 0.01 s, rc 0; `bootc status --format=json` 2.08 s, rc 0; the 200 MiB
read 0.27 s (776 MB/s); the power profile `balanced` to `performance` 0.36 s and back 1.00 s, rc 0, TuneD's `bootc` calls each
answering "No changes needed for source 'tuned'"; Dirty was 92 MB at the checks' start, and a `mount` was in D state in
`wb_wait_for_completion` at 123.7 s and at the reboot ([writeback.log](A-watch/1-3451293e9c984c7cb32f7142179de0af/writeback.log)), without a call waiting long ([actions.log](A-watch/1-3451293e9c984c7cb32f7142179de0af/actions.log),
[ppd-walk-journal.txt](A-watch/1-3451293e9c984c7cb32f7142179de0af/ppd-walk-journal.txt)). **The reboot during the walk**: the watcher's `systemctl reboot` at
126.4 s; the service was stopped in 0.35 s; the kernel restarted 2.5 s after the watcher's line ([A1-shutdown.txt](A1-shutdown.txt));
the next start came up. At that shutdown E-273's unit armed the count: "the next starts of sha256:86589dc726c0 are counted
(boot_counter=4)"; A2 passed greenboot's check.

**During post-copy (A2):** the switch to `performance` began at 218.57 s and **took 4.86 s**: TuneD's `bootc` answered at 223.42 s, right
after post-copy ended (last seen 223.33 s), so it waited for the lock; the switch back took 1.29 s
([ppd-post-copy-journal.txt](A-watch/2-d04fd0d881d14d17ad79d73abf59184f/ppd-post-copy-journal.txt)). After the migration the 200 MiB read took 0.14 s (1.6 GB/s).

**Write-back during the walk (A2)** ([writeback.log](A-watch/2-d04fd0d881d14d17ad79d73abf59184f/writeback.log)): Dirty rose to 355 MB (at 139.8 s) and fell back in
waves; Writeback stayed under 2 MB. Tasks in D state in the 2 s samples: the migration itself (`folio_wait_bit_common` 22 times,
`read_extent_buffer_pages` 4), btrfs's flush worker in `rq_qos_wait` (5), other workers (`rq_qos_wait`, `lock_extent_buffer_for_io`),
one `ostree` in `rq_qos_wait`. No `bootc` call in A1 or A2 timed out (the only "timed out" lines in their journals are the kernel's clocksource
watchdog); greenboot's green check `tgos-failed-updates` passed in A1, A2 and A3; TuneD's `chcon` got SELinux denials (`mac_admin`) at each
profile switch, as before this change (not looked into). The I/O scheduler of the VM's disk is `none` ([schedulers.txt](A-watch/1-3451293e9c984c7cb32f7142179de0af/schedulers.txt)), under
which the service's `IOSchedulingClass=idle` has no effect.

**A3, the protected start after the migration** ([A3-collect.txt](A3-collect.txt), [A3-every-object.txt](A3-every-object.txt)): `/` with
`verity=require`; the `V` flag on `.ostree.cfs`; PCR 11 = `enter-initrd`,
**`tgos-deployment:composefs-verity:cfs-sha256:3994cf0c...`**, `leave-initrd`, `sysinit`, `ready`, the replay equal; PCR 0-7 and 9 equal;
**every one of the 245,994 objects** (both deployments') and both `.ostree.cfs` with fs-verity; `ostree admin status`, `bootc status`,
`rpm-ostree status` rc 0 ([A3-status-commands.txt](A3-status-commands.txt)); `met_on_virtual_tpm`, K-11 fail (not counted, as in
steps 9 and 10); grubenv `boot_success=1`, `tgos_counted=running:sha256:86589dc7...` ([A3-grubenv.txt](A3-grubenv.txt)). The log's
"!! A3: objects without fs-verity" is a false alarm: the check matched the line of `repo/config`, which is not an object (fixed for run
B). Then a snapshot `e231-11-after-a` for the E-273 case.

## Run B: an ISO install (VM e231-fix2)

The build's LAB unattended ISO (242 s, 6,952,409,088 bytes; never published; deleted after the install; the first try used another
build of it, 254 s, 6,952,413,184 bytes), installed into a new VM in
1100 s, Secure Boot on ([e231-11b2.log](e231-11b2.log), [B-iso-evidence/](B-iso-evidence/)). **The first try (VM e231-fix) recorded no
migration** ([B-try1/](B-try1/)): the watcher ended 3 s after it started, saying "30 minutes without the migration's end", because it
timed itself with bash's `SECONDS`, which follows the wall clock, and the fresh install's clock jumped (probably, as in step 9; not
recorded). The host then restarted the VM before the timer had fired. The watcher now times itself by `/proc/uptime`; the second try
used a new VM.

| | B1: first start (after MokManager), the migration to its end |
|---|---|
| start finished / `is-system-running` | 18.2 s / `running` at 18.4 s |
| greenboot's check passed | 11.9 s |
| first ssh login (the lab host's poll) | 13.1 s |
| the timer fired | 120.1 s |
| `ostree config` | 120.2 s to 120.5 s |
| the walk | 120.5 s to 189.5 s (**69.1 s**) |
| post-copy | 189.5 s to about 193.3 s (**about 4 s**) |
| the service's journal | "fs-verity switched on for 172209 objects without the sysroot lock (0 had it, 17480 skipped)"; 24.6 s CPU over 1 min 13.3 s |
| memory peak | 537,604,096 bytes (512.6 M) |
| core dumps | none |

**During the walk (2.6 s into it):** `ostree admin status` 0.01 s; `bootc status` 3.29 s, rc 0; the 200 MiB read 1.42 s; the switch to
`performance` 1.73 s, and **back to `balanced` 18.60 s**: TuneD's `bootc` calls answered at 128.15 s, 139.13 s and 146.90 s. In the
same seconds the write-back samples show a `mount` in D state, in `btrfs_reconfigure` -> `sync_filesystem` -> `wb_wait_for_completion`,
then `wait_for_commit` and `barrier_all_devices` (9 samples): a remount waiting for the filesystem's write-back
([writeback.log](B-watch/1-d16447f199d843249781e6f059224f38/writeback.log)). That this `mount` is `bootc`'s is likely (its `bootc` calls answered as it ended), not
shown. **During post-copy:** the switch to `performance` began at 189.73 s and took 4.22 s, ending after post-copy (last seen 193.27 s);
back 0.33 s. A `mount` was in D state in the remount's sync in two samples during post-copy too (190.2 s, 192.2 s), so this wait is not
separated from that one. After the migration the 200 MiB read took 0.18 s. Records: [B-watch/1-d16447f199d843249781e6f059224f38/](B-watch/1-d16447f199d843249781e6f059224f38/), [B1-last-journal.txt](B1-last-journal.txt),
[B1-analyze.txt](B1-analyze.txt).

**B2, the protected start after the migration** ([B2-collect.txt](B2-collect.txt), [B2-every-object.txt](B2-every-object.txt)):
`verity=require`; `V` on `.ostree.cfs`; PCR 11 **`tgos-deployment:composefs-verity:cfs-sha256:3994cf0c...`**, the same digest as run A's
(the update and the install of the same image give the same `.ostree.cfs`, as in steps 8b and 9); **every one of the 223,181 objects**
with fs-verity; the three status commands rc 0; `met_on_virtual_tpm`; the start finished in 10.0 s.

**kernel_check.py** (PR 177's `evidence/fixes/verity-unlocked/tools/kernel_check.py`, on a 64 MiB scratch ext4 with `-O verity` on a
loop file in the VM, B2, after the migration): "all checks hold", **exit 0** ([B2-kernel-check.txt](B2-kernel-check.txt)). (The first
try's B2 ran it too, exit 0, before any migration.)

## The TPM

In every collect of both VMs the persistent handles `0x81010001`, `0x81010016` and the NV indexes `0x1C00002`, `0x1C00016`,
`0x1C08000` that `swtpm_setup` made ([B-swtpm-setup-created.txt](B-swtpm-setup-created.txt)); nothing new.

## What this means for E-263

- The start is left alone: logins at 13 to 14 s, greenboot's check and TuneD done before the timer, `running` before the migration
  began, in the update and in the install (against step 10's 72.8 s without a login and a failed TuneD).
- The lock is held about 4 to 5 s (post-copy). A power-profile switch made then waited for it in A2 (4.9 s, TuneD's `bootc` answering
  right after post-copy); in B1 (4.2 s) a remount's sync was waiting at the same time, so the two are not separated there.
- During the walk, in B1 a profile switch waited 18.6 s while remounts' syncs waited for the walk's write-back (several `mount` processes
  in D, one still at 148.0 s; that they are `bootc`'s is likely, not shown; one run). A1's checks made no call that waited long, with
  about the same Dirty at their start and a `mount` in D as well; why the two runs differ is not shown.
- `IOSchedulingClass=idle` does nothing under the `none` scheduler of the VM's virtio disk (and NVMe disks commonly use `none` too;
  not checked on a PC).
- Not shown: a PC; the NVIDIA image; a game running during the walk; why A2's walk (97.6 s) took longer than B1's (69.1 s); why only
  B1's walk stalled a call.

An independent review of these records found 9 points, all confirmed and acted on ([review](../review-records-11.md)).
