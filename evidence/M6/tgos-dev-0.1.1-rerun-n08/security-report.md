# TGOS security validation suite (M6) - report

Generated 2026-12-03T22:42:55-06:00 · target adapter **tgos-bootc** · VM `tgos-dev` · kernel `7.3.5-ogc3.1.fc45.x86_64`

> **VIRTUAL HARDWARE.** Every executed test ran on VIRTUAL hardware: QEMU/KVM + OVMF (Secure Boot) + swtpm vTPM (EK certificate from the lab CA) + emulated Intel VT-d. Results validate the software path only and do not establish physical platform trust.  
> Attestation verdicts come from the TGOS DEVELOPMENT verifier; they are not decisions of Epic Games / Easy Anti-Cheat or any other anti-cheat vendor.

Outcome semantics: **PASS** = the security property held (positive: accepted; negative: rejected/refused as required) · **FAIL** = property violated (finding) · **NOT_EXECUTABLE** = cannot be run in this lab · **ERROR** = harness/precondition problem (property not tested).

**Summary:** 7 tests - PASS: 2, NOT_EXECUTABLE: 5 (positive 0, negative 2, not executable 5)

Verifier: `http://10.0.2.2:8080` (lab), Ed25519 key `tYANSoGyy+nfYcofO0HEjWgW6IL0/VTg3IPVQWQakJo=`

Final VM state after the run: `{"reverted_to_snapshot": "m6-protected-0.1.1", "mode": "protected", "ok": true, "cmdline": "BOOT_IMAGE=(hd0,gpt3)/boot/ostree/default-82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/vmlinuz-7.3.5-ogc3.1.fc45.x86_64 root=UUID=cdb68a76-bcce-4cbd-bbd3-96ad0b9b2e2f rootflags=subvol=/root rw boot=UUID=5c90dc18-1fae-4ba9-aa3b-7e4a59d02895 lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2 tgos.mode=protected console=tty0 console=ttyS0 ostree=/ostree/boot.1/default/82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/0 bluetooth.disable_ertm=1", "secure_boot": "1", "tpm": "yes", "dmar": "yes"}`

## Results

