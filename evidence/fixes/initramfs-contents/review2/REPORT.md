# Second review of E-268 (copy at /tmp/review2-e268)

Run here (Python 3.13.18): tests 159 passed; planted_faults.py 51/51 caught (on a copy); published dev build: 0 problems.
Scripts: probe.py, tail.py, mut.py, real.py. "Probe" = good tree of the tests plus the named entries, through pin_problems.
systemd behaviour is from reading v262 sources, not from running it.

## Status of the first review's 9 findings
1, 2, 4, 5, 8: fixed. 3: fixed for symlinked files, not for symlinked directories (N1). 6: fixed except data after the
compressed part (N5). 7: fixed. 9: tests added and the heredoc is run; small gaps below.

## Findings

### N1 MEDIUM: symlinked directories in the unit and conf paths are not followed (false pass)
src/tgos/policy/initramfs.py, the drop-in scan (`n.startswith(x)`), the higher-directory unit check, and `names` in
manager_settings: all match literal entry names. systemd follows directory links (dropin.c unit_file_find_dirs uses chase()).
All PASS (probe.py, run):
- etc/systemd/system/emergency.service.d -> /usr/share/x, with x/zz.conf `ExecStartPre=`
- usr/lib/systemd/system/service.d -> /usr/share/x, with a false Condition
- etc/systemd/system.conf.d -> /usr/share/c, with c/zz.conf CrashAction=freeze
- usr/local/lib/systemd/system -> /usr/share/u, with u/emergency.service
Fix: report any link whose path is one of _UNIT_DIRS or _CONF_DIRS or a parent of one, or a `*.d` or `*.wants` directory in
a unit directory. The published build has none (its directory links: bin, lib, lib64, sbin, usr/sbin, var/run), so no false stop.

### N2 LOW: a continuation at end of file is dropped (false pass)
_manager_settings: `carried` is discarded after the loop. conf-parser.c:432-450 parses it.
`[Manager]\nCrashShell=yes \\\n` or `CrashAction=freeze\` as the last line of zz.conf: PASS (run).
Fix: iterate `text.splitlines() + [""]`.

### N3 LOW: a UTF-8 BOM hides the section header (false pass)
Same function. systemd strips one BOM (conf-parser.c:362-370). `\xef\xbb\xbf[Manager]\nCrashShell=yes\n`: PASS (run).
Fix: `text.removeprefix("\ufeff")`.

### N4 LOW, unsure (source reading only): a /dev/null mask of a system.conf file probably voids ALL of the configuration
manager_settings `if real == "dev/null": continue`. In v262, conf_files_list_dropins is called without a mask filter, and
config_parse_many_files opens every listed drop-in with CHASE_MUST_BE_REGULAR before it parses any file. /dev/null is a
character device (-EBADFD, not -ENOENT), so the function returns an error, main.c ignores it, and CrashAction stays `freeze`.
The same for system.conf -> /dev/null. The check passes these, and the test `01-steam.conf -> /dev/null` asserts a pass.
I did not run it (host systemd is 255). If it matters: confirm in a VM, or simply report such a link as a problem (the
published build has none).

### N5 LOW: data after an xz part is not checked (rest of first finding 6)
read(): returns after the compressed part. `xz(main) + plain cpio replacing tgos-rawio-lock` PASSES (also with zero padding,
and with a second xz stream after zeros): LZMAFile silently ignores trailing data (tail.py, run). gzip and the zstd program
refuse these. compression.zstd (3.14) not tried. dracut here writes zstd, so theoretical.
Fix: use a decompressor object and require `unused_data`/the rest of the file to be zeros, or refuse xz.

### N6 LOW: empty files mask, but pass
- An empty usr/lib/systemd/system/emergency.service or systemd-pcrphase-initrd.service is a masked unit; the base-unit check
  only asks kind == "file". PASS (run). Fix: also require non-empty data.
- An empty regular file etc/systemd/system/sysinit.target.wants/tgos-panic-restart.service hides the lower link and is itself
  no dependency (load-dropin.c process_deps: null_or_empty / "not a symlink"). _start_link_problem resolves it to itself and
  passes (run; here the winning entry was the only one). Fix: require the winning entry to be a link.

## Test gaps (mut.py: these changes are NOT noticed)
Alias links looked for only in usr/lib; the first-main-file rule (two main files); the hop limit (no link-loop test);
`"/" not in` for nested conf files; the `kind != "dir"` exemption; counting of backslashes (the `\\` case gives [] either way
until N2 is fixed).

## Checked and sound
- Masks, replacements, name/prefix/type drop-ins and alias drop-ins (including alias chains and aliases in /etc) for ours and
  BASE_UNITS; the twelve unit directories and their order as used here (generator.late below usr/lib).
- CrashAction/CrashReboot/CrashShell value spellings, case and empty values against main.c, parse-util.c, the enum macro;
  comments inside continuations; main file then drop-ins by name, highest directory per name.
- resolve(): absolute, relative, `..` after a followed link, loop limit (16; stricter than the kernel, only a false stop).
- Reader: parts read to the end, non-zero data after the trailer in the same stream refused, gzip/lzma/zstd errors become
  ValueError, zstd program path reads to EOF before closing.
- No false stop on the published build: the only drop-ins in it are the module's four and udev-trigger's; its three aliases
  (ctrl-alt-del, default.target, udevd-control.socket) touch nothing checked.

## Not covered (outside the stated scope, for information)
A masked initrd.target or sysinit.target passes. systemd.* options on the kernel command line override system.conf.
