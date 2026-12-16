# Review of `wip/audit4-fixes` (5691277) against `dev` (5d3df91)

Reviewer: independent; did not write the fixes. Scope: `git diff 5d3df91 5691277 -- src/` (`policy/measured.py`,
`policy/bootfiles.py`, `policy/checks.py`, `tpm/ekcert.py`, `verifier/service.py`) and the new tests
`tests/test_audit4_boot.py`, `tests/test_audit4_tpm.py`, against the findings in
`evidence/audit-2026-12-16-4/part-a/findings.md` and `part-b/findings.md`.

Level: **UNIT** on the policy's side. The proof tests rewrite the genuine 0.1.8 lab vector
(`tests/vectors/tgos-0.1.8-protected`, VIRTUAL) with the repository's helpers and judge it with the real `evaluate()` and
the real `Verifier` (SimTPM quote, IMA boot_aggregate seal). No GRUB, firmware, kernel or TPM was run. GRUB's behaviour
was read in Fedora 45 GRUB source (rhboot `fedora-45`): `/tmp/grub-src`, `/tmp/grubterm`, and files fetched from
raw.githubusercontent.com into `/tmp/rv-dl` (`kern/rescue_parser.c`, `kern/rescue_reader.c`, `kern/main.c`,
`kern/dl.c`, `kern/env.c`, `kern/err.c`, `kern/file.c`, `kern/disk.c`, `kern/fs.c`, `kern/verifiers.c`,
`kern/lockdown.c`, `kern/efi/sb.c`, `kern/efi/init.c`, `kern/list.c`, `include/grub/verify.h`, `normal/main.c`,
`normal/menu.c`, `normal/menu_entry.c`, `normal/context.c`, `normal/autofs.c`, `commands/terminal.c`,
`commands/loadenv.c`, `commands/tpm.c`, `commands/blscfg.c`, `disk/memdisk.c`, `disk/cryptodisk.c`, `fs/proc.c`,
`gfxmenu/gfxmenu.c`, `gfxmenu/theme_loader.c`, `term/gfxterm.c`, `term/efi/console.c`). Statements that are not in that
source (which modules are built into Fedora's signed `grubx64.efi`, build flags) are from memory and marked
**THEORETICAL**. `/tmp/wt-a4fix` was not changed (`git status` clean, HEAD 5691277). Work was done in `/tmp/rv-a4`.

Proof tests: `/tmp/rv-a4-report/proof-tests/` (`conftest.py`, `test_ra4_1_rescue_mode.py`, `test_ra4_gaps.py`). They
import the repository's test helpers and `tests/test_audit4_boot.py`. `TGOS_REPO` names the checkout (default
`/tmp/rv-a4`). Run from the copy:

    cd /tmp/rv-a4 && PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -p no:cacheprovider /tmp/rv-a4-report/proof-tests/

Results: on 5691277 **10 failed, 8 passed** (`proof-tests-on-5691277.txt`; the 10 failures are RA4-1, the 8 passes are
controls and the RA4-4 gap tests). On 5d3df91 (a copy with the old `src/` and `data/`, `TGOS_REPO=/tmp/rv-old`): 17
failed, 1 passed (`proof-tests-on-5d3df91.txt`). Tools: `/tmp/rv-a4-report/tools/` (`mutate.py` planted faults,
`allcerts.py` key types of every certificate in the repository, `unreadable2.py` cost of an unreadable chain key,
`show_verifier.py` verdicts through the real Verifier, and the output of the author's `planted_faults.py`: 12 of 12
caught).

The branch's own tests: `tests/test_audit4_boot.py` and `tests/test_audit4_tpm.py` pass on 5691277 (50 passed). On
5d3df91 27 fail. The whole suite (`tests/ bench/tests/`, `-x`) passes on 5691277 in this container.

## Findings

