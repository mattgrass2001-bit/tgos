# Independent review of E-262 (Sonnet, 2026-12-16)

A reviewer that did not write the change read it on branch `wip/initrd-crash-and-lock` (`524f4e3`, `c9e8568` on
`e921e7f`) with systemd v262's `src/core/main.c`, `crash-handler.c` and `manager.c`. It ran no tests. Its report, as given
(line numbers are systemd v262's):

**Q1. Failed exec of the real init.** Confirmed: `do_reexecute()` (main.c:2163-2369) runs `execv(SYSTEMD_BINARY_PATH)` in
the new root, then `/sbin/init`, and ends "giving up"; `main()` then calls `freeze_or_exit_or_reboot()` (main.c:~4021),
which with `CRASH_REBOOT` logs "Rebooting in 10s...", sleeps 10 s and calls `reboot(RB_AUTOBOOT)` (crash-handler.c:42-47).
- RC-1 (low): a failed `switch_root()` only logs "Failed to switch root, trying to continue" (main.c:2242) and goes on to
  the exec chain.
- RC-2 (low-medium): when `/sbin/init` is `ENOENT`, systemd runs `execve("/bin/sh")` (main.c:~2355-2362). If `/bin/sh`
  exists in the new root, that is a root shell; no crash action, no restart, nothing counted. Add a sentence to D-115 and
  ideally a lab case.
- RC-3 (low): the drop-in helps only while the initrd's PID 1 fails; a real systemd that starts and then fails still
  freezes. Say "the exec of the real init fails" rather than "cannot go on".

**Q2.** Path and spelling are right: `config_parse_standard_file_with_dropins("systemd/system.conf", "Manager\0", ...)`
(main.c:926-931) reads `system.conf.d` in /etc, /run and /usr/lib; `CrashAction` is in the `Manager` table (main.c:841);
`reboot` is a valid value (crash-handler.c:210-214). A same-named file in /etc would override it.

**Q3.**
- RC-4 (low-medium): General starts lose the freeze too; a General start whose initrd PID 1 fails loops every 10 s, and
  every PID 1 crash in the initrd restarts. Say both in D-115 and the file's comment.
- RC-5 (low): `reboot(RB_AUTOBOOT)` without `sync()` (only the freeze branch syncs). Probably harmless in the initrd; write
  it down.

**Q4.** A reexec re-reads both drop-ins (`parse_config_file()`, main.c:3082, in every new PID 1); different keys, both
apply. No new loop beyond the four listed: a failed reexec or a failed capability drop in the initrd now restarts, and
both are counted starts.
- RC-6 (low, doc): "re-parsed at a reload" is wrong; only a reexec or a new PID 1 reads `system.conf` again.

**Q5.**
- RC-7 (medium): the install test matches a substring of module-setup.sh, which a commented or unreached line also has.
  Parse the install lines, or build a tree from them and ask `systemd-analyze cat-config`.
- RC-8 (low): the kernel-parameter test scans only `image/` and `data/` and two spellings; add `src`, `lab`,
  `packaging` and `systemd.crash_reboot`.

**Q6.**
- RC-9 (medium, stale): DEVELOPMENT.md row E-273 still says the freeze needs the power button until `CrashAction=reboot`.
- RC-10 (low, stale): docs/roadmap.md lists "pairing the stopped start with boot counting (KI-151)" as left.
- No overclaim found; levels are labelled correctly.
