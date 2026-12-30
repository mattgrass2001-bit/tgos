# Boot-path reference values

`shim-allowlist.json` lists the **Authenticode SHA-256** of every Microsoft-signed x86-64 shim build shipped by the
distributions whose Secure Boot CAs are on Epic's list (Fedora / Universal Blue, Ubuntu, Debian, openSUSE, SUSE, Rocky
Linux, AlmaLinux). Built 2026-12-02 with `tools/refvalues.py`.

## How the verifier uses it (K-1, review policy-5)

Firmware that reports `SecureBoot=1` without enforcing image verification (e.g. MSI "Always Execute") logs no `db`
authority, and an unverified pre-loader can then chain the genuine shim. Device paths and event types in the TCG log are
not covered by the digests, so the pre-loader can also call itself `\EFI\fedora\shimx64.efi` or hide behind another event
type. K-1 therefore requires:

1. the **first PCR 4 boot application** - the first PCR 4 extension whose digest is not one of the fixed firmware action
   or separator digests, in TPM-bound order, whatever its logged type - has an Authenticode digest from this file.
   Nothing may precede it: a firmware application (boot menu, setup UI), a failed boot option or a pre-loader measured
   before shim makes K-1 fail with "unknown first-stage boot application" (round 4, FF3-6: MB-2 and the boot path then
   name them "firmware applications or boot attempts before shim", not post-boot tampering). The fixed digests are those
   of the TCG PFP 1.06 r52 boot-manager strings: "Calling/Returning EFI Application from Boot Option", "Booting to
   <Boot####> Option", "Calling/Returned Ready to Boot", the legacy INT 19h/18h strings, and EV_OMIT_BOOT_DEVICE_EVENTS
   "BOOT ATTEMPTS OMITTED" (firmware that does not record boot attempts still measures every application);
2. a well-known boot CA (Microsoft UEFI CA 2011 / 2023, role `db` in `data/wellknown-keys`) is logged as a firmware
   `db` authority somewhere in PCR 7 (firmware logs each authority once, so an option ROM verified first by the same CA
   satisfies it).

The file is loaded by `tgos.policy.wellknown.ShimAllowlist` (attached to `WellKnownKeys.load()` as `.shims`). A missing
file allowlists nothing (every boot then fails K-1: fail closed); a malformed file raises.

## Why the Authenticode digest, and how it was proven

UEFI firmware extends a boot application's PE/COFF Authenticode hash into PCR 4 (EDK2 `Tcg2MeasurePeImage`), not the
file's SHA-256. `tools/refvalues.py` implements EDK2's `HashPeImage` rules: headers up to `SizeOfHeaders` without
`CheckSum` and the Certificate Table directory entry; sections with raw data in `PointerToRawData` order; then the
trailing data minus the attribute certificate table. Proof:

- **Genuine vector**: the first PCR 4 `EV_EFI_BOOT_SERVICES_APPLICATION` in `tests/vectors/fc45-generic` and
  `tests/vectors/fc45-uki` is `9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f`, which is
  `refvalues.py authenticode` of the Fedora 45 `shimx64.efi` (file SHA-256 `351e131d...1ad3`) those VMs booted. The same
  file was read from the pinned Bazzite image
  (`podman run --rm --network=none --entrypoint cat ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d /usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi`;
  that image has no `/usr/lib/bootupd/updates/EFI`) and is byte-identical to the Fedora 45 `shim-x64-16.1-7` package
  file. A compressed copy is the test fixture `tests/fixtures/shim/fedora-45-shim-x64-16.1-7.shimx64.efi.gz`. The base of
  0.1.8, Bazzite 45.20261207, has the same shim, MokManager, fallback and GRUB (`evidence/M4/0.1.8/base/README.md`, E-060),
  so the values here hold for it unchanged; the rows below still name 45.20261125 as their source.
- **Microsoft's signatures**: for every listed build, `refvalues.py` parses each embedded Authenticode signature
  (including nested ones), checks that the digest Microsoft signed (`SpcIndirectDataContent`) equals the computed
  Authenticode digest, verifies the PKCS#7 signature over the signed attributes, and verifies that the signer certificate
  is directly issued by `microsoft-uefi-ca-2011` or `microsoft-uefi-ca-2023` from `data/wellknown-keys`. Only builds with
  at least one such signature are listed (`microsoft_signed_under`).
- **Independent implementation**: `osslsigncode verify` reports the same "Calculated message digest" for the Fedora,
  Ubuntu (`shimx64.efi.signed.latest`), openSUSE (`shim-opensuse.efi`), SUSE (`shim-sles.efi`) and Rocky
  (`shimx64-rocky.efi`) binaries.

`tests/test_boot_path.py` re-checks the vector proof, the signatures and the allowlist on every run.

## Provenance

Every package was fetched and verified by `evidence/keys/scripts` (OpenPGP-verified repository metadata or `InRelease`,
package digest from the signed index, RPM header signature where the distribution signs RPMs) into the lab directory
`/srv/tgos-lab/keys-src/<distro>/...`; the fetch and inspection logs named in each entry's `logs` field are under
`evidence/keys/logs/`. Entries record the package URL and SHA-256, every file of the package with that Authenticode
digest (path, SHA-256, size, the Microsoft CAs its own signatures chain to), the shim's SBAT section and its built-in
vendor certificates (owner GUID, SHA-256, `data/wellknown-keys` id).

