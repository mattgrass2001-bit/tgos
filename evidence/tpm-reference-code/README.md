# Two published flaws of many TPMs, and a proof that holds in spite of them (E-710, D-365 to D-367, KI-405)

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
| AMD (firmware TPM and Pluton in Ryzen) | [AMD-SB-7064](https://www.amd.com/en/resources/product-security/bulletin/amd-sb-7064.html), 2026-08-25 | AGESA versions, given to the board makers from 2026-05-08 on (for example ComboAM5 PI 1.0.0.F, 1.2.0.3k, 1.3.0.1b; ComboAM4v2 PI 1.2.0.12) | Only that a BIOS from before that day has no repair |
| Intel (firmware TPM) | [INTEL-SA-01372](https://www.intel.com/content/www/us/en/security-center/advisory/intel-sa-01372.html) and [-01371](https://www.intel.com/content/www/us/en/security-center/advisory/intel-sa-01371.html), 2026-09-09 | versions of the Management Engine | Yes, Linux shows that version. 16.1.38 to 16.1.41 stays open: the notice gives two numbers for two chipsets |
| Nuvoton (NPCT7xx) | [SA-006](https://www.nuvoton.com/support/security/security-advisories/sa-006/), [SA-007](https://www.nuvoton.com/support/security/security-advisories/sa-007/) | 7.2.4.1, and 7.2.5.1 and later (6726); 7.2.3.0 (6727) | Yes, from the TPM's version |
| ST | SB0081, [SA0080](https://www.st.com/resource/en/security_advisory/sa0080-applicability-of-security-vulnerability-tcg-vrt0011-on-stsafetpm-products-stmicroelectronics.pdf) | no TPM of ST has the first flaw; the second: ST33TPHF2X from 1.771 and 2.771, never ST33TPHF2E and ST33TPHF20 | Yes, for these |
| Infineon and others | none found | - | No |

## Was TGOS affected? Yes, by both

- The verifier took the opened credential as its only proof that the attestation key is in the TPM (`Verifier._admit`, INV-09). On a TPM with the first flaw that proof is worth nothing, and all other checks read what the attestation key has signed.
- It accepts only the RSA endorsement key ([D-123](../../docs/decisions.md#d-123)), and an answer had 120 s.

## What was built

The TPM also certifies its attestation key with three one-time keys ([D-365](../../docs/decisions.md#d-365)), an answer has 30 s ([D-366](../../docs/decisions.md#d-366)), and the player reads whether the TPM's maker names this firmware, which never
decides ([D-367](../../docs/decisions.md#d-367)). The messages are in [attestation-protocol.md](../../docs/attestation-protocol.md) §3.3, §4 and §7.

**Does it lock out good PCs?** The proof needs no list of good firmware. The TCG's profile for PC TPMs makes `TPM2_Import`, `TPM2_Certify` and HMAC keys mandatory
([1.06](https://cdn.trustedcomputinggroup.org/production/PC_Client_Specific_Platform_TPM_Profile_for_TPM_2p0_Version_1p06_pub_dfe1482304.pdf), also in 1.04 and 1.05). An unknown firmware version leads to a line of text and to nothing else. That a real chip does all three in time has to be
seen on the development PC before 0.9 is released ([roadmap](../../docs/roadmap.md), task 15).

## What was tried

| What | Result |
|---|---|
| A software TPM attests to a verifier that insists on the proof | `certified` each time, first with a new attestation key and then with the stored one. 0.6 to 0.8 s from challenge to answer, 0.1 s without the proof |
| 0.1.9 and the new version with each other ([program](old-and-new.py), [output](runs/old-and-new.txt)) | a PC with 0.1.9 gets `not_met`, and TPM-1 says to update TGOS; with `--key-proof-check report` it is accepted, and the result says `missing`; a new PC works with a verifier of 0.1.9 |
| 17 kinds of wrong statement in one of the three places, with both options, among them the two shapes that the TCG describes for a TPM with the flaw (`qualifiedName` equal to `name`, or empty) | all refused, each with its reason. The statements come from a simulated TPM |
| Answers of another session, of another TPM, in another order, one too few or too many | refused |
| The software TPM is asked to certify a key of which it has only the public half | it refuses by itself (0x12F). libtpms has not had the first flaw since 0.8.5 and 0.9.0, so this says nothing about a flawed TPM |
| An answer after the limit; one whose last byte is late over HTTP; one that is complete in time and waits for the verifier | refused; refused; accepted |
| The makers' versions as tables, on both sides of each border | as in the notices |
| 28 planted faults ([program](planted-faults.py), [output](runs/planted-faults.txt)) | each makes a test fail |
| All unit tests | 14,426 passed and 5 failed in the full run. The five were repaired (one only needs a machine that is not busy) and pass |

## What this does not show

- That a TPM with the first flaw answers as the TCG says. The proof stands on the TCG's word there.
- How fast a TPM with the second flaw decrypts. Three keys are about 6,100 decryptions, so 30 s are enough only while one takes more than 5 ms.
- The proof on any physical TPM, and how long it takes there.
- The warnings on a real PC of each maker.
