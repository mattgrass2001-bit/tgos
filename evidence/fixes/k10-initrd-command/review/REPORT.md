# Independent review of the K-10 initrd-command fix (KI-147 / E-245)

Reviewed: /tmp/k10-fix.diff in /tmp/wt-k10 (read-only). Probes: /tmp/k10-review/test_probe.py
(run: `cd /tmp/wt-k10 && PYTHONPATH=src PYTHONDONTWRITEBYTECODE=1 python3 -m pytest -q -s -p no:cacheprovider /tmp/k10-review/test_probe.py`).
Level of every finding: THEORETICAL / UNIT (logs rewritten with the repository's own helpers; no real GRUB was run).

## Findings

| ID | Severity | Summary |
|---|---|---|
| RK-1 | low | `initrd16` / `linux16` are accepted although x86_64 EFI GRUB does not register them (K-10 PASS, verdict `met` on a rewritten log). Not exploitable on its own, but the set is described as "GRUB's commands that load an initrd" |
| RK-2 | low-medium | "plain path" is only "starts with `/` or `(`". Bare `(hd0,gpt3)`, `(hd0,gpt3)+1` (blocklist), `(memdisk)/x`, `(hd0,gpt3)/../x`, `/`, and args containing tab/newline all give K-10 PASS. Content-bound by PCR 9, so none gives the kernel anything but the published bytes; the docstring/problem text ("exactly TGOS's shape", "plain file path") overclaims |
| RK-3 | low (residual, undocumented) | K-10 cannot see whether the single `initrd` command SUCCEEDED. After the files are opened (and measured) `grub_cmd_initrd` can still fail (`kernel_alloc` "can't allocate initrd", short read) and then the kernel boots without an initrd with PCR 9 unchanged. Needs an attacker who can exhaust or fragment EFI memory; not shown. The fix's text says "fails as a whole when one cannot be opened" but the failure window after opening is not mentioned |
| RK-4 | low (accuracy) | newc text claims two different behaviours; on Fedora 45 x86_64 EFI `grub_initrd_init` is not compiled into the registered command, so `newc:x:P` simply fails to open. The docstrings hedge ("upstream's loader ... Fedora's EFI loader ...") but `initrd_command_problem`'s message states the archive behaviour as fact |
| RK-5 | info | Assumption not checkable from /tmp/grub-src: that EVERY executed GRUB command is measured into PCR 8 (script/execute.c and rescue parser are not in the tree). The fix rests on it (one command after kernel_cmdline) |

No critical or high finding: I found no way to get K-10 PASS and `met` for a boot that GRUB could really have produced where the published initrd is measured but the kernel does not get it, other than RK-3.

### RK-1 detail
Makefile.core.def: `i386_pc = loader/i386/pc/linux.c` is the only user of the 16-bit loader. `grub-core_loader_i386_efi_linux.c` registers `linux`, `linuxefi`, `initrd`, `initrdefi` only; `grub-core_loader_efi_linux.c` registers `linux`/`initrd` only under `#if !defined(__i386__) && !defined(__x86_64__)`. Probe `test_case[initrd16...]` and `test_fake_pair_via_linux16`: K-10 PASS and verdict `met` with `initrd16 P` or `linux16 K ...` in place of the real commands. On a real boot `initrd16` is "can't find command", it opens nothing, so P could not be in PCR 9 after the kernel without a second measured command (which the fix refuses). So there is no end-to-end exploit, only a wider-than-needed accept set (`measured.GRUB_KERNEL_LOADS` has the same issue for `linux16`; K-10 on_path rests on `kernel_loads == 1` counting it). Suggest: for K-10 accept only `initrd` and `initrdefi` (TGOS is x86_64 EFI only), keep the others for the anomaly counting.

### RK-2 detail
Probes `SOLE ...` (verdict not_met only because the label-based boot-path consistency notices the PCR 9 label differs; labels are not digest-bound, so a relabelled PCR 9 gives `met`). Any such file must hash to P to match PCR 9, and GRUB reads a verifier-buffered copy, so the kernel gets P. No bypass, but K-10 does not check what its message says. Cheap hardening: require the argument to be in the same directory as the kernel image of the paired `linux` command, or at least `^\(\w+(,\w+)*\)/` or `^/`, reject `..`, whitespace other than the separating space, and a trailing `+N`.

### RK-3 detail
Source: grub-core_loader_i386_efi_linux.c `grub_cmd_initrd`: files opened in a loop (measured at open), then `kernel_alloc` ("can't allocate initrd") and `read()` can fail; on failure `context->initrd_mem` is untouched, so the kernel boots with no initrd. Also true that the earlier-opened files were measured. Since no log event records success, K-10's PASS means "the initrd command asked for the published files", not "the kernel got them". Please say so in the K-10 PASS text / docs/known-issues, or accept it as an assumption.

## Questions asked

### 1. Can K-10 still PASS with the initrd measured but not delivered?
Traced; nothing found beyond RK-3.
- Published initrd must be in PCR 9 after the kernel's PCR 9 event, and nothing else after it (`boot_files_finding`). The kernel is opened only by `linux` (second read fails the "measured N times" test). So the only opener left in PCR 8 between the kernel's PCR 9 event and the end of the log is the single `initrd` command.
- A command between `linux` and `kernel_cmdline` breaks pairing (`kernel_cmdline` must be bodies[i+1]) so K-10 gets `on_path` False / no command line; fails closed.
- A second `linux`: `kernel_loads == 1` is required, 2 is an anomaly and K-10 not on path. If the first paired `linux` is followed by a second one the second is in `after_kernel_commands` (>1) and fails.
- Unknown measurement (digest not equal to label), EV_NO_ACTION, separators: `_pcr8_grammar` drops NO_ACTION and events with the 4-zero-byte separator digest (not extended / not producible by a GRUB command string); other unknowns enter `bodies` as None and count as one command (probe + test exist). Separator-digest probe: extra event dropped, no effect on PASS, harmless (and a log that types a real extension as NO_ACTION breaks replay).
- Empty args, `-x`, `newc:`, `$x`: refused (probes and tests). Tab/newline/NBSP inside an arg: tab/newline pass (RK-2), NBSP fails.
- Menuentry / `boot`: honest entries have no `boot` command (menu code runs it unmeasured); an explicit `boot` after `initrd` fails K-10 (test exists). `initrd` before `linux` fails in GRUB before opening anything (`!context`), so P is not measured.
- Shadowing `initrd`/`linux` with a GRUB `function`: the call and every body command are measured separately, so extra commands appear and the rule fails closed; a body that opens nothing leaves P out of PCR 9. Cannot be run (script engine source absent), see RK-5.
- Quoted args containing spaces: measured with a plain space, so one file `"/a b"` looks like two args; count mismatch fails closed, and conversely tokens=1 implies argc=1.

### 2. Honest boots and other users
- tests/vectors tgos-0.1.8-protected and tgos-dev-protected: PASS and `met` (test_the_genuine_boots_pass_k10_and_are_met, and the wider run: 194 passed, 2 skipped for the four boot-file test files).
- Non-protected boots: `boot_files_check` returns n/a before `boot_files_finding`; `after_kernel_commands` is only recorded. Unchanged.
- `MeasuredBoot.initrd_images` is used in one place, `measured.tgos_boot_path` (label consistency of PCR 9, which feeds K-1 and the boot-path checks at checks.py 948/995/1214). It is now verbatim, so an exotic non-TGOS boot with `initrd newc:NAME:PATH` or a dash argument now gets a boot-path consistency finding where it did not. That is more conservative; plain TGOS/Fedora entries are unaffected. The dashboard only reads K-10's status. No serialisation of MeasuredBoot (no asdict use), so the new field has no side effect.
- `after_kernel_commands` / `initrd_images` default to empty lists; both vectors keep `mb.initrd_images == [P]`.

### 3. Accuracy against /tmp/grub-src
Accurate: "initrd takes no options" (registered with flags 0, no extcmd), "opens every argument and fails as a whole" (`goto fail` on any open failure), "kernel then boots without an initrd" (context->initrd_mem unchanged), "needs the kernel first" (`!context`), "Fedora's EFI loader opens the whole word as a file name" (grub_cmd_initrd has no newc handling; `grub_initrd_init` is only used by the generic efi loader under `#if !i386 && !x86_64`), `grub_initrd_init` newc semantics (loader/linux.c lines ~188-250: component becomes a file NAME inside a newc archive).
Overclaims or gaps:
- "exactly TGOS's shape" / "plain file path" (RK-2).
- "GRUB's commands that load an initrd (the same set...)": includes `initrd16`, which x86_64 EFI does not have (RK-1).
- "GRUB expands variables before it measures a command, so none is left here" and "GRUB measures a command as its words joined by single spaces": not checkable from the supplied source (RK-5).
- "fails as a whole when one cannot be opened": true but not the only failure after measuring (RK-3).
- Test docstring B-1: `newc:x:P` "the kernel never unpacks it as its initrd" is true only for upstream's loader; on the registered Fedora loader the command fails (RK-4).

## Checked and sound
- Both genuine vectors PASS/`met`; dev and 0.1.8 `initrd_images == [P]`.
- B-1, B-2 (before/after, `-`, `--nounzip`), B-3 (plain and relabelled) all fail K-10 and give `not_met`; K-11 does not pass behind a newc-wrapped initrd.
- Empty argument forms (leading/trailing/double space), `None` bodies, `[]`, and a second command of any kind fail closed.
- Count rule one-directional errors: both `<` and `>` fail; `files == 0` with a bare `initrd` fails.
- `on_path False` passes `None` (no comparison) but K-10 then fails anyway on "no kernel on boot path".
- Unbound PCR 4/8/9 still fail K-10 in `boot_files_check`.
- The new tests exercise the real Verifier (`test_b1_through_the_real_verifier`). Full suite (tests/ + bench/tests/, run with -x): no F or E in the output (the double -q hid the summary line).
- Privacy grep from CLAUDE.md on the diff: no hits.
