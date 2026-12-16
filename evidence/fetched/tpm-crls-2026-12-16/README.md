# CRLs of the TPM makers' CAs (raw, fetched 2026-12-16)

Fetched on 2026-12-16 in a cloud container with `curl -sS -L`, one request per address. Every file in `crl/` answered
HTTP 200. [manifest.json](manifest.json) lists, for each file, the address it came from, its SHA-256 and its size.

Where the addresses come from:

- 37 addresses are the `cRLDistributionPoints` of the certificates stored in `data/tpm-roots` (the CRLs of the CAs that
  issued them, mostly the roots).
- 85 addresses are the CRLs of stored issuing CAs (Infineon OPTIGA, Nationz, NSING, Nations Technologies), named after
  the pattern their makers use (`http://pki.infineon.com/OptigaRsaMfrCA036/OptigaRsaMfrCA036.crl` and so on). These are
  the CRLs that would revoke EK certificates. All 85 are empty (the 24 of NSING and Nations as read by `cryptography` 50;
  they are not stored, see below).
- `http://ftpm.amd.com/pki/crl`, the address that the 38 stored AMD fTPM issuing CAs name, answered HTTP 400. It is a
  folder, not a file, and no CRL was read for them.

Plain HTTP for most addresses: the transport proves nothing. A CRL counts only through `tools/tpm_roots.py add-crl`, which
checks its signature with the key of a stored CA. 96 of the 122 went into `data/tpm-roots/revoked.json`. Of the other
26, two are the same bytes as a stored one under another address (Intel's `EK_Platform.crl` on three hosts), and the 24 CRLs of NSING and Nations Technologies carry an issuer alternative name
extension that is an empty list (`30 00`; RFC 5280 asks for at least one name). `cryptography` 51 refuses those 24 and 50
read them (all 24 empty), so the first list held them and CI, on 51, could not rebuild it; `add-crl` now refuses them
with every release ([KI-145](../../../docs/known-issues.md)). Intel's `OnDie_CA.crl` is not strict DER either (NULL
parameters after its ECDSA algorithm); since E-239 `add-crl` reads it without them and checks its signature over its
own bytes. `tests/test_tpm_revocation.py`
rebuilds the list from these files and checks that it is byte-for-byte the stored one.

What the CRLs say: [the E-237 record](../../fixes/tpm-revocation/README.md).
