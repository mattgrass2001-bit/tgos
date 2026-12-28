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

1. **Primary source = the owner's own signed artifact**, downloaded over HTTPS (`curl --proto =https`) into a new,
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

| Key (id) | Epic owner | Subject CN | SPKI SHA-256 | Certificate SHA-256 | Validity |
|---|---|---|---|---|---|
| `canonical-master-ca` | Canonical Ltd. Master Certificate Authority | Canonical Ltd. Master Certificate Authority | `ae85a459a6090d55e292890604de2a7e7c9e5e8e08e313e1a726d170aa74b62a` | `ed1fe72cb9ca31c9af5b757afcd733323d675825032e6ced7fe1ae9eb767998c` | 2012-04-12 .. 2042-04-11 |
| `fedora-secure-boot-ca-20200709` | Fedora Secure Boot CA | fedoraca | `a4dd15ca4435f5d222d4e0aa149561b71aaa6ee5b09b810613914900508a176c` | `a3b384810d48f1666d5df01c0684c5f5325b57ef5dee5223d9bf66aeefef332e` | 2020-07-13 .. 2037-01-19 |
| `universal-blue-ksign-20240711` | Universal Blue | ublue kernel | `d4a2d02f646009ad6e2ea837db17c54f7d5923146922752380896122314459f9` | `4e5c68474cb133fd8984d9599762cece9100c3e6cd8a9709aeaabd85dd9e70d1` | 2024-07-11 .. 2124-06-17 |
| `debian-secure-boot-ca` | Debian Secure Boot CA | Debian Secure Boot CA | `767a4e815968c891a89c8b761e03fd39945c17109a419780cee63572c251a823` | `079646974bce09b1f04da67bd722d1fb0947ae4c4010bccdbba52d5b23cbf1a2` | 2016-08-16 .. 2046-08-09 |
| `opensuse-secure-boot-ca` | openSUSE Secure Boot CA | openSUSE Secure Boot CA | `f1b76bcfe078f730afc8d874dc37fcd8fb58b31dba576a91e2bbd122a8e18368` | `207c5da802269733f7e69bfb38dddc35dc139747dc751dc9bb04c69d5befbb7d` | 2013-08-26 .. 2035-07-22 |
| `suse-sle-secure-boot-ca` | SUSE Linux Enterprise Secure Boot CA | SUSE Linux Enterprise Secure Boot CA | `5b464a77c657209071742b518ad46b23bcb820666a1fc523b455e8756ac0dcfb` | `c315e37690d6847d6603db8c6f7b4c20aae7c89af3bf5e8e41c48416ea1da5b4` | 2013-04-18 .. 2035-03-14 |
| `rocky-secure-boot-root-ca` | Rocky Linux Secure Boot Root CA | Rocky Linux Secure Boot Root CA | `e82cbfa3e0c9174e2dcc5c12ad82b85ff60d6a1693c61cbe17f7b6fc4ad2a421` | `bbeba8b37ab5d2289ff1e820527c852c5e9ee713ab8d14fc899ee60dd7464227` | 2021-06-20 .. 2031-06-18 |
| `microsoft-uefi-ca-2011` | Microsoft UEFI CA | Microsoft Corporation UEFI CA 2011 | `2c627ccbb690409550ad6e2d46a03eb10aa6d62d272a5dc3c86a8863ae19b2bb` | `48e99b991f57fc52f76149599bff0a58c47154229b9f8d603ac40d3500248507` | 2011-06-27 .. 2026-06-27 |
| `microsoft-uefi-ca-2023` | Microsoft UEFI CA (pending Epic confirmation) | Microsoft UEFI CA 2023 | `f0f6d23f74457473749a72d5aa55b9efe491dd0bc3068905b019940abe8b5cc3` | `f6124e34125bee3fe6d79a574eaa7b91c0e7bd9d929c1a321178efd611dad901` | 2023-06-13 .. 2038-06-13 |
| `microsoft-option-rom-uefi-ca-2023` | not on Epic's list | Microsoft Option ROM UEFI CA 2023 | `70b05022adf8de3061983894f3be9140205f84aaa49a860734337a45d9d93d4a` | `e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f1` | 2023-10-26 .. 2038-10-26 |
| `almalinux-secure-boot-ca` | AlmaLinux Secure Boot CA | AlmaLinux Secure Boot CA | `2063cf7f237f20693651ff2e4f7670f6a124d49f0f7874444b33f235b1494546` | `3d5c198dc5849ce40d55d6a88fcac398327d84d6aa25e0b91e89757b727e6dea` | 2024-03-14 .. 2034-03-14 |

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
### Canonical Ltd. Master Certificate Authority (`canonical-master-ca`)

