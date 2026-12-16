# Independent review of KI-150 fix (commit a7f949c, K-10 initrd_bypass_problems)

Reviewer method: read the diff and tests, read GRUB (/tmp/grubsrc/g, fedora-45) and Linux 7.3 sources, mutated the rule,
ran the new tests on the old code (750f390), and fuzzed the rule against my own transliteration of lib/cmdline.c.
Everything about GRUB and the kernel below is read in source: THEORETICAL (nothing was booted).

## Result in one line
I found no command line that passes initrd_bypass_problems() and still lets the published kernel reach user space
without an initrd on Linux 7.3 x86_64 via GRUB's handover path. I found no critical or high finding. Medium and low findings below.

## Findings
| # | Severity | Finding |
|---|---|---|
| F1 | medium | The whole argument depends on kernel build facts nobody checks: no built-in initramfs, no CONFIG_CMDLINE that appends a root=, no distro patch that resolves UUID=. |
| F2 | low | `kernel_cmdline=None` silently skips the new rule (fail-open default); `after_kernel is not None` also gates it. |
| F3 | low | Weak tests: no test for "first root= bad, last root= UUID"; mutant "judge only the last root=" survives all 59 tests. |
| F4 | low | False failures for any install whose root= is not UUID=/LABEL= (LVM or LUKS mapper names, PARTUUID); K-10's remediation text does not mention it. |
| F5 | low/info | The EFI stub's own `initrd=` reader (PE entry only) matches the text "initrd=" anywhere, not as a word; K-10 refuses by word. Not reachable on the GRUB handover path. |
| F6 | info | GRUB's `initrd` command sets params->ramdisk_* before reading and does not undo it on a read error; a read cannot fail for a verified file, so "failed initrd = no initrd" holds. |
| C1 | checked, holds | Claim 1 (third unmeasured reader in GRUB). |
| C2 | checked, holds | Claim 2 (root=UUID=/LABEL= kernel cannot mount root alone, panics before user space). |
| C3 | checked, holds | Claim 3 (initrd=/initrdmem= used only when the boot loader passed none). |
| C4 | checked, holds | Rule vs kernel parser: 60,000 random lines, no case where the rule passes and the kernel has a bad root=, initrd word or fstype. |
| C5 | checked, holds | EFI stub LoadFile2 initrd is measured into PCR 9 after the published initrd, so K-10's "nothing after" catches it. |
| C6 | checked, holds | No false failure on the genuine vectors; new tests fail on the old code for the right reason. |

## C1. Claim 1 is right (GRUB fedora-45)
- `grub_script_execute_cmdfor()` (grub-core/script/execute.c:1175-1210) calls `grub_script_env_set (cmdfor->name->str, argv.args[i])`
  at line 1192 and runs the body. `grub_script_env_set()` (execute.c:399-406) is a plain `grub_env_set()`; no
  `grub_verify_string()`. The only `grub_verify_string (cmdstring, GRUB_VERIFY_COMMAND)` is in `grub_script_execute_cmdline()` (execute.c:1025).
  A bare `name=value` word is also measured there (it goes through the same cmdline path, execute.c:1066 comes after line 1025).
- Hook that opens files: `prefix` -> `read_lists_hook()` -> `read_lists()` (grub-core/normal/main.c:252-269, hook registered at 284) opens
  command.lst, fs.lst, crypto.lst, terminal.lst and calls `grub_gettext_reread_prefix()`. `lang`, `locale_dir`, `secondary_locale_dir`:
  grub-core/gettext/gettext.c:450-526 (`grub_gettext_init_ext()` at 391, hooks registered 530-543) open `<dir>/<lang>.mo`.
- TPM verifier measures every file type: grub-core/commands/tpm.c:36-52 (`init` ignores `type`, only sets SINGLE_CHUNK; `write` measures the whole buffer).
  kern/efi/sb.c:133-170 lists GRUB_MODULE_LIST and GETTEXT_CATALOG as "skip the shim check", and kern/verifiers.c:~95-112 then goes on to the next verifier (the TPM one).
  So those files do reach PCR 9. `(memdisk)` and `(proc)` files are the only skipped ones (verifiers.c, `io->device->disk->dev->id`), which B4-2 already covers.
