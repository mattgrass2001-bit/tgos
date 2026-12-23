# base: the independent test's findings, fixed

Part **base** of 0.1.8, 2026-12-15. The findings are those of [prover/PROVER.md](prover/PROVER.md). Branch `local/fix-base`, on top of `edd09dc`.

Everything here is **UNIT**: a cloud container (Ubuntu 24.04, root, no KVM, no TPM), Python 3.14.6, pytest 9.2.0, skopeo 1.13.3, and the real `udevadm`,
`systemd-udevd` and `systemd-tmpfiles` of systemd 255 (255.4-1ubuntu8.19) on real device nodes. No VM ran, no real hardware was touched, no image was built,
nothing ran on GitHub, and the base itself could not be downloaded here.

| Finding | Severity | State | Commits |
|---|---|---|---|
| F1. `udev-check.py` passes rules that open `/dev/uhid` and input devices; the record overclaims | high | **Fixed** (UNIT) | `7133320`, `13638ac`, `f00532c`, `d5ef5d7` |
| F2. `rollback-check.py` misses simple ways to take a protected word away | medium | **Fixed** for the six forms; the general case **left open** (KI text below) | `53c849c` |
| F3. `udev-check.py` runs before the packaging hooks | low | **Fixed** (UNIT) | `d38684a` |
| F4. A signature test asserts skopeo's wording | low | **Fixed** (UNIT) | `69cd7bc` |

Test runs: [fixes/tests-on-old.txt](fixes/tests-on-old.txt) (the final tests on the code of `edd09dc`: 75 failed, 137 passed),
[fixes/tests-on-new.txt](fixes/tests-on-new.txt) (212 passed), and [fixes/tests-on-each-step.txt](fixes/tests-on-each-step.txt) (the final tests on the code
of every commit: 75, 27, 18, 17, 17, 13, 7, 0 failed). The whole unit suite on `d5ef5d7`: 2055 passed, 9 skipped
([fixes/whole-suite.txt](fixes/whole-suite.txt)). The scripts are in [fixes/tools/](fixes/tools).

## F1 (high): fixed

**What changed** in [image/build/udev-check.py](../../../../image/build/udev-check.py) (line numbers of `d5ef5d7`). The test's fix items 1 to 7:

1. Patterns are matched with the C library's `fnmatch()` through `ctypes`, with `FNM_CASEFOLD` for `i"..."` (lines 47-60). `[[:alpha:]]` and
   `[[:digit:]]` now work as in udev.
2. Every `OWNER` and `GROUP` other than `root` or `0` gives a listed node away (`gives_away()`, lines 348-366). udev makes the mode 0660 when a group is
   given without a mode.
3. Every `RUN`, `PROGRAM` and `IMPORT{program}` for a listed node counts, and so does a unit or a command started later through `ENV{SYSTEMD_WANTS}` or
   `ENV{REMOVE_CMD}` (`LATER`, `runs_as_root()`, lines 369-374). A hardware database that sets one of those stops the build too (line 388).
4. `static_node=` is read as `/dev/` plus the name; a value with `.`, `..`, an empty part, `char/`, `block/` or `by-*/` stops the build as "a static node
   that this check does not follow" (lines 261-272, 319, 393).
5. tmpfiles: paths are cleaned as `path_simplify()` does, braces are expanded, specifiers count as `*` (lines 275-289); `Z` and `A` on a folder above a node
   cover it; the user and group fields count (`tmpfiles_opens()`, `tmpfiles_covers()`, lines 291-304).
6. `picks()` and `narrow()` (lines 226-258): an alternative that fits the empty string, begins with a wildcard, fits an ordinary keyboard's or mouse's
   value, or fits HID devices of any maker on one bus does not name certain products. An `ENV{}` condition that holds without the property never picks.
7. `files()` (lines 105-129): only a link to `/dev/null` or an empty file hides a file of the same name in a later folder, as systemd 262 does; a folder or
   a broken link there is skipped.

Three more forms came up while fixing it; each was a miss of the real udev 255 or systemd-tmpfiles 255 here:

