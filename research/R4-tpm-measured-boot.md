# R4 - TPM 2.0 and measured boot on Linux (implementation depth)

- Project: TGOS ("Trusted Gaming OS") requirements research
- Topic id: R4
- Date: 2026-12-01 (all sources accessed 2026-12-01)
- Anchor: Epic, "Awesome Gaming on Linux Without Cheating", 2026-10-14 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2))
- Labels used: **Primary** = specification, vendor/maintainer documentation or source code; **Secondary** = news, blog or third-party wiki; **Unverified** = could not be confirmed against a primary source in this session (the shared web-search budget ran out part-way through; see Risks and unknowns); **Inference** = my own reasoning from cited facts.
- Notes on retrieval: trustedcomputinggroup.org refuses scripted clients (HTTP 403), so the two TCG PDFs below were read from Wayback Machine copies of the canonical TCG URLs; src.fedoraproject.org sits behind a bot wall, so Fedora packaging was cross-checked through the CentOS Stream copy of the same spec files (labelled where used).

---

## Summary

1. EAC Linux v2 requires "TPM 2.0 ... enabled in the BIOS" (req. 2) and that boot "measurements ... be present" (req. 4), and Epic describes the design as "secure boot with attestation" ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)). Epic has **not** published the attestation protocol: which PCRs/banks are quoted, which EK CAs are trusted, or whether discrete TPMs are accepted. Everything below about verifier behaviour is therefore engineering guidance, not a description of Epic's server.
2. A distro that already shipped an EAC v2 path (CachyOS, wiki updated 2026-11-26) says its self-check reads "which certificates the firmware used to verify the boot (from the TPM event log)" and that EAC "checks the kernel command line for the required options" ([CachyOS wiki](https://wiki.cachyos.org/configuration/easy_anti_cheat/), distro doc; Secondary for EAC's own logic). In TPM terms that means PCR 7 `EV_EFI_VARIABLE_AUTHORITY` events plus a measured kernel command line (GRUB PCR 8, systemd-boot PCR 12, kernel EFI stub PCR 9).
3. The firmware side is fixed by the TCG PC Client Platform Firmware Profile (PFP) v1.06 r52 (2023-12-04, still the latest listed): PCR 0-7 semantics, the crypto-agile log ("Spec ID Event03" header + `TCG_PCR_EVENT2` records), separators `00000000h`/`FFFFFFFFh` (`00000001h` = error), PCR 7 order SecureBoot, PK, KEK, db, dbx, separator, then one `EV_EFI_VARIABLE_AUTHORITY` per db entry **the first time it is used** ([PFP](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)).
4. Linux-side measurers and their exact formats are now well documented in source: shim (PCR 4 images, PCR 7 authorities/SbatLevel/MokSBState, PCR 14 MOK lists), GRUB `tpm` module (PCR 8 `grub_cmd: ` / `kernel_cmdline: ` / `module_cmdline: ` strings, PCR 9 files; `EV_IPL`; digest excludes the prefix), systemd-boot/stub (PCR 1, 5, 11, 12, 13), and the kernel EFI stub (PCR 9 `EV_EVENT_TAG` for initrd since 5.17 and LoadOptions since 6.1). Signed GRUB images in Ubuntu and (via the shared Fedora/CentOS spec) Fedora include the `tpm` module; Bazzite reuses Fedora's GRUB.
5. Pitfall for any verifier: on UKI (systemd-stub) boots, systemd 262's `systemd-pcrosseparator.service` extends `os-separator` into PCRs 0-7, 9 and 12-14 after boot and records it only in `/run/log/systemd/tpm2-measure.log`, not in the firmware log ([systemd-pcrphase(8)](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrphase.service.html)). A verifier that replays only `/sys/kernel/security/tpm0/binary_bios_measurements` will see PCR 0-7 mismatches on such systems.
6. Quotes: `TPMS_ATTEST` = magic `0xFF544347`, type `TPM_ST_ATTEST_QUOTE` (`0x8018`), qualifiedSigner, extraData (nonce), clockInfo (clock, resetCount, restartCount, safe), firmwareVersion, `TPMS_QUOTE_INFO` {pcrSelect, pcrDigest}. Only restricted signing keys guarantee the signed blob was TPM-generated; resetCount/restartCount/firmwareVersion are obfuscated unless the AK is in the endorsement or platform hierarchy ([TPM 2.0 Part 1 r1.83](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf); [tpm2-tss types](https://github.com/tpm2-software/tpm2-tss/blob/master/include/tss2/tss2_tpm2_types.h)).
7. EK provenance: dTPMs (Infineon, Nuvoton, STMicro) normally carry EK certificates in NV (`0x01C00002` RSA-2048, `0x01C0000A` ECC P-256, high range `0x01C00012`-`0x01C0001E`, chain `0x01C00100`-`0x01C001FF`); Intel PTT and AMD fTPM certificates are often fetched online (`ekop.intel.com/ekcertservice/`, `ftpm.amd.com/pki/aia/`) ([tpm2_getekcertificate source](https://github.com/tpm2-software/tpm2-tools/blob/master/tools/tpm2_getekcertificate.c); [tpm2-tss FAPI](https://github.com/tpm2-software/tpm2-tss/blob/master/src/tss2-fapi/api/Fapi_Provision.c)). swtpm EK certs chain to a host-generated `CN=swtpm-localca-rootca` and must never be trusted.
8. The hard limit is physical: an EK certificate proves "some genuine TPM signed this", not "the TPM in the machine running the game". Matthew Garrett (2026-10-15) outlines two cheap bypasses for EAC v2: resetting a plug-in dTPM via its reset pin and replaying a good log, or attaching a genuine external TPM through a ~$20 USB-to-SPI bridge ([mjg59](https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/), expert blog, not a published exploit). Add the cuckoo/relay problem ([Parno 2008](https://www.usenix.org/legacy/event/hotsec08/tech/full_papers/parno/parno.pdf)), AMD fTPM full-state extraction (faulTPM, Zen 1-3), TPM-Fail (ECDSA timing), ROCA (Infineon RSA keygen), S3 PCR reset (CVE-2018-6622), and reference-implementation CVEs (CVE-2023-1017/1018, CVE-2025-2884). TGOS cannot fix these; it can make honest machines easy to verify and surface TPM type and firmware level.
9. For TGOS this implies: a dedicated, deterministic "protected-game" boot entry; full measurement coverage (shim + GRUB with `tpm` module, or systemd-boot + UKI); no unlogged PCR extends; MokList limited to well-known keys; SHA-256 bank enabled; a local preflight tool that replays the log exactly the way a verifier would; published reference values for TGOS boot artifacts; and getting the TGOS signing key onto Epic's well-known list (publisher_authorization) or shipping under an already-listed key.

---

## Findings

### F1. What EAC Linux v2 asks for here, and what is known about how it checks

- **Epic's text (Primary).** Req. 2: TPM 2.0 "support and that it is enabled in the BIOS"; PCRs enable "a tamper-resistant boot log to be produced and verified" so anti-cheat can "know what code ran at boot without running at boot itself". Req. 4: measurements must be present; "systemd-boot and GRUB typically perform these measurements automatically by default". Epic says it will use "signed kernel, signed kernel modules, and secure boot with attestation", "measured boot, the kernel lockdown LSM, and IOMMU", plus eBPF; no kernel module; a systemd service started only while a protected game runs; a separate boot entry is acceptable; every enrolled MOK must be well-known; custom keys belong in db ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
- **Not published by Epic:** PCR selection, hash bank, the verifier's EK/AK trust model (EK certificate chains? online Intel/AMD retrieval?), fTPM vs dTPM policy, handling of userspace PCR extends, whether PCR 4 hashes or only PCR 7 signers are checked, and the freshness model (one quote per launch, or periodic).
- **What a shipping distro's tooling implies (Secondary for EAC).** CachyOS ships `linux-cachyos-eac`, a CachyOS-signed systemd-boot and a "CachyOS EAC CA" for db; its `eac-status` checks Secure Boot/Setup Mode, the TPM, the enrolled CA, signatures, the kernel command line, lockdown, module signatures, kexec, the IOMMU and "which certificates the firmware used to verify the boot (from the TPM event log)". It ignores a Microsoft certificate in that log ("used for GPU firmware") but warns on any other, e.g. the user's own db key. The EAC options it appends are `lockdown=integrity lsm=landlock,lockdown,yama,integrity,bpf iommu.passthrough=0 intel_iommu=on module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1`. It notes Limine does not measure, GRUB must be rebuilt "with the tpm module", and MSI boards' default Secure Boot policy ("Image Execution Policy") starts boot files without verification, so no authority is recorded ([CachyOS wiki](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
- **Expert reading (Secondary).** Garrett describes EAC v2 as remote attestation: the TPM produces "a signed copy of the boot measurements", a server checks that it "came from a real TPM" via the EK certificate and vendor CA, then checks Secure Boot state and keys ([mjg59](https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/)). This matches the anchor's wording but is not confirmed by Epic.

### F2. TCG PC Client PFP: PCR 0-7, event types and ordering

#### F2.1 Specification status
- PFP "Level 00 Version 1.06 Revision 52, Family 2.0, December 4, 2023, PUBLISHED" ([PFP PDF](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf), read via a Wayback copy). A search of the TCG site on 2026-12-01 found no later PFP revision, though the separate Platform TPM Profile (PTP) has a v1.07 RC1 (Dec 2025) and an errata for PTP 1.07 dated 2026-08-27 ([TCG PFP page](https://trustedcomputinggroup.org/resource/pc-client-specific-platform-firmware-profile-specification/); search-index result, Unverified beyond listing).
- TPM 2.0 Library: the TCG library page lists "Version 185 - March 2026" as latest (search-index result, Unverified; [TCG TPM Library](https://trustedcomputinggroup.org/resource/tpm-library-specification/)). Structure details below come from Part 1 rev 1.83 (2024-01-25) and the tpm2-tss master headers; `TPMS_ATTEST` and credential protection have been stable across these revisions.

#### F2.2 PCR usage (PFP Table 1, plus OS conventions)
| PCR | PFP usage | Notes |
|---|---|---|
| 0 | SRTM, BIOS, host platform extensions, embedded option ROMs and PI drivers | H-CRTM events land here; changes on firmware updates |
| 1 | Host platform configuration | Boot#### / BootOrder (`EV_EFI_VARIABLE_BOOT2`), handoff tables (SMBIOS/ACPI); may contain serial/model numbers ([UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/)) |
| 2 | UEFI driver and application code | option ROMs of pluggable hardware; SPDM firmware blobs |
| 3 | UEFI driver and application configuration and data | SPDM firmware config |
| 4 | UEFI boot manager code and boot attempts | first OS loader (shim / systemd-boot / UKI); `EV_EFI_ACTION` boot-attempt strings |
| 5 | Boot manager configuration and data, GPT | `EV_EFI_GPT_EVENT2`, Exit Boot Services actions |
| 6 | Host platform manufacturer specific | |
| 7 | Secure Boot policy | SecureBoot/PK/KEK/db/dbx, authorities, "UEFI Debug Mode" |
| 8-15 | Defined for use by the static OS | Linux conventions in F4 |
| 16 | Debug | resettable from any locality; "should not be recorded in the event log" |
| 23 | Application support | resettable; not preserved across S3 |

PFP states "PCR[0-15] ... are resettable only upon Host Platform Reset" and that PCR indexes not in Table 1 are not allowed ([PFP §3.3.4](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)). Garrett's dTPM reset attack (F10.1) works precisely because a reset of the TPM alone, without a platform reset, also clears these PCRs.

#### F2.3 Event types (PFP Table 27; values cross-checked against [EDK2 UefiTcgPlatform.h](https://github.com/tianocore/edk2/blob/master/MdePkg/Include/IndustryStandard/UefiTcgPlatform.h))
| Value | Name | Use / digest semantics |
|---|---|---|
| 0x00000000 | EV_PREBOOT_CERT | reserved |
| 0x00000001 | EV_POST_CODE | PCR 0; deprecated as of PFP 1.06 |
| 0x00000002 | EV_UNUSED | must not be used |
| 0x00000003 | EV_NO_ACTION | never extended; digests all zero; Spec ID event, StartupLocality, SP800-155 RIM event, NV-extend records |
| 0x00000004 | EV_SEPARATOR | PCR 0-7; 4-byte data `00000000h` or `FFFFFFFFh`; `00000001h` signals an error |
| 0x00000005 | EV_ACTION | ASCII action strings, e.g. "Calling Ready to Boot", "Returned Ready to Boot" (PCR 4) |
| 0x00000006 | EV_EVENT_TAG | for OS/software use (`TCG_PCClientTaggedEvent`); used by the Linux EFI stub and systemd |
| 0x00000007 / 0x00000008 | EV_S_CRTM_CONTENTS / EV_S_CRTM_VERSION | PCR 0 |
| 0x00000009 | EV_CPU_MICROCODE | |
| 0x0000000A | EV_PLATFORM_CONFIG_FLAGS | |
| 0x0000000B | EV_TABLE_OF_DEVICES | PCR 1 |
| 0x0000000C | EV_COMPACT_HASH | PCR 6 (deprecated for PCR 4) |
| 0x0000000D | EV_IPL | deprecated for platform firmware; "may be used by Boot Manager Code"; used by GRUB, shim (PCR 14) and systemd |
| 0x0000000E | EV_IPL_PARTITION_DATA | deprecated |
| 0x0000000F-0x00000011 | EV_NONHOST_CODE / _CONFIG / _INFO | non-host platforms |
| 0x00000012 | EV_OMIT_BOOT_DEVICE_EVENTS | PCR 4 |
| 0x00000013 | EV_POST_CODE2 | PCR 0 |
| 0x80000001 | EV_EFI_VARIABLE_DRIVER_CONFIG | PCR 1/3/5/7; digest = hash of the whole `UEFI_VARIABLE_DATA` |
| 0x80000002 | EV_EFI_VARIABLE_BOOT | deprecated since 1.05; digest = hash of VariableData only (not the structure) |
| 0x80000003 | EV_EFI_BOOT_SERVICES_APPLICATION | PCR 2/4; digest = PE/COFF (Authenticode) image hash; data = `UEFI_IMAGE_LOAD_EVENT` |
| 0x80000004 / 0x80000005 | EV_EFI_BOOT_SERVICES_DRIVER / EV_EFI_RUNTIME_SERVICES_DRIVER | PCR 0/2 |
| 0x80000006 | EV_EFI_GPT_EVENT | PCR 5; SHOULD NOT be used (instance data) |
| 0x80000007 | EV_EFI_ACTION | strings below; digest = hash of the string (no quotes, no NUL) |
| 0x80000008 / 0x8000000A | EV_EFI_PLATFORM_FIRMWARE_BLOB / _BLOB2 | PCR 0 |
| 0x80000009 / 0x8000000B | EV_EFI_HANDOFF_TABLES / _TABLES2 | PCR 1 |
| 0x8000000C | EV_EFI_VARIABLE_BOOT2 | PCR 1; digest = hash of the whole `UEFI_VARIABLE_DATA` |
| 0x8000000D | EV_EFI_GPT_EVENT2 | PCR 5; DiskGUID and UniquePartitionGUID zeroed |
| 0x80000010 | EV_EFI_HCRTM_EVENT | PCR 0; data "HCRTM" |
| 0x800000E0 | EV_EFI_VARIABLE_AUTHORITY | PCR 7 only; digest = hash of the event (`UEFI_VARIABLE_DATA`) |
| 0x800000E1 / 0x800000E2 | EV_EFI_SPDM_FIRMWARE_BLOB / _CONFIG | PCR 0,2 / PCR 1,3 (SPDM device measurements, new in 1.06) |
| 0x800000E3 / 0x800000E4 | EV_EFI_SPDM_DEVICE_POLICY / _AUTHORITY | PCR 7 |

Pitfall: PFP 1.06 says `EV_EFI_VARIABLE_AUTHORITY` was "modified from PFP 1.05 to align with the EDKII reference code"; 1.05 had said the digest covers only the `EFI_SIGNATURE_DATA`. Verifiers should accept the 1.06/EDK2 form and treat any mismatch as an error to investigate, not silently ignore ([PFP Table 27](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)).

#### F2.4 Mandatory firmware events a verifier can rely on
- **Separators.** Before the first Ready-to-Boot, firmware extends the digest of `00000000h` or `FFFFFFFFh` into PCR 0-7 and logs `EV_SEPARATOR` (event data size 4); on a measurement error it extends `00000001h`. If the TPM is "hidden", firmware still caps PCR 0-7 but "SHALL NOT place an event in the event log" ([PFP §3.3.4.5-3.3.4.8](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)).
- **PCR 4 sequence.** For each boot attempt: `EV_EFI_ACTION` "Calling EFI Application from Boot Option" (unless `EV_OMIT_BOOT_DEVICE_EVENTS`), "Booting to <Boot####> Option", the PCR 0-7 separator, then `EV_EFI_BOOT_SERVICES_APPLICATION` for the loader; on failure "Returning from EFI Application from Boot Option". PFP warns that "verifiers should not disregard code that executed from failed boot attempts" because earlier code could have forged later events ([PFP §3.3.4.5](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)).
- **PCR 5.** GPT via `EV_EFI_GPT_EVENT2`; `EV_EFI_ACTION` "Exit Boot Services Invocation", then "Exit Boot Services Returned with Success" (or "...with Failure").
- **PCR 1.** BootOrder and Boot#### variables via `EV_EFI_VARIABLE_BOOT2` (digest over the full structure). The deprecated `EV_EFI_VARIABLE_BOOT` hashes only the variable data, so the two event types need different replay code.
- **PCR 7 (Secure Boot policy).** In order: SecureBoot, PK, KEK, db, dbx, dbt (if present and not empty), dbr (UEFI >= 2.5, if present), and AuditMode + DeployedMode when DeployedMode is not enabled, each as `EV_EFI_VARIABLE_DRIVER_CONFIG` with `UEFI_VARIABLE_DATA` (UnicodeNameLength counts CHAR16, no NUL; absent variables are measured with length 0). Then the separator. Then, at image load, the db entry that validated each UEFI driver or boot application is measured as `EV_EFI_VARIABLE_AUTHORITY` (VariableName = image security database GUID, UnicodeName "db", VariableData = the `EFI_SIGNATURE_DATA`) **only if it has not already been measured**: "If it has been measured previously, it MUST NOT be measured again." Authority events are not required when SecureBoot = 0, and images that fail verification need not be measured. A firmware debugger requires `EV_EFI_ACTION` "UEFI Debug Mode" in PCR 7 ([PFP §3.3.4.8](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)).
  - Consequences: (a) PCR 7 tells a verifier *which authorities* were used, not *which* or *how many* binaries each one authorized. (b) Option ROMs and drivers are verified before the separator, boot loaders after it. go-attestation keeps these apart (`PreSeparatorAuthority` vs `PostSeparatorAuthority`) and rejects "UEFI Debug Mode", duplicate separators, variables after the separator and Secure Boot = 1 without authority events ([go-attestation secureboot.go](https://github.com/google/go-attestation/blob/master/attest/secureboot.go)). (c) The CachyOS note that a Microsoft certificate appears "for GPU firmware" fits a GPU option ROM authority event recorded before the separator.

#### F2.5 PE/COFF images
Images are measured "prior to the application of any fix-ups or relocations" using the Authenticode section rules; the event data is `UEFI_IMAGE_LOAD_EVENT { ImageLocationInMemory, ImageLengthInMemory, ImageLinkTimeAddress, LengthOfDevicePath, DevicePath[] }`, and firmware zeroes location fields it cannot keep consistent across boots ([PFP §3.3.3.1, §10.2.3](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)). Verifiers should allowlist or denylist on the **digest**, never on device paths.

#### F2.6 H-CRTM and StartupLocality
If `TPM2_Startup` came from locality 3, or an H-CRTM sequence (`_TPM_Hash_Start/Data/End`, locality 4) occurred, firmware SHALL log one `EV_NO_ACTION` StartupLocality event (`"StartupLocality\0"` + 1 byte: 0, 3 or 4) before any PCR 0 extend. PCR 0 then starts at `00..00 || locality` rather than all zeros ([PFP §10.4.5.3](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf); replay logic in [go-attestation eventlog.go](https://github.com/google/go-attestation/blob/master/attest/eventlog.go)). PFP reserves locality 4 to trusted hardware, which the host platform must protect ([PFP §3.3.5](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)). Inference: a log claiming StartupLocality 3/4 is harder to replay from OS software after a runtime TPM reset, because ordinary software cannot issue locality 3/4 cycles through the chipset. It does not stop an attacker who owns the SPI bus or uses an external TPM.

### F3. Crypto-agile event log format

```
First record (SHA-1 legacy format, so non-TPM2 parsers can skip it):
  TCG_PCClientPCREvent { UINT32 pcrIndex = 0; UINT32 eventType = EV_NO_ACTION (3);
                         BYTE digest[20] = zeros; UINT32 eventDataSize; BYTE event[] = TCG_EfiSpecIDEvent }
  TCG_EfiSpecIDEvent  { BYTE  Signature[16] = "Spec ID Event03\0";
                        UINT32 platformClass;            // ACPI client/server class
                        UINT8  familyVersionMinor = 0; UINT8 familyVersionMajor = 2;
                        UINT8  specRevision;             // 106 for PFP 1.06, 105 for 1.05 (older firmware: errata 0/2)
                        UINT8  uintnSize;                // 1 = UINT32, 2 = UINT64
                        UINT32 numberOfAlgorithms;       // >= 1
                        { UINT16 algorithmId; UINT16 digestSize; } digestSizes[numberOfAlgorithms];
                        UINT8  vendorInfoSize; BYTE vendorInfo[] }   // vendorInfo must not be platform-unique
All further records:
  TCG_PCR_EVENT2 { UINT32 pcrIndex; UINT32 eventType;
                   TPML_DIGEST_VALUES { UINT32 count; TPMT_HA { UINT16 hashAlg; BYTE digest[size] } [count] };
                   UINT32 eventSize; BYTE event[eventSize] }
```

Rules ([PFP §10.1-10.4.5.1](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)):
- Every `TCG_PCR_EVENT2` carries one digest per algorithm listed in the Spec ID event. That includes `EV_NO_ACTION`, whose digests are all zero. Digest sizes come from the Spec ID table, so unknown algorithms can still be skipped.
- The Spec ID event SHALL list an algorithm for every allocated PCR bank, and MAY list algorithms that are not allocated (predictive logs).
- No padding between records; all integers little-endian (TPM command marshalling is big-endian, so the two orders mix in practice); recommended parser cap on `eventSize`: 1 MB.
- Firmware also keeps an `EFI_TCG2_FINAL_EVENTS_TABLE` for events logged after `GetEventLog()` (see F6).
- Example header with SHA-1 + SHA-256 banks (PFP Table 9): pcrIndex 0, eventType 3, 20 zero bytes, eventSize 0x25, then `"Spec ID Event03\0"`, platformClass 0, 0x00, 0x02, specRevision, uintnSize 0x02, count 2, {0x0004, 20}, {0x000B, 32}, vendorInfoSize 0.

`UEFI_VARIABLE_DATA` = `{ GUID VariableName; UINT64 UnicodeNameLength /*CHAR16 count*/; UINT64 VariableDataLength; CHAR16 UnicodeName[] /*no NUL*/; BYTE VariableData[] }` ([PFP §10.2.6](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)).

### F4. Linux PCR registry (UAPI.7) for PCR 8-15

UAPI.7 is "informational": it lists common usage and warns that "co-opting PCR usage will likely create problems" ([UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/)). Current content:

| PCR | Linux users (component, log) |
|---|---|
| 0-7 | firmware (UEFI log); `systemd-pcrosseparator.service` extends `os-separator` into 0-7 (systemd log); systemd-stub measures SMBIOS types 1, 2, 11 into PCR 1; systemd-boot measures `loader.conf` into PCR 5; shim extends PCR 4 (images) and PCR 7 (non-MOK certs, SBAT) |
| 8 | GRUB: commands and kernel command line (UEFI log) |
| 9 | GRUB: all files read, including the kernel; Linux kernel: initrds passed via LOAD_FILE2 (UEFI log); systemd-tpm2-setup: NvPCR anchor/initial state, systemd-pcrnvdone separator (systemd log) |
| 10 | IMA (IMA log) |
| 11 | systemd-stub: UKI components (UEFI log; EFI var `StubPcrKernelImage`); systemd-pcrphase: boot-phase strings (systemd log) |
| 12 | systemd-stub: command line, credentials, confext/initrd/ucode/devicetree add-ons (`StubPcrKernelParameters`); systemd-boot: command line |
| 13 | systemd-stub: sysext images for the initrd (`StubPcrInitRDSysExts`) |
| 14 | shim: MOK certificates and hashes |
| 15 | systemd-cryptsetup volume key, systemd-pcrmachine (machine-id), systemd-pcrfs (root and /var identity) |

systemd additionally implements "NvPCRs" (NV indexes of type `TPM2_NT_EXTEND`, default base `0x01d10200`), anchors each NvPCR's name into PCR 9, and allows the first write only from the initrd via a PCR 11-bound policy ([systemd TPM2_PCR_MEASUREMENTS](https://systemd.io/TPM2_PCR_MEASUREMENTS/)). A UAPI.19 "Linux TPM NV Index Registry" now exists alongside UAPI.7 ([UAPI.7 page navigation](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/)).

### F5. Who measures what on Linux

#### F5.1 shim (current upstream `main`; latest release 16.1, 2025-08-13)
Sources: [README.tpm](https://github.com/rhboot/shim/blob/main/README.tpm), [tpm.c](https://github.com/rhboot/shim/blob/main/tpm.c), [mok.c](https://github.com/rhboot/shim/blob/main/mok.c), [verify.c](https://github.com/rhboot/shim/blob/main/verify.c), [pe.c](https://github.com/rhboot/shim/blob/main/pe.c), [releases](https://github.com/rhboot/shim/releases).
- **PCR 4:** every image shim loads, and every buffer passed to `shim_lock->Verify`, is logged as `EV_EFI_BOOT_SERVICES_APPLICATION` (`tpm_log_pe(..., 4)`). For Verify calls the event has no device path and ImageLinkTimeAddress 0. On TPM 2.0 shim calls `HashLogExtendEvent` with `PE_COFF_IMAGE`, so firmware computes the Authenticode hash. **If that call fails, shim retries without the flag, i.e. a flat hash of the bytes.** `EFI_VOLUME_FULL` (log full) only produces a warning, which leaves the PCR extended but the log incomplete.
- **PCR 7:** `EV_EFI_VARIABLE_AUTHORITY` events in UEFI_VARIABLE_DATA form for whichever certificate verified an image: "db" (EFI image security DB GUID), "vendor_db", "MokListRT" (SHIM_LOCK GUID `605dab50-e046-4300-abb6-3dd810dd8b23`), and "Shim" for the built-in vendor or build certificate. For db/MokListRT/vendor_db the VariableData is an `EFI_SIGNATURE_DATA` (owner GUID + DER); for "Shim" it is the bare DER certificate. Denylist hits are logged as "dbx"/"MokListX". Duplicates are suppressed per boot (`tpm_data_measured`). `MokSBState` (if set) and `SbatLevel` are also measured into PCR 7 as authority-format events.
- **PCR 14:** `MokList`, `MokListX`, `MokSBState`, `MokListTrusted`, `MokPolicy` are logged as `EV_IPL`, with event data equal to the ASCII variable name (NUL-terminated) and the digest computed over the **full mirrored data**. For MokList that is the EFI_SIGNATURE_LIST array built from shim's vendor addend (vendor_cert/vendor_db), the build cert, the user cert and the stored MokList. The contents therefore are **not** in the log; a verifier must get them from the OS (the kernel exposes the mirrored tables read-only under `/sys/firmware/efi/mok-variables/`, [mokvar-table.c](https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/mokvar-table.c)) and check that their hash matches the PCR 14 event digest.
- **shim 16 loader protocol.** When a second-stage loader uses shim's `LoadImage`, shim always checks denylists (DBX, MOKX, SBAT). PE payloads already authenticated as a section of another PE (e.g. a UKI's `.linux`) skip the allowlist check and the PCR 4 measurement; others are verified against DB/MOK and measured into PCR 4 ([systemd src/boot/linux.c comment](https://github.com/systemd/systemd/blob/main/src/boot/linux.c)).
- Parser pitfall: shim versions without commit 8a27a48 wrote one extra byte into authority events, which breaks digest checks. go-attestation retries without the last byte ([go-attestation secureboot.go](https://github.com/google/go-attestation/blob/master/attest/secureboot.go)).
- Upstream `main` keeps moving (e.g. 2026-10-27 "sbat: bump for September 2026 Grub CVE"), so PCR 7 `SbatLevel` content changes over time ([shim commits](https://github.com/rhboot/shim/commits/main)).

#### F5.2 GRUB (upstream 2.14 released 2026-01-14; Fedora fork; Ubuntu)
Sources: upstream [commands/tpm.c](https://git.savannah.gnu.org/cgit/grub.git/tree/grub-core/commands/tpm.c); Fedora fork [rhboot/grub2 fedora-46](https://github.com/rhboot/grub2/tree/fedora-46) (`commands/efi/tpm.c`, `include/grub/tpm.h`, `lib/cmdline.c`, `loader/efi/linux.c`, `util/grub-mkimage.c`); [GNU ftp listing](https://ftp.gnu.org/gnu/grub/).
- The `tpm` module registers a file **verifier**. `GRUB_STRING_PCR = 8`, `GRUB_BINARY_PCR = 9`. Every file opened through the verifier framework (config, modules loaded from disk, fonts, kernel, initrd) is measured into PCR 9 with the file name as description. Upstream skips loopback images.
- Strings: `grub_tpm_verify_string()` builds `description = prefix + str` with prefixes `"kernel_cmdline: "`, `"module_cmdline: "`, `"grub_cmd: "`, but measures `str` **without the prefix** (`grub_tpm_measure(str, strlen(str), 8, description)`).
- Log format (EFI TPM2 path): `EventType = EV_IPL (0x0D)`, event data = the description **including a trailing NUL** (`strlen + 1`); digest = hash of the measured buffer (no NUL). The `linux` command builds `"BOOT_IMAGE=" + args` and calls the verifier on the part after the `BOOT_IMAGE=` prefix (`grub_create_loader_cmdline(argc, argv, buf + sizeof(LINUX_IMAGE) - 1, ...)`). So `/proc/cmdline` = `BOOT_IMAGE=` + the measured string.
- Errors are non-fatal unless TPM failures are configured fatal (`grub_is_tpm_fail_fatal`).
- **Fedora:** the shared Fedora/CentOS `grub.macros` puts `tpm` into `platform_modules` for x86_64, aarch64 and ppc64le, which are compiled into the EFI image ([CentOS Stream c10s grub.macros](https://gitlab.com/redhat/centos-stream/rpms/grub2/-/blob/c10s/grub.macros); the file carries `%if 0%{?fedora}` branches; Fedora's own dist-git copy was not reachable, so "Fedora includes `tpm`" is a high-confidence inference). Fedora's fork adds `grub-mkimage/grub-install --disable-tpm-string-pcr`, which embeds a marker that turns off PCR 8 string measurements. It exists for the separate F45 `grub-cc` package for confidential-computing VMs, not the default GRUB ([Fedora change](https://fedoraproject.org/wiki/Changes/Grub2LightForConfidentialComputing); [grub-mkimage.c](https://github.com/rhboot/grub2/blob/fedora-46/util/grub-mkimage.c)). Fedora's x86_64 `linux` module contains both the EFI-handover loader (`loader/i386/efi/linux.c`) and a LoadImage/StartImage loader (`loader/efi/linux.c`, which converts the command line to UTF-16 LoadOptions and is tried when shim_lock is enabled). Which one runs decides whether the kernel also appears in PCR 4 (via shim's LoadImage) and whether the kernel stub measures LoadOptions into PCR 9 ([Makefile.core.def](https://github.com/rhboot/grub2/blob/fedora-46/grub-core/Makefile.core.def); runtime path Unverified on hardware).
- **Ubuntu:** `debian/build-efi-images` lists `tpm` (and `peimage`) in `CD_MODULES`, which also feed `GRUB_MODULES` for the signed images ([Ubuntu grub git](https://git.launchpad.net/~ubuntu-core-dev/grub/+git/ubuntu/tree/debian/build-efi-images)).
- **Bazzite:** uses "Fedora's installation of GRUB" and asks users to enroll its Secure Boot key as a MOK (`mokutil --import secure_boot.der`, password `universalblue`). The key is a self-signed `O=Universal Blue, OU=kernel signing, CN=ublue kernel` (valid 2024-07-11 to 2124-06-17, SHA-256 fingerprint `4E:5C:68:47:...:DD:9E:70:D1`) ([Bazzite README](https://github.com/ublue-os/bazzite/blob/main/README.md); [secure_boot.der](https://github.com/ublue-os/bazzite/blob/main/secure_boot.der)). Inference: on Bazzite the kernel authority shows up in PCR 7 as a shim "MokListRT" event with this certificate, and PCR 14 "MokList" includes it.

#### F5.3 systemd-boot (systemd 262)
([systemd TPM2_PCR_MEASUREMENTS](https://systemd.io/TPM2_PCR_MEASUREMENTS/); [src/boot/boot.c](https://github.com/systemd/systemd/blob/main/src/boot/boot.c))
- PCR 1: SMBIOS type 1 (wake-up type zeroed), type 2 and type 11 as `EV_EVENT_TAG` (tags `0xd5cb7cbc`, `0xe0d47bc8`, `0xc0b3bd23`; descriptions `smbios:type1/2/11` in UTF-16). It is done once per boot by systemd-boot or systemd-stub, and `LoaderPcrSMBIOS` records it.
- PCR 5: `loader/loader.conf` content as `EV_EVENT_TAG` `0xf5bc582a`.
- PCR 12: an explicitly specified command line (Type #1 entries, edits) as `EV_IPL`; description and hashed data are the UTF-16 string without trailing NUL.
- Entries are started with `shim_load_image()`, i.e. UEFI `LoadImage` (through shim when present), so firmware or shim measures the kernel/UKI PE into PCR 4 and records its authority in PCR 7. LoadOptions are then set, so the kernel EFI stub additionally measures them into PCR 9 (F5.5).

#### F5.4 systemd-stub (UKI)
- PCR 11: for each UKI-defined PE section in canonical order, two `EV_IPL` records: section name (hash over ASCII name **including** NUL, description UTF-16), then section contents. `.cmdline` is therefore covered in PCR 11.
- PCR 12: up to three command-line measurements (passed cmdline; combined cmdline add-ons; SMBIOS cmdline) as `EV_IPL` UTF-16; `EV_EVENT_TAG` for DeviceTree (`0x6c46f751`), initrd (`0x49dffe0f`) and ucode (`0xdac08e1a`) add-ons; `EV_IPL` "Credentials initrd" and "Global credentials initrd".
- PCR 13: `EV_IPL` "System extension initrd".
- systemd states that future firmware-mode measurements will use `EV_EVENT_TAG`, while existing `EV_IPL` ones stay as they are ([systemd TPM2_PCR_MEASUREMENTS](https://systemd.io/TPM2_PCR_MEASUREMENTS/)).

#### F5.5 Linux kernel EFI stub
([efi-stub-helper.c](https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/efi-stub-helper.c), [efistub.h](https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/efistub.h))
- Initrd: measured into PCR 9 as `EV_EVENT_TAG`, `TCG_PCClientTaggedEvent{ id = 0x8F3B22EC, data = "Linux initrd\0" }`, digest = initrd bytes. Added in commit f046fff8 (first in v5.17). Current code measures any loaded initrd, whether from the LOAD_FILE2 device path or `initrd=`.
- LoadOptions: measured into PCR 9 as `EV_EVENT_TAG` id `0x8F3B22ED`, data `"LOADED_IMAGE::LoadOptions\0"`, digest over the raw LoadOptions buffer (normally UTF-16), whenever LoadOptions size > 0. Added in commit 71c7adc9 (first in v6.1). Release membership was checked with GitHub compare against v6.0/v6.1 and v5.16/v5.17.
- The LoadOptions measurement sits in `efi_convert_cmdline()`, which runs when the kernel is entered as a PE image. Inference: a legacy x86 EFI-handover entry (GRUB `linuxefi` style) does not produce it.
- On confidential VMs without a TPM the same events go to the CC measurement protocol (RTMRs).

#### F5.6 systemd userspace measurements (systemd 262)
- `systemd-pcrphase*.service` extends `enter-initrd`, `leave-initrd`, `sysinit`, `ready`, `shutdown`, `final` into PCR 11. `systemd-pcrmachine` (`machine-id:<id>`) and `systemd-pcrfs*` (`file-system:...`) extend PCR 15. `systemd-pcrosseparator` extends the word `os-separator` into PCRs 0-7, 9, 12-14. `systemd-pcrnvdone` adds a PCR 9 separator; `systemd-pcrproduct` and `systemd-pcrlogin@` write NvPCRs. These services "require systemd-stub ... They execute no operation when the stub has not been used" ([systemd-pcrphase(8), systemd 262](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrphase.service.html)).
- The log is `/run/log/systemd/tpm2-measure.log`, a JSON-SEQ stream "close to" TCG CEL-JSON without `recnum`. Measurements take a `LOCK_EX` flock, and consumers "should acquire a LOCK_SH lock" while taking a quote so the PCRs and the log snapshot stay consistent (same page).
- Consequence: on GRUB-booted Fedora, Bazzite and Ubuntu none of these userspace extends happen by default. On a UKI-booted TGOS they do, so a verifier must accept the CEL log in addition to the firmware log.

#### F5.7 Where the kernel command line shows up
| Path | PCR | Event | Hashed bytes | Description in log |
|---|---|---|---|---|
| GRUB `linux` | 8 | EV_IPL | ASCII command line after `BOOT_IMAGE=`, no NUL | `kernel_cmdline: <same text>\0` |
| GRUB commands | 8 | EV_IPL | ASCII command text | `grub_cmd: <text>\0` |
| systemd-boot Type #1 / edited | 12 | EV_IPL | UTF-16, no trailing NUL | same UTF-16 string |
| systemd-stub UKI | 11 | EV_IPL (pair) | `.cmdline` section bytes | section name (UTF-16) |
| systemd-stub override / add-ons / SMBIOS | 12 | EV_IPL | UTF-16, no trailing NUL | same string |
| Kernel EFI stub (PE entry, >= 6.1) | 9 | EV_EVENT_TAG 0x8F3B22ED | raw LoadOptions bytes | `LOADED_IMAGE::LoadOptions\0` |

Verifiers must re-derive the digest from the event data. Never trust a description string without recomputing its digest; for GRUB that means stripping the prefix and the NUL first.

#### F5.8 Schematic expected logs (Illustrative; not captured from hardware)
- **shim + GRUB (Fedora/Bazzite/Ubuntu style).** PCR 0: [StartupLocality], CRTM/firmware blobs, separator. PCR 1: handoff tables, BootOrder/Boot#### (`EV_EFI_VARIABLE_BOOT2`), separator. PCR 2: option-ROM drivers, separator. PCR 4: "Calling EFI Application from Boot Option", "Booting to Boot000X Option", separator, `shimx64.efi`, `grubx64.efi` (by shim), kernel (by shim via Verify or LoadImage). PCR 5: GPT, separator, EBS invocation + success. PCR 7: SecureBoot, PK, KEK, db, dbx, [pre-separator authorities such as the GPU option ROM CA], separator, authority "db" = Microsoft UEFI CA (for shim), `SbatLevel`, authority "Shim" (distro vendor CA; GRUB and kernel, logged once) or "MokListRT" (MOK-signed kernel). PCR 8: `grub_cmd: ...` lines and `kernel_cmdline: ...`. PCR 9: grub.cfg and other files read, kernel, initrd, [stub tags]. PCR 14: `MokList`, `MokListX`, ... names.
- **systemd-boot + UKI.** PCR 1: SMBIOS tags. PCR 4: systemd-boot, UKI. PCR 5: loader.conf tag. PCR 7: authorities. PCR 11: UKI section pairs, then (userspace) phase strings. PCR 12: overrides/credentials. PCR 13: sysext. PCRs 0-7, 9, 12-14: `os-separator` (userspace CEL log).

### F6. How Linux exposes the log and PCRs, and the limits
- The firmware log is at `/sys/kernel/security/tpm0/binary_bios_measurements`, created with mode **0440** (root). An ASCII variant exists only for TPM 1.2, and nothing is exported for virtual (vtpm-proxy) chips ([eventlog/common.c](https://github.com/torvalds/linux/blob/master/drivers/char/tpm/eventlog/common.c)).
- How it is built: before `ExitBootServices()` the EFI stub copies the log into a Linux config table, but "the events generated by ExitBootServices() don't end up in the table". The driver therefore appends the part of the firmware's final events table that the stub had not already seen. This only works for the crypto-agile format ([tpm_event_log.rst](https://docs.kernel.org/security/tpm/tpm_event_log.html); [eventlog/efi.c](https://github.com/torvalds/linux/blob/master/drivers/char/tpm/eventlog/efi.c)).
- Field reality: some firmware omits the PCR 5 "Exit Boot Services Invocation/Returned with Success" events from what the OS receives. go-attestation ships replay workarounds that inject those strings ([eventlog_workarounds.go](https://github.com/google/go-attestation/blob/master/attest/eventlog_workarounds.go)).
- PCR values are readable at `/sys/class/tpm/tpm0/pcr-<bank>/<N>` (kernel >= 5.12) and `tpm_version_major` (>= 5.5) ([sysfs-class-tpm ABI](https://www.kernel.org/doc/Documentation/ABI/stable/sysfs-class-tpm)). `/dev/tpmrm0` is the in-kernel resource manager.
- Not in that file: IMA (`/sys/kernel/security/ima/binary_runtime_measurements`, PCR 10); systemd userspace extends (`/run/log/systemd/tpm2-measure.log`); anything else userspace extends (unlogged extends make the PCR unverifiable). Root can extend any of PCRs 0-15 from locality 0 at any time (systemd itself extends 0-7, 9 and 11-15); it cannot set them to chosen values short of a TPM reset.
- Integrity: the log is untrusted input until replayed against a quote. Every field, including event types and descriptions, is attacker-controlled on a compromised OS.
- Other limits: a full firmware log area (`EFI_VOLUME_FULL`) means extends happened without log entries (shim only warns, F5.1). Legacy (non-UEFI) boots get the log from the ACPI TPM2 table's log area instead ([eventlog/acpi.c](https://github.com/torvalds/linux/blob/master/drivers/char/tpm/eventlog/acpi.c)). After kexec the PCRs still describe the first boot, which is why EAC requires kexec disabled. Under `lockdown=integrity`, both `LOCKDOWN_KEXEC` and `LOCKDOWN_HIBERNATION` are integrity-class restrictions ([include/linux/security.h](https://github.com/torvalds/linux/blob/master/include/linux/security.h)).

### F7. TPM2_Quote and TPMS_ATTEST
`TPMS_ATTEST` (big-endian TPM marshalling) ([tss2_tpm2_types.h](https://github.com/tpm2-software/tpm2-tss/blob/master/include/tss2/tss2_tpm2_types.h); [Part 1 §"Standard Attestation Structure"](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf)):

| Field | Type | Verifier use |
|---|---|---|
| magic | UINT32 = `TPM_GENERATED_VALUE` `0xFF544347` | must match; proves TPM origin only if the AK is a restricted signing key |
| type | `TPMI_ST_ATTEST` = `TPM_ST_ATTEST_QUOTE` `0x8018` | reject other types (CERTIFY 0x8017, TIME 0x8019, CREATION 0x801A, NV 0x8014, NV_DIGEST 0x801C) |
| qualifiedSigner | TPM2B_NAME | must equal the enrolled AK's qualified name |
| extraData | TPM2B_DATA (buffer up to the largest digest size, 64 bytes in tpm2-tss) | must equal the verifier's nonce or binding digest |
| clockInfo | {UINT64 clock; UINT32 resetCount; UINT32 restartCount; BYTE safe} | resetCount = TPM Resets since last TPM2_Clear; restartCount = Shutdown/`_TPM_Hash_Start` since last Reset/Clear; `safe` = no larger Clock reported before |
| firmwareVersion | UINT64 | vendor-defined; use for TPM firmware deny-lists |
| attested.quote | `TPMS_QUOTE_INFO { TPML_PCR_SELECTION pcrSelect; TPM2B_DIGEST pcrDigest }` | pcrDigest = H_sigAlg(concatenation of selected PCR values, bank by bank in selection order, ascending index); `TPMS_PCR_SELECTION = {hash, sizeofSelect (3 for 24 PCRs), bitmap}` |

- **Restricted keys.** A TPM-generated attestation always begins with `TPM_GENERATED_VALUE`. A TPM will not let a restricted signing key sign an external digest whose message starts with that value, because it issues no ticket for it. "An entity checking an attestation made by an AK has to verify that the message signed begins with TPM_GENERATED_VALUE" ([Part 1 §9.5.3.2](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf)). An **unrestricted** AK can sign forged quotes, so the verifier must check `restricted|sign|fixedTPM|fixedParent|sensitiveDataOrigin` in the AK public area before trusting it.
- **Signature schemes.** RSA restricted signing keys must use RSASSA (`0x0014`) or RSAPSS (`0x0016`). ECC uses ECDSA (`0x0018`) or the less common ECDAA (`0x001A`), SM2 (`0x001B`) and ECSCHNORR (`0x001C`). The scheme lives in the key template; `TPMT_SIGNATURE` carries `{sigAlg, {hash, sig}}` (RSA) or `{hash, r, s}` (ECC) ([tss2_tpm2_types.h](https://github.com/tpm2-software/tpm2-tss/blob/master/include/tss2/tss2_tpm2_types.h)). Prefer RSASSA/RSAPSS-2048+ or ECDSA-P256 on firmware not affected by TPM-Fail (F10.3).
- **Obfuscation.** If the signing key is not in the endorsement or platform hierarchy, resetCount, restartCount and firmwareVersion are offset by a per-key value `KDFa(nameAlg, shProof, "OBFUSCATE", QN, 0, 128)`. Deltas stay meaningful but absolute values are hidden ([Part 1 §36.7 and "Privacy"](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf)). AKs created with `tpm2_createak` under the EK live in the endorsement hierarchy, so the values are real. That is useful for firmware deny-lists but adds correlation and privacy exposure.
- **Reset/restart semantics.** TPM Reset = Startup(CLEAR) after Shutdown(CLEAR) or no shutdown (reboot). TPM Restart = Startup(CLEAR) after Shutdown(STATE), i.e. hibernate: PCRs reset. TPM Resume = Startup(STATE) after Shutdown(STATE), i.e. S3: PCRs preserved. If Startup(STATE) fails, the TPM returns `TPM_RC_VALUE` and "the CRTM is expected to take corrective action" ([Part 1 §12.2](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf)). Firmware that does not do so caused CVE-2018-6622 (F10.2).

### F8. EK, AK and credential activation

#### F8.1 EK and EK-certificate NV indexes
- `tpm2_createek` creates the EK from the TCG EK Credential Profile templates (low range by default, `_high` suffix for the high range). The EK can be persisted (conventionally `0x81010001` RSA, `0x81010002` ECC) ([tpm2_createek(1)](https://github.com/tpm2-software/tpm2-tools/blob/master/man/tpm2_createek.1.md)).
- NV indexes used by tpm2-tools: RSA EK cert `0x01C00002`, ECC P-256 `0x01C0000A`, RSA-2048 (high) `0x01C00012`, P-256 (high) `0x01C00014`, P-384 `0x01C00016`, P-521 `0x01C00018`, SM2 `0x01C0001A`, RSA-3072 `0x01C0001C`, RSA-4096 `0x01C0001E`. Nonce/template indexes are `0x01C00003/04` (RSA) and `0x01C0000B/0C` (ECC). EK chain certificates live at `0x01C00100`-`0x01C001FF` and platform certificates at `0x01C08000`-`0x01C0FFFF` ([tpm2_getekcertificate.c](https://github.com/tpm2-software/tpm2-tools/blob/master/tools/tpm2_getekcertificate.c); [Fapi_Provision.c](https://github.com/tpm2-software/tpm2-tss/blob/master/src/tss2-fapi/api/Fapi_Provision.c); [fapi_int.h](https://github.com/tpm2-software/tpm2-tss/blob/master/src/tss2-fapi/fapi_int.h)). The kernel's tpm-security document places the EC certificate at `01C00002` and RSA at `01C00001`, which conflicts with these indexes; treat the tpm2-tools/tss values as authoritative (Unverified against the EK Credential Profile PDF itself).
- The EPS can only be replaced with `TPM2_ChangeEPS`, which "requires authorization by Platform Authorization" (i.e. firmware). Replacing it makes existing EK certificates useless ([Part 1 §14.4.2](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf)). Owner-level `TPM2_Clear` from Linux does not change the EK.

#### F8.2 EK certificate sources and CA roots by TPM type
| TPM type | Where the EK cert is | Root/intermediate CAs observed | Source |
|---|---|---|---|
| Infineon dTPM | NV | `Infineon OPTIGA(TM) RSA Root CA` / `ECC Root CA` (self-signed, to 2043); legacy `IFX TPM EK Root CA` issued by `VeriSign Trusted Platform Module Root CA` (to 2030) | [Keylime tpm_cert_store](https://github.com/keylime/keylime/tree/master/tpm_cert_store) (certificates inspected with openssl) |
| Nuvoton dTPM | NV | `Nuvoton TPM Root CA 0100/1110/1111/2110/2111`, `NTC TPM EK Root CA 01/02` | same |
| STMicro dTPM | NV | `STM TPM EK Root CA` issued by `GlobalSign Trusted Platform Module Root CA`; `STM TPM ECC Root CA 01` issued by `GlobalSign Trusted Platform Module ECC Root CA` | same |
| Intel PTT (fTPM) | often not in NV; `https://ekop.intel.com/ekcertservice/` + base64url(SHA-256(modulus ‖ 0x010001)) for RSA (x ‖ y for ECC). If `tpmGeneratedEPS` is set, a re-certification server is used instead | `Intel Corporation, OU=TPM EK root cert signing` (to 2049); intermediate `OU=TPM EK intermediate for SPTH_EPID_PROD` | [tpm2_getekcertificate(1)](https://github.com/tpm2-software/tpm2-tools/blob/master/man/tpm2_getekcertificate.1.md) and source; Keylime store |
| AMD fTPM | often online: `https://ftpm.amd.com/pki/aia/` + first 16 bytes (hex) of SHA-256(`00 00 22 22` ‖ exponent(BE32) ‖ modulus) for RSA (prefix `00 00 44 44` ‖ x ‖ y for ECC) | **Unverified** (no AMD root in the Keylime store; Microsoft's TrustedTpm.cab has vendor folders) | tpm2-tools source |
| Microsoft Pluton (as TPM) | Linux driver support via the tpm_crb Pluton start method (commit 4d2732882703, 2023-02, about v6.3) | **Unverified** | [kernel commit](https://github.com/torvalds/linux/commit/4d2732882703) |
| swtpm (VMs) | NV, written by `swtpm_setup --create-ek-cert` | host-generated `CN=swtpm-localca` signed by `CN=swtpm-localca-rootca` | F8.3 |
| Cloud vTPMs | NV | e.g. an Alibaba Cloud vTPM EK root is in Keylime's store, so "has an EK cert" does not mean "physical TPM" | Keylime store |

Microsoft publishes a curated root and intermediate collection, TrustedTpm.cab, with one folder per vendor ([Microsoft Learn](https://learn.microsoft.com/en-us/windows-server/security/guarded-fabric-shielded-vm/guarded-fabric-install-trusted-tpm-root-certificates)). It is a reasonable seed for a TGOS or verifier CA store, after checking the cab's signature.

#### F8.3 swtpm EK certificates (swtpm v0.10.2, 2026-08-19)
`swtpm_setup --tpm2 --tpmstate DIR --create-ek-cert [--create-platform-cert] [--lock-nvram] [--pcr-banks sha256]` "simulate[s] the manufacturing" of a TPM. The certificate tool is configured in `swtpm_setup.conf`, by default `swtpm_localca`, which auto-creates a signing key and `swtpm-localca-rootca-cert.pem` in its state directory (`/var/lib/swtpm-localca` per `swtpm-localca.conf`) ([swtpm_setup.pod](https://github.com/stefanberger/swtpm/blob/master/man/man8/swtpm_setup.pod); [swtpm_localca.pod](https://github.com/stefanberger/swtpm/blob/master/man/man8/swtpm_localca.pod); [swtpm-localca.conf.pod](https://github.com/stefanberger/swtpm/blob/master/man/man5/swtpm-localca.conf.pod); CA subject names from [swtpm_localca.c](https://github.com/stefanberger/swtpm/blob/master/src/swtpm_localca/swtpm_localca.c)). tpm2-tools only warns for the IBM simulator vendor ID (`0x49424D20`). Vendor IDs are software-settable, so the EK chain is the only meaningful signal.

#### F8.4 AK creation
`tpm2_createak -C <ek> -c ak.ctx -G rsa -g sha256 -s rsassa -u ak.pub -n ak.name` creates the AK under the endorsement hierarchy with default attributes `restricted|userwithauth|sign|fixedtpm|fixedparent|sensitivedataorigin`. This differs from the "TPM 2.0 Keys for Device Identity and Attestation" profile, which also sets `adminwithpolicy` ([tpm2_createak(1)](https://github.com/tpm2-software/tpm2-tools/blob/master/man/tpm2_createak.1.md)). The AK Name is `nameAlg ‖ H(TPMT_PUBLIC)`, so it commits to the attributes.

#### F8.5 MakeCredential / ActivateCredential (Part 1 §24; [tpm2-tools identity util](https://github.com/tpm2-software/tpm2-tools/blob/master/lib/tpm2_identity_util.c))
1. The verifier checks the EK certificate chain and that the EK public key matches it, checks the AK public area attributes, and computes `Name(AK)`.
2. It generates a random seed and protects it to the EK. For RSA EKs this is OAEP with label `"IDENTITY\0"` (9 bytes; [tpm2_makecredential.c](https://github.com/tpm2-software/tpm2-tools/blob/master/tools/tpm2_makecredential.c)); for ECC EKs it is ephemeral ECDH plus KDFe with `"IDENTITY"`.
3. `symKey = KDFa(ekNameAlg, seed, "STORAGE", Name(AK), NULL, bits)` and `encIdentity = CFB_ekSym(symKey, IV = 0, TPM2B(CV))`.
4. `HMACkey = KDFa(ekNameAlg, seed, "INTEGRITY", NULL, NULL, digestBits)` and `outerHMAC = HMAC(HMACkey, encIdentity ‖ Name(AK))`.
5. Output `TPM2B_ID_OBJECT{integrityHMAC, encIdentity}` plus `TPM2B_ENCRYPTED_SECRET(seed)`.
6. The TPM releases CV only if the EK private key decrypts the seed **and** an object with exactly that Name is loaded ([Part 1 §24](https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf)). The EK's policy requires a `PolicySecret(TPM_RH_ENDORSEMENT)` session for `TPM2_ActivateCredential`. Part 1 notes that the credential provider "cannot prove that the object is resident on a particular TPM", so this binds AK to *a* certified EK, not to a physical machine.

### F9. PCR bank selection (SHA-256)
- The Spec ID event must list every allocated bank. When the firmware cannot hash with an allocated algorithm it either disables the bank and informs the user, or uses `TPM2_Event` ([PFP §10.4.5.1](https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf)).
- `tpm2_pcrallocate` (e.g. `sha1:none+sha256:all`) "requires platform authorization" and takes effect after reboot ([tpm2_pcrallocate(1)](https://github.com/tpm2-software/tpm2-tools/blob/master/man/tpm2_pcrallocate.1.md)). From a running OS, change banks through the firmware setup or a TCG Physical Presence request (`/sys/class/tpm/tpm0/ppi/request`, an integer 1-160 executed by firmware on the next boot; [sysfs-driver-ppi](https://www.kernel.org/doc/Documentation/ABI/testing/sysfs-driver-ppi)). The specific PPI operation number for "set PCR banks" was not verified.
- Microsoft calls TPM 2.0 "recommended since it supports newer cryptographic algorithms" and notes the industry move away from SHA-1 ([Microsoft Learn: TPM recommendations](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/tpm-recommendations)).
- Verifier rule: quote and replay the **SHA-256** bank. If SHA-1 is also active, require that the log carries both digests and ignore SHA-1 for trust decisions.

### F10. Known weaknesses

#### F10.1 Physical attacks on discrete TPMs
- The kernel's own threat model: a bus interposer (e.g. NCC's TPM Genie) can sniff traffic and alter it actively, and "most of the TPM functionality, including the hardware reset capability can be controlled by an attacker who has access to the bus". The doc lists (1) substituting all PCR extends with replayed good values and (2) resetting the TPM and re-sending measurements ([tpm-security.rst](https://docs.kernel.org/security/tpm/tpm-security.html)).
- Linux `CONFIG_TCG_TPM2_HMAC` (6.10+) protects only the **kernel's own** TPM traffic with salted HMAC/parameter-encryption sessions keyed to the null seed. A reset changes the null seed, and `/sys/class/tpm/tpm0/null_name` lets userspace certify it (same doc). It does not protect firmware or bootloader extends. Upstream made it `default n` in commit 4bddf4587c13 (first in v6.18, tagged for stable 6.10+) after performance and usability complaints ([Kconfig](https://github.com/torvalds/linux/blob/master/drivers/char/tpm/Kconfig); [commit](https://github.com/torvalds/linux/commit/4bddf4587c13)).
- Distro state: Fedora's kernel-ark `common/generic/CONFIG_TCG_TPM2_HMAC=y` (RHEL overrides to not set) ([kernel-ark config](https://gitlab.com/cki-project/kernel-ark/-/tree/os-build/redhat/configs)). Ubuntu's annotations (questing; the resolute master file is identical in size) do not set it, so it inherits the upstream default. Bazzite's OGC kernel was not checked.
- EAC-specific (Secondary, expert): Garrett's two scenarios. Plug-in dTPM modules expose a reset pin, so grounding it resets the TPM and userland can "replay the expected log values" from a good boot while running a modified kernel. Where the TPM is not reachable, a genuine TPM module on a Microchip USB-to-SPI bridge can serve `/dev/tpmrm0`. "Remote attestation on PCs just doesn't work that well in environments where you can't associate a specific TPM with a specific system" ([mjg59](https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/)). Partial counter-signals (Inference): require an fTPM or Pluton EK chain (blocks external dTPMs but excludes dTPM desktops); require StartupLocality 3/4 where the platform's normal log has it; track resetCount/clock per EK across sessions; ban EKs on detection.

#### F10.2 S3 and TPM-reset PCR bugs
CVE-2018-6622 ("Grey Area", Han et al., USENIX Security 2018): firmware mishandles a failed `Startup(STATE)` on S3 resume, which "can clear TPM 2.0" and "allows local users to overwrite static PCRs" ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2018-6622); [USENIX](https://www.usenix.org/conference/usenixsecurity18/presentation/han)). This is a firmware fix, not an OS one. Verifier mitigation: re-quote after every resume, watch `restartCount`/`resetCount` deltas between quotes for the same AK, and keep a firmware deny-list where possible. The Napper tool exists to test platforms (Secondary, [GitHub](https://github.com/kkamagui/napper-for-tpm)).

#### F10.3 fTPM and TPM-implementation weaknesses
- **faulTPM** (Jacob, Werling, Buhren, Seifert, 2023): voltage fault injection on the AMD Secure Processor exposes "the complete internal TPM state of the fTPM" on Zen 2/Zen 3 with under-$200 hardware, and Zen 1/Zen+ via an unpatchable ROM bug; mitigations need new silicon ([arXiv 2304.14717](https://arxiv.org/abs/2304.14717)). Inference: the full state includes the endorsement seed, so an attacker can clone the fTPM into software that presents the genuine AMD EK certificate and forge any quote. EKs from Zen 1-3 fTPMs are therefore "extractable by their owner".
- **TPM-Fail**: ECDSA timing leaks in Intel PTT (CVE-2019-11090, fixed in PTT 11.8.70/11.11.70/11.22.70/12.0.45/13.0.0/14.0.10) and STMicro ST33TPHF2ESPI (CVE-2019-16863) ([NVD 11090](https://nvd.nist.gov/vuln/detail/CVE-2019-11090); [NVD 16863](https://nvd.nist.gov/vuln/detail/CVE-2019-16863); [arXiv 1911.05673](https://arxiv.org/abs/1911.05673)). An owner can recover an ECDSA AK on such firmware, so prefer RSA AKs or gate on firmwareVersion.
- **ROCA** (CVE-2017-15361): Infineon RSA key generation in TPM firmware before 4.34/6.43/133.33 is weak ([NVD](https://nvd.nist.gov/vuln/detail/CVE-2017-15361)). Factory RSA EKs from affected chips should be rejected (the public modulus can be tested).
- **Reference-code bugs:** CVE-2023-1017/1018 (2-byte OOB write/read in `CryptParameterDecryption`) and CVE-2025-2884 (OOB read in `CryptHmacSign`; TCG advisory TCGVRT0009) ([NVD 1017](https://nvd.nist.gov/vuln/detail/CVE-2023-1017); [NVD 1018](https://nvd.nist.gov/vuln/detail/CVE-2023-1018); [NVD 2884](https://nvd.nist.gov/vuln/detail/CVE-2025-2884)).

#### F10.4 Event-log parsing pitfalls (checklist for TGOS preflight and any verifier)
1. The first record is the SHA-1 format Spec ID event; everything after is `TCG_PCR_EVENT2`. Size digests from the Spec ID table, cap `eventSize`, and refuse logs whose algorithm set does not cover the quoted bank.
2. `EV_NO_ACTION` is never extended; StartupLocality changes PCR 0's initial value; `EV_NO_ACTION` with an NV-index pcrIndex refers to NV-extend records.
3. Digest-of-what varies by type: whole `UEFI_VARIABLE_DATA` (DRIVER_CONFIG, BOOT2, AUTHORITY under 1.06) versus VariableData only (BOOT, and AUTHORITY per 1.05); PE Authenticode hash versus shim's flat-hash fallback; GRUB strings without prefix and NUL; systemd UTF-16 without NUL; systemd PE section names in ASCII *with* NUL.
4. Never trust descriptions without recomputing their digest. Events whose data cannot be re-hashed (e.g. GRUB PCR 9 files, PE images) must be judged on the digest value alone (allowlist or denylist).
5. Firmware log quirks: missing EBS events in PCR 5, duplicated or unexpected PCR 7 variables, older shim's extra byte, logs truncated when full ([go-attestation](https://github.com/google/go-attestation/blob/master/attest/eventlog_workarounds.go)).
6. Userspace extends: CEL log from systemd; IMA; anything else unlogged makes the PCR unusable.
7. Code before a separator may have run even if later events look clean (PFP's warning on failed boot attempts); reject `00000001h` separators.
8. Race conditions: take the quote and the log snapshot together (systemd `LOCK_SH`; read the securityfs log after quoting).
9. Privacy: PCR 1/SMBIOS events and the EK are stable hardware identifiers.

#### F10.5 PCR 7 vs PCR 4 trade-offs
- systemd recommends binding secrets to "some combination of PCRs 7, 11, and 14" and notes that "validation through certificates hashes is typically preferable ... less brittle", because PCR 0/2/4 change on every update ([systemd-cryptenroll(1)](https://www.freedesktop.org/software/systemd/man/latest/systemd-cryptenroll.html)). That advice targets *sealing*, where values must be predicted.
- For *attestation* the verifier replays the log, so brittleness matters less. The question becomes what the verifier can conclude. PCR 7 proves which authorities signed what ran (and SecureBoot/db/dbx/SbatLevel), but any old binary signed by an accepted CA and not yet revoked also passes (e.g. a vulnerable signed shim or GRUB). PCR 4 (+8/9/11) proves exactly which binaries ran, at the cost of maintaining reference values per release.
- Recommendation (Inference): signer policy from PCR 7 + PCR 14, a **minimum SbatLevel/dbx** state, plus a PCR 4/11 hash denylist (known-bad) or an allowlist for the TGOS gaming entry. Publishing TGOS reference values makes the allowlist feasible.
- PCR 7 inputs also change when Microsoft's 2011 CAs are replaced (KEK CA 2011 expired 2026-06-24, Microsoft UEFI CA 2011 on 2026-06-27, Windows Production PCA 2011 on 2026-10-19; replacements "Microsoft Corporation KEK 2K CA 2023", "Microsoft UEFI CA 2023", "Microsoft Option ROM UEFI CA 2023", "Windows UEFI CA 2023") ([Microsoft Support](https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e)). Verifiers should accept both generations as "Microsoft UEFI CA" authorities.

#### F10.6 Relay ("cuckoo") attacks
An EK certificate "only guarantees that the public key belongs to some TPM, not a specific TPM" ([Parno, HotSec 2008](https://www.usenix.org/legacy/event/hotsec08/tech/full_papers/parno/parno.pdf)). A cheater can forward nonces to an honest, correctly booted second machine, where root can run `tpm2_quote`. Lockdown does not stop root from using `/dev/tpmrm0`. Raising the cost (Inference): bind session keys to the quoting TPM (`TPM2_Certify` of a TPM-resident session key by the AK, with a policy requiring the attested PCR state) and authenticate game traffic with it; require repeated quotes with tight latency; limit one EK per account and track reuse across accounts. None of this prevents a determined two-machine relay.

### F11. Concrete tpm2-tools workflow (tpm2-tools 5.8, 2026-07-15)
Syntax from the upstream man pages ([tpm2-tools man](https://github.com/tpm2-software/tpm2-tools/tree/master/man)); run as root or a member of the `tss` group with `/dev/tpmrm0`.

```bash
# --- 0. Discovery
cat /sys/class/tpm/tpm0/tpm_version_major                 # expect 2
tpm2_getcap properties-fixed | grep -A3 -E 'TPM2_PT_MANUFACTURER|TPM2_PT_FIRMWARE_VERSION_[12]'
tpm2_getcap pcrs                                          # allocated banks; want sha256 [0..23]
tpm2_pcrread sha256:0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15
cat /sys/class/tpm/tpm0/pcr-sha256/7                      # same value via sysfs (>= 5.12)

# --- 1. Event logs
cp /sys/kernel/security/tpm0/binary_bios_measurements bios.bin
tpm2_eventlog --eventlog-version=2 bios.bin > bios.yaml   # parsed events + replayed 'pcrs:' summary
# compare replayed sha256 values with tpm2_pcrread; add /run/log/systemd/tpm2-measure.log (CEL-JSON)
# and the IMA log if those PCRs are quoted

# --- 2. EK and EK certificate
tpm2_createek -c ek.ctx -G rsa -u ek.pub                  # TCG low-range RSA-2048 EK template
tpm2_readpublic -c ek.ctx -o ek.pem -f pem
tpm2_getcap handles-nv-index                              # look for 0x1c00002 / 0x1c0000a / 0x1c00012.. / 0x1c001xx
tpm2_getekcertificate -o ek_rsa.der -o ek_ecc.der         # NV only; fails if absent
tpm2_getekcertificate -u ek.pub -o ek_cert.bin            # NV, else Intel/AMD online (fTPMs)
openssl x509 -inform der -in ek_rsa.der -noout -subject -issuer -pubkey

# --- 3. AK under the EK (endorsement hierarchy => clockInfo/firmwareVersion not obfuscated)
tpm2_createak -C ek.ctx -c ak.ctx -G rsa -g sha256 -s rsassa -u ak.pub -f pem -n ak.name
tpm2_readpublic -c ak.ctx       # verify: fixedtpm|fixedparent|sensitivedataorigin|userwithauth|restricted|sign

# --- 4. Credential activation
# verifier side (no TPM needed):
tpm2_makecredential -T none -u ek.pub -s secret.bin -n "$(xxd -p -c 256 ak.name)" -o cred.out
# (or with a PEM EK: tpm2_makecredential -T none -u ek.pem -G rsa -s secret.bin -n <hex> -o cred.out)
# client side:
tpm2_startauthsession --policy-session -S session.ctx
tpm2_policysecret -S session.ctx -c e
tpm2_activatecredential -c ak.ctx -C ek.ctx -i cred.out -o secret.out -P "session:session.ctx"
tpm2_flushcontext session.ctx
cmp secret.bin secret.out

# --- 5. Quote with a verifier nonce
NONCE=$(openssl rand -hex 32)
tpm2_quote -c ak.ctx -l sha256:0,1,2,3,4,5,6,7,8,9,11,12,13,14 -q "$NONCE" \
           -m quote.msg -s quote.sig -o quote.pcrs -g sha256
tpm2_print -t TPMS_ATTEST quote.msg                       # magic, type, extraData, clockInfo, firmwareVersion
tpm2_checkquote -u ak.pub -m quote.msg -s quote.sig -f quote.pcrs -g sha256 -q "$NONCE"
```
Notes: `tpm2_checkquote` checks the signature, nonce and PCR-digest consistency only. It does not replay the event log (current man page), so log replay is the verifier's job. `tpm2_quote` can quote up to 24 PCRs per bank.

### F12. Verifier checklist (replay, log forgery, relay)
**Identity / anti-forgery**
1. Build the EK certificate chain to an allowlisted *hardware* vendor root (F8.2). Reject swtpm local CAs and, unless policy allows, cloud vTPM CAs. Check validity and revocation (CRL/AIA where published). Check that the EK public key equals the certificate key. Deny-list ROCA-weak moduli.
2. Bind AK to EK with MakeCredential/ActivateCredential (or a verifier-checked `TPM2_Certify` chain). Check AK attributes (restricted, sign, fixedTPM, fixedParent, sensitiveDataOrigin) and scheme (RSASSA/RSAPSS/ECDSA). Pin the AK Name per enrolment.
3. Verify the signature over the exact `TPMS_ATTEST` bytes: magic = `0xFF544347`, type = `0x8018`, qualifiedSigner = enrolled AK.

**Freshness / anti-replay**
4. Verifier-generated, single-use nonce of at least 128 bits in `extraData`, ideally `H(nonce ‖ session/channel key ‖ game session id)` to bind the quote to the TLS/game channel. Short validity window.
5. Per AK, track `clock` (monotonic, `safe` = 1), `resetCount` and `restartCount`. A reset between two quotes of one session means a reboot or TPM reset: re-attest from scratch. An unexpected `restartCount` increase means sleep/hibernate: re-quote.
6. Gate on `firmwareVersion` (real value, because the AK is in the endorsement hierarchy) against known-bad TPM firmware.

**Log integrity / anti-forgery**
7. Parse the crypto-agile log strictly (F3, F10.4). Require the SHA-256 bank. Replay every quoted PCR from its initial value (PCR 0 locality from StartupLocality). The replay must equal `pcrDigest`, recomputed from the logged events, not taken from client-reported PCR values.
8. For each event whose data defines its digest (EV_EFI_ACTION, EV_SEPARATOR, variable events, GRUB strings, systemd strings, shim PCR 14 contents supplied out-of-band), recompute and compare. Treat a mismatch as forgery.
9. Require PCR 0-7 separators with value 0 (or FFFFFFFF), no `00000001h`, no "UEFI Debug Mode", SecureBoot = 1, PK/KEK/db/dbx present before the separator, at least one post-separator authority event, and every authority in the well-known list. Require a minimum SbatLevel/dbx.
10. Require the boot loader's own measurements (PCR 8/9 for GRUB, or PCR 11/12 for UKI) and the command-line evidence (F5.7). Require the expected options and reject anything after them that overrides them.
11. Account for every userspace extend (systemd CEL log, IMA). Reject unexplained extends to PCR 0-9 and 11-14.
12. Optionally, allowlist exact PCR 4/9/11 digests for the protected-game entry from published reference values.

**Relay / substitution (residual)**
13. Policy on TPM type from the EK issuer (fTPM/Pluton vs dTPM); reputation and banning per EK; caps on EK-per-account and account-per-EK; latency checks; continuous re-quotes; a TPM-resident session key certified by the AK (F10.6). Accept that this is risk reduction, not prevention.

---

## Requirements discovered

Fedora/Bazzite/Ubuntu columns describe defaults as of 2026-12-01 where known. "Firmware" means a user or OEM setting outside the distro's control.

| # | Requirement | Required by + URL | Category | Windows mechanism | Linux equivalent | Default: Fedora / Bazzite / Ubuntu | How to verify independently |
|---|---|---|---|---|---|---|---|
| R4-01 | TPM 2.0 present, enabled in firmware, visible to the OS | EAC req. 2 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | platform_security_deficiency (firmware setting; kernel support exists) | Windows 11 hardware requirement "TPM version 2.0"; TBS ([Learn](https://learn.microsoft.com/en-us/windows/whats-new/windows-11-requirements)) | `tpm_tis`/`tpm_crb` (incl. Pluton CRB), `/dev/tpmrm0` | Kernel: Fedora `TCG_TPM/TIS/CRB=y` ([kernel-ark](https://gitlab.com/cki-project/kernel-ark/-/tree/os-build/redhat/configs)); Bazzite: OGC kernel, not checked; Ubuntu `=y` ([annotations](https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/questing/tree/debian.master/config/annotations)). Enable switch: firmware | `cat /sys/class/tpm/tpm0/tpm_version_major` = 2; `tpm2_getcap properties-fixed` |
| R4-02 | SHA-256 PCR bank allocated and extended by firmware (Spec ID lists `0x000B`) | Implied by "verified" boot log (Epic); Microsoft recommends modern algorithms ([Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/tpm-recommendations)) | platform_security_deficiency (firmware) | Firmware bank selection; Windows uses SHA-256 logs | `tpm2_getcap pcrs`; change via firmware or PPI (`/sys/class/tpm/tpm0/ppi/request`) | Firmware-dependent on all three | `tpm2_getcap pcrs`; parse Spec ID `digestSizes` |
| R4-03 | Crypto-agile UEFI event log available and replayable against PCRs | EAC req. 4 "measurements ... present" (Epic) | platform_security_deficiency | WBCL via `Tbsi_Get_TCG_Log` ([Learn](https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log)) | `/sys/kernel/security/tpm0/binary_bios_measurements` (0440) | Present on UEFI boots with the EFI stub on all three; quality firmware-dependent | `tpm2_eventlog` replay vs `tpm2_pcrread`; check PCR 5 EBS events |
| R4-04 | Boot-loader measurements beyond firmware (shim 4/7/14 + GRUB 8/9, or systemd-boot/stub 1/5/11/12/13, + kernel stub 9) | EAC req. 4 (Epic; GRUB/systemd-boot named) | platform_security_deficiency (e.g. Limine, GRUB without `tpm`) | Windows Boot Manager Measured Boot ([Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)) | GRUB `tpm` verifier; shim; systemd-boot/stub; EFI stub | Fedora: `tpm` built into signed GRUB (inferred from shared [grub.macros](https://gitlab.com/redhat/centos-stream/rpms/grub2/-/blob/c10s/grub.macros)); Bazzite: Fedora GRUB/shim ([README](https://github.com/ublue-os/bazzite/blob/main/README.md)); Ubuntu: `tpm` in signed module list ([build-efi-images](https://git.launchpad.net/~ubuntu-core-dev/grub/+git/ubuntu/tree/debian/build-efi-images)) | Log contains PCR 8 `EV_IPL` `grub_cmd:`/`kernel_cmdline:` and PCR 9 files (GRUB) or PCR 12 `EV_IPL` (systemd-boot) |
| R4-05 | Kernel command line measured and recoverable (to prove lockdown/kexec/IOMMU/BPF-LSM options) | EAC reqs 5-8 are cmdline-based per CachyOS ([wiki](https://wiki.cachyos.org/configuration/easy_anti_cheat/), Secondary) | platform_security_deficiency | Boot configuration recorded by Measured Boot ([Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)) | GRUB PCR 8; systemd-boot PCR 12; stub PCR 11/12; EFI stub PCR 9 (>= 6.1) | GRUB-based: PCR 8 yes on all three (if `tpm` loaded); EAC options **not** in default cmdlines | Recompute digest per F5.7 and compare with `/proc/cmdline` minus `BOOT_IMAGE=` |
| R4-06 | PCR 7 shows SecureBoot = 1 and only well-known authorities (firmware actually verifies and logs) | EAC req. 3 + well-known key list (Epic); MSI policy issue ([CachyOS](https://wiki.cachyos.org/configuration/easy_anti_cheat/)) | platform_security_deficiency (firmware policy) + publisher_authorization (key list) | PCR 7 binding / Secure Boot state in Health Attestation ([Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)) | Firmware `EV_EFI_VARIABLE_AUTHORITY`; shim "db"/"Shim"/"MokListRT"/"vendor_db" | Fedora: MS UEFI CA (shim) + "Shim" = Fedora CA; Bazzite: + "MokListRT" = Universal Blue cert (Inference); Ubuntu: MS UEFI CA + Canonical CA (Inference) | Parse PCR 7 (F2.4), recompute digests, map certs to the list; split pre/post separator |
| R4-07 | All enrolled MOKs well-known; MOK set attestable | EAC FAQ (Epic) | publisher_authorization + platform_security_deficiency | n/a (no MOK) | shim PCR 14 `MokList` digest + `/sys/firmware/efi/mok-variables/MokListRT` | Fedora/Ubuntu: vendor addend only unless users enroll MOKs (out-of-tree DKMS/akmods module signing commonly adds a machine-local MOK, which the EAC FAQ would reject; Unverified here); Bazzite: Universal Blue MOK by design | SHA-256 of MokListRT content = PCR 14 "MokList" event digest; enumerate ESL certs |
| R4-08 | EK certificate present or retrievable and chaining to a hardware TPM vendor CA | Needed to prove "a real TPM" ([mjg59](https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/), Secondary; Epic unspecified) | publisher_authorization (CA allowlist) + technical (fTPM certs online) | TrustedTpm.cab vendor roots; Microsoft AIK certification ([Learn](https://learn.microsoft.com/en-us/windows-server/security/guarded-fabric-shielded-vm/guarded-fabric-install-trusted-tpm-root-certificates)) | `tpm2_getekcertificate`; NV `0x01C00002`/`0x01C0000A`/...; Intel/AMD services | Hardware-dependent; no distro ships a TPM CA bundle by default (Keylime does) | `openssl verify` against vendor roots; EK pub equals cert key |
| R4-09 | AK = restricted signing key under EK; bound by credential activation | Verifier design (no public EAC spec) | publisher_authorization | AIK via Platform Crypto Provider / identity CA ([Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)) | `tpm2_createak`, `tpm2_makecredential`, `tpm2_activatecredential` | Not provisioned by any distro | `tpm2_readpublic` attributes; activation round-trip |
| R4-10 | Fresh SHA-256 quote with verifier nonce; full TPMS_ATTEST checks | Verifier design | publisher_authorization | TPM2_Quote via PCP | `tpm2_quote` / `tpm2_checkquote` + own log replay | n/a | F12 checks 3-7 |
| R4-11 | All post-boot PCR extends logged and shipped with the quote (systemd CEL, IMA) | Consistency requirement ([systemd-pcrphase](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrphase.service.html)) | platform_security_deficiency (TGOS engineering) + publisher_authorization (verifier must accept CEL) | n/a | `/run/log/systemd/tpm2-measure.log` (LOCK_SH), IMA log | GRUB-booted Fedora/Bazzite/Ubuntu: systemd userspace extends are no-ops (stub not used) | Replay PCR 0-7/9/11-15 including `os-separator` |
| R4-12 | TPM and firmware not on known-vulnerable lists (S3 reset, TPM-Fail, ROCA, ref-impl CVEs) | Sound attestation (NVD entries in F10) | platform_security_deficiency (firmware updates) + publisher_authorization (deny-lists) | Same exposure on Windows | Same | Firmware-dependent | `firmwareVersion` in quote; `TPM2_PT_FIRMWARE_VERSION_1/2`; ROCA test of EK modulus |
| R4-13 | Resistance to physical TPM substitution/reset/interposition | Not achievable by OS ([mjg59](https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/); [tpm-security.rst](https://docs.kernel.org/security/tpm/tpm-security.html)) | platform_security_deficiency (hardware, OS-independent; equally affects Windows) | Same; fTPM/Pluton reduce bus exposure | Same; `TCG_TPM2_HMAC` protects only kernel traffic | n/a | EK issuer, so fTPM vs dTPM; StartupLocality; per-EK reputation |
| R4-14 | Optional: kernel TPM bus HMAC/encryption | Hardening ([Kconfig](https://github.com/torvalds/linux/blob/master/drivers/char/tpm/Kconfig)) | platform_security_deficiency | n/a | `CONFIG_TCG_TPM2_HMAC`, `null_name` | Fedora `=y`; Bazzite unknown; Ubuntu unset (upstream default n since 6.18) | `grep TCG_TPM2_HMAC /boot/config-$(uname -r)`; `/sys/class/tpm/tpm0/null_name` |
| R4-15 | No unmeasured kernel or PCR reset paths after boot (kexec off, no hibernation, S3 handled) | EAC req. 7 (Epic) + F10.2 | platform_security_deficiency | Kernel-enforced on Windows | `kernel.kexec_load_disabled=1`; lockdown blocks hibernation | Kexec enabled by default (Fedora `CONFIG_KEXEC=y`, Ubuntu `=y`) | `/proc/sys/kernel/kexec_load_disabled` = 1; `/sys/kernel/security/lockdown` shows `[integrity]`; reset/restart deltas between quotes |

---

## Engineering implications for TGOS

1. **Boot chain for the protected-game entry.** Two workable designs:
   - (a) shim + GRUB (Fedora/Ubuntu/Bazzite pattern). Measures cmdline in PCR 8 and files in PCR 9; Epic names GRUB explicitly.
   - (b) shim or db-signed systemd-boot + UKI. Kernel, initrd and `.cmdline` land deterministically in PCR 11, PCR 12 must stay empty, and `editor no` plus `loader.conf` are measured in PCR 5.

   Both are signed by a key that must be on Epic's list (publisher_authorization). Option (b) gives the cleanest reference values but triggers systemd userspace extends of PCR 0-7 (`os-separator`). TGOS must then ship the CEL log with the firmware log, and it is unknown whether Epic's verifier accepts that. Keep a non-UKI GRUB path until this is confirmed with Epic.
2. **Deterministic command line.** Bake the EAC options (`lockdown=integrity`, `lsm=...,bpf`, `iommu.passthrough=0` plus vendor IOMMU switch, `module.sig_enforce=1`, `sysctl.kernel.kexec_load_disabled=1`) into the signed UKI `.cmdline`, or into a locked GRUB entry. Disable interactive editing so the measured cmdline matches policy. Compare CachyOS's EAC_REQ ([wiki](https://wiki.cachyos.org/configuration/easy_anti_cheat/)).
3. **No unlogged extends.** Nothing in TGOS may extend PCRs 0-15 without a log entry. Put TGOS-specific measurements into a documented PCR or NvPCR (systemd's mechanism) and register them in the UAPI registries ([UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/)).
4. **MOK hygiene.** For the gaming entry, enroll custom keys in db, not MOK (Epic FAQ). The installer must not leave DKMS/akmods MOKs behind. Ship an auditor that hashes `/sys/firmware/efi/mok-variables/MokListRT` against PCR 14 and lists certificates.
5. **Preflight tool (`tgos-attest-check`).** Implement the F12 checks locally:
   - Spec ID and banks; replay of the firmware log plus CEL; separators.
   - PCR 7 authorities against the well-known list (handle 2011 and 2023 Microsoft CAs); SecureBoot, dbx and SbatLevel.
   - cmdline evidence; MOK audit.
   - TPM type from the EK issuer (fTPM, Pluton or dTPM), EK certificate availability (including Intel/AMD online fetch, only with user consent), and firmwareVersion deny-list hints.
   - Detection of the firmware "always execute" Secure Boot policy (no authority events).
6. **Reference values.** Publish, per release, the Authenticode hashes of shim, GRUB, kernel and UKI, the predicted PCR 11 (via `systemd-measure`), and the expected GRUB strings, as signed metadata (TCG RIM-style). Then a verifier can move from "signed by a well-known key" (PCR 7) to "exactly these binaries" (PCR 4/9/11), which closes the old-signed-binary gap (F10.5).
7. **Kernel configuration.** Build `TCG_TPM`, `TCG_TIS`, `TCG_CRB` in (Pluton included). `TCG_TPM2_HMAC` is optional: weigh the boot-time cost against its value for TGOS's own TPM use; it does not help EAC's quote.
8. **Power states.** Under lockdown integrity hibernation is unavailable. For S3, keep `mem_sleep_default` choices documented, re-attest after resume, and maintain a firmware compatibility list for CVE-2018-6622-class bugs.
9. **SHA-256 bank onboarding.** Detect SHA-1-only allocation and guide users to firmware or PPI bank changes. Avoid any PPI action that clears the TPM.
10. **Hardware policy messaging.** Tell users plainly that discrete plug-in TPM modules and Zen 1-3 fTPMs are weaker attestation anchors. The decision belongs to Epic and publishers; TGOS can only report.
11. **Privacy.** The EK certificate and event logs (SMBIOS, PCR 1) identify hardware. TGOS should require explicit consent before any EK fetch or upload, and document what the anti-cheat service may send.

---

## Risks and unknowns

- **Epic's verifier is a black box:** which PCRs and banks, CA trust (fTPM only? online Intel/AMD EK fetch?), acceptance of systemd CEL logs, PCR 4 vs PCR 7 policy, SbatLevel/dbx minimums, and cadence. Ask Epic (linux-gaming@epicgames.com, per the anchor) before freezing the TGOS boot design.
- **Physical and relay attacks are unsolved** for consumer PCs (F10.1, F10.6). EAC v2's security on Linux, as on Windows, rests partly on cost and on EK bans.
- **Firmware variance:** missing EBS events, truncated logs, policies that do not verify ("Always Execute" on MSI per CachyOS), SHA-1-only defaults, S3 bugs. A hardware test matrix is needed.
- **Fedora x86_64 GRUB runtime path** (EFI handover vs LoadImage) determines whether the kernel also appears in PCR 4 and the cmdline in PCR 9. It was not verified on hardware. Fedora dist-git could not be fetched (bot wall); the Fedora `tpm`-module claim rests on the shared CentOS Stream spec.
- **Unverified items (search budget exhausted mid-session):** AMD fTPM EK root and intermediate names; Microsoft Pluton EK CA; Intel PTT EK chains stored in NV on newer platforms; the PPI operation number for bank changes; TCG Library v185 contents; Bazzite's OGC kernel TPM configuration; Ubuntu 26.04-specific GRUB changes beyond the module list.
- **Spec drift:** PFP 1.05 vs 1.06 differ on authority-event digests; the kernel doc's EK NV index statement conflicts with tpm2-tools; systemd measurement sets keep growing (NvPCRs in 259+, `systemd-pcrlogin` in 261).
- **Key and CA rollover:** Microsoft 2011 CAs expired in 2026 (F10.5), and distro CA renewals will change PCR 7 authorities. The well-known list must match on certificates (or SPKI), not names.
- **Legal and privacy:** EK-based bans are hardware identifiers. EU users may require consent and disclosure. Not legal advice.

---

## Sources
All accessed 2026-12-01.

**Anchor and EAC context**
- https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 - Epic, EAC Linux v2 announcement (Primary, anchor; local copy read).
- https://wiki.cachyos.org/configuration/easy_anti_cheat/ - CachyOS EAC v2 setup and `eac-status` checks (distro doc; Secondary for EAC).
- https://codon.org.uk/~mjg59/blog/p/epics-eac2-v2-seems-fairly-easily-bypassable/ - Matthew Garrett, 2026-10-15, bypass analysis (expert blog, Secondary).

**TCG specifications**
- https://trustedcomputinggroup.org/wp-content/uploads/PC-Client-Platform-Firmware-Profile-Version-1.06-Revision-52_pub.pdf - PFP 1.06 r52 (Primary; read via Wayback copy).
- https://trustedcomputinggroup.org/resource/pc-client-specific-platform-firmware-profile-specification/ - PFP resource page (listing via search index).
- https://trustedcomputinggroup.org/wp-content/uploads/TPM-2.0-1.83-Part-1-Architecture.pdf - TPM 2.0 Library Part 1 r1.83 (Primary; read via Wayback copy).
- https://trustedcomputinggroup.org/resource/tpm-library-specification/ - TPM Library page listing V185 (search index only; Unverified).

**Firmware/UEFI implementation**
- https://github.com/tianocore/edk2/blob/master/MdePkg/Include/IndustryStandard/UefiTcgPlatform.h - event type constants, Spec ID and StartupLocality structs.

**Linux kernel**
- https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/efi-stub-helper.c - EFI stub PCR 9 tagged measurements.
- https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/libstub/efistub.h - tag IDs 0x8F3B22EC/0x8F3B22ED.
- https://github.com/torvalds/linux/commit/f046fff8bc4c4d8f8a478022e76e40b818f692df - initrd measurement commit (in v5.17).
- https://github.com/torvalds/linux/commit/71c7adc9fffd4e38ebc197314f6909c9fd6051ef - LoadOptions measurement commit (in v6.1).
- https://docs.kernel.org/security/tpm/tpm_event_log.html - how the firmware log is handed over.
- https://github.com/torvalds/linux/blob/master/drivers/char/tpm/eventlog/efi.c - final-events concatenation.
- https://github.com/torvalds/linux/blob/master/drivers/char/tpm/eventlog/common.c - securityfs files and permissions.
- https://docs.kernel.org/security/tpm/tpm-security.html - interposer threat model, HMAC sessions, null_name.
- https://github.com/torvalds/linux/blob/master/drivers/char/tpm/Kconfig - `TCG_TPM2_HMAC` default n.
- https://github.com/torvalds/linux/commit/4bddf4587c13 - "tpm: Disable TPM2_TCG_HMAC by default" (in v6.18).
- https://www.kernel.org/doc/Documentation/ABI/stable/sysfs-class-tpm - `tpm_version_major`, `pcr-<H>/<N>` sysfs.
- https://www.kernel.org/doc/Documentation/ABI/testing/sysfs-driver-ppi - PPI request interface.
- https://github.com/torvalds/linux/blob/master/drivers/firmware/efi/mokvar-table.c - `/sys/firmware/efi/mok-variables/`.
- https://github.com/torvalds/linux/blob/master/include/linux/security.h - lockdown reasons (kexec, hibernation are integrity-class).
- https://github.com/torvalds/linux/commit/4d2732882703 - tpm_crb Pluton support.

**Boot loaders and systemd**
- https://github.com/rhboot/shim/blob/main/README.tpm - shim PCR usage.
- https://github.com/rhboot/shim/blob/main/tpm.c - shim event logging (PE_COFF fallback, authority format).
- https://github.com/rhboot/shim/blob/main/mok.c - MOK variables to PCR 14/7.
- https://github.com/rhboot/shim/blob/main/verify.c - authority names and payloads.
- https://github.com/rhboot/shim/blob/main/pe.c - PCR 4 image measurement.
- https://github.com/rhboot/shim/releases - shim 16.1 (2025-08-13).
- https://git.savannah.gnu.org/cgit/grub.git/tree/grub-core/commands/tpm.c - GRUB tpm verifier (prefixes, digest semantics).
- https://github.com/rhboot/grub2/tree/fedora-46 - Fedora GRUB fork (efi/tpm.c `EV_IPL`, cmdline.c, linux loaders, `--disable-tpm-string-pcr`).
- https://ftp.gnu.org/gnu/grub/ - GRUB 2.14 release date.
- https://fedoraproject.org/wiki/Changes/Grub2LightForConfidentialComputing - Fedora 45 grub-cc change.
- https://gitlab.com/redhat/centos-stream/rpms/grub2/-/blob/c10s/grub.macros - shared Fedora/RHEL GRUB module list (includes `tpm`).
- https://git.launchpad.net/~ubuntu-core-dev/grub/+git/ubuntu/tree/debian/build-efi-images - Ubuntu signed GRUB module list (includes `tpm`).
- https://systemd.io/TPM2_PCR_MEASUREMENTS/ - all systemd measurements, event types and tags.
- https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrphase.service.html - systemd 262 pcrphase, pcrosseparator, CEL log, LOCK_SH.
- https://www.freedesktop.org/software/systemd/man/latest/systemd-cryptenroll.html - PCR table and PCR 7 vs 4 advice.
- https://github.com/systemd/systemd/blob/main/src/boot/boot.c - systemd-boot LoadImage path and load-options measurement.
- https://github.com/systemd/systemd/blob/main/src/boot/linux.c - shim loader protocol behaviour.
- https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/ - UAPI.7 Linux TPM PCR Registry.

**TPM software stack and tools**
- https://github.com/tpm2-software/tpm2-tss/blob/master/include/tss2/tss2_tpm2_types.h - TPMS_ATTEST, clock info, schemes.
- https://github.com/tpm2-software/tpm2-tss/blob/master/src/tss2-fapi/api/Fapi_Provision.c - EK chain NV range.
- https://github.com/tpm2-software/tpm2-tss/blob/master/src/tss2-fapi/fapi_int.h - platform certificate NV range.
- https://github.com/tpm2-software/tpm2-tools/tree/master/man - tpm2_quote, checkquote, createek, createak, makecredential, activatecredential, eventlog, pcrallocate, getekcertificate, print, nvread, getcap man pages.
- https://github.com/tpm2-software/tpm2-tools/blob/master/tools/tpm2_getekcertificate.c - EK NV indices, Intel/AMD URLs and hashing.
- https://github.com/tpm2-software/tpm2-tools/blob/master/tools/tpm2_makecredential.c - "IDENTITY" label.
- https://github.com/tpm2-software/tpm2-tools/blob/master/lib/tpm2_identity_util.c - OAEP/ECDH seed, KDFa STORAGE/INTEGRITY.
- https://github.com/tpm2-software/tpm2-tools/releases - tpm2-tools 5.8 (2026-07-15).
- https://github.com/stefanberger/swtpm/blob/master/man/man8/swtpm_setup.pod - swtpm_setup options.
- https://github.com/stefanberger/swtpm/blob/master/man/man8/swtpm_localca.pod - local CA behaviour.
- https://github.com/stefanberger/swtpm/blob/master/man/man5/swtpm-localca.conf.pod - local CA configuration.
- https://github.com/stefanberger/swtpm/blob/master/src/swtpm_localca/swtpm_localca.c - CA subject names.
- https://github.com/keylime/keylime/tree/master/tpm_cert_store - curated TPM vendor CA certificates (inspected).
- https://github.com/google/go-attestation/blob/master/attest/eventlog.go - replay and StartupLocality handling.
- https://github.com/google/go-attestation/blob/master/attest/eventlog_workarounds.go - EBS-event workarounds.
- https://github.com/google/go-attestation/blob/master/attest/secureboot.go - PCR 7 parsing rules, shim extra-byte workaround.

**Distributions**
- https://gitlab.com/cki-project/kernel-ark/-/tree/os-build/redhat/configs - Fedora/RHEL kernel config fragments.
- https://git.launchpad.net/~ubuntu-kernel/ubuntu/+source/linux/+git/questing/tree/debian.master/config/annotations - Ubuntu kernel annotations.
- https://github.com/ublue-os/bazzite/blob/main/README.md - Bazzite boot chain, MOK enrollment.
- https://github.com/ublue-os/bazzite/blob/main/secure_boot.der - Universal Blue kernel-signing certificate (inspected).

**Microsoft**
- https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm - Windows Measured Boot, AIK, Health Attestation.
- https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/tpm-recommendations - TPM 2.0 vs 1.2, SHA-1 deprecation, fTPM/dTPM.
- https://learn.microsoft.com/en-us/windows/win32/api/tbs/nf-tbs-tbsi_get_tcg_log - WBCL retrieval API.
- https://learn.microsoft.com/en-us/windows/whats-new/windows-11-requirements - TPM 2.0 requirement.
- https://learn.microsoft.com/en-us/windows-server/security/guarded-fabric-shielded-vm/guarded-fabric-install-trusted-tpm-root-certificates - TrustedTpm.cab.
- https://support.microsoft.com/en-us/topic/windows-secure-boot-certificate-expiration-and-ca-updates-7ff40d33-95dc-4c3c-8725-a9b95457578e - 2011 to 2023 CA rollover dates.

**Vulnerabilities and research**
- https://nvd.nist.gov/vuln/detail/CVE-2018-6622 - S3 TPM reset ("Grey Area").
- https://www.usenix.org/conference/usenixsecurity18/presentation/han - "A Bad Dream" paper page.
- https://github.com/kkamagui/napper-for-tpm - Napper test tool (Secondary).
- https://arxiv.org/abs/2304.14717 - faulTPM (AMD fTPM state extraction).
- https://arxiv.org/abs/1911.05673 - TPM-Fail paper.
- https://nvd.nist.gov/vuln/detail/CVE-2019-11090 - Intel PTT timing (TPM-Fail).
- https://nvd.nist.gov/vuln/detail/CVE-2019-16863 - STMicro ST33 timing (TPM-Fail).
- https://nvd.nist.gov/vuln/detail/CVE-2017-15361 - ROCA (Infineon RSA keygen).
- https://nvd.nist.gov/vuln/detail/CVE-2023-1017 - TPM reference OOB write.
- https://nvd.nist.gov/vuln/detail/CVE-2023-1018 - TPM reference OOB read.
- https://nvd.nist.gov/vuln/detail/CVE-2025-2884 - TPM reference OOB read in CryptHmacSign.
- https://www.usenix.org/legacy/event/hotsec08/tech/full_papers/parno/parno.pdf - Parno, cuckoo attack.
