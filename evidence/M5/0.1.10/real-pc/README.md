# 0.1.10 on the development PC: the load and start 1 (PHYSICAL, 2026-12-23)

Step 2 of [D-140](../../../../docs/decisions.md#d-140) for 0.1.10: the published image (`ghcr.io/mattgrass2001-bit/tgos:0.1.10`, digest
`sha256:221fb451b233c1b4900556e849d68af84f3297f3976f57afcf1e1df5e10b4319`) on the development PC (Radeon RX 9070 XT, Intel PTT, NVMe SSD),
which ran 0.1.9 in Protected Gaming Mode with locally added packages. Level: **PHYSICAL**. Only what is outside each run's `private/`
folder is here: no package names, no UUIDs, no TPM handles, no EK certificate.

## The load ([load/go.log](load/go.log), [tools/go-0110.sh](tools/go-0110.sh))

19:24 to 19:31 UTC, with `sudo rpm-ostree rebase ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.10` (`bootc switch`
refuses on a PC with added packages, KI-08). Checked afterwards: the loaded deployment has 0.1.10's reference, digest and version, and the
same number of added packages; the next start has all 17 words of Protected Gaming Mode and the 25 words that the PC had before, and no
other new word. `tgos-verity-migrate` then looked through the new files: 197,603 had fs-verity already, 0 were left, 2.3 seconds with 3
syncs in 0.7 s ([walk-before.txt](start-1/walk-before.txt)). No restart was made by this work.

Before the load, a staged copy of 0.1.9 was removed from the PC (`rpm-ostree cleanup -p`): it was the same version as the running one, and
only its update address differed.

## Start 1 ([start-1/](start-1/), [tools/after-restart-0110.sh](tools/after-restart-0110.sh))

The PC was restarted by hand at 22:48 UTC. The record was made at 22:54 UTC, 311 seconds after the start.

| | Seen |
|---|---|
| Version and mode | 0.1.10, `sha256:221fb451...`, kernel 7.3.9-ogc1.1, `tgos.mode=protected`; 0.1.9 is the other entry ([version.txt](start-1/version.txt), [mode.txt](start-1/mode.txt)) |
| greenboot, units | the check passed at 21.1 s; 0 failed units ([greenboot.txt](start-1/greenboot.txt), [failed.txt](start-1/failed.txt)) |
| Counted? | **yes**: PCR 8 holds `[ -n 4 -a 0 = 0 ]`, `decrement boot_counter` and `save_env boot_counter`, and no `set default=1`; the next start is armed too ([counted.txt](start-1/counted.txt), [pcr8-commands.txt](start-1/pcr8-commands.txt)). At the shutdown before it, greenboot had found no loaded update, and TGOS set the count itself, as KI-186's repair is meant to do ([shutdown.txt](start-1/shutdown.txt)) |
| `tgos attest` (the v0.1.10 verifier as a normal user on 127.0.0.1, `--require-physical`, `qualified_signer_check: enforce`) | exit 0, **`met`**, hardware trust physical, boot mode protected; **`verify-result --require-met --require-pass K-10` exit 0**. **K-10 pass**: the kernel and initrd are those of 0.1.10. TPM-1, MB-1, MB-2, SB-1 to SB-4, K-1 to K-6, K-8, K-12, IO-1, IO-2, PM-1 and PM-2 pass; **SB-5 warn, K-11 fail, K-13 unknown**, none of them counted; K-7, K-9, CPU-1, VIRT-1 and MB-3 unknown as in every remote result ([attest-summary.txt](start-1/attest-summary.txt), [verify-result.txt](start-1/verify-result.txt)) |
| `tgos status` | exit 0, **`met`**; the status check during the start said `met` too, 15.6 s after it ([status-exit.txt](start-1/status-exit.txt), [report](start-1/report/report.md)) |
| SB-5 and the GRUB | this start still ran GRUB 2.12-83. 13 seconds into it, GRUB 2.12-84 was put on the EFI partition, and the file there is byte for byte the image's ([boot-loader.txt](start-1/boot-loader.txt)). This PC's firmware lacks Microsoft's certificate of 2023, for which bootupd alone would have refused the update (KI-260); [D-217](../../../../docs/decisions.md#d-217)'s program let it through, seen on a PC for the first time. From the next start on SB-5 should pass, as in VMs (E-500); **not seen on this PC yet** |
| K-11, K-13 | as with 0.1.9 (E-492): both need a mark that an image cannot carry itself, and this PC's own deployment, `af30cf1c...`, is on no published list |
| The walk of `tgos-verity-migrate` | 0.2 s, nothing to do: the run after the load had marked the new version ([walk.txt](start-1/walk.txt)). So D-226's limits are not measured again here |
| TPM | persistent handles, NV indices and flags the same before and after; lockout counter 0 before and after ([tpm-state.txt](start-1/tpm-state.txt)) |
| Kernel log | no line "FILE CORRUPTED" (KI-279), where 0.1.9's second start had 20; this start's walk had nothing to read, so it is a weak sign. 9 lines of priority err or worse; their text names the PC's devices and is not published ([kernel-log.txt](start-1/kernel-log.txt)) |
| Closed modules | 90 lines, none of the modules loaded ([modules.txt](start-1/modules.txt)) |
| First-start report | every check PASS, the TPM INFO ([report.md](start-1/report/report.md)) |

So D-140 step 2 is met: on a counted protected start of the published 0.1.10, `tgos attest` gave K-10's pass and `met` (PHYSICAL, one start).

0.1.8, which was the older entry, left the boot menu with this update. The guide says so: an older version stays as a third entry only until the next update (D-157).

## Back to the address `stable` ([back-to-stable.txt](back-to-stable.txt))

After `stable` had moved, the PC was given its normal update address again (23:12 to 23:13 UTC): the same image, the same added packages and the same 25 kernel
parameters, loaded for the next ordinary restart. Until then the PC follows the fixed address `:0.1.10`. Whether 0.1.9 stays in the boot menu after that restart
(D-157) is to be looked at then.

## Not shown

A second start, and with it GRUB 2.12-84 on a real PC. Other PCs, an NVIDIA card, a board of KI-276. A start that does not pass greenboot's
check, and the way back to 0.1.9. A game. A verifier on another machine (the verifier ran on the PC that it judged).
