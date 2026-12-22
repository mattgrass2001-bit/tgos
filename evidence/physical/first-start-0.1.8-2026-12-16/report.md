# First start of TGOS 0.1.8 (PHYSICAL, 2026-12-16 14:43 UTC)

Made by `tools/first-start-report.py`, read-only, 113 s after this start. It names what it saw, not why. Raw output is in raw/; in what was read, the PC's names, UUIDs, MAC addresses, disk ids, e-mail addresses, home folders, certificates and the TPM's reset count are replaced.

| Check | Result | What was seen |
|---|---|---|
| A new version started | PASS | running 45.20261207-tgos.0.1.8 (sha256:f02beaea5abb...); other entry 45.20261125-tgos.0.1.7 (sha256:2f3b51216dad...); loaded none |
| First start of this version | PASS | kernel and initramfs of this start b243f38fecdd..., of the previous start of Linux 82785ba11143...: the previous start ran another deployment |
| Status check during the start (tgos-status.service) | PASS | first run's snapshot at 13.0 s: verdict met; it waited 0.11 s for the end of processes from before the capability drop: 739:plymouthd; the dashboard's file /run/tgos/status.json: verdict met, taken 13 s after the start |
| No CryptographyDeprecationWarning in this start (KI-02) | PASS | none in 7235 lines of this start's journal |
| sudo tgos status now | PASS | exit 0, verdict met; every check pass or n/a |
| Graphics card kept powered (KI-80) | PASS | 0000:03:00.0: switched off for this boot, power/control on; amdgpu.runpm=0 is not on the command line; amdgpu.ppfeaturemask=0xFFF7FFFF kept |
| greenboot's health check of this start | PASS | passed; unit Result=success ActiveState=active; GRUB's environment: boot_success=1; /boot/grub2/grub.cfg: 7 lines with boot_counter (greenboot's counting), the glued line 'save_env boot_success### END ...' of greenboot 0.16.5 and older (E-177 fact 2) |
| Boot entries and key file | PASS | mode protected; General block up to date: True; key entry: True; key file: current; exit 0 |
| Event log fits the firmware's log area | PASS | event log 52,528 bytes; the firmware's minimum log area (LAML) 65,536 bytes; 13,008 bytes left. The key entry of 0.1.8 adds about 1,422 bytes to every start (E-076's prover) |
| TPM (shown only) | INFO | tpm2_getcap exit 0, manufacturer INTC; EK certificate (RSA, NV 0x01C00002; neither it nor its serial number is stored): issuer CN=ODCA 2 CSME MTP PCH SVN 01 PTT CA |
| Start of the system | PASS | 0 failed units; Startup finished in 11.401s (firmware) + 9.989s (loader) + 3.550s (kernel) + 3.613s (initrd) + 11.711s (userspace) = 40.266s ; clock chip LOCAL; uupd.timer ActiveState=active UnitFileState=enabled |
| Endorsement key's template (D-123) | PASS | check_endorsement_key accepted: template L-1 (this checkout's src/tgos/tpm/structures.py); objectAttributes: 0x000300b2 (fixedTPM, fixedParent, sensitiveDataOrigin, adminWithPolicy, restricted, decrypt); keyBits: 2048; exponent as written: 0x00000000 (0 stands for 65537); 314 bytes; the key itself is not stored |

Kernel command line, scrubbed: `BOOT_IMAGE=(hd1,gpt5)/boot/ostree/default-b243f38fecdd9ee49dd1794143763f8e499336252bbfc2af8ab23260e7e59610/vmlinuz-7.3.6-ogc4.1.fc45.x86_64 ostree=/ostree/boot.1/default/b243f38fecdd9ee49dd1794143763f8e499336252bbfc2af8ab23260e7e59610/0 lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2 tgos.mode=protected rhgb quiet root=UUID=<uuid> vconsole.keymap=us rootflags=subvol=root rw bluetooth.disable_ertm=1 amdgpu.ppfeaturemask=0xFFF7FFFF`

## Not done by this report

- Look at the dashboard: it should say MET without "Refresh" (it reads the file named in the status row).
- Task 3's attestation by the real TPM (`sudo tgos attest` against a verifier, docs/physical-validation.md): a separate step.
- Let the monitor sleep once, then wake it: the screen must come back, and power/control must still read `on` (KI-80).

## Ready to commit?

Yes: the search of CLAUDE.md rule 4's kinds and for this PC's names found nothing.
