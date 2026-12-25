# Two published flaws of many TPMs: a proof that holds in spite of the first, and a time limit against the second (E-710, D-365 to D-367, KI-405)

2026-12-23. **UNIT**: TGOS's real programs with a software TPM (swtpm 0.7.3, libtpms 0.9.3) and tables made from the makers' notices. No physical TPM was used, none with a flaw was tried, and
no attack was written.

## What was published

On 2026-08-11 CERT/CC published two flaws of the Trusted Computing Group's reference code for TPM 2.0, on which most makers build their firmware. Everything below was read at the source on 2026-12-23.

| | CVE-2026-6726 (TCG VRT0010) | CVE-2026-6727 (TCG VRT0011) |
|---|---|---|
| What it is | an administrator of the PC can make the TPM vouch (`ActivateCredential`, `Certify`) for a key of which it holds only the public half | the time of an RSA decryption gives its content away, after about one decryption for each bit |
| What it breaks | "this key is inside a real TPM", the base of remote attestation | the secrets that a verifier encrypts to the TPM's RSA endorsement key |
| What the TCG asks of a verifier | attestation keys certified by an imported restricted HMAC key, and in each statement the comparison of the key's `name` with its `qualifiedName`: "not equal … if (and only if)" the key is inside. Holds on a TPM without the repair too | an elliptic-curve endorsement key, or a strict time limit with several challenges at once. Its example: at 100 ms for one decryption, 100 s leave more than half of the bits unknown |

