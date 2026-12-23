# TGOS — Trusted Gaming OS (prototype)

A Linux gaming distribution that aims to **legitimately** meet the platform-integrity requirements modern anti-cheat
asks for, first of all Epic's Easy Anti-Cheat (EAC) Linux v2 (announced 2026-10-14). It does not circumvent, deceive or
patch any anti-cheat, does not impersonate Windows, and adds no signing keys of its own to the protected boot path.

**For anti-cheat vendors and publishers.** On one physical PC running 0.1.7, `tgos status` and an attestation signed by
its real TPM, judged by TGOS's development verifier on the same PC, find Epic's published EAC Linux v2 requirements met
(DEVELOPMENT.md E-064; 0.1.8's verifier and agent gave `met` on the same TPM, E-146), and Fortnite ran 8 online matches
there in Protected Gaming Mode, each in its own EAC session, with no violation and no kick (E-122). That is one PC and TGOS's own verifier: no vendor has reviewed TGOS, and the verifier here is not fit
for a public service. What each anti-cheat asks of a PC, and what TGOS still lacks:
[docs/anti-cheat-trust-gap.md](docs/anti-cheat-trust-gap.md). Short briefs for vendors, not sent yet:
[docs/outreach/](docs/outreach/README.md). TGOS asks vendors for information and decisions, never for an exception.
Weaknesses go to a private report ([SECURITY.md](SECURITY.md)). The repository is under the Apache License 2.0
([licence](#licence)).

## What version 0.1.9 is, and is not

- **0.1.9 is the current version**, released on 2026-12-22 on the Bazzite base of 0.1.8, 45.20261207 with kernel 7.3.6-ogc4.1
  ([D-225](docs/decisions.md#d-225)). Its release run in lab VMs is E-286 ([judged results](evidence/M5/0.1.9/judged-stages.txt)) (VIRTUAL). 0.1.8 repaired the
  faults that the first real PC showed with 0.1.7 and a critical fault of 0.1.5 to 0.1.7 in how enrolled keys are read
  (KI-47, UNIT). 0.1.8's release run passed every step in the lab (E-144, VIRTUAL). What is shown for it, and at which level:
  [docs/status.md](docs/status.md#versions). Releasing raises no level. The next bullets were written for 0.1.7 and name the
  version where it matters; 0.1.8's run is recorded in [evidence/M4/0.1.8](evidence/M4/0.1.8) and
  [evidence/M5/0.1.8](evidence/M5/0.1.8/summary.txt).
- **It is a research prototype, tested mostly on virtual hardware.** Its release run tried signed updates, rollback, the way
  back to stock Bazzite, an unattended installation from its ISO and the dashboard in VMs with a *virtual* TPM, and every
  step passed. The result is `met_on_virtual_tpm`:
  no check that counts fails, but the TPM is virtual and proves nothing about real hardware
  ([summary](evidence/M5/0.1.7/summary.txt), [installation](evidence/M5/0.1.7/iso/judged-install.txt), DEVELOPMENT.md E-057). The installer ISO, the desktop and the
  boot menu were tried by hand with 0.1.4, 0.1.5 and 0.1.6: mouse and keyboard on a VM's screen, by the project's AI
  assistant (records with pictures: [0.1.4](evidence/M5/0.1.4/by-hand/README.md), [0.1.5](evidence/M5/0.1.5/by-hand/README.md),
  [0.1.6](evidence/M5/0.1.6/by-hand/README.md)). 0.1.7 was installed by hand only on a physical PC (DEVELOPMENT.md E-063,
  below); its installer ISO is built the same way as 0.1.6's.
- **It is made to update itself from GitHub, signed.** Once a day an installed TGOS looks at
  `ghcr.io/mattgrass2001-bit/tgos:stable` and takes a new version only with the project's signature. GitHub signs an image
  for that address only if its own build is bit-identical to the one that passed the lab's release test. That is the rule of
  the project's workflow. GitHub's protections for the public repository are on since 2026-12-11 ([state](evidence/M4/0.1.7/github-protections-2026-12-11.txt)), but a workflow
  that someone with push rights adds could still read the signing key (DEVELOPMENT.md section 6). Shown so far: the
  update, the refusal of unsigned and foreign-signed images and the way back, with the lab's own registry and key
  ([log](evidence/M5/0.1.7/update-0.1.6-to-0.1.7.txt)); GitHub built both images of 0.1.7 again, bit-identical to the tested
  ones, signed them and checked them like a PC does: accepted by a PC with 0.1.7 and by one with 0.1.6, refused with another
  key ([log](evidence/M4/0.1.7/github-publish.txt)); and
  the scripts that sign and publish ran with the real tools against a test registry
  ([log](evidence/M4/0.1.7/github-scripts.txt)). The signed images have been public since 2026-12-10, and since 11:23 CST
  that day `stable` is 0.1.7: the run that set it had first checked both images like a PC, without a login
  ([log](evidence/M4/0.1.7/github-publish.txt), last section). **Then an installed 0.1.6 found 0.1.7 by itself**, in a lab
  VM (virtual hardware, but GitHub's real registry and keys; `lab/github-update-test.sh --by-itself`, 33 checks,
  [log](evidence/M5/0.1.7/github-update.txt)): 0.1.6, installed from its lab ISO, already followed `stable` under the
  signature rule. Then only its daily update service ran; no switch, helper or other update command was used. It loaded
  0.1.7 from GitHub under the rule, and after the restart 0.1.7 ran, followed `stable`, and its verdict was
  `met_on_virtual_tpm`. The test gave its commands over ssh as root, and it started that service at once instead of
  waiting for its timer at 04:00. As with 0.1.6, a signature that matches no key of the PC was refused, and `hold` and
  Bazzite's updater passed their checks. A second test on the same VM, also over ssh as root, ran `ujust tgos-updates nvidia`.
  It loaded the NVIDIA image of 0.1.7 from GitHub under the rule; after the restart that image ran with the tested digest,
  its verdict was `met_on_virtual_tpm`, and `ujust tgos-updates desktop` brought the desktop image back (the VM has no
  NVIDIA card; `lab/github-nvidia-test.sh`, 17 checks, [log](evidence/M5/0.1.7/github-nvidia.txt)).
  The first real update from GitHub's registry, 0.1.5 to 0.1.6, had needed one
  `bootc switch`: 0.1.5 does not know TGOS's key, so that one download was protected by HTTPS only (30 checks,
  [log](evidence/M5/0.1.6/github-update.txt)). With 0.1.6, `hold`, its end and the updater app's "Start update" were also
  tried in the desktop of the VM where 0.1.6 had been installed by hand: mouse and keyboard on the VM's screen, by the
  project's AI assistant, not a human tester ([record](evidence/M5/0.1.6/by-hand-public/README.md)). `hold` and its end
  worked, each with the desktop's password window; "Start update" asked GitHub's `stable` and found nothing new, as
  `stable` was then the 0.1.6 that the PC ran.
  On the first real PC the timer started the daily update by itself, and it found nothing newer
  ([log](evidence/physical/first-start-2026-12-10/update-by-timer.txt)).
  Not shown then: a change of version on a real PC (*later:* the development PC went from 0.1.7 to 0.1.8 on 2026-12-16 and was
  `met` at its first start, E-280), the NVIDIA image on a real NVIDIA card, and a version taken back on GitHub (DEVELOPMENT.md section 5a says where the publication stands). 0.1.6 had known issues in the helper
  `ujust tgos-updates` and three wrong or unclear texts on the screen (DEVELOPMENT.md E-054 and E-055). 0.1.7 fixes the
  helper's issues: the plain helper did nothing in a tested version started from the boot menu, `hold` in the newest
  version asked nothing, `nvidia` and `desktop` ended a hold, one piece of advice in a rare state was wrong, and "Restart
  the computer now." came also when nothing was loaded. It fixes two of the texts too: the terminal greeting names TGOS,
  and a switch that fails says in a plain sentence that nothing changed (DEVELOPMENT.md E-057; the helper's test with the
  real bootc, ostree and rpm-ostree in containers: 241 facts in 28 scenarios, [log](evidence/M4/0.1.7/helper.txt)). The
  third text is not changed: Bazzite's updater app calls the image "bazzite:stable" (by its source, the app in the base of 0.1.10 shows TGOS's own name), which belongs to the open item about
  Fedora's and Bazzite's names, and gives the date of the Bazzite base as the last update, on purpose (DEVELOPMENT.md
  sections 5a and 6). For a PC that still runs 0.1.6, [install-and-recovery.md §8](docs/install-and-recovery.md#8-how-updates-were-tested-and-issues-of-old-versions)
  gives the way out, and also says how to stay on a version or go back.
- **Only one physical PC has run it so far** (first start 2026-12-10, DEVELOPMENT.md E-062 to E-064; every start since: [record](evidence/physical/starts-2026-12-10-to-14.txt)). The project lead
  installed 0.1.7 there by hand, next to Windows, from a USB stick ([log](evidence/physical/usb-stick-0.1.7.txt)). The
  first try stopped at an old Linux's GRUB file ([record](evidence/physical/first-install-2026-12-10.md)); the second,
  without that file, went through, and TGOS started once the kernel key had been confirmed. On that PC `sudo tgos status`
  says `met`, and so does an attestation signed by its real TPM, judged by the development verifier on the same PC
  ([record](evidence/physical/first-start-2026-12-10.md)). The check that runs during the start said `not_met`, because it
  came before the boot splash had ended: a fault of 0.1.7, repaired in 0.1.8 (shown in a virtual machine, VIRTUAL, not yet on the real PC,
  [record](evidence/fixes/real-pc/status/README.md)). Attacks on the attestation
  that need no restart (another TPM's keys, old or changed evidence, a forged result) were tried there with the real TPM,
  and each was refused ([record](evidence/physical/security-2026-12-11.md), E-067). Not shown: a second start and
  what needs one (General mode, the other negative tests, a change of version), and any other PC (an AMD processor, a
  separate TPM chip, an NVIDIA card). Two earlier results come from the same PC's Windows: the certificate chain of its TPM
  validates ([evidence](evidence/physical/intel-ptt-ek-chain.md)), and TGOS reads the log of its firmware correctly
  ([evidence](evidence/physical/windows-precheck.md)).
- **No anti-cheat vendor has accepted or reviewed it.** The verifier in this repository is a development verifier, not fit
  for a public service ([limits](docs/threat-model.md)), and the [vendor submission](docs/vendor-submission.md) is a draft
  that has not been sent.
- **One game is verified: Fortnite, with Easy Anti-Cheat Linux v2.** On that PC, with TGOS 0.1.7 in Protected Gaming Mode,
  the owner played 8 online matches on 2026-12-13 and 14, each in its own EAC session, with no violation and no kick; two
  Blitz matches were played to their end and won ([record](evidence/physical/fortnite-2026-12-13-and-14.md), DEVELOPMENT.md
  E-122, read afterwards from the PC's logs). TGOS's own verdict at match time was not recorded. Earlier, Easy Anti-Cheat
  let Goose Goose Duck into an online room for seconds, and BattlEye kept the native client of Unturned connected to a
  server of our own for almost 15 minutes ([record](evidence/physical/games-2026-12-11.md), E-065). Every other title is
  unverified ([matrix](docs/game-compatibility-matrix.md)).
- **The installer ISO of 0.1.9 is published** (since 2026-12-22, [release `v0.1.9`](https://github.com/mattgrass2001-bit/tgos/releases/tag/v0.1.9),
  [D-100](docs/decisions.md#d-100)): `tgos-45.20261207-tgos.0.1.9-x86_64-installer.iso` (SHA-256 `0a4b74371cde190bdd04c80420b1f190b132b2a3726337edcd88d67e352b6633`,
  build record [artifacts.txt](evidence/M4/0.1.9/iso/artifacts.txt)), the file that the release run built and recorded. No real PC has been
  installed from it **[UNTESTED]**. It was installed by hand once in a lab VM before
  its upload (E-286, VIRTUAL, [record](evidence/M5/0.1.9/iso-by-hand/README.md)). It comes in four parts,
  because GitHub takes no file of 2 GiB or more; the guide says how to join and check them
  ([§2](docs/install-and-recovery.md#2-install-from-the-iso)). The ISOs of 0.1.7 and 0.1.6 are not published; git has their
  checksum files in `release/`. A PC with stock
  Bazzite can switch to TGOS instead ([guide §2.1](docs/install-and-recovery.md#21-from-an-installed-bazzite-instead-of-the-iso),
  tried in a VM only, E-147).

## What it consists of
- **Base:** a bootc image derived from Bazzite (Universal Blue), pinned by digest. Microsoft UEFI CA → Fedora shim →
  Fedora-signed GRUB → Universal-Blue-signed kernel and modules, all byte-for-byte unchanged ([image/](image/README.md)).
  Since 0.1.9 TGOS builds its own initramfs, with a dracut module of its own ([D-115](docs/decisions.md#d-115)).
- **Protected Gaming Mode (default boot):** kernel parameters for lockdown, module signatures, kexec, the IOMMU and the
  BPF LSM, shipped in the image and measured into the TPM at every boot. A separate **General (developer) mode** entry
  starts the same system without them, for hardware tuning, kexec and debugging. The measurements tell the two apart.
  Some parameters that tuning guides recommend (`mitigations=off`, `iommu=pt`, …) fail the check on purpose
  ([docs/protected-gaming-mode.md](docs/protected-gaming-mode.md)).
- **Status check:** `sudo tgos status` judges this boot and says what to change. The verdict counts 12 checks for
  Epic's eight published requirements, the measured kernel command line (K-6) and, in Protected Gaming Mode, its
  runtime enforcement (PM-2). Since 0.1.9 a Protected Gaming Mode boot also counts K-10: the kernel and initrd
  must be those of a published release ([D-106](docs/decisions.md#d-106)).
- **Attestation:** `tgos attest` sends TPM-signed evidence to a separate pure-Python **development verifier**
  (`tgos verifier`), which checks the TPM's certificate, the quote and the boot log and signs its result
  ([docs/attestation-protocol.md](docs/attestation-protocol.md)).
- **Dashboard:** a GTK4/libadwaita app that shows the same checks ([src/tgos/dashboard](src/tgos/dashboard)). Since 0.1.9
  it also has a page that shows what updates do on the PC and goes back to the version before with a button (E-310).
- **Updates (since 0.1.6):** the installer sets `ghcr.io/mattgrass2001-bit/tgos:stable` as the update source, and the image
  has one signature rule for the project's namespace with two public keys
  ([unattended installation in a VM](evidence/M5/0.1.7/iso/tgos-iso-install.txt), [image/](image/README.md)). They are
  TGOS's own keys for update images only; they are not in the boot chain, which is unchanged. There is no fixed schedule: a
  security fix of Bazzite reaches TGOS only when the project publishes a version with it. In lab VMs, a real update from
  GitHub's registry passed, 0.1.5 to 0.1.6, and an installed 0.1.6 found 0.1.7 by itself with its daily update
  (see the first section; DEVELOPMENT.md section 5a says where the publication stands).

## Where to start

| You want to… | Read |
|---|---|
| Know whether your Windows PC is ready for it, without installing anything | `python tools\check-windows-pc.py` ([details](docs/install-and-recovery.md#1-what-the-pc-needs)) |
| Fix a PC with TGOS that stopped working, in short | [docs/when-something-goes-wrong.md](docs/when-something-goes-wrong.md) |
| Install, update, roll back, recover, or go back to Bazzite | [docs/install-and-recovery.md](docs/install-and-recovery.md) |
| Know what Protected Gaming Mode blocks, and why a check fails | [docs/protected-gaming-mode.md](docs/protected-gaming-mode.md) |
| Know about games and speed | [docs/game-compatibility-matrix.md](docs/game-compatibility-matrix.md), [docs/performance.md](docs/performance.md) |
| Know what each anti-cheat asks of the platform, and what TGOS still lacks | [docs/anti-cheat-trust-gap.md](docs/anti-cheat-trust-gap.md) |
| Know which everyday annoyances of Linux gaming TGOS has fixed, and which it has not | [docs/linux-annoyances.md](docs/linux-annoyances.md) |
| Measure game performance (frame times, shader stalls, boot time) and keep the result as evidence | [docs/game-performance-measurement.md](docs/game-performance-measurement.md) |
| Understand the design and its limits | [docs/architecture.md](docs/architecture.md), [docs/threat-model.md](docs/threat-model.md), [docs/requirements-matrix.md](docs/requirements-matrix.md) |
| Test it on real hardware | [docs/physical-validation.md](docs/physical-validation.md) |
| Repeat the lab, or build a release | [Quick start](#quick-start-lab) and [Build a release](#build-a-release-lab) below, [image/README.md](image/README.md) |
| Review it as an anti-cheat vendor | [docs/vendor-submission.md](docs/vendor-submission.md) (draft) |
| See the project report and the deliverables | [docs/final-report.md](docs/final-report.md) |
| Compare the project with its brief, point by point | [docs/brief-coverage.md](docs/brief-coverage.md) |
| Follow every decision, experiment and failure | [DEVELOPMENT.md](DEVELOPMENT.md) |

## Repository map
| Path | Contents |
|---|---|
| [src/tgos/](src/tgos) | Agent, verifier, policy engine, TPM/event-log parsers, collectors, dashboard, mode/boot-entry tools, games check |
| [data/](data) | Protected kernel parameters, well-known Secure Boot keys, shim/GRUB reference digests, TPM manufacturer roots, the update source, game matrix data; since 0.1.9 also kernel/initrd reference values, a still empty list of deployment values, and revoked TPM certificates |
| [image/](image), [packaging/](packaging) | bootc Containerfile, build and installer configuration; dashboard packaging |
| [lab/](lab) | The test lab, in one container: QEMU/KVM with OVMF Secure Boot and software TPMs; VM lifecycle, snapshots, verifier, image and ISO builds, release build and test; tests with real games |
| [tools/](tools) | Tools for a user's PC (`check-windows-pc.py`, `switch-from-bazzite.py`, `write-usb.ps1`, `first-start-report.py` and others) and for the maintainers (reference values, TPM roots, key lists, name redaction, the link check, `stall.py` that finds unit tests which depend on a quiet machine), and for other verifiers (`evidence-files.py`, `check-evidence-files.py`: TGOS's evidence as tpm2-tools' files, checked without TGOS's code) |
| [.github/](.github) | The workflow and scripts for publishing on GitHub: build both images again, compare their digests with `release/tested-images.json`, sign them, move `stable` (where the publication stands: DEVELOPMENT.md section 5a) |
| [tests/](tests) | Unit tests and the [security suite](tests/system/securitysuite) (35 system tests; [0.1.7 report](evidence/M6/tgos-dev-0.1.7/security-report.md): 30 pass, 5 cannot be run in a VM lab) |
| [bench/](bench) | Compatibility and performance test framework |
| [docs/research-report.md](docs/research-report.md), [research/](research) | Research R1–R9 with sources, the feasibility note on pinning the deployment ([deployment-pinning.md](research/deployment-pinning.md)), why systemd's signed TPM reports are not an input yet ([systemd-signed-reports.md](research/systemd-signed-reports.md)), and whether the verifier can name the kernel modules a boot loaded ([ima-module-attestation.md](research/ima-module-attestation.md)) |
| [evidence/](evidence) | Raw outputs behind the claims |
| [LICENSE](LICENSE), [NOTICE](NOTICE) | The Apache License 2.0, and the files that are other people's and keep their own terms |

## Quick start (lab)
The lab is one container with Fedora 45 and every program that the scripts need. Nothing is installed on the PC, which may run TGOS
itself: it stays in Protected Gaming Mode. You need Linux with `/dev/kvm` and podman, 16 GB of memory, and 20 GB of disk space for
this example (200 GB to build images). What the container can reach on the PC, and what it cannot: [record](evidence/fixes/real-pc/lab/README.md).
```
mkdir ~/tgos-lab                               # for all lab data, on ext4, xfs or btrfs
sudo lab/host-container.sh build
sudo LAB_MIN_FREE_GB=20 lab/host-container.sh start ~/tgos-lab
sudo lab/host-container.sh run bash            # a root shell in the lab, in this repository
```
In that shell the lab's data is in `/srv/tgos-lab`. The next commands run the TGOS tools on a stock Fedora VM, not the TGOS image,
so the expected verdict is `NOT_MET`. In an empty lab they took two minutes ([log](evidence/fixes/real-pc/lab/quick-start.txt)):
```
bash lab/fetch-images.sh                       # verified Fedora 45 cloud images
bash lab/vm-create.sh demo --base Fedora-Cloud-Base-Generic-45-1.4.x86_64.qcow2 --cloud-init
bash lab/vm-start.sh demo --wait-ssh 240       # OVMF Secure Boot + swtpm vTPM + emulated VT-d
bash lab/verifier-start.sh                     # development verifier on 127.0.0.1:8080
bash lab/deploy-tgos.sh demo
KEY=$(curl -s http://127.0.0.1:8080/v1/verifier | python3 -c 'import json,sys; print(json.load(sys.stdin)["public_key"])')
bash lab/vm-ssh.sh demo "sudo tgos status; sudo tgos attest --verifier http://10.0.2.2:8080 --verifier-key $KEY --allow-insecure-http"
```
The scripts stop with an `error:` line if a program, image or VM is missing. The VM's console log is
`/srv/tgos-lab/vms/demo/logs/serial.log`. To clean up, run `bash lab/vm-stop.sh demo` and delete `/srv/tgos-lab/vms/demo`;
`vm-create.sh` refuses a name that exists. The other lab scripts, the unit tests, and what `sudo lab/host-container.sh stop`
removes: [docs/build-and-test.md](docs/build-and-test.md).

## Build a release (lab)
A release is made in the lab with one command, after the version was raised in `src/tgos/__init__.py` and
`image/Containerfile`: `bash lab/release-all.sh --from m6-protected-0.1.7`. It builds both images and the installer ISO, tests
them in lab VMs (updates, rollback, the security suite, an installation from an ISO, Proton and the dashboard), and writes the
two image digests to `release/tested-images.json`. GitHub then builds both images again from the version's tag, signs them only
if their digests are the tested ones, and gives them to every installed PC when the project moves `stable`
([.github/workflows/image.yml](.github/workflows/image.yml)). How to prepare, run, continue and publish a release, how to build
the image and the ISOs alone, and how long each step took: [docs/build-and-test.md](docs/build-and-test.md#a-release).

## Honesty rules this project keeps
Virtual results are labelled virtual; runtime self-reports never turn a measured failure into a pass; a result is
only "authenticated" against a pinned verifier key; no game is called supported because its executable launches;
publisher-dependent blockers are documented, not worked around.

## Licence
TGOS is under the Apache License, Version 2.0: [LICENSE](LICENSE). Copyright 2026 The TGOS Authors. The owner chose it
on 2026-12-15 ([D-098](docs/decisions.md#d-098)). Some files in this repository are other people's and keep
their own terms; [NOTICE](NOTICE) lists them. The images built from it hold Bazzite's and Fedora's software under its own
licences, and the names and logos of Fedora and Bazzite in the image are still an open question
([KI-16](docs/known-issues.md#open-decisions)).
