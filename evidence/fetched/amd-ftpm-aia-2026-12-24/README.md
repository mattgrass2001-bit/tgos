# Six issuing certificates fetched from AMD's fTPM PKI

Fetched on 2026-12-24 at 19:59 UTC in a cloud container, each with `curl -sS -D <id>.headers.txt -o <id>.body http://ftpm.amd.com/pki/aia/<id>`. All six answered `HTTP/1.1 200` with `Content-Type: application/octet-stream`.
Plain HTTP: the transport proves nothing. What counts is that the key of the stored root `AMDTPM_RSA_Root_264D39A23CEB5D5B49D610044EEBD121.crt` signed each of them; `tools/tpm_roots.py add-intermediate` checked that before it stored them in
`data/tpm-roots/intermediates/amd/` (E-915, [record](../../fixes/honest-pcs/README.md)).

| Address ends in | Issuer's name | A second source |
|---|---|---|
| `83F3AC1A6FBB594759712561229ACFB6` | `TPMINTRM` | the same file in [Manouchehri/AMD-fTPM](https://github.com/Manouchehri/AMD-fTPM), `chain.pem` |
| `2BDEA5B81C045B536EE60CA3653E4B1B` | `PRG-ZP` | the same file in [osresearch/safeboot](https://github.com/osresearch/safeboot/tree/master/certs), `certs/` |
| `01F7DE3D30F15BE252C0AFCC1A0A562C` | `PRG-CZ` | the same |
| `1EEA5C967B0557D56AC61D4EE4DB235C` | `PRG-ST` | the same |
| `7ABAE76EBBA151415337F49A77CB1C3E` | `PRG-RV` (another key than the package's) | the same key in an older copy of the certificate there |
| `8F557BF02FBA534642DF289FF945CD40` | `PRG-SSP` (another key than the package's) | the same key in an older copy of the certificate there |

The addresses come from the names of the files in safeboot, and the first from a genuine EK certificate that its owner published. The SHA-256 of each body is in [SHA256SUMS](SHA256SUMS), the answers' headers are in the `*.headers.txt` files.