| Id | Severity | Where | What | Proof test |
|---|---|---|---|---|
| RA4-1 | **critical** (false `met`; `met_on_virtual_tpm` through the real Verifier; THEORETICAL on GRUB's side only for the build flags and built-in modules named below) | `src/tgos/policy/measured.py:800-803` (the gfxterm rule and its premise); `src/tgos/policy/bootfiles.py:234-247` (`graphical_menu_problem`), `:254-299` (`initrd_command_problem`); `checks.py:756-758` (K-10) | GRUB's **rescue mode** runs commands without measuring them into PCR 8, and the measured command `normal_exit` takes GRUB there. This breaks both premises: "gfxterm is only selected by a measured command" (D-124) and "after the kernel's command line every file is read by a measured command" (KI-147). Form A: `normal_exit`, then at `grub rescue>` `terminal_output gfxterm`, `theme=...`, `normal`; the B4-1 submenu then runs with no word `gfxterm` in PCR 8. Form B (no gfxterm at all): an entry `normal_exit; linux ...; initrd <missing path>`; the failing `initrd` stops menu.c's boot, the raised exit level ends normal mode, and at `grub rescue>` `load_env -f <published initrd>` (PCR 9 only) and `boot` (nothing measured) start the kernel with no initrd. K-10 passes. Verdict `met` for the relabelled forms and for form B over HTTP with the firmware's own log. | `test_ra4_1_rescue_mode.py`: `test_ra4_1a_...[relabelled, firmware-log]`, `test_ra4_1b_...[disk-relabelled, disk-firmware-log, http-firmware-log]` (K-10 `pass`), `test_ra4_1_verdict_must_not_be_met[A-relabelled, B-disk-relabelled, B-http-firmware-log]` (`met`), `test_ra4_1_through_the_real_verifier[A-relabelled, B-http-firmware-log]` (K-10 `pass`, `met_on_virtual_tpm`, the same as the genuine boot in that harness) |
| RA4-2 | low (no verdict change; misleads later work) | `measured.py:800-801`; `bootfiles.py:21-24`, `:236`, `:241-242`; `tests/test_audit4_boot.py:227-228` | Comments and docstrings state the RA4-1 premise as fact: "a variable or a function cannot hide the terminal's name; it can only be set by a measured 'terminal_output' command"; "GRUB's graphical terminal is selected only by a measured command, and its name cannot be hidden"; `theme` set "by a measured command, or from grubenv". `kern/rescue_parser.c` was in the auditor's source set (`/tmp/grub-src/rescue_parser.c`), so "no reader ... that was found in its source" (bootfiles.py:23-24) is weaker than it reads. | (RA4-1's tests) |
| RA4-3 | info | `bootfiles.py:266-269` (`initrd_command_problem` docstring) | "when the last command of an entry fails, menu.c does not boot it; a later step does" is right for `normal/menu.c`, but the **menu editor** (`e`, then Ctrl-X; `normal/menu_entry.c` `run()`, lines 1213-1224) ignores the script's result and boots when `grub_errno` is clear. `script/execute.c` calls `grub_print_error()` after every command, which clears `grub_errno` (`kern/err.c` `grub_error_pop`). So in the editor a failing last `initrd` boots the loaded kernel at once, with no initrd and no further measurement. With RK-3 (an `initrd` that fails after it measured the files) no later step is needed on that path. Still needs memory exhaustion; not shown. | none (source only) |
| RA4-4 | low (test gaps; no fault found in the rule) | `tests/test_audit4_boot.py:262-279` | (a) Six of the B4-2 unit cases (`test_b4_2_an_argument_not_on_the_kernels_device_is_refused[*]` and `test_b4_2_control_the_kernels_device_is_accepted`) fail on 5d3df91 only with `TypeError: unexpected keyword argument 'kernel_image'`, not because the old rule accepted the argument. The docstring says "FAILS on 5d3df91 for each of these"; true, but it shows nothing about the old rule. Only `test_b4_2_k10_refuses_the_published_initrd_named_on_another_device` shows the old K-10 passing. The "control" fails on the old code, so it is not a control there. (b) Two planted faults survive all of the branch's K-10 tests (`test_audit4_boot.py`, `test_k10_initrd_command.py`, `test_boot_files.py`: 125 passed under each): "compare only the disk name" (accepts `(hd0,gpt5)/x` for a kernel on `(hd0,gpt3)`) and "refuse every name without a device" (a false refusal for a kernel and an initrd both on `$root`). No reader is known that the first would let through (see "Checked and sound", fs autoload). | `test_ra4_gaps.py` (pass on 5691277; under `mutate.py disk-only` 5 fail, under `mutate.py refuse-no-device` 1 fails) |
| RA4-5 | info | `src/tgos/cli.py:292-295`; `docs/attestation-protocol.md:275, 303-312` | `subject.ek_pseudonym_bound` (A4-3) is in the signed result, but `tgos verify-result --expect-ek-pseudonym` compares only `ek_pseudonym` and neither prints nor requires the new flag. The protocol document's result schema does not list it. No impersonation follows: a pseudonym of another TPM's key cannot be activated without that TPM. D-124, KI-149 and E-251 are cited in code but not yet in `docs/` or DEVELOPMENT.md (expected on a `wip/` branch). | none |
| RA4-6 | info | `src/tgos/tpm/ekcert.py:629-650` | The allow-list returns "" when `cert.public_key()` raises, so a TPM-supplied certificate with an unreadable key (unknown algorithm OID, explicit EC parameters) still enters the pool. The docstring says "Any other key ... is ignored". Cost measured: 0.0012 ms per failed check with a 12 KB unknown-OID key (`tools/unreadable2.py`), so no CPU effect. Only the wording overclaims. | none |

