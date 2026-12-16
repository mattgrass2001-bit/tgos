# Audit part B: K-10's reading of GRUB's commands after the kernel (dev 5d3df91)

Commit: `5d3df917a949c181fdc47731a86a7f98bd501c19` (branch `dev`). Scope: `git diff cd9ac0a 5d3df91 -- src/tgos/policy/`
(PR 142, E-245, KI-147): `measured._initrd_files`, `MeasuredBoot.after_kernel_commands`, `_pcr8_grammar`,
`bootfiles.initrd_command_problem`, `boot_files_finding`, `checks.boot_files_check` (K-10). Worked in a copy
(`/tmp/audit4/part-b/repo`); the read-only checkout was not changed. Nothing was fixed.

Level: UNIT only. The proof tests rewrite the genuine 0.1.8 lab vector (`tests/vectors/tgos-0.1.8-protected`, VIRTUAL) with
the repository's own helpers and judge it with the real `evaluate()` and the real `Verifier` (SimTPM quote, IMA
boot_aggregate seal). `tests/conftest.py` is not loaded, so K-10 reads only the real `data/reference/boot-files.json`.
No GRUB, firmware, kernel or TPM was run. GRUB's behaviour is read from the Fedora 45 sources in `/tmp/grub-src`
(rhboot `fedora-45`: `script/execute.c`, `normal/menu.c`, `kern/verifiers.c`, `kern/file.c`, `commands/tpm.c`,
`commands/efi/tpm.c`, `loader/i386/efi/linux.c`, `loader/i386/linux.c`). Statements about files that are not there
(gfxmenu, the module list of Fedora's signed `grubx64.efi`, the `http` file system) are from memory and marked
**THEORETICAL**.

Proof tests: `/tmp/audit4/part-b/proof-tests/` (`_common.py`, `test_b4_1_unmeasured_reader.py`,
`test_b4_2_unmeasured_devices.py`).
Run: `cd /tmp/audit4/part-b/repo && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider /tmp/audit4/part-b/proof-tests/`
Result on 5d3df91: **8 failed, 4 passed** (`/tmp/audit4/part-b/proof-tests-on-5d3df91.txt`). The 8 failures are the
findings; the 4 passes are controls.

## Findings

| Id | Severity | Where | What | Proof test |
|---|---|---|---|---|
| B4-1 | **critical** (false `met`, and `met_on_virtual_tpm` through the real verifier; THEORETICAL on GRUB's side) | `src/tgos/policy/bootfiles.py:221-245` (`initrd_command_problem`, its premise), `:306` (`boot_files_finding`); `src/tgos/policy/measured.py:818` (`after_kernel_commands`); `src/tgos/policy/checks.py:757` (K-10) | The KI-147 rule assumes that every file GRUB opens after the kernel's command line is opened by a command GRUB measured into PCR 8. GRUB's menu code breaks this: an `initrd` command whose file cannot be opened measures nothing and fails, so the entry does not boot; a submenu's nested menu (or the main menu shown again) is then drawn, and with gfxterm and `theme` set, gfxmenu opens the theme file, which is the published initrd, and GRUB's TPM verifier measures it into PCR 9 without any PCR 8 command. An entry whose body runs no command line (`for x in $nothing; do true; done`) then returns 0 and menu.c's unmeasured implicit `boot` starts the kernel **with no initrd**. PCR 8 after `kernel_cmdline` holds exactly `initrd <path>`, PCR 9 after the kernel exactly the published initrd digest: K-10 passes. In the form a remote attester sends (PCR 9 label, which is not digest-bound, set to the `initrd` path) the log differs from the genuine 0.1.8 log only by PCR 8 commands before `linux`. With an HTTP path for both the initrd and the theme (404 first, the file second) even the firmware's own log passes every check. This is review B-3 (a failing `initrd`, then another reader), with a reader that PCR 8 does not show. | `test_b4_1_unmeasured_reader.py`: `test_b4_1_initrd_that_opened_nothing_then_menu_reads_published_must_not_pass_k10[relabelled, http, firmware-log]` (K-10 `pass` in all three), `test_b4_1_verdict_must_not_be_met[relabelled, http]` (verdict `met`), `test_b4_1_through_the_real_verifier` (K-10 `pass`, verdict `met_on_virtual_tpm`, same as the genuine boot in that harness). Controls pass: the genuine boot is `met`; the attack logs have exactly the shape K-10 asks for; the same reader as a measured `cat` command is refused. |
| B4-2 | low (no verdict change on its own) | `src/tgos/policy/bootfiles.py:211-215` (`PLAIN_PATH_START` and its comment "PCR 9 binds what was read"), `:239` | Any argument starting with `(` is accepted. `kern/verifiers.c` `grub_verifiers_open()` returns files on the `memdisk` and `procfs` devices unverified, so the TPM verifier never measures them. `initrd (proc)/<file>` or `initrd (memdisk)/<file>` loads a file that no PCR records, and the command succeeds. Today every release boots one file and PCR 9 must show the published digest after the kernel, so this needs B4-1's unmeasured reader as well (reached through GRUB's command line: `linux`, `initrd (proc)/x`, Esc back to the menu, theme load, an entry with no measured command). Review RK-2's statement "content-bound by PCR 9" is wrong for these two devices. | `test_b4_2_unmeasured_devices.py`: `test_b4_2_an_initrd_argument_on_an_unmeasured_device_is_refused[(proc)/luks_script, (memdisk)/initrd.img]` (the rule returns no problem). Control passes: a disk path is accepted. |

## B4-1 in detail

### What GRUB does (Fedora 45, rhboot `fedora-45`)

1. **The failing `initrd` measures nothing.** `loader/i386/efi/linux.c` `grub_cmd_initrd()`: `files[i] = grub_file_open
   (argv[i], ...); if (! files[i]) goto fail;`. `kern/file.c` `grub_file_open()` runs the file filters, and with them
   the verifiers, only after the file system has opened the file. A missing file therefore puts nothing into PCR 9.
   `params->ramdisk_image` and `params->ramdisk_size` stay 0 (zeroed in `grub_cmd_linux`), so the kernel gets no initrd.
2. **No boot after a failed last command, then the nested menu.** `normal/menu.c` `grub_menu_execute_entry()`:
   `err = grub_script_execute_new_scope (...)` is the result of the script's last command, and `boot` runs only
   `if (err == GRUB_ERR_NONE && grub_loader_is_loaded ())`. For a submenu entry the nested menu is shown afterwards,
   whatever `err` is (`if (entry->submenu) { if (menu && menu->size) grub_show_menu (menu, 1, auto_boot); ...`).
   `run_menu()` draws it with `menu_init()` whenever `timeout` is not 0. Auto-boot sets `timeout=0` *before* the
   submenu's script runs, so the script's own `set timeout=1` wins. `timeout_style=menu` avoids the countdown branch,
   which skips drawing. Without a submenu the same happens by hand: after a failed entry that was not auto-booted,
   `show_menu()` loops and draws the main menu again.
3. **The unmeasured reader.** `menu.c` `menu_init()`: for an active output terminal with `fullscreen` (gfxterm) and
   the variable `theme` set, it calls `grub_gfxmenu_try_hook()`. gfxmenu (`gfxmenu/gfxmenu.c`,
   `gfxmenu/theme_loader.c`; **not in /tmp/grub-src, THEORETICAL**) opens the theme with `grub_file_open (theme,
   GRUB_FILE_TYPE_THEME)` and, after a failed load, again at every draw (the cached view is NULL). `kern/verifiers.c`:
   shim_lock skips `GRUB_FILE_TYPE_THEME` (from memory, `kern/efi/sb.c`), the TPM verifier (`commands/tpm.c`
   `grub_tpm_verify_init`/`write`) measures the whole file into PCR 9 under its name. No PCR 8 string is measured
   for this, because `grub_verify_string (..., GRUB_VERIFY_COMMAND)` is called only in `script/execute.c`
   `grub_script_execute_cmdline()`. A binary file is no theme: the load fails *after* the measurement, the menu falls
   back to text.
4. **The unmeasured boot.** The nested menu's default entry runs when its timeout ends. Its body
   `for x in $nothing; do true; done` runs no command line (`grub_script_execute_cmdfor()`: no words, no iteration,
   result 0; `for x in ; ...` even returns before expanding, because `grub_script_arglist_to_argv(NULL)` returns 1 and
   `grub_errno` is 0). The entry returns 0, the loader that the earlier `linux` set is still set, and `menu.c` runs
   `grub_command_execute ("boot", 0, 0)`, which measures nothing (the genuine vector shows no `boot` in PCR 8).

The owner's configuration (custom.cfg, which TGOS's grub.cfg sources; `theme` could also come from grubenv, which TGOS's
grub.cfg loads with `load_env`, so `set theme` need not appear in PCR 8 at all):

    terminal_output gfxterm
    submenu "TGOS" {
        set theme=(hd0,gpt3)/boot/ostree/<deployment>/theme.img      # the published initrd, renamed by root on /boot
        set timeout_style=menu
        set timeout=1
        menuentry go { for x in $nothing; do true; done }
        linux (hd0,gpt3)/boot/ostree/<deployment>/vmlinuz-<version> <the protected command line>
        initrd (hd0,gpt3)/boot/ostree/<deployment>/initramfs-<version>.img   # nothing there now
    }

