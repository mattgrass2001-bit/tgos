# K-10: the published initrd measured, but not given to the kernel (KI-147, E-245)

Level: **UNIT** (a cloud container, Python 3.13, the genuine VIRTUAL boot vectors of 0.1.8 and of `dev`). What GRUB and
the kernel do with the commands below is read from GRUB's source, not run: **THEORETICAL**. No VM and no PC was used.

## The fault

Check K-10 ([D-106](../../../docs/decisions.md#d-106)) passes on a TGOS protected boot when PCR 4 holds a published
kernel and PCR 9 holds, right after it, exactly the published initrd. Since review RB-5 it also counted the files of
GRUB's last `initrd` command (PCR 8), so that a file read by another command does not count. The third audit
([part B](../../audit-2026-12-16/part-b/findings.md)) found that the count read GRUB's command in a way GRUB does not:

- **B-1:** `initrd newc:x:<published initrd>` was counted as the published file. GRUB versions with
  `grub_initrd_init()` (upstream's `grub-core/loader/linux.c`) put the file into an archive as one file named `x`, so its
  `/init` never runs. Fedora 45's x86_64 EFI loader, the one TGOS starts, has no `newc:` support and takes the whole word
  as a file name, which fails (review RK-4), so on TGOS this spelling measures nothing.
- **B-2:** `initrd <published initrd> -x`: the policy dropped every argument that starts with `-` as if it were an option.
  GRUB's `initrd` takes no options: it opens every argument, measuring each file into PCR 9 when it opens it, and fails as
  a whole when one cannot be opened (`grub_cmd_initrd` in `grub-core/loader/i386/efi/linux.c`, branch `fedora-45` of
  rhboot/grub2). The kernel then starts with no initrd at all. An empty word (`initrd <published> ""`) did the same: the
  policy dropped empty words.
- **B-3 (found while fixing):** `initrd (hd0,gpt3)/missing.img`, then `cat <published initrd>`. The failing command
  measures nothing, `cat` measures the published file, and the policy counted the files of the last `initrd` command:
  one. With the PCR 9 event's label (not covered by its digest) renamed to `missing.img`, MB-2 and K-1 passed too.

Before the fix, B-1, both forms of B-2 and the relabelled B-3 gave K-10 `pass` and the verdict `met` on the genuine 0.1.8
vector ([verdicts-before-and-after.txt](verdicts-before-and-after.txt)). On such a boot no code of the published initrd
runs: the kernel mounts `root=` itself and starts the owner's choice of init. Today that overlaps the open R10 gap (the
deployment is not pinned). Once a release pins the deployment ([D-115](../../../docs/decisions.md#d-115), K-11 of
[D-121](../../../docs/decisions.md#d-121)), it would have been the way around the pin.

## The fix

`bootfiles.initrd_command_problem()` judges the GRUB commands measured in PCR 8 after the kernel's command line
(`MeasuredBoot.after_kernel_commands`, new). K-10 now requires TGOS's shape: exactly **one** command there, an `initrd`
or `initrdefi` command (the two that Fedora's x86_64 EFI GRUB registers; review RK-1), whose arguments each start like a
file name (`/` or `(`), as many as the release boots with. Any further command, an unknown measurement, an argument that
starts with anything else (`-x`, `newc:...`, an empty word) or no argument fails K-10. `measured._initrd_files()` keeps
every argument verbatim (no `-` filter, no `newc:` unwrapping), so the boot-path check of PCR 9's labels reads them as
GRUB does.

Why the whole shape and not only "count every argument": B-3 has one correct-looking `initrd` command; only the command
after it shows that the published file was read by something else. TGOS's boot entry runs exactly one command after
`linux` (both vectors: `kernel_cmdline`, then `initrd`; GRUB's menu code runs `boot` without measuring it).

What the rule rests on, read from GRUB's source (rhboot/grub2 `fedora-45`, 4f81722): `grub_script_execute_cmdline()` in
`grub-core/script/execute.c` measures every command of a script, after its variables are expanded, as its words joined by
single spaces, before it runs it. The rescue shell (`grub-core/kern/rescue_parser.c`) runs commands without measuring
them, but normal mode is left for it only through the `normal_exit` command, which is measured, and a further `initrd`
or `linux` there opens files that PCR 9 shows.

## What K-10 still cannot see

- Whether GRUB, after opening and measuring the files, could also allocate memory for them and read them
  (`kernel_alloc` "can't allocate initrd", a short read; review RK-3). A K-10 `pass` means that the one `initrd` command
  asked for the published files. To use this, the owner would have to exhaust the firmware's memory; not tried.
- How much of a file name the arguments are: a block list (`(hd0,gpt3)+1`), `..` or a bare device also start with `(`.
  PCR 9 binds what was read, so the kernel gets the published bytes either way (review RK-2).

## Tests

- [`tests/test_k10_initrd_command.py`](../../../tests/test_k10_initrd_command.py): B-1 (also through the real verifier, and
  K-11 behind it), B-2 (`-x`, `--nounzip`, `-`, before and after the published file), empty words, B-3 (plain and
  relabelled), a further command (`echo`, a second `initrd`, `boot`), an unknown PCR 8 measurement, `initrd16`, the rule
  itself, and the genuine 0.1.8 and `dev` boots as controls. On `dev` at 47f2ac0, before the fix: 30 failed, 3 passed
  (the two genuine boots and the doubled-space case, which the old count already refused;
  [output](tests-on-old-code.txt)).
- Changed: `tests/test_boot_files.py` (RB-5's `cat` case now names the new reason) and `tests/test_bootpath_anchor.py`
  (the parser keeps `newc:` and `-` arguments).
- The auditor's proof tests ([part-b/proof-tests](../../audit-2026-12-16/part-b/proof-tests/)) pass on the fix except two
  lines that assert the old reading of `initrd_images` (the fault's mechanism); without those two lines 8 of 8 pass.
- Planted faults: [tools/planted_faults.py](tools/planted_faults.py) plants 12 faults in a copy of the tree (after a
  control run without a fault, which passes); 12 of 12 caught ([planted-faults.txt](planted-faults.txt)).
- Whole suite after the review's points: 5,819 passed, 66 skipped.

## Review

Independent review RK ([review/REPORT.md](review/REPORT.md), probes in [review/test_probe.py](review/test_probe.py))
found no critical or high point. Taken: RK-1 (`initrd16` is no longer accepted), RK-2 (the texts say "starts like a file
name" instead of "plain path" and "exactly TGOS's shape"), RK-3 (written down above and in KI-147), RK-4 (the `newc:`
texts say which GRUB does what), RK-5 (checked against `script/execute.c` and `kern/rescue_parser.c`, above). Not taken:
RK-1's note that `linux16` is still counted as a kernel load; it opens nothing on x86_64 EFI GRUB, so the kernel's PCR 9
measurement that K-10 requires would be missing.