| Distribution | Release | Package | Version | Authenticode SHA-256 (PCR 4) | Files (file SHA-256) | Microsoft UEFI CA | Package SHA-256 |
|---|---|---|---|---|---|---|---|
| AlmaLinux | 10 | shim-x64 | 16.1-4.el10.alma.1 | `c84e8605b1b2f69d7f09dbc09aebffba0fa4beb1a50f87f60b08876be05cd884` | `/boot/efi/EFI/BOOT/BOOTX64.EFI` (ce4d765fc7d7...)<br>`/boot/efi/EFI/almalinux/shim.efi` (ce4d765fc7d7...)<br>`/boot/efi/EFI/almalinux/shimx64-almalinux.efi` (dfc72e628697...)<br>`/boot/efi/EFI/almalinux/shimx64.efi` (ce4d765fc7d7...) | 2011, 2023 | `01d90ad9c1773adc...` |
| AlmaLinux | 8 | shim-x64 | 16.1-2.el8.alma.1 | `c84e8605b1b2f69d7f09dbc09aebffba0fa4beb1a50f87f60b08876be05cd884` | `/boot/efi/EFI/BOOT/BOOTX64.EFI` (ce4d765fc7d7...)<br>`/boot/efi/EFI/almalinux/shimx64-almalinux.efi` (223fd06a42a2...)<br>`/boot/efi/EFI/almalinux/shimx64.efi` (ce4d765fc7d7...) | 2011, 2023 | `803e29ac821121a0...` |
| AlmaLinux | 9 | shim-x64 | 16.1-7.el9.alma.1 | `c84e8605b1b2f69d7f09dbc09aebffba0fa4beb1a50f87f60b08876be05cd884` | `/boot/efi/EFI/BOOT/BOOTX64.EFI` (ce4d765fc7d7...)<br>`/boot/efi/EFI/almalinux/shim.efi` (ce4d765fc7d7...)<br>`/boot/efi/EFI/almalinux/shimx64-almalinux.efi` (dd3a82bef326...)<br>`/boot/efi/EFI/almalinux/shimx64.efi` (ce4d765fc7d7...) | 2011, 2023 | `12ab85049f84aef6...` |
| Debian | 12 bookworm | shim-signed | 1.51~1+deb12u1+16.1-2~deb12u1 | `80a66d53a945d2286fcadd780fae1c225aa732079cd67b5225dc78aaab4e2ff8` | `/usr/lib/shim/shimx64.efi.signed` (0fc347af103e...) | 2011, 2023 | `c2acf5e559664bba...` |
| Debian | 13 trixie | shim-signed | 1.51~1+deb13u1+16.1-2~deb13u1 | `f4166948f7adafa71e45c7ca5d30d97f78f382ecf1e3c8e4767b1ec1770cd52f` | `/usr/lib/shim/shimx64.efi.signed` (e103c5d02657...) | 2011, 2023 | `3c802fa303c0e6bf...` |
| Fedora | 45 | shim-x64 | 16.1-7 | `9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f` | `/usr/lib/efi/shim/16.1-7/EFI/BOOT/BOOTX64.EFI` (351e131d3c4a...)<br>`/usr/lib/efi/shim/16.1-7/EFI/fedora/shim.efi` (351e131d3c4a...)<br>`/usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi` (351e131d3c4a...) | 2011, 2023 | `04b7132d6316bff7...` |
| Rocky Linux | 10 | shim-x64 | 16.1-2.el10 | `017a410ceed20e8b61b3bebac8ae8e2ffb5e0821af933e54970436ac1c9a0ff3` | `/boot/efi/EFI/BOOT/BOOTX64.EFI` (8c9fcbb3f416...)<br>`/boot/efi/EFI/rocky/shim.efi` (8c9fcbb3f416...)<br>`/boot/efi/EFI/rocky/shimx64.efi` (8c9fcbb3f416...) | 2011, 2023 | `a3f186817aa5cc36...` |
| Rocky Linux | 8 | shim-x64 | 16.1-3.el8 | `147250b3fd0ef9e4079004e768a59aaa47b87bcc99e971ff4ea52acc93380417` | `/boot/efi/EFI/BOOT/BOOTX64.EFI` (ce27b6bb5300...)<br>`/boot/efi/EFI/rocky/shimx64.efi` (ce27b6bb5300...) | 2011, 2023 | `65032a87f11a44b6...` |
| Rocky Linux | 9 | shim-x64 | 16.1-2.el9 | `ac49fc8b833c3dfad02540e07fe1bb8bf0c38648883bfce0cf06b0ecff6e8dec` | `/boot/efi/EFI/BOOT/BOOTX64.EFI` (1ff3f223c2fc...)<br>`/boot/efi/EFI/rocky/shim.efi` (1ff3f223c2fc...)<br>`/boot/efi/EFI/rocky/shimx64-rocky.efi` (dc6797c41b89...)<br>`/boot/efi/EFI/rocky/shimx64.efi` (1ff3f223c2fc...) | 2011, 2023 | `9c30b368dbfb8c73...` |
| Ubuntu | 24.04 noble | shim-signed | 1.58+15.8-0ubuntu1 | `724de6844dd0fe618ba5776c7bca0728be38a6544e24e44ef259b987b7abce80` | `/usr/lib/shim/shimx64.efi.dualsigned` (3ed8aa3591f7...)<br>`/usr/lib/shim/shimx64.efi.signed.latest` (6fe6e1bcbe6c...) | 2011 | `ba9b5d80e5d886c3...` |
| Ubuntu | 24.04 noble | shim-signed | 1.58+15.8-0ubuntu1 | `dbffd70a2c43fd2c1931f18b8f8c08c5181db15f996f747dfed34def52fad036` | `/usr/lib/shim/shimx64.efi.signed.previous` (f037d2f20ce5...) | 2011 | `ba9b5d80e5d886c3...` |
| Ubuntu | 26.04 resolute / 26.10 stonking | shim-signed | 1.59+15.8-0ubuntu2 | `5fdb237be3eaad02622da4cc0945e1578eea8dfc981ac351b80bd95687649602` | `/usr/lib/shim/shimx64.nx.efi.signed.latest` (4e35f09f7ef5...) | 2011 | `f8ed71ce2d91a304...` |
| Ubuntu | 26.04 resolute / 26.10 stonking | shim-signed | 1.59+15.8-0ubuntu2 | `98a7fb4df6de7e9c57602d7599dc56d5c84685bf61862cdc4fbf8c58ae4367b5` | `/usr/lib/shim/shimx64.efi.dualsigned` (d51bd80c4d30...)<br>`/usr/lib/shim/shimx64.efi.signed.latest` (4c89145e958c...) | 2011 | `f8ed71ce2d91a304...` |
| Ubuntu | 26.04 resolute / 26.10 stonking | shim-signed | 1.59+15.8-0ubuntu2 | `dbffd70a2c43fd2c1931f18b8f8c08c5181db15f996f747dfed34def52fad036` | `/usr/lib/shim/shimx64.efi.signed.previous` (f037d2f20ce5...) | 2011 | `f8ed71ce2d91a304...` |
| Universal Blue Bazzite | 45.20261125 | shim-x64 (in image) | 16.1-7 | `9d5c8223265f3119cbc44155abbb58717e998338f41a4edeacb4b0b94357821f` | `/usr/lib/efi/shim/16.1-7/EFI/BOOT/BOOTX64.EFI` (351e131d3c4a...)<br>`/usr/lib/efi/shim/16.1-7/EFI/fedora/shim.efi` (351e131d3c4a...)<br>`/usr/lib/efi/shim/16.1-7/EFI/fedora/shimx64.efi` (351e131d3c4a...) | 2011, 2023 | `b0c3d9928a0214c6...` (image digest) |
| openSUSE | Tumbleweed | shim | 16.1-4.2 | `07797e52548d05cef15d100980e48acb4109f103375b4088ffcfe759beb107d1` | `/usr/share/efi/x86_64/shim-opensuse.nx.efi` (5b241af1bd28...) | 2011, 2023 | `3338c457679c481b...` |
| openSUSE | Tumbleweed | shim | 16.1-4.2 | `a6e3c502d07ac562042c6d4e223b5bfc26bd75bb9489691b5ab5ecb0681d9863` | `/usr/share/efi/x86_64/shim-opensuse.efi` (31456bbe38e9...) | 2011, 2023 | `3338c457679c481b...` |
| openSUSE Leap / SUSE | Leap 15.6 | shim | 15.8-150300.4.20.2 | `f327bfe0e31193974df9fa68b621a2c87d154ef2986059ce16fc6d0bd7537a96` | `/usr/share/efi/x86_64/shim-sles.efi` (a60d256c8028...) | 2011 | `85a0c23aa8660b52...` |
| openSUSE Leap / SUSE | Leap 16.0 | shim | 16.1-160000.3.1 | `761abe18b1fb57a2c6afdf6d2849eb86da4504718973cd5046a975df581a1c80` | `/usr/share/efi/x86_64/shim-sles.nx.efi` (54e877299b05...) | 2011, 2023 | `a0227de813f683ff...` |
| openSUSE Leap / SUSE | Leap 16.0 | shim | 16.1-160000.3.1 | `d42f13eb5cb2d2a6166351755f77b2d9311141d94b17f3ca9ffc51412134479c` | `/usr/share/efi/x86_64/shim-sles.efi` (60ee15d61796...) | 2011, 2023 | `a0227de813f683ff...` |

