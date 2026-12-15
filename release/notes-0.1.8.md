TGOS 0.1.8 is a research prototype: a Linux gaming system built on Bazzite, made to meet the platform requirements that anti-cheat vendors publish, legitimately. Read the [README](https://github.com/mattgrass2001-bit/tgos#readme) and the [install guide](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md) before you install it. Use a spare PC: the installation erases the disk you choose unless TGOS goes into free space next to Windows.

**What was tested.** 0.1.8's release run passed every step in lab VMs with a virtual TPM (VIRTUAL, [summary](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M5/0.1.8/summary.txt)). This ISO was installed by hand once in a lab VM before it was published (E-208). No real PC has been installed from it yet. What is shown, and at which level, is in [docs/status.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/status.md). The known issues of this version and of its installer are in [docs/known-issues.md](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/known-issues.md).

**The installer ISO comes in three parts**, because GitHub takes no file of 2 GiB or more. Download `tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part1`, `.part2`, `.part3` and `SHA256SUMS` into one folder. You need about 12.5 GB of free space while you join them; delete the parts afterwards.

- **Windows** (PowerShell in that folder; not yet tried on Windows):
  ```powershell
  cmd /c copy /b tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part1 + tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part2 + tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part3 tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso
  (Get-FileHash tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso).Hash -eq '84d4999516961606bf7b9a962fd7936f8fd8a6a849fe54b363fc2c32f206a2a2'
  ```
  The second line must print `True`.
- **Linux:**
  ```sh
  cat tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part1 tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part2 tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part3 > tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso && sha256sum -c --ignore-missing SHA256SUMS
  ```
  It must end with `tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso: OK`.

The ISO's SHA-256 is `84d4999516961606bf7b9a962fd7936f8fd8a6a849fe54b363fc2c32f206a2a2`. It has been in the repository since the release run ([build record](https://github.com/mattgrass2001-bit/tgos/blob/main/evidence/M4/0.1.8/iso/artifacts.txt)). GitHub also signs it: after publication, the workflow `iso.yml` joins the parts that this page serves and compares them with that SHA-256. Check that signature with `gh attestation verify tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso --repo mattgrass2001-bit/tgos --predicate-type https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100` ([D-100](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/decisions.md#d-100)).

Then write the ISO to a USB stick, boot it in UEFI mode with Secure Boot on, and follow [the guide's section 2](https://github.com/mattgrass2001-bit/tgos/blob/main/docs/install-and-recovery.md#2-install-from-the-iso). At the first start a blue screen (MokManager) asks you to enroll the Universal Blue kernel key; the guide shows which fingerprint to compare.

An installed TGOS updates itself once a day from `ghcr.io/mattgrass2001-bit/tgos:stable`, and only with the project's signature.
