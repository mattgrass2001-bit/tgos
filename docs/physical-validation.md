# Physical-hardware validation protocol

Only one physical PC has run TGOS so far: the PC this project is developed on, with Intel PTT (the first class
below). 0.1.7 was installed on it by hand, next to Windows. Step 3 gave `met` there, and so did step 4, but with the verifier
on the same PC instead of a second machine. Step 5 passed on it. Steps 6 to 8 were not run, so this PC is not "physically validated" yet
([evidence](../evidence/physical/first-start-2026-12-10.md), DEVELOPMENT.md E-062 to E-064, E-067).
Every lab result uses OVMF, swtpm and an emulated IOMMU (virtual) and is labeled
as such. Two links had been validated on the same PC before, under Windows: the EK certificate chain of its Intel PTT
([evidence](../evidence/physical/intel-ptt-ek-chain.md)), and that TGOS's parser gets from the log of its firmware exactly the values in its TPM
([evidence](../evidence/physical/windows-precheck.md)). This protocol closes the remaining gap on a **dedicated test
machine**: installing Linux changes a PC's boot configuration, which the project rules forbid on the development host
without explicit permission. For that first PC it was given.

## Equipment matrix (minimum)
| Class | Example | Why |
|---|---|---|
| Intel desktop, PTT (On-Die CA) | Core Ultra 200S / Z890 | ODCA chain stored in TPM NV; Intel VT-d |
| AMD desktop, fTPM | Ryzen 9000 / X870 | AMD fTPM roots (Microsoft TrustedTpm), AMD-Vi, `amd_iommu=force_isolation`; with integrated graphics also the GPU's IOMMU group |
| Discrete TPM | Infineon SLB or Nuvoton NPCT module | dTPM bus-interposer class threat (threat model), NV-stored EK cert |
| NVIDIA dGPU | RTX 40/50 series, with the NVIDIA-open image (`tgos-nvidia`). It has no ISO: install the desktop image, then run `ujust tgos-updates nvidia` and restart; it changes to the signed NVIDIA image on GitHub (not Bazzite's `ujust toggle-nvk`; [install-and-recovery.md §6](install-and-recovery.md#6-updates)). This change has been shown only in a lab VM, without an NVIDIA card (step 2) | Universal-Blue-signed NVIDIA modules under protected mode |
| Handheld (optional) | AMD handheld (non-Steam Deck) | IOMMU exemption. Handhelds are not a target yet (D-006); remote attestation never grants the exemption |

## Procedure per machine
0. **Before anything is installed,** if Windows is on the machine: `python tools\check-windows-pc.py --json precheck.json` in this repository. It is read-only and needs no administrator rights. Keep the
   file. It lists the PC's games on the screen only; the file gets their counts per status, no names. If it finds that the firmware's log does not match the TPM, TGOS will say `not_met` on this machine (MB-1): record the PCR numbers and the firmware version, and look for a firmware update first.
1. **Firmware.** Load defaults; enable TPM 2.0, VT-d/AMD-Vi (and "Kernel DMA protection"/pre-boot DMA protection if
   offered); Secure Boot **enabled with the standard (Microsoft) keys**; record firmware version and Secure Boot db/dbx
   update state.
2. **Install** TGOS 0.1.7 from its ISO ([install-and-recovery.md §2](install-and-recovery.md#2-install-from-the-iso)). On the first
   physical PC the first try stopped at the boot files of an old Linux, and the second went through
   ([PHYSICAL](../evidence/physical/first-install-2026-12-10.md), E-062, E-063).
   On Windows, `tools\write-usb.ps1` writes the ISO to a USB stick and reads it back. The stick for that PC was made with it,
   from the 0.1.7 installer and a data partition: read back, it was identical to the image written, bit by bit
   ([evidence](../evidence/physical/usb-stick-0.1.7.txt)).
   Since 0.1.6 an installed TGOS looks at `ghcr.io/mattgrass2001-bit/tgos:stable` once a day and takes a new version only
   with a signature of one of the project's two update keys. These keys are for update images only: they are not in the boot
   chain, which is unchanged. The packages on GitHub have been public since 2026-12-10, and since 11:23 CST that day `stable`
   is 0.1.7 for the desktop and the NVIDIA image ([record](../evidence/M4/0.1.7/github-publish.txt), last section);
   DEVELOPMENT.md section 5a says where the publication stands. A real update from GitHub's registry has been shown in a lab
   VM, with commands given over ssh: 0.1.5 to 0.1.6. After it, the virtual PC accepted the signature from GitHub with the
   project's keys, and a signature that matches no key of the PC was refused; all 30 checks passed
   ([VIRTUAL](../evidence/M5/0.1.6/github-update.txt)). Then a 0.1.6 installed from its unattended lab ISO found 0.1.7 by
   itself, with no switch and no helper: its daily update service loaded 0.1.7 from GitHub under the signature rule. After the
   restart 0.1.7 ran and followed `stable`, and `tgos status` said met on a virtual TPM; all 33 checks passed
   ([VIRTUAL](../evidence/M5/0.1.7/github-update.txt)). The lab started that service at once over ssh
   (`sudo systemctl start uupd.service`) instead of waiting for its timer at 04:00.
   **Not shown yet: a version taken back on GitHub, and a change of version on a physical PC.**
   On the first physical PC the updater app's "Start update" asked GitHub, accepted the signed image and found the version that
   already runs ([PHYSICAL](../evidence/physical/first-start-2026-12-10.md), E-064). The daily update, started by its own
   timer, asked GitHub's `stable` there under the signature rule and found no newer version
   ([PHYSICAL](../evidence/physical/first-start-2026-12-10/update-by-timer.txt), E-069).
   To test one version from start to end, run `ujust tgos-updates hold` once the machine runs 0.1.7
   and record `sudo bootc status`; `ujust tgos-updates` ends the hold.
   `hold` and `nvidia` load from GitHub's registry too. In both lab VMs `hold` worked, run as root over ssh. In the second
   one, on 0.1.7, `nvidia` loaded the NVIDIA image from GitHub the same way, and `desktop` changed back; all 17 checks
   passed, in a VM without an NVIDIA card ([VIRTUAL](../evidence/M5/0.1.7/github-nvidia.txt)).
   When 0.1.6 was installed and used by hand in the lab, the packages were still private: `hold` ended with the
   registry's "unauthorized" and changed nothing ([VIRTUAL](../evidence/M5/0.1.6/by-hand/README.md)).
   After the packages were made public, the same installation was used by hand again, and `hold` worked in its desktop.
   The desktop's password window named the `bootc switch` command; after the password the virtual PC followed
   `ghcr.io/mattgrass2001-bit/tgos:0.1.6`. `ujust tgos-updates` asked for the password the same way and ended the hold:
   the virtual PC followed `stable` again ([VIRTUAL](../evidence/M5/0.1.6/by-hand-public/README.md)). Both times this
   was automated input ([what that means](overview.md#method)), no human tester. On a physical PC `hold` is still untested.
   The known issues of 0.1.6 in this helper ([install-and-recovery.md §6](install-and-recovery.md#6-updates)) are fixed in
   0.1.7, tested with the real bootc, ostree and rpm-ostree on test images ([VIRTUAL](../evidence/M4/0.1.7/helper.txt)).
   One matters here: in 0.1.6 `nvidia` ends a hold without saying so; in 0.1.7 it keeps the hold. On an NVIDIA machine that
   still runs 0.1.6, change the image first and run `hold` after the restart.
   **The installation erases the disk you choose,** unless TGOS goes into empty space on it, next to Windows
   ([install-and-recovery.md §2](install-and-recovery.md#2-install-from-the-iso), step 4).
   If the machine has several disks, the installer selects none by itself: mark only
   the one for TGOS, and check its name and size. When 0.1.5 was installed by hand in the lab, the disk that was not chosen
   stayed bit-identical ([VIRTUAL](../evidence/M5/0.1.5/by-hand/README.md)). When 0.1.6 was installed by hand, the other disk
   stayed bit-identical too, after the installation and again after the first start ([VIRTUAL](../evidence/M5/0.1.6/by-hand/README.md)).
   On a real machine, unplug disks that must not be touched. With Secure Boot on, the installer queues the Universal Blue key. Confirm it in
   MokManager at the first reboot (password `universalblue`). Since 0.1.8 the interactive installer shows the questions and the answers on a
   page after "Restart" (up to 0.1.10 "Reboot System"; in text mode before the installation), and the key also lies on the EFI partition as `TGOS-KERNEL-KEY.cer`
   ([record](../evidence/fixes/real-pc/installer/README.md#3-the-blue-screen), VIRTUAL). If that step was missed, GRUB refuses the kernel
   ("bad shim signature"), and since 0.1.8 the PC itself shows how to enroll the key from disk: follow it, or
   [install-and-recovery.md §7.2](install-and-recovery.md#72-bad-shim-signature-the-kernels-key-is-missing). With 0.1.7 follow
   that row in the recovery table of [install-and-recovery.md §7](install-and-recovery.md#7-recovery). On a PC with Windows and the installer
   of 0.1.8, check the clock too: `sudo cat /root/tgos-ks-clock.log` should end with "as the new system expects it", and Windows should
   show the right time at its next start **[UNTESTED]** on real hardware. Never enroll any other MOK on a protected test machine, except for the
   test in step 6. The first boot may restart once by itself (Bazzite's hardware setup).
3. **Local status** in the default boot (Protected Gaming Mode), after logging in:
   ```
   sudo tgos status --json > status-protected.json; echo "exit $?"
   ```
   Expected: verdict `met`, exit code 0. See "What to expect from K-6, PM-2 and K-10" below.
4. **Attest** against a verifier on a second machine that trusts only physical anchors. On the verifier machine, in this
   repository (Python 3 with the `cryptography` package, version 42 or newer):
   ```
   PYTHONPATH=src python3 -m tgos verifier --host 0.0.0.0 --state ~/tgos-verifier-state --require-physical \
       --trust-physical-dir data/tpm-roots/physical --physical-intermediates-dir data/tpm-roots/intermediates
   curl -s http://127.0.0.1:8080/v1/verifier     # in a second terminal: note "public_key"
   ```
   On the test machine, with that key copied by hand:
   ```
   sudo tgos attest --verifier http://<verifier>:8080 --verifier-key <public_key> --allow-insecure-http \
       --json > attest-protected.json; echo "exit $?"
   ```
   Expected: TPM-1 `pass` with a physical trust anchor, every check listed in `counted_checks` `pass` (SB-2 may be `warn`
   for a graphics card's option ROM), verdict `met`, exit code 0. Record `platform.ek_chain` from the result (since 0.1.9 it names the EK certificate and a CA
   certificate that only the TPM supplied without their subjects, [D-184](decisions.md#d-184); the verifier's stored evidence
   has the certificates).
   - If `tgos attest` cannot reach the verifier (exit code 2), run `curl http://<verifier>:8080/v1/verifier` on the test
     machine. Port 8080 must be open in the verifier machine's firewall. A verifier inside WSL2 is not reachable from other
     machines with WSL's default network: use a real Linux machine.
   - Without `--verifier-key` the result is not authenticated, and the exit code is 5 whatever the verdict.
   - The development verifier speaks plain HTTP, and the agent refuses that to another machine unless
     `--allow-insecure-http` is given. The EK certificate and the boot log then cross the network unencrypted: use an
     isolated test network, or put a TLS proxy in front and use `https://`.
   - Some firmware TPMs (AMD, some Intel) do not store their EK certificate. The agent then fetches it from the TPM vendor's
     service, so the test machine needs internet access. `ONLINE_EK_CERT=no` in `/etc/tgos/attestation.conf` stops that.
     From 0.9 on the agent keeps the certificate and asks about once a month.
   - Stop the verifier after the test. It is a development tool without the limits a public service needs, and it keeps
     its private key and the evidence it received, with the TPM's certificate, in its state directory: keep that outside this
     repository.
5. **Attacks on the attestation,** with the test machine's own TPM and without a restart. On the test machine, in Protected
   Gaming Mode, with every game closed, in a copy of this repository:
   ```
   sudo python3 -B lab/suite/physical.py --out ~/tgos-security
   ```
   It takes three minutes: foreign keys, old, late and changed evidence, a forged result, and a sysctl that root changes.
   Expected: `0 failed`. It has passed on the first PC ([PHYSICAL](../evidence/physical/security-2026-12-11.md), E-067).
   Publish only `summary.txt` and `summary.json`: the folder `raw` beside them holds the TPM's certificate.
6. **The tests that need a restart.** **Not yet: the command below refuses to run on a real PC until its changes after the
   safety reviews have passed a recorded rehearsal in a lab VM and a safety review with the VM** ([HANDOFF-restart-tests.md](../HANDOFF-restart-tests.md),
   steps 3 and 4; **[UNTESTED]** in its present form). Most of them are one command, again in Protected Gaming Mode. Save your work and close
   every program first, Steam too. Then, in a terminal (Konsole), from a fresh copy of this repository:
   ```
   git clone https://github.com/mattgrass2001-bit/tgos tgos-tests
   cd tgos-tests
   sudo python3 -B lab/suite/physical_restarts.py
   ```
   It asks once. Then the PC restarts seven times by itself, in about 15 minutes.
   - After each start the login screen appears. Until the tests are done it answers even the right password with "Login
     Failed"; that is normal. **They are done when you can log in again.** The result:
     `cat /var/lib/tgos-restart-tests/summary.txt`. Expected: `0 failed`. Publish only the two files `summary.*`, not the folder `raw`.
   - If a start hangs (nothing happens for five minutes), hold the power button until the PC is off and switch it on again: the
     tests go on, and that start counts as failed. If the login is still refused an hour after the beginning, restart the PC
     once more: the tests then end by themselves.
   - If you can log in but there is no `summary.txt`, restart once: the tests go on, or end by themselves. If you closed the
     terminal before the first restart, restart once too.
   - If the tests end early while the PC runs one of the changed starts, the PC is meant to restart once more by itself, into
     its ordinary start. If it cannot, `summary.txt` says so. The program's warnings are in the journal:
     `journalctl -t tgos-restart-tests`.
   - **Before you start a game afterward, check that `tgos status` (or the dashboard) says met.** If it does not, restart once.
   - The program stops the daily update's timer at each start and refuses to begin while an update loads; an update that you
     start yourself during the tests ends them at the next start. (Derived from the code and its unit tests, THEORETICAL: not
     yet seen in a start of this version.)

   What it does:
   - Before the first restart it attacks the kernel: foreign modules, `/dev/mem`, a CPU register, kexec. All of it must be
     refused. (The kernel lists the names of refused modules among its measured files until it is restarted, and nobody knows
     what an anti-cheat makes of that. So this comes right before a restart.)
   - Then each start has one change, and the local check and an attestation must both name it: General mode (K-3, K-4 and
     IO-1 fail), `iommu=pt` (IO-1, K-6), `intel_iommu=on` taken out (IO-1), `mitigations=off` (K-6), and TGOS's hardening
     service switched off (PM-2). In two of these starts the PC also lies about itself. The first and the last start are
     ordinary ones and must be `met`.
   - The boot menu takes each change once, and the ordinary entry stays the first one. So nothing stays, and after a changed
     start comes an ordinary one, whatever happens.

   An earlier version ran in a lab VM; this version has run nowhere yet.

   **By hand, at the screen** (* not possible in a lab VM): Secure Boot off; the TPM or the IOMMU* switched off in the firmware; a foreign key enrolled in MokManager* (afterward remove it
   with `sudo mokutil --delete <key file>` and confirm in MokManager); kexec from General mode into a protected kernel command line (a graphics card may hang then). The
   [0.1.7 report](../evidence/M6/tgos-dev-0.1.7/security-report.md) of the lab's suite shows the expected outcome of most of them. Undo each change before the next test.
   **Not on a PC that also has Windows:** after a change of Secure Boot or the TPM, Windows may ask for the recovery key of its encrypted disk, and a TPM that is switched off in the
   firmware can lose the keys it holds for Windows.
7. **DMA** (*, requires equipment such as a PCIe DMA test card under a lab safety plan): in protected mode, attempt reads of
   a test process's memory; expected: IOMMU faults logged (`dmesg | grep -i DMAR`/`AMD-Vi`), no data returned. Record as
   "not executed" if the equipment is unavailable — never infer the result.
8. **Performance.** Last, because the bench tools are not in the image and have to be layered first: follow
   [performance.md §2.2](performance.md#22-physical-machine). Then, from a second Linux machine with SSH key access and
   passwordless sudo on the test machine:
   `python3 bench/run.py --target ssh:<user>@<machine> --out results/<id>` (both modes, 3 performance runs per mode by
   default), with the dGPU. Compare the two modes with each other. The VM numbers say nothing about the cost on real
   hardware ([performance.md](performance.md)).

## What to expect from K-6, PM-2 and K-10

They count in the verdict (decisions D-009 and, for K-10 since 0.1.9, D-106), in addition to the 12 checks for Epic's list.

**K-10 (kernel and initrd of a published release; 0.1.9 on)** should pass on an unchanged installation of a release, in
Protected Gaming Mode; elsewhere it is n/a. It fails if the PC built its own initramfs (`rpm-ostree initramfs --enable`,
`initramfs-etc`: KI-135), and if the verifier does not
know the release (an older `tgos` as the verifier, or a developer build on a newer base). Record the detail: it names the
PCR 9 event and the digest. Seen once on real hardware: K-10 passed on the development PC with `dev`'s agent and verifier
(E-282, PHYSICAL, [record](../evidence/physical/attest-dev-2026-12-16/README.md)). The failures are **[UNTESTED]** on real
hardware (UNIT, E-211).

**K-6 (measured kernel command line)** should pass on an unchanged installation, as it did in the lab. It fails if
somebody added a parameter that weakens the platform, even for an honest reason: `mitigations=off`, `nokaslr`,
`init_on_alloc=0`, a `memmap=` workaround for bad memory, `intel_iommu=off`, `iommu=pt` and similar. `tgos status` names
the word and the command that removes it (`sudo rpm-ostree kargs --delete='<word>'`, then reboot).
- If you did not add the word, report it: TGOS or Bazzite's hardware setup added it on this hardware.
- If the machine does not work without the word, it cannot meet the requirements. Record that as a result.
- K-6 is a reject list. A pass does not prove that an unusual parameter is harmless, so keep `/proc/cmdline` with the results.

**PM-2 (runtime enforcement)** passes locally (basis `runtime`) and remotely (basis `attester-reported`). It fails:
- while the boot splash is still running (`plymouthd` in the detail): log in and run `tgos status` again. Up to 0.1.7 TGOS's
  own check during the start hit that moment at every start of the first physical PC that reached it, 9 of 9 from 2026-12-10
  to 14 ([PHYSICAL](../evidence/physical/starts-2026-12-10-to-14.txt); [known-issues.md](known-issues.md), KI-01). In the
  first start the next check passed ([PHYSICAL](../evidence/physical/first-start-2026-12-10.md), E-064). Since 0.1.8 that
  check waits for the splash, 15 s at most ([VIRTUAL](../evidence/fixes/real-pc/status/README.md), E-073). At the first
  start of 0.1.8 on a real PC, do not press Refresh: `journalctl -b -u tgos-status` should say "waited 0.x s for the end of
  processes from before the capability drop: PID:plymouthd" (or nothing, if the splash was gone in time), with no
  `CryptographyDeprecationWarning`, and the dashboard should show MET **[UNTESTED]**;
- if a measured sysctl was changed after boot: the detail names it and both values;
- if `tgos-protected-hardening` or `tgos-protected-sysctl` is masked or failed. On real hardware a failed unit is a finding:
  save `journalctl -b -u tgos-protected-hardening.service` and `/run/tgos/protected-hardening.json`.

The remote PM-2 only repeats what the test machine reports. It is not evidence of enforcement, so record the local result too.

## Failures that are not faults of the machine

Record these with the details, then try the remedy `tgos status` prints:
- **MB-1 with "Replay mismatch in PCR …" on every start:** the firmware's log is incomplete. Known from other projects for PCR 5 (missing "Exit Boot Services" events) and PCR 0 (a few AMD systems). Keep
  `/sys/kernel/security/tpm0/binary_bios_measurements` and the files in `/sys/class/tpm/tpm0/pcr-sha256/`: they decide whether TGOS may read such a log less strictly ([threat-model.md R13](threat-model.md)).
- **MB-2 and K-1 on every start with a path `Fv(…)/FvFile(…)`:** a program of the firmware itself runs before shim, for example the Absolute/Computrace agent of business laptops. Disable it in firmware setup; if that is not possible, the
  machine cannot meet the requirement.
- **MB-2 and K-1 after using the firmware's boot menu or setup:** some firmware measures these programs before shim. Boot TGOS
  directly from its own boot entry.
- **MB-2 and K-1 on one boot after the firmware lost its boot entries:** shim's fallback program ran. Reboot once.
- **MB-2 and K-1 with "is not an allowlisted GRUB build":** the GRUB on the EFI partition is missing from the reference list, on
  the machine or on the verifier. Record the digest in the detail.
- **TPM-1 with an incomplete EK chain while the quote verified:** the verifier's trust store lacks a certificate. Record the TPM
  model.
- **IO-1 on an AMD APU:** with the kernel of 0.1.7 (7.3.5, the same as in 0.1.5 and 0.1.6; [build record](../evidence/M4/0.1.7/desktop/image-build.txt)) the integrated GPU should be translated like every other device.
  The same holds for the kernel of 0.1.8 (7.3.6): Linux 7.4's change for these GPUs is not in it ([E-060 record](../evidence/M4/0.1.8/base/README.md), VIRTUAL).
  Record `grep . /sys/kernel/iommu_groups/*/type`.

## Reporting
For each machine store the JSON outputs, `/proc/cmdline`, firmware/BIOS settings photos or exports,
`tpm2_getcap properties-fixed`, the EK chain subjects (not the EK certificate itself — it is a unique device identifier —
and not the verifier's state directory), and the signed attestation result. A signed result is valid for 10 minutes; check
it within that time with `tgos verify-result attest-protected.json --public-key <public_key>` (exit code 0) and store the
output. A machine is "physically validated" only when steps 3-6 pass with evidence. On a PC that also has Windows, step 6 is
done without the tests by hand, and the record says so.

At a PC's first start of a new version, `sudo python3 -I tools/first-start-report.py` (from a copy of this repository, after
the login) collects the version, the start's own status check, `tgos status`, greenboot's result, the graphics card's rule, the
boot entries, the event log against the firmware's log area, `tpm2_getcap properties-fixed` and the EK certificate's issuer, with
the PC's names and ids replaced, into one folder that says whether it is ready to commit. It is read-only and does not attest.
With `--ek-template` it also makes the agent's transient endorsement key once, and records only that key's template and
whether D-123's check accepts it, never the key ([record](../evidence/fixes/first-start-ek-template/README.md), E-228, UNIT).
Read the folder before it is committed ([record](../evidence/fixes/first-start-report/README.md), E-225, UNIT; two read-only runs on the
development PC before its first start of 0.1.8, [E-205](../evidence/fixes/first-start-report/baseline-0.1.7/README.md), PHYSICAL;
one at its first start of 0.1.8, with `--ek-template`, [E-280](../evidence/physical/first-start-0.1.8-2026-12-16/README.md), PHYSICAL).
