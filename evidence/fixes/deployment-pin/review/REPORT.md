# Review of K-11 (commit 58974d8): findings RV40-1 ... RV40-8

Method: read the diff and systemd sources (/tmp/sd-src), ran tests/test_deployment_pin.py (111 pass), wrote attack tests in
/tmp/k11-review/ (test_rv.py, test_rv2.py, test_rv3.py, attack.py; conftest.py is a copy of tests/conftest.py, vectors is a symlink).
Nothing in the repository or git was changed.

## Findings

**RV40-1 (high, conditional) - K-10 PASS does not mean the initrd measures (policy/checks.py:802-807; policy/deployment.py docstring "initrd ... which measure").**
K-11 assumes every K-10-listed initrd runs systemd-pcrphase, so PCR 11 cannot be empty at the time root gets control. K-10 only checks
digests. data/reference/boot-files.json lists every published release, including ones whose initrd has no TGOS module and possibly no
pcrphase units at all (dracut includes them only with a module). Attack [UNTESTED on real boot, reasoning plus unit demo]: boot an
older listed release with `systemd.tpm2_measured_os=1` added to its kernel line (K-6 does not refuse the word; it only changes the
measured line). If that initrd leaves PCR 11 at zero, root extends `enter-initrd`, `tgos-deployment:composefs-verity:cfs-sha256:<listed digest>`,
`leave-initrd`, `sysinit`, `ready` itself. The log then replays, K-10 passes, measured_os is on, so K-11 = PASS for a deployment that nothing
mounted or measured. This is exactly the threat a pin is for (root of an earlier boot altered the deployment). Same hole if the initrd's
systemd runs `pcrextend --graceful` and the TPM is not usable in the initrd (no measurement, no error).
Fix: give each boot-files.json initrd entry an explicit `measures_pcr11` (or "pin module present") attribute that the lab has
checked, and make K-11 require the matched K-10 entry to have it. Until then say in the PASS text "assuming the initrd measures".
Also consider requiring the TGOS word to be listed with the initrd digest it belongs to.

**RV40-2 (medium) - K-11 does not require K-6 to pass (checks.py:798-810).** The docstring says "K-6 refuses SYSTEMD_FORCE_MEASURE", but
K-11 does not read K-6. Demonstration (test_rv.py): protected line + `systemd.tpm2_measured_os=1` + `SYSTEMD_FORCE_MEASURE=0`
gives K-6 FAIL and K-11 PASS. The same for `SYSTEMD_PROC_CMDLINE=...`, `rd.systemd.mask=systemd-pcrphase-initrd.service`,
`systemd.mask=...`, `systemd.setenv=SYSTEMD_FORCE_MEASURE=0`, and any unclean (quote/backslash) line. In each, systemd's initrd measures nothing
and PCR 11 can be forged, yet K-11 is green. The verdict is not_met because K-6 is counted, but K-11 is shown on its own in the dashboard
and in remote results. Fix: add `k6.status == PASS` as a precondition next to K-10 (pass `checks` entries by id instead of `checks[-1]`).

**RV40-3 (low) - fragile coupling `deployment_check(..., checks[-1])` (checks.py:1563).** It takes whatever check was added last as K-10. If
`add()` is reordered or `boot_files_check` is ever not the last add, K-11 judges the wrong check silently. Fix: look up by id.

**RV40-4 (low/note) - local-mode PASS trusts lists that root can add (deployment.py deployments_for, local_boot_files_sources).** `tgos status`
unions the deployments.json of every installed ostree deployment. Root can stage a deployment whose list names any digest, so a local PASS
shows nothing against root (the same trust assumption as K-10 locally). The local text should say "local: root-trusting; not evidence against a
local attacker". Also on a vTPM a local PASS carries no PHYSICAL/VIRTUAL label (CLAUDE.md rule 2); K-11 is not counted, so no `met` leaks, but the
PASS detail should name the TPM trust level or say "VIRTUAL" when the verifier knows it.

