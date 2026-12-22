# The fourth audit's fixes: GRUB's unmeasured paths, initrd devices, chain keys, the pseudonym's binding (E-250, E-251)

Level: **UNIT** (a cloud container, Python 3.13). The real policy code and the real verifier run on the genuine 0.1.8 lab
vector (`tests/vectors/tgos-0.1.8-protected`, VIRTUAL), changed event by event; the TPM's key operations are simulated.
No GRUB, TPM, VM or PC was used. What GRUB does was read in Fedora 45's GRUB source (rhboot `fedora-45`); where that
source was not read, the text says THEORETICAL.

## The findings

The [fourth audit](../../audit-2026-12-16-4/README.md) attacked the code that changed since the third (`5d3df91`):

- **B4-1 (critical, THEORETICAL on GRUB's side).** K-10 (E-245, KI-147) relies on a premise: after the kernel's command
  line, GRUB reads a file only inside a command that it measured into PCR 8. GRUB's graphical menu breaks it. With the
  graphical terminal active and the variable `theme` set, `normal/menu.c` `menu_init()` calls gfxmenu, which opens the
  theme file with `grub_file_open()` (`gfxmenu/theme_loader.c:746`), so the TPM verifier measures that file into PCR 9
  with no PCR 8 command. The boot: an `initrd` command whose file is missing (it fails before it measures anything, so
  the entry does not boot), a submenu drawn again with the published initrd as its "theme", and an entry whose body runs
  no command line (`for x in $nothing; do true; done`); `menu.c` then runs its implicit `boot`, which is not measured.
  The kernel starts without an initrd, PCR 8 after the kernel's command line holds exactly `initrd <path>`, PCR 9 after
  the kernel exactly the published digest, and K-10 passed (also through the real verifier).
- **B4-2 (low).** GRUB's verifiers return files on the `memdisk` and `proc` devices unmeasured
  (`kern/verifiers.c`), and K-10 accepted `initrd (proc)/...` and `initrd (memdisk)/...`.
- **A4-1 (low, CPU).** E-246's rule against costly chain keys covered RSA only. A TPM-supplied chain certificate with a
  10,000-bit DSA key cost about 11 ms per check, 0.72 s of CPU per request.
- **A4-2 (low, CPU).** An L-1 area with an even modulus passed the template rule, got the whole chain walk, and only
  then `make_credential` failed, with no session created, so the per-address session limit never counted it.
- **A4-3 (low).** The L-1 rule checks the area the client sends; only the quote's qualifiedSigner ties those bytes to the
  TPM's key. The high-range key H-1 has L-1's name algorithm and symmetric key, so one TPM's H-1 modulus in an L-1-shaped
  area is activated by the TPM's H-1 key. In `report` mode (the `Verifier` class's default, for harnesses) that gave
  `met`, physical trust and a second pseudonym. `tgos verifier` enforces the check and refused it, but D-123 and the
  protocol stated "one TPM, one pseudonym" without that condition.

## The fix

