# E-370: the initrd's RAWIO checks read whole /proc files (KI-153)

**Level: UNIT.** Seen in a cloud container (kernel 6.18.44, bash 5.2.21) on `dev` at `a059e28`. The fault itself was seen
in the release thread's lab VM (VIRTUAL, E-273's case on `cb3eb86`). In a lab VM on `c0e5c10` (VIRTUAL, [vm/](vm/README.md)) 20 protected starts in a row measured `composefs-verity:` and
none `rawio-holder`; that alone does not prove the torn read gone. Not run on a PC.

## What was seen

In E-273's lab case, a protected start ("S2" of step 1) measured `tgos-deployment:unpinned:rawio-holder`. The journal at
3.17 s said `tgos-measure-deployment: CAP_SYS_RAWIO held by pid 1, thread 1 (systemd)`. A probe at 6.0 s found PID 1
without the capability (CapBnd, CapPrm and CapEff `000001fffffdffff`). Every other protected start in that case, and the 12
of the E-264 cases so far, measured `composefs-verity:`. That is 1 start in about 22.

## Cause

`tgos-measure-deployment` first checks `/proc/1/status`, and that check passed. Its scan of every thread then read
`/proc/1/task/1/status`, the same task, and called it a holder.

Both reads used `while read -r key value; do ...; done < "$1"`. strace shows what bash does with a `/proc` file:

```
read(0, "Name:\tbash\nUmask:\t0022\nState:\tR "..., 4096) = 1429
lseek(0, -1418, SEEK_CUR)               = 11
read(0, "Umask:\t0022\nState:\tR (running)\nT"..., 4096) = 1418
lseek(0, -1406, SEEK_CUR)               = 23
```

bash reads 4 KB, takes one line and seeks back to the end of that line. A status file is a `seq_file`, and each seek
makes the kernel write it anew. A line before the capability sets can change length in between, for example
`State: R (running)` against `State: S (sleeping)`, or a `Vm*` size while PID 1 starts units. The later lines then
start in the wrong place. Fewer than five `Cap*` lines are seen, and the reader counts that as holding the capability.
That is fail-closed, so it gives a false `unpinned`, not a false `pinned`.

`tgos-rawio-lock` read PID 1's `CapBnd` the same way, so a torn read could fail that unit after a lock that worked.
`/proc/self/mountinfo` was read the same way too.

## Change

- `tgos-measure-deployment.sh`, `holds_rawio()`: `status=$(< "$1")`, then the same loop over `<<< "$status"`. bash reads
  the file from start to end without seeking back (strace: one `read` of 4096 bytes, then one that returns 0). The
  kernel makes a status file once per open, so that is one state. An unreadable file still counts as holding.
- `tgos-rawio-lock.sh`, `capbnd()`: the same.
- The `/sysroot` mount lookup reads `/proc/self/mountinfo` first in the same way. A table over 4 KB still takes several
  reads, each of whole lines, so a mount made or removed between two of them may be seen or not (review M1).
- The cost stays about the same. In the runs below, the old reader made 33,567 reads in 15 s and the new one 29,812
  (0.45 and 0.50 ms each). The scan reads one status file for each thread that is not the kernel's, twice.

## Results

- [status-tear.txt](status-tear.txt), made with [tools/status_tear.sh](tools/status_tear.sh) (root: it drops the capability
  from a target process with `prctl`). A process without `CAP_SYS_RAWIO` whose state flips between R and S all the time:
  - the old `holds_rawio` called it a holder in 4,542 of 33,567 reads;
  - the new one in 0 of 29,812.
- [mountinfo-tear.txt](mountinfo-tear.txt), made with [tools/mountinfo_tear.sh](tools/mountinfo_tear.sh) (root, in a mount
  namespace of its own). A tmpfs listed before a fixed mount is remounted with options of another length:
  - 8 of 4,887 line-by-line reads were torn;
  - 0 of 4,887 reads made in one go.
  - No torn read was seen while mounts were only added and removed after the fixed one (5,210 reads each way).
- New tests in [tests/test_pin_initrd_scripts.py](../../../tests/test_pin_initrd_scripts.py) (search "E-370"):
  - Two live tests run the scripts' own `holds_rawio` and `capbnd` up to 3000 times each against such a process. They
    need no privilege: `holds_rawio` runs with the capability's bit number set to 63, which no set has.
  - A structural test: no script of `99tgos-pin` reads a file with `while read` except `/proc/cmdline`.
  - A guard: a mount table that cannot be read gives `unpinned:not-composefs`. It passes on the old code too.
  - On the old scripts, 3 of the new tests fail ([old-code-new-tests.txt](old-code-new-tests.txt)). The live ones saw 619 of
    3000 and 67 of 3000 wrong answers.
- The whole unit suite: 7287 passed, 68 skipped ([suite.txt](suite.txt)).
- Planted faults: 3 of 3 caught ([planted-faults.txt](planted-faults.txt), [tools/planted_faults.py](tools/planted_faults.py)).

## Review

An independent review (Sonnet) found no HIGH problem ([review/REPORT.md](review/REPORT.md)). It confirmed with strace that a
22 KB status file is also read without seeking back, and that a here-string uses a pipe up to 64 KiB. The fixes:

- M1: the mount table comment no longer says "one snapshot". Done.
- M2: the live tests skipped for a user other than root. They now need no privilege. Done.
- L3: a status file without a final newline now has its last line read. A real status file does not end with a
  capability line. Recorded only.
- L4: the structural test sees `done ... < file` only. Its docstring says so.
- L5: the mount table guard test passes on the old code. Its docstring says so.
- L6: the script comment now marks the lab case as VIRTUAL. Done.

## Not shown

- That the torn read is gone in a real start. In a lab VM ([vm/](vm/README.md), VIRTUAL, `c0e5c10`) 20 protected starts in
  a row were pinned and none measured `rawio-holder`, and the lock held in all 20. At the old rate (about 1 start in 22)
  the old code would also give 20 good starts about 39 % of the time, so the proof of the fix stays the unit evidence
  above; the lab run shows that the change does not break a protected start. Not on a PC.
- That the torn read is the only cause of E-273's word. The journal of `tgos-rawio-lock` for that start was not kept. Its
  name for the holder (PID 1, after the check of PID 1 passed) matches this cause, and no other cause was found.
- Fedora 45's bash in the initrd. The behaviour was read with bash 5.2.21; the fixed scripts ran under Fedora 45's bash in
  the lab VM, but how its `read` seeks was not looked at.