- `13638ac`: a value written `e"..."` is read with C escapes by udev, so `KERNEL==e"uh\x69d", MODE="0666"` made `/dev/uhid` 0666, and the check passed it.
  Now such values are unescaped (`unescape()`, lines 150-164), and the prefixes `ei` and `ie` are read (line 41). systemd 262.2's `udev_rule_parse_value`
  was read for this (`src/udev/udev-rules.c`), not run. ([fixes/escaped-values.txt](fixes/escaped-values.txt))
- `f00532c`: `ENV{ID_FOO}=="1"` counted as a condition for certain products even when an earlier rule set `ID_FOO=1` for every input device; the real udev
  then tagged all three event nodes with `uaccess`. Now a property that an earlier rule, `IMPORT{cmdline}`, `IMPORT{file}`, or a hardware database entry
  without a maker's number gives to every such device picks only by a value that names products (`hwdb_wide()`, lines 175-189; `picks()`; lines 329-342).
  ([fixes/broad-properties.txt](fixes/broad-properties.txt))
- `d5ef5d7`: a node is opened by its number, not its name. `c /dev/myuhid 0666 - - - 10:239` made a second `/dev/uhid` with mode 0666, and
  `C /run/u 0666 - - - /dev/uhid` copied it with its number; the check passed both. Now every `c` or `b` line that others may open (0644 without a mode)
  and every `C` line that copies a listed node or a folder above one stops the build (lines 401-406). ([fixes/device-nodes.txt](fixes/device-nodes.txt))

`KNOWN` grew from 15 to 21 entries (lines 425-460). The six new ones are rules that the stricter check stops at in systemd 262.2's own files and in the
wheel package: `50-udev-default.rules` (`GROUP="input"` for all input devices; `RUN+="$env{REMOVE_CMD}"`), `60-fido-id.rules` (`IMPORT{program}="fido_id"`
on hidraw), two lines of `99-systemd.rules` (`SYSTEMD_WANTS` for smart-card readers and machine tags), and `70-logitech-trueforce.rules` (`GROUP="input"`
and `uaccess` for the event nodes of eight Logitech wheels). Each has its reason beside it. Their text is quoted from systemd's source at `v262.2` and from
[wheel-package.txt](wheel-package.txt), not from the base.

**Tests** in [tests/test_base_checks.py](../../../../tests/test_base_checks.py):

- `test_every_line_of_the_prover_stops_the_build` (line 401): every line of the tester's case files ([prover/cases/](prover/cases)), 52 in all (A17 stands twice), stops the
  build, and the finding names only the case's file. The controls C1 to C7 stay refused.
- `test_a_rule_that_gives_input_away_stops_the_build` (line 314): the test's table rows as single rules, the `e"..."`, `i"..."`, `ei"..."` and `ie"..."`
  values, and the three ways a property comes to every device.
- `test_a_tmpfiles_line_that_makes_or_copies_a_device_node_stops_the_build` (line 498), `test_a_property_that_the_hardware_database_gives_to_every_device_picks_nobody`
  (line 515), `test_a_hardware_database_that_sets_a_command_stops_the_build` (line 523), `test_only_a_mask_hides_a_rule_file` (line 445).