## RA4-1 in detail

### What GRUB does (Fedora 45, rhboot `fedora-45`, read in source)

1. `normal/main.c` registers `normal_exit` ("Exit from normal mode.") with `grub_register_command()`. It only raises
   `grub_normal_exit_level` and returns `GRUB_ERR_NONE`. `script/execute.c` `grub_script_execute_cmdlist()` does not
   look at the exit level, so the rest of the script still runs. `normal/menu.c` `run_menu()` (line 717) and
   `grub_show_menu()` (line 941) return when the level is raised. `grub_cmdline_run()` breaks at once.
   `grub_enter_normal_mode()` returns to `grub_cmd_normal()`, which returns to `kern/main.c` `grub_main()`:
   `grub_load_normal_mode (); grub_rescue_run ();`.
2. `kern/rescue_reader.c` `grub_rescue_run()` reads lines and calls `kern/rescue_parser.c` `grub_rescue_parse_line()`.
   That function calls `(cmd->func) (cmd, n - 1, &args[1])`, or `grub_env_set()` for `name=value`. It never calls
   `grub_verify_string()`. In the files read, only `script/execute.c` `grub_script_execute_cmdline()` (line 1025)
   measures a command.
3. Rescue mode stalls only if `grub_is_cli_disabled()` (a `--disable-cli` module header in the image) or
   `grub_is_cli_need_auth()`. The second is set by `disk/cryptodisk.c:1149` whenever GRUB unlocks an encrypted disk.
   TGOS's boot unlocks none (no `cryptomount` in the vector's PCR 8).
4. Every command registered with `grub_register_command()` or `grub_register_extcmd()` runs in rescue mode:
   `terminal_output` (`commands/terminal.c:275`), `load_env` (`commands/loadenv.c:379`), `boot`, `initrd`, `normal`.
   Files they open still go through the verifiers (`kern/file.c`), so they are measured into PCR 9 with no PCR 8
   command. `load_env -f F` opens F as `GRUB_FILE_TYPE_LOADENV`. `kern/efi/sb.c` skips that type, and the TPM verifier
   measures the whole file before the envblk parse fails. The genuine 0.1.8 log shows `load_env -f` measuring grubenv
   into PCR 9 (#61), so this reader is in TGOS's GRUB.
5. `normal` from rescue mode (`grub_cmd_normal`, no argument) runs `$fw_path/grub.cfg` again; its commands are measured.

### The two forms

- **Form A (gfxterm hidden).** At the menu, `c`, then `normal_exit` (measured; no word `gfxterm`). At `grub rescue>`:
  `terminal_output gfxterm`, `theme=<the renamed published initrd>`, `normal` (none measured). The configuration runs
  again. The owner's `custom.cfg` holds the B4-1 submenu without `terminal_output gfxterm` and without `set theme`.
  gfxterm is the active fullscreen terminal, so `menu.c` `menu_init()` calls gfxmenu as in B4-1.
  (`gfxmenu/theme_loader.c:746` opens the theme with `grub_file_open (theme_path, GRUB_FILE_TYPE_THEME)`, and
  `gfxmenu/gfxmenu.c` retries while `cached_view` is NULL. This part of B4-1 is now read in source, not THEORETICAL.)
- **Form B (no gfxterm).** The owner's entry, chosen by hand at the menu (an auto-booted entry would run TGOS's
  `fallback` entry, whose commands are measured): `normal_exit; linux <published kernel> <protected line>;
  initrd <a path where nothing is>`. The `initrd` fails before it opens anything (`loader/i386/efi/linux.c`), so menu.c
  does not boot. The raised exit level ends normal mode. At `grub rescue>`: `load_env -f <renamed published initrd>`
  and `boot`. The kernel starts with no initrd. PCR 8 after `kernel_cmdline` holds exactly one command,
  `initrd <path>`. PCR 9 after the kernel holds exactly the published initrd digest.

