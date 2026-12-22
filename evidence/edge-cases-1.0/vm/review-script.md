# Review of lab/edge-cases.py before its first run (2026-12-22)

The script had never run. Before the first lab run, three reviewers (one for the helpers and the run, one for groups 1
and 2, one for groups 3, 4 and the release criteria) read it against the lab's own tools. A verifier tried to refute each
point. The repairs are in this branch. [old-code-new-tests.txt](old-code-new-tests.txt) shows the three new tests
failing on the script as it was.

| # | Point | Verdict | Done |
|---|---|---|---|
| 1 | `until_login` takes the start before for the new one: its shutdown prints `login: ` again (1.3, 1.5, 2.1, 1.1 after a cut, 11.4) | confirmed (high) | It reads from a mark taken before the restart, and only after the next `BdsDxe: starting`; after a reset it skips to the next one. Two new tests |
| 2 | ssh's own message (exit 255) is taken for the VM's answer; a `ValueError` then ends the whole run | confirmed | `ssh()` gives `(255, "")`; a case's fault of any kind ends that case only. A new test |
| 3 | SIGTERM or SIGHUP ends the run without its `finally`: `edge-base` stays and the next run dies at the end of its preparation | confirmed | Signal handlers; the preparation inside `try`; `edge-base` deleted first |
| 4 | The preparation takes `edge-base` before the fs-verity migration (D-115): every case would start unpinned, with the walk running | confirmed | The migration is run to its end, then a pinned start, before `edge-base` |
| 5 | 2.13 serves "good", which is older than "big" (a take-back, not a newer release) | confirmed | A sixth image, "newer" |
| 6 | 7.3 and the other sleeps: `rtcwake -m freeze` passes systemd by, so `suspend.target` and `tgos-status.service` never run | confirmed (high) | `rtcwake -m no` and `systemctl start suspend.target`; a VM that does not come back ends the case |
| 7 | 7.2 undoes a measured setting but checks nothing | confirmed | `tgos status` must give 1 with PM-2 failing |
| 8 | 2.8 passes even when `nmcli` changed the wrong connection | confirmed | The connection of the card with the default route; no route and no name server are checked |
| 9 | The checkout's commit: git's error text (with a home path) would go into the records | confirmed | `TGOS_EDGE_HEAD` or git with `safe.directory`, else "checkout unknown"; the image's revision label too |
| 10 | The memory `vm-start.sh` gave is not recorded | confirmed | Recorded at each start that differs |
| 11 | `vm-stop.sh --force` does not wait for QEMU and swtpm | unsure | `cut()` waits up to 30 s for both |
| 12 | `up()`'s inner limits do not follow the caller's | unsure | They do now |
| — | Five other points | refuted | Not changed |

The unit tests: `tests/test_edge_cases_lab.py`, 48 passed (the fake VM answers the new commands).
