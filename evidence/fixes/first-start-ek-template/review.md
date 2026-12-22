# Review of --ek-template (first-start-report.py), branch ek-local 2d538f9

Findings (appended as found):

## F1 (medium) The docstring under-reports what the TPM gets: tpm2_createek 5.8 starts three HMAC sessions
tools/first-start-report.py:45-47 says "--ek-template changes one thing in that ... so the TPM gets TPM2_CreatePrimary in the
endorsement hierarchy with its empty password, TPM2_ContextSave and TPM2_FlushContext" (and line 42 for the default run: "no object,
session or handle is created"). In tpm2-tools 5.8 a plain password (including the absent one) becomes an HMAC session unless the
global `-z/--pwd-session` is given:
- tools/tpm2_createek.c:490-515 calls tpm2_util_object_load_auth("owner", NULL), ("endorsement", NULL) and
  tpm2_auth_util_from_optarg(ectx, NULL) with flags.restricted_pwd_session = 0 (set only by `-z`, lib/tpm2_options.c:378-379).
- lib/object.c tpm2_util_object_load2 -> lib/tpm2_auth_util.c:473-475 "/* A hmac session will be created. */"
  -> handle_password_session(ectx, ...) -> start_hmac_session: tpm2_capability_get(TPM2_CAP_ALGS) and then
  tpm2_session_open -> start_auth_session -> Esys_StartAuthSession (unsalted, unbound, HMAC).
- tools/tpm2_createek.c:520-527 then closes the three sessions: lib/tpm2_session.c:359-362 flushes each (TPM2_FlushContext).
So the TPM really gets 3 x TPM2_GetCapability(TPM_CAP_ALGS), 3 x TPM2_StartAuthSession(HMAC), TPM2_CreatePrimary authorized
by an HMAC session over the empty endorsementAuth (not "its empty password", TPM_RS_PW), TPM2_ContextSave, and 4 x
TPM2_FlushContext (key + 3 sessions); in addition the kernel's resource manager (/dev/tpmrm0) itself sends TPM2_ContextLoad,
TPM2_ContextSave and TPM2_FlushContext around every command to virtualize the transient key and the sessions. Also: a file named
`owner` or `endorsement` in the cwd would be tried first as a context file (lib/object.c "1. Attempt objectstr as a file path for
context file" -> TPM2_ContextLoad); the fresh empty temp folder prevents that, which is worth saying since it is a reason for the folder.
None of these is unsafe (sessions and the transient key live only in the connection's space; the kernel flushes them when the fd
closes; the endorsement hierarchy is DA-exempt), but the docstring and the comment above EK_CREATE (lines 97-100) state a
command list that is wrong, which this project counts as overclaiming. Show: read the 5.8 sources named above
(raw.githubusercontent.com/tpm2-software/tpm2-tools/5.8/lib/tpm2_auth_util.c lines 436-477, lib/object.c lines 352-416).
Fix: either correct the text (list the sessions and GetCapability calls, "authorized by an HMAC session with the empty
endorsementAuth") or add `-z` to EK_CREATE (then it is no longer exactly the agent's call; the test at
tests/test_first_start_report.py `test_the_call_is_the_agents_...` would need to say why). Also save lib/tpm2_auth_util.c,
lib/object.c, lib/files.c (files_save_tpm_context_to_path) and lib/tpm2.c (tpm2_context_save) next to the two saved sources, since
the docstring's claims depend on them, not on tpm2_createek.c alone.

## F2 (medium) The privacy tests miss digests of the key other than the Name, and miss stderr
tests/test_first_start_report.py, test_the_key_its_area_and_its_name_never_reach_the_folder, searches the folder and stdout for
8-byte windows of the modulus, of sha256(area) (the Name's digest) and of sha1(area). Any other digest of the key passes, and stderr
is never searched (`capsys.readouterr().out` only). The exact line list in test_the_raw_file_has_each_field_of_the_template catches
additions to raw/ on the accepted path only. Planted faults that survive all 183 tests (reviewer's scratch script, not kept), (reviewer's scratch script, not kept);
each patches a copy of the tool and runs the test file):
- the row's text (report.md and the terminal) gets `"fp " + sha256(pub.rsa_modulus).hexdigest()` (tools/first-start-report.py:666):
  SURVIVED, 183 passed;
- raw/ gets that digest only when the key is refused (line 662, the `answer` for problems): SURVIVED;
- `print('debug modulus', pub.rsa_modulus.hex(), file=sys.stderr)` after ek_template: SURVIVED.
sha256 of the SPKI DER and sha384 of the area added to raw/ were caught, but only by the exact list on the L-1 path.
The docstring promises "the key's Name (or any other digest of it) ... are never written" (line 53-54). Suggested test: a
differential one. Run the report twice with two areas that differ only in the modulus (both 2048 bits, top bit set), once
accepted (L-1) and once refused (e.g. exponent 65537, and ECC with two different points), and assert that report.md, every file in
raw/, stdout and stderr are byte-identical between the two runs. That catches any function of the key (digest, prefix, fingerprint),
not only the three that are searched now.

## F3 (low) Without OUTDIR, a second run on the same day makes the key and then writes nothing
tools/first-start-report.py:804-813: with an OUTDIR argument the folder is checked before report() (line 804), but without one
report() runs first (and with --ek-template makes the key in the TPM) and only then `outdir(out)` refuses the existing default folder
first-start-<version>-<date>. Shown with a test that reuses the file's fixtures (reviewer's scratch script, not kept),
test_default_folder_exists_but_key_already_made): the second `main(["--ek-template"])` returns 2 and `ekpc.made == [1]`.
Not unsafe (the key is transient), but it is a TPM operation for nothing, and the order was harmless before this change because
every other check only reads. Fix: compute the default name's folder check before report() when it can be known, or at least
check `outdir()` again before check_ek_template runs.

