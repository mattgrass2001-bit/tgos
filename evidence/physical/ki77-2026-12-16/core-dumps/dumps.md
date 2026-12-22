# What systemd-coredump did with each crash (collect-dumps.py, run on 2026-12-16 at 13:42 UTC, before the test cores were deleted)
# times UTC; on_disk_mib and unpacked_gib read from the core files; the core of full run-01 had already been removed by systemd-coredump's
# own 4 GiB limit (see README). The table was made by an earlier copy of collect-dumps.py whose pattern kept a ';' after the core
# limit; the ';' was taken out by hand.

| variant | run | started | pid | limit | truncated | dump_s | cpu | wall | mem_peak | on_disk_mib | unpacked_gib | hitch_events | max_ms | fps_1pct_low |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| none | run-01 | 13:31:28 | - | - | - | - | - | - | - | - | - | 0 | 4.51 | 229.2 |
| full | run-01 | 13:32:07 | 2142729 | unlimited | False | 4.23 | 4.076s | 4.242s | 950M | - | - | 0 | 4.91 | 229.9 |
| cut | run-01 | 13:32:45 | 2143045 | 2147483648 | True | 2.89 | 2.790s | 2.905s | 1.9G | 402.8 | 2.0 | 0 | 4.55 | 229.8 |
| cut | run-02 | 13:33:23 | 2143427 | 2147483648 | True | 2.52 | 2.395s | 2.562s | 2.4G | 402.9 | 2.0 | 0 | 4.54 | 229.5 |
| full | run-02 | 13:34:02 | 2143708 | unlimited | False | 4.2 | 3.957s | 4.221s | 2.7G | 617.7 | 3.068 | 0 | 4.49 | 230.4 |
| none | run-02 | 13:34:40 | - | - | - | - | - | - | - | - | - | 0 | 4.51 | 230.3 |
| none | run-03 | 13:35:19 | - | - | - | - | - | - | - | - | - | 0 | 4.51 | 229.8 |
| full | run-03 | 13:35:57 | 2144577 | unlimited | False | 4.17 | 3.973s | 4.162s | 3.4G | 617.7 | 3.068 | 0 | 4.47 | 230.2 |
| cut | run-03 | 13:36:35 | 2144849 | 2147483648 | True | 2.49 | 2.341s | 2.484s | 2.4G | 402.9 | 2.0 | 0 | 4.58 | 231.3 |
| cut | run-04 | 13:37:14 | 2145257 | 2147483648 | True | 2.48 | 2.389s | 2.482s | 2.4G | 402.9 | 2.0 | 0 | 4.45 | 230.4 |
| full | run-04 | 13:37:52 | 2145914 | unlimited | False | 3.77 | 3.641s | 3.770s | 3.6G | 617.8 | 3.068 | 0 | 4.54 | 230.8 |
| none | run-04 | 13:38:30 | - | - | - | - | - | - | - | - | - | 0 | 4.61 | 229.5 |
| none | run-05 | 13:39:09 | - | - | - | - | - | - | - | - | - | 0 | 5.0 | 228.8 |
| full | run-05 | 13:39:47 | 2161867 | unlimited | False | 5.16 | 4.919s | 5.255s | 3.6G | 617.7 | 3.068 | 0 | 6.5 | 231.9 |
| cut | run-05 | 13:40:25 | 2164146 | 2147483648 | True | 2.45 | 2.316s | 2.452s | 2.4G | 402.9 | 2.0 | 0 | 5.13 | 229.6 |

## Stack traces in the journal entries (journalctl -o cat COREDUMP_PID=PID, lines '#N ...')

| crashes | frames | first frame |
|---|---|---|
| full: 2142729, 2143708, 2144577, 2145914, 2161867 | 17 each | `__pthread_kill_implementation (libc.so.6 ...)` |
| cut: 2143045, 2143427, 2144849, 2145257, 2164146 | 1 each | `n/a (n/a + 0x0)`: no usable stack |

## A trial crash before the runs (not part of the groups)

At 13:31:02 UTC, 26 s before the first run, `crash-hog.py 0.25 unlimited` (pid 2141631) was run once by hand to see that a core
lands and how it compresses: 0.32 GiB unpacked, 63.6 MiB on disk (5.1:1), systemd-coredump 0.50 s wall, 0.44 s CPU, 390.6 MiB memory
peak. Its core was also pushed out later by the 4 GiB limit.
