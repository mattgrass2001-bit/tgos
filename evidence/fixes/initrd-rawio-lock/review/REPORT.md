# Review of abcdf43 (E-264 / D-129), against e361225

Tests: `/tmp/e264-review/test_review.py` (12 tests: 9 fail on the current code and show findings, 3 pass and confirm claims).
Not run: a real initrd, systemd, a kernel (no mounts, no unshare). Everything below is from reading the code, systemd v262
`src/core/main.c`, the real `/proc` layout on this host (kernel 6.18), and the fake-/proc tests.

## What holds (checked)

- main.c:2647-2733: `initialize_runtime()` runs on every start of PID 1 including `daemon-reexec` (`skip_setup` only skips
  machine-id, hostname, etc.; the bset drop at 2717-2733 is outside `if (!skip_setup)`), in the initrd too (no `in_initrd()`
  test there). It drops the usermode-helper bset first, then PID 1's own. A failure of either is LOG_EMERG and
  `goto finish` (PID 1 gives up), same as in the real root today.
- `/proc/PID/stat` after the last `") "`: `fields[0]` = state, `fields[6]` = flags (field 9). Checked on this host:
  PID 1 flags 4194560 (no 0x200000), PID 2 flags 2129984 (0x200000 set). A comm with `") "` or a newline is parsed right
  (`${stat##*) }` strips the longest prefix; test `test_P_comm_with_newline_and_paren_space` passes).
- `16#` arithmetic on 16 hex digits is fine in bash 5.2 (64-bit); `>> 17 & 1` is sign-safe.
- `usermodehelper/bset` on this host prints `4278190079<TAB>511`: `read -r a _` splits on tab, low word first; bit 17 is in
  the low word. OK.
- Kernel flag cleared on exec (`begin_new_exec` clears `PF_KTHREAD`), so a usermode helper is scanned once it has exec'd,
  and before that it gets `bset & usermodehelper/bset`. Kernel-started userland (call_usermodehelper: modprobe,
  core_pattern pipe, request-key) is covered by the bset check; the kernel starts nothing else in an initramfs.
- File capabilities and setuid root: `P'(permitted) = (fP & bset) | ...`, so RAWIO cannot come back through execve with it
  out of bset; a forced-effective RAWIO file cap makes execve fail (as the hardening script already documents). Inheritable
  cannot be raised beyond `old_inheritable | bset` (cap_capset). User namespaces: iommu_group_store_type uses the initial
  namespace, so nothing changes.
- Later `daemon-reexec`, `switch-root` (execve) and the shutdown initramfs (`systemd-shutdown`, same PID 1): bset can
  only shrink. A real-root `CapabilityBoundingSet=` in `/etc` can add nothing back (drop-only). Sound.
- A holder that forks after the scan descends from a holder that the scan saw; a non-holder cannot create one.
- Unit ordering: no cycle found by reading. `dracut-cmdline.service` has `After=systemd-journald.socket`; the lock sits
  between that socket and dracut-cmdline/udev/plymouth/sysinit/switch-root, and the socket orders only before
  `sockets.target`. Plymouth or TPM absent: `Before=` on a missing unit is ignored; without a TPM the measure unit runs with
  `--graceful`, the lock does not care. `daemon-reexec` serialises jobs and running units (the lock's own script stays a
  child of PID 1); the private-socket connection queues until the new instance has run `initialize_runtime`, so the
  `systemctl show` loop is correct; the final CapBnd read follows it.
- Tests for the measurement catch a wrong bit, a missing umh/PID 1/scan check, kernel-thread and zombie handling (a wrong
  `fields` index would flip the kernel-thread case). Mutants of the check that move it behind the ostree parse fail too
  (cases use NO_OSTREE and expect `rawio`).

## Findings