What the policy sees in form B: one extra PCR 8 command (`normal_exit`) before `linux`. Nothing else differs from the
genuine 0.1.8 log except the PCR 9 label of the last record.

| Form | Log | K-10 | Verdict (local `evaluate`) | Real Verifier |
|---|---|---|---|---|
| A, relabelled | remote attester sets the PCR 9 label (not digest-bound) | pass | `met` | K-10 pass, `met_on_virtual_tpm` |
| A, firmware log | PCR 9 label names the renamed file | pass | `not_met` only by MB-2/K-1's label comparison | not run |
| B, disk, relabelled | as above | pass | `met` | not run |
| B, disk, firmware log | as above | pass | `not_met` only by MB-2/K-1's label comparison | not run |
| B, HTTP, firmware log | kernel and initrd both on `(http,192.0.2.1)`: same device, so the B4-2 rule holds; the server answers the `initrd` with 404 and `load_env -f` with the file | pass | `met` | K-10 pass, `met_on_virtual_tpm` |

The auditor's `http` form of B4-1 is now refused by the same-device rule, because its kernel was on disk
(`test_control_the_http_form_of_b4_1_is_refused_by_the_same_device_rule` passes). Form B shows that the rule does not
help when the kernel is loaded over HTTP too.

THEORETICAL (from memory): that Fedora's signed `grubx64.efi` is built without `--disable-cli`; that `http` and
`efinet` (HTTP form) and `gfxterm`, `gfxmenu` (form A) are built into it. The disk forms of B need neither gfxterm nor
http: only `normal_exit` (in `normal.mod`, which runs on every boot), `load_env` and `boot` (both run on the genuine
boot). Not run on any GRUB.

### Check of the proof tests

A scratch change that refuses the word `normal_exit` as well as `gfxterm` (`{"gfxterm", "normal_exit"} &
set(body.split(" "))` in `measured.py:802`) makes all 18 proof tests and the branch's K-10 tests pass (143 passed). That
scratch change is a test of the tests, not a proposal. No recorded vector contains `normal_exit`.

### Suggested fix

1. Narrow, now: K-10 fails when any PCR 8 command has the word `normal_exit` (as for `gfxterm`). It is the only way
   into rescue mode after normal mode has started that was found (`normal/main.c`: only `grub_cmd_normal_exit` raises
   the exit level). A decision record and the tests above.
2. Narrow, now: K-10 fails when the kernel image or an initrd argument is on a network device (`(http,`, `(tftp,`).
   TGOS never boots that way, and it removes the forms whose firmware log needs no relabelling.
3. Correct the comments of RA4-2. Say that a PASS rests on "no unmeasured command path found", and name rescue mode.
4. Longer term (as audit B4-1 option 4): evidence from the initrd itself, sealed before the owner's code runs.

## Checked and sound

- **Name matching of terminals.** `commands/terminal.c` matches `terminal_output` arguments with `grub_strcmp` (plus the
  `ofconsole` alias for `console`). Autoload entries ending in `*` load a module but select nothing by themselves. Read
  in source.
- **The EFI console registers first.** `kern/efi/init.c:140` calls `grub_console_init()` before anything else;
  `term/efi/console.c` registers the output terminal unconditionally and its output has no `.init`, so it is always
  active first. `include/grub/term.h` `grub_term_register_output` puts every later terminal (gfxterm) on the disabled
  list. Only `serial.c` uses `grub_term_register_output_active` (no `fullscreen`). In the terminal sources read, only
  `term/gfxterm.c:1126` sets `.fullscreen`. Read in source. (Rescue mode is the way around this: RA4-1.)
- **Expansion and quoting.** `execute.c:1007-1025` measures the expanded argv joined by single spaces. A variable,
  function, `eval`, `source` or `configfile` cannot hide `gfxterm` from the word rule in normal mode. A tab or newline
  inside an argument makes `strcmp` fail in `terminal_output` too. A `menuentry`/`submenu` definition whose body names
  gfxterm is not flagged, but running it measures each command.