Requirements that are only read from memory (THEORETICAL): `gfxterm`, `gfxmenu` (and for the HTTP form `http` and
`efinet`) are built into Fedora's signed `grubx64.efi`; gfxmenu opens the theme as above; GRUB's parser accepts the
body above. Not run on any GRUB.

### What the policy sees, and the result

PCR 4: the published kernel (shim verified it for `linux`). PCR 8: the commands before `linux` (free for K-10), `linux`,
`kernel_cmdline`, then exactly one `initrd <path>`. PCR 9: the published kernel file once, then exactly the published
initrd's digest (the theme load). PCR 10's boot_aggregate covers all of it, because everything happens before the kernel.

| Form | Log | K-10 | Verdict |
|---|---|---|---|
| `relabelled` | what a remote attester under the owner's control sends: PCR 9's label set to the `initrd` path (not digest-bound). Differs from the genuine 0.1.8 log only by PCR 8 commands before `linux` | pass | `met`; real verifier: `met_on_virtual_tpm` (the genuine boot gives the same in that harness) |
| `http` | the firmware's own log; `initrd` and `theme` name `(http,192.0.2.1)/tgos/initramfs.img`, the owner's server answers 404, then the file | pass | `met` |
| `firmware-log` | the firmware's own log with disk paths: PCR 9's label names the renamed file | pass | `not_met` only through MB-2/K-1's label comparison, which is not digest-bound |

