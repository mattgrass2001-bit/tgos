# First start of TGOS 0.1.7 (PHYSICAL, 2026-12-15 22:46 UTC)

Made by `tools/first-start-report.py`, read-only, 115902 s after this start. It names what it saw, not why. Raw output is in raw/; in what was read, the PC's names, UUIDs, MAC addresses, disk ids, e-mail addresses, home folders, certificates and the TPM's reset count are replaced.

| Check | Result | What was seen |
|---|---|---|
| A new version started | NOT SEEN | running 45.20261125-tgos.0.1.7 (sha256:2f3b51216dad...); other entry 45.20261125-tgos.0.1.7 (sha256:2f3b51216dad...); loaded 45.20261207-tgos.0.1.8 (sha256:f02beaea5abb...). No change to a newer TGOS version is seen in the boot entries |
| First start of this version | NOT SEEN | kernel and initramfs of this start 82785ba11143..., of the previous start of Linux 82785ba11143...: not shown that this is the first start of the running deployment |
| Status check during the start (tgos-status.service) | FAIL | first run's snapshot at 11.7 s: verdict not_met; it waited for nothing; the dashboard's file /run/tgos/status.json: verdict not_met, taken 12 s after the start |
| No CryptographyDeprecationWarning in this start (KI-02) | FAIL | 1 of 369667 lines of this start's journal |
| sudo tgos status now | PASS | exit 0, verdict met; every check pass or n/a |
| Graphics card kept powered (KI-80) | NOT SEEN | 0000:03:00.0: no line of the rule, power/control on; amdgpu.runpm=0 is not on the command line; no amdgpu.ppfeaturemask |
| greenboot's health check of this start | PASS | passed; unit Result=success ActiveState=active; GRUB's environment: boot_success=1; /boot/grub2/grub.cfg: 7 lines with boot_counter (greenboot's counting), the glued line 'save_env boot_success### END ...' of greenboot 0.16.5 and older (E-177 fact 2) |
| Boot entries and key file | FAIL | mode protected; General block up to date: True; key entry: None; key file: None; exit 0 |
| Event log fits the firmware's log area | PASS | event log 52,432 bytes; the firmware's minimum log area (LAML) 65,536 bytes; 13,104 bytes left. The key entry of 0.1.8 adds about 1,422 bytes to every start (E-076's prover) |
| TPM (shown only) | INFO | tpm2_getcap exit 0, manufacturer INTC; EK certificate not read (ImportError: cannot import name 'ekroca' from 'tgos.status' (/usr/lib/tgos/src/tgos/status/__init__.py)) |
| Start of the system | PASS | 0 failed units; Startup finished in 13.696s (firmware) + 9.804s (loader) + 3.541s (kernel) + 3.656s (initrd) + 8.480s (userspace) = 39.179s ; clock chip LOCAL; uupd.timer ActiveState=active UnitFileState=enabled |

Kernel command line, scrubbed: `BOOT_IMAGE=(hd1,gpt5)/boot/ostree/default-82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/vmlinuz-7.3.5-ogc3.1.fc45.x86_64 ostree=/ostree/boot.0/default/82785ba11143516613007518fc57b558e30bcba6f4f87b2d1b84fb8499263ae5/0 lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 efi=disable_early_pci_dma lsm=lockdown,yama,integrity,selinux,bpf,landlock,ipe sysctl.kernel.yama.ptrace_scope=1 sysctl.kernel.kptr_restrict=1 sysctl.kernel.dmesg_restrict=1 sysctl.kernel.unprivileged_bpf_disabled=1 sysctl.kernel.perf_event_paranoid=2 tgos.mode=protected rhgb quiet root=UUID=<uuid> vconsole.keymap=us rootflags=subvol=root rw bluetooth.disable_ertm=1`

## Not done by this report

- Look at the dashboard: it should say MET without "Refresh" (it reads the file named in the status row).
- Task 3's attestation by the real TPM (`sudo tgos attest` against a verifier, docs/physical-validation.md): a separate step.
- Let the monitor sleep once, then wake it: the screen must come back, and power/control must still read `on` (KI-80).

## Ready to commit?

Yes: the search of CLAUDE.md rule 4's kinds and for this PC's names found nothing.
