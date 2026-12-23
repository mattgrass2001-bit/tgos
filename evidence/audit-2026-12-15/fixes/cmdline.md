# Fix of CMD-1 and CMD-2: K-6 reads the measured line as user space reads it (2026-12-15)

**Level: UNIT.** Seen in a cloud container (Python 3.13.18) on the branch `local/fix-cmdline`, based on `e091fe0` (`dev`
`37794b8` plus the [audit record](../README.md)). No VM, no lab, no TPM. The rules of systemd, dracut and kmod used here are
ports written from memory of their sources (systemd 262, dracut 111, kmod 34, the versions of the 0.1.8 image). They are
**THEORETICAL**: no boot has shown that these programs read the line this way.

*Corrected on 2026-12-15 (second round):* an independent review then read the sources and found the kmod and dracut ports
wrong in a way that let attacks through (RC-1, RC-2). The ports now follow the sources. They are still THEORETICAL: no boot has
shown them. See [Independent review and second round](#independent-review-and-second-round).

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
  is kept. An unclosed quote ends at the end of the line. Empty quotes give an empty word. *Corrected on 2026-12-15:* systemd
  reads the file with its trailing newline, so an unclosed quote takes the newline into the last word (RC-4).
- **An older systemd** (`systemd_split(..., retain_escape=False)`): the same without `EXTRACT_RETAIN_ESCAPE`, where a backslash
  makes the next character literal. Which systemd versions read the line so is not known here, so both readings are taken. This
  reading gives back GRUB's `linux` arguments exactly, if none of them contains a space.
- **dracut** (`dracut_getarg_split()`): `getarg` in `dracut-lib.sh` calls `dracut-getarg` (`dracut-util.c`). From memory, that
  program walks `$CMDLINE` with a copy of the kernel's `next_arg()`: only `"` quotes, the C library's `isspace()` (no 0xA0),
  and no stop at `--`. *Corrected on 2026-12-15:* the program is `src/util/util.c` of dracut-ng, not
  `modules.d/80base/dracut-util.c`, and its copy uses `kernel_isspace()`, the kernel's character table: 0xA0 separates (RC-2).
  `getcmdline()` joins the lines of `/proc/cmdline` with spaces and puts a space at the end. dracut 111 no longer reads the old
  names `rdbreak` and `rdshell`.
- **A shell** (`shell_split()`): field splitting at space, tab and newline, with quote characters as ordinary characters.
  dracut's `getarg` worked this way before `dracut-getarg` (`for _o in $CMDLINE`). Whether any dracut 111 script still splits
  the line this way is not shown. It is taken to fail closed.
- **kmod** (`kmod_kcmdline()`): a port of the state machine in `kmod_config_parse_kcmdline()` (`libkmod/libkmod-config.c`),
  with `kcmdline_parse_result()` and `underscores()`. Only a space separates (a newline is taken as one too, to cover both
  readings of kmod versions). *Corrected on 2026-12-15:* kmod 30 to 34 end an option at every C space character: space,
  newline, tab, vertical tab, form feed and return (RC-1). `"` toggles quoting; a quote at the start of a word is put back before the value. The module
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

*Later (E-244, [record](../../fixes/cmdline-oracles/README.md)):* the systemd reading was run against a real systemd 255 on 5,000 random lines, with 0 mismatches. systemd 262 splits the same way (sources compared). dracut's and kmod's readings are still unchecked against their programs.

These need a lab VM booted with the line (never the development PC: each needs a restart). Each says what the reader applied.

- `p='"' systemd.debug_shell=1 '"'` on an unprotected entry: `systemctl status debug-shell.service` and a shell on tty9.
- `-- vfio.enable_unsafe_noiommu_mode=1`, then `modprobe vfio`: `/sys/module/vfio/parameters/enable_unsafe_noiommu_mode` reads `Y`.
- `char-major-10-196.enable_unsafe_noiommu_mode=1`, then `modprobe char-major-10-196`: the same parameter reads `Y`.
- `-- init=/bin/sh`: whether `initrd-switch-root.service` starts `/bin/sh` as PID 1 of the real root.
- `-- -- rd.break`: whether dracut stops with a shell before switching root.
- `x=\" systemd.debug_shell=1 y=\"`: on a systemd built without `EXTRACT_RETAIN_ESCAPE` in `proc_cmdline_strv()`.
- Reading `dracut-util.c` and `dracut-lib.sh` of dracut 111 and `libkmod-config.c` and `libkmod-module.c` of kmod 34 would
  confirm the ports without a boot. *Done on 2026-12-15 by the independent review:* two ports were wrong (RC-1, RC-2).

## Not covered

- `$CMDLINE` of dracut also holds `/etc/cmdline.d/*.conf` and `/etc/cmdline` from the initramfs. The initramfs is only hashed
  into PCR 9, and nothing here can read it.
  *Since K-10 (E-211, D-106):* on a protected boot the initramfs must be one that a release published, so these files
  are the release's own.
- systemd's `SystemdOptions` EFI variable: from memory, systemd ignores it under Secure Boot, which SB-1 requires.
  *Checked on 2026-12-16 (E-243):* systemd removed it in v258 (NEWS of v262.1, "Support for the SystemdOptions EFI
  variable has been removed"), and no source file of v262.1 that reads the command line names it. TGOS ships 262, so
  there is nothing to read; the string search of round 4 had found none in the image's systemd either
  ([systemd_dracut_facts.txt](../../fixes/round4/verdict/systemd_dracut_facts.txt)).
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

## Independent review and second round

**Level: UNIT.** Seen in the same cloud container on `local/fix-cmdline`, based on `af00eb9` (the first round). No VM, no lab,
no TPM. The readers' rules now come from their sources, not from memory: kmod 34 `libkmod/libkmod-config.c`, dracut-ng 111
`src/util/util.c` and `dracut-lib.sh`, systemd 262 `src/basic/extract-word.c`, `src/basic/proc-cmdline.c`,
`src/debug-generator/debug-generator.c` and `src/core/main.c` (read on 2026-12-15, not committed; the list is in the
[review's README](../review/cmdline/README.md#the-sources-the-reviewer-read)). No boot has shown them: still **THEORETICAL**.

An independent reviewer, who did not write the fix, tried to break `af00eb9`. Verdict: needs fixes. Their tests, scripts and
outputs are in [review/cmdline/](../review/cmdline/README.md).

### Each finding and the change

All code changes are in `src/tgos/policy/cmdline.py`; the tests are in
[`tests/test_audit_cmdline.py`](../../../tests/test_audit_cmdline.py).

| Finding | Change | Tests |
|---|---|---|
| **RC-1** (critical): kmod ends an option at every C space character; the port only at space and newline. `-- "x=1<TAB>vfio.enable_unsafe_noiommu_mode=1"` gave `met`. | `KMOD_SPACE` (space, tab, newline, vertical tab, form feed, return) ends an option in `_kmod_kcmdline()`, as in kmod 30 to 34. kmod before 30 (only a space separates, other quote rules) is not modelled. | `test_rc1_kmod_port_ends_an_option_at_every_c_space` (5), `test_rc1_module_option_after_dashes_behind_a_c_space_fails_k6` (4 words x 4 separators x 2 modes), `test_rc1_alias_option_behind_a_tab_before_dashes_fails_k6` (4), `test_rc1_other_module_options_behind_a_tab_fail_k6` (2). Re-pinned: the tab case of `test_kmod_kcmdline_port` and `test_kmod_options_are_read_by_the_kernels_module_parameter_parser` now use 0xA0, which kmod keeps in the option and the kernel's module loader splits at. |
| **RC-2** (critical): `dracut-getarg` splits with `kernel_isspace()` (0xA0 included); the port used the C library's `isspace()`. `-- -- x<U+00A0>rd.break` gave `met`. | `dracut_getarg_split()` uses `KSPACE`. `C_SPACE` and the `space` argument of `next_arg()` are gone: `next_arg()` is as on `e091fe0` again. The record above is corrected (`src/util/util.c`; no `rdbreak` or `rdshell` in dracut 111). | `test_rc2_dracut_word_after_a_second_dashes_behind_nbsp_fails_k6` (3 words x 2 modes); `test_dracut_getarg_split_port` (`a\xa0b c` is now three words, and a case for the C spaces). |
| **RC-3** (medium): 6 of 16 planted faults survived the tests. | No code change. | The reviewer's four tests (6 cases), and two more for the faults M5 and M11: `test_rc3_a_word_the_kernel_counted_is_not_counted_again_in_a_user_space_reading` (8) and `test_rc3_protected_line_names_a_unit_word_that_only_a_user_space_reading_sees`. They pass on `af00eb9` by design: they pin branches that the first round already had. |
| **RC-4** (low): systemd reads `/proc/cmdline` with its trailing newline. | `userspace_tokens` gives both systemd readings `line + "\n"`. The same detail for dracut, found while fixing: `getcmdline()` joins the lines of `/proc/cmdline` with spaces and adds a space at the end, so `rd.shell="0` at the end of a line is `rd.shell=0<SPACE>` for dracut, which `getargbool()` takes as true, but `rd.shell=0` for the kernel. `dracut_getarg_split()` now builds `$CMDLINE` the same way. Neither is shown to be reachable through GRUB: every quote GRUB writes from an argument brings a backslash into the same word, and its own quotes are balanced. | `test_rc4_systemd_reads_proc_cmdline_with_its_trailing_newline`, `test_rc4_dracut_reads_proc_cmdline_as_getcmdline_joins_it`, one case of `test_dracut_getarg_split_port`. |
| **RC-5** (low): `recorded_lines.py` skipped `tests/*.py` and event logs stored base64 in JSON. | [`recorded_lines.py`](recorded_lines.py) reads every string and bytes constant of the Python files under `tests/` and `evidence/` as Python reads it, decodes base64 values of every JSON file there and reads them as event logs (raw or gzip). | Run again; see "Every recorded line" below. |
| **Pre-existing** (a false `met`, outside the first round's scope): off the protected entry, `systemd.wants=debug-shell.service` starts the root shell of `systemd.debug_shell`, but K-6 passed. | `DEBUG_UNITS` (`debug-shell.service` and the four `breakpoint-*.service` units of `systemd.break`) and `_debug_unit()`. `DANGEROUS` gains `systemd.wants`, `rd.systemd.wants`, `systemd.unit` and `rd.systemd.unit` with that rule, and `_USERSPACE` gains them, so they count on every line in the kernel's reading, after `--` and in every user-space reading. `init_argv_debug_units()` counts systemd's `--unit` in init's argv. | `test_debug_unit_word_fails_k6_on_every_line` (7 words x 2 modes), `test_debug_unit_word_hidden_from_the_kernel_fails_k6` (after `--`, between quotes, `--unit=`, `--un X`; x 2 modes), `test_debug_unit_control_other_units_stay_uncounted` (6 controls, among them `systemd.mask=debug-shell.service` and `systemd.wants=sshd.service`). |

### How systemd reads the unit words

From the sources of systemd 262:

- `debug-generator.c` compares the key with `streq(key, "systemd.wants")`. The name has no `-` or `_`, so the `-`/`_` rule of
  `proc_cmdline_key_streq()` changes nothing for it. The generator parses with `PROC_CMDLINE_STRIP_RD_PREFIX|PROC_CMDLINE_RD_STRICT`:
  in the initrd only `rd.systemd.wants=`, on the real root only `systemd.wants=`. Each word names one unit (no list); every
  word adds its unit. The value goes through `unit_name_mangle()`, which adds `.service` to a name without a unit type, so
  `systemd.wants=debug-shell` names `debug-shell.service` too.
- The same generator turns `systemd.debug_shell` into "the boot wants `debug-shell.service`" and `systemd.break=<name>` into
  "wants `breakpoint-<name>.service`". The unit words are those words by another name.
- `src/core/main.c` takes `systemd.unit=` and `rd.systemd.unit=` (exact names, `STR_IN_SET()`) as the default unit if the value
  is a valid unit name, and `--unit` from PID 1's argv. `do_queue_default_job()` isolates the default unit, or only starts it
  where the unit refuses isolation. The lab saw systemd 262 accept `--un` for `--unit`
  ([sk_r04_systemd_argv.txt](../../fixes/round4/skeptic/diff-verdict/sk_r04_systemd_argv.txt)).

### What else a unit word could start, and why it is or is not counted

- **Counted on every line now:** the five debug units, by `systemd.wants=`, `rd.systemd.wants=`, `systemd.unit=`,
  `rd.systemd.unit=` and `--unit`. [D-009](../../../docs/decisions.md#d-009) counts `systemd.debug_shell` and `systemd.break`
  on every line, and these words start the same units.
- **Not counted off the protected entry (unchanged):** `systemd.unit=emergency.target`, `systemd.unit=rescue.target` and the
  words `emergency`, `rescue`, `single`, `s`, `S`, `1`, `-b`. On TGOS they give a password-less root shell too: the root
  account is locked, and `coreos-sulogin-force-generator` opens sulogin for exactly these words
  ([facts](../../fixes/round4/verdict/systemd_dracut_facts.txt)). IMG-1 and D-009 judge them only on the protected entry,
  because a distribution may boot with `systemd.unit=` of its own. Whether they should count on every line is a change to
  D-009 and is not decided yet: **an open question**.
- **Not counted off the protected entry (unchanged):** the other unit-control words of `UNIT_CONTROL` (`systemd.mask=`,
  `systemd.run=`, `systemd.setenv=`, `systemd.set_credential=`, ...), and `systemd.wants=` of any other unit. A getty asks
  for a login. The recorded lines of `coreos-sulogin-force-generator` react only to the words above, so `emergency.service`
  pulled in by `systemd.wants=` is not known to open a shell without a password; the generator's whole source was not read.

### Before and after

- **The second-round tests** (the new tests and the three re-pinned port tests, 109 cases selected with `-k`):
  - on `af00eb9`: 74 failed, 35 passed ([output](cmdline-review-tests-before.txt)). All 74 fail by assertion: K-6 passed and
    the verdict was `met`, or a port read a line differently from its source. By finding: RC-1 42, RC-2 7, RC-4 3, the debug
    units 22. The 35 that pass: the 15 RC-3 cases (by design), 8 controls, the 2 re-pinned 0xA0 cases, and 10 unchanged
    cases of the port tests.
  - on the second round: 109 passed ([output](cmdline-review-tests-after.txt)).
- **`tests/test_audit_cmdline.py`** has 187 tests now (91 in the first round); all pass.
- **The reviewer's own tests** (56): on `af00eb9` 50 failed, 6 passed (the RC-3 tests)
  ([output](cmdline-review-own-tests-on-af00eb9.txt)); on the second round 56 passed ([output](cmdline-review-own-tests-on-new.txt)).
- **The reviewer's scripts** on the second round ([output](cmdline-review-scripts-on-new.txt)): the fuzzers find no difference
  between the kmod and dracut ports and the transcriptions of kmod 34 and dracut-ng 111 (3 x 60,000 random lines), and none
  between `systemd_split(line + "\n")` and systemd 262 (100,000 lines). 38 honest lines give the same findings on `e091fe0` and
  on the second round. `systemd.wants=debug-shell.service` now fails K-6. The worst crafted line of the maximum length takes
  42 ms, and the readers grow linearly.
- **The whole suite** (`PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ bench/tests/`): 2281 passed, 50 skipped.
- **The auditor's proof tests:** unchanged, 16 passed and the 5 CMD-3 cases failed, as in the first round.

### Planted faults

- The reviewer's [`mutants.py`](../review/cmdline/mutants.py) on `af00eb9`: 10 of 16 caught. M5, M6, M7, M8, M11 and M16
  survived (run again in the second round: [output](cmdline-mutants-on-af00eb9.txt)).
- [`cmdline_mutants.py`](cmdline_mutants.py) plants the reviewer's 16 faults (M15 moved to the new dracut call) and 8 for the
  second-round changes (S1 to S8: the kmod separators, the dracut space set and joining, systemd's newline, the debug units,
  `unit_name_mangle()`'s `.service`, `--unit`) in a scratch copy of `src/` and runs `tests/test_audit_cmdline.py`: **24 of 24
  caught** ([output](cmdline-mutants-on-new.txt)). The control without a fault passes.

### Every recorded line, second round

- `recorded_lines.py` now finds 179 distinct lines in 2934 places (151 in 2826 in the first round): 22 more from Python
  constants, 3 from event logs stored base64 in JSON (the reviewer's 2 and one more), and 3 from `cmdline` values of JSON files
  that the first script did not open.
- On `e091fe0`'s code ([before](recorded-lines-round2-on-old.txt)) and on the second round ([after](recorded-lines-round2-on-new.txt))
  the output differs for 3 lines, all three attack lines of `tests/test_audit_cmdline.py` (the 0xA0 module option and the two
  RC-4 lines). Every other line gives the same findings. 136 lines have no counted finding, 43 have some.
- The 151 lines of the first round give exactly the findings they gave on `af00eb9`.
- On 42 lines the readers' words differ from the kernel's (33 in the first round). One line has a bare `--`: a test line.

### Not covered

- kmod before 30, whose reading differs (only a space separates; other quote rules).
- systemd's argv parser itself: that it takes `--un` and `--uni` comes from the lab, not from its source.
- The transcriptions the fuzzers compare with (`ref_ports.py`) are the reviewer's, written from the sources; no boot shows them.
- Whether `debug-shell.service` and the breakpoint units are in the TGOS initramfs: not checked. The `rd.` words count anyway.

### Document changes needed, beyond the first round's list

- [docs/protected-gaming-mode.md](../../../docs/protected-gaming-mode.md) section 3.3, "Debugging and rescue shells": add
  `systemd.wants=debug-shell.service` (also `systemd.unit=` and the `breakpoint-*.service` units), which now fail on every
  line.
- [D-009](../../../docs/decisions.md#d-009), Consequences: K-6 counts on every line the debug units named by `systemd.wants=`,
  `rd.systemd.wants=`, `systemd.unit=`, `rd.systemd.unit=` and systemd's `--unit`. The open question above (emergency and
  rescue words off the protected entry) is still to be decided.
- [docs/requirements-matrix.md](../../../docs/requirements-matrix.md), the CMDLINE definition ("Tokens are read exactly as the
  kernel reads ..."): add the user-space readings (kmod: every C space separates; dracut: the kernel's `isspace()`, no `--`
  stop; systemd: `'` and `"` quote, with the trailing newline).
- [INV-12](../../../docs/security-invariants.md#inv-12), "Enforced in": also `DEBUG_UNITS`, `init_argv_debug_units`.
- The audit's [README](../README.md): RC-1 to RC-5 and the debug units, with a link to [the review](../review/cmdline/README.md).
- DEVELOPMENT.md section 4: the review and the second round in the row of this fix, or a row of their own.
