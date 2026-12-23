> Written on 2026-12-15 by an independent tester that did not write the code; only words about who did what changed since. The test ran in a cloud container without VMs, a lab or a TPM, so its results are UNIT or THEORETICAL. Paths to logs and scripts are relative to this folder; other paths are relative to the repository's root. What was fixed after it is recorded in HANDOFF-0.1.8.md and the experiment log.

# Result of the independent test for "base" (TGOS 0.1.8), 2026-12-15

Independent test. Tree: `claude/project-thread-thmbd0` at `bb04c6c` (= `main` + `wip/0.1.8`), copied to `new`;
0.1.7's code (`5c9b454`) in `old`. Machine: a cloud container (Ubuntu 24.04, no KVM, no lab, no TPM). Every result
here is **UNIT** (real programs and files in this container) or **THEORETICAL** (read in sources). Nothing here is VIRTUAL or PHYSICAL.

Tools: Ubuntu's real `udevadm`, `systemd-udevd` and `systemd-tmpfiles` of systemd 255 (255.4-1ubuntu8.19), Ubuntu's `skopeo` 1.13.3
(the version line of GitHub's machines), and the sources of systemd **v262.2** (the base's version) from its public repository.
The bases themselves could not be downloaded: their layers and the signature payloads are served from
`pkg-containers.githubusercontent.com`, which the proxy of this machine refuses (`logs/full-download-with-rule.txt`). Manifests on
`ghcr.io` could be read.

How udev was run without real devices: `harness/udevtest.sh` puts a fake sysfs (`harness/fakesys.sh`: `uhid`, `uinput`, `vhci`; an
input device as `/dev/uinput` makes it; a HID device below `uhid` with `hidraw7` and `event51`; a USB keyboard `046d:c31c` with
`event52` and `hidraw8`) and a fresh `/dev` with real device nodes (mode 0600, root:root) into a private mount namespace, replaces
every rules folder with the rule under test, and runs the real `udevadm test --action=add` on each device. A small `LD_PRELOAD`
(`harness/fakesysfs.c`) only makes `fstatfs` report that tmpfs as sysfs. `udevadm test` really applies MODE, OWNER and GROUP to the
node, runs `PROGRAM` and `IMPORT{program}`, and lists `RUN` without running it. For `static_node` the real `systemd-udevd` is
started for 3 s, because only the daemon applies static nodes. tmpfiles lines were run with the real `systemd-tmpfiles --create
--root=DIR` on real device nodes in `DIR`.

## 1. Verdict

