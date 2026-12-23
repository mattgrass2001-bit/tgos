# One core dump cut at 2 GiB: the tests, and what was read about memory pressure and the DualSense touchpad (E-112)

On 2026-12-15, in a cloud container (no VM, no PC, no crashed game), on `dev` at `3c685d7` with the change of
[docs/linux-annoyances.md](../../../docs/linux-annoyances.md) (item 14). The level of everything here is **UNIT**: the file
`image/files/usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf` is read with Python, and the real `systemd-analyze` (systemd 255 here) is asked which files it reads for
`systemd/coredump.conf` in a root that holds the image's files. No program was crashed, so no core was written.

| What | Result | Raw output |
|---|---|---|
| The new tests on this tree (`tests/test_coredump_limit.py`) | 7 of 7 pass | [run-output.txt](run-output.txt) |
| The same tests on an image that has none of the new files (the old image) | 7 of 7 fail (the file is missing) | [run-output.txt](run-output.txt) |
| Mutants: a copy of `image/files` with one change each (only one of the two limits set, a limit left at 32 GiB, a limit of 512 MiB, of 2 bytes or `infinity`, a wrong section, text after the section header, the keys in `[DEFAULT]`, a no-break space or a form feed after a value, a digit of another script, a byte order mark, `Storage=none`, `Compress=no`, `MaxUse=` changed, a later file or an empty file of our name in `/etc`, a second file in `/usr/lib` that adds a key, the vendor folder as a link, the folder named `coredump.d` or `coredump.conf`, a comment without the cost, the way back, the "not shown on a PC" line or with the journal text of `Compress=no`) | 27 of 27 make a test fail | [run-output.txt](run-output.txt) |

Rerun: `evidence/fixes/memory-and-cores/run.sh` from the repository's root.

## What the tests check

- The file is read as bytes and judged by rules that follow systemd's parser, not Python's `configparser` (which accepts files that systemd refuses): ASCII only, no carriage return or continuation line, and every line is a comment, blank, `[Coredump]` once and first, or one of the two keys once, with digits and one unit letter and nothing after.
- Both `ProcessSizeMax=` and `ExternalSizeMax=` are set and equal 2 GiB, and nothing else is set. Both, because with the default `Storage=external` systemd-coredump copies at most `MIN(RLIMIT_CORE, MAX(ProcessSizeMax, ExternalSizeMax))` bytes (systemd v258, `src/coredump/coredump.c`, `save_external_coredump`): with only one of them lowered the other keeps the limit at 32 GiB.
- The limit is under systemd's 32 GiB and not under 1 GiB (the sizes of ordinary cores are an estimate, not measured).
- Storage, compression, `MaxUse=`, `KeepFree=` and `JournalSizeMax=` are not set.
- The file is where systemd reads vendor drop-ins (`usr/lib/systemd/coredump.conf.d/`), has a numbered name, and neither it nor a folder above it is a link. The real `systemd-analyze cat-config --root=ROOT systemd/coredump.conf` on the image's **whole tree** (not on a copy of one folder) lists exactly this file and shows both values, so a later file in `/etc` or `/usr/lib`, or one that hides ours, is found;
  and in a root with an empty file of the same name in `/etc/systemd/coredump.conf.d`, it lists that file and no setting (the way back that the file names).
- The file's comment names the cost, the way back, the journal sign `COREDUMP_TRUNCATED=1` and that the freeze was not shown to be gone.

## What was read (public pages, 2026-12-15)

- systemd's `coredump.conf(5)` of version 257: both limits default to 32 GiB on 64-bit systems; a core is written to disk before it is processed.
- systemd v258's `src/coredump/coredump.c` (raw file from its repository): the limits and the copy loop (`save_external_coredump`, `submit_coredump`). A core cut at the limit is marked `COREDUMP_TRUNCATED=1` in the journal entry; the text "Core file was truncated to ... bytes" is logged only with `Compress=no`.
- One Fedora forum thread (tagged Fedora 42; Brave or Kodi having a problem) with `systemd-coredump` at about 75% of a processor, and a second poster with the same freeze. No cause and no confirmed fix there.
- Bazzite's build scripts on `main` (`build_files/bazzite/07-install-packages.sh`, `12-finalize.sh`): `ds-inhibit` is installed and `ds-inhibit.service` is enabled; `dmemcg-booster` is enabled. TGOS's own records agree: the base's manifest lists `ds-inhibit`, and VM runs show a `ds-inhibit` process and
  console lines of `systemd-oomd` and `systemd-zram-setup@zram0` starting (VIRTUAL, `evidence/M7/run-20261202-r2/serial/boot-009-general.log`).
- Memory pressure: Universal Blue's forum threads 11911 and 8318, Bazzite's issue 3409, Fedora's bug 2248071 and a Fedora 44 thread. No confirmed cure in any of them (see the page).

## What is not shown

- That 2 GiB removes the freeze of the Fedora thread: its cause is not known, and nothing was crashed here. Check on a running TGOS: `systemd-analyze cat-config systemd/coredump.conf`, `coredumpctl list`, and after a crash of a big program `journalctl -t systemd-coredump -o verbose | grep COREDUMP_TRUNCATED`. **[UNTESTED]**
- What a cut core is worth: [cut-core-experiment.txt](cut-core-experiment.txt) is one small native program (a 400 MiB heap, a 7-deep call chain) whose core the kernel cut with `ulimit -c`: gdb read the call chain from the whole core, and from a core cut 0.1% short it could not (the stacks are written last). Not Proton, not run through systemd-coredump.
- Whether a Steam game's process has a core size limit above zero: where it is zero, systemd-coredump never copies anything and this change does nothing.
- Anything about memory pressure and the DualSense touchpad on a PC. Nothing was changed for them (D-052, KI-77).

## The independent review

An independent reviewer, asked to break the change, found no blocker and these faults, which are corrected: the journal text "Core file was truncated" is not written with the default `Compress=yes`; "at most 2 GiB of writing" was too low (the compressed copy is written besides, and a cut core is still read for a stack trace);
the cost was understated (a cut core loses its stacks: it ran the experiment above); a quoted number or claim went beyond its page in several places (a game in a thread about Brave and Kodi; 10 to 30 GiB and "a few hundred MiB" without a source; "audit records" for console lines; "maintainers refuse a swap file";
an upstream issue called open without reading it); and the first test file passed five files that systemd would not read as intended (text after the section header, the keys in `[DEFAULT]`, a no-break space after a value, a digit of another script, an override in `/etc`), because Python's `configparser` accepts them. The test file now judges the bytes strictly and asks `systemd-analyze` about the whole tree; `run.sh` has a mutant for each.
It also ran the file as root with a root-only `TMPDIR` and as an unprivileged user: 7 passed each time.
