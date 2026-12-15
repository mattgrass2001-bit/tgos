# Two certificates fetched from AMD's fTPM PKI (raw, not verified here)

Fetched on 2026-12-15 at 08:24 UTC on the development PC (cloud containers cannot reach this host), each into the same
fresh, empty directory, with `curl -sS -D <id>.headers.txt -o <id>.body http://ftpm.amd.com/pki/aia/<id>`:

- `http://ftpm.amd.com/pki/aia/264D39A23CEB5D5B49D610044EEBD121`
- `http://ftpm.amd.com/pki/aia/23452201D41C5AB064032BD23F158FEF`

Both answered `HTTP/1.1 200` with `Content-Type: application/octet-stream` and a `.crt` file name; `file` calls both
bodies "Certificate, Version=3". The SHA-256 of each body is in [SHA256SUMS](SHA256SUMS), the response headers are
in the `*.headers.txt` files. Plain HTTP: nothing here says the bytes are AMD's. They are input for KI-68's audit,
which verifies them cryptographically; until then they are not trusted and are not in `data/tpm-roots/`.

Verified, and stored in `data/tpm-roots/physical/amd/` (D-044): see [the KI-68 record](../../audit-2026-12-15/fixes/ki68.md). The
sentence above about the audit and `data/tpm-roots/` described the state when these files were fetched.