**needs_fixes.**
The signature rule works. Both pinned digests carry a valid Universal Blue signature made with the key in `lab/ublue-os.pub`, and
every wrong case was refused with the real skopeo 1.13. The workflow runs `base-rule.sh` before any step that uses the base.
TGOS's `71-logi-ffb-uhid.rules` leaves `/dev/uhid` at 0600, where the base's file makes it 0666. But `udev-check.py` lets many rules
through that the real udev and systemd-tmpfiles apply: 11 forms opened `/dev/uhid`, `/dev/uinput` or every input event node to
every local user, and 19 more gave them to a group (`wheel`, which holds the installer's administrator, `users`, `input`), to uid 1000
(the first account on a PC) or to the person at the screen. The claim "missed
nothing against the real udev in 10,000 random sets" holds only for the generator's own small vocabulary. `rollback-check.py` also
misses simple forms. Neither gap changes a verdict of 0.1.8 as built today, but these checks are the only guard against a later base.

## 2. Findings

### F1. high: `udev-check.py` passes rules that open `/dev/uhid` and input devices, and its record overclaims

**Where:** `image/build/udev-check.py:112` (patterns are matched with Python's `fnmatchcase`, which does not know POSIX classes such
as `[[:digit:]]`); `:168` (a `static_node=` value is compared as text, not as a path); `:189-201` (`OWNER` and `GROUP` are never
judged; `RUN`, `PROGRAM` and `IMPORT` count only if the text contains `chmod` or `setfacl`); `:144-154` (`picks` calls a condition
"about certain products" when it matches everything, such as `ENV{XYZ}=="*"`, `ATTRS{name}=="*|x"`, `ATTRS{id/vendor}=="[0-9a-f]*"`
or `KERNELS=="*0003:*"`); `:219-225` (tmpfiles paths are matched as text: no `//` or `/./` cleaning, no `{a,b}` braces, no recursive
`Z` on a parent folder, no user or group field). The claim: `evidence/fixes/real-pc/base/REPORT.md:16`, the proposed log row (point
3) and `README.md:15` ("missed nothing"). Nothing in `src/` checks `/dev/uhid` or event nodes at run time (`grep -rn "uhid\|uinput"
src/ data/ packaging/` finds nothing), so this check is the only guard.

**Problem:** the check judges a rule by reading it, with other matching rules than udev and systemd-tmpfiles have. The part's
comparison (`tools/udev-fuzz.py`) drew rules only from a fixed list (no POSIX classes, no `static_node`, no `OWNER`, only
`GROUP="input"`, programs `true`/`false`/`echo`, no tmpfiles at all), and its judge counted only "others may read or write" and the
`uaccess` tag. So it could not find these misses.

**Proof:** `cd ../../base && harness/runcases.sh cases/cases.txt new/image/build/udev-check.py logs/cases` (also
`cases/more.txt`, `cases/more2.txt`); summary in `logs/cases-summary.txt`, each case in `logs/cases/<id>.txt`. Each line below was
passed by `udev-check.py` (exit 0, "no rule gives input away") and acted on by the real program:

| Case | Line | What the real program did |
|---|---|---|
| S1 | `KERNEL=="event[[:digit:]]*", MODE="0666"` | udevadm: `event50`, `event51`, `event52` set to 666 (all three event nodes, the USB keyboard's too) |
| S2 | `KERNEL=="uh[[:alpha:]]d", MODE="0666"` | udevadm: `Setting permissions /dev/uhid, uid=0, gid=0, mode=0666` |
| S6 | `KERNEL=="x", MODE="0666", OPTIONS+="static_node=./uhid"` | systemd-udevd at its start: `Setting permissions /dev/./uhid, uid=0, gid=0, mode=0666` |
| A15 | the same with `static_node=input/../uhid` | systemd-udevd: `/dev/uhid` 666 |
| A28 | `ENV{C}="chmod"`, then `PROGRAM="/usr/bin/$env{C} 0666 /dev/uhid"` | udevadm: `Starting '/usr/bin/chmod 0666 /dev/uhid'`, node 666 |
| S7 | tmpfiles `z /dev/./uhid 0666 - - -` | `/dev/uhid` 666 |
| S8 | tmpfiles `z /dev/{uhid,uinput} 0666 - - -` | `/dev/uhid` and `/dev/uinput` 666 |
| T1, T6 | tmpfiles `z //dev/uhid 0666`, `z /dev/uh[[:alpha:]]d 0666` | `/dev/uhid` 666 |
| T2, T8 | tmpfiles `Z /dev/input 0666`, `z /dev/input/event[[:digit:]]* 0666` | `/dev/input/event50` 666 |
| A2, A16, T3 | `GROUP="wheel", MODE="0660"` (rule, static node, tmpfiles) | `/dev/uhid` 660 root:wheel. The TGOS installer's user is an administrator, that is, in `wheel` |
| A13 | `SUBSYSTEM=="input", KERNEL=="event*", GROUP="wheel", MODE="0660"` | all event nodes 660 root:wheel |
| S3, A3 | `GROUP="users"` or `GROUP="input"`, `MODE="0660"` | `/dev/uhid` 660 root:users or root:input (who is in those groups on TGOS: not shown here) |
| A1, A14, T4, A25 | `OWNER="1000"`, tmpfiles `z /dev/uhid 0600 1000`, `PROGRAM="/usr/bin/chown 1000 /dev/uhid"` | `/dev/uhid` or every event node owned by uid 1000, the first account made on the PC |
| A4 | `RUN{program}+="/bin/sh -c 'chown 1000 /dev/uhid'"` | listed as a `RUN` program (udevadm test does not run it; the same command as `PROGRAM`, A25, did change the owner) |
| S5, A9, A10, A11, A24 | e.g. `SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="*Keyboard*\|*keyboard*", TAG+="uaccess"`, or `ENV{XYZ}=="*"` instead of the name | `TAGS=:uaccess:` on all three event nodes, the real USB keyboard "Logitech USB Keyboard" included |
| A12, A23 | `SUBSYSTEM=="hidraw", KERNELS=="*0003:*", TAG+="uaccess"` | `uaccess` on `hidraw7` and `hidraw8` |
| A17 | `KERNEL=="x", TAG+="uaccess", OPTIONS+="static_node=./uhid"` | systemd-udevd: `static node tag: /run/udev/static_node-tags/uaccess/\x2e\x2fuhid -> /dev/./uhid` |

The check's own controls work: `KERNEL=="uhid", MODE="0666"`, `TAG+="uaccess"` on uhid, `static_node=uhid`, tmpfiles
`z /dev/uhid 0666`, `a+ ... u:1000:rw`, `MODE="$env{M}"`, `RUN+="... chmod ..."`, `KERNEL=="uh?d"`, `KERNEL=="uhi[a-z]"`,
`KERNEL=="hidraw*", MODE="0666"` were all stopped (C1 to C7, A5, A7, A8, A18 to A22, A27, T5).

These results come from systemd 255. For systemd 262.2, read in its source: rule patterns go to glibc `fnmatch(..., 0)`
(`src/udev/udev-rules.c:1978`), which knows POSIX classes; `static_node=` is taken as it is and opened as `"/dev/" + name` with
`open(O_PATH)` (`src/udev/udev-node.c:739-741`); tmpfiles globs with `GLOB_BRACE` and runs `path_simplify` on every path
(`src/tmpfiles/tmpfiles.c:2881`, `:4466`). So the same lines act the same way on the base (THEORETICAL for 262).

One more, THEORETICAL for 262 only: `files()` (`udev-check.py:76-79`) lets an entry in `/etc/udev/rules.d` that is not a regular
file (a dangling link, a folder) hide the file of the same name in `/usr/lib/udev/rules.d`, and then judges neither. systemd 262.2
lists rules with `CONF_FILES_REGULAR | CONF_FILES_FILTER_MASKED` (`udev-rules.c:1848`) and skips such an entry without recording it
(`src/basic/conf-files.c:170-200`, `:436-447`), so udev 262 would read the `/usr/lib` file. udev 255 hides it like the check does
(`logs/hidden-by-dangling-entry.txt`), so this could not be shown here.

**Fix:**
1. Match patterns with the C library's `fnmatch`, as udev and tmpfiles do: `ctypes.CDLL(None).fnmatch(pattern, name, 0) == 0`
   (`FNM_CASEFOLD` = 16 for `i"..."`), in `answer()` and for tmpfiles.
2. For the nodes in `NODES`, count every `OWNER` other than `root`/`0` and every `GROUP` other than `root`/`0` as giving the device
   away, unless the rule is in `KNOWN`.
3. Count every `RUN`, `PROGRAM` and `IMPORT{program}` that applies to a node in `NODES` as a hit, not only `chmod` and `setfacl`.
4. Normalize `static_node=` like the kernel resolves the path (`os.path.normpath("/dev/" + v)`), and stop on any value that is not a
   plain name (contains `.`, `..`, `char/` or `block/` as a part).
5. tmpfiles: clean the path like `path_simplify` (`//`, `/./`), expand `{a,b}`, match with the C `fnmatch`, treat `Z`/`z` on a
   folder above a node as covering the node, and count a user or group field other than `-`/`root`.
6. `picks()`: a condition picks certain devices only if none of its `|` alternatives matches the empty string or every string (`*`,
   `?*`, bracket-only globs); an `ENV{}` condition on a property that may be unset never picks.
7. `files()`: let only a link to `/dev/null` or an empty regular file hide a later file of the same name, as systemd 262 does.
8. Add these forms to `tools/udev-fuzz.py` (and a tmpfiles part, a static-node pass with the real `systemd-udevd`, and a judge that
   also counts group and owner), repeat the comparison with udev 262, and add the lines of the table above to
   `tests/test_base_checks.py`.
9. Until then, change "missed nothing" in `REPORT.md`, `README.md` and the proposed log row to "missed nothing among the rules its
   generator writes".

### F2. medium: `rollback-check.py` misses simple ways to take a protected word away

**Where:** `image/build/rollback-check.py:28-29` (`SCAN`: fixed folders), `:41` (`OPTION` needs the literal option name),
`:75-83` (binaries are skipped). Claim: `REPORT.md` Summary and "Proven" ("stops a base in which a recipe, a program or a TuneD
profile may take a protected word away"); `README.md` table ("Nothing else in the base takes a protected parameter away").

**Problem and proof:** `ptests/test_prover_rollback.py` builds the test's own Bazzite root (`words_root` of
`tests/test_base_checks.py`) and adds one file each. `PYTHONPATH=src python -m pytest ptests/test_prover_rollback.py` from the copy:
6 failed, 1 passed (`logs/rollback-attacks.txt`). Not found: a recipe that runs `bash /usr/share/bazzite/unset.sh` (the script
holds `rpm-ostree kargs --delete=lockdown=integrity`); `OP=delete; rpm-ostree kargs --$OP=lockdown=integrity`; a justfile `import`
of a file outside the searched folders; a unit in `/etc/systemd/system`; a user unit in `/usr/lib/systemd/user`; a Python module in
`site-packages` outside `tuned`. The control (`rpm-ostree kargs --delete=lockdown=integrity` in `usr/bin`) is found. A miss does not
give a false `met`: the verdict comes from the measured command line and the running kernel (for example
`src/tgos/policy/checks.py:991-1023` for lockdown), not from this build check (read, not run here). The PC would leave Protected
Gaming Mode after one question, without TGOS's way back being offered, which is what the check is for.

**Fix:** search every text file under `usr/` and `etc/` except documentation, not a list of folders; follow `bash PATH`, `sh PATH`
and `import "PATH"` in recipes; count `--$`, `--${` and `--"$` after `kargs` or `grubby` as a hit; say in the record that compiled
programs are not read.

### F3. low: `udev-check.py` runs before the packaging hooks

**Where:** `image/build/build.sh:92` (udev-check) and `:94-98` (step 7, `packaging/*/install.sh`).
**Problem:** a udev rule or tmpfiles line that a TGOS package installs is never judged. Today the only one, the dashboard's
`tgos-dashboard.tmpfiles` (`d /run/tgos 0755 root root`, ...), passes the check when judged by itself (run here: exit 0).
**Fix:** run `udev-check.py` (and `rollback-check.py`) after step 7.

### F4. low: a signature test asserts skopeo's wording, and fails with skopeo 1.13

**Where:** `tests/test_base_checks.py:137`.
**Problem and proof:** with Ubuntu's skopeo 1.13.3 the case "signed by Universal Blue's key for `ghcr.io/ublue-os/aurora`" is refused
(exit 1, nothing stored), but skopeo says `Signature for identity ghcr.io/ublue-os/aurora is not accepted`, not
`identity "ghcr.io/ublue-os/aurora" is not accepted` (`logs/aurora-message-skopeo113.txt`). Result: 1 failed, 279 passed
(`logs/base-tests-new.txt`). The refusal itself works; only the test is tied to a newer skopeo.
**Fix:** match `identity "?ghcr\.io/ublue-os/aurora"? is not accepted`.

## 3. HANDOFF section 3, "base"

**"64 udev rule and tmpfiles lines ..., 56 were not flagged."** The 64 lines were not kept, so the count cannot be repeated. The 8
lines named in section 3, judged by the real programs (proof in F1 and `logs/cases/S1.txt` to `S8.txt`):

| Line | Verdict |
|---|---|
| `KERNEL=="event[[:digit:]]*", MODE="0666"` | **confirmed**: every input event node 0666, so every local user can read all typing and inject input |
| `KERNEL=="uh[[:alpha:]]d", MODE="0666"` | **confirmed**: `/dev/uhid` 0666 for every user |
| `KERNEL=="uhid", GROUP="users", MODE="0660"` | **confirmed for members of `users`** (660 root:users). Whether TGOS puts anybody in `users` was not shown here. The same form with `wheel` reaches every administrator, the installer's account included |
| `KERNEL=="uhid", RUN+="/usr/bin/chgrp users /dev/uhid"` | **refuted as an opener by itself**: udev runs it as root, but `chgrp` leaves mode 0600, so the group gets nothing (seen with `IMPORT{program}="/usr/bin/chgrp wheel /dev/uhid"`, which udevadm test does run: 600 root:wheel, A26). The same kind of line with `chown 1000` or a `chmod` built from `$env{}` does open it (A25, A28) |
| `SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="*Keyboard*\|*keyboard*", TAG+="uaccess"` | **confirmed for the person at the screen**: the real USB keyboard's event node gets `uaccess` (logind's ACL step itself was not run) |
| `KERNEL=="x", MODE="0666", OPTIONS+="static_node=./uhid"` | **confirmed**: the real systemd-udevd set `/dev/./uhid` to 0666 at its start |
| `z /dev/./uhid 0666 - - -` | **confirmed**: `/dev/uhid` 0666 |
| `z /dev/{uhid,uinput} 0666 - - -` | **confirmed**: `/dev/uhid` and `/dev/uinput` 0666 |

My own 44 further lines (controls included; A6 did not work as a test, and A29, a `static_node` through `/dev/char/10:239`, needs a link that may not exist at udevd's start) (attack points: other spellings, `SUBSYSTEM=="misc"`, `uaccess`, `GROUP`, `OWNER`, `RUN{program}`,
`IMPORT{program}`, `MODE 0660` with a group, words built from variables, rules in `/etc`, linked files) are in F1 and
`logs/cases-summary.txt`. A rule file in `/etc/udev/rules.d` that is a link to a file elsewhere is read and judged (stopped); a link
to `/dev/null` masks correctly. Level: UNIT with systemd 255, THEORETICAL for 262.2 (source read, F1).

**"Older Logitech wheels may get no driver in the new base."** **Not testable here** (the base could not be downloaded). What the
repository shows: the new base's `/etc/modprobe.d/hid-logitech-dd.conf` holds `blacklist hid-logitech-new` and says that the G29,
G27, DFGT and DFP then fall back to the in-tree `hid-logitech` (`evidence/M4/0.1.8/base/check-logs/6b-image.txt:185-212`);
`hid-logitech` is a module (`CONFIG_HID_LOGITECH=m`, `check-logs/6e-uhid-detail.txt:59`), and `usr/lib/modprobe.d` is the same as in
0.1.7's base (`6b-image.txt:116`). The content of `usr/lib/modprobe.d/new-lg4ff.conf` is not in the repository. If it blacklists
`hid_logitech`, as the earlier test read, then both drivers are blacklisted for these wheels and udev's module loading (which
honours blacklists) loads neither: they would run on `hid-generic`, without force feedback. That is THEORETICAL. To settle it, in a
container of the base: `grep -r . /usr/lib/modprobe.d/new-lg4ff.conf /etc/modprobe.d/hid-logitech-dd.conf` and
`modprobe -n -v -b 'hid:b0003g0000v0000046Dp0000C24F'` (G29 in PS3 mode); on a PC with such a wheel, `lsmod | grep hid_logitech`
and the driver link of its HID device.

