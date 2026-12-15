# Fix of CMD-1 and CMD-2: K-6 reads the measured line as user space reads it (2026-12-15)

**Level: UNIT.** Seen in a cloud container (Python 3.13.18) on the branch `local/fix-cmdline`, based on `e091fe0` (`dev`
`37794b8` plus the [audit record](../README.md)). No VM, no lab, no TPM. The rules of systemd, dracut and kmod used here are
ports written from memory of their sources (systemd 262, dracut 111, kmod 34, the versions of the 0.1.8 image). They are
**THEORETICAL**: no boot has shown that these programs read the line this way.

## What was wrong

K-6 read the measured command line only as the kernel splits it: `lib/cmdline.c` `next_arg()`, where only `"` quotes, a
backslash is an ordinary character, and a bare `--` ends the kernel's parameters. Several words that K-6 counts on every line
([D-009](../../../docs/decisions.md#d-009)) are not applied by the kernel. Programs in user space apply them, and they read
`/proc/cmdline` themselves, with other rules and to its end.

- **CMD-1 (critical).** systemd takes `'` as a quote too. GRUB escapes a `'` or `"` in a `linux` argument with a backslash.
  So the arguments `p='"'`, `systemd.debug_shell=1` and `'"'` are measured as `p=\'\"\' systemd.debug_shell=1 \'\"\'`: one
  parameter `p` for the kernel, but a word `systemd.debug_shell=1` of its own for systemd (a root shell on tty9). K-6 passed and
  the verdict was `met`. The same held for `systemd.debug_shell`, `rd.systemd.debug_shell=1` and `systemd.break=pre-switch-root`.
- **CMD-2 (critical).** kmod reads `module.param=value` options from the whole line, without a stop at `--`. After `--` K-6
  judged only the dracut and systemd words. `-- vfio.enable_unsafe_noiommu_mode=1` (also `vfio_pci.disable_denylist=1`,
  `kvm.nx_huge_pages=off`, `kvm_intel.vmentry_l1d_flush=never`) passed K-6 and gave `met`.

Both affect only lines without `tgos.mode=protected`. The protected entry's clean-line rule forbids quotes, backslashes,
separators other than single spaces, and a bare `--`. That rule is unchanged.

## The change

All in `src/tgos/policy/cmdline.py`. Line numbers are those of the commit.

| Where | What |
|---|---|
| `KernelCmdline.proc` (line 69), `parse()` (line 389) | New field: the bytes `/proc/cmdline` shows, `BOOT_IMAGE=` plus GRUB's string. Empty in a hand-built object. |
| `KernelCmdline.userspace_tokens` (line 174) | Every word of four user-space readings, as (name, value, word, reader); each name and value once. |
| `KernelCmdline.kmod_tokens` (line 193) | Every module option of kmod's reading, read again with `parse_args()` as the kernel's module loader does. |
| `next_arg()` (line 295) | New argument `space`: what `isspace()` means. The kernel's set stays the default. |
| `systemd_split()`, `dracut_getarg_split()`, `shell_split()`, `kmod_kcmdline()` (lines 436-574) | The ports. |
| `_MODULE_OPTIONS`, `userspace_findings()`, `module_option_findings()` (lines 1404-1463) | What K-6 judges in those readings. |
| `k6_findings()` (line 1524) | Adds both kinds of findings, after the kernel's own. |
| `_USERSPACE` (line 1540) | Gains `init` (see "found while fixing"). |
| `unit_control_params()` (line 1370) | On a protected line, also reads the user-space words. |

### The readings (all THEORETICAL)

- **systemd** (`systemd_split()`): a port of `proc_cmdline_strv()`, that is `strv_split_full()` with
  `EXTRACT_UNQUOTE|EXTRACT_RELAX|EXTRACT_RETAIN_ESCAPE`, i.e. `extract_first_word()` in `src/basic/extract-word.c`. Space, tab,
  newline and return separate. `'` or `"` anywhere in a word opens a quote that only the same character closes. A backslash
  is kept. An unclosed quote ends at the end of the line. Empty quotes give an empty word.
- **An older systemd** (`systemd_split(..., retain_escape=False)`): the same without `EXTRACT_RETAIN_ESCAPE`, where a backslash
  makes the next character literal. Which systemd versions read the line so is not known here, so both readings are taken. This
  reading gives back GRUB's `linux` arguments exactly, if none of them contains a space.
- **dracut** (`dracut_getarg_split()`): `getarg` in `dracut-lib.sh` calls `dracut-getarg` (`dracut-util.c`). From memory, that
  program walks `$CMDLINE` with a copy of the kernel's `next_arg()`: only `"` quotes, the C library's `isspace()` (no 0xA0),
  and no stop at `--`.
- **A shell** (`shell_split()`): field splitting at space, tab and newline, with quote characters as ordinary characters.
  dracut's `getarg` worked this way before `dracut-getarg` (`for _o in $CMDLINE`). Whether any dracut 111 script still splits
  the line this way is not shown. It is taken to fail closed.
- **kmod** (`kmod_kcmdline()`): a port of the state machine in `kmod_config_parse_kcmdline()` (`libkmod/libkmod-config.c`),
  with `kcmdline_parse_result()` and `underscores()`. Only a space separates (a newline is taken as one too, to cover both
  readings of kmod versions). `"` toggles quoting; a quote at the start of a word is put back before the value. The module
  name ends at the first `.`, the parameter at the first `=`. No stop at `--`. `modprobe.blacklist=` is no option. Each option
  is then read with the kernel's `parse_args()`, as `load_module()` reads a module's options.

### What K-6 judges in them

- In the four user-space readings: the words user space applies (`_USERSPACE`: `rd.break`, `rd.shell`, `systemd.debug_shell`,
  `rd.systemd.debug_shell`, `systemd.break`, `rd.systemd.break`, and now `init`), with the rules of `DANGEROUS`. Which program
  applies which word is not modelled: each word is judged in every reading.
- In kmod's reading: the counted module parameters `_MODULE_OPTIONS` (`vfio.enable_unsafe_noiommu_mode`,
  `vfio_pci.disable_denylist`, `kvm.nx_huge_pages`, `kvm_intel.vmentry_l1d_flush`, and the advisory `vfio_pci.ids`), kgdb's
  switches (`_kgdb_param()`), and `virtio_mmio.device` with an address. A test keeps `_MODULE_OPTIONS` in step with the dotted
  keys of `DANGEROUS` and `_OTHER_OFF`.
- A finding is added only where the kernel's own reading did not already judge the same name and value. A plain line therefore
  gives exactly the findings it gave before. A new finding names its reading, for example
  `systemd.debug_shell=1 (in systemd's reading of /proc/cmdline, where ' and " quote and a backslash is kept): starts a root debug shell`.
- On a protected line, the unit-control words (`systemd.unit=`, `systemd.mask=`, the runlevel words and the others of
  `unit_control_params()`) are also judged in the user-space readings. On a clean protected line these are the kernel's words,
  so nothing changes there.

## Found while fixing (THEORETICAL, same class)

1. **Words after a second `--`.** K-6 judged the words after `--` as the kernel hands them to init, and the kernel's
   `parse_args()` stops again at a second `--`. systemd and dracut read on. `-- -- rd.break` and `-- x -- rd.shell` passed K-6
   on `e091fe0`. Now counted (the systemd and dracut readings).
2. **`init=` read by `systemctl switch-root`.** From memory, `systemctl switch-root` without an init argument (what
   `initrd-switch-root.service` runs) takes `init=` from `/proc/cmdline` with systemd's rules, and starts it as PID 1 of the
   real root. `-- init=/bin/sh` and `p='"' init=/bin/sh '"'` passed K-6 on `e091fe0`. Now `init` is in `_USERSPACE`.
3. **Module options for an alias.** From memory, `kmod_module_get_options()` gives a module the options of its name and of
   the alias modprobe was asked for. udev loads modules by modalias, and the kernel asks for `char-major-*` names.
   `char-major-10-196.enable_unsafe_noiommu_mode=1` (vfio's device), a CPU modalias with `.vmentry_l1d_flush=never` and
   `char-major-10-232.nx_huge_pages=off` (kvm's device) passed K-6 on `e091fe0`, before `--` as well: the kernel reads them as
   an unknown module's parameters. TGOS has no alias table, so the parameter's name decides now, whatever the module part (not
   for the advisory `vfio_pci.ids`: `pci-stub.ids=` stays uncounted).
4. **An older systemd and a shell.** `x=\" systemd.debug_shell=1 y=\"` (GRUB's form of the arguments `x="`,
   `systemd.debug_shell=1`, `y="`) is one parameter for the kernel and for systemd 262, but three words for a systemd that
   unescapes backslashes. `"p=a rd.break b"` (one GRUB argument with spaces) is one word for the kernel, systemd and
   `dracut-getarg`, but a shell splits `rd.break` off. Both are counted now.

## Tests

[`tests/test_audit_cmdline.py`](../../../tests/test_audit_cmdline.py), 91 tests. The attacks are replayed on the genuine
Fedora 45 GRUB boot with `test_cmdline_semantics.appraise()` (GRUB's measurements redone; the real interpret, evaluate and
verdict), remotely and locally.

| Finding | Tests |
|---|---|
| CMD-1 | `test_cmd1_debug_word_between_single_quotes_fails_k6` (4 words x 2 modes) |
| CMD-2 | `test_cmd2_module_option_after_dashes_fails_k6` (4 words x 2 modes), `test_cmd2_other_module_options_after_dashes_fail_k6` (kgdboc, virtio_mmio, `-` spelling, a leading quote) |
| Found while fixing | `test_cmd1_words_after_a_second_dashes_fail_k6`, `test_cmd1_init_that_systemctl_switch_root_reads_fails_k6`, `test_cmd2_module_option_given_for_an_alias_fails_k6`, `test_cmd1_older_systemd_reads_a_backslash_as_an_escape`, `test_cmd1_word_inside_one_spaced_argument_that_a_shell_splits_off` |
| Controls (must stay `met`) | `test_cmd1_control_words_no_reader_applies_stay_uncounted`, `test_cmd2_control_harmless_module_options_stay_uncounted`, `test_control_honest_lines_read_the_same_with_and_without_the_user_space_readers` (the vector lines and the protected line: same findings with and without the readings, and every reader reads the kernel's words) |
| The ports | `test_systemd_split_port`, `test_systemd_split_port_without_retain_escape`, `test_older_systemd_reads_grubs_escaped_arguments_back`, `test_kmod_kcmdline_port`, `test_kmod_options_are_read_by_the_kernels_module_parameter_parser`, `test_dracut_getarg_split_port`, `test_shell_split_port`, `test_proc_cmdline_is_what_the_kernel_shows`, `test_cmd2_every_counted_module_parameter_is_judged_in_kmods_reading` |

- **On the old code** (`e091fe0`'s `cmdline.py`): 81 failed, 10 passed ([output](cmdline-tests-on-old.txt)). The 10 that pass
  are controls. 39 fail by assertion: K-6 passed and the verdict was `met` (one of them is the advisory `vfio_pci.ids` after
  `--`, which K-6 did not report). 42 fail with `AttributeError`, because the ports and `KernelCmdline.proc` do not exist there.
- **On the new code**: 91 passed ([output](cmdline-tests-on-new.txt)).
- **The whole suite** (`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/`): 2185 passed, 50 skipped.
- **The auditor's proof tests** (`evidence/audit-2026-12-15/proof-tests/checks/`, not edited): 16 passed, 5 failed
  ([output](cmdline-proof-tests-on-new.txt)). All CMD-1 and CMD-2 cases pass. The 5 failures are CMD-3, which belongs to the
  fix in `checks.py`.

## Every recorded line, before and after

[`recorded_lines.py`](recorded_lines.py) collects every kernel command line recorded in the repository: from every TCG event
log under `tests/` and `evidence/` (raw or gzip; the line `measured.interpret()` takes, and every PCR 8 `kernel_cmdline:`
event), from every text and JSON file there (`BOOT_IMAGE=...` and `kernel_cmdline: ...`), and the stock Fedora 45 line with
`data/protected-kargs.conf`. It runs each through `k6_findings()` and prints the findings. The lines are named by a hash, not
printed. The script and its outputs leave the lines' sources as they are.

- 151 distinct lines from 2826 places. 112 have no counted finding, 39 have some (recorded attacks).
- The output on the old code ([before](recorded-lines-on-old.txt)) and on the new code ([after](recorded-lines-on-new.txt)) is
  identical, byte for byte. No line gained or lost a finding.
- On 33 of the lines the readers' words differ from the kernel's. In all of them this comes from quote characters that the text
  extraction took along from JSON or Python output (for example a trailing `",`). None of them gained a finding. No recorded
  line contains a bare `--`.

## What would confirm it

These need a lab VM booted with the line (never the owner's PC: each needs a restart). Each says what the reader applied.

- `p='"' systemd.debug_shell=1 '"'` on an unprotected entry: `systemctl status debug-shell.service` and a shell on tty9.
- `-- vfio.enable_unsafe_noiommu_mode=1`, then `modprobe vfio`: `/sys/module/vfio/parameters/enable_unsafe_noiommu_mode` reads `Y`.
- `char-major-10-196.enable_unsafe_noiommu_mode=1`, then `modprobe char-major-10-196`: the same parameter reads `Y`.
- `-- init=/bin/sh`: whether `initrd-switch-root.service` starts `/bin/sh` as PID 1 of the real root.
- `-- -- rd.break`: whether dracut stops with a shell before switching root.
- `x=\" systemd.debug_shell=1 y=\"`: on a systemd built without `EXTRACT_RETAIN_ESCAPE` in `proc_cmdline_strv()`.
- Reading `dracut-util.c` and `dracut-lib.sh` of dracut 111 and `libkmod-config.c` and `libkmod-module.c` of kmod 34 would
  confirm the ports without a boot.

## Not covered

- `$CMDLINE` of dracut also holds `/etc/cmdline.d/*.conf` and `/etc/cmdline` from the initramfs. The initramfs is only hashed
  into PCR 9, and nothing here can read it.
- systemd's `SystemdOptions` EFI variable: from memory, systemd ignores it under Secure Boot, which SB-1 requires.
- libselinux reads `enforcing=` and `selinux=` from `/proc/cmdline` with `strstr()`. Both are advisory in K-6 (not counted), and
  this reading is not modelled.
- Other readers of `/proc/cmdline` (ostree-prepare-root, bootc's initramfs setup, plymouth, udev rules). On a protected line the
  clean-line rule makes every reader agree. On other lines only the words above are judged in the user-space readings.

## Document changes needed (not made here)

- [D-009](../../../docs/decisions.md#d-009): K-6 judges the measured line "as the kernel, systemd, dracut and kmod read it";
  the readers' rules are ports from memory (THEORETICAL).
- [INV-12](../../../docs/security-invariants.md#inv-12): the rule says "read with the kernel's own parsing rules"; add "and, for
  the words that user space applies, with the rules of systemd, dracut and kmod (no stop at `--`)". Add
  `userspace_findings`, `module_option_findings`, `KernelCmdline.userspace_tokens` and `kmod_tokens` to "Enforced in", and
  `tests/test_audit_cmdline.py` to "Tests".
- [docs/decisions.md](../../../docs/decisions.md) line 224 ("interpreted with the kernel's own `next_arg()` semantics"): the
  same addition.
- The audit's [README](../README.md): CMD-1 and CMD-2 fixed (UNIT), with a link to this record; the four findings above as new
  rows.
- DEVELOPMENT.md section 4: a row for this fix with the next free number; docs/status.md where it describes K-6.