### RL-1 (medium) zombie thread-group leader with live threads is skipped
`tgos-measure-deployment.sh` (the `[ "${fields[0]:-}" = Z ] && continue` line, ~line 65 of the new block).
`/proc/PID/stat` shows the leader's state. A thread-group leader that exited while other threads run is `Z`, and
`CapBnd` is per task. The script skips the whole group and never looks at `/proc/PID/task/*`. A pre-lock multi-threaded
daemon whose main thread called `pthread_exit` and whose other threads kept RAWIO would measure as pinned. Also, the glob
lists only thread-group leaders, so a thread that dropped its bset while its leader did not (or the reverse) is not seen.
Fix: scan `"$d"/task/[0-9]*/status` for every process (including `Z` leaders) and skip only a task whose own state is Z and
whose group has no other tasks; at least do not skip `Z` when `$d/task` has more than one entry.
Test: `test_RL1_...` — fails on current code.

### RL-2 (low-medium) an existing process whose status cannot be read counts as clean; also a vanished holder's children
`tgos-measure-deployment.sh` `bnd=$(capbnd_of "$d/status") || continue`, and the glob taken once.
The rule in the header and D-129 is "an unreadable value counts as the capability". For a process whose `stat` was read
(it existed) but whose `status` has no CapBnd line or cannot be read, the code skips it, and the test
`(500, "S", 0, None)` pins that as "pinned". Related race: the glob is taken once; if a holder H is listed, forks C, and
exits before its status is read ("gone", skipped), C is not in the list and is missed.
Fix: on failure re-check `[ -r "$d/stat" ]`; if the process is still there, measure `rawio-holder`; and run the whole scan
twice (or until two successive scans list the same PIDs).
Test: `test_RL2_...` — fails on current code (the race itself is not reproducible on a static fake /proc).

### RL-3 (low-medium) only CapBnd is read
`capbnd_of`/`rawio_in` in the scan. A process that dropped only its bounding set (`PR_CAPBSET_DROP` keeps permitted and
effective) shows `CapBnd` without RAWIO but can still write `/sys/kernel/iommu_groups/N/type`. PID 1 is fine (systemd's
`capability_bounding_set_drop(.., true)` also clears its own sets, to my recollection of capability-util.c; that file is not
in /tmp/sdsrc, so unverified), but any other pre-lock process is not covered, and the doc says "no process can change".
Fix: read `CapPrm`, `CapEff`, `CapInh`, `CapAmb` too, in the same loop; any with bit 17 gives `rawio-holder`.
Tests: `test_RL3_...[CapPrm|CapEff|CapInh|CapAmb]` — fail on current code.

### RL-4 (low) stray empty file `CAP_SYS_RAWIO` at the repository root
`/CAP_SYS_RAWIO` (0 bytes, added by abcdf43; first line of the stat). A shell redirect typo. Public repo noise, and the
name looks like a capability marker to readers. Fix: `git rm CAP_SYS_RAWIO`.
Test: `test_RL4_...` — fails.

### RL-5 (low) a failed start does not say which process held the capability
`tgos-measure-deployment.sh`, the `rawio-holder` line. The word has a fixed charset, but nothing else is logged: on a PC
where K-11 reads `unpinned:rawio-holder` (for instance a daemon started before the lock, see RL-7) nobody can tell which
process, and the unit's journal only shows the word. Fix: `echo "tgos-measure-deployment: CAP_SYS_RAWIO held by pid ${d##*/}
($(< $d/comm))" >&2` before `measure`, and for PID 1/umh as well.
Test: `test_RL5_...` — fails.

### RL-6 (low) the test helper can silently read the host's /proc
`tests/test_pin_initrd_scripts.py` `run()`: `if "\nPROC=/proc\n" in text:` replaces PROC only when the line is present. If
someone rewords that line in the measure script, every D-129 measurement test runs against the host's real `/proc`; the
pass/fail then depends on the host (a root test run on a developer PC with a holder), and the "pinned" cases may still pass.
The lock script's replacements use `assert`. Fix: for `script == "tgos-measure-deployment.sh"`, `assert` the line.
Test: `test_RL6_...` — fails (source check).

