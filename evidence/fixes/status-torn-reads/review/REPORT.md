# Review of E-370 (2bccd0b)

No HIGH findings. The status-file fix is right, and I found no new way for a CAP_SYS_RAWIO holder to pass on real /proc data. Checked here: kernel 6.18, bash 5.2.21, not Fedora 45.

## Verified
- strace of `$(< /proc/self/status)`: sequential `read(3,…,4096)`, no lseek. A 22 KB status (3000 groups) also reads sequentially. A status file is `single_open`: the kernel generates it once, growing its buffer, and later reads copy from it. So it is one snapshot.
- Unopenable file, empty file, read after the process died (bash gives rc 0, empty string), missing sets, non-hex value: all still count as holder or unreadable. All five sets are still checked.
- Here-strings: a pipe up to 64 KiB, a temporary file above (strace). Initrd status files and mount tables are far below that. A failed redirect leaves the loop unrun, which fails closed: holder, `""` in the lock, `not-composefs`. mapfile would gain nothing.
- 98/98 tests in the file pass as root; planted_faults.py catches 3/3.
- Single `read` of cmdline, comm, bset, panic, uptime, and `while read` on cmdline: the judgement holds. The real-root hardening script uses `awk`, which reads forward only.

## MEDIUM
**1. `$(< /proc/self/mountinfo)` is not one snapshot** (tgos-measure-deployment.sh:146-150).
With 200 extra mounts (15 KB), strace shows four reads of 4049, 4067, 4076 and 3102 bytes. mountinfo is an iterating seq_file: each read() returns about a page of whole records, and the namespace lock is dropped between reads. What the fix removes is the backward lseek, which is what tears and shifts lines. Changes between chunks can still be seen. On current kernels (position kept by cursor or mount id, from memory of the kernel source, not tested) a mount that stays is not skipped or repeated, so I see no practical failure.
Fix the wording: "read from start to end without seeking back; lines stay whole (a table over 4 KB still takes several reads)". Also adjust the test docstring and any "snapshot" wording in the future record.

**2. The live tests can skip and CI would still pass** (tests/test_pin_initrd_scripts.py:437, and .github/workflows/tests.yml allowlist).
The skip reason contains `CAP_SYS_RAWIO`, which the allowlist permits. As a non-root user both tests always skip (reproduced with `setpriv --reuid=65534`): the bounding set stays full because prctl fails. So they never run for a normal user, including on the development PC outside the lab. On today's runner (root, trixie image, not bookworm) they should run, since Docker grants SETPCAP and not SYS_RAWIO.
Fix: the capbnd test needs no capability condition at all; compare with whatever CapBnd the target has. For holds_rawio, run a copy with `CAP_SYS_RAWIO` set to a bit the target is known not to have (for a non-root user, only CapBnd is non-zero, so this needs a bit outside the bounding set, e.g. 63). Or at least `pytest.fail` when `os.geteuid() == 0`, and use a skip text the allowlist does not match.

## LOW
**3. One behaviour change:** `<<<` appends a newline, so an unterminated last line is now counted. A file with five zero sets and no final newline: old `holds_rawio` returns 0 (holder), new returns 1 (not). Real status files never end at CapAmb, so this is not reachable in practice. No change needed, or note it.

**4. The structural test is narrow** (:473-480). It only sees `done … <`. It misses `exec 3<file; while read -u3` and `{ read a; read b; } < file`, and covers only the 99tgos-pin scripts. It would also flag a harmless `done < <(cmd)`. Acceptable; say so in its docstring.

**5. `test_a_mount_table_that_cannot_be_read_is_not_pinned` also passes on the old code** (mode stays empty). CLAUDE.md asks to show new tests failing on old code; record it as a guard test. No behaviour test covers the mountinfo change, only the structural one.

**6. Wording and records.** The script comment (:47) gives "1 start in about 22 in E-273's VM case" without VIRTUAL. The comment in tgos-rawio-lock.sh is fine. There is no DEVELOPMENT.md E-370 row or evidence text yet (the commit is WIP).

Scratch files are in /tmp/review-e370/. /tmp/wt-370 was not changed.
