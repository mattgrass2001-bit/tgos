#!/usr/bin/env bash
# render-provenance.sh  -> evidence/keys/provenance.md
# Narrative (below) + the per-key tables rendered from data/wellknown-keys/index.json by tools/wellknown_keys.py report.
source "$(dirname "$0")/fetch-lib.sh"
out="$REPO/evidence/keys/provenance.md"
$PY "$REPO/tools/wellknown_keys.py" verify >/dev/null || die "index does not verify; run build-index.py first"
{
cat <<'EOF'
# Well-known signing keys: provenance record

Date: 2026-12-02 (UTC). Work package: KEYS. Files: `data/wellknown-keys/` (index + PEMs), `tools/wellknown_keys.py`,
`tests/test_wellknown_keys.py`, `evidence/keys/` (this file, `scripts/`, `logs/`). Regenerate this file with
`bash evidence/keys/scripts/render-provenance.sh` inside `tgos-lab` after `python3 -I evidence/keys/scripts/build-index.py`.

**What the list is.** Epic's EAC Linux v2 announcement (2026-10-14, re-checked 2026-12-01) names nine owners of
well-known keys but publishes no certificates or fingerprints. `data/wellknown-keys/` maps every owner to the
certificate(s) its signed boot chain actually uses today: **10 certificates counted as well-known** (one per owner,
two for Microsoft, the *Microsoft UEFI CA 2023* flagged **pending Epic confirmation**) plus *Microsoft Option ROM UEFI
CA 2023*, which reports can name but which is **not counted**. Certificates and classes that were examined but
deliberately excluded are listed, with the reason, at the end of this file. This is TGOS's reconstruction, not Epic's list, and a verifier result based on it is not an
anti-cheat vendor decision. Nothing here involves hardware trust; the only measured data used (the Fedora 45 VM event
log) comes from a **VIRTUAL** platform (OVMF + swtpm) and is used only to show which certificate appears in PCR 7.

## Method (every key)

1. **Primary source = the owner's own signed artefact**, downloaded over HTTPS (`curl --proto =https`) into a new,
   empty directory under `/srv/tgos-lab/keys-src/<distro>/` and treated as data (helpers run with `python3 -I`).
   * Distribution CAs: the distribution's **Microsoft-signed shim** from its official package repository, verified
     with the repository's own chain of trust before unpacking:
     Debian/Ubuntu `InRelease` (OpenPGP, `gpgv`) -> `Packages.xz` digest -> `.deb` digest;
     RPM `repomd.xml` (+ `repomd.xml.asc` where published) -> `primary.xml` digest -> package digest -> **RPM header
     OpenPGP signature** (`rpmkeys --checksig` against only that distribution's key, in a throw-away rpm root).
   * Every shim binary is then checked with `sbverify --cert` against the pinned Microsoft UEFI CA 2011 / 2023
     certificates (Microsoft signs a shim only after rhboot/shim-review), and its **`.vendor_cert` section** is parsed
     by `tools/wellknown_keys.py from-shim` (shim `cert_table`: one DER `vendor_cert`, or an EFI_SIGNATURE_LIST
     `vendor_db`, plus the built-in `vendor_dbx`). These are exactly the bytes shim trusts and measures into PCR 7.
   * Universal Blue: the certificate inside the digest-pinned Bazzite image (D-002), plus proof that it is the key that
     verifies that image's kernel (Authenticode) and modules.
   * Microsoft: Microsoft's PKI repository (`www.microsoft.com/pkiops`, target of Microsoft's documented fwlinks).
2. **Second source(s)**, which must be **byte-identical** (`build-index.py` aborts otherwise): the distribution's
   shim-review submission repository (the material reviewed before Microsoft signs), the distribution's own VCS
   (Fedora dist-git), Universal Blue's GitHub repositories, `microsoft/secureboot_objects`, and where available the
   PCR 7 measurement in a genuine event log.
3. **OpenPGP anchors** came from Fedora's own signed packages (`distribution-gpg-keys`, `debian-keyring`) and, for
   Ubuntu, from Debian's `ubuntu-keyring` package fetched through the verified Debian chain; every fingerprint used was
   confirmed against the distribution's website (`logs/signing-keys-crosscheck.log`, table below).
4. **Assembly**: `scripts/build-index.py` reads the certificates from the directories named in the fetch logs
   (`RESULT_DIR=`), checks agreement, takes package names / URLs / digests / signature results from the logs, and
   writes the index through `tools/wellknown_keys.py add_entry()`. `tools/wellknown_keys.py verify` and
   `tests/test_wellknown_keys.py` re-check every pin.
5. **Selection rule**: only certificates that can be PCR 7 authorities (or enrolled MOKs, PCR 14) are listed. Shim
   measures the vendor CA it matched, never the leaf that signed GRUB/the kernel (observed in E-007), so leaf signing
   certificates are not listed. The one leaf in the index is Universal Blue's self-signed MOK, which verifies the kernel
   directly and therefore *is* the PCR 7 authority.

## Summary

EOF
$PY "$REPO/tools/wellknown_keys.py" report | sed -n '1,/^$/p'
cat <<'EOF'
Every certificate SHA-256 above also equals the fingerprint published by the community tool EacReadyChecker (quoted in
`research/R1-eac-linux-v2.md` section 4.8): 12/12 match, including the two excluded ones
(`logs/eacreadychecker-consistency.log`). That list was **not** used as a source; it is an independent consistency check.

## OpenPGP keys that verified the downloads

| Repository | Key (as reported by gpgv / rpmkeys) | Fingerprint | Confirmed on |
|---|---|---|---|
| Fedora 45 Everything | Fedora (45) | `4F50A6114CD5C6976A7F1179655A4B02F577861E` | fedoraproject.org/fedora.gpg |
| Debian trixie / bookworm `InRelease` | Debian Archive Automatic Signing Key (13/trixie), (12/bookworm); Debian Stable Release Key (13/trixie), (12/bookworm) | `04B54C3CDCA79751B16BC6B5225629DF75B188BD`, `B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8`, `41587F7DB8C774BCCF131416762F67A0B2C39DE4`, `4D64FEC119C2029067D6E791F8D2585B8783D481` | ftp-master.debian.org/keys |
| Ubuntu resolute / stonking / noble `InRelease` | Ubuntu Archive Automatic Signing Key (2018) | `F6ECB3762474EDA9D21B7022871920D1991BC93C` | keyserver.ubuntu.com |
| Rocky Linux 10 / 9 / 8 BaseOS | Rocky release keys | `FC226859C0860BF0DDB95B085B106C736FEDFC85`, `21CB256AE16FC54C6E652949702D426D350D275D`, `7051C470A929F454CEBE37B715AF5DAC6D745A60` | dl.rockylinux.org/pub/rocky/RPM-GPG-KEY-Rocky-{10,9,8} |
| AlmaLinux 10 / 9 / 8 BaseOS | AlmaLinux OS 10 / 9 / 8 | `EE6DB7B98F5BF5EDD9DA0DE5DEE5C11CC2A1E572`, `BF18AC2876178908D6E71267D36CB86CB86B3716`, `BC5EDDCADF502C077F1582882AE81E8ACED7258B` | repo.almalinux.org/almalinux/RPM-GPG-KEY-AlmaLinux-{10,9,8} |
| openSUSE Tumbleweed, Leap 16.0, Leap 15.6 (`repomd.xml.asc`, Tumbleweed RPM) | openSUSE Project Signing Key | `AD485664E901B867051AB15F35A2F86E29B700A4` | download.opensuse.org repomd.xml.key |
| SLE 16 shim RPM (in Leap 16.0) | SUSE 16 Package Signing Key | `1C59D66FCD52563A16933DBCFEC28EAF09D9EA69` | suse.com/support/security/keys |
| SLE 15 shim RPM (in Leap 15.6) | SUSE Package Signing Key | `FEAB502539D846DB2C0961CA70AF9E8139DB7C82` | suse.com/support/security/keys |

Fedora's `repomd.xml` is not signed (Fedora relies on RPM signatures), so for Fedora the index step rests on HTTPS and
the package on its RPM signature. All other repositories used here sign their indexes.

## Per-key record
EOF
$PY "$REPO/tools/wellknown_keys.py" report | sed -n '/^### /,$p'
cat <<'EOF'

## Observations made while collecting

* **Universal Blue.** Bazzite's `/etc/pki/akmods/certs/akmods-ublue.der` is the *ublue kernel* key
  (KSIGN_20240711, RSA-4096, valid to 2124). It signs the kernel (the only Authenticode signature on
  `vmlinuz-7.3.5-ogc3.1.fc45`) and all 33 out-of-tree modules; the 5101 in-tree modules carry the per-build kernel key.
  The 2023 *ublue akmods* key is no longer shipped or used and is therefore excluded.
* **Bazzite's shim is Fedora's**: `/usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi` in the pinned image is
  byte-identical (sha256 `351e131d...`) to Fedora 45's signed `shim-x64-16.1-7` package file.
* **One CA per owner today.** Ubuntu 24.04/26.04/26.10, Debian 12/13, Fedora 45, Rocky 8/9/10, AlmaLinux 8/9/10, openSUSE
  Tumbleweed and SLE 15/16 each embed a single CA generation; key rotation happens at the leaf level and old leaves are
  revoked through the shims' `vendor_dbx` (Canonical: 8 revoked signing certificates; openSUSE: 6, identical to SUSE's
  shim-review repository; SLE 16: 6).
