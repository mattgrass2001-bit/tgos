# Independent review of the SATA health reading in the initramfs (Sonnet, 2026-12-16)

A reviewer that did not write the change read commit `475b7be` with systemd v262's and Linux v7.3.6's source, and ran the
three test files in a copy (200 passed). Nothing ran in a VM or on hardware. Its report, shortened:

- **Ordering (nothing found).** `unit_add_exec_dependencies()` (systemd v262 `src/core/unit.c`) adds After=tmpfiles-setup
  only for a connected `PrivateTmp=`, After=udev only for a root image, mount dependencies for `RuntimeDirectory=` (active
  in the initrd); `ProtectSystem=`, `PrivateNetwork=`, `DevicePolicy=` add no ordering. No cycle: the reading, then the
  lock, then udev and sysinit. `RuntimeDirectoryPreserve=yes` keeps the directory (`unit_destroy_runtime_data()` removes it
  only for `EXEC_PRESERVE_NO`), and switch-root moves `/run`. `async_synchronize_full()` is at v7.3.6 `init/main.c:1567`,
  in `kernel_init()` before `run_init_process(ramdisk_execute_command)` (line 1591).
- **RS-1 (low):** `json.loads` raises `RecursionError` (not a `ValueError`) on a deeply nested file under 1 MiB; `check`
  would crash after writing "not read yet". Catch it in both places, with a test.
- **RS-2 (low):** `\d` takes non-ASCII digits (`int("٠")` is 0); use `[0-9]`. Cross-check smartctl's own
  `smartctl.exit_status` in the report with the record.
- **RS-3 (low/medium):** `EPOCHREALTIME` is the wall clock; a clock step during the loop skips disks or waits too long.
  Use `/proc/uptime`.
- **RS-4 (low):** `smartctl` in `check()` makes the whole module depend on it.
- **RS-5 (low):** no `SystemCallFilter=~@raw-io`, so a compromised `smartctl` could use port I/O before the lock (D-056
  accepted the same).
- **RS-6:** the script is correct under `set -u`/`set -f`; names are checked, no injection; bash reaps a finished child, so
  `kill -0` ends the wait (1.02 s against a 1 s limit); a killed `smartctl` gives a status the Python side reads as unknown.
- **Python side:** FIFOs, links, directories and large files are handled; with the capability nothing changed.
- **Security:** the reading ends before the lock; a `smartctl` stuck in state D is still "running" for the measurement's
  scan (only Z and X are skipped), so the start is measured unpinned. The initramfs is pinned by K-10.
- **`init_link_problems()` (nothing found):** relative chains, `..` through a linked directory, loops, dangling and
  absolute links all handled; a `..` at the root is refused where the kernel would clamp it (stricter, not unsafe).
- **RS-7 (low):** the timing tests have little margin on a slow runner; the damaged-record test accepted two verdicts.
- **RS-8 (low):** KI-34 should say UNIT; no planted fault for `O_NONBLOCK` or the `RecursionError` path.
