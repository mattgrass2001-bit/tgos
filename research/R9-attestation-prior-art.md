# R9 – Remote attestation prior art and reference values (TGOS research)

Research ID: R9. Date: 2026-12-01. Scope: prior art for TPM-based remote attestation (Keylime, go-attestation / go-tpm-tools / go-eventlog, systemd-pcrlock / systemd-measure / systemd-report, Intel Trust Authority, Veraison, TCG PC Client RIM and IETF CoRIM, IETF RATS / EAT / AR4SI / EAR, Microsoft Azure Attestation), and design guidance for the TGOS *development* verifier.

Conventions: "primary" = vendor/standards/project source; "secondary" = forum/news/blog. Statements marked **[unverified]** could not be checked against a primary source in this session (the shared web-search budget ran out part-way through; see Risks). Requirement categories follow the project definitions: `technical_incompatibility`, `platform_security_deficiency`, `publisher_authorization`.

---

## Summary

- **EAC Linux v2 does not publish its attestation protocol.** Epic's 2026-10-14 announcement lists TPM 2.0, Secure Boot with well-known keys and the presence of measured-boot measurements, and says it relies on signed kernels and modules plus Secure Boot with attestation. It does not say how the attestation key (AK) is shown to belong to a real TPM, which PCRs are quoted, how freshness is bound, or whether event logs go to Epic ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)). A TGOS verifier can therefore only *approximate* the published requirements. It can never show that a vendor will accept a machine.
- **Every mature verifier uses event-log replay plus a policy over the replayed log, not golden PCR values, for heterogeneous fleets.** Keylime, Intel Trust Authority, Microsoft Azure Attestation (MAA) and go-tpm-tools all replay the TCG log against quoted PCRs and then evaluate a policy over what was measured ([Keylime](https://keylime.readthedocs.io/en/latest/design/overview.html), [ITA](https://docs.trustauthority.intel.com/main/articles/articles/ita/tpm-log.html), [MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts), [go-tpm-tools](https://pkg.go.dev/github.com/google/go-tpm-tools/server)). Golden PCRs survive only in homogeneous clouds that learn a baseline on first boot ([Google Shielded VM](https://docs.cloud.google.com/compute/shielded-vm/docs/integrity-monitoring)).
- **Replay alone is not enough.** The TCG `EventType` field is not covered by the PCR digest. For boot-application events the digest is the PE Authenticode hash, not a hash of the event data. A verifier must therefore trust only digests (and data that re-hashes to its digest), and must reject unexpected structure ([go-attestation disclosure](https://github.com/google/go-attestation/blob/master/docs/event-log-disclosure.md)).
- **Keylime is the most complete open-source verifier**, as of 2026-12-01:
  - Latest release is v7.14.3 (2026-07-06).
  - v7.14.0 (2026-02-06) added agent-driven "push" attestation and a stateless `/v2.5/verify/evidence` endpoint.
  - It had a Critical registrar authentication-bypass advisory in 2026 (CVE-2026-1709).
  - Its example measured-boot policy pins per-machine firmware digests, and its bundled EK root store has no AMD or Microsoft (Pluton) roots.

  Sources: [releases](https://github.com/keylime/keylime/releases), [GHSA-4jqp-9qjv-57m2](https://github.com/keylime/keylime/security/advisories/GHSA-4jqp-9qjv-57m2), [example policy](https://github.com/keylime/keylime/blob/master/keylime/mba/elchecking/example.py), [cert store](https://github.com/keylime/keylime/tree/master/tpm_cert_store).
- **systemd changed attestation-relevant behaviour in 2026:**
  - systemd 261 (2026-06-19) added `systemd-pcrosseparator.service`. On boots where systemd's OS measurements are active, it extends "os-separator" into PCRs 0–7, 9 and 12–14 from the initrd. That event is logged only in systemd's userspace log, so a verifier that replays only the firmware log will see mismatches on those boots.
  - systemd 262 (2026-09-22) added `systemd-report` signing with a TPM2 backend that emits quotes, NvPCR attestations and logs. It also persists an EK that is checked against the EK certificate.
  - systemd 263-rc1 (2026-11-27) adds a caller-supplied `--nonce` for report freshness.

  Sources: [systemd NEWS](https://github.com/systemd/systemd/blob/main/NEWS), [unit file](https://github.com/systemd/systemd/blob/main/units/systemd-pcrosseparator.service.in), [releases](https://github.com/systemd/systemd/releases).
- **The standards are still moving.** RATS architecture (RFC 9334) and EAT (RFC 9711, April 2025) are RFCs. AR4SI (-11, 2026-10-31) now has five tiers: none 0, affirming 2, warning 32, contraindicated 96, and a new *incomplete* 127. EAR (-07, 2026-11-27) and CoRIM (-12, in WG Last Call) are still drafts ([AR4SI](https://www.ietf.org/archive/id/draft-ietf-rats-ar4si-11.txt), [EAR](https://www.ietf.org/archive/id/draft-ietf-rats-ear-07.txt), [CoRIM](https://datatracker.ietf.org/doc/draft-ietf-rats-corim/)).
- **EK roots are fragmented.** Primary sources exist for Infineon, Nuvoton and STMicro. Intel PTT uses an online service (older parts, per go-attestation code) or, per forum reports, on-die-CA chains (newer parts). AMD fTPM certificates are served online. Microsoft's signed `TrustedTpm.cab` is the most complete aggregate. Field reports from 2026 show Intel chains missing from Microsoft's own AIK CA trust pool. See §8.
- **Privacy trade-off.** AKs created by rust-keylime and `tpm2_createak` sit under the EK (endorsement hierarchy). The TPM spec leaves clock, reset and firmware counters *un*-obfuscated in quotes signed by such keys. go-attestation places AKs under an owner-hierarchy SRK, which gets per-key obfuscation ([TPM Part 1 §31.3, §36.7](https://trustedcomputinggroup.org/wp-content/uploads/TCG_TPM2_r1p59_Part1_Architecture_pub.pdf), [rust-keylime](https://github.com/keylime/rust-keylime/blob/master/keylime/src/tpm.rs), [go-attestation](https://github.com/google/go-attestation/blob/master/attest/wrapped_tpm20.go)).
- **Recommendation.** Build a small, purpose-built development verifier, `tgos-verify`, on go-attestation / go-eventlog.
  - Its core jobs: EK-chain validation, credential activation, nonce, strict parsing, a semantic policy keyed to EAC's eight published requirements, reference values derived from signed distro artefacts, and EAR/AR4SI output that is clearly labelled as a local check.
  - Use Keylime's one-shot endpoint and elchecking policies as a differential oracle, and Keylime itself for continuous monitoring of the lab fleet.
  - Do not ship Keylime server components to gamers.

---

## Findings

### 1. What the anchor document says, and does not say, about attestation

From [Epic, 2026-10-14](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2):

- **Stated basis.** Epic will use "signed kernel, signed kernel modules, and secure boot with attestation".
- **TPM role.** The TPM lets anti-cheat learn what code ran at boot without itself running at boot. That is remote or local verification of the measured boot record.
- **Requirements.** TPM 2.0 enabled (req 2); Secure Boot with only well-known keys (req 3); measured-boot measurements present (req 4). Requirements 1 and 5–8 are runtime/kernel properties (signed kernel and modules, IOMMU, lockdown, kexec, BPF LSM).
- **FAQ.** Checks happen when a protected game starts. A separate boot entry is fine. Every enrolled MOK must be well-known. A systemd service runs only while the game runs. There is no kernel module.
- **Not specified:**
  - AK provenance (EK certificate chain? an Epic-run AK CA?).
  - The PCR set and hash bank.
  - Nonce or session binding.
  - Whether the firmware event log, MOK list or kernel command line are uploaded or evaluated locally.
  - How each runtime requirement is checked (attested via measurements, or read at runtime by the service and eBPF).
  - Result format.

  No later Epic technical document was found by 2026-12-01. Searches found only community discussion (secondary: [CachyOS forum](https://discuss.cachyos.org/t/new-eac-v2-announcement-brings-better-eac-to-linux-curious-questions/37034)).

**Implication.** TGOS must treat "what EAC checks and how" as a black box. Anything the TGOS verifier says about EAC acceptance is an inference.

### 2. Standards vocabulary (IETF RATS, EAT, AR4SI, EAR, CoRIM, DAA, CHARRA)

**RFC 9334 (RATS architecture)** ([RFC 9334](https://www.rfc-editor.org/rfc/rfc9334)):

- **Roles.** Attester, Verifier, Relying Party, Endorser, Reference Value Provider, Verifier Owner, Relying Party Owner.
- **Artefacts.** Evidence, Endorsements, Reference Values, Attestation Results, and the two Appraisal Policies.
- **Results vs evidence.** Attestation Results are signed by the Verifier, so a Relying Party needs to trust only one entity. Results can be vendor-neutral even when Evidence is device-specific (§8.4).
- **Reference values.** The RFC says these are not necessarily equality "golden values"; any comparison may be used (§4.2).
- **Topologies.** "Passport" and "background-check" models (§5).
- **Freshness (§10).** Three approaches: synchronized timestamps, verifier nonces, and epoch IDs. Nonces give only an approximate epoch. Claims generated at boot and signed later are the signer's responsibility to keep fresh.
- **Privacy (§11).** Evidence reveals device state and possibly PII. The RFC points to Direct Anonymous Attestation as a mitigation.

**EAT – RFC 9711 (April 2025).** A claims-set token encoded as a CWT or JWT ([RFC 9711](https://www.rfc-editor.org/info/rfc9711)).

**AR4SI – draft-ietf-rats-ar4si-11 (2026-10-31, WG document, not an RFC)** ([text](https://www.ietf.org/archive/id/draft-ietf-rats-ar4si-11.txt), [datatracker](https://datatracker.ietf.org/doc/draft-ietf-rats-ar4si/)):

- Defines a *trustworthiness vector* of claims: `instance-identity`, `configuration`, `executables`, `file-system`, `hardware`, `runtime-opaque`, `storage-opaque`, `sourced-data`.
- Each claim is one signed 8-bit value grouped into tiers. Revision -11 has **five** tiers: none, affirming, warning, contraindicated, and the new *incomplete*. Tier labels are none=0, affirming=2, warning=32, contraindicated=96, incomplete=127.
- Standard affirming reasons are 2–31 and non-standard ones are −2…−32. Warnings are 32–95 / −33…−96. Contraindications are 96–127 / −97…−128. Values 1 (unknown evidence) and −1 (verifier malfunction) fall under *incomplete*. Revision -10 (May 2026) had four tiers ([-10](https://www.ietf.org/archive/id/draft-ietf-rats-ar4si-10.html)).
- Useful standard values for TGOS:
  - `configuration` 2 (known, approved configuration), 32 (exposes known vulnerabilities), 96.
  - `executables` 2/3/32/33/96.
  - `hardware` 2 (genuine and supported), 97 (unrecognised although it should be recognised).
  - `instance-identity` 2/96/97.
  - Generic 99 (cryptographic validation of the evidence failed).

**EAR – draft-ietf-rats-ear-07 (2026-11-27)** ([text](https://www.ietf.org/archive/id/draft-ietf-rats-ear-07.txt), [datatracker](https://datatracker.ietf.org/doc/draft-ietf-rats-ear/)):

- An EAT profile for attestation results that carries the AR4SI vector.
- JSON claim names include `eat_profile` ("tag:ietf.org,2026:rats/ear#07"), `iat`, `ear_status`, `ear_status_details`, `ear_verifier_id` {developer, build}, `ear_trustworthiness_vector`, `ear_appraisal_policy_ids`, `eat_nonce` and `submods`.
- The overall `ear_status` must be no better than the worst submodule.
- Datatracker state: "Waiting for Referenced Document". Veraison emits EAR ([Veraison services](https://github.com/veraison/services)).

**CoRIM – draft-ietf-rats-corim-12 (2026-11-01).** A CBOR format for Endorsements and Reference Values. Intended status Proposed Standard; WG state "In WG Last Call" ([datatracker](https://datatracker.ietf.org/doc/draft-ietf-rats-corim/)).

**DAA – draft-ietf-rats-daa-09 (March 2026).** Datatracker shows it in WG Last Call and expired (expiry date 2026-09-03). It frames DAA as a group signature in which the DAA Issuer acts as the Endorser ([draft](https://datatracker.ietf.org/doc/draft-ietf-rats-daa/)).

**RFC 9683 (Dec 2024, Informational)** describes TPM-based remote integrity verification for network devices. **RFC 9684 (CHARRA YANG)** standardises a challenge-response TPM attestation data model. Both are prior art for a "TPM quote + log + RIM" workflow ([RFC 9683](https://www.rfc-editor.org/rfc/rfc9683), [RFC 9684](https://www.rfc-editor.org/rfc/rfc9684)).

### 3. TCG artefacts that a verifier depends on

**TPM 2.0 Library, Part 1 r1.59** ([PDF](https://trustedcomputinggroup.org/wp-content/uploads/TCG_TPM2_r1p59_Part1_Architecture_pub.pdf)):

- **Forgery protection (§9.5.3.2).** A TPM-generated attestation starts with `TPM_GENERATED_VALUE`. The TPM refuses to sign external data with that prefix using a restricted AK, so verifiers must check the magic value.
- **AK certification (§9.5.3.3).** A CA may want proof that an AK is TPM-resident. An EK certificate or Platform Certificate can supply it, and the attestation-CA scheme is the privacy-preserving option.
- **Credential protection (§24).**
  - The credential provider wraps a secret to the EK and binds it to the AK's *name*.
  - The TPM releases it only if that exact object is loaded alongside the EK.
  - The provider never gets proof it could show to anyone else, which preserves privacy.
- **EK identity and privacy (§9.4.3.4).** The EK is unique and verifiable, so it allows aggregation of activity. TCG recommends domain-specific signing keys and Privacy Administrator control.
- **Quote privacy (§31.3, §36.7).** `resetCount`, `restartCount` and `firmwareVersion` in quotes are obfuscated with a per-key value *unless* the signing key is in the Endorsement or Platform hierarchy. Deltas remain observable.
- **qualifyingData (§31.4).** This is the nonce slot for freshness.
- **ECDAA (§31.5).** Anonymous signing empties `qualifiedSigner`.

**TCG EK Credential Profile 2.5 r1.0 (28 Mar 2022)** ([PDF](https://trustedcomputinggroup.org/wp-content/uploads/EK-Credential-Profile-For-TPM-Family-2.0-Level-0-V2.5-R1.0_28March2022.pdf)):

- Low-range EK certificate NV indices: RSA-2048 at `0x01c00002`, ECC P-256 at `0x01c0000a`. Nonce and template indices sit alongside them.
- High-range certificates: `0x01c00012` RSA-2048, `0x01c00014` P-256, `0x01c00016` P-384, and so on.
- Optional **EK certificate chains** (every certificate except the root) are stored as concatenated DER in `0x01c00100`–`0x01c001ff`.

**TCG PC Client Platform Firmware Profile (PFP) 1.06 r52 (Dec 2023)** defines PCR usage and event types. It is the latest PFP found; the PDF returned HTTP 403/404 to automated fetch, so specifics are taken from implementations below ([TCG resource page](https://trustedcomputinggroup.org/resource/pc-client-specific-platform-firmware-profile-specification/)). The EDK2 reference documentation adds three relevant behaviours ([EDK2 Trusted Boot Chain](https://tianocore-docs.github.io/edk2-TrustedBootChain/draft/3_TCG_Trusted_Boot_Chain_in_EDKII.html)):

- Separators are written for PCR 0–6 at ReadyToBoot, and the PCR 7 separator sits between Secure Boot policy and authority measurements.
- Firmware measures the string "UEFI Debug Mode", and per Microsoft requirements the string "DMA Protection Disabled", as `EV_EFI_ACTION` in PCR 7.
- Boot applications are measured into PCR 4 as `EV_EFI_BOOT_SERVICES_APPLICATION`.

**TCG PC Client RIM (v1.1 r11, 2024-04-26) and the RIM Information Model** define OEM-signed reference values for firmware:

- A *Base RIM* (ISO/IEC 19770-2 SWID, signed) references *Support RIMs*, such as a "TCG Event Log Assertion" of expected events and digests.
- A Primary Base RIM must cover at least PCRs 0–7.
- OEMs create RIMs at manufacturing and either store them on the device or publish a URI.

Sources: search summary of [TCG RIM spec](https://trustedcomputinggroup.org/wp-content/uploads/TCG-PC-Client-Reference-Integrity-Manifest-Specification-Version-1.1-Revision-11_pub.pdf) (PDF not fetched); [NSA RIM-Tool, PC RIM](https://nsacyber.github.io/RIM-Tool/background/pc-rim). NSA's HIRS Attestation CA consumes EK certificates, Platform Certificates and RIMs. It describes itself as a proof-of-concept prototype, not for production ([HIRS](https://github.com/nsacyber/HIRS)). No consumer-PC OEM RIM distribution was found **[unverified; search budget exhausted]**.

**TCG Firmware Integrity Measurement (FIM).** TCG's response to the event-log trust disclosure (§5 below) was a new FIM specification plus verification guidance ([go-attestation disclosure](https://github.com/google/go-attestation/blob/master/docs/event-log-disclosure.md); [FIM PDF](https://trustedcomputinggroup.org/wp-content/uploads/TCG_PC_Client_FIM_v1_r40_02dec2020.pdf), not fetched).

### 4. Keylime (state as of 2026-12-01)

**Status and releases** ([GitHub releases](https://github.com/keylime/keylime/releases)):

| Version | Date | Notable changes |
|---|---|---|
| v7.12.0 | 2025-01-21 | Named measured-boot policies; `keylime-policy create measured-boot`; `check_tpm_origin` turned into a warning that no longer blocks registration |
| v7.13.0 | 2025-09-15 | `vendor_db` as logged by newer shim |
| v7.14.0 | 2026-02-06 | Push attestation; push challenge-response authentication; API v2.5 with the one-shot `/verify/evidence` endpoint; Critical security fix |
| v7.14.2 | 2026-05-06 | Moderate security fix GHSA-q8w6-w55c-ccv5; registrar API v3 |
| v7.14.3 | 2026-07-06 | Only policy-relevant PCRs used in event-log verification; qualifying data hashed in `TPM2_Certify` for IAK |

- **Governance.** CNCF Sandbox project since 2020-09-22 ([CNCF](https://www.cncf.io/projects/keylime/)). The Rust agent is the official agent ([rust-keylime README](https://github.com/keylime/rust-keylime)).
- **Critical advisory.** CVE-2026-1709 / GHSA-4jqp-9qjv-57m2, CVSS 9.4, affected 7.12.0–7.13.0. The registrar did not enforce mTLS client certificates, so unauthenticated clients could list, read and delete agents ([advisory](https://github.com/keylime/keylime/security/advisories/GHSA-4jqp-9qjv-57m2)).

**Components** ([design overview](https://keylime.readthedocs.io/en/latest/design/overview.html)):

- **Agent.** Collects quotes and UEFI/IMA logs.
- **Registrar.** Registers agents, collects EKpub, EK certificate and AKpub, and verifies that the AK belongs to the EK using MakeCredential/ActivateCredential.
- **Verifier.** Pull or push model.
- **Tenant.** Includes validation of the EK certificate against a certificate store.
- **AK lifetime.** The agent generates a new AK at every start-up.

**EK handling** ([tenant template](https://github.com/keylime/keylime/blob/master/templates/2.6/tenant.j2), [registrar template](https://github.com/keylime/keylime/blob/master/templates/2.6/registrar.j2)):

- `tpm_cert_store` holds the EK CA directory.
- With `require_ek_cert = False`, the template says an `ek_check_script` must check the EK against a trustworthy allowlist. Its example is a cloud provider's signed list.
- `tpm_identity` selects EK-cert or IAK/IDevID registration.
- **Bundled store contents** (master, via the GitHub API, 51 files): Infineon (IFX/INF), Intel (`INTEL_RT` "TPM EK root cert signing", 2014–2049; `INTEL_I` "TPM EK intermediate for SPTH_EPID_PROD"), Nuvoton (Root CA 0100/1110/1111/2110/2111, NTC EK Root CA 01/02), STMicro plus GlobalSign TPM roots, Nationz, and Alibaba Cloud vTPM ([tpm_cert_store](https://github.com/keylime/keylime/tree/master/tpm_cert_store); subjects inspected with `openssl x509`).
- **Missing from the store:** AMD fTPM roots, Microsoft (Pluton) roots, Nuvoton's newer roots (2112/1210/2210/2211 and "NPCTxxx ECC521 Root CA"), and any obvious Intel on-die-CA (ODCA) root. This is a name-based comparison with [Nuvoton's chain document](https://tmall.nuvoton.com/export/sites/nuvoton/files/security/Nuvoton_TPM_EK_Certificate_Chain_Rev2.1.pdf).
- **Expiry dates to note:** the legacy `IFX TPM EK Root CA` copy (issued by VeriSign) expires 2030-10-24; `NTC TPM EK Root CA 01/02` expire 2032.

**AK hierarchy.** rust-keylime's `create_ak` takes the EK handle as the AK's parent ([tpm.rs](https://github.com/keylime/rust-keylime/blob/master/keylime/src/tpm.rs)). That puts the AK in the endorsement hierarchy, so its quotes carry unobfuscated clock, reset and firmware values (TPM Part 1 §31.3). `tpm2_createak` does the same: its man page says it creates the AK in the endorsement hierarchy ([man page](https://man.archlinux.org/man/extra/tpm2-tools/tpm2_createak.1.en)).

**Measured boot engine "elchecking"** ([docs](https://keylime.readthedocs.io/en/latest/user_guide/use_measured_boot.html)):

- **Why event logs.** The docs say golden PCR values are infeasible at scale because of hundreds of node types and per-machine PCRs (PCR 1 can carry a NIC MAC when net-booting). They recommend the event log, which kernels from about 5.4 expose at `/sys/kernel/security/tpm0/binary_bios_measurements`, together with GRUB ≥2.06 and tpm2-tools ≥5.0.
- **Flow:**
  1. The agent quotes PCRs 0–9 and 11–14 and sends the log.
  2. The verifier replays the log.
  3. The verifier evaluates the policy named by `measured_boot_policy_name` (default `accept-all`).
- **Replay scope.** Replay is limited to the PCRs the policy declares relevant. This lets a policy exclude PCR 11, which `systemd-pcrphase` extends at runtime.
- **Reference states.** Generated with `create_mb_refstate` or `keylime-policy create measured-boot -e <log>` ([keylime-policy](https://keylime.readthedocs.io/en/latest/user_guide/keylime_policy.html)).

**The shipped `example` policy** ([example.py](https://github.com/keylime/keylime/blob/master/keylime/mba/elchecking/example.py)):

- Relevant PCRs are 0–9 and 14.
- It requires Secure Boot enabled.
- `scrtm_and_bios` pins the S-CRTM and firmware-blob digests, which is per-machine golden data.
- PK/KEK/db must be subsets of the reference sets; dbx must be a superset of the required entries; `vendor_db` is optional.
- MokList and MokListX digests (PCR 14) must be in the allowed set.
- Kernel tuples must match: shim, GRUB and kernel Authenticode SHA-256 as PCR 4 `EV_EFI_BOOT_SERVICES_APPLICATION` (the kernel may appear twice), initrd plain SHA-256 in PCR 9, and a regex over the PCR 8 `kernel_cmdline:` string.
- It accepts any PCR 2 drivers, `BootOrder`/`Boot####` variables, SBAT level, and shim authority events.
- It contains workarounds for an edk2 quirk (up to four `EV_PLATFORM_CONFIG_FLAGS`) and a tpm2-tools GUID-parsing bug before v5.2.

**Runtime (IMA) policies** ([IMA docs](https://keylime.readthedocs.io/en/latest/user_guide/runtime_ima.html), [keylime-policy](https://keylime.readthedocs.io/en/latest/user_guide/keylime_policy.html)):

- JSON with `digests`, `excludes`, `keyrings`, `ima-buf`, `verification-keys` (IMA signature keys) and `ima` sections.
- Can be built from a rootfs, initrds, IMA lists, or local and remote RPM repositories (`--remote-rpm-repo`).
- Can be signed with DSSE.
- There is **no** equivalent "build measured-boot reference values from RPMs" path; measured-boot policy is derived from an observed log.

**Push model** ([Red Hat Developer, 2026-04-08](https://developers.redhat.com/articles/2026/04/08/agent-driven-attestation-how-keylimes-push-model-rethinks-remote-integrity); secondary but authored by maintainers):

- Agents make outbound HTTPS calls only, through four phases: register, authenticate, negotiate, submit.
- Proof of possession uses `TPM2_Certify` over a verifier challenge. Each cycle has a fresh quote over a verifier nonce. IMA logs are sent incrementally. `challenge_lifetime=300` s.
- Supported in RHEL 10.2.
- Push mode drops the pull model's secure-payload delivery.

**One-shot endpoint.** `POST /v2.5/verify/evidence` with `"type":"tpm"` takes a nonce, quote, `tpm_ak`, `tpm_ek`, and optional PCR, runtime and measured-boot policies and logs. It returns `valid` plus typed `failures` ([API 2.5](https://keylime.readthedocs.io/en/latest/rest_apis/2_5/verifier.html)). The request carries AK and EK public keys but no activation proof. AK-to-EK binding therefore appears to be the caller's job (inference from the API shape).

**Open question.** It is not established whether Keylime's measured-boot replay consumes systemd's userspace log (`/run/log/systemd/tpm2-measure.log`). That matters for PCRs 0–7 on systemd ≥261 UKI boots (§6). **[unverified]**

### 5. Google go-attestation, go-tpm-tools and go-eventlog

**go-attestation** ([README](https://github.com/google/go-attestation), [pkg page showing v0.6.4, 2026-08-11; the page notes a newer module version exists](https://pkg.go.dev/github.com/google/go-attestation/attest)):

- TPM 2.0 only; Linux is better supported than Windows.
- **Flow.** The client sends the EK, AK attestation parameters and TPM version. The server checks the EK and calls `ActivationParameters.Generate()` (which runs `CheckAKParameters`). The client uses `ActivateCredential` to recover the secret. The server records the AK–EK association ([credential activation doc](https://github.com/google/go-attestation/blob/master/docs/credential-activation.md)).
- **APIs.** `AttestPlatform` quotes all PCR banks. `AKPublic.Verify` / `VerifyAll` check quotes, PCRs and nonce. `ParseEventLog` returns an *unverified* log. `EventLog.Verify` replays it. `ParseSecurebootState` derives `Enabled`, PK/KEK/db/dbx sets, `PostSeparatorAuthority`, `DriverLoadSourceHints` (documented as untrustworthy hints) and **`DMAProtectionDisabled`**.
- **AK parent.** AKs are created under an owner-hierarchy SRK ([wrapped_tpm20.go](https://github.com/google/go-attestation/blob/master/attest/wrapped_tpm20.go)).
- **EK certificates.** Read from NV, or constructed online: Intel `https://ekop.intel.com/ekcertservice/` plus base64url(SHA-256 of the modulus and exponent), and AMD `https://ftpm.amd.com/pki/aia/` plus a hex prefix of SHA-256 over a fixed header, the exponent and the modulus ([tpm.go](https://github.com/google/go-attestation/blob/master/attest/tpm.go)).

**The event-log disclosure** ([doc](https://github.com/google/go-attestation/blob/master/docs/event-log-disclosure.md)) is the key lesson for verifier design:

- Replay authenticates only the PCR index and digest, and sometimes the data. **EventType is not authenticated.**
- An attacker can relabel genuine events to an ignored type (for example `EV_UNUSED`) and append forged events. The relabelled log still replays.
- An attacker can disguise a required `EV_EFI_BOOT_SERVICES_APPLICATION` as an optional type, because BSA and firmware-blob digests are not hashes of their event data.
- TCG confirmed that only digests should drive trust decisions; event data is for debugging.

**go-tpm-tools** v0.4.11 (2026-10-09) ([pkg](https://pkg.go.dev/github.com/google/go-tpm-tools/server), [versions](https://pkg.go.dev/github.com/google/go-tpm-tools?tab=versions), [repo](https://github.com/google/go-tpm-tools)):

- `server.VerifyAttestation` checks the AK, the quote signature, the PCRs and nonce, and the log-vs-PCR replay. It parses the log into a `MachineState` only after those checks, a design intended to stop unverified MachineStates from being used.
- `VerifyOpts` includes `TrustedAKs`, `TrustedRootCerts`/`IntermediateCerts`, `AllowSHA1` (default false), `AllowEFIAppBeforeCallingEvent` and the loader type (GRUB).
- `EvaluatePolicy` checks a `MachineState` against a policy. GCE EK roots are bundled.

**go-eventlog** ([repo](https://github.com/google/go-eventlog)) is the newer, pre-release (v0.*) split-out parser, covering TCG, CEL and CCEL formats. It does **not** verify quotes; integrators must do that first. It vends no reference measurements and has no IMA support.

### 6. systemd: prediction (pcrlock/measure), PCR registry, userspace log, report signing

**PCR registry (UAPI.7)** ([UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/)):

| PCR | Contents |
|---|---|
| 0 | Firmware code; changes on firmware updates |
| 1 | Platform config, including serial/model numbers; systemd-stub also measures SMBIOS types 1, 2 and 11 |
| 2/3 | Option ROMs and their configuration |
| 4 | Boot loader and PE binaries; shim measures what it chain-loads |
| 5 | GPT, loader.conf |
| 7 | Secure Boot state; shim certificates and SBAT |
| 8 | GRUB commands and kernel command line |
| 9 | GRUB-read files including the kernel; the kernel measures LOAD_FILE2 initrds; NvPCR anchors |
| 10 | IMA |
| 11 | UKI sections and boot phases |
| 12 | Kernel command line, credentials, add-ons |
| 13 | sysexts |
| 14 | MOK |
| 15 | machine-id, file-system identity, volume key |

The registry separates two uses of PCRs: *forward-looking* sealing policy and *backward-looking* attestation via logs.

**systemd measurements** ([TPM2_PCR_MEASUREMENTS](https://systemd.io/TPM2_PCR_MEASUREMENTS/)):

- systemd-boot and systemd-stub measure in UEFI. Userspace measurements are appended to the CEL-like `/run/log/systemd/tpm2-measure.log`. By default they happen only when booted through systemd-stub.
- NvPCRs are TPM NV indices of type `TPM2_NT_EXTEND`, anchored by measuring their names into PCR 9 and allowing the first write only from the initrd.

**systemd-pcrosseparator.service (systemd 261, released 2026-06-19)** ([NEWS](https://github.com/systemd/systemd/blob/main/NEWS), [unit](https://github.com/systemd/systemd/blob/main/units/systemd-pcrosseparator.service.in), [pcrphase man](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrphase.service.html)):

- Measures "os-separator" into PCRs 0–7, 9 and 12–14 from the initrd.
- Unit conditions: `ConditionPathExists=/etc/initrd-release` and `ConditionSecurity=measured-os` ([systemd.unit](https://github.com/systemd/systemd/blob/main/man/systemd.unit.xml)). `measured-os` is normally the same as `measured-uki` and can be forced with `systemd.tpm2_measured_os=`.
- NEWS warns that it changes all of those PCRs.
- **Inference:** on GRUB-based default installs the unit should not run; on UKI-based TGOS images it will.

**systemd-pcrlock** ([man, "systemd 262"](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrlock.html)), still marked experimental:

- Combines the firmware log, the userspace log, current PCRs and `*.pcrlock` component definitions with variants.
- Predicts future PCR values only for PCRs whose logs fully match and whose components are all recognised. Unrecognised measurements block prediction.
- Writes a `PolicyOR` / `PolicyPCR` policy to an NV index (`PolicyAuthorizeNV`, TPM 1.38+).
- Default PCRs: 0–5, 7, 11, 13–15.
- Helper verbs: `lock-pe` (PCR 4 digest of a PE binary), `lock-uki` (PCR 4 and 11), `lock-secureboot-policy` / `-authority` (PCR 7), `lock-gpt` (PCR 5), `lock-kernel-cmdline` / `lock-kernel-initrd` (PCR 9), and `cel` (CEL-JSON export).
- v263 allows up to 32 768 alternatives per PCR (NEWS).

**systemd-measure** ([man](https://www.freedesktop.org/software/systemd/man/latest/systemd-measure.html)) pre-computes and signs expected PCR 11 values for a UKI per boot phase. `ukify` calls it. Since v262, `--policyref=` scopes signed policies.

**Attestation features new in systemd 262–263** ([NEWS](https://github.com/systemd/systemd/blob/main/NEWS), [systemd-report man](https://www.freedesktop.org/software/systemd/man/latest/systemd-report.html), [release dates](https://github.com/systemd/systemd/releases)):

- **v262 (2026-09-22):**
  - `systemd-report --sign=` with backends `systemd-report-sign-plain`, `-tsm` (configfs-TSM confidential computing), and **`-tpm2`**, which emits TPM2 PCR quotes, NvPCR attestations and audit-session attestations together with logs and key material.
  - `systemd-tpm2-setup` creates and persists an EK and verifies it against the EK certificate when one is present.
  - SHA-384 and SHA-512 PCR banks are considered when SHA-256 is unavailable.
- **v263-rc1 (2026-11-27):**
  - `--nonce=` so a verifier can check that a signed report answers its request.
  - Multiple AKs with "vouchers".
  - Reports include PCR values, TPM properties and SRK certification, so a verifier can confirm the SRK belongs to the AK's TPM.

These are experimental and fast-moving, but they are the most likely future *standard attester* on systemd distros.

### 7. Commercial and managed verifiers (comparison)

**Microsoft Azure Attestation (MAA), TPM endpoint** ([concepts](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts), [sample policies](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-sample-policies), [policy 1.2](https://learn.microsoft.com/en-us/azure/attestation/policy-version-1-2), [protocol](https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol)):

- **Two pillars.** First validate TPM authenticity: EK/EKCert, then a CA issues an AIK certificate after binding the AIK to the EK. Then validate the boot measurements.
- **Protocol.**
  - The service issues a challenge.
  - The client sends a JWS containing SRTM and DRTM boot logs *and resume logs*, an `aik_cert` (currently only the "aikcert" type), the AIK public key, `current_claim` (a quote over all PCRs that includes the challenge) and `boot_claim` (PCR state at boot).
  - `rp_data` carries the relying party's nonce.
- **Policy v1.2** turns parsed TCG events into claims with JmesPath. Its Secure Boot rule requires *exactly one* `SecureBoot` `EV_EFI_VARIABLE_DRIVER_CONFIG` event in PCR 7 with data `AQ` (true), a structural check that relabelling cannot satisfy by appending a single event.
- **Windows boot claims.** Windows boot components log `EV_EVENT_TAG` "trust boundary" events in PCRs 12, 13, 19 and 20, from which MAA derives `codeIntegrityEnabled`, `testSigningDisabled`, `bootDebuggingDisabled`, `vbsEnabled`, `hvciEnabled`, `iommuEnabled`, ELAM and BitLocker claims.
- **Golden PCR policies** are also possible.
- **Linux.** MAA accepts IMA events, including non-file measurements from kernel 5.15+.

**Lesson for TGOS.** Windows' OS loader *measures semantic security state*; Linux boot chains measure *inputs* (binaries, strings). A Linux verifier has to infer state from inputs plus reference knowledge (§D).

**Windows identity CA.** Windows uses AIKs rather than the EK. Microsoft acts as the identity CA for Windows Hello for Business and issues AIK certificates per device, user and identity provider. Windows can create unique AIKs per scenario to prevent evaluators colluding to track a device ([How Windows uses the TPM](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)). There is no Linux equivalent.

**Intel Trust Authority (ITA)** ([what's new](https://docs.trustauthority.intel.com/main/articles/articles/ita/whats-new.html), [TPM logs](https://docs.trustauthority.intel.com/main/articles/articles/ita/tpm-log.html), [UEFI logs](https://docs.trustauthority.intel.com/main/articles/tpm-uefi-log.html), [RIMs](https://docs.trustauthority.intel.com/main/articles/articles/ita/concept-rims.html)):

- **Timeline.** TPM attestation of physical TPMs and Azure vTPMs, with UEFI and IMA logs, has been GA since Nov 2024. Physical-TPM attestation needs an **ITA-endorsed AK certificate**, provisioned by the client CLI (Sep 2024 notes).
- **Replay.** Every supplied log must pass replay, otherwise an error is returned.
- **Policy model.** ITA argues for asserting event data (for example "SecureBoot enabled") over "fragile" PCR values. Its sample Rego policy matches *any* PCR 7 event named SecureBoot with data `AQ==` and does not show a uniqueness constraint. Whether ITA's parser rejects duplicated or relabelled events is not documented.
- **Banks.** ITA recommends enabling all PCR banks so the log's hash algorithm has a matching bank.
- **RIMs.** Beta in March 2026, GA in June 2026. RIMs are free-form, ITA-signed JSON referenced from policies. Public RIM "domain" names are first-come and explicitly *not verified*, which is a reference-value provenance trap.

**Google**:

- Shielded VM integrity monitoring compares early-boot and late-boot measurements against a baseline derived from the boot image at creation, re-"learned" on request ([docs](https://docs.cloud.google.com/compute/shielded-vm/docs/integrity-monitoring)). This is golden-value TOFU (trust on first use) in a homogeneous fleet.
- go-tpm-tools is Google's library side (§5).

**Veraison**, a Confidential Computing Consortium project ([CCC](https://confidentialcomputing.io/2022/05/31/the-ccc-welcomes-the-veraison-project/), [services](https://github.com/veraison/services), [overview](https://github.com/veraison/docs/blob/main/project-overview.md)):

- Separate Provisioning (CoRIM endorsements and trust anchors) and Verification (EAR output) APIs, with OPA/Rego appraisal.
- TPM support is limited to the EnactTrust and Parsec-TPM token formats, not PC-Client UEFI event-log appraisal.
- The Docker deployment is documented as development-only and not for production use.
- Useful as a reference for EAR and CoRIM handling, not as a verifier for TGOS.

### 8. Where to get TPM manufacturer EK roots

| Source | What it gives | Notes and caveats |
|---|---|---|
| Microsoft `TrustedTpm.cab` | Aggregate of TPM vendor roots and intermediates, Authenticode-signed; installs into `TrustedTPM_RootCA` / `TrustedTPM_IntermediateCA` stores. Download: `https://go.microsoft.com/fwlink/?linkid=2097925` ([MS Learn](https://learn.microsoft.com/en-us/windows-server/security/guarded-fabric-shielded-vm/guarded-fabric-install-trusted-tpm-root-certificates)) | Most complete aggregate. Verify the cab signature before use and keep a provenance record. A forum report (May 2026) says some Intel ODCA issuing CAs are absent from Microsoft's own AIK-CA trust pool (secondary: [Intel community](https://community.intel.com/t5/Mobile-and-Desktop-Processors/Microsoft-Azure-AIK-CA-rejects-EK-signed-by-Intel-ODCA-2-CSME-P/m-p/1747584)). |
| Infineon OPTIGA TPM PKI | RSA/ECC Root CAs (`OptigaRsaRootCA`, `OptigaEccRootCA`, newer `OptigaRSARootCA2` / `OptigaECCRootCA2`), around 190 Manufacturing CA and CRL links on `pki.infineon.com` ([Infineon page](https://www.infineon.com/design-resources/platforms/optiga-software-tools/optiga-tpm-and-trust-certificates)) | Several root generations. The legacy "IFX TPM EK Root CA" is VeriSign-issued and expires 2030 (Keylime copy). |
| Nuvoton | Chain document Rev 2.1 (2023-08-02): new `NPCTxxx ECC521 Root CA` with ECC384 Leaf CAs (2023), plus legacy roots 2210/2211/1111/2111/2112/1210 and others, each with AIA URLs under `https://www.nuvoton.com/security/NTC-TPM-EK-Cert/` and thumbprints ([PDF](https://tmall.nuvoton.com/export/sites/nuvoton/files/security/Nuvoton_TPM_EK_Certificate_Chain_Rev2.1.pdf)) | Some AIA filenames contain spaces. Check thumbprints. Keylime lacks several of these roots. |
| STMicroelectronics | TN1330 Rev 4 (2025-04-08): GlobalSign TPM Root CA / ECC Root CA chains (`secure.globalsign.com/cacert/gstpmroot.crt`, `tpmeccroot.crt`, `stmtpmekroot.crt`, intermediates) and ST-hosted `STSAFE RSA/ECC Root CA 02` (`sw-center.st.com/STSAFE/...`) ([TN1330](https://www.st.com/resource/en/technical_note/tn1330-st-trusted-platform-module-tpm-endorsement-key-ek-certificates-stmicroelectronics.pdf)) | Maps intermediates to product sales types. |
| Intel PTT (fTPM) | (a) EKOP online service `https://ekop.intel.com/ekcertservice/` keyed by a hash of the EK ([go-attestation](https://github.com/google/go-attestation/blob/master/attest/tpm.go)), presumably chaining to Intel "TPM EK root cert signing" (Keylime ships this root with an "SPTH_EPID_PROD" intermediate; chain inferred, **[unverified]**). (b) Newer parts: on-die CA (ODCA) chains such as `CSME ADL PTT 01SVN` → `CSME ADL SVN01 Kernel CA` → `CSME ADL ROM CA` → `ODCA 2 CSME P_ADL … Issuing CA` (forum reports), with intermediates read from NV `0x01c00100`, consistent with the TCG chain indices ([Intel forum](https://community.intel.com/t5/Processors/How-to-verify-an-Intel-PTT-endorsement-key-certificate/m-p/1629392), secondary) | The ODCA root download location was **not found** in a primary Intel source **[unverified]**. Intel's EK certificate policy statement exists at `trustedservices.intel.com/content/CRL/ekcert/EKcertPolicyStatement.pdf` (not read). Users report 404s from the EK service for some keys (secondary). |
| AMD fTPM | EK certificate fetched from `https://ftpm.amd.com/pki/aia/<id>` ([go-attestation](https://github.com/google/go-attestation/blob/master/attest/tpm.go)). The EK certificate's AIA points to its chain (forum, secondary) | AMD root names and URLs were **not found** in an AMD primary source **[unverified]**. Not in Keylime's store. faulTPM shows the fTPM state of Zen 2/3 parts can be fully extracted with physical access (§9). |
| Microsoft Pluton (some AMD and newer platforms) | A user report says AMD-platform root certificates list manufacturer "Microsoft" ([Framework forum](https://community.frame.work/t/tinkering-with-tpm2-device-attestation/78712), secondary) | Treat as **[unverified]**. Expect roots in `TrustedTpm.cab`. |
| Keylime `tpm_cert_store` | Convenient PEM set: Infineon, Intel (EKOP-era), Nuvoton (older), ST/GlobalSign, Nationz, Alibaba vTPM ([GitHub](https://github.com/keylime/keylime/tree/master/tpm_cert_store)) | Incomplete for consumer PCs (no AMD, Pluton or ODCA; partial Nuvoton). |
| Retrieval tooling | `tpm2_getekcertificate` reads TCG NV indices or the vendor hosting server ([man page](https://man.archlinux.org/man/extra/tpm2-tools/tpm2_getekcertificate.1.en), via search summary); go-attestation `EKCertificates()` | Always re-derive the EK public key from the TCG template inside the TPM and compare it with the certificate. systemd 262 now does this before persisting an EK (NEWS). |

### 9. Attacks and limits that bound what a verifier can conclude

- **Event relabelling and append attacks** on logs: §5. Root on the machine can extend any non-locality-restricted PCR after boot, so policies must be robust to *appended* events.
- **Empty-PCR firmware bugs (CVE-2021-42299, "TPM Carte Blanche").** If firmware fails to measure into PCRs 0–7, an attacker can extend fake values that match a genuine-looking log and fool remote attestation. fwupd's HSI checks for empty PCRs and PCR 0 reconstruction ([fwupd HSI](https://fwupd.github.io/libfwupdplugin/hsi.html)). A remote verifier cannot detect this on an affected model; it can only deny-list models.
- **S3 sleep PCR reset (CVE-2018-6622).** A firmware defect clears TPM state on S3 resume, letting local users overwrite static PCRs and defeat remote attestation ([USENIX Sec '18](https://www.usenix.org/conference/usenixsecurity18/presentation/han), [NVD](https://nvd.nist.gov/vuln/detail/CVE-2018-6622)). fwupd also flags S3 and suspend-to-idle settings.
- **fTPM extraction (faulTPM).** Voltage fault injection on AMD Zen 2/3 exposes the complete internal fTPM state; it needs physical access and inexpensive hardware (press estimates around US$200; secondary) ([arXiv 2304.14717](https://arxiv.org/abs/2304.14717); AMD [AMD-SB-4005](https://www.amd.com/en/corporate/product-security/bulletin/AMD-SB-4005), CVE-2023-20589). An extracted EK seed or AK lets a cheater forge quotes that verify as that TPM.
- **dTPM bus interposers (TPM Genie etc.)** can substitute PCR extends or reset the TPM. Linux has HMAC/encrypted sessions plus "null primary" key certification to detect this ([kernel TPM security](https://docs.kernel.org/security/tpm/tpm-security.html)). However, `CONFIG_TCG_TPM2_HMAC` defaults to **n** in mainline (7.4-rc5) ([Kconfig](https://github.com/torvalds/linux/blob/master/drivers/char/tpm/Kconfig), [Makefile](https://github.com/torvalds/linux/blob/master/Makefile)).
- **Timing side channels** in some TPM ECDSA implementations (TPM-Fail, 2019; [tpm.fail](https://tpm.fail/), not re-read this session) argue for RSA or current-firmware ECC AKs.
- **Boot-time vs run-time.** Measured boot proves what *started*. After kexec, the original log and PCRs remain while a different kernel runs, which is why EAC requires kexec disabled ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)). Runtime state such as lockdown, IOMMU and LSMs is attestable only via (a) measured boot *configuration* for one-way latches, or (b) runtime measurement (IMA) or the anti-cheat's own checks.
- **Relay ("cuckoo") attacks.** A quote proves the state of *a* TPM, not that it is *this* gaming session's machine. Binding needs a TPM-resident session key certified by the AK (`TPM2_Certify`, as Keylime's push model uses for proof of possession) and periodic re-quotes. It still cannot rule out a fully relayed session. This is inferred from the protocol design, not documented by EAC.

---

## Requirements discovered

Scope: attestation-plumbing requirements a TGOS verifier must satisfy or check. Most derive from EAC's requirements 2–4 and the FAQ; others are correctness preconditions for attesting requirements 1 and 5–8. Category = primary category (secondary in brackets). Default-status cells marked **[unverified]** are expectations, not checked facts.

| # | Requirement | Required by + URL | Category | Windows mechanism | Linux equivalent | Default status: Fedora / Bazzite / Ubuntu | How to verify independently |
|---|---|---|---|---|---|---|---|
| 1 | Genuine TPM 2.0 with an EK certificate that chains to a manufacturer root; EK in the certificate equals the EK re-derived from the TCG template | EAC req 2 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)); TPM authenticity pillar ([MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts)) | publisher_authorization (vendor must trust EK roots) [platform: TPM enabled in firmware] | EKCert validated against TrustedTpm roots; Microsoft AIK CA ([MS Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)) | `tpm_tis`/`tpm_crb` driver; EK certificate at NV `0x01c00002`/`0x01c0000a`/high range, or vendor online service ([TCG EK profile](https://trustedcomputinggroup.org/wp-content/uploads/EK-Credential-Profile-For-TPM-Family-2.0-Level-0-V2.5-R1.0_28March2022.pdf)) | Hardware/firmware-dependent on all three; TPM driver present in all three kernels **[unverified per-distro config]** | `tpm2_getekcertificate` → `openssl verify` against vendor roots (§8); `tpm2_createek` and compare public keys |
| 2 | AK bound to that EK: restricted signing key with `fixedTPM`/`fixedParent`/`sensitiveDataOrigin`, proven by MakeCredential/ActivateCredential (or an AK certificate) | Implied by "secure boot with attestation" ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)); TPM Part 1 §24 ([PDF](https://trustedcomputinggroup.org/wp-content/uploads/TCG_TPM2_r1p59_Part1_Architecture_pub.pdf)) | publisher_authorization (vendor runs EK validation / AK CA) | `aik_cert` from Microsoft identity CA, sent to MAA ([protocol](https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol)) | No OS-provided AK CA. Keylime registrar; go-attestation `ActivationParameters`; systemd ≥262 persists a verified EK ([NEWS](https://github.com/systemd/systemd/blob/main/NEWS)) | Not provided by any of the three | Round-trip `tpm2_makecredential` / `tpm2_activatecredential` (or go-attestation) with a fresh secret |
| 3 | Firmware TCG event log exposed, crypto-agile, with an active SHA-256 bank, replaying exactly to quoted PCRs; no empty firmware PCRs | EAC req 4 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)); ITA replay requirement ([ITA](https://docs.trustauthority.intel.com/main/articles/tpm-uefi-log.html)) | platform_security_deficiency (firmware/OEM quality) | `Tbsi_Get_TCG_Log_Ex` SRTM/DRTM and resume logs ([MAA protocol](https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol)) | `/sys/kernel/security/tpm0/binary_bios_measurements` (kernels ≥5.4 per [Keylime](https://keylime.readthedocs.io/en/latest/user_guide/use_measured_boot.html)) | Expected exposed on all three **[unverified]**; bank and log quality firmware-dependent | `tpm2_eventlog` vs `tpm2_pcrread sha256`; `systemd-pcrlock log`; fwupd HSI "Empty PCR" and "PCR0 reconstruction" ([fwupd](https://fwupd.github.io/libfwupdplugin/hsi.html)) |
| 4 | Every boot stage measured: shim (PCR 4/7/14), GRUB (PCR 8/9) or systemd-stub (PCR 11/12/13), kernel EFI stub (PCR 9 initrd tag `0x8F3B22EC`, LoadOptions tag `0x8F3B22ED`) | EAC req 4 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | platform_security_deficiency | bootmgr/winload measurements plus `EV_EVENT_TAG` trust-boundary events ([MAA samples](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-sample-policies)) | [shim README.tpm](https://github.com/rhboot/shim/blob/main/README.tpm); [UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/); kernel stub ([initrd commit](https://github.molgen.mpg.de/mariux64/linux/commit/f046fff8bc4c4d8f8a478022e76e40b818f692df), [LoadOptions patch](https://lkml.indiana.edu/hypermail/linux/kernel/2209.2/00156.html)) | Fedora: shim plus GRUB TPM patches (per shim README). Bazzite: Fedora-derived **[unverified]**. Ubuntu: shim yes; GRUB PCR 8/9 **[unverified]** | Parse log: shim, GRUB and kernel BSA events in PCR 4; `EV_IPL` in 8/9; MokList in 14 |
| 5 | Secure Boot on, with every authority used being well-known, read from PCR 7 (SecureBoot=1 exactly once before separator; PK/KEK/db/dbx; db authority for shim; shim `vendor_db`/"Shim"/MokListRT authorities for GRUB/kernel); no "UEFI Debug Mode" event | EAC req 3 and key list ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | publisher_authorization (Epic's well-known key list) [platform: SB enabled] | MAA `secureBootEnabled` (exactly one `SecureBoot` event, data true) ([MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts)) | PCR 7 firmware events plus shim authority events ([shim README.tpm](https://github.com/rhboot/shim/blob/main/README.tpm)); go-attestation `ParseSecurebootState` | SB state is a user firmware setting; all three boot via shim with SB **[unverified per distro]** | `mokutil --sb-state`; go-attestation SecurebootState; Keylime example policy as oracle |
| 6 | All enrolled MOKs well-known; raw MokList disclosed and bound to PCR 14 | EAC FAQ ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | publisher_authorization (key recognition) [platform: attester must export the list] | n/a (no MOK on Windows) | shim measures MokList, MokListX and MokSBState into PCR 14; event data is only the name, so the raw list must be supplied and hashed ([shim README.tpm](https://github.com/rhboot/shim/blob/main/README.tpm); [Keylime example](https://github.com/keylime/keylime/blob/master/keylime/mba/elchecking/example.py)) | Depends on user-enrolled keys (DKMS/akmods/ublue) **[see other research]** | `mokutil --list-enrolled`; hash MokListRT and compare with the PCR 14 MokList event digest |
| 7 | Kernel command line measured and containing required tokens (lockdown integrity, IOMMU on without passthrough, kexec disabled, LSM list including `bpf`) | EAC reqs 5–8 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | platform_security_deficiency | Boot debugging, test signing and IOMMU-required logged as `EV_EVENT_TAG` ([MAA samples](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-sample-policies)) | GRUB PCR 8 `kernel_cmdline:`; kernel stub PCR 9 LoadOptions; systemd-boot/stub PCR 12 | Default cmdlines lack these tokens **[see R-lockdown/kexec/IOMMU research]** | Recompute each string event's digest from its data; compare with `/proc/cmdline` (as a hint only) |
| 8 | Kernel and initrd identity resolvable to a known build, so compiled-in defaults (lockdown, module signature enforcement, kexec, LSM list) are known; initrd reproducible | EAC reqs 1, 6–8 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | platform_security_deficiency (distro must publish reference values) [publisher: vendor must ingest them] | Microsoft-signed OS loader and kernel; code-integrity events | PCR 4 kernel Authenticode; PCR 9 file hash; UKI PCR 11 via `systemd-measure` | Kernels come from signed packages on all three. Fedora Workstation and Ubuntu generate initrds locally (unpredictable digest) **[unverified]**. Bazzite/Atomic initrd built into the image **[unverified]** | `pesign -h -i vmlinuz` vs PCR 4 digest ([pesign](https://man.archlinux.org/man/pesign.1.en)); `sha256sum initramfs` vs PCR 9; `systemd-measure calculate` |
| 9 | Firmware did not log "DMA Protection Disabled" (PCR 7 `EV_EFI_ACTION`) | EAC req 5, firmware half ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | platform_security_deficiency (firmware/OEM) | Kernel DMA Protection; MAA `iommuEnabled` claim | Same firmware event ([EDK2](https://tianocore-docs.github.io/edk2-TrustedBootChain/draft/3_TCG_Trusted_Boot_Chain_in_EDKII.html)); go-attestation `DMAProtectionDisabled` ([pkg](https://pkg.go.dev/github.com/google/go-attestation/attest)) | Firmware-dependent; OEM compliance with logging this event **[unverified]** | Parse PCR 7 `EV_EFI_ACTION`; fwupd HSI "DMA protection" and "Pre-boot DMA protection" |
| 10 | Freshness and session binding: verifier nonce in `TPM2_Quote` `qualifyingData`; `resetCount`/`restartCount` tracking; optional AK-certified session key | RFC 9334 §10 ([RFC](https://www.rfc-editor.org/rfc/rfc9334)); TPM Part 1 §31.4 | publisher_authorization (vendor protocol; no OS gap) | MAA challenge plus `rp_data`; `boot_claim` and `current_claim` | `TPM2_Quote` extraData; Keylime push model `TPM2_Certify` proof of possession; `systemd-report --nonce` (263-rc1) | n/a (protocol) | Negative tests: stale quote, wrong nonce, replayed quote |
| 11 | Userspace PCR measurements accounted for: systemd `tpm2-measure.log`, os-separator in PCRs 0–7/9/12–14 (systemd ≥261, measured-os boots), boot phases in PCR 11 | Correct verification of EAC req 4 on UKI systems ([NEWS](https://github.com/systemd/systemd/blob/main/NEWS)) | platform_security_deficiency (verifier/attester tooling) | n/a (Windows logs OS measurements in the TCG log) | `/run/log/systemd/tpm2-measure.log` ([systemd](https://systemd.io/TPM2_PCR_MEASUREMENTS/)) | GRUB-based defaults likely do not trigger measured-os units (inferred from [unit conditions](https://github.com/systemd/systemd/blob/main/units/systemd-pcrosseparator.service.in)) | `systemd-pcrlock log` (combined replay); `systemctl status systemd-pcrosseparator` |
| 12 | Measured boot stays meaningful after boot: kexec disabled by a *measured* latch; no S3 PCR-reset firmware bug; no empty-PCR bug | EAC req 7 ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)); [CVE-2018-6622](https://nvd.nist.gov/vuln/detail/CVE-2018-6622); CVE-2021-42299 ([fwupd](https://fwupd.github.io/libfwupdplugin/hsi.html)) | platform_security_deficiency | No kexec; MAA receives S3/S4 resume logs | `kexec_load_disabled` latch set from measured config (mechanism **[see R-kexec]**); fwupd HSI | Kexec enabled by default **[unverified]** | `sysctl kernel.kexec_load_disabled`; fwupd HSI suspend and empty-PCR checks |
| 13 | Privacy-preserving device identity: unlinkable AKs per relying party, minimised event data, explicit consent for EK disclosure | TPM Part 1 §9.4.3.4 and §31.3; RFC 9334 §11 (not an EAC requirement) | publisher_authorization (vendor must accept a privacy-CA or per-RP AK model) | Microsoft identity CA; per-scenario AIKs ([MS Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)) | None by default; SRK-parented AKs (go-attestation); DAA not deployed | n/a | Inspect the attester payload; confirm the AK hierarchy (`tpm2_readpublic`) |
| 14 | Distro-published reference values (signed digests of shim, GRUB, kernel and initrd/UKI) for semantic appraisal | Needed to attest EAC reqs 1/4 semantically; EAC itself keys on signers ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)) | platform_security_deficiency (distro engineering) [publisher: vendor ingestion] | Microsoft-signed components; OEM PC Client RIMs (firmware) | `systemd-pcrlock lock-pe`/`lock-uki`, `systemd-measure`; keylime-policy (IMA only); CoRIM | No distro measured-boot reference manifests found **[unverified]** | Recompute Authenticode from the signed package and compare with the log |

---

## Engineering implications for TGOS

### A. Why event-log replay plus semantic policy beats golden PCRs on consumer PCs

| PCR | Why a golden value fails on consumer PCs | Recommended treatment in TGOS policy |
|---|---|---|
| 0 | Differs per OEM model and BIOS version; changes on every firmware update ([UAPI.7](https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/)) | Replay only. Structural sanity: S-CRTM/version events, separator present. Optional deny-list of known-bad firmware. |
| 1 | SMBIOS serial and model, microcode, boot variables; can include a NIC MAC ([Keylime](https://keylime.readthedocs.io/en/latest/user_guide/use_measured_boot.html)); privacy-sensitive | Replay only. Ask the attester for digests only (drop event data). |
| 2/3 | Depends on add-in cards (GPU option ROMs) | Replay only (Keylime's example also accepts any PCR 2 drivers). |
| 4 | Changes with every shim, GRUB or kernel update | Each `EV_EFI_BOOT_SERVICES_APPLICATION` digest must be in the TGOS reference-value set *or* be attributable to a well-known signer through PCR 7 authorities. |
| 5 | GPT disk GUIDs are unique per install | Replay only; privacy-sensitive. |
| 7 | OEM PK/KEK/db, dbx update level, Microsoft 2011→2023 UEFI CA rollover, shim authorities | Semantic checks: SecureBoot=1 (exactly once, before the separator); authorities used ∈ well-known; dbx/SBAT not older than a minimum; no "UEFI Debug Mode" or "DMA Protection Disabled". Coordinate the CA rollover with the relevant research note. |
| 8/9 | grub.cfg and locally built initrds differ per machine | Command-line token policy. Initrd digest ∈ reference values only for image-built initrds or UKIs; otherwise `executables` = warning. |
| 11/12/13 | Predictable only for UKIs | Compare with `systemd-measure` predictions from reference values; merge the userspace log. |
| 14 | User-enrolled MOKs | Digest must equal the hash of the supplied MokList; every certificate ∈ well-known (EAC FAQ). |
| 15 | machine-id, file-system identity | Do not require; privacy. |

Prior art agrees with this split: Keylime calls static PCR values fragile and prefers its log policy engine; ITA makes the same argument about raw PCRs; MAA derives claims from the log; and pcrlock refuses to predict PCRs containing unrecognised measurements ([Keylime](https://keylime.readthedocs.io/en/latest/design/overview.html), [ITA](https://docs.trustauthority.intel.com/main/articles/articles/ita/tpm-log.html), [MAA](https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts), [pcrlock](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrlock.html)).

### B. Verifier protocol for the TGOS development verifier

**1. Enrollment (once per machine; optional per relying party).**

1. The attester sends the EK certificate(s) from NV, or fetches them from the Intel or AMD service, together with the EK public key re-derived from the TCG template and the AK public area.
2. The verifier validates the EK chain against the curated root store (§F).
3. The verifier checks that the certificate's key equals the re-derived EK public key.
4. The verifier checks the AK attributes: restricted signing key; `fixedTPM`, `fixedParent`, `sensitiveDataOrigin`; SHA-256 name algorithm; no decrypt.
5. The verifier runs `MakeCredential(EKpub, Name(AK), secret)`. The client answers with `ActivateCredential` ([TPM Part 1 §24](https://trustedcomputinggroup.org/wp-content/uploads/TCG_TPM2_r1p59_Part1_Architecture_pub.pdf); [go-attestation](https://github.com/google/go-attestation/blob/master/docs/credential-activation.md)).
6. The verifier records the binding, or issues a short-lived, development-only AK certificate in privacy-CA style that omits EK identifiers.

Create the AK under the owner-hierarchy SRK (go-attestation style), not under the EK, so quote clock and firmware fields are obfuscated per key.

**2. Per-launch attestation (mirrors EAC's "check at game start").**

1. The verifier issues a single-use, 32-byte random nonce with a short TTL.
2. The client calls `TPM2_Quote` on the SHA-256 bank: PCRs 0–9 and 11–14 (plus 10 if IMA is used). Set `qualifyingData = H(nonce ‖ session-pubkey ‖ protocol-label)`, where the session key is TPM-resident and certified by the AK via `TPM2_Certify`.
3. The client sends:
   - the quote, signature and PCR values;
   - the firmware log;
   - systemd's userspace log;
   - raw `MokListRT` / `MokListXRT`;
   - optionally the IMA log, digests-only for privacy-sensitive PCRs.
4. The verifier checks, in order:
   - the AK signature and `TPM_GENERATED_VALUE` magic, quote type, `extraData`, and PCR digest;
   - `clockInfo.safe`, and `resetCount`/`restartCount` deltas against the previous quote (a reboot or S3 resume forces a full re-attestation);
   - replay of *both* logs into every policy-relevant PCR, with an exact match required;
   - strict parsing (§C);
   - the semantic policy (§D);
   - then emits an EAR result (§G).

RFC 9334 §10 nonce semantics apply ([RFC 9334](https://www.rfc-editor.org/rfc/rfc9334)).

**3. Attester choice.** For v0, a small client built on go-attestation or tpm2-tools. Track `systemd-report-sign-tpm2` (systemd ≥262; nonce support in 263) as the long-term standard attester, once its format stabilises ([NEWS](https://github.com/systemd/systemd/blob/main/NEWS)).

### C. Strict event-log processing rules (the parser is the attack surface)

1. **Never parse before verifying.** Verify the quote, then replay, then parse (go-tpm-tools design).
2. **Trust only what is authenticated.** Trust digests. Trust event data only where `digest == H(data)` under the spec-defined canonicalisation (variables, GRUB strings, tagged events). Treat BSA device paths, firmware-blob descriptions and driver-load hints as untrusted ([disclosure](https://github.com/google/go-attestation/blob/master/docs/event-log-disclosure.md)).
3. **Enforce a grammar per PCR, deny-by-default:**
   - Known event types only.
   - Exactly one `SecureBoot`, `PK`, `KEK`, `db` and `dbx` event in PCR 7, all before the PCR 7 separator.
   - Separators present in PCRs 0–7.
   - After the separator, only the expected authority events.
   - No `EV_UNUSED` or other unknown types anywhere.
   - Reject logs where any relevant PCR fails replay.
4. **Reject SHA-1-only logs.** go-tpm-tools does not allow SHA-1 by default. Require that the quoted bank matches the log's algorithm (ITA's guidance on enabling banks).
5. **Accept appended OS-phase events only at known positions:** systemd os-separator, phases and NvPCR anchors. Treat anything appended after the initrd phase as runtime information, not boot configuration.
6. **Use battle-tested parsers.** Use go-attestation / go-eventlog rather than a new parser. Run Keylime elchecking as a second opinion. Known quirks include the edk2 `EV_PLATFORM_CONFIG_FLAGS` repetition, the tpm2-tools pre-5.2 GUID bug, and the kernel measured twice ([Keylime example](https://github.com/keylime/keylime/blob/master/keylime/mba/elchecking/example.py)).

### D. Mapping EAC's eight published requirements to attestable evidence

| EAC requirement | Can a TPM quote plus logs prove it? | How the TGOS verifier evaluates it |
|---|---|---|
| 1 Signed kernel and modules (well-known keys) | Kernel: yes, via PCR 4 digest and PCR 7/shim authorities. Modules: only indirectly | Kernel digest ∈ reference values, or verified by a well-known authority. Module policy is inferred from kernel build config (`module.sig_enforce`, lockdown) plus MokList contents, since modules load at runtime. |
| 2 TPM 2.0 enabled | Yes | EK chain plus activation → AR4SI `hardware` = 2, `instance-identity` = 2. |
| 3 Secure Boot, well-known keys only | Yes (PCR 7) | §C grammar plus authority allowlist (well-known list). |
| 4 Measured boot present | Yes | All stages present (§A); replay succeeds. |
| 5 IOMMU on in firmware and kernel, no passthrough (non-handheld) | Partly: firmware "DMA Protection Disabled" event; kernel command line | Command-line tokens plus absence of the firmware event. Runtime IOMMU state is not measured, so the result is a warning unless a measured posture event exists. |
| 6 Lockdown integrity explicitly at boot | Yes, if on the measured command line (one-way latch) | Command-line token in PCR 8/9/12. |
| 7 kexec disabled at boot | Only if disabled via measured configuration | Measured latch (command-line sysctl or measured initrd configuration; see the kexec research note). Otherwise the result cannot be affirmed. |
| 8 BPF LSM active | Yes via the measured `lsm=` command line or a known kernel config | Command-line or kernel-config inference. Runtime confirmation is the vendor service's job. |

Platform gap, fixable by OS engineering: Linux lacks Windows-style *semantic* boot-security events (§7). A TGOS proposal, not prior art, is a measured **security-posture event** emitted from the measured initrd before any untrusted code runs, via `systemd-pcrextend` into an NvPCR or PCR. It would record observed lockdown, `kexec_load_disabled`, active LSMs, IOMMU mode and module enforcement. The verifier accepts it only if the initrd digest is a known reference value and the event precedes the "leave-initrd" phase marker. Later root activity can only append, not erase ([systemd phases](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrphase.service.html)). Make this design choice jointly with the lockdown, kexec and IOMMU research.

### E. Reference Value Provider (RVP) pipeline: expected Authenticode digests from signed distro artefacts

1. **Acquire** artefacts only from the distro's signed channels: Fedora RPMs verified by RPM signature and signed repository metadata; Ubuntu `.deb` files verified via InRelease; Bazzite / Universal Blue images verified by their image signatures **[mechanism unverified]**. Packages: `shim-x64`, `grub2-efi-x64`, `kernel-core`, and the Ubuntu and ublue equivalents.
2. **Verify the PE signature chain** on each EFI binary (Microsoft UEFI CA for shim; distro CA for GRUB and kernel). Record the signer, because the anti-cheat model is signer-based ([Epic](https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2)).
3. **Compute the Authenticode PE image hash** in SHA-256 (and SHA-384 if needed) with `pesign -h` ([pesign](https://man.archlinux.org/man/pesign.1.en)) or `systemd-pcrlock lock-pe` ([pcrlock](https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrlock.html)).
   - Authenticode excludes the checksum field, the certificate-table directory entry and the certificate table, so signed and unsigned builds hash the same ([Microsoft PE format, App. A](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)).
   - shim extends exactly this hash into PCR 4 for the binary it loads ([shim README.tpm](https://github.com/rhboot/shim/blob/main/README.tpm)).
   - Keylime's example expects shim, GRUB and kernel Authenticode digests in PCR 4 ([example.py](https://github.com/keylime/keylime/blob/master/keylime/mba/elchecking/example.py)).
4. **Also emit** the plain SHA-256 of the kernel and initrd files (GRUB PCR 9, and the kernel stub initrd tag) and `systemd-measure` PCR 11 predictions for UKIs.
5. **Flag known-bad builds** (vulnerable shim/GRUB generations; SBAT level). A machine whose dbx is not updated but which boots a revoked binary can still be contraindicated by digest.
6. **Publish** a signed, versioned manifest: v0 as signed JSON; migrate to CoRIM once -12 stabilises ([CoRIM](https://datatracker.ietf.org/doc/draft-ietf-rats-corim/)). Each entry carries provenance (distro, package NEVRA or version, path, signer, digests).
   - Bind manifest signing keys to the distro identity. ITA's warning that public RIM domains are unverified illustrates the namespace-squatting risk ([ITA RIMs](https://docs.trustauthority.intel.com/main/articles/articles/ita/concept-rims.html)).
7. **Initrd predictability.** TGOS should ship image-built initrds or UKIs. Locally generated initrds make PCR 9 unverifiable except by structure.
8. **Firmware reference values** are out of TGOS's reach. OEM PC Client RIMs exist in principle, but no consumer distribution was found **[unverified]**. Do not depend on PCR 0 values.

### F. EK root store management

- **Build** a curated store from vendor PKIs (§8), Microsoft `TrustedTpm.cab` (verify its signature; track updates) and Keylime's store. Record provenance and thumbprints per certificate. Fetch CRLs where offered (Infineon).
- **Plan for expiries** (IFX legacy root 2030; NTC roots 2032) and new generations (Infineon Root CA 2; Nuvoton ECC521).
- **Online lookups.** For Intel EKOP and AMD fTPM, the *attester* fetches the certificate and the verifier validates the chain. Never accept a certificate without chain validation and a matching EK public key.
- **Missing chains.** Treat an EK with no verifiable chain (for example an unknown ODCA issuing CA) as AR4SI `hardware` = 97 (unrecognised although it should be recognised), not as a pass.

### G. Labelling: never confuse "locally verified" with "vendor accepted"

- **Use EAR** (draft-07) with:
  - `ear_verifier_id` = {developer: "TGOS project – development verifier", build: "tgos-verify x.y"};
  - `ear_appraisal_policy_ids` = ["tgos:dev:eac-v2-published-requirements:v0.N"];
  - `ear_status_details` that always include the sentence "Local TGOS self-check; not an Easy Anti-Cheat / BattlEye / RICOCHET determination".

  ([EAR](https://www.ietf.org/archive/id/draft-ietf-rats-ear-07.txt)).
- **Add a separate private claim** `tgos_vendor_acceptance` with values `not-evaluated` (default), `observed-accepted` or `observed-rejected`. Populate it only from *observed* outcomes of launching a protected title (for example the Fortnite pilot), stored as distinct evidence with date and title. Never derive it from the local policy.
- **Use AR4SI's incomplete tier** (value 1) for requirements TGOS cannot appraise, such as runtime BPF LSM enforcement. Never round these up to affirming ([AR4SI -11](https://www.ietf.org/archive/id/draft-ietf-rats-ar4si-11.txt)).
- **Sign results with a TGOS development key** whose certificate subject and policy OID state "development – not for third-party reliance". Use short validity and include `eat_nonce`. Never use vendor names or logos as issuers. Never produce artefacts shaped like vendor tokens.
- **UI wording:** "Meets TGOS reference configuration (local check)" versus "Last observed result from game launch (vendor)". No "EAC Ready" badges.

### H. Privacy

- **EK.** The EK certificate and EK public key are a permanent, globally unique hardware identifier that survives reinstall. TCG acknowledges the aggregation risk (TPM Part 1 §9.4.3.4). The TCG's 2026 article suggests TPMs could stop hardware spoofing used to evade bans ([TCG](https://trustedcomputinggroup.org/using-a-tpm-to-bolster-anti-cheat-measures-in-gaming/)). Anti-cheat vendors may therefore *want* linkability, which directly conflicts with user privacy. TGOS should document what leaves the machine.
- **TGOS defaults:**
  1. Local-only verification by default.
  2. EK disclosed only at explicit enrollment. Store salted hashes, not raw EKs.
  3. AKs under the SRK, so counters are obfuscated per key (TPM Part 1 §31.3/§36.7); avoid Keylime-style endorsement-hierarchy AKs for consumer flows.
  4. Per-relying-party AKs.
  5. Privacy-CA pattern, as Microsoft does for Windows Hello ([MS Learn](https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm)).
  6. Digests-only upload for PCR 1, 5 and 15 events. Replay needs only digests.
  7. No `boot_claim`-style history retention beyond debugging.
- **DAA/ECDAA** is in the TPM spec, but there is no consumer ecosystem. The IETF DAA draft has expired ([datatracker](https://datatracker.ietf.org/doc/draft-ietf-rats-daa/)), and WebAuthn removed ECDAA in 2020 ([W3C list](https://lists.w3.org/Archives/Public/public-webauthn/2020May/0114.html), via search summary). It is not viable for TGOS v1.

### I. Recommendation: purpose-built verifier on go-attestation, with Keylime as oracle and lab tool

**Decision.** Build `tgos-verify`, a Go CLI and small service, on go-attestation (EK and AK handling, activation, quote verification, `ParseSecurebootState` including `DMAProtectionDisabled`) and go-eventlog / go-tpm-tools (parsing, `MachineState`). Add a TGOS semantic policy (Go code, or Rego for reviewability), the RVP pipeline, the curated EK store and EAR output.

**Reasons:**

1. **Shape fit.** EAC checks *at game launch*. Keylime is fleet-centric: registrar database, tenant, continuous polling or push cadence, revocation and payloads ([overview](https://keylime.readthedocs.io/en/latest/design/overview.html)). Its stateless `/verify/evidence` leaves AK provenance to the caller ([API 2.5](https://keylime.readthedocs.io/en/latest/rest_apis/2_5/verifier.html)).
2. **Policy fit.** Keylime's example policy pins per-machine firmware digests and exact PK/KEK/db sets ([example.py](https://github.com/keylime/keylime/blob/master/keylime/mba/elchecking/example.py)). TGOS would need a custom Python elchecking policy anyway.
3. **EK roots.** Keylime's store lacks AMD, Pluton, ODCA and newer Nuvoton roots (§4), so a curated store is needed regardless.
4. **Privacy.** Keylime's AK is endorsement-hierarchy (unobfuscated counters); go-attestation's is SRK-parented.
5. **systemd ≥261 UKI boots** need userspace-log merging. Keylime support is **[unverified]**; a purpose-built verifier can consume systemd's CEL-like log directly.
6. **Attack surface.** Keylime had a Critical registrar authentication bypass in 2026 (CVE-2026-1709) and a Moderate advisory later ([advisory](https://github.com/keylime/keylime/security/advisories/GHSA-4jqp-9qjv-57m2), [releases](https://github.com/keylime/keylime/releases)). Gamers' desktops should not host attestation servers.
7. **Output.** TGOS needs EAR/AR4SI with explicit labelling; Keylime returns `valid` plus `failures` JSON.

**Where to reuse Keylime:**

- Differential testing: feed the same evidence to Keylime `/verify/evidence` with an adapted elchecking policy and diff the verdicts.
- Continuous attestation of the TGOS hardware lab and CI fleet (push model).
- Design patterns: registrar MakeCredential flow, `TPM2_Certify` proof of possession, DSSE-signed policies, IMA runtime policies generated from RPM repositories ([keylime-policy](https://keylime.readthedocs.io/en/latest/user_guide/keylime_policy.html)).

**Do not write a new event-log parser.** Correctness pitfalls are well documented (§5, §C).

**Test plan (minimum):**

- swtpm plus OVMF with Secure Boot in CI.
- Hardware matrix: Intel PTT (EKOP-era and ODCA-era), AMD fTPM, Infineon, Nuvoton and ST dTPMs.
- Negative tests:
  - relabelled event;
  - appended forged SecureBoot event;
  - Secure Boot off;
  - unknown MOK;
  - unknown shim, GRUB or kernel digest;
  - SHA-1-only log;
  - missing separator;
  - stale or wrong nonce;
  - AK not activated;
  - EK certificate with a mismatched key;
  - systemd os-separator present but userspace log withheld.

---

## Risks and unknowns

1. **The EAC v2 protocol is unknown:** AK provenance, PCR set, nonce binding, log upload, and which runtime checks are measured versus observed. TGOS results may diverge from Epic's in either direction. Mitigation: §G labelling and observed-outcome evidence only.
2. **EK root coverage.** No primary source located for the Intel ODCA root or AMD fTPM roots. Pluton chains unverified. 2026 forum reports show even Microsoft's AIK CA rejecting some Intel ODCA chains (secondary). Expect false "unknown hardware" results on new consumer platforms.
3. **Firmware log quality** varies by OEM: empty PCRs (CVE-2021-42299), PCR 0 reconstruction failures, missing "DMA Protection Disabled" logging, SHA-1-only banks ([fwupd](https://fwupd.github.io/libfwupdplugin/hsi.html), [ITA](https://docs.trustauthority.intel.com/main/articles/tpm-uefi-log.html)). Remote detection of empty-PCR platforms is impossible without a model deny-list.
4. **Hardware attacks bound assurance:** faulTPM (AMD Zen 2/3 fTPM extraction), dTPM interposers (kernel HMAC sessions default off), S3 PCR reset bugs, TPM-Fail timing leaks. A determined cheater with physical access can forge quotes. TPM attestation raises cost; it does not prove honesty.
5. **Runtime gap.** Measured boot cannot show kexec use, runtime IOMMU changes or BPF state unless they are made one-way latches set from measured configuration. The posture-event design is a proposal and needs kernel and systemd review.
6. **systemd churn.** 261 added the os-separator, 262 changed NvPCR anchoring and added EK persistence and report signing, and 263 adds nonce, multi-AK and SRK certification. PCR values and log formats change with systemd versions, so reference values must be per systemd version.
7. **Draft-standard churn.** AR4SI gained a fifth tier in -11; EAR is at -07; CoRIM is in WG Last Call. Pin versions in `eat_profile` and policy IDs.
8. **Keylime specifics unverified:** whether its measured-boot replay consumes systemd's userspace log; whether elchecking handles os-separator events.
9. **Distro defaults unverified in this note:** Ubuntu GRUB PCR 8/9 measurement; Bazzite kernel, bootloader and initrd provenance; per-distro TPM and securityfs kernel config; default kexec state. These cells are marked in the table and should be cross-checked with sibling research notes.
10. **Relay and session binding.** No public description of how EAC binds attestation to the gameplay session. Relay to a clean machine remains a theoretical bypass for any quote-only design.
11. **Privacy and legal.** Processing EK identifiers may count as processing personal data in some jurisdictions **[not analysed]**. Minimise and obtain consent.
12. **Research-process limit.** The shared web-search budget was exhausted mid-task. Remaining facts were checked by direct fetches of known primary URLs where possible; everything else is marked **[unverified]**.

---

## Sources (all accessed 2026-12-01)

**Anchor and anti-cheat context**
- https://onlineservices.epicgames.com/news/introducing-easy-anti-cheat-linux-v2 – Epic, EAC Linux v2 announcement (2026-10-14); the anchor (local copy read).
- https://trustedcomputinggroup.org/using-a-tpm-to-bolster-anti-cheat-measures-in-gaming/ – TCG article (2026-10-14) on TPMs and anti-cheat, including hardware-spoofing and ban use.
- https://discuss.cachyos.org/t/new-eac-v2-announcement-brings-better-eac-to-linux-curious-questions/37034 – community discussion (secondary); no protocol details found.

**IETF**
- https://www.rfc-editor.org/rfc/rfc9334 – RFC 9334, RATS architecture (roles, artefacts, freshness, privacy).
- https://www.rfc-editor.org/info/rfc9711 – RFC 9711, Entity Attestation Token (April 2025).
- https://www.ietf.org/archive/id/draft-ietf-rats-ar4si-11.txt – AR4SI -11 (2026-10-31): five tiers and claim values.
- https://www.ietf.org/archive/id/draft-ietf-rats-ar4si-10.html – AR4SI -10 (2026-05-18), four-tier version, for comparison.
- https://datatracker.ietf.org/doc/draft-ietf-rats-ar4si/ – AR4SI status (WG document).
- https://www.ietf.org/archive/id/draft-ietf-rats-ear-07.txt – EAR -07 (2026-11-27) claim names and profile.
- https://datatracker.ietf.org/doc/draft-ietf-rats-ear/ – EAR status.
- https://datatracker.ietf.org/doc/draft-ietf-rats-corim/ – CoRIM -12 status (WG Last Call).
- https://datatracker.ietf.org/doc/draft-ietf-rats-daa/ – DAA draft -09 status (expired; WG Last Call).
- https://www.rfc-editor.org/rfc/rfc9683 – RFC 9683, TPM-based remote integrity verification for network devices.
- https://www.rfc-editor.org/rfc/rfc9684 – RFC 9684, CHARRA YANG model.

**TCG and firmware**
- https://trustedcomputinggroup.org/wp-content/uploads/TCG_TPM2_r1p59_Part1_Architecture_pub.pdf – TPM 2.0 Library Part 1 r1.59 (EK privacy, AK certification, credential protection, quote obfuscation, qualifyingData, ECDAA).
- https://trustedcomputinggroup.org/wp-content/uploads/EK-Credential-Profile-For-TPM-Family-2.0-Level-0-V2.5-R1.0_28March2022.pdf – EK Credential Profile 2.5 (NV indices, chain storage).
- https://trustedcomputinggroup.org/resource/pc-client-specific-platform-firmware-profile-specification/ – PFP resource page (1.06 r52 PDF not retrievable).
- https://trustedcomputinggroup.org/wp-content/uploads/TCG-PC-Client-Reference-Integrity-Manifest-Specification-Version-1.1-Revision-11_pub.pdf – PC Client RIM v1.1 r11 (via search summary; not fetched).
- https://trustedcomputinggroup.org/wp-content/uploads/TCG_PC_Client_FIM_v1_r40_02dec2020.pdf – TCG FIM specification (referenced; not fetched).
- https://nsacyber.github.io/RIM-Tool/background/pc-rim – NSA RIM-Tool: Base and Support RIM, HIRS ACA use.
- https://github.com/nsacyber/HIRS – NSA HIRS Attestation CA and provisioner (proof of concept).
- https://tianocore-docs.github.io/edk2-TrustedBootChain/draft/3_TCG_Trusted_Boot_Chain_in_EDKII.html – EDK2 measurements (separators, PCR 4 applications, "DMA Protection Disabled", debug mode).
- https://github.com/rhboot/shim/blob/main/README.tpm – shim PCR 4, 7, 8, 9 and 14 measurements.
- https://learn.microsoft.com/en-us/windows/win32/debug/pe-format – PE/COFF spec, Appendix A Authenticode image hash.
- https://man.archlinux.org/man/pesign.1.en – `pesign --hash` (Authenticode digest).

**Keylime**
- https://github.com/keylime/keylime/releases – release history 7.9–7.14.3 (via GitHub API).
- https://github.com/keylime/keylime/security/advisories/GHSA-4jqp-9qjv-57m2 – CVE-2026-1709 registrar mTLS bypass.
- https://keylime.readthedocs.io/en/latest/design/overview.html – components; registrar MakeCredential/ActivateCredential.
- https://keylime.readthedocs.io/en/latest/user_guide/use_measured_boot.html – measured-boot engine, replay scope, golden-value rationale.
- https://github.com/keylime/keylime/blob/master/keylime/mba/elchecking/example.py – example measured-boot policy.
- https://keylime.readthedocs.io/en/latest/user_guide/keylime_policy.html – keylime-policy (runtime from RPM repos, measured-boot from log, DSSE).
- https://keylime.readthedocs.io/en/latest/user_guide/runtime_ima.html – IMA runtime policy format.
- https://keylime.readthedocs.io/en/latest/rest_apis/2_5/verifier.html – `/v2.5/verify/evidence` one-shot endpoint.
- https://github.com/keylime/keylime/blob/master/templates/2.6/tenant.j2 – `tpm_cert_store`, `require_ek_cert`, `ek_check_script`.
- https://github.com/keylime/keylime/blob/master/templates/2.6/registrar.j2 – `tpm_identity` (EK vs IAK/IDevID).
- https://github.com/keylime/keylime/tree/master/tpm_cert_store – bundled EK CA certificates (inspected).
- https://github.com/keylime/rust-keylime/blob/master/keylime/src/tpm.rs – AK created with the EK as parent.
- https://github.com/keylime/rust-keylime – official Rust agent; push-model agent.
- https://developers.redhat.com/articles/2026/04/08/agent-driven-attestation-how-keylimes-push-model-rethinks-remote-integrity – push-model description (maintainers; RHEL 10.2).
- https://www.cncf.io/projects/keylime/ – CNCF Sandbox since 2020-09-22.

**Google libraries**
- https://github.com/google/go-attestation – README and flow.
- https://github.com/google/go-attestation/blob/master/docs/credential-activation.md – credential activation explained.
- https://github.com/google/go-attestation/blob/master/docs/event-log-disclosure.md – event-type relabelling disclosure.
- https://pkg.go.dev/github.com/google/go-attestation/attest – API (v0.6.4, 2026-08-11), SecurebootState fields.
- https://github.com/google/go-attestation/blob/master/attest/tpm.go – Intel and AMD EK certificate URL construction.
- https://github.com/google/go-attestation/blob/master/attest/wrapped_tpm20.go – SRK in owner hierarchy as AK parent.
- https://github.com/google/go-tpm-tools – repository overview.
- https://pkg.go.dev/github.com/google/go-tpm-tools/server – `VerifyAttestation`, `VerifyOpts`, `EvaluatePolicy`.
- https://pkg.go.dev/github.com/google/go-tpm-tools?tab=versions – v0.4.11 (2026-10-09).
- https://github.com/google/go-eventlog – event-log library (pre-release; no quote verification).

**systemd and UAPI**
- https://github.com/systemd/systemd/blob/main/NEWS – 261/262/263 TPM, pcrlock and report changes.
- https://github.com/systemd/systemd/releases – release dates (v261 2026-06-19, v262 2026-09-22, v263-rc1 2026-11-27).
- https://github.com/systemd/systemd/blob/main/units/systemd-pcrosseparator.service.in – os-separator unit and conditions.
- https://github.com/systemd/systemd/blob/main/man/systemd.unit.xml – `ConditionSecurity=measured-os`.
- https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrlock.html – pcrlock (systemd 262 docs).
- https://www.freedesktop.org/software/systemd/man/latest/systemd-measure.html – PCR 11 pre-calculation and signing.
- https://www.freedesktop.org/software/systemd/man/latest/systemd-pcrphase.service.html – boot phases; os-separator.
- https://www.freedesktop.org/software/systemd/man/latest/systemd-report.html – report signing option.
- https://systemd.io/TPM2_PCR_MEASUREMENTS/ – systemd measurement catalogue, userspace log, NvPCRs.
- https://uapi-group.org/specifications/specs/linux_tpm_pcr_registry/ – UAPI.7 Linux TPM PCR registry.

**Linux kernel**
- https://docs.kernel.org/security/tpm/tpm-security.html – interposer threats, HMAC sessions, null-primary certification (7.4-rc5 docs).
- https://github.com/torvalds/linux/blob/master/drivers/char/tpm/Kconfig – `TCG_TPM2_HMAC` default n.
- https://github.com/torvalds/linux/blob/master/Makefile – mainline 7.4-rc5.
- https://github.molgen.mpg.de/mariux64/linux/commit/f046fff8bc4c4d8f8a478022e76e40b818f692df – EFI stub initrd measurement (PCR 9, tag `0x8F3B22EC`); mirror of upstream commit.
- https://lkml.indiana.edu/hypermail/linux/kernel/2209.2/00156.html – EFI stub LoadOptions measurement (PCR 9, tag `0x8F3B22ED`).

**Commercial and managed verifiers**
- https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-concepts – MAA TPM concepts; example policies.
- https://learn.microsoft.com/en-us/azure/attestation/tpm-attestation-sample-policies – MAA claims (code integrity, debugging, VBS, IOMMU), golden-PCR option.
- https://learn.microsoft.com/en-us/azure/attestation/policy-version-1-2 – MAA policy 1.2.
- https://learn.microsoft.com/en-us/azure/attestation/virtualization-based-security-protocol – MAA TPM protocol (challenge, AIK cert, logs, claims).
- https://learn.microsoft.com/en-us/windows/security/hardware-security/tpm/how-windows-uses-the-tpm – EK/AIK, Microsoft as identity CA, privacy.
- https://learn.microsoft.com/en-us/windows-server/security/guarded-fabric-shielded-vm/guarded-fabric-install-trusted-tpm-root-certificates – TrustedTpm.cab download and installation.
- https://learn.microsoft.com/windows-server/identity/ad-ds/manage/component-updates/tpm-key-attestation – EKPub vs EKCert trust models (via search summary).
- https://docs.trustauthority.intel.com/main/articles/articles/ita/whats-new.html – ITA timeline (TPM GA 2024; RIMs 2026).
- https://docs.trustauthority.intel.com/main/articles/articles/ita/tpm-log.html – ITA rationale for event logs over PCRs.
- https://docs.trustauthority.intel.com/main/articles/tpm-uefi-log.html – ITA UEFI log policy example; replay requirement.
- https://docs.trustauthority.intel.com/main/articles/articles/ita/concept-rims.html – ITA RIMs (JSON; unverified public domains).
- https://docs.cloud.google.com/compute/shielded-vm/docs/integrity-monitoring – Google Shielded VM learned baselines.
- https://github.com/veraison/services – Veraison services (CoRIM provisioning, EAR output, schemes).
- https://github.com/veraison/docs/blob/main/project-overview.md – Veraison scope (TPM: EnactTrust, Parsec-TPM).
- https://confidentialcomputing.io/2022/05/31/the-ccc-welcomes-the-veraison-project/ – Veraison joins the CCC.

**EK roots and vendor PKI**
- https://www.infineon.com/design-resources/platforms/optiga-software-tools/optiga-tpm-and-trust-certificates – Infineon roots and Manufacturing CAs (`pki.infineon.com`).
- https://tmall.nuvoton.com/export/sites/nuvoton/files/security/Nuvoton_TPM_EK_Certificate_Chain_Rev2.1.pdf – Nuvoton EK chain document Rev 2.1.
- https://www.st.com/resource/en/technical_note/tn1330-st-trusted-platform-module-tpm-endorsement-key-ek-certificates-stmicroelectronics.pdf – ST TN1330 Rev 4 EK certificate URLs.
- https://man.archlinux.org/man/extra/tpm2-tools/tpm2_createak.1.en – `tpm2_createak` (AK under the endorsement hierarchy).
- https://man.archlinux.org/man/extra/tpm2-tools/tpm2_getekcertificate.1.en – EK certificate retrieval from NV or vendor server (via search summary).
- https://community.intel.com/t5/Mobile-and-Desktop-Processors/Microsoft-Azure-AIK-CA-rejects-EK-signed-by-Intel-ODCA-2-CSME-P/m-p/1747584 – forum (secondary): ODCA chain names; Microsoft AIK CA rejection (May 2026).
- https://community.intel.com/t5/Processors/How-to-verify-an-Intel-PTT-endorsement-key-certificate/m-p/1629392 – forum (secondary): ODCA chain at NV `0x01c00100`.
- https://community.frame.work/t/tinkering-with-tpm2-device-attestation/78712 – forum (secondary): AMD platform EK roots listing Microsoft as manufacturer.

**Attacks and hygiene**
- https://fwupd.github.io/libfwupdplugin/hsi.html – fwupd HSI tests (empty PCR CVE-2021-42299, PCR 0 reconstruction, DMA protection, lockdown, S3).
- https://www.usenix.org/conference/usenixsecurity18/presentation/han – "A Bad Dream" S3 TPM attacks (USENIX Security 2018).
- https://nvd.nist.gov/vuln/detail/CVE-2018-6622 – S3 TPM clear / PCR overwrite.
- https://arxiv.org/abs/2304.14717 – faulTPM: AMD fTPM extraction.
- https://www.amd.com/en/corporate/product-security/bulletin/AMD-SB-4005 – AMD bulletin CVE-2023-20589.
- https://tpm.fail/ – TPM-Fail timing attacks (not re-read this session).
- https://lists.w3.org/Archives/Public/public-webauthn/2020May/0114.html – WebAuthn ECDAA removal (via search summary).