- Other variable hooks in the x86_64 EFI build (grep of `grub_register_variable_hook`): net_default_* / hwaddr (no file open that an attacker can aim at a chosen path),
  btrfs_subvol(id) (read hooks, disk metadata only), `root` (kern/main.c:131, `grub_env_write_root` sets a device), pager/color_* (no files), datehook, check_signatures/appendedsig (security flags).
  I found no further unmeasured file reader beyond `prefix`, `lang`, `locale_dir`, `secondary_locale_dir` and the two already known (gfxmenu theme, rescue mode).
  Unmeasured `boot` sites besides the three named: none new. `normal/menu.c` boots after an entry; the menu editor Ctrl-X; rescue mode.
  I did not audit every module in grub.macros line by line (it lists ~100 names); I grepped hooks, `grub_file_open` types and `grub_loader_boot`/`boot` callers only.

## C2. Claim 2 is right (Linux 7.3), with the exact steps
- /tmp/linuxsrc/block_early-lookup.c:276-285 `early_lookup_bdev()` knows only PARTUUID=, PARTLABEL=, /dev/, and `devt_from_devnum()`.
  For "UUID=..." and "LABEL=..." the last branch does `sscanf("%u:%u%c")` (fails), then `simple_strtoul(name, &p, 16)`: 'U' and 'L' are no hex digits, `*p` is non-zero, returns -EINVAL (lines 201-217).
- init_do_mounts.c:`parse_root_device()` (lines ~431-455): mtd/ubi prefix, /dev/nfs, /dev/cifs, /dev/ram, then `early_lookup_bdev()`; on error the function returns 0, so `ROOT_DEV = 0` is assigned over whatever md setup or boot_params left (`prepare_namespace()`, line ~479).
- `mount_root()` (init_do_mounts.c:~389-404): `case 0` tries `mount_nodev_root()` only when `root_fs_names` is set, and that loop skips every fs that `fs_is_nodev()` says needs a device (btrfs, xfs, ext4 do). Otherwise `mount_block_root()` -> `/dev/root` with devt 0 -> `mount_root_generic()` which ends in `panic("VFS: Unable to mount root fs ...")` (lines ~226-231). Every branch of its loop either mounts or panics; `-EINVAL`/`-EACCES` only `continue`.
- Earlier in init/main.c (v7.3, /tmp/ki150-review/dl/init_main.c:1687-1693): `/init` is only run if it exists in rootfs; otherwise `prepare_namespace()`. With no initrd, rootfs holds only the kernel's default cpio list (/dev, /dev/console, /root), so there is no /init. `rdinit=`/`init=` do not matter before the mount fails (init_main.c:1590-1624 run after).
  `request_module()`/usermode helpers need /sbin/modprobe in that empty rootfs: none.
- `dm-mod.create=`/`md=` only create devices; they cannot make "UUID=" resolve, and `ROOT_DEV` is overwritten after `md_run_setup()`.
- The saved_root_name buffer is 64 bytes (`strscpy`, init_do_mounts.c:32,58): truncation cannot turn "UUID=..." into something else.

## C3. Claim 3 is right
/tmp/linuxsrc/x86_setup.c:296-316: `get_ramdisk_image()`/`get_ramdisk_size()` use `phys_initrd_start/size` only when boot_params gives 0.
init_do_mounts_initrd.c:25-45: `initrd=`/`initrdmem=` (early params) set them only when the value has `ADDR,SIZE`.
So with the published initrd given by GRUB, the words are ignored (K-10 refusing them is stricter than needed; fine).

