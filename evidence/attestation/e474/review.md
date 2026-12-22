# Review of 970c353f..HEAD (E-474). All evidence is from lab vectors (VIRTUAL, swtpm). PoC: /tmp/review474/poc.py

**RD-1, blocker. tools/check-evidence-files.py:245-255: a forged SecureBoot variable or kernel command line gets PASS.**
`firmware_events` takes digest sizes from the log's own Spec ID event. tpm2_eventlog uses its built-in sizes, and TGOS rejects a mismatch. SM3 (0x0012) is not in `LOG_ALGS`, so its bytes are skipped and never checked.
Reproduced: declare `{0x0012: 2048}` in the Spec ID event and add an SM3 digest to one event. Its data is `forged + padding + u32(len(real)) + real`. tpm2 and this tool then read different data from the same event, with identical sha256 replays.
Result: exit 0, `PASS firmware log`, `PASS firmware event data`, while tpm2_eventlog prints `SecureBoot` = `00` (genuine: 01). The same works for `kernel_cmdline: forged ima=off`. `tcg.parse` rejects the log ("implausible digest size 2048").
Fix: require each declared size to equal the known size; refuse algorithms without a known size; refuse duplicate digests in an event (line 254 keeps the last one; TGOS rejects them) and `n == 0` or `n > 16`. Add this PoC as a test and a planted fault.

**RD-2, should fix. lines 278-293: changing what is not measured switches the check off.**
Event types and data prefixes are not in any digest. Both of these give exit 0 and PASS:
- Change the SecureBoot event's type to `EV_EFI_VARIABLE_BOOT` and flip its value.
- Replace a `kernel_cmdline: ...` event's data with `kernel_cmdline:\tfake`. It is then "unprefixed", so `None`.

TGOS's per-event rule returns the same, so this mirrors it, but the output and docstring (lines 20-21) say Secure Boot variables and GRUB's commands are checked. tpm2_eventlog still shows the changed variable.
Fix: FAIL a PCR 7 event that parses as a SecureBoot/PK/KEK/db/dbx variable but has an uncovered type. FAIL (or at least name) a PCR 8 `EV_IPL` whose data fits no rule; first confirm that genuine vectors have none. Otherwise narrow the wording.

**RD-3, should fix. lines 265-270, 306-312: injected events that the quote does not cover count as checked.**
Appending a self-consistent event to PCR 23 or PCR 30 (not quoted) gives exit 0, and the PASS count rises from 73 to 74. Its data can be any variable or command that hashes to its own digest, and a reader that does not filter by PCR would take it as verified.
Fix: count and vouch only for events in `BOUND_PCRS`; FAIL or name variable and GRUB events elsewhere.

**RD-4, note. tests/test_evidence_files.py.**
- "Reads the same as TGOS" (line 876) is tested only on genuine vectors. No test has a log the two parsers read differently, which is why RD-1 passed.
- The `grub-command` case flips the last byte, which is the trailing NUL, so the command text never changes. No case targets `kernel_cmdline:`.

**RD-5, note: possible false FAILs.**
- A tail shorter than 12 bytes of 0x00/0xff, which `tcg.parse` tolerates, fails here (tpm2_eventlog fails it too).
- Longer zero padding passes tpm2 but fails here. TGOS also rejects it.
- An error separator (the digest is of `00000001`, the data is error information, per PFP) would fail. An authority event measured as signature data only would also fail. TGOS's rule does the same in both cases; I have no real-hardware sample of either.

**Checked, nothing found**
- Empty digest list and sha1-only events: refused, because sha256 is required.
- Event, data and digest bounds: a truncated log FAILs.
- NUL stripping on actions and GRUB text: the digest still has to match one of the two exact forms.
- The type constants, GRUB prefixes and per-type rules match `tcg.check_event_data`.
- Types that D-181 withholds stay `None`; genuine stripped logs pass.
- StartupLocality and DRTM initial values.
- `tests/test_evidence_files.py`: 176 passed.
- Each planted-fault search string for the checker occurs exactly once. I did not run the planted-fault suite.
