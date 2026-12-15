# One core dump cut at 2 GiB: the tests, and what was read about memory pressure and the DualSense touchpad (E-112)

On 2026-12-15, in a cloud container (no VM, no PC, no crashed game), on `dev` at `f699989` with the change of
[docs/linux-annoyances.md](../../../docs/linux-annoyances.md) (item 14). The level of everything here is **UNIT**: the file
`image/files/usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf` is read with Python, and the real `systemd-analyze` (systemd 255 here) is asked which files it reads for
`systemd/coredump.conf` in a root that holds the image's files. No program was crashed, so no core was written.

| What | Result | Raw output |
|---|---|---|
| The new tests on this tree (`tests/test_coredump_limit.py`) | 7 of 7 pass | [run-output.txt](run-output.txt) |
| The same tests on an image that has none of the new files (the old image) | 7 of 7 fail | [run-output.txt](run-output.txt) |
| Mutants: a copy of `image/files` with one change each (only one of the two limits set, a limit left at 32 GiB, a limit of 512 MiB, of 2 bytes or `infinity`, a wrong section, `Storage=none`, `Compress=no`, `MaxUse=` changed, the folder named `coredump.d` or `coredump.conf`, a comment without the cost, the way back or the "not shown on a PC" line) | 16 of 16 make a test fail | [run-output.txt](run-output.txt) |

Rerun: `evidence/fixes/memory-and-cores/run.sh` from the repository's root.

## What the tests check

- Both `ProcessSizeMax=` and `ExternalSizeMax=` are set and equal 2 GiB, and nothing else is set. Both, because systemd-coredump copies at most `MIN(RLIMIT_CORE, MAX(ProcessSizeMax, ExternalSizeMax))` bytes (systemd v258, `src/coredump/coredump.c`, `save_external_coredump`): with only one of them lowered the other keeps the limit at 32 GiB.
- The limit is under systemd's 32 GiB and not under 1 GiB (ordinary programs keep whole cores).
- Storage, compression, `MaxUse=`, `KeepFree=` and `JournalSizeMax=` are not set.
- The file is where systemd reads vendor drop-ins (`usr/lib/systemd/coredump.conf.d/`), has a numbered name, and is not a link. The real `systemd-analyze cat-config --root=ROOT systemd/coredump.conf` lists it and shows both values; a file of the same name in `/etc/systemd/coredump.conf.d`, empty, hides it (the way back that the file names).
- The file's comment names the cost and the way back, and says that the freeze was not shown to be gone.

## What was read (public pages, 2026-12-15)

- systemd's `coredump.conf(5)` of version 257: both limits default to 32 GiB on 64-bit systems; a core is written to disk before it is processed; `MaxUse=` is 10% of the disk, at most 4 GiB.
- systemd v258's `src/coredump/coredump.c` (raw file from its repository): the limits and the copy loop. A bigger core is cut and the journal says "Core file was truncated".
- One Fedora forum thread (tagged Fedora 42; Brave or Kodi having a problem) with `systemd-coredump` at about 75% of a processor, and a second poster with the same freeze. No cause and no confirmed fix there.
- Bazzite's build scripts on `main` (`build_files/bazzite/07-install-packages.sh`, `12-finalize.sh`): `ds-inhibit` is installed and `ds-inhibit.service` is enabled; `dmemcg-booster` is enabled. TGOS's own records agree: the base's manifest lists `ds-inhibit`, and VM runs show a `ds-inhibit` process and
  start records of `systemd-oomd` and `systemd-zram-setup@zram0` (VIRTUAL).
- Memory pressure: Universal Blue's forum threads 11911 and 8318, Bazzite's issue 3409, Fedora's bug 2248071 and a Fedora 44 thread. No confirmed cure in any of them (see the page).

## What is not shown

- That 2 GiB removes the freeze of the Fedora thread: its cause is not known, and nothing was crashed here. Check on a running TGOS: `systemd-analyze cat-config systemd/coredump.conf`, `coredumpctl list`, and after a crash of a big program `journalctl -t systemd-coredump` ("Core file was truncated to 2147483648 bytes"). **[UNTESTED]**
- Whether a Steam game's process has a core size limit above zero: where it is zero, systemd-coredump never copies anything and this change does nothing.
- Anything about memory pressure and the DualSense touchpad on a PC. Nothing was changed for them (D-052, KI-77).