## C4. Rule against the kernel's parser
- /tmp/ki150-review/fuzz_next_arg.py: my own line-by-line transliteration of lib/cmdline.c next_arg() + parse_args() vs `tgos.policy.cmdline.parse_args`: 200,000 random strings, 0 differences.
- /tmp/ki150-review/test_prop.py: 60,000 random lines from a vocabulary (quotes, `--`, 0xA0, `root-=`, `ro"ot=`, empty rootfstype, ...). Property "rule returns [] => kernel's last root= starts with UUID=/LABEL=, no initrd/initrdmem early param, rootfstype only block fs" held every time. Run: `cd <repo> && PYTHONPATH=src:tests PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider /tmp/ki150-review/test_prop.py` (1 passed).
- The kernel matches `root=` by `strncmp(line,"root=",5)` on the raw word (init_main.c obsolete_checksetup, reached from unknown_bootoption at 505-540) with no '-'/'_' folding, and cmdline.py folds '-' to '_' in names: that can only make the rule stricter (`root-=x` is accepted as unrelated by the rule: correct, the kernel ignores it).
- Other `__setup` words in 7.3 do not change ROOT_DEV: `rootwait`, `rootdelay`, `rootflags` only affect waiting and mount data.

## C5. LoadFile2 / stub initrd
x86-stub.c:984-1001 lets a LINUX_EFI_INITRD_MEDIA_GUID LoadFile2 initrd supersede GRUB's, but efi-stub-helper.c:639-642 measures it into PCR 9 as an event after GRUB's measurements. K-10 then sees one more digest after the published initrd and fails ("PCR 9 holds N more measurement(s)", bootfiles.py ~430). If the LoadFile2 data equals the published bytes there is no harm. GRUB's x86_64 `initrd` (grub-core/loader/i386/efi/linux.c:242-327) uses boot_params and no LoadFile2 (loader/efi/linux.c's LoadFile2 code is `#if !defined(__i386__) && !defined(__x86_64__)`).

## F1 (medium): unchecked kernel build facts
D-125's guarantee ("panics before user space") needs: CONFIG_INITRAMFS_SOURCE empty (a built-in /init would run before `prepare_namespace`, init_main.c:1687), no CONFIG_CMDLINE_EXTEND/BOOL that appends a `root=` after GRUB's (kernel keeps the last), no Fedora/Bazzite patch that resolves UUID=. `grep` of the repo finds no build gate or test on any of these (only docs/threat-model.md:508 mentions CMDLINE as open). The kernel hash is pinned, so the property is stable per release but unrecorded. Suggest: add a check of `/boot/config-*`/`/lib/modules/*/config` in image/build for INITRAMFS_SOURCE="" and no CMDLINE_BOOL, and record it in D-125 as an assumption marked [UNTESTED]. THEORETICAL for Linux 7.3 behaviour; nobody has booted a kernel without initrd.

## F2 (low): fail-open default
bootfiles.py:385-388, 446-449: `kernel_cmdline=None` returns [] (rule skipped) and the whole `problem` expression is skipped when `after_kernel is None`. checks.py:756-758 is the only caller and always passes `cmd` (non-None, because boot_files_check returns NA earlier), and `after_kernel` is None only when `kernel_authenticode` is None (an earlier failure), so nothing is bypassed today. A future caller that forgets the argument passes silently. Make the argument required (no default) and test that omitting it raises.

## F3 (low): weak tests
- `mut.sh lastonly` (judge only roots[-1:]): 59 passed, mutant survives. The kernel really takes the last root= (init_do_mounts.c:56-62 overwrites), so the mutant is semantically correct for the kernel, but the docstring says all are judged "because the first may be another reader's"; no test pins that (`root=/dev/x root=UUID=a` is never tested).
- `mut.sh firstfstype` (remove `break`): survives; it is an equivalent mutant (only duplicates the message).
- Other mutants I tried were killed: noroot (2 fail), initrdonly (3 fail), PARTUUID accepted (6), first-root-only (4), only first fstype name (1).
- The unit tests of the rule (`test_rule_initrd_bypass_problems`, 17 cases) fail on the old code only because `bootfiles.initrd_bypass_problems` does not exist (AttributeError): incidental. The K-10 level tests (`test_ki150_*`, ~30 cases) fail on 750f390 with the real assertion (K-10 status "pass"); 49 failed, 10 passed there (the 10 are the controls). Run: copy the test file into an export of 750f390 (/tmp/ki150-review/old).
- `test_the_genuine_vectors_name_a_root_only_the_initrd_mounts` asserts `seen >= 2` vectors; fine.