- **No other reader in normal mode found.** `normal/context.c`: opening and closing a submenu's context runs no variable
  hook. Gettext, keymaps, fonts and background images are read inside measured commands. `menu.c` `menu_init()` calls
  `grub_dl_load ("gfxmenu")`, and `normal/autofs.c` loads filesystem modules on a failed probe, but Fedora 45's
  `kern/dl.c` `grub_dl_load_file()` returns before `grub_file_open()` when Secure Boot is enabled, so neither reads a
  file. Without that early return, the TPM verifier (registered after shim_lock and lockdown, put first by
  `grub_list_push`) would measure a module file before shim_lock refused it.
- **B4-2 device parsing.** `grub_device()` matches GRUB: `kern/file.c` `grub_file_get_device_name()` takes the text up
  to the first `)`, and `kern/disk.c` `find_part_sep()` splits at the first unescaped `,`. `disk/memdisk.c` and
  `fs/proc.c` compare the disk name with `strcmp` ("memdisk", "proc"), so `(MEMDISK)`, `( proc)` or `(memdisk\,x)`
  cannot open those devices. `kern/verifiers.c:95-98` skips only memdisk and procfs disks; network files and loopback
  devices are measured.
- **No false refusal from the same-device rule on genuine entries.** `commands/blscfg.c` writes `($root)` before both
  the `linux` image and every `initrd` (`separate_boot` stays -1 outside grub-emu). TGOS's own entries
  (`src/tgos/bootentries.py:658`) also use `($root)` for both. Every recorded vector passes K-10 as before, and none
  names gfxterm (`test_b4_1_the_genuine_vectors_name_no_graphical_terminal`).
- **`$root` changes between `linux` and `initrd`.** `normal/context.c` restores the parent's `$root` without a hook when
  a submenu closes. But `linux` and the one allowed `initrd` must run in the same script (any other measured command
  between them is refused, and an entry whose last command `linux` succeeds boots at once), so both see the same
  `$root`.
- **A4-1 allow-list.** Every certificate in `data/` (223 EC, 194 RSA), `tests/` (17 RSA) and `evidence/` (2 RSA) passes
  `_slow_key` (`tools/allcerts.py`). DSA, Brainpool, secp256k1, RSA e=3 and RSA 4608 are refused (branch tests).
- **A4-2 order.** `create_session` now checks capacity, sizes, key parsing, the EK and AK rules, the challenge, then
  makes the credential, then walks the chain. After the walk only `_refuse_if_full` can refuse; the per-address check at
  the top bounds that to the requests in flight at once (`MAX_CONNECTIONS_PER_CLIENT`). `TPMParseError` is a
  `ValueError`, so every `make_credential` error becomes a 400; the HTTP handler maps `ValueError`/`TypeError`/`KeyError`
  to 400 as before. No new 500 found.
- **A4-3 flag.** `qn_matches` is computed after the D-107 retry has replaced `qv` with `qv2`; both parse the same quote
  message, so the value is the same either way. `_admit` has verified the quote's signature and nonce before, so the
  attest is authentic. The branch test asserts `True` for the genuine L-1 attempt and `False` for H-1 presented as L-1.
- **Author's planted faults.** `evidence/fixes/audit4/tools/planted_faults.py` on 5691277: control passes, 12 of 12
  faults caught (`tools/planted_faults-author-tool-output.txt`).

## Could not confirm

- That Fedora's signed `grubx64.efi` is built without `--disable-cli` (rescue mode open), and which modules it has
  built in (`gfxterm`, `gfxmenu`, `http`, `efinet`). From memory: THEORETICAL. A lab run on Fedora 45's GRUB with
  `normal_exit` would make RA4-1 VIRTUAL.
- That no other way into rescue mode, or no other unmeasured command path, exists. Only `normal_exit` raises the exit
  level in the files read; the search was not exhaustive.
- Whether the owner's physical PC measures any GRUB command with the word `gfxterm` (a false refusal there). No physical
  PCR 8 log is in the repository; only VIRTUAL vectors were checked.
- Whether a real TPM ever sends a chain certificate with a key the allow-list drops. None in the repository does.
- RA4-3 and RK-3 need GRUB to fail an allocation after it measured the initrd. Not tried.