On such a boot no code of the published initrd runs: the kernel mounts `root=` itself and starts the owner's choice of
init. That is what KI-147 was meant to close. It also defeats K-11's premise once a release pins the deployment
(D-115, D-121): the owner's PID 1 can extend the expected PCR 11 sequence itself (as noted for B-1 in the third audit).

The same unmeasured steps also matter for review RK-3 (an `initrd` command that fails after it measured the files,
"can't allocate initrd"). The fix's record and KI-147 say that the kernel then starts without an initrd. By `menu.c` it
does not: the failed last command blocks the implicit `boot`. Some later step has to boot, and step 4 shows that this
step can be unmeasured. So RK-3 does not need a further measured command either. Memory exhaustion would still be
needed; not tried.

### Suggested fix

The rule cannot be made sound from PCR 8 and PCR 9 alone: nothing in them ties a PCR 9 digest to the command that read
the file, and GRUB reads files outside commands. Options, from narrow to structural:

1. **Narrow, testable now:** make K-10 fail when PCR 8 shows that GRUB's menu code could read files, i.e. any
   `terminal_output` command that names `gfxterm`. The genuine TGOS boots have no `terminal_output` command at all
   (both vectors). The Fedora lab vectors run `terminal_output serial`, so a rule that refuses any `terminal_output`
   would hit them and serial consoles. `menu_init()` calls gfxmenu only for a terminal with `fullscreen`, and only
   gfxterm has one (from memory, `term/gfxterm.c`: THEORETICAL). A `terminal_output` inside a function or with a
   variable is measured after expansion, so it cannot hide. Add a decision record (this narrows D-106) and the tests
   above. This closes the gfxmenu reader; it does not prove that no other unmeasured reader exists (none other was
   found: fonts, background images and gettext catalogues are read during measured commands).
