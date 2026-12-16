# Review of 7d001c4 (E-241, systemd.import_credentials=no) against 1a61ea2

Reviewer: independent. Nothing under /tmp/wt-cred was edited. Whole suite (`tests/ bench/tests/`) passes on 7d001c4;
the four named files plus test_bootentries, test_installer, test_cmdline_semantics: 522 passed, 5 skipped.
Systemd source: v262.1 fetched with curl (import-creds.c, main.c, debug-generator.c, ssh-generator.c, creds-util.c, man page).
Fedora's patches to 262.1 were not read (same limit as the author's).

## Verdict
The change is correct and safe to land as an image/K-6 change. No high or medium defect in the code. Findings are
about records, one over-claim in a comment, and small test gaps.

## 1. Does the word stop every import path?

Yes for every path in `import_credentials()` (src/core/import-creds.c v262.1).
- `main.c:2689` calls `import_credentials()` once per PID 1 (initrd and host), inside `arg_runtime_scope == SYSTEM && !skip_setup`.
- The `proc_cmdline_get_bool(..., STRIP_RD_PREFIX|TRUE_WHEN_MISSING)` check sits before `import_credentials_boot()` and
  `import_credentials_trusted()`. `=no` returns 0 before qemu fw_cfg, SMBIOS type 11, the kernel command line
  (`systemd.set_credential*`), initrd `/.extra` and the ESP/`import_credentials_boot` source are read. I checked the source: all five are inside the gated block.
- The one branch that skips the check is "`$CREDENTIALS_DIRECTORY` / `$ENCRYPTED_CREDENTIALS_DIRECTORY` already set in PID 1's environment".
  Those can only come from the kernel command line (`FOO=bar` words become init environment), and K-6 already counts both names
  (`INIT_ENVIRONMENT`, cmdline.py ~1398). So nothing opens there.
- `debug-generator.c:388-392` (the consumer of `systemd.extra-unit.*` / `systemd.unit-dropin.*`) reads only the directories named by those two env vars. With the import off and no env var, it reads nothing.
  I found no generator in 262.1 that reads SMBIOS/fw_cfg directly (`read_smbios11_field` is called only from import-creds.c).
- systemd-stub / sd-boot `loader/credentials` / cmdline-extra do not apply (shim+GRUB). `import_credentials_boot` is the ESP path and is gated anyway.

Residual, not covered by the word (all outside "firmware data adds units"):
- RV41-1 (note). `systemd-ssh-generator` (`add_vsock_socket`, ssh-generator.c ~203-254) generates `sshd-vsock.socket` on its own in any VM that has vsock and sshd, with no credential needed. This is not firmware-string-driven and is VM-only (a virtual TPM never gives `met`), so it is not a K-6 gap. Worth one sentence in KI-146 so nobody believes the import word removes every host-controlled unit source in a VM.
- RV41-2 (note). `=no` does not stop host *files* (`/etc/credstore`, `/run/credstore`, `ImportCredential=`). Those are not firmware data and are out of scope; the sentence "so firmware strings cannot add units" in data/protected-kargs.conf:30-32 is accurate. No change needed.
- Fedora's downstream patches to `import_credentials()` were not read. State this limit in KI-146 or D-122 (the evidence header already says it; the comment in cmdline.py:1362-1366 says "systemd main of 2026-12-16" and does not).

## 2. K-6 reading of systemd (cmdline.py:1451, SYSTEMD_FALSE at :857)

Checked against `proc_cmdline_get_bool`, `cmdline_get_key`, `mangle_word` and `parse_boolean` and by running 22 spellings through the real parser (script [probe.py](probe.py)).
Correct:
- bare word counts (systemd: key found, v NULL, true); `=` empty counts (`parse_boolean("")` is -EINVAL, `import_credentials()` proceeds); `maybe`, `2`, `0x1` count.
- false values compared without case (`STRCASE_IN_SET`): `NO`, `OFF`, `No` are not counted.
- `-`/`_` equivalence in the key: `systemd.import-credentials` counts. The key is case-sensitive in systemd; `Systemd.Import_Credentials=yes` is correctly not counted.
- `rd.` form counts, with "(initrd form)". systemd ignores `rd.` words on the host (`mangle_word` returns NULL when not in initrd), so counting `rd.systemd.import_credentials=1` is conservative, not wrong. `rd.systemd.import_credentials=no` is not counted: correct.
- Words after `--` are read from /proc/cmdline by systemd and counted (tested).
- Order: systemd takes the last word that has a value; K-6 counts any word that is not false (fail closed). A bare word after `=no` keeps `no` in systemd (value is not overwritten), K-6 still counts it. Both are conservative and documented in the comment.
- Quoted values: `="yes"` and `"...=yes"` are unquoted by the parser and counted; `=" no"` counted (systemd: parse_boolean(" no") fails, import goes on) - correct.
Can a spelling turn the import back on without K-6 counting it? I found none. Tried `Systemd.`, `systemd.import.credentials`, `systemd..import_credentials`, trailing dot, escapes, tab-separated words, `n"o"`.
False positives that fail an honest protected boot: none. No Bazzite or TGOS file in image/ sets the word in any form (grep of image/, data/, src/, lab/). A hand-written `systemd.import_credentials=n"o"` or `=no\ yes` is counted though systemd would read false/other; fail-closed and not an honest-boot case.
- RV41-3 (low, cmdline.py:1451). Style/fragility: the check lives after the `UNIT_CONTROL` branch and before `SYSTEMD_`; fine today. If someone later adds `systemd.import_credentials` to `UNIT_CONTROL` the new branch is dead silently. Add a one-line test that `CREDENTIAL_IMPORT not in UNIT_CONTROL`, or a comment. Optional.