- **B4-1 (E-250, [D-124](../../../docs/decisions.md#d-124)):** `measured.py` records every PCR 8 command that has the word
  `gfxterm` (`MeasuredBoot.unmeasured_paths`), and K-10 fails when there is one (`bootfiles.unmeasured_path_problem()`).
  In normal mode GRUB measures a command after it has expanded the words (`script/execute.c`), so a variable, a function
  or `eval` cannot hide the word. `gfxterm` is the only terminal with a full-screen menu (`term/gfxterm.c` is the only
  terminal source read that sets `.fullscreen`), the EFI console registers first (`kern/efi/init.c`), so a later terminal
  starts disabled (`include/grub/term.h`), and `terminal_output` matches names with `strcmp` (`commands/terminal.c`).
  TGOS's grub.cfg never selects it; no recorded vector names it.
- **RA4-1 (E-250, D-124), found by the review below:** K-10 also fails on the word `normal_exit`, the one command that
  ends normal mode (`normal/main.c`), after which GRUB runs rescue mode, whose parser measures nothing
  (`kern/rescue_parser.c`). K-10 also refuses a kernel or an initrd file on a network device (`http`, `https`, `tftp`,
  `pxe`): a server can answer each read differently, and TGOS never boots from a network.
- **B4-2 (E-250):** an `initrd` argument on `memdisk` or `proc` is refused, and every argument must be on the device of
  the kernel image that the paired `linux` command opened (`bootfiles.initrd_command_problem(kernel_image=...)`). GRUB's
  BLS entries write `($root)` before both (`commands/blscfg.c`), and so does TGOS's own entry
  (`src/tgos/bootentries.py`).
- **A4-1 (E-251):** `ekcert._slow_key` is an allow-list: a TPM-supplied chain certificate enters the pool only with an
  RSA key (exponent 65537, at most 4096 bits) or an EC key on P-256, P-384 or P-521, the key types of every CA in
  `data/tpm-roots`. A key the library cannot read is left to the walk, whose check of it fails at once (about 1 µs,
  review RA4-6).
- **A4-2 (E-251):** `create_session` makes the credential before the chain walk; a key that cannot take it is refused
  (HTTP 400) before any signature check.
- **A4-3 (E-251):** the result's `subject` has `ek_pseudonym_bound`, true when the quote's qualifiedSigner names the AK
  under the EK the client presented. `tgos verify-result` says so when it is false (review RA4-5); its exit code does not
  change, because the key behind such a pseudonym is still in the attesting TPM (it activated the credential): the flag
  warns that the same TPM can have another pseudonym. D-123, the protocol and INV-09 now say that one pseudonym per TPM
  needs the qualifiedSigner check, which `tgos verifier` enforces by default.

## Evidence

- New tests: [tests/test_audit4_boot.py](../../../tests/test_audit4_boot.py) (62) and
  [tests/test_audit4_tpm.py](../../../tests/test_audit4_tpm.py) (21), the auditors' and the reviewer's proof tests ported
  with their controls. On the code before (`5d3df91`, `src/` and `data/` from `git archive`): 56 fail, 27 pass
  ([output](tests-on-old-code.txt)). The 27 are controls (the genuine boot, other terminals and words, the stored key
  types, the walk's genuine shapes, H-1 refused in `enforce` mode) and the two RSA cases that E-246 already covered. Two
  of the 51 are pins of the new rule that cannot run on the old API (`test_b4_2_control_both_on_root...`,
  `test_b4_2_another_partition_of_the_kernels_disk_is_refused`); the device cases that show the old K-10 passing are
  the end-to-end `test_b4_2_k10_refuses_the_published_initrd_named_on_another_device[*]` (review RA4-4).
- Planted faults: 19 of 19 caught, the control passes ([tool](tools/planted_faults.py), [output](planted-faults.txt)):
  each word, the word read in any position, the problem not judged or not passed to K-10, each device rule, the
  partition split, `pxe:`, a comparison of the disk name only, each key-type rule, the credential after the walk, the
  flag always true, and `verify-result` silent about it. Two of them (network devices, `pxe:`) were missed by a first
  run, before the end-to-end network test existed.
- Whole suite after the fix: 6167 passed, 66 skipped.

## Review

An independent reviewer attacked the first version of these fixes (`5691277`): [report](review/review.md),
[proof tests](review/proof-tests/) (on `5691277` 10 failed and 8 passed, [output](review/proof-tests-on-5691277.txt)).

| Id | Severity | What | Done |
|---|---|---|---|
| RA4-1 | critical (a false `met`; THEORETICAL on GRUB's side only for the build flags and built-in modules) | GRUB's rescue mode runs commands unmeasured, reached by the measured `normal_exit`. Form A: select `gfxterm` and set `theme` there, then `normal`; B4-1 then works with no `gfxterm` in PCR 8. Form B, no menu at all: an entry `normal_exit; linux ...; initrd <missing>`, then in rescue mode `load_env -f <published initrd>` (PCR 9 only) and `boot`. Over HTTP (kernel and initrd on the owner's server) the firmware's own log needs no relabelling. | Fixed: K-10 refuses `normal_exit` and network devices; the reviewer's tests are in `tests/test_audit4_boot.py` |
| RA4-2 | low | Comments stated "gfxterm can only be selected by a measured command" as fact. | Corrected: true in normal mode only; the rule rests on the two unmeasured paths found, not on a proof that no other exists ([KI-149](../../../docs/known-issues.md)) |
| RA4-3 | info | GRUB's menu editor (`normal/menu_entry.c`, Ctrl-X) boots even when the last command failed. With RK-3 (an `initrd` that fails after it measured its files) no later step is needed. | Written into `initrd_command_problem`'s text and KI-147; still needs an allocation to fail, not shown |
| RA4-4 | low | Six B4-2 unit tests failed on the old code only by `TypeError`; two planted faults (compare only the disk name; refuse names on `$root`) survived. | End-to-end device tests replace them; the reviewer's gap tests are in; both faults are in the planted-fault list |
| RA4-5 | info | `verify-result` ignored `ek_pseudonym_bound`; the protocol did not list it. | `verify-result` names it; the protocol lists it |
| RA4-6 | info | `_slow_key` left unreadable keys in while its text said every other key is ignored. | Text corrected (cost about 1 µs per check) |

The reviewer also checked and found sound: the device-name parsing against GRUB's (`kern/file.c`, `kern/disk.c`); no
false refusal from the device rule on the recorded vectors; every certificate in the repository passes the allow-list;
the A4-2 order; `ek_pseudonym_bound` in the D-107 retry path; no new HTTP 500.

## Not shown

- Any of this on GRUB itself. That Fedora's signed `grubx64.efi` keeps rescue mode open (no `--disable-cli`) and has
  `gfxterm`, `gfxmenu`, `http` and `efinet` built in is from memory (THEORETICAL). A lab case on Fedora 45's GRUB would
  make B4-1 and RA4-1 VIRTUAL. *Later:* E-252 ([lab record](lab/README.md), VIRTUAL): `gfxterm` is built in and works, and
  `normal_exit` opens rescue mode; the reads themselves (a theme, `load_env -f`) were not run.
- That no other way exists for GRUB to read a file, or to run a command, without a PCR 8 measurement. Two were found;
  the search of GRUB's source was not exhaustive (KI-149).
- A real PC's PCR 8 list: none is recorded, so a false refusal of a PC whose GRUB configuration selects `gfxterm` (for
  example in its `console.cfg` or `custom.cfg`) is possible and **[UNTESTED]**.
