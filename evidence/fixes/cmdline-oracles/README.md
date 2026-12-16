# E-244: K-6's systemd reading of the command line, checked against a real systemd

Level: UNIT, in a cloud container, 2026-12-16, against the container's own systemd 255 (Ubuntu 255.4-1ubuntu8.18). Not the
systemd 262 of TGOS: see "Why systemd 255 counts" and the lab case below.

## The gap

K-6 judges every word that systemd reads from `/proc/cmdline`, not only the kernel's words (audit CMD-1, E-091). For that,
`src/tgos/policy/cmdline.py` `systemd_split()` is a port of systemd's `proc_cmdline_strv()`, which splits with
`extract_first_word()`. The port was written from memory and then read against systemd 262's source by a review (E-095). No run
of a real systemd had confirmed it ([record](../../audit-2026-12-15/fixes/cmdline.md), "What would confirm it"). If the port
splits a line differently from systemd, a word that systemd applies could escape K-6.

## The check

[tools/systemd_oracle.py](tools/systemd_oracle.py) makes random lines from the characters whose handling differs between the
readers: quotes of both kinds, backslashes, spaces, tabs, carriage returns, newlines, `0xA0`, `--`, and UTF-8. For each line it
judges candidate words twice:

- once with `systemd_split(line + "\n")` and the rule of `ConditionKernelCommandLine=`;
- once with the real systemd, which takes the line from `$SYSTEMD_PROC_CMDLINE` (`proc_cmdline_strv_internal()`; the same
  `strv_split_full()` call as for `/proc/cmdline`) and evaluates the condition with `systemd-analyze condition`.

The candidates are the port's own words and the words of the kernel's, dracut's and a shell's readings, plus three variants of
each word. Those readings differ exactly where the quoting rules differ, so they also test that systemd makes no word the port
lacks. A candidate that systemd's unit parser would read differently is left out: empty, with `%`, starting with `!`, `|` or
white space. `systemd-analyze condition` only evaluates; it changes nothing on the machine.

## Result

- 5,000 lines, seed 20261216: 32,172 conditions, **0 mismatches** ([output](systemd-255-5000-lines.txt)).
- The oracle sees faults. With four faults planted in `systemd_split()`, it found 15 to 145 mismatches each in the 150 lines
  that the unit test uses ([planted-faults.txt](planted-faults.txt)). The faults were: backslash as an escape (a systemd
  without `EXTRACT_RETAIN_ESCAPE`), carriage return not white space, quotes only at the start of a word, and a newline dropped
  inside an open quote (review RC-4).
- `tests/test_systemd_oracle.py` runs the tool on 150 lines wherever `systemd-analyze` exists: the lab and the development
  PC, with their own systemd. It is skipped in CI's container, which has no systemd.

## Why systemd 255 counts

[systemd-255-vs-262.txt](systemd-255-vs-262.txt) compares the upstream sources of v255 and v262.1:

- `extract_first_word()` differs in one line, in the backslash branch. That branch never runs with `EXTRACT_RETAIN_ESCAPE`.
- `strv_split_full()` is the same in both.
- `proc_cmdline_strv()` passes `EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE` in both.

`ConditionKernelCommandLine=` is the condition of TGOS's own enforcement units (`tgos.mode=protected`), so the check is also a
check of how those units read the line. Fedora's patches and Ubuntu's were not read.

## Not covered

- dracut's reading (`dracut-getarg`, `getcmdline()` in `dracut-lib.sh`) and kmod's (`modprobe`'s options from the command
  line). This container has neither program in the versions TGOS ships. Building dracut 111's `dracut-util` from its downloaded
  source was refused by this session's safety rules. The lab can run both from the image (below).
- Which systemd component applies which word. As before, each word counts in every reading (fail closed).

## Lab case (VIRTUAL, no VM needed)

The image's own systemd 262 and Python: `podman run --rm -v <repo>:/repo:ro,z localhost/tgos:dev python3 -I
/repo/evidence/fixes/cmdline-oracles/tools/systemd_oracle.py /repo 5000`. Expect "0 mismatches". The image's dracut and kmod
would need a tool of the same kind, run the same way; it is not written yet.
