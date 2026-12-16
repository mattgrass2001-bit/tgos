# Audit 4, part A: the TPM side of PR 143 (E-246, D-123) on `dev` at `5d3df91`

Scope: what changed on the TPM side since the third audit (`git diff cd9ac0a 5d3df91 -- src/tgos/tpm/
src/tgos/verifier/service.py`): `structures.check_endorsement_key` (only the TCG RSA 2048 template L-1), the AK modulus
check (`check_attestation_key`), `ekcert._slow_key` and the walk's "already on the path" rule, and the new order in
`Verifier.create_session`, with `ek_pseudonym`.

Level of everything here: **UNIT**. A cloud container (Python 3.13, cryptography 50.0.1, 4 CPUs), no TPM, no VM, no lab.
The real verifier code runs, in-process and through its real HTTP handler; only the TPM's key operations are simulated
(the repository's `tests/test_ima_seal.py` `SimTPM` and `tests/test_tpm_identity.py` `Ek`). All certificates use
throw-away keys. What a real TPM does is marked THEORETICAL.

Proof tests: `/tmp/audit4/part-a/proof-tests/` (a `conftest.py` that reuses `tests/conftest.py`'s K-10 fixture and the
repository's helpers). Run from the copy of the checkout:

```
cd /tmp/audit4/part-a/repo && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider /tmp/audit4/part-a/proof-tests/
```

On `5d3df91`: **4 failed, 7 passed in 5.68 s** (the 4 failures are the findings; the 7 that pass are controls;
[output](proof-tests-on-5d3df91.txt)). As a check of the tests themselves, a scratch copy with a minimal fix for each
finding (an allow-list in `_slow_key`, an odd-modulus rule in `check_endorsement_key`, trust only with a matching
qualifiedSigner) passed all of them (9 of 9 at the time; the two `test_a4_sound.py` controls were added afterwards). That
scratch fix is not a proposal: its A4-3 part broke a `report`-mode harness test of the repository
(`tests/test_audit_ekcert.py::test_control_a_genuine_ek_profile_under_a_physical_anchor_is_met`), see A4-3.

No critical or high finding. No way was found to get `met`, `met_on_virtual_tpm` or `hardware_trust: physical` for a TPM
that should not have it, in either qualified-signer mode.

## Findings

| Id | Severity | Where | What | Proof test |
|---|---|---|---|---|
| A4-1 | low (CPU only) | `src/tgos/tpm/ekcert.py:624` `_slow_key`, used at `:1093` | The A-2 cost rule ignores only costly **RSA** keys. A TPM-supplied chain certificate with a **DSA** key whose p has 10,000 bits (OpenSSL's limit) still enters the pool. One failing check under it costs about 11 ms (RSA 2048: 0.03 ms). 5 self-issued DSA CAs and 11 such decoys make one session request cost 81 checks, 66 of them under 10,000-bit keys: **0.72 s of CPU**, more than the 0.50 s that A-2 reported before the fix. No CA key in `data/tpm-roots` is DSA. | `test_a4_session_cost.py::test_a4_1_a_chain_certificate_with_a_costly_dsa_key_is_ignored` |
| A4-2 | low (CPU only) | `src/tgos/verifier/service.py:713` (walk) before `:721` (`make_credential`); `src/tgos/tpm/structures.py:456` `check_endorsement_key` | **A refusal still comes after the chain walk, with no session created, so the per-address session limit never applies.** An L-1 EK area whose 2048-bit modulus is **even** passes `check_endorsement_key`. The verifier walks the chain, then `make_credential` raises `ValueError("Encryption failed")` (HTTP 400). Over HTTP with `max_sessions_per_client=1`, 4 such requests from one address all got 400 after 81 signature checks each (0.73 s each with the A4-1 chain). None got 429. With 8 attack threads (the per-address connection limit), 3.9 of the 4 cores were busy, while honest session requests stayed fast (median 0.5 ms, max 13.8 ms). | `::test_a4_2_a_request_refused_without_a_session_costs_no_signature_check`, `::test_a4_2_the_per_address_session_limit_never_counts_such_requests` |
| A4-3 | low (the A-1 effect, but only in `report` mode) | `src/tgos/tpm/structures.py:456` (compares the bytes the client sends); `src/tgos/verifier/service.py:818`, `:857` (the qualifiedSigner counts only in `enforce` mode); claim in D-123 and `docs/attestation-protocol.md` §5.2 | **The L-1 rule checks the area that the client presents, not the key in the TPM.** Only the AK's qualifiedSigner, which contains the EK's Name, ties those bytes to a TPM object. The verifier checks it only with `qualified_signer="enforce"`. The high-range RSA EK H-1 has L-1's nameAlg and symmetric definition. So a credential made for an L-1-shaped area that carries **H-1's modulus** is activated by the TPM's H-1 key. In `report` mode (the `Verifier` class default and `--qualified-signer-check report`), one simulated TPM with certified L-1 and H-1 keys gets `met`, `physical` and **two different pseudonyms**. In `enforce` mode (the `tgos verifier` default) the second attempt is `not_met` / `untrusted`. The repository's own `test_tpm2_report_mode_bytes_that_nothing_checks_mint_no_new_pseudonym` treats one pseudonym per TPM as a property of `report` mode too. | `test_a4_identity.py::test_a4_3_one_tpm_gets_one_pseudonym_whatever_it_presents[report]` (control: `[enforce]` passes) |

## A4-1: `_slow_key` covers RSA only

**What happens.** `_validate_ek_certificate` puts every strictly encoded `ek_chain` certificate into the candidate pool
unless `_slow_key` names a reason. `_slow_key` looks only at `rsa.RSAPublicKey`. Any other key type returns `""`. That
includes DSA, and also Brainpool P-512 (0.8 ms per check), Ed448 and secp256k1, none of which a stored CA uses. OpenSSL
verifies DSA with p up to 10,000 bits (`OPENSSL_DSA_MAX_MODULUS_BITS`). A key does not have to be valid to cost time:
an odd, non-prime p of 10,000 bits with a prime q of 256 bits (2^256 - 189, so that every r and s of a real signature is
below q and s can be inverted) gets past every early refusal to the modular exponentiation mod p. The check then fails,
after about 11 ms.

**Shape of the request (no TPM needed).** The leaf (EK certificate) is signed with an ordinary DSA 2048 key and its
issuer is named X. `ek_chain` holds 5 self-issued CAs named X under that key, each verifying the next, and 11 decoys named
X with a hand-made 10,000-bit DSA SubjectPublicKeyInfo. The walk takes one real CA at each of steps 1 to 5. At each of
its 6 steps it checks all 11 decoys, so 66 checks run under 10,000-bit keys and 81 in all. The "already on the path"
rule does not help: the decoys are never on the path. Measured for one request: 0.72 s of CPU (`create_session`, process
time), 0.71 s of it in the 66 decoy checks. A request built this way is 68 KB of JSON. Each decoy is 4 KB, well below the 16 KiB per-certificate limit and the 1 MiB
session body limit.

**Measurements** (UNIT, this container): 10,000-bit DSA decoy 10.8 to 11.1 ms per check, RSA 2048 0.03 ms
(`test_a4_1_control_one_decoy_check_costs_more_than_a_hundred_rsa_checks`). Key types allowed by the rule
([measurements/keycost.py](measurements/keycost.py), [measurements/dsabig.py](measurements/dsabig.py)): RSA 4096 0.08 ms,
P-521 0.40 ms, Brainpool P-512 0.81 ms, Ed448 0.16 ms, DSA 3072 0.86 ms, DSA 8192 4.4 ms, DSA 10,000 10.9 ms. DSA with
10,001 bits is refused at once by OpenSSL.

**Suggested fix.** Turn `_slow_key` into an allow-list for TPM-supplied certificates: RSA with e = 65537 and 2048 to 4096
bits, or EC on P-256, P-384 or P-521. Those are the only key types among the 404 certificates in `data/tpm-roots` that
load strictly (127 RSA 2048, 54 RSA 4096, 109 P-256, 78 P-384, 36 P-521, all RSA with e = 65537; this audit's count).
Everything else is ignored with a warning. A per-request budget of signature checks (for example 32) would bound the
remaining 81 x 0.4 ms. Add a DSA and a Brainpool case to `tests/test_tpm_identity.py`.

## A4-2: a refusal after the walk creates no session

**What happens.** `check_endorsement_key` compares every template field and then requires `bit_length() == 2048`. It
does not check that the modulus is odd. Every RSA modulus a TPM makes is odd. `create_session` then checks the challenge
and runs `validate_ek_certificate`, which never raises and walks the chain even when the leaf's key does not match the
EK. After that, `credential.make_credential` encrypts to the EK with RSA-OAEP. OpenSSL cannot set up Montgomery
arithmetic for an even modulus, so `cryptography` raises `ValueError("Encryption failed")`. The HTTP handler answers 400
(fail-closed, INV-21 holds). No session is stored, so `MAX_SESSIONS_PER_CLIENT` never counts the request. The A-2 record
says the old problem was exactly this: "no session was created, so the per-address session limit did not apply". Moving
the challenge check fixed one such refusal, not all of them.

**Effect.** With the A4-1 chain, one address can keep 8 requests of 0.73 s each running at all times, bounded only by
`MAX_CONNECTIONS_PER_CLIENT`, with no 429 ever. The request also works with the A-2 rule's own worst case (16 RSA 2048
CAs under one key, e = 65537): 81 checks before the refusal. With an odd modulus the same request creates a session
(control `test_a4_2_control_an_odd_modulus_request_is_counted_by_the_limit`), so an address gets at most 64 such requests
per `SESSION_TTL` (120 s). Load run ([measurements/load.py](measurements/load.py), [output](measurements/load.txt)):
8 attack threads, 24 requests in 4.5 s, 17.7 s of process CPU (3.9 of 4 cores), 0 sessions. A honest `create_session`
took a median of 0.3 ms alone and 0.5 ms during the attack (max 13.8 ms). As A-2 found, the CPU goes to the crypto, and
honest requests keep being served. Not run over a network or on the lab's verifier unit.

**Suggested fix.** (1) Do every cheap refusal before `validate_ek_certificate`. `make_credential` is one RSA public
operation (well under 1 ms), so it can run first. Or catch its error and refuse before the walk. (2) In
`check_endorsement_key`, also require an odd modulus (`rsa_modulus[-1] & 1`). (3) Optionally count a request refused
after the walk against the address, like an open session. Test: a request that creates no session makes no signature
check.

## A4-3: in `report` mode, the H-1 key passes as L-1

**What happens.** D-123 says the H-1 template "is a different key: it sets userWithAuth ... and its authPolicy is
PolicyB ..., so the comparison refuses it". That holds when the client presents H-1's true area. But the area is
client-supplied bytes. An attester can present the L-1 template fields with H-1's modulus. `check_endorsement_key`
passes, and `_same_key` matches H-1's genuine EK certificate (same n, e = 65537). `make_credential` encrypts the seed to
that modulus with RSA-OAEP, label "IDENTITY", SHA-256, and derives AES-128-CFB and HMAC keys. TPM2_ActivateCredential
with keyHandle = H-1 uses only the key's private part, its nameAlg (SHA-256) and its symmetric definition (AES-128-CFB).
H-1 shares both with L-1, so the TPM recovers the secret (TPM 2.0 Part 1 section 24, Part 3 TPM2_ActivateCredential;
THEORETICAL for a real TPM; the simulation does the same). The one place the EK's full public area enters is the AK's
Qualified Name: QN(EK) = H(TPM_RH_ENDORSEMENT || Name(EK)). An AK made under the real H-1 key carries H-1's Name, so in
`enforce` mode the quote fails (`not_met`, `untrusted`). In `report` mode, a mismatch is only recorded
(`quote.qualified_signer.matches: false, enforced: false`). Trust stays `physical`, and the result is `met` with
HMAC(SPKI(n_H1)), a second pseudonym.

**Reach.** Only a `Verifier` with `qualified_signer="report"`: the class default, documented "only for simulation
harnesses", and `tgos verifier --qualified-signer-check report`. `tgos verifier` enforces by default. The TPM must have
a certified H-1 key (NV 0x01C00012) next to L-1. The development PC's Intel PTT has none (RSA 2048, ECC P-256, ECC P-384
H-3 only, E-015). The ECC EKs cannot play this role (ECDH, not RSA-OAEP).

**Why it matters anyway.** D-123's reasoning and the protocol's sentence "One TPM therefore has one pseudonym" are
stated without the condition that the qualifiedSigner is enforced. The test suite pins the H-1 refusal only for the
honest H-1 area. Nothing pins that the qualifiedSigner check is what stops H-1 presented as L-1. A later change that
relaxes the qualifiedSigner check would silently turn the template rule into a check of bytes only.

**Suggested fix.** (1) Say in D-123, protocol §5.2 and INV-09 that the one-pseudonym property needs the qualifiedSigner
check (`enforce`), and why (the presented area is bound to the TPM only through the EK's Name in the AK's QN). (2) Add
the `[enforce]` case of `test_a4_3_...` to `tests/test_tpm_identity.py`, so the defence is pinned. (3) In `report` mode,
leave `ek_pseudonym` out of the result, or mark it unbound, when the qualifiedSigner does not match. Making trust depend
on the match in `report` mode too (the scratch fix) breaks the repository's report-mode harness tests, which use
placeholder signers.

## Checked and sound (attacks tried that held)

- **Pseudonym input:** HMAC over the SPKI of (n, 65537), so TPM2B_PUBLIC or bare TPMT_PUBLIC, and any re-encoding, give one value (code read, existing `test_tpm2_*`).
- **Accepted EK area bytes:** exactly 314 bytes. Every field but the modulus is fixed, and the exponent is read as written at offset 52. `parse_public` requires `len(unique) * 8 == keyBits`. So one TPM key has one accepted encoding (code read; offsets recomputed).
- **Other certified EKs:** the honest H-1 area, ECC P-256/P-384, RSA 3072, an explicit exponent 65537, other policy, attributes, nameAlg or AES-256 are all refused before any work (repository tests and the `setting` test here).
- **H-1 presented as L-1, `enforce` mode:** the quote's qualifiedSigner names H-1's area, so the result is `not_met` / `untrusted` (`test_a4_3_...[enforce]`, UNIT).
- **A second certified L-1 key per TPM:** none under the TCG profile. A maker's EK nonce or template (NV 0x01C00003/4) changes which L-1-shaped key is certified, not how many. ChangeEPS gives an uncertified key (code and record read; TPM side THEORETICAL).
- **Malformed challenge:** refused before any signature check (repository test, re-read; the order in `create_session` is capacity, sizes, key parsing, EK and AK rules, challenge, walk).
- **Refusal text:** the new refusals leak no state (fixed messages).
- **Self-issued loop:** each candidate is checked at most once per step, 81 at most for 16 certificates (measured).
- **The walk change refuses no genuine shape:** a key-rollover self-issued CA chains, and so does a root that the TPM sends self-signed before its cross-signed copy (`test_a4_sound.py`, both pass). With `cd9ac0a`'s walk the second shape failed with "certificate chain too long". The change removed a false refusal.
- **No forged path:** both new rules only remove candidates. Trust still comes only from the final anchor (code read).
- **`_slow_key` and stored keys:** stored and pinned intermediates are not filtered. Every RSA key among the stored certificates that load strictly has e = 65537 and 2048 or 4096 bits (repository test, recounted).
- **AK size (A-3):** the modulus itself must have at least 2048 bits. A genuine 2048-bit AK is accepted. A `keyBits` above the modulus size gives no gain (code read, repository tests).
- **INV-21:** the even-modulus `ValueError` becomes a 400, not a 500 or a crash (HTTP test). `_slow_key` swallows unreadable keys, and `validate_ek_certificate` still never raises.
- **Read-only checkout:** `/tmp/wt-audit4` was not modified (`git status` clean, HEAD `5d3df91`).

## Could not confirm

- **On-die or online EK certification after an EPS change (THEORETICAL).** Intel PTT's On-Die CA issues EK certificates
  inside the CSME, and AMD's fTPM certificates come from AMD's online service. If either certifies the new L-1 key after
  `TPM2_ChangeEPS`, or after a firmware TPM reset in the BIOS, one PC gets a new certified identity each time. D-123 says
  such a key "is not certified, as before". That was not checked against either maker.
- **TPMs that write the default exponent back (THEORETICAL).** `check_endorsement_key` needs the exponent field to be 0
  in the TPM's output. The TPM reference code and libtpms (the lab's vectors) leave it at 0. A TPM that returns 65537
  there would be refused for all its users. No real TPM's EK area is recorded (D-123: **[UNTESTED]**).
- **A maker's EK template in NV 0x01C00004 that is not L-1.** If a maker certified its RSA EK under another template,
  that TPM is refused. TGOS's agent would already fail on it before D-123, because it recreates the default template.
  None is known.
- **TPM-supplied chain certificates with legal but unusual RSA keys** (e = 3, or more than 4,096 bits) are now ignored.
  None is stored, and no genuine one was seen.
- **One PC, two TPMs.** A board with a firmware TPM and a header for a discrete TPM gives one PC two pseudonyms, by
  design ("one TPM, one pseudonym", not one PC). This is a limit of a ban by pseudonym, not a fault of the code.
- **Cost on the lab's verifier unit.** CPUQuota and MemoryMax were not checked. A4-1 and A4-2 were measured
  in-process and over loopback HTTP only.
