# Round-3 adversarial review: findings and skeptic verdicts

Generated from the round-3 workflow journal. Every finding was reproduced by its reviewer; the skeptic tried to refute it.
Paths are relative to the repository root.

## bypass

### F1 (high): eac_v2_verdict() omits the measured, TPM-bound K-6 (also PM-1, K-8), so a genuine sealed protected boot carrying an integrity-weakening kernel parameter from TGOS's own K-6 reject list still returns met_on_virtual_tpm

**Skeptic:** CONFIRMED (skeptic severity: high)

**Scenario:** Realistic, no forgery. Root on a TGOS box edits the kernel command line of the genuine PROTECTED boot entry (a Type #1 BLS/grub entry whose cmdline is NOT covered by the kernel signature, per requirements-matrix PM-1) to append one parameter from TGOS's own K-6 reject list -- e.g. init=/bin/sh (also rdinit=/sbin/evil, rd.break, rd.shell, systemd.debug_shell, kgdboc=ttyS0,115200, kgdbwait, vfio_pci.ids=10de:2484, mem=4G, memmap=1M$0x1000, rodata=off, ima_appraise=off, efi=no_disable_early_pci_dma, nokaslr, nosmep, mitigations=off, debugfs=on, proc_mem.force_override=always) -- and reboots. The real shim -> allowlisted GRUB 2.12-83.fc45 -> TGOS kernel chain runs; GRUB genuinely measures the edited line into PCR 8; IMA runs and the boot_aggregate seal is honestly ok. The verifier computes K-6=fail with basis=measured (TPM-bound; detail 'init=/bin/sh: replaces the init process') and that failure IS present in result['checks'], yet result.verdicts.eac_linux_v2_platform_requirements.state = met_on_virtual_tpm with failing=[], because EAC_V2_CHECKS (checks.py:814) lists only the 12 Epic checks and not K-6. An anti-cheat keying on the verdict accepts a platform whose PID 1 is attacker-controlled: init=/rdinit= is a full userspace compromise (attacker can ptrace / LD_PRELOAD / replace the game binary) that lockdown=integrity does NOT prevent, and ptrace_scope=1 does not help because PID 1 is the ancestor of every process including the game; kgdboc/kgdbwait expose a kernel debugger and vfio_pci.ids exposes a device to userspace DMA. Reproduced LIVE for all 18 parameters: each yields met_on_virtual_tpm with K-6=fail, MB-2=pass. Same root cause also lets probe_misc (D) drop tgos.mode (PM-1 omitted => mode=unknown, still met) and nokaslr pass with K-8=fail.

**Repro:** Script evidence\fixes\round3\review\bypass\f1_verdict_omits_k6.py ; output (re-run live in tgos-lab today) in the sibling f1_verdict_omits_k6.txt. First line: 'K-6 in EAC_V2_CHECKS verdict set? False'; then 18 rows each 'met_on_virtual_tpm  fail  pass  <<< met despite K-6 fail'. K-6 detail/basis confirmed live: 'K-6 fail basis=measured | init=/bin/sh: replaces the init process', 'K-6 in result checks list?: True'. PM-1/K-8 sub-cases in sibling probe_misc.py (D) / probe_misc.txt and probe_cmdline.py.

**Suggested fix:** checks.py: make the EAC verdict reflect the measured, TPM-bound signal it already computes. Minimal fix: add 'K-6' to EAC_V2_CHECKS at checks.py:814 (and, for completeness, 'PM-1' and 'K-8', which are likewise omitted). If some K-6 sub-flags must stay advisory, instead fold the chain-of-trust-breaking subset into MB-2's protected-line integrity_problems so it fails the existing gate: init=, rdinit=, rd.break, rd.shell, systemd.debug_shell, kgdboc, kgdbwait, vfio_pci.ids=, mem=, memmap=, rodata=off, ima_appraise=off, efi=no_disable_early_pci_dma. DOC TEXT (lead to apply; do not edit docs/ myself): requirements-matrix.md TGOS-K-6 row -- change its 'advisory / not gating' note to state that K-6 now gates eac_linux_v2_platform_requirements, since K-6 is Derived-from-EAC-5..EAC-8 and maps kgdboc/kgdbwait to WIN-16/BE-2, so a box carrying these params must not attest met; threat-model.md -- record that the signature-uncovered Type #1 BLS cmdline is the attack surface and that the measured K-6 result now gates the verdict. SEVERITY NOTE: by the task rubric ('met_on_virtual_tpm obtainable by an attacker') this reads as critical; I rate it high because the verdict is the VM-grade met_on_virtual_tpm, the K-6 failure is present in the full result for a careful consumer, and lockdown blocks the kernel-memory subset (rodata/mem/memmap) -- but the init=/rdinit= userspace-compromise sub-case is unmitigated and is a complete cheat path, so the lead may bump it.

**Skeptic's reasoning:** Independently reproduced on the current tree (src/tgos/policy/checks.py sha256 8f19607b1d91062a). EAC_V2_CHECKS (checks.py:814) is a 12-tuple that omits K-6, and eac_v2_verdict (checks.py:817) iterates only that tuple, so a measured, TPM-bound K-6=fail is dropped from the verdict. Re-ran the reviewer's f1_verdict_omits_k6.py: all 18 K-6 reject-list parameters appended to the genuine protected line give met_on_virtual_tpm with failing=[] while K-6=fail. My own minimal check (sk_f1_fix_mutation.txt): with init=/bin/sh, K-6 is fail, basis=measured, present in result['checks']=True, verdict still met_on_virtual_tpm; adding K-6/PM-1/K-8 to the set flips it to not_met failing=['K-6'] while the genuine protected control stays met (fix correct, non-regressing). Scenario is realistic with no forgery: the TGOS protected boot is a GRUB Type #1 BLS entry whose cmdline is NOT covered by the kernel signature (requirements-matrix PM-1 states this), so root can edit it and reboot; GRUB honestly measures PCR 8 and the IMA boot_aggregate seal is genuine (seal=ok). init=/rdinit= gives attacker-controlled PID 1 (ancestor of the game process), unmitigated by lockdown=integrity or ptrace_scope=1 - a complete cheat path. probe_misc case D (drop tgos.mode) and nokaslr (K-8) sub-cases also reproduce. High is justified (VM-grade met_on_virtual_tpm, K-6 still visible to a careful consumer, kernel-memory subset blocked by lockdown); it is arguably critical because on a physical TPM the identical defect yields full 'met'. Evidence: evidence/fixes/round3/skeptic/bypass/{rerun_f1_verdict_omits_k6.txt,sk_f1_fix_mutation.txt,rerun_probe_misc.txt}.

### F2 (low): Kernel PCR 4 Authenticode digest is not pinned (BYOVK): K-1 accepts any well-known-signed kernel -- documented [OPEN] residual, confirmed still present in round 3

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** Attacker boots the real shim -> allowlisted GRUB -> but an OLD, known-vulnerable yet still Fedora/Microsoft-signed kernel (a different PCR 4 #3 Authenticode digest) with the genuine protected cmdline. K-1 verifies only that PCR 4 #1 is an allowlisted shim, #2 an allowlisted GRUB, and the db-authority-before-SbatLevel ordering in PCR 7; it does not check the kernel's Authenticode digest (PCR 4 #3) against any reference-value or deny-list. Reproduced by setting the PCR 4 #3 digest to 22..22: K-1=pass, MB-2=pass, verdict=met_on_virtual_tpm (K-1 detail names only the shim and the db authority, never the kernel). The attacker then exploits the old signed kernel to cheat while attesting met.

**Repro:** Script evidence\fixes\round3\review\bypass\probe_misc.py (case A); output (re-run live today) in sibling probe_misc.txt, first block '(A) BYOVK: arbitrary (unpinned) kernel Authenticode digest in PCR4 #3' -> all 12 checks pass, VERDICT=met_on_virtual_tpm.

**Suggested fix:** This is the documented BYOVK residual (threat-model.md:154 marked [OPEN]; matrix R3/R4, FCT-5/BE-3). Planned mitigation: verifier-side kernel reference-values / deny-list keyed on the PCR 4 #3 Authenticode digest (and/or the PCR 9 / PCR 10 kernel file digest). Until then the verdict cannot distinguish a current from an old signed kernel. Reported as low because it is already tracked [OPEN] with a planned fix; this confirms it is unchanged after round 3 -- no code change requested beyond the planned work.

**Skeptic's reasoning:** Independently reproduced via the reviewer's probe_misc.py case A on the current tree: an arbitrary/unpinned kernel Authenticode digest in PCR 4 #3 gives K-1=pass, all 12 checks pass, verdict=met_on_virtual_tpm; K-1's detail names only the shim (PCR 4 #1) and the db authority, never the kernel. Confirmed in code that K-1/tgos_boot_path (measured.py:577) classifies the third PCR 4 application as 'a kernel' by position only and does not compare its PCR 4 #3 Authenticode digest against any reference value or deny-list, and SB-4 only checks SbatLevel against a minimum, so an old-but-still-signed, non-SBAT-revoked kernel passes. Scenario is realistic (classic BYOVK). However this is the already-documented residual: threat-model.md:154 marks it [OPEN] with a [PLANNED] verifier-side kernel-hash deny-list, and the reviewer requests no code change beyond that planned work. Severity low is correct and unchanged after round 3. Evidence: evidence/fixes/round3/skeptic/bypass/rerun_probe_misc.txt (block A); docs/threat-model.md line 154.

## falsefail

### FF3-1 (high): Rolling back after an update that changed GRUB (the documented recovery path) fails MB-2 and K-1: bootupd never downgrades the ESP, and each deployment carries its own GRUB allowlist

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** 1. An update moves grub2-efi-x64 from 2.12-83 to a newer Fedora-signed build and lists the new build in that deployment's /usr/lib/tgos/data/reference/grub-allowlist.json.
2. On the first boot of the new deployment, bootloader-update.service (`bootupctl update`, which runs on every boot) writes that GRUB to the ESP.
3. The user then follows docs/install-and-recovery.md section 7, 'An update broke something' (choose ostree:1 or `bootc rollback`), or greenboot falls back (08_greenboot.cfg `set default=1`).
4. bootupd 0.3.2 refuses to downgrade ('Ignoring downgrade'; EFI.json is ordered by timestamp), so the ESP keeps the newer GRUB.
5. `tgos status` reads the booted deployment's allowlist (cli.py:89 WellKnownKeys.load() -> measured.py:478/548), and that file does not list the build.

Test: the genuine tgos-dev-protected log, changing only PCR 4 app #2 to an unlisted Fedora GRUB digest (case G1; honest platform; seal ok).
- Round 3: not_met, with MB-2 FAIL and K-1 FAIL.
- Round-2 snapshot: met_on_virtual_tpm.

What the user is told does not apply:
- MB-2: 'Boot through shim + GRUB or systemd-boot with TPM measurements enabled...'
- K-1: '...a kernel or UKI started from a firmware boot entry is not accepted' (checks.py:425).
- Following the MB-2 advice and switching to systemd-boot would itself fail K-1.

The same failure hits:
- a remote verifier whose allowlist lags a TGOS release;
- a rebase from a Bazzite that has a newer GRUB;
- an ESP shared with another Fedora install.

Real hardware: certain for anyone who rolls back across a grub2 update (Fedora ships several grub2 builds per release). docs/threat-model.md R13 says only 'until it is listed'. It does not say that the documented recovery path causes this, or that the failure lasts until the next update.

**Repro:** - Matrix: evidence/fixes/round3/review/falsefail/ff_matrix.py (case G1)
  - round 3 -> .../falsefail/ff_matrix-round3.txt: "G1 ... VERDICT not_met failing=['MB-2', 'K-1']"
  - round 2 -> .../falsefail/ff_matrix-round2.txt: G1 met_on_virtual_tpm
- Remediation text: .../falsefail/ff_remediation.py -> .../falsefail/ff_remediation-round3.txt (the MB-2 and K-1 remediation and detail for G1).
- bootupd behaviour: .../falsefail/image_facts.sh -> .../falsefail/image_facts.txt. Shows bootupd-0.3.2-1.fc45; ExecStart=/usr/bin/bootupctl update; the strings 'Ignoring downgrade' and 'would-downgrade'; EFI.json with timestamp and version.
- Where the allowlist lives: .../falsefail/grub_static_facts.sh -> .../falsefail/grub_static_facts.txt. Greenboot 0.16.4 is installed, 08_greenboot.cfg contains `set default=1`, the image's own grub-allowlist.json lists 2.12-81 and 2.12-83, and cli.py:89 / measured.py:478 load it.
- GRUB commands ruled out: .../falsefail/ff_grubvariants.py -> .../falsefail/ff_grubvariants-round3.txt. V2 (the greenboot fallback commands alone) is met_on_virtual_tpm, so the GRUB build is the only cause.

**Suggested fix:** 1. Decouple the allowlist from the deployment:
   - Local appraiser: use the union of grub-allowlist.json across all deployments (/ostree/deploy/*/deploy/*/usr/lib/tgos/data/reference/), plus an /etc/tgos/grub-allowlist.d/ drop-in that updates refresh. The union is safe because every entry was verified as Fedora-signed by tools/refvalues.py add-grub when it was added.
   - Remote verifiers: never prune builds, and list a build before any TGOS release ships it.
2. Optional: the agent uploads the ESP's \EFI\fedora\grubx64.efi, and the verifier repeats the add-grub checks (Authenticode equals PCR 4 app #2, signed under the Fedora CA, SBAT current) and accepts it with a WARN.
3. Give an unlisted second application logged as \EFI\fedora\grubx64.efi its own detail and remediation: 'the ESP holds GRUB build <digest>, which this verifier's allowlist does not list (bootupd does not downgrade the ESP after a rollback); update TGOS or the verifier's grub-allowlist.json'. Do not reuse the UKI/LoadOptions text or REMEDIATION["measured"].

**Skeptic's reasoning:** REPRODUCED on the current tree, also without the reviewer's synthetic digest. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Reviewer scripts re-run, outputs identical to the reviewer's:
- ff_matrix.py: G1 is not_met (MB-2, K-1) in round 3 (rerun_ff_matrix-round3.txt) and met_on_virtual_tpm on the round-2 snapshot (rerun_ff_matrix-round2.txt).
- ff_remediation.py (rerun_ff_remediation-round3.txt).
- ff_grubvariants.py: V2, the greenboot commands alone, is met, so the GRUB build is the only cause (rerun_ff_grubvariants-round3.txt).
- grub_static_facts.sh (rerun_grub_static_facts.txt).

Genuine-vector test (sk_ff1_rollback.py/.txt):
- Input: the unchanged tgos-dev-protected boot (PCR 4 #37 = the image's GRUB 2.12-83, Authenticode f29ae657).
- Appraised with two data dirs that differ only in grub-allowlist.json.
- LOCAL, the exact `tgos status` path (collect_local_measured_boot + evaluate with that deployment's WellKnownKeys; log_bound=True, seal=ok): [2.12-81, 2.12-83] gives met_on_virtual_tpm; [2.12-81] gives not_met (MB-2, K-1).
- REMOTE, the real Verifier: the same split.

The scenario is reachable:
- Both 0.1.1 images ship bootupd-0.3.2 with bootloader-update.service enabled (81-atomic-desktop.preset; ExecStart=/usr/bin/bootupctl update).
- tgos reads /usr/lib/tgos/data/reference/grub-allowlist.json from the booted deployment (sk_image_facts.txt).
- bootupd v0.3.2 source applies only Upgradable. installed > available gives WouldDowngrade, which is skipped ('Ignoring downgrade'), and there is no downgrade flag (sk_bootupd_source.txt).
- Running bootupctl in a container was inconclusive because it needs a block device (sk_bootupd_downgrade.txt).
- docs/install-and-recovery.md:133 documents ostree:1 / `bootc rollback` as the recovery path.

Correction: v0.3.2 orders payloads by rpm EVR (the 'versions' in EFI.json), not by timestamp. The conclusion is unchanged.

Severity lowered from high to medium:
- This is a fail-closed availability problem with no security impact.
- It hits only boots of an older deployment whose allowlist lacks the ESP GRUB: rollback, greenboot fallback, rebase, or a shared ESP.
- It ends when an update lists that GRUB.
- EAC's own checks are unaffected.
- R13 covers 'unlisted GRUB until listed' only generically.

The remediations shown (REMEDIATION['measured'] with systemd-boot, and the K-1 'firmware boot entry' text) are wrong for this case.

Proposed R13 bullet: '- after `bootc rollback`, choosing ostree:1, or a greenboot fallback into a deployment older than the ESP's GRUB, bootupd 0.3.2 does not downgrade the ESP, so the booted deployment's grub-allowlist.json may not list the GRUB that ran: MB-2 and K-1 fail on every boot of that deployment until an update lists that build.'

General: the unit suite was 604 passed, 1 skipped at start and end (unit-suite-start.txt, unit-suite-end.txt). The skeptic changed no src/ or tests/ file.

### FF3-2 (high): Intel PTT chains through the first-generation On-Die CA (Tiger Lake P_TGL, Emmitsburg P_EBG and Mule Creek Canyon P_MCC issuing CAs) fail TPM-1, because their only issuer is dropped as non-strict DER

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** Setup: the verifier is started as documented (--trust-physical-dir data/tpm-roots/physical --physical-intermediates-dir data/tpm-roots/intermediates).

What gets dropped: TrustStore.add_dir() skips 7 intermediates that pyca/cryptography 50 cannot parse (ekcert.py:142; cli.py:159-161).
- 6 are STMicro certificates. Each has a strict re-issued twin with the same subject and key, so dropping them is harmless.
- The 7th is Intel's 'OnDie CA CSME Intermediate CA'. It encodes ecdsa-with-SHA384 with NULL parameters, the same defect for which the OnDie root is already accepted as a lenient anchor.
- It has no twin. In Microsoft's set it is the only issuer of the 'On Die CSME P_TGL 00002004', 'P_EBG 00002001/00002483/00002600' and 'P_MCC 00001881' Issuing CAs.

What the real chain walk does:
- validate_ek_certificate() starting from those genuine issuing CAs stops with 'no trusted issuer found for CN=www.intel.com,OU=OnDie CA CSME Intermediate CA'.
- Walks through the ODCA CA2 intermediate (ADL 00002226, MTP 00003145) reach the anchor.
- The dropped link is genuine: the pinned root's key verifies the CSME intermediate over its original TBS bytes, and the CSME intermediate's key verifies the P_TGL issuing CA.

Verdict: any EK chain through this intermediate gives ek_ok=False, so TPM-1 FAILs and the verdict is not_met. The remediation, 'Enable the TPM 2.0 (Intel PTT / AMD fTPM / discrete TPM) in firmware setup.', is wrong for an enabled TPM whose AK and quote verified.

Real hardware: affects every Intel PTT whose on-die ROM CA chains to these issuing CAs; Microsoft's set implies this for 11th-gen Core (Tiger Lake) PTT. Not observed on a physical Tiger Lake machine (none available), so the size of the affected population is unconfirmed. This is pre-existing, not a round-3 change; only data/tpm-roots/README.md mentions it, generically ('chains through them fail closed').

**Repro:** evidence/fixes/round3/review/falsefail/ff_ekchain.py -> .../falsefail/ff_ekchain.txt
- Skipped list: 7 intermediates; 'intel/OnDie_CA_CSME_Intermediate.cer: twin=NO'; each STMicro one: twin=yes.
- Chain walks: TGL/EBG/MCC end with "no trusted issuer found for CN=www.intel.com,OU=OnDie CA CSME Intermediate CA"; ADL/MTP end at anchor=intel/ODCA_CA2_CSME_Intermediate.cer.
- Signatures: both checks over the original bytes print True.
- TPM-1: status=fail, with remediation 'Enable the TPM 2.0 ... in firmware setup.'

**Suggested fix:** Option A: load the 7 non-strict intermediates from the hash-pinned data/tpm-roots set as pinned lenient anchors of class physical. Do so only after verifying each one's signature over its original TBS bytes with its pinned issuer root (ff_ekchain.py step 4 shows the DER split), so 'every signature is verified' still holds.

Option B: let the chain walker carry lenient intermediates:
- verify the child with _signed_by(child, lenient.public_key);
- verify the lenient certificate's own signature over its raw TBS with the issuer's key;
- keep the walk bound at 6 or more.

In either case:
- Add a unit test showing that the genuine TGL_PROD_00002004 issuing CA reaches an anchor.
- Give TPM-1 its own remediation when ak_bound and quote_ok are true but the EK chain is incomplete: 'the verifier could not complete this TPM's EK certificate chain (<detail>); this is a trust-store gap, not a firmware setting; report the TPM model'.
- Document the affected families.

**Skeptic's reasoning:** REPRODUCED. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Reviewer script re-run: rerun_ff_ekchain.txt matches the reviewer's ff_ekchain.txt except for the header line.
- 7 intermediates are skipped.
- The TGL, EBG and MCC walks end with 'no trusted issuer found for ... OnDie CA CSME Intermediate CA'.
- The ADL and MTP walks reach ODCA_CA2.
- TPM-1 fails with REMEDIATION['tpm'].

Independent check with OpenSSL 4.0.3 instead of the reviewer's DER splitter (sk_ff2_ekchain.sh/.txt):
- The pinned hashes match index.json.
- The CSME intermediate's inner and outer signatureAlgorithm are ecdsa-with-SHA384 with NULL parameters.
- `openssl verify -CAfile root -untrusted CSME P_TGL_issuing` returns OK, also with -x509_strict.
- The control without the intermediate fails with error 20.
- pyca's strict parse raises ValueError (ExtraData), and the store has 0 issuers for the TGL issuing CA.
- So the chain is genuine, and only TGOS's strict parser drops it.

Additional effect, measured with the real HTTP handler on 127.0.0.1:8091 (sk_ff2_session_status.py/.txt):
- If a TPM's NV chain (agent.read_ek_chain, 0x01C00100-1FF) contains that intermediate, the verifier refuses the whole session with HTTP 400.
- This happens even when the EK otherwise validates: ekcert.py:328 parses ek_chain strictly, and service.py's 400 branch catches the ValueError.
- An earlier skeptic draft said HTTP 500; that was wrong.

Reachability: 11th-gen (Tiger Lake) PTT uses Intel's On-Die CA. Microsoft's root set implies the P_TGL 00002004 chain, but it was not observed on hardware, as the reviewer also says.

Severity lowered from high to medium:
- Pre-existing, not a round-3 change.
- Remote attestation with the physical store only: local `tgos status` TPM-1 does not walk EK chains.
- Hardware population unconfirmed.
- CA2 platforms (ADL and later) are unaffected.
- It would be high for an operator who requires physical-TPM verification of Tiger Lake machines.

The remediation 'Enable the TPM 2.0...' is wrong when the AK is bound and the quote verified.

### FF3-3 (medium): Harmless kernel parameters on the protected entry (initcall_blacklist=acpi_cpufreq_init or =simpledrm_platform_driver_init, ima_hash=SHA256) now fail MB-2, with a remediation that cannot fix them

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** How the parameters get there:
- Kargs a user added following older amd-pstate or NVIDIA/simpledrm advice (`rpm-ostree kargs --append=initcall_blacklist=...`) sit on the default (protected) BLS entry and carry forward across updates and bootc switch.
- negativo17's nvidia-boot-update would remove initcall_blacklist=simpledrm_platform_driver_init, but it skips ostree systems (image_facts.txt, lines 57 and 76).
- ima_hash=SHA256 is a no-op: the kernel's hash_setup() uses case-sensitive match_string(), rejects 'SHA256' and keeps sha256.

Test: the genuine protected vector, with the parameter appended to GRUB's linux command and kernel_cmdline (honest platform; seal ok).
- Round 3: not_met, MB-2 FAIL ('protected boot command line not clean: initcall_blacklist=acpi_cpufreq_init: the protected entry never blacklists initcalls...').
- Round 2: met_on_virtual_tpm.
- The remediation shown is REMEDIATION["measured"] ('Boot through shim + GRUB or systemd-boot...'; checks.py:250 and 160). It names neither the parameter nor `rpm-ostree kargs --delete`.

Controls that still pass: the Bazzite hardware kargs (K4) and LUKS + NVIDIA kargs (K5).

Real hardware: uncommon and user-added; most likely for users migrating from older Bazzite/Fedora setups.

**Repro:** - Matrix: evidence/fixes/round3/review/falsefail/ff_matrix.py (cases K1, K2, K3)
  - round 3 -> .../falsefail/ff_matrix-round3.txt: K1, K2 and K3 are not_met with MB-2 failing.
  - round 2 -> .../falsefail/ff_matrix-round2.txt: all three met.
- Remediation text: .../falsefail/ff_remediation-round3.txt (MB-2 detail and remediation for K1 and K2).
- NVIDIA script: .../falsefail/image_facts.txt (CMDLINE_ARGS_ALWAYS_REMOVE, and the /run/ostree-booted skip).

**Suggested fix:** 1. In the protected_only branch of ima_seal_params (measured.py:697-699 and 705-706), either:
   - allowlist initcalls unrelated to security (acpi_cpufreq_init, simpledrm_platform_driver_init, sysfb_init), or
   - reject only names matching iommu/dmar/tpm/ima/integrity/evm/security/lsm/lockdown/module-signing.
2. Treat an ima_hash value the kernel rejects (one that is not an exact, case-sensitive hash_algo_name) as a no-op rather than a weakening (measured.py:715).
3. Give MB-2 failures caused by seal parameters or an unclean protected line their own remediation: 'remove <param> from the default entry: sudo rpm-ostree kargs --delete=<param>, then reboot'.

**Skeptic's reasoning:** REPRODUCED. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Results on the current tree:
- K1, K2 and K3 are not_met (MB-2) in round 3 (rerun_ff_matrix-round3.txt) and met in round 2 (rerun_ff_matrix-round2.txt).
- The K4 and K5 controls are met.
- The MB-2 detail names the parameter ('protected boot command line not clean: initcall_blacklist=acpi_cpufreq_init ...').
- The remediation is REMEDIATION['measured'] (checks.py:160, selected at :250), which cannot fix it (rerun_ff_remediation-round3.txt).

Reachability:
- Kargs added with rpm-ostree land on the default (protected) entry and carry forward.
- No image script adds these kargs. Only negativo17's nvidia-boot-update removes initcall_blacklist=simpledrm..., and it skips ostree systems (sk_image_facts.txt).

Kernel facts (sk_kernel_mokutil_facts.txt, sk_source_checks.txt):
- simpledrm_platform_driver_init exists (DRM_SIMPLEDRM=y).
- acpi-cpufreq is a module, and AMD_PSTATE=y.
- hash_setup() matches with case-sensitive match_string, so ima_hash=SHA256 is rejected with a pr_err and sha256 stays: a no-op.

Severity lowered from medium to low:
- Failing any initcall_blacklist on a protected line is deliberate, documented policy (docs/threat-model.md:123: 'any initcall_blacklist ... fail MB-2 too').
- K1 and K2 need user-added kargs, which the reviewer also calls uncommon.
- K3 needs an uppercase hash name that nobody realistically writes.
- The concrete defect is the remediation, which should say 'sudo rpm-ostree kargs --delete=<param>'.

If the policy is narrowed, prefer an allowlist of known-harmless initcalls (acpi_cpufreq_init, simpledrm_platform_driver_init) over a denylist of 'security' names.

### FF3-4 (low): A boot on which shim runs MokManager (a pending MOK request that times out or is continued) fails MB-2 and K-1 with UKI/post-boot wording; round 2 passed it

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** A MOK request variable is pending (MokNew, MokSB, MokPW, MokDel, MokXNew, MokListTrustedNew and similar). Examples: an `ujust enroll-secure-boot-key` or installer import of a key that is already enrolled, or a mokutil --timeout / --trust-mok request.

shim 16.1's check_mok_request() runs MokManager after import_mok_state and before init_grub, so MokManager is measured into PCR 4 between shim and GRUB. If the user lets it time out or chooses Continue boot, the rest of the boot is normal.

- Round 3: not_met, MB-2 + K-1 FAIL: 'second PCR 4 boot application (#37 ... '\EFI\fedora\mmx64.efi') is not an allowlisted GRUB build ... a kernel or UKI that shim started directly ... measurements appended after boot can never take this place', with the systemd-boot remediation.
- Round 2: met_on_virtual_tpm.

Real hardware: one boot after a redundant or abandoned MOK request. MokManager consumes the request, so the next boot passes.

**Repro:** - Matrix: evidence/fixes/round3/review/falsefail/ff_matrix.py (case P5)
  - round 3 -> .../falsefail/ff_matrix-round3.txt: P5 not_met, MB-2 and K-1 failing.
  - round 2 -> .../falsefail/ff_matrix-round2.txt: P5 met.
- Remediation text: .../falsefail/ff_remediation-round3.txt (P5).

**Suggested fix:** Preferred: accept MokManager as the only application allowed between shim and GRUB, matched by its Authenticode digest listed with the allowlisted shim package (mmx64.efi from the same shim-x64 build).

Otherwise: recognise it and report 'MokManager ran on this boot (pending MOK request): reboot once', not the UKI/post-boot wording.

**Skeptic's reasoning:** REPRODUCED. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Results:
- P5 is not_met (MB-2, K-1) on the current tree and met on the round-2 snapshot (rerun_ff_matrix-round3.txt, rerun_ff_matrix-round2.txt, sk_ff6_pcr4_prefix.txt).
- The MB-2 remediation is REMEDIATION['measured'].
- The K-1 detail blames 'a kernel or UKI that shim started directly' (rerun_ff_remediation-round3.txt).

Reachability, verified in the shim 16.1 sources (sk_source_checks.txt):
- check_mok_request() runs after import_mok_state and before init_grub. It starts \mmx64.efi through start_image()/handle_image(), the same PCR 4 measuring loader GRUB goes through.
- MokManager's 'Continue boot', or the countdown expiring, returns EFI_SUCCESS, and shim then starts GRUB in the same boot.
- The request variables are deleted before the menu, so only that one boot fails.
- After an actual change the first item becomes 'Reboot' (reset), so completed enrollments do not hit this.
- Both images ship shim 16.1-7 with mmx64.efi (sk_image_facts.txt).

Corrections to the reviewer's examples:
- 'Import of a key that is already enrolled' does not create a request: mokutil 0.7.2 skips such keys (its 'already enrolled' / 'SKIP' strings, sk_kernel_mokutil_facts.txt).
- 'mokutil --timeout' alone is not a trigger, because MokTimeout does not start MokManager.
- Real triggers: an abandoned new-key import (ujust enroll-secure-boot-key or an akmods key, then 'Continue boot'), and --delete, --trust-mok, --password or --disable-validation.

Low: one boot, self-healing, but the wording is misleading.

Proposed R13 bullet: '- a boot on which shim runs MokManager (a pending MOK request left with Continue boot or a countdown) fails MB-2 and K-1 for that boot only; MokManager deletes the request, so the next boot passes.'

### FF3-5 (low): IO-1 failure on the firmware's 'DMA Protection Disabled' PCR 7 event tells the user to enable VT-d/AMD-Vi and boot Protected Gaming Mode, which they already do

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** The firmware measures EV_EFI_ACTION 'DMA Protection Disabled' into PCR 7, as Microsoft's Kernel DMA Protection OEM rule requires. On boards where a separate 'Kernel DMA Protection' or 'Pre-boot DMA Protection' option controls this event, VT-d/AMD-Vi and the protected kargs can both already be on.

- Round 3: not_met, IO-1 FAIL '[measured] the firmware measured 'DMA Protection Disabled' into PCR 7 (#9)...', with remediation REMEDIATION["iommu"] (checks.py:662): 'Enable VT-d / AMD-Vi (IOMMU) in firmware setup and boot the 'Protected Gaming Mode' entry...'.
- Round 2: met.

The FAIL itself is the deliberate, documented round-3 policy (threat-model section 4.1, row E). The defect is that the user cannot act on the advice. Whether a given firmware logs this event while VT-d is on is vendor-specific and was not observed on hardware.

**Repro:** - Matrix: evidence/fixes/round3/review/falsefail/ff_matrix.py (case S4)
  - round 3 -> .../falsefail/ff_matrix-round3.txt: S4 not_met, IO-1 failing.
  - round 2 -> .../falsefail/ff_matrix-round2.txt: S4 met.
- Remediation text: .../falsefail/ff_remediation-round3.txt (S4).

**Suggested fix:** When fw_dma_off is non-empty (checks.py:572), use a dedicated remediation: 'Firmware reports its DMA protection disabled: enable "Kernel DMA Protection" / "Pre-boot DMA Protection" (and VT-d/AMD-Vi) in firmware setup.' Add the user-doc text given in the summary.

**Skeptic's reasoning:** REPRODUCED as a remediation defect, as the reviewer framed it. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Results:
- S4 is not_met (IO-1) on the current tree and met in round 2 (rerun_ff_matrix-round3.txt, rerun_ff_matrix-round2.txt).
- The IO-1 remediation is REMEDIATION['iommu'] ('Enable VT-d / AMD-Vi ... boot the Protected Gaming Mode entry'), from checks.py:662 via fw_dma_off at :572.
- The detail does say 'VT-d/AMD-Vi or its DMA protection is disabled or lowered' (rerun_ff_remediation-round3.txt).

Reachability (sk_source_checks.txt): Microsoft's OEM Kernel DMA Protection page requires the PCR 7 EV_EFI_ACTION 'DMA Protection Disabled' whenever 'the IOMMU (VT-D or AMD-Vi) or Kernel DMA Protection are disabled' or lowered. So the event can appear with VT-d on and Kernel/Pre-boot DMA Protection off. Whether a given firmware does this is vendor-specific and was not observed on hardware.

The FAIL itself is deliberate, documented (threat-model row E, docs/threat-model.md:102) and defensible, since pre-boot DMA protection really is off. Only the advice is not actionable. Low, as reported.

### FF3-6 (low): Firmware UI or boot-attempt events before shim (setup or boot-menu application, a boot option that ran and returned, EV_OMIT_BOOT_DEVICE_EVENTS) now also fail MB-2, and are explained as post-boot tampering

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** Triggers:
- The user enters firmware setup or the F12 boot menu. OVMF's UiApp is an FV application measured into PCR 4 before 'Calling EFI Application from Boot Option'. This is common for Windows dual-booters who pick TGOS from the boot menu, and the GRUB 'UEFI Firmware Settings' entry leads there.
- A first boot option whose loader ran and returned.
- Firmware that logs EV_OMIT_BOOT_DEVICE_EVENTS.

Results:
- Round 2: not_met, by K-1 only (documented in R13).
- Round 3: also MB-2 FAIL, with the remediation 'Reboot cleanly into the intended entry; extra PCR extensions after boot are treated as tampering.' (checks.py:251). These events are pre-boot firmware measurements, not post-boot extensions.

P1 was synthesised from EDK2 BmBoot/Tcg2Dxe behaviour and was not observed on live OVMF.

**Repro:** - Matrix: evidence/fixes/round3/review/falsefail/ff_matrix.py (cases P1, P3, P4)
  - round 3 -> .../falsefail/ff_matrix-round3.txt: MB-2 and K-1 fail.
  - round 2 -> .../falsefail/ff_matrix-round2.txt: K-1 only.
  - Control: P2, a boot option that failed to load, is met in both rounds.
- Remediation text: .../falsefail/ff_remediation-round3.txt (P1).

**Suggested fix:** - Keep K-1 failing closed.
- Classify a PCR 4 application or boot-attempt event before shim as 'firmware application/boot attempt before shim', with the remediation 'boot TGOS directly, not via firmware setup or the one-time boot menu (put TGOS first in the boot order)'.
- Reserve the tampering wording for measurements after the kernel's.
- Update R13 to say these cases now fail MB-2 as well.

**Skeptic's reasoning:** REPRODUCED, but the verdict is unchanged from round 2. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Results:
- P1, P3 and P4 are not_met with MB-2 and K-1 on the current tree, and K-1 only on the round-2 snapshot (rerun_ff_matrix-round3.txt, rerun_ff_matrix-round2.txt).
- The MB-2 remediation is 'Reboot cleanly into the intended entry; extra PCR extensions after boot are treated as tampering.' (checks.py:251; rerun_ff_remediation-round3.txt, sk_ff6_pcr4_prefix.py/.txt).
- The P2 control is met in both rounds.

Correction to P4: the reviewer kept 'Calling EFI Application from Boot Option' after EV_OMIT_BOOT_DEVICE_EVENTS. My P4b replaces 'Calling' with OMIT, as PFP firmware logs it. It is still not_met with MB-2 and K-1, but MB-2 then shows REMEDIATION['measured'], which is also unsuitable.

P1 is derived from EDK2 behaviour (UiApp is measured before ReadyToBoot logs 'Calling'). It was not observed on a live boot, as the reviewer says.

Impact:
- not_met is unchanged because K-1 fails closed, as R13 documents.
- Round 3 only adds MB-2, whose wording blames post-boot tampering for pre-boot firmware events.
- 'Reboot into the intended entry' is in fact the right action for P1, but not for P3 (a persistent boot-order problem).

Low.

R13 bullet 1 should read: '- firmware applications (boot menu, setup UI, a failed boot option) or EV_OMIT_BOOT_DEVICE_EVENTS measured in PCR 4 before shim fail K-1 and MB-2;'

### FF3-7 (low): amd_iommu=on (a no-op the kernel logs as 'Unknown option') on the protected entry fails IO-1, with a remediation that cannot fix it

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** VFIO and gaming guides often add amd_iommu=on. cmdline.py:334-337 itself documents that the parameter changes nothing, yet it is tolerated only on non-protected lines.

Test: the protected vector with amd_iommu=on appended.
- Result: not_met, IO-1 FAIL 'IOMMU parameters other than ... : amd_iommu=on ...'.
- Remediation shown: 'Enable VT-d / AMD-Vi ... and boot the 'Protected Gaming Mode' entry', which does not remove the parameter.
- Round 2 gives the same result (pre-existing).

Real hardware: plausible on AMD gaming PCs that followed passthrough guides.

**Repro:** evidence/fixes/round3/review/falsefail/ff_matrix.py (case K6) -> .../falsefail/ff_matrix-round3.txt and .../falsefail/ff_matrix-round2.txt: K6 not_met, IO-1 failing, in both rounds.

**Suggested fix:** Either accept amd_iommu=on on protected lines, since the code already reasons that it is a no-op, or keep the FAIL with the remediation 'remove amd_iommu=on: sudo rpm-ostree kargs --delete=amd_iommu=on'.

**Skeptic's reasoning:** REPRODUCED; pre-existing. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Results: K6 is not_met (IO-1) both on the current tree and on the round-2 snapshot (rerun_ff_matrix-round3.txt, rerun_ff_matrix-round2.txt).

Kernel source (sk_source_checks.txt): parse_amd_iommu_options() does not know 'on' and only logs "Unknown option - 'on'". AMD-Vi stays on by default, so the parameter is a no-op.

TGOS itself:
- cmdline.py:334-337 says the same thing, yet IOMMU_TOLERATED applies only off the protected line (:348).
- The IO-1 remediation (enable VT-d/AMD-Vi and boot Protected Gaming Mode) describes what the user already does.
- The detail does name amd_iommu=on.

Realistic: passthrough guides add amd_iommu=on, and appended kargs land on the protected entry.

Not a round-3 regression. Low.

### FF3-8 (low): A PFP 1.06 SPDM device-policy event in PCR 7 fails MB-2, SB-2 and K-1

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** The firmware measures EV_EFI_SPDM_DEVICE_POLICY (0x800000E3; UEFI_VARIABLE_DATA 'devdb' under EFI_DEVICE_SECURITY_DATABASE_GUID, as EDK2 DeviceSecurity logs it) before the PCR 7 separator.

- Round 3 and round 2: not_met, with MB-2, SB-2 and K-1 FAIL. The event type is outside _ALLOWED_TYPES, so the event is treated as relabelled or unexplained.
- Already known in R13.
- Real hardware: rare in consumer PCs in 2026.

**Repro:** evidence/fixes/round3/review/falsefail/ff_matrix.py (case S1) -> .../falsefail/ff_matrix-round3.txt: S1 not_met, MB-2, SB-2 and K-1 failing.

**Suggested fix:** - Add 0x800000E3 and 0x800000E4 to PCR 7's allowed types.
- Bind them with check_event_data the same way as DRIVER_CONFIG and AUTHORITY (digest over the whole UEFI_VARIABLE_DATA).
- Evaluate SPDM authorities like db authorities: a WARN while Epic's position is unknown, never a relabel anomaly.

**Skeptic's reasoning:** REPRODUCED; pre-existing and already documented. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

Results: S1 is not_met with MB-2, SB-2 and K-1 on the current tree and on the round-2 snapshot (rerun_ff_matrix-round3.txt, rerun_ff_matrix-round2.txt).

Cause: 0x800000E3 is outside PCR 7's _ALLOWED_TYPES {DRIVER_CONFIG, AUTHORITY, SEPARATOR, EFI_ACTION}, so the event is treated as an anomaly.

The event itself is legitimate: TCG PFP 1.06 defines EV_EFI_SPDM_DEVICE_POLICY in PCR 7. It is rare on consumer firmware in 2026 and was not observed on hardware.

docs/threat-model.md R13 already lists it ('PCR 7 event types outside the allowlist (e.g. PFP 1.06 SPDM device events) become anomalies'). The finding adds only a concrete fix, which looks sound. Low.

### FF3-9 (low): REMEDIATION["measured"] recommends systemd-boot, which round-3 K-1 rejects, and it is shown for boot-path and seal-parameter failures it does not describe

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** checks.py:160 reads 'Boot through shim + GRUB or systemd-boot with TPM measurements enabled; do not use a boot loader that skips measurements.'

It is the MB-2 remediation whenever MB-2 fails without anomalies or a broken seal (checks.py:250). That covers the unlisted GRUB (G1), MokManager (P5) and initcall_blacklist (K1, K2) cases.

Round-3 K-1 accepts only shim -> allowlisted GRUB -> kernel, so a user who follows the systemd-boot advice will fail K-1.

**Repro:** evidence/fixes/round3/review/falsefail/ff_remediation.py -> .../falsefail/ff_remediation-round3.txt: P5, G1, K1 and K2 all print this text as the MB-2 remediation.

**Suggested fix:** Drop 'or systemd-boot', and derive the MB-2 remediation from the problem that failed:
- boot path: name the unlisted application;
- unclean line or seal parameters: rpm-ostree kargs --delete;
- firmware events before shim: boot directly into TGOS.

**Skeptic's reasoning:** CONFIRMED in code and output. Evidence dir: evidence/fixes/round3/skeptic/falsefail/

The code:
- checks.py:160 sets REMEDIATION['measured'] = 'Boot through shim + GRUB or systemd-boot with TPM measurements enabled; ...'.
- checks.py:250 selects it whenever MB-2 fails without anomalies or a broken seal.

Where the text is printed:
- G1, P5, K1 and K2 (rerun_ff_remediation-round3.txt).
- The genuine rollback case (sk_ff1_rollback.txt).
- P4b (sk_ff6_pcr4_prefix.txt).

Round-3 K-1 accepts only shim -> allowlisted GRUB -> kernel (K-1 remediation at checks.py:425). So a user who follows the systemd-boot advice will fail K-1.

This is a text-only defect with no verdict impact. It is the common root of the remediation complaints in FF3-1, FF3-3, FF3-4 and FF3-6 (P4b), so fixing it once covers those. Low, as reported.

## protocol

### PROTO-1 (medium): Unauthenticated JSON memory amplification exhausts the verifier (json.loads runs before any routing/validation)

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** service.Handler.do_POST (src/tgos/verifier/service.py:569) reads up to MAX_BODY=32 MiB (line 40,555) and calls json.loads(raw) BEFORE it routes the path or checks anything — no session, no TPM, no valid field needed; any path reaches it (the 404 branch at line 576 is after the parse). A JSON array of nested empty lists (depth 32) at ~32 MiB makes CPython allocate ~45x the body. Measured in a fresh process: 32 MiB body -> ~1.46 GiB peak RSS (evidence mem_amplification.txt). Live against my own `tgos verifier` (8095, MemoryMax=4 GiB): one request drove VmHWM 35 MB -> 1.64 GB; 4 concurrent -> 3.32 GB (live_mem.txt). The default handler admits MAX_CONNECTIONS=16, and the lab verifier tgos-verifier.service runs with MemoryMax=infinity/MemorySwapMax=infinity (confirmed read-only), so 16 concurrent 32 MiB bodies -> ~23 GB peak on the 20 GB WSL host -> OOM / swap-thrash. The round-3 verifier-10 fix (connection cap, request deadline) and the disclosed residual (threat-model 4.5, E-033: ‘one client can occupy all slots’) bound slot/thread occupancy, NOT per-request parse memory, so this is beyond what is documented.

**Repro:** evidence/fixes/round3/review/protocol/mem_amplification.py (in-process, per-payload RSS) and live_mem.sh + live_mem_client.py (live, against a reviewer-owned capped verifier on 8095); outputs mem_amplification.txt and live_mem.txt

**Suggested fix:** Route by path BEFORE json.loads: parse only the two known endpoints. Keep the 32 MiB cap only for POST /v1/sessions/<id>/evidence (the IMA list) and give POST /v1/sessions a small cap (session requests are a few KiB); reject other paths on Content-Length alone. Bound parser cost: limit JSON nesting/container count (e.g. a size-limited incremental decoder, or reject depth beyond a small bound) and consider lowering MAX_CONNECTIONS or adding a per-client connection limit. Independently, add MemoryMax= to tgos-verifier.service and the image's verifier unit so a parse blow-up fails closed instead of OOMing the host.

**Skeptic's reasoning:** CONFIRMED on the current tree (src/tgos/verifier/service.py sha256 31a781e1). do_POST (service.py:550-576) accepts up to MAX_BODY=32 MiB on EVERY POST path and runs json.loads(raw) at line 569 BEFORE routing (parts computed line 567, endpoint dispatch 572-576, the 404 branch at 576 is after the parse); there is no per-path cap and MAX_CONNECTIONS=16. Re-ran the reviewer's in-process script unchanged: nested-lists 32 MiB -> 1455 MiB peak RSS, 45.5x amplification (evidence .../skeptic/protocol/proto1_mem_amplification_rerun.txt). Live against my OWN verifier (port 8094, systemd MemoryMax=4G, MemorySwapMax=0): one 32 MiB body drove VmHWM +1529 MiB; 16 concurrent 32 MiB bodies OOM-killed it outright (kernel CONSTRAINT_MEMCG oom-kill, anon-rss 4.1 GB, process gone, /healthz refused); 16x4 MiB bodies pushed it to ~1.2 GB and made /healthz time out mid-burst (proto1_live.txt). Confirmed read-only that the lab tgos-verifier.service runs MemoryMax=infinity/MemorySwapMax=infinity and that NO shipped systemd unit (image/ or packaging/) sets MemoryMax, so a parse blow-up OOMs the 20 GB WSL host instead of failing closed. This is genuinely beyond what is documented: threat-model 4.5 / E-033 bound slot and thread occupancy, and the 'very large IMA lists' row bounds body SIZE via HTTP 413, neither bounds per-request parser memory. One correction to the reviewer's numbers (does not change the verdict): the '16 concurrent -> ~23 GB' extrapolation is too high because CPython's GIL serializes the C json scanner, so only a few parsed bodies peak simultaneously (16x4 MiB peaked ~1.2 GB, not 3.2 GB); nonetheless a single unauthenticated client demonstrably OOM-killed a capped verifier, so the unauthenticated remote-DoS finding holds. Severity medium is appropriate: unauthenticated availability loss beyond documented limits, but not an attestation-integrity bypass (it cannot forge a pass).

### PROTO-2 (low): verify-result accepts a signed result with no expires_at as valid forever

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** cli.cmd_verify_result (src/tgos/cli.py:197-198) only enforces expiry when the field is present: `exp = r.get("expires_at"); if exp is not None and (... time.time() > exp)`. Every pre-round-3 result lacks expires_at (round 3 added RESULT_TTL=600 / expires_at), and 74 such results already sit in /srv/tgos-lab/verifier/results. A week-old result with expires_at removed, re-signed by the verifier key, passes `tgos verify-result --public-key <pinned>` with rc=0 (‘signature valid (pinned verifier key)’), while the same result carrying a past expires_at correctly gives rc=1 ‘EXPIRED’. A relying party pinning the verifier key thus treats an old (pre-fix) result as fresh indefinitely. Needs a validly-signed DEVELOPMENT-verifier result.

**Repro:** evidence/fixes/round3/review/protocol/probe_minor.py (OBS-1); output probe_minor.txt

**Suggested fix:** In cmd_verify_result treat a missing/non-numeric expires_at as a failure (rc=1) rather than skipping the check, or additionally bound issued_at age against a max result lifetime; document that results without expires_at are rejected.

**Skeptic's reasoning:** CONFIRMED on the current tree (src/tgos/cli.py sha256 c02fc9c2). cmd_verify_result lines 197-198: exp = r.get('expires_at'); the expiry gate runs only `if exp is not None`, so a result with no expires_at skips it. Reproduced on GENUINE data with NO re-signing (stronger than the reviewer's re-signed probe): the lab results dir holds 149 signed results, of which 74 are real pre-round-3 (verifier v0.1.0) results that lack expires_at and are signed by today's lab verifier key. Running the real CLI `python3 -m tgos verify-result <genuine 53.4h-old met_on_virtual_tpm legacy result> --public-key <today's key>` returns rc=0 'signature valid (pinned verifier key)'. Control: a genuine result WITH a past expires_at (27.5 h old, RESULT_TTL=600 s) correctly returns rc=1 'the result EXPIRED' (evidence .../skeptic/protocol/proto2_legacy_results.txt). Realism bound I verified: legacy results carry subject=None and relying_party_challenge=None, so an RP that passes --challenge or --expect-ak-name rejects them (both gave rc=1); the gap bites only a key-pinning relying party that runs bare verify-result with no freshness challenge. Low severity is correct: it is a defense-in-depth lapse (missing field should fail closed) that requires a genuine verifier-signed result, not a forgery.

### PROTO-3 (low): Unprivileged dashboard trusts $TGOS_RUN_DIR/status.json for the local verdict and labels it ‘Root status helper’

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** sources.py binds RUN_DIR from the environment (src/tgos/dashboard/sources.py:16-18) and gather() reads the local status snapshot from $TGOS_RUN_DIR/status.json with no signature or provenance check. The installed GUI launcher (packaging/dashboard/launcher.py.in) is `python3 -I`, which clears PYTHON*/site but NOT application env vars like TGOS_RUN_DIR. An unprivileged user launching the dashboard with TGOS_RUN_DIR pointing at a status.json they wrote gets the GUI showing verdict ‘MET’ with source kind ‘helper’ (labelled ‘Root status helper (tgos-status.service)’), path = their file. Reproduced: forged file -> state ‘met’/‘MET’ source helper; control (no override) -> ‘none’/‘unknown’. Impact is limited to the viewer’s own GUI; the signed remote-attestation panel is unaffected (it re-verifies the pinned key, and /etc/tgos/attestation.conf and /var/lib/tgos/attestation/latest.json are root-owned, not env-redirectable), so no cross-user or relying-party trust is crossed — but a screenshot of the GUI is not evidence of the machine’s real local state.

**Repro:** evidence/fixes/round3/review/protocol/probe_minor.py (OBS-2) and the faithful isolated-launcher run; output obs2_dashboard_env.txt

**Suggested fix:** In the installed/root paths do not take the trusted status-snapshot location from the environment (read a fixed /run/tgos/status.json; keep TGOS_RUN_DIR only behind an explicit --status-file/testing flag that already disables actions), and/or verify the snapshot was written by root (st_uid==0, not group/other-writable) before labelling the source ‘helper’; otherwise mark an env-overridden source as untrusted in the UI.

**Skeptic's reasoning:** CONFIRMED on the current tree (src/tgos/dashboard/sources.py sha256 25b8cdf9). sources.py:16-18 binds RUN_DIR/STATUS_SNAPSHOT from $TGOS_RUN_DIR at import, and gather() labels that file source 'helper' with no ownership/signature/provenance check; model.py:851 renders it 'Root status helper (tgos-status.service, /run/tgos/status.json)'. Note: the reviewer's own probe_minor.py OBS-2 does NOT reproduce it (it sets os.environ AFTER the module is imported, so the module-level constant is already bound; its output shows 'none'/'NO DATA') - but the finding is real in a fresh process. I reproduced it faithfully through the REAL entry point: `python3 -I` plus the packaged launcher's sys.path.insert bootstrap (packaging/dashboard/launcher.py.in is '#!python3 -I'; -I ignores PYTHON* but NOT application vars like TGOS_RUN_DIR), running --dump-model as the unprivileged user 'nobody', with TGOS_RUN_DIR pointing at an attacker-written status.json carrying this machine's real boot_id (so it is not flagged stale). Result: status source kind 'helper', label 'Root status helper (tgos-status.service, /run/tgos/status.json)', verdict tile state 'met' / label 'MET'; the file is owned by the caller, never root. Control with no override: 'none' / 'NO DATA' (evidence .../skeptic/protocol/proto3_dashboard_env.txt). Impact is confined to the viewer's own GUI (self-deception): the signed remote-attestation panel re-verifies the pinned key and reads root-owned, non-env-redirectable files, so no cross-user or relying-party trust is crossed. Low severity is correct.

## image

### IMG-1 (high): Masking tgos-protected-hardening.service turns off the IOMMU type lock, and neither tgos status, the dashboard nor the verifier notices

**Skeptic:** CONFIRMED (skeptic severity: medium)

**Scenario:** Root (an admin with the password) has two ways to stop tgos-protected-hardening.service from running on the next Protected Gaming Mode boot. (a) `systemctl mask tgos-protected-hardening.service`: a persistent /etc link to /dev/null that no PCR covers. (b) Appending `systemd.mask=tgos-protected-hardening.service` to the protected entry (rpm-ostree kargs as admin, or the GRUB editor at the console: GRUB has no password because the image ships no user.cfg). The unit's own comment says 'only a mask can' drop it. The next boot then runs without the IOMMU domain type lock: PID 1 keeps CAP_SYS_RAWIO. Nothing reports this. (1) Unmodified `tgos status --json` (cli.cmd_status) gives byte-identical output for a locked boot and a masked boot: exit 3, met_on_virtual_tpm, IO-1 PASS. No file under src/ reads /run/tgos/protected-hardening.json, CapBnd or usermodehelper/bset; on the image only the writer script does. (2) The real Verifier, given the genuine 0.1.1 tgos-dev-protected vector honestly re-measured with systemd.mask on the GRUB linux line (PCR 8, IMA boot_aggregate and PCR 10 recomputed; with nothing appended the method reproduces the vector byte for byte), returns met_on_virtual_tpm (VIRTUAL TPM). K-6 says 'None of the known weakening parameters are present' and MB-2, IO-1 and PM-1 PASS. Masking tgos-protected-sysctl.service as well gives the same result. Even `systemd.debug_shell=1` stays met_on_virtual_tpm because K-6 is outside the EAC verdict, so adding mask to DANGEROUS alone would not change the verdict. The same applies to the desktop and NVIDIA images. Real-install likelihood: needs admin or physical console access, no exploit; plausible for an owner who wants the lock gone.

**Repro:** evidence/fixes/round3/review/image/r1_mask_lock_unseen.py -> r1_mask_lock_unseen.txt. Method check True/True/True/True. Control: met_on_virtual_tpm. With systemd.mask: met_on_virtual_tpm, K-6 pass, IO-1 pass. Part B: '`tgos status --json` output byte-identical for lock active vs. unit masked: True (sha256 8a23f3960705a7f4 / 8a23f3960705a7f4)', 'src/ files that read protected-hardening.json or CapBnd at all: []'. evidence/fixes/round3/review/image/r1_generator_in_image.sh -> r1_generator_in_image.txt (tgos:dev2 and tgos-nvidia:dev): systemd-debug-generator links early/tgos-protected-hardening.service -> /dev/null; `systemctl mask` reports is-enabled: masked; readers of protected-hardening.json: only /usr/libexec/tgos/tgos-protected-hardening. evidence/fixes/round3/review/image/r1_actors_in_image.sh -> r1_actors_in_image.txt: rpm-ostree bootconfig is not passwordless; manage-unit-files is auth_admin; GRUB superusers only if a user.cfg exists, and none is shipped.

**Suggested fix:** Local status: add a runtime check (for example PM-2 'Protected Gaming Mode runtime enforcement', or a local IO-1 sub-check) that runs whenever the measured line is protected. It FAILs locally unless all of these hold: /proc/1/status CapBnd has bit 17 clear; /proc/sys/kernel/usermodehelper/bset has bit 17 clear; /run/tgos/protected-hardening.json exists from this boot with result ok and iommu_type_lock.active true; the unit is neither masked nor failed (LoadState/ActiveState, /etc/systemd/system/<unit> -> /dev/null, /run/systemd/generator.early/<unit>). Put the same facts in the agent's runtime block (attester-reported; they can only add failures). Verifier/policy: on a protected line, make systemd and dracut unit-control words an integrity problem that counts in the verdict (MB-2/IO-1), not only in K-6. Cover systemd.mask=, systemd.unit=, systemd.wants=, systemd.run=, systemd.run_success_action=, systemd.run_failure_action=, systemd.setenv=, systemd.confirm_spawn, systemd.service_watchdogs, systemd.debug_shell and their rd.systemd.* forms. Better: an allowlist of parameter names for the protected entry (kargs.d set plus ostree/root/rootflags/rw/boot/BOOT_IMAGE/console/quiet/rhgb/splash plus the Bazzite hardware kargs). Fix the unit comment, which claims the result file makes a mask visible.

**Skeptic's reasoning:** Reproduced offline, in both images, and live. Evidence folder: evidence/fixes/round3/skeptic/image/

**Re-runs**
- r1_mask_lock_unseen.py gave output identical to the reviewer's (rerun_r1_mask_lock_unseen.txt).
- r1_generator_in_image.sh and r1_actors_in_image.sh on tgos:dev2 and tgos-nvidia:dev were also identical (rerun_r1_*.txt).
- The images' units, scripts and tgos code are byte-identical to the repo. No system.conf(.d) drop-in other than the unit's reduces PID 1's bounding set (sk_image_facts.txt).

**Live run** (throwaway fix3-skimg: Fedora 45 with the real 0.1.1 units, my own verifier on :8094, VIRTUAL TPM, now deleted; live/live-fix3-skimg.txt):
- Boot B, after `systemctl mask`: PID 1 CapBnd is 000001ffffffffff and no protected-hardening.json exists. Local `tgos status` says met_on_virtual_tpm (exit 3); remote attestation also says met_on_virtual_tpm. Both checks arrays are identical in every field to the lock-active boot A (live/status-*.json, live/attest-*.json). Root then set the unbound virtio-rng group to identity under lockdown=integrity (rc=0).
- Boot C, with systemd.mask on the measured protected line: the generator masked the unit and the TPM-bound measured_kernel_cmdline contains the word. K-6 still says 'None of the known weakening parameters'; verdict met_on_virtual_tpm.
- K-6 and the clean-line rule also pass other unit-control words, such as systemd.wants=debug-shell.service and systemd.unit=emergency.target (sk_k6_unit_control.txt).

**Why medium, not high**
1. The /etc-mask blind spot is already documented and disclosed to the vendor: threat-model R2 and R10 [OPEN], vendor-submission §7, and requirements-matrix 'No implemented check yet: TGOS-IO-3'.
2. The EAC verdict is correct by design: K-6 is not in EAC_V2_CHECKS, and Epic's boot-time IOMMU requirement still holds.
3. The measured path gives the owner nothing beyond /etc. The GRUB-console actor is root-equivalent anyway (init=/bin/bash, systemd.debug_shell=1).
4. 'Nothing reports this' is only half true. A real identity downgrade present at status time fails local IO-1 (boot B2: '[runtime] 1 IOMMU groups in identity', not_met). Remotely the IOMMU state is attester-reported, so a malicious root can hide it.

**Still real**
- K-6 gives a false PASS on TPM-bound evidence, contrary to the TGOS-K-6 requirement text.
- No TGOS tool (status, dashboard, agent) reads the lock state.
- The unit comment ('result file and journal make visible') is misleading.
- The R2 wording ('learns of it ... from attester-reported runtime data') is wrong: no such data is reported.

### IMG-2 (medium): Measured sysctl values drift after boot without tgos-protected-sysctl re-running; status shows ptrace_scope drift only as a K-9 WARN and never checks dmesg_restrict or ldisc_autoload

**Skeptic:** CONFIRMED (skeptic severity: low)

**Scenario:** Bazzite's `ujust reisub enable|disable` (sudo) runs `systemctl restart systemd-sysctl`. That re-applies /usr/lib/sysctl.d/10-default-yama-scope.conf (kernel.yama.ptrace_scope = 0) over the measured sysctl.kernel.yama.ptrace_scope=1. This is the only measured key that sysctl.d overrides in either image. tgos-protected-sysctl.service (oneshot, RemainAfterExit, After=systemd-sysctl, no PartOf/BindsTo, no systemd-sysctl drop-in) does not run again, and /run/tgos/protected-sysctl.json still says result ok. `tgos status` then shows only K-9 WARN and the verdict stays met_on_virtual_tpm. kernel.dmesg_restrict (measured) and dev.tty.ldisc_autoload (set by the hardening) are not RuntimeState fields. Lowering them leaves the status output byte-identical. The script's docstring says protected-sysctl.json is 'read by the dashboard and `tgos status`'; nothing reads it. tuned is not a vector: no bazzite tuned profile sets a measured key, and tuned's reapply_sysctl reads only /run/sysctl.d and /etc/sysctl.d. Real-install likelihood: reisub is a common Bazzite recipe; needs the admin password.

**Repro:** evidence/fixes/round3/review/image/r3_sysctl_rerun_in_image.sh -> r3_sysctl_rerun_in_image.txt (both images): '/usr/lib/sysctl.d/10-default-yama-scope.conf ... kernel.yama.ptrace_scope = 0'; the unit has no PartOf/BindsTo; '(systemd-sysctl.service names no TGOS unit)'; 80-bazzite.just:134/139 'sudo systemctl restart systemd-sysctl.service'; the tuned profiles set no measured key. evidence/fixes/round3/review/image/r3_status_after_sysctl_drift.py -> r3_status_after_sysctl_drift.txt: after the re-run, 'ptrace_scope=0 ... protected-sysctl.json result=ok', 'verdict met_on_virtual_tpm, K-9 warn'; 'status output identical for as booted vs dmesg_restrict/ldisc_autoload lowered: True'; the RuntimeState field list has no dmesg_restrict or ldisc_autoload.

**Suggested fix:** On protected boots, have tgos-protected-sysctl also write the measured values to /run/sysctl.d/99-tgos-protected.conf (add ReadWritePaths=/run/sysctl.d). Every later systemd-sysctl run, `sysctl --system` and tuned reapply then restores them. Also add PartOf=systemd-sysctl.service so a restart re-runs the unit. Add dmesg_restrict (and ldisc_autoload) to RuntimeState and K-9. Have local status compare the running values with /run/tgos/protected-sysctl.json and the measured line, and report drift as such. Correct the docstring.

**Skeptic's reasoning:** Reproduced, including live. Same evidence folder: .../evidence/fixes/round3/skeptic/image/

**Re-runs and existing evidence**
- r3_status_after_sysctl_drift.py and r3_sysctl_rerun_in_image.sh gave identical output (rerun_r3_*.txt).
- The lead's real 0.1.1 boot (evidence/M5/update-test-iso-0.1.0-to-0.1.1.txt) shows protected-sysctl.json with ptrace_scope before=0, after=1. So systemd-sysctl does override the measured value.
- yama-ptrace-enable ships the scope-0 file. Nothing in the images references tgos-protected-sysctl (sk_image_facts.txt).

**Live run** (fix3-skimg with the real yama-ptrace-enable package and the real unit; live/live-fix3-skimg.txt). Bazzite's exact `ujust reisub enable` commands gave these results:
- ptrace_scope went from 1 to 0.
- tgos-protected-sysctl was not re-run (ExecMainStartTimestampMonotonic stayed 7739853), and protected-sysctl.json still says result=ok.
- `tgos status`: K-9 went from pass to warn; verdict stayed met_on_virtual_tpm.
- Setting dmesg_restrict=0 and ldisc_autoload=1 left all 21 checks unchanged.
- Nothing reads protected-sysctl.json, so the docstring claim is false.

**Why low, not medium**
- The ptrace drift is reported: K-9 WARN shows 'ptrace_scope=0' next to the measured value, and K-9 is a WARN-level TGOS row by design.
- It needs sudo and lasts only until the next boot (the unit re-applies the value at every boot).
- It falls back to stock Bazzite behaviour, the EAC verdict excludes these rows by design, and a root owner can lower them anyway (threat-model R10).

**Still real**
- The unit fails its stated purpose after a common recipe.
- TGOS-K-9 lists dmesg_restrict=1, but K-9 never checks it.
- The docstring is wrong.

### IMG-3 (low): tgos-protected-sysctl does not confine sysctl.* targets to /proc/sys

**Skeptic:** CONFIRMED (skeptic severity: nit)

**Scenario:** For each sysctl.* word on the measured protected line, the root unit writes to Path('/proc/sys') / kcmd.sysctl_path(key). For `sysctl..a.b.c` or `sysctl//a/b/c`, sysctl_path returns '/a/b/c', an absolute path, so the join drops /proc/sys. The unit then reads and overwrites a file outside /proc/sys, limited only by its sandbox: ProtectSystem=strict leaves /dev, /proc, /sys and /run/tgos writable. The kernel resolves the same word below its proc mount ('sys/<name>') and ignores it. The measured-line policy reports nothing for such a word (integrity_problems=[] and dangerous_params=[]). Real-install likelihood is low: the word has to be on the measured protected line (admin, or the GRUB console), and the line stays measured.

**Repro:** evidence/fixes/round3/review/image/r5_sysctl_path_confinement.py -> r5_sysctl_path_confinement.txt: "sysctl..run.example.target sysctl_path='/run/example/target' target=/run/example/target below /proc/sys: False"; 'integrity_problems=[] dangerous_params=[]'; the image script's lines 38/41/46 show the unconfined join. This is a pure-function check; no file was written.

**Suggested fix:** In kcmd.sysctl_path, return None when the remainder after 'sysctl.' or 'sysctl/' starts with '.' or '/', or contains empty or '..' components. In tgos-protected-sysctl, require f.resolve().is_relative_to('/proc/sys') before reading or writing. On protected lines, treat malformed sysctl words as clean-line problems.

**Skeptic's reasoning:** The defect is real and reproduced live; it has no security impact. Same evidence folder: .../evidence/fixes/round3/skeptic/image/

**Reproduction**
- r5_sysctl_path_confinement.py gave identical output (rerun_r5_sysctl_path_confinement.txt).
- Live boot C on fix3-skimg (live/live-fix3-skimg.txt), with `sysctl..sys.kernel.mm.transparent_hugepage.khugepaged.defrag=0` on the measured protected line:
  - The kernel ignored it ('Failed to set sysctl parameter ... parameter not found').
  - The real tgos-protected-sysctl, under its real sandbox, wrote /sys/kernel/mm/transparent_hugepage/khugepaged/defrag from 1 to 0.
  - The unit reported it as one of the 'measured sysctl parameters in force: 7 of 7'.
  - K-6 passed and attestation was met_on_virtual_tpm.

**Why nit (below low)**
- Only root (rpm-ostree kargs, auth_admin) or someone at the unpassworded GRUB console can put the word on the measured line, and that person is already root-equivalent (init=/bin/bash, systemd.debug_shell=1).
- The unit holds only CAP_SYS_ADMIN and CAP_SYS_PTRACE: no CAP_SYS_RAWIO (so no IOMMU type write) and no DAC override.
- Its writable targets (/dev, /proc, /sys, /run/tgos) are a subset of what root can write directly at runtime.
- sysctl_path turns every '.' into '/', so '..' traversal and names containing dots (PCI addresses, *.json) cannot be reached.

No actor gains anything. It is still worth the trivial confinement fix, because the unit misreports a write outside /proc/sys as a measured sysctl.

**General notes**
- Unit suite: 604 passed, 1 skipped (unit-suite.txt); no source file was changed.
- Lab state: fix3-skimg is deleted. My verifier on :8094 kept running after the script's cleanup (it recorded the wrong PID); I stopped it by hand and removed its state. The script and the log note are updated. tgos-verifier.service and the other VMs were not touched.

## Prover (round 3)

**Not closed / caveats:**

- LIVE clean 'seal=ok + anchor-is-sole-rejecter' could NOT be reproduced on real hardware. The task's realistic variant (replace \EFI\fedora\grubx64.efi with a Fedora-signed vmlinuz so shim starts the kernel DIRECTLY, with initcall_blacklist in LoadOptions to keep IMA off) FAILED TO BOOT: shim 16.1 refused to chainload a bare vmlinuz as its second stage ('Platform does not support this image / Failed to read header: Unsupported / start_image() returned Unsupported'). This is itself a finding - the shim->bare-kernel-direct attack cannot be mounted this way on OVMF (the UKI path CAN, and the anchor handles it). Per the task's fallback clause I proved the seal=ok + anchor-reject case OFFLINE through the real Verifier (decisive: independent-attack.txt + mutation). Evidence: evidence/fixes/round3/prover3/live-fix3-shim-refuses-direct-kernel.txt.
- On the live fc45-uki attack the run also failed MB-1 (quote/seal binding) in addition to the anchor, because the attack script captures the IMA list before quoting while the live kernel keeps extending PCR 10 - a timing artifact of append-attack-uki.py, not a policy issue. So the live run did not ISOLATE the anchor from the seal; that isolation is shown only offline (where PCR 10 is controllable). The anchor itself fired live regardless.
- Acknowledged inherent limits, confirmed unchanged (not bypasses, by design): (a) K-5 remote cannot prove CONFIG_BPF_LSM - v5 K5-c (lying attester on a kernel lacking BPF_LSM) stays met, now labelled measured+attester-reported; (b) IO-1 cannot detect firmware that disables VT-d/AMD-Vi WITHOUT logging Microsoft's 'DMA Protection Disabled' event (non-compliant/lying firmware); (c) PCR 14 is anchored by the PCR-4 grammar, not sealed (boot_aggregate covers PCR 0-9 only); (d) PCR 9 labels are not digest-bound - the TGOS guarantee rests on TPM-bound PCR 4 (verified: A3 relabelled-stub-tags attack still not_met via PCR 4).
- Honest boots where IMA cannot seal for off-cmdline reasons (e.g. TGOS builds tpm_tis_spi/i2c as modules, so IMA runs in TPM-bypass on SPI/I2C-TPM hardware) still fail closed remotely by design (seal=missing -> MB-2 FAIL). P2 shows that on the genuine accepted path a fabricated seal gains the attacker nothing; I confirmed no non-compliant boot can masquerade because the PCR-4 anchor + PCR-8 grammar bind the path and cmdline without IMA.
- Everything verified is VIRTUAL: swtpm vTPM + OVMF under KVM, EK chaining to the lab CA (labelled VIRTUAL throughout; verdicts are met_on_virtual_tpm, never met). No physical-TPM testing was done or claimed.
- The doc_changes in all three engineer reports (docs/threat-model.md, docs/attestation-protocol.md, docs/vendor-submission.md, DEVELOPMENT.md E-030 and the honesty/protocol E- lines) are PROPOSED text only - docs/ and DEVELOPMENT.md are the lead's and were not verified as applied (out of scope for me). The lead should apply them so the written threat model matches the shipped policy.
- Availability / fail-closed (not bypasses, flagged for operations): a grub2 update whose Authenticode digest is not in data/reference/grub-allowlist.json will fail MB-2/K-1 until added with tools/refvalues.py add-grub, and every remote verifier operator must update its own allowlist copy. The build/bootupd pipeline should gate on this (the boot-path engineer's optional item for the image owner).
- Lab-hygiene note from the honesty engineer's own report (not code, not mine to fix): their cleanup `rm -rf /tmp/r3-*` also deleted /tmp/r3-devcheck belonging to another engineer. The lead may need to confirm no other round-3 work depended on it.

**Regressions:** None found. No attack that was not_met became met across the full offline reviewer-exploit battery (60 harness outputs) or the 13-variant anchor matrix; every 'met'/'met_on_virtual_tpm' verdict is a legitimate positive control, a corrected false-FAIL (iommu.passthrough=off, sysctl '/' kexec form, option-ROM authority), or the acknowledged K-5 inherent limit.; Not a regression but worth noting positively: the 2 unit failures the honesty engineer reported (tests/test_vectors_core.py::test_forged_cmdline_text_detected[tgos-dev-general|tgos-dev-protected]) are now FIXED - test_vectors_core.py is 44 passed/1 skipped and the full suite is green with no deselection.

**Tests:** "Independently ran the full suite in tgos-lab (cd <repo> && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/): 595 passed, 1 skipped - matches the stated round-3 baseline exactly, with NO deselection needed (the 2 test_vectors_core failures from the honesty engineer's snapshot are fixed; test_vectors_core.py alone: 44 passed, 1 skipped). Source files were left byte-identical (measured.py sha256 4a9c331d, checks.py 8f19607b, cmdline.py 49814c1e before and after). Mutation/counterfactual checks (requirement 1): the PCR-4 boot-path anchor is load-bearing (neutering measured.tgos_boot_path flips the residual attack from not_met to met_on_virtual_tpm with seal still ok); measured.ima_seal_params is load-bearing for all 5 IMA-weakening parameters (neutering it flips each A5 case to met_on_virtual_tpm). Evidence: evidence/fixes/round3/prover3/unit-suite-independent.txt, independent-attack.txt, mutation-sealparams.txt."