Sources: [CERT/CC VU#431093](https://kb.cert.org/vuls/id/431093); the TCG's [advisory VRT0010](https://trustedcomputinggroup.org/wp-content/uploads/VRT0010-Advisory_Final-1.pdf) and its
[extended guidance for both](https://trustedcomputinggroup.org/wp-content/uploads/Extended-vrt0010-11-guidance_V1.pdf) (version 1, 2026-08-11).

What the makers say, and how TGOS uses it ([tpmrefcode.py](../../src/tgos/status/tpmrefcode.py)):

| Maker | Its notice | Repaired from | Can the PC tell? |
|---|---|---|---|
| AMD (firmware TPM and Pluton in Ryzen) | [AMD-SB-7064](https://www.amd.com/en/resources/product-security/bulletin/amd-sb-7064.html), 2026-08-25 | AGESA versions, given to the board makers from 2026-05-08 on (for example ComboAM5 PI 1.2.0.3k; ComboAM4v2 PI 1.2.0.12 for the desktop Ryzen 4000 and 5000). Some versions repair only the fTPM and not Pluton (1.3.0.1b). The desktop Ryzen 1000 and 2000 are not in the notice | Only that a BIOS from before that day has no repair |
| Intel (firmware TPM) | [INTEL-SA-01372](https://www.intel.com/content/www/us/en/security-center/advisory/intel-sa-01372.html) and [-01371](https://www.intel.com/content/www/us/en/security-center/advisory/intel-sa-01371.html), 2026-09-09 | versions of the Management Engine; the notices name no BIOS. The update comes with a BIOS or, on many boards, [as a download of its own](https://www.asus.com/global/support/faq/1047868/) | Yes, Linux shows that version; the Windows pre-check cannot read it. 16.1.38 to 16.1.41 stays open: the notice gives two numbers for two chipsets. It also puts the C230 chipsets into the row of C420 and X299 (11.13.6); TGOS judges a version by its own line (11.9.6 for 11.0 to 11.9) |
| Nuvoton (NPCT7xx) | [SA-006](https://www.nuvoton.com/support/security/security-advisories/sa-006/), [SA-007](https://www.nuvoton.com/support/security/security-advisories/sa-007/) | 7.2.4.1, and 7.2.5.1 and later (6726); 7.2.3.0 (6727) | Yes, from the TPM's version |
| ST | SB0081, [SA0080](https://www.st.com/resource/en/security_advisory/sa0080-applicability-of-security-vulnerability-tcg-vrt0011-on-stsafetpm-products-stmicroelectronics.pdf) | no TPM of ST has the first flaw; the second: ST33TPHF2X from 1.771 and 2.771, never ST33TPHF2E and ST33TPHF20, for which it names no update; the ST33K does not have it | Yes, but not for the ST33K, whose version numbers ST does not give |
| Infineon and others | none found | - | No |

## Was TGOS affected? Yes, by both

- The verifier took the opened credential as its only proof that the attestation key is in the TPM (`Verifier._admit`, INV-09). On a TPM with the first flaw that proof is worth nothing, and all other checks read what the attestation key has signed.
- It accepts only the RSA endorsement key ([D-123](../../docs/decisions.md#d-123)), and an answer had 120 s.

## What was built

The TPM also certifies its attestation key with three one-time keys ([D-365](../../docs/decisions.md#d-365)), an answer has 30 s ([D-366](../../docs/decisions.md#d-366)), and the player reads whether the TPM's maker names this firmware, which never
decides ([D-367](../../docs/decisions.md#d-367)). The messages are in [attestation-protocol.md](../../docs/attestation-protocol.md) §3.3, §4 and §7.

**Does it lock out good PCs?** The proof needs no list of good firmware. The TCG's profile for PC TPMs makes `TPM2_Import`, `TPM2_Certify` and HMAC keys mandatory
([1.06](https://cdn.trustedcomputinggroup.org/production/PC_Client_Specific_Platform_TPM_Profile_for_TPM_2p0_Version_1p06_pub_dfe1482304.pdf), also in 1.04 and 1.05). An unknown firmware version leads to a line of text and to nothing else. That a real chip does all three in time was
seen on the development PC ([below](#on-a-real-chip-e-848)).

## What was tried

| What | Result |
|---|---|
| A software TPM attests to a verifier that insists on the proof | `certified` each time, first with a new attestation key and then with the stored one. 0.6 to 0.8 s from challenge to answer, 0.1 s without the proof |
| `tgos session` ([D-350](../../docs/decisions.md#d-350)), which proves the PC again every few minutes during a game ([program](session-times.py), [output](runs/session-times.txt)) | `certified` for each of 8 questions. From the second one on 0.8 s each, without the key proof 0.2 s |
| 0.1.9 and the new version with each other ([program](old-and-new.py), [output](runs/old-and-new.txt)) | a PC with 0.1.9 gets `not_met`, and TPM-1 says to update TGOS; with `--key-proof-check report` it is accepted, and the result says `missing`; a new PC works with a verifier of 0.1.9 |
| 17 kinds of wrong statement in one of the three places, with both options, among them the two shapes that the TCG describes for a TPM with the flaw (`qualifiedName` equal to `name`, or empty) | all refused, each with its reason. The statements come from a simulated TPM |
| Answers of another session, of another TPM, in another order, one too few or too many | refused |
| The software TPM is asked to certify a key of which it has only the public half | it refuses by itself (0x12F). libtpms has not had the first flaw since 0.8.5 and 0.9.0, so this says nothing about a flawed TPM |
| An answer after the limit; one whose last byte is late over HTTP; one that is complete in time and waits for the verifier | refused; refused; accepted |
| The makers' versions as tables, on both sides of each border | as in the notices |
| 42 planted faults ([program](planted-faults.py), [output](runs/planted-faults.txt)) | each makes a test fail |
| All unit tests | 14,426 passed and 5 failed in the full run before the second review. The five were repaired (one only needs a machine that is not busy) and pass. After the review the files of tests that touch the changed code ran again. Joined with the other changes of that day (#293, #310 to #314, #317): 15,152 passed and 1 failed, a made-up result without the key proof in a test of #312; it is repaired and passes |

## On a real chip (E-848)

On 2026-12-25 the development PC attested twice to a verifier on the same PC, over loopback, with the pre-release `dev-ge6ac8ea` of 0.9 on both sides and the lists of its image (PHYSICAL; the TPM is Intel's PTT). The verifier accepted physical TPMs only.

| | Verdict | `attestation_key` | From the challenges to the answer |
|---|---|---|---|
| 1 | `met` | `proof` `certified`, `enforced` true, no problems | 2.26 s |
| 2 | `met` | `proof` `certified`, `enforced` true, no problems | 2.22 s |

`tgos verify-result --require-met` accepts both signed results. All 15 counted checks passed. The TPM had the same persistent handles before and after each run, a failure counter of 0, no lockout, and no session or object left in it.

The signed results and the verifier's log stay private, because they identify the PC. **Not shown:** any other TPM, a TPM that is known to have one of the flaws, the time of a single decryption, and whether two seconds of work for the TPM can be felt in a game (`tgos session`).

## A second review, and what it changed

It looked from four sides (the verifier's judgement, time and protocol, the notes about firmware, the claims in the documents) and found no way to get a wrong `met`. It found these faults, all repaired, each with a test where a program was wrong:

- **The agent's TPM took any key that the verifier sent.** The verifier's answer is not signed, so whoever sits on an unprotected line could have made the TPM count one wrong try for each attestation, up to a lockout. Now the agent accepts only a key of exactly the kind that
  TGOS's verifier makes; with the software TPM a wrong use of such a key counts nothing.
- **The lab's release test would have failed for 0.9**, because it attests the version before to the new verifier and wanted "met". It now wants `not_met` for the missing proof alone, and `certified` for the new version.
- The lab's case P-04 waited for the end of the session, so it could not show the limit of 30 s.
- Check TPM-2 failed for a certificate that names its maker in an unusual form, and said `pass` for a version that nothing proves.
- The notes sent owners of a separate chip and of an Intel PC only to a BIOS update, and one did not name the BitLocker key.
- TPM-1 still said "proven" where an operator accepts a missing proof, and some documents claimed more than was shown.

A third review, by somebody who had built neither part, read the state before these repairs: the proof and the time limit hold. It also ran two attestations with the desktop's own tpm2-tools (5.8; the tests here use 5.6), both `certified`, and showed that
a TPM uses the verifier's key for nothing but statements of its own. It found six things. Two are in the list above (TPM-2 and "proven"). The other four are repaired as well:

- **The reader of a result did not learn that the proof was missing.** An operator can accept that (`--key-proof-check report`), and a verifier before 0.9 has no such proof; `tgos verify-result --require-met` said "met on a physical TPM" all the same. Now it names every result whose
  proof is not `certified`, `--require-met` and `--require-baseline` refuse it, and its pseudonym is not marked as bound.
- A session without challenges would have counted as proven. No program makes one.
- AMD's notice names only the second flaw for two rows of processors (the module says so now), and [D-365](../../docs/decisions.md#d-365) did not say why TGOS leaves out the TCG's label "IDENTITY2".

## What this does not show

- That a TPM with the first flaw answers as the TCG says. The proof stands on the TCG's word there.
- How fast a TPM with the second flaw decrypts. Three keys are about 6,100 decryptions, so 30 s are enough only while one takes more than 5 ms.
- The proof on any physical TPM, and how long it takes there.
- The warnings on a real PC of each maker.