**RV40-5 (low) - judge() can raise on a lone surrogate (deployment.py ~line 214, `r.string.encode("utf-8")`).** Reached only if a Pcr11Record is built
by something other than strict JSON. Both Evidence.from_dict (strict_json_loads refuses unpaired surrogates, shown in attack.py) and
systemd_log.parse (utf-8 decode) rule it out today; a direct judge() call with such a record raises UnicodeEncodeError. Fix: `try/except UnicodeEncodeError`
-> "not a plain word" (defence in depth, since the exception would come after the session is consumed).

**RV40-6 (low/note) - wording.** (a) Title "Deployment pinned in PCR 11" and PASS text "mounted with fs-verity" present the initrd script's own word as
fact; the check shows only that the K-10-listed initrd claimed it (see RV40-1). Suggest "the initrd reported ...". (b) The PASS says nothing about the real root
actually being that deployment (no later cross-check, e.g. IMA/os-release); say so. (c) The docstring claim "K-6 refuses SYSTEMD_FORCE_MEASURE" is true but
irrelevant to K-11's result until RV40-2 is fixed. (d) `incomplete` (sticky bit) never changes the verdict when the replay matches; fine, but the
parse docstring suggests it is a lost-record signal: say it is informational only.

**RV40-7 (note) - systemd behaviour not covered by the cmdline rule.** SMBIOS Type 11 / fw_cfg / EFI system credentials (`systemd.extra-unit.*`, `systemd.unit-dropin.*`)
can add unit drop-ins in the initrd (to disable pcrphase) without a kernel-line word, so K-6 cannot see them. On bare metal this needs firmware/SMBIOS control;
in a VM the host. Record as a residual risk. The emergency-unit cap (`tgos-emergency`) relies on prototype units that do not exist yet; the claim that an
initrd shell cannot measure a forged word before `leave-initrd` is UNTESTED.

**RV40-8 (note) - K-11 PASS is downgraded correctly but K-11 FAIL is not touched.** In evaluate() the downgrade loops only change PASS/WARN/NA, so with an unbound log a
K-11 PASS becomes UNKNOWN (good), FAIL stays FAIL (fine, fail closed).

## What held (tried and failed to break)
- Quote paths: PCR 11 outside the quote selection, claimed value differing from the TPM's (quote breaks), unverified quote, short value: all give "not TPM-bound" (tests
  plus my reading of quoted_pcr11). Other banks are refused by usable_banks; a duplicate sha256 selection still binds the value through pcrDigest. The D-107 alternate path
  uses the claimed PCR 11 only inside a quote that must then verify, so PCR 11 stays bound; the value is never replayed from the firmware log.
- Replay: shortest-prefix binding cannot be forged without a SHA-256 preimage; extra records after the bound prefix are ignored; a digest not equal to SHA-256(word) fails; log
  with an unreadable, doubly keyed or non-integer "pcr" record is dropped and then fails to replay; root extending more words after "ready", a second `enter-initrd`, or
  `tgos-emergency` all fail.
- Command line vs systemd source: key spelling (dash/underscore) matches `proc_cmdline_key_streq`; `rd.systemd.tpm2_measured_os` is correctly ignored (mangle_word returns the "rd." word
  unstripped with flags=0); every occurrence must be true (systemd takes the last; conservative); empty value, quoted forms and unclosed quote are refused; parse_boolean
  spellings match. SYSTEMD_FORCE_MEASURE and SYSTEMD_PROC_CMDLINE words are refused by K-6 (but see RV40-2).
- Log fidelity vs tpm2-util.c: record shape (`pcr`, `digests[].hashAlg/digest`, `content.string`), plain SHA-256 of the word without HMAC for phase events,
  NvPCR records have no `pcr` key and are skipped; PCR 15 records (machine ID, file system UUIDs) are dropped before anything leaves the PC.
- Crashes: 1 MiB of nested `[`/`{` in the log gives a counted unreadable record, not an exception (strict_json_loads maps RecursionError to ValueError); FIFO, symlink, directory,
  oversize files are refused without blocking; from_dict rejects wrong types, bools as ints, 65+ records, uppercase hex, unknown keys and an error with records, and
  the existing test shows the session stays open on a refused body.
- Privacy/output: only PCR 11 sha256 + word (<=512 chars) are sent; no boot ID, timestamp or machine ID. Words shown in results go through shown() (printable ASCII, 60 chars); the
  unpinned reason is regex-limited; the list label shows only a file name and entry count.
