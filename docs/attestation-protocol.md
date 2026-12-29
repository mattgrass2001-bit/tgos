# TGOS Attestation Protocol

This document specifies the evidence exchanged between the TGOS attestation **agent** (attester) and the TGOS
**development verifier**, the cryptographic bindings that make a single quote meaningful, and the exact failure
semantics. It describes the code of TGOS 0.1.9; what is not in release 0.1.8 is marked "since 0.1.9". The
files: [evidence.py](../src/tgos/evidence.py),
[verifier/service.py](../src/tgos/verifier/service.py), [agent/agent.py](../src/tgos/agent/agent.py),
[cli.py](../src/tgos/cli.py), [attestconf.py](../src/tgos/attestconf.py), [tpm/quote.py](../src/tgos/tpm/quote.py),
[tpm/credential.py](../src/tgos/tpm/credential.py), [tpm/ekcert.py](../src/tgos/tpm/ekcert.py),
[eventlog/tcg.py](../src/tgos/eventlog/tcg.py), [eventlog/ima.py](../src/tgos/eventlog/ima.py),
[eventlog/systemd_log.py](../src/tgos/eventlog/systemd_log.py),
[policy/measured.py](../src/tgos/policy/measured.py), [policy/checks.py](../src/tgos/policy/checks.py),
[policy/bootfiles.py](../src/tgos/policy/bootfiles.py), [policy/deployment.py](../src/tgos/policy/deployment.py).

**Status:** the protocol is **[VERIFIED against a genuine (virtual) TPM]** end-to-end: credential activation
cross-checked against a real swtpm (DEVELOPMENT.md E-009), and full remote attestation of the TGOS 0.1.7 image with the
0.1.7 verifier (E-057). All attestations in the lab used a **virtual** TPM and are labeled so. One PC with a **physical**
TPM (Intel PTT) has been attested while it ran TGOS 0.1.7: `met`, `hardware_trust` `physical`. The verifier ran on the same
PC (E-064, [record](../evidence/physical/first-start-2026-12-10.md)). On the same PC and TPM the security suite's tests that
need no restart passed, 13 of 13, among them another TPM's keys and secrets, replayed, late or changed evidence, a smaller
quote and a forged result (E-067, [record](../evidence/physical/security-2026-12-11.md)). Before E-064, two parts had been
checked from the same PC's Windows: the EK certificate chain (E-015), and the replay of
the firmware's event log, which equals the TPM's PCR values (E-053). Neither is an attestation of TGOS.

The verifier is explicitly a **development** verifier (decision D-004). Its results are **not** an Epic / Easy
Anti-Cheat / BattlEye / RICOCHET decision; every result carries that disclaimer.

---

## 1. Design in one paragraph

