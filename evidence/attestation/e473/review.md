# Review of E-473 (/tmp/rev473, origin/dev...HEAD)

**Do not merge as is.** RE-1 to RE-3 each give PASS and exit 0 for evidence that should fail. Seen with tpm2-tools 5.6, OpenSSL 3.0.13, swtpm (VIRTUAL). Scripts: /tmp/review473/.

**RE-1, blocker: tools/check-evidence-files.py:262-270. The quote's PCR selection is never checked.**
tpm2_checkquote 5.6 takes the PCR labels from quote.pcrs, not from the signed selection (I believe this is CVE-2024-29039, fixed upstream in 5.7; from memory). `attack2.py`: a PC whose real PCR 4, 8, 9 are wrong extends the good digests into PCR 12, 13, 15, quotes `sha256:0,1,2,3,12+sha256:5,6,7,13,15+sha256:14` and labels the values 0-9,14. A genuine TPM signature gives "PASS firmware log", exit 0.
Fix: require the signed `pcrSelect` to be exactly one sha256 selection `ffff00`, the file's selection to equal it, and 32-byte values (or recompute pcrDigest). Add this as a test.

**RE-2, blocker: check-evidence-files.py:82,263. Replay passes the nonce check.**
`-q <hex>` is read as a file of that name first, and the tools run with cwd = the untrusted folder. `attack1.py` A: an old quote plus a file named after the new nonce, containing the old nonce, gives exit 0 (exit 1 without the file).
Fix: run the tools in an empty temporary directory with absolute paths. Fix the by-hand recipe too (evidence-files.py README).

**RE-3, blocker: check-evidence-files.py:213-217. The system CA directory is trusted besides --ek-roots.**
`attack5.py`: an EK certificate from a CA found only in `SSL_CERT_DIR` gives "PASS EK certificate's chain", exit 0. So a public web certificate for a software key would pass as a TPM maker's.
Fix: `-no-CApath -no-CAstore`, plus a test.

**RE-4, should fix: :195-201, :229, :158. Missing things exit 0.**
- openssl absent: SKIP, exit 0, although --ek-roots was given (the docs say 2).
- --ek-roots given, ek.pem/ek.der removed: SKIP, exit 0.
- ima.bin and SHA256SUMS removed: exit 0; the missing sums give no line at all.
Fix: exit 2 without openssl; FAIL without a certificate when roots are given; require ima.bin (or a flag) and SHA256SUMS. Report unlisted files.

**RE-5, should fix: :162-171. The IMA list passes in part.**
- A junk entry with PCR 12 inserted: "first 104 of 104 entries replay", exit 0.
- Quoted PCR 10 all zero: PASS "first 0 of 103", no boot_aggregate check. TGOS's verifier calls this missing (ima.py:259).
Fix: FAIL on entries outside PCR 10 and on bound == 0.

**RE-6, should fix: :248, :255. PASS wording overclaims.**
`a4b.py`: no TPM at all (software AK, self-made quote), with a real EK certificate and the right roots: all PASS, exit 0. The limit is stated in a NOTE, but the lines say "never leaves its TPM" and "the TPM says".
Fix: say "the key's public area claims…" and "the quote states…"; put the limit in the last line.

**RE-7, should fix: documents.**
- evidence/attestation/e473/README.md is missing; linkcheck reports 3 broken links (DEVELOPMENT.md, decisions.md, status.md).
- The E-473 row says 80 tests failed before; old-code-new-tests.txt says 88.
- Only run 1 of the planted faults (31/45) is recorded. My run on a copy: 43/44; the miss ("checkquote's failure is not seen") looks equivalent.
- D-218 and protocol §13 do not say that event data is not checked against digests: changed Secure Boot variable data still passes (by code reading).

**RE-8, note: :129, :229-236.** `read_bytes()[:MAX_IMA+1]` reads everything first. ima.bin as a symlink to /dev/zero ends in MemoryError. Other files are unbounded and symlinks are followed. Fix: refuse non-regular files and read with a limit.

**RE-9, note: tests/test_evidence_files.py:303-311, :338.** `words`/`value` are unused; only an empty PCR 11 record list is shown to pass, and the real-agent test accepts SKIP. No test gives non-empty records that must PASS. No test covers RE-1 to RE-5.

## Checked, nothing found
- **tcg.py:** the placeholders are zeros or the fixed `HCRTM`, so nothing D-181 withholds leaks. Variables, separators and actions that the parser binds are unchanged. I saw no verdict change in the verifier's readers (placeholders decode as empty).
- **evidence-files.py:** fixed file names, new folder only, O_EXCL/O_NOFOLLOW; I found no write outside the target. It does not verify signature or nonce, which is left to the checker.
- **Other checks:** bad AK attributes and a qualifiedSigner under another EK fail in the tests; an ECC certificate of another key fails in `attack5.py`; a quote with no sha256 bank fails (by code reading).
- tests/test_evidence_files.py: 135 passed. I did not run the whole suite.