### RL-7 (low, unverified) honest holders: units that can start before the lock
Nothing orders the lock before `systemd-tmpfiles-setup-dev`, `kmod-static-nodes`, `systemd-modules-load`,
`systemd-sysctl`, `systemd-vconsole-setup`, `systemd-pcrphase-initrd`, `systemd-tpm2-setup-early`, `dev-*.device` jobs:
all are short oneshots that are gone long before ostree-prepare-root, so they will not be holders. Socket-activated daemons
(`dm-event`, `multipathd`, `iscsid`, `lvm2-lvmpolld`) start on first use, after udev trigger and so after the lock;
`multipathd.service` stock ordering is after `systemd-udev-trigger`. journald runs under its own
`CapabilityBoundingSet=` without RAWIO. I found no unit that would make an honest PC fail, but could not read the real
initrd's unit set; this is the lab step that the evidence README lists as "not shown". Without RL-5's logging a failure there
would be hard to diagnose. Fix: in the lab run, `grep CapBnd /proc/*/status` right after boot and record it.

### RL-8 (low, doc) claims beyond what was shown
1. `evidence/fixes/initrd-rawio-lock/README.md` "systemd-analyze verify (systemd 255) on the new unit: no complaint except
   the missing program": verify on one unit cannot find an ordering cycle with the initrd's other units (they were not
   loaded; here it also only complains about the missing program). The cycle-freedom is by reading only. Say so, or run
   `systemd-analyze verify --root=<unpacked initrd>`.
2. D-129 "K-11's pass shows that no process can change an IOMMU group's type for the rest of the boot": it shows that no
   process holds the capability at the check, and the capability route is the one gated by `iommu_group_store_type`; it
   does not cover RL-1/RL-3, and "later processes descend from one that was checked" omits that umh helpers are
   covered only by the separate bset check and that kthreads are skipped by assumption. Also soft-reboot keeps PID 1 and its bset but
   not the measurement; the claim is "for the rest of this boot" so fine, but say so.
3. "None is marked `pins_deployment`, so every future one has it" is a process rule, not enforced: K-11 cannot tell an
   initrd without the check from one with it, since the pinned word is unchanged. A test that every `pins_deployment` entry's
   initrd is built from a tree containing `tgos-rawio-lock` is not possible with a digest alone; at least add the rule to the
   release checklist in docs/build-and-test.md.
4. `test_k11_reads_the_lock_words_as_unpinned` passes on e361225 too (UNPINNED is generic), so it is not one of the "15 new
   tests fail on old code"; it only documents.
5. Consequence not named in D-129: the initrd's udev now runs without CAP_SYS_RAWIO, so `ata_id` (SG_IO ATA PASS-THROUGH
   identify, after HDIO_GET_IDENTITY) may produce no `ID_SERIAL`/`by-id` links for SATA disks in the initrd. Real-root udev
   already runs without it, so by-id names would only be missing in the initrd; a `root=/dev/disk/by-id/ata-...` command line
   would not resolve. Say it in the "Consequences" list ([UNTESTED]).

## Not findings (asked, answered)
- Lock failure: does not stop the start; K-11 then reads `rawio` (PID 1's CapBnd still has the bit). Sound.
- `set -f`/`set +f`: the glob is on only around the loop; every path out (`measure` execs) is either before `set +f` or sets
  `-f` first. `{ stat=$(< file); } 2>/dev/null || continue` is right (the redirection on the group hides the open error).
- `read -r umh_lo _ < file 2>/dev/null`: the redirections apply left to right, so a missing file prints one error line to
  the unit's log before `2>/dev/null` takes effect (noise only; swap the order).
- Hang risk: the wait loop is 30 s at most; the unit's oneshot timeout (90 s default) is larger. Without `sleep` in the
  initrd the loop would spin at full speed but `check()` requires it.