## 3. Could the word break anything?

Checked: image/build/gen-kargs.py, tgos-update-kargs, rollback-check.py, image/installer/protected-kargs.ks, bootentries.py, K-6 remediation, status collectors.
- gen-kargs.py `parse_conf` splits on whitespace, strips `#` comments; the new comment lines carry no `=` words and the word appears once. The generated toml then passes `cmdline` rules; I saw no rule in gen-kargs that rejects the new word. Test suite (test_update_source, test_installer, test_update_kargs) passes.
- tgos-update-kargs: 0.1.8 PCs get the word appended on update (new test); a user's hand-set value stays and the new word is appended after it. systemd takes the last value, so the effective setting is `no`, and K-6 still counts the user's word. Correct, and the test asserts the order.
- The installer kickstart reads every kargs.d word generically (`want`); no fixed count. OK.
- bootentries: the General entry drops the word through `ProtectedSet.matches` (tested), so General imports credentials as before. Intended.
- Hard-coded counts: the only one is the test_honest_machines `len(want) == 16`, updated. No other count of 15 in image/, src/, lab/.
- No TGOS or Bazzite unit relies on system credentials: grep for LoadCredential, SetCredential, ImportCredential, systemd-creds, extra-unit, unit-dropin, CREDENTIALS_DIRECTORY over image/ data/ packaging/ src/ finds only cmdline.py rule text. The base image's own units were not enumerated (the image is not in the checkout): RV41-4 (note) a lab check of `systemctl show -p LoadCredential,ImportCredential` / `grep -r ImportCredential /usr/lib/systemd` on the built 0.1.9 image would close this; the evidence does not contain it.
- Side effect to know: with `=no`, `import_credentials()` returns before `setenv_notify_socket()` (vmm.notify_socket) and `report_credentials()`. Only matters in VMs that use those; protected boot there is never `met` anyway.

## 4. Test quality

Good: new tests fail on the old code (30 failures recorded in tests-on-old-code.txt, which I checked against the test names), and planted faults catch 12 of 12. Both remote and local modes are run; the evidence rows (`evidence["counted"]`, remediation `--delete=`) are asserted.
Findings:
- RV41-5 (medium, records). The commit is `wip`: `D-122` and `E-241` are cited in data/protected-kargs.conf:26, cmdline.py:1362, tests and the evidence, but `docs/decisions.md` has no D-122 (last is D-121 = K-11) and `DEVELOPMENT.md` has no E-241 row; KI-146 (docs/known-issues.md:84) still says "Open" and links `[D-121]`, which is the K-11 decision, not this one (pre-existing wrong link). CLAUDE.md requires a record for each experiment and decision, and docs/protected-gaming-mode.md:35-47 (table of protected parameters) and docs/status.md do not list the new word. Fix before merge: add D-122 (why the word, why absence is not yet counted, the rollout rule: image first, count absence later), E-241, update KI-146 to "fixed in 0.1.9 for new entries; absence not yet counted" and fix its D-121 link, add the row to protected-gaming-mode.md, and name the evidence folder. Mark the word **[UNTESTED]** on real hardware / in a booted VM: the evidence is source reading plus unit tests; no boot with an SMBIOS credential was run. Say that in KI-146/E-241 (the repo's overclaim rule).
- RV41-6 (low, tests/test_import_credentials.py). Missing cases, all cheap: (a) quoted forms (`systemd.import_credentials="yes"` counted, `="no"` not counted); (b) `=no` followed by a bare word / `=0` then `=yes` (order, fail closed) - only yes-then-no and `--` are tested; (c) a case-sensitivity control that `Systemd.Import_Credentials=yes` is NOT counted (documents that systemd's key is case-sensitive); (d) a protected line where the only difference from the honest one is a `rd.systemd.import_credentials=no` AND a plain `=yes` (initrd order); (e) `CREDENTIAL_IMPORT not in UNIT_CONTROL` (RV41-3).
- RV41-7 (low, tests/test_import_credentials.py:93-99). `test_other_lines_are_not_judged` uses `cs.without("tgos.mode")`; that proves General lines pass K-6, but does not show the protected check keys on `tgos.mode=protected` alone. Fine as is; note only.
- RV41-8 (note). `test_an_entry_of_0_1_8_without_the_word_keeps_k6` encodes the deliberate "absence not counted" rule. It is honest, but until absence is counted every 0.1.8 PC (and any PC whose update has not run) still has the SMBIOS exposure. KI-146 must stay open and the roadmap should hold the follow-up (count absence) with a trigger (for example, "after 0.1.9 is the minimum accepted version").

## What is fine
- Data change: one word, once, with an accurate comment; no personal data in the diff (no home paths, mail, MAC, serials).
- Fixture rows changed from "whether and when system credentials are accepted; the words that inject one count" to `counted`; test_round4c and the reviewed-keys test agree.
- Evidence excerpts match the upstream v262.1 files (I compared the control flow of import_credentials, mangle_word, cmdline_get_key, proc_cmdline_get_bool).
