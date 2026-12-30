# CRLs of the TPM makers' CAs (raw, fetched 2026-12-22, for 0.1.9)

The same 122 addresses as in the first fetch ([2026-12-16](../tpm-crls-2026-12-16/README.md), which says where they come from),
fetched again before the release run of 0.1.9 in a cloud container with `curl -sS -L`, one request per address. Every file in `crl/`
answered HTTP 200; `http://ftpm.amd.com/pki/crl` still answered HTTP 400. [manifest.json](manifest.json) lists, for each file, the
address it came from, its SHA-256 and its size.

71 files are the same bytes as on 2026-12-16, 51 are newer. `tools/tpm_roots.py add-crl` made `data/tpm-roots/revoked.json` from them,
starting without a list: 96 CRLs stored and 182 entries, as before. No certificate was added to the revoked ones, and none was taken
out. The 26 refused CRLs are the same kinds as before: the 24 of NSING and Nations Technologies with an empty issuer alternative name
list, and two copies of Intel's `EK_Platform.crl`. `tests/test_tpm_revocation.py` rebuilds the list from these files and checks that it
is byte-for-byte the stored one.

Fetched once more on 2026-12-23 at 00:43 UTC for 0.1.10, in the same way: all 122 files are the same bytes as here. So the list stays as it is,
and no second copy is kept.

Fetched a third time on 2026-12-29 at 05:42 UTC for 0.9.0, in the same way: all 122 answered HTTP 200, 47 are the same bytes as here and 75 are newer. The list built from them has the same
182 revoked certificates, so the image keeps the list that it has, and no second copy is kept.
