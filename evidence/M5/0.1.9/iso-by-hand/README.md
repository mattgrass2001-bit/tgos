# 0.1.9: one installation by hand from the release run's interactive installer ISO (VIRTUAL, 2026-12-22)

As [E-208](../../0.1.8/iso-by-hand/README.md) did for 0.1.8: the interactive installer ISO that candidate 4's release run built in step 3
(eae9c50b's images; the run's records: [../release-run.log](../release-run.log)), installed as a person would, in a lab VM. Level: **VIRTUAL**,
one run on an empty disk.

## The file and the VM

- **The file:** `tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso`, 6,958,153,728 bytes, sha256
  `0a4b74371cde190bdd04c80420b1f190b132b2a3726337edcd88d67e352b6633` (its own `.sha256`, written by step 3 at 19:39 UTC). It was cut into
  four parts of 1,739,538,432 bytes each ([iso-parts.sh](iso-parts.sh), [SHA256SUMS](SHA256SUMS)); the four parts joined again gave a copy
  with the same sha256, and the VM started from that copy, not from the run's file ([e219-start.sh](e219-start.sh), [start-log.txt](start-log.txt)).
- **The VM:** a new lab VM `iso-hand-019`, one empty 64 GB disk, 4 GB of memory, 4 CPUs, Secure Boot on with Microsoft's keys only and no MOK, a new
  software TPM, an emulated IOMMU, a USB tablet; driven with `lab/vm-display.py`, a picture at each step. The user's password was generated in
  the lab and typed from a file; it appears in no picture and no text here.
- The VM ran beside the release run's steps 4 and 5 (VM `tgos-iso`), so the copying took longer than alone.
- A fault of the set-up: the first start at 19:44:38 ended at once, because the waiter that started it was a systemd unit and took QEMU
  with it when it ended. The VM was started again at 19:45:12 in a unit of its own, before anything was chosen or written.

## The installation

| # | Seen | Done |
|---|---|---|
| [0](pictures/00-start.png) | GRUB of the stick: "Install TGOS 45" (marked) | Enter |
| [1](pictures/01-after-enter.png) | "WELCOME TO TGOS 45.", English (United States) marked | Continue |
| [2](pictures/02-summary.png) | "INSTALLATION SUMMARY": Keyboard English (US), Time & Date Americas/New York, "Automatic partitioning selected" and "No user will be created" marked | Installation Destination |
| [3](pictures/03-destination.png) | the 64 GiB Virtio disk selected, Automatic, Encryption off | Done |
| [5](pictures/05-user-page.png) | "CREATE USER": administrative privileges on, **"Require a password to use this account" on and greyed out** | full name "Lab Tester", the password twice |
| [6](pictures/06-user-filled.png) | user name `ltester`; the password "Strong" | Done |
| [7](pictures/07-after-user.png) | "Administrator ltester will be created"; Begin Installation on | Begin Installation |
| [8](pictures/08-begin-installation.png), [9](pictures/09-deployment-running.png) | "Creating btrfs on /dev/vda3", then "Deployment starting: /run/install/repo/container" from 19:49 | wait |
| [9](pictures/09-installation-end.png) | "Complete!" (about 20:26) | Reboot System |
| [10](pictures/10-kernel-key-page.png) | **TGOS's page "ONE QUESTION AFTER THE RESTART"** with the five answers (Enroll MOK, Continue, Yes, `universalblue`, Reboot) | Restart now |
| [11](pictures/11-after-restart-now.png) | the screen dark | **the stick taken out** (the CD drive emptied through QEMU's control socket, as the guide says: "Remove the stick when the screen goes dark") |

## The first start: MokManager

| # | Seen | Done |
|---|---|---|
| [12](pictures/12-mokmanager.png) | "Perform MOK management": Continue boot (marked), Enroll MOK, ... | Down, Enter |
| [14](pictures/14-view-key-0.png) | View key 0: [Issuer] and [Subject] `CN=ublue kernel, O=Universal Blue`, valid Jul 11 2024 to Jun 17 2124, [Fingerprint] `2B E9 91 E3 B1 B5 40 70 F4 3D` / `80 BB 13 EB C6 57 E5 A3 78 0D` (the same rows as E-208) | Enter |
| [15](pictures/15-back-to-enroll-mok.png), [16](pictures/16-enroll-the-keys.png) | "[Enroll MOK]", then "Enroll the key(s)?" | Down, Enter on Continue; Down, Enter on Yes |
| [17](pictures/17-password-prompt.png), [18](pictures/18-after-password.png) | "Password:", then "Perform MOK management": Reboot | `universalblue`, Enter; Enter on Reboot |
| [19](pictures/19-after-reboot.png) | **TGOS's lock screen, straight from the disk**, 3:32 PM (New York time, the installer's default) | Ctrl+Alt+F3 |
| [20](pictures/20-text-console.png) to [24](pictures/24-root-shell.png) | "tgos login:", the login; "TGOS 0.1.9", "Boot Status: Healthy"; `sudo -i` asked for the password and gave a root shell | the checks |