The verifier sends a random secret sealed to the machine's Endorsement Key and bound to the Attestation Key's
Name (TPM2_MakeCredential). Only the TPM that holds that EK can recover it, and one without the flaw CVE-2026-6726 does so only for
an AK that it holds (TPM2_ActivateCredential). For 0.9 the TPM also certifies the AK with three one-time keys of the verifier
(TPM2_Certify), which shows on every TPM that the AK lives in it (residency, [D-365](decisions.md#d-365)). The agent derives the quote
nonce from the recovered secret, so the `TPM2_Quote` is by that AK and fresh
(the verifier chose the secret this session). The verifier replays the TCG event log and the IMA list, requires them to
reproduce the TPM-signed PCR digest, interprets only digest-bound event data, runs the shared policy engine, classifies
the TPM as physical/virtual/untrusted from its EK-certificate chain, and returns an Ed25519-signed result.

---

## 2. Endpoints

HTTP/JSON, served on `127.0.0.1:8080` by default ([verifier/service.py](../src/tgos/verifier/service.py)
`serve`). Guests in the lab reach it at `http://10.0.2.2:8080`. The verifier itself speaks plain HTTP over IPv4; TLS needs
a reverse proxy in front of it. Since 0.1.9, on the same PC the agent uses `http://127.0.0.1:8080` without
`--allow-insecure-http` only when the verifier runs as root or as the agent's own user (§7b,
[D-070](decisions.md#d-070)).

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/v1/verifier` | verifier identity: name, version, disclaimer, Ed25519 public key, `require_physical_tpm`, `qualified_signer_check` (`enforce` or `report`), for 0.9 also `key_proof_check` (`enforce` or `report`) and `answer_limit` (seconds), and the limits in force (§2.1): `max_connections`, `max_connections_per_client`, `max_appraisals`, `max_open_sessions`, `max_sessions_per_client`, `max_body` (`session_request`, `evidence`); since 0.1.9 also `store_limit` and `audit_log` (`limit`, `rotated_files_kept`) |
| `GET` | `/healthz` | liveness |
| `POST` | `/v1/sessions` | step 1 — enroll EK/AK, receive a MakeCredential challenge |
| `POST` | `/v1/sessions/<id>/evidence` | step 3 — submit evidence, receive a signed attestation result |

### 2.1 Limits

The path is routed before any byte of the body is read, and an unknown path is never parsed. Before the JSON parser runs,
a scan that takes linear time for every body bounds the structure.

| What | Limit (option of `tgos verifier`) | Beyond it |
|---|---|---|
| Request body | session request 1 MiB; evidence 32 MiB (it carries the IMA list) | `413`; a body of up to 4 times the limit is drained, so that the client reads the reason |
| JSON structure of a session request | depth 8; 64 arrays and objects; 4,096 separators; 4,096 strings; 1,024 escapes; ASCII only | `400`, never parsed |
| JSON structure of evidence | depth 32; 20,000 arrays and objects; 250,000 separators; 250,000 strings; 65,536 escapes; ASCII only | `400`, never parsed |
| Open sessions, in total | 1,024 (`--max-open-sessions`) | `503` |
| Open sessions per client address | 64 (`--max-sessions-per-client`, default 1/16 of the total) | `429` |
| Connections served at once, in total | 16 (`--max-connections`) | `503` at once |
| Connections served at once per client address | 8 (`--max-connections-per-client`, default half of the total) | the connection waits up to 10 s until another one of its address ends, then `429`; from the 33rd simultaneous connection of one address on, `429` at once |
| Evidence parsed and appraised at once | 2 (`--max-appraisals`) | waits up to 60 s, then `503`; for 0.9 the time for an answer in this session is then over, and the PC attests again with a new one |
| PCR selection of a quote | the SHA-256 bank only; `sizeofSelect` at most 3 (PCR 0 to 23); no bank twice; only hash algorithms TGOS can name (at most as many entries as the 7 known algorithms) | `400` "(session left open)"; nothing is signed (§5.1, §6) |
| `MokListRT`, `MokListXRT` and the PCR 7 `devdb` policy | 4096 entries each are read; SB-3 names at most 32 and counts the rest | SB-3 fails: the entries cannot be judged, so they are not shown to be well-known |
| The platform key (PK), read for SB-1's test-key rule (since 0.1.9, [D-117](decisions.md#d-117)) | 16 entries (a PK holds one) | SB-1 says the key was not checked; never a finding |
| IMA list | 300,000 entries (a genuine SHA-2 list that fits into 32 MiB has at most about 286,000) | the list is rejected: no IMA seal, PCR 10 cannot be derived, and TPM-1, MB-1 and MB-2 fail (§6) |
| EK certificate and each `ek_chain` certificate | at most 16 KiB each, checked after base64 decoding and before anything else in the request is parsed (RE-5) | `400` "ek_certificate too large ..." (the session is not created); an OBJECT IDENTIFIER over 64 bytes, or a sub-identifier over 19 bytes, inside a certificate is a problem and the result is `untrusted` |
| Certificate subject and issuer in SB-2, SB-3, K-1 and `boot.authorities` | cut to 256 characters (RP-2); a cut text ends with "... [N characters]" | a reader of the signed result must not expect the full name |
| Per-event lists in MB-2, K-1, SB-2 and `boot.authorities` | texts that differ only in their event numbers are named once, "(and N more like it)"; at most 20 kinds, each cut to 1,024 characters, and one item counts the rest; MB-2's `boot_apps` names the first 20 paths and `boot_apps_total` counts them, SB-2's `authorities_total` the authorities (since 0.1.9; KI-112, E-215) | display only: the checks' results, the verdict and the remediation read every event |
| Measured command line | the first 16 KiB are read; the kernel accepts 2,047 bytes | malformed: MB-2, K-2, K-3, K-4, IO-1 and K-6 fail |
| Time to deliver a request | 30 s per socket operation, 120 s in total | connection closed |
| Session | single use; the answer must be complete within 30 s of the challenges (for 0.9; `--answer-limit`, at most 60; [D-366](decisions.md#d-366)); 120 s up to 0.1.10 | `400` |
| Disk (since 0.1.9): evidence and signed results kept in `<state>/results/` | 1 GiB in all (`--store-limit`, in MiB; [D-108](decisions.md#d-108)) | the oldest files are removed first; an evidence body larger than the whole limit is not kept (the appraisal still runs); the audit record says what is kept |
| Disk (since 0.1.9): `<state>/audit.jsonl` | 64 MiB, then renamed to `.1` (three old files kept); each field cut to 300 characters and 10 list items | the oldest audit file is removed |

`503` means that the verifier is at its limit, `429` that this client address is at its own. Both carry `Retry-After: 5`. Since 0.1.9 a
verifier that cannot write its records answers `503` too, with `Retry-After: 60`. The age of a session is counted from the machine's start (since 0.1.9, [KI-201](known-issues.md)), not by the wall clock.
None of them is a verdict: nothing is signed. A session that was open stays open for as long as an answer in it is accepted (30 s for 0.9), except after a `503` for
records: the evidence that could not be stored has used its session up. The agent starts again with a new one.

**Strict JSON.** A request must be strict JSON: a key twice in one object, a number that is not finite (`NaN`, `Infinity`,
`1e999`) and nesting that is too deep are refused with `400`. The verifier signs and sends strict JSON only. The agent and
`tgos verify-result` read the verifier's answers and files the same way (since 0.1.8, audit VER-3 to VER-5). The agent prints the
reason (exit code 2) and does not retry by itself. Since the second round of the audit fixes (E-095, RV-1 to RV-3), strict
also means: no unpaired surrogate (RFC 7493, I-JSON, section 2.1; a request with one gets `400`, and the answer of a verifier
with one is refused by the agent, exit 2, nothing saved), and every base64 field (the signature, the keys, the evidence's
fields) exactly as `base64.b64encode` writes it: the standard alphabet, `=` padding, unused bits zero. A text with another
spelling is refused, also a pinned key (`tgos attest` refuses it before any TPM work).

**Client address** means the IPv4 address. All of 127.0.0.0/8 counts as one, because a local process can use any of it.
Machines behind one NAT share that address's limits, and so do all lab guests, which QEMU shows as 127.0.0.1. A session
is open only while its attestation runs (0 or 1 s, counted in whole seconds, in 87 lab attestations with virtual TPMs),
so 64 sessions mean 64 attestations at the same moment. 32 simultaneous evidence uploads from one address were all
served ([measurement](../evidence/fixes/round4b/protocol/psess_nat_burst.txt)).

**Behind a reverse proxy** every client has the proxy's address. Start the verifier with
`--max-sessions-per-client 1024 --max-connections-per-client 16` (the global limits, which switches the per-address limits
off) and limit clients in the proxy.

**What these limits do not stop:** two client addresses together can occupy all connection slots, and 16 can fill the
session table. CPU time per address is not limited. The disk limits ([D-108](decisions.md#d-108)) keep the state directory
bounded, but a client that sends enough pushes older evidence, results and audit lines out. A verifier on a public network
needs a proxy with its own limits ([threat-model.md §4.5](threat-model.md#45-development-verifier)).

---

## 3. Round trip 1 — session creation (EK/AK enrollment + challenge)

### 3.1 Request `POST /v1/sessions`

```json
{ "ek_public": "<b64 TPM2B_PUBLIC>",
  "ek_certificate": "<b64 DER X.509>",   // null if the TPM has none: tgos verifier then refuses the session
  "ek_chain": ["<b64 DER X.509>"],       // optional, at most 16 certificates of at most 16 KiB each
  "ak_public":  "<b64 TPM2B_PUBLIC>",
  "challenge": "<b64, 8 to 64 bytes>",   // optional: the relying party's own nonce (tgos attest --challenge <hex>)
  "session_binding": "<b64, 32 bytes>" } // optional, in place of challenge: ties the result to one player's connection (tgos session, §7c)
```

- `ek_public` — the EK recreated deterministically from the TPM's endorsement seed (`tpm2_createek -G rsa`).
- `ak_public` — a **restricted signing** AK created as a child of the EK
  (`tpm2_createak -C ek.ctx -G rsa -g sha256 -s rsassa`). The quote must name it:
  TPMS_ATTEST.qualifiedSigner = QN(AK) (§7 step 3a). The agent keeps its wrapped blobs, not a TPM handle. Up to 0.1.8 it
  keeps one AK for every verifier in `/var/lib/tgos`; since 0.1.9 one per verifier, in `/var/lib/tgos/aks/` under a digest
  of the verifier's URL ([D-182](decisions.md#d-182), E-380). A verifier is its URL's scheme, host, port and path, after
  normalization; a URL with a query or a fragment is refused.
- `ek_certificate` — read from TPM NV (`0x01c00002`, RSA), since version 0.9 also when it stands there inside an OCTET STRING. Some fTPMs store none. The agent then asks the TPM vendor's
  service (`tpm2_getekcertificate`), unless `ONLINE_EK_CERT=no` is set in `/etc/tgos/attestation.conf` (since 0.1.9 the
  lookup also stays off for a file the parser cannot read fully, unless it says `ONLINE_EK_CERT=yes`). Since version 0.9 the agent
  keeps the answer for this TPM and asks again after 30 days; without an answer the kept one goes on being used, and after a verifier's refusal it asks at the next proof, at most once an hour ([D-468](decisions.md#d-468))
  ([agent.py](../src/tgos/agent/agent.py) `prepare_keys`).
- `ek_chain` — certificates the TPM itself stores for its EK chain (NV `0x01c00100` to `0x01c001ff`; Intel On-Die CA
  platforms need them). They are untrusted: they only help to build a path to an anchor the verifier already trusts.
- `challenge` — a relying party, for example a game server, can tie the result to its own request (§5.2). It does not say
  which PC asked: any PC can answer it.
- `session_binding` — for the version after 0.1.10 ([D-350](decisions.md#d-350)): 32 bytes that belong to one player's
  connection, account and question (§7c). A request with both, or with another length, is a `400`.

### 3.2 Verifier processing ([service.py](../src/tgos/verifier/service.py) `create_session`)

1. Parse `ek_public`, `ak_public` (TPM2B_PUBLIC, big-endian — [structures.py](../src/tgos/tpm/structures.py)).
2. **AK attribute check** (`check_attestation_key`): must have `fixedTPM`, `fixedParent`,
   `sensitiveDataOrigin`, `restricted`, `sign`; must **not** be `decrypt`; RSA ≥ 2048 (since 0.1.9 the modulus itself,
   not only `keyBits`); nameAlg ≥ SHA-256; a fixed signing scheme with SHA-256 or stronger. Since 0.1.9 the AK must be RSA
   (RSASSA or RSAPSS; an elliptic-curve AK is refused because of TPM-Fail: E-238, [D-120](decisions.md#d-120)) and must
   not have ROCA's fingerprint (E-236, [D-118](decisions.md#d-118)).
   A restricted signing key whose private part can never leave the TPM is what guarantees the TPM only signs
   structures it generated itself (magic `TPM_GENERATED_VALUE`).
   Since 0.1.9 the EK must also be exactly the TCG RSA 2048 template L-1, so that one TPM has one EK and one pseudonym
   where the quote's qualifiedSigner is checked (`check_endorsement_key`, [D-123](decisions.md#d-123)). Any problem with either key is a `400`: no session is created.
3. **EK certificate validation** (`ekcert.validate_ek_certificate`, never raises): chain to a trusted anchor; the certificate's
   public key must equal the supplied EK (`_same_key`); since 0.1.9 an RSA EK with ROCA's fingerprint is a problem (E-236,
   [D-118](decisions.md#d-118)); classify the anchor `physical` or `virtual`. A certificate with one of three known encoding defects is
   read from a corrected copy, and its signature is verified over the original bytes (since version 0.9, [D-465](decisions.md#d-465)). A chain that does
   not validate does not end the session: the result is then `untrusted`, TPM-1 fails and names the problem. Since 0.1.8
   ([D-042](decisions.md#d-042)) these are problems, not warnings: the leaf must be for an EK (the EK purpose `2.23.133.8.1`
   in its EKU; or, with no EKU, a TCG subjectAltName naming a TPM maker; not a CA; no `keyCertSign` or `cRLSign`); every
   intermediate must be within its validity period, keep its `pathLenConstraint` and have `keyCertSign`; a critical
   extension that TGOS does not know makes a certificate unusable; and a malformed extension is a problem, not an error.
   An expired leaf is still only a warning, because TPMs outlive their EK certificates. Since the second round (E-095):
   an intermediate with an EKU must name `tcg-kp-EKCertificate` or `anyExtendedKeyUsage` (EKU chaining; a CA with no EKU is
   not restricted, except as said below for DICE; `2.23.133.8.12`, the purpose of Intel's on-die PTT CAs, counts only in a
   chain that ends at a key of Intel's On-Die CA, [D-066](decisions.md#d-066)); the no-EKU leniency needs a TPM maker that
   is a key of `TPM_MANUFACTURERS`; an intermediate that has
   expired is used with a warning if the certificate it issued has its `notBefore` inside the intermediate's period, and
   refused if not ([D-043](decisions.md#d-043)); and the certificates are bounded in size and in OID length (§2.1).
   Since 0.1.9 ([D-105](decisions.md#d-105)): a CA that carries DICE evidence (an extension or an EKU purpose in TCG
   DICE's arc, or Open DICE's extension) and whose EKU does not name `tcg-kp-EKCertificate` issues EK certificates only
   in a chain that ends at Intel's On-Die CA or Intel's DICE SubCA; there it is a warning, elsewhere a problem. A
   certificate in `ek_chain` whose key is not RSA with exponent 65537 and at most 4096 bits, or EC on P-256, P-384 or
   P-521, is ignored with a warning.
   Since 0.1.9 (E-237, [D-119](decisions.md#d-119)): a certificate on the path that the trust set's revocation list
   (`data/tpm-roots/revoked.json`, made from the makers' CRLs by `tools/tpm_roots.py add-crl`) names is a problem; an
   entry needs the certificate's serial number, a key that verifies its signature and, if the entry has one, its
   issuer's name. A renewed copy of a revoked CA under the same key is used instead. The verifier fetches nothing.
4. Generate a 32-byte random `secret`; compute `(id_object, enc_secret) = MakeCredential(EK, secret, Name(AK))`. For 0.9 also
   three fresh HMAC keys for the key proof ([D-365](decisions.md#d-365), [keyproof.py](../src/tgos/tpm/keyproof.py)): each is a restricted
   signing key, wrapped for the EK in the form that `TPM2_Import` takes (TPM 2.0 Library, Part 1, "Duplication", outer wrapper only).
   Since 0.1.9 this runs before the chain check of step 3, so that an EK it cannot encrypt to is refused (`400`) before any
   signature is verified.
5. Store a single-use session; return the challenge.

Some TPM vendor certificates are not strict DER. An intermediate CA of that kind is used only if
`data/tpm-roots/index.json` pins exactly that file, and only after its signature over its original bytes verified with a
configured anchor. This matters for Intel's On-Die CSME intermediate, the only issuer for the Tiger Lake generation. A
non-strict certificate that a TPM supplies in `ek_chain` is ignored with a warning
([data/tpm-roots/README.md](../data/tpm-roots/README.md)).

### 3.3 Response

```json
{ "session_id": "<32 hex>",
  "expires_in": 30,
  "challenge": "<as sent, or null>",
  "credential": "<b64 tpm2-tools credential file>",
  "key_challenges": [ { "public": "<b64 TPM2B_PUBLIC>", "private": "<b64 TPM2B_PRIVATE>",
                        "seed": "<b64 TPM2B_ENCRYPTED_SECRET>" }, "... three of them" ],
  "ek_certificate": { "ok": true, "trust": "physical|virtual|untrusted",
                      "manufacturer": "...", "model": "...",
                      "problems": [], "warnings": [] } }
```

`credential` is serialized exactly like `tpm2_makecredential -o` (magic `0xBADCC0DE`, version 1) so the standard
`tpm2_activatecredential` consumes it ([credential.py](../src/tgos/tpm/credential.py)
`tpm2_tools_credential_file`). `key_challenges` (for 0.9) are the three parts that `tpm2_import` reads; an agent before 0.9 ignores the
field, and an agent of 0.9 that finds none in the answer sends no key proof.

---

## 4. Agent between the round trips

1. `secret = tpm2_activatecredential(AK, EK, credential)` — needs an endorsement-hierarchy policy session
   (`tpm2_policysecret -c e`). **Only** the TPM holding this EK, with this AK loaded, succeeds; a credential
   bound to a different Name is refused by the TPM with `0x1df` (integrity) — demonstrated in E-009
   ([credential-xcheck.txt](../evidence/E-005/credential-xcheck.txt)). Since 2026-08-11 it is public that many TPMs without their maker's
   newest firmware break this rule (CVE-2026-6726, [KI-405](known-issues.md)). So for 0.9 there is step 1b.

   **1b. Key proof** ([D-365](decisions.md#d-365)): for each of the verifier's `key_challenges`, `tpm2_import` and `tpm2_load` take the HMAC key in
   under the EK, and `tpm2_certify` has the TPM certify the AK with it. Nothing stays in the TPM. The agent first compares `public` byte for
   byte with the template (KEYEDHASH, HMAC with SHA-256, restricted, `noDA`, no policy; only the `unique` value is free) and stops at any other
   key, because the answer is not signed, and the wrong use of a key without `noDA` would count toward the TPM's lockout. If the TPM does not do one of these steps, the
   agent says so and sends an empty proof, so that the signed result names what is missing.
2. **`nonce = SHA-256( b"tgos-attest-v1" ‖ session_id ‖ secret ‖ challenge )`**
   ([evidence.py](../src/tgos/evidence.py) `derive_nonce`; `challenge` is empty if none was sent). With a `session_binding`
   the label is another one: `SHA-256( b"tgos-attest-session-v1" ‖ session_id ‖ secret ‖ session_binding )` (§7c).
3. `tpm2_quote` over the SHA-256 bank, PCRs **0–15** (see §6), with `-q <nonce>`; also read the quoted PCR
   values (`-o`).
4. Directly after the quote, read IMA's measurement list (`/sys/kernel/security/ima/binary_runtime_measurements`). The
   list only grows, so it then holds every entry the quoted PCR 10 covers.
5. Gather the firmware event log (`/sys/kernel/security/tpm0/binary_bios_measurements`), the MOK variables
   (`MokListRT`, `MokListXRT`, `MokListTrustedRT`, `SbatLevelRT` from `/sys/firmware/efi/mok-variables/`), and
   runtime facts (§5.1).

---

## 5. Round trip 2 — evidence submission

### 5.1 Request `POST /v1/sessions/<id>/evidence` — the `Evidence` bundle (`format: "tgos-evidence/1"`)

```json
{ "format": "tgos-evidence/1",
  "session_id": "<id>",
  "ek_public": "<b64>", "ek_certificate": "<b64|null>", "ak_public": "<b64>",
  "quote": { "message":  "<b64 TPMS_ATTEST>",
             "signature":"<b64 TPMT_SIGNATURE>",
             "pcrs": { "sha256": { "0":"<hex>", "...": "...", "15":"<hex>" } } },
  "event_log": "<b64 TCG crypto-agile log>",
  "ima_log": "<b64 IMA binary_runtime_measurements|null>",
  "pcr11_log": { "records": [ { "sha256": "<hex>", "string": "enter-initrd" }, "..." ],
                 "incomplete": false, "truncated": false, "unreadable_records": 0, "error": null },
  "key_proof": [ { "message": "<b64 TPMS_ATTEST>", "signature": "<b64 TPMT_SIGNATURE>" }, "... one for each key challenge, in order" ],
  "uefi_variables": { "MokListRT":"<b64>", "MokListXRT":"<b64>", "MokListTrustedRT":"<b64>", "SbatLevelRT":"<b64>" },
  "runtime": { "...RuntimeState, see below..." },
  "agent":   { "name":"tgos-agent", "version":"...", "time": 0 } }
```

`quote.pcrs` are the attester's *read* of the PCRs. For a usable event log the verifier uses them **only** for PCRs it
cannot replay (11, 12, 13, 15). For the policy-relevant PCRs it substitutes replayed values (§7), and PCR 10 always comes
from the IMA list. Without a usable event log MB-1 fails. Since 0.1.9 there is one exception
([D-107](decisions.md#d-107)): if the quote does not verify only because its PCR digest differs, and the attester's value
of a replayed PCR that no check reads (0, 1, 3, 5 or 6) is not the log's, the verifier tries once more with the
attester's values for exactly those PCRs. If the quote then verifies, those values are the TPM's. MB-1 still fails.
(In the version after 0.1.10, VIRT-1 reads the firmware's name in the events of PCR 0. In such a log it counts as the attester's word.)

`pcr11_log` (agents since 0.1.9, optional) holds PCR 11's records of systemd's measurement log
`/run/log/systemd/tpm2-measure.log`, read after the quote: for each record only the SHA-256 value that was extended and
the measured word, never the boot ID, the time stamp or any other PCR's records (PCR 15's name the machine ID and the
file systems). `incomplete` is systemd's sticky bit (a writer died before it logged), `truncated` says the agent kept only
the first 64 records, `error` is `missing`, `unreadable` or `too-large` when there are no records. A malformed field
refuses the evidence with the session left open. Check K-11 replays the records against PCR 11, which counts only when
the verified quote covers it ([D-121](decisions.md#d-121), `src/tgos/policy/deployment.py`).

`key_proof` (agents of 0.9, optional) holds what `tpm2_certify` wrote in step 1b. At most 8 answers of at most 1,024 bytes a part are read; a
malformed field refuses the evidence with the session left open. It is judged after the session is used up (§7).

**Runtime facts.** `runtime` is the agent's `RuntimeState` ([policy/checks.py](../src/tgos/policy/checks.py)): kernel
release, `/proc/cmdline`, lockdown state, active LSMs, taint, IOMMU groups and their devices, SELinux state, CPU flags,
virtualization and others. None of it is bound to the TPM. Agents since 0.1.2 also send these fields; `null` or missing
means "not reported":

| Field | Content |
|---|---|
| `dmesg_restrict`, `ldisc_autoload` | running values of `kernel.dmesg_restrict` and `dev.tty.ldisc_autoload` |
| `sysctl_values` | running values of TGOS's sysctls and of every `sysctl.*` word in `/proc/cmdline`, e.g. `{"kernel/yama/ptrace_scope": "1"}` |
| `virtual_signs` (in the version after 0.1.10) | the signs of a virtual machine that the agent found, at most 8 of a kind: `acpi-table:` and the maker's name in the table, `acpi-device:` and the device's name, `pci-device:` and vendor and device id (or `subsystem 1af4:1100`), `tpm-maker:` and the TPM's own words. `[]`: it looked and found none. The verifier counts every entry and repeats only what has exactly such a form ([D-355](decisions.md#d-355)) |
| `protected_enforcement` | the facts PM-2 judges (schema `tgos-pm2-facts/1`), sent only if `/proc/cmdline` carries `tgos.mode=protected`: `boot_id`; the result files `hardening` and `sysctl` from `/run/tgos`; `pid1_capbnd` and `usermodehelper_bset`; the live processes that hold `CAP_SYS_RAWIO` (`rawio_holders`, at most 64, and `rawio_holders_total`); `units` with mask and failure state; and the errors met while reading them |

Every field *inside* `runtime` may hold any JSON type. The policy checks the types it uses: a wrong type never makes a
counted check pass, and the attester still gets a signed result, not an HTTP error. Unknown fields are ignored.

**Admission before consumption.** The single-use session is consumed only by evidence that

1. parses as `tgos-evidence/1` (the fields of the bundle are type-checked, and the refusal names a bad one);
2. carries this session's id, EK and AK;
3. has a quote that is the session's activation token: signed by the session's AK over
   `derive_nonce(session_id, activated secret, challenge)`, or its form for a `session_binding` (§4 step 2);
4. selects only the SHA-256 bank, with `sizeofSelect` at most 3, no bank twice and only hash algorithms that TGOS can name
   (§6). A quote that selects more is refused here, before the session is used. Before 0.1.8 such a quote was appraised
   (up to 114.5 s of CPU for one request) or raised after the session was used up (an SM3-256 bank).

For 0.9 the answer also has to be in time: its last byte must arrive within `expires_in` seconds of the challenges. The time an answer then
waits for one of the two appraisal slots is not counted. A late one gets HTTP 400, "its answer had to be here within 30 s".

Anything else gets HTTP 400 "… (session left open)". It is audited and not signed, and the session stays usable until it
expires. Somebody who only knows a session id (from a URL, logs or plain-HTTP traffic) can therefore not burn it. A quote
over a wrong or guessed nonce is refused; it does not become a signed `not_met`.

### 5.2 Response — the signed attestation result

```json
{ "result": {
    "format": "tgos-attestation-result/1",
    "verifier": { "name":"tgos-dev-verifier", "version":"...", "mode":"DEVELOPMENT" },
    "disclaimer": "Result of the TGOS DEVELOPMENT verifier ... NOT an attestation accepted by Epic Games / Easy Anti-Cheat ...",
    "issued_at": 1796916539, "expires_at": 1796917139, "session_id": "<id>",
    "subject": { "ek_pseudonym":"<32 hex>", "ek_pseudonym_bound":true|false, "ak_name":"<hex>", "note":"..." },
    "relying_party_challenge": "<b64|null>", "session_binding": "<b64|null>",
    "platform": { "tpm_trust":"physical|virtual|untrusted", "tpm_manufacturer":"...", "tpm_model":"...",
                  "ek_chain":["EK certificate (its subject is not shown, D-184)", "...", "<anchor>"],
                  "virtualization":"...", "kernel":"...", "os":"...",
                  "basis": { "tpm_trust":"tpm", "...":"...", "kernel":"attester-reported" },
                  "attester_reported": ["virtualization","kernel","os"], "note":"..." },
    "boot": { "bootloader":"grub|uki|unknown", "measured_kernel_cmdline":"...", "mode":"protected|general|unknown",
              "secure_boot": true, "authorities":[...], "sbat_level":"...",
              "boot_seal": { "state":"ok|mismatch|missing|no-ima-evidence", "detail":"...", "algorithm":"sha256",
                             "ima_entries_bound": 1234 } },
    "quote": { "ok": true, "problems":[], "counters_tag":"<32 hex>", "tpm_firmware":"0x...",
               "qualified_signer": { "value":"<hex>", "expected":"<hex>", "matches":true, "enforced":true, "rule":"..." } },
    "attestation_key": { "proof":"certified|missing|failed", "problems":[], "enforced":true, "note":"..." },
    "checks": [ { "id":"TPM-1", "title":"...", "status":"pass|fail|warn|unknown|n/a", "basis":"...", "detail":"...",
                  "remediation":"...", "requirement":"EAC-2", "evidence":{...} }, ... ],
    "verdicts": { "eac_linux_v2_platform_requirements": { "state":"met|met_on_virtual_tpm|not_met",
                                                          "failing":[...], "not_evaluated":[...], "unverified":[...],
                                                          "counted_checks":["TPM-1", ..., "IO-1", "K-6", "PM-2", "K-10"],
                                                          "note":"..." },
                  "hardware_trust":"physical|virtual|untrusted",
                  "tgos_baseline_v1": { "name":"tgos-baseline", "version":1, "state":"met|met_on_virtual_tpm|not_met",
                                        "missing":[...], "reasons":[...], "criteria":["TPM-1", ..., "K-10"],
                                        "reports":["MB-3", "K-7", "CPU-1", "VIRT-1"], "note":"..." } } },
  "signature": "<b64 Ed25519 over canonical(result)>",
  "verifier_public_key": "<b64 raw Ed25519>",
  "signature_alg": "Ed25519(canonical-json)" }
```

**What a result does not carry (since 0.1.9, [D-184](decisions.md#d-184), E-382).** No `quote.clock` (the TPM's clock and
its reset and restart counters), no digest over PCR 0 to 9 in `boot.boot_seal` (`boot_aggregate`, `replayed_pcr0_9`,
`tpm_pcr0_9`), and in `platform.ek_chain` no subject of the EK certificate or of a CA certificate that only the TPM
supplied: they are the same for one PC at every verifier. The verifier still checks them; its audit record of the
appraisal (`appraised` in `audit.jsonl`) keeps the clock and the whole seal. Results of verifiers up to 0.1.8 carry them.
In place of the counters a result has `quote.counters_tag`, an HMAC with the verifier's secret key of the TPM's pseudonym
and its reset and restart counters: the same in one verifier's results of one start, another after a TPM reset (a new
start) or restart (a resume from sleep), and another at another verifier. A relying party that sees it change during a
game session knows that the TPM was reset or restarted in between (threat model: S3-resume PCR reset).

**Lifetime.** A result may be relied on until `expires_at`, 600 s after `issued_at`. A result without a valid
`expires_at` (older TGOS verifiers did not set one), or with a lifetime of 0 or less or over 24 hours, is never current:
`tgos verify-result` exits 1, and `tgos status` and the dashboard show it as not current. An expired result also exits
1. The reader's own clock decides. Since 0.1.9 ([D-175](decisions.md#d-175), [KI-200](known-issues.md)) a result whose `issued_at` is more than
300 s in the reader's future is "early" and not current either: one of the two clocks is wrong, so its age is not known. Up to 0.1.8 it
was current. The agent saves the time of arrival by the PC's clock next to the result (`received_at`, unsigned), only to say how far the two
clocks are apart. A verifier cannot tell that its own clock is wrong.

**Who the result is about.** `subject.ak_name` is the AK's Name; since 0.1.9 an agent uses one AK per verifier, so the Name
differs between verifiers and stays the same for one verifier ([D-182](decisions.md#d-182)). `subject.ek_pseudonym`
identifies the TPM to this verifier only; it is not the EK. Its definition (version 2, since 0.1.8, [D-041](decisions.md#d-041)): the first 32 hex digits of
HMAC-SHA256, with the verifier's secret `ek-pseudonym.key`, over `"tgos-ek-pseudonym-v2"` and a NUL byte followed by the
DER SubjectPublicKeyInfo of the EK's public key. One TPM therefore has one pseudonym, whatever encoding its request used:
since 0.1.9 (since E-246) the verifier takes only the TCG RSA 2048 EK of template L-1, of which a TPM has one (the TPM
derives it from its endorsement seed and the template), and refuses an ECC EK or another template, such as the high-range
RSA template H-1, at session start ([D-123](decisions.md#d-123); before, a TPM with three certified EKs had three
pseudonyms, [KI-148](known-issues.md)). This needs the qualifiedSigner check: the template rule reads the area the client
sends, and only the AK's Qualified Name under the EK, in the quote, ties that area to a key in the TPM. `tgos verifier`
enforces the check by default. A verifier in `report` mode gives one TPM's high-range key, presented in an L-1-shaped
area, a second pseudonym, and says so: `subject.ek_pseudonym_bound` is true only when the quote's qualifiedSigner names
the AK under the presented EK (since 0.1.9, E-251; results of older verifiers have no such field) and, for 0.9, when the TPM certified the AK,
also where the verifier accepts a missing proof ([D-365](decisions.md#d-365)). `tgos verify-result` adds a
note when it is false; a matching pseudonym then still names the TPM that activated the credential, but not a key that is shown to be in it.
**Every pseudonym changed value once with this version**, also for a verifier that keeps its key: an
`--expect-ek-pseudonym` value that a relying party saved earlier, a ban or rate list by pseudonym and the `ek_pseudonym` in a
verifier's `audit.jsonl` must be renewed (the version 1 pseudonyms in `evidence/` stay as recorded). `relying_party_challenge` repeats the challenge of
the session request. A relying party checks all three with
`tgos verify-result FILE --public-key KEY --challenge HEX --expect-ak-name HEX --expect-ek-pseudonym HEX`.
Since 0.1.8 it ends its output with the signed verdict and `hardware_trust` ("signed verdict: ..., hardware_trust: ..."), also
when an expected value does not match. Exit code 0 still means only "valid signature for the pinned key" and the matches,
whatever the verdict is, unless the relying party asks for more (since 0.1.9, E-261, [D-128](decisions.md#d-128)):
`--require-met` needs the verdict `met` with `hardware_trust` `physical`, and `--require-pass CHECK` (once per check) needs
that check in `checks` exactly once, with the status `pass`, on the basis `measured`, `tpm` or `measured+attester-reported`.
A pass on the basis `attester-reported` (PM-2) does not count, because the attester's own report can add a failure but never
prove a pass ([D-023](decisions.md#d-023)). A check's pass says nothing about the TPM that quoted it: K-10 and PM-1 also pass
on a software TPM's consistent log, so the output names a `hardware_trust` other than `physical` when `--require-pass` (or
`--require-min-release`) comes without `--require-met`.
For 0.9 ([D-365](decisions.md#d-365)) the output names a result whose `attestation_key.proof` is not `certified`: its verifier was told to accept that,
or is older than 0.9 and has no such field. `--require-met` and `--require-baseline` refuse such a result, because it does not show that the key
behind it is in the TPM.
An unchanged TGOS release, started from its protected entry, on a physical TPM:
`tgos verify-result FILE --public-key KEY --challenge HEX --require-met --require-pass PM-1 --require-pass K-10`.
`--require-pass K-11` also asks for the measured deployment, which the verdict does not count yet ([D-121](decisions.md#d-121));
no published release passes it today. `--require-min-release VERSION` (since 0.1.9, E-266, [D-131](decisions.md#d-131))
needs K-10 once,
passed on such a basis, and the kernel and initrd it matched published in VERSION or a later release (by K-10's
`evidence.matched.releases`, compared as numbers). A PC started from files that only older releases shipped is refused, so a
relying party can refuse a rollback to a known kernel without waiting for every verifier's list to withdraw it. Files that
an older release shares with VERSION pass, and the deployment is not covered (K-11).
`--require-fixes DAYS` (for the version after 0.1.10, E-662, [D-340](decisions.md#d-340)) needs K-15 and SB-5 once each, decided on
such a basis: neither the kernel nor GRUB may lack a published repair that has been out for more than DAYS days, and the
verifier's list of kernel repairs must not be older than that either (DAYS takes the place of K-15's own eight days). How old its list for GRUB is, the result does not say. A kernel or a list that the verifier does not know is refused. It goes by the
kernel's version number.

**TGOS baselines** (since 0.1.9, E-470, [D-215](decisions.md#d-215)). `verdicts.tgos_baseline_v1` judges the same checks
against TGOS baseline 1, a fixed list that never changes once released (a stronger one is `tgos_baseline_v2`). Each of its
19 `criteria` (the verdict's 15 checks and SB-4, IO-2, K-8, PM-1) must be in `checks` once and `pass` on a basis the TPM
binds; TPM-1 may warn (a virtual TPM, or in the version after 0.1.10 a real one that a virtual machine used by its start-up log: `met_on_virtual_tpm`), SB-2 may warn about a device, K-6 about words that cannot weaken
the start and about a later `module_blacklist=`, and PM-2's pass is the attester's word. Its `reports` must not show a failure the attester reports about itself:
MB-3, K-7 and CPU-1 not `fail`, VIRT-1 not a hypervisor on the attester's word. `missing` lists the check ids that keep it
from `met`, and `reasons` says why. `tgos verify-result --require-baseline 1` needs the signed state `met`, the version 1,
`hardware_trust` `physical`, and the signed checks judged anew by its own definition to give `met` too.

**Check basis.** Each check's `basis` says what decided it:

| `basis` | Meaning |
|---|---|
| `measured` | the replayed, quote-bound event log. For the version after 0.1.10 also a state that the published initrd measured into PCR 11 ([D-219](decisions.md#d-219)): K-5 and IO-1 then pass on `measured`, and their `evidence.measured_state` says `shown`, `contradicted` or `not shown` |
| `tpm` | EK chain, credential activation, key proof (for 0.9), quote; the firmware version in the quote (TPM-2) |
| `runtime` | reported by the running system. In remote attestation that is attester-reported and not TPM-bound, so such a row can warn, fail or be `unknown`, but never pass |
| `measured+attester-reported` (remote), `measured+runtime` (local) | a pass rests on measured boot parameters (the request), while the state they requested is only reported: the IOMMU hardware for IO-1, the active LSM set for K-5, `randomize_va_space` for K-8 |
| `attester-reported` (PM-2, remote) | the machine's own report about its running state. It can add a failure. A pass on this basis says only what the attester claims |

Reported state can add failures; it is never proof. `platform.virtualization`, `kernel` and `os` are attester-reported too.

**Verdict lists.** `counted_checks` lists the checks the verdict counts (§10; `K-10` since 0.1.9). `failing` names those
that failed,
`unverified` those that are `unknown`, and `not_evaluated` those that are missing. The verdict is `not_met` if any of the
three lists has an entry.

A real signed example (TGOS 0.1.7, protected boot, virtual TPM), as `tgos attest --json` printed it, with the agent's
annotations of §7b (a result of a verifier since E-382 has no `quote.clock` and no seal digests, and the printed answer
no `boot_id`, D-184):
[evidence/M5/0.1.7/update-after-0.1.7-attest.json](../evidence/M5/0.1.7/update-after-0.1.7-attest.json). The
`issued_at` and `expires_at` in the format above are taken from it.

---

## 6. PCR selection

| Set | PCRs | Role |
|---|---|---|
| **Quoted** (`QUOTE_PCRS`) | 0-15 | signed by the AK in the quote ([evidence.py](../src/tgos/evidence.py)). |
| **Bound / replayed** (`REQUIRED_BOUND_PCRS`) | 0,1,2,3,4,5,6,7,8,9,14 | reproducible from the firmware event log. The verifier **requires the quote to cover these** and uses the *replayed* value, never the attester's reported value, for every policy decision. |
| **IMA seal** | 10 | derived only by replaying the IMA list the agent sends, never taken from the attester (below). |

**Which selection a quote may have.** The agent asks for `sha256:0-15`. The verifier takes PCR values only for SHA-256, so
it accepts only a quote that selects that bank, with `sizeofSelect` at most 3 (a PC Client TPM has 24 PCRs and refuses a
larger one), no bank twice, and only hash algorithms it can name. Any other quote is refused before the session is used
([structures.py](../src/tgos/tpm/structures.py) `parse_pcr_selection_list`, [quote.py](../src/tgos/tpm/quote.py)
`verify_quote`). The search for the IMA prefix hashes the values before PCR 10 once and then one small block per prefix.

**The IMA seal.** The verifier replays IMA's `binary_runtime_measurements` (SHA-256 of each entry's template data;
violations extend all-ones) and uses the shortest prefix that reproduces the quote's `pcrDigest`. The first entry,
`boot_aggregate` = SHA-256(PCR 0‖…‖PCR 9), was read by the kernel before user space started. It must equal the replayed
event log's PCR 0-9 (since 0.1.9, with the log gap of §5.1, the TPM's own PCR 0-9). Replay alone proves *what* PCRs 0-9
hold; the seal proves that it was there *when the kernel started*,
so nothing was extended and appended after boot. An entry's template *name* is not part of what the kernel hashes, so it
is not TPM-bound; a renamed first entry can only leave the seal as it was or make it `missing` (KI-136). Seal states
([eventlog/ima.py](../src/tgos/eventlog/ima.py)):

| State | Meaning | Effect in remote attestation |
|---|---|---|
| `ok` | `boot_aggregate` is TPM-bound and equals the replayed PCR 0-9 | none |
| `mismatch` | it is TPM-bound and differs | MB-2 fails; no other measured check than MB-1 can pass |
| `missing` | IMA evidence was sent, but no TPM-bound SHA-2 `boot_aggregate` could be established | as for `mismatch`. If the list was rejected or does not reproduce PCR 10, the quote does not verify either, and TPM-1 and MB-1 fail |
| `no-ima-evidence` | no IMA list was sent | no measured check other than MB-1 can pass. If IMA did extend the quoted PCR 10, its value cannot be derived, the quote does not verify, and TPM-1 and MB-1 fail too |

The policy does not depend on the seal alone, because IMA can be kept from extending PCR 10. The boot path is anchored in
PCR 4 order (§10, K-1), the firmware `db` authority in PCR 7 order (before shim's SbatLevel), and the measured command line
may not keep IMA from extending PCR 10 (`measured.ima_seal_params`). PCR 14 is not covered by `boot_aggregate` (§9).

PCRs 11/12/13/15 are quoted (so covered by the signature) but not independently replayed from the firmware log;
TGOS boots shim→GRUB, so the competitive configuration lives in PCR 8 (bound), not PCR 11 (UKI). Since 0.1.9, check K-11
reads PCR 11 against systemd's own log (§5.1); it is shown and not counted.

---

## 7. Cryptographic bindings (the core of the protocol)

The checks are made in [service.py](../src/tgos/verifier/service.py) (`_admit`, then `appraise`) and
[tpm/quote.py](../src/tgos/tpm/quote.py) (`verify_quote`). Steps 1 to 4 except 3a decide admission (§5.1): if one fails, the
evidence is refused with HTTP 400 and the session stays open. If step 3a, 5 or 6 fails, the result is a signed `not_met`
with `quote.ok=false`. If step 4a fails, it is a signed `not_met` too; `quote.ok` then still says that the quote itself verified.

1. **Keys match the session.** `ev.ak_public == session.ak`, and the parsed `ev.ek_public` equals the session EK.
2. **Quote is TPM-generated.** `TPMS_ATTEST.magic == TPM_GENERATED_VALUE (0xFF544347)` and
   `type == TPM_ST_ATTEST_QUOTE (0x8018)`.
3. **Signature.** The AK's fixed scheme (RSASSA/SHA-256 by default) must match the signature; the signature must
   verify over the exact `TPMS_ATTEST` bytes. A one-bit change to the quote ⇒ signature fails (E-008
   `test_modified_quote_rejected`).
3a. **qualifiedSigner.** `TPMS_ATTEST.qualifiedSigner` must equal QN(AK) = nameAlg‖H(QN(EK)‖Name(AK)), where
   QN(EK) = nameAlg‖H(TPM_RH_ENDORSEMENT 0x4000000B‖Name(EK)) (TPM 2.0 Part 1, Qualified Name). Checked against the
   genuine quotes of fc45-generic, fc45-uki, tgos-dev-general and tgos-dev-protected
   ([vectors](../evidence/fixes/round3/protocol-genuine-vectors.txt)). On a live swtpm, an AK under the SRK carries the
   TPM_RH_OWNER form and is rejected. `tgos verifier` enforces it by default (`--qualified-signer-check report` only
   records it); a mismatch fails the quote (TPM-1/MB-1 fail, hardware_trust untrusted). The `Verifier` class
   defaults to `report` only for simulation harnesses whose synthetic quotes carry placeholder signers.
4. **Freshness + residency (one check).** `extraData == derive_nonce(session_id, secret, challenge)`. Because the secret
   came back only from `ActivateCredential`, a matching nonce proves the AK is resident in the certified TPM
   **and** the quote is fresh (E-008 `test_wrong_nonce_rejected`). On a TPM with CVE-2026-6726 it proves only the freshness; the
   residency is then the key proof's (4a).
4a. **Key proof** (for 0.9, [D-365](decisions.md#d-365), [keyproof.py](../src/tgos/tpm/keyproof.py)). There must be one answer for each of
   the session's three challenges, in their order, and each must hold: `signature` is HMAC-SHA-256 with that challenge's key over
   SHA-256(`message`); `magic` is `TPM_GENERATED_VALUE` and `type` is `TPM_ST_ATTEST_CERTIFY` (0x8017); `qualifiedSigner` is the HMAC key's
   Qualified Name as a child of the EK; `name` is the AK's Name; and `qualifiedName` is the AK's Qualified Name as a child of the EK, which
   the TCG asks to compare because a TPM with the flaw can also certify a key of which it holds only the public half, but then gives the
   Name in its place. If one does not hold, TPM-1 fails and `hardware_trust` is `untrusted`, whatever the options. Without any answer the same
   happens, unless the verifier runs with `--key-proof-check report`, which accepts agents before 0.9 and says so in TPM-1 and in
   `attestation_key.proof` (`missing`). The `Verifier` class defaults to `report`, like the qualifiedSigner check.
5. **Required-PCR coverage.** The quote's PCR selection must include every `REQUIRED_BOUND_PCRS` entry, so a
   partial quote cannot be substituted.
6. **PCR digest binds the logs.** The verifier replays the event log, substitutes the replayed values for the
   bound PCRs and the IMA replay for PCR 10, and recomputes
   `pcrDigest = H(concatenated PCR values in selection order)`; it must equal the quote's `pcrDigest`. Every value must
   have exactly the bank's digest size. A forged event digest breaks this (E-008
   `test_forged_event_digest_breaks_quote_binding`). Since 0.1.9, a second try with the attester's values for PCRs that no
   check reads follows if only this digest differs (§5.1).
7. **EK provenance.** The EK certificate is for an EK (step 3 of §3.2), chains to a trusted anchor and its key equals the EK; the anchor's
   class (`physical`/`virtual`) sets `hardware_trust`. `virtual` is never upgraded to `physical`
   ([ekcert.py](../src/tgos/tpm/ekcert.py)).
8. **Result integrity.** The whole result is Ed25519-signed over canonical (sorted-key, compact) JSON. A tampered
   result (e.g. `hardware_trust` flipped to `physical`) fails `verify_result_signature` ⇒ `tgos verify-result`
   prints `SIGNATURE INVALID for the pinned verifier key` and exits 1 (E-011).

### 7b. Result authentication on the attester

`tgos attest` accepts a result only for its own session. The result is **authenticated** only when its Ed25519
signature verifies with a pinned key (`--verifier-key` or `VERIFIER_PUBLIC_KEY` in `/etc/tgos/attestation.conf`).
Without a pin it prints an UNAUTHENTICATED banner, saves `latest.json` with `authenticated=false` and exits 5 whatever
the verdict. Plain `http://` to a non-loopback verifier is refused before any TPM work unless `--allow-insecure-http`
or `ALLOW_INSECURE_HTTP=yes` is given (lab networks only: the EK certificate and event log would travel in clear).
Since 0.1.9, plain `http://` to a loopback verifier needs the address written out (`127.0.0.1`, `[::1]`; `localhost` is
refused), and the agent sends nothing until `/proc/net/tcp` or `tcp6` shows that the socket that took this very
connection belongs to root or to the agent's own user: any local user can listen on a loopback port from 1024 up
(audit L-1, [D-070](decisions.md#d-070)). A request that would go through an HTTP proxy is refused. A verifier run by
another user needs the same allowance as a remote one.
Redirects are never followed. A malformed self-signed answer is refused before it is saved or printed. Since 0.1.9 an
answer is read up to 4 MiB, a refusal text is cut to 300 characters, and a result that would make `latest.json` larger
than 4 MiB is refused and not saved; `tgos status` reads no more than that (audit L-2).

`/var/lib/tgos/attestation/latest.json` carries the unsigned agent annotations `agent_check`, `authenticated`, `boot_id`,
`verifier_url`, `received_at` and, since the version after 0.1.10, `quoted_at` (the PC's uptime at the quote: a result does not replace one of a later quote of the same start, and with
`VERIFIER_PUBLIC_KEY` configured a result of another verifier is not saved, [D-374](decisions.md#d-374)). What `tgos attest --json` prints has only the first two and `verifier_url` beside the
signed result (since 0.1.9, [D-184](decisions.md#d-184)): give a relying party that, not `latest.json`. `tgos status` and the dashboard re-verify the signature with their own pinned key and check the signed
lifetime. They compare the result's boot with the running one: `tgos status` by the recorded `boot_id`, the dashboard
by the TPM reset counter in the signed quote where a result of a verifier up to 0.1.8 has one, else by `boot_id` too
([D-184](decisions.md#d-184)). They never trust `agent_check` or `authenticated`.

| Exit code | `tgos attest` | `tgos verify-result` |
|---|---|---|
| 0 | met | valid for the pinned key, within its lifetime, every `--challenge`/`--expect-*` matches, and every `--require-*` holds (since 0.1.9) |
| 1 | not met | signature invalid, expired, no valid `expires_at`, a mismatch, or a `--require-met`/`--require-pass`/`--require-min-release`/`--require-baseline` not met (since 0.1.9; for 0.9 `--require-met` and `--require-baseline` also need `attestation_key.proof` `certified`), or a `--require-fixes` (for the version after 0.1.10) |
| 2 | error or refusal: verifier unreachable, `400`/`429`/`503`, plain `http` not allowed, wrong pinned key (also one in another base64 spelling), malformed answer (also one that cannot be shown: a missing or non-text field, a key twice, nesting too deep, an unpaired surrogate), any unexpected error | the file cannot be read or is not a signed result (also a key twice in an object, nesting too deep or an unpaired surrogate), or `--challenge`, `--expect-ak-name` or `--expect-ek-pseudonym` is empty (since 0.1.9; before, an empty one was skipped, KI-137), or a `--require-pass` value is not one check's id (since 0.1.9), or a `--require-min-release` value is not a release name (since 0.1.9), or a `--require-fixes` value is not a number of days |
| 3 | met only on a virtual TPM, or (in the version after 0.1.10) on a real one that a virtual machine used | not used |
| 5 | not authenticated: no key pinned | no key pinned |

### 7c. Tied to a player's connection

For the version after 0.1.10 ([D-350](decisions.md#d-350); E-680, UNIT; E-681, VIRTUAL). What a maker does with it, the test vector and the limits are in
[one-pc-one-player.md](one-pc-one-player.md). Here is only what goes through this protocol.

A `challenge` shows that a result is new. It does not show that the PC which made it is the one that the player sits at: another PC may have
answered. `session_binding` is what both ends of one TLS 1.3 connection can compute and nobody else:

```
exported        = TLS-Exporter("EXPERIMENTAL-tgos-session-v1", context = nonce, 32)     RFC 9846 §7.5; the nonce is the game server's, 32 bytes
session_binding = SHA-256( "tgos-session-binding-v1" ‖ 00 ‖ LV(nonce) ‖ LV(exported) ‖ LV(account) ‖ u32(sequence) )     LV: a two-byte length before the bytes
quote nonce     = SHA-256( "tgos-attest-session-v1" ‖ session_id ‖ secret ‖ session_binding )
```

1. The game maker's part on the PC gives `{"nonce", "exported", "account", "sequence"}` to `tgos session` (root, [cli.py](../src/tgos/cli.py)), one line of JSON of at most 4,096 bytes for each question, `nonce` and `exported` in base64, and gets
   `{"sequence", "answer"}` or `{"sequence", "error"}` back (an example is in the page). `answer` is a signed result as in §5.2. The keys are prepared once for all questions of one `tgos session`, and anew after an error that is not the verifier's absence.
   A verifier that is silent for 20 seconds is given up, so a question can be tried again within the time that a game server allows (60 seconds unless told otherwise).
2. The agent sends only `session_binding`. The verifier signs it into the result (`result.session_binding`) after the quote over it has verified (§5.1). The verifier learns neither the account nor the
   exported value, and it judges the PC as always: the binding changes no check and no verdict.
3. The game server computes the same 32 bytes at its own end of the connection and compares them, together with the signature of the verifier's pinned key
   ([session.py](../src/tgos/session.py) `PlayerSessions`).

The field and the label are separate from `challenge` on purpose. A PC of any version signs whatever challenge it is given. If the binding were a kind of challenge, somebody could hand such a PC
a binding as a challenge, and the result would count for a connection that the PC never had. With a label of its own the TPM's signature itself says which of the two was asked for. An older
verifier does not know the field: it ignores it, and then refuses the quote.

**What it does not show:** that the exported value was taken from the PC's own connection. The PC's administrator can give `tgos session` any value, so a clean PC whose owner helps all along still answers for
another (KI-390).

---

## 8. Event-log data ↔ digest binding

The TCG `EventType` and most event *data* are **not** covered by the PCR digest; only the digest is. So a policy
may read event data **only** where the data re-hashes to the extended digest
([eventlog/tcg.py](../src/tgos/eventlog/tcg.py) `check_event_data`). Rules enforced:

| Event type | What must hash to the digest |
|---|---|
| `EV_SEPARATOR` | the raw data (reject the `00000001h` error separator) |
| `EV_EFI_ACTION` / `EV_ACTION` | the data, or the data minus trailing NULs |
| `EV_EFI_VARIABLE_DRIVER_CONFIG` / `EV_EFI_VARIABLE_AUTHORITY`, and the SPDM device events `EV_EFI_SPDM_DEVICE_POLICY` / `EV_EFI_SPDM_DEVICE_AUTHORITY` | the whole `UEFI_VARIABLE_DATA` structure |
| `EV_IPL` in PCR 8 (GRUB) | the string **after** the known prefix (`kernel_cmdline: `, `grub_cmd: `, `module_cmdline: `, `grub_kernel_cmdline `), with or without a trailing NUL |

`check_all(log)` returns every event whose data contradicts its digest. `interpret()` **skips** those events
when deriving boot facts ([policy/measured.py](../src/tgos/policy/measured.py)), and MB-2 fails. PE images and GRUB PCR-9
file events are never judged by their description strings: shim, MokManager and GRUB are identified by digest, and the
PCR 9 labels serve only as a consistency check.

Data↔digest binding stops *content forgery*. It does not stop root from *appending* a well-formed, correctly hashed event
after boot and extending the live PCR to match. Against that the policy uses the first occurrence of every fact and treats
duplicates as anomalies that fail MB-2 and K-1. It finds the command line by its place after GRUB's `linux` command, not by
its label. The IMA seal and the boot-path anchor (§6, §10) close the cases where no genuine event exists. See
[threat-model.md §5, R1](threat-model.md#5-residual-risks-stated-plainly).

---

## 9. MOK binding via PCR 14

shim measures the MOK lists into PCR 14 but the event **data is only the name** (`MokList`/`MokListX`/
`MokListTrusted`); the digest is over the full mirrored list contents, which are not in the log. So the attester
supplies the raw `MokListRT`/`MokListXRT`/`MokListTrustedRT` variables, and the verifier checks
`SHA-256(variable) == PCR-14 event digest` ([policy/measured.py](../src/tgos/policy/measured.py)
`bind_mok_variables` → `bound`/`mismatch`/`missing`/`not-measured`). Only when `MokList` is `bound` does SB-3
parse the certificates and require each to be on the SPKI-pinned well-known list
([policy/wellknown.py](../src/tgos/policy/wellknown.py)). On TGOS and Bazzite the list holds two certificates: the Fedora
Secure Boot CA, which shim mirrors into it, and the enrolled Universal Blue key. Stock Fedora shows only the first. At most
4096 entries are read. A bound list that cannot be parsed makes SB-3 fail with the reason, and does not stop the evaluation.
A leaf with the role `shim-vendor-db` passes SB-3 only if the shim that ran (the first PCR 4 application) carries it, as
`vendor_certs` in `data/reference/shim-allowlist.json` records (THEORETICAL: shim mirrors its built-in `vendor_cert` and
`vendor_db` into `MokListRT`; from memory of its source).

shim logs PCR 14 in the order of its own table: `MokList`, `MokListX`, then, each only when it has data on that boot,
`MokSBState` (shim's image validation is disabled: an anomaly), `MokListTrusted` and `MokPolicy`. The names are not hashed,
so the verifier binds the digests by position. `MokPolicy` is accepted once, directly after `MokListTrusted`, only for a
shim build whose table logs it there (`pcr14_log` in `data/reference/shim-allowlist.json`) and only with the digest of 0x00
or 0x01; its value is informational. Any further PCR 14 event fails MB-2 and K-1.

---

## 10. Trust levels and verdict semantics

- **TPM trust** (`hardware_trust`): `physical` (chains to a TPM-manufacturer root), `virtual` (swtpm/lab CA),
  `untrusted` (no chain). `--require-physical` makes the verifier fail TPM-1 unless `physical`.
- **TPM-1 status:** `pass` only on a physical TPM with EK ok + AK bound (for 0.9: also certified by the TPM, §7 step 4a) + quote ok; `warn` on a virtual TPM and, in the version after
  0.1.10, on a physical one that a virtual machine used by its own word or its signs ([D-355](decisions.md#d-355));
  `fail` otherwise. If the key proof is missing or does not hold, the remediation says so. If the AK is bound and the quote verified but the EK chain is incomplete, the remediation names a gap
  in the verifier's trust store, not a firmware setting.
- **SB-2** shows option-ROM authorities and SPDM device authorities (TCG PFP 1.06) as `warn`. They verified a device, not
  the boot chain, and are never counted as boot authorities.
- **K-1 (boot path)** requires all of these:
  - Secure Boot is on, and the event log has no anomaly (§8) and no PCR 7 event the policy cannot evaluate or skips (an
    authority relabeled as a separator, a late or repeated configuration event or a late device policy fails K-1 and SB-2);
  - the first PCR 4 application is an allowlisted shim;
  - a well-known boot-CA `db` authority is logged before shim's SbatLevel (PCR 7 order);
  - the boot path is shim → the MokManager listed with that shim build (only when a MOK request was pending) → an
    allowlisted GRUB build (`data/reference/grub-allowlist.json`) → exactly one more application, the kernel, which GRUB
    loaded with a single `linux` command (PCR 8);
  - MokList and MokListX are in PCR 14;
  - GRUB's PCR 9 measurements name the kernel and initrd and carry no EFI-stub tags (labels only);
  - every boot-path authority is well-known, and every authority that shim logs after its SbatLevel has the role `shim-vendor`,
    `mok` or `kernel-signer`. A firmware `db` CA such as Microsoft's UEFI CA, or an `option-rom` key, never verifies a
    kernel, so it fails K-1 there;
  - since 0.1.9, no PCR 2 or PCR 4 extension (any logged type except `EV_NO_ACTION`) has the SHA-256 digest of a program on
    Microsoft's dbx list for x64, the optional revocations included (`src/tgos/status/dbxlist.py`), whatever the PC's own
    dbx holds ([D-078](decisions.md#d-078)). The verifier judges with its own copy of the list; the agent sends none. An
    empty copy fails every boot. K-1's evidence `dbx_list` names the list's date, source and number of entries, and the
    revoked digests in log order, at most 8, each with the PCR and event of its first measurement, its table, the date
    Microsoft added it and how many events carry it; `revoked_digests` and `revoked_events` count all. The list is a
    snapshot ([KI-111](known-issues.md)).

  K-1 does not compare the kernel or the initrd with a reference, so an old but validly signed kernel passes
  (threat-model R10). Since 0.1.9, K-10 compares both on TGOS protected boots; an older published release's files still pass
  it. A GRUB build that the verifier's list does not have fails K-1 and MB-2 until the operator adds it
  (threat-model R13).
- **A log with a gap** (since 0.1.9, [D-107](decisions.md#d-107)): when only PCRs that no counted check reads fail to replay and the
  IMA seal holds against the TPM's own PCR 0-9, MB-1 fails and the other checks are judged on the PCRs that replay. MB-2
  and K-1 can then fail or be `unknown`, not pass.
- **SB-1** (since 0.1.9) is `warn` where it would pass, never `fail` for this alone, when the platform key is a known test key (PKfail,
  [D-117](decisions.md#d-117)).
- **K-11** (since 0.1.9) reads which deployment the initrd measured into PCR 11, on TGOS protected boots. It is shown and
  not counted ([D-121](decisions.md#d-121)).
- **K-12** (since 0.1.9) compares the kernel modules in the TPM-bound part of the IMA list with
  `data/reference/kernel-modules.json` for the kernel K-10 matched, on TGOS protected boots, and only with an intact
  `boot_aggregate` seal, and only when the firmware measured Secure Boot as on. The verifier already receives the IMA
  list. Since E-375 (in 0.1.9) the protected entry carries `ima_policy=critical_data`, so the list also holds the kernel's
  version, modules loaded from memory, SELinux's state, and the name and UUID of each device-mapper mapping (for example
  an encrypted volume) set up after IMA started ([threat model §4.7](threat-model.md#47-privacy-a6)). A module that a
  release withdrew after publishing it (`withdrawn_modules`, for example for a known flaw) is named with the reason and
  fails K-12 ([D-134](decisions.md#d-134), E-376). It is shown and not counted ([D-133](decisions.md#d-133)); a relying
  party can require it with `tgos verify-result --require-pass K-12`. An entry's template name is not TPM-bound
  (KI-136): a renamed entry can turn K-12's `fail` into `unknown`, never into `pass` or `warn` (E-378).
- **K-13** (since 0.1.9) reads the posture word that TGOS's initrd measured into PCR 11 right after `enter-initrd`, on TGOS
  protected boots: the lockdown level, the running security modules, `sig_enforce`, `kexec_load_disabled`, the IOMMUs,
  the IOMMU groups' types and the PCI devices without a group by class; version 2 adds the kernel's release, the CPU's
  encryption flags and the devices of each `identity` group, so that K-13 exempts an AMD APU's GPU as IO-1 does
  ([D-216](decisions.md#d-216), E-471). It needs K-11's preconditions and a deployment
  word that shows D-129's lock held. The agent sends nothing new: the word is a record of the PCR 11 log that agents
  from 0.1.9 send. It is shown and not counted ([D-180](decisions.md#d-180), E-377). For the version after 0.1.10 the states of
  a version 2 word decide K-2 to K-5, IO-1 and IO-2 ([D-219](decisions.md#d-219), E-476): a state that contradicts the check
  fails it (IO-2 warns), whatever the attester reports, and one that meets it makes the basis of a remote pass
  `measured`. No other status changes. Every state's result is in K-13's `evidence.requirements`. Version 3 of the word, for the same
  version, ends with `guard=on` or `guard=off`: whether the initrd's guard keeps programs, root's included, out of other programs' memory. `off`
  fails PM-2 by the same rule; `on` changes no status ([D-345](decisions.md#d-345), E-671). A relying party that wants the guard
  looks at `memory_guard` in K-13's facts, or accepts only releases that have it: a start of 0.1.9 or 0.1.10 has none and gives `met`. Verifiers of 0.1.9 and 0.1.10 read versions 1 and 2, and say `unknown` in K-13 for version 3.
- **K-14** (for the version after 0.1.10) reads the settings word, which TGOS's initrd measures right after the posture word: how many of the system's local settings differ from the ones
  the version came with, as twelve numbers (`tgos-settings:v1;services=<n>;dropins=<n>;switches=<n>;loader=<n>;kernel=<n>;devices=<n>;rights=<n>;scripts=<n>;programs=<n>;extensions=<n>;mounts=<n>;other=<n>`, each 0 to 9, `many` or `?`,
  or `tgos-settings:unreadable`). It needs K-11's preconditions. `pass` is zero everywhere for a listed version, `warn` any change, `unknown` everything else. The agent sends nothing new: no name and no digest of a setting is in the evidence. The numbers are in
  `evidence.kinds`. It is shown and not counted ([D-335](decisions.md#d-335), E-650); a relying party can require it with `tgos verify-result --require-pass K-14`. A verifier of 0.1.9 or 0.1.10 with newer lists says `fail` for K-11 and `unknown` for K-13 there; both do not count. Since [D-380](decisions.md#d-380) K-11 is `unknown` too when only the missing mark `pins_deployment` keeps it open ([KI-314](known-issues.md)).
- **K-15** (for the version after 0.1.10) looks the kernel that PCR 4 holds up in `kernel-fixes.json` and names the published repairs
  it lacks: `warn` with the first one and its day, `pass` when none is missing and the list was read at most eight days before the
  verifier's day, `unknown` for a kernel of no TGOS version, without a list, with a list older than eight days that names no missing
  repair, or when MB-2 does not accept the way of the start. It is shown and not counted ([D-340](decisions.md#d-340), E-662).
- **K-5 (remote)** passes if the measured `lsm=` requests bpf and the attester reports bpf as active. Only the request is
  proven; whether the kernel has `CONFIG_BPF_LSM` is attester-reported (threat-model R14). Without a measured `lsm=` or
  without the report K-5 is `unknown`. With K-13's word the active LSMs are measured (above).
- **IO-1 (remote)** passes on what a quote can prove: the measured IOMMU parameters (`intel_iommu=on`, passthrough off,
  allowlisted spellings, nothing that keeps the IOMMU from starting) and no firmware `DMA Protection Disabled`
  EV_EFI_ACTION in PCR 7. That event, required by Microsoft's Kernel DMA Protection OEM rules (TCG PFP 1.06 has none),
  fails IO-1. Whether the IOMMU hardware is active is not measured; attester-reported groups, domain types and DMAR/IVRS
  can only add failures. With K-13's word they are measured, for the devices present in the initrd (above). A verifier that sees only a quote and these logs cannot know more; the basis
  `measured+attester-reported` and the detail say so.
- **K-6** fails if the measured command line has a word that weakens a protection or takes over the boot, for example
  `init=/bin/sh`, `mitigations=off`, `microcode.amd_sha_check=off` or, on the protected entry, `systemd.mask=`. It is a
  reject list: a word TGOS has not reviewed passes (threat-model R14). `vfio_pci.ids=`, `ima_appraise=`, `selinux=0` and
  `enforcing=0` are reported as `warn` and do not count; neither do values that K-2, K-3 or K-4 judge, such as
  `lockdown=none`. The words that select the deployment (`ostree=`, `roothash=`, `usrhash=`, `systemd.verity_*`) are not
  judged (threat-model R10). Without a measured command line K-6 is `unknown`. The list is in
  [policy/cmdline.py](../src/tgos/policy/cmdline.py). Since 0.1.8 ([D-040](decisions.md#d-040)) K-6 reads the line as the kernel
  does and also as systemd, dracut and kmod read `/proc/cmdline` (quotes of `'` and `"`, a backslash kept or unescaped, no stop
  at `--`, module options of any module part): `p='"' systemd.debug_shell=1 '"'` and `-- vfio.enable_unsafe_noiommu_mode=1`
  fail K-6. These readers are ports from memory of their sources (THEORETICAL).
- **PM-2 (remote)** rests on the facts the attester reports (§5.1). Reported failing gives `fail`, reported OK gives
  `pass` (basis `attester-reported`), reported incompletely gives `unknown`. If the attester reports nothing, for
  example an agent older than 0.1.2, PM-2 is `n/a`. On a boot without measured `tgos.mode=protected` it is `n/a`, or
  `unknown` if the event log or the IMA seal does not verify. It can add a failure, never prove enforcement: a remote
  verifier never sees a unit masked in `/etc`, and a lying attester can report "ok" (threat-model R2).
- **VIRT-1** is always present in a remote result: `warn`/`tpm` when the EK chains to a virtual anchor, whatever the
  attester reports; `warn`/`runtime` when the attester discloses virtualization; `unknown`/`runtime` when it claims none
  (never proof of bare metal). In the version after 0.1.10 the signs of a virtual machine give `warn` too: `runtime` for what the attester lists in
  `runtime.virtual_signs` (absent from an older agent) and for the word `hypervisor` in `runtime.cpu_flags` (sent by older agents too), `measured` when only the bound start-up log says it, by naming a firmware for virtual machines. No name in the log
  says nothing: the TPM signs an event's digest and not its text ([KI-395](known-issues.md)).
- **TPM-2** (for 0.9, [D-367](decisions.md#d-367)) is always present in a remote result and never counted. From the maker's lists and the
  firmware version in the quote it says whether the TPM has one of the two flaws of August 2026: `pass` when the maker names the version as
  repaired or never affected, `warn` when the maker names it as affected, `unknown` when nobody says (every AMD and Intel firmware TPM: these
  makers name the repair by another version), `n/a` on a virtual TPM.
- **MB-3** is always present in a remote result. `fail` if the attester-reported `/proc/cmdline` differs from the measured
  line; `unknown` if they are equal, because the report proves nothing, or if one of them is missing.
- **EAC v2 verdict** (`eac_v2_verdict`, decision D-009). It counts `VERDICT_CHECKS` in
  [policy/checks.py](../src/tgos/policy/checks.py): Epic's 12 published checks (TPM-1, MB-1, MB-2, SB-1, SB-2, SB-3, K-1,
  K-2, K-3, K-4, K-5, IO-1), **K-6**, and **PM-2** and **K-10** (the kernel and the initrd of a published TGOS release,
  D-106; since 0.1.9). PM-2 applies to TGOS protected boots only. K-10 is `unknown` on every other boot, so that boot is `not_met`
  (D-330, in the version after 0.1.10; up to 0.1.10 it is `n/a` there).
  - `not_met` — any of the 15 fails, is `unknown` or is missing, or has a status other than `pass`, `warn` and `n/a`;
  - `met_on_virtual_tpm` — none of that, but TPM-1 is `warn` (virtual TPM, or a virtual machine that uses a physical one);
  - `met` — none of that, on a physical TPM.

  `warn` in SB-1, SB-2 or K-6 and `n/a` in PM-2 do not prevent a `met`. All other checks are informational. K-10 reads
  the verifier's own list (its copy next to its shim allowlist, else the installed one); the evidence carries none.

In remote attestation a TPM whose EK chains to a virtual anchor can therefore **never** yield `met`, only
`met_on_virtual_tpm` — the honesty invariant. `tgos status` checks no EK certificate and recognizes a virtual TPM only by
systemd-detect-virt and, in the version after 0.1.10, by a virtual machine's signs (threat-model R7).

---

## 11. Failure semantics

| Condition | Result |
|---|---|
| unknown path | `404`; the body is drained, never parsed |
| no `Content-Length` (e.g. a chunked body) | `411` |
| body above the endpoint's limit, JSON structure above its limits, or a non-ASCII body | `413` or `400` (§2.1); never parsed |
| the verifier is at a limit: connections, open sessions, or no free appraisal slot within 60 s | `503`, `Retry-After: 5` (§2.1) |
| this client address is at its own limit: open sessions, or none of its connections ends within 10 s | `429`, `Retry-After: 5` (§2.1) |
| request not delivered within 120 s (30 s per socket operation) | connection closed |
| malformed key material, bad AK attributes or (since 0.1.9) an EK that is not template L-1 | `400` with reason (`VerifierError`) |
| missing EK certificate | `400` "EK certificate required" |
| EK certificate does not chain to a trusted anchor, or belongs to another key | session opens; the result has `hardware_trust` `untrusted`, TPM-1 `fail` with the reason |
| unknown / expired / already-used session | `400` before the body is buffered |
| the answer's last byte came later than the answer limit (for 0.9: 30 s, D-366) | `400` "... its answer had to be here within 30 s", nothing signed |
| the TPM did not certify the AK, or an answer of the key proof does not hold (for 0.9, D-365) | TPM-1 `fail`, `hardware_trust` `untrusted`, `attestation_key` says which and why |
| evidence malformed, for another session, with other keys, or whose quote (signature, nonce) is not this session's activation token | `400` "… (session left open)", nothing signed, session NOT consumed |
| qualifiedSigner ≠ QN(AK under EK) (enforce) | `quote.ok=false`, TPM-1/MB-1 fail, `hardware_trust` `untrusted` |
| quote does not cover the required PCRs, or its PCR digest does not match the replayed logs (since 0.1.9: except the log gap of §5.1) | `quote.ok=false`, TPM-1/MB-1 fail |
| event log missing or malformed (cannot be parsed, or has no SHA-256 digests) | MB-1 `fail` with the reason; MB-2, SB-2, SB-3 and K-1 are missing (`not_evaluated`), and no other measured check can pass; verdict `not_met` |
| IMA list rejected, for example with more than 300,000 entries | `boot_seal` `missing`, `quote.ok=false` (PCR 10 cannot be derived); TPM-1, MB-1 and MB-2 `fail` |
| any counted check fails | that check `fail`, verdict `not_met`, `failing[]` lists it |
| a counted check is `unknown` or missing | verdict `not_met`; `unverified[]` or `not_evaluated[]` lists it |
| unexpected internal error | `500`, logged; nothing signed |
| tampered result | `verify_result_signature` false ⇒ `tgos verify-result` prints `SIGNATURE INVALID …`, exit 1 |
| result expired, without a valid `expires_at`, or (since 0.1.9) issued more than 300 s in the reader's future | `tgos verify-result` exit 1; `tgos status` shows `NOT CURRENT` |
| the verifier cannot write its records, for example with a full disk (since 0.1.9, [KI-202](known-issues.md)) | `503`, `Retry-After: 60`, and never a result: one that is not recorded is not given |

Failures are explicit and localized. A boot with the hardening unit masked by `systemd.mask=` fails exactly K-6 and PM-2,
and the details name the word and the unit ([evidence/M5/0.1.7/runtime-checks.txt](../evidence/M5/0.1.7/runtime-checks.txt)).

---

## 12. Privacy

- The **EK certificate and EK public key are a permanent, globally-unique hardware identifier**
  ([research/R9 §H](../research/R9-attestation-prior-art.md)); the firmware log carries SMBIOS serials (PCR 1)
  and GPT GUIDs (PCR 5), which the agent no longer sends since 0.1.9 (below). Anti-cheat vendors may *want* EK linkability
  for bans, which conflicts with privacy.
- **TGOS defaults:** local self-check (`tgos status`) needs no network and no EK disclosure; the EK is disclosed
  only at explicit attestation. The dev verifier requires no account, and its results name the TPM by a pseudonym, not by
  the EK (§5.2).
- If the TPM stores no RSA EK certificate, `tgos attest` asks the TPM vendor's service for it, so the vendor sees a lookup
  derived from the EK (up to 0.1.10 at every proof; since version 0.9 about once a month, or at most once an hour while a verifier refuses the certificate; at every proof only while the vendor has none for this TPM, in `tgos session` at most every ten minutes, [D-468](decisions.md#d-468)). `ONLINE_EK_CERT=no` in `/etc/tgos/attestation.conf` prevents that; without a kept
  certificate the development verifier then refuses the session.
- `tgos attest` refuses plain `http://` to non-loopback verifiers unless explicitly allowed (lab), so the EK
  certificate and the event log cross the network only over TLS by default. Since 0.1.9, to a loopback verifier it sends
  them only when root or its own user owns the socket that answers, so another local user cannot collect them on a
  loopback port ([D-070](decisions.md#d-070)).
- The development verifier **stores every appraised evidence body**, with the EK certificate and the event log it was sent, and an
  audit log in its state directory. Release 0.1.8 never deletes them. Since 0.1.9 the oldest are removed once the size limits
  of §2.1 are reached; that is not a retention period. Whoever runs it must decide how long to keep them.
- **Since 0.1.9 ([D-181](decisions.md#d-181), E-379):** the agent sends the firmware log rebuilt by
  `tcg.without_private_data()`. Every event keeps its PCR, type and digests, in order, so the log replays the same; the
  firmware's padding is dropped. The data is left out for GPT, boot variables, handoff tables, platform configuration
  flags, the table of devices and non-host records in every PCR, and for every type in PCR 1, 3, 5 and 6 but separators,
  action strings and configuration variables, whose data the parser binds to the digest. Such an event keeps only an
  empty header where tpm2-tools reads one (a boot variable, a firmware blob, an image load event; D-218). An image load event keeps its
  header and only the device-path parts that the checks show (PCI, ACPI, the file path, a firmware volume, a hard
  drive's partition number); the rest is zeros. The agent reads and rebuilds the log before its first request and sends
  nothing when the parser refuses it. Up to 0.1.8 it sends the whole log. The systemd log is sent for PCR 11 only, so
  PCR 15's machine records stay on the PC.
- **Since 0.1.9, results:** before signing, the verifier writes every file-system identifier of GRUB's PCR 8 text and the
  kernel's line as `<uuid>`, wherever it appears in the result (for example in `boot.measured_kernel_cmdline`) and also
  where a check cut it short: UUIDs, the values of `UUID=`, `PARTUUID=` and `systemd.machine_id=`, and the volume of a
  GRUB `search --fs-uuid`. `HD(n,GPT)` names a partition by its number only.
- **Still sent or stored:** a configuration variable in PCR 1 (bound data), GRUB's text and the kernel's line with their
  UUIDs (PCR 8's digest is the text's digest), IMA's critical data with device-mapper names and UUIDs, the MOK lists and
  PCR 7's certificates, and the EK certificate. Results show `LABEL=`, `/dev/disk/by-id/...` and `ifname=` values as
  they are.
- **Since 0.1.9, one AK per verifier ([D-182](decisions.md#d-182), E-380):** two verifiers' results name two AKs.
- **Since 0.1.9, no clock, counter, boot digest or EK subject in results ([D-184](decisions.md#d-184), E-382):** above, in
  §5. Results are still not unlinkable. They show the TPM's maker, model and firmware version, the IMA entries the TPM
  binds (a count that changes during a start), the words a user added to the kernel's line, and, where the checks show
  them, the subjects of the user's own MOK certificates, unknown modules, processes, devices and device paths. The saved
  `latest.json` adds the unsigned `boot_id`, the same at every verifier during one start; what `tgos attest --json`
  prints does not, so a relying party should get that. Verifiers that compare what they were sent also have the EK certificate, the quote with its
  clock, the PCR values and the event digests, the MOK lists and the IMA list.
- **Planned:** SRK-parented AKs so the quote's counters and firmware version are obfuscated per key (no longer in results
  since E-382, but in the evidence that a verifier receives) (this needs the SRK public area in the
  evidence, so the verifier can check qualifiedSigner = H(H(TPM_RH_OWNER‖Name(SRK))‖Name(AK)), a formula confirmed on
  swtpm); see [threat-model.md §4.7](threat-model.md#47-privacy-a6).

---

## 13. How a commercial vendor could consume or replace this

The agent produces **standard TPM artifacts** — a TPM2_Quote, the EK certificate, the TCG firmware event log, the IMA
list, the raw MOK variables — plus optional runtime context. Any verifier that understands these formats can appraise
them; the dev verifier is not privileged.

- **Replace the verifier.** The agent takes a `--verifier URL`. A vendor could run an endpoint that speaks this protocol
  with its own policy, trust anchors and **EK root store**, and sign with its own key. None is known to exist. Epic's
  EOS already runs a server-side, remote-attestation "system requirements" service (paid advanced service, [research/R1
  §1.2](../research/R1-eac-linux-v2.md)); EAC Linux v2's "secure boot with attestation" plausibly plugs into it.
- **Consume the evidence.** The quote and the logs are standard formats, which Keylime and Microsoft Azure Attestation
  also replay ([research/R9 §I](../research/R9-attestation-prior-art.md), [research/R3
  §3](../research/R3-windows-platform-security-and-maa.md)). The JSON bundle around them is TGOS's own. Since 0.1.9
  ([D-218](decisions.md#d-218), E-473, UNIT) `tools/evidence-files.py` writes a bundle as the files of tpm2-tools, and
  `tools/check-evidence-files.py FOLDER --nonce HEX` checks them with `tpm2_checkquote`, `tpm2_eventlog`, `tpm2_print` and
  OpenSSL alone: the attestation key's attributes and qualified name, the signed PCR selection (read by the tool itself:
  `tpm2_checkquote` before tpm2-tools 5.7 takes the PCR numbers from the PCR file, CVE-2024-29039), the quote, the
  firmware log's replay of PCR 0-9 and 14, the data of each firmware event whose digest covers it (E-474: Secure Boot
  variables and keys, GRUB's commands), IMA's list and `boot_aggregate`, PCR 11's records and the EK certificate. It
  shows that the files agree, not that a TPM made the quote: a software key under a real EK's name passes it too; only an
  activation and, because of CVE-2026-6726, a key proof in the vendor's own session tie the key to the TPM (§4). Keylime, Microsoft Azure Attestation and vendors'
  own verifiers were not tried. The dev verifier exists so a vendor can **audit** the
  reference appraisal (about 11,000 lines of Python with comments in 0.1.9), not so TGOS makes the accept/reject decision.
- **Tie it to the player.** A result with `challenge` says that a PC answered, not whose. For the version after 0.1.10, `session_binding` (§7c) ties it to the player's connection; what a
  maker has to do for that is in [one-pc-one-player.md](one-pc-one-player.md), with an example of both sides.
- **What TGOS never does:** produce an artifact shaped like a vendor token, use vendor names/logos as issuers, or imply
  acceptance. Every result says that it comes from the TGOS DEVELOPMENT verifier and that it is "NOT an attestation
  accepted by Epic Games / Easy Anti-Cheat, BattlEye, Activision RICOCHET or any other anti-cheat vendor" ([research/R9
  §G](../research/R9-attestation-prior-art.md)).

---

## 14. RATS (RFC 9334) role mapping

| RATS role | TGOS |
|---|---|
| **Attester** | `agent/agent.py` on the gaming machine (TPM + tpm2-tools) |
| **Verifier** | `verifier/service.py` (development) — or a vendor's verifier in production |
| **Relying Party** | the anti-cheat vendor / game server that decides whether to admit the session |
| **Endorser** | the TPM manufacturer (EK certificate) and the well-known signing-key owners |
| **Reference Value Provider** | TGOS, with the digests of accepted shim, MokManager and GRUB builds in `data/reference/`; since 0.1.9 also the kernel and initrd of published releases (`boot-files.json`, K-10) ([research/R9 §E](../research/R9-attestation-prior-art.md)) |
| **Evidence** | the `tgos-evidence/1` bundle |
| **Attestation Result** | the `tgos-attestation-result/1` signed object |

Freshness follows RFC 9334 §10 (verifier nonce). Topology is background-check-style (attester → verifier →
signed result the relying party trusts). A production mapping to **EAR / AR4SI** output (clearly labeled as a
local check, using the `incomplete` tier for anything TGOS cannot appraise) is the recommended next step
([research/R9 §G](../research/R9-attestation-prior-art.md)) and is **[PLANNED]**, not implemented.