2. **Pin the initrd path:** require the `initrd` argument to be the `initramfs-<kernel version>.img` in the same
   directory, on the same device, as the `linux` command's image. With the label comparison this would close the
   `http` form for the local log. It does not close the `relabelled` form, because labels are not digest-bound.
3. **Say what a PASS means:** in KI-147, D-106 and the docstrings of `initrd_command_problem` and `bootfiles`: a PASS
   means that the published files were read after the kernel and that the one script command after the kernel's
   command line was an `initrd` command naming as many files. It does not mean that this command read them. Correct
   "a failed `initrd` command ... after which the kernel starts without an initrd": a later step must boot, and that
   step can be unmeasured.
4. **Structural (longer term):** take evidence from the initrd itself that is sealed before the owner's code can run,
   for example entries of the IMA list (sealed by the boot_aggregate, which TGOS already requires) that only the
   published initramfs produces. Not designed here.

## B4-2 in detail

`/tmp/grub-src/verifiers.c` `grub_verifiers_open()`:

    if (io->device->disk &&
        (io->device->disk->dev->id == GRUB_DISK_DEVICE_MEMDISK_ID
         || io->device->disk->dev->id == GRUB_DISK_DEVICE_PROCFS_ID))
      return io;

The file is returned before any verifier, so the TPM verifier never measures it. `grub_cmd_initrd()` then loads it like
any other file, and the command succeeds. `initrd_command_problem()` accepts `(proc)/x` and `(memdisk)/x` because they
start with `(`, and the comment at `bootfiles.py:211-214` justifies this with "PCR 9 binds what was read" (review RK-2),
which is not true here. Whether Fedora's signed image has a memdisk, and which `(proc)` files it registers (upstream's
cryptodisk registers `luks_script`), was not checked: THEORETICAL.

On its own this changes no verdict today: every release boots one file, and PCR 9 must hold its digest after the kernel.
Combined with B4-1's reader (via GRUB's command line, so that the theme load happens before the implicit `boot`), the
kernel gets the `(proc)`/`(memdisk)` file as its initrd. For a future release with two initrd files,
`initrd <published 1> (proc)/x` plus the reader for file 2 would do the same.

**Suggested fix:** refuse an argument whose device is `proc` or `memdisk`. Better, accept only the device names that
TGOS's entries use (`(hdN,gptM)`, or `/` relative to `$root`), or, with B4-1 option 2, only the deployment's initramfs
path. Correct the RK-2 comment.

## Checked and sound

All UNIT, against 5d3df91 (probes in a scratch script, the GRUB side read in /tmp/grub-src).

