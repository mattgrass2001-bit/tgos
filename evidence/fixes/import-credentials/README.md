# E-241: the protected entry imports no system credentials (KI-146)

Level: UNIT, in a cloud container, 2026-12-16. Decision: [D-122](../../../docs/decisions.md#d-122). Known issue:
[KI-146](../../../docs/known-issues.md). Asked for by the release thread after the review of E-240 (RV40-7).
**[UNTESTED]** in a booted VM and on a real PC: the lab case E-242 (below) is queued. *Later, 2026-12-16:* run in a lab VM (E-242,
VIRTUAL, [record](vm-e242/README.md)): the protected entry imported no credential, the General entry did, and both update paths put
the word on the new protected entry only; on rpm-ostree's path TGOS's kernel-parameter step logged a wrong "went away" message.

## The gap

systemd imports system credentials from the SMBIOS type 11 OEM strings on every PC, not only in virtual machines, and also
from qemu's fw_cfg, from the kernel command line and from the initrd. It does so in the initrd and again after it. The
credentials `systemd.extra-unit.*` and `systemd.unit-dropin.*` add units and drop-ins. Firmware writes the OEM strings, and
the measured command line does not show them. K-6 reads only the command line, so such a unit could switch off a measurement
or start a shell on a protected boot without K-6 seeing a word. What systemd does was read from upstream v262.1, the version
TGOS ships ([systemd-source.txt](systemd-source.txt); Fedora's patches were not read):

- `import_credentials()` reads `systemd.import_credentials` with `proc_cmdline_get_bool()` before any import. A false value
  returns at once: no fw_cfg, no SMBIOS, no `systemd.set_credential`, no initrd `/.extra`, no ESP credentials.
- The one way past that check is `$CREDENTIALS_DIRECTORY` or `$ENCRYPTED_CREDENTIALS_DIRECTORY` already set in PID 1's
  environment. On a protected line those come only from the command line, and K-6 counts both already.
- `import_credentials_smbios()` skips the OEM strings only in a confidential VM other than Intel TDX.
- `proc_cmdline_get_bool()`: a bare word is true; a value `parse_boolean()` cannot read is an error, and the import goes on;
  `parse_boolean()` compares without case. The last word with a value gives the value. The `rd.` form counts only in the
  initrd, `-` equals `_` in the key, and the key is compared with case.

## The change

- `data/protected-kargs.conf`: `systemd.import_credentials=no`, before `tgos.mode=protected`. The image build writes it into
  kargs.d. bootc and `tgos-update-kargs` add it to installed PCs with the update, and the installer reads kargs.d. The
  General entry drops it with the other protected words and imports as before.
- `src/tgos/policy/cmdline.py`, `unit_control_params()` (K-6, protected lines only): every `systemd.import_credentials`
  word, in any spelling and in the `rd.` form, whose value is not one of systemd's false values counts. Which of several
  words wins is not modelled (fail closed). The absence of the word does not count yet (D-122, item 4).
- `tests/fixtures/kernel/userspace-keys-tgos-0.1.1.tsv` and `-0.1.8.tsv`: the key's decision is now `counted`, which is
  what `evidence/fixes/round4c/engineer/userspace_keys_review.py` writes for it with this K-6.

## Tests

- `tests/test_import_credentials.py` (51 tests): the list carries the word once and systemd reads `no` from it; a protected
  boot with the word is `met` and one without it (0.1.8) keeps K-6, remotely and locally; 13 spellings that leave the import
  on fail K-6 and the verdict, remotely and locally, each finding naming KI-146 and the initrd form where it is one; order,
  `--`, a bare word after `=no` and a quoted value do not hide it; the false values, in any case, are not counted, nor is a
  key with other case; other lines are not judged; the General entry drops the word; the reviewed keys say `counted`; the
  rule is not shadowed by `UNIT_CONTROL`.
- `tests/test_update_kargs.py`: an entry of 0.1.8 gets the word with the update; a value the user set by hand stays, as with
  bootc, and the new word comes after it, where systemd takes the last value.
- `tests/test_honest_machines.py`: `ujust tgos-restore-parameters` adds 16 words now.
- On the code before the change (dev 29c7627's `src/` with this change's `data/` and tests): 35 failed
  ([tests-on-old-code.txt](tests-on-old-code.txt)). Planted faults: 12 of 12 caught ([planted-faults.txt](planted-faults.txt),
  [tools/planted_faults.py](tools/planted_faults.py)).
- Whole suite: see E-241 in DEVELOPMENT.md.

## Review

An independent review (RV41, [review/REPORT.md](review/REPORT.md)) read systemd v262.1 and found no defect in the code.
Taken: RV41-3 (a test that the rule is not shadowed), RV41-5 (these records, the table in
`docs/protected-gaming-mode.md`, [UNTESTED] marks), RV41-6 (more order, quoting and case tests; a quoted `="no"` is not a
control, because any quote already fails a protected line), and the source comment now names v262.1 instead of systemd's
main branch. Recorded: RV41-1 (in a VM with vsock, `systemd-ssh-generator` adds `sshd-vsock.socket` without a credential;
such a boot is never `met`), RV41-4 (the base image's own units were not listed: the lab case checks them), RV41-8 (KI-146
stays open until the absence counts).

## Lab case E-242 (VIRTUAL, for the release thread)

On a 0.1.9 dev image that has this change, in a VM with swtpm, one VM at a time, within the owner's 8 GB limit:

1. Build a harmless unit as a credential, for example
   `-smbios type=11,value=io.systemd.credential.binary:systemd.extra-unit.tgos-cred-probe.service=<base64>`, where the
   unit is `[Unit]\nDescription=TGOS credential probe\n[Service]\nType=oneshot\nExecStart=/usr/bin/true\n[Install]\nWantedBy=multi-user.target\n`
   (or the plain `io.systemd.credential:` form with the unit text, if qemu's quoting allows it).
2. Boot the protected entry with it. Expect: `/proc/cmdline` has `systemd.import_credentials=no`; `journalctl -b -o cat |
   grep "skipping importing of credentials"` finds systemd's notice (in the initrd and after it); `systemctl status
   tgos-cred-probe.service` says the unit is not found; `/run/credentials/@system` has no `systemd.extra-unit.*`;
   `tgos status` K-6 passes.
3. Boot the General entry of the same deployment with the same credential. Expect: no such notice; the unit exists and ran
   (`systemctl status tgos-cred-probe.service`); `/run/credentials/@system/systemd.extra-unit.tgos-cred-probe.service` exists.
4. Update a 0.1.8 VM to the image (bootc and, with a layered package, the rpm-ostree path) and check that the staged
   protected entry gains `systemd.import_credentials=no` and the General entry does not.
5. On the built image, list what uses system credentials: `grep -rlE "ImportCredential|LoadCredential|SetCredential"
   /usr/lib/systemd/system /usr/lib/systemd/user` and note which units a protected boot would start (review RV41-4).

Record the result as E-242 with the level VIRTUAL.