* **openSUSE Leap 16.0 boots SUSE's SLE shim** (`shim.sle` SBAT, RPM signed by the SUSE 16 key), so Leap 16 machines show
  the *SUSE Linux Enterprise* CA in PCR 7, not the openSUSE CA.
* **Microsoft 2011 vs 2023.** Current Fedora, Debian, openSUSE, SLE 16, Rocky and AlmaLinux shims carry both Microsoft
  signatures; Ubuntu's 15.8 shims and the SLE 15 shim carry only the 2011 one.
* **AlmaLinux** embeds a `vendor_db` (CA + two expired EV leaves); its current `grubx64.efi` (8, 9 and 10) verifies only
  against the CA.
* **Policy-relevant finding (not fixed here, outside this work package):** when shim verifies through its built-in
  `vendor_cert` it measures the *raw DER* certificate under the name `Shim` (shim 16.1 `verify.c`, the two
  `tpm_measure_variable(L"Shim", ...)` calls), not an EFI_SIGNATURE_DATA. `src/tgos/policy/measured.py:_cert_authority`
  always strips a 16-byte owner GUID first, so such an authority would not parse as a certificate and SB-2/K-1 would
  silently ignore it. Current shims normally match through `MokListRT` first (as observed), so this is an edge case,
  but the parser should accept both forms (`tools/wellknown_keys.py from-eventlog` already does).

