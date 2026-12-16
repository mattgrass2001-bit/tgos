# KI-150: a kernel started without its initrd must not reach user space (E-253, D-125)

UNIT on the policy's side. What GRUB and the kernel do was read in their sources (THEORETICAL): no GRUB or kernel ran.
Done in a cloud container on `dev` at `750f390`, 2026-12-16.

## What was searched

KI-149 left open whether Fedora 45's GRUB has more ways to read a file without a command that it measures into PCR 8.
The source of Fedora's GRUB (rhboot/grub2, branch `fedora-45`, commit `4f81722ac9df9236412f996ca8a1cf5b1d708516`) and the
module list that Fedora builds into its signed `grubx64.efi` (`grub.macros` of the Fedora `grub2` package: `grub_modules`,
`efi_modules`, `platform_modules` for x86_64) were read for:

- every call that opens a file or a disk ([grub-file-readers.tsv](grub-file-readers.tsv), made by
  [tools/grub_readers.py](tools/grub_readers.py): 106 `grub_file_open` calls and the other readers, with their modules);
- every variable write hook (`grub_register_variable_hook`) and what it opens;
- every C call of a command (`grub_command_execute`), which GRUB does not measure;
- `kern/verifiers.c` and `commands/tpm.c`: which files the TPM verifier skips (memdisk, procfs, signature files,
  `GRUB_FILE_TYPE_SKIP_SIGNATURE`) and which it measures (every other type);
- the x86_64 loader (`loader/i386/efi/linux.c`): `linux` opens one file, `initrd` opens its arguments and nothing else, and
  the kernel starts through the EFI handover entry, so the kernel's EFI stub ignores an `initrd=` path (its `image` is
  NULL) and no GRUB code installs a LoadFile2 initrd.

## What was found

1. **A third unmeasured reader.** `script/execute.c` `grub_script_execute_cmdfor()` sets the loop variable with
   `grub_script_env_set()`; only `grub_script_execute_cmdline()` calls `grub_verify_string()`. Setting a variable runs its
   write hook (`kern/env.c`). The hook of `prefix` (`normal/main.c` `read_lists()`) opens
   `$prefix/x86_64-efi/command.lst`, `fs.lst`, `crypto.lst` and `terminal.lst`, then gettext's catalog; the hooks of
   `lang`, `locale_dir` and `secondary_locale_dir` (`gettext/gettext.c`) open `<dir>/<lang>.mo`, `.mo.gz` or `.gmo`. The
   shim verifier lets these types through and the TPM verifier measures them into PCR 9. So the published initrd, saved
   as `<dir>/x86_64-efi/command.lst`, reaches PCR 9 with no command in PCR 8, in normal mode, with the text console.
   An entry `linux ...; initrd <missing file>; for prefix in <dir>; do for x in; do true; done; done` returns 0
   (`grub_script_execute_sourcecode()` returns the last statement's status), so `normal/menu.c` runs its unmeasured
   `boot` and the kernel starts without an initrd. K-10 passed: PCR 8 after the kernel's command line holds one `initrd`
   command naming one file on the kernel's device, and PCR 9 holds the published initrd's digest after the kernel.
2. **`root=` was not judged.** With `root=PARTUUID=...` or `/dev/...` the kernel mounts its root itself
   (Linux 7.3 `block/early-lookup.c`, `init/do_mounts.c`) and runs that file system's init without any initrd.
3. **`initrd=` and `initrdmem=` were not counted.** On x86, when the boot loader passes no initrd, the kernel takes one from
   the physical memory these early parameters name (`arch/x86/kernel/setup.c` `get_ramdisk_image()`,
   `init/do_mounts_initrd.c`), for example a buffer that GRUB read before `linux`. The boot-files review had suggested
   counting them (RB-5, [review](../boot-files/review/REPORT.md)); it was not done.

## The fix (D-125)

`bootfiles.initrd_bypass_problems()`, called by `boot_files_finding()` for K-10: the measured command line must have a
`root=`, every `root=` must be `UUID=...` or `LABEL=...`, every `rootfstype=` must name only btrfs, xfs or ext4, and no
`initrd=` or `initrdmem=` may be among the kernel's parameters (words after a bare `--` are init's and do not count). A
GRUB boot whose command line is not known does not pass. Then a kernel started without its initrd cannot resolve its
root (`early_lookup_bdev()` returns -EINVAL for `UUID=` and `LABEL=`), finds no `/init`, and panics in `mount_root()`
before any program runs. This covers every path that starts the kernel without its initrd, found or not. K-10's remedy
text names the rule.

