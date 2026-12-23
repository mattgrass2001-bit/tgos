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
are modules, which a kernel without user space cannot load. Since E-254 the image build and `tools/bootfiles.py` check
it for every kernel (below, "The build gate").

## Results

- [tests-on-old-code.txt](tests-on-old-code.txt): `tests/test_k10_root_without_initrd.py` on `750f390`'s code: 51 failed,
  10 passed (9 controls and the residual test). The failures are the real assertion (K-10 passed), except the 18 cases of
  the rule's unit test and the RK5-2 test, which fail because the function and argument did not exist.
- [planted-faults.txt](planted-faults.txt): 18 of 18 planted faults caught ([tools/planted_faults.py](tools/planted_faults.py)).
- Whole suite: see E-253 in DEVELOPMENT.md.
- The residual, `test_residual_for_loop_boot_with_tgos_root_still_passes_k10`: the for-loop boot with TGOS's own
  `root=UUID=` still passes K-10. No quote can come from it, because that kernel stops before user space.

## Independent review

[review/REPORT.md](review/REPORT.md) (a separate reviewer; it was given the code and the sources, not this note). It could
not break the rule: no command line that passes it lets the published kernel reach user space without its initrd on the
GRUB handover path, and 60,000 random command lines against its own port of the kernel's parser
([review/test_prop.py](review/test_prop.py), [review/fuzz_next_arg.py](review/fuzz_next_arg.py)) gave no counterexample.
It confirmed the GRUB reading (found no further reader or unmeasured `boot`, without reading every module line by line)
and the kernel reading. Its points and what was done:

| # | Severity | Point | Done |
|---|---|---|---|
| RK5-1 (F1) | medium | The argument rests on kernel build options nothing checks | Read from the 0.1.7 and 0.1.8 images ([kernel-config.txt](kernel-config.txt)); named in D-125 and the rule's docstring; the build gate followed in E-254 (below) |
| RK5-2 (F2) | low | `kernel_cmdline=None` skipped the rule | A GRUB boot without a known command line now fails K-10; test and planted fault added |
| RK5-3 (F3) | low | No test for a bad first `root=` before a good last one | Test case and planted fault ("only the last root= judged") added |
| RK5-4 (F4) | low | False refusals for `root=/dev/mapper/...`, `PARTUUID=`; the remedy text did not say why | Remedy text names the rule; D-125 and KI-150 record the refusal as **[UNTESTED]** on real PCs |
| RK5-5 (F5) | info | The EFI stub's own `initrd=` reader matches the text anywhere | Not reachable on GRUB's handover path; the stub would also measure such a file into PCR 9 |
| RK5-6 (F6) | info | GRUB's `initrd` writes the ramdisk address before reading | A verified file's read cannot fail; the failing-open case leaves it at 0 |

## Not shown

No GRUB or kernel ran: a VM case on the lab (as E-252 does for KI-149's paths) would make the for-loop path and the
kernel's panic VIRTUAL. *Later:* E-252 ([lab record](../audit4/lab/README.md), VIRTUAL): 0.1.8's kernel started without its initrd
panicked before user space; the for-loop path was not run. A real PC's `root=` other than the lab's is not recorded.

## The build gate (E-254)

D-125 holds only for a kernel built without an initramfs of its own, without kernel parameters of its own and without an
embedded boot configuration. `bootfiles.kernel_config_problems()` reads a kernel's record of its build,
`usr/lib/modules/<version>/config` from the same kernel-core package, and names every way it differs:
`CONFIG_X86_64=y`, `CONFIG_BLK_DEV_INITRD=y` and `CONFIG_INITRAMFS_SOURCE=""` must be there, `# CONFIG_CMDLINE_BOOL is
not set` must be there, `CONFIG_CMDLINE`, `CONFIG_CMDLINE_OVERRIDE`, `CONFIG_BOOT_CONFIG_EMBED` and its file must not be
set, `# CONFIG_BOOT_CONFIG_EMBED is not set` must be there when `CONFIG_BOOT_CONFIG=y`, and no option may be named twice.
A missing, linked or oversized file is refused too. It runs in two places:

- `check_image_root()`, which `image/build/build.sh` section 8b runs on the image's own root: a base whose kernel was built
  otherwise stops the build. No change to `image/` was needed.
- `tools/bootfiles.py`: `add` does not publish such a kernel (the list stays unchanged), and `read` names it and exits 1,
  from an image root or streamed from a registry (the config is in the kernel-core layer, as the kernel is).

Results:

- [gate/real-configs.txt](gate/real-configs.txt): the full configs of 0.1.7, 0.1.8 and both bases of the next build
  (`lab/bases.sh`) give no problem. The 0.1.8 kernel and both bases have the same file (SHA-256 `c81f25ce...`).
  [gate/read-registry-desktop-base.json](gate/read-registry-desktop-base.json): `tools/bootfiles.py read --registry` on the
  desktop base, exit 0, `kernel_config_problems: []`.
- [gate/tests-on-old-code.txt](gate/tests-on-old-code.txt): `tests/test_kernel_config_gate.py` on `45c4dd8`: 44 of 45 new
  tests fail; the one that passes checks only that `build.sh` runs `check_image_root` on its own root, as `45c4dd8` did.
- [gate/planted-faults.txt](gate/planted-faults.txt): 24 of 24 planted faults caught
  ([tools/planted_faults_gate.py](tools/planted_faults_gate.py)).
- `tests/fixtures/kernel-config/7.3.6-ogc4.1.fc45.x86_64.lines`: the lines of the real file that the rule reads.

Independent review ([gate/review/REPORT.md](gate/review/REPORT.md), a separate reviewer given the code, not this note): it
could not break the gate. It read the kernel's Kconfig, x86 setup and `init/` code and found no other build option that
lets a kernel without an initrd reach user space or take parameters the measured command line does not show
(`CONFIG_CMDLINE_FROM_BOOTCONFIG` needs an embedded file; `CONFIG_INITRAMFS_FORCE` does not exist on x86). Its points:

| # | Severity | Point | Done |
|---|---|---|---|
| RG-1 | medium-low | `--registry` reads only the labelled layers; a later layer could replace the config | Stated in the tool's help. The same holds for vmlinuz already. The image build reads the finished image's own files, so such an image stops there. Since E-257 the tool also reads every layer TGOS's build added; an unlabelled layer of the base is still not read ([record](../registry-own-layers/README.md)) |
| RG-2 | low | Only four options had to be named; a file without `# CONFIG_BOOT_CONFIG_EMBED is not set` passed | That line is now required when `CONFIG_BOOT_CONFIG=y`; test and planted fault added |
| RG-3 | info | The config is a record, not proof about vmlinuz | Stated in the code. The published kernels have `CONFIG_IKCONFIG=y`, so the config inside vmlinuz could be compared later; not done here. Done since E-371 ([record](../kernel-embedded-config/README.md), D-132) |
| RG-4 | info | Caveat: through the EFI stub any LoadFile2 handle can hand the kernel an initrd | The stub measures such an initrd into PCR 9, after the published one, and K-10's "nothing after" fails it (E-253's reading of the stub) |
| RG-5 | info | Parser differences from Kconfig | None found that turns a refusal into a pass |
| RG-6 | low | A kernel directory without `initramfs.img` is not read | K-10's list cannot match such a kernel; unchanged |
| RG-7 | low | One test only searched the source; no full-size config in the tests | That test now checks only `build.sh`; a 300 KB generated config test added |