## Experiments and failures

| Experiment | Result | Root cause / resolution |
|---|---|---|
| Fedora 45 `updates` repository for `shim-x64` | not present | shim-x64 16.1-7 is only in `releases/45/Everything`; fetched from there. |
| `rpmkeys --checksig` success detection | first run flagged a good package as failed | rpm 6 prints `Header OpenPGP V4 ... signature, key fingerprint: ...: OK` (rpm 4 printed `key ID`); pattern extended. |
| Ubuntu `resolute-updates` / `resolute-security` / `noble-updates` / `noble-security` | no `shim-signed` in those pockets | the current versions are in the release pockets (`resolute`, `noble`); fetched from there. |
| Ubuntu `stonking` (26.10) `InRelease` | no SHA256 section | 26.10 publishes SHA512 only; fetcher now accepts SHA512 (still verified). |
| openSUSE Leap 16.0 shim RPM | NOKEY with openSUSE keys | it is SUSE's SLE 16 binary, signed by the SUSE 16 key (`FEC28EAF09D9EA69`); verified with that key (confirmed on suse.com). |
| SUSE SLE-BCI repositories (15-SP7, 16.0) as an SLE source | signatures OK, but no `shim` package | BCI carries container packages only; full SLE repositories need a subscription. Used SUSE-built, SUSE-signed RPMs redistributed by Leap instead (logs `sle-bci-*.log`). |
| Python rewrite of two helper scripts on Windows | bash failed on `$'\r'` | Windows text mode wrote CRLF; normalised to LF. |
| Background `find /` inside the Bazzite container | too slow on the overlay | replaced by `podman image mount` + targeted paths. |
EOF
} >"$out"
log "wrote $out ($(wc -l <"$out") lines)"