- What must keep passing: `test_a_harmless_rule_does_not_stop_the_build` (line 364; the five real `/dev/uinput` lines of Steam Input and the wheel package
  with `uaccess` or `static_node`, Steam's `KERNELS=="*28DE:*"` rule, a vendor's `uaccess` rule, systemd's joystick rule, a property set for one maker),
  `test_tmpfiles_lines_for_other_devices_and_folders_pass` (line 459; systemd 262.2's `/dev` lines, TGOS's dashboard, kmod's static nodes),
  `test_what_the_record_shows_of_the_base_still_passes` (line 434; TGOS's `71-logi-ffb-uhid.rules` passes, the base's own file stops at line 6 and only
  there), `test_every_rule_that_was_read_is_named_as_it_stands_there` (line 534; 21 entries).

On the code of `edd09dc` 75 of the final 212 tests fail; on the code of each F1 commit before the last, the tests of the later follow-ups fail
([fixes/tests-on-each-step.txt](fixes/tests-on-each-step.txt)).

**Repeated experiment** (UNIT, the tester's harness [prover/harness/runcases.sh](prover/harness/runcases.sh) with its paths pointed at a copy, real udev 255
and systemd-tmpfiles 255 on real nodes): [fixes/harness-cases.txt](fixes/harness-cases.txt), logs in [fixes/harness-cases/](fixes/harness-cases).

| udev-check.py | the test's 52 lines | missed: the real program acted, the check passed |
|---|---|---|
| `edd09dc` (before) | 17 refused, 35 passed | 34 |
| `7133320` (the test's items) | 52 refused | 0 |
| `d5ef5d7` (final), with E1-E5 and B1-B2 | 52 refused, and E1-E5, B1 refused | 0 (B2 is a control: one maker's device, allowed by design) |

The test counts 30 forms that opened a node; the 34 here also count `S4` (`chgrp` without a mode change), `A4` (a `RUN` that `udevadm test` lists
without running) and two lines that only tagged or ran a program. `T7` (`z /dev/input/../uhid`) passed the old check too, but the real systemd-tmpfiles
refuses that path; the new check stops it.

**The base.** The record does not list the base's rule files, and the base cannot be downloaded here. What could be had was put in one folder
([fixes/tools/base-like-root.py](fixes/tools/base-like-root.py)): systemd v262.2's own rules (45 files), hardware database (37) and tmpfiles.d (25)
from systemd's repository, the wheel package's files as [wheel-package.txt](wheel-package.txt) shows them, the five `/dev/uinput` lines, every rule that
`KNOWN` of `edd09dc` quotes, and TGOS's `71-logi-ffb-uhid.rules`. The old check passes that folder; the final one passes it with the 21 entries, and stops at
exactly `71-logi-ffb-uhid.rules:6` when the base's own file is put in ([fixes/udev-check-base-like.txt](fixes/udev-check-base-like.txt)). It takes under
a second. Without the six new entries it stops at those six rules.

**Not shown:**

- No VM, no real hardware, no udev 262: the cases ran with udev 255. udev 255 has no `i` prefix (systemd 257 brought it), so E3 to E5 show only that the
  check refuses them.
- The random comparison of the record ([udev-compared.txt](udev-compared.txt), 10,000 sets with udev 262 in a VM) was not repeated, and
  [tools/udev-fuzz.py](tools/udev-fuzz.py) was not widened (fix item 8): the comparison needs udev 262 in a VM, and this machine has neither. The 59 udev and
  6 tmpfiles lines of the harness were written by hand.
- Bazzite's other rules, hardware database and tmpfiles lines, and Fedora's changes to systemd's files, were not judged. **The first real build of a later
  version is where a false stop would show**: a rule of Bazzite or of a package with `GROUP`, `OWNER`, `RUN`, `PROGRAM` or `IMPORT{program}` on an input,
  hidraw or misc node, a `uaccess` rule whose condition now counts as all products, a `c`, `b` or `C` line in tmpfiles.d, or a Fedora text of the six new
  `KNOWN` rules that differs from systemd's. Each would stop the build with the file and line, and a person reads it and adds it to `KNOWN` or replaces it.
- Still not modelled, and so not stopped when it matters: what an `IMPORT{program}` prints (such a rule is a stop itself unless it is in `KNOWN`, as
  `fido_id` is), a static node named through a link that `SYMLINK+=` makes (any name that is not a plain `/dev` path is a stop), and how udev reads a value
  with `\` in a pattern without `*?[` (udev compares it as plain text; the check matches it with `fnmatch`, which can only find more).

## F2 (medium): fixed for the six forms; the general case left open

**What changed** in [image/build/rollback-check.py](../../../../image/build/rollback-check.py) (`53c849c`):

- `SCAN` (lines 32-33) also holds `usr/lib/systemd` (system and user units, generators), `etc/systemd`, `etc/xdg/autostart`, `etc/profile.d`,
  `usr/lib/kernel/install.d` and every `site-packages` of Python 3. Before, a unit or a Python module outside `tuned` was not read.
- `followed()` (lines 133-155) reads what a read file starts: a just file that a recipe imports (`import`, `import?`, `mod`, line 35), a script that it
  runs with `bash`, `sh`, `zsh`, `dash`, `source`, `.`, `python` or `perl` (line 37), and a script that it calls by its whole path under `/usr`, `/etc` or
  `/opt` (line 36; only a file that starts with `#!` or ends in `.sh`, `.py` or `.just`). An imported just file is read as recipes.
- `unprotects()` (lines 98-121): an option whose name is put together while it runs (`--$OP`, `--${OP}`, `` --`...` ``, line 56) counts as a hit in
  a command with `kargs` or `grubby`.
- The docstring says what is not read: compiled programs, and a script that is started by a name that is put together or by a path relative to somewhere
  else. The verdict comes from the measured command line and the running kernel, not from this check, which is a guard for the build.

**Tests:** `test_other_places_that_take_protected_parameters_away_stop_the_build` (line 629): the test's six forms (a recipe that runs
`bash /usr/share/bazzite/unset.sh`, `--$OP=lockdown=integrity`, an `import` of a file outside the searched folders, a unit in `/etc/systemd/system`, a
user unit, a Python module in `site-packages`), and three more (a relative `import?`, an autostart entry, a rebase in a called script). All nine fail on
the code before (`7133320`) and pass now. `test_only_what_runs_is_followed` (line 639): a path in a comment, a word in a text file and a file that is only
named are not followed.

**Repeated experiment:** the tester's [prover/ptests/test_prover_rollback.py](prover/ptests/test_prover_rollback.py) on the new code: 7 of 7 pass; before,
6 failed and 1 passed ([fixes/rollback-attacks.txt](fixes/rollback-attacks.txt)). TGOS's own image folder passes
([fixes/build-order.txt](fixes/build-order.txt)). A guess at false stops: every text file of the new folders in this container and in two Python
standard libraries, about 4,800 files, gives no hit ([fixes/scan-other-trees.txt](fixes/scan-other-trees.txt)).

**Why the general case is left open:** the test's proposed fix was to search every text file under `usr/` and `etc/` except documentation. That could not be
tried on the base, which cannot be downloaded here. In a whole image it reads many files that never run (completions, examples, data), so its false stops
at the next build are unknown. The finding is medium: a miss does not give a false `met`, because the verdict reads the measured command line. The KI text
is under "Proposed texts".

**Not shown:** the new folders on the real base. Bazzite's own units, Python packages and scripts there are read for the first time at the next build;
a false stop would show there, with the file's name.

## F3 (low): fixed

**What changed:** [image/build/build.sh](../../../../image/build/build.sh) lines 97-103 (`d38684a`): `rollback-check.py` and `udev-check.py` run in a
new step 7b, after the packaging hooks of step 7 and before the self-checks of step 8. Before, they ran in step 6b, so a udev rule, a tmpfiles.d line or a
unit that a TGOS package installs was never judged. `bash -n` passes.

**Test:** `test_the_file_of_the_base_is_replaced_and_keeps_its_other_rule` (line 547) asserts the order: TGOS's files, the packaging hooks and their
`done`, `rollback-check.py`, `udev-check.py`, step 8, and each check once. It fails on the `build.sh` before and passes now
([fixes/tests-on-each-step.txt](fixes/tests-on-each-step.txt): `53c849c` 18 failed, `d38684a` 17).

**Repeated experiment:** both checks, old and new, on a folder with the test's stand-in for Bazzite, TGOS's files, its Python package and what the
dashboard's hook installs ([fixes/tools/tgos-root.py](fixes/tools/tgos-root.py)): all pass, the dashboard's units and its `tmpfiles.d` file included
([fixes/build-order.txt](fixes/build-order.txt)).

**Not shown:** a real build with the new order.

## F4 (low): fixed

**What changed:** [tests/test_base_checks.py](../../../../tests/test_base_checks.py) lines 133-147 (`69cd7bc`). For the cases that skopeo itself
refuses, the test no longer looks for skopeo's words. It checks the refusal: exit status 1, `lab/bases.sh`'s own message, and no image in the storage. Its
own messages are still checked word for word. The code under test, `lab/bases.sh`, is unchanged.

**Test runs** with skopeo 1.13.3 ([fixes/signature-tests-skopeo113.txt](fixes/signature-tests-skopeo113.txt)): the old test file 1 failed (the `aurora`
case: skopeo 1.13 says `Signature for identity ghcr.io/ublue-os/aurora is not accepted`), 9 passed; the new one 10 passed.

**Not shown:** a newer skopeo (only 1.13.3 is here).

## Security invariants

No invariant in [docs/security-invariants.md](../../../../docs/security-invariants.md) names these build checks. Both checks only became stricter: every
change makes them stop more, never less, except where a test shows that a harmless rule (a vendor's `uaccess` rule, Steam Input's `/dev/uinput`) still
passes as before. The verdict code in `src/tgos` was not changed.

## Proposed texts

To be pasted. Links are written as they must stand in the target file, so they are in code blocks here.

### docs/known-issues.md, "Defects in TGOS" (final numbers, 2026-12-15: KI-48 and KI-49)

```markdown
| KI-48 | `image/build/rollback-check.py` reads only the folders in `SCAN` and what their files start by a whole path (imports, `bash PATH`, a called script). A script elsewhere that is started by a name put together while it runs, or by a relative path, and every compiled program, are not read. | Builds of 0.1.8 and later | A later base could bring a way to take a protected parameter away, such as `lockdown=integrity`, without the build stopping. The verdict still reads the measured command line, so it does not give a false `met`; the PC would leave Protected Gaming Mode without TGOS's way back being offered. Fix: search every text file under `usr/` and `etc/` except documentation, after a build has shown how many false stops that gives. | Open; the six forms of the 0.1.8 independent test (F2) are fixed on `local/fix-base`, UNIT |
| KI-49 | `image/build/udev-check.py` is a model of udev and systemd-tmpfiles, not the programs. Since the 0.1.8 independent test (F1) it was compared with the real udev 255 and systemd-tmpfiles 255 only on 59 udev and 6 tmpfiles lines written by hand; the random comparison with udev 262 (`tools/udev-fuzz.py`) writes few forms and was not repeated. It does not model what an `IMPORT{program}` prints. | Builds of 0.1.8 and later | A rule form that the model reads wrongly could open an input device without the build stopping; nothing at run time looks at `/dev/uhid` or the input nodes. Fix: widen `tools/udev-fuzz.py` (classes, static node paths, braces, owner and group, programs, `e"..."` values, properties for every device, tmpfiles `c` and `C` lines) and run it against udev 262 in a VM. | Open |
```

### HANDOFF-0.1.8.md

Section 2, row "base", column "Proven": replace "`udev-check.py` missed nothing against the real udev 262 in 10,000 random rule sets" with

```markdown
`udev-check.py` missed nothing against the real udev 262 among the 10,000 random rule sets that its generator writes; the independent test found 30 other lines that the real udev 255 and systemd-tmpfiles acted on and the check passed (fixed, UNIT: [FIXES.md](evidence/fixes/real-pc/base/FIXES.md))
```

Section 3, "base": after the list of lines that were not flagged, add

```markdown
  Fixed on `local/fix-base`, UNIT: all 52 lines stop the build ([FIXES.md](evidence/fixes/real-pc/base/FIXES.md)).
```

### docs/status.md

The table of 0.1.8, row "base", column "Prover":

```markdown
needs_fixes: F1 (high), F3 and F4 (low) fixed; F2 (medium) fixed for the six forms, the rest open as KI-48; all UNIT ([FIXES.md](../evidence/fixes/real-pc/base/FIXES.md))
```

### evidence/fixes/real-pc/base/REPORT.md, "Proposed DEVELOPMENT.md row"

REPORT.md stays as it was written. When its row goes into DEVELOPMENT.md, narrow two points:

- (3): "15 rules of today's base were read and are allowed" becomes "15 rules of today's base were read and are allowed (21 after the fixes for the test's findings)";
  "Against the real udev 262 it missed nothing in 10,000 random sets of rules" becomes "Against the real udev 262 it missed nothing in 10,000 random sets
  of rules that its generator writes; an independent tester then found 30 other lines that it passed (fixed, UNIT, E-078)".
- (4): "`rollback-check.py` stops a base in which any recipe, program or TuneD profile may take a protected word away" becomes "`rollback-check.py`
  stops a base in which a recipe, a script in its folders or one that a recipe starts, a unit or a TuneD profile may take a protected word away; compiled
  programs are not read (KI-48)".

### DEVELOPMENT.md section 4, proposed row

```markdown
| E-078 | 2026-12-15 | **base: the test's findings fixed (UNIT).** `local/fix-base` on `edd09dc`, in a container with the real udev, systemd-udevd and systemd-tmpfiles 255 ([fixes](evidence/fixes/real-pc/base/FIXES.md)). F1: `udev-check.py` now matches with the C `fnmatch`, counts owner, group, every program and unit, reads static nodes, tmpfiles paths, braces and `Z` on folders, picks products only by narrow values, and lists files as systemd 262; also `e"..."` values, properties that every device gets, and tmpfiles lines that make or copy device nodes. F2: `rollback-check.py` reads units, user units, Python, imports and called scripts. F3: both checks run after the packaging hooks. F4: the signature test checks the refusal, not skopeo's words | **Fixed.** All 52 lines of the tester and 7 more stop the build; before, 34 lines that the real programs acted on passed ([log](evidence/fixes/real-pc/base/fixes/harness-cases.txt)). The tester's rollback cases: 7 of 7 ([log](evidence/fixes/real-pc/base/fixes/rollback-attacks.txt)). A folder with systemd 262.2's files, the wheel package and TGOS's rule passes with 21 read rules; the base's own file stops at line 6. 212 tests, 75 fail on the old code | Not shown: no VM, no real hardware, no udev 262 run, no build, no real base (it could not be downloaded): the next build is where a false stop would show. `tools/udev-fuzz.py` not widened (KI-49); `rollback-check.py` does not read compiled programs or scripts started by built or relative names (KI-48) |
```

## Needs applied, 2026-12-15

Applied in the documentation step of 0.1.8 (HANDOFF-0.1.8.md §6 step 4), in a cloud container without a VM or a lab. Line
numbers are those after that step. Each changed lab script passed `bash -n`; no lab has run one, so each is **[UNTESTED]**.
Rows that name DEVELOPMENT.md, HANDOFF-0.1.8.md or docs/status.md were applied in the commits right after this one. "At the
release" means HANDOFF-0.1.8.md §6 step 12: these lines describe the released version, which is still 0.1.7.

From the part's [report](REPORT.md#needs-from-others-documents-lab-scripts-release-test):

| Need | State |
|---|---|
| `README.md`, the list of files after whose change a release starts again at step 1 | Done where the list now is: `docs/build-and-test.md:421-422` and `:477` (`README.md` no longer holds it on this tree). README line 85, the ISO's name: at the release |
| `lab/release-all.sh`, line 8 | Done, `lab/release-all.sh:8` |
| `lab/helper-harness.sh`, line 128 | Done, `lab/helper-harness.sh:127-129`: 300 tries (60 s), with the reason in the comment |
| `.github/scripts/build-in-container.sh`, line 2 | Done, the comment only, with the proposed words |
| `docs/requirements-matrix.md`, lines 208 and 257 | Done, `docs/requirements-matrix.md:208` ("not yet run on GitHub" kept) and `:257` ("up to 0.1.7") |
| DEVELOPMENT.md, a new row | Done: E-074 (the part's work, narrowed as this file proposes), E-078 (this file) |
| DEVELOPMENT.md, the list in section 6 (then lines 324-328) | Not done: section 6 is a record of 2026-12-11 that "is not updated any more" (`DEVELOPMENT.md:240`) |
| DEVELOPMENT.md line 57 (D-002) | Not done: D-002 records the decision of its day with the evidence of its day; the base of 0.1.8 is in `lab/bases.sh` and in E-074 |
| `packaging/dashboard/README.md`, line 44 | Done, `packaging/dashboard/README.md:45-47`, with `builds/dashboard-needs.txt` (no window opened) |
| `docs/architecture.md`, lines 59, 63 and 504 (the old base and kernel) | At the release; section 2 got the signature rule now, `docs/architecture.md:77-79` (not yet run on GitHub) |
| `docs/vendor-submission.md`, lines 30, 52, 57-58, 314, 329 and 358 | At the release, as the need says |
| `docs/threat-model.md`, lines naming kernel 7.3.5 or the old base | At the release; the two rows in section 4.6 are done, `docs/threat-model.md:187-188` (the second names KI-49) |
| `docs/install-and-recovery.md`, `ujust check-anticheat` | Done, `docs/install-and-recovery.md:292-294`; the ISO's names (then lines 117, 122, 126): at the release |
| `docs/final-report.md`, lines 254 and 55 | At the release, as the need says |
| `docs/physical-validation.md`, line 194 | Done, `docs/physical-validation.md:197` |
| `data/reference/README.md`, lines 40 and 79 | Done as one note of origin, `data/reference/README.md:42-44` |
| `data/reference/shim-allowlist.json`, lines 913 and 961-962 | Not done: JSON has no comments, and no value changes; the note in `data/reference/README.md` covers it |
| `evidence/README.md`, a line for `fixes/real-pc/base` | Done, `evidence/README.md:28-38`, with the other parts' folders |

From "Proposed texts" above:

| Text | State |
|---|---|
| `docs/known-issues.md`, two rows | Done as KI-48 and KI-49, `docs/known-issues.md:25-26` |
| HANDOFF-0.1.8.md, sections 2 and 3 | Done in HANDOFF-0.1.8.md |
| `docs/status.md`, the row "base" | Done in docs/status.md, the table of 0.1.8 |
| The part's row, narrowed at (3) and (4) | Done in E-074 |
| DEVELOPMENT.md section 4 | Done as E-078 |

## The first build on GitHub, 2026-12-15 (HANDOFF-0.1.8.md, step 7)

The push of `dev` at `e633d6c` (the merge of PR 14) ran `image.yml` (run 49462893501). In both build jobs the step of `base-rule.sh`
printed "a foreign key is refused" and "this machine loads only images that Universal Blue has signed". Both builds then stopped at
`udev-check.py`, the first time the stricter check of F1 read the real base: nothing was published
([github-build-2026-12-15.txt](github-build-2026-12-15.txt)). The log showed only the last 60 lines of the build log. Two kinds of
finding were in them:

- Rules of the base's `51-these-are-not-joysticks-rm.rules`, which removes the `js` node of keyboards and other devices that call
  themselves joysticks: `RUN+="/bin/rm %E{DEVNAME}"`. Every program counts since F1, so each such rule counted as giving
  `/dev/input/js*` away. A program that only removes the device's own node now passes, while no rule can give `DEVNAME` another
  value; anything more stops the build as before (`REMOVES_NODE`, `devname_fixed()` in `image/build/udev-check.py`).
- Four lines of `cups-lp.conf` in tmpfiles.d that make `/dev/lp0` to `/dev/lp3` with group `lp` and the parallel port's fixed
  number, major 6. They now stand in `KNOWN_LINES` by their whole text.

Tests: `test_a_program_that_only_removes_the_node_gives_nothing_away` and `test_only_the_printer_nodes_that_were_read_pass` in
`tests/test_base_checks.py`; the cases that must pass failed on the old check (9 failed, 9 passed), UNIT. A failed build now prints
every line of the image's checks before the end of its log (`lab/image-build.sh`), so the next build on GitHub shows whatever the
cut-off part held. That `udev 262` refuses to set `DEVNAME` itself was not checked; the check does not rely on it.

### The second build on GitHub, 2026-12-15

The push of `dev` at `37794b8` (the merge of PR 15, run 49467217317) stopped at `udev-check.py` again, and printed the whole list:
433 rules in 10 files, the same in both jobs ([github-build-2026-12-15-2.txt](github-build-2026-12-15-2.txt)). The rules that remove a
node and the CUPS lines no longer showed. What changed afterwards:

- 415 rules of `40-usb_modeswitch.rules` ask `ATTR{idVendor}`, an attribute of the USB device itself, and 2 of `80-gpu-reset.rules` ask
  `ENV{DEVNAME}=="/dev/dri/card0"`. For real hardware the check answered "maybe" to every such question. It now answers exactly: the
  node of real hardware is a class device whose own attributes are only `dev`, `uevent` and `power/...` (`ATTR`, not `ATTRS`, and not
  through `device/`, `subsystem`, `driver` or `..`), and `DEVNAME` is the kernel's name of the node, as it already was for devices made
  with `/dev/uinput` (a rule cannot rename a node).
- 17 rules were read and put into `KNOWN` with the reason, by their whole text: `11-dm-lvm.rules` and `95-dm-notify.rules` (lvm2),
  `70-uaccess.rules` (cameras, systemd), 9 of `80-stelladaptor-joystick.rules` and 2 of `99-fanatec*.rules` (`evdev-joystick` sets dead
  zones), `90-dolphin-motion.rules` (motion sensors to the person at the screen), and two that give nodes to a group: `99-fanatec.rules`
  (`games`) and `99-razer.rules` (`plugdev`). Only the printed line of each was seen, not the rest of its file. The groups are KI-53.

Tests: `test_what_a_node_of_real_hardware_is_asked_about_itself` (its three cases that must pass failed on the check of PR 15) and the
seventeen new entries in `test_every_rule_that_was_read_is_named_as_it_stands_there`, which must each be found by the check and stop the
build once changed. On a folder with the 433 printed lines, the check now passes; the real base is tried by the next build on GitHub. UNIT.

### The second independent test, 2026-12-15

An independent tester tried to break the three relaxations above (the ones of PR 15 and the first version of PR 16), in a cloud
container with udev 255 (`udevadm test` on a real device there) and systemd's source: verdict needs_fixes
([report](prover2/REPORT.md)). What was done with each finding:

| Finding | What was done |
|---|---|
| F1 high: `ATTR{/device/x}`, `.//`, `//` and names with `%` or `$` (filled in by udev) reach the parent, and the new exact answer let them pass | Only a plain name (`x` or `power/x`) is answered exactly; everything else is "maybe". For the other devices, leading `/` and `./` are cut and names with `%` or `$` are "maybe" (E4, older than 0.1.8) |
| F2 medium: DEVNAME can be changed by the hardware database, `IMPORT{cmdline}` and `IMPORT{parent}` patterns that udev fills in | `devname_fixed()` fails on all three. `$devnode` and `%N` always pass. Open: whether an `IMPORT{program}` can print a `DEVNAME=` line (B5, KI-49) |
| F3 low to medium: `ENV{DEVNAME}` and `ENV{SUBSYSTEM}` answered exactly after an import that may have set them; event numbers 256 to 1022 never tried | Exact only while no import can have set them; `NUMBERS` now reaches 1023. The two rules of `80-gpu-reset.rules` were read and stand in `KNOWN` in case an import in the base makes their question "maybe" |
| F4 medium: `KNOWN` matches a rule's text, not its file; `99-razer.rules`' test of Razer's number was not seen | The reason now says what happens without that test (every input node to `plugdev`, as every input node goes to `input`); KI-53 says the same. Pinning an entry to its whole file needs the file, which was not seen |
| F5 medium: a program for another device can open input nodes by path (`chmod 0666 /dev/hidraw*` for a USB device) | Every rule's programs are searched for the input nodes' names and for `uaccess`, whatever device the rule is for (`NAMES_INPUT`). A script's insides are still not read |

Tests: `test_what_the_second_prover_found_stops_the_build` (18 of the tester's cases) and
`test_the_shapes_of_the_real_base_still_pass_with_a_hardware_database`: 19 failed on the check before (PR 16's first commit),
all pass after. Whole suite as given in the pull request. The real base is tried by the next build on GitHub. UNIT.

### The first build on GitHub that passed, 2026-12-15

The push of `dev` at `da185ea` (run 49473766834; PR 16 and PRs 18 and 19 of two other lines of work) passed both build jobs, `tgos` and
`tgos-nvidia`: `udev-check.py` and `rollback-check.py` let the real base through. In both jobs the step of `base-rule.sh` printed
"a foreign key is refused" and "this machine loads only images that Universal Blue has signed". The job that publishes the developer
build was cancelled by the next push to `dev` (PR 20, `f049155`), so nothing of this run was published. `da185ea` is the commit of the
0.1.8 release run, pinned as the branch `release/0.1.8-candidate`.