## F4 (low) ek_checker's choice is not pinned by any test
tools/first-start-report.py:160-180. Two planted faults survive all 183 tests (reviewer's scratch script, not kept): removing the
`hasattr(mod, "check_endorsement_key") and hasattr(mod, "parse_public")` test (then a 0.1.8 installed structures.py would be
returned, the key would be made, and only afterwards an AttributeError would be caught as "the public area ... was not read"), and
dropping the fallback to /usr/lib/tgos/src. test_the_check_is_this_checkouts_loaded_under_its_own_name only covers the checkout
path, and test_without_check_endorsement_key_no_key_is_made replaces ek_checker with a stub. A test with a temporary tree holding a
structures.py without check_endorsement_key (I checked by hand: origin/main's structures.py in (reviewer's scratch script, not kept) gives ("", None))
would pin "no key without the check" end to end.

## F5 (low) Smaller docstring claims that are not exactly true
- Line 53: "tpm2_createek's output ... [is] never written": the first line of its stderr (200 chars) is written in the NOT SEEN row
  when it fails (line 654-655, the `first` line). Nothing secret is in it, but the sentence should say "stdout" (as create_ek_area's docstring does).
- Line 49-50: ek.pub and ek.ctx are "deleted afterwards": only if Python ends normally or by an exception. SIGTERM or SIGHUP
  (closing the terminal during the up to 120 s call) ends the process without running TemporaryDirectory's cleanup, and
  /tmp/tgos-ek-template-*/ek.pub and ek.ctx (root-only, tmpfs on Bazzite) stay until tmpfiles cleanup or the next start.
- Line 38 "It only reads, and writes nothing outside OUTDIR" and line 42 "no object, session or handle is created" are
  followed by "--ek-template changes one thing in that"; it changes three (an object, three HMAC sessions per F1, and files in a
  temporary folder).

## Checked and found sound (no finding)
- Persistent handle: `-c ek.ctx` -> tpm2_util_string_to_uint32 fails (lib/tpm2_util.c:97-122, value untouched, stays 0) ->
  tools/tpm2_createek.c:341/355 takes the context-file branch; EvictControl only runs for a number or "-". No path makes one.
- `-R`: lib/files.c files_save_tpm_context_to_path -> lib/tpm2.c:315-341 tpm2_context_save: Esys_ContextSave, then
  Esys_FlushContext for a transient handle (the kernel's virtual 0x80ffffxx handles are in the transient range). Any session or
  object left by a killed tpm2_createek is flushed by the kernel when /dev/tpmrm0 closes.
- No `-t`: set_ek_template (the NV reads of 0x01C00004/0x01C00003) only runs with -t (tpm2_createek.c:324). No NV read without it.
- Lockout: every authorization used is the correct empty one (endorsementAuthSet 0 checked first); the owner and EK sessions are
  never used to authorize anything. Even a wrong endorsementAuth could not count: the reference TPM exempts every permanent
  handle except TPM_RH_LOCKOUT from DA (ms-tpm-20-ref TPMCmd/tpm/src/main/SessionProcess.c IsDAExempted: "All permanent handles,
  other than TPM_RH_LOCKOUT, are exempt from DA protection"). The inLockout precheck is extra caution, not a need.
- Precheck format: tpm2-tools 5.8 tpm2_getcap.c:30 `prop_str(val) val ? "1" : "0"`, lines 276/284/300 print
  "  endorsementAuthSet:        %s" etc.; the regex `^\s+{k}:\s+([01])\s*$` matches exactly; the saved sources are byte-identical to
  upstream tag 5.8.
- Exponent offset: 20 000 random RSA areas (policy 0-69 bytes, null/aes/other symmetric, null/rsaes/rsassa/rsapss/oaep, sized and
  bare) give the written exponent every time (reviewer's scratch script, not kept), run with python3 -I).
- Loading by path: works under `python3 -I`; a checkout whose structures.py lacks check_endorsement_key gives ("", None) and no key.
- Default run: origin/dev's own test file passes against the new tool except the 3 test_usage cases whose usage line changed
  (139 passed, 3 failed); the only other difference is the new "Not done" bullet in report.md.
- Temporary folder: mkdtemp 0700, owned by root, empty, cleaned on normal exit, exceptions, KeyboardInterrupt and timeouts; sudo's
  env_reset drops TMPDIR, so it is /tmp (tmpfs on Bazzite). A fresh empty cwd also keeps tpm2-tools from loading a file named
  `owner` or `endorsement` as a context (lib/object.c step 1).
- Privacy in the code as written: parser errors name offsets and lengths only; the ECC path stops after authPolicy; stdout of
  tpm2_createek is dropped; the planted faults "first 6 bytes of the modulus", "sha384 of the area", "sha256 of the SPKI" and
  "ECC x in raw" are caught. Rule 4 scan of the diff: one false hit ("data->" in tpm2_getcap.c).

## Note (not a finding; the commit is marked wip)
No E-228 row in DEVELOPMENT.md yet, no README in evidence/fixes/first-start-ek-template/, and docs/physical-validation.md:235 and
docs/status.md:142 still call the tool "read-only" without the flag's exception. When they are written, they should say the flag
makes a transient key and sessions in the TPM (F1).

Verdict: not ready

1. medium, tools/first-start-report.py:45-47 (and 42, 97-100): the list of TPM commands is wrong. tpm2-tools 5.8 turns every absent
   password into an HMAC session (lib/tpm2_auth_util.c:473-475 "A hmac session will be created", unless the global -z), so
   tpm2_createek also sends 3 x TPM2_GetCapability(TPM_CAP_ALGS), 3 x TPM2_StartAuthSession and 3 more TPM2_FlushContext, and
   CreatePrimary is authorized by an HMAC session, not a password; the kernel RM adds TPM2_ContextLoad. Harmless, but an
   under-statement of what touches the owner's TPM. Show: read the 5.8 sources (tools/tpm2_createek.c:490-527, lib/object.c:352-416,
   lib/tpm2_auth_util.c:188-251 and 436-477, lib/tpm2_session.c:340-365). Fix the text or add -z; save those library sources too.
2. medium, tests/test_first_start_report.py (test_the_key_its_area_and_its_name_never_reach_the_folder): only the modulus,
   sha256(area) and sha1(area) are searched, and never stderr. Surviving planted faults (reviewer's scratch script, not kept), mut2.py): sha256 of the
   modulus in the row text (tools/first-start-report.py:666), the same digest in raw/ only when refused (line 662), the modulus
   printed to stderr. Fix: a differential test (two areas differing only in the modulus give byte-identical report.md, raw/, stdout
   and stderr) on the accepted and the refused path and for ECC.
3. low, tools/first-start-report.py:807-813: without OUTDIR the key is made before the default folder is found to exist; the second
   run the same day returns 2 after making the key (reviewer's scratch script, not kept) shows `made == [1]`, rc 2).
4. low, tools/first-start-report.py:160-180: ek_checker's hasattr test and its fallback to /usr/lib/tgos/src are not pinned; removing
   either survives all tests (reviewer's scratch script, not kept). Without the hasattr test a 0.1.8-only setup would make the key and then fail.
5. low, tools/first-start-report.py:38, 42, 49-50, 53: "tpm2_createek's output ... never written" (its stderr's first line is, on
   failure, line 654); "deleted afterwards" does not hold on SIGTERM/SIGHUP during the call; "changes one thing" when it changes
   three (key, sessions, temporary files).

## Answers (E-228)

| Finding | Answer |
|---|---|
| F1 (medium): the docstring's list of TPM commands is wrong | **Fixed.** The docstring, the comment above `EK_CREATE` and the README now list the 3 TPM2_GetCapability, the 3 HMAC sessions (TPM2_StartAuthSession), CreatePrimary authorized through the endorsement hierarchy's session, ContextSave, and the 4 TPM2_FlushContext. They also mention the resource manager's own context commands. `-z` was not added: the report's call stays the agent's own, so the report adds nothing to the TPM that an attestation does not already do. `lib/tpm2_auth_util.c`, `lib/object.c`, `lib/files.c`, `lib/tpm2.c`, `lib/tpm2_session.c` and `lib/tpm2_options.c` of tpm2-tools 5.8 are saved in `sources/`. |
| F2 (medium): the privacy tests miss other digests and stderr | **Fixed** as suggested. `test_two_tpms_whose_keys_differ_give_the_same_folder_and_output` runs the report with two keys that differ only in the modulus, or in the ECC point. It covers L-1, exponent 65537, H-1 and ECC, and checks that the folder, stdout and stderr are byte-identical. The privacy test also reads stderr now. The reviewer's three surviving faults are planted faults now, and each is caught (`mutants.txt`). |
| F3 (low): without OUTDIR, the key is made before the default folder is found to exist | **Fixed.** `report()` takes a function that checks the folder once the version's label is known, and makes the key only when the folder is usable. Tests: `test_a_folder_that_cannot_be_written_gets_no_key` and `test_an_outdir_with_files_gets_no_key`. |
| F4 (low): `ek_checker`'s choice is not pinned | **Fixed.** `INSTALLED` is now a module constant. `test_the_check_comes_from_the_checkout_else_the_installed_version` covers six combinations: a checkout and an installed tree, each with the new structures.py, with 0.1.8's, or with none. `test_with_only_0_1_8s_check_no_key_is_made` runs end to end. Three planted faults (no hasattr test, no fallback, installed first) are caught. |
| F5 (low): smaller docstring claims | **Fixed.** The docstring now says "tpm2_createek's standard output" and that the first line of its error output is written when it fails. It no longer says "changes one thing": it says what the flag adds. SIGTERM and SIGHUP during the call now raise SystemExit, so the temporary folder is deleted and the old handlers are put back. `test_a_stopped_report_still_deletes_the_temporary_folder` checks both signals, and two planted faults are caught. |
