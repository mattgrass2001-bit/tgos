# R5 - UEFI Secure Boot and the Linux boot chain (state as of 2026-12-01)

Researcher: R5. All sources accessed 2026-12-01. Anything not backed by a URL is marked *(unverified)* or *(inference)*. "General background" marks well-known Windows facts that were not re-checked against a fetched source in this session.

---

## Summary

- **The chain.** On almost all x86 PCs, Linux Secure Boot (SB) runs: firmware `db` (a Microsoft third-party CA) → **shim** (signed by Microsoft after community shim-review) → distro second stage (GRUB2; or systemd-boot / a UKI on some distros) verified against the **vendor certificate built into shim** or a **MOK** → kernel → modules, which are checked against kernel keyrings ([LWN 2026](https://lwn.net/Articles/1079808/), [shim README](https://github.com/rhboot/shim/blob/main/README.md)). The latest shim release is still **16.1 (2025-08-13)**. Since 16.1, shim also overrides `LoadImage()`/`StartImage()`, so systemd-boot and signed UKIs can load through shim without shim-specific code ([shim releases](https://github.com/rhboot/shim/releases), [README](https://github.com/rhboot/shim/blob/main/README.md)).
- **The 2011 → 2023 CA change has happened.** *Microsoft Corporation UEFI CA 2011* expired 2026-06-27 (21:32:45 GMT). *Microsoft Corporation KEK CA 2011* expired 2026-06-24 and *Microsoft Windows Production PCA 2011* on 2026-10-19 ([MS KB5062710](https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e), [McIntyre](https://blog.einval.com/)). From 2025-10-20 Microsoft returned **two separately signed binaries** (2011 and 2023) for each submission. Microsoft itself refuses to issue dual-signed files; distros built those by combining the two signatures. Since 2026-06-26 Microsoft returns **only 2023-signed** binaries ([MS signing blog](https://techcommunity.microsoft.com/blog/hardware-dev-center/signing-with-the-new-2023-microsoft-uefi-certificates-what-submitters-need-to-kn/4455787)). Firmware does not check expiry, so existing 2011-signed shims keep booting. Any *new* shim (for example a security fix) will be 2023-only and will boot only where `db` holds *Microsoft UEFI CA 2023* ([shim-review #547](https://github.com/rhboot/shim-review/issues/547)).
- **Where distros stand on the new shim:**
  - **RHEL / AlmaLinux / Debian / Fedora 45** ship dual-signed shims with the 2011 signature first.
  - **Fedora 44** still had a 2011-only shim (16.1-5) in June 2026.
  - **Ubuntu** ships shim 15.8, which is 2011-only. Its 16.1 submission, open since 2026-11-12, is **2023-only**, and Canonical says Ubuntu updates from Q4 2026 need the 2023 CA ([Ubuntu](https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652), [shim-review #596](https://github.com/rhboot/shim-review/issues/596)).
- **What a verifier must accept for the first stage.** The verifier's allow-list must accept *both* Microsoft third-party CAs as the `db` authority for shim: SHA-1 `46DEF63B…14F3` (2011) and `B5EEB4A6…9EAA` (2023), owner GUID `77fa9abd-0359-4d32-bd60-28f4e78f784b`. It must treat *Option ROM UEFI CA 2023* and the Windows CAs as non-boot-path authorities ([MS key guidance](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/windows-secure-boot-key-creation-and-management-guidance)). Any `db`/`KEK` update changes PCR 7, so golden PCR 7 values are unusable. The event log has to be interpreted event by event.
- **How a verifier tells which certificate verified what (PCR 7).**
  - **Firmware** logs the `db` `EFI_SIGNATURE_DATA` (owner GUID + certificate) that validated each image as `EV_EFI_VARIABLE_AUTHORITY` in PCR 7, once per distinct entry ([TCG PFP 1.06](https://trustedcomputinggroup.org/resource/pc-client-specific-platform-firmware-profile-specification/)).
  - **shim** logs its own authority in PCR 7, tagged `db`, `vendor_db`, `MokListRT` or `Shim` (= vendor cert). It also logs `SbatLevel` and `MokSBState` in PCR 7, and the digests of `MokList`/`MokListX` in PCR 14 ([README.tpm](https://github.com/rhboot/shim/blob/main/README.tpm), [verify.c](https://github.com/rhboot/shim/blob/main/verify.c), [mok.c](https://github.com/rhboot/shim/blob/main/mok.c)).
  - **Later stages:** GRUB measures into PCR 8/9, systemd-stub into PCR 11/12/13, and the kernel EFI stub (initrd, LoadOptions) into PCR 9 ([UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/)).
- **MOKs are trusted for kernel modules by default.** Since a Feb-2022 shim change (first released in 15.6, *inferred from dates*), shim exports `MokListTrustedRT=1` unless the user opts out. On kernels with `CONFIG_INTEGRITY_MACHINE_KEYRING=y`, MOKs then enter `.machine`, which is linked into `.secondary_trusted_keys`, the keyring used for module signatures ([shim commit 2670c6a](https://github.com/rhboot/shim/commit/2670c6a17e), [kernel source](https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/machine_keyring.c)). This is why EAC requires every enrolled MOK to be well-known.
- **Surprising finding: UEFI `db` keys can also be trusted for modules.** Fedora/RHEL (kernel-ark), Ubuntu and Debian kernels carry a downstream patch that falls back to the **`.platform` keyring (UEFI `db` + non-machine MOKs)** when verifying module signatures. Upstream Linux (7.4-rc5) does not ([kernel-ark signing.c](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/kernel/module/signing.c), [Debian series](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/series), [Canonical shim-review](https://github.com/canonical/shim-review/tree/ubuntu-shim-amd64+arm64-20261112), [RFC](https://patchew.org/linux/20250602132535.897944-1-vkuznets@redhat.com/)). On those kernels EAC's FAQ advice ("put custom keys in `db`, not MOK") does **not** stop a user's `db` key from signing loadable modules. *(Whether EAC detects this some other way is unknown.)*
- **Universal Blue (Bazzite, Bluefin, Aurora).**
  - **Key:** a single self-signed **leaf** key, `O=Universal Blue, OU=kernel signing, CN=ublue kernel`, SHA-256 `4E:5C:68:47:…:9E:70:D1`, valid 2024-07-11 → 2124-06-17.
  - **What it signs:** Bazzite's Open Gaming Collective (OGC) kernel (other signatures are stripped first), Fedora kernels (added *alongside* Fedora's signature), and every ublue akmod, **including the NVIDIA and nvidia-open kmods**.
  - **Enrollment:** as a MOK through MokManager with the public password `universalblue`.
  - **Key protection:** the private key is injected into GitHub Actions from a GitHub Actions secret (`secrets.KSIGN_20240711`) ([ublue-os/akmods](https://github.com/ublue-os/akmods), [Bazzite SB guide](https://docs.bazzite.gg/General/Installation_Guide/secure_boot/)).
  - **Older key:** installs from 2023–24 may also carry an older `CN=ublue akmods` MOK.
- **Revocation in 2026.**
  - **SBAT:** the newest SBAT revocation in shim `main` is `sbat,1,2026102600` (`shim,4 grub,7 fwupd-efi,2`). It covers GRUB CVE-2026-97876 (Sept 2026) and the Binarly fwupd-efi SB bypass GHSA-6w3p-4pq7-j3mp (Oct 2026) ([SbatLevel_Variable.txt](https://github.com/rhboot/shim/blob/main/SbatLevel_Variable.txt)). Shim's *automatic* default is still `2024040900`; distros can choose a newer one (for example Ubuntu chose `2025051000`).
  - **dbx:** Microsoft added 11 vulnerable legacy Microsoft-signed shims to dbx in June 2026 (CVE-2026-8863/-10797, [CERT VU#616257](https://kb.cert.org/vuls/id/616257)).
- **Lockdown under Secure Boot.** Fedora (x86), Ubuntu and Debian kernels **lock down automatically** when booted with SB. The **OGC kernel used by Bazzite most likely does not** *(inference)*: Bazzite's own `ujust check-anticheat` tells users to add `lockdown=integrity`. Either way, EAC asks for lockdown "explicitly enabled at boot", which in practice means on the measured kernel command line.
- **UKIs and systemd-boot.**
  - **Multi-profile UKIs** (systemd ≥ 257, 2024-12) let one signed UKI carry a normal profile and a "competitive" profile whose command line cannot be overridden under SB and is measured into PCR 11 ([systemd NEWS](https://github.com/systemd/systemd/blob/main/NEWS), [systemd-stub(7)](https://github.com/systemd/systemd/blob/main/man/systemd-stub.xml)).
  - **Signed systemd-boot** is shipped by Debian (`systemd-boot-efi-amd64-signed` 257.13 in stable) and by openSUSE (SLES 16.2 follows).
  - **Ubuntu** has never published a signed systemd-boot package.
  - **Fedora**'s shim boots GRUB2, fwupd and the signed `kernel-uki-virt` UKI only.

---

## Findings

### 1. The boot chain and who signs what

**1.1 shim.** shim is a small first-stage loader. Microsoft signs it with its third-party UEFI CA after the community shim-review process approves a submission. Microsoft then checks the submitter's relationship to the distro, runs its own checks and signs ([LWN, 2026-07-01, secondary; author works on this at Microsoft](https://lwn.net/Articles/1079808/)).

shim verifies the next stage against several lists, in this order:
1. Firmware `db` (unless the user ran `--ignore-db`): first image hashes, then certificates.
2. shim's built-in `vendor_db`.
3. `MokListRT`: hashes, then certificates.
4. The shim build certificate.
5. The built-in `vendor_cert`.

The first match wins ([verify.c](https://github.com/rhboot/shim/blob/main/verify.c)). shim also exposes the `shim_lock` protocol so GRUB can verify kernels. Since 16.1 it overrides `LoadImage`/`StartImage`/`UnloadImage`/`Exit` (the "loader protocol"). As a result:
- second stages can just call `LoadImage`;
- signed UKIs are allow-listed per section, so the nested kernel need not be signed itself;
- inner images are still checked against deny-lists (DBX/MOKX/SBAT) but not measured again ([shim README](https://github.com/rhboot/shim/blob/main/README.md)).

The latest shim release is **16.1 (2025-08-13)**; there are no newer tags ([GitHub releases API](https://github.com/rhboot/shim/releases)). 16.1 added "Loader proto v2" and turned `MOK_POLICY_REQUIRE_NX` on automatically ([16.1 notes](https://github.com/rhboot/shim/releases/tag/16.1)).

**1.2 Second stages per distro** (from current shim-review submissions):

| Distro | What its shim launches | Source |
|---|---|---|
| Fedora (shim 16.1, review #556 submitted 2026-05-27, accepted) | GRUB2 (RHEL-like SB implementation), fwupd EFI, and `kernel-uki-virt` (a systemd-stub UKI). The answers make no mention of a signed systemd-boot. | [#556](https://github.com/rhboot/shim-review/issues/556), [Fedora README](https://github.com/vathpela/shim-review/tree/fedora-x64-20260527) |
| Ubuntu (15.8 in use; 16.1 under review #596) | GRUB2 2.14, fwupd, kernel.efi/UKI (systemd SBAT entries); "stubble"/"lace" Rust stub added via amendments #484/#519 | [#596](https://github.com/rhboot/shim-review/issues/596), [#519](https://github.com/rhboot/shim-review/issues/519) |
| openSUSE Tumbleweed / Leap 16 (16.1) | GRUB2 **and signed systemd-boot** (systemd 257.x SBAT `systemd-boot.opensuse`); SLES 16.2 approved to add systemd-boot (#525) | [#487](https://github.com/rhboot/shim-review/issues/487), [#525](https://github.com/rhboot/shim-review/issues/525) |
| Debian 12/13/14 (16.1-2, submitted 2026-04-06, accepted) | GRUB2; Debian also publishes `systemd-boot-efi-amd64-signed` (stable 257.13, testing 262.2, unstable 263~rc1) | [shim-review list](https://github.com/rhboot/shim-review/issues?q=debian), [Debian madison](https://api.ftp-master.debian.org/madison?package=systemd-boot-efi-amd64-signed&text=on) |
| Bazzite / Bluefin / Aurora | Fedora's shim + GRUB2 from the Fedora base image (bootupd manages ESP); kernel signed by Universal Blue key (see §6.3) | [Bazzite SB guide](https://docs.bazzite.gg/General/Installation_Guide/secure_boot/), [ublue-os/akmods](https://github.com/ublue-os/akmods) |

**1.3 Ubuntu has no signed systemd-boot.** The Launchpad API reports zero published binaries named `systemd-boot-efi-amd64-signed`, `systemd-boot-efi-signed` or `systemd-boot-signed` in the Ubuntu primary archive ([LP API query](https://api.launchpad.net/devel/ubuntu/+archive/primary?ws.op=getPublishedBinaries&binary_name=systemd-boot-efi-amd64-signed&exact_match=true)).

### 2. Microsoft UEFI CAs and the 2011 → 2023 transition

**2.1 Certificates** ([MS KB5062710](https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e); thumbprints and owner GUID from [MS Learn](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/windows-secure-boot-key-creation-and-management-guidance)):

| Certificate | Store | Purpose | Expiry | SHA-1 thumbprint |
|---|---|---|---|---|
| Microsoft Corporation KEK CA 2011 | KEK | signs db/dbx updates | 2026-06-24 | (not retrieved) |
| Microsoft Corporation KEK 2K CA 2023 | KEK | signs db/dbx updates | - | `459AB6FB5E284D272D5E3E6ABC8ED663829D632B` |
| Microsoft Windows Production PCA 2011 | db | Windows boot manager | 2026-10-19 | prefix `580a6f4cc4` ([Red Hat](https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026)) |
| Windows UEFI CA 2023 | db | Windows boot manager | - | `45A0FA32604773C82433C3B7D59E7466B3AC0C67` |
| Microsoft Corporation UEFI CA 2011 | db | third-party apps **and** option ROMs (shim) | 2026-06-27 21:32:45 GMT ([McIntyre](https://blog.einval.com/)) | `46DEF63B5CE61CF8BA0DE2E6639C1019D0ED14F3` |
| Microsoft UEFI CA 2023 | db | third-party boot apps (shim) | 2038 ([LWN](https://lwn.net/Articles/1079808/)) | `B5EEB4A6706048073F0ED296E7F580A790B59EAA` |
| Microsoft Option ROM UEFI CA 2023 | db | third-party option ROMs only | - | `3FB39E2B8BD183BF9E4594E72183CA60AFCD4277` |

- All Microsoft `db`/KEK entries use SignatureOwner GUID `{77fa9abd-0359-4d32-bd60-28f4e78f784b}`.
- Microsoft's recommended `db` for new devices is: Windows UEFI CA 2023, Microsoft UEFI CA 2023, **Microsoft Corporation UEFI CA 2011**, Microsoft Option ROM UEFI CA 2023. So the 2011 third-party CA stays in new machines for compatibility. Windows Production PCA 2011 is optional, kept only for compatibility.
- OEMs that ship UEFI CA 2011 are asked to also ship UEFI CA 2023 ([MS Learn](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/windows-secure-boot-key-creation-and-management-guidance)).

**2.2 Signing timeline.**
- **From 2025-10-20**, Microsoft's Hardware Dev Center returned two signed files per submission: one signed by the 2011 CA, one by the 2023 CA (UEFI CA 2023 for applications, Option ROM UEFI CA 2023 for ROMs). Microsoft states it will not issue dual-signed packages, and installers must pick the file that matches the `db`.
- **Update dated 2026-06-26:** submissions now return only 2023-signed binaries ([MS blog](https://techcommunity.microsoft.com/blog/hardware-dev-center/signing-with-the-new-2023-microsoft-uefi-certificates-what-submitters-need-to-kn/4455787)).
- **Dual-signed shims.** The shim-review community notes that a dual-signed shim can be built by appending the second signature, with the 2011 signature first for compatibility. It warns that many firmware implementations have not been tested with this ([#547](https://github.com/rhboot/shim-review/issues/547)). Microsoft's Linux guidance says some firmware checks only one of several signatures ([MS Linux blog, 2026-06-24](https://techcommunity.microsoft.com/blog/linuxandopensourceblog/what-it-teams-need-to-know-about-linux-secure-boot-certificates-expiring-in-2026/4530725)).
- **EDK2 behaviour.** EDK2 walks every signature. A `dbx` hit on any signature rejects the image; the first signature allowed by `db` accepts it ([DxeImageVerificationLib.c](https://github.com/tianocore/edk2/blob/master/SecurityPkg/Library/DxeImageVerificationLib/DxeImageVerificationLib.c)). Consequences:
  - Revoking UEFI CA 2011 in `dbx` would also block dual-signed shims ([#547](https://github.com/rhboot/shim-review/issues/547), [AlmaLinux](https://wiki.almalinux.org/documentation/secure-boot-2023-certificates)).
  - Which CA appears in PCR 7 depends on which CAs the `db` holds (see §8).

**2.3 Distro status (as published):**

| Distro | Shim state | Source |
|---|---|---|
| RHEL 9.8 / 10.2 and all supported z-streams | Dual-signed (MS 2011 + MS 2023, plus a Red Hat "UEFI Publisher 2024" signature); RHEL 8 got it in June 2026; RHEL aarch64 shims are 2023-only. Red Hat added `sbchooser` (efivar) so a shim the firmware cannot boot is never installed. | [Red Hat](https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026) |
| AlmaLinux 8/9/10 x86_64 | Dual-signed shim 16.1; aarch64 2023-only | [AlmaLinux](https://wiki.almalinux.org/documentation/secure-boot-2023-certificates) |
| Fedora | Rawhide/F45 dual-signed (June 2026). F44 ran `shim-x64-16.1-5`, signed only by the 2011 chain, as of 2026-06-23; a rebuilt 16.1-8 had not been pushed. Fedora 45 is now released. | [Fedora Magazine](https://fedoramagazine.org/expiration-of-microsoft-secure-boot-keys/), [Fedora forum (secondary)](https://discussion.fedoraproject.org/t/updating-the-shim-package-in-fedora-44-16-1-8/194569), [test day](https://fedoraproject.org/wiki/Test_Day:2026-01-12_Multi-signed_shim) |
| Debian | Dual-signed 16.1 shims first in unstable/testing, then in bookworm/trixie point releases together with a newer fwupd. The archive now shows shim-signed `1.51~1+deb13u1+16.1-2` in stable. | [McIntyre, 2026-06-27](https://blog.einval.com/), [madison](https://api.ftp-master.debian.org/madison?package=shim-signed&text=on) |
| Ubuntu | 26.04 LTS media and cloud images need the 2011 CA. Shim updates after June 2026 are 2023-signed. Updates issued in Q4 2026 or later will need the 2023 CA, or package management may fail. Shim 16.1 review #596 opened 2026-11-12 and was still open on 2026-12-01. | [Ubuntu Discourse](https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652), [#596](https://github.com/rhboot/shim-review/issues/596) |
| Others | Around 21 shim reviews accepted May–June 2026 to get dual-signed binaries before expiry | [McIntyre](https://blog.einval.com/) |

**2.4 How the 2023 certificates reach machines.**
- **Windows** pushes them via Windows Update, ramping by "High Confidence" device lists ([MS announcements](https://support.microsoft.com/en-US/servicing/os/secure-boot/2026/02/updates-and-announcements)).
- **OEMs** ship firmware updates, which may require resetting SB keys to factory defaults on some Dell models *(secondary, LWN comment)*.
- **On Linux**, fwupd/LVFS deliver Microsoft's signed authenticated-variable payloads from `microsoft/secureboot_objects`:
  - `DBUpdate3P2023.bin` adds UEFI CA 2023; there are also Option ROM and Windows CA payloads.
  - The **KEK update must be signed by the machine's PK owner (the OEM)**.
  - fwupd has done more than 10M dbx deployments with a >99% success rate.
  - db/KEK support needs fwupd ≥ 2.0.8 (AlmaLinux); Ubuntu states ≥ 2.0.0.
  - Sources: [fwupd uefi-db.md](https://github.com/fwupd/fwupd/blob/main/docs/uefi-db.md), [#547](https://github.com/rhboot/shim-review/issues/547), [AlmaLinux](https://wiki.almalinux.org/documentation/secure-boot-2023-certificates).
- **Known blockers:** some HP and Fujitsu systems need new firmware first ([Red Hat](https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026)). Ubuntu's fwupd rollout was paused once over problems with MTD devices and BitLocker dual-boot ([Ubuntu](https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652)). RHEL disables the LVFS remote by default *(secondary: LWN comment by the fwupd maintainer)*.
- **Every PK/KEK/db/dbx update changes PCR 7** ([#547](https://github.com/rhboot/shim-review/issues/547)).
- **VM firmware templates** (OVMF/AAVMF, VMware, Azure, GCP) need their own handling. Ubuntu added firmware logic that self-applies the 2023 certificates in VMs ([Ubuntu](https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652), [AlmaLinux](https://wiki.almalinux.org/documentation/secure-boot-2023-certificates)).

**2.5 What this means for a verifier's allow-list.**
1. Accept a `db` authority of either *Microsoft Corporation UEFI CA 2011* or *Microsoft UEFI CA 2023* for shim (EAC's list says just "Microsoft UEFI CA"). Bazzite's checker matches both with `Microsoft (Corporation )?UEFI CA` ([check-anticheat](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)).
2. Do not treat *Option ROM UEFI CA 2023*, *Windows UEFI CA 2023* or *Windows Production PCA 2011* as acceptable boot-path authorities for Linux. They can appear in PCR 7 for option ROMs or Windows.
3. Expect PCR 7 to change after `db`/KEK/`dbx` updates. Use event-level policy, not golden PCR values.
4. Trusting a Microsoft CA alone is not enough. That CA has also signed vulnerable legacy shims (§7.3) and many third-party EFI tools. Revocation state (`dbx`, `SbatLevel`) and the exact binaries (PCR 4 digests) also matter.

### 3. Vendor certificates embedded in shim and other "well-known" keys

The fingerprints below were **computed in this session** from the files at the cited URLs. They should be re-checked against an independent copy, for example the vendor's installed `shimx64.efi` (`sbverify --list`), `/sys/firmware/efi/mok-variables/MokListRT`, or `mokutil --list-enrolled`.

| Key (EAC list name) | Subject as found | Role | SHA-256 fingerprint | Validity | Source |
|---|---|---|---|---|---|
| Fedora Secure Boot CA | `O=Red Hat, Inc., OU=Fedora Secure Boot CA 20200709, CN=fedoraca` (CA:TRUE; KU DigitalSignature, CertSign, CRLSign) | shim `vendor_cert` (`fedora-ca-20200709.cer`) | `A3:B3:84:81:0D:48:F1:66:6D:5D:F0:1C:06:84:C5:F5:32:5B:57:EF:5D:EE:52:23:D9:BF:66:AE:EF:EF:33:2E` | 2020-07-13 → 2037-01-19 | [Fedora shim-review](https://github.com/vathpela/shim-review/tree/fedora-x64-20260527) |
| Canonical Ltd. Master Certificate Authority | `O=Canonical Ltd., CN=Canonical Ltd. Master Certificate Authority` (CA:TRUE) | shim `vendor_cert`; also present in some OEM `db`s (e.g. an ASUS laptop listing) | `ED:1F:E7:2C:B9:CA:31:C9:AF:5B:75:7A:FC:D7:33:32:3D:67:58:25:03:2E:6C:ED:7F:E1:AE:9E:B7:67:99:8C` (SHA-1 `76A092…D2E0`) | 2012-04-12 → 2042-04-11 | [Canonical shim-review](https://github.com/canonical/shim-review/tree/ubuntu-shim-amd64+arm64-20261112), [Fedora Magazine comment (db listing)](https://fedoramagazine.org/expiration-of-microsoft-secure-boot-keys/) |
| Universal Blue | `O=Universal Blue, OU=kernel signing, CN=ublue kernel, emailAddress=security@universal-blue.org` (self-signed, **CA:FALSE**, KU DigitalSignature) | MOK (user-enrolled); signs kernels + kmods | `4E:5C:68:47:4C:B1:33:FD:89:84:D9:59:97:62:CE:CE:91:00:C3:E6:CD:8A:97:09:AE:AA:BD:85:DD:9E:70:D1` (SHA-1 `2B:E9:91:E3:B1:B5:40:70:F4:3D:80:BB:13:EB:C6:57:E5:A3:78:0D`) | 2024-07-11 → 2124-06-17 | [ublue-os/akmods certs](https://github.com/ublue-os/akmods/tree/main/certs), [bazzite secure_boot.der](https://github.com/ublue-os/bazzite/blob/main/secure_boot.der) |
| (older Universal Blue) | `O=Universal Blue, OU=akmods, CN=ublue akmods` (CA:FALSE) | MOK on 2023–24 installs; dual-signing transition July 2024 ([PR #215](https://github.com/ublue-os/akmods/pull/215)) | `C0:1E:F5:E7:FB:9F:61:08:FC:58:73:5F:7E:EB:4D:EC:08:47:64:A8:AA:C4:04:83:1E:0C:E3:F9:DA:63:75:7D` | 2023-05-18 → 2033-05-15 | [akmods history](https://github.com/ublue-os/akmods/commits/main/certs/public_key.der) |
| (Ubuntu kernel built-in) Canonical Ltd. Kernel Module Signing | self-signed, CA:FALSE | `.builtin_trusted_keys`; signs prebuilt NVIDIA modules | `C4:DD:C5:3D:3C:68:59:97:A0:A3:F3:19:72:E0:4A:EA:F0:60:F4:4D:B4:4E:CB:E5:3E:39:20:D2:58:A0:55:79` | 2016-05-31 → 2026-05-29 (expired; still shipped in the 26.04 kernel tree) | [Ubuntu kernel debian/certs](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/tree/debian/certs) |
| (Ubuntu kernel built-in) Canonical Ltd. Live Patch Signing | self-signed | `.builtin_trusted_keys` | `A4:1E:49:06:12:DD:38:56:F9:78:82:E3:66:66:9E:95:15:78:8E:65:68:50:35:46:0F:AC:59:72:4A:5B:92:FA` | 2016-07-18 → 2026-07-16 | same |
| Debian Secure Boot CA; openSUSE Secure Boot CA; SUSE Linux Enterprise Secure Boot CA; Rocky Linux Secure Boot Root CA; AlmaLinux Secure Boot CA | not retrieved | shim `vendor_cert` (names per EAC) | not retrieved: the Debian wiki and packages pages sit behind a proof-of-work challenge, and the remaining fetches were dropped for time | - | [EAC](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2) |

Notes:
- The Fedora CA's CN is `fedoraca`. The phrase "Fedora Secure Boot CA" appears only in the OU, together with a date. A name-matching verifier must cope with that, and also with Fedora's pre-BootHole 2012 CA *(unverified whether any supported shim still embeds it)*.
- **What the kernel sees.** shim mirrors `MokList` plus the vendor certificate(s) into `MokListRT`, the copy the kernel reads ([mok.c](https://github.com/rhboot/shim/blob/main/mok.c)). The distro CA therefore shows up in the kernel's MOK-derived keyring, and `mokutil --export` lists it next to user MOKs. That is why Bazzite's checker counts "Fedora Secure Boot CA" among well-known MOKs ([check-anticheat](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)).

### 4. MOK machinery

**4.1 Variables** ([MokVars.txt](https://github.com/rhboot/shim/blob/main/MokVars.txt)):
- **Request variables:** `MokNew`/`MokDel`/`MokXNew`, `MokAuth`, `MokPW`, `MokSB`, `MokDB`. They are written by `mokutil`, and **MokManager** acts on them at the next boot after the person at the console confirms with the password.
- **State variables:** `MokList`/`MokListX` (boot-services only), with runtime copies `MokListRT`/`MokListXRT`.
  - `MokSBState` = 1 means shim runs in **insecure mode** (no validation).
  - `MokDBState` = 1 means shim ignores `db`; it is exported as `MokIgnoreDB`.
  - `MokListTrusted` tells Linux to trust MOK CA keys; it is exported as `MokListTrustedRT`.
- **Since 15.6** shim also passes these to the kernel through an EFI "mokvar" configuration table ([load_uefi.c](https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/load_uefi.c)).

**4.2 `MokListTrusted` is on by default.** Shim commit `2670c6a17e` (Eric Snowberg, 2022-02-17) changed MOK trust to **opt-out**: when the boot-services `MokListTrusted` variable is absent, shim publishes `MokListTrustedRT=1`. The commit explains that many distros were already trusting MOKs through out-of-tree patches ([commit](https://github.com/rhboot/shim/commit/2670c6a17e), [mok.c `MOK_VARIABLE_INVERSE`](https://github.com/rhboot/shim/blob/main/mok.c)). Commit `aa1b289a1a` (Oct 2022) took `MokListTrusted` out of PCR 7 ([commit](https://github.com/rhboot/shim/commit/aa1b289a1a)). `mokutil --untrust-mok` / `--trust-mok` flip it ([mokutil(1)](https://github.com/lcp/mokutil/blob/master/man/mokutil.1)).

**4.3 Other relevant mokutil options** ([mokutil(1)](https://github.com/lcp/mokutil/blob/master/man/mokutil.1)): `--disable-validation` (sets `MokSB`), `--ignore-db`, `--set-sbat-policy latest|automatic`, `--list-sbat-revocations`, `--set-ssp-policy` (manages Windows SkuSiPolicy revocations), `--export`, `--db/--dbx/--kek/--pk`, `--sb-state`.

**4.4 The kernel ignores `MokSBState` as a NV variable.** It honours `MokSBStateRT` only when it is volatile and set to 1, and then reports Secure Boot as *disabled*. That also switches off the distro patches that auto-enable lockdown ([libstub/secureboot.c](https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/secureboot.c)). MOKs and MOKX are not loaded at all when SB is off ([load_uefi.c](https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/load_uefi.c)).

### 5. Kernel keyrings and how MOKs and `db` keys reach module verification

**5.1 Upstream (Linux 7.4-rc5, master as of 2026-11-29).**
- **Module signatures** are checked only against `.secondary_trusted_keys` (`VERIFY_USE_SECONDARY_KEYRING`), which links `.builtin_trusted_keys` and, with `CONFIG_INTEGRITY_MACHINE_KEYRING`, `.machine` ([kernel/module/signing.c](https://github.com/torvalds/linux/blob/master/kernel/module/signing.c), [system_keyring.c](https://github.com/torvalds/linux/blob/master/certs/system_keyring.c)).
- **Where MOK X.509 entries go** ([keyring_handler.c](https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/keyring_handler.c), [machine_keyring.c](https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/machine_keyring.c)):
  - to **`.machine`** when `CONFIG_INTEGRITY_MACHINE_KEYRING=y` and `MokListTrustedRT` is present;
  - otherwise to **`.platform`**;
  - with `CONFIG_INTEGRITY_CA_MACHINE_KEYRING` only CA keys may enter `.machine`, and with `_MAX` only CAs without digitalSignature usage ([Kconfig](https://github.com/torvalds/linux/blob/master/security/integrity/Kconfig)).
- **`db` certificates** always go to **`.platform`**, unless `MokIgnoreDB` is set. **`dbx` and `MokListXRT`** hashes go to `.blacklist`.
- **`.platform` is trusted upstream** for kexec and dm-verity, *not* for modules ([RFC cover letter](https://patchew.org/linux/20250602132535.897944-1-vkuznets@redhat.com/)).

**5.2 Distro deviations:**

| Kernel | Machine keyring | CA restriction | Module verify falls back to `.platform` (`db` + non-machine MOKs) | Lockdown under SB | Source |
|---|---|---|---|---|---|
| Fedora (kernel-ark `os-build`) | `=y` | `CA_MACHINE_KEYRING=y`, `_MAX=y` | **Yes** (downstream patch in `signing.c`) | **Yes** on x86 (`CONFIG_LOCK_DOWN_IN_EFI_SECURE_BOOT=y`, `LOCKDOWN_INTEGRITY_MAX`) | [configs](https://gitlab.com/cki-project/kernel-ark/-/tree/os-build/redhat/configs/common/generic), [signing.c](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/kernel/module/signing.c), [setup.c](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/arch/x86/kernel/setup.c) |
| Ubuntu 26.04 (resolute) | `=y` (amd64) | `n` on amd64 | **Yes** (SAUCE patch, listed in Canonical's shim-review) | **Yes** (`CONFIG_LOCK_DOWN_IN_SECURE_BOOT=y` + SAUCE lockdown patches) | [annotations](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/tree/debian.master/config/annotations), [Canonical review](https://github.com/canonical/shim-review/tree/ubuntu-shim-amd64+arm64-20261112) |
| Debian 13 (6.12) | (not checked) | (not checked) | **Yes**; plus `trust-machine-keyring-by-default.patch` in trixie, which ignores `MokListTrustedRT` (the patch does not appear in the forky 7.0 series) | **Yes** (lockdown patch set) | [trixie series](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/series), [patch](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/features/all/db-mok-keyring/trust-machine-keyring-by-default.patch) |
| Bazzite (OGC kernel, e.g. `v7.3.6-ogc3`) | Fedora config base | **`CA_MACHINE_KEYRING` unset** ("Allow signed kernel modules"), so all MOKs go to `.machine` | **Probably not** *(inference: upstream tarball + OGC patch; no SB/lockdown branch)* | **Probably not** *(inference; Bazzite's checker tells users to add `lockdown=integrity`)* | [OGC kernel-packages](https://github.com/OpenGamingCollective/kernel-packages), [OGC linux branches](https://github.com/OpenGamingCollective/linux) |

**5.3 Consequences:**
- (a) With default shim behaviour, **all MOKs are trusted for modules** on Fedora (via `.platform` and the patch), Ubuntu and Bazzite (via `.machine`), and Debian (unconditionally). This matches EAC's FAQ.
- (b) On Fedora, Ubuntu and Debian, **every `db` certificate is also trusted for modules**. That covers OEM keys, any user key added to `db`, and any CA in `db` whose leaf signs a module (the PKCS#7 chain only needs to reach a trusted key). `mokutil --untrust-mok` does not help on these kernels: MOKs simply fall back to `.platform`, which is still trusted.
- (c) Mimi Zohar (IMA maintainer) objected upstream that changing this alters everyone's trust assumptions ([thread](https://patchew.org/linux/20250602132535.897944-1-vkuznets@redhat.com/)).

**5.4 In-tree modules are signed with a throw-away key.** Fedora and Ubuntu sign in-tree modules with a key generated per build and then discarded ([Fedora shim-review](https://github.com/vathpela/shim-review/tree/fedora-x64-20260527), [Fedora Magazine](https://fedoramagazine.org/expiration-of-microsoft-secure-boot-keys/)). Trust in those modules therefore comes from the SB-verified kernel image, which embeds the key. **"Modules signed with a well-known key" in practice means "signed by a key the well-known-signed kernel trusts, with no untrusted keys in its keyrings."**

**5.5 Ubuntu.** Ubuntu additionally builds in `Canonical Ltd. Kernel Module Signing` and `Canonical Ltd. Live Patch Signing`. These trust Canonical's "detached reproducible builds NVIDIA proprietary driver signatures" and Livepatch modules. Ubuntu also revokes its older UEFI signing certificates both in-kernel (`CONFIG_SYSTEM_REVOCATION_KEYS`) and in shim (`VENDOR_DBX`) ([Canonical review](https://github.com/canonical/shim-review/tree/ubuntu-shim-amd64+arm64-20261112), [annotations](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/tree/debian.master/config/annotations)). Pre-signed NVIDIA modules ship as `linux-modules-nvidia-*` from `linux-restricted-modules` ([Launchpad](https://launchpad.net/ubuntu/+source/linux-restricted-modules)).

**5.6 Lockdown and kexec.** Under lockdown, `kexec` of *unsigned* images is blocked at integrity level (`LOCKDOWN_KEXEC` < `LOCKDOWN_INTEGRITY_MAX`) ([security.h](https://github.com/torvalds/linux/blob/master/include/linux/security.h)). Signed `kexec_file_load` is still allowed and is checked against the secondary and platform keyrings ([RFC cover letter](https://patchew.org/linux/20250602132535.897944-1-vkuznets@redhat.com/)). So a locked-down system can still kexec into another **validly signed** kernel with a different command line, without a fresh measured boot. That is the SB-chain reason behind EAC requirement 7.

### 6. Distro signing infrastructure

**6.1 Fedora / Red Hat.**
- **Keys:** held in an **HSM run by Red Hat PSIRT**. Build hosts reach it over HTTPS with GSSAPI authentication. Each key may only be used with specific tickets, whose issuer enforces ACLs on user, package and build target.
- **Modules:** in-tree modules use a per-build ephemeral key.
- **What shim boots:** GRUB2, fwupd and `kernel-uki-virt` (SBAT `kernel-uki-virt.fedora`). The new submission was a 16.1 rebuild with NX set.
- Sources: [Fedora shim-review README](https://github.com/vathpela/shim-review/tree/fedora-x64-20260527), [#556](https://github.com/rhboot/shim-review/issues/556).
- Fedora Magazine confirms Fedora's signing server signs GRUB2, the kernel, fwupd and UKIs ([Fedora Magazine](https://fedoramagazine.org/expiration-of-microsoft-secure-boot-keys/)).
- *Third-party drivers (unverified this session):* RPM Fusion's `akmod-nvidia` signs with a locally generated key that the user enrolls as a MOK. A key like that is never "well-known". The RPM Fusion and Fedora docs pages were behind an anti-bot challenge and were not read.

**6.2 Canonical.**
- **Vendor CA:** kept **offline, split by Shamir secret sharing into 7 shares with 3 needed**, so issuing certificates requires international travel.
- **Revocation:** `VENDOR_DBX` revokes every Canonical signing certificate used so far. `SBAT_AUTOMATIC_DATE=2025051000`.
- **Kernel:** per-build module key, plus the built-in Livepatch and NVIDIA keys; SAUCE lockdown patches.
- Source: [Canonical shim-review README](https://github.com/canonical/shim-review/tree/ubuntu-shim-amd64+arm64-20261112).

**6.3 Universal Blue** ([ublue-os/akmods README](https://github.com/ublue-os/akmods/blob/main/README.md)):
- **Kernels:** CI downloads the kernel RPMs. Fedora `main`/`coreos` kernels keep Fedora's signatures and gain an extra ublue signature. Other flavours (`longterm`, `ogc`, `ogc-lts`) have **all existing signatures stripped** and are signed by the ublue key alone ([fetch-kernel.sh](https://github.com/ublue-os/akmods/blob/main/fetch-kernel.sh)).
- **Modules:** extra modules (`common`, `extra`, **`nvidia`**, `nvidia-open`, `zfs`) are CMS-signed with the active key IDs in `certs/production/signing-keys` (currently `KSIGN_20240711`) ([sign-modules.sh](https://github.com/ublue-os/akmods/blob/main/build_files/post/sign-modules.sh)).
- **Private key:** comes from the GitHub Actions secret `KSIGN_20240711`, in the `ksign` environment ([reusable-build.yml](https://github.com/ublue-os/akmods/blob/main/.github/workflows/reusable-build.yml)).
- **Bazzite** uses the OGC kernel (OGC was announced 2026-01-29; [GamingOnLinux, secondary](https://www.gamingonlinux.com/2026/01/open-gaming-collective-ogc-formed-to-push-linux-gaming-even-further/page=1/)). The kernel is therefore **signed only by the ublue key**: without the MOK, GRUB stops with "bad shim signature … you need to load the kernel first" ([Bazzite SB guide](https://docs.bazzite.gg/General/Installation_Guide/secure_boot/)).
- **Enrollment:** a MokManager prompt after installation, or `ujust enroll-secure-boot-key` later; the password is `universalblue` ([Bazzite SB guide](https://docs.bazzite.gg/General/Installation_Guide/secure_boot/)).
- **Readiness tool:** Bazzite added `ujust check-anticheat` on 2026-10-16. It runs the eight EAC checks with regex matching on certificate names. Valve hardware is reported as unsupported ([recipe and history](https://github.com/ublue-os/bazzite/commits/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)).

**6.4 Debian.** Debian ships shim-signed 16.1-2 in all suites, plus a signed systemd-boot ([madison](https://api.ftp-master.debian.org/madison?package=shim-signed&text=on)). Its kernels carry the lockdown and `db`/MOK keyring patches (§5).

### 7. SBAT, dbx and revocation events

**7.1 SBAT model** ([SBAT.md](https://github.com/rhboot/shim/blob/main/SBAT.md)):
- Each signed PE has a `.sbat` CSV section giving component, generation, vendor and version.
- The `SbatLevel` variable sets minimum generations, either globally (`grub,N`) or per product (`grub.debian,N`, `grub.peimage,2`, …).
- **Why it exists:** BootHole (CVE-2020-10713) needed 3 certificates and about 150 image hashes in `dbx`, roughly 10 kB of a typical 32 kB `dbx`.
- **Kernel:** not covered by SBAT. Kernels are revoked by revoking signing keys or vendor key files.

**7.2 Revocation history and delivery** ([SbatLevel_Variable.txt](https://github.com/rhboot/shim/blob/main/SbatLevel_Variable.txt), [commit log](https://github.com/rhboot/shim/commits/main/SbatLevel_Variable.txt), [Delivering_Sbat_Revocations.md](https://github.com/rhboot/shim/blob/main/Delivering_Sbat_Revocations.md), [generate_sbat_var_defs.c](https://github.com/rhboot/shim/blob/main/generate_sbat_var_defs.c), [sbat.c](https://github.com/rhboot/shim/blob/main/sbat.c)):

| SbatLevel date | Content | Reason |
|---|---|---|
| 2022052400 | `grub,2` (+`shim,2`) | 2022 GRUB CVEs, CVE-2022-28737 |
| 2022111500 | `shim,2 grub,3` | CVE-2022-2601/3775 |
| 2023012900 | `+grub.debian,4` | Debian miss |
| 2024010900 | `shim,4 grub,3 grub.debian,4` | shim CVE-2023-40546..40551 |
| 2024040900 | `shim,4 grub,4 grub.peimage,2` | Oct-2023 GRUB NTFS CVEs + CVE-2024-2312; **shim's default "automatic" level** |
| 2025021800 | `shim,4 grub,5` | Feb-2025 GRUB CVEs |
| 2025051000 | `+grub.proxmox,2` | Proxmox PSA-2025-00012-1 (latest in shim 16.1) |
| 2025112400 | `shim,4 grub,6` | Nov-2025 GRUB CVEs |
| 2026092500 | `shim,4 grub,7` | GRUB CVE-2026-97876 (lockdown bypass through serial MMIO in signed GRUB 2.14; [oss-security](https://www.openwall.com/lists/oss-security/2026/09/13/5)) |
| 2026102600 | `shim,4 grub,7 fwupd-efi,2` | fwupd-efi stack overflow giving SB bypass, Binarly ([GHSA-6w3p-4pq7-j3mp](https://github.com/fwupd/fwupd-efi/security/advisories/GHSA-6w3p-4pq7-j3mp), published 2026-10-26) |

How shim applies levels:
- shim applies its built-in **automatic** level when SB is on. That level is `2024040900` unless the build sets `SBAT_AUTOMATIC_DATE`; Ubuntu uses `2025051000`.
- **Latest** is opt-in with `mokutil --set-sbat-policy latest`.
- shim **never downgrades**, refuses any level that would revoke itself, and **clears** the level when SB is off.

How new levels can be delivered:
- built into a new shim;
- through a signed `revocations_sbat.efi` built with rhboot/certwrapper and dropped on the ESP;
- or by any OS writing `SbatLevel` from boot-services context, as Windows did in 2024.

The 2024 Windows case: in August 2024 Microsoft's CVE-2022-2601 update wrote an SBAT revocation on machines it believed were not dual-booting. On many dual-boot machines, older Linux shims and install media then failed with "SBAT self-check failed". The common workaround was `mokutil --set-sbat-policy delete` ([The Register, secondary](https://www.theregister.com/2024/08/21/microsoft_patch_dual_boot/)). The exact level written was not checked against a primary source here.

**7.3 dbx and 2026 revocations.**
- **CERT VU#616257** (2026-06-09): 11 Microsoft-signed legacy shims, mostly ≤ 0.9, can bypass SB BYOVD-style. Their hashes went into `dbx` with Microsoft's June 2026 update; the CVEs are CVE-2026-8863 and CVE-2026-10797 ([CERT](https://kb.cert.org/vuls/id/616257), [Infosecurity, secondary](https://infosecurity-magazine.com/news/uefi-shims-secure-boot-bypass)). Linux machines get the `dbx` through LVFS.
- **BlackLotus (CVE-2023-24932):** Windows can add *Windows Production PCA 2011* to `dbx` and raise a boot manager SVN. This is still an opt-in deployment phase, with the enforcement date "to be announced" ([KB5025885](https://support.microsoft.com/en-us/topic/how-to-manage-the-windows-boot-manager-revocations-for-secure-boot-changes-associated-with-cve-2023-24932-41a975df-beb2-40c1-99a3-b3ff139f832d)). A `dbx` payload revoking PCA 2011 already exists in `secureboot_objects` ([#547](https://github.com/rhboot/shim-review/issues/547)). Linux shims are not affected.
- **Not a vulnerability:** a June–Aug 2026 "fallback.efi/SBAT chain" report was publicly judged to have no security relevance ([oss-security](https://openwall.com/lists/oss-security/2026/08/18/1)).

### 8. TPM measurements: telling which certificate verified each component

**8.1 Firmware (TCG PC Client PFP 1.06 r52).** PCR 7 receives, in this order:
1. `EV_EFI_VARIABLE_DRIVER_CONFIG` events with the **full contents** of `SecureBoot`, `PK`, `KEK`, `db`, `dbx` (and `dbt`/`dbr`; `AuditMode`/`DeployedMode` when not deployed).
2. `EV_SEPARATOR`.
3. For every UEFI driver or boot application, the `db` entry that validated it, as `EV_EFI_VARIABLE_AUTHORITY`. The event data is the `EFI_SIGNATURE_DATA` (owner GUID + certificate) from `db`, **logged only the first time that entry is used**.
4. A "UEFI Debug Mode" action if a firmware debugger is enabled.

Source: [TCG PFP](https://trustedcomputinggroup.org/resource/pc-client-specific-platform-firmware-profile-specification/), §3.3.4.8.

On EDK2, the measured authority is the first signature, in table order, that matches `db` ([DxeImageVerificationLib.c](https://github.com/tianocore/edk2/blob/master/SecurityPkg/Library/DxeImageVerificationLib/DxeImageVerificationLib.c)). For a dual-signed shim (2011 first), a machine with both CAs logs the 2011 CA, while a 2023-only machine logs the 2023 CA.

**8.2 shim** ([README.tpm](https://github.com/rhboot/shim/blob/main/README.tpm), [verify.c](https://github.com/rhboot/shim/blob/main/verify.c), [tpm.c](https://github.com/rhboot/shim/blob/main/tpm.c), [mok.c](https://github.com/rhboot/shim/blob/main/mok.c)):
- **PCR 4:** the Authenticode hash of each image shim loads (`EV_EFI_BOOT_SERVICES_APPLICATION`), and of each binary verified through `shim_lock` (for example the kernel GRUB loads).
- **PCR 7, `EV_EFI_VARIABLE_AUTHORITY`** (`UEFI_VARIABLE_DATA`), named by the list that matched:

  | Name | Meaning |
  |---|---|
  | `db` | firmware `db` entry |
  | `vendor_db` | shim's built-in vendor allow-list |
  | `MokListRT` | MOK entry (`EFI_SIGNATURE_DATA`) |
  | `Shim` | vendor certificate (raw DER) or shim build certificate |
  | `dbx` / `MokListX` | deny-list matches |
  | `SbatLevel` | contents of the variable |
  | `MokSBState` | present only if insecure mode is set |

  shim de-duplicates identical events.
- **PCR 14 (`EV_IPL`):** events whose data is only the *name* (`MokList`, `MokListX`, `MokSBState`, `MokListTrusted`, …) and whose digest covers the variable contents (for `MokList`, the mirrored list *including the vendor certificate*). A verifier needs the actual `MokListRT` bytes from the OS to check them against the log.

**8.3 Later stages** ([UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/), [efi-stub-helper.c](https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/efi-stub-helper.c), [systemd-stub(7)](https://github.com/systemd/systemd/blob/main/man/systemd-stub.xml)):
- **GRUB:** commands and the kernel command line into PCR 8; files it reads into PCR 9. Fedora's GRUB image includes the `tpm` module ([Fedora review](https://github.com/vathpela/shim-review/tree/fedora-x64-20260527)).
- **Kernel EFI stub:** the initrd (`Linux initrd`) and `LOADED_IMAGE::LoadOptions` (the command line) into PCR 9.
- **systemd-stub:** UKI sections into PCR 11 (base + selected profile only); a command line passed in from outside, plus credentials, into PCR 12; sysexts into PCR 13.
- **systemd-boot:** `loader.conf` into PCR 5 and the command line into PCR 12.
- **systemd ≥ 261:** `systemd-pcrosseparator.service` extends an `os-separator` into PCRs 0–7, 9 and 12–14 once userspace sees the TPM ([NEWS 261](https://github.com/systemd/systemd/blob/main/NEWS)).

**8.4 Verifier recipe** *(inference, built from the specifications above)*:
1. Obtain a TPM quote over PCRs 0, 2, 4, 7, 8, 9, 11, 12, 14 with an attestation key bound to the TPM's EK certificate (covered by other topics).
2. Replay the TCG event log, checking it against the quote.
3. **Check SB state from PCR 7.** `SecureBoot`=1, and **no** `MokSBState` authority event (that would mean shim validation is disabled).
4. **Check revocation currency.** Parse `db`/`dbx`/KEK from the `DRIVER_CONFIG` events to assess revocation currency and 2023 readiness (optional policy).
5. **Classify each authority event after `EV_SEPARATOR`.**
   - The firmware `db` authority for shim must be MS UEFI CA 2011 or 2023.
   - shim's `Shim`/`MokListRT`/`db`/`vendor_db` authorities must be well-known keys.
   - Remember de-duplication: if a GPU option ROM was validated by UEFI CA 2011 *before* the separator, a later shim validation by the same entry produces **no new event**. Option ROM authority events can also show OEM or Option-ROM CAs.
6. **Check `SbatLevel`** (PCR 7) against a minimum date, and use PCR 4 digests to identify known shim/GRUB/UKI binaries.
7. **Hash the OS-supplied `MokListRT`** and compare it with the PCR 14 `MokList` digest. Then require every X.509 entry in it to be well-known.
8. **Extract the kernel command line** from PCR 8 (GRUB), PCR 9 (kernel stub `LoadOptions`) or PCR 11/12 (UKI/systemd) and check `lockdown=`, kexec, `lsm=` and IOMMU settings.

Warnings for verifier authors:
- Firmware event logs have bugs.
- Bazzite's checker notes that `tpm2_eventlog` cannot replay a log that has an **SM3_256 bank** enabled ([check-anticheat](https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just)).

### 9. UKIs, multi-profile UKIs, signed systemd-boot

**9.1 Multi-profile UKIs.**
- **Introduced** in systemd 257 (2024-12-10), which added `.profile` PE sections. One UKI can then offer several boot-menu items that share the kernel and initrd but differ in `.cmdline`, for example normal, debug and factory reset. Supported by `ukify` (`--extend`, `--measure-base`) ([NEWS 257](https://github.com/systemd/systemd/blob/main/NEWS)).
- **Profile selection:** by the UKI's first argument, `@N`.
- **Tamper resistance:** when SB is on and `.cmdline` is present, any other command-line override is ignored.
- **Measurement:** only the selected profile's sections (and the base sections) are measured into PCR 11 ([systemd-stub(7)](https://github.com/systemd/systemd/blob/main/man/systemd-stub.xml)).

**9.2 Releases since.** systemd 258 (2025-09-17), 259 (2025-12-17), 260 (2026-03-17), 261 (2026-06-19) and 262 (2026-09-22) have shipped; 263 is in development. Changes queued for 263 include:
- per-profile `systemd-pcrlock` policies;
- a "TOFU" option letting a profile accept unsigned add-ons on first use under SB, which matters as an attack surface for a competitive profile;
- source: [NEWS](https://github.com/systemd/systemd/blob/main/NEWS).

**9.3 Signed systemd-boot by distro.** Debian: yes. openSUSE: yes; SLES: from 16.2. Ubuntu: no. Fedora: not part of the shim chain, but Fedora signs `kernel-uki-virt` (§1.2). Universal Blue images use GRUB, so the ublue key would have to sign any UKI/systemd-boot they ship *(inference)*.

### 10. Secure recovery and rollback

**10.1 shim fallback.** If boot variables are missing, firmware runs `\EFI\BOOT\BOOTX64.EFI` (shim). shim runs `fallback.efi`, which reads `BOOT<ARCH>.CSV` in each vendor directory and recreates `Boot####` entries ([README.fallback](https://github.com/rhboot/shim/blob/main/README.fallback)). MOK changes always need someone at the console in MokManager ([mokutil(1)](https://github.com/lcp/mokutil/blob/master/man/mokutil.1)).

**10.2 Image-based systems (ostree/bootc).**
- OSTree does **not** update `/boot/efi`; **bootupd** updates shim and GRUB.
- bootupd updates are **on by default on Fedora Atomic Desktops** and are power-safe on UEFI.
- They are **not safe against a buggy bootloader update that fails to boot**, and they have no A/B rollback.
- Kernel/initrd/rootfs rollback works through ostree deployments shown as boot entries.
- Source: [bootupd README](https://github.com/coreos/bootupd/blob/main/README.md).
- Old ESP binaries left behind on Atomic systems have collided with SBAT revocations before; Fedora forum threads titled "bad shim signature (Silverblue F40)" exist *(secondary; not read)*.

**10.3 Shim updates under the 2023 CA.** A 2023-only shim on a machine whose `db` has only the 2011 CA bricks Secure Boot until `db` is updated. Distros must check `db` before installing one (Red Hat's `sbchooser`; [#547](https://github.com/rhboot/shim-review/issues/547)).

**10.4 Revocation can strand a machine.** SBAT never rolls back while SB is on. Ubuntu notes that a machine which cannot receive new shims cannot get the revocations that block GRUB/fwupd downgrade attacks ([Ubuntu](https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652)).

---

## Requirements discovered

Categories: **TI** = technical_incompatibility, **PSD** = platform_security_deficiency, **PA** = publisher_authorization. "Derived" means the requirement follows from EAC's stated goal plus the boot-chain facts above, but EAC does not state it.

| # | Requirement | Required by (URL) | Category | Windows mechanism | Linux equivalent | Default: Fedora / Bazzite / Ubuntu | How to verify independently |
|---|---|---|---|---|---|---|---|
| R5-01 | UEFI SB enabled (user/deployed mode) | EAC req. 3 ([EAC](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | PSD | UEFI SB with Windows Boot Manager (general background) | UEFI SB + shim | Supported but user must enable in firmware / **Bazzite: kernel won't boot under SB until the ublue MOK is enrolled** / supported | `mokutil --sb-state`; PCR 7 `SecureBoot` DRIVER_CONFIG = 01; replayed event log matches quote |
| R5-02 | First stage (shim) validated by a well-known `db` CA: MS UEFI CA **2011 or 2023** | EAC req. 3 + list ([EAC](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)); CA facts ([MS Learn](https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/windows-secure-boot-key-creation-and-management-guidance)) | PA (Epic's list) / PSD (firmware `db`) | bootmgr validated by Windows PCA 2011 / Windows UEFI CA 2023 in `db` | MS-signed shim | Microsoft-signed shim on all three (F44: 2011-only; F45: dual; Ubuntu 15.8: 2011-only, 2023-only coming) | First PCR 7 authority after the separator (or a de-duplicated earlier one) is a `db` entry with owner `77fa9abd…` and SHA-1 `46DEF63B…` or `B5EEB4A6…`; `sbverify --list shimx64.efi` |
| R5-03 | Second stage and kernel validated by a well-known shim authority (vendor cert or well-known MOK) | EAC req. 1/3 + list | PA | bootmgr → winload → kernel, all Microsoft-signed (general background) | shim vendor_cert / MOK via `shim_lock` | GRUB+kernel: `Shim`=fedoraca / GRUB `Shim`=fedoraca, **kernel `MokListRT`=ublue** / `Shim`=Canonical CA (or `db` if the Canonical CA is in the OEM `db`) | PCR 7 shim authority events (`Shim`, `MokListRT`, `db`); certificate DER in the event data; PCR 4 kernel digest; `sbverify --list /usr/lib/modules/$(uname -r)/vmlinuz` |
| R5-04 | Kernel image signed with a well-known key | EAC req. 1 | PA | Microsoft-signed kernel (general background) | PE-signed vmlinuz/UKI | Fedora CA signer / ublue key / Canonical signer chained to Canonical CA | As R5-03; `pesign -S -i` |
| R5-05 | All loaded modules signed by keys a well-known kernel trusts, **including NVIDIA** | EAC req. 1 | PSD (NVIDIA build/sign pipeline) + PA (key recognition) | KMCS/WHQL driver signing (general background) | `CONFIG_MODULE_SIG` + enforcement (lockdown or `module.sig_enforce=1`) + keyrings | In-tree OK; NVIDIA via RPM Fusion akmods uses a local MOK *(unverified)* / NVIDIA + extra kmods signed by ublue key / NVIDIA prebuilt, signed by Canonical's built-in key; DKMS uses a local MOK *(unverified)* | `/proc/sys/kernel/tainted` bit 13 (`E`); `/sys/module/*/taint`; `modinfo -F signer`; `keyctl show %:.builtin_trusted_keys`, `%:.secondary_trusted_keys`, `%:.machine`, `%:.platform` |
| R5-06 | **Every** enrolled MOK is well-known | EAC FAQ | PSD (user state) / PA (which keys are listed) | n/a (closest: test-signing off; general background) | `MokList`/`MokListRT`; `.machine` (or `.platform` + patch) | None by default (users with akmods add one) / ublue MOK (+ possibly the 2023 `ublue akmods` key on older installs) / none by default (DKMS may add one) | `mokutil --list-enrolled` / `--export`; hash `/sys/firmware/efi/mok-variables/MokListRT` and compare with the PCR 14 `MokList` digest |
| R5-07 (derived) | No non-well-known keys in **`db`** on kernels that trust `.platform` for modules | Derived from EAC req. 1 + [kernel-ark](https://gitlab.com/cki-project/kernel-ark/-/blob/os-build/kernel/module/signing.c), [Debian](https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/series), [Canonical](https://github.com/canonical/shim-review/tree/ubuntu-shim-amd64+arm64-20261112) | PSD | n/a (general background: Windows does not trust UEFI `db` keys for kernel drivers) | Kernel without the `.platform` module fallback, or `db` = OEM + Microsoft only | **Patch present** (all `db` certs trusted for modules) / probably absent *(inference)* / **patch present** | `keyctl show %:.platform`; PCR 7 `db` DRIVER_CONFIG event; test-load a module signed by a `db`-only test key on a lab machine |
| R5-08 (derived) | shim validation not disabled (`MokSBState` unset); shim honours `db`/`dbx` | Derived from EAC req. 3 | PSD | n/a | `mokutil --enable-validation` | Enabled by default on all three | No `MokSBState` authority event in PCR 7; `mokutil --sb-state` (reports "validation disabled") |
| R5-09 | Measured-boot evidence for every stage | EAC req. 4 | PSD | Windows measured boot / TCG log (general background) | Firmware PCR 0–7; shim PCR 4/7/14; GRUB PCR 8/9; kernel stub PCR 9; systemd-stub PCR 11–13 | GRUB `tpm` module built in (Fedora) / same (Fedora GRUB) / GRUB module list not fully checked *(unverified)* | `/sys/kernel/security/tpm0/binary_bios_measurements`; `tpm2_eventlog`; events in PCR 8/9 or 11/12 present (as Bazzite's checker tests) |
| R5-10 (derived) | Revocations current: `dbx` (incl. June 2026 shim hashes) and `SbatLevel` ≥ a policy minimum (e.g. `grub,7`, `fwupd-efi,2`) | Derived; [CERT VU#616257](https://kb.cert.org/vuls/id/616257), [SbatLevel](https://github.com/rhboot/shim/blob/main/SbatLevel_Variable.txt) | PSD | DBX via Windows Update + boot manager SVN ([KB5025885](https://support.microsoft.com/en-us/topic/how-to-manage-the-windows-boot-manager-revocations-for-secure-boot-changes-associated-with-cve-2023-24932-41a975df-beb2-40c1-99a3-b3ff139f832d)) | fwupd/LVFS `dbx`; shim SBAT automatic/latest; `revocations_sbat.efi` | `dbx` via fwupd (if run); SBAT automatic (2024040900 unless overridden) / same as Fedora base / `SBAT_AUTOMATIC_DATE=2025051000` in the 16.1 build | PCR 7 `dbx` contents and `SbatLevel` event; `mokutil --list-sbat-revocations`; `fwupdmgr security` (HSI) |
| R5-11 (derived) | 2023 readiness: `db` has MS UEFI CA 2023 (and the Option ROM CA if needed); KEK has KEK 2K CA 2023 | Derived; [#547](https://github.com/rhboot/shim-review/issues/547), [Ubuntu](https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652) | PSD (firmware) | Windows Update applies KEK/`db` (High Confidence list) | fwupd ≥ 2.0.8 / OEM firmware / `secureboot_objects` | Hardware-dependent on all three; Ubuntu updates in Q4 2026 *require* it | `mokutil --db`, `mokutil --kek`; PCR 7 `db`/KEK events |
| R5-12 | Lockdown integrity enabled, **explicitly** at boot | EAC req. 6 | PSD | HVCI / kernel integrity (general background) | `lockdown=integrity` on the measured command line; distro auto-lockdown under SB | Auto on x86 under SB / **probably not auto** (Bazzite advises the karg) *(inference)* / auto under SB | `/sys/kernel/security/lockdown`; command line in PCR 8/9/12 events |
| R5-13 | kexec disabled (signed kexec is still allowed under lockdown) | EAC req. 7 | PSD | n/a | `sysctl.kernel.kexec_load_disabled=1` on the command line (as Bazzite's checker uses) or build without kexec | Not disabled by default *(general background; Bazzite's checker fails it by default)* | `/proc/sys/kernel/kexec_load_disabled`; measured command line |
| R5-14 | Separate "competitive" boot entry or profile with the required kernel and command line | EAC FAQ | PSD (tooling) | BCD entries (general background) | BLS entry in GRUB, or a **multi-profile UKI** profile (systemd ≥ 257) | None ships one; Bazzite ships only a checker | PCR 11 `.profile` measurement or PCR 8 command line identifies the entry |
| R5-15 | Distro's SB keys recognised on Epic's well-known list | EAC "Join the initiative" | **PA** | Microsoft is both OS vendor and CA | shim-review + Epic list | Fedora, Universal Blue and Canonical are listed; a new TGOS key is not | Epic publishes the list (planned open source); compare fingerprints |

---

## Engineering implications for TGOS

1. **Reuse a listed chain first; own keys later.** TGOS's competitive boot path must chain to keys Epic already lists.
   - The fastest compliant route is a **Fedora-based or Universal Blue-based** image that boots Fedora's Microsoft-signed shim and GRUB.
   - **Unmodified Fedora kernels** keep the Fedora CA signature (`Shim` authority = `fedoraca`).
   - **TGOS-built kernels** need a listed key. In practice, one of:
     - partner with Universal Blue and use the ublue key;
     - obtain TGOS's own shim (shim-review, an organisation with an EV certificate, an HSM, months of review) and get the TGOS CA onto Epic's list.
   - Any kernel patch therefore means re-signing, and that requires a listed key (PA dependency).
2. **Keyring hygiene beats MOK policy.**
   - Keep the competitive kernel's module trust to **built-in keys plus one TGOS/distro CA**.
   - **Do not carry** the `.platform`-for-modules patch in that kernel, or carry it only with a `db` policy check.
   - Set `CONFIG_INTEGRITY_CA_MACHINE_KEYRING(_MAX)` only if MOKs are not used for module trust.
   - On Fedora/Ubuntu/Debian kernels, `mokutil --untrust-mok` does **not** remove MOK trust (§5.3). Do not rely on it.
   - Ship NVIDIA (and every other out-of-tree module) **prebuilt and signed by the distro key**, as Ubuntu and Universal Blue do. Never generate local akmods/DKMS keys on competitive installs.
3. **Make the competitive command line tamper-evident.**
   - **Preferred:** a signed **multi-profile UKI**. Profile @0 is normal; profile @1 is "competitive" with `lockdown=integrity`, `sysctl.kernel.kexec_load_disabled=1`, `lsm=…,bpf`, `iommu.passthrough=0` and the vendor IOMMU option. Profiles are selected through systemd-boot or a BLS entry, measured into PCR 11 and unchangeable under SB.
   - **If GRUB is kept,** the command line is measured into PCR 8, but anyone who can edit `grub.cfg` can change it. A verifier then has to check the actual command line, not just its presence.
   - **On ostree/bootc,** kernel arguments are per deployment. A second entry needs custom BLS management or the UKI-profile route.
4. **Ship a local "attestation self-check"** modelled on Bazzite's `check-anticheat`, but working from the **TPM event log replayed against a quote**, not from runtime state. Use the verifier recipe in §8.4 so that users see the same verdict a remote verifier would.
5. **Revocation and update hygiene.**
   - Ship fwupd with the LVFS remote enabled. Apply `dbx` updates, then 2023 `db`/KEK updates (database first, then reboot, then KEK, as in #547).
   - After GRUB/shim/fwupd-efi updates, set `mokutil --set-sbat-policy latest`.
   - Ship shims dual-signed (2011 first) until telemetry shows the 2023 CA nearly everywhere, and gate any 2023-only shim on a `db` check (`sbchooser`-style).
   - Warn users that every `db`/`dbx`/KEK change alters PCR 7: anything sealed to PCR 7 must be resealed, and an attestation policy based on fixed PCR 7 values would break.
6. **Recovery.**
   - Keep the shim fallback (`BOOT.CSV`) and a non-competitive entry.
   - Use bootupd for ESP updates and keep the previous shim/GRUB recoverable; bootupd does not protect against a bad bootloader update.
   - Document MOK enrollment and deletion, which need someone at the console.
   - Expect users on HP/Fujitsu machines or unsupported old hardware to be unable to receive the 2023 `db` update.
7. **Hardware support.**
   - Exclude or flag **Valve hardware (Steam Deck / Steam Machine)**: no keys enrolled, and Bazzite marks SB unsupported there. EAC does the same.
   - For desktops, note that future GPU option ROMs signed only by the *Option ROM UEFI CA 2023* need that CA in `db`, or there will be no pre-boot graphics.
8. **Avoid self-inflicted bypasses in the competitive profile.**
   - No systemd-stub TOFU add-ons.
   - No `--disable-validation`.
   - No `--ignore-db` *(neutral)*.
   - Keep fwupd-efi at `fwupd-efi,2` or later.
   - Avoid signed GRUB builds with the serial command reachable under lockdown (CVE-2026-97876), or require `grub,7`.

---

## Risks and unknowns

- **EAC's verifier is not public.** Several things are unclear ([EAC](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)):
  - whether Epic checks PCR 7 authority events, the full `db`, MOK contents, runtime keyrings, or several of these;
  - whether it accepts the 2011 CA, the 2023 CA or both;
  - which Universal Blue key(s) it lists;
  - how it matches "Fedora Secure Boot CA" to `OU=Fedora Secure Boot CA 20200709, CN=fedoraca`;
  - whether "explicitly enabled at boot" means "on the measured command line".
- **Contradiction between EAC's FAQ and distro kernels.** "Put custom keys in `db`" is unsafe on Fedora/RHEL, Ubuntu and Debian kernels, because `db` certificates are trusted for module signatures there (§5). If EAC does not check module signers itself (for example with eBPF hooks on module load), a user `db` key could load a cheat module in an otherwise compliant boot.
- **Universal Blue key custody.** A single long-lived leaf key (valid to 2124) sits in a GitHub Actions secret and signs both the kernel and NVIDIA modules for a large install base. If CI is compromised, every machine with the ublue MOK enrolled would accept the attacker's kernels and modules as "well-known". Compare Red Hat's HSM and Canonical's offline Shamir-split CA (§6). Old 2023 `ublue akmods` MOKs may linger on older installs and fail "all MOKs well-known".
- **Dual-signed shims and firmware bugs.** Some firmware evaluates only one signature. Fedora ran a dedicated test day, and its forum warned of F44-era issues ([MS Linux blog](https://techcommunity.microsoft.com/blog/linuxandopensourceblog/what-it-teams-need-to-know-about-linux-secure-boot-certificates-expiring-in-2026/4530725), [Fedora forum](https://discussion.fedoraproject.org/t/heads-up-to-helpers-and-secureboot-users-f44-release-might-lead-to-some-secureboot-issues/189647)).
- **Ubuntu's 2023-only shim.** It will stop Ubuntu booting on machines whose `db` lacks UEFI CA 2023 until fwupd or OEM firmware fixes `db`. The fwupd rollout already hit problems once.
- **Measurement fragility.** De-duplicated authority events, option ROM authorities before the separator, firmware log bugs, SM3 banks, and PCR 7 changes after every `db`/`dbx` update.
- **Revocation lag.** Signed-but-vulnerable binaries (legacy shims, GRUB 2.14 with CVE-2026-97876, fwupd-efi < 2) stay bootable wherever `dbx`/`SbatLevel` has not been updated. "Latest" SBAT is opt-in.
- **Bazzite/OGC kernel specifics are inferred**, not checked against the OGC monolithic patch: whether lockdown is enabled automatically under SB, and whether the `.platform` patch is present. Verify on a booted system with `/sys/kernel/security/lockdown` and `keyctl`.
- **Fedora 44's shim state after June 2026 is unverified.** Bodhi, src.fedoraproject.org and the Fedora docs sat behind an Anubis anti-bot challenge. The Debian wiki and packages.debian.org sat behind a proof-of-work challenge. These were **not** bypassed. The web-search budget for this session also ran out partway through. Remaining facts came from direct fetches of primary repositories and pages, and some items are marked *(unverified)*.
- **Fingerprints were computed here** from files on GitHub and Launchpad. Independent confirmation is needed before they are hard-coded into an allow-list.

---

## Sources

All accessed 2026-12-01.

**Anchor and Microsoft**
- https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 - Epic, EAC Linux v2 requirements and well-known key list (anchor).
- https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e - Microsoft KB5062710: expiring 2011 certificates, their 2023 replacements and dates.
- https://learn.microsoft.com/en-us/windows-hardware/manufacture/desktop/windows-secure-boot-key-creation-and-management-guidance - Microsoft Learn: certificate SHA-1 thumbprints, owner GUID, OEM `db`/KEK recommendations.
- https://techcommunity.microsoft.com/blog/hardware-dev-center/signing-with-the-new-2023-microsoft-uefi-certificates-what-submitters-need-to-kn/4455787 - Microsoft: dual returns from 2025-10-20, no dual-signed packages, 2023-only from 2026-06-26.
- https://techcommunity.microsoft.com/blog/linuxandopensourceblog/what-it-teams-need-to-know-about-linux-secure-boot-certificates-expiring-in-2026/4530725 - Microsoft Linux guidance: compatibility table, firmware handling of multiple signatures.
- https://support.microsoft.com/en-US/servicing/os/secure-boot/2026/02/updates-and-announcements - Microsoft Secure Boot announcements timeline (High Confidence DB, 2026 posts).
- https://support.microsoft.com/en-us/topic/how-to-manage-the-windows-boot-manager-revocations-for-secure-boot-changes-associated-with-cve-2023-24932-41a975df-beb2-40c1-99a3-b3ff139f832d - KB5025885: BlackLotus mitigations, PCA 2011 `dbx` revocation, SVN.

**Shim, shim-review and SBAT**
- https://github.com/rhboot/shim-review/issues/547 - shim-review guidance for distros on the 2023 CA transition.
- https://github.com/rhboot/shim/blob/main/README.md - shim overview, shim_lock and loader protocol, UKI handling.
- https://github.com/rhboot/shim/blob/main/MokVars.txt - MOK variable definitions.
- https://github.com/rhboot/shim/blob/main/README.tpm - shim PCR 4/7/14 measurements.
- https://github.com/rhboot/shim/blob/main/verify.c - allow-list check order and authority measurement code.
- https://github.com/rhboot/shim/blob/main/mok.c - MOK mirroring, `MokListTrusted` inverse default, PCR 14 logging.
- https://github.com/rhboot/shim/blob/main/tpm.c - `EV_EFI_VARIABLE_AUTHORITY` / `EV_IPL` logging and de-duplication.
- https://github.com/rhboot/shim/blob/main/sbat.c - SBAT policy application (automatic/latest/reset, no self-revoke).
- https://github.com/rhboot/shim/blob/main/SBAT.md - SBAT design and rationale.
- https://github.com/rhboot/shim/blob/main/SbatLevel_Variable.txt - authoritative SbatLevel revocation list (through 2026102600).
- https://github.com/rhboot/shim/commits/main/SbatLevel_Variable.txt - commit dates and authors of the 2025–2026 SBAT bumps.
- https://github.com/rhboot/shim/blob/main/Delivering_Sbat_Revocations.md - how revocations are delivered (built-in, `revocations_sbat.efi`).
- https://github.com/rhboot/shim/blob/main/generate_sbat_var_defs.c - default automatic SBAT date 2024040900.
- https://github.com/rhboot/shim/blob/main/README.fallback - fallback.efi / BOOT.CSV behaviour.
- https://github.com/rhboot/shim/releases - shim releases (16.1 latest, 2025-08-13) and changelogs.
- https://github.com/rhboot/shim/commit/2670c6a17e - `MokListTrusted` made opt-out (trusted by default).
- https://github.com/rhboot/shim/commit/aa1b289a1a - `MokListTrusted` removed from PCR 7.
- https://github.com/rhboot/shim-review/issues/556 - Fedora shim 16.1 x64 submission (accepted 2026-05-27).
- https://github.com/vathpela/shim-review/tree/fedora-x64-20260527 - Fedora submission README (HSM, SBAT, ephemeral keys, UKI) and `fedora-ca-20200709.cer`.
- https://github.com/rhboot/shim-review/issues/596 - Canonical shim 16.1 submission (open).
- https://github.com/canonical/shim-review/tree/ubuntu-shim-amd64+arm64-20261112 - Canonical README (Shamir CA, `VENDOR_DBX`, kernel SAUCE patches, NVIDIA signing) and `canonical-uefi-ca.der`.
- https://github.com/rhboot/shim-review/issues/487 - openSUSE Tumbleweed shim 16.1 (GRUB2 + systemd-boot).
- https://github.com/rhboot/shim-review/issues/525 - SUSE: systemd-boot added as a signed bootloader.
- https://github.com/rhboot/shim-review/issues/519 - Ubuntu "stubble" (lace) amendment.
- https://github.com/lcp/mokutil/blob/master/man/mokutil.1 - mokutil options (`--trust-mok`, `--set-sbat-policy`, `--disable-validation`, …).

**Kernel**
- https://github.com/torvalds/linux/blob/master/security/integrity/Kconfig - machine/platform keyring options.
- https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/load_uefi.c - loading `db`/`dbx`/MOK/MOKX; MOKs skipped when SB is off.
- https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/machine_keyring.c - `MokListTrustedRT` gating of `.machine`.
- https://github.com/torvalds/linux/blob/master/security/integrity/platform_certs/keyring_handler.c - MOK goes to `.machine` or `.platform`.
- https://github.com/torvalds/linux/blob/master/certs/system_keyring.c - `.machine` linked into the secondary keyring; keyring selection.
- https://github.com/torvalds/linux/blob/master/kernel/module/signing.c - upstream module verification uses the secondary keyring only.
- https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/secureboot.c - `MokSBStateRT` makes the kernel treat SB as disabled.
- https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/efi-stub-helper.c - EFI stub measures initrd and LoadOptions into PCR 9.
- https://github.com/torvalds/linux/blob/master/include/linux/security.h - lockdown reasons (KEXEC at integrity level).
- https://www.kernel.org/releases.json - kernel versions (7.4-rc5, 7.3.7, 6.18.66 LTS).
- https://gitlab.com/cki-project/kernel-ark (os-build: `redhat/configs`, `kernel/module/signing.c`, `arch/x86/kernel/setup.c`) - Fedora kernel configs, `.platform` fallback patch, lockdown-under-SB patch.
- https://patchew.org/linux/20250602132535.897944-1-vkuznets@redhat.com/ - RFC to upstream `.platform` module trust, with maintainer response.
- https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/series - Debian kernel lockdown and db-mok-keyring patches.
- https://salsa.debian.org/kernel-team/linux/-/blob/debian/6.12/trixie/debian/patches/features/all/db-mok-keyring/trust-machine-keyring-by-default.patch - Debian trusts MOK regardless of `MokListTrustedRT`.
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/tree/debian.master/config/annotations - Ubuntu 26.04 kernel config policy.
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/resolute/tree/debian/certs - Ubuntu built-in Livepatch and driver signing certificates.
- https://launchpad.net/ubuntu/+source/linux-restricted-modules - Ubuntu signed NVIDIA module packages.
- https://api.launchpad.net/devel/ubuntu/+archive/primary?ws.op=getPublishedBinaries&binary_name=systemd-boot-efi-amd64-signed&exact_match=true - no signed systemd-boot in the Ubuntu archive.

**Distros, Universal Blue and Bazzite**
- https://lwn.net/Articles/1079808/ - LWN (2026-07-01, secondary, Microsoft author): the expiry has happened, Linux impact.
- https://discourse.ubuntu.com/t/microsoft-uefi-ca-rotation-what-it-means-for-ubuntu-users-and-vendors/82652 - Canonical: Ubuntu plan, fwupd rollout, Q4 2026 requirement.
- https://www.redhat.com/en/blog/expiration-secure-boot-signing-certificates-2026 - Red Hat: dual-signed shims, sbchooser, PCR 7 impact.
- https://wiki.almalinux.org/documentation/secure-boot-2023-certificates - AlmaLinux: shim status, fwupd versions, manual payloads, VM notes.
- https://fedoramagazine.org/expiration-of-microsoft-secure-boot-keys/ - Fedora: F45 dual-signed shim, signing overview.
- https://fedoraproject.org/wiki/Test_Day:2026-01-12_Multi-signed_shim - Fedora multi-signed shim test day.
- https://discussion.fedoraproject.org/t/updating-the-shim-package-in-fedora-44-16-1-8/194569 - Fedora forum (secondary): F44 shim 16.1-5 signed only by 2011.
- https://discussion.fedoraproject.org/t/heads-up-to-helpers-and-secureboot-users-f44-release-might-lead-to-some-secureboot-issues/189647 - Fedora forum (secondary): dual-signature firmware concerns.
- https://blog.einval.com/ - Steve McIntyre (Debian EFI team): CA rollover posts (2026-05-22, 06-05, 06-27).
- https://api.ftp-master.debian.org/madison?package=shim-signed&text=on - Debian shim-signed versions per suite.
- https://api.ftp-master.debian.org/madison?package=systemd-boot-efi-amd64-signed&text=on - Debian signed systemd-boot versions.
- https://github.com/ublue-os/akmods - Universal Blue akmods: README, certs, `fetch-kernel.sh`, `sign-modules.sh`, CI workflow (key secret).
- https://github.com/ublue-os/akmods/pull/215 - ublue dual-signing transition to KSIGN_20240711 (July 2024).
- https://github.com/ublue-os/bazzite/blob/main/system_files/desktop/shared/usr/share/ublue-os/just/96-bazzite-anticheat.just - Bazzite `check-anticheat` (community EAC v2 readiness check).
- https://docs.bazzite.gg/General/Installation_Guide/secure_boot/ - Bazzite Secure Boot / MOK enrollment guide.
- https://github.com/OpenGamingCollective/kernel-packages - OGC kernel build (Fedora config base, `CA_MACHINE_KEYRING` unset, `CONFIG_LSM`).
- https://github.com/OpenGamingCollective/linux - OGC kernel tree (tags v7.3.6-ogc3, feature branches).
- https://www.gamingonlinux.com/2026/01/open-gaming-collective-ogc-formed-to-push-linux-gaming-even-further/page=1/ - OGC formation (secondary).

**Measured boot specifications and tooling**
- https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/ - UAPI.7 Linux TPM PCR registry.
- https://trustedcomputinggroup.org/resource/pc-client-specific-platform-firmware-profile-specification/ - TCG PC Client PFP 1.06 r52, PCR 7 rules.
- https://github.com/tianocore/edk2/blob/master/SecurityPkg/Library/DxeImageVerificationLib/DxeImageVerificationLib.c - EDK2 multi-signature verification and authority measurement.
- https://github.com/systemd/systemd/blob/main/NEWS - systemd 257–263 notes (multi-profile UKI, pcrosseparator, TOFU add-ons).
- https://github.com/systemd/systemd/blob/main/man/systemd-stub.xml - systemd-stub: command-line lock under SB, profiles, PCR 11/12.
- https://github.com/coreos/bootupd/blob/main/README.md - bootupd: shim/GRUB updates on ostree/bootc and safety limits.
- https://github.com/fwupd/fwupd/blob/main/docs/uefi-db.md - fwupd/LVFS `db`/KEK/`dbx` update model.

**Vulnerabilities and incidents**
- https://github.com/fwupd/fwupd-efi/security/advisories/GHSA-6w3p-4pq7-j3mp - fwupd-efi SB bypass (2026-10-26).
- https://kb.cert.org/vuls/id/616257 - CERT: vulnerable Microsoft-signed legacy shims revoked in `dbx` (June 2026).
- https://infosecurity-magazine.com/news/uefi-shims-secure-boot-bypass - ESET findings, CVE IDs, June 2026 `dbx` (secondary).
- https://www.openwall.com/lists/oss-security/2026/09/13/5 - GRUB 2.14 serial-MMIO lockdown bypass (CVE-2026-97876).
- https://openwall.com/lists/oss-security/2026/08/18/1 - "fallback.efi/SBAT chain" report judged not security-relevant.
- https://www.theregister.com/2024/08/21/microsoft_patch_dual_boot/ - August 2024 Windows SBAT update broke dual boot (secondary).