That rests on the kernel's build. [kernel-config.txt](kernel-config.txt) has the lines of the 0.1.7 and 0.1.8 kernels'
configuration, read from the published images ([tools/fetch_config.py](tools/fetch_config.py), digests checked):
`CONFIG_INITRAMFS_SOURCE=""`, no `CONFIG_CMDLINE_BOOL`, no embedded or forced bootconfig; 9p, virtiofs, MTD and UBI
are modules, which a kernel without user space cannot load. No build gate checks this for later releases yet.

## Results

- [tests-on-old-code.txt](tests-on-old-code.txt): `tests/test_k10_root_without_initrd.py` on `750f390`'s code: 51 failed,
  10 passed (9 controls and the residual test). The failures are the real assertion (K-10 passed), except the 18 cases of
  the rule's unit test and the RK5-2 test, which fail because the function and argument did not exist.
- [planted-faults.txt](planted-faults.txt): 18 of 18 planted faults caught ([tools/planted_faults.py](tools/planted_faults.py)).
- Whole suite: see E-253 in DEVELOPMENT.md.
- The residual, `test_residual_for_loop_boot_with_tgos_root_still_passes_k10`: the for-loop boot with TGOS's own
  `root=UUID=` still passes K-10. No quote can come from it, because that kernel stops before user space.

## Independent review

[review/REPORT.md](review/REPORT.md) (a separate agent; it was given the code and the sources, not this note). It could
not break the rule: no command line that passes it lets the published kernel reach user space without its initrd on the
GRUB handover path, and 60,000 random command lines against its own port of the kernel's parser
([review/test_prop.py](review/test_prop.py), [review/fuzz_next_arg.py](review/fuzz_next_arg.py)) gave no counterexample.
It confirmed the GRUB reading (found no further reader or unmeasured `boot`, without reading every module line by line)
and the kernel reading. Its points and what was done:

| # | Severity | Point | Done |
|---|---|---|---|
| RK5-1 (F1) | medium | The argument rests on kernel build options nothing checks | Read from the 0.1.7 and 0.1.8 images ([kernel-config.txt](kernel-config.txt)); named in D-125 and the rule's docstring; a build gate is follow-up work |
| RK5-2 (F2) | low | `kernel_cmdline=None` skipped the rule | A GRUB boot without a known command line now fails K-10; test and planted fault added |
| RK5-3 (F3) | low | No test for a bad first `root=` before a good last one | Test case and planted fault ("only the last root= judged") added |
| RK5-4 (F4) | low | False refusals for `root=/dev/mapper/...`, `PARTUUID=`; the remedy text did not say why | Remedy text names the rule; D-125 and KI-150 record the refusal as **[UNTESTED]** on real PCs |
| RK5-5 (F5) | info | The EFI stub's own `initrd=` reader matches the text anywhere | Not reachable on GRUB's handover path; the stub would also measure such a file into PCR 9 |
| RK5-6 (F6) | info | GRUB's `initrd` writes the ramdisk address before reading | A verified file's read cannot fail; the failing-open case leaves it at 0 |

## Not shown

No GRUB or kernel ran: a VM case on the lab (as E-252 does for KI-149's paths) would make the for-loop path and the
kernel's panic VIRTUAL. A real PC's `root=` other than the lab's is not recorded.