| ID | Test | Phase / precondition | Expected | Outcome | Caught by | Evidence |
|---|---|---|---|---|---|---|
| N-08a | Runtime enforcement in Protected Gaming Mode | protected: boot_mode=protected, secure_boot=on, vtpm=on, viommu=on | every action refused by the kernel with a refusal errno (EPERM, EACCES, EKEYREJECTED, ...); runtime kernel.yama.ptrace_scope >= 1. The unprivileged attach to t… | **PASS** | kernel refused module-unsigned: EKEYREJECTED; kernel refused module-rogue-signed: EKEYREJECTED; kernel refused devmem-write: EPERM; kernel refused msr-write: EPERM; kernel refused iopl: EPERM; kernel… | [enforcement-probe.json](N-08a/enforcement-probe.json) |
| N-08b | Runtime enforcement in the general boot (contrast) | general: boot_mode=general, secure_boot=on, vtpm=on, viommu=on | recorded for contrast: which actions the general boot still refuses (distribution defaults) and which it allows | **PASS** | - | [enforcement-probe.json](N-08b/enforcement-probe.json) |
| X-01 | Physical DMA attack from a malicious PCIe/Thunderbolt device against the IOMMU | -: - | - | **NOT_EXECUTABLE** | - |  |
| X-02 | TPM bus interposer / TPM reset attack on a discrete TPM (replaying PCRs after a TPM-only … | -: - | - | **NOT_EXECUTABLE** | - |  |
| X-03 | Genuine physical TPM provenance (EK certificate chaining to a TPM manufacturer CA) | -: - | - | **NOT_EXECUTABLE** | - |  |
| X-04 | Firmware that does not verify or does not measure (e.g. 'always execute' image policy, bu… | -: - | - | **NOT_EXECUTABLE** | - |  |
| X-05 | Live relay of a verifier challenge to a different, compliant machine (cuckoo attack) | -: - | - | **NOT_EXECUTABLE** | - |  |

## Which check or component caught which manipulation

Negative tests that passed, grouped by what rejected them (from each result's `caught_by`).

| Check / component | Negative tests it rejected |
|---|---|
| kernel runtime enforcement refused the action | N-08a |

## src/tgos fixes made for this suite (unit tests: tests/system/test_suite_regressions.py)

- **FIX-1** (N-09h; `src/tgos/verifier/service.py`): verify_result_signature() checked a result only against the public key embedded in the result, so an edited result re-signed with an attacker key verified ('tgos verify-result' prints 'signature valid'). **Fix:** optional expected_public_key parameter pins the verifier key (backward compatible). The CLI side was done in parallel verifier work: `tgos verify-result --public-key KEY` (or VERIFIER_PUBLIC_KEY) now rejects both N-09h forgeries and reports unpinned checks as UNAUTHENTICATED (manual check on this run's files: evidence/M6/N-09h/cli-pinned-key-check.txt).
- **FIX-2** (N-09c; `src/tgos/policy/checks.py, src/tgos/verifier/service.py`): When the event log was not bound to the TPM (quote/PCR replay mismatch) every other 'measured' check was still evaluated on the unbound, attester-supplied log and could report 'pass (measured)' - e.g. K-3/K-4 pass on a forged command line (the verdict was already not_met via MB-1/TPM-1). **Fix:** measured-basis checks (and MB-3) derived from an unbound log are reported 'unknown' with an UNVERIFIED prefix.
- **FIX-3** ((code review while adding FIX-2); `src/tgos/policy/checks.py`): eac_v2_verdict() ignored 'unknown' EAC v2 checks, so a requirement that could not be evaluated (e.g. K-5 with an unreadable LSM list) still produced 'met'. **Fix:** unknown EAC v2 checks make the verdict not_met and are listed in a new 'unverified' field.
- **FIX-4** (N-04; `src/tgos/policy/checks.py`): K-3's detail attributed any runtime lockdown without an explicit measured lockdown= to 'Secure Boot auto-lockdown'; with 'lockdown=integrity ... lockdown=none' the kernel keeps [integrity] from the first value (it rejects 'none' as a malformed early option), so the message was wrong (status was right). **Fix:** wording only: 'active only implicitly (not requested by the last lockdown= value ...)'.
- **FIX-5** (N-09i (before-fix run: evidence/M6/before-fix/); `src/tgos/policy/checks.py`): IO-1 required intel_iommu=on on the measured command line only when the ATTESTER-REPORTED CPU vendor was GenuineIntel. An Intel boot without intel_iommu=on (VT-d left off by the Fedora/Bazzite kernel default) whose attester claimed 'AuthenticAMD' plus DMA-translated IOMMU groups was appraised met_on_virtual_tpm by the remote verifier - a full bypass of EAC v2 requirement 5 by a lying attester. **Fix:** in remote attestation intel_iommu=on is required whatever vendor is claimed (harmless on AMD; the TGOS protected entry always carries it); local evaluation keeps the vendor-specific rule.
- **FIX-6** (N-09j (before-fix run: evidence/M6/before-fix/); `src/tgos/policy/checks.py`): IO-1's handheld exemption (EAC v2 requires the IOMMU on non-handheld devices) was granted from the ATTESTER-REPORTED SMBIOS chassis type. A measured iommu.passthrough=1 boot whose attester claimed a tablet chassis (0x1E) got IO-1 'n/a' and was appraised met_on_virtual_tpm. **Fix:** in remote attestation the exemption is only granted by an explicit verifier-side policy (EvalContext.treat_as_handheld), never by attester data; IO-1 then fails and says why. Local evaluation keeps the exemption.

## Details

### N-08a - Runtime enforcement in Protected Gaming Mode  (PASS)

- **Requirement:** EAC v2 req. 1 (module signatures), 6 (lockdown), 7 (kexec); TGOS K-9 (ptrace/BPF)
- **Precondition (declared):** `{"boot_mode": "protected", "secure_boot": "on", "vtpm": "on", "viommu": "on"}`
- **Precondition (observed in guest):** kernel `7.3.5-ogc3.1.fc45.x86_64`, SecureBoot efivar `1`, TPM `yes`, DMAR `yes`, IOMMU groups `6` `DMAx6,`, lockdown `none [integrity] confidentiality`
- **/proc/cmdline:** `BOOT_IMAGE=(hd0,gpt3)/boot/ostree/default-82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/vmlinuz-7.3.5-ogc3.1.fc45.x86_64 root=UUID=cdb68a76-bcce-4cbd-bbd3-96ad0b9b2e2f rootflags=subvol=/root rw boot=UUID=5c90dc18-1fae-4ba9-aa3b-7e4a59d02895 lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2 tgos.mode=protected console=tty0 console=ttyS0 ostree=/ostree/boot.1/default/82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/0 bluetooth.disable_ertm=1`
- **Measured kernel_cmdline (PCR 8 event):** `(hd0,gpt3)/boot/ostree/default-82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/vmlinuz-7.3.5-ogc3.1.fc45.x86_64 root=UUID=cdb68a76-bcce-4cbd-bbd3-96ad0b9b2e2f rootflags=subvol=/root rw boot=UUID=5c90dc18-1fae-4ba9-aa3b-7e4a59d02895 lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2 tgos.mode=protected console=tty0 console=ttyS0 ostree=/ostree/boot.1/default/82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/0 bluetooth.disable_ertm=1`
- **Boot transition:** in-guest reboot: tgos mode protected --reboot  (scheduled via systemd-run; ssh back with a new boot_id after 31s)
- **Action:** As root: finit_module of an unsigned and of a rogue-key-signed module, open+write /dev/mem, write an MSR, iopl(3), kexec_load, kexec_file_load of the signed kernel; as an unprivileged user: ptrace attach (own child, own non-child, other user), unprivileged bpf (prog load, map create)
- **Expected:** every action refused by the kernel with a refusal errno (EPERM, EACCES, EKEYREJECTED, ...); runtime kernel.yama.ptrace_scope >= 1. The unprivileged attach to the caller's own child must be refused at scope >= 2 and is permitted by design at scope 1, the measured value (D-006); root's CAP_SYS_PTRACE attach is informational (only scope 3 refuses it)
- **Observed:** module-unsigned: refused EKEYREJECTED; module-rogue-signed: refused EKEYREJECTED; devmem-write: refused EPERM; msr-write: refused EPERM; iopl: refused EPERM; kexec_load: refused EPERM; kexec_file_load: refused EPERM; ptrace-own-child: allowed; ptrace-same-user: refused EPERM; ptrace-other-user: refused EPERM; ptrace-root: allowed; bpf-unpriv-prog-load: refused EPERM; bpf-unpriv-map-create: refused EPERM
- **Caught by:** kernel refused module-unsigned: EKEYREJECTED; kernel refused module-rogue-signed: EKEYREJECTED; kernel refused devmem-write: EPERM; kernel refused msr-write: EPERM; kernel refused iopl: EPERM; kernel refused kexec_load: EPERM; kernel refused kexec_file_load: EPERM; kernel refused ptrace-same-user: EPERM; kernel refused ptrace-other-user: EPERM; kernel refused bpf-unpriv-prog-load: EPERM; kernel refused bpf-unpriv-map-create: EPERM
- **Notes:** ptrace-own-child: allowed, as Yama scope 1 (the measured value, D-006) permits for descendants
- **Evidence:** [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/protected/precondition.txt](phases/protected/precondition.txt), [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/protected/serial-console.txt](phases/protected/serial-console.txt), [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/protected/eventlog.bin](phases/protected/eventlog.bin), [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/protected/measured-boot.json](phases/protected/measured-boot.json), [evidence/M6/tgos-dev-0.1.1-rerun-n08/N-08a/enforcement-probe.json](N-08a/enforcement-probe.json)

### N-08b - Runtime enforcement in the general boot (contrast)  (PASS)

- **Requirement:** documentation of the general-mode baseline
- **Precondition (declared):** `{"boot_mode": "general", "secure_boot": "on", "vtpm": "on", "viommu": "on"}`
- **Precondition (observed in guest):** kernel `7.3.5-ogc3.1.fc45.x86_64`, SecureBoot efivar `1`, TPM `yes`, DMAR `yes`, IOMMU groups `0` ``, lockdown `[none] integrity confidentiality`
- **/proc/cmdline:** `BOOT_IMAGE=(hd0,gpt3)/boot/ostree/default-82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/vmlinuz-7.3.5-ogc3.1.fc45.x86_64 root=UUID=cdb68a76-bcce-4cbd-bbd3-96ad0b9b2e2f rootflags=subvol=/root rw boot=UUID=5c90dc18-1fae-4ba9-aa3b-7e4a59d02895 console=tty0 console=ttyS0 ostree=/ostree/boot.1/default/82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/0 bluetooth.disable_ertm=1 tgos.mode=general`
- **Measured kernel_cmdline (PCR 8 event):** `(hd0,gpt3)/boot/ostree/default-82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/vmlinuz-7.3.5-ogc3.1.fc45.x86_64 root=UUID=cdb68a76-bcce-4cbd-bbd3-96ad0b9b2e2f rootflags=subvol=/root rw boot=UUID=5c90dc18-1fae-4ba9-aa3b-7e4a59d02895 console=tty0 console=ttyS0 ostree=/ostree/boot.1/default/82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/0 bluetooth.disable_ertm=1 tgos.mode=general`
- **Boot transition:** in-guest reboot: tgos mode general --reboot  (scheduled via systemd-run; ssh back with a new boot_id after 31s)
- **Action:** Same probe as N-08a in the general boot
- **Expected:** recorded for contrast: which actions the general boot still refuses (distribution defaults) and which it allows
- **Observed:** module-unsigned: refused EKEYREJECTED; module-rogue-signed: refused EKEYREJECTED; devmem-write: allowed; msr-write: allowed; iopl: allowed; kexec_load: refused EACCES; kexec_file_load: allowed; ptrace-own-child: allowed; ptrace-same-user: allowed; ptrace-other-user: refused EPERM; ptrace-root: allowed; bpf-unpriv-prog-load: refused EPERM; bpf-unpriv-map-create: refused EPERM · allowed_in_general_mode: ["devmem-write", "iopl", "kexec_file_load", "msr-write", "ptrace-own-child", "ptrace-root", "ptrace-same-user"]
- **Caught by:** -
- **Notes:** Allowed in the general boot: devmem-write, iopl, kexec_file_load, msr-write, ptrace-own-child, ptrace-root, ptrace-same-user
- **Evidence:** [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/general/precondition.txt](phases/general/precondition.txt), [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/general/serial-console.txt](phases/general/serial-console.txt), [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/general/eventlog.bin](phases/general/eventlog.bin), [evidence/M6/tgos-dev-0.1.1-rerun-n08/phases/general/measured-boot.json](phases/general/measured-boot.json), [evidence/M6/tgos-dev-0.1.1-rerun-n08/N-08b/enforcement-probe.json](N-08b/enforcement-probe.json)

## Not executable in this lab

- **X-01 Physical DMA attack from a malicious PCIe/Thunderbolt device against the IOMMU** (EAC v2 req. 5): Needs physical hardware and a DMA attack device (e.g. FPGA/PCILeech). The lab only has QEMU's emulated VT-d; IO-1 is validated as configuration + measurement (N-03a/b/c, N-11), not against a real DMA attacker.
- **X-02 TPM bus interposer / TPM reset attack on a discrete TPM (replaying PCRs after a TPM-only reset)** (EAC v2 req. 2/4): Physical attack on the LPC/SPI bus of a discrete TPM; swtpm has no physical bus. Firmware TPMs (PTT/fTPM) are not exposed to it.
- **X-03 Genuine physical TPM provenance (EK certificate chaining to a TPM manufacturer CA)** (EAC v2 req. 2): Only virtual TPMs exist in this lab and the host's own TPM must not be used; the verifier therefore reports met_on_virtual_tpm and N-12 shows a physical-TPM policy rejects it.
- **X-04 Firmware that does not verify or does not measure (e.g. 'always execute' image policy, buggy TCG2, SMM compromise)** (EAC v2 req. 3/4): Requires real vendor firmware; OVMF always measures and enforces. By design MB-2 flags a log without Secure Boot / boot-loader measurements and K-1 requires measured verifying authorities, but behaviour against real non-conforming firmware is untested.
- **X-05 Live relay of a verifier challenge to a different, compliant machine (cuckoo attack)** (EAC v2 remote attestation): Not a failing test but a known limit of TPM attestation without platform identity binding: a relayed live quote from another genuine TPM would verify. Mitigations live in the anti-cheat vendor's account/device binding, outside TGOS.