| Field | Value |
|---|---|
| Epic owner | Canonical Ltd. Master Certificate Authority |
| Vendor | Canonical Ltd. (Ubuntu) |
| Subject | `CN=Canonical Ltd. Master Certificate Authority,O=Canonical Ltd.,L=Douglas,ST=Isle of Man,C=GB` |
| Issuer | `CN=Canonical Ltd. Master Certificate Authority,O=Canonical Ltd.,L=Douglas,ST=Isle of Man,C=GB` |
| Serial | `b94124a0182c9267` |
| Validity (UTC) | 2012-04-12 .. 2042-04-11 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `ae85a459a6090d55e292890604de2a7e7c9e5e8e08e313e1a726d170aa74b62a` |
| Certificate SHA-256 | `ed1fe72cb9ca31c9af5b757afcd733323d675825032e6ced7fe1ae9eb767998c` |
| Roles | shim-vendor |
| Primary source | Vendor certificate embedded in Ubuntu's Microsoft-signed shim (shim-signed 1.59+15.8-0ubuntu2, Ubuntu 26.04/26.10; same CA in 24.04 shim-signed 1.58+15.8-0ubuntu1). |
| Second source | Canonical shim-review submission (rhboot/shim-review#298): github.com/CanonicalLtd/shim-review @ ubuntu-shim-amd64+arm64-20221118 (commit d41bd0149cd0, 2022-11-18T19:16:39Z) canonical-uefi-ca.der (git blob b4098d9cd81ea586602804afcf876e6247230081) -- byte-identical. Log: evidence/keys/logs/second-canonical-shim-review.log |
| Retrieved | 2026-12-02 |

- **Ubuntu 26.04 LTS 'resolute' (archive.ubuntu.com): shim-signed 1.59+15.8-0ubuntu2 (amd64)**: InRelease (resolute 26.04, Thu, 23 Apr 2026 17:07:15 UTC) OpenPGP-verified with gpgv: Good signature from Ubuntu Archive Automatic Signing Key (2018) <ftpmaster@ubuntu.com>. Packages.xz digest from InRelease OK, .deb digest from Packages OK (.deb sha256 f8ed71ce2d91a304b6d5eb84997f846f331b554578bc02dbfe78e13ad8ac81a9, 667236 bytes). 6 distinct shim binaries in the package, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011; SBAT shim.ubuntu,1,Ubuntu,shim,15.8-0ubuntu2,https://www.ubuntu.com/. Logs: evidence/keys/logs/ubuntu-resolute-shim-signed.log, evidence/keys/logs/ubuntu-resolute-shim-inspect.log.
  - `https://archive.ubuntu.com/ubuntu/pool/main/s/shim-signed/shim-signed_1.59+15.8-0ubuntu2_amd64.deb`
  - `https://archive.ubuntu.com/ubuntu/dists/resolute/InRelease`

- **Ubuntu 26.10 'stonking' (identical .deb): shim-signed 1.59+15.8-0ubuntu2 (amd64)**: InRelease (stonking 26.10, Thu, 15 Oct 2026 12:18:34 UTC) OpenPGP-verified with gpgv: Good signature from Ubuntu Archive Automatic Signing Key (2018) <ftpmaster@ubuntu.com>. Packages.xz digest from InRelease OK, .deb digest from Packages OK (.deb sha256 f8ed71ce2d91a304b6d5eb84997f846f331b554578bc02dbfe78e13ad8ac81a9, 667236 bytes). 6 distinct shim binaries in the package, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011; SBAT shim.ubuntu,1,Ubuntu,shim,15.8-0ubuntu2,https://www.ubuntu.com/. Logs: evidence/keys/logs/ubuntu-stonking-shim-signed.log, evidence/keys/logs/ubuntu-stonking-shim-inspect.log.
  - `https://archive.ubuntu.com/ubuntu/pool/main/s/shim-signed/shim-signed_1.59+15.8-0ubuntu2_amd64.deb`
  - `https://archive.ubuntu.com/ubuntu/dists/stonking/InRelease`

- **Ubuntu 24.04 LTS 'noble': shim-signed 1.58+15.8-0ubuntu1 (amd64)**: InRelease (noble 24.04, Thu, 25 Apr 2024 15:10:33 UTC) OpenPGP-verified with gpgv: Good signature from Ubuntu Archive Automatic Signing Key (2018) <ftpmaster@ubuntu.com>. Packages.xz digest from InRelease OK, .deb digest from Packages OK (.deb sha256 ba9b5d80e5d886c30664f2bebfb5c2fcce3b9b40f16fc46cba49c19a91c8059c, 664576 bytes). 4 distinct shim binaries in the package, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011; SBAT shim.ubuntu,1,Ubuntu,shim,15.8-0ubuntu1,https://www.ubuntu.com/. Logs: evidence/keys/logs/ubuntu-noble-shim-signed.log, evidence/keys/logs/ubuntu-noble-shim-inspect.log.
  - `https://archive.ubuntu.com/ubuntu/pool/main/s/shim-signed/shim-signed_1.58+15.8-0ubuntu1_amd64.deb`
  - `https://archive.ubuntu.com/ubuntu/dists/noble/InRelease`

Notes:
- Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel (observed: evidence/E-005, DEVELOPMENT.md E-007).
- The Ubuntu shims' vendor_dbx revokes Canonical's earlier signing leaves: 'Canonical Ltd. Secure Boot Signing' (2012), (2017), (ESM 2018), (2019), (Ubuntu Core 2019), (2021 v1), (2021 v2), (2021 v3); the current signer seen on shimx64.efi.dualsigned is 'Canonical Ltd. Secure Boot Signing (2022 v1)', also under this CA.
- Ubuntu 24.04/26.04/26.10 shims (15.8) are signed by Microsoft UEFI CA 2011 only, not by Microsoft UEFI CA 2023.
- Seen in all 6 shim binaries of the 26.04 package.

### Fedora Secure Boot CA (20200709) (`fedora-secure-boot-ca-20200709`)

| Field | Value |
|---|---|
| Epic owner | Fedora Secure Boot CA |
| Vendor | Fedora Project / Red Hat (Fedora and derivatives incl. Universal Blue images) |
| Subject | `CN=fedoraca,OU=Fedora Secure Boot CA 20200709,O=Red Hat\, Inc.,L=Cambridge,ST=Massachusetts,C=US` |
| Issuer | `CN=fedoraca,OU=Fedora Secure Boot CA 20200709,O=Red Hat\, Inc.,L=Cambridge,ST=Massachusetts,C=US` |
| Serial | `2239af04130c4444b3f377edbe1af786` |
| Validity (UTC) | 2020-07-13 .. 2037-01-19 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `a4dd15ca4435f5d222d4e0aa149561b71aaa6ee5b09b810613914900508a176c` |
| Certificate SHA-256 | `a3b384810d48f1666d5df01c0684c5f5325b57ef5dee5223d9bf66aeefef332e` |
| Roles | shim-vendor |
| Primary source | Vendor certificate embedded in Fedora 45's Microsoft-signed shim-x64-16.1-7; the pinned Bazzite image carries the byte-identical shimx64.efi. |
| Second source | Fedora dist-git rpms/shim-unsigned-x64 (rawhide and f45 branches): https://src.fedoraproject.org/rpms/shim-unsigned-x64/raw/rawhide/f/fedora-ca-20200709.cer (sha256 a3b384810d48f1666d5df01c0684c5f5325b57ef5dee5223d9bf66aeefef332e), https://src.fedoraproject.org/rpms/shim-unsigned-x64/raw/f45/f/fedora-ca-20200709.cer (sha256 a3b384810d48f1666d5df01c0684c5f5325b57ef5dee5223d9bf66aeefef332e) -- byte-identical. Log: evidence/keys/logs/second-fedora-dist-git.log<br>Measured: PCR 7 EV_EFI_VARIABLE_AUTHORITY 'MokListRT' that verified GRUB and the kernel in the genuine TCG log of the Fedora 45 Cloud VM (tests/vectors/fc45-generic/eventlog.bin; VIRTUAL platform). Log: evidence/keys/logs/fc45-eventlog-pcr7-certs.log<br>Bazzite 45.20261125 image (digest b0c3d992...) /usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi sha256 351e131d3c4a636704e9cae7d1296baf8a05beca9922cfebbfa48933c9bf1ad3 == Fedora package file. Log: evidence/keys/logs/ublue-bazzite.log |
| Retrieved | 2026-12-02 |

- **Fedora 45 (dl.fedoraproject.org releases/45/Everything): shim-x64 0:16.1-7 (x86_64)**: repository publishes no repomd.xml signature (HTTPS only); primary.xml digest OK; package digest from primary.xml OK (sha256 04b7132d6316bff71427120b6aba85eb4490b2621ccb2f2559bd321ccb25f028, 497743 bytes); RPM header OpenPGP signature OK with key fingerprint 4f50a6114cd5c6976a7f1179655a4b02f577861e (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-x64-16.1-7.x86_64 buildtime=Tue 31 Mar 2026 01:18:17 PM CDT vendor=Fedora Project packager=Fedora Project sourcerpm=shim-16.1-7.src.rpm. 1 distinct shim binary, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.fedora,3,The Fedora Project,shim,16.1-1,https://src.fedoraproject.org/rpms/shim-unsigned-x64. Logs: evidence/keys/logs/fedora-45-shim-x64.log, evidence/keys/logs/fedora-45-shim-x64-inspect.log.
  - `https://dl.fedoraproject.org/pub/fedora/linux/releases/45/Everything/x86_64/os/Packages/s/shim-x64-16.1-7.x86_64.rpm`

Notes:
- Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel (observed: evidence/E-005, DEVELOPMENT.md E-007).
- Measured as a 'MokListRT' authority (shim mirrors its vendor certificate into MokListRT), not as 'Shim'.
- Fedora's 2012 CA ('CN=Fedora Secure Boot CA', expired 2022-12-05) is not embedded in any current Fedora shim; see 'excluded'.

### Universal Blue kernel/akmods signing key (KSIGN_20240711, CN=ublue kernel) (`universal-blue-ksign-20240711`)

| Field | Value |
|---|---|
| Epic owner | Universal Blue |
| Vendor | Universal Blue (Bazzite and the other Universal Blue images) |
| Subject | `1.2.840.113549.1.9.1=security@universal-blue.org,CN=ublue kernel,OU=kernel signing,O=Universal Blue` |
| Issuer | `1.2.840.113549.1.9.1=security@universal-blue.org,CN=ublue kernel,OU=kernel signing,O=Universal Blue` |
| Serial | `7df87af5dee738d9fac2f8a38219374be0a180a7` |
| Validity (UTC) | 2024-07-11 .. 2124-06-17 |
| Key / CA flag | RSA-4096 / CA=False |
| SPKI SHA-256 (pin) | `d4a2d02f646009ad6e2ea837db17c54f7d5923146922752380896122314459f9` |
| Certificate SHA-256 | `4e5c68474cb133fd8984d9599762cece9100c3e6cd8a9709aeaabd85dd9e70d1` |
| Roles | mok, kernel-signer, module-signer |
| Primary source | /etc/pki/akmods/certs/akmods-ublue.der from ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d (Bazzite 45.20261125; owned by rpm ublue-os-akmods-addons-0.8-1.fc45), read with podman run --entrypoint cat. |
| Second source | Universal Blue akmods repository: github.com/ublue-os/akmods @ main (commit 6b77095b5454, 2026-11-29T19:48:02Z) certs/production/KSIGN_20240711.der (git blob cc56e52433606f0a8cb5098ec1d082ca9ae4d8d9) -- byte-identical. Log: evidence/keys/logs/second-ublue-akmods-main.log<br>Universal Blue akmods repository: github.com/ublue-os/akmods @ main (commit 6b77095b5454, 2026-11-29T19:48:02Z) certs/public_key.der (git blob cc56e52433606f0a8cb5098ec1d082ca9ae4d8d9) -- byte-identical. Log: evidence/keys/logs/second-ublue-akmods-main.log<br>Universal Blue kernel-cache repository (archived): github.com/ublue-os/kernel-cache @ main (commit ce60aa68d283, 2025-02-06T04:39:17Z) certs/public_key.der (git blob cc56e52433606f0a8cb5098ec1d082ca9ae4d8d9) -- byte-identical. Log: evidence/keys/logs/second-ublue-kernel-cache.log |
| Retrieved | 2026-12-02 |

- **Pinned Bazzite image (D-002)**: podman run --rm --network=none --entrypoint cat <image> /etc/pki/akmods/certs/akmods-ublue.der; identical copy at /usr/share/ublue-os/etc/pki/akmods/certs/akmods-ublue.der. The image's kernel 7.3.5-ogc3.1.fc45.x86_64 (vmlinuz sha256 4da7444c0b19515b5e0ba302d59e73cc2be5fb491fe803451df4f9d296354016) carries one Authenticode signature by 'CN=ublue kernel' that verifies against this certificate (sbverify OK) and not against the Fedora or Microsoft CAs. Module signers over all modules: 5101 x Build time autogenerated kernel key (sig_key 55A1298BE75CAAB175828834DD265A2FE567B60D); 33 x ublue kernel (sig_key 7DF87AF5DEE738D9FAC2F8A38219374BE0A180A7) -- every out-of-tree module (xone, openrazer, v4l2loopback, ...) is signed by this key, whose serial is the sig_key. Log: evidence/keys/logs/ublue-bazzite.log
  - `https://ghcr.io/v2/ublue-os/bazzite/manifests/sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d`

Notes:
- The file is named akmods-ublue.der but its subject is 'CN=ublue kernel, OU=kernel signing, O=Universal Blue'; Universal Blue replaced its 2023 'ublue akmods' key with this one on 2024-07-19 (ublue-os/akmods commit 20fce9fe, 'Enable Dual Signing for akmods'; history in evidence/keys/logs/second-ublue-akmods-history.log). The old key is listed under 'excluded'.
- SPKI pin d4a2d02f646009ad6e2ea837db17c54f7d5923146922752380896122314459f9 = the key named in DEVELOPMENT.md D-002.
- Valid until 2124; Universal Blue keys are MOKs over Fedora's shim, not shim vendor certificates.
- Leaf (non-CA) certificate kept on purpose: self-signed signing certificate (no CA flag) that users enroll as a MOK; it verifies Bazzite's kernel directly, so it is the MokListRT authority in PCR 7 and an entry of MokList in PCR 14.

### Debian Secure Boot CA (`debian-secure-boot-ca`)

| Field | Value |
|---|---|
| Epic owner | Debian Secure Boot CA |
| Vendor | Debian |
| Subject | `CN=Debian Secure Boot CA` |
| Issuer | `CN=Debian Secure Boot CA` |
| Serial | `ed54a1d5af8748948d9f8932ee9c7c34` |
| Validity (UTC) | 2016-08-16 .. 2046-08-09 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `767a4e815968c891a89c8b761e03fd39945c17109a419780cee63572c251a823` |
| Certificate SHA-256 | `079646974bce09b1f04da67bd722d1fb0947ae4c4010bccdbba52d5b23cbf1a2` |
| Roles | shim-vendor |
| Primary source | Vendor certificate embedded in Debian's Microsoft-signed shim (shim-signed 1.51~1+deb13u1+16.1-2~deb13u1 in trixie; identical in bookworm 1.51~1+deb12u1+16.1-2~deb12u1). |
| Second source | Debian shim-review submission for trixie (rhboot/shim-review#536): github.com/steve-mcintyre/shim-review @ debian-13-shim-amd64-arm64-20260406 (commit 6ead6d6c6ea9, 2026-04-06T21:06:07Z) debian-uefi-ca.der (git blob 1dd6ee16693289ae2cfaa4fd9a7bc89e82075654) -- byte-identical. Log: evidence/keys/logs/second-debian-shim-review.log |
| Retrieved | 2026-12-02 |

- **Debian 13 'trixie' (deb.debian.org): shim-signed 1.51~1+deb13u1+16.1-2~deb13u1 (amd64)**: InRelease (stable 13.8, Sat, 21 Nov 2026 09:15:44 UTC) OpenPGP-verified with gpgv: Good signature from Debian Archive Automatic Signing Key (12/bookworm) <ftpmaster@debian.org>; Good signature from Debian Archive Automatic Signing Key (13/trixie) <ftpmaster@debian.org>; Good signature from Debian Stable Release Key (13/trixie) <debian-release@lists.debian.org>. Packages.xz digest from InRelease OK, .deb digest from Packages OK (.deb sha256 3c802fa303c0e6bf126adee74028d1042e3120360d159c2c05181dc9b2f61005, 346976 bytes). 1 distinct shim binary in the package, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.debian,1,Debian,shim,16.1,https://tracker.debian.org/pkg/shim. Logs: evidence/keys/logs/debian-trixie-shim-signed.log, evidence/keys/logs/debian-trixie-shim-inspect.log.
  - `https://deb.debian.org/debian/pool/main/s/shim-signed/shim-signed_1.51~1+deb13u1+16.1-2~deb13u1_amd64.deb`
  - `https://deb.debian.org/debian/dists/trixie/InRelease`

- **Debian 12 'bookworm' (deb.debian.org): shim-signed 1.51~1+deb12u1+16.1-2~deb12u1 (amd64)**: InRelease (oldstable 12.15, Sat, 11 Jul 2026 10:16:37 UTC) OpenPGP-verified with gpgv: Good signature from Debian Archive Automatic Signing Key (12/bookworm) <ftpmaster@debian.org>; Good signature from Debian Archive Automatic Signing Key (13/trixie) <ftpmaster@debian.org>; Good signature from Debian Stable Release Key (12/bookworm) <debian-release@lists.debian.org>. Packages.xz digest from InRelease OK, .deb digest from Packages OK (.deb sha256 c2acf5e559664bbadb7ce5789f9a321f39754a34854d3097b8cc0369df513b3b, 350384 bytes). 1 distinct shim binary in the package, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.debian,1,Debian,shim,16.1,https://tracker.debian.org/pkg/shim. Logs: evidence/keys/logs/debian-bookworm-shim-signed.log, evidence/keys/logs/debian-bookworm-shim-inspect.log.
  - `https://deb.debian.org/debian/pool/main/s/shim-signed/shim-signed_1.51~1+deb12u1+16.1-2~deb12u1_amd64.deb`
  - `https://deb.debian.org/debian/dists/bookworm/InRelease`

Notes:
- Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel (observed: evidence/E-005, DEVELOPMENT.md E-007). Debian signs each component (linux, grub2, shim helpers, fwupd) with its own 'Debian Secure Boot Signer' leaf under this CA.
- Debian's archive keys were taken from Fedora's signed debian-keyring package and confirmed against ftp-master.debian.org (signing-keys-crosscheck.log).

### openSUSE Secure Boot CA (`opensuse-secure-boot-ca`)

| Field | Value |
|---|---|
| Epic owner | openSUSE Secure Boot CA |
| Vendor | openSUSE Project (Tumbleweed) |
| Subject | `1.2.840.113549.1.9.1=build@opensuse.org,O=openSUSE Project,L=Nuremberg,C=DE,CN=openSUSE Secure Boot CA` |
| Issuer | `1.2.840.113549.1.9.1=build@opensuse.org,O=openSUSE Project,L=Nuremberg,C=DE,CN=openSUSE Secure Boot CA` |
| Serial | `1` |
| Validity (UTC) | 2013-08-26 .. 2035-07-22 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `f1b76bcfe078f730afc8d874dc37fcd8fb58b31dba576a91e2bbd122a8e18368` |
| Certificate SHA-256 | `207c5da802269733f7e69bfb38dddc35dc139747dc751dc9bb04c69d5befbb7d` |
| Roles | shim-vendor |
| Primary source | Vendor certificate embedded in openSUSE Tumbleweed's Microsoft-signed shim-opensuse.efi (shim-16.1-4.2); the package also ships it as /usr/share/efi/x86_64/shim-opensuse.der (identical). |
| Second source | SUSE's shim-review submission (rhboot/shim-review#487): github.com/rfrohl/shim-review @ SUSE-Leap16.0-shim-16.1-20250819 (commit b9f8b7cee3e6, 2025-10-16T13:17:42Z) shim/openSUSE-UEFI-CA-Certificate.crt (git blob e943169a784ae7b306ee4865b37ae9aa49dca76a) -- byte-identical. Log: evidence/keys/logs/second-opensuse-shim-review.log |
| Retrieved | 2026-12-02 |

- **openSUSE Tumbleweed (download.opensuse.org): shim 0:16.1-4.2 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from openSUSE Project Signing Key <opensuse@opensuse.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 3338c457679c481b88e8070ce7217d9ece3d4a3590cb44a4e75cfda20381b95c, 538039 bytes); RPM header OpenPGP signature OK with key fingerprint ad485664e901b867051ab15f35a2f86e29b700a4 (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-16.1-4.2.x86_64 buildtime=Wed 17 Jun 2026 12:14:51 AM CDT vendor=openSUSE packager=https://bugs.opensuse.org sourcerpm=shim-leap-16.1-4.2.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.opensuse,1,The openSUSE project,shim,16.1,mail:security@suse.de. Logs: evidence/keys/logs/opensuse-tumbleweed-shim.log, evidence/keys/logs/opensuse-tumbleweed-shim-inspect.log.
  - `https://download.opensuse.org/tumbleweed/repo/oss/x86_64/shim-16.1-4.2.x86_64.rpm`

Notes:
- Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel (observed: evidence/E-005, DEVELOPMENT.md E-007).
- One CA generation since 2013 (valid to 2035-07-22); the generations are the 'openSUSE Secure Boot Signkey' leaves. The Tumbleweed shim's vendor_dbx holds six revoked Signkey certificates (four distinct keys); SUSE's shim-review repository carries the identical six certificates as revoked-openSUSE-UEFI-SIGN-Certificate-<date> files (2013-01 .. 2022-06; log evidence/keys/logs/second-opensuse-revoked-signkeys.log).
- openSUSE Leap 16.0 and 15.6 ship SUSE's SLE shim (shim.sle SBAT, RPMs signed by SUSE) and are therefore verified by the SUSE Linux Enterprise CA, not this one.

### SUSE Linux Enterprise Secure Boot CA (`suse-sle-secure-boot-ca`)

| Field | Value |
|---|---|
| Epic owner | SUSE Linux Enterprise Secure Boot CA |
| Vendor | SUSE (SUSE Linux Enterprise 15 and 16; also openSUSE Leap 15.6 and 16.0, which ship SUSE's shim) |
| Subject | `1.2.840.113549.1.9.1=build@suse.de,OU=Build Team,O=SUSE Linux Products GmbH,L=Nuremberg,C=DE,CN=SUSE Linux Enterprise Secure Boot CA` |
| Issuer | `1.2.840.113549.1.9.1=build@suse.de,OU=Build Team,O=SUSE Linux Products GmbH,L=Nuremberg,C=DE,CN=SUSE Linux Enterprise Secure Boot CA` |
| Serial | `1` |
| Validity (UTC) | 2013-04-18 .. 2035-03-14 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `5b464a77c657209071742b518ad46b23bcb820666a1fc523b455e8756ac0dcfb` |
| Certificate SHA-256 | `c315e37690d6847d6603db8c6f7b4c20aae7c89af3bf5e8e41c48416ea1da5b4` |
| Roles | shim-vendor |
| Primary source | Vendor certificate embedded in SUSE's Microsoft-signed shim-sles.efi: SLE 16 shim-16.1-160000.3.1 (RPM signed by 'SUSE 16 Package Signing Key') and SLE 15 shim-15.8-150300.4.20.2 (RPM signed by 'SUSE Package Signing Key'), both as redistributed unchanged in openSUSE Leap. |
| Second source | SUSE's shim-review submission for SLE (rhboot/shim-review#489): github.com/rfrohl/shim-review @ SUSE-SLES15.3-shim-16.1-20250821 (commit 6c5f509eb284, 2025-10-17T12:50:54Z) shim/SLES-UEFI-CA-Certificate.crt (git blob 7efd6c89ca7de1b9300d3e39cd3cd335f5c0b759) -- byte-identical. Log: evidence/keys/logs/second-suse-shim-review.log |
| Retrieved | 2026-12-02 |

- **SUSE Linux Enterprise 16 shim as redistributed in openSUSE Leap 16.0 (download.opensuse.org): shim 0:16.1-160000.3.1 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from openSUSE Project Signing Key <opensuse@opensuse.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 a0227de813f683ffba1503145dd21799ab4b178340d5c8c29c321146ffb1873b, 578579 bytes); RPM header OpenPGP signature OK with key fingerprint 1c59d66fcd52563a16933dbcfec28eaf09d9ea69 (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-16.1-160000.3.1.x86_64 buildtime=Wed 28 Oct 2026 11:28:56 PM CDT vendor=SUSE LLC <https://www.suse.com/> packager=https://www.suse.com/ sourcerpm=shim-16.1-160000.3.1.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.sle,1,SUSE Linux Enterprise,shim,16.1,mail:security@suse.de. Logs: evidence/keys/logs/opensuse-leap-16.0-shim.log, evidence/keys/logs/opensuse-leap-16.0-shim-inspect.log.
  - `https://download.opensuse.org/distribution/leap/16.0/repo/oss/x86_64/shim-16.1-160000.3.1.x86_64.rpm`

- **SUSE Linux Enterprise 15 shim as redistributed in openSUSE Leap 15.6 (download.opensuse.org): shim 0:15.8-150300.4.20.2 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from openSUSE Project Signing Key <opensuse@opensuse.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 85a0c23aa8660b528eaf19ea5144d37f02f74c121f65c041f3b33a8d858371a4, 501580 bytes); RPM header OpenPGP signature OK with key fingerprint feab502539d846db2c0961ca70af9e8139db7c82 (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-15.8-150300.4.20.2.x86_64 buildtime=Thu 18 Apr 2024 07:11:39 AM CDT vendor=SUSE LLC <https://www.suse.com/> packager=https://www.suse.com/ sourcerpm=shim-15.8-150300.4.20.2.src.rpm. 1 distinct shim binary, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011; SBAT shim.sle,1,SUSE Linux Enterprise,shim,15.8,mail:security@suse.de. Logs: evidence/keys/logs/opensuse-leap-15.6-shim.log, evidence/keys/logs/opensuse-leap-15.6-shim-inspect.log.
  - `https://download.opensuse.org/distribution/leap/15.6/repo/oss/x86_64/shim-15.8-150300.4.20.2.x86_64.rpm`

Notes:
- Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel (observed: evidence/E-005, DEVELOPMENT.md E-007).
- SUSE's public SLE-BCI repositories (updates.suse.com, 15-SP7 and 16.0) do not carry shim, and the full SLE repositories need a subscription; the SUSE-built, SUSE-signed binary RPMs that openSUSE Leap redistributes were used instead (vendor 'SUSE LLC').
- One CA generation since 2013 (valid to 2035-03-14); the SLE 16 shim's vendor_dbx revokes older 'SUSE Linux Enterprise Secure Boot Signkey' leaves.
- The SLE 15 shim (15.8) is signed by Microsoft UEFI CA 2011 only; the SLE 16 shim (16.1) by both 2011 and 2023.

### Rocky Linux Secure Boot Root CA (`rocky-secure-boot-root-ca`)

| Field | Value |
|---|---|
| Epic owner | Rocky Linux Secure Boot Root CA |
| Vendor | Rocky Enterprise Software Foundation (Rocky Linux 8/9/10) |
| Subject | `1.2.840.113549.1.9.1=security@rockylinux.org,CN=Rocky Linux Secure Boot Root CA,OU=Release engineering team,O=Rocky Enterprise Software Foundation,L=Dover,ST=Delaware,C=US` |
| Issuer | `1.2.840.113549.1.9.1=security@rockylinux.org,CN=Rocky Linux Secure Boot Root CA,OU=Release engineering team,O=Rocky Enterprise Software Foundation,L=Dover,ST=Delaware,C=US` |
| Serial | `106c571ceeaf2924c0aa85e5aab485429ab1d886` |
| Validity (UTC) | 2021-06-20 .. 2031-06-18 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `e82cbfa3e0c9174e2dcc5c12ad82b85ff60d6a1693c61cbe17f7b6fc4ad2a421` |
| Certificate SHA-256 | `bbeba8b37ab5d2289ff1e820527c852c5e9ee713ab8d14fc899ee60dd7464227` |
| Roles | shim-vendor |
| Primary source | Vendor certificate embedded in Rocky Linux's Microsoft-signed shim-x64 (16.1-2.el10; identical in 16.1-2.el9 and 16.1-3.el8). |
| Second source | Rocky Linux shim-review repository (rocky-linux/shim-review, NX submission): github.com/rocky-linux/shim-review @ rockylinux-10-shim-16.1-x86_64-aarch64-NX-20260529 (commit 042eb38d860e, 2026-05-29T16:03:00Z) rocky-root-ca.der (git blob 9d3a8079a91f3b1cd33d3fab888088905ba2f812) -- byte-identical. Log: evidence/keys/logs/second-rocky-shim-review.log |
| Retrieved | 2026-12-02 |

- **Rocky Linux 10 BaseOS (dl.rockylinux.org): shim-x64 0:16.1-2.el10 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from Release Engineering (Rocky Linux 10) <releng@rockylinux.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 a3f186817aa5cc3687b1a35d2a27232bbf7f1d538db464a13d6ca62f8afec5e2, 561633 bytes); RPM header OpenPGP signature OK with key fingerprint fc226859c0860bf0ddb95b085b106c736fedfc85 (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-x64-16.1-2.el10.x86_64 buildtime=Sun 24 May 2026 05:19:38 AM CDT vendor=Rocky Enterprise Software Foundation packager=Release Engineering <releng@rockylinux.org> sourcerpm=shim-16.1-2.el10.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.rocky,3,Rocky Linux,shim,16.1,security@rockylinux.org. Logs: evidence/keys/logs/rocky-10-shim-x64.log, evidence/keys/logs/rocky-10-shim-x64-inspect.log.
  - `https://dl.rockylinux.org/pub/rocky/10/BaseOS/x86_64/os/Packages/s/shim-x64-16.1-2.el10.x86_64.rpm`

- **Rocky Linux 9 BaseOS: shim-x64 0:16.1-2.el9 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from Rocky Enterprise Software Foundation - Release key 2022 <releng@rockylinux.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 9c30b368dbfb8c73c4c38b61e6a9e11e51eb74094c9953d4dfecf8133e562b2b, 506254 bytes); RPM header OpenPGP signature OK with key fingerprint 21cb256ae16fc54c6e652949702d426d350d275d (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-x64-16.1-2.el9.x86_64 buildtime=Sun 24 May 2026 05:17:14 AM CDT vendor=Rocky Enterprise Software Foundation packager=Release Engineering <releng@rockylinux.org> sourcerpm=shim-16.1-2.el9.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.rocky,3,Rocky Linux,shim,16.1,security@rockylinux.org. Logs: evidence/keys/logs/rocky-9-shim-x64.log, evidence/keys/logs/rocky-9-shim-x64-inspect.log.
  - `https://dl.rockylinux.org/pub/rocky/9/BaseOS/x86_64/os/Packages/s/shim-x64-16.1-2.el9.x86_64.rpm`

- **Rocky Linux 8 BaseOS: shim-x64 0:16.1-3.el8 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from Release Engineering <infrastructure@rockylinux.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 65032a87f11a44b62af5bbc595fb15271c61b4e910c30b73869011e8ce27c77f, 697772 bytes); RPM header OpenPGP signature OK with key fingerprint 7051c470a929f454cebe37b715af5dac6d745a60 (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-x64-16.1-3.el8.x86_64 buildtime=Fri 05 Jun 2026 02:20:09 PM CDT vendor=Rocky Enterprise Software Foundation packager=Release Engineering <releng@rockylinux.org> sourcerpm=shim-16.1-3.el8.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_cert); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.rocky,3,Rocky Linux,shim,16.1,mailto:security@rockylinux.org. Logs: evidence/keys/logs/rocky-8-shim-x64.log, evidence/keys/logs/rocky-8-shim-x64-inspect.log.
  - `https://dl.rockylinux.org/pub/rocky/8/BaseOS/x86_64/os/Packages/s/shim-x64-16.1-3.el8.x86_64.rpm`

Notes:
- Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel (observed: evidence/E-005, DEVELOPMENT.md E-007).
- The packages also contain shimx64-rocky.efi, a copy signed by Rocky's own 'Rocky Linux Shim Signing Cert 101' instead of Microsoft (same embedded vendor certificate); it only boots on machines that trust Rocky's CA in db.
- Valid until 2031-06-18.

### Microsoft Corporation UEFI CA 2011 (`microsoft-uefi-ca-2011`)

| Field | Value |
|---|---|
| Epic owner | Microsoft UEFI CA |
| Vendor | Microsoft Corporation (third-party UEFI CA) |
| Subject | `CN=Microsoft Corporation UEFI CA 2011,O=Microsoft Corporation,L=Redmond,ST=Washington,C=US` |
| Issuer | `CN=Microsoft Corporation Third Party Marketplace Root,O=Microsoft Corporation,L=Redmond,ST=Washington,C=US` |
| Serial | `6108d3c4000000000004` |
| Validity (UTC) | 2011-06-27 .. 2026-06-27 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `2c627ccbb690409550ad6e2d46a03eb10aa6d62d272a5dc3c86a8863ae19b2bb` |
| Certificate SHA-256 | `48e99b991f57fc52f76149599bff0a58c47154229b9f8d603ac40d3500248507` |
| Roles | db |
| Primary source | Microsoft PKI repository https://www.microsoft.com/pkiops/certs/MicCorUEFCA2011_2011-06-27.crt (fwlink 321194). |
| Second source | microsoft/secureboot_objects @ commit 81b51ff1a4bc (2026-12-01T16:19:24Z): https://raw.githubusercontent.com/microsoft/secureboot_objects/81b51ff1a4bcbba9f61464df6c2d9413b86f687d/PreSignedObjects/DB/Certificates/MicCorUEFCA2011_2011-06-27.der -- byte-identical. Log: evidence/keys/logs/second-microsoft-secureboot_objects.log<br>Measured: entry of the OVMF (edk2-ovmf-20261117) db and the PCR 7 'db' authority that verified shim in tests/vectors/fc45-generic/eventlog.bin (VIRTUAL platform). Log: evidence/keys/logs/fc45-eventlog-pcr7-certs.log<br>Every distribution shim inspected here that carries a Microsoft signature (except Ubuntu's unsigned builds) verifies under it (sbverify). |
| Retrieved | 2026-12-02 |

- **Microsoft PKI repository (target of the go.microsoft.com fwlink Microsoft documents for this CA)**: https://www.microsoft.com/pkiops/certs/MicCorUEFCA2011_2011-06-27.crt (sha256 48e99b991f57fc52f76149599bff0a58c47154229b9f8d603ac40d3500248507, 1556 bytes). Log: evidence/keys/logs/microsoft-pkiops.log
  - `https://www.microsoft.com/pkiops/certs/MicCorUEFCA2011_2011-06-27.crt`

Notes:
- Issued by 'Microsoft Corporation Third Party Marketplace Root'. Its signing validity ended 2026-06-27 (Microsoft KB 'Windows Secure Boot certificate expiration and CA updates'); UEFI image verification does not check expiry, so binaries signed under it keep booting and it keeps appearing as the PCR 7 'db' authority.

### Microsoft UEFI CA 2023 (`microsoft-uefi-ca-2023`)

| Field | Value |
|---|---|
| Epic owner | Microsoft UEFI CA -- **counted, but inclusion pending Epic confirmation** |
| Vendor | Microsoft Corporation (third-party UEFI CA, successor of the 2011 CA) |
| Subject | `CN=Microsoft UEFI CA 2023,O=Microsoft Corporation,C=US` |
| Issuer | `CN=Microsoft RSA Devices Root CA 2021,O=Microsoft Corporation,C=US` |
| Serial | `330000001636bf36899f1575cc000000000016` |
| Validity (UTC) | 2023-06-13 .. 2038-06-13 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `f0f6d23f74457473749a72d5aa55b9efe491dd0bc3068905b019940abe8b5cc3` |
| Certificate SHA-256 | `f6124e34125bee3fe6d79a574eaa7b91c0e7bd9d929c1a321178efd611dad901` |
| Roles | db |
| Primary source | Microsoft PKI repository https://www.microsoft.com/pkiops/certs/microsoft%20uefi%20ca%202023.crt (fwlink 2239872). |
| Second source | microsoft/secureboot_objects @ commit 81b51ff1a4bc (2026-12-01T16:19:24Z): https://raw.githubusercontent.com/microsoft/secureboot_objects/81b51ff1a4bcbba9f61464df6c2d9413b86f687d/PreSignedObjects/DB/Certificates/microsoft%20uefi%20ca%202023.der -- byte-identical. Log: evidence/keys/logs/second-microsoft-secureboot_objects.log<br>Measured: entry of the OVMF (edk2-ovmf-20261117) db in tests/vectors/fc45-generic/eventlog.bin (VIRTUAL platform). Log: evidence/keys/logs/fc45-eventlog-pcr7-certs.log<br>Second Authenticode signature of the current Fedora, Debian, openSUSE, SLE 16, Rocky and AlmaLinux shims verifies under it (sbverify). |
| Retrieved | 2026-12-02 |

- **Microsoft PKI repository (target of the go.microsoft.com fwlink Microsoft documents for this CA)**: https://www.microsoft.com/pkiops/certs/microsoft%20uefi%20ca%202023.crt (sha256 f6124e34125bee3fe6d79a574eaa7b91c0e7bd9d929c1a321178efd611dad901, 1448 bytes). Log: evidence/keys/logs/microsoft-pkiops.log
  - `https://www.microsoft.com/pkiops/certs/microsoft%20uefi%20ca%202023.crt`

Notes:
- Epic's list says only 'Microsoft UEFI CA'. TGOS counts the 2023 successor as well-known because shims signed after the 2011 CA expired chain only to it, but Epic has NOT confirmed this; keep pending_epic_confirmation until it does (research/R1, open question 8).
- Issued by 'Microsoft RSA Devices Root CA 2021'.

### Microsoft Option ROM UEFI CA 2023 (`microsoft-option-rom-uefi-ca-2023`)

| Field | Value |
|---|---|
| Epic owner | -- (not on Epic's list; recognized in reports, NOT counted as well-known) |
| Vendor | Microsoft Corporation (option ROM signing CA) |
| Subject | `CN=Microsoft Option ROM UEFI CA 2023,O=Microsoft Corporation,C=US` |
| Issuer | `CN=Microsoft RSA Devices Root CA 2021,O=Microsoft Corporation,C=US` |
| Serial | `3300000017b3ec4d8f01e27005000000000017` |
| Validity (UTC) | 2023-10-26 .. 2038-10-26 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `70b05022adf8de3061983894f3be9140205f84aaa49a860734337a45d9d93d4a` |
| Certificate SHA-256 | `e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f1` |
| Roles | db, option-rom |
| Primary source | Microsoft PKI repository https://www.microsoft.com/pkiops/certs/microsoft%20option%20rom%20uefi%20ca%202023.crt (fwlink 2284009). |
| Second source | microsoft/secureboot_objects @ commit 81b51ff1a4bc (2026-12-01T16:19:24Z): https://raw.githubusercontent.com/microsoft/secureboot_objects/81b51ff1a4bcbba9f61464df6c2d9413b86f687d/PreSignedObjects/DB/Certificates/microsoft%20option%20rom%20uefi%20ca%202023.der -- byte-identical. Log: evidence/keys/logs/second-microsoft-secureboot_objects.log<br>Measured: entry of the OVMF (edk2-ovmf-20261117) db in tests/vectors/fc45-generic/eventlog.bin (VIRTUAL platform). |
| Retrieved | 2026-12-02 |

- **Microsoft PKI repository (target of the go.microsoft.com fwlink Microsoft documents for this CA)**: https://www.microsoft.com/pkiops/certs/microsoft%20option%20rom%20uefi%20ca%202023.crt (sha256 e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f1, 1459 bytes). Log: evidence/keys/logs/microsoft-pkiops.log
  - `https://www.microsoft.com/pkiops/certs/microsoft%20option%20rom%20uefi%20ca%202023.crt`

Notes:
- NOT on Epic's list: recognized so reports can name it, but NOT counted as well-known. It appears in PCR 7 only when firmware verifies an option ROM (e.g. a GPU GOP driver) signed under it; whether Epic accepts that is open (research/R1, open question 8).

### AlmaLinux Secure Boot CA (`almalinux-secure-boot-ca`)

| Field | Value |
|---|---|
| Epic owner | AlmaLinux Secure Boot CA |
| Vendor | AlmaLinux OS Foundation (AlmaLinux 8/9/10) |
| Subject | `CN=AlmaLinux Secure Boot CA,O=AlmaLinux OS Foundation,1.2.840.113549.1.9.1=security@almalinux.org` |
| Issuer | `CN=AlmaLinux Secure Boot CA,O=AlmaLinux OS Foundation,1.2.840.113549.1.9.1=security@almalinux.org` |
| Serial | `c38b4354da0e409487230de764256adb` |
| Validity (UTC) | 2024-03-14 .. 2034-03-14 |
| Key / CA flag | RSA-2048 / CA=True |
| SPKI SHA-256 (pin) | `2063cf7f237f20693651ff2e4f7670f6a124d49f0f7874444b33f235b1494546` |
| Certificate SHA-256 | `3d5c198dc5849ce40d55d6a88fcac398327d84d6aa25e0b91e89757b727e6dea` |
| Roles | shim-vendor |
| Primary source | Third entry of the vendor_db embedded in AlmaLinux's Microsoft-signed shim-x64 (16.1-4.el10.alma.1; identical in 16.1-7.el9.alma.1 and 16.1-2.el8.alma.1). |
| Second source | AlmaLinux shim-review submission (rhboot/shim-review#560): github.com/AlmaLinux/shim-review @ almalinux-9-shim-x86_64-aarch64-20260531 (commit 0af0b0c8263a, 2026-05-31T16:49:18Z) almalinux-sb-cert-3.der (git blob d086cd53c500ca15c889ff2b32c5b6167e162cb5) -- byte-identical. Log: evidence/keys/logs/second-almalinux-shim-review.log<br>Current boot loaders chain to it: AlmaLinux 10 grub2-efi-x64 1:2.12-56.el10.alma.1: grubx64.efi verifies against this CA=True, against the EV certificates=False; AlmaLinux 9 grub2-efi-x64 1:2.06-134.el9.alma.1: grubx64.efi verifies against this CA=True, against the EV certificates=False; AlmaLinux 8 grub2-efi-x64 1:2.02-170.el8_10.3.alma.1: grubx64.efi verifies against this CA=True, against the EV certificates=False. Logs: evidence/keys/logs/almalinux-{10,9,8}-grub2-efi-x64.log |
| Retrieved | 2026-12-02 |

- **AlmaLinux 10 BaseOS (repo.almalinux.org): shim-x64 0:16.1-4.el10.alma.1 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from AlmaLinux OS 10 <packager@almalinux.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 01d90ad9c1773adc19b647a29b955185bf897ff48787ab972f1df1216cba8ff2, 506679 bytes); RPM header OpenPGP signature OK with key fingerprint ee6db7b98f5bf5edd9da0de5dee5c11cc2a1e572 (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-x64-16.1-4.el10.alma.1.x86_64 buildtime=Thu 16 Apr 2026 10:06:04 AM CDT vendor=AlmaLinux packager=AlmaLinux Packaging Team <packager@almalinux.org> sourcerpm=shim-16.1-4.el10.alma.1.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_db); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.almalinux,3,AlmaLinux,shim,16.1,security@almalinux.org. Logs: evidence/keys/logs/almalinux-10-shim-x64.log, evidence/keys/logs/almalinux-10-shim-x64-inspect.log.
  - `https://repo.almalinux.org/almalinux/10/BaseOS/x86_64/os/Packages/shim-x64-16.1-4.el10.alma.1.x86_64.rpm`

- **AlmaLinux 9 BaseOS: shim-x64 0:16.1-7.el9.alma.1 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from AlmaLinux OS 9 <packager@almalinux.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 12ab85049f84aef619676c3e6f968d4b66ff36b5574aa80db93e35c2a55271c1, 506392 bytes); RPM header OpenPGP signature OK with key fingerprint bf18ac2876178908d6e71267d36cb86cb86b3716 (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-x64-16.1-7.el9.alma.1.x86_64 buildtime=Fri 17 Apr 2026 02:10:58 AM CDT vendor=AlmaLinux packager=AlmaLinux Packaging Team <packager@almalinux.org> sourcerpm=shim-16.1-7.el9.alma.1.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_db); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.almalinux,3,AlmaLinux,shim,16.1,security@almalinux.org. Logs: evidence/keys/logs/almalinux-9-shim-x64.log, evidence/keys/logs/almalinux-9-shim-x64-inspect.log.
  - `https://repo.almalinux.org/almalinux/9/BaseOS/x86_64/os/Packages/shim-x64-16.1-7.el9.alma.1.x86_64.rpm`

- **AlmaLinux 8 BaseOS: shim-x64 0:16.1-2.el8.alma.1 (x86_64)**: repomd.xml OpenPGP-verified (Good signature from AlmaLinux OS 8 <packager@almalinux.org>); primary.xml digest OK; package digest from primary.xml OK (sha256 803e29ac821121a09a64b6e2624895f29d7b785ef94f92612e919a006eaf793c, 595792 bytes); RPM header OpenPGP signature OK with key fingerprint bc5eddcadf502c077f1582882ae81e8aced7258b (cross-checked against the distribution's website: evidence/keys/logs/signing-keys-crosscheck.log). shim-x64-16.1-2.el8.alma.1.x86_64 buildtime=Thu 11 Jun 2026 06:56:04 AM CDT vendor=AlmaLinux packager=AlmaLinux Packaging Team <packager@almalinux.org> sourcerpm=shim-16.1-2.el8.alma.1.src.rpm. 2 distinct shim binaries, every one embeds this certificate (vendor_db); Microsoft-signed ones verify with sbverify under Microsoft UEFI CA 2011 and Microsoft UEFI CA 2023; SBAT shim.almalinux,3,AlmaLinux,shim,16.1,security@almalinux.org. Logs: evidence/keys/logs/almalinux-8-shim-x64.log, evidence/keys/logs/almalinux-8-shim-x64-inspect.log.
  - `https://repo.almalinux.org/almalinux/8/BaseOS/x86_64/os/Packages/shim-x64-16.1-2.el8.alma.1.x86_64.rpm`

Notes:
- Leaf signing certificates under this CA are deliberately not listed: shim measures the vendor CA it matched (as a MokListRT/vendor_db/Shim authority) into PCR 7, not the leaf that signed GRUB or the kernel (observed: evidence/E-005, DEVELOPMENT.md E-007).
- AlmaLinux uses a vendor_db (EFI_SIGNATURE_LIST) instead of a single vendor_cert; this entry's owner GUID there is 50413300-1ac7-49da-b755-bb0d93e634b6. The two other vendor_db entries are expired EV code-signing leaves (see 'excluded').
- Valid until 2034-03-14.

### Certificates deliberately NOT in the index

| Subject | SPKI SHA-256 | Certificate SHA-256 | Why excluded |
|---|---|---|---|
| `CN=Fedora Secure Boot CA` | `b64c6b5505be86fe76ac5fc8d61b14950f8baf96a2ca667bd08caec8c6440cb3` | `147dd2dcd70f9b12d721404b53d8b07a511d59bcde747d38a4c33eb279c302db` | Fedora's pre-2020 shim vendor certificate (no CA flag, expired 2022-12-05). Not embedded in any current Fedora shim (Fedora 45 shim-x64-16.1-7 embeds only fedoraca 20200709) and shims that embedded it are revoked by SBAT, so it cannot be a PCR 7 authority of a current boot. |
| `CN=ublue akmods\ ,C=XX,ST=None,L=None,1.2.840.113549.1.9.1=jorge.castro@gmail.com,OU=akmods,O=Universal Blue` | `f661b5ac6f3c759633d8f098a50663ea0bc0431cdeaca03bf5fd5dafa44a30db` | `c01ef5e7fb9f6108fc58735f7eeb4dec084764a8aac404831e0ce3f9da63757d` | Universal Blue's 2023 'ublue akmods' self-signed signing certificate, replaced by KSIGN_20240711 on 2024-07-19. Neither the kernel nor any of the modules in the pinned Bazzite image is signed with it and the image does not ship it, so it is not a PCR 7 authority today (leaf certificates are only listed when they are). A system that still has it enrolled as a MOK fails SB-3 (remove it with mokutil --delete). Epic has not said which Universal Blue certificates it accepted. |
| `CN=fedora-2655173583,C=US,ST=None,L=None,1.2.840.113549.1.9.1=akmods@fedora,OU=fedora,O=fedora` | `782c50bf4089203b6e02dbfc9c23308f4f07ecde5e58d72eed0ffde386e73b10` | `c548059f430ab50512967a7349543cf9ed77be520a4ecc7434e10d4ba22a6419` | Universal Blue's first akmods certificate (an akmods auto-generated 'CN=fedora-...' self-signed key), published 2023-03-23 and replaced 2023-05-28. Not shipped or used by current images; same treatment as the 2023 key. |
| `1.3.6.1.4.1.311.60.2.1.3=US,1.3.6.1.4.1.311.60.2.1.2=Delaware,2.5.4.15=Private Organization,CN=AlmaLinux OS Foundation,2.5.4.5=5561017,O=AlmaLinux OS Foundation,L=Fort Myers,ST=Florida,C=US` | `2b849573620f9204dee0c0c5b1342828f7ce9ac393f9941f9b08c5b86273128b` | `819ec84d74b8a0814ec5fdf20eabf5db484e6180b229418299e21504acb003d9` | Expired EV code-signing leaf (issued by a public code-signing CA) kept in AlmaLinux's shim vendor_db for binaries signed 2022-2024. The current grubx64.efi of AlmaLinux 8, 9 and 10 verifies only against 'AlmaLinux Secure Boot CA', so it is not a PCR 7 authority for current packages; Epic names only the CA. |
| `CN=AlmaLinux OS Foundation,O=AlmaLinux OS Foundation,ST=Florida,C=US,2.5.4.15=Private Organization,1.3.6.1.4.1.311.60.2.1.2=Delaware,1.3.6.1.4.1.311.60.2.1.3=US,2.5.4.5=5561017` | `0415f734007f78aa32ffda0676a264c9dfe1e7029ec770921dc1411e27d64f3f` | `ce56973eebadbc4cee8313064d471026c636b66ea7995f26eb5b47eda8780f38` | Expired EV code-signing leaf (issued by a public code-signing CA) kept in AlmaLinux's shim vendor_db for binaries signed 2022-2024. The current grubx64.efi of AlmaLinux 8, 9 and 10 verifies only against 'AlmaLinux Secure Boot CA', so it is not a PCR 7 authority for current packages; Epic names only the CA. |
| `Distribution signing leaves under the listed CAs (Canonical 'Secure Boot Signing (20xx)', Debian 'Secure Boot Signer', Fedora 'Secure Boot Signer', openSUSE/SUSE 'Secure Boot Signkey', Rocky 'Shim Signing Cert 101', AlmaLinux 'Secure Boot Signing')` | `-` | `-` | They chain to a listed vendor CA; shim measures the CA, not the leaf, as the PCR 7 authority. Several are revoked in the shims' vendor_dbx. |
| `Microsoft Windows Production PCA 2011; Windows UEFI CA 2023` | `-` | `-` | In db, but they sign Windows boot components only; not named by Epic. They appear in PCR 7 only when Windows Boot Manager is loaded. |
| `Red Hat Enterprise Linux / CentOS Secure Boot CAs; CachyOS EAC CA; other distributions` | `-` | `-` | Not on Epic's published list (research/R1-eac-linux-v2.md section 4.8); not collected. |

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
| Python rewrite of two helper scripts on Windows | bash failed on `$'\r'` | Windows text mode wrote CRLF; normalized to LF. |
| Background `find /` inside the Bazzite container | too slow on the overlay | replaced by `podman image mount` + targeted paths. |