**"Not done: the attacks on the signature check, the GitHub workflow, the recipes, a VM, the result."**
- Signature check, **done (UNIT)**: `tests/test_base_checks.py` with the real skopeo 1.13.3 and a registry on this machine: a right
  signature is taken (and asked again the second time); a foreign key, no signature, a signature for `ublue-os/aurora`, a signature
  for another digest, another maker's name, a tag, a short digest and a changed key file are all refused and nothing reaches the
  storage (`logs/signature-tests-skopeo113.txt`; the aurora case fails only on wording, F4). Both pinned digests: the cosign payload
  rebuilt here has exactly the digest in the `.sig` manifest on ghcr.io, and its ECDSA signature verifies with `lab/ublue-os.pub`; a
  key made here fails (`logs/cosign-offline.txt`). `lab/ublue-os.pub` is byte for byte Bazzite's published `cosign.pub` (same
  SHA-256 as `UBLUE_KEY_SHA256`). A whole base download through the rule was not possible (blob host refused).
- Workflow, **read and confirmed (THEORETICAL)**: in all four jobs (`build`, `sign`, `dev`, `stable`) the step `base-rule.sh` comes
  right after checkout and `make-room.sh`, which does not touch podman, and before every step that starts the tools image
  (`.github/workflows/image.yml:68`, `:104`, `:130`, `:155`; the jobs' scripts at `:76`, `:86`, `:112`, `:138`, `:161`); the test
  `test_every_job_on_github_takes_the_tools_only_with_the_signature` passes. Inside the tools container `lab/image-build.sh` brings
  the base in with `checked_base` (its own `--policy`) before `podman build --pull=never`. No lab or workflow script pulls a base
  around the check (`lab/github-scripts-test.sh:30` only uses a base already in storage). Not run on GitHub.
- Recipes: F2. A VM: not possible here.

## Old base and old version still named as current

No code path names the old base as the one to build: `image/Containerfile` has no base default any more, and both digests stand only
in `lab/bases.sh` (test passes). Comments that call 7.3.5-ogc3.1 the TGOS kernel (`src/tgos/policy/measured.py:1143`, `:1174`,
`:1196`, `src/tgos/policy/cmdline.py:771`) are already in HANDOFF section 5. `packaging/dashboard/README.md:44` ("the pinned base
image `...b0c3d992…`") is in the base report's needs. Documents that call 0.1.7 on 45.20261125 current and are **not** in the base
report's needs: `docs/status.md:37`, `docs/known-issues.md:48` (KI-12), `docs/brief-coverage.md:120`, `docs/build-and-test.md:340`
(the ISO's name), `docs/install-and-recovery.md:120`, `:125`, `:129` (the ISO's name; the needs give old line numbers 117, 122, 126).
They are right for `main` today and belong to HANDOFF step 12. `image/Containerfile:40` (`TGOS_RELEASED=2026-12-11`) is still open.

## 4. Tested and not tested

**Tested**
- UNIT: 52 udev and tmpfiles lines (`cases/cases.txt`, `cases/more.txt`, `cases/more2.txt`), each judged by `udev-check.py` and by the real `udevadm test`, `systemd-udevd` or
  `systemd-tmpfiles` of systemd 255 on real device nodes (F1).
- UNIT: the base's own `71-logi-ffb-uhid.rules` (from `wheel-package.txt`) with the real udev: `/dev/uhid` 0666; TGOS's file:
  `/dev/uhid` stays 0600 and an unrelated `hidraw7` stays 0600; `udev-check.py` stops the first at line 6 and passes the second
  (`logs/uhid-base-vs-tgos.txt`).
- UNIT: `tests/test_base_checks.py` and `tests/test_update_source.py`: 279 passed, 1 failed (F4). On 0.1.7's code with the new test
  file and the new `udev-check.py`: 48 of 108 fail, as the part reported (`logs/tests-on-old.txt`).
- UNIT: signature rule with the real skopeo 1.13.3 (9 cases); offline verification of both pinned signatures.
- UNIT: 7 attempts on `rollback-check.py` (F2).
- THEORETICAL: systemd 262.2 sources for rule matching, static nodes, tmpfiles globbing and rule-file masking; the workflow's order.

**Not tested**
- Anything with the real bases or the trial images: they could not be downloaded here. So: `udevadm test`/`udevadm verify` with udev
  262 inside the image, the base's group file (who is in `users` or `input`), the base's own hwdb and rules with the fixed check,
  the image's difference from 0.1.7, the modprobe files of the Logitech question.
- logind's ACL step for `uaccess` (no seat, no session); the static node at a real boot (`kmod-static-nodes`).
- `quiet rhgb` with the real bootc (no bootc here); `gen-kargs.py` only through its unit tests (pass).
- `ujust check-anticheat` with the real `just`, `pkexec` and `rpm-ostree`.
- Any run on GitHub, any VM, a real wheel, Steam Input or Sunshine (*needs physical* for the wheel).
- The whole unit suite (only this part's tests were run).