- Two `linux` commands, the second after the `initrd`: `kernel_loads == 2`, K-10 is not on the boot path and fails.
- `! initrd <published>` (GRUB's inverted command): the first word is `!`, so the rule refuses it.
- `initrdefi <published>`: accepted, which is right: `loader/i386/efi/linux.c` registers `initrdefi` with the same
  function as `initrd`.
- `initrd16`/`linux16`: `loader/i386/linux.c` registers nothing under `GRUB_MACHINE_EFI`. It only exports
  `*_x86_legacy` aliases, which nothing in the tree calls. So on x86_64 EFI the only `initrd` is the one in
  `i386/efi/linux.c`, which has no `newc:` handling and takes no options. `initrd16` is refused.
- `newc:`, `-x`, `--nounzip`, empty words, no argument: refused (existing tests pass; the Fedora loader opens every word
  as a file).
- `linux` that fails after `kernel_cmdline` was measured (`can't allocate kernel`): `cmd_initrd->data` is set only on
  success, so the `initrd` command fails before it opens anything, PCR 9 has no initrd and K-10 fails.
- A measured string `initrd <published>` that GRUB ran as one quoted word (an unknown command): it opens nothing and
  returns 0, so the implicit `boot` follows at once. PCR 9 has no initrd and K-10 fails. B4-1's reader cannot run in
  between.
- `if`/`while` after the `initrd`: their conditions and bodies are command lines and are measured, so they are refused.
  Only an empty `for` runs unmeasured, and it opens nothing (it is B4-1's boot step, not a reader).
- An unknown (None) PCR 8 measurement after the `initrd`: refused.
- A PCR 8 event with the separator digest after the `initrd` is dropped by `_pcr8_grammar` (K-10 still passes). This is
  harmless: GRUB cannot measure a four-zero-byte string, and an extension after boot breaks the IMA boot_aggregate
  seal.
- The real `initrd` event retyped as EV_NO_ACTION: it leaves PCR 8's replay (unbound), and `after_kernel_commands`
  becomes empty, so K-10 fails.
- A tab or newline in an argument, a block list `(hd0,gpt3)+N`, `..`: accepted, and the content stays bound.
  `grub_verifiers_open()` reads the whole file into a buffer before it measures it, and the loader reads that buffer
  (`verified_read`), so nothing changes between measuring and loading (except on B4-2's devices).
- A quoted argument with a space looks like two arguments, so the count differs and the rule fails closed. With
  one-file releases, one measured token means one argv word.
- Genuine boots: 0.1.8 and `dev` pass. `grub_cmd_linux` measures nothing after `grub_create_loader_cmdline`, so nothing
  can come between `kernel_cmdline` and `initrd`. The implicit `boot` is not measured. No false `not_met` was found.
  An `initramfs-etc` overlay or `early_initrd` adds a second file, which the PCR 9 digests already refused before this
  change.
- Interplay with MB-2/K-1: `after_kernel_commands` is set only for the first paired load. Unpaired command-line-like
  bodies stay MB-2 anomalies, and `on_path` needs `kernel_loads == 1`. The new field is not serialised. K-10 still
  fails on unbound PCR 4/8/9 (RB-12). No invariant in docs/security-invariants.md was found weakened by the diff
  itself.

## Could not confirm

- gfxmenu's theme loading (`gfxmenu.c`, `theme_loader.c`), which modules are built into Fedora's signed `grubx64.efi`
  (`gfxmenu`, `gfxterm`, `http`, `efinet`, `procfs`, a memdisk), that the `http` file system does not cache, and that the
  parser accepts the entry body used: all from memory, not in /tmp/grub-src.
- That no other GRUB code reads files without a PCR 8 command. Only the menu/theme path was found, and the search was
  not exhaustive.
- `script/execute.c` `grub_script_execute_cmdline()` ignores the return value of `grub_verify_string()`. A command whose
  measurement fails still runs, unmeasured. That happens when GRUB cannot allocate the event buffer, or on a TCG2 error
  (GRUB's TPM failure is not fatal by default). A full event log leaves a gap, which the D-107 path refuses. An
  allocation failure needs memory exhaustion. Not shown.
- RK-3 (allocation failure after the files were measured) can now boot without a measured command, through the
  unmeasured step of B4-1. It still needs memory exhaustion, for example many loopback files kept open before `linux`
  (K-10 allows that). Not tried.
- Severity: B4-1 gives a false `met`, so it is critical by the scale. As with B-1/B-2, what it gains today overlaps the
  open R10 gap (`ostree=`/`root=` are not judged, and no release pins the deployment). It becomes the way around K-11
  once an entry pins the deployment. A lab run on Fedora 45's GRUB (gfxterm plus a submenu, as above) would turn the
  GRUB side from THEORETICAL into VIRTUAL.