## F4 (low): false failures
Every recorded protected boot in tests/vectors passes the rule, and the evidence logs show `root=UUID=` throughout. Installs whose installer wrote `root=/dev/mapper/...` (LVM, some LUKS layouts), `root=PARTUUID=`, or `root=/dev/...` now fail K-10 for good. TGOS's own installer uses UUID, so this is by design, but checks.py's FAIL remediation (checks.py:~784-791) only talks about the initramfs; a user with such a root gets no hint. Also `rootfstype=` naming f2fs/erofs/vfat fails (rule allows only btrfs, xfs, ext4). Worth one sentence in the remediation and in docs/install-and-recovery.md.

## F5 (low/info): stub `initrd=` reader differs from K-10's word rule
efi-stub-helper.c `find_file_option()` (file.c:~92-121 in /tmp/linuxsrc) compares the bytes "initrd=" at ANY offset of LoadOptions (so `xinitrd=\EFI\evil.img` matches), ignores quotes and `--`, and stops at space/newline only. K-10 refuses by parsed word name. It runs only when `image != NULL`, i.e. the PE entry (x86-stub.c:28 `static image = NULL`, set only at 517 inside efi_allocate_bootparams, which the handover entry skips when boot_params is passed, 984-992). GRUB's x86_64 `linux` is handover-only (loader/i386/efi/linux.c:405-412 errors without handover_offset), so it is not reachable on TGOS's path. The stub would also measure such a file into PCR 9 (efi-stub-helper.c:639-642), so K-10 would fail on the extra digest anyway. If TGOS ever boots a kernel through the PE entry, refuse the substring "initrd=" anywhere in the line.

## F6 (info): initrd command and failed reads
loader/i386/efi/linux.c:290-294 writes ramdisk_size/image into boot_params before the read loop (297-310), and the `fail:` path (322-327) frees the memory but does not zero them. A read error would leave the kernel with a pointer to freed memory holding at most the published file's bytes. It cannot be reached through TGOS's files: the TPM verifier makes every file a memory buffer read at open (kern/verifiers.c verified_read memcpy never fails). The attack in the test (`initrd` of a missing file) fails at open (line 270-272), before any params change, so ramdisk_image stays 0.

## Other things I tried that did not break it
- Other root= spellings (PARTUUID=, PARTLABEL=, /dev/..., major:minor, hex, nfs, cifs, ram, mtd, ubi, empty, "root" bare, quoted, later root=): all refused (tests + fuzz).
- `root=UUID=` plus rootfstype tmpfs/ramfs/virtiofs/9p/nfs/empty: refused; with btrfs/xfs/ext4 the kernel skips nodev fs in `mount_nodev_root()` and panics.
- Words after a bare `--` (and the quoted `"--"`): both the kernel and the rule stop there; `parse_args` agrees with the C code.
- `noinitrd`, `rd.*`, `rdinit=`, `init=`: no effect before the mount fails; K-6 lists init/rdinit (cmdline.py:903-904).
- Non-protected boots: K-10 is N/A there (checks.py:~744-748) as before; the fix does not change that.
- Privacy scan of the diff (CLAUDE.md rule 4 regex): no hits. The PARTUUID in the tests also appears in the bootc-image-builder defs, so it is a public sample value.

## Files
- /tmp/ki150-review/REPORT.md (this file)
- /tmp/ki150-review/fuzz_next_arg.py, /tmp/ki150-review/fuzz_next_arg_lib.py, /tmp/ki150-review/test_prop.py (proof tests)
- /tmp/ki150-review/mut.sh (mutation helper), /tmp/ki150-review/old, /tmp/ki150-review/new (exports of 750f390 and a7f949c)
