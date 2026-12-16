# E-231 step 10: a restart while tgos-verity-migrate runs, and why bootc waits meanwhile (VIRTUAL, 2026-12-16)

The pin build of steps 8b and 9 (`localhost/tgos:pin-c4ebea4`, PR 167's head c4ebea4), its LAB unattended ISO (c4ebea4's
`lab/image-iso.sh`, into a new folder; 6,952,390,656 bytes; never published; deleted after each install), installed into a **new** lab
VM with an empty 64 GB disk and a fresh software TPM, Secure Boot on, as in [step 9](../step9/README.md). **VIRTUAL**, one run of each
attempt. Scripts: [e231-10.sh](e231-10.sh) (attempt 2; attempt 1's: [attempt1/e231-10-attempt1.sh](attempt1/e231-10-attempt1.sh)),
[e231-probe.sh](e231-probe.sh) with [e231-probe.service](e231-probe.service), [e231-collect10.sh](e231-collect10.sh) (step 8b's collect
plus the start-up's state), [e231-locktrace.py](e231-locktrace.py), [e231-verity-count.py](e231-verity-count.py). Reviewed before
their runs: [review-scripts-10.md](../review-scripts-10.md), [review-scripts-10-attempt2.md](../review-scripts-10-attempt2.md).

## Attempt 1 (VM `e231-mid`): no login answers while the migration runs

[attempt1/](attempt1/). The install took 1151 s. Before the first start, read offline: all 223,177 regular objects without fs-verity
(ENODATA: `.file` 172,207, `.dirtree` 50,621, `.commit` 259, `.dirmeta` 90), the `.ostree.cfs` without it, sha256 `c7268343...`, as in
step 9 ([3-installed-disk.txt](attempt1/3-installed-disk.txt); this count finds 17,479 symlinks, step 9's 17,477: step 9's program
walked every folder under `objects/`, this one only `objects/<2 hex>/`). The script's first run stopped at its own check of root's key
file before writing anything back (the lab container has no `getfattr`; [e231-10-run1.log](attempt1/e231-10-run1.log)); the second run
went on from the same, never-started install ([e231-10b.log](attempt1/e231-10b.log)). Attempt 1 differs from the reviewed
[e231-10-attempt1.sh](attempt1/e231-10-attempt1.sh) only in these two points: the key file's check in Python, and the `FROM=3` resume.

The one change before the first start: root got the lab user's key file, so that root could log in over ssh during the start
([3-root-key.txt](attempt1/3-root-key.txt)). The first start (protected, after MokManager), from its journal read later
([logins-journal.txt](attempt1/logins-journal.txt), [e231-logins.sh](attempt1/e231-logins.sh)):

- `tgos-verity-migrate` started at 9.03 s and ended at 79.2 s (70.2 s; 2.5 G memory peak).
- root's key was accepted at 12.0 s, and logind opened the session at 12.05 s, but the first command over that connection ran only at
  72.8 s of uptime ([e231-10b.log](attempt1/e231-10b.log)), right after TuneD's start had failed (start timed out at 55.5 s; `tuned` and
  a `bootc` it had started were killed with SIGABRT at 70.8 s). Between those two points nothing was traced. The ordering in this
  image: `bazzite-hardware-setup.service` is After=`tuned.service` and Before=`systemd-user-sessions.service`; logind orders a login's
  session after `systemd-user-sessions.service` (systemd's design, not traced here).
- So the commands meant for the migration ran from 78.6 s on, after it had ended: `ostree admin status`, `rpm-ostree status`,
  `ostree config get` (`maybe`) rc 0, `bootc status` returned; a sample of 200 objects all with fs-verity. The reset was not made, and
  `e231-mid` is used up (kept, stopped).

## Attempt 2 (VM `e231-mid2`): a probe inside the VM

[attempt2/](attempt2/). The install took 1150 s; the disk before the first start as in attempt 1
([3-installed-disk.txt](attempt2/3-installed-disk.txt)). The lab's changes, made offline before the first start, each a root-owned
file with the SELinux label of its neighbours ([3-lab-changes.txt](attempt2/3-lab-changes.txt)): root's key file, and a probe
(`/etc/e231/`, `/etc/systemd/system/e231-probe.service`, enabled; After=`tgos-verity-migrate.service`). Then a snapshot. The probe
writes its records to `/var/lib/e231-probe/<start>-<boot id>/`, syncs them, and writes short lines to the serial console, which the lab
host waits for ([1-probe-lines.txt](attempt2/1-probe-lines.txt), [2-probe-lines.txt](attempt2/2-probe-lines.txt)).

### Start 1 (protected): the lock trace during post-copy, then a hard reset

The records: [probe-at-reset/1-.../](attempt2/probe-at-reset/), taken from the disk after the reset. `tgos-verity-migrate` started at
10.16 s; the probe saw `ostree admin post-copy` at 27.4 s of uptime (17.3 s into the migration) and started four commands at 29.55 s,
each with a 10 s timeout (not 20 s, so that they end before the reset):

| command | result |
|---|---|
| `bootc status --format=json` | **rc 124: timed out** (ended at 39.70 s) |
| `ostree admin status` | rc 0 after 0.7 s |
| `rpm-ostree status` | rc 0 after 1.4 s |
| `ostree config --repo=/sysroot/ostree/repo get ex-integrity.fsverity` | **rc 137: killed** 2 s after its timeout (ended at 41.70 s) |

The lock trace, 25.3 s and 27.8 s into the migration ([lock-trace-a.txt](attempt2/probe-at-reset/1-e9461522a85d44a3827ec81a5d243b0b/lock-trace-a.txt),
[lock-trace-b.txt](attempt2/probe-at-reset/1-e9461522a85d44a3827ec81a5d243b0b/lock-trace-b.txt)), the same both times:

- **`ostree admin post-copy` (PID 2269) holds ostree's sysroot lock**: an OFD write lock on `/sysroot/ostree/lock` (its fd 7; fdinfo
  `OFDLCK ADVISORY WRITE`; `/proc/locks` and `lslocks` the same, inode 992243). post-copy itself was in disk sleep (D) in btrfs's
  `readdir` (`read_extent_buffer_pages`): it was still reading the objects' folders.
- **`bootc status` (PID 2383) waited for a child process** (`do_wait`). Which child, and what that child waited for, is not shown: the
  trace lists processes by name, and the child's name was not on its list.
- **Every `ostree config` on the system repository hung in the kernel, not on the lock**: ours (PID 2381) in D in `path_mount`, and one
  started by `bootupctl` (PID 2277, `bootloader-update.service`'s job was running) for `get sysroot.bootloader` (PID 2282) in D in
  `btrfs_sync_fs` -> `filemap_writeback` -> `wbt_wait`: the remount that `ostree config` makes for the read-only `/sysroot` syncs the
  filesystem, and that write-back was throttled.
- TuneD had not started yet (its start job was waiting); `systemd-user-sessions` was waiting too (`systemctl list-jobs` in the traces).

At 43.58 s of uptime (30.5 s into the migration; the sample of 200 objects, the collect and `ostree config get` still running, so the
probe stopped waiting at its 30 s limit) the probe wrote "ready for the reset", and the host made `system_reset` and at once `stop`
(the VM paused, [1-reset.txt](attempt2/1-reset.txt)).

**The disk as the reset left it**, read offline while the VM was paused ([1-after-reset-disk.txt](attempt2/1-after-reset-disk.txt)):
**all 223,177 objects still without fs-verity**, the `.ostree.cfs` without it. Whether post-copy had switched any on before the
reset (and the reset lost it) or had not got that far (it was still reading folders) is not shown. The probe's synced records were all
there.

### Start 2 (protected): unpinned, the migration again, a clean reboot during it

[probe/2-.../collect.txt](attempt2/probe/2-4e1ca80a031f491fa3bb0b15dd09a955/collect.txt): it came up; `/` without `verity=require`;
`.ostree.cfs` without the `V` flag; PCR 11 = `enter-initrd`, **`tgos-deployment:composefs:cfs-sha256:c7268343...`**, `leave-initrd`,
`sysinit`, `ready`, the replay equal. greenboot's check passed at 8.76 s. The migration started again at 7.91 s; at 10.2 s into it
(18.15 s of uptime, post-copy running) the probe ran `systemctl reboot`. From the next start's journal
([3-journal-of-starts-1-2.txt](attempt2/3-journal-of-starts-1-2.txt)) and the console ([2-console.txt](attempt2/2-console.txt)):

- `tgos-verity-migrate` was stopped at once: "Stopping" at 18.287 s, "Deactivated successfully" at 18.292 s (1.3 s of CPU over 10.6 s,
  500.5 M memory peak). post-copy did not delay the shutdown.
- `reboot.target` at 24.6 s; then `systemd-shutdown` could not unmount two filesystems ("blocked by: plymouthd", "Unable to finalize
  remaining file systems, ignoring"), the watchdog did not stop, and the kernel restarted at 49.48 s: **31.3 s from the probe's line**
  (the lab host measured 31.1 s, [2-shutdown.txt](attempt2/2-shutdown.txt)). What the last 25 s were spent on is not shown.

### Start 3 (protected): the migration to its end, 12 min 37 s

[3-collect.txt](attempt2/3-collect.txt), [3-migration.txt](attempt2/3-migration.txt), and the start's journal read afterwards
([3-start-read-later.txt](attempt2/3-start-read-later.txt), [e231-readstart.sh](attempt2/e231-readstart.sh)):

- Unpinned (PCR 11 `composefs:...c7268343...`, the replay equal; PCR 0-7 and 9 equal).
- **The migration took 12 min 37.4 s** (18.0 s of CPU, **3.4 G memory peak**), against 70.2 s in attempt 1 and 64 s in step 9. Why is
  not shown.
- TuneD's start timed out at 58.2 s; the `bootc` and a `mount` it had started got SIGABRT and SIGKILL, and **the `mount` (PID 2818) could
  not be killed** ("Processes still around after final SIGKILL", "remains running after unit stopped"); TuneD failed at 133.9 s,
  `tuned-ppd` with it. `systemd-user-sessions` finished at 134.6 s; root's ssh answered 161 s into the migration.
- Then `systemd-hostnamed`, `systemd-localed` and `tgos-status` timed out at their starts (181.9 s, 209.2 s, 254.7 s): not traced.
- The start finished after 5 min 45.7 s, `degraded`. greenboot's check passed at 16.4 s. No core dumps.

### Start 4 (protected, a clean restart): pinned

[4-collect.txt](attempt2/4-collect.txt), [4-every-object.txt](attempt2/4-every-object.txt),
[4-status-commands.txt](attempt2/4-status-commands.txt): `/` with **`verity=require`**; PCR 11 = `enter-initrd`,
**`tgos-deployment:composefs-verity:cfs-sha256:c7268343...`**, `leave-initrd`, `sysinit`, `ready`, the replay equal (`123bb90f...`, the
same value as step 9's pinned start); **every one of the 223,177 objects and the `.ostree.cfs` with fs-verity**; `ostree admin status`,
`bootc status` and `rpm-ostree status` rc 0; the start finished in 10.1 s, `running`, TuneD and `tuned-ppd` active; K-6 pass; K-11 fail
(not counted, as in step 9); `met_on_virtual_tpm`. Then the probe was removed ([4-probe-removed.txt](attempt2/4-probe-removed.txt));
root's key file stays. The VM is kept, stopped.

### The TPM

In every start the same persistent handles (`0x81010001`, `0x81010016`) and NV indexes (`0x1C00002`, `0x1C00016`, `0x1C08000`), the
ones `swtpm_setup` made ([swtpm-setup-created.txt](attempt2/swtpm-setup-created.txt)); no SRK at `0x81000001`.

## What this means for D-115's migration

- A start with the migration running is not usable for a person: no login until it ends (attempt 1), TuneD fails, and in start 3 a
  `mount` that TuneD's `bootc` started got stuck in the kernel for the whole 12-minute migration.
- What waits is not only ostree's sysroot lock (held by post-copy): `ostree config` on the system repository (used by `bootupctl` and by
  `tgos-verity-migrate` itself) hangs in the remount's filesystem sync.
- A hard reset 30 s into the migration left the disk with no fs-verity at all, and the next start was unpinned and came up; a clean
  reboot 10 s into it stopped post-copy at once. The migration finished on the third try, and the fourth start was pinned with every
  object checked.
- Not shown: why start 3's migration took ten times as long; what `bootc status` waited for; whether post-copy had switched any object
  on before the reset; a PC; the NVIDIA image.
