# First start of TGOS 0.1.10 (PHYSICAL, 2026-12-23 22:54 UTC)

Made by `tools/first-start-report.py`, read-only, 311 s after this start. It names what it saw, not why. Raw output is in raw/; in what was read, the PC's names, UUIDs, MAC addresses, disk ids, e-mail addresses, home folders, certificates and the TPM's reset count are replaced.

| Check | Result | What was seen |
|---|---|---|
| A new version started | PASS | running 45.20261221-tgos.0.1.10 (sha256:221fb451b233...); other entry 45.20261207-tgos.0.1.9 (sha256:739541a962cb...); loaded none |
| First start of this version | PASS | kernel and initramfs of this start a9efbdebfd5c..., of the previous start of Linux 2a069a97c1d1...: the previous start ran another deployment |
| Status check during the start (tgos-status.service) | PASS | first run's snapshot at 15.6 s: verdict met; it waited for nothing; the dashboard's file /run/tgos/status.json: verdict met, taken 15 s after the start |
| No CryptographyDeprecationWarning in this start (KI-02) | PASS | none in 7185 lines of this start's journal |
| sudo tgos status now | PASS | exit 0, verdict met; not pass: SB-5 warn, K-11 fail, K-13 unknown |
| Graphics card kept powered (KI-80) | PASS | 0000:03:00.0: switched off for this boot, power/control on; amdgpu.runpm=0 is not on the command line; amdgpu.ppfeaturemask=0xFFF7FFFF kept |
| greenboot's health check of this start | PASS | passed; unit Result=success ActiveState=active; GRUB's environment: boot_success=0, tgos_counted=running:8576d46c4c0d2cfa9d964dd9cf41f95ee4e8bf2ace7746681415bb6001c9c05f, greenboot_next_deployment_id=8576d46c4c0d2cfa9d964dd9cf41f95ee4e8bf2ace7746681415bb6001c9c05f, boot_counter=4; /boot/grub2/grub.cfg: 7 lines with boot_counter (greenboot's counting), the glued line 'save_env boot_success### END ...' of greenboot 0.16.5 and older (E-177 fact 2) |
| Boot entries and key file | PASS | mode protected; General block up to date: True; key entry: True; key file: current; exit 0 |
| Event log fits the firmware's log area | PASS | event log 54,645 bytes; the firmware's minimum log area (LAML) 65,536 bytes; 10,891 bytes left. The key entry of 0.1.8 adds about 1,422 bytes to every start (E-076's prover) |
| TPM (shown only) | INFO | tpm2_getcap exit 0, manufacturer INTC; EK certificate (RSA, NV 0x01C00002; neither it nor its serial number is stored): issuer CN=ODCA 2 CSME MTP PCH SVN 01 PTT CA |
| Start of the system | PASS | 0 failed units; Startup finished in 11.714s (firmware) + 9.654s (loader) + 3.538s (kernel) + 4.330s (initrd) + 13.592s (userspace) = 42.829s ; clock chip LOCAL; uupd.timer ActiveState=active UnitFileState=enabled |

Kernel command line, scrubbed: `BOOT_IMAGE=(hd1,gpt5)/boot/ostree/default-a9efbdebfd5cc19f3995b27a6fda16b000452b45d99492ad61bcd9016cf3fabc/vmlinuz-7.3.9-ogc1.1.fc45.x86_64 ostree=/ostree/boot.0/default/a9efbdebfd5cc19f3995b27a6fda16b000452b45d99492ad61bcd9016cf3fabc/0 lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2 tgos.mode=protected rhgb quiet root=UUID=<uuid> vconsole.keymap=us rootflags=subvol=root rw bluetooth.disable_ertm=1 amdgpu.ppfeaturemask=0xFFF7FFFF systemd.import_credentials=no ima_policy=critical_data`

## Not done by this report

- Look at the dashboard: it should say MET without "Refresh" (it reads the file named in the status row).
- Task 3's attestation by the real TPM (`sudo tgos attest` against a verifier, docs/physical-validation.md): a separate step.
- Let the monitor sleep once, then wake it: the screen must come back, and power/control must still read `on` (KI-80).
- The endorsement key's template (D-123): read only with `--ek-template`, which makes the agent's transient key in the TPM.

## Ready to commit?

Yes: the search of CLAUDE.md rule 4's kinds and for this PC's names found nothing.