## The checks after the login

As root on the text console; the output went to the VM's serial console too: [checks-after-login.txt](checks-after-login.txt).
The guest lost keys when they were typed fast (pictures [26](pictures/26-checks-ran.png) and [27](pictures/27-checks-1.png): the first, long
command arrived garbled and did not run; one later command lost a `w`); the checks were then typed again, slower, one by one.

| Check | Seen |
|---|---|
| The version | `IMAGE_VERSION="45.20261207-tgos.0.1.9"` |
| Secure Boot and the keys | `SecureBoot enabled`; MOKs: Fedora's CA and `CN=ublue kernel`, SHA1 `2b:e9:91:e3:...:78:0d` |
| `tgos status` | **MET_ON_VIRTUAL_TPM, exit 3** ([28](pictures/28-status.png), [32](pictures/32-status-exit.png)): TPM-1, SB-5 and VIRT-1 WARN, K-11 FAIL and K-13 unknown (both shown, not counted: 0.1.9's initrd is not yet listed as pinning the deployment), every other check PASS, PM-2 among them; K-10: the kernel and initrd of 0.1.9 |
| `tgos attest --verifier http://10.0.2.2:8080 --allow-insecure-http --verifier-key ...` (the lab's development verifier, 0.1.9) | **MET_ON_VIRTUAL_TPM, exit 3** ([29](pictures/29-attest.png)), "Result of the TGOS DEVELOPMENT verifier" |
| `tgos bootentries status` | **exit 0**: the protected entry, `tgos-general-0`, `tgos-enroll-key`; `/boot/efi/TGOS-KERNEL-KEY.cer: up to date` |
| `bootc status` | booted `ghcr.io/mattgrass2001-bit/tgos:stable`, version `45.20261207-tgos.0.1.9`, `imageDigest: sha256:739541a962cb...`, the digest that step 6 wrote into `release/tested-images.json`; signature `containerPolicy`; no rollback, nothing staged ([30](pictures/30-bootentries-bootc.png)) |
| Failed units | none |
| The closed modules ([31](pictures/31-modules.png)) | `lsmod`: none of `tls`, `bonding`, `sctp`, `rds`, `rxrpc`, `kafs`, `af_key`, `algif_aead` loaded. `modprobe -n -v` by name still shows `insmod` for `tls`, `bonding`, `sctp`, `rds`, `rxrpc`, `af_key` (D-220's `blacklist` stops loading by alias, not by name); for `algif_aead` it printed nothing (exit 0), because 7.3.6 has it built in (`algif_aead_init` is one of the kernel's own [initcalls](../../../../tests/fixtures/kernel/initcalls-7.3.6-ogc4.1.fc45.x86_64.tsv)); it is not one of the modules that D-220 closes |

## Not shown

- A real PC (PHYSICAL), a real TPM, and a disk with Windows' partitions (E-208's second run).
- The first update after the installation, the graphical desktop beyond its lock screen, a second start.
