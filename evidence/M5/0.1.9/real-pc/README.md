# 0.1.9 on the development PC: the load, start 1 and start 2 (PHYSICAL, 2026-12-22)

D-140 step 2 and D-226 on the first real PC: the published 0.1.9 (`ghcr.io/mattgrass2001-bit/tgos:0.1.9`, digest
`sha256:739541a962cbec927c2d5f45e79c84da82e792b11db83acda05d406ea607ea9c`) on the development PC (Radeon RX 9070 XT, Intel PTT, NVMe
SSD with the scheduler `kyber`), which ran 0.1.8 in Protected Gaming Mode with locally added packages. Level: **PHYSICAL**. Only what is
outside each run's `private/` folder is here: no package names, no UUIDs, no TPM handles, no EK certificate.

## The load ([load/go.log](load/go.log), [tools/go-019.sh](tools/go-019.sh))

21:39 to 21:41 UTC. `sudo rpm-ostree rebase ostree-image-signed:docker://ghcr.io/mattgrass2001-bit/tgos:0.1.9` (`bootc switch` refuses
on a PC with added packages, KI-08), then `sudo rpm-ostree kargs --append-if-missing=systemd.import_credentials=no
--append-if-missing=ima_policy=critical_data`: rpm-ostree's path does not bring the words that 0.1.9's kargs.d added (KI-08). Checked
after each step: the staged deployment has 0.1.9's reference, digest and version and the same requested packages as the booted 0.1.8,
none layered from a repository; the next start's parameters hold all 17 words of the staged image's own
`/usr/lib/bootc/kargs.d/10-tgos-protected.toml` and all 23 words of the booted deployment, and no other word. No update ran. The script
was reviewed independently before it ran (two blocking faults found and fixed: rpm-ostree lists three deployments while one is staged,
and the kargs.d file's comment holds a quoted word). The restart at 21:46 UTC was the owner's wish ("Go ahead and restart for me").

## Start 1 ([start-1/](start-1/), [tools/after-restart-019.sh](tools/after-restart-019.sh))

| | Seen |
|---|---|
| Version and mode | 0.1.9, `sha256:739541a9...`, `tgos.mode=protected`; 0.1.8 the other entry ([version.txt](start-1/version.txt), [mode.txt](start-1/mode.txt)) |
| greenboot, units | the check passed at 19.97 s; 0 failed units ([greenboot.txt](start-1/greenboot.txt), [failed.txt](start-1/failed.txt)) |
| Counted? | **no**, as expected after 0.1.8 (KI-186; 0.1.8 arms nothing): PCR 8 holds `[ -n  -a 1 = 0 ]` and no `decrement boot_counter` ([counted.txt](start-1/counted.txt), [pcr8-commands.txt](start-1/pcr8-commands.txt)) |
| Start 2 armed (D-176) | **yes**: at 20.11 s `tgos-count-after-check` "the next starts of 596f905f950be55949e are counted (boot_counter=4)"; grubenv `boot_counter=4`, `boot_success=0`, `tgos_counted=running:X`, `greenboot_next_deployment_id=X`, X the booted deployment, nothing staged ([grubenv.txt](start-1/grubenv.txt), [counting-journal.txt](start-1/counting-journal.txt)) |
| The walk (D-226) | **35.4 s** (126.0 s to 161.5 s); 174,408 objects, 17,490 skipped; **65 syncs in 7.1 s, mean 0.109 s**; post-copy 2.7 s; both deployments marked; "within D-226's limits" (300 s, 1 s per sync). In the lab VM: 631 s and 7.6 s per sync (E-490) ([walk.txt](start-1/walk.txt), [walk-journal.txt](start-1/walk-journal.txt)) |
| `tgos status` | exit 0, **`met`** ([status-exit.txt](start-1/status-exit.txt)) |
| First-start report | every check PASS, the TPM INFO ([report/report.md](start-1/report/report.md)) |
| `tgos attest` (as E-282: the v0.1.9 verifier as a normal user on 127.0.0.1, `--require-physical`, `qualified_signer_check: enforce`; the agent with `--allow-insecure-http` and the pinned key) | exit 0, **`met`**, hardware trust physical; `verify-result --require-met --require-pass K-10` exit 0. **K-10 pass** (0.1.9's kernel and initrd); TPM-1, MB-1, MB-2, SB-1 to SB-4, K-1 to K-6, K-8, K-12, IO-1, IO-2, PM-1, PM-2 pass; **SB-5 warn** (GRUB 2.12-83 lacks the fixes of 2.12-84); **K-11 fail and K-13 unknown**, both not counted (0.1.9's initrd is not listed with `pins_deployment`); K-7, K-9, CPU-1, VIRT-1, MB-3 unknown as in every remote result ([attest-summary.txt](start-1/attest-summary.txt), [verify-result.txt](start-1/verify-result.txt)) |
| TPM | persistent handles, NV indices and the permanent and startup flags the same before and after; lockout counter 0x0 before and after, not in lockout ([tpm-state.txt](start-1/tpm-state.txt)) |
| Closed modules | none loaded ([modules.txt](start-1/modules.txt)) |

Start 1's `met` and K-10 pass are on an **uncounted** start; D-140 asks for them on a counted one, which is start 2.

## Start 2

To come (the owner's second restart).

## Not shown

Start 2. Other PCs, a hard disk, an NVIDIA card. A start that does not pass greenboot's check.
