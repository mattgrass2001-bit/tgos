# Honest PCs that failed the check for reasons that were not theirs (E-910 to E-916)

2026-12-24 and 2026-12-29, for version 0.9. **Level: UNIT**, with TGOS's real agent and verifier and a TPM in software. No physical chip was tried. Genuine certificates that their owners published were read; they name single chips, so they are not stored here.

Six cases, all in 0.1.10 too:

| What failed | Whose fault it was | What happens now | Experiment |
|---|---|---|---|
| A TPM whose certificate is not strict DER (Nuvoton, Intel before the On-Die CA, some of AMD) was "not valid DER X.509" at every verifier | the chip maker's | The certificate is read, and its signature is checked over the original bytes | [E-910](#1-certificates-that-are-not-strict-der-e-910) |
| Several AMD processor families had no path to AMD's root | ours: the stored set lacked six issuing certificates | They are stored | [E-915](#2-amds-missing-issuing-certificates-e-915) |
| A withdrawal that could not be read was left out | the list keeper's | It refuses, and says so | [E-911](#3-a-withdrawal-that-cannot-be-read-e-911) |
| A verifier with an old list said that the player had exchanged the start files | the verifier keeper's | The text names both explanations and the list's age. It still fails | [E-912](#4-a-verifiers-old-list-e-912) |
| Without the chip maker's web service there was no proof | the service's | The PC keeps the certificate | [E-913](#5-the-chip-makers-service-e-913) |
| A processor without UMIP failed CPU-1, which TGOS baseline 1 counts | nobody's | A warning that names it | [E-914](#6-processors-without-umip-e-914) |

## 1. Certificates that are not strict DER (E-910)

Decision [D-465](../../../docs/decisions.md#d-465), [KI-540](../../../docs/known-issues.md), KI-541, KI-547.

DER has one way to write each thing. The library `cryptography` reads nothing else, and TGOS refused what it did not read. Three defects are known from genuine certificates:

| Maker | The defect | Where it was seen |
|---|---|---|
| Nuvoton | the parts of a name in another order than DER's | 13 of the 17 stored roots; each certificate that such a root signed repeats the name as its issuer. Keylime met it on a server's TPM ([issue 944](https://github.com/keylime/keylime/issues/944)) |
| Intel, before the On-Die CA | "critical: no" written out in extensions, and `cA FALSE` | a genuine certificate of a chip whose issuer is `TPM EK intermediate for SPTH_EPID_PROD` |
| AMD, issuer `TPMINTRM` | the two times without seconds | a genuine certificate from 2016 |

`ekcert.py` now writes a copy without these three defects and nothing else changed. The library reads the copy, as strictly as any certificate. The copy proves nothing: the signature must verify over the original bytes with the key of a stored or verified issuer, and every other rule holds.

**The genuine certificates, with the code before and after** (their own TPM's key taken from the certificate, because the chips are not here):

| Certificate | Before | After |
|---|---|---|
| Intel PTT (SPTH) | refused: `EncodedDefault ... Extension::critical` | accepted, physical, path to `TPM EK root cert signing` |
| AMD fTPM (`TPMINTRM`) | refused: `InvalidValue ... Time::UtcTime` | accepted, physical, path to `AMDTPM`; needs section 2 as well |
| Infineon SLB 9665 (RSA), SLB 9670 (RSA and ECC) | accepted | accepted |
| STMicro ST33HTPHAHB4 (RSA and ECC), ST33HTPHAHD4 (RSA) | accepted | accepted |
| STMicro ST33ZP24 for TPM 1.2 | refused | refused: a key of the old kind |

A name is also the same in another text type (`UTF8String`, `PrintableString`, `BMPString`), in every certificate on the path. The library reads it so and then asks for the same bytes when it checks the issuer, so a certificate that wrote its issuing CA's name in another type was refused below that CA and accepted
directly below a root. Eight of the stored issuing CAs of AMD and STMicro write their root's name so. No genuine endorsement certificate of this kind is known.

For Nuvoton no genuine certificate of a TPM 2.0 was found. The tests sign one under a key of their own with the name of each of the 13 stored roots, byte for byte.

**Both sides** (`tests/test_ek_not_strict_der.py`): certificates in each of the three forms are accepted, up to a whole proof with verdict `met`. Refused are: every such certificate with any one byte changed, one after the other; the corrected copy itself; another signer; another chip's certificate; a name with one part missing, twice or changed; a flag
that says TRUE or anything but FALSE; a time without a zone, without minutes or in another type; a length in a longer form; a second defect; a CA; another purpose; an unknown critical extension; and a revoked one.

## 2. AMD's missing issuing certificates (E-915)

[KI-548](../../../docs/known-issues.md). A TPM in an AMD processor does not send its issuer's certificate, and the verifier fetches nothing. Microsoft's package has the issuers of 18 families (RSA), and lacks others. We fetched six from AMD's address ([raw files](../../fetched/amd-ftpm-aia-2026-12-24/README.md)): `ZP`
(Zeppelin, the first Ryzen desktop processors), `CZ`, `ST`, `TPMINTRM`, and a second key each of `RV` and `SSP`. The key of the root that TGOS already stores signed all six, so they add no trust: a TPM that sent one of them was accepted before.

Not shown: that these are all. The addresses are known from other projects' files; AMD publishes no list. AMD's Pluton factory CAs (`DFID0001`, `008A0F00`, `00A60F11`) are signed by no stored root. AMD's address for revocations still answers with an error ([KI-145](../../../docs/known-issues.md)).

## 3. A withdrawal that cannot be read (E-911)

[D-466](../../../docs/decisions.md#d-466), [KI-545](../../../docs/known-issues.md). An entry of `boot-files.json` that cannot be read and may withdraw a kernel refuses that kernel, and every kernel where none can be told. K-10 and `tgos verifier` say that the list needs repair. `tests/test_boot_files.py` has the forms, and the
control: an entry that cannot be read and says nothing about a withdrawal costs no other entry its pass. A key that stands twice makes a list unreadable, in `deployments.json`, `kernel-modules.json` and `kernel-fixes.json` too, and K-11 is unknown while its list has an unreadable part. A withdrawal counts at any place in the
list, in each list of several, and for a kernel that it names with a wrong second digest or with its two digests exchanged. A list in a verifier's own folder is not replaced by the package's, whether it is damaged, a link to nothing, or beside a shim allowlist that is missing or damaged; the lists of GRUB builds and of kernel repairs neither. When the list, its folder or the disk behind it goes away while the verifier runs, the list is missing, and nothing passes until it is back; then the verifier judges as before, also by the lists that the folder never had.
A day of refusal under a misspelled key, twice in an entry or outside the entries is a mistake too. In the GRUB list of another installed version what can be read still counts: `tests/test_refusal_dates.py` has 32 mistakes beside a day of refusal, and with each of them K-1 refuses the build from that day on and not earlier. With a key twice in an entry such a list accepts no build, or a value that fails the checks would hide behind a second one. A list with the old time, size and number of its file is read again when it was written anew. The list of kernel repairs of a newer installed version that cannot be read no longer loses to an older one without a word: K-15 says of which version it is and does not pass (`tests/test_kernel_fixes.py`).
When a verifier's list of GRUB builds is damaged while it runs, the PC reads which list that is and that it says nothing about the PC, and not where the verifier keeps it (`tests/test_edge_units.py`). When the list of shim or GRUB builds is missing or empty, K-1 and MB-2 say so: before, the PC read that it started a program that TGOS does not know. The lists of shim and GRUB builds have no key for a withdrawal, and one that was written there was read past: a verifier does not start with such a list now, nor with such a list of well-known keys. When it has no list of shim builds it ends with exit code 2, because it reads that list once and would refuse every PC for as long as it runs. A key like `revoked` counts as `withdrawn` does. The tools refuse to write a list again that has a key twice, and
the `verify` commands of `tools/bootfiles.py`, `tools/deployments.py` and `tools/refvalues.py` stop on a key that the list does not have. The list of revoked TPM certificates follows the same rules (`tests/test_tpm_revocation.py`): it is not read with a key twice, it counts whatever state the index beside it is in, and so does each one of several that cover the folder, for every stored certificate. A key that it does not have makes it unreadable. Where a system's library refuses to check a signature over SHA-1, as eleven of the stored roots have it, the serial number and the issuer's name decide.

The three published lists have no such entry, before and after.

## 4. A verifier's old list (E-912)

[D-467](../../../docs/decisions.md#d-467), [KI-546](../../../docs/known-issues.md). `tests/test_maker_certificate_service.py` runs a PC with 0.1.8's start against a verifier whose list ends at 0.1.7, and against one that knows 0.1.8's kernel only with another initrd. Both say `not_met`, as before. The text said "it was exchanged or built on
this PC"; now it names the newest release in the list and both explanations, and the advice begins with the verifier. The signed check carries `newest_release`, `cause` and `unreadable`.
Two more such starts: a release with a GRUB that the verifier does not know, where K-10 compares nothing and points to MB-2 and K-1, and a kernel that was only signed again. In the first, MB-2 and K-1 spoke of a PC that had gone back to an older version; now their advice begins with the verifier's list of GRUB builds too, and the dashboard says that the service does not know this boot program. So does K-1's for a shim that the verifier's list does not name. On the PC itself K-1 says of a shim that its version's list does not name
that this can happen after a return to an older version, as it already did for GRUB, and what to do when the PC did not go back.

## 5. The chip maker's service (E-913)

[D-468](../../../docs/decisions.md#d-468), [KI-542](../../../docs/known-issues.md), KI-543. The real agent ran against a software TPM without a stored certificate. For most tests a stand-in for `tpm2_getekcertificate` writes what the real tool writes (read in its source, tpm2-tools 5.6 to 5.8). The real tool ran too, in version 5.6 and in the image's 5.8, against a web server on the same machine. No maker's service was asked.

- The second proof asks nobody and works while the service is away, also after a restart.
- After 30 days it asks once. While the service is away the kept certificate goes on being used.
- When a verifier refused the certificate, it asks again at the next proof; with `tgos session`, at the game's next question. A maker is asked at most once an hour in this way, also when the disk is full. When a better certificate is on the disk already, from another proof on the same PC, it is used.
- A maker that has none is asked at each proof, and in a game at most every ten minutes, because a question would wait for it each time.
- Where the tool knows no service of the TPM's maker, the error on the PC says that, and gives no advice to try again. Where the service answered, it does not send the player to the internet connection.
- Another TPM, a damaged file, or another chip's certificate in its place: the service is asked at once, and nothing false is sent.
- A TPM may hold its certificate inside an OCTET STRING. Keylime reads that form for "some hardware TPMs" and names none. The agent took it for no certificate, and reads it now.
- What Intel's service sends never arrived, because the tool writes an empty line in front of it. It does now.
- Version 5.8 of the tool spoils the service's answer when the TPM stores a certificate for its ECC key only: it reads that one first and writes as many bytes of its memory in front of the answer. With `-x` it leaves the TPM alone, and the certificate arrives, Intel's and AMD's. The tool then no longer says so when an Intel TPM made its key itself; the agent does
  ([program](certificate-tool.py), [output with 5.8 and 5.6](certificate-tool.txt)).

## 6. Processors without UMIP (E-914)

[D-469](../../../docs/decisions.md#d-469), [KI-544](../../../docs/known-issues.md). SMEP and SMAP stay required. A missing UMIP alone is a warning, unless `clearcpuid=` stands on the start line. The signed check lists what is missing, so that a server can still insist on it. A processor
with none of the three got no CPU-1 at all, and could meet the baseline; it fails now ([KI-549](../../../docs/known-issues.md)).

## The tests on the code before

The 21 changed or new test files ran against the code of `dev` without this change (`11779820`): 395 tests failed, 29 stopped with an error because what they call does not exist there, 2,362 passed and 13 were skipped. The ones that pass are the older tests of these files and the controls: what was
accepted or refused rightly before still is. With the change all pass.

## Planted faults

[The program](planted-faults.py) plants 342 faults, one at a time, and runs the tests of the file. All are caught. That was seen in parts, because the last ones came with the last repairs: of the first 261, 251 were caught at once. One changed nothing and was taken out, and better tests catch the other nine. Of 107 new or changed ones 104 were caught at once,
and better tests catch the other three. Of the last 28, new or changed with the last repairs, 27 were caught at once, and a new test catches the other one. The whole program was not run again on the last state.

## The review

Six independent reviews read the change and tried to break it with programs of their own: the real agent, `tgos session` and `tgos verifier` against TPMs in software, thousands of changed certificates and lists, and planted faults. A search for edge cases attacked it from the side of a wrong pass at the same time.
Most of what they found is in the sections above, as it is now. These points changed the design:

| Found | Answer |
|---|---|
| A list of another installed version with one mistake was put aside as a whole, and a build that it refuses from a day on passed K-1 again | What can be read counts: each missing repair and each day of refusal. A list with an entry that fails the checks accepts no build |
| The package's list took the place of a verifier's own one when that went away | A list that was there at the start stays the one that counts |
| A withdrawal counted only where the first entry of its kernel stood | It counts at any place, in each list, and with either digest or the version of the kernel |
| A certificate that a verifier refused was used for 30 days, and a game's session kept it for its whole length | The service is asked again, at most once an hour, and `tgos session` takes the new one at the game's next question |
| A processor with none of the three features got no CPU-1 at all | CPU-1 fails it |
| K-15 passed on an older list when the newer one could not be read | It names the version whose list it is and does not pass |
| The place where a verifier keeps its lists could reach a PC | Only the file's name does |
| After an outage of its folder of lists a verifier refused every PC until it was started again | The lists that the folder never had come from the installed version again |
| A missing list of boot programs was laid on the PC, which should install an update | K-1 and MB-2 name the list as the reason |
| Of two lists of revoked certificates the nearest alone counted | Each counts |

Before the merge a second search for edge cases attacked the finished change (E-916). It found nothing that the change lets pass wrongly, and 17 points that were wrong, unclear or missing beside it; each was checked a second time. Sixteen are repaired, with tests from both sides. The larger ones are the text types of names,
the certificate inside an OCTET STRING, the advice about a verifier's old list of GRUB builds, and a verifier that kept an empty list of shim builds until somebody started it again. The smaller ones: errors of the list of well-known keys name the file; K-14 goes on beside a damaged list that names the version elsewhere; the PC's own list
is not said to end at an older release; a path in the boot log cannot choose the advice; an answer of Intel's or AMD's service without a certificate in it does not send the player to the internet connection; `verify-grub` stops on the fields of a refusal outside a refusal; and `tools/first-start-report.py` reads the certificates that the verifier reads.

Two reviews then read these repairs, and one of the repairs was wrong: where a certificate wrote its CA's name in another text type, our own check of the signature took the library's place, and it accepted hashes that the library refuses (SHA-1, MD5). It never was in a release or on `dev`. The library checks every
signature below a CA itself now, and `test_which_signatures_count_below_a_ca_does_not_depend_on_the_names_text_type` compares the answers. Fifteen smaller points are repaired too, among them: a list of revoked certificates finds roots signed with SHA-1; a root with other bytes after its certificate loads as before; a verifier starts with a root
whose issuer's name the library cannot read; the text on how a CA is withdrawn was untrue for an issuing CA; and K-1's advice for a shim that a verifier's list does not name.

Two more looks at the state after that found no wrong pass either, and eight small points, all repaired: a list of revoked certificates beside a link was lost at a `..` later in the folder's name, a verifier did not start from a working folder that was gone,
a revoked serial number alone could drop another maker's root where the list names no issuer, two damaged indexes were named as one, `verify-grub` stopped at a deeply nested list, and three texts were untrue: on the way a root is withdrawn, on what a damaged index
changes, and on why K-10 compared no files.

No review found a way to pass with a certificate that is not the chip's, or with a changed one.