The `shim-sles*` binaries are SUSE's SLE shims (vendor certificate: SUSE Linux Enterprise Secure Boot CA); SLE BCI
repositories do not carry `shim`, so they come from the openSUSE Leap repositories that ship the SLE build.

### Not listed (and why)

- **Unsigned builds** in Ubuntu's `shim-signed` (`/usr/lib/shim/shimx64.efi`, `shimx64.nx.efi`): no Microsoft signature;
  their Authenticode digests also differ from the signed builds.
- **Vendor-only-signed builds** Rocky Linux 8 and 10 `shimx64-rocky.efi` (signed only by "Rocky Linux Shim Signing
  Cert 101"; different Authenticode digests from the Microsoft-signed `shimx64.efi`). Where a vendor-signed copy has the
  same Authenticode digest as the Microsoft-signed build (AlmaLinux `shimx64-almalinux.efi`, Rocky 9
  `shimx64-rocky.efi`) it is listed as a file of that build - firmware measures the same digest for both.
- ia32 / aarch64 shims: other PCR 4 values; not evaluated.

## Rebuilding / maintenance

```sh
# for each verified package unpacked under /srv/tgos-lab/keys-src/... (see evidence/keys/scripts):
python3 tools/refvalues.py add-package ROOT --distro D --release R --package P --version V \
    --package-url URL --package-sha256 HEX --verified "how the package was verified" --log evidence/keys/logs/...
python3 tools/refvalues.py verify [--root ROOT ...]     # structure, and re-hash files when the roots are present
python3 tools/refvalues.py match-eventlog tests/vectors/fc45-generic/eventlog.bin   # which PCR 4 apps are allowlisted
```

`add-package` scans the unpacked package for x86-64 shim binaries (a `.vendor_cert` section and a `shim,` SBAT entry),
groups them by Authenticode digest and merges every build that carries a verified Microsoft UEFI CA signature. The
2026-12-02 build ran it for the 14 packages above plus the Bazzite image; each entry records the inputs it was given
(package URL and SHA-256, how the package was verified incl. the signing-key fingerprint, and the fetch/inspect logs).

A distribution shim update that is not added here makes K-1 fail ("unknown first-stage boot application") until it is:
fail closed by design. SBAT revocation of a listed shim is SB-4's concern, not this list's. This file is TGOS's
reconstruction for a development verifier, not Epic's list.

## MokManager: the only application allowed between shim and GRUB (round 4, review FF3-4)

When a MOK request is pending (`mokutil --import`, `--delete`, `--password`, `--disable-validation`, ...), shim 16.1
starts MokManager (`\EFI\<vendor>\mmx64.efi`) from `import_mok_state()` - after it has measured its MOK state, before it
starts GRUB - through the same loader that measures GRUB (`mok.c check_mok_request` -> `shim.c start_image` ->
`pe.c handle_image`: verify, then `tpm_log_pe` into PCR 4 with the Authenticode digest). MokManager measures nothing
itself and resets the machine after any change (`MokManager.c enter_mok_menu`: `mok_changed` -> `reset_system()`), so a
boot that goes on to GRUB ran it without a change; its countdown expiring or "Continue boot" is such a boot. The request
variables are consumed, so the next boot goes straight from shim to GRUB. Sources: shim 16.1 (`rhboot/shim` tag 16.1),
fetched with provenance in `evidence/fixes/round4/bootpath/r4b/fetch_sources.log`.

An entry may therefore list `mokmanager`: the Authenticode digests of the MokManager image(s) of the **same package**,
each proven by `tools/refvalues.py add-mokmanager`: the image is recognized by content (x86-64 PE, shim's SBAT component,
no `.vendor_cert` section, the UTF-16 menu title "Perform MOK management"), and an embedded Authenticode signature over
exactly its digest verifies and is directly issued by a vendor CA that this shim build embeds (`vendor_certs`) - so this
shim accepts it. `measured.tgos_boot_path` accepts it only right after the shim build it is listed with, at most once, and
only if an allowlisted GRUB follows; any other image logged as MokManager fails MB-2/K-1 as "MokManager ran on this boot"
(remediation: reboot once).

| Shim build | MokManager Authenticode SHA-256 (PCR 4) | mmx64.efi SHA-256 | Signed under | Seen in |
|---|---|---|---|---|
| Fedora 45 shim-x64 16.1-7 (`9d5c8223...`) | `e451b44e33891cbefa0fc09ce602f3b9a692c42933744779f34b134a9c91846c` | `ed4442fa88cc...` | `fedora-secure-boot-ca-20200709` (signer "Fedora Secure Boot Signer") | rpm -K verified package (`04b7132d...`); both TGOS 0.1.1 images (byte-identical); the genuine boot `tests/vectors/fc45-mokmanager`, where shim measured it as PCR 4 #37 between itself (#31) and GRUB 2.12-81 (#38) |

The record is attached to the Fedora package entry; the lookup is by shim digest, so the Bazzite image entry (the same
build) gets it too. Log: `evidence/fixes/round4/bootpath/r4b/add-mokmanager.txt`; a compressed copy of the image is the
test fixture `tests/fixtures/shim/fedora-45-shim-x64-16.1-7.mmx64.efi.gz`. Other distributions' MokManagers are not
listed (their boots fail the TGOS GRUB allowlist anyway); `add-mokmanager` adds them from their verified packages.

```sh
python3 tools/refvalues.py add-mokmanager ROOT --package-url URL-of-the-shim-entry --verified "how" \
    --seen-in "where the same file was found" --log evidence/...
python3 tools/refvalues.py verify --root ROOT     # re-hashes and re-verifies shim AND MokManager files
```

## `pcr14_log`: the MOK state a shim build logs into PCR 14 (round 4b, M1)

shim logs its MOK state into PCR 14 in the order of its own table (`mok.c mok_state_variable_data[]`: flag
`MOK_VARIABLE_LOG`, `.pcr = 14`), each variable only when it has data on that boot: `MokList` and `MokListX` (always),
`MokSBState` (only when image validation is disabled), `MokListTrusted` (0x01, unless the variable exists because of
`mokutil --untrust-mok`) and, since shim 15.6, `MokPolicy` (only when that variable is set). The digest is the SHA-256 of
the variable's data; the name in the event is not hashed. Each entry's `pcr14_log` is that order, read from the
**binary** by `tools/refvalues.py`, so the verifier relies on what the build that ran does, not on a version number:

| Builds | `pcr14_log` |
|---|---|
| every listed 15.8 and 16.1 build | `MokList`, `MokListX`, `MokSBState`, `MokListTrusted`, `MokPolicy` |
| Ubuntu `shimx64.efi.signed.previous` (15.4, `dbffd70a...`) | `MokList`, `MokListX`, `MokSBState` |

`measured._pcr14_positions` accepts a `MokPolicy` measurement only directly after `MokListTrusted`, only once, only for a
first-stage shim build whose `pcr14_log` has it there, and only with the digest of 0x00 or 0x01 (`MOK_POLICY_REQUIRE_NX`,
the one bit shim 16.1 defines). The value is reported (`MeasuredBoot.mok_policy`) and never makes a check pass. Anything
else in PCR 14 stays an anomaly (MB-2 and K-1 fail), also `MokPolicy` directly after `MokListX` (shim omits
`MokListTrusted` after `mokutil --untrust-mok`). `MokSBState` is placed by its digest-bound PCR 7 measurement, because it,
`MokListTrusted` and `MokPolicy` can all log SHA-256(0x01). An entry without `pcr14_log` gets no `MokPolicy` (fail closed).

Proof: the genuine boots `tests/vectors/fc45-mokpolicy` and `tests/fixtures/eventlogs` (Fedora 45 shim-x64 16.1-7, the
variables written into a throwaway VM's own variable store: `evidence/fixes/round4b/bootpath/vm_genuine_boots.log`), and the
comparison of every entry with the source of its shim version (`pcr14_log_crosscheck.txt` there).

```sh
python3 tools/refvalues.py add-pcr14 --root ROOT [--root ROOT ...]   # record it for listed builds found under the roots
python3 tools/refvalues.py verify --root ROOT                        # re-reads the binaries' tables
```

# GRUB builds: the second PCR 4 application (round 3)

`grub-allowlist.json` (format `tgos-grub-allowlist/1`) lists the **Authenticode SHA-256** of the distribution-signed
x86-64 GRUB builds TGOS boots through. It is loaded by `tgos.policy.measured.GrubAllowlist` (next to the shim allowlist
`WellKnownKeys` was loaded with, else this copy); a missing file allowlists nothing (fail closed), a malformed one raises.

## Why (prover residual "IMA never extended PCR 10")

The IMA boot_aggregate seal only holds if the kernel's IMA extended PCR 10 at boot. Without it (kdump-mode `ima=off`,
`initcall_blacklist=`, IMA in TPM-bypass), root on a boot whose PCR 8 holds no GRUB command line - shim starting a
kernel or UKI directly from a UEFI boot entry with LoadOptions, possibly an old signed kernel whose EFI stub measures no
LoadOptions - could append a well-formed GRUB chain to PCR 8/9 and fabricate a matching IMA list. TGOS's protected policy
therefore accepts exactly one boot path, judged on TPM-bound PCR 4 order: **an allowlisted shim, then an allowlisted GRUB
build, then exactly one application - the kernel GRUB had shim verify** (`tgos_boot_path`, used by MB-2 and K-1). A kernel
or UKI that shim started directly is the second application, and appended measurements can never move into that place.

shim measures its second stage exactly like firmware measures shim (shim 16.1 `pe.c verify_image()` -> `tpm_log_pe()`,
PCR 4, Authenticode digest), and every image GRUB has it verify through `shim_lock` (`verify.c shim_verify()` measures
before verifying, with no device path - the genuine vectors' third PCR 4 event has an empty path). The genuine vectors
show the structure: `fc45-generic` and both `tgos-dev-*` vectors are `[shim, GRUB, kernel]`; `fc45-uki` is
`[shim, UKI]`.

## Entries and proof

| Build | Authenticode SHA-256 (PCR 4) | grubx64.efi SHA-256 | Package (koji, signed copy) | Seen in |
|---|---|---|---|---|
| Fedora 45 grub2-efi-x64 2.12-84.fc45 | `c04b03e2b6e7b0f5deea29b3699625668ad6fdfac3b16b73a93bb066ea1ca30e` | `723f53a32a7f...` | `d2c96cf86d39ed0c...` | Fedora 45 security update FEDORA-2026-42f7acc23b (stable 2026-12-21): `/usr/lib/efi/grub2/1:2.12-84.fc45/EFI/fedora/grubx64.efi` of the package (E-381); the same path in both TGOS images built on Bazzite 45.20261221 (E-500) |
| Fedora 45 grub2-efi-x64 2.12-83.fc45 | `f29ae65741d350a1d73be8230dbfda62c6c63bcb00992f9b36931340ab5448be` | `49ae82fcf713...` | `190badba747947a2...` | TGOS image `localhost/tgos:dev` bootupd payload `/usr/lib/efi/grub2/1:2.12-83.fc45/EFI/fedora/grubx64.efi`; PCR 4 #37 of `tests/vectors/tgos-dev-{protected,general}` |
| Fedora 45 grub2-efi-x64 2.12-81.fc45 | `a1f4e105059c2816e6f1a3a961fb66ae8ad273fe6cbbb04b37053f7b7949ff78` | `a3af8ec994af...` | `2cebd219fc6101e1...` | Fedora-Cloud-Base-Generic-45-1.4 ESP; PCR 4 #37 of `tests/vectors/fc45-generic` |

Each entry was built by `tools/refvalues.py add-grub` from the OpenPGP-verified package (`rpm -K`: Fedora 45 primary key
`4f50a6114cd5c6976a7f1179655a4b02f577861e`, payload digest OK): the tool finds the x86-64 GRUB image (a `mods` section and
a `grub,` SBAT component), computes its Authenticode digest with the same EDK2 rules as for shim, and requires an
embedded Authenticode signature over exactly that digest that verifies and chains to a shim vendor CA of
`data/wellknown-keys` (here `fedora-secure-boot-ca-20200709`, the certificate shim 16.1-7 verifies GRUB with). The
same files were found byte-identical in the TGOS image, the bootc-image-builder ESP tree and the Fedora cloud image.
Log: `evidence/fixes/round3/bootpath-anchor-grub-allowlist-build.txt`.

2.12-84 (E-381) was checked without `rpm`: `evidence/boot-loaders/e381/tools/rpm_verify_unpack.py` reads the package's header, verifies its OpenPGP header signature with `gpgv` against only the Fedora 45 primary key (the same fingerprint, from Fedora's `fedora-repos` sources, `evidence/boot-loaders/e381/key-check.txt`), checks the payload's SHA-256 and unpacks the payload's files. Log: `evidence/boot-loaders/e381/package-check.txt`, `add-grub.txt`.

### Published fixes a listed build lacks (E-381, [D-183](../../docs/decisions.md#d-183))

An entry can carry `lacks_fixes`: a list of objects, each naming an advisory (`advisory`), the `version` of the listed build of the same package that has its fixes (`fixed_in`), the day the flaws were made public (`published`, YYYY-MM-DD), their CVE ids (`cves`) and an https address that names them (`source`). K-1 still accepts the build; SB-5 shows what it lacks and is not counted. 2.12-81 and 2.12-83 lack the 16 fixes of FEDORA-2026-42f7acc23b (the CVEs of the GRUB 2.18~rc1 announcement of 2026-12-08), which 2.12-84 has. Write the field with `tools/refvalues.py grub-lacks-fixes --digest HEX ... --advisory ID --fixed-in VERSION --published DAY --source URL --cve CVE-... ...`; `verify-grub` checks its form and that `fixed_in` names another listed build of the same package that does not lack the same fixes. `add-grub` keeps the field when it adds a listed build again. When several lists name a build (local appraisal, below), the fixes it lacks are joined from all of them, and an extra list whose field cannot be read keeps its builds.

Such an entry can also carry `refusal`, with the same three fields as `report_refusal` below: from that day on K-1 fails for the build ([D-332](../../docs/decisions.md#d-332)). `tools/refvalues.py grub-refuse` writes it. No entry has it yet.

## Maintenance

bootupd updates the ESP's shim/GRUB only when `bootupctl update` runs, so an installed TGOS machine can boot an older
Fedora 45 GRUB than the image carries. Every GRUB build that can be on a TGOS ESP must be listed; one that is not makes
MB-2 and K-1 fail ("not an allowlisted GRUB build") - fail closed by design. A remote verifier must never prune a build
and must list a build before any TGOS release ships it. When the distribution publishes a GRUB security fix, list the fixed build and mark
the older ones with `grub-lacks-fixes` (above).

### Rollback: the local appraiser reads every installed deployment's list (round 4, review FF3-1)

bootupd (0.3.2) also never **downgrades** the ESP: after `bootc rollback`, choosing an older deployment in the boot menu,
or greenboot's fallback, the ESP keeps the newer GRUB, which the older deployment's own `grub-allowlist.json` may not list.
So when `tgos status` (and the dashboard helper, which runs it) appraises with the installed copy on a booted ostree/bootc
system (`/run/ostree-booted` exists), `measured.grub_allowlist_for()` adds the builds listed by

- every deployment's `/ostree/deploy/<stateroot>/deploy/<checksum>.<serial>/usr/lib/tgos/data/reference/grub-allowlist.json`
  (ostree checks every deployment out there as a hardlink tree, also with composefs; TGOS images link
  `/ostree -> sysroot/ostree`), each shipped by a TGOS release; and
- `/etc/tgos/grub-allowlist.d/*.json`: an administrator's own entries, same format as this file.

Every entry of these extra files must pass the structural checks of `refvalues.py verify-grub`: a 64-hex digest,
`signed_under` a non-empty subset of the shim vendor CAs of `data/wellknown-keys`, `package`, `version`, `package_url`,
`package_sha256`, `package_verified`, `files` and `sbat` present, a `grub,` SBAT component, and core-image objects without
`disable_shim_lock`/`disable_tpm_string_pcr`. A file with any failing entry lists no build and is named in SB-5 and in the problem
text; what it says against a build that another list names (missing fixes, a day of refusal) still counts. Builds listed this way are labeled with where they were listed. Limits: a deployment whose tgos code predates
0.1.2 does not read other deployments; a remote verifier (no `/run/ostree-booted`, or an explicit `--wellknown` data
directory) uses its own file only; `/etc` is per deployment in ostree (it merges `/etc` changes into a NEW deployment only
when that is created: ostree v2026.4 `ostree-sysroot-deploy.c merge_configuration_from`), so a drop-in written while a
newer deployment ran is not visible after rolling back to an older one. Only ever add a build that `tools/refvalues.py add-grub` verified from
the signed package (`add-grub ... --grub-allowlist /etc/tgos/grub-allowlist.d/local.json`).

```sh
python3 tools/refvalues.py add-grub ROOT --distro Fedora --release 45 --package grub2-efi-x64 --version V \
    --package-url URL --package-sha256 HEX --verified "rpm -K output" --seen-in "where the same file was found" \
    --log evidence/...
python3 tools/refvalues.py verify-grub [--root ROOT ...]
python3 tools/refvalues.py match-eventlog tests/vectors/tgos-dev-protected/eventlog.bin
```

Before listing a new GRUB build, confirm on a genuine boot that it still enters the kernel through the Linux handover
protocol: no Linux EFI-stub `EV_EVENT_TAG` (`LOADED_IMAGE::LoadOptions` 0x8F3B22ED, `Linux initrd` 0x8F3B22EC) in PCR 9
and exactly one PCR 4 measurement of the kernel. A GRUB that starts the kernel through LoadImage/StartImage would need the
LoadOptions tag BOUND to the PCR 8 command line instead (not implemented: no genuine vector shows that path).

## `boot-files.json`: the kernel and the initrd of each release (K-10, D-106)

Each entry names one image variant's kernel and initrd for the releases that boot them: `vmlinuz_authenticode_sha256`
(what shim extends into PCR 4 for the kernel, computed by `src/tgos/policy/authenticode.py`), `vmlinuz_sha256` and
`initrd[].sha256` (what GRUB extends into PCR 9 when it opens the files), `releases`, the `base` they come from, the
`published_images` they were read from, and `withdrawn` (non-empty: the kernel is refused, with the reason). Written by
`tools/bootfiles.py` from the published images and their Bazzite bases (2026-12-15: 0.1.6 to 0.1.8, both variants;
[record](../../evidence/fixes/boot-files/README.md)). The values equal the PCR 4 and PCR 9 digests of the genuine lab boots
in `tests/vectors/tgos-dev-protected` (the 0.1.7 base) and `evidence/M5/0.1.8/handoff-8c/vectors-7.3.6` (0.1.8), so GRUB
measures the raw file (VIRTUAL). `tgos.policy.bootfiles.BootFilesList` loads it; a missing or unreadable file lists
nothing and K-10 fails (fail closed); a bad entry is skipped and named, and if it was there to withdraw a kernel, it refuses that kernel, or the
whole list where no kernel can be told ([D-466](../../docs/decisions.md#d-466)). A verifier with a `boot-files.json` next to its
shim allowlist reads only that copy. The image build checks its own files against the installed copy
(`image/build/build.sh`, section 8b); a base change names a kernel that is new in `base-kernels.json` first, see below ([build-and-test.md](../../docs/build-and-test.md#changing-the-base)).

Since 0.1.9 TGOS builds its own initramfs ([D-115](../../docs/decisions.md#d-115)), which the repository's list cannot hold
before the build. So the image build first adds it to the image's own copy of the list, only for a kernel that the list
holds or that `base-kernels.json` names for the edition (D-572), with `image build VERSION` as its only release name, which is no version number. A remote verifier gets the
release's entry at release step 4 ([build-and-test.md](../../docs/build-and-test.md#publishing-a-version)). The image
build and `tools/bootfiles.py` (`read` and `add`, from `--root` or `--registry`) also refuse a kernel whose Kconfig file
breaks what [D-125](../../docs/decisions.md#d-125) and D-126 rest on (`kernel_config_problems()`).

An entry may also say `"pins_deployment": true`: a lab run showed that this initrd measures the deployment it mounts into
PCR 11 (D-115) and stops a protected boot when it cannot. Set it by hand, only after that run; `tools/bootfiles.py` never
writes it. K-11 passes only for such an initrd ([D-121](../../docs/decisions.md#d-121)). No entry has it yet.

`"records_state": true` says that the initrd holds TGOS's program that writes the kernel's security state (lockdown, BPF LSM, IOMMU, ...) into PCR 11, and
starts it. `tools/bootfiles.py` and the image build read that from the file itself. For such an initrd K-13 judges the record, and a remote pass of IO-1 and
K-5 needs it ([D-331](../../docs/decisions.md#d-331)). An older release's initrd writes none; its entry can carry `report_refusal`, set by hand: `from` (the first day on
which the PC's own report no longer counts), `release` (the version that brings the record) and `stable_since` (the day it became stable, at least 30 days
before `from`). An entry with neither is never believed on the PC's word.

## `base-kernels.json`: the kernel of a new base, for the build alone (D-572)

A base whose kernel no version of TGOS has had cannot stand in `boot-files.json`: an entry needs an initramfs, and the one that Bazzite made is no file of TGOS
([D-571](../../docs/decisions.md#d-571)). So `tools/bootfiles.py add --only-a-new-kernel`, which `tools/new-base.py` runs, names such a kernel here: `image`, `kernel_version`,
`vmlinuz_sha256`, `vmlinuz_authenticode_sha256`, `vmlinuz_size` and the `base` it was read from. The format is `tgos-base-kernels/1`. The image build reads the file
(`load_base_kernels()`, `own_initramfs_entries()`) and may then add its own initramfs for that kernel to the image's copy of `boot-files.json`, as it does for a listed kernel.
`tools/kernel-fixes.py` counts the kernel's missing repairs. No check of a PC or of a verifier reads the file, and it names no initramfs and no version
([D-572](../../docs/decisions.md#d-572)). A file with any fault names no kernel, and neither does one that is absent; the build stops on the fault. Each edition has at most one
kernel here, and `add` takes it out when the list gets a version of TGOS with that kernel. While both pinned bases have a listed kernel the tool leaves the file without a kernel; it stays in the repository.
The image holds a copy under `/usr/lib/tgos/data/reference`, as it holds all of `data/`; no program of the image opens it after the build.

## `deployments.json`: the deployments a release published (K-11, D-121)

Format `tgos-deployments/1`. Each entry names an `image`, the `releases`, `cfs_sha256` (the SHA-256 of the deployment's
`.ostree.cfs`, which D-115's initrd module measures into PCR 11 as `tgos-deployment:composefs-verity:cfs-sha256:<hex>`)
and `withdrawn` (non-empty: refused, in any list). It lists the deployments of 0.1.9 and 0.1.10. A release cannot
name its own deployment here, because this file is one of the files the digest covers; the release steps add it to a
later list (`tools/deployments.py`: `read`, `add`, `verify`), and `tgos status` shows such a deployment as `unknown`.
`tgos.policy.deployment.DeploymentList` loads it as
K-10 loads `boot-files.json`: a missing or unreadable file lists nothing, a bad entry is skipped (and K-11 is then unknown, [D-466](../../docs/decisions.md#d-466)), a verifier with a copy
next to its shim allowlist reads only that, and local status adds every installed deployment's list.

## `kernel-modules.json`: the kernel modules a release published (K-12, D-133)

Format `tgos-kernel-modules/1`. One entry per kernel build (`kernel_version`, the directory name under `/usr/lib/modules`)
names the `images` and `releases` that carry it, the `sources` it was read from (registry references pinned by digest),
`withdrawn` (non-empty: the kernel's list is refused, in any list), and two maps from a SHA-256 to the module's path under
`/usr/lib/modules/<kernel_version>/`: `modules`, the digest of each module file as stored (what IMA records when a module
is loaded from its file, so the compressed file for a `.ko.xz`), and `unpacked`, the digest of a compressed module's
contents (what IMA records, as critical data, for a module loaded from memory). The images and releases of one kernel share
one entry. Written and checked by `tools/kernelmodules.py` (`read`, `add`, `verify`; [build-and-test.md](../../docs/build-and-test.md#publishing-a-version)).
On 2026-12-22 (E-374): 7.3.6-ogc4.1.fc45.x86_64 from the published 0.1.8 images (`tgos` 5,135 module files, `tgos-nvidia`
5,140; 39 compressed), 602 KB. Older kernels are not listed: K-12 says `unknown` for them.
`tgos.policy.kernelmodules.KernelModulesList` loads it as K-10 loads `boot-files.json`: a missing or unreadable file lists
nothing, a bad entry is skipped (and K-12 then judges nothing, since the skipped entry may have withdrawn a kernel), a
verifier with a copy next to its shim allowlist reads only that, and local status adds every installed deployment's list.

## `kernel-fixes.json`: the published repairs that a release's kernel lacks (K-15, D-340)

Format `tgos-kernel-fixes-1`. `read` is the day of the CVE records, `source` names them with their commit. One entry per kernel of
`boot-files.json` (`kernel_version`) with `lacks_fixes`: each later version of Linux that was the first to repair published flaws which this kernel has
(`fixed_in`), the day it came out (`published`) and how many flaws (`flaws`). `tools/kernel-fixes.py --records RECORDS` writes the whole file; do not
edit it. It goes by version numbers, so a repair that the kernel's makers took in early counts as missing, and a flaw that no finished version repairs yet is left out.
`tgos.policy.kernelfixes.KernelFixes` loads it. A file that cannot be read, or with one line of another form, is no list, and K-15 is then `unknown`. A
verifier with a copy next to its shim allowlist reads only that. Local status takes the newest list of the installed deployments that names the kernel. A list older than eight days never gives a pass.
