# Review of 63fcc20 (E-268): the initramfs is read back after dracut

Baseline: tests/test_initramfs_contents.py, 93 passed (Python 3.13 and 3.14). planted_faults.py: 24/24 caught.
Scripts used: probe.py (false passes and stops), zp.py (zstd), gc.py (GNU cpio), mut.py (mutants), all in this folder.
"probe" below means: the good tree of the tests plus the named entry, run through pin_problems.

## Findings

### 1. HIGH: the module's drop-ins on units it does not own can be undone, and the check passes
src/tgos/policy/initramfs.py:277-286. `ours` holds only the tgos-* units (the WANTS units and FILES' tgos-* units). The module also
changes emergency, rescue, dracut-emergency (PCR 11 cap) and systemd-pcrphase-initrd (runs the barrier). Nothing checks overrides of those.
All of these PASS in probe.py:
- /etc/systemd/system/emergency.service.d/tgos-pcr-cap.conf -> /dev/null (same name in a higher directory wins: dropin.c
  unit_file_find_dropin_paths -> conf_files_list_strv, v262)
- an empty /run/systemd/system/rescue.service.d/tgos-pcr-cap.conf
- emergency.service.d/zz.conf with `ExecStartPre=` (empty, resets the list)
- dracut-.service.d/zz.conf with the same (prefix drop-in for dracut-emergency)
- /etc/.../systemd-pcrphase-initrd.service.d/tgos-protected.conf empty; a later zz.conf with a false Condition; systemd- prefix drop-in
- systemd-pcrphase-initrd.service masked in /etc (no barrier)
Fix: for each drop-in in FILES, fail on the same basename in any other directory that applies to the unit, and on a mask or
replacement of systemd-pcrphase-initrd.service. For other drop-ins of those four units (name, prefix and type directories), fail on
any that sets ExecStartPre=, Condition*=/Assert*=, Environment= and the like, or allow only a list read from the published build's
initramfs. I did not see which drop-ins the real initramfs has for these units, so do not forbid all of them without looking.

### 2. MEDIUM: type drop-ins (service.d/) are not looked at
initramfs.py:283. systemd applies `service.d/*.conf` to every service, the tgos ones included (dropin.c: unit_type_to_string directory
added last). probe: usr/lib/systemd/system/service.d/zz.conf with a false ConditionPathExists PASSES. A lower priority than the unit's own
drop-ins only matters for same names; settings still apply.
Careful: Fedora ships service.d/10-timeout-abort.conf in the real root; I do not know whether it reaches the initramfs. Fix: judge the
content (Condition/Assert/Exec*/RootDirectory...), or allow the known names.

### 3. MEDIUM: a symlinked system.conf or system.conf.d file is skipped, but systemd follows it
initramfs.py:259 (`if e.kind != "file" ...: continue`). systemd reads drop-ins and the main file with chase_and_fopenat_unlocked(...,
CHASE_MUST_BE_REGULAR), conf-parser.c config_parse_many_files. probe: system.conf.d/zz.conf -> /usr/share/x.conf with CrashShell=yes
PASSES; the same for a symlinked /etc/systemd/system.conf with CrashAction=freeze once ours is masked.
Fix: resolve the link inside `entries` (keep the targets' bytes), or report any link in these places that is not to /dev/null.

### 4. LOW: CrashReboot= is not known
initramfs.py:171. main.c (v262) maps `CrashReboot=` to the same variable as CrashAction=. probe: a later `CrashReboot=no` (gives freeze)
PASSES. Fix: treat CrashReboot as CrashAction (yes/empty = reboot, no = freeze).

### 5. LOW: the main system.conf is looked for in /etc and /usr/lib only
initramfs.py:249. CONF_PATHS is etc, run, usr/local/lib, usr/lib (constants.h). probe: usr/local/lib/systemd/system.conf PASSES.
Fix: use all four.

### 6. LOW: other gaps in what "pass" means
- systemd-pcrphase-initrd.service, ostree-prepare-root.service, bash and sh are not required (PROGRAMS; FILES). The good tree of the
  tests has none of them and passes. The drop-in on a missing unit does nothing, so no deployment barrier. They come from dracut
  `depends`, so this is unlikely; adding the two units is cheap. mkdir (tgos-initrd-smart.sh) is also not listed.
- A start link masked in /etc (-> /dev/null) with a good one in usr/lib PASSES (initramfs.py:288-292, `good` takes any directory).
- /etc/systemd/system.control and system.attached are not in _UNIT_DIRS. Theoretical in an initramfs.
- Anything after the compressed part is not read, while the kernel would unpack it (initramfs.py:209-214). dracut writes none.

### 7. LOW: false stops (none expected today)
- CrashShell=false/0/off, or another spelling systemd accepts, is refused (probe). An invalid value in a later file, which systemd ignores, too.
- A program that is a symlink (for example usr/bin/sleep -> coreutils) is "missing" (initramfs.py:295, probe). If the base ever ships
  multicall coreutils this stops the build; resolve links.
- zstd subprocess path (Python < 3.14 only; the fc45 image should use compression.zstd): done() closes the pipe without reading the
  rest, so with much data after the trailer zstd dies of SIGPIPE and a good file is refused ("zstd exited with -13"; seen with 1 MiB of
  zeros). With cpio's normal padding (< 512 bytes) 600 runs around 128 KiB block borders all passed. Fix: read the stream to EOF before
  closing.

### 8. LOW: build.sh message and error types
- If the reader raises (unknown compressor, damaged archive, missing module file) the build stops (good), but says "lacks part of
  tgos-pin". Say "could not be read or lacks ...".
- Under `set -e`, a grep with no match inside the `then` block ends the script before `exit 1`; the status is still non-zero. Same as the
  block above it.
- A truncated compressed part raises EOFError (gzip, compression.zstd), not ValueError. The tests only damage uncompressed input.

### 9. LOW: test gaps (mut.py: these changes are NOT noticed)
- removing the `.conf` suffix filter in manager_settings
- dropping ABSENT from wanted() (harmless, presence is what counts)
- _skip returning on a short read instead of raising
- ignoring zstd's exit status
- dropping the 070702 magic
- searching start links only in some of the unit directories (/etc and usr/lib are covered by the good tree and one test; run/usr-local is not)
- accepting a directory as a program
- dropping the entries of hard links whose data never came
Also: test_the_image_build_... is a text match. Nothing runs the heredoc; a typo in it (say `initramfs.manager_setting`) would only show
in the image build. A test that extracts the heredoc and runs it on a test image (with the two paths replaced) would cover it.
No tests exist for type drop-ins, symlinked conf files, or the drop-ins of finding 1.

## Checked and found sound
- cpio reading: a real GNU cpio 2.15 archive (`--reproducible -H newc`, ~293 MB, 4957 entries, three hard-linked pcr-cap drop-ins, an
  empty hard-linked pair), zstd compressed behind an early part, read and passed. Name/data padding, trailer padding, zero gaps between
  parts, later-entry-wins are right.
- Speed and memory: 0.33 s for that file, check 0.02 s; peak RSS of the whole test process (which also made the data) 246 MB.
- zstd file position with the subprocess path (lseek after buffered reads) works; compression.zstd path passes the tests on 3.14.
- system.conf order matches v262: first main file, then drop-ins by name, one per name from the highest directory.
- Prefix drop-in names for tgos-* units match dropin.c's expansion. Masks and replacements of the tgos units in etc/run/usr-local are caught.
- FILES, WANTS and the chmod list match module-setup.sh (drivedb.h is optional on purpose).
- build.sh: `bash -n` ok; the heredoc form, the awk on `sha256sum` output (path has no spaces), `-I -B`, the sys.path insert and the
  exit status are right; an exception gives a non-zero status and stops the build.

## Unsure / not done
- I did not download a real TGOS or Bazzite initramfs, and did not run dracut or systemd 262. systemd behaviour is from reading the v262
  source (dropin.c, load-dropin.c, conf-parser.c, main.c, path-lookup.c), not from running it.
- Which type or unit drop-ins the real initramfs already holds (matters for the fixes to 1 and 2).
